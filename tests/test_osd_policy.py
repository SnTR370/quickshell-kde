#!/usr/bin/env python3
"""
Focused regressions for Section 1C: Eliminate Duplicate Default OSDs.

Verifies:
1. Default configuration disables QS-KDE's shell OSD (`osdEnabled: false`)
   so Plasma remains the single owner of audio and brightness OSD animations.
2. ConfigService persists, loads, and exposes `osdEnabled` / `setOsdEnabled`.
3. OSDHost gates visibility and BrightnessService.onOsdPulse on
   `ConfigService.osdEnabled`, stops `osdTimer` when disabled, has no custom
   VolumeOSD, and preserves BrightnessOSD for explicit standalone opt-in.
4. Working audio/brightness sliders and indicators remain intact.
5. qmllint passes cleanly on all touched files.
"""

import json
import os
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as f:
        return f.read()


class TestOsdPolicy(unittest.TestCase):
    def test_01_bar_config_defaults_osd_disabled(self):
        with open(os.path.join(REPO, "config/bar_config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        self.assertIn("osdEnabled", cfg)
        self.assertFalse(cfg["osdEnabled"])
        self.assertFalse(cfg["notificationsEnabled"])

    def test_02_config_service_osd_persistence_contract(self):
        src = read("services/config/ConfigService.qml")
        self.assertIn("property bool osdEnabled: false", src)
        self.assertIn('"osdEnabled": false', src)
        self.assertIn('"osdEnabled": root.osdEnabled', src)
        self.assertIn("root.osdEnabled = parsed.osdEnabled;", src)
        self.assertIn("function setOsdEnabled(enabled)", src)

    def test_03_osd_host_gates_on_opt_in_and_has_no_duplicate_volume_osd(self):
        src = read("modules/osd/OSDHost.qml")
        self.assertIn("visible: ConfigService.osdEnabled && osdTimer.running", src)
        self.assertIn("if (!ConfigService.osdEnabled) return;", src)
        self.assertIn("if (!ConfigService.osdEnabled) {", src)
        self.assertIn("osdTimer.stop();", src)
        self.assertIn("BrightnessOSD {", src)
        self.assertNotIn("VolumeOSD", src)

    def test_04_audio_and_brightness_controls_preserved(self):
        audio_popup = read("modules/bar/AudioPopup.qml")
        self.assertIn("AudioService.setVolume(val, false)", audio_popup)
        self.assertIn("AudioService.setInputVolume(val, false)", audio_popup)
        vol_cc = read("modules/controlcenter/VolumeControl.qml")
        self.assertIn("AudioService.setVolume(val, false)", vol_cc)
        bright_popup = read("modules/bar/BrightnessPopup.qml")
        self.assertIn("BrightnessService.setBrightnessForDisplay(", bright_popup)
        bright_cc = read("modules/controlcenter/BrightnessControl.qml")
        self.assertIn("BrightnessService.setBrightnessForDisplay(", bright_cc)
        settings = read("modules/settings/SettingsWindow.qml")
        self.assertIn("ConfigService.setOsdEnabled(!ConfigService.osdEnabled)", settings)

    def test_05_qmllint_clean(self):
        files = [
            "services/config/ConfigService.qml",
            "modules/osd/OSDHost.qml",
            "modules/osd/BrightnessOSD.qml",
            "modules/settings/SettingsWindow.qml",
        ]
        res = subprocess.run(
            ["/usr/lib/qt6/bin/qmllint"] + files,
            cwd=REPO,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)


if __name__ == "__main__":
    unittest.main()
