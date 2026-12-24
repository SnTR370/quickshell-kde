# QS-KDE Operation AB-01 — Product Experience & Visual Modernization Report

- **Target Version (development target, unpublished):** `ab.0.1`
- **Branch:** `integration/ab-01`
- **Worktree:** `/home/sena/Projects/quickshell-kde-ab-01`
- **Baseline Tag:** `ab.0.03v`
  - Annotated tag object: `21880cbf984b35ddd69cdc7c67720436dd525b18`
  - Baseline commit SHA: `1034b5aab3d5c787f7bf513074216dab1cf3106e`
- **Final Code Commit SHA (prior to this report commit):** `0f6049962db06e3adaef107a9e4dd2b7f124019a`
- **Host Environment Observed (read-only inspection):** Arch Linux, KDE Plasma / KWin `6.8.4-3`, `kpipewire 6.8.4-1`, `plasma-workspace 6.8.4-1`, `qt6-base 6.12.1-2`, `qt6-declarative 6.12.1-1`, `quickshell 0.3.2-1` (built 2026-10-08 against Qt `6.12.0`).

---

## 1. Commit Inventory (`ab.0.03v..HEAD`)

| Order | Short SHA | Full SHA | Summary |
| :--- | :--- | :--- | :--- |
| 1 | `e6cfe93` | `e6cfe93f78660d18ff261a55ad2339c9f82ed657` | `fix(popup): enable Wayland grabFocus dismissal and global popup ownership` |
| 2 | `55bff7d` | `55bff7d4873a2b84c1840ebffbf41ced1453cbaf` | `fix(bar): disable auto exclusionMode and align floating bar geometry` |
| 3 | `f76699e` | `f76699e9dbfcad1db20b38eb4f9a790264ebf514` | `fix(osd): disable duplicate default shell OSD in KDE-native sessions` |
| 4 | `d022e71` | `d022e7168b21807a6936205ad039cc3df2b83c99` | `fix(dock): skip wheel window cycling for zero or single eligible window` |
| 5 | `d72db10` | `d72db109a084a8208aa00a3b9ffa82149c898d60` | `feat(dock): add optional KDE-native minimize icon geometry publisher` |
| 6 | `6886a89` | `6886a891bba98072f76c4be22afe797aa4504efc` | `fix(launch): restore user XDG environment for apps spawned from isolated pilots` |
| 7 | `b824c53` | `b824c53d4999da06e0ce8794b7815a401cffc37b` | `test(dock): align stack toggle contract with PopupService.toggle` |
| 8 | `a93f4ab` | `a93f4ab09bc0fb841593b168e9337f4fe33f8f7c` | `fix(bridge): load BridgeHost.qml via local file URL to bypass qs:@/ scheme` |
| 9 | `df8718f` | `df8718f9608b81011ddb3e989c40e76f5e01a53b` | `feat(dock): integrate KDE-native PipeWire live window previews (from e8092b0)` |
| 10 | `e3ccc23` | `e3ccc23947c04d739a0775ebe8dcf0c188b55264` | `style(theme): modernize shared visual language, light preset, and reduced motion` |
| 11 | `233b814` | `233b8143a66c9b22bd402485ed54975a704443dc` | `style(dock): refine magnification lift, active indicators, and popup cards` |
| 12 | `5db6610` | `5db66103a7325379f8390a241fb5481e9e812ae5` | `style(bar): refine visual hierarchy, pill indicators, and smooth transitions` |
| 13 | `9be8d06` | `9be8d06b1a4fd3ba073e941e1f9bf74c758e1c4a` | `style(controlcenter): modernize composition, tiles, sliders, and session bar` |
| 14 | `17d7eae` | `17d7eaeec6e21ea77003c536f54b73f3e305626c` | `test(ui): add visual modernization, light preset, and reduced-motion tests` |
| 15 | `0f60499` | `0f6049962db06e3adaef107a9e4dd2b7f124019a` | `fix(ui): preserve tooltip bubble and tray overflow sizing contracts` |

All four integrated AB-003 submissions (ThemeService FileView consistency, BrightnessService sysfs/D-Bus telemetry & multi-display ownership, KWinEventBridge reliability layers, and Arena Installer transactional recovery) are preserved intact.

---

## 2. Root Causes and Implemented Fixes

### 1A. Popup Dismissal & Global Ownership (`e6cfe93`, `b824c53`)
- **Root Cause:** `components/AnchoredPopup.qml` explicitly set `grabFocus: false`, preventing Wayland `xdg_popup::grab`. Clicking on desktop wallpaper, the top bar, the dock, or a second monitor did not always trigger a KWin active-window change, leaving dock menus, top-bar menus, and Control Center stuck open. In addition, popups across different `PanelWindow` surfaces (bar vs dock vs second monitor) lacked a shared ownership coordinator, and sibling non-grabbing `Tooltip` `PopupWindow`s could collide with an active grabbing popup under QtWayland.
- **Fix:**
  - Added pure state machine `services/core/PopupPolicy.js` and singleton `services/core/PopupService.qml` (registered in `services/core/qmldir` and `services/qmldir`) to coordinate single active popup ownership across all surfaces and monitors, suppress same-click reopen when compositor `popup_done` fires just before trigger `onClicked`, and expose reactive `canShowTooltip(parentWindow)`.
  - Switched `components/AnchoredPopup.qml` to native Wayland `grabFocus: true` (outside pointer/touch clicks trigger compositor `popup_done` without any fullscreen input blocker; `Escape` routes directly to the popup), unified `_handleOpened()`/`_handleClosed(externalDismiss)` to initialize on `Component.onCompleted` and avoid duplicate `closed()` signals, matched rounded `BackgroundEffect.blurRegion` radius to `popupSurface.radius`, and retained KWin desktop/show-desktop/active-window fallback.
  - Updated `components/Tooltip.qml` to suppress sibling tooltip windows while another window owns a grabbing popup.
  - Routed all popup triggers (`AudioModule`, `BrightnessModule`, `MediaModule`, `ControlCenterButton`, `PowerButton`, `TrayModule`, `DockItem`) through `PopupService.toggle(...)` and fixed `DockItem.onActivePopupItemChanged` to also close `stackOpen`.
  - Regression coverage: `tests/test_popup_dismissal.py`, updated legacy `grabFocus: false` assertions in `tests/test_runtime_ux.py` and `tests/test_dock_keyboard.py`, and updated stack toggle contract in `tests/test_dock_stacks.py`.

### 1B. Floating Top Bar Geometry (`55bff7d`)
- **Root Cause:** Quickshell's `PanelWindow` defaults to `exclusionMode: ExclusionMode.Auto` with `exclusiveZone: 0`. When `barReserveSpace === false`, binding `exclusiveZone: 0` matched the initial property value `0` and never switched `exclusionMode` out of `Auto`, causing `zwlr_layer_surface_v1` to auto-reserve struts for the 3-edge-anchored bar. In addition, `Bar.qml` previously combined `PanelWindow.margins` with `exclusiveZone: barHeight + offset` (risking KWin strut/margin double-counting), passed `-1` on the stretched axis, and omitted a rounded `blurRegion` radius.
- **Fix:**
  - Added pure geometry helpers `barWindowThickness`, `barExclusiveZone`, and `barSurfaceMargins` in `modules/bar/BarLayout.js`.
  - Updated `modules/bar/Bar.qml` to set explicit `exclusionMode: ExclusionMode.Normal`, keep `PanelWindow.margins` flush at `0`, inset `barSurface` via `anchors.*Margin`, bind `mask: Region { item: barSurface }` so the floating gap stays click-through, bind rounded `BackgroundEffect.blurRegion` radius, and use `0` on the stretched axis.
  - Added explicit `exclusionMode: ExclusionMode.Normal` across `Dock.qml`, `LauncherWindow.qml`, `SettingsWindow.qml`, `ToastHost.qml`, and `OSDHost.qml` so reservation policy stays strictly explicit and decoupled from visual floating style.
  - Regression coverage: `tests/test_floating_bar_geometry.py`.

### 1C. Duplicate Audio & Brightness OSD (`f76699e`)
- **Root Cause:** `OSDHost.qml` unconditionally surfaced a shell `BrightnessOSD` on every `BrightnessService.osdPulse`, duplicating KDE Plasma's native OSD in standard KDE sessions.
- **Fix:**
  - Added `osdEnabled: false` default to `config/bar_config.json` and `services/config/ConfigService.qml` (loaded, persisted, and exposed via `setOsdEnabled`).
  - Gated `modules/osd/OSDHost.qml` visibility and `BrightnessService.onOsdPulse` on `ConfigService.osdEnabled` (stopping `osdTimer` when disabled), keeping `BrightnessOSD` available as an explicit opt-in for standalone KWin sessions without Plasma. No duplicate audio OSD or notification daemon was introduced.
  - Exposed **Standalone Brightness OSD** toggle in `modules/settings/SettingsWindow.qml`.
  - Regression coverage: `tests/test_osd_policy.py`.

### 1D. Single-Window Wheel Cycling Spam (`d022e71`)
- **Root Cause:** `WindowService.cycleAppWindows()` previously dispatched `activateWindow(wins[0].id)` (and therefore `qdbus6 org.kde.KWin /WindowsRunner org.kde.krunner1.Run` + log entry) even when an app had only `1` eligible window.
- **Fix:**
  - Updated `modules/dock/DockItem.qml::handleWheel()` to bail early when `root.windowCount <= 1`, and updated `services/kwin/WindowService.qml::cycleAppWindows()` to return `false` without invoking `activateWindow()` when `wins.length <= 1` (while keeping cycle index bookkeeping clean).
  - Multi-window cycling (forward/reverse/wraparound, filtering, grouping, window identity) and single-window left-click toggle behavior are fully preserved.
  - Regression coverage: `tests/test_wheel_cycling.py` and updated single-window case in `tests/test_dock_blitz.py`.

### 1E. Minimize/Restore Animation Target (`d72db10`)
- **Root Cause & Native Capability Investigation:**
  1. KWin scripting `Window::iconGeometry` (`/usr/include/kwin/window.h`) is **read-only** (`Q_PROPERTY(KWin::RectF iconGeometry READ iconGeometry)` — no setter in `window.h`, `workspace.h`, or `dbusinterface.h`).
  2. KWin `6.8.4` does **not** expose `zwlr_foreign_toplevel_management_v1` or `ext_foreign_toplevel_list_v1`, so Quickshell's `Toplevel.setRectangle()` has no toplevels on KWin.
  3. KWin `6.8.4` accepts minimize geometry exclusively via `org_kde_plasma_window_management` (`org_kde_plasma_window::set_minimized_geometry`), exposed to QML via KDE's native `org.kde.taskmanager` `TasksModel::requestPublishDelegateGeometry(idx, rect, item)` (`/usr/include/taskmanager/waylandtasksmodel.h`).
- **Fix:**
  - Added pure helper `modules/dock/IconGeometry.js` (UUID normalization, logical multi-monitor rect calculation, visibility/drag/stack gating, diffing) and isolated dynamically-loaded host `modules/dock/NativeTaskGeometryHost.qml` using `org.kde.taskmanager` `TasksModel::requestPublishDelegateGeometry(idx, rect, iconContainer)` so Wayland surface mapping automatically respects dock edge, multiple monitors, fractional scaling, floating mode, and icon movement without simulated QML animations.
  - Wired one shared lazy `Loader` per dock `PanelWindow` in `modules/dock/Dock.qml` and `Qt.callLater`-coalesced updates (zero new `Timer`s) in `modules/dock/DockItem.qml`.
  - **Exact Host Limitation:** KWin restricts `org_kde_plasma_window_management` to system desktop entries declaring `X-KDE-Wayland-Interfaces=org_kde_plasma_window_management`. Installed `/usr/share/applications/org.quickshell.desktop` omits `X-KDE-Wayland-Interfaces`, so an unprivileged Quickshell instance observes `tasksModel.count === 0` and degrades cleanly to a zero-cost no-op until the maintainer authorizes the desktop entry (see Section 5).
  - Regression coverage: `tests/test_icon_geometry.py`.

### 1F. Isolated Pilot Application Theme Environment (`6886a89`)
- **Root Cause:** Running isolated pilot tests with `env XDG_CONFIG_HOME=/tmp/... XDG_CACHE_HOME=/tmp/... quickshell ...` caused spawned applications (`Dolphin`, KDE System Settings, `kcmshell6`, `systemsettings`) to inherit the pilot's temporary `/tmp/...` XDG directories. KDE Frameworks (`KConfig`/`KColorScheme`) then missed `~/.config/kdeglobals`, falling back to default light widget palettes while KWin window decorations remained dark.
- **Fix:**
  - Added pure helper `services/applications/LaunchEnv.js` detecting ephemeral pilot overrides (`XDG_CONFIG_HOME` / `XDG_CACHE_HOME` under `/tmp`, `/var/tmp`, or `XDG_RUNTIME_DIR` while `HOME` is non-ephemeral, or explicit `QS_KDE_USER_XDG_CONFIG_HOME` / `QS_KDE_USER_XDG_CACHE_HOME`) and restoring the user's real `$HOME/.config` and `$HOME/.cache` **only** for spawned desktop applications. Normal sessions, custom `$HOME`-internal XDG paths, and isolated test sandboxes (where `HOME` is also under `/tmp`) are untouched.
  - Also added optional `QS_KDE_CONFIG_DIR` shell-only config isolation (read by `ConfigService.qml` and `ThemeService.qml`) so future pilots can isolate shell config without overriding `XDG_CONFIG_HOME` at all.
  - Wired into `ApplicationService.qml`, `KWinService.qml`, `AudioService.qml`, and `NetworkService.qml` while preserving desktop entry execution semantics and launch security.
  - Regression coverage: `tests/test_launch_env.py`.

### 2. Native Bridge Runtime Compatibility (`a93f4ab`)
- **Root Cause Analysis (two distinct causes separated cleanly):**
  1. **Project-side plugin resolution defect (`module "." plugin "kwineventbridgeplugin" not found`):**
     - `WindowService.qml` loaded `Loader { source: "bridge/BridgeHost.qml" }`.
     - Inside Quickshell, `QsUrlInterceptor` rewrites shell files under the virtual `qs:@/` scheme (`qs:@/qs/services/kwin/WindowService.qml`), so relative `"bridge/BridgeHost.qml"` resolved to `qs:@/qs/services/kwin/bridge/BridgeHost.qml` and its implicit directory `qmldir` resolved to `qs:@/qs/services/kwin/bridge/qmldir`.
     - Qt's `QQmlPluginImporter::resolvePlugin` resolves dynamic `.so` QML plugins only from local filesystem directories, never from virtual URL schemes, causing `module "." plugin "kwineventbridgeplugin" not found` even after compiling the `.so` binaries locally. Static binary inspection of `/usr/bin/quickshell` (`QsUrlInterceptor::intercept`) confirmed that `file://` URLs bypass `qs:@/` rewriting untouched.
     - Additionally, fresh worktrees omit gitignored `.so` binaries until built locally.
  2. **Host Qt version warning (`6.12.0` vs `6.12.1`):**
     - `/usr/bin/quickshell` (`quickshell 0.3.2-1`, packaged 2026-10-08) was compiled against Qt `6.12.0` and links `Qt_6_PRIVATE_API` symbols, while host `qt6-base 6.12.1-2` and `qt6-declarative 6.12.1-1` updated to `6.12.1`.
     - Our compiled `libkwineventbridgeplugin.so` and `libkwineventbridge.so` link **only** public `Qt_6` / `Qt_6.12` ABI symbols (`readelf -V` confirms zero `Qt_6_PRIVATE_API`), so Qt `6.12.1` loads the bridge plugin cleanly. The startup compatibility warning is a **host `quickshell` package issue**, not a bridge plugin defect (rebuild instructions provided in Section 7 for separate maintainer authorization).
- **Fix:**
  - Added `BridgeRecords.resolveBridgeHostUrl(shellDir)` in `services/kwin/BridgeRecords.js` (RFC-8089 segment-encoded `file:///.../services/kwin/bridge/BridgeHost.qml`, with relative `"bridge/BridgeHost.qml"` fallback when `shellDir` is absent) and updated `WindowService.qml`'s `bridgeLoader.source` to use it.
  - Updated `services/kwin/bridge/README.md`, rebuilt fresh Release `.so` binaries against host Qt `6.12.1` into `services/kwin/bridge/` (gitignored), and preserved full `Loader.Error` snapshot fallback.
  - Regression coverage: `tests/test_bridge_module_resolution.py`.

### 3. Live Window Preview Integration (`df8718f`)
- **Source Candidate:** `feat/dock-preview-productization-ab002` (`e8092b0ab637764095ccf577b97879897e7ae4a5`, 3 commits above merge-base `62758983`).
- **Compatibility Audit & Integration:**
  - Applied cleanly with zero conflicts against `ab.0.03v` and AB-01 commits (`PopupService`, `AnchoredPopup` `grabFocus: true`, `osdEnabled`, `LaunchEnv`).
  - Uses KDE-native `org.kde.taskmanager` (`ScreencastingRequest`) + `org.kde.pipewire` (`PipeWireSourceItem`) isolated in dynamically-loaded `modules/dock/NativePipeWireStreamHost.qml`.
  - Pure policy & process-wide multi-monitor stream lease in `modules/dock/LivePreviewPolicy.js`: lazy open + 120 ms settle debounce, viewport culling + 90 ms scroll settle, global concurrent stream cap (default `6`, range `1–12`), immediate teardown on close/revocation, 1800 ms frame-readiness watchdog, real live compositor frames only (honest icon/status fallback when unavailable or paused; no screenshots or fake thumbnails).
  - Preserves exact `WindowChooserPopup` `MouseArea`/accessibility contract (`3` `MenuItem`s, `0` `MouseArea`s inside `WindowPreviewSurface`).
  - Integrated as a single, self-contained, reversible commit (`df8718f`) with settings UI controls (`Live Window Previews`, `Max Concurrent Preview Streams`, capability diagnostic summary, `Reset Preview Defaults`) and `tests/test_dock_live_preview.py` + `tests/live_preview_rig.py` (all runtime tiers strictly opt-in gated).
  - **Runtime acceptance status:** Pending live interactive verification on physical KDE Plasma Wayland (requires KWin `zkde_screencast_unstable_v1` authorization; degrades honestly to fallback cards otherwise).

---

## 3. Visual Modernization Summary (Grouped by Component)

### Shared Visual Language & Core Components (`e3ccc23`, `0f60499`)
- **`services/theme/Theme.qml`:** Added dark/light-aware derived glass & elevation tokens (`isDarkTheme`, `glassHighlight`, `glassBorder`, `surfaceElevated`, `subtleFill`, `hoverFill`, `pressFill`, `divider`) so dark themes, light themes, and custom user JSON themes automatically maintain clear contrast and depth. Added `reducedMotion` and `motionDuration(ms)` collapsing animations cleanly to `0 ms` when enabled.
- **`themes/breeze-light.json` & `services/theme/ThemeService.qml`:** Added crisp `Breeze Light` preset (`breeze-light`) registered alongside `breeze-dark`, `catppuccin-mocha`, `nord`, and `tokyo-night`.
- **`services/config/ConfigService.qml`, `config/bar_config.json`, `modules/settings/SettingsWindow.qml`:** Added persistent `reducedMotion` setting (default `false`) with Settings UI toggle.
- **`components/Surface.qml`:** Refined translucent glass border (`Theme.glassBorder`) plus a lightweight 1 px inner specular rim (`innerRim`, zero shader overhead) for elevated bordered surfaces.
- **`components/AnchoredPopup.qml`:** Smooth edge-origin micro-scale (`0.97 -> 1.0`) and opacity entrance animation (instant under `reducedMotion`), elevated glass border, and `popupOpacity: 0.94`.
- **`components/Slider.qml`, `IconButton.qml`, `Badge.qml`, `Tooltip.qml`:** Added tactile slider handle halo + clamped travel bounds, translucent hover/press fills on buttons, automatic contrast foreground on `Badge` (`Theme.contrastColor`), and frosted pill styling on `Tooltip`.

### Dock (`233b814`)
- **`modules/dock/Dock.qml` & `DockSeparator.qml`:** Elevated glass rim on floating docks (`elevation: 2`), crisp screen-facing hairline divider on attached docks (`!isFloating`), harmonized rounded Launcher/Settings slots (`Theme.radiusMedium`, `Theme.subtleFill`), and tapered divider bars (`Theme.divider`).
- **`modules/dock/DockItem.qml`:** Added smooth edge-aware parabolic lift (`_magnifyLift`, perpendicular to dock edge, gated on `!Theme.reducedMotion` and `!dragging`) applied only to visual `iconContainer` so the `DockItem` pointer hitbox stays anchored without slip; replaced `OutBack` sweep wobble with smooth `Easing.OutCubic` (`135/115 ms`); refined rounded icon tiles (`Theme.radiusMedium`), translucent hover/active tint, and running/active pill indicator hierarchy.
- **`modules/dock/WindowChooserPopup.qml` & `WindowPreviewSurface.qml`:** Upgraded preview chooser width (`304 px` live / `268 px` compact), elevated card framing with active accent indicator dot & border, rounded status badge pill, and refined header icon badge.
- **`modules/dock/DockMenu.qml` & `StackPopup.qml`:** Harmonized spacing (`10 px`), icon header badge, `Theme.divider` hairlines, and `Theme.hoverFill` rows.

### Top Bar (`5db6610`, `0f60499`)
- **`modules/bar/Bar.qml`:** Elevated glass finish in floating mode, crisp screen-facing 1 px hairline in attached mode (preserving single `Surface {}` contract), and smooth `Behavior on x/y` center-slot transitions without layout jumps.
- **`modules/bar/ClockModule.qml`, `WorkspacesModule.qml`, `MediaModule.qml`, `AudioModule.qml`, `BrightnessModule.qml`, `NetworkModule.qml`, `BatteryModule.qml`, `TrayModule.qml`:**
  - Pill-shaped active/inactive workspace indicators with soft resting slots (`Theme.subtleFill`) and smooth width/color transitions.
  - Monospace tabular percentages (`Theme.fontFamilyMono`, `Font.DemiBold`) in Audio, Brightness, and Battery modules to prevent horizontal jitter on value changes, plus refined dot separator between clock time and date.
  - Playing accent tint on `MediaModule`, translucent hover/press/active pills across all status modules, and smooth hover color transitions in `TrayModule` and its overflow popup.
- **`modules/bar/AudioPopup.qml`, `BrightnessPopup.qml`, `PowerPopup.qml`, `modules/media/MediaPopup.qml`:** Sleeker sliders (`trackHeight: 7`, `handleSize: 15`), semantic warning/error hover tints on Restart/Shut Down, and upgraded `MediaPopup` with `52x52` framed album art card and `Playing`/`Paused` status badge.

### Control Center (`9be8d06`)
- **`modules/controlcenter/ControlCenter.qml`:** Balanced `380 px` width, structured header with accent icon badge + subtitle + translucent action pills, and cohesive footer capsule wrapping `SessionRow`.
- **`modules/controlcenter/QuickTile.qml`:** Fixed active-tile text contrast hierarchy (`Theme.foreground` title + soft tinted subtitle readable in both dark and light themes), `58 px` balanced height, 36 px circular icon medallion, and crisp hover/press feedback.
- **`modules/controlcenter/VolumeControl.qml`, `BrightnessControl.qml`, `MediaControl.qml`, `SessionRow.qml`:** Elevated inner cards (`Theme.surfaceElevated` + `Theme.glassBorder`), subtle mute/playback pill buttons, larger `50x50` framed album art, and semantic tinted Restart/Shut Down buttons in the session capsule.

---

## 4. Native Capability Decisions

| Capability | Chosen Mechanism | Status & Fallback |
| :--- | :--- | :--- |
| Popup outside-click & Escape dismissal | Native Wayland `xdg_popup::grab` via Quickshell `PopupWindow.grabFocus: true` + `PopupService` global ownership | Implemented; KWin desktop/active-window fallback retained; zero fullscreen blocker |
| Floating vs attached bar reservation | Explicit `ExclusionMode.Normal` + `BarLayout.barExclusiveZone(...)` + flush `PanelWindow` with `mask: Region { item: barSurface }` | Implemented; reservation independent of visual floating style |
| Audio/Brightness OSDs | Native KDE Plasma OSD by default (`osdEnabled: false`); standalone `BrightnessOSD` opt-in | Implemented; sliders/wheel/indicators preserved |
| Minimize/restore animation target | Optional KDE-native `org.kde.taskmanager` `TasksModel::requestPublishDelegateGeometry` (`org_kde_plasma_window_management`) | Implemented; clean no-op when KWin withholds privileged interface; no fake QML animation |
| Live window previews | KDE-native `org.kde.taskmanager` `ScreencastingRequest` (`zkde_screencast_unstable_v1`) + `org.kde.pipewire` `PipeWireSourceItem` | Integrated (`df8718f`); clean icon/status fallback when unavailable; no fake screenshots |
| Native KWin event bridge | Local `file:///` URL (`BridgeRecords.resolveBridgeHostUrl`) bypassing Quickshell `qs:@/` interceptor | Implemented + rebuilt against Qt `6.12.1`; `Loader.Error` snapshot fallback preserved |

---

## 5. Validation Results

> **Honesty Note:** All automated checks below ran in **safe-by-default mode** (no runtime opt-ins, no host D-Bus calls, no live KWin session, no GUI screenshots). Static tests, Node `vm` policy tests, `qmllint`, and CMake compilation verify contracts and logic, **not** visual appearance or live compositor behavior. Visual and interactive acceptance requires the maintainer checklist in Section 8.

| Verification Command | Result | Exact Counts / Notes |
| :--- | :--- | :--- |
| `python3 -m unittest discover -s tests` (sandboxed, safe-by-default) | **PASS (`0`)** | **701 tests** in 87.038s — **653 passed, 48 opt-in skipped, 0 failed, 0 errors** (1 pre-existing `ResourceWarning` at `tests/test_arena_adversarial.py:668`) |
| `python3 -m unittest tests.test_dock_window_filter` (with git worktree diff access) | **PASS (`0`)** | **27 tests** in 1.615s — **27 passed, 0 failed** (verifies `DockItem.qml` input-handler diff invariant and `DockKeyboardNav.qml` untouched) |
| `python3 -m unittest discover -s tools/rush/tests` | **PASS (`0`)** | **42 tests** in 0.049s — **42 passed, 0 failed** |
| `python3 -m unittest modules/controlcenter/test_controlcenter.py` | **PASS (`0`)** | **9 tests** in 0.009s — **8 passed, 1 opt-in skipped, 0 failed** |
| Repo-wide `/usr/lib/qt6/bin/qmllint -I /usr/lib/qt6/qml -I .` (all 69 runtime QML files) | **PASS (`0`)** | **69 / 69 files exited `0`** |
| Repo-wide Qt 5 `qmllint` (all 69 runtime QML files) | **PASS (`0`)** | **69 / 69 files exited `0`** |
| Clean CMake Release build of `services/kwin/bridge` (CMake 4.5.2, GCC 16.2.1, Qt 6.12.1) | **PASS (`0`)** | Built `libkwineventbridgeplugin.so` + `libkwineventbridge.so`, `RUNPATH=[$ORIGIN]`, `ldd` clean, zero `Qt_6_PRIVATE_API` |

New behavioral/contract test suites added in AB-01:
- `tests/test_popup_dismissal.py`
- `tests/test_floating_bar_geometry.py`
- `tests/test_osd_policy.py`
- `tests/test_wheel_cycling.py`
- `tests/test_icon_geometry.py`
- `tests/test_launch_env.py`
- `tests/test_bridge_module_resolution.py`
- `tests/test_dock_live_preview.py` (integrated from `e8092b0`)
- `tests/test_visual_modernization.py`

---

## 6. Remaining Runtime Limitations

1. **KWin Privileged Wayland Interfaces (`org_kde_plasma_window_management` and `zkde_screencast_unstable_v1`):**
   - Installed `/usr/share/applications/org.quickshell.desktop` declares no `X-KDE-Wayland-Interfaces` key (unlike `/usr/share/applications/org.kde.plasmashell.desktop`).
   - Without KWin interface authorization, minimize icon geometry (`NativeTaskGeometryHost.qml`) remains an inactive no-op (windows continue KWin's default corner animation) and live window previews (`NativePipeWireStreamHost.qml`) fall back honestly to static icon + title cards (`Preview unavailable`).
   - Authorizing system desktop entries under `/usr/share/applications/` requires separate maintainer action outside this operation.
2. **Host `quickshell 0.3.2-1` Built Against Qt `6.12.0` vs Host Qt `6.12.1`:**
   - `/usr/bin/quickshell` embeds build-time Qt `6.12.0` and links `Qt_6_PRIVATE_API`, causing Quickshell's startup compatibility warning against host Qt `6.12.1`.
   - This does not prevent our public-ABI `KWinEventBridge` plugin from loading, but rebuilding or updating the host `quickshell` package against Qt `6.12.1` is recommended to eliminate Qt private-API crash risk (maintainer-only action; instructions below).
3. **Live Visual & Interactive Acceptance:**
   - Dual-monitor physical Wayland rendering, visual aesthetics across themes, live PipeWire preview streaming, and live bridge KWin script registration are pending maintainer testing on the target KDE Plasma Wayland workstation.

---

## 7. Build Artifacts & Maintainer Commands

### Native KWin Event Bridge Build (already built locally into gitignored `services/kwin/bridge/`)
```sh
cmake -S services/kwin/bridge -B /tmp/kwineventbridge-build -DCMAKE_BUILD_TYPE=Release
cmake --build /tmp/kwineventbridge-build -j4
cp /tmp/kwineventbridge-build/libkwineventbridgeplugin.so \
   /tmp/kwineventbridge-build/libkwineventbridge.so \
   services/kwin/bridge/
```

Built binary checksums in this worktree (Qt `6.12.1`, GCC `16.2.1`):
- `services/kwin/bridge/libkwineventbridgeplugin.so`: `1a43ed2e896f40924580513310da53c7d6175ee8e3b78ad7942e77da65d50135` (`RUNPATH=[$ORIGIN]`, public `Qt_6` / `Qt_6.12` ABI only)
- `services/kwin/bridge/libkwineventbridge.so`: `981ea7dd5dae7efeaadca8084460cbec2f7ff6fd5f3b51db746821ad8f5540c3` (public `Qt_6` / `Qt_6.12` ABI only)

### Recommended Isolated Pilot Command (preserves native app theming)
```sh
QS_KDE_CONFIG_DIR=/tmp/qs-kde-ab01-pilot quickshell -p /home/sena/Projects/quickshell-kde-ab-01/shell.qml
```
*(Legacy `XDG_CONFIG_HOME=/tmp/... XDG_CACHE_HOME=/tmp/...` pilots are also automatically protected for spawned applications via `LaunchEnv.js`.)*

### Optional Host-Side Maintenance (Requires Separate Maintainer Authorization — NOT Run Here)
1. **Resolve Quickshell Qt `6.12.0` vs `6.12.1` package mismatch (Arch Linux):**
   - Check for an updated Arch `quickshell` rebuild (`pacman -Syu quickshell`), or rebuild from the Arch PKGBUILD against current Qt `6.12.1`:
     ```sh
     pkgctl repo clone --protocol=https quickshell && cd quickshell && makepkg -si
     ```
2. **Optional KWin Wayland interface authorization** (if opting into native minimize geometry and PipeWire live previews for `quickshell`):
   - Inspect `/usr/share/applications/org.quickshell.desktop` and evaluate adding `X-KDE-Wayland-Interfaces=org_kde_plasma_window_management,zkde_screencast_unstable_v1` per KDE Wayland security policy.

---

## 8. Maintainer Visual & Interactive Acceptance Checklist

Run in a controlled KDE Plasma Wayland dual-monitor pilot session:

- [ ] **Popups (1A):** Open Dock context menu, Window Chooser, Stack popup, Audio/Brightness/Media/Power/Tray-overflow popups, and Control Center; verify outside click (desktop, bar, dock, second monitor) dismisses immediately, `Escape` dismisses, clicking the same trigger toggles cleanly without reopening, clicking inside does not dismiss, and opening another popup closes the previous one cleanly.
- [ ] **Floating Bar Geometry (1B):** With `barFloating: true` and `barReserveSpace: false`, maximize a window on both monitors and verify it fills the full display height (no invisible reserved gap) and clicks in the gap above/beside the floating bar reach windows underneath; toggle `barReserveSpace: true` and `barFloating: false` to verify clean reservation and attached hairline separation.
- [ ] **OSD Policy (1C):** Change volume and brightness via bar scroll, Control Center sliders, and keyboard media keys; verify Plasma's native OSD shows alone with no duplicate QS-KDE OSD; confirm opting into **Standalone Brightness OSD** in Settings works when desired.
- [ ] **Wheel Window Cycling (1D):** Scroll over a dock icon with 0 or 1 window — confirm no repeated activation log spam; scroll up/down over a multi-window app — confirm smooth forward/reverse cycling; verify normal left-click toggle still works.
- [ ] **Minimize Target & Live Previews (1E, 3):** Click a multi-window app in the dock to inspect live preview cards (or honest fallback cards if `zkde_screencast_unstable_v1` is not authorized), scroll long lists, close popup and verify zero lingering PipeWire streams; test minimize animation with/without `org_kde_plasma_window_management` authorization.
- [ ] **App Theme Environment (1F):** Launch Dolphin and KDE System Settings from an isolated pilot (`XDG_CONFIG_HOME=/tmp/...` and `QS_KDE_CONFIG_DIR=/tmp/...`); verify native user dark/light KDE colors with no mixed light/dark widgets.
- [ ] **Native Bridge Loading (2):** Inspect Quickshell startup logs and verify `module "." plugin "kwineventbridgeplugin" not found` is gone and `KWinEventBridge` loads cleanly (or degrades cleanly if `.so` files are removed).
- [ ] **Visual Modernization & Reduced Motion (4):** Inspect Dock magnification lift + stable hitboxes, active/running pills, Top Bar hierarchy & workspace pills, Control Center tiles/sliders/media/session bar across `Breeze Dark`, `Breeze Light`, `Catppuccin Mocha`, `Nord`, and `Tokyo Night`, on both monitors, and verify **Reduced Motion** eliminates animations cleanly.
