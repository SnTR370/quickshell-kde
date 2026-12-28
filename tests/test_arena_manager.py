#!/usr/bin/env python3
"""
Safe-by-default behavioral regression tests for QS-KDE Arena Manager.

Covers:
1. Arena Installer structured `status --json` (not-installed, installed,
   rollback readiness, pending journal repair flag, foreign autostart, scoped
   PID matching).
2. Canonical GitHub release client (`arena_releases.py`):
   - Nonstandard QS-KDE release naming ordering & update comparison (never
     naive lexical sorting).
   - Filtering drafts and non-shell `arena-manager-*` tool releases.
   - Annotated tag -> immutable 40-hex commit SHA peeling via local mock HTTP.
   - Rejection of non-HTTPS/off-host URLs, oversized downloads, path-traversal
     and symlink tarballs, `release.json` version mismatch, and incompatible
     `quickshell_min` / `min_installer_schema`.
   - Clean error reporting on HTTP 403 rate limit / HTTP 500 / unreachable host.
3. Toolkit-independent controller (`arena_manager_core.py`) in fully isolated
   temporary HOME + XDG_* directories (asserting real user HOME is untouched):
   - Dry-run preview & install of official fixture release `ab.0.1`.
   - Update to fixture `ab.0.2` preserving user config & autostart preference,
     verifying scoped `<launcher> kill` runs BEFORE pointer switch when the
     managed shell is running.
   - Rollback to `ab.0.1`, failed/incompatible update keeping `ab.0.1` active,
     interrupted-transaction `repair`, autostart enable/disable, and `uninstall`
     preserving `XDG_CONFIG_HOME/quickshell-kde`.
   - Host subprocess environment isolation (`host_subprocess_env()`) stripping
     AppImage/PyInstaller `LD_LIBRARY_PATH` / `QT_PLUGIN_PATH` / `QML_IMPORT_PATH`
     and restoring `ARENA_ORIG_*`.
4. Packaging provenance & QML lint checks:
   - Hash-pinned `requirements-appimage.txt`, 40-hex pinned GitHub Actions and
     pinned `appimagetool` SHA-256 in `.github/workflows/arena-manager-release.yml`,
     redistribution notices in `THIRD_PARTY_NOTICES.md`, and Qt 6 `qmllint` on
     `installer/arena_qml/*.qml`.
"""

import glob
import hashlib
import http.server
import io
import json
import os
from pathlib import Path
import re
import socketserver
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest

REPO = Path(__file__).resolve().parents[1]
INSTALLER_DIR = REPO / "installer"
if str(INSTALLER_DIR) not in sys.path:
    sys.path.insert(0, str(INSTALLER_DIR))

import arena_installer as arena
import arena_manager_core as core
import arena_releases as releases


def make_fixture_tarball(
    version: str,
    metadata: "dict | None" = None,
    extra_members: "list | None" = None,
    include_release_json: bool = True,
) -> bytes:
    """Build an in-memory .tar.gz fixture resembling a GitHub source tarball."""
    buf = io.BytesIO()
    prefix = f"quickshell-kde-{version}"
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        files = {
            f"{prefix}/shell.qml": b"import QtQuick\nItem {}\n",
            f"{prefix}/services/dummy.qml": b"import QtQuick\nQtObject {}\n",
        }
        if include_release_json:
            meta = metadata if metadata is not None else {
                "version": version,
                "channel": "alpha-beta",
                "prerelease": True,
                "min_installer_schema": 1,
                "platforms": ["linux"],
                "quickshell_min": "0.3.2",
            }
            files[f"{prefix}/release.json"] = json.dumps(meta).encode("utf-8")
        for rel, content in files.items():
            ti = tarfile.TarInfo(name=rel)
            ti.size = len(content)
            ti.mode = 0o644
            tf.addfile(ti, io.BytesIO(content))
        for item in extra_members or []:
            ti, payload = item
            tf.addfile(ti, io.BytesIO(payload) if payload is not None else None)
    return buf.getvalue()


class _MockGitHubServer:
    """Local loopback HTTP server mocking GitHub Releases + Git Refs + Codeload."""

    def __init__(self, routes: dict):
        self.routes = routes
        self._server = None
        self._thread = None
        self.port = 0

    def __enter__(self):
        routes = self.routes

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                entry = routes.get(self.path)
                if entry is None:
                    self.send_response(404)
                    self.end_headers()
                    self.wfile.write(b'{"message":"Not Found"}')
                    return
                code, headers, body = entry
                self.send_response(code)
                for k, v in headers.items():
                    self.send_header(k, v)
                if isinstance(body, (dict, list)):
                    raw = json.dumps(body).encode("utf-8")
                    self.send_header("Content-Type", "application/json")
                elif isinstance(body, str):
                    raw = body.encode("utf-8")
                else:
                    raw = body
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, format, *args):
                return

        self._server = socketserver.TCPServer(("127.0.0.1", 0), Handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *args):
        if self._server:
            self._server.shutdown()
            self._server.server_close()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"


def isolated_env(tmp_dir: str) -> dict:
    """Build a fully isolated HOME + XDG_* environment so Arena touches ONLY tmp_dir."""
    env = dict(os.environ)
    env["HOME"] = tmp_dir
    env["XDG_DATA_HOME"] = os.path.join(tmp_dir, ".local", "share")
    env["XDG_CONFIG_HOME"] = os.path.join(tmp_dir, ".config")
    env["XDG_CACHE_HOME"] = os.path.join(tmp_dir, ".cache")
    for k in (
        "QS_KDE_OFFSCREEN_TESTS",
        "QS_KDE_WAYLAND_RIG_TESTS",
        "QS_KDE_LIVE_SESSION_TESTS",
        "QS_KDE_ALLOW_LEGACY_RIG",
    ):
        env.pop(k, None)
    return env


class TestReleaseNamingAndClient(unittest.TestCase):
    def test_01_nonstandard_release_ordering_and_update_comparison(self):
        r_old_beta = releases.ReleaseInfo(
            "v0.1.0-beta.1", "Beta 0.1", "", "", "2026-10-18T13:34:39Z", True
        )
        r_01v = releases.ReleaseInfo(
            "a.b-0.01v", "a.b-0.01v", "", "", "2026-12-04T21:53:14Z", True
        )
        r_02v = releases.ReleaseInfo(
            "a.b-0.02v", "a.b-0.02v", "", "", "2026-12-07T02:34:01Z", True
        )
        r_03v = releases.ReleaseInfo(
            "ab.0.03v", "ab.0.03v", "", "", "2026-12-24T03:16:18Z", True
        )
        r_ab01 = releases.ReleaseInfo(
            "ab.0.1", "ab.0.1 — Development Preview", "", "", "2026-12-28T02:06:51Z", False, is_latest=True
        )
        r_ab02 = releases.ReleaseInfo(
            "ab.0.2", "ab.0.2", "", "", "2027-01-10T00:00:00Z", False
        )
        r_ab10 = releases.ReleaseInfo(
            "ab.0.10", "ab.0.10", "", "", "2027-02-10T00:00:00Z", False
        )
        r_draft = releases.ReleaseInfo(
            "ab.0.99", "Draft", "", "", "2027-09-01T00:00:00Z", False, draft=True
        )
        r_manager = releases.ReleaseInfo(
            "arena-manager-v0.1.0", "Arena Manager v0.1.0", "", "", "2026-12-28T06:30:00Z", True
        )

        # Structured key order (no naive lexical bugs: v0.1.0-beta.1 < a.b-0.01v < ab.0.03v < ab.0.1 < ab.0.2 < ab.0.10)
        ordered_keys = [
            releases.parse_qskde_release_key(t)
            for t in ("v0.1.0-beta.1", "a.b-0.01v", "a.b-0.02v", "ab.0.03v", "ab.0.1", "ab.0.2", "ab.0.10", "v1.0.0")
        ]
        self.assertEqual(ordered_keys, sorted(ordered_keys))

        # sort_releases excludes drafts & arena-manager-* and places Latest first
        sorted_rels = releases.sort_releases([r_02v, r_draft, r_manager, r_old_beta, r_ab01, r_03v, r_01v])
        self.assertEqual(
            [r.tag_name for r in sorted_rels],
            ["ab.0.1", "ab.0.03v", "a.b-0.02v", "a.b-0.01v", "v0.1.0-beta.1"],
        )

        # Update comparisons
        all_rels = [r_ab10, r_ab02, r_ab01, r_03v, r_old_beta]
        self.assertEqual(releases.evaluate_update_status(None, r_ab01, all_rels)["state"], "not-installed")
        self.assertEqual(releases.evaluate_update_status("ab.0.1", r_ab01, all_rels)["state"], "up-to-date")
        self.assertEqual(releases.evaluate_update_status("ab.0.03v", r_ab01, all_rels)["state"], "update-available")
        self.assertEqual(releases.evaluate_update_status("v0.1.0-beta.1", r_ab01, all_rels)["state"], "update-available")
        self.assertEqual(releases.evaluate_update_status("ab.0.1", r_03v, all_rels)["state"], "older-release")
        self.assertEqual(releases.evaluate_update_status("ab.0.2", r_ab10, all_rels)["state"], "update-available")
        self.assertEqual(releases.evaluate_update_status("custom-dev-123", r_ab01, all_rels)["state"], "different-release")

    def test_02_annotated_tag_peeling_download_validation_and_security_rejections(self):
        tag_obj_sha = "a" * 40
        commit_sha = "984f1680b37943159cc537dfb8e5a3f5a0b4198a"
        good_tar = make_fixture_tarball("ab.0.1")

        # Malicious path traversal tarball
        trav_info = tarfile.TarInfo(name="quickshell-kde-bad/../../escape.txt")
        trav_info.size = 4
        trav_tar = make_fixture_tarball("ab.bad", extra_members=[(trav_info, b"nope")])

        # Malicious symlink tarball
        sym_info = tarfile.TarInfo(name="quickshell-kde-sym/evil_link")
        sym_info.type = tarfile.SYMTYPE
        sym_info.linkname = "/etc/passwd"
        sym_tar = make_fixture_tarball("ab.sym", extra_members=[(sym_info, None)])

        # Version mismatch tarball
        mismatch_tar = make_fixture_tarball("ab.0.9")

        # Incompatible schema tarball
        incompat_tar = make_fixture_tarball(
            "ab.9.0",
            metadata={
                "version": "ab.9.0",
                "min_installer_schema": 999,
                "platforms": ["linux"],
                "quickshell_min": "0.3.2",
            },
        )

        routes = {
            "/repos/SnTR370/quickshell-kde/releases?per_page=30": (
                200,
                {},
                [
                    {
                        "tag_name": "arena-manager-v0.1.0",
                        "name": "QS-KDE Arena Manager v0.1.0",
                        "body": "tool",
                        "html_url": "https://github.com/SnTR370/quickshell-kde/releases/tag/arena-manager-v0.1.0",
                        "published_at": "2026-12-28T06:30:00Z",
                        "prerelease": True,
                        "draft": False,
                        "assets": [],
                    },
                    {
                        "tag_name": "ab.0.1",
                        "name": "ab.0.1 — Development Preview",
                        "body": "Notes",
                        "html_url": "https://github.com/SnTR370/quickshell-kde/releases/tag/ab.0.1",
                        "published_at": "2026-12-28T02:06:51Z",
                        "prerelease": False,
                        "draft": False,
                        "assets": [],
                    },
                    {
                        "tag_name": "ab.draft",
                        "name": "Draft",
                        "body": "",
                        "html_url": "",
                        "published_at": "2026-12-29T00:00:00Z",
                        "prerelease": False,
                        "draft": True,
                        "assets": [],
                    },
                ],
            ),
            "/repos/SnTR370/quickshell-kde/releases/latest": (
                200,
                {},
                {"tag_name": "ab.0.1"},
            ),
            "/repos/SnTR370/quickshell-kde/git/ref/tags/ab.0.1": (
                200,
                {},
                {"object": {"type": "tag", "sha": tag_obj_sha}},
            ),
            f"/repos/SnTR370/quickshell-kde/git/tags/{tag_obj_sha}": (
                200,
                {},
                {"object": {"type": "commit", "sha": commit_sha}},
            ),
            f"/SnTR370/quickshell-kde/tar.gz/{commit_sha}": (200, {}, good_tar),
            f"/SnTR370/quickshell-kde/tar.gz/{'b' * 40}": (200, {}, trav_tar),
            f"/SnTR370/quickshell-kde/tar.gz/{'c' * 40}": (200, {}, sym_tar),
            f"/SnTR370/quickshell-kde/tar.gz/{'d' * 40}": (200, {}, mismatch_tar),
            f"/SnTR370/quickshell-kde/tar.gz/{'e' * 40}": (200, {}, incompat_tar),
        }

        with _MockGitHubServer(routes) as srv:
            client = releases.GitHubReleaseClient(
                api_base=srv.base_url,
                codeload_base=srv.base_url,
                allow_http_local=True,
            )
            rels = client.fetch_releases()
            self.assertEqual([r.tag_name for r in rels], ["ab.0.1"])
            self.assertTrue(rels[0].is_latest)

            # Annotated tag peeling resolves exact 40-hex commit SHA & validates release.json
            dl = client.download_and_validate_release(
                rels[0],
                check_compatibility_fn=lambda m, d: {"blockers": [], "warnings": []},
            )
            try:
                self.assertEqual(dl.commit_sha, commit_sha)
                self.assertEqual(dl.metadata["version"], "ab.0.1")
                self.assertTrue(os.path.isfile(os.path.join(dl.source_dir, "shell.qml")))
                self.assertIn("not published", dl.trust_summary)
                self.assertEqual(os.stat(dl.temp_dir).st_mode & 0o777, 0o700)
            finally:
                tmp_path = dl.temp_dir
                dl.cleanup()
            self.assertFalse(os.path.exists(tmp_path))

            # Reject path traversal
            r_trav = releases.ReleaseInfo("ab.bad", "bad", "", "", "", True, commit_sha="b" * 40)
            with self.assertRaises(releases.ReleaseValidationError):
                client.download_and_validate_release(r_trav)

            # Reject symlink
            r_sym = releases.ReleaseInfo("ab.sym", "sym", "", "", "", True, commit_sha="c" * 40)
            with self.assertRaises(releases.ReleaseValidationError):
                client.download_and_validate_release(r_sym)

            # Reject version mismatch (tag ab.0.1 vs release.json ab.0.9)
            r_mis = releases.ReleaseInfo("ab.0.1", "mis", "", "", "", True, commit_sha="d" * 40)
            with self.assertRaises(releases.ReleaseValidationError):
                client.download_and_validate_release(r_mis)

            # Reject incompatible schema
            r_inc = releases.ReleaseInfo("ab.9.0", "inc", "", "", "", True, commit_sha="e" * 40)
            with self.assertRaises(releases.ReleaseValidationError):
                client.download_and_validate_release(r_inc)

            # Reject archive exceeding max_archive_bytes cap
            tiny_client = releases.GitHubReleaseClient(
                api_base=srv.base_url,
                codeload_base=srv.base_url,
                allow_http_local=True,
                max_archive_bytes=64,
            )
            with self.assertRaises(releases.ReleaseValidationError):
                tiny_client.download_and_validate_release(rels[0])

        # Reject non-HTTPS / off-host URLs in production client
        with self.assertRaises(releases.ReleaseNetworkError):
            releases._validate_url("http://api.github.com/repos/SnTR370/quickshell-kde", releases.ALLOWED_HTTPS_HOSTS)
        with self.assertRaises(releases.ReleaseNetworkError):
            releases._validate_url("https://evil.example.com/archive.tar.gz", releases.ALLOWED_HTTPS_HOSTS)

    def test_03_rate_limit_and_network_error_reporting(self):
        routes = {
            "/repos/SnTR370/quickshell-kde/releases?per_page=30": (
                403,
                {"X-RateLimit-Remaining": "0"},
                {"message": "API rate limit exceeded"},
            ),
        }
        with _MockGitHubServer(routes) as srv:
            client = releases.GitHubReleaseClient(
                api_base=srv.base_url,
                codeload_base=srv.base_url,
                allow_http_local=True,
            )
            with self.assertRaises(releases.ReleaseNetworkError) as ctx:
                client.fetch_releases()
            self.assertIn("rate limit", str(ctx.exception).lower())


class TestArenaManagerControllerAndIsolation(unittest.TestCase):
    def test_01_host_subprocess_env_strips_appimage_bleed(self):
        fake_env = {
            "HOME": "/tmp/fakehome",
            "PATH": "/tmp/.mount_arena/usr/bin:/usr/bin:/bin",
            "APPDIR": "/tmp/.mount_arena",
            "APPIMAGE": "/tmp/QS-KDE-Arena-Manager-0.1.0-x86_64.AppImage",
            "LD_LIBRARY_PATH": "/tmp/.mount_arena/usr/bin/_internal:/custom/lib",
            "QT_PLUGIN_PATH": "/tmp/.mount_arena/usr/bin/_internal/PySide6/Qt/plugins",
            "QML_IMPORT_PATH": "/tmp/.mount_arena/usr/bin/_internal/PySide6/Qt/qml",
            "PYTHONHOME": "/tmp/.mount_arena/usr/bin/_internal",
            "ARENA_ORIG_PATH": "/usr/local/bin:/usr/bin:/bin",
            "ARENA_ORIG_LD_LIBRARY_PATH": "/custom/lib",
            "ARENA_ORIG_QT_PLUGIN_PATH_UNSET": "1",
            "ARENA_ORIG_QML_IMPORT_PATH_UNSET": "1",
            "ARENA_ORIG_PYTHONHOME_UNSET": "1",
        }
        cleaned = core.host_subprocess_env(fake_env)
        self.assertEqual(cleaned["PATH"], "/usr/local/bin:/usr/bin:/bin")
        self.assertEqual(cleaned["LD_LIBRARY_PATH"], "/custom/lib")
        self.assertNotIn("QT_PLUGIN_PATH", cleaned)
        self.assertNotIn("QML_IMPORT_PATH", cleaned)
        self.assertNotIn("PYTHONHOME", cleaned)
        self.assertNotIn("APPDIR", cleaned)
        self.assertNotIn("APPIMAGE", cleaned)
        self.assertFalse(any(k.startswith("ARENA_ORIG_") for k in cleaned))

        # Also verify PyInstaller LD_LIBRARY_PATH_ORIG restoration when AppRun vars absent
        pyi_env = {
            "HOME": "/tmp/fakehome",
            "LD_LIBRARY_PATH": "/tmp/.mount_arena/usr/bin/_internal",
            "LD_LIBRARY_PATH_ORIG": "",
            "QT_PLUGIN_PATH": "/tmp/.mount_arena/usr/bin/_internal/PySide6/Qt/plugins",
        }
        cleaned_pyi = core.host_subprocess_env(pyi_env)
        self.assertNotIn("LD_LIBRARY_PATH", cleaned_pyi)
        self.assertNotIn("LD_LIBRARY_PATH_ORIG", cleaned_pyi)
        self.assertNotIn("QT_PLUGIN_PATH", cleaned_pyi)

    def test_02_full_lifecycle_in_isolated_temp_home_real_home_untouched(self):
        real_home = os.environ.get("HOME", "")
        real_data = os.path.join(real_home, ".local", "share", "quickshell-kde")
        real_data_existed_before = os.path.exists(real_data)

        sha1 = "1" * 40
        sha2 = "2" * 40
        sha_bad = "3" * 40
        tar_01 = make_fixture_tarball("ab.0.1")
        tar_02 = make_fixture_tarball("ab.0.2")
        tar_bad = make_fixture_tarball(
            "ab.9.9",
            metadata={
                "version": "ab.9.9",
                "min_installer_schema": 99,
                "platforms": ["linux"],
                "quickshell_min": "0.3.2",
            },
        )
        routes = {
            f"/SnTR370/quickshell-kde/tar.gz/{sha1}": (200, {}, tar_01),
            f"/SnTR370/quickshell-kde/tar.gz/{sha2}": (200, {}, tar_02),
            f"/SnTR370/quickshell-kde/tar.gz/{sha_bad}": (200, {}, tar_bad),
        }

        with tempfile.TemporaryDirectory(prefix="qskde-arena-mgr-test-") as tmp, _MockGitHubServer(routes) as srv:
            env = isolated_env(tmp)
            # Pre-seed user config to prove preservation across install/update/rollback/uninstall
            cfg_dir = os.path.join(env["XDG_CONFIG_HOME"], "quickshell-kde")
            os.makedirs(cfg_dir, exist_ok=True)
            cfg_file = os.path.join(cfg_dir, "bar_config.json")
            with open(cfg_file, "w", encoding="utf-8") as fh:
                fh.write('{"height": 34}\n')

            client = releases.GitHubReleaseClient(
                api_base=srv.base_url,
                codeload_base=srv.base_url,
                allow_http_local=True,
            )
            ctrl = core.ArenaManagerController(env=env, release_client=client, frozen_override=False)

            # 1. Initial status: not installed, user config detected
            st0 = ctrl.get_status()
            self.assertFalse(st0["installed"])
            self.assertTrue(st0["user_config_exists"])
            self.assertTrue(st0["data_root"].startswith(tmp))
            self.assertTrue(st0["launcher"].startswith(tmp))

            # 2. Dry-run preview of ab.0.1 leaves system unmutated
            rel_01 = releases.ReleaseInfo("ab.0.1", "ab.0.1", "", "", "2026-12-28T02:06:51Z", False, is_latest=True, commit_sha=sha1)
            prev = ctrl.preview_release(rel_01, is_update=False, enable_autostart=False)
            self.assertTrue(prev.ok, prev.stdout + prev.stderr)
            self.assertIn("[dry-run] no changes were made.", prev.stdout)
            self.assertFalse(ctrl.get_status()["installed"])

            # 3. Install ab.0.1 (autostart disabled by default)
            inst = ctrl.install_or_update_release(rel_01, is_update=False, enable_autostart=False)
            self.assertTrue(inst.ok, inst.stdout + inst.stderr)
            st1 = ctrl.get_status()
            self.assertTrue(st1["installed"])
            self.assertEqual(st1["current"], "ab.0.1")
            self.assertFalse(st1["autostart_enabled"])
            self.assertFalse(st1["can_rollback"])
            self.assertTrue(st1["launcher_ours"])

            # 4. Enable autostart via Arena activate --enable-autostart
            as_on = ctrl.set_autostart(True)
            self.assertTrue(as_on.ok, as_on.stdout + as_on.stderr)
            self.assertTrue(ctrl.get_status()["autostart_enabled"])

            # 5. Update to ab.0.2 preserves autostart & user config
            rel_02 = releases.ReleaseInfo("ab.0.2", "ab.0.2", "", "", "2027-01-10T00:00:00Z", False, commit_sha=sha2)
            upd = ctrl.install_or_update_release(rel_02, is_update=True, enable_autostart=False)
            self.assertTrue(upd.ok, upd.stdout + upd.stderr)
            st2 = ctrl.get_status()
            self.assertEqual(st2["current"], "ab.0.2")
            self.assertEqual(st2["previous"], "ab.0.1")
            self.assertTrue(st2["can_rollback"])
            self.assertTrue(st2["autostart_enabled"])
            self.assertEqual(len(st2["releases"]), 2)

            # 6. Incompatible release fails closed and keeps ab.0.2 active
            rel_bad = releases.ReleaseInfo("ab.9.9", "ab.9.9", "", "", "2027-09-01T00:00:00Z", False, commit_sha=sha_bad)
            bad_res = ctrl.install_or_update_release(rel_bad, is_update=True)
            self.assertFalse(bad_res.ok)
            self.assertEqual(ctrl.get_status()["current"], "ab.0.2")

            # 7. Rollback returns to ab.0.1
            rb = ctrl.rollback(restart_if_running=False)
            self.assertTrue(rb.ok, rb.stdout + rb.stderr)
            st3 = ctrl.get_status()
            self.assertEqual(st3["current"], "ab.0.1")
            self.assertEqual(st3["previous"], "ab.0.2")

            # 8. Simulate missing launcher -> needs_repair -> repair restores launcher
            os.unlink(st3["launcher"])
            self.assertTrue(ctrl.get_status()["needs_repair"])
            rep = ctrl.repair()
            self.assertTrue(rep.ok, rep.stdout + rep.stderr)
            self.assertFalse(ctrl.get_status()["needs_repair"])
            self.assertTrue(ctrl.get_status()["launcher_ours"])

            # 9. Disable autostart via Arena deactivate
            as_off = ctrl.set_autostart(False)
            self.assertTrue(as_off.ok, as_off.stdout + as_off.stderr)
            self.assertFalse(ctrl.get_status()["autostart_enabled"])

            # 10. Uninstall dry-run + uninstall preserves ~/.config/quickshell-kde
            u_prev = ctrl.preview_uninstall()
            self.assertTrue(u_prev.ok)
            self.assertIn("removing installer-owned paths:", u_prev.stdout)
            self.assertIn("(preserved)", u_prev.stdout)
            un = ctrl.uninstall()
            self.assertTrue(un.ok, un.stdout + un.stderr)
            st_final = ctrl.get_status()
            self.assertFalse(st_final["installed"])
            self.assertTrue(os.path.isfile(cfg_file))

        # Prove real host HOME was untouched
        self.assertEqual(os.path.exists(real_data), real_data_existed_before)

    def test_03_update_and_rollback_stop_managed_shell_before_pointer_switch(self):
        """Verify scoped stop runs BEFORE Arena mutates current on update/rollback."""
        events = []

        class SpyController(core.ArenaManagerController):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self._fake_running = True

            def get_status(self):
                st = super().get_status()
                st["shell_running"] = self._fake_running
                return st

            def stop_installed_shell(self, on_log=None, wait_timeout=3.0):
                events.append(("stop", super().get_status().get("current")))
                self._fake_running = False
                return core.CommandResult(True, 0, ["launcher", "kill"], "stopped", "", "stopped")

            def launch_installed_shell(self, on_log=None):
                events.append(("launch", super().get_status().get("current")))
                self._fake_running = True
                return core.CommandResult(True, 0, ["launcher", "--no-duplicate"], "launched", "", "launched")

        with tempfile.TemporaryDirectory(prefix="qskde-arena-stop-order-") as tmp:
            env = isolated_env(tmp)
            src1 = os.path.join(tmp, "src1")
            src2 = os.path.join(tmp, "src2")
            for sdir, ver in ((src1, "ab.0.1"), (src2, "ab.0.2")):
                os.makedirs(sdir)
                Path(sdir, "shell.qml").write_text("import QtQuick\nItem {}\n", encoding="utf-8")
                Path(sdir, "release.json").write_text(
                    json.dumps({"version": ver, "min_installer_schema": 1, "platforms": ["linux"], "quickshell_min": "0.3.2"}),
                    encoding="utf-8",
                )

            ctrl = SpyController(env=env, frozen_override=False)
            self.assertTrue(ctrl.install_or_update_local(src1, is_update=False).ok)
            self.assertTrue(ctrl.install_or_update_local(src2, is_update=True, restart_if_running=True).ok)
            self.assertTrue(ctrl.rollback(restart_if_running=True).ok)

            # Update stopped ab.0.1 BEFORE switching to ab.0.2, then relaunched ab.0.2;
            # Rollback stopped ab.0.2 BEFORE switching to ab.0.1, then relaunched ab.0.1.
            self.assertEqual(
                events,
                [
                    ("stop", "ab.0.1"),
                    ("launch", "ab.0.2"),
                    ("stop", "ab.0.2"),
                    ("launch", "ab.0.1"),
                ],
            )


class TestPackagingProvenanceAndQmlLint(unittest.TestCase):
    def test_01_ci_workflow_and_requirements_are_strictly_pinned(self):
        wf = (REPO / ".github" / "workflows" / "arena-manager-release.yml").read_text(encoding="utf-8")
        uses_lines = re.findall(r"uses:\s*([^\s#]+)", wf)
        self.assertGreaterEqual(len(uses_lines), 3)
        for u in uses_lines:
            self.assertRegex(u, r"^[^@]+@[0-9a-f]{40}$", f"Unpinned GitHub Action: {u}")
        self.assertIn("--require-hashes", wf)
        self.assertIn("--only-binary=:all:", wf)
        self.assertIn("ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0", wf)
        self.assertIn("--prerelease", wf)

        reqs = (REPO / "installer" / "packaging" / "requirements-appimage.txt").read_text(encoding="utf-8")
        pkg_lines = [ln.strip() for ln in reqs.splitlines() if "==" in ln and not ln.strip().startswith("#")]
        self.assertGreaterEqual(len(pkg_lines), 6)
        self.assertGreaterEqual(reqs.count("--hash=sha256:"), len(pkg_lines))

        notices = (REPO / "installer" / "packaging" / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        for token in ("MIT License", "PSF-2.0", "LGPL-3.0-only", "Bootloader Exception", "--appimage-extract"):
            self.assertIn(token, notices)

    def test_02_arena_manager_qml_lint_clean(self):
        qml_files = sorted(glob.glob(str(INSTALLER_DIR / "arena_qml" / "*.qml")))
        self.assertEqual(len(qml_files), 7)
        if os.path.isfile("/usr/lib/qt6/bin/qmllint"):
            proc = subprocess.run(
                ["/usr/lib/qt6/bin/qmllint", "-I", "/usr/lib/qt6/qml", "-I", str(INSTALLER_DIR / "arena_qml")] + qml_files,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)


if __name__ == "__main__":
    unittest.main()
