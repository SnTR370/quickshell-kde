#!/usr/bin/env python3
"""
Native KDE Plasma 6 / KWin / KGlobalAccelD modifier-only Super (Meta) launcher
shortcut manager for QS-KDE.

Mechanism & upstream KGlobalAccelD 6.8.x safety (verified via disassembly and
isolated virtual KWin synthetic Meta press/release testing):
- KGlobalAccelD handles modifier-only `Qt::Key_Meta` (16777250 / 0x01000022)
  natively: pressing and releasing Super alone triggers the bound action, while
  pressing Super with any other key (Super+1..9, Super+V, Super+Tab, etc.)
  cancels the modifier-only state and dispatches the combination normally.
- Writes a managed X-KDE-GlobalAccel-CommandShortcut desktop entry (mode 0755,
  with NO `X-KDE-Shortcuts` default) into
  `$XDG_DATA_HOME/kglobalaccel/qs-kde-launcher-toggle.desktop`.
- Upstream `kglobalacceld 6.8.4` (`libKGlobalAccelD.so.6.8.4`) has a
  use-after-free bug in `KGlobalAccelD::doRegister()`: when called with
  `"_launch"` for an unloaded `.desktop` component, `getOrCreateComponent()`
  runs `KServiceActionComponent::loadSettings()`, which registers and activates
  a `GlobalShortcut` #1 for `"_launch"`, and then `doRegister()` unconditionally
  allocates a second `GlobalShortcut` #2 for `"_launch"` and overwrites
  `m_actions["_launch"]` via `QHash::insert`, leaking #1 inside
  `GlobalShortcutsRegistry::m_active_keys`. A later `unregister()` + 500 ms
  `writeSettings()` frees `KServiceActionComponent` while #1 remains active in
  `m_active_keys`, causing `kwin_wayland` to SIGSEGV on the next Super press.
- Mitigation (defense-in-depth):
  1. Never emit `X-KDE-Shortcuts=Meta` in the desktop entry.
  2. When `getComponent(COMPONENT_ID)` reports the component is not yet loaded,
     load `KServiceActionComponent` via a non-colliding probe action
     (`_qs_kde_init`) and immediately unregister `_qs_kde_init`. That leaves
     the single `"_launch"` `GlobalShortcut` created by `loadSettings()` intact
     with zero overwritten or leaked pointers, and `setShortcutKeys` then binds
     `Meta` directly onto that sole `"_launch"` action.
  3. On `disable` and rollback, always clear keys first via
     `setShortcutKeys(..., [], SET_FLAGS)` (synchronously removing `Meta` from
     `m_active_keys`) before calling `unregister()`, and post-verify teardown.
- Session-global XDG state, locking & crash-recovery invariants:
  1. Recovery state lives in session-global `$XDG_STATE_HOME/quickshell-kde/`
     (`super_launcher_backup.json`, schema v2), independent of isolated pilot
     `QS_KDE_CONFIG_DIR` directories, serialized via `fcntl.flock` on
     `super_launcher.lock`.
  2. Legacy backups under `<config-dir>/super_launcher_backup.json` are
     migrated by atomic copy into XDG state without overwriting existing state
     and without modifying or deleting the legacy file.
  3. Backup-before-mutation: queries KGlobalAccel for any existing Meta owner
     and atomically writes + fsyncs state BEFORE mutating KGlobalAccel.
  4. Minimal conflict detachment: detaches ONLY standalone `Qt::Key_Meta`,
     preserving secondary bindings such as `Alt+F1`, `Meta+V`, and `Meta+1..9`.
  5. Explicit `pendingDisable` flag distinguishes a genuinely interrupted
     `disable` from a fresh pilot launching with default config, so a fresh
     pilot NEVER silently deactivates another instance's active Super shortcut.
- Zero global input interception, zero privileged hooks, zero duplicate daemons.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import errno
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

# Qt::Key_Meta (QKeySequence("Meta") in Qt 6 / KDE Plasma 6 KGlobalAccelD).
QT_KEY_META = 16777250
KEY_SEQUENCE_WIDTH = 4
SET_PRESENT = 2
NO_AUTOLOADING = 4
SET_FLAGS = SET_PRESENT | NO_AUTOLOADING

COMPONENT_ID = "qs-kde-launcher-toggle.desktop"
ACTION_ID = "_launch"
PROBE_ACTION_ID = "_qs_kde_init"
COMPONENT_FRIENDLY = "QS-KDE Launcher"
ACTION_FRIENDLY = "Toggle Application Launcher"
PROBE_ACTION_FRIENDLY = "QS-KDE Launcher Init"
MANAGED_MARKER = "X-QS-KDE-Managed=true"
BACKUP_FILENAME = "super_launcher_backup.json"
LOCK_FILENAME = "super_launcher.lock"
BACKUP_SCHEMA_VERSION = 2
DEFAULT_LOCK_TIMEOUT_SEC = 5.0


class LockTimeoutError(RuntimeError):
    """Raised when the shortcut transaction lock cannot be acquired in time."""


class UnsafePathError(OSError):
    """Raised when a symlink or unsafe path is encountered."""


def default_kglobalaccel_dir(env: "dict | None" = None) -> str:
    """Native KGlobalAccel service desktop directory (`$XDG_DATA_HOME/kglobalaccel`)."""
    src = os.environ if env is None else env
    xdg_data = (src.get("XDG_DATA_HOME") or "").strip()
    if xdg_data:
        return os.path.join(xdg_data, "kglobalaccel")
    home = (src.get("HOME") or os.path.expanduser("~")).strip()
    return os.path.join(home, ".local", "share", "kglobalaccel")


def default_applications_dir(env: "dict | None" = None) -> str:
    """Legacy desktop entry directory checked only for cleaning up managed entries."""
    src = os.environ if env is None else env
    xdg_data = (src.get("XDG_DATA_HOME") or "").strip()
    if xdg_data:
        return os.path.join(xdg_data, "applications")
    home = (src.get("HOME") or os.path.expanduser("~")).strip()
    return os.path.join(home, ".local", "share", "applications")


def default_state_dir(env: "dict | None" = None) -> str:
    """Session-global XDG state directory for shortcut recovery and locking
    (`$QS_KDE_STATE_DIR` or `$XDG_STATE_HOME/quickshell-kde` or
    `~/.local/state/quickshell-kde`). Independent of pilot `QS_KDE_CONFIG_DIR`."""
    src = os.environ if env is None else env
    override = (src.get("QS_KDE_STATE_DIR") or "").strip()
    if override:
        return override
    xdg_state = (src.get("XDG_STATE_HOME") or "").strip()
    if xdg_state:
        return os.path.join(xdg_state, "quickshell-kde")
    home = (src.get("HOME") or os.path.expanduser("~")).strip()
    return os.path.join(home, ".local", "state", "quickshell-kde")


def default_config_dir(env: "dict | None" = None) -> str:
    src = os.environ if env is None else env
    override = (src.get("QS_KDE_CONFIG_DIR") or "").strip()
    if override:
        return override
    xdg_cfg = (src.get("XDG_CONFIG_HOME") or "").strip()
    if xdg_cfg:
        return os.path.join(xdg_cfg, "quickshell-kde")
    home = (src.get("HOME") or os.path.expanduser("~")).strip()
    return os.path.join(home, ".config", "quickshell-kde")


def desktop_entry_path(desktop_dir: str) -> str:
    return os.path.join(desktop_dir, COMPONENT_ID)


def backup_file_path(state_or_config_dir: str) -> str:
    return os.path.join(state_or_config_dir, BACKUP_FILENAME)


def lock_file_path(state_dir: str) -> str:
    return os.path.join(state_dir, LOCK_FILENAME)


def _norm_dir(path: "str | None") -> str:
    raw = str(path or "").strip()
    if not raw:
        return ""
    try:
        return os.path.normpath(os.path.realpath(raw))
    except OSError:
        return os.path.normpath(os.path.abspath(raw))


def _same_dir(a: "str | None", b: "str | None") -> bool:
    if not a or not b:
        return False
    return _norm_dir(a) == _norm_dir(b)


def _now_iso_local() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _fsync_dir(dir_path: str) -> None:
    try:
        dfd = os.open(dir_path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    except OSError:
        return
    try:
        os.fsync(dfd)
    except OSError:
        pass
    finally:
        try:
            os.close(dfd)
        except OSError:
            pass


def _ensure_safe_dir(dir_path: str, mode: int = 0o700) -> None:
    if os.path.islink(dir_path):
        raise UnsafePathError(f"Refusing to use symlinked directory: {dir_path}")
    os.makedirs(dir_path, mode=mode, exist_ok=True)
    if os.path.islink(dir_path) or not os.path.isdir(dir_path):
        raise UnsafePathError(f"Target is not a regular directory: {dir_path}")


@contextmanager
def state_transaction_lock(state_dir: str, timeout: "float | None" = None):
    """Exclusive advisory flock guarding state reads/writes and KGlobalAccel
    mutations across concurrent shell instances, toggles, and Arena uninstall."""
    if timeout is None:
        timeout = DEFAULT_LOCK_TIMEOUT_SEC
    _ensure_safe_dir(state_dir, mode=0o700)
    lpath = lock_file_path(state_dir)
    if os.path.islink(lpath):
        raise UnsafePathError(f"Refusing to follow symlinked lock file: {lpath}")
    flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(lpath, flags, 0o600)
    acquired = False
    deadline = time.monotonic() + max(0.05, float(timeout))
    try:
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
                break
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN):
                    raise
                if time.monotonic() >= deadline:
                    raise LockTimeoutError(
                        f"Timed out waiting for shortcut transaction lock at {lpath}"
                    )
                time.sleep(0.05)
        yield lpath
    finally:
        if acquired:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
        try:
            os.close(fd)
        except OSError:
            pass


def render_desktop_entry(toggle_script_path: str) -> str:
    """Render the managed KGlobalAccel command-shortcut desktop entry.

    Intentionally omits `X-KDE-Shortcuts=` so `KServiceActionComponent::loadSettings()`
    never auto-activates `Meta` outside explicit `setShortcutKeys()` control.
    """
    exec_path = str(toggle_script_path).strip()
    if not exec_path or any(ch in exec_path for ch in ("\n", "\r", '"')):
        raise ValueError(f"Unsafe toggle script path: {exec_path!r}")
    exec_field = f'"{exec_path}"' if any(c.isspace() for c in exec_path) else exec_path
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={COMPONENT_FRIENDLY}\n"
        f"Comment={ACTION_FRIENDLY}\n"
        f"Exec={exec_field}\n"
        "Icon=start-here-kde\n"
        "NoDisplay=true\n"
        "StartupNotify=false\n"
        "X-KDE-GlobalAccel-CommandShortcut=true\n"
        f"{MANAGED_MARKER}\n"
    )


def read_desktop_exec(path: str) -> str:
    """Return the unquoted `Exec=` value from a managed desktop entry, or ''."""
    if not is_managed_desktop_entry(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                if line.startswith("Exec="):
                    val = line[5:].strip()
                    if len(val) >= 2 and val[0] == '"' and val[-1] == '"':
                        val = val[1:-1]
                    return val
    except OSError:
        return ""
    return ""


def normalize_key_sequence(seq: list[int]) -> list[int]:
    """Strip trailing zero-padding from KGlobalAccel's 4-int QKeySequence wire
    representation (e.g. `[16777250, 0, 0, 0]` -> `[16777250]`)."""
    if not isinstance(seq, (list, tuple)):
        return []
    out = [int(k) for k in seq]
    while out and out[-1] == 0:
        out.pop()
    return out


def normalize_key_sequences(sequences: list[list[int]]) -> list[list[int]]:
    """Normalize and deduplicate a list of key sequences while preserving order."""
    out: list[list[int]] = []
    for seq in sequences or []:
        norm = normalize_key_sequence(seq)
        if norm and norm not in out:
            out.append(norm)
    return out


def contains_meta_sequence(sequences: list[list[int]]) -> bool:
    """Return True iff `sequences` includes standalone modifier-only Meta."""
    return any(normalize_key_sequence(seq) == [QT_KEY_META] for seq in (sequences or []))


def format_gvariant_string_list(items: list[str]) -> str:
    escaped = []
    for item in items:
        s = str(item).replace("\\", "\\\\").replace("'", "\\'")
        escaped.append(f"'{s}'")
    return "[" + ", ".join(escaped) + "]"


def format_gvariant_key_sequences(sequences: list[list[int]]) -> str:
    """Format key sequences in KDE Plasma 6 KGlobalAccelD's native 4-int
    `QKeySequence` wire shape `([k0, k1, k2, k3],)`."""
    normalized = normalize_key_sequences(sequences)
    if not normalized:
        return "@a(ai) []"
    parts = []
    for seq in normalized:
        padded = list(seq[:KEY_SEQUENCE_WIDTH])
        while len(padded) < KEY_SEQUENCE_WIDTH:
            padded.append(0)
        nums = ", ".join(str(int(k)) for k in padded)
        parts.append(f"([{nums}],)")
    return "[" + ", ".join(parts) + "]"


def parse_gvariant_action_list(output: str) -> list[str]:
    """Parse gdbus output of KGlobalAccel.actionList((ai)) ->
    `(['comp', 'act', 'compFriendly', 'actFriendly'],)`.

    Supports both single-quoted and double-quoted GVariant string literals
    (gdbus switches to double quotes when a localized string contains `'`).
    """
    text = (output or "").strip()
    if not text or "@as []" in text or "([],)" in text:
        return []
    out: list[str] = []
    for m in re.finditer(r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"", text):
        if m.group(1) is not None:
            val = m.group(1).replace("\\'", "'").replace("\\\\", "\\")
        else:
            val = m.group(2).replace('\\"', '"').replace("\\\\", "\\")
        out.append(val)
    return out


def parse_gvariant_key_sequences(output: str) -> list[list[int]]:
    """Parse gdbus output of KGlobalAccel.shortcutKeys / setShortcutKeys ->
    `([([16777250, 0, 0, 0],), ([150994992, 0, 0, 0],)],)` into normalized
    key sequences (`[[16777250], [150994992]]`)."""
    text = (output or "").strip()
    if not text or "@a(ai) []" in text or "([],)" in text:
        return []
    seqs: list[list[int]] = []
    for m in re.finditer(r"\(\[\s*([0-9,\s]+?)\s*\]\s*,?\)", text):
        inner = m.group(1).strip()
        if not inner:
            continue
        nums = [int(x.strip()) for x in inner.split(",") if x.strip()]
        norm = normalize_key_sequence(nums)
        if norm and norm not in seqs:
            seqs.append(norm)
    return seqs


def remove_meta_from_sequences(sequences: list[list[int]]) -> list[list[int]]:
    """Remove only standalone modifier-only Meta (`[16777250]` / `[16777250, 0, 0, 0]`),
    preserving all other bindings such as `Alt+F1`, `Meta+V`, or `Meta+1..9`."""
    return [
        norm
        for norm in normalize_key_sequences(sequences)
        if norm != [QT_KEY_META]
    ]


def atomic_write_text(path: str, content: str, mode: int = 0o644) -> None:
    if os.path.islink(path):
        raise UnsafePathError(f"Refusing to overwrite symlink: {path}")
    parent = os.path.dirname(path)
    if parent:
        _ensure_safe_dir(parent, mode=0o755)
    fd, tmp_path = tempfile.mkstemp(prefix=".qs-kde-tmp-", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_path, mode)
        os.replace(tmp_path, path)
        if parent:
            _fsync_dir(parent)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def is_managed_desktop_entry(path: str) -> bool:
    """Return True iff `path` is a regular non-symlink file carrying our marker."""
    if not path or os.path.islink(path) or not os.path.isfile(path):
        return False
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            return MANAGED_MARKER in fh.read()
    except OSError:
        return False


def remove_managed_desktop_entry(desktop_dir: str) -> bool:
    if not desktop_dir or os.path.islink(desktop_dir):
        return False
    dpath = desktop_entry_path(desktop_dir)
    if not is_managed_desktop_entry(dpath):
        return False
    try:
        os.unlink(dpath)
        _fsync_dir(desktop_dir)
        return True
    except OSError:
        return False


def _refresh_sycoca_if_available(env: "dict | None" = None) -> None:
    """Best-effort KSycoca refresh after removing a legacy managed entry from
    `$XDG_DATA_HOME/applications/`, so KGlobalAccelD immediately resolves the
    canonical `$XDG_DATA_HOME/kglobalaccel/` desktop file instead of a stale
    cached `KService::serviceByStorageId()` entry."""
    sycoca_bin = shutil.which("kbuildsycoca6")
    if not sycoca_bin:
        return
    try:
        subprocess.run(
            [sycoca_bin, "--noincremental"],
            capture_output=True,
            text=True,
            timeout=5,
            env=env,
        )
    except (OSError, subprocess.SubprocessError):
        pass


class DBusRunner:
    """Thin mockable wrapper around gdbus for org.kde.kglobalaccel calls."""

    def __init__(self, gdbus_bin: "str | None" = None, env: "dict | None" = None):
        self.gdbus_bin = gdbus_bin or shutil.which("gdbus")
        self.env = env

    def available(self) -> bool:
        return bool(self.gdbus_bin)

    def call(self, dest: str, obj_path: str, method: str, args: list[str], timeout: int = 5) -> tuple[bool, str, str]:
        if not self.gdbus_bin:
            return False, "", "gdbus binary not found"
        cmd = [
            self.gdbus_bin,
            "call",
            "--session",
            "--dest",
            dest,
            "--object-path",
            obj_path,
            "--method",
            method,
            *args,
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=self.env,
            )
            return proc.returncode == 0, proc.stdout, proc.stderr
        except (OSError, subprocess.SubprocessError) as exc:
            return False, "", str(exc)


def kglobalaccel_reachable(runner: DBusRunner) -> bool:
    if not runner.available():
        return False
    ok, out, _ = runner.call(
        "org.freedesktop.DBus",
        "/org/freedesktop/DBus",
        "org.freedesktop.DBus.NameHasOwner",
        ["org.kde.kglobalaccel"],
    )
    return ok and "true" in out.lower()


def query_component_loaded(runner: DBusRunner, component_id: str = COMPONENT_ID) -> bool:
    """Return True iff KGlobalAccelD currently has `component_id` loaded in memory."""
    ok, out, _ = runner.call(
        "org.kde.kglobalaccel",
        "/kglobalaccel",
        "org.kde.KGlobalAccel.getComponent",
        [component_id],
    )
    return ok and "/component/" in (out or "")


def query_meta_owner(runner: DBusRunner) -> "dict | None":
    ok, out, _ = runner.call(
        "org.kde.kglobalaccel",
        "/kglobalaccel",
        "org.kde.KGlobalAccel.actionList",
        [f"([{QT_KEY_META}],)"],
    )
    if not ok:
        return None
    fields = parse_gvariant_action_list(out)
    if len(fields) < 2 or not fields[0] or not fields[1]:
        return None
    return {
        "component": fields[0],
        "action": fields[1],
        "componentFriendly": fields[2] if len(fields) > 2 else fields[0],
        "actionFriendly": fields[3] if len(fields) > 3 else fields[1],
    }


def query_action_keys(runner: DBusRunner, action_id: list[str]) -> list[list[int]]:
    ok, out, _ = runner.call(
        "org.kde.kglobalaccel",
        "/kglobalaccel",
        "org.kde.KGlobalAccel.shortcutKeys",
        [format_gvariant_string_list(action_id)],
    )
    if not ok:
        return []
    return parse_gvariant_key_sequences(out)


def _valid_previous_owner(prev: object) -> "dict | None":
    if not isinstance(prev, dict):
        return None
    comp = str(prev.get("component") or "").strip()
    act = str(prev.get("action") or "").strip()
    keys = prev.get("keys")
    if not comp or not act or not isinstance(keys, list):
        return None
    norm_keys = normalize_key_sequences(keys)
    if not norm_keys:
        return None
    return {
        "component": comp,
        "action": act,
        "componentFriendly": str(prev.get("componentFriendly") or comp),
        "actionFriendly": str(prev.get("actionFriendly") or act),
        "keys": norm_keys,
    }


def load_backup(state_or_config_dir: str) -> "dict | None":
    """Load recovery state/backup JSON safely (refusing symlinks)."""
    if not state_or_config_dir or os.path.islink(state_or_config_dir):
        return None
    path = backup_file_path(state_or_config_dir)
    if os.path.islink(path) or not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _save_state_payload(state_dir: str, payload: dict) -> None:
    _ensure_safe_dir(state_dir, mode=0o700)
    data = dict(payload)
    data["schema"] = BACKUP_SCHEMA_VERSION
    data["updatedAt"] = _now_iso_local()
    atomic_write_text(
        backup_file_path(state_dir),
        json.dumps(data, indent=2) + "\n",
        mode=0o600,
    )


def _remove_state_file(state_dir: str) -> None:
    bpath = backup_file_path(state_dir)
    try:
        if not os.path.islink(bpath) and os.path.isfile(bpath):
            os.unlink(bpath)
            _fsync_dir(state_dir)
    except OSError:
        pass


def migrate_legacy_backup_if_needed(state_dir: str, legacy_config_dir: "str | None") -> "dict | None":
    """Safely copy a legacy `<config-dir>/super_launcher_backup.json` into
    session-global `<state-dir>/super_launcher_backup.json` when no canonical
    state file exists yet.

    Safety invariants:
    - Never overwrites an existing canonical state file in `state_dir`.
    - Never modifies or deletes the legacy source file (preserves pilot backups
      such as `/tmp/qskde-ab02-pilot.*/super_launcher_backup.json`).
    - Must be called while holding `state_transaction_lock(state_dir)`.
    """
    existing = load_backup(state_dir)
    if existing is not None:
        return existing
    if not legacy_config_dir or _same_dir(state_dir, legacy_config_dir):
        return None
    legacy = load_backup(legacy_config_dir)
    if legacy is None:
        return None
    prev = _valid_previous_owner(legacy.get("previousOwner"))
    if prev is None and not legacy.get("managed"):
        return None
    migrated = {
        "schema": BACKUP_SCHEMA_VERSION,
        "managed": bool(legacy.get("managed", True)),
        "pendingDisable": bool(legacy.get("pendingDisable", False)),
        "ownerConfigDir": str(legacy.get("ownerConfigDir") or _norm_dir(legacy_config_dir)),
        "shellDir": str(legacy.get("shellDir") or ""),
        "desktopPath": str(legacy.get("desktopPath") or ""),
        "previousOwner": prev,
        "migratedFrom": backup_file_path(legacy_config_dir),
    }
    _save_state_payload(state_dir, migrated)
    return migrated


def _read_effective_state_readonly(state_dir: str, legacy_config_dir: "str | None") -> "tuple[dict | None, str]":
    """Read-only lookup of canonical state with fallback to legacy config dir."""
    canonical = load_backup(state_dir)
    if canonical is not None:
        return canonical, backup_file_path(state_dir)
    if legacy_config_dir and not _same_dir(state_dir, legacy_config_dir):
        legacy = load_backup(legacy_config_dir)
        if legacy is not None:
            return legacy, backup_file_path(legacy_config_dir)
    return None, backup_file_path(state_dir)


def _has_restorable_backup(state: "dict | None") -> bool:
    return bool(state and _valid_previous_owner(state.get("previousOwner")) is not None)


def _restore_backed_up_owner(runner: DBusRunner, prev: dict) -> bool:
    valid = _valid_previous_owner(prev)
    if valid is None:
        return False
    quad = [
        valid["component"],
        valid["action"],
        valid["componentFriendly"],
        valid["actionFriendly"],
    ]
    cur_keys = query_action_keys(runner, quad)
    merged = normalize_key_sequences(list(valid["keys"]) + list(cur_keys))
    if not merged:
        return False
    ok_rest, _, _ = runner.call(
        "org.kde.kglobalaccel",
        "/kglobalaccel",
        "org.kde.KGlobalAccel.setForeignShortcutKeys",
        [
            format_gvariant_string_list(quad),
            format_gvariant_key_sequences(merged),
        ],
    )
    if not ok_rest:
        return False
    # Post-verify restoration when KGlobalAccel exposes shortcutKeys.
    after_keys = query_action_keys(runner, quad)
    if after_keys:
        for req_seq in valid["keys"]:
            if req_seq not in after_keys:
                return False
    return True


def _safe_teardown_our_component(runner: DBusRunner) -> None:
    """Safely deactivate and unregister QS-KDE's KGlobalAccel action without
    leaving stale pointers in `GlobalShortcutsRegistry::m_active_keys`.

    Clears keys FIRST via `setShortcutKeys(..., [], SET_FLAGS)` so
    `GlobalShortcut::setKeys({}) -> setInactive() -> unregisterKey()` runs
    synchronously before `unregister()` removes the action and schedules the
    500 ms `writeSettings()` component cleanup.
    """
    our_quad = [COMPONENT_ID, ACTION_ID, COMPONENT_FRIENDLY, ACTION_FRIENDLY]
    runner.call(
        "org.kde.kglobalaccel",
        "/kglobalaccel",
        "org.kde.KGlobalAccel.setShortcutKeys",
        [
            format_gvariant_string_list(our_quad),
            format_gvariant_key_sequences([]),
            str(SET_FLAGS),
        ],
    )
    runner.call(
        "org.kde.kglobalaccel",
        "/kglobalaccel",
        "org.kde.KGlobalAccel.unregister",
        [COMPONENT_ID, ACTION_ID],
    )
    # Defensive cleanup in case a previous enable was killed right after probing.
    runner.call(
        "org.kde.kglobalaccel",
        "/kglobalaccel",
        "org.kde.KGlobalAccel.unregister",
        [COMPONENT_ID, PROBE_ACTION_ID],
    )


def _load_or_register_our_action(runner: DBusRunner) -> tuple[bool, str, str]:
    """Load `KServiceActionComponent` and ensure `_launch` exists WITHOUT
    triggering the upstream `kglobalacceld 6.8.4` duplicate-`GlobalShortcut`
    leak in `KGlobalAccelD::doRegister()`.

    - When `getComponent(COMPONENT_ID)` is NOT yet loaded:
      Call `doRegister` with `PROBE_ACTION_ID` (`_qs_kde_init`), which loads
      `KServiceActionComponent` and runs `loadSettings()` to create the single
      `_launch` `GlobalShortcut` without colliding with `_launch`, then
      immediately `unregister(COMPONENT_ID, PROBE_ACTION_ID)`.
    - When `getComponent(COMPONENT_ID)` IS already loaded in memory:
      `getOrCreateComponent()` returns the existing component without running
      `loadSettings()`, so `doRegister(our_quad)` is collision-free (handles
      the <500 ms rapid disable->enable window cleanly).
    """
    our_quad = [COMPONENT_ID, ACTION_ID, COMPONENT_FRIENDLY, ACTION_FRIENDLY]
    probe_quad = [COMPONENT_ID, PROBE_ACTION_ID, COMPONENT_FRIENDLY, PROBE_ACTION_FRIENDLY]

    if query_component_loaded(runner, COMPONENT_ID):
        ok_reg, _, err_reg = runner.call(
            "org.kde.kglobalaccel",
            "/kglobalaccel",
            "org.kde.KGlobalAccel.doRegister",
            [format_gvariant_string_list(our_quad)],
        )
        return ok_reg, "register-failed" if not ok_reg else "", err_reg

    ok_probe, _, err_probe = runner.call(
        "org.kde.kglobalaccel",
        "/kglobalaccel",
        "org.kde.KGlobalAccel.doRegister",
        [format_gvariant_string_list(probe_quad)],
    )
    if not ok_probe:
        return False, "register-failed", err_probe

    runner.call(
        "org.kde.kglobalaccel",
        "/kglobalaccel",
        "org.kde.KGlobalAccel.unregister",
        [COMPONENT_ID, PROBE_ACTION_ID],
    )

    if not query_component_loaded(runner, COMPONENT_ID):
        return (
            False,
            "register-failed",
            "KGlobalAccel did not load qs-kde-launcher-toggle.desktop after registration.",
        )

    return True, "", ""


def _rollback_failed_enable(
    runner: DBusRunner,
    kglobalaccel_dir: str,
    state_dir: str,
    detached_owner: "dict | None",
    prior_state: "dict | None",
    legacy_apps_dir: "str | None" = None,
) -> bool:
    """Undo partial mutations if enable_super_launcher fails mid-way."""
    _safe_teardown_our_component(runner)
    remove_managed_desktop_entry(kglobalaccel_dir)
    if legacy_apps_dir and not _same_dir(legacy_apps_dir, kglobalaccel_dir):
        if remove_managed_desktop_entry(legacy_apps_dir):
            _refresh_sycoca_if_available(getattr(runner, "env", None))

    if detached_owner is None:
        if prior_state is None:
            _remove_state_file(state_dir)
        else:
            try:
                _save_state_payload(state_dir, prior_state)
            except OSError:
                pass
        return True

    restored = _restore_backed_up_owner(runner, detached_owner)
    if restored:
        if prior_state is None:
            _remove_state_file(state_dir)
        else:
            try:
                _save_state_payload(state_dir, prior_state)
            except OSError:
                pass
    return restored


def _resolve_effective_state_dir(state_dir: "str | None", config_dir: "str | None") -> str:
    if state_dir:
        return state_dir
    if config_dir:
        return config_dir
    return default_state_dir()


def get_status(
    runner: DBusRunner,
    config_dir: str = "",
    state_dir: "str | None" = None,
    shell_dir: str = "",
    kglobalaccel_dir: "str | None" = None,
) -> dict:
    eff_state_dir = _resolve_effective_state_dir(state_dir, config_dir)
    state, bpath = _read_effective_state_readonly(eff_state_dir, config_dir)
    prev_owner = _valid_previous_owner(state.get("previousOwner")) if state else None
    has_backup = prev_owner is not None
    pending_disable = bool(state and state.get("pendingDisable"))
    owner_cfg = str(state.get("ownerConfigDir") or "") if state else ""
    cur_cfg_norm = _norm_dir(config_dir)
    owned_by_current = bool(
        owner_cfg and cur_cfg_norm and _norm_dir(owner_cfg) == cur_cfg_norm
    )

    desktop_exec_matches = True
    if kglobalaccel_dir and shell_dir:
        expected_toggle = os.path.join(
            shell_dir, "services", "kwin", "scripts", "qs-kde-launcher-toggle.sh"
        )
        installed_exec = read_desktop_exec(desktop_entry_path(kglobalaccel_dir))
        if installed_exec:
            desktop_exec_matches = _norm_dir(installed_exec) == _norm_dir(expected_toggle)

    if not kglobalaccel_reachable(runner):
        return {
            "ok": True,
            "supported": False,
            "active": False,
            "status": "unavailable",
            "errorCode": "unavailable",
            "owner": None,
            "hasBackup": has_backup,
            "previousOwner": prev_owner,
            "pendingDisable": pending_disable,
            "ownerConfigDir": owner_cfg,
            "ownedByCurrentConfig": owned_by_current,
            "managedByOtherInstance": False,
            "desktopExecMatches": desktop_exec_matches,
            "stateDir": eff_state_dir,
            "backupPath": bpath,
            "message": "org.kde.kglobalaccel is not available on the session bus.",
        }

    owner = query_meta_owner(runner)
    is_ours = bool(
        owner
        and owner.get("component") == COMPONENT_ID
        and owner.get("action") == ACTION_ID
    )
    managed_by_other = bool(
        is_ours and cur_cfg_norm and (not owner_cfg or not owned_by_current)
    )

    if is_ours:
        status = "active"
        msg = (
            "Super (Meta) launcher shortcut is active from another QS-KDE instance."
            if managed_by_other
            else "Super (Meta) launcher shortcut is active via KGlobalAccel."
        )
    elif owner:
        status = "conflict"
        msg = f"Meta is currently assigned to {owner['componentFriendly']} ({owner['actionFriendly']})."
    else:
        status = "disabled"
        msg = "Super (Meta) launcher shortcut is disabled."

    return {
        "ok": True,
        "supported": True,
        "active": is_ours,
        "status": status,
        "errorCode": "",
        "owner": owner,
        "hasBackup": has_backup,
        "previousOwner": prev_owner,
        "pendingDisable": pending_disable,
        "ownerConfigDir": owner_cfg,
        "ownedByCurrentConfig": owned_by_current,
        "managedByOtherInstance": managed_by_other,
        "desktopExecMatches": desktop_exec_matches,
        "stateDir": eff_state_dir,
        "backupPath": bpath,
        "message": msg,
    }


def enable_super_launcher(
    runner: DBusRunner,
    toggle_script_path: str,
    kglobalaccel_dir: str,
    config_dir: str = "",
    legacy_apps_dir: "str | None" = None,
    state_dir: "str | None" = None,
    shell_dir: str = "",
) -> dict:
    eff_state_dir = _resolve_effective_state_dir(state_dir, config_dir)

    if not kglobalaccel_reachable(runner):
        return {
            "ok": False,
            "supported": False,
            "active": False,
            "status": "unavailable",
            "errorCode": "unavailable",
            "stateDir": eff_state_dir,
            "message": "KGlobalAccel is unavailable (requires a KDE Plasma / KWin session).",
        }

    # Pre-validate desktop entry content BEFORE acquiring lock or mutating state.
    desktop_content = render_desktop_entry(toggle_script_path)
    dpath = desktop_entry_path(kglobalaccel_dir)
    if os.path.lexists(dpath) and not is_managed_desktop_entry(dpath):
        return {
            "ok": False,
            "supported": True,
            "active": False,
            "status": "error",
            "errorCode": "unmanaged-file",
            "stateDir": eff_state_dir,
            "message": f"Refusing to overwrite unmanaged file or symlink at {dpath}.",
        }

    try:
        lock_ctx = state_transaction_lock(eff_state_dir)
    except UnsafePathError as exc:
        return {
            "ok": False,
            "supported": True,
            "active": False,
            "status": "error",
            "errorCode": "backup-failed",
            "stateDir": eff_state_dir,
            "message": str(exc),
        }

    try:
        with lock_ctx:
            return _enable_super_launcher_locked(
                runner=runner,
                toggle_script_path=toggle_script_path,
                desktop_content=desktop_content,
                kglobalaccel_dir=kglobalaccel_dir,
                config_dir=config_dir,
                legacy_apps_dir=legacy_apps_dir,
                state_dir=eff_state_dir,
                shell_dir=shell_dir,
            )
    except LockTimeoutError as exc:
        return {
            "ok": False,
            "supported": True,
            "active": False,
            "status": "error",
            "errorCode": "lock-busy",
            "stateDir": eff_state_dir,
            "message": str(exc),
        }
    except UnsafePathError as exc:
        return {
            "ok": False,
            "supported": True,
            "active": False,
            "status": "error",
            "errorCode": "backup-failed",
            "stateDir": eff_state_dir,
            "message": str(exc),
        }


def _enable_super_launcher_locked(
    runner: DBusRunner,
    toggle_script_path: str,
    desktop_content: str,
    kglobalaccel_dir: str,
    config_dir: str,
    legacy_apps_dir: "str | None",
    state_dir: str,
    shell_dir: str,
) -> dict:
    dpath = desktop_entry_path(kglobalaccel_dir)
    owner_cfg_norm = _norm_dir(config_dir)
    shell_dir_norm = _norm_dir(shell_dir)

    # 0. Safe copy-only migration from legacy `<config_dir>/super_launcher_backup.json`.
    prior_state = migrate_legacy_backup_if_needed(state_dir, config_dir)
    existing_prev = _valid_previous_owner(prior_state.get("previousOwner")) if prior_state else None

    # 1. Read-only conflict inspection + DURABLE BACKUP BEFORE ANY MUTATION.
    conflict_resolved = False
    previous_owner = existing_prev
    owner_snapshot = None
    detached_owner = None
    foreign_quad = None
    remaining_keys = None

    owner = query_meta_owner(runner)
    already_ours = bool(
        owner
        and owner.get("component") == COMPONENT_ID
        and owner.get("action") == ACTION_ID
    )

    if already_ours:
        # Idempotent adoption / refresh: update managed desktop entry (0755,
        # no X-KDE-Shortcuts) and ownership metadata without disturbing KGlobalAccel.
        try:
            atomic_write_text(dpath, desktop_content, mode=0o755)
        except OSError as exc:
            return {
                "ok": False,
                "supported": True,
                "active": True,
                "status": "error",
                "errorCode": "desktop-write-failed",
                "stateDir": state_dir,
                "message": f"Failed to update managed desktop entry: {exc}",
            }
        if legacy_apps_dir and not _same_dir(legacy_apps_dir, kglobalaccel_dir):
            if remove_managed_desktop_entry(legacy_apps_dir):
                _refresh_sycoca_if_available(getattr(runner, "env", None))
        new_state = {
            "managed": True,
            "pendingDisable": False,
            "ownerConfigDir": owner_cfg_norm,
            "shellDir": shell_dir_norm,
            "desktopPath": dpath,
            "previousOwner": existing_prev,
        }
        try:
            _save_state_payload(state_dir, new_state)
        except OSError as exc:
            return {
                "ok": False,
                "supported": True,
                "active": True,
                "status": "error",
                "errorCode": "backup-failed",
                "stateDir": state_dir,
                "message": f"Failed to update shortcut state: {exc}",
            }
        return {
            "ok": True,
            "supported": True,
            "active": True,
            "status": "active",
            "errorCode": "",
            "conflictResolved": False,
            "previousOwner": existing_prev,
            "hasBackup": existing_prev is not None,
            "pendingDisable": False,
            "ownerConfigDir": owner_cfg_norm,
            "ownedByCurrentConfig": bool(owner_cfg_norm),
            "managedByOtherInstance": False,
            "desktopPath": dpath,
            "stateDir": state_dir,
            "message": "Super (Meta) launcher shortcut is active via KGlobalAccel.",
        }

    if owner and not already_ours:
        foreign_quad = [
            owner["component"],
            owner["action"],
            owner["componentFriendly"],
            owner["actionFriendly"],
        ]
        prev_keys = query_action_keys(runner, foreign_quad)
        if not prev_keys:
            prev_keys = [[QT_KEY_META]]
        else:
            prev_keys = normalize_key_sequences(prev_keys)
            if not contains_meta_sequence(prev_keys):
                prev_keys = [[QT_KEY_META]] + prev_keys
        owner_snapshot = {
            "component": owner["component"],
            "action": owner["action"],
            "componentFriendly": owner["componentFriendly"],
            "actionFriendly": owner["actionFriendly"],
            "keys": prev_keys,
        }
        if existing_prev is None:
            previous_owner = owner_snapshot
        remaining_keys = remove_meta_from_sequences(prev_keys)

    # Atomically persist durable state + backup BEFORE writing desktop entry or
    # detaching any foreign KGlobalAccel owner.
    planned_state = {
        "managed": True,
        "pendingDisable": False,
        "ownerConfigDir": owner_cfg_norm,
        "shellDir": shell_dir_norm,
        "desktopPath": dpath,
        "previousOwner": previous_owner,
    }
    try:
        _save_state_payload(state_dir, planned_state)
    except OSError as exc:
        return {
            "ok": False,
            "supported": True,
            "active": False,
            "status": "error",
            "errorCode": "backup-failed",
            "stateDir": state_dir,
            "message": f"Failed to write shortcut backup before mutation: {exc}",
        }

    # 2. Write the managed command-shortcut desktop entry (mode 0755, no
    #    X-KDE-Shortcuts) into KGlobalAccel's native `$XDG_DATA_HOME/kglobalaccel/`.
    try:
        atomic_write_text(dpath, desktop_content, mode=0o755)
    except OSError as exc:
        if prior_state is None:
            _remove_state_file(state_dir)
        else:
            try:
                _save_state_payload(state_dir, prior_state)
            except OSError:
                pass
        return {
            "ok": False,
            "supported": True,
            "active": False,
            "status": "error",
            "errorCode": "desktop-write-failed",
            "stateDir": state_dir,
            "message": f"Failed to write managed desktop entry: {exc}",
        }

    if legacy_apps_dir and not _same_dir(legacy_apps_dir, kglobalaccel_dir):
        if remove_managed_desktop_entry(legacy_apps_dir):
            _refresh_sycoca_if_available(getattr(runner, "env", None))

    # 3. Detach ONLY Meta from the backed-up foreign owner (preserving Alt+F1 etc.).
    if foreign_quad is not None and remaining_keys is not None:
        ok_detach, _, err_detach = runner.call(
            "org.kde.kglobalaccel",
            "/kglobalaccel",
            "org.kde.KGlobalAccel.setForeignShortcutKeys",
            [
                format_gvariant_string_list(foreign_quad),
                format_gvariant_key_sequences(remaining_keys),
            ],
        )
        if not ok_detach:
            remove_managed_desktop_entry(kglobalaccel_dir)
            if prior_state is None:
                _remove_state_file(state_dir)
            else:
                try:
                    _save_state_payload(state_dir, prior_state)
                except OSError:
                    pass
            return {
                "ok": False,
                "supported": True,
                "active": False,
                "status": "conflict",
                "errorCode": "detach-failed",
                "owner": owner,
                "stateDir": state_dir,
                "message": f"Failed to detach Meta from {owner['component']}: {err_detach.strip()}",
            }
        conflict_resolved = True
        detached_owner = owner_snapshot

    # 4. Load KServiceActionComponent safely (collision-free against the
    #    upstream KGlobalAccelD::doRegister duplicate-_launch UAF) and bind Meta.
    ok_reg, reg_err_code, err_reg = _load_or_register_our_action(runner)
    if not ok_reg:
        rolled_back = _rollback_failed_enable(
            runner, kglobalaccel_dir, state_dir, detached_owner, prior_state, legacy_apps_dir
        )
        return {
            "ok": False,
            "supported": True,
            "active": False,
            "status": "error",
            "errorCode": reg_err_code or "register-failed",
            "rolledBack": rolled_back,
            "hasBackup": _has_restorable_backup(load_backup(state_dir)),
            "stateDir": state_dir,
            "message": f"KGlobalAccel registration failed (prior shortcut {'restored' if rolled_back else 'backup preserved'}): {err_reg.strip()}",
        }

    our_quad = [COMPONENT_ID, ACTION_ID, COMPONENT_FRIENDLY, ACTION_FRIENDLY]
    ok_set, out_set, err_set = runner.call(
        "org.kde.kglobalaccel",
        "/kglobalaccel",
        "org.kde.KGlobalAccel.setShortcutKeys",
        [
            format_gvariant_string_list(our_quad),
            format_gvariant_key_sequences([[QT_KEY_META]]),
            str(SET_FLAGS),
        ],
    )
    if not ok_set:
        rolled_back = _rollback_failed_enable(
            runner, kglobalaccel_dir, state_dir, detached_owner, prior_state, legacy_apps_dir
        )
        return {
            "ok": False,
            "supported": True,
            "active": False,
            "status": "error",
            "errorCode": "assign-failed",
            "rolledBack": rolled_back,
            "hasBackup": _has_restorable_backup(load_backup(state_dir)),
            "stateDir": state_dir,
            "message": f"KGlobalAccel setShortcutKeys failed (prior shortcut {'restored' if rolled_back else 'backup preserved'}): {err_set.strip()}",
        }

    # 5. Post-verify BOTH assigned key sequence AND active Meta ownership:
    #    fail closed & roll back if KGlobalAccel silently ignored registration
    #    or another action still holds Meta.
    assigned_keys = parse_gvariant_key_sequences(out_set)
    post_owner = query_meta_owner(runner)
    is_ours = bool(
        post_owner
        and post_owner.get("component") == COMPONENT_ID
        and post_owner.get("action") == ACTION_ID
    )
    our_keys = assigned_keys if contains_meta_sequence(assigned_keys) else query_action_keys(runner, our_quad)
    if not is_ours or not contains_meta_sequence(our_keys):
        rolled_back = _rollback_failed_enable(
            runner, kglobalaccel_dir, state_dir, detached_owner, prior_state, legacy_apps_dir
        )
        return {
            "ok": False,
            "supported": True,
            "active": False,
            "status": "conflict" if post_owner else "error",
            "errorCode": "assign-rejected",
            "owner": post_owner,
            "rolledBack": rolled_back,
            "hasBackup": _has_restorable_backup(load_backup(state_dir)),
            "stateDir": state_dir,
            "message": "KGlobalAccel did not assign Meta to QS-KDE (prior shortcut restored)."
            if rolled_back
            else "KGlobalAccel did not assign Meta to QS-KDE (backup preserved for manual recovery).",
        }

    return {
        "ok": True,
        "supported": True,
        "active": True,
        "status": "active",
        "errorCode": "",
        "conflictResolved": conflict_resolved,
        "previousOwner": previous_owner,
        "hasBackup": previous_owner is not None,
        "pendingDisable": False,
        "ownerConfigDir": owner_cfg_norm,
        "ownedByCurrentConfig": bool(owner_cfg_norm),
        "managedByOtherInstance": False,
        "desktopPath": dpath,
        "stateDir": state_dir,
        "message": "Super (Meta) launcher shortcut enabled via KGlobalAccel.",
    }


def disable_super_launcher(
    runner: DBusRunner,
    kglobalaccel_dir: str,
    config_dir: str = "",
    legacy_apps_dir: "str | None" = None,
    state_dir: "str | None" = None,
    force: bool = False,
) -> dict:
    eff_state_dir = _resolve_effective_state_dir(state_dir, config_dir)

    try:
        lock_ctx = state_transaction_lock(eff_state_dir)
    except UnsafePathError as exc:
        return {
            "ok": False,
            "supported": kglobalaccel_reachable(runner),
            "active": False,
            "status": "error",
            "errorCode": "backup-failed",
            "stateDir": eff_state_dir,
            "message": str(exc),
        }

    try:
        with lock_ctx:
            return _disable_super_launcher_locked(
                runner=runner,
                kglobalaccel_dir=kglobalaccel_dir,
                config_dir=config_dir,
                legacy_apps_dir=legacy_apps_dir,
                state_dir=eff_state_dir,
                force=force,
            )
    except LockTimeoutError as exc:
        return {
            "ok": False,
            "supported": kglobalaccel_reachable(runner),
            "active": False,
            "status": "error",
            "errorCode": "lock-busy",
            "stateDir": eff_state_dir,
            "message": str(exc),
        }
    except UnsafePathError as exc:
        return {
            "ok": False,
            "supported": kglobalaccel_reachable(runner),
            "active": False,
            "status": "error",
            "errorCode": "backup-failed",
            "stateDir": eff_state_dir,
            "message": str(exc),
        }


def _disable_super_launcher_locked(
    runner: DBusRunner,
    kglobalaccel_dir: str,
    config_dir: str,
    legacy_apps_dir: "str | None",
    state_dir: str,
    force: bool,
) -> dict:
    # Safe copy-only migration from legacy `<config_dir>/super_launcher_backup.json`
    # so disable/uninstall can restore prior KDE shortcuts without deleting pilot backups.
    state = migrate_legacy_backup_if_needed(state_dir, config_dir)
    prev = _valid_previous_owner(state.get("previousOwner")) if state else None
    reachable = kglobalaccel_reachable(runner)
    pre_owner = query_meta_owner(runner) if reachable else None
    our_active = bool(
        pre_owner
        and pre_owner.get("component") == COMPONENT_ID
        and pre_owner.get("action") == ACTION_ID
    )
    our_loaded = query_component_loaded(runner, COMPONENT_ID) if reachable else False

    # Mark pendingDisable durably before mutating KGlobalAccel so an unexpected
    # termination mid-disable can be cleanly resumed on next launch.
    if state is not None or our_active or our_loaded:
        pending_payload = dict(state or {})
        pending_payload["managed"] = False
        pending_payload["pendingDisable"] = True
        pending_payload["previousOwner"] = prev
        try:
            _save_state_payload(state_dir, pending_payload)
        except OSError:
            pass

    restored_owner = None
    removed_desktop = False

    if reachable and (our_active or our_loaded):
        _safe_teardown_our_component(runner)

    # Remove managed desktop entry ONLY if it is a non-symlink with our marker.
    removed_primary = remove_managed_desktop_entry(kglobalaccel_dir)
    removed_legacy = False
    if legacy_apps_dir and not _same_dir(legacy_apps_dir, kglobalaccel_dir):
        removed_legacy = remove_managed_desktop_entry(legacy_apps_dir)
    removed_desktop = removed_primary or removed_legacy

    # Verify our component no longer owns Meta when KGlobalAccel is reachable.
    still_ours = False
    if reachable:
        post_owner = query_meta_owner(runner)
        still_ours = bool(
            post_owner
            and post_owner.get("component") == COMPONENT_ID
            and post_owner.get("action") == ACTION_ID
        )
        if still_ours:
            return {
                "ok": False,
                "supported": True,
                "active": True,
                "status": "error",
                "errorCode": "disable-failed",
                "hasBackup": prev is not None,
                "previousOwner": prev,
                "pendingDisable": True,
                "removedDesktop": removed_desktop,
                "stateDir": state_dir,
                "message": "KGlobalAccel still reports QS-KDE owning Meta after unregister attempt.",
            }

    # Restore previously backed-up KDE shortcut owner (e.g. plasmashell).
    bpath = backup_file_path(state_dir)
    if prev is not None:
        if not reachable:
            return {
                "ok": False,
                "supported": False,
                "active": False,
                "status": "unavailable",
                "errorCode": "restore-unavailable",
                "hasBackup": True,
                "previousOwner": prev,
                "pendingDisable": True,
                "removedDesktop": removed_desktop,
                "stateDir": state_dir,
                "backupPath": bpath,
                "message": "KGlobalAccel is unavailable; removed managed desktop entry and preserved shortcut backup for restoration inside KDE.",
            }
        if _restore_backed_up_owner(runner, prev):
            restored_owner = prev
            _remove_state_file(state_dir)
        else:
            return {
                "ok": False,
                "supported": True,
                "active": False,
                "status": "restore-failed",
                "errorCode": "restore-failed",
                "hasBackup": True,
                "previousOwner": prev,
                "pendingDisable": True,
                "removedDesktop": removed_desktop,
                "stateDir": state_dir,
                "backupPath": bpath,
                "message": f"Unregistered QS-KDE shortcut, but failed to restore {prev.get('component', 'previous owner')}; backup preserved at {bpath}.",
            }
    else:
        # Clean disable with no foreign owner backup to keep.
        if reachable or force:
            _remove_state_file(state_dir)

    return {
        "ok": True,
        "supported": reachable,
        "active": False,
        "status": "disabled" if reachable else "unavailable",
        "errorCode": "" if reachable else "unavailable",
        "hasBackup": False,
        "pendingDisable": False,
        "removedDesktop": removed_desktop,
        "restoredOwner": restored_owner,
        "stateDir": state_dir,
        "message": (
            "Super (Meta) launcher shortcut disabled and prior KDE shortcut restored."
            if restored_owner
            else "Super (Meta) launcher shortcut disabled."
        ),
    }


def main(argv: "list[str] | None" = None) -> int:
    parser = argparse.ArgumentParser(description="QS-KDE native KGlobalAccel Super launcher helper")
    parser.add_argument("action", choices=("status", "enable", "disable"))
    parser.add_argument("--shell-dir", default="")
    parser.add_argument("--config-dir", default="")
    parser.add_argument("--state-dir", default="")
    parser.add_argument("--kglobalaccel-dir", default="")
    parser.add_argument("--apps-dir", default="")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    config_dir = args.config_dir or default_config_dir()
    state_dir = args.state_dir or default_state_dir()
    kglobalaccel_dir = args.kglobalaccel_dir or default_kglobalaccel_dir()
    legacy_apps_dir = args.apps_dir or default_applications_dir()
    shell_dir = args.shell_dir or os.path.abspath(
        os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..")
    )
    runner = DBusRunner()

    if args.action == "status":
        res = get_status(
            runner,
            config_dir=config_dir,
            state_dir=state_dir,
            shell_dir=shell_dir,
            kglobalaccel_dir=kglobalaccel_dir,
        )
    elif args.action == "enable":
        toggle_script = os.path.join(shell_dir, "services", "kwin", "scripts", "qs-kde-launcher-toggle.sh")
        res = enable_super_launcher(
            runner,
            toggle_script,
            kglobalaccel_dir,
            config_dir=config_dir,
            legacy_apps_dir=legacy_apps_dir,
            state_dir=state_dir,
            shell_dir=shell_dir,
        )
    else:
        res = disable_super_launcher(
            runner,
            kglobalaccel_dir,
            config_dir=config_dir,
            legacy_apps_dir=legacy_apps_dir,
            state_dir=state_dir,
            force=bool(args.force),
        )

    print(json.dumps(res))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
