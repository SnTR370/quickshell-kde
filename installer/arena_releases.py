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
import html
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

# Standard read-only Linux system CA trust-store locations probed when
# OpenSSL's compile-time OPENSSLDIR (e.g. Ubuntu /usr/lib/ssl inside an
# AppImage) does not exist on the target distribution (e.g. Arch /etc/ssl).
SYSTEM_CA_BUNDLE_PATHS = (
    "/etc/ssl/certs/ca-certificates.crt",                  # Arch, Debian, Ubuntu, Alpine, Gentoo, Void
    "/etc/pki/tls/certs/ca-bundle.crt",                    # Fedora, RHEL, Rocky, Alma
    "/etc/ssl/ca-bundle.pem",                              # openSUSE
    "/etc/ssl/cert.pem",                                   # Arch, Alpine, BSD-style symlink
    "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem",   # Fedora/RHEL p11-kit extracted
    "/etc/ca-certificates/extracted/tls-ca-bundle.pem",    # Arch p11-kit extracted
)
SYSTEM_CA_DIR_PATHS = (
    "/etc/ssl/certs",
    "/etc/pki/tls/certs",
)
_OPENSSL_HASHED_CERT_RE = re.compile(r"^[0-9a-fA-F]{8}\.\d+$")

API_TIMEOUT_SEC = 15
DOWNLOAD_TIMEOUT_SEC = 60
MAX_ARCHIVE_BYTES = 50 * 1024 * 1024  # 50 MiB compressed download cap
MAX_EXTRACTED_FILES = 4000
MAX_EXTRACTED_BYTES = 128 * 1024 * 1024  # 128 MiB extracted cap
MAX_REDIRECTS = 5
RELEASES_PER_PAGE = 100
MAX_RELEASE_PAGES = 10  # Up to 1,000 releases so growing Manager releases never hide QS-KDE releases
USER_AGENT = "QS-KDE-Arena-Manager/0.1.2"

HEX40_RE = re.compile(r"^[0-9a-f]{40}$")


class ReleaseError(Exception):
    """Base error for release discovery, download, or pre-install validation."""


class ReleaseNetworkError(ReleaseError):
    """Network connectivity, DNS, or timeout failure."""


class ReleaseTLSError(ReleaseNetworkError):
    """TLS certificate verification, hostname check, or CA trust-store failure."""


class ReleaseAPIError(ReleaseNetworkError):
    """GitHub API HTTP error or rate-limit failure."""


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
    def channel(self) -> str:
        return classify_shell_channel(self)[1]

    @property
    def channel_label(self) -> str:
        return classify_shell_channel(self)[2]

    @property
    def is_development_preview(self) -> bool:
        return self.channel != "stable"

    @property
    def status_label(self) -> str:
        if self.is_latest:
            return "Recommended"
        ch = self.channel
        if ch == "stable":
            return "Stable"
        if ch == "alpha-beta":
            return "Development Preview"
        return "Pre-release"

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

    m = re.fullmatch(
        r"ab\.(\d+)\.(\d+)(?:\.(\d+))?(?:-(alpha|beta|rc)\.?(\d+)?)?",
        t,
        re.I,
    )
    if m:
        pre_kind = (m.group(4) or "").lower()
        pre_num = int(m.group(5)) if m.group(5) else 0
        pre_rank = {"": 4, "rc": 3, "beta": 2, "alpha": 1}.get(pre_kind, 0)
        return (
            3,
            int(m.group(1)),
            int(m.group(2)),
            int(m.group(3) or 0),
            pre_rank,
            pre_num,
            t,
        )

    nums = tuple(int(x) for x in re.findall(r"\d+", t))
    return (0, *nums, t)


def classify_shell_channel(rel: ReleaseInfo) -> "tuple[int, str, str]":
    """Classify a QS-KDE shell release into an honest release channel tier:

      - Tier 2 ("stable", "Stable"):
          Future stable semver releases (`v1.0.0+` with no pre-release suffix
          and `prerelease=False`).
      - Tier 1 ("alpha-beta", "Development Preview"):
          Published alpha-beta milestone releases (`ab.0.1`, `ab.0.2`, ...)
          with no `-rc`/`-alpha`/`-beta` candidate suffix, regardless of
          GitHub's `prerelease` checkbox so an older non-prerelease `ab.0.1`
          never traps users away from a newer `ab.0.2` development preview.
      - Tier 0 ("prerelease", "Pre-release"):
          Experimental candidates (`ab.0.2-rc1`, `v1.0.0-rc1`) and early
          pre-milestone tags (`ab.0.03v`, `a.b-0.02v`, `v0.1.0-beta.1`).
    """
    key = parse_qskde_release_key(rel.tag_name)
    series = key[0] if len(key) >= 1 else 0
    pre_rank = key[4] if len(key) >= 6 else 0

    if series >= 4 and pre_rank == 4 and not rel.prerelease:
        return (2, "stable", "Stable")
    if series == 3 and pre_rank == 4:
        return (1, "alpha-beta", "Development Preview")
    return (0, "prerelease", "Pre-release")


def select_recommended_shell_release(releases: list) -> "ReleaseInfo | None":
    """Select the recommended QS-KDE shell release exclusively from eligible
    published shell releases, completely independent of GitHub's repository-
    wide `/releases/latest` endpoint (which may point to Arena Manager).

    Ranking precedence:
      1. Release channel tier: Stable (`v1.0.0+`, non-prerelease) >
         published alpha-beta milestone (`ab.X.Y`, regardless of GitHub's
         prerelease flag) > experimental candidate / legacy pre-release.
      2. Highest structured `parse_qskde_release_key(tag_name)` (never naive
         lexical sorting).
      3. Newest `published_at` timestamp as tie-breaker.
    """
    eligible = [r for r in releases if not r.draft and is_shell_release_tag(r.tag_name)]
    if not eligible:
        return None
    return max(
        eligible,
        key=lambda r: (
            classify_shell_channel(r)[0],
            parse_qskde_release_key(r.tag_name),
            r.published_at or "",
        ),
    )


def sort_releases(releases: list) -> list:
    """Order published QS-KDE shell releases with the recommended shell release
    first, followed by newest-first ordering by `published_at` and structured
    numeric key — independent of GitHub's repository-level Latest."""
    eligible = [r for r in releases if not r.draft and is_shell_release_tag(r.tag_name)]
    recommended = select_recommended_shell_release(eligible)
    rec_tag = recommended.tag_name if recommended is not None else None
    for rel in eligible:
        rel.is_latest = bool(rec_tag and rel.tag_name == rec_tag)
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
            "detail": f"QS-KDE is not installed yet. Official release {target_release.tag_name} ({target_release.channel_label}) is ready.",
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
        t_key = parse_qskde_release_key(target_release.tag_name)
        i_key = parse_qskde_release_key(installed_version)
        t_pub = target_release.published_at or ""
        i_pub = installed_rel.published_at or ""
        if t_key > i_key or (t_key == i_key and t_pub > i_pub):
            return {
                "state": "update-available",
                "label": f"Update available ({target_release.tag_name})",
                "detail": (
                    f"Installed: {installed_version} ({installed_rel.published_date}) -> "
                    f"Selected: {target_release.tag_name} ({target_release.channel_label}, {target_release.published_date})."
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


def _is_readable_ca_file(path: "str | None") -> bool:
    if not path:
        return False
    try:
        return os.path.isfile(path) and os.access(path, os.R_OK) and os.path.getsize(path) > 0
    except OSError:
        return False


def _dir_has_openssl_hashed_certs(path: "str | None") -> bool:
    """Return True when `path` is a readable directory containing at least one
    OpenSSL hashed CA symlink/file (`<8-hex>.<n>`). OpenSSL loads `capath`
    entries lazily during handshake, so `cert_store_stats()` stays 0 until use."""
    if not path or not os.path.isdir(path) or not os.access(path, os.R_OK):
        return False
    try:
        for entry in os.listdir(path):
            if _OPENSSL_HASHED_CERT_RE.fullmatch(entry):
                full = os.path.join(path, entry)
                if os.path.isfile(full) and os.access(full, os.R_OK):
                    return True
    except OSError:
        return False
    return False


def _new_strict_ssl_context() -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    if hasattr(ssl, "TLSVersion"):
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    if hasattr(ssl, "OP_NO_COMPRESSION"):
        ctx.options |= ssl.OP_NO_COMPRESSION
    return ctx


def build_verified_ssl_context(
    env: "dict | None" = None,
    bundle_candidates: tuple = SYSTEM_CA_BUNDLE_PATHS,
    dir_candidates: tuple = SYSTEM_CA_DIR_PATHS,
    default_verify_paths=None,
) -> "tuple[ssl.SSLContext, str]":
    """Construct a strict TLS client SSLContext (CERT_REQUIRED + check_hostname)
    backed by verified host CA certificates.

    Precedence:
      1. Explicit user SSL_CERT_FILE and/or SSL_CERT_DIR (fail closed if broken;
         never reject a valid SSL_CERT_DIR for lazy OpenSSL capath loading).
      2. OpenSSL compiled-in default verify paths (cafile / hashed capath).
      3. Standard Linux system CA bundle files (e.g. Arch
         /etc/ssl/certs/ca-certificates.crt).
      4. Standard Linux hashed CA directories (/etc/ssl/certs, /etc/pki/tls/certs).
    """
    src_env = os.environ if env is None else env
    explicit_file = (src_env.get("SSL_CERT_FILE") or "").strip()
    explicit_dir = (src_env.get("SSL_CERT_DIR") or "").strip()

    if explicit_file or explicit_dir:
        if explicit_file and not _is_readable_ca_file(explicit_file):
            raise ReleaseTLSError(
                f"Configured SSL_CERT_FILE is missing or unreadable: {explicit_file}"
            )
        if explicit_dir and (not os.path.isdir(explicit_dir) or not os.access(explicit_dir, os.R_OK)):
            raise ReleaseTLSError(
                f"Configured SSL_CERT_DIR is missing or unreadable: {explicit_dir}"
            )
        ctx = _new_strict_ssl_context()
        try:
            ctx.load_verify_locations(
                cafile=explicit_file or None,
                capath=explicit_dir or None,
            )
        except (ssl.SSLError, OSError) as exc:
            raise ReleaseTLSError(
                f"Failed to load configured TLS CA certificates: {exc}"
            ) from exc
        if explicit_file and ctx.cert_store_stats().get("x509_ca", 0) == 0:
            raise ReleaseTLSError(
                f"Configured SSL_CERT_FILE contains no valid CA certificates: {explicit_file}"
            )
        parts = []
        if explicit_file:
            parts.append(f"SSL_CERT_FILE={explicit_file}")
        if explicit_dir:
            parts.append(f"SSL_CERT_DIR={explicit_dir}")
        return ctx, ", ".join(parts)

    dvp = default_verify_paths if default_verify_paths is not None else ssl.get_default_verify_paths()
    if dvp is not None:
        if _is_readable_ca_file(getattr(dvp, "cafile", None)):
            ctx = _new_strict_ssl_context()
            try:
                ctx.load_verify_locations(cafile=dvp.cafile)
                if ctx.cert_store_stats().get("x509_ca", 0) > 0:
                    return ctx, f"OpenSSL default CA bundle ({dvp.cafile})"
            except (ssl.SSLError, OSError):
                pass
        if _dir_has_openssl_hashed_certs(getattr(dvp, "capath", None)):
            ctx = _new_strict_ssl_context()
            try:
                ctx.load_verify_locations(capath=dvp.capath)
                return ctx, f"OpenSSL default CA directory ({dvp.capath})"
            except (ssl.SSLError, OSError):
                pass

    for bundle in bundle_candidates:
        if not _is_readable_ca_file(bundle):
            continue
        ctx = _new_strict_ssl_context()
        try:
            ctx.load_verify_locations(cafile=bundle)
            if ctx.cert_store_stats().get("x509_ca", 0) > 0:
                return ctx, f"System CA bundle ({bundle})"
        except (ssl.SSLError, OSError):
            continue

    for cadir in dir_candidates:
        if not _dir_has_openssl_hashed_certs(cadir):
            continue
        ctx = _new_strict_ssl_context()
        try:
            ctx.load_verify_locations(capath=cadir)
            return ctx, f"System CA directory ({cadir})"
        except (ssl.SSLError, OSError):
            continue

    raise ReleaseTLSError(
        "No readable system CA certificate bundle or hashed CA directory was found "
        "(checked OpenSSL defaults and standard paths such as /etc/ssl/certs/ca-certificates.crt). "
        "Ensure ca-certificates is installed or set SSL_CERT_FILE / SSL_CERT_DIR."
    )


def _format_inline_markdown_safe(escaped_text: str, accent_color: str, code_bg: str) -> str:
    """Apply safe inline Markdown formatting to ALREADY HTML-escaped text.

    - Converts Markdown images `![alt](url)` to plain text `[Image: alt]` so
      no remote images or external resources can ever be fetched.
    - Allows clickable links ONLY for explicit `https://` URLs.
    """
    # 1. Neutralize Markdown images first so ![alt](url) never becomes a link or <img>
    def _img_sub(m):
        alt = m.group(1).strip() or "embedded image omitted"
        return f"[Image: {alt}]"

    out = re.sub(r"!\[([^\]]*)\]\([^)]+\)", _img_sub, escaped_text)

    # 2. Protect inline code spans before bold/italic/link substitution
    code_tokens = []

    def _code_sub(m):
        idx = len(code_tokens)
        code_tokens.append(
            f'<code style="background-color:{code_bg}; font-family:monospace;">&nbsp;{m.group(1)}&nbsp;</code>'
        )
        return f"\x00CODE{idx}\x00"

    out = re.sub(r"`([^`]+)`", _code_sub, out)

    # 3. Safe https-only Markdown links (rejects javascript:, file:, data:, http:)
    def _link_sub(m):
        label = m.group(1)
        url = m.group(2).strip()
        if url.startswith("https://") and not any(ch in url for ch in ('"', "'", "<", ">", " ")):
            return f'<a href="{url}" style="color:{accent_color}; text-decoration:underline;">{label}</a>'
        return label

    out = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _link_sub, out)

    # 4. Bold and italic
    out = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<i>\1</i>", out)

    for idx, snippet in enumerate(code_tokens):
        out = out.replace(f"\x00CODE{idx}\x00", snippet)
    return out


def render_safe_release_notes_html(markdown_text: str, dark: bool = True) -> str:
    """Convert GitHub Markdown release notes into safe, readable Qt RichText HTML.

    Security guarantees:
    - All input text is HTML-escaped before formatting, blocking raw `<script>`,
      `<img>`, `<iframe>`, `<style>`, or inline event handlers.
    - Markdown images are converted to plain text (zero automatic remote loads).
    - Only `https://` URLs are emitted as links.
    """
    text = (markdown_text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        muted = "#9aa7be" if dark else "#56647c"
        return f'<p style="color:{muted};">No release notes provided.</p>'

    fg = "#eef2f9" if dark else "#161d2b"
    muted = "#9aa7be" if dark else "#56647c"
    accent = "#4da3ff" if dark else "#1f78d8"
    code_bg = "#1f2636" if dark else "#e8eef7"
    border = "#2b354a" if dark else "#d5deec"

    blocks = []
    in_code = False
    code_lines = []
    list_kind = None  # "ul" | "ol"
    list_items = []

    def _flush_list():
        nonlocal list_kind, list_items
        if list_kind and list_items:
            tag = list_kind
            inner = "".join(f'<li style="margin-bottom:3px;">{item}</li>' for item in list_items)
            blocks.append(f'<{tag} style="margin-top:4px; margin-bottom:8px;">{inner}</{tag}>')
        list_kind = None
        list_items = []

    for raw_line in text.split("\n"):
        stripped = raw_line.strip()
        if stripped.startswith("```"):
            _flush_list()
            if in_code:
                escaped_code = html.escape("\n".join(code_lines), quote=True)
                blocks.append(
                    f'<pre style="background-color:{code_bg}; color:{fg}; '
                    f'padding:8px; margin-top:4px; margin-bottom:8px; '
                    f'font-family:monospace;">{escaped_code}</pre>'
                )
                code_lines = []
                in_code = False
            else:
                in_code = True
            continue

        if in_code:
            code_lines.append(raw_line)
            continue

        if not stripped:
            _flush_list()
            continue

        if re.fullmatch(r"[-*_]{3,}", stripped):
            _flush_list()
            blocks.append(f'<hr style="border-color:{border};"/>')
            continue

        m_head = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if m_head:
            _flush_list()
            level = len(m_head.group(1))
            size_px = {1: 16, 2: 14, 3: 13, 4: 12}[level]
            content = _format_inline_markdown_safe(
                html.escape(m_head.group(2).strip(), quote=True), accent, code_bg
            )
            blocks.append(
                f'<p style="font-size:{size_px}px; font-weight:bold; color:{fg}; '
                f'margin-top:10px; margin-bottom:4px;">{content}</p>'
            )
            continue

        m_ul = re.match(r"^[-*+]\s+(.*)$", stripped)
        if m_ul:
            if list_kind != "ul":
                _flush_list()
                list_kind = "ul"
            list_items.append(
                _format_inline_markdown_safe(
                    html.escape(m_ul.group(1).strip(), quote=True), accent, code_bg
                )
            )
            continue

        m_ol = re.match(r"^\d+\.\s+(.*)$", stripped)
        if m_ol:
            if list_kind != "ol":
                _flush_list()
                list_kind = "ol"
            list_items.append(
                _format_inline_markdown_safe(
                    html.escape(m_ol.group(1).strip(), quote=True), accent, code_bg
                )
            )
            continue

        if stripped.startswith(">"):
            _flush_list()
            quote_txt = stripped.lstrip(">").strip()
            content = _format_inline_markdown_safe(
                html.escape(quote_txt, quote=True), accent, code_bg
            )
            blocks.append(
                f'<p style="color:{muted}; margin-left:12px; margin-top:4px; margin-bottom:6px;">'
                f'<i>{content}</i></p>'
            )
            continue

        _flush_list()
        content = _format_inline_markdown_safe(html.escape(stripped, quote=True), accent, code_bg)
        blocks.append(f'<p style="color:{fg}; margin-top:2px; margin-bottom:6px;">{content}</p>')

    if in_code and code_lines:
        escaped_code = html.escape("\n".join(code_lines), quote=True)
        blocks.append(
            f'<pre style="background-color:{code_bg}; color:{fg}; padding:8px; '
            f'font-family:monospace;">{escaped_code}</pre>'
        )
    _flush_list()
    return f'<div style="color:{fg};">' + "".join(blocks) + "</div>"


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


def _parse_next_link(link_header: "str | None") -> "str | None":
    """Extract the RFC 8288 `rel="next"` URL from a GitHub HTTP Link header."""
    if not link_header:
        return None
    for part in link_header.split(","):
        segments = [s.strip() for s in part.split(";")]
        if not segments or not (segments[0].startswith("<") and segments[0].endswith(">")):
            continue
        url = segments[0][1:-1].strip()
        for param in segments[1:]:
            if re.fullmatch(r'rel\s*=\s*"?next"?', param, re.I):
                return url
    return None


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
        env: "dict | None" = None,
        ssl_context: "ssl.SSLContext | None" = None,
        bundle_candidates: tuple = SYSTEM_CA_BUNDLE_PATHS,
        dir_candidates: tuple = SYSTEM_CA_DIR_PATHS,
        releases_per_page: int = RELEASES_PER_PAGE,
        max_release_pages: int = MAX_RELEASE_PAGES,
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
        self.releases_per_page = max(1, min(100, int(releases_per_page)))
        self.max_release_pages = max(1, int(max_release_pages))
        self._env = env
        self._bundle_candidates = bundle_candidates
        self._dir_candidates = dir_candidates
        self._ssl_context = None
        self._ssl_source = ""
        self._ssl_error = ""
        if ssl_context is not None:
            self._ssl_context = ssl_context
            self._ssl_source = "custom SSLContext"
        else:
            # Never crash Manager startup if host CA discovery fails; store
            # the recoverable TLS error for Releases and Diagnostics views.
            self._refresh_ssl_context()

    def _refresh_ssl_context(self) -> None:
        try:
            ctx, src = build_verified_ssl_context(
                env=self._env,
                bundle_candidates=self._bundle_candidates,
                dir_candidates=self._dir_candidates,
            )
            self._ssl_context = ctx
            self._ssl_source = src
            self._ssl_error = ""
        except ReleaseTLSError as exc:
            self._ssl_context = None
            self._ssl_source = ""
            self._ssl_error = str(exc)

    def ssl_status(self) -> dict:
        return {
            "ok": self._ssl_context is not None,
            "source": self._ssl_source,
            "error": self._ssl_error,
        }

    def _ensure_ssl_context_for_url(self, url: str) -> "ssl.SSLContext | None":
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme == "http" and self.allow_http_local:
            return None
        if self._ssl_context is None:
            self._refresh_ssl_context()
        if self._ssl_context is None:
            raise ReleaseTLSError(
                self._ssl_error or "TLS trust store is unavailable; refusing unverified HTTPS connection."
            )
        return self._ssl_context

    def _build_opener(self, url: str) -> urllib.request.OpenerDirector:
        ctx = self._ensure_ssl_context_for_url(url)
        handlers = [_SafeRedirectHandler(self.allowed_hosts, self.allow_http_local)]
        if ctx is not None:
            handlers.append(urllib.request.HTTPSHandler(context=ctx))
        if self.allow_http_local:
            handlers.append(urllib.request.HTTPHandler())
        return urllib.request.build_opener(*handlers)

    def _request_json_with_headers(self, url: str) -> "tuple[object, object]":
        _validate_url(url, self.allowed_hosts, self.allow_http_local)
        req = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": USER_AGENT,
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        opener = self._build_opener(url)
        try:
            with opener.open(req, timeout=self.api_timeout) as resp:
                raw = resp.read(2 * 1024 * 1024 + 1)
                if len(raw) > 2 * 1024 * 1024:
                    raise ReleaseAPIError("GitHub API response exceeded 2 MiB safety limit.")
                return json.loads(raw.decode("utf-8")), resp.headers
        except urllib.error.HTTPError as exc:
            if exc.code == 403 and exc.headers.get("X-RateLimit-Remaining") == "0":
                raise ReleaseAPIError(
                    "GitHub API rate limit reached (HTTP 403). Wait a few minutes and retry."
                ) from exc
            raise ReleaseAPIError(
                f"GitHub API returned HTTP {exc.code} for {url}: {exc.reason}"
            ) from exc
        except ssl.SSLError as exc:
            raise ReleaseTLSError(
                f"TLS certificate verification failed while contacting GitHub: {exc}"
            ) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, ssl.SSLError):
                raise ReleaseTLSError(
                    f"TLS certificate verification failed while contacting GitHub: {exc.reason}"
                ) from exc
            raise ReleaseNetworkError(
                f"Network error contacting GitHub ({exc.reason}). Check your connection."
            ) from exc
        except TimeoutError as exc:
            raise ReleaseNetworkError("Timed out waiting for GitHub API response.") from exc
        except ReleaseError:
            raise
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            raise ReleaseAPIError(f"Invalid response from GitHub API: {exc}") from exc

    def _request_json(self, url: str) -> object:
        data, _headers = self._request_json_with_headers(url)
        return data

    def fetch_releases(self) -> list:
        """Fetch eligible published QS-KDE shell releases across paginated
        GitHub release pages without calling `/releases/latest`.

        Following bounded `Link: rel="next"` pagination ensures growing numbers
        of `arena-manager-*` releases never hide older eligible QS-KDE shell
        releases behind page 1.
        """
        next_url = (
            f"{self.api_base}/repos/{self.owner}/{self.repo}"
            f"/releases?per_page={self.releases_per_page}"
        )
        seen_urls = set()
        seen_tags = set()
        releases = []
        pages = 0

        while next_url and pages < self.max_release_pages:
            if next_url in seen_urls:
                break
            seen_urls.add(next_url)
            pages += 1

            data, headers = self._request_json_with_headers(next_url)
            if not isinstance(data, list):
                raise ReleaseNetworkError("Unexpected GitHub releases payload (expected list).")

            for entry in data:
                if not isinstance(entry, dict) or entry.get("draft"):
                    continue
                tag = str(entry.get("tag_name") or "").strip()
                if not is_shell_release_tag(tag) or tag in seen_tags:
                    continue
                try:
                    arena.sanitize_version(tag)
                except arena.InstallerError:
                    continue
                seen_tags.add(tag)
                releases.append(
                    ReleaseInfo(
                        tag_name=tag,
                        name=str(entry.get("name") or tag),
                        body=str(entry.get("body") or ""),
                        html_url=str(entry.get("html_url") or ""),
                        published_at=str(entry.get("published_at") or ""),
                        prerelease=bool(entry.get("prerelease")),
                        draft=False,
                        is_latest=False,
                        assets_count=len(entry.get("assets") or []),
                    )
                )

            link_hdr = headers.get("Link") if headers is not None else None
            cand_next = _parse_next_link(link_hdr)
            if cand_next:
                resolved = urllib.parse.urljoin(next_url, cand_next)
                _validate_url(resolved, self.allowed_hosts, self.allow_http_local)
                next_url = resolved
            else:
                next_url = None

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
        opener = self._build_opener(url)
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
            raise ReleaseAPIError(f"Download failed (HTTP {exc.code}): {exc.reason}") from exc
        except ssl.SSLError as exc:
            raise ReleaseTLSError(
                f"TLS certificate verification failed downloading archive: {exc}"
            ) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, ssl.SSLError):
                raise ReleaseTLSError(
                    f"TLS certificate verification failed downloading archive: {exc.reason}"
                ) from exc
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
