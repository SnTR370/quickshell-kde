pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "../core"
import "../core/Log.js" as Log
import "../applications/LaunchEnv.js" as LaunchEnv
import "ThemeLoader.js" as ThemeLoader
import "."

Singleton {
    id: root

    readonly property string homeDir: Quickshell.env("HOME") || ""
    readonly property string configDir: LaunchEnv.resolveShellConfigDir({
        qsKdeConfigDir: Quickshell.env("QS_KDE_CONFIG_DIR"),
        xdgConfigHome: Quickshell.env("XDG_CONFIG_HOME"),
        home: homeDir
    })
    readonly property string themeConfigFile: configDir + "/theme_config.json"

    property var availableThemes: [
        { id: "aether-glass", name: "Aether Glass", swatchBg: "#0c1220", swatchAccent: "#4da8ff" },
        { id: "aether-light", name: "Aether Light", swatchBg: "#eaf1fa", swatchAccent: "#1677e6" },
        { id: "breeze-dark", name: "Breeze Dark", swatchBg: "#232629", swatchAccent: "#3daee9" },
        { id: "breeze-light", name: "Breeze Light", swatchBg: "#eff2f6", swatchAccent: "#1d8fe1" },
        { id: "catppuccin-mocha", name: "Catppuccin Mocha", swatchBg: "#1e1e2e", swatchAccent: "#cba6f7" },
        { id: "nord", name: "Nord", swatchBg: "#2e3440", swatchAccent: "#88c0d0" },
        { id: "tokyo-night", name: "Tokyo Night", swatchBg: "#1a1b26", swatchAccent: "#7aa2f7" }
    ]

    // Separated lifecycle states:
    // - requestedThemeId: latest validated theme id requested (in flight or desired)
    // - appliedThemeId:   last theme that loaded, passed validation, and applied cleanly
    // - persistedThemeId: last theme id known to be persisted in theme_config.json
    property string requestedThemeId: ""
    property string appliedThemeId: ""
    property string persistedThemeId: ""
    property string lastThemeError: ""
    property bool themeLoadInFlight: false
    property var _loaderState: ThemeLoader.createState()

    function _resolveShellPath(relativePath, fallbackRelativeUrl) {
        return ThemeLoader.resolveShellFilePath(
            relativePath,
            function(rel) { return Quickshell.shellPath(rel); },
            fallbackRelativeUrl ? Qt.resolvedUrl(fallbackRelativeUrl) : ""
        );
    }

    function _themeFilePath(themeId) {
        return root._resolveShellPath("themes/" + themeId + ".json", "../../themes/" + themeId + ".json");
    }

    // Native Qt 6.2+ QColor::fromString validation via Qt.color(name).
    // Throws a JS error on invalid color names/formats inside QtObject::color().
    function _isValidQtColor(value) {
        if (typeof value !== "string") return false;
        const trimmed = value.trim();
        if (trimmed.length === 0) return false;
        try {
            const parsed = Qt.color(trimmed);
            return parsed !== null && parsed !== undefined;
        } catch (e) {
            return false;
        }
    }

    function _syncLoaderProperties() {
        root.requestedThemeId = root._loaderState.desiredThemeId;
        root.appliedThemeId = root._loaderState.appliedThemeId;
        root.persistedThemeId = root._loaderState.persistedThemeId;
        root.themeLoadInFlight = root._loaderState.inFlight !== null;
        root.lastThemeError = root._loaderState.lastError
            ? (root._loaderState.lastError.themeId + " (" + root._loaderState.lastError.phase + "): " + root._loaderState.lastError.detail)
            : "";
    }

    function _startFileRead(req) {
        if (!req) return;
        themeFileView.activeRequestId = req.requestId;
        if (themeFileView.path === req.path) {
            themeFileView.reload();
        } else {
            themeFileView.path = req.path;
        }
    }

    function _requestTheme(themeId, source, persist) {
        const res = ThemeLoader.requestTheme(
            root._loaderState,
            themeId,
            source,
            root._themeFilePath,
            { persist: !!persist }
        );
        root._syncLoaderProperties();
        if (res.kind === "start") {
            root._startFileRead(res.request);
        }
        return res;
    }

    function _handleReadCompletion(completedRequestId, outcome) {
        const res = ThemeLoader.completeRead(
            root._loaderState,
            completedRequestId,
            outcome,
            root._themeFilePath,
            {
                colorValidator: root._isValidQtColor,
                applyTheme: function(themeData) {
                    Theme.applyTheme(themeData);
                }
            }
        );
        root._syncLoaderProperties();

        if (res.kind === "apply") {
            Log.info("ThemeService", "Applied theme: " + res.themeId);
            // Persist ONLY after an explicit saveThemeSelection() load succeeds
            // authoritatively and Theme.applyTheme() completes without error.
            if (res.shouldPersist) {
                themeConfigStore.save({ "activeTheme": res.themeId });
            }
        } else if (res.kind === "superseded") {
            Log.debug("ThemeService", "Discarded superseded theme load: " + res.supersededThemeId);
        } else if (res.kind === "error" || res.kind === "error-recover") {
            Log.error(
                "ThemeService",
                "Failed to load theme " + res.error.themeId + " (" + res.error.phase + "): " + res.error.detail
            );
        }

        if (res.nextRequest) {
            root._startFileRead(res.nextRequest);
        }
    }

    JsonStore {
        id: themeConfigStore
        path: root.themeConfigFile
        fallbackPath: root._resolveShellPath("config/theme_config.json", "../../config/theme_config.json")
        defaultValue: ({ "activeTheme": ThemeLoader.DEFAULT_THEME_ID })
        onLoadedValue: (parsed, _) => {
            if (parsed && parsed.activeTheme) {
                if (!root.isValidThemeId(parsed.activeTheme)) {
                    Log.warn("ThemeService", "Rejected invalid theme id: " + parsed.activeTheme);
                    return;
                }
                ThemeLoader.recordPersistedTheme(root._loaderState, parsed.activeTheme);
                root._requestTheme(parsed.activeTheme, "config", false);
            }
        }
        onSavedValue: data => {
            if (data && data.activeTheme && root.isValidThemeId(data.activeTheme)) {
                ThemeLoader.recordPersistedTheme(root._loaderState, data.activeTheme);
                root._syncLoaderProperties();
            }
        }
    }

    // The theme id is substituted into a file path under themes/ and read
    // via FileView; only a strict id charset is accepted (no separators,
    // no traversal, no absolute paths). theme_config.json is user-writable,
    // so this must not be trusted blindly.
    function isValidThemeId(themeId) {
        return ThemeLoader.isValidThemeId(themeId);
    }

    // Apply a theme in memory without persisting it to theme_config.json.
    function selectTheme(themeId) {
        if (!isValidThemeId(themeId)) {
            Log.warn("ThemeService", "Rejected invalid theme id: " + themeId);
            return;
        }
        root._requestTheme(themeId, "user", false);
    }

    // Single non-blocking async read-only FileView owned strictly by the
    // authoritative request state machine in ThemeLoader.
    FileView {
        id: themeFileView
        property int activeRequestId: 0
        preload: true
        blockLoading: false
        blockAllReads: false
        watchChanges: false
        printErrors: false
        path: ""

        onLoaded: {
            const reqId = themeFileView.activeRequestId;
            if (reqId === 0) return;
            themeFileView.activeRequestId = 0;
            const text = themeFileView.text();
            root._handleReadCompletion(reqId, { ok: true, text: text });
        }

        onLoadFailed: error => {
            const reqId = themeFileView.activeRequestId;
            if (reqId === 0) return;
            themeFileView.activeRequestId = 0;
            root._handleReadCompletion(reqId, {
                ok: false,
                errorCode: error,
                errorText: FileViewError.toString(error)
            });
        }
    }

    // Load, validate, apply, and ONLY THEN persist the selected theme id.
    function saveThemeSelection(themeId) {
        if (!isValidThemeId(themeId)) {
            Log.warn("ThemeService", "Refused to save invalid theme id: " + themeId);
            return;
        }
        const cleanId = themeId.trim();
        root._requestTheme(cleanId, "user", true);
    }

    Component.onCompleted: {
        root._requestTheme(ThemeLoader.DEFAULT_THEME_ID, "default", false);
    }
}
