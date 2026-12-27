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
