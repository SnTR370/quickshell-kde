.pragma library

// Pure unified surface appearance & migration helpers (no QML dependencies;
// unit-testable in Node vm).
//
// Centralizes Global Opacity and independent per-surface overrides across all
// QS-KDE surfaces:
//   - bar            (Top Bar)
//   - dock           (Dock)
//   - launcher       (Application Launcher)
//   - controlCenter  (Control Center)
//   - popup          (Quick settings, Calendar, Media popup, Context menus, Dock previews, OSD, Notifications, Tooltips)
//   - settings       (Shell Settings)
//
// Migration contract for existing ab.0.1 users:
//   When upgrading a pre-ab.0.2 config (no globalOpacity / no surfaceOpacityOverrides),
//   any previously saved bar.opacity, controlCenterOpacity, or dock.opacity is
//   preserved verbatim as an explicit per-surface override — never silently reset.

var SURFACE_KEYS = ["bar", "dock", "launcher", "controlCenter", "popup", "settings"];

var DEFAULT_GLOBAL_OPACITY = 0.78;
var MIN_OPACITY = 0.20;
var MAX_OPACITY = 1.00;
var LEGACY_MIN_OPACITY = 0.10;

var DEFAULT_LAUNCHER_SCALE = 1.00;
var MIN_LAUNCHER_SCALE = 0.80;
var MAX_LAUNCHER_SCALE = 1.30;

var DEFAULT_SETTINGS_SCALE = 1.00;
var MIN_SETTINGS_SCALE = 0.85;
var MAX_SETTINGS_SCALE = 1.15;

function clampOpacity(val, allowLegacyFloor) {
    var n = Number(val);
    if (!Number.isFinite(n)) return DEFAULT_GLOBAL_OPACITY;
    var floor = allowLegacyFloor ? LEGACY_MIN_OPACITY : MIN_OPACITY;
    var clamped = Math.max(floor, Math.min(MAX_OPACITY, n));
    return Math.round(clamped * 100) / 100;
}

function clampScale(val, minScale, maxScale, fallback) {
    var n = Number(val);
    if (!Number.isFinite(n)) return fallback;
    var clamped = Math.max(minScale, Math.min(maxScale, n));
    return Math.round(clamped * 100) / 100;
}

function clampLauncherScale(val) {
    return clampScale(val, MIN_LAUNCHER_SCALE, MAX_LAUNCHER_SCALE, DEFAULT_LAUNCHER_SCALE);
}

function clampSettingsScale(val) {
    return clampScale(val, MIN_SETTINGS_SCALE, MAX_SETTINGS_SCALE, DEFAULT_SETTINGS_SCALE);
}

function sanitizeOverrides(raw) {
    var out = {};
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
        return out;
    }
    for (var i = 0; i < SURFACE_KEYS.length; i++) {
        var key = SURFACE_KEYS[i];
        var val = raw[key];
        if (typeof val === "number" && Number.isFinite(val)) {
            out[key] = clampOpacity(val, true);
        }
    }
    return out;
}

function effectiveOpacity(surfaceKey, globalOpacity, overrides) {
    if (overrides && typeof overrides[surfaceKey] === "number" && Number.isFinite(overrides[surfaceKey])) {
        return clampOpacity(overrides[surfaceKey], true);
    }
    return clampOpacity(globalOpacity, true);
}

function hasOverride(surfaceKey, overrides) {
    return Boolean(overrides && typeof overrides[surfaceKey] === "number" && Number.isFinite(overrides[surfaceKey]));
}

function countOverrides(overrides) {
    if (!overrides || typeof overrides !== "object") return 0;
    var n = 0;
    for (var i = 0; i < SURFACE_KEYS.length; i++) {
        if (hasOverride(SURFACE_KEYS[i], overrides)) n += 1;
    }
    return n;
}

function setOverride(overrides, surfaceKey, value) {
    var next = sanitizeOverrides(overrides);
    if (SURFACE_KEYS.indexOf(surfaceKey) === -1) return next;
    if (value === null || value === undefined) {
        delete next[surfaceKey];
    } else if (typeof value === "number" && Number.isFinite(value)) {
        next[surfaceKey] = clampOpacity(value, true);
    }
    return next;
}

function clearOverride(overrides, surfaceKey) {
    return setOverride(overrides, surfaceKey, null);
}

function clearAllOverrides() {
    return {};
}

// Migrate a bar_config.json payload into { globalOpacity, overrides }.
// - If surfaceOpacityOverrides is already present, respect it directly.
// - If this is an ab.0.1 config (no surfaceOpacityOverrides key), preserve
//   existing bar "opacity" and "controlCenterOpacity" verbatim as overrides
//   so user customizations survive migration untouched.
function loadBarAppearance(parsed, existingOverrides) {
    var hasUnified = Boolean(
        parsed && typeof parsed === "object" &&
        (typeof parsed.globalOpacity === "number" ||
         (parsed.surfaceOpacityOverrides && typeof parsed.surfaceOpacityOverrides === "object"))
    );

    var globalOp = (parsed && typeof parsed.globalOpacity === "number" && Number.isFinite(parsed.globalOpacity))
        ? clampOpacity(parsed.globalOpacity, false)
        : DEFAULT_GLOBAL_OPACITY;

    var overrides = sanitizeOverrides(existingOverrides);
    if (parsed && parsed.surfaceOpacityOverrides && typeof parsed.surfaceOpacityOverrides === "object") {
        // Unified ab.0.2 config: surfaceOpacityOverrides is the authoritative
        // source of truth for which surfaces override globalOpacity vs follow it.
        overrides = sanitizeOverrides(parsed.surfaceOpacityOverrides);
    } else if (!hasUnified && parsed && typeof parsed === "object") {
        // Legacy ab.0.1 migration: preserve saved per-surface opacities verbatim.
        if (typeof parsed.opacity === "number" && Number.isFinite(parsed.opacity)) {
            overrides.bar = clampOpacity(parsed.opacity, true);
        }
        if (typeof parsed.controlCenterOpacity === "number" && Number.isFinite(parsed.controlCenterOpacity)) {
            overrides.controlCenter = clampOpacity(parsed.controlCenterOpacity, true);
        }
    }

    return {
        hasUnified: hasUnified,
        globalOpacity: globalOp,
        overrides: overrides
    };
}
