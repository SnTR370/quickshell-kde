## a.b-0.02v — Wave 1 & Wave 2 Pre-Release (Alpha/Beta)

KDE-native. Composable. Userspace-first.

> **Pre-release notice:** Experimental alpha/beta pre-release built from the maintainer-approved `integration/ab-002` tree. Not certified for daily-driver use; evaluate in a disposable KDE Plasma 6 / KWin Wayland session or virtual machine first.

This release builds on [`a.b-0.01v`](https://github.com/SnTR370/quickshell-kde/releases/tag/a.b-0.01v) with the bilingual product showcase, Wave 1 UI stabilization and safe-by-default test infrastructure, and Wave 2 KWin event-driven activation polling optimization.

---

### Highlights

#### Wave 1 — UI Stabilization & Safe-by-Default Test Safety
- **Dock fixed-mode input region fix (`5e67913`):** Fixed the P0 `a.b-0.01v` regression where switching from hidden auto-hide/intellihide into fixed mode left the dock visible but unclickable. Mask and blur `Region`s now track an untransformed sibling `dockRestArea` mirror.
- **Floating dock rounded-corner blur (`e95f721`):** Mirrored the floating `Surface` corner radius into the blur `Region` so sharp rectangular blur no longer bleeds through rounded corners (click mask intentionally stays rectangular).
- **Top bar unified surface & layout (`752a2c7`):** Removed per-module pill borders/backgrounds (keeping hover/active states), introduced the `BarStyle` metric ladder (bounded icons for 24–120 px bar heights), stabilized midpoint clock centering with collision-only shifting (`BarLayout.js`), elided long media titles, and improved compact vertical bars.
- **Tooltip popup clipping fix (`c26116a`):** Bound `PopupWindow.implicitWidth`/`implicitHeight` to the real rendered bubble instead of Quickshell's 100×100 default, with screen-width clamping for narrow outputs.
- **Safe-by-default test discovery (`0edea0e`, `3a9bd7a`, `d3c743d`):** Default `unittest` discovery runs static contracts, deterministic `.desktop` fixtures, pure JS tests, `qmllint`, and mocks only. Offscreen QML, nested `kwin_wayland --virtual` rigs, and live-session checks require explicit `QS_KDE_OFFSCREEN_TESTS=1`, `QS_KDE_WAYLAND_RIG_TESTS=1`, or `QS_KDE_LIVE_SESSION_TESTS=1` opt-ins (`AGENTS.md`). Restricted private D-Bus configs (`--config-file=`) prevent host portal/secret service auto-activation; legacy `.rig/*.sh` scripts are non-executable and guarded.

#### Wave 2 — KWin Event-Driven Optimization
- **Arrival-proven event-driven activation polling (`f4b7fbf`):** The resident KWin bridge script forwards `workspace.windowActivated` as `active` records with a post-snapshot handshake. `WindowService` loads the optional bridge in every live KWin session (decoupled from Intellihide) and demotes 1 Hz `kdotool` active-window and window-scan polls to the 5 s safety net only once genuine records arrive end-to-end. `KWinService` splits desktop/output reconciliation timers (desktop widens to 30 s on proven arrival) and migrates virtual desktop queries/switches to `org.freedesktop.DBus.Properties.Get`/`Set`. Also fixes a pre-existing digit-leading D-Bus bus-name bug in `kwinbridge.cpp`.
- **Protocol-2 gating & stream reliability (`217b8a8`, `4c00252`):** Explicit `__PLUGIN_PROTOCOL__` (`kPluginProtocol = 2`) prevents older v1 bridge binaries from hitting rejected-record sequence gaps and reload storms. Added `m_lastSeq = 0` reset on reload, capability invalidation on desync/bridge drop, pending activation reconciliation (`pendingBridgeActiveRaw`), and UTF-16LE/ASCII staleness checks across both bridge binaries.

#### Documentation & Product Identity
- Bilingual showcase `README.md` / `README.tr.md`, project wordmark (`docs/assets/wordmark.svg`), and consolidated installation guide (`docs/INSTALLATION.md`) (PR #3, `af19eee`).

---

### Packaging, Dependencies & Native Bridge Build Requirements

This pre-release is published as a **source release** (git tag and GitHub source archives). No precompiled binaries are attached.

1. **Runtime dependencies (not installed automatically by Arena Installer):**
   - **Required:** Linux, KDE Plasma 6 / KWin Wayland (6.8+ documented reference), `quickshell` (0.3.2+), `qdbus6` (`qt6-tools`), `kdotool`, `gio` (`glib2`), `python3` (>= 3.9), `dbus-monitor` (`dbus`), `wpctl` (`wireplumber`), `loginctl` (`systemd`), `coreutils`, `sed`, `sh`.
   - **Recommended:** `kcmshell6` (`kde-cli-tools`), `systemsettings`, `upower`, `networkmanager`, `fc-list` (`fontconfig`), Noto Sans & Hack fonts.
2. **Optional native KWin Event Bridge (`services/kwin/bridge/`) — source-only:**
   - Compiled binaries (`libkwineventbridgeplugin.so` and `libkwineventbridge.so`) are **not** included in the git tag or source archive because they are ABI-bound to your local Qt 6 build and CPU.
   - **Without building the bridge:** the shell still runs via `optional plugin kwineventbridgeplugin` and falls back to snapshot-based `kdotool` sync, **but Wave 2's event-driven activation polling reduction and event-driven Intellihide remain inactive**.
   - **Upgrading from a pre-`a.b-0.02v` (protocol-1) binary:** protocol-2 gating safely preserves legacy v1 behavior without reload storms; **rebuilding both `.so` files from `a.b-0.02v` sources is required** to activate protocol-2 event-driven polling reductions.
   - **Build requirements:** `cmake >= 3.21`, C++17 compiler, `Qt6 >= 6.6` (`Qml` and `DBus` modules + development headers; `qt6-base` + `qt6-declarative` on Arch, `qt6-base-dev` + `qt6-declarative-dev` on Debian/Ubuntu), matching the Qt 6 line used by `quickshell`.
   - **Both `.so` files are mandatory together** (`RUNPATH=$ORIGIN`). Build before running `arena_installer.py install` so Arena ships both binaries into the installed release:
     ```sh
     cmake -S services/kwin/bridge -B /tmp/kwineventbridge-build -DCMAKE_BUILD_TYPE=Release
     cmake --build /tmp/kwineventbridge-build -j4
     cp /tmp/kwineventbridge-build/libkwineventbridgeplugin.so \
        /tmp/kwineventbridge-build/libkwineventbridge.so \
        services/kwin/bridge/
     ```

---

### Quick Install (Disposable KDE Wayland Session / VM)

```sh
git clone --branch a.b-0.02v https://github.com/SnTR370/quickshell-kde.git
cd quickshell-kde
# Optional: build the native KWin Event Bridge here (commands above) before installing
python3 installer/arena_installer.py doctor
python3 installer/arena_installer.py install . --version a.b-0.02v --dry-run
python3 installer/arena_installer.py install . --version a.b-0.02v
~/.local/bin/quickshell-kde
```

---

### Verification Summary

Validated on `integration/ab-002` (up to `4c00252`) with the **safe-by-default static allowlist only** (all runtime opt-ins unset; no Quickshell, nested KWin, `qmltestrunner`, offscreen probe, or live D-Bus session executed during integration):

- **Wave 1 static allowlist (`d3c743d`):** `test_safety_defaults` + `test_isolation_contract` (30 OK, 1 gated skip); `test_dock_fixed_input` + `test_topbar_visual_ux` + `test_tooltip_clipping` (31 OK, 2 gated skips); `test_runtime_ux` (26 OK, 4 gated skips); `test_dock_blitz` + `test_dock_opacity` (25 OK, 11 gated skips); `tools.rush.tests.test_rush_supervisor` (42 OK).
- **Wave 2 static allowlist (`4c00252`):** `test_safety_defaults` + `test_isolation_contract` (30 OK, 1 gated skip); `test_kwin_bridge_reliability` + `test_bridge_records` + `test_intellihide` (72 OK); `test_bridge_fallback` + `test_kwin_bridge_integration` + `test_kwin_call_frequency` (6 OK, 5 gated skips); `test_dock_monitor_profiles` + `test_runtime_ux` (48 OK, 5 gated skips); `test_dock_blitz` + `test_dock_meta_shortcuts` (43 OK, 11 gated skips); `qmllint` clean on `WindowService.qml` and `KWinService.qml`.
- **Native bridge build check:** Local release build from integrated sources verified `libkwineventbridgeplugin.so` (`RUNPATH=$ORIGIN`, links `libkwineventbridge.so`) and `libkwineventbridge.so` (UTF-16LE `__PLUGIN_PROTOCOL__` present). Binaries remain gitignored and are not committed.

---

### Known Limitations & Deferred Runtime Verification

- **Deferred runtime tests on unified `a.b-0.02v` tree:** Offscreen QML probes (`QS_KDE_OFFSCREEN_TESTS=1`), nested `kwin_wayland --virtual` rigs (`QS_KDE_WAYLAND_RIG_TESTS=1`, including `test_kwin_bridge_integration`, `test_kwin_call_frequency`, and `test_dock_fixed_input` E2E), live-session D-Bus tests (`QS_KDE_LIVE_SESSION_TESTS=1`), and helper-call frequency before/after benchmarks were **not** re-run on the integrated branch and remain deferred to manual validation.
- **Unverified `Properties.Set current` desktop switch:** `KWinService.setCurrentDesktop` migration to `Properties.Set` has not been verified on a live KWin session.
- **No active-output change signal on KWin 6.8.3:** KWin 6.8.3's scripting wrapper does not expose `activeOutputChanged`; output polling intentionally remains at 3 s.
- **Real-hardware visual & compositor checks pending:** Floating dock rounded-corner blur rendering, top bar scaling/DPI behavior, multi-monitor tooltip placement, physical multi-monitor workflows, KWin restart recovery, and native pointer/menu grabs need real-hardware confirmation.
- **Upstream Quickshell limitation:** Quickshell `Region` does not re-evaluate on `Translate`-only transforms (`dockRestArea` is the documented QML workaround).
- **Open untriaged report:** User-reported "single click launches app twice" on the dock remains unconfirmed and open.
- **Not included:** The unintegrated PipeWire Live Window Preview branch (`feat/dock-native-live-preview`) is **not** part of `a.b-0.02v`; `WindowChooserPopup` continues to display titles and icons.
- **Arena Installer notes:** `doctor` checks only `libkwineventbridgeplugin.so` (not the sibling `libkwineventbridge.so` or protocol-2 version); activation and manifest persistence are not journaled as a single power-loss-safe transaction.
- **CI & screenshots:** Automated CI and real desktop screenshots remain pending.

---

See [CHANGELOG.md](https://github.com/SnTR370/quickshell-kde/blob/a.b-0.02v/CHANGELOG.md) and [docs/INSTALLATION.md](https://github.com/SnTR370/quickshell-kde/blob/a.b-0.02v/docs/INSTALLATION.md) for full details.

**Full Changelog:** https://github.com/SnTR370/quickshell-kde/compare/a.b-0.01v...a.b-0.02v

**We do not break userspace.**
