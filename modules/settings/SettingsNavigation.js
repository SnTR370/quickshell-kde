.pragma library

// Pure navigation schema, window-sizing math, slider-bounds helper, and
// synonym-aware bilingual search index for QS-KDE Settings (unit-testable in
// Node vm).

var NAV_GROUPS = [
    {
        id: "personalization",
        title: "PERSONALIZATION",
        titleKey: "settings.group.personalization",
        pages: [
            { id: "appearance", title: "Appearance", titleKey: "settings.page.appearance.title", subtitle: "Themes, unified surface opacity, glass blur, language, and motion", subtitleKey: "settings.page.appearance.subtitle", icon: "preferences-desktop-theme" },
            { id: "layout", title: "Desktop Layout", titleKey: "settings.page.layout.title", subtitle: "Preview and apply ready-made Bar and Dock arrangements", subtitleKey: "settings.page.layout.subtitle", icon: "preferences-desktop" },
            { id: "bar", title: "Top Bar", titleKey: "settings.page.bar.title", subtitle: "Panel visibility, module toggles, size, opacity, and placement", subtitleKey: "settings.page.bar.subtitle", icon: "view-split-top-bottom" },
            { id: "dock", title: "Dock", titleKey: "settings.page.dock.title", subtitle: "Appearance, hide behavior, magnification, live previews, and stacks", subtitleKey: "settings.page.dock.subtitle", icon: "view-grid" },
            { id: "launcher", title: "Launcher", titleKey: "settings.page.launcher.title", subtitle: "Placement, size, glass opacity, and Super key activation", subtitleKey: "settings.page.launcher.subtitle", icon: "start-here-kde" },
            { id: "controlcenter", title: "Control Center", titleKey: "settings.page.controlcenter.title", subtitle: "Independent popup scale and glass background opacity", subtitleKey: "settings.page.controlcenter.subtitle", icon: "configure" }
        ]
    },
    {
        id: "desktop",
        title: "DESKTOP",
        titleKey: "settings.group.desktop",
        pages: [
            { id: "displays", title: "Displays", titleKey: "settings.page.displays.title", subtitle: "Output assignment for Bar and Dock, plus per-monitor Dock profiles", subtitleKey: "settings.page.displays.subtitle", icon: "video-display" },
            { id: "tray", title: "System Tray", titleKey: "settings.page.tray.title", subtitle: "Per-item visibility policies for connected and saved tray icons", subtitleKey: "settings.page.tray.subtitle", icon: "preferences-desktop-notification" }
        ]
    },
    {
        id: "system",
        title: "SYSTEM",
        titleKey: "settings.group.system",
        pages: [
            { id: "system", title: "System", titleKey: "settings.page.system.title", subtitle: "Keyboard & clipboard integration, media policy, and KDE system tools", subtitleKey: "settings.page.system.subtitle", icon: "preferences-system" }
        ]
    }
];

var DOCK_SUBPAGES = [
    { id: "appearance", label: "Appearance", labelKey: "settings.dockSub.appearance" },
    { id: "behavior", label: "Behavior", labelKey: "settings.dockSub.behavior" },
    { id: "previews", label: "Window Previews", labelKey: "settings.dockSub.previews" },
    { id: "stacks", label: "Stacks", labelKey: "settings.dockSub.stacks" }
];

// Canonical search registry covering every setting, page, subpage, and
// real-world English + Turkish synonyms.
var SEARCH_ITEMS = [
    // Appearance
    { id: "appearance.themes", title: "Themes", titleKey: "settings.appearance.themeTitle", description: "Choose from Aether Glass, Aether Light, Breeze, Catppuccin, Nord, Tokyo Night", pageId: "appearance", subpageId: "", sectionKey: "themes", keywords: ["theme", "tema", "color", "renk", "dark", "koyu", "light", "açık", "aether", "glass", "cam", "breeze", "catppuccin", "nord", "tokyo", "palette", "style", "look"] },
    { id: "appearance.globalOpacity", title: "Global Surface Opacity", titleKey: "settings.appearance.globalOpacity", description: "Unified translucent glass background opacity across all QS-KDE shell surfaces", pageId: "appearance", subpageId: "", sectionKey: "global-opacity", keywords: ["global", "genel", "opacity", "opaklık", "transparency", "saydamlık", "transparent", "alpha", "glass", "popup", "settings", "apply all", "surface"] },
    { id: "appearance.quickPopups", title: "Quick Popups & Menus Size & Opacity", titleKey: "settings.appearance.quickPopupsTitle", description: "Independent scale and opacity controls for Calendar, Media, Audio, Brightness, Network, Battery, Power, Notification Center, and Context Menus", pageId: "appearance", subpageId: "", sectionKey: "popup-surfaces", keywords: ["popup", "popups", "calendar", "takvim", "media", "medya", "audio", "ses", "brightness", "parlaklık", "network", "ağ", "battery", "pil", "power", "güç", "notifications", "notification center", "bildirim", "bildirim merkezi", "menu", "menü", "preview", "önizleme", "size", "scale", "ölçek", "opacity", "opaklık"] },
    { id: "appearance.blur", title: "KWin Background Blur", titleKey: "settings.appearance.blurTitle", description: "Enable compositor backdrop blur behind translucent shell surfaces", pageId: "appearance", subpageId: "", sectionKey: "effects", keywords: ["blur", "bulanıklık", "glass", "frosted", "backdrop", "kwin", "translucent", "transparency", "effect"] },
    { id: "appearance.reducedMotion", title: "Reduced Motion", titleKey: "settings.appearance.reducedMotionTitle", description: "Disable pop-in, scale, and bounce animations for instant transitions", pageId: "appearance", subpageId: "", sectionKey: "effects", keywords: ["reduced", "motion", "hareket", "animation", "animasyon", "animations", "accessibility", "instant", "disable animation", "speed"] },
    { id: "appearance.language", title: "Interface Language", titleKey: "settings.appearance.languageRow", description: "Respect active KDE/Qt system locale or choose English / Turkish", pageId: "appearance", subpageId: "", sectionKey: "language", keywords: ["language", "dil", "locale", "turkish", "türkçe", "english", "ingilizce", "translation", "çeviri", "yerel"] },

    // Desktop Layout
    { id: "layout.presets", title: "Layout Presets", titleKey: "settings.layout.title", description: "Preview and apply Everyday, Classic, or Minimal shell layouts", pageId: "layout", subpageId: "", sectionKey: "presets", keywords: ["layout", "düzen", "preset", "presets", "şablon", "everyday", "classic", "minimal", "taskbar", "desktop", "arrangement", "workspace"] },

    // Top Bar
    { id: "bar.enabled", title: "Enable Top Bar", titleKey: "settings.bar.enableTitle", description: "Show or hide the shell panel bar", pageId: "bar", subpageId: "", sectionKey: "general", keywords: ["bar", "top bar", "üst bar", "panel", "enable", "show", "hide", "disable"] },
    { id: "bar.modules", title: "Top Bar Modules", titleKey: "settings.bar.modulesTitle", description: "Independently show or hide Clock, Workspaces, Media, Tray, Network, Battery, Volume, Brightness, Notification Center, Control Center, Power", pageId: "bar", subpageId: "", sectionKey: "modules", keywords: ["bar", "modules", "modüller", "modül", "clock", "saat", "calendar", "takvim", "workspaces", "çalışma alanları", "media", "medya", "battery", "pil", "volume", "ses", "brightness", "parlaklık", "network", "ağ", "notifications", "bildirim", "bildirim merkezi", "power", "güç", "launcher", "hide module", "visibility"] },
    { id: "bar.height", title: "Bar Height", titleKey: "settings.bar.height", description: "Adjust panel bar thickness in pixels", pageId: "bar", subpageId: "", sectionKey: "appearance", keywords: ["bar", "top bar", "height", "yükseklik", "thickness", "size", "scale", "px", "panel"] },
    { id: "bar.opacity", title: "Bar Background Opacity", titleKey: "settings.bar.opacity", description: "Adjust top bar translucent glass opacity without dimming text", pageId: "bar", subpageId: "", sectionKey: "appearance", keywords: ["bar", "top bar", "opacity", "opaklık", "transparency", "transparent", "alpha", "glass", "translucent", "panel"] },
    { id: "bar.floating", title: "Bar Floating / Attached Mode", titleKey: "settings.bar.surfaceMode", description: "Switch between floating island bar and edge-attached panel", pageId: "bar", subpageId: "", sectionKey: "appearance", keywords: ["bar", "floating", "yüzen", "attached", "yapışık", "island", "gap", "margin", "edge offset", "offset", "reset"] },
    { id: "bar.placement", title: "Bar Edge & Work Area Policy", titleKey: "settings.bar.placementTitle", description: "Place bar on Top, Bottom, Left, or Right and choose Reserve Space vs Overlay", pageId: "bar", subpageId: "", sectionKey: "placement", keywords: ["bar", "edge", "kenar", "position", "top", "bottom", "left", "right", "reserve", "space", "strut", "struts", "overlay", "work area", "maximized", "titlebar"] },

    // Dock — Appearance
    { id: "dock.enabled", title: "Enable Dock", titleKey: "settings.dock.enableTitle", description: "Show or hide the application dock", pageId: "dock", subpageId: "appearance", sectionKey: "dock-general", keywords: ["dock", "enable", "show", "hide", "application dock"] },
    { id: "dock.iconSize", title: "Dock Icon Size", titleKey: "settings.dock.iconSize", description: "Adjust dock icon dimensions and container proportions", pageId: "dock", subpageId: "appearance", sectionKey: "dock-appearance", keywords: ["dock", "icon", "simge", "size", "boyut", "scale", "bigger", "smaller", "px"] },
    { id: "dock.opacity", title: "Dock Background Opacity", titleKey: "settings.dock.opacity", description: "Adjust dock translucent glass opacity without dimming icons", pageId: "dock", subpageId: "appearance", sectionKey: "dock-appearance", keywords: ["dock", "opacity", "opaklık", "transparency", "transparent", "alpha", "glass", "translucent"] },
    { id: "dock.placement", title: "Dock Floating, Edge & Struts", titleKey: "settings.dock.placementTitle", description: "Configure floating island offset, edge placement, reserve space, and reset", pageId: "dock", subpageId: "appearance", sectionKey: "dock-placement", keywords: ["dock", "floating", "attached", "offset", "edge", "bottom", "top", "left", "right", "reserve", "space", "struts", "overlay", "reset"] },

    // Dock — Behavior
    { id: "dock.autohide", title: "Dock Auto-hide & Intellihide", titleKey: "settings.dock.hidingTitle", description: "Hide dock on inactivity or only when windows overlap", pageId: "dock", subpageId: "behavior", sectionKey: "dock-hiding", keywords: ["dock", "auto-hide", "autohide", "auto hide", "otomatik gizle", "intellihide", "smart hide", "overlap", "hide"] },
    { id: "dock.magnification", title: "Dock Magnification", titleKey: "settings.dock.magnificationTitle", description: "Configure pointer-follow parabolic zoom, strength, and radius", pageId: "dock", subpageId: "behavior", sectionKey: "dock-magnification", keywords: ["dock", "magnification", "büyütme", "magnify", "zoom", "hover", "parabolic", "strength", "radius", "scale"] },
    { id: "dock.metaShortcuts", title: "Meta+1..9 Dock Shortcuts", titleKey: "settings.dock.metaShortcutsTitle", description: "Activate or cycle pinned dock applications via KWin global shortcuts", pageId: "dock", subpageId: "behavior", sectionKey: "dock-shortcuts", keywords: ["meta", "shortcut", "shortcuts", "kısayol", "hotkey", "keyboard", "pinned", "1..9", "super"] },
    { id: "dock.windowFilter", title: "Dock Window Filter", titleKey: "settings.dock.windowFilterTitle", description: "Filter dock windows by all, current desktop, current monitor, or both", pageId: "dock", subpageId: "behavior", sectionKey: "dock-shortcuts", keywords: ["window", "pencere", "filter", "filtre", "desktop", "monitor", "virtual desktop", "isolation", "running"] },

    // Dock — Window Previews
    { id: "dock.previews", title: "Live Window Previews", titleKey: "settings.dock.previewsTitle", description: "Enable native KDE/KWin PipeWire thumbnails and configure stream budget", pageId: "dock", subpageId: "previews", sectionKey: "dock-previews", keywords: ["live", "canlı", "preview", "previews", "önizleme", "thumbnail", "thumbnails", "pipewire", "stream", "streams", "gpu", "window preview", "hover preview"] },

    // Dock — Stacks
    { id: "dock.stacks", title: "Dock Stacks", titleKey: "settings.dock.stacksTitle", description: "Create and manage folder shortcuts and pinned application groups", pageId: "dock", subpageId: "stacks", sectionKey: "dock-stacks", keywords: ["stack", "stacks", "yığın", "folder", "klasör", "folder stack", "app stack", "group", "directory", "pinned"] },

    // Launcher
    { id: "launcher.placement", title: "Launcher Placement", titleKey: "settings.launcher.placementRow", description: "Choose screen-centered or dock-attached Launcher placement", pageId: "launcher", subpageId: "", sectionKey: "launcher-placement", keywords: ["launcher", "başlatıcı", "placement", "konum", "center", "centered", "dock", "attached", "apps", "menu"] },
    { id: "launcher.appearance", title: "Launcher Scale & Opacity", titleKey: "settings.launcher.appearanceSection", description: "Adjust Launcher size scale and independent translucent background opacity", pageId: "launcher", subpageId: "", sectionKey: "launcher-appearance", keywords: ["launcher", "başlatıcı", "scale", "ölçek", "size", "boyut", "opacity", "opaklık", "transparency", "glass"] },
    { id: "launcher.super", title: "Super (Meta) Launcher Shortcut", titleKey: "settings.launcher.superToggle", description: "Press and release Super alone to toggle the Application Launcher via KGlobalAccel", pageId: "launcher", subpageId: "", sectionKey: "launcher-keyboard", keywords: ["super", "meta", "win", "windows key", "launcher", "başlatıcı", "shortcut", "kısayol", "keyboard", "klavye", "kglobalaccel"] },

    // Control Center
    { id: "controlcenter.scale", title: "Control Center Scale", titleKey: "settings.cc.scale", description: "Scale Control Center layout proportions from 80% to 130%", pageId: "controlcenter", subpageId: "", sectionKey: "cc-appearance", keywords: ["control center", "kontrol merkezi", "controlcenter", "scale", "size", "width", "zoom", "quick settings", "reset"] },
    { id: "controlcenter.opacity", title: "Control Center Background Opacity", titleKey: "settings.cc.opacity", description: "Adjust Control Center glass background opacity from 20% to 100%", pageId: "controlcenter", subpageId: "", sectionKey: "cc-appearance", keywords: ["control center", "kontrol merkezi", "controlcenter", "opacity", "opaklık", "transparency", "transparent", "alpha", "glass", "translucent"] },

    // Displays
    { id: "displays.outputs", title: "Bar & Dock Output Displays", titleKey: "settings.displays.assignmentTitle", description: "Choose All Displays or toggle individual connected monitors", pageId: "displays", subpageId: "", sectionKey: "display-outputs", keywords: ["display", "displays", "ekran", "ekranlar", "monitor", "monitors", "monitör", "screen", "screens", "output", "outputs", "multi-monitor", "dual"] },
    { id: "displays.profiles", title: "Per-Monitor Dock Profiles", titleKey: "settings.displays.profilesTitle", description: "Override Dock edge, floating, size, offset, or hiding per monitor", pageId: "displays", subpageId: "", sectionKey: "display-profiles", keywords: ["monitor", "profile", "profiles", "profil", "per-monitor", "override", "inherit", "default", "display", "screen"] },

    // System Tray
    { id: "tray.policies", title: "System Tray Visibility", titleKey: "settings.tray.title", description: "Set Auto, Always Visible, or Hidden per system tray item", pageId: "tray", subpageId: "", sectionKey: "tray-items", keywords: ["tray", "system tray", "sistem tepsisi", "tepsi", "status", "notifier", "icon", "overflow", "hidden", "always visible", "auto"] },

    // System
    { id: "system.clipboard", title: "Clipboard History (Super+V)", titleKey: "settings.system.clipboardTitle", description: "Native KDE Klipper clipboard history integration without Plasma panels", pageId: "system", subpageId: "", sectionKey: "system-desktop", keywords: ["clipboard", "pano", "klipper", "super+v", "meta+v", "history", "geçmiş", "copy", "paste"] },
    { id: "system.mediaPolicy", title: "Media Source Policy (KDE Connect)", titleKey: "settings.system.mediaPolicyTitle", description: "Prefer local MPRIS players and configure optional KDE Connect remote player participation", pageId: "system", subpageId: "", sectionKey: "system-desktop", keywords: ["media", "medya", "mpris", "kde connect", "kdeconnect", "phone", "remote", "uzak", "local", "player", "spotify"] },
    { id: "system.notifications", title: "Desktop Notification Server", titleKey: "settings.system.notificationsTitle", description: "Standalone Freedesktop notification server and Notification Center preference (off in KDE Plasma by default)", pageId: "system", subpageId: "", sectionKey: "system-standalone", keywords: ["notification", "notifications", "notification center", "bildirim", "bildirim merkezi", "do not disturb", "dnd", "rahatsız etme", "toast", "server", "freedesktop", "standalone", "plasma"] },
    { id: "system.osd", title: "Standalone Brightness OSD", titleKey: "settings.system.osdTitle", description: "Standalone shell brightness OSD preference (Plasma native by default)", pageId: "system", subpageId: "", sectionKey: "system-standalone", keywords: ["osd", "brightness osd", "brightness", "volume", "indicator", "duplicate", "plasma", "standalone"] },
    { id: "system.compositor", title: "Compositor, Session & KDE Settings", titleKey: "settings.system.compositorTitle", description: "Inspect KWin Wayland session telemetry or open KDE System/Display Settings", pageId: "system", subpageId: "", sectionKey: "system-session", keywords: ["compositor", "bileştirici", "kwin", "wayland", "session", "oturum", "kde", "system settings", "display settings", "kscreen", "advanced", "status"] }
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

function getDockSubpageLabelKey(subId) {
    for (var i = 0; i < DOCK_SUBPAGES.length; i++) {
        if (DOCK_SUBPAGES[i].id === subId) return DOCK_SUBPAGES[i].labelKey || "";
    }
    return "";
}

// Compute comfortable bounded window dimensions (~1000x720 scaled by optional
// settingsScale, strictly capped to monitor bounds on smaller displays).
function windowBounds(screenWidth, screenHeight, settingsScale) {
    var sw = (typeof screenWidth === "number" && isFinite(screenWidth) && screenWidth > 0) ? Math.floor(screenWidth) : 1280;
    var sh = (typeof screenHeight === "number" && isFinite(screenHeight) && screenHeight > 0) ? Math.floor(screenHeight) : 800;
    var sc = (typeof settingsScale === "number" && isFinite(settingsScale) && settingsScale > 0)
        ? Math.max(0.85, Math.min(1.15, settingsScale))
        : 1.0;
    var maxW = Math.max(320, sw - 48);
    var maxH = Math.max(320, sh - 80);
    var w = Math.min(Math.round(1000 * sc), maxW);
    var h = Math.min(Math.round(720 * sc), maxH);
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

function searchSettings(rawQuery, translator) {
    var q = String(rawQuery || "").trim().toLowerCase();
    if (q.length === 0) return [];
    var tokens = q.split(/\s+/).filter(function(t) { return t.length > 0; });
    if (tokens.length === 0) return [];
    var trFn = (typeof translator === "function") ? translator : null;

    var scored = [];
    for (var i = 0; i < SEARCH_ITEMS.length; i++) {
        var item = SEARCH_ITEMS[i];
        var page = getPage(item.pageId);
        var subLabel = item.subpageId ? getDockSubpageLabel(item.subpageId) : "";
        var subKey = item.subpageId ? getDockSubpageLabelKey(item.subpageId) : "";
        var displayTitle = (trFn && item.titleKey) ? trFn(item.titleKey) : item.title;
        var displayPage = (trFn && page.titleKey) ? trFn(page.titleKey) : page.title;
        var displaySub = (trFn && subKey) ? trFn(subKey) : subLabel;

        var titleLower = (item.title + " " + displayTitle).toLowerCase();
        var descLower = item.description.toLowerCase();
        var pageLower = (page.title + " " + displayPage + (subLabel ? (" " + subLabel + " " + displaySub) : "")).toLowerCase();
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
            if (titleLower === tok || item.title.toLowerCase().indexOf(tok) === 0 || displayTitle.toLowerCase().indexOf(tok) === 0) {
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
                title: displayTitle,
                description: item.description,
                pageId: item.pageId,
                subpageId: item.subpageId,
                sectionKey: item.sectionKey,
                icon: page.icon,
                breadcrumb: displaySub ? (displayPage + " › " + displaySub) : displayPage,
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
