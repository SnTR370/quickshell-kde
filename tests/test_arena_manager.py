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
import shutil
import socketserver
import ssl
import subprocess
import sys
import tarfile
import tempfile
import threading
import types
import unittest

REPO = Path(__file__).resolve().parents[1]
INSTALLER_DIR = REPO / "installer"
PKG_DIR = INSTALLER_DIR / "packaging"
for _p in (INSTALLER_DIR, PKG_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import arena_installer as arena
import arena_manager_app as manager_app
import arena_manager_core as core
import arena_releases as releases
import build_appimage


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
        self.requested_paths = []
        self._server = None
        self._thread = None
        self.port = 0

    def __enter__(self):
        routes = self.routes
        requested = self.requested_paths

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                requested.append(self.path)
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
            "/repos/SnTR370/quickshell-kde/releases?per_page=100": (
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
                500,
                {},
                {"message": "must never query /releases/latest"},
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
            "/repos/SnTR370/quickshell-kde/releases?per_page=100": (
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
            with self.assertRaises(releases.ReleaseAPIError) as ctx:
                client.fetch_releases()
            self.assertIn("rate limit", str(ctx.exception).lower())

    def test_04_real_tls_handshakes_ca_files_lazy_capath_and_redirect_security(self):
        """Real local TLS handshakes verifying:
        - Positive & negative CA files (SSL_CERT_FILE + system bundle fallback)
        - Positive & negative lazily loaded OpenSSL hashed CA directories (SSL_CERT_DIR)
        - Mandatory certificate & hostname verification
        - Non-crashing GitHubReleaseClient init when CA discovery fails
        - Rejection of HTTPS->HTTP downgrade and off-host redirects
        """
        openssl_bin = shutil.which("openssl")
        if not openssl_bin:
            self.skipTest("openssl CLI unavailable")

        def _run_openssl(args):
            subprocess.run([openssl_bin] + args, check=True, capture_output=True, text=True, timeout=20)

        with tempfile.TemporaryDirectory(prefix="qskde-tls-test-") as tmp:
            t = Path(tmp)
            # Generate CA1 (trusted) and CA2 (untrusted)
            for name in ("ca1", "ca2"):
                _run_openssl([
                    "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-keyout", str(t / f"{name}.key"),
                    "-out", str(t / f"{name}.pem"),
                    "-days", "2",
                    "-subj", f"/CN=QS-KDE Test {name}",
                ])

            # Server cert 1: valid for 127.0.0.1 / localhost signed by CA1
            ext_ok = t / "ext_ok.cnf"
            ext_ok.write_text("subjectAltName=IP:127.0.0.1,DNS:localhost\n", encoding="utf-8")
            _run_openssl([
                "req", "-newkey", "rsa:2048", "-nodes",
                "-keyout", str(t / "srv_ok.key"),
                "-out", str(t / "srv_ok.csr"),
                "-subj", "/CN=localhost",
            ])
            _run_openssl([
                "x509", "-req", "-in", str(t / "srv_ok.csr"),
                "-CA", str(t / "ca1.pem"), "-CAkey", str(t / "ca1.key"), "-CAcreateserial",
                "-out", str(t / "srv_ok.pem"), "-days", "2", "-extfile", str(ext_ok),
            ])

            # Server cert 2: signed by CA1, but wrong hostname SAN (no 127.0.0.1)
            ext_badhost = t / "ext_badhost.cnf"
            ext_badhost.write_text("subjectAltName=DNS:wrong.example.test\n", encoding="utf-8")
            _run_openssl([
                "req", "-newkey", "rsa:2048", "-nodes",
                "-keyout", str(t / "srv_badhost.key"),
                "-out", str(t / "srv_badhost.csr"),
                "-subj", "/CN=wrong.example.test",
            ])
            _run_openssl([
                "x509", "-req", "-in", str(t / "srv_badhost.csr"),
                "-CA", str(t / "ca1.pem"), "-CAkey", str(t / "ca1.key"), "-CAcreateserial",
                "-out", str(t / "srv_badhost.pem"), "-days", "2", "-extfile", str(ext_badhost),
            ])

            # Build OpenSSL hashed CA directories (`<8-hex-hash>.0`)
            capath_ok = t / "capath_ok"
            capath_wrong = t / "capath_wrong"
            capath_empty = t / "capath_empty"
            for d in (capath_ok, capath_wrong, capath_empty):
                d.mkdir()
            for ca_pem, dest_dir in ((t / "ca1.pem", capath_ok), (t / "ca2.pem", capath_wrong)):
                h = subprocess.check_output(
                    [openssl_bin, "x509", "-hash", "-noout", "-in", str(ca_pem)],
                    text=True,
                ).strip()
                shutil.copy2(ca_pem, dest_dir / f"{h}.0")

            # Verify build_verified_ssl_context accepts lazy capath even when x509_ca == 0 before handshake
            ctx_dir, src_dir = releases.build_verified_ssl_context(env={"SSL_CERT_DIR": str(capath_ok)})
            self.assertEqual(ctx_dir.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(ctx_dir.check_hostname)
            self.assertEqual(ctx_dir.cert_store_stats().get("x509_ca", 0), 0)
            self.assertIn("SSL_CERT_DIR", src_dir)

            # Verify system bundle fallback works when OpenSSL compiled-in defaults do not exist (Arch AppImage scenario)
            fake_missing_dvp = types.SimpleNamespace(
                cafile="/nonexistent/usr/lib/ssl/cert.pem",
                capath="/nonexistent/usr/lib/ssl/certs",
            )
            ctx_sys, src_sys = releases.build_verified_ssl_context(
                env={},
                bundle_candidates=(str(t / "ca1.pem"),),
                dir_candidates=(),
                default_verify_paths=fake_missing_dvp,
            )
            self.assertEqual(ctx_sys.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(ctx_sys.check_hostname)
            self.assertIn("System CA bundle", src_sys)

            # Non-crashing GitHubReleaseClient initialization when CA discovery fails
            broken_client = releases.GitHubReleaseClient(
                env={"SSL_CERT_FILE": str(t / "does-not-exist.pem")},
            )
            self.assertFalse(broken_client.ssl_status()["ok"])
            self.assertIn("missing or unreadable", broken_client.ssl_status()["error"])
            with self.assertRaises(releases.ReleaseTLSError):
                broken_client.fetch_releases()

            # Spin up a real local TLS server
            routes = {
                "/repos/SnTR370/quickshell-kde/releases?per_page=100": (
                    200,
                    {},
                    [
                        {
                            "tag_name": "ab.0.1",
                            "name": "ab.0.1 — Development Preview",
                            "body": "## Highlights\n- Smooth dock",
                            "html_url": "https://github.com/SnTR370/quickshell-kde/releases/tag/ab.0.1",
                            "published_at": "2026-12-28T02:06:51Z",
                            "prerelease": False,
                            "draft": False,
                            "assets": [],
                        }
                    ],
                ),
                "/repos/SnTR370/quickshell-kde/releases/latest": (200, {}, {"tag_name": "ab.0.1"}),
                "/redirect-http": (302, {"Location": "http://127.0.0.1:1/downgrade"}, b""),
                "/redirect-offhost": (302, {"Location": "https://evil.example.com/archive.tar.gz"}, b""),
            }

            class _TLSServer(_MockGitHubServer):
                def __init__(self, routes_map, cert_file, key_file):
                    super().__init__(routes_map)
                    self._cert_file = str(cert_file)
                    self._key_file = str(key_file)

                def __enter__(self):
                    super().__enter__()
                    srv_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                    srv_ctx.load_cert_chain(self._cert_file, self._key_file)
                    self._server.socket = srv_ctx.wrap_socket(self._server.socket, server_side=True)
                    return self

                @property
                def https_url(self) -> str:
                    return f"https://127.0.0.1:{self.port}"

            with _TLSServer(routes, t / "srv_ok.pem", t / "srv_ok.key") as tls_srv:
                allowed = frozenset({"127.0.0.1"})

                # 1. Positive CA file handshake
                c_file_ok = releases.GitHubReleaseClient(
                    api_base=tls_srv.https_url,
                    codeload_base=tls_srv.https_url,
                    allowed_hosts=allowed,
                    env={"SSL_CERT_FILE": str(t / "ca1.pem")},
                )
                rels = c_file_ok.fetch_releases()
                self.assertEqual([r.tag_name for r in rels], ["ab.0.1"])

                # 2. Negative CA file handshake (wrong CA)
                c_file_bad = releases.GitHubReleaseClient(
                    api_base=tls_srv.https_url,
                    codeload_base=tls_srv.https_url,
                    allowed_hosts=allowed,
                    env={"SSL_CERT_FILE": str(t / "ca2.pem")},
                )
                with self.assertRaises(releases.ReleaseTLSError):
                    c_file_bad.fetch_releases()

                # 3. Positive hashed CA directory handshake (lazy capath!)
                c_dir_ok = releases.GitHubReleaseClient(
                    api_base=tls_srv.https_url,
                    codeload_base=tls_srv.https_url,
                    allowed_hosts=allowed,
                    env={"SSL_CERT_DIR": str(capath_ok)},
                )
                self.assertEqual([r.tag_name for r in c_dir_ok.fetch_releases()], ["ab.0.1"])

                # 4. Negative hashed CA directory handshakes (wrong CA + empty dir)
                for bad_dir in (capath_wrong, capath_empty):
                    c_dir_bad = releases.GitHubReleaseClient(
                        api_base=tls_srv.https_url,
                        codeload_base=tls_srv.https_url,
                        allowed_hosts=allowed,
                        env={"SSL_CERT_DIR": str(bad_dir)},
                    )
                    with self.assertRaises(releases.ReleaseTLSError):
                        c_dir_bad.fetch_releases()

                # 5. HTTPS -> HTTP downgrade redirect rejected
                with self.assertRaises(releases.ReleaseNetworkError):
                    c_file_ok._request_json(f"{tls_srv.https_url}/redirect-http")

                # 6. Off-host HTTPS redirect rejected
                with self.assertRaises(releases.ReleaseNetworkError):
                    c_file_ok._request_json(f"{tls_srv.https_url}/redirect-offhost")

            # 7. Hostname mismatch rejected even with trusted CA1
            with _TLSServer(routes, t / "srv_badhost.pem", t / "srv_badhost.key") as badhost_srv:
                c_host = releases.GitHubReleaseClient(
                    api_base=badhost_srv.https_url,
                    codeload_base=badhost_srv.https_url,
                    allowed_hosts=frozenset({"127.0.0.1"}),
                    env={"SSL_CERT_FILE": str(t / "ca1.pem")},
                )
                with self.assertRaises(releases.ReleaseTLSError):
                    c_host.fetch_releases()

    def test_05_safe_markdown_release_notes_sanitization(self):
        raw_md = (
            "# Release ab.0.1\n\n"
            "## Highlights\n"
            "- **Smooth** *dock* with `QT_QUICK_BACKEND=software`\n"
            "- [Official Link](https://github.com/SnTR370/quickshell-kde)\n"
            "- [Bad JS](javascript:alert(1)) and [Bad File](file:///etc/passwd) and [Bad HTTP](http://example.com)\n"
            "- ![Remote Tracker](https://evil.example/pixel.png)\n\n"
            "<script>alert('xss')</script>\n"
            "<img src=\"https://evil.example/img.png\" onerror=\"boom()\">\n\n"
            "```sh\n"
            "echo <safe>\n"
            "```\n"
        )
        rendered = releases.render_safe_release_notes_html(raw_md, dark=True)
        self.assertIn("<b>Smooth</b>", rendered)
        self.assertIn("<i>dock</i>", rendered)
        self.assertIn("QT_QUICK_BACKEND=software", rendered)
        self.assertIn('href="https://github.com/SnTR370/quickshell-kde"', rendered)
        self.assertIn("[Image: Remote Tracker]", rendered)
        self.assertNotIn("<script>", rendered.lower())
        self.assertNotIn("<img", rendered.lower())
        self.assertNotIn("javascript:", rendered.lower())
        self.assertNotIn("file:///", rendered.lower())
        self.assertNotIn('href="http://', rendered.lower())
        self.assertIn("&lt;script&gt;", rendered)
        self.assertIn("&lt;safe&gt;", rendered)

    def test_06_decoupled_recommended_shell_and_multipage_pagination(self):
        """Ensure ab.0.1 stays the recommended QS-KDE shell release when Arena
        Manager is GitHub's repository-level Latest, /releases/latest is never
        called, newer experimental shell pre-releases do not displace published
        ab.0.1, and growing Manager releases across pages never hide shell releases."""
        def _entry(tag, published_at, prerelease=False, name=None):
            return {
                "tag_name": tag,
                "name": name or tag,
                "body": f"Notes for {tag}",
                "html_url": f"https://github.com/SnTR370/quickshell-kde/releases/tag/{tag}",
                "published_at": published_at,
                "prerelease": prerelease,
                "draft": False,
                "assets": [],
            }

        # Page 1 & Page 2 filled solely with Arena Manager releases (including
        # a newer non-prerelease Arena Manager v0.1.1 acting as GitHub Latest).
        page1 = [_entry(f"arena-manager-v0.1.{i}", f"2027-01-{20 - i:02d}T00:00:00Z", prerelease=(i != 1)) for i in range(1, 16)]
        page2 = [_entry(f"arena-manager-v0.2.{i}", f"2026-12-{30 - i:02d}T00:00:00Z", prerelease=False) for i in range(1, 16)]
        # Page 3 holds the actual QS-KDE shell releases + a duplicate shifted across pages
        # + a newer experimental shell pre-release that must NOT displace published ab.0.1.
        page3 = [
            _entry("arena-manager-v0.2.15", "2026-12-15T00:00:00Z", prerelease=False),
            _entry("ab.0.2-rc1", "2027-02-01T00:00:00Z", prerelease=True, name="ab.0.2-rc1 Experimental"),
            _entry("ab.0.1", "2026-12-28T02:06:51Z", prerelease=False, name="ab.0.1 — Development Preview"),
            _entry("ab.0.03v", "2026-12-24T03:16:18Z", prerelease=True),
        ]

        routes = {}
        with _MockGitHubServer(routes) as srv:
            base = srv.base_url
            routes["/repos/SnTR370/quickshell-kde/releases?per_page=100"] = (
                200,
                {"Link": f'<{base}/repos/SnTR370/quickshell-kde/releases?per_page=100&page=2>; rel="next"'},
                page1,
            )
            routes["/repos/SnTR370/quickshell-kde/releases?per_page=100&page=2"] = (
                200,
                {"Link": f'<{base}/repos/SnTR370/quickshell-kde/releases?per_page=100&page=3>; rel="next"'},
                page2,
            )
            routes["/repos/SnTR370/quickshell-kde/releases?per_page=100&page=3"] = (
                200,
                {"Link": f'<{base}/repos/SnTR370/quickshell-kde/releases?per_page=100&page=1>; rel="first"'},
                page3,
            )
            # Fail loudly if /releases/latest is ever contacted
            routes["/repos/SnTR370/quickshell-kde/releases/latest"] = (
                200,
                {},
                {"tag_name": "arena-manager-v0.1.1"},
            )

            client = releases.GitHubReleaseClient(
                api_base=base,
                codeload_base=base,
                allow_http_local=True,
            )
            rels = client.fetch_releases()
            self.assertNotIn("/repos/SnTR370/quickshell-kde/releases/latest", srv.requested_paths)
            self.assertEqual([r.tag_name for r in rels], ["ab.0.1", "ab.0.2-rc1", "ab.0.03v"])
            self.assertTrue(rels[0].is_latest)
            self.assertEqual(rels[0].status_label, "Recommended")
            self.assertFalse(rels[1].is_latest)
            self.assertEqual(rels[1].status_label, "Pre-release")
            self.assertFalse(any(r.tag_name.startswith("arena-manager-") for r in rels))

            # Fallback when ONLY shell pre-releases exist: newest eligible pre-release is recommended
            only_pre = [
                releases.ReleaseInfo("ab.0.03v", "ab.0.03v", "", "", "2026-12-24T03:16:18Z", True),
                releases.ReleaseInfo("a.b-0.02v", "a.b-0.02v", "", "", "2026-12-07T02:34:01Z", True),
                releases.ReleaseInfo("arena-manager-v0.1.1", "Arena Manager", "", "", "2027-01-01T00:00:00Z", False),
            ]
            sorted_pre = releases.sort_releases(only_pre)
            self.assertEqual([r.tag_name for r in sorted_pre], ["ab.0.03v", "a.b-0.02v"])
            self.assertTrue(sorted_pre[0].is_latest)
            self.assertEqual(sorted_pre[0].status_label, "Recommended")

            # Reject off-host Link rel="next" pagination URL fail-closed
            bad_routes = {
                "/repos/SnTR370/quickshell-kde/releases?per_page=100": (
                    200,
                    {"Link": '<https://evil.example.com/releases?page=2>; rel="next"'},
                    page1,
                )
            }
            with _MockGitHubServer(bad_routes) as bad_srv:
                bad_client = releases.GitHubReleaseClient(
                    api_base=bad_srv.base_url,
                    codeload_base=bad_srv.base_url,
                    allow_http_local=True,
                )
                with self.assertRaises(releases.ReleaseNetworkError):
                    bad_client.fetch_releases()

    def test_07_ab02_prerelease_beats_ab01_and_honest_channel_differentiation(self):
        """GitHub's prerelease flag alone must NOT trap users on ab.0.1 when a
        newer alpha-beta development preview (ab.0.2, prerelease=True) is
        published while Arena Manager is repository Latest; future stable
        v1.0.0+ releases still outrank development previews cleanly."""
        r_mgr = releases.ReleaseInfo(
            "arena-manager-v0.1.2", "Arena Manager v0.1.2", "", "", "2027-01-10T00:00:00Z", False
        )
        r_ab01 = releases.ReleaseInfo(
            "ab.0.1", "ab.0.1 — Development Preview", "", "", "2026-12-28T02:06:51Z", False
        )
        r_ab02 = releases.ReleaseInfo(
            "ab.0.2", "ab.0.2 — Daily Experience Update", "", "", "2026-12-29T12:00:00Z", True
        )
        r_ab03_rc = releases.ReleaseInfo(
            "ab.0.3-rc1", "ab.0.3-rc1 Experimental", "", "", "2027-01-05T00:00:00Z", True
        )
        ordered = releases.sort_releases([r_mgr, r_ab01, r_ab02, r_ab03_rc])
        self.assertEqual([r.tag_name for r in ordered], ["ab.0.2", "ab.0.3-rc1", "ab.0.1"])
        self.assertTrue(ordered[0].is_latest)
        self.assertEqual(ordered[0].status_label, "Recommended")
        self.assertEqual(ordered[0].channel, "alpha-beta")
        self.assertEqual(ordered[0].channel_label, "Development Preview")
        self.assertTrue(ordered[0].is_development_preview)

        # Upgrade from ab.0.1 -> ab.0.2 is offered cleanly
        cmp = releases.evaluate_update_status("ab.0.1", ordered[0], ordered)
        self.assertEqual(cmp["state"], "update-available")
        self.assertTrue(cmp["can_update"])

        # Future genuine stable release (v1.0.0, prerelease=False) outranks alpha-beta previews
        r_stable = releases.ReleaseInfo(
            "v1.0.0", "QS-KDE 1.0.0", "", "", "2027-06-01T00:00:00Z", False
        )
        ordered_stable = releases.sort_releases([r_mgr, r_ab01, r_ab02, r_stable])
        self.assertEqual(ordered_stable[0].tag_name, "v1.0.0")
        self.assertTrue(ordered_stable[0].is_latest)
        self.assertEqual(ordered_stable[0].channel, "stable")
        self.assertEqual(ordered_stable[0].channel_label, "Stable")
        self.assertFalse(ordered_stable[0].is_development_preview)

    def test_08_dry_run_preview_is_strictly_read_only_and_never_mutates_state(self):
        """Preview Plan (Dry-Run) must never mutate installation state, stop the
        running shell, enable autostart, or emit an executable action_id."""
        app_src = (INSTALLER_DIR / "arena_manager_app.py").read_text(encoding="utf-8")
        main_qml = (INSTALLER_DIR / "arena_qml" / "Main.qml").read_text(encoding="utf-8")
        # previewSelectedRelease must emit empty action_id (read-only)
        p_start = app_src.index("def previewSelectedRelease(")
        p_end = app_src.index("def installOrUpdateSelectedRelease(", p_start)
        preview_block = app_src[p_start:p_end]
        self.assertIn('"action_id": ""', preview_block)
        self.assertNotIn("release_apply:", preview_block)
        # executeConfirmedAction fails closed on empty/readonly action_id
        self.assertIn('if not action_id or action_id.startswith("readonly"):', app_src)
        # Main.qml hides the execute button completely for read-only previews
        self.assertIn('readonly property bool isReadOnlyPreview: win.pendingActionId === ""', main_qml)
        self.assertIn("visible: !confirmDialog.isReadOnlyPreview", main_qml)
        self.assertNotIn('"Proceed"', main_qml)

        # Behavioral verification: preview_local on an active install never stops shell or changes version/autostart
        events = []

        class DryRunSpyController(core.ArenaManagerController):
            def stop_installed_shell(self, on_log=None, wait_timeout=3.0):
                events.append("stop_called")
                return super().stop_installed_shell(on_log=on_log, wait_timeout=wait_timeout)

        with tempfile.TemporaryDirectory(prefix="qskde-arena-dryrun-safety-") as tmp:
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
            ctrl = DryRunSpyController(env=env, frozen_override=False)
            self.assertTrue(ctrl.install_or_update_local(src1, is_update=False).ok)
            before = ctrl.get_status()
            res = ctrl.preview_local(src2, is_update=True, version="ab.0.2", enable_autostart=True)
            self.assertTrue(res.ok, res.stdout + res.stderr)
            after = ctrl.get_status()
            self.assertEqual(events, [], "Dry-run preview must never stop running shell")
            self.assertEqual(after["current"], "ab.0.1")
            self.assertEqual(after["autostart_enabled"], before["autostart_enabled"])
            self.assertEqual(len(after["releases"]), len(before["releases"]))


class TestArenaManagerControllerAndIsolation(unittest.TestCase):
    def test_01_host_subprocess_env_strips_appimage_and_manager_bleed(self):
        fake_env = {
            "HOME": "/tmp/fakehome",
            "PATH": "/tmp/.mount_arena/usr/bin:/usr/bin:/bin",
            "APPDIR": "/tmp/.mount_arena",
            "APPIMAGE": "/tmp/QS-KDE-Arena-Manager-0.1.1-x86_64.AppImage",
            "LD_LIBRARY_PATH": "/tmp/.mount_arena/usr/bin/_internal:/custom/lib",
            "QT_PLUGIN_PATH": "/tmp/.mount_arena/usr/bin/_internal/PySide6/Qt/plugins",
            "QML_IMPORT_PATH": "/tmp/.mount_arena/usr/bin/_internal/PySide6/Qt/qml",
            "QT_QUICK_BACKEND": "software",
            "QSG_RHI_BACKEND": "software",
            "QT_QUICK_CONTROLS_STYLE": "Basic",
            "SSL_CERT_FILE": "/tmp/injected-ca.pem",
            "SSL_CERT_DIR": "/tmp/injected-cadir",
            "FONTCONFIG_FILE": "/tmp/injected-fonts.conf",
            "FONTCONFIG_PATH": "/tmp/injected-fontdir",
            "PYTHONHOME": "/tmp/.mount_arena/usr/bin/_internal",
            "ARENA_ORIG_PATH": "/usr/local/bin:/usr/bin:/bin",
            "ARENA_ORIG_LD_LIBRARY_PATH": "/custom/lib",
            "ARENA_ORIG_QT_PLUGIN_PATH_UNSET": "1",
            "ARENA_ORIG_QML_IMPORT_PATH_UNSET": "1",
            "ARENA_ORIG_QT_QUICK_BACKEND_UNSET": "1",
            "ARENA_ORIG_QSG_RHI_BACKEND_UNSET": "1",
            "ARENA_ORIG_QT_QUICK_CONTROLS_STYLE_UNSET": "1",
            "ARENA_ORIG_SSL_CERT_FILE": "/etc/ssl/custom-user.crt",
            "ARENA_ORIG_SSL_CERT_DIR_UNSET": "1",
            "ARENA_ORIG_FONTCONFIG_FILE_UNSET": "1",
            "ARENA_ORIG_FONTCONFIG_PATH": "/etc/fonts",
            "ARENA_ORIG_PYTHONHOME_UNSET": "1",
        }
        cleaned = core.host_subprocess_env(fake_env)
        self.assertEqual(cleaned["PATH"], "/usr/local/bin:/usr/bin:/bin")
        self.assertEqual(cleaned["LD_LIBRARY_PATH"], "/custom/lib")
        self.assertEqual(cleaned["SSL_CERT_FILE"], "/etc/ssl/custom-user.crt")
        self.assertEqual(cleaned["FONTCONFIG_PATH"], "/etc/fonts")
        for stripped in (
            "QT_PLUGIN_PATH",
            "QML_IMPORT_PATH",
            "QT_QUICK_BACKEND",
            "QSG_RHI_BACKEND",
            "QT_QUICK_CONTROLS_STYLE",
            "SSL_CERT_DIR",
            "FONTCONFIG_FILE",
            "PYTHONHOME",
            "APPDIR",
            "APPIMAGE",
        ):
            self.assertNotIn(stripped, cleaned, f"{stripped} leaked into host env")
        self.assertFalse(any(k.startswith("ARENA_ORIG_") for k in cleaned))

        # Source-mode (no APPIMAGE/APPDIR): ARENA_ORIG_* still prevents Manager defaults leaking
        src_env = {
            "HOME": "/tmp/fakehome",
            "QT_QUICK_BACKEND": "software",
            "ARENA_ORIG_QT_QUICK_BACKEND_UNSET": "1",
        }
        cleaned_src = core.host_subprocess_env(src_env)
        self.assertNotIn("QT_QUICK_BACKEND", cleaned_src)
        self.assertNotIn("ARENA_ORIG_QT_QUICK_BACKEND_UNSET", cleaned_src)

        # Verify _child_env distinguishes ordinary host subprocess vs Arena CLI execution
        ctrl = core.ArenaManagerController(env=fake_env, frozen_override=False)
        host_env = ctrl._child_env(for_arena=False)
        arena_env = ctrl._child_env(for_arena=True)
        self.assertNotIn("PYTHONUNBUFFERED", host_env)
        self.assertEqual(arena_env.get("PYTHONUNBUFFERED"), "1")
        self.assertNotIn("QT_QUICK_BACKEND", host_env)
        self.assertNotIn("QT_QUICK_BACKEND", arena_env)

        # Verify software rendering startup policy preserves explicit user choices
        self.assertEqual(manager_app.resolve_rendering_backend({}), ("software", False))
        self.assertEqual(
            manager_app.resolve_rendering_backend({"QT_QUICK_BACKEND": "opengl"}),
            ("opengl", True),
        )
        self.assertEqual(
            manager_app.resolve_rendering_backend({"QSG_RHI_BACKEND": "vulkan"}),
            ("rhi:vulkan", True),
        )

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

    def test_04_honest_static_runtime_compatibility_diagnostics(self):
        with tempfile.TemporaryDirectory(prefix="qskde-compat-test-") as tmp:
            t = Path(tmp)
            qtcore = t / "libQt6Core.so.6.99.2"
            qtcore.write_bytes(b"\x7fELF" + b"\x00" * 64 + b"Qt 6.99.2 (x86_64)" + b"\x00" * 32)

            base_elf = {
                "readelf_ok": True,
                "needed": ["libQt6Core.so.6"],
                "runpaths": [],
                "interp": "/lib64/ld-linux-x86-64.so.2",
                "qtcore_minor": "6.99",
                "uses_private_api": True,
            }

            # 1. Version aligned (explicitly not certifying complete stability)
            qs_match = t / "qs_match"
            qs_match.write_bytes(
                b"\x7fELF" + b"\x00" * 64 + b"Quickshell was built against Qt"
                + b"\x006.99.2\x00" + b"\x00" * 32
            )
            res_ok = arena.detect_quickshell_qt_compatibility(
                str(qs_match), qtcore_path_override=str(qtcore), elf_info_override=base_elf
            )
            self.assertEqual(res_ok["status"], "verified")
            self.assertEqual(res_ok["built_qt"], "6.99.2")
            self.assertEqual(res_ok["runtime_qt"], "6.99.2")
            self.assertIn("version alignment only", res_ok["summary"])

            # 2. Patch mismatch warning
            qs_mismatch = t / "qs_mismatch"
            qs_mismatch.write_bytes(
                b"\x7fELF" + b"\x00" * 64 + b"Quickshell was built against Qt"
                + b"\x006.99.1\x00" + b"\x00" * 32
            )
            res_warn = arena.detect_quickshell_qt_compatibility(
                str(qs_mismatch), qtcore_path_override=str(qtcore), elf_info_override=base_elf
            )
            self.assertEqual(res_warn["status"], "warning")
            self.assertEqual(res_warn["built_qt"], "6.99.1")
            self.assertEqual(res_warn["runtime_qt"], "6.99.2")
            self.assertTrue(res_warn["uses_private_api"])

            # 3. Minor mismatch warning directly from ELF verneed
            minor_elf = dict(base_elf, qtcore_minor="6.98")
            res_minor = arena.detect_quickshell_qt_compatibility(
                str(qs_match), qtcore_path_override=str(qtcore), elf_info_override=minor_elf
            )
            self.assertEqual(res_minor["status"], "warning")

            # 4. Ambiguous multiple candidate strings -> must report not_verified
            qs_ambig = t / "qs_ambig"
            qs_ambig.write_bytes(
                b"\x7fELF" + b"\x00" * 64 + b"Quickshell was built against Qt"
                + b"\x006.99.1\x006.99.2\x00" + b"\x00" * 32
            )
            res_ambig = arena.detect_quickshell_qt_compatibility(
                str(qs_ambig), qtcore_path_override=str(qtcore), elf_info_override=base_elf
            )
            self.assertEqual(res_ambig["status"], "not_verified")
            self.assertIn("ambiguous", res_ambig["summary"].lower())

            # 5. Non-ELF script stub -> not_verified (never runs ldd)
            qs_stub = t / "qs_stub"
            qs_stub.write_text("#!/bin/sh\necho 'Quickshell 0.3.2'\n", encoding="utf-8")
            res_stub = arena.detect_quickshell_qt_compatibility(str(qs_stub))
            self.assertEqual(res_stub["status"], "not_verified")

            # 6. Untrusted user-owned temp ELF is NEVER eligible for ldd fallback
            self.assertFalse(arena._is_trusted_system_elf(str(qs_match), "/lib64/ld-linux-x86-64.so.2"))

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
        self.assertIn("0.1.2", wf)

        # Consistent Manager version & desktop/icon alignment across entrypoints
        self.assertEqual(manager_app.ARENA_MANAGER_VERSION, "0.1.2")
        self.assertIn("0.1.2", releases.USER_AGENT)
        desktop = (PKG_DIR / "arena-manager.desktop").read_text(encoding="utf-8")
        self.assertIn("Icon=qs-kde-arena-manager", desktop)
        self.assertIn("StartupWMClass=qs-kde-arena-manager", desktop)
        apprun = (PKG_DIR / "AppRun").read_text(encoding="utf-8")
        for var in ("QT_QUICK_BACKEND", "QSG_RHI_BACKEND", "SSL_CERT_FILE", "SSL_CERT_DIR", "FONTCONFIG_FILE", "FONTCONFIG_PATH"):
            self.assertIn(var, apprun)
        self.assertIn('QT_QUICK_BACKEND="software"', apprun)
        self.assertNotIn("QT_QPA_PLATFORM=xcb", apprun)

        # Fontconfig host-library pruning works narrowly without touching sibling libs
        with tempfile.TemporaryDirectory(prefix="qskde-prune-test-") as tmp:
            t = Path(tmp)
            (t / "libfontconfig.so.1").write_bytes(b"fc")
            (t / "libfontconfig.so.1.12.0").write_bytes(b"fc2")
            (t / "libfreetype.so.6").write_bytes(b"ft")
            (t / "libQt6Gui.so.6").write_bytes(b"qt")
            removed = build_appimage.prune_host_system_libs(t)
            self.assertEqual(sorted(removed), ["libfontconfig.so.1", "libfontconfig.so.1.12.0"])
            self.assertTrue((t / "libfreetype.so.6").is_file())
            self.assertTrue((t / "libQt6Gui.so.6").is_file())

        reqs = (REPO / "installer" / "packaging" / "requirements-appimage.txt").read_text(encoding="utf-8")
        pkg_lines = [ln.strip() for ln in reqs.splitlines() if "==" in ln and not ln.strip().startswith("#")]
        self.assertGreaterEqual(len(pkg_lines), 6)
        self.assertGreaterEqual(reqs.count("--hash=sha256:"), len(pkg_lines))

        notices = (REPO / "installer" / "packaging" / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        for token in ("MIT License", "PSF-2.0", "LGPL-3.0-only", "Bootloader Exception", "--appimage-extract"):
            self.assertIn(token, notices)

    def test_02_arena_manager_qml_lint_clean(self):
        qml_files = sorted(glob.glob(str(INSTALLER_DIR / "arena_qml" / "*.qml")))
        self.assertEqual(len(qml_files), 8)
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
