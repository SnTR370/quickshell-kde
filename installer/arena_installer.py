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

# Directories/files never copied from a source checkout (VCS and
# developer-session noise; none of them are needed at runtime).
SOURCE_EXCLUDES = {".git", "__pycache__", ".rig"}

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
        for path in (self.data_root, self.releases_dir):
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

    Rejects symlinks and special files anywhere in the tree, and skips
    the documented exclusion set (.git, __pycache__, .rig).
    """
    source_dir = os.path.realpath(source_dir)
    if not os.path.isdir(source_dir):
        raise InstallerError(f"source {source_dir} is not a directory.")
    files = []
    for root, dirs, names in os.walk(source_dir, followlinks=False):
        for name in list(dirs):
            full = os.path.join(root, name)
            if name in SOURCE_EXCLUDES:
                dirs.remove(name)
                continue
            if os.path.islink(full):
                raise SafetyError(
                    f"source contains symlink {os.path.relpath(full, source_dir)!r}; "
                    "symlinks are rejected to prevent path escapes."
                )
        for name in names:
            if name in SOURCE_EXCLUDES:
                continue
            full = os.path.join(root, name)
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


def safe_rmtree(path: str, expect_parent: str, version: "str | None" = None) -> None:
    """Delete a directory tree only when it is a real directory strictly
    inside expect_parent and carries a valid release marker."""
    path = os.path.abspath(path)
    parent = os.path.abspath(expect_parent)
    if path == parent or not path.startswith(parent + os.sep):
        raise SafetyError(f"refusing to delete {path}: it is not inside {parent}.")
    if os.path.islink(path):
        raise SafetyError(f"refusing to delete {path}: it is a symlink.")
    if not os.path.isdir(path):
        raise SafetyError(f"refusing to delete {path}: it is not a directory.")
    read_release_marker(path, version)
    shutil.rmtree(path)


def safe_rmfile(path: str, expect_parent: str) -> None:
    """Delete a file only when it is a regular, non-symlink file strictly
    inside expect_parent whose content carries our installer tag."""
    path = os.path.abspath(path)
    parent = os.path.abspath(expect_parent)
    if path == parent or not path.startswith(parent + os.sep):
        raise SafetyError(f"refusing to delete {path}: it is not inside {parent}.")
    if os.path.islink(path):
        raise SafetyError(f"refusing to delete {path}: it is a symlink.")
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
    exec quickshell kill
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


def remove_if_ours(path: str) -> None:
    """Best-effort removal of a file we wrote during a failed run (only
    when it carries our tag and is not a symlink)."""
    try:
        if os.path.isfile(path) and not os.path.islink(path):
            if INSTALLER_TAG in read_head(path):
                os.unlink(path)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Staging / activation
# ---------------------------------------------------------------------------


def clean_stale_staging(paths: Paths) -> list:
    """Remove leftovers from interrupted runs. Only safe under the
    installer lock: .staging-* directories under releases/ and
    half-swapped current.tmp-* symlinks under the data root."""
    removed = []
    if os.path.isdir(paths.releases_dir):
        for name in os.listdir(paths.releases_dir):
            if not name.startswith(STAGING_PREFIX):
                continue
            full = os.path.join(paths.releases_dir, name)
            if os.path.islink(full):
                print(f"warning: ignoring symlink {full}; remove it manually")
                continue
            if os.path.isdir(full):
                shutil.rmtree(full, ignore_errors=True)
                removed.append(full)
    if os.path.isdir(paths.data_root):
        for name in os.listdir(paths.data_root):
            if name.startswith(CURRENT_NAME + ".tmp-"):
                full = os.path.join(paths.data_root, name)
                if os.path.islink(full):
                    os.unlink(full)
                    removed.append(full)
    return removed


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


def activate(paths: Paths, manifest: dict, staging: str, version: str) -> "str | None":
    """Atomically activate a staged release. The symlink swap at the end
    is the commit point; anything failing before it rolls the new
    release back and leaves the previous release untouched.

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
            trash_target = os.path.join(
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


def _restore_current(paths: Paths, version: "str | None") -> None:
    """Best-effort restore of the ``current`` symlink to a committed
    version (or removal when there was no previous installation)."""
    if version is None:
        try:
            if os.path.islink(paths.current):
                os.unlink(paths.current)
        except OSError:
            pass
        return
    tmp_link = f"{paths.current}.tmp-{uuid.uuid4().hex[:8]}"
    try:
        os.symlink(os.path.join("releases", version), tmp_link)
        os.replace(tmp_link, paths.current)
    except OSError:
        try:
            os.unlink(tmp_link)
        except OSError:
            pass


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
                manifest = (
                    load_manifest(paths) if os.path.exists(paths.manifest)
                    else new_manifest()
                )
                for path in clean_stale_staging(paths):
                    print(f"cleaned interrupted-install leftover: {path}")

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
                target_was_owned = target in manifest["owned"]
                launcher_was_owned = paths.launcher in manifest["owned"]
                autostart_was_owned = paths.autostart in manifest["owned"]
                trash_target = None
                try:
                    # Launcher and autostart are written before the commit
                    # point so a failure here leaves nothing activated.
                    write_launcher(paths)
                    if args.enable_autostart:
                        write_autostart(paths)
                    trash_target = activate(
                        paths, manifest, staging, version
                    )
                except Exception:
                    shutil.rmtree(staging, ignore_errors=True)
                    # Roll back files this run created that were not owned
                    # before (first-install failure must leave no trace).
                    if not launcher_was_owned:
                        remove_if_ours(paths.launcher)
                    if not autostart_was_owned:
                        remove_if_ours(paths.autostart)
                    raise
                manifest["owned"][paths.launcher] = {"kind": "launcher"}
                if args.enable_autostart:
                    manifest["owned"][paths.autostart] = {"kind": "autostart"}
                    manifest["autostart"] = True
                try:
                    save_manifest(paths, manifest)
                except Exception:
                    # The symlink already points at the new release but the
                    # manifest still records the old state. Restore the
                    # previous pointer and undo the new tree so disk state
                    # matches the last committed manifest again.
                    _restore_current(paths, old_current)
                    if target_was_owned and trash_target:
                        shutil.rmtree(target, ignore_errors=True)
                        os.rename(trash_target, target)
                    elif not target_was_owned:
                        shutil.rmtree(target, ignore_errors=True)
                    if not launcher_was_owned:
                        remove_if_ours(paths.launcher)
                    if not autostart_was_owned:
                        remove_if_ours(paths.autostart)
                    raise
                if trash_target:
                    shutil.rmtree(trash_target, ignore_errors=True)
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
        if args.dry_run:
            print(f"[dry-run] would roll back current: {current} -> {previous}")
            return EXIT_OK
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


def cmd_uninstall(args, paths: Paths) -> int:
    with InstallerLock(paths, create=False):
        manifest = load_manifest(paths)
        print("removing installer-owned paths:")
        for path, meta in sorted(manifest["owned"].items()):
            print(f"  {meta.get('kind', '?'):12} {path}")
        if os.path.islink(paths.current):
            print(f"  {'symlink':12} {paths.current}")
        print(f"  {'manifest':12} {paths.manifest}")
        if os.path.isdir(paths.user_config_dir):
            print(f"  (preserved)  {paths.user_config_dir}")
        if args.dry_run:
            print("[dry-run] no changes were made.")
            return EXIT_OK

        failures = []
        # Plain files first, then release directories.
        ordered = sorted(
            manifest["owned"].items(),
            key=lambda kv: 1 if kv[1].get("kind") == "release-dir" else 0,
        )
        for path, meta in ordered:
            kind = meta.get("kind")
            try:
                if kind == "release-dir":
                    safe_rmtree(path, paths.releases_dir, meta.get("version"))
                elif kind == "launcher":
                    safe_rmfile(path, paths.bin_dir)
                elif kind == "autostart":
                    safe_rmfile(path, paths.autostart_dir)
                else:
                    print(
                        f"warning: unknown owned entry {path!r} ({kind!r}); "
                        "skipping"
                    )
            except InstallerError as exc:
                failures.append(str(exc))
                print(f"warning: {exc}")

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

    Conservative by design: it regenerates installer-owned pointers/files
    and cleans interrupted-run leftovers. It never touches a foreign file,
    never deletes a release, and never edits user configuration.
    """
    if not os.path.exists(paths.manifest):
        raise InstallerError(
            "no installation manifest; nothing to repair. Run 'install' first."
        )
    with InstallerLock(paths, create=False):
        manifest = load_manifest(paths)
        plan = []  # (action, detail)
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
        if not plan:
            print("repair: installation is already consistent; nothing to do.")
            return EXIT_OK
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
                        shutil.rmtree(detail, ignore_errors=True)
                    elif os.path.islink(detail):
                        os.unlink(detail)
                    if os.path.lexists(detail):
                        failures.append(
                            f"could not fully remove leftover {detail}"
                        )
                elif action == "restore-trash":
                    trashed, target = detail
                    os.rename(trashed, target)
                elif action == "relink":
                    version = manifest["current"]
                    tmp_link = f"{paths.current}.tmp-{uuid.uuid4().hex[:8]}"
                    os.symlink(os.path.join("releases", version), tmp_link)
                    os.replace(tmp_link, paths.current)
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
        if fixable:
            save_manifest(paths, manifest)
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
    if not os.path.isdir(paths.trash_dir):
        return None
    prefix = version + "-"
    for name in sorted(os.listdir(paths.trash_dir)):
        if not name.startswith(prefix):
            continue
        candidate = os.path.join(paths.trash_dir, name)
        if os.path.islink(candidate) or not os.path.isdir(candidate):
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
        save_manifest(paths, manifest)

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
    return problems, warnings


def cmd_doctor(args, paths: Paths) -> int:
    print(f"installation root: {paths.data_root}")
    problems = []
    warnings = []

    print("\nRequired runtime tools:")
    for name, role, package in REQUIRED_TOOLS:
        found = shutil.which(name)
        if not found:
            print(f"  [MISSING] {name:16} {role}")
            print(f"            install: {package} (Arch names; adapt for your distro)")
            problems.append(name)
            continue
        detail = found
        if name == "quickshell":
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
                        print("  [ok]      compiled KWin event bridge (both .so present)")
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
        print("Fix the missing required tools, then re-run doctor.")
        return EXIT_DOCTOR
    if warnings:
        print(f"doctor: OK; {len(warnings)} optional tool(s) missing.")
        return EXIT_OK
    print("doctor: all checks passed.")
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
