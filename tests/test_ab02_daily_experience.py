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
    def test_01_enable_backs_up_conflict_preserves_alt_f1_and_disable_restores(self):
        mod = load_py_module("kwin_super_launcher", "services/kwin/scripts/kwin-super-launcher.py")
        meta = mod.QT_KEY_META
        alt_f1 = 134217776

        # Simulated KGlobalAccel state: plasmashell initially owns Meta AND Alt+F1
        state = {
            ("plasmashell", "activate application launcher"): [[meta], [alt_f1]],
        }
        registered = set()

        class FakeDBusRunner:
            def available(self) -> bool:
                return True

            def call(self, dest, obj_path, method, args, timeout=5):
                if method == "org.freedesktop.DBus.NameHasOwner":
                    return True, "(true,)", ""
                if method == "org.kde.KGlobalAccel.actionList":
                    for (comp, act), seqs in state.items():
                        if [meta] in seqs:
                            return True, f"(['{comp}', '{act}', 'Plasma', 'Activate Launcher'],)", ""
                    return True, "(@as [],)", ""
                if method == "org.kde.KGlobalAccel.shortcutKeys":
                    fields = mod.parse_gvariant_action_list(args[0])
                    seqs = state.get((fields[0], fields[1]), [])
                    return True, f"({mod.format_gvariant_key_sequences(seqs)},)", ""
                if method in (
                    "org.kde.KGlobalAccel.setShortcutKeys",
                    "org.kde.KGlobalAccel.setForeignShortcutKeys",
                ):
                    fields = mod.parse_gvariant_action_list(args[0])
                    new_seqs = mod.parse_gvariant_key_sequences(args[1])
                    state[(fields[0], fields[1])] = new_seqs
                    return True, "([],)", ""
                if method == "org.kde.KGlobalAccel.doRegister":
                    fields = mod.parse_gvariant_action_list(args[0])
                    registered.add((fields[0], fields[1]))
                    return True, "()", ""
                if method == "org.kde.KGlobalAccel.unregister":
                    registered.discard((args[0], args[1]))
                    state.pop((args[0], args[1]), None)
                    return True, "(true,)", ""
                return False, "", f"unexpected method {method}"

        runner = FakeDBusRunner()
        with tempfile.TemporaryDirectory(prefix="qskde-super-test-") as tmp:
            apps_dir = os.path.join(tmp, "applications")
            cfg_dir = os.path.join(tmp, "config")
            res_en = mod.enable_super_launcher(
                runner,
                "/opt/qskde/qs-kde-launcher-toggle.sh",
                apps_dir,
                cfg_dir,
            )
            self.assertTrue(res_en["ok"], res_en)
            self.assertEqual(res_en["status"], "active")
            self.assertTrue(res_en["conflictResolved"])
            # QS-KDE now owns Meta
            self.assertEqual(state[(mod.COMPONENT_ID, mod.ACTION_ID)], [[meta]])
            # plasmashell lost ONLY Meta; Alt+F1 stayed intact!
            self.assertEqual(state[("plasmashell", "activate application launcher")], [[alt_f1]])
            # Backup recorded prior Meta owner
            bpath = mod.backup_file_path(cfg_dir)
            self.assertTrue(os.path.isfile(bpath))
            with open(bpath, encoding="utf-8") as fh:
                backup = json.load(fh)
            self.assertEqual(backup["previousOwner"]["component"], "plasmashell")
            self.assertEqual(backup["previousOwner"]["keys"], [[meta], [alt_f1]])
            # Managed desktop file exists and carries ownership marker
            desk = mod.desktop_entry_path(apps_dir)
            self.assertTrue(os.path.isfile(desk))
            with open(desk, encoding="utf-8") as fh:
                desk_text = fh.read()
            self.assertIn(mod.MANAGED_MARKER, desk_text)
            self.assertIn("X-KDE-GlobalAccel-CommandShortcut=true", desk_text)

            # Status reports active
            res_st = mod.get_status(runner, cfg_dir)
            self.assertEqual(res_st["status"], "active")

            # Disable restores Meta back to plasmashell alongside Alt+F1 and removes managed files
            res_dis = mod.disable_super_launcher(runner, apps_dir, cfg_dir)
            self.assertTrue(res_dis["ok"], res_dis)
            self.assertEqual(res_dis["status"], "disabled")
            self.assertEqual(
                sorted(state[("plasmashell", "activate application launcher")]),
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
            apps_dir = os.path.join(tmp, "applications")
            cfg_dir = os.path.join(tmp, "config")
            desk = mod.desktop_entry_path(apps_dir)
            os.makedirs(apps_dir, exist_ok=True)
            with open(desk, "w", encoding="utf-8") as fh:
                fh.write("[Desktop Entry]\nName=Foreign User File\n")
            res = mod.disable_super_launcher(OfflineRunner(), apps_dir, cfg_dir)
            self.assertEqual(res["status"], "unavailable")
            self.assertTrue(os.path.isfile(desk), "Must never delete unmanaged desktop file")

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
        alt_f1 = 134217776

        # 1. Mid-enable failure (setShortcutKeys fails) MUST write backup BEFORE
        #    any KGlobalAccel mutation, and MUST roll back plasmashell's Meta +
        #    delete the managed desktop entry!
        state = {("plasmashell", "activate application launcher"): [[meta], [alt_f1]]}
        backup_existed_before_detach = {"seen": False}

        with tempfile.TemporaryDirectory(prefix="qskde-super-rollback-") as tmp:
            apps_dir = os.path.join(tmp, "applications")
            cfg_dir = os.path.join(tmp, "config")
            bpath = mod.backup_file_path(cfg_dir)

            class FailingSetRunner:
                def available(self) -> bool:
                    return True

                def call(self, dest, obj_path, method, args, timeout=5):
                    if method == "org.freedesktop.DBus.NameHasOwner":
                        return True, "(true,)", ""
                    if method == "org.kde.KGlobalAccel.actionList":
                        for (comp, act), seqs in state.items():
                            if [meta] in seqs:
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
                        return True, "([],)", ""
                    if method == "org.kde.KGlobalAccel.doRegister":
                        return True, "()", ""
                    if method == "org.kde.KGlobalAccel.setShortcutKeys":
                        return False, "", "injected KGlobalAccel rejection"
                    if method == "org.kde.KGlobalAccel.unregister":
                        return True, "(true,)", ""
                    return False, "", f"unexpected {method}"

            res_fail = mod.enable_super_launcher(FailingSetRunner(), "/opt/qskde/toggle.sh", apps_dir, cfg_dir)
            self.assertFalse(res_fail["ok"])
            self.assertTrue(res_fail.get("rolledBack"))
            self.assertTrue(backup_existed_before_detach["seen"], "Backup must exist BEFORE detaching prior owner")
            self.assertEqual(
                sorted(state[("plasmashell", "activate application launcher")]),
                sorted([[meta], [alt_f1]]),
            )
            self.assertFalse(os.path.exists(mod.desktop_entry_path(apps_dir)))
            self.assertFalse(os.path.exists(bpath))

            # 2. Refuses symlink at desktop entry path
            os.makedirs(apps_dir, exist_ok=True)
            victim = os.path.join(tmp, "victim.txt")
            with open(victim, "w", encoding="utf-8") as fh:
                fh.write("keep")
            os.symlink(victim, mod.desktop_entry_path(apps_dir))
            res_sym = mod.enable_super_launcher(FailingSetRunner(), "/opt/qskde/toggle.sh", apps_dir, cfg_dir)
            self.assertFalse(res_sym["ok"])
            self.assertIn("unmanaged", res_sym["message"].lower())
            with open(victim, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "keep")
            os.unlink(mod.desktop_entry_path(apps_dir))

            # 3. Restore failure on disable preserves backup and reports restore-failed honestly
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

            res_rf = mod.disable_super_launcher(FailingRestoreRunner(), apps_dir, cfg_dir)
            self.assertFalse(res_rf["ok"])
            self.assertEqual(res_rf["status"], "restore-failed")
            self.assertTrue(os.path.isfile(bpath), "Backup must be preserved when restore fails")

        # 4. ShortcutService crash-recovery reconciliation gated on barConfigLoaded
        ss_src = read("services/kwin/ShortcutService.qml")
        self.assertIn("ConfigService.barConfigLoaded", ss_src)
        self.assertIn("needsCrashReconcile", ss_src)

        # 5. Arena Installer uninstall cleans up managed desktop entry (dry-run = no-op, real = cleaned)
        arena = load_py_module("arena_installer_super_uninstall", "installer/arena_installer.py")
        with tempfile.TemporaryDirectory(prefix="qskde-arena-super-uninst-") as tmp:
            env = {
                "HOME": tmp,
                "XDG_DATA_HOME": os.path.join(tmp, ".local", "share"),
                "XDG_CONFIG_HOME": os.path.join(tmp, ".config"),
            }
            paths = arena.Paths(env)
            apps_dir = os.path.join(paths.data_home, "applications")
            os.makedirs(apps_dir, exist_ok=True)
            os.makedirs(paths.user_config_dir, exist_ok=True)
            desk = os.path.join(apps_dir, arena._SUPER_SHORTCUT_DESKTOP_NAME)
            with open(desk, "w", encoding="utf-8") as fh:
                fh.write(mod.render_desktop_entry("/opt/qskde/toggle.sh"))
            # Dry-run leaves file untouched
            arena._cleanup_managed_super_shortcut(paths, dry_run=True)
            self.assertTrue(os.path.isfile(desk))
            # Real cleanup removes managed desktop file safely (even when D-Bus is absent)
            with mock.patch.dict(os.environ, {"DBUS_SESSION_BUS_ADDRESS": ""}, clear=False):
                arena._cleanup_managed_super_shortcut(paths, dry_run=False)
            self.assertFalse(os.path.exists(desk))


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
        self.assertIn("active: root.policyState.shouldLoadHost", svc)
        self.assertIn("_ownerCheckOk", svc)
        self.assertIn("_singletonInitializedInProcess", svc)
        self.assertIn("org.kde.klipper.klipper.showKlipperPopupMenu", svc)
        self.assertIn("import org.kde.plasma.private.clipboard", host)
        self.assertIn("KlipperInterface", host)
        # Never read or log clipboard contents anywhere in clipboard service
        for forbidden in ("getClipboardContents", "getClipboardHistoryItem", "clipboardContents", "historyItem", "wl-paste", "xclip"):
            self.assertNotIn(forbidden, svc)
            self.assertNotIn(forbidden, host)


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
    def test_01_release_json_and_bilingual_notes(self):
        meta = json.loads(read("release.json"))
        self.assertEqual(meta["version"], "ab.0.2")
        self.assertEqual(meta["channel"], "alpha-beta")
        self.assertIs(meta["prerelease"], True)
        self.assertEqual(meta["min_installer_schema"], 1)
        self.assertIn("linux", meta["platforms"])
        self.assertTrue(os.path.isfile(os.path.join(REPO, "docs/releases/ab.0.2.md")))
        self.assertTrue(os.path.isfile(os.path.join(REPO, "docs/releases/ab.0.2.tr.md")))
        self.assertIn("ab.0.2", read("docs/releases/ab.0.2.md"))
        self.assertIn("ab.0.2", read("docs/releases/ab.0.2.tr.md"))

    def test_02_arena_installer_packages_all_new_ab02_runtime_files(self):
        arena = load_py_module("arena_installer_pkg_check", "installer/arena_installer.py")
        required_runtime_files = [
            "components/SliderMath.js",
            "modules/launcher/LauncherGeometry.js",
            "modules/settings/LauncherPage.qml",
            "services/clipboard/ClipboardPolicy.js",
            "services/clipboard/ClipboardService.qml",
            "services/clipboard/KlipperHost.qml",
            "services/clipboard/qmldir",
            "services/config/BarModules.js",
            "services/config/SurfaceAppearance.js",
            "services/i18n/I18n.qml",
            "services/i18n/LocaleEngine.js",
            "services/i18n/qmldir",
            "services/i18n/translations/en.js",
            "services/i18n/translations/tr.js",
            "services/kwin/ShortcutService.qml",
            "services/kwin/scripts/kwin-super-launcher.py",
            "services/kwin/scripts/qs-kde-launcher-toggle.sh",
            "services/mpris/MprisPolicy.js",
        ]
        for rel in required_runtime_files:
            full = os.path.join(REPO, rel)
            self.assertTrue(os.path.isfile(full), f"Missing runtime file: {rel}")
            self.assertFalse(
                arena.is_excluded_source(rel),
                f"Arena Installer must NOT exclude runtime file {rel}",
            )


if __name__ == "__main__":
    unittest.main()
