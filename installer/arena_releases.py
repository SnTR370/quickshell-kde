#!/usr/bin/env python3
"""
Canonical GitHub release discovery, immutable tag->commit pinning, bounded HTTPS
archive download, and pre-install validation for QS-KDE Arena Manager.

Trust & safety contract:
- Contacts only canonical SnTR370/quickshell-kde over HTTPS with an explicit
  host allowlist, strict timeouts, redirect limits, and 50 MiB download cap.
- Filters out drafts and non-shell tool releases (`arena-manager-*`).
- Never compares versions via naive lexical sorting: uses official GitHub
  release metadata (`is_latest`, `published_at`) plus a structured numeric
  parser for QS-KDE's nonstandard release naming scheme.
- Resolves every selected tag to its immutable 40-hex commit SHA (peeling
  annotated tags) and never downloads unpinned `main` branch archives.
- Extracts into a private `0700` temp directory with traversal/symlink/device
  rejection, validates `release.json` + Arena compatibility, and never executes
  any downloaded script.
- Reports actual trust guarantees honestly without fabricating signatures or
  checksums for source-only shell releases.
"""

from dataclasses import dataclass, field
import json
import os
import re
import shutil
import ssl
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request

import arena_installer as arena

CANONICAL_OWNER = "SnTR370"
CANONICAL_REPO = "quickshell-kde"
CANONICAL_SLUG = f"{CANONICAL_OWNER}/{CANONICAL_REPO}"
DEFAULT_API_BASE = "https://api.github.com"
DEFAULT_CODELOAD_BASE = "https://codeload.github.com"
ALLOWED_HTTPS_HOSTS = frozenset(
    {
        "api.github.com",
        "github.com",
        "codeload.github.com",
        "objects.githubusercontent.com",
    }
)
EXCLUDED_TAG_PREFIXES = ("arena-manager-",)

API_TIMEOUT_SEC = 15
DOWNLOAD_TIMEOUT_SEC = 60
MAX_ARCHIVE_BYTES = 50 * 1024 * 1024  # 50 MiB compressed download cap
MAX_EXTRACTED_FILES = 4000
MAX_EXTRACTED_BYTES = 128 * 1024 * 1024  # 128 MiB extracted cap
MAX_REDIRECTS = 5
USER_AGENT = f"QS-KDE-Arena-Manager/{arena.INSTALLER_RELEASE}"

HEX40_RE = re.compile(r"^[0-9a-f]{40}$")


class ReleaseError(Exception):
    """Base error for release discovery, download, or pre-install validation."""


class ReleaseNetworkError(ReleaseError):
    """Network, TLS, timeout, HTTP, or GitHub rate-limit failure."""


class ReleaseValidationError(ReleaseError):
    """Downloaded archive or release metadata failed safety/compatibility checks."""


@dataclass
class ReleaseInfo:
    tag_name: str
    name: str
    body: str
    html_url: str
    published_at: str
    prerelease: bool
    draft: bool = False
    is_latest: bool = False
    commit_sha: str = ""
    assets_count: int = 0

    @property
    def display_title(self) -> str:
        return self.name.strip() or self.tag_name

    @property
    def status_label(self) -> str:
        if self.is_latest:
            return "Latest"
        if self.prerelease:
            return "Pre-release"
        return "Published"

    @property
    def published_date(self) -> str:
        if self.published_at and "T" in self.published_at:
            return self.published_at.split("T", 1)[0]
        return self.published_at or "unknown"


@dataclass
class ValidatedDownload:
    temp_dir: str
    source_dir: str
    release: ReleaseInfo
    commit_sha: str
    metadata: dict
    compatibility: dict
    archive_bytes: int
    trust_summary: str
    cleaned_up: bool = field(default=False, repr=False)

    def cleanup(self) -> None:
        if self.cleaned_up:
            return
        self.cleaned_up = True
        shutil.rmtree(self.temp_dir, ignore_errors=True)


def is_shell_release_tag(tag: str) -> bool:
    """Return True if tag belongs to QS-KDE shell releases (excluding standalone
    tooling releases such as `arena-manager-v*`)."""
    t = (tag or "").strip()
    if not t:
        return False
    lower = t.lower()
    return not any(lower.startswith(prefix) for prefix in EXCLUDED_TAG_PREFIXES)


def parse_qskde_release_key(tag: str) -> tuple:
    """Structured numeric comparison key for QS-KDE's nonstandard release
    naming history (never naive lexical comparison).

    Ordering across lines:
      0: v0.1.0-beta.1 (early 0.x semver pre-releases)
      1: a.b-0.01v, a.b-0.02v (unified dot-dashed alpha/beta line)
      2: ab.0.03v (leading-zero micro line with trailing 'v')
      3: ab.0.1, ab.0.2, ab.0.10, ab.1.0 (active ab.X.Y line)
      4: v1.0.0+ (stable semver >= 1.0)
    """
    t = (tag or "").strip()
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)\.?(\d+)?)?", t, re.I)
    if m:
        maj, minor, patch = int(m.group(1)), int(m.group(2)), int(m.group(3))
        pre_kind = (m.group(4) or "").lower()
        pre_num = int(m.group(5)) if m.group(5) else 0
        pre_rank = {"": 4, "rc": 3, "beta": 2, "alpha": 1}.get(pre_kind, 0)
        series = 4 if maj >= 1 else 0
        return (series, maj, minor, patch, pre_rank, pre_num, t)

    m = re.fullmatch(r"a\.b-(\d+)\.(\d+)v?", t, re.I)
    if m:
        return (1, int(m.group(1)), int(m.group(2)), 0, 0, 0, t)

    m = re.fullmatch(r"ab\.(\d+)\.0(\d+)v", t, re.I)
    if m:
        return (2, int(m.group(1)), int(m.group(2)), 0, 0, 0, t)

    m = re.fullmatch(r"ab\.(\d+)\.(\d+)(?:\.(\d+))?", t, re.I)
    if m:
        return (3, int(m.group(1)), int(m.group(2)), int(m.group(3) or 0), 0, 0, t)

    nums = tuple(int(x) for x in re.findall(r"\d+", t))
    return (0, *nums, t)


def sort_releases(releases: list) -> list:
    """Order published QS-KDE shell releases newest-first using official GitHub
    `is_latest` and `published_at` metadata, breaking ties with the structured
    numeric key."""
    eligible = [r for r in releases if not r.draft and is_shell_release_tag(r.tag_name)]
    return sorted(
        eligible,
        key=lambda r: (
            1 if r.is_latest else 0,
            r.published_at or "",
            parse_qskde_release_key(r.tag_name),
        ),
        reverse=True,
    )


def evaluate_update_status(
    installed_version: "str | None",
    target_release: "ReleaseInfo | None",
    all_releases: list,
) -> dict:
    """Compare installed version against a selected official release using
    official release metadata rather than naive lexical ordering."""
    if target_release is None:
        return {
            "state": "no-release",
            "label": "No release selected",
            "detail": "Refresh releases to load official QS-KDE builds from GitHub.",
            "can_install": False,
            "can_update": False,
        }
    if not installed_version:
        return {
            "state": "not-installed",
            "label": "Ready to install",
            "detail": f"QS-KDE is not installed yet. Official release {target_release.tag_name} is ready.",
            "can_install": True,
            "can_update": False,
        }
    if installed_version == target_release.tag_name:
        return {
            "state": "up-to-date",
            "label": "Installed (current)",
            "detail": f"Installed release {installed_version} matches {target_release.tag_name}.",
            "can_install": False,
            "can_update": False,
        }

    by_tag = {r.tag_name: r for r in all_releases}
    installed_rel = by_tag.get(installed_version)
    if installed_rel is not None:
        t_pub = target_release.published_at or ""
        i_pub = installed_rel.published_at or ""
        if t_pub > i_pub or (
            t_pub == i_pub
            and parse_qskde_release_key(target_release.tag_name)
            > parse_qskde_release_key(installed_version)
        ):
            return {
                "state": "update-available",
                "label": f"Update available ({target_release.tag_name})",
                "detail": (
                    f"Installed: {installed_version} ({installed_rel.published_date}) -> "
                    f"Selected: {target_release.tag_name} ({target_release.published_date})."
                ),
                "can_install": False,
                "can_update": True,
            }
        return {
            "state": "older-release",
            "label": f"Older release ({target_release.tag_name})",
            "detail": (
                f"Selected release {target_release.tag_name} ({target_release.published_date}) "
                f"precedes installed {installed_version} ({installed_rel.published_date})."
            ),
            "can_install": False,
            "can_update": True,
        }

    return {
        "state": "different-release",
        "label": f"Switch to {target_release.tag_name}",
        "detail": (
            f"Installed version '{installed_version}' is not listed among official "
            f"GitHub releases; you can switch to {target_release.tag_name}."
        ),
        "can_install": False,
        "can_update": True,
    }


def describe_trust_guarantees(tag_name: str, commit_sha: str = "") -> str:
    short = commit_sha[:10] if commit_sha else "resolved on download"
    return (
        f"Fetched over HTTPS from {CANONICAL_SLUG} GitHub Releases, pinned to tag "
        f"'{tag_name}' (commit {short}) — never an unpinned branch. "
        "The archive is checked for path safety and release.json identity, then installed "
        "by the bundled local Arena Installer without executing downloaded scripts. "
        "Cryptographic checksums/signatures are not published for QS-KDE source releases."
    )


def _validate_url(url: str, allowed_hosts: frozenset, allow_http_local: bool = False) -> urllib.parse.ParseResult:
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if allow_http_local and parsed.scheme == "http" and host in ("127.0.0.1", "localhost"):
        return parsed
    if parsed.scheme != "https":
        raise ReleaseNetworkError(f"Refusing non-HTTPS URL: {url!r}")
    if host not in allowed_hosts:
        raise ReleaseNetworkError(f"Refusing host {host!r} outside canonical GitHub allowlist.")
    return parsed


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed_hosts: frozenset, allow_http_local: bool = False):
        self._allowed_hosts = allowed_hosts
        self._allow_http_local = allow_http_local
        self._count = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self._count += 1
        if self._count > MAX_REDIRECTS:
            raise ReleaseNetworkError("Too many HTTP redirects while contacting GitHub.")
        resolved = urllib.parse.urljoin(req.full_url, newurl)
        _validate_url(resolved, self._allowed_hosts, self._allow_http_local)
        return super().redirect_request(req, fp, code, msg, headers, resolved)


class GitHubReleaseClient:
    """Bounded HTTPS client for official SnTR370/quickshell-kde releases."""

    def __init__(
        self,
        api_base: str = DEFAULT_API_BASE,
        codeload_base: str = DEFAULT_CODELOAD_BASE,
        owner: str = CANONICAL_OWNER,
        repo: str = CANONICAL_REPO,
        allowed_hosts: frozenset = ALLOWED_HTTPS_HOSTS,
        allow_http_local: bool = False,
        api_timeout: int = API_TIMEOUT_SEC,
        download_timeout: int = DOWNLOAD_TIMEOUT_SEC,
        max_archive_bytes: int = MAX_ARCHIVE_BYTES,
    ):
        self.api_base = api_base.rstrip("/")
        self.codeload_base = codeload_base.rstrip("/")
        self.owner = owner
        self.repo = repo
        self.allowed_hosts = frozenset(allowed_hosts)
        self.allow_http_local = allow_http_local
        self.api_timeout = api_timeout
        self.download_timeout = download_timeout
        self.max_archive_bytes = max_archive_bytes
        self._ssl_context = ssl.create_default_context()

    def _build_opener(self) -> urllib.request.OpenerDirector:
        handlers = [
            _SafeRedirectHandler(self.allowed_hosts, self.allow_http_local),
            urllib.request.HTTPSHandler(context=self._ssl_context),
        ]
        if self.allow_http_local:
            handlers.append(urllib.request.HTTPHandler())
        return urllib.request.build_opener(*handlers)

    def _request_json(self, url: str) -> object:
        _validate_url(url, self.allowed_hosts, self.allow_http_local)
        req = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": USER_AGENT,
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        opener = self._build_opener()
        try:
            with opener.open(req, timeout=self.api_timeout) as resp:
                raw = resp.read(2 * 1024 * 1024 + 1)
                if len(raw) > 2 * 1024 * 1024:
                    raise ReleaseNetworkError("GitHub API response exceeded 2 MiB safety limit.")
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 403 and exc.headers.get("X-RateLimit-Remaining") == "0":
                raise ReleaseNetworkError(
                    "GitHub API rate limit reached (HTTP 403). Wait a few minutes and retry."
                ) from exc
            raise ReleaseNetworkError(
                f"GitHub API returned HTTP {exc.code} for {url}: {exc.reason}"
            ) from exc
        except urllib.error.URLError as exc:
            raise ReleaseNetworkError(
                f"Network error contacting GitHub ({exc.reason}). Check your connection."
            ) from exc
        except TimeoutError as exc:
            raise ReleaseNetworkError("Timed out waiting for GitHub API response.") from exc
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            raise ReleaseNetworkError(f"Invalid response from GitHub API: {exc}") from exc

    def fetch_releases(self) -> list:
        list_url = f"{self.api_base}/repos/{self.owner}/{self.repo}/releases?per_page=30"
        latest_url = f"{self.api_base}/repos/{self.owner}/{self.repo}/releases/latest"
        data = self._request_json(list_url)
        if not isinstance(data, list):
            raise ReleaseNetworkError("Unexpected GitHub releases payload (expected list).")

        latest_tag = None
        try:
            latest_data = self._request_json(latest_url)
            if isinstance(latest_data, dict):
                cand = str(latest_data.get("tag_name") or "").strip()
                if is_shell_release_tag(cand):
                    latest_tag = cand
        except ReleaseNetworkError:
            latest_tag = None

        releases = []
        for entry in data:
            if not isinstance(entry, dict) or entry.get("draft"):
                continue
            tag = str(entry.get("tag_name") or "").strip()
            if not is_shell_release_tag(tag):
                continue
            try:
                arena.sanitize_version(tag)
            except arena.InstallerError:
                continue
            releases.append(
                ReleaseInfo(
                    tag_name=tag,
                    name=str(entry.get("name") or tag),
                    body=str(entry.get("body") or ""),
                    html_url=str(entry.get("html_url") or ""),
                    published_at=str(entry.get("published_at") or ""),
                    prerelease=bool(entry.get("prerelease")),
                    draft=False,
                    is_latest=(tag == latest_tag),
                    assets_count=len(entry.get("assets") or []),
                )
            )
        return sort_releases(releases)

    def resolve_tag_commit(self, tag_name: str) -> str:
        """Resolve an official tag to its immutable 40-hex commit SHA (peeling
        annotated tags). Never falls back to an unpinned branch."""
        arena.sanitize_version(tag_name)
        encoded = urllib.parse.quote(tag_name, safe="")
        ref_url = f"{self.api_base}/repos/{self.owner}/{self.repo}/git/ref/tags/{encoded}"
        ref_data = self._request_json(ref_url)
        if not isinstance(ref_data, dict) or not isinstance(ref_data.get("object"), dict):
            raise ReleaseValidationError(f"Could not resolve tag '{tag_name}' to a Git reference.")
        obj = ref_data["object"]
        obj_type = obj.get("type")
        obj_sha = str(obj.get("sha") or "").lower()
        if not HEX40_RE.fullmatch(obj_sha):
            raise ReleaseValidationError(f"Tag '{tag_name}' resolved to invalid SHA {obj_sha!r}.")

        hops = 0
        while obj_type == "tag" and hops < 3:
            hops += 1
            tag_url = f"{self.api_base}/repos/{self.owner}/{self.repo}/git/tags/{obj_sha}"
            tag_data = self._request_json(tag_url)
            if not isinstance(tag_data, dict) or not isinstance(tag_data.get("object"), dict):
                raise ReleaseValidationError(f"Could not peel annotated tag '{tag_name}'.")
            obj = tag_data["object"]
            obj_type = obj.get("type")
            obj_sha = str(obj.get("sha") or "").lower()
            if not HEX40_RE.fullmatch(obj_sha):
                raise ReleaseValidationError(f"Annotated tag '{tag_name}' peeled to invalid SHA {obj_sha!r}.")

        if obj_type != "commit":
            raise ReleaseValidationError(f"Tag '{tag_name}' resolves to {obj_type!r}, expected commit.")
        return obj_sha

    def download_and_validate_release(
        self,
        release: ReleaseInfo,
        on_progress=None,
        check_compatibility_fn=None,
    ) -> ValidatedDownload:
        if not isinstance(release, ReleaseInfo) or release.draft or not is_shell_release_tag(release.tag_name):
            raise ReleaseValidationError("Cannot download an unpublished or non-shell release.")

        commit_sha = release.commit_sha
        if not HEX40_RE.fullmatch(commit_sha):
            commit_sha = self.resolve_tag_commit(release.tag_name)
            release.commit_sha = commit_sha

        archive_url = f"{self.codeload_base}/{self.owner}/{self.repo}/tar.gz/{commit_sha}"
        _validate_url(archive_url, self.allowed_hosts, self.allow_http_local)

        temp_dir = tempfile.mkdtemp(prefix="qskde-arena-release-")
        os.chmod(temp_dir, 0o700)
        archive_path = os.path.join(temp_dir, f"{release.tag_name}-{commit_sha[:12]}.tar.gz")
        extract_dir = os.path.join(temp_dir, "extracted")
        os.makedirs(extract_dir, mode=0o700, exist_ok=True)

        try:
            archive_bytes = self._download_bounded(archive_url, archive_path, on_progress)
            _safe_extract_tarball(archive_path, extract_dir)
            os.unlink(archive_path)

            try:
                source_dir = arena.find_shell_root(extract_dir)
            except arena.InstallerError as exc:
                raise ReleaseValidationError(
                    f"Downloaded archive for {release.tag_name} lacks a valid QS-KDE shell root: {exc}"
                ) from exc

            rj_path = os.path.join(source_dir, "release.json")
            if not os.path.isfile(rj_path) or os.path.islink(rj_path):
                raise ReleaseValidationError(
                    f"Downloaded release {release.tag_name} is missing release.json; refusing unverified source."
                )
            try:
                with open(rj_path, "r", encoding="utf-8") as fh:
                    metadata = json.load(fh)
            except (OSError, json.JSONDecodeError) as exc:
                raise ReleaseValidationError(f"Invalid release.json in {release.tag_name}: {exc}") from exc

            if not isinstance(metadata, dict):
                raise ReleaseValidationError("release.json must be a JSON object.")

            declared = str(metadata.get("version") or "").strip()
            if declared != release.tag_name:
                raise ReleaseValidationError(
                    f"Release identity mismatch: GitHub tag is '{release.tag_name}', "
                    f"but release.json declares '{declared}'."
                )

            compat_fn = check_compatibility_fn or arena.check_compatibility
            try:
                compatibility = compat_fn(metadata, source_dir)
            except arena.InstallerError as exc:
                raise ReleaseValidationError(str(exc)) from exc

            return ValidatedDownload(
                temp_dir=temp_dir,
                source_dir=source_dir,
                release=release,
                commit_sha=commit_sha,
                metadata=metadata,
                compatibility=compatibility,
                archive_bytes=archive_bytes,
                trust_summary=describe_trust_guarantees(release.tag_name, commit_sha),
            )
        except Exception:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise

    def _download_bounded(self, url: str, dest_path: str, on_progress=None) -> int:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        opener = self._build_opener()
        try:
            with opener.open(req, timeout=self.download_timeout) as resp:
                clen_hdr = resp.headers.get("Content-Length")
                expected = int(clen_hdr) if (clen_hdr and clen_hdr.isdigit()) else None
                if expected is not None and expected > self.max_archive_bytes:
                    raise ReleaseValidationError(
                        f"Archive size ({expected} bytes) exceeds safety cap ({self.max_archive_bytes} bytes)."
                    )
                total = 0
                with open(dest_path, "wb") as out:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > self.max_archive_bytes:
                            raise ReleaseValidationError(
                                f"Download exceeded {self.max_archive_bytes // (1024 * 1024)} MiB safety limit."
                            )
                        out.write(chunk)
                        if on_progress is not None:
                            on_progress(total, expected)
                if total == 0:
                    raise ReleaseValidationError("Downloaded release archive is empty.")
                return total
        except urllib.error.HTTPError as exc:
            raise ReleaseNetworkError(f"Download failed (HTTP {exc.code}): {exc.reason}") from exc
        except urllib.error.URLError as exc:
            raise ReleaseNetworkError(f"Network error downloading archive: {exc.reason}") from exc
        except TimeoutError as exc:
            raise ReleaseNetworkError("Timed out downloading release archive.") from exc
        except ReleaseError:
            raise
        except OSError as exc:
            raise ReleaseNetworkError(f"I/O error downloading archive: {exc}") from exc


def _safe_extract_tarball(archive_path: str, dest_dir: str) -> None:
    """Safely extract a .tar.gz archive into dest_dir, rejecting path traversal,
    symlinks/hardlinks, special files, and archive bombs."""
    dest_real = os.path.realpath(dest_dir)
    try:
        tf = tarfile.open(archive_path, "r:gz")
    except (tarfile.TarError, OSError) as exc:
        raise ReleaseValidationError(f"Archive is not a valid gzip tarball: {exc}") from exc

    with tf:
        members = tf.getmembers()
        if len(members) > MAX_EXTRACTED_FILES:
            raise ReleaseValidationError(
                f"Archive contains too many entries ({len(members)} > {MAX_EXTRACTED_FILES})."
            )
        total_bytes = 0
        for member in members:
            name = member.name
            if not name or name.startswith("/") or "\x00" in name:
                raise ReleaseValidationError(f"Unsafe archive path: {name!r}")
            if ".." in name.replace("\\", "/").split("/"):
                raise ReleaseValidationError(f"Path traversal in archive entry: {name!r}")
            if member.issym() or member.islnk():
                raise ReleaseValidationError(f"Refusing symlink/hardlink in archive: {name!r}")
            if not (member.isdir() or member.isfile()):
                raise ReleaseValidationError(f"Refusing special file in archive: {name!r}")

            target = os.path.realpath(os.path.join(dest_real, name))
            if target != dest_real and not target.startswith(dest_real + os.sep):
                raise ReleaseValidationError(f"Archive entry escapes target directory: {name!r}")

            if member.isdir():
                os.makedirs(target, exist_ok=True)
            elif member.isfile():
                total_bytes += member.size
                if total_bytes > MAX_EXTRACTED_BYTES:
                    raise ReleaseValidationError(
                        f"Extracted archive exceeds {MAX_EXTRACTED_BYTES // (1024 * 1024)} MiB safety cap."
                    )
                os.makedirs(os.path.dirname(target), exist_ok=True)
                src = tf.extractfile(member)
                if src is None:
                    raise ReleaseValidationError(f"Could not read archive entry {name!r}.")
                with src, open(target, "wb") as out:
                    shutil.copyfileobj(src, out, length=65536)
                os.chmod(target, (member.mode & 0o755) | 0o600)
