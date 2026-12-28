#!/usr/bin/env python3
"""
Reproducible portable x86_64 AppImage builder for QS-KDE Arena Manager.

Steps:
1. Build a lean PyInstaller --onedir bundle of `installer/arena_manager_app.py`
   including `arena_installer.py`, `arena_releases.py`, `arena_manager_core.py`,
   `arena_qml/`, and `packaging/arena-manager.svg` (excluding unused heavy Qt
   modules).
2. Assemble `AppDir/` with `AppRun` (saving host env under `ARENA_ORIG_*`),
   desktop entry, icon, and full third-party license/redistribution notices
   (MIT `LICENSE`, `THIRD_PARTY_NOTICES.md`, plus wheel license files from
   `PySide6_Essentials` and `shiboken6`).
3. Verify `appimagetool` SHA-256 against the pinned official `1.9.1` release
   digest before executing it to produce the AppImage and `.sha256` checksum.
4. Smoke-test the generated AppImage in an isolated temporary `HOME` via
   `--appimage-extract-and-run` (`--version`, `--arena-cli status --json`, and
   offscreen `--self-check`).
"""

import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

APPIMAGETOOL_VERSION = "1.9.1"
APPIMAGETOOL_URL = (
    f"https://github.com/AppImage/appimagetool/releases/download/"
    f"{APPIMAGETOOL_VERSION}/appimagetool-x86_64.AppImage"
)
APPIMAGETOOL_SHA256 = "ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"

# Unused Qt modules trimmed from the PyInstaller bundle to keep the AppImage lean
EXCLUDED_QT_MODULES = (
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DExtras",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DRender",
    "PySide6.QtBluetooth",
    "PySide6.QtCharts",
    "PySide6.QtConcurrent",
    "PySide6.QtDataVisualization",
    "PySide6.QtDesigner",
    "PySide6.QtGraphs",
    "PySide6.QtGraphsWidgets",
    "PySide6.QtHelp",
    "PySide6.QtHttpServer",
    "PySide6.QtLocation",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtNfc",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtPositioning",
    "PySide6.QtPrintSupport",
    "PySide6.QtQuick3D",
    "PySide6.QtRemoteObjects",
    "PySide6.QtScxml",
    "PySide6.QtSensors",
    "PySide6.QtSerialBus",
    "PySide6.QtSerialPort",
    "PySide6.QtSpatialAudio",
    "PySide6.QtSql",
    "PySide6.QtStateMachine",
    "PySide6.QtTest",
    "PySide6.QtTextToSpeech",
    "PySide6.QtUiTools",
    "PySide6.QtWebChannel",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebSockets",
    "PySide6.QtWebView",
    "PySide6.QtWidgets",
    "PySide6.QtXml",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_dist_licenses(pkg_name: str, dest_dir: Path) -> int:
    """Copy license/notice/metadata files shipped inside an installed Python
    wheel's dist-info (including PEP 639 `licenses/` subtrees) into AppDir."""
    copied = 0
    dist = None
    for candidate in (pkg_name, pkg_name.replace("-", "_")):
        try:
            dist = importlib.metadata.distribution(candidate)
            break
        except importlib.metadata.PackageNotFoundError:
            continue
    if dist is None:
        return 0
    dest_dir.mkdir(parents=True, exist_ok=True)
    seen = set()
    dist_path = getattr(dist, "_path", None)
    if dist_path and Path(dist_path).is_dir():
        for src in sorted(Path(dist_path).rglob("*")):
            if not src.is_file():
                continue
            low = src.name.lower()
            if any(tok in low for tok in ("license", "copying", "notice")) or src.name == "METADATA":
                rel_name = str(src.relative_to(dist_path)).replace(os.sep, "_")
                if rel_name not in seen:
                    shutil.copy2(src, dest_dir / rel_name)
                    seen.add(rel_name)
                    copied += 1
    for rel in dist.files or []:
        rel_str = str(rel)
        if any(tok in rel_str.lower() for tok in ("license", "copying", "notice")):
            src = Path(dist.locate_file(rel))
            if src.is_file():
                out_name = Path(rel_str).name
                if out_name not in seen:
                    shutil.copy2(src, dest_dir / out_name)
                    seen.add(out_name)
                    copied += 1
    return copied


def build_appimage(
    version: str,
    output_dir: Path,
    appimagetool_path: Path,
    skip_smoke_test: bool = False,
) -> tuple:
    repo_root = Path(__file__).resolve().parents[2]
    installer_dir = repo_root / "installer"
    pkg_dir = installer_dir / "packaging"

    if not appimagetool_path.is_file():
        raise FileNotFoundError(f"appimagetool not found at {appimagetool_path}")
    actual_sha = sha256_file(appimagetool_path)
    if actual_sha != APPIMAGETOOL_SHA256:
        raise RuntimeError(
            f"appimagetool SHA-256 mismatch!\n"
            f"  expected ({APPIMAGETOOL_VERSION}): {APPIMAGETOOL_SHA256}\n"
            f"  actual:                {actual_sha}"
        )
    os.chmod(appimagetool_path, 0o755)

    output_dir.mkdir(parents=True, exist_ok=True)
    work_dir = Path(tempfile.mkdtemp(prefix="qskde-appimage-build-"))
    try:
        pyi_dist = work_dir / "dist"
        pyi_work = work_dir / "build"
        pyi_spec = work_dir / "spec"

        pyi_cmd = [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onedir",
            "--name",
            "qs-kde-arena-manager",
            "--distpath",
            str(pyi_dist),
            "--workpath",
            str(pyi_work),
            "--specpath",
            str(pyi_spec),
            "--paths",
            str(installer_dir),
            "--hidden-import",
            "arena_installer",
            "--hidden-import",
            "arena_releases",
            "--hidden-import",
            "arena_manager_core",
            "--add-data",
            f"{installer_dir / 'arena_qml'}:arena_qml",
            "--add-data",
            f"{pkg_dir / 'arena-manager.svg'}:packaging",
        ]
        for mod in EXCLUDED_QT_MODULES:
            pyi_cmd.extend(["--exclude-module", mod])
        pyi_cmd.append(str(installer_dir / "arena_manager_app.py"))

        print("Running PyInstaller:", " ".join(pyi_cmd))
        subprocess.run(pyi_cmd, check=True)

        bundle_dir = pyi_dist / "qs-kde-arena-manager"
        assert (bundle_dir / "qs-kde-arena-manager").is_file(), "PyInstaller binary missing"

        # Assemble AppDir
        appdir = work_dir / "AppDir"
        usr_bin = appdir / "usr" / "bin"
        lic_dir = appdir / "usr" / "share" / "licenses" / "qs-kde-arena-manager"
        usr_bin.mkdir(parents=True, exist_ok=True)
        lic_dir.mkdir(parents=True, exist_ok=True)

        # Place PyInstaller onedir contents cleanly inside usr/bin/
        for item in bundle_dir.iterdir():
            shutil.move(str(item), str(usr_bin / item.name))

        # Copy AppRun, desktop file, icon, and license notices
        apprun_dst = appdir / "AppRun"
        shutil.copy2(pkg_dir / "AppRun", apprun_dst)
        os.chmod(apprun_dst, 0o755)
        shutil.copy2(pkg_dir / "arena-manager.desktop", appdir / "arena-manager.desktop")
        shutil.copy2(pkg_dir / "arena-manager.svg", appdir / "arena-manager.svg")
        shutil.copy2(pkg_dir / "arena-manager.svg", appdir / ".DirIcon")

        shutil.copy2(repo_root / "LICENSE", lic_dir / "LICENSE")
        shutil.copy2(pkg_dir / "THIRD_PARTY_NOTICES.md", lic_dir / "THIRD_PARTY_NOTICES.md")
        ps_count = copy_dist_licenses("PySide6-Essentials", lic_dir / "pyside6")
        sh_count = copy_dist_licenses("shiboken6", lic_dir / "shiboken6")
        pyi_count = copy_dist_licenses("pyinstaller", lic_dir / "pyinstaller")
        # Include verbatim LGPL-3.0 / GPL-3.0 texts when provided by build OS (Ubuntu /usr/share/common-licenses)
        sys_lic_count = 0
        for src_lic, dst_name in (
            (Path("/usr/share/common-licenses/LGPL-3"), "LGPL-3.0.txt"),
            (Path("/usr/share/common-licenses/GPL-3"), "GPL-3.0.txt"),
        ):
            if src_lic.is_file():
                shutil.copy2(src_lic, lic_dir / dst_name)
                sys_lic_count += 1
        (lic_dir / "PYTHON-PSF-NOTICE.txt").write_text(
            "Python Software Foundation License Version 2 (PSF-2.0)\n\n" + sys.copyright + "\n",
            encoding="utf-8",
        )
        print(
            f"Bundled license files: PySide6-Essentials={ps_count}, "
            f"shiboken6={sh_count}, pyinstaller={pyi_count}, system_lgpl_gpl={sys_lic_count}"
        )
        if ps_count == 0 or sh_count == 0:
            raise RuntimeError("Expected PySide6-Essentials and shiboken6 license/metadata notices in AppDir")

        artifact_name = f"QS-KDE-Arena-Manager-{version}-x86_64.AppImage"
        artifact_path = output_dir / artifact_name
        if artifact_path.exists():
            artifact_path.unlink()

        tool_env = dict(os.environ)
        tool_env["ARCH"] = "x86_64"
        tool_cmd = [
            str(appimagetool_path),
            "--appimage-extract-and-run",
            "--no-appstream",
            str(appdir),
            str(artifact_path),
        ]
        print("Running appimagetool:", " ".join(tool_cmd))
        subprocess.run(tool_cmd, env=tool_env, check=True)
        os.chmod(artifact_path, 0o755)

        digest = sha256_file(artifact_path)
        sha_path = output_dir / f"{artifact_name}.sha256"
        sha_path.write_text(f"{digest}  {artifact_name}\n", encoding="utf-8")
        print(f"Built {artifact_path} ({artifact_path.stat().st_size} bytes)")
        print(f"SHA-256: {digest}")

        if not skip_smoke_test:
            smoke_test_appimage(artifact_path)

        return artifact_path, sha_path
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def smoke_test_appimage(artifact_path: Path) -> None:
    """Validate the built AppImage in a completely isolated temporary HOME
    using --appimage-extract-and-run (works even without FUSE)."""
    with tempfile.TemporaryDirectory(prefix="qskde-appimage-smoke-") as tmp:
        env = dict(os.environ)
        env["HOME"] = tmp
        env["XDG_DATA_HOME"] = os.path.join(tmp, ".local", "share")
        env["XDG_CONFIG_HOME"] = os.path.join(tmp, ".config")
        env["XDG_CACHE_HOME"] = os.path.join(tmp, ".cache")
        env["QT_QPA_PLATFORM"] = "offscreen"

        ver = subprocess.run(
            [str(artifact_path), "--appimage-extract-and-run", "--version"],
            env=env,
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        print("SMOKE --version:", ver.stdout.strip())

        st = subprocess.run(
            [str(artifact_path), "--appimage-extract-and-run", "--arena-cli", "status", "--json"],
            env=env,
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        parsed = json.loads(st.stdout)
        assert parsed["installed"] is False, parsed
        assert parsed["data_root"].startswith(tmp), parsed
        print("SMOKE --arena-cli status --json: OK")

        sc = subprocess.run(
            [str(artifact_path), "--appimage-extract-and-run", "--self-check"],
            env=env,
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        print("SMOKE --self-check:", sc.stdout.strip())


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Build QS-KDE Arena Manager x86_64 AppImage")
    parser.add_argument("--version", default="0.1.0", help="Arena Manager version (e.g. 0.1.0)")
    parser.add_argument("--output-dir", default="dist-appimage", help="Output directory")
    parser.add_argument("--appimagetool", required=True, help="Path to pinned appimagetool-x86_64.AppImage")
    parser.add_argument("--skip-smoke-test", action="store_true")
    args = parser.parse_args(argv)
    build_appimage(
        version=args.version,
        output_dir=Path(args.output_dir).resolve(),
        appimagetool_path=Path(args.appimagetool).resolve(),
        skip_smoke_test=args.skip_smoke_test,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
