#!/usr/bin/env python3
"""
Behavioral regression tests for the ab.0.2 physical pilot fixes:
  1. Unified surface appearance & true glass composition (dark + light themes,
     32% / 60% / 100% opacity, Apply to All Surfaces live inheritance, no
     stacked double-opaque layers, consistent blurRegion & foreground legibility).
  2. MPRIS automatic source selection (acyclic recomputeSelection with zero
     binding loops, local-first + paused retention + remote KDE Connect policy,
     manual-to-auto transitions, selection never toggles playback, strict MPRIS
     capability gating on play/pause/next/previous/seek).
  3. System tray & missing icon diagnostics (IconResolver.js graceful fallback
     for missing `hwloc` and degenerate SNI URLs, zero polling in TrayModule /
     SystemTrayPage, non-destructive icon updates in SystemTrayPage).

Layering contract (AGENTS.md):
  - Default `python3 -m unittest discover -s tests` executes ONLY pure Python,
    Node `vm`, and static contract checks (never launches Quickshell/Qt/D-Bus).
  - Opt-in isolated offscreen probes (`QS_KDE_OFFSCREEN_TESTS=1`) run strictly
    via `tests/qs_test_env.py` inside `QT_QPA_PLATFORM=offscreen` + restricted
    private D-Bus to verify ACTUAL rendered RGBA pixels (via `grabToImage()`)
    and ACTUAL `MprisService.qml` / `SvgIcon.qml` runtime behavior with zero
    binding-loop, `canPlay`, or missing `hwloc` warnings.
"""

import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from qs_test_env import (
    isolated_probe_env,
    isolated_probe_workspace,
    require_offscreen_tests,
    run_isolated_probe,
    write_probe,
)


def _read_repo(relpath: str) -> str:
    with open(os.path.join(REPO_DIR, relpath), "r", encoding="utf-8") as fh:
        return fh.read()


def _run_node_module(js_relpath: str, expr: str):
    """Execute a .pragma library QML JS module inside Node vm and return JSON."""
    if shutil.which("node") is None:
        raise unittest.SkipTest("node is not installed")
    src = _read_repo(js_relpath)
    cleaned = re.sub(r"^\s*\.pragma\s+library\s*$", "", src, flags=re.MULTILINE)
    runner = (
        "const vm = require('vm');\n"
        "const ctx = { Math, Number, String, Boolean, Array, Object, JSON, isFinite, parseInt, parseFloat };\n"
        "vm.createContext(ctx);\n"
        f"vm.runInContext({json.dumps(cleaned)}, ctx);\n"
        f"const __res = vm.runInContext({json.dumps('(function(){ ' + expr + ' })()')}, ctx);\n"
        "process.stdout.write(JSON.stringify(__res));\n"
    )
    proc = subprocess.run(
        ["node", "-e", runner],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"Node evaluation failed for {js_relpath} (rc={proc.returncode}):\n"
            f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
        )
    return json.loads(proc.stdout)


def _read_png_rgb(path: str):
    """Minimal stdlib PNG RGBA reader for 8-bit RGB/RGBA non-interlaced images."""
    with open(path, "rb") as fh:
        data = fh.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"Not a PNG file: {path}"
    pos = 8
    width = height = bit_depth = color_type = 0
    idat = bytearray()
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        ctype = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            width, height, bit_depth, color_type, comp, filt, interlace = struct.unpack(
                ">IIBBBBB", chunk
            )
            assert bit_depth == 8 and interlace == 0, (
                f"Unsupported PNG format: bit_depth={bit_depth}, interlace={interlace}"
            )
        elif ctype == b"IDAT":
            idat.extend(chunk)
        elif ctype == b"IEND":
            break
    bpp = {2: 3, 6: 4}[color_type]
    raw = zlib.decompress(bytes(idat))
    stride = width * bpp
    recon = bytearray(height * stride)

    def paeth(a, b, c):
        p = a + b - c
        pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
        if pa <= pb and pa <= pc:
            return a
        return b if pb <= pc else c

    src_i = 0
    for y in range(height):
        ftype = raw[src_i]
        src_i += 1
        row_start = y * stride
        for x in range(stride):
            v = raw[src_i]
            src_i += 1
            a = recon[row_start + x - bpp] if x >= bpp else 0
            b = recon[row_start - stride + x] if y > 0 else 0
            c = recon[row_start - stride + x - bpp] if (y > 0 and x >= bpp) else 0
            if ftype == 0:
                val = v
            elif ftype == 1:
                val = (v + a) & 0xFF
            elif ftype == 2:
                val = (v + b) & 0xFF
            elif ftype == 3:
                val = (v + ((a + b) >> 1)) & 0xFF
            elif ftype == 4:
                val = (v + paeth(a, b, c)) & 0xFF
            else:
                raise AssertionError(f"Unknown PNG filter type {ftype}")
            recon[row_start + x] = val

    def pixel(px: int, py: int):
        idx = py * stride + px * bpp
        if bpp == 4:
            return (recon[idx], recon[idx + 1], recon[idx + 2], recon[idx + 3])
        return (recon[idx], recon[idx + 1], recon[idx + 2], 255)

    return width, height, pixel


# =============================================================================
# 1. Unified Surface Appearance (Pure Logic + QML Rendering Path Contracts)
# =============================================================================


class TestUnifiedSurfaceAppearanceFixes(unittest.TestCase):
    def test_glass_sheen_stays_proportional_across_dark_light_and_low_opacity(self):
        res = _run_node_module(
            "services/config/SurfaceAppearance.js",
            """
            const opacities = [0.20, 0.32, 0.60, 0.78, 1.00];
            const out = {};
            for (const op of opacities) {
                out[String(op)] = {
                    darkSheen: glassSheenAlpha(true, op),
                    lightSheen: glassSheenAlpha(false, op),
                    darkAttached: effectiveOuterGlassAlpha(op, true, false),
                    darkElevated: effectiveOuterGlassAlpha(op, true, true),
                    lightAttached: effectiveOuterGlassAlpha(op, false, false),
                    lightElevated: effectiveOuterGlassAlpha(op, false, true),
                    darkHighlight: glassHighlightAlpha(true, op),
                    lightHighlight: glassHighlightAlpha(false, op)
                };
            }
            out.transparent = {
                darkSheen: glassSheenAlpha(true, 0.0),
                lightSheen: glassSheenAlpha(false, 0.0),
                darkHighlight: glassHighlightAlpha(true, 0.0),
                lightHighlight: glassHighlightAlpha(false, 0.0),
                elevatedZero: effectiveOuterGlassAlpha(0.0, false, true)
            };
            return out;
            """,
        )

        # Transparent wrapper surfaces (e.g. embedded ControlCenter) get zero sheen/rim
        self.assertEqual(res["transparent"]["darkSheen"], 0.0)
        self.assertEqual(res["transparent"]["lightSheen"], 0.0)
        self.assertEqual(res["transparent"]["darkHighlight"], 0.0)
        self.assertEqual(res["transparent"]["lightHighlight"], 0.0)
        self.assertEqual(res["transparent"]["elevatedZero"], 0.0)

        # At 32% configured opacity, elevated vs attached and dark vs light must stay closely aligned
        at32 = res["0.32"]
        self.assertAlmostEqual(at32["darkAttached"], 0.32, delta=0.001)
        self.assertAlmostEqual(at32["lightAttached"], 0.32, delta=0.001)
        # Previously lightElevated jumped to 0.5104 (+19% milky haze); now <= +2%
        self.assertLessEqual(at32["darkElevated"] - at32["darkAttached"], 0.02)
        self.assertLessEqual(at32["lightElevated"] - at32["lightAttached"], 0.02)
        self.assertLessEqual(abs(at32["lightElevated"] - at32["darkElevated"]), 0.015)

        # Every supported opacity retains monotonic ordering and never clamps away user preference
        prev_dark = 0.0
        prev_light = 0.0
        for op in ("0.2", "0.32", "0.6", "0.78", "1"):
            row = res[op]
            self.assertGreater(row["darkElevated"], prev_dark)
            self.assertGreater(row["lightElevated"], prev_light)
            prev_dark = row["darkElevated"]
            prev_light = row["lightElevated"]

    def test_apply_global_opacity_clears_all_surfaces_and_preserves_scales(self):
        res = _run_node_module(
            "services/config/SurfaceAppearance.js",
            """
            let ov = {};
            for (const k of SURFACE_KEYS) {
                ov = setOverride(ov, k, 0.88);
            }
            let scales = setScale({}, "calendar", 1.15);
            scales = setScale(scales, "menus", 0.90);

            const beforeCount = countOverrides(ov);
            ov = clearAllOverrides();
            const afterCount = countOverrides(ov);

            const at32 = {};
            const at64 = {};
            for (const k of SURFACE_KEYS) {
                at32[k] = effectiveOpacity(k, 0.32, ov);
                at64[k] = effectiveOpacity(k, 0.64, ov);
            }

            // Independent per-surface override still works after Apply to All
            const withCustom = setOverride(ov, "dock", 0.90);
            return {
                surfaceKeyCount: SURFACE_KEYS.length,
                beforeCount,
                afterCount,
                at32,
                at64,
                dockCustom: effectiveOpacity("dock", 0.32, withCustom),
                barStillGlobal: effectiveOpacity("bar", 0.32, withCustom),
                calendarScalePreserved: effectiveScale("calendar", scales),
                menusScalePreserved: effectiveScale("menus", scales)
            };
            """,
        )
        self.assertEqual(res["beforeCount"], res["surfaceKeyCount"])
        self.assertEqual(res["afterCount"], 0)
        for k, val in res["at32"].items():
            self.assertEqual(val, 0.32, f"Surface {k} did not inherit 32% global opacity")
        for k, val in res["at64"].items():
            self.assertEqual(val, 0.64, f"Surface {k} did not live-inherit 64% global opacity")
        self.assertEqual(res["dockCustom"], 0.90)
        self.assertEqual(res["barStillGlobal"], 0.32)
        self.assertEqual(res["calendarScalePreserved"], 1.15)
        self.assertEqual(res["menusScalePreserved"], 0.90)

    def test_all_outer_surfaces_use_canonical_glass_color_and_blur(self):
        outer_surfaces = [
            ("components/Surface.qml", "Theme.glassSurfaceColor(ConfigService.popupOpacity)"),
            ("components/AnchoredPopup.qml", "Theme.glassSurfaceColor(root.backgroundOpacity)"),
            ("components/Tooltip.qml", "Theme.glassSurfaceColor(ConfigService.popupOpacity)"),
            ("modules/bar/Bar.qml", "Theme.glassSurfaceColor(ConfigService.barOpacity)"),
            ("modules/dock/Dock.qml", "Theme.glassSurfaceColor(ConfigService.dockOpacity)"),
            ("modules/launcher/LauncherWindow.qml", "Theme.glassSurfaceColor(ConfigService.launcherOpacity)"),
            ("modules/controlcenter/ControlCenter.qml", "Theme.glassSurfaceColor(ConfigService.controlCenterOpacity)"),
            ("modules/settings/SettingsWindow.qml", "Theme.glassSurfaceColor(ConfigService.settingsOpacity)"),
            ("modules/notifications/NotificationCard.qml", "Theme.glassSurfaceColor(ConfigService.popupOpacity)"),
            ("modules/osd/BrightnessOSD.qml", "Theme.glassSurfaceColor(ConfigService.popupOpacity)"),
        ]
        for relpath, expected in outer_surfaces:
            src = _read_repo(relpath)
            self.assertIn(expected, src, f"{relpath} must use canonical {expected}")

        # Tooltip must NOT add hardcoded +0.08 or use Theme.card
        tooltip_src = _read_repo("components/Tooltip.qml")
        self.assertNotIn("+ 0.08", tooltip_src)
        self.assertNotIn("Theme.card", tooltip_src)

        # Every outer translucent window host must configure BackgroundEffect.blurRegion
        blur_hosts = [
            "modules/bar/Bar.qml",
            "modules/dock/Dock.qml",
            "modules/launcher/LauncherWindow.qml",
            "modules/settings/SettingsWindow.qml",
            "components/AnchoredPopup.qml",
            "components/Tooltip.qml",
            "modules/osd/OSDHost.qml",
            "modules/notifications/ToastHost.qml",
        ]
        for relpath in blur_hosts:
            src = _read_repo(relpath)
            self.assertIn("BackgroundEffect.blurRegion", src, f"{relpath} missing blurRegion")

    def test_no_unintended_stacked_high_alpha_inner_layers(self):
        # SettingsWindow sidebar must not double-paint parent.color over a 0.34/0.42 fill
        settings_win = _read_repo("modules/settings/SettingsWindow.qml")
        self.assertNotIn("color: parent.color", settings_win)
        self.assertIn("color: Theme.panelFill", settings_win)
        self.assertIn("color: Theme.inputFill", settings_win)

        # Launcher search & category sidebar use unified tokens rather than 0.50/0.72 stacked surface alpha
        launcher = _read_repo("modules/launcher/LauncherWindow.qml")
        self.assertIn("color: Theme.inputFill", launcher)
        self.assertIn("color: Theme.panelFill", launcher)
        self.assertNotIn("Theme.alpha(Theme.surface, Theme.isDarkTheme ? 0.50", launcher)
        self.assertNotIn("Theme.alpha(Theme.surface, Theme.isDarkTheme ? 0.30", launcher)

        # DockMenu action chips & MediaControl source chips use Theme.subtleFill, not 0.60/0.42 stacked fills
        dock_menu = _read_repo("modules/dock/DockMenu.qml")
        self.assertNotIn("Theme.alpha(Theme.surface, 0.6)", dock_menu)
        media_cc = _read_repo("modules/controlcenter/MediaControl.qml")
        self.assertNotIn("Theme.alpha(Theme.background, Theme.isDarkTheme ? 0.28", media_cc)

        # WindowPreviewSurface must not paint an opaque 0.74/0.84 curtain when no live stream is active
        preview = _read_repo("modules/dock/WindowPreviewSurface.qml")
        self.assertIn("color: Theme.panelFill", preview)
        self.assertNotIn("Theme.alpha(Theme.surfaceElevated, Theme.isDarkTheme ? 0.74", preview)


# =============================================================================
# 2. MPRIS Automatic Source Selection & Capability Gating
# =============================================================================


class TestMprisSelectionAndCapabilities(unittest.TestCase):
    def test_local_first_paused_retention_and_player_arrival_removal(self):
        res = _run_node_module(
            "services/mpris/MprisPolicy.js",
            """
            const spotify = { dbusName: "org.mpris.MediaPlayer2.spotify", identity: "Spotify", playbackState: 1, isPlaying: true, canControl: true, canPlay: true, canPause: true };
            const firefox = { dbusName: "org.mpris.MediaPlayer2.firefox.instance1", identity: "Firefox", playbackState: 2, isPlaying: false, canControl: true, canPlay: true, canPause: true };
            const phone = { dbusName: "org.mpris.MediaPlayer2.kdeconnect.mpris_1", desktopEntry: "org.kde.kdeconnect.daemon", identity: "Phone", playbackState: 1, isPlaying: true, canControl: true, canPlay: true, canPause: true };

            // 1. Actively playing local player wins over paused local & playing phone
            const s1 = selectPlayer([firefox, phone, spotify], { explicitKey: "", currentKey: "", allowRemotePlayers: false });

            // 2. Spotify pauses -> MUST retain Spotify, NEVER jump to playing phone
            spotify.playbackState = 2; spotify.isPlaying = false;
            const s2 = selectPlayer([firefox, phone, spotify], { explicitKey: "", currentKey: s1.key, allowRemotePlayers: false });
            const s2AllowRemote = selectPlayer([firefox, phone, spotify], { explicitKey: "", currentKey: s1.key, allowRemotePlayers: true });

            // 3. Firefox starts playing -> switches to playing local Firefox
            firefox.playbackState = 1; firefox.isPlaying = true;
            const s3 = selectPlayer([firefox, phone, spotify], { explicitKey: "", currentKey: s2.key, allowRemotePlayers: false });

            // 4. Spotify arrives/resumes while Firefox is STILL playing -> keeps Firefox (no random flip-flop)
            spotify.playbackState = 1; spotify.isPlaying = true;
            const s4 = selectPlayer([firefox, phone, spotify], { explicitKey: "", currentKey: s3.key, allowRemotePlayers: false });

            // 5. Firefox disappears -> selects remaining local Spotify
            const s5 = selectPlayer([phone, spotify], { explicitKey: "", currentKey: s4.key, allowRemotePlayers: false });

            // 6. Spotify disappears leaving only playing phone -> null when remote auto disabled; phone when enabled
            const s6NoRemote = selectPlayer([phone], { explicitKey: "", currentKey: s5.key, allowRemotePlayers: false });
            const s6WithRemote = selectPlayer([phone], { explicitKey: "", currentKey: s5.key, allowRemotePlayers: true });

            return {
                s1: s1.key,
                s2: s2.key,
                s2AllowRemote: s2AllowRemote.key,
                s3: s3.key,
                s4: s4.key,
                s5: s5.key,
                s6NoRemote: s6NoRemote.key,
                s6WithRemote: s6WithRemote.key
            };
            """,
        )
        self.assertEqual(res["s1"], "org.mpris.MediaPlayer2.spotify")
        self.assertEqual(res["s2"], "org.mpris.MediaPlayer2.spotify")
        self.assertEqual(res["s2AllowRemote"], "org.mpris.MediaPlayer2.spotify")
        self.assertEqual(res["s3"], "org.mpris.MediaPlayer2.firefox.instance1")
        self.assertEqual(res["s4"], "org.mpris.MediaPlayer2.firefox.instance1")
        self.assertEqual(res["s5"], "org.mpris.MediaPlayer2.spotify")
        self.assertEqual(res["s6NoRemote"], "")
        self.assertEqual(res["s6WithRemote"], "org.mpris.MediaPlayer2.kdeconnect.mpris_1")

    def test_manual_selection_persistence_and_manual_to_auto_transitions(self):
        res = _run_node_module(
            "services/mpris/MprisPolicy.js",
            """
            const localA = { dbusName: "org.mpris.MediaPlayer2.mpv", identity: "mpv", playbackState: 1, isPlaying: true, canControl: true, canPlay: true, canPause: true };
            const localB = { dbusName: "org.mpris.MediaPlayer2.vlc", identity: "VLC", playbackState: 2, isPlaying: false, canControl: true, canPlay: true, canPause: true };
            const phone = { dbusName: "org.mpris.MediaPlayer2.kdeconnect.mpris_9", desktopEntry: "org.kde.kdeconnect", identity: "Phone", playbackState: 2, isPlaying: false, canControl: true, canPlay: true, canPause: true };

            // Manual pick of remote phone persists even while localA is playing
            const mPhone = selectPlayer([localA, localB, phone], { explicitKey: phone.dbusName, currentKey: phone.dbusName, allowRemotePlayers: false });

            // User chooses Auto -> returns to playing localA
            const autoFromPhone = selectPlayer([localA, localB, phone], { explicitKey: "", currentKey: mPhone.key, allowRemotePlayers: false });

            // Manual pick of paused localB persists while localA is playing
            const mLocalB = selectPlayer([localA, localB, phone], { explicitKey: localB.dbusName, currentKey: localB.dbusName, allowRemotePlayers: false });

            // User chooses Auto -> switches from paused localB to actively playing localA
            const autoFromLocalB = selectPlayer([localA, localB, phone], { explicitKey: "", currentKey: mLocalB.key, allowRemotePlayers: false });

            // Manual pick of phone when NO locals exist, then user chooses Auto with allowRemotePlayers=false -> null
            const mPhoneOnly = selectPlayer([phone], { explicitKey: phone.dbusName, currentKey: phone.dbusName, allowRemotePlayers: false });
            const autoPhoneOnly = selectPlayer([phone], { explicitKey: "", currentKey: mPhoneOnly.key, allowRemotePlayers: false });

            // Selected explicit player disappears -> falls back cleanly to localA
            const explicitGone = selectPlayer([localA, localB], { explicitKey: phone.dbusName, currentKey: phone.dbusName, allowRemotePlayers: false });

            return {
                mPhoneKey: mPhone.key,
                mPhoneExplicit: mPhone.explicitRetained,
                autoFromPhone: autoFromPhone.key,
                mLocalBKey: mLocalB.key,
                mLocalBExplicit: mLocalB.explicitRetained,
                autoFromLocalB: autoFromLocalB.key,
                mPhoneOnlyKey: mPhoneOnly.key,
                autoPhoneOnlyKey: autoPhoneOnly.key,
                explicitGoneKey: explicitGone.key,
                explicitGoneFlag: explicitGone.explicitRetained
            };
            """,
        )
        self.assertEqual(res["mPhoneKey"], "org.mpris.MediaPlayer2.kdeconnect.mpris_9")
        self.assertTrue(res["mPhoneExplicit"])
        self.assertEqual(res["autoFromPhone"], "org.mpris.MediaPlayer2.mpv")
        self.assertEqual(res["mLocalBKey"], "org.mpris.MediaPlayer2.vlc")
        self.assertTrue(res["mLocalBExplicit"])
        self.assertEqual(res["autoFromLocalB"], "org.mpris.MediaPlayer2.mpv")
        self.assertEqual(res["mPhoneOnlyKey"], "org.mpris.MediaPlayer2.kdeconnect.mpris_9")
        self.assertEqual(res["autoPhoneOnlyKey"], "")
        self.assertEqual(res["explicitGoneKey"], "org.mpris.MediaPlayer2.mpv")
        self.assertFalse(res["explicitGoneFlag"])

    def test_capability_gating_prevents_illegal_play_pause_and_transport_calls(self):
        res = _run_node_module(
            "services/mpris/MprisPolicy.js",
            """
            // Paused player with canPlay=false (the exact pilot warning scenario)
            const unplayable = { playbackState: 2, isPlaying: false, canControl: true, canPlay: false, canPause: true, canGoNext: false, canGoPrevious: false, canSeek: false };
            // Playing player with canPause=false
            const unpausable = { playbackState: 1, isPlaying: true, canControl: true, canPlay: true, canPause: false, canGoNext: true, canGoPrevious: false, canSeek: true };
            // Player with canControl=false even when sub-flags claim true
            const locked = { playbackState: 2, isPlaying: false, canControl: false, canPlay: true, canPause: true, canGoNext: true, canGoPrevious: true, canSeek: true };
            // Paused player with canPlay=true, canPause=false (play must STILL be allowed)
            const playOnly = { playbackState: 2, isPlaying: false, canControl: true, canPlay: true, canPause: false, canGoNext: false, canGoPrevious: false, canSeek: false };
            // Normal controllable player
            const normalPlaying = { playbackState: 1, isPlaying: true, canControl: true, canPlay: true, canPause: true, canGoNext: true, canGoPrevious: true, canSeek: true };

            return {
                unplayableAction: resolvePlayPauseAction(unplayable),
                unplayableCaps: playerCapabilities(unplayable),
                unpausableAction: resolvePlayPauseAction(unpausable),
                unpausableCaps: playerCapabilities(unpausable),
                lockedAction: resolvePlayPauseAction(locked),
                lockedCaps: playerCapabilities(locked),
                lockedNext: canExecuteTransport(locked, "next"),
                playOnlyAction: resolvePlayPauseAction(playOnly),
                playOnlyCaps: playerCapabilities(playOnly),
                normalAction: resolvePlayPauseAction(normalPlaying),
                normalCaps: playerCapabilities(normalPlaying)
            };
            """,
        )
        self.assertEqual(res["unplayableAction"], "none")
        self.assertFalse(res["unplayableCaps"]["canTogglePlaying"])
        self.assertFalse(res["unplayableCaps"]["canPlay"])

        self.assertEqual(res["unpausableAction"], "none")
        self.assertFalse(res["unpausableCaps"]["canTogglePlaying"])
        self.assertTrue(res["unpausableCaps"]["canGoNext"])

        self.assertEqual(res["lockedAction"], "none")
        self.assertFalse(res["lockedCaps"]["canControl"])
        self.assertFalse(res["lockedCaps"]["canTogglePlaying"])
        self.assertFalse(res["lockedCaps"]["canGoNext"])
        self.assertFalse(res["lockedCaps"]["canSeek"])
        self.assertFalse(res["lockedNext"])

        self.assertEqual(res["playOnlyAction"], "play")
        self.assertTrue(res["playOnlyCaps"]["canTogglePlaying"])

        self.assertEqual(res["normalAction"], "pause")
        self.assertTrue(res["normalCaps"]["canTogglePlaying"])

    def test_mpris_service_has_no_selection_binding_cycle_and_gates_ui_controls(self):
        svc = _read_repo("services/mpris/MprisService.qml")
        self.assertNotIn("readonly property var _selection:", svc)
        self.assertNotIn("onActivePlayerKeyChanged:", svc)
        self.assertNotIn(".togglePlaying()", svc)
        self.assertIn("function recomputeSelection()", svc)
        self.assertIn("MprisPolicy.resolvePlayPauseAction(root.activePlayer)", svc)
        self.assertIn("readonly property bool canTogglePlaying:", svc)

        # Selecting a source must never toggle playback
        m = re.search(r"function selectPlayer\(key\)\s*\{([^}]*)\}", svc, re.DOTALL)
        self.assertIsNotNone(m)
        body = m.group(1)
        for forbidden in (".play(", ".pause(", ".togglePlaying(", "playbackState"):
            self.assertNotIn(forbidden, body, f"selectPlayer must never mutate playback ({forbidden})")

        # All media UI surfaces gate play/pause button on MprisService.canTogglePlaying
        for relpath in (
            "modules/bar/MediaModule.qml",
            "modules/media/MediaPopup.qml",
            "modules/controlcenter/MediaControl.qml",
        ):
            ui = _read_repo(relpath)
            self.assertIn("enabled: MprisService.canTogglePlaying", ui, f"{relpath} must gate play/pause button")


# =============================================================================
# 3. System Tray & Missing Icon Fallback (`hwloc`)
# =============================================================================


class TestTrayAndMissingIconFallback(unittest.TestCase):
    def test_icon_resolver_handles_missing_hwloc_and_degenerate_sni_urls(self):
        res = _run_node_module(
            "components/IconResolver.js",
            """
            const known = {
                "application-x-executable": "image://icon/application-x-executable",
                "firefox": "image://icon/firefox",
                "ark": "image://icon/ark"
            };
            const checkFound = name => known[name] || "";
            const checkUnthemed = _name => "";
            const withFb = (name, fb) => "image://icon/" + name + "?fallback=" + fb;

            return {
                hwlocThemed: resolveSource("hwloc", "application-x-executable", checkFound, withFb),
                hwlocUnthemed: resolveSource("hwloc", "application-x-executable", checkUnthemed, withFb),
                firefoxThemed: resolveSource("firefox", "application-x-executable", checkFound, withFb),
                emptyIconUrl: resolveSource("image://icon/", "application-x-executable", checkFound, withFb),
                emptyIconQueryUrl: resolveSource("image://icon/?path=/tmp/foo", "application-x-executable", checkFound, withFb),
                sniPixmapUrl: resolveSource("image://qsimage/tray-42", "application-x-executable", checkFound, withFb),
                sniNamedUrl: resolveSource("image://icon/discord", "application-x-executable", checkFound, withFb),
                absPath: resolveSource("/usr/share/pixmaps/custom.png", "application-x-executable", checkFound, withFb),
                glyphNoFallback: resolveSource("⚡", "", checkFound, withFb),
                blankWithFallback: resolveSource("", "application-x-executable", checkFound, withFb)
            };
            """,
        )
        self.assertEqual(res["hwlocThemed"], "image://icon/application-x-executable")
        self.assertEqual(res["hwlocUnthemed"], "image://icon/hwloc?fallback=application-x-executable")
        self.assertEqual(res["firefoxThemed"], "image://icon/firefox")
        self.assertEqual(res["emptyIconUrl"], "image://icon/application-x-executable")
        self.assertEqual(res["emptyIconQueryUrl"], "image://icon/application-x-executable")
        self.assertEqual(res["sniPixmapUrl"], "image://qsimage/tray-42")
        self.assertEqual(res["sniNamedUrl"], "image://icon/discord?fallback=application-x-executable")
        self.assertEqual(res["absPath"], "file:///usr/share/pixmaps/custom.png")
        self.assertEqual(res["glyphNoFallback"], "")
        self.assertEqual(res["blankWithFallback"], "image://icon/application-x-executable")

    def test_app_and_tray_surfaces_declare_fallbacks_and_zero_tray_polling(self):
        # All dynamic app/window/tray/notification icon surfaces specify fallbackIcon
        for relpath in (
            "modules/launcher/AppGridItem.qml",
            "modules/dock/DockItem.qml",
            "modules/dock/DockMenu.qml",
            "modules/dock/WindowChooserPopup.qml",
            "modules/dock/WindowPreviewSurface.qml",
            "modules/dock/StackPopup.qml",
            "modules/notifications/NotificationCard.qml",
            "modules/bar/TrayModule.qml",
            "modules/settings/SystemTrayPage.qml",
        ):
            src = _read_repo(relpath)
            self.assertIn("fallbackIcon:", src, f"{relpath} must configure fallbackIcon")

        # TrayModule and SystemTrayPage must not poll SystemTray via Timer or touch IconName
        for relpath in ("modules/bar/TrayModule.qml", "modules/settings/SystemTrayPage.qml"):
            src = _read_repo(relpath)
            self.assertNotIn("Timer {", src, f"{relpath} must not poll SystemTray")
            self.assertNotIn("IconName", src, f"{relpath} must not query SNI IconName directly")

        # SystemTrayPage should bind liveItem.icon in the delegate rather than rebuilding trayEntries on NewIcon
        tray_page = _read_repo("modules/settings/SystemTrayPage.qml")
        self.assertIn("liveItem: it", tray_page)
        self.assertIn("trayEntryRow.modelData.liveItem.icon", tray_page)


# =============================================================================
# 4. Opt-in Isolated Offscreen Probes (Actual Rendered Pixels & Real QML Runtime)
# =============================================================================


RENDER_PROBE_QML = r"""import QtQuick
import Quickshell
import "./services"
import "./components"

FloatingWindow {
    id: win
    implicitWidth: 640
    implicitHeight: 260
    visible: true
    color: "#808080"

    property string outDir: ""
    property var themes: ({})
    property var steps: [
        { theme: "aether-glass", opacity: 0.32, tag: "dark_aether_32" },
        { theme: "aether-light", opacity: 0.32, tag: "light_aether_32" },
        { theme: "breeze-dark",  opacity: 0.32, tag: "dark_breeze_32" },
        { theme: "breeze-light", opacity: 0.32, tag: "light_breeze_32" },
        { theme: "aether-glass", opacity: 0.60, tag: "dark_aether_60" },
        { theme: "aether-light", opacity: 0.60, tag: "light_aether_60" },
        { theme: "aether-glass", opacity: 1.00, tag: "dark_aether_100" },
        { theme: "aether-light", opacity: 1.00, tag: "light_aether_100" }
    ]
    property int stepIdx: 0
    property var report: ({})

    // Identical mid-grey backdrop behind every representative surface
    Item {
        id: scene
        anchors.fill: parent

        Rectangle {
            anchors.fill: parent
            color: "#808080"
        }

        // 1. Attached Bar (elevation: 0) at x=10..80
        Surface {
            id: surfBar
            x: 10; y: 16; width: 70; height: 110
            elevation: 0
            borderVisible: false
            radius: 0
            color: Theme.glassSurfaceColor(ConfigService.barOpacity)
        }

        // 2. Floating Dock (elevation: 2) at x=90..160
        Surface {
            id: surfDock
            x: 90; y: 16; width: 70; height: 110
            elevation: 2
            radius: Theme.radiusLarge
            color: Theme.glassSurfaceColor(ConfigService.dockOpacity)
        }

        // 3. Launcher (elevation: 2) at x=170..240
        Surface {
            id: surfLauncher
            x: 170; y: 16; width: 70; height: 110
            elevation: 2
            radius: Theme.radiusLarge
            color: Theme.glassSurfaceColor(ConfigService.launcherOpacity)
        }

        // 4. Control Center / AnchoredPopup (elevation: 2) at x=250..320
        Surface {
            id: surfPopup
            x: 250; y: 16; width: 70; height: 110
            elevation: 2
            radius: Theme.radiusLarge
            color: Theme.glassSurfaceColor(ConfigService.controlCenterOpacity)
        }

        // 5. Settings Window outer + sidebar (panelFill) + input (inputFill) at x=330..490
        Surface {
            id: surfSettings
            x: 330; y: 16; width: 160; height: 110
            elevation: 2
            radius: Theme.radiusLarge
            color: Theme.glassSurfaceColor(ConfigService.settingsOpacity)

            Rectangle {
                x: 4; y: 4; width: 46; height: 102
                radius: Theme.radiusSmall
                color: Theme.panelFill
            }
            Rectangle {
                x: 56; y: 4; width: 46; height: 102
                radius: Theme.radiusSmall
                color: Theme.subtleFill
            }
            Rectangle {
                x: 108; y: 4; width: 46; height: 102
                radius: Theme.radiusSmall
                color: Theme.inputFill
            }
        }

        // 6. Notification / Tooltip (elevation: 2, default popupOpacity) at x=500..570
        Surface {
            id: surfNotif
            x: 500; y: 16; width: 70; height: 110
            elevation: 2
            radius: Theme.radiusLarge
            color: Theme.glassSurfaceColor(ConfigService.popupOpacity)
        }

        // 7. Foreground contrast swatch over 32% glass at x=10..180, y=140..220
        Surface {
            id: surfText
            x: 10; y: 140; width: 170; height: 80
            elevation: 2
            radius: Theme.radiusMedium
            color: Theme.glassSurfaceColor(ConfigService.popupOpacity)

            Rectangle {
                id: fgSample
                x: 16; y: 16; width: 40; height: 40
                color: Theme.foreground
            }
        }
    }

    function applyNextStep() {
        if (win.stepIdx >= win.steps.length) {
            console.log("RENDER_PROBE_RESULT:" + JSON.stringify(win.report));
            Qt.quit();
            return;
        }
        const st = win.steps[win.stepIdx];
        Theme.reducedMotion = true;
        Theme.applyTheme(win.themes[st.theme]);
        // First apply disparate overrides, then verify applyGlobalOpacityToAll() clears ALL live
        ConfigService.setSurfaceOpacityOverride("bar", 0.92);
        ConfigService.setSurfaceOpacityOverride("dock", 0.86);
        ConfigService.setSurfaceOpacityOverride("launcher", 0.80);
        ConfigService.setSurfaceOpacityOverride("controlCenter", 0.74);
        ConfigService.setSurfaceOpacityOverride("settings", 0.90);
        ConfigService.setSurfaceOpacityOverride("popup", 0.84);
        ConfigService.setSurfaceOpacityOverride("calendar", 0.94);
        ConfigService.setSurfaceOpacityOverride("menus", 0.88);
        ConfigService.setGlobalOpacity(st.opacity);
        ConfigService.applyGlobalOpacityToAll();
        win.report[st.tag] = {
            overrideCount: ConfigService.surfaceOpacityOverrideCount,
            barOpacity: ConfigService.barOpacity,
            dockOpacity: ConfigService.dockOpacity,
            launcherOpacity: ConfigService.launcherOpacity,
            controlCenterOpacity: ConfigService.controlCenterOpacity,
            settingsOpacity: ConfigService.settingsOpacity,
            popupOpacity: ConfigService.popupOpacity,
            calendarOpacity: ConfigService.calendarOpacity,
            menusOpacity: ConfigService.menusOpacity,
            isDarkTheme: Theme.isDarkTheme
        };
        captureTimer.restart();
    }

    Timer {
        id: captureTimer
        interval: 80
        repeat: false
        onTriggered: {
            const st = win.steps[win.stepIdx];
            const pngPath = win.outDir + "/" + st.tag + ".png";
            scene.grabToImage(function(result) {
                const saved = result.saveToFile(pngPath);
                win.report[st.tag].saved = saved;
                win.report[st.tag].png = pngPath;
                win.stepIdx += 1;
                win.applyNextStep();
            });
        }
    }

    Timer {
        interval: 150
        running: true
        repeat: false
        onTriggered: {
            win.outDir = Quickshell.env("QS_RENDER_OUT_DIR") || "";
            win.themes = JSON.parse(Quickshell.env("QS_RENDER_THEMES_JSON") || "{}");
            win.applyNextStep();
        }
    }
}
"""


MPRIS_AND_ICON_PROBE_QML = r"""import QtQuick
import Quickshell
import "./mock_mpris"
import "./services"
import "./components"
import "./mpris_under_test"

FloatingWindow {
    id: win
    implicitWidth: 160
    implicitHeight: 160
    visible: true

    SvgIcon {
        id: hwlocIcon
        width: 32; height: 32
        icon: "hwloc"
        fallbackIcon: "application-x-executable"
    }

    SvgIcon {
        id: validIcon
        width: 32; height: 32
        icon: "application-x-executable"
        fallbackIcon: "application-x-executable"
    }

    Component {
        id: mockPlayerComp
        QtObject {
            property string dbusName: ""
            property string desktopEntry: ""
            property string identity: ""
            property int playbackState: MprisPlaybackState.Stopped
            property bool isPlaying: playbackState === MprisPlaybackState.Playing
            property string trackTitle: ""
            property string trackArtist: ""
            property string trackArtUrl: ""
            property real length: 180
            property real position: 0
            property bool canControl: true
            property bool canPlay: true
            property bool canPause: true
            property bool canTogglePlaying: canPlay && canPause
            property bool canGoNext: true
            property bool canGoPrevious: true
            property bool canSeek: true

            property int playCalls: 0
            property int pauseCalls: 0
            property int toggleCalls: 0
            property int nextCalls: 0
            property int prevCalls: 0

            function play() {
                playCalls += 1;
                if (!canPlay) {
                    console.warn("Cannot set playbackState to Playing because canPlay is false.");
                    return;
                }
                playbackState = MprisPlaybackState.Playing;
            }
            function pause() {
                pauseCalls += 1;
                if (!canPause) {
                    console.warn("Cannot set playbackState to Paused because canPause is false.");
                    return;
                }
                playbackState = MprisPlaybackState.Paused;
            }
            function togglePlaying() {
                toggleCalls += 1;
                if (isPlaying) pause(); else play();
            }
            function next() { nextCalls += 1; }
            function previous() { prevCalls += 1; }
        }
    }

    Timer {
        interval: 220
        running: true
        repeat: false
        onTriggered: {
            try {
                const R = {};
                const spotify = mockPlayerComp.createObject(win, {
                    dbusName: "org.mpris.MediaPlayer2.spotify",
                    identity: "Spotify",
                    playbackState: MprisPlaybackState.Playing,
                    trackTitle: "Track A",
                    canControl: true, canPlay: true, canPause: true
                });
                const idleTab = mockPlayerComp.createObject(win, {
                    dbusName: "org.mpris.MediaPlayer2.chromium.instance9",
                    identity: "Chromium",
                    playbackState: MprisPlaybackState.Paused,
                    trackTitle: "Idle Tab",
                    canControl: true, canPlay: false, canPause: true, canGoNext: false, canGoPrevious: false
                });
                const phone = mockPlayerComp.createObject(win, {
                    dbusName: "org.mpris.MediaPlayer2.kdeconnect.mpris_42",
                    desktopEntry: "org.kde.kdeconnect.daemon",
                    identity: "Phone",
                    playbackState: MprisPlaybackState.Playing,
                    trackTitle: "Podcast",
                    canControl: true, canPlay: true, canPause: true
                });

                ConfigService.setMediaAllowRemotePlayers(false);

                // 1. Arrival: actively playing local wins
                Mpris.players.values = [idleTab, phone, spotify];
                R.arrivalKey = MprisServiceUnderTest.activePlayerKey;
                R.arrivalRemote = MprisServiceUnderTest.isActivePlayerRemote;

                // 2. Active local pauses -> retained, does NOT switch to playing KDE Connect
                spotify.playbackState = MprisPlaybackState.Paused;
                R.pausedRetainedKey = MprisServiceUnderTest.activePlayerKey;

                // 3. Explicit manual selection of phone -> persists & NEVER toggles playback
                const beforePhoneCalls = phone.playCalls + phone.pauseCalls + phone.toggleCalls;
                const beforeSpotCalls = spotify.playCalls + spotify.pauseCalls + spotify.toggleCalls;
                MprisServiceUnderTest.selectPlayer(phone.dbusName);
                R.manualPhoneKey = MprisServiceUnderTest.activePlayerKey;
                R.manualPhoneExplicit = MprisServiceUnderTest.hasExplicitSelection;
                R.selectToggledPlayback = (phone.playCalls + phone.pauseCalls + phone.toggleCalls !== beforePhoneCalls)
                    || (spotify.playCalls + spotify.pauseCalls + spotify.toggleCalls !== beforeSpotCalls);

                // 4. Manual -> Auto transition restores local player
                MprisServiceUnderTest.clearExplicitSelection();
                R.afterAutoKey = MprisServiceUnderTest.activePlayerKey;
                R.afterAutoExplicit = MprisServiceUnderTest.hasExplicitSelection;

                // 5. Select unplayable idleTab (canPlay: false) and attempt playPause()
                MprisServiceUnderTest.selectPlayer(idleTab.dbusName);
                R.idleCanToggle = MprisServiceUnderTest.canTogglePlaying;
                R.idleCanPlay = MprisServiceUnderTest.canPlay;
                R.idlePlayPauseReturned = MprisServiceUnderTest.playPause();
                R.idlePlayCalls = idleTab.playCalls;
                R.idleToggleCalls = idleTab.toggleCalls;

                // 6. Selected player disappears -> automatically selects remaining local spotify
                Mpris.players.values = [phone, spotify];
                R.afterRemovalKey = MprisServiceUnderTest.activePlayerKey;
                R.afterRemovalExplicit = MprisServiceUnderTest.hasExplicitSelection;

                // 7. Last local disappears -> null (phone remains in availablePlayers)
                Mpris.players.values = [phone];
                R.onlyRemoteActiveKey = MprisServiceUnderTest.activePlayerKey;
                R.onlyRemoteAvailableCount = MprisServiceUnderTest.availablePlayers.length;

                // 8. Missing hwloc icon graceful fallback check
                R.hwlocResolved = hwlocIcon.resolvedSource;
                R.validResolved = validIcon.resolvedSource;

                console.log("MPRIS_ICON_PROBE_RESULT:" + JSON.stringify(R));
            } catch (e) {
                console.log("MPRIS_ICON_PROBE_ERROR:" + e + " @ " + (e && e.stack ? e.stack : ""));
            } finally {
                Qt.quit();
            }
        }
    }
}
"""


class TestOffscreenSurfaceRendering(unittest.TestCase):
    def test_actual_rendered_pixels_consistent_across_surfaces_dark_and_light(self):
        require_offscreen_tests("Offscreen surface RGBA pixel verification")
        if shutil.which("quickshell") is None or shutil.which("dbus-run-session") is None:
            raise unittest.SkipTest("quickshell or dbus-run-session not available")

        themes_payload = {}
        for tid in ("aether-glass", "aether-light", "breeze-dark", "breeze-light"):
            with open(os.path.join(REPO_DIR, "themes", f"{tid}.json"), "r", encoding="utf-8") as fh:
                themes_payload[tid] = json.load(fh)

        with tempfile.TemporaryDirectory(prefix="qs-render-verify-") as tmp:
            out_dir = os.path.join(tmp, "renders")
            os.makedirs(out_dir, exist_ok=True)
            env = isolated_probe_env(tmp)
            env["QS_RENDER_OUT_DIR"] = out_dir
            env["QS_RENDER_THEMES_JSON"] = json.dumps(themes_payload)
            workspace = isolated_probe_workspace(os.path.join(tmp, "workspace"))
            probe = write_probe(workspace, RENDER_PROBE_QML)
            proc = run_isolated_probe(probe, env, timeout=45, cwd=workspace)

            combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
            marker = "RENDER_PROBE_RESULT:"
            self.assertIn(marker, combined, f"Render probe failed:\n{combined[-3000:]}")
            line = [l for l in combined.splitlines() if marker in l][-1]
            report = json.loads(line.split(marker, 1)[1])

            # Sample points inside each surface:
            # Top-third (y=26, where glassSheen is strongest) and lower-half (y=96)
            surface_xs = {
                "bar": 45,
                "dock": 125,
                "launcher": 205,
                "popup": 285,
                "notif": 535,
            }
            for tag, meta in report.items():
                self.assertTrue(meta["saved"], f"{tag}: grabToImage saveToFile failed")
                self.assertEqual(meta["overrideCount"], 0, f"{tag}: Apply to All left overrides")
                w, h, px = _read_png_rgb(meta["png"])
                self.assertEqual((w, h), (640, 260))

                # Pure backdrop reference pixel (#808080)
                bg_rgb = px(600, 200)[:3]
                self.assertEqual(bg_rgb, (128, 128, 128), f"{tag}: unexpected backdrop RGB {bg_rgb}")

                # Compare ALL outer glass surfaces (attached Bar vs elevated Dock, Launcher, Popup, Notification)
                # at both lower-half (pure background tint) and top-third (including subtle glassSheen)
                lower_samples = {name: px(sx, 96)[:3] for name, sx in surface_xs.items()}
                top_samples = {name: px(sx, 26)[:3] for name, sx in surface_xs.items()}

                bar_low = lower_samples["bar"]
                for name, rgb in lower_samples.items():
                    max_diff = max(abs(rgb[c] - bar_low[c]) for c in range(3))
                    self.assertLessEqual(
                        max_diff, 3,
                        f"{tag}: {name} lower-half RGB {rgb} diverges from bar {bar_low}",
                    )
                for name, rgb in top_samples.items():
                    max_diff = max(abs(rgb[c] - bar_low[c]) for c in range(3))
                    self.assertLessEqual(
                        max_diff, 8,
                        f"{tag}: {name} top-sheen RGB {rgb} diverges too far from bar {bar_low} (sheen inflation)",
                    )

                # Verify Settings sidebar (x=355), subtle card (x=408), and input (x=460)
                # never collapse into heavy opaque slabs at 32% opacity
                if tag.endswith("_32"):
                    sidebar_rgb = px(355, 96)[:3]
                    card_rgb = px(408, 96)[:3]
                    input_rgb = px(460, 96)[:3]
                    # Every inner layer must remain visibly translucent over #808080 backdrop
                    # (not solid theme background or solid white)
                    theme_bg_hex = themes_payload[
                        {
                            "dark_aether_32": "aether-glass",
                            "light_aether_32": "aether-light",
                            "dark_breeze_32": "breeze-dark",
                            "light_breeze_32": "breeze-light",
                        }[tag]
                    ]["background"].lstrip("#")
                    tb = tuple(int(theme_bg_hex[i:i + 2], 16) for i in (0, 2, 4))
                    # At 32%, pure outer glass RGB should be ~0.32*tb + 0.68*128
                    expected_outer = tuple(round(0.32 * tb[c] + 0.68 * 128) for c in range(3))
                    outer_err = max(abs(bar_low[c] - expected_outer[c]) for c in range(3))
                    self.assertLessEqual(
                        outer_err, 4,
                        f"{tag}: outer glass RGB {bar_low} != expected 32% blend {expected_outer}",
                    )
                    # Sidebar/card/input stay close to translucent outer glass (not >55% jump)
                    for label, sample in (("sidebar", sidebar_rgb), ("card", card_rgb), ("input", input_rgb)):
                        delta = max(abs(sample[c] - bar_low[c]) for c in range(3))
                        self.assertLessEqual(
                            delta, 36,
                            f"{tag}: {label} RGB {sample} stacked too heavily over outer glass {bar_low}",
                        )

                    # Foreground swatch must keep crisp full-opacity contrast (never faded to 32%)
                    fg_rgb = px(40, 170)[:3]
                    fg_luma = 0.299 * fg_rgb[0] + 0.587 * fg_rgb[1] + 0.114 * fg_rgb[2]
                    if meta["isDarkTheme"]:
                        self.assertGreater(fg_luma, 220, f"{tag}: dark foreground washed out: {fg_rgb}")
                    else:
                        self.assertLess(fg_luma, 45, f"{tag}: light foreground washed out: {fg_rgb}")


class TestOffscreenMprisAndIconRuntime(unittest.TestCase):
    def test_real_mpris_service_zero_binding_loops_and_hwloc_fallback(self):
        require_offscreen_tests("Offscreen real MprisService.qml and SvgIcon.qml probe")
        if shutil.which("quickshell") is None or shutil.which("dbus-run-session") is None:
            raise unittest.SkipTest("quickshell or dbus-run-session not available")

        with tempfile.TemporaryDirectory(prefix="qs-mpris-icon-probe-") as tmp:
            env = isolated_probe_env(tmp)
            # Enable KDE Breeze icon theme inside the isolated temp config dir
            env["QT_QPA_PLATFORMTHEME"] = "kde"
            with open(os.path.join(env["XDG_CONFIG_HOME"], "kdeglobals"), "w", encoding="utf-8") as kf:
                kf.write("[Icons]\nTheme=breeze\n")

            workspace = isolated_probe_workspace(os.path.join(tmp, "workspace"))

            # Stage a local mock_mpris QML module and copy the REAL
            # services/mpris/MprisService.qml + MprisPolicy.js verbatim into
            # mpris_under_test/ with only the MPRIS bus import swapped to the
            # deterministic mock so Qt 6 executes the exact real QML logic.
            mock_mpris_dir = os.path.join(workspace, "mock_mpris")
            os.makedirs(mock_mpris_dir, exist_ok=True)
            with open(os.path.join(mock_mpris_dir, "qmldir"), "w", encoding="utf-8") as fh:
                fh.write(
                    "singleton Mpris 1.0 Mpris.qml\n"
                    "singleton MprisPlaybackState 1.0 MprisPlaybackState.qml\n"
                )
            with open(os.path.join(mock_mpris_dir, "MprisPlaybackState.qml"), "w", encoding="utf-8") as fh:
                fh.write(
                    "pragma Singleton\nimport QtQuick\nQtObject {\n"
                    "    enum Enum { Stopped = 0, Playing = 1, Paused = 2 }\n"
                    "}\n"
                )
            with open(os.path.join(mock_mpris_dir, "Mpris.qml"), "w", encoding="utf-8") as fh:
                fh.write(
                    "pragma Singleton\nimport QtQuick\nQtObject {\n"
                    "    property QtObject players: QtObject { property var values: [] }\n"
                    "}\n"
                )

            under_test_dir = os.path.join(workspace, "mpris_under_test")
            os.makedirs(under_test_dir, exist_ok=True)
            shutil.copy2(
                os.path.join(REPO_DIR, "services", "mpris", "MprisPolicy.js"),
                os.path.join(under_test_dir, "MprisPolicy.js"),
            )
            real_svc = _read_repo("services/mpris/MprisService.qml")
            adapted_svc = real_svc.replace(
                "import Quickshell.Services.Mpris",
                'import "../mock_mpris"',
            ).replace(
                'import "../config"',
                'import "../services/config"',
            )
            with open(os.path.join(under_test_dir, "MprisServiceUnderTest.qml"), "w", encoding="utf-8") as fh:
                fh.write(adapted_svc)
            with open(os.path.join(under_test_dir, "qmldir"), "w", encoding="utf-8") as fh:
                fh.write("singleton MprisServiceUnderTest 1.0 MprisServiceUnderTest.qml\n")

            probe = write_probe(workspace, MPRIS_AND_ICON_PROBE_QML)
            proc = run_isolated_probe(probe, env, timeout=30, cwd=workspace)

            combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
            if "MPRIS_ICON_PROBE_ERROR:" in combined:
                raise AssertionError(combined[combined.index("MPRIS_ICON_PROBE_ERROR:"):][:2500])
            marker = "MPRIS_ICON_PROBE_RESULT:"
            self.assertIn(marker, combined, f"MPRIS/Icon probe failed:\n{combined[-3000:]}")
            line = [l for l in combined.splitlines() if marker in l][-1]
            res = json.loads(line.split(marker, 1)[1])

            # Critical live-pilot warnings must be completely absent
            self.assertNotIn("Binding loop detected", combined)
            self.assertNotIn("canPlay is false", combined)
            self.assertNotIn('Could not load icon "hwloc"', combined)

            # Behavioral assertions against real MprisService.qml
            self.assertEqual(res["arrivalKey"], "org.mpris.MediaPlayer2.spotify")
            self.assertFalse(res["arrivalRemote"])
            self.assertEqual(res["pausedRetainedKey"], "org.mpris.MediaPlayer2.spotify")
            self.assertEqual(res["manualPhoneKey"], "org.mpris.MediaPlayer2.kdeconnect.mpris_42")
            self.assertTrue(res["manualPhoneExplicit"])
            self.assertFalse(res["selectToggledPlayback"])
            self.assertEqual(res["afterAutoKey"], "org.mpris.MediaPlayer2.spotify")
            self.assertFalse(res["afterAutoExplicit"])
            self.assertFalse(res["idleCanToggle"])
            self.assertFalse(res["idleCanPlay"])
            self.assertFalse(res["idlePlayPauseReturned"])
            self.assertEqual(res["idlePlayCalls"], 0)
            self.assertEqual(res["idleToggleCalls"], 0)
            self.assertEqual(res["afterRemovalKey"], "org.mpris.MediaPlayer2.spotify")
            self.assertFalse(res["afterRemovalExplicit"])
            self.assertEqual(res["onlyRemoteActiveKey"], "")
            self.assertEqual(res["onlyRemoteAvailableCount"], 1)

            # Real SvgIcon.qml fallback for missing hwloc icon
            self.assertEqual(res["hwlocResolved"], "image://icon/application-x-executable")
            self.assertEqual(res["validResolved"], "image://icon/application-x-executable")


if __name__ == "__main__":
    unittest.main()
