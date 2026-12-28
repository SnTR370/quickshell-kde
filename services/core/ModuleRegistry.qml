pragma Singleton
import QtQuick
import Quickshell
import "../i18n"

Singleton {
    id: root

    // Central registry of all supported desktop modules
    readonly property var registeredModules: [
        {
            id: "launcher",
            name: "Application Launcher",
            nameKey: "module.launcher.name",
            icon: "start-here-kde",
            description: "Search and launch desktop applications",
            descKey: "module.launcher.desc",
            defaultSlot: "left"
        },
        {
            id: "workspaces",
            name: "Workspaces",
            nameKey: "module.workspaces.name",
            icon: "preferences-desktop-workspaces",
            description: "KWin virtual desktop indicator and switcher",
            descKey: "module.workspaces.desc",
            defaultSlot: "left"
        },
        {
            id: "clock",
            name: "Clock & Calendar",
            nameKey: "module.clock.name",
            icon: "preferences-system-time",
            description: "Real-time clock display with date and calendar popup",
            descKey: "module.clock.desc",
            defaultSlot: "center"
        },
        {
            id: "media",
            name: "Media Player",
            nameKey: "module.media.name",
            icon: "media-playback-start",
            description: "Active MPRIS media playback controls and metadata",
            descKey: "module.media.desc",
            defaultSlot: "right"
        },
        {
            id: "tray",
            name: "System Tray",
            nameKey: "module.tray.name",
            icon: "system-run",
            description: "Freedesktop StatusNotifierItem system tray icons",
            descKey: "module.tray.desc",
            defaultSlot: "right"
        },
        {
            id: "network",
            name: "Network",
            nameKey: "module.network.name",
            icon: "network-wireless-connected-100",
            description: "Ethernet and Wi-Fi connection indicator",
            descKey: "module.network.desc",
            defaultSlot: "right"
        },
        {
            id: "battery",
            name: "Battery & Power",
            nameKey: "module.battery.name",
            icon: "battery-100",
            description: "UPower battery percentage and AC charging state",
            descKey: "module.battery.desc",
            defaultSlot: "right"
        },
        {
            id: "audio",
            name: "Volume",
            nameKey: "module.audio.name",
            icon: "audio-volume-high",
            description: "PipeWire volume display, scroll adjuster, and mute toggle",
            descKey: "module.audio.desc",
            defaultSlot: "right"
        },
        {
            id: "brightness",
            name: "Brightness",
            nameKey: "module.brightness.name",
            icon: "brightness-high",
            description: "Display backlight level indicator and per-display adjuster",
            descKey: "module.brightness.desc",
            defaultSlot: "right"
        },
        {
            id: "notifications",
            name: "Notification Center",
            nameKey: "module.notifications.name",
            icon: "notifications",
            description: "Session notification history, unread indicator, and Do Not Disturb",
            descKey: "module.notifications.desc",
            defaultSlot: "right"
        },
        {
            id: "controlcenter",
            name: "Control Center",
            nameKey: "module.controlcenter.name",
            icon: "configure",
            description: "Unified quick settings popup for network, audio, brightness, media, and session",
            descKey: "module.controlcenter.desc",
            defaultSlot: "right"
        },
        {
            id: "power",
            name: "Power Menu",
            nameKey: "module.power.name",
            icon: "system-shutdown",
            description: "Session management (lock, log out, restart, shut down)",
            descKey: "module.power.desc",
            defaultSlot: "right"
        }
    ]

    function localizedName(moduleId) {
        const mod = root.getModule(moduleId);
        if (!mod) return String(moduleId || "");
        return mod.nameKey ? I18n.tr(mod.nameKey) : mod.name;
    }

    function localizedDescription(moduleId) {
        const mod = root.getModule(moduleId);
        if (!mod) return "";
        return mod.descKey ? I18n.tr(mod.descKey) : mod.description;
    }

    function getModule(moduleId) {
        if (!moduleId) return null;
        for (let i = 0; i < root.registeredModules.length; i++) {
            if (root.registeredModules[i].id === moduleId) {
                return root.registeredModules[i];
            }
        }
        return null;
    }

    function isValidModule(moduleId) {
        return root.getModule(moduleId) !== null;
    }

    function getAvailableModuleIds() {
        const ids = [];
        for (let i = 0; i < root.registeredModules.length; i++) {
            ids.push(root.registeredModules[i].id);
        }
        return ids;
    }

    function sanitizeSlotList(slotArray, fallbackList) {
        if (!Array.isArray(slotArray)) return fallbackList || [];
        const result = [];
        for (let i = 0; i < slotArray.length; i++) {
            const modId = slotArray[i];
            if (typeof modId === "string" && root.isValidModule(modId)) {
                if (result.indexOf(modId) === -1) {
                    result.push(modId);
                }
            }
        }
        return result;
    }
}
