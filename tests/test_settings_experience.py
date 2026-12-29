#!/usr/bin/env python3
"""
Focused behavioral and contract regressions for QS-KDE ab.0.1 Settings Experience Overhaul.

Covers:
1. Exact 3-group, 8-page information architecture & 4 Dock subpages.
2. Bounded window sizing (~1000x720 capped to monitor bounds, zero fullscreen scrim).
3. Synonym-aware Settings search routing & section targeting (Node vm behavioral tests).
4. Single canonical home per setting (zero duplicate editable controls across pages).
5. Zero write-on-navigation & truthful out-of-range slider preservation.
6. Complete 45-control feature inventory migration verification.
7. Full Qt6 and Qt5 qmllint verification across all modular Settings QML files.

SAFE-BY-DEFAULT: Executes pure Node `vm` behavioral tests, static/contract checks,
and qmllint. Never launches graphical clients, compositors, or live host D-Bus probes.
"""

import glob
import json
import os
import re
import shutil
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as fh:
        return fh.read()


def run_node_nav(script_body):
    node = shutil.which("node")
    if not node:
        raise unittest.SkipTest("node not installed")
    driver = (
        "const fs = require('fs'), vm = require('vm');\n"
        "const ctx = { Object, Math, Number, String, Boolean, Array, isFinite };\n"
        "vm.createContext(ctx);\n"
        "vm.runInContext(fs.readFileSync(process.argv[1], 'utf8').replace(/^\\.pragma.*$/m, ''), ctx);\n"
        "const M = ctx;\n"
        + script_body
    )
    proc = subprocess.run(
        [node, "-e", driver, os.path.join(REPO, "modules/settings/SettingsNavigation.js")],
        capture_output=True,
        text=True,
        timeout=20,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node failed:\n{proc.stderr}")
    return json.loads(proc.stdout)


class TestSettingsNavigationAndSearch(unittest.TestCase):
    def test_01_exact_information_architecture_and_dock_subpages(self):
        out = run_node_nav(
            """
console.log(JSON.stringify({
    groups: M.NAV_GROUPS.map(g => ({ title: g.title, pages: g.pages.map(p => ({ id: p.id, title: p.title })) })),
    dockSubpages: M.DOCK_SUBPAGES.map(s => ({ id: s.id, label: s.label })),
    allSearchValid: M.SEARCH_ITEMS.every(it => M.isValidPage(it.pageId) && (it.pageId !== "dock" || M.isValidDockSubpage(it.subpageId))),
}));
"""
        )
        self.assertEqual(
            out["groups"],
            [
                {
                    "title": "PERSONALIZATION",
                    "pages": [
                        {"id": "appearance", "title": "Appearance"},
                        {"id": "layout", "title": "Desktop Layout"},
                        {"id": "bar", "title": "Top Bar"},
                        {"id": "dock", "title": "Dock"},
                        {"id": "launcher", "title": "Launcher"},
                        {"id": "controlcenter", "title": "Control Center"},
                    ],
                },
                {
                    "title": "DESKTOP",
                    "pages": [
                        {"id": "displays", "title": "Displays"},
                        {"id": "tray", "title": "System Tray"},
                    ],
                },
                {
                    "title": "SYSTEM",
                    "pages": [
                        {"id": "system", "title": "System"},
                    ],
                },
            ],
        )
        self.assertEqual(
            out["dockSubpages"],
            [
                {"id": "appearance", "label": "Appearance"},
                {"id": "behavior", "label": "Behavior"},
                {"id": "previews", "label": "Window Previews"},
                {"id": "stacks", "label": "Stacks"},
            ],
        )
        self.assertTrue(out["allSearchValid"])

    def test_02_synonym_search_routes_to_canonical_pages(self):
        out = run_node_nav(
            """
function topPages(q) {
    return M.searchSettings(q).map(r => ({ id: r.id, pageId: r.pageId, subpageId: r.subpageId, sectionKey: r.sectionKey }));
}
console.log(JSON.stringify({
    empty: topPages("   "),
    transparency: topPages("transparency"),
    blur: topPages("blur"),
    brightnessOsd: topPages("brightness osd"),
    monitor: topPages("monitor"),
    magnification: topPages("magnification"),
    livePreview: topPages("live preview"),
    folderStack: topPages("folder stack"),
    reducedMotion: topPages("reduced motion"),
    preset: topPages("classic preset"),
    tray: topPages("system tray"),
}));
"""
        )
        self.assertEqual(out["empty"], [])
        # Transparency surfaces opacity settings across Bar, Dock, Control Center
        trans_pages = {r["pageId"] for r in out["transparency"]}
        self.assertTrue({"bar", "dock", "controlcenter"}.issubset(trans_pages))

        self.assertEqual(out["blur"][0]["pageId"], "appearance")
        self.assertEqual(out["blur"][0]["sectionKey"], "effects")

        self.assertEqual(out["brightnessOsd"][0]["pageId"], "system")
        self.assertEqual(out["brightnessOsd"][0]["sectionKey"], "system-standalone")

        self.assertTrue(any(r["pageId"] == "displays" for r in out["monitor"]))
        self.assertEqual(out["monitor"][0]["pageId"], "displays")

        self.assertEqual(out["magnification"][0]["pageId"], "dock")
        self.assertEqual(out["magnification"][0]["subpageId"], "behavior")

        self.assertEqual(out["livePreview"][0]["pageId"], "dock")
        self.assertEqual(out["livePreview"][0]["subpageId"], "previews")

        self.assertEqual(out["folderStack"][0]["pageId"], "dock")
        self.assertEqual(out["folderStack"][0]["subpageId"], "stacks")

        self.assertEqual(out["reducedMotion"][0]["pageId"], "appearance")
        self.assertEqual(out["preset"][0]["pageId"], "layout")
        self.assertEqual(out["tray"][0]["pageId"], "tray")

    def test_03_window_bounds_and_out_of_range_slider_truthfulness(self):
        out = run_node_nav(
            """
console.log(JSON.stringify({
    fhd: M.windowBounds(1920, 1080),
    qhd: M.windowBounds(2560, 1440),
    hd720: M.windowBounds(1280, 720),
    small: M.windowBounds(800, 600),
    inRange: M.isOutOfSliderRange(32, 24, 64),
    aboveRange: M.isOutOfSliderRange(96, 24, 64),
    belowRange: M.isOutOfSliderRange(0.12, 0.20, 1.00),
    edgeMin: M.isOutOfSliderRange(0.20, 0.20, 1.00),
    edgeMax: M.isOutOfSliderRange(1.30, 0.80, 1.30),
}));
"""
        )
        self.assertEqual(out["fhd"]["width"], 1000)
        self.assertEqual(out["fhd"]["height"], 720)
        self.assertEqual(out["qhd"]["width"], 1000)
        self.assertEqual(out["qhd"]["height"], 720)
        # Never exceeds screen bounds on 720p or 800x600 displays
        self.assertLessEqual(out["hd720"]["width"], 1280 - 48)
        self.assertLessEqual(out["hd720"]["height"], 720 - 80)
        self.assertLessEqual(out["small"]["width"], 800 - 48)
        self.assertLessEqual(out["small"]["height"], 600 - 80)
        self.assertTrue(out["small"]["compact"])

        self.assertFalse(out["inRange"])
        self.assertTrue(out["aboveRange"])
        self.assertTrue(out["belowRange"])
        self.assertFalse(out["edgeMin"])
        self.assertFalse(out["edgeMax"])


class TestSettingsCanonicalOwnershipAndSafety(unittest.TestCase):
    def test_01_bounded_window_without_fullscreen_scrim_and_no_write_on_navigation(self):
        win = read("modules/settings/SettingsWindow.qml")
        self.assertNotIn("top: true", win)
        self.assertNotIn("bottom: true", win)
        self.assertNotIn("Theme.glassBackdrop", win)
        self.assertIn("top: false", win)
        self.assertIn("bottom: false", win)
        self.assertIn("left: false", win)
        self.assertIn("right: false", win)
        self.assertIn("mask: Region {\n            item: mainContainer\n        }", win)
        self.assertIn("WlrLayershell.layer: WlrLayer.Top", win)
        self.assertIn('WlrLayershell.namespace: "quickshell:settings"', win)
        self.assertIn("Keys.onEscapePressed: settingsWin.closeSettings()", win)
        # Opening, navigating, searching, or closing SettingsWindow must never mutate config
        self.assertIsNone(re.search(r"ConfigService\.(set[A-Z]|reset[A-Z]|save[A-Z]|add[A-Z]|remove[A-Z]|clear[A-Z]|apply[A-Z]|toggle(?:Bar|Dock))", win))
        self.assertNotIn("ThemeService.saveThemeSelection", win)

    def test_02_single_canonical_location_zero_duplicate_controls(self):
        pages = {
            os.path.basename(p): read(os.path.relpath(p, REPO))
            for p in sorted(glob.glob(os.path.join(REPO, "modules/settings/*Page.qml")))
        }
        canonical_owners = {
            "ThemeService.saveThemeSelection(": "AppearancePage.qml",
            "ConfigService.setGlobalOpacity(": "AppearancePage.qml",
            "ConfigService.applyGlobalOpacityToAll(": "AppearancePage.qml",
            "ConfigService.setPopupOpacity(": "AppearancePage.qml",
            "ConfigService.setSurfaceScale(": "AppearancePage.qml",
            "ConfigService.clearSurfaceScale(": "AppearancePage.qml",
            "ConfigService.resetAllQuickPopupAppearances(": "AppearancePage.qml",
            "ConfigService.setSettingsOpacity(": "AppearancePage.qml",
            "ConfigService.setSettingsScale(": "AppearancePage.qml",
            "ConfigService.setLanguageOverride(": "AppearancePage.qml",
            "ConfigService.setBlurEnabled(": "AppearancePage.qml",
            "ConfigService.setReducedMotion(": "AppearancePage.qml",
            "ConfigService.applyLayoutPreset(": "DesktopLayoutPage.qml",
            "ConfigService.setBarEnabled(": "TopBarPage.qml",
            "ConfigService.setBarModuleVisible(": "TopBarPage.qml",
            "ConfigService.resetBarModuleVisibility(": "TopBarPage.qml",
            "ConfigService.setBarHeight(": "TopBarPage.qml",
            "ConfigService.setBarOpacity(": "TopBarPage.qml",
            "ConfigService.setBarFloating(": "TopBarPage.qml",
            "ConfigService.setBarEdgeOffset(": "TopBarPage.qml",
            "ConfigService.setBarEdge(": "TopBarPage.qml",
            "ConfigService.setBarReserveSpace(": "TopBarPage.qml",
            "ConfigService.resetBarAppearance(": "TopBarPage.qml",
            "ConfigService.setLauncherPlacement(": "LauncherPage.qml",
            "ConfigService.setLauncherScale(": "LauncherPage.qml",
            "ConfigService.setLauncherOpacity(": "LauncherPage.qml",
            "ConfigService.resetLauncherAppearance(": "LauncherPage.qml",
            "ConfigService.setLauncherSuperShortcut(": "LauncherPage.qml",
            "ConfigService.setDockEnabled(": "DockPage.qml",
            "ConfigService.setDockIconSize(": "DockPage.qml",
            "ConfigService.setDockOpacity(": "DockPage.qml",
            "ConfigService.setDockFloating(": "DockPage.qml",
            "ConfigService.setDockEdgeOffset(": "DockPage.qml",
            "ConfigService.setDockEdge(": "DockPage.qml",
            "ConfigService.setDockReserveSpace(": "DockPage.qml",
            "ConfigService.resetDockAppearance(": "DockPage.qml",
            "ConfigService.setDockAutoHide(": "DockPage.qml",
            "ConfigService.setDockIntellihide(": "DockPage.qml",
            "ConfigService.setDockMagnification(": "DockPage.qml",
            "ConfigService.setDockMagnifyMaxScale(": "DockPage.qml",
            "ConfigService.setDockMagnifyRadius(": "DockPage.qml",
            "ConfigService.setDockMetaShortcuts(": "DockPage.qml",
            "ConfigService.setDockWindowFilter(": "DockPage.qml",
            "ConfigService.setDockLivePreviews(": "DockPage.qml",
            "ConfigService.setDockLivePreviewMaxStreams(": "DockPage.qml",
            "ConfigService.resetDockLivePreviewDefaults(": "DockPage.qml",
            'ConfigService.addDockStack("folder"': "DockPage.qml",
            'ConfigService.addDockStack("apps"': "DockPage.qml",
            "ConfigService.removeDockStack(": "DockPage.qml",
            "ConfigService.addAppToDockStack(": "DockPage.qml",
            "ConfigService.removeAppFromDockStack(": "DockPage.qml",
            "ConfigService.setDockStackPath(": "DockPage.qml",
            "ConfigService.setControlCenterScale(": "ControlCenterPage.qml",
            "ConfigService.setControlCenterOpacity(": "ControlCenterPage.qml",
            "ConfigService.resetControlCenterAppearance(": "ControlCenterPage.qml",
            "ConfigService.setBarMonitors(": "DisplaysPage.qml",
            "ConfigService.toggleBarMonitor(": "DisplaysPage.qml",
            "ConfigService.setDockMonitors(": "DisplaysPage.qml",
            "ConfigService.toggleDockMonitor(": "DisplaysPage.qml",
            "ConfigService.setDockMonitorProfileKey(": "DisplaysPage.qml",
            "ConfigService.clearDockMonitorProfileKey(": "DisplaysPage.qml",
            "ConfigService.clearDockMonitorProfile(": "DisplaysPage.qml",
            "ConfigService.setTrayItemPolicy(": "SystemTrayPage.qml",
            "ConfigService.setClipboardHistoryEnabled(": "SystemPage.qml",
            "ConfigService.setMediaAllowRemotePlayers(": "SystemPage.qml",
            "ConfigService.setNotificationsEnabled(": "SystemPage.qml",
            "ConfigService.setOsdEnabled(": "SystemPage.qml",
        }

        for token, expected_file in canonical_owners.items():
            owners = [fname for fname, src in pages.items() if token in src]
            self.assertEqual(
                owners,
                [expected_file],
                f"{token} must appear ONLY in {expected_file}, found in {owners}",
            )

        # Appearance reflects true applied theme & error state honestly
        app_page = pages["AppearancePage.qml"]
        self.assertIn("ThemeService.availableThemes", app_page)
        self.assertIn("ThemeService.appliedThemeId", app_page)
        self.assertIn("ThemeService.lastThemeError", app_page)
        self.assertIn("ThemeService.themeLoadInFlight", app_page)

        # No Settings QML file may reintroduce dead .iconName tray lookups
        for qml_path in sorted(glob.glob(os.path.join(REPO, "modules/settings/*.qml"))):
            src = read(os.path.relpath(qml_path, REPO))
            self.assertNotIn("it.iconName", src, qml_path)

    def test_03_slider_row_preserves_bindings_and_out_of_range_values(self):
        slider_row = read("modules/settings/SettingsSliderRow.qml")
        en_catalog = read("services/i18n/translations/en.js")
        self.assertIn("preserveValueBinding: true", slider_row)
        self.assertIn("SettingsNav.isOutOfSliderRange(", slider_row)
        self.assertIn('I18n.tr("settings.slider.outOfRange")', slider_row)
        self.assertIn("Saved value is outside the slider range", en_catalog)

    def test_04_monitor_selection_helpers_behavioral(self):
        out = run_node_nav(
            """
            const two = ["eDP-1", "HDMI-A-1"];
            const three = ["eDP-1", "HDMI-A-1", "DP-1"];

            // Starting from "all" on 2 displays: both included
            const sAll = M.summarizeMonitorSelection("all", two);
            // Exclude HDMI-A-1 -> ["eDP-1"]
            const r1 = M.toggleMonitorSelection("all", "HDMI-A-1", two, false);
            const sOne = M.summarizeMonitorSelection(r1.nextFilter, two);
            // Dock (allowZero=false): attempting to exclude last active eDP-1 must be blocked
            const dockBlocked = M.toggleMonitorSelection(r1.nextFilter, "eDP-1", two, false);
            // Top Bar (allowZero=true): excluding last active eDP-1 produces explicit "none"
            const barZero = M.toggleMonitorSelection(r1.nextFilter, "eDP-1", two, true);
            const sNone = M.summarizeMonitorSelection(barZero.nextFilter, two);
            // Reselecting HDMI-A-1 from "none" yields ["HDMI-A-1"] (never ["none", "HDMI-A-1"])
            const barReselectOne = M.toggleMonitorSelection("none", "HDMI-A-1", two, true);
            // Reselecting eDP-1 then normalizes back to "all"
            const barReselectAll = M.toggleMonitorSelection(barReselectOne.nextFilter, "eDP-1", two, true);

            // 3 displays partial selection (Dock guard vs Bar allowZero)
            const t1 = M.toggleMonitorSelection("all", "DP-1", three, false);
            const t2 = M.toggleMonitorSelection(t1.nextFilter, "HDMI-A-1", three, false);
            const tDockBlocked = M.toggleMonitorSelection(t2.nextFilter, "eDP-1", three, false);
            const tBarZero = M.toggleMonitorSelection(t2.nextFilter, "eDP-1", three, true);
            const t3 = M.toggleMonitorSelection(t2.nextFilter, "HDMI-A-1", three, false);
            const t4 = M.toggleMonitorSelection(t3.nextFilter, "DP-1", three, false);

            // Single-monitor setup: Dock blocks, Bar allows toggling to "none" and back to "all"
            const singleDockBlocked = M.toggleMonitorSelection("all", "eDP-1", ["eDP-1"], false);
            const singleBarZero = M.toggleMonitorSelection("all", "eDP-1", ["eDP-1"], true);
            const singleBarRestore = M.toggleMonitorSelection("none", "eDP-1", ["eDP-1"], true);

            // Legacy/empty compatibility: [] and "primary" remain "all", distinct from "none"
            const sEmpty = M.summarizeMonitorSelection([], two);
            const sPrimary = M.summarizeMonitorSelection("primary", two);

            // Saved disconnected output allows enabling a connected output cleanly
            const sDisconn = M.summarizeMonitorSelection(["DP-9"], two);
            const rDisconnAdd = M.toggleMonitorSelection(["DP-9"], "eDP-1", two, false);

            console.log(JSON.stringify({
                sAll, r1, sOne, dockBlocked, barZero, sNone, barReselectOne, barReselectAll,
                t1, t2, tDockBlocked, tBarZero, t3, t4,
                singleDockBlocked, singleBarZero, singleBarRestore,
                sEmpty, sPrimary, sDisconn, rDisconnAdd
            }));
            """
        )
        self.assertTrue(out["sAll"]["allSelected"])
        self.assertFalse(out["sAll"]["noneSelected"])
        self.assertEqual(out["sAll"]["includedCount"], 2)
        self.assertEqual(out["sAll"]["includedNames"], ["eDP-1", "HDMI-A-1"])

        self.assertTrue(out["r1"]["changed"])
        self.assertFalse(out["r1"]["blockedLast"])
        self.assertEqual(out["r1"]["nextFilter"], ["eDP-1"])

        self.assertFalse(out["sOne"]["allSelected"])
        self.assertFalse(out["sOne"]["noneSelected"])
        self.assertEqual(out["sOne"]["includedCount"], 1)
        self.assertEqual(out["sOne"]["includedNames"], ["eDP-1"])

        # Dock last-monitor guard preserved
        self.assertFalse(out["dockBlocked"]["changed"])
        self.assertTrue(out["dockBlocked"]["blockedLast"])
        self.assertEqual(out["dockBlocked"]["nextFilter"], ["eDP-1"])

        # Top Bar zero-monitor support via explicit "none"
        self.assertTrue(out["barZero"]["changed"])
        self.assertFalse(out["barZero"]["blockedLast"])
        self.assertEqual(out["barZero"]["nextFilter"], "none")
        self.assertTrue(out["sNone"]["isNoneToken"])
        self.assertTrue(out["sNone"]["noneSelected"])
        self.assertFalse(out["sNone"]["allSelected"])
        self.assertEqual(out["sNone"]["includedCount"], 0)
        self.assertEqual(out["sNone"]["includedNames"], [])

        # Reselecting monitors from "none"
        self.assertTrue(out["barReselectOne"]["changed"])
        self.assertEqual(out["barReselectOne"]["nextFilter"], ["HDMI-A-1"])
        self.assertTrue(out["barReselectAll"]["changed"])
        self.assertEqual(out["barReselectAll"]["nextFilter"], "all")

        self.assertEqual(out["t1"]["nextFilter"], ["eDP-1", "HDMI-A-1"])
        self.assertEqual(out["t2"]["nextFilter"], ["eDP-1"])
        self.assertTrue(out["tDockBlocked"]["blockedLast"])
        self.assertFalse(out["tDockBlocked"]["changed"])
        self.assertTrue(out["tBarZero"]["changed"])
        self.assertEqual(out["tBarZero"]["nextFilter"], "none")
        self.assertEqual(out["t3"]["nextFilter"], ["eDP-1", "HDMI-A-1"])
        self.assertEqual(out["t4"]["nextFilter"], "all")

        self.assertTrue(out["singleDockBlocked"]["blockedLast"])
        self.assertFalse(out["singleDockBlocked"]["changed"])
        self.assertTrue(out["singleBarZero"]["changed"])
        self.assertEqual(out["singleBarZero"]["nextFilter"], "none")
        self.assertTrue(out["singleBarRestore"]["changed"])
        self.assertEqual(out["singleBarRestore"]["nextFilter"], "all")

        # Legacy [] still means all (unambiguous vs "none")
        self.assertTrue(out["sEmpty"]["allSelected"])
        self.assertFalse(out["sEmpty"]["noneSelected"])
        self.assertEqual(out["sEmpty"]["includedCount"], 2)
        self.assertTrue(out["sPrimary"]["allSelected"])

        self.assertEqual(out["sDisconn"]["includedCount"], 0)
        self.assertTrue(out["rDisconnAdd"]["changed"])
        self.assertIn("eDP-1", out["rDisconnAdd"]["nextFilter"])

    def test_05_config_service_monitor_toggles_independent_and_safe(self):
        """Extract and execute ConfigService.qml monitor selection methods in Node vm."""
        cfg_src = read("services/config/ConfigService.qml")

        def extract_fn(name):
            m = re.search(rf"function\s+{name}\s*\([^)]*\)\s*\{{", cfg_src)
            self.assertIsNotNone(m, f"Missing function {name} in ConfigService.qml")
            depth = 0
            start = m.start()
            i = m.end() - 1
            while i < len(cfg_src):
                ch = cfg_src[i]
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        return cfg_src[start : i + 1]
                i += 1
            self.fail(f"Unterminated function {name} in ConfigService.qml")

        fns_js = "\n\n".join(
            extract_fn(fn)
            for fn in (
                "_jsArray",
                "isScreenAllowed",
                "setBarMonitors",
                "_computeToggledMonitors",
                "toggleBarMonitor",
                "setDockMonitors",
                "toggleDockMonitor",
            )
        )

        screen_guard_path = os.path.join(REPO, "services", "core", "ScreenGuard.js")
        script = (
            "const fs = require('fs'), vm = require('vm');\n"
            "const ScreenGuard = { Object, Math, Number, String, Boolean, Array, RegExp, isFinite };\n"
            "vm.createContext(ScreenGuard);\n"
            f"vm.runInContext(fs.readFileSync({json.dumps(screen_guard_path)}, 'utf8').replace(/^\\.pragma.*$/m, ''), ScreenGuard);\n"
            "let barSaves = 0, dockSaves = 0;\n"
            "const Quickshell = { screens: [{ name: 'eDP-1' }, { name: 'HDMI-A-1' }] };\n"
            "const root = {\n"
            "  barEnabled: true,\n"
            "  barMonitors: 'all',\n"
            "  dockMonitors: 'all',\n"
            "  _markBarModified() {},\n"
            "  _markDockModified() {},\n"
            "};\n"
            "function saveBarConfig() { barSaves += 1; }\n"
            "function saveDockConfig() { dockSaves += 1; }\n"
            f"{fns_js}\n"
            "root._jsArray = _jsArray;\n"
            "root.isScreenAllowed = isScreenAllowed;\n"
            "root.setBarMonitors = setBarMonitors;\n"
            "root._computeToggledMonitors = _computeToggledMonitors;\n"
            "root.toggleBarMonitor = toggleBarMonitor;\n"
            "root.setDockMonitors = setDockMonitors;\n"
            "root.toggleDockMonitor = toggleDockMonitor;\n"
            "// 1. Bar excludes HDMI-A-1 -> ['eDP-1']; Dock stays 'all'\n"
            "const barExcludeHdmi = root.toggleBarMonitor('HDMI-A-1');\n"
            "const afterBarExclude = { bar: root.barMonitors, dock: root.dockMonitors, barSaves, dockSaves };\n"
            "// 2. Bar excludes last remaining monitor eDP-1 -> explicit 'none' (barEnabled stays true!)\n"
            "const barExcludeLast = root.toggleBarMonitor('eDP-1');\n"
            "const afterBarNone = { bar: root.barMonitors, barEnabled: root.barEnabled, dock: root.dockMonitors, barSaves, dockSaves };\n"
            "// 3. Restart round-trip of 'none' via barStore.onLoadedValue expression must keep 'none' and hide both screens\n"
            "const serializedBar = JSON.parse(JSON.stringify({ monitors: root.barMonitors }));\n"
            "const reloadedBarMonitors = (serializedBar.monitors === 'primary' || serializedBar.monitors === 'default') ? 'all' : root._jsArray(serializedBar.monitors);\n"
            "const barNoneAllowsEdp = root.isScreenAllowed(Quickshell.screens[0], reloadedBarMonitors);\n"
            "const barNoneAllowsHdmi = root.isScreenAllowed(Quickshell.screens[1], reloadedBarMonitors);\n"
            "// 4. Legacy empty array [] still allows both screens and setBarMonitors([]) stays 'all'\n"
            "const legacyEmptyAllowsBoth = root.isScreenAllowed(Quickshell.screens[0], []) && root.isScreenAllowed(Quickshell.screens[1], []);\n"
            "// 5. Reselecting HDMI-A-1 from 'none' enables ONLY HDMI-A-1\n"
            "const barReselectHdmi = root.toggleBarMonitor('HDMI-A-1');\n"
            "const afterBarReselectHdmi = {\n"
            "  bar: root.barMonitors,\n"
            "  edp: root.isScreenAllowed(Quickshell.screens[0], root.barMonitors),\n"
            "  hdmi: root.isScreenAllowed(Quickshell.screens[1], root.barMonitors),\n"
            "};\n"
            "// 6. Dock independently excludes eDP-1 -> ['HDMI-A-1'] and STILL blocks excluding sole HDMI-A-1\n"
            "const dockExcludeEdp = root.toggleDockMonitor('eDP-1');\n"
            "const afterDockExclude = { bar: root.barMonitors, dock: root.dockMonitors, dockSaves };\n"
            "const dockBlockLast = root.toggleDockMonitor('HDMI-A-1');\n"
            "const afterDockBlock = { bar: root.barMonitors, dock: root.dockMonitors, dockSaves };\n"
            "// 7. setDockMonitors('none') and setDockMonitors([]) both fall back safely to 'all'\n"
            "root.setDockMonitors('none');\n"
            "const dockNoneFallback = root.dockMonitors;\n"
            "root.setDockMonitors([]);\n"
            "const dockEmptyFallback = root.dockMonitors;\n"
            "// 8. Bar 'All Displays' from 'none' restores both displays\n"
            "root.setBarMonitors('none');\n"
            "root.setBarMonitors('all');\n"
            "const barAllRestored = root.barMonitors === 'all' && root.isScreenAllowed(Quickshell.screens[0], root.barMonitors) && root.isScreenAllowed(Quickshell.screens[1], root.barMonitors);\n"
            "// 9. Bar setBarMonitors([]) preserves legacy 'all' fallback\n"
            "root.setBarMonitors([]);\n"
            "const barEmptyLegacyFallback = root.barMonitors;\n"
            "console.log(JSON.stringify({\n"
            "  barExcludeHdmi, afterBarExclude, barExcludeLast, afterBarNone,\n"
            "  reloadedBarMonitors, barNoneAllowsEdp, barNoneAllowsHdmi, legacyEmptyAllowsBoth,\n"
            "  barReselectHdmi, afterBarReselectHdmi,\n"
            "  dockExcludeEdp, afterDockExclude, dockBlockLast, afterDockBlock,\n"
            "  dockNoneFallback, dockEmptyFallback, barAllRestored, barEmptyLegacyFallback\n"
            "}));\n"
        )
        proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        res = json.loads(proc.stdout)

        self.assertTrue(res["barExcludeHdmi"])
        self.assertEqual(res["afterBarExclude"]["bar"], ["eDP-1"])
        self.assertEqual(res["afterBarExclude"]["dock"], "all")
        self.assertEqual(res["afterBarExclude"]["barSaves"], 1)
        self.assertEqual(res["afterBarExclude"]["dockSaves"], 0)

        self.assertTrue(res["barExcludeLast"])
        self.assertEqual(res["afterBarNone"]["bar"], "none")
        self.assertTrue(res["afterBarNone"]["barEnabled"])
        self.assertEqual(res["afterBarNone"]["dock"], "all")
        self.assertEqual(res["afterBarNone"]["barSaves"], 2)

        self.assertEqual(res["reloadedBarMonitors"], "none")
        self.assertFalse(res["barNoneAllowsEdp"])
        self.assertFalse(res["barNoneAllowsHdmi"])
        self.assertTrue(res["legacyEmptyAllowsBoth"])

        self.assertTrue(res["barReselectHdmi"])
        self.assertEqual(res["afterBarReselectHdmi"]["bar"], ["HDMI-A-1"])
        self.assertFalse(res["afterBarReselectHdmi"]["edp"])
        self.assertTrue(res["afterBarReselectHdmi"]["hdmi"])

        self.assertTrue(res["dockExcludeEdp"])
        self.assertEqual(res["afterDockExclude"]["bar"], ["HDMI-A-1"])
        self.assertEqual(res["afterDockExclude"]["dock"], ["HDMI-A-1"])
        self.assertEqual(res["afterDockExclude"]["dockSaves"], 1)

        self.assertFalse(res["dockBlockLast"])
        self.assertEqual(res["afterDockBlock"]["dock"], ["HDMI-A-1"])
        self.assertEqual(res["afterDockBlock"]["dockSaves"], 1)

        self.assertEqual(res["dockNoneFallback"], "all")
        self.assertEqual(res["dockEmptyFallback"], "all")
        self.assertTrue(res["barAllRestored"])
        self.assertEqual(res["barEmptyLegacyFallback"], "all")

    def test_06_displays_page_full_row_hitbox_and_clear_multiselection(self):
        displays = read("modules/settings/DisplaysPage.qml")
        topbar_page = read("modules/settings/TopBarPage.qml")
        # Circular Flow chip hitbox bug must stay eliminated
        self.assertNotIn("width: parent.width - 16", displays)
        self.assertNotIn("selectedIndividually", displays)
        # Explicit full-width clickable rows for Bar and Dock
        self.assertIn("id: barMonitorRow", displays)
        self.assertIn("id: dockMonitorRow", displays)
        self.assertIn("barSelectionSummary", displays)
        self.assertIn("dockSelectionSummary", displays)
        self.assertIn("isIncluded: ConfigService.isScreenAllowed(modelData, ConfigService.barMonitors)", displays)
        self.assertIn("isIncluded: ConfigService.isScreenAllowed(modelData, ConfigService.dockMonitors)", displays)
        # Top Bar has NO Last Active guard; Dock preserves its Last Active guard
        self.assertNotIn("root.barSelectionSummary.includedCount <= 1", displays)
        self.assertIn("root.barSelectionSummary.noneSelected", displays)
        self.assertIn("isLastActive: isIncluded && root.dockSelectionSummary.includedCount <= 1", displays)
        self.assertIn("id: barRowMouse", displays)
        self.assertIn("id: dockRowMouse", displays)
        # TopBarPage truthfully reflects explicit "none" output selection
        self.assertIn('ConfigService.barMonitors === "none"', topbar_page)

    def test_07_topbar_navigation_icon_valid_and_installed(self):
        # Missing Breeze icon "view-top-bottom" must not appear anywhere in Settings
        for path in sorted(glob.glob(os.path.join(REPO, "modules/settings/*"))):
            if os.path.isfile(path) and (path.endswith(".qml") or path.endswith(".js")):
                src = read(os.path.relpath(path, REPO))
                self.assertNotIn("view-top-bottom", src, f"Missing icon name still referenced in {path}")

        app_page = read("modules/settings/AppearancePage.qml")
        self.assertIn('icon: "view-split-top-bottom"', app_page)

        pages = run_node_nav("console.log(JSON.stringify(M.getAllPages()));")
        bar_page = next(p for p in pages if p["id"] == "bar")
        self.assertEqual(bar_page["icon"], "view-split-top-bottom")

        # Verify every sidebar navigation icon resolves in Breeze / Breeze-Dark when installed
        for theme_dir in ("/usr/share/icons/breeze", "/usr/share/icons/breeze-dark"):
            if not os.path.isdir(theme_dir):
                continue
            for page in pages:
                icon_name = page["icon"]
                matches = glob.glob(os.path.join(theme_dir, "**", f"{icon_name}.*"), recursive=True)
                self.assertGreater(
                    len(matches),
                    0,
                    f"Sidebar icon '{icon_name}' for page '{page['id']}' not found in {theme_dir}",
                )

    def test_08_qmllint_all_settings_qml_files(self):
        qml_files = sorted(
            os.path.relpath(p, REPO)
            for p in glob.glob(os.path.join(REPO, "modules/settings/*.qml"))
        )
        self.assertGreaterEqual(len(qml_files), 14)

        if os.path.isfile("/usr/lib/qt6/bin/qmllint"):
            proc6 = subprocess.run(
                ["/usr/lib/qt6/bin/qmllint", "-I", "/usr/lib/qt6/qml", "-I", "."] + qml_files,
                cwd=REPO,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(proc6.returncode, 0, proc6.stderr + proc6.stdout)

        if os.path.isfile("/usr/bin/qmllint"):
            proc5 = subprocess.run(
                ["/usr/bin/qmllint"] + qml_files,
                cwd=REPO,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(proc5.returncode, 0, proc5.stderr + proc5.stdout)
            warnings = [
                ln for ln in (proc5.stdout + proc5.stderr).splitlines()
                if "arning" in ln or "rror" in ln
            ]
            self.assertEqual(warnings, [], "Qt5 qmllint reported warnings:\n" + "\n".join(warnings))


if __name__ == "__main__":
    unittest.main()
