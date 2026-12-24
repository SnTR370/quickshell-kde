<p align="center">
  <img src="docs/assets/wordmark.svg" alt="quickshell-kde — Your desktop, your layout." width="100%">
</p>

# quickshell-kde

**A composable desktop shell for KDE Plasma 6 on KWin Wayland, built with Quickshell (Qt 6 / QML).** Keep KDE as your desktop environment; make the bar, dock, launcher, quick settings and other desktop surfaces your own.

[English](README.md) · [Türkçe](README.tr.md) · [Release](https://github.com/SnTR370/quickshell-kde/releases/tag/a.b-0.02v) · [Documentation](#documentation) · [Report an issue](https://github.com/SnTR370/quickshell-kde/issues)

[![Release: a.b-0.02v](https://img.shields.io/badge/release-a.b--0.02v-287da8)](https://github.com/SnTR370/quickshell-kde/releases/tag/a.b-0.02v)
[![Channel: alpha/beta](https://img.shields.io/badge/channel-alpha%2Fbeta-d97706)](CHANGELOG.md)
[![Validation: static allowlist](https://img.shields.io/badge/validation-static%20allowlist-16835d)](#release-evidence)
[![License: MIT](https://img.shields.io/badge/license-MIT-64748b)](LICENSE)

> [!IMPORTANT]
> **Second unified development pre-release — `a.b-0.02v` (7 December 2026).** This is an experimental pre-release, not a certified daily-driver replacement. Evaluate it in a disposable KDE Wayland session or virtual machine first.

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
| **Bar** | Floating or attached, four-edge placement, configurable module slots, workspace controls, tray and overflow. |
| **Dock** | Auto-hide / Intellihide, icon magnification, running indicators, drag reordering, stacks, keyboard navigation and per-window actions. |
| **Launcher** | Search indexed desktop applications with a Spotlight-style interface. |
| **Control Center** | Quick access to audio, brightness, media and session controls using native services. |
| **Popups & OSD** | Anchored flyouts, contextual window selection and on-screen feedback. |
| **Settings & themes** | Configurable surfaces and monitor choices, JSON themes, Everyday / Classic / Minimal layout presets. |
| **Notifications** | Optional notification server; disabled by default to avoid competing with Plasma. |

KWin integration is centered on `KWinService` and `WindowService`. An optional compiled event bridge (protocol 2) supplements snapshot-based reconciliation and enables event-driven activation polling; the source release does not ship compiled `.so` binaries (`libkwineventbridgeplugin.so` and `libkwineventbridge.so` must be built locally together from `services/kwin/bridge/`).

For the detailed configuration schema, see [Configuration](docs/CONFIGURATION.md) and [Module reference](docs/MODULES.md). Feature-specific test sources are in [`tests/`](tests/).

### Visual showcase

Real desktop screenshots are not included yet. The banner above is project branding, not a screenshot or a representation of working UI. See the [maintainer's capture checklist](docs/MAINTAINER.md) for the planned real-desktop showcase.

## Get started

Target: Linux, KDE Plasma 6 / KWin Wayland, Quickshell **0.3.2+**, Qt 6 and Python 3.9+. The repository documents Arch Linux as its reference environment; other distributions are not certified by this release. See [runtime requirements](docs/INSTALLATION.md).

Clone the published tag rather than relying on a moving development branch:

```sh
git clone --branch a.b-0.02v https://github.com/SnTR370/quickshell-kde.git
cd quickshell-kde
python3 installer/arena_installer.py doctor
python3 installer/arena_installer.py install . --version a.b-0.02v --dry-run
# or, for the common path (refuses root, never uses sudo):
./install.sh --dry-run
```

Review the source, dependencies and dry-run plan before proceeding. If you want the optional native KWin event bridge (required for event-driven activation polling and Intellihide), build it before installing (see [bridge build guide](services/kwin/bridge/README.md)). In a disposable KDE session or VM, install and launch only if you accept the experimental status:

```sh
python3 installer/arena_installer.py install . --version a.b-0.02v
~/.local/bin/quickshell-kde
```

The shell performs real desktop-session actions when launched; it is **not** itself a security sandbox. Keep your existing Plasma setup available. See [Arena Installer](installer/README.md) for update, rollback, diagnostics, uninstall and recovery details. The installer uses versioned per-user releases, an atomic activation pointer and ownership checks; autostart is opt-in. The activation/manifest crash window is not fully journaled.

## Release evidence

The `a.b-0.02v` integration (`integration/ab-002`, verified through commit `4c00252`) combines Wave 1 (dock fixed-mode input and rounded-corner blur fixes, top bar unified surface/layout, tooltip popup sizing, and safe-by-default test discovery) with Wave 2 (arrival-proven event-driven KWin activation polling, protocol-2 bridge gating, sequence reset, and capability invalidation).

| Integration verification scope (static allowlist, runtime opt-ins unset) | Result |
| --- | ---: |
| Wave 1 allowlist (`d3c743d`: safety/isolation, dock fixed-input, topbar, tooltip, runtime_ux, dock_blitz/opacity, rush) | 154 OK, 18 gated skips |
| Wave 2 allowlist (`4c00252`: safety/isolation, bridge reliability/records/intellihide, fallback/rigs, monitor profiles/runtime_ux, dock_blitz/meta_shortcuts) | 199 OK, 22 gated skips |
| `qmllint` on `WindowService.qml` and `KWinService.qml` | Clean |
| Local native bridge build check (`services/kwin/bridge/`, gitignored) | Protocol-2 UTF-16LE token verified |

This is a recorded local **static-only** validation run (all offscreen, nested-KWin Wayland rig, and live-session opt-ins unset), **not** a CI badge or a runtime E2E pass claim. For the earlier `a.b-0.01v` Bubblewrap sandbox baseline (77/77 selected tests on `5947395`), see [CHANGELOG.md](CHANGELOG.md).

- **Safe-by-default tests & Colosseum** — default `unittest` discovery runs only static contracts, deterministic fixtures, pure JS tests, `qmllint`, and mocks; runtime suites require explicit `QS_KDE_OFFSCREEN_TESTS=1`, `QS_KDE_WAYLAND_RIG_TESTS=1`, or `QS_KDE_LIVE_SESSION_TESTS=1` with restricted private D-Bus configs (`AGENTS.md`, [isolation report](docs/development/COLOSSEUM_TEST_ISOLATION_WAVE2.md)). Isolation helpers alone do not constitute a security sandbox.
- **Arena** — versioned installation, updates, rollback, `doctor` and ownership-aware uninstallation. See the [installer guide](installer/README.md).

### What remains unverified

Offscreen QML probes, nested `kwin_wayland --virtual` rigs (including bridge integration, call-frequency measurements, and dock fixed-input E2E), live-session D-Bus checks, and `Properties.Set current` desktop switching were **not** re-run on the unified `a.b-0.02v` tree and remain deferred. Physical multi-monitor behavior, fractional scaling across hardware, floating-dock rounded-corner blur rendering, compositor restart recovery, native pointer/menu grabs, and daily-driver stability still need live hardware validation. An unconfirmed user report of single-click double app launch remains open. Native PipeWire live window previews (`feat/dock-native-live-preview`) are not included in `a.b-0.02v`; the window chooser uses titles and icons. CI and real screenshots remain outstanding.

[Release notes and known limitations](CHANGELOG.md) · [Published release](https://github.com/SnTR370/quickshell-kde/releases/tag/a.b-0.02v)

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
