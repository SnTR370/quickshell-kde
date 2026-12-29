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
// Non-competition & privacy invariants:
//   - Always probes `org.freedesktop.DBus.NameHasOwner("org.kde.klipper")`
//     BEFORE ever activating KlipperHost.qml.
//   - Fails closed if the D-Bus probe fails or returns a non-boolean result
//     (never loads KlipperHost without positive proof that no external owner
//     exists).
//   - Tracks `_singletonInitializedInProcess` for the lifetime of the process
//     (matching `Klipper::self()` in libklipper.so.6) so disabling the toggle
//     mid-session never misidentifies our own process as external Plasma.
//   - NEVER reads, inspects, caches, or logs clipboard contents.
Singleton {
    id: root

    property bool _externalOwnerActive: false
    property bool _ownerChecked: false
    property bool _ownerCheckOk: false
    property bool _hostFailed: false
    property bool _singletonInitializedInProcess: false

    readonly property bool isLiveKdeSession: KWinService.isKWin && KWinService.isWayland
    // Strictly acyclic activation gate: does NOT depend on `hostLoaded`, so
    // `klipperHostLoader.active` never feeds back into `policyState`.
    readonly property bool shouldLoadHost: ClipboardPolicy.shouldLoadHost({
        isLiveKdeSession: root.isLiveKdeSession,
        enabled: ConfigService.clipboardHistoryEnabled,
        externalOwnerActive: root._externalOwnerActive,
        ownerChecked: root._ownerChecked,
        ownerCheckOk: root._ownerCheckOk,
        hostFailed: root._hostFailed
    })
    readonly property bool hostLoaded: klipperHostLoader.status === Loader.Ready && klipperHostLoader.item !== null

    readonly property var policyState: ClipboardPolicy.resolveMode({
        isLiveKdeSession: root.isLiveKdeSession,
        enabled: ConfigService.clipboardHistoryEnabled,
        externalOwnerActive: root._externalOwnerActive,
        ownerChecked: root._ownerChecked,
        ownerCheckOk: root._ownerCheckOk,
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
            if (exitCode === 0 && (raw === "true" || raw === "false")) {
                root._ownerCheckOk = true;
                const hasOwner = (raw === "true");
                // Only treat org.kde.klipper as external when WE have not
                // initialized libklipper's process-wide singleton ourselves.
                root._externalOwnerActive = hasOwner && !root._singletonInitializedInProcess;
            } else {
                // Fail-closed: never load KlipperHost without verified ownership check.
                root._ownerCheckOk = false;
                Log.warn("ClipboardService", "Unable to verify org.kde.klipper D-Bus ownership; staying hands-off");
            }
        }
    }

    Loader {
        id: klipperHostLoader
        active: root.shouldLoadHost
        source: "KlipperHost.qml"

        onStatusChanged: {
            if (status === Loader.Ready) {
                root._singletonInitializedInProcess = true;
                Log.info("ClipboardService", "Activated native KDE Klipper host (Super+V ready)");
            } else if (status === Loader.Error) {
                root._hostFailed = true;
                Log.warn("ClipboardService", "KDE Klipper QML plugin unavailable; falling back cleanly");
            }
        }
    }

    // Re-check ownership periodically ONLY when we haven't initialized Klipper
    // ourselves (e.g. if the user removes their Plasma panel mid-session,
    // QS-KDE picks up native Klipper automatically without a restart).
    Timer {
        interval: 15000
        running: root.isLiveKdeSession
            && ConfigService.clipboardHistoryEnabled
            && !root._singletonInitializedInProcess
            && !root._hostFailed
        repeat: true
        onTriggered: root.refreshOwnership()
    }

    Connections {
        target: ConfigService
        function onClipboardHistoryEnabledChanged() {
            if (ConfigService.clipboardHistoryEnabled) {
                root._hostFailed = false;
                root.refreshOwnership();
            }
        }
    }

    Component.onCompleted: {
        if (root.isLiveKdeSession) {
            root.refreshOwnership();
        }
    }
}
