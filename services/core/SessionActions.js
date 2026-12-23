.pragma library

// Pure KDE-native session & power action dispatch helpers (no QML/D-Bus deps;
// unit-testable under Node vm).
//
// Destructive session actions (logout, reboot, shutdown) ALWAYS route through
// KDE Plasma's native confirmation service:
//   Service:   org.kde.LogoutPrompt
//   Path:      /LogoutPrompt
//   Interface: org.kde.LogoutPrompt
//   Methods:   promptLogout, promptReboot, promptShutDown
//
// Verified against installed /usr/share/dbus-1/services/org.kde.LogoutPrompt.service
// and embedded introspection metadata in /usr/lib/ksmserver-logout-greeter.
//
// Outcome semantics (strictly distinguished):
// - "dispatched":      local qdbus6 confirmation request started
// - "dry-run":         suppressed by QUICKSHELL_TEST_MODE=1 or dryRun=true
// - "acknowledged":    qdbus6 exited 0 (D-Bus call acknowledged; does NOT imply user confirmed)
// - "failed":          definite local/D-Bus failure (FailedToStart, non-zero exit, crash, unavailable)
// - "timeout-unknown": local watchdog stopped waiting; KDE may still have received/displayed prompt
//
// Safety invariants:
// - Never invoke org.kde.Shutdown (direct logout / logoutAndReboot / logoutAndShutdown).
// - Never retry destructive requests automatically.
// - Monotonic requestId ownership prevents stale callbacks from settling newer requests.
// - Respect QUICKSHELL_TEST_MODE=1 and dryRun for all session actions.

var LOGOUT_PROMPT_SERVICE = "org.kde.LogoutPrompt";
var LOGOUT_PROMPT_PATH = "/LogoutPrompt";
var LOGOUT_PROMPT_INTERFACE = "org.kde.LogoutPrompt";

var CONFIRMATION_METHODS = {
    logout: "org.kde.LogoutPrompt.promptLogout",
    reboot: "org.kde.LogoutPrompt.promptReboot",
    shutdown: "org.kde.LogoutPrompt.promptShutDown"
};

var ACTION_LABELS = {
    logout: "Log Out",
    reboot: "Restart",
    shutdown: "Shut Down",
    lock: "Lock Screen",
    settings: "KDE System Settings",
    suspend: "Suspend",
    hibernate: "Hibernate"
};

function normalizeAction(action) {
    if (typeof action !== "string") return "";
    return action.trim().toLowerCase();
}

function isDestructiveAction(action) {
    var act = normalizeAction(action);
    return act === "logout" || act === "reboot" || act === "shutdown";
}

function isTestMode(testModeEnv, dryRun) {
    return !!dryRun || String(testModeEnv || "") === "1";
}

function labelForAction(action) {
    var act = normalizeAction(action);
    return ACTION_LABELS[act] || (act || "Session Action");
}

function buildConfirmationCommand(action) {
    var act = normalizeAction(action);
    var method = CONFIRMATION_METHODS[act];
    if (!method) return null;
    return ["qdbus6", LOGOUT_PROMPT_SERVICE, LOGOUT_PROMPT_PATH, method];
}

function isDirectShutdownCommand(cmd) {
    var parts = [];
    if (Array.isArray(cmd)) {
        for (var i = 0; i < cmd.length; i++) {
            parts.push(String(cmd[i] || ""));
        }
    } else if (typeof cmd === "string") {
        parts.push(cmd);
    } else {
        return false;
    }
    var joined = parts.join(" ");
    if (joined.indexOf("org.kde.Shutdown") !== -1) return true;
    if (joined.indexOf("logoutAndReboot") !== -1) return true;
    if (joined.indexOf("logoutAndShutdown") !== -1) return true;
    if (/(^|\s)(poweroff|halt)(\s|$)/.test(joined)) return true;
    if (/systemctl\s+(poweroff|reboot|halt)/.test(joined)) return true;
    return false;
}

function sanitizeDetail(detail) {
    if (detail === null || detail === undefined) return "";
    var s = String(detail).replace(/[\r\n\t]+/g, " ").replace(/\s+/g, " ").trim();
    if (s.length > 180) {
        s = s.substring(0, 177) + "...";
    }
    return s;
}

function formatFailureFeedback(action, exitCode, detail) {
    var act = normalizeAction(action);
    var label = labelForAction(act);
    var cleanDetail = sanitizeDetail(detail);
    var summary = label + " confirmation unavailable";
    var reason = "";
    if (cleanDetail.length > 0) {
        reason = " (" + cleanDetail + ")";
    } else if (typeof exitCode === "number" && exitCode !== 0) {
        reason = " (exit code " + exitCode + ")";
    }
    var body = "Could not open KDE LogoutPrompt for " + label
        + ". Request failed; no fallback shutdown or reboot was executed."
        + reason;
    return {
        outcome: "failed",
        action: act,
        summary: summary,
        body: body,
        exitCode: typeof exitCode === "number" ? exitCode : -1,
        detail: cleanDetail
    };
}

function formatTimeoutFeedback(action, detail) {
    var act = normalizeAction(action);
    var label = labelForAction(act);
    var cleanDetail = sanitizeDetail(detail);
    var summary = label + " confirmation timed out (status unknown)";
    var suffix = cleanDetail.length > 0 ? (" (" + cleanDetail + ")") : "";
    var body = "Stopped waiting for KDE LogoutPrompt response for " + label
        + ". Request outcome is unknown; KDE may still display or handle the prompt. "
        + "Not retrying automatically and no fallback power action was executed."
        + suffix;
    return {
        outcome: "timeout-unknown",
        action: act,
        summary: summary,
        body: body,
        exitCode: -1,
        detail: cleanDetail
    };
}

function buildFailureNotificationCommand(feedback) {
    var isTimeout = !!(feedback && feedback.outcome === "timeout-unknown");
    var urgency = isTimeout ? "normal" : "critical";
    var icon = isTimeout ? "dialog-warning" : "dialog-error";
    var summary = (feedback && feedback.summary) ? String(feedback.summary) : "Session confirmation unavailable";
    var body = (feedback && feedback.body) ? String(feedback.body) : "No fallback power action was executed.";
    return [
        "notify-send",
        "-u", urgency,
        "-a", "QuickShell KDE",
        "-i", icon,
        summary,
        body
    ];
}

function createPromptState() {
    return {
        nextRequestId: 0,
        activeRequestId: 0,
        activeAction: "",
        inFlight: false,
        lastOutcome: "idle",
        lastFeedback: null
    };
}

function beginPromptRequest(state, action) {
    var act = normalizeAction(action);
    state.nextRequestId += 1;
    state.activeRequestId = state.nextRequestId;
    state.activeAction = act;
    state.inFlight = true;
    state.lastOutcome = "dispatched";
    state.lastFeedback = null;
    return state.activeRequestId;
}

function settlePromptRequest(state, requestId, event) {
    // Reject stale completions from previous requests or already-settled requests.
    if (!state || !state.inFlight || state.activeRequestId === 0 || state.activeRequestId !== requestId) {
        return {
            settled: false,
            stale: true,
            ok: false,
            outcome: state ? state.lastOutcome : "idle",
            action: "",
            feedback: null,
            fallbackExecuted: false,
            retried: false
        };
    }

    var act = state.activeAction;
    state.inFlight = false;
    state.activeRequestId = 0;
    state.activeAction = "";

    var ev = event || {};
    var kind = String(ev.kind || "exited");

    if (kind === "timeout") {
        var timeoutFb = formatTimeoutFeedback(act, ev.stderrText);
        state.lastOutcome = "timeout-unknown";
        state.lastFeedback = timeoutFb;
        return {
            settled: true,
            stale: false,
            ok: false,
            outcome: "timeout-unknown",
            action: act,
            feedback: timeoutFb,
            fallbackExecuted: false,
            retried: false
        };
    }

    if (kind === "failed-to-start") {
        var startFb = formatFailureFeedback(act, -1, ev.stderrText || "Failed to launch qdbus6");
        state.lastOutcome = "failed";
        state.lastFeedback = startFb;
        return {
            settled: true,
            stale: false,
            ok: false,
            outcome: "failed",
            action: act,
            feedback: startFb,
            fallbackExecuted: false,
            retried: false
        };
    }

    var parsed = handleConfirmationOutcome(act, ev.exitCode, ev.exitStatus, ev.stderrText);
    state.lastOutcome = parsed.outcome;
    state.lastFeedback = parsed.feedback;
    return {
        settled: true,
        stale: false,
        ok: parsed.ok,
        outcome: parsed.outcome,
        action: parsed.action,
        feedback: parsed.feedback,
        fallbackExecuted: false,
        retried: false
    };
}

function dispatchAction(action, options) {
    var opts = options || {};
    var act = normalizeAction(action);
    var dryRunActive = isTestMode(opts.testModeEnv, opts.dryRun);

    if (isDestructiveAction(act)) {
        var cmd = buildConfirmationCommand(act);
        if (!cmd || isDirectShutdownCommand(cmd)) {
            var badFb = formatFailureFeedback(act, -1, "Invalid confirmation command");
            if (typeof opts.onFeedback === "function") opts.onFeedback(badFb);
            return {
                ok: false,
                status: "rejected",
                outcome: "failed",
                action: act,
                executed: false,
                command: null,
                feedback: badFb
            };
        }

        if (dryRunActive) {
            return {
                ok: true,
                status: "dry-run",
                outcome: "dry-run",
                action: act,
                executed: false,
                command: cmd,
                feedback: null
            };
        }

        if (opts.promptInFlight) {
            return {
                ok: false,
                status: "busy",
                outcome: "busy",
                action: act,
                executed: false,
                command: cmd,
                feedback: null
            };
        }

        if (typeof opts.runConfirmation !== "function") {
            var unavailFb = formatFailureFeedback(act, -1, "Confirmation dispatcher unavailable");
            if (typeof opts.onFeedback === "function") opts.onFeedback(unavailFb);
            return {
                ok: false,
                status: "unavailable",
                outcome: "failed",
                action: act,
                executed: false,
                command: cmd,
                feedback: unavailFb
            };
        }

        try {
            var started = opts.runConfirmation(cmd, act);
            if (started === false) {
                var startFb = formatFailureFeedback(act, -1, "Failed to start confirmation request");
                if (typeof opts.onFeedback === "function") opts.onFeedback(startFb);
                return {
                    ok: false,
                    status: "failed",
                    outcome: "failed",
                    action: act,
                    executed: false,
                    command: cmd,
                    feedback: startFb
                };
            }
            return {
                ok: true,
                status: "dispatched",
                outcome: "dispatched",
                action: act,
                executed: true,
                command: cmd,
                feedback: null
            };
        } catch (e) {
            var errFb = formatFailureFeedback(act, -1, String(e));
            if (typeof opts.onFeedback === "function") opts.onFeedback(errFb);
            return {
                ok: false,
                status: "failed",
                outcome: "failed",
                action: act,
                executed: false,
                command: cmd,
                feedback: errFb
            };
        }
    }

    if (act === "lock") {
        if (dryRunActive) {
            return { ok: true, status: "dry-run", outcome: "dry-run", action: act, executed: false, command: null, feedback: null };
        }
        if (typeof opts.runLock === "function") {
            opts.runLock();
            return { ok: true, status: "dispatched", outcome: "dispatched", action: act, executed: true, command: null, feedback: null };
        }
        return { ok: false, status: "unavailable", outcome: "failed", action: act, executed: false, command: null, feedback: null };
    }

    if (act === "settings") {
        if (dryRunActive) {
            return { ok: true, status: "dry-run", outcome: "dry-run", action: act, executed: false, command: null, feedback: null };
        }
        if (typeof opts.runSettings === "function") {
            opts.runSettings();
            return { ok: true, status: "dispatched", outcome: "dispatched", action: act, executed: true, command: null, feedback: null };
        }
        return { ok: false, status: "unavailable", outcome: "failed", action: act, executed: false, command: null, feedback: null };
    }

    if (act === "suspend" || act === "hibernate") {
        if (dryRunActive) {
            return { ok: true, status: "dry-run", outcome: "dry-run", action: act, executed: false, command: null, feedback: null };
        }
        var handler = (act === "suspend") ? opts.runSuspend : opts.runHibernate;
        if (typeof handler === "function") {
            handler();
            return { ok: true, status: "dispatched", outcome: "dispatched", action: act, executed: true, command: null, feedback: null };
        }
        return { ok: false, status: "unavailable", outcome: "failed", action: act, executed: false, command: null, feedback: null };
    }

    return { ok: false, status: "rejected", outcome: "rejected", action: act, executed: false, command: null, feedback: null };
}

function handleConfirmationOutcome(action, exitCode, exitStatus, stderrText) {
    var act = normalizeAction(action);
    var normalExit = (exitStatus === undefined || exitStatus === null || exitStatus === 0);
    if (exitCode === 0 && normalExit) {
        return {
            ok: true,
            outcome: "acknowledged",
            action: act,
            feedback: null,
            fallbackExecuted: false,
            retried: false
        };
    }
    var detail = sanitizeDetail(stderrText);
    if (detail.length === 0 && !normalExit) {
        detail = "Confirmation helper terminated abnormally";
    }
    return {
        ok: false,
        outcome: "failed",
        action: act,
        feedback: formatFailureFeedback(act, exitCode, detail),
        fallbackExecuted: false,
        retried: false
    };
}
