.pragma library

// Pure battery & power profile formatting helpers (unit-testable under Node vm).
// Never manufactures unavailable battery estimates or power-profile support.

// Mirrors Quickshell.Services.UPower.UPowerDeviceState::Enum
var STATE_UNKNOWN = 0;
var STATE_CHARGING = 1;
var STATE_DISCHARGING = 2;
var STATE_EMPTY = 3;
var STATE_FULLY_CHARGED = 4;
var STATE_PENDING_CHARGE = 5;
var STATE_PENDING_DISCHARGE = 6;

// Mirrors Quickshell.Services.UPower.PowerProfile::Enum
var PROFILE_POWER_SAVER = 0;
var PROFILE_BALANCED = 1;
var PROFILE_PERFORMANCE = 2;

// Mirrors Quickshell.Services.UPower.PerformanceDegradationReason::Enum
var DEGRADE_NONE = 0;
var DEGRADE_LAP_DETECTED = 1;
var DEGRADE_HIGH_TEMP = 2;

// Reliable upper bound for UPower time estimates (72 hours in seconds).
var MAX_RELIABLE_SECONDS = 72 * 3600;

function formatRemainingTime(seconds) {
    var s = Number(seconds);
    if (!Number.isFinite(s) || s <= 30 || s > MAX_RELIABLE_SECONDS) return "";
    var totalMinutes = Math.round(s / 60);
    if (totalMinutes <= 0) return "";
    var hours = Math.floor(totalMinutes / 60);
    var mins = totalMinutes % 60;
    if (hours > 0 && mins > 0) return hours + "h " + mins + "m";
    if (hours > 0) return hours + "h";
    return mins + "m";
}

function batteryStateText(state, isPresent, isCharging, isPluggedIn) {
    if (!isPresent) return "AC Power";
    var st = Number(state);
    if (st === STATE_CHARGING || isCharging) return "Charging";
    if (st === STATE_FULLY_CHARGED) return "Fully Charged";
    if (st === STATE_DISCHARGING) return "On Battery";
    if (st === STATE_PENDING_CHARGE) return "Plugged In (Not Charging)";
    if (st === STATE_PENDING_DISCHARGE) return "Discharging";
    if (st === STATE_EMPTY) return "Empty";
    if (isPluggedIn) return "Plugged In";
    return "On Battery";
}

function estimateLabel(state, isCharging, timeToEmpty, timeToFull) {
    var st = Number(state);
    if (st === STATE_CHARGING || isCharging) {
        var fullStr = formatRemainingTime(timeToFull);
        return fullStr ? (fullStr + " until full") : "";
    }
    if (st === STATE_DISCHARGING || st === STATE_PENDING_DISCHARGE) {
        var emptyStr = formatRemainingTime(timeToEmpty);
        return emptyStr ? (emptyStr + " remaining") : "";
    }
    return "";
}

function formatPowerWatts(changeRate) {
    var w = Math.abs(Number(changeRate));
    if (!Number.isFinite(w) || w < 0.2 || w > 500) return "";
    return (Math.round(w * 10) / 10).toFixed(1) + " W";
}

function profileLabel(profileEnum) {
    var p = Number(profileEnum);
    if (p === PROFILE_POWER_SAVER) return "Power Saver";
    if (p === PROFILE_PERFORMANCE) return "Performance";
    if (p === PROFILE_BALANCED) return "Balanced";
    return "Balanced";
}

function availableProfiles(supported, hasPerformance) {
    if (!supported) return [];
    var list = [
        { id: PROFILE_POWER_SAVER, name: "Power Saver", icon: "battery-profile-powersave" },
        { id: PROFILE_BALANCED, name: "Balanced", icon: "battery-profile-balanced" }
    ];
    if (hasPerformance) {
        list.push({ id: PROFILE_PERFORMANCE, name: "Performance", icon: "battery-profile-performance" });
    }
    return list;
}

function degradationMessage(reason) {
    var r = Number(reason);
    if (r === DEGRADE_HIGH_TEMP) return "Performance limited due to high temperature.";
    if (r === DEGRADE_LAP_DETECTED) return "Performance limited while on lap.";
    return "";
}
