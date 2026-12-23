# AB-003 Native UI Safety — Implementation & Verification Report

- **Project:** `SnTR370/quickshell-kde`
- **Worktree:** `~/Projects/quickshell-kde-native-ui-safety-ab003`
- **Branch:** `fix/native-ui-safety-ab003`
- **Starting SHA:** `62758983a913da8e222dc7699372eddf26f10953`
- **Date:** 2026-12-23
- **Validation Scope:** Safe-by-default static, pure Node `vm`, mock/fixture, and `qmllint` verification only (`QS_KDE_OFFSCREEN_TESTS`, `QS_KDE_WAYLAND_RIG_TESTS`, and `QS_KDE_LIVE_SESSION_TESTS` all disabled; zero host D-Bus calls or live session actions).

---

## 1. Independently Confirmed Findings

### Finding 1 — Unconfirmed Direct Power Actions (`S1`)
Inspected all shell QML/JS files across `modules/`, `services/`, `components/`, and `shell.qml`. Confirmed three user-facing destructive session entry points were bypassing KDE's confirmation greeter by invoking `org.kde.Shutdown` directly via `Quickshell.execDetached`:

1. `modules/bar/PowerPopup.qml` (previously L109, L147, L186): invoked `org.kde.Shutdown.logout`, `logoutAndReboot`, and `logoutAndShutdown` directly despite ellipsis labels (`Restart...`, `Shut Down...`), with no `QUICKSHELL_TEST_MODE` or `dryRun` guard on any button.
2. `modules/controlcenter/SessionRow.qml` (previously L64, L74, L84): passed direct `org.kde.Shutdown` commands into `dispatchSessionAction(action, cmd)` and executed them via fire-and-forget `Quickshell.execDetached`.
3. `modules/launcher/LauncherWindow.qml` (previously L269, L276, L284): invoked `org.kde.Shutdown` directly via `Quickshell.execDetached`, with no `QUICKSHELL_TEST_MODE` or `dryRun` guard.

No other user-facing logout, reboot, or shutdown entry points exist in the shell.

### Finding 2 — `ThemeService` Startup & Rapid-Selection Race (`T1`)
Inspected `services/theme/ThemeService.qml` and `tests/test_theme_service.py`:

- `Component.onCompleted` invoked `selectTheme("breeze-dark")` concurrently with `JsonStore` loading `theme_config.json`.
- Both startup paths and rapid consecutive selections shared a single `Process` (`themeReader` running `cat`) with mutable `targetThemeId` and `buf` properties and no request identity or serialization.
- Re-entering `selectTheme()` while `themeReader.running` was `true` overwrote `targetThemeId`, cleared `buf`, and did not restart the active `Process`, causing the first read to either corrupt JSON or apply the default theme under the configured theme's name while dropping the configured theme load.

### Finding 3 — Fragile URL-to-Path Conversion in `ThemeService.qml` (`N4`, Scoped to Changed Files)
`services/theme/ThemeService.qml` previously contained two `Qt.resolvedUrl(...).toString().replace(/^file:\/\//, "")` conversions (for `config/theme_config.json` fallback and `themes/<id>.json`). Because `Qt.resolvedUrl().toString()` percent-encodes filesystem spaces as `%20`, installation paths containing spaces fail to open on disk.

---

## 2. Source References

- **KDE `org.kde.LogoutPrompt` verification (static, no live D-Bus activation):**
  - `/usr/share/dbus-1/services/org.kde.LogoutPrompt.service` (`Name=org.kde.LogoutPrompt`, `Exec=/usr/lib/ksmserver-logout-greeter`)
  - `/usr/share/dbus-1/services/org.kde.Shutdown.service` (`Name=org.kde.Shutdown`, `Exec=/usr/bin/plasma-shutdown`)
  - Embedded Qt D-Bus adaptor introspection metadata in `/usr/lib/ksmserver-logout-greeter`:
    - Interface `org.kde.LogoutPrompt`, object path `/LogoutPrompt`
    - Exact methods: `promptAll`, `promptLogout`, `promptReboot`, `promptShutDown` (note capital `D` in `promptShutDown`)
  - KDE Plasma `plasma-workspace` (`ksmserver/greeter`, `LogoutPromptAdaptor` / `org.kde.LogoutPrompt.xml`) documentation and prior independent review (`QS-KDE-SONNET-INDEPENDENT-REVIEW.md`, §3 `S1`).
- **Quickshell native API verification (local installed types + docs):**
  - `/usr/lib/qt6/qml/Quickshell/Io/quickshell-io.qmltypes` (`Process`, `FileViewInternal`, `FileViewError`: `Success`, `Unknown`, `FileNotFound`, `PermissionDenied`, `NotAFile`)
  - `/usr/lib/qt6/qml/Quickshell/Io/FileView.qml` (`preload`, `blockLoading`, `blockAllReads`, `printErrors`, `watchChanges`, `path`, `text()`, `reload()`)
  - `/usr/lib/qt6/qml/Quickshell/quickshell-core.qmltypes` (`Quickshell.shellDir`, `Quickshell.shellPath(QString path)`)
- **Repository files inspected:**
  - `AGENTS.md`, `CLAUDE.md`, `tests/qs_test_env.py`, `tests/test_safety_defaults.py`, `tests/test_isolation_contract.py`
  - `modules/bar/PowerPopup.qml`, `modules/bar/PowerButton.qml`, `modules/controlcenter/SessionRow.qml`, `modules/controlcenter/test_controlcenter.py`, `modules/launcher/LauncherWindow.qml`
  - `services/theme/ThemeService.qml`, `services/theme/Theme.qml`, `services/core/JsonStore.qml`, `services/kwin/KWinService.qml`, `tests/test_theme_service.py`

---

## 3. Implementation Choices

### Task 1 — Native KDE Power Confirmation (`4be9214`)
- **Pure dispatch & fail-closed logic (`services/core/SessionActions.js`):**
  - Maps `logout` -> `org.kde.LogoutPrompt.promptLogout`, `reboot` -> `org.kde.LogoutPrompt.promptReboot`, `shutdown` -> `org.kde.LogoutPrompt.promptShutDown` on service `org.kde.LogoutPrompt`, path `/LogoutPrompt`.
  - Defense-in-depth `isDirectShutdownCommand()` detector prevents any `org.kde.Shutdown` / `logoutAndReboot` / `logoutAndShutdown` / `poweroff` command from ever being constructed or dispatched.
  - Unified `isTestMode(testModeEnv, dryRun)` enforces both `QUICKSHELL_TEST_MODE=1` and `dryRun: true` across all session actions (`logout`, `reboot`, `shutdown`, `lock`, `settings`, `suspend`, `hibernate`).
  - `handleConfirmationOutcome()` and `formatFailureFeedback()` fail closed on any non-zero exit code, abnormal exit status, timeout, or missing helper with clear user-facing summary/body feedback and **zero** fallback to immediate shutdown/reboot.
- **Singleton process owner (`services/core/SessionService.qml`):**
  - Narrowly scoped singleton registered in `services/qmldir` and `services/core/qmldir`.
  - Runs confirmation dispatch via a `Quickshell.Io.Process` instead of fire-and-forget `execDetached`, so closing `PowerPopup`, `ControlCenter`, or `LauncherWindow` on click does not destroy the process before completion or failure is observed.
  - Handles `onExited`, a 5 s watchdog `promptTimeoutTimer`, and `QProcess::FailedToStart` (`onRunningChanged` deferred by one event-loop tick via `Qt.callLater` so synchronous `runningChanged`-before-`exited` ordering cannot misclassify a clean exit).
  - On failure, records `lastErrorAction` / `lastErrorSummary` / `lastError`, emits `actionFailed`, logs via `Log.error`, and fires a best-effort `notify-send -u critical` alert only when not in test mode / dry-run.
  - Preserves `KWinService.lockSession()` (`lock`) and `KWinService.toggleKdeSettings("")` (`settings`) without modifying `KWinService.qml` or `NotificationService.qml`.
- **UI entry points:**
  - `modules/bar/PowerPopup.qml`: routes `lock`, `logout`, `reboot`, `shutdown` through `triggerSessionAction()` -> `SessionService.dispatch(action, root.dryRun)`; adds `dryRun`, `sessionActionRequested`, `"Log Out..."` ellipsis consistency, and an inline fail-closed error banner bound to `SessionService.lastError`.
  - `modules/controlcenter/SessionRow.qml`: routes `settings`, `lock`, `logout`, `reboot`, `shutdown` through `SessionService.dispatch(action, root.dryRun)`, removing arbitrary command execution and all `org.kde.Shutdown` references.
  - `modules/launcher/LauncherWindow.qml`: adds `dryRun` and `sessionActionRequested`; routes footer `lock`, `logout`, `reboot`, `shutdown` through `dispatchSessionAction()` -> `closeLauncher()` + `SessionService.dispatch(action, root.dryRun)`.

### Task 2 — `ThemeService` Startup Consistency (`4996277`, `6e5693d`)
- **Authoritative single-flight state machine (`services/theme/ThemeLoader.js`):**
  - Assigns every accepted request a monotonic `requestId` and tracks `latestRequestId`, `desiredThemeId`, single-flight `inFlight`, and coalesced `pending`.
  - Enforces startup priority (`user > config > default`): late `"default"` never overrides an already-requested `"config"` or `"user"` theme; late startup `"config"` never overrides an explicit `"user"` selection; startup `"config"` matching an already in-flight or already applied `"default"` theme coalesces without a redundant disk read.
  - Enforces single-flight ownership: while a read is active, new requests supersede via `pending` without mutating the active reader mid-flight; when `inFlight` settles, superseded completions (success or failure) are discarded without touching `Theme`, and `pending` starts immediately.
  - Rejects stale/out-of-order completions whose `requestId !== inFlight.requestId`.
  - Validates parsed JSON (non-empty plain object containing at least one recognized theme token) and normalizes `data.id` to the requested theme id so user-defined themes (including those omitting `id`) apply with exact final theme identity.
  - Preserves the active applied theme on missing/unreadable/invalid theme switches; recovers automatically to `breeze-dark` if a cold-start configured theme fails after superseding the initial default load (guarded against infinite loops if `breeze-dark` itself fails).
- **Non-blocking `FileView` integration (`services/theme/ThemeService.qml`):**
  - Replaces `Process("cat")` with a single read-only `FileView` (`preload: true`, `blockLoading: false`, `blockAllReads: false`, `watchChanges: false`, `printErrors: false`), eliminating subprocess spawning and blocking reads while keeping strict single-flight request ownership in `ThemeLoader`.
  - Handles same-path reloads explicitly (`if (themeFileView.path === req.path) themeFileView.reload(); else themeFileView.path = req.path;`).
  - Preserves `isValidThemeId` strict charset/traversal validation, user-defined theme support (no built-in allowlist restriction), `Theme.applyTheme`, and `JsonStore` persistence/recovery completely unchanged.

### Task 3 — Scoped `Quickshell.shellPath` Cleanup (`4996277`)
- Limited strictly to the two URL-stripping sites in `services/theme/ThemeService.qml`:
  - `fallbackPath` (`config/theme_config.json`)
  - Theme file path (`themes/<id>.json`)
- Both now resolve through `ThemeLoader.resolveShellFilePath()` backed by `Quickshell.shellPath(rel)`, returning plain unencoded filesystem paths that handle spaces cleanly and preserve symlinked installation roots (with a proper `decodeURIComponent` URL fallback if `shellPath` is unavailable).
- Left `SystemClock` alternatives, `DesktopEntries`, `JsonStore`, `ConfigService`, and all `StdioCollector` call sites untouched.

---

## 4. Native API Compatibility Considerations

- **KDE `org.kde.LogoutPrompt`:** Method name `promptShutDown` uses a capital `D` in Plasma 6 (`ksmserver-logout-greeter`); using lowercase `promptShutdown` would fail with D-Bus `UnknownMethod`. Verified directly against the installed binary's embedded XML interface.
- **Quickshell `Process` signal ordering:** `Process` does not emit `exited` on `QProcess::FailedToStart`, and `runningChanged` may precede `exited` on normal completion. Deferring the `!running && !exitedHandled` check via `Qt.callLater` handles both cases deterministically without relying on signal emission order.
- **Quickshell `FileView`:** `FileView.loaded()` and `FileView.loadFailed(error)` carry no path or request identifier, and assigning `path` to its current string is a no-op. Single-flight ownership in `ThemeLoader` + explicit `reload()` on same-path requests guarantees unambiguous completion matching without resorting to `blockLoading: true`.
- **Quickshell `shellPath` under symlinks:** In Quickshell 0.3.0+, `shellDir`/`shellPath` preserve the launched symlink path (e.g., an active Arena symlink) without canonicalizing away the symlink, so theme and fallback config reads resolve through the active root even with spaces in either the symlink or target path. Throwaway probe workspaces that symlink top-level directories must also include `"themes"` (updated in `tests/test_theme_service.py`).

---

## 5. Tests and Exact Results

All validation ran in safe-by-default mode with zero runtime opt-ins (`QS_KDE_OFFSCREEN_TESTS`, `QS_KDE_WAYLAND_RIG_TESTS`, `QS_KDE_LIVE_SESSION_TESTS` unset) and zero live D-Bus/session execution:

1. **Power confirmation suite (`tests/test_power_confirmation.py` + `tests/test_controlcenter_module.py` + `tests/test_safety_defaults.py`):**
   - Command: `python3 -m unittest -v tests.test_power_confirmation tests.test_controlcenter_module tests.test_safety_defaults`
   - Result: `Ran 44 tests — OK (skipped=1)` (1 opt-in ControlCenter offscreen probe skipped by default).
   - Verified: exact `promptLogout` / `promptReboot` / `promptShutDown` commands, fail-closed handling on missing/throwing/non-zero/crashed confirmation service with clear feedback and zero `org.kde.Shutdown` fallback, concurrent prompt guard, `QUICKSHELL_TEST_MODE=1` and `dryRun: true` isolation across all actions, preservation of `lock`/`settings`/`suspend`/`hibernate`, static wiring across all three UI entry points, repo-wide absence of `org.kde.Shutdown` in shell QML, and `qmllint`.

2. **ThemeService consistency & `shellPath` suite (`tests/test_theme_service.py` + `tests/test_json_store.py` + `tests/test_isolation_contract.py`):**
   - Command: `python3 -m unittest -v tests.test_theme_service tests.test_json_store tests.test_safety_defaults`
   - Result: `Ran 38 tests — OK (skipped=2)` (2 opt-in offscreen suites skipped by default).
   - Command: `python3 -m unittest tests.test_isolation_contract tests.test_theme_service`
   - Result: `Ran 23 tests — OK (skipped=2)`.
   - Verified: delayed default load followed by configured theme load, rapid consecutive selections, out-of-order and stale/superseded completions, invalid theme files (malformed JSON, empty, array/null/scalar, missing tokens), missing file (`FileNotFound`), failed read (`PermissionDenied`), cold-start recovery to `breeze-dark` without infinite looping, user-defined theme id validation and identity normalization, startup priority & coalescing, all 4 shipped `themes/*.json`, and real filesystem tests with directories containing spaces and symlinked installation roots (including symlink retargeting).

3. **Full safe-by-default repository discovery:**
   - Command: `python3 -m unittest discover -s tests`
   - Result: `Ran 477 tests in 20.589s — OK (skipped=42)` (up from baseline 452 tests; +25 new safe-by-default tests; 0 failures, 0 errors).

4. **Static QML linting:**
   - Command: `qmllint shell.qml services/core/SessionService.qml services/theme/ThemeService.qml modules/bar/PowerPopup.qml modules/controlcenter/SessionRow.qml modules/launcher/LauncherWindow.qml`
   - Result: exit code `0`, zero warnings/errors.

---

## 6. Remaining Runtime Uncertainty (`UNVERIFIED`)

The following runtime behaviors were intentionally **not** executed during this mission and remain **UNVERIFIED** until the maintainer performs controlled validation on a Plasma session:

1. **Interactive KDE `org.kde.LogoutPrompt` dialog behavior:** Real D-Bus activation of `ksmserver-logout-greeter`, visual display of the logout/restart/shutdown countdown confirmation dialogs, and cancellation behavior on the target Plasma 6 desktop.
2. **Real failure-mode notification display:** Visual appearance of `notify-send -u critical` feedback and the inline `PowerPopup` error banner when `org.kde.LogoutPrompt` is unavailable or returns a D-Bus error.
3. **Live `FileView` + `Quickshell.shellPath` runtime execution:** Real Quickshell offscreen/desktop execution of `ThemeService.qml` reading themes from an installation directory containing spaces and across a live Arena symlinked root.

---

## 7. Files Changed

- `services/core/SessionActions.js` *(new)* — Pure KDE `LogoutPrompt` command builder, test-mode/dry-run guard, fail-closed dispatcher, and outcome/feedback formatter.
- `services/core/SessionService.qml` *(new)* — Singleton session dispatcher owning the `qdbus6` confirmation `Process`, watchdog timeout, `FailedToStart` guard, and fail-closed feedback reporting.
- `services/core/qmldir` — Registers `singleton SessionService`.
- `services/qmldir` — Registers `singleton SessionService`.
- `modules/bar/PowerPopup.qml` — Routes session actions through `SessionService.dispatch`, adds `dryRun`/`sessionActionRequested` and inline failure banner.
- `modules/controlcenter/SessionRow.qml` — Routes session actions through `SessionService.dispatch`, removes direct `org.kde.Shutdown` calls.
- `modules/launcher/LauncherWindow.qml` — Routes footer session actions through `SessionService.dispatch`, adds `dryRun`/`sessionActionRequested`.
- `modules/controlcenter/test_controlcenter.py` — Updates dry-run probe calls and adds static ban on `org.kde.Shutdown` in controlcenter QML.
- `tests/test_power_confirmation.py` *(new)* — Node `vm` behavioral tests, repo-wide static safety contracts, three-entry-point wiring checks, and `qmllint`.
- `services/theme/ThemeLoader.js` *(new)* — Pure authoritative request-ownership state machine, theme JSON validator/normalizer, and `shellPath` resolver.
- `services/theme/ThemeService.qml` — Uses `ThemeLoader` + single non-blocking `FileView` + `Quickshell.shellPath`, preserving `JsonStore` and validation gates.
- `tests/test_theme_service.py` — Adds deterministic startup race, rapid selection, out-of-order/superseded, invalid/missing/failed read, recovery, user-defined theme, and spaces/symlink root tests.
- `docs/development/AB003_NATIVE_UI_SAFETY_REPORT.md` *(new)* — This verification report.

---

## 8. Final Commit SHAs (`fix/native-ui-safety-ab003`)

- Starting baseline: `62758983a913da8e222dc7699372eddf26f10953`
- **Power confirmation safety:** `4be92143d3253aec3ee02a360f8bcf50de04a164` — `fix(session): route power actions through native KDE LogoutPrompt`
- **ThemeService consistency & scoped `shellPath`:** `49962771b38bdd2ada0430d76427b3cb2830d85e` — `fix(theme): enforce request ownership with async FileView and shellPath`
- **Test fixture isolation-AST hygiene:** `6e5693d1de531fcefcd730ae992217bbc2d93761` — `test(theme): avoid isolation AST command false positive in fixture dir name`
- **Deliverable report:** committed immediately after this file write on `fix/native-ui-safety-ab003` (`docs(ab003): add native UI safety verification report`).
