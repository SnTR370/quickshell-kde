# Operation AB-003 — Final Integration Report (`a.b-0.03v` Candidate)

- **Operation:** QS-KDE — Operation AB-003 (Master Integration & Daily-Driver Candidate)
- **Roadmap scope:** `D01 / G0`
- **Repository:** `SnTR370/quickshell-kde`
- **Assigned worktree:** `/home/sena/Projects/quickshell-kde-ab-003`
- **Assigned branch:** `integration/ab-003`
- **Baseline release:** `a.b-0.02v` (`62758983a913da8e222dc7699372eddf26f10953`)
- **Target candidate:** `a.b-0.03v` (pre-release candidate; not tagged, not published, not certified for daily-driver use)
- **Date:** 2026-12-24
- **Operational decision:** **`GO — READY FOR CONTROLLED MAINTAINER RUNTIME VALIDATION`**

Evidence status labels used in this report:
- **`VERIFIED`** — directly observed via source inspection, Git verification, local CMake/ELF tooling, `qmllint`, or executed safe-by-default automated tests.
- **`UNVERIFIED`** — requires live runtime, offscreen Qt/Quickshell execution, nested KWin rig execution, or real desktop hardware validation (not executed under integration safety rules).
- **`BLOCKED`** — prevented by a concrete missing dependency, failing gate, or environmental constraint.
- **`OUT OF SCOPE`** — explicitly excluded branch, future roadmap item, or non-goal.

---

## 1. Pre-Integration Verification (`VERIFIED`)

Verified prior to the first merge:

- **Assigned worktree path:** `/home/sena/Projects/quickshell-kde-ab-003` (clean working tree, `integration/ab-003`, exact HEAD `62758983a913da8e222dc7699372eddf26f10953`, matching tag `a.b-0.02v`).
- **Authorized source worktrees:** All four source worktrees existed at their exact authorized commits, had clean `git status`, held no active Git operation locks, showed zero file modifications within the preceding 5 minutes, and were never modified:
  - `/home/sena/Projects/quickshell-kde-service-regressions-ab003` (`fix/service-regressions-ab003` @ `417216bc2827e02c70b14a6b440d598326e154c5`)
  - `/home/sena/Projects/quickshell-kde-native-ui-safety-ab003` (`fix/native-ui-safety-ab003` @ `228bb6f80253568e1ffea7e46aa92eb61fe5dc24`)
  - `/home/sena/Projects/quickshell-kde-bridge-reliability-ab003` (`fix/bridge-reliability-ab003` @ `53416bf61e6c5adc3ea2b7d63d534f97177b7fb6`)
  - `/home/sena/Projects/quickshell-kde-arena-recovery-ab003` (`fix/arena-recovery-ab003` @ `82c72991aab72a04209c0e795afbd5c383bd0452`)
- **Baseline ancestry:** Every authorized source commit had exact `git merge-base` `62758983a913da8e222dc7699372eddf26f10953`.
- **Arena Installer full ancestry (`82c72991`):** Verified ancestors include:
  - `763c62ee841c9dece5fa47ce9b4bc25b9fba6638` — Arena Installer v0.2 implementation (`feat/arena-installer`)
  - `7d49938ee0a00eb0a8a0a47feca702a114dca1a0` — Adversarial regression suite
  - `a50e4709ea0c9fe6211db1099f7996c1f40cd3a8` — Adversarial validation baseline (`test/arena-adversarial-ab002`)
  - `03edd2fbfe01a1524f247b15aa99a19278a337b4` — AB-003 round-1 recovery implementation
  - `ea82dbf68004ca3eb67d50ba76908df5f862ac83` — AB-003 round-1 recovery regressions
  - `beff083d08007fd5663e54f97588b17ca74750d3` — Superseded round-1 report commit
  - `2d7d24c13d594e89d954d88edac1cc85e9e9f6b3` — R1–R4 safety remediations & lock revalidation
  - `b6a64201b9d56637cdcad0d91652f795ebe92219` — R1–R4 & concurrent-install lock race regressions
  - `82c72991aab72a04209c0e795afbd5c383bd0452` — Final Arena recovery report commit
- **File overlap across A, B, C, D:** Zero overlapping files across the four submissions.

---

## 2. Integration Order, Merge Commits & Conflict Resolutions (`VERIFIED`)

All four submissions were integrated sequentially by exact commit SHA using history-preserving `--no-ff` merges (`ort` strategy):

| Order | Workstream | Source Branch | Exact Authorized Commit | Merge Commit on `integration/ab-003` | Conflicts | Post-Merge Check |
| :---: | :--- | :--- | :--- | :--- | :---: | :--- |
| A | Service Regressions | `fix/service-regressions-ab003` | `417216bc2827e02c70b14a6b440d598326e154c5` | `7ef171715b93faa1d94c94593a86fa0524402a85` | None | `test_dock_notification_badges` 15 OK / 1 skip; `qmllint` caught syntax defect in `BrightnessService.qml` (fixed in `8343ff07`) |
| B | Native UI Safety | `fix/native-ui-safety-ab003` | `228bb6f80253568e1ffea7e46aa92eb61fe5dc24` | `70ec9b3cf893e099f9758a7c40c3f9f378e89344` | None | `test_theme_service` + `test_power_confirmation` + `test_controlcenter_module`: 39 OK / 2 skip; Qt 6 `qmllint` exit 0 |
| C | KWin Bridge Reliability | `fix/bridge-reliability-ab003` | `53416bf61e6c5adc3ea2b7d63d534f97177b7fb6` | `0da7b9c783cb6da5eb053dad1975368097a026f1` | None | `test_kwin_bridge_reliability` + `test_bridge_records` + `test_bridge_fallback`: 122 OK / 3 skip; Qt 6 `qmllint` exit 0 |
| D | Arena Installer Recovery | `fix/arena-recovery-ab003` | `82c72991aab72a04209c0e795afbd5c383bd0452` | `97d8ffad81d9f9faaba6e733ec03e4cf631c0dae` | None | `test_arena_installer` + `test_arena_adversarial` + `test_arena_recovery_ab003` + `test_isolation_contract`: 150 OK / 2 skip |

Additional integration commits on `integration/ab-003`:
- `8343ff076952552e68a69aba2a880865b1f89ee7` — `fix(ab-003): replace QML-invalid object spread in BrightnessService and refresh bridge qmltypes`
- `fed9eafbfb4d310589593205c9bdcacbcc44774e` — `docs(ab-003): prepare a.b-0.03v integration candidate metadata and release notes`
- Final commit — `docs(ab-003): add final integration report` (this document).

**Conflict resolutions:** None required; all four merges applied cleanly with zero textual conflicts. Note: `git diff --check` flagged one pre-existing trailing space in source report `docs/development/AB003_SERVICE_REGRESSIONS_REPORT.md:12` (left unmodified to preserve source reports untouched; all code, test, and integration files are `git diff --check` clean).

---

## 3. Integration-Specific Fixes (`VERIFIED`)

Cross-submission verification and native build checks uncovered two genuine defects; both were fixed minimally in `8343ff076952552e68a69aba2a880865b1f89ee7`:

1. **QML JS syntax error in `services/brightness/BrightnessService.qml` (Critical runtime blocker caught by `qmllint`):**
   - **Defect:** Submission A used ES2018 object spread syntax (`{ ...matched, brightness: newBrightness }` at line 146 and `{ ...targetDisp, brightness: targetVal }` at line 239). Both Qt 6.12.1 `/usr/lib/qt6/bin/qmllint` (`Unexpected token '...' [syntax]`) and `/usr/bin/qmllint` (exit 255) rejected the file because Qt's QV4 QML JS engine does not support ES2018 object literal spread. Without this fix, `BrightnessService.qml` would fail QML compilation at runtime, breaking Bar, Control Center, and OSD brightness consumers.
   - **Fix:** Replaced `[...root.displays]` and `{ ...obj, brightness: ... }` with QV4-compatible `root.displays.slice()` and `Object.assign({}, ...)` in `handleBrightnessChanged()` and `setBrightnessForDisplay()`, preserving exact immutable reactivity and the fully qualified `org.kde.ScreenBrightness.Display.SetBrightness` D-Bus method.
   - **Coverage added:** `tests/test_brightness_service.py` (5 tests: `qmllint` clean under both Qt 6.12.1 and `/usr/bin/qmllint`, no ES2018 object spread regex guard, fully qualified KDE D-Bus method guard, and pure Node `vm` behavioral tests proving array/element immutability and exact D-Bus argv).

2. **Stale `services/kwin/bridge/kwineventbridge.qmltypes` metadata:**
   - **Defect:** Submission C did not run a CMake build, leaving committed `kwineventbridge.qmltypes` out of sync with `kwinbridge.h` (missing `scriptLoaded`, `snapshotSeen`, `scriptLoadedChanged`, `snapshotSeenChanged`, `handleSnapshotDeadline`, and `noteSnapshotApplied`).
   - **Fix:** Updated `services/kwin/bridge/kwineventbridge.qmltypes` from the fresh `qmltyperegistrar` build output so QML plugin metadata matches the compiled C++ interface. Left `services/kwin/bridge/qmldir` untouched to avoid introducing Qt 6.12-only `export 1.0` syntax incompatible with `Qt6 6.6` floor in `CMakeLists.txt`.

---

## 4. Preserved Functionality & Cross-Submission Verification (`VERIFIED`)

| Area | Verification Result | Status |
| :--- | :--- | :---: |
| Notification timeout units & Freedesktop sentinels | `NotificationBadges.js` scales positive `expireTimeout` seconds → ms once; `0` (never) and `-1` (server policy) preserved (`test_dock_notification_badges`: 15 passed, 1 opt-in skipped) | `VERIFIED` |
| Reactive multi-display brightness & KDE D-Bus method | Immutable `root.displays` updates via `slice()` + `Object.assign()`; `org.kde.ScreenBrightness.Display.SetBrightness` intact (`test_brightness_service`: 5 passed) | `VERIFIED` |
| Native KDE `LogoutPrompt` & session safety | `SessionService` singleton registered in `services/qmldir` and `services/core/qmldir`; `PowerPopup.qml`, `SessionRow.qml`, `LauncherWindow.qml` route destructive actions exclusively through `org.kde.LogoutPrompt` with `QUICKSHELL_TEST_MODE=1`/`dryRun` isolation (`test_power_confirmation` + `test_controlcenter_module`) | `VERIFIED` |
| Async `FileView` theme loading & persistence | Single-flight `ThemeLoader.js`, `Quickshell.shellPath`, native `Qt.color()` validation, post-apply commit & persistence gating; `JsonStore.qml` untouched (`test_theme_service` + `test_json_store`) | `VERIFIED` |
| KWin bridge reliability & fallback preservation | Owner-replacement invalidation, consumer-confirmed `noteSnapshotApplied()`, `BridgeRecords.nextReadiness()`, strictly positive `dbusbudget.h`, `m_scriptRegisteredInKWin` cleanup ownership, protocol-2 compatibility, snapshot fallback intact (`test_kwin_bridge_reliability` + `test_bridge_records` + `test_bridge_fallback`) | `VERIFIED` |
| Arena Installer v0.2 & process-crash recovery | `.transaction.json` validation & fail-closed recovery, verified convergence, `.trash`/managed-path containment, flock revalidation, committed autostart reconciliation, scoped `quickshell-kde kill`, honest `doctor`, compatibility metadata (`test_arena_installer` + `test_arena_adversarial` + `test_arena_recovery_ab003`) | `VERIFIED` |
| Arena lean runtime payload completeness | Verified `arena_installer.is_excluded_source()` includes all 123 runtime files, including all new AB-003 QML/JS/C++ files (`SessionActions.js`, `SessionService.qml`, `ThemeLoader.js`, `dbusbudget.h`, `release.json`, etc.) while excluding tests/docs/dev tooling | `VERIFIED` |
| Safe-by-default test discovery | All 43 runtime tests skip cleanly by default with zero subprocess launches (`test_safety_defaults` + `test_isolation_contract` passed) | `VERIFIED` |

---

## 5. Final Changed-File Summary (Baseline `62758983` → Candidate)

46 files changed prior to adding this report (47 files including this report):

- **Release metadata & documentation:** `release.json`, `CHANGELOG.md`, `README.md`, `README.tr.md`, `docs/INSTALLATION.md`, `docs/releases/a.b-0.03v.md` *(new)*, `installer/README.md`, `docs/development/AB003_SERVICE_REGRESSIONS_REPORT.md` *(new)*, `docs/development/AB003_NATIVE_UI_SAFETY_REPORT.md` *(new)*, `docs/development/AB003_KWIN_BRIDGE_RELIABILITY_REPORT.md` *(new)*, `docs/development/AB003_ARENA_RECOVERY_REPORT.md` *(new)*, `docs/development/ARENA_INSTALLER_V02_AUDIT.md` *(new)*, `docs/development/AB003_FINAL_INTEGRATION_REPORT.md` *(new)*
- **Services:** `services/qmldir`, `services/brightness/BrightnessService.qml`, `services/notifications/NotificationBadges.js`, `services/core/qmldir`, `services/core/SessionActions.js` *(new)*, `services/core/SessionService.qml` *(new)*, `services/theme/ThemeLoader.js` *(new)*, `services/theme/ThemeService.qml`, `services/kwin/BridgeRecords.js`, `services/kwin/WindowService.qml`, `services/kwin/scripts/kwin-event-bridge.js`, `services/kwin/bridge/CMakeLists.txt`, `services/kwin/bridge/README.md`, `services/kwin/bridge/dbusbudget.h` *(new)*, `services/kwin/bridge/kwinbridge.h`, `services/kwin/bridge/kwinbridge.cpp`, `services/kwin/bridge/kwineventbridge.qmltypes`
- **UI Modules:** `modules/bar/PowerPopup.qml`, `modules/controlcenter/SessionRow.qml`, `modules/controlcenter/test_controlcenter.py`, `modules/launcher/LauncherWindow.qml`
- **Installer:** `install.sh` *(new, `0755`)*, `installer/arena_installer.py` *(executable `0755`)*
- **Tests:** `tests/arena_crash_driver.py` *(new)*, `tests/test_arena_adversarial.py` *(new)*, `tests/test_arena_installer.py`, `tests/test_arena_recovery_ab003.py` *(new)*, `tests/test_bridge_fallback.py`, `tests/test_brightness_service.py` *(new)*, `tests/test_dock_notification_badges.py`, `tests/test_isolation_contract.py`, `tests/test_kwin_bridge_reliability.py`, `tests/test_power_confirmation.py` *(new)*, `tests/test_theme_service.py`

---

## 6. Native KWin Event Bridge Build & Verification

### Local Toolchain & Host ABI Baseline (`VERIFIED`)
- **CMake:** `4.5.2`
- **C++ compiler:** `c++ (GCC) 16.2.1 20260810` (C++17)
- **Qt 6:** `6.12.1` (`/usr/lib/qt6/bin/qmake6`, libraries in `/usr/lib`)
- **Quickshell:** `/usr/bin/quickshell` — `Quickshell 0.3.2 (Arch Linux)`, dynamically linking `/usr/lib/libQt6Qml.so.6`, `/usr/lib/libQt6DBus.so.6`, `/usr/lib/libQt6Network.so.6`, `/usr/lib/libQt6Core.so.6`, `/usr/lib/libstdc++.so.6` with ELF symbol version `Qt_6.12`.

### Fresh Out-of-Tree Build (`VERIFIED`)
```sh
rm -rf /tmp/quickshell-kde-ab003-bridge-build
cmake -S services/kwin/bridge -B /tmp/quickshell-kde-ab003-bridge-build -DCMAKE_BUILD_TYPE=Release
cmake --build /tmp/quickshell-kde-ab003-bridge-build -j4
cp /tmp/quickshell-kde-ab003-bridge-build/libkwineventbridgeplugin.so \
   /tmp/quickshell-kde-ab003-bridge-build/libkwineventbridge.so \
   services/kwin/bridge/
chmod 0755 services/kwin/bridge/libkwineventbridgeplugin.so services/kwin/bridge/libkwineventbridge.so
```
- **Result:** Exit `0`, zero C++ compiler or linker errors/warnings (standard CMake Qt policy `QTP0001` and out-of-tree `OUTPUT_DIRECTORY` informational warnings only).
- **Git hygiene:** Both `.so` files are placed in the documented gitignored path inside `/home/sena/Projects/quickshell-kde-ab-003` (`services/kwin/bridge/.gitignore` ignores `*.so`); verified via `git status --short --ignored services/kwin/bridge/` (`!!`). Not committed; not installed into the host system.

### Artifact Locations, Sizes, SHA-256 & ELF Checks (`VERIFIED`)

| Artifact Path (gitignored) | Size | SHA-256 | Dynamic / ELF Verification |
| :--- | ---: | :--- | :--- |
| `services/kwin/bridge/libkwineventbridgeplugin.so` | 24,272 B | `1a43ed2e896f40924580513310da53c7d6175ee8e3b78ad7942e77da65d50135` | `RUNPATH=[$ORIGIN]`, `NEEDED=[libkwineventbridge.so, libQt6Qml.so.6, libQt6Network.so.6, libQt6Core.so.6, libstdc++.so.6, ...]`; `ldd` resolves sibling `libkwineventbridge.so` in same dir; zero missing deps; exports `qt_plugin_instance`, `qt_plugin_query_metadata_v2`, `KWinEventBridgePlugin`; ELF version `Qt_6.12` (no `Qt_6_PRIVATE_API`) |
| `services/kwin/bridge/libkwineventbridge.so` | 86,760 B | `c858bd6feaa50295f37c2498ade22d7f8534a09ae0b0ae6098f6b65b2d069f39` | `SONAME=[libkwineventbridge.so]`, `NEEDED=[libQt6Qml.so.6, libQt6DBus.so.6, libQt6Network.so.6, libQt6Core.so.6, libstdc++.so.6, ...]`; zero missing deps; exports `noteSnapshotApplied`, `scriptLoadedChanged`, `snapshotSeenChanged`, `handleSnapshotDeadline`; UTF-16LE tokens `__PLUGIN_PROTOCOL__`, `kwin-owner-replaced`, `no-snapshot` present; `bridge_binaries_are_current("services/kwin/bridge") == True`; ELF version `Qt_6.12` (no `Qt_6_PRIVATE_API`) |

- **Runtime plugin loading status:** **`UNVERIFIED`** — per integration safety rules, neither `qml -platform offscreen` nor `quickshell` was launched. Compile/link and ELF/ABI verification confirm structural compatibility, not live Qt QML plugin instantiation.

---

## 7. Validation Commands & Exact Results (`VERIFIED`)

All test suites ran with runtime opt-ins explicitly unset (`env -u QS_KDE_OFFSCREEN_TESTS -u QS_KDE_WAYLAND_RIG_TESTS -u QS_KDE_LIVE_SESSION_TESTS -u QS_KDE_ALLOW_LEGACY_RIG`). Skipped tests are reported separately and never counted as passed.

| Command | Exit | Ran | Passed | Failed | Errors | Skipped (Opt-In) |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: |
| `python3 -m unittest tests.test_dock_notification_badges tests.test_brightness_service tests.test_theme_service tests.test_json_store tests.test_power_confirmation tests.test_controlcenter_module tests.test_kwin_bridge_reliability tests.test_bridge_fallback tests.test_bridge_records tests.test_isolation_contract tests.test_safety_defaults` *(post-`8343ff07`)* | `0` | 222 | 214 | 0 | 0 | 8 |
| `python3 -m unittest tests.test_arena_installer tests.test_arena_adversarial tests.test_arena_recovery_ab003 tests.test_isolation_contract` *(post-Merge D)* | `0` | 152 | 150 | 0 | 0 | 2 |
| `python3 -m unittest discover -s tests` *(final gate post-`fed9eafb`)* | `0` | 638 | 595 | 0 | 0 | 43 |
| `python3 -m unittest discover -s tools/rush/tests` *(final gate post-`fed9eafb`)* | `0` | 42 | 42 | 0 | 0 | 0 |
| `/usr/lib/qt6/bin/qmllint shell.qml services/brightness/BrightnessService.qml services/theme/ThemeService.qml services/core/SessionService.qml services/kwin/WindowService.qml services/kwin/bridge/BridgeHost.qml modules/bar/PowerPopup.qml modules/controlcenter/SessionRow.qml modules/launcher/LauncherWindow.qml` | `0` | 9 files | 9 | 0 | 0 | 0 |
| `/usr/bin/qmllint shell.qml services/brightness/BrightnessService.qml services/theme/ThemeService.qml services/core/SessionService.qml services/kwin/WindowService.qml services/kwin/bridge/BridgeHost.qml modules/bar/PowerPopup.qml modules/controlcenter/SessionRow.qml modules/launcher/LauncherWindow.qml` | `0` | 9 files | 9 | 0 | 0 | 0 |
| `/usr/lib/qt6/bin/qmllint --bare shell.qml $(find components modules services -name '*.qml' \| sort)` *(syntax scan)* | `0` | all QML | 0 `[syntax]` errors | 0 | 0 | 0 |
| `fish -n -c '...'` *(maintainer handoff fish commands syntax check)* | `0` | — | valid | 0 | 0 | — |

### Environmental Limitations
- **`tests/test_safety_defaults.py:436` (`AF_UNIX socket.bind()`):** Did **not** fail in this environment; all 24 tests in `tests.test_safety_defaults` passed inside the standard sandbox (`exit 0`). No workaround or test weakening was needed.
- **Git worktree metadata location:** `/home/sena/Projects/quickshell-kde-ab-003/.git` points to `/home/sena/Projects/quickshell-kde/.git/worktrees/quickshell-kde-ab-003` outside the worktree directory; Git operations required unsandboxed execution, while all tests, builds, and `qmllint` ran inside the standard sandbox.
- **Pre-existing non-fatal `ResourceWarning`:** `tests/test_arena_adversarial.py:668` emits an unclosed file `ResourceWarning` during test execution (pre-existing in `a50e470`; does not affect pass/fail).

---

## 8. Explicitly Excluded Work (`OUT OF SCOPE`)

Verified NOT ancestors of `integration/ab-003` HEAD:
- **`feat/dock-preview-productization-ab002`** (`e8092b0ab637764095ccf577b97879897e7ae4a5`, roadmap `A01`) — native PipeWire live window preview productization.
- **`test/installed-runtime-ab002`** (`2aae4c791b639e051220e30254c51047ded9ae88`, roadmap `F09`) — installed-runtime test harness (has a known lean-payload compatibility issue with Arena v0.2).

No new desktop features, backend migrations, installer/bridge redesigns, or unrelated refactors were introduced.

---

## 9. Remaining Runtime Uncertainties (Ordered by User Impact — `UNVERIFIED`)

1. **Native KWin bridge runtime plugin loading & event stream (`High` if broken, mitigated by automatic snapshot fallback):**
   - `BridgeHost.qml` loading `libkwineventbridgeplugin.so` + `libkwineventbridge.so` in Quickshell 0.3.2, KWin script registration (`loadScript` + `run`), first-snapshot arrival before `kSnapshotArrivalMs`, `noteSnapshotApplied()`, and `kwin-owner-replaced` invalidation have not been run in a live KWin session. If plugin loading fails, `WindowService` degrades automatically to snapshot-based `kdotool` sync.
2. **Live KDE `org.kde.LogoutPrompt` confirmation & failure feedback (`High` user safety impact):**
   - Real D-Bus activation of `ksmserver-logout-greeter` for `promptLogout` / `promptReboot` / `promptShutDown`, user cancellation, and `qdbus6` timeout/error feedback have not been observed live.
3. **Async `FileView` theme loading & native `Qt.color()` execution (`Medium`):**
   - Live Qt 6 QML `FileView` `onLoaded`/`onLoadFailed`/`reload()` and `Qt.color()` evaluation in Quickshell 0.3.2 have not been executed in a Qt event loop.
4. **Live multi-display `org.kde.ScreenBrightness` reactivity & notification expiration (`Medium`):**
   - Real `dbus-monitor` `BrightnessChanged` signals across multiple monitors and live `NotificationServer` `expireTimeout` expiration timing require desktop observation.
5. **Physical hardware & compositor ergonomics (`Medium`):**
   - Multi-monitor bar/dock layout, fractional DPI scaling, floating dock blur & fixed/autohide click input, single-click single-launch behavior (open untriaged report from `a.b-0.02v`), shell restart, and suspend/resume behavior on Sena's hardware remain pending human acceptance.
6. **Installer durability boundary (`Known scope limit`, not a regression):**
   - Arena Installer v0.2 guarantees deterministic **process-crash** recovery (SIGKILL-tested). Hard power-loss durability (directory `fsync` / block-device fault injection) is not claimed.

---

## 10. Maintainer Runtime Handoff (Fish-Compatible)

All commands below were syntax-checked with `fish -n` and derived from `/home/sena/Projects/quickshell-kde-ab-003`. Autostart remains **disabled** for the initial pilot. Do **not** run bare `quickshell kill` (it terminates every Quickshell instance).

### 1. Verify the exact candidate and local bridge artifacts
```fish
set -l repo /home/sena/Projects/quickshell-kde-ab-003
git -C $repo branch --show-current
git -C $repo rev-parse HEAD
git -C $repo status --short
sha256sum $repo/services/kwin/bridge/libkwineventbridgeplugin.so $repo/services/kwin/bridge/libkwineventbridge.so
ldd $repo/services/kwin/bridge/libkwineventbridgeplugin.so | grep -E "kwineventbridge|Qt6|not found"
```
Expected SHA-256 hashes from this build:
- `1a43ed2e896f40924580513310da53c7d6175ee8e3b78ad7942e77da65d50135` (`libkwineventbridgeplugin.so`)
- `c858bd6feaa50295f37c2498ade22d7f8534a09ae0b0ae6098f6b65b2d069f39` (`libkwineventbridge.so`)

### 2. Keep candidate configuration isolated and start without changing Plasma
`ConfigService.qml` and `ThemeService.qml` read `$XDG_CONFIG_HOME/quickshell-kde/`. Overriding `XDG_CONFIG_HOME` and `XDG_CACHE_HOME` for the launch isolates `bar_config.json`, `dock_config.json`, `theme_config.json`, and QML caches from `~/.config/quickshell-kde/` and `~/.config/quickshell/sena` while leaving your active Plasma panels, Wayland socket, D-Bus session, and installed `.desktop` entries untouched:

```fish
set -l repo /home/sena/Projects/quickshell-kde-ab-003
set -l pilot /tmp/qs-kde-ab003-pilot
mkdir -p $pilot/config $pilot/cache
env XDG_CONFIG_HOME=$pilot/config XDG_CACHE_HOME=$pilot/cache quickshell -p $repo/shell.qml --no-duplicate
```
*(Optional: if you want to test against a copy of your existing config without mutating the original, run `cp -r ~/.config/quickshell-kde $pilot/config/` before launching.)*

### 3. Identify and stop only the candidate instance
In another terminal:
```fish
quickshell list
quickshell kill -p /home/sena/Projects/quickshell-kde-ab-003/shell.qml
```
*(Verify in `quickshell list` that only the candidate instance stopped.)*

### 4. Return to an unchanged Plasma session
Because Plasma panels were never removed and autostart was never enabled, stopping the candidate instance returns your desktop immediately to your existing Plasma session. Clean up the temporary pilot config/cache when finished:
```fish
rm -rf /tmp/qs-kde-ab003-pilot
```

### 5. Optional Arena recovery / installation check (only if you later test Arena install)
If you later evaluate per-user Arena installation (keep `--enable-autostart` **off** for the initial pilot), use the existing diagnostics and recovery commands:
```fish
set -l repo /home/sena/Projects/quickshell-kde-ab-003
python3 $repo/installer/arena_installer.py doctor
python3 $repo/installer/arena_installer.py repair --dry-run
python3 $repo/installer/arena_installer.py deactivate --dry-run
# If Arena installed ~/.local/bin/quickshell-kde, stop only that installed instance with:
# ~/.local/bin/quickshell-kde kill
```

*(Separate human authorization is required before running any opt-in automated runtime test tier such as `QS_KDE_OFFSCREEN_TESTS=1` or `QS_KDE_WAYLAND_RIG_TESTS=1`.)*

---

## 11. Human-Controlled Daily-Driver Acceptance Checklist

- [ ] Bar and dock start cleanly alongside Plasma without QML errors in stdout/stderr (confirm whether `KWinEventBridge` loads cleanly or falls back cleanly).
- [ ] Dock input works reliably in fixed mode and after toggling autohide/intellihide → fixed mode.
- [ ] One physical click on a dock/bar item produces exactly one intended action (no duplicate app launch).
- [ ] Launcher opens, filters applications via search, and launches apps cleanly.
- [ ] Window switching, minimizing/restoring, cycling, and graceful closing work reliably.
- [ ] Virtual desktop selection and switching match KWin state.
- [ ] Audio volume/mute and display brightness controls (including multi-display sliders and OSD) update reactively.
- [ ] Notifications (if tested) and system tray render and respond cleanly.
- [ ] Theme selection updates immediately, rejects broken themes cleanly if tested, and persists to `$pilot/config/quickshell-kde/theme_config.json` across restart.
- [ ] Power menu / Control Center / Launcher logout, restart, and shutdown buttons open KDE's native `LogoutPrompt` confirmation dialog and cancel cleanly without terminating the session.
- [ ] Multi-monitor placement, tooltips, and popups behave sensibly on your physical displays.
- [ ] Normal shell stop (`quickshell kill -p ...`) and restart succeeds cleanly with preserved pilot config.
- [ ] Normal suspend/resume during controlled testing leaves bar, dock, and window tracking usable.

---

## 12. Final Integration Decision

**`GO — READY FOR CONTROLLED MAINTAINER RUNTIME VALIDATION`**

All four authorized AB-003 submissions are cleanly integrated with preserved history and verified ancestry; excluded branches remain absent; two genuine integration defects (`BrightnessService.qml` QV4 syntax error and stale `kwineventbridge.qmltypes`) were fixed with regression coverage; fresh Release native bridge libraries compiled and linked cleanly against Qt 6.12.1 matching Quickshell 0.3.2; and the full safe-by-default test suite passed (`638 ran: 595 passed, 43 runtime opt-in skipped, 0 failed, 0 errors`; `tools/rush/tests`: `42 passed`; `qmllint`: 0 syntax errors repo-wide). Controlled human runtime validation on real hardware is the next step before tagging or daily-driver certification.
