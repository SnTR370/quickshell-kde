## Arena Manager v0.1.2

Standalone graphical installer, updater, rollback, repair, and uninstall manager for **QS-KDE**. Built independently of QS-KDE's active shell so rollback, repair, and removal remain available even if a shell release cannot start.

---

### What's New in v0.1.2

- **Decoupled, Channel-Aware Shell Release Discovery:** Queries paginated GitHub Releases independently of GitHub's repository-level `Latest` marker (so promoting Arena Manager as repository Latest never hides shell releases) and discovers `ab.0.2` as the recommended `alpha-beta` upgrade over `ab.0.1` regardless of GitHub's `prerelease` flag, while keeping Development Preview and future Stable channels clearly distinguished.
- **Strictly Read-Only Preview Plan (Dry-Run):** Previewing an install or update plan is strictly non-mutating (`Close` only) — it never alters installation state, stops a running shell, enables autostart, or executes an update.
- **Safe KDE Super Shortcut Cleanup on Uninstall & Rollback:** Uninstall and `ab.0.2 → ab.0.1` rollback cleanly unregister QS-KDE's managed `KGlobalAccel` Super shortcut and restore the user's backed-up KDE Meta binding from session-global XDG state (`~/.local/state/quickshell-kde/`) before switching or removing files.
- **Preserved Diagnostics & Configuration:** Existing `~/.config/quickshell-kde/` preferences are preserved across upgrades and rollbacks, and host Quickshell/Qt runtime mismatch warnings remain visible without modifying system packages.

---

### Install & Verify (Portable `x86_64` AppImage)

```sh
sha256sum -c QS-KDE-Arena-Manager-0.1.2-x86_64.AppImage.sha256
chmod +x QS-KDE-Arena-Manager-0.1.2-x86_64.AppImage
./QS-KDE-Arena-Manager-0.1.2-x86_64.AppImage
```

- **FUSE-free fallback:** Pass `--appimage-extract-and-run` if FUSE is unavailable.
- **Supported scope:** `x86_64` Linux (`glibc >= 2.35` for the GitHub Actions `ubuntu-22.04` release build), verified on Arch Linux with KDE Plasma 6 and KWin Wayland. Universal Linux distribution compatibility is not claimed.
- **Bundled licenses:** MIT, PSF-2.0, PyInstaller Bootloader Exception, and Qt 6 / PySide6 LGPL-3.0-only notices are included in `THIRD_PARTY_NOTICES.md` and inside `usr/share/licenses/qs-kde-arena-manager/`.
