.pragma library

// Pure icon source resolution helper for components/SvgIcon.qml
// (no QML dependencies; unit-testable in Node vm).
//
// Ensures missing named icons (such as `hwloc` from lstopo.desktop) and
// empty/degenerate icon URLs (such as `image://icon/`) degrade cleanly to the
// configured fallback icon without emitting missing-icon placeholders or
// repeated lookup errors, while preserving valid theme icons, hicolor/pixmap
// icons, file paths, and SNI pixmap URLs.

function isDegenerateIconUrl(raw) {
    var s = String(raw || "").trim();
    if (!s) return true;
    if (s.indexOf("image://icon/") === 0) {
        var rest = s.slice("image://icon/".length);
        var qIdx = rest.indexOf("?");
        var namePart = (qIdx >= 0 ? rest.slice(0, qIdx) : rest).trim();
        return namePart.length === 0;
    }
    return false;
}

function formatDirectIcon(value) {
    var s = String(value || "").trim();
    if (!s) return "";
    if (s.indexOf("://") !== -1 || s.indexOf("qspixmap:") === 0) {
        return s;
    }
    if (s.charAt(0) === "/") {
        return "file://" + s;
    }
    return "image://icon/" + s;
}

function resolveSource(icon, fallbackIcon, resolveChecked, resolveWithFallback) {
    var raw = String(icon || "").trim();
    var fb = String(fallbackIcon || "").trim();

    if (isDegenerateIconUrl(raw)) {
        raw = "";
    }

    if (!raw) {
        if (!fb) return "";
        if (typeof resolveChecked === "function" && fb.indexOf("://") === -1 && fb.indexOf("qspixmap:") !== 0 && fb.charAt(0) !== "/") {
            var checkedEmptyFb = String(resolveChecked(fb) || "");
            if (checkedEmptyFb.length > 0) return checkedEmptyFb;
        }
        return formatDirectIcon(fb);
    }

    var hasScheme = raw.indexOf("://") !== -1 || raw.indexOf("qspixmap:") === 0;
    if (hasScheme) {
        // Attach native ?fallback= on bare image://icon/<name> URLs when no
        // query string is present so Quickshell's IconImageProvider degrades
        // cleanly instead of returning a broken placeholder.
        if (fb && raw.indexOf("image://icon/") === 0 && raw.indexOf("?") === -1) {
            return raw + "?fallback=" + fb;
        }
        return raw;
    }

    if (raw.charAt(0) === "/") {
        return "file://" + raw;
    }

    // Named icon: probe via Quickshell.iconPath(name, true) when available.
    if (typeof resolveChecked === "function") {
        var exact = String(resolveChecked(raw) || "");
        if (exact.length > 0) {
            return exact;
        }
        if (!fb && raw.length <= 4) {
            // Short 1..4 char text/nerd-font glyph: let the Text fallback render.
            return "";
        }
        if (fb) {
            var fbExact = String(resolveChecked(fb) || "");
            if (fbExact.length > 0) {
                return fbExact;
            }
            if (typeof resolveWithFallback === "function") {
                return String(resolveWithFallback(raw, fb) || ("image://icon/" + raw + "?fallback=" + fb));
            }
            return "image://icon/" + raw + "?fallback=" + fb;
        }
    }

    if (fb) {
        if (typeof resolveWithFallback === "function") {
            return String(resolveWithFallback(raw, fb) || ("image://icon/" + raw + "?fallback=" + fb));
        }
        return "image://icon/" + raw + "?fallback=" + fb;
    }
    return "image://icon/" + raw;
}
