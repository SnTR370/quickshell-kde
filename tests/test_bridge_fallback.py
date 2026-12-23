#!/usr/bin/env python3
"""
P0 #9 Intellihide — bridge plugin fallback regression test.

WindowService loads services/kwin/bridge/BridgeHost.qml through a Loader and
keeps the snapshot-based sync path when the compiled plugin cannot load. This
suite verifies the three Loader outcomes in an offscreen `qml` runtime with
throwaway copies of the bridge directory (the real checkout is never
modified):

  * plugin missing (sources-only checkout, `optional plugin` qmldir)
  * plugin binary present but not loadable (wrong ABI / not a Qt plugin)
  * plugin built and loadable -> Loader.Ready

SAFE: QT_QPA_PLATFORM=offscreen, no window, no D-Bus name is taken
(BridgeHost.qml only instantiates the element; `enable()` is never called),
the live Plasma session is never touched. Skipped when the Qt6 `qml` runtime
is missing.

Run with: python3 -m unittest tests.test_bridge_fallback
"""
import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from qs_test_env import (  # noqa: E402
    isolated_probe_env,
    require_offscreen_tests,
    run_isolated_command,
)
BRIDGE_DIR = os.path.join(REPO, "services/kwin", "bridge")
QML_BIN = "/usr/lib/qt6/bin/qml" if os.path.exists("/usr/lib/qt6/bin/qml") else shutil.which("qml")

# Mirrors WindowService's Loader (source: "bridge/BridgeHost.qml") and reports
# the resulting status; exits 0 on Ready, 3 on Error, like a shell that stays
# alive either way.
HARNESS = """import QtQuick
Item {
    width: 10; height: 10
    Loader {
        id: ld
        source: "file:%s/BridgeHost.qml"
        onStatusChanged: {
            console.log("BRIDGE-CHECK:" + (status === Loader.Ready ? "READY" : "ERROR"));
            Qt.exit(status === Loader.Ready ? 0 : 3);
        }
    }
    // Loader finished before the window was shown: evaluate once more.
    Component.onCompleted: {
        if (ld.status === Loader.Ready) Qt.exit(0);
        if (ld.status === Loader.Error) Qt.exit(3);
    }
}
"""


def run_loader_check(bridge_copy_dir):
    """Run the offscreen Loader harness against a bridge directory copy.

    Returns (returncode, combined_output)."""
    require_offscreen_tests("Bridge plugin offscreen Loader check")
    if QML_BIN is None or shutil.which("dbus-run-session") is None:
        raise unittest.SkipTest("missing required tool: qml or dbus-run-session")
    with tempfile.TemporaryDirectory(prefix="qs-bridge-fallback-") as tmp:
        harness = os.path.join(tmp, "check.qml")
        with open(harness, "w") as f:
            f.write(HARNESS % bridge_copy_dir)
        env = isolated_probe_env(tmp)
        env["QT_FORCE_STDERR_LOGGING"] = "1"
        proc = run_isolated_command(
            [QML_BIN, "-platform", "offscreen", harness],
            env=env,
            timeout=30,
            cwd=tmp,
        )
        return proc.returncode, (proc.stdout or "") + "\n" + (proc.stderr or "")


def copy_bridge(tmp, with_binaries=None, garbage_plugin=False):
    """Copy the tracked bridge files into tmp; optionally add binaries."""
    dst = os.path.join(tmp, "bridge")
    os.makedirs(dst)
    for name in ("BridgeHost.qml", "qmldir", "kwineventbridge.qmltypes"):
        shutil.copy(os.path.join(BRIDGE_DIR, name), dst)
    if garbage_plugin:
        # A shared library that is not a Qt QML plugin: same failure class as
        # an ABI-incompatible or corrupt build of kwineventbridgeplugin.
        donor = os.path.join(os.path.dirname(QML_BIN), "..", "lib", "libQt6Network.so.6")
        if not os.path.exists(donor):
            donor = "/usr/lib/libQt6Network.so.6"
        shutil.copy(donor, os.path.join(dst, "libkwineventbridgeplugin.so"))
    elif with_binaries:
        for name in ("libkwineventbridgeplugin.so", "libkwineventbridge.so"):
            shutil.copy(os.path.join(BRIDGE_DIR, name), dst)
    return dst


class TestBridgePluginFallback(unittest.TestCase):

    def setUp(self):
        # Runtime-only requirements; static tests (04/05) never need them.
        if self._testMethodName.startswith(("test_01", "test_02", "test_03")):
            require_offscreen_tests("Bridge plugin offscreen Loader check")
            if QML_BIN is None or shutil.which("dbus-run-session") is None:
                self.skipTest("missing required tool: qml or dbus-run-session")

    def test_01_missing_plugin_degrades_to_loader_error(self):
        """A sources-only checkout (no built .so) must fail the Loader, not crash."""
        require_offscreen_tests("Bridge plugin offscreen Loader check")
        with tempfile.TemporaryDirectory(prefix="qs-bridge-fallback-") as tmp:
            dst = copy_bridge(tmp)
            rc, out = run_loader_check(dst)
            self.assertEqual(rc, 3, "missing plugin must surface Loader.Error:\n" + out)
            self.assertIn("BRIDGE-CHECK:ERROR", out)
            self.assertIn("not found", out)  # qmldir `optional plugin` message

    def test_02_incompatible_plugin_degrades_to_loader_error(self):
        """An unloadable binary in plugin position must fail the Loader, not crash."""
        require_offscreen_tests("Bridge plugin offscreen Loader check")
        with tempfile.TemporaryDirectory(prefix="qs-bridge-fallback-") as tmp:
            dst = copy_bridge(tmp, garbage_plugin=True)
            rc, out = run_loader_check(dst)
            self.assertEqual(rc, 3, "incompatible plugin must surface Loader.Error:\n" + out)
            self.assertIn("BRIDGE-CHECK:ERROR", out)

    def test_03_built_plugin_loads_ready(self):
        """With the locally built binaries in place the Loader must succeed."""
        require_offscreen_tests("Bridge plugin offscreen Loader check")
        if not os.path.exists(os.path.join(BRIDGE_DIR, "libkwineventbridgeplugin.so")):
            self.skipTest("bridge plugin not built in this checkout (see services/kwin/bridge/README.md)")
        with tempfile.TemporaryDirectory(prefix="qs-bridge-fallback-") as tmp:
            dst = copy_bridge(tmp, with_binaries=True)
            rc, out = run_loader_check(dst)
            self.assertEqual(rc, 0, "built plugin must load:\n" + out)
            self.assertIn("BRIDGE-CHECK:READY", out)

    def test_04_windowservice_fallback_wiring(self):
        """Static contract: the shell keeps the snapshot path on bridge failure."""
        with open(os.path.join(REPO, "services/kwin/WindowService.qml")) as f:
            src = f.read()
        # Loader error is tolerated with a warning, never fatal.
        self.assertIn("if (status === Loader.Error)", src)
        # Snapshot sync stays gated on the bridge being inactive, so it
        # resumes exactly when the bridge is unavailable.
        self.assertIn("if (!root.isLiveKWinSession || root.bridgeActive) return;", src)
        self.assertIn("if (exitCode === 0 && !root.bridgeActive", src)
        # Bridge drop repopulates state through the snapshot path (nested
        # since the 2026-12-07 reliability wave: the drop handler also
        # unproves every event-derived capability first).
        self.assertIn(
            "if (!root.bridgeActive) {", src)
        drop_at = src.index("onBridgeActiveChanged: {")
        self.assertIn("root.refreshWindowOutputs();", src[drop_at:])

    def test_05_windowservice_bridge_polling_reduction(self):
        """Static contract (P1-2 + 2026-12-06 event-driven wave).

        While the bridge is healthy the window-list scan must not run from
        the 1 s timer, and the active-window kdotool poll (one KWin script
        load/unload pair per query) must drop to the slow safety net once
        the bridge has PROVEN its native activation-event path end-to-end
        (bridgeActiveEvents turns true only on arrival of a genuine
        "active" record through the plugin; every fresh snapshot unproves
        it until the script's handshake record arrives). Without a proven
        event path the original 1 s cadence stays. The scan keeps a slow
        safety net, and bridge membership changes must trigger the
        debounced refresh.
        """
        with open(os.path.join(REPO, "services/kwin/WindowService.qml")) as f:
            src = f.read()
        # 1 s timer: window scan only without the bridge...
        self.assertIn("if (!root.bridgeActive) {\n                root.refreshWindows();", src)
        # ...and the active-window poll only without a PROVEN event path.
        self.assertIn(
            "if (!root.bridgeActive || !root.bridgeActiveEvents) {\n"
            "                root.refreshActiveWindow();", src)
        # Capability is proven by arrival, never assumed: a fresh snapshot
        # unproves both flags, only genuine records grant them, and (since the
        # AB-003 remediation) a capability record only counts inside a stream
        # whose snapshot the merge layer actually APPLIED. The rule lives in the
        # pure merge module (BridgeRecords.nextReadiness, covered by
        # tests/test_kwin_bridge_reliability.py) so QML just applies its result.
        self.assertIn("const next = BridgeRecords.nextReadiness(", src)
        self.assertIn("root.bridgeSnapshotSeen = next.snapshotSeen;", src)
        self.assertIn("root.bridgeActiveEvents = next.activeEvents;", src)
        self.assertIn("root.bridgeOutputEvents = next.outputEvents;", src)
        # Slow safety net gated on the bridge being active; it bounds active
        # reconciliation while the 1 s poll is suppressed.
        self.assertIn("id: bridgeScannerTimer", src)
        self.assertIn("running: root.bridgeActive && KWinService.isKWin && root.outputsOverride === null", src)
        self.assertIn("onTriggered: {\n            root.refreshWindows();\n            root.refreshActiveWindow();\n        }", src)
        # Debounced event-driven refresh for bridge membership changes.
        self.assertIn("id: bridgeMembershipTimer", src)
        self.assertIn("repeat: false", src)
        self.assertIn("const membership = BridgeRecords.membershipChanged(root.windowStates, payloads);", src)
        self.assertIn("bridgeMembershipTimer.restart();", src)

    def test_06_bridge_decoupled_from_intellihide(self):
        """Static contract (2026-12-06): the bridge loads for every live KWin
        session — activation and active-output events serve the dock and
        popups regardless of the Intellihide setting."""
        with open(os.path.join(REPO, "services/kwin/WindowService.qml")) as f:
            src = f.read()
        self.assertIn("active: root.isLiveKWinSession\n", src)
        self.assertNotIn("ConfigService.anyDockIntellihide", src)
        # The external-event flag is single-written from arrival proofs.
        with open(os.path.join(REPO, "services/kwin/KWinService.qml")) as f:
            ksrc = f.read()
        self.assertIn("property bool externalEventsActive: false", ksrc)
        self.assertIn("interval: root.externalEventsActive ? 30000 : 3000", ksrc)
        # Output reconciliation is gated separately: the 30 s cadence only
        # starts once a genuine "output" record arrived (externalOutputEvents).
        self.assertIn("property bool externalOutputEvents: false", ksrc)
        self.assertIn("interval: root.externalOutputEvents ? 30000 : 3000", ksrc)
        with open(os.path.join(REPO, "services/kwin/WindowService.qml")) as f:
            wsrc = f.read()
        # Desktop widening is ARRIVAL-proven (snapshot/desktop record), never
        # granted from bridge availability alone...
        self.assertIn(
            "if (res.hasSnapshot || res.desktopId) {\n"
            "            KWinService.externalEventsActive = true;\n"
            "        }", wsrc)
        self.assertNotIn("KWinService.externalEventsActive = root.bridgeActive;", wsrc)
        # ...and every stream break (desync, bridge drop) revokes it together
        # with the activation/output capability flags until fresh records
        # re-prove them.
        # Applied-snapshot gated (AB-003 remediation): the flag written here is
        # next.outputEvents, which nextReadiness() keeps false until a snapshot
        # has actually been applied, so a stray output record can no longer
        # widen this poll to 30 s over an unusable stream.
        self.assertIn("KWinService.externalOutputEvents = next.outputEvents;", wsrc)
        self.assertIn("KWinService.externalOutputEvents = false;", wsrc)
        self.assertIn("KWinService.externalEventsActive = false;", wsrc)


if __name__ == "__main__":
    unittest.main()
