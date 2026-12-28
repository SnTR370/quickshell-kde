pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "../config"
import "../core/Log.js" as Log
import "."

// Manages QS-KDE's native KDE Plasma 6 / KGlobalAccelD modifier-only Super
// (Meta) launcher shortcut without input hooks or extra daemons.
Singleton {
    id: root

    property string status: "disabled" // "active" | "disabled" | "pending" | "conflict" | "unavailable" | "error"
    property bool supported: false
    property bool active: false
    property bool hasBackup: false
    property string previousOwnerLabel: ""
    property string lastMessage: ""

    readonly property bool isLiveSession: KWinService.isKWin && KWinService.isWayland
    readonly property string helperScript: Qt.resolvedUrl("scripts/kwin-super-launcher.py").toString().replace(/^file:\/\//, "")

    property string _pendingAction: ""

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
            }
        }
    }

    Component.onCompleted: {
        if (root.isLiveSession) {
            if (ConfigService.launcherSuperShortcut) {
                syncDebounce.restart();
            } else {
                root.refreshStatus();
            }
        } else {
            root.supported = false;
            root.active = false;
            root.status = "unavailable";
        }
    }
}
