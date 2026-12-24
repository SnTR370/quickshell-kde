#!/usr/bin/env python3
"""
Focused regressions for Section 1D: Wheel Window Cycling.

Verifies:
1. Pure Node `vm` behavioral tests of WindowService.cycleAppWindows():
   - 0 eligible windows -> returns false, dispatches 0 activation calls.
   - 1 eligible window (active or inactive, forward or reverse, or filtered
     down from multiple global windows to 1 eligible window) -> returns false,
     dispatches 0 activation calls (no redundant IPC or log spam).
   - 2+ eligible windows -> cycles forward and reverse with wraparound,
     preserving grouping, filters, and window UUID identity.
2. Static contracts for DockItem.handleWheel() and preserved left-click
   toggle behavior in DockItem.activateItem().
3. qmllint verification on WindowService.qml and DockItem.qml.
"""

import json
import os
import shutil
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOW_SERVICE_QML = os.path.join(REPO, "services/kwin/WindowService.qml")
DOCK_ITEM_QML = os.path.join(REPO, "modules/dock/DockItem.qml")


def _extract_js_function(source: str, func_name: str) -> str:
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


def _run_node(script: str) -> dict:
    node = shutil.which("node")
    if node is None:
        raise unittest.SkipTest("node not available")
    proc = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=15)
    if proc.returncode != 0:
        raise AssertionError(f"node exited {proc.returncode}\n{proc.stderr}")
    return json.loads(proc.stdout.strip())


class TestWheelWindowCycling(unittest.TestCase):
    def setUp(self):
        with open(WINDOW_SERVICE_QML, encoding="utf-8") as f:
            self.ws_src = f.read()
        with open(DOCK_ITEM_QML, encoding="utf-8") as f:
            self.item_src = f.read()
        self.fn_cycle = _extract_js_function(self.ws_src, "cycleAppWindows")

    def test_01_zero_and_single_window_never_dispatch_activation(self):
        script = f"""
const vm = require("vm");
const activations = [];
const filteredByApp = {{
    "org.kde.dolphin": [],
    "org.kde.konsole": [{{ id: "0_{{11111111-1111-1111-1111-111111111111}}" }}],
    "firefox": [{{ id: "0_{{22222222-2222-2222-2222-222222222222}}" }}],
}};
const root = {{
    activeWindowId: "",
    appCycleIndices: {{}},
    appCycleWindowIds: {{}},
}};
function normalizeCycleAppKey(id) {{ return String(id || "").toLowerCase(); }}
function cleanWindowId(id) {{ return String(id || "").replace(/^0_/, "").replace(/[{{}}]/g, "").toLowerCase(); }}
function getFilteredWindowsForApp(appId, _mode, screenName) {{
    // Simulate a per-monitor filter reducing firefox to 1 eligible window on DP-1.
    if (appId === "firefox" && screenName === "DP-1") return filteredByApp["firefox"];
    return filteredByApp[appId] || [];
}}
function activateWindow(wid) {{
    activations.push(wid);
    root.activeWindowId = cleanWindowId(wid);
    return true;
}}
const sandbox = {{ root, activations, normalizeCycleAppKey, cleanWindowId, getFilteredWindowsForApp, activateWindow, Number }};
vm.runInNewContext({json.dumps(self.fn_cycle)} + `
    const r0 = cycleAppWindows("org.kde.dolphin", false, "");
    const r1Fwd = cycleAppWindows("org.kde.konsole", false, "");
    const r1Rev = cycleAppWindows("org.kde.konsole", true, "");
    root.activeWindowId = "11111111-1111-1111-1111-111111111111";
    const r1Active = cycleAppWindows("org.kde.konsole", false, "");
    const r1Filtered = cycleAppWindows("firefox", false, "DP-1");
    globalThis.__OUT = {{ r0, r1Fwd, r1Rev, r1Active, r1Filtered, activations }};
`, sandbox);
console.log(JSON.stringify(sandbox.__OUT));
"""
        res = _run_node(script)
        self.assertFalse(res["r0"])
        self.assertFalse(res["r1Fwd"])
        self.assertFalse(res["r1Rev"])
        self.assertFalse(res["r1Active"])
        self.assertFalse(res["r1Filtered"])
        self.assertEqual(res["activations"], [], "must never dispatch activateWindow for <=1 eligible window")

    def test_02_multiple_eligible_windows_cycle_forward_and_reverse(self):
        script = f"""
const vm = require("vm");
const activations = [];
const wins = [
    {{ id: "0_{{aaaa1111-1111-1111-1111-111111111111}}" }},
    {{ id: "0_{{bbbb2222-2222-2222-2222-222222222222}}" }},
    {{ id: "0_{{cccc3333-3333-3333-3333-333333333333}}" }},
];
const root = {{
    activeWindowId: "",
    appCycleIndices: {{}},
    appCycleWindowIds: {{}},
}};
function normalizeCycleAppKey(id) {{ return String(id || "").toLowerCase(); }}
function cleanWindowId(id) {{ return String(id || "").replace(/^0_/, "").replace(/[{{}}]/g, "").toLowerCase(); }}
function getFilteredWindowsForApp(appId, _mode, screenName) {{
    return (appId === "firefox" && screenName === "eDP-1") ? wins : [];
}}
function activateWindow(wid) {{
    activations.push(cleanWindowId(wid));
    root.activeWindowId = cleanWindowId(wid);
    return true;
}}
const sandbox = {{ root, activations, normalizeCycleAppKey, cleanWindowId, getFilteredWindowsForApp, activateWindow, Number }};
vm.runInNewContext({json.dumps(self.fn_cycle)} + `
    const f1 = cycleAppWindows("firefox", false, "eDP-1");
    const f2 = cycleAppWindows("firefox", false, "eDP-1");
    const f3 = cycleAppWindows("firefox", false, "eDP-1");
    const f4 = cycleAppWindows("firefox", false, "eDP-1");
    const b1 = cycleAppWindows("firefox", true, "eDP-1");
    globalThis.__OUT = {{ f1, f2, f3, f4, b1, activations }};
`, sandbox);
console.log(JSON.stringify(sandbox.__OUT));
"""
        res = _run_node(script)
        self.assertTrue(all([res["f1"], res["f2"], res["f3"], res["f4"], res["b1"]]))
        self.assertEqual(
            res["activations"],
            [
                "aaaa1111-1111-1111-1111-111111111111",
                "bbbb2222-2222-2222-2222-222222222222",
                "cccc3333-3333-3333-3333-333333333333",
                "aaaa1111-1111-1111-1111-111111111111",
                "cccc3333-3333-3333-3333-333333333333",
            ],
        )

    def test_03_dock_item_wheel_guard_and_click_preserved(self):
        self.assertIn("if (root.windowCount <= 1) return false;", self.item_src)
        self.assertIn("WindowService.cycleAppWindows(root.appId, delta < 0, root.filterScreenName)", self.item_src)
        # Normal single-window click toggle stays intact
        self.assertIn("WindowService.toggleWindow(root.appWindows[0].id);", self.item_src)

    def test_04_qmllint_clean(self):
        res = subprocess.run(
            ["/usr/lib/qt6/bin/qmllint", "services/kwin/WindowService.qml", "modules/dock/DockItem.qml"],
            cwd=REPO,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)


if __name__ == "__main__":
    unittest.main()
