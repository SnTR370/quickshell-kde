# Development Guide & Architecture

This document details the internal architecture, service abstractions, KWin integration, and development workflow for **quickshell-kde**.

---

## 1. Architectural Principles

### Compositor Isolation via Service Adapters
UI components in `modules/` MUST NOT directly invoke compositor-specific shell commands (`hyprctl`, `niri msg`, `qdbus`, etc.). All compositor interactions must be mediated by the singleton `KWinService` located in `services/kwin/KWinService.qml`.

This provides three key advantages:
1. **Maintainability**: When KDE / KWin DBus interfaces change or new Wayland protocols land, only the service layer needs modification.
2. **Testability**: UI modules can be inspected independently from specific compositor states.
3. **Safety**: No arbitrary shell command injection across UI files.

```
┌────────────────────────────────────────────────────────┐
│                      UI Modules                        │
│   (Bar, Dock, Launcher, OSD, Notifications, Media)     │
└───────────────────────────┬────────────────────────────┘
                            │ QML Property Bindings / Signals
┌───────────────────────────▼────────────────────────────┐
│                    Services Layer                      │
│ (KWinService, AudioService, MprisService, Theme, etc.) │
└─────────────┬────────────────────────────┬─────────────┘
              │ DBus / Protocols           │ Native QML / C++
┌─────────────▼─────────────┐   ┌──────────▼─────────────┐
│    KWin / KDE Plasma 6    │   │  Quickshell Native     │
│   (VirtualDesktops, etc.) │   │  (Pipewire, Wayland)   │
└───────────────────────────┘   └────────────────────────┘
```

### Decoupled Reactive State
All core services export reactive QML properties and signals. UI components declare data bindings rather than polling or invoking imperative fetch loops.

### Zero Root / Safe Storage
* The shell never modifies root filesystems (`/etc`, `fstab`, `/boot`).
* Configuration is loaded from `$XDG_CONFIG_HOME/quickshell-kde/` (falling back to built-in defaults in `config/`).
* User caches are kept in `$XDG_CACHE_HOME/quickshell-kde/`.

---

## 2. Module & Service Structure

### `services/`
* **`services/kwin/KWinService.qml`**:
  * Manages virtual desktop synchronization via `org.kde.KWin.VirtualDesktopManager`.
  * Handles dynamic monitor output detection via `Quickshell.screens` and `org.kde.KWin.activeOutputName`.
  * Exposes desktop switching (`setCurrentDesktop`, `nextDesktop`, `previousDesktop`), desktop creation, show-desktop toggling, and KDE settings launcher.
  * Employs an event debounce timer plus a lightweight 3000ms polling fallback to sync desktop changes made outside Quickshell (e.g. compositor shortcuts).
* **`services/kwin/WindowService.qml`**:
  * Queries running windows via KWin's D-Bus runner interface (`org.kde.KWin /WindowsRunner`) and caches per-UUID window metadata (`desktopFile`, `resourceClass`, `resourceName`) from `org.kde.KWin.getWindowInfo`.
  * Manages UUID-targeted window activation (`activateWindow`), minimize/restore toggling, multi-window cycling (`cycleAppWindows`), graceful window close (`closeWindow`), and multi-monitor movement (`moveWindowToOutput`) via transient KWin 6 scripts (`services/kwin/scripts/`).
  * Employs a 1000ms `/WindowsRunner` polling timer as an external lifecycle sync fallback under standard KWin Wayland sessions where `zwlr_foreign_toplevel_manager_v1` is restricted, without mutating local window/output state optimistically before KWin confirmation.
  * **KWin event bridge**: in every live KWin session (independent of the Intellihide setting — it also feeds window activation and active-output events consumed by the dock and popups), loads the compiled QML plugin in `services/kwin/bridge/` (see `services/kwin/bridge/README.md`) through a `Loader` and merges live window geometry/minimize/desktop events from a resident KWin script (`services/kwin/scripts/kwin-event-bridge.js`) via `BridgeRecords.js` — this is the authoritative writer for `windowStates`/`windowOutputs` while healthy. Polling reductions (activation/desktop) are granted only on ARRIVAL of genuine records and revoked on any desync or bridge drop; a plugin built before the protocol-2 extension keeps fully functional v1 behavior (the script gates extended records behind the plugin's `__PLUGIN_PROTOCOL__` substitution). If the plugin is missing, unloadable or ABI-incompatible, the Loader fails gracefully and the snapshot-based sync path above remains in charge (covered by `tests/test_bridge_fallback.py` and `tests/test_kwin_bridge_reliability.py`).
* **`services/brightness/BrightnessService.qml`**:
  * Event-driven display brightness management listening to `org.kde.ScreenBrightness` D-Bus signals (`BrightnessChanged`).
  * Dynamically discovers connected display paths via `DisplaysDBusNames` and reads hardware `MaxBrightness` and `Brightness`.
  * Adjusts brightness smoothly via `AdjustBrightnessRatio` with non-root sysfs `/sys/class/backlight/*` fallback.
  * Dispatches `osdPulse()` signal on brightness changes to trigger on-screen display overlay.
* **`services/audio/AudioService.qml`**:
  * Interacts with `Quickshell.Services.Pipewire` for default sink/source volume, mute state, and description.
  * Dispatches `osdPulse()` signal on volume changes to trigger the on-screen display overlay.
* **`services/mpris/MprisService.qml`**:
  * Tracks media players via `Quickshell.Services.Mpris`.
  * Selects the currently active/playing media session.
  * Exposes playback controls (`playPause`, `next`, `previous`, `seek`) and track metadata.
* **`services/applications/ApplicationService.qml`**:
  * Manages indexed applications parsed from XDG desktop directories by `scan_apps.py`.
  * Offers instant in-memory search and category filtering.
  * Launches applications safely via `gio launch` / `gtk-launch` or tokenized argument execution without invoking `sh -c`.
  * Uses `ConfigService` as the single source of truth for dock pinned applications (loaded dynamically from configuration defaults).
* **`services/notifications/NotificationService.qml`**:
  * Implements `Quickshell.Services.Notifications.NotificationServer` via conditional dynamic `Loader`.
  * Disabled by default (`notificationsEnabled: false`) so it does not attempt to register `org.freedesktop.Notifications` while KDE Plasma's notification daemon is active.
  * Activates cleanly when enabled for standalone KWin compositor sessions.
* **`services/network/NetworkService.qml`**:
  * 100% declarative and event-driven network state tracking via native `Quickshell.Networking` (Ethernet / Wi-Fi / Disconnected), active device name, hardware MAC address, Wi-Fi SSID, and signal strength (0–100%) with zero polling timers.
* **`services/battery/PowerService.qml`**:
  * Tracks battery charge level and AC power status via `Quickshell.Services.UPower` with sysfs fallback.
* **`services/theme/Theme.qml` & `ThemeService.qml`**:
  * Comprehensive design token system: spacing scale, radius scale, icon sizes, typography, and animation curves.
  * Real-time loading of theme presets (`breeze-dark`, `catppuccin-mocha`, `nord`, `tokyo-night`).
* **`services/config/ConfigService.qml`**:
  * Persistent JSON settings store for bar position, height, opacity, output filtering, dock autohide, and theme settings.
  * Loads default schemas from `config/` via `JsonStore.fallbackPath` without hardcoding user/app IDs in QML.
  * Layout preset API (`applyLayoutPreset`, `getLayoutPresetDiff`, `layoutPresetMatches`) backed by the pure `services/config/LayoutPresets.js` library: presets touch surface geometry and Bar module slots only, are validated against the module registry plus surface/Settings lockout rules before applying, and always preserve pinned apps, monitor choices, theme, tray policies and other user preferences.
  * Converts QVariant-marshaled sequence values from the `JsonStore` load signal back to real JS arrays (`_jsArray`); without this, slot and monitor lists loaded from disk fail `Array.isArray` and silently fall back to defaults.

### `components/`
* `SvgIcon.qml`: Universal icon delegate supporting freedesktop system theme icons and SVG files.
* `IconButton.qml`: Animated button with hover magnification, ripple feedback, tooltips, and badge counts.
* `Surface.qml`: Background container with theme-driven background, border, and opacity.
* `Card.qml`: Structured container for lists and notifications.
* `Slider.qml`: Smooth slider with click, drag, and mouse wheel adjustments.
* `Tooltip.qml`: Lightweight hover tooltip.
* `Badge.qml`: Pill count badge.

### `modules/`
* `modules/bar/`: Multi-screen top/side bar with dynamic slot rendering, per-monitor output selection, and hardware blur.
* `modules/dock/`: Magnifying dock with real autohide, pointer edge triggers, running app indicators, unpinned running tasks, and right-click context menu.
* `modules/launcher/`: Spotlight application dashboard with category filtering, search input, and power management actions.
* `modules/notifications/`: Floating toast popup notifications.
* `modules/osd/`: HUD overlay for PipeWire volume and KDE display brightness adjustments.
* `modules/media/`: Extended popup player with album art and track details.
* `modules/settings/`: Comprehensive settings configuration window, including the Layout Presets section (preset selection, exact change preview, apply) built on the ConfigService preset API.

---

## 3. Running & Testing Safely

### Isolated Launch
Never install or copy development files directly into your primary `~/.config/quickshell/` directory.

Run the shell directly from the repository using:
```bash
quickshell -p ./shell.qml
```

### Checking Running Instances & Logs
```bash
# List active quickshell instances
quickshell list

# Terminate running quickshell instances
quickshell kill
```

### Static Analysis & Validation
```bash
# Run QML syntax check
qmllint shell.qml components/*.qml modules/**/*.qml services/**/*.qml
```

### KWin Event Bridge Plugin (Intellihide)
The event-driven Intellihide uses a small compiled Qt6 QML plugin. Sources,
`qmldir` and `qmltypes` are committed; the `.so` binaries are built locally
(never committed — they are Qt-build and CPU specific). Build, install,
ABI requirements, availability check and fallback behavior are documented in
[`services/kwin/bridge/README.md`](services/kwin/bridge/README.md). Without
the built binaries everything still works — the shell falls back to the
snapshot-based window sync.

### Test Suite Inventory
```bash
# Default regression suite (safe-by-default): runs ONLY static source contracts,
# deterministic fixture tests, pure Node JS unit tests, qmllint, and mock-based
# safety regression checks. Never spawns Quickshell, KWin, qmltestrunner, or D-Bus.
python3 -m unittest discover -s tests

# Isolated offscreen QML / Quickshell runtime probes (restricted private D-Bus
# config with zero host service auto-activation, private HOME/XDG dirs):
QS_KDE_OFFSCREEN_TESTS=1 python3 -m unittest discover -s tests

# Isolated nested compositor rigs (kwin_wayland --virtual + verified private
# Wayland socket inside a restricted private D-Bus session):
#   tests.test_kwin_bridge_integration  — event bridge E2E (needs the built
#                                         bridge plugin, see bridge/README.md;
#                                         skips on a stale pre-protocol build)
#   tests.test_dock_meta_shortcuts      — Meta+1..9 incl. KWin-restart survival
#   tests.test_milestone_3a             — test_09 full-shell startup smoke
#   tests.test_runtime_ux               — test_11 full-shell startup smoke
QS_KDE_WAYLAND_RIG_TESTS=1 python3 -m unittest tests.test_kwin_bridge_integration

# Live-session tests (real session-bus state: KWin WindowsRunner, MPRIS,
# org.kde.ScreenBrightness) are opt-in only:
QS_KDE_LIVE_SESSION_TESTS=1 python3 -m unittest tests.test_runtime_ux

# Helper-call frequency measurement rig (own kwin_wayland + quickshell on a
# private bus; heavy) is opt-in only — unified with the central rig gate:
QS_KDE_WAYLAND_RIG_TESTS=1 python3 -m unittest tests.test_kwin_call_frequency
```
See [`AGENTS.md`](AGENTS.md) and [`tests/qs_test_env.py`](tests/qs_test_env.py) for
the full isolation and opt-in contract. The `tests/` directory is the single
regression entry point: module-scoped suites outside `tests/` (e.g. the
controlcenter suite) are loaded through shims like
`tests/test_controlcenter_module.py` so `discover` runs their static checks too.

---

## 4. Milestone 2 Implementation & Milestone 3 Roadmap

### Milestone 2 Achievements
* **KWin Window & Task Management**: Reactive window tracking, active window highlighting, and task activation via `WindowService.qml`.
* **Complete Dock Experience**: Running app indicator pills, active focus highlight, unpinned running apps display, middle-click launch, right-click context menu, and true autohide with pointer edge triggers.
* **Display Brightness & OSD**: D-Bus brightness service integrated with dynamic on-screen HUD overlay.
* **Per-Monitor Output Selection**: Configurable per-module display filters (`all`, `primary`, or output names).
* **Hardware Blur Integration**: Native KWin Wayland blur protocol integration via `ext_background_effect_manager_v1` / `BackgroundEffect.blurRegion`.
* **Design System & Settings UX**: Centralized design tokens and structured in-shell settings dashboard.

### Milestone 3 Objectives
1. Layout presets (macOS floating dock, Windows/KDE classic taskbar, Minimalist top panel) — **implemented on `feat/beta-layout-presets`**: Everyday / Classic / Minimal presets with change preview, lockout-safe validation, persistence and restart survival (`tests/test_layout_presets.py`).
2. Wallpaper color extraction (Material You / pywal color palette generation).
3. Window preview tooltips on dock hover.
4. Comprehensive automated test suite and CI workflow.
