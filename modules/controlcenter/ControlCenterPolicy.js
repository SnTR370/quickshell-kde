.pragma library

// Pure geometry policy helpers for Control Center popup stability.
// Keeping popup height page-independent prevents mapped Wayland xdg_popup
// resizes during inline page switches (Overview <-> Network/Audio/Display/Power),
// which otherwise cause compositor buffer/input distortion.

function stablePopupHeight(overviewBodyHeight, headerHeight, maxHeight, minHeight) {
    const body = (typeof overviewBodyHeight === "number" && isFinite(overviewBodyHeight) && overviewBodyHeight > 0)
        ? overviewBodyHeight
        : 0;
    const header = (typeof headerHeight === "number" && isFinite(headerHeight) && headerHeight > 0)
        ? headerHeight
        : 36;
    const floor = (typeof minHeight === "number" && isFinite(minHeight) && minHeight > 0)
        ? minHeight
        : 420;
    // 28px outer margins + 12px layout spacing + 4px bottom breathing room = 44px chrome
    const natural = Math.max(floor, Math.ceil(header + body + 44));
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
