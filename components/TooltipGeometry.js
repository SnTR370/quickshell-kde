.pragma library

// Quickshell window geometry is expressed in logical pixels. The compositor
// applies fractional scale factors to those values, so the tooltip budget is
// a logical-pixel calculation and does not need a DPR multiplier here.
function maxPopupWidth(screenWidth, edgeMargin, maxWidth) {
    const width = Number(screenWidth) || 0;
    const margin = Math.max(0, Number(edgeMargin) || 8);
    const cap = Math.max(1, Number(maxWidth) || 360);

    if (!isFinite(width) || width <= 0) return cap;
    return Math.max(1, Math.min(cap, Math.floor(width - margin)));
}
