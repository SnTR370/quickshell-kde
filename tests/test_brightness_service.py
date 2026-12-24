#!/usr/bin/env python3
"""Static, qmllint, and pure-JS behavioral regressions for BrightnessService.

Verifies the AB-003 brightness reactivity and D-Bus method contracts without
starting Quickshell, Qt QML runtime, or D-Bus:
  - BrightnessService.qml parses cleanly under qmllint (no ES2018 object spread
    syntax unsupported by Qt's QV4 QML JS engine).
  - handleBrightnessChanged() and setBrightnessForDisplay() publish a fresh
    displays array and cloned element object without mutating prior entries.
  - setBrightnessForDisplay() calls the fully qualified KDE per-display method
    org.kde.ScreenBrightness.Display.SetBrightness.
"""

import json
import os
import re
import shutil
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRIGHTNESS_QML = os.path.join(REPO, "services", "brightness", "BrightnessService.qml")
QT6_QMLLINT = "/usr/lib/qt6/bin/qmllint"


def _extract_js_function(source: str, func_name: str) -> str:
    """Extract a balanced-brace QML JS function definition by name."""
    marker = f"function {func_name}("
    start = source.find(marker)
    if start == -1:
        raise AssertionError(f"function {func_name}() not found in BrightnessService.qml")
    brace_start = source.find("{", start)
    if brace_start == -1:
        raise AssertionError(f"opening brace for {func_name}() not found")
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


def _run_node_harness(script: str) -> dict:
    node = shutil.which("node")
    if node is None:
        raise unittest.SkipTest("node not available")
    proc = subprocess.run(
        [node, "-e", script],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"node harness exited {proc.returncode}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    return json.loads(proc.stdout.strip())


class TestBrightnessServiceStatic(unittest.TestCase):
    def setUp(self):
        with open(BRIGHTNESS_QML, "r", encoding="utf-8") as fh:
            self.src = fh.read()

    def test_no_object_spread_syntax_in_qml(self):
        """Qt's QV4 QML JS engine rejects ES2018 object spread ({ ...obj })."""
        self.assertIsNone(
            re.search(r"\{\s*\.\.\.", self.src),
            "BrightnessService.qml must not use ES2018 object spread syntax",
        )

    def test_fully_qualified_kde_set_brightness_method(self):
        self.assertIn(
            '"org.kde.ScreenBrightness.Display.SetBrightness"',
            self.src,
            "setBrightnessForDisplay must call the fully qualified KDE D-Bus method",
        )

    def test_qmllint_syntax_clean(self):
        linters = []
        if os.path.isfile(QT6_QMLLINT):
            linters.append(QT6_QMLLINT)
        path_linter = shutil.which("qmllint")
        if path_linter and os.path.realpath(path_linter) != os.path.realpath(QT6_QMLLINT):
            linters.append(path_linter)
        if not linters:
            self.skipTest("qmllint not available")
        for linter in linters:
            proc = subprocess.run(
                [linter, BRIGHTNESS_QML],
                cwd=REPO,
                capture_output=True,
                text=True,
                timeout=15,
            )
            combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
            self.assertEqual(
                proc.returncode,
                0,
                f"{linter} failed on BrightnessService.qml:\n{combined}",
            )
            self.assertNotIn(
                "[syntax]",
                combined,
                f"{linter} reported syntax warning:\n{combined}",
            )
            self.assertNotIn(
                "Unexpected token",
                combined,
                f"{linter} reported unexpected token:\n{combined}",
            )


class TestBrightnessServiceReactivityPure(unittest.TestCase):
    def setUp(self):
        with open(BRIGHTNESS_QML, "r", encoding="utf-8") as fh:
            src = fh.read()
        self.fn_handle = _extract_js_function(src, "handleBrightnessChanged")
        self.fn_set = _extract_js_function(src, "setBrightnessForDisplay")

    def test_handle_brightness_changed_replaces_array_and_element_immutably(self):
        script = f"""
const vm = require("vm");
const orig0 = {{ dbusName: "display0", path: "/org/kde/ScreenBrightness/display0", label: "Built-in", isInternal: true, brightness: 50, maxBrightness: 100 }};
const orig1 = {{ dbusName: "display1", path: "/org/kde/ScreenBrightness/display1", label: "External", isInternal: false, brightness: 40, maxBrightness: 200 }};
const origArr = [orig0, orig1];
let pulses = 0;
const root = {{
    displays: origArr,
    controlledDisplay: orig0,
    brightness: 0.5,
    lastChangedDisplay: null,
    lastSentAction: {{ dbusName: "", targetVal: -1, timestamp: 0 }},
    osdPulse: () => {{ pulses += 1; }},
}};
const sandbox = {{ root, Date, Math, Object }};
vm.runInNewContext({json.dumps(self.fn_handle)} + "; handleBrightnessChanged('display1', 150);", sandbox);
const out = {{
    sameArray: root.displays === origArr,
    orig1Mutated: orig1.brightness !== 40,
    new1Brightness: root.displays[1].brightness,
    sameElem0: root.displays[0] === orig0,
    sameElem1: root.displays[1] === orig1,
    controlledBrightnessUnchanged: root.brightness === 0.5,
    lastChanged: root.lastChangedDisplay,
    pulses,
}};
console.log(JSON.stringify(out));
"""
        res = _run_node_harness(script)
        self.assertFalse(res["sameArray"])
        self.assertFalse(res["orig1Mutated"])
        self.assertEqual(res["new1Brightness"], 150)
        self.assertTrue(res["sameElem0"])
        self.assertFalse(res["sameElem1"])
        self.assertTrue(res["controlledBrightnessUnchanged"])
        self.assertEqual(res["lastChanged"]["dbusName"], "display1")
        self.assertAlmostEqual(res["lastChanged"]["ratio"], 0.75)
        self.assertEqual(res["pulses"], 1)

    def test_set_brightness_for_display_immutability_and_dbus_argv(self):
        script = f"""
const vm = require("vm");
const orig0 = {{ dbusName: "display0", path: "/org/kde/ScreenBrightness/display0", label: "Built-in", isInternal: true, brightness: 50, maxBrightness: 100 }};
const orig1 = {{ dbusName: "display1", path: "/org/kde/ScreenBrightness/display1", label: "External", isInternal: false, brightness: 40, maxBrightness: 200 }};
const origArr = [orig0, orig1];
const execCalls = [];
let pulses = 0;
const root = {{
    displays: origArr,
    controlledDisplay: orig0,
    brightness: 0.5,
    lastChangedDisplay: null,
    lastSentAction: {{ dbusName: "", targetVal: -1, timestamp: 0 }},
    osdPulse: () => {{ pulses += 1; }},
}};
const Quickshell = {{ execDetached: (argv) => execCalls.push(argv) }};
const sandbox = {{ root, Quickshell, Date, Math, Object }};
vm.runInNewContext({json.dumps(self.fn_set)} + "; setBrightnessForDisplay('display1', 0.5); setBrightnessForDisplay('unknown', 0.8);", sandbox);
const out = {{
    sameArray: root.displays === origArr,
    orig1Mutated: orig1.brightness !== 40,
    new1Brightness: root.displays[1].brightness,
    sameElem0: root.displays[0] === orig0,
    sameElem1: root.displays[1] === orig1,
    execCalls,
    pulses,
}};
console.log(JSON.stringify(out));
"""
        res = _run_node_harness(script)
        self.assertFalse(res["sameArray"])
        self.assertFalse(res["orig1Mutated"])
        self.assertEqual(res["new1Brightness"], 100)
        self.assertTrue(res["sameElem0"])
        self.assertFalse(res["sameElem1"])
        self.assertEqual(res["pulses"], 1)
        self.assertEqual(
            res["execCalls"],
            [[
                "qdbus6",
                "org.kde.ScreenBrightness",
                "/org/kde/ScreenBrightness/display1",
                "org.kde.ScreenBrightness.Display.SetBrightness",
                "100",
                "0",
            ]],
        )


if __name__ == "__main__":
    unittest.main()
