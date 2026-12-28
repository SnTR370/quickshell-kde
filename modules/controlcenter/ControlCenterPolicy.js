.pragma library

// Pure geometry & scaling policy helpers for Control Center popup stability.
// Keeping popup height page-independent prevents mapped Wayland xdg_popup
// resizes during inline page switches (Overview <-> Network/Audio/Display/Power),
// which otherwise cause compositor buffer/input distortion.
// Scaling operates on real layout metrics (never a visual transform) so input
// geometry matches visual geometry 1:1 across all monitors and resolutions.

const BASE_WIDTH = 386;
const MIN_SCALE = 0.80;
const MAX_SCALE = 1.30;
const MIN_OPACITY = 0.20;
const MAX_OPACITY = 1.00;

function clampScale(scale) {
    if (typeof scale !== "number" || !isFinite(scale)) return 1.0;
    return Math.round(Math.max(MIN_SCALE, Math.min(MAX_SCALE, scale)) * 100) / 100;
}

function clampOpacity(opacity) {
    if (typeof opacity !== "number" || !isFinite(opacity)) return 0.80;
    return Math.round(Math.max(MIN_OPACITY, Math.min(MAX_OPACITY, opacity)) * 100) / 100;
}

function scaledPx(basePx, scale, minPx) {
    const base = (typeof basePx === "number" && isFinite(basePx)) ? basePx : 0;
    const s = clampScale(scale);
    const floor = (typeof minPx === "number" && isFinite(minPx) && minPx > 0) ? minPx : 1;
    return Math.max(floor, Math.round(base * s));
}

function popupWidth(scale, screenMaxWidth) {
    const desired = Math.round(BASE_WIDTH * clampScale(scale));
    if (typeof screenMaxWidth === "number" && isFinite(screenMaxWidth) && screenMaxWidth > 0) {
        return Math.max(280, Math.min(desired, Math.floor(screenMaxWidth)));
    }
    return desired;
}

function stablePopupHeight(overviewBodyHeight, headerHeight, maxHeight, minHeight, chromeHeight) {
    const body = (typeof overviewBodyHeight === "number" && isFinite(overviewBodyHeight) && overviewBodyHeight > 0)
        ? overviewBodyHeight
        : 0;
    const header = (typeof headerHeight === "number" && isFinite(headerHeight) && headerHeight > 0)
        ? headerHeight
        : 36;
    const floor = (typeof minHeight === "number" && isFinite(minHeight) && minHeight > 0)
        ? minHeight
        : 420;
    // Default 44px chrome = 28px outer margins + 12px layout spacing + 4px bottom breathing room
    const chrome = (typeof chromeHeight === "number" && isFinite(chromeHeight) && chromeHeight > 0)
        ? chromeHeight
        : 44;
    const natural = Math.max(floor, Math.ceil(header + body + chrome));
    if (typeof maxHeight === "number" && isFinite(maxHeight) && maxHeight > 0) {
        return Math.max(260, Math.min(natural, Math.floor(maxHeight)));
    }
    return natural;
}

function viewportContentHeight(availableHeight, activePageImplicitHeight) {
    const avail = (typeof availableHeight === "number" && isFinite(availableHeight) && availableHeight > 0)
        ? availableHeight
        : 0;
    const page = (typeof activePageImplicitHeight === "number" && isFinite(activePageImplicitHeight) && activePageImplicitHeight > 0)
        ? activePageImplicitHeight
        : 0;
    return Math.max(avail, Math.ceil(page));
}

function lockedPopupHeight(visible, lockedHeight, computedHeight, screenMaxHeight) {
    const cap = (typeof screenMaxHeight === "number" && isFinite(screenMaxHeight) && screenMaxHeight > 0)
        ? Math.floor(screenMaxHeight)
        : 620;
    const comp = (typeof computedHeight === "number" && isFinite(computedHeight) && computedHeight > 0)
        ? Math.ceil(computedHeight)
        : 420;
    const clamped = Math.max(260, Math.min(comp, cap));
    if (visible && typeof lockedHeight === "number" && isFinite(lockedHeight) && lockedHeight > 0) {
        return Math.max(260, Math.min(Math.ceil(lockedHeight), cap));
    }
    return clamped;
}
