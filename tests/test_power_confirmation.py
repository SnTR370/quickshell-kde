#!/usr/bin/env python3
"""
AB-003 Task 1 & Remediation Task 3: Native KDE power confirmation safety tests.

SAFE: executes pure SessionActions.js dispatch, request-ownership, and outcome
logic under Node vm, checks static contracts across all three UI entry points
(PowerPopup, SessionRow, LauncherWindow) and SessionService, and runs qmllint.

Zero real D-Bus calls, zero host service activation, zero power/session
actions are ever executed.
"""
import json
import os
import shutil
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SESSION_ACTIONS_JS = os.path.join(REPO, "services/core/SessionActions.js")
SESSION_SERVICE_QML = os.path.join(REPO, "services/core/SessionService.qml")
POWER_POPUP_QML = os.path.join(REPO, "modules/bar/PowerPopup.qml")
SESSION_ROW_QML = os.path.join(REPO, "modules/controlcenter/SessionRow.qml")
LAUNCHER_WINDOW_QML = os.path.join(REPO, "modules/launcher/LauncherWindow.qml")

NODE_DRIVER = r"""
const fs = require('fs');
const vm = require('vm');
const src = fs.readFileSync(process.argv[1], 'utf8').replace(/^\.pragma.*$/m, '');
const ctx = {};
vm.createContext(ctx);
vm.runInContext(src, ctx);

const input = JSON.parse(process.argv[2]);
const out = {};

if (input.op === 'commands') {
    out.logout = ctx.buildConfirmationCommand('logout');
    out.reboot = ctx.buildConfirmationCommand('reboot');
    out.shutdown = ctx.buildConfirmationCommand('shutdown');
    out.uppercase = ctx.buildConfirmationCommand('  SHUTDOWN  ');
    out.lock = ctx.buildConfirmationCommand('lock');
    out.unknown = ctx.buildConfirmationCommand('poweroff');
    out.directChecks = {
        logoutCmd: ctx.isDirectShutdownCommand(ctx.buildConfirmationCommand('logout')),
        rebootCmd: ctx.isDirectShutdownCommand(ctx.buildConfirmationCommand('reboot')),
        shutdownCmd: ctx.isDirectShutdownCommand(ctx.buildConfirmationCommand('shutdown')),
        legacyShutdown: ctx.isDirectShutdownCommand(['qdbus6', 'org.kde.Shutdown', '/Shutdown', 'org.kde.Shutdown.logoutAndShutdown']),
        legacyReboot: ctx.isDirectShutdownCommand(['qdbus6', 'org.kde.Shutdown', '/Shutdown', 'org.kde.Shutdown.logoutAndReboot']),
        legacyLogout: ctx.isDirectShutdownCommand(['qdbus6', 'org.kde.Shutdown', '/Shutdown', 'org.kde.Shutdown.logout']),
        systemctlPoweroff: ctx.isDirectShutdownCommand(['systemctl', 'poweroff']),
    };
} else if (input.op === 'dispatch') {
    const calls = [];
    const feedbacks = [];
    const opts = {
        dryRun: !!input.dryRun,
        testModeEnv: input.testModeEnv,
        promptInFlight: !!input.promptInFlight,
        onFeedback: fb => feedbacks.push(fb),
    };
    if (input.runnerMode === 'ok') {
        opts.runConfirmation = (cmd, act) => { calls.push({ kind: 'confirm', cmd, act }); return true; };
    } else if (input.runnerMode === 'return_false') {
        opts.runConfirmation = (cmd, act) => { calls.push({ kind: 'confirm', cmd, act }); return false; };
    } else if (input.runnerMode === 'throw') {
        opts.runConfirmation = (cmd, act) => { calls.push({ kind: 'confirm', cmd, act }); throw new Error('spawn ENOENT qdbus6'); };
    }
    opts.runLock = () => calls.push({ kind: 'lock' });
    opts.runSettings = () => calls.push({ kind: 'settings' });
    opts.runSuspend = () => calls.push({ kind: 'suspend' });
    opts.runHibernate = () => calls.push({ kind: 'hibernate' });

    out.result = ctx.dispatchAction(input.action, opts);
    out.calls = calls;
    out.feedbacks = feedbacks;
    if (feedbacks.length > 0) {
        out.notifyCmd = ctx.buildFailureNotificationCommand(feedbacks[0]);
    }
} else if (input.op === 'outcome') {
    out.outcome = ctx.handleConfirmationOutcome(
        input.action,
        input.exitCode,
        input.exitStatus,
        input.stderrText
    );
    if (out.outcome.feedback) {
        out.notifyCmd = ctx.buildFailureNotificationCommand(out.outcome.feedback);
    }
} else if (input.op === 'lifecycle') {
    const state = ctx.createPromptState();
    const steps = [];
    for (const ev of input.events) {
        if (ev.type === 'begin') {
            const reqId = ctx.beginPromptRequest(state, ev.action);
            steps.push({ ev, reqId, state: JSON.parse(JSON.stringify(state)) });
        } else if (ev.type === 'settle') {
            const res = ctx.settlePromptRequest(state, ev.requestId, ev.event);
            const notifyCmd = res.feedback ? ctx.buildFailureNotificationCommand(res.feedback) : null;
            steps.push({ ev, res, notifyCmd, state: JSON.parse(JSON.stringify(state)) });
        }
    }
    out.steps = steps;
    out.finalState = state;
}

console.log(JSON.stringify(out));
"""


def run_node(payload):
    if shutil.which("node") is None:
        raise unittest.SkipTest("node is required for JS unit tests")
    proc = subprocess.run(
        ["node", "-e", NODE_DRIVER, SESSION_ACTIONS_JS, json.dumps(payload)],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node driver failed ({proc.returncode}): {proc.stderr}")
    return json.loads(proc.stdout)


def read_text(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class TestSessionActionsBehavior(unittest.TestCase):
    """Pure JS behavioral tests for native KDE LogoutPrompt dispatch and request ownership."""

    def test_confirmation_commands_use_exact_kde_logout_prompt_methods(self):
        res = run_node({"op": "commands"})
        self.assertEqual(
            res["logout"],
            ["qdbus6", "org.kde.LogoutPrompt", "/LogoutPrompt", "org.kde.LogoutPrompt.promptLogout"],
        )
        self.assertEqual(
            res["reboot"],
            ["qdbus6", "org.kde.LogoutPrompt", "/LogoutPrompt", "org.kde.LogoutPrompt.promptReboot"],
        )
        self.assertEqual(
            res["shutdown"],
            ["qdbus6", "org.kde.LogoutPrompt", "/LogoutPrompt", "org.kde.LogoutPrompt.promptShutDown"],
        )
        self.assertEqual(res["uppercase"], res["shutdown"])
        self.assertIsNone(res["lock"])
        self.assertIsNone(res["unknown"])

        # Defense-in-depth detector: prompt commands are safe, legacy direct calls are flagged
        checks = res["directChecks"]
        self.assertFalse(checks["logoutCmd"])
        self.assertFalse(checks["rebootCmd"])
        self.assertFalse(checks["shutdownCmd"])
        self.assertTrue(checks["legacyShutdown"])
        self.assertTrue(checks["legacyReboot"])
        self.assertTrue(checks["legacyLogout"])
        self.assertTrue(checks["systemctlPoweroff"])

    def test_logout_confirmation_dispatch(self):
        res = run_node({"op": "dispatch", "action": "logout", "runnerMode": "ok"})
        self.assertTrue(res["result"]["ok"])
        self.assertEqual(res["result"]["status"], "dispatched")
        self.assertEqual(res["result"]["outcome"], "dispatched")
        self.assertTrue(res["result"]["executed"])
        self.assertEqual(len(res["calls"]), 1)
        self.assertEqual(
            res["calls"][0]["cmd"],
            ["qdbus6", "org.kde.LogoutPrompt", "/LogoutPrompt", "org.kde.LogoutPrompt.promptLogout"],
        )
        self.assertEqual(res["feedbacks"], [])

    def test_restart_confirmation_dispatch(self):
        res = run_node({"op": "dispatch", "action": "reboot", "runnerMode": "ok"})
        self.assertTrue(res["result"]["ok"])
        self.assertEqual(res["result"]["status"], "dispatched")
        self.assertTrue(res["result"]["executed"])
        self.assertEqual(
            res["calls"][0]["cmd"],
            ["qdbus6", "org.kde.LogoutPrompt", "/LogoutPrompt", "org.kde.LogoutPrompt.promptReboot"],
        )

    def test_shutdown_confirmation_dispatch(self):
        res = run_node({"op": "dispatch", "action": "shutdown", "runnerMode": "ok"})
        self.assertTrue(res["result"]["ok"])
        self.assertEqual(res["result"]["status"], "dispatched")
        self.assertTrue(res["result"]["executed"])
        self.assertEqual(
            res["calls"][0]["cmd"],
            ["qdbus6", "org.kde.LogoutPrompt", "/LogoutPrompt", "org.kde.LogoutPrompt.promptShutDown"],
        )

    def test_unavailable_confirmation_service_fails_closed_with_feedback(self):
        for action in ("logout", "reboot", "shutdown"):
            for mode in ("missing", "return_false", "throw"):
                res = run_node({"op": "dispatch", "action": action, "runnerMode": mode})
                self.assertFalse(res["result"]["ok"], f"{action}/{mode} must fail closed")
                self.assertEqual(res["result"]["outcome"], "failed")
                self.assertFalse(res["result"]["executed"], f"{action}/{mode} must not mark executed")
                self.assertEqual(len(res["feedbacks"]), 1, f"{action}/{mode} must emit user feedback")
                fb = res["feedbacks"][0]
                self.assertEqual(fb["action"], action)
                self.assertEqual(fb["outcome"], "failed")
                self.assertIn("unavailable", fb["summary"].lower())
                self.assertIn("no fallback", fb["body"].lower())
                self.assertNotIn("org.kde.Shutdown", json.dumps(res["calls"]))
                self.assertEqual(res["notifyCmd"][0], "notify-send")

    def test_distinct_outcomes_acknowledged_failed_and_timeout_unknown(self):
        # 1. Exit 0 -> D-Bus method acknowledged (NOT user confirmation)
        res_ack = run_node({
            "op": "outcome",
            "action": "logout",
            "exitCode": 0,
            "exitStatus": 0,
            "stderrText": "",
        })
        self.assertTrue(res_ack["outcome"]["ok"])
        self.assertEqual(res_ack["outcome"]["outcome"], "acknowledged")
        self.assertIsNone(res_ack["outcome"]["feedback"])
        self.assertFalse(res_ack["outcome"]["fallbackExecuted"])
        self.assertFalse(res_ack["outcome"]["retried"])

        # 2. Non-zero exit -> definite failure, no fallback
        res_fail = run_node({
            "op": "outcome",
            "action": "shutdown",
            "exitCode": 2,
            "exitStatus": 0,
            "stderrText": "Service 'org.kde.LogoutPrompt' does not exist.\n",
        })
        self.assertFalse(res_fail["outcome"]["ok"])
        self.assertEqual(res_fail["outcome"]["outcome"], "failed")
        self.assertFalse(res_fail["outcome"]["fallbackExecuted"])
        self.assertFalse(res_fail["outcome"]["retried"])
        fb = res_fail["outcome"]["feedback"]
        self.assertEqual(fb["outcome"], "failed")
        self.assertEqual(fb["summary"], "Shut Down confirmation unavailable")
        self.assertIn("org.kde.LogoutPrompt", fb["body"])
        self.assertIn("no fallback shutdown or reboot was executed", fb["body"])
        self.assertEqual(res_fail["notifyCmd"][:6], ["notify-send", "-u", "critical", "-a", "QuickShell KDE", "-i"])
        self.assertEqual(res_fail["notifyCmd"][6], "dialog-error")

        # 3. Watchdog timeout -> outcome unknown (truthful feedback, does NOT claim KDE cancelled)
        res_timeout = run_node({
            "op": "lifecycle",
            "events": [
                {"type": "begin", "action": "shutdown"},
                {"type": "settle", "requestId": 1, "event": {"kind": "timeout", "stderrText": ""}},
            ],
        })
        step_begin = res_timeout["steps"][0]
        step_timeout = res_timeout["steps"][1]
        self.assertEqual(step_begin["state"]["lastOutcome"], "dispatched")
        self.assertTrue(step_timeout["res"]["settled"])
        self.assertFalse(step_timeout["res"]["ok"])
        self.assertEqual(step_timeout["res"]["outcome"], "timeout-unknown")
        self.assertFalse(step_timeout["res"]["fallbackExecuted"])
        self.assertFalse(step_timeout["res"]["retried"])
        tfb = step_timeout["res"]["feedback"]
        self.assertEqual(tfb["outcome"], "timeout-unknown")
        self.assertIn("timed out", tfb["summary"].lower())
        self.assertIn("unknown", tfb["summary"].lower())
        self.assertIn("unknown", tfb["body"].lower())
        self.assertIn("may still", tfb["body"].lower())
        self.assertIn("not retrying automatically", tfb["body"].lower())
        self.assertNotIn("cancelled", tfb["body"].lower())
        self.assertEqual(step_timeout["notifyCmd"][:7], [
            "notify-send", "-u", "normal", "-a", "QuickShell KDE", "-i", "dialog-warning",
        ])

    def test_stale_watchdog_exit_and_deferred_callbacks_cannot_settle_newer_request(self):
        # Request #1 starts, times out, then Request #2 starts.
        # Late onExited and late deferred FailedToStart callbacks from #1 MUST be ignored,
        # leaving Request #2 in flight until #2 itself settles cleanly as acknowledged.
        res = run_node({
            "op": "lifecycle",
            "events": [
                {"type": "begin", "action": "shutdown"},
                {"type": "settle", "requestId": 1, "event": {"kind": "timeout", "stderrText": ""}},
                # Request #2 starts after #1 timed out
                {"type": "begin", "action": "reboot"},
                # Stale onExited from Request #1 arrives while #2 is active -> ignored
                {"type": "settle", "requestId": 1, "event": {"kind": "exited", "exitCode": 1, "exitStatus": 0, "stderrText": "killed"}},
                # Stale deferred Qt.callLater failed-to-start from Request #1 -> ignored
                {"type": "settle", "requestId": 1, "event": {"kind": "failed-to-start", "stderrText": "stale"}},
                # Stale duplicate watchdog from Request #1 -> ignored
                {"type": "settle", "requestId": 1, "event": {"kind": "timeout", "stderrText": "stale"}},
                # Authoritative completion for Request #2 -> settles cleanly as acknowledged
                {"type": "settle", "requestId": 2, "event": {"kind": "exited", "exitCode": 0, "exitStatus": 0, "stderrText": ""}},
                # Stale late callback after #2 already settled -> ignored
                {"type": "settle", "requestId": 2, "event": {"kind": "failed-to-start", "stderrText": "late"}},
            ],
        })

        self.assertTrue(res["steps"][1]["res"]["settled"])
        self.assertEqual(res["steps"][1]["res"]["outcome"], "timeout-unknown")
        self.assertEqual(res["steps"][2]["reqId"], 2)

        # Steps 3, 4, 5 (all stale requestId=1) must be ignored while #2 remains inFlight
        for idx in (3, 4, 5):
            self.assertFalse(res["steps"][idx]["res"]["settled"], f"stale step {idx} settled newer request")
            self.assertTrue(res["steps"][idx]["res"]["stale"])
            self.assertTrue(res["steps"][idx]["state"]["inFlight"])
            self.assertEqual(res["steps"][idx]["state"]["activeRequestId"], 2)
            self.assertEqual(res["steps"][idx]["state"]["activeAction"], "reboot")

        # Step 6 settles #2 as acknowledged
        self.assertTrue(res["steps"][6]["res"]["settled"])
        self.assertEqual(res["steps"][6]["res"]["outcome"], "acknowledged")
        self.assertEqual(res["steps"][6]["res"]["action"], "reboot")

        # Step 7 (late callback for #2 after settlement) is ignored
        self.assertFalse(res["steps"][7]["res"]["settled"])
        self.assertTrue(res["steps"][7]["res"]["stale"])
        self.assertEqual(res["finalState"]["lastOutcome"], "acknowledged")
        self.assertFalse(res["finalState"]["inFlight"])

    def test_in_flight_prompt_blocks_overlapping_dispatch(self):
        res = run_node({
            "op": "dispatch",
            "action": "shutdown",
            "runnerMode": "ok",
            "promptInFlight": True,
        })
        self.assertFalse(res["result"]["ok"])
        self.assertEqual(res["result"]["status"], "busy")
        self.assertFalse(res["result"]["executed"])
        self.assertEqual(res["calls"], [])

    def test_test_mode_and_dry_run_isolation_block_all_actions(self):
        for action in ("logout", "reboot", "shutdown", "lock", "settings", "suspend", "hibernate"):
            res_env = run_node({
                "op": "dispatch",
                "action": action,
                "runnerMode": "ok",
                "testModeEnv": "1",
                "dryRun": False,
            })
            self.assertEqual(res_env["result"]["status"], "dry-run", f"{action} ignored QUICKSHELL_TEST_MODE=1")
            self.assertFalse(res_env["result"]["executed"])
            self.assertEqual(res_env["calls"], [], f"{action} executed runner under QUICKSHELL_TEST_MODE=1")
            self.assertEqual(res_env["feedbacks"], [])

            res_dry = run_node({
                "op": "dispatch",
                "action": action,
                "runnerMode": "ok",
                "testModeEnv": "",
                "dryRun": True,
            })
            self.assertEqual(res_dry["result"]["status"], "dry-run", f"{action} ignored dryRun=true")
            self.assertFalse(res_dry["result"]["executed"])
            self.assertEqual(res_dry["calls"], [], f"{action} executed runner under dryRun=true")
            self.assertEqual(res_dry["feedbacks"], [])

    def test_non_destructive_session_actions_preserved_and_unknown_rejected(self):
        for action in ("lock", "settings", "suspend", "hibernate"):
            res = run_node({"op": "dispatch", "action": action, "runnerMode": "ok"})
            self.assertTrue(res["result"]["ok"], f"{action} must stay supported")
            self.assertEqual(res["result"]["status"], "dispatched")
            self.assertEqual(res["calls"], [{"kind": action}])

        bad = run_node({"op": "dispatch", "action": "nuke", "runnerMode": "ok"})
        self.assertFalse(bad["result"]["ok"])
        self.assertEqual(bad["result"]["status"], "rejected")
        self.assertEqual(bad["calls"], [])


class TestPowerEntryPointsAndContracts(unittest.TestCase):
    """Static verification across all three UI entry points and SessionService."""

    def test_no_direct_org_kde_shutdown_anywhere_in_shell_qml(self):
        forbidden = (
            "org.kde.Shutdown",
            "logoutAndReboot",
            "logoutAndShutdown",
            "org.kde.Shutdown.logout",
        )
        offenders = []
        for root_dir in ("modules", "services", "components"):
            base = os.path.join(REPO, root_dir)
            for dirpath, _, filenames in os.walk(base):
                for fname in filenames:
                    if not fname.endswith(".qml"):
                        continue
                    fpath = os.path.join(dirpath, fname)
                    src = read_text(fpath)
                    for token in forbidden:
                        if token in src:
                            offenders.append(f"{os.path.relpath(fpath, REPO)} contains {token}")
        self.assertEqual(offenders, [], f"Direct shutdown bypass found: {offenders}")

    def test_power_popup_entry_point_wiring(self):
        src = read_text(POWER_POPUP_QML)
        self.assertIn("property bool dryRun: false", src)
        self.assertIn("signal sessionActionRequested(string action)", src)
        self.assertIn("SessionService.dispatch(action, root.dryRun)", src)
        for act in ('"lock"', '"logout"', '"reboot"', '"shutdown"'):
            self.assertIn(f"root.triggerSessionAction({act})", src)
        self.assertIn("SessionService.lastError", src)
        self.assertNotIn("Quickshell.execDetached", src)

    def test_session_row_entry_point_wiring(self):
        src = read_text(SESSION_ROW_QML)
        self.assertIn("property bool dryRun: false", src)
        self.assertIn("signal sessionActionRequested(string action)", src)
        self.assertIn("SessionService.dispatch(action, root.dryRun)", src)
        for act in ('"settings"', '"lock"', '"logout"', '"reboot"', '"shutdown"'):
            self.assertIn(f"root.dispatchSessionAction({act})", src)
        self.assertNotIn("Quickshell.execDetached", src)

    def test_launcher_window_entry_point_wiring(self):
        src = read_text(LAUNCHER_WINDOW_QML)
        self.assertIn("property bool dryRun: false", src)
        self.assertIn("signal sessionActionRequested(string action)", src)
        self.assertIn("SessionService.dispatch(action, root.dryRun)", src)
        self.assertIn("launcherWin.closeLauncher()", src)
        for act in ('"lock"', '"logout"', '"reboot"', '"shutdown"'):
            self.assertIn(f"launcherWin.dispatchSessionAction({act})", src)
        self.assertNotIn("Quickshell.execDetached", src)

    def test_session_service_contracts_and_registration(self):
        src = read_text(SESSION_SERVICE_QML)
        self.assertIn("SessionActions.dispatchAction", src)
        self.assertIn("SessionActions.beginPromptRequest", src)
        self.assertIn("SessionActions.settlePromptRequest", src)
        # Distinct truthful outcome signals (never falsely claims user confirmation on exit 0)
        self.assertIn("signal actionDispatched(string action, bool dryRun)", src)
        self.assertIn("signal promptAcknowledged(string action)", src)
        self.assertIn("signal actionFailed(string action, string summary, string detail)", src)
        self.assertIn("signal promptTimedOut(string action, string summary, string detail)", src)
        self.assertNotIn("actionConfirmed", src)
        # Request-id ownership across watchdog, onExited, and deferred Qt.callLater
        self.assertIn("property int activeRequestId: 0", src)
        self.assertIn("property int requestId: 0", src)
        self.assertIn("if (promptProc.activeRequestId !== reqId) return;", src)
        self.assertIn("Process {", src)
        self.assertIn("promptTimeoutTimer", src)
        self.assertIn("onStarted:", src)
        self.assertIn("onExited:", src)
        self.assertIn("onRunningChanged:", src)
        self.assertIn("Qt.callLater(", src)
        self.assertIn("if (!root.isTestMode(dryRun))", src)
        self.assertIn("KWinService.lockSession()", src)
        self.assertIn('KWinService.toggleKdeSettings("")', src)
        self.assertNotIn("org.kde.Shutdown", src)

        self.assertIn(
            "singleton SessionService 1.0 core/SessionService.qml",
            read_text(os.path.join(REPO, "services/qmldir")),
        )
        self.assertIn(
            "singleton SessionService 1.0 SessionService.qml",
            read_text(os.path.join(REPO, "services/core/qmldir")),
        )

    def test_qmllint_all_power_safety_qml_files(self):
        if shutil.which("qmllint") is None:
            self.skipTest("qmllint not available")
        files = [
            "services/core/SessionService.qml",
            "modules/bar/PowerPopup.qml",
            "modules/controlcenter/SessionRow.qml",
            "modules/launcher/LauncherWindow.qml",
        ]
        res = subprocess.run(
            ["qmllint"] + files,
            cwd=REPO,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(res.returncode, 0, f"qmllint failed:\n{res.stdout}\n{res.stderr}")


if __name__ == "__main__":
    unittest.main()
