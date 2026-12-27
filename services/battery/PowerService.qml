pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Services.UPower
import Quickshell.Io
import "../core/Log.js" as Log
import "PowerPolicy.js" as PowerPolicy

Singleton {
    id: root

    // Search UPower devices for battery
    readonly property var batteryDevice: {
        if (UPower.displayDevice && UPower.displayDevice.isPresent) {
            return UPower.displayDevice;
        }
        if (UPower.devices) {
            for (let i = 0; i < UPower.devices.values.length; i++) {
                const dev = UPower.devices.values[i];
                if (dev && (dev.type === UPowerDeviceType.Battery || (dev.nativePath && dev.nativePath.indexOf("BAT") !== -1))) {
                    return dev;
                }
            }
        }
        return null;
    }

    property bool isPresent: batteryDevice ? batteryDevice.isPresent : fallbackPresent
    property real percentage: batteryDevice ? batteryDevice.percentage : fallbackPercentage
    property bool isCharging: batteryDevice ? (batteryDevice.state === UPowerDeviceState.Charging) : fallbackCharging
    property bool isPluggedIn: batteryDevice ? (batteryDevice.state === UPowerDeviceState.Charging || batteryDevice.state === UPowerDeviceState.FullyCharged || batteryDevice.state === UPowerDeviceState.PendingCharge) : fallbackPluggedIn
    property int state: batteryDevice ? batteryDevice.state : 0
    readonly property bool onBattery: batteryDevice ? Boolean(UPower.onBattery) : (isPresent && !isPluggedIn)
    readonly property real timeToEmpty: batteryDevice ? Number(batteryDevice.timeToEmpty || 0) : 0
    readonly property real timeToFull: batteryDevice ? Number(batteryDevice.timeToFull || 0) : 0
    readonly property real changeRate: batteryDevice ? Number(batteryDevice.changeRate || 0) : 0
    readonly property bool healthSupported: batteryDevice ? Boolean(batteryDevice.healthSupported) : false
    readonly property real healthPercentage: batteryDevice ? Number(batteryDevice.healthPercentage || 0) : 0
    readonly property string batteryModel: (batteryDevice && batteryDevice.model) ? String(batteryDevice.model) : ""

    readonly property string stateText: PowerPolicy.batteryStateText(root.state, root.isPresent, root.isCharging, root.isPluggedIn)
    readonly property string remainingTimeText: root.isPresent ? PowerPolicy.estimateLabel(root.state, root.isCharging, root.timeToEmpty, root.timeToFull) : ""
    readonly property string powerWattsText: root.isPresent ? PowerPolicy.formatPowerWatts(root.changeRate) : ""

    // Native PowerProfiles daemon support (honestly gated on live D-Bus owner
    // check so unavailable hosts never render fake selectable buttons).
    property bool powerProfilesAvailable: false
    readonly property int activeProfile: PowerProfiles.profile
    readonly property bool hasPerformanceProfile: Boolean(PowerProfiles.hasPerformanceProfile)
    readonly property int degradationReason: PowerProfiles.degradationReason
    readonly property string activeProfileName: root.powerProfilesAvailable ? PowerPolicy.profileLabel(root.activeProfile) : ""
    readonly property string degradationText: root.powerProfilesAvailable ? PowerPolicy.degradationMessage(root.degradationReason) : ""
    readonly property var availableProfiles: PowerPolicy.availableProfiles(root.powerProfilesAvailable, root.hasPerformanceProfile)

    function setPowerProfile(profileEnum) {
        if (!root.powerProfilesAvailable) return false;
        const p = Number(profileEnum);
        if (p === PowerProfile.Performance && !root.hasPerformanceProfile) return false;
        if (p !== PowerProfile.PowerSaver && p !== PowerProfile.Balanced && p !== PowerProfile.Performance) return false;
        PowerProfiles.profile = p;
        return true;
    }

    // One-shot passive check for org.freedesktop.UPower.PowerProfiles or
    // net.hadess.PowerProfiles on the system bus (safe fail-closed to false).
    Process {
        id: profileDaemonProbe
        command: ["sh", "-c", "for n in org.freedesktop.UPower.PowerProfiles net.hadess.PowerProfiles; do out=$(qdbus6 --system org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.NameHasOwner \"$n\" 2>/dev/null); if [ \"$out\" = \"true\" ]; then echo true; exit 0; fi; done; echo false"]
        property string buf: ""
        stdout: SplitParser {
            onRead: data => { profileDaemonProbe.buf += data; }
        }
        onExited: exitCode => {
            root.powerProfilesAvailable = (exitCode === 0 && profileDaemonProbe.buf.trim() === "true");
            profileDaemonProbe.buf = "";
        }
    }

    // Sysfs fallback properties
    property bool fallbackPresent: false
    property real fallbackPercentage: 1.0
    property bool fallbackCharging: false
    property bool fallbackPluggedIn: false

    function refreshFallback() {
        if (!batteryDevice) {
            sysfsProc.buf = "";
            sysfsProc.running = true;
        }
    }

    Process {
        id: sysfsProc
        command: ["sh", "-c", "cat /sys/class/power_supply/BAT*/capacity 2>/dev/null | head -1; cat /sys/class/power_supply/BAT*/status 2>/dev/null | head -1"]
        property string buf: ""
        stdout: SplitParser {
            onRead: data => { sysfsProc.buf += data + "\n"; }
        }
        onExited: exitCode => {
            if (exitCode === 0 && sysfsProc.buf.trim().length > 0) {
                const lines = sysfsProc.buf.trim().split("\n");
                if (lines.length >= 1 && lines[0].trim().length > 0) {
                    const cap = parseInt(lines[0].trim());
                    if (!isNaN(cap)) {
                        root.fallbackPresent = true;
                        root.fallbackPercentage = cap / 100.0;
                    }
                }
                if (lines.length >= 2) {
                    const status = lines[1].trim().toLowerCase();
                    root.fallbackCharging = (status === "charging");
                    root.fallbackPluggedIn = (status === "charging" || status === "full");
                }
            }
            sysfsProc.buf = "";
        }
    }

    Timer {
        interval: 10000
        running: true
        repeat: true
        onTriggered: root.refreshFallback()
    }

    Component.onCompleted: {
        root.refreshFallback();
        if (Quickshell.env("WAYLAND_DISPLAY") || Quickshell.env("KDE_FULL_SESSION") === "true") {
            profileDaemonProbe.buf = "";
            profileDaemonProbe.running = true;
        }
    }
}
