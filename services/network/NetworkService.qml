pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Networking
import "../core/Log.js" as Log
import "../applications/LaunchEnv.js" as LaunchEnv
import "NetworkPolicy.js" as NetworkPolicy

Singleton {
    id: root

    readonly property bool available: Networking.backend !== NetworkBackendType.None
    readonly property var devices: (Networking.devices && Networking.devices.values) ? Networking.devices.values : []
    readonly property int connectivity: Networking.connectivity
    readonly property string connectivityText: NetworkPolicy.connectivityLabel(root.connectivity)
    readonly property bool wifiEnabled: Networking.wifiEnabled
    readonly property bool wifiHardwareEnabled: Networking.wifiHardwareEnabled

    // Device discovery (wired & Wi-Fi)
    readonly property var wiredDevices: {
        const res = [];
        for (let i = 0; i < devices.length; i++) {
            const dev = devices[i];
            if (dev && dev.type === DeviceType.Wired) res.push(dev);
        }
        return res;
    }

    readonly property var wifiDevices: {
        const res = [];
        for (let i = 0; i < devices.length; i++) {
            const dev = devices[i];
            if (dev && dev.type === DeviceType.Wifi) res.push(dev);
        }
        return res;
    }

    readonly property var primaryWifiDevice: {
        for (let i = 0; i < wifiDevices.length; i++) {
            if (wifiDevices[i] && wifiDevices[i].connected) return wifiDevices[i];
        }
        return wifiDevices.length > 0 ? wifiDevices[0] : null;
    }

    readonly property bool hasWifiDevice: primaryWifiDevice !== null
    readonly property bool hasWiredDevice: wiredDevices.length > 0

    // Active connected device discovery via declarative property bindings
    readonly property var activeWired: {
        for (let i = 0; i < wiredDevices.length; i++) {
            const dev = wiredDevices[i];
            if (dev && dev.connected) return dev;
        }
        return null;
    }

    readonly property var activeWifi: {
        for (let i = 0; i < wifiDevices.length; i++) {
            const dev = wifiDevices[i];
            if (dev && dev.connected) return dev;
        }
        return null;
    }

    readonly property var activeWifiNetwork: {
        if (!activeWifi || !activeWifi.networks || !activeWifi.networks.values) return null;
        const nets = activeWifi.networks.values;
        for (let j = 0; j < nets.length; j++) {
            if (nets[j] && nets[j].connected) return nets[j];
        }
        return null;
    }

    readonly property var wifiNetworks: {
        if (!primaryWifiDevice || !primaryWifiDevice.networks || !primaryWifiDevice.networks.values) return [];
        if (!root.wifiEnabled || !root.wifiHardwareEnabled) return [];
        return NetworkPolicy.sortAndDedupeWifiNetworks(primaryWifiDevice.networks.values);
    }

    // Reactive status properties (preserving all existing consumers)
    readonly property bool connected: activeWired !== null || activeWifi !== null
    readonly property string connectionType: activeWired !== null ? "ethernet" : (activeWifi !== null ? "wifi" : (devices.length > 0 ? "disconnected" : "unknown"))
    readonly property string activeDeviceName: activeWired ? (activeWired.name || "Wired") : (activeWifi ? (activeWifi.name || "Wi-Fi") : "")
    readonly property string hardwareAddress: activeWired ? (activeWired.address || "") : (activeWifi ? (activeWifi.address || "") : "")
    readonly property string ssid: activeWifiNetwork ? (activeWifiNetwork.name || "") : (activeWifi ? "Wi-Fi" : "")
    readonly property int signalStrength: activeWifiNetwork ? NetworkPolicy.signalPercent(activeWifiNetwork.signalStrength) : -1
    readonly property string wiredLinkSpeedText: activeWired ? NetworkPolicy.formatLinkSpeed(activeWired.linkSpeed) : ""

    // In-shell connection feedback (ephemeral; credentials are never stored)
    property var _pendingNetwork: null
    property string pendingNetworkName: ""
    property string statusMessage: ""
    property bool statusIsError: false

    // Ref-counted live Wi-Fi scanner: active ONLY while a Network UI surface
    // is open, so zero background scanning runs at idle.
    property int _scanRefCount: 0
    readonly property bool scanning: _scanRefCount > 0 && root.hasWifiDevice && root.wifiEnabled && root.wifiHardwareEnabled

    function _syncScanner() {
        const shouldScan = root._scanRefCount > 0 && root.wifiEnabled && root.wifiHardwareEnabled;
        for (let i = 0; i < wifiDevices.length; i++) {
            const dev = wifiDevices[i];
            if (dev && dev.scannerEnabled !== shouldScan) {
                dev.scannerEnabled = shouldScan;
            }
        }
    }

    function acquireScan() {
        root._scanRefCount += 1;
        root._syncScanner();
    }

    function releaseScan() {
        root._scanRefCount = Math.max(0, root._scanRefCount - 1);
        root._syncScanner();
    }

    function triggerRescan() {
        if (!root.hasWifiDevice || !root.wifiEnabled || !root.wifiHardwareEnabled) return;
        for (let i = 0; i < wifiDevices.length; i++) {
            const dev = wifiDevices[i];
            if (dev) {
                dev.scannerEnabled = false;
                dev.scannerEnabled = true;
            }
        }
    }

    onWifiEnabledChanged: {
        root._syncScanner();
        if (!root.wifiEnabled) {
            root.clearStatus();
        }
    }
    onWifiHardwareEnabledChanged: root._syncScanner()
    onWifiDevicesChanged: root._syncScanner()

    function clearStatus() {
        root.statusMessage = "";
        root.statusIsError = false;
    }

    function setWifiEnabled(enabled) {
        if (!root.available || !root.wifiHardwareEnabled) return false;
        Networking.wifiEnabled = Boolean(enabled);
        return true;
    }

    function toggleWifi() {
        return root.setWifiEnabled(!root.wifiEnabled);
    }

    function connectToNetwork(network, passphrase) {
        if (!network || !root.available) return false;
        if (NetworkPolicy.isEnterpriseSecurity(network.security) && !network.known) {
            root.statusMessage = "Enterprise Wi-Fi requires KDE Network Settings for authentication.";
            root.statusIsError = true;
            return false;
        }
        root._pendingNetwork = network;
        root.pendingNetworkName = String(network.name || "");
        root.statusMessage = "Connecting to " + root.pendingNetworkName + "…";
        root.statusIsError = false;
        if (passphrase !== undefined && passphrase !== null && String(passphrase).length > 0 && typeof network.connectWithPsk === "function") {
            network.connectWithPsk(String(passphrase));
        } else if (typeof network.connect === "function") {
            network.connect();
        } else {
            root.statusMessage = "Unable to initiate connection.";
            root.statusIsError = true;
            return false;
        }
        return true;
    }

    function disconnectNetwork(network) {
        if (!network || typeof network.disconnect !== "function") return false;
        root.clearStatus();
        network.disconnect();
        return true;
    }

    function disconnectDevice(device) {
        if (!device || typeof device.disconnect !== "function") return false;
        root.clearStatus();
        device.disconnect();
        return true;
    }

    function forgetNetwork(network) {
        if (!network || typeof network.forget !== "function") return false;
        root.clearStatus();
        network.forget();
        return true;
    }

    Connections {
        target: root._pendingNetwork
        ignoreUnknownSignals: true
        function onConnectionFailed(reason) {
            root.statusMessage = NetworkPolicy.failReasonMessage(reason);
            root.statusIsError = true;
            root._pendingNetwork = null;
            root.pendingNetworkName = "";
        }
        function onConnectedChanged() {
            if (root._pendingNetwork && root._pendingNetwork.connected) {
                root.statusMessage = "Connected to " + (root._pendingNetwork.name || "network");
                root.statusIsError = false;
                root._pendingNetwork = null;
                root.pendingNetworkName = "";
            }
        }
        function onStateChanged() {
            if (!root._pendingNetwork) return;
            if (root._pendingNetwork.state === ConnectionState.Disconnected && !root._pendingNetwork.connected && !root.statusIsError) {
                root._pendingNetwork = null;
                root.pendingNetworkName = "";
            }
        }
    }

    function openNetworkSettings() {
        const cmd = ["kcmshell6", "kcm_networkmanagement"];
        const envOverrides = LaunchEnv.userAppEnvironmentOverrides({
            home: Quickshell.env("HOME"),
            xdgConfigHome: Quickshell.env("XDG_CONFIG_HOME"),
            xdgCacheHome: Quickshell.env("XDG_CACHE_HOME"),
            xdgRuntimeDir: Quickshell.env("XDG_RUNTIME_DIR"),
            userXdgConfigHome: Quickshell.env("QS_KDE_USER_XDG_CONFIG_HOME"),
            userXdgCacheHome: Quickshell.env("QS_KDE_USER_XDG_CACHE_HOME")
        });
        if (envOverrides) {
            Quickshell.execDetached({ command: cmd, environment: envOverrides });
        } else {
            Quickshell.execDetached(cmd);
        }
    }
}
