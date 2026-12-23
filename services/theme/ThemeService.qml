pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "../core"
import "../core/Log.js" as Log
import "ThemeLoader.js" as ThemeLoader
import "."

Singleton {
    id: root

    readonly property string homeDir: Quickshell.env("HOME") || ""
    readonly property string configDir: (Quickshell.env("XDG_CONFIG_HOME") || (homeDir + "/.config")) + "/quickshell-kde"
    readonly property string themeConfigFile: configDir + "/theme_config.json"

    property var availableThemes: [
        { id: "breeze-dark", name: "Breeze Dark" },
        { id: "catppuccin-mocha", name: "Catppuccin Mocha" },
        { id: "nord", name: "Nord" },
        { id: "tokyo-night", name: "Tokyo Night" }
    ]

    property string requestedThemeId: ""
    property string appliedThemeId: ""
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

    function _syncLoaderProperties() {
        root.requestedThemeId = root._loaderState.desiredThemeId;
        root.appliedThemeId = root._loaderState.appliedThemeId;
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

    function _requestTheme(themeId, source) {
        const res = ThemeLoader.requestTheme(root._loaderState, themeId, source, root._themeFilePath);
        root._syncLoaderProperties();
        if (res.kind === "start") {
            root._startFileRead(res.request);
        }
        return res;
    }

    function _handleReadCompletion(completedRequestId, outcome) {
        const res = ThemeLoader.completeRead(root._loaderState, completedRequestId, outcome, root._themeFilePath);
        root._syncLoaderProperties();

        if (res.kind === "apply") {
            Theme.applyTheme(res.themeData);
            Log.info("ThemeService", "Applied theme: " + res.themeId);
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
                root._requestTheme(parsed.activeTheme, "config");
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

    function selectTheme(themeId) {
        if (!isValidThemeId(themeId)) {
            Log.warn("ThemeService", "Rejected invalid theme id: " + themeId);
            return;
        }
        root._requestTheme(themeId, "user");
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
            const text = themeFileView.text();
            root._handleReadCompletion(reqId, { ok: true, text: text });
        }

        onLoadFailed: error => {
            const reqId = themeFileView.activeRequestId;
            root._handleReadCompletion(reqId, {
                ok: false,
                errorCode: error,
                errorText: FileViewError.toString(error)
            });
        }
    }

    function saveThemeSelection(themeId) {
        if (!isValidThemeId(themeId)) {
            Log.warn("ThemeService", "Refused to save invalid theme id: " + themeId);
            return;
        }
        const cleanId = themeId.trim();
        root._requestTheme(cleanId, "user");
        themeConfigStore.save({ "activeTheme": cleanId });
    }

    Component.onCompleted: {
        root._requestTheme(ThemeLoader.DEFAULT_THEME_ID, "default");
    }
}
