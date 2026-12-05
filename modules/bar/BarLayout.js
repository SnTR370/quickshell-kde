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
