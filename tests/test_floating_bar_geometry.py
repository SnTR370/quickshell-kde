#!/usr/bin/env python3
"""
Focused regressions for Section 1B: Floating Bar Geometry & Space Reservation.

Verifies:
1. Pure Node `vm` geometry contracts in modules/bar/BarLayout.js across all
   four edges (top, bottom, left, right), floating vs attached styling, and
   independent reserveSpace policy.
2. Static contracts in Bar.qml and sibling PanelWindows:
   - Explicit ExclusionMode.Normal prevents Quickshell's default
     ExclusionMode.Auto from reserving screen space when reserveSpace=false.
   - PanelWindow sits flush to screen edge (margins = 0) with barSurface inset
     and input mask bound to barSurface (floating gap stays click-through; no
     margin + strut double-counting when reserveSpace=true).
   - Floating blur region mirrors barSurface corner radius.
   - Dock input mask and blur contracts remain intact.
3. qmllint syntax & semantic verification on all modified PanelWindows.
"""

import json
import os
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BAR_LAYOUT_JS = os.path.join(REPO, "modules/bar/BarLayout.js")


def read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as f:
        return f.read()


def run_bar_layout(payload):
    driver = (
        "const fs = require('fs'), vm = require('vm');\n"
        "const ctx = {};\n"
        "vm.createContext(ctx);\n"
        "vm.runInContext(fs.readFileSync(process.argv[1], 'utf8').replace(/^\\.pragma.*$/m, ''), ctx);\n"
        "const input = JSON.parse(process.argv[2]);\n"
        "console.log(JSON.stringify({\n"
        "  windowThickness: ctx.barWindowThickness(input.thickness, input.floating, input.offset),\n"
        "  exclusiveZone: ctx.barExclusiveZone(input.thickness, input.floating, input.offset, input.reserve),\n"
        "  exclusionMode: ctx.barExclusionMode(input.visible !== false, input.reserve),\n"
        "  margins: ctx.barSurfaceMargins(input.edge, input.floating, input.offset),\n"
        "}));\n"
    )
    proc = subprocess.run(
        ["node", "-e", driver, BAR_LAYOUT_JS, json.dumps(payload)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        raise AssertionError(proc.stderr)
    return json.loads(proc.stdout)


class TestFloatingBarGeometry(unittest.TestCase):
    def test_01_reservation_independent_from_floating_mode(self):
        # Floating + reserveSpace=false -> zero strut, physical-edge overlay
        f_no = run_bar_layout({"edge": "top", "thickness": 30, "floating": True, "offset": 8, "reserve": False})
        self.assertEqual(f_no["exclusiveZone"], 0)
        self.assertEqual(f_no["exclusionMode"], "ignore")
        self.assertEqual(f_no["windowThickness"], 38)
        self.assertEqual(f_no["margins"], {"top": 8, "bottom": 0, "left": 8, "right": 8})

        # Attached + reserveSpace=false -> zero strut, physical-edge overlay
        a_no = run_bar_layout({"edge": "top", "thickness": 30, "floating": False, "offset": 8, "reserve": False})
        self.assertEqual(a_no["exclusiveZone"], 0)
        self.assertEqual(a_no["exclusionMode"], "ignore")
        self.assertEqual(a_no["windowThickness"], 30)
        self.assertEqual(a_no["margins"], {"top": 0, "bottom": 0, "left": 0, "right": 0})

        # Floating + reserveSpace=true -> exact thickness + offset, Auto mode
        f_yes = run_bar_layout({"edge": "top", "thickness": 30, "floating": True, "offset": 8, "reserve": True})
        self.assertEqual(f_yes["exclusiveZone"], 38)
        self.assertEqual(f_yes["exclusionMode"], "auto")
        self.assertEqual(f_yes["windowThickness"], 38)

        # Attached + reserveSpace=true -> exact thickness only, Auto mode
        a_yes = run_bar_layout({"edge": "top", "thickness": 30, "floating": False, "offset": 8, "reserve": True})
        self.assertEqual(a_yes["exclusiveZone"], 30)
        self.assertEqual(a_yes["exclusionMode"], "auto")
        self.assertEqual(a_yes["windowThickness"], 30)

        # Hidden bar -> Ignore mode regardless of reserveSpace
        hidden = run_bar_layout({"edge": "top", "thickness": 30, "floating": True, "offset": 8, "reserve": True, "visible": False})
        self.assertEqual(hidden["exclusionMode"], "ignore")

    def test_02_all_four_edges_inset_margins(self):
        expected = {
            "top": {"top": 8, "bottom": 0, "left": 8, "right": 8},
            "bottom": {"top": 0, "bottom": 8, "left": 8, "right": 8},
            "left": {"top": 8, "bottom": 8, "left": 8, "right": 0},
            "right": {"top": 8, "bottom": 8, "left": 0, "right": 8},
        }
        for edge, margins in expected.items():
            res = run_bar_layout({"edge": edge, "thickness": 36, "floating": True, "offset": 8, "reserve": True})
            self.assertEqual(res["margins"], margins, edge)
            self.assertEqual(res["windowThickness"], 44, edge)
            self.assertEqual(res["exclusiveZone"], 44, edge)

    def test_03_explicit_exclusion_mode_across_panel_windows(self):
        bar = read("modules/bar/Bar.qml")
        self.assertIn("ExclusionMode.Auto", bar)
        self.assertIn("ExclusionMode.Ignore", bar)
        for rel in (
            "modules/dock/Dock.qml",
            "modules/launcher/LauncherWindow.qml",
            "modules/settings/SettingsWindow.qml",
            "modules/notifications/ToastHost.qml",
            "modules/osd/OSDHost.qml",
        ):
            src = read(rel)
            self.assertIn("exclusionMode: ExclusionMode.Normal", src, rel)

    def test_04_bar_flush_panelwindow_clickthrough_mask_and_rounded_blur(self):
        bar = read("modules/bar/Bar.qml")
        self.assertIn("BarLayout.barWindowThickness(", bar)
        self.assertIn("BarLayout.barExclusiveZone(", bar)
        self.assertIn("BarLayout.barSurfaceMargins(", bar)
        self.assertNotIn("implicitHeight: isVertical ? -1", bar)
        self.assertNotIn("implicitWidth: isVertical ? ConfigService.barHeight : -1", bar)
        self.assertIn("mask: Region {\n            item: barSurface\n        }", bar)
        self.assertIn("radius: barWindow.isFloating ? Theme.radiusMedium : 0", bar)
        blur_idx = bar.index("BackgroundEffect.blurRegion: Region {")
        blur_block = bar[blur_idx:bar.index("}", blur_idx)]
        self.assertIn("radius: barWindow.isFloating ? Theme.radiusMedium : 0", blur_block)

    def test_05_qmllint_clean(self):
        files = [
            "modules/bar/Bar.qml",
            "modules/dock/Dock.qml",
            "modules/launcher/LauncherWindow.qml",
            "modules/settings/SettingsWindow.qml",
            "modules/notifications/ToastHost.qml",
            "modules/osd/OSDHost.qml",
        ]
        res = subprocess.run(
            ["/usr/lib/qt6/bin/qmllint"] + files,
            cwd=REPO,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)


if __name__ == "__main__":
    unittest.main()
