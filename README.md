<p align="center">
  <img src="docs/assets/wordmark.svg" alt="quickshell-kde — Your desktop, your layout." width="100%">
</p>

# quickshell-kde

**A composable desktop shell for KDE Plasma 6 on KWin Wayland, built with Quickshell (Qt 6 / QML).** Keep KDE as your desktop environment; make the bar, dock, launcher, quick settings and other desktop surfaces your own.

[English](README.md) · [Türkçe](README.tr.md) · [Candidate notes](docs/releases/a.b-0.03v.md) · [Latest published tag (`a.b-0.02v`)](https://github.com/SnTR370/quickshell-kde/releases/tag/a.b-0.02v) · [Documentation](#documentation) · [Report an issue](https://github.com/SnTR370/quickshell-kde/issues)

[![Candidate: a.b-0.03v](https://img.shields.io/badge/candidate-a.b--0.03v-287da8)](docs/releases/a.b-0.03v.md)
[![Channel: alpha/beta](https://img.shields.io/badge/channel-alpha%2Fbeta-d97706)](CHANGELOG.md)
[![Validation: safe-by-default](https://img.shields.io/badge/validation-safe--by--default-16835d)](#release-evidence)
[![License: MIT](https://img.shields.io/badge/license-MIT-64748b)](LICENSE)

> [!IMPORTANT]
> **Third unified development pre-release candidate — `a.b-0.03v` (24 December 2026, pending human runtime validation).** This candidate is not yet tagged, published, or certified for daily-driver use. Evaluate it in a controlled KDE Wayland session without altering your existing Plasma setup.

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

Clone a published tag (latest published tag: `a.b-0.02v`) or evaluate the local `a.b-0.03v` integration candidate checkout:

```sh
# From a checked-out candidate or published tag directory:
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

The `a.b-0.03v` integration candidate (`integration/ab-003`) builds on `a.b-0.02v` (`62758983`) with service regression fixes (notification timeout units, reactive multi-display brightness), native UI safety (KDE `org.kde.LogoutPrompt` confirmation, async `FileView` theme loading with `Qt.color()` validation and post-apply persistence), KWin bridge reliability (bounded strictly positive D-Bus budgets, consumer-confirmed snapshot readiness, KWin owner-replacement invalidation, cleanup ownership), and Arena Installer v0.2 with process-crash recovery.

| Candidate validation scope (`integration/ab-003`, runtime opt-ins disabled) | Result |
| --- | ---: |
| Complete safe-by-default discovery (`python3 -m unittest discover -s tests`) | 595 passed, 43 gated skips, 0 failed |
| Rush supervisor suite (`python3 -m unittest discover -s tools/rush/tests`) | 42 passed, 0 failed |
| `qmllint` (Qt 6.12.1 + syntax) on `shell.qml` and all changed QML files | Clean (0 syntax errors repo-wide) |
| Fresh native bridge Release build (`services/kwin/bridge/`, gitignored) | Compiled/linked, Qt 6.12 ABI & protocol-2 verified |

This is a recorded local **safe-by-default** validation run (all offscreen, nested-KWin Wayland rig, and live-session opt-ins disabled), **not** a CI badge, runtime plugin-load proof, or daily-driver certification. For earlier `a.b-0.02v` and `a.b-0.01v` baselines, see [CHANGELOG.md](CHANGELOG.md).

- **Safe-by-default tests & Colosseum** — default `unittest` discovery runs only static contracts, deterministic fixtures, pure JS tests, `qmllint`, and mocks; runtime suites require explicit `QS_KDE_OFFSCREEN_TESTS=1`, `QS_KDE_WAYLAND_RIG_TESTS=1`, or `QS_KDE_LIVE_SESSION_TESTS=1` with restricted private D-Bus configs (`AGENTS.md`, [isolation report](docs/development/COLOSSEUM_TEST_ISOLATION_WAVE2.md)). Isolation helpers alone do not constitute a security sandbox.
- **Arena** — versioned installation, updates, rollback, `repair`, `deactivate`, `activate`, `prune`, `doctor`, and ownership-aware uninstallation. See the [installer guide](installer/README.md).

### What remains unverified

Offscreen QML probes, runtime loading of the rebuilt KWin event bridge plugin, nested `kwin_wayland --virtual` rigs, and live-session D-Bus checks were **not** executed during `a.b-0.03v` integration and remain pending human authorization and controlled desktop validation. Live KDE `org.kde.LogoutPrompt` confirmation/cancellation, async `FileView` / `Qt.color()` theme loading, multi-display `ScreenBrightness` reactivity, notification badge timing, physical multi-monitor behavior, fractional scaling, compositor restart recovery, suspend/resume, and daily-driver stability require real-hardware acceptance. Native PipeWire live window previews (`feat/dock-preview-productization-ab002`) and the installed-runtime harness (`test/installed-runtime-ab002`) are explicitly excluded from `a.b-0.03v`. CI and real screenshots remain outstanding.

[Candidate release notes](docs/releases/a.b-0.03v.md) · [Integration report](docs/development/AB003_FINAL_INTEGRATION_REPORT.md) · [Changelog](CHANGELOG.md)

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
