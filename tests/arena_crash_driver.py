#!/usr/bin/env python3
"""SIGKILL fault injector for the arena installer adversarial suite.

Loads the installer module read-only, monkey-patches ONE filesystem
primitive so the driver process SIGKILLs itself at an exact transaction
boundary, then runs the installer CLI. This produces genuine crash
semantics: no Python exception unwinding, no finally/rollback handlers —
exactly what a power loss or OOM kill looks like to the installer.

The driver kills ONLY itself (os.kill(os.getpid(), SIGKILL)); it never
signals any other process and never touches paths outside the caller-
supplied temporary HOME environment.

Injection proof (audit review item 6): the boundary predicate that
fires writes a single-line stamp to $ARENA_CRASH_STAMP immediately
before killing. The completed write lands in the page cache and
survives the process death, so the test can prove the injector
reached its INTENDED boundary; a missed injection (installer exited
normally, or died elsewhere) is detected explicitly by the harness.

Killpoints are expressed ONLY in terms of the documented durable
commit boundary (save_manifest) and the documented atomic operations
(staging rename, .trash move, current symlink swap). They deliberately
do NOT pin incidental write ordering (e.g. when the autostart file is
written relative to the manifest) so a corrected implementation may
reorder pre-commit side effects without breaking the harness.

Usage:
    ARENA_CRASH_STAMP=<path> python3 arena_crash_driver.py \
        <installer.py> <killpoint> <installer argv...>

Killpoints:
    before-staging-rename    kill before rename(staging -> releases/<v>)
    after-trash-move         kill right after the old tree lands in .trash
    after-symlink-swap       kill right after 'current' is atomically
                             replaced (the pointer commit point)
    before-manifest-save     kill at entry of save_manifest (the DURABLE
                             commit point: the transaction never committed)
    after-manifest-persist   kill right after save_manifest returned
                             (the transaction committed; debris from its
                             cleanup phase must not survive recovery)
"""

import importlib.util
import os
import signal
import sys

if len(sys.argv) < 3:
    print("usage: arena_crash_driver.py <installer> <killpoint> [argv...]",
          file=sys.stderr)
    sys.exit(64)

INSTALLER = sys.argv[1]
KILLPOINT = sys.argv[2]
ARGV = sys.argv[3:]
STAMP = os.environ.get("ARENA_CRASH_STAMP")

spec = importlib.util.spec_from_file_location("arena_installer_under_test", INSTALLER)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

paths = mod.Paths(dict(os.environ))

VALID_KILLPOINTS = {
    "before-staging-rename",
    "after-trash-move",
    "after-symlink-swap",
    "before-manifest-save",
    "after-manifest-persist",
}
if KILLPOINT not in VALID_KILLPOINTS:
    print(f"unknown killpoint {KILLPOINT!r}; valid: {sorted(VALID_KILLPOINTS)}",
          file=sys.stderr)
    sys.exit(64)


def kill():
    if STAMP:
        # The write completes before the kill; the data survives our death.
        fd = os.open(STAMP, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, f"fired:{KILLPOINT}\n".encode())
        finally:
            os.close(fd)
    os.kill(os.getpid(), signal.SIGKILL)


real_rename = os.rename
real_replace = os.replace
real_save = mod.save_manifest


def patched_rename(src, dst, *a, **kw):
    if KILLPOINT == "after-trash-move" and (os.sep + mod.TRASH_DIR + os.sep) in str(dst):
        real_rename(src, dst, *a, **kw)
        kill()
    if KILLPOINT == "before-staging-rename" and os.sep + mod.STAGING_PREFIX in str(src):
        kill()
    return real_rename(src, dst, *a, **kw)


def patched_replace(src, dst, *a, **kw):
    if KILLPOINT == "after-symlink-swap" and str(dst) == paths.current:
        real_replace(src, dst, *a, **kw)
        kill()
    return real_replace(src, dst, *a, **kw)


def patched_save(p, manifest):
    if KILLPOINT == "before-manifest-save":
        kill()
    result = real_save(p, manifest)
    if KILLPOINT == "after-manifest-persist":
        kill()
    return result


os.rename = patched_rename
os.replace = patched_replace
mod.save_manifest = patched_save

sys.exit(mod.main(ARGV))
