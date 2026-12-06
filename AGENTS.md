# Agent & Developer Test Safety Rules (`quickshell-kde`)

This document defines the mandatory safe-by-default test execution model for developers, CI pipelines, and autonomous coding agents (see also `CLAUDE.md` and `DEVELOPMENT.md`).

---

## 1. Safe-by-Default Discovery

Running standard `unittest` discovery executes **only static contracts and pure computational tests** (Python logic, fixture desktop-entry parsing, Node `vm` JavaScript unit tests, `qmllint`, and mock-based harness verification):

```bash
python3 -m unittest discover -s tests
```

By default, discovery **never** starts:
- `quickshell` or Qt `qml` / `qmltestrunner` (not even with `QT_QPA_PLATFORM=offscreen`),
- `kwin_wayland` (nested or virtual),
- `dbus-run-session`, `qdbus6`, or `gdbus` against any D-Bus bus,
- host desktop entry scans (`/usr/share/applications`, `~/.local/share/applications`).

---

## 2. Explicit Runtime Opt-In Tiers

Graphical, offscreen QML, nested compositor, and live-session suites require explicit opt-in environment variables set to exact `'1'`:

| Environment Variable | Scope | Example Command |
| :--- | :--- | :--- |
| `QS_KDE_OFFSCREEN_TESTS=1` | Isolated offscreen Quickshell / Qt QML probes (`QT_QPA_PLATFORM=offscreen` + restricted private D-Bus) | `QS_KDE_OFFSCREEN_TESTS=1 python3 -m unittest tests.test_slider_binding` |
| `QS_KDE_WAYLAND_RIG_TESTS=1` | Nested `kwin_wayland --virtual` compositor rigs inside a restricted private D-Bus session | `QS_KDE_WAYLAND_RIG_TESTS=1 python3 -m unittest tests.test_kwin_bridge_integration` |
| `QS_KDE_LIVE_SESSION_TESTS=1` | Live KDE Plasma / KWin session D-Bus checks (`WindowsRunner`, `ScreenBrightness`, MPRIS) | `QS_KDE_LIVE_SESSION_TESTS=1 python3 -m unittest tests.test_runtime_ux` |

All opt-in checks live in [`tests/qs_test_env.py`](tests/qs_test_env.py) (`require_offscreen_tests()`, `require_wayland_rig_tests()`, `require_live_session_tests()`). As defense-in-depth, `run_isolated_dbus_session()` also fails closed with `IsolationError` if called while runtime opt-ins are disabled.

Automated orchestrators (`tools/rush/rush_supervisor.py`) explicitly force `QS_KDE_OFFSCREEN_TESTS=0`, `QS_KDE_WAYLAND_RIG_TESTS=0`, `QS_KDE_LIVE_SESSION_TESTS=0`, and `QS_KDE_ALLOW_LEGACY_RIG=0` during unattended verification gates.

---

## 3. Isolation Invariants (`tests/qs_test_env.py`)

Whenever an opted-in offscreen or Wayland rig test runs, it must route through `tests/qs_test_env.py`:

1. **Restricted Private D-Bus (`--config-file=`):** Every private session uses a generated `isolated-dbus-session.conf` with an empty `<servicedir>` and **no** `<standard_session_servicedirs/>` or `<include>` directives so host services (`xdg-desktop-portal`, `xdg-desktop-portal-kde`, `ksecretd`, `kwalletd6`, `plasma_waitforname`) cannot be auto-activated.
2. **Sanitized Environment & Private Directories:** Host `WAYLAND_DISPLAY`, `DISPLAY`, `DBUS_*`, `PIPEWIRE_REMOTE`, `SSH_AUTH_SOCK`, `KWALLETD_SOCKET`, KDE/XDG session identifiers, and secret-shaped variables are stripped. `HOME`, `XDG_RUNTIME_DIR` (`0700`), `PIPEWIRE_RUNTIME_DIR`, and `XDG_*_HOME` point to disposable temporary directories outside the user's real `$HOME` and `/run/user`.
3. **Socket Readiness Before Wayland Clients:** Outer D-Bus session environments keep `QT_QPA_PLATFORM=offscreen`. Wayland clients use `wait_for_wayland_socket()` + `verified_wayland_client_env()`, which verify a real non-symlink Unix domain socket (`S_ISSOCK`) inside the private `XDG_RUNTIME_DIR` before setting `QT_QPA_PLATFORM=wayland` and `WAYLAND_DISPLAY`. Hints such as `QT_NO_XDG_DESKTOP_PORTAL=1` are secondary hygiene only, never standalone guarantees.
4. **Fail-Closed & Process-Group Cleanup:** Missing `dbus-run-session` or any preflight violation raises `IsolationError` without ever falling back to the host session. Subprocesses run with `start_new_session=True` and deterministic `SIGTERM` -> `SIGKILL` process-group cleanup on timeout, interrupt, or teardown.

---

## 4. Legacy `.rig/` Scripts

Diagnostic scripts under `.rig/` are superseded by `tests/test_kwin_bridge_integration.py`, `tests/test_dock_meta_shortcuts.py`, `tests/test_milestone_3a.py`, and `tests/test_runtime_ux.py`. They are kept non-executable (`0644`) and guarded by `.rig/_rig_guard.sh`; accidental execution exits immediately with code `2` unless invoked as:

```bash
QS_KDE_WAYLAND_RIG_TESTS=1 bash .rig/<script>.sh --run-legacy-rig
```
