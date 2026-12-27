.pragma library

// Pure Dock window-filter logic (no QML/KWin deps; unit-testable under node).
//
// Modes: "all" (default) | "desktop" | "monitor" | "desktop-and-monitor".
// Conservative fallback: any UNKNOWN metadata means the window is INCLUDED
// (never hide a window because we failed to learn where it lives):
//   - current desktop unknown            -> desktop condition passes
//   - window state missing / no desktops -> desktop condition passes
//   - window on all desktops             -> desktop condition passes
//   - window output unknown/disconnected -> monitor condition passes
//   - Dock screen name empty             -> monitor condition passes

var MODES = ["all", "desktop", "monitor", "desktop-and-monitor"];

function _normShellToken(value) {
    if (value === undefined || value === null) return "";
    return String(value).trim().toLowerCase().replace(/\.desktop$/, "");
}

function _isQuickshellIdentityToken(token) {
    if (!token) return false;
    return token === "org.quickshell"
        || token === "quickshell"
        || token === "window-org.quickshell"
        || token === "window-quickshell"
        || token.indexOf("quickshell:") === 0;
}

// Identify QS-KDE's own internal Quickshell surfaces by application identity
// metadata so they never appear as ordinary user applications in the dock or
// trigger recursive self-previews. Never inspects window titles alone, so real
// user applications (browser tabs, terminals, editors, file managers) whose
// titles mention "quickshell" are never excluded.
function isInternalShellWindow(win) {
    if (!win || typeof win !== "object") return false;
    var df = _normShellToken(win.desktopFile);
    var rc = _normShellToken(win.resourceClass);
    var rn = _normShellToken(win.resourceName);
    var aid = _normShellToken(win.appId);
    if (_isQuickshellIdentityToken(df)
            || _isQuickshellIdentityToken(rc)
            || _isQuickshellIdentityToken(rn)
            || _isQuickshellIdentityToken(aid)) {
        return true;
    }
    // Before getWindowInfo metadata arrives on the initial scan tick, check
    // the runner icon only when all KWin identity metadata fields are empty.
    // Only the Quickshell package ships Icon=org.quickshell.
    if (!df && !rc && !rn) {
        var icon = _normShellToken(win.rawIcon !== undefined ? win.rawIcon : win.icon);
        if (icon === "org.quickshell" || icon === "quickshell") {
            return true;
        }
    }
    return false;
}

function normalizeMode(m) {
    return (typeof m === "string" && MODES.indexOf(m) !== -1) ? m : "all";
}

function matchesDesktop(state, currentDesktopId) {
    if (!currentDesktopId) return true;
    if (!state) return true;
    if (state.onAllDesktops) return true;
    var d = state.desktops;
    if (!Array.isArray(d) || d.length === 0) return true;
    return d.indexOf(currentDesktopId) !== -1;
}

function matchesMonitor(outputName, screenName) {
    if (!screenName) return true;
    if (!outputName) return true;
    return outputName === screenName;
}

// ctx: { mode, screenName, currentDesktopId, states: {cleanId: state},
//        cleanId: fn(id)->string, outputOf: fn(id)->string }
function windowVisible(win, ctx) {
    var mode = normalizeMode(ctx.mode);
    if (mode === "all") return true;
    var clean = ctx.cleanId(win.id);
    if (mode === "desktop" || mode === "desktop-and-monitor") {
        var st = ctx.states ? ctx.states[clean] : null;
        if (!matchesDesktop(st, ctx.currentDesktopId)) return false;
    }
    if (mode === "monitor" || mode === "desktop-and-monitor") {
        if (!matchesMonitor(ctx.outputOf(win.id), ctx.screenName)) return false;
    }
    return true;
}

function filterWindows(windows, ctx) {
    if (normalizeMode(ctx.mode) === "all") return windows;
    var out = [];
    for (var i = 0; i < windows.length; i++) {
        if (windowVisible(windows[i], ctx)) out.push(windows[i]);
    }
    return out;
}

// Pure activation target selection. Matches stable UUIDs (cleanId), never titles.
// filtered: windows visible in the filter; globalWins: all windows of the app.
// Returns {action: "toggle"|"activate"|"chooser"|"none", id}.
function pickActivation(filtered, globalWins, activeId, cleanId) {
    const clean = cleanId || function (x) { return String(x || "").replace(/^0_/, "").replace(/[{}]/g, "").toLowerCase(); };
    const active = activeId ? clean(activeId) : "";
    const f = filtered || [];
    if (f.length > 0) {
        for (let i = 0; i < f.length; i++) {
            if (active && clean(f[i].id) === active) return { action: "toggle", id: f[i].id };
        }
        return { action: "chooser", id: "" };
    }
    const g = (globalWins || []).filter(function (w) { return w && clean(w.id).length > 0; });
    if (g.length === 0) return { action: "none", id: "" };
    for (let i = 0; i < g.length; i++) {
        if (active && clean(g[i].id) === active) return { action: "activate", id: g[i].id };
    }
    let best = g[0];
    for (let i = 1; i < g.length; i++) {
        if (clean(g[i].id) < clean(best.id)) best = g[i];
    }
    return { action: "activate", id: best.id };
}
