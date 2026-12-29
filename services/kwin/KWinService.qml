pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "../core/Log.js" as Log
import "../core/ScreenGuard.js" as ScreenGuard
import "../applications/LaunchEnv.js" as LaunchEnv

Singleton {
    id: root

    // Compositor detection
    readonly property string xdgDesktop: Quickshell.env("XDG_CURRENT_DESKTOP") || ""
    readonly property string kdeSession: Quickshell.env("KDE_FULL_SESSION") || ""
    readonly property bool isKWin: xdgDesktop.toLowerCase().indexOf("kde") !== -1 || kdeSession === "true"
    readonly property bool isWayland: (Quickshell.env("WAYLAND_DISPLAY") !== "") || (Quickshell.env("XDG_SESSION_TYPE") === "wayland")

    // Outputs / Monitors (Dynamic discovery, never hardcoded)
    property string activeOutputName: ""
    readonly property var screens: Quickshell.screens
    property int screenCount: Quickshell.screens ? Quickshell.screens.length : 1

    // Virtual Desktops
    property var desktops: []
    property string currentDesktopId: ""
    property string lastEmittedDesktopId: ""
    property int currentDesktopIndex: 0
    property int desktopCount: 1

    // Windows & Toplevels
    property var runningWindows: []
    property string activeWindowTitle: ""
    property string activeWindowAppId: ""
    property string activeWindowId: ""

    // Desktop mode
    property bool showingDesktop: false

    // Signals for UI reactivity
    signal desktopChanged(int index, string id)
    signal desktopsUpdated()
    signal activeOutputChanged(string outputName)
    signal activeWindowChanged(string windowId)
    // Emitted after every successful active-window query, even when the value
    // did not change. Consumers that need an authoritative snapshot (rather
    // than the cached property) must wait for this signal.
    //
    // `generation` identifies the query that produced the sample: it increases
    // when a query *starts*, so a caller that records the generation before
    // issuing a refresh can discard samples gathered by a query that was
    // already in flight (possibly before the caller's state of interest).
    signal activeWindowRefreshed(string windowId, int generation)
    property int activeWindowQueryGeneration: 0

    function refreshActiveOutput() {
        if (!root.isKWin || activeOutputProc.running) return;
        activeOutputProc.buf = "";
        activeOutputProc.running = true;
    }

    function isTargetOverlayScreen(screenObj) {
        if (!ScreenGuard.isLiveScreen(screenObj, Quickshell.screens)) return false;
        if (root.activeOutputName && root.activeOutputName.length > 0) {
            return ScreenGuard.safeScreenName(screenObj, Quickshell.screens) === root.activeOutputName;
        }
        // Fallback: only target the first live screen if activeOutputName is unknown
        const s = ScreenGuard.validScreens(Quickshell.screens);
        if (s.length > 0) {
            return screenObj === s[0];
        }
        return false;
    }

    Process {
        id: activeOutputProc
        command: ["qdbus6", "org.kde.KWin", "/KWin", "org.kde.KWin.activeOutputName"]
        property string buf: ""
        stdout: SplitParser {
            onRead: data => { activeOutputProc.buf += data; }
        }
        onExited: exitCode => {
            if (exitCode === 0 && activeOutputProc.buf.trim().length > 0) {
                const name = activeOutputProc.buf.trim();
                if (root.activeOutputName !== name) {
                    root.activeOutputName = name;
                    root.activeOutputChanged(name);
                }
            }
            activeOutputProc.buf = "";
        }
    }

    function refreshActiveWindow() {
        if (!root.isKWin || activeWindowProc.running) return;
        root.activeWindowQueryGeneration += 1;
        activeWindowProc.buf = "";
        activeWindowProc.running = true;
    }

    Process {
        id: activeWindowProc
        command: ["kdotool", "getactivewindow"]
        property string buf: ""
        stdout: SplitParser {
            onRead: data => { activeWindowProc.buf += data; }
        }
        onExited: exitCode => {
            const raw = activeWindowProc.buf.trim();
            activeWindowProc.buf = "";
            if (exitCode === 0) {
                const wid = (raw === "null") ? "" : raw;
                if (root.activeWindowId !== wid) {
                    root.activeWindowId = wid;
                    root.activeWindowChanged(wid);
                }
                root.activeWindowRefreshed(wid, root.activeWindowQueryGeneration);
            }
        }
    }

    // --- Virtual Desktops Implementation ---
    function refreshDesktops() {
        if (!root.isKWin) return;
        if (!desktopsListProc.running) {
            desktopsListProc.buf = "";
            desktopsListProc.running = true;
        }
        if (!currentDesktopProc.running) {
            currentDesktopProc.buf = "";
            currentDesktopProc.running = true;
        }
    }

    // `current` and `desktops` are D-Bus PROPERTIES (verified by interface
    // introspection). Read them through org.freedesktop.DBus.Properties.Get
    // instead of relying on the qdbus6 method-call property fallback. The
    // --literal output format of Properties.Get matches the method-call
    // fallback byte-for-byte, so the parser below is unchanged.
    Process {
        id: currentDesktopProc
        command: ["qdbus6", "org.kde.KWin", "/VirtualDesktopManager",
            "org.freedesktop.DBus.Properties.Get",
            "org.kde.KWin.VirtualDesktopManager", "current"]
        property string buf: ""
        stdout: SplitParser {
            onRead: data => { currentDesktopProc.buf += data; }
        }
        onExited: exitCode => {
            if (exitCode === 0) {
                const curId = currentDesktopProc.buf.trim();
                if (curId.length > 0 && curId !== root.currentDesktopId) {
                    root.currentDesktopId = curId;
                    root.updateActiveDesktopState();
                }
            }
            currentDesktopProc.buf = "";
        }
    }

    Process {
        id: desktopsListProc
        command: ["qdbus6", "--literal", "org.kde.KWin", "/VirtualDesktopManager",
            "org.freedesktop.DBus.Properties.Get",
            "org.kde.KWin.VirtualDesktopManager", "desktops"]
        property string buf: ""
        stdout: SplitParser {
            onRead: data => { desktopsListProc.buf += data; }
        }
        onExited: exitCode => {
            if (exitCode === 0 && desktopsListProc.buf.trim().length > 0) {
                root.parseDesktopsLiteral(desktopsListProc.buf);
            }
            desktopsListProc.buf = "";
        }
    }

    function parseDesktopsLiteral(raw) {
        // Raw matches: [Variant: [Argument: a(uss) {[Argument: (uss) 0, "guid-1", "Desktop 1"], ...}]]
        // or a(iss) signatures depending on KWin version
        try {
            const list = [];
            const regex = /\[Argument:\s*\([ui]ss\)\s*(\d+),\s*"([^"]+)",\s*"([^"]+)"\]/g;
            let match;
            while ((match = regex.exec(raw)) !== null) {
                const idx = parseInt(match[1]);
                const id = match[2];
                const name = match[3];
                list.push({
                    index: idx,
                    id: id,
                    name: name,
                    active: (id === root.currentDesktopId)
                });
            }

            if (list.length === 0) {
                // Fallback for simple count
                for (let i = 0; i < Math.max(1, root.desktopCount); i++) {
                    list.push({
                        index: i,
                        id: "desktop-" + (i + 1),
                        name: "Desktop " + (i + 1),
                        active: (i === root.currentDesktopIndex)
                    });
                }
            }

            root.desktops = list;
            root.desktopCount = list.length;
            root.updateActiveDesktopState();
            root.desktopsUpdated();
        } catch (e) {
            Log.warn("KWinService", "Error parsing desktops DBus literal: " + e);
        }
    }

    function updateActiveDesktopState() {
        let foundIndex = 0;
        const updated = [];
        for (let i = 0; i < root.desktops.length; i++) {
            const d = root.desktops[i];
            const isActive = (d.id === root.currentDesktopId) || (root.currentDesktopId === "" && i === 0);
            if (isActive) foundIndex = d.index !== undefined ? d.index : i;
            updated.push({
                index: d.index !== undefined ? d.index : i,
                id: d.id,
                name: d.name,
                active: isActive
            });
        }
        root.desktops = updated;
        const changed = (root.currentDesktopIndex !== foundIndex || root.lastEmittedDesktopId !== root.currentDesktopId);
        root.currentDesktopIndex = foundIndex;
        root.lastEmittedDesktopId = root.currentDesktopId;
        if (changed) {
            root.desktopChanged(foundIndex, root.currentDesktopId);
        }
    }

    // Authoritative desktop switch pushed by the KWin event bridge
    // (WindowService.handleBridgeBatch). Updates local state immediately so
    // Intellihide reacts to desktop switches without waiting for the polling
    // fallback; refreshDesktops() reconciles name/index metadata shortly after.
    function applyExternalDesktop(desktopId) {
        if (!root.isKWin || typeof desktopId !== "string") return;
        const id = desktopId.trim();
        if (!id || id === root.currentDesktopId) return;
        root.currentDesktopId = id;
        root.updateActiveDesktopState();
        root.refreshDesktops();
    }

    // Active output name pushed by the KWin event bridge (active-output
    // signal, where the scripting API exposes one — not on KWin 6.8.3).
    // The name is KWin's own, not inferred.
    function applyExternalOutput(outputName) {
        if (!root.isKWin || typeof outputName !== "string") return;
        const name = outputName.trim();
        if (!name) return;
        const screens = ScreenGuard.validScreens(Quickshell.screens);
        let known = false;
        for (let i = 0; i < screens.length; i++) {
            if (ScreenGuard.safeScreenName(screens[i], screens) === name) { known = true; break; }
        }
        if (!known) return;
        if (root.activeOutputName !== name) {
            root.activeOutputName = name;
            root.activeOutputChanged(name);
        }
    }

    // Active window pushed by the KWin event bridge
    // (workspace.windowActivated). Keeps the cached value and the
    // activeWindowChanged contract fresh for consumers (e.g. AnchoredPopup)
    // while the WindowService kdotool poll is suppressed. The value carries
    // the same raw internalId format that kdotool produces.
    function applyExternalActiveWindow(windowId) {
        if (!root.isKWin) return;
        const wid = (typeof windowId === "string") ? windowId.trim() : "";
        if (root.activeWindowId === wid) return;
        root.activeWindowId = wid;
        root.activeWindowChanged(wid);
    }

    function setCurrentDesktop(idOrIndex) {
        if (!root.isKWin) return;
        if (typeof idOrIndex === "number") {
            Quickshell.execDetached(["qdbus6", "org.kde.KWin", "/KWin", "org.kde.KWin.setCurrentDesktop", String(idOrIndex + 1)]);
        } else if (typeof idOrIndex === "string") {
            // `current` is a readwrite property: write it via Properties.Set.
            // qdbus6 marshals the trailing plain argument as a QString variant.
            Quickshell.execDetached(["qdbus6", "org.kde.KWin", "/VirtualDesktopManager",
                "org.freedesktop.DBus.Properties.Set",
                "org.kde.KWin.VirtualDesktopManager", "current", idOrIndex]);
            root.currentDesktopId = idOrIndex;
            root.updateActiveDesktopState();
        }
        refreshDesktops();
    }

    function nextDesktop() {
        if (!root.isKWin) return;
        Quickshell.execDetached(["qdbus6", "org.kde.KWin", "/KWin", "org.kde.KWin.nextDesktop"]);
        desktopRefreshTimer.restart();
    }

    function previousDesktop() {
        if (!root.isKWin) return;
        Quickshell.execDetached(["qdbus6", "org.kde.KWin", "/KWin", "org.kde.KWin.previousDesktop"]);
        desktopRefreshTimer.restart();
    }

    function createDesktop(name) {
        if (!root.isKWin) return;
        const nextPos = root.desktops.length;
        Quickshell.execDetached(["qdbus6", "org.kde.KWin", "/VirtualDesktopManager", "org.kde.KWin.VirtualDesktopManager.createDesktop", String(nextPos), name || ("Desktop " + (nextPos + 1))]);
        desktopRefreshTimer.restart();
    }

    function toggleShowDesktop() {
        if (!root.isKWin) return;
        root.showingDesktop = !root.showingDesktop;
        Quickshell.execDetached(["qdbus6", "org.kde.KWin", "/KWin", "org.kde.KWin.showDesktop", root.showingDesktop ? "true" : "false"]);
    }

    // --- KDE Settings Process Owner ---
    property string activeKdeSettingsModule: ""
    property string pendingKdeSettingsModule: ""

    Process {
        id: kdeSettingsProc
        onExited: exitCode => {
            root.activeKdeSettingsModule = "";
            if (root.pendingKdeSettingsModule !== "") {
                const nextMod = root.pendingKdeSettingsModule;
                root.pendingKdeSettingsModule = "";
                root.openKdeSettingsInstance(nextMod);
            }
        }
        onRunningChanged: {
            if (!running && root.pendingKdeSettingsModule === "") {
                root.activeKdeSettingsModule = "";
            }
        }
    }

    function openKdeSettingsInstance(moduleName) {
        root.activeKdeSettingsModule = moduleName || "";
        const envOverrides = LaunchEnv.userAppEnvironmentOverrides({
            home: Quickshell.env("HOME"),
            xdgConfigHome: Quickshell.env("XDG_CONFIG_HOME"),
            xdgCacheHome: Quickshell.env("XDG_CACHE_HOME"),
            xdgRuntimeDir: Quickshell.env("XDG_RUNTIME_DIR"),
            userXdgConfigHome: Quickshell.env("QS_KDE_USER_XDG_CONFIG_HOME"),
            userXdgCacheHome: Quickshell.env("QS_KDE_USER_XDG_CACHE_HOME")
        });
        kdeSettingsProc.environment = envOverrides || ({});
        kdeSettingsProc.command = (moduleName && moduleName.length > 0) ? ["kcmshell6", moduleName] : ["systemsettings"];
        kdeSettingsProc.running = true;
    }

    function toggleKdeSettings(moduleName) {
        const mod = moduleName || "";
        if (kdeSettingsProc.running) {
            if (root.activeKdeSettingsModule === mod && root.pendingKdeSettingsModule === "") {
                // Same button clicked while open: close our instance
                root.pendingKdeSettingsModule = "";
                root.activeKdeSettingsModule = "";
                kdeSettingsProc.running = false;
                return;
            }
            if (root.pendingKdeSettingsModule === mod) {
                // Same button clicked while queued: cancel pending
                root.pendingKdeSettingsModule = "";
                return;
            }
            // Different button clicked: queue requested module, close current instance
            root.pendingKdeSettingsModule = mod;
            kdeSettingsProc.running = false;
            return;
        }

        openKdeSettingsInstance(mod);
    }

    function openKdeSettings(moduleName) {
        toggleKdeSettings(moduleName);
    }

    function lockSession() {
        Quickshell.execDetached(["loginctl", "lock-session"]);
    }

    // Debounce timer for immediate user-invoked desktop transitions
    Timer {
        id: desktopRefreshTimer
        interval: 150
        repeat: false
        onTriggered: root.refreshDesktops()
    }

    // True while the KWin event bridge delivers desktop events (written
    // only by WindowService — one writer: handleBridgeBatch grants on the
    // ARRIVAL of a snapshot or desktop record, onBridgeActiveChanged and
    // the desync handler revoke on any bridge drop or stream break).
    // Arrival, not bridge availability, proves the path: a bridge whose
    // script never loads delivers nothing and the original 3 s cadence
    // stays. While granted, external desktop switches (global shortcuts,
    // gestures, swipes) arrive as records instead of being discovered by
    // polling and the desktop reconciliation timer below widens from 3 s
    // to 30 s.
    property bool externalEventsActive: false

    // True only once a genuine bridge "output" record has arrived
    // end-to-end (written only by WindowService: handleBridgeBatch grants,
    // onBridgeActiveChanged and the desync handler revoke on any bridge
    // drop or stream break). Active output is a newer extension of the
    // bridge protocol, so the output-name poll keeps its 3 s cadence until
    // the event path is proven by arrival — a capability claim never
    // suppresses it.
    property bool externalOutputEvents: false

    // Documented Polling:
    // A lightweight periodic refresh timer is maintained as an event fallback
    // to synchronize virtual desktop changes triggered externally (e.g. KWin global shortcuts,
    // edge gestures, or trackpad multi-finger swipes) that do not route through Quickshell.
    // While the event bridge is proven to deliver (see externalEventsActive
    // above) these all fire native change events (forwarded as bridge
    // records), so this is bounded reconciliation only.
    Timer {
        interval: root.externalEventsActive ? 30000 : 3000
        running: root.isKWin
        repeat: true
        onTriggered: {
            root.refreshDesktops();
        }
    }

    Timer {
        interval: root.externalOutputEvents ? 30000 : 3000
        running: root.isKWin
        repeat: true
        onTriggered: {
            root.refreshActiveOutput();
        }
    }

    Component.onCompleted: {
        Log.info("KWinService", "Initialized KWin Adapter (Wayland: " + root.isWayland + ", Detected: " + root.isKWin + ")");
        if (root.isKWin) {
            root.refreshDesktops();
            root.refreshActiveOutput();
        }
    }
}
