.pragma library

var UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

function normalizeUuid(raw) {
    if (raw === undefined || raw === null) return "";
    var s = String(raw).trim().replace(/^0_/, "").replace(/[{}]/g, "").toLowerCase();
    return UUID_RE.test(s) ? s : "";
}

function collectWindowUuids(appWindows) {
    var out = [];
    var seen = {};
    if (!appWindows || appWindows.length === undefined) return out;
    for (var i = 0; i < appWindows.length; i++) {
        var w = appWindows[i];
        var id = normalizeUuid(w && w.id !== undefined ? w.id : w);
        if (id && !seen[id]) {
            seen[id] = true;
            out.push(id);
        }
    }
    return out;
}

function extractWinIds(rawWinIdList) {
    if (rawWinIdList === undefined || rawWinIdList === null) return [];
    if (typeof rawWinIdList === "string") {
        var single = normalizeUuid(rawWinIdList);
        return single ? [single] : [];
    }
    if (typeof rawWinIdList === "object" && rawWinIdList.length !== undefined) {
        return collectWindowUuids(rawWinIdList);
    }
    return [];
}

// Compute dock-window-local logical icon geometry (for Wayland protocols such
// as zwlr_foreign_toplevel_handle_v1::set_rectangle and KWin surface-relative
// geometry hints). Coordinates remain logical (DPR-independent).
function buildLocalGeometryRect(localX, localY, width, height) {
    var w = Math.round(Number(width) || 0);
    var h = Math.round(Number(height) || 0);
    if (w <= 0 || h <= 0) {
        return { x: 0, y: 0, width: 0, height: 0, valid: false };
    }
    return {
        x: Math.round(Number(localX) || 0),
        y: Math.round(Number(localY) || 0),
        width: w,
        height: h,
        valid: true
    };
}

// Compute logical screen-space icon geometry for native taskbar publication.
// Qt Quick item coordinates and Wayland surface coordinates are both logical
// (DPR-independent), so fractional scaling is handled consistently without
// multiplying by devicePixelRatio.
function buildGeometryRect(localX, localY, width, height, screenX, screenY) {
    var w = Math.round(Number(width) || 0);
    var h = Math.round(Number(height) || 0);
    if (w <= 0 || h <= 0) {
        return { x: 0, y: 0, width: 0, height: 0, valid: false };
    }
    var x = Math.round((Number(screenX) || 0) + (Number(localX) || 0));
    var y = Math.round((Number(screenY) || 0) + (Number(localY) || 0));
    return { x: x, y: y, width: w, height: h, valid: true };
}

function shouldPublish(state) {
    if (!state) return false;
    if (!state.dockVisible || !state.dockRevealed) return false;
    if (!state.itemVisible || state.isDragging || state.isStack) return false;
    if ((Number(state.windowCount) || 0) <= 0) return false;
    if ((Number(state.width) || 0) <= 0 || (Number(state.height) || 0) <= 0) return false;
    return true;
}

function diffUuids(prevUuids, nextUuids) {
    var prev = Array.isArray(prevUuids) ? prevUuids : [];
    var next = Array.isArray(nextUuids) ? nextUuids : [];
    var nextSet = {};
    for (var i = 0; i < next.length; i++) nextSet[next[i]] = true;
    var removed = [];
    for (var j = 0; j < prev.length; j++) {
        if (!nextSet[prev[j]]) removed.push(prev[j]);
    }
    return { removed: removed, active: next.slice() };
}
