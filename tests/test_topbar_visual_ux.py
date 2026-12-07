#!/usr/bin/env python3
"""Focused visual/layout regression tests for the composable top bar.

Covers:
1. Static style contracts: one outer surface, no per-module pill borders,
   transparent tray container, shared BarStyle metrics and bounded media text.
2. Pure centre-slot geometry (BarLayout.js) for horizontal and vertical axes:
   symmetric centring, asymmetric edge content, collision shifts and
   constrained outputs.
3. Isolated offscreen Quickshell probe evaluating the real BarStyle singleton
   at the 24px and 56px thickness cases from the live UX audit. Opt-in only
   (QS_KDE_OFFSCREEN_TESTS=1): default discovery never launches a graphical
   process.

No compositor, session bus or user configuration is touched.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from qs_test_env import (  # noqa: E402
    isolated_probe_env,
    isolated_probe_workspace,
    require_offscreen_tests,
    run_isolated_probe,
    write_probe,
)

BAR = os.path.join(REPO, "modules/bar")
SURFACE_MODULES = [
    "ClockModule.qml",
    "MediaModule.qml",
    "TrayModule.qml",
    "WorkspacesModule.qml",
    "AudioModule.qml",
    "NetworkModule.qml",
    "BatteryModule.qml",
    "BrightnessModule.qml",
]
BUTTON_MODULES = [
    "LauncherButton.qml",
    "ControlCenterButton.qml",
    "PowerButton.qml",
]


def read(name):
    with open(os.path.join(BAR, name)) as f:
        return f.read()


def node_layout(payload):
    driver = (
        "const fs=require('fs'),vm=require('vm');"
        "const ctx={};vm.createContext(ctx);"
        "vm.runInContext(fs.readFileSync(process.argv[1],'utf8')"
        ".replace(/^\\.pragma.*$/m,''),ctx);"
        "const input=JSON.parse(process.argv[2]);"
        "const out={};"
        "if(input.op==='center'){out.x=ctx.centerAxis("
        "input.container,input.center,input.start,input.end,input.gap);"
        "out.fits=ctx.centerFits(input.container,input.center,"
        "input.start,input.end,input.gap);}"
        "console.log(JSON.stringify(out));"
    )
    proc = subprocess.run(
        ["node", "-e", driver, os.path.join(BAR, "BarLayout.js"),
         json.dumps(payload)],
        capture_output=True, text=True, timeout=30)
    if proc.returncode != 0:
        raise AssertionError(proc.stderr)
    return json.loads(proc.stdout)


class TestBarVisualContracts(unittest.TestCase):
    def test_single_outer_surface_and_no_module_pill_borders(self):
        bar = read("Bar.qml")
        # One coherent outer surface; the modules are transparent contents.
        self.assertEqual(bar.count("Surface {"), 1, "bar must render one outer surface")
        self.assertIn("borderVisible: barWindow.isFloating", bar)
        for name in SURFACE_MODULES:
            src = read(name)
            self.assertIn("borderVisible: false", src, name)
            self.assertNotIn("Theme.alpha(Theme.surfaceVariant", src, name)
        tray = read("TrayModule.qml")
        self.assertIn('color: "transparent"', tray)
        self.assertNotIn("Theme.surfaceVariant", tray)

    def test_center_slot_uses_shared_geometry_not_spacer_layout(self):
        bar = read("Bar.qml")
        self.assertIn('import "BarLayout.js" as BarLayout', bar)
        self.assertIn("x: BarLayout.centerAxis(parent.width, implicitWidth", bar)
        self.assertIn("y: BarLayout.centerAxis(parent.height, implicitHeight", bar)
        self.assertNotIn("Center Spacer", bar)
        self.assertNotIn("// Right Spacer", bar)
        self.assertNotIn("// Bottom Spacer", bar)

    def test_all_bar_modules_share_barmeasure_ladder(self):
        for name in SURFACE_MODULES + BUTTON_MODULES:
            src = read(name)
            self.assertIn("BarStyle.", src, name)
        for name in SURFACE_MODULES:
            src = read(name)
            self.assertIn("BarStyle.itemHeight", src, name)
            self.assertIn("BarStyle.verticalItemHeight", src, name)
            self.assertIn("BarStyle.horizontalPadding", src, name)
        for name in BUTTON_MODULES:
            src = read(name)
            self.assertIn("BarStyle.controlSize", src, name)
            self.assertIn("iconSize: BarStyle.iconSize", src, name)

    def test_tray_and_symbolic_icons_are_capped(self):
        tray = read("TrayModule.qml")
        self.assertIn("size: BarStyle.trayIconSize", tray)
        self.assertIn("implicitWidth: BarStyle.trayItemSize", tray)
        self.assertNotIn("ConfigService.barHeight - 12", tray)
        clock = read("ClockModule.qml")
        self.assertIn("size: BarStyle.iconSize", clock)

    def test_media_title_is_bounded_and_elided(self):
        media = read("MediaModule.qml")
        self.assertIn("Layout.maximumWidth: BarStyle.mediaMaxWidth", media)
        self.assertIn("Layout.preferredWidth: Math.min(implicitWidth, BarStyle.mediaMaxWidth)", media)
        self.assertIn("elide: Text.ElideRight", media)

    def test_vertical_orientation_is_icon_first(self):
        for name in ("AudioModule.qml", "NetworkModule.qml", "BatteryModule.qml",
                     "BrightnessModule.qml", "MediaModule.qml"):
            src = read(name)
            self.assertIn("isVertical", src, name)
            self.assertIn("visible: !root.isVertical", src, name)
        clock = read("ClockModule.qml")
        self.assertIn('root.currentTime.substring(0, 5)', clock)
        self.assertIn("visible: !root.isVertical", clock)

    def test_barstyle_caps_are_explicit(self):
        style = read("BarStyle.qml")
        self.assertIn("Theme.iconMedium", style)
        self.assertIn("root.barHeight * 0.45", style)
        self.assertIn("root.barHeight * 3.2", style)

    def test_qmllint(self):
        files = ["Bar.qml", "BarStyle.qml"] + SURFACE_MODULES + BUTTON_MODULES
        proc = subprocess.run(["qmllint"] + files, cwd=BAR,
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)


class TestCenterAxisGeometry(unittest.TestCase):
    def test_symmetric_content_is_exactly_centered(self):
        r = node_layout({"op": "center", "container": 800, "center": 120,
                         "start": 0, "end": 0, "gap": 6})
        self.assertEqual(r["x"], 340)
        self.assertTrue(r["fits"])

        # Different but non-intruding edge widths must not move the centre.
        r = node_layout({"op": "center", "container": 1280, "center": 100,
                         "start": 200, "end": 120, "gap": 6})
        self.assertEqual(r["x"], 590)
        self.assertTrue(r["fits"])

    def test_collision_shifts_centre_to_clear_edge_content(self):
        # Left content is wide enough to intrude on the preferred midpoint.
        r = node_layout({"op": "center", "container": 1280, "center": 100,
                         "start": 700, "end": 350, "gap": 6})
        self.assertFalse(r["fits"])
        self.assertEqual(r["x"], 706)
        self.assertGreaterEqual(r["x"], 700 + 6)

    def test_constrained_output_stays_inside_surface(self):
        for start, end, expected in ((80, 300, 86), (300, 80, 134)):
            r = node_layout({"op": "center", "container": 320, "center": 100,
                             "start": start, "end": end, "gap": 6})
            self.assertEqual(r["x"], expected, (start, end))
            self.assertGreaterEqual(r["x"], 0)
            self.assertLessEqual(r["x"] + 100, 320)

    def test_vertical_axis_and_tiny_bar_are_safe(self):
        r = node_layout({"op": "center", "container": 600, "center": 80,
                         "start": 120, "end": 120, "gap": 6})
        self.assertEqual(r["x"], 260)
        self.assertTrue(r["fits"])

        r = node_layout({"op": "center", "container": 24, "center": 20,
                         "start": 10, "end": 0, "gap": 2})
        self.assertEqual(r["x"], 4)
        self.assertLessEqual(r["x"] + 20, 24)

    def test_long_media_and_populated_tray_do_not_shift_on_wide_output(self):
        # Long media (240px) plus a populated tray (300px) on a 1920px output.
        r = node_layout({"op": "center", "container": 1920, "center": 110,
                         "start": 260, "end": 540, "gap": 6})
        self.assertTrue(r["fits"])
        self.assertEqual(r["x"], 905)

        # Same content on a narrow 800px output must remain inside the bar.
        r = node_layout({"op": "center", "container": 800, "center": 110,
                         "start": 260, "end": 540, "gap": 6})
        self.assertFalse(r["fits"])
        self.assertGreaterEqual(r["x"], 0)
        self.assertLessEqual(r["x"] + 110, 800)


PROBE = """import QtQuick
import Quickshell
import "./services"
import "./modules/bar"

Scope {
    function snapshot() {
        return {
            height: BarStyle.barHeight,
            itemHeight: BarStyle.itemHeight,
            font: BarStyle.fontSize,
            caption: BarStyle.captionSize,
            icon: BarStyle.iconSize,
            control: BarStyle.controlSize,
            verticalItem: BarStyle.verticalItemHeight,
            trayIcon: BarStyle.trayIconSize,
            trayItem: BarStyle.trayItemSize,
            mediaMax: BarStyle.mediaMaxWidth,
            edgePadding: BarStyle.edgePadding,
            moduleSpacing: BarStyle.moduleSpacing
        };
    }

    Timer {
        interval: 400
        running: true
        repeat: false
        onTriggered: {
            ConfigService.barHeight = 24;
            const small = snapshot();
            ConfigService.barHeight = 44;
            const normal = snapshot();
            ConfigService.barHeight = 56;
            const large = snapshot();
            ConfigService.barHeight = 120;
            const maximum = snapshot();
            console.log("BARSTYLE_RUNTIME:" + JSON.stringify({
                small: small, normal: normal, large: large, maximum: maximum
            }));
            Qt.quit();
        }
    }
}
"""


class TestBarStyleRuntime(unittest.TestCase):
    def test_metrics_at_audited_thicknesses(self):
        # Offscreen Quickshell runtime probe: opt-in only (safe-by-default
        # discovery must never start a graphical process). The sanctioned
        # launcher in qs_test_env would otherwise fail closed with
        # IsolationError instead of skipping.
        require_offscreen_tests("BarStyle runtime metrics offscreen probe")
        if shutil.which("quickshell") is None or shutil.which("dbus-run-session") is None:
            self.skipTest("quickshell or dbus-run-session not available")
        with tempfile.TemporaryDirectory() as tmpdir:
            env = isolated_probe_env(tmpdir)
            workspace = isolated_probe_workspace(os.path.join(tmpdir, "ws"))
            probe = write_probe(workspace, PROBE, "_barstyle_probe.qml")
            proc = run_isolated_probe(probe, env, timeout=25)
            combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
            marker = "BARSTYLE_RUNTIME:"
            self.assertIn(marker, combined, combined[-3000:])
            line = [l for l in combined.splitlines() if marker in l][-1]
            data = json.loads(line.split(marker, 1)[1])
            small, normal, large, maximum = (data["small"], data["normal"],
                                             data["large"], data["maximum"])

            # 24px: compact but never undersized or overflowing.
            self.assertEqual(small["height"], 24)
            self.assertEqual(small["itemHeight"], 20)
            self.assertEqual(small["icon"], 16)
            self.assertEqual(small["trayIcon"], 14)
            self.assertEqual(small["control"], 20)
            self.assertLessEqual(small["control"], small["itemHeight"])
            self.assertEqual(small["font"], 11)
            self.assertEqual(small["mediaMax"], 96)
            self.assertEqual(small["verticalItem"], 24)

            # 44px: previous default density remains compact and legible.
            self.assertEqual(normal["height"], 44)
            self.assertEqual(normal["itemHeight"], 38)
            self.assertEqual(normal["icon"], 20)
            self.assertEqual(normal["trayIcon"], 20)
            self.assertEqual(normal["font"], 12)
            self.assertEqual(normal["mediaMax"], 141)

            # 56px: tray icons stay bounded while system glyphs grow a little.
            self.assertEqual(large["height"], 56)
            self.assertEqual(large["itemHeight"], 50)
            self.assertEqual(large["icon"], 22)
            self.assertEqual(large["trayIcon"], 20)
            self.assertEqual(large["trayItem"], 28)
            self.assertEqual(large["font"], 13)
            self.assertEqual(large["caption"], 12)
            self.assertEqual(large["mediaMax"], 160)
            self.assertEqual(large["verticalItem"], 38)
            self.assertLess(large["trayIcon"], large["icon"], "tray must not outgrow system icons")
            self.assertLessEqual(large["icon"], 22)
            self.assertLessEqual(large["control"], 30)

            # 120px maximum: caps hold, nothing balloons with the thickness.
            self.assertEqual(maximum["height"], 120)
            self.assertEqual(maximum["itemHeight"], 114)
            self.assertEqual(maximum["icon"], 22)
            self.assertEqual(maximum["trayIcon"], 20)
            self.assertEqual(maximum["control"], 30)
            self.assertEqual(maximum["font"], 13)
            self.assertEqual(maximum["mediaMax"], 160)
            self.assertEqual(maximum["verticalItem"], 38)

            # Both audited sizes remain inside the configured thickness.
            self.assertLessEqual(large["trayItem"], large["itemHeight"])
            self.assertLessEqual(small["trayItem"], small["itemHeight"])


if __name__ == "__main__":
    unittest.main()
