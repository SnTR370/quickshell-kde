.pragma library

// Pure deterministic policy and global stream lease coordinator for
// KDE-native dock live window previews.
// No QML/Qt/KWin/PipeWire runtime side effects; unit-testable under Node vm.

var DEFAULT_MAX_STREAMS = 6;
var MIN_MAX_STREAMS = 1;
var MAX_MAX_STREAMS = 12;
var DEFAULT_DEBOUNCE_MS = 120;
var DEFAULT_SCROLL_SETTLE_MS = 90;
var DEFAULT_FRAME_TIMEOUT_MS = 1800;

// Mirrors KPipeWire PipeWireSourceItem::StreamState enum values.
var STREAM_STATE_ERROR = 0;
var STREAM_STATE_UNCONNECTED = 1;
var STREAM_STATE_CONNECTING = 2;
var STREAM_STATE_PAUSED = 3;
var STREAM_STATE_STREAMING = 4;

var UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

// Process-wide single-popup stream lease registry (shared across all monitors
// because this file is a QML `.pragma library`). Prevents simultaneous popups
// on different outputs from bypassing the global dockLivePreviewMaxStreams cap.
var _leaseSeq = 0;
var _activeLeaseOwner = "";
var _activeLeaseRevoke = null;

function nextLeaseOwnerId() {
    _leaseSeq += 1;
    return "chooser-" + _leaseSeq;
}

function claimStreamLease(ownerId, onRevoked) {
    var id = String(ownerId || "").trim();
    if (!id) return false;
    if (_activeLeaseOwner && _activeLeaseOwner !== id) {
        var prevRevoke = _activeLeaseRevoke;
        _activeLeaseOwner = "";
        _activeLeaseRevoke = null;
        if (typeof prevRevoke === "function") {
            prevRevoke();
        }
    }
    _activeLeaseOwner = id;
    _activeLeaseRevoke = (typeof onRevoked === "function") ? onRevoked : null;
    return true;
}

function releaseStreamLease(ownerId) {
    var id = String(ownerId || "").trim();
    if (!id || _activeLeaseOwner !== id) return false;
    _activeLeaseOwner = "";
    _activeLeaseRevoke = null;
    return true;
}

function activeStreamLeaseOwner() {
    return _activeLeaseOwner;
}

function resetStreamLeaseRegistry() {
    _activeLeaseOwner = "";
    _activeLeaseRevoke = null;
}

function clampMaxStreams(value) {
    if (value === null || value === undefined || value === "" || typeof value === "boolean") {
        return DEFAULT_MAX_STREAMS;
    }
    var n = Number(value);
    if (!Number.isFinite(n)) return DEFAULT_MAX_STREAMS;
    var i = Math.trunc(n);
    if (i < MIN_MAX_STREAMS) return MIN_MAX_STREAMS;
    if (i > MAX_MAX_STREAMS) return MAX_MAX_STREAMS;
    return i;
}

// Normalize a KWin window identifier to canonical lowercase RFC-4122 UUID.
// Strips optional WindowsRunner "0_" prefix and "{}" braces.
// Returns "" for invalid values or titles (never permits title-based identity).
function canonicalWindowUuid(rawId) {
    if (rawId === null || rawId === undefined) return "";
    var s = String(rawId).trim().replace(/^0_/, "").replace(/[{}]/g, "").toLowerCase();
    return UUID_RE.test(s) ? s : "";
}

// Format passed to TaskManager.ScreencastingRequest.uuid -> KWin QUuid(winid).
function formatKWinScreencastUuid(rawId) {
    return canonicalWindowUuid(rawId);
}

// Guard asynchronous stream/timer callbacks against stale popup generations
// or recycled delegates pointing at a different window UUID.
function acceptCallback(callbackGeneration, currentGeneration, callbackUuid, currentUuid) {
    if (typeof callbackGeneration !== "number" || typeof currentGeneration !== "number") return false;
    if (callbackGeneration !== currentGeneration) return false;
    var a = canonicalWindowUuid(callbackUuid);
    var b = canonicalWindowUuid(currentUuid);
    return a.length > 0 && a === b;
}

// Deterministic capability decision for KDE-native PipeWire window previews.
// Distinguishes OpenGL DMA-BUF, Vulkan MemFd fallback, and unsupported hosts.
// Prefers actual runtime GraphicsInfo.api when known over env-var hints alone.
function evaluateCapability(ctx) {
    var c = ctx || {};
    if (c.enabled === false) {
        return {
            supported: false,
            allowDmaBuf: false,
            mode: "fallback",
            reason: "disabled-by-config"
        };
    }
    if (!c.isLiveKWinSession) {
        return {
            supported: false,
            allowDmaBuf: false,
            mode: "fallback",
            reason: "not-live-kwin"
        };
    }
    var sessionType = String(c.sessionType || "").trim().toLowerCase();
    if (sessionType === "x11") {
        return {
            supported: false,
            allowDmaBuf: false,
            mode: "fallback",
            reason: "x11-unsupported"
        };
    }
    if (c.isWayland === false) {
        return {
            supported: false,
            allowDmaBuf: false,
            mode: "fallback",
            reason: "wayland-required"
        };
    }
    if (typeof c.waylandDisplay === "string" && c.waylandDisplay.trim().length === 0) {
        return {
            supported: false,
            allowDmaBuf: false,
            mode: "fallback",
            reason: "wayland-display-missing"
        };
    }
    if (c.sandboxed === true) {
        return {
            supported: false,
            allowDmaBuf: false,
            mode: "fallback",
            reason: "sandboxed-client-blocked"
        };
    }
    if (c.modulesAvailable === false) {
        return {
            supported: false,
            allowDmaBuf: false,
            mode: "fallback",
            reason: "native-qml-modules-unavailable"
        };
    }
    var quickBackend = String(c.quickBackend || "").trim().toLowerCase();
    var graphicsApi = String(c.graphicsApi || "").trim().toLowerCase();
    if (quickBackend === "software" || quickBackend === "softwarecontext"
            || graphicsApi === "software" || graphicsApi === "null") {
        return {
            supported: false,
            allowDmaBuf: false,
            mode: "fallback",
            reason: "software-scenegraph"
        };
    }
    var rhiBackend = String(c.rhiBackend || "").trim().toLowerCase();
    if (graphicsApi === "vulkan" || (graphicsApi === "" && rhiBackend === "vulkan")) {
        // KPipeWire 6.8.3 PipeWireSourceItem::updateTextureDmaBuf requires
        // QSGRendererInterface::OpenGLContextResource; disable DMA-BUF on
        // Vulkan RHI so PipeWire negotiates MemFd instead of blank frames.
        return {
            supported: true,
            allowDmaBuf: false,
            mode: "memfd",
            reason: "vulkan-rhi-memfd-fallback"
        };
    }
    return {
        supported: true,
        allowDmaBuf: true,
        mode: "dmabuf",
        reason: "kwin-pipewire-dmabuf"
    };
}

// Truthful user-facing description of evaluated capability for SettingsWindow
// and diagnostics. Never claims unsupported capture is available.
function describeCapability(cap) {
    var c = cap || {};
    var reason = String(c.reason || "");
    if (reason === "disabled-by-config") {
        return {
            tone: "muted",
            summary: "Disabled — window chooser uses compact icon and title rows (0 capture streams)."
        };
    }
    if (reason === "kwin-pipewire-dmabuf") {
        return {
            tone: "ok",
            summary: "Ready — KDE/KWin Wayland PipeWire capture (zero-copy OpenGL DMA-BUF)."
        };
    }
    if (reason === "vulkan-rhi-memfd-fallback") {
        return {
            tone: "warn",
            summary: "Ready (CPU MemFd fallback) — Vulkan RHI active; OpenGL RHI enables zero-copy DMA-BUF."
        };
    }
    if (reason === "native-qml-modules-unavailable") {
        return {
            tone: "warn",
            summary: "Unavailable — KDE PipeWire/TaskManager QML modules (org.kde.pipewire, org.kde.taskmanager) not found; using icon/title fallback."
        };
    }
    if (reason === "sandboxed-client-blocked") {
        return {
            tone: "warn",
            summary: "Unavailable — sandboxed clients (Flatpak/Snap) cannot bind KWin screencast; using icon/title fallback."
        };
    }
    if (reason === "x11-unsupported" || reason === "wayland-required" || reason === "wayland-display-missing") {
        return {
            tone: "warn",
            summary: "Unavailable — requires a KDE Plasma 6.8+ Wayland session; using icon/title fallback."
        };
    }
    if (reason === "software-scenegraph") {
        return {
            tone: "warn",
            summary: "Unavailable — software scenegraph renderer active; using icon/title fallback."
        };
    }
    return {
        tone: "warn",
        summary: "Unavailable — live KWin compositor session not detected; using icon/title fallback."
    };
}

// Compute minimal clamped Flickable contentY so a keyboard-focused row
// [itemY, itemY + itemHeight] stays completely inside the viewport.
function ensureRowVisibleContentY(contentY, viewportHeight, contentHeight, itemY, itemHeight) {
    var cy = Number(contentY);
    var vh = Number(viewportHeight);
    var ch = Number(contentHeight);
    var iy = Number(itemY);
    var ih = Number(itemHeight);
    if (!Number.isFinite(cy)) cy = 0;
    if (!Number.isFinite(vh) || vh <= 0 || !Number.isFinite(ch) || ch <= vh) return 0;
    if (!Number.isFinite(iy) || !Number.isFinite(ih) || ih <= 0) {
        return Math.max(0, Math.min(ch - vh, cy));
    }
    var nextY = cy;
    if (iy < cy) {
        nextY = iy;
    } else if (iy + ih > cy + vh) {
        nextY = (iy + ih) - vh;
    }
    var maxY = Math.max(0, ch - vh);
    if (nextY < 0) nextY = 0;
    if (nextY > maxY) nextY = maxY;
    return Math.round(nextY);
}

// Compute the exact inclusive index range [first, last] of delegates overlapping
// a Flickable viewport. Returns null when viewport metadata is not provided.
function computeVisibleRange(itemCount, viewport) {
    if (!viewport || typeof viewport !== "object") return null;
    var vh = Number(viewport.viewportHeight);
    var ih = Number(viewport.itemHeight);
    if (!Number.isFinite(vh) || vh <= 0 || !Number.isFinite(ih) || ih <= 0) return null;
    if (itemCount <= 0) return { first: 1, last: 0 };

    var spacing = Number(viewport.spacing);
    if (!Number.isFinite(spacing) || spacing < 0) spacing = 0;
    var stride = ih + spacing;
    var contentY = Number(viewport.contentY);
    if (!Number.isFinite(contentY) || contentY < 0) contentY = 0;
    var viewBottom = contentY + vh;

    var first = Math.floor(contentY / stride);
    if (first * stride + ih <= contentY + 0.001) {
        first += 1;
    }
    var last = Math.floor((viewBottom - 0.001) / stride);

    if (first < 0) first = 0;
    if (last >= itemCount) last = itemCount - 1;
    return { first: first, last: last };
}

// Normalize window items into stable, deterministic ListModel entries so
// WindowChooserPopup can diff in-place without recreating live PipeWire
// delegates on unrelated windowStateRevision ticks or title changes.
function normalizeWindowEntries(windows, fallbackTitle, fallbackIcon) {
    var list = Array.isArray(windows) ? windows : [];
    var out = [];
    var keyCounts = {};
    var defTitle = String(fallbackTitle || "");
    var defIcon = String(fallbackIcon || "window-duplicate");

    for (var i = 0; i < list.length; i++) {
        var w = list[i] || {};
        var rawId = (w.id !== null && w.id !== undefined) ? String(w.id) : "";
        var canon = canonicalWindowUuid(rawId);
        var baseKey = canon ? ("uuid:" + canon) : (rawId ? ("raw:" + rawId) : ("idx:" + i));
        var occ = keyCounts[baseKey] || 0;
        keyCounts[baseKey] = occ + 1;
        var rowKey = occ === 0 ? baseKey : (baseKey + "#" + occ);
        out.push({
            rowKey: rowKey,
            rawId: rawId,
            canonicalUuid: canon,
            windowTitle: (w.title && String(w.title).length > 0) ? String(w.title) : defTitle,
            windowIcon: (w.icon && String(w.icon).length > 0) ? String(w.icon) : defIcon
        });
    }
    return out;
}

// Compute minimal ListModel mutations (remove / move / insert / update) to
// transform `currentKeys` into `nextEntries` while preserving unchanged rows
// and their active PipeWire stream delegates.
function diffWindowEntries(currentKeys, nextEntries) {
    var cur = Array.isArray(currentKeys) ? currentKeys.slice() : [];
    var next = Array.isArray(nextEntries) ? nextEntries : [];
    var ops = [];

    var nextSet = {};
    for (var n = 0; n < next.length; n++) {
        nextSet[next[n].rowKey] = true;
    }

    for (var r = cur.length - 1; r >= 0; r--) {
        if (!nextSet[cur[r]]) {
            ops.push({ op: "remove", index: r });
            cur.splice(r, 1);
        }
    }

    for (var i = 0; i < next.length; i++) {
        var entry = next[i];
        var existing = cur.indexOf(entry.rowKey, i);
        if (existing === -1) {
            ops.push({ op: "insert", index: i, entry: entry });
            cur.splice(i, 0, entry.rowKey);
        } else {
            if (existing !== i) {
                ops.push({ op: "move", from: existing, to: i });
                var moved = cur.splice(existing, 1)[0];
                cur.splice(i, 0, moved);
            }
            ops.push({ op: "update", index: i, entry: entry });
        }
    }

    return ops;
}

// Defense-in-depth exclusion of QS-KDE's own Quickshell surfaces so a shell
// surface can never be scheduled for recursive self-capture. Matches identity
// metadata only (never window titles).
function isInternalShellEntry(w) {
    if (!w || typeof w !== "object") return false;
    var fields = [w.desktopFile, w.resourceClass, w.resourceName, w.appId];
    var hasMeta = false;
    for (var i = 0; i < fields.length; i++) {
        var tok = String(fields[i] || "").trim().toLowerCase().replace(/\.desktop$/, "");
        if (!tok) continue;
        if (i < 3) hasMeta = true;
        if (tok === "org.quickshell" || tok === "quickshell"
                || tok === "window-org.quickshell" || tok === "window-quickshell"
                || tok.indexOf("quickshell:") === 0) {
            return true;
        }
    }
    if (!hasMeta) {
        var icon = String((w.rawIcon !== undefined ? w.rawIcon : w.icon) || "").trim().toLowerCase().replace(/\.desktop$/, "");
        if (icon === "org.quickshell" || icon === "quickshell") return true;
    }
    return false;
}

// Compute the bounded, deduplicated set of active window streams for a popup.
// - Lazily produces zero streams while closed, disabled, unsettled, or without lease.
// - Rejects non-UUID entries (no title fallback).
// - Deduplicates identical canonical UUIDs (prevents duplicate streams).
// - Restricts capture to viewport-visible rows when `opts.viewport` is supplied
//   (zero offscreen clipped capture).
// - Bounds concurrent streams to maxStreams (prioritizing hoveredUuid if valid
//   and eligible).
// - Drops closed/removed windows automatically on list reconciliation.
function planActiveStreams(windows, opts) {
    var o = opts || {};
    var gen = typeof o.generation === "number" ? o.generation : 0;
    var maxStreams = clampMaxStreams(o.maxStreams);
    var result = {
        generation: gen,
        activeUuids: [],
        slotsByUuid: {},
        offscreenIndices: {},
        cappedCount: 0,
        offscreenCount: 0,
        skippedInvalid: 0,
        duplicateCount: 0
    };

    if (!o.enabled || !o.popupVisible || !o.settled || o.hasLease === false
            || !Array.isArray(windows) || windows.length === 0) {
        return result;
    }

    var windowStates = (o.windowStates && typeof o.windowStates === "object") ? o.windowStates : {};
    var visRange = computeVisibleRange(windows.length, o.viewport);
    var seen = {};
    var eligible = [];

    for (var i = 0; i < windows.length; i++) {
        var w = windows[i];
        if (isInternalShellEntry(w)) {
            result.skippedInvalid += 1;
            continue;
        }
        var uuid = canonicalWindowUuid(w ? w.id : "");
        if (!uuid) {
            result.skippedInvalid += 1;
            continue;
        }
        if (seen[uuid]) {
            result.duplicateCount += 1;
            continue;
        }
        seen[uuid] = true;

        if (visRange !== null && (i < visRange.first || i > visRange.last)) {
            result.offscreenIndices[i] = true;
            result.offscreenCount += 1;
            continue;
        }

        var st = windowStates[uuid];
        eligible.push({
            uuid: uuid,
            index: i,
            minimized: !!(st && st.minimized)
        });
    }

    if (eligible.length === 0) {
        return result;
    }

    var selected = eligible.slice(0, maxStreams);
    var hoveredUuid = canonicalWindowUuid(o.hoveredUuid);
    if (hoveredUuid && eligible.length > maxStreams) {
        var inSelected = false;
        for (var j = 0; j < selected.length; j++) {
            if (selected[j].uuid === hoveredUuid) {
                inSelected = true;
                break;
            }
        }
        if (!inSelected) {
            for (var k = maxStreams; k < eligible.length; k++) {
                if (eligible[k].uuid === hoveredUuid) {
                    selected[selected.length - 1] = eligible[k];
                    break;
                }
            }
        }
    }

    result.cappedCount = Math.max(0, eligible.length - selected.length);

    for (var m = 0; m < selected.length; m++) {
        var entry = selected[m];
        result.activeUuids.push(entry.uuid);
        result.slotsByUuid[entry.uuid] = {
            uuid: entry.uuid,
            index: entry.index,
            active: true,
            minimized: entry.minimized,
            generation: gen
        };
    }

    return result;
}

// Resolve the unique stream slot owned by a Repeater delegate.
// Enforces both canonical UUID match AND delegate index ownership so duplicate
// upstream entries can never activate two streams for the same KWin window.
function slotForDelegate(plan, delegateIndex, rawId) {
    if (!plan || !plan.slotsByUuid) return null;
    var uuid = canonicalWindowUuid(rawId);
    if (!uuid) return null;
    var slot = plan.slotsByUuid[uuid];
    if (!slot || slot.index !== delegateIndex) return null;
    return slot;
}

function isDelegateOffscreen(plan, delegateIndex) {
    return !!(plan && plan.offscreenIndices && plan.offscreenIndices[delegateIndex]);
}

// Honest presentation state for an individual preview surface.
// Never reports "live" unless PipeWireSourceItem is actively streaming and has
// delivered a real frame with positive dimensions for the current generation
// and active node.
function resolveSlotState(input) {
    var s = input || {};
    if (s.generationMatches === false) return "stale";
    if (!s.capabilitySupported) return "fallback-unsupported";
    if (s.settled === false) return "idle";
    if (s.offscreen === true && !s.slotAllocated) return "idle";
    if (!s.slotAllocated) return "fallback-capped";
    if (s.streamClosed === true || s.failed || s.timedOut) return "fallback-unavailable";

    var hasStreamState = (typeof s.streamState === "number" && Number.isFinite(s.streamState));
    if (hasStreamState) {
        if (s.streamState === STREAM_STATE_ERROR) return "fallback-unavailable";
        // PipeWire streams legitimately traverse Paused during initial link
        // negotiation before the first frame arrives. Only classify Paused as
        // stale once a frame was previously delivered (or ready is stuck true).
        if (s.streamState === STREAM_STATE_PAUSED && (s.hadLiveFrame === true || s.ready === true)) {
            return "fallback-stale";
        }
    }

    var hasPositiveSize = (Number(s.streamWidth) > 0) && (Number(s.streamHeight) > 0);
    var hasNode = Number(s.nodeId) > 0;
    var isStreaming = !hasStreamState || s.streamState === STREAM_STATE_STREAMING;
    if (s.ready === true && hasPositiveSize && hasNode && isStreaming) {
        return "live";
    }
    if (s.streamRequested) {
        return "connecting";
    }
    return "idle";
}

function fallbackLabelForState(state, minimized) {
    if (state === "live") return "";
    if (state === "connecting") return minimized ? "Minimized" : "Loading preview";
    if (state === "fallback-capped") return "Preview limit reached";
    if (state === "fallback-stale") return minimized ? "Minimized (paused)" : "Preview paused";
    if (state === "fallback-unavailable") return minimized ? "Minimized window" : "Preview unavailable";
    return minimized ? "Minimized" : "";
}

// Pure dismissal predicate for passive dock hover previews.
// Returns true whenever a visible hover-mode preview has the pointer outside
// BOTH its anchor dock icon and the preview popup surface itself.
function shouldArmHoverDismiss(state) {
    var s = state || {};
    if (!s.hoverMode || !s.visible) return false;
    return !(Boolean(s.anchorHovered) || Boolean(s.popupHovered));
}
