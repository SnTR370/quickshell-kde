# Changelog

## Unreleased

### Fixed

- Dock input region after a runtime switch into fixed mode (5d58d29):
  the mask and blur Regions now track an untransformed `dockRestArea`
  mirror. Quickshell `Region` re-evaluates only on x/y/width/height
  changes, so binding it to the slide-Translate-carrying surface froze
  the input region off-surface (visible but unclickable dock).
- Floating dock corner rounding (92d2568): the blur Region mirrors the
  Surface corner radius instead of painting a sharp-rect blur patch
  through the transparent rounded corners, which made the corners read
  as unrounded. The click mask deliberately stays rectangular.

### Tests

- Safe-by-default test discovery: offscreen QML, nested KWin and live-session suites now require `QS_KDE_OFFSCREEN_TESTS=1`, `QS_KDE_WAYLAND_RIG_TESTS=1` or `QS_KDE_LIVE_SESSION_TESTS=1` (see `AGENTS.md`).
- `tests/qs_test_env.py`: restricted private D-Bus config, fail-closed preflight, verified Wayland socket readiness, process-group cleanup.
- Legacy `.rig/*.sh` scripts are non-executable and refuse to run without explicit opt-in.
- Rush Supervisor test gate forces all runtime opt-ins to `0`.

### Testing

- `test_dock_fixed_input.py` isolation hardened (0f8c9f5): reuses
  `isolated_probe_env()` (strips XAUTHORITY, agent sockets,
  credential-shaped variables), single private runtime-dir creation,
  process-group SIGTERM/SIGKILL cleanup; the nested-KWin E2E is gated
  behind `QS_KDE_WAYLAND_RIG_TESTS=1` (unified with the central
  safe-by-default rig opt-in during a.b-0.02v Wave 1 integration; the
  source branch used a provisional `QS_KDE_GRAPHICAL_RIG_TESTS` name).
- New static contracts: blur-region radius mirror and rect-mask guard
  (`test_runtime_ux` test_25).

### Verification

Source branch `fix/dock-fixed-input` (pre-integration): full suite with
graphical and live-session gates enabled — 423 tests OK, 2 pre-existing
skips (unbuilt KWin bridge plugin), qmllint clean. The a.b-0.02v Wave 1
integration candidate itself was verified with the safe-by-default
static allowlist only (runtime opt-ins never enabled); runtime
re-verification is deferred to manual daily-drive testing.

### KWin event-driven optimization (Wave 2)

- Event-driven activation polling (9ccff59): the resident KWin bridge
  script forwards `windowActivated` as `active` records; the 1 Hz
  kdotool active-window and window-scan polls demote to the 5 s safety
  net only once the event path is proven end-to-end by record arrival
  (never by a snapshot claim). Desktop/output reconciliation widens to
  30 s on proven event paths; the bridge now loads for every live KWin
  session (decoupled from the Intellihide setting).
- Protocol gating and capability invalidation (8d54a59): explicit
  plugin protocol capability (`__PLUGIN_PROTOCOL__`, protocol 2) gates
  all extended records; sequence reset on generation restart; desync or
  bridge drop unproves every event-derived capability and keeps early
  activations pending for scanner reconciliation; the template uses
  only the real `Workspace::activeOutputChanged` signal.
- Frequency-rig and integration-rig runtime gates unified with the
  central `QS_KDE_WAYLAND_RIG_TESTS` opt-in; the frequency rig's outer
  launch now routes through the restricted `--config-file=` session bus
  (isolation contract R5).
- Fixed the bridge staleness detection: the `__PLUGIN_PROTOCOL__`
  token is a QStringLiteral stored UTF-16LE in the backing library
  (never ASCII in the thin plugin module), so the original check
  reported every current build as stale. The native plugin was rebuilt
  from the integrated source (`services/kwin/bridge/`
  `libkwineventbridgeplugin.so` + `libkwineventbridge.so`); protocol-2
  token and template verified against the fresh binaries.
- Runtime frequency measurements and the nested-KWin E2E remain
  deferred (opt-in rigs, never run during integration); see
  `docs/development/KWIN_EVENT_DRIVEN_2026-12-06.md`.

### Known limitations

- Visual confirmation of the rounded floating corners on real hardware
  remains a manual smoke test; the `--virtual` rig validates the
  input-region protocol, not perceived rendering.
- Quickshell `Region` transform-invalidation behavior remains an
  upstream limitation; `dockRestArea` is the documented workaround
  (upstream bug-report candidate).
- User-reported "single click launches app twice" is unconfirmed;
  investigation was stopped and remains open.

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
