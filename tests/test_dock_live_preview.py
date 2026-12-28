#!/usr/bin/env python3
"""
Native KDE Dock Live Window Preview verification suite.

SAFE / COLOSSEUM-COMPLIANT:
- Default `python3 -m unittest tests.test_dock_live_preview` runs strictly
  non-GUI tests: pure JS policy tests via Node.js `vm`, static QML contracts,
  and Qt5/Qt6 qmllint verification.
- Isolated offscreen QML runtime lifecycle tests (`TestLivePreviewOffscreenRuntime`)
  are strictly gated behind `QS_KDE_OFFSCREEN_TESTS=1` via `tests/qs_test_env.py`
  (private empty-servicedir D-Bus, `QT_QPA_PLATFORM=offscreen`, private HOME/XDG,
  zero touch to the host desktop).
- Does NOT claim live physical compositor pixel rendering (which requires an
  authorized interactive KDE Plasma 6.8+ daily-drive session).
"""

import json
import os
import subprocess
import tempfile
import unittest

from tests.qs_test_env import (
    isolated_probe_env,
    isolated_probe_workspace,
    require_offscreen_tests,
    require_wayland_rig_tests,
    run_isolated_probe,
)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POLICY_JS = os.path.join(REPO, "modules/dock/LivePreviewPolicy.js")


def read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as f:
        return f.read()


NODE_HARNESS = r"""
const fs = require("fs");
const vm = require("vm");

const src = fs.readFileSync(process.argv[1], "utf8").replace(/^\.pragma.*$/m, "");
const ctx = {};
vm.createContext(ctx);
vm.runInContext(src, ctx);

const req = JSON.parse(process.argv[2]);
if (req.script) {
    const out = vm.runInContext(req.script, ctx);
    console.log(JSON.stringify(out));
} else {
    const fn = ctx[req.fn];
    if (typeof fn !== "function") {
        throw new Error("Missing exported function: " + req.fn);
    }
    const result = fn.apply(null, req.args || []);
    console.log(JSON.stringify(result));
}
"""


def call_js(fn, *args):
    proc = subprocess.run(
        ["node", "-e", NODE_HARNESS, POLICY_JS, json.dumps({"fn": fn, "args": list(args)})],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node failed for {fn}: {proc.stderr}")
    return json.loads(proc.stdout)


def run_js_script(script):
    proc = subprocess.run(
        ["node", "-e", NODE_HARNESS, POLICY_JS, json.dumps({"script": script})],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node script failed: {proc.stderr}")
    return json.loads(proc.stdout)


UUID_1 = "11111111-2222-4333-8444-555555555551"
UUID_2 = "11111111-2222-4333-8444-555555555552"
UUID_3 = "11111111-2222-4333-8444-555555555553"
UUID_4 = "11111111-2222-4333-8444-555555555554"
UUID_5 = "11111111-2222-4333-8444-555555555555"
UUID_6 = "11111111-2222-4333-8444-555555555556"
UUID_7 = "11111111-2222-4333-8444-555555555557"
UUID_8 = "11111111-2222-4333-8444-555555555558"
UUID_9 = "11111111-2222-4333-8444-555555555559"
UUID_10 = "11111111-2222-4333-8444-55555555555a"


class TestLivePreviewPolicy(unittest.TestCase):
    def test_01_canonical_uuid_normalization_and_no_title_identity(self):
        self.assertEqual(call_js("canonicalWindowUuid", UUID_1), UUID_1)
        self.assertEqual(call_js("canonicalWindowUuid", "{" + UUID_1.upper() + "}"), UUID_1)
        self.assertEqual(call_js("canonicalWindowUuid", "0_{" + UUID_1 + "}"), UUID_1)
        self.assertEqual(call_js("canonicalWindowUuid", "  0_{" + UUID_1.upper() + "}  "), UUID_1)
        self.assertEqual(call_js("formatKWinScreencastUuid", "0_{" + UUID_2.upper() + "}"), UUID_2)

        # Window titles and malformed IDs MUST NEVER be accepted as identities.
        for bad in ("", "   ", None, "Mozilla Firefox", "konsole - bash", "0_firefox", "12345", UUID_1[:-2]):
            self.assertEqual(call_js("canonicalWindowUuid", bad), "", f"Unexpectedly accepted {bad!r}")

    def test_02_max_streams_clamping(self):
        self.assertEqual(call_js("clampMaxStreams", None), 6)
        self.assertEqual(call_js("clampMaxStreams", ""), 6)
        self.assertEqual(call_js("clampMaxStreams", True), 6)
        self.assertEqual(call_js("clampMaxStreams", False), 6)
        self.assertEqual(call_js("clampMaxStreams", "not-a-number"), 6)
        self.assertEqual(call_js("clampMaxStreams", 0), 1)
        self.assertEqual(call_js("clampMaxStreams", -10), 1)
        self.assertEqual(call_js("clampMaxStreams", 1), 1)
        self.assertEqual(call_js("clampMaxStreams", 4.9), 4)
        self.assertEqual(call_js("clampMaxStreams", 12), 12)
        self.assertEqual(call_js("clampMaxStreams", 99), 12)

    def test_03_capability_matrix(self):
        base = {
            "enabled": True,
            "isLiveKWinSession": True,
            "isWayland": True,
            "waylandDisplay": "wayland-1",
            "sessionType": "wayland",
            "sandboxed": False,
            "modulesAvailable": True,
            "rhiBackend": "",
            "quickBackend": "",
            "graphicsApi": "opengl",
        }

        cap = call_js("evaluateCapability", base)
        self.assertTrue(cap["supported"])
        self.assertTrue(cap["allowDmaBuf"])
        self.assertEqual(cap["mode"], "dmabuf")
        self.assertEqual(cap["reason"], "kwin-pipewire-dmabuf")

        # Vulkan RHI via env OR runtime GraphicsInfo.api must disable DMA-BUF.
        for vk_override in ({"rhiBackend": "Vulkan", "graphicsApi": ""}, {"graphicsApi": "vulkan"}):
            vk = call_js("evaluateCapability", {**base, **vk_override})
            self.assertTrue(vk["supported"])
            self.assertFalse(vk["allowDmaBuf"])
            self.assertEqual(vk["mode"], "memfd")
            self.assertEqual(vk["reason"], "vulkan-rhi-memfd-fallback")

        unsupported_cases = [
            ({"enabled": False}, "disabled-by-config"),
            ({"isLiveKWinSession": False}, "not-live-kwin"),
            ({"sessionType": "x11"}, "x11-unsupported"),
            ({"isWayland": False, "sessionType": ""}, "wayland-required"),
            ({"waylandDisplay": ""}, "wayland-display-missing"),
            ({"sandboxed": True}, "sandboxed-client-blocked"),
            ({"modulesAvailable": False}, "native-qml-modules-unavailable"),
            ({"quickBackend": "software"}, "software-scenegraph"),
            ({"quickBackend": "softwarecontext"}, "software-scenegraph"),
            ({"graphicsApi": "software"}, "software-scenegraph"),
            ({"graphicsApi": "null"}, "software-scenegraph"),
        ]
        for overrides, expected_reason in unsupported_cases:
            res = call_js("evaluateCapability", {**base, **overrides})
            self.assertFalse(res["supported"], f"Expected unsupported for {overrides}")
            self.assertFalse(res["allowDmaBuf"])
            self.assertEqual(res["mode"], "fallback")
            self.assertEqual(res["reason"], expected_reason)

    def test_04_lazy_lifecycle_zero_streams_until_open_and_settled(self):
        wins = [{"id": f"0_{{{UUID_1}}}"}, {"id": f"0_{{{UUID_2}}}"}]

        # Popup closed -> zero streams.
        closed = call_js("planActiveStreams", wins, {
            "enabled": True, "popupVisible": False, "settled": True, "generation": 1, "maxStreams": 6,
        })
        self.assertEqual(closed["activeUuids"], [])
        self.assertEqual(closed["slotsByUuid"], {})

        # Popup open but still inside hover/open debounce settle window -> zero streams.
        unsettled = call_js("planActiveStreams", wins, {
            "enabled": True, "popupVisible": True, "settled": False, "generation": 2, "maxStreams": 6,
        })
        self.assertEqual(unsettled["activeUuids"], [])

        # Disabled -> zero streams.
        disabled = call_js("planActiveStreams", wins, {
            "enabled": False, "popupVisible": True, "settled": True, "generation": 3, "maxStreams": 6,
        })
        self.assertEqual(disabled["activeUuids"], [])

        # Lease revoked (e.g., another monitor's popup claimed global lease) -> zero streams.
        revoked = call_js("planActiveStreams", wins, {
            "enabled": True, "popupVisible": True, "settled": True, "hasLease": False, "generation": 3, "maxStreams": 6,
        })
        self.assertEqual(revoked["activeUuids"], [])

        # Open and settled -> individual canonical UUID streams allocated.
        active = call_js("planActiveStreams", wins, {
            "enabled": True, "popupVisible": True, "settled": True, "hasLease": True, "generation": 4, "maxStreams": 6,
        })
        self.assertEqual(active["activeUuids"], [UUID_1, UUID_2])
        self.assertEqual(active["slotsByUuid"][UUID_1]["generation"], 4)
        self.assertEqual(active["slotsByUuid"][UUID_2]["index"], 1)

    def test_05_dedup_invalid_rejection_and_unique_delegate_ownership(self):
        wins = [
            {"id": "{" + UUID_1.upper() + "}"},
            {"id": "0_{" + UUID_1 + "}"},  # duplicate canonical UUID
            {"id": "Firefox — Home"},       # non-UUID title -> rejected
            {"id": UUID_2},
        ]
        plan = call_js("planActiveStreams", wins, {
            "enabled": True, "popupVisible": True, "settled": True, "generation": 5, "maxStreams": 6,
        })
        self.assertEqual(plan["activeUuids"], [UUID_1, UUID_2])
        self.assertEqual(plan["duplicateCount"], 1)
        self.assertEqual(plan["skippedInvalid"], 1)

        # Only delegate index 0 owns UUID_1; duplicate delegate index 1 gets null.
        self.assertIsNotNone(call_js("slotForDelegate", plan, 0, "{" + UUID_1.upper() + "}"))
        self.assertIsNone(call_js("slotForDelegate", plan, 1, "0_{" + UUID_1 + "}"))
        self.assertIsNone(call_js("slotForDelegate", plan, 2, "Firefox — Home"))
        self.assertIsNotNone(call_js("slotForDelegate", plan, 3, UUID_2))

    def test_06_concurrency_cap_and_hovered_window_priority(self):
        uuids = [UUID_1, UUID_2, UUID_3, UUID_4, UUID_5, UUID_6, UUID_7, UUID_8]
        wins = [{"id": f"0_{{{u}}}"} for u in uuids]

        capped = call_js("planActiveStreams", wins, {
            "enabled": True, "popupVisible": True, "settled": True, "generation": 7, "maxStreams": 4,
        })
        self.assertEqual(len(capped["activeUuids"]), 4)
        self.assertEqual(capped["activeUuids"], [UUID_1, UUID_2, UUID_3, UUID_4])
        self.assertEqual(capped["cappedCount"], 4)

        # Hovering window #7 promotes it into the bounded 4-stream budget.
        hovered = call_js("planActiveStreams", wins, {
            "enabled": True,
            "popupVisible": True,
            "settled": True,
            "generation": 7,
            "maxStreams": 4,
            "hoveredUuid": "0_{" + UUID_7.upper() + "}",
        })
        self.assertEqual(len(hovered["activeUuids"]), 4)
        self.assertIn(UUID_7, hovered["activeUuids"])
        self.assertEqual(hovered["cappedCount"], 4)
        self.assertIsNotNone(call_js("slotForDelegate", hovered, 6, UUID_7))

    def test_07_destroyed_window_removal_and_minimized_state(self):
        wins = [{"id": UUID_1}, {"id": UUID_2}, {"id": UUID_3}]
        states = {UUID_2: {"minimized": True}}
        before = call_js("planActiveStreams", wins, {
            "enabled": True, "popupVisible": True, "settled": True, "generation": 9,
            "maxStreams": 6, "windowStates": states,
        })
        self.assertTrue(before["slotsByUuid"][UUID_2]["minimized"])
        self.assertFalse(before["slotsByUuid"][UUID_1]["minimized"])

        # Window 2 destroyed/closed -> dropped immediately on reconciliation.
        after = call_js("planActiveStreams", [{"id": UUID_1}, {"id": UUID_3}], {
            "enabled": True, "popupVisible": True, "settled": True, "generation": 9,
            "maxStreams": 6, "windowStates": states,
        })
        self.assertNotIn(UUID_2, after["activeUuids"])
        self.assertNotIn(UUID_2, after["slotsByUuid"])
        self.assertEqual(after["activeUuids"], [UUID_1, UUID_3])

    def test_08_stale_generation_and_recycled_uuid_callback_guard(self):
        self.assertTrue(call_js("acceptCallback", 3, 3, "0_{" + UUID_1.upper() + "}", UUID_1))
        self.assertFalse(call_js("acceptCallback", 2, 3, UUID_1, UUID_1))
        self.assertFalse(call_js("acceptCallback", 3, 3, UUID_1, UUID_2))
        self.assertFalse(call_js("acceptCallback", 3, 3, "", UUID_1))
        self.assertFalse(call_js("acceptCallback", "3", 3, UUID_1, UUID_1))

    def test_09_honest_slot_state_never_fakes_live_preview(self):
        live_input = {
            "capabilitySupported": True,
            "settled": True,
            "slotAllocated": True,
            "offscreen": False,
            "streamRequested": True,
            "nodeId": 77,
            "ready": True,
            "streamState": 4,  # StreamState.Streaming
            "streamClosed": False,
            "streamWidth": 1280,
            "streamHeight": 720,
            "timedOut": False,
            "failed": False,
            "generationMatches": True,
        }
        self.assertEqual(call_js("resolveSlotState", live_input), "live")
        self.assertEqual(call_js("fallbackLabelForState", "live", False), "")

        # Every non-live condition MUST NOT claim "live".
        non_live_cases = [
            ({**live_input, "ready": False}, "connecting"),
            ({**live_input, "streamWidth": 0, "streamHeight": 720}, "connecting"),
            ({**live_input, "streamWidth": 1280, "streamHeight": 0}, "connecting"),
            ({**live_input, "nodeId": 0}, "connecting"),
            ({**live_input, "streamState": 3, "hadLiveFrame": True}, "fallback-stale"),     # Paused after live frame
            ({**live_input, "streamState": 3, "ready": False, "hadLiveFrame": False}, "connecting"),  # Initial PipeWire link negotiation
            ({**live_input, "streamState": 0}, "fallback-unavailable"),  # Error
            ({**live_input, "streamState": 2}, "connecting"),            # Connecting
            ({**live_input, "streamClosed": True}, "fallback-unavailable"),
            ({**live_input, "timedOut": True}, "fallback-unavailable"),
            ({**live_input, "failed": True}, "fallback-unavailable"),
            ({**live_input, "settled": False, "slotAllocated": False}, "idle"),
            ({**live_input, "slotAllocated": False, "offscreen": True}, "idle"),
            ({**live_input, "slotAllocated": False, "offscreen": False}, "fallback-capped"),
            ({**live_input, "capabilitySupported": False}, "fallback-unsupported"),
            ({**live_input, "generationMatches": False}, "stale"),
        ]
        for payload, expected in non_live_cases:
            state = call_js("resolveSlotState", payload)
            self.assertNotEqual(state, "live", f"Falsely reported live for {payload}")
            self.assertEqual(state, expected)

        self.assertEqual(call_js("fallbackLabelForState", "fallback-stale", True), "Minimized (paused)")
        self.assertEqual(call_js("fallbackLabelForState", "fallback-stale", False), "Preview paused")
        self.assertEqual(call_js("fallbackLabelForState", "fallback-unavailable", True), "Minimized window")
        self.assertEqual(call_js("fallbackLabelForState", "fallback-unavailable", False), "Preview unavailable")
        self.assertEqual(call_js("fallbackLabelForState", "fallback-capped", False), "Preview limit reached")
        self.assertEqual(call_js("fallbackLabelForState", "connecting", True), "Minimized")
        self.assertEqual(call_js("fallbackLabelForState", "idle", False), "")

    def test_10_viewport_bounding_prevents_offscreen_capture_and_follows_scroll(self):
        uuids = [UUID_1, UUID_2, UUID_3, UUID_4, UUID_5, UUID_6, UUID_7, UUID_8, UUID_9, UUID_10]
        wins = [{"id": f"0_{{{u}}}"} for u in uuids]

        # At scroll y=0 in a 460px viewport (stride 170+6=176px): rows 0, 1, 2 overlap [0, 460).
        # Even with maxStreams=6, rows 3..9 are clipped offscreen and MUST NOT capture!
        top_plan = call_js("planActiveStreams", wins, {
            "enabled": True, "popupVisible": True, "settled": True, "hasLease": True,
            "generation": 10, "maxStreams": 6,
            "viewport": {"contentY": 0, "viewportHeight": 460, "itemHeight": 170, "spacing": 6},
        })
        self.assertEqual(top_plan["activeUuids"], [UUID_1, UUID_2, UUID_3])
        self.assertEqual(top_plan["offscreenCount"], 7)
        self.assertEqual(top_plan["cappedCount"], 0)
        self.assertTrue(call_js("isDelegateOffscreen", top_plan, 3))
        self.assertFalse(call_js("isDelegateOffscreen", top_plan, 2))

        # Scrolled down to contentY=528 (row 3 starts at 3*176=528): rows 3, 4, 5 visible; 0..2 released.
        mid_plan = call_js("planActiveStreams", wins, {
            "enabled": True, "popupVisible": True, "settled": True, "hasLease": True,
            "generation": 10, "maxStreams": 6,
            "viewport": {"contentY": 528, "viewportHeight": 460, "itemHeight": 170, "spacing": 6},
        })
        self.assertEqual(mid_plan["activeUuids"], [UUID_4, UUID_5, UUID_6])
        self.assertEqual(mid_plan["offscreenCount"], 7)
        self.assertTrue(call_js("isDelegateOffscreen", mid_plan, 0))
        self.assertFalse(call_js("isDelegateOffscreen", mid_plan, 3))

        # Tight maxStreams=2 inside 3 visible rows: hovering visible row 5 prioritizes it,
        # while hovering offscreen row 0 MUST NOT pull offscreen row 0 into capture.
        cap_vis = call_js("planActiveStreams", wins, {
            "enabled": True, "popupVisible": True, "settled": True, "hasLease": True,
            "generation": 10, "maxStreams": 2, "hoveredUuid": UUID_6,
            "viewport": {"contentY": 528, "viewportHeight": 460, "itemHeight": 170, "spacing": 6},
        })
        self.assertEqual(len(cap_vis["activeUuids"]), 2)
        self.assertIn(UUID_6, cap_vis["activeUuids"])
        self.assertEqual(cap_vis["cappedCount"], 1)

        hover_offscreen = call_js("planActiveStreams", wins, {
            "enabled": True, "popupVisible": True, "settled": True, "hasLease": True,
            "generation": 10, "maxStreams": 2, "hoveredUuid": UUID_1,
            "viewport": {"contentY": 528, "viewportHeight": 460, "itemHeight": 170, "spacing": 6},
        })
        self.assertNotIn(UUID_1, hover_offscreen["activeUuids"])
        self.assertEqual(hover_offscreen["activeUuids"], [UUID_4, UUID_5])

    def test_11_global_multi_monitor_stream_lease_preemption(self):
        out = run_js_script("""
            resetStreamLeaseRegistry();
            const a = nextLeaseOwnerId();
            const b = nextLeaseOwnerId();
            let revokedA = 0;
            let revokedB = 0;
            claimStreamLease(a, function() { revokedA += 1; });
            const owner1 = activeStreamLeaseOwner();
            claimStreamLease(b, function() { revokedB += 1; });
            const owner2 = activeStreamLeaseOwner();
            const staleRelease = releaseStreamLease(a);
            const activeRelease = releaseStreamLease(b);
            const owner3 = activeStreamLeaseOwner();
            ({ a, b, revokedA, revokedB, owner1, owner2, staleRelease, activeRelease, owner3 });
        """)
        self.assertNotEqual(out["a"], out["b"])
        self.assertEqual(out["owner1"], out["a"])
        self.assertEqual(out["owner2"], out["b"])
        self.assertEqual(out["revokedA"], 1)
        self.assertEqual(out["revokedB"], 0)
        self.assertFalse(out["staleRelease"])
        self.assertTrue(out["activeRelease"])
        self.assertEqual(out["owner3"], "")

    def test_12_in_place_list_reconciliation_preserves_live_delegates(self):
        out = run_js_script(f"""
            const w1 = {{ id: "0_{{{UUID_1}}}", title: "Tab A", icon: "firefox" }};
            const w2 = {{ id: "0_{{{UUID_2}}}", title: "Tab B", icon: "firefox" }};
            const w3 = {{ id: "0_{{{UUID_3}}}", title: "Tab C", icon: "firefox" }};
            const e1 = normalizeWindowEntries([w1, w2, w3], "Firefox", "firefox");
            const k1 = e1.map(x => x.rowKey);

            // 1. Same windows, title update only -> zero remove/insert/move ops.
            const eTitle = normalizeWindowEntries([
                {{ id: "0_{{{UUID_1}}}", title: "Tab A - Updated", icon: "firefox" }}, w2, w3
            ], "Firefox", "firefox");
            const opsTitle = diffWindowEntries(k1, eTitle);

            // 2. Middle window closed -> single remove(1), survivors untouched.
            const eClose = normalizeWindowEntries([w1, w3], "Firefox", "firefox");
            const opsClose = diffWindowEntries(k1, eClose);

            // 3. Reordered [w2, w1, w3] -> move(1 -> 0), zero remove/insert.
            const eReorder = normalizeWindowEntries([w2, w1, w3], "Firefox", "firefox");
            const opsReorder = diffWindowEntries(k1, eReorder);

            // 4. Duplicate UUIDs get distinct stable rowKeys (no dropped display rows).
            const eDup = normalizeWindowEntries([w1, {{ id: "{{{UUID_1.upper()}}}", title: "Dup" }}], "Firefox", "firefox");

            ({{
                titleStructural: opsTitle.filter(o => o.op !== "update"),
                closeOps: opsClose.filter(o => o.op !== "update"),
                reorderOps: opsReorder.filter(o => o.op !== "update"),
                dupKeys: eDup.map(x => x.rowKey),
            }});
        """)
        self.assertEqual(out["titleStructural"], [])
        self.assertEqual(out["closeOps"], [{"op": "remove", "index": 1}])
        self.assertEqual(out["reorderOps"], [{"op": "move", "from": 1, "to": 0}])
        self.assertEqual(len(out["dupKeys"]), 2)
        self.assertNotEqual(out["dupKeys"][0], out["dupKeys"][1])

    def test_13_capability_descriptions_and_keyboard_scroll_clamping(self):
        # Every capability reason must produce a non-empty truthful summary.
        for reason, expected_tone in (
            ("disabled-by-config", "muted"),
            ("kwin-pipewire-dmabuf", "ok"),
            ("vulkan-rhi-memfd-fallback", "warn"),
            ("native-qml-modules-unavailable", "warn"),
            ("sandboxed-client-blocked", "warn"),
            ("x11-unsupported", "warn"),
            ("wayland-required", "warn"),
            ("software-scenegraph", "warn"),
            ("not-live-kwin", "warn"),
        ):
            desc = call_js("describeCapability", {"reason": reason})
            self.assertEqual(desc["tone"], expected_tone, reason)
            self.assertTrue(len(desc["summary"]) > 15, reason)
            if expected_tone == "warn" and reason != "vulkan-rhi-memfd-fallback":
                self.assertIn("Unavailable", desc["summary"])

        # Keyboard scroll-into-view clamping math.
        # Viewport 460px, content 1408px (8 rows * 176px):
        self.assertEqual(call_js("ensureRowVisibleContentY", 0, 460, 1408, 0, 170), 0)
        self.assertEqual(call_js("ensureRowVisibleContentY", 0, 460, 1408, 176, 170), 0)
        # Row 4 at y=704..874 is below [0, 460] -> scrolls to 874 - 460 = 414.
        self.assertEqual(call_js("ensureRowVisibleContentY", 0, 460, 1408, 704, 170), 414)
        # Row 1 at y=176..346 when scrolled to 528 -> scrolls up to 176.
        self.assertEqual(call_js("ensureRowVisibleContentY", 528, 460, 1408, 176, 170), 176)
        # Non-scrollable content (content <= viewport) always stays 0.
        self.assertEqual(call_js("ensureRowVisibleContentY", 50, 460, 340, 176, 170), 0)


class TestLivePreviewStaticContracts(unittest.TestCase):
    def test_01_qmllint_passes_cleanly(self):
        targets = [
            "modules/dock/NativePipeWireStreamHost.qml",
            "modules/dock/WindowPreviewSurface.qml",
            "modules/dock/WindowChooserPopup.qml",
            "services/config/ConfigService.qml",
        ]
        res = subprocess.run(["qmllint", *targets], cwd=REPO, capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 0, f"qmllint failed:\n{res.stderr}\n{res.stdout}")

        qt6_lint = "/usr/lib/qt6/bin/qmllint"
        if os.path.isfile(qt6_lint):
            for qml_target in (
                "modules/dock/NativePipeWireStreamHost.qml",
                "modules/dock/WindowPreviewSurface.qml",
                "modules/dock/WindowChooserPopup.qml",
            ):
                res6 = subprocess.run(
                    [qt6_lint, "-I", "/usr/lib/qt6/qml", "-I", ".", qml_target],
                    cwd=REPO,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(res6.returncode, 0, f"Qt6 qmllint failed on {qml_target}:\n{res6.stderr}\n{res6.stdout}")
                self.assertNotIn("[missing-property]", res6.stdout + res6.stderr,
                                 f"Qt6 qmllint [missing-property] on {qml_target}:\n{res6.stdout}\n{res6.stderr}")

    def test_02_chooser_preserves_accessibility_and_existing_contracts(self):
        chooser = read("modules/dock/WindowChooserPopup.qml")
        surface = read("modules/dock/WindowPreviewSurface.qml")
        host = read("modules/dock/NativePipeWireStreamHost.qml")

        # Existing keyboard/accessibility contract from tests/test_dock_keyboard.py
        self.assertEqual(chooser.count("Accessible.role: Accessible.MenuItem"), 3)
        self.assertEqual(chooser.count("MouseArea {"), 3)
        self.assertEqual(surface.count("MouseArea {"), 0)
        self.assertEqual(host.count("MouseArea {"), 0)

        # Existing blitz & window-filter contracts
        self.assertIn("Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }", chooser)
        self.assertIn("getFilteredWindowsForApp", chooser)
        self.assertIn("WindowService.activateWindow(winRow.windowId)", chooser)
        self.assertIn("WindowService.closeWindow(winRow.windowId)", chooser)

        # Graceful degradation: KDE PipeWire/TaskManager imports isolated to dynamic host only.
        for non_host in (chooser, surface):
            self.assertNotIn("import org.kde.taskmanager", non_host)
            self.assertNotIn("import org.kde.pipewire", non_host)
        self.assertIn('Qt.createComponent(Qt.resolvedUrl("NativePipeWireStreamHost.qml")', chooser)
        self.assertIn("teardownPreviewStreams", chooser)
        self.assertIn("Component.onDestruction", chooser)
        self.assertIn("previewSettleTimer", chooser)
        self.assertIn("claimStreamLease", chooser)
        self.assertIn("releaseStreamLease", chooser)
        self.assertIn("syncWindowListModel", chooser)
        self.assertIn("GraphicsInfo.api", chooser)

    def test_03_native_host_and_surface_prevent_known_blank_frame_traps(self):
        host = read("modules/dock/NativePipeWireStreamHost.qml")
        surface = read("modules/dock/WindowPreviewSurface.qml")

        # Fixes 9f2e161 + production audit lifecycle traps:
        # 1. Inner Loader gated on scRequest.nodeId > 0 & !streamClosed destroys PipeWireSourceItem on closed.
        self.assertIn("scRequest.nodeId > 0 && !root._streamClosed", host)
        self.assertIn("readonly property bool streamClosed:", host)
        # 2. serialStreamComponent binds BOTH nodeId and objectSerial so componentComplete() refreshes.
        serial_block = host.split("id: serialStreamComponent", 1)[1].split("id: nodeIdStreamComponent", 1)[0]
        self.assertIn("nodeId: scRequest.nodeId", serial_block)
        self.assertIn("objectSerial: scRequest.objectSerial", serial_block)
        self.assertIn("allowDmaBuf: root.allowDmaBuf", serial_block)
        self.assertIn("smooth: true", serial_block)
        # 3. Scoped StreamState.Streaming + Error + positive dimensions requirement for ready.
        self.assertIn("StreamState.Streaming", host)
        self.assertIn("StreamState.Error", host)
        self.assertIn("streamSize.width > 0", host)
        self.assertIn("streamSize.height > 0", host)

        # 4. Scene-graph updatePaintNode() safety: Loader stays visible while active, covered by curtain.
        loader_block = surface.split("id: streamHostLoader", 1)[1].split("id: fallbackCurtain", 1)[0]
        self.assertNotIn("visible: root.isLive", loader_block)
        self.assertNotIn("opacity: root.isLive", loader_block)
        self.assertIn("frameTimeoutTimer", surface)
        self.assertIn("acceptCallback", surface)
        self.assertIn("onHostClosedChanged", surface)

    def test_04_no_forbidden_polling_screenshots_or_daemons(self):
        for rel in (
            "modules/dock/LivePreviewPolicy.js",
            "modules/dock/NativePipeWireStreamHost.qml",
            "modules/dock/WindowPreviewSurface.qml",
            "modules/dock/WindowChooserPopup.qml",
        ):
            text = read(rel)
            for forbidden in (
                "ScreencopyView",
                "WindowThumbnailItem",
                "spectacle",
                "grim",
                "scrot",
                "Process {",
                "repeat: true",
                "dbus-run-session",
            ):
                self.assertNotIn(forbidden, text, f"Forbidden construct {forbidden!r} found in {rel}")

    def test_05_config_and_qmldir_contracts(self):
        cfg = read("services/config/ConfigService.qml")
        self.assertIn("property bool dockLivePreviews: true", cfg)
        self.assertIn("property int dockLivePreviewMaxStreams: 6", cfg)
        self.assertIn('"livePreviews": root.dockLivePreviews', cfg)
        self.assertIn('"livePreviewMaxStreams": root.dockLivePreviewMaxStreams', cfg)
        self.assertIn("function setDockLivePreviews(", cfg)
        self.assertIn("function setDockLivePreviewMaxStreams(", cfg)
        self.assertIn("function resetDockLivePreviewDefaults(", cfg)

        qmldir = read("modules/dock/qmldir")
        self.assertIn("WindowPreviewSurface 1.0 WindowPreviewSurface.qml", qmldir)
        self.assertNotIn("NativePipeWireStreamHost", qmldir)

    def test_06_settings_ui_exposes_live_preview_controls_safely(self):
        settings_win = read("modules/settings/SettingsWindow.qml")
        dock_page = read("modules/settings/DockPage.qml")
        slider_row = read("modules/settings/SettingsSliderRow.qml")
        combined = settings_win + "\n" + dock_page
        self.assertIn("ConfigService.setDockLivePreviews(!ConfigService.dockLivePreviews)", dock_page)
        self.assertIn("ConfigService.setDockLivePreviewMaxStreams(Math.round(val))", dock_page)
        self.assertIn("ConfigService.resetDockLivePreviewDefaults()", dock_page)
        self.assertIn("LivePreviewPolicy.evaluateCapability(", settings_win)
        self.assertIn("LivePreviewPolicy.describeCapability(", settings_win)
        self.assertIn("preserveValueBinding: true", slider_row)
        # Settings window and pages must NEVER instantiate capture streams directly.
        self.assertNotIn("import org.kde.taskmanager", combined)
        self.assertNotIn("import org.kde.pipewire", combined)
        self.assertNotIn("ScreencastingRequest", combined)
        self.assertNotIn("PipeWireSourceItem", combined)
        self.assertIn("comp.destroy();", settings_win)

        # SettingsWindow and DockPage must stay clean on Qt5 qmllint too.
        res = subprocess.run(["qmllint", "modules/settings/SettingsWindow.qml", "modules/settings/DockPage.qml"], cwd=REPO, capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 0, f"SettingsWindow/DockPage qmllint failed:\n{res.stderr}")


OFFSCREEN_LIFECYCLE_HARNESS = r"""import QtQuick
import Quickshell
import "./services"
import "./modules/dock"
import "./modules/dock/LivePreviewPolicy.js" as Policy

ShellRoot {
    id: harness

    property int createdHosts: 0
    property int liveHosts: 0
    property var hostByUuid: ({})

    // Synthetic stream host exercising WindowPreviewSurface + WindowChooserPopup
    // with the exact property surface of NativePipeWireStreamHost.qml, without
    // touching the host compositor or PipeWire daemon.
    Component {
        id: mockHostComp
        Item {
            id: mh
            property string windowUuid: ""
            property bool active: false
            property bool allowDmaBuf: true
            property int nodeId: 0
            property size streamSize: Qt.size(0, 0)
            property bool usingDmaBuf: allowDmaBuf
            property int streamState: Policy.STREAM_STATE_UNCONNECTED
            property bool hasError: false
            property bool streamClosed: false
            property bool hadLiveFrame: false
            property bool ready: false

            function emitLiveFrame(nid, w, h) {
                mh.nodeId = nid;
                mh.streamSize = Qt.size(w, h);
                mh.streamState = Policy.STREAM_STATE_STREAMING;
                mh.hadLiveFrame = true;
                mh.ready = true;
            }
            function emitPaused() {
                mh.streamState = Policy.STREAM_STATE_PAUSED;
                mh.ready = false;
            }
            function emitClosed() {
                mh.nodeId = 0;
                mh.ready = false;
                mh.streamState = Policy.STREAM_STATE_UNCONNECTED;
                mh.streamClosed = true;
            }
            function emitError() {
                mh.streamState = Policy.STREAM_STATE_ERROR;
                mh.ready = false;
                mh.hasError = true;
            }

            onWindowUuidChanged: {
                if (windowUuid.length > 0) harness.hostByUuid[windowUuid] = mh;
            }
            Component.onCompleted: {
                harness.createdHosts += 1;
                harness.liveHosts += 1;
                if (windowUuid.length > 0) harness.hostByUuid[windowUuid] = mh;
            }
            Component.onDestruction: {
                harness.liveHosts -= 1;
                if (harness.hostByUuid[windowUuid] === mh) {
                    delete harness.hostByUuid[windowUuid];
                }
            }
        }
    }

    // 1. Direct WindowPreviewSurface lifecycle probe
    WindowPreviewSurface {
        id: surf
        width: 260
        height: 124
        windowUuid: "0_{11111111-2222-4333-8444-555555555551}"
        active: false
        generation: 1
        capabilitySupported: true
        allowDmaBuf: true
        settled: false
        slotAllocated: false
        minimized: false
        nativeHostComponent: mockHostComp
    }

    // 2. ConfigService + multi-monitor lease + ListModel reconciliation probe
    Item { id: dummyAnchor; width: 40; height: 40 }

    Timer {
        id: runner
        interval: 20
        repeat: false
        running: true
        property int phase: 0
        property var res: ({})

        onTriggered: {
            try {
                if (phase === 0) {
                    // Closed/unsettled: 0 hosts created.
                    res.idleHosts = harness.liveHosts;
                    res.idleState = surf.previewState;

                    // Activate surface -> host instantiated, state = connecting.
                    surf.settled = true;
                    surf.slotAllocated = true;
                    surf.active = true;
                    phase = 1;
                    runner.interval = 30;
                    runner.restart();
                } else if (phase === 1) {
                    res.connectingHosts = harness.liveHosts;
                    res.connectingState = surf.previewState;
                    const h = harness.hostByUuid["11111111-2222-4333-8444-555555555551"];
                    res.hostBound = (h !== undefined && h !== null);
                    if (h) h.emitLiveFrame(42, 1280, 720);
                    phase = 2;
                    runner.interval = 20;
                    runner.restart();
                } else if (phase === 2) {
                    res.liveState = surf.previewState;
                    res.isLiveTrue = surf.isLive;

                    // Transition to minimized + Paused stream -> MUST NOT stay live.
                    surf.minimized = true;
                    const h = harness.hostByUuid["11111111-2222-4333-8444-555555555551"];
                    if (h) h.emitPaused();
                    phase = 3;
                    runner.interval = 20;
                    runner.restart();
                } else if (phase === 3) {
                    res.pausedState = surf.previewState;
                    res.pausedNotLive = !surf.isLive;
                    res.pausedLabel = surf.fallbackLabel;

                    // KWin emits closed -> host MUST tear down immediately (0 live hosts).
                    const h = harness.hostByUuid["11111111-2222-4333-8444-555555555551"];
                    if (h) h.emitClosed();
                    phase = 4;
                    runner.interval = 20;
                    runner.restart();
                } else if (phase === 4) {
                    res.afterClosedHosts = harness.liveHosts;
                    res.afterClosedState = surf.previewState;

                    // Re-open with new generation -> fresh host, then test error teardown.
                    surf.generation = 2;
                    phase = 5;
                    runner.interval = 30;
                    runner.restart();
                } else if (phase === 5) {
                    res.reopenedHosts = harness.liveHosts;
                    const h2 = harness.hostByUuid["11111111-2222-4333-8444-555555555551"];
                    if (h2) h2.emitError();
                    phase = 6;
                    runner.interval = 20;
                    runner.restart();
                } else if (phase === 6) {
                    res.afterErrorHosts = harness.liveHosts;
                    res.afterErrorState = surf.previewState;

                    // Re-open gen 3 and verify ConfigService setters + clamping + invalid guards.
                    surf.active = false;
                    ConfigService.setDockLivePreviews(false);
                    res.cfgDisabled = (ConfigService.dockLivePreviews === false);
                    ConfigService.setDockLivePreviews(true);
                    res.cfgEnabled = (ConfigService.dockLivePreviews === true);
                    ConfigService.setDockLivePreviewMaxStreams(0);
                    res.cfgClampMin = ConfigService.dockLivePreviewMaxStreams;
                    ConfigService.setDockLivePreviewMaxStreams(99);
                    res.cfgClampMax = ConfigService.dockLivePreviewMaxStreams;
                    ConfigService.setDockLivePreviewMaxStreams("");
                    res.cfgIgnoreEmpty = ConfigService.dockLivePreviewMaxStreams;
                    ConfigService.setDockLivePreviewMaxStreams(null);
                    res.cfgIgnoreNull = ConfigService.dockLivePreviewMaxStreams;
                    ConfigService.setDockLivePreviewMaxStreams(true);
                    res.cfgIgnoreBool = ConfigService.dockLivePreviewMaxStreams;
                    ConfigService.setDockLivePreviewMaxStreams(6);
                    res.cfgRestored = ConfigService.dockLivePreviewMaxStreams;

                    // Verify native KDE QML module dynamic load check cleanly reports Ready on this host.
                    const probeComp = Qt.createComponent(Qt.resolvedUrl("modules/dock/NativePipeWireStreamHost.qml"), Component.PreferSynchronous);
                    res.nativeModuleReady = (probeComp !== null && probeComp.status === Component.Ready);
                    if (probeComp) probeComp.destroy();

                    res.finalLiveHosts = harness.liveHosts;
                    console.log("LIVE_PREVIEW_OFFSCREEN_RESULT:" + JSON.stringify(res));
                    Qt.quit();
                }
            } catch (e) {
                console.log("LIVE_PREVIEW_OFFSCREEN_ERROR:" + String(e));
                Qt.quit();
            }
        }
    }
}
"""


class TestLivePreviewOffscreenRuntime(unittest.TestCase):
    """Colosseum-isolated offscreen QML runtime verification (opt-in gate)."""

    def test_01_offscreen_surface_lifecycle_and_config_runtime(self):
        require_offscreen_tests("Dock live preview offscreen QML lifecycle probe")
        with tempfile.TemporaryDirectory() as tmpdir:
            env = isolated_probe_env(tmpdir)
            workspace = isolated_probe_workspace(os.path.join(tmpdir, "ws"))
            probe_path = os.path.join(workspace, "_test_live_preview_probe.qml")
            try:
                with open(probe_path, "w", encoding="utf-8") as fh:
                    fh.write(OFFSCREEN_LIFECYCLE_HARNESS)
                proc = run_isolated_probe(probe_path, env, timeout=45)
            finally:
                if os.path.exists(probe_path):
                    os.remove(probe_path)

            combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
            if "LIVE_PREVIEW_OFFSCREEN_ERROR:" in combined:
                idx = combined.index("LIVE_PREVIEW_OFFSCREEN_ERROR:")
                self.fail(combined[idx:idx + 1200])
            marker = "LIVE_PREVIEW_OFFSCREEN_RESULT:"
            self.assertIn(marker, combined, f"Probe produced no result:\n{combined[-2000:]}")
            line = combined.split(marker, 1)[1].splitlines()[0].strip()
            r = json.loads(line)

            self.assertEqual(r["idleHosts"], 0)
            self.assertEqual(r["idleState"], "idle")
            self.assertEqual(r["connectingHosts"], 1)
            self.assertEqual(r["connectingState"], "connecting")
            self.assertTrue(r["hostBound"])
            self.assertEqual(r["liveState"], "live")
            self.assertTrue(r["isLiveTrue"])
            self.assertEqual(r["pausedState"], "fallback-stale")
            self.assertTrue(r["pausedNotLive"])
            self.assertEqual(r["pausedLabel"], "Minimized (paused)")
            # KWin closed event tears down streamHostLoader immediately (0 live hosts).
            self.assertEqual(r["afterClosedHosts"], 0)
            self.assertEqual(r["afterClosedState"], "fallback-unavailable")
            self.assertEqual(r["reopenedHosts"], 1)
            # PipeWire error tears down streamHostLoader immediately (0 live hosts).
            self.assertEqual(r["afterErrorHosts"], 0)
            self.assertEqual(r["afterErrorState"], "fallback-unavailable")
            # ConfigService persistence setters & clamping.
            self.assertTrue(r["cfgDisabled"])
            self.assertTrue(r["cfgEnabled"])
            self.assertEqual(r["cfgClampMin"], 1)
            self.assertEqual(r["cfgClampMax"], 12)
            self.assertEqual(r["cfgIgnoreEmpty"], 12)
            self.assertEqual(r["cfgIgnoreNull"], 12)
            self.assertEqual(r["cfgIgnoreBool"], 12)
            self.assertEqual(r["cfgRestored"], 6)
            # Native KDE modules compile cleanly via Qt.createComponent on host Qt6.
            self.assertTrue(r["nativeModuleReady"])
            self.assertEqual(r["finalLiveHosts"], 0)

    def test_02_offscreen_chooser_popup_reconciliation_viewport_and_lease(self):
        require_offscreen_tests("WindowChooserPopup offscreen viewport/reconciliation/lease probe")
        harness = r"""import QtQuick
import Quickshell
import "./services"
import "./modules/dock"
import "./modules/dock/LivePreviewPolicy.js" as Policy

ShellRoot {
    id: rootHarness

    property int totalHostCreates: 0
    property int liveHostCount: 0
    property var activeUuidsMap: ({})

    Component {
        id: mockHostComp
        Item {
            id: mh
            property string windowUuid: ""
            property bool active: false
            property bool allowDmaBuf: true
            property int nodeId: 100
            property size streamSize: Qt.size(1280, 720)
            property bool usingDmaBuf: true
            property int streamState: Policy.STREAM_STATE_STREAMING
            property bool hasError: false
            property bool streamClosed: false
            property bool ready: active && windowUuid.length > 0

            Component.onCompleted: {
                rootHarness.totalHostCreates += 1;
                rootHarness.liveHostCount += 1;
            }
            onWindowUuidChanged: {
                if (windowUuid.length > 0) rootHarness.activeUuidsMap[windowUuid] = (rootHarness.activeUuidsMap[windowUuid] || 0) + 1;
            }
            Component.onDestruction: {
                rootHarness.liveHostCount -= 1;
                if (windowUuid.length > 0 && rootHarness.activeUuidsMap[windowUuid]) {
                    rootHarness.activeUuidsMap[windowUuid] -= 1;
                    if (rootHarness.activeUuidsMap[windowUuid] <= 0) delete rootHarness.activeUuidsMap[windowUuid];
                }
            }
        }
    }

    FloatingWindow {
        id: fakeWin
        implicitWidth: 1536
        implicitHeight: 864
        visible: true
        Item { id: anchorA; x: 100; y: 800; width: 48; height: 48 }
        Item { id: anchorB; x: 200; y: 800; width: 48; height: 48 }
    }

    WindowChooserPopup {
        id: popupA
        parentWindow: fakeWin
        anchorItem: anchorA
        edge: "bottom"
        appId: "firefox"
        visible: false
        // Inject mock host + bypass host-session gate in offscreen test only.
        _nativeModulesProbed: true
        _nativeModulesAvailable: true
        _nativeHostComponent: mockHostComp
    }

    WindowChooserPopup {
        id: popupB
        parentWindow: fakeWin
        anchorItem: anchorB
        edge: "bottom"
        appId: "firefox"
        visible: false
        _nativeModulesProbed: true
        _nativeModulesAvailable: true
        _nativeHostComponent: mockHostComp
    }

    function activeList() {
        return Object.keys(rootHarness.activeUuidsMap).sort();
    }

    function findFlickable(item) {
        if (!item) return null;
        if (item.contentY !== undefined && item.contentHeight !== undefined && item.boundsBehavior !== undefined) return item;
        const kids = item.children || [];
        for (let i = 0; i < kids.length; i++) {
            const found = findFlickable(kids[i]);
            if (found) return found;
        }
        return null;
    }

    Timer {
        id: stepTimer
        interval: 30
        repeat: false
        running: true
        property int phase: 0
        property int createsAfterSettle: 0
        property var res: ({})

        onTriggered: {
            try {
                if (phase === 0) {
                    // Seed 8 synthetic Firefox windows with canonical KWin UUIDs.
                    ApplicationService.applications = [
                        { id: "org.mozilla.firefox", name: "Firefox", icon: "firefox", aliases: ["org.mozilla.firefox", "firefox"] }
                    ];
                    ApplicationService.loading = false;
                    WindowService.outputsOverride = ["eDP-1"];
                    WindowService.desktopsOverride = [{ id: "d1", name: "1" }];
                    const wins = [];
                    const states = {};
                    for (let i = 1; i <= 8; i++) {
                        const u = "11111111-2222-4333-8444-55555555555" + i;
                        wins.push({ id: "0_{" + u + "}", appId: "firefox", resourceClass: "firefox", title: "Window " + i, icon: "firefox" });
                        states[u] = { minimized: false, onAllDesktops: true, desktops: ["d1"], closeable: true };
                    }
                    WindowService.windows = wins;
                    WindowService.windowStates = states;
                    WindowService.windowStateRevision += 1;

                    const okCtx = {
                        isLiveKWinSession: true,
                        isWayland: true,
                        waylandDisplay: "wayland-test",
                        sessionType: "wayland",
                        sandboxed: false,
                        rhiBackend: "",
                        quickBackend: "",
                        graphicsApi: "opengl"
                    };
                    popupA.capabilityOverride = okCtx;
                    popupB.capabilityOverride = okCtx;

                    res.closedHosts = rootHarness.liveHostCount;
                    popupA.visible = true;
                    // Immediately after open (before 120ms debounce): still 0 hosts!
                    res.preSettleHosts = rootHarness.liveHostCount;
                    phase = 1;
                    stepTimer.interval = 220;
                    stepTimer.restart();
                } else if (phase === 1) {
                    // After 120ms settle: ONLY visible rows inside 460px Flickable should capture (3, not 6 or 8)!
                    res.appWinLen = popupA.appWindows.length;
                    res.popupAVis = popupA.visible;
                    res.popupALiveEn = popupA.livePreviewsEnabled;
                    res.popupASettled = popupA.previewSettled;
                    res.popupALease = popupA._hasStreamLease;
                    res.planActive = popupA.streamPlan.activeUuids;
                    res.settledHostsA = rootHarness.liveHostCount;
                    res.settledActiveUuids = rootHarness.activeList();
                    stepTimer.createsAfterSettle = rootHarness.totalHostCreates;

                    // Trigger unrelated windowStateRevision tick + title update on Window 1.
                    // In-place ListModel diff MUST NOT tear down/recreate active hosts!
                    const updated = WindowService.windows.slice();
                    updated[0] = { id: updated[0].id, appId: "firefox", resourceClass: "firefox", title: "Window 1 - New Tab", icon: "firefox" };
                    WindowService.windows = updated;
                    WindowService.windowStateRevision += 1;
                    phase = 2;
                    stepTimer.interval = 50;
                    stepTimer.restart();
                } else if (phase === 2) {
                    res.createsAfterStateTick = rootHarness.totalHostCreates;
                    res.noChurnOnStateTick = (rootHarness.totalHostCreates === stepTimer.createsAfterSettle);
                    res.hostsAfterStateTick = rootHarness.liveHostCount;

                    // Scroll viewport down to rows 3..5 (contentY = 528).
                    const flick = rootHarness.findFlickable(popupA.surface);
                    res.foundFlickable = (flick !== null);
                    if (flick) flick.contentY = 528;
                    // Immediately check scroll-churn suppression before 90ms scrollSettleTimer fires:
                    res.hostsDuringScrollBeforeSettle = rootHarness.liveHostCount;
                    res.uuidsDuringScrollBeforeSettle = rootHarness.activeList();
                    phase = 3;
                    stepTimer.interval = 140;
                    stepTimer.restart();
                } else if (phase === 3) {
                    res.scrolledHostsA = rootHarness.liveHostCount;
                    res.scrolledActiveUuids = rootHarness.activeList();

                    // Destroy Window 5 (index 4) while scrolled to rows 3..5: surviving visible hosts keep running,
                    // and Window 7 shifts cleanly into view.
                    const shrunk = WindowService.windows.filter(w => w.id.indexOf("555555555555") === -1);
                    WindowService.windows = shrunk;
                    WindowService.windowStateRevision += 1;
                    // Also verify keyboard navigation scrolls row 0 back into view cleanly.
                    const acts = popupA.keyboardActions();
                    if (acts.length > 0) popupA.setKeyboardTarget(acts[0]);
                    const flick2 = rootHarness.findFlickable(popupA.surface);
                    res.keyboardScrolledBackToTop = flick2 ? (flick2.contentY === 0) : false;

                    // Multi-monitor preemption: open popupB while popupA is still visible!
                    // popupA MUST lose lease immediately -> 0 active hosts until popupB settles.
                    popupB.visible = true;
                    res.hostsRightAfterPreempt = rootHarness.liveHostCount;
                    res.popupALostLease = !popupA._hasStreamLease;
                    res.popupBHasLease = popupB._hasStreamLease;
                    phase = 4;
                    stepTimer.interval = 220;
                    stepTimer.restart();
                } else if (phase === 4) {
                    res.hostsAfterPopupBSettle = rootHarness.liveHostCount;
                    res.popupAStreamPlanEmpty = (popupA.streamPlan.activeUuids.length === 0);

                    // Disable previews via ConfigService while open -> immediate 0 hosts.
                    ConfigService.setDockLivePreviews(false);
                    phase = 5;
                    stepTimer.interval = 40;
                    stepTimer.restart();
                } else if (phase === 5) {
                    res.hostsAfterDisableWhileOpen = rootHarness.liveHostCount;
                    // Re-enable via ConfigService while open -> schedules activation and restores hosts!
                    ConfigService.setDockLivePreviews(true);
                    phase = 6;
                    stepTimer.interval = 220;
                    stepTimer.restart();
                } else if (phase === 6) {
                    res.hostsAfterReenableWhileOpen = rootHarness.liveHostCount;
                    popupA.close();
                    popupB.close();
                    phase = 7;
                    stepTimer.interval = 40;
                    stepTimer.restart();
                } else if (phase === 7) {
                    res.finalHosts = rootHarness.liveHostCount;
                    res.finalLeaseOwner = Policy.activeStreamLeaseOwner();
                    console.log("CHOOSER_OFFSCREEN_RESULT:" + JSON.stringify(res));
                    Qt.quit();
                }
            } catch (e) {
                console.log("CHOOSER_OFFSCREEN_ERROR:" + String(e));
                Qt.quit();
            }
        }
    }
}
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            env = isolated_probe_env(tmpdir)
            workspace = isolated_probe_workspace(os.path.join(tmpdir, "ws"))
            probe_path = os.path.join(workspace, "_test_chooser_live_preview_probe.qml")
            try:
                with open(probe_path, "w", encoding="utf-8") as fh:
                    fh.write(harness)
                proc = run_isolated_probe(probe_path, env, timeout=45)
            finally:
                if os.path.exists(probe_path):
                    os.remove(probe_path)

            combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
            if "CHOOSER_OFFSCREEN_ERROR:" in combined:
                idx = combined.index("CHOOSER_OFFSCREEN_ERROR:")
                self.fail(combined[idx:idx + 1200])
            marker = "CHOOSER_OFFSCREEN_RESULT:"
            self.assertIn(marker, combined, f"Chooser probe produced no result:\n{combined[-2000:]}")
            line = combined.split(marker, 1)[1].splitlines()[0].strip()
            r = json.loads(line)

            self.assertEqual(r["closedHosts"], 0)
            self.assertEqual(r["preSettleHosts"], 0)
            # 460px Flickable shows 3 rows of 170+6px -> strictly 3 hosts (NOT 6 or 8!).
            self.assertEqual(r["settledHostsA"], 3)
            self.assertEqual(r["settledActiveUuids"], [UUID_1, UUID_2, UUID_3])
            # Window state revision + title change caused ZERO delegate/stream churn!
            self.assertTrue(r["noChurnOnStateTick"], f"Unexpected churn: {r}")
            self.assertEqual(r["hostsAfterStateTick"], 3)
            # Scroll-settle hysteresis suppresses intermediate churn before 90ms settle,
            # then cleanly activates rows 3..5 once settled.
            self.assertTrue(r["foundFlickable"])
            self.assertEqual(r["uuidsDuringScrollBeforeSettle"], [UUID_1, UUID_2, UUID_3])
            self.assertEqual(r["scrolledHostsA"], 3)
            self.assertEqual(r["scrolledActiveUuids"], [UUID_4, UUID_5, UUID_6])
            self.assertTrue(r["keyboardScrolledBackToTop"])
            # Multi-monitor lease preemption immediately tore down popupA's streams.
            self.assertEqual(r["hostsRightAfterPreempt"], 0)
            self.assertTrue(r["popupALostLease"])
            self.assertTrue(r["popupBHasLease"])
            self.assertEqual(r["hostsAfterPopupBSettle"], 3)
            self.assertTrue(r["popupAStreamPlanEmpty"])
            # Disabling previews while open tears down immediately; re-enabling restores streams!
            self.assertEqual(r["hostsAfterDisableWhileOpen"], 0)
            self.assertEqual(r["hostsAfterReenableWhileOpen"], 3)
            self.assertEqual(r["finalHosts"], 0)
            self.assertEqual(r["finalLeaseOwner"], "")

    def test_03_offscreen_settings_controls_and_reset_defaults(self):
        require_offscreen_tests("SettingsWindow Live Preview controls offscreen probe")
        harness = r"""import QtQuick
import Quickshell
import "./services"
import "./modules/dock/LivePreviewPolicy.js" as Policy

ShellRoot {
    id: root
    Timer {
        interval: 30
        running: true
        repeat: false
        onTriggered: {
            const res = {};
            ConfigService.setDockLivePreviews(false);
            ConfigService.setDockLivePreviewMaxStreams(10);
            res.beforeReset = [ConfigService.dockLivePreviews, ConfigService.dockLivePreviewMaxStreams];
            res.resetChanged = ConfigService.resetDockLivePreviewDefaults();
            res.afterReset = [ConfigService.dockLivePreviews, ConfigService.dockLivePreviewMaxStreams];
            res.resetIdempotent = ConfigService.resetDockLivePreviewDefaults();
            const cap = Policy.evaluateCapability({
                enabled: false, isLiveKWinSession: true, isWayland: true,
                waylandDisplay: "wayland-1", sessionType: "wayland", sandboxed: false,
                modulesAvailable: true, rhiBackend: "", quickBackend: "", graphicsApi: "opengl"
            });
            res.disabledDesc = Policy.describeCapability(cap);
            console.log("SETTINGS_LP_RESULT:" + JSON.stringify(res));
            Qt.quit();
        }
    }
}
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            env = isolated_probe_env(tmpdir)
            workspace = isolated_probe_workspace(os.path.join(tmpdir, "ws"))
            probe_path = os.path.join(workspace, "_test_settings_lp_probe.qml")
            try:
                with open(probe_path, "w", encoding="utf-8") as fh:
                    fh.write(harness)
                proc = run_isolated_probe(probe_path, env, timeout=45)
            finally:
                if os.path.exists(probe_path):
                    os.remove(probe_path)

            combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
            marker = "SETTINGS_LP_RESULT:"
            self.assertIn(marker, combined, f"Settings probe produced no result:\n{combined[-1500:]}")
            r = json.loads(combined.split(marker, 1)[1].splitlines()[0].strip())
            self.assertEqual(r["beforeReset"], [False, 10])
            self.assertTrue(r["resetChanged"])
            self.assertEqual(r["afterReset"], [True, 6])
            self.assertFalse(r["resetIdempotent"])
            self.assertEqual(r["disabledDesc"]["tone"], "muted")
            self.assertIn("0 capture streams", r["disabledDesc"]["summary"])


class TestLivePreviewWaylandRig(unittest.TestCase):
    """Opt-in nested kwin_wayland --virtual + private PipeWire tests."""

    def test_01_isolated_kwin_pipewire_lifecycle_and_budget(self):
        require_wayland_rig_tests("Nested KWin + PipeWire Live Preview capture lifecycle")
        from tests.live_preview_rig import run_rig_scenario

        data = run_rig_scenario(
            windows=4,
            max_streams=6,
            cycles=2,
            test_disable_live=True,
        )
        self.assertEqual(data["exit_code"], 0, f"Rig failed: {data}")
        probe = data["probe"]
        self.assertTrue(probe["finalClean"])
        self.assertEqual(len(probe["cycles"]), 2)
        for cyc in probe["cycles"]:
            snap = cyc["snap"]
            self.assertGreaterEqual(snap["liveCount"], 3)
            self.assertEqual(snap["liveCount"], snap["planActive"])
            self.assertEqual(snap["dmaBufCount"], snap["liveCount"])
            self.assertEqual(cyc["afterClose"]["activeRequested"], 0)
            self.assertEqual(cyc["afterClose"]["liveCount"], 0)
            self.assertEqual(cyc["afterClose"]["leaseOwner"], "")
        dis = probe["disableWhileLive"]
        self.assertEqual(dis["disabledActiveRequested"], 0)
        self.assertEqual(dis["disabledLiveCount"], 0)
        self.assertGreaterEqual(dis["reenabledLiveCount"], 3)

    def test_02_isolated_pipewire_stall_watchdog_fallback(self):
        require_wayland_rig_tests("Nested KWin PipeWire stall watchdog fallback")
        from tests.live_preview_rig import run_rig_scenario

        data = run_rig_scenario(
            windows=2,
            max_streams=6,
            cycles=1,
            simulate_stall=True,
        )
        self.assertEqual(data["exit_code"], 0, f"Stall rig failed: {data}")
        probe = data["probe"]
        self.assertTrue(probe["finalClean"])
        sf = probe["stallFallback"]
        self.assertIsNotNone(sf)
        self.assertEqual(sf["snap"]["activeRequested"], 0)
        self.assertEqual(sf["snap"]["liveCount"], 0)
        self.assertEqual(sf["snap"]["fallbackUnavailable"], 2)


if __name__ == "__main__":
    unittest.main()
