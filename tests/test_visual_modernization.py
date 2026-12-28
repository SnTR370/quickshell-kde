#!/usr/bin/env python3
"""Focused contract tests for AB-01 visual modernization & reduced-motion support.

Verifies:
1. All shipped dark and light theme presets (including `breeze-light`) parse
   cleanly through ThemeLoader.js without invalid tokens.
2. Theme.qml exposes adaptive light/dark glass tokens (`isDarkTheme`,
   `glassHighlight`, `glassBorder`, `surfaceElevated`, `subtleFill`,
   `hoverFill`, `pressFill`, `divider`) and `reducedMotion` / `motionDuration()`.
3. ConfigService.qml, config/bar_config.json, and SettingsWindow.qml wire and
   persist `reducedMotion` cleanly (default false).
4. Shared surfaces (Surface, AnchoredPopup, Badge, Slider, Tooltip), Dock,
   Top Bar, and Control Center honor reduced motion, light/dark contrast, and
   floating vs attached styling cleanly.

SAFE: Pure Node vm JS validation, JSON parsing, and static QML checks.
Does not claim visual/aesthetic verification (see maintainer visual checklist).
"""
import json
import os
import shutil
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THEME_LOADER_JS = os.path.join(REPO, "services/theme/ThemeLoader.js")
THEMES_DIR = os.path.join(REPO, "themes")


def read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as fh:
        return fh.read()


class TestVisualModernizationContracts(unittest.TestCase):
    def test_01_all_shipped_dark_and_light_themes_validate(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        driver = r"""
const fs = require("fs"), vm = require("vm");
const ctx = {};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8").replace(/^\.pragma.*$/m, ""), ctx);
const res = ctx.parseThemeJson(fs.readFileSync(process.argv[2], "utf8"), process.argv[3]);
process.stdout.write(JSON.stringify(res));
"""
        for tid in ("breeze-dark", "breeze-light", "catppuccin-mocha", "nord", "tokyo-night"):
            path = os.path.join(THEMES_DIR, f"{tid}.json")
            self.assertTrue(os.path.isfile(path), f"Missing shipped theme: {tid}")
            proc = subprocess.run(
                [node, "-e", driver, THEME_LOADER_JS, path, tid],
                capture_output=True,
                text=True,
                timeout=15,
                check=True,
            )
            parsed = json.loads(proc.stdout)
            self.assertTrue(parsed["ok"], f"Theme {tid} failed validation: {parsed}")
            self.assertEqual(parsed["data"]["id"], tid)

        # Verify breeze-light is genuinely a light background (>0.5 luminance)
        with open(os.path.join(THEMES_DIR, "breeze-light.json"), encoding="utf-8") as fh:
            light = json.load(fh)
        bg = light["background"].lstrip("#")
        r, g, b = int(bg[0:2], 16) / 255.0, int(bg[2:4], 16) / 255.0, int(bg[4:6], 16) / 255.0
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        self.assertGreater(lum, 0.7, f"breeze-light background luminance unexpectedly low: {lum}")

        ts = read("services/theme/ThemeService.qml")
        self.assertIn('{ id: "breeze-light", name: "Breeze Light"', ts)
        self.assertIn('{ id: "aether-glass", name: "Aether Glass"', ts)
        self.assertIn('{ id: "aether-light", name: "Aether Light"', ts)

    def test_02_theme_adaptive_tokens_and_reduced_motion(self):
        theme = read("services/theme/Theme.qml")
        for token in (
            "property bool reducedMotion: false",
            "readonly property bool isDarkTheme:",
            "readonly property color glassHighlight:",
            "readonly property color glassBorder:",
            "readonly property color surfaceElevated:",
            "readonly property color subtleFill:",
            "readonly property color hoverFill:",
            "readonly property color pressFill:",
            "readonly property color divider:",
            "property int animDurationFast: root.reducedMotion ? 0 :",
            "property int animDurationNormal: root.reducedMotion ? 0 :",
            "property int animDurationSlow: root.reducedMotion ? 0 :",
            "function motionDuration(ms)",
        ):
            self.assertIn(token, theme, f"Theme.qml missing {token}")

    def test_03_reduced_motion_config_persistence_and_settings_ui(self):
        bar_cfg = json.loads(read("config/bar_config.json"))
        self.assertIs(bar_cfg.get("reducedMotion"), False)

        cfg = read("services/config/ConfigService.qml")
        self.assertIn("property bool reducedMotion: false", cfg)
        self.assertIn("onReducedMotionChanged: Theme.reducedMotion = root.reducedMotion", cfg)
        self.assertIn('"reducedMotion": root.reducedMotion', cfg)
        self.assertIn("function setReducedMotion(enabled)", cfg)

        settings = read("modules/settings/AppearancePage.qml")
        en_catalog = read("services/i18n/translations/en.js")
        self.assertIn('I18n.tr("settings.appearance.reducedMotionTitle")', settings)
        self.assertIn('"settings.appearance.reducedMotionTitle": "Reduced Motion"', en_catalog)
        self.assertIn("ConfigService.setReducedMotion(!ConfigService.reducedMotion)", settings)

    def test_04_shared_components_contrast_and_motion_contracts(self):
        surface = read("components/Surface.qml")
        self.assertIn("border.color: Theme.glassBorder", surface)
        self.assertIn("id: innerRim", surface)

        popup = read("components/AnchoredPopup.qml")
        self.assertIn("Theme.reducedMotion || root._entered", popup)
        self.assertIn("border.color: Theme.glassBorder", popup)

        badge = read("components/Badge.qml")
        self.assertIn("Theme.contrastColor(root.badgeColor)", badge)

        slider = read("components/Slider.qml")
        self.assertIn("id: handleHalo", slider)
        self.assertIn("Math.max(0, Math.min(root.width - width", slider)

        tooltip = read("components/Tooltip.qml")
        self.assertIn("Theme.glassBorder", tooltip)
        self.assertIn("Theme.reducedMotion", tooltip)

    def test_05_dock_bar_and_control_center_modernization_contracts(self):
        dock = read("modules/dock/Dock.qml")
        self.assertIn("elevation: dockWindow.isFloating ? 2 : 0", dock)
        self.assertIn("visible: !dockWindow.isFloating", dock)

        dock_item = read("modules/dock/DockItem.qml")
        self.assertIn("readonly property real _magnifyLift:", dock_item)
        self.assertIn("Theme.motionDuration(", dock_item)

        bar = read("modules/bar/Bar.qml")
        self.assertIn("elevation: barWindow.isFloating ? 2 : 0", bar)
        self.assertIn("visible: !barWindow.isFloating", bar)

        tile = read("modules/controlcenter/QuickTile.qml")
        self.assertIn("color: Theme.foreground", tile)
        self.assertIn("Theme.reducedMotion ? 1.0 :", tile)


if __name__ == "__main__":
    unittest.main()
