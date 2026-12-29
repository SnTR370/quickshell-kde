#!/usr/bin/env python3
"""
Native KDE Plasma 6 / KWin / KGlobalAccelD modifier-only Super (Meta) launcher
shortcut manager for QS-KDE.

Mechanism (verified against KDE Plasma 6.8 KGlobalAccelD):
- KGlobalAccelD handles modifier-only `Qt::Key_Meta` (16777250 / 0x01000022)
  natively: pressing and releasing Super alone triggers the bound action, while
  pressing Super with any other key (Super+1..9, Super+V, Super+Tab, etc.)
  cancels the modifier-only state and dispatches the combination normally.
- Writes a managed X-KDE-GlobalAccel-CommandShortcut desktop entry into
  `$XDG_DATA_HOME/kglobalaccel/qs-kde-launcher-toggle.desktop` (the native
  `QStandardPaths::GenericDataLocation + "/kglobalaccel/"` directory that
  `GlobalShortcutsRegistry::createServiceActionComponent` loads directly
  without waiting on `KSycoca`, and reloads automatically across KWin restarts).
- Normalizes KGlobalAccel's 4-integer D-Bus `QKeySequence` wire representation
  (e.g. `[16777250, 0, 0, 0]`) so Meta detachment, conflict verification, and
  restoration preserve secondary bindings like `Alt+F1` accurately.
- Safety & crash-recovery invariants:
  1. Backup-before-mutation: queries KGlobalAccel for any existing Meta owner
     and atomically writes + fsyncs `<config-dir>/super_launcher_backup.json`
     BEFORE creating any desktop entry or modifying KGlobalAccel.
  2. Minimal conflict detachment: detaches ONLY standalone `Qt::Key_Meta`,
     preserving secondary bindings such as `Alt+F1` as well as `Meta+V` and
     `Meta+1..9`.
  3. Post-registration verification + rollback on failure: verifies BOTH
     `setShortcutKeys` / `shortcutKeys` assignment and `actionList` ownership;
     if any step fails, immediately unregisters QS-KDE, removes the managed
     desktop file, and restores the exact detached KDE binding.
  4. Honest restoration on disable/uninstall: refuses to delete symlinks or
     unmanaged files lacking `X-QS-KDE-Managed=true`, and preserves the backup
     file (returning `ok: false`) if KGlobalAccel restoration fails or is
     temporarily unreachable.
- Zero global input interception, zero privileged hooks, zero duplicate daemons.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

# Qt::Key_Meta (QKeySequence("Meta") in Qt 6 / KDE Plasma 6 KGlobalAccelD).
QT_KEY_META = 16777250
KEY_SEQUENCE_WIDTH = 4
SET_PRESENT = 2
NO_AUTOLOADING = 4
SET_FLAGS = SET_PRESENT | NO_AUTOLOADING

COMPONENT_ID = "qs-kde-launcher-toggle.desktop"
ACTION_ID = "_launch"
COMPONENT_FRIENDLY = "QS-KDE Launcher"
ACTION_FRIENDLY = "Toggle Application Launcher"
MANAGED_MARKER = "X-QS-KDE-Managed=true"
BACKUP_FILENAME = "super_launcher_backup.json"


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


def backup_file_path(config_dir: str) -> str:
    return os.path.join(config_dir, BACKUP_FILENAME)


def render_desktop_entry(toggle_script_path: str) -> str:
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
        "X-KDE-Shortcuts=Meta\n"
        f"{MANAGED_MARKER}\n"
    )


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
    # Match inner integer-list tuples `([16777250, 0, 0, 0],)` strictly without
    # matching the outer GVariant tuple-of-array wrapper.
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
        raise OSError(f"Refusing to overwrite symlink: {path}")
    parent = os.path.dirname(path)
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".qs-kde-tmp-", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_path, mode)
        os.replace(tmp_path, path)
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
    if not desktop_dir:
        return False
    dpath = desktop_entry_path(desktop_dir)
    if not is_managed_desktop_entry(dpath):
        return False
    try:
        os.unlink(dpath)
        return True
    except OSError:
        return False


def _same_dir(a: "str | None", b: "str | None") -> bool:
    if not a or not b:
        return False
    return os.path.normpath(os.path.abspath(a)) == os.path.normpath(os.path.abspath(b))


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


def load_backup(config_dir: str) -> "dict | None":
    path = backup_file_path(config_dir)
    if os.path.islink(path) or not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _restore_backed_up_owner(runner: DBusRunner, prev: dict) -> bool:
    comp = str(prev.get("component") or "").strip()
    act = str(prev.get("action") or "").strip()
    keys = prev.get("keys")
    if not comp or not act or not isinstance(keys, list) or not keys:
        return False
    quad = [
        comp,
        act,
        str(prev.get("componentFriendly") or comp),
        str(prev.get("actionFriendly") or act),
    ]
    cur_keys = query_action_keys(runner, quad)
    merged = normalize_key_sequences(list(keys) + list(cur_keys))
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
    return ok_rest


def _rollback_failed_enable(
    runner: DBusRunner,
    kglobalaccel_dir: str,
    config_dir: str,
    detached_owner: "dict | None",
    created_backup: bool,
    legacy_apps_dir: "str | None" = None,
) -> bool:
    """Undo partial mutations if enable_super_launcher fails mid-way."""
    runner.call(
        "org.kde.kglobalaccel",
        "/kglobalaccel",
        "org.kde.KGlobalAccel.unregister",
        [COMPONENT_ID, ACTION_ID],
    )
    remove_managed_desktop_entry(kglobalaccel_dir)
    if legacy_apps_dir and not _same_dir(legacy_apps_dir, kglobalaccel_dir):
        if remove_managed_desktop_entry(legacy_apps_dir):
            _refresh_sycoca_if_available(getattr(runner, "env", None))
    if detached_owner is None:
        if created_backup:
            bpath = backup_file_path(config_dir)
            try:
                if not os.path.islink(bpath) and os.path.isfile(bpath):
                    os.unlink(bpath)
            except OSError:
                pass
        return True
    restored = _restore_backed_up_owner(runner, detached_owner)
    if restored and created_backup:
        bpath = backup_file_path(config_dir)
        try:
            if not os.path.islink(bpath) and os.path.isfile(bpath):
                os.unlink(bpath)
        except OSError:
            pass
    return restored


def get_status(runner: DBusRunner, config_dir: str) -> dict:
    if not kglobalaccel_reachable(runner):
        return {
            "ok": True,
            "supported": False,
            "active": False,
            "status": "unavailable",
            "errorCode": "unavailable",
            "owner": None,
            "hasBackup": load_backup(config_dir) is not None,
            "message": "org.kde.kglobalaccel is not available on the session bus.",
        }

    owner = query_meta_owner(runner)
    is_ours = bool(
        owner
        and owner.get("component") == COMPONENT_ID
        and owner.get("action") == ACTION_ID
    )
    backup = load_backup(config_dir)
    if is_ours:
        status = "active"
        msg = "Super (Meta) launcher shortcut is active via KGlobalAccel."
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
        "hasBackup": backup is not None,
        "previousOwner": backup.get("previousOwner") if backup else None,
        "message": msg,
    }


def enable_super_launcher(
    runner: DBusRunner,
    toggle_script_path: str,
    kglobalaccel_dir: str,
    config_dir: str,
    legacy_apps_dir: "str | None" = None,
) -> dict:
    if not kglobalaccel_reachable(runner):
        return {
            "ok": False,
            "supported": False,
            "active": False,
            "status": "unavailable",
            "errorCode": "unavailable",
            "message": "KGlobalAccel is unavailable (requires a KDE Plasma / KWin session).",
        }

    # Pre-validate desktop entry content BEFORE touching backup or KGlobalAccel.
    desktop_content = render_desktop_entry(toggle_script_path)
    dpath = desktop_entry_path(kglobalaccel_dir)
    if os.path.lexists(dpath) and not is_managed_desktop_entry(dpath):
        return {
            "ok": False,
            "supported": True,
            "active": False,
            "status": "error",
            "errorCode": "unmanaged-file",
            "message": f"Refusing to overwrite unmanaged file or symlink at {dpath}.",
        }

    # 1. Read-only conflict inspection + DURABLE BACKUP BEFORE ANY MUTATION.
    conflict_resolved = False
    previous_owner = None
    owner_snapshot = None
    detached_owner = None
    created_backup = False
    existing_backup = load_backup(config_dir)
    owner = query_meta_owner(runner)
    foreign_quad = None
    remaining_keys = None

    if owner and not (owner["component"] == COMPONENT_ID and owner["action"] == ACTION_ID):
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
        if existing_backup is None:
            backup_payload = {
                "schema": 1,
                "previousOwner": owner_snapshot,
            }
            try:
                atomic_write_text(
                    backup_file_path(config_dir),
                    json.dumps(backup_payload, indent=2) + "\n",
                    mode=0o600,
                )
            except OSError as exc:
                return {
                    "ok": False,
                    "supported": True,
                    "active": False,
                    "status": "error",
                    "errorCode": "backup-failed",
                    "message": f"Failed to write shortcut backup before mutation: {exc}",
                }
            created_backup = True
            previous_owner = owner_snapshot
        else:
            previous_owner = existing_backup.get("previousOwner")
        remaining_keys = remove_meta_from_sequences(prev_keys)
    elif existing_backup is not None:
        previous_owner = existing_backup.get("previousOwner")

    # 2. Write the managed command-shortcut desktop entry into KGlobalAccel's
    #    native `$XDG_DATA_HOME/kglobalaccel/` directory (and clean any legacy
    #    marker-verified entry from `$XDG_DATA_HOME/applications/` so KSycoca
    #    never serves a stale duplicate).
    try:
        atomic_write_text(dpath, desktop_content, mode=0o644)
    except OSError as exc:
        if created_backup:
            try:
                os.unlink(backup_file_path(config_dir))
            except OSError:
                pass
        return {
            "ok": False,
            "supported": True,
            "active": False,
            "status": "error",
            "errorCode": "desktop-write-failed",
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
            if created_backup:
                try:
                    os.unlink(backup_file_path(config_dir))
                except OSError:
                    pass
            return {
                "ok": False,
                "supported": True,
                "active": False,
                "status": "conflict",
                "errorCode": "detach-failed",
                "owner": owner,
                "message": f"Failed to detach Meta from {owner['component']}: {err_detach.strip()}",
            }
        conflict_resolved = True
        detached_owner = owner_snapshot

    # 4. Register QS-KDE Launcher command shortcut and bind Meta (16777250).
    our_quad = [COMPONENT_ID, ACTION_ID, COMPONENT_FRIENDLY, ACTION_FRIENDLY]
    ok_reg, _, err_reg = runner.call(
        "org.kde.kglobalaccel",
        "/kglobalaccel",
        "org.kde.KGlobalAccel.doRegister",
        [format_gvariant_string_list(our_quad)],
    )
    if not ok_reg:
        rolled_back = _rollback_failed_enable(
            runner, kglobalaccel_dir, config_dir, detached_owner, created_backup, legacy_apps_dir
        )
        return {
            "ok": False,
            "supported": True,
            "active": False,
            "status": "error",
            "errorCode": "register-failed",
            "rolledBack": rolled_back,
            "hasBackup": load_backup(config_dir) is not None,
            "message": f"KGlobalAccel doRegister failed (prior shortcut {'restored' if rolled_back else 'backup preserved'}): {err_reg.strip()}",
        }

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
            runner, kglobalaccel_dir, config_dir, detached_owner, created_backup, legacy_apps_dir
        )
        return {
            "ok": False,
            "supported": True,
            "active": False,
            "status": "error",
            "errorCode": "assign-failed",
            "rolledBack": rolled_back,
            "hasBackup": load_backup(config_dir) is not None,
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
            runner, kglobalaccel_dir, config_dir, detached_owner, created_backup, legacy_apps_dir
        )
        return {
            "ok": False,
            "supported": True,
            "active": False,
            "status": "conflict" if post_owner else "error",
            "errorCode": "assign-rejected",
            "owner": post_owner,
            "rolledBack": rolled_back,
            "hasBackup": load_backup(config_dir) is not None,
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
        "hasBackup": load_backup(config_dir) is not None,
        "desktopPath": dpath,
        "message": "Super (Meta) launcher shortcut enabled via KGlobalAccel.",
    }


def disable_super_launcher(
    runner: DBusRunner,
    kglobalaccel_dir: str,
    config_dir: str,
    legacy_apps_dir: "str | None" = None,
) -> dict:
    reachable = kglobalaccel_reachable(runner)
    restored_owner = None
    removed_desktop = False

    if reachable:
        runner.call(
            "org.kde.kglobalaccel",
            "/kglobalaccel",
            "org.kde.KGlobalAccel.unregister",
            [COMPONENT_ID, ACTION_ID],
        )

    # Remove managed desktop entry ONLY if it is a non-symlink with our marker.
    removed_primary = remove_managed_desktop_entry(kglobalaccel_dir)
    removed_legacy = False
    if legacy_apps_dir and not _same_dir(legacy_apps_dir, kglobalaccel_dir):
        removed_legacy = remove_managed_desktop_entry(legacy_apps_dir)
    removed_desktop = removed_primary or removed_legacy

    # Restore previously backed-up KDE shortcut owner (e.g. plasmashell).
    bpath = backup_file_path(config_dir)
    backup = load_backup(config_dir)
    if backup and isinstance(backup.get("previousOwner"), dict):
        if not reachable:
            return {
                "ok": False,
                "supported": False,
                "active": False,
                "status": "unavailable",
                "errorCode": "restore-unavailable",
                "hasBackup": True,
                "previousOwner": backup.get("previousOwner"),
                "removedDesktop": removed_desktop,
                "message": "KGlobalAccel is unavailable; removed managed desktop entry and preserved shortcut backup for restoration inside KDE.",
            }
        prev = backup["previousOwner"]
        if _restore_backed_up_owner(runner, prev):
            restored_owner = prev
            try:
                if not os.path.islink(bpath) and os.path.isfile(bpath):
                    os.unlink(bpath)
            except OSError:
                pass
        else:
            return {
                "ok": False,
                "supported": True,
                "active": False,
                "status": "restore-failed",
                "errorCode": "restore-failed",
                "hasBackup": True,
                "previousOwner": prev,
                "removedDesktop": removed_desktop,
                "message": f"Unregistered QS-KDE shortcut, but failed to restore {prev.get('component', 'previous owner')}; backup preserved at {bpath}.",
            }
    elif not os.path.islink(bpath) and os.path.isfile(bpath) and not backup:
        try:
            os.unlink(bpath)
        except OSError:
            pass

    return {
        "ok": True,
        "supported": reachable,
        "active": False,
        "status": "disabled" if reachable else "unavailable",
        "errorCode": "" if reachable else "unavailable",
        "hasBackup": False,
        "removedDesktop": removed_desktop,
        "restoredOwner": restored_owner,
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
    parser.add_argument("--kglobalaccel-dir", default="")
    parser.add_argument("--apps-dir", default="")
    args = parser.parse_args(argv)

    config_dir = args.config_dir or default_config_dir()
    kglobalaccel_dir = args.kglobalaccel_dir or default_kglobalaccel_dir()
    legacy_apps_dir = args.apps_dir or default_applications_dir()
    runner = DBusRunner()

    if args.action == "status":
        res = get_status(runner, config_dir)
    elif args.action == "enable":
        shell_dir = args.shell_dir or os.path.abspath(
            os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..")
        )
        toggle_script = os.path.join(shell_dir, "services", "kwin", "scripts", "qs-kde-launcher-toggle.sh")
        res = enable_super_launcher(
            runner,
            toggle_script,
            kglobalaccel_dir,
            config_dir,
            legacy_apps_dir=legacy_apps_dir,
        )
    else:
        res = disable_super_launcher(
            runner,
            kglobalaccel_dir,
            config_dir,
            legacy_apps_dir=legacy_apps_dir,
        )

    print(json.dumps(res))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
