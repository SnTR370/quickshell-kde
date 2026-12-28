.pragma library

// Pure math helpers for components/Slider.qml (no QML dependencies;
// unit-testable in Node vm).

function clamp(val, minVal, maxVal) {
    var lo = Number(minVal);
    var hi = Number(maxVal);
    if (!Number.isFinite(lo)) lo = 0;
    if (!Number.isFinite(hi)) hi = 1;
    if (hi < lo) {
        var tmp = lo;
        lo = hi;
        hi = tmp;
    }
    var n = Number(val);
    if (!Number.isFinite(n)) return lo;
    return Math.max(lo, Math.min(hi, n));
}

function decimalsForStep(stepSize) {
    var s = Number(stepSize);
    if (!Number.isFinite(s) || s <= 0) return 4;
    var str = String(s);
    if (str.indexOf("e-") !== -1) {
        return Math.min(8, parseInt(str.split("e-")[1], 10) || 4);
    }
    var dot = str.indexOf(".");
    return dot === -1 ? 0 : Math.min(8, str.length - dot - 1);
}

function roundForStep(val, stepSize) {
    var dec = decimalsForStep(stepSize);
    var factor = Math.pow(10, dec);
    return Math.round(val * factor) / factor;
}

// Snap raw value to stepSize anchored at minimumValue, clamp to [min, max],
// and clean IEEE-754 floating-point noise.
function quantizeAndClamp(rawVal, minVal, maxVal, stepSize) {
    var lo = Number(minVal);
    var hi = Number(maxVal);
    if (!Number.isFinite(lo) || !Number.isFinite(hi) || hi <= lo) {
        return Number.isFinite(lo) ? lo : 0;
    }
    var step = Number(stepSize);
    var snapped;
    if (Number.isFinite(step) && step > 0) {
        var steps = Math.round((rawVal - lo) / step);
        snapped = lo + (steps * step);
        snapped = roundForStep(snapped, step);
    } else {
        snapped = rawVal;
    }
    return clamp(snapped, lo, hi);
}

// Compute stepped & clamped value from a pointer X coordinate (which may lie
// outside [0, width] when dragging beyond slider bounds).
function valueFromPointerX(mouseX, trackWidth, minVal, maxVal, stepSize) {
    var w = Number(trackWidth);
    if (!Number.isFinite(w) || w <= 0) {
        return clamp(minVal, minVal, maxVal);
    }
    var ratio = Math.max(0.0, Math.min(1.0, Number(mouseX) / w));
    var lo = Number(minVal);
    var hi = Number(maxVal);
    if (!Number.isFinite(lo) || !Number.isFinite(hi) || hi <= lo) {
        return Number.isFinite(lo) ? lo : 0;
    }
    var raw = lo + (ratio * (hi - lo));
    return quantizeAndClamp(raw, lo, hi, stepSize);
}

function normalizedProgress(displayValue, minVal, maxVal) {
    var lo = Number(minVal);
    var hi = Number(maxVal);
    if (!Number.isFinite(lo) || !Number.isFinite(hi) || hi <= lo) return 0;
    var val = clamp(displayValue, lo, hi);
    return Math.max(0.0, Math.min(1.0, (val - lo) / (hi - lo)));
}

function valuesDiffer(a, b, stepSize) {
    var na = Number(a);
    var nb = Number(b);
    if (!Number.isFinite(na) || !Number.isFinite(nb)) return true;
    var step = Number(stepSize);
    var eps = (Number.isFinite(step) && step > 0) ? Math.min(1e-5, step * 0.01) : 1e-5;
    return Math.abs(na - nb) > eps;
}
