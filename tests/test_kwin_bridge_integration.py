#!/usr/bin/env python3
"""
P0 #9 Intellihide — isolated KWin event bridge integration test.

Runs the real compiled bridge plugin (Loader + BridgeHost.qml, exactly as
WindowService loads it) against a resident KWin script inside a throwaway
D-Bus session with `kwin_wayland --virtual`. The harness QML mirrors
WindowService.handleBridgeBatch: every batchReceived is JSON-parsed and merged
through BridgeRecords.applyBatch, and the merged state is printed for
assertion. Covers:

  phase A: bridge start, script load, live window events (add/move/resize/
           minimize/unminimize/fullscreen/close) merged into windowStates,
           desktop switch forwarding, spoofed record rejection, clean
           script unload on exit
  phase B: harness SIGKILL leaves an orphan script loaded in KWin
  phase C: a fresh harness start cleans the orphan and unloads on exit

SAFE: private XDG_RUNTIME_DIR/XDG_CONFIG_HOME, own bus, own kwin; the live
Plasma session is never touched. Skipped when kwin_wayland, dbus-run-session,
qdbus6, kdotool, the qml binary or the built bridge plugin are missing.

Run with: python3 -m unittest tests.test_kwin_bridge_integration
"""
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from qs_test_env import (  # noqa: E402
    isolated_probe_env,
    require_wayland_rig_tests,
    run_isolated_dbus_session,
    terminate_process_group,
    unique_wayland_socket_name,
    verified_wayland_client_env,
    wait_for_wayland_socket,
)
BRIDGE_DIR = os.path.join(REPO, "services/kwin", "bridge")
TEMPLATE = os.path.join(REPO, "services/kwin", "scripts", "kwin-event-bridge.js")
RECORDS_JS = os.path.join(REPO, "services/kwin", "BridgeRecords.js")
QML_BIN = "/usr/lib/qt6/bin/qml" if os.path.exists("/usr/lib/qt6/bin/qml") else shutil.which("qml")

OBJECT_PATH = "/org/quickshell/kwinbridge"

# Driven test window: created -> moved -> resized -> minimized -> restored ->
# fullscreened -> closed, one step per 1.5 s (same cadence as .rig/e2e.sh).
WIN_QML = """import QtQuick
import QtQuick.Window
Window {
    id: win
    width: 400; height: 300; visible: true; title: "e2e-window"
    property int step: 0
    Component.onCompleted: { win.x = 100; win.y = 100; console.log("WIN-CREATED") }
    Timer {
        interval: 1500; repeat: true; running: true
        onTriggered: {
            step++;
            switch (step) {
                case 1: win.x = 50; win.y = 500; console.log("WIN-MOVE"); break;
                case 2: win.width = 900; console.log("WIN-RESIZE"); break;
                case 3: win.showMinimized(); console.log("WIN-MINIMIZE"); break;
                case 4: win.showNormal(); win.requestActivate(); console.log("WIN-RESTORE"); break;
                case 5: win.visibility = Window.FullScreen; console.log("WIN-FULLSCREEN"); break;
                case 6: console.log("WIN-CLOSE"); Qt.exit(0); break;
            }
        }
    }
}
"""

# Mirrors WindowService: Loader for bridge/BridgeHost.qml, Connections for
# batchReceived/desynchronized, BridgeRecords.applyBatch merge. Prints the
# merged state after every batch so the python side can assert on it.
def harness_qml(runtime_ms):
    return """import QtQuick
import "file:%s" as BridgeRecords

Item {
    id: root
    property var windowStates: ({})
    property var windowOutputs: ({})
    property int windowStateRevision: 0
    property string desktopId: ""

    Loader {
        id: bridgeLoader
        active: true
        source: "file:%s/BridgeHost.qml"
        onLoaded: console.log("HARNESS-START-RESULT:" +
            item.enable("%s"))
    }
    Connections {
        target: bridgeLoader.item
        function onBatchReceived(jsonArray) { root.handleBridgeBatch(jsonArray) }
        function onDesynchronized(reason) {
            console.log("DESYNC:" + reason);
            root.windowStates = {};
            root.windowOutputs = {};
        }
    }
    readonly property bool bridgeActive: bridgeLoader.item !== null
        && bridgeLoader.item.active && bridgeLoader.item.connected
    onBridgeActiveChanged: console.log("BRIDGE-ACTIVE:" + root.bridgeActive)

    function handleBridgeBatch(jsonArray) {
        let payloads;
        try { payloads = JSON.parse(jsonArray) } catch (e) { console.log("BATCH-PARSE-FAIL"); return }
        if (!Array.isArray(payloads)) return
        const res = BridgeRecords.applyBatch(root.windowStates, root.windowOutputs, payloads)
        if (!res.ok) return
        root.windowStates = res.states
        root.windowOutputs = res.outputs
        if (res.changed) root.windowStateRevision += 1
        if (res.desktopId) root.desktopId = res.desktopId
        if (typeof res.activeEvents === "boolean") console.log("CAP-ACTIVE:" + res.activeEvents)
        if (typeof res.outputEvents === "boolean") console.log("CAP-OUTPUT:" + res.outputEvents)
        if (res.activeId !== null) console.log("ACTIVE-EVT:" + res.activeId)
        if (res.outputName !== null) console.log("OUTPUT-EVT:" + res.outputName)
        console.log("MERGED:" + JSON.stringify({
            desktopId: root.desktopId, states: root.windowStates}))
    }

    Timer { interval: %d; running: true; onTriggered: { console.log("HARNESS-EXIT"); Qt.exit(0) } }
}
""" % (RECORDS_JS, BRIDGE_DIR, TEMPLATE, runtime_ms)


def wait_for(predicate, timeout_s, what):
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.2)
    raise AssertionError("timed out waiting for " + what)


def merged_states(log_text):
    """All MERGED lines of a harness log, parsed."""
    out = []
    for line in log_text.splitlines():
        if line.startswith("MERGED:") or "MERGED:" in line:
            raw = line.split("MERGED:", 1)[1].strip()
            try:
                out.append(json.loads(raw))
            except ValueError:
                pass
    return out


def run_inner(testroot):
    """Phases A/B/C inside the restricted private D-Bus session. Raises on any failure."""
    logs = os.path.join(testroot, "logs")
    scripts = os.path.join(testroot, "scripts")
    runtime = os.environ["XDG_RUNTIME_DIR"]
    config = os.environ["XDG_CONFIG_HOME"]
    for d in (logs, scripts, config):
        os.makedirs(d, exist_ok=True)
    os.makedirs(runtime, exist_ok=True)
    os.chmod(runtime, 0o700)

    template_canonical = os.path.realpath(TEMPLATE)
    plugin_hash = hashlib.sha256(template_canonical.encode()).hexdigest()[:8]
    plugin_name = "quickshell-kwineventbridge-" + plugin_hash
    # Mirrors kwinbridge.cpp: the "g" prefix is required because D-Bus name
    # elements may not begin with a digit (the hex hash sometimes does).
    bus_name = "org.quickshell.kwineventbridge.g" + plugin_hash

    with open(os.path.join(scripts, "e2ewin.qml"), "w") as f:
        f.write(WIN_QML)

    def run(cmd, **kw):
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30, **kw)

    def qdbus(*args):
        return run(["qdbus6"] + list(args))

    def script_loaded():
        r = qdbus("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.isScriptLoaded", plugin_name)
        return "true" in r.stdout.lower()

    def start_harness(logfile, runtime_ms):
        with open(os.path.join(scripts, "harness.qml"), "w") as f:
            f.write(harness_qml(runtime_ms))
        logf = open(logfile, "w")
        proc = subprocess.Popen(
            [QML_BIN, "-platform", "offscreen", os.path.join(scripts, "harness.qml")],
            stdout=logf, stderr=subprocess.STDOUT,
            env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
        return proc, logf

    sock_name = unique_wayland_socket_name("kwine2e")
    kwin_env = dict(os.environ)
    kwin_env.pop("QT_QPA_PLATFORM", None)
    kwin_env.pop("WAYLAND_DISPLAY", None)
    kwin_logf = open(os.path.join(logs, "kwin.log"), "w")
    kwin = subprocess.Popen(
        ["kwin_wayland", "--virtual", "--width", "1280", "--height", "800",
         "--no-lockscreen", "--no-global-shortcuts", "--no-kactivities",
         "--socket", sock_name],
        stdout=kwin_logf,
        stderr=subprocess.STDOUT,
        env=kwin_env,
        start_new_session=True,
    )
    harness = None
    harness_logf = None
    win = None
    win_logf = None
    try:
        wait_for_wayland_socket(runtime, sock_name, timeout=15, compositor_proc=kwin)
        wayland_client_env = verified_wayland_client_env(
            os.environ, sock_name, allow_kde_session_simulation=True
        )
        wait_for(lambda: qdbus("org.kde.KWin", "/KWin", "org.kde.KWin.activeOutputName").returncode == 0,
                 30, "kwin D-Bus availability")
        print("E2E-STEP kwin-up")

        # --- phase A: lifecycle + events + merge ---
        harness, harness_logf = start_harness(os.path.join(logs, "harnessA.log"), 14000)
        wait_for(lambda: "HARNESS-START-RESULT:true" in open(os.path.join(logs, "harnessA.log")).read(),
                 20, "harness A start")
        wait_for(script_loaded, 15, "bridge script loaded in KWin")
        print("E2E-STEP harnessA-started scriptLoaded=true")

        win_logf = open(os.path.join(logs, "e2ewin.log"), "w")
        win = subprocess.Popen(
            [QML_BIN, "-platform", "wayland", os.path.join(scripts, "e2ewin.qml")],
            stdout=win_logf,
            stderr=subprocess.STDOUT,
            env=wayland_client_env,
        )
        time.sleep(4.6)  # created, moved, resized, minimized
        # Reactivate the minimized window so its own showNormal() is honored.
        subprocess.run(
            ["bash", "-c", 'kdotool activate "$(kdotool search --name e2e-window | head -1)" || true'],
            capture_output=True, text=True, timeout=20)
        qdbus("org.kde.KWin", "/VirtualDesktopManager",
              "org.kde.KWin.VirtualDesktopManager.createDesktop", "1", "e2e-second")
        qdbus("org.kde.KWin", "/KWin", "org.kde.KWin.setCurrentDesktop", "2")
        desk2 = qdbus("org.kde.KWin", "/VirtualDesktopManager",
                      "org.kde.KWin.VirtualDesktopManager.current").stdout.strip()
        print("E2E-DESK2:" + desk2)
        time.sleep(3.2)  # restored, fullscreened, closed

        # Spoofed record from a non-KWin sender must be rejected.
        spoof = qdbus(bus_name, OBJECT_PATH, "record",
                      '{"v":1,"gen":1,"seq":1,"type":"desktop","desktop":"evil"}')
        print("E2E-SPOOF-REPLY:[" + (spoof.stdout + spoof.stderr).strip() + "]")
        assert "error:sender" in spoof.stdout + spoof.stderr, "spoofed record was not rejected"

        # The extended record types must pass the plugin's type whitelist
        # (rejected only for the wrong sender, never with error:type).
        spoof2 = qdbus(bus_name, OBJECT_PATH, "record",
                       '{"v":1,"gen":1,"seq":1,"type":"active","uuid":"aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"}')
        assert "error:type" not in spoof2.stdout + spoof2.stderr, \
            "active record type not whitelisted: " + (spoof2.stdout + spoof2.stderr)
        assert "error:sender" in spoof2.stdout + spoof2.stderr, \
            "spoofed active record was not sender-rejected"
        spoof3 = qdbus(bus_name, OBJECT_PATH, "record",
                       '{"v":1,"gen":1,"seq":1,"type":"output","name":"DP-9"}')
        assert "error:type" not in spoof3.stdout + spoof3.stderr, \
            "output record type not whitelisted"

        win.wait(timeout=30)
        harness.wait(timeout=30)
        harness_logf.close()
        logA = open(os.path.join(logs, "harnessA.log")).read()
        assert "DESYNC:" not in logA, "unexpected desynchronization in phase A:\n" + logA
        assert "BATCH-PARSE-FAIL" not in logA

        states_log = merged_states(logA)
        assert states_log, "no merged batches in phase A log"
        # The driven window is the only normal window on the virtual kwin.
        with_state = [m for m in states_log if m.get("states")]
        assert with_state, "window never appeared in merged state"
        uuids = set(with_state[0]["states"])
        assert len(uuids) == 1, "expected exactly the e2e window, got " + str(uuids)
        uuid = uuids.pop()
        assert re.fullmatch(r"[0-9a-f-]{36}", uuid), "uuid not normalized: " + uuid

        def ever(key, value):
            return any(m["states"].get(uuid, {}).get(key) == value for m in states_log)

        assert ever("minimized", True), "minimize event never merged"
        assert ever("minimized", False), "unminimize event never merged"
        assert ever("fullScreen", True), "fullscreen event never merged"
        assert ever("maximized", False), "window record missing from merged state"
        last = states_log[-1]
        assert uuid not in last.get("states", {}), "closed window still in merged state"
        # The desktop switch must be forwarded; KWin may legitimately switch
        # back afterwards (e.g. reactivating a window on the old desktop), so
        # only require the target desktop to appear in the merged stream.
        desks = [m.get("desktopId") for m in states_log if m.get("desktopId")]
        assert desks and desk2 in desks, \
            "desktop switch not forwarded, saw=" + str(desks) + " want " + desk2

        # Native activation events (2026-12-06 extension): the script proves
        # it connected workspace.windowActivated via the snapshot, and the
        # driven window's activation arrives as an "active" record (the
        # driven window is created, reactivated via kdotool and finally
        # closed during phase A).
        assert "CAP-ACTIVE:true" in logA, \
            "script did not report the windowActivated capability:\n" + logA
        # Active output: KWin 6.8.3's scripting wrapper exposes neither
        # activeOutputChanged nor currentOutputChanged (measured in the rig),
        # so the script reports the capability as connected=false and the
        # shell simply keeps its 3 s output poll — a graceful miss, not an
        # error. The claim is informational; if it ever turns true (older or
        # future KWin exposing the signal) the handshake record must follow.
        if "CAP-OUTPUT:true" in logA:
            assert any(ln.startswith("OUTPUT-EVT:") and ln.strip() != "OUTPUT-EVT:"
                       for ln in logA.splitlines()), \
                "output capability claimed without a delivered handshake record:\n" + logA
        actives = [ln.split("ACTIVE-EVT:", 1)[1].strip()
                   for ln in logA.splitlines() if "ACTIVE-EVT:" in ln]
        assert uuid in actives, \
            "activation of the e2e window was never forwarded, saw=" + str(actives)

        assert not script_loaded(), "bridge script still loaded after clean harness exit"
        print("E2E-STEP harnessA-exited scriptLoadedAfterA=false")

        # --- phase B: crash leaves an orphan ---
        harness, harness_logf = start_harness(os.path.join(logs, "harnessB.log"), 30000)
        wait_for(lambda: "HARNESS-START-RESULT:true" in open(os.path.join(logs, "harnessB.log")).read(),
                 20, "harness B start")
        time.sleep(1.0)
        harness.send_signal(signal.SIGKILL)
        harness.wait(timeout=10)
        harness_logf.close()
        assert script_loaded(), "orphan script not loaded after SIGKILL"
        print("E2E-STEP orphanAfterCrash=true")

        # --- phase C: restart cleans the orphan ---
        harness, harness_logf = start_harness(os.path.join(logs, "harnessC.log"), 5000)
        wait_for(lambda: "HARNESS-START-RESULT:true" in open(os.path.join(logs, "harnessC.log")).read(),
                 20, "harness C start")
        harness.wait(timeout=30)
        harness_logf.close()
        logC = open(os.path.join(logs, "harnessC.log")).read()
        assert merged_states(logC), "fresh harness received no snapshot"
        assert not script_loaded(), "script still loaded after harness C exit"
        print("E2E-STEP scriptLoadedAfterC=false")
    finally:
        for p in (win, harness):
            if p is not None and p.poll() is None:
                p.kill()
                try:
                    p.wait(timeout=5)
                except Exception:
                    pass
        if kwin.poll() is None:
            terminate_process_group(kwin.pid)
        try:
            kwin.wait(timeout=15)
        except Exception:
            pass
        for fh in (win_logf, harness_logf, kwin_logf):
            if fh is not None:
                fh.close()


def bridge_binaries_are_current(bridge_dir):
    """True when the locally built bridge implements the current script
    protocol. KWinEventBridge::ensureScriptFile() substitutes the
    __PLUGIN_PROTOCOL__ token; as a QStringLiteral it is stored UTF-16LE
    in .rodata (never plain ASCII), and it lives only in the backing
    library libkwineventbridge.so — the thin QML plugin module never
    contains it. Both binaries must exist; the token must appear in at
    least one of them, else the build predates the protocol-2 extension.
    """
    token = b"__PLUGIN_PROTOCOL__"
    token_utf16 = "__PLUGIN_PROTOCOL__".encode("utf-16-le")
    for name in ("libkwineventbridgeplugin.so", "libkwineventbridge.so"):
        path = os.path.join(bridge_dir, name)
        if not os.path.exists(path):
            return False
        with open(path, "rb") as fh:
            data = fh.read()
        if token in data or token_utf16 in data:
            return True
    return False


class TestKWinBridgeIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        require_wayland_rig_tests("KWin event bridge virtual compositor E2E")
        missing = [t for t in ("kwin_wayland", "dbus-run-session", "qdbus6", "kdotool")
                   if shutil.which(t) is None]
        if QML_BIN is None:
            missing.append("qml")
        for f in ("libkwineventbridgeplugin.so", "libkwineventbridge.so", "qmldir"):
            path = os.path.join(BRIDGE_DIR, f)
            if not os.path.exists(path):
                missing.append("services/kwin/bridge/" + f)
        # The plugin must implement the CURRENT script protocol: a build
        # from before the __PLUGIN_PROTOCOL__ token existed disables the
        # extended active/output records (and rejects their types), which
        # this test asserts on. Rebuild services/kwin/bridge before it.
        if not bridge_binaries_are_current(BRIDGE_DIR):
            missing.append("stale bridge build: predates the protocol token; "
                           "rebuild services/kwin/bridge")
        if missing:
            raise unittest.SkipTest("missing required tools: " + ", ".join(missing))
        cls.testroot = tempfile.mkdtemp(prefix="qs-bridge-e2e-")

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "testroot"):
            shutil.rmtree(cls.testroot, ignore_errors=True)

    def test_bridge_lifecycle_and_event_merge(self):
        env = isolated_probe_env(self.testroot)
        env["XDG_CURRENT_DESKTOP"] = "KDE"
        env["KDE_FULL_SESSION"] = "true"
        env["QT_FORCE_STDERR_LOGGING"] = "1"

        proc = run_isolated_dbus_session(
            [sys.executable, os.path.abspath(__file__), "--inner", self.testroot],
            env=env,
            timeout=240,
            cwd=REPO,
            allow_kde_session_simulation=True,
        )
        out = proc.stdout + proc.stderr
        self.assertIn("PY-E2E-PASS", out,
                      "isolated bridge E2E failed (rc=%d):\n%s" % (proc.returncode, out[-4000:]))
        self.assertNotIn("PY-E2E-FAIL", out)
        self.assertEqual(proc.returncode, 0)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--inner":
        try:
            run_inner(sys.argv[2])
        except Exception as e:  # noqa: BLE001 - report and fail the outer test
            print("PY-E2E-FAIL: %s" % e)
            sys.exit(1)
        print("PY-E2E-PASS")
        sys.exit(0)
    # Drop argv so `python3 tests/test_kwin_bridge_integration.py` runs unittest.
    sys.argv = [sys.argv[0]]
    unittest.main()
