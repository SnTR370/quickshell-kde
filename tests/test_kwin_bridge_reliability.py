#!/usr/bin/env python3
"""KWin event bridge reliability regressions (2026-12-07 fixes).

Covers the defects found by the pre-merge audits of 9ccff59, without any
runtime dependency (no KWin, no quickshell, no D-Bus):

  R1  Legacy-plugin protocol incompatibility: the script template gates ALL
      extended active/output records (handshake and live events) behind the
      __PLUGIN_PROTOCOL__ token that only a current plugin substitutes. An
      unsubstituted template (plugin built before the token) must send v1
      records ONLY, with strictly consecutive sequence numbers — no record
      the plugin would reject, hence no sequence gap, no desync/reload
      storm. Proven by EXECUTING the real template under node with a mock
      KWin scripting workspace, in both plugin modes.
  R2  Sequence reset per generation: reloadNow() must reset m_lastSeq so a
      new generation's snapshot is not silently dropped as a "duplicate"
      (static source contract; within-generation duplicate protection and
      sender/generation validation stay untouched).
  R3  Capability invalidation: a desync or bridge drop unproves every
      event-derived capability (activation, output, desktop widening) until
      fresh records arrive (static contract).
  R4  New-window activation race: an activation that arrives before
      membership discovery is kept pending and reconciled by the scanner
      pass, instead of being dropped (static contract).
  R5  Output polling must never be disabled without evidence: no invented
      signal spellings in the template; the activeScreen property is used
      only to seed the handshake name, never to claim a signal.

SAFE: pure JS executed under node (vm) plus static source assertions.
Run with: python3 -m unittest tests.test_kwin_bridge_reliability
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(REPO, "services/kwin/scripts/kwin-event-bridge.js")
CPP = os.path.join(REPO, "services/kwin/bridge/kwinbridge.cpp")
WS_QML = os.path.join(REPO, "services/kwin/WindowService.qml")
KWS_QML = os.path.join(REPO, "services/kwin/KWinService.qml")
FREQ_PY = os.path.join(REPO, "tests/test_kwin_call_frequency.py")
INTEGRATION_PY = os.path.join(REPO, "tests/test_kwin_bridge_integration.py")

UUID = "0c1d2e3f-4a5b-4c6d-8e9f-a0b1c2d3e4f5"
UUID2 = "1d2e3f4a-5b4c-6d8e-9fa0-b1c2d3e4f5a6"

# Executes the real bridge script template inside node with a mock KWin
# scripting workspace, then applies the scenario steps and prints every
# record the script delivered. plugin_protocol "none" = NO token
# substitution (a plugin built before the token existed).
DRIVER = r"""
const vm = require('vm'), fs = require('fs');
let src = fs.readFileSync(process.argv[1], 'utf8');
src = src.replace(/__BUS_NAME__/g, 'org.test.bridge')
         .replace(/__GENERATION__/g, '42');
if (process.argv[2] !== 'none') {
    src = src.replace(/__PLUGIN_PROTOCOL__/g, process.argv[2]);
}
const config = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const sent = [];
const handlers = {};
function mockSignal(name) {
    return { connect: function (h) { handlers[name] = h; } };
}
function mockWindow(over) {
    const w = {
        internalId: over.internalId,
        normalWindow: true, deleted: false, active: !!over.active,
        minimized: false, maximizeMode: 0, maximized: false,
        fullScreen: false, keepAbove: false, onAllDesktops: false,
        specialWindow: false, minimizable: true, maximizable: true,
        fullScreenable: true, closeable: true, moveable: true,
        moveableAcrossScreens: true,
        x: 0, y: 0, width: 100, height: 100,
        desktops: [{ id: 'd1' }],
        output: { name: 'DP-1' }
    };
    for (const s of ['frameGeometryChanged', 'minimizedChanged',
                     'desktopsChanged', 'outputChanged', 'fullScreenChanged',
                     'maximizedChanged', 'keepAboveChanged',
                     'interactiveMoveResizeStepped']) {
        w[s] = mockSignal('win:' + s);
    }
    return w;
}
const workspace = {
    windowAdded: mockSignal('windowAdded'),
    windowRemoved: mockSignal('windowRemoved'),
    currentDesktopChanged: mockSignal('currentDesktopChanged'),
    windowActivated: mockSignal('windowActivated'),
    currentDesktop: { id: 'd1' },
    windowList: function () {
        return (config.initialWindows || []).map(mockWindow);
    }
};
if (config.outputSignal) {
    workspace.activeOutputChanged = mockSignal('activeOutputChanged');
}
if (config.activeScreenName !== undefined) {
    workspace.activeScreen = { name: config.activeScreenName };
} else if (config.activeScreenString !== undefined) {
    workspace.activeScreen = config.activeScreenString;
}
const windows = {};
const ctx = {
    workspace: workspace,
    callDBus: function (bus, path, iface, member, payload, cb) {
        sent.push(JSON.parse(payload));
    }
};
vm.createContext(ctx);
vm.runInContext(src, ctx);
// The script has loaded: snapshot (+ handshake, when enabled) already ran.
// Steps only fire handlers the script actually connected: when the protocol
// gate is off (old plugin), the extension handlers are deliberately NOT
// connected, so those steps become no-ops — which is exactly the behavior
// under test (KWin emits the signal, the script stays silent).
function fire(name, arg) {
    if (handlers[name]) handlers[name](arg);
}
for (const step of (config.steps || [])) {
    if (step.op === 'addWindow') {
        const w = mockWindow(step);
        windows[step.internalId] = w;
        fire('windowAdded', w);
    } else if (step.op === 'removeWindow') {
        fire('windowRemoved', windows[step.internalId]);
    } else if (step.op === 'activate') {
        fire('windowActivated', { internalId: step.internalId, deleted: false });
    } else if (step.op === 'activateNull') {
        fire('windowActivated', null);
    } else if (step.op === 'output') {
        fire('activeOutputChanged', { name: step.name });
    } else if (step.op === 'desktop') {
        workspace.currentDesktop = { id: step.id };
        fire('currentDesktopChanged');
    } else {
        throw new Error('unknown step ' + step.op);
    }
}
console.log('SENT ' + JSON.stringify(sent));
console.log('CONNECTED ' + JSON.stringify(Object.keys(handlers)));
"""


def run_script(plugin_protocol, steps=None, output_signal=False,
               active_screen_name=None, active_screen_string=None,
               initial_windows=None):
    """Run the template under node; returns (records, connected handlers)."""
    config = {"outputSignal": output_signal, "steps": steps or []}
    if active_screen_name is not None:
        config["activeScreenName"] = active_screen_name
    if active_screen_string is not None:
        config["activeScreenString"] = active_screen_string
    if initial_windows is not None:
        config["initialWindows"] = initial_windows
    fd, cfg_path = tempfile.mkstemp(suffix=".json")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(config, f)
        p = subprocess.run(
            ["node", "-e", DRIVER, JS, str(plugin_protocol), cfg_path],
            capture_output=True, text=True, timeout=30)
    finally:
        os.unlink(cfg_path)
    if p.returncode != 0:
        raise AssertionError("node driver failed:\n" + p.stderr)
    records = connected = None
    for line in p.stdout.splitlines():
        if line.startswith("SENT "):
            records = json.loads(line[5:])
        elif line.startswith("CONNECTED "):
            connected = json.loads(line[10:])
    if records is None or connected is None:
        raise AssertionError("no SENT/CONNECTED in driver output:\n"
                             + p.stdout + p.stderr)
    return records, connected


def types_of(records):
    return [r["type"] for r in records]


def seqs_of(records):
    return [r["seq"] for r in records]


def find(records, rtype):
    return [r for r in records if r["type"] == rtype]


def snapshot_of(records):
    snaps = find(records, "snapshot")
    assert snaps, "no snapshot delivered: " + json.dumps(records)
    return snaps[0]


class TestLegacyPluginCompatibility(unittest.TestCase):
    """R1: an unsubstituted template (old plugin) keeps pure v1 behavior."""

    def test_old_plugin_sends_no_extended_records(self):
        # A busy session: activation, output change, window add and a
        # desktop switch after load. NONE of it may produce an active/output
        # record when the plugin did not substitute the protocol token.
        records, connected = run_script(
            "none",
            steps=[
                {"op": "activate", "internalId": "{%s}" % UUID},
                {"op": "output", "name": "HDMI-2"},
                {"op": "addWindow", "internalId": "{%s}" % UUID2},
                {"op": "desktop", "id": "d2"},
            ],
            output_signal=True,
            active_screen_name="DP-1")
        extended = [r for r in records if r["type"] in ("active", "output")]
        self.assertEqual(extended, [],
                         "old plugin must never receive extended records: "
                         + json.dumps(records))
        # The extension handlers are not even connected: KWin may emit the
        # signals, the script stays silent.
        self.assertNotIn("windowActivated", connected)
        self.assertNotIn("activeOutputChanged", connected)
        # v1 behavior is fully intact: snapshot, update, desktop.
        self.assertEqual(types_of(records),
                         ["snapshot", "update", "desktop"])
        snap = snapshot_of(records)
        self.assertEqual(snap["desktop"], "d1")
        self.assertFalse(snap["activeEvents"])
        self.assertFalse(snap["outputEvents"])

    def test_old_plugin_sequence_numbers_have_no_gaps(self):
        # THE reload-storm root cause: a record the plugin rejects still
        # consumed a script-side sequence number, so the next accepted
        # record gapped and desynchronized the stream. With the gate, every
        # delivered record must number 1..N strictly consecutively.
        records, _ = run_script(
            "none",
            steps=[
                {"op": "activate", "internalId": "{%s}" % UUID},
                {"op": "activateNull"},
                {"op": "output", "name": "HDMI-2"},
                {"op": "addWindow", "internalId": "{%s}" % UUID2},
                {"op": "desktop", "id": "d2"},
                {"op": "removeWindow", "internalId": "{%s}" % UUID2},
            ],
            output_signal=True,
            active_screen_name="DP-1")
        self.assertEqual(seqs_of(records), list(range(1, len(records) + 1)),
                          "sequence gap would desync an old plugin: "
                          + json.dumps(records))

    def test_old_plugin_still_reports_load_time_active_in_snapshot(self):
        # The snapshot's `active` field is v1-payload-compatible (an old
        # plugin forwards unknown fields): the load-time active window is
        # still reported, only the standalone records are gated.
        records, _ = run_script(
            "none",
            initial_windows=[{"internalId": "{%s}" % UUID, "active": True},
                             {"internalId": "{%s}" % UUID2, "active": False}])
        snap = snapshot_of(records)
        self.assertEqual(snap["active"], "{%s}" % UUID)
        self.assertEqual(len(snap["windows"]), 2)


class TestCurrentPluginExtendedRecords(unittest.TestCase):
    """R1/R5: a substituted template (current plugin) uses the extension."""

    def test_handshake_and_live_events_flow(self):
        records, connected = run_script(
            2,
            steps=[
                {"op": "activate", "internalId": "{%s}" % UUID},
                {"op": "output", "name": "HDMI-2"},
            ],
            output_signal=True,
            active_screen_name="DP-1")
        snap = snapshot_of(records)
        self.assertTrue(snap["activeEvents"])
        self.assertTrue(snap["outputEvents"])
        self.assertIn("windowActivated", connected)
        self.assertIn("activeOutputChanged", connected)
        # Handshake records right after the snapshot (arrival proof), then
        # the live events.
        self.assertEqual(types_of(records),
                         ["snapshot", "active", "output", "active", "output"])
        handshake_active = find(records, "active")[0]
        self.assertEqual(handshake_active["uuid"], "")
        handshake_output = find(records, "output")[0]
        self.assertEqual(handshake_output["name"], "DP-1")
        live = find(records, "active")[1]
        self.assertEqual(live["uuid"], "{%s}" % UUID)
        self.assertEqual(find(records, "output")[1]["name"], "HDMI-2")

    def test_kwin_683_no_output_signal_is_a_graceful_miss(self):
        # Rig-measured on KWin 6.8.3: the scripting wrapper exposes no
        # output-change signal. The capability must report false, no output
        # record may be invented — the shell keeps its output polling.
        records, connected = run_script(
            2,
            steps=[{"op": "activate", "internalId": "{%s}" % UUID}],
            output_signal=False,
            active_screen_name="DP-1")
        snap = snapshot_of(records)
        self.assertTrue(snap["activeEvents"])
        self.assertFalse(snap["outputEvents"])
        self.assertNotIn("activeOutputChanged", connected)
        self.assertEqual(find(records, "output"), [])
        self.assertEqual(find(records, "active")[0]["uuid"], "")

    def test_active_screen_string_semantics_still_seeds_handshake(self):
        # Older KWin scripting exposed activeScreen as a plain name string.
        records, _ = run_script(
            2, output_signal=True, active_screen_string="HDMI-1")
        self.assertEqual(find(records, "output")[0]["name"], "HDMI-1")

    def test_null_activation_reports_explicit_none(self):
        records, _ = run_script(
            2, steps=[{"op": "activateNull"}], output_signal=False)
        live = find(records, "active")
        self.assertEqual(live[-1]["uuid"], "")


class TestPluginSourceContracts(unittest.TestCase):
    """R2 + protocol wiring: static contracts on the compiled plugin."""

    def setUp(self):
        with open(CPP) as f:
            self.src = f.read()

    def test_reload_resets_sequence_state(self):
        # A new generation restarts the stream; a stale m_lastSeq would
        # silently drop the new snapshot as a "duplicate".
        start = self.src.index("void KWinEventBridge::reloadNow()")
        end = self.src.index("bool KWinEventBridge::ensureScriptFile()")
        body = self.src[start:end]
        self.assertIn("m_lastSeq = 0;", body,
                      "reloadNow must reset the sequence counter with the "
                      "generation")
        # Within-generation duplicate protection and the sender/generation
        # guards stay in place.
        self.assertIn("seq <= m_lastSeq", self.src)
        self.assertIn("generation != m_generation", self.src)
        self.assertIn("sender != m_kwinOwner", self.src)

    def test_plugin_substitutes_protocol_token(self):
        self.assertIn('.replace(QStringLiteral("__PLUGIN_PROTOCOL__")',
                      self.src)
        self.assertIn("kPluginProtocol = 2", self.src)

    def test_plugin_whitelists_extended_types(self):
        self.assertIn('QLatin1String("active")', self.src)
        self.assertIn('QLatin1String("output")', self.src)


class TestScriptSourceContracts(unittest.TestCase):
    """R1/R5: static contracts on the script template."""

    def setUp(self):
        with open(JS) as f:
            self.src = f.read()

    def test_extension_gated_behind_protocol_token(self):
        self.assertIn('typeof __PLUGIN_PROTOCOL__ === "number"', self.src)
        self.assertIn("var EXTENDED_RECORDS = PLUGIN_PROTOCOL >= 2;", self.src)
        # BOTH extended signal connections are gated...
        self.assertIn("var activeEvents = EXTENDED_RECORDS", self.src)
        self.assertIn("var outputEvents = EXTENDED_RECORDS", self.src)

    def test_no_invented_signal_spellings(self):
        # currentOutputChanged exists nowhere in the KWin headers and must
        # not be tried; the only real C++ signal is activeOutputChanged.
        self.assertNotIn("currentOutputChanged", self.src)
        self.assertNotIn("workspace.currentOutput", self.src)
        self.assertIn("workspace.activeOutputChanged", self.src)

    def test_active_screen_only_seeds_handshake_name(self):
        # The real scripting property (KDE's own shipped scripts compare
        # window.output against it) may seed the handshake output name but
        # is never treated as an event source.
        self.assertIn("workspace.activeScreen", self.src)


class TestWindowServiceContracts(unittest.TestCase):
    """R3/R4: static contracts on the shell-side reliability handling."""

    def setUp(self):
        with open(WS_QML) as f:
            self.src = f.read()

    def test_desync_invalidates_every_event_capability(self):
        handler_start = self.src.index("function onDesynchronized(reason) {")
        handler_end = self.src.index("}", self.src.index(
            "KWinService.externalOutputEvents = false;", handler_start))
        handler = self.src[handler_start:handler_end]
        for needed in (
                "root.windowStates = {};",
                "root.bridgeActiveEvents = false;",
                "root.bridgeOutputEvents = false;",
                "root.pendingBridgeActiveRaw = \"\";",
                "KWinService.externalEventsActive = false;",
                "KWinService.externalOutputEvents = false;"):
            self.assertIn(needed, handler,
                          "desync handler must unprove " + needed)

    def test_bridge_drop_invalidates_every_event_capability(self):
        handler_start = self.src.index("onBridgeActiveChanged: {")
        handler_end = self.src.index("\n    }", handler_start)
        handler = self.src[handler_start:handler_end]
        for needed in (
                "root.bridgeActiveEvents = false;",
                "root.bridgeOutputEvents = false;",
                "root.pendingBridgeActiveRaw = \"\";",
                "KWinService.externalEventsActive = false;",
                "KWinService.externalOutputEvents = false;"):
            self.assertIn(needed, handler,
                          "bridge drop must unprove " + needed)

    def test_desktop_widening_granted_on_arrival_only(self):
        self.assertIn(
            "if (res.hasSnapshot || res.desktopId) {\n"
            "            KWinService.externalEventsActive = true;\n"
            "        }", self.src)
        self.assertNotIn("KWinService.externalEventsActive = root.bridgeActive;",
                         self.src)

    def test_pending_activation_reconciled_after_membership(self):
        # The race: activation arrives before the scanner learns the window.
        # It must be kept pending (not dropped) and re-applied by the
        # scanner pass, without adding a polling timer.
        self.assertIn("property string pendingBridgeActiveRaw: \"\"", self.src)
        self.assertIn("root.pendingBridgeActiveRaw = res.activeIdRaw;", self.src)
        self.assertIn("if (root.pendingBridgeActiveRaw !== \"\") {", self.src)
        self.assertIn("root.handleActiveWindowOutput(pendClean);", self.src)
        # No new polling: the reconciliation lives in parseWindowsOutput,
        # not in a timer.
        reconcile_at = self.src.index("if (root.pendingBridgeActiveRaw !== \"\") {")
        parse_at = self.src.index("function parseWindowsOutput(text, metaOverride) {")
        self.assertGreater(reconcile_at, parse_at)

    def test_membership_timer_still_avoids_high_frequency_polling(self):
        # The pending mechanism replaces polling: the membership timer must
        # NOT have regained an unconditional refreshActiveWindow.
        timer_start = self.src.index("id: bridgeMembershipTimer")
        timer_end = self.src.index("}", self.src.index("onTriggered: {", timer_start))
        timer = self.src[timer_start:timer_end]
        self.assertIn("if (!root.bridgeActiveEvents) {", timer)


class TestFrequencyRigSafety(unittest.TestCase):
    """The 9ccff59 frequency rig must be opt-in and isolation-clean."""

    def test_opt_in_gate_present(self):
        # Unified with the central safe-by-default rig gate during the
        # a.b-0.02v Wave 2 integration: the rig must gate on
        # require_wayland_rig_tests (QS_KDE_WAYLAND_RIG_TESTS), and no code
        # may read the provisional QS_KDE_BRIDGE_FREQ_TESTS gate anymore
        # (docstring provenance mentions are fine).
        with open(FREQ_PY) as f:
            src = f.read()
        self.assertIn("require_wayland_rig_tests(", src)
        self.assertNotIn('os.environ.get("QS_KDE_BRIDGE_FREQ_TESTS")', src)

    def test_outer_launch_uses_restricted_dbus_session(self):
        # Isolation contract R5: the outer rig launch must route through the
        # sanctioned harness (restricted --config-file= bus, preflight,
        # process-group cleanup), never a bare dbus-run-session.
        with open(FREQ_PY) as f:
            src = f.read()
        self.assertIn("run_isolated_dbus_session(", src)
        self.assertIn("isolated_probe_env(", src)
        self.assertNotIn('["dbus-run-session", "--"', src)

    def test_stale_plugin_detection_present(self):
        # Both runtime rigs skip (instead of failing) when the locally built
        # plugin predates the protocol token. The token is a QStringLiteral
        # (UTF-16LE in .rodata) living in the backing library, so the check
        # must scan both encodings across both binaries (the original
        # ASCII-only per-file check never matched a real protocol-2 build).
        for path in (FREQ_PY, INTEGRATION_PY):
            with open(path) as f:
                src = f.read()
            self.assertIn("def bridge_binaries_are_current(", src,
                          path + " must detect stale plugin builds")
            self.assertIn('encode("utf-16-le")', src,
                          path + " must match the QStringLiteral encoding")
            self.assertNotIn('b"__PLUGIN_PROTOCOL__" not in fh.read()', src,
                             path + " still uses the broken ASCII-only check")

    def test_bridge_binaries_are_current_logic(self):
        # Pure check over synthetic binaries: the staleness helper must
        # require BOTH .so files and accept the protocol token in either
        # ASCII or UTF-16LE form (real builds store the QStringLiteral as
        # UTF-16LE, and only in the backing library).
        import importlib
        import sys as _sys
        _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        freq = importlib.import_module("test_kwin_call_frequency")
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(freq.bridge_binaries_are_current(tmp),
                             "missing binaries must count as not current")
            plug = os.path.join(tmp, "libkwineventbridgeplugin.so")
            back = os.path.join(tmp, "libkwineventbridge.so")
            with open(plug, "wb") as fh:
                fh.write(b"thin qml plugin glue, no token")
            self.assertFalse(freq.bridge_binaries_are_current(tmp),
                             "missing backing library must count as not current")
            with open(back, "wb") as fh:
                fh.write(b"legacy build without the protocol token")
            self.assertFalse(freq.bridge_binaries_are_current(tmp),
                             "token-less build is stale")
            with open(back, "wb") as fh:
                fh.write("x__PLUGIN_PROTOCOL__y".encode("utf-16-le"))
            self.assertTrue(freq.bridge_binaries_are_current(tmp),
                            "UTF-16LE token in the backing library is current")
            with open(back, "wb") as fh:
                fh.write(b"x__PLUGIN_PROTOCOL__y")
            self.assertTrue(freq.bridge_binaries_are_current(tmp),
                            "ASCII token is also accepted")



# =============================================================================
# AB-003 — KWin bridge reliability (K1..K5). Baseline 62758983.
#
# K1 (synchronous D-Bus), K2 (reload backoff), K3 (arrival-proven snapshot
# readiness), K5 (snapshot arrival deadline) are verified as source contracts
# plus a derived backoff model. K4 (per-window signal lifetime) is verified by
# EXECUTING the real script template under node against a mock KWin workspace
# whose signals support multiple handlers and optional disconnect().
# Anything that needs a real KWin/Quickshell process stays UNVERIFIED here.
# =============================================================================

CPP_H = os.path.join(REPO, "services/kwin/bridge/kwinbridge.h")

LIFETIME_DRIVER = r"""
const vm = require('vm'), fs = require('fs');
let src = fs.readFileSync(process.argv[1], 'utf8');
src = src.replace(/__BUS_NAME__/g, 'org.test.bridge')
         .replace(/__GENERATION__/g, 7)
         .replace(/__PLUGIN_PROTOCOL__/g, process.argv[2]);
const config = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));

const sent = [];
const allConnections = [];   // every connect() ever made (survives disconnect)
const signalsByName = {};    // name -> [signal, ...] (one per window/signal)
const supportsDisconnect = config.disconnectSupported !== false;

function makeSignal(name) {
    const sig = {
        __name: name,
        handlers: [],
        connect: function (h) {
            this.handlers.push(h);
            allConnections.push({ name: name, sig: this, handler: h });
        }
    };
    if (supportsDisconnect) {
        sig.disconnect = function (h) {
            const i = this.handlers.indexOf(h);
            if (i >= 0) this.handlers.splice(i, 1);
        };
    }
    (signalsByName[name] = signalsByName[name] || []).push(sig);
    return sig;
}
const WIN_SIGNALS = ['frameGeometryChanged', 'minimizedChanged', 'desktopsChanged',
                     'outputChanged', 'fullScreenChanged', 'maximizedChanged',
                     'keepAboveChanged', 'interactiveMoveResizeStepped'];
function mockWindow(id) {
    const w = {
        internalId: id, normalWindow: true, deleted: false, active: false,
        minimized: false, maximizeMode: 0, maximized: false, fullScreen: false,
        keepAbove: false, onAllDesktops: false, specialWindow: false,
        minimizable: true, maximizable: true, fullScreenable: true,
        closeable: true, moveable: true, moveableAcrossScreens: true,
        x: 0, y: 0, width: 10, height: 10, desktops: [{ id: 'd1' }],
        output: { name: 'DP-1' }
    };
    for (const s of WIN_SIGNALS) w[s] = makeSignal('win:' + s);
    return w;
}
const wsSignals = {
    windowAdded: makeSignal('windowAdded'),
    windowRemoved: makeSignal('windowRemoved'),
    currentDesktopChanged: makeSignal('currentDesktopChanged'),
    windowActivated: makeSignal('windowActivated'),
    activeOutputChanged: makeSignal('activeOutputChanged'),
    currentDesktop: { id: 'd1' }
};
const liveWindows = {};
const initialIds = config.initialWindows || [];
wsSignals.windowList = function () { return initialIds.map(mockWindow); };
const ctx = {
    workspace: wsSignals,
    callDBus: function (bus, path, iface, member, payload, cb) {
        sent.push(JSON.parse(payload));
    }
};
vm.createContext(ctx);
vm.runInContext(src, ctx);

function fire(name, arg) {
    for (const sig of (signalsByName[name] || [])) {
        for (const h of sig.handlers.slice()) h(arg);
    }
}
function liveCount() {
    let n = 0;
    for (const name of Object.keys(signalsByName)) {
        for (const sig of signalsByName[name]) n += sig.handlers.length;
    }
    return n;
}
function workspaceLiveCount() {
    let n = 0;
    for (const name of ['windowAdded', 'windowRemoved', 'currentDesktopChanged',
                        'windowActivated', 'activeOutputChanged']) {
        for (const sig of (signalsByName[name] || [])) n += sig.handlers.length;
    }
    return n;
}

const events = [];
for (const step of (config.steps || [])) {
    if (step.op === 'add') {
        const w = mockWindow(step.id);
        liveWindows[step.id] = w;
        fire('windowAdded', w);
    } else if (step.op === 'addSame') {
        // re-emit windowAdded for the SAME Window object KWin already had
        fire('windowAdded', liveWindows[step.id]);
    } else if (step.op === 'remove') {
        fire('windowRemoved', liveWindows[step.id]);
    } else if (step.op === 'keepRemoved') {
        // removal without forgetting the object: it stays reachable so the
        // test can fire its signals directly afterwards
        const w = liveWindows[step.id];
        fire('windowRemoved', w);
    } else if (step.op === 'fire') {
        fire('win:' + step.signal, liveWindows[step.id]);
    } else if (step.op === 'fireStale') {
        // invoke every handler ever connected for this window+signal, whether
        // or not it is still registered (models an engine that ignores
        // disconnect, and proves the epoch guard independently of it)
        for (const c of allConnections) {
            if (c.name === 'win:' + step.signal) c.handler(liveWindows[step.id]);
        }
    } else {
        throw new Error('unknown step ' + step.op);
    }
    events.push({ op: step.op, live: liveCount() });
}
console.log('SENT ' + JSON.stringify(sent));
console.log('LIVE ' + JSON.stringify({
    total: liveCount(),
    workspace: workspaceLiveCount(),
    connectionsMade: allConnections.length,
    perSignal: (config.reportSignal || null) === null ? {} :
        (signalsByName['win:' + config.reportSignal] || [])
            .map(s => s.handlers.length)
}));
"""


def run_lifetime_script(plugin_protocol=2, steps=None,
                        disconnect_supported=True, initial_windows=None):
    """Execute the real template against multi-handler mock signals.

    Returns (records, live_connection_stats).
    """
    config = {"steps": steps or [], "disconnectSupported": disconnect_supported}
    if initial_windows is not None:
        config["initialWindows"] = initial_windows
    fd, cfg_path = tempfile.mkstemp(suffix=".json")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(config, f)
        p = subprocess.run(
            ["node", "-e", LIFETIME_DRIVER, JS, str(plugin_protocol), cfg_path],
            capture_output=True, text=True, timeout=60)
    finally:
        os.unlink(cfg_path)
    if p.returncode != 0:
        raise AssertionError("lifetime driver failed:\n" + p.stderr)
    records = stats = None
    for line in p.stdout.splitlines():
        if line.startswith("SENT "):
            records = json.loads(line[5:])
        elif line.startswith("LIVE "):
            stats = json.loads(line[5:])
    assert records is not None and stats is not None, p.stdout + p.stderr
    return records, stats


def strip_cpp_comments(src):
    """Drop // and /* */ comments so contracts assert on code, not prose."""
    out, i, n = [], 0, len(src)
    while i < n:
        two = src[i:i + 2]
        if two == "//":
            j = src.find("\n", i)
            i = n if j < 0 else j
        elif two == "/*":
            j = src.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif src[i] == '"':
            j = i + 1
            while j < n and src[j] != '"':
                j += 2 if src[j] == "\\" else 1
            out.append(src[i:j + 1])
            i = j + 1
        else:
            out.append(src[i])
            i += 1
    return "".join(out)


def function_body(src, signature):
    """Source of one function, from its signature to its closing brace."""
    start = src.index(signature)
    end = src.index("\n}", start)
    assert end > start, signature
    return src[start:end]


def qml_body(src, start_marker):
    """QML object/function body: braces are indented, so look for the
    four-space closing brace instead of a column-zero one."""
    start = src.index(start_marker)
    end = src.index("\n    }\n", start)
    return src[start:end]


def cpp_constant(src, name):
    marker = "constexpr int %s = " % name
    start = src.index(marker) + len(marker)
    digits = ""
    for ch in src[start:]:
        if not ch.isdigit():
            break
        digits += ch
    assert digits, "constant %s not found/not numeric" % name
    return int(digits)


class TestReloadBackoffK2(unittest.TestCase):
    """K2: backoff may only reset on validated traffic, never on a bare load."""

    def setUp(self):
        with open(CPP) as f:
            self.src = strip_cpp_comments(f.read())

    def test_reloadnow_never_resets_the_backoff(self):
        body = function_body(self.src, "void KWinEventBridge::reloadNow()")
        self.assertNotIn("m_reloadBackoffMs", body,
                         "reloadNow() must not reset the reload backoff: a load "
                         "KWin merely accepted is not healthy traffic, and the "
                         "reset pinned the retry period at the minimum through a "
                         "persistent post-load desync")

    def test_snapshot_deadline_never_resets_the_backoff(self):
        body = function_body(self.src,
                             "void KWinEventBridge::handleSnapshotDeadline()")
        self.assertNotIn("m_reloadBackoffMs", body,
                         "a silent successful load must back off, not restart "
                         "the reload delay at the minimum")

    def test_only_reset_is_healthy_traffic_in_record(self):
        # exactly one reset in the whole plugin
        starts = []
        pos = 0
        while True:
            i = self.src.find("m_reloadBackoffMs = kReloadBackoffMinMs", pos)
            if i < 0:
                break
            starts.append(i)
            pos = i + 1
        self.assertEqual(len(starts), 1,
                         "expected exactly one backoff reset, found %d" % len(starts))
        record_body = function_body(self.src, "QString KWinEventBridge::record(")
        self.assertIn("m_reloadBackoffMs = kReloadBackoffMinMs", record_body,
                      "the single reset must live in record(), i.e. behind the "
                      "sender/generation/sequence validation")
        # ... and it must be reached only for an ACCEPTED record (after the
        # sequence gate, not before it).
        self.assertGreater(record_body.index("m_reloadBackoffMs = kReloadBackoffMinMs"),
                           record_body.index("if (seq != m_lastSeq + 1)"))

    def test_schedule_reload_arms_before_doubling_and_clamps(self):
        body = function_body(self.src, "void KWinEventBridge::scheduleReload()")
        self.assertIn("if (m_reloadQueued)", body,
                      "a queued reload must not be re-armed (no duplicate timers)")
        arm = body.index("m_reloadTimer->start(m_reloadBackoffMs);")
        bump = body.index("m_reloadBackoffMs = qMin(m_reloadBackoffMs * 2, kReloadBackoffMaxMs);")
        self.assertLess(arm, bump,
                        "the current delay must be armed before doubling, "
                        "otherwise the first retry skips a step")
        self.assertIn("resetStreamState();", body)

    def test_backoff_walks_to_the_cap_and_recovers_on_healthy_traffic(self):
        # Derived model of the two statements asserted above (this is arithmetic
        # over the real constants, NOT a runtime measurement).
        lo = cpp_constant(self.src, "kReloadBackoffMinMs")
        hi = cpp_constant(self.src, "kReloadBackoffMaxMs")
        self.assertLess(lo, hi)

        def simulate(failures, healthy_after=None):
            backoff, delays = lo, []
            for i in range(failures):
                delays.append(backoff)
                backoff = min(backoff * 2, hi)
                if healthy_after is not None and i == healthy_after:
                    backoff = lo  # an accepted record resets it
            return delays

        failed_cycles = simulate(12)
        self.assertEqual(failed_cycles[:6], [200, 400, 800, 1600, 3200, 5000],
                         "unsuccessful reload cycles must grow exponentially "
                         "into the cap")
        self.assertEqual(set(failed_cycles[5:]), {hi},
                         "the delay must saturate at the cap and stay there")
        self.assertTrue(all(lo <= d <= hi for d in failed_cycles))
        recovered = simulate(12, healthy_after=2)
        self.assertEqual(recovered[3], lo,
                         "healthy traffic must restore the minimum delay")
        self.assertNotEqual(failed_cycles[3], lo,
                            "a healthy-free failure streak must never sit at "
                            "the minimum")


class TestSynchronousDbusBoundsK1(unittest.TestCase):
    """K1: no QDBusInterface introspection, and a bounded load SEQUENCE."""

    def setUp(self):
        with open(CPP) as f:
            self.raw = f.read()
        self.src = strip_cpp_comments(self.raw)

    def test_no_qdbusinterface_anywhere(self):
        self.assertNotIn("QDBusInterface", self.src,
                         "QDBusInterface's constructor performs an implicit "
                         "synchronous Introspect that setTimeout() cannot bound")
        self.assertNotIn("#include <QDBusInterface>", self.raw)

    def test_no_bare_settimeout_calls(self):
        self.assertNotIn("setTimeout(", self.src,
                         "the old setTimeout() gave a false impression of a "
                         "bounded call sequence")

    def test_every_kwin_call_goes_through_the_bounded_helper(self):
        body = function_body(self.src, "bool KWinEventBridge::loadScriptIntoKWin()")
        self.assertEqual(body.count("boundedKWinCall("), 3,
                         "unloadScript + loadScript + run")
        self.assertEqual(
            function_body(self.src, "void KWinEventBridge::stop()")
            .count("boundedKWinCall("), 1)
        # the helper itself is the only place that blocks, with an explicit
        # per-call timeout
        helper = function_body(self.src, "QDBusMessage boundedKWinCall(")
        self.assertIn("QDBusMessage::createMethodCall(", helper)
        self.assertIn("bus.call(call, QDBus::Block, timeoutMs)", helper)
        self.assertIn("setArguments(args)", helper)

    def test_load_sequence_has_a_total_budget(self):
        body = function_body(self.src, "bool KWinEventBridge::loadScriptIntoKWin()")
        self.assertIn("QElapsedTimer", body)
        self.assertIn("kLoadBudgetMs", body)
        # one budget decision per call, and the value checked is the value
        # passed (see TestPositiveDbusBudgetR3 for the executed arithmetic)
        self.assertEqual(body.count("nextCallMs();"), 3)
        self.assertEqual(body.count("qsbridge::boundedCallTimeoutMs("), 1)
        budget = cpp_constant(self.raw, "kLoadBudgetMs")
        per_call = cpp_constant(self.raw, "kDbusTimeoutMs")
        self.assertLessEqual(per_call, budget,
                             "a single call may not exceed the sequence budget")
        self.assertLess(budget, per_call * 3,
                        "the budget must actually be tighter than the naive "
                        "sum of the three per-call timeouts")

    def test_replies_are_validated_without_dbusreply(self):
        body = function_body(self.src, "bool KWinEventBridge::loadScriptIntoKWin()")
        self.assertIn("QDBusMessage::ReplyMessage", body)
        self.assertIn("scriptid < 0".replace("scriptid", "scriptId"), body,
                      "a negative script id must still fail the load")
        self.assertIn("if (!bus.isConnected())", body)
        # error/timeout replies now fail exactly where QDBusReply::isValid did
        self.assertEqual(body.count("loaded.type() != QDBusMessage::ReplyMessage"), 1)
        self.assertEqual(body.count("ran.type() != QDBusMessage::ReplyMessage"), 1)


class TestSnapshotReadinessLayersK3(unittest.TestCase):
    """K3: transport, load, snapshot and per-capability proofs are separate."""

    def setUp(self):
        with open(WS_QML) as f:
            self.qml = f.read()
        with open(CPP) as f:
            self.cpp = strip_cpp_comments(f.read())
        with open(CPP_H) as f:
            self.hdr = f.read()

    def test_plugin_exposes_the_layers_separately(self):
        self.assertIn("Q_PROPERTY(bool scriptLoaded READ scriptLoaded "
                      "NOTIFY scriptLoadedChanged)", self.hdr)
        self.assertIn("Q_PROPERTY(bool snapshotSeen READ snapshotSeen "
                      "NOTIFY snapshotSeenChanged)", self.hdr)
        # active/connected stay untouched (protocol/QML compatibility)
        self.assertIn("Q_PROPERTY(bool active READ active NOTIFY activeChanged)",
                      self.hdr)
        self.assertIn("Q_PROPERTY(bool connected READ connected "
                      "NOTIFY connectedChanged)", self.hdr)
        self.assertNotIn("Q_PROPERTY(bool ready", self.hdr,
                         "no combined flag: consumers compose the layers, so the "
                         "composition cannot drift from the plugin")

    def test_snapshot_proof_cannot_come_from_the_envelope_alone(self):
        # R2 refinement of K3/K5: an envelope-validated snapshot is necessary
        # but not sufficient. The plugin only proves readiness when the consumer
        # confirms it APPLIED the payload, which is after sender/generation/
        # sequence validation here and after the merge layer's own validation.
        record = function_body(self.cpp, "QString KWinEventBridge::record(")
        self.assertNotIn("m_snapshotSeen = true;", record)
        note = function_body(self.cpp, "void KWinEventBridge::noteSnapshotApplied()")
        self.assertIn("m_snapshotSeen = true;", note)
        # the note is only possible for a stream the plugin accepted records of
        self.assertIn("if (!m_active || m_reloadQueued)", note)
        # and the consumer only notes after applyBatch reported a snapshot
        qml_src = self.qml
        grant = qml_body(qml_src, "function handleBridgeBatch(jsonArray) {")
        self.assertGreater(grant.index("bridgeLoader.item.noteSnapshotApplied();"),
                           grant.index("if (res.hasSnapshot"))

    def test_every_invalidation_path_clears_the_layers(self):
        # reload / desync / owner change / teardown all funnel through
        # resetStreamState(), which owns the snapshot layer.
        body = function_body(self.cpp, "void KWinEventBridge::resetStreamState()")
        self.assertIn("m_snapshotSeen = false;", body)
        self.assertIn("m_snapshotTimer->stop();", body)
        reload_body = function_body(self.cpp, "void KWinEventBridge::reloadNow()")
        self.assertIn("resetStreamState();", reload_body)
        self.assertLess(reload_body.index("resetStreamState();"),
                        reload_body.index("if (!loadScriptIntoKWin())"),
                        "a new generation must start unproven")
        owner_body = function_body(
            self.cpp, "void KWinEventBridge::handleKWinOwnerChanged(")
        self.assertIn("setScriptLoaded(false);", owner_body)
        self.assertIn("resetStreamState();", owner_body)
        self.assertIn("scheduleReload();", owner_body)
        stop_body = function_body(self.cpp, "void KWinEventBridge::stop()")
        self.assertIn("resetStreamState();", stop_body)
        self.assertIn("setScriptLoaded(false);", stop_body)

    def test_owner_changes_never_reload_directly_or_stack_timers(self):
        # Rapid owner churn (KWin restart while reloading) must funnel through
        # the single queued reload, never a second synchronous reloadNow().
        owner_body = function_body(
            self.cpp, "void KWinEventBridge::handleKWinOwnerChanged(")
        self.assertNotIn("reloadNow(", owner_body)
        sched = function_body(self.cpp, "void KWinEventBridge::scheduleReload()")
        self.assertIn("if (m_reloadQueued)", sched)

    def test_windowservice_gate_requires_snapshot_arrival(self):
        self.assertIn(
            "readonly property bool bridgeActive: root.bridgeTransportActive\n"
            "        && root.bridgeSnapshotSeen", self.qml)
        # the old transport-only definition is gone
        self.assertNotIn("readonly property bool bridgeActive: bridgeLoader.item !== null",
                         self.qml)
        self.assertIn("property bool bridgeSnapshotSeen: false", self.qml)
        # scriptLoaded is read undefined-tolerantly (older plugin binaries)
        self.assertIn("bridgeLoader.item.scriptLoaded === true", self.qml)

    def test_desync_and_transport_loss_invalidate_snapshot_readiness(self):
        desync_start = self.qml.index("function onDesynchronized(reason) {")
        desync = self.qml[desync_start:desync_start + 1400]
        self.assertIn("root.bridgeSnapshotSeen = false;", desync)
        loss_start = self.qml.index("onBridgeTransportActiveChanged: {")
        loss = self.qml[loss_start:loss_start + 400]
        self.assertIn("root.bridgeSnapshotSeen = false;", loss)
        # invalidation keys off the transport layer, never off the derived
        # bridgeActive flag whose value it recomputes (no circular dependency)
        self.assertNotIn("if (!root.bridgeActive)", loss)

    def test_snapshot_arrival_grants_readiness_from_records_not_claims(self):
        apply = qml_body(self.qml, "function handleBridgeBatch(jsonArray) {")
        # The grant is derived from the applied batch through the tested pure
        # transition (behaviour covered by
        # TestSnapshotApplicationConsistencyR2), never by an inline assumption.
        self.assertIn("const next = BridgeRecords.nextReadiness(", apply)
        self.assertIn("snapshotSeen: root.bridgeSnapshotSeen,", apply)
        self.assertIn("root.bridgeSnapshotSeen = next.snapshotSeen;", apply)
        # No circular gate: record application itself must never depend on the
        # readiness flag it produces (bridgeActiveEvents/OutputEvents are the
        # per-capability flags, not the readiness gate, so match the bare flag).
        bare_gate = re.search(r"root\.bridgeActive(?!Events|Changed|=)", apply)
        self.assertIsNone(bare_gate,
                          "handleBridgeBatch must not gate on the readiness it "
                          "produces: " + (bare_gate.group(0) if bare_gate else ""))
        # The flag is written in exactly one place in this handler.
        self.assertEqual(self.qml.count("root.bridgeSnapshotSeen = next.snapshotSeen;"), 1)

    def test_fallback_consumers_still_key_off_bridge_active(self):
        for needed in (
                "if (!root.isLiveKWinSession || root.bridgeActive) return;",
                "if (exitCode === 0 && !root.bridgeActive",
                "if (!root.bridgeActive || !root.bridgeActiveEvents) {",
                "running: root.bridgeActive && KWinService.isKWin && root.outputsOverride === null",
        ):
            self.assertIn(needed, self.qml, "consumer gate lost: " + needed)


class TestSnapshotArrivalDeadlineK5(unittest.TestCase):
    """K5: a successful load that delivers nothing must not stay trusted."""

    def setUp(self):
        with open(CPP) as f:
            self.src = strip_cpp_comments(f.read())

    def test_deadline_is_armed_only_after_a_successful_load(self):
        body = function_body(self.src, "void KWinEventBridge::reloadNow()")
        arm = body.index("m_snapshotTimer->start(kSnapshotArrivalMs);")
        load = body.index("if (!loadScriptIntoKWin())")
        self.assertGreater(arm, load,
                           "the arrival deadline belongs to an accepted load; "
                           "a failed load is already handled by scheduleReload")
        # exactly one arm site, so reloads cannot overlap deadlines
        self.assertEqual(self.src.count("m_snapshotTimer->start("), 1)

    def test_deadline_timer_is_single_shot_and_bound_once(self):
        ctor = function_body(self.src, "KWinEventBridge::KWinEventBridge(")
        self.assertIn("m_snapshotTimer = new QTimer(this);", ctor)
        self.assertIn("m_snapshotTimer->setSingleShot(true);", ctor)
        self.assertEqual(ctor.count("&KWinEventBridge::handleSnapshotDeadline"), 1)
        self.assertEqual(self.src.count("new QTimer(this)"), 3,
                         "flush + reload + snapshot: no retry timer may be added "
                         "per attempt")

    def test_deadline_is_cancelled_only_by_an_applied_snapshot(self):
        record = function_body(self.src, "QString KWinEventBridge::record(")
        self.assertNotIn("m_snapshotTimer->stop();", record,
                         "a rejected snapshot payload must not have been able "
                         "to disarm recovery")
        note = function_body(self.src, "void KWinEventBridge::noteSnapshotApplied()")
        self.assertIn("m_snapshotTimer->stop();", note)
        self.assertNotIn("m_reloadBackoffMs", note,
                         "confirming a snapshot must not touch the backoff")

    def test_deadline_handler_is_guarded_and_requeues_without_reset(self):
        body = function_body(self.src,
                             "void KWinEventBridge::handleSnapshotDeadline()")
        self.assertIn("if (!m_active || m_snapshotSeen)", body,
                      "a stale callback or an already-proven stream must not act")
        self.assertIn('emit desynchronized(QStringLiteral("no-snapshot"));', body)
        self.assertIn("scheduleReload();", body)
        # must not bypass the queue or run a second synchronous reload
        self.assertNotIn("reloadNow(", body)
        self.assertNotIn("m_reloadBackoffMs", body)

    def test_deadline_constant_is_bounded(self):
        with open(CPP) as f:
            src = f.read()
        deadline = cpp_constant(src, "kSnapshotArrivalMs")
        step = cpp_constant(src, "kReloadBackoffMinMs")
        self.assertLess(deadline, 30 * 1000,
                        "an unproven bridge must not stay trusted for long")
        self.assertGreater(deadline, step,
                           "the deadline must outlast at least one reload step "
                           "so a slow-but-healthy first snapshot is not chased")
        self.assertGreater(deadline, cpp_constant(src, "kDbusTimeoutMs"),
                           "the deadline must outlast the bounded load calls "
                           "themselves, otherwise it fires during the load")


class TestWindowSignalLifetimeK4(unittest.TestCase):
    """K4: per-window handler bookkeeping is bounded and duplicate-free.

    Executed against the REAL script template under node with multi-handler
    mock signals. This proves JS-side bookkeeping and record uniqueness; it
    says nothing about native Window lifetime (KWin owns those QObjects) and
    nothing about whether KWin's engine implements disconnect().
    """

    WORKSPACE_SIGNALS = 5   # windowAdded, windowRemoved, currentDesktopChanged,
                            # windowActivated, activeOutputChanged (protocol 2)

    def test_removal_releases_every_window_handler(self):
        steps = []
        for i in range(200):
            steps.append({"op": "add", "id": "{w-%d}" % i})
            steps.append({"op": "remove", "id": "{w-%d}" % i})
        records, stats = run_lifetime_script(2, steps, initial_windows=[])
        self.assertEqual(stats["total"], self.WORKSPACE_SIGNALS,
                         "window handlers must not outlive windowRemoved: %r" % stats)
        self.assertEqual(stats["workspace"], self.WORKSPACE_SIGNALS)
        # 200 add/update pairs + 200 removes + the initial snapshot
        self.assertEqual(len([r for r in records if r["type"] == "snapshot"]), 1)
        self.assertEqual(len([r for r in records if r["type"] == "remove"]), 200)
        self.assertEqual(len([r for r in records if r["type"] == "update"]), 200)

    def test_live_window_keeps_exactly_one_registration(self):
        _, stats = run_lifetime_script(
            2, [{"op": "add", "id": "{w-1}"}], initial_windows=[])
        self.assertEqual(stats["total"], self.WORKSPACE_SIGNALS + 8)

    def test_readded_window_emits_one_update_per_signal(self):
        # The identity is removed and later reintroduced as the SAME Window
        # object: the superseded handlers must not double-emit.
        records, stats = run_lifetime_script(
            2,
            [{"op": "add", "id": "{w-1}"},
             {"op": "keepRemoved", "id": "{w-1}"},
             {"op": "addSame", "id": "{w-1}"},
             {"op": "fire", "id": "{w-1}", "signal": "frameGeometryChanged"}],
            initial_windows=[])
        # add -> update, re-add -> update, fired signal -> exactly ONE update
        # (the superseded handler stays silent)
        updates = [r for r in records if r["type"] == "update"]
        self.assertEqual(len(updates), 3,
                         "add + re-add + one fired signal: " + json.dumps(records))
        self.assertEqual(stats["total"], self.WORKSPACE_SIGNALS + 8,
                         "the stale registration must be disconnected: %r" % stats)

    def test_no_duplicates_without_disconnect_support(self):
        # An engine whose signals cannot disconnect: the epoch guard alone has
        # to keep the stream duplicate-free.
        records, stats = run_lifetime_script(
            2,
            [{"op": "add", "id": "{w-1}"},
             {"op": "keepRemoved", "id": "{w-1}"},
             {"op": "addSame", "id": "{w-1}"},
             {"op": "fire", "id": "{w-1}", "signal": "minimizedChanged"}],
            disconnect_supported=False, initial_windows=[])
        # disconnect() unavailable => both registrations are still connected...
        self.assertEqual(stats["total"], self.WORKSPACE_SIGNALS + 16,
                         "this case must really exercise the epoch guard: %r" % stats)
        # ...yet the fired signal still produces exactly one record
        updates = [r for r in records if r["type"] == "update"]
        self.assertEqual(len(updates), 3,
                         "exactly one update per live registration: "
                         + json.dumps(records))

    def test_handlers_of_a_removed_window_are_inert(self):
        # Fire every handler ever connected for a window that is gone: the
        # model of a stale callback after removal.
        _, stats = run_lifetime_script(
            2, [{"op": "add", "id": "{w-1}"}], initial_windows=[])
        self.assertEqual(stats["total"], self.WORKSPACE_SIGNALS + 8)
        records, _ = run_lifetime_script(
            2,
            [{"op": "add", "id": "{w-1}"},
             {"op": "keepRemoved", "id": "{w-1}"},
             {"op": "fireStale", "id": "{w-1}", "signal": "frameGeometryChanged"},
             {"op": "fireStale", "id": "{w-1}", "signal": "minimizedChanged"},
             {"op": "fireStale", "id": "{w-1}", "signal": "desktopsChanged"}],
            disconnect_supported=False, initial_windows=[])
        types = [r["type"] for r in records]
        self.assertEqual(types.count("update"), 1,
                         "only the add-time update may exist: " + json.dumps(records))
        self.assertEqual(types.count("remove"), 1)

    def test_churn_does_not_grow_the_workspace_registrations(self):
        steps = []
        for i in range(500):
            steps.append({"op": "add", "id": "{w-%d}" % i})
            steps.append({"op": "remove", "id": "{w-%d}" % i})
        steps.append({"op": "add", "id": "{keep}"})
        _, stats = run_lifetime_script(2, steps, initial_windows=[])
        self.assertEqual(stats["workspace"], self.WORKSPACE_SIGNALS,
                         "workspace-level handlers must be constant: %r" % stats)
        self.assertEqual(stats["total"], self.WORKSPACE_SIGNALS + 8)

    def test_lifetime_hygiene_does_not_change_protocol_v1_output(self):
        # The K4 bookkeeping change must not alter a single record or sequence
        # number for an old plugin (protocol gate still rules).
        records, _ = run_lifetime_script(
            "none",
            [{"op": "add", "id": "{w-1}"},
             {"op": "remove", "id": "{w-1}"}],
            initial_windows=[])
        self.assertEqual([r["type"] for r in records],
                         ["snapshot", "update", "remove"])
        self.assertEqual([r["seq"] for r in records], list(range(1, len(records) + 1)))

    def test_script_source_contracts(self):
        with open(JS) as f:
            src = f.read()
        self.assertIn("var windowConns = {};", src)
        self.assertIn("var windowEpochs = {};", src)
        self.assertIn("function unwatchWindow(uuid) {", src)
        self.assertIn("unwatchWindow(uuid);", src)
        # disconnect is always guarded, and its absence is survivable
        self.assertIn('typeof sig.disconnect === "function"', src)
        # the global list is workspace-level only now
        self.assertIn("(sink || connections).push([signal, handler]);", src)
        self.assertNotIn("connections.push([signal, handler]);", src)



# =============================================================================
# AB-003 REMEDIATION WAVE (review of f0b8c131) — R1..R4
#
# R1 direct KWin owner replacement          (control-flow contracts, C++)
# R2 snapshot acceptance / deadline / early  (BEHAVIORAL: real BridgeRecords.js
#    capability suppression                   under node + consumer contract)
# R3 strictly positive D-Bus budget          (BEHAVIORAL: compiled dbusbudget.h)
# R4 script cleanup ownership                (control-flow contracts, C++)
#
# Still no runtime: no Quickshell, no QML engine, no KWin, no D-Bus.
# =============================================================================

BRIDGE_RECORDS = os.path.join(REPO, "services/kwin", "BridgeRecords.js")
BUDGET_H = os.path.join(REPO, "services/kwin/bridge/dbusbudget.h")

# Executes the real merge module and the shipped readiness transition.
READINESS_DRIVER = r"""
const vm = require('vm'), fs = require('fs');
const ctx = {};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8')
                .replace(/^\.pragma.*$/m, ''), ctx);
const input = JSON.parse(process.argv[2]);
const res = ctx.applyBatch(input.states || {}, input.outputs || {}, input.payloads);
const prev = input.prev === undefined ? null : input.prev;
const next = ctx.nextReadiness(prev, res);
console.log(JSON.stringify({
    hasSnapshot: !!res.hasSnapshot,
    applied: res.applied,
    skipped: res.skipped,
    stateKeys: Object.keys(res.states),
    outputKeys: Object.keys(res.outputs),
    activeEvent: !!res.activeEvent,
    outputEvent: !!res.outputEvent,
    next: next
}));
"""

BUDGET_PROBE_CPP = r"""
#include "dbusbudget.h"
#include <cstdio>
#include <cstdlib>
int main(int argc, char **argv)
{
    if (argc != 4) return 2;
    const long long elapsed = strtoll(argv[1], nullptr, 10);
    const int budget = atoi(argv[2]);
    const int perCall = atoi(argv[3]);
    printf("%d\n", qsbridge::boundedCallTimeoutMs(elapsed, budget, perCall));
    return 0;
}
"""


def run_readiness_script(payloads, prev=None, states=None, outputs=None):
    """applyBatch + nextReadiness, run over the real modules under node."""
    payload = json.dumps({"payloads": payloads, "prev": prev,
                          "states": states or {}, "outputs": outputs or {}})
    p = subprocess.run(
        ["node", "-e", READINESS_DRIVER, BRIDGE_RECORDS, payload],
        capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def window_rec(uuid, **over):
    rec = {
        "uuid": uuid, "output": "DP-1", "minimized": False, "maximizeMode": 0,
        "maximized": False, "fullScreen": False, "keepAbove": False,
        "onAllDesktops": False, "specialWindow": False, "minimizable": True,
        "maximizable": True, "fullScreenable": True, "closeable": True,
        "moveable": True, "moveableAcrossScreens": True,
        "desktops": ["d1"], "x": 0, "y": 0, "width": 10, "height": 10,
    }
    rec.update(over)
    return rec


def find_return(stmts):
    """(unused helper placeholder kept out of the way)"""
    raise AssertionError("unreachable")


class TestSnapshotApplicationConsistencyR2(unittest.TestCase):
    """R2 behavioral: readiness follows what the merge layer APPLIED.

    Runs the real BridgeRecords.js (applyBatch + nextReadiness) under node, so
    the rule WindowService.qml executes is exercised, not searched for.
    """

    def test_rejected_snapshot_applies_nothing_and_proves_nothing(self):
        payloads = [
            {"v": 1, "gen": 7, "seq": 1, "type": "snapshot", "windows": "nope"},
            {"v": 1, "gen": 7, "seq": 2, "type": "active", "uuid": ""},
            {"v": 1, "gen": 7, "seq": 3, "type": "output", "name": "DP-1"},
        ]
        out = run_readiness_script(payloads, states={}, outputs={})
        self.assertFalse(out["hasSnapshot"],
                         "a snapshot without a windows array must not count "
                         "as applied: " + json.dumps(out))
        self.assertFalse(out["next"]["snapshotSeen"],
                         "a rejected snapshot must not establish authority")
        self.assertFalse(out["next"]["activeEvents"])
        self.assertFalse(out["next"]["outputEvents"])

    def test_one_bad_window_record_rejects_the_whole_snapshot(self):
        good = window_rec(UUID)
        bad = window_rec(UUID2)
        del bad["width"]
        states = {UUID: {"minimized": True}}
        outputs = {UUID: "DP-9"}
        out = run_readiness_script(
            [{"v": 1, "gen": 7, "seq": 1, "type": "snapshot",
              "windows": [good, bad]}],
            states=states, outputs=outputs)
        self.assertFalse(out["hasSnapshot"],
                         "snapshots apply atomically: one bad record rejects it")
        self.assertEqual(out["stateKeys"], [UUID],
                         "a rejected snapshot must not mutate cached state")
        self.assertEqual(out["outputKeys"], ["DP-9"] and [UUID])
        self.assertFalse(out["next"]["snapshotSeen"])

    def test_capability_records_before_any_snapshot_grant_nothing(self):
        # Confirmed premature-suppression path: standalone active/output
        # records arrive while no snapshot has been applied (e.g. the handshake
        # following a rejected snapshot). They must not widen KWinService's
        # 3 s active-output poll or suppress the active-window poll.
        out = run_readiness_script([
            {"v": 1, "gen": 7, "seq": 1, "type": "active", "uuid": ""},
            {"v": 1, "gen": 7, "seq": 2, "type": "output", "name": "DP-1"},
        ])
        self.assertTrue(out["activeEvent"] and out["outputEvent"],
                        "the records themselves are valid; only the grant is "
                        "withheld until a snapshot is applied")
        self.assertFalse(out["next"]["snapshotSeen"])
        self.assertFalse(out["next"]["activeEvents"])
        self.assertFalse(out["next"]["outputEvents"])

    def test_applied_snapshot_with_handshake_proves_everything(self):
        # Protocol-2 healthy path must stay exactly as effective as before.
        out = run_readiness_script([
            {"v": 1, "gen": 7, "seq": 1, "type": "snapshot",
             "desktop": "d1", "active": "", "windows": [window_rec(UUID)]},
            {"v": 1, "gen": 7, "seq": 2, "type": "active", "uuid": ""},
            {"v": 1, "gen": 7, "seq": 3, "type": "output", "name": "DP-1"},
        ])
        self.assertTrue(out["hasSnapshot"])
        self.assertEqual(out["next"],
                         {"snapshotSeen": True, "activeEvents": True,
                          "outputEvents": True})

    def test_records_after_an_applied_snapshot_still_prove_capabilities(self):
        proven = {"snapshotSeen": True, "activeEvents": False,
                  "outputEvents": False}
        out = run_readiness_script(
            [{"v": 1, "gen": 7, "seq": 9, "type": "active", "uuid": "{%s}" % UUID}],
            prev=proven, states={UUID: {}}, outputs={UUID: "DP-1"})
        self.assertTrue(out["next"]["snapshotSeen"])
        self.assertTrue(out["next"]["activeEvents"])
        self.assertFalse(out["next"]["outputEvents"],
                         "one capability must not grant the other")

    def test_fresh_snapshot_drops_previous_generation_proofs(self):
        stale = {"snapshotSeen": True, "activeEvents": True, "outputEvents": True}
        out = run_readiness_script(
            [{"v": 1, "gen": 8, "seq": 1, "type": "snapshot", "windows": []}],
            prev=stale, states={UUID: {}}, outputs={UUID: "DP-1"})
        self.assertTrue(out["hasSnapshot"])
        self.assertFalse(out["next"]["activeEvents"],
                         "a new generation invalidates the old handshake proof")
        self.assertFalse(out["next"]["outputEvents"])
        self.assertTrue(out["next"]["snapshotSeen"])

    def test_transition_is_total_and_does_not_mutate_inputs(self):
        empty = run_readiness_script([], prev=None)
        self.assertEqual(empty["next"],
                         {"snapshotSeen": False, "activeEvents": False,
                          "outputEvents": False})
        # non-snapshot batch over a proven stream keeps the proof
        proven = run_readiness_script(
            [{"v": 1, "gen": 7, "seq": 4, "type": "desktop", "desktop": "d2"}],
            prev={"snapshotSeen": True, "activeEvents": True,
                  "outputEvents": True})
        self.assertEqual(proven["next"],
                         {"snapshotSeen": True, "activeEvents": True,
                          "outputEvents": True})


class TestSnapshotProofIsConsumerConfirmedR2(unittest.TestCase):
    """R2: the plugin's deadline/readiness is driven by application, not envelope."""

    def setUp(self):
        with open(CPP) as f:
            self.src = strip_cpp_comments(f.read())
        with open(CPP_H) as f:
            self.hdr = f.read()

    def test_record_cannot_cancel_recovery_or_prove_readiness(self):
        body = function_body(self.src, "QString KWinEventBridge::record(")
        self.assertNotIn("m_snapshotTimer->stop();", body,
                         "an accepted snapshot ENVELOPE must not cancel the "
                         "arrival deadline: the merge layer may still reject it")
        self.assertNotIn("m_snapshotSeen = true;", body,
                         "an accepted snapshot envelope must not establish "
                         "readiness on the plugin side")

    def test_consumer_note_is_the_only_proving_path(self):
        body = function_body(self.src,
                             "void KWinEventBridge::noteSnapshotApplied()")
        self.assertIn("if (!m_active || m_reloadQueued)", body,
                      "a note belonging to a queued/new generation must not "
                      "prove the current stream")
        self.assertIn("m_snapshotTimer->stop();", body)
        self.assertIn("m_snapshotSeen = true;", body)
        self.assertEqual(
            self.src.count("m_snapshotSeen = true;"), 1,
            "exactly one place may prove snapshot readiness")
        self.assertEqual(
            self.src.count("m_snapshotTimer->stop();"), 3,
            "note + stream reset + stop() are the only stop sites")

    def test_note_is_not_reachable_from_the_bus(self):
        self.assertIn("Q_INVOKABLE void noteSnapshotApplied();", self.hdr)
        hdr_code = strip_cpp_comments(self.hdr)
        self.assertEqual(hdr_code.count("Q_SCRIPTABLE"), 1,
                         "record() must stay the only bus-exported method")
        self.assertIn("Q_SCRIPTABLE QString record(", self.hdr)
        self.assertNotIn("Q_SCRIPTABLE void noteSnapshotApplied", self.hdr)
        # exported as scriptable SLOTS only -> an invokable is not exported
        self.assertIn("QDBusConnection::ExportScriptableSlots", self.src)

    def test_windowservice_notes_only_an_applied_snapshot(self):
        apply = qml_body(self.qml_source(), "function handleBridgeBatch(jsonArray) {")
        note_at = apply.index("bridgeLoader.item.noteSnapshotApplied();")
        self.assertGreater(note_at, apply.index("if (res.hasSnapshot"),
                           "the note must follow an APPLIED snapshot only")
        self.assertIn('typeof bridgeLoader.item.noteSnapshotApplied === "function"',
                      apply, "plugin binaries predating the method must not throw")
        # readiness is derived from the tested pure transition, not inline guesses
        for needed in ("const next = BridgeRecords.nextReadiness(",
                       "root.bridgeSnapshotSeen = next.snapshotSeen;",
                       "root.bridgeActiveEvents = next.activeEvents;",
                       "root.bridgeOutputEvents = next.outputEvents;",
                       "KWinService.externalOutputEvents = next.outputEvents;"):
            self.assertIn(needed, apply, "readiness wiring lost: " + needed)
        self.assertNotIn("KWinService.externalOutputEvents = root.bridgeOutputEvents;",
                         apply, "the output poll must not be widened by an "
                                "ungated capability flag")

    def qml_source(self):
        with open(WS_QML) as f:
            return f.read()


class TestOwnerReplacementR1(unittest.TestCase):
    """R1: a direct owner replacement must invalidate without a disconnect hop."""

    def setUp(self):
        with open(CPP) as f:
            self.src = strip_cpp_comments(f.read())

    def owner_body(self):
        return function_body(
            self.src, "void KWinEventBridge::handleKWinOwnerChanged(")

    def test_same_owner_noise_does_not_reload(self):
        body = self.owner_body()
        self.assertIn("if (newOwner == m_kwinOwner && m_connected)", body,
                      "a duplicate watcher signal for the owner we are bound to "
                      "must not invalidate or reschedule anything")
        guard = body.index("if (newOwner == m_kwinOwner && m_connected)")
        assign = body.index("m_kwinOwner = newOwner;")
        self.assertLess(guard, assign)

    def test_replacement_path_invalidates_before_reloading(self):
        body = self.owner_body()
        tail = body[body.index("m_kwinOwner = newOwner;"):]
        for needed in ("resetStreamState();",
                       "setScriptLoaded(false);",
                       "m_scriptRegisteredInKWin = false;",
                       'emit desynchronized(QStringLiteral("kwin-owner-replaced"));',
                       "scheduleReload();"):
            self.assertIn(needed, tail,
                          "replacement path must invalidate/notify with " + needed)
        self.assertLess(tail.index("resetStreamState();"),
                        tail.index("scheduleReload();"),
                        "readiness must be gone before the coalesced reload runs")
        self.assertLess(tail.index('emit desynchronized(QStringLiteral("kwin-owner-replaced"));'),
                        tail.index("scheduleReload();"),
                        "consumers must be told before the reload starts")
        # coalescing preserved: exactly one scheduling call, no direct reload
        self.assertEqual(tail.count("scheduleReload();"), 1)
        self.assertNotIn("reloadNow(", tail)

    def test_desync_is_emitted_only_for_a_real_replacement(self):
        body = self.owner_body()
        # `replacement` must be computed from the owner we were bound to, i.e.
        # BEFORE the tracked owner is overwritten, otherwise every first
        # connection would look like a replacement.
        decided = body.index("const bool replacement = !m_kwinOwner.isEmpty();")
        assigned = body.index("m_kwinOwner = newOwner;")
        self.assertLess(decided, assigned)
        guard = body.index("if (replacement) {")
        emit = body.index('emit desynchronized(QStringLiteral("kwin-owner-replaced"));')
        self.assertGreater(emit, guard,
                           "the first owner after start() must not wipe "
                           "fallback-populated window state")
        self.assertLess(assigned, emit,
                        "the notification must go out for the NEW owner")

    def test_owner_paths_do_not_depend_on_an_intermediate_empty_state(self):
        body = self.owner_body()
        # The nonempty path never calls setConnected(false), i.e. it works
        # without ever seeing a disconnected hop.
        tail = body[body.index("m_kwinOwner = newOwner;"):]
        self.assertNotIn("setConnected(false)", tail)
        self.assertIn("setConnected(true);", tail)

    def test_windowservice_learns_through_the_desync_channel(self):
        # No new consumer wiring is required: the desync handler already drops
        # cached authority and every capability proof for any reason string.
        with open(WS_QML) as f:
            qml = f.read()
        start = qml.index("function onDesynchronized(reason) {")
        handler = qml[start:start + 1600]
        for needed in ("root.windowStates = {};", "root.windowOutputs = {};",
                       "root.bridgeSnapshotSeen = false;",
                       "root.bridgeActiveEvents = false;",
                       "root.bridgeOutputEvents = false;",
                       "KWinService.externalEventsActive = false;",
                       "KWinService.externalOutputEvents = false;"):
            self.assertIn(needed, handler, "desync handler must unprove " + needed)


class TestPositiveDbusBudgetR3(unittest.TestCase):
    """R3 behavioral: compile and EXECUTE the shipped budget arithmetic."""

    @classmethod
    def setUpClass(cls):
        cls.cxx = None
        for candidate in ("g++", "clang++"):
            path = shutil.which(candidate)
            if path:
                cls.cxx = path
                break
        if not cls.cxx or not os.path.exists(BUDGET_H):
            raise unittest.SkipTest("no C++ compiler or dbusbudget.h present")
        cls.tmp = tempfile.mkdtemp(prefix="ab003-budget-")
        src = os.path.join(cls.tmp, "probe.cpp")
        exe = os.path.join(cls.tmp, "probe")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(BUDGET_PROBE_CPP)
        built = subprocess.run(
            [cls.cxx, "-std=c++17", "-Wall", "-Werror",
             "-I", os.path.dirname(BUDGET_H), src, "-o", exe],
            capture_output=True, text=True, timeout=120)
        if built.returncode != 0:
            raise AssertionError("dbusbudget.h failed to compile:\n"
                                 + built.stdout + built.stderr)
        cls.exe = exe

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def probe(self, elapsed, budget, per_call):
        p = subprocess.run([self.exe, str(elapsed), str(budget), str(per_call)],
                           capture_output=True, text=True, timeout=30)
        assert p.returncode == 0, p.stderr
        return int(p.stdout.strip())

    def test_positive_capped_and_exhaustion_yields_zero(self):
        self.assertEqual(self.probe(0, 4000, 2000), 2000)
        self.assertEqual(self.probe(500, 4000, 2000), 2000)
        self.assertEqual(self.probe(3000, 4000, 2000), 1000)
        self.assertEqual(self.probe(3999, 4000, 2000), 1)
        self.assertEqual(self.probe(4000, 4000, 2000), 0,
                         "exactly at the budget the call must be aborted")
        self.assertEqual(self.probe(4001, 4000, 2000), 0)
        self.assertEqual(self.probe(10 ** 9, 4000, 2000), 0,
                         "a huge elapsed value must not wrap into a negative "
                         "timeout (Qt would apply its 25 s default)")

    def test_never_negative_never_above_per_call(self):
        for elapsed in range(0, 5000, 37):
            value = self.probe(elapsed, 4000, 2000)
            self.assertTrue(value == 0 or 0 < value <= 2000,
                            "elapsed=%d produced %d" % (elapsed, value))

    def test_degenerate_inputs_are_refused(self):
        self.assertEqual(self.probe(0, 0, 2000), 0)
        self.assertEqual(self.probe(0, -5, 2000), 0)
        self.assertEqual(self.probe(0, 4000, 0), 0)
        self.assertEqual(self.probe(0, 4000, -1), 0,
                         "a non-positive per-call ceiling must never reach "
                         "QDBusConnection::call()")

    def test_plugin_uses_the_single_shared_helper(self):
        with open(CPP) as f:
            src = strip_cpp_comments(f.read())
        body = function_body(src, "bool KWinEventBridge::loadScriptIntoKWin()")
        self.assertIn('#include "dbusbudget.h"', src)
        self.assertEqual(body.count("qsbridge::boundedCallTimeoutMs("), 1,
                         "one shared computation, evaluated per call")
        self.assertNotIn("budgetLeft(", body)
        self.assertNotIn("callCeiling(", body)
        self.assertNotIn("qMin(kDbusTimeoutMs", body)
        # each call: check the SAME value that is then passed
        for var in ("unloadMs", "loadMs", "runMs"):
            self.assertEqual(body.count("const int %s = nextCallMs();" % var), 1)
            self.assertIn("if (%s <= 0)" % var, body)
        # each variable appears exactly three times: computed, checked, passed
        # (word-boundary match: "loadMs" is a substring of "unloadMs")
        for var in ("unloadMs", "loadMs", "runMs"):
            hits = re.findall(r"\b%s\b" % var, body)
            self.assertEqual(len(hits), 3,
                             "%s must be computed once, checked once, passed "
                             "once (found %d)" % (var, len(hits)))
        self.assertEqual(body.count("boundedKWinCall("), 3)


class TestScriptCleanupOwnershipR4(unittest.TestCase):
    """R4: the unload obligation survives readiness, and only ours is unloaded."""

    def setUp(self):
        with open(CPP) as f:
            self.src = strip_cpp_comments(f.read())

    def test_obligation_is_recorded_before_run(self):
        body = function_body(self.src, "bool KWinEventBridge::loadScriptIntoKWin()")
        set_at = body.index("m_scriptRegisteredInKWin = true;")
        self.assertGreater(set_at, body.index("const int scriptId ="),
                           "only a loadScript that returned an id registers "
                           "an obligation")
        self.assertLess(set_at, body.index("const int runMs = nextCallMs();"),
                        "a loadScript accepted but a run that fails or times "
                        "out must still leave the unload obligation recorded")
        self.assertLess(set_at, body.index("setScriptLoaded(true);"),
                        "cleanup ownership must not depend on readiness")

    def test_stop_unloads_on_obligation_not_on_readiness(self):
        body = function_body(self.src, "void KWinEventBridge::stop()")
        self.assertIn("if (m_scriptRegisteredInKWin && m_connected)", body)
        self.assertNotIn("if (m_scriptLoaded && m_connected)", body,
                         "a partially loaded script would have been left "
                         "resident in KWin")
        self.assertIn("if (unloaded.type() == QDBusMessage::ReplyMessage)", body)
        self.assertIn("m_scriptRegisteredInKWin = false;", body)

    def test_unload_only_ever_targets_our_stable_plugin_name(self):
        unload_sites = [m.start() for m in
                        __import__("re").finditer(r"QStringLiteral\(\"unloadScript\"\)",
                                                  self.src)]
        self.assertEqual(len(unload_sites), 2,
                         "one in the reload cycle, one in stop()")
        for pos in unload_sites:
            window = self.src[pos - 320:pos + 60]
            self.assertIn("{m_pluginName}", window,
                          "we must never unload a script name we do not own")

    def test_owner_changes_drop_the_old_instances_obligation(self):
        body = function_body(
            self.src, "void KWinEventBridge::handleKWinOwnerChanged(")
        self.assertEqual(body.count("m_scriptRegisteredInKWin = false;"), 2,
                         "both the owner-lost and the owner-replaced path must "
                         "drop an obligation that died with that KWin instance")

    def test_reset_cycle_clears_the_flag_only_after_a_successful_unload(self):
        body = function_body(self.src, "bool KWinEventBridge::loadScriptIntoKWin()")
        clear_at = body.index("m_scriptRegisteredInKWin = false;")
        self.assertGreater(clear_at,
                           body.index("const QDBusMessage unloaded ="),
                           "the flag may only be cleared once KWin confirmed")
        self.assertLess(clear_at, body.index("const int loadMs = nextCallMs();"),
                        "and before a new instance could be registered")


class TestReadinessModuleContractR2(unittest.TestCase):
    """The readiness rule lives in exactly one place."""

    def test_next_readiness_is_declared_once_and_used_by_qml(self):
        with open(BRIDGE_RECORDS) as f:
            js = f.read()
        self.assertEqual(js.count("function nextReadiness(prev, res)"), 1)
        with open(WS_QML) as f:
            qml = f.read()
        self.assertEqual(qml.count("BridgeRecords.nextReadiness("), 1,
                         "no second inline copy of the readiness rule in QML")
        # the QML keeps no independent grant of the capability flags
        apply = qml_body(qml, "function handleBridgeBatch(jsonArray) {")
        self.assertNotIn("root.bridgeActiveEvents = true;", apply)
        self.assertNotIn("root.bridgeOutputEvents = true;", apply)

if __name__ == "__main__":
    unittest.main()
