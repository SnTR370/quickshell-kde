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

### Review Finding 2 — Token Validation & Native Qt Color Verification (`76cd6c6`, `d62d4a3`)
- **Initial defect (`76cd6c6`):** `parseThemeJson()` only checked for presence of a recognized key, accepting malformed values such as `{"background": true}` and `{"radiusSmall": "not-a-number"}`.
- **Follow-up finding (`d62d4a3`):** The initial custom color parser embedded a 148-entry hardcoded named-color table and broadened syntax to `#1234` and CSS `rgb()`/`rgba()` while rejecting documented Qt `QColor::fromString` 9-digit (`#RRRGGGBBB`) and 12-digit (`#RRRRGGGGBBBB`) hex formats.
- **Qt 6 verification (static headers, qmltypes, and installed `libQt6Qml.so.6`):**
  - `Color.fromString()` (`QQuickColor` in `/usr/lib/qt6/qml/QtQuick/plugins.qmltypes`) is `QtQuick/Color 6.12` only — too new as a sole dependency across Qt 6.x.
  - `Qt.color(const QString &name)` (`/usr/include/qt6/QtQml/6.12.1/QtQml/private/qqmlbuiltinfunctions_p.h:71`, `/usr/lib/qt6/qml/builtins.qmltypes:4641`) is built into the global `Qt` singleton since Qt 6.2.
  - Read-only disassembly of `QtObject::color(QString const&) const` in installed `/usr/lib/libQt6Qml.so.6` confirmed it calls `QQml_colorProvider()->colorFromString(name, &ok)` (Qt's `QColor::fromString`) and invokes `QV4::ExecutionEngine::throwError()` whenever `ok == false`.
- **Remediation:**
  - `services/theme/ThemeService.qml` defines `_isValidQtColor(value)` delegating directly to native `Qt.color(trimmed)` and injects `colorValidator: root._isValidQtColor` into `ThemeLoader.completeRead()`. All Qt 6 `QColor::fromString` formats (`#RGB`, `#RRGGBB`, `#AARRGGBB`, `#RRRGGGBBB`, `#RRRRGGGGBBBB`, and all Qt/SVG named colors) are validated natively by Qt at runtime with zero hardcoded named-color table.
  - `services/theme/ThemeLoader.js` removed `NAMED_COLORS` and `rgb()`/`rgba()`/`#RGBA` parsing, retaining only a minimal documented `QColor::fromString` hex regex (`#RGB`, `#RRGGBB`, `#AARRGGBB`, `#RRRGGGBBB`, `#RRRRGGGGBBBB`) plus `"transparent"` as a non-Qt JS fallback.
  - Supplied radius tokens (`radiusSmall`, `radiusMedium`, `radiusLarge`, optional `radiusFull`: finite number `>= 0`), typography tokens (`fontFamily`, `fontFamilyMono`: non-empty string), and optional metadata (`id`, `name`) remain validated while preserving valid partial and user-defined themes.

### Review Finding 2b — Applied State Consistency on `Theme.applyTheme()` Failure (`d62d4a3`)
- **Defect:** `ThemeLoader.completeRead()` updated `state.appliedThemeId` and `state.hasAppliedTheme = true` before `Theme.applyTheme()` ran in QML, so a thrown apply error left prematurely committed applied state synced onto `ThemeService`.
- **Remediation:**
  - `ThemeLoader.completeRead()` now executes `options.applyTheme(parsed.data)` inside `try/catch` **before** updating `state.appliedThemeId` or `state.hasAppliedTheme`.
  - If `applyTheme` throws, returns `false`, or is missing, `appliedThemeId` and `hasAppliedTheme` remain unchanged (preserving the previous valid theme, or `""` / `false` on cold start with automatic non-persisted `breeze-dark` recovery), `lastError` records `phase: "apply"`, and `shouldPersist` is strictly `false` (failed applications are never persisted).
  - `ThemeService.qml` passes `applyTheme: function(themeData) { Theme.applyTheme(themeData); }` into `ThemeLoader.completeRead()` and syncs QML properties afterward.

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
| `python3 -m unittest tests.test_theme_service tests.test_power_confirmation tests.test_json_store tests.test_isolation_contract tests.test_safety_defaults` *(post-`d62d4a3`)* | 64 | 0 | 3 *(offscreen opt-in)* | 0 |
| `qmllint shell.qml services/theme/ThemeService.qml services/core/SessionService.qml modules/bar/PowerPopup.qml modules/controlcenter/SessionRow.qml modules/launcher/LauncherWindow.qml` *(post-`d62d4a3`)* | 6 files | 0 | 0 | 0 |
| `python3 -m unittest discover -s tests` *(full discovery at `384de43` prior to final surgical delta)* | 438 | 0 | 42 *(runtime opt-in)* | 0 |

Targeted post-remediation suite ran **67 tests** (64 passed, 0 failed, 3 offscreen opt-in skipped), adding regression coverage for `QColor::fromString` hex lengths (`3/6/8/9/12`), rejection of `#1234` and `rgb()`/`rgba()`, injected native color validator delegation, and thrown/`false`/missing `applyTheme` failure atomicity.

---

## 5. Remaining Runtime Uncertainties (`UNVERIFIED`)

1. **Interactive KDE `org.kde.LogoutPrompt` greeter:** Real D-Bus activation of `ksmserver-logout-greeter`, logout/reboot/shutdown dialog display, countdown, and cancellation on live Plasma 6.
2. **Real `qdbus6` / `Process` failure & timeout behavior:** Actual Qt `QProcess::FailedToStart`, non-zero D-Bus error, 5 s watchdog termination, and live `notify-send` + inline `PowerPopup` feedback rendering.
3. **Real Quickshell `FileView`, `Qt.color()`, and `Quickshell.shellPath` execution:** Real C++ `FileView` `onLoaded`/`onLoadFailed`/`reload()` callback firing, live Qt 6 QML `Qt.color()` runtime execution on valid/invalid color tokens, and live symlinked-root / space-in-path resolution in Quickshell 0.3.2 (including `QS_KDE_OFFSCREEN_TESTS=1` probes).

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
- `2eb1c7e08266060924898878891762d0af7baabd` — `docs(ab003): record independent review remediation and evidence boundaries`
- `d62d4a36e686e57c8e66ce09fe60188453cd24f2` — `fix(theme): use native Qt.color validation and commit applied state after apply`
- Final report update commit: committed immediately following `d62d4a3` on `fix/native-ui-safety-ab003` (`docs(ab003): record final surgical color and apply-state remediation`).
