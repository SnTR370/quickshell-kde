#!/usr/bin/env python3
"""
Toolkit-independent Arena Manager controller.

Delegates all installation, update, rollback, repair, autostart, and uninstall
transactions to the local trusted Arena Installer (`arena_installer.py` from
source, or `--arena-cli` inside a frozen AppImage) via argument-based
subprocesses (never shell string interpolation).

Host process environment isolation:
When launched from a portable AppImage, AppRun saves original host library/Qt/
Python variables under `ARENA_ORIG_*`. `host_subprocess_env()` strips AppImage
or PyInstaller runtime paths and restores the original host environment before
spawning host binaries (`~/.local/bin/quickshell-kde`, `quickshell-kde kill`,
or Arena's host-tool checks / optional bridge builds).
"""

from dataclasses import dataclass
import json
import os
import subprocess
import sys
import time

import arena_installer as arena
import arena_releases as releases

# Environment variables that AppImage, PyInstaller, or Arena Manager's own GUI
# setup may inject for the bundled PySide6 runtime and must NEVER bleed into
# host Quickshell, cmake, or other external host subprocesses.
ISOLATED_ENV_VARS = (
    "LD_LIBRARY_PATH",
    "LD_PRELOAD",
    "QT_PLUGIN_PATH",
    "QT_QPA_PLATFORM_PLUGIN_PATH",
    "QML_IMPORT_PATH",
    "QML2_IMPORT_PATH",
    "QT_QUICK_BACKEND",
    "QSG_RHI_BACKEND",
    "QT_QUICK_CONTROLS_STYLE",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "FONTCONFIG_FILE",
    "FONTCONFIG_PATH",
    "PYTHONHOME",
    "PYTHONPATH",
)
STRIPPED_BUNDLE_VARS = (
    "APPDIR",
    "APPIMAGE",
    "OWD",
    "ARGV0",
    "PYINSTALLER_RESET_ENVIRONMENT",
    "LD_LIBRARY_PATH_ORIG",
    "_MEIPASS2",
)


@dataclass
class CommandResult:
    ok: bool
    exit_code: int
    command: list
    stdout: str
    stderr: str
    summary: str


def host_subprocess_env(base_env: "dict | None" = None) -> dict:
    """Return a clean environment suitable for invoking host tools (such as
    `~/.local/bin/quickshell-kde`, `quickshell`, `cmake`, `qdbus6`) without
    leaking AppImage, PyInstaller, or Manager-specific rendering/TLS/Fontconfig
    environment overrides."""
    src = dict(os.environ if base_env is None else base_env)
    out = dict(src)

    # Restore any explicitly saved original host values (works in BOTH frozen
    # AppImage mode via AppRun and source mode via arena_manager_app.py).
    for var in ISOLATED_ENV_VARS:
        orig_key = f"ARENA_ORIG_{var}"
        unset_key = f"ARENA_ORIG_{var}_UNSET"
        if orig_key in src:
            out[var] = src[orig_key]
        elif unset_key in src:
            out.pop(var, None)

    # Detect whether any AppImage / PyInstaller bundle markers are active
    meipass = getattr(sys, "_MEIPASS", None)
    bundled = bool(
        getattr(sys, "frozen", False)
        or meipass
        or src.get("APPIMAGE")
        or src.get("APPDIR")
        or "LD_LIBRARY_PATH_ORIG" in src
        or any(f"ARENA_ORIG_{k}" in src or f"ARENA_ORIG_{k}_UNSET" in src for k in ISOLATED_ENV_VARS)
    )
    if bundled:
        prefixes = [p for p in (src.get("APPDIR"), meipass, "/tmp/.mount_") if p]
        for var in ISOLATED_ENV_VARS:
            if f"ARENA_ORIG_{var}" in src or f"ARENA_ORIG_{var}_UNSET" in src:
                continue
            pyi_orig_key = f"{var}_ORIG"
            if pyi_orig_key in src:
                if src[pyi_orig_key]:
                    out[var] = src[pyi_orig_key]
                else:
                    out.pop(var, None)
            else:
                val = out.get(var)
                if val and prefixes:
                    kept = [
                        part
                        for part in val.split(os.pathsep)
                        if part and not any(part.startswith(pref) for pref in prefixes)
                    ]
                    if kept:
                        out[var] = os.pathsep.join(kept)
                    else:
                        out.pop(var, None)
        for var in STRIPPED_BUNDLE_VARS:
            out.pop(var, None)

    # Restore original PATH if AppRun prepended APPDIR/usr/bin
    if "ARENA_ORIG_PATH" in src:
        out["PATH"] = src["ARENA_ORIG_PATH"]
    elif "ARENA_ORIG_PATH_UNSET" in src:
        out.pop("PATH", None)

    # Remove internal bookkeeping keys from child env
    for key in list(out.keys()):
        if key.startswith("ARENA_ORIG_"):
            out.pop(key, None)

    return out


class ArenaManagerController:
    """High-level controller for Arena Manager UI and behavioral tests."""

    def __init__(
        self,
        env: "dict | None" = None,
        installer_script: "str | None" = None,
        release_client: "releases.GitHubReleaseClient | None" = None,
        frozen_override: "bool | None" = None,
    ):
        self._base_env = dict(os.environ) if env is None else dict(env)
        self._installer_script = installer_script or os.path.join(
            os.path.dirname(os.path.realpath(__file__)),
            "arena_installer.py",
        )
        self.release_client = release_client or releases.GitHubReleaseClient(
            env=host_subprocess_env(self._base_env)
        )
        self._frozen = (
            bool(getattr(sys, "frozen", False))
            if frozen_override is None
            else bool(frozen_override)
        )

    def _arena_argv(self, arena_args: list) -> list:
        if self._frozen:
            return [sys.executable, "--arena-cli", *arena_args]
        return [sys.executable, self._installer_script, *arena_args]

    def _child_env(self, for_arena: bool = False) -> dict:
        """Build child process environment explicitly distinguishing bundled
        Arena CLI invocations from ordinary host subprocess invocations.

        - Ordinary host subprocess (`for_arena=False`): pure host environment
          returned by `host_subprocess_env()` with zero Manager/AppImage
          rendering, TLS, Fontconfig, or Python overrides.
        - Bundled/local Arena CLI (`for_arena=True`): clean host environment
          (so Arena's own child tools like `quickshell`/`cmake`/`readelf` see
          the real host) plus `PYTHONUNBUFFERED=1` for live streaming logs.
        """
        env = host_subprocess_env(self._base_env)
        if for_arena:
            env["PYTHONUNBUFFERED"] = "1"
        return env

    def get_tls_status(self) -> dict:
        return self.release_client.ssl_status()

    def run_arena(self, arena_args: list, on_log=None, timeout: int = 300) -> CommandResult:
        """Execute an Arena Installer CLI command via argument-based subprocess,
        streaming stdout/stderr lines live without shell interpolation."""
        cmd = self._arena_argv(arena_args)
        env = self._child_env(for_arena=True)
        stdout_lines = []
        stderr_lines = []

        if on_log is not None:
            on_log(f"$ arena {' '.join(arena_args)}")

        try:
            with subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                bufsize=1,
            ) as proc:
                assert proc.stdout is not None
                deadline = time.monotonic() + timeout
                for raw in proc.stdout:
                    line = raw.rstrip("\r\n")
                    stdout_lines.append(line)
                    if on_log is not None:
                        on_log(line)
                    if time.monotonic() > deadline:
                        proc.kill()
                        proc.wait(timeout=5)
                        return CommandResult(
                            ok=False,
                            exit_code=124,
                            command=cmd,
                            stdout="\n".join(stdout_lines),
                            stderr="Operation timed out.",
                            summary=f"Timed out after {timeout}s.",
                        )
                exit_code = proc.wait(timeout=10)
        except OSError as exc:
            msg = f"Failed to execute Arena Installer: {exc}"
            if on_log is not None:
                on_log(f"error: {msg}")
            return CommandResult(
                ok=False,
                exit_code=1,
                command=cmd,
                stdout="",
                stderr=msg,
                summary=msg,
            )

        out_text = "\n".join(stdout_lines)
        ok = exit_code == 0
        summary = (
            f"Completed successfully (exit {exit_code})."
            if ok
            else f"Arena command failed with exit code {exit_code}."
        )
        return CommandResult(
            ok=ok,
            exit_code=exit_code,
            command=cmd,
            stdout=out_text,
            stderr="\n".join(stderr_lines),
            summary=summary,
        )

    def get_status(self) -> dict:
        """Fetch authoritative read-only status from `arena_installer status --json`."""
        cmd = self._arena_argv(["status", "--json"])
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=self._child_env(for_arena=True),
            timeout=30,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"Arena status failed (exit {proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}"
            )
        return json.loads(proc.stdout)

    def run_doctor(self, on_log=None) -> CommandResult:
        return self.run_arena(["doctor"], on_log=on_log)

    def fetch_releases(self) -> list:
        return self.release_client.fetch_releases()

    def stop_installed_shell(self, on_log=None, wait_timeout: float = 3.0) -> CommandResult:
        """Stop ONLY this Arena-managed QS-KDE instance via `<launcher> kill`.
        Never runs bare `quickshell kill` or touches unrelated instances."""
        status = self.get_status()
        launcher = status.get("launcher") or ""
        if not status.get("installed") or not status.get("launcher_ours") or not os.path.isfile(launcher):
            msg = "No Arena-managed launcher is present; nothing to stop."
            if on_log is not None:
                on_log(msg)
            return CommandResult(ok=True, exit_code=0, command=[], stdout=msg, stderr="", summary=msg)

        if not status.get("shell_running"):
            msg = "Installed QS-KDE instance is not currently running."
            if on_log is not None:
                on_log(msg)
            return CommandResult(ok=True, exit_code=0, command=[], stdout=msg, stderr="", summary=msg)

        cmd = [launcher, "kill"]
        if on_log is not None:
            on_log(f"Stopping installed QS-KDE instance via {launcher} kill…")
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=self._child_env(for_arena=False),
                timeout=10,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            msg = f"Failed to stop installed QS-KDE instance: {exc}"
            if on_log is not None:
                on_log(f"error: {msg}")
            return CommandResult(ok=False, exit_code=1, command=cmd, stdout="", stderr=msg, summary=msg)

        # Wait briefly for the scoped shell process to exit cleanly
        deadline = time.monotonic() + wait_timeout
        still_running = True
        while time.monotonic() < deadline:
            if not self.get_status().get("shell_running"):
                still_running = False
                break
            time.sleep(0.15)

        combined = (proc.stdout + "\n" + proc.stderr).strip()
        if combined and on_log is not None:
            for ln in combined.splitlines():
                on_log(ln)

        if not still_running:
            msg = "Stopped installed QS-KDE instance cleanly."
            if on_log is not None:
                on_log(msg)
            return CommandResult(ok=True, exit_code=0, command=cmd, stdout=proc.stdout, stderr=proc.stderr, summary=msg)

        msg = (
            f"Scoped stop exited {proc.returncode}, but installed shell still appears running. "
            f"Stop it manually with '{launcher} kill' before proceeding."
        )
        if on_log is not None:
            on_log(f"warning: {msg}")
        return CommandResult(ok=False, exit_code=proc.returncode or 1, command=cmd, stdout=proc.stdout, stderr=proc.stderr, summary=msg)

    def launch_installed_shell(self, on_log=None) -> CommandResult:
        """Launch the Arena-managed QS-KDE release via `<launcher> --no-duplicate`
        with clean host environment (zero AppImage library bleed)."""
        status = self.get_status()
        launcher = status.get("launcher") or ""
        if not status.get("installed") or not status.get("launcher_ours") or not os.path.isfile(launcher):
            msg = "QS-KDE is not installed (or launcher is missing). Install or repair first."
            if on_log is not None:
                on_log(f"error: {msg}")
            return CommandResult(ok=False, exit_code=1, command=[], stdout="", stderr=msg, summary=msg)

        if status.get("shell_running"):
            msg = "Installed QS-KDE instance is already running."
            if on_log is not None:
                on_log(msg)
            return CommandResult(ok=True, exit_code=0, command=[launcher], stdout=msg, stderr="", summary=msg)

        cmd = [launcher, "--no-duplicate"]
        if on_log is not None:
            on_log(f"Launching installed QS-KDE ({status.get('current')}) via {launcher} --no-duplicate…")
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=self._child_env(for_arena=False),
                start_new_session=True,
            )
            # Brief early-crash check (400 ms) so immediate launch errors are reported honestly
            time.sleep(0.4)
            rc = proc.poll()
            if rc is not None:
                err_out = proc.stderr.read().strip() if proc.stderr else ""
                if proc.stderr:
                    proc.stderr.close()
                msg = f"QS-KDE exited immediately with code {rc}."
                if err_out and on_log is not None:
                    on_log(err_out)
                if on_log is not None:
                    on_log(f"error: {msg}")
                return CommandResult(ok=False, exit_code=rc, command=cmd, stdout="", stderr=err_out, summary=msg)
            if proc.stderr:
                proc.stderr.close()
        except OSError as exc:
            msg = f"Failed to launch QS-KDE: {exc}"
            if on_log is not None:
                on_log(f"error: {msg}")
            return CommandResult(ok=False, exit_code=1, command=cmd, stdout="", stderr=msg, summary=msg)

        msg = f"Launched QS-KDE {status.get('current')} (PID {proc.pid})."
        if on_log is not None:
            on_log(msg)
        return CommandResult(ok=True, exit_code=0, command=cmd, stdout=msg, stderr="", summary=msg)

    def preview_local(
        self,
        source_dir: str,
        is_update: bool = False,
        version: "str | None" = None,
        enable_autostart: bool = False,
        build_bridge: bool = False,
        allow_incompatible: bool = False,
        on_log=None,
    ) -> CommandResult:
        args = ["update" if is_update else "install", source_dir, "--dry-run"]
        if version:
            args.extend(["--version", version])
        if enable_autostart:
            args.append("--enable-autostart")
        if build_bridge:
            args.append("--build-bridge")
        if allow_incompatible:
            args.append("--allow-incompatible")
        return self.run_arena(args, on_log=on_log)

    def install_or_update_local(
        self,
        source_dir: str,
        is_update: bool = False,
        version: "str | None" = None,
        enable_autostart: bool = False,
        build_bridge: bool = False,
        allow_incompatible: bool = False,
        restart_if_running: bool = True,
        on_log=None,
    ) -> CommandResult:
        was_running = False
        if is_update:
            status = self.get_status()
            was_running = bool(status.get("shell_running"))
            if was_running:
                stop_res = self.stop_installed_shell(on_log=on_log)
                if not stop_res.ok:
                    return stop_res

        args = ["update" if is_update else "install", source_dir]
        if version:
            args.extend(["--version", version])
        if enable_autostart:
            args.append("--enable-autostart")
        if build_bridge:
            args.append("--build-bridge")
        if allow_incompatible:
            args.append("--allow-incompatible")

        res = self.run_arena(args, on_log=on_log)
        if res.ok and is_update and was_running and restart_if_running:
            launch_res = self.launch_installed_shell(on_log=on_log)
            if not launch_res.ok:
                return CommandResult(
                    ok=True,
                    exit_code=0,
                    command=res.command,
                    stdout=res.stdout,
                    stderr=launch_res.stderr,
                    summary=f"Updated cleanly, but automatic relaunch failed: {launch_res.summary}",
                )
        return res

    def preview_release(
        self,
        release: releases.ReleaseInfo,
        is_update: bool = False,
        enable_autostart: bool = False,
        build_bridge: bool = False,
        allow_incompatible: bool = False,
        on_log=None,
        on_progress=None,
    ) -> CommandResult:
        if on_log is not None:
            on_log(f"Resolving and downloading official release {release.tag_name} for dry-run preview…")
        try:
            dl = self.release_client.download_and_validate_release(release, on_progress=on_progress)
        except releases.ReleaseError as exc:
            msg = str(exc)
            if on_log is not None:
                on_log(f"error: {msg}")
            return CommandResult(ok=False, exit_code=1, command=[], stdout="", stderr=msg, summary=msg)

        try:
            if on_log is not None:
                on_log(f"Verified tag {release.tag_name} -> commit {dl.commit_sha[:12]} ({dl.archive_bytes} B).")
                on_log(dl.trust_summary)
            blockers = dl.compatibility.get("blockers") or []
            if blockers and not allow_incompatible:
                msg = "Compatibility check blocked preview: " + "; ".join(blockers)
                if on_log is not None:
                    on_log(f"error: {msg}")
                return CommandResult(ok=False, exit_code=1, command=[], stdout="", stderr=msg, summary=msg)
            return self.preview_local(
                dl.source_dir,
                is_update=is_update,
                version=release.tag_name,
                enable_autostart=enable_autostart,
                build_bridge=build_bridge,
                allow_incompatible=allow_incompatible,
                on_log=on_log,
            )
        finally:
            dl.cleanup()

    def install_or_update_release(
        self,
        release: releases.ReleaseInfo,
        is_update: bool = False,
        enable_autostart: bool = False,
        build_bridge: bool = False,
        allow_incompatible: bool = False,
        restart_if_running: bool = True,
        on_log=None,
        on_progress=None,
    ) -> CommandResult:
        action = "Updating to" if is_update else "Installing"
        if on_log is not None:
            on_log(f"{action} official release {release.tag_name} from {releases.CANONICAL_SLUG}…")
        try:
            dl = self.release_client.download_and_validate_release(release, on_progress=on_progress)
        except releases.ReleaseError as exc:
            msg = str(exc)
            if on_log is not None:
                on_log(f"error: {msg}")
            return CommandResult(ok=False, exit_code=1, command=[], stdout="", stderr=msg, summary=msg)

        try:
            if on_log is not None:
                on_log(f"Verified tag {release.tag_name} -> commit {dl.commit_sha[:12]} ({dl.archive_bytes} B).")
                on_log(dl.trust_summary)
            blockers = dl.compatibility.get("blockers") or []
            if blockers and not allow_incompatible:
                msg = "Release incompatible with this host: " + "; ".join(blockers)
                if on_log is not None:
                    on_log(f"error: {msg}")
                return CommandResult(ok=False, exit_code=1, command=[], stdout="", stderr=msg, summary=msg)
            return self.install_or_update_local(
                dl.source_dir,
                is_update=is_update,
                version=release.tag_name,
                enable_autostart=enable_autostart,
                build_bridge=build_bridge,
                allow_incompatible=allow_incompatible,
                restart_if_running=restart_if_running,
                on_log=on_log,
            )
        finally:
            dl.cleanup()

    def preview_rollback(self, on_log=None) -> CommandResult:
        return self.run_arena(["rollback", "--dry-run"], on_log=on_log)

    def rollback(self, restart_if_running: bool = True, on_log=None) -> CommandResult:
        status = self.get_status()
        was_running = bool(status.get("shell_running"))
        if was_running:
            stop_res = self.stop_installed_shell(on_log=on_log)
            if not stop_res.ok:
                return stop_res
        res = self.run_arena(["rollback"], on_log=on_log)
        if res.ok and was_running and restart_if_running:
            self.launch_installed_shell(on_log=on_log)
        return res

    def preview_repair(self, on_log=None) -> CommandResult:
        return self.run_arena(["repair", "--dry-run"], on_log=on_log)

    def repair(self, on_log=None) -> CommandResult:
        return self.run_arena(["repair"], on_log=on_log)

    def preview_uninstall(self, on_log=None) -> CommandResult:
        return self.run_arena(["uninstall", "--dry-run"], on_log=on_log)

    def uninstall(self, on_log=None) -> CommandResult:
        status = self.get_status()
        if status.get("shell_running"):
            stop_res = self.stop_installed_shell(on_log=on_log)
            if not stop_res.ok:
                return stop_res
        return self.run_arena(["uninstall"], on_log=on_log)

    def set_autostart(self, enabled: bool, on_log=None) -> CommandResult:
        if enabled:
            return self.run_arena(["activate", "--enable-autostart"], on_log=on_log)
        return self.run_arena(["deactivate"], on_log=on_log)
