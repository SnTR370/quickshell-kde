.pragma library

// Pure merge/validation for KWinEventBridge record batches (P0 #9 Intellihide).
//
// The compiled bridge already validated the envelope (trusted sender,
// generation, sequence); everything here is side-effect free so it can run
// under node in the regression tests. Records are validated strictly:
// malformed data is skipped, never merged, and truthy values never confirm
// window state (conservative obstruction semantics, see Intellihide.js).

var UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
var DESKTOP_ID_RE = /^[a-zA-Z0-9._-]+$/;

// KWin internalId prints as "{uuid}"; scanner ids may carry a "0_" prefix.
function cleanUuid(raw) {
    if (typeof raw !== "string") return "";
    var s = raw.replace(/^0_/, "").replace(/[{}]/g, "").trim().toLowerCase();
    return UUID_RE.test(s) ? s : "";
}

function desktopIds(raw) {
    if (!Array.isArray(raw)) return null;
    var out = [];
    for (var i = 0; i < raw.length; i++) {
        if (typeof raw[i] !== "string") return null;
        var id = raw[i].trim();
        if (!id || !DESKTOP_ID_RE.test(id)) return null;
        out.push(id);
    }
    return out;
}

function rectFields(raw) {
    var out = {};
    var keys = ["x", "y", "width", "height"];
    for (var i = 0; i < keys.length; i++) {
        var k = keys[i];
        if (typeof raw[k] !== "number" || !isFinite(raw[k])) return null;
        out[k] = Math.round(raw[k]);
    }
    return out;
}

// Returns a normalized internal record, or null when the record is invalid.
function validateWindowRecord(raw) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
    var uuid = cleanUuid(raw.uuid);
    if (!uuid) return null;
    if (typeof raw.output !== "string") return null;
    var desks = desktopIds(raw.desktops);
    if (desks === null) return null;
    var rect = rectFields(raw);
    if (rect === null) return null;
    if (typeof raw.maximizeMode !== "number" || !isFinite(raw.maximizeMode)) return null;
    var bools = ["minimized", "maximized", "fullScreen", "keepAbove", "onAllDesktops", "specialWindow"];
    for (var i = 0; i < bools.length; i++) {
        if (typeof raw[bools[i]] !== "boolean") return null;
    }
    var caps = ["minimizable", "maximizable", "fullScreenable", "closeable", "moveable", "moveableAcrossScreens"];
    var capOut = {};
    for (var c = 0; c < caps.length; c++) {
        var key = caps[c];
        if (raw[key] === undefined) { capOut[key] = true; continue; }
        if (typeof raw[key] !== "boolean") return null;
        capOut[key] = raw[key];
    }
    return {
        uuid: uuid,
        output: raw.output.trim(),
        minimized: raw.minimized === true,
        maximizeMode: Math.round(raw.maximizeMode),
        fullScreen: raw.fullScreen === true,
        keepAbove: raw.keepAbove === true,
        onAllDesktops: raw.onAllDesktops === true,
        specialWindow: raw.specialWindow === true,
        desktops: desks,
        x: rect.x, y: rect.y, width: rect.width, height: rect.height,
        minimizable: capOut.minimizable,
        maximizable: capOut.maximizable,
        fullScreenable: capOut.fullScreenable,
        closeable: capOut.closeable,
        moveable: capOut.moveable,
        moveableAcrossScreens: capOut.moveableAcrossScreens
    };
}

// Same state shape as parseWindowOutputsJson() snapshot entries.
function toState(rec) {
    return {
        minimized: rec.minimized,
        minimizable: rec.minimizable,
        maximized: ((rec.maximizeMode & 3) === 3),
        maximizeMode: rec.maximizeMode,
        maximizable: rec.maximizable,
        fullScreen: rec.fullScreen,
        fullScreenable: rec.fullScreenable,
        keepAbove: rec.keepAbove,
        keepAboveable: !rec.specialWindow,
        closeable: rec.closeable,
        moveable: rec.moveable,
        moveableAcrossScreens: rec.moveableAcrossScreens,
        onAllDesktops: rec.onAllDesktops,
        desktops: rec.desktops,
        x: rec.x, y: rec.y, width: rec.width, height: rec.height
    };
}

function validDesktopId(raw) {
    if (typeof raw !== "string") return "";
    var id = raw.trim();
    return (id && DESKTOP_ID_RE.test(id)) ? id : "";
}

var OUTPUT_NAME_RE = /^[a-zA-Z0-9._-]+$/;

// {type:"active", uuid} — uuid is the raw KWin internalId ("{...}"), or ""
// for "no active window". Returns { ok, cleaned, raw }; ok=false when the
// payload is malformed and must be skipped.
function validateActivePayload(payload) {
    if (!payload || typeof payload.uuid !== "string") return { ok: false };
    var raw = payload.uuid.trim();
    if (raw === "" || raw === "null") return { ok: true, cleaned: "", raw: "" };
    var cleaned = cleanUuid(raw);
    if (!cleaned) return { ok: false };
    return { ok: true, cleaned: cleaned, raw: raw };
}

// {type:"output", name} — name is an output name or "" (unknown).
function validOutputName(raw) {
    if (typeof raw !== "string") return null;
    var name = raw.trim();
    if (!name) return "";
    return OUTPUT_NAME_RE.test(name) ? name : null;
}

// Apply one parsed payload to (states, outputs). Mutates the maps; snapshot
// replaces them atomically. Returns true when the payload was applied.
function applyPayload(states, outputs, payload) {
    if (!payload || typeof payload !== "object" || Array.isArray(payload)) return false;
    var type = payload.type;

    if (type === "snapshot") {
        if (!Array.isArray(payload.windows)) return false;
        var nextStates = {};
        var nextOutputs = {};
        for (var i = 0; i < payload.windows.length; i++) {
            var rec = validateWindowRecord(payload.windows[i]);
            if (!rec) return false; // atomic: one bad record rejects the snapshot
            nextStates[rec.uuid] = toState(rec);
            if (rec.output) nextOutputs[rec.uuid] = rec.output;
        }
        for (var sk in states) delete states[sk];
        for (var nk in nextStates) states[nk] = nextStates[nk];
        for (var ok in outputs) delete outputs[ok];
        for (var no in nextOutputs) outputs[no] = nextOutputs[no];
        return true;
    }

    if (type === "update") {
        var rec2 = validateWindowRecord(payload.window);
        if (!rec2) return false;
        states[rec2.uuid] = toState(rec2);
        if (rec2.output) outputs[rec2.uuid] = rec2.output;
        else delete outputs[rec2.uuid];
        return true;
    }

    if (type === "remove") {
        var uuid = cleanUuid(payload.uuid);
        if (!uuid) return false;
        delete states[uuid];
        delete outputs[uuid];
        return true;
    }

    return false;
}

// payloads: array of parsed payload objects (order preserved).
// Returns { ok, states, outputs, desktopId, changed, applied, skipped,
//           activeId, activeIdRaw, outputName, activeEvents, outputEvents }.
// states/outputs are fresh maps; the caller assigns them for QML reactivity.
// activeId/activeIdRaw/outputName are null when no payload in the batch
// carried the information; "" is an explicit "none/unknown" value and is
// distinct from null. hasSnapshot is true when the batch carried a snapshot
// (a fresh script generation — any earlier end-to-end proof belongs to a
// dead generation). activeEvent/outputEvent are true only when a genuine
// (non-snapshot) active/output record was applied in this batch — that
// arrival, not a snapshot claim, proves the end-to-end event path.
// activeEvents/outputEvents are booleans only when a snapshot in the batch
// reported the capability, otherwise undefined.
function applyBatch(states, outputs, payloads) {
    if (!payloads || !Array.isArray(payloads)) return { ok: false };

    var st = {};
    var srcStates = (states && typeof states === "object") ? states : {};
    for (var k in srcStates) st[k] = srcStates[k];
    var out = {};
    var srcOutputs = (outputs && typeof outputs === "object") ? outputs : {};
    for (var o in srcOutputs) out[o] = srcOutputs[o];

    var desktopId = "";
    var applied = 0;
    var skipped = 0;
    var changed = false;
    var activeId = null;
    var activeIdRaw = null;
    var outputName = null;
    var activeEvents;
    var outputEvents;
    var activeEvent = false;
    var outputEvent = false;
    var hasSnapshot = false;

    for (var i = 0; i < payloads.length; i++) {
        var payload = payloads[i];
        if (payload && payload.type === "desktop") {
            var desk = validDesktopId(payload.desktop);
            if (desk) { desktopId = desk; applied++; }
            else skipped++;
            continue;
        }
        if (payload && payload.type === "active") {
            var act = validateActivePayload(payload);
            if (act.ok) {
                activeId = act.cleaned;
                activeIdRaw = act.raw;
                activeEvent = true;
                applied++;
            } else {
                skipped++;
            }
            continue;
        }
        if (payload && payload.type === "output") {
            var outName = validOutputName(payload.name);
            if (outName !== null) { outputName = outName; outputEvent = true; applied++; }
            else skipped++;
            continue;
        }
        if (applyPayload(st, out, payload)) {
            applied++;
            changed = true;
            if (payload.type === "snapshot") {
                hasSnapshot = true;
                var snapDesk = validDesktopId(payload.desktop);
                if (snapDesk) desktopId = snapDesk;
                // Authoritative active window at load time; the field is
                // optional (older script templates omit it).
                if (typeof payload.active === "string") {
                    var snapAct = validateActivePayload({ uuid: payload.active });
                    if (snapAct.ok) {
                        activeId = snapAct.cleaned;
                        activeIdRaw = snapAct.raw;
                    }
                }
                if (typeof payload.activeEvents === "boolean") activeEvents = payload.activeEvents;
                if (typeof payload.outputEvents === "boolean") outputEvents = payload.outputEvents;
            }
        } else {
            skipped++;
        }
    }

    return {
        ok: true,
        states: st,
        outputs: out,
        desktopId: desktopId,
        changed: changed,
        applied: applied,
        skipped: skipped,
        activeId: activeId,
        activeIdRaw: activeIdRaw,
        outputName: outputName,
        activeEvents: activeEvents,
        outputEvents: outputEvents,
        activeEvent: activeEvent,
        outputEvent: outputEvent,
        hasSnapshot: hasSnapshot
    };
}

// True when the payload list changes window membership relative to the
// pre-batch states: a remove, a snapshot, or an update for a uuid that is
// not present yet. WindowService uses this to run one debounced scanner
// pass (titles/icons/app resolution) when the event bridge reports a
// window open/close, instead of idle 1 Hz polling.
function membershipChanged(states, payloads) {
    if (!payloads || !Array.isArray(payloads)) return false;
    var known = (states && typeof states === "object") ? states : {};
    for (var i = 0; i < payloads.length; i++) {
        var p = payloads[i];
        if (!p || typeof p !== "object") continue;
        if (p.type === "remove" || p.type === "snapshot") return true;
        if (p.type === "update" && p.window && typeof p.window.uuid === "string") {
            var uuid = cleanUuid(p.window.uuid);
            if (uuid && !known[uuid]) return true;
        }
    }
    return false;
}

// Readiness transition for one applied batch (AB-003 remediation R2).
//
// Pure, so the exact rule WindowService.qml executes is testable under node
// instead of being re-derived by reading QML source. `prev` is the consumer's
// current proof state { snapshotSeen, activeEvents, outputEvents }; `res` is an
// applyBatch() result. Rules:
//   - snapshotSeen comes only from a snapshot the merge layer ACTUALLY applied
//     (applyBatch reports hasSnapshot). A snapshot whose payload is rejected
//     (malformed windows array, or one bad window record — snapshots apply
//     atomically) proves nothing, so it can neither establish authority nor
//     cancel the plugin's recovery deadline.
//   - a fresh snapshot starts a new generation: the previous generation's
//     capability proofs are dropped first, then re-granted only by genuine
//     records of the new one (same doctrine as before).
//   - standalone capability records prove their capability ONLY inside a
//     snapshot-proven stream. A record arriving before any applied snapshot
//     (e.g. the handshake after a rejected snapshot) must not suppress the
//     shell's fallback polls.
function nextReadiness(prev, res) {
    var base = (prev && typeof prev === "object") ? prev : {};
    var applied = (res && typeof res === "object") ? res : {};
    var fresh = !!applied.hasSnapshot;
    var snapshotSeen = fresh || !!base.snapshotSeen;
    var prevActive = fresh ? false : !!base.activeEvents;
    var prevOutput = fresh ? false : !!base.outputEvents;
    return {
        snapshotSeen: snapshotSeen,
        activeEvents: snapshotSeen && (prevActive || !!applied.activeEvent),
        outputEvents: snapshotSeen && (prevOutput || !!applied.outputEvent)
    };
}

// Resolve BridgeHost.qml to an explicit local file:// URL when shellDir is an
// absolute filesystem path. Inside Quickshell, shell files run under the
// virtual qs:@/ URL scheme via QsUrlInterceptor; a relative Loader source
// ("bridge/BridgeHost.qml") stays on qs:@/qs/services/kwin/bridge/ and Qt's
// QQmlPluginImporter cannot resolve dynamic C++ plugins (.so) from a virtual
// scheme ("module \".\" plugin \"kwineventbridgeplugin\" not found").
// QsUrlInterceptor passes explicit file:// URLs through untouched so Qt sees a
// local qmldir directory and resolves libkwineventbridgeplugin.so + $ORIGIN.
function resolveBridgeHostUrl(shellDir) {
    var raw = (typeof shellDir === "string") ? shellDir.trim() : "";
    if (!raw) return "bridge/BridgeHost.qml";
    if (raw.indexOf("file://") === 0) {
        return raw.replace(/\/+$/, "") + "/services/kwin/bridge/BridgeHost.qml";
    }
    var dir = raw.replace(/\/+$/, "");
    if (!dir || dir.charAt(0) !== "/") return "bridge/BridgeHost.qml";
    var parts = dir.split("/");
    var encoded = [];
    for (var i = 0; i < parts.length; i++) {
        encoded.push(encodeURIComponent(parts[i]));
    }
    return "file://" + encoded.join("/") + "/services/kwin/bridge/BridgeHost.qml";
}
