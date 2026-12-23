.pragma library

// Pure ThemeService request-ownership, token-validation, persistence-gating,
// and path-resolution engine (no QML/IO deps; deterministically unit-testable
// under Node vm).
//
// Core invariants:
// 1. One authoritative request identity (monotonic requestId / latestRequestId).
// 2. Single-flight reader ownership (at most one active FileView read at a time)
//    with coalesced pending supersession.
// 3. Explicit stale/out-of-order completion rejection and superseded payload drop.
// 4. Separate requested (desiredThemeId), validated/applied (appliedThemeId),
//    and persisted (persistedThemeId) states: an explicit save request only
//    persists after its authoritative load passes token validation and applies.
// 5. Supplied theme tokens are validated against Theme.qml's actual QML types
//    while preserving partial and user-defined themes.
// 6. Plain filesystem path resolution via Quickshell.shellPath (preserving spaces
//    and symlinked installation roots without file:// URL percent-encoding bugs).

var DEFAULT_THEME_ID = "breeze-dark";

// Token groups matching services/theme/Theme.qml applyTheme(data) property types.
var COLOR_TOKEN_KEYS = [
    "background", "surface", "surfaceVariant", "primary", "primaryText",
    "secondary", "accent", "foreground", "foregroundMuted", "border",
    "card", "hover", "active", "success", "warning", "error", "info"
];

var RADIUS_TOKEN_KEYS = [
    "radiusSmall", "radiusMedium", "radiusLarge", "radiusFull"
];

var FONT_TOKEN_KEYS = [
    "fontFamily", "fontFamilyMono"
];

// Standard SVG 1.1 / CSS color keywords accepted by Qt QColor::fromString.
var NAMED_COLORS = (function() {
    var list = (
        "transparent aliceblue antiquewhite aqua aquamarine azure beige bisque black " +
        "blanchedalmond blue blueviolet brown burlywood cadetblue chartreuse chocolate " +
        "coral cornflowerblue cornsilk crimson cyan darkblue darkcyan darkgoldenrod " +
        "darkgray darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange " +
        "darkorchid darkred darksalmon darkseagreen darkslateblue darkslategray " +
        "darkslategrey darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey " +
        "dodgerblue firebrick floralwhite forestgreen fuchsia gainsboro ghostwhite gold " +
        "goldenrod gray green greenyellow grey honeydew hotpink indianred indigo ivory " +
        "khaki lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral " +
        "lightcyan lightgoldenrodyellow lightgray lightgreen lightgrey lightpink " +
        "lightsalmon lightseagreen lightskyblue lightslategray lightslategrey " +
        "lightsteelblue lightyellow lime limegreen linen magenta maroon mediumaquamarine " +
        "mediumblue mediumorchid mediumpurple mediumseagreen mediumslateblue " +
        "mediumspringgreen mediumturquoise mediumvioletred midnightblue mintcream " +
        "mistyrose moccasin navajowhite navy oldlace olive olivedrab orange orangered " +
        "orchid palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff " +
        "peru pink plum powderblue purple rebeccapurple red rosybrown royalblue " +
        "saddlebrown salmon sandybrown seagreen seashell sienna silver skyblue slateblue " +
        "slategray slategrey snow springgreen steelblue tan teal thistle tomato turquoise " +
        "violet wheat white whitesmoke yellow yellowgreen"
    ).split(" ");
    var set = {};
    for (var i = 0; i < list.length; i++) {
        set[list[i]] = true;
    }
    return set;
})();

function isValidThemeId(themeId) {
    if (typeof themeId !== "string") return false;
    var id = themeId.trim();
    if (id.length === 0 || id.length > 64) return false;
    if (!/^[a-zA-Z0-9][a-zA-Z0-9._-]*$/.test(id)) return false;
    return id.indexOf("..") === -1;
}

function isValidColorValue(value) {
    if (typeof value !== "string") return false;
    var s = value.trim();
    if (s.length === 0) return false;
    if (/^#([0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$/.test(s)) {
        return true;
    }
    var lower = s.toLowerCase();
    if (NAMED_COLORS[lower] === true) {
        return true;
    }
    var rgbMatch = /^rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)$/.exec(lower);
    if (rgbMatch) {
        return Number(rgbMatch[1]) <= 255
            && Number(rgbMatch[2]) <= 255
            && Number(rgbMatch[3]) <= 255;
    }
    var rgbaMatch = /^rgba\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d+(?:\.\d+)?|\.\d+)\s*\)$/.exec(lower);
    if (rgbaMatch) {
        var alpha = Number(rgbaMatch[4]);
        return Number(rgbaMatch[1]) <= 255
            && Number(rgbaMatch[2]) <= 255
            && Number(rgbaMatch[3]) <= 255
            && isFinite(alpha) && alpha >= 0 && alpha <= 1;
    }
    return false;
}

function isValidRadiusValue(value) {
    return typeof value === "number" && isFinite(value) && value >= 0;
}

function isValidFontValue(value) {
    return typeof value === "string" && value.trim().length > 0;
}

function urlToLocalPath(urlValue) {
    if (urlValue === null || urlValue === undefined) return "";
    var raw = String(urlValue);
    if (raw.length === 0) return "";
    if (raw.indexOf("file://") === 0) {
        var stripped = raw.replace(/^file:\/\//, "");
        try {
            return decodeURIComponent(stripped);
        } catch (e) {
            return stripped;
        }
    }
    return raw;
}

function resolveShellFilePath(relativePath, shellPathFn, fallbackUrl) {
    var rel = String(relativePath || "").replace(/^\.\//, "").replace(/^\/+/, "");
    if (typeof shellPathFn === "function") {
        var resolved = shellPathFn(rel);
        if (typeof resolved === "string" && resolved.length > 0) {
            return resolved;
        }
    }
    return urlToLocalPath(fallbackUrl);
}

function parseThemeJson(rawText, expectedThemeId) {
    if (typeof rawText !== "string" || rawText.trim().length === 0) {
        return { ok: false, phase: "parse", detail: "Empty theme file" };
    }
    var parsed;
    try {
        parsed = JSON.parse(rawText);
    } catch (e) {
        return { ok: false, phase: "parse", detail: String(e) };
    }
    if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) {
        return { ok: false, phase: "parse", detail: "Theme JSON root must be an object" };
    }

    // Validate optional metadata fields when supplied.
    if (parsed.id !== undefined && !isValidThemeId(parsed.id)) {
        return { ok: false, phase: "validate", detail: "Invalid theme metadata 'id'" };
    }
    if (parsed.name !== undefined && (typeof parsed.name !== "string" || parsed.name.trim().length === 0)) {
        return { ok: false, phase: "validate", detail: "Invalid theme metadata 'name'" };
    }

    var normalized = {};
    var keys = Object.keys(parsed);
    for (var k = 0; k < keys.length; k++) {
        normalized[keys[k]] = parsed[keys[k]];
    }

    var validTokenCount = 0;

    // Validate every supplied color token against Qt QColor string contracts.
    for (var i = 0; i < COLOR_TOKEN_KEYS.length; i++) {
        var cKey = COLOR_TOKEN_KEYS[i];
        if (parsed[cKey] !== undefined) {
            if (!isValidColorValue(parsed[cKey])) {
                return { ok: false, phase: "validate", detail: "Invalid color value for token '" + cKey + "'" };
            }
            normalized[cKey] = parsed[cKey].trim();
            validTokenCount += 1;
        }
    }

    // Validate every supplied radius token against QML real (>= 0 finite number).
    for (var r = 0; r < RADIUS_TOKEN_KEYS.length; r++) {
        var rKey = RADIUS_TOKEN_KEYS[r];
        if (parsed[rKey] !== undefined) {
            if (!isValidRadiusValue(parsed[rKey])) {
                return { ok: false, phase: "validate", detail: "Invalid numeric radius for token '" + rKey + "'" };
            }
            normalized[rKey] = parsed[rKey];
            if (rKey !== "radiusFull") {
                validTokenCount += 1;
            }
        }
    }

    // Validate every supplied typography token against non-empty QML string.
    for (var f = 0; f < FONT_TOKEN_KEYS.length; f++) {
        var fKey = FONT_TOKEN_KEYS[f];
        if (parsed[fKey] !== undefined) {
            if (!isValidFontValue(parsed[fKey])) {
                return { ok: false, phase: "validate", detail: "Invalid string font value for token '" + fKey + "'" };
            }
            normalized[fKey] = parsed[fKey].trim();
            validTokenCount += 1;
        }
    }

    if (validTokenCount === 0) {
        return { ok: false, phase: "validate", detail: "Theme JSON contains no valid consumed theme tokens" };
    }

    if (typeof expectedThemeId === "string" && expectedThemeId.trim().length > 0) {
        normalized.id = expectedThemeId.trim();
    } else if (typeof normalized.id === "string") {
        normalized.id = normalized.id.trim();
    }

    return { ok: true, data: normalized };
}

function createState() {
    return {
        nextRequestId: 0,
        latestRequestId: 0,
        desiredThemeId: "",
        desiredSource: "",
        userSelected: false,
        inFlight: null,
        pending: null,
        appliedThemeId: "",
        persistedThemeId: "",
        hasAppliedTheme: false,
        lastError: null
    };
}

function recordPersistedTheme(state, themeId) {
    if (!isValidThemeId(themeId)) return false;
    state.persistedThemeId = themeId.trim();
    return true;
}

function _makeRequest(state, themeId, source, resolvePathFn, persist) {
    state.nextRequestId += 1;
    var path = (typeof resolvePathFn === "function") ? resolvePathFn(themeId) : ("themes/" + themeId + ".json");
    return {
        requestId: state.nextRequestId,
        themeId: themeId,
        path: path,
        source: source,
        persist: !!persist
    };
}

function requestTheme(state, themeId, source, resolvePathFn, options) {
    var src = source || "user";
    var opts = options || {};
    // Only explicit user save requests may ever persist; default, config,
    // recovery, and plain selectTheme() never set persist=true.
    var shouldPersist = (src === "user") && !!opts.persist;

    if (!isValidThemeId(themeId)) {
        return { kind: "rejected", reason: "invalid-id", themeId: themeId };
    }
    var id = themeId.trim();

    // Startup ordering guarantees:
    // 1. Default initialization must never overwrite an already-issued config/user request.
    if (src === "default" && state.latestRequestId > 0) {
        return { kind: "ignored", reason: "already-requested", themeId: id };
    }
    // 2. Late startup config load must never overwrite an explicit user selection.
    if (src === "config" && state.userSelected) {
        return { kind: "ignored", reason: "superseded-by-user", themeId: id };
    }
    // 3. If config requests the exact same theme already in flight as default, promote
    //    it in place instead of issuing a redundant duplicate disk read.
    if (src === "config"
        && state.inFlight !== null
        && state.pending === null
        && state.inFlight.requestId === state.latestRequestId
        && state.inFlight.themeId === id) {
        state.inFlight.source = "config";
        state.desiredSource = "config";
        return { kind: "coalesced", request: state.inFlight };
    }
    // 4. If config requests the exact same theme already applied on startup while idle,
    //    keep the applied theme without redundant reload.
    if (src === "config"
        && state.inFlight === null
        && state.pending === null
        && state.hasAppliedTheme
        && state.appliedThemeId === id) {
        state.desiredThemeId = id;
        state.desiredSource = "config";
        return { kind: "noop", reason: "already-applied", themeId: id };
    }

    if (src === "user") {
        state.userSelected = true;
    }

    var req = _makeRequest(state, id, src, resolvePathFn, shouldPersist);
    state.latestRequestId = req.requestId;
    state.desiredThemeId = id;
    state.desiredSource = src;

    if (state.inFlight !== null) {
        var prevPendingId = state.pending ? state.pending.requestId : 0;
        state.pending = req;
        return {
            kind: "queued",
            request: req,
            activeRequestId: state.inFlight.requestId,
            supersededPendingId: prevPendingId
        };
    }

    state.inFlight = req;
    return {
        kind: "start",
        request: req
    };
}

function _maybeStartRecovery(state, failedThemeId, resolvePathFn) {
    if (state.hasAppliedTheme || failedThemeId === DEFAULT_THEME_ID) {
        return null;
    }
    // Automatic recovery fallback must NEVER persist.
    var recoveryReq = _makeRequest(state, DEFAULT_THEME_ID, "recovery", resolvePathFn, false);
    state.latestRequestId = recoveryReq.requestId;
    state.desiredThemeId = DEFAULT_THEME_ID;
    state.desiredSource = "recovery";
    state.inFlight = recoveryReq;
    return recoveryReq;
}

function completeRead(state, completedRequestId, outcome, resolvePathFn) {
    // Reject out-of-order or stale completions that do not own the active slot.
    if (state.inFlight === null || state.inFlight.requestId !== completedRequestId) {
        return {
            kind: "ignored",
            stale: true,
            applied: false,
            shouldPersist: false,
            nextRequest: null
        };
    }

    var completed = state.inFlight;
    state.inFlight = null;

    // If a newer request superseded this load while it was in flight, drop the
    // obsolete payload (never apply, never persist) and start the latest pending load.
    if (completed.requestId !== state.latestRequestId || state.pending !== null) {
        var nextReq = state.pending;
        state.pending = null;
        if (nextReq !== null) {
            state.inFlight = nextReq;
        }
        return {
            kind: "superseded",
            applied: false,
            shouldPersist: false,
            supersededRequestId: completed.requestId,
            supersededThemeId: completed.themeId,
            nextRequest: nextReq
        };
    }

    // Authoritative completion: handle I/O failure cleanly (never persist).
    if (!outcome || !outcome.ok) {
        var detail = (outcome && outcome.errorText)
            ? String(outcome.errorText)
            : ("Theme file read failed" + (outcome && outcome.errorCode !== undefined ? " (code " + outcome.errorCode + ")" : ""));
        state.lastError = {
            themeId: completed.themeId,
            phase: "read",
            detail: detail
        };
        var recoveryOnRead = _maybeStartRecovery(state, completed.themeId, resolvePathFn);
        return {
            kind: recoveryOnRead ? "error-recover" : "error",
            applied: false,
            shouldPersist: false,
            error: state.lastError,
            nextRequest: recoveryOnRead
        };
    }

    // Authoritative completion: parse and validate theme JSON + supplied token types.
    var parsed = parseThemeJson(outcome.text, completed.themeId);
    if (!parsed.ok) {
        state.lastError = {
            themeId: completed.themeId,
            phase: parsed.phase,
            detail: parsed.detail
        };
        var recoveryOnParse = _maybeStartRecovery(state, completed.themeId, resolvePathFn);
        return {
            kind: recoveryOnParse ? "error-recover" : "error",
            applied: false,
            shouldPersist: false,
            error: state.lastError,
            nextRequest: recoveryOnParse
        };
    }

    state.appliedThemeId = parsed.data.id;
    state.hasAppliedTheme = true;
    state.lastError = null;
    return {
        kind: "apply",
        applied: true,
        shouldPersist: !!completed.persist,
        requestId: completed.requestId,
        themeId: parsed.data.id,
        themeData: parsed.data,
        nextRequest: null
    };
}
