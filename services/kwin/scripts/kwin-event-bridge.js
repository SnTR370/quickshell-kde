/*
 * Quickshell KWin event bridge — resident KWin script (TEMPLATE).
 *
 * The compiled KWinEventBridge QML element inside the Quickshell process
 * copies this file, substitutes __BUS_NAME__ / __GENERATION__ and loads the
 * result through the public org.kde.KWin /Scripting D-Bus interface
 * (loadScript + /Scripting/Script<id> run). It is never installed into the
 * user's KWin script configuration.
 *
 * The script forwards authoritative normal-window state to the bridge:
 *   - "snapshot" on load: every existing window plus the current desktop
 *   - "update"  on windowAdded and any tracked window state change
 *     (geometry, minimize, desktops, output, fullscreen, maximize,
 *     keep-above, interactive move/resize)
 *   - "remove"  on windowRemoved
 *   - "desktop" on currentDesktopChanged
 *   - "active"  on windowActivated (uuid, "" when no window is active)
 *   - "output"  on activeOutputChanged (output name)
 * The "active"/"output" records are a protocol-2 extension: the compiled
 * plugin substitutes __PLUGIN_PROTOCOL__ with the protocol it implements,
 * and this script only connects/sends the extension when that number is
 * >= 2. A plugin built before the token existed leaves the identifier
 * unsubstituted (it reads as undefined, which typeof reports safely), so
 * an old plugin keeps fully functional v1 behavior with no rejected
 * records and therefore no sequence gaps or reload storms.
 * The snapshot also carries the initial active window uuid ("active") and
 * which signals it connected ("activeEvents"/"outputEvents"), but the
 * receiver suppresses polls only on ARRIVAL: it trusts a standalone
 * handshake record that actually passed the plugin end-to-end (see the
 * post-snapshot handshake at the bottom of this script), not the claim.
 * Payload envelope: { v: 1, gen: <generation>, seq: <counter>, type: ... }.
 *
 * If the receiver disappears (Quickshell crash), the first failed delivery
 * disconnects every handler so the script goes quiet until the bridge
 * unloads it and loads a fresh generation.
 *
 * Per-window signal lifetime (AB-003 K4): window-scoped connections are
 * bookkept per window id (windowConns) and are disconnected + pruned on
 * windowRemoved, so the JS-side bookkeeping is bounded by the number of LIVE
 * windows instead of by every window ever opened. KWin owns the Window QObjects
 * and Qt drops connections from a destroyed sender, so this is JS bookkeeping
 * hygiene, NOT a native leak fix. Each registration additionally carries an
 * epoch (windowEpochs): a handler whose registration was superseded or removed
 * is inert forever, which keeps the record stream duplicate-free even on a
 * script engine where signal.disconnect() is unavailable and even if KWin
 * re-emits windowAdded for the same Window object.
 */
(function () {
    "use strict";

    var BUS_NAME = "__BUS_NAME__";
    var OBJECT_PATH = "/org/quickshell/kwinbridge";
    var INTERFACE = "org.quickshell.kwinbridge";
    var GENERATION = __GENERATION__;
    var PROTOCOL_VERSION = 1;

    var seq = 0;
    var dead = false;
    var tracked = {};       // internalId -> window
    var connections = [];   // workspace-level [signal, handler] (never grows)
    var windowConns = {};   // internalId -> [[signal, handler], ...] live only
    var windowEpochs = {};  // internalId -> registration epoch of the live watch
    var epoch = 0;

    // sink defaults to the workspace-level list; window-scoped connections go
    // to a per-window list so they can be disconnected and freed on removal.
    function connectSignal(signal, handler, sink) {
        if (!signal || typeof signal.connect !== "function") return false;
        signal.connect(handler);
        (sink || connections).push([signal, handler]);
        return true;
    }

    function disconnectSignal(sig, handler) {
        try {
            if (sig && typeof sig.disconnect === "function") sig.disconnect(handler);
        } catch (e) {
            // Unsupported on this engine: the epoch guard below already makes
            // the stale handler inert, so removal semantics do not depend on
            // disconnect() being available.
        }
    }

    function send(record) {
        if (dead) return;
        record.v = PROTOCOL_VERSION;
        record.gen = GENERATION;
        record.seq = ++seq;
        // KWin 6.8 marshalling notes (verified in the isolated rig):
        //  - a trailing function argument is required, otherwise string
        //    arguments fail to marshal ("Unregistered type QJSValue")
        //  - error callbacks are never invoked, so a vanished receiver cannot
        //    be detected from here. Staleness is prevented by the bridge:
        //    generation mismatch on restart and orphan cleanup on next start.
        try {
            callDBus(BUS_NAME, OBJECT_PATH, INTERFACE, "record", JSON.stringify(record),
                function () {});
        } catch (e) {
            dead = true; // e.g. API unavailable: stop spamming
        }
    }

    // KWin 6 exposes workspace.currentDesktop as a VirtualDesktop object with
    // an .id; older versions used a plain integer. Handle both.
    function currentDesktopId() {
        try {
            var cd = workspace.currentDesktop;
            if (cd && cd.id !== undefined) return String(cd.id);
            if (cd !== null && cd !== undefined) return String(cd);
        } catch (e) {}
        return "";
    }

    function desktopIds(w) {
        var ids = [];
        try {
            var raw = w.desktops;
            if (raw && raw.length) {
                for (var i = 0; i < raw.length; i++) {
                    var d = raw[i];
                    var id = (d && d.id !== undefined) ? String(d.id)
                            : (d !== null && d !== undefined ? String(d) : "");
                    if (id) ids.push(id);
                }
            }
        } catch (e) {}
        return ids;
    }

    function windowRecord(w) {
        var x = 0, y = 0, width = 0, height = 0;
        try {
            x = Math.round(Number(w.x) || 0);
            y = Math.round(Number(w.y) || 0);
            width = Math.round(Number(w.width) || 0);
            height = Math.round(Number(w.height) || 0);
        } catch (e) {}
        var mode = 0;
        try { mode = Number(w.maximizeMode) || 0; } catch (e) {}
        var output = "";
        try { if (w.output && w.output.name) output = String(w.output.name); } catch (e) {}
        return {
            uuid: String(w.internalId),
            output: output,
            minimized: !!w.minimized,
            maximizeMode: mode,
            maximized: ((mode & 3) === 3),
            fullScreen: !!w.fullScreen,
            keepAbove: !!w.keepAbove,
            onAllDesktops: !!w.onAllDesktops,
            specialWindow: !!w.specialWindow,
            minimizable: w.minimizable !== false,
            maximizable: w.maximizable !== false,
            fullScreenable: w.fullScreenable !== false,
            closeable: w.closeable !== false,
            moveable: w.moveable !== false,
            moveableAcrossScreens: w.moveableAcrossScreens !== false,
            desktops: desktopIds(w),
            x: x, y: y, width: width, height: height
        };
    }

    function sendUpdate(w) {
        if (dead || !w) return;
        var uuid = null;
        try { uuid = String(w.internalId); } catch (e) { return; }
        if (!uuid || tracked[uuid] !== w) return;
        send({ type: "update", window: windowRecord(w) });
    }

    function watchWindow(w) {
        if (dead || !w) return false;
        var uuid = null;
        try {
            if (!w.normalWindow || w.deleted) return false;
            uuid = String(w.internalId);
        } catch (e) { return false; }
        if (!uuid || tracked[uuid]) return false;
        var myEpoch = ++epoch;
        tracked[uuid] = w;
        windowEpochs[uuid] = myEpoch;
        var sink = [];
        windowConns[uuid] = sink;
        // One handler object for all eight signals of this registration, and it
        // only emits while its OWN registration is the live one for this id.
        // That is the duplicate-proof guarantee: if this window identity is
        // removed and later reintroduced (same or different Window object),
        // a superseded registration's handler can never emit again, so each
        // signal produces exactly one "update" record regardless of whether
        // disconnect() is supported or takes effect.
        function emitUpdate() {
            if (windowEpochs[uuid] !== myEpoch) return; // superseded/removed
            sendUpdate(w);
        }
        connectSignal(w.frameGeometryChanged, emitUpdate, sink);
        connectSignal(w.minimizedChanged, emitUpdate, sink);
        connectSignal(w.desktopsChanged, emitUpdate, sink);
        connectSignal(w.outputChanged, emitUpdate, sink);
        connectSignal(w.fullScreenChanged, emitUpdate, sink);
        connectSignal(w.maximizedChanged, emitUpdate, sink);
        connectSignal(w.keepAboveChanged, emitUpdate, sink);
        connectSignal(w.interactiveMoveResizeStepped, emitUpdate, sink);
        return true;
    }

    // Release every JS reference this watch holds for a window: disconnect the
    // handlers, drop the connection list and retire the epoch. Called on
    // windowRemoved; nothing here touches the Window object itself (KWin owns
    // and destroys it).
    function unwatchWindow(uuid) {
        delete tracked[uuid];
        delete windowEpochs[uuid];
        var conns = windowConns[uuid];
        if (!conns) return;
        delete windowConns[uuid];
        for (var i = 0; i < conns.length; i++) {
            disconnectSignal(conns[i][0], conns[i][1]);
        }
        conns.length = 0;
    }

    connectSignal(workspace.windowAdded, function (w) {
        if (dead || !w) return;
        if (watchWindow(w)) sendUpdate(w);
    });

    connectSignal(workspace.windowRemoved, function (w) {
        if (dead || !w) return;
        var uuid = null;
        try { uuid = String(w.internalId); } catch (e) {}
        if (!uuid || !tracked[uuid]) return;
        unwatchWindow(uuid);
        send({ type: "remove", uuid: uuid });
    });

    connectSignal(workspace.currentDesktopChanged, function () {
        if (dead) return;
        send({ type: "desktop", desktop: currentDesktopId() });
    });

    // Protocol capability: the compiled plugin substitutes
    // __PLUGIN_PROTOCOL__ with the record protocol it implements. A plugin
    // built before this token existed performs no substitution, leaving an
    // undeclared identifier here — `typeof` reports those safely as
    // "undefined" without throwing, so the extension is simply off and the
    // script sends only v1 record types (no rejections, no sequence gaps).
    var PLUGIN_PROTOCOL = (typeof __PLUGIN_PROTOCOL__ === "number")
        ? __PLUGIN_PROTOCOL__ : 0;
    var EXTENDED_RECORDS = PLUGIN_PROTOCOL >= 2;

    // Activation events (KWin 6: Workspace::windowActivated(Window*),
    // verified against the installed 6.8 headers). A null/deleted window
    // reports the empty uuid ("no active window"), same contract as the
    // kdotool "null" output. Consumers validate against their own window
    // lists; nothing is invented here.
    var activeEvents = EXTENDED_RECORDS
        && connectSignal(workspace.windowActivated, function (w) {
            if (dead) return;
            var uuid = "";
            try {
                if (w && !w.deleted) uuid = String(w.internalId);
            } catch (e) { uuid = ""; }
            send({ type: "active", uuid: uuid });
        });

    // Active output changes. The only real C++ signal is
    // Workspace::activeOutputChanged (workspace.h, KWin 6.8); on this KWin
    // the scripting wrapper does not expose it (rig-measured), in which case
    // connectSignal returns false and the shell keeps its output polling —
    // a graceful miss. No alternative spelling is tried: a signal name that
    // exists nowhere in the installed headers must not be invented.
    var outputEvents = EXTENDED_RECORDS
        && connectSignal(workspace.activeOutputChanged, function (out) {
            if (dead) return;
            var name = "";
            try { if (out && out.name) name = String(out.name); } catch (e) {}
            send({ type: "output", name: name });
        });

    // Initial authoritative snapshot of existing normal windows.
    var existing = [];
    try { existing = workspace.windowList() || []; } catch (e) { existing = []; }
    var records = [];
    var activeUuid = "";
    for (var i = 0; i < existing.length; i++) {
        var w = existing[i];
        if (!w) continue;
        try {
            // Window::active (bool, KWin 6); "activated" accepted for
            // robustness against renames — absent properties read undefined.
            if (!activeUuid && !w.deleted && (w.active === true || w.activated === true)) {
                activeUuid = String(w.internalId);
            }
        } catch (e) {}
        if (watchWindow(w)) records.push(windowRecord(w));
    }
    send({
        type: "snapshot",
        desktop: currentDesktopId(),
        windows: records,
        active: activeUuid,
        activeEvents: activeEvents,
        outputEvents: outputEvents
    });

    // Delivery handshake: a standalone active record right after the
    // snapshot proves end-to-end that the receiver's plugin accepts the
    // extended record types. The shell only suppresses its 1 s active-window
    // poll once such a record actually arrives; a plugin built before this
    // extension never receives the record type at all (see EXTENDED_RECORDS)
    // and the poll keeps its cadence.
    if (activeEvents) send({ type: "active", uuid: activeUuid });
    // Output handshake when the current active output name is readable.
    // workspace.activeScreen is the real KWin scripting property for the
    // active output (KDE's own shipped scripts compare window.output
    // against it); it is an output object on KWin 6 and has no change
    // signal, so it can seed the name but never replace polling. The C++
    // accessor spelling workspace.activeOutput is kept as a fallback.
    // Without a readable name the receiver keeps its output polling
    // (bounded, correct).
    if (outputEvents) {
        try {
            var ao = workspace.activeScreen || workspace.activeOutput;
            if (ao) {
                var name = (typeof ao === "string") ? ao : String(ao.name || "");
                if (name) send({ type: "output", name: name });
            }
        } catch (e) {}
    }
})();
