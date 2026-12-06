# Changelog

## Unreleased

### Tests

- Safe-by-default test discovery: offscreen QML, nested KWin and live-session suites now require `QS_KDE_OFFSCREEN_TESTS=1`, `QS_KDE_WAYLAND_RIG_TESTS=1` or `QS_KDE_LIVE_SESSION_TESTS=1` (see `AGENTS.md`).
- `tests/qs_test_env.py`: restricted private D-Bus config, fail-closed preflight, verified Wayland socket readiness, process-group cleanup.
- Legacy `.rig/*.sh` scripts are non-executable and refuse to run without explicit opt-in.
- Rush Supervisor test gate forces all runtime opt-ins to `0`.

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
