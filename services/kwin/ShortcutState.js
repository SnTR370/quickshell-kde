.pragma library

// Pure state reconciliation and localized UI presentation helpers for
// QS-KDE's native KGlobalAccel Super (Meta) launcher shortcut.
// Zero QML dependencies so every failure mode, toggle revert, and EN/TR
// message path is unit-testable directly under Node.

function formatOwnerLabel(owner) {
    if (!owner || typeof owner !== "object") return "";
    var comp = String(owner.componentFriendly || owner.component || "").trim();
    var act = String(owner.actionFriendly || owner.action || "").trim();
    if (comp && act && comp.toLowerCase() !== act.toLowerCase()) {
        return comp + " · " + act;
    }
    return comp || act;
}

// Compute the visual switch state for Settings:
// - While an async enable/disable is in flight, mirror the requested value so
//   the switch animates smoothly while disabled against double-clicks.
// - Once settled, NEVER show enabled unless registration is actually active.
function computeEffectiveToggleChecked(configEnabled, shortcutActive, shortcutPending) {
    if (Boolean(shortcutPending)) {
        return Boolean(configEnabled);
    }
    return Boolean(configEnabled) && Boolean(shortcutActive);
}

// Reconcile the JSON output of `kwin-super-launcher.py` into deterministic
// ShortcutService state + explicit side-effect directives (`shouldRevertConfig`
// and `needsCrashReconcile`).
function reconcileHelperResult(action, parsed, exitCode, configEnabled, barConfigLoaded) {
    var act = String(action || "");
    var cfgOn = Boolean(configEnabled);
    var loaded = Boolean(barConfigLoaded);

    if (!parsed || typeof parsed !== "object") {
        var failStatus = (Number(exitCode) !== 0) ? "error" : "disabled";
        return {
            supported: false,
            active: false,
            status: failStatus,
            errorCode: failStatus === "error" ? "helper-failed" : "",
            hasBackup: false,
            rolledBack: false,
            pendingDisable: false,
            ownedByCurrentConfig: false,
            managedByOtherInstance: false,
            previousOwnerLabel: "",
            conflictOwnerLabel: "",
            rawMessage: "",
            shouldRevertConfig: act === "enable" && cfgOn,
            needsCrashReconcile: false
        };
    }

    var supported = Boolean(parsed.supported);
    var active = Boolean(parsed.active);
    var ok = Boolean(parsed.ok);
    var status = String(parsed.status || (ok ? (active ? "active" : "disabled") : "error"));
    var errorCode = String(parsed.errorCode || "");
    var rolledBack = Boolean(parsed.rolledBack);
    var pendingDisable = Boolean(parsed.pendingDisable);
    var ownedByCurrentConfig = Boolean(parsed.ownedByCurrentConfig);
    var managedByOtherInstance = Boolean(parsed.managedByOtherInstance);
    var hasBackup = Boolean(parsed.hasBackup || parsed.previousOwner);
    var previousOwnerLabel = formatOwnerLabel(parsed.previousOwner);
    var conflictOwnerLabel = formatOwnerLabel(parsed.owner);
    var rawMessage = String(parsed.message || "");

    if (parsed.restoredOwner) {
        previousOwnerLabel = "";
        hasBackup = false;
    }

    if (act === "enable" && (!ok || !active)) {
        active = false;
        managedByOtherInstance = false;
        if (!errorCode) {
            errorCode = (status === "unavailable") ? "unavailable" : "assign-rejected";
        }
        if (status === "active" || status === "disabled") {
            status = "error";
        }
    } else if (act === "enable" && ok && active) {
        errorCode = "";
        conflictOwnerLabel = "";
        pendingDisable = false;
        managedByOtherInstance = false;
        ownedByCurrentConfig = true;
    } else if (act === "disable" && ok) {
        active = false;
        errorCode = "";
        conflictOwnerLabel = "";
        rolledBack = false;
        pendingDisable = false;
        managedByOtherInstance = false;
    } else if (act === "disable" && !ok && !errorCode) {
        errorCode = (status === "unavailable") ? "restore-unavailable" : "restore-failed";
    }

    var shouldRevertConfig = (act === "enable") && (!ok || !active) && cfgOn;
    // Only resume an explicitly interrupted disable (`pendingDisable === true`).
    // A fresh pilot config (`cfgOn === false`, `pendingDisable === false`) must
    // NEVER automatically deactivate another QS-KDE instance's active Super shortcut.
    var needsCrashReconcile = (act === "status") && loaded && !cfgOn && pendingDisable && (active || hasBackup);

    return {
        supported: supported,
        active: active,
        status: status,
        errorCode: errorCode,
        hasBackup: hasBackup,
        rolledBack: rolledBack,
        pendingDisable: pendingDisable,
        ownedByCurrentConfig: ownedByCurrentConfig,
        managedByOtherInstance: managedByOtherInstance,
        previousOwnerLabel: previousOwnerLabel,
        conflictOwnerLabel: conflictOwnerLabel,
        rawMessage: rawMessage,
        shouldRevertConfig: shouldRevertConfig,
        needsCrashReconcile: needsCrashReconcile
    };
}

// Resolve localized badge text, badge tone, and human-readable status/error
// message for Settings -> Launcher.
function resolveStatusPresentation(state, trFn) {
    var st = state || {};
    var tr = (typeof trFn === "function") ? trFn : function(k) { return k; };
    var status = String(st.status || "disabled");
    var err = String(st.errorCode || "");
    var owner = String(st.conflictOwnerLabel || "");
    var prevOwner = String(st.previousOwnerLabel || "");
    var rolledBack = Boolean(st.rolledBack);
    var managedByOther = Boolean(st.managedByOtherInstance);

    var badgeKey = "settings.launcher.superStatusDisabled";
    var badgeTone = "muted";
    if (status === "active") {
        badgeKey = managedByOther
            ? "settings.launcher.superStatusActiveExternal"
            : "settings.launcher.superStatusActive";
        badgeTone = managedByOther ? "accent" : "success";
    } else if (status === "pending") {
        badgeKey = "settings.launcher.superStatusPending";
        badgeTone = "accent";
    } else if (status === "restore-failed") {
        badgeKey = "settings.launcher.superStatusRestoreFailed";
        badgeTone = "warning";
    } else if (status === "error") {
        badgeKey = "settings.launcher.superStatusError";
        badgeTone = "danger";
    } else if (status === "conflict") {
        badgeKey = err ? "settings.launcher.superStatusConflict" : "settings.launcher.superStatusOtherOwner";
        badgeTone = err ? "warning" : "muted";
    } else if (status === "unavailable") {
        badgeKey = "settings.launcher.superStatusUnavailable";
        badgeTone = "muted";
    }

    var message = "";
    var isError = false;

    if (status === "pending") {
        message = "";
        isError = false;
    } else if (err === "unavailable") {
        message = tr("settings.launcher.superErrUnavailable");
        isError = false;
    } else if (err === "unmanaged-file") {
        message = tr("settings.launcher.superErrUnmanagedFile");
        isError = true;
    } else if (err === "backup-failed") {
        message = tr("settings.launcher.superErrBackupFailed");
        isError = true;
    } else if (err === "desktop-write-failed") {
        message = tr("settings.launcher.superErrDesktopWriteFailed");
        isError = true;
    } else if (err === "lock-busy") {
        message = tr("settings.launcher.superErrLockBusy");
        isError = true;
    } else if (err === "disable-failed") {
        message = tr("settings.launcher.superErrDisableFailed");
        isError = true;
    } else if (err === "detach-failed") {
        message = owner
            ? tr("settings.launcher.superErrDetachFailed", { owner: owner })
            : tr("settings.launcher.superErrGeneric");
        isError = true;
    } else if (err === "register-failed" || err === "assign-failed") {
        message = rolledBack
            ? tr("settings.launcher.superErrRegisterRestored")
            : tr("settings.launcher.superErrRegisterBackupKept");
        isError = true;
    } else if (err === "assign-rejected") {
        if (rolledBack) {
            message = owner
                ? tr("settings.launcher.superErrAssignRejectedOwnerRestored", { owner: owner })
                : tr("settings.launcher.superErrAssignRejectedRestored");
        } else {
            message = tr("settings.launcher.superErrAssignRejectedBackupKept");
        }
        isError = true;
    } else if (err === "restore-unavailable") {
        message = tr("settings.launcher.superErrRestoreUnavailable");
        isError = true;
    } else if (err === "restore-failed") {
        message = prevOwner
            ? tr("settings.launcher.superErrRestoreFailed", { owner: prevOwner })
            : tr("settings.launcher.superErrRestoreUnavailable");
        isError = true;
    } else if (err.length > 0 || status === "error") {
        message = tr("settings.launcher.superErrGeneric");
        isError = true;
    } else if (status === "active") {
        message = managedByOther
            ? tr("settings.launcher.superMsgActiveOtherInstance")
            : tr("settings.launcher.superMsgActive");
        isError = false;
    } else if (status === "conflict" && owner) {
        message = tr("settings.launcher.superMsgOwnerInfo", { owner: owner });
        isError = false;
    } else if (status === "unavailable") {
        message = tr("settings.launcher.superErrUnavailable");
        isError = false;
    } else if (status === "disabled") {
        message = tr("settings.launcher.superMsgDisabled");
        isError = false;
    }

    return {
        badgeText: tr(badgeKey),
        badgeTone: badgeTone,
        message: message,
        isError: isError
    };
}
