pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "../config"
import "../core/Log.js" as Log
import "."

// Manages QS-KDE's native KDE Plasma 6 / KGlobalAccelD modifier-only Super
// (Meta) launcher shortcut without input hooks or extra daemons.
//
// Crash-recovery reconciliation:
// Once ConfigService.barConfigLoaded is true, if KGlobalAccel still shows our
// own qs-kde-launcher-toggle.desktop owning Meta (e.g. after a crash right
// after disabling) while launcherSuperShortcut is false, ShortcutService
// automatically runs `disable` to restore the backed-up KDE binding cleanly.
Singleton {
    id: root

    property string status: "disabled" // "active" | "disabled" | "pending" | "conflict" | "unavailable" | "error" | "restore-failed"
    property bool supported: false
    property bool active: false
    property bool hasBackup: false
    property string previousOwnerLabel: ""
    property string lastMessage: ""

    readonly property bool isLiveSession: KWinService.isKWin && KWinService.isWayland
    readonly property string helperScript: Qt.resolvedUrl("scripts/kwin-super-launcher.py").toString().replace(/^file:\/\//, "")

    property string _pendingAction: ""
    property string _lastAction: ""

    function _runHelper(action) {
        if (!root.isLiveSession) {
            root.supported = false;
            root.active = false;
            root.status = "unavailable";
            root.lastMessage = "";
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
            let needsCrashReconcile = false;
            if (raw.length > 0) {
                try {
                    const parsed = JSON.parse(raw);
                    root.supported = Boolean(parsed.supported);
                    root.active = Boolean(parsed.active);
                    root.status = String(parsed.status || (parsed.ok ? "disabled" : "error"));
                    root.hasBackup = Boolean(parsed.hasBackup || parsed.previousOwner);
                    if (parsed.previousOwner && typeof parsed.previousOwner === "object") {
                        const comp = parsed.previousOwner.componentFriendly || parsed.previousOwner.component || "";
                        const act = parsed.previousOwner.actionFriendly || parsed.previousOwner.action || "";
                        root.previousOwnerLabel = comp && act ? (comp + " · " + act) : (comp || act);
                    } else if (parsed.restoredOwner) {
                        root.previousOwnerLabel = "";
                        root.hasBackup = false;
                    }
                    root.lastMessage = String(parsed.message || "");

                    // Reconcile stale active registration left behind by a crash
                    // ONLY after authoritative config load confirms preference is false.
                    if (root._lastAction === "status"
                            && ConfigService.barConfigLoaded
                            && !ConfigService.launcherSuperShortcut
                            && (root.active || root.hasBackup)) {
                        needsCrashReconcile = true;
                    }
                } catch (e) {
                    Log.warn("ShortcutService", "Failed to parse helper output: " + e);
                    root.status = "error";
                }
            } else if (exitCode !== 0) {
                root.status = "error";
            }

            if (root._pendingAction.length > 0) {
                const next = root._pendingAction;
                root._pendingAction = "";
                root._runHelper(next);
            } else if (needsCrashReconcile) {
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
        }
    }
}
