pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "../config"
import "../kwin"
import "../core/Log.js" as Log
import "ClipboardPolicy.js" as ClipboardPolicy

// Native KDE Plasma 6 Klipper clipboard integration (Super+V).
//
// Root cause in Plasma 6: libklipper.so.6 has no standalone daemon; it is
// normally loaded by Plasma's org.kde.plasma.clipboard applet on a Plasma
// panel. When a user removes Plasma panels to use QS-KDE, org.kde.klipper
// leaves D-Bus and KGlobalAccel's Meta+V shortcut has no active handler.
//
// This service checks D-Bus ownership of org.kde.klipper first. If Plasma's
// Klipper is already running, it stays hands-off ("external"). Only when
// org.kde.klipper has no owner in a live KDE/KWin session (and the setting is
// enabled) does it lazily load KlipperHost.qml, which instantiates KDE's own
// KlipperInterface -> Klipper::self(). Works regardless of Top Bar visibility,
// never duplicates a daemon, and NEVER reads or logs clipboard contents.
Singleton {
    id: root

    property bool _externalOwnerActive: false
    property bool _ownerChecked: false
    property bool _hostFailed: false
    property bool _hostingOurselves: false

    readonly property bool isLiveKdeSession: KWinService.isKWin && KWinService.isWayland
    readonly property bool hostLoaded: klipperHostLoader.status === Loader.Ready && klipperHostLoader.item !== null

    readonly property var policyState: ClipboardPolicy.resolveMode({
        isLiveKdeSession: root.isLiveKdeSession,
        enabled: ConfigService.clipboardHistoryEnabled,
        externalOwnerActive: root._externalOwnerActive,
        hostFailed: root._hostFailed,
        hostLoaded: root.hostLoaded
    })

    // "external" | "hosted" | "starting" | "disabled" | "unavailable"
    readonly property string mode: root.policyState.mode
    readonly property bool available: root.policyState.canOpenHistory

    function refreshOwnership() {
        if (!root.isLiveKdeSession || ownerCheckProc.running) return;
        ownerCheckProc.buf = "";
        ownerCheckProc.running = true;
    }

    function openClipboardHistory() {
        if (!root.isLiveKdeSession) return false;
        if (!root.available) {
            root.refreshOwnership();
            return false;
        }
        // Native Klipper D-Bus popup invocation (never reads or logs contents).
        Quickshell.execDetached([
            "qdbus6",
            "org.kde.klipper",
            "/klipper",
            "org.kde.klipper.klipper.showKlipperPopupMenu"
        ]);
        return true;
    }

    function configureKlipper() {
        if (klipperHostLoader.item && typeof klipperHostLoader.item.configure === "function") {
            return klipperHostLoader.item.configure();
        }
        return false;
    }

    Process {
        id: ownerCheckProc
        command: [
            "qdbus6",
            "org.freedesktop.DBus",
            "/org/freedesktop/DBus",
            "org.freedesktop.DBus.NameHasOwner",
            "org.kde.klipper"
        ]
        property string buf: ""
        stdout: SplitParser {
            onRead: data => { ownerCheckProc.buf += data; }
        }
        onExited: exitCode => {
            const raw = ownerCheckProc.buf.trim().toLowerCase();
            ownerCheckProc.buf = "";
            root._ownerChecked = true;
            if (exitCode === 0) {
                const hasOwner = (raw === "true");
                // Only treat org.kde.klipper as external when WE are not the
                // process currently hosting KlipperHost.
                root._externalOwnerActive = hasOwner && !root._hostingOurselves;
            }
        }
    }

    Loader {
        id: klipperHostLoader
        active: root.isLiveKdeSession
            && root._ownerChecked
            && ConfigService.clipboardHistoryEnabled
            && !root._externalOwnerActive
            && !root._hostFailed
        source: "KlipperHost.qml"

        onStatusChanged: {
            if (status === Loader.Ready) {
                root._hostingOurselves = true;
                Log.info("ClipboardService", "Activated native KDE Klipper host (Super+V ready)");
            } else if (status === Loader.Error) {
                root._hostingOurselves = false;
                root._hostFailed = true;
                Log.warn("ClipboardService", "KDE Klipper QML plugin unavailable; falling back cleanly");
            } else if (status === Loader.Null) {
                root._hostingOurselves = false;
            }
        }
    }

    // Re-check ownership periodically ONLY when we aren't hosting Klipper
    // ourselves (e.g. if the user removes their Plasma panel mid-session,
    // QS-KDE picks up native Klipper automatically without a restart).
    Timer {
        interval: 15000
        running: root.isLiveKdeSession && ConfigService.clipboardHistoryEnabled && !root._hostingOurselves && !root._hostFailed
        repeat: true
        onTriggered: root.refreshOwnership()
    }

    Connections {
        target: ConfigService
        function onClipboardHistoryEnabledChanged() {
            if (ConfigService.clipboardHistoryEnabled) {
                root._hostFailed = false;
                root.refreshOwnership();
            } else {
                root._hostingOurselves = false;
            }
        }
    }

    Component.onCompleted: {
        if (root.isLiveKdeSession) {
            root.refreshOwnership();
        }
    }
}
