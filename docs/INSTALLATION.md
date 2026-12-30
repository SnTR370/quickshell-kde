# Installation and runtime requirements

[Home](../README.md) · [Türkçe](../README.tr.md) · [Arena installer](../installer/README.md)

The target platform for `ab.0.1` (development pre-release; not a universally certified stable production release) is Linux with KDE Plasma 6 / KWin Wayland. Arch Linux is the project's documented reference distribution. Evaluate it in a controlled KDE Wayland session or VM before attempting daily use. Do not remove your existing Plasma panels or alter your system configuration just to try the shell.

## Requirements

The following is a consolidated reference from the release-tag dependency table and Arena Installer documentation. The listed versions describe the documented requirements, not a fresh compatibility matrix. `doctor` checks executable availability and validates the documented **Quickshell** version floor (`0.3.2+`); it reports the optional bridge build components (CMake, C++17, Qt6 ≥ 6.6 dev headers) separately. It does not probe every service, nor does it claim KWin or GPU compatibility.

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
| KWin Event Bridge | [Local build guide](../services/kwin/bridge/README.md) (`cmake >= 3.21`, C++17, `qt6-base` + `qt6-declarative` dev headers) | Optional compiled QML plugin (protocol 2); not bundled in source archives. Both `libkwineventbridgeplugin.so` and `libkwineventbridge.so` are required together for Wave 2 event-driven activation polling and event-driven Intellihide; snapshot fallback works without it |

Package names are guidance, not an instruction to install blindly. Use trusted distribution sources, review packages and installation scripts, and confirm the native interfaces available in your environment. Arena does not install dependencies, invoke a package manager or require root.

## Evaluate a release

From a cloned release tag (`ab.0.1`), review the source and verify the dependencies before changing anything:

```sh
python3 installer/arena_installer.py doctor
python3 installer/arena_installer.py install . --dry-run
```

If you want Wave 2 / AB-003 event-driven activation polling and event-driven Intellihide, build the native KWin Event Bridge **before** installing (or use `./install.sh --build-bridge`) so Arena ships both `.so` binaries (`libkwineventbridgeplugin.so` and `libkwineventbridge.so`) into the versioned release directory (see [services/kwin/bridge/README.md](../services/kwin/bridge/README.md)):

```sh
cmake -S services/kwin/bridge -B /tmp/kwineventbridge-build -DCMAKE_BUILD_TYPE=Release
cmake --build /tmp/kwineventbridge-build -j4
cp /tmp/kwineventbridge-build/libkwineventbridgeplugin.so \
   /tmp/kwineventbridge-build/libkwineventbridge.so \
   services/kwin/bridge/
```

If the plan is acceptable and dependencies are available, installation is an explicit action (version is read automatically from `release.json`, or pass `--version <id>`):

```sh
python3 installer/arena_installer.py install .
python3 installer/arena_installer.py doctor
```

The root-refusing bootstrap wraps the common path (it never uses sudo and
refuses to run as root):

```sh
./install.sh --dry-run
./install.sh
./install.sh doctor
```

To build and ship the optional native bridge in one transactional step
instead of building it into the checkout first:

```sh
./install.sh --build-bridge
```

`--build-bridge` requires CMake ≥ 3.21, a C++17 compiler and matching Qt6
`Qml`/`DBus` development headers; if they are missing the install fails
before activation and the previous release stays usable.

Launch the installed shell in the controlled session using `~/.local/bin/quickshell-kde`, and stop only that installed instance with `~/.local/bin/quickshell-kde kill` (which scopes termination to `-p "$QS_KDE_ROOT/current/shell.qml"`). Running the shell accesses real session APIs, including window, workspace and device controls. Do not mistake per-user installation for runtime isolation. Do not use blanket process termination commands against all Quickshell instances. Stop only the instance you started before switching versions or uninstalling.

## Ownership, rollback and removal

- Releases and the current activation link are managed under `$XDG_DATA_HOME/quickshell-kde` (default `~/.local/share/quickshell-kde`).
- The generated launcher is `~/.local/bin/quickshell-kde` (supporting scoped `quickshell-kde kill`). Autostart is off by default; enabling it is an explicit installer option.
- User settings are separate; the installer is designed to preserve them. Back up your important configuration before experimentation.
- `list`, `doctor`, `update`, `rollback`, `repair`, `deactivate`, `activate`, `prune` and `uninstall` are provided by Arena. `repair` reconciles interrupted transactions and fixes recoverable partial state (dangling pointer, missing launcher, interrupted leftovers); `deactivate` disables autostart and leaves the session to Plasma without deleting anything; `prune --keep N` removes old non-active releases explicitly. Review the exact commands and limitations in the [installer manual](../installer/README.md).
- A release may declare `release.json` compatibility metadata (`quickshell_min`, `platforms`, `min_installer_schema`). A declared Quickshell floor above the detected version blocks activation unless `--allow-incompatible` is passed; the previous release stays active.
- Arena Installer v0.2 writes a validated `.transaction.json` journal before destructive steps and reconciles **process-crash** boundaries deterministically against the manifest commit token via `repair` or before the next mutating command. Power-loss durability (directory-entry `fsync` / block-device fault injection) is not claimed. Use `doctor` to inspect installation health.

Preview removal before committing to it:

```sh
python3 installer/arena_installer.py uninstall --dry-run
```

## Troubleshooting

### Display brightness sliders snap back to 100% after a KWin crash

- **Observed behavior:** After a KWin compositor crash/recovery in a live session (observed in installed `ab.0.1`), QS-KDE display brightness controls stopped taking effect for both displays — moving either the Top Bar or Control Center brightness slider immediately snapped back to `100%`, while native KDE brightness controls continued to work. Restarting QS-KDE alone did not clear the condition.
- **Recovery procedure:** Stop QS-KDE, restart KDE's PowerDevil user service, and relaunch QS-KDE:

```sh
~/.local/bin/quickshell-kde kill
systemctl --user restart plasma-powerdevil.service
~/.local/bin/quickshell-kde
```

QS-KDE intentionally does not restart `plasma-powerdevil.service` or other KDE session services automatically.

## Development and validation

The documented development tools include `qmllint`, `qmltestrunner`, Python `unittest`, `dbus-run-session`, Node.js for pure JS tests, and KWin virtual-compositor rigs. Building the optional bridge plugin requires CMake (`>= 3.21`), a C++17 compiler, and compatible Qt 6 (`>= 6.6`) `Qml`/`DBus` development headers matching Quickshell's Qt 6 line. See [DEVELOPMENT.md](../DEVELOPMENT.md), [AGENTS.md](../AGENTS.md) and the [bridge guide](../services/kwin/bridge/README.md).

Default `python3 -m unittest discover -s tests` runs only static contracts, deterministic fixtures, pure JS tests, `qmllint`, and mocks. Offscreen QML, nested KWin rigs and live-session tests require explicit `QS_KDE_OFFSCREEN_TESTS=1`, `QS_KDE_WAYLAND_RIG_TESTS=1` or `QS_KDE_LIVE_SESSION_TESTS=1` opt-ins and should be run only in a dedicated isolated environment. Offscreen rendering, private D-Bus and temporary XDG state reduce accidental interference but do not prevent arbitrary code from reaching the host. A worktree alone is not isolation. For `ab.0.1`, release verification used the complete safe-by-default test discovery suite (`751 discovered: 703 passed, 48 skipped, 0 failed`), Control Center module suite (`8 passed, 1 skipped`), RUSH suite (`42 passed`), Qt 6 and Qt 5 `qmllint` across all 88 QML files, Arena Installer packaging verification (`160 tracked runtime files`), and maintainer dual-display desktop acceptance tests on Arch Linux / KDE Plasma 6 / KWin Wayland. See the [release notes](releases/ab.0.1.md), [changelog](../CHANGELOG.md), and the `ab.0.1` development reports under [`docs/development/`](development/).

The original, detailed [release-tag requirements](https://github.com/SnTR370/quickshell-kde/blob/a.b-0.01v/README.md#tested-platforms--dependencies) remain available for reference.
