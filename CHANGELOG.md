# Changelog

## ab.0.03v — 2026-12-24

Third Unified Development Pre-Release (Alpha/Beta), published from the completed AB-003 integration candidate (`integration/ab-003`) on baseline `a.b-0.02v` (`62758983`). **This is not a certified daily-driver release.** Note: `ab.0.03v` introduces the repository's new release naming convention; historical releases and tags (`a.b-0.02v`, `a.b-0.01v`, `v0.1.0-beta.1`) are preserved unchanged.

### Fixed — Service Regressions (`417216bc`, integration fix `8343ff07`)

- **Notification timeout units (`services/notifications/NotificationBadges.js`):** Normalized positive `Notification.expireTimeout` values from Freedesktop/Quickshell seconds to milliseconds (`et * 1000`) once in `makeBadgeItem()`, preserving Freedesktop sentinel semantics (`0` = never expire, `-1` = server-defined policy; both excluded from local sweeping) with expanded boundary tests (`tests/test_dock_notification_badges.py`).
- **Reactive multi-display brightness updates (`services/brightness/BrightnessService.qml`):** Replaced in-place mutation of `root.displays` entries in `handleBrightnessChanged()` and `setBrightnessForDisplay()` with immutable array and object cloning so QML bindings re-evaluate, while keeping the fully qualified KDE D-Bus method `org.kde.ScreenBrightness.Display.SetBrightness`.
- **Integration fix (`8343ff07`):** Replaced ES2018 object spread syntax (`{ ...obj }`) introduced in `BrightnessService.qml` — which Qt 6's QV4 QML JS parser and `qmllint` reject as a syntax error — with standard `root.displays.slice()` and `Object.assign({}, ...)`, backed by new static, `qmllint`, and pure-JS behavioral regressions (`tests/test_brightness_service.py`).

### Fixed — Native UI Safety (`228bb6f8`)

- **Native KDE LogoutPrompt confirmation (`services/core/SessionService.qml`, `services/core/SessionActions.js`, `modules/bar/PowerPopup.qml`, `modules/controlcenter/SessionRow.qml`, `modules/launcher/LauncherWindow.qml`):** Routed all destructive power actions (`logout`, `reboot`, `shutdown`) exclusively through `org.kde.LogoutPrompt` (`/LogoutPrompt`: `promptLogout`, `promptReboot`, `promptShutDown`) via a shared `SessionService` singleton so closing menus cannot destroy in-flight confirmation processes. Removed all direct `org.kde.Shutdown` calls. Separated outcomes truthfully (`dispatched`, `dry-run`, `acknowledged`, `failed`, `timeout-unknown`), added monotonic request-ID callback ownership, fail-closed error reporting with zero silent fallback/retry, and consistent `QUICKSHELL_TEST_MODE=1` / `dryRun` isolation (`tests/test_power_confirmation.py`).
- **Async single-flight theme loading & validated persistence (`services/theme/ThemeService.qml`, `services/theme/ThemeLoader.js`):** Replaced unserialized `Process("cat")` reads and fragile `file://` URL stripping with a single non-blocking async `FileView`, `Quickshell.shellPath` path resolution, monotonic request ownership with coalesced supersession, native Qt 6 `Qt.color()` (`QColor::fromString`) color validation, applied-state atomicity (committing `appliedThemeId` only after `Theme.applyTheme()` succeeds), and persistence gating so `saveThemeSelection()` persists to `theme_config.json` only after a validated load applies cleanly without touching `JsonStore.qml` (`tests/test_theme_service.py`).

### Fixed — KWin Bridge Reliability (`53416bf6`, integration fix `8343ff07`)

Fixes in the optional KWin event bridge; no protocol change (protocol 2 preserved), no behavior change without the bridge, and all fallback polling preserved. Requires rebuilding both bridge `.so` binaries (see `services/kwin/bridge/README.md`).

- **Bounded synchronous D-Bus (K1 & R3):** Replaced every `QDBusInterface` call to `org.kde.KWin` with introspection-free `QDBusMessage` calls carrying explicit strictly positive timeouts computed once per call via the Qt-free `services/kwin/bridge/dbusbudget.h` helper under a total `kLoadBudgetMs` (4000 ms) sequence budget (`kwinbridge.cpp`). The GUI thread remains blocked for up to that budget; no async lifecycle was introduced.
- **Reload backoff (K2):** Removed the backoff reset in `KWinEventBridge::reloadNow()` so only accepted healthy traffic restores the minimum delay (200 → 5000 ms backoff on repeated failures) and `m_scriptLoaded` cannot survive a failed write/load.
- **Arrival-proven layered readiness & consumer-confirmed snapshots (K3, K5 & R2):** Split readiness into `active` / `connected` / `scriptLoaded` / `snapshotSeen` (plugin) and `bridgeTransportActive` / `bridgeScriptLoaded` / `bridgeSnapshotSeen` / `bridgeActive` (`WindowService.qml`), moving transition rules into the tested pure `BridgeRecords.nextReadiness()`. A KWin-accepted load arms a single-shot `kSnapshotArrivalMs` deadline cancelled only when the shell calls `noteSnapshotApplied()` after applying a valid current-generation snapshot; rejected snapshots cannot establish authority or disarm recovery.
- **KWin owner replacement & script cleanup ownership (R1 & R4):** Direct `org.kde.KWin` owner replacement (`nonempty -> nonempty`) now invalidates the stream and emits `desynchronized("kwin-owner-replaced")`. Separated cleanup ownership (`m_scriptRegisteredInKWin`) from readiness so a `loadScript` that succeeded before `run()` failed is still unloaded by `stop()` using only the bridge's own `m_pluginName`.
- **Signal lifetime (K4):** Resident `services/kwin/scripts/kwin-event-bridge.js` disconnects and prunes per-window handlers on `windowRemoved` with epoch guards.
- **QML metadata alignment (`8343ff07`):** Refreshed `services/kwin/bridge/kwineventbridge.qmltypes` from `qmltyperegistrar` output so `scriptLoaded`, `snapshotSeen`, `scriptLoadedChanged`, `snapshotSeenChanged`, `handleSnapshotDeadline`, and `noteSnapshotApplied` match `kwinbridge.h`.

### Added & Hardened — Arena Installer v0.2 & Process-Crash Recovery (`82c72991`)

Integrated full ancestry including Arena Installer v0.2 (`763c62e`), adversarial regressions (`7d49938`, `a50e470`), process-crash recovery (`03edd2f`), and R1–R4 + concurrent-lock safety remediations (`2d7d24c`, `b6a6420`):

- **Durable process-crash transaction journal & fail-closed recovery:** Added `.transaction.json` journaling with strict schema/field validation, manifest commit-token reconciliation (`reconcile_pending_transaction()`), verified convergence on failed transactions and `repair`/`uninstall`, managed-path and `.trash` symlink-safe containment, and flock inode revalidation against concurrent-install lock races. Scope is **process-crash recovery** (validated via SIGKILL fault injection); power-loss durability is not claimed.
- **Committed autostart intent, scoped launcher kill, honest doctor & lean packaging:** Reconciled autostart with committed state; scoped generated launcher `~/.local/bin/quickshell-kde kill` strictly to `-p "$QS_KDE_ROOT/current/shell.qml"`; added version-aware `doctor` diagnostics (Quickshell `0.3.2+`, bridge pair completeness, uncommitted divergence checks), compatibility metadata (`release.json`: `min_installer_schema`, `platforms`, `quickshell_min`), root-refusing `./install.sh` bootstrap, `repair` / `deactivate` / `activate` / `prune` commands, transactional `--build-bridge`, and lean runtime payload exclusion of tests/docs/dev scripts (`tests/test_arena_installer.py`, `tests/test_arena_adversarial.py`, `tests/test_arena_recovery_ab003.py`).

### Explicitly Excluded from `ab.0.03v`

- `feat/dock-preview-productization-ab002` (`e8092b0a`, roadmap A01 — native PipeWire live window previews; live preview is not included).
- `test/installed-runtime-ab002` (`2aae4c79`, roadmap F09 — installed-runtime harness with lean-payload compatibility update pending).

### Verified Integration Results (`ab.0.03v`)

Validated with all runtime opt-ins disabled (`QS_KDE_OFFSCREEN_TESTS`, `QS_KDE_WAYLAND_RIG_TESTS`, `QS_KDE_LIVE_SESSION_TESTS`, `QS_KDE_ALLOW_LEGACY_RIG` unset):

- **All four authorized submissions integrated** (`417216bc`, `228bb6f8`, `53416bf6`, `82c72991`, plus integration fixes `8343ff07`).
- **Complete safe-by-default test discovery (`python3 -m unittest discover -s tests`):** Ran 638 tests — **595 passed, 43 runtime opt-in skipped, 0 failed, 0 errors** (exit 0).
- **RUSH supervisor suite (`python3 -m unittest discover -s tools/rush/tests`):** **42 passed, 0 skipped, 0 failed, 0 errors** (exit 0).
- **QML syntax validation:** Both Qt 6.12.1 `/usr/lib/qt6/bin/qmllint` and `/usr/bin/qmllint` exited 0 on `shell.qml` and all changed QML files; repo-wide Qt 6 `qmllint --bare` scan reported zero `[syntax]` errors.
- **Fresh out-of-tree native bridge build (Release, CMake 4.5.2, GCC 16.2.1, Qt 6.12.1):** Both bridge shared libraries compiled and linked cleanly (`libkwineventbridgeplugin.so` with `RUNPATH=$ORIGIN`, `libkwineventbridge.so` with UTF-16LE `__PLUGIN_PROTOCOL__`, `kwin-owner-replaced`, `no-snapshot`, matching `/usr/bin/quickshell`'s `/usr/lib/libQt6*.so.6` and `Qt_6.12` ABI, zero missing dependencies, `bridge_binaries_are_current() == True`; gitignored and not distributed as release assets).

### Maintainer Runtime Observations

Observed during controlled pilot evaluation on KDE Plasma 6 / KWin Wayland:

- Shell starts successfully.
- Fixed dock input works.
- Basic autohide and intellihide work.
- No duplicate application launches observed.
- Window management, audio and brightness work.
- Both monitors are positioned correctly.
- Theme/settings persistence works when reusing the same pilot configuration directory.

### Known Limitations & Deferred Verification

- **Not a certified daily-driver release:** `ab.0.03v` is an experimental alpha/beta pre-release.
- **Native bridge runtime load failure:** the locally compiled native KWin event bridge plugin failed to load at runtime; snapshot fallback was used.
- **Qt patch-version mismatch:** host Quickshell reports a Qt patch-version mismatch.
- **UI and interaction issues:** popup dismissal, duplicate OSD, minimize-animation target, floating bar, and wheel activation issues were observed.
- **Live preview is not included:** native PipeWire live window previews (`feat/dock-preview-productization-ab002`) remain excluded.
- **Mixed application themes in isolated pilot environment:** mixed application themes were observed under the isolated pilot environment; root cause is not yet confirmed.
- **Deferred automated runtime suites & operational scope:** opt-in automated runtime suites (`QS_KDE_OFFSCREEN_TESTS=1`, `QS_KDE_WAYLAND_RIG_TESTS=1`, `QS_KDE_LIVE_SESSION_TESTS=1`) were not executed during integration; Arena Installer v0.2 recovery covers process crashes rather than power-loss durability; automated CI and real desktop screenshots remain pending. See `docs/releases/ab.0.03v.md` and `docs/development/AB003_FINAL_INTEGRATION_REPORT.md`.

## a.b-0.02v — 2026-12-07

Second Unified Development Pre-Release (Alpha/Beta) — Wave 1 (UI Stabilization & Safe-by-Default Testing) and Wave 2 (KWin Event-Driven Optimization).

### Documentation & Product Identity

- Bilingual showcase landing page (`README.md`, `README.tr.md`), project SVG wordmark (`docs/assets/wordmark.svg`), and consolidated installation & runtime requirements guide (`docs/INSTALLATION.md`) (PR #3, `af19eee` / `3f67f72`).

### Fixed — UI Stabilization (Wave 1)

- **Dock fixed-mode input region (`5e67913`):** The dock's `mask` and `blur` `Region`s now track an untransformed sibling `dockRestArea` mirroring `dockSurface`'s rest geometry. Quickshell `Region` re-evaluates only on `x`/`y`/`width`/`height` changes (not on `Translate`-only transforms), which previously froze the Wayland input region off-surface after switching from hidden auto-hide/intellihide into fixed mode (visible but unclickable dock).
- **Floating dock corner rounding (`e95f721`):** The blur `Region` now mirrors the floating `Surface` corner radius (`Theme.radiusLarge` when floating) instead of painting a sharp rectangular blur patch through transparent rounded corners. The click mask deliberately remains rectangular (`test_runtime_ux` `test_25`).
- **Top bar unified surface and layout stabilization (`752a2c7`):** Removed per-module pill borders/backgrounds while preserving hover/active states; added bar-local `BarStyle` metric ladder with bounded icons across 24–120 px bar heights; kept the clock centered at the output midpoint and shifted only on real collisions (`BarLayout.js`); capped and elided media titles; added compact icon-first vertical bar layout (`tests/test_topbar_visual_ux.py`).
- **Tooltip popup surface sizing (`c26116a`):** Bound `PopupWindow.implicitWidth` and `implicitHeight` to the rendered bubble (replacing Quickshell's 100×100 default), kept text inside the constrained bubble width, and capped width to parent screen logical pixels on narrow outputs (`components/Tooltip.qml`, `components/TooltipGeometry.js`, `tests/test_tooltip_clipping.py`).

### Changed — KWin Event-Driven Optimization (Wave 2)

- **Event-driven activation polling with arrival-proven capability (`f4b7fbf`):**
  - The resident KWin bridge script (`services/kwin/scripts/kwin-event-bridge.js`) forwards `workspace.windowActivated` as `active` records and emits a standalone post-snapshot handshake record.
  - `WindowService.qml` loads the optional event bridge in every live KWin session (decoupled from the Intellihide setting) and demotes the 1 Hz `kdotool` active-window and window-scan polls to the 5 s `bridgeScannerTimer` safety net only once genuine `active` records arrive end-to-end (never on a snapshot claim alone).
  - Unchanged window-model signatures skip redundant model reassignment and `windowsUpdated()` emissions.
  - `KWinService.qml` splits desktop and output reconciliation into separate 3 s timers (desktop widens to 30 s on proven event arrival; output stays at 3 s on KWin 6.8.3 where no scripting output-change signal is exposed), reads `current`/`desktops` via `org.freedesktop.DBus.Properties.Get`, and switches desktops via `Properties.Set`.
  - Fixed a pre-existing D-Bus bus-name bug in `services/kwin/bridge/kwinbridge.cpp` where digit-leading SHA-256 hash prefixes caused `registerService` rejection (now prefixed with `g`) and added `bus.lastError()` diagnostics.
- **Protocol-2 gating, sequence reset, and capability invalidation (`217b8a8`):**
  - Added explicit plugin protocol capability (`__PLUGIN_PROTOCOL__`, `kPluginProtocol = 2`) so older v1 bridge binaries never receive extended `active`/`output` records, avoiding rejected-record sequence gaps and desync/reload storms while preserving v1 fallback behavior.
  - Reset `m_lastSeq = 0` in `KWinEventBridge::reloadNow()` so new generations after KWin restarts or desync recovery do not silently drop fresh snapshots as duplicates.
  - Unproved all event-derived capabilities on desync or bridge drop; kept early activation events pending (`pendingBridgeActiveRaw`) for scanner reconciliation instead of dropping them; granted desktop widening on snapshot/desktop-record arrival; restricted output-signal connection to the real `Workspace::activeOutputChanged` C++ signal (seeding handshake output name from `workspace.activeScreen` without disabling output polling).

### Testing & Safety Infrastructure

- **Safe-by-default test discovery (`0edea0e`):** Standard `unittest` discovery executes only static contracts, deterministic `.desktop` fixtures (`tests/fixtures/`), pure Node JS unit tests, `qmllint`, and mock-based safety checks (`tests/test_safety_defaults.py`). Offscreen QML, nested `kwin_wayland --virtual` rigs, and live-session checks require explicit `QS_KDE_OFFSCREEN_TESTS=1`, `QS_KDE_WAYLAND_RIG_TESTS=1`, or `QS_KDE_LIVE_SESSION_TESTS=1` (documented in `AGENTS.md`).
- **Central isolation harness (`tests/qs_test_env.py`):** Enforces restricted private D-Bus (`--config-file=` with no host service auto-activation), sanitized environments, verified Wayland socket readiness, fail-closed preflight, and process-group `SIGTERM`/`SIGKILL` cleanup. Legacy `.rig/*.sh` scripts are non-executable (`0644`) and guarded by `.rig/_rig_guard.sh`. `tools/rush/rush_supervisor.py` forces all runtime opt-ins to `0`.
- **Wave 1 & Wave 2 integration gating (`3a9bd7a`, `d3c743d`, `4c00252`):** Unified `tests/test_dock_fixed_input.py` and `tests/test_kwin_call_frequency.py` onto `QS_KDE_WAYLAND_RIG_TESTS` with restricted `--config-file=` D-Bus sessions (isolation contract R5); gated `TestBarStyleRuntime` (`tests/test_topbar_visual_ux.py`) on `QS_KDE_OFFSCREEN_TESTS`; registered all new runtime targets in `tests/test_safety_defaults.py`. Added `tests/test_bridge_records.py` (44 unit tests) and `tests/test_kwin_bridge_reliability.py` (template and static contract regressions). Fixed bridge staleness detection (`bridge_binaries_are_current()`) to inspect UTF-16LE and ASCII across both `libkwineventbridgeplugin.so` and `libkwineventbridge.so`.

### Packaging & Native KWin Event Bridge Build Requirements

- Distributed as a **source pre-release** (git tag / GitHub source archive). Compiled bridge binaries (`services/kwin/bridge/libkwineventbridgeplugin.so` and `services/kwin/bridge/libkwineventbridge.so`) are **not** committed or bundled because they are ABI-bound to the local Qt 6 build and CPU architecture.
- **Without compiled bridge binaries:** the shell remains valid via `optional plugin kwineventbridgeplugin` and falls back to snapshot-based `kdotool` sync — however, Wave 2 event-driven activation polling reduction and event-driven Intellihide are **not active** until built locally.
- **Upgrading from a pre-`a.b-0.02v` (protocol-1) binary:** protocol-2 gating safely retains legacy v1 behavior without reload storms, but enabling activation-event polling reduction requires rebuilding **both** `.so` files from `a.b-0.02v` sources.
- **Native bridge build dependencies:** Linux, `cmake >= 3.21`, C++17 compiler, `Qt6 >= 6.6` (`Qml` and `DBus` modules + development headers; `Qt6::Qml` transitively links `libQt6Network.so.6`, provided by `qt6-base` + `qt6-declarative` on Arch or `qt6-base-dev` + `qt6-declarative-dev` on Debian/Ubuntu), matching the Qt 6 build used by `quickshell`. Copy **both** `libkwineventbridgeplugin.so` and `libkwineventbridge.so` together into `services/kwin/bridge/` (`RUNPATH=$ORIGIN`); building before running `arena_installer.py install` installs both binaries into the versioned release directory.

### Verification

Validated on integration branch `integration/ab-002` up to commit `4c00252` using the **safe-by-default static allowlist only** (all runtime opt-ins unset; no Quickshell, nested KWin, `qmltestrunner`, offscreen probe, or live D-Bus call executed during integration):

- **Wave 1 static allowlist (`d3c743d`):**
  - `test_safety_defaults` + `test_isolation_contract`: 30 OK, 1 gated skip.
  - `test_dock_fixed_input` + `test_topbar_visual_ux` + `test_tooltip_clipping`: 31 OK, 2 gated skips.
  - `test_runtime_ux`: 26 OK, 4 gated skips.
  - `test_dock_blitz` + `test_dock_opacity`: 25 OK, 11 gated skips.
  - `tools.rush.tests.test_rush_supervisor`: 42 OK.
- **Wave 2 static allowlist (`4c00252`):**
  - `test_safety_defaults` + `test_isolation_contract`: 30 OK, 1 gated skip.
  - `test_kwin_bridge_reliability` + `test_bridge_records` + `test_intellihide`: 72 OK.
  - `test_bridge_fallback` + `test_kwin_bridge_integration` + `test_kwin_call_frequency`: 6 OK, 5 gated skips.
  - `test_dock_monitor_profiles` + `test_runtime_ux`: 48 OK, 5 gated skips.
  - `test_dock_blitz` + `test_dock_meta_shortcuts`: 43 OK, 11 gated skips.
  - `qmllint` on `WindowService.qml` and `KWinService.qml`: clean.
  - Local bridge build check (gitignored artifacts, not committed): `libkwineventbridgeplugin.so` (`RUNPATH=$ORIGIN`, needs `libkwineventbridge.so`) and `libkwineventbridge.so` (UTF-16LE `__PLUGIN_PROTOCOL__` present) verified against integrated sources.
- **Pre-integration branch-level evidence (not re-run on the unified tree):** `fix/dock-fixed-input` ran its gated suite (423 OK, 2 pre-existing skips for unbuilt bridge) and isolated nested-KWin `WAYLAND_DEBUG` input-region proof; `perf/kwin-event-driven` observed partial bridge handshake and `active` event arrival before runtime testing was halted due to host instability (`docs/development/KWIN_EVENT_DRIVEN_2026-12-06.md`).
- Maintainer manually reviewed and approved Wave 1 and Wave 2 integration prior to release preparation.

### Known limitations & deferred runtime verification

- **Experimental pre-release:** not certified for daily-driver use.
- **Deferred runtime verification on unified `a.b-0.02v` tree:** offscreen QML probes (`QS_KDE_OFFSCREEN_TESTS=1`), nested `kwin_wayland --virtual` rigs (`QS_KDE_WAYLAND_RIG_TESTS=1`, including `test_kwin_bridge_integration`, `test_kwin_call_frequency`, and `test_dock_fixed_input` E2E), live-session D-Bus tests (`QS_KDE_LIVE_SESSION_TESTS=1`), and helper-call frequency before/after measurements were **not** re-run on `integration/ab-002` and remain deferred to manual isolated/daily-drive validation.
- **Unverified `Properties.Set current` desktop switch:** `KWinService.setCurrentDesktop` migration to `org.freedesktop.DBus.Properties.Set` has not been verified against a live KWin session (deliberately deferred to avoid mutating live sessions).
- **No active-output change signal on KWin 6.8.3:** KWin 6.8.3's scripting wrapper exposes no output-change signal; output polling intentionally remains at 3 s.
- **Real-hardware visual & compositor smoke debt:** floating dock rounded-corner blur rendering, top bar layout under physical DPI/fractional scaling, tooltip edge positioning across monitors, physical multi-monitor behavior, KWin restart recovery, and native pointer/menu grabs require live hardware validation.
- **Upstream Quickshell `Region` limitation:** Quickshell `Region` does not re-evaluate on `Translate`-only transforms; `dockRestArea` is the documented QML workaround.
- **Unconfirmed open report:** user-reported "single click launches app twice" on the dock remains untriaged and open (`docs/roadmap/DOCK_BACKLOG.json`).
- **Excluded branch:** native PipeWire live window previews (`feat/dock-native-live-preview`) are **not** included in `a.b-0.02v`; the window chooser continues to display window titles and icons.
- **Arena Installer notes:** `arena_installer.py doctor` checks only for `libkwineventbridgeplugin.so` and does not verify the sibling `libkwineventbridge.so` or protocol-2 compatibility; activation and manifest persistence are not journaled as a single power-loss-safe transaction.
- **Infrastructure:** automated CI and real desktop screenshots remain pending; test isolation helpers are not a security sandbox against malicious code.

## a.b-0.01v — 2026-12-05

First Unified Development Release (Alpha/Beta).

### Highlights

- Consolidated post-audit development and three agent workstreams.
- Composable desktop surfaces, Control Center and advanced Dock.
- Optional KWin Event Bridge and layout presets.
- Slider controlled/uncontrolled binding contract.
- AnchoredPopup active-window baseline race fixes.
- Colosseum shared probe isolation and AST regression guards.
- Arena per-user installer, rollback, doctor and uninstall.

### Verification

Validated against integration commit 5947395.

- Bubblewrap environment checks: passed.
- Isolation Contract: 10/10.
- Slider Binding: 10/10.
- Anchored Popup: 10/10.
- Arena Installer: 47/47.

Total: 77 selected tests passed, zero failures or skips.
Combined test-run time: 16.492 seconds.

### Known limitations

- Experimental release; not certified for daily-driver use.
- Full integrated regression suite has not been rerun.
- Physical multi-monitor, scaling and KWin restart recovery
  require further validation.
- Optional compiled KWin bridge is not distributed as a binary.
- Installer activation and manifest persistence are not journaled
  as one power-loss-safe transaction.
- Test isolation is not a guarantee against malicious code.
- Automated CI and real desktop screenshots remain pending.

### Release policy

Previous releases and development branches are preserved.
The unified source tree is the basis for future development.

We do not break userspace.
