#!/usr/bin/env python3
"""Session-safe launch harness and opt-in gates for test probes and compositor rigs.

Single source of truth for the Colosseum safe-by-default test contract:

  1. Safe-by-default opt-in gates:
     - `QS_KDE_OFFSCREEN_TESTS=1` enables isolated offscreen QML/Quickshell probes.
     - `QS_KDE_WAYLAND_RIG_TESTS=1` enables isolated nested `kwin_wayland --virtual` rigs.
     - `QS_KDE_LIVE_SESSION_TESTS=1` enables live host D-Bus/session integration checks.
     Normal `python3 -m unittest discover -s tests` runs ONLY static and pure
     computational tests; `run_isolated_dbus_session()` also enforces opt-in
     fail-closed before spawning any subprocess.

  2. Restricted private D-Bus configuration (zero host service auto-activation):
     Every isolated bus uses `dbus-run-session --config-file=<isolated.conf> --`
     with an explicit empty `<servicedir>` and NO `<standard_session_servicedirs/>`,
     `<include>`, `<includedir>`, or `<servicehelper>` directives. Host services
     (`xdg-desktop-portal`, `xdg-desktop-portal-kde`, `ksecretd`, `kwalletd6`,
     `plasma_waitforname`, etc.) cannot be auto-activated on the private test bus.

  3. Strict environment sanitization & private HOME/XDG confinement:
     Wayland/X11 handles, D-Bus addresses, PipeWire/PulseAudio sockets, KDE/XDG
     session identifiers, SSH/GPG/wallet agent sockets, runtime opt-in flags,
     and credential-shaped variables are stripped. `HOME`, `XDG_RUNTIME_DIR`
     (mode `0700`), `PIPEWIRE_RUNTIME_DIR`, and all `XDG_*_HOME` directories
     point to caller-owned temporary directories outside the real user's `$HOME`
     and `/run/user`. `XDG_DATA_DIRS` and `XDG_CONFIG_DIRS` are scrubbed of host
     home and `/run/user` paths.

  4. Compositor socket readiness & QPA ordering:
     Outer D-Bus session environments ALWAYS keep `QT_QPA_PLATFORM=offscreen`
     with `WAYLAND_DISPLAY` unset. Wayland clients must use
     `wait_for_wayland_socket()` + `verified_wayland_client_env()`, which verify
     that a real non-symlink Unix domain socket (`S_ISSOCK`) exists inside the
     private `XDG_RUNTIME_DIR` before allowing `QT_QPA_PLATFORM=wayland`.
     Environment hints like `QT_NO_XDG_DESKTOP_PORTAL=1` are set only as
     secondary hygiene and are NEVER accepted as a standalone safety guarantee.

  5. Fail-closed preflight & process-group cleanup:
     `preflight_isolated_env()` and `validate_dbus_config()` raise
     `IsolationError` before spawning any child if any invariant fails or if
     `dbus-run-session` is unavailable — there is NEVER a fallback to the host
     session. Subprocesses run in a dedicated session/process group
     (`start_new_session=True`) with `SIGTERM` -> `SIGKILL` process-group
     cleanup on timeout, interrupt, exception, and session teardown.

EXPLICIT NON-GUARANTEES:
  - `RLIMIT_CORE=(0, 0)`, `KDE_DEBUG=1`, and `KCRASH_AUTO_RESTART=0` are
    secondary crash-hygiene measures, not kernel/VM boundaries: when
    `kernel.core_pattern` pipes to `systemd-coredump`, an aborting child can
    still emit a host journal record even though disk core files are suppressed.
"""

from __future__ import annotations

import os
import pwd
import re
import resource
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import time
import unittest

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# --- Opt-in environment variable names ---------------------------------------

OFFSCREEN_TESTS_ENV = "QS_KDE_OFFSCREEN_TESTS"
WAYLAND_RIG_TESTS_ENV = "QS_KDE_WAYLAND_RIG_TESTS"
LIVE_SESSION_TESTS_ENV = "QS_KDE_LIVE_SESSION_TESTS"
LEGACY_RIG_OPT_IN_ENV = "QS_KDE_ALLOW_LEGACY_RIG"

ALL_RUNTIME_OPT_IN_VARS = (
    OFFSCREEN_TESTS_ENV,
    WAYLAND_RIG_TESTS_ENV,
    LIVE_SESSION_TESTS_ENV,
)

DBUS_CONFIG_ENV_VAR = "QS_TEST_DBUS_CONFIG"


class IsolationError(RuntimeError):
    """Raised fail-closed when any isolation or opt-in invariant is violated."""


# --- Opt-in query and skip helpers -------------------------------------------


def is_opt_in_enabled(var_name: str, env: dict | None = None) -> bool:
    """Return True iff `var_name` is explicitly set to `'1'`."""
    source = os.environ if env is None else env
    return source.get(var_name) == "1"


def offscreen_tests_enabled(env: dict | None = None) -> bool:
    return is_opt_in_enabled(OFFSCREEN_TESTS_ENV, env)


def wayland_rig_tests_enabled(env: dict | None = None) -> bool:
    return is_opt_in_enabled(WAYLAND_RIG_TESTS_ENV, env)


def live_session_tests_enabled(env: dict | None = None) -> bool:
    return is_opt_in_enabled(LIVE_SESSION_TESTS_ENV, env)


def require_offscreen_tests(detail: str = "") -> None:
    """Skip the calling test unless `QS_KDE_OFFSCREEN_TESTS=1` is set."""
    if not offscreen_tests_enabled():
        prefix = f"{detail}; " if detail else ""
        raise unittest.SkipTest(
            f"{prefix}offscreen runtime test skipped by default "
            f"(set {OFFSCREEN_TESTS_ENV}=1 to opt in)"
        )


def require_wayland_rig_tests(detail: str = "") -> None:
    """Skip the calling test unless `QS_KDE_WAYLAND_RIG_TESTS=1` is set."""
    if not wayland_rig_tests_enabled():
        prefix = f"{detail}; " if detail else ""
        raise unittest.SkipTest(
            f"{prefix}nested Wayland compositor rig test skipped by default "
            f"(set {WAYLAND_RIG_TESTS_ENV}=1 to opt in)"
        )


def require_live_session_tests(detail: str = "") -> None:
    """Skip the calling test unless `QS_KDE_LIVE_SESSION_TESTS=1` is set."""
    if not live_session_tests_enabled():
        prefix = f"{detail}; " if detail else ""
        raise unittest.SkipTest(
            f"{prefix}live session-bus test skipped by default "
            f"(set {LIVE_SESSION_TESTS_ENV}=1 to opt in)"
        )


def disabled_opt_in_env(base_env: dict | None = None) -> dict:
    """Return a copy of `base_env` (default `os.environ`) with all runtime opt-ins forced to `'0'`."""
    env = dict(os.environ if base_env is None else base_env)
    for var in ALL_RUNTIME_OPT_IN_VARS:
        env[var] = "0"
    env[LEGACY_RIG_OPT_IN_ENV] = "0"
    return env


# --- Environment sanitization constants --------------------------------------

# Variables that identify or grant access to the user's live graphical, audio,
# compositor, systemd, or D-Bus session. Never forwarded from host to probes.
SESSION_BOUND_VARS = (
    "WAYLAND_DISPLAY",
    "WAYLAND_SOCKET",
    "DISPLAY",
    "DBUS_SESSION_BUS_ADDRESS",
    "DBUS_SYSTEM_BUS_ADDRESS",
    "DBUS_STARTER_ADDRESS",
    "DBUS_STARTER_BUS_TYPE",
    "KDE_FULL_SESSION",
    "KDE_SESSION_UID",
    "KDE_SESSION_VERSION",
    "KDE_APPLICATIONS_AS_SCOPE",
    "XDG_CURRENT_DESKTOP",
    "XDG_SESSION_DESKTOP",
    "XDG_SESSION_TYPE",
    "XDG_SESSION_ID",
    "XDG_SESSION_CLASS",
    "XDG_SEAT",
    "XDG_SEAT_PATH",
    "XDG_SESSION_PATH",
    "XDG_VTNR",
    "DESKTOP_SESSION",
    "GDMSESSION",
    "SESSION_MANAGER",
    "JOURNAL_STREAM",
    "INVOCATION_ID",
    "SYSTEMD_EXEC_PID",
    "MANAGERPID",
    "PIPEWIRE_REMOTE",
    "PIPEWIRE_RUNTIME_DIR",
    "PULSE_SERVER",
    "PULSE_RUNTIME_PATH",
    "PULSE_COOKIE",
    "KWIN_DRM_DEVICES",
    "XAUTHORITY",
    "MIT-MAGIC-COOKIE-1-DISPLAY",
)

# Agent/broker sockets and credential-store handles.
AGENT_BOUND_VARS = (
    "SSH_AUTH_SOCK",
    "SSH_AGENT_PID",
    "SSH_AGENT_LAUNCHER",
    "SSH_ASKPASS",
    "GIT_ASKPASS",
    "GPG_AGENT_INFO",
    "GNUPGHOME",
    "GNOME_KEYRING_CONTROL",
    "GNOME_KEYRING_PID",
    "KWALLETD_SOCKET",
    "PAM_KWALLET5_LOGIN",
    "KSMSERVER",
    "STARTUP_ID",
    "PASSWORD_STORE_DIR",
    "KRB5CCNAME",
    "KUBECONFIG",
    "DOCKER_HOST",
)

# Conservative name-pattern sweep for secrets in developer shells.
SENSITIVE_NAME_PATTERNS = (
    re.compile(
        r"(?i)(API[_-]?KEY|SECRET|TOKEN|PASSWD|PASSWORD|CREDENTIAL|PRIVATE[_-]KEY)"
    ),
    re.compile(r"(?i)^AWS_(SECRET|SESSION)_"),
)

_KDE_SIMULATION_VARS = frozenset({"XDG_CURRENT_DESKTOP", "KDE_FULL_SESSION"})

_DBUS_CONF_TEMPLATE = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type>
  <keep_umask/>
  <listen>unix:tmpdir={runtime_dir}</listen>
  <auth>EXTERNAL</auth>
  <servicedir>{empty_services_dir}</servicedir>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>
"""

_FORBIDDEN_DBUS_TOKENS = (
    "<standard_session_servicedirs",
    "/usr/share/dbus-1/services",
    "<include",
    "<includedir",
    "<servicehelper",
)


def _is_sensitive(name: str) -> bool:
    return any(p.search(name) for p in SENSITIVE_NAME_PATTERNS)


def _host_real_home() -> str:
    """Return the real host user's home directory from passwd (ignores env HOME)."""
    try:
        return os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
    except KeyError:
        return os.path.realpath(os.path.expanduser("~"))


def _xml_escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


_HOST_PROFILE_SUBDIRS = (
    ".config",
    ".local",
    ".cache",
    ".ssh",
    ".gnupg",
    ".pki",
    ".kde",
    ".mozilla",
)


def _is_inside_or_equal(path: str, root: str) -> bool:
    real_path = os.path.realpath(path)
    real_root = os.path.realpath(root)
    if real_root == os.path.sep:
        return True
    return real_path == real_root or real_path.startswith(real_root + os.sep)


def _is_forbidden_host_dir(
    path: str, host_home: str, allow_custom_tmp_under_home: bool = False
) -> bool:
    real = os.path.realpath(path)
    if real == os.path.sep or real == host_home:
        return True
    if _is_inside_or_equal(real, REPO_DIR):
        return True
    for sub in _HOST_PROFILE_SUBDIRS:
        if _is_inside_or_equal(real, os.path.join(host_home, sub)):
            return True
    if not allow_custom_tmp_under_home and _is_inside_or_equal(real, host_home):
        return True
    return False


def _sanitize_xdg_search_dirs(raw: str | None, default_value: str, host_home: str) -> str:
    if not raw:
        return default_value
    kept = []
    for entry in raw.split(":"):
        if not entry or not os.path.isabs(entry):
            continue
        real = os.path.realpath(entry)
        if _is_inside_or_equal(real, host_home):
            continue
        if real == "/run/user" or real.startswith("/run/user/"):
            continue
        kept.append(entry)
    return ":".join(kept) if kept else default_value


# --- Restricted D-Bus configuration ------------------------------------------


def write_isolated_dbus_config(tmpdir: str, runtime_dir: str | None = None) -> str:
    """Write a restricted D-Bus session config with zero activatable host services."""
    if not tmpdir or not os.path.isabs(tmpdir):
        raise IsolationError(f"tmpdir must be a non-empty absolute path, got {tmpdir!r}")
    if runtime_dir is None:
        runtime_dir = os.path.join(tmpdir, "probe-runtime")
    os.makedirs(runtime_dir, mode=0o700, exist_ok=True)
    os.chmod(runtime_dir, 0o700)

    empty_services_dir = os.path.join(tmpdir, "dbus-empty-services")
    os.makedirs(empty_services_dir, mode=0o700, exist_ok=True)
    os.chmod(empty_services_dir, 0o700)
    existing = os.listdir(empty_services_dir)
    if existing:
        raise IsolationError(
            f"isolated D-Bus servicedir must be empty, found: {existing}"
        )

    conf_path = os.path.join(tmpdir, "isolated-dbus-session.conf")
    xml = _DBUS_CONF_TEMPLATE.format(
        runtime_dir=_xml_escape(os.path.realpath(runtime_dir)),
        empty_services_dir=_xml_escape(os.path.realpath(empty_services_dir)),
    )
    with open(conf_path, "w", encoding="utf-8") as fh:
        fh.write(xml)
    os.chmod(conf_path, 0o600)
    return conf_path


def validate_dbus_config(dbus_config_path: str | None) -> None:
    """Fail-closed validation of a restricted private D-Bus configuration file."""
    if not dbus_config_path or not os.path.isfile(dbus_config_path):
        raise IsolationError(f"restricted D-Bus config missing: {dbus_config_path!r}")
    with open(dbus_config_path, encoding="utf-8") as fh:
        content = fh.read()
    lower = content.lower()
    for token in _FORBIDDEN_DBUS_TOKENS:
        if token in lower:
            raise IsolationError(
                f"restricted D-Bus config {dbus_config_path} contains forbidden directive {token!r}"
            )
    servicedirs = re.findall(r"<servicedir>\s*([^<]+?)\s*</servicedir>", content)
    if not servicedirs:
        raise IsolationError(
            f"restricted D-Bus config {dbus_config_path} must declare an explicit empty <servicedir>"
        )
    host_home = _host_real_home()
    for sdir in servicedirs:
        if not os.path.isabs(sdir) or os.path.islink(sdir) or not os.path.isdir(sdir):
            raise IsolationError(f"D-Bus <servicedir> invalid or missing: {sdir!r}")
        if _is_inside_or_equal(sdir, host_home) or sdir.startswith("/usr") or sdir.startswith("/etc"):
            raise IsolationError(f"D-Bus <servicedir> points to a host path: {sdir!r}")
        entries = os.listdir(sdir)
        if entries:
            raise IsolationError(
                f"D-Bus <servicedir> {sdir!r} must be empty to block auto-activation, found: {entries}"
            )


# --- Environment construction & preflight ------------------------------------


def isolated_probe_env(tmpdir: str, base_env: dict | None = None) -> dict:
    """Return a sanitized environment confined to `tmpdir` with restricted D-Bus config."""
    if not tmpdir or not os.path.isabs(tmpdir):
        raise IsolationError(f"tmpdir must be a non-empty absolute path, got {tmpdir!r}")
    host_home = _host_real_home()
    if _is_forbidden_host_dir(tmpdir, host_home, allow_custom_tmp_under_home=True):
        raise IsolationError(
            f"isolated tmpdir {tmpdir!r} must not point to host HOME, repo, or user profile dirs"
        )

    env = dict(os.environ if base_env is None else base_env)
    for var in SESSION_BOUND_VARS + AGENT_BOUND_VARS + ALL_RUNTIME_OPT_IN_VARS + (LEGACY_RIG_OPT_IN_ENV,):
        env.pop(var, None)
    for var in [k for k in env if _is_sensitive(k)]:
        env.pop(var, None)

    runtime_dir = os.path.join(tmpdir, "probe-runtime")
    config_dir = os.path.join(tmpdir, "config")
    cache_dir = os.path.join(tmpdir, "cache")
    data_dir = os.path.join(tmpdir, "data")
    state_dir = os.path.join(tmpdir, "state")
    for d in (config_dir, cache_dir, data_dir, state_dir):
        os.makedirs(d, exist_ok=True)
    os.makedirs(runtime_dir, mode=0o700, exist_ok=True)
    os.chmod(runtime_dir, 0o700)

    dbus_conf = write_isolated_dbus_config(tmpdir, runtime_dir=runtime_dir)

    env["QT_QPA_PLATFORM"] = "offscreen"
    env["XDG_RUNTIME_DIR"] = runtime_dir
    env["PIPEWIRE_RUNTIME_DIR"] = runtime_dir
    env["XDG_CONFIG_HOME"] = config_dir
    env["XDG_CACHE_HOME"] = cache_dir
    env["XDG_DATA_HOME"] = data_dir
    env["XDG_STATE_HOME"] = state_dir
    env["XDG_DATA_DIRS"] = _sanitize_xdg_search_dirs(
        env.get("XDG_DATA_DIRS"), "/usr/local/share:/usr/share", host_home
    )
    env["XDG_CONFIG_DIRS"] = _sanitize_xdg_search_dirs(
        env.get("XDG_CONFIG_DIRS"), "/etc/xdg", host_home
    )
    env["HOME"] = tmpdir
    # Secondary hygiene only (never a standalone isolation guarantee; enforced by
    # restricted D-Bus config + stripped session handles + socket verification).
    env["QT_NO_XDG_DESKTOP_PORTAL"] = "1"
    env["KDE_DEBUG"] = "1"
    env["KCRASH_AUTO_RESTART"] = "0"
    env[DBUS_CONFIG_ENV_VAR] = dbus_conf
    return env


def preflight_isolated_env(
    env: dict,
    dbus_config_path: str | None = None,
    allow_wayland_qpa: bool = False,
    allow_kde_session_simulation: bool = False,
) -> None:
    """Verify all isolation invariants fail-closed before spawning any subprocess."""
    if not isinstance(env, dict):
        raise IsolationError("env must be a dictionary")
    host_home = _host_real_home()

    # 1. Forbidden session, agent, opt-in, and credential variables.
    for var in SESSION_BOUND_VARS + AGENT_BOUND_VARS:
        if var == "WAYLAND_DISPLAY" and allow_wayland_qpa:
            continue
        if var in _KDE_SIMULATION_VARS and allow_kde_session_simulation:
            continue
        if var == "PIPEWIRE_RUNTIME_DIR":
            pw_rt = env.get("PIPEWIRE_RUNTIME_DIR")
            xdg_rt = env.get("XDG_RUNTIME_DIR")
            if pw_rt and (not xdg_rt or os.path.realpath(pw_rt) != os.path.realpath(xdg_rt)):
                raise IsolationError(
                    f"PIPEWIRE_RUNTIME_DIR={pw_rt!r} must match private XDG_RUNTIME_DIR={xdg_rt!r}"
                )
            continue
        if var in env and env[var] != "":
            raise IsolationError(f"forbidden live-session/agent variable present: {var}")

    for var, val in env.items():
        if _is_sensitive(var) and val != "":
            raise IsolationError(f"credential-shaped variable present: {var}")

    # 2. Private HOME and XDG directories (never /, host HOME, /run/user, or system dirs).
    env_home_raw = env.get("HOME", "")
    custom_tmp_under_home = bool(
        env_home_raw
        and os.path.isabs(env_home_raw)
        and _is_inside_or_equal(env_home_raw, host_home)
        and not _is_forbidden_host_dir(env_home_raw, host_home, allow_custom_tmp_under_home=True)
    )
    for key in (
        "HOME",
        "XDG_RUNTIME_DIR",
        "XDG_CONFIG_HOME",
        "XDG_CACHE_HOME",
        "XDG_DATA_HOME",
        "XDG_STATE_HOME",
    ):
        val = env.get(key)
        if not val or not os.path.isabs(val):
            raise IsolationError(f"required isolated directory variable missing or relative: {key}")
        real = os.path.realpath(val)
        if _is_forbidden_host_dir(
            real, host_home, allow_custom_tmp_under_home=custom_tmp_under_home
        ):
            raise IsolationError(f"{key}={val!r} points inside host HOME/profile/repo ({host_home})")
        if real == "/run/user" or real.startswith("/run/user/"):
            raise IsolationError(f"{key}={val!r} points inside host /run/user ({real})")
        for sys_prefix in ("/etc", "/usr", "/boot"):
            if real == sys_prefix or real.startswith(sys_prefix + os.sep):
                raise IsolationError(f"{key}={val!r} points inside system path {sys_prefix}")

    for search_key in ("XDG_DATA_DIRS", "XDG_CONFIG_DIRS"):
        raw_dirs = env.get(search_key, "")
        for entry in raw_dirs.split(":"):
            if not entry:
                continue
            real_entry = os.path.realpath(entry)
            if _is_inside_or_equal(real_entry, host_home):
                raise IsolationError(f"{search_key} entry {entry!r} leaks host HOME")
            if real_entry == "/run/user" or real_entry.startswith("/run/user/"):
                raise IsolationError(f"{search_key} entry {entry!r} leaks /run/user")

    runtime_dir = env["XDG_RUNTIME_DIR"]
    if os.path.islink(runtime_dir) or not os.path.isdir(runtime_dir):
        raise IsolationError(
            f"XDG_RUNTIME_DIR must be a real directory (not symlink): {runtime_dir!r}"
        )
    rt_mode = stat.S_IMODE(os.lstat(runtime_dir).st_mode)
    if rt_mode != 0o700:
        raise IsolationError(f"XDG_RUNTIME_DIR must have mode 0700, got {oct(rt_mode)}")

    # 3. Wayland QPA / socket ordering invariant.
    qpa = env.get("QT_QPA_PLATFORM", "")
    if not qpa:
        raise IsolationError("QT_QPA_PLATFORM must be explicitly set ('offscreen' or verified 'wayland')")
    if "wayland" in qpa.lower():
        if not allow_wayland_qpa:
            raise IsolationError(
                "QT_QPA_PLATFORM=wayland is forbidden in outer/bus environments; "
                "use verified_wayland_client_env() only after the private compositor socket is ready"
            )
        wdisp = env.get("WAYLAND_DISPLAY", "")
        _verify_private_wayland_socket(runtime_dir, wdisp)
    elif qpa != "offscreen":
        raise IsolationError(f"unsupported isolated QT_QPA_PLATFORM={qpa!r}")

    # 4. Restricted D-Bus configuration (mandatory; QT_NO_XDG_DESKTOP_PORTAL alone is never enough).
    conf = dbus_config_path or env.get(DBUS_CONFIG_ENV_VAR)
    validate_dbus_config(conf)


# --- Wayland socket readiness & client env -----------------------------------


def unique_wayland_socket_name(prefix: str = "qs-wl") -> str:
    """Return a short, collision-resistant private Wayland socket name."""
    clean_prefix = re.sub(r"[^A-Za-z0-9._-]", "-", prefix)[:20] or "qs-wl"
    return f"{clean_prefix}-{os.getpid()}-{secrets.token_hex(3)}"


def _verify_private_wayland_socket(runtime_dir: str, socket_name: str) -> str:
    if not socket_name or os.path.sep in socket_name or socket_name in (".", ".."):
        raise IsolationError(f"invalid private Wayland socket name: {socket_name!r}")
    if os.path.islink(runtime_dir) or not os.path.isdir(runtime_dir):
        raise IsolationError(f"invalid private runtime_dir: {runtime_dir!r}")
    sock_path = os.path.join(runtime_dir, socket_name)
    if not os.path.lexists(sock_path):
        raise IsolationError(f"private Wayland socket does not exist: {sock_path!r}")
    st = os.lstat(sock_path)
    if stat.S_ISLNK(st.st_mode):
        raise IsolationError(f"private Wayland socket must not be a symlink: {sock_path!r}")
    if not stat.S_ISSOCK(st.st_mode):
        raise IsolationError(f"WAYLAND_DISPLAY path is not a Unix domain socket: {sock_path!r}")
    real_rt = os.path.realpath(runtime_dir)
    real_sock = os.path.realpath(sock_path)
    if not (real_sock.startswith(real_rt + os.sep)):
        raise IsolationError(
            f"WAYLAND_DISPLAY socket {real_sock!r} escapes private XDG_RUNTIME_DIR {real_rt!r}"
        )
    return sock_path


def wait_for_wayland_socket(
    runtime_dir: str,
    socket_name: str,
    timeout: float = 15.0,
    compositor_proc: subprocess.Popen | None = None,
    poll_interval: float = 0.05,
) -> str:
    """Block until `runtime_dir/socket_name` is a verified private Unix socket (`S_ISSOCK`).

    Fails fast with `IsolationError` if `compositor_proc` exits early or if the
    timeout expires before a real non-symlink Unix domain socket appears.
    """
    if not socket_name or os.path.sep in socket_name or socket_name in (".", ".."):
        raise IsolationError(f"invalid private Wayland socket name: {socket_name!r}")
    if not runtime_dir or not os.path.isabs(runtime_dir):
        raise IsolationError(f"runtime_dir must be absolute: {runtime_dir!r}")
    host_home = _host_real_home()
    real_rt = os.path.realpath(runtime_dir)
    if _is_forbidden_host_dir(real_rt, host_home, allow_custom_tmp_under_home=True) or real_rt == "/run/user" or real_rt.startswith("/run/user/"):
        raise IsolationError(f"refusing to wait on Wayland socket in non-isolated dir: {runtime_dir!r}")

    deadline = time.monotonic() + timeout
    last_err: Exception | None = None
    while True:
        if compositor_proc is not None and compositor_proc.poll() is not None:
            raise IsolationError(
                f"compositor exited prematurely (rc={compositor_proc.returncode}) "
                f"before Wayland socket {socket_name!r} became ready"
            )
        try:
            return _verify_private_wayland_socket(runtime_dir, socket_name)
        except IsolationError as exc:
            last_err = exc
        if time.monotonic() >= deadline:
            raise IsolationError(
                f"timed out after {timeout:.1f}s waiting for private Wayland socket "
                f"{socket_name!r} in {runtime_dir!r}: {last_err}"
            )
        time.sleep(poll_interval)


def verified_wayland_client_env(
    base_env: dict,
    socket_name: str,
    dbus_config_path: str | None = None,
    allow_kde_session_simulation: bool = False,
) -> dict:
    """Build a per-client Wayland environment ONLY after verifying the private socket exists."""
    runtime_dir = base_env.get("XDG_RUNTIME_DIR", "")
    if not runtime_dir:
        raise IsolationError("cannot build Wayland client env without XDG_RUNTIME_DIR")
    _verify_private_wayland_socket(runtime_dir, socket_name)

    client_env = dict(base_env)
    client_env["WAYLAND_DISPLAY"] = socket_name
    client_env["QT_QPA_PLATFORM"] = "wayland"

    # Inside an already-running private `dbus-run-session`, DBUS_SESSION_BUS_ADDRESS
    # points to the private bus socket inside XDG_RUNTIME_DIR (never /run/user/).
    check_env = dict(client_env)
    dbus_addr = check_env.pop("DBUS_SESSION_BUS_ADDRESS", "")
    if dbus_addr:
        if "/run/user/" in dbus_addr or _host_real_home() in dbus_addr:
            raise IsolationError(f"client env carries host D-Bus address: {dbus_addr!r}")

    preflight_isolated_env(
        check_env,
        dbus_config_path=dbus_config_path or client_env.get(DBUS_CONFIG_ENV_VAR),
        allow_wayland_qpa=True,
        allow_kde_session_simulation=allow_kde_session_simulation,
    )
    return client_env


# --- Process-group lifecycle & isolated execution ----------------------------


def _preexec_rlimit_core_zero() -> None:
    """Secondary hygiene: prevent on-disk core files in child processes."""
    try:
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except (ValueError, OSError):
        pass


def terminate_process_group(pgid: int, grace_seconds: float = 2.0) -> None:
    """Deterministically terminate an entire process group (`SIGTERM` -> `SIGKILL`)."""
    if pgid <= 1:
        return
    try:
        os.killpg(pgid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        return
    deadline = time.monotonic() + max(0.0, grace_seconds)
    while time.monotonic() < deadline:
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return
        except PermissionError:
            break
        time.sleep(0.05)
    try:
        os.killpg(pgid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


_terminate_process_group = terminate_process_group


def _require_any_isolated_runtime_opt_in(caller_env: dict | None = None) -> None:
    source = os.environ if caller_env is None else caller_env
    if not (offscreen_tests_enabled(source) or wayland_rig_tests_enabled(source)):
        raise IsolationError(
            f"refusing to launch isolated runtime subprocess without explicit opt-in "
            f"(set {OFFSCREEN_TESTS_ENV}=1 or {WAYLAND_RIG_TESTS_ENV}=1)"
        )


def run_isolated_dbus_session(
    inner_argv: list[str] | tuple[str, ...],
    env: dict,
    timeout: float = 20,
    cwd: str | None = None,
    dbus_config_path: str | None = None,
    allow_kde_session_simulation: bool = False,
    caller_env: dict | None = None,
) -> subprocess.CompletedProcess:
    """Run `inner_argv` inside a restricted private D-Bus session with process-group cleanup.

    Fail-closed guarantees:
      - Raises `IsolationError` unless `QS_KDE_OFFSCREEN_TESTS=1` or
        `QS_KDE_WAYLAND_RIG_TESTS=1` is active in `caller_env` / `os.environ`.
      - Raises `IsolationError` if `dbus-run-session` is missing (NEVER falls
        back to executing on the host session).
      - Validates `env` and `--config-file=<restricted_conf>` via
        `preflight_isolated_env()` before spawning.
      - Runs in a dedicated session (`start_new_session=True`) and terminates
        the whole process group on timeout, exception, or lingering exit.
    """
    _require_any_isolated_runtime_opt_in(caller_env)
    if not inner_argv:
        raise IsolationError("inner_argv must be non-empty")

    conf = dbus_config_path or (env.get(DBUS_CONFIG_ENV_VAR) if isinstance(env, dict) else None)
    preflight_isolated_env(
        env,
        dbus_config_path=conf,
        allow_wayland_qpa=False,
        allow_kde_session_simulation=allow_kde_session_simulation,
    )

    dbus_bin = shutil.which("dbus-run-session")
    if not dbus_bin:
        raise IsolationError(
            "dbus-run-session executable not found; refusing to fall back to host session"
        )

    launch_argv = [dbus_bin, f"--config-file={conf}", "--"] + list(inner_argv)
    target_cwd = cwd or REPO_DIR

    proc = subprocess.Popen(
        launch_argv,
        cwd=target_cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
        preexec_fn=_preexec_rlimit_core_zero,
    )
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except BaseException:
        terminate_process_group(proc.pid, grace_seconds=2.0)
        try:
            proc.communicate(timeout=5)
        except Exception:
            try:
                proc.kill()
                proc.wait(timeout=5)
            except Exception:
                pass
        for stream in (proc.stdout, proc.stderr):
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass
        raise
    finally:
        # Sweep any backgrounded descendants remaining in the session's process group.
        terminate_process_group(proc.pid, grace_seconds=0.5)

    return subprocess.CompletedProcess(launch_argv, proc.returncode, stdout, stderr)


def run_isolated_probe(
    probe_path: str,
    env: dict,
    timeout: float = 20,
    cwd: str | None = None,
    allow_kde_session_simulation: bool = False,
    caller_env: dict | None = None,
) -> subprocess.CompletedProcess:
    """Run a quickshell probe offscreen inside a restricted private D-Bus session."""
    return run_isolated_dbus_session(
        ["quickshell", "-p", probe_path, "--no-duplicate"],
        env=env,
        timeout=timeout,
        cwd=cwd or REPO_DIR,
        allow_kde_session_simulation=allow_kde_session_simulation,
        caller_env=caller_env,
    )


def run_isolated_command(
    argv: list[str] | tuple[str, ...],
    env: dict,
    timeout: float = 20,
    cwd: str | None = None,
    allow_kde_session_simulation: bool = False,
    caller_env: dict | None = None,
) -> subprocess.CompletedProcess:
    """Run a helper command inside a restricted private D-Bus session."""
    return run_isolated_dbus_session(
        list(argv),
        env=env,
        timeout=timeout,
        cwd=cwd or REPO_DIR,
        allow_kde_session_simulation=allow_kde_session_simulation,
        caller_env=caller_env,
    )


def run_wayland_shell_smoke_inner(
    tmpdir: str,
    shell_qml_path: str | None = None,
    startup_wait_s: float = 3.0,
) -> int:
    """Inner driver for nested `kwin_wayland --virtual` + `shell.qml` startup smoke tests.

    Must be invoked INSIDE `run_isolated_dbus_session`. Verifies the private KWin
    Wayland socket (`S_ISSOCK`) via `wait_for_wayland_socket()` before building
    the client environment via `verified_wayland_client_env()`.
    """
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR", "")
    shell_target = shell_qml_path or os.path.join(REPO_DIR, "shell.qml")
    sock_name = unique_wayland_socket_name("qsrig")
    kwin_log_path = os.path.join(tmpdir, "kwin.log")
    shell_log_path = os.path.join(tmpdir, "shell.log")

    kwin_env = dict(os.environ)
    kwin_env.pop("QT_QPA_PLATFORM", None)
    kwin_env.pop("WAYLAND_DISPLAY", None)

    kwin_log = open(kwin_log_path, "w", encoding="utf-8")
    shell_log = None
    kwin = subprocess.Popen(
        [
            "kwin_wayland",
            "--virtual",
            "--width",
            "1280",
            "--height",
            "800",
            "--no-lockscreen",
            "--no-global-shortcuts",
            "--no-kactivities",
            "--socket",
            sock_name,
        ],
        stdout=kwin_log,
        stderr=subprocess.STDOUT,
        env=kwin_env,
        start_new_session=True,
    )
    qs_proc = None
    try:
        wait_for_wayland_socket(
            runtime_dir, sock_name, timeout=15.0, compositor_proc=kwin
        )
        client_env = verified_wayland_client_env(
            os.environ,
            sock_name,
            allow_kde_session_simulation=True,
        )
        shell_log = open(shell_log_path, "w", encoding="utf-8")
        qs_proc = subprocess.Popen(
            ["quickshell", "-p", shell_target, "--no-duplicate"],
            stdout=shell_log,
            stderr=subprocess.STDOUT,
            env=client_env,
            start_new_session=True,
        )
        time.sleep(startup_wait_s)
        if qs_proc.poll() is None:
            print("SHELL-RUNNING")
            return 0
        print(f"SHELL-EXITED rc={qs_proc.returncode}")
        return 1
    finally:
        if qs_proc is not None:
            terminate_process_group(qs_proc.pid, grace_seconds=2.0)
            try:
                qs_proc.wait(timeout=5)
            except Exception:
                pass
        terminate_process_group(kwin.pid, grace_seconds=2.0)
        try:
            kwin.wait(timeout=10)
        except Exception:
            pass
        if shell_log is not None:
            shell_log.close()
        kwin_log.close()


# --- Throwaway QML workspace helpers -----------------------------------------

DEFAULT_WORKSPACE_LINKS = ("services", "config", "components", "modules")


def isolated_probe_workspace(workspace: str, links=DEFAULT_WORKSPACE_LINKS) -> str:
    """Make `workspace` (a throwaway dir) resolve repo-relative QML imports via symlinks."""
    os.makedirs(workspace, exist_ok=True)
    for name in links:
        src = os.path.join(REPO_DIR, name)
        dst = os.path.join(workspace, name)
        if not os.path.isdir(src):
            raise FileNotFoundError(f"repository entry missing for workspace link: {src}")
        if os.path.islink(dst) or os.path.exists(dst):
            continue
        os.symlink(src, dst)
    return workspace


def write_probe(workspace: str, content: str, name: str = "_probe.qml") -> str:
    """Write probe QML into a throwaway workspace and return its path."""
    os.makedirs(workspace, exist_ok=True)
    path = os.path.join(workspace, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
    return path


# --- CLI entry point for opted-in shell rigs & smoke inner mode --------------


def _cli_main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Run a command inside a restricted private D-Bus session (requires opt-in)."
    )
    parser.add_argument(
        "--wayland-shell-smoke-inner",
        metavar="TMPDIR",
        help="Internal mode: run virtual KWin + shell.qml smoke check inside an active isolated bus.",
    )
    parser.add_argument("--shell-qml", default=None, help="Path to shell.qml for smoke check.")
    parser.add_argument("--tmpdir", help="Caller-owned throwaway directory outside host HOME.")
    parser.add_argument("--timeout", type=float, default=180, help="Command timeout in seconds.")
    parser.add_argument("--cwd", default=REPO_DIR, help="Working directory.")
    parser.add_argument(
        "--allow-kde-session-simulation",
        action="store_true",
        help="Allow XDG_CURRENT_DESKTOP=KDE and KDE_FULL_SESSION=true inside isolated env.",
    )
    parser.add_argument(
        "--extra-env",
        action="append",
        default=[],
        help="Extra KEY=VALUE pairs (validated by preflight_isolated_env).",
    )
    parser.add_argument("cmd", nargs=argparse.REMAINDER, help="Command after '--'.")
    args = parser.parse_args(argv)

    if args.wayland_shell_smoke_inner:
        return run_wayland_shell_smoke_inner(
            args.wayland_shell_smoke_inner, shell_qml_path=args.shell_qml
        )

    if not args.tmpdir:
        parser.error("--tmpdir is required")
    cmd = list(args.cmd)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        parser.error("missing command after '--'")

    env = isolated_probe_env(args.tmpdir)
    for item in args.extra_env:
        if "=" not in item:
            parser.error(f"invalid --extra-env (expected KEY=VALUE): {item!r}")
        key, val = item.split("=", 1)
        env[key] = val

    proc = run_isolated_dbus_session(
        cmd,
        env=env,
        timeout=args.timeout,
        cwd=args.cwd,
        allow_kde_session_simulation=args.allow_kde_session_simulation,
    )
    if proc.stdout:
        sys.stdout.write(proc.stdout)
    if proc.stderr:
        sys.stderr.write(proc.stderr)
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(_cli_main())
