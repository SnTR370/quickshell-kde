#!/usr/bin/env python3
"""quickshell-kde arena installer — secure transactional per-user installer.

Installs a frozen release of quickshell-kde from a local checkout or a
tar archive into versioned directories under
``$XDG_DATA_HOME/quickshell-kde/releases/<version>/`` and maintains an
atomic ``current`` symlink plus a small launcher at
``~/.local/bin/quickshell-kde``.

Design rules (see installer/README.md for the full contract):

* Transactional: content is staged in ``releases/.staging-*`` and only
  activated with atomic renames. The symlink swap is the commit point;
  any failure before it rolls the new release back and leaves the
  previously working release intact.
* Ownership-tracked: a JSON manifest records every path the installer
  owns. Uninstall removes only those paths, after re-validating each
  one. User configuration (``~/.config/quickshell-kde``) is never
  touched.
* No privilege, no network, no remote scripts. Missing dependencies are
  reported with actionable diagnostics (``doctor``).

Python 3.9+, standard library only.
"""

from __future__ import annotations

import argparse
import errno
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid

APP_NAME = "quickshell-kde"
SCHEMA_VERSION = 1
RELEASE_MARKER = ".quickshell-kde-release"
MANIFEST_NAME = "manifest.json"
JOURNAL_NAME = ".transaction.json"
LOCK_NAME = ".lock"
STAGING_PREFIX = ".staging-"
TRASH_DIR = ".trash"
CURRENT_NAME = "current"
LAUNCHER_NAME = "quickshell-kde"
AUTOSTART_NAME = "quickshell-kde.desktop"
# Ownership tag embedded in generated files. Kept stable across installer
# releases on purpose: bumping it would make v0.1 launchers look "foreign"
# to a v0.2 uninstall. Feature/version identity lives in INSTALLER_RELEASE.
INSTALLER_TAG = "arena-installer-v1"
INSTALLER_RELEASE = "0.2"

# Documented runtime floor (docs/INSTALLATION.md, README "Get started").
QUICKSHELL_MIN_VERSION = "0.3.2"
QT6_MIN_VERSION = "6.6"
BRIDGE_PLUGIN_SO = "libkwineventbridgeplugin.so"
BRIDGE_LIBRARY_SO = "libkwineventbridge.so"
BRIDGE_REL_DIR = os.path.join("services", "kwin", "bridge")

# Development-only trees/files that never belong in a runtime release.
# Top-level names are matched only at the source root; the nested rules
# below catch test artifacts and docs that live beside runtime code.
TOP_LEVEL_SOURCE_EXCLUDES = {
    ".git",
    ".github",
    ".rig",
    ".build-venv",
    ".build-tools",
    "dist-appimage",
    "__pycache__",
    "tests",
    "tools",
    "docs",
    "installer",
    # Top-level project documentation and developer scripts.
    "README.md",
    "README.tr.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "DEVELOPMENT.md",
    "AGENTS.md",
    "CLAUDE.md",
    "ATTRIBUTION.md",
    ".gitignore",
    ".gitattributes",
    "install.sh",
}
NESTED_SOURCE_EXCLUDES = {
    ".git",
    ".rig",
    "__pycache__",
    ".gitignore",
    ".gitattributes",
}
# Kept for callers that reason about the flat exclusion set.
SOURCE_EXCLUDES = TOP_LEVEL_SOURCE_EXCLUDES | NESTED_SOURCE_EXCLUDES


def is_excluded_source(rel_path: str) -> bool:
    """Whether a source-relative path is development/test/doc noise that
    must not be shipped in a runtime release. Runtime assets (QML, JS,
    Python helpers, bridge sources/headers and built .so files) are
    preserved."""
    parts = rel_path.replace("\\", "/").split("/")
    if parts[0] in TOP_LEVEL_SOURCE_EXCLUDES:
        return True
    name = parts[-1]
    if name in NESTED_SOURCE_EXCLUDES:
        return True
    if name.endswith((".pyc", ".pyo")):
        return True
    if name.endswith(".md"):
        return True
    if name.startswith("test_") and name.endswith(".py"):
        return True
    if name.startswith("tst_") and name.endswith(".qml"):
        return True
    return False

VERSION_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}")

# Exit codes
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_SAFETY = 2
EXIT_DOCTOR = 3


class InstallerError(Exception):
    """Fatal, user-facing error. `code` is the process exit status."""

    def __init__(self, message: str, code: int = EXIT_ERROR):
        super().__init__(message)
        self.code = code


class SafetyError(InstallerError):
    """A request was rejected by a safety check."""

    def __init__(self, message: str):
        super().__init__(message, code=EXIT_SAFETY)


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------


class Paths:
    """Resolved, validated installation paths for one environment."""

    def __init__(self, env: dict):
        home = env.get("HOME") or ""
        if not home:
            raise InstallerError("HOME is not set; cannot install per-user.")
        home = os.path.abspath(home)
        if home == os.path.abspath(os.sep):
            raise SafetyError("HOME points at the filesystem root; refusing.")

        data_home = env.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")
        if not os.path.isabs(data_home):
            raise SafetyError(
                f"XDG_DATA_HOME={data_home!r} is not an absolute path; refusing."
            )
        data_home = os.path.abspath(data_home)
        if data_home == os.path.abspath(os.sep):
            raise SafetyError("XDG_DATA_HOME points at the filesystem root; refusing.")

        self.home = home
        self.data_home = data_home
        self.data_root = os.path.join(data_home, APP_NAME)
        self.releases_dir = os.path.join(self.data_root, "releases")
        self.trash_dir = os.path.join(self.data_root, TRASH_DIR)
        self.current = os.path.join(self.data_root, CURRENT_NAME)
        self.manifest = os.path.join(self.data_root, MANIFEST_NAME)
        self.lock = os.path.join(self.data_root, LOCK_NAME)
        self.bin_dir = os.path.join(home, ".local", "bin")
        self.launcher = os.path.join(self.bin_dir, LAUNCHER_NAME)

        config_home = env.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
        if not os.path.isabs(config_home):
            config_home = os.path.join(home, ".config")
        self.config_home = os.path.abspath(config_home)
        self.user_config_dir = os.path.join(self.config_home, APP_NAME)
        self.autostart_dir = os.path.join(self.config_home, "autostart")
        self.autostart = os.path.join(self.autostart_dir, AUTOSTART_NAME)

        state_home = env.get("XDG_STATE_HOME") or os.path.join(home, ".local", "state")
        if not os.path.isabs(state_home):
            state_home = os.path.join(home, ".local", "state")
        self.state_home = os.path.abspath(state_home)
        self.user_state_dir = os.path.join(self.state_home, APP_NAME)

        if self.data_root in (home, data_home):
            raise SafetyError(
                f"installation root {self.data_root} collides with HOME or "
                "XDG_DATA_HOME; refusing."
            )
        self._reject_managed_symlinks()

    def _reject_managed_symlinks(self) -> None:
        """The managed tree must not be reachable through symlinks placed
        at the paths we own: that is how a deletion could escape the
        installation root. `current` is exempt — it is our own symlink —
        unless it points somewhere outside releases/."""
        for path in (self.data_root, self.releases_dir, self.trash_dir):
            if os.path.islink(path):
                raise SafetyError(
                    f"{path} is a symlink; the installer refuses to manage "
                    "paths it does not fully own. Remove the symlink manually "
                    "if it was not created by the arena installer."
                )
        if os.path.islink(self.current):
            target = os.readlink(self.current)
            if not target.startswith("releases" + os.sep):
                raise SafetyError(
                    f"{self.current} is a symlink to {target!r}, which is not "
                    "an installer-managed release; refusing."
                )

    def release_path(self, version: str) -> str:
        return os.path.join(self.releases_dir, version)

    def source_inside_installation(self, source_dir: str) -> bool:
        root = os.path.realpath(self.data_root)
        real = os.path.realpath(source_dir)
        return real == root or real.startswith(root + os.sep)


# ---------------------------------------------------------------------------
# Manifest
# ---------------------------------------------------------------------------


def new_manifest() -> dict:
    return {
        "schema": SCHEMA_VERSION,
        "app": APP_NAME,
        "installer": INSTALLER_TAG,
        "installer_release": INSTALLER_RELEASE,
        "current": None,
        "previous": None,
        "releases": {},
        "owned": {},
    }


def load_manifest(paths: Paths) -> dict:
    try:
        with open(paths.manifest, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        raise InstallerError(
            f"no installation manifest at {paths.manifest}; nothing is "
            "installed (or the installation is corrupt). Run 'install' first."
        )
    except (OSError, json.JSONDecodeError) as exc:
        raise InstallerError(f"cannot read manifest {paths.manifest}: {exc}")
    if not isinstance(data, dict) or data.get("app") != APP_NAME:
        raise InstallerError(
            f"{paths.manifest} is not a quickshell-kde installer manifest."
        )
    if data.get("schema") != SCHEMA_VERSION:
        raise InstallerError(
            f"manifest schema {data.get('schema')!r} is not supported "
            f"(expected {SCHEMA_VERSION})."
        )
    data.setdefault("releases", {})
    data.setdefault("owned", {})
    return data


def save_manifest(paths: Paths, manifest: dict) -> None:
    manifest["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    tmp = f"{paths.manifest}.tmp-{uuid.uuid4().hex[:8]}"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, indent=2, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, paths.manifest)
    except OSError as exc:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise InstallerError(f"cannot write manifest {paths.manifest}: {exc}")


# ---------------------------------------------------------------------------
# Transaction journal
# ---------------------------------------------------------------------------
#
# The durable commit boundary is manifest persistence (save_manifest). A
# journal written before any destructive filesystem mutation lets recovery
# tell an uncommitted transaction apart from a committed one: the manifest
# records the committed transaction id, so a journal whose id matches the
# manifest is committed and must be honored, while a journal whose id does
# not match is uncommitted and must be rolled back to the committed
# generation.


def journal_path(paths: Paths) -> str:
    return os.path.join(paths.data_root, JOURNAL_NAME)


def _validate_journal(data: object, path: str) -> dict:
    """Validate a loaded journal before it can drive any mutation."""
    if not isinstance(data, dict):
        raise InstallerError(
            f"invalid transaction journal {path}: expected a JSON object"
        )
    if data.get("app") != APP_NAME:
        raise InstallerError(
            f"invalid transaction journal {path}: app is "
            f"{data.get('app')!r}, expected {APP_NAME!r}"
        )
    if data.get("schema") != SCHEMA_VERSION:
        raise InstallerError(
            f"invalid transaction journal {path}: unsupported schema "
            f"{data.get('schema')!r} (expected {SCHEMA_VERSION})"
        )
    txid = data.get("txid")
    if not isinstance(txid, str) or not txid.strip():
        raise InstallerError(
            f"invalid transaction journal {path}: missing or invalid txid"
        )
    op = data.get("op")
    if op not in ("install", "update", "deactivate"):
        raise InstallerError(
            f"invalid transaction journal {path}: unsupported op {op!r}"
        )
    version = data.get("version")
    if version is not None and (
        not isinstance(version, str) or not VERSION_RE.fullmatch(version)
    ):
        raise InstallerError(
            f"invalid transaction journal {path}: invalid version {version!r}"
        )
    if op in ("install", "update"):
        if version is None:
            raise InstallerError(
                f"invalid transaction journal {path}: {op} requires a version"
            )
        previous = data.get("previous_current")
        if previous is not None and (
            not isinstance(previous, str) or not VERSION_RE.fullmatch(previous)
        ):
            raise InstallerError(
                f"invalid transaction journal {path}: invalid previous_current "
                f"{previous!r}"
            )
        for field in ("had_target", "launcher_was_owned", "autostart_was_owned"):
            if not isinstance(data.get(field), bool):
                raise InstallerError(
                    f"invalid transaction journal {path}: field {field!r} "
                    "must be a boolean"
                )
        backup = data.get("backup")
        if backup is not None and (
            not isinstance(backup, str) or not os.path.isabs(backup)
        ):
            raise InstallerError(
                f"invalid transaction journal {path}: backup must be an "
                "absolute path or null"
            )
        if data["had_target"] and not backup:
            raise InstallerError(
                f"invalid transaction journal {path}: had_target is true but "
                "backup is missing"
            )
        if not data["had_target"] and backup is not None:
            raise InstallerError(
                f"invalid transaction journal {path}: had_target is false but "
                "backup is set"
            )
    elif op == "deactivate":
        if not isinstance(data.get("preferred"), bool):
            raise InstallerError(
                f"invalid transaction journal {path}: field 'preferred' must "
                "be a boolean"
            )
    return data


def load_journal(paths: Paths) -> "dict | None":
    """Return the pending transaction journal, or None when there is none.

    A malformed, unreadable, foreign or schema-invalid journal is an error,
    not an absent journal: silently treating it as absent would let the next
    command overwrite unresolved transaction evidence. The invalid file is
    never modified here."""
    path = journal_path(paths)
    if os.path.islink(path):
        raise InstallerError(
            f"invalid transaction journal {path}: it is a symlink; refusing "
            "to read it"
        )
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = fh.read()
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as exc:
        raise InstallerError(
            f"invalid transaction journal {path}: cannot read: {exc}"
        )
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise InstallerError(
            f"invalid transaction journal {path}: malformed JSON: {exc}"
        )
    return _validate_journal(data, path)


def write_journal(paths: Paths, journal: dict) -> None:
    path = journal_path(paths)
    tmp = f"{path}.tmp-{uuid.uuid4().hex[:8]}"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(journal, fh, indent=2, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except OSError as exc:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise InstallerError(f"cannot write transaction journal {path}: {exc}")


def clear_journal(paths: Paths) -> None:
    """Remove the transaction journal. Missing is fine; any other failure is
    an error so recovery never reports convergence while evidence survives."""
    path = journal_path(paths)
    try:
        os.unlink(path)
    except (FileNotFoundError, NotADirectoryError):
        return
    except OSError as exc:
        raise InstallerError(f"cannot clear transaction journal {path}: {exc}")
    if os.path.lexists(path):
        raise InstallerError(f"cannot clear transaction journal {path}")


def reclaim_trash(paths: Paths) -> "tuple[list, list]":
    """Remove installer-owned release trees parked in .trash (marker
    validated). Foreign files, symlinks and non-installer directories are
    kept. Returns (removed, failures)."""
    removed = []
    failures = []
    if os.path.islink(paths.trash_dir):
        return removed, [f"refusing to reclaim {paths.trash_dir}: it is a symlink"]
    if not os.path.isdir(paths.trash_dir):
        return removed, failures
    for name in sorted(os.listdir(paths.trash_dir)):
        candidate = os.path.join(paths.trash_dir, name)
        if os.path.islink(candidate) or not os.path.isdir(candidate):
            continue
        try:
            read_release_marker(candidate)
        except InstallerError:
            continue
        try:
            safe_rmtree(candidate, paths.trash_dir)
            removed.append(candidate)
        except (SafetyError, InstallerError, OSError) as exc:
            failures.append(f"cannot reclaim {candidate}: {exc}")
    return removed, failures


# ---------------------------------------------------------------------------
# Locking
# ---------------------------------------------------------------------------
# Locking
# ---------------------------------------------------------------------------


class InstallerLock:
    """Exclusive, advisory whole-installation lock (flock)."""

    def __init__(self, paths: Paths, create: bool = True):
        self.paths = paths
        self.fd = None
        self.create = create

    def __enter__(self) -> "InstallerLock":
        if self.create:
            try:
                os.makedirs(self.paths.data_root, exist_ok=True)
            except OSError as exc:
                raise InstallerError(
                    f"cannot create installation root {self.paths.data_root}: {exc}"
                )
        elif not os.path.isdir(self.paths.data_root):
            # Read-only commands must not create state just to take a lock.
            raise InstallerError(
                f"no installation found at {self.paths.data_root}; "
                "run 'install' first."
            )
        try:
            self.fd = os.open(self.paths.lock, os.O_CREAT | os.O_RDWR, 0o600)
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if self.fd is not None:
                os.close(self.fd)
                self.fd = None
            if exc.errno in (errno.EACCES, errno.EAGAIN):
                raise InstallerError(
                    "another arena installer process is already running "
                    f"(lock held on {self.paths.lock})."
                )
            raise InstallerError(f"cannot acquire installer lock: {exc}")
        return self

    def __exit__(self, *exc) -> None:
        if self.fd is not None:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_UN)
            finally:
                os.close(self.fd)
                self.fd = None


# ---------------------------------------------------------------------------
# Source handling
# ---------------------------------------------------------------------------


def sanitize_version(version: str) -> str:
    if not VERSION_RE.fullmatch(version):
        raise SafetyError(
            f"invalid version {version!r}: must match "
            "[A-Za-z0-9][A-Za-z0-9._+-]{0,63} (no slashes, no leading dot)."
        )
    return version


def detect_version(source_dir: str, explicit: "str | None") -> str:
    """Version precedence: --version, source release.json, git describe,
    timestamped fallback."""
    if explicit:
        return sanitize_version(explicit)
    release_json = os.path.join(source_dir, "release.json")
    if os.path.isfile(release_json) and not os.path.islink(release_json):
        try:
            with open(release_json, "r", encoding="utf-8") as fh:
                value = json.load(fh).get("version")
            if isinstance(value, str) and value:
                return sanitize_version(value)
        except (OSError, json.JSONDecodeError):
            pass
    if os.path.exists(os.path.join(source_dir, ".git")):
        try:
            proc = subprocess.run(
                ["git", "-C", source_dir, "describe", "--tags", "--always", "--dirty"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if proc.returncode == 0:
                candidate = proc.stdout.strip()
                if candidate:
                    return sanitize_version(candidate)
        except (OSError, subprocess.SubprocessError):
            pass
    return time.strftime("v%Y%m%d-%H%M%S")


def parse_version_tuple(value: str) -> "tuple":
    """Extract the first dotted numeric run (``0.3.2``) from a version
    string. Returns ``()`` when no version is found."""
    if not value:
        return ()
    match = re.search(r"(\d+(?:\.\d+){0,3})", value)
    if not match:
        return ()
    return tuple(int(part) for part in match.group(1).split("."))


def version_at_least(found: "tuple", minimum: "tuple") -> bool:
    if not found or not minimum:
        return False
    width = max(len(found), len(minimum))
    padded_found = found + (0,) * (width - len(found))
    padded_min = minimum + (0,) * (width - len(minimum))
    return padded_found >= padded_min


def read_release_metadata(source_dir: str) -> dict:
    """Best-effort structured release metadata from ``release.json``.

    Returns ``{}`` when the file is absent/invalid (version detection then
    falls back to git describe / timestamp)."""
    release_json = os.path.join(source_dir, "release.json")
    if not (os.path.isfile(release_json) and not os.path.islink(release_json)):
        return {}
    try:
        with open(release_json, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def check_compatibility(metadata: dict, source_dir: str) -> dict:
    """Validate release metadata against this installer.

    Returns ``{"blockers": [...], "warnings": [...]}``. Blockers are known
    incompatibilities that must be explicitly accepted with
    ``--allow-incompatible`` (or are fatal, via ``InstallerError``); warnings
    are unverified/unknown conditions. Optional fields are validated only
    when present, so existing release files keep working unchanged.
    """
    result = {"blockers": [], "warnings": []}
    required_schema = metadata.get("min_installer_schema")
    if isinstance(required_schema, int) and required_schema > SCHEMA_VERSION:
        raise InstallerError(
            f"release at {source_dir} requires installer schema "
            f"{required_schema}, but this installer implements schema "
            f"{SCHEMA_VERSION}. Upgrade the arena installer first."
        )
    platforms = metadata.get("platforms")
    if isinstance(platforms, list) and platforms:
        lowered = {str(p).lower() for p in platforms}
        if not ({"linux", "any"} & lowered):
            raise InstallerError(
                f"release at {source_dir} targets platforms {platforms!r}, "
                "which does not include Linux."
            )
    quickshell_min = metadata.get("quickshell_min")
    if isinstance(quickshell_min, str) and quickshell_min:
        found = detect_tool_version("quickshell", ["--version"])
        if not found:
            result["warnings"].append(
                f"release needs Quickshell {quickshell_min}+ but the "
                "installed Quickshell version could not be determined"
            )
        elif not version_at_least(
            parse_version_tuple(found), parse_version_tuple(quickshell_min)
        ):
            result["blockers"].append(
                f"release needs Quickshell {quickshell_min}+ but this system "
                f"has {found}"
            )
    return result


def scan_source(source_dir: str) -> list:
    """Walk the source tree and return [(abs_source_path, rel_path)].

    Rejects symlinks and special files anywhere in the active tree, and
    skips the development/test/documentation exclusion set so production
    payloads stay small while runtime and bridge assets are preserved.
    """
    source_dir = os.path.realpath(source_dir)
    if not os.path.isdir(source_dir):
        raise InstallerError(f"source {source_dir} is not a directory.")
    files = []
    for root, dirs, names in os.walk(source_dir, followlinks=False):
        for name in list(dirs):
            full = os.path.join(root, name)
            rel = os.path.relpath(full, source_dir)
            if is_excluded_source(rel):
                dirs.remove(name)
                continue
            if os.path.islink(full):
                raise SafetyError(
                    f"source contains symlink {os.path.relpath(full, source_dir)!r}; "
                    "symlinks are rejected to prevent path escapes."
                )
        for name in names:
            full = os.path.join(root, name)
            rel = os.path.relpath(full, source_dir)
            if is_excluded_source(rel):
                continue
            if os.path.islink(full):
                raise SafetyError(
                    f"source contains symlink {os.path.relpath(full, source_dir)!r}; "
                    "symlinks are rejected to prevent path escapes."
                )
            if not os.path.isfile(full):
                raise SafetyError(
                    f"source contains special file "
                    f"{os.path.relpath(full, source_dir)!r} "
                    "(device/socket/fifo); refusing."
                )
            files.append((full, os.path.relpath(full, source_dir)))
    return files


def extract_archive(archive_path: str, dest: str) -> str:
    """Validate and extract a tar archive into a fresh empty directory.

    Every member must be a regular file or a directory with a relative,
    non-escaping path. Symlinks, hardlinks and special files are rejected
    before anything is written. Returns the directory that contains the
    release (descending into a single wrapping directory if present).
    """
    dest = os.path.realpath(dest)
    if os.listdir(dest):
        raise SafetyError(f"extraction directory {dest} is not empty.")
    try:
        with tarfile.open(archive_path, "r:*") as tf:
            for member in tf.getmembers():
                if not (member.isreg() or member.isdir()):
                    raise SafetyError(
                        f"archive member {member.name!r} is a symlink or "
                        "special file; refusing."
                    )
                parts = member.name.split("/")
                if member.name.startswith("/") or ".." in parts or not parts[0]:
                    raise SafetyError(
                        f"archive member {member.name!r} escapes the archive "
                        "root; refusing."
                    )
            try:
                tf.extractall(dest, filter="data")
            except TypeError:  # Python < 3.12: manual validation above applies
                tf.extractall(dest)
    except (tarfile.TarError, EOFError, OSError) as exc:
        raise InstallerError(
            f"cannot read archive {archive_path}: {exc}. The archive is "
            "corrupt or not a tar file."
        )
    entries = [e for e in os.listdir(dest) if e != "."]
    if len(entries) == 1:
        only = os.path.join(dest, entries[0])
        if os.path.isdir(only) and not os.path.islink(only):
            return only
    return dest


def resolve_source(source: str) -> "tuple[str, str | None]":
    """Turn a CLI source argument into (source_dir, cleanup_dir|None).

    Archives are extracted into a private system temp directory that the
    caller must remove; it never lands inside the managed tree."""
    if not os.path.exists(source):
        raise InstallerError(f"source {source} does not exist.")
    if os.path.islink(source):
        raise SafetyError(f"source {source} is a symlink; refusing.")
    if os.path.isdir(source):
        return os.path.realpath(source), None
    if os.path.isfile(source):
        lower = os.path.basename(source).lower()
        if lower.endswith((".tar", ".tar.gz", ".tgz", ".tar.xz", ".tar.bz2")):
            dest = tempfile.mkdtemp(prefix="qskde-archive-")
            return extract_archive(source, dest), dest
        raise InstallerError(
            f"source {source} is a file but not a tar archive "
            "(expected .tar / .tar.gz / .tgz / .tar.xz / .tar.bz2)."
        )
    raise InstallerError(f"source {source} is not a file or directory.")


def find_shell_root(source_dir: str) -> str:
    """Return the directory that contains shell.qml, descending into a
    single wrapping directory if needed."""
    if os.path.isfile(os.path.join(source_dir, "shell.qml")):
        return source_dir
    entries = [e for e in os.listdir(source_dir) if not e.startswith(".")]
    if len(entries) == 1:
        only = os.path.join(source_dir, entries[0])
        if os.path.isdir(only) and not os.path.islink(only):
            if os.path.isfile(os.path.join(only, "shell.qml")):
                return only
    raise InstallerError(
        f"{source_dir} does not contain shell.qml (looked at the root and "
        "inside a single wrapping directory); not a quickshell-kde release."
    )


# ---------------------------------------------------------------------------
# Optional native KWin event bridge
# ---------------------------------------------------------------------------


def bridge_source_dir(shell_root: str) -> "str | None":
    candidate = os.path.join(shell_root, BRIDGE_REL_DIR)
    if os.path.isfile(os.path.join(candidate, "CMakeLists.txt")):
        return candidate
    return None


def bridge_artifacts_in_dir(directory: str) -> "list":
    """Return the two bridge `.so` paths when *both* exist in directory."""
    plugin = os.path.join(directory, BRIDGE_PLUGIN_SO)
    library = os.path.join(directory, BRIDGE_LIBRARY_SO)
    if os.path.isfile(plugin) and os.path.isfile(library):
        return [plugin, library]
    return []


def bridge_artifact_problem(directory: str) -> "str | None":
    """Return a human-readable problem with a bridge artifact set, or None.

    This is a *static* check: both files present, regular, non-empty and
    carrying the ELF magic. It deliberately does not claim ABI compatibility
    — that depends on the running Quickshell's Qt build and is verified by
    the documented offscreen load check, not by this installer.
    """
    present = []
    for name in (BRIDGE_PLUGIN_SO, BRIDGE_LIBRARY_SO):
        path = os.path.join(directory, name)
        if os.path.lexists(path):
            present.append(name)
    if not present:
        return None  # no prebuilt set; optional/absent
    if len(present) != 2:
        missing = [n for n in (BRIDGE_PLUGIN_SO, BRIDGE_LIBRARY_SO) if n not in present]
        return (
            f"incomplete native bridge artifact set in {directory}: present "
            f"{present}, missing {missing}. Both .so files are mandatory "
            "together (RUNPATH=$ORIGIN). Build both or remove the partial set."
        )
    for name in (BRIDGE_PLUGIN_SO, BRIDGE_LIBRARY_SO):
        path = os.path.join(directory, name)
        if os.path.islink(path) or not os.path.isfile(path):
            return f"{path} is not a regular file; refusing to ship it."
        try:
            size = os.path.getsize(path)
            with open(path, "rb") as fh:
                magic = fh.read(4)
        except OSError as exc:
            return f"cannot read {path}: {exc}"
        if size == 0:
            return f"{path} is empty; refusing to ship it."
        if magic != b"\x7fELF":
            return (
                f"{path} is not an ELF shared object (bad magic). Refusing to "
                "ship a non-loadable bridge artifact."
            )
    return None


def build_tool_status(env: "dict | None" = None) -> dict:
    """Whether the bridge toolchain is usable, with per-tool detail."""
    env = env if env is not None else dict(os.environ)
    compiler = shutil.which("g++", path=env.get("PATH")) or shutil.which(
        "c++", path=env.get("PATH")
    ) or shutil.which("clang++", path=env.get("PATH"))
    qt_version = detect_tool_version("qmake6", ["-query", "QT_VERSION"], env)
    if not qt_version:
        qt_version = detect_tool_version(
            "qtpaths6", ["--qt-query", "QT_VERSION"], env
        )
    return {
        "cmake": shutil.which("cmake", path=env.get("PATH")),
        "compiler": compiler,
        "qt_version": qt_version,
    }


def build_bridge(bridge_dir: str, workdir: str, env: "dict | None" = None) -> list:
    """Build the optional native bridge into *workdir*.

    Returns ``[(built_artifact_path, rel_path_inside_release), ...]`` for the
    two mandatory artifacts. The artifacts are built out-of-tree; the caller
    copies them into the staged release so the source checkout is untouched.
    Raises ``InstallerError`` with the tail of the build log on failure.
    """
    env = env if env is not None else dict(os.environ)
    status = build_tool_status(env)
    missing = []
    if not status["cmake"]:
        missing.append("cmake")
    if not status["compiler"]:
        missing.append("a C++ compiler (g++/c++)")
    if missing:
        raise InstallerError(
            "cannot build the native KWin bridge: missing "
            + ", ".join(missing)
            + ". Install cmake and a C++17 compiler, or install without "
            "--build-bridge to use the snapshot fallback."
        )
    build_dir = os.path.join(workdir, "bridge-build")
    os.makedirs(build_dir, exist_ok=True)
    jobs = str(max(1, os.cpu_count() or 1))
    configure = [
        status["cmake"],
        "-S",
        bridge_dir,
        "-B",
        build_dir,
        "-DCMAKE_BUILD_TYPE=Release",
    ]
    compile_cmd = [status["cmake"], "--build", build_dir, "--parallel", jobs]

    def _run(cmd):
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=900,
                env=env,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise InstallerError(f"bridge build failed to start: {exc}")
        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-12:]
            raise InstallerError(
                "native KWin bridge build failed (exit "
                f"{proc.returncode}). Last output:\n  " + "\n  ".join(tail)
            )

    _run(configure)
    _run(compile_cmd)

    found = {}
    for name in (BRIDGE_PLUGIN_SO, BRIDGE_LIBRARY_SO):
        direct = os.path.join(build_dir, name)
        if os.path.isfile(direct):
            found[name] = direct
            continue
        match = None
        for root, _dirs, names in os.walk(build_dir):
            if name in names:
                match = os.path.join(root, name)
                break
        if match:
            found[name] = match
    absent = [n for n in (BRIDGE_PLUGIN_SO, BRIDGE_LIBRARY_SO) if n not in found]
    if absent:
        raise InstallerError(
            "bridge build completed but did not produce "
            + ", ".join(absent)
            + "; the release would ship an unusable partial artifact set."
        )
    for name, path in found.items():
        try:
            with open(path, "rb") as fh:
                magic = fh.read(4)
            size = os.path.getsize(path)
        except OSError as exc:
            raise InstallerError(f"cannot read built artifact {path}: {exc}")
        if size == 0 or magic != b"\x7fELF":
            raise InstallerError(
                f"built artifact {path} is not a valid ELF shared object; "
                "the build did not produce a loadable bridge."
            )
    return [
        (found[BRIDGE_PLUGIN_SO], os.path.join(BRIDGE_REL_DIR, BRIDGE_PLUGIN_SO)),
        (found[BRIDGE_LIBRARY_SO], os.path.join(BRIDGE_REL_DIR, BRIDGE_LIBRARY_SO)),
    ]


# ---------------------------------------------------------------------------
# Release marker / integrity
# ---------------------------------------------------------------------------


def write_release_marker(release_dir: str, version: str) -> None:
    marker = os.path.join(release_dir, RELEASE_MARKER)
    payload = {
        "schema": SCHEMA_VERSION,
        "app": APP_NAME,
        "version": version,
        "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "installer": INSTALLER_TAG,
        "installer_release": INSTALLER_RELEASE,
    }
    with open(marker, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
        fh.write("\n")


def read_release_marker(release_dir: str, version: "str | None" = None) -> dict:
    marker = os.path.join(release_dir, RELEASE_MARKER)
    if os.path.islink(marker) or not os.path.isfile(marker):
        raise InstallerError(
            f"{release_dir} has no valid {RELEASE_MARKER} marker; refusing "
            "to treat it as an installer-owned release."
        )
    try:
        with open(marker, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise InstallerError(f"cannot read release marker in {release_dir}: {exc}")
    if data.get("app") != APP_NAME or data.get("schema") != SCHEMA_VERSION:
        raise InstallerError(
            f"release marker in {release_dir} is not owned by this installer."
        )
    if version is not None and data.get("version") != version:
        raise InstallerError(
            f"release marker in {release_dir} names version "
            f"{data.get('version')!r}, expected {version!r}; refusing."
        )
    return data


# ---------------------------------------------------------------------------
# Deletion safety
# ---------------------------------------------------------------------------


def read_head(path: str, limit: int = 4096) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def _managed_child_problem(path: str, parent: str) -> "str | None":
    """Validate that *path* is a direct child of *parent* without following
    any symlink in the parent chain. Lexical containment and a final-component
    symlink check are not enough: ".trash/redirect/v1" with
    ".trash/redirect -> outside" passes both, yet deleting it escapes."""
    path_abs = os.path.abspath(path)
    parent_abs = os.path.abspath(parent)
    if os.path.dirname(path_abs) != parent_abs:
        return f"{path_abs} is not a direct child of {parent_abs}"
    if os.path.islink(parent_abs):
        return f"{parent_abs} is a symlink"
    if os.path.lexists(parent_abs):
        real_parent = os.path.realpath(parent_abs)
        if real_parent != parent_abs:
            return f"{parent_abs} resolves through a symlink to {real_parent}"
    real_path_parent = os.path.realpath(os.path.dirname(path_abs))
    if real_path_parent != os.path.realpath(parent_abs):
        return f"{path_abs} escapes {parent_abs} through a symlinked parent"
    if os.path.islink(path_abs):
        return f"{path_abs} is a symlink"
    return None


def safe_rmtree(path: str, expect_parent: str, version: "str | None" = None) -> None:
    """Delete a directory tree only when it is a real directory strictly
    inside expect_parent and carries a valid release marker."""
    path = os.path.abspath(path)
    parent = os.path.abspath(expect_parent)
    problem = _managed_child_problem(path, parent)
    if problem:
        raise SafetyError(f"refusing to delete {path}: {problem}.")
    if not os.path.isdir(path):
        raise SafetyError(f"refusing to delete {path}: it is not a directory.")
    read_release_marker(path, version)
    shutil.rmtree(path)


def safe_rmfile(path: str, expect_parent: str) -> None:
    """Delete a file only when it is a regular, non-symlink file strictly
    inside expect_parent whose content carries our installer tag."""
    path = os.path.abspath(path)
    parent = os.path.abspath(expect_parent)
    problem = _managed_child_problem(path, parent)
    if problem:
        raise SafetyError(f"refusing to delete {path}: {problem}.")
    if not os.path.isfile(path):
        raise SafetyError(f"refusing to delete {path}: it is not a regular file.")
    if INSTALLER_TAG not in read_head(path):
        raise SafetyError(
            f"refusing to delete {path}: it does not look like a file "
            "generated by the arena installer."
        )
    os.unlink(path)


# ---------------------------------------------------------------------------
# Launcher / autostart
# ---------------------------------------------------------------------------
# Launcher / autostart
# ---------------------------------------------------------------------------

LAUNCHER_TEMPLATE = """#!/bin/sh
# Generated by quickshell-kde {tag}. Do not edit; reinstall or uninstall
# with the arena installer instead.
QS_KDE_ROOT={data_root}
if [ ! -f "$QS_KDE_ROOT/current/shell.qml" ]; then
    echo "quickshell-kde: no active release under $QS_KDE_ROOT/current" >&2
    echo "quickshell-kde: (re)install a release, or run the installer's" >&2
    echo "  doctor command for diagnostics." >&2
    exit 1
fi
if [ "$1" = "kill" ]; then
    # Scope the kill to THIS installation's config path; a bare
    # 'quickshell kill' would terminate every Quickshell instance the
    # user runs, including unrelated development configurations.
    shift
    exec quickshell kill -p "$QS_KDE_ROOT/current/shell.qml" "$@"
fi
exec quickshell -p "$QS_KDE_ROOT/current/shell.qml" "$@"
"""

AUTOSTART_TEMPLATE = """[Desktop Entry]
# Managed by quickshell-kde {tag}; remove via the installer's uninstall.
Type=Application
Name=quickshell-kde
Comment=Quickshell KDE desktop shell (arena-installer managed)
Exec="{launcher}"
Terminal=false
"""


def sh_quote(value: str) -> str:
    return "'" + value.replace("'", "'\\''") + "'"


def refuse_foreign_target(path: str) -> None:
    """Refuse to replace an existing path that is not ours."""
    if os.path.islink(path):
        raise SafetyError(
            f"{path} is a symlink; refusing to replace it. Remove it "
            "manually if you want the arena-installer file there."
        )
    if os.path.exists(path) and INSTALLER_TAG not in read_head(path):
        raise SafetyError(
            f"{path} already exists and was not created by the arena "
            "installer; refusing to overwrite it. Move it aside first if "
            "you want the arena-installer file there."
        )


def atomic_write_text(path: str, content: str, mode: int) -> None:
    tmp = f"{path}.tmp-{uuid.uuid4().hex[:8]}"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except OSError as exc:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise InstallerError(f"cannot write {path}: {exc}")


def write_launcher(paths: Paths) -> None:
    refuse_foreign_target(paths.launcher)
    content = LAUNCHER_TEMPLATE.format(
        tag=INSTALLER_TAG, data_root=sh_quote(paths.data_root)
    )
    try:
        os.makedirs(paths.bin_dir, exist_ok=True)
    except OSError as exc:
        raise InstallerError(f"cannot create {paths.bin_dir}: {exc}")
    atomic_write_text(paths.launcher, content, 0o755)


def write_autostart(paths: Paths) -> None:
    refuse_foreign_target(paths.autostart)
    try:
        os.makedirs(paths.autostart_dir, exist_ok=True)
    except OSError as exc:
        raise InstallerError(f"cannot create {paths.autostart_dir}: {exc}")
    content = AUTOSTART_TEMPLATE.format(
        tag=INSTALLER_TAG, launcher=paths.launcher.replace('"', '\\"')
    )
    atomic_write_text(paths.autostart, content, 0o644)


def remove_if_ours(path: str) -> "str | None":
    """Remove a file the installer wrote during a failed run (only when it
    carries our tag and is a regular, non-symlink file). Returns an error
    string when removal did not converge; never silently swallows errors."""
    if not os.path.lexists(path):
        return None
    if os.path.islink(path) or not os.path.isfile(path):
        return f"refusing to remove non-regular file {path}"
    if INSTALLER_TAG not in read_head(path):
        return f"refusing to remove foreign file {path}"
    try:
        os.unlink(path)
    except OSError as exc:
        return f"cannot remove {path}: {exc}"
    if os.path.lexists(path):
        return f"could not remove {path}"
    return None


# ---------------------------------------------------------------------------
# Staging / activation
# ---------------------------------------------------------------------------


def clean_stale_staging(paths: Paths) -> "tuple[list, list]":
    """Remove leftovers from interrupted runs. Only safe under the
    installer lock: .staging-* directories under releases/ and half-swapped
    current.tmp-* symlinks under the data root. Returns (removed, failures)."""
    removed = []
    failures = []
    if os.path.isdir(paths.releases_dir):
        for name in os.listdir(paths.releases_dir):
            if not name.startswith(STAGING_PREFIX):
                continue
            full = os.path.join(paths.releases_dir, name)
            if os.path.islink(full):
                print(f"warning: ignoring symlink {full}; remove it manually")
                continue
            if os.path.isdir(full):
                try:
                    shutil.rmtree(full)
                    removed.append(full)
                except OSError as exc:
                    failures.append(
                        f"cannot remove stale staging {full}: {exc}"
                    )
    if os.path.isdir(paths.data_root):
        for name in os.listdir(paths.data_root):
            if not name.startswith(CURRENT_NAME + ".tmp-"):
                continue
            full = os.path.join(paths.data_root, name)
            if os.path.islink(full):
                try:
                    os.unlink(full)
                    removed.append(full)
                except OSError as exc:
                    failures.append(
                        f"cannot remove stale current link {full}: {exc}"
                    )
    return removed, failures


def stage_release(
    paths: Paths, files: list, version: str, extra_artifacts: "list | None" = None
) -> str:
    """Copy the scanned source into a fresh staging directory and verify
    the copy before anything is activated.

    *extra_artifacts* are ``(built_path, rel_path)`` pairs produced by the
    optional bridge build; they are copied alongside the scanned source.
    """
    extra_artifacts = extra_artifacts or []
    staging = os.path.join(
        paths.releases_dir, f"{STAGING_PREFIX}{uuid.uuid4().hex[:12]}"
    )
    try:
        os.makedirs(staging)
        for src, rel in files:
            dest = os.path.join(staging, rel)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copy2(src, dest)
        for src, rel in extra_artifacts:
            dest = os.path.join(staging, rel)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copy2(src, dest)
        write_release_marker(staging, version)
        staged = scan_source(staging)
        expected = len(files) + len(extra_artifacts) + 1  # +1: the marker
        if len(staged) != expected:
            raise InstallerError(
                "staged tree failed verification: "
                f"expected {expected} files, found {len(staged)}."
            )
        if not os.path.isfile(os.path.join(staging, "shell.qml")):
            raise InstallerError("staged tree is missing shell.qml.")
        read_release_marker(staging, version)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return staging


def activate(
    paths: Paths,
    manifest: dict,
    staging: str,
    version: str,
    backup: "str | None" = None,
) -> "str | None":
    """Atomically activate a staged release. The symlink swap at the end
    is the commit point; anything failing before it rolls the new
    release back and leaves the previous release untouched.

    ``backup`` is the pre-computed .trash path recorded in the transaction
    journal, so recovery knows exactly where a replaced same-version tree
    was parked even if the process dies mid-rename.

    Returns the trash path holding a replaced same-version tree (or None).
    The caller must delete it only *after* the manifest is persisted, so a
    manifest-write failure can restore the previous same-version content."""
    target = paths.release_path(version)
    trash_target = None
    moved_old = False
    try:
        os.makedirs(paths.trash_dir, exist_ok=True)
        if os.path.lexists(target):
            # Re-install of an existing version: move the old tree aside
            # so the rename below stays atomic within one directory.
            trash_target = backup or os.path.join(
                paths.trash_dir, f"{version}-{uuid.uuid4().hex[:8]}"
            )
            os.rename(target, trash_target)
            moved_old = True
        os.rename(staging, target)
    except OSError as exc:
        if moved_old and trash_target and not os.path.lexists(target):
            try:
                os.rename(trash_target, target)
            except OSError:
                pass
        shutil.rmtree(staging, ignore_errors=True)
        raise InstallerError(f"cannot activate release {version}: {exc}")

    # Commit point: swap the current symlink atomically.
    old_current = manifest.get("current")
    tmp_link = f"{paths.current}.tmp-{uuid.uuid4().hex[:8]}"
    try:
        os.symlink(os.path.join("releases", version), tmp_link)
        os.replace(tmp_link, paths.current)
    except OSError as exc:
        rollback_dir = os.path.join(paths.trash_dir, uuid.uuid4().hex[:8])
        try:
            os.rename(target, rollback_dir)
            shutil.rmtree(rollback_dir, ignore_errors=True)
        except OSError:
            pass
        if moved_old and trash_target:
            try:
                os.rename(trash_target, target)
            except OSError:
                pass
        raise InstallerError(f"cannot activate symlink for {version}: {exc}")

    if old_current != version:
        manifest["previous"] = old_current
    manifest["current"] = version
    manifest["releases"][version] = {
        "activated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "files": len(files_count(target)),
    }
    manifest["owned"][target] = {"kind": "release-dir", "version": version}
    return trash_target


def _file_is_ours(path: str) -> bool:
    return (
        os.path.isfile(path)
        and not os.path.islink(path)
        and INSTALLER_TAG in read_head(path)
    )


def _committed_release_problem(paths: Paths, version: str) -> "str | None":
    target = paths.release_path(version)
    if os.path.islink(target):
        return f"committed release {version} is a symlink: {target}"
    if not os.path.isdir(target):
        return f"committed release {version} is missing on disk: {target}"
    try:
        read_release_marker(target, version)
    except InstallerError as exc:
        return str(exc)
    return None


def _current_pointer_problem(paths: Paths, version: str) -> "str | None":
    want = os.path.join("releases", version)
    if not os.path.islink(paths.current):
        return f"{paths.current} is missing or not a symlink"
    actual = os.readlink(paths.current)
    if actual != want:
        return f"{paths.current} -> {actual}, expected {want}"
    if not os.path.isdir(paths.current):
        return f"{paths.current} does not resolve to a directory"
    return None


def _restore_current(paths: Paths, version: "str | None") -> "str | None":
    """Restore the ``current`` symlink to a committed version (or remove it
    when there was no previous installation). Returns an error string when
    the pointer could not be restored and verified; never swallows errors."""
    if version is None:
        if os.path.islink(paths.current):
            try:
                os.unlink(paths.current)
            except OSError as exc:
                return f"cannot remove {paths.current}: {exc}"
        if os.path.lexists(paths.current):
            return f"{paths.current} still exists after removal"
        return None
    release_problem = _committed_release_problem(paths, version)
    if release_problem:
        return release_problem
    tmp_link = f"{paths.current}.tmp-{uuid.uuid4().hex[:8]}"
    try:
        os.symlink(os.path.join("releases", version), tmp_link)
        os.replace(tmp_link, paths.current)
    except OSError as exc:
        try:
            os.unlink(tmp_link)
        except OSError:
            pass
        return f"cannot restore {paths.current} -> releases/{version}: {exc}"
    return _current_pointer_problem(paths, version)


def files_count(release_dir: str) -> list:
    """All entries (files and dirs) directly inside a release dir."""
    try:
        return os.listdir(release_dir)
    except OSError:
        return []


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def ensure_dirs(paths: Paths) -> None:
    for d in (paths.data_root, paths.releases_dir):
        if os.path.islink(d):
            raise SafetyError(f"{d} is a symlink; refusing to manage it.")
        os.makedirs(d, exist_ok=True)
    if os.path.exists(paths.current) and not os.path.islink(paths.current):
        raise SafetyError(
            f"{paths.current} exists but is not a symlink; refusing to "
            "manage this installation."
        )


def cmd_install(args, paths: Paths) -> int:
    # Phase 1: read-only validation. Nothing in the managed tree is
    # created or modified here, so failed validation (and --dry-run)
    # leave no trace at all.
    source_dir, cleanup_dir = resolve_source(args.source)
    try:
        if paths.source_inside_installation(source_dir):
            raise SafetyError(
                f"source {source_dir} is inside the installation root "
                f"{paths.data_root}; refusing."
            )
        shell_root = find_shell_root(source_dir)
        version = detect_version(shell_root, args.version)
        files = scan_source(shell_root)

        metadata = read_release_metadata(shell_root)
        compatibility = check_compatibility(metadata, shell_root)
        for warning in compatibility["warnings"]:
            print(f"warning: {warning}")
        blockers = compatibility["blockers"]
        if blockers and not args.allow_incompatible:
            raise InstallerError(
                "release is incompatible with this system: "
                + "; ".join(blockers)
                + ". Re-run with --allow-incompatible only if you accept the "
                "risk (the previous release stays active until you do)."
            )
        if blockers:
            for blocker in blockers:
                print(f"warning: accepted incompatibility: {blocker}")

        # Optional native KWin bridge. `--build-bridge` builds it
        # out-of-tree and ships both artifacts; a source checkout that
        # already contains both .so files ships them through normal
        # scanning without this flag.
        bridge_dir = bridge_source_dir(shell_root)
        if args.build_bridge and not bridge_dir:
            raise InstallerError(
                f"--build-bridge was requested but {shell_root} has no "
                f"{BRIDGE_REL_DIR}/CMakeLists.txt; this is not a source "
                "checkout of quickshell-kde."
            )
        bridge_prebuilt_dir = os.path.join(shell_root, BRIDGE_REL_DIR)
        bridge_prebuilt = bool(bridge_dir) and bool(
            bridge_artifacts_in_dir(bridge_prebuilt_dir)
        )
        if bridge_dir and not args.build_bridge:
            problem = bridge_artifact_problem(bridge_prebuilt_dir)
            if problem:
                raise InstallerError(problem)
        if args.build_bridge:
            status = build_tool_status()
            if not status["cmake"] or not status["compiler"]:
                raise InstallerError(
                    "cannot build the native KWin bridge: missing "
                    + ", ".join(
                        label
                        for label, ok in (
                            ("cmake", status["cmake"]),
                            ("a C++17 compiler", status["compiler"]),
                        )
                        if not ok
                    )
                    + ". Install the build components or drop --build-bridge "
                    "to use the snapshot fallback."
                )

        if args.command == "update" and not os.path.exists(paths.manifest):
            raise InstallerError(
                "update requires an existing installation; "
                "use 'install' first."
            )

        missing = missing_required_tools()
        if missing:
            print(
                "warning: required runtime tools are missing: "
                + ", ".join(missing)
            )
            print(
                "         the shell may not start; run 'doctor' for "
                "actionable install hints."
            )

        print(f"source:      {shell_root}")
        print(f"files:       {len(files)}")
        print(f"version:     {version}")
        if args.build_bridge:
            print(f"bridge:      will build from {bridge_dir}")
        elif bridge_prebuilt:
            print("bridge:      prebuilt .so present in source; shipping as-is")
        else:
            print("bridge:      not built (snapshot fallback; use --build-bridge)")
        print(f"target:      {paths.release_path(version)}")
        print(
            f"autostart:   "
            f"{paths.autostart if args.enable_autostart else 'disabled (default)'}"
        )
        if args.dry_run:
            print(f"launcher:    {paths.launcher} (not written)")
            print("[dry-run] no changes were made.")
            return EXIT_OK

        # Phase 2: the transaction, serialized by the installer lock.
        build_workdir = None
        try:
            with InstallerLock(paths):
                ensure_dirs(paths)
                # Converge any transaction a previous run left interrupted
                # BEFORE this command journals a fresh one, so a new journal
                # can never overwrite pending recovery evidence.
                _require_reconciled(paths)
                manifest = (
                    load_manifest(paths) if os.path.exists(paths.manifest)
                    else new_manifest()
                )
                stale_removed, stale_failures = clean_stale_staging(paths)
                for path in stale_removed:
                    print(f"cleaned interrupted-install leftover: {path}")
                for failure in stale_failures:
                    print(f"warning: {failure}")

                extra_artifacts = []
                staged_files = files
                if args.build_bridge:
                    build_workdir = tempfile.mkdtemp(prefix="qskde-bridge-build-")
                    print("building native KWin bridge (out-of-tree)…")
                    extra_artifacts = build_bridge(
                        bridge_dir, build_workdir
                    )
                    replaced = {rel for _src, rel in extra_artifacts}
                    # Never ship both a stale and a freshly built copy.
                    staged_files = [
                        (src, rel) for src, rel in files if rel not in replaced
                    ]

                staging = stage_release(
                    paths, staged_files, version, extra_artifacts
                )
                old_current = manifest.get("current")
                target = paths.release_path(version)
                target_exists = os.path.lexists(target)
                target_was_owned = target in manifest["owned"]
                launcher_was_owned = paths.launcher in manifest["owned"]
                autostart_was_owned = paths.autostart in manifest["owned"]
                # Record the intended filesystem transaction BEFORE any
                # destructive move. The journal's txid is committed only by
                # the manifest write below, so recovery can distinguish an
                # interrupted (uncommitted) run from a committed one.
                txid = uuid.uuid4().hex
                backup = None
                if target_exists:
                    backup = os.path.join(
                        paths.trash_dir, f"{version}-{uuid.uuid4().hex[:8]}"
                    )
                journal = {
                    "schema": SCHEMA_VERSION,
                    "app": APP_NAME,
                    "txid": txid,
                    "op": args.command,
                    "version": version,
                    "previous_current": old_current,
                    "had_target": target_exists,
                    "backup": backup,
                    "launcher_was_owned": launcher_was_owned,
                    "autostart_was_owned": autostart_was_owned,
                }
                write_journal(paths, journal)
                trash_target = None
                try:
                    # The launcher is written before the commit point so a
                    # launcher failure aborts cleanly. The autostart entry is
                    # deferred until AFTER the manifest commit so an
                    # interrupted install/update cannot strand a tagged
                    # autostart file. Still preflight it now so a foreign
                    # entry fails before anything is activated.
                    if args.enable_autostart:
                        refuse_foreign_target(paths.autostart)
                    write_launcher(paths)
                    trash_target = activate(
                        paths, manifest, staging, version, backup
                    )
                except Exception:
                    shutil.rmtree(staging, ignore_errors=True)
                    # Roll back via the shared recovery path. It clears the
                    # journal only when the unwind genuinely converged, so an
                    # incomplete rollback keeps its recovery evidence.
                    _converge_failed_transaction(paths, journal)
                    raise
                manifest["owned"][paths.launcher] = {"kind": "launcher"}
                if args.enable_autostart:
                    manifest["owned"][paths.autostart] = {"kind": "autostart"}
                    manifest["autostart"] = True
                manifest["transaction"] = txid
                try:
                    save_manifest(paths, manifest)
                except Exception:
                    # The durable commit boundary (manifest persistence)
                    # failed, so this transaction is uncommitted. Converge
                    # through the shared recovery path rather than a bespoke
                    # unwind, so an incomplete rollback keeps its journal.
                    _converge_failed_transaction(paths, journal)
                    raise
                # Committed: materialize the deferred autostart entry, then
                # reclaim the superseded tree and the journal. Any failure
                # here keeps the journal so recovery completes the cleanup.
                if args.enable_autostart:
                    write_autostart(paths)
                cleanup_failed = False
                if trash_target:
                    try:
                        safe_rmtree(trash_target, paths.trash_dir, version)
                    except (SafetyError, InstallerError, OSError) as exc:
                        print(
                            f"warning: could not reclaim {trash_target}: {exc}; "
                            "run 'repair' to finish cleanup"
                        )
                        cleanup_failed = True
                if not cleanup_failed:
                    try:
                        clear_journal(paths)
                    except InstallerError as exc:
                        print(
                            f"warning: {exc}; run 'repair' to finish cleanup"
                        )
        finally:
            if build_workdir:
                shutil.rmtree(build_workdir, ignore_errors=True)
    finally:
        if cleanup_dir:
            shutil.rmtree(cleanup_dir, ignore_errors=True)

    print(f"installed quickshell-kde {version}")
    print(f"launcher:    {paths.launcher}")
    print(f"active:      {paths.current} -> releases/{version}")
    if not args.enable_autostart:
        print(
            "note: autostart is disabled (default); start the shell with "
            f"'{paths.launcher}' or pass --enable-autostart."
        )
    return EXIT_OK


def cmd_rollback(args, paths: Paths) -> int:
    with InstallerLock(paths, create=False):
        if not args.dry_run:
            _require_reconciled(paths)
        manifest = load_manifest(paths)
        current = manifest.get("current")
        previous = manifest.get("previous")
        if not current or not previous:
            raise InstallerError(
                "no previous release to roll back to "
                f"(current={current!r}, previous={previous!r})."
            )
        prev_dir = paths.release_path(previous)
        read_release_marker(prev_dir, previous)  # must exist and be valid
        prev_supports_super = os.path.isfile(
            os.path.join(
                prev_dir,
                "services",
                "kwin",
                "scripts",
                "qs-kde-launcher-toggle.sh",
            )
        )
        if args.dry_run:
            print(f"[dry-run] would roll back current: {current} -> {previous}")
            if not prev_supports_super:
                _cleanup_managed_super_shortcut(paths, dry_run=True)
            return EXIT_OK
        # If rolling back to a release without QS-KDE's managed Super shortcut
        # (e.g. ab.0.2 -> ab.0.1), cleanly unregister Meta and restore the prior
        # KDE binding BEFORE swapping `current` while the current helper exists.
        if not prev_supports_super:
            _cleanup_managed_super_shortcut(paths, dry_run=False)
        tmp_link = f"{paths.current}.tmp-{uuid.uuid4().hex[:8]}"
        try:
            os.symlink(os.path.join("releases", previous), tmp_link)
            os.replace(tmp_link, paths.current)
        except OSError as exc:
            try:
                os.unlink(tmp_link)
            except OSError:
                pass
            raise InstallerError(f"cannot swap 'current' to {previous}: {exc}")
        manifest["current"] = previous
        manifest["previous"] = current
        save_manifest(paths, manifest)
    print(f"rolled back: current release is now {previous} (was {current})")
    return EXIT_OK


def _autostart_is_ours(paths: Paths) -> bool:
    return _file_is_ours(paths.autostart)


def _remove_uncommitted_tree(
    target: str, releases_dir: str, version: "str | None"
) -> "str | None":
    """Delete an uncommitted, marker-valid release tree. Returns an error
    string (without deleting) when the path is not an installer tree."""
    if not os.path.lexists(target):
        return None
    if os.path.islink(target):
        return f"refusing to remove symlink {target}"
    if not os.path.isdir(target):
        return f"refusing to remove non-directory {target}"
    try:
        safe_rmtree(target, releases_dir, version)
    except InstallerError as exc:
        return str(exc)
    return None


def _backup_problem(
    paths: Paths, backup: str, version: "str | None", action: str = "restore"
) -> "str | None":
    """Validate a journaled .trash backup before restoring or reclaiming it."""
    backup_abs = os.path.abspath(backup)
    trash_abs = os.path.abspath(paths.trash_dir)
    if backup_abs == trash_abs or not backup_abs.startswith(trash_abs + os.sep):
        return f"refusing to {action} backup outside {trash_abs}: {backup}"
    problem = _managed_child_problem(backup_abs, trash_abs)
    if problem:
        return (
            f"refusing to {action} backup outside {trash_abs}: {backup} "
            f"({problem})"
        )
    if not os.path.isdir(backup_abs):
        return f"refusing to {action} non-directory backup: {backup}"
    try:
        read_release_marker(backup_abs, version)
    except InstallerError as exc:
        return str(exc)
    return None


def _recover_first_install(paths: Paths, journal: dict) -> "tuple[list, list]":
    """Revert a crashed first install: there is no committed manifest, so
    every installer artifact is uncommitted debris. Marker/tag scoped."""
    actions = []
    failures = []
    version = journal.get("version")
    if version:
        target = paths.release_path(version)
        had = os.path.lexists(target)
        err = _remove_uncommitted_tree(target, paths.releases_dir, version)
        if err:
            failures.append(err)
        elif had:
            actions.append(("remove-uncommitted", target))
    if os.path.islink(paths.current):
        try:
            os.unlink(paths.current)
            actions.append(("remove-current", paths.current))
        except OSError as exc:
            failures.append(f"cannot remove {paths.current}: {exc}")
    if _file_is_ours(paths.launcher):
        err = remove_if_ours(paths.launcher)
        if err:
            failures.append(err)
        else:
            actions.append(("remove-launcher", paths.launcher))
    if _autostart_is_ours(paths):
        err = remove_if_ours(paths.autostart)
        if err:
            failures.append(err)
        else:
            actions.append(("remove-autostart", paths.autostart))
    stale_removed, stale_failures = clean_stale_staging(paths)
    for path in stale_removed:
        actions.append(("clean-leftover", path))
    failures.extend(stale_failures)
    reclaimed, reclaim_failures = reclaim_trash(paths)
    for path in reclaimed:
        actions.append(("reclaim-trash", path))
    failures.extend(reclaim_failures)
    if not failures:
        try:
            clear_journal(paths)
            actions.append(("clear-journal", journal_path(paths)))
        except InstallerError as exc:
            failures.append(str(exc))
    return actions, failures


def _reconcile_committed_autostart(
    paths: Paths, manifest: dict, op: "str | None", actions: list, failures: list
) -> bool:
    """Materialize a committed install/update's deferred autostart entry.

    Returns True when the manifest was modified (the caller must persist it
    before clearing the journal). Never resurrects disabled intent and never
    overwrites a foreign autostart file."""
    if op not in ("install", "update"):
        return False
    if not manifest.get("autostart") or manifest.get("deactivated"):
        return False
    changed = False
    if not _autostart_is_ours(paths):
        if os.path.lexists(paths.autostart):
            failures.append(
                "refusing to overwrite foreign or non-regular autostart entry "
                f"{paths.autostart}"
            )
            return changed
        try:
            write_autostart(paths)
        except InstallerError as exc:
            failures.append(
                f"cannot materialize committed autostart entry: {exc}"
            )
            return changed
        if not _autostart_is_ours(paths):
            failures.append(
                f"committed autostart entry {paths.autostart} was not "
                "materialized"
            )
            return changed
        actions.append(("materialize-autostart", paths.autostart))
        changed = True
    owned = manifest.setdefault("owned", {})
    if owned.get(paths.autostart, {}).get("kind") != "autostart":
        owned[paths.autostart] = {"kind": "autostart"}
        changed = True
    return changed


def _recover_transaction(
    paths: Paths,
    manifest: dict,
    journal: dict,
    committed: bool,
) -> "tuple[list, list, bool]":
    """Converge a journaled transaction. Returns (actions, failures,
    manifest_changed). ``committed`` is True when the manifest already
    records this journal's txid (save_manifest succeeded)."""
    actions = []
    failures = []
    manifest_changed = False
    op = journal.get("op")
    version = journal.get("version")
    committed_current = manifest.get("current")

    if committed:
        # The new generation won. Verify the committed generation and
        # pointer, reclaim the superseded backup tree, and finish any
        # deferred committed autostart obligation before clearing the
        # journal. Any unresolved step keeps the journal.
        if committed_current:
            problem = _committed_release_problem(paths, committed_current)
            if problem:
                failures.append(problem)
            else:
                pointer_problem = _current_pointer_problem(
                    paths, committed_current
                )
                if pointer_problem:
                    err = _restore_current(paths, committed_current)
                    if err:
                        failures.append(err)
                    else:
                        actions.append(
                            (
                                "relink",
                                f"{paths.current} -> releases/{committed_current}",
                            )
                        )
        elif os.path.islink(paths.current):
            try:
                os.unlink(paths.current)
                actions.append(("remove-current", paths.current))
            except OSError as exc:
                failures.append(f"cannot remove {paths.current}: {exc}")
        if failures:
            return actions, failures, manifest_changed

        backup = journal.get("backup")
        if backup and os.path.lexists(backup):
            problem = _backup_problem(paths, backup, version, action="reclaim")
            if problem:
                failures.append(problem)
            else:
                try:
                    safe_rmtree(backup, paths.trash_dir, version)
                    actions.append(("reclaim-trash", backup))
                except (SafetyError, InstallerError, OSError) as exc:
                    failures.append(f"cannot reclaim {backup}: {exc}")
        if failures:
            return actions, failures, manifest_changed

        if _reconcile_committed_autostart(
            paths, manifest, op, actions, failures
        ):
            manifest_changed = True
        if failures:
            return actions, failures, manifest_changed

        if not manifest_changed:
            try:
                clear_journal(paths)
                actions.append(("clear-journal", journal_path(paths)))
            except InstallerError as exc:
                failures.append(str(exc))
        return actions, failures, manifest_changed

    if op in ("install", "update"):
        target = paths.release_path(version) if version else None
        backup = journal.get("backup")
        backup_exists = bool(backup) and os.path.lexists(backup)
        same_version = bool(committed_current and version == committed_current)

        # Phase A: point ``current`` at the committed generation BEFORE any
        # uncommitted tree is removed, whenever that generation is already
        # present in releases/. For a same-version replacement the committed
        # tree is parked in .trash and is restored in Phase B instead.
        if committed_current and not same_version:
            problem = _committed_release_problem(paths, committed_current)
            if problem:
                failures.append(problem)
            else:
                pointer_problem = _current_pointer_problem(
                    paths, committed_current
                )
                if pointer_problem:
                    err = _restore_current(paths, committed_current)
                    if err:
                        failures.append(err)
                    else:
                        actions.append(
                            (
                                "relink",
                                f"{paths.current} -> releases/{committed_current}",
                            )
                        )
        elif not committed_current and os.path.lexists(paths.current):
            if os.path.islink(paths.current):
                try:
                    os.unlink(paths.current)
                    actions.append(("remove-current", paths.current))
                except OSError as exc:
                    failures.append(f"cannot remove {paths.current}: {exc}")
            else:
                failures.append(
                    f"{paths.current} exists and is not a symlink"
                )
        if failures:
            return actions, failures, manifest_changed

        # Phase B: reconcile the uncommitted replacement / parked backup.
        if backup_exists:
            backup_problem = _backup_problem(paths, backup, version)
            if backup_problem:
                failures.append(backup_problem)
                return actions, failures, manifest_changed
            if target and os.path.lexists(target):
                err = _remove_uncommitted_tree(
                    target, paths.releases_dir, version
                )
                if err:
                    failures.append(err)
                    return actions, failures, manifest_changed
                actions.append(("remove-uncommitted", target))
            elif not target:
                failures.append("journal backup exists but version is missing")
                return actions, failures, manifest_changed
            try:
                os.makedirs(paths.releases_dir, exist_ok=True)
                os.rename(backup, target)
                actions.append(("restore-trash", f"{backup} -> {target}"))
            except OSError as exc:
                failures.append(f"cannot restore {backup} -> {target}: {exc}")
                return actions, failures, manifest_changed
        elif journal.get("had_target") is False and target and os.path.lexists(target):
            # Target did not exist before: anything here is the uncommitted
            # new release.
            err = _remove_uncommitted_tree(target, paths.releases_dir, version)
            if err:
                failures.append(err)
                return actions, failures, manifest_changed
            actions.append(("remove-uncommitted", target))

        # Verify the committed generation and pointer before declaring
        # convergence. Restore the pointer if it disagrees.
        if committed_current:
            problem = _committed_release_problem(paths, committed_current)
            if problem:
                failures.append(problem)
            else:
                pointer_problem = _current_pointer_problem(
                    paths, committed_current
                )
                if pointer_problem:
                    err = _restore_current(paths, committed_current)
                    if err:
                        failures.append(err)
                    else:
                        actions.append(
                            (
                                "relink",
                                f"{paths.current} -> releases/{committed_current}",
                            )
                        )
        elif os.path.islink(paths.current):
            try:
                os.unlink(paths.current)
                actions.append(("remove-current", paths.current))
            except OSError as exc:
                failures.append(f"cannot remove {paths.current}: {exc}")
        if failures:
            return actions, failures, manifest_changed

        if journal.get("launcher_was_owned") is False and _file_is_ours(
            paths.launcher
        ):
            err = remove_if_ours(paths.launcher)
            if err:
                failures.append(err)
            else:
                actions.append(("remove-launcher", paths.launcher))
        if journal.get("autostart_was_owned") is False and _autostart_is_ours(
            paths
        ):
            err = remove_if_ours(paths.autostart)
            if err:
                failures.append(err)
            else:
                actions.append(("remove-autostart", paths.autostart))
        if not failures:
            try:
                clear_journal(paths)
                actions.append(("clear-journal", journal_path(paths)))
            except InstallerError as exc:
                failures.append(str(exc))
        return actions, failures, manifest_changed

    if op == "deactivate":
        # User intent is "disabled": converge to no autostart, not back to
        # the pre-deactivate manifest that still claimed autostart=True.
        if _autostart_is_ours(paths):
            try:
                safe_rmfile(paths.autostart, paths.autostart_dir)
                actions.append(("remove-autostart", paths.autostart))
            except InstallerError as exc:
                failures.append(str(exc))
        if not failures:
            manifest["autostart_preferred"] = bool(journal.get("preferred"))
            manifest["autostart"] = False
            manifest["deactivated"] = True
            manifest["transaction"] = journal.get("txid")
            manifest["owned"].pop(paths.autostart, None)
            manifest_changed = True
            actions.append(("converge-deactivate", "autostart disabled"))
            # The caller persists the manifest and then clears the journal,
            # so a crash between the two replays idempotently instead of
            # resurrecting the disabled autostart entry.
        return actions, failures, manifest_changed

    failures.append(
        f"unknown transaction op {op!r} in {journal_path(paths)}; inspect manually"
    )
    return actions, failures, manifest_changed


def reconcile_pending_transaction(paths: Paths) -> "list[str]":
    """Converge a journaled transaction before a new mutating command runs.

    If the journal's txid already matches the manifest the commit succeeded
    and leftover cleanup is completed; otherwise the transaction is rolled
    back to the committed generation. Returns unresolved failures (empty
    when the installation is back at the durable commit boundary)."""
    try:
        journal = load_journal(paths)
    except InstallerError as exc:
        return [str(exc)]
    if journal is None:
        return []
    manifest = (
        load_manifest(paths) if os.path.exists(paths.manifest)
        else new_manifest()
    )
    committed = manifest.get("transaction") == journal.get("txid")
    actions, failures, manifest_changed = _recover_transaction(
        paths, manifest, journal, committed
    )
    for action, detail in actions:
        print(f"recovered interrupted transaction: {action:18} {detail}")
    if manifest_changed and not failures:
        try:
            save_manifest(paths, manifest)
            clear_journal(paths)
        except Exception as exc:  # InstallerError / OSError
            failures.append(f"cannot persist reconciled manifest: {exc}")
    if failures:
        print("warning: pending transaction could not be fully reconciled:")
        for failure in failures:
            print(f"  - {failure}")
    return failures


def _require_reconciled(paths: Paths) -> None:
    """Mutating commands call this before touching state so an interrupted
    transaction is always converged (never silently adopted or overwritten).
    Refuses to proceed when reconciliation cannot complete."""
    failures = reconcile_pending_transaction(paths)
    if failures:
        raise InstallerError(
            "cannot proceed: an interrupted transaction could not be "
            "reconciled: " + "; ".join(failures) + ". Run 'repair', then retry."
        )


def _converge_failed_transaction(paths: Paths, journal: dict) -> "list[str]":
    """Converge an uncommitted transaction after an in-process failure.

    Uses the same recovery path as ``repair`` so a clean rollback clears the
    journal and an incomplete rollback *keeps* it for a later repair/install
    to finish. Returns unresolved failures (empty on success)."""
    manifest = (
        load_manifest(paths) if os.path.exists(paths.manifest)
        else new_manifest()
    )
    actions, failures, manifest_changed = _recover_transaction(
        paths, manifest, journal, committed=False
    )
    for action, detail in actions:
        print(f"rollback: {action:18} {detail}")
    if manifest_changed and not failures:
        try:
            save_manifest(paths, manifest)
            clear_journal(paths)
        except Exception as exc:  # InstallerError / OSError
            failures.append(f"cannot persist reconciled manifest: {exc}")
    if failures:
        for failure in failures:
            print(f"warning: rollback incomplete: {failure}")
        print(
            "warning: the transaction journal was kept; run 'repair' to "
            "finish reconciling the failed transaction"
        )
    return failures


_SUPER_SHORTCUT_DESKTOP_NAME = "qs-kde-launcher-toggle.desktop"
_SUPER_SHORTCUT_MARKER = "X-QS-KDE-Managed=true"
_SUPER_SHORTCUT_BACKUP_NAME = "super_launcher_backup.json"


def _is_managed_super_desktop(path: str) -> bool:
    if not path or os.path.islink(path) or not os.path.isfile(path):
        return False
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            return _SUPER_SHORTCUT_MARKER in fh.read()
    except OSError:
        return False


def _find_super_shortcut_helper(paths: Paths) -> "str | None":
    candidates = []
    if os.path.islink(paths.current):
        target = os.readlink(paths.current)
        if target.startswith("releases" + os.sep):
            candidates.append(
                os.path.join(
                    paths.data_root,
                    target,
                    "services",
                    "kwin",
                    "scripts",
                    "kwin-super-launcher.py",
                )
            )
    repo_helper = os.path.abspath(
        os.path.join(
            os.path.dirname(os.path.realpath(__file__)),
            "..",
            "services",
            "kwin",
            "scripts",
            "kwin-super-launcher.py",
        )
    )
    candidates.append(repo_helper)
    for cand in candidates:
        if os.path.isfile(cand) and not os.path.islink(cand):
            return cand
    return None


def _cleanup_managed_super_shortcut(paths: Paths, dry_run: bool = False) -> None:
    """Clean up QS-KDE's managed KGlobalAccel Super shortcut desktop entry and
    restore any backed-up prior KDE Meta shortcut during uninstall or rollback.

    Handles both the canonical `$XDG_DATA_HOME/kglobalaccel/` path and any
    legacy managed entry under `$XDG_DATA_HOME/applications/`, plus both the
    session-global `$XDG_STATE_HOME/quickshell-kde/super_launcher_backup.json`
    and legacy `$XDG_CONFIG_HOME/quickshell-kde/super_launcher_backup.json`.
    Never touches symlinks, unmanaged desktop files, or user config files
    other than clearing the canonical state backup once restoration succeeds.
    """
    kglobalaccel_dir = os.path.join(paths.data_home, "kglobalaccel")
    apps_dir = os.path.join(paths.data_home, "applications")
    kglobalaccel_desktop = os.path.join(kglobalaccel_dir, _SUPER_SHORTCUT_DESKTOP_NAME)
    legacy_desktop = os.path.join(apps_dir, _SUPER_SHORTCUT_DESKTOP_NAME)
    state_backup_path = os.path.join(paths.user_state_dir, _SUPER_SHORTCUT_BACKUP_NAME)
    legacy_backup_path = os.path.join(paths.user_config_dir, _SUPER_SHORTCUT_BACKUP_NAME)

    managed_desktops = [
        p for p in (kglobalaccel_desktop, legacy_desktop) if _is_managed_super_desktop(p)
    ]
    has_state_backup = not os.path.islink(state_backup_path) and os.path.isfile(state_backup_path)
    has_legacy_backup = not os.path.islink(legacy_backup_path) and os.path.isfile(legacy_backup_path)
    has_backup = has_state_backup or has_legacy_backup
    display_backup = state_backup_path if has_state_backup else legacy_backup_path
    if not managed_desktops and not has_backup:
        return

    if dry_run:
        for dpath in managed_desktops:
            print(f"  {'shortcut':12} {dpath}")
        if has_backup:
            print(
                f"  {'restore':12} restore backed-up KDE Meta shortcut from {display_backup}"
            )
        return

    helper = _find_super_shortcut_helper(paths)
    if helper:
        try:
            proc = subprocess.run(
                [
                    sys.executable,
                    helper,
                    "disable",
                    "--kglobalaccel-dir",
                    kglobalaccel_dir,
                    "--apps-dir",
                    apps_dir,
                    "--config-dir",
                    paths.user_config_dir,
                    "--state-dir",
                    paths.user_state_dir,
                    "--force",
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            payload = {}
            raw = (proc.stdout or "").strip()
            if raw:
                try:
                    payload = json.loads(raw)
                except ValueError:
                    payload = {}
            if payload.get("restoredOwner"):
                comp = payload["restoredOwner"].get("component", "previous KDE owner")
                print(f"  restored     KDE Meta shortcut ({comp})")
            elif payload.get("removedDesktop"):
                for dpath in managed_desktops:
                    print(f"  removed      {dpath}")
            if payload.get("hasBackup"):
                kept_path = payload.get("backupPath") or display_backup
                print(
                    f"  note: shortcut backup preserved at {kept_path} "
                    "(KGlobalAccel was unreachable during cleanup; restore in KDE System Settings -> Shortcuts)"
                )
            return
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"  warning: super shortcut cleanup helper failed: {exc}")

    # Fallback when helper script is missing: only unlink marker-verified non-symlink desktop files.
    for dpath in managed_desktops:
        try:
            os.unlink(dpath)
            print(f"  removed      {dpath}")
        except OSError as exc:
            print(f"  warning: cannot remove {dpath}: {exc}")
    if has_backup:
        print(
            f"  note: shortcut backup preserved at {display_backup}; "
            "restore Meta in KDE System Settings -> Shortcuts if needed"
        )


def cmd_uninstall(args, paths: Paths) -> int:
    if not os.path.isdir(paths.data_root):
        raise InstallerError(
            f"no installation manifest at {paths.manifest}; nothing is "
            "installed (or the installation is corrupt). Run 'install' first."
        )
    if not os.path.exists(paths.manifest) and not os.path.lexists(
        journal_path(paths)
    ):
        raise InstallerError(
            f"no installation manifest at {paths.manifest}; nothing is "
            "installed (or the installation is corrupt). Run 'install' first."
        )

    with InstallerLock(paths, create=False):
        # Revalidate authoritative state UNDER the lock: a concurrent
        # installation may have committed between the pre-check and lock
        # acquisition. Never act on a stale observation.
        if not os.path.exists(paths.manifest):
            journal = load_journal(paths)
            if journal is None:
                raise InstallerError(
                    f"no installation manifest at {paths.manifest}; nothing "
                    "is installed (or the installation is corrupt). Run "
                    "'install' first."
                )
            # A crashed first install left debris but never committed a
            # manifest. Clean only installer-tagged / marker-valid debris.
            print("removing unfinished installer debris (no committed manifest):")
            if args.dry_run:
                print("[dry-run] no changes were made.")
                return EXIT_OK
            actions, failures = _recover_first_install(paths, journal)
            for action, detail in actions:
                print(f"  {action:18} {detail}")
            try:
                os.unlink(paths.lock)
            except OSError:
                pass
            for d in (paths.trash_dir, paths.releases_dir, paths.data_root):
                try:
                    os.rmdir(d)
                except OSError as exc:
                    if exc.errno != errno.ENOTEMPTY:
                        failures.append(f"cannot remove {d}: {exc}")
            if failures:
                print("uninstall completed with warnings:")
                for failure in failures:
                    print(f"  - {failure}")
                return EXIT_ERROR
            print("quickshell-kde uninstalled.")
            return EXIT_OK

        manifest = load_manifest(paths)
        journal = load_journal(paths)
        journal_uncommitted = bool(journal) and (
            manifest.get("transaction") != journal.get("txid")
        )
        print("removing installer-owned paths:")
        for path, meta in sorted(manifest["owned"].items()):
            print(f"  {meta.get('kind', '?'):12} {path}")
        if journal_uncommitted and journal.get("version"):
            extra = paths.release_path(journal["version"])
            if extra not in manifest["owned"] and os.path.lexists(extra):
                print(f"  {'debris':12} {extra}")
        if os.path.islink(paths.current):
            print(f"  {'symlink':12} {paths.current}")
        print(f"  {'manifest':12} {paths.manifest}")
        if os.path.isdir(paths.user_config_dir):
            print(f"  (preserved)  {paths.user_config_dir}")
        _cleanup_managed_super_shortcut(paths, dry_run=True)
        if args.dry_run:
            print("[dry-run] no changes were made.")
            return EXIT_OK

        # Restore any managed KDE Super shortcut BEFORE deleting release dirs
        # so the installed helper script is still available on disk.
        _cleanup_managed_super_shortcut(paths, dry_run=False)

        failures = []
        # Remove an uncommitted new-version tree the manifest never recorded
        # (a crashed update), marker-validated only.
        if journal_uncommitted and journal.get("version"):
            extra = paths.release_path(journal["version"])
            if extra not in manifest["owned"] and os.path.lexists(extra):
                err = _remove_uncommitted_tree(
                    extra, paths.releases_dir, journal.get("version")
                )
                if err:
                    failures.append(err)
                    print(f"warning: {err}")
                else:
                    print(f"  removed      {extra}")

        # Plain files first, then release directories.
        ordered = sorted(
            manifest["owned"].items(),
            key=lambda kv: 1 if kv[1].get("kind") == "release-dir" else 0,
        )
        for path, meta in ordered:
            kind = meta.get("kind")
            try:
                if kind == "release-dir":
                    if not os.path.lexists(path):
                        print(f"  already absent {path}")
                        continue
                    safe_rmtree(path, paths.releases_dir, meta.get("version"))
                elif kind in ("launcher", "autostart"):
                    if not os.path.lexists(path):
                        print(f"  already absent {path}")
                        continue
                    parent = paths.bin_dir if kind == "launcher" else paths.autostart_dir
                    safe_rmfile(path, parent)
                else:
                    print(
                        f"warning: unknown owned entry {path!r} ({kind!r}); "
                        "skipping"
                    )
            except InstallerError as exc:
                failures.append(str(exc))
                print(f"warning: {exc}")

        # Reclaim installer-owned debris left in .trash by crashed
        # transactions. Marker-scoped: foreign entries survive.
        reclaimed, reclaim_failures = reclaim_trash(paths)
        for path in reclaimed:
            print(f"  reclaimed    {path}")
        for failure in reclaim_failures:
            failures.append(failure)
            print(f"warning: {failure}")

        # Drop interrupted staging dirs and half-swapped temp links.
        stale_removed, stale_failures = clean_stale_staging(paths)
        for path in stale_removed:
            print(f"  cleaned      {path}")
        for failure in stale_failures:
            failures.append(failure)
            print(f"warning: {failure}")

        if os.path.islink(paths.current):
            link_target = os.readlink(paths.current)
            if link_target.startswith("releases" + os.sep):
                os.unlink(paths.current)
            else:
                failures.append(f"{paths.current} points outside releases/")
                print(
                    f"warning: {paths.current} -> {link_target} is not ours; "
                    "left in place"
                )
        elif os.path.exists(paths.current):
            failures.append(f"{paths.current} is not a symlink; left in place")
            print(f"warning: {paths.current} exists but is not a symlink; left in place")

        try:
            os.unlink(paths.manifest)
        except OSError as exc:
            failures.append(f"cannot remove manifest: {exc}")

        # Never clear the journal while required cleanup/removal remains
        # unresolved; it is the evidence a later repair needs.
        if not failures:
            try:
                clear_journal(paths)
            except InstallerError as exc:
                failures.append(str(exc))

        # Drop the lock file, then remove the directories we own when and
        # only when they are empty; anything the user parked next to our
        # files stays untouched.
        try:
            os.unlink(paths.lock)
        except OSError:
            pass
        for d in (paths.trash_dir, paths.releases_dir, paths.data_root):
            try:
                os.rmdir(d)  # ENOTEMPTY if foreign files remain
            except OSError as exc:
                if exc.errno != errno.ENOTEMPTY:
                    failures.append(f"cannot remove {d}: {exc}")
                else:
                    print(f"note: {d} kept (not empty)")

        if failures:
            print("uninstall completed with warnings:")
            for failure in failures:
                print(f"  - {failure}")
            return EXIT_ERROR
    print("quickshell-kde uninstalled.")
    if os.path.isdir(paths.user_config_dir):
        print(
            f"your configuration was preserved at {paths.user_config_dir} "
            "(remove it manually if you no longer need it)."
        )
    return EXIT_OK


def cmd_list(args, paths: Paths) -> int:
    if not os.path.exists(paths.manifest):
        print("no installation found.")
        return EXIT_OK
    manifest = load_manifest(paths)
    print(f"installation root: {paths.data_root}")
    current = manifest.get("current")
    previous = manifest.get("previous")
    for version in sorted(manifest.get("releases", {})):
        rel = manifest["releases"][version]
        exists = os.path.isdir(paths.release_path(version))
        marks = []
        if version == current:
            marks.append("current")
        if version == previous:
            marks.append("previous")
        status = " ".join(marks) or "-"
        print(
            f"  {version:40} {status:18} "
            f"files={rel.get('files', '?')} activated={rel.get('activated', '?')} "
            f"ondisk={'yes' if exists else 'NO'}"
        )
    if current and not os.path.isdir(paths.current):
        print("warning: 'current' symlink is missing or dangling")
    return EXIT_OK


def cmd_repair(args, paths: Paths) -> int:
    """Repair recoverable partial state without reinstalling a release.

    Conservative by design: it first reconciles an interrupted transaction
    against the durable commit boundary (the manifest), then regenerates
    installer-owned pointers/files and cleans interrupted-run leftovers.
    It never touches a foreign file, never deletes a committed release,
    and never edits user configuration.
    """
    if not os.path.isdir(paths.data_root):
        raise InstallerError(
            "no installation manifest; nothing to repair. Run 'install' first."
        )
    if not os.path.exists(paths.manifest) and not os.path.lexists(
        journal_path(paths)
    ):
        raise InstallerError(
            "no installation manifest; nothing to repair. Run 'install' first."
        )

    with InstallerLock(paths, create=False):
        # Revalidate authoritative state UNDER the lock so a concurrent
        # installation cannot commit between our observation and recovery.
        if not os.path.exists(paths.manifest):
            journal = load_journal(paths)
            if journal is None:
                raise InstallerError(
                    "no installation manifest; nothing to repair. Run "
                    "'install' first."
                )
            # A first install crashed before the durable commit: there is no
            # manifest to converge to, so every tagged artifact is debris.
            print("repair plan:")
            print(
                f"  {'rollback':18} interrupted first install "
                f"({journal.get('op')} {journal.get('version')})"
            )
            if args.dry_run:
                print("[dry-run] no changes were made.")
                return EXIT_OK
            actions, failures = _recover_first_install(paths, journal)
            for action, detail in actions:
                print(f"  {action:18} {detail}")
            if failures:
                print("repair completed with unresolved issues:")
                for failure in failures:
                    print(f"  - {failure}")
                return EXIT_ERROR
            print("repair: rolled back the interrupted first install.")
            return EXIT_OK

        manifest = load_manifest(paths)
        journal = load_journal(paths)
        plan = []  # (action, detail)
        recovery_actions = []
        recovery_failures = []
        manifest_changed = False

        if journal:
            committed = manifest.get("transaction") == journal.get("txid")
            if args.dry_run:
                plan.append(
                    (
                        "reconcile-journal",
                        f"{journal.get('op')} {journal.get('version')} "
                        f"({'committed' if committed else 'uncommitted'})",
                    )
                )
            else:
                (
                    recovery_actions,
                    recovery_failures,
                    manifest_changed,
                ) = _recover_transaction(paths, manifest, journal, committed)

        if recovery_actions:
            print("repair: reconciled interrupted transaction:")
            for action, detail in recovery_actions:
                print(f"  {action:18} {detail}")
        if recovery_failures:
            # A blocking recovery failure must stop unrelated repair
            # mutations; the journal is kept as recovery evidence.
            print("repair: interrupted transaction could not be reconciled:")
            for failure in recovery_failures:
                print(f"  - {failure}")
            return EXIT_ERROR

        for leftover in clean_stale_staging_plan(paths):
            plan.append(("clean-leftover", leftover))

        current = manifest.get("current")
        if current:
            target = paths.release_path(current)
            want = os.path.join("releases", current)
            exists = os.path.isdir(target)
            if not exists:
                # An interrupted same-version replacement moves the old tree
                # into .trash before the new one is renamed in. Recover it.
                trashed = find_trashed_release(paths, current)
                if trashed:
                    plan.append(("restore-trash", (trashed, target)))
                    exists = True
                else:
                    plan.append(
                        (
                            "unrepairable",
                            f"current release {current!r} is missing on disk; "
                            "reinstall that version",
                        )
                    )
            if exists:
                if os.path.lexists(paths.current) and not os.path.islink(paths.current):
                    plan.append(
                        (
                            "unrepairable",
                            f"{paths.current} exists and is not a symlink; "
                            "move it aside manually",
                        )
                    )
                elif not (
                    os.path.islink(paths.current)
                    and os.readlink(paths.current) == want
                ):
                    plan.append(("relink", f"{paths.current} -> {want}"))

        launcher_ok = (
            os.path.isfile(paths.launcher)
            and not os.path.islink(paths.launcher)
            and INSTALLER_TAG in read_head(paths.launcher)
            and os.access(paths.launcher, os.X_OK)
        )
        if not launcher_ok:
            if os.path.exists(paths.launcher) and INSTALLER_TAG not in read_head(
                paths.launcher
            ):
                plan.append(
                    (
                        "unrepairable",
                        f"{paths.launcher} is a foreign file; not overwriting it",
                    )
                )
            else:
                plan.append(("rewrite-launcher", paths.launcher))

        if manifest.get("autostart") and not os.path.isfile(paths.autostart):
            plan.append(("rewrite-autostart", paths.autostart))

        fixable = [p for p in plan if p[0] != "unrepairable"]
        if not plan and not recovery_actions:
            if manifest_changed:
                save_manifest(paths, manifest)
                try:
                    clear_journal(paths)
                except InstallerError as exc:
                    print("repair completed with unresolved issues:")
                    print(f"  - {exc}")
                    return EXIT_ERROR
                print("repair: converged interrupted transaction.")
                return EXIT_OK
            print("repair: installation is already consistent; nothing to do.")
            return EXIT_OK
        if plan:
            print("repair plan:")
            for action, detail in plan:
                print(f"  {action:18} {detail}")
        if args.dry_run:
            print("[dry-run] no changes were made.")
            return EXIT_OK

        failures = []
        for action, detail in plan:
            try:
                if action == "clean-leftover":
                    if os.path.isdir(detail) and not os.path.islink(detail):
                        shutil.rmtree(detail)
                    elif os.path.islink(detail):
                        os.unlink(detail)
                    if os.path.lexists(detail):
                        failures.append(
                            f"could not fully remove leftover {detail}"
                        )
                elif action == "restore-trash":
                    trashed, target = detail
                    os.rename(trashed, target)
                    read_release_marker(target, manifest.get("current"))
                elif action == "relink":
                    err = _restore_current(paths, manifest.get("current"))
                    if err:
                        raise InstallerError(err)
                elif action == "rewrite-launcher":
                    write_launcher(paths)
                    manifest["owned"][paths.launcher] = {"kind": "launcher"}
                elif action == "rewrite-autostart":
                    write_autostart(paths)
                    manifest["owned"][paths.autostart] = {"kind": "autostart"}
                elif action == "unrepairable":
                    failures.append(detail)
            except (OSError, InstallerError) as exc:
                failures.append(f"{action} failed: {exc}")
        if fixable or manifest_changed:
            save_manifest(paths, manifest)
        if manifest_changed and not failures:
            try:
                clear_journal(paths)
            except InstallerError as exc:
                failures.append(str(exc))
        if failures:
            print("repair completed with unresolved issues:")
            for failure in failures:
                print(f"  - {failure}")
            return EXIT_ERROR
    print(f"repair: applied {len(fixable)} fix(es).")
    return EXIT_OK


def find_trashed_release(paths: Paths, version: str) -> "str | None":
    """Find a valid, marker-checked same-version tree parked in .trash by an
    interrupted reinstall. Returns its path or None. Never follows symlinks."""
    if os.path.islink(paths.trash_dir) or not os.path.isdir(paths.trash_dir):
        return None
    prefix = version + "-"
    for name in sorted(os.listdir(paths.trash_dir)):
        if not name.startswith(prefix):
            continue
        candidate = os.path.join(paths.trash_dir, name)
        if os.path.islink(candidate) or not os.path.isdir(candidate):
            continue
        if _managed_child_problem(candidate, paths.trash_dir):
            continue
        try:
            read_release_marker(candidate, version)
        except InstallerError:
            continue
        return candidate
    return None


def clean_stale_staging_plan(paths: Paths) -> list:
    """List (without removing) leftover staging dirs and tmp symlinks."""
    leftovers = []
    if os.path.isdir(paths.releases_dir):
        for name in os.listdir(paths.releases_dir):
            if name.startswith(STAGING_PREFIX):
                leftovers.append(os.path.join(paths.releases_dir, name))
    if os.path.isdir(paths.data_root):
        for name in os.listdir(paths.data_root):
            if name.startswith(CURRENT_NAME + ".tmp-"):
                leftovers.append(os.path.join(paths.data_root, name))
    return leftovers


def cmd_deactivate(args, paths: Paths) -> int:
    """Disable automatic startup and hand the session back to Plasma.

    This never signals or kills a running shell: stopping a live process is
    the user's decision. It removes only the installer-owned autostart entry
    and leaves releases, the launcher and user configuration in place, so
    `activate` can restore the previous behavior.
    """
    with InstallerLock(paths, create=False):
        if not args.dry_run:
            _require_reconciled(paths)
        manifest = load_manifest(paths)
        autostart_ours = (
            os.path.isfile(paths.autostart)
            and not os.path.islink(paths.autostart)
            and INSTALLER_TAG in read_head(paths.autostart)
        )
        # Preserve the recorded preference across repeated deactivate calls,
        # otherwise a second deactivate would forget that autostart was once
        # on and activate would no longer restore it.
        preferred = (
            bool(manifest.get("autostart_preferred"))
            or bool(manifest.get("autostart"))
            or autostart_ours
        )
        print("deactivate plan:")
        if autostart_ours:
            print(f"  {'remove autostart':18} {paths.autostart}")
        else:
            print("  (autostart was not enabled)")
        print(f"  {'keep releases':18} {paths.releases_dir}")
        print(f"  {'keep launcher':18} {paths.launcher}")
        if os.path.isdir(paths.user_config_dir):
            print(f"  {'keep config':18} {paths.user_config_dir}")
        if args.dry_run:
            print("[dry-run] no changes were made.")
            return EXIT_OK

        # Record the user's "disabled" intent BEFORE mutating anything. If
        # the run dies before the manifest commit, repair reads this journal
        # and converges to disabled instead of resurrecting autostart from
        # the stale committed manifest.
        txid = uuid.uuid4().hex
        write_journal(
            paths,
            {
                "schema": SCHEMA_VERSION,
                "app": APP_NAME,
                "txid": txid,
                "op": "deactivate",
                "version": manifest.get("current"),
                "preferred": preferred,
            },
        )
        if autostart_ours:
            try:
                safe_rmfile(paths.autostart, paths.autostart_dir)
            except InstallerError as exc:
                print(f"warning: {exc}")
                return EXIT_ERROR
            manifest["owned"].pop(paths.autostart, None)
        manifest["autostart_preferred"] = preferred
        manifest["autostart"] = False
        manifest["deactivated"] = True
        manifest["transaction"] = txid
        save_manifest(paths, manifest)
        clear_journal(paths)

    print("deactivated: autostart is off; the shell will not start at login.")
    print(
        "if a shell instance is running, stop that instance yourself, e.g. "
        f"'{paths.launcher} kill'. Logging out or restarting returns you to "
        "your normal Plasma desktop."
    )
    return EXIT_OK


def cmd_activate(args, paths: Paths) -> int:
    """Re-enable the shell after `deactivate` (reversible activation).

    Restores the autostart entry only if it was enabled before deactivation
    or if ``--enable-autostart`` is passed; otherwise the shell stays a
    manual launch.
    """
    with InstallerLock(paths, create=False):
        if not args.dry_run:
            _require_reconciled(paths)
        manifest = load_manifest(paths)
        want_autostart = bool(args.enable_autostart) or bool(
            manifest.get("autostart_preferred")
        )
        print("activate plan:")
        print(f"  {'clear deactivated':18} yes")
        if want_autostart:
            print(f"  {'restore autostart':18} {paths.autostart}")
        else:
            print("  (autostart stays disabled; launch manually)")
        if args.dry_run:
            print("[dry-run] no changes were made.")
            return EXIT_OK

        manifest["deactivated"] = False
        if want_autostart:
            write_autostart(paths)
            manifest["owned"][paths.autostart] = {"kind": "autostart"}
            manifest["autostart"] = True
        save_manifest(paths, manifest)
    print(f"activated: launch with '{paths.launcher}'.")
    return EXIT_OK


def cmd_prune(args, paths: Paths) -> int:
    """Remove old, non-active releases, keeping the newest N.

    ``current`` and ``previous`` are never removed. Explicit-only: there is
    no automatic pruning during install/update.
    """
    if args.keep is None or args.keep < 0:
        raise InstallerError("prune requires --keep N with N >= 0.")
    with InstallerLock(paths, create=False):
        manifest = load_manifest(paths)
        problems, _warnings = _consistency_problems(paths, manifest)
        if problems:
            raise InstallerError(
                "refusing to prune: installation state is inconsistent "
                "(" + "; ".join(problems) + "). Run 'repair' or reinstall first."
            )
        current = manifest.get("current")
        previous = manifest.get("previous")
        protected = {current, previous}
        # Protect whatever the live symlink actually points at, even if it
        # disagrees with the manifest's current field.
        if os.path.islink(paths.current):
            link = os.readlink(paths.current)
            prefix = "releases" + os.sep
            if link.startswith(prefix):
                protected.add(link[len(prefix):])
        candidates = [
            version
            for version in manifest.get("releases", {})
            if version not in protected
        ]
        candidates.sort(
            key=lambda v: manifest["releases"][v].get("activated", ""),
            reverse=True,
        )
        doomed = candidates[args.keep:]
        if not doomed:
            print(
                f"prune: nothing to remove "
                f"({len(candidates)} removable release(s), keep={args.keep})."
            )
            return EXIT_OK
        print(f"prune: keeping current={current!r}, previous={previous!r}, "
              f"and the {args.keep} newest removable release(s).")
        for version in doomed:
            print(f"  remove {version}")
        if args.dry_run:
            print("[dry-run] no changes were made.")
            return EXIT_OK
        failures = []
        for version in doomed:
            directory = paths.release_path(version)
            try:
                safe_rmtree(directory, paths.releases_dir, version)
            except InstallerError as exc:
                failures.append(str(exc))
                print(f"warning: {exc}")
                continue
            manifest["releases"].pop(version, None)
            manifest["owned"].pop(directory, None)
        save_manifest(paths, manifest)
        if failures:
            return EXIT_ERROR
    print(f"prune: removed {len(doomed)} release(s).")
    return EXIT_OK


# ---------------------------------------------------------------------------
# Doctor
# ---------------------------------------------------------------------------

REQUIRED_TOOLS = [
    ("quickshell", "Wayland layer-shell QML host", "quickshell (upstream release / AUR quickshell-git)"),
    ("qdbus6", "D-Bus IPC for KWin workspace, window and brightness calls", "qt6-tools"),
    ("kdotool", "active-window query and KWin script actions", "kdotool (AUR)"),
    ("gio", "application launching and URI opening", "glib2"),
    ("python3", "XDG desktop-entry parser and display discovery helpers", "python"),
    ("dbus-monitor", "brightness change signals", "dbus"),
    ("wpctl", "PipeWire/WirePlumber audio control", "wireplumber"),
    ("loginctl", "session lock from the power menu", "systemd"),
]

RECOMMENDED_TOOLS = [
    ("kcmshell6", "opening KDE control modules", "kde-cli-tools"),
    ("systemsettings", "opening KDE system settings", "systemsettings"),
    ("upower", "battery percentage and AC state", "upower"),
    ("fc-list", "font family checks (Noto Sans / Hack)", "fontconfig"),
]


def detect_tool_version(
    name: str, version_args: "list", env: "dict | None" = None
) -> str:
    """Run ``name version_args`` and return the first version-looking token.

    Returns ``""`` when the tool is absent or does not report a version.
    Never raises: diagnostics must not crash on a broken tool.
    """
    env = env if env is not None else dict(os.environ)
    executable = shutil.which(name, path=env.get("PATH"))
    if not executable:
        return ""
    try:
        proc = subprocess.run(
            [executable, *version_args],
            capture_output=True,
            text=True,
            timeout=15,
            env=env,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    output = f"{proc.stdout}\n{proc.stderr}"
    match = re.search(r"\d+(?:\.\d+){1,3}", output)
    return match.group(0) if match else ""


def missing_required_tools(env: "dict | None" = None) -> list:
    env = env if env is not None else dict(os.environ)
    return [
        name
        for name, _role, _package in REQUIRED_TOOLS
        if not shutil.which(name, path=env.get("PATH"))
    ]


def _consistency_problems(paths: Paths, manifest: dict) -> "tuple[list, list]":
    """Cross-check manifest against the on-disk state.

    Returns (problems, warnings): problems make doctor fail (the shell
    cannot run from this installation), warnings are cosmetic."""
    problems = []
    warnings = []
    current = manifest.get("current")
    if current:
        if not os.path.islink(paths.current):
            problems.append(f"'current' symlink missing (manifest says {current})")
        else:
            target = os.readlink(paths.current)
            expected = os.path.join("releases", current)
            if target != expected:
                problems.append(
                    f"'current' -> {target} but manifest says {expected}"
                )
    for version in manifest.get("releases", {}):
        release_dir = paths.release_path(version)
        if not os.path.isdir(release_dir):
            problems.append(f"release {version} is in the manifest but missing on disk")
    if os.path.isdir(paths.releases_dir):
        known = {v for v in manifest.get("releases", {})}
        for name in os.listdir(paths.releases_dir):
            if name.startswith(".") or name in known:
                continue
            warnings.append(
                f"release directory {name!r} is on disk but not in the "
                "manifest (orphan; it will NOT be removed by uninstall)"
            )
    try:
        journal = load_journal(paths)
    except InstallerError as exc:
        problems.append(
            f"{exc} (left untouched; inspect it manually before removing it)"
        )
        journal = None
    if journal:
        if manifest.get("transaction") != journal.get("txid"):
            problems.append(
                f"pending uncommitted {journal.get('op')} transaction "
                f"({journal.get('version')}): disk state diverges from the "
                "committed manifest; run 'repair'"
            )
        else:
            warnings.append(
                "interrupted transaction cleanup is incomplete (committed "
                "generation is active); run 'repair' to reclaim debris"
            )
    return problems, warnings


def cmd_doctor(args, paths: Paths) -> int:
    print(f"installation root: {paths.data_root}")
    problems = []
    warnings = []

    print("\nRequired runtime tools:")
    qs_path_found = None
    for name, role, package in REQUIRED_TOOLS:
        found = shutil.which(name)
        if not found:
            print(f"  [MISSING] {name:16} {role}")
            print(f"            install: {package} (Arch names; adapt for your distro)")
            problems.append(name)
            continue
        detail = found
        if name == "quickshell":
            qs_path_found = found
            reported = detect_tool_version("quickshell", ["--version"])
            if reported:
                if version_at_least(
                    parse_version_tuple(reported),
                    parse_version_tuple(QUICKSHELL_MIN_VERSION),
                ):
                    detail = f"{found} (version {reported} >= {QUICKSHELL_MIN_VERSION})"
                else:
                    detail = (
                        f"{found} (version {reported} < required "
                        f"{QUICKSHELL_MIN_VERSION})"
                    )
                    print(f"  [TOO OLD] {name:16} {detail}")
                    print(
                        f"            install: Quickshell "
                        f"{QUICKSHELL_MIN_VERSION}+ (upstream release / "
                        "AUR quickshell-git)"
                    )
                    problems.append(f"{name}-version")
                    continue
            else:
                detail = f"{found} (version not reported)"
        print(f"  [ok]      {name:16} {detail}")

    if qs_path_found:
        compat = detect_quickshell_qt_compatibility(qs_path_found)
        if compat["status"] == "warning":
            print(f"  [WARN]    {'quickshell-qt':16} {compat['summary']}")
            if compat.get("remediation"):
                print(f"            remediation: {compat['remediation']}")
            warnings.append("quickshell-qt-compat")
        elif compat["status"] == "verified":
            print(f"  [ok]      {'quickshell-qt':16} {compat['summary']}")
        else:
            print(f"  [note]    {'quickshell-qt':16} {compat['summary']}")

    print("\nRecommended tools:")
    for name, role, package in RECOMMENDED_TOOLS:
        found = shutil.which(name)
        if found:
            print(f"  [ok]      {name:16} {found}")
        else:
            print(f"  [absent]  {name:16} {role} (install: {package})")
            warnings.append(name)

    # Optional native bridge: build components and current artifact state.
    print("\nOptional native KWin event bridge:")
    build = build_tool_status()
    qt_ok = bool(build["qt_version"]) and version_at_least(
        parse_version_tuple(build["qt_version"]),
        parse_version_tuple(QT6_MIN_VERSION),
    )
    tool_lines = (
        ("cmake", build["cmake"], "cmake >= 3.21"),
        ("C++17 compiler", build["compiler"], "g++ / clang++"),
        (
            f"Qt6 {QT6_MIN_VERSION}+ (Qml, DBus)",
            build["qt_version"] if qt_ok else None,
            "qt6-base-dev + qt6-declarative-dev (Debian) / qt6-base + "
            "qt6-declarative (Arch)",
        ),
    )
    build_ready = True
    for label, value, hint in tool_lines:
        if value:
            print(f"  [ok]      {label:24} {value}")
        else:
            build_ready = False
            print(f"  [absent]  {label:24} build hint: {hint}")
    if not build_ready:
        print(
            "            (only needed for --build-bridge; the snapshot "
            "fallback works without it)"
        )

    if shutil.which("fc-list"):
        try:
            result = subprocess.run(
                ["fc-list", ":", "family"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            families = set(result.stdout.split())
            for font in ("Noto", "Hack"):
                hit = any(f.startswith(font) for f in families)
                print(f"  [{'ok' if hit else 'absent'}]     font family {font}")
        except subprocess.SubprocessError:
            print("  [unknown] font check failed to run fc-list")

    print("\nInstallation health:")
    if os.path.exists(paths.manifest):
        try:
            manifest = load_manifest(paths)
            current = manifest.get("current")
            print(f"  [ok]      manifest {paths.manifest}")
            if current:
                current_dir = paths.release_path(current)
                try:
                    read_release_marker(current_dir, current)
                    print(f"  [ok]      current release {current} (marker valid)")
                except InstallerError as exc:
                    print(f"  [BROKEN]  current release: {exc}")
                    problems.append("current-release")
                bridge_root = os.path.join(current_dir, BRIDGE_REL_DIR)
                if os.path.isdir(bridge_root):
                    plugin = os.path.join(bridge_root, BRIDGE_PLUGIN_SO)
                    library = os.path.join(bridge_root, BRIDGE_LIBRARY_SO)
                    if os.path.isfile(plugin) and os.path.isfile(library):
                        # Presence + ELF magic is a static check only. It
                        # does not establish protocol compatibility with the
                        # running Quickshell/Qt build or prove that the QML
                        # plugin actually loads. Say so explicitly instead of
                        # reporting the pair as healthy.
                        static_problem = bridge_artifact_problem(bridge_root)
                        if static_problem is None:
                            print(
                                "  [note]    compiled KWin event bridge: "
                                "required artifacts present (both .so "
                                "present); static ELF check passed; protocol "
                                "compatibility not established and runtime "
                                "plugin loadability not verified "
                                "(use the offscreen bridge load check)"
                            )
                        else:
                            print(
                                "  [note]    compiled KWin event bridge "
                                "artifacts present (both .so present) but the "
                                f"static check failed: {static_problem}"
                            )
                            warnings.append("bridge-invalid")
                    elif os.path.isfile(plugin) or os.path.isfile(library):
                        # A lone artifact never loads: RUNPATH=$ORIGIN needs
                        # the sibling library. Flag it, but it is optional.
                        print(
                            "  [note]    partial KWin event bridge artifact "
                            "(one .so missing); fallback used"
                        )
                        warnings.append("bridge-partial")
                    else:
                        print(
                            "  [note]    compiled KWin event bridge absent "
                            "(optional; snapshot fallback used)"
                        )
            else:
                print("  [note]    no release activated yet")
            consistency_problems, consistency_warnings = _consistency_problems(
                paths, manifest
            )
            for problem in consistency_problems:
                print(f"  [BROKEN]  {problem}")
                problems.append("consistency")
            for warning in consistency_warnings:
                print(f"  [note]    {warning}")
                warnings.append("orphan")
        except InstallerError as exc:
            print(f"  [BROKEN]  {exc}")
            problems.append("manifest")
    else:
        journal = None
        invalid_journal = None
        if os.path.isdir(paths.data_root):
            try:
                journal = load_journal(paths)
            except InstallerError as exc:
                invalid_journal = str(exc)
        if invalid_journal:
            print(f"  [BROKEN]  {invalid_journal}")
            problems.append("journal")
        elif journal:
            print(
                "  [BROKEN]  interrupted "
                f"{journal.get('op')} transaction ({journal.get('version')}): "
                "no committed manifest; run 'repair' or 'uninstall'"
            )
            problems.append("journal")
        else:
            print("  [note]    not installed (no manifest)")

    if os.path.islink(paths.current) and not os.path.exists(paths.current):
        print(f"  [BROKEN]  {paths.current} is dangling")
        problems.append("current-symlink")

    stale = []
    if os.path.isdir(paths.releases_dir):
        stale = [
            os.path.join(paths.releases_dir, n)
            for n in os.listdir(paths.releases_dir)
            if n.startswith(STAGING_PREFIX)
        ]
    if stale:
        print("  [note]    interrupted-install leftovers (cleaned by the next install):")
        for path in stale:
            print(f"            {path}")
    else:
        print("  [ok]      no staging leftovers")

    if os.path.isdir(paths.user_config_dir):
        print(
            f"  [ok]      user configuration present at {paths.user_config_dir} "
            "(preserved by uninstall)"
        )
    else:
        print(f"  [note]    no user configuration yet at {paths.user_config_dir}")

    if os.path.isfile(paths.autostart):
        print(f"  [ok]      autostart enabled ({paths.autostart})")
    else:
        print("  [note]    autostart disabled (default)")

    print()
    if problems:
        print(f"doctor: {len(problems)} problem(s): {', '.join(problems)}")
        print("Fix the problems above, then re-run doctor.")
        return EXIT_DOCTOR
    if warnings:
        print(f"doctor: OK with {len(warnings)} warning(s); review the notes above.")
        return EXIT_OK
    print("doctor: all checks passed.")
    return EXIT_OK


def find_installed_shell_pids(paths: Paths) -> list:
    """Return PIDs of running Quickshell instances scoped strictly to THIS
    installation's ``current/shell.qml`` (current UID only)."""
    if not os.path.isdir("/proc"):
        return []
    shell_link = os.path.join(paths.current, "shell.qml")
    targets = {shell_link}
    try:
        targets.add(os.path.realpath(shell_link))
    except OSError:
        pass
    my_uid = os.getuid()
    pids = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit() or int(entry) == os.getpid():
            continue
        pdir = os.path.join("/proc", entry)
        try:
            if os.stat(pdir).st_uid != my_uid:
                continue
            with open(os.path.join(pdir, "cmdline"), "rb") as fh:
                argv = [a.decode("utf-8", errors="replace") for a in fh.read().split(b"\x00") if a]
        except OSError:
            continue
        if not argv or os.path.basename(argv[0]) != "quickshell":
            continue
        for i, arg in enumerate(argv[1:], start=1):
            cand = None
            if arg in ("-p", "--path") and i + 1 < len(argv):
                cand = argv[i + 1]
            elif arg.startswith("--path="):
                cand = arg.split("=", 1)[1]
            if cand and (cand in targets or os.path.realpath(cand) in targets):
                pids.append(int(entry))
                break
    return sorted(pids)


def _bridge_status_in(release_dir: str) -> str:
    bdir = os.path.join(release_dir, BRIDGE_REL_DIR)
    if not os.path.isdir(bdir):
        return "absent"
    has_p = os.path.isfile(os.path.join(bdir, BRIDGE_PLUGIN_SO))
    has_l = os.path.isfile(os.path.join(bdir, BRIDGE_LIBRARY_SO))
    if has_p and has_l:
        return "present" if bridge_artifact_problem(bdir) is None else "invalid"
    return "partial" if (has_p or has_l) else "absent"


_TRUSTED_SYSTEM_BIN_DIRS = (
    "/usr/bin",
    "/usr/local/bin",
    "/bin",
    "/usr/sbin",
    "/sbin",
)
_TRUSTED_ELF_INTERPRETERS = frozenset(
    {
        "/lib64/ld-linux-x86-64.so.2",
        "/usr/lib/ld-linux-x86-64.so.2",
        "/lib/ld-linux-x86-64.so.2",
        "/usr/lib64/ld-linux-x86-64.so.2",
        "/lib/ld-linux-aarch64.so.1",
        "/usr/lib/ld-linux-aarch64.so.1",
    }
)
_MAX_INSPECT_BINARY_BYTES = 64 * 1024 * 1024


def _sanitized_static_tool_env() -> dict:
    return {
        "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
        "LC_ALL": "C",
        "LANG": "C",
    }


def _read_elf_section_info(binary_path: str) -> dict:
    """Pure static read-only inspection via `readelf` (never executes target)."""
    info = {
        "needed": [],
        "runpaths": [],
        "interp": "",
        "qtcore_minor": None,
        "uses_private_api": False,
        "readelf_ok": False,
    }
    readelf_bin = shutil.which("readelf", path="/usr/bin:/bin") or shutil.which("readelf")
    if not readelf_bin:
        return info
    env = _sanitized_static_tool_env()
    try:
        dyn = subprocess.run(
            [readelf_bin, "-d", "--wide", binary_path],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=5,
        )
        ver = subprocess.run(
            [readelf_bin, "-V", "--wide", binary_path],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=5,
        )
        phdr = subprocess.run(
            [readelf_bin, "-l", "--wide", binary_path],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return info

    if dyn.returncode != 0 or ver.returncode != 0:
        return info
    info["readelf_ok"] = True

    for line in dyn.stdout.splitlines():
        m_need = re.search(r"\(NEEDED\)\s+Shared library:\s+\[([^\]]+)\]", line)
        if m_need:
            info["needed"].append(m_need.group(1))
            continue
        m_rp = re.search(r"\((?:RUNPATH|RPATH)\)\s+Library (?:run)?path:\s+\[([^\]]+)\]", line)
        if m_rp:
            for part in m_rp.group(1).split(":"):
                if part:
                    info["runpaths"].append(part)

    for line in phdr.stdout.splitlines():
        m_int = re.search(r"Requesting program interpreter:\s+([^\]]+)\]", line)
        if m_int:
            info["interp"] = m_int.group(1).strip()
            break

    in_verneed = False
    cur_file = ""
    qt_minors = []
    for line in ver.stdout.splitlines():
        if "Version needs section" in line:
            in_verneed = True
            continue
        if not in_verneed:
            continue
        m_file = re.search(r"File:\s+(\S+)", line)
        if m_file:
            cur_file = m_file.group(1)
            continue
        m_name = re.search(r"Name:\s+(\S+)", line)
        if m_name:
            tag = m_name.group(1)
            if tag == "Qt_6_PRIVATE_API":
                info["uses_private_api"] = True
            if cur_file == "libQt6Core.so.6":
                m_min = re.fullmatch(r"Qt_(\d+\.\d+)", tag)
                if m_min:
                    qt_minors.append(m_min.group(1))

    if qt_minors:
        info["qtcore_minor"] = max(qt_minors, key=parse_version_tuple)
    return info


def _is_trusted_system_elf(real_path: str, interp: str) -> bool:
    """Gate for optional fallback `ldd` invocation: ONLY root-owned,
    non-writable binaries in standard system bin dirs with a standard dynamic
    linker are eligible. Never runs `ldd` on arbitrary or untrusted paths."""
    if not os.path.isabs(real_path) or os.path.islink(real_path):
        return False
    if os.path.dirname(real_path) not in _TRUSTED_SYSTEM_BIN_DIRS:
        return False
    if interp not in _TRUSTED_ELF_INTERPRETERS:
        return False
    try:
        st = os.stat(real_path)
    except OSError:
        return False
    if st.st_uid != 0 or (st.st_mode & 0o022) != 0:
        return False
    return True


def _resolve_qtcore_path(real_qs: str, elf_info: dict, allow_trusted_ldd: bool = True) -> "str | None":
    """Resolve `libQt6Core.so.6` statically first (RUNPATH + `ldconfig -p`),
    falling back to `ldd` ONLY for trusted root-owned system binaries."""
    # 1. Static RUNPATH/RPATH lookup
    qs_dir = os.path.dirname(real_qs)
    for rp in elf_info.get("runpaths") or []:
        expanded = rp.replace("$ORIGIN", qs_dir).replace("${ORIGIN}", qs_dir)
        cand = os.path.join(expanded, "libQt6Core.so.6")
        if os.path.isfile(cand):
            return os.path.realpath(cand)

    # 2. Static system dynamic-linker cache (`ldconfig -p`) — never executes target
    ldconfig_bin = shutil.which("ldconfig", path="/usr/sbin:/sbin:/usr/bin:/bin") or shutil.which("ldconfig")
    if ldconfig_bin:
        try:
            proc = subprocess.run(
                [ldconfig_bin, "-p"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=_sanitized_static_tool_env(),
                timeout=5,
            )
            if proc.returncode == 0:
                fallback_hit = None
                for line in proc.stdout.splitlines():
                    if "libQt6Core.so.6 " in line and "=>" in line:
                        path = line.split("=>", 1)[1].strip()
                        if os.path.isfile(path):
                            if "x86-64" in line or "64bit" in line or "AArch64" in line:
                                return os.path.realpath(path)
                            if fallback_hit is None:
                                fallback_hit = os.path.realpath(path)
                if fallback_hit:
                    return fallback_hit
        except (OSError, subprocess.SubprocessError):
            pass

    # 3. Restricted `ldd` fallback ONLY for verified root-owned system ELF binaries
    if allow_trusted_ldd and _is_trusted_system_elf(real_qs, elf_info.get("interp", "")):
        ldd_bin = shutil.which("ldd", path="/usr/bin:/bin")
        if ldd_bin:
            try:
                proc = subprocess.run(
                    [ldd_bin, real_qs],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=_sanitized_static_tool_env(),
                    timeout=5,
                )
                if proc.returncode == 0:
                    for line in proc.stdout.splitlines():
                        if "libQt6Core.so.6" in line and "=>" in line:
                            cand = line.split("=>", 1)[1].strip().split()[0]
                            if os.path.isfile(cand):
                                return os.path.realpath(cand)
            except (OSError, subprocess.SubprocessError):
                pass
    return None


def _extract_runtime_qt_from_lib(real_qtcore: str) -> "str | None":
    """Statically extract the Qt X.Y.Z version from `libQt6Core.so.X.Y.Z`
    using both its resolved SONAME target and embedded `Qt X.Y.Z (` banner.
    Returns None if ambiguous or conflicting."""
    file_ver = None
    m_fn = re.search(r"libQt6Core\.so\.(\d+\.\d+\.\d+)$", os.path.basename(real_qtcore))
    if m_fn:
        file_ver = m_fn.group(1)

    banner_ver = None
    try:
        st = os.stat(real_qtcore)
        if 0 < st.st_size <= _MAX_INSPECT_BINARY_BYTES:
            with open(real_qtcore, "rb") as fh:
                qdata = fh.read()
            banners = {m.group(1).decode("ascii") for m in re.finditer(rb"Qt (\d+\.\d+\.\d+) \(", qdata)}
            if len(banners) == 1:
                banner_ver = next(iter(banners))
            elif len(banners) > 1:
                return None
    except OSError:
        pass

    if file_ver and banner_ver and file_ver != banner_ver:
        return None
    return banner_ver or file_ver


def detect_quickshell_qt_compatibility(
    quickshell_path: "str | None" = None,
    qtcore_path_override: "str | None" = None,
    elf_info_override: "dict | None" = None,
) -> dict:
    """Non-destructive static-first check of Quickshell's compiled Qt version
    against the host `libQt6Core.so.6` it links.

    Returns a structured dict with `status` in:
      - "verified":     built and linked runtime Qt versions statically proven aligned
                        (version alignment evidence only; does NOT certify stability)
      - "warning":      proven mismatch between Quickshell's compiled Qt and linked Qt
      - "not_verified": evidence missing, non-ELF, or ambiguous (never guesses verified)
    """
    def _not_verified(reason: str, built_qt=None, runtime_qt=None, uses_priv=False) -> dict:
        return {
            "status": "not_verified",
            "label": "Runtime compatibility not verified",
            "built_qt": built_qt,
            "runtime_qt": runtime_qt,
            "uses_private_api": bool(uses_priv),
            "evidence": "insufficient",
            "summary": f"Not verified ({reason}).",
            "remediation": "Inspect Quickshell startup logs manually before daily use.",
        }

    qs_bin = quickshell_path or shutil.which("quickshell")
    if not qs_bin or not os.path.exists(qs_bin):
        return _not_verified("quickshell binary not found")

    real_qs = os.path.realpath(qs_bin)
    try:
        st = os.stat(real_qs)
        if not os.path.isfile(real_qs) or st.st_size < 64 or st.st_size > _MAX_INSPECT_BINARY_BYTES:
            return _not_verified("quickshell binary unreadable or out of size bounds")
        with open(real_qs, "rb") as fh:
            qs_data = fh.read()
    except OSError as exc:
        return _not_verified(f"could not read quickshell binary: {exc}")

    if not qs_data.startswith(b"\x7fELF"):
        return _not_verified("quickshell executable is not an ELF binary")

    elf_info = elf_info_override if elf_info_override is not None else _read_elf_section_info(real_qs)
    if not elf_info.get("readelf_ok"):
        return _not_verified("ELF inspection unavailable (readelf missing or failed)")

    needed = elf_info.get("needed") or []
    if "libQt6Core.so.6" not in needed:
        return _not_verified("quickshell binary does not dynamically link libQt6Core.so.6")

    elf_qt_minor = elf_info.get("qtcore_minor")
    uses_priv = bool(elf_info.get("uses_private_api"))

    real_qtcore = (
        os.path.realpath(qtcore_path_override)
        if qtcore_path_override
        else _resolve_qtcore_path(real_qs, elf_info)
    )
    if not real_qtcore or not os.path.isfile(real_qtcore):
        return _not_verified("could not resolve linked system libQt6Core.so.6", uses_priv=uses_priv)

    runtime_qt = _extract_runtime_qt_from_lib(real_qtcore)
    if not runtime_qt:
        return _not_verified("could not statically determine linked libQt6Core version", uses_priv=uses_priv)

    runtime_parts = runtime_qt.split(".")
    runtime_minor = f"{runtime_parts[0]}.{runtime_parts[1]}" if len(runtime_parts) >= 2 else ""

    # Proven minor-version mismatch directly from ELF .gnu.version_r
    if elf_qt_minor and runtime_minor and elf_qt_minor != runtime_minor:
        return {
            "status": "warning",
            "label": "Runtime compatibility warning",
            "built_qt": f"{elf_qt_minor}.x",
            "runtime_qt": runtime_qt,
            "uses_private_api": uses_priv,
            "evidence": "elf-verneed",
            "summary": (
                f"Quickshell requires Qt {elf_qt_minor}.x symbols, but linked system "
                f"libQt6Core is Qt {runtime_qt}."
            ),
            "remediation": (
                "Update or rebuild the quickshell package against your installed Qt version "
                "before daily use."
            ),
        }

    # Static patch-level check using Quickshell's own compile-time QT_VERSION_STR
    built_qt = None
    has_compat_guard = b"Quickshell was built against Qt" in qs_data
    if has_compat_guard and elf_qt_minor:
        pat = rb"\x00(" + re.escape(elf_qt_minor.encode("ascii")) + rb"\.\d+)(?=\x00)"
        candidates = sorted({m.group(1).decode("ascii") for m in re.finditer(pat, qs_data)})
        if len(candidates) == 1:
            built_qt = candidates[0]
        elif len(candidates) > 1:
            return _not_verified(
                f"multiple candidate Qt {elf_qt_minor}.x strings found in binary (ambiguous)",
                runtime_qt=runtime_qt,
                uses_priv=uses_priv,
            )

    if not built_qt:
        return _not_verified(
            f"compiled Qt patch version could not be uniquely verified (linked libQt6Core is {runtime_qt})",
            runtime_qt=runtime_qt,
            uses_priv=uses_priv,
        )

    if built_qt != runtime_qt:
        priv_note = " (uses Qt_6_PRIVATE_API)" if uses_priv else ""
        return {
            "status": "warning",
            "label": "Runtime compatibility warning",
            "built_qt": built_qt,
            "runtime_qt": runtime_qt,
            "uses_private_api": uses_priv,
            "evidence": "static-elf-and-rodata",
            "summary": (
                f"Quickshell was built against Qt {built_qt}, but linked system "
                f"libQt6Core is Qt {runtime_qt}{priv_note}."
            ),
            "remediation": (
                "Update or rebuild the quickshell package against Qt "
                f"{runtime_qt} before daily use."
            ),
        }

    return {
        "status": "verified",
        "label": "Qt version aligned",
        "built_qt": built_qt,
        "runtime_qt": runtime_qt,
        "uses_private_api": uses_priv,
        "evidence": "static-elf-and-rodata",
        "summary": (
            f"Quickshell built Qt {built_qt} aligns with linked libQt6Core {runtime_qt} "
            "(version alignment only; does not certify complete runtime stability)."
        ),
        "remediation": "",
    }


def collect_status(paths: Paths) -> dict:
    """Authoritative read-only status snapshot reusing Arena's own helpers."""
    qs_path = shutil.which("quickshell")
    qs_ver = detect_tool_version("quickshell", ["--version"]) if qs_path else None
    qs_ok = bool(qs_ver) and version_at_least(parse_version_tuple(qs_ver), parse_version_tuple(QUICKSHELL_MIN_VERSION))
    runtime_compat = detect_quickshell_qt_compatibility(qs_path)
    req_tools = []
    missing_req = []
    for name, role, package in REQUIRED_TOOLS:
        found = shutil.which(name)
        ok = (qs_ok if (name == "quickshell" and qs_ver) else bool(found))
        if not ok:
            missing_req.append("quickshell-version" if (name == "quickshell" and found) else name)
        req_tools.append({"name": name, "role": role, "package": package, "path": found, "ok": ok})
    rec_tools = [
        {"name": n, "role": r, "package": p, "path": shutil.which(n), "ok": bool(shutil.which(n))}
        for n, r, p in RECOMMENDED_TOOLS
    ]
    build = build_tool_status()
    qt_ok = bool(build["qt_version"]) and version_at_least(
        parse_version_tuple(build["qt_version"]), parse_version_tuple(QT6_MIN_VERSION)
    )

    manifest, manifest_err, journal, journal_err = None, None, None, None
    c_problems, c_warnings, releases = [], [], []
    if os.path.exists(paths.manifest):
        try:
            manifest = load_manifest(paths)
            c_problems, c_warnings = _consistency_problems(paths, manifest)
            for ver in sorted(manifest.get("releases", {})):
                rel = manifest["releases"][ver]
                rdir = paths.release_path(ver)
                on_disk = os.path.isdir(rdir)
                releases.append({
                    "version": ver,
                    "is_current": ver == manifest.get("current"),
                    "is_previous": ver == manifest.get("previous"),
                    "files": rel.get("files"),
                    "activated": rel.get("activated"),
                    "on_disk": on_disk,
                    "bridge_status": _bridge_status_in(rdir) if on_disk else "absent",
                })
        except InstallerError as exc:
            manifest_err = str(exc)
    if os.path.isdir(paths.data_root):
        try:
            journal = load_journal(paths)
        except InstallerError as exc:
            journal_err = str(exc)

    current = manifest.get("current") if manifest else None
    previous = manifest.get("previous") if manifest else None
    installed = bool(manifest is not None and current)
    launcher_ours = (
        os.path.isfile(paths.launcher)
        and not os.path.islink(paths.launcher)
        and INSTALLER_TAG in read_head(paths.launcher)
    )
    autostart_ours = _autostart_is_ours(paths)
    dangling = os.path.islink(paths.current) and not os.path.exists(paths.current)
    stale = clean_stale_staging_plan(paths)
    shell_pids = find_installed_shell_pids(paths) if installed else []
    needs_repair = bool(
        journal or journal_err or manifest_err or c_problems or dangling
        or (installed and not launcher_ours) or stale
    )
    deps_ok = not (missing_req or manifest_err or journal_err or journal or c_problems or dangling)
    return {
        "schema": SCHEMA_VERSION,
        "installer_release": INSTALLER_RELEASE,
        "data_root": paths.data_root,
        "launcher": paths.launcher,
        "launcher_ours": launcher_ours,
        "user_config_dir": paths.user_config_dir,
        "user_config_exists": os.path.isdir(paths.user_config_dir),
        "installed": installed,
        "current": current,
        "previous": previous,
        "can_rollback": bool(installed and previous and previous != current and os.path.isdir(paths.release_path(previous))),
        "deactivated": bool(manifest.get("deactivated")) if manifest else False,
        "autostart_enabled": autostart_ours,
        "autostart_foreign": os.path.lexists(paths.autostart) and not autostart_ours,
        "autostart_preferred": bool(manifest.get("autostart_preferred")) if manifest else False,
        "pending_journal": journal,
        "journal_error": journal_err,
        "manifest_error": manifest_err,
        "consistency_problems": c_problems,
        "consistency_warnings": c_warnings,
        "stale_leftovers": stale,
        "needs_repair": needs_repair,
        "shell_running": bool(shell_pids),
        "shell_pids": shell_pids,
        "releases": releases,
        "doctor": {
            "ok": deps_ok,
            "dependencies_ok": deps_ok,
            "daily_use_ready": bool(deps_ok and runtime_compat["status"] == "verified"),
            "runtime_compat": runtime_compat,
            "quickshell_version": qs_ver,
            "quickshell_min": QUICKSHELL_MIN_VERSION,
            "quickshell_ok": qs_ok,
            "missing_required": missing_req,
            "required_tools": req_tools,
            "recommended_tools": rec_tools,
            "build_tools": {
                "cmake": build["cmake"],
                "compiler": build["compiler"],
                "qt_version": build["qt_version"],
                "qt_ok": qt_ok,
            },
            "bridge_build_ready": bool(build["cmake"] and build["compiler"] and qt_ok),
        },
    }


def cmd_status(args, paths: Paths) -> int:
    snap = collect_status(paths)
    if args.json:
        print(json.dumps(snap, indent=2, sort_keys=True))
        return EXIT_OK
    print(f"installation root: {snap['data_root']}")
    print(f"installed:         {snap['current'] if snap['installed'] else 'no'}")
    if snap["previous"]:
        print(f"previous:          {snap['previous']}")
    print(f"shell running:     {'yes' if snap['shell_running'] else 'no'}")
    print(f"autostart:         {'enabled' if snap['autostart_enabled'] else 'disabled'}")
    print(f"health:            {'needs repair' if snap['needs_repair'] else ('ok' if snap['doctor']['ok'] else 'attention needed')}")
    return EXIT_OK


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="arena_installer",
        description=(
            "Secure, transactional, per-user installer for quickshell-kde. "
            "Installs versioned releases under the app's data root, keeps an "
            "atomic 'current' symlink and a launcher in ~/.local/bin, and "
            "never touches your configuration or other Quickshell installs."
        ),
    )
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    for name in ("install", "update"):
        p = sub.add_parser(
            name,
            help=(
                "install a release from a checkout directory or tar archive "
                "(update: requires an existing installation)"
            ),
        )
        p.add_argument(
            "source", help="source checkout directory or .tar(.gz/.xz/.bz2) archive"
        )
        p.add_argument(
            "--version",
            help="explicit release id (default: git describe / release.json / timestamp)",
        )
        p.add_argument(
            "--enable-autostart",
            action="store_true",
            help="create ~/.config/autostart/quickshell-kde.desktop (off by default)",
        )
        p.add_argument(
            "--build-bridge",
            action="store_true",
            help=(
                "build the optional native KWin event bridge from "
                "services/kwin/bridge and ship both .so artifacts "
                "(requires cmake, a C++17 compiler and Qt6 dev headers)"
            ),
        )
        p.add_argument(
            "--allow-incompatible",
            action="store_true",
            help=(
                "proceed despite a declared runtime incompatibility "
                "(e.g. an older Quickshell than the release requires)"
            ),
        )
        p.add_argument(
            "--dry-run", action="store_true", help="print the plan, change nothing"
        )
        p.set_defaults(func=cmd_install)

    p = sub.add_parser(
        "rollback", help="switch 'current' back to the previous release"
    )
    p.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    p.set_defaults(func=cmd_rollback)

    p = sub.add_parser("uninstall", help="remove everything the installer owns")
    p.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    p.set_defaults(func=cmd_uninstall)

    p = sub.add_parser(
        "repair",
        help="repair interrupted/partial state (pointer, launcher, leftovers)",
    )
    p.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    p.set_defaults(func=cmd_repair)

    p = sub.add_parser(
        "deactivate",
        help="disable autostart and leave the session to Plasma (keeps releases)",
    )
    p.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    p.set_defaults(func=cmd_deactivate)

    p = sub.add_parser(
        "activate", help="re-enable the shell after deactivate (reversible)"
    )
    p.add_argument(
        "--enable-autostart",
        action="store_true",
        help="force the autostart entry on even if it was not enabled before",
    )
    p.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    p.set_defaults(func=cmd_activate)

    p = sub.add_parser(
        "prune", help="remove old non-active releases (explicit retention)"
    )
    p.add_argument(
        "--keep",
        type=int,
        default=None,
        help="number of newest removable releases to keep (current/previous always kept)",
    )
    p.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    p.set_defaults(func=cmd_prune)

    p = sub.add_parser("list", help="list installed releases")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser(
        "doctor", help="check runtime dependencies and installation health"
    )
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser(
        "status",
        help="show read-only installation and dependency status (supports --json)",
    )
    p.add_argument(
        "--json",
        action="store_true",
        help="emit structured JSON status for scripts and Arena Manager",
    )
    p.set_defaults(func=cmd_status)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        paths = Paths(dict(os.environ))
        return args.func(args, paths)
    except InstallerError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return exc.code
    except KeyboardInterrupt:
        print(
            "\ninterrupted; run the doctor command to check installation health.",
            file=sys.stderr,
        )
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
