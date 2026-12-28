# Third-Party Licenses & Redistribution Notices — QS-KDE Arena Manager AppImage

This document covers the bundled components redistributed inside the portable
`QS-KDE-Arena-Manager-<version>-x86_64.AppImage` artifact.

---

## 1. QS-KDE Arena Manager & Arena Installer
- **Project:** `SnTR370/quickshell-kde` (`installer/`)
- **License:** MIT License (included verbatim in `LICENSE` and inside `usr/share/licenses/qs-kde-arena-manager/LICENSE`)

## 2. Python Runtime (CPython 3.12)
- **Project:** Python Software Foundation (`https://www.python.org/`)
- **License:** Python Software Foundation License Version 2 (`PSF-2.0`)
- **Notice:** Standard CPython interpreter and standard library modules are bundled by PyInstaller to provide self-contained execution without requiring a specific host Python version.

## 3. PySide6-Essentials & Shiboken6 (Qt for Python 6.8.3)
- **Project:** The Qt Company / Qt Project (`https://www.qt.io/`, `https://wiki.qt.io/Qt_for_Python`)
- **Packages Bundled:** `PySide6-Essentials==6.8.3`, `shiboken6==6.8.3`
- **License:** GNU Lesser General Public License v3.0 (`LGPL-3.0-only`) / GPL-3.0-only
- **LGPLv3 Compliance & Relinking Notice:**
  - Qt 6 and PySide6 shared libraries are dynamically linked inside the AppImage (`usr/bin/_internal/PySide6/Qt/lib/`).
  - Users may inspect, extract, replace, or relink the LGPLv3 shared libraries by running `./QS-KDE-Arena-Manager-<version>-x86_64.AppImage --appimage-extract`, substituting compatible Qt 6 / PySide6 shared libraries inside `squashfs-root/usr/bin/_internal/`, and running `squashfs-root/AppRun`.
  - Complete corresponding upstream source code for Qt 6.8.3 and PySide6 6.8.3 is available from The Qt Project official archives: `https://download.qt.io/official_releases/QtForPython/pyside6/` and `https://download.qt.io/official_releases/qt/6.8/6.8.3/`.
  - Upstream Qt / PySide6 / Shiboken6 license texts from the installed wheels are bundled inside `usr/share/licenses/qs-kde-arena-manager/pyside6/` and `usr/share/licenses/qs-kde-arena-manager/shiboken6/`.

## 4. PyInstaller Bootloader (6.22.3)
- **Project:** PyInstaller Development Team (`https://pyinstaller.org/`)
- **License:** GPL-2.0-or-later with Bootloader Exception (permits bundling and distributing MIT/LGPL applications without imposing GPL on the bundled application).

## 5. AppImage Type 2 Runtime (`appimagetool 1.9.1`)
- **Project:** AppImageKit / `AppImage/appimagetool` (`https://github.com/AppImage/appimagetool`, release `1.9.1`, commit `8c8c91f762b246df1398050a4b35afb98f2d7c81`)
- **License:** MIT License

---

## Compatibility & Trust Scope

- The `x86_64` AppImage is built on Ubuntu 22.04 (`glibc 2.35`, `manylinux_2_28_x86_64` PySide6 wheels) and validated on Arch Linux with KDE Plasma 6 / KWin Wayland.
- Universal Linux distribution compatibility is **not** claimed; systems with older glibc (< 2.35), non-`x86_64` architectures, or missing desktop Wayland/X11 client libraries may fail to run.
- Always verify the published `.sha256` file (`sha256sum -c QS-KDE-Arena-Manager-<version>-x86_64.AppImage.sha256`) before launching a downloaded AppImage.
