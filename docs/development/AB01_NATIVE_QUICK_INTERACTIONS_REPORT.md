# QS-KDE ab.0.1 — Native Quick Interactions & Final UX Refinement Report

- **Branch:** `integration/ab-01`
- **Starting HEAD:** `4bf6225`
- **Implementation Commits (`4bf6225..ad5aef0`):**
  - `a0803ed` — `fix(bar,launcher): race-free topbar exclusion policy and bounded launcher popup`
  - `bb9b4c5` — `feat(network,audio,power): add native in-shell quick settings services and panels`
  - `0d0efb4` — `feat(calendar,controlcenter): add integrated calendar popup and Control Center inline navigation`
  - `c83e1db` — `fix(dock,tray): guard hover preview timer generation and clean SNI tray icon fallback`
  - `ad5aef0` — `test(ux): add behavioral regressions for native quick interactions, bar exclusion, and bounded launcher`

---

## 1. Root Causes Identified

1. **P0 Topbar Geometry & Exclusion Race (`Bar.qml`):** `Bar.qml` previously declared static `exclusionMode: ExclusionMode.Normal` with `exclusiveZone: 0` and attempted to write `barWindow.exclusiveZone` imperatively in `Component.onCompleted`. Because `PanelWindow::componentComplete()` maps the Wayland `zwlr_layer_surface_v1` prior to `Component.onCompleted`, the bar initially registered with `exclusive_zone = 0` on startup and risked inconsistent strut updates across config load and dual displays. Read-only inspection of `/usr/bin/spectacle` also confirmed KDE Spectacle's region-capture `CaptureWindow` uses `LayerShellQt::Window::LayerOverlay` (`3`), above `WlrLayer.Top` (`2`); normal application / utility titlebars were obstructed whenever `exclusiveZone` failed to apply or Overlay mode intentionally allowed windows behind the bar.
2. **P1 Fullscreen Launcher Input-Blocking Surface (`LauncherWindow.qml`):** `LauncherWindow.qml` anchored all 4 screen edges (`top/bottom/left/right: true`) with a fullscreen `MouseArea` scrim that intercepted and trapped clicks outside the visible launcher card.
3. **P1 System-Settings Redirects in Control Center & Topbar:** Clicking Control Center's Network, Battery/Power, Audio, and Display tiles — as well as the Topbar's Clock, Network, and Battery indicators — previously opened external KDE System Settings (`kcmshell6`) windows instead of native in-shell controls.
4. **P1 Dock Live Preview Stale Timer Edge Case (`WindowChooserPopup.qml`):** While `2937052` fixed `teardownPreviewStreams()` killing `hoverCloseTimer`, `Component.onCompleted` arming, and `HoverHandler` ownership, `hoverCloseTimer` did not carry a generation token to discard stale firings across rapid `appId` or visibility transitions.
5. **P2 Repeated Flatpak Discord `StatusNotifierItem:IconName` Warnings:** Static codebase audit confirmed zero code in `Dock`, `DockItem`, `WindowService`, or `Bar` touches `SystemTray` or `trayItemPolicies` during dock hover, and `TrayModule.qml` does not recreate delegates on dock hover. The ~85 `Error updating property :1.115/StatusNotifierItem/org.kde.StatusNotifierItem:IconName` warnings originate upstream between Flatpak Discord's Electron/libappindicator `NewIcon` signals, `xdg-dbus-proxy`, and Quickshell's internal C++ SNI property fetcher. Two dead `.iconName` lookups (`SystemTrayItem` in Quickshell 0.3.2 exposes `icon`, not `iconName`) were found in `TrayModule.qml` and `SettingsWindow.qml`.

---

## 2. User-Visible Changes

- **Topbar Exclusion & Multi-Monitor Policy (`Bar.qml`, `BarLayout.js`):**
  - Replaced static `exclusiveZone: 0` + `Component.onCompleted` writes with race-free declarative `exclusionMode: BarLayout.barExclusionMode(barWindow.visible, ConfigService.barReserveSpace) === "auto" ? ExclusionMode.Auto : ExclusionMode.Ignore`.
  - **Reserve Space mode (`Auto`):** commits exact `barWindowThickness` (`barHeight + floating offset`) on initial map and every resize/edge/display update without margin double-counting; `mask: Region { item: barSurface }` keeps floating margins click-through.
  - **Overlay mode (`Ignore`):** reserves `0` px (`set_exclusive_zone(-1)`) and anchors strictly to the physical screen edge, with pointer input limited to `barSurface`.
- **Bounded Desktop Launcher (`LauncherWindow.qml`):**
  - Converted to a 0-anchor centered `PanelWindow` sized strictly to the visible launcher card (`implicitWidth`/`implicitHeight` clamped per screen, `mask: Region { item: mainContainer }`, `exclusiveZone: 0`).
  - Removed the fullscreen scrim so outside clicks pass straight through while `Window.onActiveChanged` (guarded by `_hadWindowFocus`), `PopupService`, `KWinService` desktop/showing-desktop events, `Escape`, and app launch dismiss cleanly.
- **Native Network Quick Controls (`NetworkPolicy.js`, `NetworkService.qml`, `NetworkPanel.qml`, `NetworkPopup.qml`, `NetworkModule.qml`):**
  - Full in-shell NetworkManager controls via `Quickshell.Networking`: active wired status & link speed, Wi-Fi master toggle (respecting hardware rfkill), ref-counted on-demand Wi-Fi scanning (zero idle scanning), deduplicated/sorted Wi-Fi list with signal icons, connect/disconnect/forget, inline masked (`TextInput.Password`) PSK prompt (never persisted or logged), honest Enterprise auth redirect, and connecting/connected/failed/unavailable states.
- **Native Audio Device Switching (`AudioPolicy.js`, `AudioService.qml`, `AudioDevicePanel.qml`, `AudioPopup.qml`):**
  - Reactive PipeWire/WirePlumber output sink and input microphone discovery (filtering out streams and `.monitor` loopback sources), active device highlighting, and in-shell switching via `Pipewire.preferredDefaultAudioSink` / `preferredDefaultAudioSource` (with `wpctl` fallback) alongside existing 0–150% output and 0–100% mic sliders and zero duplicate OSD.
- **Display & Brightness (`BrightnessPopup.qml`, `ControlCenter.qml`):**
  - Control Center's Display tile opens inline per-display brightness controls with real display labels, Internal/External badges, scrollable multi-display list, refresh button, and honest unsupported/read-only state.
- **Battery & Power Profiles (`PowerPolicy.js`, `PowerService.qml`, `PowerPanel.qml`, `BatteryPopup.qml`, `BatteryModule.qml`):**
  - In-shell battery percentage bar, charging/discharging/AC state, reliable remaining time (bounded to `30s..72h`, never fabricated), wattage/health when exposed by UPower, graceful desktop AC-only view, and native `PowerProfiles` selection honestly gated on a one-shot passive D-Bus daemon availability check. KDE native confirmation (`SessionService` -> `org.kde.LogoutPrompt`) preserved.
- **Integrated Clock & Calendar (`CalendarMath.js`, `CalendarPopup.qml`, `ClockModule.qml`):**
  - Left-clicking the Topbar clock opens an in-shell locale-aware month calendar with live time/date, `<` / `Today` / `>` navigation, `Qt.locale().firstDayOfWeek` weekday alignment, and current-day highlight. KDE Date & Time Settings moved to the explicit gear icon / right-click.
- **Control Center Inline Navigation (`ControlCenter.qml`, `ControlCenterPopup.qml`, `QuickTile.qml`):**
  - All four quick tiles navigate inline (`overview` -> `network` / `audio` / `display` / `power`) with back navigation and explicit secondary advanced-settings buttons, resetting to `overview` on close.
- **Dock & Tray Hardening (`WindowChooserPopup.qml`, `SvgIcon.qml`, `TrayModule.qml`, `SettingsWindow.qml`):**
  - Added `_hoverTimerGeneration` guard to `WindowChooserPopup.hoverCloseTimer`; removed dead `.iconName` tray lookups; added `SvgIcon.fallbackIcon` recovery on `Image.Error`.

---

## 3. Files Changed

- **Modified (22):** `components/SvgIcon.qml`, `modules/bar/AudioPopup.qml`, `modules/bar/Bar.qml`, `modules/bar/BarLayout.js`, `modules/bar/BatteryModule.qml`, `modules/bar/BrightnessPopup.qml`, `modules/bar/ClockModule.qml`, `modules/bar/NetworkModule.qml`, `modules/bar/TrayModule.qml`, `modules/bar/qmldir`, `modules/controlcenter/ControlCenter.qml`, `modules/controlcenter/ControlCenterPopup.qml`, `modules/controlcenter/QuickTile.qml`, `modules/controlcenter/qmldir`, `modules/dock/WindowChooserPopup.qml`, `modules/launcher/LauncherWindow.qml`, `modules/settings/SettingsWindow.qml`, `services/audio/AudioService.qml`, `services/battery/PowerService.qml`, `services/network/NetworkService.qml`, `tests/test_ab01_ux_overhaul.py`, `tests/test_floating_bar_geometry.py`.
- **Added (12):** `modules/bar/BatteryPopup.qml`, `modules/bar/CalendarMath.js`, `modules/bar/CalendarPopup.qml`, `modules/bar/NetworkPopup.qml`, `modules/controlcenter/AudioDevicePanel.qml`, `modules/controlcenter/NetworkPanel.qml`, `modules/controlcenter/PowerPanel.qml`, `services/audio/AudioPolicy.js`, `services/battery/PowerPolicy.js`, `services/network/NetworkPolicy.js`, `tests/test_native_quick_interactions.py`, `docs/development/AB01_NATIVE_QUICK_INTERACTIONS_REPORT.md`.

---

## 4. Validation Evidence (Safe-by-Default per `AGENTS.md`)

- **Verified behavioral & contract tests:**
  - `python3 -m unittest discover -s tests` -> **Ran 727 tests in 46.856s — OK (`skipped=48` opt-in offscreen/Wayland/live tests)**
  - `python3 -m unittest tests.test_dock_window_filter` -> **Ran 27 tests in 0.895s — OK**
  - `python3 -m unittest modules/controlcenter/test_controlcenter.py` -> **Ran 9 tests in 0.006s — OK (`skipped=1` opt-in offscreen test)**
  - `python3 -m unittest discover -s tools/rush/tests` -> **Ran 42 tests in 0.013s — OK**
- **Verified static validation:**
  - `/usr/lib/qt6/bin/qmllint -I /usr/lib/qt6/qml -I . shell.qml components/*.qml modules/*/*.qml services/*/*.qml` (75 QML files) -> **Exit 0** (zero semantic warnings on new/modified files)
  - `/usr/bin/qmllint shell.qml components/*.qml modules/*/*.qml services/*/*.qml` (75 QML files) -> **Exit 0**
  - `git diff --check` -> **Exit 0**
- **Unverified live compositor behavior:** Live KWin dual-display strut placement, Plasma desktop FolderView icon alignment, Spectacle drag ergonomics, live NetworkManager Wi-Fi PSK auth, live PipeWire device switching, UPower power-profile daemon interaction, and visual appearance over live wallpapers were NOT executed automatically in this session per `AGENTS.md` and require the maintainer's pilot check below.

---

## 5. Remaining Runtime Limitations & Unsupported Capabilities

- **Qt 6.12.0 vs 6.12.1 mismatch:** Host `quickshell` package was built against Qt `6.12.0` while system Qt is `6.12.1` (upstream packaging/environment issue; untouched).
- **Power Profiles daemon dependency:** `powerprofilesctl` is not installed on this host; if neither `power-profiles-daemon` nor `tuned-ppd` owns `org.freedesktop.UPower.PowerProfiles` / `net.hadess.PowerProfiles` on the system bus, PowerPanel will honestly display an unavailable notice rather than synthetic profile toggles.
- **Enterprise Wi-Fi (802.1X/EAP):** Intentionally delegates credential/certificate configuration to KDE Network Settings (`kcm_networkmanagement`).
- **Plasma FolderView desktop icons:** While KWin shrinks `workArea` from `wlr-layer-shell` struts, Plasma's desktop containment may retain pre-existing custom desktop icon positions near the top edge if no native Plasma panel is present at that edge.
- **Overlay mode trade-off:** In Overlay mode (`barReserveSpace: false`), windows may intentionally extend behind the bar; pixels occupied by the visible interactive `barSurface` cannot simultaneously pass pointer events through to windows underneath.
- **Flatpak Discord SNI `IconName` warning:** Upstream Flatpak `xdg-dbus-proxy` + Electron/Discord SNI + Quickshell D-Bus watcher behavior; not caused by QS-KDE QML code and intentionally not suppressed.

---

## 6. Manual Acceptance Checklist (For Maintainer Live Pilot)

- [ ] Top bar respects the selected workspace mode (Reserve Space vs Overlay) on both displays.
- [ ] Normal and maximized application title bars remain usable in Reserve Space mode.
- [ ] Screenshot utility interaction is not unnecessarily blocked.
- [ ] No oversized invisible input-blocking surfaces exist (floating bar margins & outside launcher).
- [ ] Launcher behaves like a properly bounded centered popup (Escape, outside click, search, keyboard nav, app launch).
- [ ] Control Center behaves like a real quick-settings interface with inline detail pages.
- [ ] Network controls work inside QS-KDE (Wi-Fi toggle, scan, connect/PSK/disconnect, wired info).
- [ ] Audio controls and output/input device selection work inside QS-KDE without duplicate OSD.
- [ ] Brightness controls work independently across both displays inside QS-KDE.
- [ ] Battery and power information (and power profiles if daemon active) are accessible inside QS-KDE.
- [ ] Clock opens the integrated month calendar (`<` / `Today` / `>` navigation, locale weekdays).
- [ ] KDE System Settings opens only via explicit secondary advanced-settings buttons or right-click shortcuts.
- [ ] Dock live previews dismiss reliably without sticking; smooth magnification remains intact.
- [ ] Existing popup dismissal, themes, colors, and saved pilot settings persist across restarts.

---

## 7. Addendum — Final Interaction & Customization (`9198136..HEAD`)

Following the maintainer's physical desktop pilot of `9198136`, topbar quick-interaction indicators, dock live window preview dismissal, and the current theme direction were confirmed working and preserved intact. Three concrete remaining issues were diagnosed and resolved:

- **Starting HEAD (follow-up):** `9198136`
- **Follow-up Implementation Commits (`9198136..bba7c89`):**
  - `000ac59` — `fix(controlcenter): stabilize mapped popup height and single-scroller page layout`
  - `6437828` — `fix(brightness): stabilize multi-display delegates and isolate per-display control`
  - `01f15a3` — `feat(settings,dock): add tabbed bar and dock size/opacity controls with defaults reset`
  - `bba7c89` — `test(ux): add behavioral regressions for Control Center geometry, dual-display brightness, and appearance controls`

### 7.1 Physical-Runtime Findings & Root Causes

1. **P0 — Control Center Vertical Compression & Unclickability on Network Tile Click:**
   - `ControlCenter.qml` dynamically changed `implicitHeight` based on `activePage` (`activeBodyHeight` switched between `mainCol.implicitHeight` and `detailCol.implicitHeight`), causing `ControlCenterPopup` (a mapped Wayland `xdg_popup`) to shrink/resize mid-session when clicking Network and again as Wi-Fi scan results updated or on Back navigation. On Wayland/KWin, resizing a mapped `PopupWindow` desynchronizes buffer geometry vs. input geometry, producing vertical squashing/flattening and displaced hit targets.
   - `ControlCenter.qml`'s `ScrollView` also wrapped a plain `Item` with no explicit `height` and no `contentWidth: availableWidth`, stacked all 4 detail pages inside one `detailCol` `ColumnLayout`, and nested inner `ScrollView`s inside `NetworkPanel` and `AudioDevicePanel`.
2. **P0 — Multi-Display Brightness Cross-Talk / Mid-Drag Delegate Destruction:**
   - Both `BrightnessControl.qml` and `BrightnessPopup.qml` bound `Repeater { model: BrightnessService.displays }` directly to the JS array. Because `BrightnessService.setBrightnessForDisplay()` and `handleBrightnessChanged()` immutably replace `root.displays` on every step, Qt Quick destroyed and recreated **all** display delegates and `Slider`s synchronously mid-drag (dropping the active `MouseArea` grab and destabilizing stacked rows in Control Center overview).
   - `BrightnessService.qml` also left `controlledDisplay` stale after updates, lacked `BrightnessRangeChanged` handling, lacked per-display echo tracking, and neither `Slider.qml` nor `BrightnessControl.qml` / `BrightnessPopup.qml` disabled individual unsupported displays (`maxBrightness <= 0` / `controllable === false`).
3. **P1 — Inconvenient Top Bar & Dock Size/Opacity Customization:**
   - `SettingsWindow.qml` was a single ~2,373-line continuous scroll page with no category navigation; Bar and Dock sizing/opacity controls were buried deep down without reset-to-default actions, had opacity floored at 40%, and `Dock.qml` did not explicitly call `resetMagnification()` + `bumpIconGeometryEpoch()` on `iconSizeChanged`.

### 7.2 Actual Fixes Implemented

- **Control Center Stable Popup Geometry (`ControlCenterPolicy.js`, `ControlCenter.qml`, `ControlCenterPopup.qml`, `NetworkPanel.qml`, `AudioDevicePanel.qml`):**
  - Computed `ControlCenter.implicitHeight` strictly from overview natural height via `ControlCenterPolicy.stablePopupHeight` (page-independent, minimum 420px, clamped to `maxHeight`).
  - Locked `ControlCenterPopup.implicitHeight` while mapped (`_lockedHeight` latched in both `Component.onCompleted` and `onVisibleChanged`, reset on close) so mapped `xdg_popup` geometry never mutates on page switches or background MPRIS/Wi-Fi updates.
  - Fixed `ScrollView` with `contentWidth: availableWidth`, explicit viewport `height: ControlCenterPolicy.viewportContentHeight(...)`, independent sibling detail pages (zero hidden-sibling spacing interference), scroll reset on page switch, and `useInternalScroll: false` on embedded `NetworkPanel` / `AudioDevicePanel` (keeping internal list scrollbars active in standalone topbar popups).
- **Independent Multi-Display Brightness (`BrightnessPolicy.js`, `BrightnessService.qml`, `discover_displays.py`, `Slider.qml`, `BrightnessControl.qml`, `BrightnessPopup.qml`):**
  - Added stable `BrightnessService.displayIds` (only mutated on display discovery/hotplug, never on brightness changes) and switched both `BrightnessControl` and `BrightnessPopup` `Repeater`s to `model: BrightnessService.displayIds` + reactive `BrightnessService.displayForName(id, BrightnessService.displays)` lookup — eliminating mid-drag delegate destruction completely.
  - Enforced strict canonical per-display paths (`/org/kde/ScreenBrightness/<dbusName>`), deduplication in `discover_displays.py` and `BrightnessPolicy.normalizeDisplays()`, immutable single-element updates preserving sibling object references (`===`), `BrightnessRangeChanged` handling, `controlledDisplay` synchronization, and qualified `org.kde.ScreenBrightness.Display.SetBrightness` dispatch with zero global fallback.
  - Added honest `enabled: false` + `"Unsupported"` badge state for non-controllable displays (`maxBrightness <= 0`) and proper disabled interaction/cursor handling in `Slider.qml`.
- **User-Controllable Top Bar & Dock Appearance (`ConfigService.qml`, `SettingsWindow.qml`, `Dock.qml`, `DockSeparator.qml`):**
  - Added `defaultBar*` / `defaultDock*` constants and independent `ConfigService.resetBarAppearance()` / `ConfigService.resetDockAppearance()` helpers reusing existing persisted keys (`height`, `opacity`, `edgeOffset`, `iconSize` — zero duplicate keys) and marking `_dockOpacityExplicit = true` on dock opacity edits.
  - Added 4-tab category navigation (`Appearance`, `Top Bar`, `Dock`, `System`) to `SettingsWindow.qml` and placed a dedicated **Top Bar & Dock Size & Opacity** card at the top of `Appearance` (as well as upgraded controls in `Top Bar` and `Dock` tabs) with live preview, crisp monospace readouts (`px` / `%`), `24..64 px` bar height, `28..72 px` dock icon size, `20%..100%` background-only opacity, `0..32 px` floating edge offsets, and independent Reset buttons.
  - Wired `Dock.qml` `onIconSizeChanged` -> `resetMagnification()` + `bumpIconGeometryEpoch()` (updating minimization target rects, magnification headroom, blur, input mask, and exclusive zone live) and scaled `DockSeparator` length proportionally to `dockWindow.iconSize`.

### 7.3 Follow-up Files Changed (`9198136..HEAD`)

- **Added (3):** `modules/controlcenter/ControlCenterPolicy.js`, `services/brightness/BrightnessPolicy.js`, `tests/test_final_customization.py`.
- **Modified (14):** `components/Slider.qml`, `modules/bar/BrightnessPopup.qml`, `modules/controlcenter/AudioDevicePanel.qml`, `modules/controlcenter/BrightnessControl.qml`, `modules/controlcenter/ControlCenter.qml`, `modules/controlcenter/ControlCenterPopup.qml`, `modules/controlcenter/NetworkPanel.qml`, `modules/dock/Dock.qml`, `modules/dock/DockSeparator.qml`, `modules/settings/SettingsWindow.qml`, `services/brightness/BrightnessService.qml`, `services/brightness/discover_displays.py`, `services/config/ConfigService.qml`, `docs/development/AB01_NATIVE_QUICK_INTERACTIONS_REPORT.md`.

### 7.4 Follow-up Validation Evidence (Safe-by-Default per `AGENTS.md`)

- **Verified behavioral & contract tests:**
  - `python3 -m unittest tests.test_final_customization -v` -> **Ran 9 tests — OK**
  - `python3 -m unittest discover -s tests` -> **Ran 736 tests in 84.645s — OK (`skipped=48` opt-in runtime tests)**
  - `python3 -m unittest tests.test_dock_window_filter` -> **Ran 27 tests in 1.612s — OK**
  - `python3 -m unittest modules/controlcenter/test_controlcenter.py` -> **Ran 9 tests in 0.009s — OK (`skipped=1` opt-in test)**
  - `python3 -m unittest discover -s tools/rush/tests` -> **Ran 42 tests in 0.021s — OK**
- **Verified static validation:**
  - `/usr/lib/qt6/bin/qmllint -I /usr/lib/qt6/qml -I . shell.qml components/*.qml modules/*/*.qml services/*/*.qml` -> **Exit 0**
  - `/usr/bin/qmllint shell.qml components/*.qml modules/*/*.qml services/*/*.qml` -> **Exit 0**
  - `git diff --check` -> **Exit 0**
- **Unverified live compositor / hardware behavior (requires maintainer pilot):**
  - Live KWin Wayland Control Center page transitions (Overview <-> Network/Audio/Display/Power) on both displays.
  - Physical hardware backlight/DDC response of internal vs. external displays on NVIDIA RTX 3050 Ti + Plasma 6.8.4 PowerDevil: QS-KDE is verified to target strictly `/org/kde/ScreenBrightness/<dbusName>` via `org.kde.ScreenBrightness.Display.SetBrightness` without cross-mutating sibling display state or destroying sliders mid-drag; if both physical panels still dim simultaneously under direct single-display `SetBrightness`, the coupling would be inside KDE PowerDevil / KWin / GPU driver backlight handling (startup logs now print the exact discovered `dbusName`, internal/external flag, and range per display to verify immediately).
  - Live visual inspection of Top Bar height/opacity and Dock icon size/opacity sliders, reset controls, blur/input regions, and restart persistence.

### 7.5 Follow-up Manual Acceptance Checklist

- [ ] Control Center: clicking Network, Audio, Display, and Power tiles keeps popup geometry undistorted and all controls clickable; Back returns cleanly to an undistorted Overview; tall lists scroll smoothly.
- [ ] Dual-Display Brightness: dragging Display 1's slider in Control Center overview smoothly adjusts only Display 1 without snapping, losing drag grab, or reducing Display 2; dragging Display 2 affects only Display 2.
- [ ] Bar & Dock Customization: opening Settings shows **Top Bar & Dock Size & Opacity** immediately on the Appearance tab (plus dedicated Top Bar / Dock tabs); live height, icon size, background-only opacity (`20%..100%`), floating edge offset, and Reset buttons work cleanly and persist after restarting QS-KDE.

---

## 8. Addendum — Independent Control Center Appearance Controls (`e5b9ffd..HEAD`)

The maintainer's physical desktop pilot of `e5b9ffd` passed **10/10 acceptance criteria**, confirming Control Center stable popup geometry, independent dual-display brightness, and Top Bar / Dock appearance controls all work reliably in live use.

Building directly on `e5b9ffd` without modifying SettingsWindow's overall structure or regressing any confirmed behavior:

- **Starting HEAD (follow-up):** `e5b9ffd`
- **Implementation Commits (`e5b9ffd..9d4c226`):**
  - `c8a4d26` — `feat(config,popup): persist Control Center scale/opacity and add background-only popup alpha`
  - `b6990c2` — `feat(controlcenter): implement layout-level scaling, background opacity, and screen-bounded sizing`
  - `1c76b43` — `feat(settings): add independent Control Center scale/opacity controls with live preview and reset`
  - `9d4c226` — `test(controlcenter): add behavioral regressions for Control Center scaling, opacity, and persistence`

### 8.1 Changes Implemented

- **Configuration & Persistence (`config/bar_config.json`, `services/config/ConfigService.qml`):**
  - Persisted `controlCenterScale` (default `1.0`, clamped `[0.80, 1.30]`) and `controlCenterOpacity` (default `0.80`, matching `Theme.popupOpacity`, clamped `[0.20, 1.00]`) inside the existing `bar_config.json` store with zero new config files or competing keys.
  - Added `setControlCenterScale()`, `setControlCenterOpacity()`, and independent `resetControlCenterAppearance()` (never alters Bar or Dock settings, and vice versa). Backward-compatible with existing configs lacking the two keys.
- **Background-Only Opacity & Layout-Level Scaling (`AnchoredPopup.qml`, `ControlCenterPolicy.js`, `ControlCenterPopup.qml`, `ControlCenter.qml`, and child panels):**
  - Added `property real backgroundOpacity: Theme.popupOpacity` to `AnchoredPopup.qml` so `ControlCenterPopup` modulates **only** the popup's glass surface alpha (`Theme.alpha(Theme.background, root.backgroundOpacity)`), leaving all text, icons, sliders, and controls at full opacity.
  - Scaled real layout metrics (`implicitWidth`, `implicitHeight`, margins, spacing, tile heights, icon sizes, button sizes, slider tracks/handles, typography) via `ControlCenterPolicy.scaledPx()` across `ControlCenter.qml`, `QuickTile.qml`, `VolumeControl.qml`, `BrightnessControl.qml`, `MediaControl.qml`, `SessionRow.qml`, `NetworkPanel.qml`, `AudioDevicePanel.qml`, and `PowerPanel.qml` — zero visual `scale:` transform distortion so input geometry matches visual geometry 1:1.
  - Preserved `ControlCenterPopup._lockedHeight` across all inline page transitions (`overview` <-> `network`/`audio`/`display`/`power`) while bounding width (`screenMaxWidth = screen.width - 24`, min `280px`) and height (`screenMaxHeight`) to each monitor's dimensions, refreshing `_lockedHeight` only on explicit `onControlCenterScaleChanged`.
- **Settings Controls with Live Preview (`SettingsWindow.qml`):**
  - Added a dedicated **Control Center** sub-block right alongside **Top Bar** and **Dock** in the existing `Appearance` card (no SettingsWindow redesign): `Control Center Scale` (`80%..130%`, step `5%`), `Control Center Opacity` (`20%..100%`, step `2%`), monospace numeric readouts, independent `Reset Control Center` button, and a live translucent/scaled mini preview swatch showing real glass alpha and pixel width.

### 8.2 Files Changed (`e5b9ffd..HEAD`)

- **Modified (17):** `components/AnchoredPopup.qml`, `config/bar_config.json`, `docs/development/AB01_NATIVE_QUICK_INTERACTIONS_REPORT.md`, `modules/controlcenter/AudioDevicePanel.qml`, `modules/controlcenter/BrightnessControl.qml`, `modules/controlcenter/ControlCenter.qml`, `modules/controlcenter/ControlCenterPolicy.js`, `modules/controlcenter/ControlCenterPopup.qml`, `modules/controlcenter/MediaControl.qml`, `modules/controlcenter/NetworkPanel.qml`, `modules/controlcenter/PowerPanel.qml`, `modules/controlcenter/QuickTile.qml`, `modules/controlcenter/SessionRow.qml`, `modules/controlcenter/VolumeControl.qml`, `modules/settings/SettingsWindow.qml`, `services/config/ConfigService.qml`, `tests/test_final_customization.py`.

### 8.3 Validation Evidence (Safe-by-Default per `AGENTS.md`)

- `python3 -m unittest tests.test_final_customization -v` -> **Ran 13 tests — OK**
- `python3 -m unittest modules/controlcenter/test_controlcenter.py` -> **Ran 9 tests — OK (`skipped=1` opt-in test)**
- `python3 -m unittest discover -s tests` -> **Ran 740 tests in 52.529s — OK (`skipped=48` opt-in runtime tests)**
- `python3 -m unittest tests.test_dock_window_filter` -> **Ran 27 tests — OK**
- `python3 -m unittest discover -s tools/rush/tests` -> **Ran 42 tests — OK**
- `/usr/lib/qt6/bin/qmllint -I /usr/lib/qt6/qml -I . shell.qml components/*.qml modules/*/*.qml services/*/*.qml` -> **Exit 0**
- `/usr/bin/qmllint shell.qml components/*.qml modules/*/*.qml services/*/*.qml` -> **Exit 0**
- `git diff --check` -> **Exit 0**

**Unverified live compositor behavior (for maintainer pilot):** Live KWin visual inspection of Control Center at `80%`, `100%`, and `130%` scale and `20%..100%` opacity across both monitors, verifying click targets, detail navigation, independent display brightness, scrolling, Reset Control Center, and persistence across restart.

### 8.4 Manual Acceptance Checklist

- [ ] Settings (`Appearance` tab) shows Control Center Scale (`80–130%`), Background Opacity (`20–100%`), numeric readouts, live preview, and independent Reset Control Center without altering Bar/Dock settings.
- [ ] Control Center opens cleanly scaled on both monitors with 1:1 clickable controls (no visual-transform input mismatch), crisp foreground text/icons/sliders at low background opacity, smooth detail/back navigation, scrolling, and independent dual-display brightness.
- [ ] Scale and opacity values persist after restarting QS-KDE; defaults (`100%`, `80%`) preserve the exact prior appearance.
