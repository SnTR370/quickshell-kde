.pragma library

// Pure screen validity & reconnect guard helpers shared across shell surfaces
// (zero QML dependencies; unit-testable directly under Node vm).
//
// During a Wayland compositor disconnect/reconnect, Quickshell's `Variants`
// delegates can briefly re-evaluate bindings on destroyed `QuickshellScreenInfo`
// objects or Qt placeholder screens (`{ NULL SCREEN }`). Checking strict
// reference membership in `Quickshell.screens` BEFORE reading any C++ property
// prevents "attempted to use dangling screen object" warnings and duplicate
// Dock IPC handler targets during compositor recovery.

var _inactiveIpcSeq = 0;

function isPlaceholderScreenName(name) {
    if (typeof name !== "string") return true;
    var trimmed = name.trim();
    if (trimmed.length === 0) return false; // offscreen QPA screen has valid geometry & "" name
    var upper = trimmed.toUpperCase();
    if (upper.indexOf("NULL SCREEN") !== -1) return true;
    if (trimmed.indexOf("{") !== -1 || trimmed.indexOf("}") !== -1) return true;
    var lower = trimmed.toLowerCase();
    return lower === "null" || lower === "undefined";
}

function isLiveScreen(screenObj, screensList) {
    if (!screenObj || typeof screenObj !== "object") return false;

    // 1. Check strict object identity in Quickshell.screens FIRST so we never
    //    invoke C++ property getters on a dangling QuickshellScreenInfo object.
    if (screensList !== undefined && screensList !== null) {
        var len = Number(screensList.length) || 0;
        var found = false;
        for (var i = 0; i < len; i++) {
            if (screensList[i] === screenObj) {
                found = true;
                break;
            }
        }
        if (!found) return false;
    }

    // 2. Verify non-placeholder name and positive geometry (when geometry is exposed).
    try {
        var rawName = screenObj.name;
        if (rawName !== undefined && rawName !== null && isPlaceholderScreenName(String(rawName))) {
            return false;
        }
        if (screenObj.width !== undefined || screenObj.height !== undefined) {
            var w = Number(screenObj.width);
            var h = Number(screenObj.height);
            if (!isFinite(w) || !isFinite(h) || w <= 0 || h <= 0) {
                return false;
            }
        }
        return true;
    } catch (e) {
        return false;
    }
}

function safeScreenName(screenObj, screensList) {
    if (!isLiveScreen(screenObj, screensList)) return "";
    try {
        var raw = screenObj.name;
        if (raw === undefined || raw === null) return "";
        var trimmed = String(raw).trim();
        if (isPlaceholderScreenName(trimmed)) return "";
        return trimmed;
    } catch (e) {
        return "";
    }
}

function safeScreenRect(screenObj, screensList) {
    if (!isLiveScreen(screenObj, screensList)) return null;
    try {
        var x = Number(screenObj.x);
        var y = Number(screenObj.y);
        var w = Number(screenObj.width);
        var h = Number(screenObj.height);
        if (!isFinite(w) || !isFinite(h) || w <= 0 || h <= 0) return null;
        return {
            x: isFinite(x) ? x : 0,
            y: isFinite(y) ? y : 0,
            width: w,
            height: h
        };
    } catch (e) {
        return null;
    }
}

function validScreens(screensList) {
    var out = [];
    if (!screensList) return out;
    var len = Number(screensList.length) || 0;
    for (var i = 0; i < len; i++) {
        var s = screensList[i];
        if (isLiveScreen(s, screensList)) {
            out.push(s);
        }
    }
    return out;
}

// Resolve a unique, collision-free Dock IPC target for `screenObj`:
// - First live screen: "dock"
// - Subsequent live screens with unique non-empty names: "dock-<name>"
// - Dangling, placeholder, unnamed-secondary, or duplicate-named screens: ""
function dockIpcTarget(screenObj, screensList) {
    if (!isLiveScreen(screenObj, screensList)) return "";
    var live = validScreens(screensList);
    if (live.length === 0) return "";
    if (live[0] === screenObj) return "dock";

    var name = safeScreenName(screenObj, screensList);
    if (!name) return "";

    var targetIndex = -1;
    for (var i = 0; i < live.length; i++) {
        if (live[i] === screenObj) {
            targetIndex = i;
            break;
        }
    }
    if (targetIndex <= 0) return "";

    // Ensure no earlier live screen already carries the same name.
    for (var j = 1; j < targetIndex; j++) {
        if (safeScreenName(live[j], screensList) === name) {
            return "";
        }
    }
    return "dock-" + name;
}

function nextInactiveTarget() {
    _inactiveIpcSeq += 1;
    return "_dock-inactive-" + _inactiveIpcSeq;
}
