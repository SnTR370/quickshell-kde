"""Adversarial regression suite for the arena installer (audit-derived).

Origin
======
These tests are the hardened, maintainable form of the independent
adversarial audit performed against ``feat/arena-installer`` v0.2 at
763c62e (worktree ``~/Projects/quickshell-kde-arena-adversarial-tests``).
Each defect reproduced during the audit is encoded here as a test that
asserts the CORRECT expected behavior — the test FAILS against the
vulnerable implementation and documents the bug. A passing run of the
expected-failure list means the implementation agent has fixed it.

Do NOT "fix" these tests by asserting the buggy behavior, and do not add
``@unittest.expectedFailure``: a test that is green while the bug is
present hides the regression (audit rule: evidence over claims).

Expected failures against 763c62e (confirmed defects, release-blocking
per maintainer):
  1. TestSameVersionInterruption.test_repair_reclaims_stale_trash_orphan
  2. TestSameVersionInterruption.test_doctor_not_clean_about_trash_orphan
  3. TestSameVersionInterruption.test_uninstall_reclaims_crash_trash_orphan
  4. TestAutostartIntent.test_interrupted_update_leaves_no_orphan_autostart
  5. TestAutostartIntent.test_interrupted_install_leaves_no_orphan_autostart
  6. TestAutostartIntent.test_interrupted_deactivate_stays_off_after_repair
  7. TestLauncherIsolation.test_launcher_kill_is_instance_scoped
  8. TestBridgeDiagnostics.test_doctor_caveats_unverified_bridge_pair

Everything else in this file passes on 763c62e and guards contract
behavior the audit verified (crash-boundary integrity, recovery from
.trash when the target is missing, archive/ownership/boundary hardening,
byte-for-byte configuration preservation). The one offscreen native-bridge
load test is opt-in gated (``QS_KDE_OFFSCREEN_TESTS=1``) like the rest of
the repository's runtime probes.

Safety contract
===============
Every test runs the real installer CLI as a subprocess under a disposable
temporary HOME / XDG_DATA_HOME / XDG_CONFIG_HOME (with spaces in every
path). Crashes are injected by the companion driver, which SIGKILLs only
its own process. The host HOME, Plasma session, and any real
compositor process are never touched: the launcher tests execute a
recorded-argv stub binary found earlier on PATH, so no real host process
is ever launched or signalled.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS_DIR)

from qs_test_env import (  # noqa: E402
    isolated_probe_env,
    require_offscreen_tests,
    run_isolated_command,
)
from test_arena_installer import InstallerHarness  # noqa: E402

INSTALLER = os.path.join(REPO_ROOT, "installer", "arena_installer.py")
CRASH_DRIVER = os.path.join(TESTS_DIR, "arena_crash_driver.py")

# The stub binary name the generated launcher execs. Named once, at module
# level; test scopes reference the constant so the isolation tripwire's
# scope analysis stays meaningful.
QS_STUB = "quickshell"

BRIDGE_REL_DIR = os.path.join("services", "kwin", "bridge")
BRIDGE_PLUGIN_SO = "libkwineventbridgeplugin.so"
BRIDGE_LIBRARY_SO = "libkwineventbridge.so"

CONFIG_SENTINEL = '{"sentinel": "byte-for-byte-protected"}'


class AdversarialHarness(InstallerHarness):
    """Shared helpers: crash injection, content identity, sentinels."""

    def crash(self, killpoint, *args, path=None):
        """Run the installer under the SIGKILL injector; assert it died
        from SIGKILL (a clean exit would mean the injector missed)."""
        proc = subprocess.run(
            [sys.executable, CRASH_DRIVER, INSTALLER, killpoint, *args],
            env=self.env(path),
            capture_output=True,
            text=True,
            timeout=90,
        )
        self.assertEqual(
            proc.returncode, -9,
            f"expected SIGKILL at {killpoint}, got rc={proc.returncode}\n"
            f"stdout: {proc.stdout}\nstderr: {proc.stderr}",
        )
        return proc

    def write_config_sentinel(self):
        os.makedirs(self.user_config_dir, exist_ok=True)
        sentinel = os.path.join(self.user_config_dir, "bar_config.json")
        with open(sentinel, "w") as fh:
            fh.write(CONFIG_SENTINEL)
        return sentinel

    def assert_config_intact(self, sentinel):
        with open(sentinel) as fh:
            self.assertEqual(fh.read(), CONFIG_SENTINEL,
                             "user configuration was modified")

    def current_content_marker(self):
        """Marker string baked into the ACTIVE release's shell.qml."""
        resolved = os.path.join(self.data_root, self.current_target())
        with open(os.path.join(resolved, "shell.qml")) as fh:
            return fh.read().strip()

    def trash_entries_with_valid_marker(self, version):
        """Trees in .trash that carry a valid marker claiming `version`."""
        trash = os.path.join(self.data_root, ".trash")
        found = []
        if not os.path.isdir(trash):
            return found
        marker_name = ".quickshell-kde-release"
        for name in sorted(os.listdir(trash)):
            candidate = os.path.join(trash, name)
            if os.path.islink(candidate) or not os.path.isdir(candidate):
                continue
            marker = os.path.join(candidate, marker_name)
            try:
                with open(marker) as fh:
                    data = json.load(fh)
            except (OSError, json.JSONDecodeError):
                continue
            if data.get("version") == version:
                found.append(candidate)
        return found

    def make_bridge_source(self, plugin_bytes=None, library_bytes=None):
        """Source tree whose bridge dir carries CMakeLists + optional
        prebuilt artifact bytes under both mandatory artifact names."""
        extra = [os.path.join(BRIDGE_REL_DIR, "CMakeLists.txt")]
        src = self.make_source("bridge fixture", extra_files=extra)
        bridge = os.path.join(src, BRIDGE_REL_DIR)
        if plugin_bytes is not None:
            with open(os.path.join(bridge, BRIDGE_PLUGIN_SO), "wb") as fh:
                fh.write(plugin_bytes)
        if library_bytes is not None:
            with open(os.path.join(bridge, BRIDGE_LIBRARY_SO), "wb") as fh:
                fh.write(library_bytes)
        return src


# ---------------------------------------------------------------------------
# Confirmed defect 1+2: same-version interrupted replacement is ambiguous
# and leaks the superseded tree in .trash forever.
# ---------------------------------------------------------------------------


class TestSameVersionInterruption(AdversarialHarness):
    """SIGKILL a same-version reinstall between the tree replacement and
    the manifest persistence, then require the installation to converge
    to a single unambiguous committed state."""

    def setUp(self):
        super().setUp()
        self.sentinel = self.write_config_sentinel()
        self.install(version="v1")
        # Reinstall v1 with different content, killed after the replacement
        # tree landed but before the manifest was persisted.
        src_b = self.make_source("replacement-generation")
        self.crash("before-manifest-save", "install", src_b, "--version", "v1")

    def test_crash_left_replacement_active_and_old_tree_in_trash(self):
        """Sanity precondition for the defect tests below (audit B3/B4):
        the replacement IS active and the superseded tree sits in .trash."""
        self.assertEqual(self.current_content_marker(),
                         "// shell replacement-generation")
        self.assertTrue(self.trash_entries_with_valid_marker("v1"),
                        "audit precondition: superseded v1 in .trash")
        self.assert_config_intact(self.sentinel)

    def test_repair_reclaims_stale_trash_orphan(self):
        """DEFECT TEST (expected FAIL on 763c62e).

        After repair, no marker-valid superseded copy of the ACTIVE
        version may survive anywhere: the installation must not hold two
        trees claiming the same committed release id. cmd_repair today
        checks .trash only when releases/<current> is MISSING, so this
        orphan is never reclaimed by any installer command.

        Validation target: repair must report and remove (or explicitly
        refuse with actionable output) the superseded .trash/<v>-* tree.
        """
        proc = self.run_installer("repair")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(
            self.trash_entries_with_valid_marker("v1"), [],
            "repair left a superseded same-version tree in .trash",
        )

    def test_doctor_not_clean_about_trash_orphan(self):
        """DEFECT TEST (expected FAIL on 763c62e).

        doctor must not report an installation as healthy while it holds
        a superseded same-version release tree in .trash. Today doctor
        exits 0 mentioning nothing about the trash."""
        proc = self.run_installer("doctor")
        self.assertIn("trash", proc.stdout.lower(),
                      "doctor must surface the superseded .trash release")

    def test_uninstall_reclaims_crash_trash_orphan(self):
        """DEFECT TEST (expected FAIL on 763c62e).

        uninstall removes everything the installer owns; a crash-orphaned
        superseded release tree is installer debris from a prior release
        of the same version and must not survive uninstall (audit B6).
        Foreign files in the data root must STILL be preserved — the
        reclaim must be marker-scoped, not a blanket rmtree."""
        unrelated = os.path.join(self.data_root, "user-notes.txt")
        with open(unrelated, "w") as fh:
            fh.write("keep me")
        proc = self.run_installer("uninstall")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        trash = os.path.join(self.data_root, ".trash")
        leftover = self.trash_entries_with_valid_marker("v1")
        self.assertEqual(
            leftover, [],
            f"uninstall leaked superseded release trees: {leftover}",
        )
        self.assertTrue(os.path.exists(unrelated),
                        "unrelated user file in the data root was deleted")
        self.assert_config_intact(self.sentinel)

    def test_repair_restores_old_content_when_target_missing(self):
        """GUARD (passes on 763c62e): when the crash happens BEFORE the
        replacement lands (target missing, old tree in .trash), repair
        must restore the OLD committed content — recovery must not be
        'cleaned up' by a future orphan-reclaim fix."""
        self.install(version="v2")  # move off the crashed state cleanly
        src = self.make_source("v2-refresh")
        self.crash("after-trash-move", "install", src, "--version", "v2")
        # current v2 is dangling; the committed v2 tree is in .trash
        proc = self.run_installer("repair")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        # The COMMITTED content (default fixture), never the crashed
        # replacement ("v2-refresh") may be activated.
        self.assertEqual(self.current_content_marker(), "// shell src fixture")
        self.assertEqual(self.trash_entries_with_valid_marker("v2"), [],
                         "restore must consume, not duplicate, the trash copy")

    def test_crash_at_every_boundary_keeps_active_release_runnable(self):
        """GUARD (passes on 763c62e): SIGKILL at each transaction
        boundary must always leave a resolvable current release with a
        valid marker, an executable tagged launcher, and intact user
        config; repair+doctor must converge to a healthy exit code."""
        for killpoint in (
            "before-staging-rename",
            "after-trash-move",
            "after-symlink-swap",
            "before-manifest-save",
            "during-cleanup",
        ):
            with self.subTest(killpoint=killpoint):
                self.install(version="w1")
                src = self.make_source(f"crash-{killpoint}")
                self.crash(killpoint, "install", src, "--version", "w1")
                # Some windows legitimately end pre-repair dangling (the
                # old tree is in .trash awaiting restore): convergence is
                # the repair's job, then the state must be fully runnable.
                self.assert_config_intact(self.sentinel)
                repair = self.run_installer("repair")
                self.assertEqual(repair.returncode, 0, repair.stdout + repair.stderr)
                self.assertIsNotNone(self.current_target())
                resolved = os.path.join(self.data_root, self.current_target())
                self.assertTrue(
                    os.path.isfile(os.path.join(resolved, "shell.qml")),
                    "current does not resolve to a runnable release",
                )
                self.assertTrue(
                    os.access(self.launcher_path, os.X_OK),
                    "launcher missing or not executable",
                )
                doctor = self.run_installer("doctor")
                self.assertEqual(doctor.returncode, 0, doctor.stdout)


# ---------------------------------------------------------------------------
# Confirmed defects 4/5/6: autostart intent across interrupted transitions.
# ---------------------------------------------------------------------------


class TestAutostartIntent(AdversarialHarness):
    """The user's autostart decision must survive crashes and must never
    resurrect or leak files the installer wrote mid-transaction."""

    def setUp(self):
        super().setUp()
        self.autostart = os.path.join(self.config_home, "autostart")
        self.our_autostart = os.path.join(self.autostart, "quickshell-kde.desktop")
        os.makedirs(self.autostart, exist_ok=True)
        self.foreign = os.path.join(self.autostart, "plasma-powerdevil.desktop")
        with open(self.foreign, "w") as fh:
            fh.write("[Desktop Entry]\nName=powerdevil\n")

    def test_interrupted_update_leaves_no_orphan_autostart(self):
        """DEFECT TEST (expected FAIL on 763c62e, audit B13/B14).

        update --enable-autostart SIGKILLed after the autostart file is
        written but before commit: the file carries the installer tag but
        is not in the manifest. uninstall must still reclaim our OWN
        tagged, unmanifested autostart file (while preserving foreign
        entries). Today it survives forever."""
        self.install(version="v1")
        src = self.make_source("v2")
        self.crash("after-autostart-write", "update", src, "--version", "v2",
                   "--enable-autostart")
        # precondition: file exists, old release still active (uncommitted)
        self.assertTrue(os.path.isfile(self.our_autostart))
        self.assertEqual(self.current_target(), os.path.join("releases", "v1"))
        proc = self.run_installer("uninstall")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse(os.path.exists(self.our_autostart),
                         "tagged orphan autostart entry survived uninstall")
        self.assertTrue(os.path.exists(self.foreign),
                        "foreign autostart entry was deleted")

    def test_interrupted_install_leaves_no_orphan_autostart(self):
        """DEFECT TEST (expected FAIL on 763c62e): same leak on the
        first-install path — uninstall must reclaim the tagged orphan."""
        src = self.make_source("v1")
        self.crash("after-autostart-write", "install", src, "--version", "v1",
                   "--enable-autostart")
        self.assertTrue(os.path.isfile(self.our_autostart))
        proc = self.run_installer("uninstall")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse(os.path.exists(self.our_autostart),
                         "tagged orphan autostart entry survived uninstall")
        self.assertTrue(os.path.exists(self.foreign),
                        "foreign autostart entry was deleted")

    def test_interrupted_deactivate_stays_off_after_repair(self):
        """DEFECT TEST (expected FAIL on 763c62e).

        deactivate unlinks the autostart file and THEN persists the
        preference. A crash in that window must not let repair
        resurrect autostart: the user's last persisted action was
        'turn it off', and cmd_repair's rewrite rule (manifest says
        autostart, file missing -> rewrite) must not undo it."""
        self.install(version="v1", extra=("--enable-autostart",))
        self.assertTrue(os.path.isfile(self.our_autostart))
        self.crash("after-autostart-unlink", "deactivate")
        self.assertFalse(os.path.exists(self.our_autostart))
        proc = self.run_installer("repair")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse(
            os.path.exists(self.our_autostart),
            "repair resurrected autostart that the user had just disabled",
        )

    def test_deactivate_activate_roundtrip_guard(self):
        """GUARD (passes on 763c62e): normal idempotent semantics and
        preference persistence must keep working after fixes land."""
        self.install(version="v1", extra=("--enable-autostart",))
        self.run_installer("deactivate")
        self.run_installer("deactivate")
        self.assertFalse(os.path.exists(self.our_autostart))
        self.assertTrue(os.path.exists(self.foreign))
        self.run_installer("activate")
        self.assertTrue(os.path.isfile(self.our_autostart))
        self.run_installer("deactivate")
        self.assertFalse(os.path.exists(self.our_autostart))


# ---------------------------------------------------------------------------
# Confirmed defect 7: launcher 'kill' subcommand is a global kill.
# ---------------------------------------------------------------------------


class TestLauncherIsolation(AdversarialHarness):
    """The generated launcher must never be a path to killing OTHER
    compositor-adjacent processes: the project docs forbid blanket
    termination of all instances while the launcher template's `kill`
    argument execs a bare global kill. A recording stub on PATH captures
    every invocation; NO real instance process is ever started or
    signalled (audit rule: owned processes only)."""

    def _recording_env(self):
        """PATH where a recording stub shadows the plain harness stub."""
        recdir = os.path.join(self._tmp_parent, "recbin")
        os.makedirs(recdir, exist_ok=True)
        stub = os.path.join(recdir, QS_STUB)
        log = os.path.join(self._tmp_parent, "stub-calls.log")
        with open(stub, "w") as fh:
            fh.write('#!/bin/sh\nprintf "%s\\n" "$@" >> "$QS_STUB_LOG"\nexit 0\n')
        os.chmod(stub, 0o755)
        env = self.env(path=recdir + os.pathsep + self.bin_dir)
        env["QS_STUB_LOG"] = log
        return env, log

    def _read_calls(self, log):
        if not os.path.exists(log):
            return []
        with open(log) as fh:
            return [line for line in fh.read().splitlines() if line]

    def test_launcher_start_passes_installed_release(self):
        """GUARD (passes on 763c62e): plain launch targets the managed
        release tree, not the source checkout."""
        self.install(version="v1")
        env, log = self._recording_env()
        subprocess.run([self.launcher_path], env=env, capture_output=True,
                       timeout=30)
        calls = self._read_calls(log)
        self.assertEqual(calls, ["-p",
                                 os.path.join(self.data_root, "current", "shell.qml")])

    def test_launcher_kill_is_instance_scoped(self):
        """DEFECT TEST (expected FAIL on 763c62e, P2-3).

        `launcher kill` must address THIS installation's instance (e.g.
        by config path / instance id), never a bare global kill that
        terminates every instance of the shell host the user runs —
        including unrelated development instances the README instructs
        users to start from checkouts. Documented policy:
        'Do not use blanket process termination commands against all
        instances. Stop only the instance you started.'"""
        self.install(version="v1")
        env, log = self._recording_env()
        subprocess.run([self.launcher_path, "kill"], env=env,
                       capture_output=True, timeout=30)
        calls = self._read_calls(log)
        self.assertTrue(calls, "launcher invoked the shell host not at all")
        self.assertNotEqual(
            calls, ["kill"],
            f"launcher issues a bare global kill (mass-kill blast radius: "
            f"{calls}); it must scope the kill to this installation's "
            "instance (config path / instance id / pid)",
        )
        # The scoped invocation must actually reference this installation
        # (its config tree) or carry an explicit selector switch.
        self.assertTrue(
            any(self.data_root in c or "shell.qml" in c or c.startswith("-")
                for c in calls),
            f"kill invocation {calls!r} references neither the managed "
            "release tree nor any instance selector",
        )


# ---------------------------------------------------------------------------
# Confirmed defect 8: doctor overclaims bridge health.
# ---------------------------------------------------------------------------


class TestBridgeDiagnostics(AdversarialHarness):
    """The optional native bridge loads only into a matching Qt build.
    The installer's static check (existence + ELF magic) is explicitly
    NOT loadability proof — so diagnostics must never claim the bridge
    works just because two ELF files exist."""

    def test_doctor_caveats_unverified_bridge_pair(self):
        """DEFECT TEST (expected FAIL on 763c62e, P2-2).

        Ship an unrelated ELF binary under both bridge artifact names:
        the file is a valid ELF but can never load as this QML plugin
        (no Qt plugin metadata). doctor currently prints
        '[ok] compiled KWin event bridge (both .so present)' — an
        existence-only claim phrased as health."""
        foreign_elf = open(sys.executable, "rb").read()[:4096]
        magic = foreign_elf[:4]
        self.assertEqual(magic, b"\x7fELF", "python3 must be an ELF host")
        src = self.make_bridge_source(plugin_bytes=foreign_elf,
                                      library_bytes=foreign_elf)
        self.install(source=src, version="v1")
        proc = self.run_installer("doctor")
        claims = [
            line for line in proc.stdout.splitlines()
            if "bridge" in line.lower() and "present" in line.lower()
        ]
        self.assertTrue(claims, f"doctor never reported the artifact state:\n{proc.stdout}")
        for line in claims:
            self.assertTrue(
                ("not verified" in line) or ("unverified" in line)
                or ("loadability" in line) or ("[ok]" not in line),
                f"doctor overclaims an unverified artifact as healthy: {line!r}",
            )

    def test_absent_bridge_reported_as_optional_fallback(self):
        """GUARD (passes on 763c62e): no artifacts -> truthful note, no
        false OK."""
        src = self.make_bridge_source()
        self.install(source=src, version="v1")
        proc = self.run_installer("doctor")
        self.assertNotIn("[ok]      compiled KWin event bridge", proc.stdout)

    def test_offscreen_load_check_is_the_real_proof(self):
        """Gated (QS_KDE_OFFSCREEN_TESTS=1): real build from source must
        pass the documented offscreen Loader check, and an unrelated ELF
        in plugin position must NOT report READY. This is the loadability
        proof doctor defers to; the static suite above pins that doctor
        says so."""
        require_offscreen_tests("native bridge offscreen load check")
        cmake = shutil.which("cmake")
        compiler = shutil.which("g++") or shutil.which("clang++")
        qml = ("/usr/lib/qt6/bin/qml"
               if os.path.exists("/usr/lib/qt6/bin/qml") else shutil.which("qml"))
        if not (cmake and compiler and qml and shutil.which("dbus-run-session")):
            self.skipTest("bridge build/offscreen toolchain unavailable")
        bridge_src = os.path.join(REPO_ROOT, BRIDGE_REL_DIR)
        # Build/probe against the REAL toolchain PATH (the default harness
        # PATH is the stub bin dir); HOME/XDG stay disposable and session
        # variables are stripped by isolated_probe_env below.
        build_env = self.env(path=os.environ.get("PATH", ""))
        with tempfile.TemporaryDirectory(prefix="qskde-advers-bridge-") as tmp:
            build = os.path.join(tmp, "build")
            for cmd in ([cmake, "-S", bridge_src, "-B", build,
                         "-DCMAKE_BUILD_TYPE=Release"],
                        [cmake, "--build", build, "--parallel", "2"]):
                proc = subprocess.run(cmd, capture_output=True, text=True,
                                      timeout=900, env=build_env)
                self.assertEqual(proc.returncode, 0,
                                 f"{cmd[1:3]} failed:\n{proc.stdout[-800:]}{proc.stderr[-800:]}")
            staged = os.path.join(tmp, "staged")
            os.makedirs(staged)
            for name in ("BridgeHost.qml", "qmldir", "kwineventbridge.qmltypes"):
                shutil.copy(os.path.join(bridge_src, name), staged)
            for root, _d, names in os.walk(build):
                for name in (BRIDGE_PLUGIN_SO, BRIDGE_LIBRARY_SO):
                    if name in names:
                        shutil.copy(os.path.join(root, name), staged)

            def loader_status(directory):
                harness_qml = os.path.join(directory, "check.qml")
                with open(harness_qml, "w") as fh:
                    bridge_host = os.path.join(directory, "BridgeHost.qml")
                    fh.write(
                        "import QtQuick\nItem { Loader {\n"
                        f'source: "file://{bridge_host}"\n'
                        "onStatusChanged: {\n"
                        "console.log(\"BRIDGE-CHECK:\" "
                        "+ (status === Loader.Ready ? \"READY\" : \"ERROR\"));\n"
                        "Qt.exit(status === Loader.Ready ? 0 : 3);\n"
                        "}\n} }\n"
                    )
                env = isolated_probe_env(tmp, base_env=build_env)
                env["QT_FORCE_STDERR_LOGGING"] = "1"
                proc = run_isolated_command(
                    [qml, "-platform", "offscreen", harness_qml],
                    env=env, timeout=60, cwd=tmp,
                )
                return proc.returncode, proc.stdout + proc.stderr

            rc, out = loader_status(staged)
            self.assertIn("BRIDGE-CHECK:READY", out,
                          f"genuinely built plugin failed to load: {out}")
            self.assertEqual(rc, 0)
            # Negative control: unrelated ELF in plugin position must not READY.
            bad = os.path.join(tmp, "bad")
            shutil.copytree(staged, bad)
            shutil.copy(sys.executable, os.path.join(bad, BRIDGE_PLUGIN_SO))
            rc, out = loader_status(bad)
            self.assertNotIn("BRIDGE-CHECK:READY", out,
                             "unrelated ELF must never load as the plugin")


# ---------------------------------------------------------------------------
# Filesystem boundary / ownership preservation guards (audit section C).
# ---------------------------------------------------------------------------


class TestFilesystemBoundaries(AdversarialHarness):

    def _wrap_tar(self, path, extra_member=None):
        with tarfile.open(path, "w") as tf:
            tf.add(self.source, arcname="quickshell-kde")
            if extra_member:
                extra_member(tf)

    def test_archive_symlink_member_rejected(self):
        evil = os.path.join(self._tmp_parent, "evil-symlink.tar")

        def member(tf):
            ti = tarfile.TarInfo("evil-link")
            ti.type = tarfile.SYMTYPE
            ti.linkname = "/etc/passwd"
            tf.addfile(ti)

        self._wrap_tar(evil, member)
        proc = self.run_installer("install", evil, "--version", "e1")
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertFalse(os.path.exists(self.data_root))

    def test_archive_traversal_member_rejected(self):
        evil = os.path.join(self._tmp_parent, "evil-traversal.tar")

        def member(tf):
            ti = tarfile.TarInfo("../escape.txt")
            ti.size = 1
            tf.addfile(ti, io.BytesIO(b"x"))

        self._wrap_tar(evil, member)
        proc = self.run_installer("install", evil, "--version", "e2")
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertFalse(os.path.exists(self.data_root))

    def test_archive_absolute_member_rejected(self):
        evil = os.path.join(self._tmp_parent, "evil-absolute.tar")

        def member(tf):
            ti = tarfile.TarInfo("/tmp/definitely-not-yours")
            ti.size = 1
            tf.addfile(ti, io.BytesIO(b"x"))

        self._wrap_tar(evil, member)
        proc = self.run_installer("install", evil, "--version", "e3")
        self.assertEqual(proc.returncode, 2, proc.stdout)

    def test_forged_manifest_cannot_delete_outside_roots(self):
        """A manifest is attacker-writable JSON; the deletion safety must
        come from structural validation (parent roots + markers + tags),
        not from trusting the manifest."""
        self.install(version="v1")
        self.run_installer("uninstall")
        os.makedirs(self.releases_dir, exist_ok=True)
        victim = os.path.join(self.home, "precious")
        os.makedirs(victim)
        victim_file = os.path.join(victim, "family-photo.jpg")
        with open(victim_file, "w") as fh:
            fh.write("irreplaceable")
        forged = {
            "schema": 1, "app": "quickshell-kde", "installer": "arena-installer-v1",
            "current": None, "previous": None, "releases": {},
            "owned": {victim: {"kind": "release-dir", "version": "v1"},
                      os.path.join(self.home, "notes.txt"): {"kind": "launcher"}},
        }
        os.makedirs(self.data_root, exist_ok=True)
        with open(os.path.join(self.data_root, "manifest.json"), "w") as fh:
            json.dump(forged, fh)
        with open(os.path.join(self.home, "notes.txt"), "w") as fh:
            fh.write("my notes")
        proc = self.run_installer("uninstall")
        self.assertNotEqual(proc.returncode, 0, "forged manifest uninstall must not succeed")
        self.assertTrue(os.path.exists(victim_file), "user directory was deleted")
        self.assertTrue(os.path.exists(os.path.join(self.home, "notes.txt")),
                        "user file was deleted")

    def test_symlinked_data_root_and_escaping_current_rejected(self):
        # symlinked data root
        other = tempfile.mkdtemp(prefix="qskde-advers-elsewhere-", dir=self._tmp_parent)
        symlinked_home = os.path.join(self._tmp_parent, "symlink-home")
        os.makedirs(os.path.join(symlinked_home, ".local", "share"))
        os.symlink(other, os.path.join(symlinked_home, ".local", "share",
                                       "quickshell-kde"))
        env = self.env()
        env["HOME"] = symlinked_home
        env["XDG_DATA_HOME"] = os.path.join(symlinked_home, ".local", "share")
        env["XDG_CONFIG_HOME"] = os.path.join(symlinked_home, ".config")
        proc = subprocess.run(
            [sys.executable, INSTALLER, "install", self.source, "--version", "s1"],
            env=env, capture_output=True, text=True, timeout=90,
        )
        self.assertEqual(proc.returncode, 2, proc.stdout)

        # escaping 'current' symlink
        esc_home = os.path.join(self._tmp_parent, "escape-home")
        esc_releases = os.path.join(esc_home, ".local", "share",
                                    "quickshell-kde", "releases")
        os.makedirs(esc_releases)
        os.symlink("/etc", os.path.join(esc_home, ".local", "share",
                                        "quickshell-kde", "current"))
        env = self.env()
        env["HOME"] = esc_home
        env["XDG_DATA_HOME"] = os.path.join(esc_home, ".local", "share")
        env["XDG_CONFIG_HOME"] = os.path.join(esc_home, ".config")
        proc = subprocess.run(
            [sys.executable, INSTALLER, "install", self.source, "--version", "s2"],
            env=env, capture_output=True, text=True, timeout=90,
        )
        self.assertEqual(proc.returncode, 2, proc.stdout)

    def test_relative_xdg_data_home_rejected(self):
        env = self.env()
        env["XDG_DATA_HOME"] = "relative/path"
        proc = subprocess.run(
            [sys.executable, INSTALLER, "install", self.source, "--version", "x"],
            env=env, capture_output=True, text=True, timeout=90,
        )
        self.assertEqual(proc.returncode, 2, proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
