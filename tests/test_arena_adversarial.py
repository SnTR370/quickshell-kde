"""Adversarial regression suite for the arena installer (audit-derived).

Origin
======
These tests are the hardened form of the independent adversarial audit
against ``feat/arena-installer`` v0.2 at 763c62e, revised per the
test-correctness review of commit 7d49938. Each confirmed defect is
encoded as a test that asserts the CORRECT expected behavior — the test
FAILS against the vulnerable implementation and documents the bug.

Correctness contract encoded here (audit review items 1-6)
==========================================================
* The DURABLE commit boundary is manifest persistence (save_manifest):
  a crash BEFORE it must converge recovery back to the previously
  committed generation; a crash AFTER it must honor the newly committed
  generation. Recovery never invents a third state.
* Committed release identity is verified by payload content hashes
  (everything except the timestamp-bearing release marker) plus the
  marker's claimed version — before interruption, after repair, and
  across rollback.
* Tests never require the implementation to keep any particular
  intermediate state, directory layout, or pre-commit write ordering
  (e.g. WHEN the autostart file is written is an implementation
  detail; what survives uninstall/repair is the contract).
* Every SIGKILL injection is proven to have reached its intended
  boundary via the driver's pre-kill stamp file; a missed injection
  fails the test explicitly.

Expected failures against 763c62e (confirmed defects, release-blocking
per maintainer) — each row also states what the failure establishes:
  1. TestSameVersionInterruption.test_recovery_before_manifest_save_
     restores_committed_generation
     -> repair today adopts the UNCOMMITTED replacement and leaks the
        committed generation into .trash; recovery must follow the
        durable boundary (manifest), not the pointer swap.
  2. TestSameVersionInterruption.test_recovery_after_manifest_persist_
     honors_commit_and_reclaims_debris
     -> after a committed transaction a superseded same-version tree
        survives in .trash forever; repair neither reclaims nor flags
        it, while the committed replacement is (correctly) active.
  3. TestSameVersionInterruption.test_doctor_surfaces_uncommitted_divergence
     -> doctor reports an installation as fully healthy while disk and
        manifest disagree about which same-version generation is
        committed (false green).
  4. TestSameVersionInterruption.test_uninstall_reclaims_crash_trash_orphan
     -> installer-owned debris from its own crashed transaction
        survives uninstall; reclaim must be marker-scoped (foreign
        files still preserved).
  5. TestAutostartIntent.test_interrupted_install_leaves_no_tagged_autostart
  6. TestAutostartIntent.test_interrupted_update_leaves_no_tagged_autostart
     -> an installer-tagged autostart file written pre-commit but never
        persisted in the manifest survives uninstall forever (the test
        is order-agnostic: a fix that defers autostart writes past the
        commit boundary passes vacuously-clean, which is correct).
  7. TestAutostartIntent.test_interrupted_deactivate_converges_to_disabled
     -> a crash inside deactivate plus repair RESURRECTS autostart the
        user had just disabled; user intent must converge, not revert.
  8. TestLauncherIsolation.test_launcher_kill_is_instance_scoped
     -> the generated launcher's `kill` is a bare global kill whose
        blast radius is every shell-host instance of the user session.
  9. TestBridgeDiagnostics.test_doctor_caveats_unverified_bridge_pair
     -> doctor claims bridge health from artifact existence + ELF
        magic alone; an unloadable pair is reported as [ok].

Everything else passes on 763c62e and guards contract behavior the
audit verified (crash-boundary convergence, .trash restore when the
target is missing — protected against over-eager cleanup fixes by
content-hash identity, archive/ownership/boundary hardening,
byte-for-byte configuration preservation). The one offscreen native-
bridge load test is opt-in gated (QS_KDE_OFFSCREEN_TESTS=1) and must
not be enabled without maintainer authorization.

Safety contract
===============
Every test runs the real installer CLI as a subprocess under a
disposable temporary HOME / XDG_DATA_HOME / XDG_CONFIG_HOME (spaces in
every path). Crashes are injected by the companion driver, which
SIGKILLs only its own process and stamps its boundary. The host HOME,
Plasma session, and any real compositor process are never touched:
launcher tests execute a recorded-argv stub binary found earlier on
PATH, so no real host process is ever started or signalled.
"""

from __future__ import annotations

import hashlib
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

RELEASE_MARKER = ".quickshell-kde-release"
BRIDGE_REL_DIR = os.path.join("services", "kwin", "bridge")
BRIDGE_PLUGIN_SO = "libkwineventbridgeplugin.so"
BRIDGE_LIBRARY_SO = "libkwineventbridge.so"

CONFIG_SENTINEL = '{"sentinel": "byte-for-byte-protected"}'


class AdversarialHarness(InstallerHarness):
    """Shared helpers: proven crash injection, content identity, sentinels."""

    # -- crash injection with injection proof -------------------------------

    def crash(self, killpoint, *args, path=None):
        """Run the installer under the SIGKILL injector.

        Fails explicitly unless ALL of:
          a) the process died by SIGKILL (rc == -9);
          b) the driver's stamp file proves the boundary predicate for
             THIS killpoint actually fired (a missed or misplaced
             injection cannot silently produce a green test)."""
        stamp = os.path.join(self._tmp_parent, "crash-stamp")
        env = self.env(path)
        env["ARENA_CRASH_STAMP"] = stamp
        proc = subprocess.run(
            [sys.executable, CRASH_DRIVER, INSTALLER, killpoint, *args],
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
        )
        self.assertEqual(
            proc.returncode, -9,
            f"expected SIGKILL at {killpoint}, got rc={proc.returncode}\n"
            f"stdout: {proc.stdout}\nstderr: {proc.stderr}",
        )
        self.assertTrue(
            os.path.isfile(stamp),
            f"injection UNPROVEN: the driver never reached {killpoint!r} "
            f"(no stamp written); installer likely finished or died elsewhere\n"
            f"stdout: {proc.stdout}",
        )
        with open(stamp) as fh:
            fired = fh.read().strip()
        self.assertEqual(fired, f"fired:{killpoint}",
                         f"injection landed at the wrong boundary: {fired!r}")
        os.unlink(stamp)
        return proc

    # -- committed generation identity ---------------------------------------

    def tree_hash(self, directory):
        """Deterministic payload hash of a release tree: every regular
        file's relpath+content, sorted. The release marker is excluded
        from the payload digest (it embeds a per-install timestamp) but
        its claimed version is checked separately via marker_version()."""
        digest = hashlib.sha256()
        entries = []
        for root, dirs, names in os.walk(directory):
            dirs.sort()
            for name in sorted(names):
                full = os.path.join(root, name)
                rel = os.path.relpath(full, directory)
                if rel == RELEASE_MARKER:
                    continue
                with open(full, "rb") as fh:
                    entries.append((rel, fh.read()))
        for rel, data in sorted(entries):
            digest.update(rel.encode())
            digest.update(b"\0")
            digest.update(hashlib.sha256(data).digest())
        return digest.hexdigest()

    def marker_version(self, directory):
        with open(os.path.join(directory, RELEASE_MARKER)) as fh:
            return json.load(fh).get("version")

    def committed_identity(self):
        """(tree_hash, marker_version, manifest_fields) of the ACTIVE
        release plus what the manifest RECORDS about it — the full
        committed-state fingerprint used across interruption."""
        self.assertIsNotNone(self.current_target(), "current symlink missing")
        resolved = os.path.join(self.data_root, self.current_target())
        manifest = self.manifest()
        version = os.path.basename(self.current_target())
        record = manifest.get("releases", {}).get(version, {})
        return {
            "hash": self.tree_hash(resolved),
            "marker_version": self.marker_version(resolved),
            "manifest_current": manifest.get("current"),
            "manifest_files": record.get("files"),
            "disk_top_level_entries": sorted(os.listdir(resolved)),
        }

    # -- sentinels -----------------------------------------------------------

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

    # -- .trash forensics ------------------------------------------------------

    def trash_entries_with_valid_marker(self, version):
        """Trees in .trash that carry a valid marker claiming `version`."""
        trash = os.path.join(self.data_root, ".trash")
        found = []
        if not os.path.isdir(trash):
            return found
        for name in sorted(os.listdir(trash)):
            candidate = os.path.join(trash, name)
            if os.path.islink(candidate) or not os.path.isdir(candidate):
                continue
            marker = os.path.join(candidate, RELEASE_MARKER)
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
# Confirmed defects: same-version interrupted replacement.
# Recovery must follow the DURABLE commit boundary (manifest persistence),
# verified by committed-generation content hashes — never by the
# vulnerable implementation's intermediate directory layout.
# ---------------------------------------------------------------------------


class TestSameVersionInterruption(AdversarialHarness):

    def setUp(self):
        super().setUp()
        self.sentinel = self.write_config_sentinel()
        self.install(version="v1")
        # Fingerprint the ORIGINAL committed generation (genA) before any
        # interruption: this identity must be recoverable across every
        # pre-commit crash window and across rollback.
        self.gen_a_hash = self.tree_hash(self.release("v1"))
        self.assertEqual(self.marker_version(self.release("v1")), "v1")

    # -- guards (green on 763c62e): durable-boundary identity -----------------

    def test_committed_identity_survives_update_and_rollback(self):
        """GUARD: rollback restores the EXACT committed generation —
        payload hash and marker version byte-identical to what was
        committed before the update."""
        self.install(version="v2", source=self.make_source("genB"))
        gen_b_hash = self.tree_hash(self.release("v2"))
        self.assertNotEqual(gen_b_hash, self.gen_a_hash,
                            "fixture must actually differ between generations")
        self.run_installer("rollback")
        identity = self.committed_identity()
        self.assertEqual(identity["hash"], self.gen_a_hash,
                         "rollback did not restore the committed generation content")
        self.assertEqual(identity["marker_version"], "v1")
        self.assertEqual(identity["manifest_current"], "v1")

    def test_crash_boundaries_converge_to_runnable_consistent_state(self):
        """GUARD: SIGKILL at each durable-boundary window must always
        converge — after repair — to a runnable release, executable
        tagged launcher, doctor rc 0, and intact user config. The test
        asserts NO intermediate layout: it never inspects .trash or the
        staging dir here, only post-repair convergence."""
        for killpoint in (
            "before-staging-rename",
            "after-trash-move",
            "after-symlink-swap",
            "before-manifest-save",
            "after-manifest-persist",
        ):
            with self.subTest(killpoint=killpoint):
                self.install(version="w1", source=self.make_source("w1-base"))
                replacement = self.make_source(f"crash-{killpoint}")
                self.crash(killpoint, "install", replacement, "--version", "w1")
                self.assert_config_intact(self.sentinel)
                repair = self.run_installer("repair")
                self.assertEqual(repair.returncode, 0,
                                 repair.stdout + repair.stderr)
                identity = self.committed_identity()
                self.assertEqual(identity["marker_version"], "w1")
                self.assertTrue(
                    os.path.isfile(os.path.join(
                        self.data_root, self.current_target(), "shell.qml")),
                    "current does not resolve to a runnable release",
                )
                self.assertTrue(
                    os.access(self.launcher_path, os.X_OK),
                    "launcher missing or not executable",
                )
                # (The exact-generation identity requirements for the
                # pre/post manifest-persist windows are the dedicated
                # defect tests below; this loop only pins convergence to
                # a runnable, doctor-accepted state at every boundary.)
                doctor = self.run_installer("doctor")
                self.assertEqual(doctor.returncode, 0, doctor.stdout)

    def test_repair_restores_committed_generation_when_target_missing(self):
        """GUARD (strengthened): when the crash happens while the OLD
        committed tree is parked aside and the replacement has NOT
        landed, repair must restore the COMMITTED generation — proven by
        exact payload hash, not just 'a v1 exists'. This pins the
        recovery path a future trash-reclaim fix must not break."""
        self.install(version="v2", source=self.make_source("genB"))
        v2_hash = self.tree_hash(self.release("v2"))
        replacement = self.make_source("genC-not-committed")
        self.crash("after-trash-move", "install", replacement, "--version", "v2")
        proc = self.run_installer("repair")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        identity = self.committed_identity()
        self.assertEqual(identity["hash"], v2_hash,
                         "repair restored something other than the committed "
                         "generation (or the replacement was wrongly adopted)")
        self.assertEqual(self.trash_entries_with_valid_marker("v2"), [],
                         "restore must consume, not duplicate, the parked copy")

    # -- defect tests (RED on 763c62e) ----------------------------------------

    def test_recovery_before_manifest_save_restores_committed_generation(self):
        """DEFECT TEST (expected FAIL on 763c62e, review items 1+3+4).

        Reinstalling v1 with different content, SIGKILLed BEFORE the
        durable commit point (save_manifest): the replacement was never
        committed. Repair must converge back to the ORIGINAL committed
        generation — same payload hash — and leave no second tree
        claiming version v1 anywhere. Today repair silently accepts the
        uncommitted replacement (hash differs from genA) and strands the
        committed generation in .trash."""
        replacement = self.make_source("genB-uncommitted")
        self.crash("before-manifest-save", "install", replacement, "--version", "v1")
        proc = self.run_installer("repair")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        identity = self.committed_identity()
        self.assertEqual(
            identity["hash"], self.gen_a_hash,
            "recovery adopted the UNCOMMITTED replacement instead of the "
            "manifest-committed generation (durable boundary violated)",
        )
        self.assertEqual(identity["marker_version"], "v1")
        self.assertEqual(
            self.trash_entries_with_valid_marker("v1"), [],
            "a second tree claiming the committed version survived repair",
        )
        recorded = self.manifest()["releases"]["v1"].get("files")
        if isinstance(recorded, int):
            self.assertEqual(
                recorded, len(identity["disk_top_level_entries"]),
                "manifest record disagrees with the restored tree shape",
            )
        self.assert_config_intact(self.sentinel)

    def test_recovery_after_manifest_persist_honors_commit_and_reclaims_debris(self):
        """DEFECT TEST (expected FAIL on 763c62e, review item 4).

        The mirror window: SIGKILL immediately AFTER save_manifest —
        the replacement IS committed (manifest persisted), so recovery
        must HONOR it (not roll it back) while reclaiming the superseded
        old tree left in .trash by the same transaction. Today repair
        is a silent no-op and the superseded same-version tree survives
        indefinitely: the installation holds two trees claiming v1 with
        only one committed."""
        replacement = self.make_source("genB-committed")
        self.crash("after-manifest-persist", "install", replacement, "--version", "v1")
        committed_hash = self.tree_hash(self.release("v1"))
        proc = self.run_installer("repair")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        identity = self.committed_identity()
        # Commit honored: the committed replacement stays active.
        self.assertEqual(identity["hash"], committed_hash,
                         "repair must not roll back a committed transaction")
        # Debris reclaimed: no second v1-claiming tree remains.
        self.assertEqual(
            self.trash_entries_with_valid_marker("v1"), [],
            "superseded generation from the committed transaction was "
            "neither reclaimed nor survived as an unambiguous state",
        )
        doctor = self.run_installer("doctor")
        self.assertEqual(doctor.returncode, 0, doctor.stdout)

    def test_doctor_surfaces_uncommitted_divergence(self):
        """DEFECT TEST (expected FAIL on 763c62e, audit P2-1 'false green').

        After a pre-commit crash the disk and the manifest disagree
        about WHICH same-version generation is committed. doctor must
        not declare the installation healthy: it must report the
        divergence (problem or explicit warning) — in ANY wording, and
        regardless of which directory the implementation uses to stage
        recovery material."""
        replacement = self.make_source("genB-uncommitted")
        self.crash("before-manifest-save", "install", replacement, "--version", "v1")
        proc = self.run_installer("doctor")
        output = (proc.stdout + proc.stderr).lower()
        flagged = (
            proc.returncode != 0
            or any(word in output for word in
                   ("uncommitted", "divergence", "inconsisten", "stale",
                    "superseded", "orphan", "trash", "torn"))
        )
        self.assertTrue(
            flagged,
            "doctor declared the installation fully healthy while disk and "
            f"manifest disagreed on the committed generation:\n{proc.stdout}",
        )

    def test_uninstall_reclaims_crash_trash_orphan(self):
        """DEFECT TEST (expected FAIL on 763c62e, audit B6).

        uninstall removes everything the installer owns; a superseded
        release tree its own crashed transaction left in .trash is
        installer debris and must not survive uninstall. The reclaim
        must stay marker-scoped: foreign files and user config remain."""
        replacement = self.make_source("genB-uncommitted")
        self.crash("before-manifest-save", "install", replacement, "--version", "v1")
        unrelated = os.path.join(self.data_root, "user-notes.txt")
        with open(unrelated, "w") as fh:
            fh.write("keep me")
        proc = self.run_installer("uninstall")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        leftover = self.trash_entries_with_valid_marker("v1")
        self.assertEqual(
            leftover, [],
            f"uninstall leaked superseded release trees: {leftover}",
        )
        self.assertTrue(os.path.exists(unrelated),
                        "unrelated user file in the data root was deleted")
        self.assert_config_intact(self.sentinel)


# ---------------------------------------------------------------------------
# Confirmed defects: autostart intent across interrupted transitions.
# Order-agnostic: crash at the durable commit boundary; contract concerns
# what survives afterwards, never WHEN the file was written.
# ---------------------------------------------------------------------------


class TestAutostartIntent(AdversarialHarness):
    """The user's autostart decision must survive crashes and the
    installer must never leave its own tagged autostart file behind in
    an unmanifested state. Tests crash at save_manifest entry — the one
    boundary every implementation must have — so a fix is free to
    reorder pre-commit side effects (e.g. defer autostart writes past
    the commit) and pass cleanly instead of breaking the harness."""

    def setUp(self):
        super().setUp()
        self.autostart = os.path.join(self.config_home, "autostart")
        self.our_autostart = os.path.join(self.autostart, "quickshell-kde.desktop")
        os.makedirs(self.autostart, exist_ok=True)
        self.foreign = os.path.join(self.autostart, "plasma-powerdevil.desktop")
        with open(self.foreign, "w") as fh:
            fh.write("[Desktop Entry]\nName=powerdevil\n")
        self.sentinel = self.write_config_sentinel()

    def _tagged_autostart_present(self):
        if not os.path.isfile(self.our_autostart):
            return False
        with open(self.our_autostart, errors="replace") as fh:
            return "arena-installer" in fh.read()

    def test_interrupted_install_leaves_no_tagged_autostart(self):
        """DEFECT TEST (expected FAIL on 763c62e, audit B13/B14).

        install --enable-autostart SIGKILLed at the durable commit
        entry point. Afterwards: uninstall must leave NO installer-
        tagged autostart file (whether the implementation wrote it
        pre-commit — then must reclaim the orphan — or defers it past
        commit — then none exists). Foreign entries and config intact."""
        self.crash("before-manifest-save", "install", self.source,
                   "--version", "v1", "--enable-autostart")
        proc = self.run_installer("uninstall")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse(
            self._tagged_autostart_present(),
            "installer-tagged autostart entry survived uninstall after an "
            "interrupted (never-committed) install",
        )
        self.assertTrue(os.path.exists(self.foreign),
                        "foreign autostart entry was deleted")
        self.assert_config_intact(self.sentinel)

    def test_interrupted_update_leaves_no_tagged_autostart(self):
        """DEFECT TEST (expected FAIL on 763c62e): same durable-boundary
        window on the update path."""
        self.install(version="v1")
        replacement = self.make_source("genB")
        self.crash("before-manifest-save", "update", replacement,
                   "--version", "v2", "--enable-autostart")
        # Whatever the pre-commit ordering, the never-persisted
        # --enable-autostart request must not materialize as a durable
        # autostart entry once the user uninstalls.
        proc = self.run_installer("uninstall")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse(
            self._tagged_autostart_present(),
            "installer-tagged autostart entry survived uninstall after an "
            "interrupted (never-committed) update",
        )
        self.assertTrue(os.path.exists(self.foreign),
                        "foreign autostart entry was deleted")

    def test_interrupted_deactivate_converges_to_disabled(self):
        """DEFECT TEST (expected FAIL on 763c62e, review item: repair
        resurrecting disabled autostart).

        deactivate SIGKILLed at the durable commit entry point, then
        repair. The user's explicit disable must CONVERGE: after repair
        there must be no autostart entry the user did not ask for.
        Today repair rewrites the file because the un-persisted manifest
        still claims autostart, silently reverting the user's action."""
        self.install(version="v1", extra=("--enable-autostart",))
        self.assertTrue(os.path.isfile(self.our_autostart))
        self.crash("before-manifest-save", "deactivate")
        proc = self.run_installer("repair")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse(
            os.path.exists(self.our_autostart),
            "repair resurrected the autostart entry the user had just "
            "disabled (interrupted deactivate reverted user intent)",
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
# Confirmed defect: launcher 'kill' subcommand is a global kill.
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
# Confirmed defect: doctor overclaims bridge health.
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
        """Gated (QS_KDE_OFFSCREEN_TESTS=1, maintainer authorization
        required): real build from source must pass the documented
        offscreen Loader check, and an unrelated ELF in plugin position
        must NOT report READY. This is the loadability proof doctor
        defers to; the static suite above pins that doctor says so."""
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
