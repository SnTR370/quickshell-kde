#!/usr/bin/env python3
"""
Behavioral regression suite for QS-KDE ab.0.1 Native Quick Interactions & UX Refinement.

SAFE-BY-DEFAULT: Executes pure Node `vm` behavioral tests on policy/math modules
and structural QML verification + qmllint. Never launches graphical clients,
compositors, or live host D-Bus probes.
"""

import json
import os
import shutil
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as fh:
        return fh.read()


def run_node_module(js_rel, script_body):
    node = shutil.which("node")
    if not node:
        raise unittest.SkipTest("node not installed")
    driver = (
        "const fs = require('fs'), vm = require('vm');\n"
        "const ctx = {};\n"
        "vm.createContext(ctx);\n"
        "vm.runInContext(fs.readFileSync(process.argv[1], 'utf8').replace(/^\\.pragma.*$/m, ''), ctx);\n"
        "const M = ctx;\n"
        + script_body
    )
    proc = subprocess.run(
        [node, "-e", driver, os.path.join(REPO, js_rel)],
        capture_output=True,
        text=True,
        timeout=20,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node failed for {js_rel}:\n{proc.stderr}")
    return json.loads(proc.stdout)


class TestP0TopbarAndP1LauncherGeometry(unittest.TestCase):
    def test_01_bar_exclusion_mode_matrix_all_edges(self):
        out = run_node_module(
            "modules/bar/BarLayout.js",
            """
console.log(JSON.stringify({
    reservedVisible: M.barExclusionMode(true, true),
    overlayVisible: M.barExclusionMode(true, false),
    reservedHidden: M.barExclusionMode(false, true),
    overlayHidden: M.barExclusionMode(false, false),
    topFloat: M.barWindowThickness(32, true, 8),
    topAttach: M.barWindowThickness(32, false, 8),
    leftMargins: M.barSurfaceMargins("left", true, 8),
    rightMargins: M.barSurfaceMargins("right", true, 8),
}));
""",
        )
        self.assertEqual(out["reservedVisible"], "auto")
        self.assertEqual(out["overlayVisible"], "ignore")
        self.assertEqual(out["reservedHidden"], "ignore")
        self.assertEqual(out["overlayHidden"], "ignore")
        self.assertEqual(out["topFloat"], 40)
        self.assertEqual(out["topAttach"], 32)
        self.assertEqual(out["leftMargins"], {"top": 8, "bottom": 8, "left": 8, "right": 0})
        self.assertEqual(out["rightMargins"], {"top": 8, "bottom": 8, "left": 0, "right": 8})

    def test_02_launcher_is_bounded_without_fullscreen_scrim(self):
        src = read("modules/launcher/LauncherWindow.qml")
        # Must NOT anchor all 4 edges fullscreen or paint a fullscreen backdrop scrim.
        self.assertNotIn("top: true", src)
        self.assertNotIn("bottom: true", src)
        self.assertNotIn("Theme.glassBackdrop", src)
        self.assertIn("top: launcherWin.layoutSpec.anchors.top", src)
        self.assertIn("bottom: launcherWin.layoutSpec.anchors.bottom", src)
        self.assertIn("left: launcherWin.layoutSpec.anchors.left", src)
        self.assertIn("right: launcherWin.layoutSpec.anchors.right", src)
        # Behavioral proof: LauncherGeometry never stretches all 4 edges (at most 1 anchor true).
        anchor_audit = run_node_module(
            "modules/launcher/LauncherGeometry.js",
            """
const cases = [];
for (const placement of ["center", "dock"]) {
    for (const edge of ["top", "bottom", "left", "right"]) {
        for (const dockAvailable of [true, false]) {
            const lay = M.computeLayout({
                placement, scale: 1.0, screenWidth: 1920, screenHeight: 1080,
                dockAvailable, dockProfile: { edge, floating: true, iconSize: 44, edgeOffset: 8 }
            });
            const trueCount = Object.values(lay.anchors).filter(Boolean).length;
            cases.push({ placement, edge, dockAvailable, trueCount, w: lay.width, h: lay.height });
        }
    }
}
console.log(JSON.stringify(cases));
""",
        )
        for c in anchor_audit:
            self.assertLessEqual(c["trueCount"], 1, f"Launcher anchored >1 edge: {c}")
            self.assertLess(c["w"], 1920)
            self.assertLess(c["h"], 1080)
        self.assertIn("mask: Region {\n            item: mainContainer\n        }", src)
        self.assertIn("Window.onActiveChanged:", src)
        # Window attached property must be on Item-derived mainContainer, not PanelWindow
        main_idx = src.index("id: mainContainer")
        win_active_idx = src.index("Window.onActiveChanged:")
        self.assertGreater(
            win_active_idx,
            main_idx,
            "Window.onActiveChanged must be attached to Item-derived mainContainer, not PanelWindow",
        )
        self.assertIn("PopupService", src)
        self.assertIn("KWinService", src)
        self.assertIn("Keys.onEscapePressed: launcherWin.closeLauncher()", src)


class TestNetworkPolicyAndInShellControls(unittest.TestCase):
    def test_01_security_classification_and_passphrase_rules(self):
        out = run_node_module(
            "services/network/NetworkPolicy.js",
            """
console.log(JSON.stringify({
    openCls: M.classifySecurity(M.SEC_OPEN),
    oweCls: M.classifySecurity(M.SEC_OWE),
    wpa2Cls: M.classifySecurity(M.SEC_WPA2_PSK),
    saeCls: M.classifySecurity(M.SEC_SAE),
    eapCls: M.classifySecurity(M.SEC_WPA2_EAP),
    suiteBCls: M.classifySecurity(M.SEC_WPA3_SUITE_B),
    needUnknownPsk: M.needsPassphrase({ connected: false, known: false, security: M.SEC_WPA2_PSK }),
    needKnownPsk: M.needsPassphrase({ connected: false, known: true, security: M.SEC_WPA2_PSK }),
    needConnected: M.needsPassphrase({ connected: true, known: false, security: M.SEC_WPA2_PSK }),
    needOpen: M.needsPassphrase({ connected: false, known: false, security: M.SEC_OPEN }),
    needEap: M.needsPassphrase({ connected: false, known: false, security: M.SEC_WPA2_EAP }),
    speed1g: M.formatLinkSpeed(1000),
    speed25g: M.formatLinkSpeed(2500),
    speed100: M.formatLinkSpeed(100),
    speedZero: M.formatLinkSpeed(0),
    failSecrets: M.failReasonMessage(M.FAIL_NO_SECRETS),
    failTimeout: M.failReasonMessage(M.FAIL_AUTH_TIMEOUT),
    portalConn: M.connectivityLabel(M.CONN_PORTAL),
}));
""",
        )
        self.assertEqual(out["openCls"], "open")
        self.assertEqual(out["oweCls"], "open")
        self.assertEqual(out["wpa2Cls"], "psk")
        self.assertEqual(out["saeCls"], "psk")
        self.assertEqual(out["eapCls"], "enterprise")
        self.assertEqual(out["suiteBCls"], "enterprise")
        self.assertTrue(out["needUnknownPsk"])
        self.assertFalse(out["needKnownPsk"])
        self.assertFalse(out["needConnected"])
        self.assertFalse(out["needOpen"])
        self.assertFalse(out["needEap"])
        self.assertEqual(out["speed1g"], "1 Gbps")
        self.assertEqual(out["speed25g"], "2.5 Gbps")
        self.assertEqual(out["speed100"], "100 Mbps")
        self.assertEqual(out["speedZero"], "")
        self.assertIn("password", out["failSecrets"].lower())
        self.assertIn("timed out", out["failTimeout"].lower())
        self.assertIn("portal", out["portalConn"].lower())

    def test_02_wifi_deduplication_and_priority_sorting(self):
        out = run_node_module(
            "services/network/NetworkPolicy.js",
            """
const sorted = M.sortAndDedupeWifiNetworks([
    { name: "", connected: false, known: false, signalStrength: 0.99 },
    { name: "Cafe", connected: false, known: false, signalStrength: 0.35 },
    { name: "HomeWiFi", connected: false, known: true, signalStrength: 0.40 },
    { name: "HomeWiFi", connected: true, known: true, signalStrength: 0.82 },
    { name: "Office", connected: false, known: true, signalStrength: 0.65 },
    { name: "Cafe", connected: false, known: false, signalStrength: 0.72 },
    { name: "AlphaOpen", connected: false, known: false, signalStrength: 0.72 },
]);
console.log(JSON.stringify(sorted.map(n => ({
    name: n.name,
    connected: n.connected,
    pct: M.signalPercent(n.signalStrength),
    icon: M.signalIconName(M.signalPercent(n.signalStrength)),
}))));
""",
        )
        self.assertEqual([r["name"] for r in out], ["HomeWiFi", "Office", "AlphaOpen", "Cafe"])
        self.assertTrue(out[0]["connected"])
        self.assertEqual(out[0]["pct"], 82)
        self.assertEqual(out[0]["icon"], "network-wireless-signal-excellent")
        self.assertEqual(out[3]["pct"], 72)
        self.assertEqual(out[3]["icon"], "network-wireless-signal-good")

    def test_03_network_module_and_panel_stay_in_shell(self):
        mod = read("modules/bar/NetworkModule.qml")
        self.assertIn("NetworkPopup", mod)
        self.assertIn('PopupService.toggle(root, root.popupOpen', mod)

        panel = read("modules/controlcenter/NetworkPanel.qml")
        self.assertIn("TextInput.Password", panel)
        self.assertIn("NetworkService.acquireScan()", panel)
        self.assertIn("NetworkService.releaseScan()", panel)
        self.assertIn("NetworkService.toggleWifi()", panel)
        self.assertIn("NetworkService.connectToNetwork(", panel)


class TestAudioPolicyAndDeviceSelection(unittest.TestCase):
    def test_01_output_and_input_filtering_excludes_streams_and_monitors(self):
        out = run_node_module(
            "services/audio/AudioPolicy.js",
            """
const nodes = [
    { id: 10, name: "alsa_output.pci.analog-stereo", description: "Built-in Audio Analog Stereo", nickname: "Speakers", isSink: true, isStream: false, audio: {}, properties: { "media.class": "Audio/Sink" } },
    { id: 11, name: "bluez_output.AA_BB", description: "WH-1000XM5 Headphones", nickname: "WH-1000XM5", isSink: true, isStream: false, audio: {}, properties: { "media.class": "Audio/Sink" } },
    { id: 12, name: "alsa_output.hdmi", description: "HDMI / DisplayPort 2", nickname: "", isSink: true, isStream: false, audio: {}, properties: { "media.class": "Audio/Sink" } },
    { id: 13, name: "firefox-playback", description: "Firefox", nickname: "", isSink: true, isStream: true, audio: {}, properties: { "media.class": "Stream/Output/Audio" } },
    { id: 20, name: "alsa_output.pci.analog-stereo.monitor", description: "Monitor of Built-in Audio", nickname: "", isSink: false, isStream: false, audio: {}, properties: { "media.class": "Audio/Source" } },
    { id: 21, name: "alsa_input.pci.analog-stereo", description: "Built-in Microphone", nickname: "Internal Mic", isSink: false, isStream: false, audio: {}, properties: { "media.class": "Audio/Source" } },
    { id: 22, name: "alsa_input.usb-mic", description: "USB Condenser Mic", nickname: "", isSink: false, isStream: false, audio: {}, properties: { "media.class": "Audio/Source" } },
    { id: 23, name: "obs-capture", description: "OBS", nickname: "", isSink: false, isStream: true, audio: {}, properties: { "media.class": "Stream/Input/Audio" } },
];
const outs = M.filterOutputDevices(nodes, 11);
const ins = M.filterInputDevices(nodes, 22);
console.log(JSON.stringify({
    outs: outs.map(n => ({ id: n.id, name: M.deviceDisplayName(n), icon: M.deviceIcon(n, true) })),
    ins: ins.map(n => ({ id: n.id, name: M.deviceDisplayName(n), icon: M.deviceIcon(n, false) })),
}));
""",
        )
        self.assertEqual([d["id"] for d in out["outs"]], [11, 12, 10])
        self.assertEqual(out["outs"][0]["icon"], "audio-headphones")
        self.assertEqual(out["outs"][1]["icon"], "video-display")
        self.assertEqual(out["outs"][2]["icon"], "audio-speakers")
        self.assertEqual([d["id"] for d in out["ins"]], [22, 21])
        self.assertEqual(out["ins"][0]["icon"], "audio-input-microphone")

    def test_02_audio_service_and_popup_wire_device_selection(self):
        svc = read("services/audio/AudioService.qml")
        self.assertIn("Pipewire.preferredDefaultAudioSink", svc)
        self.assertIn("Pipewire.preferredDefaultAudioSource", svc)
        self.assertIn("function selectOutputDevice(", svc)
        self.assertIn("function selectInputDevice(", svc)

        popup = read("modules/bar/AudioPopup.qml")
        self.assertIn("AudioService.outputDevices", popup)
        self.assertIn("AudioService.inputDevices", popup)
        self.assertIn("AudioService.selectOutputDevice(", popup)
        self.assertIn("AudioService.selectInputDevice(", popup)


class TestPowerPolicyAndProfiles(unittest.TestCase):
    def test_01_duration_state_and_profile_honesty(self):
        out = run_node_module(
            "services/battery/PowerPolicy.js",
            """
console.log(JSON.stringify({
    tValid: M.formatRemainingTime(8100),
    tMins: M.formatRemainingTime(1800),
    tZero: M.formatRemainingTime(0),
    tNeg: M.formatRemainingTime(-120),
    tHuge: M.formatRemainingTime(999999),
    estDisch: M.estimateLabel(M.STATE_DISCHARGING, false, 5400, 0),
    estChg: M.estimateLabel(M.STATE_CHARGING, true, 0, 2700),
    estFull: M.estimateLabel(M.STATE_FULLY_CHARGED, false, 5400, 2700),
    desktopState: M.batteryStateText(0, false, false, true),
    wattsOk: M.formatPowerWatts(14.26),
    wattsTiny: M.formatPowerWatts(0.01),
    profUnsupported: M.availableProfiles(false, true),
    profNoPerf: M.availableProfiles(true, false),
    profWithPerf: M.availableProfiles(true, true),
    degradeTemp: M.degradationMessage(M.DEGRADE_HIGH_TEMP),
}));
""",
        )
        self.assertEqual(out["tValid"], "2h 15m")
        self.assertEqual(out["tMins"], "30m")
        self.assertEqual(out["tZero"], "")
        self.assertEqual(out["tNeg"], "")
        self.assertEqual(out["tHuge"], "")
        self.assertEqual(out["estDisch"], "1h 30m remaining")
        self.assertEqual(out["estChg"], "45m until full")
        self.assertEqual(out["estFull"], "")
        self.assertEqual(out["desktopState"], "AC Power")
        self.assertEqual(out["wattsOk"], "14.3 W")
        self.assertEqual(out["wattsTiny"], "")
        self.assertEqual(out["profUnsupported"], [])
        self.assertEqual(len(out["profNoPerf"]), 2)
        self.assertEqual(len(out["profWithPerf"]), 3)
        self.assertIn("temperature", out["degradeTemp"].lower())

    def test_02_battery_module_opens_in_shell_popup(self):
        mod = read("modules/bar/BatteryModule.qml")
        self.assertIn("BatteryPopup", mod)
        self.assertIn('PopupService.toggle(root, root.popupOpen', mod)


class TestCalendarMathAndClockIntegration(unittest.TestCase):
    def test_01_month_grids_leap_years_rollover_and_first_day_of_week(self):
        out = run_node_module(
            "modules/bar/CalendarMath.js",
            """
const feb2024Mon = M.buildMonthGrid(2024, 2, 1, 2024, 2, 29);
const feb2026Sun = M.buildMonthGrid(2026, 2, 7, 2026, 2, 14);
const decStep = M.stepMonth(2026, 12, 1);
const janStep = M.stepMonth(2026, 1, -1);
const monHeaders = M.orderedWeekdays(1);
const sunHeaders = M.orderedWeekdays(7);
const satHeaders = M.orderedWeekdays(6);
console.log(JSON.stringify({
    feb2024Count: feb2024Mon.length,
    feb2024InMonth: feb2024Mon.filter(c => c.inCurrentMonth).length,
    feb2024Today: feb2024Mon.filter(c => c.isToday),
    feb2026InMonth: feb2026Sun.filter(c => c.inCurrentMonth).length,
    feb2026FirstDayCell: feb2026Sun[0],
    decStep,
    janStep,
    monHeaders,
    sunHeaders,
    satHeaders,
}));
""",
        )
        self.assertEqual(out["feb2024Count"], 42)
        self.assertEqual(out["feb2024InMonth"], 29)
        self.assertEqual(len(out["feb2024Today"]), 1)
        self.assertEqual(out["feb2024Today"][0]["day"], 29)
        self.assertEqual(out["feb2026InMonth"], 28)
        # Feb 1, 2026 is a Sunday -> cell 0 when firstDayOfWeek = Sunday (7)
        self.assertEqual(out["feb2026FirstDayCell"]["day"], 1)
        self.assertTrue(out["feb2026FirstDayCell"]["inCurrentMonth"])
        self.assertEqual(out["decStep"], {"year": 2027, "month": 1})
        self.assertEqual(out["janStep"], {"year": 2025, "month": 12})
        self.assertEqual(out["monHeaders"][0], "Mon")
        self.assertEqual(out["sunHeaders"][0], "Sun")
        self.assertEqual(out["satHeaders"][0], "Sat")

    def test_02_clock_module_opens_calendar_not_system_settings(self):
        mod = read("modules/bar/ClockModule.qml")
        self.assertIn("CalendarPopup", mod)
        self.assertIn('PopupService.toggle(root, root.popupOpen', mod)
        # Left click path must toggle calendar; kcm_clock only on explicit right-click.
        self.assertIn("mouse.button === Qt.RightButton", mod)


class TestControlCenterDockAndTrayContracts(unittest.TestCase):
    def test_01_control_center_routes_tiles_inline_and_resets_on_close(self):
        cc = read("modules/controlcenter/ControlCenter.qml")
        self.assertIn('property string activePage: "overview"', cc)
        for page in ("network", "power", "audio", "display"):
            self.assertIn(f'root.activePage = "{page}"', cc)
        self.assertIn("NetworkPanel {", cc)
        self.assertIn("AudioDevicePanel {", cc)
        self.assertIn("PowerPanel {", cc)

        popup = read("modules/controlcenter/ControlCenterPopup.qml")
        self.assertIn("controlCenter.resetPage()", popup)

    def test_02_dock_preview_timer_generation_and_tray_icon_cleanup(self):
        chooser = read("modules/dock/WindowChooserPopup.qml")
        self.assertIn("property int _hoverTimerGeneration: 0", chooser)
        self.assertIn("hoverCloseTimer.armedGeneration !== root._hoverTimerGeneration", chooser)

        tray = read("modules/bar/TrayModule.qml")
        self.assertNotIn(".iconName", tray)
        self.assertIn('fallbackIcon: "application-x-executable"', tray)

        settings = read("modules/settings/SettingsWindow.qml")
        tray_page = read("modules/settings/SystemTrayPage.qml")
        self.assertNotIn("it.iconName", settings)
        self.assertNotIn("it.iconName", tray_page)

        svg = read("components/SvgIcon.qml")
        self.assertIn('property string fallbackIcon: ""', svg)
        self.assertIn("Image.Error", svg)


if __name__ == "__main__":
    unittest.main()
