## ab.0.1 — Product Experience & Native Quick Interactions Pre-Release (Alpha/Beta)

KDE-native. Composable. Userspace-first.

> **Pre-release notice:** Development pre-release (`ab.0.1`), built on top of [`ab.0.03v`](https://github.com/SnTR370/quickshell-kde/releases/tag/ab.0.03v) (`1034b5a`). **This is a pre-release, not a universally certified stable production release.** Runtime verification was performed on the maintainer's Arch Linux / KDE Plasma 6 / KWin Wayland dual-display desktop; evaluate in a controlled KDE Wayland session without removing your existing Plasma setup.

`ab.0.1` shifts focus from infrastructure hardening to everyday desktop usability: a refined translucent glass visual identity, smooth dock interaction and live previews, native in-shell quick settings and calendar, full surface customization, and a ground-up Settings application overhaul.

---

### Product Highlights

#### Visual Identity & Glass Materials
- **Modern glass themes (`Aether Glass`, `Aether Light`, `Breeze Light`) alongside preserved built-in themes (`Breeze Dark`, `Catppuccin Mocha`, `Nord`, `Tokyo Night`):** Balanced translucency, subtle rim highlights, refined material layering behind foreground content, high text/icon contrast across light and dark wallpapers, compositor backdrop blur bounded to rounded surface regions, and a Reduced Motion accessibility option (`themes/aether-glass.json`, `themes/aether-light.json`, `themes/breeze-light.json`, `components/Surface.qml`).
- **Cohesive Top Bar, Dock, Launcher, Control Center, and Settings presentation:** Unified typography, spacing, corner geometry, hover/pressed/selected states, and floating-surface aesthetics.

#### Dock Motion, Live Previews & Window Interaction
- **Smooth dock magnification:** Pointer-driven parabolic zoom powered by frame-consistent `SmoothedAnimation` with stable hit targets, synchronized running-window indicators, zero idle churn, and true disable behavior when turned off (`modules/dock/Dock.qml`, `modules/dock/DockItem.qml`, `modules/dock/Magnification.js`).
- **KDE-native PipeWire live window previews:** Passive hover previews for both single- and multi-window applications alongside click-to-choose multi-window cards, reliable pointer handoff across the icon-to-preview gap, finite dismissal timers with generation guards so previews never stick or trap autohide, internal shell surface exclusion (preventing recursive self-previews), automatic stream cleanup on hide/close, configurable concurrent stream budget with GPU guidance, and honest title/icon fallback when capture is unavailable (`modules/dock/WindowChooserPopup.qml`, `modules/dock/WindowPreviewSurface.qml`, `modules/dock/NativePipeWireStreamHost.qml`, `modules/dock/LivePreviewPolicy.js`).
- **Dock geometry & wheel behavior:** Optional KDE-native minimize icon geometry publisher (`modules/dock/NativeTaskGeometryHost.qml`, `modules/dock/IconGeometry.js`) with safe delegate lifetimes, plus no-op wheel window cycling when fewer than two eligible windows exist.

#### Popups, Launcher & Top Bar Work Area
- **Consistent popup dismissal & focus policy:** Global `PopupService` ownership with Wayland `PopupWindow.grabFocus` for interactive menus and passive non-focus-stealing hover previews; outside clicks, Escape, trigger re-clicks, and switching popups dismiss reliably without fullscreen input blockers (`services/core/PopupService.qml`, `services/core/PopupPolicy.js`, `components/AnchoredPopup.qml`).
- **Bounded Application Launcher:** Replaced fullscreen-scrim modal geometry with a centered, screen-bounded desktop popup (`mask: Region { item: mainContainer }`), reliable search focus, keyboard navigation, Escape and outside-click dismissal, and clean `Window.onActiveChanged` attachment on the `Item`-derived container (`modules/launcher/LauncherWindow.qml`).
- **Predictable Top Bar geometry:** Clear separation between Floating vs. Attached appearance and Reserve Space (`ExclusionMode.Auto`) vs. Overlay (`ExclusionMode.Ignore`) work-area policy across all four screen edges and multiple monitors, with pointer input restricted strictly to the visible bar surface (`modules/bar/Bar.qml`, `modules/bar/BarLayout.js`).
- **No duplicate KDE OSD:** Standalone shell brightness/volume OSD defaults to off in KDE Plasma sessions so native Plasma OSD feedback is not duplicated, while keeping the standalone preference configurable.
- **Clean launched-app environment:** Restores user XDG directories when launching desktop applications from isolated pilot configurations (`services/applications/LaunchEnv.js`).

#### Native In-Shell Quick Interactions & Calendar
- **Network quick panel (`modules/bar/NetworkPopup.qml`, `modules/controlcenter/NetworkPanel.qml`, `services/network/NetworkPolicy.js`):** Active wired/Wi-Fi status, Wi-Fi toggle, available network list with signal strength and deduplication, connect/disconnect, passphrase handling for unknown secured networks, and honest state reporting.
- **Audio quick panel (`modules/controlcenter/AudioDevicePanel.qml`, `modules/bar/AudioPopup.qml`, `services/audio/AudioPolicy.js`):** Output and input device selection, volume sliders, and mute toggles backed by PipeWire/WirePlumber.
- **Independent multi-display brightness (`services/brightness/BrightnessService.qml`, `services/brightness/BrightnessPolicy.js`, `modules/controlcenter/BrightnessControl.qml`):** Per-display D-Bus brightness control and stable delegates so adjusting an internal or external display affects only that display, with honest disabled states for unsupported outputs.
- **Battery & power panel (`modules/bar/BatteryPopup.qml`, `modules/controlcenter/PowerPanel.qml`, `services/battery/PowerPolicy.js`):** Battery percentage, charging/discharging status, power source, reliable remaining-time display, and power profile selector when supported by the system, alongside KDE native `org.kde.LogoutPrompt` confirmation for logout/reboot/shutdown.
- **Integrated Calendar (`modules/bar/CalendarPopup.qml`, `modules/bar/CalendarMath.js`, `modules/bar/ClockModule.qml`):** Clicking the Top Bar clock opens an in-shell month calendar with current-day highlight, month navigation, return-to-today, and locale-sensitive formatting instead of launching System Settings.
- **Control Center navigation & stable geometry (`modules/controlcenter/ControlCenter.qml`, `modules/controlcenter/ControlCenterPopup.qml`):** Inline detail navigation for Network, Audio, Display, and Power with back navigation, stable single-scroller popup height across page transitions, and KDE System Settings reserved as an explicit secondary action.

#### Surface Customization & Redesigned Settings
- **Independent surface customization:** Live-updating Top Bar (height `24–64 px`, background-only opacity `20–100%`, floating offset), Dock (icon size `28–72 px`, background-only opacity `20–100%`, floating offset), and Control Center (layout-level scale `80–130%`, background-only opacity `20–100%`) controls with numeric readouts, persistent config, and independent Reset actions.
- **Redesigned bounded Settings application (`modules/settings/`):** Modular ~`1000 × 720` monitor-bounded desktop window without a fullscreen scrim, persistent left sidebar across **eight canonical categories** (`Appearance`, `Desktop Layout`, `Top Bar`, `Dock` with 4 subpages — `Appearance`, `Behavior`, `Window Previews`, `Stacks`, `Control Center`, `Displays`, `System Tray`, `System`), synonym-aware search with keyboard navigation, contextual live previews, truthful out-of-range slider preservation, and zero write-on-navigation.
- **Layout presets & per-monitor Dock profiles:** Visual miniature previews for `Everyday`, `Classic`, and `Minimal` presets with exact diff preview before explicit Apply; per-monitor Dock overrides (`edge`, `floating`, `iconSize`, `edgeOffset`, `autoHide`, `intellihide`) with clear `Inherited` vs. `Override` states, per-field/full reset, and preservation of temporarily disconnected monitor profiles.
- **Independent monitor assignment including zero Top Bar outputs:** Full-width clickable multi-selection monitor rows on **Displays** with independent Bar and Dock assignment, explicit `All Displays`, Dock's `Last Active` lockout-prevention guard, and backward-compatible explicit `"none"` support allowing Top Bar to run on zero monitors across restarts without touching `Enable Top Bar` or altering legacy `[]` → all behavior.

#### Reliability Foundations Inherited from `ab.0.03v` (AB-003)
- Native KDE `org.kde.LogoutPrompt` confirmation (`SessionService`), async single-flight validated theme loading (`ThemeService` + `FileView`), corrected Freedesktop notification timeout units, KWin event bridge bounded D-Bus budgets / arrival-proven readiness / owner-replacement invalidation (plus `BridgeHost.qml` local file URL resolution fixing `qs:@/` loading), and Arena Installer v0.2 with `.transaction.json` process-crash recovery journaling and lean runtime packaging.

---

### Packaging & Evaluation

This pre-release is published as a **source release** (git tag `ab.0.1` and GitHub source archives). No compiled `.so` binaries are attached or committed. All newly introduced QML, JS, and theme JSON files (160 tracked runtime files in a clean checkout) were verified against Arena Installer's packaging scan (`installer/arena_installer.py`).

```sh
git clone --branch ab.0.1 https://github.com/SnTR370/quickshell-kde.git
cd quickshell-kde
python3 installer/arena_installer.py doctor
./install.sh --dry-run
```

To install per-user (optionally building the local KWin event bridge with `--build-bridge`):

```sh
./install.sh
~/.local/bin/quickshell-kde
```

For full runtime requirements, optional native bridge build steps, and rollback/recovery commands, see [docs/INSTALLATION.md](https://github.com/SnTR370/quickshell-kde/blob/ab.0.1/docs/INSTALLATION.md) and [installer/README.md](https://github.com/SnTR370/quickshell-kde/blob/ab.0.1/installer/README.md).

---

### Validation Evidence

All automated suites ran under the repository's **safe-by-default** configuration (all offscreen, nested-KWin Wayland rig, and live-session opt-in environment variables disabled per `AGENTS.md`):

- **Automated test discovery (`python3 -m unittest discover -s tests`):** **751 discovered tests — 703 passed, 48 runtime opt-in tests skipped, 0 failures, 0 errors.**
- **Control Center module suite (`python3 -m unittest modules/controlcenter/test_controlcenter.py`):** **9 tests — 8 passed, 1 opt-in skipped, 0 failures.**
- **RUSH supervisor suite (`python3 -m unittest discover -s tools/rush/tests`):** **42 passed, 0 failures.**
- **QML lint validation:** **88 QML files passing lint** under both Qt 6 `/usr/lib/qt6/bin/qmllint` and `/usr/bin/qmllint` (exit 0; 0 warnings across `modules/settings/*.qml`).
- **Packaging validation:** `installer/arena_installer.py` source scan verified all 160 tracked runtime files (0 missing QML/JS/theme files; no compiled `.so` binaries tracked in git) and dry-run/isolated staging completed cleanly.
- **Physical desktop acceptance:** Maintainer dual-display acceptance tests passed on Arch Linux / KDE Plasma 6 / KWin Wayland (dual monitors, NVIDIA RTX 3050 Ti laptop) across UX overhaul, polish, native quick interactions, independent brightness, surface customization, Settings overhaul, and Top Bar zero-monitor / Launcher fixes.

---

### Known Limitations & Disclosures

`ab.0.1` is published as a **pre-release**, not a universally certified stable production release:

- **Quickshell / Qt patch-version mismatch in maintainer environment:** Host Quickshell was built against Qt 6.12.0 while running on system Qt 6.12.1 (packaging/environment mismatch outside QS-KDE).
- **PowerProfiles service unavailable in the tested environment:** Power profile controls degrade gracefully when `power-profiles-daemon` / `tuned-ppd` is absent and were not exercised against an active system daemon on that host.
- **Remaining Discord `StatusNotifierItem` warnings:** Flatpak Discord (`xdg-dbus-proxy`) continues to trigger upstream `org.kde.StatusNotifierItem:IconName` D-Bus `Get` error logs; QS-KDE does not query `.iconName` directly and provides generic icon fallbacks.
- **Limited runtime environment coverage:** Live desktop verification covers the maintainer's Arch Linux / KDE Plasma 6 / KWin Wayland dual-display setup; other distributions, GPUs, and desktop configurations are not certified.
- **Skipped opt-in integration tests:** The 48 opt-in offscreen QML, nested `kwin_wayland --virtual` compositor rig, and live-session D-Bus tests (`QS_KDE_OFFSCREEN_TESTS`, `QS_KDE_WAYLAND_RIG_TESTS`, `QS_KDE_LIVE_SESSION_TESTS`) were intentionally skipped during safe-by-default release verification.

---

See [CHANGELOG.md](https://github.com/SnTR370/quickshell-kde/blob/ab.0.1/CHANGELOG.md), [docs/INSTALLATION.md](https://github.com/SnTR370/quickshell-kde/blob/ab.0.1/docs/INSTALLATION.md), and the `ab.0.1` development reports under [`docs/development/`](https://github.com/SnTR370/quickshell-kde/tree/ab.0.1/docs/development) for complete implementation evidence.

**Full Changelog:** https://github.com/SnTR370/quickshell-kde/compare/ab.0.03v...ab.0.1

**We do not break userspace.**
