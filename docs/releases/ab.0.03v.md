## ab.0.03v — Third Unified Development Pre-Release (Alpha/Beta)

KDE-native. Composable. Userspace-first.

> **Pre-release notice:** Experimental alpha/beta pre-release (`ab.0.03v`), published from the completed AB-003 integration candidate (`integration/ab-003`) on baseline [`a.b-0.02v`](https://github.com/SnTR370/quickshell-kde/releases/tag/a.b-0.02v) (`62758983`). **This is not a certified daily-driver release.** Evaluate it in a controlled KDE Plasma 6 / KWin Wayland session without altering your existing Plasma setup.

`ab.0.03v` adopts the repository's new release naming convention; historical releases and tags (`a.b-0.02v`, `a.b-0.01v`, `v0.1.0-beta.1`) remain unchanged.

This pre-release integrates all four authorized Operation AB-003 submissions — Service Regressions, Native UI Safety, KWin Bridge Reliability, and Arena Installer v0.2 with Process-Crash Recovery — plus two minimal integration fixes found during verification.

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

- `feat/dock-preview-productization-ab002` (`e8092b0a`, roadmap A01 — native PipeWire live window previews; live preview is not included).
- `test/installed-runtime-ab002` (`2aae4c79`, roadmap F09 — installed-runtime test harness pending lean-payload alignment).

---

### Packaging & Evaluation

This pre-release is published as a **source release** (git tag `ab.0.03v` and GitHub source archives). No compiled `.so` binaries or runtime logs are attached or committed.

```sh
git clone --branch ab.0.03v https://github.com/SnTR370/quickshell-kde.git
cd quickshell-kde
python3 installer/arena_installer.py doctor
./install.sh --dry-run
```

For full runtime dependencies, optional local bridge build instructions (`services/kwin/bridge/README.md`), and recovery commands, see [docs/INSTALLATION.md](https://github.com/SnTR370/quickshell-kde/blob/ab.0.03v/docs/INSTALLATION.md) and [installer/README.md](https://github.com/SnTR370/quickshell-kde/blob/ab.0.03v/installer/README.md).

---

### Verified Integration Results

All automated checks executed with runtime opt-ins disabled (`QS_KDE_OFFSCREEN_TESTS`, `QS_KDE_WAYLAND_RIG_TESTS`, `QS_KDE_LIVE_SESSION_TESTS`, `QS_KDE_ALLOW_LEGACY_RIG` unset):

- **All four authorized submissions integrated** (`417216bc`, `228bb6f8`, `53416bf6`, `82c72991`, plus integration fixes `8343ff07`).
- **595 main tests passed, 43 skipped, zero failures** (`python3 -m unittest discover -s tests`: 638 ran, 43 runtime opt-in skips, 0 failures, 0 errors).
- **42 RUSH tests passed** (`python3 -m unittest discover -s tools/rush/tests`: 42 passed, 0 skipped, 0 failures, 0 errors).
- **Both bridge shared libraries compiled and linked** (`services/kwin/bridge/libkwineventbridgeplugin.so` with `RUNPATH=$ORIGIN` and `services/kwin/bridge/libkwineventbridge.so`, Release build against Qt 6.12.1; binaries remain gitignored and are not distributed as release assets).
- **QML syntax validation passed** (Qt 6.12.1 `/usr/lib/qt6/bin/qmllint` and `/usr/bin/qmllint` exited 0 on `shell.qml` and all changed QML files; repo-wide Qt 6 `qmllint --bare` scan reported 0 syntax errors).

---

### Maintainer Runtime Observations

Observed during controlled pilot evaluation on KDE Plasma 6 / KWin Wayland:

- Shell starts successfully.
- Fixed dock input works.
- Basic autohide and intellihide work.
- No duplicate application launches observed.
- Window management, audio and brightness work.
- Both monitors are positioned correctly.
- Theme/settings persistence works when reusing the same pilot configuration directory.

---

### Known Limitations

- **Not a certified daily-driver release:** this is an experimental alpha/beta pre-release.
- **Native bridge runtime load failure:** the locally compiled native KWin event bridge plugin failed to load at runtime; snapshot fallback was used.
- **Qt patch-version mismatch:** host Quickshell reports a Qt patch-version mismatch.
- **UI and interaction defects:** popup dismissal, duplicate OSD, minimize-animation target, floating bar, and wheel activation issues were observed.
- **Live preview is not included:** native PipeWire live window previews (`feat/dock-preview-productization-ab002`) remain excluded from `ab.0.03v`.
- **Mixed application themes in isolated pilot environment:** mixed application themes were observed under the isolated pilot environment; root cause is not yet confirmed.
- **Deferred automated runtime suites & operational scope:** opt-in automated runtime suites (`QS_KDE_OFFSCREEN_TESTS=1`, `QS_KDE_WAYLAND_RIG_TESTS=1`, `QS_KDE_LIVE_SESSION_TESTS=1`) were not executed during integration; Arena Installer v0.2 recovery covers process crashes rather than power-loss durability; automated CI and real desktop screenshots remain pending.

---

See [CHANGELOG.md](https://github.com/SnTR370/quickshell-kde/blob/ab.0.03v/CHANGELOG.md), [docs/INSTALLATION.md](https://github.com/SnTR370/quickshell-kde/blob/ab.0.03v/docs/INSTALLATION.md), and the historical [AB-003 Final Integration Report](https://github.com/SnTR370/quickshell-kde/blob/ab.0.03v/docs/development/AB003_FINAL_INTEGRATION_REPORT.md) for complete evidence.

**Full Changelog:** https://github.com/SnTR370/quickshell-kde/compare/a.b-0.02v...ab.0.03v

**We do not break userspace.**
