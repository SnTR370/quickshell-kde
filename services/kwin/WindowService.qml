pragma Singleton
import "WindowFilter.js" as WindowFilter
import "BridgeRecords.js" as BridgeRecords
import "MetaShortcuts.js" as MetaShortcuts
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "../applications"
import "../config"
import "../core/Log.js" as Log
import "../core/ScreenGuard.js" as ScreenGuard
import "."

Singleton {
    id: root

    property var windows: []
    property var runningAppIds: []
    property int windowCount: 0
    property string activeWindowId: ""

    signal windowsUpdated()

    // Watch desktop changes from KWinService to refresh window state
    Connections {
        target: KWinService
        function onDesktopChanged() {
            root.refreshWindows();
        }
        function onDesktopsUpdated() {
            root.refreshWindows();
        }
        function onActiveWindowChanged(windowId) {
            if (root.outputsOverride === null) {
                root.handleActiveWindowOutput(windowId);
            }
        }
    }

    // Refresh window resolution when application scanner finishes
    Connections {
        target: ApplicationService
        function onApplicationsChanged() {
            ApplicationService.rebuildAliasMap();
            if (root.lastScannerRawText && root.lastScannerRawText.length > 0) {
                root.parseWindowsOutput(root.lastScannerRawText);
            }
            root.refreshWindows();
        }
    }

    property var metadataCache: ({})
    property var metaRetries: ({})
    property var latestRunnerWids: null
    property var inFlightWids: []
    property string lastScannerRawText: ""
    // Identity of the last published window model (id/title/appId/name/icon
    // per window). Identical re-scans must not re-publish the model.
    property string lastWindowsSignature: ""
    // Raw uuid of a bridge activation event whose window was not yet in the
    // dock model when the event arrived (membership discovery lags the
    // activation by one debounced scanner pass). Re-applied by
    // parseWindowsOutput() once the scanner learns the window; cleared by a
    // newer activation, an explicit none, a bridge drop or a desync. This
    // reconciles the race without restoring a continuous kdotool poll.
    property string pendingBridgeActiveRaw: ""

    // Process to query open windows directly from /WindowsRunner (fast, 1 process)
    Process {
        id: windowScanner
        command: ["qdbus6", "--literal", "org.kde.KWin", "/WindowsRunner", "org.kde.krunner1.Match", ""]
        property string buf: ""
        property bool scanPending: false
        stdout: SplitParser {
            onRead: data => { windowScanner.buf += data; }
        }
        onExited: exitCode => {
            const raw = windowScanner.buf;
            windowScanner.buf = "";
            if (exitCode === 0 && raw.length > 0 && root.outputsOverride === null) {
                root.handleScannerOutput(raw);
            }
            if (windowScanner.scanPending && exitCode === 0 && KWinService.isKWin && root.outputsOverride === null) {
                windowScanner.scanPending = false;
                windowScanner.running = true;
            } else {
                windowScanner.scanPending = false;
            }
        }
    }

    // Process to query KWin getWindowInfo metadata ONLY for newly discovered windows
    Process {
        id: metaProc
        property string buf: ""
        stdout: SplitParser {
            onRead: data => { metaProc.buf += data; }
        }
        onExited: exitCode => {
            const raw = metaProc.buf;
            metaProc.buf = "";
            if (raw.length > 0) {
                root.parseMetaOutput(raw);
            } else if (root.inFlightWids && root.inFlightWids.length > 0) {
                // Empty output or process failure: count failure for in-flight windows
                let updated = false;
                for (let i = 0; i < root.inFlightWids.length; i++) {
                    const wid = root.inFlightWids[i];
                    if (!wid || !root.isWindowStillActive(wid)) continue;
                    const retries = (root.metaRetries[wid] || 0) + 1;
                    root.metaRetries[wid] = retries;
                    if (retries >= 3) {
                        root.metadataCache[wid] = {
                            desktopFile: "",
                            resourceClass: "",
                            resourceName: ""
                        };
                        updated = true;
                    }
                }
                if (updated && root.lastScannerRawText.length > 0) {
                    root.parseWindowsOutput(root.lastScannerRawText);
                }
            }
            root.inFlightWids = [];
            if (exitCode === 0 && root.outputsOverride === null && root.latestRunnerWids) {
                const activeKeys = Object.keys(root.latestRunnerWids);
                const newlyUncached = [];
                for (let i = 0; i < activeKeys.length; i++) {
                    const k = activeKeys[i];
                    if (!root.metadataCache[k] && !root.metaRetries[k]) {
                        newlyUncached.push(k);
                    }
                }
                if (newlyUncached.length > 0) {
                    root.queryNewWindowMetadata(newlyUncached);
                }
            }
        }
    }

    function isWindowStillActive(wid) {
        if (!wid) return false;
        if (root.latestRunnerWids) {
            return !!root.latestRunnerWids[wid];
        }
        for (let i = 0; i < root.windows.length; i++) {
            if (root.windows[i] && root.windows[i].id === wid) return true;
        }
        return false;
    }

    function handleScannerOutput(text) {
        // Extract authoritative active window UUIDs from runner output
        const re = /\[Argument:\s*\(sssida\{sv\}\)\s*"([^"]*)"/g;
        let m;
        const activeWids = {};
        const uncached = [];
        while ((m = re.exec(text)) !== null) {
            const wid = m[1];
            if (!wid) continue;
            activeWids[wid] = true;
            if (!root.metadataCache[wid]) {
                uncached.push(wid);
            }
        }
        root.latestRunnerWids = activeWids;

        root.parseWindowsOutput(text);

        // Fetch metadata for new windows only (on controlled ticks, not tight loops)
        if (uncached.length > 0 && !metaProc.running) {
            root.queryNewWindowMetadata(uncached);
        }
    }

    function queryNewWindowMetadata(wids) {
        if (!wids || wids.length === 0) return;
        root.inFlightWids = wids.slice();
        const script = "for wid in \"$@\"; do " +
            "uuid=\"${wid#0_}\"; " +
            "if info=$(qdbus6 org.kde.KWin /KWin org.kde.KWin.getWindowInfo \"$uuid\" 2>/dev/null) && [ -n \"$info\" ]; then " +
            "df=\"\"; rc=\"\"; rn=\"\"; " +
            "while IFS= read -r line; do " +
            "case \"$line\" in " +
            "desktopFile:*) df=\"${line#desktopFile: }\" ;; " +
            "resourceClass:*) rc=\"${line#resourceClass: }\" ;; " +
            "resourceName:*) rn=\"${line#resourceName: }\" ;; " +
            "esac; " +
            "done <<EOF\n$info\nEOF\n" +
            "printf \"===KWIN_META:%s\\t%s\\t%s\\t%s===\\n\" \"$wid\" \"$df\" \"$rc\" \"$rn\"; " +
            "else " +
            "printf \"===KWIN_META_FAIL:%s===\\n\" \"$wid\"; " +
            "fi; " +
            "done";
        metaProc.buf = "";
        metaProc.command = ["sh", "-c", script, "--"].concat(wids);
        metaProc.running = true;
    }

    function parseMetaOutput(text) {
        if (!text) return;
        let updated = false;
        const handledWids = {};

        // Parse successful metadata queries
        const metaRe = /===KWIN_META:([^\t\r\n]*)\t([^\t\r\n]*)\t([^\t\r\n]*)\t([^\t\r\n]*)===/g;
        let m;
        while ((m = metaRe.exec(text)) !== null) {
            const mWid = m[1];
            if (!mWid) continue;
            handledWids[mWid] = true;
            if (!root.isWindowStillActive(mWid)) continue; // Discard closed windows
            root.metadataCache[mWid] = {
                desktopFile: (m[2] || "").trim(),
                resourceClass: (m[3] || "").trim(),
                resourceName: (m[4] || "").trim()
            };
            delete root.metaRetries[mWid];
            updated = true;
        }

        // Parse failed metadata queries
        const failRe = /===KWIN_META_FAIL:([^=\r\n]*)===/g;
        let fm;
        while ((fm = failRe.exec(text)) !== null) {
            const fWid = fm[1];
            if (!fWid) continue;
            handledWids[fWid] = true;
            if (!root.isWindowStillActive(fWid)) continue;
            const retries = (root.metaRetries[fWid] || 0) + 1;
            root.metaRetries[fWid] = retries;
            if (retries >= 3) {
                // Permanently cache empty metadata after 3 failed attempts to prevent infinite polling
                root.metadataCache[fWid] = {
                    desktopFile: "",
                    resourceClass: "",
                    resourceName: ""
                };
                updated = true;
            }
        }

        if (root.inFlightWids && root.inFlightWids.length > 0) {
            for (let i = 0; i < root.inFlightWids.length; i++) {
                const wid = root.inFlightWids[i];
                if (!wid || handledWids[wid] || !root.isWindowStillActive(wid)) continue;
                const retries = (root.metaRetries[wid] || 0) + 1;
                root.metaRetries[wid] = retries;
                if (retries >= 3) {
                    root.metadataCache[wid] = {
                        desktopFile: "",
                        resourceClass: "",
                        resourceName: ""
                    };
                    updated = true;
                }
            }
        }

        if (updated && root.lastScannerRawText.length > 0) {
            root.parseWindowsOutput(root.lastScannerRawText);
        }
    }

    function handleActiveWindowOutput(rawText) {
        const trimmed = String(rawText || "").trim();
        if (!trimmed || trimmed === "null") {
            if (root.activeWindowId !== "") {
                root.activeWindowId = "";
            }
            return "";
        }
        const wid = root.cleanWindowId(trimmed);
        if (!wid || !root.isValidWindowUuid(wid)) {
            if (root.activeWindowId !== "") {
                root.activeWindowId = "";
            }
            return "";
        }
        if (root.windows && root.windows.length > 0 && !root.findWindowById(wid)) {
            if (root.activeWindowId !== "") {
                root.activeWindowId = "";
            }
            return "";
        }
        if (root.activeWindowId !== wid) {
            root.activeWindowId = wid;
        }
        return wid;
    }

    // Process to query active window from KWin via kdotool
    Process {
        id: activeWindowProc
        command: ["kdotool", "getactivewindow"]
        property string buf: ""
        stdout: SplitParser {
            onRead: data => { activeWindowProc.buf += data; }
        }
        onExited: exitCode => {
            const raw = activeWindowProc.buf;
            activeWindowProc.buf = "";
            if (exitCode === 0 && root.outputsOverride === null) {
                root.handleActiveWindowOutput(raw);
            }
        }
    }

    // Periodic sync timer for external window changes (KWin fallback).
    //
    // The window-list scan is NOT run at 1 Hz while the KWin event bridge
    // is healthy: the bridge forwards window add/remove events (each
    // triggers one debounced scanner pass via bridgeMembershipTimer) and
    // is the authoritative writer of window state, so the scan drops to a
    // slow safety net (bridgeScannerTimer, titles/app resolution only).
    //
    // The active-window poll is kdotool getactivewindow, which costs one
    // KWin script load/unload pair plus a process launch per query. Once
    // the bridge proves its native activation-event path end-to-end
    // (bridgeActiveEvents: a real "active" record arrived through the
    // plugin) this poll drops to the same slow safety net; bridge "active"
    // records keep the indicator live in between. Without a proven event
    // path (plugin missing, KWin gone, older template/plugin, missing
    // workspace signal) the original 1 s fallback cadence is unchanged.
    Timer {
        id: syncTimer
        interval: 1000
        repeat: true
        running: KWinService.isKWin && root.outputsOverride === null
        onTriggered: {
            if (!root.bridgeActive || !root.bridgeActiveEvents) {
                root.refreshActiveWindow();
            }
            if (!root.bridgeActive) {
                root.refreshWindows();
            }
        }
    }

    // Slow safety-net cadence for the window-list scan while the bridge is
    // active (see syncTimer); also bounds reconciliation of the active
    // window while the native event path suppresses the 1 s poll.
    Timer {
        id: bridgeScannerTimer
        interval: 5000
        repeat: true
        running: root.bridgeActive && KWinService.isKWin && root.outputsOverride === null
        onTriggered: {
            root.refreshWindows();
            root.refreshActiveWindow();
        }
    }

    // Bridge-reported membership changes (window open/close, snapshots)
    // still need one scanner pass for titles/icons/app resolution; an
    // active-window refresh is only needed when the native activation
    // event path is not proven (otherwise the activation event itself
    // already arrived with the open). Run promptly but debounced, never
    // once per record.
    Timer {
        id: bridgeMembershipTimer
        interval: 250
        repeat: false
        onTriggered: {
            root.refreshWindows();
            if (!root.bridgeActiveEvents) {
                root.refreshActiveWindow();
            }
        }
    }

    // Prompt reconciliation timer after user-initiated activate/toggle/close/move actions.
    // With the bridge healthy, window membership and window state arrive as
    // events, so only the modes without those event sources poll here.
    Timer {
        id: actionReconcileTimer
        interval: 180
        repeat: false
        onTriggered: {
            if (!root.bridgeActive) {
                root.refreshWindows();
            }
            if (!root.bridgeActiveEvents) {
                root.refreshActiveWindow();
            }
            root.refreshWindowOutputs();
        }
    }

    function refreshActiveWindow() {
        if (!KWinService.isKWin || root.outputsOverride !== null) return;
        if (!activeWindowProc.running) {
            activeWindowProc.buf = "";
            activeWindowProc.running = true;
        }
    }

    function refreshWindows() {
        if (!KWinService.isKWin || root.outputsOverride !== null) return;
        if (windowScanner.running) {
            windowScanner.scanPending = true;
            return;
        }
        windowScanner.scanPending = false;
        windowScanner.buf = "";
        windowScanner.running = true;
    }

    function parseWindowsOutput(text, metaOverride) {
        if (!text) return;
        root.lastScannerRawText = text;
        const metaRe = /===KWIN_META:([^\t\r\n]*)\t([^\t\r\n]*)\t([^\t\r\n]*)\t([^\t\r\n]*)===/g;
        let metaMatch;
        while ((metaMatch = metaRe.exec(text)) !== null) {
            const mWid = metaMatch[1];
            if (mWid) {
                root.metadataCache[mWid] = {
                    desktopFile: (metaMatch[2] || "").trim(),
                    resourceClass: (metaMatch[3] || "").trim(),
                    resourceName: (metaMatch[4] || "").trim()
                };
            }
        }
        if (metaOverride && typeof metaOverride === "object") {
            const keys = Object.keys(metaOverride);
            for (let k = 0; k < keys.length; k++) {
                const kw = keys[k];
                root.metadataCache[kw] = metaOverride[kw];
            }
        }

        const re = /\[Argument:\s*\(sssida\{sv\}\)\s*"([^"]*)",\s*"((?:[^"\\]|\\.)*)",\s*"([^"]*)"/g;
        let match;
        const list = [];
        const seenIds = {};
        const activeCleanWids = {};
        const appIdsSet = {};
        const appIdsList = [];
        const prevWindows = root.windows ? root.windows.slice() : [];

        while ((match = re.exec(text)) !== null) {
            const wid = match[1];
            if (!wid || seenIds[wid]) continue;
            seenIds[wid] = true;
            activeCleanWids[root.cleanWindowId(wid)] = true;

            const title = match[2].replace(/\\"/g, '"');
            const icon = match[3];
            const meta = root.metadataCache[wid] || {};
            const desktopFile = (meta.desktopFile || "").trim();
            const resourceClass = (meta.resourceClass || "").trim();
            const resourceName = (meta.resourceName || "").trim();

            if (!title && !icon && !desktopFile && !resourceClass && !resourceName) continue;

            // Exclude QS-KDE's own internal Quickshell surfaces by KWin
            // application identity metadata so shell bars/docks/popups/settings
            // never appear as user apps or produce recursive self-previews.
            if (WindowFilter.isInternalShellWindow({
                desktopFile: desktopFile,
                resourceClass: resourceClass,
                resourceName: resourceName,
                rawIcon: icon
            })) {
                delete activeCleanWids[root.cleanWindowId(wid)];
                continue;
            }

            const app = ApplicationService.findAppByTitleOrIcon(title, icon, desktopFile, resourceClass, resourceName);
            const rawMetaClass = (desktopFile || resourceClass || resourceName).toLowerCase().replace(/\.desktop$/, "");
            const validMetaClass = (!ApplicationService.isIgnoredAlias(rawMetaClass)) ? rawMetaClass : "";
            const resolvedAppId = app
                ? app.id
                : (validMetaClass.length > 0
                    ? ("window-" + validMetaClass)
                    : (icon && icon.length > 0 ? icon : ("window-" + wid)));
            const resolvedName = app
                ? app.name
                : (validMetaClass.length > 0 ? (desktopFile || resourceClass || resourceName) : (icon || "Window"));
            const resolvedIcon = app
                ? app.icon
                : (icon && icon.length > 0 ? icon : "application-x-executable");

            const winObj = {
                id: wid,
                title: title,
                icon: resolvedIcon,
                rawIcon: icon,
                desktopFile: desktopFile,
                resourceClass: resourceClass,
                resourceName: resourceName,
                appId: resolvedAppId,
                appName: resolvedName,
                app: app
            };

            list.push(winObj);

            // Never treat dynamic window titles as application identities
            if (resolvedAppId && !appIdsSet[resolvedAppId]) {
                appIdsSet[resolvedAppId] = true;
                appIdsList.push(resolvedAppId);
            }
        }

        // Unchanged-model suppression: the scanner answers every poll, but
        // most responses are byte-identical to the previous one. Rebuilding
        // root.windows and firing windowsUpdated() again makes every dock
        // delegate re-evaluate for nothing, so an identical model only
        // refreshes membership bookkeeping and stops.
        let sig = "";
        for (let s = 0; s < list.length; s++) {
            const lw = list[s];
            sig += lw.id + "\u0001" + lw.title + "\u0001" + lw.appId
                + "\u0001" + lw.appName + "\u0001" + lw.icon + "\n";
        }
        root.latestRunnerWids = seenIds;

        if (sig === root.lastWindowsSignature && root.windows
            && root.windows.length === list.length) {
            if (root.activeWindowId && !activeCleanWids[root.activeWindowId]) {
                root.activeWindowId = "";
            }
            return;
        }
        root.lastWindowsSignature = sig;

        root.windows = list;
        root.windowCount = list.length;
        root.runningAppIds = appIdsList;

        if (root.activeWindowId && !activeCleanWids[root.activeWindowId]) {
            root.activeWindowId = "";
        }

        // Bridge activation that outran membership discovery: the scanner
        // may have just learned the window — reconcile the pending
        // activation now (bounded: pending is overwritten by the next
        // activation record and cleared on bridge drop/desync; no polling).
        if (root.pendingBridgeActiveRaw !== "") {
            const pendClean = root.cleanWindowId(root.pendingBridgeActiveRaw);
            if (pendClean && root.findWindowById(pendClean)) {
                root.pendingBridgeActiveRaw = "";
                root.handleActiveWindowOutput(pendClean);
            }
        }

        // Prune closed windows from cache, retry tracker, and output map before emitting windowsUpdated
        const cachedKeys = Object.keys(root.metadataCache);
        for (let i = 0; i < cachedKeys.length; i++) {
            const k = cachedKeys[i];
            if (!seenIds[k]) {
                delete root.metadataCache[k];
                delete root.metaRetries[k];
            }
        }
        const retryKeys = Object.keys(root.metaRetries);
        for (let i = 0; i < retryKeys.length; i++) {
            const rk = retryKeys[i];
            if (!seenIds[rk]) {
                delete root.metaRetries[rk];
            }
        }

        // The KWin event bridge is the authoritative writer of
        // windowStates/windowOutputs while it is healthy; scanner-driven
        // pruning would race live bridge events, so it is suspended.
        if (!root.bridgeActive) {
            const outKeys = Object.keys(root.windowOutputs || {});
            let outPruned = false;
            const nextOuts = {};
            for (let i = 0; i < outKeys.length; i++) {
                const ok = outKeys[i];
                if (activeCleanWids[ok]) {
                    nextOuts[ok] = root.windowOutputs[ok];
                } else {
                    outPruned = true;
                }
            }
            if (outPruned) {
                root.windowOutputs = nextOuts;
            }

            const stateKeys = Object.keys(root.windowStates || {});
            let statePruned = false;
            const nextStates = {};
            for (let i = 0; i < stateKeys.length; i++) {
                const sk = stateKeys[i];
                if (activeCleanWids[sk]) {
                    nextStates[sk] = root.windowStates[sk];
                } else {
                    statePruned = true;
                }
            }
            if (statePruned) {
                root.windowStates = nextStates;
            }
        }
        root.windowStateRevision += 1;

        // Reconcile window cycling state across window open/close and late app resolution
        const rawCycleKeys = Object.keys(root.appCycleIndices || {});
        const rawWidKeys = Object.keys(root.appCycleWindowIds || {});
        for (let i = 0; i < rawWidKeys.length; i++) {
            if (rawCycleKeys.indexOf(rawWidKeys[i]) === -1) {
                rawCycleKeys.push(rawWidKeys[i]);
            }
        }
        for (let c = 0; c < rawCycleKeys.length; c++) {
            const oldKey = rawCycleKeys[c];
            let ck = oldKey;
            if (oldKey.indexOf("window-") === 0) {
                const stripped = oldKey.substring(7);
                const resolvedCanon = root.normalizeCycleAppKey(stripped);
                if (resolvedCanon && resolvedCanon !== oldKey && root.isAppRunning(resolvedCanon)) {
                    if (root.appCycleIndices[resolvedCanon] === undefined && root.appCycleIndices[oldKey] !== undefined) {
                        root.appCycleIndices[resolvedCanon] = root.appCycleIndices[oldKey];
                    }
                    if (root.appCycleWindowIds[resolvedCanon] === undefined && root.appCycleWindowIds[oldKey] !== undefined) {
                        root.appCycleWindowIds[resolvedCanon] = root.appCycleWindowIds[oldKey];
                    }
                    delete root.appCycleIndices[oldKey];
                    delete root.appCycleWindowIds[oldKey];
                    ck = resolvedCanon;
                }
            }
            if (!root.isAppRunning(ck)) {
                delete root.appCycleIndices[ck];
                delete root.appCycleWindowIds[ck];
                continue;
            }
            const newWins = root.getWindowsForApp(ck);
            const lastWid = root.appCycleWindowIds[ck] || "";
            if (!lastWid) continue;
            let stillIdx = -1;
            for (let nw = 0; nw < newWins.length; nw++) {
                if (root.cleanWindowId(newWins[nw].id) === lastWid) {
                    stillIdx = nw;
                    break;
                }
            }
            if (stillIdx !== -1) {
                root.appCycleIndices[ck] = stillIdx;
            } else {
                // lastWid disappeared; locate its successor in prevWindows among surviving newWins
                const appObj = ApplicationService.getAppById(ck);
                const targetId = appObj ? appObj.id.toLowerCase().replace(/\.desktop$/, "") : String(ck).toLowerCase().replace(/\.desktop$/, "");
                const aliases = appObj && appObj.aliases ? appObj.aliases : [targetId];
                const prevAppWins = [];
                let prevLastIdx = -1;
                for (let pw = 0; pw < prevWindows.length; pw++) {
                    const pWin = prevWindows[pw];
                    if (root.matchesAppWindow(pWin, appObj, ck, targetId, aliases)) {
                        if (root.cleanWindowId(pWin.id) === lastWid) {
                            prevLastIdx = prevAppWins.length;
                        }
                        prevAppWins.push(pWin);
                    }
                }
                delete root.appCycleWindowIds[ck];
                if (prevLastIdx !== -1 && prevAppWins.length > 1) {
                    let mappedSuccessorIdx = 0;
                    for (let step = 1; step < prevAppWins.length; step++) {
                        const candClean = root.cleanWindowId(prevAppWins[(prevLastIdx + step) % prevAppWins.length].id);
                        let foundNewIdx = -1;
                        for (let nw = 0; nw < newWins.length; nw++) {
                            if (root.cleanWindowId(newWins[nw].id) === candClean) {
                                foundNewIdx = nw;
                                break;
                            }
                        }
                        if (foundNewIdx !== -1) {
                            mappedSuccessorIdx = foundNewIdx;
                            break;
                        }
                    }
                    root.appCycleIndices[ck] = mappedSuccessorIdx;
                }
            }
        }

        root.windowsUpdated();
    }

    function matchesAppWindow(w, app, appId, targetId, aliases) {
        if (!w) return false;
        if (w.app && app) {
            const wCanon = (w.app.id || "").toLowerCase().replace(/\.desktop$/, "");
            return wCanon.length > 0 && wCanon === targetId;
        }
        if (w.app && !app) {
            return false;
        }
        const wAppId = (w.appId || "").toLowerCase().replace(/\.desktop$/, "");
        const wIcon = (w.rawIcon || w.icon || "").toLowerCase().replace(/\.desktop$/, "");
        const wDesktop = (w.desktopFile || "").toLowerCase().replace(/\.desktop$/, "");
        const wClass = (w.resourceClass || "").toLowerCase().replace(/\.desktop$/, "");
        const wResName = (w.resourceName || "").toLowerCase().replace(/\.desktop$/, "");
        if (wAppId === targetId || w.appId === (app ? app.id : appId)) return true;
        if (wDesktop.length > 0 && (wDesktop === targetId || aliases.indexOf(wDesktop) !== -1)) return true;
        if (wClass.length > 0 && (wClass === targetId || aliases.indexOf(wClass) !== -1)) return true;
        if (wResName.length > 0 && (wResName === targetId || aliases.indexOf(wResName) !== -1)) return true;
        if (aliases.indexOf(wAppId) !== -1) return true;
        if (!wDesktop && !wClass && !wResName && wIcon.length > 0 && wIcon !== "application-x-executable" && aliases.indexOf(wIcon) !== -1) return true;
        return false;
    }

    function isAppRunning(appId) {
        if (!appId || !root.windows || root.windows.length === 0) return false;
        const app = ApplicationService.getAppById(appId);
        const targetId = app ? app.id.toLowerCase().replace(/\.desktop$/, "") : String(appId).toLowerCase().replace(/\.desktop$/, "");
        const aliases = app && app.aliases ? app.aliases : [targetId];

        for (let i = 0; i < root.windows.length; i++) {
            if (matchesAppWindow(root.windows[i], app, appId, targetId, aliases)) {
                return true;
            }
        }
        return false;
    }

    function getWindowsForApp(appId) {
        if (!appId || !root.windows || root.windows.length === 0) return [];
        const app = ApplicationService.getAppById(appId);
        const targetId = app ? app.id.toLowerCase().replace(/\.desktop$/, "") : String(appId).toLowerCase().replace(/\.desktop$/, "");
        const aliases = app && app.aliases ? app.aliases : [targetId];
        const result = [];

        for (let i = 0; i < root.windows.length; i++) {
            const w = root.windows[i];
            if (matchesAppWindow(w, app, appId, targetId, aliases)) {
                result.push(w);
            }
        }
        return result;
    }

    function cleanWindowId(wid) {
        if (!wid) return "";
        return String(wid).replace(/^0_/, "").replace(/[{}]/g, "").toLowerCase();
    }

    function isValidWindowUuid(wid) {
        const clean = cleanWindowId(wid);
        return clean.length > 0 && /^[0-9a-f-]+$/.test(clean);
    }

    property var outputsOverride: null
    property var desktopsOverride: null
    property var windowOutputs: ({})
    property var windowStates: ({})
    property int windowStateRevision: 0
    property var lastExecutedAction: null

    onOutputsOverrideChanged: {
        root.windowStateRevision += 1;
    }
    onDesktopsOverrideChanged: {
        root.windowStateRevision += 1;
    }

    readonly property bool isLiveKWinSession: KWinService.isKWin && root.outputsOverride === null && root.desktopsOverride === null

    readonly property var availableOutputs: {
        if (root.outputsOverride !== null && Array.isArray(root.outputsOverride)) {
            const custom = [];
            for (let i = 0; i < root.outputsOverride.length; i++) {
                const name = String(root.outputsOverride[i] || "").trim();
                if (name.length > 0 && /^[a-zA-Z0-9._-]+$/.test(name) && custom.indexOf(name) === -1) {
                    custom.push(name);
                }
            }
            return custom;
        }
        const screens = ScreenGuard.validScreens(Quickshell.screens);
        const res = [];
        for (let i = 0; i < screens.length; i++) {
            const name = ScreenGuard.safeScreenName(screens[i], screens);
            if (name.length > 0 && /^[a-zA-Z0-9._-]+$/.test(name) && res.indexOf(name) === -1) {
                res.push(name);
            }
        }
        return res;
    }

    readonly property var availableDesktops: {
        if (root.desktopsOverride !== null && Array.isArray(root.desktopsOverride)) {
            const custom = [];
            const seen = {};
            for (let i = 0; i < root.desktopsOverride.length; i++) {
                const entry = root.desktopsOverride[i];
                const id = (typeof entry === "object" && entry !== null)
                    ? String(entry.id || "").trim()
                    : String(entry || "").trim();
                const name = (typeof entry === "object" && entry !== null && entry.name)
                    ? String(entry.name).trim()
                    : ("Desktop " + (i + 1));
                const idx = (typeof entry === "object" && entry !== null && entry.index !== undefined)
                    ? Number(entry.index)
                    : i;
                if (id.length > 0 && /^[a-zA-Z0-9._-]+$/.test(id) && !seen[id]) {
                    seen[id] = true;
                    custom.push({ id: id, name: name, index: idx });
                }
            }
            return custom;
        }
        const kdesks = KWinService.desktops || [];
        const res = [];
        const seenK = {};
        for (let i = 0; i < kdesks.length; i++) {
            const d = kdesks[i];
            const id = (d && d.id) ? String(d.id).trim() : "";
            const name = (d && d.name) ? String(d.name).trim() : ("Desktop " + (i + 1));
            const idx = (d && d.index !== undefined) ? Number(d.index) : i;
            if (id.length > 0 && /^[a-zA-Z0-9._-]+$/.test(id) && !seenK[id]) {
                seenK[id] = true;
                res.push({ id: id, name: name, index: idx });
            }
        }
        return res;
    }

    function parseWindowOutputsJson(jsonText) {
        if (!jsonText) return false;
        try {
            const parsed = JSON.parse(String(jsonText).trim());
            if (Array.isArray(parsed)) {
                const hasAnyOutput = parsed.some(item => item && item.output !== undefined);
                const nextOuts = hasAnyOutput ? {} : Object.assign({}, root.windowOutputs || {});
                const nextStates = Object.assign({}, root.windowStates || {});
                for (let i = 0; i < parsed.length; i++) {
                    const item = parsed[i];
                    if (!item || !item.id) continue;
                    const clean = root.cleanWindowId(item.id);
                    if (!clean || !root.isValidWindowUuid(clean)) continue;
                    if (root.windows && root.windows.length > 0 && !root.findWindowById(clean)) {
                        continue;
                    }
                    if (item.output !== undefined) {
                        const outStr = String(item.output || "").trim();
                        if (outStr.length > 0) {
                            nextOuts[clean] = outStr;
                        } else {
                            delete nextOuts[clean];
                        }
                    }
                    const prev = nextStates[clean] || {};
                    const st = {
                        minimized: item.minimized !== undefined ? Boolean(item.minimized) : (prev.minimized !== undefined ? Boolean(prev.minimized) : false),
                        minimizable: item.minimizable !== undefined ? Boolean(item.minimizable) : (prev.minimizable !== undefined ? Boolean(prev.minimizable) : true),
                        maximized: item.maximized !== undefined
                            ? Boolean(item.maximized)
                            : (item.maximizeMode !== undefined
                                ? ((Number(item.maximizeMode) & 3) === 3)
                                : (prev.maximized !== undefined ? Boolean(prev.maximized) : false)),
                        maximizeMode: item.maximizeMode !== undefined
                            ? Number(item.maximizeMode)
                            : (item.maximized !== undefined
                                ? (item.maximized ? 3 : 0)
                                : (prev.maximizeMode !== undefined ? Number(prev.maximizeMode) : 0)),
                        maximizable: item.maximizable !== undefined ? Boolean(item.maximizable) : (prev.maximizable !== undefined ? Boolean(prev.maximizable) : true),
                        fullScreen: item.fullScreen !== undefined ? Boolean(item.fullScreen) : (prev.fullScreen !== undefined ? Boolean(prev.fullScreen) : false),
                        fullScreenable: item.fullScreenable !== undefined ? Boolean(item.fullScreenable) : (prev.fullScreenable !== undefined ? Boolean(prev.fullScreenable) : true),
                        keepAbove: item.keepAbove !== undefined ? Boolean(item.keepAbove) : (prev.keepAbove !== undefined ? Boolean(prev.keepAbove) : false),
                        keepAboveable: item.keepAboveable !== undefined ? Boolean(item.keepAboveable) : (prev.keepAboveable !== undefined ? Boolean(prev.keepAboveable) : true),
                        closeable: item.closeable !== undefined ? Boolean(item.closeable) : (prev.closeable !== undefined ? Boolean(prev.closeable) : true),
                        moveable: item.moveable !== undefined ? Boolean(item.moveable) : (prev.moveable !== undefined ? Boolean(prev.moveable) : true),
                        moveableAcrossScreens: item.moveableAcrossScreens !== undefined ? Boolean(item.moveableAcrossScreens) : (prev.moveableAcrossScreens !== undefined ? Boolean(prev.moveableAcrossScreens) : true),
                        onAllDesktops: item.onAllDesktops !== undefined ? Boolean(item.onAllDesktops) : (prev.onAllDesktops !== undefined ? Boolean(prev.onAllDesktops) : false),
                        desktops: Array.isArray(item.desktops)
                            ? item.desktops.map(d => String(d || "").trim()).filter(d => d.length > 0 && /^[a-zA-Z0-9._-]+$/.test(d))
                            : (Array.isArray(prev.desktops) ? prev.desktops.slice() : []),
                        x: item.x !== undefined ? Number(item.x) : (prev.x !== undefined ? Number(prev.x) : 0),
                        y: item.y !== undefined ? Number(item.y) : (prev.y !== undefined ? Number(prev.y) : 0),
                        width: item.width !== undefined ? Number(item.width) : (prev.width !== undefined ? Number(prev.width) : 0),
                        height: item.height !== undefined ? Number(item.height) : (prev.height !== undefined ? Number(prev.height) : 0)
                    };
                    nextStates[clean] = st;
                }
                root.windowOutputs = nextOuts;
                root.windowStates = nextStates;
                root.windowStateRevision += 1;
                return true;
            }
        } catch (e) {
            Log.warn("WindowService", "Failed to parse window outputs: " + e);
        }
        return false;
    }

    function parseWindowStatesJson(jsonText) {
        return root.parseWindowOutputsJson(jsonText);
    }

    Process {
        id: outputsSyncProc
        property string buf: ""
        command: [
            "kdotool", "kwinscript", "--inline",
            "const wins = workspace.windowList().filter(w => w.normalWindow && !w.deleted).map(w => ({ id: w.internalId.toString(), output: w.output ? w.output.name : '', minimized: !!w.minimized, minimizable: w.minimizable !== false, maximized: ((w.maximizeMode & 3) === 3), maximizeMode: Number(w.maximizeMode || 0), maximizable: w.maximizable !== false, fullScreen: !!w.fullScreen, fullScreenable: w.fullScreenable !== false, keepAbove: !!w.keepAbove, keepAboveable: !w.specialWindow, closeable: w.closeable !== false, moveable: w.moveable !== false, moveableAcrossScreens: w.moveableAcrossScreens !== false, onAllDesktops: !!w.onAllDesktops, desktops: (w.desktops || []).map(d => d.id ? d.id.toString() : ''), x: Math.round(w.x || 0), y: Math.round(w.y || 0), width: Math.round(w.width || 0), height: Math.round(w.height || 0) })); output_result(JSON.stringify(wins));"
        ]
        stdout: SplitParser {
            onRead: data => { outputsSyncProc.buf += data; }
        }
        onExited: exitCode => {
            // Ignore a snapshot that completed while the event bridge took
            // over: bridge records are authoritative and must not be raced.
            if (exitCode === 0 && !root.bridgeActive && outputsSyncProc.buf.trim().length > 0) {
                root.parseWindowOutputsJson(outputsSyncProc.buf);
            }
            outputsSyncProc.buf = "";
        }
    }

    function refreshWindowOutputs() {
        if (!root.isLiveKWinSession || root.bridgeActive) return;
        if (!outputsSyncProc.running) {
            outputsSyncProc.buf = "";
            outputsSyncProc.running = true;
        }
    }

    function refreshWindowStates() {
        root.refreshWindowOutputs();
    }

    // ---- KWin event bridge (authoritative state when healthy) ----
    // Loaded for every live KWin session: besides Intellihide it now also
    // feeds window activation and active-output events, which the dock and
    // popups consume regardless of the Intellihide setting (decoupled
    // 2026-12-06; see docs/development/KWIN_EVENT_DRIVEN_2026-12-06.md). If
    // the compiled plugin is missing or its Qt/ABI does not match, the
    // Loader stays in error state and the snapshot-based sync path above
    // remains the authoritative writer (graceful degradation, all fallback
    // polls unchanged).
    Loader {
        id: bridgeLoader
        active: root.isLiveKWinSession
        // Load BridgeHost.qml via an explicit local file:// URL so Quickshell's
        // qs:@/ URL interceptor passes it and its sibling qmldir through
        // directly; Qt only loads dynamic QML plugins (.so) from local paths.
        source: Qt.resolvedUrl(BridgeRecords.resolveBridgeHostUrl(Quickshell.shellDir))
        onLoaded: {
            if (!item.enable(Quickshell.shellDir + "/services/kwin/scripts/kwin-event-bridge.js")) {
                Log.warn("WindowService", "KWin event bridge failed to start; keeping snapshot sync");
            }
        }
        onStatusChanged: {
            if (status === Loader.Error) {
                Log.warn("WindowService", "KWin event bridge plugin unavailable; keeping snapshot sync");
            }
        }
    }

    Connections {
        target: bridgeLoader.item
        function onBatchReceived(jsonArray) {
            root.handleBridgeBatch(jsonArray);
        }
        function onDesynchronized(reason) {
            Log.warn("WindowService", "KWin event bridge desynchronized: " + reason);
            // Cached state is stale until the bridge's next snapshot arrives.
            root.windowStates = {};
            root.windowOutputs = {};
            root.windowStateRevision += 1;
            // The snapshot layer is invalidated too (AB-003 K3): until a fresh
            // generation's snapshot arrives, the bridge is not authoritative
            // and every fallback poll must be live again.
            root.bridgeSnapshotSeen = false;
            // A desync (generation/sequence/overflow/KWin owner loss) means
            // the event stream is broken until the reload delivers a fresh
            // snapshot: unprove every event-derived capability now so the
            // fallback polls return immediately instead of trusting proofs
            // from the dead stream. The next snapshot/handshake re-proves.
            root.bridgeActiveEvents = false;
            root.bridgeOutputEvents = false;
            root.pendingBridgeActiveRaw = "";
            KWinService.externalEventsActive = false;
            KWinService.externalOutputEvents = false;
        }
    }

    // ---- Layered bridge readiness (AB-003 K3) ----
    // Four different things used to be collapsed into one flag. They are
    // separate properties now, because only the last one may suppress polls:
    //   1. bridgeTransportActive — the plugin element exists, registered its
    //      private bus endpoint and sees an org.kde.KWin owner. Transport
    //      health says NOTHING about whether the KWin script loaded or whether
    //      any record ever arrived (K5's silent-successful-load state lives
    //      exactly here).
    //   2. bridgeScriptLoaded — the plugin's own report that KWin accepted
    //      loadScript+run for the current generation.
    //   3. bridgeSnapshotSeen — a validated current-generation snapshot
    //      actually arrived end-to-end (arrival-proven, same doctrine as the
    //      event capabilities below).
    //   4. bridgeActiveEvents / bridgeOutputEvents — per-capability arrival
    //      proofs for the standalone "active"/"output" record types.
    readonly property bool bridgeTransportActive: bridgeLoader.item !== null
        && bridgeLoader.item.active && bridgeLoader.item.connected

    // Diagnostic layer: `=== true` so a plugin built before this property
    // existed (undefined) reads "not reported" instead of throwing, and so a
    // stream that demonstrably delivers records is never gated on a plugin
    // that cannot report. Snapshot ARRIVAL, not this claim, is the gate.
    readonly property bool bridgeScriptLoaded: bridgeLoader.item !== null
        && bridgeLoader.item.scriptLoaded === true

    // Arrival-proven snapshot for the current transport session. Set only from
    // a snapshot payload that the plugin validated (sender + generation +
    // sequence) AND that BridgeRecords actually applied — a snapshot the merge
    // layer rejects proves nothing; cleared on desync, transport loss and
    // teardown. The plugin is told about the applied snapshot through
    // noteSnapshotApplied(), so both sides of the bridge agree.
    property bool bridgeSnapshotSeen: false

    // The bridge is authoritative for windowStates/windowOutputs ONLY while the
    // transport is up AND a current-generation snapshot has arrived. Anything
    // else (bridge off, plugin failed to load, KWin gone, script load failing,
    // script loaded but silently delivering nothing) keeps the snapshot-based
    // fallback polls running.
    readonly property bool bridgeActive: root.bridgeTransportActive
        && root.bridgeSnapshotSeen

    // Transport loss (Loader item gone, start() failure, KWin owner lost) also
    // invalidates the snapshot layer, so a transport return has to re-prove
    // arrival before any poll is suppressed again. This handler is bound to the
    // transport layer rather than to bridgeActive on purpose: clearing
    // bridgeSnapshotSeen flips bridgeActive, so keying off bridgeActive here
    // would make the invalidation path depend on the flag it is clearing.
    onBridgeTransportActiveChanged: {
        if (!root.bridgeTransportActive) {
            root.bridgeSnapshotSeen = false;
        }
    }

    // Proven native event capabilities. Suppression follows ARRIVAL, not the
    // snapshot's claim: the flag turns true only when a genuine "active"/
    // "output" record made it through the compiled plugin end-to-end (the
    // script's post-load handshake sends one right after each snapshot).
    // A plugin built before this extension never receives the record types
    // at all (the script template gates them behind the plugin's
    // __PLUGIN_PROTOCOL__ substitution), so its polls keep the original
    // cadence. Every fresh snapshot (a new script generation) unproves both
    // flags until its handshake arrives, and a desync or bridge drop
    // unproves them immediately; false keeps the original poll cadence.
    property bool bridgeActiveEvents: false
    property bool bridgeOutputEvents: false

    onBridgeActiveChanged: {
        if (!root.bridgeActive) {
            // Bridge stopped (config toggle, plugin failure, KWin restart):
            // every event-derived capability is unproven again — all
            // fallback polls return to their original cadence until fresh
            // records re-prove them (arrival-based, never availability).
            root.bridgeActiveEvents = false;
            root.bridgeOutputEvents = false;
            root.pendingBridgeActiveRaw = "";
            KWinService.externalEventsActive = false;
            KWinService.externalOutputEvents = false;
            if (root.isLiveKWinSession) {
                // Repopulate window state through the snapshot path.
                root.refreshWindowOutputs();
            }
        }
    }

    // Never gated on bridgeActive/bridgeSnapshotSeen: the batch that PROVES
    // readiness has to be applied before the flag it sets exists (AB-003 K3 —
    // gating record application on the readiness it produces would deadlock the
    // snapshot layer). Records are validated in the plugin, not here.
    function handleBridgeBatch(jsonArray) {
        let payloads;
        try {
            payloads = JSON.parse(jsonArray);
        } catch (e) {
            Log.warn("WindowService", "Failed to parse bridge batch: " + e);
            return;
        }
        if (!Array.isArray(payloads)) return;
        const res = BridgeRecords.applyBatch(root.windowStates, root.windowOutputs, payloads);
        if (!res.ok) return;
        // Membership must be evaluated against the pre-batch state before
        // the maps are replaced below.
        const membership = BridgeRecords.membershipChanged(root.windowStates, payloads);
        root.windowStates = res.states;
        root.windowOutputs = res.outputs;
        if (res.changed) {
            root.windowStateRevision += 1;
        }
        if (res.desktopId) {
            KWinService.applyExternalDesktop(res.desktopId);
        }
        // Desktop polling reduction is arrival-proven too (not bridge
        // availability): a snapshot means the resident script actually
        // loaded and delivered end-to-end, and a desktop record is a live
        // v1 event. Either grants the widened reconciliation cadence; a
        // desync, bridge drop or a stream that never delivers keeps the
        // original 3 s poll.
        if (res.hasSnapshot || res.desktopId) {
            KWinService.externalEventsActive = true;
        }
        // Readiness transition (AB-003 remediation R2). The rule lives in the
        // pure merge module (BridgeRecords.nextReadiness) so it is testable
        // instead of being re-derived from this file, and it grants proofs only
        // from what the merge layer ACTUALLY applied:
        //   - a rejected snapshot payload (malformed windows array, or one bad
        //     window record — snapshots apply atomically) establishes no
        //     authority and cancels no recovery;
        //   - a fresh snapshot drops the previous generation's proofs first;
        //   - a standalone active/output record grants its capability only
        //     inside a snapshot-proven stream, so no fallback poll (including
        //     KWinService's 3 s active-output poll) is ever suppressed by a
        //     record that arrived before any applied snapshot.
        const next = BridgeRecords.nextReadiness(
            {
                snapshotSeen: root.bridgeSnapshotSeen,
                activeEvents: root.bridgeActiveEvents,
                outputEvents: root.bridgeOutputEvents
            },
            res);
        root.bridgeSnapshotSeen = next.snapshotSeen;
        root.bridgeActiveEvents = next.activeEvents;
        root.bridgeOutputEvents = next.outputEvents;
        KWinService.externalOutputEvents = next.outputEvents;
        if (res.hasSnapshot && bridgeLoader.item !== null
            && typeof bridgeLoader.item.noteSnapshotApplied === "function") {
            // Consumer proof for the plugin's retry machine: only an APPLIED
            // snapshot cancels its arrival deadline, so an unusable one keeps
            // recovery armed. The typeof guard keeps plugin binaries that
            // predate the method working (calling undefined would throw).
            bridgeLoader.item.noteSnapshotApplied();
        }
        // Active window: the bridge record is KWin's own activation event.
        // Apply the same validation path as kdotool text output (never
        // optimistic) and mirror the raw id to KWinService for the popup
        // contract. null = no active-window payload in this batch. When the
        // activated window is not in the dock model yet (membership
        // discovery lags by one debounced scanner pass), keep it pending
        // instead of dropping it — parseWindowsOutput() re-applies it as
        // soon as the scanner learns the window.
        if (res.activeId !== null) {
            root.handleActiveWindowOutput(res.activeId);
            KWinService.applyExternalActiveWindow(res.activeIdRaw);
            if (res.activeId !== "" && root.activeWindowId !== res.activeId) {
                root.pendingBridgeActiveRaw = res.activeIdRaw;
            } else {
                root.pendingBridgeActiveRaw = "";
            }
        }
        if (res.outputName !== null && res.outputName !== "") {
            KWinService.applyExternalOutput(res.outputName);
        }
        if (membership) {
            // Window open/close per bridge event: refresh the window list
            // (titles/app resolution) and the active window promptly, but
            // debounced (see bridgeMembershipTimer).
            bridgeMembershipTimer.restart();
        }
    }

    // ---- DOCK-008: Meta+1..9 pinned dock application shortcuts ----
    // KWin is the only Wayland component that can own global shortcuts, so
    // a small resident KWin script (services/kwin/scripts/kwin-meta-shortcuts.js)
    // registers Meta+1..9 and activates or cycles the Nth PINNED dock
    // application's windows natively inside KWin. The pinned match keys are
    // derived here (same alias rules as the dock's running indicators, via
    // ApplicationService) and embedded into the script whenever it is
    // (re)loaded; reloads are debounced. Lifecycle mirrors the KWin event
    // bridge: orphan cleanup on load (stable plugin name), unload on disable
    // and on shell shutdown.
    readonly property string metaShortcutsPluginName: "quickshell-dock-meta-shortcuts"
    property string metaShortcutsLoadedJson: ""
    property bool metaShortcutsLoadInFlight: false
    property int metaShortcutsFailedLoads: 0

    readonly property bool metaShortcutsEnabled: root.isLiveKWinSession
        && ConfigService.dockEnabled && ConfigService.dockMetaShortcuts

    // Pinned match keys as JSON, recomputed when the pinned list or the
    // application metadata changes. Pure generation lives in MetaShortcuts.js.
    readonly property string metaShortcutsTargetJson: {
        void(ConfigService.dockPinned);
        void(ApplicationService.applications);
        return MetaShortcuts.buildPinnedJson(ConfigService.dockPinned,
            function (rawId) { return ApplicationService.getAppById(rawId); });
    }

    // Debounce only (repeat: false): pinned-list edits (drag reorder, pin/
    // unpin) and config toggles coalesce into a single script reload. Never
    // a polling timer.
    Timer {
        id: metaShortcutsDebounce
        interval: 600
        repeat: false
        onTriggered: root.syncMetaShortcuts()
    }

    // Bounded health check (P1-5): KWin does not keep transiently loaded
    // scripts across a restart, which would silently kill Meta+1..9 until
    // the pinned list changed. While the feature is enabled AND a load has
    // succeeded, ask KWin at a slow fixed cadence whether the owned script
    // is still loaded; a definitive "not loaded" answer (KWin reachable,
    // script gone) clears the loaded marker and re-enters the ordinary
    // debounced reload path. An unreachable KWin (restart in progress,
    // qdbus failure) is ignored — the next tick re-checks, so there is no
    // retry storm and no unbounded work while the feature is off.
    Timer {
        id: metaShortcutsHealthTimer
        interval: 5000
        repeat: true
        running: root.metaShortcutsEnabled && root.metaShortcutsLoadedJson !== ""
        onTriggered: {
            if (root.metaShortcutsLoadInFlight || metaShortcutsProc.running) return;
            metaShortcutsProc.mode = "check";
            metaShortcutsProc.json = "";
            metaShortcutsProc.buf = "";
            metaShortcutsProc.command = ["qdbus6", "org.kde.KWin", "/Scripting",
                "org.kde.kwin.Scripting.isScriptLoaded", root.metaShortcutsPluginName];
            metaShortcutsProc.running = true;
        }
    }

    onMetaShortcutsEnabledChanged: {
        root.metaShortcutsFailedLoads = 0;
        metaShortcutsDebounce.restart();
    }
    onMetaShortcutsTargetJsonChanged: {
        root.metaShortcutsFailedLoads = 0;
        if (root.metaShortcutsEnabled) metaShortcutsDebounce.restart();
    }

    Process {
        id: metaShortcutsProc
        property string mode: ""
        property string json: ""
        property string buf: ""
        stdout: SplitParser {
            onRead: data => { metaShortcutsProc.buf += data; }
        }
        onExited: exitCode => {
            const mode = metaShortcutsProc.mode;
            const buf = metaShortcutsProc.buf;
            metaShortcutsProc.buf = "";
            if (mode === "check") {
                // Health check (P1-5): only a definitive "not loaded" answer
                // (exit 0, KWin replied false) triggers a resync. A failed
                // call means KWin is unreachable (e.g. restarting); the next
                // health tick re-checks — never a retry loop.
                if (exitCode === 0 && buf.trim().indexOf("false") !== -1) {
                    Log.info("WindowService", "Meta+1..9 KWin script no longer loaded (KWin restart?); resyncing");
                    root.metaShortcutsLoadedJson = "";
                    root.metaShortcutsFailedLoads = 0;
                    metaShortcutsDebounce.restart();
                }
                return;
            }
            root.metaShortcutsLoadInFlight = false;
            if (mode === "load") {
                if (exitCode === 0) {
                    root.metaShortcutsLoadedJson = metaShortcutsProc.json;
                    root.metaShortcutsFailedLoads = 0;
                } else {
                    root.metaShortcutsLoadedJson = "";
                    Log.warn("WindowService", "Meta+1..9 KWin shortcut script failed to load (exit " + exitCode + ")");
                    // Bounded retry chain (KWin may be momentarily unreachable,
                    // e.g. restarting): never an unbounded polling loop.
                    if (root.metaShortcutsEnabled && root.metaShortcutsFailedLoads < 3) {
                        root.metaShortcutsFailedLoads += 1;
                        metaShortcutsDebounce.restart();
                    }
                }
            }
        }
    }

    function syncMetaShortcuts() {
        if (root.metaShortcutsLoadInFlight || metaShortcutsProc.running) {
            // A load/unload/health-check is still running; retry after it settles.
            metaShortcutsDebounce.restart();
            return;
        }
        const scriptPath = Quickshell.shellDir + "/services/kwin/scripts/kwin-meta-shortcuts.sh";
        const wantLoad = root.metaShortcutsEnabled && root.metaShortcutsTargetJson !== "[]";
        const target = root.metaShortcutsTargetJson;
        if (wantLoad && target !== root.metaShortcutsLoadedJson) {
            root.metaShortcutsLoadInFlight = true;
            metaShortcutsProc.mode = "load";
            metaShortcutsProc.json = target;
            metaShortcutsProc.command = [scriptPath, "load", target, root.metaShortcutsPluginName];
            metaShortcutsProc.running = true;
        } else if (!wantLoad && root.metaShortcutsLoadedJson !== "") {
            // Disabled or nothing pinned anymore: unload the owned script.
            root.metaShortcutsLoadInFlight = true;
            metaShortcutsProc.mode = "unload";
            metaShortcutsProc.json = "";
            metaShortcutsProc.command = [scriptPath, "unload", root.metaShortcutsPluginName];
            metaShortcutsProc.running = true;
        }
    }

    function isValidOutputName(outputName) {
        if (!outputName || typeof outputName !== "string") return false;
        const trimmed = outputName.trim();
        if (!/^[a-zA-Z0-9._-]+$/.test(trimmed)) return false;
        return root.availableOutputs.indexOf(trimmed) !== -1;
    }

    function isValidDesktopTarget(desktopId) {
        if (!desktopId || typeof desktopId !== "string") return false;
        const trimmed = desktopId.trim();
        if (!/^[a-zA-Z0-9._-]+$/.test(trimmed)) return false;
        if (trimmed === "all") return root.availableDesktops.length > 1;
        const desks = root.availableDesktops || [];
        for (let i = 0; i < desks.length; i++) {
            if (desks[i] && desks[i].id === trimmed) return true;
        }
        return false;
    }

    function findWindowById(windowId) {
        const clean = cleanWindowId(windowId);
        if (!clean || !root.windows) return null;
        for (let i = 0; i < root.windows.length; i++) {
            const w = root.windows[i];
            if (w && cleanWindowId(w.id) === clean) {
                return w;
            }
        }
        return null;
    }

    function getWindowState(windowId) {
        void(root.windowStateRevision);
        const win = findWindowById(windowId);
        if (!win) return null;
        const clean = cleanWindowId(win.id);
        const st = (root.windowStates && root.windowStates[clean]) ? root.windowStates[clean] : {};
        return {
            id: win.id,
            cleanId: clean,
            minimized: Boolean(st.minimized),
            minimizable: st.minimizable !== undefined ? Boolean(st.minimizable) : true,
            maximized: Boolean(st.maximized),
            maximizeMode: st.maximizeMode !== undefined ? Number(st.maximizeMode) : (st.maximized ? 3 : 0),
            maximizable: st.maximizable !== undefined ? Boolean(st.maximizable) : true,
            fullScreen: Boolean(st.fullScreen),
            fullScreenable: st.fullScreenable !== undefined ? Boolean(st.fullScreenable) : true,
            keepAbove: Boolean(st.keepAbove),
            keepAboveable: st.keepAboveable !== undefined ? Boolean(st.keepAboveable) : true,
            closeable: st.closeable !== undefined ? Boolean(st.closeable) : true,
            moveable: st.moveable !== undefined ? Boolean(st.moveable) : true,
            moveableAcrossScreens: st.moveableAcrossScreens !== undefined ? Boolean(st.moveableAcrossScreens) : true,
            onAllDesktops: Boolean(st.onAllDesktops),
            desktops: Array.isArray(st.desktops) ? st.desktops.slice() : [],
            output: root.getWindowOutput(win.id),
            x: st.x !== undefined ? Number(st.x) : 0,
            y: st.y !== undefined ? Number(st.y) : 0,
            width: st.width !== undefined ? Number(st.width) : 0,
            height: st.height !== undefined ? Number(st.height) : 0
        };
    }

    function getWindowDesktops(windowId) {
        const st = getWindowState(windowId);
        if (!st) return [];
        if (st.onAllDesktops) return ["all"];
        return st.desktops;
    }

    function canActivateWindow(windowId) {
        void(root.windowStateRevision);
        return isValidWindowUuid(windowId) && findWindowById(windowId) !== null;
    }

    function canCloseWindow(windowId) {
        const st = getWindowState(windowId);
        return st !== null && st.closeable !== false;
    }

    function canMinimizeWindow(windowId) {
        const st = getWindowState(windowId);
        if (!st) return false;
        return st.minimized || st.minimizable !== false;
    }

    function canMaximizeWindow(windowId) {
        const st = getWindowState(windowId);
        return st !== null && st.maximizable !== false;
    }

    function canFullScreenWindow(windowId) {
        const st = getWindowState(windowId);
        return st !== null && st.fullScreenable !== false;
    }

    function canKeepAboveWindow(windowId) {
        const st = getWindowState(windowId);
        return st !== null && st.keepAboveable !== false;
    }

    function getWindowOutput(windowId) {
        void(root.windowStateRevision);
        const clean = cleanWindowId(windowId);
        if (!clean) return "";
        if (root.windowOutputs && root.windowOutputs[clean]) {
            const mapped = root.windowOutputs[clean];
            if (root.availableOutputs.indexOf(mapped) !== -1) {
                return mapped;
            }
        }
        if (root.availableOutputs.length === 1) {
            return root.availableOutputs[0];
        }
        return "";
    }

    function getTargetOutputsForWindow(windowId) {
        const st = getWindowState(windowId);
        if (!st || !st.moveableAcrossScreens) return [];
        const outs = root.availableOutputs || [];
        if (outs.length <= 1) return [];
        const curOut = getWindowOutput(st.id);
        const targets = [];
        for (let i = 0; i < outs.length; i++) {
            if (!curOut || outs[i] !== curOut) {
                targets.push(outs[i]);
            }
        }
        return targets;
    }

    function getTargetDesktopsForWindow(windowId) {
        const st = getWindowState(windowId);
        if (!st) return [];
        const desks = root.availableDesktops || [];
        if (desks.length <= 1) return [];
        const curDesks = st.desktops || [];
        const isSingleDesk = !st.onAllDesktops && curDesks.length === 1;
        const targets = [];
        for (let i = 0; i < desks.length; i++) {
            const d = desks[i];
            if (!d || !d.id) continue;
            if (!isSingleDesk || curDesks[0] !== d.id) {
                targets.push(d);
            }
        }
        return targets;
    }

    function getWindowCapabilities(windowId) {
        const st = getWindowState(windowId);
        if (!st) {
            return {
                valid: false,
                activate: false,
                minimize: false,
                maximize: false,
                fullscreen: false,
                keepAbove: false,
                close: false,
                moveToOutput: false,
                moveToDesktop: false
            };
        }
        return {
            valid: true,
            activate: true,
            minimize: canMinimizeWindow(windowId),
            maximize: canMaximizeWindow(windowId),
            fullscreen: canFullScreenWindow(windowId),
            keepAbove: canKeepAboveWindow(windowId),
            close: canCloseWindow(windowId),
            moveToOutput: getTargetOutputsForWindow(windowId).length > 0,
            moveToDesktop: getTargetDesktopsForWindow(windowId).length > 0
        };
    }


    // ---- Dock window filtering (selectors only; never mutates root.windows) ----
    // mode/screenName default to the configured mode and no specific screen.
    function _filterCtx(mode, screenName, desktopId) {
        void(root.windowStateRevision);
        return {
            mode: mode === undefined ? ConfigService.dockWindowFilter : mode,
            screenName: screenName || "",
            currentDesktopId: desktopId === undefined ? KWinService.currentDesktopId : desktopId,
            states: root.windowStates,
            cleanId: root.cleanWindowId,
            outputOf: root.getWindowOutput
        };
    }

    function getFilteredWindowsForApp(appId, mode, screenName, desktopId) {
        const wins = getWindowsForApp(appId);
        return WindowFilter.filterWindows(wins, _filterCtx(mode, screenName, desktopId));
    }

    // Running app ids that have at least one window visible in the filtered view.
    function getFilteredRunningAppIds(mode, screenName, desktopId) {
        const ids = root.runningAppIds || [];
        if (WindowFilter.normalizeMode(mode === undefined ? ConfigService.dockWindowFilter : mode) === "all") return ids;
        const res = [];
        for (let i = 0; i < ids.length; i++) {
            if (getFilteredWindowsForApp(ids[i], mode, screenName, desktopId).length > 0) res.push(ids[i]);
        }
        return res;
    }

    function getActiveWindowForApp(appId) {
        const wins = getWindowsForApp(appId);
        if (wins.length === 0 || !root.activeWindowId) return null;
        const curActive = root.activeWindowId;
        for (let i = 0; i < wins.length; i++) {
            if (cleanWindowId(wins[i].id) === curActive) {
                return wins[i];
            }
        }
        return null;
    }

    function pickActivation(appId, filtered) {
        return WindowFilter.pickActivation(filtered, getWindowsForApp(appId), root.activeWindowId, cleanWindowId);
    }

    property var appCycleIndices: ({})
    property var appCycleWindowIds: ({})

    function normalizeCycleAppKey(appId) {
        if (!appId) return "";
        const app = ApplicationService.getAppById(appId);
        const raw = (app && app.id) ? String(app.id) : String(appId);
        return raw.trim().toLowerCase().replace(/\.desktop$/, "");
    }

    function activateWindow(windowId) {
        if (!isValidWindowUuid(windowId)) return false;
        const win = findWindowById(windowId);
        if (!win) return false;
        const clean = cleanWindowId(win.id);
        Log.info("WindowService", "Activating window: " + win.id);
        root.activeWindowId = clean;
        if (win.appId) {
            const normKey = normalizeCycleAppKey(win.appId);
            const appWins = getWindowsForApp(win.appId);
            for (let i = 0; i < appWins.length; i++) {
                if (cleanWindowId(appWins[i].id) === clean) {
                    root.appCycleIndices[normKey] = i;
                    root.appCycleWindowIds[normKey] = clean;
                    break;
                }
            }
        }
        root.lastExecutedAction = { action: "activate", windowId: win.id, cleanId: clean };
        if (root.isLiveKWinSession) {
            Quickshell.execDetached(["qdbus6", "org.kde.KWin", "/WindowsRunner", "org.kde.krunner1.Run", win.id, ""]);
            actionReconcileTimer.restart();
        }
        return true;
    }

    function closeWindow(windowId) {
        if (!isValidWindowUuid(windowId)) return false;
        const win = findWindowById(windowId);
        if (!win) return false;
        const st = getWindowState(win.id);
        if (!st || !st.closeable) return false;
        const clean = cleanWindowId(win.id);
        Log.info("WindowService", "Requesting graceful close for window: " + win.id);
        root.lastExecutedAction = { action: "close", windowId: win.id, cleanId: clean };

        // Do NOT optimistically remove the window from local state; wait for KWin enumeration to confirm closure
        if (root.isLiveKWinSession) {
            const scriptPath = Quickshell.shellDir + "/services/kwin/scripts/kwin-window-action.sh";
            Quickshell.execDetached([scriptPath, "close", win.id]);
            actionReconcileTimer.restart();
        }
        return true;
    }

    function setWindowMinimized(windowId, minimized) {
        if (!isValidWindowUuid(windowId)) return false;
        const win = findWindowById(windowId);
        if (!win) return false;
        const st = getWindowState(win.id);
        if (!st) return false;
        const targetMin = (minimized !== undefined) ? Boolean(minimized) : !st.minimized;
        if (st.minimized === targetMin) return false;
        if (targetMin && !st.minimizable) return false;

        const clean = cleanWindowId(win.id);
        const actName = targetMin ? "minimize" : "unminimize";
        Log.info("WindowService", "Requesting " + actName + " for window: " + win.id);
        root.lastExecutedAction = { action: actName, windowId: win.id, cleanId: clean, targetMinimized: targetMin };

        // Do NOT optimistically mutate windowStates; wait for KWin reconciliation to confirm
        if (root.isLiveKWinSession) {
            const scriptPath = Quickshell.shellDir + "/services/kwin/scripts/kwin-window-action.sh";
            Quickshell.execDetached([scriptPath, actName, win.id]);
            actionReconcileTimer.restart();
        }
        return true;
    }

    function toggleMinimizeWindow(windowId) {
        return setWindowMinimized(windowId, undefined);
    }

    function setWindowMaximized(windowId, maximized) {
        if (!isValidWindowUuid(windowId)) return false;
        const win = findWindowById(windowId);
        if (!win) return false;
        const st = getWindowState(win.id);
        if (!st || !st.maximizable) return false;
        const targetMax = (maximized !== undefined) ? Boolean(maximized) : !st.maximized;
        if (st.maximized === targetMax) return false;

        const clean = cleanWindowId(win.id);
        const actName = targetMax ? "maximize" : "unmaximize";
        Log.info("WindowService", "Requesting " + actName + " for window: " + win.id);
        root.lastExecutedAction = { action: actName, windowId: win.id, cleanId: clean, targetMaximized: targetMax };

        // Do NOT optimistically mutate windowStates; wait for KWin reconciliation to confirm
        if (root.isLiveKWinSession) {
            const scriptPath = Quickshell.shellDir + "/services/kwin/scripts/kwin-window-action.sh";
            Quickshell.execDetached([scriptPath, actName, win.id]);
            actionReconcileTimer.restart();
        }
        return true;
    }

    function toggleMaximizeWindow(windowId) {
        return setWindowMaximized(windowId, undefined);
    }

    function setWindowFullScreen(windowId, fullScreen) {
        if (!isValidWindowUuid(windowId)) return false;
        const win = findWindowById(windowId);
        if (!win) return false;
        const st = getWindowState(win.id);
        if (!st || !st.fullScreenable) return false;
        const targetFs = (fullScreen !== undefined) ? Boolean(fullScreen) : !st.fullScreen;
        if (st.fullScreen === targetFs) return false;

        const clean = cleanWindowId(win.id);
        Log.info("WindowService", "Requesting fullscreen=" + targetFs + " for window: " + win.id);
        root.lastExecutedAction = { action: "fullscreen", windowId: win.id, cleanId: clean, targetFullScreen: targetFs };

        // Do NOT optimistically mutate windowStates; wait for KWin reconciliation to confirm
        if (root.isLiveKWinSession) {
            const scriptPath = Quickshell.shellDir + "/services/kwin/scripts/kwin-window-action.sh";
            Quickshell.execDetached([scriptPath, "fullscreen", win.id, targetFs ? "true" : "false"]);
            actionReconcileTimer.restart();
        }
        return true;
    }

    function toggleFullScreenWindow(windowId) {
        return setWindowFullScreen(windowId, undefined);
    }

    function setWindowKeepAbove(windowId, keepAbove) {
        if (!isValidWindowUuid(windowId)) return false;
        const win = findWindowById(windowId);
        if (!win) return false;
        const st = getWindowState(win.id);
        if (!st || !st.keepAboveable) return false;
        const targetKa = (keepAbove !== undefined) ? Boolean(keepAbove) : !st.keepAbove;
        if (st.keepAbove === targetKa) return false;

        const clean = cleanWindowId(win.id);
        Log.info("WindowService", "Requesting keepAbove=" + targetKa + " for window: " + win.id);
        root.lastExecutedAction = { action: "keep-above", windowId: win.id, cleanId: clean, targetKeepAbove: targetKa };

        // Do NOT optimistically mutate windowStates; wait for KWin reconciliation to confirm
        if (root.isLiveKWinSession) {
            const scriptPath = Quickshell.shellDir + "/services/kwin/scripts/kwin-window-action.sh";
            Quickshell.execDetached([scriptPath, "keep-above", win.id, targetKa ? "true" : "false"]);
            actionReconcileTimer.restart();
        }
        return true;
    }

    function toggleKeepAboveWindow(windowId) {
        return setWindowKeepAbove(windowId, undefined);
    }

    function moveWindowToOutput(windowId, outputName) {
        if (!isValidWindowUuid(windowId)) return false;
        const win = findWindowById(windowId);
        if (!win) return false;
        const st = getWindowState(win.id);
        if (!st || !st.moveableAcrossScreens) return false;
        const outs = root.availableOutputs || [];
        if (outs.length <= 1) return false;
        if (!isValidOutputName(outputName)) return false;
        const targetOut = outputName.trim();
        const curOut = getWindowOutput(win.id);
        if (curOut && curOut === targetOut) return false;

        const clean = cleanWindowId(win.id);
        Log.info("WindowService", "Requesting move for window " + win.id + " to output " + targetOut);
        root.lastExecutedAction = { action: "move-output", windowId: win.id, cleanId: clean, outputName: targetOut };

        // Do NOT optimistically update windowOutputs; wait for actual KWin output sync to confirm movement
        if (root.isLiveKWinSession) {
            const scriptPath = Quickshell.shellDir + "/services/kwin/scripts/kwin-window-action.sh";
            Quickshell.execDetached([scriptPath, "move-output", win.id, targetOut]);
            actionReconcileTimer.restart();
        }
        return true;
    }

    function moveWindowToDesktop(windowId, desktopId) {
        if (!isValidWindowUuid(windowId)) return false;
        const win = findWindowById(windowId);
        if (!win) return false;
        const st = getWindowState(win.id);
        if (!st) return false;
        const desks = root.availableDesktops || [];
        if (desks.length <= 1) return false;
        if (!isValidDesktopTarget(desktopId)) return false;
        const targetDesk = desktopId.trim();
        if (targetDesk === "all") {
            if (st.onAllDesktops) return false;
        } else {
            if (!st.onAllDesktops && st.desktops.length === 1 && st.desktops[0] === targetDesk) {
                return false;
            }
        }

        const clean = cleanWindowId(win.id);
        Log.info("WindowService", "Requesting move for window " + win.id + " to desktop " + targetDesk);
        root.lastExecutedAction = { action: "move-desktop", windowId: win.id, cleanId: clean, desktopId: targetDesk };

        // Do NOT optimistically update windowStates; wait for KWin reconciliation to confirm desktop change
        if (root.isLiveKWinSession) {
            const scriptPath = Quickshell.shellDir + "/services/kwin/scripts/kwin-window-action.sh";
            Quickshell.execDetached([scriptPath, "move-desktop", win.id, targetDesk]);
            actionReconcileTimer.restart();
        }
        return true;
    }

    function toggleWindow(windowId) {
        if (!isValidWindowUuid(windowId)) return false;
        const win = findWindowById(windowId);
        if (!win) return false;
        Log.info("WindowService", "Toggling window: " + win.id);
        const clean = cleanWindowId(win.id);
        if (root.activeWindowId === clean) {
            root.activeWindowId = "";
        } else {
            root.activeWindowId = clean;
        }
        root.lastExecutedAction = { action: "toggle", windowId: win.id, cleanId: clean };
        if (root.isLiveKWinSession) {
            const scriptPath = Quickshell.shellDir + "/services/kwin/scripts/kwin-toggle-window.sh";
            Quickshell.execDetached([scriptPath, win.id]);
            actionReconcileTimer.restart();
        }
        return true;
    }

    function activateApp(appId) {
        const wins = getWindowsForApp(appId);
        if (wins.length === 1) {
            toggleWindow(wins[0].id);
        } else if (wins.length > 1) {
            cycleAppWindows(appId);
        } else {
            ApplicationService.launchAppId(appId);
        }
    }

    function cycleAppWindows(appId, reverse, screenName) {
        if (!appId) return false;
        const normAppId = normalizeCycleAppKey(appId);
        const wins = getFilteredWindowsForApp(appId, undefined, screenName);
        if (wins.length === 0) {
            if (normAppId) {
                delete root.appCycleIndices[normAppId];
                delete root.appCycleWindowIds[normAppId];
            }
            return false;
        }
        if (wins.length === 1) {
            if (normAppId) {
                root.appCycleIndices[normAppId] = 0;
                root.appCycleWindowIds[normAppId] = cleanWindowId(wins[0].id);
            }
            // Nothing to cycle with a single eligible window: avoid redundant
            // activation IPC and log spam on wheel scroll.
            return false;
        }

        const isReverse = (reverse === true || reverse === -1 ||
                           reverse === "reverse" || reverse === "backward" ||
                           reverse === "prev" || reverse === "previous");
        const step = isReverse ? -1 : 1;

        let activeIdx = -1;
        if (root.activeWindowId) {
            for (let i = 0; i < wins.length; i++) {
                if (cleanWindowId(wins[i].id) === root.activeWindowId) {
                    activeIdx = i;
                    break;
                }
            }
        }

        let targetIdx = 0;
        if (activeIdx !== -1) {
            targetIdx = (activeIdx + step + wins.length) % wins.length;
        } else {
            const lastWid = root.appCycleWindowIds[normAppId] || "";
            let lastWidIdx = -1;
            if (lastWid) {
                for (let i = 0; i < wins.length; i++) {
                    if (cleanWindowId(wins[i].id) === lastWid) {
                        lastWidIdx = i;
                        break;
                    }
                }
            }

            if (lastWidIdx !== -1) {
                targetIdx = (lastWidIdx + step + wins.length) % wins.length;
            } else if (root.appCycleIndices[normAppId] !== undefined) {
                const rawIdx = Number(root.appCycleIndices[normAppId]);
                if (Number.isFinite(rawIdx)) {
                    const clamped = ((Math.trunc(rawIdx) % wins.length) + wins.length) % wins.length;
                    targetIdx = isReverse
                        ? ((clamped - 1 + wins.length) % wins.length)
                        : clamped;
                } else {
                    targetIdx = isReverse ? (wins.length - 1) : 0;
                }
            } else {
                targetIdx = isReverse ? (wins.length - 1) : 0;
            }
        }

        const targetWin = wins[targetIdx];
        if (!targetWin) return false;

        root.appCycleIndices[normAppId] = targetIdx;
        root.appCycleWindowIds[normAppId] = cleanWindowId(targetWin.id);

        return activateWindow(targetWin.id);
    }

    Component.onCompleted: {
        refreshWindows();
        refreshActiveWindow();
        refreshWindowOutputs();
        if (root.metaShortcutsEnabled) metaShortcutsDebounce.restart();
    }

    // Shell shutdown: detach the unload so the resident KWin script (and its
    // Meta+1..9 registrations) does not outlive the shell that owns it.
    Component.onDestruction: {
        if (root.metaShortcutsLoadedJson !== "") {
            const scriptPath = Quickshell.shellDir + "/services/kwin/scripts/kwin-meta-shortcuts.sh";
            Quickshell.execDetached([scriptPath, "unload", root.metaShortcutsPluginName]);
        }
    }
}
