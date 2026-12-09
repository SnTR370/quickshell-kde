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

Usage:
    python3 arena_crash_driver.py <installer.py> <killpoint> <installer argv...>

Killpoints (all relative to a same-version or new-version install):
    before-staging-rename   kill before rename(staging -> releases/<v>)
    after-trash-move        kill right after the old tree lands in .trash
    after-symlink-swap      kill right after 'current' is atomically replaced
    before-manifest-save    kill at entry of save_manifest (post-commit)
    during-cleanup          kill right after save_manifest returns, before
                            the installer deletes the .trash copy
    after-autostart-write   kill right after the autostart file lands
                            (update/install --enable-autostart, pre-commit)
    after-autostart-unlink  kill right after deactivate unlinks the autostart
                            file but before the preference is persisted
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

spec = importlib.util.spec_from_file_location("arena_installer_under_test", INSTALLER)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

paths = mod.Paths(dict(os.environ))


def kill():
    os.kill(os.getpid(), signal.SIGKILL)


real_rename = os.rename
real_replace = os.replace
real_save = mod.save_manifest
real_write_autostart = mod.write_autostart
real_safe_rmfile = mod.safe_rmfile


def patched_rename(src, dst, *a, **kw):
    if KILLPOINT == "after-trash-move" and (os.sep + mod.TRASH_DIR + os.sep) in str(dst):
        real_rename(src, dst, *a, **kw)
        kill()
    if KILLPOINT == "before-staging-rename" and str(src).find(
        os.sep + mod.STAGING_PREFIX
    ) != -1:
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
    if KILLPOINT == "during-cleanup":
        kill()
    return result


def patched_write_autostart(p):
    result = real_write_autostart(p)
    if KILLPOINT == "after-autostart-write":
        kill()
    return result


def patched_safe_rmfile(path, parent):
    result = real_safe_rmfile(path, parent)
    if KILLPOINT == "after-autostart-unlink" and os.path.basename(str(path)) == mod.AUTOSTART_NAME:
        kill()
    return result


os.rename = patched_rename
os.replace = patched_replace
mod.save_manifest = patched_save
mod.write_autostart = patched_write_autostart
mod.safe_rmfile = patched_safe_rmfile

sys.exit(mod.main(ARGV))
