pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "../core/Log.js" as Log
import "BrightnessPolicy.js" as BrightnessPolicy

Singleton {
    id: root

    property real brightness: 1.0
    property int percentage: Math.round(brightness * 100)
    property var displays: []
    onDisplaysChanged: root._syncDisplayIds(root.displays)
    // Ordered stable dbusName list for Repeaters: only mutates on display
    // discovery/hotplug so brightness updates never destroy/recreate Sliders
    // mid-drag.
    property var displayIds: []
    property var controlledDisplay: null
    property string controlledDisplayName: controlledDisplay ? (controlledDisplay.label || controlledDisplay.dbusName) : ""
    property var lastChangedDisplay: null
    property var lastSentActions: ({})

    property bool controllable: controlledDisplay !== null && controlledDisplay.controllable !== false && controlledDisplay.maxBrightness > 0
    property bool sysfsReadable: false
    property bool supported: controllable || sysfsReadable
    property bool isReadOnly: sysfsReadable && !controllable

    signal osdPulse()

    function _syncDisplayIds(list) {
        const nextIds = BrightnessPolicy.extractDisplayIds(list);
        if (!BrightnessPolicy.sameDisplayIds(root.displayIds, nextIds)) {
            root.displayIds = nextIds;
        }
    }

    // Strict per-display lookup for QML delegates. Passing BrightnessService.displays
    // as the second argument makes QML's binding engine re-evaluate reactively
    // when displays updates immutably, while keeping the delegate identity stable.
    function displayForName(dbusName, displaysSnapshot) {
        const list = (displaysSnapshot !== undefined && displaysSnapshot !== null) ? displaysSnapshot : root.displays;
        return BrightnessPolicy.findDisplay(list, dbusName);
    }

    function isDisplayControllable(disp) {
        return BrightnessPolicy.isDisplayControllable(disp);
    }

    function displayRatio(disp) {
        return BrightnessPolicy.displayRatio(disp);
    }

    // 1. Discover all displays and their exact properties from KDE ScreenBrightness
    Process {
        id: displayDiscoverer
        command: ["python3", Qt.resolvedUrl("discover_displays.py").toString().replace(/^file:\/\//, "")]
        running: true
        property string buf: ""
        stdout: SplitParser {
            onRead: data => { displayDiscoverer.buf += data; }
        }
        onExited: exitCode => {
            if (exitCode === 0 && displayDiscoverer.buf.trim().length > 0) {
                try {
                    const parsed = JSON.parse(displayDiscoverer.buf.trim());
                    const normalized = BrightnessPolicy.normalizeDisplays(parsed);
                    if (normalized.length > 0) {
                        root.displays = normalized;
                        root._syncDisplayIds(normalized);
                        root.selectControlledDisplay();
                        const summary = normalized.map(d => d.dbusName + "(" + (d.isInternal ? "internal" : "external") + "," + d.brightness + "/" + d.maxBrightness + ")").join(", ");
                        Log.info("BrightnessService", "Discovered " + normalized.length + " displays [" + summary + "]: controlled=" + (root.controlledDisplay ? root.controlledDisplay.dbusName : "none"));
                        displayDiscoverer.buf = "";
                        return;
                    }
                } catch (e) {
                    Log.warn("BrightnessService", "Failed to parse displays JSON: " + e);
                }
            }
            root.displays = [];
            root._syncDisplayIds([]);
            root.controlledDisplay = null;
            displayDiscoverer.buf = "";
            sysfsDiscoverer.running = true;
        }
    }

    function selectControlledDisplay() {
        if (!root.displays || root.displays.length === 0) {
            root.controlledDisplay = null;
            root.lastChangedDisplay = null;
            return;
        }

        // Policy: Prefer internal display (laptop panel), otherwise first controllable display
        let selected = null;
        for (let i = 0; i < root.displays.length; i++) {
            if (root.displays[i].isInternal && BrightnessPolicy.isDisplayControllable(root.displays[i])) {
                selected = root.displays[i];
                break;
            }
        }
        if (!selected) {
            for (let i = 0; i < root.displays.length; i++) {
                if (BrightnessPolicy.isDisplayControllable(root.displays[i])) {
                    selected = root.displays[i];
                    break;
                }
            }
        }

        root.controlledDisplay = selected;
        if (selected && selected.maxBrightness > 0) {
            const ratio = Math.max(0.0, Math.min(1.0, selected.brightness / selected.maxBrightness));
            root.brightness = ratio;
            root.lastChangedDisplay = {
                dbusName: selected.dbusName,
                path: selected.path,
                label: selected.label,
                isInternal: selected.isInternal,
                brightness: selected.brightness,
                maxBrightness: selected.maxBrightness,
                ratio: ratio
            };
        }
    }

    // 2. Real-time event-driven listener for brightness changes & hotplug
    Process {
        id: dbusSignalListener
        command: ["dbus-monitor", "type='signal',interface='org.kde.ScreenBrightness'"]
        running: true
        property string signalBuf: ""
        stdout: SplitParser {
            onRead: data => {
                dbusSignalListener.signalBuf += data + "\n";

                // Parse and consume BrightnessChanged signals
                const bcRe = /member=BrightnessChanged\s+string\s+"([^"]+)"\s+int32\s+(\d+)/;
                let match;
                while ((match = bcRe.exec(dbusSignalListener.signalBuf)) !== null) {
                    const dName = match[1];
                    const bVal = parseInt(match[2], 10);
                    root.handleBrightnessChanged(dName, bVal);
                    // Slice consumed portion up to end of match
                    dbusSignalListener.signalBuf = dbusSignalListener.signalBuf.substring(match.index + match[0].length);
                }

                // Parse and consume BrightnessRangeChanged signals (maxBrightness updates)
                const brRe = /member=BrightnessRangeChanged\s+string\s+"([^"]+)"\s+int32\s+(\d+)/;
                let rangeMatch;
                while ((rangeMatch = brRe.exec(dbusSignalListener.signalBuf)) !== null) {
                    const dName = rangeMatch[1];
                    const maxVal = parseInt(rangeMatch[2], 10);
                    root.handleBrightnessRangeChanged(dName, maxVal);
                    dbusSignalListener.signalBuf = dbusSignalListener.signalBuf.substring(rangeMatch.index + rangeMatch[0].length);
                }

                // Check for display hotplug signals
                if (dbusSignalListener.signalBuf.indexOf("member=DisplayAdded") !== -1 || dbusSignalListener.signalBuf.indexOf("member=DisplayRemoved") !== -1) {
                    dbusSignalListener.signalBuf = "";
                    root.refresh();
                }

                // Prevent unbounded buffer growth
                if (dbusSignalListener.signalBuf.length > 2048) {
                    dbusSignalListener.signalBuf = dbusSignalListener.signalBuf.slice(-512);
                }
            }
        }
    }

    property var lastSentAction: ({ dbusName: "", targetVal: -1, timestamp: 0 })

    function handleBrightnessRangeChanged(displayDbusName, newMaxBrightness) {
        if (!root.displays || !displayDbusName) return;
        const res = BrightnessPolicy.applyDisplayRange(root.displays, displayDbusName, newMaxBrightness);
        if (!res.changed) return;
        root.displays = res.displays;
        if (root.controlledDisplay && root.controlledDisplay.dbusName === displayDbusName) {
            root.controlledDisplay = res.display;
            if (res.display && res.display.maxBrightness > 0) {
                root.brightness = BrightnessPolicy.displayRatio(res.display);
            }
        }
    }

    function handleBrightnessChanged(displayDbusName, newBrightness) {
        if (!root.displays || !displayDbusName) return;

        let matchedIndex = -1;
        for (let i = 0; i < root.displays.length; i++) {
            if (root.displays[i].dbusName === displayDbusName) {
                matchedIndex = i;
                break;
            }
        }

        if (matchedIndex === -1) return;

        const prevDisp = root.displays[matchedIndex];
        const clampedVal = (prevDisp.maxBrightness > 0)
            ? Math.max(0, Math.min(prevDisp.maxBrightness, Math.round(newBrightness)))
            : Math.max(0, Math.round(newBrightness));

        // Reactive update: recreate the array and clone ONLY the matched element
        // so untouched display entries keep identity and state strictly isolated.
        const nextDisplays = root.displays.slice();
        const matched = Object.assign({}, prevDisp, { brightness: clampedVal });
        nextDisplays[matchedIndex] = matched;
        root.displays = nextDisplays;

        if (matched.maxBrightness > 0) {
            const ratio = Math.max(0.0, Math.min(1.0, clampedVal / matched.maxBrightness));
            root.lastChangedDisplay = {
                dbusName: matched.dbusName,
                path: matched.path,
                label: matched.label,
                isInternal: matched.isInternal,
                brightness: clampedVal,
                maxBrightness: matched.maxBrightness,
                ratio: ratio
            };

            if (root.controlledDisplay && root.controlledDisplay.dbusName === displayDbusName) {
                root.controlledDisplay = matched;
                root.brightness = ratio;
            }

            // Suppress duplicate OSD pulse if this D-Bus signal is an echo of our own user action
            const now = Date.now();
            const perDispSent = (root.lastSentActions && root.lastSentActions[displayDbusName])
                ? root.lastSentActions[displayDbusName]
                : root.lastSentAction;
            const isEcho = Boolean(perDispSent &&
                            perDispSent.dbusName === displayDbusName &&
                            Math.abs(perDispSent.targetVal - clampedVal) <= 1 &&
                            (now - perDispSent.timestamp) < 1200);

            if (!isEcho) {
                root.osdPulse();
            }
        }
    }

    // 3. Sysfs dynamic read-only fallback if D-Bus service is unavailable
    Process {
        id: sysfsDiscoverer
        command: ["sh", "-c", "for d in /sys/class/backlight/*; do if [ -d \"$d\" ]; then cur=$(cat \"$d/actual_brightness\" 2>/dev/null); max=$(cat \"$d/max_brightness\" 2>/dev/null); echo \"$cur:$max\"; break; fi; done"]
        property string buf: ""
        stdout: SplitParser {
            onRead: data => { sysfsDiscoverer.buf += data; }
        }
        onExited: exitCode => {
            if (exitCode === 0 && sysfsDiscoverer.buf.trim().length > 0) {
                const parts = sysfsDiscoverer.buf.trim().split(":");
                if (parts.length === 2) {
                    const cur = parseInt(parts[0], 10);
                    const max = parseInt(parts[1], 10);
                    if (!isNaN(cur) && !isNaN(max) && max > 0) {
                        const ratio = Math.max(0.0, Math.min(1.0, cur / max));
                        root.brightness = ratio;
                        root.sysfsReadable = true;
                        root.lastChangedDisplay = {
                            dbusName: "sysfs",
                            label: "Internal Display",
                            isInternal: true,
                            brightness: cur,
                            maxBrightness: max,
                            ratio: ratio
                        };
                    }
                }
            } else {
                root.sysfsReadable = false;
            }
            sysfsDiscoverer.buf = "";
        }
    }

    function refresh() {
        if (!displayDiscoverer.running) {
            displayDiscoverer.buf = "";
            displayDiscoverer.running = true;
        }
    }

    function setBrightnessForDisplay(dbusName, ratio) {
        if (!root.displays || root.displays.length === 0 || !dbusName) return;
        if (typeof ratio !== "number" || !isFinite(ratio)) return;

        // Strict display lookup: Never fall back to another/controlled display if dbusName is unknown or stale
        let targetIdx = -1;
        for (let i = 0; i < root.displays.length; i++) {
            if (root.displays[i].dbusName === dbusName || root.displays[i].path === dbusName) {
                targetIdx = i;
                break;
            }
        }
        if (targetIdx === -1) return;
        const targetDisp = root.displays[targetIdx];
        if (!targetDisp || targetDisp.controllable === false || targetDisp.maxBrightness <= 0) return;

        const targetPath = (targetDisp.path && targetDisp.path.indexOf("/org/kde/ScreenBrightness/") === 0 && targetDisp.path.length > "/org/kde/ScreenBrightness/".length)
            ? targetDisp.path
            : (targetDisp.dbusName && targetDisp.dbusName.indexOf("/") === -1 ? ("/org/kde/ScreenBrightness/" + targetDisp.dbusName) : "");
        if (!targetPath) return;

        const clamped = Math.max(0.0, Math.min(1.0, ratio));
        const targetVal = Math.round(clamped * targetDisp.maxBrightness);

        // Reactive update: recreate the array and clone ONLY the target display
        // so sibling display entries stay strictly untouched.
        const nextDisplays = root.displays.slice();
        const updatedDisp = Object.assign({}, targetDisp, { brightness: targetVal });
        nextDisplays[targetIdx] = updatedDisp;
        root.displays = nextDisplays;

        const sentRecord = {
            dbusName: targetDisp.dbusName,
            targetVal: targetVal,
            timestamp: Date.now()
        };
        root.lastSentAction = sentRecord;
        if (root.lastSentActions) {
            const nextSent = Object.assign({}, root.lastSentActions);
            nextSent[targetDisp.dbusName] = sentRecord;
            root.lastSentActions = nextSent;
        }

        root.lastChangedDisplay = {
            dbusName: targetDisp.dbusName,
            path: targetPath,
            label: targetDisp.label,
            isInternal: targetDisp.isInternal,
            brightness: targetVal,
            maxBrightness: targetDisp.maxBrightness,
            ratio: clamped
        };

        if (root.controlledDisplay && root.controlledDisplay.dbusName === targetDisp.dbusName) {
            root.controlledDisplay = updatedDisp;
            root.brightness = clamped;
        }

        root.osdPulse();
        Quickshell.execDetached(["qdbus6", "org.kde.ScreenBrightness", targetPath, "org.kde.ScreenBrightness.Display.SetBrightness", targetVal.toString(), "0"]);
    }

    function setBrightness(ratio) {
        if (root.controlledDisplay) {
            setBrightnessForDisplay(root.controlledDisplay.dbusName, ratio);
        }
    }

    function increaseBrightness(step, dbusName) {
        const delta = step || 0.05;
        if (dbusName) {
            for (let i = 0; i < root.displays.length; i++) {
                if (root.displays[i].dbusName === dbusName) {
                    const curRatio = root.displays[i].brightness / root.displays[i].maxBrightness;
                    setBrightnessForDisplay(dbusName, curRatio + delta);
                    return;
                }
            }
            // If explicit dbusName provided but not found, NO-OP
            return;
        }
        if (root.controlledDisplay) {
            setBrightnessForDisplay(root.controlledDisplay.dbusName, root.brightness + delta);
        }
    }

    function decreaseBrightness(step, dbusName) {
        const delta = step || 0.05;
        if (dbusName) {
            for (let i = 0; i < root.displays.length; i++) {
                if (root.displays[i].dbusName === dbusName) {
                    const curRatio = root.displays[i].brightness / root.displays[i].maxBrightness;
                    setBrightnessForDisplay(dbusName, curRatio - delta);
                    return;
                }
            }
            // If explicit dbusName provided but not found, NO-OP
            return;
        }
        if (root.controlledDisplay) {
            setBrightnessForDisplay(root.controlledDisplay.dbusName, root.brightness - delta);
        }
    }

    Component.onCompleted: {
        refresh();
    }
}
