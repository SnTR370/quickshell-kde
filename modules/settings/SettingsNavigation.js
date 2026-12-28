.pragma library

// Pure navigation schema, window-sizing math, slider-bounds helper, and
// synonym-aware search index for QS-KDE Settings (unit-testable in Node vm).

var NAV_GROUPS = [
    {
        id: "personalization",
        title: "PERSONALIZATION",
        pages: [
            { id: "appearance", title: "Appearance", subtitle: "Themes, glass blur, and motion preferences", icon: "preferences-desktop-theme" },
            { id: "layout", title: "Desktop Layout", subtitle: "Preview and apply ready-made Bar and Dock arrangements", icon: "preferences-desktop" },
            { id: "bar", title: "Top Bar", subtitle: "Panel visibility, size, opacity, surface mode, and placement", icon: "view-split-top-bottom" },
            { id: "dock", title: "Dock", subtitle: "Appearance, hide behavior, magnification, live previews, and stacks", icon: "view-grid" },
            { id: "controlcenter", title: "Control Center", subtitle: "Independent popup scale and glass background opacity", icon: "configure" }
        ]
    },
    {
        id: "desktop",
        title: "DESKTOP",
        pages: [
            { id: "displays", title: "Displays", subtitle: "Output assignment for Bar and Dock, plus per-monitor Dock profiles", icon: "video-display" },
            { id: "tray", title: "System Tray", subtitle: "Per-item visibility policies for connected and saved tray icons", icon: "preferences-desktop-notification" }
        ]
    },
    {
        id: "system",
        title: "SYSTEM",
        pages: [
            { id: "system", title: "System", subtitle: "Standalone session integrations, compositor telemetry, and KDE tools", icon: "preferences-system" }
        ]
    }
];

var DOCK_SUBPAGES = [
    { id: "appearance", label: "Appearance" },
    { id: "behavior", label: "Behavior" },
    { id: "previews", label: "Window Previews" },
    { id: "stacks", label: "Stacks" }
];

// Canonical search registry covering every setting, page, subpage, and
// real-world synonyms. Selecting a result routes to the single canonical
// control (never instantiates duplicate disconnected widgets).
var SEARCH_ITEMS = [
    // Appearance
    { id: "appearance.themes", title: "Themes", description: "Choose from Aether Glass, Aether Light, Breeze, Catppuccin, Nord, Tokyo Night", pageId: "appearance", subpageId: "", sectionKey: "themes", keywords: ["theme", "color", "dark", "light", "aether", "glass", "breeze", "catppuccin", "nord", "tokyo", "palette", "style", "look"] },
    { id: "appearance.blur", title: "KWin Background Blur", description: "Enable compositor backdrop blur behind translucent shell surfaces", pageId: "appearance", subpageId: "", sectionKey: "effects", keywords: ["blur", "glass", "frosted", "backdrop", "kwin", "translucent", "transparency", "effect"] },
    { id: "appearance.reducedMotion", title: "Reduced Motion", description: "Disable pop-in, scale, and bounce animations for instant transitions", pageId: "appearance", subpageId: "", sectionKey: "effects", keywords: ["reduced", "motion", "animation", "animations", "accessibility", "instant", "disable animation", "speed"] },

    // Desktop Layout
    { id: "layout.presets", title: "Layout Presets", description: "Preview and apply Everyday, Classic, or Minimal shell layouts", pageId: "layout", subpageId: "", sectionKey: "presets", keywords: ["layout", "preset", "presets", "everyday", "classic", "minimal", "taskbar", "desktop", "arrangement", "workspace"] },

    // Top Bar
    { id: "bar.enabled", title: "Enable Top Bar", description: "Show or hide the shell panel bar", pageId: "bar", subpageId: "", sectionKey: "general", keywords: ["bar", "top bar", "panel", "enable", "show", "hide", "disable"] },
    { id: "bar.height", title: "Bar Height", description: "Adjust panel bar thickness in pixels", pageId: "bar", subpageId: "", sectionKey: "appearance", keywords: ["bar", "top bar", "height", "thickness", "size", "scale", "px", "panel"] },
    { id: "bar.opacity", title: "Bar Background Opacity", description: "Adjust top bar translucent glass opacity without dimming text", pageId: "bar", subpageId: "", sectionKey: "appearance", keywords: ["bar", "top bar", "opacity", "transparency", "transparent", "alpha", "glass", "translucent", "panel"] },
    { id: "bar.floating", title: "Bar Floating / Attached Mode", description: "Switch between floating island bar and edge-attached panel", pageId: "bar", subpageId: "", sectionKey: "appearance", keywords: ["bar", "floating", "attached", "island", "gap", "margin", "edge offset", "offset", "reset"] },
    { id: "bar.placement", title: "Bar Edge & Work Area Policy", description: "Place bar on Top, Bottom, Left, or Right and choose Reserve Space vs Overlay", pageId: "bar", subpageId: "", sectionKey: "placement", keywords: ["bar", "edge", "position", "top", "bottom", "left", "right", "reserve", "space", "strut", "struts", "overlay", "work area", "maximized", "titlebar"] },

    // Dock — Appearance
    { id: "dock.enabled", title: "Enable Dock", description: "Show or hide the application dock", pageId: "dock", subpageId: "appearance", sectionKey: "dock-general", keywords: ["dock", "enable", "show", "hide", "application dock"] },
    { id: "dock.iconSize", title: "Dock Icon Size", description: "Adjust dock icon dimensions and container proportions", pageId: "dock", subpageId: "appearance", sectionKey: "dock-appearance", keywords: ["dock", "icon", "size", "scale", "bigger", "smaller", "px"] },
    { id: "dock.opacity", title: "Dock Background Opacity", description: "Adjust dock translucent glass opacity without dimming icons", pageId: "dock", subpageId: "appearance", sectionKey: "dock-appearance", keywords: ["dock", "opacity", "transparency", "transparent", "alpha", "glass", "translucent"] },
    { id: "dock.placement", title: "Dock Floating, Edge & Struts", description: "Configure floating island offset, edge placement, reserve space, and reset", pageId: "dock", subpageId: "appearance", sectionKey: "dock-placement", keywords: ["dock", "floating", "attached", "offset", "edge", "bottom", "top", "left", "right", "reserve", "space", "struts", "overlay", "reset"] },

    // Dock — Behavior
    { id: "dock.autohide", title: "Dock Auto-hide & Intellihide", description: "Hide dock on inactivity or only when windows overlap", pageId: "dock", subpageId: "behavior", sectionKey: "dock-hiding", keywords: ["dock", "auto-hide", "autohide", "auto hide", "intellihide", "smart hide", "overlap", "hide"] },
    { id: "dock.magnification", title: "Dock Magnification", description: "Configure pointer-follow parabolic zoom, strength, and radius", pageId: "dock", subpageId: "behavior", sectionKey: "dock-magnification", keywords: ["dock", "magnification", "magnify", "zoom", "hover", "parabolic", "strength", "radius", "scale"] },
    { id: "dock.metaShortcuts", title: "Meta+1..9 Dock Shortcuts", description: "Activate or cycle pinned dock applications via KWin global shortcuts", pageId: "dock", subpageId: "behavior", sectionKey: "dock-shortcuts", keywords: ["meta", "shortcut", "shortcuts", "hotkey", "keyboard", "pinned", "1..9", "super"] },
    { id: "dock.windowFilter", title: "Dock Window Filter", description: "Filter dock windows by all, current desktop, current monitor, or both", pageId: "dock", subpageId: "behavior", sectionKey: "dock-filter", keywords: ["window", "filter", "desktop", "monitor", "virtual desktop", "isolation", "running"] },

    // Dock — Window Previews
    { id: "dock.previews", title: "Live Window Previews", description: "Enable native KDE/KWin PipeWire thumbnails and configure stream budget", pageId: "dock", subpageId: "previews", sectionKey: "dock-previews", keywords: ["live", "preview", "previews", "thumbnail", "thumbnails", "pipewire", "stream", "streams", "gpu", "window preview", "hover preview"] },

    // Dock — Stacks
    { id: "dock.stacks", title: "Dock Stacks", description: "Create and manage folder shortcuts and pinned application groups", pageId: "dock", subpageId: "stacks", sectionKey: "dock-stacks", keywords: ["stack", "stacks", "folder", "folder stack", "app stack", "group", "directory", "pinned"] },

    // Control Center
    { id: "controlcenter.scale", title: "Control Center Scale", description: "Scale Control Center layout proportions from 80% to 130%", pageId: "controlcenter", subpageId: "", sectionKey: "cc-appearance", keywords: ["control center", "controlcenter", "scale", "size", "width", "zoom", "quick settings", "reset"] },
    { id: "controlcenter.opacity", title: "Control Center Background Opacity", description: "Adjust Control Center glass background opacity from 20% to 100%", pageId: "controlcenter", subpageId: "", sectionKey: "cc-appearance", keywords: ["control center", "controlcenter", "opacity", "transparency", "transparent", "alpha", "glass", "translucent"] },

    // Displays
    { id: "displays.outputs", title: "Bar & Dock Output Displays", description: "Choose All Displays or toggle individual connected monitors", pageId: "displays", subpageId: "", sectionKey: "display-outputs", keywords: ["display", "displays", "monitor", "monitors", "screen", "screens", "output", "outputs", "multi-monitor", "dual"] },
    { id: "displays.profiles", title: "Per-Monitor Dock Profiles", description: "Override Dock edge, floating, size, offset, or hiding per monitor", pageId: "displays", subpageId: "", sectionKey: "display-profiles", keywords: ["monitor", "profile", "profiles", "per-monitor", "override", "inherit", "default", "display", "screen"] },

    // System Tray
    { id: "tray.policies", title: "System Tray Visibility", description: "Set Auto, Always Visible, or Hidden per system tray item", pageId: "tray", subpageId: "", sectionKey: "tray-items", keywords: ["tray", "system tray", "status", "notifier", "icon", "overflow", "hidden", "always visible", "auto"] },

    // System
    { id: "system.notifications", title: "Desktop Notification Server", description: "Standalone Freedesktop notification server preference (off in KDE Plasma)", pageId: "system", subpageId: "", sectionKey: "system-standalone", keywords: ["notification", "notifications", "toast", "server", "freedesktop", "standalone", "plasma"] },
    { id: "system.osd", title: "Standalone Brightness OSD", description: "Standalone shell brightness OSD preference (Plasma native by default)", pageId: "system", subpageId: "", sectionKey: "system-standalone", keywords: ["osd", "brightness osd", "brightness", "volume", "indicator", "duplicate", "plasma", "standalone"] },
    { id: "system.compositor", title: "Compositor, Session & KDE Settings", description: "Inspect KWin Wayland session telemetry or open KDE System/Display Settings", pageId: "system", subpageId: "", sectionKey: "system-session", keywords: ["compositor", "kwin", "wayland", "session", "kde", "system settings", "display settings", "kscreen", "advanced", "status"] }
];

function getAllPages() {
    var out = [];
    for (var g = 0; g < NAV_GROUPS.length; g++) {
        var pages = NAV_GROUPS[g].pages;
        for (var p = 0; p < pages.length; p++) {
            out.push(pages[p]);
        }
    }
    return out;
}

function getPage(pageId) {
    var pages = getAllPages();
    for (var i = 0; i < pages.length; i++) {
        if (pages[i].id === pageId) return pages[i];
    }
    return pages[0];
}

function isValidPage(pageId) {
    var pages = getAllPages();
    for (var i = 0; i < pages.length; i++) {
        if (pages[i].id === pageId) return true;
    }
    return false;
}

function isValidDockSubpage(subId) {
    for (var i = 0; i < DOCK_SUBPAGES.length; i++) {
        if (DOCK_SUBPAGES[i].id === subId) return true;
    }
    return false;
}

function getDockSubpageLabel(subId) {
    for (var i = 0; i < DOCK_SUBPAGES.length; i++) {
        if (DOCK_SUBPAGES[i].id === subId) return DOCK_SUBPAGES[i].label;
    }
    return "";
}

// Compute comfortable bounded window dimensions (~1000x720 when screen space
// allows) without ever exceeding monitor bounds on smaller displays.
function windowBounds(screenWidth, screenHeight) {
    var sw = (typeof screenWidth === "number" && isFinite(screenWidth) && screenWidth > 0) ? Math.floor(screenWidth) : 1280;
    var sh = (typeof screenHeight === "number" && isFinite(screenHeight) && screenHeight > 0) ? Math.floor(screenHeight) : 800;
    var maxW = Math.max(320, sw - 48);
    var maxH = Math.max(320, sh - 80);
    var w = Math.min(1000, maxW);
    var h = Math.min(720, maxH);
    return {
        width: w,
        height: h,
        sidebarWidth: w >= 860 ? 228 : (w >= 700 ? 196 : 168),
        compact: w < 780
    };
}

function isOutOfSliderRange(value, minVal, maxVal) {
    if (typeof value !== "number" || !isFinite(value)) return false;
    var eps = 0.0005;
    return value < (minVal - eps) || value > (maxVal + eps);
}

function searchSettings(rawQuery) {
    var q = String(rawQuery || "").trim().toLowerCase();
    if (q.length === 0) return [];
    var tokens = q.split(/\s+/).filter(function(t) { return t.length > 0; });
    if (tokens.length === 0) return [];

    var scored = [];
    for (var i = 0; i < SEARCH_ITEMS.length; i++) {
        var item = SEARCH_ITEMS[i];
        var page = getPage(item.pageId);
        var subLabel = item.subpageId ? getDockSubpageLabel(item.subpageId) : "";
        var titleLower = item.title.toLowerCase();
        var descLower = item.description.toLowerCase();
        var pageLower = (page.title + (subLabel ? (" " + subLabel) : "")).toLowerCase();
        var kwJoined = item.keywords.join(" ").toLowerCase();
        var fullHaystack = titleLower + " " + descLower + " " + pageLower + " " + kwJoined;

        var matchedAll = true;
        var score = 0;
        for (var t = 0; t < tokens.length; t++) {
            var tok = tokens[t];
            if (fullHaystack.indexOf(tok) === -1) {
                matchedAll = false;
                break;
            }
            if (titleLower === tok || titleLower.indexOf(tok) === 0) {
                score += 40;
            } else if (titleLower.indexOf(tok) !== -1) {
                score += 24;
            }
            if (pageLower.indexOf(tok) !== -1) {
                score += 14;
            }
            var kwExact = false;
            for (var k = 0; k < item.keywords.length; k++) {
                var kw = item.keywords[k].toLowerCase();
                if (kw === tok) {
                    score += 30;
                    kwExact = true;
                    break;
                } else if (kw.indexOf(tok) === 0) {
                    score += 18;
                    kwExact = true;
                    break;
                }
            }
            if (!kwExact && kwJoined.indexOf(tok) !== -1) {
                score += 10;
            }
            if (descLower.indexOf(tok) !== -1) {
                score += 6;
            }
        }
        if (matchedAll) {
            scored.push({
                id: item.id,
                title: item.title,
                description: item.description,
                pageId: item.pageId,
                subpageId: item.subpageId,
                sectionKey: item.sectionKey,
                icon: page.icon,
                breadcrumb: subLabel ? (page.title + " › " + subLabel) : page.title,
                score: score
            });
        }
    }

    scored.sort(function(a, b) {
        if (b.score !== a.score) return b.score - a.score;
        return a.title.localeCompare(b.title);
    });
    return scored.slice(0, 10);
}

function _uniqueNonEmptyNames(names) {
    var out = [];
    if (!Array.isArray(names)) return out;
    for (var i = 0; i < names.length; i++) {
        var name = String(names[i] || "").trim();
        if (name.length > 0 && out.indexOf(name) === -1) {
            out.push(name);
        }
    }
    return out;
}

function isMonitorIncluded(screenName, filter) {
    var name = String(screenName || "").trim();
    if (name.length === 0) return false;
    if (filter === "none") return false;
    if (!filter || filter === "all" || filter === "primary" || filter === "default") return true;
    if (Array.isArray(filter)) {
        if (filter.length === 0) return true;
        return filter.indexOf(name) !== -1;
    }
    if (typeof filter === "string") {
        return filter === name;
    }
    return false;
}

// Summarize current monitor filter against connected output names so Displays
// UI can display exact multi-selection state (including "all" and "none").
function summarizeMonitorSelection(filter, connectedNames) {
    var connected = _uniqueNonEmptyNames(connectedNames);
    var included = [];
    for (var i = 0; i < connected.length; i++) {
        if (isMonitorIncluded(connected[i], filter)) {
            included.push(connected[i]);
        }
    }
    var isNoneToken = filter === "none";
    var isAllToken = !isNoneToken && (!filter || filter === "all" || filter === "primary" || filter === "default"
        || (Array.isArray(filter) && filter.length === 0));
    var allSelected = connected.length > 0 ? (included.length === connected.length) : isAllToken;
    var noneSelected = isNoneToken || (connected.length > 0 && included.length === 0);
    return {
        isAllToken: isAllToken,
        isNoneToken: isNoneToken,
        allSelected: allSelected,
        noneSelected: noneSelected,
        includedCount: included.length,
        totalCount: connected.length,
        includedNames: included
    };
}

// Pure multi-selection toggle matching ConfigService.toggleBarMonitor (allowZero=true)
// and ConfigService.toggleDockMonitor (allowZero=false):
// - When allowZero is true (Top Bar), removing the last active display emits explicit
//   "none" (never ambiguous legacy []).
// - When allowZero is false (Dock), removing the last active connected display is blocked.
// - Selecting every connected output normalizes cleanly to "all".
function toggleMonitorSelection(currentFilter, screenName, connectedNames, allowZero) {
    var allowEmpty = Boolean(allowZero);
    var target = String(screenName || "").trim();
    if (target.length === 0) {
        return { changed: false, nextFilter: currentFilter, blockedLast: false };
    }
    var connected = _uniqueNonEmptyNames(connectedNames);
    var currentList = [];
    if (currentFilter === "none") {
        currentList = [];
    } else if (!currentFilter || currentFilter === "all" || currentFilter === "primary" || currentFilter === "default") {
        currentList = connected.slice();
    } else if (Array.isArray(currentFilter)) {
        if (currentFilter.length === 0) {
            currentList = connected.slice();
        } else {
            currentList = _uniqueNonEmptyNames(currentFilter).filter(function(n) { return n !== "none"; });
        }
    } else if (typeof currentFilter === "string") {
        currentList = _uniqueNonEmptyNames([currentFilter]);
    }

    var idx = currentList.indexOf(target);
    if (idx !== -1) {
        var remaining = currentList.slice();
        remaining.splice(idx, 1);
        if (connected.length > 0) {
            var remainingConnected = 0;
            for (var i = 0; i < connected.length; i++) {
                if (remaining.indexOf(connected[i]) !== -1) remainingConnected += 1;
            }
            if (remainingConnected === 0) {
                if (allowEmpty) {
                    return { changed: true, nextFilter: "none", blockedLast: false };
                }
                return { changed: false, nextFilter: currentFilter, blockedLast: true };
            }
        } else if (remaining.length === 0) {
            if (allowEmpty) {
                return { changed: true, nextFilter: "none", blockedLast: false };
            }
            return { changed: false, nextFilter: currentFilter, blockedLast: true };
        }
        currentList = remaining;
    } else {
        currentList.push(target);
    }

    var coversAllConnected = connected.length > 0;
    for (var j = 0; j < connected.length; j++) {
        if (currentList.indexOf(connected[j]) === -1) {
            coversAllConnected = false;
            break;
        }
    }

    return {
        changed: true,
        nextFilter: coversAllConnected ? "all" : currentList,
        blockedLast: false
    };
}
