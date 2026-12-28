#!/usr/bin/env python3
"""
Focused behavioral regressions for QS-KDE ab.0.1 Final Interaction & Customization:

1. P0 — Control Center stable popup geometry across inline page transitions
   (Overview <-> Network / Audio / Display / Power) and single-scroller layout.
2. P0 — Independent two-display brightness control (Slider -> BrightnessControl ->
   BrightnessService -> org.kde.ScreenBrightness.Display.SetBrightness ->
   observed BrightnessChanged update), stable delegate keying, immutable updates,
   and honest handling of unsupported individual displays.
3. P1 — Independent user-controllable Top Bar & Dock size/opacity customization,
   reset-to-default persistence, background-only opacity, and live geometry
   propagation (blur, mask, exclusive zone, magnification, icon geometry epoch).

SAFE-BY-DEFAULT: Runs pure Node `vm` behavioral tests, mocked Python unit tests,
structural checks, and qmllint. Never launches graphical shells, compositors, or
live host D-Bus probes.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import unittest
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as fh:
        return fh.read()


def run_node_module(js_rel, script_body):
    node = shutil.which("node")
    if not node:
        raise unittest.SkipTest("node not installed")
    driver = (
        "const fs = require('fs'), vm = require('vm');\n"
        "const ctx = { Object, Math, Number, String, Boolean, Array, Date, isFinite };\n"
        "vm.createContext(ctx);\n"
        "vm.runInContext(fs.readFileSync(process.argv[1], 'utf8').replace(/^\\.pragma.*$/m, ''), ctx);\n"
        "const M = ctx;\n"
        + script_body
    )
    proc = subprocess.run(
        [node, "-e", driver, os.path.join(REPO, js_rel)],
        capture_output=True,
        text=True,
        timeout=20,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node failed for {js_rel}:\n{proc.stderr}")
    return json.loads(proc.stdout)


def extract_qml_function(source, func_name):
    marker = f"function {func_name}("
    start = source.find(marker)
    if start == -1:
        raise AssertionError(f"function {func_name}() not found")
    brace_start = source.find("{", start)
    depth = 0
    in_str = None
    escaped = False
    for idx in range(brace_start, len(source)):
        ch = source[idx]
        if in_str is not None:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in ("'", '"', "`"):
            in_str = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[start : idx + 1]
    raise AssertionError(f"unterminated function {func_name}()")


class TestControlCenterStableGeometry(unittest.TestCase):
    def test_01_popup_height_stays_invariant_across_page_switches(self):
        out = run_node_module(
            "modules/controlcenter/ControlCenterPolicy.js",
            """
const overviewH = M.stablePopupHeight(510, 36, 900, 420);
const smallScreenH = M.stablePopupHeight(510, 36, 520, 420);
const shortBodyH = M.stablePopupHeight(120, 36, 900, 420);
// Simulate opening at overviewH, then switching to a shorter Network page (180px)
// or taller Audio page (720px) while the popup stays mapped.
const lockedOnNetwork = M.lockedPopupHeight(true, overviewH, 220, 900);
const lockedOnAudio = M.lockedPopupHeight(true, overviewH, 760, 900);
const unlockedAfterClose = M.lockedPopupHeight(false, 0, 560, 900);
const vpShort = M.viewportContentHeight(480, 180);
const vpTall = M.viewportContentHeight(480, 740);
console.log(JSON.stringify({
    overviewH, smallScreenH, shortBodyH,
    lockedOnNetwork, lockedOnAudio, unlockedAfterClose,
    vpShort, vpTall
}));
""",
        )
        self.assertEqual(out["overviewH"], 590)
        self.assertEqual(out["smallScreenH"], 520)
        self.assertEqual(out["shortBodyH"], 420)
        # Mapped popup height must never shrink/stretch on inline page switches
        self.assertEqual(out["lockedOnNetwork"], out["overviewH"])
        self.assertEqual(out["lockedOnAudio"], out["overviewH"])
        self.assertEqual(out["unlockedAfterClose"], 560)
        # ScrollView content height fills viewport when short and expands for scrolling when tall
        self.assertEqual(out["vpShort"], 480)
        self.assertEqual(out["vpTall"], 740)

    def test_02_control_center_uses_stable_height_and_single_scroller(self):
        cc = read("modules/controlcenter/ControlCenter.qml")
        self.assertIn("ControlCenterPolicy.stablePopupHeight(", cc)
        self.assertIn("ControlCenterPolicy.viewportContentHeight(", cc)
        self.assertIn("contentWidth: availableWidth", cc)
        self.assertIn("useInternalScroll: false", cc)
        self.assertNotIn("activeBodyHeight", cc)

        popup = read("modules/controlcenter/ControlCenterPopup.qml")
        self.assertIn("property real _lockedHeight: 0", popup)
        self.assertIn("ControlCenterPolicy.lockedPopupHeight(", popup)
        self.assertIn("Component.onCompleted:", popup)

        net = read("modules/controlcenter/NetworkPanel.qml")
        self.assertIn("property bool useInternalScroll: true", net)
        aud = read("modules/controlcenter/AudioDevicePanel.qml")
        self.assertIn("property bool useInternalScroll: true", aud)


class TestTwoDisplayIndependentBrightness(unittest.TestCase):
    def test_01_two_displays_remain_strictly_independent_end_to_end(self):
        svc_src = read("services/brightness/BrightnessService.qml")
        fn_set = extract_qml_function(svc_src, "setBrightnessForDisplay")
        fn_handle = extract_qml_function(svc_src, "handleBrightnessChanged")

        node = shutil.which("node")
        if not node:
            raise unittest.SkipTest("node not installed")

        script = f"""
const vm = require("vm");
const dispInternal = {{
    dbusName: "display0",
    path: "/org/kde/ScreenBrightness/display0",
    label: "Built-in Screen",
    isInternal: true,
    brightness: 8000,
    maxBrightness: 10000,
    controllable: true
}};
const dispExternal = {{
    dbusName: "display1",
    path: "/org/kde/ScreenBrightness/display1",
    label: "HDMI External",
    isInternal: false,
    brightness: 70,
    maxBrightness: 100,
    controllable: true
}};
const dispUnsupported = {{
    dbusName: "display2",
    path: "/org/kde/ScreenBrightness/display2",
    label: "DP-No-DDC",
    isInternal: false,
    brightness: 0,
    maxBrightness: 0,
    controllable: false
}};

const execCalls = [];
let pulses = 0;
const root = {{
    displays: [dispInternal, dispExternal, dispUnsupported],
    controlledDisplay: dispInternal,
    brightness: 0.80,
    lastChangedDisplay: null,
    lastSentAction: {{ dbusName: "", targetVal: -1, timestamp: 0 }},
    lastSentActions: {{}},
    osdPulse: () => {{ pulses += 1; }}
}};
const Quickshell = {{ execDetached: argv => execCalls.push(argv) }};
const sandbox = {{ root, Quickshell, Date, Math, Object, isFinite }};
vm.runInNewContext({json.dumps(fn_set)} + "\\n" + {json.dumps(fn_handle)}, sandbox);

// 1. Adjust internal display (display0) to 30% -> external (display1) must be untouched.
sandbox.setBrightnessForDisplay("display0", 0.30);
const afterDisp0 = {{
    d0: root.displays[0].brightness,
    d1: root.displays[1].brightness,
    d1SameRef: root.displays[1] === dispExternal,
    controlledB: root.controlledDisplay.brightness,
    rootBrightness: root.brightness,
    cmdCount: execCalls.length,
    cmd0: execCalls[0]
}};

// 2. Adjust external display (display1) to 40% -> internal (display0) must be untouched.
const d0RefBeforeDisp1 = root.displays[0];
sandbox.setBrightnessForDisplay("display1", 0.40);
const afterDisp1 = {{
    d0: root.displays[0].brightness,
    d0SameRef: root.displays[0] === d0RefBeforeDisp1,
    d1: root.displays[1].brightness,
    controlledB: root.controlledDisplay.brightness,
    rootBrightness: root.brightness,
    cmdCount: execCalls.length,
    cmd1: execCalls[1]
}};

// 3. Attempt unsupported display (display2) and unknown display (display99) -> strict NO-OP, no global fallback.
const arrBeforeNoop = root.displays;
sandbox.setBrightnessForDisplay("display2", 0.50);
sandbox.setBrightnessForDisplay("display99", 0.50);
sandbox.setBrightnessForDisplay("display0", NaN);
const afterNoop = {{
    sameArr: root.displays === arrBeforeNoop,
    cmdCount: execCalls.length,
    d0: root.displays[0].brightness,
    d1: root.displays[1].brightness
}};

// 4. Observed D-Bus BrightnessChanged for display1 -> updates ONLY display1.
const d0RefBeforeSignal = root.displays[0];
sandbox.handleBrightnessChanged("display1", 85);
const afterSignal = {{
    d0: root.displays[0].brightness,
    d0SameRef: root.displays[0] === d0RefBeforeSignal,
    d1: root.displays[1].brightness,
    rootBrightness: root.brightness,
    lastChangedName: root.lastChangedDisplay.dbusName,
    lastChangedRatio: root.lastChangedDisplay.ratio
}};

console.log(JSON.stringify({{ afterDisp0, afterDisp1, afterNoop, afterSignal }}));
"""
        proc = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        res = json.loads(proc.stdout)

        # Display 1 adjustment only changed display0
        self.assertEqual(res["afterDisp0"]["d0"], 3000)
        self.assertEqual(res["afterDisp0"]["d1"], 70)
        self.assertTrue(res["afterDisp0"]["d1SameRef"])
        self.assertEqual(res["afterDisp0"]["controlledB"], 3000)
        self.assertAlmostEqual(res["afterDisp0"]["rootBrightness"], 0.30)
        self.assertEqual(
            res["afterDisp0"]["cmd0"],
            ["qdbus6", "org.kde.ScreenBrightness", "/org/kde/ScreenBrightness/display0",
             "org.kde.ScreenBrightness.Display.SetBrightness", "3000", "0"],
        )

        # Display 2 adjustment only changed display1
        self.assertEqual(res["afterDisp1"]["d0"], 3000)
        self.assertTrue(res["afterDisp1"]["d0SameRef"])
        self.assertEqual(res["afterDisp1"]["d1"], 40)
        self.assertEqual(res["afterDisp1"]["controlledB"], 3000)
        self.assertAlmostEqual(res["afterDisp1"]["rootBrightness"], 0.30)
        self.assertEqual(
            res["afterDisp1"]["cmd1"],
            ["qdbus6", "org.kde.ScreenBrightness", "/org/kde/ScreenBrightness/display1",
             "org.kde.ScreenBrightness.Display.SetBrightness", "40", "0"],
        )

        # Unsupported, unknown, and NaN calls strictly NO-OP without fallback
        self.assertTrue(res["afterNoop"]["sameArr"])
        self.assertEqual(res["afterNoop"]["cmdCount"], 2)

        # Observed external signal updates ONLY display1
        self.assertEqual(res["afterSignal"]["d0"], 3000)
        self.assertTrue(res["afterSignal"]["d0SameRef"])
        self.assertEqual(res["afterSignal"]["d1"], 85)
        self.assertAlmostEqual(res["afterSignal"]["rootBrightness"], 0.30)
        self.assertEqual(res["afterSignal"]["lastChangedName"], "display1")
        self.assertAlmostEqual(res["afterSignal"]["lastChangedRatio"], 0.85)

    def test_02_brightness_policy_normalization_and_stable_ids(self):
        out = run_node_module(
            "services/brightness/BrightnessPolicy.js",
            """
const norm = M.normalizeDisplays([
    { dbusName: "display0", path: "/org/kde/ScreenBrightness/display0", label: "Laptop", isInternal: true, brightness: 5000, maxBrightness: 10000 },
    { dbusName: "display0", path: "/org/kde/ScreenBrightness/display0", label: "Dup", isInternal: true, brightness: 100, maxBrightness: 100 },
    { dbusName: "display1", path: "/wrong/path", label: "External", isInternal: false, brightness: 80, maxBrightness: 100 },
    { dbusName: "display2", path: "/org/kde/ScreenBrightness/display2", label: "Unsupported", isInternal: false, brightness: 0, maxBrightness: 0, controllable: false },
]);
const idsBefore = M.extractDisplayIds(norm);
const updated = M.applyDisplayBrightness(norm, "display0", 2500);
const idsAfter = M.extractDisplayIds(updated.displays);
const rangeDrop = M.applyDisplayRange(updated.displays, "display1", 0);
console.log(JSON.stringify({
    count: norm.length,
    paths: norm.map(d => d.path),
    controllables: norm.map(d => M.isDisplayControllable(d)),
    idsStable: M.sameDisplayIds(idsBefore, idsAfter),
    sameDisplay1Ref: updated.displays[1] === norm[1],
    d0After: updated.displays[0].brightness,
    d1After: updated.displays[1].brightness,
    rangeDropD1Controllable: rangeDrop.displays[1].controllable,
    rangeDropD0Untouched: rangeDrop.displays[0] === updated.displays[0],
    argvD1: M.buildSetBrightnessArgv(norm[1], 0.5, 0),
    argvD2: M.buildSetBrightnessArgv(norm[2], 0.5, 0),
}));
""",
        )
        self.assertEqual(out["count"], 3)
        self.assertEqual(
            out["paths"],
            [
                "/org/kde/ScreenBrightness/display0",
                "/org/kde/ScreenBrightness/display1",
                "/org/kde/ScreenBrightness/display2",
            ],
        )
        self.assertEqual(out["controllables"], [True, True, False])
        self.assertTrue(out["idsStable"])
        self.assertTrue(out["sameDisplay1Ref"])
        self.assertEqual(out["d0After"], 2500)
        self.assertEqual(out["d1After"], 80)
        self.assertFalse(out["rangeDropD1Controllable"])
        self.assertTrue(out["rangeDropD0Untouched"])
        self.assertEqual(
            out["argvD1"],
            ["qdbus6", "org.kde.ScreenBrightness", "/org/kde/ScreenBrightness/display1",
             "org.kde.ScreenBrightness.Display.SetBrightness", "50", "0"],
        )
        self.assertIsNone(out["argvD2"])

    def test_03_ui_controls_use_stable_display_ids_and_disable_unsupported(self):
        en_catalog = read("services/i18n/translations/en.js")
        self.assertIn('"common.unsupported": "Unsupported"', en_catalog)
        for rel in ("modules/controlcenter/BrightnessControl.qml", "modules/bar/BrightnessPopup.qml"):
            src = read(rel)
            self.assertIn("model: BrightnessService.displayIds", src, rel)
            self.assertNotIn("model: BrightnessService.displays", src, rel)
            self.assertIn("BrightnessService.displayForName(", src, rel)
            self.assertIn("enabled: ", src, rel)
            self.assertIn('I18n.tr("common.unsupported")', src, rel)

        slider = read("components/Slider.qml")
        self.assertIn("if (!root.enabled) return;", slider)
        self.assertIn("enabled: root.enabled", slider)

    def test_04_discover_displays_deduplicates_and_marks_unsupported_honestly(self):
        spec = importlib.util.spec_from_file_location(
            "discover_displays_mod",
            os.path.join(REPO, "services/brightness/discover_displays.py"),
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        fake_responses = {
            ("/org/kde/ScreenBrightness", "org.kde.ScreenBrightness.DisplaysDBusNames"): "display0\ndisplay1\ndisplay0\ndisplay2\n",
            ("/org/kde/ScreenBrightness/display0", "org.kde.ScreenBrightness.Display.Brightness"): "7500",
            ("/org/kde/ScreenBrightness/display0", "org.kde.ScreenBrightness.Display.MaxBrightness"): "10000",
            ("/org/kde/ScreenBrightness/display0", "org.kde.ScreenBrightness.Display.IsInternal"): "true",
            ("/org/kde/ScreenBrightness/display0", "org.kde.ScreenBrightness.Display.Label"): "Built-in Screen",
            ("/org/kde/ScreenBrightness/display1", "org.kde.ScreenBrightness.Display.Brightness"): "60",
            ("/org/kde/ScreenBrightness/display1", "org.kde.ScreenBrightness.Display.MaxBrightness"): "100",
            ("/org/kde/ScreenBrightness/display1", "org.kde.ScreenBrightness.Display.IsInternal"): "false",
            ("/org/kde/ScreenBrightness/display1", "org.kde.ScreenBrightness.Display.Label"): "External HDMI",
            ("/org/kde/ScreenBrightness/display2", "org.kde.ScreenBrightness.Display.Brightness"): "0",
            ("/org/kde/ScreenBrightness/display2", "org.kde.ScreenBrightness.Display.MaxBrightness"): "0",
            ("/org/kde/ScreenBrightness/display2", "org.kde.ScreenBrightness.Display.IsInternal"): "false",
            ("/org/kde/ScreenBrightness/display2", "org.kde.ScreenBrightness.Display.Label"): "Fixed Panel",
        }

        def fake_check_output(argv, **kwargs):
            return fake_responses.get((argv[2], argv[3]), "")

        buf = []
        with mock.patch.object(mod.subprocess, "check_output", side_effect=fake_check_output):
            with mock.patch("builtins.print", side_effect=lambda s: buf.append(s)):
                mod.discover()

        parsed = json.loads("".join(buf))
        self.assertEqual([d["dbusName"] for d in parsed], ["display0", "display1", "display2"])
        self.assertTrue(parsed[0]["controllable"])
        self.assertTrue(parsed[1]["controllable"])
        self.assertFalse(parsed[2]["controllable"])
        self.assertEqual(parsed[0]["path"], "/org/kde/ScreenBrightness/display0")
        self.assertEqual(parsed[1]["path"], "/org/kde/ScreenBrightness/display1")


class TestBarAndDockAppearanceCustomization(unittest.TestCase):
    def test_01_independent_bar_and_dock_setters_and_resets(self):
        cfg_src = read("services/config/ConfigService.qml")
        sa_src = read("services/config/SurfaceAppearance.js")
        fns = [
            extract_qml_function(cfg_src, name)
            for name in (
                "setSurfaceOpacityOverride",
                "clearSurfaceOpacityOverride",
                "setBarHeight",
                "setBarOpacity",
                "setBarEdgeOffset",
                "resetBarAppearance",
                "setDockIconSize",
                "setDockOpacity",
                "setDockEdgeOffset",
                "resetDockAppearance",
            )
        ]
        node = shutil.which("node")
        if not node:
            raise unittest.SkipTest("node not installed")

        script = f"""
const vm = require("vm");
const SurfaceAppearance = {{ Object, Math, Number, String, Boolean, Array, isFinite }};
vm.createContext(SurfaceAppearance);
vm.runInContext({json.dumps(sa_src)}.replace(/^\\.pragma.*$/m, ""), SurfaceAppearance);

let barSaves = 0, dockSaves = 0;
const barMods = [], dockMods = [];
const root = {{
    defaultBarHeight: 32, defaultBarOpacity: 0.78, defaultBarEdgeOffset: 8,
    defaultDockIconSize: 44, defaultDockOpacity: 0.78, defaultDockEdgeOffset: 8,
    globalOpacity: 0.78,
    surfaceOpacityOverrides: {{}},
    barHeight: 32, barEdgeOffset: 8,
    dockIconSize: 44, dockEdgeOffset: 8,
    get barOpacity() {{ return SurfaceAppearance.effectiveOpacity("bar", this.globalOpacity, this.surfaceOpacityOverrides); }},
    get dockOpacity() {{ return SurfaceAppearance.effectiveOpacity("dock", this.globalOpacity, this.surfaceOpacityOverrides); }},
    _dockOpacityExplicit: false,
    _markBarModified: k => barMods.push(k),
    _markDockModified: k => dockMods.push(k),
}};
function saveBarConfig() {{ barSaves += 1; }}
function saveDockConfig() {{ dockSaves += 1; }}
const sandbox = {{ root, SurfaceAppearance, saveBarConfig, saveDockConfig, Math, Number }};
vm.runInNewContext({json.dumps(chr(10).join(fns))}, sandbox);
root.setSurfaceOpacityOverride = sandbox.setSurfaceOpacityOverride;
root.clearSurfaceOpacityOverride = sandbox.clearSurfaceOpacityOverride;

sandbox.setBarHeight(48);
sandbox.setBarOpacity(0.42);
sandbox.setBarEdgeOffset(14);
sandbox.setDockIconSize(58);
sandbox.setDockOpacity(0.35);
sandbox.setDockEdgeOffset(12);
const customized = {{
    bar: [root.barHeight, root.barOpacity, root.barEdgeOffset],
    dock: [root.dockIconSize, root.dockOpacity, root.dockEdgeOffset],
    explicit: root._dockOpacityExplicit,
}};

const barResetChanged = sandbox.resetBarAppearance();
const afterBarReset = {{
    bar: [root.barHeight, root.barOpacity, root.barEdgeOffset],
    dock: [root.dockIconSize, root.dockOpacity, root.dockEdgeOffset],
    barResetChanged,
}};

const dockResetChanged = sandbox.resetDockAppearance();
const afterDockReset = {{
    bar: [root.barHeight, root.barOpacity, root.barEdgeOffset],
    dock: [root.dockIconSize, root.dockOpacity, root.dockEdgeOffset],
    dockResetChanged,
    dockResetIdempotent: sandbox.resetDockAppearance(),
    barSaves, dockSaves,
}};

console.log(JSON.stringify({{ customized, afterBarReset, afterDockReset }}));
"""
        proc = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        res = json.loads(proc.stdout)

        self.assertEqual(res["customized"]["bar"], [48, 0.42, 14])
        self.assertEqual(res["customized"]["dock"], [58, 0.35, 12])
        self.assertTrue(res["customized"]["explicit"])

        # Resetting bar restores bar defaults ONLY (dock stays customized)
        self.assertTrue(res["afterBarReset"]["barResetChanged"])
        self.assertEqual(res["afterBarReset"]["bar"], [32, 0.78, 8])
        self.assertEqual(res["afterBarReset"]["dock"], [58, 0.35, 12])

        # Resetting dock restores dock defaults cleanly and is idempotent
        self.assertTrue(res["afterDockReset"]["dockResetChanged"])
        self.assertFalse(res["afterDockReset"]["dockResetIdempotent"])
        self.assertEqual(res["afterDockReset"]["dock"], [44, 0.78, 8])

    def test_02_settings_bar_and_dock_wiring_and_geometry_propagation(self):
        settings = read("modules/settings/SettingsWindow.qml")
        bar_page = read("modules/settings/TopBarPage.qml")
        dock_page = read("modules/settings/DockPage.qml")
        self.assertIn('property string activePage: "appearance"', settings)
        self.assertIn("ConfigService.resetBarAppearance()", bar_page)
        self.assertIn("ConfigService.resetDockAppearance()", dock_page)
        self.assertIn("minimumValue: 0.20", bar_page)
        self.assertIn("minimumValue: 0.20", dock_page)

        # Opacity must modulate background surface material only, not foreground items
        theme = read("services/theme/Theme.qml")
        self.assertIn("function glassSurfaceColor(opacity)", theme)
        self.assertIn("return alpha(root.background, opacity);", theme)
        bar = read("modules/bar/Bar.qml")
        self.assertIn("color: Theme.glassSurfaceColor(ConfigService.barOpacity)", bar)
        dock = read("modules/dock/Dock.qml")
        self.assertIn("color: Theme.glassSurfaceColor(ConfigService.dockOpacity)", dock)
        self.assertIn("onIconSizeChanged:", dock)
        self.assertIn("dockWindow.bumpIconGeometryEpoch();", dock)
        sep = read("modules/dock/DockSeparator.qml")
        self.assertIn("property int iconSize: ConfigService.dockIconSize", sep)

    def test_03_qmllint_all_modified_files(self):
        files = [
            "modules/controlcenter/ControlCenter.qml",
            "modules/controlcenter/ControlCenterPopup.qml",
            "modules/controlcenter/NetworkPanel.qml",
            "modules/controlcenter/AudioDevicePanel.qml",
            "modules/controlcenter/BrightnessControl.qml",
            "modules/bar/BrightnessPopup.qml",
            "services/brightness/BrightnessService.qml",
            "services/config/ConfigService.qml",
            "components/Slider.qml",
            "modules/dock/Dock.qml",
            "modules/dock/DockSeparator.qml",
            "modules/settings/SettingsWindow.qml",
        ]
        for linter in ("/usr/lib/qt6/bin/qmllint", "/usr/bin/qmllint"):
            if not os.path.isfile(linter):
                continue
            cmd = [linter]
            if linter.endswith("/qt6/bin/qmllint"):
                cmd += ["-I", "/usr/lib/qt6/qml", "-I", "."]
            proc = subprocess.run(cmd + files, cwd=REPO, capture_output=True, text=True, timeout=30)
            self.assertEqual(proc.returncode, 0, f"{linter} failed:\n{proc.stderr}\n{proc.stdout}")


class TestControlCenterAppearanceCustomization(unittest.TestCase):
    def test_01_scale_opacity_and_screen_clamping_policy(self):
        out = run_node_module(
            "modules/controlcenter/ControlCenterPolicy.js",
            """
console.log(JSON.stringify({
    sLow: M.clampScale(0.4),
    sDef: M.clampScale(1.0),
    sHigh: M.clampScale(2.2),
    sNaN: M.clampScale(NaN),
    oLow: M.clampOpacity(0.02),
    oDef: M.clampOpacity(0.80),
    oHigh: M.clampOpacity(1.6),
    oNaN: M.clampOpacity(NaN),
    pxDef: M.scaledPx(62, 1.0, 50),
    pxSmall: M.scaledPx(62, 0.80, 50),
    pxLarge: M.scaledPx(62, 1.30, 50),
    wSmall: M.popupWidth(0.80, 1920),
    wDef: M.popupWidth(1.00, 1920),
    wLarge: M.popupWidth(1.30, 1920),
    wClampedSmallScreen: M.popupWidth(1.30, 420),
    hDef: M.stablePopupHeight(510, 36, 900, 420, 44),
    hLargeClamped768p: M.stablePopupHeight(680, 46, 700, 546, 56),
}));
""",
        )
        self.assertEqual(out["sLow"], 0.80)
        self.assertEqual(out["sDef"], 1.00)
        self.assertEqual(out["sHigh"], 1.30)
        self.assertEqual(out["sNaN"], 1.00)
        self.assertEqual(out["oLow"], 0.20)
        self.assertEqual(out["oDef"], 0.80)
        self.assertEqual(out["oHigh"], 1.00)
        self.assertEqual(out["oNaN"], 0.80)
        self.assertEqual(out["pxDef"], 62)
        self.assertEqual(out["pxSmall"], 50)
        self.assertEqual(out["pxLarge"], 81)
        self.assertEqual(out["wSmall"], 309)
        self.assertEqual(out["wDef"], 386)
        self.assertEqual(out["wLarge"], 502)
        self.assertEqual(out["wClampedSmallScreen"], 420)
        self.assertEqual(out["hDef"], 590)
        self.assertEqual(out["hLargeClamped768p"], 700)

    def test_02_config_service_control_center_setters_resets_and_isolation(self):
        cfg_src = read("services/config/ConfigService.qml")
        sa_src = read("services/config/SurfaceAppearance.js")
        fns = [
            extract_qml_function(cfg_src, name)
            for name in (
                "setSurfaceOpacityOverride",
                "clearSurfaceOpacityOverride",
                "setBarOpacity",
                "resetBarAppearance",
                "setDockOpacity",
                "resetDockAppearance",
                "setControlCenterScale",
                "setControlCenterOpacity",
                "resetControlCenterAppearance",
            )
        ]
        node = shutil.which("node")
        if not node:
            raise unittest.SkipTest("node not installed")

        script = f"""
const vm = require("vm");
const SurfaceAppearance = {{ Object, Math, Number, String, Boolean, Array, isFinite }};
vm.createContext(SurfaceAppearance);
vm.runInContext({json.dumps(sa_src)}.replace(/^\\.pragma.*$/m, ""), SurfaceAppearance);

let barSaves = 0, dockSaves = 0;
const root = {{
    defaultBarHeight: 32, defaultBarOpacity: 0.78, defaultBarEdgeOffset: 8,
    defaultDockIconSize: 44, defaultDockOpacity: 0.78, defaultDockEdgeOffset: 8,
    defaultControlCenterScale: 1.0, defaultControlCenterOpacity: 0.78,
    globalOpacity: 0.78,
    surfaceOpacityOverrides: {{ bar: 0.50, dock: 0.45 }},
    barHeight: 40, barEdgeOffset: 10,
    dockIconSize: 52, dockEdgeOffset: 12,
    controlCenterScale: 1.0,
    get barOpacity() {{ return SurfaceAppearance.effectiveOpacity("bar", this.globalOpacity, this.surfaceOpacityOverrides); }},
    get dockOpacity() {{ return SurfaceAppearance.effectiveOpacity("dock", this.globalOpacity, this.surfaceOpacityOverrides); }},
    get controlCenterOpacity() {{ return SurfaceAppearance.effectiveOpacity("controlCenter", this.globalOpacity, this.surfaceOpacityOverrides); }},
    _dockOpacityExplicit: true,
    _markBarModified: () => {{}},
    _markDockModified: () => {{}},
}};
function saveBarConfig() {{ barSaves += 1; }}
function saveDockConfig() {{ dockSaves += 1; }}
const sandbox = {{ root, SurfaceAppearance, saveBarConfig, saveDockConfig, Math, Number }};
vm.runInNewContext({json.dumps(chr(10).join(fns))}, sandbox);
root.setSurfaceOpacityOverride = sandbox.setSurfaceOpacityOverride;
root.clearSurfaceOpacityOverride = sandbox.clearSurfaceOpacityOverride;

// Clamping + NaN rejection
sandbox.setControlCenterScale(0.40);
const minScale = root.controlCenterScale;
sandbox.setControlCenterScale(2.50);
const maxScale = root.controlCenterScale;
sandbox.setControlCenterScale(NaN);
const afterNaNScale = root.controlCenterScale;
sandbox.setControlCenterScale(1.15);

sandbox.setControlCenterOpacity(0.05);
const minOp = root.controlCenterOpacity;
sandbox.setControlCenterOpacity(1.90);
const maxOp = root.controlCenterOpacity;
sandbox.setControlCenterOpacity(NaN);
const afterNaNOp = root.controlCenterOpacity;
sandbox.setControlCenterOpacity(0.62);

// Bar and dock resets must NOT touch Control Center
sandbox.resetBarAppearance();
sandbox.resetDockAppearance();
const afterBarDockReset = [root.controlCenterScale, root.controlCenterOpacity];

// Customize bar/dock again, then reset ONLY Control Center
sandbox.setBarOpacity(0.55);
sandbox.setDockOpacity(0.48);
const ccResetChanged = sandbox.resetControlCenterAppearance();
const ccResetIdempotent = sandbox.resetControlCenterAppearance();
console.log(JSON.stringify({{
    minScale, maxScale, afterNaNScale,
    minOp, maxOp, afterNaNOp,
    afterBarDockReset,
    ccResetChanged,
    ccResetIdempotent,
    ccFinal: [root.controlCenterScale, root.controlCenterOpacity],
    barOpAfterCcReset: root.barOpacity,
    dockOpAfterCcReset: root.dockOpacity,
    barSaves, dockSaves
}}));
"""
        proc = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        res = json.loads(proc.stdout)

        self.assertEqual(res["minScale"], 0.80)
        self.assertEqual(res["maxScale"], 1.30)
        self.assertEqual(res["afterNaNScale"], 1.30)
        self.assertEqual(res["minOp"], 0.20)
        self.assertEqual(res["maxOp"], 1.00)
        self.assertEqual(res["afterNaNOp"], 1.00)
        self.assertEqual(res["afterBarDockReset"], [1.15, 0.62])
        self.assertTrue(res["ccResetChanged"])
        self.assertFalse(res["ccResetIdempotent"])
        self.assertEqual(res["ccFinal"], [1.0, 0.78])
        self.assertAlmostEqual(res["barOpAfterCcReset"], 0.55)
        self.assertAlmostEqual(res["dockOpAfterCcReset"], 0.48)

        with open(os.path.join(REPO, "config/bar_config.json"), encoding="utf-8") as fh:
            defaults = json.load(fh)
        self.assertEqual(defaults["controlCenterScale"], 1.0)
        self.assertAlmostEqual(defaults["globalOpacity"], 0.78)
        self.assertAlmostEqual(defaults["controlCenterOpacity"], 0.78)

    def test_03_control_center_layout_scaling_background_opacity_and_settings_ui(self):
        anchored = read("components/AnchoredPopup.qml")
        self.assertIn("property real backgroundOpacity: ConfigService.popupOpacity", anchored)
        self.assertIn("color: Theme.glassSurfaceColor(root.backgroundOpacity)", anchored)

        popup = read("modules/controlcenter/ControlCenterPopup.qml")
        self.assertIn("backgroundOpacity: ConfigService.controlCenterOpacity", popup)
        self.assertIn("ControlCenterPolicy.popupWidth(ConfigService.controlCenterScale, root.screenMaxWidth)", popup)
        self.assertIn("function onControlCenterScaleChanged()", popup)

        cc = read("modules/controlcenter/ControlCenter.qml")
        self.assertIn("ControlCenterPolicy.clampScale(ConfigService.controlCenterScale)", cc)
        self.assertIn("ControlCenterPolicy.scaledPx(", cc)
        self.assertIn("ControlCenterPolicy.popupWidth(root.uiScale, root.maxWidth)", cc)
        self.assertIn("uiScale: root.uiScale", cc)
        # Must scale real layout geometry, NOT apply a root visual scale transform
        self.assertNotIn("scale: root.uiScale", cc)
        self.assertNotIn("scale: ConfigService.controlCenterScale", cc)

        cc_page = read("modules/settings/ControlCenterPage.qml")
        en_catalog = read("services/i18n/translations/en.js")
        self.assertIn('I18n.tr("settings.cc.scale")', cc_page)
        self.assertIn('I18n.tr("settings.cc.opacity")', cc_page)
        self.assertIn('"settings.cc.scale": "Control Center Scale"', en_catalog)
        self.assertIn('"settings.cc.opacity": "Control Center Opacity"', en_catalog)
        self.assertIn("ConfigService.setControlCenterScale(", cc_page)
        self.assertIn("ConfigService.setControlCenterOpacity(", cc_page)
        self.assertIn("ConfigService.resetControlCenterAppearance()", cc_page)
        self.assertIn("Control Center Preview", cc_page)

    def test_04_qmllint_control_center_customization_files(self):
        files = [
            "components/AnchoredPopup.qml",
            "services/config/ConfigService.qml",
            "modules/controlcenter/ControlCenter.qml",
            "modules/controlcenter/ControlCenterPopup.qml",
            "modules/controlcenter/QuickTile.qml",
            "modules/controlcenter/VolumeControl.qml",
            "modules/controlcenter/BrightnessControl.qml",
            "modules/controlcenter/MediaControl.qml",
            "modules/controlcenter/SessionRow.qml",
            "modules/controlcenter/NetworkPanel.qml",
            "modules/controlcenter/AudioDevicePanel.qml",
            "modules/controlcenter/PowerPanel.qml",
            "modules/settings/SettingsWindow.qml",
        ]
        for linter in ("/usr/lib/qt6/bin/qmllint", "/usr/bin/qmllint"):
            if not os.path.isfile(linter):
                continue
            cmd = [linter]
            if linter.endswith("/qt6/bin/qmllint"):
                cmd += ["-I", "/usr/lib/qt6/qml", "-I", "."]
            proc = subprocess.run(cmd + files, cwd=REPO, capture_output=True, text=True, timeout=30)
            self.assertEqual(proc.returncode, 0, f"{linter} failed:\n{proc.stderr}\n{proc.stdout}")


if __name__ == "__main__":
    unittest.main()
