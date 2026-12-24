.pragma library

// Pure launch-environment helpers for desktop applications spawned by QS-KDE.
//
// When QS-KDE runs in an isolated pilot via `env XDG_CONFIG_HOME=/tmp/...
// XDG_CACHE_HOME=/tmp/... quickshell ...`, child applications (Dolphin,
// System Settings, kcmshell6, etc.) inherit those temporary XDG paths and lose
// access to the user's real `~/.config/kdeglobals` and icon cache, producing
// mixed light/dark KDE palettes and misplacing app configs into /tmp.
//
// These helpers restore standard user XDG paths ONLY when an ephemeral pilot
// override is detected (XDG_CONFIG_HOME / XDG_CACHE_HOME under /tmp, /var/tmp,
// or XDG_RUNTIME_DIR while HOME is a real non-ephemeral user home), or when
// explicitly requested via QS_KDE_USER_XDG_CONFIG_HOME / QS_KDE_USER_XDG_CACHE_HOME.
// Fully isolated test sandboxes (where HOME itself is under /tmp) and genuine
// custom XDG paths inside HOME remain completely untouched.

function _cleanPath(value) {
    if (value === undefined || value === null) return "";
    var s = String(value).trim();
    if (s.length === 0) return "";
    while (s.length > 1 && s.charAt(s.length - 1) === "/") {
        s = s.slice(0, -1);
    }
    return s;
}

function isEphemeralPath(path, xdgRuntimeDir) {
    var p = _cleanPath(path);
    if (!p) return false;
    if (p === "/tmp" || p.indexOf("/tmp/") === 0) return true;
    if (p === "/var/tmp" || p.indexOf("/var/tmp/") === 0) return true;
    var rt = _cleanPath(xdgRuntimeDir);
    if (rt && (p === rt || p.indexOf(rt + "/") === 0)) return true;
    return false;
}

function resolveShellConfigDir(env) {
    var e = env || {};
    var explicitDir = _cleanPath(e.qsKdeConfigDir);
    if (explicitDir) return explicitDir;
    var xdgConfig = _cleanPath(e.xdgConfigHome);
    if (xdgConfig) return xdgConfig + "/quickshell-kde";
    var home = _cleanPath(e.home);
    return (home ? (home + "/.config") : ".config") + "/quickshell-kde";
}

function userAppEnvironmentOverrides(env) {
    var e = env || {};
    var home = _cleanPath(e.home);
    var xdgConfig = _cleanPath(e.xdgConfigHome);
    var xdgCache = _cleanPath(e.xdgCacheHome);
    var runtimeDir = _cleanPath(e.xdgRuntimeDir);
    var explicitUserConfig = _cleanPath(e.userXdgConfigHome);
    var explicitUserCache = _cleanPath(e.userXdgCacheHome);

    var overrides = {};
    var changed = false;

    if (explicitUserConfig) {
        if (explicitUserConfig !== xdgConfig) {
            overrides.XDG_CONFIG_HOME = explicitUserConfig;
            changed = true;
        }
    } else if (home && !isEphemeralPath(home, runtimeDir) && isEphemeralPath(xdgConfig, runtimeDir)) {
        overrides.XDG_CONFIG_HOME = home + "/.config";
        changed = true;
    }

    if (explicitUserCache) {
        if (explicitUserCache !== xdgCache) {
            overrides.XDG_CACHE_HOME = explicitUserCache;
            changed = true;
        }
    } else if (home && !isEphemeralPath(home, runtimeDir) && isEphemeralPath(xdgCache, runtimeDir)) {
        overrides.XDG_CACHE_HOME = home + "/.cache";
        changed = true;
    }

    return changed ? overrides : null;
}
