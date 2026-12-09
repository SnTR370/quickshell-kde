"""Adversarial tests for the quickshell-kde arena installer.

Every test drives the real installer CLI as a subprocess against a
disposable temporary HOME / XDG_DATA_HOME / XDG_CONFIG_HOME. The host
user's actual HOME is never touched. All temporary homes deliberately
contain spaces to cover path-quoting behavior everywhere.

Run:  python3 -m unittest tests.test_arena_installer -v
"""

from __future__ import annotations

import fcntl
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
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from qs_test_env import AGENT_BOUND_VARS, SESSION_BOUND_VARS  # noqa: E402

INSTALLER = os.path.join(REPO_ROOT, "installer", "arena_installer.py")

TIMEOUT = 90

BRIDGE_PLUGIN_SO = "libkwineventbridgeplugin.so"
BRIDGE_LIBRARY_SO = "libkwineventbridge.so"
BRIDGE_REL_DIR = os.path.join("services", "kwin", "bridge")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class InstallerHarness(unittest.TestCase):
    """Base fixture: disposable env with spaces in every path."""

    def setUp(self):
        self._tmp_parent = tempfile.mkdtemp(prefix="qskde-installer-test-")
        # Spaces on purpose: every path the installer manages must
        # survive them.
        self.home = os.path.join(self._tmp_parent, "home dir")
        self.data_home = os.path.join(self.home, ".local", "share")
        self.config_home = os.path.join(self.home, ".config")
        os.makedirs(self.home)

        self.source = self.make_source("src fixture")
        # A stub PATH directory the tests control.
        self.bin_dir = os.path.join(self._tmp_parent, "stubbin")
        os.makedirs(self.bin_dir)
        for tool in (
            "quickshell", "qdbus6", "kdotool", "gio", "python3",
            "dbus-monitor", "wpctl", "loginctl", "fc-list",
            "kcmshell6", "systemsettings", "upower",
            "cmake", "g++", "qmake6",
        ):
            self.make_stub(tool)
        # The default quickshell stub reports the documented minimum so
        # version-aware diagnostics have something to compare.
        self.make_stub("quickshell", stdout="Quickshell 0.3.2 (test stub)")
        self.make_stub("qmake6", stdout="6.9.0")

    def tearDown(self):
        shutil.rmtree(self._tmp_parent, ignore_errors=True)

    # -- environment -------------------------------------------------------

    def env(self, path=None):
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in SESSION_BOUND_VARS and k not in AGENT_BOUND_VARS
        }
        env.update(
            {
                "HOME": self.home,
                "XDG_DATA_HOME": self.data_home,
                "XDG_CONFIG_HOME": self.config_home,
                "PATH": path if path is not None else self.bin_dir,
            }
        )
        return env

    def run_installer(self, *args, path=None, timeout=TIMEOUT):
        proc = subprocess.run(
            [sys.executable, INSTALLER, *args],
            env=self.env(path),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return proc

    # -- fixtures ----------------------------------------------------------

    def make_source(self, marker="fixture", extra_files=None):
        """A minimal quickshell-kde-like source tree."""
        src = tempfile.mkdtemp(prefix="qskde-src-", dir=self._tmp_parent)
        with open(os.path.join(src, "shell.qml"), "w") as fh:
            fh.write(f"// shell {marker}\n")
        os.makedirs(os.path.join(src, "config"))
        with open(os.path.join(src, "config", "dock_config.json"), "w") as fh:
            fh.write(json.dumps({"marker": marker}))
        os.makedirs(os.path.join(src, "modules", "dock"))
        with open(os.path.join(src, "modules", "dock", "Dock.qml"), "w") as fh:
            fh.write(f"// dock {marker}\n")
        # A file with spaces in the name, copied through every install.
        with open(os.path.join(src, "a file with spaces.txt"), "w") as fh:
            fh.write(marker)
        for rel in extra_files or []:
            target = os.path.join(src, rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w") as fh:
                fh.write(rel)
        return src

    def make_stub(self, name, stdout="", body="exit 0\n"):
        path = os.path.join(self.bin_dir, name)
        with open(path, "w") as fh:
            fh.write("#!/bin/sh\n")
            if stdout:
                fh.write(f'echo "{stdout}"\n')
            fh.write(body)
        os.chmod(path, 0o755)
        return path

    def make_cmake_stub(self, artifacts=(BRIDGE_PLUGIN_SO, BRIDGE_LIBRARY_SO), rc=0):
        """A fake cmake that materialises the named artifacts in the -B dir.

        The bridge installer invokes cmake twice: a configure with `-B DIR`
        and a `--build DIR` invocation. We parse `-B` and write the files
        there so the installer's artifact verification can run for real.
        """
        names = " ".join(artifacts)
        body = (
            'build_dir=""\n'
            'prev=""\n'
            'for arg in "$@"; do\n'
            '  if [ "$prev" = "-B" ]; then build_dir="$arg"; fi\n'
            '  prev="$arg"\n'
            "done\n"
            'if [ -n "$build_dir" ]; then\n'
            '  mkdir -p "$build_dir"\n'
            f'  for name in {names}; do\n'
            "    printf '\\177ELF' > \"$build_dir/$name\"\n"
            "  done\n"
            "fi\n"
            f"exit {rc}\n"
        )
        return self.make_stub("cmake", body=body)

    # -- assertions --------------------------------------------------------

    @property
    def data_root(self):
        return os.path.join(self.data_home, "quickshell-kde")

    @property
    def releases_dir(self):
        return os.path.join(self.data_root, "releases")

    @property
    def launcher_path(self):
        return os.path.join(self.home, ".local", "bin", "quickshell-kde")

    @property
    def user_config_dir(self):
        return os.path.join(self.config_home, "quickshell-kde")

    def release(self, version):
        return os.path.join(self.releases_dir, version)

    def current_target(self):
        current = os.path.join(self.data_root, "current")
        return os.readlink(current) if os.path.islink(current) else None

    def manifest(self):
        with open(os.path.join(self.data_root, "manifest.json")) as fh:
            return json.load(fh)

    def assertInstalled(self, version, marker=None):
        """The release is active, complete and owns its files."""
        release = self.release(version)
        self.assertTrue(os.path.isdir(release), f"{release} missing")
        self.assertTrue(
            os.path.isfile(os.path.join(release, "shell.qml")),
            "shell.qml missing in release",
        )
        self.assertTrue(
            os.path.isfile(os.path.join(release, ".quickshell-kde-release")),
            "release marker missing",
        )
        current = os.path.join(self.data_root, "current")
        self.assertTrue(os.path.islink(current), "current is not a symlink")
        self.assertEqual(self.current_target(), os.path.join("releases", version))
        # Resolving current must reach the release content.
        resolved = os.path.join(self.data_root, self.current_target())
        if marker is not None:
            with open(os.path.join(resolved, "shell.qml")) as fh:
                self.assertIn(marker, fh.read())
        self.assertTrue(os.path.isfile(self.launcher_path), "launcher missing")
        self.assertTrue(
            os.access(self.launcher_path, os.X_OK), "launcher not executable"
        )
        manifest = self.manifest()
        self.assertEqual(manifest["current"], version)
        self.assertIn(self.release(version), manifest["owned"])

    def install(self, source=None, version="v1", extra=(), expect=0):
        proc = self.run_installer(
            "install", source or self.source, "--version", version, *extra
        )
        self.assertEqual(
            proc.returncode, expect,
            f"install {version} rc={proc.returncode}\nstdout:{proc.stdout}\nstderr:{proc.stderr}"
        )
        return proc


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestHelpAndCLI(InstallerHarness):
    def test_help_exits_zero_and_documents_commands(self):
        proc = self.run_installer("--help")
        self.assertEqual(proc.returncode, 0)
        for command in ("install", "update", "rollback", "uninstall", "doctor"):
            self.assertIn(command, proc.stdout)

    def test_unknown_command_fails(self):
        proc = self.run_installer("frobnicate")
        self.assertNotEqual(proc.returncode, 0)


class TestCleanInstall(InstallerHarness):
    def test_clean_install_from_directory(self):
        proc = self.install(version="v1")
        self.assertIn("installed quickshell-kde v1", proc.stdout)
        self.assertInstalled("v1", marker="shell src fixture")
        # The launcher references the resolved data root and passes the
        # shell.qml through current.
        with open(self.launcher_path) as fh:
            content = fh.read()
        self.assertIn(self.data_root, content)
        self.assertIn("current/shell.qml", content)

    def test_clean_install_from_real_checkout(self):
        """The actual repository worktree installs and ships no VCS data."""
        proc = self.run_installer(
            "install", REPO_ROOT, "--version", "real-checkout"
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        release = self.release("real-checkout")
        self.assertTrue(os.path.isfile(os.path.join(release, "shell.qml")))
        self.assertFalse(
            os.path.exists(os.path.join(release, ".git")),
            ".git must not be shipped into releases",
        )
        self.assertTrue(
            os.path.isfile(os.path.join(release, "config", "dock_config.json"))
        )

    def test_install_from_archive(self):
        archive = os.path.join(self._tmp_parent, "release.tar.gz")
        with tarfile.open(archive, "w:gz") as tf:
            tf.add(self.source, arcname="quickshell-kde-1.0")
        proc = self.run_installer("install", archive, "--version", "arch1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertInstalled("arch1")
        # The wrapping directory is descended into automatically.
        self.assertTrue(
            os.path.isfile(self.release("arch1") + "/shell.qml")
        )

    def test_dry_run_touches_nothing(self):
        proc = self.install(version="v1", extra=("--dry-run",))
        self.assertIn("dry-run", proc.stdout)
        self.assertFalse(os.path.exists(self.data_root), "data root was created")
        self.assertFalse(os.path.exists(self.launcher_path))

    def test_autostart_off_by_default(self):
        self.install()
        autostart = os.path.join(
            self.config_home, "autostart", "quickshell-kde.desktop"
        )
        self.assertFalse(os.path.exists(autostart))

    def test_autostart_opt_in(self):
        self.install(extra=("--enable-autostart",))
        autostart = os.path.join(
            self.config_home, "autostart", "quickshell-kde.desktop"
        )
        self.assertTrue(os.path.isfile(autostart))
        with open(autostart) as fh:
            content = fh.read()
        self.assertIn("Type=Application", content)
        self.assertIn(self.launcher_path, content)
        self.assertIn(self.release("v1"), self.manifest()["owned"])


class TestRepeatedInstallAndUpgrade(InstallerHarness):
    def test_repeated_install_replaces_same_version(self):
        self.install(version="v1")
        src2 = self.make_source("second copy")
        proc = self.run_installer("install", src2, "--version", "v1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertInstalled("v1", marker="second copy")
        # Exactly one v1 release directory exists afterwards.
        self.assertEqual(
            [n for n in os.listdir(self.releases_dir) if n == "v1"], ["v1"]
        )
        # Re-installing the same version must not make it its own
        # rollback target.
        self.assertNotEqual(self.manifest()["previous"], "v1")

    def test_upgrade_and_rollback(self):
        self.install(version="v1")
        src2 = self.make_source("upgraded")
        proc = self.run_installer("update", src2, "--version", "v2")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertInstalled("v2", marker="upgraded")
        manifest = self.manifest()
        self.assertEqual(manifest["previous"], "v1")

        # Rollback returns to v1 with old content intact.
        proc = self.run_installer("rollback")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertInstalled("v1", marker="src fixture")

        # Rolling back again swaps back (current<->previous ping-pong).
        proc = self.run_installer("rollback")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertInstalled("v2", marker="upgraded")

    def test_rollback_without_previous_fails(self):
        self.install()
        proc = self.run_installer("rollback")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("previous", proc.stderr)

    def test_update_requires_existing_install(self):
        src2 = self.make_source("update source")
        proc = self.run_installer("update", src2, "--version", "v2")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("install", proc.stderr)
        self.assertFalse(os.path.exists(self.data_root))

    def test_failed_upgrade_leaves_previous_release_intact(self):
        self.install(version="v1")
        bad_source = tempfile.mkdtemp(prefix="qskde-bad-", dir=self._tmp_parent)
        with open(os.path.join(bad_source, "not-a-shell.txt"), "w") as fh:
            fh.write("nope")
        proc = self.run_installer("update", bad_source, "--version", "v2")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("shell.qml", proc.stderr)
        self.assertInstalled("v1")
        self.assertFalse(os.path.exists(self.release("v2")))

    def test_failure_before_commit_leaves_no_trace(self):
        """A launcher that cannot be written aborts before the commit
        point; the previous release stays active and no new release
        remains on disk."""
        self.install(version="v1")
        # Replace the launcher target with a directory: it cannot be
        # overwritten by our file write.
        launcher_dir = self.launcher_path
        os.remove(launcher_dir)
        os.makedirs(launcher_dir)
        src2 = self.make_source("doomed")
        proc = self.run_installer("update", src2, "--version", "v2")
        self.assertNotEqual(proc.returncode, 0)
        self.assertTrue(os.path.isdir(launcher_dir))
        # The old release is still active and consistent.
        manifest = self.manifest()
        self.assertEqual(manifest["current"], "v1")
        self.assertEqual(self.current_target(), "releases/v1")
        # The failed v2 release must not linger as an activated release.
        self.assertFalse(os.path.exists(self.release("v2")))


class TestUninstall(InstallerHarness):
    def test_uninstall_removes_only_owned_paths(self):
        self.install()
        # User configuration and unrelated files must survive.
        os.makedirs(self.user_config_dir)
        with open(os.path.join(self.user_config_dir, "dock_config.json"), "w") as fh:
            fh.write('{"user": true}')
        unrelated = os.path.join(self.data_root, "unrelated-user-file.txt")
        with open(unrelated, "w") as fh:
            fh.write("not ours")
        # An unrelated Quickshell installation must survive too.
        other_shell_config = os.path.join(self.config_home, "quickshell")
        os.makedirs(other_shell_config)
        with open(os.path.join(other_shell_config, "config.qml"), "w") as fh:
            fh.write("// other install")

        proc = self.run_installer("uninstall")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse(os.path.exists(self.releases_dir))
        self.assertFalse(os.path.exists(os.path.join(self.data_root, "current")))
        self.assertFalse(os.path.exists(self.launcher_path))
        self.assertTrue(os.path.isfile(unrelated), "unrelated file was deleted")
        self.assertTrue(
            os.path.isfile(os.path.join(self.user_config_dir, "dock_config.json")),
            "user configuration was deleted",
        )
        self.assertTrue(
            os.path.isfile(os.path.join(other_shell_config, "config.qml")),
            "unrelated quickshell config was deleted",
        )
        self.assertIn("preserved", proc.stdout)

    def test_uninstall_dry_run_changes_nothing(self):
        self.install()
        proc = self.run_installer("uninstall", "--dry-run")
        self.assertEqual(proc.returncode, 0)
        self.assertInstalled("v1")

    def test_uninstall_without_install_fails(self):
        proc = self.run_installer("uninstall")
        self.assertNotEqual(proc.returncode, 0)

    def test_uninstall_refuses_unowned_launcher(self):
        """If the launcher location was replaced by a foreign file after
        install, uninstall refuses to delete it (and says so)."""
        self.install()
        with open(self.launcher_path, "w") as fh:
            fh.write("#!/bin/sh\n# user's own launcher, no arena tag\n")
        proc = self.run_installer("uninstall")
        self.assertNotEqual(proc.returncode, 0)
        self.assertTrue(os.path.isfile(self.launcher_path), "foreign launcher deleted")
        self.assertIn("refusing", proc.stdout)

    def test_uninstall_preserves_autostart_when_foreign(self):
        self.install(extra=("--enable-autostart",))
        autostart = os.path.join(
            self.config_home, "autostart", "quickshell-kde.desktop"
        )
        with open(autostart, "w") as fh:
            fh.write("[Desktop Entry]\nType=Application\nName=users own\n")
        proc = self.run_installer("uninstall")
        self.assertNotEqual(proc.returncode, 0)
        self.assertTrue(os.path.isfile(autostart))


class TestPreExistingUserFiles(InstallerHarness):
    def test_install_refuses_to_overwrite_foreign_launcher(self):
        os.makedirs(os.path.dirname(self.launcher_path), exist_ok=True)
        with open(self.launcher_path, "w") as fh:
            fh.write("#!/bin/sh\nexec my-own-thing\n")
        os.chmod(self.launcher_path, 0o755)
        proc = self.run_installer("install", self.source, "--version", "v1")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("refusing", proc.stderr)
        with open(self.launcher_path) as fh:
            self.assertEqual(fh.read(), "#!/bin/sh\nexec my-own-thing\n")

    def test_install_refuses_foreign_autostart_entry(self):
        autostart_dir = os.path.join(self.config_home, "autostart")
        os.makedirs(autostart_dir)
        autostart = os.path.join(autostart_dir, "quickshell-kde.desktop")
        with open(autostart, "w") as fh:
            fh.write("[Desktop Entry]\nType=Application\nName=mine\n")
        proc = self.run_installer(
            "install", self.source, "--version", "v1", "--enable-autostart"
        )
        self.assertNotEqual(proc.returncode, 0)
        with open(autostart) as fh:
            self.assertIn("mine", fh.read())


class TestUnsafeInputs(InstallerHarness):
    def test_home_root_rejected(self):
        proc = subprocess.run(
            [sys.executable, INSTALLER, "list"],
            env={**self.env(), "HOME": "/"},
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("refusing", proc.stderr)

    def test_relative_xdg_data_home_rejected(self):
        proc = subprocess.run(
            [sys.executable, INSTALLER, "list"],
            env={**self.env(), "XDG_DATA_HOME": "relative/path"},
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )
        self.assertEqual(proc.returncode, 2)

    def test_version_slash_rejected(self):
        proc = self.run_installer("install", self.source, "--version", "a/b")
        self.assertEqual(proc.returncode, 2)
        self.assertFalse(os.path.exists(self.data_root))

    def test_version_dotdot_rejected(self):
        proc = self.run_installer("install", self.source, "--version", "..")
        self.assertEqual(proc.returncode, 2)

    def test_source_inside_installation_rejected(self):
        self.install(version="v1")
        proc = self.run_installer(
            "install", self.release("v1"), "--version", "v2"
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("inside the installation root", proc.stderr)

    def test_data_root_symlink_escape_rejected(self):
        victim = os.path.join(self._tmp_parent, "escape-target")
        os.makedirs(victim)
        os.makedirs(self.data_home)
        os.symlink(victim, self.data_root)
        proc = self.run_installer("install", self.source, "--version", "v1")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("symlink", proc.stderr)
        self.assertEqual(os.listdir(victim), [])

    def test_source_with_symlink_rejected(self):
        with open(os.path.join(self.source, "innocent.txt"), "w") as fh:
            fh.write("x")
        os.symlink(
            os.path.join(self.source, "innocent.txt"),
            os.path.join(self.source, "alias.qml"),
        )
        proc = self.run_installer("install", self.source, "--version", "v1")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("symlink", proc.stderr)

    def test_source_with_symlink_escape_rejected(self):
        os.symlink("/etc/passwd", os.path.join(self.source, "evil.qml"))
        proc = self.run_installer("install", self.source, "--version", "v1")
        self.assertEqual(proc.returncode, 2)

    def test_release_marker_required_for_deletion(self):
        """A release directory whose marker was tampered with is not
        deleted by uninstall."""
        self.install(version="v1")
        os.unlink(os.path.join(self.release("v1"), ".quickshell-kde-release"))
        proc = self.run_installer("uninstall")
        self.assertNotEqual(proc.returncode, 0)
        self.assertTrue(os.path.isdir(self.release("v1")), "tampered release deleted")


class TestArchives(InstallerHarness):
    def make_archive(self, members, mode="w:gz"):
        archive = os.path.join(self._tmp_parent, "archive.tar.gz")
        with tarfile.open(archive, mode) as tf:
            for name, data in members:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
        return archive

    def test_corrupt_archive_rejected(self):
        archive = os.path.join(self._tmp_parent, "garbage.tar.gz")
        with open(archive, "wb") as fh:
            fh.write(b"this is not a tar archive at all, just noise")
        proc = self.run_installer("install", archive, "--version", "v1")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("cannot read archive", proc.stderr)
        self.assertFalse(os.path.exists(self.data_root))

    def test_truncated_archive_rejected(self):
        archive = os.path.join(self._tmp_parent, "release.tar.gz")
        with tarfile.open(archive, "w:gz") as tf:
            payload = b"// shell" * 64
            info = tarfile.TarInfo("shell.qml")
            info.size = len(payload)
            tf.addfile(info, io.BytesIO(payload))
        with open(archive, "rb") as fh:
            raw = fh.read()
        with open(archive, "wb") as fh:
            fh.write(raw[: len(raw) // 2])
        proc = self.run_installer("install", archive, "--version", "v1")
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(os.path.exists(self.data_root))

    def test_archive_with_symlink_member_rejected(self):
        archive = os.path.join(self._tmp_parent, "evil.tar.gz")
        with tarfile.open(archive, "w:gz") as tf:
            info = tarfile.TarInfo("evil.qml")
            info.type = tarfile.SYMTYPE
            info.linkname = "/etc/passwd"
            tf.addfile(info)
            payload = b"// shell"
            info2 = tarfile.TarInfo("shell.qml")
            info2.size = len(payload)
            tf.addfile(info2, io.BytesIO(payload))
        proc = self.run_installer("install", archive, "--version", "v1")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("symlink", proc.stderr)

    def test_archive_with_path_traversal_rejected(self):
        archive = os.path.join(self._tmp_parent, "traverse.tar.gz")
        with tarfile.open(archive, "w:gz") as tf:
            payload = b"pwned"
            info = tarfile.TarInfo("../escape.txt")
            info.size = len(payload)
            tf.addfile(info, io.BytesIO(payload))
        proc = self.run_installer("install", archive, "--version", "v1")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("escapes", proc.stderr)
        self.assertFalse(
            os.path.exists(os.path.join(self._tmp_parent, "escape.txt")),
            "traversal file was written outside the extraction dir",
        )

    def test_non_archive_file_rejected(self):
        plain = os.path.join(self._tmp_parent, "not-an-archive.txt")
        with open(plain, "w") as fh:
            fh.write("hello")
        proc = self.run_installer("install", plain, "--version", "v1")
        self.assertNotEqual(proc.returncode, 0)


class TestInterruptedInstallation(InstallerHarness):
    def test_stale_staging_leftovers_are_ignored_and_cleaned(self):
        """Simulate an interrupted run: partial staging dir and a
        half-swapped current symlink. The previous release stays intact
        and the next install cleans everything up."""
        self.install(version="v1")

        staging = os.path.join(self.releases_dir, ".staging-interrupted")
        os.makedirs(os.path.join(staging, "modules"))
        with open(os.path.join(staging, "shell.qml"), "w") as fh:
            fh.write("// partial copy")
        tmp_link = os.path.join(self.data_root, "current.tmp-deadbeef")
        os.symlink("releases/v2", tmp_link)

        # The active release is untouched by the leftover state.
        self.assertInstalled("v1")

        src2 = self.make_source("after recovery")
        proc = self.run_installer("update", src2, "--version", "v2")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertInstalled("v2", marker="after recovery")
        self.assertFalse(os.path.exists(staging), "stale staging not cleaned")
        self.assertFalse(os.path.exists(tmp_link), "stale tmp symlink not cleaned")

    def test_orphan_release_not_in_manifest_is_detected(self):
        self.install(version="v1")
        orphan = self.release("orphan")
        os.makedirs(orphan)
        with open(os.path.join(orphan, "shell.qml"), "w") as fh:
            fh.write("// orphan")
        proc = self.run_installer("doctor")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("orphan", proc.stdout)
        # Uninstall must not remove the orphan; it is not owned. The
        # uninstall itself still succeeds (exit 0) and leaves it behind.
        proc = self.run_installer("uninstall")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(os.path.isdir(orphan), "orphan release deleted by uninstall")

    def test_interrupted_between_rename_and_symlink(self):
        """A release dir on disk without an activated symlink: doctor
        flags the inconsistency, install takes the version over."""
        self.install(version="v1")
        # Simulate: v2 was renamed into place but the process died
        # before the symlink swap.
        v2 = self.release("v2")
        shutil.copytree(self.release("v1"), v2)
        with open(os.path.join(v2, ".quickshell-kde-release")) as fh:
            marker = json.load(fh)
        marker["version"] = "v2"
        with open(os.path.join(v2, ".quickshell-kde-release"), "w") as fh:
            json.dump(marker, fh)
        self.assertEqual(self.current_target(), "releases/v1")

        proc = self.run_installer("doctor")
        self.assertIn("not in the manifest", proc.stdout)

        # Installing v2 again must take the orphan over safely.
        src2 = self.make_source("recovered v2")
        proc = self.run_installer("install", src2, "--version", "v2")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertInstalled("v2", marker="recovered v2")
        manifest = self.manifest()
        self.assertEqual(manifest["previous"], "v1")

    def test_lock_prevents_concurrent_installs(self):
        self.install(version="v1")
        lock_path = os.path.join(self.data_root, ".lock")
        fd = os.open(lock_path, os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            src2 = self.make_source("concurrent")
            proc = self.run_installer("update", src2, "--version", "v2")
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("already running", proc.stderr)
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)


class TestPermissionFailures(InstallerHarness):
    def setUp(self):
        super().setUp()
        self._stashed_modes = []

    def tearDown(self):
        for path, mode in self._stashed_modes:
            try:
                os.chmod(path, mode)
            except OSError:
                pass
        super().tearDown()

    def stash_mode(self, path):
        self._stashed_modes.append((path, os.stat(path).st_mode & 0o777))

    def test_unwritable_data_root_reports_actionable_error(self):
        os.makedirs(self.data_home)
        self.stash_mode(self.data_home)
        os.chmod(self.data_home, 0o555)
        try:
            proc = self.run_installer("install", self.source, "--version", "v1")
            self.assertNotEqual(proc.returncode, 0)
            self.assertRegex(proc.stderr, r"cannot (create|acquire|write)")
        finally:
            os.chmod(self.data_home, 0o755)

    def test_unwritable_releases_dir_fails_before_activation(self):
        self.install(version="v1")
        self.stash_mode(self.releases_dir)
        os.chmod(self.releases_dir, 0o555)
        try:
            src2 = self.make_source("blocked update")
            proc = self.run_installer("update", src2, "--version", "v2")
            self.assertNotEqual(proc.returncode, 0)
        finally:
            os.chmod(self.releases_dir, 0o755)
        # The previous release is intact and still active.
        self.assertInstalled("v1")
        self.assertFalse(os.path.exists(self.release("v2")))


class TestDoctor(InstallerHarness):
    def test_doctor_healthy_with_stub_tools(self):
        self.install()
        proc = self.run_installer("doctor")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("all checks passed", proc.stdout)
        self.assertIn("no staging leftovers", proc.stdout)

    def test_doctor_reports_missing_required_tools(self):
        empty_bin = os.path.join(self._tmp_parent, "emptybin")
        os.makedirs(empty_bin)
        self.install()
        proc = self.run_installer("doctor", path=empty_bin)
        self.assertEqual(proc.returncode, 3)
        for tool in ("quickshell", "qdbus6", "kdotool", "wpctl"):
            self.assertIn(tool, proc.stdout)
        self.assertIn("install:", proc.stdout)  # actionable hint

    def test_doctor_reports_dangling_current(self):
        self.install(version="v1")
        shutil.rmtree(self.release("v1"))
        proc = self.run_installer("doctor")
        self.assertEqual(proc.returncode, 3)
        self.assertIn("BROKEN", proc.stdout)

    def test_doctor_detects_missing_shell_binary(self):
        # quickshell missing, everything else present.
        os.unlink(os.path.join(self.bin_dir, "quickshell"))
        proc = self.run_installer("doctor")
        self.assertEqual(proc.returncode, 3)
        self.assertIn("quickshell", proc.stdout)

    def test_list_reports_installation(self):
        self.install(version="v1")
        proc = self.run_installer("list")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("v1", proc.stdout)
        self.assertIn("current", proc.stdout)


class TestSpacesEverywhere(InstallerHarness):
    """The harness already puts spaces in HOME; this class adds spaces
    to the source directory and release versions as well."""

    def test_spaces_in_source_and_version(self):
        src = os.path.join(self._tmp_parent, "source dir with spaces")
        os.makedirs(src)
        with open(os.path.join(src, "shell.qml"), "w") as fh:
            fh.write("// spaced")
        proc = self.run_installer(
            "install", src, "--version", "v1-spaced.2026"
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertInstalled("v1-spaced.2026")
        with open(self.launcher_path) as fh:
            content = fh.read()
        self.assertIn(f"'{self.data_root}'", content)
        # The launcher must be valid sh even with spaces everywhere.
        check = subprocess.run(
            ["sh", "-n", self.launcher_path], capture_output=True, text=True
        )
        self.assertEqual(check.returncode, 0, check.stderr)


class TestDependencyDiagnostics(InstallerHarness):
    def test_doctor_rejects_old_quickshell(self):
        self.make_stub("quickshell", stdout="Quickshell 0.2.9 (old)")
        self.install(version="v1")
        proc = self.run_installer("doctor")
        self.assertEqual(proc.returncode, 3, proc.stdout)
        self.assertIn("TOO OLD", proc.stdout)
        self.assertIn("0.3.2", proc.stdout)

    def test_doctor_accepts_minimum_quickshell(self):
        self.make_stub("quickshell", stdout="Quickshell 0.3.2 (exact)")
        self.install(version="v1")
        proc = self.run_installer("doctor")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn(">= 0.3.2", proc.stdout)

    def test_doctor_reports_build_components(self):
        self.install(version="v1")
        proc = self.run_installer("doctor")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("Optional native KWin event bridge", proc.stdout)
        self.assertIn("cmake", proc.stdout)
        self.assertIn("C++17 compiler", proc.stdout)

    def test_doctor_flags_partial_bridge(self):
        self.install(version="v1")
        bridge = os.path.join(self.release("v1"), BRIDGE_REL_DIR)
        os.makedirs(bridge)
        with open(os.path.join(bridge, BRIDGE_PLUGIN_SO), "wb") as fh:
            fh.write(b"\x7fELF")
        proc = self.run_installer("doctor")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("partial", proc.stdout)

    def test_doctor_flags_complete_bridge(self):
        self.install(version="v1")
        bridge = os.path.join(self.release("v1"), BRIDGE_REL_DIR)
        os.makedirs(bridge)
        for name in (BRIDGE_PLUGIN_SO, BRIDGE_LIBRARY_SO):
            with open(os.path.join(bridge, name), "wb") as fh:
                fh.write(b"\x7fELF")
        proc = self.run_installer("doctor")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("both .so present", proc.stdout)


class TestBridgeBuild(InstallerHarness):
    def bridge_source(self):
        return self.make_source(
            "bridge",
            extra_files=[os.path.join(BRIDGE_REL_DIR, "CMakeLists.txt")],
        )

    def put_prebuilt(self, source, names=(BRIDGE_PLUGIN_SO, BRIDGE_LIBRARY_SO)):
        bridge = os.path.join(source, BRIDGE_REL_DIR)
        os.makedirs(bridge, exist_ok=True)
        for name in names:
            with open(os.path.join(bridge, name), "wb") as fh:
                fh.write(b"\x7fELF" + b"stub")

    def test_build_bridge_ships_both_artifacts(self):
        self.make_cmake_stub()
        src = self.bridge_source()
        proc = self.run_installer(
            "install", src, "--version", "v1", "--build-bridge"
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        bridge = os.path.join(self.release("v1"), BRIDGE_REL_DIR)
        for name in (BRIDGE_PLUGIN_SO, BRIDGE_LIBRARY_SO):
            self.assertTrue(
                os.path.isfile(os.path.join(bridge, name)),
                f"{name} not shipped into the release",
            )

    def test_build_bridge_without_cmake_fails_cleanly(self):
        os.unlink(os.path.join(self.bin_dir, "cmake"))
        src = self.bridge_source()
        proc = self.run_installer(
            "install", src, "--version", "v1", "--build-bridge"
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("cmake", proc.stderr)
        self.assertFalse(os.path.exists(self.data_root))

    def test_build_bridge_partial_output_fails(self):
        self.make_cmake_stub(artifacts=(BRIDGE_PLUGIN_SO,))
        src = self.bridge_source()
        proc = self.run_installer(
            "install", src, "--version", "v1", "--build-bridge"
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(BRIDGE_LIBRARY_SO, proc.stderr)
        self.assertFalse(os.path.exists(self.release("v1")))

    def test_failed_build_keeps_previous_release(self):
        self.install(version="v1")
        self.make_cmake_stub(artifacts=(BRIDGE_PLUGIN_SO,))
        src = self.bridge_source()
        proc = self.run_installer(
            "update", src, "--version", "v2", "--build-bridge"
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertInstalled("v1")
        self.assertFalse(os.path.exists(self.release("v2")))

    def test_build_bridge_dry_run_changes_nothing(self):
        self.make_cmake_stub()
        src = self.bridge_source()
        proc = self.run_installer(
            "install", src, "--version", "v1", "--build-bridge", "--dry-run"
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("will build", proc.stdout)
        self.assertFalse(os.path.exists(self.data_root))

    def test_prebuilt_bridge_is_shipped_without_flag(self):
        src = self.bridge_source()
        self.put_prebuilt(src)
        proc = self.run_installer("install", src, "--version", "v1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        dest = os.path.join(self.release("v1"), BRIDGE_REL_DIR)
        for name in (BRIDGE_PLUGIN_SO, BRIDGE_LIBRARY_SO):
            self.assertTrue(os.path.isfile(os.path.join(dest, name)))

    def test_partial_prebuilt_bridge_is_refused(self):
        src = self.bridge_source()
        self.put_prebuilt(src, names=(BRIDGE_PLUGIN_SO,))
        proc = self.run_installer("install", src, "--version", "v1")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("incomplete", proc.stderr)
        self.assertFalse(os.path.exists(self.data_root))

    def test_non_elf_prebuilt_bridge_is_refused(self):
        src = self.bridge_source()
        bridge = os.path.join(src, BRIDGE_REL_DIR)
        os.makedirs(bridge, exist_ok=True)
        for name in (BRIDGE_PLUGIN_SO, BRIDGE_LIBRARY_SO):
            with open(os.path.join(bridge, name), "w") as fh:
                fh.write("not an elf")
        proc = self.run_installer("install", src, "--version", "v1")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("ELF", proc.stderr)


class TestCompatibilityGate(InstallerHarness):
    def write_release_json(self, source, payload):
        with open(os.path.join(source, "release.json"), "w") as fh:
            json.dump(payload, fh)

    def test_newer_installer_schema_refused(self):
        self.write_release_json(
            self.source, {"version": "v1", "min_installer_schema": 99}
        )
        proc = self.run_installer("install", self.source, "--version", "v1")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("installer schema", proc.stderr)
        self.assertFalse(os.path.exists(self.data_root))

    def test_non_linux_platform_refused(self):
        self.write_release_json(
            self.source, {"version": "v1", "platforms": ["windows", "darwin"]}
        )
        proc = self.run_installer("install", self.source, "--version", "v1")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Linux", proc.stderr)

    def test_too_old_quickshell_blocks_unless_accepted(self):
        self.make_stub("quickshell", stdout="Quickshell 0.3.0")
        self.write_release_json(
            self.source, {"version": "v1", "quickshell_min": "9.0.0"}
        )
        proc = self.run_installer("install", self.source, "--version", "v1")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("incompatible", proc.stderr)

        proc = self.run_installer(
            "install", self.source, "--version", "v1", "--allow-incompatible"
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("accepted incompatibility", proc.stdout)

    def test_unknown_quickshell_version_is_a_warning(self):
        self.make_stub("quickshell", body="exit 0\n")
        self.write_release_json(
            self.source, {"version": "v1", "quickshell_min": "9.0.0"}
        )
        proc = self.run_installer("install", self.source, "--version", "v1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("could not be determined", proc.stdout)


class TestRepair(InstallerHarness):
    def test_repair_restores_missing_current_symlink(self):
        self.install(version="v1")
        os.unlink(os.path.join(self.data_root, "current"))
        self.assertEqual(self.run_installer("doctor").returncode, 3)
        proc = self.run_installer("repair")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertInstalled("v1")
        self.assertEqual(self.run_installer("doctor").returncode, 0)

    def test_repair_restores_missing_launcher(self):
        self.install(version="v1")
        os.unlink(self.launcher_path)
        proc = self.run_installer("repair")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(os.path.isfile(self.launcher_path))
        self.assertTrue(os.access(self.launcher_path, os.X_OK))

    def test_repair_recovers_interrupted_same_version_replacement(self):
        self.install(version="v1")
        # Simulate: old tree moved to .trash, process died before rename.
        trash = os.path.join(self.data_root, ".trash")
        os.makedirs(trash, exist_ok=True)
        os.rename(self.release("v1"), os.path.join(trash, "v1-deadbeef"))
        self.assertFalse(os.path.isdir(self.release("v1")))
        proc = self.run_installer("repair")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertInstalled("v1")
        self.assertEqual(self.run_installer("doctor").returncode, 0)

    def test_repair_uses_manifest_not_orphan_as_source_of_truth(self):
        """Symlink points at a complete valid orphan while the manifest still
        records v1: repair must restore v1, not silently adopt the orphan."""
        self.install(version="v1")
        orphan = self.release("v2")
        shutil.copytree(self.release("v1"), orphan)
        with open(os.path.join(orphan, ".quickshell-kde-release")) as fh:
            marker = json.load(fh)
        marker["version"] = "v2"
        with open(os.path.join(orphan, ".quickshell-kde-release"), "w") as fh:
            json.dump(marker, fh)
        current = os.path.join(self.data_root, "current")
        os.unlink(current)
        os.symlink("releases/v2", current)
        proc = self.run_installer("repair")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(self.current_target(), "releases/v1")
        self.assertTrue(os.path.isdir(orphan), "orphan must not be deleted")

    def test_repair_cleans_stale_leftovers(self):
        self.install(version="v1")
        staging = os.path.join(self.releases_dir, ".staging-dead")
        os.makedirs(staging)
        tmp_link = os.path.join(self.data_root, "current.tmp-dead")
        os.symlink("releases/v9", tmp_link)
        proc = self.run_installer("repair")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse(os.path.lexists(staging))
        self.assertFalse(os.path.lexists(tmp_link))

    def test_repair_dry_run_changes_nothing(self):
        self.install(version="v1")
        os.unlink(os.path.join(self.data_root, "current"))
        proc = self.run_installer("repair", "--dry-run")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("dry-run", proc.stdout)
        self.assertFalse(os.path.islink(os.path.join(self.data_root, "current")))

    def test_repair_refuses_foreign_launcher(self):
        self.install(version="v1")
        with open(self.launcher_path, "w") as fh:
            fh.write("#!/bin/sh\n# not ours\n")
        proc = self.run_installer("repair")
        self.assertNotEqual(proc.returncode, 0)
        with open(self.launcher_path) as fh:
            self.assertEqual(fh.read(), "#!/bin/sh\n# not ours\n")

    def test_repair_without_install_fails_without_creating_state(self):
        proc = self.run_installer("repair")
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(os.path.exists(self.data_root))


class TestActivationReversal(InstallerHarness):
    def autostart_path(self):
        return os.path.join(
            self.config_home, "autostart", "quickshell-kde.desktop"
        )

    def test_deactivate_then_activate_restores_autostart(self):
        self.install(extra=("--enable-autostart",))
        self.assertTrue(os.path.isfile(self.autostart_path()))
        proc = self.run_installer("deactivate")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse(os.path.exists(self.autostart_path()))
        self.assertInstalled("v1")

        proc = self.run_installer("activate")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(os.path.isfile(self.autostart_path()))

    def test_repeated_deactivate_preserves_preference(self):
        self.install(extra=("--enable-autostart",))
        for _ in range(3):
            self.assertEqual(self.run_installer("deactivate").returncode, 0)
        self.assertTrue(self.manifest().get("autostart_preferred"))
        proc = self.run_installer("activate")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(os.path.isfile(self.autostart_path()))

    def test_deactivate_without_autostart_keeps_install(self):
        self.install(version="v1")
        proc = self.run_installer("deactivate")
        self.assertEqual(proc.returncode, 0)
        self.assertInstalled("v1")

    def test_activate_enable_autostart_flag(self):
        self.install(version="v1")
        proc = self.run_installer("activate", "--enable-autostart")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(os.path.isfile(self.autostart_path()))

    def test_activate_never_overwrites_foreign_autostart(self):
        self.install(version="v1")
        autostart_dir = os.path.join(self.config_home, "autostart")
        os.makedirs(autostart_dir)
        foreign = os.path.join(autostart_dir, "quickshell-kde.desktop")
        with open(foreign, "w") as fh:
            fh.write("[Desktop Entry]\nName=foreign\n")
        proc = self.run_installer("activate", "--enable-autostart")
        self.assertNotEqual(proc.returncode, 0)
        with open(foreign) as fh:
            self.assertIn("foreign", fh.read())

    def test_deactivate_dry_run_changes_nothing(self):
        self.install(extra=("--enable-autostart",))
        proc = self.run_installer("deactivate", "--dry-run")
        self.assertEqual(proc.returncode, 0)
        self.assertTrue(os.path.isfile(self.autostart_path()))


class TestPrune(InstallerHarness):
    def test_prune_keeps_protected_and_newest(self):
        self.install(version="v1")
        for version in ("v2", "v3"):
            src = self.make_source(version)
            proc = self.run_installer("update", src, "--version", version)
            self.assertEqual(proc.returncode, 0, proc.stderr)
        proc = self.run_installer("prune", "--keep", "0")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse(os.path.exists(self.release("v1")))
        self.assertTrue(os.path.isdir(self.release("v2")))
        self.assertTrue(os.path.isdir(self.release("v3")))
        self.assertInstalled("v3")

    def test_prune_never_removes_current_or_previous(self):
        self.install(version="v1")
        src = self.make_source("v2")
        self.run_installer("update", src, "--version", "v2")
        proc = self.run_installer("prune", "--keep", "0")
        self.assertEqual(proc.returncode, 0)
        self.assertTrue(os.path.isdir(self.release("v1")))
        self.assertTrue(os.path.isdir(self.release("v2")))

    def test_prune_protects_live_symlink_target(self):
        """Even if the manifest's current field is stale, the release the
        symlink actually points at must not be pruned."""
        self.install(version="v1")
        src = self.make_source("v2")
        self.run_installer("update", src, "--version", "v2")
        src3 = self.make_source("v3")
        self.run_installer("update", src3, "--version", "v3")
        # Point the live symlink at v1 while manifest stays current=v3.
        current = os.path.join(self.data_root, "current")
        os.unlink(current)
        os.symlink("releases/v1", current)
        proc = self.run_installer("prune", "--keep", "0")
        # Inconsistent (symlink != manifest) => refuse, deleting nothing.
        self.assertNotEqual(proc.returncode, 0)
        for version in ("v1", "v2", "v3"):
            self.assertTrue(os.path.isdir(self.release(version)))

    def test_prune_refuses_inconsistent_state(self):
        self.install(version="v1")
        src = self.make_source("v2")
        self.run_installer("update", src, "--version", "v2")
        shutil.rmtree(self.release("v1"))  # manifest still lists it
        proc = self.run_installer("prune", "--keep", "0")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("inconsistent", proc.stderr)
        self.assertTrue(os.path.isdir(self.release("v2")))

    def test_prune_dry_run_changes_nothing(self):
        self.install(version="v1")
        src = self.make_source("v2")
        self.run_installer("update", src, "--version", "v2")
        proc = self.run_installer("prune", "--keep", "0", "--dry-run")
        self.assertEqual(proc.returncode, 0)
        self.assertTrue(os.path.isdir(self.release("v1")))

    def test_prune_requires_keep(self):
        self.install(version="v1")
        proc = self.run_installer("prune")
        self.assertNotEqual(proc.returncode, 0)


class TestTransactionConsistency(InstallerHarness):
    """Failure injection: the manifest write is the last commit step. A
    failure there must not leave the symlink pointing at uncommitted state."""

    def load_module(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "arena_installer_under_test", INSTALLER
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def make_args(self, command, source, version):
        from types import SimpleNamespace

        return SimpleNamespace(
            command=command,
            source=source,
            version=version,
            enable_autostart=False,
            build_bridge=False,
            allow_incompatible=False,
            dry_run=False,
        )

    def test_manifest_write_failure_rolls_back_first_install(self):
        from unittest import mock

        module = self.load_module()
        paths = module.Paths(self.env())
        args = self.make_args("install", self.source, "v1")
        with mock.patch.object(
            module, "save_manifest", side_effect=module.InstallerError("injected")
        ):
            with self.assertRaises(module.InstallerError):
                module.cmd_install(args, paths)
        self.assertFalse(os.path.lexists(os.path.join(self.data_root, "current")))
        self.assertFalse(os.path.exists(self.release("v1")))
        self.assertFalse(os.path.exists(self.launcher_path))
        self.assertFalse(os.path.exists(os.path.join(self.data_root, "manifest.json")))

    def test_manifest_write_failure_keeps_previous_release_active(self):
        from unittest import mock

        self.install(version="v1")
        module = self.load_module()
        paths = module.Paths(self.env())
        src2 = self.make_source("v2 content")
        args = self.make_args("update", src2, "v2")
        with mock.patch.object(
            module, "save_manifest", side_effect=module.InstallerError("injected")
        ):
            with self.assertRaises(module.InstallerError):
                module.cmd_install(args, paths)
        self.assertInstalled("v1")
        self.assertEqual(self.manifest()["current"], "v1")
        self.assertFalse(os.path.exists(self.release("v2")))

    def test_manifest_write_failure_preserves_same_version_content(self):
        from unittest import mock

        self.install(source=self.make_source("first"), version="v1")
        module = self.load_module()
        paths = module.Paths(self.env())
        src2 = self.make_source("replacement")
        args = self.make_args("install", src2, "v1")
        with mock.patch.object(
            module, "save_manifest", side_effect=module.InstallerError("injected")
        ):
            with self.assertRaises(module.InstallerError):
                module.cmd_install(args, paths)
        self.assertInstalled("v1", marker="first")


class TestNoStateOnAbsentInstall(InstallerHarness):
    def test_readonly_commands_do_not_create_data_root(self):
        for command in ("rollback", "uninstall", "repair", "deactivate", "prune"):
            extra = ("--keep", "0") if command == "prune" else ()
            proc = self.run_installer(command, *extra)
            self.assertNotEqual(proc.returncode, 0, command)
            self.assertFalse(
                os.path.exists(self.data_root),
                f"{command} created installation state",
            )


class TestDailyDriverLifecycle(InstallerHarness):
    """End-to-end install -> upgrade -> rollback -> deactivate/activate ->
    repair -> uninstall in an isolated HOME with spaces everywhere."""

    def test_full_lifecycle(self):
        self.install(source=self.make_source("one"), version="v1")
        self.assertInstalled("v1", marker="one")

        src2 = self.make_source("two")
        proc = self.run_installer("update", src2, "--version", "v2")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertInstalled("v2", marker="two")

        proc = self.run_installer("rollback")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertInstalled("v1", marker="one")

        proc = self.run_installer("rollback")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertInstalled("v2", marker="two")

        proc = self.run_installer("deactivate")
        self.assertEqual(proc.returncode, 0)
        self.assertInstalled("v2")
        proc = self.run_installer("activate")
        self.assertEqual(proc.returncode, 0)

        os.makedirs(self.user_config_dir, exist_ok=True)
        with open(os.path.join(self.user_config_dir, "dock_config.json"), "w") as fh:
            fh.write('{"keep": true}')

        os.unlink(os.path.join(self.data_root, "current"))
        proc = self.run_installer("repair")
        self.assertEqual(proc.returncode, 0)
        self.assertInstalled("v2")

        proc = self.run_installer("uninstall")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse(os.path.exists(self.releases_dir))
        self.assertFalse(os.path.exists(self.launcher_path))
        self.assertTrue(
            os.path.isfile(os.path.join(self.user_config_dir, "dock_config.json"))
        )


class TestBootstrapScript(InstallerHarness):
    BOOTSTRAP = os.path.join(REPO_ROOT, "install.sh")

    def bootstrap_env(self, uid):
        id_stub = os.path.join(self.bin_dir, "id")
        with open(id_stub, "w") as fh:
            fh.write(f'#!/bin/sh\nif [ "$1" = "-u" ]; then echo "{uid}"; fi\n')
        os.chmod(id_stub, 0o755)
        path = os.pathsep.join(
            [
                self.bin_dir,
                os.path.dirname(sys.executable),
                "/usr/bin",
                "/bin",
            ]
        )
        env = self.env(path=path)
        env["ARENA_SKIP_DOCTOR"] = "1"
        # The harness PATH contains a python3 stub; point the bootstrap at
        # the real interpreter explicitly.
        env["PYTHON"] = sys.executable
        return env

    def run_bootstrap(self, *args, uid=1000):
        return subprocess.run(
            ["sh", self.BOOTSTRAP, *args],
            env=self.bootstrap_env(uid),
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )

    def test_bootstrap_is_valid_sh(self):
        proc = subprocess.run(
            ["sh", "-n", self.BOOTSTRAP], capture_output=True, text=True
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_bootstrap_refuses_root(self):
        proc = self.run_bootstrap(uid=0)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("root", proc.stderr)
        self.assertFalse(os.path.exists(self.data_root))

    def test_bootstrap_installs_as_user(self):
        proc = self.run_bootstrap()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(os.path.isfile(self.launcher_path))
        self.assertTrue(os.path.isdir(os.path.join(self.data_root, "releases")))


if __name__ == "__main__":
    unittest.main()
