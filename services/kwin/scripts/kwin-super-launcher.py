#!/usr/bin/env python3
"""
Native KDE Plasma 6 / KWin / KGlobalAccelD modifier-only Super (Meta) launcher
shortcut manager for QS-KDE.

Mechanism (verified against KDE Plasma 6.8 KGlobalAccelD):
- KGlobalAccelD handles modifier-only `Qt::Key_Meta` (16777250 / 0x01000022)
  natively: pressing and releasing Super alone triggers the bound action, while
  pressing Super with any other key (Super+1..9, Super+V, Super+Tab, etc.)
  cancels the modifier-only state and dispatches the combination normally.
- Registers a managed X-KDE-GlobalAccel-CommandShortcut desktop entry pointing
  to `qs-kde-launcher-toggle.sh` (which triggers Quickshell's `launcher` IPC
  handler on the active KWin output regardless of Top Bar visibility).
- Conflict handling & restoration: before claiming `Meta`, queries KGlobalAccel
  for any existing action owning `Meta` (typically `plasmashell` /
  `activate application launcher`), persists its exact shortcut key list to
  `<config-dir>/super_launcher_backup.json`, detaches ONLY `Meta` (preserving
  secondary bindings such as `Alt+F1`), and restores the exact prior binding
  when disabled.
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
SET_PRESENT = 2
NO_AUTOLOADING = 4
SET_FLAGS = SET_PRESENT | NO_AUTOLOADING

COMPONENT_ID = "qs-kde-launcher-toggle.desktop"
ACTION_ID = "_launch"
COMPONENT_FRIENDLY = "QS-KDE Launcher"
ACTION_FRIENDLY = "Toggle Application Launcher"
MANAGED_MARKER = "X-QS-KDE-Managed=true"
BACKUP_FILENAME = "super_launcher_backup.json"


def default_applications_dir(env: "dict | None" = None) -> str:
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


def desktop_entry_path(apps_dir: str) -> str:
    return os.path.join(apps_dir, COMPONENT_ID)


def backup_file_path(config_dir: str) -> str:
    return os.path.join(config_dir, BACKUP_FILENAME)


def render_desktop_entry(toggle_script_path: str) -> str:
    exec_path = str(toggle_script_path).strip()
    if not exec_path or any(ch in exec_path for ch in ("\n", "\r", '"')):
        raise ValueError(f"Unsafe toggle script path: {exec_path!r}")
    # Quote Exec path if it contains whitespace per Desktop Entry Spec.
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


def format_gvariant_string_list(items: list[str]) -> str:
    escaped = []
    for item in items:
        s = str(item).replace("\\", "\\\\").replace("'", "\\'")
        escaped.append(f"'{s}'")
    return "[" + ", ".join(escaped) + "]"


def format_gvariant_key_sequences(sequences: list[list[int]]) -> str:
    if not sequences:
        return "@a(ai) []"
    parts = []
    for seq in sequences:
        nums = ", ".join(str(int(k)) for k in seq)
        parts.append(f"([{nums}],)")
    return "[" + ", ".join(parts) + "]"


def parse_gvariant_action_list(output: str) -> list[str]:
    """Parse gdbus output of KGlobalAccel.actionList((ai)) -> (['comp', 'act', 'compFriendly', 'actFriendly'],)."""
    text = (output or "").strip()
    if not text or "@as []" in text or "([],)" in text:
        return []
    matches = re.findall(r"'((?:[^'\\]|\\.)*)'", text)
    return [m.replace("\\'", "'").replace("\\\\", "\\") for m in matches]


def parse_gvariant_key_sequences(output: str) -> list[list[int]]:
    """Parse gdbus output of KGlobalAccel.shortcutKeys(as) -> ([([16777250],), ([134217776],)],)."""
    text = (output or "").strip()
    if not text or "@a(ai) []" in text:
        return []
    seqs = []
    # Match inner integer-list tuples `([16777250],)` strictly without matching
    # the outer GVariant tuple-of-array wrapper `([([16777250],)],)`.
    for m in re.finditer(r"\(\[\s*([0-9,\s]+?)\s*\]\s*,?\)", text):
        inner = m.group(1).strip()
        if not inner:
            continue
        nums = [int(x.strip()) for x in inner.split(",") if x.strip()]
        if nums:
            seqs.append(nums)
    return seqs


def remove_meta_from_sequences(sequences: list[list[int]]) -> list[list[int]]:
    """Remove only standalone modifier-only Meta ([16777250]), preserving all
    other bindings such as Alt+F1 or Meta+1..9."""
    return [list(seq) for seq in sequences if list(seq) != [QT_KEY_META]]


def atomic_write_text(path: str, content: str, mode: int = 0o644) -> None:
    parent = os.path.dirname(path)
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".qs-kde-tmp-", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.chmod(tmp_path, mode)
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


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
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def get_status(runner: DBusRunner, config_dir: str) -> dict:
    if not kglobalaccel_reachable(runner):
        return {
            "ok": True,
            "supported": False,
            "active": False,
            "status": "unavailable",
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
        "owner": owner,
        "hasBackup": backup is not None,
        "previousOwner": backup.get("previousOwner") if backup else None,
        "message": msg,
    }


def enable_super_launcher(
    runner: DBusRunner,
    toggle_script_path: str,
    apps_dir: str,
    config_dir: str,
) -> dict:
    if not kglobalaccel_reachable(runner):
        return {
            "ok": False,
            "supported": False,
            "active": False,
            "status": "unavailable",
            "message": "KGlobalAccel is unavailable (requires a KDE Plasma / KWin session).",
        }

    # 1. Write the managed command-shortcut desktop entry.
    dpath = desktop_entry_path(apps_dir)
    atomic_write_text(dpath, render_desktop_entry(toggle_script_path), mode=0o644)

    # 2. Detect existing owner of modifier-only Meta and back it up before
    #    detaching ONLY Meta (preserving e.g. Alt+F1).
    conflict_resolved = False
    previous_owner = None
    existing_backup = load_backup(config_dir)
    owner = query_meta_owner(runner)

    if owner and not (owner["component"] == COMPONENT_ID and owner["action"] == ACTION_ID):
        action_quad = [
            owner["component"],
            owner["action"],
            owner["componentFriendly"],
            owner["actionFriendly"],
        ]
        prev_keys = query_action_keys(runner, action_quad)
        if not prev_keys:
            prev_keys = [[QT_KEY_META]]
        if existing_backup is None:
            backup_payload = {
                "schema": 1,
                "previousOwner": {
                    "component": owner["component"],
                    "action": owner["action"],
                    "componentFriendly": owner["componentFriendly"],
                    "actionFriendly": owner["actionFriendly"],
                    "keys": prev_keys,
                },
            }
            atomic_write_text(
                backup_file_path(config_dir),
                json.dumps(backup_payload, indent=2) + "\n",
                mode=0o600,
            )
            previous_owner = backup_payload["previousOwner"]
        else:
            previous_owner = existing_backup.get("previousOwner")

        remaining_keys = remove_meta_from_sequences(prev_keys)
        ok_detach, _, err_detach = runner.call(
            "org.kde.kglobalaccel",
            "/kglobalaccel",
            "org.kde.KGlobalAccel.setForeignShortcutKeys",
            [
                format_gvariant_string_list(action_quad),
                format_gvariant_key_sequences(remaining_keys),
            ],
        )
        if not ok_detach:
            return {
                "ok": False,
                "supported": True,
                "active": False,
                "status": "conflict",
                "owner": owner,
                "message": f"Failed to detach Meta from {owner['component']}: {err_detach.strip()}",
            }
        conflict_resolved = True
    elif existing_backup is not None:
        previous_owner = existing_backup.get("previousOwner")

    # 3. Register QS-KDE Launcher command shortcut and bind Meta (16777250).
    our_quad = [COMPONENT_ID, ACTION_ID, COMPONENT_FRIENDLY, ACTION_FRIENDLY]
    ok_reg, _, err_reg = runner.call(
        "org.kde.kglobalaccel",
        "/kglobalaccel",
        "org.kde.KGlobalAccel.doRegister",
        [format_gvariant_string_list(our_quad)],
    )
    if not ok_reg:
        return {
            "ok": False,
            "supported": True,
            "active": False,
            "status": "error",
            "message": f"KGlobalAccel doRegister failed: {err_reg.strip()}",
        }

    ok_set, _, err_set = runner.call(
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
        return {
            "ok": False,
            "supported": True,
            "active": False,
            "status": "error",
            "message": f"KGlobalAccel setShortcutKeys failed: {err_set.strip()}",
        }

    return {
        "ok": True,
        "supported": True,
        "active": True,
        "status": "active",
        "conflictResolved": conflict_resolved,
        "previousOwner": previous_owner,
        "message": "Super (Meta) launcher shortcut enabled via KGlobalAccel.",
    }


def disable_super_launcher(
    runner: DBusRunner,
    apps_dir: str,
    config_dir: str,
) -> dict:
    reachable = kglobalaccel_reachable(runner)
    restored_owner = None

    if reachable:
        runner.call(
            "org.kde.kglobalaccel",
            "/kglobalaccel",
            "org.kde.KGlobalAccel.unregister",
            [COMPONENT_ID, ACTION_ID],
        )

    # Remove managed desktop entry ONLY if we own it.
    dpath = desktop_entry_path(apps_dir)
    if os.path.isfile(dpath):
        try:
            with open(dpath, "r", encoding="utf-8", errors="ignore") as fh:
                content = fh.read()
            if MANAGED_MARKER in content:
                os.unlink(dpath)
        except OSError:
            pass

    # Restore previously backed-up KDE shortcut owner (e.g. plasmashell).
    bpath = backup_file_path(config_dir)
    backup = load_backup(config_dir)
    if backup and isinstance(backup.get("previousOwner"), dict) and reachable:
        prev = backup["previousOwner"]
        comp = str(prev.get("component") or "").strip()
        act = str(prev.get("action") or "").strip()
        keys = prev.get("keys")
        if comp and act and isinstance(keys, list) and keys:
            quad = [
                comp,
                act,
                str(prev.get("componentFriendly") or comp),
                str(prev.get("actionFriendly") or act),
            ]
            # Merge backed-up Meta with any current shortcuts still on that action.
            cur_keys = query_action_keys(runner, quad)
            merged = []
            for seq in list(keys) + list(cur_keys):
                if isinstance(seq, list) and seq and seq not in merged:
                    merged.append([int(k) for k in seq])
            ok_rest, _, _ = runner.call(
                "org.kde.kglobalaccel",
                "/kglobalaccel",
                "org.kde.KGlobalAccel.setForeignShortcutKeys",
                [
                    format_gvariant_string_list(quad),
                    format_gvariant_key_sequences(merged),
                ],
            )
            if ok_rest:
                restored_owner = prev
                try:
                    os.unlink(bpath)
                except OSError:
                    pass
    elif os.path.isfile(bpath) and not backup:
        try:
            os.unlink(bpath)
        except OSError:
            pass

    return {
        "ok": True,
        "supported": reachable,
        "active": False,
        "status": "disabled" if reachable else "unavailable",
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
    parser.add_argument("--apps-dir", default="")
    args = parser.parse_args(argv)

    config_dir = args.config_dir or default_config_dir()
    apps_dir = args.apps_dir or default_applications_dir()
    runner = DBusRunner()

    if args.action == "status":
        res = get_status(runner, config_dir)
    elif args.action == "enable":
        shell_dir = args.shell_dir or os.path.abspath(
            os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..")
        )
        toggle_script = os.path.join(shell_dir, "services", "kwin", "scripts", "qs-kde-launcher-toggle.sh")
        res = enable_super_launcher(runner, toggle_script, apps_dir, config_dir)
    else:
        res = disable_super_launcher(runner, apps_dir, config_dir)

    print(json.dumps(res))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
