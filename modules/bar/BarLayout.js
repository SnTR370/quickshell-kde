.pragma library

// Position the centre section on one axis (horizontal bar: width/x, vertical
// bar: height/y). The centre is exactly centred whenever the edge content
// leaves room. If edge content intrudes, the centre is shifted to the closest
// non-overlapping position; when neither side can be satisfied the smaller
// intrusion wins so the result stays deterministic and bounded.
function centerAxis(containerExtent, centerExtent, startExtent, endExtent, gap) {
    const container = Math.max(0, Number(containerExtent) || 0);
    const center = Math.max(0, Number(centerExtent) || 0);
    const start = Math.max(0, Number(startExtent) || 0);
    const end = Math.max(0, Number(endExtent) || 0);
    const spacing = Math.max(0, Number(gap) || 0);

    if (container <= 0 || center <= 0) return 0;

    const preferred = (container - center) / 2;
    const minPosition = start > 0 ? start + spacing : 0;
    const maxPosition = container - center - (end > 0 ? end + spacing : 0);
    const hardMin = 0;
    const hardMax = Math.max(0, container - center);

    let position;
    if (minPosition <= maxPosition) {
        position = Math.max(minPosition, Math.min(preferred, maxPosition));
    } else {
        // The edge sections together leave less room than the centre needs.
        // Pick the side that requires the smaller overlap, then clamp inside
        // the container so the centre can never leave the bar surface.
        const overlapAtMin = Math.max(0, minPosition - preferred);
        const overlapAtMax = Math.max(0, preferred - maxPosition);
        position = overlapAtMin <= overlapAtMax ? minPosition : maxPosition;
    }

    return Math.round(Math.max(hardMin, Math.min(position, hardMax)));
}

// True when the centre can sit at its preferred midpoint without overlapping
// either edge section.
function centerFits(containerExtent, centerExtent, startExtent, endExtent, gap) {
    const container = Math.max(0, Number(containerExtent) || 0);
    const center = Math.max(0, Number(centerExtent) || 0);
    const start = Math.max(0, Number(startExtent) || 0);
    const end = Math.max(0, Number(endExtent) || 0);
    const spacing = Math.max(0, Number(gap) || 0);
    if (container <= 0 || center <= 0) return false;
    const preferred = (container - center) / 2;
    return preferred >= (start > 0 ? start + spacing : 0)
        && preferred + center <= container - (end > 0 ? end + spacing : 0);
}

// Perpendicular PanelWindow thickness: includes the floating edge offset so
// the layer surface starts flush at the physical screen edge (margins = 0).
// That keeps KWin's strutRect aligned to the screen boundary without double-
// counting layer margins, while `mask: Region { item: barSurface }` keeps the
// floating gap completely click-through.
function barWindowThickness(barThickness, isFloating, edgeOffset) {
    const t = Math.max(1, Math.round(Number(barThickness) || 0));
    const off = isFloating ? Math.max(0, Math.round(Number(edgeOffset) || 0)) : 0;
    return t + off;
}

// Exclusive-zone policy is strictly independent from floating visual style:
// - reserveSpace=true (daily-driver default): reserves the exact bar footprint
//   (barThickness + floating edgeOffset, zero margin double-counting since
//   PanelWindow.margins stay 0) so maximized windows and desktop icons never
//   slide underneath the bar.
// - reserveSpace=false (intentional overlay): yields 0 px strut.
function barExclusiveZone(barThickness, isFloating, edgeOffset, reserveSpace) {
    if (!reserveSpace) return 0;
    return barWindowThickness(barThickness, isFloating, edgeOffset);
}

// Wayland wlr-layer-shell / Quickshell 0.3.2 exclusion mode selection:
// - "auto" (ExclusionMode.Auto on a 3-edge-anchored PanelWindow with margins=0):
//   Quickshell's WlrLayershell::updateAutoExclusion() commits the exact
//   windowThickness strut (barHeight + floating offset) on initial map AND on
//   every height, floating, offset, edge, or display change without any
//   Component.onCompleted race or stale exclusiveZone=0 commit.
// - "ignore" (ExclusionMode.Ignore -> set_exclusive_zone(-1)):
//   reserves 0 px AND anchors intentional overlays / hidden bars strictly to
//   the physical output boundary rather than letting usable-area insets push
//   the bar away from the physical screen edge.
function barExclusionMode(visible, reserveSpace) {
    return (Boolean(visible) && Boolean(reserveSpace)) ? "auto" : "ignore";
}

// Inner barSurface margins inside the flush-to-edge PanelWindow.
function barSurfaceMargins(edge, isFloating, edgeOffset) {
    const off = isFloating ? Math.max(0, Math.round(Number(edgeOffset) || 0)) : 0;
    if (off === 0) {
        return { top: 0, bottom: 0, left: 0, right: 0 };
    }
    const isVertical = (edge === "left" || edge === "right");
    return {
        top: (edge === "top" || isVertical) ? off : 0,
        bottom: (edge === "bottom" || isVertical) ? off : 0,
        left: (edge === "left" || !isVertical) ? off : 0,
        right: (edge === "right" || !isVertical) ? off : 0
    };
}
