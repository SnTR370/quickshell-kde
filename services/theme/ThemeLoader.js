.pragma library

// Pure ThemeService request-ownership, validation, and path-resolution engine
// (no QML/IO deps; deterministically unit-testable under Node vm).
//
// Solves the startup and rapid-selection overlap race by enforcing:
// 1. One authoritative request identity (monotonic requestId / latestRequestId).
// 2. Single-flight reader ownership (at most one active FileView read at a time)
//    with coalesced pending supersession.
// 3. Explicit stale/out-of-order completion rejection and superseded payload drop.
// 4. Deterministic startup priority (user > config > default) and cold-start
//    recovery to breeze-dark without clobbering an already-valid applied theme.
// 5. Plain filesystem path resolution via Quickshell.shellPath (preserving spaces
//    and symlinked installation roots without file:// URL percent-encoding bugs).

var DEFAULT_THEME_ID = "breeze-dark";

var RECOGNIZED_THEME_TOKEN_KEYS = [
    "background", "surface", "surfaceVariant", "primary", "primaryText",
    "secondary", "accent", "foreground", "foregroundMuted", "border",
    "card", "hover", "active", "success", "warning", "error", "info",
    "radiusSmall", "radiusMedium", "radiusLarge", "fontFamily", "fontFamilyMono"
];

function isValidThemeId(themeId) {
    if (typeof themeId !== "string") return false;
    var id = themeId.trim();
    if (id.length === 0 || id.length > 64) return false;
    if (!/^[a-zA-Z0-9][a-zA-Z0-9._-]*$/.test(id)) return false;
    return id.indexOf("..") === -1;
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

    var hasToken = false;
    for (var i = 0; i < RECOGNIZED_THEME_TOKEN_KEYS.length; i++) {
        var key = RECOGNIZED_THEME_TOKEN_KEYS[i];
        if (parsed[key] !== undefined && parsed[key] !== null && parsed[key] !== "") {
            hasToken = true;
            break;
        }
    }
    if (!hasToken) {
        return { ok: false, phase: "parse", detail: "Theme JSON contains no recognized theme tokens" };
    }

    var normalized = {};
    var keys = Object.keys(parsed);
    for (var j = 0; j < keys.length; j++) {
        normalized[keys[j]] = parsed[keys[j]];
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
        hasAppliedTheme: false,
        lastError: null
    };
}

function _makeRequest(state, themeId, source, resolvePathFn) {
    state.nextRequestId += 1;
    var path = (typeof resolvePathFn === "function") ? resolvePathFn(themeId) : ("themes/" + themeId + ".json");
    return {
        requestId: state.nextRequestId,
        themeId: themeId,
        path: path,
        source: source
    };
}

function requestTheme(state, themeId, source, resolvePathFn) {
    var src = source || "user";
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

    var req = _makeRequest(state, id, src, resolvePathFn);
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
    var recoveryReq = _makeRequest(state, DEFAULT_THEME_ID, "recovery", resolvePathFn);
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
            nextRequest: null
        };
    }

    var completed = state.inFlight;
    state.inFlight = null;

    // If a newer request superseded this load while it was in flight, drop the
    // obsolete payload (whether it succeeded or failed) and start the latest pending load.
    if (completed.requestId !== state.latestRequestId || state.pending !== null) {
        var nextReq = state.pending;
        state.pending = null;
        if (nextReq !== null) {
            state.inFlight = nextReq;
        }
        return {
            kind: "superseded",
            applied: false,
            supersededRequestId: completed.requestId,
            supersededThemeId: completed.themeId,
            nextRequest: nextReq
        };
    }

    // Authoritative completion: handle I/O failure cleanly.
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
            error: state.lastError,
            nextRequest: recoveryOnRead
        };
    }

    // Authoritative completion: parse and validate theme JSON.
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
        requestId: completed.requestId,
        themeId: parsed.data.id,
        themeData: parsed.data,
        nextRequest: null
    };
}
