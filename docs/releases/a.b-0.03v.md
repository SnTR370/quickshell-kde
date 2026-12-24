## a.b-0.03v — Integration Candidate (Alpha/Beta — Pending Human Runtime Validation)

KDE-native. Composable. Userspace-first.

> **Candidate notice:** Experimental alpha/beta integration candidate assembled on `integration/ab-003` from baseline `a.b-0.02v` (`62758983`). **Not yet tagged, not yet published, and not certified for daily-driver use.** Controlled maintainer runtime validation is required before tagging or public release.

This candidate integrates the four completed Operation AB-003 workstreams — Service Regressions, Native UI Safety, KWin Bridge Reliability, and Arena Installer v0.2 with Process-Crash Recovery — plus two minimal integration fixes found during candidate verification.

---

### Integrated Changes

#### 1. Service Regressions (`417216bc` + integration fix `8343ff07`)
- **Notification timeout units:** Normalized positive `Notification.expireTimeout` values from Freedesktop/Quickshell seconds to milliseconds in `services/notifications/NotificationBadges.js`, preserving sentinel semantics (`0` = never expire, `-1` = server-defined policy) with expanded boundary tests (`tests/test_dock_notification_badges.py`).
- **Reactive multi-display brightness updates:** Replaced in-place mutation of `root.displays` entries in `services/brightness/BrightnessService.qml` with immutable array and object cloning (`root.displays.slice()` + `Object.assign({}, ...)`) while keeping the fully qualified `org.kde.ScreenBrightness.Display.SetBrightness` D-Bus method.
- **Integration syntax fix (`8343ff07`):** Replaced ES2018 object spread syntax (`{ ...obj }`) in `BrightnessService.qml` (rejected by Qt 6's QV4 QML parser / `qmllint`) with QV4-compatible `Object.assign({}, ...)` and added static, `qmllint`, and pure-JS behavioral regressions in `tests/test_brightness_service.py`.

#### 2. Native UI Safety (`228bb6f8`)
- **Native KDE `LogoutPrompt` confirmation:** Routed logout, reboot, and shutdown from `PowerPopup.qml`, `SessionRow.qml`, and `LauncherWindow.qml` through a shared `SessionService` singleton (`services/core/SessionService.qml`, `services/core/SessionActions.js`) targeting `org.kde.LogoutPrompt` (`/LogoutPrompt`: `promptLogout`, `promptReboot`, `promptShutDown`). Removed direct `org.kde.Shutdown` invocations, enforced request-ID callback ownership, separated truthful outcomes (`dispatched`, `dry-run`, `acknowledged`, `failed`, `timeout-unknown`), added fail-closed error feedback, and standardized `QUICKSHELL_TEST_MODE=1` / `dryRun` suppression (`tests/test_power_confirmation.py`).
- **Async single-flight theme loading & validated persistence:** Replaced `Process("cat")` and `file://` string stripping in `services/theme/ThemeService.qml` with a single non-blocking async `FileView`, `Quickshell.shellPath` path resolution, request-ownership state machine (`services/theme/ThemeLoader.js`), native Qt 6 `Qt.color()` validation, applied-state atomicity, and post-apply persistence gating while keeping `JsonStore.qml` and existing user themes/configs untouched (`tests/test_theme_service.py`).

#### 3. KWin Bridge Reliability (`53416bf6` + integration fix `8343ff07`)
- **Bounded strictly positive D-Bus budgets:** Replaced `QDBusInterface` calls (and their implicit unbounded synchronous `Introspect`) with `QDBusMessage` calls bounded by `kLoadBudgetMs` (4000 ms) via `services/kwin/bridge/dbusbudget.h`.
- **Arrival-proven readiness & consumer-confirmed snapshots:** Split bridge readiness into explicit layers (`active`, `connected`, `scriptLoaded`, `snapshotSeen`) and pure `BridgeRecords.nextReadiness()`. Armed a single-shot `kSnapshotArrivalMs` deadline cancelled only after the shell calls `noteSnapshotApplied()` on an applied snapshot; removed reload backoff reset on bare load; added `desynchronized("kwin-owner-replaced")` on direct KWin owner replacement; separated script cleanup ownership (`m_scriptRegisteredInKWin`) from readiness; added per-window handler disconnect/pruning and epoch guards in `services/kwin/scripts/kwin-event-bridge.js`. Preserved protocol-2 compatibility and all snapshot fallback polling.
- **Metadata alignment (`8343ff07`):** Updated `services/kwin/bridge/kwineventbridge.qmltypes` from `qmltyperegistrar` to match `kwinbridge.h`.

#### 4. Arena Installer v0.2 & Process-Crash Recovery (`82c72991`)
- Integrated full ancestry: Arena Installer v0.2 (`763c62e`), adversarial test suites (`7d49938`, `a50e470`), process-crash recovery (`03edd2f`), and R1–R4 + concurrent-lock safety remediations (`2d7d24c`, `b6a6420`).
- Added `.transaction.json` journaling with fail-closed validation, verified transaction convergence on `repair`/`uninstall`/failed installs, managed-path and `.trash` symlink-safe containment, flock inode revalidation, committed autostart reconciliation, scoped launcher termination (`quickshell-kde kill` scoped to `current/shell.qml`), honest version-aware `doctor` diagnostics, compatibility metadata in `release.json`, root-refusing `./install.sh`, `repair` / `deactivate` / `activate` / `prune` commands, transactional `--build-bridge`, and lean runtime packaging.
- **Recovery scope note:** Guarantees are validated for **process-crash recovery** (SIGKILL boundary injection). Power-loss durability is not claimed.

---

### Explicitly Excluded

- `feat/dock-preview-productization-ab002` (`e8092b0a`, roadmap A01 — native PipeWire live window previews).
- `test/installed-runtime-ab002` (`2aae4c79`, roadmap F09 — installed-runtime test harness pending lean-payload alignment).

---

### Validation Summary (Static, Automated & Native Build)

All automated checks executed with runtime opt-ins disabled (`QS_KDE_OFFSCREEN_TESTS`, `QS_KDE_WAYLAND_RIG_TESTS`, `QS_KDE_LIVE_SESSION_TESTS`, `QS_KDE_ALLOW_LEGACY_RIG` unset):

- **Full safe-by-default discovery (`python3 -m unittest discover -s tests`):** Ran 638 tests — **595 passed, 43 skipped (runtime opt-in), 0 failed, 0 errors** (exit 0).
- **Rush supervisor suite (`python3 -m unittest discover -s tools/rush/tests`):** **42 passed, 0 skipped, 0 failed, 0 errors** (exit 0).
- **QML static lint:** Qt 6.12.1 `/usr/lib/qt6/bin/qmllint` and `/usr/bin/qmllint` exited 0 on `shell.qml` and all changed QML files; repo-wide Qt 6 `qmllint --bare` scan reported zero syntax errors.
- **Native KWin bridge build (Release, CMake 4.5.2, GCC 16.2.1, Qt 6.12.1):** Fresh out-of-tree compile/link succeeded cleanly for both gitignored `.so` artifacts:
  - `services/kwin/bridge/libkwineventbridgeplugin.so` (`RUNPATH=$ORIGIN`, links sibling `libkwineventbridge.so`)
  - `services/kwin/bridge/libkwineventbridge.so` (UTF-16LE `__PLUGIN_PROTOCOL__`, `kwin-owner-replaced`, `no-snapshot`; matching `/usr/bin/quickshell`'s `/usr/lib/libQt6*.so.6` and `Qt_6.12` ABI; zero missing dynamic dependencies; `bridge_binaries_are_current() == True`).
  - Binaries remain gitignored and are not committed.

---

### Unverified Runtime Behavior & Pending Human Acceptance

- **Compile/link ≠ runtime load:** Successful native bridge compilation and ELF/ABI verification do not establish runtime QML plugin loading in Quickshell.
- **Deferred runtime suites:** Offscreen QML probes (`QS_KDE_OFFSCREEN_TESTS=1`), nested `kwin_wayland --virtual` rigs (`QS_KDE_WAYLAND_RIG_TESTS=1`), and live-session D-Bus tests (`QS_KDE_LIVE_SESSION_TESTS=1`) were not executed during integration.
- **Pending real-hardware acceptance:** Bar/dock startup, fixed and autohide input, single-click single-action behavior, launcher search/launch, window switching/minimize/close, virtual desktop selection, audio & multi-display brightness controls, notifications & tray, async theme selection & persistence, native `LogoutPrompt` display & cancellation, multi-monitor behavior, shell restart, and controlled suspend/resume.

See [CHANGELOG.md](../../CHANGELOG.md), [docs/INSTALLATION.md](../INSTALLATION.md), and [docs/development/AB003_FINAL_INTEGRATION_REPORT.md](../development/AB003_FINAL_INTEGRATION_REPORT.md) for complete evidence and maintainer runtime handoff instructions.

**We do not break userspace.**
