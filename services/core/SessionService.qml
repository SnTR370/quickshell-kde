pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "../kwin"
import "Log.js" as Log
import "SessionActions.js" as SessionActions

// Shared session action dispatcher routing destructive actions (logout,
// reboot, shutdown) exclusively through KDE Plasma's native confirmation
// service (org.kde.LogoutPrompt /LogoutPrompt).
//
// Lives in a Singleton so closing PowerPopup, ControlCenter, or LauncherWindow
// on click does not destroy the in-flight qdbus6 Process before completion or
// failure feedback can be observed.
//
// Strictly separates outcomes:
//   - "dispatched":      confirmation request launched
//   - "dry-run":         suppressed by QUICKSHELL_TEST_MODE=1 or dryRun
//   - "acknowledged":    qdbus6 exited 0 (D-Bus method acknowledged; user may still cancel)
//   - "failed":          definite failure (FailedToStart, D-Bus error, non-zero/crash exit)
//   - "timeout-unknown": local watchdog expired; KDE may still handle the delivered request
//
// Never retries destructive requests automatically and never falls back to
// immediate unconfirmed shutdown or reboot calls.
Singleton {
    id: root

    property bool promptInFlight: false
    property int activePromptRequestId: 0
    property string activePromptAction: ""
    property string lastOutcome: "idle"
    property string lastErrorAction: ""
    property string lastErrorSummary: ""
    property string lastError: ""
    property var lastDispatchedCommand: []
    property var _promptState: SessionActions.createPromptState()

    signal actionDispatched(string action, bool dryRun)
    signal promptAcknowledged(string action)
    signal actionFailed(string action, string summary, string detail)
    signal promptTimedOut(string action, string summary, string detail)

    function isTestMode(dryRun) {
        return SessionActions.isTestMode(Quickshell.env("QUICKSHELL_TEST_MODE"), !!dryRun);
    }

    function confirmationCommandFor(action) {
        return SessionActions.buildConfirmationCommand(action);
    }

    function clearError() {
        root.lastErrorAction = "";
        root.lastErrorSummary = "";
        root.lastError = "";
    }

    function _syncPromptState() {
        root.promptInFlight = root._promptState.inFlight;
        root.activePromptRequestId = root._promptState.activeRequestId;
        root.activePromptAction = root._promptState.activeAction;
        root.lastOutcome = root._promptState.lastOutcome;
    }

    function _reportFeedback(feedback, dryRun) {
        if (!feedback) return;
        root.lastErrorAction = feedback.action || "";
        root.lastErrorSummary = feedback.summary || "";
        root.lastError = feedback.body || "";

        if (feedback.outcome === "timeout-unknown") {
            Log.warn("SessionService", root.lastErrorSummary + " — " + root.lastError);
            root.promptTimedOut(root.lastErrorAction, root.lastErrorSummary, root.lastError);
        } else {
            Log.error("SessionService", root.lastErrorSummary + " — " + root.lastError);
            root.actionFailed(root.lastErrorAction, root.lastErrorSummary, root.lastError);
        }

        if (!root.isTestMode(dryRun)) {
            Quickshell.execDetached(SessionActions.buildFailureNotificationCommand(feedback));
        }
    }

    function _settlePrompt(requestId, event) {
        const res = SessionActions.settlePromptRequest(root._promptState, requestId, event);
        if (!res.settled) {
            return;
        }
        promptTimeoutTimer.stop();
        promptTimeoutTimer.requestId = 0;
        root._syncPromptState();

        if (res.outcome === "acknowledged") {
            root.clearError();
            Log.info("SessionService", "KDE LogoutPrompt D-Bus call acknowledged for action: " + res.action);
            root.promptAcknowledged(res.action);
        } else if (res.feedback) {
            root._reportFeedback(res.feedback, false);
        }
    }

    function dispatch(action, dryRun) {
        const dry = !!dryRun;
        const result = SessionActions.dispatchAction(action, {
            dryRun: dry,
            testModeEnv: Quickshell.env("QUICKSHELL_TEST_MODE"),
            promptInFlight: root._promptState.inFlight || promptProc.running,
            runConfirmation: function(cmd, act) {
                root.clearError();
                const reqId = SessionActions.beginPromptRequest(root._promptState, act);
                root.lastDispatchedCommand = cmd;
                root._syncPromptState();
                promptProc.activeRequestId = reqId;
                promptProc.stderrBuf = "";
                promptProc.startedSeen = false;
                promptProc.command = cmd;
                promptTimeoutTimer.requestId = reqId;
                promptTimeoutTimer.restart();
                promptProc.running = true;
                return true;
            },
            runLock: function() {
                KWinService.lockSession();
            },
            runSettings: function() {
                KWinService.toggleKdeSettings("");
            },
            onFeedback: function(fb) {
                root.lastOutcome = fb.outcome || "failed";
                root._reportFeedback(fb, dry);
            }
        });

        if (result.command) {
            root.lastDispatchedCommand = result.command;
        }
        if (result.status === "dry-run") {
            root.lastOutcome = "dry-run";
            Log.info("SessionService", "Dry-run/test-mode suppressed session action: " + result.action);
            root.actionDispatched(result.action, true);
        } else if (result.status === "dispatched") {
            root.actionDispatched(result.action, false);
        } else if (result.status === "busy") {
            Log.warn("SessionService", "Ignored duplicate confirmation request while prompt is in flight: " + result.action);
        } else if (result.status === "rejected") {
            Log.warn("SessionService", "Rejected unsupported session action: " + action);
        }
        return result;
    }

    Timer {
        id: promptTimeoutTimer
        property int requestId: 0
        interval: 5000
        repeat: false
        onTriggered: {
            const reqId = promptTimeoutTimer.requestId;
            promptTimeoutTimer.requestId = 0;
            if (reqId === 0 || promptProc.activeRequestId !== reqId) return;
            const err = promptProc.stderrBuf;
            promptProc.activeRequestId = 0;
            promptProc.stderrBuf = "";
            if (promptProc.running) {
                promptProc.running = false;
            }
            root._settlePrompt(reqId, {
                kind: "timeout",
                stderrText: err
            });
        }
    }

    Process {
        id: promptProc
        property int activeRequestId: 0
        property string stderrBuf: ""
        property bool startedSeen: false

        stderr: SplitParser {
            onRead: data => {
                if (promptProc.stderrBuf.length < 512) {
                    promptProc.stderrBuf += (promptProc.stderrBuf.length > 0 ? " " : "") + data;
                }
            }
        }

        onStarted: {
            promptProc.startedSeen = true;
        }

        onExited: (exitCode, exitStatus) => {
            const reqId = promptProc.activeRequestId;
            if (reqId === 0) return;
            const err = promptProc.stderrBuf;
            promptProc.activeRequestId = 0;
            promptProc.stderrBuf = "";
            root._settlePrompt(reqId, {
                kind: "exited",
                exitCode: exitCode,
                exitStatus: exitStatus,
                stderrText: err
            });
        }

        onRunningChanged: {
            // Qt QProcess::FailedToStart (e.g. qdbus6 missing) drops running
            // back to false without emitting exited. Defer one event-loop tick
            // so a synchronous runningChanged-before-exited sequence inside
            // Process::onFinished always lets onExited settle first. Binding
            // reqId prevents a stale callback from ever settling a newer request.
            if (!promptProc.running && promptProc.activeRequestId !== 0) {
                const reqId = promptProc.activeRequestId;
                const started = promptProc.startedSeen;
                Qt.callLater(function() {
                    if (promptProc.activeRequestId !== reqId) return;
                    const err = promptProc.stderrBuf || (started ? "Confirmation helper terminated unexpectedly" : "Failed to launch qdbus6");
                    promptProc.activeRequestId = 0;
                    promptProc.stderrBuf = "";
                    root._settlePrompt(reqId, {
                        kind: "failed-to-start",
                        stderrText: err
                    });
                });
            }
        }
    }
}
