# Installation and runtime requirements

[Home](../README.md) · [Türkçe](../README.tr.md) · [Arena installer](../installer/README.md)

The target platform for `a.b-0.01v` is Linux with KDE Plasma 6 / KWin Wayland. Arch Linux is the project's documented reference distribution. The release is experimental; use a disposable KDE Wayland test session or VM before attempting daily use. Do not remove your existing Plasma panels or alter your system configuration just to try the shell.

## Requirements

The following is a consolidated reference from the release-tag dependency table and Arena Installer documentation. The listed versions describe the documented requirements, not a fresh compatibility matrix. The installer checks executable availability, not every service or version requirement.

| Component | Arch package / tool | Purpose |
| --- | --- | --- |
| Quickshell | `quickshell` (0.3.2+) | Qt/QML shell host and native service bindings |
| KDE Plasma / KWin | `kwin`, `plasma-workspace` (KWin 6.8+ documented reference) | Native compositor and desktop services |
| Qt 6 D-Bus tools | `qt6-tools` / `qdbus6` | KDE D-Bus integration |
| KWin tool | `kdotool` | Active window queries and KWin actions |
| GLib | `glib2` / `gio` | Application launching and URI handling |
| Python | Python 3.9+ | Installer and helper scripts |
| D-Bus | `dbus` / `dbus-monitor` | Service signals |
| PipeWire / WirePlumber | `wireplumber` / `wpctl` | Audio controls |
| Core utilities / shell | `coreutils`, `sed`, `sh` | Runtime helpers |
| systemd | `loginctl` | Session lock |
| KDE settings tools | `kcmshell6`, `systemsettings` | Recommended native settings integration |
| UPower / NetworkManager | `upower`, `networkmanager` | Recommended battery / network integration |
| Fonts | Noto Sans and Hack | Recommended theme typography |
| KWin Event Bridge | [Local build guide](../services/kwin/bridge/README.md) | Optional compiled QML plugin; snapshot fallback is available without it |

Package names are guidance, not an instruction to install blindly. Use trusted distribution sources, review packages and installation scripts, and confirm the native interfaces available in your environment. Arena does not install dependencies, invoke a package manager or require root.

## Evaluate a published release

Clone the exact tag in a disposable environment. Review the source and verify the dependencies before changing anything:

```sh
git clone --branch a.b-0.01v https://github.com/SnTR370/quickshell-kde.git
cd quickshell-kde
python3 installer/arena_installer.py doctor
python3 installer/arena_installer.py install . --version a.b-0.01v --dry-run
```

If the plan is acceptable and dependencies are available, installation is an explicit action:

```sh
python3 installer/arena_installer.py install . --version a.b-0.01v
python3 installer/arena_installer.py doctor
```

Launch the installed shell in the disposable session using `~/.local/bin/quickshell-kde`. Running the shell accesses real session APIs, including window, workspace and device controls. Do not mistake per-user installation for runtime isolation. Do not use blanket process termination commands against all Quickshell instances. Stop only the instance you started before switching versions or uninstalling.

## Ownership, rollback and removal

- Releases and the current activation link are managed under `$XDG_DATA_HOME/quickshell-kde` (default `~/.local/share/quickshell-kde`).
- The generated launcher is `~/.local/bin/quickshell-kde`. Autostart is off by default; enabling it is an explicit installer option.
- User settings are separate; the installer is designed to preserve them. Back up your important configuration before experimentation.
- `list`, `doctor`, `update`, `rollback` and `uninstall` are provided by Arena. Review the exact commands and limitations in the [installer manual](../installer/README.md).
- The activation pointer is atomic, but activation and manifest persistence are not a single journaled transaction. Do not treat this as guaranteed power-loss recovery. Use `doctor` to investigate an interrupted installation.

Preview removal before committing to it:

```sh
python3 installer/arena_installer.py uninstall --dry-run
```

## Development and validation

The documented development tools include `qmllint`, `qmltestrunner`, Python `unittest`, `dbus-run-session`, Node.js for pure JS tests, and KWin virtual-compositor rigs. Building the optional plugin requires CMake and compatible Qt development headers. See [DEVELOPMENT.md](../DEVELOPMENT.md) and the [bridge guide](../services/kwin/bridge/README.md).

Run session-touching tests only in a dedicated isolated environment. Offscreen rendering, private D-Bus and temporary XDG state reduce accidental interference but do not prevent arbitrary code from reaching the host. A worktree alone is not isolation. The recorded `a.b-0.01v` selected regression run used Bubblewrap with private namespaces and a read-only checkout; full hardware testing remains outstanding. See the [changelog](../CHANGELOG.md).

The original, detailed [release-tag requirements](https://github.com/SnTR370/quickshell-kde/blob/a.b-0.01v/README.md#tested-platforms--dependencies) remain available for reference.
