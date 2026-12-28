## ab.0.2 — Daily Experience Update (Alpha-Beta Development Preview)

Your desktop, your layout.

> **Development preview notice:** `ab.0.2` is an `alpha-beta` development preview built on top of `ab.0.1` and validated on KDE Plasma 6 / KWin Wayland. It is not a universally certified stable production release.

`ab.0.2` focuses on daily usability refinements reported directly from everyday desktop use: native keyboard & clipboard integration, per-module Top Bar control, a customizable and polished Launcher, unified surface opacity, English & Turkish localization, deterministic local-first media selection, reliable slider dragging, and safer Arena Manager dry-run previews.

---

### What's New

- **Native Super (Meta) Launcher Shortcut & Super+V Clipboard History**
  - Opt-in standalone **Super** (press-and-release alone) toggles the Launcher on the active monitor regardless of Top Bar visibility via KDE's native `KGlobalAccel` (`Qt::Key_Meta`), preserving combinations such as `Meta+1..9` and `Meta+V`. Conflicting prior Meta bindings are backed up and cleanly restored when disabled.
  - Native **Super+V** clipboard history restored without requiring Plasma panels or a visible Top Bar by lazily loading KDE's own `libklipper.so.6` (`org.kde.plasma.private.clipboard`) only when `org.kde.klipper` has no D-Bus owner. No duplicate clipboard daemon; clipboard contents are never read or logged.
- **Independent Top Bar Module Visibility**
  - Show or hide every Top Bar module independently (`Application Launcher`, `Workspaces`, `Clock & Calendar`, `Media Player`, `System Tray`, `Network`, `Battery`, `Volume`, `Brightness`, `Control Center`, `Power Menu`) in **Settings → Top Bar → Top Bar Modules**.
  - Hidden modules leave zero empty layout gaps and never disable underlying system services or Control Center equivalents.
- **Launcher Experience & Settings Category**
  - New **Settings → Launcher** category with **Screen-Centered** and **Dock-Attached** placement (respecting dock edge, monitor, per-monitor profiles, and margins, with automatic screen-centered fallback when the dock is unavailable), independent scale (`80–130%`), independent background opacity, and Super key integration.
  - Visual polish across dark, light, and translucent glass themes: refined spacing, search field, even responsive app grid, 2-line wrapping with tooltips for long app names, and cleaner category/session footer alignment.
- **Unified Surface Appearance (Global Opacity)**
  - New **Global Surface Opacity** control under **Settings → Appearance** affecting Top Bar, Dock, Launcher, Control Center, popups, Calendar, Media popup, context menus, Dock previews, OSD, notifications, tooltips, and Shell Settings.
  - Independent per-surface overrides with one-click **Apply to All Surfaces** reset and **Follow Global** controls, plus independent Shell Settings scale. Existing `ab.0.1` saved opacity and size preferences migrate without silent resets.
- **English & Turkish Localization Foundation**
  - Respects the active KDE/Qt system locale by default (`en` / `tr`, English fallback for other locales) with an explicit language override in **Settings → Appearance**.
  - Translates Launcher, Settings, Top Bar, module popups, Control Center, context menus, tooltips, and status messages, reads localized `.desktop` metadata (`Name`, `GenericName`, `Comment`, `Keywords`), and formats dates/times using the active locale.
- **Local-First Media Source Policy (MPRIS & KDE Connect)**
  - Prefers local MPRIS players by default and retains the selected local player when playback pauses instead of jumping unexpectedly to a remote KDE Connect phone player.
  - Shared selected source across Top Bar, Media popup, and Control Center, with explicit source selector chips (`Local` / `Remote` / `Auto`) and an optional setting to let remote players participate automatically.
- **Shared Slider Interaction Fix**
  - Fixed pointer grab loss in `components/Slider.qml` (`preventStealing: true`, drag-state isolation from async PipeWire/Brightness echoes, proper release/cancellation handling, clamping, deduplicated updates, and keyboard/wheel support) so dragging continues smoothly even when the cursor moves outside slider bounds.
- **Arena Manager v0.1.2 Safety & Discovery Improvements**
  - **Preview Plan (Dry-Run)** is now strictly read-only (`Close` only — never mutates installation state, stops the shell, or enables autostart).
  - Decoupled channel-aware shell discovery ensures `ab.0.2` (`alpha-beta` development preview) is discovered as the recommended upgrade over `ab.0.1` regardless of GitHub's `prerelease` checkbox or whether Arena Manager is the repository's GitHub Latest release, while honestly distinguishing Development Preview from future Stable releases.

---

### Known Limitations

- **Quickshell / Qt version mismatch warning:** Arena Manager continues to surface host Quickshell/Qt patch mismatches transparently rather than hiding warnings or modifying system packages.
- **Localization engine:** Quickshell 0.3.2 does not load Qt `.qm` translators automatically; QS-KDE uses a centralized JS/QML catalog (`services/i18n/`) with `Qt.locale()` formatting and localized `.desktop` parsing.
- **Super+V availability:** Requires KDE Plasma 6's `org.kde.plasma.private.clipboard` QML module (`plasma-workspace`) on the host system; degrades gracefully if absent.
- **Runtime scope:** Tested on Arch Linux / KDE Plasma 6 / KWin Wayland; other distributions and GPUs are not universally certified.

**We do not break userspace.**
