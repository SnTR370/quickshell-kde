"""AB-003 behavioral regressions for Arena installer crash recovery.

Every test uses the existing disposable HOME/XDG harness and owned child
processes. No real installation, autostart change, or process termination is
performed.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import unittest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS_DIR)

from test_arena_adversarial import (  # noqa: E402
    INSTALLER,
    AdversarialHarness,
    REPO_ROOT,
)

JOURNAL_NAME = ".transaction.json"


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
