# AB-003 Native UI Safety — Implementation & Independent Review Remediation Report

- **Project:** `SnTR370/quickshell-kde`
- **Worktree:** `~/Projects/quickshell-kde-native-ui-safety-ab003`
- **Branch:** `fix/native-ui-safety-ab003`
- **Starting SHA:** `62758983a913da8e222dc7699372eddf26f10953`
- **Date:** 2026-12-23
- **Validation Scope:** Safe-by-default static, pure Node `vm`, filesystem fixture, and `qmllint` verification only (`QS_KDE_OFFSCREEN_TESTS`, `QS_KDE_WAYLAND_RIG_TESTS`, and `QS_KDE_LIVE_SESSION_TESTS` all disabled; zero host D-Bus calls, zero live session/power/notification actions).

---

## 1. Independently Confirmed Findings (Initial Pass)

1. **Unconfirmed Direct Power Actions (`S1`):** `modules/bar/PowerPopup.qml`, `modules/controlcenter/SessionRow.qml`, and `modules/launcher/LauncherWindow.qml` invoked `org.kde.Shutdown` directly via `Quickshell.execDetached`. `PowerPopup.qml` and `LauncherWindow.qml` lacked `QUICKSHELL_TEST_MODE` / `dryRun` guards.
2. **`ThemeService` Startup & Rapid-Selection Race (`T1`):** Concurrent default `breeze-dark` load and async `JsonStore` configured-theme load shared one unserialized `Process("cat")` with mutable `targetThemeId`/`buf`, allowing stale loads to drop or overwrite newer selections.
3. **Fragile URL-to-Path Conversion (`N4`, Scoped):** `services/theme/ThemeService.qml` had two `Qt.resolvedUrl(...).toString().replace(/^file:\/\//, "")` sites that fail on installation paths containing spaces (`%20`).

---

## 2. Independent Review Findings & Targeted Remediation

The independent review accepted the core architecture (`org.kde.LogoutPrompt` routing, shared `SessionService`, single-flight `ThemeLoader`, async read-only `FileView`, scoped `Quickshell.shellPath`, untouched `JsonStore`) and required four targeted remediations, all resolved below:

### Review Finding 1 — Eager Persistence in `ThemeService.saveThemeSelection()` (`76cd6c6`)
- **Defect:** `saveThemeSelection()` called `themeConfigStore.save()` immediately after initiating the asynchronous read, allowing a missing, invalid, unreadable, or superseded theme ID to be persisted as `activeTheme`.
- **Remediation:**
  - Separated requested (`requestedThemeId` / `desiredThemeId`), validated/applied (`appliedThemeId`), and persisted (`persistedThemeId`) states in `services/theme/ThemeLoader.js` and `services/theme/ThemeService.qml`.
  - Carried explicit `persist: boolean` intent per request (`only` set `true` for `saveThemeSelection()`; strictly `false` for `selectTheme()`, startup `"default"`, `"config"`, and `"recovery"`).
  - Removed immediate `themeConfigStore.save(...)` from `saveThemeSelection()`. Persistence now runs in `_handleReadCompletion()` strictly **after** `completeRead()` returns `kind === "apply"` with `shouldPersist === true` and `Theme.applyTheme(res.themeData)` succeeds without error.
  - Failed reads, invalid theme JSON/tokens, superseded save requests, plain `selectTheme()` calls, and automatic startup/recovery fallbacks never persist.
  - Preserved `JsonStore.qml` untouched; tracked `persistedThemeId` via `themeConfigStore.onLoadedValue` and `onSavedValue`.

### Review Finding 2 — Missing Token Type Validation in `ThemeLoader.parseThemeJson()` (`76cd6c6`)
- **Defect:** `parseThemeJson()` only checked for presence of a recognized key, accepting malformed values such as `{"background": true}` and `{"radiusSmall": "not-a-number"}`.
- **Remediation:**
  - Inspected `services/theme/Theme.qml` (`applyTheme(data)`) and validated every **supplied** token against its actual QML property type before marking a theme valid:
    - 17 consumed color tokens (`background`..`info`): non-empty string matching `#RGB`/`#RGBA`/`#RRGGBB`/`#AARRGGBB`, bounded `rgb()`/`rgba()`, or standard Qt/SVG named color keywords (`transparent`, `white`, etc.).
    - Radius tokens (`radiusSmall`, `radiusMedium`, `radiusLarge`, optional `radiusFull`): finite non-negative `number` (`typeof v === "number" && isFinite(v) && v >= 0`).
    - Typography tokens (`fontFamily`, `fontFamilyMono`): non-empty trimmed `string`.
    - Optional metadata (`id`, `name`) validated when supplied.
  - Preserved valid partial and user-defined themes (no mandatory complete schema; unknown extra metadata keys tolerated; at least one valid consumed token required).

### Review Finding 3 — Session Outcome Semantics & Stale Callback Ownership (`384de43`)
- **Defect:** `SessionService` emitted `actionConfirmed` on `qdbus6` exit 0 (overclaiming user confirmation), framed watchdog timeout as safe cancellation (untruthful when KDE may have received the call), and lacked per-request ownership across `promptTimeoutTimer`, `Process.onExited`, and the deferred `Qt.callLater` `FailedToStart` check (allowing an old callback to settle a newer request).
- **Remediation:**
  - Strictly separated outcome states in `services/core/SessionActions.js` and `services/core/SessionService.qml`:
    - `"dispatched"` (`actionDispatched(action, dryRun)`)
    - `"dry-run"` (`actionDispatched(action, true)`)
    - `"acknowledged"` (`promptAcknowledged(action)` — D-Bus call exited 0; does not claim user confirmed)
    - `"failed"` (`actionFailed(action, summary, detail)` — definite local/D-Bus error; no fallback)
    - `"timeout-unknown"` (`promptTimedOut(action, summary, detail)` — truthful timeout feedback stating KDE may still display/handle the prompt, not retrying automatically, no fallback)
  - Removed `actionConfirmed`.
  - Added monotonic `requestId` ownership (`createPromptState()`, `beginPromptRequest()`, `settlePromptRequest()` in `SessionActions.js`, paired with `promptProc.activeRequestId` and `promptTimeoutTimer.requestId` in `SessionService.qml`). All three callbacks (`promptTimeoutTimer.onTriggered`, `promptProc.onExited`, and `Qt.callLater` inside `onRunningChanged`) bind their request ID and are rejected both at QML guard level and inside `settlePromptRequest()` if stale.
  - Preserved zero automatic retries, zero `org.kde.Shutdown` fallbacks, and full `QUICKSHELL_TEST_MODE=1` / `dryRun` isolation.

### Review Finding 4 — Validation Honesty & `FileView` QML-to-JS Boundary
- **Static evidence inspected:**
  - `/usr/lib/qt6/qml/Quickshell/Io/quickshell-io.qmltypes`: `FileViewInternal` exports parameterless `loaded()`, `loadFailed(qs::io::FileViewError::Enum)`, `reload()`, `operationFinished()`, and properties `__path`, `__preload`, `__blockLoading`, `__blockAllReads`, `__printErrors`, `watchChanges`.
  - `/usr/lib/qt6/qml/Quickshell/Io/FileView.qml`: `onPathChanged` forwards `__printErrors`, `__path`, and `__preload`; `text()` reads `__text`.
  - Installed `/usr/bin/quickshell` static metadata confirms `qs::io::FileView`, `FileViewReader`, `FileViewOperation`, `operationFinished`, and `loadFailed`.
  - **Hardening applied at QML boundary (`76cd6c6`):** `themeFileView.onLoaded` and `onLoadFailed` immediately clear `themeFileView.activeRequestId = 0` before settling, preventing a duplicate signal from re-entering with a stale ID. Single-flight ownership is retained because `FileView` signals carry no path or request identifier.
- **Explicit separation of evidence tiers:**
  - **Proven (static / pure JS / filesystem fixtures):**
    - `SessionActions.js` command construction, outcome separation, stale-callback rejection, fail-closed feedback, and test-mode/dry-run guards (Node `vm`).
    - `ThemeLoader.js` single-flight ordering, supersession, token type validation, deferred persistence gating, recovery, and `resolveShellFilePath` with real temp dirs containing spaces and real symlinks (Node `vm` + Python `os.symlink`).
    - Static QML contracts (`qmllint` exit 0, repo-wide absence of `org.kde.Shutdown`, `ThemeService.qml` / `SessionService.qml` / UI entry-point wiring, AST test-isolation safety).
  - **NOT proven by these tests (requires runtime validation):**
    - Real Quickshell C++ `FileViewReader`/`FileViewOperation` callback delivery (`loaded` / `loadFailed` / same-path `reload()`) in a live Qt event loop.
    - Real Quickshell `Process` signal emission (`started`, `exited`, `runningChanged`) under `qdbus6`.
    - Live KDE `org.kde.LogoutPrompt` greeter dialog behavior and live `notify-send` rendering.

---

## 3. Source References

- `/usr/share/dbus-1/services/org.kde.LogoutPrompt.service` (`Exec=/usr/lib/ksmserver-logout-greeter`)
- `/usr/share/dbus-1/services/org.kde.Shutdown.service` (`Exec=/usr/bin/plasma-shutdown`)
- Embedded Qt D-Bus XML in `/usr/lib/ksmserver-logout-greeter` (`org.kde.LogoutPrompt`, `/LogoutPrompt`: `promptAll`, `promptLogout`, `promptReboot`, `promptShutDown`)
- `/usr/lib/qt6/qml/Quickshell/Io/quickshell-io.qmltypes` and `/usr/lib/qt6/qml/Quickshell/Io/FileView.qml`
- `/usr/lib/qt6/qml/Quickshell/quickshell-core.qmltypes` (`Quickshell.shellDir`, `Quickshell.shellPath(QString)`)
- `AGENTS.md`, `CLAUDE.md`, `services/theme/Theme.qml`, `services/core/JsonStore.qml`

---

## 4. Regression Tests, Commands, and Exact Results

All commands executed with runtime opt-ins disabled (no `QS_KDE_OFFSCREEN_TESTS`, `QS_KDE_WAYLAND_RIG_TESTS`, or `QS_KDE_LIVE_SESSION_TESTS`):

| Command | Passed | Failed | Skipped | Exit |
| :--- | :---: | :---: | :---: | :---: |
| `python3 -m unittest -v tests.test_theme_service tests.test_json_store tests.test_isolation_contract` | 27 | 0 | 3 *(offscreen opt-in)* | 0 |
| `python3 -m unittest tests.test_power_confirmation tests.test_controlcenter_module tests.test_safety_defaults tests.test_isolation_contract` | 53 | 0 | 2 *(offscreen opt-in)* | 0 |
| `python3 -m unittest discover -s tests` | 438 | 0 | 42 *(runtime opt-in)* | 0 |
| `qmllint shell.qml services/core/SessionService.qml services/theme/ThemeService.qml modules/bar/PowerPopup.qml modules/controlcenter/SessionRow.qml modules/launcher/LauncherWindow.qml` | 6 files | 0 | 0 | 0 |

Total discovered test count: **480 tests** (438 passed, 0 failed, 42 skipped; +28 safe-by-default tests over baseline 452).

---

## 5. Remaining Runtime Uncertainties (`UNVERIFIED`)

1. **Interactive KDE `org.kde.LogoutPrompt` greeter:** Real D-Bus activation of `ksmserver-logout-greeter`, logout/reboot/shutdown dialog display, countdown, and cancellation on live Plasma 6.
2. **Real `qdbus6` / `Process` failure & timeout behavior:** Actual Qt `QProcess::FailedToStart`, non-zero D-Bus error, 5 s watchdog termination, and live `notify-send` + inline `PowerPopup` feedback rendering.
3. **Real Quickshell `FileView` + `Quickshell.shellPath` execution:** Real C++ `FileView` `onLoaded`/`onLoadFailed`/`reload()` callback firing and live symlinked-root / space-in-path resolution in Quickshell 0.3.2 (including `QS_KDE_OFFSCREEN_TESTS=1` probes).

---

## 6. Files Changed (Cumulative on `fix/native-ui-safety-ab003`)

- `services/core/SessionActions.js` *(new)*
- `services/core/SessionService.qml` *(new)*
- `services/core/qmldir`
- `services/qmldir`
- `modules/bar/PowerPopup.qml`
- `modules/controlcenter/SessionRow.qml`
- `modules/launcher/LauncherWindow.qml`
- `modules/controlcenter/test_controlcenter.py`
- `tests/test_power_confirmation.py` *(new)*
- `services/theme/ThemeLoader.js` *(new)*
- `services/theme/ThemeService.qml`
- `tests/test_theme_service.py`
- `docs/development/AB003_NATIVE_UI_SAFETY_REPORT.md` *(new / updated)*

---

## 7. Final Commit SHAs (`fix/native-ui-safety-ab003`)

- Starting baseline: `62758983a913da8e222dc7699372eddf26f10953`
- `4be92143d3253aec3ee02a360f8bcf50de04a164` — `fix(session): route power actions through native KDE LogoutPrompt`
- `49962771b38bdd2ada0430d76427b3cb2830d85e` — `fix(theme): enforce request ownership with async FileView and shellPath`
- `6e5693d1de531fcefcd730ae992217bbc2d93761` — `test(theme): avoid isolation AST command false positive in fixture dir name`
- `6765be4aa1a20847bf508f5678bf21c088f3fc88` — `docs(ab003): add native UI safety verification report`
- `76cd6c6b807f03588b534a2cc642be877c2eaf8a` — `fix(theme): validate supplied tokens and persist only applied save requests`
- `384de4311f63df27d5a3a90e2fd695bdb61b23a2` — `fix(session): separate prompt outcomes and guard callbacks by request id`
- Report update commit: committed immediately following `384de43` on `fix/native-ui-safety-ab003` (`docs(ab003): record independent review remediation and evidence boundaries`).
