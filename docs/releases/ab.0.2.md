## QS-KDE ab.0.2 — Daily Experience Update (Alpha-Beta Development Preview)

Your desktop, your layout.

> **Development preview notice:** `ab.0.2` is an `alpha-beta` development preview validated on KDE Plasma 6 / KWin Wayland. It is not a universally certified stable production release.

`ab.0.2` builds directly on daily desktop feedback from `ab.0.1`, adding native keyboard and clipboard integration, a native Notification Center, per-module Top Bar control, a customizable Launcher, consistent glass surface opacity, English & Turkish localization, local-first media selection, uninterrupted slider dragging, and compositor-reconnect resilience.

---

### What's New

- **Native Super (Meta) Launcher Shortcut & Super+V Clipboard History**
  - Opt-in standalone **Super** (press-and-release alone) toggles the Launcher on the active monitor regardless of Top Bar visibility via KDE's native `KGlobalAccel` (`Qt::Key_Meta`), preserving combinations such as `Alt+F1`, `Meta+1..9`, and `Meta+V`.
  - Prior Meta bindings are backed up atomically in session-global XDG state (`~/.local/state/quickshell-kde/`) with file locking and restored on disable, uninstall, or Arena rollback to `ab.0.1`. Registration and teardown avoid triggering the upstream `kglobalacceld 6.8.4` duplicate-action use-after-free bug.
  - Native **Super+V** clipboard history works without Plasma panels or a visible Top Bar by loading KDE's own `libklipper.so.6` (`org.kde.plasma.private.clipboard`) only when `org.kde.klipper` has no D-Bus owner. No duplicate clipboard daemon; clipboard contents are never read or logged.
- **Native Notification Center**
  - Dedicated chronological Notification Center popup reusing QS-KDE's existing notification backend (no competing notification server) with app grouping, unread indicators, individual/group/clear-all dismissal, supported notification actions, expandable cards, scrolling, empty state, and Do Not Disturb.
  - Accessible from an optional Top Bar indicator (with unread badge) and from the Control Center even when the Top Bar indicator is hidden. Session-local bounded history; temporary toast expiration never erases history; notification contents are never logged.
- **Independent Top Bar Module Visibility (12 Modules)**
  - Independently show or hide every Top Bar module (`Application Launcher`, `Workspaces`, `Clock & Calendar`, `Media Player`, `System Tray`, `Network`, `Battery`, `Volume`, `Brightness`, `Notification Center`, `Control Center`, `Power Menu`) in **Settings → Top Bar**.
  - Hidden modules leave zero layout gaps and keep underlying services and Control Center equivalents active.
- **Launcher Experience & Settings Category**
  - New **Settings → Launcher** category supporting **Screen-Centered** and **Dock-Attached** placement (respecting dock orientation, monitor, per-monitor profiles, and margins, with automatic centered fallback), independent scale (`80–130%`), independent background opacity, and Super key settings.
  - Refined spacing, search bar, responsive app grid, 2-line wrapping with tooltips for long names, and theme polish across dark, light, and translucent glass themes.
- **Unified Surface Appearance (Global Opacity & Per-Surface Overrides)**
  - Centralized **Global Surface Opacity** under **Settings → Appearance** with consistent outer glass rendering (eliminating unintended double-layer alpha accumulation) across Top Bar, Dock, Launcher, Control Center, Notification Center, quick popups, Calendar, Media popup, context menus, window previews, tray overflow, notifications, and Shell Settings.
  - Independent per-surface opacity and size overrides plus one-click **Apply to All Surfaces** / **Follow Global**. Existing `ab.0.1` saved opacity and size preferences migrate without silent resets.
- **English & Turkish Localization**
  - Follows the active KDE/Qt system locale by default (`en` / `tr`, English fallback for other locales) with an explicit language selector in **Settings → Appearance**.
  - Covers Launcher, Settings, Top Bar, Notification Center, Control Center, popups, context menus, tooltips, status/error messages, locale-aware date/time formatting, and localized `.desktop` metadata.
- **Local-First Media Source Policy (MPRIS & KDE Connect)**
  - Prefers local MPRIS players, retains the selected local player when paused instead of jumping to a KDE Connect phone player, shares one active source across all media surfaces, gates transport controls by actual MPRIS capabilities, and supports explicit manual selection (`Local` / `Remote` / `Auto`) and optional remote participation.
- **Shared Slider Interaction & Wayland Reconnect Hardening**
  - Fixed pointer grab loss in `components/Slider.qml` so dragging continues smoothly outside slider bounds across audio, brightness, opacity, and scale controls without value jumps or redundant service flooding.
  - Fixed `ClipboardService` and `MprisService` reactive binding loops, guarded shell surfaces and Dock IPC handlers against dangling/placeholder screens during Wayland compositor reconnects, and added explicit UTC offsets to QML log timestamps.

---

### Upgrade & Compatibility

- Existing `ab.0.1` user configuration (`~/.config/quickshell-kde/`) is preserved across upgrades without resetting saved preferences.
- Upgrade graphically using **Arena Manager v0.1.2** (recommended), or roll back cleanly to `ab.0.1` at any time (Arena automatically restores any managed KDE Super shortcut if rolling back to `ab.0.1`).

---

### Known Limitations

- **Quickshell / Qt version mismatch:** Arena Manager continues to surface host Quickshell/Qt patch mismatches transparently rather than hiding warnings or modifying system packages.
- **Super+V availability:** Requires KDE Plasma 6's `org.kde.plasma.private.clipboard` QML module (`plasma-workspace`) on the host; degrades gracefully when absent.
- **Upstream `kglobalacceld 6.8.4`:** QS-KDE avoids triggering the upstream `doRegister("_launch")` use-after-free bug, though the underlying bug remains in `libKGlobalAccelD 6.8.4` until fixed upstream in KDE.
- **Runtime scope:** Verified on Arch Linux with KDE Plasma 6 and KWin Wayland; universal Linux distribution and GPU compatibility is not claimed.

**We do not break userspace.**
