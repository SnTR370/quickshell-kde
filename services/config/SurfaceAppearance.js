.pragma library

// Pure unified surface appearance & migration helpers (no QML dependencies;
// unit-testable in Node vm).
//
// Centralizes Global Opacity, independent per-surface opacity overrides, and
// independent quick-popup scale/size controls across all QS-KDE surfaces:
//   Primary surfaces:
//     - bar            (Top Bar)
//     - dock           (Dock)
//     - launcher       (Application Launcher)
//     - controlCenter  (Control Center)
//     - settings       (Shell Settings)
//   Shared quick-popup baseline + individual quick popups:
//     - popup          (Shared default override for quick popups, tooltips, OSD, notifications)
//     - calendar       (Clock & Calendar popup)
//     - media          (Media Player popup)
//     - audio          (Audio quick popup)
//     - brightness     (Brightness quick popup)
//     - network        (Network quick popup)
//     - battery        (Battery & Power quick popup)
//     - power          (Power / Session menu popup)
//     - menus          (Context menus, Dock window previews, Dock stacks, Tray overflow)
//
// Opacity resolution order:
//   - Primary surface / "popup": overrides[key] -> globalOpacity
//   - Individual quick popup:    overrides[key] -> overrides["popup"] -> globalOpacity
//
// Migration contract for existing ab.0.1 users:
//   When upgrading a pre-ab.0.2 config (no globalOpacity / no surfaceOpacityOverrides),
//   any previously saved bar.opacity, controlCenterOpacity, or dock.opacity is
//   preserved verbatim as an explicit per-surface override — never silently reset.

var QUICK_POPUP_KEYS = [
    "calendar",
    "media",
    "audio",
    "brightness",
    "network",
    "battery",
    "power",
    "notifications",
    "menus"
];

var SURFACE_KEYS = [
    "bar",
    "dock",
    "launcher",
    "controlCenter",
    "popup",
    "settings"
].concat(QUICK_POPUP_KEYS);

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

var DEFAULT_POPUP_SCALE = 1.00;
var MIN_POPUP_SCALE = 0.80;
var MAX_POPUP_SCALE = 1.30;

function isQuickPopupKey(surfaceKey) {
    return QUICK_POPUP_KEYS.indexOf(surfaceKey) !== -1;
}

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

function clampPopupScale(val) {
    return clampScale(val, MIN_POPUP_SCALE, MAX_POPUP_SCALE, DEFAULT_POPUP_SCALE);
}

function scaledPx(basePx, scale, minPx) {
    var sc = clampPopupScale(scale);
    var floor = (typeof minPx === "number" && Number.isFinite(minPx)) ? minPx : 1;
    return Math.max(floor, Math.round(Number(basePx) * sc));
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

function sanitizeScales(raw) {
    var out = {};
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
        return out;
    }
    for (var i = 0; i < QUICK_POPUP_KEYS.length; i++) {
        var key = QUICK_POPUP_KEYS[i];
        var val = raw[key];
        if (typeof val === "number" && Number.isFinite(val)) {
            var clamped = clampPopupScale(val);
            if (Math.abs(clamped - DEFAULT_POPUP_SCALE) > 0.001) {
                out[key] = clamped;
            }
        }
    }
    return out;
}

function effectiveOpacity(surfaceKey, globalOpacity, overrides) {
    if (overrides && typeof overrides[surfaceKey] === "number" && Number.isFinite(overrides[surfaceKey])) {
        return clampOpacity(overrides[surfaceKey], true);
    }
    // Individual quick popups inherit an explicit shared "popup" override if
    // present, otherwise globalOpacity.
    if (isQuickPopupKey(surfaceKey) && overrides && typeof overrides.popup === "number" && Number.isFinite(overrides.popup)) {
        return clampOpacity(overrides.popup, true);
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

function effectiveScale(surfaceKey, scales) {
    if (scales && typeof scales[surfaceKey] === "number" && Number.isFinite(scales[surfaceKey])) {
        return clampPopupScale(scales[surfaceKey]);
    }
    return DEFAULT_POPUP_SCALE;
}

function hasScaleOverride(surfaceKey, scales) {
    return Boolean(
        scales && typeof scales[surfaceKey] === "number" &&
        Number.isFinite(scales[surfaceKey]) &&
        Math.abs(scales[surfaceKey] - DEFAULT_POPUP_SCALE) > 0.001
    );
}

function countScaleOverrides(scales) {
    if (!scales || typeof scales !== "object") return 0;
    var n = 0;
    for (var i = 0; i < QUICK_POPUP_KEYS.length; i++) {
        if (hasScaleOverride(QUICK_POPUP_KEYS[i], scales)) n += 1;
    }
    return n;
}

function setScale(scales, surfaceKey, value) {
    var next = sanitizeScales(scales);
    if (!isQuickPopupKey(surfaceKey)) return next;
    if (value === null || value === undefined) {
        delete next[surfaceKey];
    } else if (typeof value === "number" && Number.isFinite(value)) {
        var clamped = clampPopupScale(value);
        if (Math.abs(clamped - DEFAULT_POPUP_SCALE) <= 0.001) {
            delete next[surfaceKey];
        } else {
            next[surfaceKey] = clamped;
        }
    }
    return next;
}

function clearScale(scales, surfaceKey) {
    return setScale(scales, surfaceKey, null);
}

function clearAllScales() {
    return {};
}

function clearQuickPopupOverrides(overrides) {
    var next = sanitizeOverrides(overrides);
    for (var i = 0; i < QUICK_POPUP_KEYS.length; i++) {
        delete next[QUICK_POPUP_KEYS[i]];
    }
    return next;
}

// Migrate a bar_config.json payload into { globalOpacity, overrides, scales }.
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
        overrides = sanitizeOverrides(parsed.surfaceOpacityOverrides);
    } else if (!hasUnified && parsed && typeof parsed === "object") {
        if (typeof parsed.opacity === "number" && Number.isFinite(parsed.opacity)) {
            overrides.bar = clampOpacity(parsed.opacity, true);
        }
        if (typeof parsed.controlCenterOpacity === "number" && Number.isFinite(parsed.controlCenterOpacity)) {
            overrides.controlCenter = clampOpacity(parsed.controlCenterOpacity, true);
        }
    }

    var scales = (parsed && parsed.surfaceScales && typeof parsed.surfaceScales === "object")
        ? sanitizeScales(parsed.surfaceScales)
        : {};

    return {
        hasUnified: hasUnified,
        globalOpacity: globalOp,
        overrides: overrides,
        scales: scales
    };
}

// Standardized glass surface composition helpers (shared between Theme.qml,
// Surface.qml, and rendering verification tests).
//
// Outer glass surfaces paint `Theme.background` at exact configured surface
// opacity. Elevated floating surfaces (elevation >= 2) add a delicate top
// specular sheen and 1px rim scaled proportionally to the surface's own alpha
// so perceived transparency remains consistent between dark and light themes
// and between attached and elevated surfaces across 20%..100% opacity.
var GLASS_SHEEN_MAX_DARK = 0.036;
var GLASS_SHEEN_MAX_LIGHT = 0.060;
var GLASS_HIGHLIGHT_MAX_DARK = 0.075;
var GLASS_HIGHLIGHT_MAX_LIGHT = 0.240;

function _unitAlpha(val) {
    var n = Number(val);
    if (!Number.isFinite(n)) return 0.0;
    return Math.max(0.0, Math.min(1.0, n));
}

function glassSheenAlpha(isDarkTheme, surfaceAlpha) {
    var a = _unitAlpha(surfaceAlpha);
    if (a <= 0.001) return 0.0;
    var maxAlpha = isDarkTheme ? GLASS_SHEEN_MAX_DARK : GLASS_SHEEN_MAX_LIGHT;
    return Math.round(maxAlpha * a * 10000) / 10000;
}

function glassHighlightAlpha(isDarkTheme, surfaceAlpha) {
    var a = _unitAlpha(surfaceAlpha);
    if (a <= 0.001) return 0.0;
    var maxAlpha = isDarkTheme ? GLASS_HIGHLIGHT_MAX_DARK : GLASS_HIGHLIGHT_MAX_LIGHT;
    return Math.round(maxAlpha * (0.45 + 0.55 * a) * 10000) / 10000;
}

function compositeAlpha(baseAlpha, overlayAlpha) {
    var a = _unitAlpha(baseAlpha);
    var b = _unitAlpha(overlayAlpha);
    return Math.round((1.0 - (1.0 - a) * (1.0 - b)) * 10000) / 10000;
}

function effectiveOuterGlassAlpha(surfaceAlpha, isDarkTheme, elevated) {
    var a = _unitAlpha(surfaceAlpha);
    if (!elevated || a <= 0.001) return Math.round(a * 10000) / 10000;
    return compositeAlpha(a, glassSheenAlpha(isDarkTheme, a));
}
