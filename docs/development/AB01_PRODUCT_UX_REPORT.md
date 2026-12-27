# QS-KDE `ab.0.1` — Product Experience Overhaul Report

- **Branch:** `integration/ab-01`
- **Worktree:** `/home/sena/Projects/quickshell-kde-ab-01`
- **Previous Head:** `02f058bd6339f9d504e011d07e96859ec171a85f`
- **Code Commit Range:** `02f058b..fd1159e` (5 atomic commits + this report commit)
- **Host Versions Observed (read-only):** Arch Linux, `kwin 6.8.4-3`, `plasma-workspace 6.8.4-1`, `quickshell 0.3.2-1`, `qt6-base 6.12.1-2`, `qt6-declarative 6.12.1-1`

---

## 1. User-Visible Changes

### DEVELOPED
- **Original Translucent Visual Identity (`Aether Glass` & `Aether Light`):** Signature dark midnight-slate and light frosted-alabaster glass theme presets with cohesive translucent defaults (`barOpacity: 0.74`, `dockOpacity: 0.76`, `popupOpacity: 0.84`), subtle top-to-bottom optical glass sheen, and 1px specular inner rims across `Surface`, `AnchoredPopup`, `Tooltip`, Bar, Dock, Control Center, Launcher, Settings, and Notifications. All 5 existing themes (`Breeze Dark`, `Breeze Light`, `Catppuccin Mocha`, `Nord`, `Tokyo Night`) and customized user configs are preserved untouched.
- **Control Center Redesign:** Airy translucent hierarchy with circular header medallion and controls, refined 62px 2×2 quick tiles with distinct active/idle/hover/pressed contrast, lighter glass Volume/Brightness/Media blocks, and an unboxed footer session toolbar.
- **Launcher & Settings Modernization:** Translucent modal scrims with rounded `BackgroundEffect.blurRegion`, full Launcher arrow/Enter/Escape keyboard navigation with auto-scroll (`selectedIndex`), cleaner unboxed app grid, pinned app indicator dots, wrapped theme swatch picker in Settings, and clearer floating-overlay vs work-area reservation labels.

### ADDED
- **Non-Focus-Stealing Dock Hover Window Previews:** Hovering any running dock application (single-window or multi-window) reveals its live PipeWire window preview card after dwell (320ms initial, 140ms hover-to-hover handoff) using a dedicated passive `WindowChooserPopup` (`passive: true`, `grabFocus: false`) with a 260ms pointer-bridge grace timer so crossing from icon to preview never prematurely closes it, and leaving both surfaces immediately tears down all capture streams.
- **Internal Shell Surface Exclusion:** Pure identity-based filtering (`WindowFilter.isInternalShellWindow` + defense-in-depth `LivePreviewPolicy.isInternalShellEntry`) excludes QS-KDE's own `org.quickshell`/`quickshell` surfaces from `WindowService`, dock lists, and PipeWire capture without excluding real user apps (Firefox, Konsole, VS Code, Dolphin) whose titles mention Quickshell.
- **Optional Quickshell `Toplevel.setRectangle` / `unsetRectangle` Path:** Wired alongside KDE's native `org.kde.taskmanager` `TasksModel` using dock-local logical coordinates (`IconGeometry.buildLocalGeometryRect`) when a compositor exposes `zwlr_foreign_toplevel_manager_v1`.
- **Focused Regression Suite:** `tests/test_ab01_ux_overhaul.py` covering `Magnification.maxGrowth`, `SmoothedAnimation` contracts, shell self-exclusion, passive hover previews, delegate callback lifetime, theme JSON validation, and repo-wide Qt6 `qmllint`.

### FIXED
- **Smooth Dock Magnification & Motion:** Replaced restarting `NumberAnimation` behaviors across `Dock`, `DockItem`, `MagnifySlot`, and `DockSeparator` with phase-locked `SmoothedAnimation` (`duration: 110ms`, `reversingMode: SmoothedAnimation.Immediate`); pre-allocated static transparent `PanelWindow` headroom (`magnifyAxisHeadroom`, `magnifyLiftHeadroom`) so pointer sweeps never resize the Wayland layer surface, clip blooming icons, or reserve animation headroom in `exclusiveZone`; added sub-pixel pointer deadzone; aligned running/active indicators along all 4 screen edges outside icon scale; and made disabling `dockMagnification` genuinely disable hover zoom and lift.
- **Delegate Lifetime & `syncIconGeometry` Errors:** Replaced anonymous `Qt.callLater` closures in `DockItem` and `AnchoredPopup` with `_destroyed`-guarded named QML methods, bailed early when icon geometry publishing is unavailable, deduplicated `NativeTaskGeometryHost` `modelUpdated` emissions on unrelated `dataChanged` events, and passed null delegate + empty rect on geometry clear.
- **Popup Ownership & Subprocess Hygiene:** Preserved `import Quickshell` in `PopupService.qml`, gated `AnchoredPopup`'s 200ms `activeWinPollTimer` off when passive or when `WindowService.bridgeActiveEvents` is live, and closed active QS-KDE popups before opening native DBusMenu tray menus in `TrayModule.qml`.
- **Topbar Visibility & Work Area Guards:** Gated `Bar.qml`'s `exclusiveZone` and `BackgroundEffect.blurRegion` on `barWindow.visible`, keeping floating margins click-through via `mask: Region { item: barSurface }` and preserving user `barReserveSpace` choice across all 4 edges.

### REMOVED
- Removed `WindowService.refreshActiveWindow()` from `DockItem.onEntered` so sweeping the pointer across dock icons triggers zero `kdotool` subprocess spawns.
- Removed the redundant outer box around Control Center's `SessionRow` and the heavy boxed inner frame around Launcher's app grid.

---

## 2. Protocol & Optional Effect Findings

| Area | Verified Finding on Installed Stack (`KWin 6.8.4`, `Quickshell 0.3.2`) |
| :--- | :--- |
| **`PopupWindow.grabFocus`** | Quickshell 0.3.2 docs note `grabFocus` changes only take effect after hiding/reshowing. Hover previews therefore use a separate `hoverPreviewLoader` (`passive: true`, `grabFocus: false`) distinct from interactive `chooserLoader` (`grabFocus: true`). |
| **Minimize Icon Geometry (`Toplevel.setRectangle` vs `TasksModel`)** | Binary inspection of `/usr/bin/quickshell` and `/usr/lib/libkwin.so` confirms Quickshell `ToplevelManager` binds `zwlr_foreign_toplevel_manager_v1`, whereas KWin 6.8.4 exposes `org_kde_plasma_window_management` (not `zwlr_foreign_toplevel_manager_v1`). Both paths are cleanly supported: `NativeTaskGeometryHost` (`org.kde.taskmanager` `TasksModel::requestPublishDelegateGeometry`) handles KWin Wayland when `/usr/share/applications/org.quickshell.desktop` authorizes `org_kde_plasma_window_management` (otherwise a zero-cost no-op), and `Toplevel.setRectangle` activates automatically if a compositor provides `zwlr_foreign_toplevel_manager_v1`. |
| **Optional KWin Glass Effect (`4v3ngR/kwin-effects-glass`)** | **License:** GPL-3.0-or-later (fork of KDE Plasma 6 blur effect adding force-blur, rounded corners, and refraction). **Dependencies:** KWin 6.x dev headers, Qt 6, KF6, `libepoxy`, CMake, ECM. **Compatibility:** Upstream tracks KWin 6.8 (e.g. `20261016-6.8.0-support`, AUR `kwin-effects-glass-git`), though KWin internal paint hooks can shift across minor Plasma updates. **Policy:** Strictly **OPTIONAL** — not installed, not enabled, and not required; QS-KDE's default appearance relies only on supported `BackgroundEffect.blurRegion` + QML translucent glass styling. |

---

## 3. Validation Results & Runtime Limitations

All checks ran in **safe-by-default mode** (no runtime opt-in env vars, no live host D-Bus probes, no compositor restarts, no GUI screenshots generated):

| Check | Result | Details |
| :--- | :--- | :--- |
| `python3 -m unittest discover -s tests` | **PASS (`0`)** | **711 tests** in 49.84s — **663 passed, 48 opt-in skipped, 0 failed** |
| `python3 -m unittest tests.test_dock_window_filter` (real worktree git diff) | **PASS (`0`)** | **27 / 27 passed** (`DockItem` input-handler invariant verified) |
| `python3 -m unittest discover -s tools/rush/tests` | **PASS (`0`)** | **42 / 42 passed** |
| `/usr/lib/qt6/bin/qmllint -I /usr/lib/qt6/qml -I .` (all runtime QML) | **PASS (`0`)** | **69 / 69 files exited `0`** |
| `qmllint` (Qt5 compatibility check, all runtime QML) | **PASS (`0`)** | **69 / 69 files exited `0`** |

**Remaining Runtime Limitations:**
- Live visual appearance, smooth pointer feel on physical hardware, and live PipeWire frame capture require interactive verification on the maintainer's KDE Plasma 6.8 Wayland desktop (no screenshots were captured or fabricated in this sandboxed pass).
- Native KWin minimize-to-dock animation requires KWin Wayland interface authorization (`X-KDE-Wayland-Interfaces=org_kde_plasma_window_management` on the installed desktop entry); without it, KWin uses its default corner animation cleanly with zero errors.
- Host `quickshell 0.3.2-1` (built against Qt 6.12.0) vs host Qt `6.12.1` remains a host-package rebuild item outside this repo.

---

## 4. Controlled Pilot Launch Command (`fish`)

Uses `QS_KDE_CONFIG_DIR` for isolated shell settings while leaving `XDG_CONFIG_HOME` untouched so launched KDE/Qt applications keep full native user theming:

```fish
env QS_KDE_CONFIG_DIR=/tmp/qs-kde-ab01-pilot quickshell -p /home/sena/Projects/quickshell-kde-ab-01/shell.qml --no-duplicate
```

---

## 5. Manual Acceptance Checklist

- [ ] **Dock Magnification:** Sweep steadily and rapidly across icons; verify silky frame-consistent zoom, smooth background expansion with zero flicker or clipping, edge-aligned running indicators, and zero hover zoom when Magnification is disabled in Settings.
- [ ] **Hover Window Previews & Self-Exclusion:** Hover single-window and multi-window running apps to see previews without stealing keyboard focus; move pointer from icon into preview and select/close a window; leave both surfaces and verify clean dismissal; confirm no `quickshell` icon appears in the dock while Settings/Launcher are open.
- [ ] **Popups & Tray:** Click outside and press `Escape` on Dock menus, Chooser, Control Center, Audio/Brightness/Media/Power popups, and Tray overflow; confirm clicking the same trigger toggles cleanly and tray right-click menus close any open shell popup.
- [ ] **Topbar & Work Area:** Verify floating bar translucency, click-through margins, and switching **Reserve Screen Space** between Floating Overlay and Reserved Work Area across horizontal and vertical edges.
- [ ] **Visual Overhaul:** Open Settings and switch between **Aether Glass**, **Aether Light**, **Breeze Dark**, and **Breeze Light**; inspect Topbar, Dock, Control Center, Launcher (including arrow keys + Enter), and Settings over light and dark wallpapers.
- [ ] **Clean Logs:** Confirm no `syncIconGeometry` / invalid-context warnings, no duplicate Plasma/QS-KDE OSDs, and no repeated `kdotool` activation spam when scrolling single-window dock icons or hovering icons.
