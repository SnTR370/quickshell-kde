#!/usr/bin/env python3
"""Regression contracts for the shared Tooltip component.

Root cause under test: Quickshell PopupWindow defaults to a fixed 100x100
window. Tooltip never set PopupWindow.implicitWidth/implicitHeight, so the
Wayland positioner sized/constrained a 100x100 surface while the bubble text
was wider, and edge adjustment could not keep the real content on-screen.

These checks are static plus qmllint only; no KWin/Wayland/screenshot runtime
is launched.
"""

import json
import os
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLTIP = os.path.join(REPO, "components/Tooltip.qml")
GEOMETRY = os.path.join(REPO, "components/TooltipGeometry.js")


def read(rel):
    with open(os.path.join(REPO, rel)) as f:
        return f.read()


def node_max_width(widths):
    driver = (
        "const fs=require('fs'),vm=require('vm');"
        "const ctx={};vm.createContext(ctx);"
        "vm.runInContext(fs.readFileSync(process.argv[1],'utf8')"
        ".replace(/^\\.pragma.*$/m,''),ctx);"
        "const widths=JSON.parse(process.argv[2]);"
        "console.log(JSON.stringify(widths.map(w=>ctx.maxPopupWidth(w,8,360))));"
    )
    proc = subprocess.run(["node", "-e", driver, GEOMETRY,
                           json.dumps(widths)],
                          capture_output=True, text=True, timeout=30)
    if proc.returncode != 0:
        raise AssertionError(proc.stderr)
    return json.loads(proc.stdout)


class TestTooltipPopupGeometry(unittest.TestCase):
    def setUp(self):
        self.src = read("components/Tooltip.qml")

    def test_popup_window_is_sized_to_actual_bubble(self):
        self.assertIn("id: popupBubble", self.src)
        self.assertIn("implicitWidth: popupBubble.width", self.src,
                      "PopupWindow must not fall back to Quickshell's 100x100 default")
        self.assertIn("implicitHeight: popupBubble.height", self.src)
        self.assertIn("width: Math.min(popupLabel.implicitWidth + 16, root._maxPopupWidth)", self.src)
        self.assertIn("height: popupLabel.implicitHeight + 8", self.src)

    def test_bubble_text_tracks_constrained_width(self):
        self.assertIn("width: Math.max(0, Math.min(implicitWidth, popupBubble.width - 16))", self.src)
        self.assertIn("elide: Text.ElideRight", self.src)

    def test_max_width_uses_parent_screen_logical_pixels(self):
        self.assertIn('import "TooltipGeometry.js" as TooltipGeometry', self.src)
        self.assertIn("root.parentWindow.screen.width", self.src)
        self.assertIn("TooltipGeometry.maxPopupWidth(", self.src)

    def test_max_width_boundary_math(self):
        # 0 means "unknown screen": keep the normal 360 cap.
        # Wider outputs cap at 360; narrower outputs stay inside the screen.
        self.assertEqual(
            node_max_width([0, 1920, 1280, 360, 320, 320.5, 200, 100, 8]),
            [360, 360, 360, 352, 312, 312, 192, 92, 1],
        )

    def test_edge_adjustment_contract_preserved(self):
        self.assertIn("anchor.adjustment: PopupAdjustment.Slide | PopupAdjustment.Flip", self.src)
        self.assertIn("grabFocus: false", self.src)
        self.assertIn("color: \"transparent\"", self.src)

    def test_all_four_panel_edges_map_outward(self):
        expected = {
            '"top"': "Edges.Bottom",
            '"bottom"': "Edges.Top",
            '"left"': "Edges.Right",
            '"right"': "Edges.Left",
        }
        for edge, target in expected.items():
            self.assertIn(f"case {edge}: return {target};", self.src)
        for edge in ("top", "bottom", "left", "right"):
            self.assertIn(f'root.edge === "{edge}" ? root.offset : 0', self.src)

    def test_public_api_is_preserved(self):
        for prop in (
            'property string text: ""',
            'property bool show: false',
            'property var parentWindow: null',
            'property Item anchorItem: null',
            'property string edge: "bottom"',
            'property int offset: 4',
        ):
            self.assertIn(prop, self.src)

    def test_qmllint(self):
        proc = subprocess.run(["qmllint", TOOLTIP],
                              cwd=REPO, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)


class TestTooltipConsumers(unittest.TestCase):
    def test_icon_button_forwards_owner_and_edge(self):
        src = read("components/IconButton.qml")
        self.assertIn("Tooltip {", src)
        self.assertIn("parentWindow: root.parentWindow", src)
        self.assertIn("anchorItem: root", src)
        self.assertIn("edge: root.edge", src)

    def test_bar_launcher_forwards_surface_edge(self):
        launcher = read("modules/bar/LauncherButton.qml")
        self.assertIn("parentWindow: root.barWindowRef", launcher)
        self.assertIn("edge: root.surfaceEdge", launcher)

    def test_dock_and_controlcenter_forward_owner(self):
        dock = read("modules/dock/DockItem.qml")
        self.assertIn("parentWindow: root.parentWindowRef", dock)
        self.assertIn("edge: root.dockEdge", dock)
        tile = read("modules/controlcenter/QuickTile.qml")
        self.assertIn("parentWindow: root.parentWindow", tile)
        self.assertIn("edge: root.surfaceEdge", tile)
        for name in ("BatteryModule.qml", "NetworkModule.qml", "BrightnessModule.qml"):
            bar_mod = read("modules/bar/" + name)
            self.assertIn("parentWindow: root.barWindowRef", bar_mod, name)
            self.assertIn("edge: root.surfaceEdge", bar_mod, name)


if __name__ == "__main__":
    unittest.main()
