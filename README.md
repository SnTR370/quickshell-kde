<div align="center">

# QS-KDE

### Your desktop, your layout.

A customizable desktop shell for KDE Plasma 6 on KWin Wayland, built with Quickshell.

[**Download Arena Manager (AppImage)**](https://github.com/SnTR370/quickshell-kde/releases/tag/arena-manager-v0.1.2) · [Shell Release `ab.0.2`](https://github.com/SnTR370/quickshell-kde/releases/tag/ab.0.2) · [Showcase](docs/assets/showcase/README.md) · [Installation](#getting-started) · [Documentation](#documentation) · [Türkçe](README.tr.md)

<img src="docs/assets/showcase/desktop.webp" alt="QS-KDE desktop with a translucent floating top bar and a centered dock" width="100%">

<sub>Actual QS-KDE runtime capture · ab.0.1 development pre-release</sub>

</div>

## Make it yours

Set up a desktop that fits how you work, instead of adapting to a fixed panel layout.

| **7 built-in themes** | **3 layout presets** | **Per-display layouts** |
| :---: | :---: | :---: |
| Light, dark and translucent glass | Everyday · Classic · Minimal | Independent bar and dock assignment |

<img src="docs/assets/showcase/settings.webp" alt="QS-KDE searchable settings with seven selectable theme previews" width="100%">

Adjust the size and background opacity of your Top Bar, Dock and Control Center, and choose the placement and visibility of the Top Bar and Dock. Settings persist across restarts. Create per-monitor dock profiles, choose a reserved or overlay work area, and disable the Top Bar on any or all displays.

## A desktop made for daily use

### Dock & window management

<table>
<tr>
<td width="53%"><img src="docs/assets/showcase/dock-preview.webp" alt="Live Dolphin window preview above the dock"></td>
<td width="47%"><img src="docs/assets/showcase/dock-context.webp" alt="Dock context menu with window actions"></td>
</tr>
</table>

Smooth magnification, intelligent hiding, live window previews when capture is available, multi-window selection, and window actions. Keep the dock on the displays where you need it.

### Application launcher

<table>
<tr>
<td width="50%"><img src="docs/assets/showcase/launcher-dark.webp" alt="Application launcher with a dark theme"></td>
<td width="50%"><img src="docs/assets/showcase/launcher-light.webp" alt="Application launcher with a light theme"></td>
</tr>
</table>

A bounded launcher with application categories, search, keyboard navigation and pinning. Open an application and return to your desktop without a fullscreen overlay.

### Control Center & quick settings

<table>
<tr>
<td align="center"><img src="docs/assets/showcase/control-center.webp" alt="Dark Control Center with audio, dual-display brightness and media controls" width="300"></td>
<td align="center"><img src="docs/assets/showcase/control-center-light.webp" alt="Light glass Control Center with the same quick controls" width="300"></td>
</tr>
</table>

Access network, audio devices, battery, independent display brightness and media controls without opening a separate settings application. The Top Bar also provides an integrated calendar and direct quick panels. Power profiles and other hardware-dependent controls are shown when available.

[See the light desktop, calendar, network panel and audio device selector →](docs/assets/showcase/README.md)

## Built for KDE, designed for you

QS-KDE is a desktop shell, not another operating system or compositor. KWin and KDE provide window management and system capabilities; Quickshell provides the visual layer, interactions and customization.

The goal is a modern desktop that feels like your own, without rebuilding system services that already work. QS-KDE runs per-user, with optional autostart, and keeps your existing Plasma configuration under your control. The Arena installer supports rollback and removal.

## Getting started

### Install with Arena Manager (Recommended)

Download [**Arena Manager v0.1.2**](https://github.com/SnTR370/quickshell-kde/releases/tag/arena-manager-v0.1.2) ([`QS-KDE-Arena-Manager-0.1.2-x86_64.AppImage`](https://github.com/SnTR370/quickshell-kde/releases/download/arena-manager-v0.1.2/QS-KDE-Arena-Manager-0.1.2-x86_64.AppImage) and [`.sha256`](https://github.com/SnTR370/quickshell-kde/releases/download/arena-manager-v0.1.2/QS-KDE-Arena-Manager-0.1.2-x86_64.AppImage.sha256)) to install, update, roll back, repair, or uninstall official QS-KDE releases graphically without cloning the repository:

```sh
sha256sum -c QS-KDE-Arena-Manager-0.1.2-x86_64.AppImage.sha256
chmod +x QS-KDE-Arena-Manager-0.1.2-x86_64.AppImage
./QS-KDE-Arena-Manager-0.1.2-x86_64.AppImage
```

- **Supported scope:** `x86_64` Linux (`glibc >= 2.35`), verified on Arch Linux with KDE Plasma 6 and KWin Wayland. Universal Linux distribution compatibility is not claimed.
- **Desktop shell requirements:** Quickshell 0.3.2+, Qt 6, Python 3.9+, KDE Plasma 6 and KWin Wayland. The recommended shell development preview is [`ab.0.2`](https://github.com/SnTR370/quickshell-kde/releases/tag/ab.0.2) (source-only; optional native KWin event bridge built locally; existing `ab.0.1` user configurations are preserved).

### Manual CLI installation (Advanced users)

Check your environment and preview an install directly from the pinned `ab.0.2` source tag before making any changes:

```sh
git clone --branch ab.0.2 https://github.com/SnTR370/quickshell-kde.git
cd quickshell-kde
python3 installer/arena_installer.py doctor
./install.sh --dry-run
```

Follow the [installation guide](docs/INSTALLATION.md) for installation and recovery, the [Arena Installer guide](installer/README.md) for command details, and the [optional KWin bridge guide](services/kwin/bridge/README.md) for native bridge setup.

## Release status

`ab.0.2` (`alpha-beta` development preview) passed physical maintainer acceptance on the dual-display Arch Linux / KDE Plasma 6 / KWin Wayland desktop, along with safe-by-default automated regression tests, Qt 6 `qmllint`, and isolated nested `kwin_wayland --virtual` synthetic-Super verification. This is not certification for every GPU, distribution or hardware combination.

See the [ab.0.2 release notes](docs/releases/ab.0.2.md) and [Arena Manager v0.1.2 release notes](docs/releases/arena-manager-v0.1.2.md) before relying on QS-KDE as your only panel setup.

## Documentation

- [Configuration](docs/CONFIGURATION.md) · [Module reference](docs/MODULES.md) · [Architecture](docs/ARCHITECTURE.md)
- [Release notes (`ab.0.2`)](docs/releases/ab.0.2.md) · [Arena Manager (`v0.1.2`)](docs/releases/arena-manager-v0.1.2.md) · [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md) · [Report an issue](https://github.com/SnTR370/quickshell-kde/issues)

---

Maintained by [Sena](https://github.com/SnTR370) · [MIT license](LICENSE) · [Attribution](ATTRIBUTION.md)
