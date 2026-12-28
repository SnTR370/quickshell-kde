#!/usr/bin/env python3
"""
QS-KDE Arena Manager — Standalone PySide6 / Qt Quick (QML) desktop application.

Entry modes:
  arena_manager_app.py                    Launch the graphical Arena Manager UI
  arena_manager_app.py --arena-cli ...    Internal trusted CLI dispatch (used by
                                          frozen AppImage child subprocesses)
  arena_manager_app.py --self-check       Verify PySide6/QML/Arena wiring without
                                          mutating user state (exit 0 on pass)
"""

from datetime import datetime
import json
import os
from pathlib import Path
import signal
import sys
import threading
import urllib.parse

# Resolve local installer directory cleanly in both source and frozen AppImage modes
if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    _BUNDLE_DIR = Path(sys._MEIPASS)
    _INSTALLER_DIR = _BUNDLE_DIR
else:
    _INSTALLER_DIR = Path(__file__).resolve().parent

if str(_INSTALLER_DIR) not in sys.path:
    sys.path.insert(0, str(_INSTALLER_DIR))

import arena_installer as arena
import arena_manager_core as core
import arena_releases as releases

ARENA_MANAGER_VERSION = "0.1.2"


def resolve_rendering_backend(env: "dict | None" = None) -> "tuple[str, bool]":
    """Determine the Qt Quick rendering backend policy for Arena Manager.

    Returns `(backend, user_explicit)`:
      - Preserves explicit user `QT_QUICK_BACKEND` or `QSG_RHI_BACKEND` choices.
      - Otherwise defaults to `"software"` so the lightweight installer GUI
        opens reliably on native Wayland without OpenGL/EGL driver conflicts.
    """
    src = os.environ if env is None else env
    explicit_quick = (src.get("QT_QUICK_BACKEND") or "").strip()
    if explicit_quick:
        return explicit_quick, True
    explicit_rhi = (src.get("QSG_RHI_BACKEND") or "").strip()
    if explicit_rhi:
        return f"rhi:{explicit_rhi}", True
    return "software", False


def _save_orig_if_missing(var: str, target_env: dict) -> None:
    if f"ARENA_ORIG_{var}" in target_env or f"ARENA_ORIG_{var}_UNSET" in target_env:
        return
    if var in target_env:
        target_env[f"ARENA_ORIG_{var}"] = target_env[var]
    else:
        target_env[f"ARENA_ORIG_{var}_UNSET"] = "1"


def configure_gui_rendering_backend(apply_qt_api: bool = True) -> "tuple[str, bool]":
    """Select the Qt Quick rendering backend BEFORE creating QGuiApplication or
    any Qt Quick window/scene. Never alters X11/Wayland platform selection or
    leaks Manager defaults into host subprocesses."""
    backend, user_explicit = resolve_rendering_backend(os.environ)

    _save_orig_if_missing("QT_QUICK_CONTROLS_STYLE", os.environ)
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

    if not user_explicit:
        _save_orig_if_missing("QT_QUICK_BACKEND", os.environ)
        os.environ["QT_QUICK_BACKEND"] = "software"
        if apply_qt_api:
            from PySide6.QtQuick import QQuickWindow, QSGRendererInterface

            QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Software)

    return backend, user_explicit


def _resolve_app_icon_paths() -> list:
    pkg = _INSTALLER_DIR / "packaging"
    candidates = [
        pkg / "qs-kde-arena-manager.png",
        pkg / "arena-manager.svg",
    ]
    return [p for p in candidates if p.is_file()]


def _dispatch_internal_arena_cli(argv: list) -> int:
    """Internal entry point for frozen AppImage subprocess delegation.

    Restores clean host environment BEFORE running Arena CLI so host tools
    invoked by Arena (quickshell, cmake, g++, qmake6, qdbus6, fc-list, readelf)
    never inherit PyInstaller's bundled _MEIPASS LD_LIBRARY_PATH / Qt paths or
    Manager-specific QT_QUICK_BACKEND overrides.
    """
    clean = core.host_subprocess_env(dict(os.environ))
    os.environ.clear()
    os.environ.update(clean)
    return arena.main(argv)


def _run_self_check() -> int:
    """Verify PySide6 imports, QML loading (offscreen if no display), and
    read-only Arena status without mutating user state."""
    original_env = dict(os.environ)
    configure_gui_rendering_backend(apply_qt_api=True)

    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    ctrl = core.ArenaManagerController(env=original_env)
    snap = ctrl.get_status()
    assert isinstance(snap, dict) and "installed" in snap, "Invalid Arena status snapshot"

    app = QGuiApplication.instance() or QGuiApplication(["arena-manager-self-check"])
    qml_dir = _INSTALLER_DIR / "arena_qml"
    main_qml = qml_dir / "Main.qml"
    assert main_qml.is_file(), f"Missing {main_qml}"

    bridge = _create_bridge(ctrl, app, auto_fetch=False)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("arenaBridge", bridge)
    engine.load(QUrl.fromLocalFile(str(main_qml)))
    roots = engine.rootObjects()
    if not roots:
        print("self-check failed: Main.qml produced no root objects", file=sys.stderr)
        return 1
    roots[0].setProperty("visible", False)
    compat = (snap.get("doctor") or {}).get("runtime_compat") or {}
    tls = ctrl.get_tls_status()
    print(
        f"arena-manager {ARENA_MANAGER_VERSION} self-check OK "
        f"(installed={snap['installed']}, current={snap['current']}, "
        f"deps_ok={snap['doctor']['dependencies_ok']}, "
        f"compat={compat.get('status', 'unknown')}, "
        f"tls_ok={tls.get('ok')})"
    )
    return 0


def _create_bridge(controller: core.ArenaManagerController, app, auto_fetch: bool = True):
    from PySide6.QtCore import QObject, Property, Signal, Slot, Qt, QUrl
    from PySide6.QtGui import QDesktopServices, QGuiApplication

    icon_paths = _resolve_app_icon_paths()
    icon_url = QUrl.fromLocalFile(str(icon_paths[0])).toString() if icon_paths else ""

    class ArenaBridge(QObject):
        statusChanged = Signal()
        releasesChanged = Signal()
        releaseNotesChanged = Signal()
        busyChanged = Signal()
        progressChanged = Signal()
        logChanged = Signal()
        bannerChanged = Signal()
        previewReady = Signal(str, str, str, bool)  # actionId, title, previewText, isDestructive
        themeChanged = Signal()

        # Internal thread-safe UI delivery signals
        _sigLogLine = Signal(str)
        _sigProgress = Signal(float, str)
        _sigTaskDone = Signal(str, bool, int, str, object)

        def __init__(self, ctrl: core.ArenaManagerController, parent=None):
            super().__init__(parent)
            self._ctrl = ctrl
            self._status = {}
            self._releases = []
            self._selected_tag = ""
            self._releases_error = ""
            self._releases_error_kind = ""  # "" | "tls" | "api" | "network"
            self._releases_loading = False
            self._busy = False
            self._busy_label = ""
            self._progress = -1.0  # < 0 means indeterminate
            self._logs = []
            self._banner_kind = ""
            self._banner_text = ""
            self._theme_mode = "system"  # "system" | "dark" | "light"
            self._lock = threading.Lock()
            self._shutting_down = False

            self._sigLogLine.connect(self._append_log_ui)
            self._sigProgress.connect(self._update_progress_ui)
            self._sigTaskDone.connect(self._finish_task_ui)
            self.releasesChanged.connect(self.releaseNotesChanged)
            self.themeChanged.connect(self.releaseNotesChanged)

            try:
                QGuiApplication.styleHints().colorSchemeChanged.connect(
                    lambda *_: self.themeChanged.emit()
                )
            except Exception:
                pass
            try:
                app.aboutToQuit.connect(self._on_about_to_quit)
            except Exception:
                pass

            self._load_status_sync()
            if auto_fetch:
                self.refreshReleases()

        def _on_about_to_quit(self) -> None:
            self._shutting_down = True

        def _emit_log_safe(self, line: str) -> None:
            if not self._shutting_down:
                self._sigLogLine.emit(line)

        def _emit_progress_safe(self, frac: float, label: str) -> None:
            if not self._shutting_down:
                self._sigProgress.emit(frac, label)

        def _load_status_sync(self) -> None:
            try:
                self._status = self._ctrl.get_status()
            except Exception as exc:
                self._append_log_ui(f"error: failed to read Arena status: {exc}")
                self._status = {
                    "installed": False,
                    "current": None,
                    "previous": None,
                    "can_rollback": False,
                    "autostart_enabled": False,
                    "autostart_foreign": False,
                    "needs_repair": False,
                    "shell_running": False,
                    "releases": [],
                    "doctor": {
                        "ok": False,
                        "dependencies_ok": False,
                        "daily_use_ready": False,
                        "runtime_compat": {
                            "status": "not_verified",
                            "label": "Runtime compatibility not verified",
                            "summary": "Unable to read host diagnostics.",
                            "remediation": "",
                        },
                        "required_tools": [],
                        "recommended_tools": [],
                        "build_tools": {},
                    },
                }
            self.statusChanged.emit()

        def _append_log_ui(self, line: str) -> None:
            ts = datetime.now().strftime("%H:%M:%S")
            self._logs.append(f"[{ts}] {line}")
            if len(self._logs) > 2000:
                self._logs = self._logs[-1500:]
            self.logChanged.emit()

        def _update_progress_ui(self, fraction: float, label: str) -> None:
            self._progress = fraction
            if label:
                self._busy_label = label
            self.progressChanged.emit()
            self.busyChanged.emit()

        def _set_banner(self, kind: str, text: str) -> None:
            self._banner_kind = kind
            self._banner_text = text
            self.bannerChanged.emit()

        def _start_worker(self, task_id: str, label: str, fn) -> bool:
            with self._lock:
                if self._busy:
                    return False
                self._busy = True
                self._busy_label = label
                self._progress = -1.0
            self.busyChanged.emit()
            self.progressChanged.emit()

            def runner():
                try:
                    ok, code, summary, payload = fn()
                except Exception as exc:
                    self._emit_log_safe(f"error: {exc}")
                    ok, code, summary, payload = False, 1, str(exc), None
                if not self._shutting_down:
                    self._sigTaskDone.emit(task_id, ok, code, summary, payload)

            threading.Thread(target=runner, daemon=True, name=f"arena-{task_id}").start()
            return True

        def _finish_task_ui(self, task_id: str, ok: bool, code: int, summary: str, payload) -> None:
            with self._lock:
                self._busy = False
                self._busy_label = ""
                self._progress = -1.0
            self.busyChanged.emit()
            self.progressChanged.emit()

            if task_id == "fetch_releases":
                self._releases_loading = False
                if ok and isinstance(payload, list):
                    self._releases = payload
                    self._releases_error = ""
                    self._releases_error_kind = ""
                    tags = [r.tag_name for r in self._releases]
                    if self._selected_tag not in tags:
                        self._selected_tag = tags[0] if tags else ""
                else:
                    self._releases_error = summary
                    self._releases_error_kind = str(payload or "network")
                self.statusChanged.emit()
                self.releasesChanged.emit()
                return

            if task_id.startswith("preview:") and isinstance(payload, dict):
                if ok:
                    self.previewReady.emit(
                        payload["action_id"],
                        payload["title"],
                        payload["text"],
                        bool(payload.get("destructive", False)),
                    )
                    if payload["action_id"] == "":
                        self._set_banner(
                            "info",
                            f"{payload['title']} finished — dry-run only; no changes were made.",
                        )
                    else:
                        self._set_banner("info", f"{payload['title']} ready — review before confirming.")
                else:
                    self._set_banner("error", summary)
                self._load_status_sync()
                return

            # Refresh authoritative status after any operation
            self._load_status_sync()
            self.releasesChanged.emit()
            if ok:
                self._set_banner("success", summary)
            else:
                self._set_banner("error", f"{summary} (exit {code}). Inspect Diagnostics & Logs for details.")

        def _selected_release_obj(self):
            for rel in self._releases:
                if rel.tag_name == self._selected_tag:
                    return rel
            return self._releases[0] if self._releases else None

        # --- Theme properties ---
        @Property(str, notify=themeChanged)
        def themeMode(self) -> str:
            return self._theme_mode

        @Property(bool, notify=themeChanged)
        def isDarkTheme(self) -> bool:
            if self._theme_mode == "dark":
                return True
            if self._theme_mode == "light":
                return False
            try:
                return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
            except Exception:
                return True

        @Slot(str)
        def setThemeMode(self, mode: str) -> None:
            if mode in ("system", "dark", "light") and mode != self._theme_mode:
                self._theme_mode = mode
                self.themeChanged.emit()

        # --- Basic metadata ---
        @Property(str, constant=True)
        def managerVersion(self) -> str:
            return ARENA_MANAGER_VERSION

        @Property(str, constant=True)
        def canonicalRepo(self) -> str:
            return releases.CANONICAL_SLUG

        @Property(str, constant=True)
        def appIconUrl(self) -> str:
            return icon_url

        @Property("QVariantMap", notify=statusChanged)
        def tlsStatus(self) -> dict:
            return self._ctrl.get_tls_status()

        # --- Authoritative Arena Status properties ---
        @Property("QVariantMap", notify=statusChanged)
        def status(self) -> dict:
            return self._status

        @Property(bool, notify=statusChanged)
        def installed(self) -> bool:
            return bool(self._status.get("installed"))

        @Property(str, notify=statusChanged)
        def currentVersion(self) -> str:
            return str(self._status.get("current") or "")

        @Property(str, notify=statusChanged)
        def previousVersion(self) -> str:
            return str(self._status.get("previous") or "")

        @Property(bool, notify=statusChanged)
        def canRollback(self) -> bool:
            return bool(self._status.get("can_rollback"))

        @Property(bool, notify=statusChanged)
        def needsRepair(self) -> bool:
            return bool(self._status.get("needs_repair"))

        @Property(bool, notify=statusChanged)
        def shellRunning(self) -> bool:
            return bool(self._status.get("shell_running"))

        @Property(bool, notify=statusChanged)
        def autostartEnabled(self) -> bool:
            return bool(self._status.get("autostart_enabled"))

        @Property(bool, notify=statusChanged)
        def autostartForeign(self) -> bool:
            return bool(self._status.get("autostart_foreign"))

        @Property("QVariantList", notify=statusChanged)
        def installedReleases(self) -> list:
            return list(self._status.get("releases") or [])

        @Property("QVariantMap", notify=statusChanged)
        def doctorInfo(self) -> dict:
            return dict(self._status.get("doctor") or {})

        # --- Release properties ---
        @Property("QVariantList", notify=releasesChanged)
        def availableReleases(self) -> list:
            installed_ver = self._status.get("current")
            out = []
            for r in self._releases:
                out.append(
                    {
                        "tag_name": r.tag_name,
                        "name": r.display_title,
                        "status_label": r.status_label,
                        "channel": r.channel,
                        "channel_label": r.channel_label,
                        "is_development_preview": r.is_development_preview,
                        "published_date": r.published_date,
                        "is_latest": r.is_latest,
                        "prerelease": r.prerelease,
                        "is_installed": bool(installed_ver and installed_ver == r.tag_name),
                        "commit_sha": r.commit_sha,
                        "html_url": r.html_url,
                        "body": r.body,
                    }
                )
            return out

        @Property(str, notify=releasesChanged)
        def selectedReleaseTag(self) -> str:
            return self._selected_tag

        @Property("QVariantMap", notify=releasesChanged)
        def selectedRelease(self) -> dict:
            rel = self._selected_release_obj()
            if rel is None:
                return {}
            cmp_info = releases.evaluate_update_status(
                self._status.get("current"), rel, self._releases
            )
            return {
                "tag_name": rel.tag_name,
                "name": rel.display_title,
                "status_label": rel.status_label,
                "channel": rel.channel,
                "channel_label": rel.channel_label,
                "is_development_preview": rel.is_development_preview,
                "published_date": rel.published_date,
                "is_latest": rel.is_latest,
                "prerelease": rel.prerelease,
                "commit_sha": rel.commit_sha,
                "html_url": rel.html_url,
                "body": rel.body or "No release notes provided.",
                "trust_summary": releases.describe_trust_guarantees(rel.tag_name, rel.commit_sha),
                "update_state": cmp_info["state"],
                "update_label": cmp_info["label"],
                "update_detail": cmp_info["detail"],
                "can_install": cmp_info["can_install"],
                "can_update": cmp_info["can_update"],
            }

        @Property("QVariantMap", notify=releasesChanged)
        def latestComparison(self) -> dict:
            latest = self._releases[0] if self._releases else None
            info = releases.evaluate_update_status(
                self._status.get("current"), latest, self._releases
            )
            info["latest_tag"] = latest.tag_name if latest else ""
            info["latest_title"] = latest.display_title if latest else ""
            info["latest_channel_label"] = latest.channel_label if latest else ""
            return info

        @Property(str, notify=releasesChanged)
        def releasesError(self) -> str:
            return self._releases_error

        @Property(str, notify=releasesChanged)
        def releasesErrorKind(self) -> str:
            return self._releases_error_kind

        @Property(str, notify=releaseNotesChanged)
        def selectedReleaseNotesHtml(self) -> str:
            rel = self._selected_release_obj()
            body = rel.body if rel is not None else ""
            return releases.render_safe_release_notes_html(body, dark=self.isDarkTheme)

        @Property(bool, notify=releasesChanged)
        def releasesLoading(self) -> bool:
            return self._releases_loading

        # --- Busy / Progress / Log / Banner properties ---
        @Property(bool, notify=busyChanged)
        def busy(self) -> bool:
            return self._busy

        @Property(str, notify=busyChanged)
        def busyLabel(self) -> str:
            return self._busy_label

        @Property(float, notify=progressChanged)
        def progressValue(self) -> float:
            return self._progress

        @Property(str, notify=logChanged)
        def logText(self) -> str:
            return "\n".join(self._logs)

        @Property(str, notify=bannerChanged)
        def bannerKind(self) -> str:
            return self._banner_kind

        @Property(str, notify=bannerChanged)
        def bannerText(self) -> str:
            return self._banner_text

        # --- Slots ---
        @Slot(str)
        def selectRelease(self, tag: str) -> None:
            if tag and tag != self._selected_tag:
                self._selected_tag = tag
                self.releasesChanged.emit()

        @Slot()
        def dismissBanner(self) -> None:
            self._set_banner("", "")

        @Slot()
        def clearLog(self) -> None:
            self._logs.clear()
            self.logChanged.emit()

        @Slot()
        def copyLogToClipboard(self) -> None:
            cb = QGuiApplication.clipboard()
            if cb is not None:
                cb.setText("\n".join(self._logs))
                self._set_banner("info", "Operation log copied to clipboard.")

        @Slot()
        def refreshStatus(self) -> None:
            self._load_status_sync()
            self.releasesChanged.emit()

        @Slot(str)
        def openSafeExternalUrl(self, url: str) -> None:
            parsed = urllib.parse.urlparse((url or "").strip())
            if parsed.scheme == "https" and parsed.netloc:
                QDesktopServices.openUrl(QUrl(url.strip()))

        @Slot()
        def refreshReleases(self) -> None:
            if self._releases_loading:
                return
            self._releases_loading = True
            self._releases_error = ""
            self._releases_error_kind = ""
            self.releasesChanged.emit()

            def work():
                self._emit_log_safe(f"Fetching published releases from {releases.CANONICAL_SLUG}…")
                try:
                    rels = self._ctrl.fetch_releases()
                except releases.ReleaseTLSError as exc:
                    self._emit_log_safe(f"TLS trust error: {exc}")
                    return False, 1, str(exc), "tls"
                except releases.ReleaseAPIError as exc:
                    self._emit_log_safe(f"GitHub API error: {exc}")
                    return False, 1, str(exc), "api"
                except releases.ReleaseNetworkError as exc:
                    self._emit_log_safe(f"Network error: {exc}")
                    return False, 1, str(exc), "network"
                self._emit_log_safe(f"Found {len(rels)} published QS-KDE release(s).")
                return True, 0, f"Loaded {len(rels)} release(s).", rels

            if not self._start_worker("fetch_releases", "Checking GitHub releases…", work):
                self._releases_loading = False
                self.releasesChanged.emit()

        @Slot(bool, bool)
        def requestInstallConfirmation(self, enable_autostart: bool, build_bridge: bool) -> None:
            rel = self._selected_release_obj()
            if rel is None:
                self._set_banner("error", "No official release is selected.")
                return
            is_update = bool(self._status.get("installed"))
            verb = "Update" if is_update else "Install"
            action_id = (
                f"release_apply:{'update' if is_update else 'install'}:"
                f"{int(enable_autostart and not is_update)}:{int(build_bridge)}"
            )
            compat = (self._status.get("doctor") or {}).get("runtime_compat") or {}
            lines = [
                f"Action:       {verb} QS-KDE {rel.tag_name}",
                f"Repository:   {releases.CANONICAL_SLUG} (immutable tag -> commit resolution)",
                f"Autostart:    {'enabled at KDE login' if (enable_autostart and not is_update) else ('preserved' if is_update else 'disabled (default)')}",
                f"KWin bridge:  {'build locally (--build-bridge)' if build_bridge else 'skip (snapshot fallback)'}",
                f"User config:  preserved at {self._status.get('user_config_dir') or '~/.config/quickshell-kde'}",
                f"Plasma:       existing Plasma panels remain untouched",
            ]
            if compat.get("status") == "warning":
                lines.append("")
                lines.append(f"COMPATIBILITY WARNING: {compat.get('summary', '')}")
                if compat.get("remediation"):
                    lines.append(f"Remediation: {compat['remediation']}")
            lines.append("")
            lines.append("Tip: Use 'Preview Plan (Dry-Run)' if you want Arena to download and inspect the exact file plan first without making changes.")
            self.previewReady.emit(
                action_id,
                f"Confirm {verb} — {rel.tag_name}",
                "\n".join(lines),
                False,
            )

        @Slot()
        def runDoctor(self) -> None:
            def work():
                res = self._ctrl.run_doctor(on_log=self._emit_log_safe)
                return res.ok, res.exit_code, res.summary, None

            self._start_worker("doctor", "Running Arena dependency & health diagnostics…", work)

        @Slot(bool, bool)
        def previewSelectedRelease(self, enable_autostart: bool, build_bridge: bool) -> None:
            rel = self._selected_release_obj()
            if rel is None:
                self._set_banner("error", "No official release is selected.")
                return
            is_update = bool(self._status.get("installed"))

            def on_prog(done: int, total):
                if total and total > 0:
                    self._emit_progress_safe(min(1.0, done / total), f"Downloading {rel.tag_name}…")

            def work():
                res = self._ctrl.preview_release(
                    rel,
                    is_update=is_update,
                    enable_autostart=enable_autostart,
                    build_bridge=build_bridge,
                    on_log=self._emit_log_safe,
                    on_progress=on_prog,
                )
                title = f"Dry-Run {'Update' if is_update else 'Install'} Plan — {rel.tag_name}"
                # Dry-run previews are strictly read-only: never attach an
                # executable action_id or offer a Proceed button that mutates
                # installation state, stops the shell, or enables autostart.
                banner_line = (
                    "DRY-RUN PREVIEW ONLY — No installation files were modified, "
                    "the running shell was not stopped, and autostart was not changed.\n\n"
                )
                return res.ok, res.exit_code, res.summary, {
                    "action_id": "",
                    "title": title,
                    "text": banner_line + (res.stdout or res.summary),
                    "destructive": False,
                }

            self._start_worker("preview:release", f"Preparing dry-run preview for {rel.tag_name}…", work)

        @Slot(bool, bool)
        def installOrUpdateSelectedRelease(self, enable_autostart: bool, build_bridge: bool) -> None:
            rel = self._selected_release_obj()
            if rel is None:
                self._set_banner("error", "No official release is selected.")
                return
            is_update = bool(self._status.get("installed"))

            def on_prog(done: int, total):
                if total and total > 0:
                    self._emit_progress_safe(min(1.0, done / total), f"Downloading {rel.tag_name}…")

            def work():
                res = self._ctrl.install_or_update_release(
                    rel,
                    is_update=is_update,
                    enable_autostart=enable_autostart,
                    build_bridge=build_bridge,
                    on_log=self._emit_log_safe,
                    on_progress=on_prog,
                )
                verb = "Updated to" if is_update else "Installed"
                summary = f"{verb} QS-KDE {rel.tag_name}." if res.ok else res.summary
                return res.ok, res.exit_code, summary, None

            label = f"{'Updating to' if is_update else 'Installing'} {rel.tag_name}…"
            self._start_worker("install_release", label, work)

        @Slot()
        def previewRollback(self) -> None:
            def work():
                res = self._ctrl.preview_rollback(on_log=self._emit_log_safe)
                return res.ok, res.exit_code, res.summary, {
                    "action_id": "rollback",
                    "title": "Rollback Plan (Dry-Run)",
                    "text": res.stdout or res.summary,
                    "destructive": False,
                }

            self._start_worker("preview:rollback", "Generating rollback preview…", work)

        @Slot()
        def runRollback(self) -> None:
            def work():
                res = self._ctrl.rollback(on_log=self._emit_log_safe)
                return res.ok, res.exit_code, ("Rolled back to previous release." if res.ok else res.summary), None

            self._start_worker("rollback", "Rolling back via Arena Installer…", work)

        @Slot()
        def previewRepair(self) -> None:
            def work():
                res = self._ctrl.preview_repair(on_log=self._emit_log_safe)
                return res.ok, res.exit_code, res.summary, {
                    "action_id": "repair",
                    "title": "Repair Plan (Dry-Run)",
                    "text": res.stdout or res.summary,
                    "destructive": False,
                }

            self._start_worker("preview:repair", "Generating repair preview…", work)

        @Slot()
        def runRepair(self) -> None:
            def work():
                res = self._ctrl.repair(on_log=self._emit_log_safe)
                return res.ok, res.exit_code, ("Arena repair completed." if res.ok else res.summary), None

            self._start_worker("repair", "Repairing installation via Arena Installer…", work)

        @Slot()
        def previewUninstall(self) -> None:
            def work():
                res = self._ctrl.preview_uninstall(on_log=self._emit_log_safe)
                return res.ok, res.exit_code, res.summary, {
                    "action_id": "uninstall",
                    "title": "Uninstall Plan (User Config Preserved)",
                    "text": res.stdout or res.summary,
                    "destructive": True,
                }

            self._start_worker("preview:uninstall", "Generating uninstall preview…", work)

        @Slot()
        def runUninstall(self) -> None:
            def work():
                res = self._ctrl.uninstall(on_log=self._emit_log_safe)
                return res.ok, res.exit_code, ("Uninstalled QS-KDE (user configuration preserved)." if res.ok else res.summary), None

            self._start_worker("uninstall", "Uninstalling QS-KDE via Arena Installer…", work)

        @Slot(bool)
        def setAutostart(self, enabled: bool) -> None:
            def work():
                res = self._ctrl.set_autostart(enabled, on_log=self._emit_log_safe)
                label = "Autostart enabled." if enabled else "Autostart disabled (Plasma login preserved)."
                return res.ok, res.exit_code, (label if res.ok else res.summary), None

            self._start_worker("autostart", "Updating autostart preference…", work)

        @Slot()
        def launchShell(self) -> None:
            def work():
                res = self._ctrl.launch_installed_shell(on_log=self._emit_log_safe)
                return res.ok, res.exit_code, res.summary, None

            self._start_worker("launch", "Launching installed QS-KDE…", work)

        @Slot()
        def stopShell(self) -> None:
            def work():
                res = self._ctrl.stop_installed_shell(on_log=self._emit_log_safe)
                return res.ok, res.exit_code, res.summary, None

            self._start_worker("stop", "Stopping installed QS-KDE instance…", work)

        @Slot(str)
        def executeConfirmedAction(self, action_id: str) -> None:
            # Strict fail-closed guard: empty or readonly action_ids from
            # dry-run previews must never trigger any state-mutating action.
            if not action_id or action_id.startswith("readonly"):
                return
            if action_id == "rollback":
                self.runRollback()
            elif action_id == "repair":
                self.runRepair()
            elif action_id == "uninstall":
                self.runUninstall()
            elif action_id.startswith("release_apply:"):
                parts = action_id.split(":")
                if len(parts) == 4:
                    self.installOrUpdateSelectedRelease(parts[2] == "1", parts[3] == "1")

    return ArenaBridge(controller, parent=app)


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "--arena-cli":
        return _dispatch_internal_arena_cli(args[1:])
    if args and args[0] == "--self-check":
        return _run_self_check()
    if args and args[0] in ("--version", "-V"):
        print(f"QS-KDE Arena Manager {ARENA_MANAGER_VERSION} (Arena Installer {arena.INSTALLER_RELEASE})")
        return 0

    # Capture original host environment BEFORE setting Manager-only rendering
    # defaults so launched QS-KDE and host tools never inherit them.
    original_env = dict(os.environ)
    configure_gui_rendering_backend(apply_qt_api=True)

    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtGui import QGuiApplication, QIcon
    from PySide6.QtQml import QQmlApplicationEngine

    app = QGuiApplication(sys.argv)
    app.setApplicationName("QS-KDE Arena Manager")
    app.setOrganizationName("QS-KDE")
    app.setDesktopFileName("qs-kde-arena-manager")

    icon_paths = _resolve_app_icon_paths()
    if icon_paths:
        icon = QIcon()
        for p in icon_paths:
            icon.addFile(str(p))
        app.setWindowIcon(icon)

    # Clean graceful shutdown on SIGINT (Ctrl+C) and SIGTERM without traceback
    def _handle_shutdown_signal(_signum, _frame):
        app.quit()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handle_shutdown_signal)
        except (ValueError, OSError):
            pass

    sig_timer = QTimer(app)
    sig_timer.setInterval(250)
    sig_timer.timeout.connect(lambda: None)
    sig_timer.start()
    app.aboutToQuit.connect(sig_timer.stop)

    ctrl = core.ArenaManagerController(env=original_env)
    bridge = _create_bridge(ctrl, app, auto_fetch=True)

    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("arenaBridge", bridge)
    main_qml = _INSTALLER_DIR / "arena_qml" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(main_qml)))
    if not engine.rootObjects():
        print(f"error: failed to load {main_qml}", file=sys.stderr)
        return 1
    try:
        return app.exec()
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
