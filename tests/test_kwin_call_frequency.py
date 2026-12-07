#!/usr/bin/env python3
"""
Controlled helper-call frequency measurement (2026-12-06 event-driven wave).

Missions validation asks for measured, not claimed, call reductions. This
test runs the REAL WindowService/KWinService singletons inside a real
quickshell (offscreen platform) attached to a throwaway `kwin_wayland
--virtual` on a private D-Bus session, with PATH-wrapped `kdotool`/`qdbus6`
that log every launch before exec'ing the real binary.

Two phases over the same KWin, each ~11 s idle:

  fallback: a source-only-style workspace whose bridge directory lacks the
            compiled binaries -> Loader.Error -> original polling cadence.
            Expect ~1 Hz kdotool getactivewindow + ~1 Hz WindowsRunner.Match
            + 3 s desktop Properties.Get bursts (the audited churn: each
            getactivewindow is one KWin loadScript/unloadScript pair).
  bridge:   the regular workspace (plugin present) -> bridge active with the
            proven native activation-event capability -> both polls drop to
            the 5 s safety net and desktop reconciliation widens to 30 s.

Assertions are absolute bounds plus a strict relative improvement between
the phases; the raw counts are printed as FREQ-REPORT lines.

SAFE: private XDG_RUNTIME_DIR/XDG_CONFIG_HOME/HOME, own session bus (started
by the outer run_isolated_dbus_session over the restricted --config-file=
config), own kwin_wayland. The live Plasma session is never visible to any
child: qs_test_env strips session coordinates, the inner rig refuses to run
unless it can prove DBUS_SESSION_BUS_ADDRESS is the private dbus-run-session
bus (not the recorded live address), kwin and the probes run in their own
process groups (killpg cleanup), and the whole rig is OPT-IN through the
central safe-by-default rig gate: it only runs with
QS_KDE_WAYLAND_RIG_TESTS=1 (unified during a.b-0.02v Wave 2 integration;
the source branch used a provisional QS_KDE_BRIDGE_FREQ_TESTS name). Also
skipped when kwin_wayland, quickshell, dbus-run-session, qdbus6, kdotool or
a current-protocol built bridge plugin is missing.

Run with: QS_KDE_WAYLAND_RIG_TESTS=1 python3 -m unittest tests.test_kwin_call_frequency
"""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRIDGE_DIR = os.path.join(REPO, "services/kwin", "bridge")
SECONDS = 11

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qs_test_env import (  # noqa: E402
    isolated_probe_env,
    isolated_probe_workspace,
    require_wayland_rig_tests,
    run_isolated_dbus_session,
    write_probe,
)

PROBE_QML = """import QtQuick
import Quickshell
import "./services"

Scope {
    id: root
    property int ticks: 0
    Component.onCompleted: {
        console.log("PROBE-KWIN:" + KWinService.isKWin
            + " LIVE:" + WindowService.isLiveKWinSession);
    }
    Timer {
        interval: 1000; running: true; repeat: true
        onTriggered: {
            root.ticks++;
            if (root.ticks % 2 === 0) {
                console.log("PROBE-STATE:" + WindowService.bridgeActive
                    + "/" + WindowService.bridgeActiveEvents);
            }
            if (root.ticks >= %d) { console.log("PROBE-DONE"); Qt.exit(0); }
        }
    }
}
"""


def wrapper_script(real_path):
    return ("#!/bin/sh\n"
            "echo \"$(basename \"$0\") $*\" >> \"$QS_CALL_LOG\"\n"
            "exec \"%s\" \"$@\"\n" % real_path)


def build_hidden_bridge_workspace(ws):
    """Workspace copy whose services/kwin/bridge has no plugin binaries."""
    # The earlier FileNotFoundError here was NOT a missing repo entry: the
    # symlink destination's parent directory (ws) did not exist yet.
    os.makedirs(ws, exist_ok=True)
    for name in ("config", "components", "modules"):
        src = os.path.join(REPO, name)
        if not os.path.exists(os.path.join(ws, name)):
            os.symlink(src, os.path.join(ws, name))
    svc = os.path.join(ws, "services")
    os.makedirs(svc, exist_ok=True)
    for entry in os.listdir(os.path.join(REPO, "services")):
        if entry == "kwin":
            continue
        os.symlink(os.path.join(REPO, "services", entry), os.path.join(svc, entry))
    kwin = os.path.join(svc, "kwin")
    os.makedirs(kwin, exist_ok=True)
    for entry in os.listdir(os.path.join(REPO, "services/kwin")):
        if entry == "bridge":
            continue
        os.symlink(os.path.join(REPO, "services/kwin", entry), os.path.join(kwin, entry))
    bridge = os.path.join(kwin, "bridge")
    os.makedirs(bridge, exist_ok=True)
    for entry in os.listdir(BRIDGE_DIR):
        if entry.endswith(".so"):
            continue
        os.symlink(os.path.join(BRIDGE_DIR, entry), os.path.join(bridge, entry))


def _kill_process_group(proc):
    """Kill proc's whole process group (it must be start_new_session'd)."""
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.kill()
        except OSError:
            pass


def run_phase(name, workspace, env, testroot):
    # The probe must share the OUTER dbus-run-session's throwaway bus with
    # the kwin instance (wrapping it in another dbus-run-session would hide
    # org.kde.KWin from it), so run_inner verified that bus address against
    # the live-session address before handing it down. Refuse to launch on
    # anything that is not a confirmed-private dbus-run-session bus.
    bus = env.get("DBUS_SESSION_BUS_ADDRESS", "")
    live_bus = env.get("QS_FREQ_LIVE_DBUS", "")
    if not bus or bus == live_bus:
        raise AssertionError(
            "quickshell probe would not run on a private dbus-run-session bus "
            "(bus=%r live=%r)" % (bus, live_bus))
    probe = write_probe(workspace, PROBE_QML % SECONDS, "_freq_probe.qml")
    log = os.path.join(testroot, "calls-%s.log" % name)
    open(log, "w").close()
    phase_env = dict(env, QS_CALL_LOG=log)
    # Never forward the recorded live-bus coordinate to the probe itself.
    phase_env.pop("QS_FREQ_LIVE_DBUS", None)
    cmd = ["quickshell", "-p", probe, "--no-duplicate"]
    proc = subprocess.Popen(
        cmd, cwd=workspace, env=phase_env, start_new_session=True,
        stdout=open(os.path.join(testroot, "probe-%s.log" % name), "w"),
        stderr=subprocess.STDOUT)
    try:
        proc.wait(timeout=90)
    except subprocess.TimeoutExpired:
        _kill_process_group(proc)
        proc.wait(timeout=15)
    with open(os.path.join(testroot, "probe-%s.log" % name)) as f:
        probe_log = f.read()
    with open(log) as f:
        calls = [ln.strip() for ln in f if ln.strip()]
    counts = {
        "activewindow": sum(1 for c in calls if c.startswith("kdotool getactivewindow")),
        "kwinscript": sum(1 for c in calls if c.startswith("kdotool kwinscript")),
        "match": sum(1 for c in calls if "WindowsRunner" in c and "Match" in c),
        "propsget": sum(1 for c in calls if "org.freedesktop.DBus.Properties.Get" in c),
    }
    print("FREQ-REPORT %s %s" % (name, counts))
    return counts, probe_log


def run_inner(testroot):
    logs = os.path.join(testroot, "logs")
    wrappers = os.path.join(testroot, "wrappers")
    runtime = os.path.join(testroot, "runtime")
    os.makedirs(logs, exist_ok=True)
    os.makedirs(wrappers, exist_ok=True)
    os.makedirs(runtime, mode=0o700, exist_ok=True)

    real_kdotool = shutil.which("kdotool")
    real_qdbus = shutil.which("qdbus6")
    for tool, real in (("kdotool", real_kdotool), ("qdbus6", real_qdbus)):
        path = os.path.join(wrappers, tool)
        with open(path, "w") as f:
            f.write(wrapper_script(real))
        os.chmod(path, 0o755)

    env = isolated_probe_env(testroot)
    # isolated_probe_env strips every bus coordinate. The ONLY bus the
    # children may see is the throwaway session started by the OUTER
    # dbus-run-session, which sets DBUS_SESSION_BUS_ADDRESS for this inner
    # process. Re-adding it blindly would leak the developer's LIVE session
    # bus whenever the inner script is run outside its wrapper, so verify it
    # first: the outer test records the pre-wrapper (live) address in
    # QS_FREQ_LIVE_DBUS; a missing or identical address means we are not
    # inside a private dbus-run-session and the run must abort.
    inner_bus = os.environ.get("DBUS_SESSION_BUS_ADDRESS", "")
    live_bus = os.environ.get("QS_FREQ_LIVE_DBUS", "")
    if not inner_bus or inner_bus == live_bus:
        raise AssertionError(
            "inner frequency rig is not inside its own dbus-run-session "
            "(bus=%r live=%r); run via the outer test only" % (inner_bus, live_bus))
    env["DBUS_SESSION_BUS_ADDRESS"] = inner_bus
    env["QS_FREQ_LIVE_DBUS"] = live_bus
    env["XDG_RUNTIME_DIR"] = runtime
    env["XDG_CURRENT_DESKTOP"] = "KDE"
    env["PATH"] = wrappers + os.pathsep + env["PATH"]

    kwin = subprocess.Popen(
        ["kwin_wayland", "--virtual", "--width", "1280", "--height", "800",
         "--no-lockscreen", "--no-global-shortcuts", "--no-kactivities",
         "--socket", "freqwin"],
        stdout=open(os.path.join(logs, "kwin.log"), "w"),
        stderr=subprocess.STDOUT, env=dict(env, QT_QPA_PLATFORM="wayland"),
        start_new_session=True)
    try:
        deadline = time.monotonic() + 15
        while not os.path.exists(os.path.join(runtime, "freqwin")):
            if time.monotonic() > deadline:
                raise AssertionError("kwin wayland socket never appeared")
        deadline = time.monotonic() + 30
        while True:
            r = subprocess.run(
                ["qdbus6", "org.kde.KWin", "/KWin", "org.kde.KWin.activeOutputName"],
                capture_output=True, text=True, env=env, timeout=15)
            if r.returncode == 0:
                break
            if time.monotonic() > deadline:
                raise AssertionError("kwin D-Bus never became available")
            time.sleep(0.3)
        print("FREQ-STEP kwin-up")

        ws_fallback = os.path.join(testroot, "ws-fallback")
        build_hidden_bridge_workspace(ws_fallback)
        ws_bridge = isolated_probe_workspace(os.path.join(testroot, "ws-bridge"))

        fb, fb_log = run_phase("fallback", ws_fallback, env, testroot)
        assert "PROBE-KWIN:true LIVE:true" in fb_log, \
            "probe did not treat the session as live:\n" + fb_log[-2000:]
        # Audited fallback: 1 Hz active poll and 1 Hz scanner, 3 s desktop
        # reconciliation bursts (2 calls per tick).
        assert fb["activewindow"] >= 8, "fallback active poll unexpectedly quiet: " + str(fb)
        assert fb["match"] >= 8, "fallback scanner unexpectedly quiet: " + str(fb)
        assert fb["propsget"] >= 4, "fallback desktop poll unexpectedly quiet: " + str(fb)
        print("FREQ-STEP fallback-ok " + str(fb))

        br, br_log = run_phase("bridge", ws_bridge, env, testroot)
        assert "PROBE-STATE:true/true" in br_log, \
            ("bridge never became active with the proven activation-event "
             "capability (plugin stale?):\n" + br_log[-2000:])
        # Event-driven: both polls demoted to the 5 s safety net, desktop
        # reconciliation to 30 s. Bounds are generous vs the theoretical
        # ~2-3 calls per 11 s and still a >=2.6x reduction on every metric.
        assert br["activewindow"] <= 5, "event-driven active poll too chatty: " + str(br)
        assert br["match"] <= 5, "event-driven scanner too chatty: " + str(br)
        assert br["propsget"] <= 3, "event-driven desktop poll too chatty: " + str(br)
        assert br["activewindow"] * 2 < fb["activewindow"], \
            "no strict active-poll reduction: fb=%s br=%s" % (fb, br)
        assert br["match"] * 2 < fb["match"], \
            "no strict scanner reduction: fb=%s br=%s" % (fb, br)
        print("FREQ-STEP bridge-ok " + str(br))
    finally:
        # Process-group cleanup: kwin_wayland may spawn helpers (Xwayland,
        # etc.) that a bare kwin.kill() would orphan on the private bus.
        _kill_process_group(kwin)
        kwin.wait(timeout=15)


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


class TestKWinCallFrequency(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Opt-in through the central safe-by-default rig gate: this rig
        # spawns a throwaway kwin_wayland and quickshell. It is safe
        # (private bus/runtime/home, process-group cleanup, live session
        # unreachable) but heavy and not part of the default suite.
        require_wayland_rig_tests(
            "KWin helper-call frequency rig (spawns kwin_wayland + "
            "quickshell on a private bus)")
        missing = [t for t in ("kwin_wayland", "dbus-run-session", "qdbus6",
                               "kdotool", "quickshell")
                   if shutil.which(t) is None]
        # The plugin must implement the CURRENT script protocol: a build
        # from before the __PLUGIN_PROTOCOL__ token existed silently
        # disables the extended records the bridge phase asserts on.
        # Rebuild services/kwin/bridge before running this.
        if not bridge_binaries_are_current(BRIDGE_DIR):
            missing.append("stale or missing bridge build: predates the "
                           "protocol token (see README build steps; rebuild "
                           "services/kwin/bridge)")
        if missing:
            raise unittest.SkipTest("missing required tools: " + ", ".join(missing))
        cls.testroot = tempfile.mkdtemp(prefix="qs-freq-")

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "testroot"):
            shutil.rmtree(cls.testroot, ignore_errors=True)

    def test_call_frequency_fallback_vs_bridge(self):
        # Record the pre-wrapper (possibly live) bus address so the inner
        # rig can prove it ended up on the private dbus-run-session bus
        # instead of the developer's session (see run_inner). This must
        # happen BEFORE isolated_probe_env() strips the live coordinates.
        live_bus = os.environ.get("DBUS_SESSION_BUS_ADDRESS", "")
        # Central isolation entry point (tests/qs_test_env.py): sanitized
        # environment over the restricted --config-file= session bus (zero
        # activatable host services), fail-closed preflight and process-group
        # cleanup — never a bare dbus-run-session inheriting this env.
        env = isolated_probe_env(self.testroot)
        env["QS_FREQ_LIVE_DBUS"] = live_bus
        proc = run_isolated_dbus_session(
            [sys.executable, os.path.abspath(__file__),
             "--inner", self.testroot],
            env=env,
            timeout=240,
            cwd=REPO,
        )
        out = proc.stdout + proc.stderr
        self.assertIn("FREQ-PASS", out,
                      "frequency E2E failed (rc=%d):\n%s" % (proc.returncode, out[-4000:]))
        self.assertNotIn("FREQ-FAIL", out)
        self.assertEqual(proc.returncode, 0)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--inner":
        try:
            run_inner(sys.argv[2])
        except Exception as e:  # noqa: BLE001 - report and fail the outer test
            print("FREQ-FAIL: %s" % e)
            sys.exit(1)
        print("FREQ-PASS")
        sys.exit(0)
    sys.argv = [sys.argv[0]]
    unittest.main()
