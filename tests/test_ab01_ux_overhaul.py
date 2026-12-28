#!/usr/bin/env python3
"""
Focused product-experience regressions for QS-KDE ab.0.1 UX Overhaul.

SAFE: Pure Node `vm` JS unit tests, JSON validation, static QML contracts,
and Qt6/Qt5 qmllint checks. Never spawns Quickshell, KWin, or host D-Bus.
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


class TestDockMagnificationSmoothness(unittest.TestCase):
    def test_01_max_growth_bounds_peak_resolve_growth(self):
        out = run_node_module(
            "modules/dock/Magnification.js",
            """
const checks = [];
for (const n of [1, 3, 5, 10, 15]) {
    const ext = 52, gap = 8, radius = 80, maxScale = 1.5;
    const centers = [];
    for (let i = 0; i < n; i++) centers.push(26 + i * (ext + gap));
    const extents = new Array(n).fill(ext);
    const mag = new Array(n).fill(true);
    let peak = 0;
    for (let p = 0; p < n; p++) {
        const res = M.resolve(centers, extents, mag, centers[p], radius, maxScale, gap);
        if (res.growth > peak) peak = res.growth;
    }
    const bound = M.maxGrowth(n, ext, radius, maxScale, gap);
    checks.push({ n, peak, bound });
}
const zeroCases = {
    empty: M.maxGrowth(0, 52, 80, 1.5, 8),
    unitScale: M.maxGrowth(5, 52, 80, 1.0, 8),
    zeroRadius: M.maxGrowth(5, 52, 0, 1.5, 8),
};
console.log(JSON.stringify({ checks, zeroCases }));
""",
        )
        for row in out["checks"]:
            self.assertGreaterEqual(
                row["bound"] + 1e-6,
                row["peak"],
                f"maxGrowth bound smaller than peak resolve growth for n={row['n']}: {row}",
            )
            self.assertGreater(row["bound"], 0)
        self.assertEqual(out["zeroCases"], {"empty": 0, "unitScale": 0, "zeroRadius": 0})

    def test_02_smoothed_animation_and_static_panel_envelope(self):
        dock = read("modules/dock/Dock.qml")
        item = read("modules/dock/DockItem.qml")
        slot = read("modules/dock/MagnifySlot.qml")
        sep = read("modules/dock/DockSeparator.qml")

        # Phase-locked SmoothedAnimation across dock surface & all displaced items.
        for name, src in (("Dock.qml", dock), ("DockItem.qml", item), ("MagnifySlot.qml", slot), ("DockSeparator.qml", sep)):
            self.assertIn("SmoothedAnimation {", src, name)
            self.assertIn("reversingMode: SmoothedAnimation.Immediate", src, name)

        # PanelWindow pre-allocates static headroom instead of resizing on dockWindow.magnifiedGrowth.
        self.assertIn("readonly property real magnifyAxisHeadroom:", dock)
        self.assertIn("readonly property real magnifyLiftHeadroom:", dock)
        self.assertIn("Magnification.maxGrowth(", dock)
        pw_size_idx = dock.index("implicitHeight: isVertical")
        pw_size_block = dock[pw_size_idx:dock.index("exclusionMode: ExclusionMode.Normal", pw_size_idx)]
        self.assertNotIn("dockSurface.implicit", pw_size_block)
        self.assertNotIn("magnifiedGrowth", pw_size_block)
        # Exclusive zone must never reserve the magnification lift headroom.
        excl_line = [ln for ln in dock.splitlines() if "exclusiveZone:" in ln][0]
        self.assertNotIn("magnifyLiftHeadroom", excl_line)
        self.assertNotIn("magnifyAxisHeadroom", excl_line)

        # Disabled magnification must truly disable hover zoom and lift.
        self.assertIn("ConfigService.dockMagnification ? root._magnifiedTargetScale : 1.0", item)
        self.assertIn("Theme.reducedMotion || root.dragging || !ConfigService.dockMagnification", item)

        # Pointer entry must NOT trigger kdotool subprocesses.
        entered_idx = item.index("onEntered: {")
        entered_block = item[entered_idx:item.index("onExited:", entered_idx)]
        self.assertNotIn("refreshActiveWindow", entered_block)


class TestSelfExclusionAndHoverPreviews(unittest.TestCase):
    def test_01_window_filter_excludes_only_internal_shell_surfaces(self):
        out = run_node_module(
            "services/kwin/WindowFilter.js",
            """
const qsBin = "quick" + "shell";
const cases = {
    qsDesktop: M.isInternalShellWindow({ desktopFile: "org." + qsBin, resourceClass: "org." + qsBin, resourceName: qsBin, title: "Settings" }),
    qsDesktopSuffix: M.isInternalShellWindow({ desktopFile: "org." + qsBin + ".desktop", resourceClass: "", resourceName: "" }),
    qsNamespace: M.isInternalShellWindow({ desktopFile: "", resourceClass: qsBin + ":dock", resourceName: "" }),
    qsFallbackIcon: M.isInternalShellWindow({ desktopFile: "", resourceClass: "", resourceName: "", rawIcon: "org." + qsBin, title: "" }),
    firefoxWithQsTitle: M.isInternalShellWindow({ desktopFile: "firefox", resourceClass: "firefox", resourceName: "Navigator", title: "Quickshell Documentation — Mozilla Firefox" }),
    konsoleWithQsTitle: M.isInternalShellWindow({ desktopFile: "org.kde.konsole", resourceClass: "konsole", resourceName: "konsole", title: "quickshell-kde-ab-01 — Konsole" }),
    codeWithQsTitle: M.isInternalShellWindow({ desktopFile: "code", resourceClass: "code", resourceName: "code", title: "quickshell-kde-ab-01 — Visual Studio Code" }),
    dolphinWithQsDir: M.isInternalShellWindow({ desktopFile: "org.kde.dolphin", resourceClass: "dolphin", resourceName: "dolphin", title: "quickshell-kde — Dolphin" }),
    unknownGenericIcon: M.isInternalShellWindow({ desktopFile: "", resourceClass: "", resourceName: "", rawIcon: "application-x-executable", title: "Quickshell notes" }),
};
console.log(JSON.stringify(cases));
""",
        )
        self.assertTrue(out["qsDesktop"])
        self.assertTrue(out["qsDesktopSuffix"])
        self.assertTrue(out["qsNamespace"])
        self.assertTrue(out["qsFallbackIcon"])
        self.assertFalse(out["firefoxWithQsTitle"])
        self.assertFalse(out["konsoleWithQsTitle"])
        self.assertFalse(out["codeWithQsTitle"])
        self.assertFalse(out["dolphinWithQsDir"])
        self.assertFalse(out["unknownGenericIcon"])

    def test_02_live_preview_policy_blocks_recursive_self_capture(self):
        out = run_node_module(
            "modules/dock/LivePreviewPolicy.js",
            """
const u1 = "11111111-2222-4333-8444-555555555551";
const u2 = "11111111-2222-4333-8444-555555555552";
const plan = M.planActiveStreams([
    { id: "0_{" + u1 + "}", desktopFile: "org.quickshell", resourceClass: "org.quickshell", title: "QS Dock" },
    { id: "0_{" + u2 + "}", desktopFile: "firefox", resourceClass: "firefox", title: "Quickshell Docs" },
], {
    enabled: true, popupVisible: true, settled: true, hasLease: true, generation: 1, maxStreams: 6,
});
console.log(JSON.stringify(plan));
""",
        )
        self.assertEqual(out["activeUuids"], ["11111111-2222-4333-8444-555555555552"])
        self.assertEqual(out["skippedInvalid"], 1)

    def test_03_hover_preview_and_passive_popup_contracts(self):
        ws = read("services/kwin/WindowService.qml")
        self.assertIn("WindowFilter.isInternalShellWindow(", ws)

        ps = read("services/core/PopupService.qml")
        self.assertIn("import Quickshell", ps)

        popup = read("components/AnchoredPopup.qml")
        self.assertIn("property bool passive: false", popup)
        self.assertIn("property bool _destroyed: false", popup)
        self.assertIn("Qt.callLater(root._completeEnter)", popup)
        self.assertIn("running: root.visible && !root.passive && !WindowService.bridgeActiveEvents", popup)
        self.assertIn("focus: root.visible && !root.passive", popup)

        chooser = read("modules/dock/WindowChooserPopup.qml")
        self.assertIn("property bool hoverMode: false", chooser)
        self.assertIn("property bool anchorHovered: false", chooser)
        self.assertIn("passive: root.hoverMode", chooser)
        self.assertIn("grabFocus: !root.hoverMode", chooser)
        self.assertIn("HoverHandler {", chooser)
        self.assertIn("id: hoverCloseTimer", chooser)

        item = read("modules/dock/DockItem.qml")
        self.assertIn("property bool hoverPreviewOpen: false", item)
        self.assertIn("id: hoverPreviewLoader", item)
        self.assertIn("hoverMode: true", item)
        self.assertIn("anchorHovered: root.isItemHovered", item)

        tray = read("modules/bar/TrayModule.qml")
        self.assertIn("PopupService.closeActivePopup()", tray)


class TestDelegateLifetimeAndGeometry(unittest.TestCase):
    def test_01_local_geometry_rect_helper(self):
        out = run_node_module(
            "modules/dock/IconGeometry.js",
            """
console.log(JSON.stringify({
    ok: M.buildLocalGeometryRect(12.4, 38.6, 44, 44),
    bad: M.buildLocalGeometryRect(10, 10, 0, 44),
}));
""",
        )
        self.assertEqual(out["ok"], {"x": 12, "y": 39, "width": 44, "height": 44, "valid": True})
        self.assertFalse(out["bad"]["valid"])

    def test_02_safe_delegate_callback_lifetime_and_dedup(self):
        item = read("modules/dock/DockItem.qml")
        self.assertIn("property bool _destroyed: false", item)
        self.assertIn("Qt.callLater(root._runPendingIconGeometrySync)", item)
        self.assertIn("Qt.callLater(root._focusCurrentPopupFirstAction)", item)
        # Never queue anonymous closures from a Repeater delegate.
        self.assertNotIn("Qt.callLater(function()", item)

        host = read("modules/dock/NativeTaskGeometryHost.qml")
        self.assertIn("_uuidMapSig", host)
        self.assertIn("requestPublishDelegateGeometry(idx, emptyRect, null)", host)

        dock = read("modules/dock/Dock.qml")
        self.assertIn("ToplevelManager.toplevels", dock)
        self.assertIn("setRectangle(dockWindow, localRect)", dock)
        self.assertIn("unsetRectangle()", dock)


class TestVisualIdentityAndTranslucentDefaults(unittest.TestCase):
    def test_01_aether_signature_themes_validate_and_contrast(self):
        for tid, expect_dark in (("aether-glass", True), ("aether-light", False)):
            path = os.path.join(REPO, "themes", f"{tid}.json")
            self.assertTrue(os.path.isfile(path), f"Missing theme {tid}")
            parsed = run_node_module(
                "services/theme/ThemeLoader.js",
                f"""
const raw = fs.readFileSync({json.dumps(path)}, 'utf8');
console.log(JSON.stringify(M.parseThemeJson(raw, {json.dumps(tid)})));
""",
            )
            self.assertTrue(parsed["ok"], f"Theme {tid} invalid: {parsed}")
            bg = parsed["data"]["background"].lstrip("#")
            lum = (0.299 * int(bg[0:2], 16) + 0.587 * int(bg[2:4], 16) + 0.114 * int(bg[4:6], 16)) / 255.0
            if expect_dark:
                self.assertLess(lum, 0.25)
            else:
                self.assertGreater(lum, 0.75)

    def test_02_balanced_translucent_defaults_and_surface_polish(self):
        bar_cfg = json.loads(read("config/bar_config.json"))
        dock_cfg = json.loads(read("config/dock_config.json"))
        self.assertLess(bar_cfg["opacity"], 0.85)
        self.assertGreaterEqual(bar_cfg["opacity"], 0.65)
        self.assertLess(dock_cfg["opacity"], 0.85)
        self.assertGreaterEqual(dock_cfg["opacity"], 0.65)

        surface = read("components/Surface.qml")
        self.assertIn("id: glassSheen", surface)
        self.assertIn("id: innerRim", surface)

        for rel in (
            "components/Tooltip.qml",
            "modules/launcher/LauncherWindow.qml",
            "modules/settings/SettingsWindow.qml",
            "modules/osd/OSDHost.qml",
        ):
            src = read(rel)
            self.assertIn("BackgroundEffect.blurRegion", src, rel)
            self.assertIn("radius:", src.split("BackgroundEffect.blurRegion", 1)[1][:180], rel)

        launcher = read("modules/launcher/LauncherWindow.qml")
        self.assertIn("property int selectedIndex: 0", launcher)
        self.assertIn("function moveSelection(delta)", launcher)
        self.assertIn("function launchSelected()", launcher)

        bar = read("modules/bar/Bar.qml")
        self.assertIn("BarLayout.barExclusiveZone(", bar)
        self.assertIn("(ConfigService.blurEnabled && barWindow.visible) ? barSurface : null", bar)

    def test_03_qmllint_all_overhauled_qml_files(self):
        files = [
            "shell.qml",
            "services/theme/Theme.qml",
            "services/theme/ThemeService.qml",
            "services/config/ConfigService.qml",
            "services/core/PopupService.qml",
            "services/kwin/WindowService.qml",
            "components/Surface.qml",
            "components/SvgIcon.qml",
            "components/AnchoredPopup.qml",
            "components/Tooltip.qml",
            "modules/bar/Bar.qml",
            "modules/bar/ClockModule.qml",
            "modules/bar/CalendarPopup.qml",
            "modules/bar/AudioModule.qml",
            "modules/bar/BatteryModule.qml",
            "modules/bar/BatteryPopup.qml",
            "modules/bar/BrightnessModule.qml",
            "modules/bar/NetworkModule.qml",
            "modules/bar/NetworkPopup.qml",
            "modules/bar/MediaModule.qml",
            "modules/bar/WorkspacesModule.qml",
            "modules/bar/TrayModule.qml",
            "modules/bar/AudioPopup.qml",
            "modules/bar/BrightnessPopup.qml",
            "modules/dock/Dock.qml",
            "modules/dock/DockItem.qml",
            "modules/dock/MagnifySlot.qml",
            "modules/dock/DockSeparator.qml",
            "modules/dock/NativeTaskGeometryHost.qml",
            "modules/dock/WindowChooserPopup.qml",
            "modules/dock/WindowPreviewSurface.qml",
            "modules/dock/StackMenu.qml",
            "modules/controlcenter/ControlCenter.qml",
            "modules/controlcenter/ControlCenterPopup.qml",
            "modules/controlcenter/NetworkPanel.qml",
            "modules/controlcenter/AudioDevicePanel.qml",
            "modules/controlcenter/PowerPanel.qml",
            "modules/controlcenter/QuickTile.qml",
            "modules/controlcenter/VolumeControl.qml",
            "modules/controlcenter/BrightnessControl.qml",
            "modules/controlcenter/MediaControl.qml",
            "modules/controlcenter/SessionRow.qml",
            "modules/launcher/LauncherWindow.qml",
            "modules/launcher/AppGridItem.qml",
            "modules/media/MediaPopup.qml",
            "modules/notifications/NotificationCard.qml",
            "modules/osd/OSDHost.qml",
            "modules/osd/BrightnessOSD.qml",
            "modules/settings/SettingsWindow.qml",
        ]
        res = subprocess.run(
            ["/usr/lib/qt6/bin/qmllint", "-I", "/usr/lib/qt6/qml", "-I", "."] + files,
            cwd=REPO,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)


class TestFinalPolishRegressions(unittest.TestCase):
    def test_01_topbar_exclusion_order_and_daily_driver_defaults(self):
        bar = read("modules/bar/Bar.qml")
        self.assertIn("BarLayout.barExclusionMode(", bar)
        # Declarative ExclusionMode.Auto vs ExclusionMode.Ignore without any
        # static exclusiveZone: 0 race ensures KWin receives the exact strut on
        # initial map and switches cleanly to physical-edge Ignore in Overlay.
        self.assertIn("ExclusionMode.Auto", bar)
        self.assertIn("ExclusionMode.Ignore", bar)
        self.assertNotIn("exclusiveZone: 0", bar)

        bar_cfg = json.loads(read("config/bar_config.json"))
        self.assertTrue(bar_cfg["reserveSpace"])
        self.assertEqual(bar_cfg["height"], 32)

        presets = run_node_module(
            "services/config/LayoutPresets.js",
            """
console.log(JSON.stringify({
    everyday: M.getPreset("everyday").bar.reserveSpace,
    classic: M.getPreset("classic").bar.reserveSpace,
    minimal: M.getPreset("minimal").bar.reserveSpace,
}));
""",
        )
        self.assertTrue(presets["everyday"])
        self.assertTrue(presets["classic"])
        self.assertFalse(presets["minimal"])

        bar_page = read("modules/settings/TopBarPage.qml")
        en_catalog = read("services/i18n/translations/en.js")
        self.assertIn('I18n.tr("settings.bar.workAreaPolicy")', bar_page)
        self.assertIn('I18n.tr("settings.bar.overlayDesc")', bar_page)
        self.assertIn("can cover underlying window titlebars", en_catalog)

    def test_02_sticky_live_preview_lifecycle_and_policy(self):
        out = run_node_module(
            "modules/dock/LivePreviewPolicy.js",
            """
console.log(JSON.stringify({
    outsideBoth: M.shouldArmHoverDismiss({ hoverMode: true, visible: true, anchorHovered: false, popupHovered: false }),
    onAnchor: M.shouldArmHoverDismiss({ hoverMode: true, visible: true, anchorHovered: true, popupHovered: false }),
    onPopup: M.shouldArmHoverDismiss({ hoverMode: true, visible: true, anchorHovered: false, popupHovered: true }),
    onBoth: M.shouldArmHoverDismiss({ hoverMode: true, visible: true, anchorHovered: true, popupHovered: true }),
    clickMode: M.shouldArmHoverDismiss({ hoverMode: false, visible: true, anchorHovered: false, popupHovered: false }),
    hidden: M.shouldArmHoverDismiss({ hoverMode: true, visible: false, anchorHovered: false, popupHovered: false }),
}));
""",
        )
        self.assertTrue(out["outsideBoth"])
        self.assertFalse(out["onAnchor"])
        self.assertFalse(out["onPopup"])
        self.assertFalse(out["onBoth"])
        self.assertFalse(out["clickMode"])
        self.assertFalse(out["hidden"])

        chooser = read("modules/dock/WindowChooserPopup.qml")
        self.assertIn("LivePreviewPolicy.shouldArmHoverDismiss(", chooser)
        self.assertIn("if (!hoverCloseTimer.running)", chooser)
        self.assertIn("onIsPointerInsideChanged: root._syncHoverDismiss()", chooser)

        # teardownPreviewStreams must never stop hoverCloseTimer (which would
        # abort an in-flight hover dismissal when live previews finish probing).
        td_start = chooser.index("function teardownPreviewStreams()")
        td_end = chooser.index("function schedulePreviewActivation()", td_start)
        self.assertNotIn("hoverCloseTimer.stop()", chooser[td_start:td_end])

        # Component.onCompleted must call _syncHoverDismiss() so a preview
        # opened right as the pointer leaves the icon still closes cleanly.
        comp_start = chooser.index("Component.onCompleted:")
        comp_end = chooser.index("Component.onDestruction:", comp_start)
        self.assertIn("root._syncHoverDismiss()", chooser[comp_start:comp_end])

        dock = read("modules/dock/Dock.qml")
        self.assertIn("readonly property bool isSurfaceHovered: dockHoverHandler.hovered", dock)
        self.assertIn("if (!dockWindow.isRevealed)", dock)
        self.assertIn("Component.onDestruction:", dock)

        item = read("modules/dock/DockItem.qml")
        self.assertIn("id: itemHoverHandler", item)
        self.assertIn("readonly property bool isItemHovered:", item)
        self.assertIn("item._syncHoverDismiss()", item)
        destr_start = item.index("Component.onDestruction:")
        destr_end = item.index("implicitWidth:", destr_start)
        self.assertIn("root.hoverPreviewOpen = false;", item[destr_start:destr_end])

    def test_03_glass_surface_layering_and_component_polish(self):
        surface = read("components/Surface.qml")
        # Decorative glass layers must stay strictly behind foreground content
        # (never z: 99 / z: 100) and only render on elevated floating surfaces.
        self.assertNotIn("z: 99", surface)
        self.assertNotIn("z: 100", surface)
        self.assertIn("root.elevation >= 2", surface)
        self.assertNotIn("glassSheenBottom", surface)

        for mod in (
            "ClockModule.qml",
            "AudioModule.qml",
            "BatteryModule.qml",
            "BrightnessModule.qml",
            "NetworkModule.qml",
            "MediaModule.qml",
            "WorkspacesModule.qml",
            "TrayModule.qml",
        ):
            self.assertIn("elevation: 0", read(f"modules/bar/{mod}"), mod)

        launcher = read("modules/launcher/LauncherWindow.qml")
        self.assertIn("id: catScroll", launcher)
        self.assertIn("catScroll.availableWidth", launcher)
        self.assertNotIn("parent.availableWidth", launcher)
        self.assertIn("Layout.minimumWidth: 0", launcher)

        settings = read("modules/settings/SettingsWindow.qml")
        self.assertIn("id: settingsScroll", settings)
        self.assertIn("settingsScroll.availableWidth", settings)


if __name__ == "__main__":
    unittest.main()
