# QS-KDE ab.0.1 — Settings Experience Overhaul Report

- **Branch:** `integration/ab-01`
- **Starting HEAD:** `d837f1d`
- **Implementation Commits (`d837f1d..14cbf31`):**
  - `dcb4c48` — `feat(settings): add navigation/search schema and reusable settings UI controls`
  - `ae30b8b` — `feat(settings): add modular Personalization pages (Appearance, Layout, Top Bar, Dock, Control Center)`
  - `3493a8c` — `feat(settings): add Desktop/System pages and bounded sidebar SettingsWindow shell`
  - `14cbf31` — `test(settings): add Settings experience regressions and align static wiring checks with modular pages`

---

## 1. Visual & Information Architecture Decisions

- **Bounded Desktop Window (`SettingsWindow.qml`):** Replaced the 3,064-line fullscreen-scrim modal (`anchors: top/bottom/left/right: true` + `Theme.glassBackdrop`) with a genuinely bounded 0-anchor centered `PanelWindow` targeting `1000 × 720` logical pixels (`SettingsNav.windowBounds` caps strictly to screen bounds on smaller displays, never exceeding `screenWidth - 48` × `screenHeight - 80`, with adaptive sidebar width). `mask: Region { item: mainContainer }` removes any invisible input blocker so users can observe and interact with the Top Bar, Dock, Control Center, and desktop while adjusting settings. Preserves `WlrLayer.Top`, `quickshell:settings`, `WlrKeyboardFocus.OnDemand`, invoking screen ownership, explicit Close button, `Escape`, and `BackgroundEffect.blurRegion`.
- **Canonical 3-Group, 8-Page Navigation (`SettingsNavigation.js`):**
  - **PERSONALIZATION:** `Appearance`, `Desktop Layout`, `Top Bar`, `Dock` (4 subpages: `Appearance`, `Behavior`, `Window Previews`, `Stacks`), `Control Center`.
  - **DESKTOP:** `Displays`, `System Tray`.
  - **SYSTEM:** `System`.
  - Every editable setting lives in exactly **one** canonical page; duplicate Bar/Dock/Control Center quick controls were removed from Appearance and replaced by lightweight cross-navigation links.
- **Reusable Presentation Primitives:** Introduced compact accessible `SettingsSwitch`, `SettingsSection` (with subtle search-target highlight), `SettingsRow`, `SettingsSliderRow` (preserving declarative `Slider` bindings and truthfully flagging backend-valid out-of-range saved values with a `Custom` badge without ever mutating config on open/navigate), and `SettingsSegmentedControl`. One `ScrollView` (`settingsScroll`) owns page scrolling with zero nested scrollers.
- **Synonym-Aware Search (`SettingsNavigation.js`, `SettingsWindow.qml`):** Searches across canonical setting titles, descriptions, page/subpage labels, and everyday synonyms (`transparency`, `blur`, `brightness osd`, `monitor`, `magnification`, `live preview`, `folder stack`, etc.) with keyboard Up/Down/Enter/Escape navigation. Selecting a match navigates to the canonical page/subpage and highlights the target section; search and navigation state are session-only and never write config.
- **Zero Backend / Desktop Service Churn:** No changes were made to `ConfigService`, `ThemeService`, `LayoutPresets.js`, `MonitorProfiles.js`, `Bar`, `Dock`, `ControlCenter`, `Launcher`, or system services.

---

## 2. Complete Before/After Control & Action Inventory (45/45 Preserved)

| # | Control / Action | Previous Location | New Canonical Page / Subpage | Authoritative API |
|---|---|---|---|---|
| 1 | Theme selection (`availableThemes`, 7 built-in themes + swatches + applied/loading/error state) | Appearance -> Appearance & Themes | **Appearance** -> Theme | `ThemeService.saveThemeSelection`, `appliedThemeId`, `themeLoadInFlight`, `lastThemeError` |
| 2 | KWin Background Blur toggle | Appearance -> Appearance & Themes | **Appearance** -> Visual Effects & Motion | `ConfigService.setBlurEnabled` |
| 3 | Reduced Motion toggle | System -> Desktop Notifications | **Appearance** -> Visual Effects & Motion | `ConfigService.setReducedMotion` |
| 4 | Layout Presets (`Everyday`, `Classic`, `Minimal`) with visual previews, active badge, exact diff preview, Cancel, explicit Apply Preset | Appearance -> Layout Presets | **Desktop Layout** -> Layout Presets | `ConfigService.layoutPresetList`, `layoutPresetMatches`, `getLayoutPresetDiff`, `applyLayoutPreset` |
| 5 | Enable Top Bar | Top Bar -> Panel Bar | **Top Bar** -> General | `ConfigService.setBarEnabled` |
| 6 | Bar Height (`24..64 px`) *(deduplicated)* | Appearance + Top Bar | **Top Bar** -> Appearance | `ConfigService.setBarHeight` |
| 7 | Bar Opacity (`20..100%`) *(deduplicated)* | Appearance + Top Bar | **Top Bar** -> Appearance | `ConfigService.setBarOpacity` |
| 8 | Bar Surface Mode (`Floating` / `Attached`) | Top Bar -> Panel Bar | **Top Bar** -> Appearance | `ConfigService.setBarFloating` |
| 9 | Bar Floating Edge Offset (`0..32 px`) *(deduplicated)* | Appearance + Top Bar | **Top Bar** -> Appearance | `ConfigService.setBarEdgeOffset` |
| 10 | Reset Bar Appearance *(deduplicated)* | Appearance + Top Bar | **Top Bar** -> Appearance | `ConfigService.resetBarAppearance` |
| 11 | Bar Edge Placement (`Top`/`Bottom`/`Left`/`Right`) | Top Bar -> Panel Bar | **Top Bar** -> Placement | `ConfigService.setBarEdge` |
| 12 | Bar Work Area Policy (`Reserve Space` / `Overlay`) | Top Bar -> Panel Bar | **Top Bar** -> Placement | `ConfigService.setBarReserveSpace` |
| 13 | Top Bar live visual preview + link to Displays | *(new contextual preview)* | **Top Bar** | Live `ConfigService.bar*` bindings |
| 14 | Enable Dock | Dock -> Application Dock | **Dock › Appearance** -> General | `ConfigService.setDockEnabled` |
| 15 | Dock Icon Size (`28..72 px`) *(deduplicated)* | Appearance + Dock | **Dock › Appearance** -> Appearance | `ConfigService.setDockIconSize` |
| 16 | Dock Opacity (`20..100%`) *(deduplicated)* | Appearance + Dock | **Dock › Appearance** -> Appearance | `ConfigService.setDockOpacity` |
| 17 | Dock Surface Mode (`Floating` / `Attached`) | Dock -> Application Dock | **Dock › Appearance** -> Appearance | `ConfigService.setDockFloating` |
| 18 | Dock Floating Edge Offset (`0..32 px`) *(deduplicated)* | Appearance + Dock | **Dock › Appearance** -> Appearance | `ConfigService.setDockEdgeOffset` |
| 19 | Reset Dock Appearance *(deduplicated)* | Appearance + Dock | **Dock › Appearance** -> Appearance | `ConfigService.resetDockAppearance` |
| 20 | Dock Screen Edge (`Bottom`/`Top`/`Left`/`Right`) | Dock -> Application Dock | **Dock › Appearance** -> Placement | `ConfigService.setDockEdge` |
| 21 | Dock Reserve Screen Space (Struts) | Dock -> Application Dock | **Dock › Appearance** -> Placement | `ConfigService.setDockReserveSpace` |
| 22 | Auto-hide Dock on Inactivity | Dock -> Application Dock | **Dock › Behavior** -> Auto-Hide & Intellihide | `ConfigService.setDockAutoHide` |
| 23 | Intellihide (independent flag; overrides Auto-hide) | Dock -> Application Dock | **Dock › Behavior** -> Auto-Hide & Intellihide | `ConfigService.setDockIntellihide` |
| 24 | Magnify Dock Icons toggle | Dock -> Application Dock | **Dock › Behavior** -> Pointer Magnification | `ConfigService.setDockMagnification` |
| 25 | Magnification Strength (`1.10..2.50x`) | Dock -> Application Dock | **Dock › Behavior** -> Pointer Magnification | `ConfigService.setDockMagnifyMaxScale` |
| 26 | Magnification Radius (`24..240 px`) | Dock -> Application Dock | **Dock › Behavior** -> Pointer Magnification | `ConfigService.setDockMagnifyRadius` |
| 27 | Meta+1..9 Pinned Shortcuts | Dock -> Application Dock | **Dock › Behavior** -> Shortcuts & Filtering | `ConfigService.setDockMetaShortcuts` |
| 28 | Dock Window Filter (`all`/`desktop`/`monitor`/`desktop-and-monitor`) | Dock -> Application Dock | **Dock › Behavior** -> Shortcuts & Filtering | `ConfigService.setDockWindowFilter` |
| 29 | Live Window Previews toggle | Dock -> Application Dock | **Dock › Window Previews** | `ConfigService.setDockLivePreviews` |
| 30 | Live Preview Capability Status (lazy zero-stream probe) | Dock -> Application Dock | **Dock › Window Previews** | `LivePreviewPolicy.evaluateCapability` / `describeCapability` |
| 31 | Max Concurrent Preview Streams (`1..12`) + >8 GPU warning | Dock -> Application Dock | **Dock › Window Previews** | `ConfigService.setDockLivePreviewMaxStreams` |
| 32 | Reset Preview Defaults | Dock -> Application Dock | **Dock › Window Previews** | `ConfigService.resetDockLivePreviewDefaults` |
| 33 | Dock Stacks (create folder/app stack, list, expand/collapse, app search/add/remove, folder path edit/save, remove, feedback) | Dock -> Dock Stacks | **Dock › Stacks** | `addDockStack`, `removeDockStack`, `addAppToDockStack`, `removeAppFromDockStack`, `setDockStackPath` |
| 34 | Control Center Scale (`80..130%`) | Appearance -> Quick Controls | **Control Center** | `ConfigService.setControlCenterScale` |
| 35 | Control Center Opacity (`20..100%`) | Appearance -> Quick Controls | **Control Center** | `ConfigService.setControlCenterOpacity` |
| 36 | Control Center Live Visual Preview | Appearance -> Quick Controls | **Control Center** | Live `ConfigService.controlCenter*` bindings |
| 37 | Reset Control Center | Appearance -> Quick Controls | **Control Center** | `ConfigService.resetControlCenterAppearance` |
| 38 | Bar Output Displays (`All Displays` + connected outputs) | Top Bar -> Panel Bar | **Displays** -> Shell Output Assignment | `ConfigService.setBarMonitors`, `toggleBarMonitor` |
| 39 | Dock Output Displays (`All Displays` + connected outputs) | Dock -> Application Dock | **Displays** -> Shell Output Assignment | `ConfigService.setDockMonitors`, `toggleDockMonitor` |
| 40 | Per-Monitor Dock Profiles (edge, floating, iconSize, edgeOffset, autoHide, intellihide, Inherited/Override badges, per-field Default, Reset All, disconnected profile preservation) | Dock -> Per-Monitor Dock Profiles | **Displays** -> Per-Monitor Dock Profiles | `getDockMonitorProfile`, `effectiveDockProfile`, `setDockMonitorProfileKey`, `clearDockMonitorProfileKey`, `clearDockMonitorProfile` |
| 41 | System Tray per-item visibility (`Auto`, `Always Visible`, `Hidden`) for connected + saved disconnected items | Top Bar -> System Tray Visibility | **System Tray** | `getTrayItemId`, `isLegacyTrayKeyCovered`, `getTrayItemPolicy`, `setTrayItemPolicy` |
| 42 | Desktop Notification Server preference | System -> Desktop Notifications | **System** -> Standalone Integration | `ConfigService.setNotificationsEnabled` |
| 43 | Standalone Brightness OSD preference | System -> Desktop Notifications | **System** -> Standalone Integration | `ConfigService.setOsdEnabled` |
| 44 | Compositor & Session telemetry (KWin/Wayland, running windows, monitors, active output) | System -> Compositor & Session | **System** -> Compositor & Session | `KWinService`, `WindowService` |
| 45 | KDE System Settings & Display Settings secondary actions | System -> Compositor & Session | **System** -> Advanced KDE Settings (+ link in **Displays**) | `KWinService.openKdeSettings()` / `("kcm_kscreen")` |

---

## 3. Files Changed (`d837f1d..HEAD`)

- **Added (16):** `modules/settings/SettingsNavigation.js`, `modules/settings/SettingsSwitch.qml`, `modules/settings/SettingsSection.qml`, `modules/settings/SettingsRow.qml`, `modules/settings/SettingsSliderRow.qml`, `modules/settings/SettingsSegmentedControl.qml`, `modules/settings/AppearancePage.qml`, `modules/settings/DesktopLayoutPage.qml`, `modules/settings/TopBarPage.qml`, `modules/settings/DockPage.qml`, `modules/settings/ControlCenterPage.qml`, `modules/settings/DisplaysPage.qml`, `modules/settings/SystemTrayPage.qml`, `modules/settings/SystemPage.qml`, `tests/test_settings_experience.py`, `docs/development/AB01_SETTINGS_EXPERIENCE_REPORT.md`.
- **Modified (15):** `modules/settings/SettingsWindow.qml`, `modules/settings/qmldir`, `tests/test_ab01_ux_overhaul.py`, `tests/test_dock_live_preview.py`, `tests/test_dock_magnification.py`, `tests/test_dock_meta_shortcuts.py`, `tests/test_dock_monitor_profiles.py`, `tests/test_dock_opacity.py`, `tests/test_dock_stacks.py`, `tests/test_dock_window_filter.py`, `tests/test_final_customization.py`, `tests/test_layout_presets.py`, `tests/test_native_quick_interactions.py`, `tests/test_osd_policy.py`, `tests/test_visual_modernization.py`.

---

## 4. Validation Evidence (Safe-by-Default per `AGENTS.md`)

- **Focused Settings Experience suite:** `python3 -m unittest tests.test_settings_experience -v` -> **Ran 7 tests — OK**
- **Full safe-by-default test discovery:** `python3 -m unittest discover -s tests` -> **Ran 747 tests in 50.021s — OK (`skipped=48` opt-in offscreen/Wayland/live tests)**
- **Dock filter regression:** `python3 -m unittest tests.test_dock_window_filter` -> **Ran 27 tests — OK**
- **Control Center module suite:** `python3 -m unittest modules/controlcenter/test_controlcenter.py` -> **Ran 9 tests — OK (`skipped=1` opt-in test)**
- **Rush tools tests:** `python3 -m unittest discover -s tools/rush/tests` -> **Ran 42 tests — OK**
- **Qt6 `qmllint` (all 88 QML files):** `/usr/lib/qt6/bin/qmllint -I /usr/lib/qt6/qml -I . shell.qml components/*.qml modules/*/*.qml services/*/*.qml` -> **Exit 0**
- **Qt5 `qmllint` (all 88 QML files, zero warnings on `modules/settings/*.qml`):** `/usr/bin/qmllint shell.qml components/*.qml modules/*/*.qml services/*/*.qml` -> **Exit 0**
- **Whitespace / patch hygiene:** `git diff --check` -> **Exit 0**

---

## 5. Remaining Live-Runtime Limitations & Manual Pilot Checklist

Live KWin Wayland compositor rendering and interactive visual inspection were not executed automatically in this session per `AGENTS.md` and require maintainer verification:

- [ ] Settings opens as a comfortably sized (~`1000 × 720`, monitor-bounded) glass window on the invoking display without a fullscreen input-blocking scrim; the Bar, Dock, and desktop remain visible and usable alongside Settings.
- [ ] Left sidebar displays `PERSONALIZATION` (Appearance, Desktop Layout, Top Bar, Dock, Control Center), `DESKTOP` (Displays, System Tray), and `SYSTEM` (System); Escape closes Settings (or clears active search text first).
- [ ] Search routes synonyms (`transparency`, `blur`, `brightness osd`, `monitor`, `magnification`, `live preview`, `folder stack`) to the exact canonical page/subpage and highlights the section without modifying config.
- [ ] Theme selection reflects actual applied theme; Desktop Layout previews diffs before explicit Apply; Top Bar, Dock (4 subpages), Control Center, Displays (outputs + per-monitor profiles), System Tray, and System controls all apply live and persist across restarts.

---

## 6. Post-Pilot Final Fix (Follow-Up from `be1b606`, Maintainer Acceptance 7/7)

Following the maintainer's physical desktop pilot (7/7 acceptance of the Settings Experience Overhaul), two concrete targeted regressions were diagnosed and fixed without redesigning Settings or rewriting the configuration backend:

1. **Displays Page — Shell Output Assignment Hitbox Collapse & Ambiguous Multi-Selection (`DisplaysPage.qml`, `SettingsNavigation.js`, `ConfigService.qml`):**
   - **Root Cause 1 (Collapsed Hitbox):** Individual monitor chips (`bScrBtn`, `dScrBtn`) inside `Flow` bound `implicitWidth: Math.min(260, label.implicitWidth + 24)` while their child `Text` bound `width: parent.width - 16` with `elide: Text.ElideRight`. Because elided `Text.implicitWidth` caps to `Text.width`, this created a circular layout feedback loop that collapsed the clickable `Rectangle` / `MouseArea` on `eDP-1` and `HDMI-A-1` buttons.
   - **Root Cause 2 (Confusing `All Displays` Toggle Semantics):** Individual buttons previously highlighted only when `barMonitors !== "all" && isAllowed`, making active monitors appear unselected under `"all"` and causing clicks to silently remove a monitor or unexpectedly flip the last monitor back to `"all"`.
   - **Fix:**
     - Replaced the `Flow` chips in `modules/settings/DisplaysPage.qml` with explicit full-width multi-selection monitor rows (`barMonitorRow`, `dockMonitorRow`) inside `ColumnLayout` with zero circular width bindings, a single full-row `MouseArea { anchors.fill: parent }`, keyboard accessibility (`Space`/`Return`/`Enter`), clear visual checked/toggle state for every included display (including when `"all"` is active), independent Bar and Dock summary badges, explicit `All Displays` buttons, and a `"Last Active"` indicator.
     - Added pure `summarizeMonitorSelection` / `toggleMonitorSelection` helpers in `modules/settings/SettingsNavigation.js` and refined `ConfigService.toggleBarMonitor` / `toggleDockMonitor` (`_computeToggledMonitors`) so excluding the last active connected display is a strict no-op (never creates an empty list hiding all surfaces and never unexpectedly flips excluded displays back on), while re-including all connected displays cleanly normalizes to `"all"`. Preserves full `bar_config.json` / `dock_config.json` (`"all"` vs `string[]`) persistence compatibility.
2. **Top Bar Navigation Icon Placeholder (`SettingsNavigation.js`, `AppearancePage.qml`, `SettingsWindow.qml`, `DesktopLayoutPage.qml`):**
   - **Root Cause:** `"view-top-bottom"` does not exist in `/usr/share/icons/breeze`, `breeze-dark`, or `hicolor`, causing Quickshell `IconImage` to paint a magenta/black missing-texture placeholder in the sidebar, search results, and Appearance shortcut.
   - **Fix:** Switched the Top Bar page and `"Top Bar Appearance"` shortcut to `"view-split-top-bottom"` (verified present at 16/22/24 px in both `breeze` and `breeze-dark`) and added `fallbackIcon: "preferences-desktop"` to Settings navigation, search, and preset icons.
3. **Validation (Safe-by-Default per `AGENTS.md`):**
   - `python3 -m unittest tests.test_settings_experience -v` -> **Ran 11 tests — OK** (added Node `vm` behavioral tests for `SettingsNavigation.js` and extracted `ConfigService.qml` monitor toggles, `DisplaysPage.qml` hitbox contract checks, and installed Breeze/Breeze-Dark icon verification).
   - `python3 -m unittest discover -s tests` -> **Ran 751 tests — OK (`skipped=48` opt-in runtime tiers)**.
   - `python3 -m unittest modules/controlcenter/test_controlcenter.py` -> **Ran 9 tests — OK (`skipped=1`)**.
   - `python3 -m unittest discover -s tools/rush/tests` -> **Ran 42 tests — OK**.
   - Qt6 and Qt5 `qmllint` on all 88 QML files -> **Exit 0** (0 warnings in `modules/settings/*.qml`).
   - `git diff --check` -> **Exit 0**.
4. **Focused Manual Pilot Check (Live Compositor):**
   - [ ] Top Bar sidebar entry and Appearance -> `Top Bar Appearance` shortcut render a crisp Breeze icon (no magenta/black square).
   - [ ] On **Displays**, clicking anywhere across the full width of `eDP-1` or `HDMI-A-1` rows independently toggles Top Bar or Dock on that monitor, clearly updates switch/badge state, prevents unchecking the sole active monitor (`Last Active`), restores all connected outputs via `All Displays`, and persists across restart.

---

## 7. Top Bar Zero-Monitor Support & Launcher Attached-Property Fix (Follow-Up from `a6f9424`, Maintainer Acceptance 4/4)

1. **Top Bar Zero-Monitor Selection via Explicit `"none"` (`ConfigService.qml`, `SettingsNavigation.js`, `DisplaysPage.qml`, `TopBarPage.qml`):**
   - **Backward-Compatible Representation:** Introduced the explicit `"none"` string token for `barMonitors` without altering the legacy empty-array (`[]` -> all screens) fallback:
     - `ConfigService.isScreenAllowed(screenObj, "none")` returns `false` on every monitor while `[]` continues to return `true`.
     - `ConfigService.setBarMonitors("none")` persists `"monitors": "none"` in `bar_config.json`; `barStore.onLoadedValue` reloads `"none"` verbatim across restarts without silently restoring the Top Bar on unselected displays or mutating the independent `barEnabled` toggle.
     - `ConfigService._computeToggledMonitors(currentFilter, screenName, allowZero)` enables zero-monitor toggling for Top Bar (`toggleBarMonitor` passes `allowZero = true`) while preserving Dock's last-monitor guard (`toggleDockMonitor` passes `allowZero = false`, and both `setDockMonitors("none")` and `dockStore` normalize `"none"` back to `"all"` so Dock and its Settings button stay reachable).
   - **UI (`DisplaysPage.qml`, `TopBarPage.qml`, `SettingsNavigation.js`):**
     - Removed the `Last Active` guard from Top Bar monitor rows only (`barMonitorRow`), added a `"None Selected (0/N)"` badge and clear explanatory caption when zero displays are selected, kept `All Displays` and individual monitor re-selection working cleanly from `"none"`, and updated `TopBarPage.qml` to display `"Hidden on all displays (no outputs selected)."` when `barMonitors === "none"`.
     - Preserved Dock's `Last Active` guard, per-monitor Dock profiles, and Layout Preset semantics unchanged.
2. **Launcher Startup Warning (`modules/launcher/LauncherWindow.qml`):**
   - **Root Cause:** `Window.onActiveChanged:` / `Window.active` was attached directly to `PanelWindow { id: launcherWin }` (line 18:5), which does not derive from `Item`, causing Qt to log `LauncherWindow.qml[18:5]: Window.window only supports types derived from Item`.
   - **Fix:** Moved `Window.onActiveChanged:` onto the `Item`-derived `Surface { id: mainContainer }` inside `launcherWin` (matching `Dock.qml`), eliminating the invalid attached-property warning while preserving launcher focus handling and outside-click dismissal.
3. **Validation (Safe-by-Default per `AGENTS.md`):**
   - `python3 -m unittest tests.test_settings_experience tests.test_native_quick_interactions -v` -> **Ran 24 tests — OK**.
   - `python3 -m unittest discover -s tests` -> **Ran 751 tests — OK (`skipped=48` opt-in runtime tiers)**.
   - `python3 -m unittest modules/controlcenter/test_controlcenter.py` -> **Ran 9 tests — OK (`skipped=1`)**.
   - `python3 -m unittest discover -s tools/rush/tests` -> **Ran 42 tests — OK**.
   - Qt6 and Qt5 `qmllint` on all 88 QML files -> **Exit 0** (0 warnings in `modules/settings/*.qml`).
   - `git diff --check` -> **Exit 0**.
4. **Focused Manual Pilot Check (Live Compositor):**
   - [ ] Uncheck both `eDP-1` and `HDMI-A-1` under **Top Bar Output Displays** -> Top Bar hides on both displays, badge shows `None Selected (0/2)`, `Enable Top Bar` remains unchanged, and Dock keeps its `Last Active` guard (Settings remains reachable via Dock).
   - [ ] Restart QS-KDE -> Top Bar remains hidden (`"monitors": "none"` in `bar_config.json`), never silently reappearing on unselected displays.
   - [ ] Re-select one display (e.g., `HDMI-A-1`) -> Top Bar appears only on that display; click `All Displays` -> Top Bar returns on both displays.
   - [ ] Startup log no longer emits `LauncherWindow.qml[18:5]: Window.window only supports types derived from Item`, and Launcher still focuses search on open and dismisses on outside click or Escape.
