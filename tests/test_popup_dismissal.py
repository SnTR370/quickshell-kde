#!/usr/bin/env python3
"""
Focused regressions for Section 1A: Popup Dismissal & Ownership.

Covers:
1. Pure Node `vm` behavioral tests for services/core/PopupPolicy.js:
   - Single active popup handoff (returning previous popup to close first).
   - Compositor external dismissal (`popup_done`) suppresses accidental
     trigger reopen within the click debounce window, then clears.
   - Explicit close (Escape, action item, close button) never suppresses
     an immediate subsequent open on the same trigger.
   - Different popup kinds on the same anchor (e.g., chooser vs context menu)
     do not suppress each other.
   - Sibling tooltips are blocked while a grabbing popup is active, while
     child tooltips parented to the active popup remain permitted.
2. Static contracts across AnchoredPopup, Tooltip, PopupService, Bar modules,
   Tray overflow, ControlCenterButton, PowerButton, and DockItem.
3. qmllint syntax & semantic verification on all modified QML files.
"""

import json
import os
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POLICY_JS = os.path.join(REPO, "services/core/PopupPolicy.js")


def read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as f:
        return f.read()


def run_policy_script(js_body):
    driver = (
        "const fs = require('fs'), vm = require('vm');\n"
        "const ctx = {};\n"
        "vm.createContext(ctx);\n"
        "const src = fs.readFileSync(process.argv[1], 'utf8').replace(/^\\.pragma.*$/m, '');\n"
        "vm.runInContext(src, ctx);\n"
        "const P = ctx;\n"
        + js_body
    )
    proc = subprocess.run(
        ["node", "-e", driver, POLICY_JS],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node failed:\n{proc.stderr}")
    return json.loads(proc.stdout)


class TestPopupPolicyBehavior(unittest.TestCase):
    def test_01_single_active_popup_handoff(self):
        out = run_policy_script("""
const s = P.createState();
const popA = { id: 'A' }, anchorA = { id: 'aA' };
const popB = { id: 'B' }, anchorB = { id: 'aB' };
const prev1 = P.recordOpen(s, popA, anchorA, 'controlcenter');
const prev2 = P.recordOpen(s, popB, anchorB, 'menu');
console.log(JSON.stringify({
    prev1: prev1,
    prev2Id: prev2 ? prev2.id : null,
    activeId: s.activePopup ? s.activePopup.id : null,
    activeKind: s.activeKind,
}));
""")
        self.assertIsNone(out["prev1"])
        self.assertEqual(out["prev2Id"], "A")
        self.assertEqual(out["activeId"], "B")
        self.assertEqual(out["activeKind"], "menu")

    def test_02_external_dismissal_suppresses_same_trigger_reopen_only(self):
        out = run_policy_script("""
const s = P.createState();
const popA = { id: 'A' }, anchorA = { id: 'aA' }, anchorB = { id: 'aB' };
P.recordOpen(s, popA, anchorA, 'menu');
P.recordClosed(s, popA, true, 1000);
const sameWithin = P.shouldSuppressReopen(s, anchorA, 'menu', 1120);
const diffKindSameAnchor = P.shouldSuppressReopen(s, anchorA, 'chooser', 1120);
const diffAnchor = P.shouldSuppressReopen(s, anchorB, 'menu', 1120);
const afterWindow = P.shouldSuppressReopen(s, anchorA, 'menu', 1000 + P.REOPEN_SUPPRESS_MS + 1);
P.clearExternalDismissal(s);
const afterClear = P.shouldSuppressReopen(s, anchorA, 'menu', 1120);
console.log(JSON.stringify({
    sameWithin,
    diffKindSameAnchor,
    diffAnchor,
    afterWindow,
    afterClear,
    activePopup: s.activePopup,
}));
""")
        self.assertTrue(out["sameWithin"])
        self.assertFalse(out["diffKindSameAnchor"])
        self.assertFalse(out["diffAnchor"])
        self.assertFalse(out["afterWindow"])
        self.assertFalse(out["afterClear"])
        self.assertIsNone(out["activePopup"])

    def test_03_explicit_close_never_suppresses_reopen(self):
        out = run_policy_script("""
const s = P.createState();
const popA = { id: 'A' }, anchorA = { id: 'aA' };
P.recordOpen(s, popA, anchorA, 'power');
P.recordClosed(s, popA, false, 2000);
console.log(JSON.stringify({
    suppressed: P.shouldSuppressReopen(s, anchorA, 'power', 2010),
    activePopup: s.activePopup,
}));
""")
        self.assertFalse(out["suppressed"])
        self.assertIsNone(out["activePopup"])

    def test_04_tooltip_grab_collision_guard(self):
        out = run_policy_script("""
const s = P.createState();
const barWin = { id: 'bar' }, dockWin = { id: 'dock' }, pop = { id: 'cc' }, anchor = { id: 'btn' };
const beforeOpenBar = P.canShowTooltip(s, barWin);
P.recordOpen(s, pop, anchor, 'controlcenter');
const siblingBar = P.canShowTooltip(s, barWin);
const siblingDock = P.canShowTooltip(s, dockWin);
const childInsidePopup = P.canShowTooltip(s, pop);
P.recordClosed(s, pop, false, 3000);
const afterCloseBar = P.canShowTooltip(s, barWin);
console.log(JSON.stringify({
    beforeOpenBar,
    siblingBar,
    siblingDock,
    childInsidePopup,
    afterCloseBar,
}));
""")
        self.assertTrue(out["beforeOpenBar"])
        self.assertFalse(out["siblingBar"])
        self.assertFalse(out["siblingDock"])
        self.assertTrue(out["childInsidePopup"])
        self.assertTrue(out["afterCloseBar"])


class TestPopupDismissalContracts(unittest.TestCase):
    def test_01_anchored_popup_uses_native_grab_and_no_fullscreen_blocker(self):
        src = read("components/AnchoredPopup.qml")
        self.assertIn("grabFocus: true", src)
        self.assertIn("PopupService.registerOpen", src)
        self.assertIn("PopupService.registerClosed", src)
        self.assertIn("Keys.onEscapePressed: root.close()", src)
        # Must not introduce an invisible full-screen PanelWindow input blocker
        self.assertNotIn("PanelWindow", src)

    def test_02_tooltip_respects_active_popup_grab(self):
        src = read("components/Tooltip.qml")
        self.assertIn("PopupService.canShowTooltip(root.parentWindow)", src)
        self.assertIn("grabFocus: false", src)

    def test_03_all_bar_and_dock_triggers_route_through_popup_service(self):
        for rel in (
            "modules/bar/AudioModule.qml",
            "modules/bar/BrightnessModule.qml",
            "modules/bar/MediaModule.qml",
            "modules/bar/ControlCenterButton.qml",
            "modules/bar/PowerButton.qml",
            "modules/bar/TrayModule.qml",
            "modules/dock/DockItem.qml",
        ):
            self.assertIn("PopupService.toggle(", read(rel), rel)
        # Tray overflow now exposes popupOpen for Bar exclusivity tracking
        self.assertIn("property alias popupOpen: root.overflowOpen", read("modules/bar/TrayModule.qml"))
        # PowerButton hides its tooltip while popupOpen is true
        self.assertIn('tooltip: root.popupOpen ? "" : I18n.tr("bar.powerTooltip")', read("modules/bar/PowerButton.qml"))
        self.assertIn('"bar.powerTooltip": "Power / Session"', read("services/i18n/translations/en.js"))
        # DockItem closes stackOpen as well when another dock item takes popup ownership
        dock_item = read("modules/dock/DockItem.qml")
        idx = dock_item.index("function onActivePopupItemChanged()")
        block = dock_item[idx:idx + 260]
        self.assertIn("root.stackOpen = false;", block)

    def test_04_qmllint_clean(self):
        files = [
            "services/core/PopupService.qml",
            "components/AnchoredPopup.qml",
            "components/Tooltip.qml",
            "modules/bar/AudioModule.qml",
            "modules/bar/BrightnessModule.qml",
            "modules/bar/MediaModule.qml",
            "modules/bar/ControlCenterButton.qml",
            "modules/bar/PowerButton.qml",
            "modules/bar/TrayModule.qml",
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
