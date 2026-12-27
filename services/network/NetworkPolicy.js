.pragma library

// Pure NetworkManager / Quickshell.Networking presentation & sorting helpers.
// Zero QML/Qt/D-Bus dependencies so every branch is unit-testable under Node vm.

// Mirrors Quickshell.Networking.WifiSecurityType::Enum values.
var SEC_WPA3_SUITE_B = 0;
var SEC_SAE = 1;
var SEC_WPA2_EAP = 2;
var SEC_WPA2_PSK = 3;
var SEC_WPA_EAP = 4;
var SEC_WPA_PSK = 5;
var SEC_STATIC_WEP = 6;
var SEC_DYNAMIC_WEP = 7;
var SEC_LEAP = 8;
var SEC_OWE = 9;
var SEC_OPEN = 10;
var SEC_UNKNOWN = 11;

// Mirrors Quickshell.Networking.ConnectionState::Enum values.
var STATE_UNKNOWN = 0;
var STATE_CONNECTING = 1;
var STATE_CONNECTED = 2;
var STATE_DISCONNECTING = 3;
var STATE_DISCONNECTED = 4;

// Mirrors Quickshell.Networking.ConnectionFailReason::Enum values.
var FAIL_UNKNOWN = 0;
var FAIL_NO_SECRETS = 1;
var FAIL_CLIENT_DISCONNECTED = 2;
var FAIL_CLIENT_FAILED = 3;
var FAIL_AUTH_TIMEOUT = 4;
var FAIL_NETWORK_LOST = 5;

// Mirrors Quickshell.Networking.NetworkConnectivity::Enum values.
var CONN_UNKNOWN = 0;
var CONN_NONE = 1;
var CONN_PORTAL = 2;
var CONN_LIMITED = 3;
var CONN_FULL = 4;

function classifySecurity(security) {
    if (typeof security === "string") {
        var s = security.trim().toLowerCase();
        if (s === "open" || s === "owe") return "open";
        if (s === "wpapsk" || s === "wpa2psk" || s === "sae" || s === "staticwep") return "psk";
        if (s === "wpaeap" || s === "wpa2eap" || s === "wpa3suiteb192" || s === "dynamicwep" || s === "leap") return "enterprise";
        return "unknown";
    }
    var n = Number(security);
    if (n === SEC_OPEN || n === SEC_OWE) return "open";
    if (n === SEC_WPA_PSK || n === SEC_WPA2_PSK || n === SEC_SAE || n === SEC_STATIC_WEP) return "psk";
    if (n === SEC_WPA_EAP || n === SEC_WPA2_EAP || n === SEC_WPA3_SUITE_B || n === SEC_DYNAMIC_WEP || n === SEC_LEAP) return "enterprise";
    return "unknown";
}

function isSecured(security) {
    var cls = classifySecurity(security);
    return cls === "psk" || cls === "enterprise";
}

function isEnterpriseSecurity(security) {
    return classifySecurity(security) === "enterprise";
}

function needsPassphrase(network) {
    if (!network) return false;
    if (network.connected || network.known) return false;
    return classifySecurity(network.security) === "psk";
}

function securityLabel(security) {
    var cls = classifySecurity(security);
    if (cls === "open") return "Open";
    if (cls === "enterprise") return "Enterprise";
    if (cls === "psk") {
        if (Number(security) === SEC_SAE) return "WPA3";
        if (Number(security) === SEC_WPA2_PSK) return "WPA2";
        if (Number(security) === SEC_WPA_PSK) return "WPA";
        return "Secured";
    }
    return "";
}

function signalPercent(rawStrength) {
    if (rawStrength === null || rawStrength === undefined) return -1;
    var n = Number(rawStrength);
    if (!Number.isFinite(n) || n < 0) return -1;
    if (n <= 1.0) return Math.max(0, Math.min(100, Math.round(n * 100)));
    return Math.max(0, Math.min(100, Math.round(n)));
}

function signalIconName(strengthPct) {
    var p = Number(strengthPct);
    if (!Number.isFinite(p) || p < 0) return "network-wireless-signal-none";
    if (p >= 75) return "network-wireless-signal-excellent";
    if (p >= 50) return "network-wireless-signal-good";
    if (p >= 25) return "network-wireless-signal-ok";
    if (p > 0) return "network-wireless-signal-weak";
    return "network-wireless-signal-none";
}

function stateLabel(state) {
    var n = Number(state);
    if (n === STATE_CONNECTING) return "Connecting…";
    if (n === STATE_CONNECTED) return "Connected";
    if (n === STATE_DISCONNECTING) return "Disconnecting…";
    if (n === STATE_DISCONNECTED) return "Disconnected";
    return "";
}

function failReasonMessage(reason) {
    var n = Number(reason);
    if (n === FAIL_NO_SECRETS) return "Authentication required or incorrect password.";
    if (n === FAIL_AUTH_TIMEOUT) return "Authentication timed out.";
    if (n === FAIL_NETWORK_LOST) return "Network is no longer in range.";
    if (n === FAIL_CLIENT_DISCONNECTED) return "Connection cancelled or disconnected.";
    if (n === FAIL_CLIENT_FAILED) return "Wi-Fi connection failed.";
    return "Could not connect to network.";
}

function connectivityLabel(connectivity) {
    var n = Number(connectivity);
    if (n === CONN_FULL) return "Online";
    if (n === CONN_LIMITED) return "Limited connectivity";
    if (n === CONN_PORTAL) return "Portal sign-in required";
    if (n === CONN_NONE) return "No internet access";
    return "";
}

function formatLinkSpeed(mbps) {
    var n = Number(mbps);
    if (!Number.isFinite(n) || n <= 0) return "";
    if (n >= 1000) {
        var gbps = n / 1000;
        var rounded = Math.round(gbps * 10) / 10;
        return (rounded === Math.floor(rounded) ? String(Math.floor(rounded)) : String(rounded)) + " Gbps";
    }
    return Math.round(n) + " Mbps";
}

function _networkPriority(net) {
    if (!net) return -1;
    if (net.connected) return 4;
    if (Number(net.state) === STATE_CONNECTING || net.stateChanging) return 3;
    if (net.known) return 2;
    return 1;
}

// Deduplicate multi-BSSID Wi-Fi entries by SSID (keeping the active/known/
// strongest access point) and sort cleanly: connected -> connecting -> saved
// -> strongest signal -> alphabetical SSID.
function sortAndDedupeWifiNetworks(rawList) {
    if (!rawList || !rawList.length) return [];
    var byName = {};
    for (var i = 0; i < rawList.length; i++) {
        var net = rawList[i];
        if (!net) continue;
        var ssid = String(net.name || "").trim();
        if (!ssid) continue;
        var existing = byName[ssid];
        if (!existing) {
            byName[ssid] = net;
            continue;
        }
        var pNew = _networkPriority(net);
        var pOld = _networkPriority(existing);
        if (pNew > pOld || (pNew === pOld && signalPercent(net.signalStrength) > signalPercent(existing.signalStrength))) {
            byName[ssid] = net;
        }
    }
    var out = [];
    for (var key in byName) {
        if (Object.prototype.hasOwnProperty.call(byName, key)) {
            out.push(byName[key]);
        }
    }
    out.sort(function(a, b) {
        var pa = _networkPriority(a);
        var pb = _networkPriority(b);
        if (pa !== pb) return pb - pa;
        var sa = signalPercent(a.signalStrength);
        var sb = signalPercent(b.signalStrength);
        if (sa !== sb) return sb - sa;
        return String(a.name || "").localeCompare(String(b.name || ""));
    });
    return out;
}
