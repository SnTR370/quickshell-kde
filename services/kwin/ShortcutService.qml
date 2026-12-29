pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "../config"
import "../i18n"
import "../core/Log.js" as Log
import "ShortcutState.js" as ShortcutState
import "."

// Manages QS-KDE's native KDE Plasma 6 / KGlobalAccelD modifier-only Super
// (Meta) launcher shortcut without input hooks or extra daemons.
//
// Crash-recovery reconciliation:
// Once ConfigService.barConfigLoaded is true, if recovery state explicitly
// recorded an interrupted disable (`pendingDisable === true`) while
// launcherSuperShortcut is false, ShortcutService automatically resumes
// `disable` to finish restoring the backed-up KDE binding cleanly.
// A fresh pilot configuration (`launcherSuperShortcut === false` without
// `pendingDisable`) NEVER deactivates another instance's native Super shortcut.
//
// Honest toggle reconciliation:
// If an `enable` attempt fails (KGlobalAccel rejection, conflict, or
// unavailable session), ConfigService.launcherSuperShortcut is immediately
// reverted back to false under `_revertingConfig` without triggering a
// spurious `disable` pass, so the Settings toggle never displays an active
// state when registration failed.
Singleton {
    id: root

    property string status: "disabled" // "active" | "disabled" | "pending" | "conflict" | "unavailable" | "error" | "restore-failed"
    property bool supported: false
    property bool active: false
    property bool hasBackup: false
    property bool rolledBack: false
    property bool pendingDisable: false
    property bool ownedByCurrentConfig: false
    property bool managedByOtherInstance: false
    property string errorCode: ""
    property string previousOwnerLabel: ""
    property string conflictOwnerLabel: ""
    property string lastMessage: ""

    readonly property bool pending: root.status === "pending"
    readonly property bool isLiveSession: KWinService.isKWin && KWinService.isWayland
    readonly property string helperScript: Qt.resolvedUrl("scripts/kwin-super-launcher.py").toString().replace(/^file:\/\//, "")
    readonly property bool effectiveChecked: ShortcutState.computeEffectiveToggleChecked(
        ConfigService.launcherSuperShortcut,
        root.active,
        root.pending
    )

    readonly property var _presentation: {
        const _lang = I18n.language;
        return ShortcutState.resolveStatusPresentation({
            status: root.status,
            errorCode: root.errorCode,
            active: root.active,
            conflictOwnerLabel: root.conflictOwnerLabel,
            previousOwnerLabel: root.previousOwnerLabel,
            rolledBack: root.rolledBack,
            hasBackup: root.hasBackup,
            managedByOtherInstance: root.managedByOtherInstance,
            rawMessage: root.lastMessage
        }, I18n.tr);
    }
    readonly property string badgeText: root._presentation.badgeText
    readonly property string badgeTone: root._presentation.badgeTone
    readonly property string localizedMessage: root._presentation.message
    readonly property bool isError: root._presentation.isError

    property string _pendingAction: ""
    property string _lastAction: ""
    property bool _revertingConfig: false

    function _revertConfigPreference() {
        syncDebounce.stop();
        if (!ConfigService.launcherSuperShortcut) return;
        root._revertingConfig = true;
        try {
            ConfigService.setLauncherSuperShortcut(false);
        } finally {
            root._revertingConfig = false;
        }
    }

    function _runHelper(action) {
        if (!root.isLiveSession) {
            root.supported = false;
            root.active = false;
            root.status = "unavailable";
            root.errorCode = "unavailable";
            root.rolledBack = false;
            root.lastMessage = "";
            if (action === "enable") {
                root._revertConfigPreference();
            }
            return;
        }
        if (helperProc.running) {
            root._pendingAction = action;
            return;
        }
        root._pendingAction = "";
        root._lastAction = action;
        if (action === "enable" || action === "disable") {
            root.status = "pending";
            root.errorCode = "";
            root.rolledBack = false;
        }
        const args = [
            "python3",
            root.helperScript,
            action,
            "--shell-dir", Quickshell.shellDir,
            "--config-dir", ConfigService.configDir
        ];
        helperProc.buf = "";
        helperProc.command = args;
        helperProc.running = true;
    }

    function refreshStatus() {
        root._runHelper("status");
    }

    function syncSuperShortcut() {
        if (!root.isLiveSession) {
            root.supported = false;
            root.active = false;
            root.status = "unavailable";
            root.errorCode = "unavailable";
            if (ConfigService.launcherSuperShortcut) {
                root._revertConfigPreference();
            }
            return;
        }
        if (ConfigService.launcherSuperShortcut) {
            root._runHelper("enable");
        } else {
            root._runHelper("disable");
        }
    }

    Connections {
        target: ConfigService
        function onLauncherSuperShortcutChanged() {
            if (root._revertingConfig) return;
            syncDebounce.restart();
        }
        function onBarConfigLoadedChanged() {
            if (!ConfigService.barConfigLoaded || !root.isLiveSession) return;
            if (ConfigService.launcherSuperShortcut) {
                syncDebounce.restart();
            } else {
                root.refreshStatus();
            }
        }
    }

    Timer {
        id: syncDebounce
        interval: 120
        repeat: false
        onTriggered: root.syncSuperShortcut()
    }

    Process {
        id: helperProc
        property string buf: ""
        stdout: SplitParser {
            onRead: data => { helperProc.buf += data; }
        }
        onExited: exitCode => {
            const raw = helperProc.buf.trim();
            helperProc.buf = "";
            let parsed = null;
            if (raw.length > 0) {
                try {
                    parsed = JSON.parse(raw);
                } catch (e) {
                    Log.warn("ShortcutService", "Failed to parse helper output: " + e);
                    parsed = null;
                }
            }

            const next = ShortcutState.reconcileHelperResult(
                root._lastAction,
                parsed,
                exitCode,
                ConfigService.launcherSuperShortcut,
                ConfigService.barConfigLoaded
            );

            root.supported = next.supported;
            root.active = next.active;
            root.status = next.status;
            root.errorCode = next.errorCode;
            root.hasBackup = next.hasBackup;
            root.rolledBack = next.rolledBack;
            root.pendingDisable = next.pendingDisable;
            root.ownedByCurrentConfig = next.ownedByCurrentConfig;
            root.managedByOtherInstance = next.managedByOtherInstance;
            root.previousOwnerLabel = next.previousOwnerLabel;
            root.conflictOwnerLabel = next.conflictOwnerLabel;
            root.lastMessage = next.rawMessage;

            if (next.shouldRevertConfig) {
                root._revertConfigPreference();
            }

            if (root._pendingAction.length > 0) {
                const queued = root._pendingAction;
                root._pendingAction = "";
                root._runHelper(queued);
            } else if (next.needsCrashReconcile) {
                root._runHelper("disable");
            }
        }
    }

    Component.onCompleted: {
        if (root.isLiveSession) {
            if (ConfigService.barConfigLoaded) {
                if (ConfigService.launcherSuperShortcut) {
                    syncDebounce.restart();
                } else {
                    root.refreshStatus();
                }
            }
        } else {
            root.supported = false;
            root.active = false;
            root.status = "unavailable";
            root.errorCode = "unavailable";
            if (ConfigService.launcherSuperShortcut) {
                root._revertConfigPreference();
            }
        }
    }
}
