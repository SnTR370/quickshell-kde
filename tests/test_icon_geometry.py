#!/usr/bin/env python3
"""
Focused regressions for Section 1E: Native Minimize/Restore Icon Geometry Target.

Verifies:
1. Pure Node `vm` tests for modules/dock/IconGeometry.js:
   - UUID normalization (KWin `0_{uuid}`, `{uuid}`, bare uuid, invalid rejection)
   - Window UUID deduplication and WinIdList role extraction
   - Multi-monitor logical geometry computation without DPR double-scaling
   - Visibility / autohide / drag / stack / empty-size publish gating
   - Removed-UUID diffing for geometry cleanup
2. Static contracts:
   - NativeTaskGeometryHost uses KDE's native `org.kde.taskmanager` TasksModel
     (`requestPublishDelegateGeometry`) with no fake QML minimize animation
     and no polling timers.
   - Dock.qml loads NativeTaskGeometryHost lazily behind KWinService.isKWin
     with clean no-op degradation when org_kde_plasma_window_management is
     withheld by KWin's Wayland security policy.
   - DockItem.qml coalesces geometry updates via Qt.callLater (no new Timer).
3. qmllint syntax & semantic verification on all modified/new QML files.
"""

import json
import os
import shutil
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEOM_JS = os.path.join(REPO, "modules/dock/IconGeometry.js")


def read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as f:
        return f.read()


def run_js(js_body):
    node = shutil.which("node")
    if node is None:
        raise unittest.SkipTest("node not available")
    driver = (
        "const fs = require('fs'), vm = require('vm');\n"
        "const ctx = {};\n"
        "vm.createContext(ctx);\n"
        "vm.runInContext(fs.readFileSync(process.argv[1], 'utf8').replace(/^\\.pragma.*$/m, ''), ctx);\n"
        "const G = ctx;\n"
        + js_body
    )
    proc = subprocess.run([node, "-e", driver, GEOM_JS], capture_output=True, text=True, timeout=15)
    if proc.returncode != 0:
        raise AssertionError(proc.stderr)
    return json.loads(proc.stdout)


class TestIconGeometry(unittest.TestCase):
    def test_01_uuid_normalization_and_collection(self):
        out = run_js("""
const wins = [
    { id: "0_{AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE}" },
    { id: "{aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee}" },
    { id: "11111111-2222-3333-4444-555555555555" },
    { id: "not-a-uuid" },
    { id: "" },
];
console.log(JSON.stringify({
    uuids: G.collectWindowUuids(wins),
    fromSingle: G.extractWinIds("{11111111-2222-3333-4444-555555555555}"),
    fromList: G.extractWinIds(["{11111111-2222-3333-4444-555555555555}", "invalid"]),
    diff: G.diffUuids(
        ["aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", "11111111-2222-3333-4444-555555555555"],
        ["11111111-2222-3333-4444-555555555555"]
    ),
}));
""")
        self.assertEqual(
            out["uuids"],
            [
                "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                "11111111-2222-3333-4444-555555555555",
            ],
        )
        self.assertEqual(out["fromSingle"], ["11111111-2222-3333-4444-555555555555"])
        self.assertEqual(out["fromList"], ["11111111-2222-3333-4444-555555555555"])
        self.assertEqual(out["diff"]["removed"], ["aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"])
        self.assertEqual(out["diff"]["active"], ["11111111-2222-3333-4444-555555555555"])

    def test_02_geometry_rect_and_publish_gating(self):
        out = run_js("""
console.log(JSON.stringify({
    secondMonitor: G.buildGeometryRect(120.4, 8.6, 44, 44, 1920, 0),
    emptySize: G.buildGeometryRect(10, 10, 0, 44, 0, 0),
    okPublish: G.shouldPublish({ dockVisible: true, dockRevealed: true, itemVisible: true, isDragging: false, isStack: false, windowCount: 2, width: 44, height: 44 }),
    hiddenDock: G.shouldPublish({ dockVisible: true, dockRevealed: false, itemVisible: true, isDragging: false, isStack: false, windowCount: 2, width: 44, height: 44 }),
    midDrag: G.shouldPublish({ dockVisible: true, dockRevealed: true, itemVisible: true, isDragging: true, isStack: false, windowCount: 2, width: 44, height: 44 }),
    stackItem: G.shouldPublish({ dockVisible: true, dockRevealed: true, itemVisible: true, isDragging: false, isStack: true, windowCount: 2, width: 44, height: 44 }),
    noWindows: G.shouldPublish({ dockVisible: true, dockRevealed: true, itemVisible: true, isDragging: false, isStack: false, windowCount: 0, width: 44, height: 44 }),
}));
""")
        self.assertEqual(out["secondMonitor"], {"x": 2040, "y": 9, "width": 44, "height": 44, "valid": True})
        self.assertFalse(out["emptySize"]["valid"])
        self.assertTrue(out["okPublish"])
        self.assertFalse(out["hiddenDock"])
        self.assertFalse(out["midDrag"])
        self.assertFalse(out["stackItem"])
        self.assertFalse(out["noWindows"])

    def test_03_static_contracts_native_only_no_fake_animations(self):
        host = read("modules/dock/NativeTaskGeometryHost.qml")
        self.assertIn("import org.kde.taskmanager as TaskManager", host)
        self.assertIn("TaskManager.TasksModel", host)
        self.assertIn("requestPublishDelegateGeometry", host)
        self.assertNotIn("Timer {", host)
        self.assertNotIn("Process {", host)

        dock = read("modules/dock/Dock.qml")
        self.assertIn('source: "NativeTaskGeometryHost.qml"', dock)
        self.assertIn("nativeIconGeometryAvailable", dock)

        item = read("modules/dock/DockItem.qml")
        self.assertIn("function syncIconGeometry()", item)
        self.assertIn("Qt.callLater(", item)
        # Keyboard test invariant: DockItem must keep only its single dwell Timer.
        self.assertEqual(item.count("Timer {"), 1)

    def test_04_qmllint_clean(self):
        files = [
            "modules/dock/NativeTaskGeometryHost.qml",
            "modules/dock/Dock.qml",
            "modules/dock/DockItem.qml",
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
