# QS-KDE

**Your desktop, your layout.**

A customizable desktop shell for KDE Plasma 6 and KWin Wayland, built with Quickshell.

[Download](https://github.com/SnTR370/quickshell-kde/releases/tag/ab.0.1) · [Installation](docs/INSTALLATION.md) · [Documentation](#documentation) · [Türkçe](README.tr.md)

## Make it yours

- **Top Bar:** Choose its position, size, transparency and which displays it appears on.
- **Dock:** Smooth magnification, live window previews, intelligent hiding and per-monitor layouts.
- **Launcher:** Find and launch applications without interrupting your workflow.
- **Control Center:** Manage audio, network, brightness and other daily controls directly from the shell.
- **Personalization:** Explore seven built-in themes and organize your desktop through searchable settings.

## Built for KDE

QS-KDE is not a new compositor or a replacement operating system. It uses KWin and the KDE ecosystem while giving you control over your desktop's appearance and interactions.

Installation is per-user, with no root requirement. Autostart is optional. Existing Plasma configuration remains under your control, and the installer supports clean rollback and removal whenever you want to switch back.

## Getting started

The current release, [`ab.0.1`](https://github.com/SnTR370/quickshell-kde/releases/tag/ab.0.1), is a development pre-release tested on Arch Linux with KDE Plasma 6 and KWin Wayland. Other distributions, GPUs and hardware configurations are not certified and may behave differently.

Requires Quickshell 0.3.2+, Qt 6 and Python 3.9+. Releases are distributed as source only; precompiled binaries are not bundled, and the optional native KWin event bridge must be built locally if you choose to enable it.

Clone the release tag, check your environment and preview the installation plan before making any changes:

```sh
git clone --branch ab.0.1 https://github.com/SnTR370/quickshell-kde.git
cd quickshell-kde
python3 installer/arena_installer.py doctor
./install.sh --dry-run
```

Follow the [installation guide](docs/INSTALLATION.md) for installation steps, [Arena Installer](installer/README.md) usage and optional [KWin event bridge](services/kwin/bridge/README.md) setup.

## Documentation

- [Installation](docs/INSTALLATION.md)
- [Configuration](docs/CONFIGURATION.md)
- [Module reference](docs/MODULES.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Release notes and known limitations](docs/releases/ab.0.1.md) ([Changelog](CHANGELOG.md))
- [Contributing](CONTRIBUTING.md)
- [Report an issue](https://github.com/SnTR370/quickshell-kde/issues)

Maintained by [Sena](https://github.com/SnTR370). Licensed under [MIT](LICENSE) ([attribution](ATTRIBUTION.md)).
