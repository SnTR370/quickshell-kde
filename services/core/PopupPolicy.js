.pragma library

var REOPEN_SUPPRESS_MS = 250;

function normalizeKind(kind) {
    if (kind === undefined || kind === null) return "default";
    var s = String(kind).trim();
    return s.length > 0 ? s : "default";
}

function createState() {
    return {
        activePopup: null,
        activeAnchor: null,
        activeKind: "",
        lastExternalAnchor: null,
        lastExternalKind: "",
        lastExternalMs: 0
    };
}

function clearExternalDismissal(state) {
    if (!state) return;
    state.lastExternalAnchor = null;
    state.lastExternalKind = "";
    state.lastExternalMs = 0;
}

function shouldSuppressReopen(state, anchor, kind, nowMs) {
    if (!state || anchor === null || anchor === undefined) return false;
    if (state.lastExternalAnchor !== anchor) return false;
    if (state.lastExternalKind !== normalizeKind(kind)) return false;
    var elapsed = Number(nowMs) - Number(state.lastExternalMs);
    return elapsed >= 0 && elapsed <= REOPEN_SUPPRESS_MS;
}

function recordOpen(state, popup, anchor, kind) {
    if (!state) return null;
    var previous = (state.activePopup && state.activePopup !== popup)
        ? state.activePopup
        : null;
    clearExternalDismissal(state);
    state.activePopup = popup || null;
    state.activeAnchor = anchor !== undefined ? anchor : null;
    state.activeKind = popup ? normalizeKind(kind) : "";
    return previous;
}

function recordClosed(state, popup, external, nowMs, fallbackAnchor, fallbackKind) {
    if (!state) return false;
    var wasActive = (state.activePopup === popup);
    var anchor = wasActive ? state.activeAnchor : (fallbackAnchor !== undefined ? fallbackAnchor : null);
    var kind = wasActive ? state.activeKind : normalizeKind(fallbackKind);

    if (external && anchor !== null && anchor !== undefined) {
        state.lastExternalAnchor = anchor;
        state.lastExternalKind = normalizeKind(kind);
        state.lastExternalMs = Number(nowMs) || 0;
    } else if (!external && state.lastExternalAnchor === anchor && state.lastExternalKind === normalizeKind(kind)) {
        clearExternalDismissal(state);
    }

    if (wasActive) {
        state.activePopup = null;
        state.activeAnchor = null;
        state.activeKind = "";
    }
    return wasActive;
}

function canShowTooltip(state, tooltipParentWindow) {
    if (!state || state.activePopup === null || state.activePopup === undefined) {
        return true;
    }
    return tooltipParentWindow === state.activePopup;
}
