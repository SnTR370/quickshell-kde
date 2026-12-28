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
            "ConfigService.setBlurEnabled(": "AppearancePage.qml",
            "ConfigService.setReducedMotion(": "AppearancePage.qml",
            "ConfigService.applyLayoutPreset(": "DesktopLayoutPage.qml",
            "ConfigService.setBarEnabled(": "TopBarPage.qml",
            "ConfigService.setBarHeight(": "TopBarPage.qml",
            "ConfigService.setBarOpacity(": "TopBarPage.qml",
            "ConfigService.setBarFloating(": "TopBarPage.qml",
            "ConfigService.setBarEdgeOffset(": "TopBarPage.qml",
            "ConfigService.setBarEdge(": "TopBarPage.qml",
            "ConfigService.setBarReserveSpace(": "TopBarPage.qml",
            "ConfigService.resetBarAppearance(": "TopBarPage.qml",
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
        self.assertIn("preserveValueBinding: true", slider_row)
        self.assertIn("SettingsNav.isOutOfSliderRange(", slider_row)
        self.assertIn("Saved value is outside the slider range", slider_row)

    def test_04_qmllint_all_settings_qml_files(self):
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
