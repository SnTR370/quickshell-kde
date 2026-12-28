<p align="center">
  <img src="docs/assets/wordmark.svg" alt="quickshell-kde — Your desktop, your layout." width="100%">
</p>

# quickshell-kde

**A composable desktop shell for KDE Plasma 6 on KWin Wayland, built with Quickshell (Qt 6 / QML).** Keep KDE as your desktop environment; make the bar, dock, launcher, quick settings and other desktop surfaces your own.

[English](README.md) · [Türkçe](README.tr.md) · [Release (`ab.0.1`)](https://github.com/SnTR370/quickshell-kde/releases/tag/ab.0.1) · [Release notes](docs/releases/ab.0.1.md) · [Documentation](#documentation) · [Report an issue](https://github.com/SnTR370/quickshell-kde/issues)

[![Pre-release: ab.0.1](https://img.shields.io/badge/pre--release-ab.0.1-287da8)](https://github.com/SnTR370/quickshell-kde/releases/tag/ab.0.1)
[![Channel: alpha/beta](https://img.shields.io/badge/channel-alpha%2Fbeta-d97706)](CHANGELOG.md)
[![Validation: safe-by-default](https://img.shields.io/badge/validation-safe--by--default-16835d)](#release-evidence)
[![License: MIT](https://img.shields.io/badge/license-MIT-64748b)](LICENSE)

> [!IMPORTANT]
> **Development pre-release — `ab.0.1` (28 December 2026).** Published as a pre-release, **not a universally certified stable production release**. Dual-display acceptance testing passed on the maintainer's Arch Linux / KDE Plasma 6 / KWin Wayland system; evaluate it in a controlled KDE Wayland session without altering your existing Plasma setup.

## Your desktop, your layout.

quickshell-kde is built for people who want a customizable shell without leaving the KDE ecosystem. It is not a new compositor or a replacement for the entire desktop environment. Quickshell handles presentation, composition and configuration; KDE and Qt provide native platform behavior wherever supported.

| Design principle | What it means |
| --- | --- |
| **KDE-native** | Integrate with KWin window identities, virtual desktops, Plasma services and system settings instead of depending on another compositor. |
| **Composable** | Arrange surfaces, edges, modules, monitors and themes around your own workflow. |
| **Userspace-first** | No root-required installer, no automatic package installation, no silent autostart. Keep ownership and recovery explicit. |
| **Evidence over claims** | Distinguish implemented features, isolated regression evidence and real-hardware verification. Never fake an unsupported compositor capability. |

**We do not break userspace.** This is a development constraint and a safety goal, not a promise that experimental software cannot have bugs.

## What you can build

| Surface | Capabilities in the unified source tree |
| --- | --- |
| **Bar** | Floating or attached, Reserve Space or Overlay policy, four-edge placement, customizable height & glass opacity, integrated Calendar, Network/Audio/Battery/Brightness quick popups, workspaces, tray, and independent output assignment (including zero outputs). |
| **Dock** | Smooth `SmoothedAnimation` magnification, KDE-native PipeWire live window previews, Auto-hide / Intellihide, customizable icon size & glass opacity, per-monitor profiles, running indicators, drag reordering, folder/app stacks, keyboard navigation, and Meta+1..9 shortcuts. |
| **Launcher** | Screen-bounded desktop popup with fast desktop application search, categories, keyboard navigation, and clean outside-click/Escape dismissal. |
| **Control Center** | In-shell quick settings for Network, Audio devices/volume, independent multi-display Brightness, Battery/Power profiles, Media, and KDE-confirmed session actions, with customizable layout scale & glass opacity. |
| **Popups & OSD** | Wayland `grabFocus` anchored flyouts, passive hover previews, and Plasma-native OSD by default (optional standalone OSD preference). |
| **Settings & themes** | Redesigned bounded Settings app with eight canonical categories and synonym search, `Aether Glass` / `Aether Light` + five built-in themes, KWin blur, Reduced Motion, and `Everyday` / `Classic` / `Minimal` layout presets. |
| **Notifications** | Optional standalone notification server; disabled by default in KDE Plasma to avoid competing with Plasma notifications. |

KWin integration is centered on `KWinService` and `WindowService`. An optional compiled event bridge (protocol 2) supplements snapshot-based reconciliation and enables event-driven activation polling; the source release does not ship compiled `.so` binaries (`libkwineventbridgeplugin.so` and `libkwineventbridge.so` must be built locally together from `services/kwin/bridge/`).

For the detailed configuration schema, see [Configuration](docs/CONFIGURATION.md) and [Module reference](docs/MODULES.md). Feature-specific test sources are in [`tests/`](tests/).

### Visual showcase

Real desktop screenshots are not included yet. The banner above is project branding, not a screenshot or a representation of working UI. See the [maintainer's capture checklist](docs/MAINTAINER.md) for the planned real-desktop showcase.

## Get started

Target: Linux, KDE Plasma 6 / KWin Wayland, Quickshell **0.3.2+**, Qt 6 and Python 3.9+. The repository documents Arch Linux as its reference environment; other distributions are not certified by this release. See [runtime requirements](docs/INSTALLATION.md).

Clone the published pre-release tag (`ab.0.1`):

```sh
git clone --branch ab.0.1 https://github.com/SnTR370/quickshell-kde.git
cd quickshell-kde
python3 installer/arena_installer.py doctor
python3 installer/arena_installer.py install . --dry-run
# or, for the common path (refuses root, never uses sudo):
./install.sh --dry-run
```

Review the source, dependencies and dry-run plan before proceeding. If you want the optional native KWin event bridge (required for event-driven activation polling and Intellihide), build it before installing (see [bridge build guide](services/kwin/bridge/README.md)) or use `./install.sh --build-bridge`. In a controlled KDE session or VM, install and launch only if you accept the experimental status:

```sh
./install.sh
~/.local/bin/quickshell-kde
```

The shell performs real desktop-session actions when launched; it is **not** itself a security sandbox. Keep your existing Plasma setup available. See [Arena Installer](installer/README.md) for update, rollback, `repair`, `deactivate`, `activate`, `prune`, diagnostics, and uninstall details. Arena Installer v0.2 uses versioned per-user releases, `.transaction.json` process-crash recovery journaling, an atomic activation pointer, scoped launcher termination (`~/.local/bin/quickshell-kde kill`), and ownership checks; autostart is opt-in. Process-crash recovery is verified, while power-loss durability is not claimed.

## Release evidence

The `ab.0.1` pre-release builds on the `ab.0.03v` (`1034b5a`) AB-003 reliability foundation and delivers the full product experience overhaul: modern translucent glass themes (`Aether Glass`, `Aether Light`, `Breeze Light`), smooth `SmoothedAnimation` dock magnification, KDE-native PipeWire live window previews, Wayland `grabFocus` popup dismissal and bounded Launcher, native in-shell quick settings (Network, Audio, independent multi-display Brightness, Battery/Power, integrated Calendar), independent Top Bar/Dock/Control Center customization, and the redesigned 8-category Settings application with search, layout presets, per-monitor Dock profiles, and independent monitor assignment (including zero Top Bar outputs via `"none"`).

| Verified release scope (`ab.0.1`, runtime opt-ins disabled) | Result |
| --- | ---: |
| Complete safe-by-default discovery (`python3 -m unittest discover -s tests`) | 751 discovered: 703 passed, 48 skipped, 0 failed |
| Control Center module suite (`modules/controlcenter/test_controlcenter.py`) | 9 discovered: 8 passed, 1 skipped, 0 failed |
| RUSH supervisor suite (`python3 -m unittest discover -s tools/rush/tests`) | 42 passed, 0 failed |
| QML lint validation (`qmllint`, Qt 6 & Qt 5) | 88 QML files passing lint (exit 0) |
| Arena Installer packaging scan (`installer/arena_installer.py`) | 160 tracked runtime files verified, 0 missing QML/JS/theme assets |
| Maintainer dual-display desktop acceptance | Passed on Arch Linux / KDE Plasma 6 / KWin Wayland |

This is a recorded local **safe-by-default** validation run (all offscreen, nested-KWin Wayland rig, and live-session opt-ins disabled) plus maintainer dual-display pilot acceptance — **not** a CI badge or a universally certified stable production release. For earlier `ab.0.03v`, `a.b-0.02v`, and `a.b-0.01v` baselines, see [CHANGELOG.md](CHANGELOG.md).

- **Safe-by-default tests & Colosseum** — default `unittest` discovery runs only static contracts, deterministic fixtures, pure JS tests, `qmllint`, and mocks; runtime suites require explicit `QS_KDE_OFFSCREEN_TESTS=1`, `QS_KDE_WAYLAND_RIG_TESTS=1`, or `QS_KDE_LIVE_SESSION_TESTS=1` with restricted private D-Bus configs (`AGENTS.md`, [isolation report](docs/development/COLOSSEUM_TEST_ISOLATION_WAVE2.md)). Isolation helpers alone do not constitute a security sandbox.
- **Arena** — versioned installation, updates, rollback, `repair`, `deactivate`, `activate`, `prune`, `doctor`, and ownership-aware uninstallation. See the [installer guide](installer/README.md).

### Maintainer runtime observations

Verified during physical dual-display desktop acceptance testing on Arch Linux / KDE Plasma 6 / KWin Wayland:

- Modern glass themes (`Aether Glass`, `Aether Light`) and surface customization (Top Bar, Dock, Control Center size/scale and background-only opacity) apply live and persist across restarts.
- Smooth dock magnification, live PipeWire window previews with reliable dismissal, and autohide/intellihide/fixed dock modes work as expected.
- Top Bar work-area reservation vs. overlay mode, bounded Launcher dismissal, and Wayland popup focus behave consistently across both displays.
- Native in-shell Network, Audio, independent multi-display Brightness, Battery, and Calendar quick interactions work inside QS-KDE without duplicate KDE OSDs.
- Redesigned 8-category Settings, synonym search, layout presets, per-monitor Dock profiles, and independent Bar/Dock monitor assignment (including zero Top Bar outputs persisting across restart) passed acceptance.

### Known limitations & what remains unverified

`ab.0.1` is published as a **pre-release**, not a universally certified stable production release. Known limitations disclosed with this release:

- Host Quickshell in the maintainer environment reports a Qt patch-version mismatch (built against Qt 6.12.0, running on Qt 6.12.1).
- The `PowerProfiles` service was unavailable in the tested environment (power profile selection degrades gracefully when unsupported).
- Upstream Flatpak Discord `StatusNotifierItem` (`IconName` via `xdg-dbus-proxy`) warnings remain outside QS-KDE.
- Runtime coverage is limited to the maintainer's tested Arch Linux / KDE Plasma 6 / KWin Wayland dual-display setup; other distributions and hardware setups are not certified.
- The 48 opt-in automated runtime integration tests (`QS_KDE_OFFSCREEN_TESTS=1`, `QS_KDE_WAYLAND_RIG_TESTS=1`, `QS_KDE_LIVE_SESSION_TESTS=1`) were not executed during release verification; automated CI and real desktop screenshots remain pending.

[Release notes](docs/releases/ab.0.1.md) · [Settings report](docs/development/AB01_SETTINGS_EXPERIENCE_REPORT.md) · [Quick Interactions report](docs/development/AB01_NATIVE_QUICK_INTERACTIONS_REPORT.md) · [Changelog](CHANGELOG.md)

## Architecture

```text
Presentation       Bar / Dock / Launcher / Control Center / Settings / OSD
                   ↓ QML bindings and signals
Composition        Components / ModuleRegistry / configuration / theme
                   ↓ service contracts
Integration        KWinService / WindowService / audio / power / media / tray
                   ↓ native interfaces
Platform           KDE Plasma 6 / KWin Wayland / D-Bus / Qt / system services
```

Keep compositor-specific actions behind service adapters. Prefer native capabilities and explicit fallbacks instead of simulating unavailable platform features.

## Documentation

| Start here | Go deeper |
| --- | --- |
| [Installation and requirements](docs/INSTALLATION.md) | [Architecture](docs/ARCHITECTURE.md) |
| [Arena Installer](installer/README.md) | [KWin integration](docs/KWIN_INTEGRATION.md) |
| [Configuration](docs/CONFIGURATION.md) | [Optional KWin event bridge](services/kwin/bridge/README.md) |
| [Module reference](docs/MODULES.md) | [UX specification](docs/UX_SPEC_V1.md) |
| [Changelog](CHANGELOG.md) | [Development workflow](DEVELOPMENT.md) |
| [Contributing](CONTRIBUTING.md) | [Maintainer guide](docs/MAINTAINER.md) |

The [release-tag README](https://github.com/SnTR370/quickshell-kde/blob/a.b-0.01v/README.md) preserves the earlier detailed subsystem verification table, architecture and dated ecosystem comparison. For current implementation, read `main`; for reproducible release evidence, use the published tag and changelog.

## Contributing

Keep changes scoped, preserve user data, prefer native APIs, and report exact test results and limitations. Use separate branches and isolated runtime tests; do not run a full compositor rig against a developer's active session. See [CONTRIBUTING.md](CONTRIBUTING.md), [development guide](DEVELOPMENT.md) and [feature protocol](docs/development/RUSH_PROTOCOL.md).

Created and maintained by [Sena](https://github.com/SnTR370). Licensed under [MIT](LICENSE); upstream credits and licensing details are in [ATTRIBUTION.md](ATTRIBUTION.md).

---

<p align="center"><strong>Your desktop, your layout.</strong><br>We do not break userspace.</p>
