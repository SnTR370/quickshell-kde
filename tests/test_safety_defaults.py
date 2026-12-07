#!/usr/bin/env python3
"""Mock-based and static regression tests for safe-by-default test infrastructure.

Zero real GUI, Wayland compositor, Quickshell, qmltestrunner, live D-Bus, or
`dbus-run-session` processes are ever started by this suite.

Verifies:
  S1  Opt-in gates (`QS_KDE_OFFSCREEN_TESTS`, `QS_KDE_WAYLAND_RIG_TESTS`,
      `QS_KDE_LIVE_SESSION_TESTS`) are strictly disabled unless equal to `'1'`,
      and `disabled_opt_in_env()` explicitly sets all runtime opt-ins to `'0'`.
  S2  Restricted D-Bus configuration (`write_isolated_dbus_config`,
      `validate_dbus_config`) blocks host service auto-activation via an empty
      `<servicedir>` with zero `<standard_session_servicedirs/>` or `<include>`
      directives, and `QT_NO_XDG_DESKTOP_PORTAL=1` alone is never accepted as
      a standalone guarantee.
  S3  `preflight_isolated_env()` fails closed (`IsolationError`) on session,
      agent, credential, XDG search path, permission, or QPA ordering violations.
  S4  `run_isolated_dbus_session()` (mocked `subprocess.Popen` + `os.killpg`)
      never falls back to the host session when opt-in or `dbus-run-session`
      is missing, passes `--config-file=`, runs in a new session, and cleans
      up the entire process group (`SIGTERM` -> `SIGKILL`) on timeout or
      exception.
  S5  Wayland socket readiness (`wait_for_wayland_socket`,
      `verified_wayland_client_env`, `run_wayland_shell_smoke_inner`) refuses
      missing, regular-file, symlinked, or out-of-runtime sockets, aborts early
      if the compositor exits before creating its socket, and never spawns a
      Wayland client until a real `AF_UNIX` socket (`S_ISSOCK`) is verified.
  S6  Discovery & `.rig` safety: importing all `tests/test_*.py` modules and
      running every gated runtime test class/method with opt-ins disabled
      performs ZERO subprocess calls and skips cleanly; legacy `.rig/*.sh`
      scripts are non-executable (`0644`) and refuse accidental execution.
"""

from __future__ import annotations

import ast
import io
import os
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(TESTS_DIR)
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)

import qs_test_env  # noqa: E402
from qs_test_env import (  # noqa: E402
    ALL_RUNTIME_OPT_IN_VARS,
    DBUS_CONFIG_ENV_VAR,
    LEGACY_RIG_OPT_IN_ENV,
    LIVE_SESSION_TESTS_ENV,
    OFFSCREEN_TESTS_ENV,
    WAYLAND_RIG_TESTS_ENV,
    IsolationError,
    disabled_opt_in_env,
    is_opt_in_enabled,
    isolated_probe_env,
    live_session_tests_enabled,
    offscreen_tests_enabled,
    preflight_isolated_env,
    require_live_session_tests,
    require_offscreen_tests,
    require_wayland_rig_tests,
    run_isolated_command,
    run_isolated_dbus_session,
    run_isolated_probe,
    run_wayland_shell_smoke_inner,
    terminate_process_group,
    validate_dbus_config,
    verified_wayland_client_env,
    wait_for_wayland_socket,
    wayland_rig_tests_enabled,
    write_isolated_dbus_config,
)


class TestOptInGates(unittest.TestCase):
    """S1: centralized opt-in gates default to off and require exact '1'."""

    def test_opt_ins_reject_unset_and_non_one_values(self):
        for bad in (None, "", "0", "false", "true", "yes", "on", "2", " 1 "):
            env = {} if bad is None else {
                OFFSCREEN_TESTS_ENV: bad,
                WAYLAND_RIG_TESTS_ENV: bad,
                LIVE_SESSION_TESTS_ENV: bad,
            }
            self.assertFalse(offscreen_tests_enabled(env), f"accepted {bad!r}")
            self.assertFalse(wayland_rig_tests_enabled(env), f"accepted {bad!r}")
            self.assertFalse(live_session_tests_enabled(env), f"accepted {bad!r}")

    def test_opt_ins_are_independent(self):
        self.assertTrue(offscreen_tests_enabled({OFFSCREEN_TESTS_ENV: "1"}))
        self.assertFalse(wayland_rig_tests_enabled({OFFSCREEN_TESTS_ENV: "1"}))
        self.assertFalse(live_session_tests_enabled({OFFSCREEN_TESTS_ENV: "1"}))

        self.assertTrue(wayland_rig_tests_enabled({WAYLAND_RIG_TESTS_ENV: "1"}))
        self.assertFalse(offscreen_tests_enabled({WAYLAND_RIG_TESTS_ENV: "1"}))

        self.assertTrue(live_session_tests_enabled({LIVE_SESSION_TESTS_ENV: "1"}))
        self.assertFalse(offscreen_tests_enabled({LIVE_SESSION_TESTS_ENV: "1"}))

    def test_require_helpers_skip_when_disabled_and_pass_when_enabled(self):
        checks = (
            (OFFSCREEN_TESTS_ENV, require_offscreen_tests),
            (WAYLAND_RIG_TESTS_ENV, require_wayland_rig_tests),
            (LIVE_SESSION_TESTS_ENV, require_live_session_tests),
        )
        for var, fn in checks:
            with mock.patch.dict(os.environ, {var: "0"}, clear=False):
                with self.assertRaises(unittest.SkipTest) as ctx:
                    fn("unit-check")
                self.assertIn(f"{var}=1", str(ctx.exception))
            with mock.patch.dict(os.environ, {var: "1"}, clear=False):
                fn("unit-check")  # must not raise

    def test_disabled_opt_in_env_forces_zero(self):
        base = {
            "PATH": "/usr/bin:/bin",
            OFFSCREEN_TESTS_ENV: "1",
            WAYLAND_RIG_TESTS_ENV: "1",
            LIVE_SESSION_TESTS_ENV: "1",
            LEGACY_RIG_OPT_IN_ENV: "1",
        }
        out = disabled_opt_in_env(base)
        for var in ALL_RUNTIME_OPT_IN_VARS + (LEGACY_RIG_OPT_IN_ENV,):
            self.assertEqual(out[var], "0")
            self.assertFalse(is_opt_in_enabled(var, out))


class TestRestrictedDBusAndPreflight(unittest.TestCase):
    """S2 & S3: restricted D-Bus XML validation and fail-closed env preflight."""

    def test_restricted_dbus_config_structure_and_permissions(self):
        with tempfile.TemporaryDirectory(prefix="qs-dbus-conf-") as tmpdir:
            conf_path = write_isolated_dbus_config(tmpdir)
            validate_dbus_config(conf_path)
            self.assertEqual(stat.S_IMODE(os.stat(conf_path).st_mode), 0o600)

            with open(conf_path, encoding="utf-8") as fh:
                raw = fh.read()
            for forbidden in (
                "standard_session_servicedirs",
                "/usr/share/dbus-1/services",
                "<include",
                "<includedir",
                "<servicehelper",
            ):
                self.assertNotIn(forbidden, raw.lower())

            root = ET.fromstring(raw)
            self.assertEqual(root.tag, "busconfig")
            self.assertEqual(root.findtext("type"), "session")
            servicedirs = [el.text for el in root.findall("servicedir")]
            self.assertEqual(len(servicedirs), 1)
            self.assertEqual(os.listdir(servicedirs[0]), [])
            self.assertEqual(stat.S_IMODE(os.stat(servicedirs[0]).st_mode), 0o700)

    def test_validate_dbus_config_rejects_unsafe_configs(self):
        with tempfile.TemporaryDirectory(prefix="qs-dbus-bad-") as tmpdir:
            # 1. Missing file
            with self.assertRaises(IsolationError):
                validate_dbus_config(os.path.join(tmpdir, "missing.conf"))

            # 2. <standard_session_servicedirs/> present
            bad_std = os.path.join(tmpdir, "std.conf")
            with open(bad_std, "w", encoding="utf-8") as fh:
                fh.write("<busconfig><standard_session_servicedirs/></busconfig>")
            with self.assertRaises(IsolationError):
                validate_dbus_config(bad_std)

            # 3. <include> directive present
            bad_inc = os.path.join(tmpdir, "inc.conf")
            with open(bad_inc, "w", encoding="utf-8") as fh:
                fh.write('<busconfig><include>/usr/share/dbus-1/session.conf</include></busconfig>')
            with self.assertRaises(IsolationError):
                validate_dbus_config(bad_inc)

            # 4. Non-empty <servicedir> (would allow D-Bus auto-activation)
            conf_path = write_isolated_dbus_config(tmpdir)
            svc_dir = os.path.join(tmpdir, "dbus-empty-services")
            leaked_service = os.path.join(svc_dir, "org.freedesktop.portal.Desktop.service")
            with open(leaked_service, "w", encoding="utf-8") as fh:
                fh.write("[D-BUS Service]\nName=org.freedesktop.portal.Desktop\nExec=/bin/false\n")
            with self.assertRaises(IsolationError) as ctx:
                validate_dbus_config(conf_path)
            self.assertIn("must be empty", str(ctx.exception))

    def test_portal_env_var_alone_is_never_sufficient(self):
        """Requirement 4: QT_NO_XDG_DESKTOP_PORTAL=1 without restricted D-Bus config fails closed."""
        with tempfile.TemporaryDirectory(prefix="qs-portal-only-") as tmpdir:
            env = isolated_probe_env(tmpdir)
            env["QT_NO_XDG_DESKTOP_PORTAL"] = "1"
            os.unlink(env[DBUS_CONFIG_ENV_VAR])
            with self.assertRaises(IsolationError):
                preflight_isolated_env(env)

    def test_preflight_rejects_session_leaks_and_bad_dirs(self):
        host_home = qs_test_env._host_real_home()
        with tempfile.TemporaryDirectory(prefix="qs-preflight-") as tmpdir:
            base = isolated_probe_env(tmpdir)
            preflight_isolated_env(base)  # baseline clean

            # Leaked session / agent / credential variables
            for bad_var, bad_val in (
                ("WAYLAND_DISPLAY", "wayland-0"),
                ("DISPLAY", ":0"),
                ("DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus"),
                ("PIPEWIRE_REMOTE", "pipewire-0"),
                ("SSH_AUTH_SOCK", "/tmp/ssh.sock"),
                ("KWALLETD_SOCKET", "/run/user/1000/kwallet5.socket"),
                ("GITHUB_API_TOKEN", "secret123"),
                ("KDE_FULL_SESSION", "true"),
                ("XDG_CURRENT_DESKTOP", "KDE"),
            ):
                mut = dict(base, **{bad_var: bad_val})
                with self.assertRaises(IsolationError, msg=f"failed to reject {bad_var}"):
                    preflight_isolated_env(mut)

            # KDE session simulation allowed ONLY when explicitly requested
            sim = dict(base, XDG_CURRENT_DESKTOP="KDE", KDE_FULL_SESSION="true")
            preflight_isolated_env(sim, allow_kde_session_simulation=True)

            # Host HOME / ~/.config / /run/user / repo leaks
            for key, bad_dir in (
                ("HOME", host_home),
                ("XDG_CONFIG_HOME", os.path.join(host_home, ".config")),
                ("XDG_DATA_HOME", os.path.join(host_home, ".local", "share")),
                ("XDG_RUNTIME_DIR", "/run/user/1000"),
                ("XDG_CONFIG_HOME", REPO_DIR),
            ):
                mut = dict(base, **{key: bad_dir})
                with self.assertRaises(IsolationError, msg=f"failed to reject {key}={bad_dir}"):
                    preflight_isolated_env(mut)

            # XDG_DATA_DIRS host leak
            mut_search = dict(
                base,
                XDG_DATA_DIRS=f"{os.path.join(host_home, '.local/share')}:/usr/share",
            )
            with self.assertRaises(IsolationError):
                preflight_isolated_env(mut_search)

            # Outer QT_QPA_PLATFORM=wayland forbidden
            mut_qpa = dict(base, QT_QPA_PLATFORM="wayland")
            with self.assertRaises(IsolationError):
                preflight_isolated_env(mut_qpa, allow_wayland_qpa=False)

            # Non-0700 XDG_RUNTIME_DIR rejected
            os.chmod(base["XDG_RUNTIME_DIR"], 0o755)
            try:
                with self.assertRaises(IsolationError):
                    preflight_isolated_env(base)
            finally:
                os.chmod(base["XDG_RUNTIME_DIR"], 0o700)


class TestFailClosedAndProcessGroupCleanupMocked(unittest.TestCase):
    """S4: mocked subprocess/killpg tests proving fail-closed no-fallback and cleanup."""

    def test_refuses_execution_when_opt_in_disabled(self):
        with tempfile.TemporaryDirectory(prefix="qs-no-optin-") as tmpdir:
            env = isolated_probe_env(tmpdir)
            with mock.patch.object(subprocess, "Popen") as popen_mock:
                with self.assertRaises(IsolationError) as ctx:
                    run_isolated_probe(
                        "/tmp/fake.qml",
                        env,
                        caller_env=disabled_opt_in_env({"PATH": "/usr/bin"}),
                    )
                self.assertIn(OFFSCREEN_TESTS_ENV, str(ctx.exception))
                popen_mock.assert_not_called()

    def test_never_falls_back_to_host_when_dbus_run_session_missing(self):
        with tempfile.TemporaryDirectory(prefix="qs-nodbus-") as tmpdir:
            env = isolated_probe_env(tmpdir)
            with mock.patch.object(shutil, "which", return_value=None):
                with mock.patch.object(subprocess, "Popen") as popen_mock:
                    with self.assertRaises(IsolationError) as ctx:
                        run_isolated_command(
                            ["echo", "hi"],
                            env,
                            caller_env={OFFSCREEN_TESTS_ENV: "1"},
                        )
                    self.assertIn("refusing to fall back to host session", str(ctx.exception))
                    popen_mock.assert_not_called()

    def test_mocked_launch_uses_restricted_dbus_config_and_new_session(self):
        with tempfile.TemporaryDirectory(prefix="qs-mockok-") as tmpdir:
            env = isolated_probe_env(tmpdir)
            fake_proc = mock.MagicMock()
            fake_proc.pid = 43210
            fake_proc.returncode = 0
            fake_proc.communicate.return_value = ("OK\n", "")

            with mock.patch.object(shutil, "which", return_value="/usr/bin/dbus-run-session"):
                with mock.patch.object(subprocess, "Popen", return_value=fake_proc) as popen_mock:
                    with mock.patch.object(os, "killpg", side_effect=ProcessLookupError) as killpg_mock:
                        res = run_isolated_probe(
                            "/tmp/probe.qml",
                            env,
                            timeout=12,
                            caller_env={OFFSCREEN_TESTS_ENV: "1"},
                        )

            self.assertEqual(res.returncode, 0)
            self.assertEqual(res.stdout, "OK\n")
            popen_mock.assert_called_once()
            argv = popen_mock.call_args.args[0]
            self.assertEqual(
                argv[:3],
                [
                    "/usr/bin/dbus-run-session",
                    f"--config-file={env[DBUS_CONFIG_ENV_VAR]}",
                    "--",
                ],
            )
            self.assertEqual(argv[3:], ["quickshell", "-p", "/tmp/probe.qml", "--no-duplicate"])
            self.assertIs(popen_mock.call_args.kwargs["start_new_session"], True)
            self.assertEqual(popen_mock.call_args.kwargs["env"], env)
            killpg_mock.assert_called_with(43210, signal.SIGTERM)

    def test_timeout_escalates_sigterm_to_sigkill_on_process_group(self):
        with tempfile.TemporaryDirectory(prefix="qs-mocktimeout-") as tmpdir:
            env = isolated_probe_env(tmpdir)
            fake_proc = mock.MagicMock()
            fake_proc.pid = 54321
            fake_proc.stdout = io.StringIO()
            fake_proc.stderr = io.StringIO()
            fake_proc.communicate.side_effect = [
                subprocess.TimeoutExpired(cmd=["dbus-run-session"], timeout=5),
                ("", ""),
            ]

            signals_sent = []

            def fake_killpg(pgid, sig):
                signals_sent.append((pgid, sig))
                if sig == signal.SIGKILL:
                    return
                # Simulate group staying alive through SIGTERM + signal 0 probes.
                return

            with mock.patch.object(shutil, "which", return_value="/usr/bin/dbus-run-session"):
                with mock.patch.object(subprocess, "Popen", return_value=fake_proc):
                    with mock.patch.object(os, "killpg", side_effect=fake_killpg):
                        with mock.patch.object(qs_test_env.time, "sleep"):
                            # Advance monotonic clock so grace window elapses immediately.
                            clock = iter([0.0, 0.1, 3.0, 3.1, 3.2, 4.0, 5.0])
                            with mock.patch.object(qs_test_env.time, "monotonic", side_effect=lambda: next(clock, 10.0)):
                                with self.assertRaises(subprocess.TimeoutExpired):
                                    run_isolated_command(
                                        ["sleep", "99"],
                                        env,
                                        timeout=5,
                                        caller_env={OFFSCREEN_TESTS_ENV: "1"},
                                    )

            self.assertIn((54321, signal.SIGTERM), signals_sent)
            self.assertIn((54321, signal.SIGKILL), signals_sent)

    def test_interrupt_cleans_up_process_group_and_reraises(self):
        with tempfile.TemporaryDirectory(prefix="qs-mockint-") as tmpdir:
            env = isolated_probe_env(tmpdir)
            fake_proc = mock.MagicMock()
            fake_proc.pid = 65432
            fake_proc.stdout = io.StringIO()
            fake_proc.stderr = io.StringIO()
            fake_proc.communicate.side_effect = [KeyboardInterrupt(), ("", "")]

            signals_sent = []

            def fake_killpg(pgid, sig):
                signals_sent.append((pgid, sig))
                if sig == 0:
                    raise ProcessLookupError

            with mock.patch.object(shutil, "which", return_value="/usr/bin/dbus-run-session"):
                with mock.patch.object(subprocess, "Popen", return_value=fake_proc):
                    with mock.patch.object(os, "killpg", side_effect=fake_killpg):
                        with self.assertRaises(KeyboardInterrupt):
                            run_isolated_command(
                                ["sleep", "99"],
                                env,
                                timeout=5,
                                caller_env={WAYLAND_RIG_TESTS_ENV: "1"},
                            )

            self.assertIn((65432, signal.SIGTERM), signals_sent)

    def test_terminate_process_group_ignores_invalid_pgids(self):
        with mock.patch.object(os, "killpg") as killpg_mock:
            terminate_process_group(0)
            terminate_process_group(1)
            terminate_process_group(-5)
            killpg_mock.assert_not_called()


class TestWaylandSocketReadinessContract(unittest.TestCase):
    """S5: Wayland clients never receive QT_QPA_PLATFORM=wayland until S_ISSOCK is ready."""

    def test_verified_wayland_client_env_rejects_unready_non_socket_and_symlink(self):
        with tempfile.TemporaryDirectory(prefix="qs-wlsock-") as tmpdir, \
             tempfile.TemporaryDirectory(prefix="qs-wloutside-") as outdir:
            env = isolated_probe_env(tmpdir)
            rt = env["XDG_RUNTIME_DIR"]

            # 1. Missing socket
            with self.assertRaises(IsolationError):
                verified_wayland_client_env(env, "missing-0")

            # 2. Regular file pretending to be a socket
            reg_path = os.path.join(rt, "regular-file")
            with open(reg_path, "w", encoding="utf-8") as fh:
                fh.write("not a socket")
            with self.assertRaises(IsolationError):
                verified_wayland_client_env(env, "regular-file")

            # 3. Path traversal / slash in socket name
            for bad_name in ("../escape", "sub/sock", ".", "..", ""):
                with self.assertRaises(IsolationError):
                    verified_wayland_client_env(env, bad_name)

            # 4. Symlink inside XDG_RUNTIME_DIR pointing to an outside AF_UNIX socket
            outside_sock_path = os.path.join(outdir, "ext.sock")
            ext_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                ext_sock.bind(outside_sock_path)
                os.symlink(outside_sock_path, os.path.join(rt, "symlink-sock"))
                with self.assertRaises(IsolationError) as ctx:
                    verified_wayland_client_env(env, "symlink-sock")
                self.assertIn("symlink", str(ctx.exception))
            finally:
                ext_sock.close()

            # 5. Real private AF_UNIX socket inside XDG_RUNTIME_DIR succeeds
            priv_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                priv_sock.bind(os.path.join(rt, "kwin-priv-0"))
                waited = wait_for_wayland_socket(rt, "kwin-priv-0", timeout=1.0)
                self.assertEqual(waited, os.path.join(rt, "kwin-priv-0"))

                # Host D-Bus address on base_env is still rejected
                bad_bus = dict(env, DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/1000/bus")
                with self.assertRaises(IsolationError):
                    verified_wayland_client_env(bad_bus, "kwin-priv-0")

                # Private D-Bus address inside XDG_RUNTIME_DIR is accepted
                priv_bus = dict(env, DBUS_SESSION_BUS_ADDRESS=f"unix:path={rt}/bus")
                client_env = verified_wayland_client_env(priv_bus, "kwin-priv-0")
                self.assertEqual(client_env["QT_QPA_PLATFORM"], "wayland")
                self.assertEqual(client_env["WAYLAND_DISPLAY"], "kwin-priv-0")
            finally:
                priv_sock.close()

    def test_wait_for_wayland_socket_fails_fast_when_compositor_exits(self):
        with tempfile.TemporaryDirectory(prefix="qs-wldead-") as tmpdir:
            env = isolated_probe_env(tmpdir)
            dead_kwin = mock.MagicMock()
            dead_kwin.poll.return_value = 1
            dead_kwin.returncode = 1
            with self.assertRaises(IsolationError) as ctx:
                wait_for_wayland_socket(
                    env["XDG_RUNTIME_DIR"], "never-created", timeout=5.0, compositor_proc=dead_kwin
                )
            self.assertIn("compositor exited prematurely", str(ctx.exception))

    def test_smoke_inner_never_starts_quickshell_if_compositor_socket_unready(self):
        with tempfile.TemporaryDirectory(prefix="qs-smokeinner-") as tmpdir:
            env = isolated_probe_env(tmpdir)
            env["XDG_CURRENT_DESKTOP"] = "KDE"
            env["KDE_FULL_SESSION"] = "true"

            dead_kwin = mock.MagicMock()
            dead_kwin.pid = 77777
            dead_kwin.poll.return_value = 2
            dead_kwin.returncode = 2

            spawned_cmds = []

            def fake_popen(cmd, *args, **kwargs):
                spawned_cmds.append(list(cmd))
                return dead_kwin

            with mock.patch.dict(os.environ, env, clear=True):
                with mock.patch.object(subprocess, "Popen", side_effect=fake_popen):
                    with mock.patch.object(os, "killpg", side_effect=ProcessLookupError) as killpg_mock:
                        with self.assertRaises(IsolationError):
                            run_wayland_shell_smoke_inner(tmpdir, startup_wait_s=0.01)

            self.assertEqual(len(spawned_cmds), 1)
            self.assertEqual(spawned_cmds[0][0], "kwin_wayland")
            self.assertFalse(
                any("quickshell" in c[0] for c in spawned_cmds),
                "quickshell must never start when the compositor socket is unready",
            )
            killpg_mock.assert_called_with(77777, signal.SIGTERM)


class TestDiscoveryAndLegacyRigSafety(unittest.TestCase):
    """S6: zero import-time spawns, clean skip of all gated suites, and .rig refusal."""

    GATED_TARGETS = (
        ("test_anchored_popup_baseline", "TestAnchoredPopupBaseline", None),
        ("test_slider_binding", "TestSliderBinding", None),
        ("test_dock_keyboard", "TestDockKeyboardRuntime", None),
        ("test_dock_fixed_input", "TestKWinRigFixedDockInput", None),
        ("test_dock_monitor_profiles", "TestMonitorProfilesRuntimeE2E", None),
        ("test_dock_notification_badges", "TestNotificationBadgesRuntimeE2E", None),
        ("test_dock_opacity", "TestDockOpacityRuntime", None),
        ("test_dock_stacks", "TestStacksRuntimeE2E", None),
        ("test_topbar_visual_ux", "TestBarStyleRuntime", None),
        ("test_json_store", "TestJsonStoreRuntime", None),
        ("test_layout_presets", "TestPresetRuntimeE2E", None),
        ("test_kwin_bridge_integration", "TestKWinBridgeIntegration", None),
        ("test_kwin_call_frequency", "TestKWinCallFrequency", None),
        ("test_dock_meta_shortcuts", "TestKWinRigIntegration", None),
        ("test_bridge_fallback", "TestBridgePluginFallback", "test_01_missing_plugin_degrades_to_loader_error"),
        ("test_bridge_fallback", "TestBridgePluginFallback", "test_02_incompatible_plugin_degrades_to_loader_error"),
        ("test_bridge_fallback", "TestBridgePluginFallback", "test_03_built_plugin_loads_ready"),
        ("test_dock_file_drop", "TestRuntimeFileDrop", "test_runtime_drop_handling_logic"),
        ("test_dock_magnification", "TestRuntimeMagnification", "test_runtime_scale_displacement_and_axis_switch"),
        ("test_theme_service", "TestThemeServiceValidation", "test_probe_validation_results"),
        ("test_isolation_contract", "TestIsolationContract", "test_c3_runtime_proof_probe_has_no_live_session"),
        ("test_milestone_3a", "TestMilestone3A", "test_09_quickshell_startup_smoke_test"),
        ("test_milestone_3a", "TestMilestone3A", "test_10b_runtime_tray_visibility_and_id_collisions"),
        ("test_milestone_3a", "TestMilestone3A", "test_11_window_identity_and_ghost_dock_prevention"),
        ("test_milestone_3a", "TestMilestone3A", "test_12_kwin_metadata_cache_edge_cases"),
        ("test_milestone_3a", "TestMilestone3A", "test_13b_runtime_kwin_window_actions"),
        ("test_milestone_3a", "TestMilestone3A", "test_16_json_store_and_config_service_durability"),
        ("test_runtime_ux", "TestDesktopUX", "test_08_live_dbus_brightness_display_discovery"),
        ("test_runtime_ux", "TestDesktopUX", "test_11_quickshell_process_startup_smoke_test"),
        ("test_runtime_ux", "TestDesktopUX", "test_12_live_kwin_running_apps_enumeration"),
        ("test_runtime_ux", "TestDesktopUX", "test_19b_dock_autohide_qmltest_offscreen"),
        ("test_dock_blitz", "TestDockBlitz", "test_09_runtime_click_bounce_magnification_preservation"),
        ("test_dock_blitz", "TestDockBlitz", "test_11_runtime_window_cycling_forward_reverse_and_edge_cases"),
        ("test_dock_blitz", "TestDockBlitz", "test_12_runtime_pinned_ordering_persistence_and_edge_cases"),
        ("test_dock_blitz", "TestDockBlitz", "test_14_runtime_horizontal_and_vertical_drag_reordering_and_persistence"),
        ("test_dock_blitz", "TestDockBlitz", "test_15_runtime_drag_to_pin_running_apps_and_session_pin_unpin"),
        ("test_dock_blitz", "TestDockBlitz", "test_16_runtime_drag_cancellation_invalid_drops_and_interaction_safety"),
        ("test_dock_blitz", "TestDockBlitz", "test_17_runtime_window_state_reconciliation_identity_and_cycling_reliability"),
        ("test_dock_blitz", "TestDockBlitz", "test_18_runtime_pin_atomicity_canonical_dedup_and_mid_drag_disappearance"),
        ("test_dock_blitz", "TestDockBlitz", "test_19_runtime_kwin_native_window_actions_and_capabilities"),
        ("test_dock_blitz", "TestDockBlitz", "test_20b_runtime_xdg_desktop_quick_actions"),
    )

    def test_no_top_level_import_time_spawns_in_test_sources(self):
        spawn_names = {
            "subprocess.run", "subprocess.Popen", "subprocess.call",
            "subprocess.check_call", "subprocess.check_output",
            "os.system", "os.popen",
            "run_isolated_probe", "run_isolated_command", "run_isolated_dbus_session",
        }
        paths = [
            os.path.join(TESTS_DIR, f)
            for f in sorted(os.listdir(TESTS_DIR))
            if f.endswith(".py")
        ]
        paths.append(os.path.join(REPO_DIR, "modules", "controlcenter", "test_controlcenter.py"))

        offenders = []
        for path in paths:
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), filename=path)
            for stmt in tree.body:
                if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    continue
                if isinstance(stmt, ast.If):
                    # Allow `if __name__ == "__main__":` blocks.
                    test_src = ast.unparse(stmt.test)
                    if "__name__" in test_src and "__main__" in test_src:
                        continue
                for node in ast.walk(stmt):
                    if not isinstance(node, ast.Call):
                        continue
                    parts = []
                    cur = node.func
                    while isinstance(cur, ast.Attribute):
                        parts.append(cur.attr)
                        cur = cur.value
                    if isinstance(cur, ast.Name):
                        parts.append(cur.id)
                        dotted = ".".join(reversed(parts))
                        if dotted in spawn_names:
                            offenders.append(f"{os.path.relpath(path, REPO_DIR)}:{node.lineno} calls {dotted} at import time")
        self.assertEqual(offenders, [])

    def test_discover_import_and_gated_suites_spawn_zero_subprocesses_by_default(self):
        def forbidden_spawn(*args, **kwargs):
            raise AssertionError(f"Forbidden subprocess call during default discovery/skip: {args!r}")

        clean_env = disabled_opt_in_env(os.environ)
        with mock.patch.dict(os.environ, clean_env, clear=True):
            with mock.patch.object(subprocess, "Popen", side_effect=forbidden_spawn), \
                 mock.patch.object(subprocess, "run", side_effect=forbidden_spawn), \
                 mock.patch.object(subprocess, "check_output", side_effect=forbidden_spawn):
                loader = unittest.TestLoader()
                discovered = loader.discover(TESTS_DIR)
                self.assertGreater(discovered.countTestCases(), 100)

                suite = unittest.TestSuite()
                for mod_name, cls_name, meth_name in self.GATED_TARGETS:
                    mod = __import__(mod_name)
                    cls = getattr(mod, cls_name)
                    if meth_name is None:
                        suite.addTests(loader.loadTestsFromTestCase(cls))
                    else:
                        suite.addTest(cls(meth_name))
                # Also include ControlCenter runtime probe loaded via shim
                cc_mod = __import__("test_controlcenter_module")
                suite.addTest(cc_mod._module.TestControlCenterModule(
                    "test_09_live_qml_runtime_controlcenter_and_bar_integration"
                ))

                stream = io.StringIO()
                result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)
                self.assertEqual(result.errors, [], stream.getvalue())
                self.assertEqual(result.failures, [], stream.getvalue())
                self.assertTrue(result.skipped, "gated suites must skip by default")
                # Class-level skips (setUpClass) are not counted in testsRun;
                # every test that did start must have been skipped individually.
                method_skips = [s for s in result.skipped if isinstance(s[0], unittest.TestCase)]
                self.assertEqual(len(method_skips), result.testsRun, stream.getvalue())

    def test_legacy_rig_scripts_are_non_executable_and_refuse_default_execution(self):
        rig_dir = os.path.join(REPO_DIR, ".rig")
        scripts = sorted(f for f in os.listdir(rig_dir) if f.endswith(".sh"))
        self.assertGreaterEqual(len(scripts), 6)

        for name in scripts:
            path = os.path.join(rig_dir, name)
            mode = stat.S_IMODE(os.stat(path).st_mode)
            self.assertEqual(
                mode & 0o111, 0, f".rig/{name} must not have executable bits set (got {oct(mode)})"
            )
            if name == "_rig_guard.sh":
                continue
            with open(path, encoding="utf-8") as fh:
                content = fh.read()
            self.assertTrue(
                "_rig_guard.sh" in content or "QS_KDE_INTERNAL_RIG_INNER" in content,
                f".rig/{name} lacks opt-in safety guard",
            )
            proc = subprocess.run(
                ["bash", path],
                env=disabled_opt_in_env({"PATH": os.environ.get("PATH", "/usr/bin:/bin")}),
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(proc.returncode, 2, f".rig/{name} did not exit 2 on unguarded run")
            self.assertIn("REFUSED:", proc.stderr)


if __name__ == "__main__":
    unittest.main()
