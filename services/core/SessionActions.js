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
// Safety invariants:
// - Never invoke org.kde.Shutdown (direct logout / logoutAndReboot / logoutAndShutdown).
// - Fail closed with clear user-facing feedback if confirmation fails or is unavailable.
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
        + ". Action cancelled for safety; no immediate power action was executed."
        + reason;
    return {
        action: act,
        summary: summary,
        body: body,
        exitCode: typeof exitCode === "number" ? exitCode : -1,
        detail: cleanDetail
    };
}

function buildFailureNotificationCommand(feedback) {
    var summary = (feedback && feedback.summary) ? String(feedback.summary) : "Session confirmation unavailable";
    var body = (feedback && feedback.body) ? String(feedback.body) : "Action cancelled for safety.";
    return [
        "notify-send",
        "-u", "critical",
        "-a", "QuickShell KDE",
        "-i", "dialog-error",
        summary,
        body
    ];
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
                    action: act,
                    executed: false,
                    command: cmd,
                    feedback: startFb
                };
            }
            return {
                ok: true,
                status: "dispatched",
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
                action: act,
                executed: false,
                command: cmd,
                feedback: errFb
            };
        }
    }

    if (act === "lock") {
        if (dryRunActive) {
            return { ok: true, status: "dry-run", action: act, executed: false, command: null, feedback: null };
        }
        if (typeof opts.runLock === "function") {
            opts.runLock();
            return { ok: true, status: "dispatched", action: act, executed: true, command: null, feedback: null };
        }
        return { ok: false, status: "unavailable", action: act, executed: false, command: null, feedback: null };
    }

    if (act === "settings") {
        if (dryRunActive) {
            return { ok: true, status: "dry-run", action: act, executed: false, command: null, feedback: null };
        }
        if (typeof opts.runSettings === "function") {
            opts.runSettings();
            return { ok: true, status: "dispatched", action: act, executed: true, command: null, feedback: null };
        }
        return { ok: false, status: "unavailable", action: act, executed: false, command: null, feedback: null };
    }

    if (act === "suspend" || act === "hibernate") {
        if (dryRunActive) {
            return { ok: true, status: "dry-run", action: act, executed: false, command: null, feedback: null };
        }
        var handler = (act === "suspend") ? opts.runSuspend : opts.runHibernate;
        if (typeof handler === "function") {
            handler();
            return { ok: true, status: "dispatched", action: act, executed: true, command: null, feedback: null };
        }
        return { ok: false, status: "unavailable", action: act, executed: false, command: null, feedback: null };
    }

    return { ok: false, status: "rejected", action: act, executed: false, command: null, feedback: null };
}

function handleConfirmationOutcome(action, exitCode, exitStatus, stderrText) {
    var act = normalizeAction(action);
    var normalExit = (exitStatus === undefined || exitStatus === null || exitStatus === 0);
    if (exitCode === 0 && normalExit) {
        return {
            ok: true,
            action: act,
            feedback: null,
            fallbackExecuted: false
        };
    }
    var detail = sanitizeDetail(stderrText);
    if (detail.length === 0 && !normalExit) {
        detail = "Confirmation helper terminated abnormally";
    }
    return {
        ok: false,
        action: act,
        feedback: formatFailureFeedback(act, exitCode, detail),
        fallbackExecuted: false
    };
}
