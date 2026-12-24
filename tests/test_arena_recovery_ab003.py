"""AB-003 behavioral regressions for Arena installer crash recovery.

Every test uses the existing disposable HOME/XDG harness and owned child
processes. No real installation, autostart change, or process termination is
performed.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import unittest
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS_DIR)

from test_arena_adversarial import (  # noqa: E402
    INSTALLER,
    AdversarialHarness,
    REPO_ROOT,
)

JOURNAL_NAME = ".transaction.json"


def load_installer_module():
    """Load the installer module in-process for controlled error injection.

    Used only with disposable fixtures; never touches a real installation."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "arena_installer_ab003_remediation", INSTALLER
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _completed_install_journal(txid, version, backup, *, had_target, op="install"):
    """A schema-valid journal dict for adversarial fixture construction."""
    return {
        "schema": 1,
        "app": "quickshell-kde",
        "txid": txid,
        "op": op,
        "version": version,
        "previous_current": version,
        "had_target": had_target,
        "backup": backup,
        "launcher_was_owned": True,
        "autostart_was_owned": False,
    }


class TestPackagingBoundaryAB003(AdversarialHarness):
    def test_real_checkout_payload_excludes_dev_assets_and_keeps_bridge(self):
        proc = self.run_installer(
            "install", REPO_ROOT, "--version", "ab003-payload"
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        release = self.release("ab003-payload")

        top = set(os.listdir(release))
        self.assertTrue(
            {
                "LICENSE",
                "components",
                "config",
                "modules",
                "release.json",
                "services",
                "shell.qml",
                "themes",
            }.issubset(top)
        )
        forbidden_top = {
            ".git",
            ".rig",
            "docs",
            "installer",
            "tests",
            "tools",
            "AGENTS.md",
            "CLAUDE.md",
            "DEVELOPMENT.md",
            "README.md",
            "install.sh",
        }
        self.assertFalse(forbidden_top & top)

        rels = []
        for root, _dirs, names in os.walk(release):
            for name in names:
                rel = os.path.relpath(os.path.join(root, name), release)
                rels.append(rel)
                base = os.path.basename(rel)
                parts = rel.split(os.sep)
                self.assertNotIn("__pycache__", parts, rel)
                self.assertFalse(rel.endswith((".md", ".pyc", ".pyo")), rel)
                self.assertNotEqual(base, ".gitignore", rel)
                self.assertFalse(
                    base.startswith("test_") and base.endswith(".py"), rel
                )
                self.assertFalse(
                    base.startswith("tst_") and base.endswith(".qml"), rel
                )

        required_runtime = {
            "services/kwin/bridge/BridgeHost.qml",
            "services/kwin/bridge/CMakeLists.txt",
            "services/kwin/bridge/kwinbridge.cpp",
            "services/kwin/bridge/kwinbridge.h",
            "services/kwin/bridge/kwineventbridge.qmltypes",
            "services/kwin/bridge/qmldir",
            "services/kwin/scripts/kwin-event-bridge.js",
            "services/applications/scan_apps.py",
            "services/brightness/discover_displays.py",
            "modules/controlcenter/qmldir",
            "components/qmldir",
        }
        for rel in required_runtime:
            self.assertIn(rel, rels, f"required runtime asset missing: {rel}")

        for rel in (
            "tests/test_arena_installer.py",
            "docs/ARCHITECTURE.md",
            "installer/arena_installer.py",
            "modules/controlcenter/test_controlcenter.py",
            "modules/controlcenter/tst_controlcenter.qml",
        ):
            self.assertTrue(
                os.path.isfile(os.path.join(REPO_ROOT, rel)),
                f"source fixture unexpectedly absent: {rel}",
            )
            self.assertFalse(
                os.path.exists(os.path.join(release, rel)),
                f"development asset leaked into payload: {rel}",
            )


class TestTransactionRecoveryAB003(AdversarialHarness):
    def setUp(self):
        super().setUp()
        self.sentinel = self.write_config_sentinel()
        self.install(version="v1", source=self.make_source("committed-gen"))
        self.committed_hash = self.tree_hash(self.release("v1"))

    def test_precommit_recovery_is_idempotent_at_every_boundary(self):
        for killpoint in (
            "before-staging-rename",
            "after-trash-move",
            "after-symlink-swap",
            "before-manifest-save",
        ):
            with self.subTest(killpoint=killpoint):
                replacement = self.make_source(f"uncommitted-{killpoint}")
                self.crash(
                    killpoint, "install", replacement, "--version", "v1"
                )
                first = self.run_installer("repair")
                self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
                identity = self.committed_identity()
                self.assertEqual(identity["hash"], self.committed_hash)
                self.assertEqual(identity["marker_version"], "v1")
                self.assertEqual(self.trash_entries_with_valid_marker("v1"), [])
                self.assertFalse(
                    os.path.exists(os.path.join(self.data_root, JOURNAL_NAME))
                )
                self.assert_config_intact(self.sentinel)

                second = self.run_installer("repair")
                self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
                self.assertIn("already consistent", second.stdout)
                self.assertEqual(
                    self.committed_identity()["hash"], self.committed_hash
                )

    def test_committed_recovery_warns_then_converges_idempotently(self):
        replacement = self.make_source("committed-replacement")
        self.crash(
            "after-manifest-persist", "install", replacement, "--version", "v1"
        )
        committed_hash = self.tree_hash(self.release("v1"))
        self.assertNotEqual(committed_hash, self.committed_hash)

        doctor = self.run_installer("doctor")
        output = (doctor.stdout + doctor.stderr).lower()
        self.assertIn("cleanup is incomplete", output)
        self.assertNotIn("all checks passed", output)

        first = self.run_installer("repair")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        identity = self.committed_identity()
        self.assertEqual(identity["hash"], committed_hash)
        self.assertEqual(self.trash_entries_with_valid_marker("v1"), [])
        self.assertFalse(
            os.path.exists(os.path.join(self.data_root, JOURNAL_NAME))
        )

        second = self.run_installer("repair")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("already consistent", second.stdout)
        self.assertEqual(self.committed_identity()["hash"], committed_hash)

    def test_uninstall_after_trash_move_reclaims_all_installer_state(self):
        replacement = self.make_source("uncommitted-replacement")
        self.crash(
            "after-trash-move", "install", replacement, "--version", "v1"
        )
        self.assertFalse(os.path.isdir(self.release("v1")))
        self.assertEqual(len(self.trash_entries_with_valid_marker("v1")), 1)

        proc = self.run_installer("uninstall")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse(os.path.exists(self.release("v1")))
        self.assertEqual(self.trash_entries_with_valid_marker("v1"), [])
        self.assertFalse(os.path.exists(os.path.join(self.data_root, "current")))
        self.assertFalse(
            os.path.exists(os.path.join(self.data_root, "manifest.json"))
        )
        self.assertFalse(os.path.exists(self.launcher_path))
        self.assert_config_intact(self.sentinel)

    def test_install_reconciles_pending_transaction_before_new_journal(self):
        """A fresh install/update must converge a prior interrupted
        transaction instead of overwriting its journal: the committed
        generation identity and .trash ownership must survive the next
        command."""
        replacement = self.make_source("uncommitted-v1-reinstall")
        self.crash(
            "before-manifest-save", "install", replacement, "--version", "v1"
        )
        journal_file = os.path.join(self.data_root, JOURNAL_NAME)
        self.assertTrue(os.path.exists(journal_file))
        # Precondition: the uncommitted replacement is live on disk while the
        # committed generation is parked in .trash.
        self.assertNotEqual(
            self.tree_hash(self.release("v1")), self.committed_hash
        )
        self.assertEqual(len(self.trash_entries_with_valid_marker("v1")), 1)

        proc = self.run_installer(
            "install", self.make_source("v2-after-crash"), "--version", "v2"
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("recovered interrupted transaction", proc.stdout)
        self.assertEqual(self.manifest()["current"], "v2")
        # The previously committed v1 generation was restored, not left as the
        # uncommitted replacement, and its .trash copy was reclaimed.
        self.assertEqual(self.tree_hash(self.release("v1")), self.committed_hash)
        self.assertEqual(self.marker_version(self.release("v1")), "v1")
        self.assertEqual(self.trash_entries_with_valid_marker("v1"), [])
        self.assertFalse(os.path.exists(journal_file))
        self.assert_config_intact(self.sentinel)

    def test_deactivate_reconciles_pending_transaction_before_mutating(self):
        replacement = self.make_source("uncommitted-v1-reinstall")
        self.crash(
            "before-manifest-save", "install", replacement, "--version", "v1"
        )
        self.assertNotEqual(
            self.tree_hash(self.release("v1")), self.committed_hash
        )
        self.assertEqual(len(self.trash_entries_with_valid_marker("v1")), 1)

        proc = self.run_installer("deactivate")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("recovered interrupted transaction", proc.stdout)
        self.assertEqual(self.tree_hash(self.release("v1")), self.committed_hash)
        self.assertEqual(self.trash_entries_with_valid_marker("v1"), [])
        self.assertTrue(self.manifest()["deactivated"])
        self.assertFalse(
            os.path.exists(os.path.join(self.data_root, JOURNAL_NAME))
        )
        self.assert_config_intact(self.sentinel)

    def test_rollback_reconciles_pending_transaction_before_mutating(self):
        self.install(version="v2", source=self.make_source("committed-v2"))
        v2_hash = self.tree_hash(self.release("v2"))
        replacement = self.make_source("uncommitted-v2-reinstall")
        self.crash(
            "before-manifest-save", "install", replacement, "--version", "v2"
        )
        self.assertNotEqual(self.tree_hash(self.release("v2")), v2_hash)
        self.assertEqual(len(self.trash_entries_with_valid_marker("v2")), 1)

        proc = self.run_installer("rollback")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("recovered interrupted transaction", proc.stdout)
        self.assertEqual(self.manifest()["current"], "v1")
        self.assertEqual(self.tree_hash(self.release("v2")), v2_hash)
        self.assertEqual(self.trash_entries_with_valid_marker("v2"), [])
        self.assert_config_intact(self.sentinel)

    def test_repair_rejects_forged_journal_backup_outside_trash(self):
        outside = os.path.join(self._tmp_parent, "user-backup-dir")
        shutil.copytree(self.release("v1"), outside)
        precious = os.path.join(outside, "precious-user-file.txt")
        with open(precious, "w") as fh:
            fh.write("keep me")

        journal = {
            "schema": 1,
            "app": "quickshell-kde",
            "txid": "forged-transaction",
            "op": "install",
            "version": "v1",
            "had_target": True,
            "backup": outside,
            "launcher_was_owned": True,
            "autostart_was_owned": False,
        }
        journal_path = os.path.join(self.data_root, JOURNAL_NAME)
        with open(journal_path, "w") as fh:
            json.dump(journal, fh)

        proc = self.run_installer("repair")
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("refusing to restore backup outside", proc.stdout)
        self.assertEqual(self.committed_identity()["hash"], self.committed_hash)
        self.assertTrue(os.path.isfile(precious))
        self.assertTrue(os.path.isfile(journal_path))


class TestAutostartRecoveryAB003(AdversarialHarness):
    def setUp(self):
        super().setUp()
        self.autostart_dir = os.path.join(self.config_home, "autostart")
        self.our_autostart = os.path.join(
            self.autostart_dir, "quickshell-kde.desktop"
        )
        self.foreign_autostart = os.path.join(
            self.autostart_dir, "plasma-powerdevil.desktop"
        )
        os.makedirs(self.autostart_dir, exist_ok=True)
        with open(self.foreign_autostart, "w") as fh:
            fh.write("[Desktop Entry]\nName=powerdevil\n")
        self.sentinel = self.write_config_sentinel()

    def _tagged_autostart_present(self):
        if not os.path.isfile(self.our_autostart):
            return False
        with open(self.our_autostart, errors="replace") as fh:
            return "arena-installer" in fh.read()

    def test_doctor_flags_interrupted_first_install_without_manifest(self):
        self.crash(
            "before-manifest-save",
            "install",
            self.source,
            "--version",
            "v1",
            "--enable-autostart",
        )
        self.assertFalse(
            os.path.exists(os.path.join(self.data_root, "manifest.json"))
        )
        self.assertFalse(self._tagged_autostart_present())

        doctor = self.run_installer("doctor")
        output = (doctor.stdout + doctor.stderr).lower()
        self.assertNotEqual(doctor.returncode, 0, doctor.stdout)
        self.assertIn("interrupted", output)
        self.assertIn("no committed manifest", output)

        proc = self.run_installer("uninstall")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse(os.path.exists(self.data_root))
        self.assertFalse(self._tagged_autostart_present())
        self.assertTrue(os.path.isfile(self.foreign_autostart))
        self.assert_config_intact(self.sentinel)

    def test_interrupted_update_preserves_committed_autostart_intent(self):
        self.install(version="v1", extra=("--enable-autostart",))
        self.assertTrue(self._tagged_autostart_present())
        replacement = self.make_source("v2-uncommitted")
        self.crash(
            "before-manifest-save",
            "update",
            replacement,
            "--version",
            "v2",
            "--enable-autostart",
        )
        self.assertTrue(self._tagged_autostart_present())

        first = self.run_installer("repair")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertEqual(self.manifest()["current"], "v1")
        self.assertFalse(os.path.exists(self.release("v2")))
        self.assertTrue(self._tagged_autostart_present())

        second = self.run_installer("repair")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("already consistent", second.stdout)
        self.assertTrue(self._tagged_autostart_present())
        self.assertTrue(os.path.isfile(self.foreign_autostart))
        self.assert_config_intact(self.sentinel)

    def test_interrupted_deactivate_repair_is_idempotent(self):
        self.install(version="v1", extra=("--enable-autostart",))
        self.assertTrue(self._tagged_autostart_present())
        self.crash("before-manifest-save", "deactivate")
        self.assertFalse(self._tagged_autostart_present())

        first = self.run_installer("repair")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertFalse(self._tagged_autostart_present())
        manifest = self.manifest()
        self.assertFalse(manifest["autostart"])
        self.assertTrue(manifest["autostart_preferred"])
        self.assertTrue(manifest["deactivated"])

        second = self.run_installer("repair")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("already consistent", second.stdout)
        self.assertFalse(self._tagged_autostart_present())
        self.assertTrue(os.path.isfile(self.foreign_autostart))
        self.assert_config_intact(self.sentinel)


    def test_committed_deferred_autostart_materialized_by_mutating_command(self):
        # Committed install that requested autostart, killed right after the
        # manifest commit and before the deferred autostart write.
        self.crash(
            "after-manifest-persist",
            "install",
            self.source,
            "--version",
            "v1",
            "--enable-autostart",
        )
        self.assertTrue(
            os.path.exists(os.path.join(self.data_root, "manifest.json"))
        )
        self.assertTrue(self.manifest()["autostart"])
        self.assertFalse(self._tagged_autostart_present())
        journal_file = os.path.join(self.data_root, JOURNAL_NAME)
        self.assertTrue(os.path.exists(journal_file))

        # Recovery driven by a subsequent MUTATING command (not just repair).
        proc = self.run_installer("activate")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(
            self._tagged_autostart_present(),
            "committed autostart intent was never materialized",
        )
        self.assertFalse(os.path.exists(journal_file))
        self.assertTrue(os.path.isfile(self.foreign_autostart))
        self.assert_config_intact(self.sentinel)

    def test_repair_materializes_committed_deferred_autostart(self):
        self.crash(
            "after-manifest-persist",
            "install",
            self.source,
            "--version",
            "v1",
            "--enable-autostart",
        )
        self.assertFalse(self._tagged_autostart_present())
        journal_file = os.path.join(self.data_root, JOURNAL_NAME)

        first = self.run_installer("repair")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertTrue(self._tagged_autostart_present())
        self.assertFalse(os.path.exists(journal_file))

        second = self.run_installer("repair")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("already consistent", second.stdout)
        self.assertTrue(self._tagged_autostart_present())

    def test_committed_autostart_recovery_never_overwrites_foreign_entry(self):
        self.crash(
            "after-manifest-persist",
            "install",
            self.source,
            "--version",
            "v1",
            "--enable-autostart",
        )
        self.assertFalse(self._tagged_autostart_present())
        # Another application claims the autostart path after the crash.
        with open(self.our_autostart, "w") as fh:
            fh.write("[Desktop Entry]\nName=not-ours\n")
        journal_file = os.path.join(self.data_root, JOURNAL_NAME)

        proc = self.run_installer("repair")
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("refusing to overwrite", proc.stdout)
        with open(self.our_autostart) as fh:
            self.assertIn("not-ours", fh.read())
        self.assertTrue(os.path.exists(journal_file))

        proc = self.run_installer("activate")
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with open(self.our_autostart) as fh:
            self.assertIn("not-ours", fh.read())
        self.assertTrue(os.path.exists(journal_file))
        self.assertEqual(self.manifest()["current"], "v1")
        self.assertTrue(os.path.isfile(self.foreign_autostart))
        self.assert_config_intact(self.sentinel)

    def test_committed_deactivate_recovery_does_not_resurrect_autostart(self):
        self.install(version="v1", extra=("--enable-autostart",))
        self.assertTrue(self._tagged_autostart_present())
        self.crash("after-manifest-persist", "deactivate")
        # The deactivate commit removed the entry and persisted disabled intent.
        self.assertFalse(self._tagged_autostart_present())
        self.assertFalse(self.manifest()["autostart"])
        self.assertTrue(self.manifest()["deactivated"])
        journal_file = os.path.join(self.data_root, JOURNAL_NAME)
        self.assertTrue(os.path.exists(journal_file))

        proc = self.run_installer("repair")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse(
            self._tagged_autostart_present(),
            "committed deactivate recovery resurrected autostart",
        )
        self.assertFalse(self.manifest()["autostart"])
        self.assertFalse(os.path.exists(journal_file))
        self.assertTrue(os.path.isfile(self.foreign_autostart))
        self.assert_config_intact(self.sentinel)


class TestFailureConvergenceAB003(AdversarialHarness):
    """In-process failure unwind must not discard recovery evidence."""

    def setUp(self):
        super().setUp()
        self.sentinel = self.write_config_sentinel()
        self.install(version="v1")
        self.committed_hash = self.tree_hash(self.release("v1"))

    def load_module(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "arena_installer_ab003", INSTALLER
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_incomplete_rollback_retains_journal(self):
        mod = self.load_module()
        paths = mod.Paths(self.env())
        # A journal whose recorded backup escapes .trash cannot be safely
        # restored, so convergence fails and the journal must survive for
        # repair to retry instead of being cleared and losing evidence.
        outside = os.path.join(self._tmp_parent, "user-owned-backup")
        shutil.copytree(self.release("v1"), outside)
        journal = {
            "schema": 1,
            "app": "quickshell-kde",
            "txid": "uncommitted-incomplete-rollback",
            "op": "install",
            "version": "v1",
            "had_target": True,
            "backup": outside,
            "launcher_was_owned": True,
            "autostart_was_owned": False,
        }
        journal_file = os.path.join(self.data_root, JOURNAL_NAME)
        with open(journal_file, "w") as fh:
            json.dump(journal, fh)

        failures = mod._converge_failed_transaction(paths, journal)

        self.assertTrue(failures, "expected convergence to report failures")
        self.assertTrue(
            os.path.exists(journal_file),
            "journal was cleared even though the rollback did not converge",
        )
        self.assertEqual(self.committed_identity()["hash"], self.committed_hash)
        self.assert_config_intact(self.sentinel)


class TestJournalFailClosedAB003(AdversarialHarness):
    """R1: an absent journal is not the same as an invalid one. Malformed,
    unreadable, foreign or schema-invalid journals must fail closed: never
    be treated as absent, never be overwritten, and always be actionable via
    doctor/repair."""

    def setUp(self):
        super().setUp()
        self.sentinel = self.write_config_sentinel()
        self.install(version="v1")
        self.committed_hash = self.tree_hash(self.release("v1"))
        self.journal_file = os.path.join(self.data_root, JOURNAL_NAME)

    def _assert_state_and_journal_unchanged(self, raw: bytes):
        with open(self.journal_file, "rb") as fh:
            self.assertEqual(fh.read(), raw, "journal bytes were modified")
        self.assertEqual(self.manifest()["current"], "v1")
        self.assertEqual(self.committed_identity()["hash"], self.committed_hash)
        self.assert_config_intact(self.sentinel)

    def test_invalid_journals_fail_closed_everywhere(self):
        variants = {
            "malformed-json": "{ this is not json",
            "json-array": "[1, 2, 3]",
            "foreign-app": json.dumps({"app": "some-other-app"}),
            "bad-schema": json.dumps(
                _completed_install_journal(
                    "tx", "v1", None, had_target=False
                )
                | {"schema": 999}
            ),
            "missing-txid": json.dumps(
                {k: v for k, v in _completed_install_journal(
                    "tx", "v1", None, had_target=False
                ).items() if k != "txid"}
            ),
            "unknown-op": json.dumps(
                _completed_install_journal(
                    "tx", "v1", None, had_target=False, op="panic"
                )
            ),
            "non-bool-had-target": json.dumps(
                _completed_install_journal("tx", "v1", None, had_target=False)
                | {"had_target": "yes"}
            ),
        }
        for name, content in variants.items():
            with self.subTest(variant=name):
                with open(self.journal_file, "w", encoding="utf-8") as fh:
                    fh.write(content)
                raw = content.encode("utf-8")

                doctor = self.run_installer("doctor")
                self.assertNotEqual(
                    doctor.returncode, 0, doctor.stdout + doctor.stderr
                )
                self.assertIn(
                    "invalid transaction journal",
                    (doctor.stdout + doctor.stderr).lower(),
                )
                self._assert_state_and_journal_unchanged(raw)

                for command in ("repair", "uninstall", "deactivate"):
                    proc = self.run_installer(command)
                    self.assertNotEqual(
                        proc.returncode, 0, proc.stdout + proc.stderr
                    )
                    self.assertIn(
                        "invalid transaction journal",
                        (proc.stdout + proc.stderr).lower(),
                    )
                    self._assert_state_and_journal_unchanged(raw)

                # A mutating install must refuse rather than overwrite the
                # unresolved transaction evidence with a fresh journal.
                proc = self.run_installer(
                    "install", self.make_source("must-not-install"),
                    "--version", "v2",
                )
                self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertIn(
                    "invalid transaction journal",
                    (proc.stdout + proc.stderr).lower(),
                )
                self.assertFalse(os.path.exists(self.release("v2")))
                self._assert_state_and_journal_unchanged(raw)

    def test_symlinked_journal_is_rejected_and_left_untouched(self):
        target = os.path.join(self._tmp_parent, "journal-target.json")
        payload = json.dumps(
            _completed_install_journal("tx", "v1", None, had_target=False)
        )
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.symlink(target, self.journal_file)
        raw = payload.encode("utf-8")

        doctor = self.run_installer("doctor")
        self.assertNotEqual(doctor.returncode, 0, doctor.stdout)
        self.assertIn(
            "symlink", (doctor.stdout + doctor.stderr).lower()
        )

        proc = self.run_installer("repair")
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn(
            "invalid transaction journal",
            (proc.stdout + proc.stderr).lower(),
        )
        self.assertTrue(os.path.islink(self.journal_file))
        with open(target, "rb") as fh:
            self.assertEqual(fh.read(), raw)
        self.assertEqual(self.committed_identity()["hash"], self.committed_hash)
        self.assert_config_intact(self.sentinel)



class TestFirstInstallInvalidJournalAB003(AdversarialHarness):
    """R1 (first-install branch): an invalid journal must block debris
    cleanup rather than being treated as absent."""

    def setUp(self):
        super().setUp()
        self.sentinel = self.write_config_sentinel()

    def test_invalid_journal_blocks_first_install_debris_cleanup(self):
        # Crash a first install so there is no manifest, only debris + journal.
        self.crash(
            "before-manifest-save", "install", self.source, "--version", "v1"
        )
        self.assertFalse(
            os.path.exists(os.path.join(self.data_root, "manifest.json"))
        )
        journal_file = os.path.join(self.data_root, JOURNAL_NAME)
        with open(journal_file, "w", encoding="utf-8") as fh:
            fh.write("{ broken")
        raw = b"{ broken"

        for command in ("doctor", "repair", "uninstall"):
            proc = self.run_installer(command)
            self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn(
                "invalid transaction journal",
                (proc.stdout + proc.stderr).lower(),
            )
            self.assertTrue(
                os.path.isdir(self.release("v1")),
                "uncommitted debris was removed despite invalid journal",
            )
            with open(journal_file, "rb") as fh:
                self.assertEqual(fh.read(), raw)
            self.assert_config_intact(self.sentinel)


class TestVerifiedRecoveryConvergenceAB003(AdversarialHarness):
    """R2: recovery must verify the restored pointer and committed release
    before clearing the journal, and never report success while a required
    restoration or cleanup is unresolved."""

    def setUp(self):
        super().setUp()
        self.sentinel = self.write_config_sentinel()
        self.install(version="v1")
        self.committed_hash = self.tree_hash(self.release("v1"))
        self.journal_file = os.path.join(self.data_root, JOURNAL_NAME)

    def _crash_update_to_v2(self):
        replacement = self.make_source("uncommitted-v2")
        self.crash(
            "before-manifest-save", "update", replacement, "--version", "v2"
        )
        # Precondition: manifest records committed v1 while the live pointer
        # aims at the uncommitted v2.
        self.assertEqual(self.manifest()["current"], "v1")
        self.assertEqual(
            self.current_target(), os.path.join("releases", "v2")
        )
        self.assertTrue(os.path.exists(self.journal_file))

    def test_pointer_restore_failure_is_not_reported_as_success(self):
        self._crash_update_to_v2()
        mod = load_installer_module()
        paths = mod.Paths(self.env())
        real_replace = os.replace

        def boom(src, dst, *args, **kwargs):
            if os.path.abspath(str(dst)) == os.path.abspath(paths.current):
                raise PermissionError("injected os.replace failure")
            return real_replace(src, dst, *args, **kwargs)

        with mock.patch("os.replace", side_effect=boom):
            failures = mod.reconcile_pending_transaction(paths)

        self.assertTrue(failures, "recovery reported a false success")
        self.assertTrue(
            any("current" in failure for failure in failures), failures
        )
        # Required restoration is unresolved: journal evidence must survive
        # and the committed generation must remain intact.
        self.assertTrue(os.path.exists(self.journal_file))
        self.assertEqual(self.tree_hash(self.release("v1")), self.committed_hash)
        self.assert_config_intact(self.sentinel)
        # The live pointer must never be left dangling.
        current = os.path.join(self.data_root, "current")
        if os.path.islink(current):
            self.assertTrue(
                os.path.isdir(current),
                "current symlink left dangling after failed restore",
            )

        # A retry with no injected failure must converge and clear the journal.
        failures = mod.reconcile_pending_transaction(paths)
        self.assertEqual(failures, [])
        self.assertFalse(os.path.exists(self.journal_file))
        self.assertEqual(
            self.current_target(), os.path.join("releases", "v1")
        )
        self.assertFalse(os.path.exists(self.release("v2")))
        self.assertEqual(self.tree_hash(self.release("v1")), self.committed_hash)

    def test_clear_journal_failure_is_reported_and_journal_kept(self):
        self._crash_update_to_v2()
        mod = load_installer_module()
        paths = mod.Paths(self.env())
        real_unlink = os.unlink

        def unlink_or_fail(path, *args, **kwargs):
            if os.path.abspath(str(path)) == os.path.abspath(self.journal_file):
                raise PermissionError("injected os.unlink failure")
            return real_unlink(path, *args, **kwargs)

        with mock.patch("os.unlink", side_effect=unlink_or_fail):
            failures = mod.reconcile_pending_transaction(paths)

        self.assertTrue(failures, "clear_journal failure was swallowed")
        self.assertTrue(any("journal" in f for f in failures), failures)
        self.assertTrue(os.path.exists(self.journal_file))
        self.assertEqual(
            self.current_target(), os.path.join("releases", "v1")
        )
        self.assertEqual(self.tree_hash(self.release("v1")), self.committed_hash)
        self.assert_config_intact(self.sentinel)

        failures = mod.reconcile_pending_transaction(paths)
        self.assertEqual(failures, [])
        self.assertFalse(os.path.exists(self.journal_file))

    def test_repair_stops_unrelated_mutations_after_recovery_failure(self):
        self._crash_update_to_v2()
        # Remove the launcher so a repair that continued past a blocking
        # recovery failure would visibly rewrite it.
        os.unlink(self.launcher_path)
        self.assertFalse(os.path.exists(self.launcher_path))

        mod = load_installer_module()
        paths = mod.Paths(self.env())
        real_replace = os.replace

        def boom(src, dst, *args, **kwargs):
            if os.path.abspath(str(dst)) == os.path.abspath(paths.current):
                raise PermissionError("injected os.replace failure")
            return real_replace(src, dst, *args, **kwargs)

        with mock.patch("os.replace", side_effect=boom):
            rc = mod.cmd_repair(argparse.Namespace(dry_run=False), paths)

        self.assertEqual(rc, mod.EXIT_ERROR)
        self.assertFalse(
            os.path.exists(self.launcher_path),
            "repair continued unrelated mutations after a blocking recovery "
            "failure",
        )
        self.assertTrue(os.path.exists(self.journal_file))
        self.assertEqual(self.tree_hash(self.release("v1")), self.committed_hash)
        self.assert_config_intact(self.sentinel)


class TestTrashContainmentAB003(AdversarialHarness):
    """R3: backup/deletion targets must be validated for real containment
    (no symlink traversal through an intermediate component), for both
    pre-commit restore and post-commit reclaim, plus reclaim_trash()."""

    def setUp(self):
        super().setUp()
        self.sentinel = self.write_config_sentinel()
        self.install(version="v1")
        self.committed_hash = self.tree_hash(self.release("v1"))
        self.journal_file = os.path.join(self.data_root, JOURNAL_NAME)
        self.trash = os.path.join(self.data_root, ".trash")
        os.makedirs(self.trash, exist_ok=True)
        # Marker-valid release parked OUTSIDE the managed trash directory,
        # still inside the disposable test root.
        self.outside = os.path.join(self._tmp_parent, "external-release-root")
        self.external_release = os.path.join(self.outside, "v1")
        shutil.copytree(self.release("v1"), self.external_release)
        self.redirect = os.path.join(self.trash, "redirect")
        os.symlink(self.outside, self.redirect)

    def _external_intact(self):
        return os.path.isdir(self.external_release) and os.path.isfile(
            os.path.join(self.external_release, "shell.qml")
        )

    def test_precommit_restore_rejects_symlinked_trash_traversal(self):
        backup = os.path.join(self.redirect, "v1")
        journal = _completed_install_journal(
            "forged-symlink-escape", "v1", backup, had_target=True, op="update"
        )
        with open(self.journal_file, "w", encoding="utf-8") as fh:
            json.dump(journal, fh)

        proc = self.run_installer("repair")
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("refusing to restore backup outside", proc.stdout)
        self.assertTrue(self._external_intact())
        self.assertEqual(self.tree_hash(self.release("v1")), self.committed_hash)
        self.assertTrue(os.path.lexists(backup))
        self.assertTrue(os.path.exists(self.journal_file))
        self.assert_config_intact(self.sentinel)

    def test_committed_reclaim_rejects_symlinked_trash_traversal(self):
        backup = os.path.join(self.redirect, "v1")
        txid = self.manifest()["transaction"]
        journal = _completed_install_journal(
            txid, "v1", backup, had_target=True, op="install"
        )
        with open(self.journal_file, "w", encoding="utf-8") as fh:
            json.dump(journal, fh)

        proc = self.run_installer("repair")
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("refusing to reclaim backup outside", proc.stdout)
        self.assertTrue(self._external_intact())
        self.assertEqual(self.tree_hash(self.release("v1")), self.committed_hash)
        self.assertTrue(os.path.lexists(backup))
        self.assertTrue(os.path.exists(self.journal_file))
        self.assert_config_intact(self.sentinel)

    def test_reclaim_trash_is_marker_scoped_and_skips_symlinks(self):
        owned = os.path.join(self.trash, "v1-owned")
        shutil.copytree(self.release("v1"), owned)
        foreign = os.path.join(self.trash, "foreign-dir")
        os.makedirs(foreign)
        with open(os.path.join(foreign, "user.txt"), "w") as fh:
            fh.write("keep me")
        link_target = os.path.join(self._tmp_parent, "symlink-target")
        os.makedirs(link_target)
        link = os.path.join(self.trash, "link-entry")
        os.symlink(link_target, link)

        mod = load_installer_module()
        paths = mod.Paths(self.env())
        removed, failures = mod.reclaim_trash(paths)

        self.assertIn(owned, removed)
        self.assertFalse(os.path.exists(owned))
        self.assertTrue(os.path.isdir(foreign))
        self.assertTrue(os.path.isfile(os.path.join(foreign, "user.txt")))
        self.assertTrue(os.path.islink(link))
        self.assertTrue(os.path.isdir(link_target))
        self.assertTrue(self._external_intact())
        self.assertEqual(failures, [])

        # safe_rmtree must likewise refuse the symlink-traversal target.
        with self.assertRaises(mod.SafetyError):
            mod.safe_rmtree(
                os.path.join(self.redirect, "v1"), self.trash, "v1"
            )
        self.assertTrue(self._external_intact())

    def test_reclaim_trash_refuses_symlinked_trash_root(self):
        mod = load_installer_module()
        paths = mod.Paths(self.env())
        shutil.rmtree(self.trash)
        os.symlink(self.outside, self.trash)
        removed, failures = mod.reclaim_trash(paths)
        self.assertEqual(removed, [])
        self.assertTrue(failures)
        self.assertTrue(self._external_intact())


class TestLockRaceAB003(AdversarialHarness):
    """A concurrent installation that commits between the pre-lock
    observation and lock acquisition must not let a stale first-install
    recovery delete the freshly committed installation."""

    def setUp(self):
        super().setUp()
        self.sentinel = self.write_config_sentinel()

    def _crashed_first_install(self):
        self.crash(
            "before-manifest-save", "install", self.source, "--version", "v1"
        )
        self.assertFalse(
            os.path.exists(os.path.join(self.data_root, "manifest.json"))
        )
        self.assertTrue(
            os.path.exists(os.path.join(self.data_root, JOURNAL_NAME))
        )

    def _racing_lock_class(self, mod, race_source, fired):
        real_lock = mod.InstallerLock
        harness = self

        class RacingLock:
            def __init__(self, paths, create=True):
                self._real = real_lock(paths, create=create)
                self._paths = paths

            def __enter__(self):
                if not fired["done"]:
                    fired["done"] = True
                    # A concurrent install commits BEFORE we take the lock.
                    proc = harness.run_installer(
                        "install", race_source, "--version", "v1"
                    )
                    harness.assertEqual(
                        proc.returncode, 0, proc.stdout + proc.stderr
                    )
                return self._real.__enter__()

            def __exit__(self, *exc):
                return self._real.__exit__(*exc)

        return RacingLock

    def test_repair_revalidates_manifest_under_lock(self):
        self._crashed_first_install()
        race_source = self.make_source("race-commit")
        mod = load_installer_module()
        paths = mod.Paths(self.env())
        fired = {"done": False}
        racing = self._racing_lock_class(mod, race_source, fired)

        with mock.patch.object(mod, "InstallerLock", racing):
            rc = mod.cmd_repair(argparse.Namespace(dry_run=False), paths)

        self.assertTrue(fired["done"], "mocked race never triggered")
        self.assertEqual(rc, mod.EXIT_OK)
        self.assertTrue(
            os.path.exists(os.path.join(self.data_root, "manifest.json")),
            "committed manifest disappeared under stale first-install recovery",
        )
        self.assertEqual(self.manifest()["current"], "v1")
        self.assertTrue(
            os.path.isdir(self.release("v1")),
            "freshly committed release was deleted by stale recovery",
        )
        with open(os.path.join(self.release("v1"), "shell.qml")) as fh:
            self.assertIn("race-commit", fh.read())
        self.assertTrue(os.path.isfile(self.launcher_path))
        self.assert_config_intact(self.sentinel)

    def test_uninstall_revalidates_manifest_under_lock(self):
        self._crashed_first_install()
        race_source = self.make_source("race-commit")
        mod = load_installer_module()
        paths = mod.Paths(self.env())
        fired = {"done": False}
        racing = self._racing_lock_class(mod, race_source, fired)

        with mock.patch.object(mod, "InstallerLock", racing):
            rc = mod.cmd_uninstall(argparse.Namespace(dry_run=False), paths)

        self.assertTrue(fired["done"], "mocked race never triggered")
        self.assertEqual(rc, mod.EXIT_OK)
        # The command ran against the revalidated (now committed) state, so it
        # completed a full uninstall rather than acting on the stale
        # first-install debris snapshot.
        self.assertFalse(
            os.path.exists(os.path.join(self.data_root, "manifest.json"))
        )
        self.assertFalse(os.path.exists(self.release("v1")))
        self.assertFalse(os.path.exists(self.launcher_path))
        self.assert_config_intact(self.sentinel)


if __name__ == "__main__":
    unittest.main(verbosity=2)
