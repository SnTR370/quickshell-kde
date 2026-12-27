.pragma library

// Pure per-display brightness policy for KDE org.kde.ScreenBrightness.
// Ensures strict display identity isolation, immutable single-display updates,
// stable delegate ID ordering, and honest handling of unsupported displays.

const DISPLAY_PATH_PREFIX = "/org/kde/ScreenBrightness/";

function canonicalDisplayPath(dbusName, rawPath) {
    const cleanName = String(dbusName || "").trim();
    if (!cleanName || cleanName.indexOf("/") !== -1) return "";
    const candidate = String(rawPath || "").trim();
    if (candidate === DISPLAY_PATH_PREFIX + cleanName) {
        return candidate;
    }
    return DISPLAY_PATH_PREFIX + cleanName;
}

function isDisplayControllable(disp) {
    if (!disp || typeof disp !== "object") return false;
    if (disp.controllable === false) return false;
    const maxB = Number(disp.maxBrightness);
    if (!isFinite(maxB) || maxB <= 0) return false;
    const path = canonicalDisplayPath(disp.dbusName, disp.path);
    return path.length > DISPLAY_PATH_PREFIX.length;
}

function normalizeDisplays(rawList) {
    if (!rawList || typeof rawList.length !== "number") return [];
    const out = [];
    const seen = {};
    for (let i = 0; i < rawList.length; i++) {
        const raw = rawList[i];
        if (!raw || typeof raw !== "object") continue;
        const dbusName = String(raw.dbusName || "").trim();
        if (!dbusName || dbusName.indexOf("/") !== -1 || seen[dbusName]) continue;
        const path = canonicalDisplayPath(dbusName, raw.path);
        if (!path) continue;
        seen[dbusName] = true;
        const maxB = (typeof raw.maxBrightness === "number" && isFinite(raw.maxBrightness) && raw.maxBrightness > 0)
            ? Math.trunc(raw.maxBrightness)
            : 0;
        const rawB = (typeof raw.brightness === "number" && isFinite(raw.brightness))
            ? Math.trunc(raw.brightness)
            : 0;
        const clampedB = maxB > 0 ? Math.max(0, Math.min(maxB, rawB)) : 0;
        const controllable = (raw.controllable !== false) && maxB > 0;
        out.push({
            dbusName: dbusName,
            path: path,
            label: String(raw.label || dbusName),
            isInternal: Boolean(raw.isInternal),
            brightness: clampedB,
            maxBrightness: maxB,
            controllable: controllable
        });
    }
    return out;
}

function extractDisplayIds(displays) {
    if (!displays || typeof displays.length !== "number") return [];
    const ids = [];
    for (let i = 0; i < displays.length; i++) {
        const d = displays[i];
        if (d && d.dbusName) ids.push(String(d.dbusName));
    }
    return ids;
}

function sameDisplayIds(prevIds, nextIds) {
    if (!prevIds || !nextIds) return false;
    if (prevIds.length !== nextIds.length) return false;
    for (let i = 0; i < prevIds.length; i++) {
        if (prevIds[i] !== nextIds[i]) return false;
    }
    return true;
}

function findDisplayIndex(displays, dbusNameOrPath) {
    if (!displays || typeof displays.length !== "number" || !dbusNameOrPath) return -1;
    const key = String(dbusNameOrPath).trim();
    if (!key) return -1;
    for (let i = 0; i < displays.length; i++) {
        const d = displays[i];
        if (!d) continue;
        if (d.dbusName === key || d.path === key) {
            return i;
        }
    }
    return -1;
}

function findDisplay(displays, dbusNameOrPath) {
    const idx = findDisplayIndex(displays, dbusNameOrPath);
    return idx >= 0 ? displays[idx] : null;
}

function displayRatio(disp) {
    if (!disp || typeof disp.maxBrightness !== "number" || !isFinite(disp.maxBrightness) || disp.maxBrightness <= 0) {
        return 0.0;
    }
    const b = (typeof disp.brightness === "number" && isFinite(disp.brightness)) ? disp.brightness : 0;
    return Math.max(0.0, Math.min(1.0, b / disp.maxBrightness));
}

function applyDisplayBrightness(displays, dbusNameOrPath, newBrightness) {
    const idx = findDisplayIndex(displays, dbusNameOrPath);
    if (idx < 0) return { changed: false, index: -1, displays: displays || [], display: null };
    const target = displays[idx];
    const maxB = (typeof target.maxBrightness === "number" && isFinite(target.maxBrightness) && target.maxBrightness > 0)
        ? target.maxBrightness
        : 0;
    const numeric = Number(newBrightness);
    if (!isFinite(numeric)) {
        return { changed: false, index: idx, displays: displays, display: target };
    }
    const clampedB = maxB > 0 ? Math.max(0, Math.min(maxB, Math.round(numeric))) : 0;
    const nextDisplays = displays.slice();
    const updated = Object.assign({}, target, { brightness: clampedB });
    nextDisplays[idx] = updated;
    return { changed: true, index: idx, displays: nextDisplays, display: updated };
}

function applyDisplayRange(displays, dbusNameOrPath, newMaxBrightness) {
    const idx = findDisplayIndex(displays, dbusNameOrPath);
    if (idx < 0) return { changed: false, index: -1, displays: displays || [], display: null };
    const target = displays[idx];
    const maxB = Number(newMaxBrightness);
    if (!isFinite(maxB) || maxB < 0) {
        return { changed: false, index: idx, displays: displays, display: target };
    }
    const cleanMax = Math.trunc(maxB);
    const clampedB = cleanMax > 0 ? Math.max(0, Math.min(cleanMax, target.brightness)) : 0;
    const nextDisplays = displays.slice();
    const updated = Object.assign({}, target, {
        maxBrightness: cleanMax,
        brightness: clampedB,
        controllable: cleanMax > 0
    });
    nextDisplays[idx] = updated;
    return { changed: true, index: idx, displays: nextDisplays, display: updated };
}

function buildSetBrightnessArgv(disp, ratio, flags) {
    if (!isDisplayControllable(disp)) return null;
    if (typeof ratio !== "number" || !isFinite(ratio)) return null;
    const targetPath = canonicalDisplayPath(disp.dbusName, disp.path);
    if (!targetPath) return null;
    const clamped = Math.max(0.0, Math.min(1.0, ratio));
    const targetVal = Math.round(clamped * disp.maxBrightness);
    const flagArg = (typeof flags === "number" && isFinite(flags) && flags >= 0) ? String(Math.trunc(flags)) : "0";
    return [
        "qdbus6",
        "org.kde.ScreenBrightness",
        targetPath,
        "org.kde.ScreenBrightness.Display.SetBrightness",
        targetVal.toString(),
        flagArg
    ];
}
