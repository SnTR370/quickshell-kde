#!/usr/bin/env python3
"""
Focused regression suite for QS-KDE ab.0.2 Daily Experience Update.

Covers every subsystem added or updated across Phases 1 through 9:
  1. Native Super (Meta) Launcher shortcut registration, conflict backup, and restoration.
  2. Native KDE Klipper Super+V clipboard policy & zero-logging privacy contract.
  3. Independent Top Bar module visibility with zero layout gaps.
  4. Launcher placement (centered & dock-attached with fallback), scale, and visual polish.
  5. Unified surface appearance (Global Opacity, per-surface overrides, ab.0.1 lossless migration).
  6. English & Turkish localization engine, 100% key/placeholder parity, QML key audit, and .desktop i18n.
  7. Local-first MPRIS media selection policy & KDE Connect remote handling.
  8. Shared Slider interaction math, grab retention, async echo isolation, and keyboard/wheel support.
  9. ab.0.2 release.json metadata, bilingual release notes, and Arena Installer source inclusion.

SAFE-BY-DEFAULT: Executes pure Python mocks, Node `vm` policy tests, static contracts,
and `qmllint`. Never launches Quickshell, KWin, or live host D-Bus calls.
"""

import glob
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel: str) -> str:
    with open(os.path.join(REPO, rel), encoding="utf-8") as fh:
        return fh.read()


def load_py_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(REPO, rel_path))
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def run_node_module(rel_js: str, script_body: str, extra_modules: dict = None):
    node = shutil.which("node")
    if not node:
        raise unittest.SkipTest("node not installed")
    extra_loaders = []
    for var_name, extra_rel in (extra_modules or {}).items():
        extra_path = os.path.join(REPO, extra_rel)
        extra_loaders.append(
            f"const {var_name} = {{ Object, Math, Number, String, Boolean, Array, RegExp, isFinite, parseInt, parseFloat }};\n"
            f"vm.createContext({var_name});\n"
            f"vm.runInContext(fs.readFileSync({json.dumps(extra_path)}, 'utf8').replace(/^\\.pragma.*$/m, ''), {var_name});\n"
        )
    driver = (
        "const fs = require('fs'), vm = require('vm');\n"
        + "".join(extra_loaders)
        + "const ctx = { Object, Math, Number, String, Boolean, Array, RegExp, isFinite, parseInt, parseFloat };\n"
        + "vm.createContext(ctx);\n"
        + "vm.runInContext(fs.readFileSync(process.argv[1], 'utf8').replace(/^\\.pragma.*$/m, ''), ctx);\n"
        + "const M = ctx;\n"
        + script_body
    )
    proc = subprocess.run(
        [node, "-e", driver, os.path.join(REPO, rel_js)],
        capture_output=True,
        text=True,
        timeout=20,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node failed for {rel_js}:\n{proc.stderr}")
    return json.loads(proc.stdout)


# =============================================================================
# PHASE 1.1 — SUPER / META LAUNCHER SHORTCUT
# =============================================================================
class TestSuperLauncherShortcut(unittest.TestCase):
    def test_01_enable_backs_up_conflict_preserves_alt_f1_meta_combos_and_disable_restores(self):
        mod = load_py_module("kwin_super_launcher", "services/kwin/scripts/kwin-super-launcher.py")
        meta = mod.QT_KEY_META
        alt_f1 = 150994992
        meta_1 = 268435505
        meta_v = 268435542

        # Simulated KDE Plasma 6.8 KGlobalAccelD state using REAL 4-integer
        # zero-padded QKeySequence wire tuples and Turkish UTF-8 friendly names!
        state = {
            ("plasmashell", "activate application launcher"): [[meta, 0, 0, 0], [alt_f1, 0, 0, 0]],
            ("plasmashell", "activate task manager entry 1"): [[meta_1, 0, 0, 0]],
            ("plasmashell", "show-on-mouse-pos"): [[meta_v, 0, 0, 0]],
        }
        registered = set()
        loaded_components = set()
        call_log = []

        def format_raw_4int(seqs):
            if not seqs:
                return "@a(ai) []"
            return "[" + ", ".join("([" + ", ".join(str(x) for x in s) + "],)" for s in seqs) + "]"

        class FakeDBusRunner:
            def available(self) -> bool:
                return True

            def call(self, dest, obj_path, method, args, timeout=5):
                call_log.append((method, list(args)))
                if method == "org.freedesktop.DBus.NameHasOwner":
                    return True, "(true,)", ""
                if method == "org.kde.KGlobalAccel.getComponent":
                    comp = args[0]
                    if comp in loaded_components:
                        return True, f"(objectpath '/component/{comp.replace('.', '_')}',)", ""
                    return False, "", "no such component"
                if method == "org.kde.KGlobalAccel.actionList":
                    for (comp, act), seqs in state.items():
                        if any(mod.normalize_key_sequence(s) == [meta] for s in seqs):
                            return True, f"(['{comp}', '{act}', 'plasmashell', 'Uygulama Başlatıcısını Etkinleştir'],)", ""
                    return True, "(@as [],)", ""
                if method == "org.kde.KGlobalAccel.shortcutKeys":
                    fields = mod.parse_gvariant_action_list(args[0])
                    seqs = state.get((fields[0], fields[1]), [])
                    return True, f"({format_raw_4int(seqs)},)", ""
                if method == "org.kde.KGlobalAccel.setForeignShortcutKeys":
                    fields = mod.parse_gvariant_action_list(args[0])
                    new_seqs = mod.parse_gvariant_key_sequences(args[1])
                    state[(fields[0], fields[1])] = [s + [0] * (4 - len(s)) for s in new_seqs]
                    return True, "()", ""
                if method == "org.kde.KGlobalAccel.setShortcutKeys":
                    fields = mod.parse_gvariant_action_list(args[0])
                    new_seqs = mod.parse_gvariant_key_sequences(args[1])
                    # Mirror real KGlobalAccelD: reject Meta if another action still owns it!
                    for (comp, act), seqs in state.items():
                        if (comp, act) != (fields[0], fields[1]):
                            if any(mod.normalize_key_sequence(s) == [meta] for s in seqs):
                                return True, "(@a(ai) [],)", ""
                    padded = [s + [0] * (4 - len(s)) for s in new_seqs]
                    state[(fields[0], fields[1])] = padded
                    return True, f"({format_raw_4int(padded)},)", ""
                if method == "org.kde.KGlobalAccel.doRegister":
                    fields = mod.parse_gvariant_action_list(args[0])
                    comp, act = fields[0], fields[1]
                    if comp == mod.COMPONENT_ID and comp not in loaded_components:
                        # Mirror upstream kglobalacceld 6.8.4 bug: calling doRegister
                        # with "_launch" on an unloaded KServiceActionComponent collides
                        # with loadSettings() and leaks a duplicate GlobalShortcut!
                        if act == mod.ACTION_ID:
                            raise AssertionError(
                                "UAF regression: doRegister('_launch') called while component was unloaded!"
                            )
                        loaded_components.add(comp)
                        registered.add((comp, mod.ACTION_ID))
                    registered.add((comp, act))
                    return True, "()", ""
                if method == "org.kde.KGlobalAccel.unregister":
                    registered.discard((args[0], args[1]))
                    state.pop((args[0], args[1]), None)
                    if args[0] == mod.COMPONENT_ID and args[1] == mod.ACTION_ID:
                        loaded_components.discard(args[0])
                    return True, "(true,)", ""
                return False, "", f"unexpected method {method}"

        runner = FakeDBusRunner()
        with tempfile.TemporaryDirectory(prefix="qskde-super-test-") as tmp:
            kga_dir = os.path.join(tmp, "kglobalaccel")
            legacy_apps_dir = os.path.join(tmp, "applications")
            cfg_dir = os.path.join(tmp, "config")
            # Seed a legacy managed file under applications/ to confirm cleanup
            os.makedirs(legacy_apps_dir, exist_ok=True)
            legacy_desk = mod.desktop_entry_path(legacy_apps_dir)
            with open(legacy_desk, "w", encoding="utf-8") as fh:
                fh.write(mod.render_desktop_entry("/old/toggle.sh"))

            with mock.patch.object(mod, "_refresh_sycoca_if_available") as mock_sycoca:
                res_en = mod.enable_super_launcher(
                    runner,
                    "/opt/qskde/qs-kde-launcher-toggle.sh",
                    kga_dir,
                    cfg_dir,
                    legacy_apps_dir=legacy_apps_dir,
                )
            self.assertTrue(res_en["ok"], res_en)
            self.assertEqual(res_en["status"], "active")
            self.assertEqual(res_en["errorCode"], "")
            self.assertTrue(res_en["conflictResolved"])
            mock_sycoca.assert_called_once()
            self.assertFalse(os.path.exists(legacy_desk), "Legacy managed applications/ desktop file must be removed")

            # QS-KDE now owns Meta
            self.assertEqual(
                mod.normalize_key_sequences(state[(mod.COMPONENT_ID, mod.ACTION_ID)]),
                [[meta]],
            )
            # plasmashell lost ONLY Meta; Alt+F1, Meta+1, and Meta+V stayed intact!
            self.assertEqual(
                mod.normalize_key_sequences(state[("plasmashell", "activate application launcher")]),
                [[alt_f1]],
            )
            self.assertEqual(
                mod.normalize_key_sequences(state[("plasmashell", "activate task manager entry 1")]),
                [[meta_1]],
            )
            self.assertEqual(
                mod.normalize_key_sequences(state[("plasmashell", "show-on-mouse-pos")]),
                [[meta_v]],
            )

            # Backup recorded normalized prior Meta owner + localized friendly name
            bpath = mod.backup_file_path(cfg_dir)
            self.assertTrue(os.path.isfile(bpath))
            with open(bpath, encoding="utf-8") as fh:
                backup = json.load(fh)
            self.assertEqual(backup["previousOwner"]["component"], "plasmashell")
            self.assertEqual(backup["previousOwner"]["actionFriendly"], "Uygulama Başlatıcısını Etkinleştir")
            self.assertEqual(backup["previousOwner"]["keys"], [[meta], [alt_f1]])

            # Canonical managed desktop file exists under kglobalaccel/, is
            # executable (0755), omits X-KDE-Shortcuts (no loadSettings UAF),
            # and carries our ownership marker.
            desk = mod.desktop_entry_path(kga_dir)
            self.assertTrue(os.path.isfile(desk))
            self.assertTrue(os.stat(desk).st_mode & stat.S_IXUSR, "Managed desktop entry must be executable (0755)")
            with open(desk, encoding="utf-8") as fh:
                desk_text = fh.read()
            self.assertIn(mod.MANAGED_MARKER, desk_text)
            self.assertIn("X-KDE-GlobalAccel-CommandShortcut=true", desk_text)
            self.assertNotIn("X-KDE-Shortcuts", desk_text)

            # Default directory helper points to $XDG_DATA_HOME/kglobalaccel
            self.assertEqual(
                mod.default_kglobalaccel_dir({"XDG_DATA_HOME": "/tmp/custom-data"}),
                "/tmp/custom-data/kglobalaccel",
            )

            # Status reports active
            res_st = mod.get_status(runner, cfg_dir)
            self.assertEqual(res_st["status"], "active")

            # Disable clears keys BEFORE unregistering, restores Meta back to
            # plasmashell alongside Alt+F1, and removes managed files.
            call_log.clear()
            res_dis = mod.disable_super_launcher(runner, kga_dir, cfg_dir, legacy_apps_dir=legacy_apps_dir)
            self.assertTrue(res_dis["ok"], res_dis)
            self.assertEqual(res_dis["status"], "disabled")
            clear_idx = next(
                (i for i, (m, a) in enumerate(call_log)
                 if m == "org.kde.KGlobalAccel.setShortcutKeys" and "@a(ai) []" in a[1]),
                -1,
            )
            unreg_idx = next(
                (i for i, (m, a) in enumerate(call_log)
                 if m == "org.kde.KGlobalAccel.unregister" and a == [mod.COMPONENT_ID, mod.ACTION_ID]),
                -1,
            )
            self.assertNotEqual(clear_idx, -1, "Disable must clear shortcut keys before unregister")
            self.assertNotEqual(unreg_idx, -1, "Disable must unregister _launch")
            self.assertLess(clear_idx, unreg_idx, "setShortcutKeys([]) must precede unregister(_launch)")
            self.assertEqual(
                sorted(mod.normalize_key_sequences(state[("plasmashell", "activate application launcher")])),
                sorted([[alt_f1], [meta]]),
            )
            self.assertFalse(os.path.exists(bpath))
            self.assertFalse(os.path.exists(desk))

    def test_02_unmanaged_desktop_file_is_never_deleted_and_shell_ipc_wired(self):
        mod = load_py_module("kwin_super_launcher_safe", "services/kwin/scripts/kwin-super-launcher.py")

        class OfflineRunner:
            def available(self) -> bool:
                return False

            def call(self, *args, **kwargs):
                return False, "", "offline"

        with tempfile.TemporaryDirectory(prefix="qskde-super-unmanaged-") as tmp:
            kga_dir = os.path.join(tmp, "kglobalaccel")
            apps_dir = os.path.join(tmp, "applications")
            cfg_dir = os.path.join(tmp, "config")
            desk = mod.desktop_entry_path(kga_dir)
            os.makedirs(kga_dir, exist_ok=True)
            with open(desk, "w", encoding="utf-8") as fh:
                fh.write("[Desktop Entry]\nName=Foreign User File\n")
            res = mod.disable_super_launcher(OfflineRunner(), kga_dir, cfg_dir, legacy_apps_dir=apps_dir)
            self.assertEqual(res["status"], "unavailable")
            self.assertTrue(os.path.isfile(desk), "Must never delete unmanaged desktop file")

        # GVariant parser handles both single-quoted and double-quoted strings (apostrophes in localized labels)
        self.assertEqual(
            mod.parse_gvariant_action_list('(["plasmashell", "activate", "Plasma", "Uygulama\'yı Aç"],)'),
            ["plasmashell", "activate", "Plasma", "Uygulama'yı Aç"],
        )
        # Key sequence normalization strips 4-int zero padding and strips standalone Meta only
        self.assertEqual(
            mod.remove_meta_from_sequences([[mod.QT_KEY_META, 0, 0, 0], [150994992, 0, 0, 0]]),
            [[150994992]],
        )
        self.assertEqual(
            mod.format_gvariant_key_sequences([[mod.QT_KEY_META]]),
            f"[([{mod.QT_KEY_META}, 0, 0, 0],)]",
        )

        # Toggle helper script is executable and routes to Quickshell IPC with active monitor
        toggle_path = os.path.join(REPO, "services/kwin/scripts/qs-kde-launcher-toggle.sh")
        self.assertTrue(os.stat(toggle_path).st_mode & stat.S_IXUSR)
        toggle_src = read("services/kwin/scripts/qs-kde-launcher-toggle.sh")
        self.assertIn("org.kde.KWin.activeOutputName", toggle_src)
        self.assertIn("call launcher toggle", toggle_src)

        shell_src = read("shell.qml")
        self.assertIn('target: "launcher"', shell_src)
        self.assertIn("function toggle(outputName: string)", shell_src)
        self.assertIn("ShortcutService", shell_src)

    def test_03_backup_before_mutation_rollback_on_failure_and_uninstall_cleanup(self):
        mod = load_py_module("kwin_super_launcher_audit", "services/kwin/scripts/kwin-super-launcher.py")
        meta = mod.QT_KEY_META
        alt_f1 = 150994992

        # 1. Silent KGlobalAccelD rejection (doRegister / setShortcutKeys return ok with
        #    empty @a(ai) [] — the exact failure mode when .desktop discovery failed)
        #    MUST write backup BEFORE detaching prior owner, roll back plasmashell's
        #    Meta + Alt+F1, delete the managed desktop entry, and emit assign-rejected!
        state = {("plasmashell", "activate application launcher"): [[meta, 0, 0, 0], [alt_f1, 0, 0, 0]]}
        backup_existed_before_detach = {"seen": False}

        with tempfile.TemporaryDirectory(prefix="qskde-super-rollback-") as tmp:
            kga_dir = os.path.join(tmp, "kglobalaccel")
            cfg_dir = os.path.join(tmp, "config")
            bpath = mod.backup_file_path(cfg_dir)

            loaded_set = set()

            class SilentRejectRunner:
                def available(self) -> bool:
                    return True

                def call(self, dest, obj_path, method, args, timeout=5):
                    if method == "org.freedesktop.DBus.NameHasOwner":
                        return True, "(true,)", ""
                    if method == "org.kde.KGlobalAccel.getComponent":
                        if args[0] in loaded_set:
                            return True, f"(objectpath '/component/{args[0].replace('.', '_')}',)", ""
                        return False, "", "no such component"
                    if method == "org.kde.KGlobalAccel.actionList":
                        for (comp, act), seqs in state.items():
                            if any(mod.normalize_key_sequence(s) == [meta] for s in seqs):
                                return True, f"(['{comp}', '{act}', 'Plasma', 'Activate Launcher'],)", ""
                        return True, "(@as [],)", ""
                    if method == "org.kde.KGlobalAccel.shortcutKeys":
                        fields = mod.parse_gvariant_action_list(args[0])
                        seqs = state.get((fields[0], fields[1]), [])
                        return True, f"({mod.format_gvariant_key_sequences(seqs)},)", ""
                    if method == "org.kde.KGlobalAccel.setForeignShortcutKeys":
                        fields = mod.parse_gvariant_action_list(args[0])
                        new_seqs = mod.parse_gvariant_key_sequences(args[1])
                        if [meta] not in new_seqs:
                            backup_existed_before_detach["seen"] = os.path.isfile(bpath)
                        state[(fields[0], fields[1])] = new_seqs
                        return True, "()", ""
                    if method == "org.kde.KGlobalAccel.doRegister":
                        fields = mod.parse_gvariant_action_list(args[0])
                        loaded_set.add(fields[0])
                        return True, "()", ""
                    if method == "org.kde.KGlobalAccel.setShortcutKeys":
                        # Mirrors real KGlobalAccelD returning empty list on silent rejection
                        return True, "(@a(ai) [],)", ""
                    if method == "org.kde.KGlobalAccel.unregister":
                        if len(args) >= 2 and args[1] == mod.ACTION_ID:
                            loaded_set.discard(args[0])
                        return True, "(true,)", ""
                    return False, "", f"unexpected {method}"

            res_rej = mod.enable_super_launcher(SilentRejectRunner(), "/opt/qskde/toggle.sh", kga_dir, cfg_dir)
            self.assertFalse(res_rej["ok"])
            self.assertFalse(res_rej["active"])
            self.assertEqual(res_rej["errorCode"], "assign-rejected")
            self.assertTrue(res_rej.get("rolledBack"))
            self.assertTrue(backup_existed_before_detach["seen"], "Backup must exist BEFORE detaching prior owner")
            self.assertEqual(
                sorted(mod.normalize_key_sequences(state[("plasmashell", "activate application launcher")])),
                sorted([[meta], [alt_f1]]),
            )
            self.assertFalse(os.path.exists(mod.desktop_entry_path(kga_dir)))
            self.assertFalse(os.path.exists(bpath))

            # 2. Explicit D-Bus error on setShortcutKeys also rolls back cleanly
            class FailingSetRunner(SilentRejectRunner):
                def call(self, dest, obj_path, method, args, timeout=5):
                    if method == "org.kde.KGlobalAccel.setShortcutKeys":
                        return False, "", "injected KGlobalAccel error"
                    return super().call(dest, obj_path, method, args, timeout)

            res_fail = mod.enable_super_launcher(FailingSetRunner(), "/opt/qskde/toggle.sh", kga_dir, cfg_dir)
            self.assertFalse(res_fail["ok"])
            self.assertEqual(res_fail["errorCode"], "assign-failed")
            self.assertTrue(res_fail.get("rolledBack"))
            self.assertEqual(
                sorted(mod.normalize_key_sequences(state[("plasmashell", "activate application launcher")])),
                sorted([[meta], [alt_f1]]),
            )

            # 3. Refuses symlink at desktop entry path
            os.makedirs(kga_dir, exist_ok=True)
            victim = os.path.join(tmp, "victim.txt")
            with open(victim, "w", encoding="utf-8") as fh:
                fh.write("keep")
            os.symlink(victim, mod.desktop_entry_path(kga_dir))
            res_sym = mod.enable_super_launcher(FailingSetRunner(), "/opt/qskde/toggle.sh", kga_dir, cfg_dir)
            self.assertFalse(res_sym["ok"])
            self.assertEqual(res_sym["errorCode"], "unmanaged-file")
            self.assertIn("unmanaged", res_sym["message"].lower())
            with open(victim, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "keep")
            os.unlink(mod.desktop_entry_path(kga_dir))

            # 4. Restore failure on disable preserves backup and reports restore-failed honestly
            mod.atomic_write_text(
                bpath,
                json.dumps({
                    "schema": 1,
                    "previousOwner": {
                        "component": "plasmashell",
                        "action": "activate application launcher",
                        "componentFriendly": "Plasma",
                        "actionFriendly": "Activate Launcher",
                        "keys": [[meta], [alt_f1]],
                    },
                }),
                mode=0o600,
            )

            class FailingRestoreRunner(FailingSetRunner):
                def call(self, dest, obj_path, method, args, timeout=5):
                    if method == "org.kde.KGlobalAccel.setForeignShortcutKeys":
                        return False, "", "dbus restore error"
                    return super().call(dest, obj_path, method, args, timeout)

            res_rf = mod.disable_super_launcher(FailingRestoreRunner(), kga_dir, cfg_dir)
            self.assertFalse(res_rf["ok"])
            self.assertEqual(res_rf["status"], "restore-failed")
            self.assertEqual(res_rf["errorCode"], "restore-failed")
            self.assertTrue(os.path.isfile(bpath), "Backup must be preserved when restore fails")

        # 5. ShortcutService crash-recovery & honest failed-enable toggle revert wiring
        ss_src = read("services/kwin/ShortcutService.qml")
        self.assertIn("ConfigService.barConfigLoaded", ss_src)
        self.assertIn("needsCrashReconcile", ss_src)
        self.assertIn("shouldRevertConfig", ss_src)
        self.assertIn("_revertingConfig", ss_src)
        lp_src = read("modules/settings/LauncherPage.qml")
        self.assertIn("ShortcutService.effectiveChecked", lp_src)
        self.assertIn("ShortcutService.localizedMessage", lp_src)
        self.assertIn("enabled: !ShortcutService.pending", lp_src)

        # 6. Arena Installer uninstall AND rollback (ab.0.2 -> ab.0.1) clean
        #    canonical kglobalaccel/, legacy applications/, and XDG state backup.
        arena = load_py_module("arena_installer_super_uninstall", "installer/arena_installer.py")
        with tempfile.TemporaryDirectory(prefix="qskde-arena-super-uninst-") as tmp:
            env = {
                "HOME": tmp,
                "XDG_DATA_HOME": os.path.join(tmp, ".local", "share"),
                "XDG_CONFIG_HOME": os.path.join(tmp, ".config"),
                "XDG_STATE_HOME": os.path.join(tmp, ".local", "state"),
            }
            paths = arena.Paths(env)
            kga_dir = os.path.join(paths.data_home, "kglobalaccel")
            apps_dir = os.path.join(paths.data_home, "applications")
            os.makedirs(kga_dir, exist_ok=True)
            os.makedirs(apps_dir, exist_ok=True)
            os.makedirs(paths.user_config_dir, exist_ok=True)
            os.makedirs(paths.user_state_dir, exist_ok=True)
            desk_kga = os.path.join(kga_dir, arena._SUPER_SHORTCUT_DESKTOP_NAME)
            desk_legacy = os.path.join(apps_dir, arena._SUPER_SHORTCUT_DESKTOP_NAME)
            with open(desk_kga, "w", encoding="utf-8") as fh:
                fh.write(mod.render_desktop_entry("/opt/qskde/toggle.sh"))
            with open(desk_legacy, "w", encoding="utf-8") as fh:
                fh.write(mod.render_desktop_entry("/opt/qskde/old-toggle.sh"))
            # Dry-run leaves both files untouched
            arena._cleanup_managed_super_shortcut(paths, dry_run=True)
            self.assertTrue(os.path.isfile(desk_kga))
            self.assertTrue(os.path.isfile(desk_legacy))
            # Real cleanup removes both managed desktop files safely (even when D-Bus is absent)
            with mock.patch.dict(os.environ, {"DBUS_SESSION_BUS_ADDRESS": ""}, clear=False):
                arena._cleanup_managed_super_shortcut(paths, dry_run=False)
            self.assertFalse(os.path.exists(desk_kga))
            self.assertFalse(os.path.exists(desk_legacy))

            # 7. Arena rollback from ab.0.2 -> ab.0.1 (where ab.0.1 lacks
            #    qs-kde-launcher-toggle.sh) cleans managed Super shortcut on real
            #    rollback and leaves it intact on dry-run rollback.
            rel_01 = paths.release_path("ab.0.1")
            rel_02 = paths.release_path("ab.0.2")
            os.makedirs(rel_01, exist_ok=True)
            os.makedirs(os.path.join(rel_02, "services", "kwin", "scripts"), exist_ok=True)
            for ver, rdir in (("ab.0.1", rel_01), ("ab.0.2", rel_02)):
                with open(os.path.join(rdir, arena.RELEASE_MARKER), "w", encoding="utf-8") as fh:
                    json.dump({"app": arena.APP_NAME, "version": ver, "schema": arena.SCHEMA_VERSION}, fh)
            shutil.copy2(
                os.path.join(REPO, "services", "kwin", "scripts", "kwin-super-launcher.py"),
                os.path.join(rel_02, "services", "kwin", "scripts", "kwin-super-launcher.py"),
            )
            with open(os.path.join(rel_02, "services", "kwin", "scripts", "qs-kde-launcher-toggle.sh"), "w", encoding="utf-8") as fh:
                fh.write("#!/bin/sh\n")
            os.symlink(os.path.join("releases", "ab.0.2"), paths.current)
            manifest = arena.new_manifest()
            manifest["current"] = "ab.0.2"
            manifest["previous"] = "ab.0.1"
            arena.save_manifest(paths, manifest)
            with open(desk_kga, "w", encoding="utf-8") as fh:
                fh.write(mod.render_desktop_entry(os.path.join(rel_02, "services/kwin/scripts/qs-kde-launcher-toggle.sh")))

            class _RollbackArgs:
                dry_run = True

            # Dry-run rollback must NOT remove managed shortcut or swap current
            rc_dry = arena.cmd_rollback(_RollbackArgs(), paths)
            self.assertEqual(rc_dry, arena.EXIT_OK)
            self.assertTrue(os.path.isfile(desk_kga))
            self.assertEqual(os.readlink(paths.current), os.path.join("releases", "ab.0.2"))

            # Real rollback removes managed shortcut BEFORE swapping to ab.0.1
            _RollbackArgs.dry_run = False
            with mock.patch.dict(os.environ, {"DBUS_SESSION_BUS_ADDRESS": ""}, clear=False):
                rc_rb = arena.cmd_rollback(_RollbackArgs(), paths)
            self.assertEqual(rc_rb, arena.EXIT_OK)
            self.assertFalse(os.path.exists(desk_kga))
            self.assertEqual(os.readlink(paths.current), os.path.join("releases", "ab.0.1"))

    def test_04_shortcut_state_reverts_toggle_on_failure_and_localizes_en_tr_errors(self):
        """Behavioral verification of ShortcutState.js:
        1. Failed enable ALWAYS reverts ConfigService.launcherSuperShortcut
           (`shouldRevertConfig: true`) and computes effectiveChecked === false.
        2. Successful enable sets active=true, shouldRevertConfig=false,
           effectiveChecked === true.
        3. Every errorCode produces understandable, distinct EN and TR messages
           via the real translation catalogs with zero missing keys.
        """
        res = run_node_module(
            "services/kwin/ShortcutState.js",
            """
            const catalogs = { en: EnCat.MESSAGES, tr: TrCat.MESSAGES };
            const trEn = (k, p) => Loc.translate(catalogs, "en", k, p);
            const trTr = (k, p) => Loc.translate(catalogs, "tr", k, p);

            // 1. Failed enable with conflict (exact live pilot payload shape)
            const failedConflict = M.reconcileHelperResult("enable", {
                ok: false,
                supported: true,
                active: false,
                status: "conflict",
                errorCode: "assign-rejected",
                owner: {
                    component: "plasmashell",
                    action: "activate application launcher",
                    componentFriendly: "plasmashell",
                    actionFriendly: "Uygulama Başlatıcısını Etkinleştir"
                },
                rolledBack: true,
                hasBackup: false,
                message: "KGlobalAccel did not assign Meta to QS-KDE (prior shortcut restored)."
            }, 1, true, true);

            // 2. Failed enable when helper returns malformed / empty output
            const failedCrash = M.reconcileHelperResult("enable", null, 1, true, true);

            // 3. Successful enable
            const succeeded = M.reconcileHelperResult("enable", {
                ok: true,
                supported: true,
                active: true,
                status: "active",
                errorCode: "",
                hasBackup: true,
                previousOwner: { component: "plasmashell", action: "activate application launcher" }
            }, 0, true, true);

            // 4. Crash recovery on status ONLY when an explicit disable was interrupted (pendingDisable: true)
            const crashStatus = M.reconcileHelperResult("status", {
                ok: true,
                supported: true,
                active: true,
                status: "active",
                errorCode: "",
                hasBackup: true,
                pendingDisable: true
            }, 0, false, true);

            // 4b. Fresh pilot config while another QS-KDE instance actively owns Meta:
            //     MUST NOT trigger needsCrashReconcile (never deactivate another instance's shortcut).
            const otherInstanceStatus = M.reconcileHelperResult("status", {
                ok: true,
                supported: true,
                active: true,
                status: "active",
                errorCode: "",
                hasBackup: true,
                pendingDisable: false,
                ownedByCurrentConfig: false,
                managedByOtherInstance: true
            }, 0, false, true);

            // 5. Normal status while disabled and plasmashell holds Meta (informational, NOT error)
            const disabledInfo = M.reconcileHelperResult("status", {
                ok: true,
                supported: true,
                active: false,
                status: "conflict",
                errorCode: "",
                owner: { component: "plasmashell", action: "activate application launcher", componentFriendly: "Plasma", actionFriendly: "Activate Launcher" },
                hasBackup: false
            }, 0, false, true);

            // 6. Toggle checked calculation never shows enabled when settled & inactive
            const toggleChecks = {
                failedButConfigTrue: M.computeEffectiveToggleChecked(true, false, false),
                pendingEnable: M.computeEffectiveToggleChecked(true, false, true),
                activeEnabled: M.computeEffectiveToggleChecked(true, true, false),
                disabledClean: M.computeEffectiveToggleChecked(false, false, false),
                otherInstanceFreshPilot: M.computeEffectiveToggleChecked(false, true, false),
            };

            // 7. Localized presentation for every errorCode & status in EN and TR
            const scenarios = [
                { name: "assign-rejected-owner-restored", state: failedConflict },
                { name: "assign-rejected-backup-kept", state: { status: "error", errorCode: "assign-rejected", rolledBack: false } },
                { name: "unavailable", state: { status: "unavailable", errorCode: "unavailable" } },
                { name: "unmanaged-file", state: { status: "error", errorCode: "unmanaged-file" } },
                { name: "backup-failed", state: { status: "error", errorCode: "backup-failed" } },
                { name: "desktop-write-failed", state: { status: "error", errorCode: "desktop-write-failed" } },
                { name: "lock-busy", state: { status: "error", errorCode: "lock-busy" } },
                { name: "disable-failed", state: { status: "error", errorCode: "disable-failed" } },
                { name: "detach-failed", state: { status: "conflict", errorCode: "detach-failed", conflictOwnerLabel: "Plasma · Launcher" } },
                { name: "register-failed-restored", state: { status: "error", errorCode: "register-failed", rolledBack: true } },
                { name: "assign-failed-kept", state: { status: "error", errorCode: "assign-failed", rolledBack: false } },
                { name: "restore-unavailable", state: { status: "unavailable", errorCode: "restore-unavailable" } },
                { name: "restore-failed", state: { status: "restore-failed", errorCode: "restore-failed", previousOwnerLabel: "Plasma · Launcher" } },
                { name: "helper-crash", state: failedCrash },
                { name: "disabled-other-owner-info", state: disabledInfo },
                { name: "active-other-instance", state: otherInstanceStatus },
                { name: "active", state: succeeded },
            ];
            const presentations = {};
            for (const sc of scenarios) {
                presentations[sc.name] = {
                    en: M.resolveStatusPresentation(sc.state, trEn),
                    tr: M.resolveStatusPresentation(sc.state, trTr),
                };
            }
            console.log(JSON.stringify({
                failedConflict, failedCrash, succeeded, crashStatus, otherInstanceStatus, disabledInfo, toggleChecks, presentations
            }));
            """,
            extra_modules={
                "Loc": "services/i18n/LocaleEngine.js",
                "EnCat": "services/i18n/translations/en.js",
                "TrCat": "services/i18n/translations/tr.js",
            },
        )
        # Failed enable MUST revert config & stay inactive
        self.assertFalse(res["failedConflict"]["active"])
        self.assertTrue(res["failedConflict"]["shouldRevertConfig"])
        self.assertFalse(res["failedCrash"]["active"])
        self.assertTrue(res["failedCrash"]["shouldRevertConfig"])
        # Successful enable stays active without reverting
        self.assertTrue(res["succeeded"]["active"])
        self.assertFalse(res["succeeded"]["shouldRevertConfig"])
        # Crash reconciliation triggers ONLY for interrupted disable (pendingDisable === true);
        # fresh pilot config MUST NEVER auto-deactivate another instance's active shortcut.
        self.assertTrue(res["crashStatus"]["needsCrashReconcile"])
        self.assertFalse(res["otherInstanceStatus"]["needsCrashReconcile"])
        self.assertTrue(res["otherInstanceStatus"]["managedByOtherInstance"])
        self.assertFalse(res["disabledInfo"]["needsCrashReconcile"])
        # Effective toggle visual state never appears enabled when settled & inactive
        self.assertFalse(res["toggleChecks"]["failedButConfigTrue"])
        self.assertTrue(res["toggleChecks"]["pendingEnable"])
        self.assertTrue(res["toggleChecks"]["activeEnabled"])
        self.assertFalse(res["toggleChecks"]["disabledClean"])
        self.assertFalse(res["toggleChecks"]["otherInstanceFreshPilot"])

        # Every presentation has clean localized EN + TR text (distinct, no untranslated key leaks)
        for name, pair in res["presentations"].items():
            for lang in ("en", "tr"):
                p = pair[lang]
                self.assertTrue(p["badgeText"].strip(), f"{name}.{lang} missing badgeText")
                self.assertTrue(p["message"].strip(), f"{name}.{lang} missing message")
                self.assertNotIn("settings.launcher.", p["badgeText"], f"Untranslated badge key: {name}.{lang}")
                self.assertNotIn("settings.launcher.", p["message"], f"Untranslated msg key: {name}.{lang}")
                self.assertNotIn("{owner}", p["message"], f"Unexpanded placeholder: {name}.{lang}")
            self.assertNotEqual(pair["en"]["message"], pair["tr"]["message"], f"EN and TR identical for {name}")

        # Verify conflict owner interpolation and non-error informational tone when disabled
        p_rej = res["presentations"]["assign-rejected-owner-restored"]
        self.assertTrue(p_rej["en"]["isError"])
        self.assertIn("Uygulama Başlatıcısını Etkinleştir", p_rej["en"]["message"])
        self.assertIn("Uygulama Başlatıcısını Etkinleştir", p_rej["tr"]["message"])
        self.assertFalse(res["presentations"]["disabled-other-owner-info"]["en"]["isError"])

    def test_05_real_kwin_wayland_kglobalaccel_super_shortcut_e2e(self):
        """Opt-in isolated nested `kwin_wayland --virtual` verification against
        the real installed libKGlobalAccelD using synthetic Wayland
        `org_kde_kwin_fake_input` KEY_LEFTMETA (125) press/release events.

        Exercises:
          A. Exact UAF repro (no prior Meta owner): enable -> synthetic Meta
             triggers toggle -> disable -> sleep >500ms writeSettings timer ->
             synthetic Meta -> KWin MUST survive and toggle must NOT fire.
          B. Rapid disable -> <100ms re-enable + cross-config status check
             (`managedByOtherInstance: True`) -> disable -> >500ms -> Meta.
          C. Prior `plasmashell` owner (Meta + Alt+F1, Meta+1, Meta+V):
             preservation during enable, synthetic Meta dispatch, full restore
             on disable, and KWin survival on synthetic Meta after >500ms.
          D. 3 consecutive enable/tap/disable/sleep(>500ms)/tap cycles + zero
             `Access denied` desktop executable warnings in KWin stderr.
          E. Pre-seeded stale a0cb6ba `kglobalshortcutsrc` + legacy desktop
             entry with `X-KDE-Shortcuts=Meta` across a fresh KWin boot.

        Skipped by default under safe discovery; run explicitly with
        QS_KDE_WAYLAND_RIG_TESTS=1."""
        import sys as _sys
        _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from qs_test_env import (
            isolated_probe_env,
            require_wayland_rig_tests,
            run_isolated_dbus_session,
        )

        require_wayland_rig_tests("Super shortcut KGlobalAccelD compositor rig")
        if not shutil.which("kwin_wayland") or not shutil.which("gdbus"):
            self.skipTest("kwin_wayland or gdbus not installed")

        inner = r"""
import os, sys, time, subprocess, json, socket, struct, select
sys.path.insert(0, "tests")
from qs_test_env import unique_wayland_socket_name, wait_for_wayland_socket, terminate_process_group

KEY_LEFTMETA = 125
SCENARIO = sys.argv[1]

class FakeInputClient:
    def __init__(self, sock_path):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(5.0)
        self.sock.connect(sock_path)
        self.buf = b""
        self.next_id = 2
        self.fake_input_id = None
        self.globals = {}
        self._handshake()

    def _send(self, obj_id, opcode, payload=b""):
        size = 8 + len(payload)
        self.sock.sendall(struct.pack("<II", obj_id, (size << 16) | opcode) + payload)

    @staticmethod
    def _wl_str(s):
        raw = s.encode("utf-8") + b"\x00"
        pad = (4 - (len(raw) % 4)) % 4
        return struct.pack("<I", len(raw)) + raw + (b"\x00" * pad)

    def _recv_msg(self, timeout=2.0):
        deadline = time.monotonic() + timeout
        while len(self.buf) < 8:
            rem = deadline - time.monotonic()
            if rem <= 0:
                return None
            r, _, _ = select.select([self.sock], [], [], rem)
            if not r:
                return None
            chunk = self.sock.recv(4096)
            if not chunk:
                raise EOFError("Wayland socket closed (compositor crashed or exited)")
            self.buf += chunk
        obj_id, size_op = struct.unpack("<II", self.buf[:8])
        size = size_op >> 16
        opcode = size_op & 0xFFFF
        while len(self.buf) < size:
            rem = deadline - time.monotonic()
            if rem <= 0:
                raise TimeoutError("Truncated Wayland message")
            r, _, _ = select.select([self.sock], [], [], rem)
            if not r:
                raise TimeoutError("Truncated Wayland message")
            chunk = self.sock.recv(4096)
            if not chunk:
                raise EOFError("Wayland socket closed mid-message")
            self.buf += chunk
        payload = self.buf[8:size]
        self.buf = self.buf[size:]
        return obj_id, opcode, payload

    def roundtrip(self, timeout=3.0):
        cb_id = self.next_id
        self.next_id += 1
        self._send(1, 0, struct.pack("<I", cb_id))
        deadline = time.monotonic() + timeout
        while True:
            rem = deadline - time.monotonic()
            if rem <= 0:
                raise TimeoutError("Wayland roundtrip timed out")
            msg = self._recv_msg(timeout=rem)
            if msg is None:
                raise TimeoutError("Wayland roundtrip timed out")
            obj_id, opcode, payload = msg
            if obj_id == 1 and opcode == 0:
                err_obj, err_code = struct.unpack("<II", payload[:8])
                raise RuntimeError(f"wl_display.error obj={err_obj} code={err_code}")
            if obj_id == 2 and opcode == 0:
                name, slen = struct.unpack("<II", payload[:8])
                iface = payload[8:8 + slen - 1].decode("utf-8", errors="replace")
                off = 8 + ((slen + 3) & ~3)
                version = struct.unpack("<I", payload[off:off + 4])[0]
                self.globals[iface] = (name, version)
            if obj_id == cb_id and opcode == 0:
                return

    def _handshake(self):
        reg_id = self.next_id
        self.next_id += 1
        self._send(1, 1, struct.pack("<I", reg_id))
        self.roundtrip()
        gname, gver = self.globals["org_kde_kwin_fake_input"]
        fi_id = self.next_id
        self.next_id += 1
        payload = (
            struct.pack("<I", gname)
            + self._wl_str("org_kde_kwin_fake_input")
            + struct.pack("<II", min(gver, 4), fi_id)
        )
        self._send(reg_id, 0, payload)
        self.fake_input_id = fi_id
        self._send(self.fake_input_id, 0, self._wl_str("qs-kde-test") + self._wl_str("synthetic Meta test"))
        self.roundtrip()

    def tap_key(self, keycode, hold_s=0.04):
        self._send(self.fake_input_id, 10, struct.pack("<II", keycode, 1))
        self.roundtrip()
        time.sleep(hold_s)
        self._send(self.fake_input_id, 10, struct.pack("<II", keycode, 0))
        self.roundtrip()

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass

rt = os.environ["XDG_RUNTIME_DIR"]
data_home = os.environ["XDG_DATA_HOME"]
cfg_home = os.environ["XDG_CONFIG_HOME"]
state_home = os.environ["XDG_STATE_HOME"]
qskde_cfg1 = os.path.join(cfg_home, "quickshell-kde-pilot-1")
qskde_cfg2 = os.path.join(cfg_home, "quickshell-kde-pilot-2")
qskde_state = os.path.join(state_home, "quickshell-kde")

fake_shell = os.path.join(rt, "fake-shell")
scripts_dir = os.path.join(fake_shell, "services", "kwin", "scripts")
os.makedirs(scripts_dir, exist_ok=True)
marker = os.path.join(rt, "launched.log")
toggle_sh = os.path.join(scripts_dir, "qs-kde-launcher-toggle.sh")
with open(toggle_sh, "w", encoding="utf-8") as f:
    f.write(f"#!/bin/sh\necho TOGGLED >> {marker}\n")
os.chmod(toggle_sh, 0o755)

def count_toggles():
    if not os.path.isfile(marker):
        return 0
    with open(marker, encoding="utf-8") as fh:
        return len([ln for ln in fh if ln.strip()])

def wait_toggles(expected, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if count_toggles() >= expected:
            return count_toggles()
        time.sleep(0.05)
    return count_toggles()

if SCENARIO == "stale":
    with open(os.path.join(cfg_home, "kglobalshortcutsrc"), "w", encoding="utf-8") as fh:
        fh.write("[services][qs-kde-launcher-toggle.desktop]\n_launch=Meta\n")
    kgdir = os.path.join(data_home, "kglobalaccel")
    os.makedirs(kgdir, exist_ok=True)
    with open(os.path.join(kgdir, "qs-kde-launcher-toggle.desktop"), "w", encoding="utf-8") as fh:
        fh.write(
            "[Desktop Entry]\nType=Application\nName=QS-KDE Launcher\n"
            f"Exec={toggle_sh}\nX-KDE-Shortcuts=Meta\nX-QS-KDE-Managed=true\n"
        )

sock = unique_wayland_socket_name("kga-super")
kwin_env = dict(os.environ)
kwin_env.pop("QT_QPA_PLATFORM", None)
kwin_env.pop("WAYLAND_DISPLAY", None)
kwin_err_path = os.path.join(rt, "kwin.stderr.log")
kwin_err_fh = open(kwin_err_path, "w+", encoding="utf-8")
kwin = subprocess.Popen(
    ["kwin_wayland", "--virtual", "--width", "1280", "--height", "800",
     "--socket", sock, "--no-lockscreen", "--no-kactivities"],
    env=kwin_env, stdout=subprocess.DEVNULL, stderr=kwin_err_fh, start_new_session=True,
)
fi = None
try:
    wait_for_wayland_socket(rt, sock, timeout=15.0, compositor_proc=kwin)
    def gcall(method, *args, dest="org.kde.kglobalaccel", path="/kglobalaccel"):
        r = subprocess.run(["gdbus", "call", "--session", "--dest", dest, "--object-path", path,
                            "--method", method, *args], capture_output=True, text=True)
        return r.returncode, r.stdout.strip(), r.stderr.strip()

    for _ in range(80):
        _, out, _ = gcall("org.freedesktop.DBus.NameHasOwner", "org.kde.kglobalaccel",
                          dest="org.freedesktop.DBus", path="/org/freedesktop/DBus")
        if "true" in out.lower():
            break
        time.sleep(0.1)

    fi = FakeInputClient(os.path.join(rt, sock))

    def run_helper(action, cfg=qskde_cfg1):
        r = subprocess.run([
            sys.executable, "services/kwin/scripts/kwin-super-launcher.py", action,
            "--shell-dir", fake_shell, "--config-dir", cfg, "--state-dir", qskde_state,
        ], capture_output=True, text=True)
        return r.returncode, json.loads(r.stdout.strip())

    if SCENARIO == "stale":
        rc, res = run_helper("enable")
        assert rc == 0 and res["ok"] and res["active"], res
        fi.tap_key(KEY_LEFTMETA)
        assert wait_toggles(1) == 1
        rc, res = run_helper("disable")
        assert rc == 0 and res["ok"], res
        time.sleep(0.85)
        fi.tap_key(KEY_LEFTMETA)
        time.sleep(0.25)
        assert kwin.poll() is None, f"KWin crashed on stale scenario: rc={kwin.poll()}"
        assert count_toggles() == 1
        print("KGA_STALE_E2E_OK")
        sys.exit(0)

    # A. Exact UAF repro without prior owner: enable -> synthetic Meta -> disable -> >500ms -> Meta
    rc, res = run_helper("enable")
    assert rc == 0 and res["ok"] and res["active"], res
    fi.tap_key(KEY_LEFTMETA)
    assert wait_toggles(1) == 1
    rc, res = run_helper("disable")
    assert rc == 0 and res["ok"] and not res["active"], res
    time.sleep(0.85)
    fi.tap_key(KEY_LEFTMETA)
    time.sleep(0.2)
    assert kwin.poll() is None, f"KWin crashed in Scenario A: rc={kwin.poll()}"
    assert count_toggles() == 1

    # B. Rapid disable -> <100ms re-enable + cross-config status isolation
    rc, res = run_helper("enable")
    assert rc == 0 and res["ok"] and res["active"], res
    rc, res = run_helper("disable")
    assert rc == 0 and res["ok"], res
    rc, res = run_helper("enable")
    assert rc == 0 and res["ok"] and res["active"], res
    fi.tap_key(KEY_LEFTMETA)
    assert wait_toggles(2) == 2
    rc_st, st2 = run_helper("status", cfg=qskde_cfg2)
    assert rc_st == 0 and st2["active"] and st2["managedByOtherInstance"] and not st2["ownedByCurrentConfig"], st2
    rc, res = run_helper("disable")
    assert rc == 0 and res["ok"], res
    time.sleep(0.85)
    fi.tap_key(KEY_LEFTMETA)
    assert kwin.poll() is None, f"KWin crashed in Scenario B: rc={kwin.poll()}"
    assert count_toggles() == 2

    # C. Prior plasmashell owner (Meta + Alt+F1, Meta+1, Meta+V)
    pquad = "['plasmashell', 'activate application launcher', 'plasmashell', 'Uygulama Başlatıcısını Etkinleştir']"
    p1quad = "['plasmashell', 'activate task manager entry 1', 'plasmashell', '1 Görev Yöneticisi Girdisini Etkinleştir']"
    pvquad = "['plasmashell', 'show-on-mouse-pos', 'plasmashell', 'Pano Öğelerini Fare Konumunda Aç']"
    gcall("org.kde.KGlobalAccel.doRegister", pquad)
    gcall("org.kde.KGlobalAccel.setShortcutKeys", pquad, "[([16777250, 0, 0, 0],), ([150994992, 0, 0, 0],)]", "6")
    gcall("org.kde.KGlobalAccel.doRegister", p1quad)
    gcall("org.kde.KGlobalAccel.setShortcutKeys", p1quad, "[([268435505, 0, 0, 0],)]", "6")
    gcall("org.kde.KGlobalAccel.doRegister", pvquad)
    gcall("org.kde.KGlobalAccel.setShortcutKeys", pvquad, "[([268435542, 0, 0, 0],)]", "6")

    rc1, en1 = run_helper("enable")
    assert rc1 == 0 and en1["ok"] and en1["active"], en1
    assert os.path.isfile(os.path.join(data_home, "kglobalaccel", "qs-kde-launcher-toggle.desktop"))
    _, alt_owner, _ = gcall("org.kde.KGlobalAccel.actionList", "([150994992, 0, 0, 0],)")
    _, m1_owner, _ = gcall("org.kde.KGlobalAccel.actionList", "([268435505, 0, 0, 0],)")
    _, mv_owner, _ = gcall("org.kde.KGlobalAccel.actionList", "([268435542, 0, 0, 0],)")
    assert "activate application launcher" in alt_owner, alt_owner
    assert "activate task manager entry 1" in m1_owner, m1_owner
    assert "show-on-mouse-pos" in mv_owner, mv_owner

    fi.tap_key(KEY_LEFTMETA)
    assert wait_toggles(3) == 3

    rc2, dis1 = run_helper("disable")
    assert rc2 == 0 and dis1["ok"] and not dis1["active"] and dis1["restoredOwner"], dis1
    _, pkeys_rest, _ = gcall("org.kde.KGlobalAccel.shortcutKeys", pquad)
    assert "16777250" in pkeys_rest and "150994992" in pkeys_rest, pkeys_rest
    time.sleep(0.85)
    fi.tap_key(KEY_LEFTMETA)
    assert kwin.poll() is None, f"KWin crashed in Scenario C: rc={kwin.poll()}"
    assert count_toggles() == 3

    # D. 3 repeated cycles across >500ms cleanup timer
    expected = 3
    for _ in range(3):
        rc, res = run_helper("enable")
        assert rc == 0 and res["ok"] and res["active"], res
        fi.tap_key(KEY_LEFTMETA)
        expected += 1
        assert wait_toggles(expected) == expected
        rc, res = run_helper("disable")
        assert rc == 0 and res["ok"], res
        time.sleep(0.75)
        fi.tap_key(KEY_LEFTMETA)
        assert kwin.poll() is None, f"KWin crashed in Scenario D: rc={kwin.poll()}"
        assert count_toggles() == expected

    # Confirm zero desktop executable-flag denial warnings in KWin stderr
    kwin_err_fh.flush()
    kwin_err_fh.seek(0)
    denied = [ln for ln in kwin_err_fh.read().splitlines()
              if "qs-kde-launcher-toggle.desktop" in ln and "denied" in ln.lower()]
    assert not denied, f"Unexpected desktop executable denial: {denied}"
    print("KGA_E2E_OK")
finally:
    if fi is not None:
        fi.close()
    terminate_process_group(kwin.pid, grace_seconds=1.5)
    kwin_err_fh.close()
"""
        for scen, marker_ok in (("main", "KGA_E2E_OK"), ("stale", "KGA_STALE_E2E_OK")):
            with tempfile.TemporaryDirectory(prefix=f"qskde-kga-e2e-{scen}-") as tmp:
                env = isolated_probe_env(tmp)
                proc = run_isolated_dbus_session(
                    [_sys.executable, "-c", inner, scen],
                    env=env,
                    timeout=90,
                    cwd=REPO,
                )
                self.assertEqual(proc.returncode, 0, proc.stdout + "\n" + proc.stderr)
                self.assertIn(marker_ok, proc.stdout)

    def test_06_xdg_state_locking_safe_copy_migration_and_cross_config_isolation(self):
        """Verify session-global XDG state resolution, fcntl.flock lock contention,
        copy-only legacy backup migration (never mutating/deleting pilot backups),
        and cross-config ownership/adoption invariants."""
        import fcntl as _fcntl

        mod = load_py_module("kwin_super_launcher_state", "services/kwin/scripts/kwin-super-launcher.py")
        meta = mod.QT_KEY_META
        alt_f1 = 150994992

        # 1. XDG state dir resolution priority: QS_KDE_STATE_DIR > XDG_STATE_HOME > ~/.local/state
        self.assertEqual(
            mod.default_state_dir({"QS_KDE_STATE_DIR": "/tmp/custom-state", "XDG_STATE_HOME": "/tmp/xdg", "HOME": "/tmp/h"}),
            "/tmp/custom-state",
        )
        self.assertEqual(
            mod.default_state_dir({"XDG_STATE_HOME": "/tmp/xdg", "HOME": "/tmp/h"}),
            "/tmp/xdg/quickshell-kde",
        )
        self.assertEqual(
            mod.default_state_dir({"HOME": "/tmp/h"}),
            "/tmp/h/.local/state/quickshell-kde",
        )

        with tempfile.TemporaryDirectory(prefix="qskde-xdg-state-") as tmp:
            state_dir = os.path.join(tmp, "state")
            legacy_cfg = os.path.join(tmp, "legacy-pilot-cfg")
            cfg1 = os.path.join(tmp, "pilot-cfg-1")
            cfg2 = os.path.join(tmp, "pilot-cfg-2")
            kga_dir = os.path.join(tmp, "kglobalaccel")
            os.makedirs(legacy_cfg, exist_ok=True)
            os.makedirs(cfg1, exist_ok=True)
            os.makedirs(cfg2, exist_ok=True)

            # 2. Safe copy-only migration preserves legacy pilot backup file verbatim
            legacy_bpath = mod.backup_file_path(legacy_cfg)
            legacy_payload = {
                "schema": 1,
                "previousOwner": {
                    "component": "plasmashell",
                    "action": "activate application launcher",
                    "componentFriendly": "Plasma",
                    "actionFriendly": "Activate Application Launcher",
                    "keys": [[meta], [alt_f1]],
                },
            }
            legacy_raw = json.dumps(legacy_payload, indent=2) + "\n"
            with open(legacy_bpath, "w", encoding="utf-8") as fh:
                fh.write(legacy_raw)

            with mod.state_transaction_lock(state_dir):
                migrated = mod.migrate_legacy_backup_if_needed(state_dir, legacy_cfg)
            self.assertIsNotNone(migrated)
            self.assertEqual(migrated["previousOwner"]["component"], "plasmashell")
            # Legacy file MUST remain completely untouched
            self.assertTrue(os.path.isfile(legacy_bpath))
            with open(legacy_bpath, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), legacy_raw)
            # Canonical state file exists and is NOT overwritten by a second legacy dir
            other_legacy = os.path.join(tmp, "other-legacy")
            os.makedirs(other_legacy, exist_ok=True)
            with open(mod.backup_file_path(other_legacy), "w", encoding="utf-8") as fh:
                json.dump({"schema": 1, "previousOwner": {"component": "evil", "action": "x", "keys": [[meta]]}}, fh)
            with mod.state_transaction_lock(state_dir):
                kept = mod.migrate_legacy_backup_if_needed(state_dir, other_legacy)
            self.assertEqual(kept["previousOwner"]["component"], "plasmashell")

            # 3. Lock contention returns lock-busy cleanly without mutating state/D-Bus
            lock_path = mod.lock_file_path(state_dir)
            lock_fh = open(lock_path, "a+")
            try:
                _fcntl.flock(lock_fh.fileno(), _fcntl.LOCK_EX | _fcntl.LOCK_NB)

                class ReachableRunner:
                    def available(self):
                        return True

                    def call(self, dest, obj_path, method, args, timeout=5):
                        if method == "org.freedesktop.DBus.NameHasOwner":
                            return True, "(true,)", ""
                        raise AssertionError(f"Should not mutate D-Bus while lock is held: {method}")

                with mock.patch.object(mod, "DEFAULT_LOCK_TIMEOUT_SEC", 0.08):
                    res_busy_en = mod.enable_super_launcher(
                        ReachableRunner(), "/opt/qskde/toggle.sh", kga_dir, config_dir=cfg1, state_dir=state_dir
                    )
                    res_busy_dis = mod.disable_super_launcher(
                        ReachableRunner(), kga_dir, config_dir=cfg1, state_dir=state_dir
                    )
                self.assertFalse(res_busy_en["ok"])
                self.assertEqual(res_busy_en["errorCode"], "lock-busy")
                self.assertFalse(res_busy_dis["ok"])
                self.assertEqual(res_busy_dis["errorCode"], "lock-busy")
            finally:
                _fcntl.flock(lock_fh.fileno(), _fcntl.LOCK_UN)
                lock_fh.close()

            # 4. Cross-config ownership & idempotent adoption without disturbing KGlobalAccel
            state_dir2 = os.path.join(tmp, "state2")
            active_state = {}
            loaded = set()
            register_calls = []

            class AdoptionRunner:
                def available(self):
                    return True

                def call(self, dest, obj_path, method, args, timeout=5):
                    if method == "org.freedesktop.DBus.NameHasOwner":
                        return True, "(true,)", ""
                    if method == "org.kde.KGlobalAccel.getComponent":
                        if args[0] in loaded:
                            return True, f"(objectpath '/component/{args[0]}',)", ""
                        return False, "", "no such component"
                    if method == "org.kde.KGlobalAccel.actionList":
                        for (c, a), seqs in active_state.items():
                            if any(mod.normalize_key_sequence(s) == [meta] for s in seqs):
                                return True, f"(['{c}', '{a}', 'QS-KDE Launcher', 'Toggle Launcher'],)", ""
                        return True, "(@as [],)", ""
                    if method == "org.kde.KGlobalAccel.shortcutKeys":
                        f = mod.parse_gvariant_action_list(args[0])
                        seqs = active_state.get((f[0], f[1]), [])
                        return True, f"({mod.format_gvariant_key_sequences(seqs)},)", ""
                    if method == "org.kde.KGlobalAccel.doRegister":
                        f = mod.parse_gvariant_action_list(args[0])
                        register_calls.append((f[0], f[1]))
                        loaded.add(f[0])
                        return True, "()", ""
                    if method == "org.kde.KGlobalAccel.setShortcutKeys":
                        f = mod.parse_gvariant_action_list(args[0])
                        seqs = mod.parse_gvariant_key_sequences(args[1])
                        active_state[(f[0], f[1])] = seqs
                        return True, f"({mod.format_gvariant_key_sequences(seqs)},)", ""
                    if method == "org.kde.KGlobalAccel.unregister":
                        if args[1] == mod.ACTION_ID:
                            loaded.discard(args[0])
                        active_state.pop((args[0], args[1]), None)
                        return True, "(true,)", ""
                    return False, "", f"unexpected {method}"

            runner = AdoptionRunner()
            r1 = mod.enable_super_launcher(runner, "/opt/qskde/toggle.sh", kga_dir, config_dir=cfg1, state_dir=state_dir2)
            self.assertTrue(r1["ok"] and r1["active"] and r1["ownedByCurrentConfig"])

            # Fresh pilot cfg2 checks status -> sees active + managedByOtherInstance (does NOT disable!)
            st2 = mod.get_status(runner, config_dir=cfg2, state_dir=state_dir2, kglobalaccel_dir=kga_dir)
            self.assertTrue(st2["active"])
            self.assertTrue(st2["managedByOtherInstance"])
            self.assertFalse(st2["ownedByCurrentConfig"])
            self.assertFalse(st2["pendingDisable"])

            # cfg2 explicitly adopts via enable -> ZERO additional doRegister calls!
            register_calls.clear()
            r2 = mod.enable_super_launcher(runner, "/opt/qskde/toggle.sh", kga_dir, config_dir=cfg2, state_dir=state_dir2)
            self.assertTrue(r2["ok"] and r2["active"] and r2["ownedByCurrentConfig"])
            self.assertEqual(register_calls, [], "Idempotent adoption must not re-call doRegister")


# =============================================================================
# PHASE 1.2 — SUPER+V CLIPBOARD HISTORY (NATIVE KLIPPER, ZERO LOGGING)
# =============================================================================
class TestSuperVClipboardIntegration(unittest.TestCase):
    def test_01_clipboard_policy_state_machine(self):
        out = run_node_module(
            "services/clipboard/ClipboardPolicy.js",
            """
console.log(JSON.stringify({
    nonKde: M.resolveMode({ isLiveKdeSession: false, enabled: true, externalOwnerActive: false, ownerChecked: true, ownerCheckOk: true, hostFailed: false, hostLoaded: false }),
    externalPlasma: M.resolveMode({ isLiveKdeSession: true, enabled: true, externalOwnerActive: true, ownerChecked: true, ownerCheckOk: true, hostFailed: false, hostLoaded: false }),
    externalEvenWhenDisabled: M.resolveMode({ isLiveKdeSession: true, enabled: false, externalOwnerActive: true, ownerChecked: true, ownerCheckOk: true, hostFailed: false, hostLoaded: false }),
    disabledNoPlasma: M.resolveMode({ isLiveKdeSession: true, enabled: false, externalOwnerActive: false, ownerChecked: true, ownerCheckOk: true, hostFailed: false, hostLoaded: false }),
    uncheckedWait: M.resolveMode({ isLiveKdeSession: true, enabled: true, externalOwnerActive: false, ownerChecked: false, ownerCheckOk: false, hostFailed: false, hostLoaded: false }),
    probeFailedClosed: M.resolveMode({ isLiveKdeSession: true, enabled: true, externalOwnerActive: false, ownerChecked: true, ownerCheckOk: false, hostFailed: false, hostLoaded: false }),
    startingHost: M.resolveMode({ isLiveKdeSession: true, enabled: true, externalOwnerActive: false, ownerChecked: true, ownerCheckOk: true, hostFailed: false, hostLoaded: false }),
    hostedReady: M.resolveMode({ isLiveKdeSession: true, enabled: true, externalOwnerActive: false, ownerChecked: true, ownerCheckOk: true, hostFailed: false, hostLoaded: true }),
    hostFailed: M.resolveMode({ isLiveKdeSession: true, enabled: true, externalOwnerActive: false, ownerChecked: true, ownerCheckOk: true, hostFailed: true, hostLoaded: false }),
}));
""",
        )
        self.assertEqual(out["nonKde"]["mode"], "unavailable")
        self.assertFalse(out["nonKde"]["shouldLoadHost"])

        self.assertEqual(out["externalPlasma"]["mode"], "external")
        self.assertFalse(out["externalPlasma"]["shouldLoadHost"])
        self.assertTrue(out["externalPlasma"]["canOpenHistory"])

        self.assertEqual(out["externalEvenWhenDisabled"]["mode"], "external")
        self.assertFalse(out["externalEvenWhenDisabled"]["shouldLoadHost"])

        self.assertEqual(out["disabledNoPlasma"]["mode"], "disabled")
        self.assertFalse(out["disabledNoPlasma"]["shouldLoadHost"])
        self.assertFalse(out["disabledNoPlasma"]["canOpenHistory"])

        # Fail-closed before ownership check finishes OR if D-Bus ownership probe fails
        self.assertEqual(out["uncheckedWait"]["mode"], "starting")
        self.assertFalse(out["uncheckedWait"]["shouldLoadHost"])
        self.assertEqual(out["probeFailedClosed"]["mode"], "unavailable")
        self.assertFalse(out["probeFailedClosed"]["shouldLoadHost"])
        self.assertFalse(out["probeFailedClosed"]["canOpenHistory"])

        self.assertEqual(out["startingHost"]["mode"], "starting")
        self.assertTrue(out["startingHost"]["shouldLoadHost"])

        self.assertEqual(out["hostedReady"]["mode"], "hosted")
        self.assertTrue(out["hostedReady"]["canOpenHistory"])

        self.assertEqual(out["hostFailed"]["mode"], "unavailable")
        self.assertFalse(out["hostFailed"]["shouldLoadHost"])

    def test_02_privacy_and_native_klipper_contracts(self):
        svc = read("services/clipboard/ClipboardService.qml")
        host = read("services/clipboard/KlipperHost.qml")
        self.assertIn("org.freedesktop.DBus.NameHasOwner", svc)
        self.assertIn('"org.kde.klipper"', svc)
        # Acyclic loader activation: binds to `root.shouldLoadHost` (NOT `policyState.shouldLoadHost`)
        # so KlipperHost.qml loading never feeds back into `policyState` binding loops.
        self.assertIn("ClipboardPolicy.shouldLoadHost(", svc)
        self.assertIn("active: root.shouldLoadHost", svc)
        self.assertNotIn("active: root.policyState.shouldLoadHost", svc)
        self.assertIn("_ownerCheckOk", svc)
        self.assertIn("_singletonInitializedInProcess", svc)
        self.assertIn("org.kde.klipper.klipper.showKlipperPopupMenu", svc)
        self.assertIn("import org.kde.plasma.private.clipboard", host)
        self.assertIn("KlipperInterface", host)
        # Never read or log clipboard contents anywhere in clipboard service
        for forbidden in ("getClipboardContents", "getClipboardHistoryItem", "clipboardContents", "historyItem", "wl-paste", "xclip"):
            self.assertNotIn(forbidden, svc)
            self.assertNotIn(forbidden, host)

        # Behavioral check: shouldLoadHost MUST NEVER access `ctx.hostLoaded`
        acyclic = run_node_module(
            "services/clipboard/ClipboardPolicy.js",
            """
            let touchedHostLoaded = false;
            const guarded = {
                isLiveKdeSession: true,
                enabled: true,
                externalOwnerActive: false,
                ownerChecked: true,
                ownerCheckOk: true,
                hostFailed: false,
                get hostLoaded() {
                    touchedHostLoaded = true;
                    throw new Error("shouldLoadHost must not depend on hostLoaded");
                }
            };
            const want = M.shouldLoadHost(guarded);
            const blocked = M.shouldLoadHost({ isLiveKdeSession: true, enabled: true, externalOwnerActive: true, ownerChecked: true, ownerCheckOk: true, hostFailed: false });
            const failedProbe = M.shouldLoadHost({ isLiveKdeSession: true, enabled: true, externalOwnerActive: false, ownerChecked: true, ownerCheckOk: false, hostFailed: false });
            console.log(JSON.stringify({ want, blocked, failedProbe, touchedHostLoaded }));
            """,
        )
        self.assertTrue(acyclic["want"])
        self.assertFalse(acyclic["blocked"])
        self.assertFalse(acyclic["failedProbe"])
        self.assertFalse(acyclic["touchedHostLoaded"])


class TestReconnectResilienceAndLogging(unittest.TestCase):
    def test_01_screen_guard_blocks_dangling_screens_and_duplicate_dock_ipc(self):
        out = run_node_module(
            "services/core/ScreenGuard.js",
            """
            let danglingGetterCalled = false;
            const dangling = {
                get name() { danglingGetterCalled = true; throw new Error("dangling screen!"); },
                get width() { danglingGetterCalled = true; return 0; },
                get height() { danglingGetterCalled = true; return 0; }
            };
            const placeholder = { name: "{ NULL SCREEN }", x: 0, y: 0, width: 1920, height: 1080 };
            const zeroGeom = { name: "DP-9", x: 0, y: 0, width: 0, height: 0 };
            const offscreenUnnamed = { name: "", x: 0, y: 0, width: 1280, height: 800 };
            const edpOld = { name: "eDP-1", x: 0, y: 0, width: 1920, height: 1080 };
            const hdmiOld = { name: "HDMI-A-1", x: 1920, y: 0, width: 2560, height: 1440 };
            const edpNew = { name: "eDP-1", x: 0, y: 0, width: 1920, height: 1080 };
            const hdmiNew = { name: "HDMI-A-1", x: 1920, y: 0, width: 2560, height: 1440 };
            const hdmiDup = { name: "HDMI-A-1", x: 4480, y: 0, width: 2560, height: 1440 };

            const reconnected = [edpNew, hdmiNew, placeholder, zeroGeom];
            const dupList = [edpNew, hdmiNew, hdmiDup];

            const res = {
                danglingLive: M.isLiveScreen(dangling, reconnected),
                danglingName: M.safeScreenName(dangling, reconnected),
                danglingRect: M.safeScreenRect(dangling, reconnected),
                danglingIpc: M.dockIpcTarget(dangling, reconnected),
                danglingGetterCalled,
                placeholderLive: M.isLiveScreen(placeholder, reconnected),
                placeholderIpc: M.dockIpcTarget(placeholder, reconnected),
                zeroGeomLive: M.isLiveScreen(zeroGeom, reconnected),
                offscreenLive: M.isLiveScreen(offscreenUnnamed, [offscreenUnnamed]),
                offscreenIpc: M.dockIpcTarget(offscreenUnnamed, [offscreenUnnamed]),
                oldEdpIpcAfterReconnect: M.dockIpcTarget(edpOld, reconnected),
                oldHdmiIpcAfterReconnect: M.dockIpcTarget(hdmiOld, reconnected),
                newEdpIpc: M.dockIpcTarget(edpNew, reconnected),
                newHdmiIpc: M.dockIpcTarget(hdmiNew, reconnected),
                dupHdmiIpc: M.dockIpcTarget(hdmiDup, dupList),
                validCount: M.validScreens(reconnected).length,
                inactive1: M.nextInactiveTarget(),
                inactive2: M.nextInactiveTarget(),
            };
            console.log(JSON.stringify(res));
            """,
        )
        self.assertFalse(out["danglingLive"])
        self.assertEqual(out["danglingName"], "")
        self.assertIsNone(out["danglingRect"])
        self.assertEqual(out["danglingIpc"], "")
        self.assertFalse(out["danglingGetterCalled"], "ScreenGuard must check identity before touching dangling getters")
        self.assertFalse(out["placeholderLive"])
        self.assertEqual(out["placeholderIpc"], "")
        self.assertFalse(out["zeroGeomLive"])
        self.assertTrue(out["offscreenLive"])
        self.assertEqual(out["offscreenIpc"], "dock")
        self.assertEqual(out["oldEdpIpcAfterReconnect"], "")
        self.assertEqual(out["oldHdmiIpcAfterReconnect"], "")
        self.assertEqual(out["newEdpIpc"], "dock")
        self.assertEqual(out["newHdmiIpc"], "dock-HDMI-A-1")
        self.assertEqual(out["dupHdmiIpc"], "")
        self.assertEqual(out["validCount"], 2)
        self.assertNotEqual(out["inactive1"], out["inactive2"])

        # Static contract: Dock.qml disables IpcHandler on invalid/dangling delegates
        dock_src = read("modules/dock/Dock.qml")
        self.assertIn("enabled: dockWindow.hasValidScreen && dockWindow.ipcTarget.length > 0", dock_src)
        self.assertIn("ScreenGuard.dockIpcTarget", dock_src)
        self.assertNotIn('"dock-" + (dockWindow.modelData', dock_src)

    def test_02_log_js_formats_local_time_with_explicit_utc_offset(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        log_path = os.path.join(REPO, "services/core/Log.js")
        driver = (
            "const fs = require('fs'), vm = require('vm');\n"
            "const ctx = { Date, Math, String, Number, isNaN, console };\n"
            "vm.createContext(ctx);\n"
            "vm.runInContext(fs.readFileSync(process.argv[1], 'utf8').replace(/^\\.pragma.*$/m, ''), ctx);\n"
            "const fixed = new Date('2026-12-29T20:09:54Z');\n"
            "console.log(JSON.stringify({ ts: ctx.formatTimestamp(fixed), line: ctx.format('WARN ', 'Dock', 'test', fixed) }));\n"
        )
        for tz, expected_ts in (("UTC", "20:09:54Z"), ("Europe/Istanbul", "23:09:54+03:00"), ("America/New_York", "15:09:54-05:00")):
            env = dict(os.environ)
            env["TZ"] = tz
            proc = subprocess.run([node, "-e", driver, log_path], env=env, capture_output=True, text=True, timeout=10)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            parsed = json.loads(proc.stdout)
            self.assertEqual(parsed["ts"], expected_ts, f"TZ={tz}: {parsed}")
            self.assertEqual(parsed["line"], f"[{expected_ts}] [WARN ] [Dock] test")


# =============================================================================
# PHASE 2 — INDEPENDENT TOP BAR MODULE VISIBILITY
# =============================================================================
class TestTopBarModuleVisibility(unittest.TestCase):
    def test_01_independent_toggling_zero_gaps_and_full_disable(self):
        out = run_node_module(
            "services/config/BarModules.js",
            """
const allIds = ["launcher", "workspaces", "clock", "media", "tray", "network", "battery", "audio", "brightness", "controlcenter", "power"];
let vis = {};
// Default: all visible
const defLeft = M.filterVisibleSlot(["launcher", "workspaces"], vis);
const defCenter = M.filterVisibleSlot(["clock"], vis);
const defRight = M.filterVisibleSlot(["media", "tray", "network", "battery", "audio", "brightness", "controlcenter", "power"], vis);

// Hide clock and media and battery -> zero gaps
vis = M.setModuleVisible(vis, "clock", false, allIds);
vis = M.setModuleVisible(vis, "media", false, allIds);
vis = M.setModuleVisible(vis, "battery", false, allIds);
const afterHide = {
    left: M.filterVisibleSlot(["launcher", "workspaces"], vis),
    center: M.filterVisibleSlot(["clock"], vis),
    right: M.filterVisibleSlot(["media", "tray", "network", "battery", "audio", "brightness", "controlcenter", "power"], vis),
    hiddenCount: M.hiddenModuleCount(vis, allIds),
};

// Re-enable media -> returns in original slot order
vis = M.setModuleVisible(vis, "media", true, allIds);
const afterRestore = M.filterVisibleSlot(["media", "tray", "network", "battery", "audio", "brightness", "controlcenter", "power"], vis);

// Disable EVERY module independently
let allOff = {};
for (const id of allIds) allOff = M.setModuleVisible(allOff, id, false, allIds);
const allOffSlots = {
    left: M.filterVisibleSlot(["launcher", "workspaces"], allOff),
    center: M.filterVisibleSlot(["clock"], allOff),
    right: M.filterVisibleSlot(["media", "tray", "network", "battery", "audio", "brightness", "controlcenter", "power"], allOff),
    hiddenCount: M.hiddenModuleCount(allOff, allIds),
};

// Invalid keys rejected cleanly by sanitizeVisibilityMap
const sanitized = M.sanitizeVisibilityMap({ clock: false, bogus: false, audio: "yes", tray: true }, allIds);

console.log(JSON.stringify({ defLeft, defCenter, defRight, afterHide, afterRestore, allOffSlots, sanitized }));
""",
        )
        self.assertEqual(out["defLeft"], ["launcher", "workspaces"])
        self.assertEqual(out["defCenter"], ["clock"])
        self.assertEqual(len(out["defRight"]), 8)

        self.assertEqual(out["afterHide"]["left"], ["launcher", "workspaces"])
        self.assertEqual(out["afterHide"]["center"], [])
        self.assertNotIn("media", out["afterHide"]["right"])
        self.assertNotIn("battery", out["afterHide"]["right"])
        self.assertEqual(len(out["afterHide"]["right"]), 6)
        self.assertEqual(out["afterHide"]["hiddenCount"], 3)

        self.assertEqual(out["afterRestore"][0], "media")
        self.assertEqual(out["allOffSlots"]["left"], [])
        self.assertEqual(out["allOffSlots"]["center"], [])
        self.assertEqual(out["allOffSlots"]["right"], [])
        self.assertEqual(out["allOffSlots"]["hiddenCount"], 11)
        self.assertEqual(out["sanitized"], {"clock": False, "tray": True})

    def test_02_module_registry_and_topbar_page_cover_all_11_modules(self):
        reg = read("services/core/ModuleRegistry.qml")
        for mod_id in ("launcher", "workspaces", "clock", "media", "tray", "network", "battery", "audio", "brightness", "controlcenter", "power"):
            self.assertIn(f'id: "{mod_id}"', reg)
        bar_page = read("modules/settings/TopBarPage.qml")
        self.assertIn("model: ModuleRegistry.registeredModules", bar_page)
        self.assertIn("ConfigService.setBarModuleVisible(", bar_page)
        self.assertIn("ConfigService.resetBarModuleVisibility()", bar_page)


# =============================================================================
# PHASE 3 — LAUNCHER EXPERIENCE
# =============================================================================
class TestLauncherExperience(unittest.TestCase):
    def test_01_launcher_geometry_centered_dock_attached_and_fallback(self):
        out = run_node_module(
            "modules/launcher/LauncherGeometry.js",
            """
const centered = M.computeLayout({
    placement: "center",
    scale: 1.0,
    screenWidth: 1920,
    screenHeight: 1080,
    dockAvailable: true,
    dockProfile: { edge: "bottom", floating: true, iconSize: 44, edgeOffset: 8 },
    bar: { visible: true, edge: "top", floating: true, height: 32, edgeOffset: 8 },
});

const dockBottom = M.computeLayout({
    placement: "dock",
    scale: 1.15,
    screenWidth: 1920,
    screenHeight: 1080,
    dockAvailable: true,
    dockProfile: { edge: "bottom", floating: true, iconSize: 52, edgeOffset: 10 },
    bar: { visible: true, edge: "top", floating: true, height: 32, edgeOffset: 8 },
});

const dockLeft = M.computeLayout({
    placement: "dock",
    scale: 1.0,
    screenWidth: 1920,
    screenHeight: 1080,
    dockAvailable: true,
    dockProfile: { edge: "left", floating: false, iconSize: 44, edgeOffset: 0 },
    bar: { visible: false },
});

const dockRight = M.computeLayout({
    placement: "dock",
    scale: 1.0,
    screenWidth: 1920,
    screenHeight: 1080,
    dockAvailable: true,
    dockProfile: { edge: "right", floating: true, iconSize: 44, edgeOffset: 8 },
    bar: { visible: false },
});

const dockTop = M.computeLayout({
    placement: "dock",
    scale: 1.0,
    screenWidth: 1920,
    screenHeight: 1080,
    dockAvailable: true,
    dockProfile: { edge: "top", floating: true, iconSize: 44, edgeOffset: 8 },
    bar: { visible: false },
});

const dockFallbackUnavailable = M.computeLayout({
    placement: "dock",
    scale: 1.0,
    screenWidth: 1920,
    screenHeight: 1080,
    dockAvailable: false,
    dockProfile: { edge: "bottom", floating: true, iconSize: 44, edgeOffset: 8 },
});

const smallScreen = M.computeLayout({
    placement: "center",
    scale: 1.30,
    screenWidth: 800,
    screenHeight: 600,
    dockAvailable: false,
});

const gridWide = M.computeGridMetrics(640, 112, 116);
const gridNarrow = M.computeGridMetrics(340, 96, 102);

console.log(JSON.stringify({
    centered, dockBottom, dockLeft, dockRight, dockTop, dockFallbackUnavailable, smallScreen, gridWide, gridNarrow
}));
""",
        )
        # Centered has all anchors false
        self.assertEqual(out["centered"]["effectivePlacement"], "center")
        self.assertFalse(any(out["centered"]["anchors"].values()))

        # Dock-attached bottom anchors to bottom ONLY and clears dock thickness
        self.assertEqual(out["dockBottom"]["effectivePlacement"], "dock")
        self.assertTrue(out["dockBottom"]["anchors"]["bottom"])
        self.assertFalse(out["dockBottom"]["anchors"]["top"])
        self.assertGreater(out["dockBottom"]["margins"]["bottom"], 70)

        # Dock-attached left/right/top anchor to their respective edge ONLY
        self.assertEqual(out["dockLeft"]["effectivePlacement"], "dock")
        self.assertTrue(out["dockLeft"]["anchors"]["left"])
        self.assertFalse(out["dockLeft"]["anchors"]["right"])
        self.assertGreater(out["dockLeft"]["margins"]["left"], 50)

        self.assertTrue(out["dockRight"]["anchors"]["right"])
        self.assertFalse(out["dockRight"]["anchors"]["left"])
        self.assertTrue(out["dockTop"]["anchors"]["top"])
        self.assertFalse(out["dockTop"]["anchors"]["bottom"])

        # Fallback to centered when dock is unavailable on that screen
        self.assertEqual(out["dockFallbackUnavailable"]["effectivePlacement"], "center")
        self.assertTrue(out["dockFallbackUnavailable"]["usedFallback"])

        # Small screen clamping stays strictly inside monitor bounds
        self.assertLessEqual(out["smallScreen"]["width"], 800 - 48)
        self.assertLessEqual(out["smallScreen"]["height"], 600 - 48)

        # Even grid columns
        self.assertGreaterEqual(out["gridWide"]["columns"], 5)
        self.assertGreaterEqual(out["gridNarrow"]["columns"], 3)

    def test_02_launcher_visual_polish_and_long_name_handling(self):
        app_item = read("modules/launcher/AppGridItem.qml")
        self.assertIn("maximumLineCount: 2", app_item)
        self.assertIn("wrapMode: Text.Wrap", app_item)
        self.assertIn("Tooltip {", app_item)
        launcher_win = read("modules/launcher/LauncherWindow.qml")
        self.assertIn("ConfigService.launcherOpacity", launcher_win)
        self.assertIn("ConfigService.launcherScale", launcher_win)
        self.assertIn("ConfigService.launcherPlacement", launcher_win)
        self.assertIn("LauncherGeometry.computeLayout(", launcher_win)


# =============================================================================
# PHASE 4 — UNIFIED SURFACE APPEARANCE (GLOBAL OPACITY & MIGRATION)
# =============================================================================
class TestUnifiedSurfaceAppearance(unittest.TestCase):
    def test_01_global_opacity_overrides_reset_and_lossless_ab01_migration(self):
        out = run_node_module(
            "services/config/SurfaceAppearance.js",
            """
// 1. Unified defaults: all 6 surfaces follow globalOpacity
let globalOp = 0.64;
let overrides = {};
const allFollow = {};
for (const s of M.SURFACE_KEYS) allFollow[s] = M.effectiveOpacity(s, globalOp, overrides);

// 2. Per-surface override affects only that surface
overrides = M.setOverride(overrides, "dock", 0.90);
overrides = M.setOverride(overrides, "launcher", 0.50);
const withOverrides = {
    bar: M.effectiveOpacity("bar", globalOp, overrides),
    dock: M.effectiveOpacity("dock", globalOp, overrides),
    launcher: M.effectiveOpacity("launcher", globalOp, overrides),
    popup: M.effectiveOpacity("popup", globalOp, overrides),
    count: M.countOverrides(overrides),
};

// 3. Apply global opacity to all clears all overrides
overrides = M.clearAllOverrides();
const afterApplyAll = {
    dock: M.effectiveOpacity("dock", globalOp, overrides),
    launcher: M.effectiveOpacity("launcher", globalOp, overrides),
    count: M.countOverrides(overrides),
};

// 4. Lossless migration of ab.0.1 config (no globalOpacity / surfaceOpacityOverrides keys)
const ab01 = M.loadBarAppearance(
    { opacity: 0.55, controlCenterOpacity: 0.92 },
    { dock: 0.62 }
);
const ab01Effective = {
    bar: M.effectiveOpacity("bar", ab01.globalOpacity, ab01.overrides),
    controlCenter: M.effectiveOpacity("controlCenter", ab01.globalOpacity, ab01.overrides),
    dock: M.effectiveOpacity("dock", ab01.globalOpacity, ab01.overrides),
    popup: M.effectiveOpacity("popup", ab01.globalOpacity, ab01.overrides),
};

// 5. Unified ab.0.2 config with empty surfaceOpacityOverrides is authoritative
//    even if dock_config.json loaded its legacy default opacity first
const ab02 = M.loadBarAppearance(
    { globalOpacity: 0.84, surfaceOpacityOverrides: {} },
    { dock: 0.70 }
);
const ab02Effective = {
    bar: M.effectiveOpacity("bar", ab02.globalOpacity, ab02.overrides),
    dock: M.effectiveOpacity("dock", ab02.globalOpacity, ab02.overrides),
    count: M.countOverrides(ab02.overrides),
};

console.log(JSON.stringify({ allFollow, withOverrides, afterApplyAll, ab01Effective, ab02Effective }));
""",
        )
        for surf, val in out["allFollow"].items():
            self.assertAlmostEqual(val, 0.64, places=2, msg=surf)
        self.assertAlmostEqual(out["withOverrides"]["bar"], 0.64, places=2)
        self.assertAlmostEqual(out["withOverrides"]["dock"], 0.90, places=2)
        self.assertAlmostEqual(out["withOverrides"]["launcher"], 0.50, places=2)
        self.assertAlmostEqual(out["withOverrides"]["popup"], 0.64, places=2)
        self.assertEqual(out["withOverrides"]["count"], 2)

        self.assertAlmostEqual(out["afterApplyAll"]["dock"], 0.64, places=2)
        self.assertAlmostEqual(out["afterApplyAll"]["launcher"], 0.64, places=2)
        self.assertEqual(out["afterApplyAll"]["count"], 0)

        # ab.0.1 saved values survive migration verbatim without silent reset
        self.assertAlmostEqual(out["ab01Effective"]["bar"], 0.55, places=2)
        self.assertAlmostEqual(out["ab01Effective"]["controlCenter"], 0.92, places=2)
        self.assertAlmostEqual(out["ab01Effective"]["dock"], 0.62, places=2)

        # ab.0.2 unified config clears stale dock preload default
        self.assertAlmostEqual(out["ab02Effective"]["bar"], 0.84, places=2)
        self.assertAlmostEqual(out["ab02Effective"]["dock"], 0.84, places=2)
        self.assertEqual(out["ab02Effective"]["count"], 0)

    def test_02_all_shell_surfaces_bind_unified_background_opacity(self):
        expected_bindings = {
            "modules/bar/Bar.qml": ("ConfigService.barOpacity",),
            "modules/dock/Dock.qml": ("ConfigService.dockOpacity",),
            "modules/launcher/LauncherWindow.qml": ("ConfigService.launcherOpacity", "ConfigService.launcherScale"),
            "modules/controlcenter/ControlCenterPopup.qml": ("ConfigService.controlCenterOpacity", "ConfigService.controlCenterScale"),
            "components/AnchoredPopup.qml": ("ConfigService.popupOpacity", "property real uiScale: 1.0"),
            "components/Tooltip.qml": ("ConfigService.popupOpacity",),
            "modules/osd/BrightnessOSD.qml": ("ConfigService.popupOpacity",),
            "modules/notifications/NotificationCard.qml": ("ConfigService.popupOpacity",),
            "modules/settings/SettingsWindow.qml": ("ConfigService.settingsOpacity", "ConfigService.settingsScale"),
            # Every individual quick popup binds BOTH its own independent opacity AND scale
            "modules/bar/CalendarPopup.qml": ("ConfigService.calendarOpacity", "ConfigService.calendarScale"),
            "modules/media/MediaPopup.qml": ("ConfigService.mediaPopupOpacity", "ConfigService.mediaPopupScale"),
            "modules/bar/AudioPopup.qml": ("ConfigService.audioPopupOpacity", "ConfigService.audioPopupScale"),
            "modules/bar/BrightnessPopup.qml": ("ConfigService.brightnessPopupOpacity", "ConfigService.brightnessPopupScale"),
            "modules/bar/NetworkPopup.qml": ("ConfigService.networkPopupOpacity", "ConfigService.networkPopupScale"),
            "modules/bar/BatteryPopup.qml": ("ConfigService.batteryPopupOpacity", "ConfigService.batteryPopupScale"),
            "modules/bar/PowerPopup.qml": ("ConfigService.powerPopupOpacity", "ConfigService.powerPopupScale"),
            "modules/dock/DockMenu.qml": ("ConfigService.menusOpacity", "ConfigService.menusScale"),
            "modules/dock/WindowChooserPopup.qml": ("ConfigService.menusOpacity", "ConfigService.menusScale"),
            "modules/dock/StackPopup.qml": ("ConfigService.menusOpacity", "ConfigService.menusScale"),
            "modules/dock/StackMenu.qml": ("ConfigService.menusOpacity", "ConfigService.menusScale"),
            "modules/bar/TrayModule.qml": ("ConfigService.menusOpacity", "ConfigService.menusScale"),
        }
        for rel, tokens in expected_bindings.items():
            src = read(rel)
            for token in tokens:
                self.assertIn(token, src, f"{rel} must bind {token}")

    def test_03_independent_quick_popup_opacity_and_scale_controls(self):
        out = run_node_module(
            "services/config/SurfaceAppearance.js",
            """
// 1. Hierarchical opacity resolution: popup-specific -> shared "popup" -> globalOpacity
let ov = M.setOverride({}, "popup", 0.65);
ov = M.setOverride(ov, "calendar", 0.92);
ov = M.setOverride(ov, "media", 0.50);
const opChecks = {
    calendar: M.effectiveOpacity("calendar", 0.78, ov),
    media: M.effectiveOpacity("media", 0.78, ov),
    audioInheritsShared: M.effectiveOpacity("audio", 0.78, ov),
    barInheritsGlobal: M.effectiveOpacity("bar", 0.78, ov),
    count: M.countOverrides(ov),
};
// Clearing all overrides resets EVERY popup back to globalOpacity
const afterGlobalApply = M.clearAllOverrides();
const allBackToGlobal = M.QUICK_POPUP_KEYS.every(k => M.effectiveOpacity(k, 0.78, afterGlobalApply) === 0.78);

// 2. Independent quick-popup scale clamping & persistence
let sc = {};
sc = M.setScale(sc, "calendar", 1.25);
sc = M.setScale(sc, "media", 0.60); // clamps to 0.80
sc = M.setScale(sc, "power", 1.90); // clamps to 1.30
sc = M.setScale(sc, "audio", 1.00); // default -> not stored as override
const scaleChecks = {
    calendar: M.effectiveScale("calendar", sc),
    media: M.effectiveScale("media", sc),
    power: M.effectiveScale("power", sc),
    audio: M.effectiveScale("audio", sc),
    networkDefault: M.effectiveScale("network", sc),
    overrideCount: M.countScaleOverrides(sc),
    hasCal: M.hasScaleOverride("calendar", sc),
    hasAudio: M.hasScaleOverride("audio", sc),
};
const loaded = M.loadBarAppearance({ globalOpacity: 0.74, surfaceOpacityOverrides: ov, surfaceScales: sc }, {});

console.log(JSON.stringify({ opChecks, allBackToGlobal, scaleChecks, loadedScales: loaded.scales, loadedOverrides: loaded.overrides }));
""",
        )
        self.assertAlmostEqual(out["opChecks"]["calendar"], 0.92, places=2)
        self.assertAlmostEqual(out["opChecks"]["media"], 0.50, places=2)
        self.assertAlmostEqual(out["opChecks"]["audioInheritsShared"], 0.65, places=2)
        self.assertAlmostEqual(out["opChecks"]["barInheritsGlobal"], 0.78, places=2)
        self.assertEqual(out["opChecks"]["count"], 3)
        self.assertTrue(out["allBackToGlobal"])

        self.assertAlmostEqual(out["scaleChecks"]["calendar"], 1.25, places=2)
        self.assertAlmostEqual(out["scaleChecks"]["media"], 0.80, places=2)
        self.assertAlmostEqual(out["scaleChecks"]["power"], 1.30, places=2)
        self.assertAlmostEqual(out["scaleChecks"]["audio"], 1.00, places=2)
        self.assertAlmostEqual(out["scaleChecks"]["networkDefault"], 1.00, places=2)
        self.assertEqual(out["scaleChecks"]["overrideCount"], 3)
        self.assertTrue(out["scaleChecks"]["hasCal"])
        self.assertFalse(out["scaleChecks"]["hasAudio"])
        self.assertEqual(out["loadedScales"], {"calendar": 1.25, "media": 0.8, "power": 1.3})
        self.assertAlmostEqual(out["loadedOverrides"]["calendar"], 0.92, places=2)


# =============================================================================
# PHASE 5 — LOCALIZATION FOUNDATION (EN + TR + .DESKTOP)
# =============================================================================
class TestLocalizationFoundation(unittest.TestCase):
    def test_01_locale_engine_detection_fallback_and_interpolation(self):
        out = run_node_module(
            "services/i18n/LocaleEngine.js",
            """
const catalogs = {
    en: {
        "bar.batteryTooltip": "Battery: {percent}% ({state})",
        "only.en": "Hello",
        "one": "{count} item",
        "many": "{count} items",
    },
    tr: {
        "bar.batteryTooltip": "Pil: %{percent} ({state})",
    },
};
console.log(JSON.stringify({
    trFromQt: M.resolveLanguage("tr_TR", "system"),
    enFromQt: M.resolveLanguage("en_US", "system"),
    deFallback: M.resolveLanguage("de_DE", "system"),
    languageListTr: M.resolveLanguage("de:tr_TR:en", "system"),
    lcMessagesTr: M.resolveLanguage(["tr_TR.UTF-8", "en_US"], "system"),
    overrideTr: M.resolveLanguage("en_US", "tr"),
    overrideEn: M.resolveLanguage("tr_TR", "en"),
    qtLocaleTr: M.resolveQtLocaleName("en_US", "tr"),
    qtLocaleSys: M.resolveQtLocaleName("tr_TR.UTF-8", "system"),
    interp: M.translate(catalogs, "tr", "bar.batteryTooltip", { percent: 84, state: "Şarj Oluyor" }),
    fallbackEn: M.translate(catalogs, "tr", "only.en", {}),
    pluralOne: M.translatePlural(catalogs, "en", "one", "many", 1),
    pluralMany: M.translatePlural(catalogs, "en", "one", "many", 4),
}));
""",
        )
        self.assertEqual(out["trFromQt"], "tr")
        self.assertEqual(out["enFromQt"], "en")
        self.assertEqual(out["deFallback"], "en")
        self.assertEqual(out["languageListTr"], "tr")
        self.assertEqual(out["lcMessagesTr"], "tr")
        self.assertEqual(out["overrideTr"], "tr")
        self.assertEqual(out["overrideEn"], "en")
        self.assertEqual(out["qtLocaleTr"], "tr_TR")
        self.assertEqual(out["qtLocaleSys"], "tr_TR")
        self.assertEqual(out["interp"], "Pil: %84 (Şarj Oluyor)")
        self.assertEqual(out["fallbackEn"], "Hello")
        self.assertEqual(out["pluralOne"], "1 item")
        self.assertEqual(out["pluralMany"], "4 items")

    def test_02_en_tr_100_percent_key_placeholder_parity_and_qml_key_audit(self):
        catalogs = run_node_module(
            "services/i18n/translations/en.js",
            "console.log(JSON.stringify({ en: M.MESSAGES, tr: TR.MESSAGES }));",
            extra_modules={"TR": "services/i18n/translations/tr.js"},
        )
        en = catalogs["en"]
        tr = catalogs["tr"]
        self.assertGreater(len(en), 200)
        self.assertEqual(set(en.keys()), set(tr.keys()), "en.js and tr.js keys diverged")

        placeholder_re = re.compile(r"\{[a-zA-Z0-9_]+\}")
        for key in sorted(en.keys()):
            self.assertTrue(str(en[key]).strip(), f"Empty English translation for {key}")
            self.assertTrue(str(tr[key]).strip(), f"Empty Turkish translation for {key}")
            self.assertEqual(
                sorted(placeholder_re.findall(en[key])),
                sorted(placeholder_re.findall(tr[key])),
                f"Placeholder mismatch for key {key}: en={en[key]!r} vs tr={tr[key]!r}",
            )

        # Audit every static I18n.tr("...") / I18n.trn("...", "...") and *Key: "..." key across shell QML/JS
        tr_re = re.compile(r'I18n\.tr\("([a-zA-Z0-9_.-]+)"')
        trn_re = re.compile(r'I18n\.trn\("([a-zA-Z0-9_.-]+)"\s*,\s*"([a-zA-Z0-9_.-]+)"')
        key_prop_re = re.compile(r'(?:titleKey|subtitleKey|labelKey|nameKey|descKey)\s*:\s*"([a-zA-Z0-9_.-]+)"')
        missing = []
        for pattern in ("shell.qml", "components/**/*.qml", "modules/**/*.qml", "modules/**/*.js", "services/**/*.qml"):
            for path in glob.glob(os.path.join(REPO, pattern), recursive=True):
                with open(path, encoding="utf-8") as fh:
                    src = fh.read()
                rel = os.path.relpath(path, REPO)
                for k in tr_re.findall(src):
                    if k not in en or k not in tr:
                        missing.append((rel, k))
                for k1, k2 in trn_re.findall(src):
                    if k1 not in en or k1 not in tr:
                        missing.append((rel, k1))
                    if k2 not in en or k2 not in tr:
                        missing.append((rel, k2))
                for k in key_prop_re.findall(src):
                    if k not in en or k not in tr:
                        missing.append((rel, k))
        self.assertEqual(missing, [], f"Missing i18n keys referenced in UI: {missing}")

    def test_03_scan_apps_localized_desktop_metadata_and_stable_aliases(self):
        mod = load_py_module("scan_apps_i18n", "services/applications/scan_apps.py")
        desktop_content = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=System Settings\n"
            "Name[tr]=Sistem Ayarları\n"
            "GenericName=Configuration Tool\n"
            "GenericName[tr]=Yapılandırma Aracı\n"
            "Comment=Configure your desktop\n"
            "Comment[tr]=Masaüstünüzü yapılandırın\n"
            "Keywords=control;config;\n"
            "Keywords[tr]=denetim;ayar;\n"
            "Exec=systemsettings\n"
            "Icon=preferences-system\n"
            "Categories=Settings;\n"
        )
        with tempfile.TemporaryDirectory(prefix="qskde-desktop-i18n-") as tmp:
            fpath = os.path.join(tmp, "systemsettings.desktop")
            with open(fpath, "w", encoding="utf-8") as fh:
                fh.write(desktop_content)

            with mock.patch.dict(os.environ, {"LC_ALL": "", "LC_MESSAGES": "tr_TR.UTF-8", "LANGUAGE": "tr:en"}, clear=False):
                tr_app = mod.parse_desktop_file(fpath)
            self.assertEqual(tr_app["name"], "Sistem Ayarları")
            self.assertEqual(tr_app["genericName"], "Yapılandırma Aracı")
            self.assertEqual(tr_app["comment"], "Masaüstünüzü yapılandırın")
            # English name stays searchable in keywords, and window-matching aliases stay locale-stable
            kw_lower = [k.lower() for k in tr_app["keywords"]]
            self.assertIn("system settings", kw_lower)
            self.assertIn("ayar", kw_lower)
            self.assertIn("system settings", tr_app["aliases"])

            with mock.patch.dict(os.environ, {"LC_ALL": "", "LC_MESSAGES": "de_DE.UTF-8", "LANG": "de_DE.UTF-8", "LANGUAGE": ""}, clear=False):
                de_app = mod.parse_desktop_file(fpath)
            self.assertEqual(de_app["name"], "System Settings")


# =============================================================================
# PHASE 6 — LOCAL-FIRST MPRIS MEDIA SOURCE POLICY
# =============================================================================
class TestMediaSourcePolicy(unittest.TestCase):
    def test_01_local_first_pause_retention_explicit_select_and_reconnect(self):
        out = run_node_module(
            "services/mpris/MprisPolicy.js",
            """
const spotifyPlaying = { dbusName: "org.mpris.MediaPlayer2.spotify", desktopEntry: "spotify", identity: "Spotify", isPlaying: true, playbackState: "Playing" };
const spotifyPaused = { dbusName: "org.mpris.MediaPlayer2.spotify", desktopEntry: "spotify", identity: "Spotify", isPlaying: false, playbackState: "Paused" };
const firefoxPlaying = { dbusName: "org.mpris.MediaPlayer2.firefox.instance_1", desktopEntry: "firefox", identity: "Firefox", isPlaying: true, playbackState: "Playing" };
const phonePlaying = { dbusName: "org.mpris.MediaPlayer2.kdeconnect.mpris_abc123", desktopEntry: "org.kde.kdeconnect.daemon", identity: "Pixel 8", isPlaying: true, playbackState: "Playing" };
const phonePaused = { dbusName: "org.mpris.MediaPlayer2.kdeconnect.mpris_abc123", desktopEntry: "org.kde.kdeconnect.daemon", identity: "Pixel 8", isPlaying: false, playbackState: "Paused" };

// 1. Verified classification
const cls = {
    spotify: M.isRemotePlayer(spotifyPlaying),
    firefox: M.isRemotePlayer(firefoxPlaying),
    phone: M.isRemotePlayer(phonePlaying),
};

// 2. Local paused + KDE Connect playing -> MUST RETAIN paused local player by default!
const retainLocalOverPhone = M.selectPlayer([phonePlaying, spotifyPaused], {
    explicitKey: "",
    currentKey: spotifyPaused.dbusName,
    allowRemotePlayers: false,
});

// 3. Even if allowRemotePlayers=true, pausing the local player retains it instead of jumping to KDE Connect
const retainLocalEvenWhenRemoteAllowed = M.selectPlayer([phonePlaying, spotifyPaused], {
    explicitKey: "",
    currentKey: spotifyPaused.dbusName,
    allowRemotePlayers: true,
});

// 4. Second local player starts playing while first local pauses -> switches to playing local
const switchSecondLocal = M.selectPlayer([spotifyPaused, firefoxPlaying, phonePlaying], {
    explicitKey: "",
    currentKey: spotifyPaused.dbusName,
    allowRemotePlayers: false,
});

// 5. Only KDE Connect exists with allowRemotePlayers=false -> does not auto-select remote, reports remoteCount=1
const onlyPhoneDisallowed = M.selectPlayer([phonePlaying], {
    explicitKey: "",
    currentKey: "",
    allowRemotePlayers: false,
});

// 6. Only KDE Connect exists with allowRemotePlayers=true -> participates cleanly
const onlyPhoneAllowed = M.selectPlayer([phonePlaying], {
    explicitKey: "",
    currentKey: "",
    allowRemotePlayers: true,
});

// 7. Explicit user selection of KDE Connect works even when allowRemotePlayers=false and local exists
const explicitPhone = M.selectPlayer([spotifyPlaying, phonePaused], {
    explicitKey: phonePaused.dbusName,
    currentKey: spotifyPlaying.dbusName,
    allowRemotePlayers: false,
});

// 8. Disappearance of explicitly selected player clears explicitRetained and falls back to local
const phoneDisappeared = M.selectPlayer([spotifyPaused], {
    explicitKey: phonePaused.dbusName,
    currentKey: phonePaused.dbusName,
    allowRemotePlayers: false,
});

console.log(JSON.stringify({
    cls, retainLocalOverPhone, retainLocalEvenWhenRemoteAllowed,
    switchSecondLocal, onlyPhoneDisallowed, onlyPhoneAllowed,
    explicitPhone, phoneDisappeared
}));
""",
        )
        self.assertFalse(out["cls"]["spotify"])
        self.assertFalse(out["cls"]["firefox"])
        self.assertTrue(out["cls"]["phone"])

        self.assertEqual(out["retainLocalOverPhone"]["key"], "org.mpris.MediaPlayer2.spotify")
        self.assertFalse(out["retainLocalOverPhone"]["isRemote"])

        self.assertEqual(out["retainLocalEvenWhenRemoteAllowed"]["key"], "org.mpris.MediaPlayer2.spotify")
        self.assertFalse(out["retainLocalEvenWhenRemoteAllowed"]["isRemote"])

        self.assertEqual(out["switchSecondLocal"]["key"], "org.mpris.MediaPlayer2.firefox.instance_1")

        self.assertIsNone(out["onlyPhoneDisallowed"]["player"])
        self.assertEqual(out["onlyPhoneDisallowed"]["remoteCount"], 1)

        self.assertEqual(out["onlyPhoneAllowed"]["key"], "org.mpris.MediaPlayer2.kdeconnect.mpris_abc123")
        self.assertTrue(out["onlyPhoneAllowed"]["isRemote"])

        self.assertEqual(out["explicitPhone"]["key"], "org.mpris.MediaPlayer2.kdeconnect.mpris_abc123")
        self.assertTrue(out["explicitPhone"]["explicitRetained"])

        self.assertEqual(out["phoneDisappeared"]["key"], "org.mpris.MediaPlayer2.spotify")
        self.assertFalse(out["phoneDisappeared"]["explicitRetained"])

    def test_02_all_media_surfaces_share_mpris_service_policy(self):
        for rel in ("modules/bar/MediaModule.qml", "modules/media/MediaPopup.qml", "modules/controlcenter/MediaControl.qml"):
            src = read(rel)
            self.assertIn("MprisService.", src, rel)
        self.assertIn("MprisService.selectPlayer(", read("modules/media/MediaPopup.qml"))
        self.assertIn("MprisService.selectPlayer(", read("modules/controlcenter/MediaControl.qml"))


# =============================================================================
# PHASE 7 — SHARED SLIDER INTERACTION
# =============================================================================
class TestSharedSliderInteraction(unittest.TestCase):
    def test_01_slider_math_out_of_bounds_clamping_quantization_and_dedup(self):
        out = run_node_module(
            "components/SliderMath.js",
            """
console.log(JSON.stringify({
    leftOutOfBounds: M.valueFromPointerX(-140, 200, 0.20, 1.00, 0.02),
    rightOutOfBounds: M.valueFromPointerX(420, 200, 0.20, 1.00, 0.02),
    midOpacity: M.valueFromPointerX(100, 200, 0.20, 1.00, 0.02),
    barHeightStep: M.valueFromPointerX(100, 200, 24, 64, 2),
    zeroWidth: M.valueFromPointerX(50, 0, 10, 90, 5),
    normMid: M.normalizedProgress(60, 20, 100),
    normClampedHigh: M.normalizedProgress(150, 20, 100),
    dedupSame: M.valuesDiffer(0.5000001, 0.50, 0.02),
    dedupDifferent: M.valuesDiffer(0.52, 0.50, 0.02),
}));
""",
        )
        self.assertAlmostEqual(out["leftOutOfBounds"], 0.20, places=4)
        self.assertAlmostEqual(out["rightOutOfBounds"], 1.00, places=4)
        self.assertAlmostEqual(out["midOpacity"], 0.60, places=4)
        self.assertEqual(out["barHeightStep"], 44)
        self.assertEqual(out["zeroWidth"], 10)
        self.assertAlmostEqual(out["normMid"], 0.5, places=4)
        self.assertAlmostEqual(out["normClampedHigh"], 1.0, places=4)
        self.assertFalse(out["dedupSame"])
        self.assertTrue(out["dedupDifferent"])

    def test_02_slider_qml_grab_retention_async_isolation_and_controls(self):
        src = read("components/Slider.qml")
        self.assertIn("preventStealing: true", src)
        self.assertIn("&& !root._dragging", src)
        self.assertIn("onReleased:", src)
        self.assertIn("onCanceled:", src)
        self.assertIn("_lastEmittedValue", src)
        self.assertIn("wheel.accepted = true;", src)
        self.assertIn("Qt.Key_Home", src)
        self.assertIn("Qt.Key_End", src)
        self.assertIn("Accessible.Slider", src)


# =============================================================================
# PHASE 9 — RELEASE METADATA & ARENA PACKAGING INCLUSION
# =============================================================================
class TestReleaseMetadataAndPackaging(unittest.TestCase):
    def test_01_release_json_readmes_and_bilingual_notes(self):
        meta = json.loads(read("release.json"))
        self.assertEqual(meta["version"], "ab.0.2")
        self.assertEqual(meta["channel"], "alpha-beta")
        self.assertIs(meta["prerelease"], True)
        self.assertEqual(meta["min_installer_schema"], 1)
        self.assertIn("linux", meta["platforms"])
        self.assertEqual(meta["quickshell_min"], "0.3.2")

        # Bilingual release notes for both QS-KDE ab.0.2 and Arena Manager v0.1.2
        for rel, token in (
            ("docs/releases/ab.0.2.md", "ab.0.2"),
            ("docs/releases/ab.0.2.tr.md", "ab.0.2"),
            ("docs/releases/arena-manager-v0.1.2.md", "v0.1.2"),
            ("docs/releases/arena-manager-v0.1.2.tr.md", "v0.1.2"),
        ):
            self.assertTrue(os.path.isfile(os.path.join(REPO, rel)), f"Missing release notes: {rel}")
            self.assertIn(token, read(rel))

        # English & Turkish READMEs must lead with Arena Manager v0.1.2 AppImage
        # as primary download and keep shell release ab.0.2 as secondary link.
        for rel, primary_text in (
            ("README.md", "Download Arena Manager (AppImage)"),
            ("README.tr.md", "Arena Manager'ı İndir (AppImage)"),
        ):
            txt = read(rel)
            idx_mgr = txt.find(primary_text)
            idx_mgr_tag = txt.find("releases/tag/arena-manager-v0.1.2")
            idx_shell_tag = txt.find("releases/tag/ab.0.2")
            self.assertNotEqual(idx_mgr, -1, f"{rel} missing primary CTA")
            self.assertNotEqual(idx_mgr_tag, -1, f"{rel} missing arena-manager-v0.1.2 link")
            self.assertNotEqual(idx_shell_tag, -1, f"{rel} missing ab.0.2 secondary link")
            self.assertLess(idx_mgr_tag, idx_shell_tag, f"{rel} must list Arena Manager before shell release")
            self.assertIn("QS-KDE-Arena-Manager-0.1.2-x86_64.AppImage", txt)
            self.assertIn("QS-KDE-Arena-Manager-0.1.2-x86_64.AppImage.sha256", txt)
            self.assertIn("docs/assets/showcase/desktop.webp", txt)

    def test_02_arena_installer_packages_all_new_ab02_runtime_files(self):
        arena = load_py_module("arena_installer_pkg_check", "installer/arena_installer.py")
        required_runtime_files = [
            "components/SliderMath.js",
            "modules/bar/NotificationsModule.qml",
            "modules/launcher/LauncherGeometry.js",
            "modules/notifications/NotificationCenterPopup.qml",
            "modules/settings/LauncherPage.qml",
            "services/clipboard/ClipboardPolicy.js",
            "services/clipboard/ClipboardService.qml",
            "services/clipboard/KlipperHost.qml",
            "services/clipboard/qmldir",
            "services/config/BarModules.js",
            "services/config/SurfaceAppearance.js",
            "services/core/ScreenGuard.js",
            "services/i18n/I18n.qml",
            "services/i18n/LocaleEngine.js",
            "services/i18n/qmldir",
            "services/i18n/translations/en.js",
            "services/i18n/translations/tr.js",
            "services/kwin/ShortcutService.qml",
            "services/kwin/ShortcutState.js",
            "services/kwin/scripts/kwin-super-launcher.py",
            "services/kwin/scripts/qs-kde-launcher-toggle.sh",
            "services/mpris/MprisPolicy.js",
            "services/notifications/NotificationHistory.js",
        ]
        for rel in required_runtime_files:
            full = os.path.join(REPO, rel)
            self.assertTrue(os.path.isfile(full), f"Missing runtime file: {rel}")
            self.assertFalse(
                arena.is_excluded_source(rel),
                f"Arena Installer must NOT exclude runtime file {rel}",
            )

        # Local AppImage build caches/artifacts must never enter shell releases
        for excluded in (
            "dist-appimage/QS-KDE-Arena-Manager-0.1.2-x86_64.AppImage",
            ".build-venv/bin/python",
            ".build-tools/appimagetool-x86_64.AppImage",
        ):
            self.assertTrue(arena.is_excluded_source(excluded), f"Must exclude {excluded}")

    def test_03_ab01_to_ab02_upgrade_preserves_user_config_and_rollback(self):
        """Verify existing ab.0.1 user configuration files survive an upgrade to
        ab.0.2 and a rollback back to ab.0.1 completely untouched."""
        arena = load_py_module("arena_installer_upgrade_cfg", "installer/arena_installer.py")
        with tempfile.TemporaryDirectory(prefix="qskde-ab01-ab02-upgrade-") as tmp:
            env = {
                "HOME": tmp,
                "XDG_DATA_HOME": os.path.join(tmp, ".local", "share"),
                "XDG_CONFIG_HOME": os.path.join(tmp, ".config"),
                "XDG_STATE_HOME": os.path.join(tmp, ".local", "state"),
            }
            paths = arena.Paths(env)

            # Seed existing ab.0.1 user configuration before install/upgrade
            os.makedirs(paths.user_config_dir, exist_ok=True)
            bar_cfg_path = os.path.join(paths.user_config_dir, "bar_config.json")
            dock_cfg_path = os.path.join(paths.user_config_dir, "dock_config.json")
            bar_raw = json.dumps({"opacity": 0.55, "controlCenterOpacity": 0.92, "height": 34}, indent=2) + "\n"
            dock_raw = json.dumps({"opacity": 0.62, "iconSize": 48, "monitors": ["eDP-1"]}, indent=2) + "\n"
            with open(bar_cfg_path, "w", encoding="utf-8") as fh:
                fh.write(bar_raw)
            with open(dock_cfg_path, "w", encoding="utf-8") as fh:
                fh.write(dock_raw)

            # Minimal valid ab.0.1 source tree (upgraded into real repo ab.0.2)
            src_01 = os.path.join(tmp, "src-ab01")
            os.makedirs(src_01, exist_ok=True)
            with open(os.path.join(src_01, "shell.qml"), "w", encoding="utf-8") as fh:
                fh.write("import QtQuick\nItem {}\n")
            with open(os.path.join(src_01, "release.json"), "w", encoding="utf-8") as fh:
                json.dump(
                    {"version": "ab.0.1", "min_installer_schema": 1, "platforms": ["linux"], "quickshell_min": "0.3.2"},
                    fh,
                )

            parser = arena.build_parser()

            # 1. Install ab.0.1
            args_01 = parser.parse_args(["install", src_01, "--allow-incompatible"])
            self.assertEqual(arena.cmd_install(args_01, paths), arena.EXIT_OK)
            self.assertEqual(os.readlink(paths.current), os.path.join("releases", "ab.0.1"))

            # 2. Dry-run update to real ab.0.2 checkout must not mutate pointer or configs
            args_dry = parser.parse_args(["update", REPO, "--dry-run", "--allow-incompatible"])
            self.assertEqual(arena.cmd_install(args_dry, paths), arena.EXIT_OK)
            self.assertEqual(os.readlink(paths.current), os.path.join("releases", "ab.0.1"))

            # 3. Real update to real ab.0.2 checkout
            args_02 = parser.parse_args(["update", REPO, "--allow-incompatible"])
            self.assertEqual(arena.cmd_install(args_02, paths), arena.EXIT_OK)
            self.assertEqual(os.readlink(paths.current), os.path.join("releases", "ab.0.2"))
            self.assertTrue(
                os.path.isfile(os.path.join(paths.release_path("ab.0.2"), "services", "core", "ScreenGuard.js"))
            )
            self.assertTrue(
                os.path.isfile(
                    os.path.join(
                        paths.release_path("ab.0.2"),
                        "modules",
                        "notifications",
                        "NotificationCenterPopup.qml",
                    )
                )
            )
            # User configs preserved verbatim
            with open(bar_cfg_path, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), bar_raw)
            with open(dock_cfg_path, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), dock_raw)

            # 4. Rollback back to ab.0.1 preserves user configs verbatim
            args_rb = parser.parse_args(["rollback"])
            with mock.patch.dict(os.environ, {"DBUS_SESSION_BUS_ADDRESS": ""}, clear=False):
                self.assertEqual(arena.cmd_rollback(args_rb, paths), arena.EXIT_OK)
            self.assertEqual(os.readlink(paths.current), os.path.join("releases", "ab.0.1"))
            with open(bar_cfg_path, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), bar_raw)
            with open(dock_cfg_path, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), dock_raw)


if __name__ == "__main__":
    unittest.main()
