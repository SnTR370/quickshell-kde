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
// failure feedback can be observed. Never falls back to direct shutdown.
Singleton {
    id: root

    property bool promptInFlight: false
    property string activePromptAction: ""
    property string lastErrorAction: ""
    property string lastErrorSummary: ""
    property string lastError: ""
    property var lastDispatchedCommand: []

    signal actionDispatched(string action, bool dryRun)
    signal actionConfirmed(string action)
    signal actionFailed(string action, string summary, string detail)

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

    function _reportFailure(feedback, dryRun) {
        if (!feedback) return;
        root.lastErrorAction = feedback.action || "";
        root.lastErrorSummary = feedback.summary || "";
        root.lastError = feedback.body || "";
        Log.error("SessionService", root.lastErrorSummary + " — " + root.lastError);
        root.actionFailed(root.lastErrorAction, root.lastErrorSummary, root.lastError);

        if (!root.isTestMode(dryRun)) {
            Quickshell.execDetached(SessionActions.buildFailureNotificationCommand(feedback));
        }
    }

    function _finishPrompt(action, exitCode, exitStatus, stderrText) {
        promptTimeoutTimer.stop();
        root.promptInFlight = false;
        root.activePromptAction = "";
        const outcome = SessionActions.handleConfirmationOutcome(action, exitCode, exitStatus, stderrText);
        if (outcome.ok) {
            root.clearError();
            Log.info("SessionService", "KDE LogoutPrompt dispatched for action: " + outcome.action);
            root.actionConfirmed(outcome.action);
        } else {
            root._reportFailure(outcome.feedback, false);
        }
    }

    function dispatch(action, dryRun) {
        const dry = !!dryRun;
        const result = SessionActions.dispatchAction(action, {
            dryRun: dry,
            testModeEnv: Quickshell.env("QUICKSHELL_TEST_MODE"),
            promptInFlight: root.promptInFlight || promptProc.running,
            runConfirmation: function(cmd, act) {
                root.clearError();
                root.lastDispatchedCommand = cmd;
                root.promptInFlight = true;
                root.activePromptAction = act;
                promptProc.actionName = act;
                promptProc.stderrBuf = "";
                promptProc.startedSeen = false;
                promptProc.exitedHandled = false;
                promptProc.timedOut = false;
                promptProc.command = cmd;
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
                root._reportFailure(fb, dry);
            }
        });

        if (result.command) {
            root.lastDispatchedCommand = result.command;
        }
        if (result.status === "dry-run") {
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
        interval: 5000
        repeat: false
        onTriggered: {
            if (!root.promptInFlight) return;
            const act = promptProc.actionName || root.activePromptAction;
            const detail = promptProc.stderrBuf || "Timed out waiting for KDE LogoutPrompt";
            promptProc.timedOut = true;
            promptProc.exitedHandled = true;
            if (promptProc.running) {
                promptProc.running = false;
            }
            root._finishPrompt(act, -1, 1, detail);
        }
    }

    Process {
        id: promptProc
        property string actionName: ""
        property string stderrBuf: ""
        property bool startedSeen: false
        property bool exitedHandled: false
        property bool timedOut: false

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
            if (promptProc.timedOut || promptProc.exitedHandled) return;
            promptProc.exitedHandled = true;
            const act = promptProc.actionName || root.activePromptAction;
            const err = promptProc.stderrBuf;
            promptProc.stderrBuf = "";
            root._finishPrompt(act, exitCode, exitStatus, err);
        }

        onRunningChanged: {
            // Qt QProcess::FailedToStart (e.g. qdbus6 missing) drops running
            // back to false without emitting exited. Defer one event-loop tick
            // so a synchronous runningChanged-before-exited sequence inside
            // Process::onFinished always lets onExited run first.
            if (!promptProc.running && root.promptInFlight && !promptProc.exitedHandled && !promptProc.timedOut) {
                const act = promptProc.actionName || root.activePromptAction;
                const started = promptProc.startedSeen;
                Qt.callLater(function() {
                    if (promptProc.running || !root.promptInFlight || promptProc.exitedHandled || promptProc.timedOut) {
                        return;
                    }
                    promptProc.exitedHandled = true;
                    const err = promptProc.stderrBuf || (started ? "Confirmation helper terminated unexpectedly" : "Failed to launch qdbus6");
                    promptProc.stderrBuf = "";
                    root._finishPrompt(act, -1, 1, err);
                });
            }
        }
    }
}
