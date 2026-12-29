import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "../../services"
import "../../components"
import "../../services/core/ScreenGuard.js" as ScreenGuard
import "../../services/kwin/Intellihide.js" as Intellihide
import "Magnification.js" as Magnification
import "."

Variants {
    id: root

    model: Quickshell.screens

    PanelWindow {
        id: dockWindow
        required property var modelData

        screen: modelData
        color: "transparent"
        readonly property bool hasValidScreen: ScreenGuard.isLiveScreen(modelData, Quickshell.screens)
        readonly property string screenName: dockWindow.hasValidScreen ? ScreenGuard.safeScreenName(modelData, Quickshell.screens) : ""
        readonly property var screenRect: dockWindow.hasValidScreen ? ScreenGuard.safeScreenRect(modelData, Quickshell.screens) : null
        readonly property string ipcTarget: ScreenGuard.dockIpcTarget(modelData, Quickshell.screens)
        readonly property string _inactiveIpcTarget: ScreenGuard.nextInactiveTarget()
        visible: ConfigService.dockEnabled && dockWindow.hasValidScreen && ConfigService.isScreenAllowed(modelData, ConfigService.dockMonitors)

        // DOCK-012: effective per-monitor profile for THIS output (overrides
        // merged over the global defaults; see MonitorProfiles.js). The
        // Variants model re-evaluates on hotplug, so a newly connected
        // output resolves its profile without a restart.
        readonly property var monitorProfile: ConfigService.effectiveDockProfile(dockWindow.screenName)
        readonly property string edge: monitorProfile.edge
        readonly property bool isVertical: edge === "left" || edge === "right"
        readonly property bool isFloating: monitorProfile.floating
        readonly property int offset: isFloating ? monitorProfile.edgeOffset : 0
        // autoHide = hide-capable (legacy auto-hide OR intellihide). Intellihide wins when both set.
        readonly property bool intellihide: monitorProfile.intellihide
        readonly property bool autoHide: monitorProfile.autoHide || monitorProfile.intellihide
        readonly property int iconSize: monitorProfile.iconSize
        // Revealed footprint: uses implicit surface size, never the animated Translate.
        readonly property var footprint: Intellihide.dockFootprint(
            dockWindow.screenRect,
            edge, dockSurface.implicitWidth, dockSurface.implicitHeight, offset)
        readonly property bool intellihideObstructed: {
            if (!intellihide) return false;
            void(WindowService.windowStateRevision);
            const sts = WindowService.windowStates || {};
            const arr = [];
            for (const k in sts) arr.push(sts[k]);
            return Intellihide.isObstructed(footprint, arr, KWinService.currentDesktopId);
        }
        property bool hoverRevealed: false
        property var activePopupItem: null
        readonly property bool hasActivePopup: activePopupItem !== null
        property var activeHoverPreviewItem: null
        readonly property bool hasActiveHoverPreview: activeHoverPreviewItem !== null
        readonly property bool isSurfaceHovered: dockHoverHandler.hovered
        property var activeDragItem: null
        readonly property bool isDragging: activeDragItem !== null

        // Optional native KWin minimize/restore icon geometry publisher.
        // Uses one shared TasksModel per Dock PanelWindow; silently stays
        // inactive when org.kde.taskmanager is missing or KWin withholds
        // org_kde_plasma_window_management from an unprivileged client.
        // When a compositor exposes zwlr_foreign_toplevel_manager_v1 (not
        // exposed by KWin 6.8.4), also supports Quickshell Toplevel.setRectangle.
        property int iconGeometryEpoch: 0
        readonly property bool nativeIconGeometryAvailable: taskGeometryLoader.item !== null
            && taskGeometryLoader.item.available === true
        readonly property bool toplevelGeometryAvailable: ToplevelManager.toplevels !== null
            && ToplevelManager.toplevels.values !== undefined
            && ToplevelManager.toplevels.values.length > 0
        readonly property bool anyIconGeometryAvailable: dockWindow.nativeIconGeometryAvailable
            || dockWindow.toplevelGeometryAvailable

        function bumpIconGeometryEpoch() {
            dockWindow.iconGeometryEpoch += 1;
        }

        function _matchingToplevels(appId, appWindows) {
            if (!dockWindow.toplevelGeometryAvailable) return [];
            const vals = ToplevelManager.toplevels.values || [];
            if (vals.length === 0) return [];
            const appKey = String(appId || "").toLowerCase().replace(/\.desktop$/, "");
            const titles = {};
            if (appWindows && appWindows.length) {
                for (let i = 0; i < appWindows.length; i++) {
                    const t = appWindows[i] && appWindows[i].title ? String(appWindows[i].title) : "";
                    if (t) titles[t] = true;
                }
            }
            const out = [];
            for (let j = 0; j < vals.length; j++) {
                const tl = vals[j];
                if (!tl) continue;
                const tlApp = String(tl.appId || "").toLowerCase().replace(/\.desktop$/, "");
                if ((appKey && tlApp === appKey) || (tl.title && titles[tl.title])) {
                    out.push(tl);
                }
            }
            return out;
        }

        function publishIconGeometry(uuids, globalRect, delegateItem, localRect, appId, appWindows) {
            let published = 0;
            if (dockWindow.nativeIconGeometryAvailable && taskGeometryLoader.item) {
                published += taskGeometryLoader.item.publishForUuids(uuids, globalRect, delegateItem);
            }
            if (published === 0 && dockWindow.toplevelGeometryAvailable && localRect) {
                const tls = dockWindow._matchingToplevels(appId, appWindows);
                for (let i = 0; i < tls.length; i++) {
                    if (typeof tls[i].setRectangle === "function") {
                        tls[i].setRectangle(dockWindow, localRect);
                        published += 1;
                    }
                }
            }
            return published;
        }

        function clearIconGeometry(uuids, delegateItem, appId, appWindows) {
            let cleared = 0;
            if (dockWindow.nativeIconGeometryAvailable && taskGeometryLoader.item) {
                cleared += taskGeometryLoader.item.clearForUuids(uuids, delegateItem);
            }
            if (dockWindow.toplevelGeometryAvailable) {
                const tls = dockWindow._matchingToplevels(appId, appWindows);
                for (let i = 0; i < tls.length; i++) {
                    if (typeof tls[i].unsetRectangle === "function") {
                        tls[i].unsetRectangle();
                        cleared += 1;
                    }
                }
            }
            return cleared;
        }

        Loader {
            id: taskGeometryLoader
            active: KWinService.isKWin && dockWindow.visible
            source: "NativeTaskGeometryHost.qml"
            onLoaded: dockWindow.bumpIconGeometryEpoch()
        }

        Connections {
            target: taskGeometryLoader.item
            ignoreUnknownSignals: true
            function onModelUpdated() {
                dockWindow.bumpIconGeometryEpoch();
            }
        }

        // DOCK-004 pointer-driven magnification (parabolic zoom + neighbor
        // displacement). Pure math lives in Magnification.js; this controller
        // only measures rest geometry, resolves, and assigns imperatively.
        // Driven exclusively by the surface HoverHandler's point updates -
        // no timers, no polling.
        // PanelWindow pre-allocates static transparent headroom
        // (`magnifyAxisHeadroom` / `magnifyLiftHeadroom`) so continuous pointer
        // sweeps NEVER resize the Wayland layer surface (eliminating compositor
        // configure/realloc jitter and coordinate feedback loops), while
        // `magnifiedGrowth` smoothly animates dockSurface inside that envelope
        // phase-locked with item SmoothedAnimations.
        property real magnifiedGrowth: 0
        readonly property bool isMagnifying: dockWindow.magnifiedGrowth > 0.5
        onIsMagnifyingChanged: {
            if (!isMagnifying) dockWindow.bumpIconGeometryEpoch();
        }
        property var lastMagnifyPoint: null
        property real _lastMagnifyAxisPos: NaN

        Behavior on magnifiedGrowth {
            SmoothedAnimation {
                velocity: -1
                duration: Theme.motionDuration(110)
                reversingMode: SmoothedAnimation.Immediate
            }
        }

        readonly property int _magnifyEntryCount: (ApplicationService.dockEntries ? ApplicationService.dockEntries.length : 0)
            + (dockWindow.unpinnedRunningApps ? dockWindow.unpinnedRunningApps.length : 0)
        readonly property real magnifyAxisHeadroom: ConfigService.dockMagnification
            ? Math.min(
                Math.max(0, (dockWindow.screenRect ? (dockWindow.isVertical ? dockWindow.screenRect.height : dockWindow.screenRect.width) : 1920)
                    - (dockWindow.isVertical ? colLayout.implicitHeight : rowLayout.implicitWidth) - 48),
                Magnification.maxGrowth(dockWindow._magnifyEntryCount, dockWindow.iconSize + 8,
                    ConfigService.dockMagnifyRadius, ConfigService.dockMagnifyMaxScale, Theme.spacingSmall))
            : 0
        readonly property real magnifyLiftHeadroom: (ConfigService.dockMagnification && !Theme.reducedMotion)
            ? Math.ceil(Math.max(0, ConfigService.dockMagnifyMaxScale - 1.0) * dockWindow.iconSize * 1.1 + 12)
            : 0

        function magnificationEntries() {
            const layout = dockWindow.isVertical ? colLayout : rowLayout;
            const res = [];
            const kids = layout ? layout.children : [];
            for (let i = 0; i < kids.length; i++) {
                const c = kids[i];
                if (c && c.visible && c.magnifiedOffset !== undefined) res.push(c);
            }
            return res;
        }

        function resetMagnification() {
            dockWindow._lastMagnifyAxisPos = NaN;
            const entries = dockWindow.magnificationEntries();
            for (let i = 0; i < entries.length; i++) {
                const e = entries[i];
                e.magnifiedOffset = 0;
                if (e.magnifiedScale !== undefined) e.magnifiedScale = 1.0;
            }
            dockWindow.magnifiedGrowth = 0;
        }

        function updateMagnification(surfacePos) {
            dockWindow.lastMagnifyPoint = surfacePos || null;
            if (!ConfigService.dockMagnification || dockWindow.isDragging) {
                dockWindow.resetMagnification();
                return;
            }
            const entries = dockWindow.magnificationEntries();
            if (entries.length === 0) {
                dockWindow.magnifiedGrowth = 0;
                return;
            }
            const vert = dockWindow.isVertical;
            const pointer = surfacePos ? (vert ? surfacePos.y : surfacePos.x) : NaN;
            // Ignore sub-pixel micro-jitter from high-DPI pointer streams.
            if (isFinite(pointer) && isFinite(dockWindow._lastMagnifyAxisPos)
                    && Math.abs(pointer - dockWindow._lastMagnifyAxisPos) < 0.5) {
                return;
            }
            dockWindow._lastMagnifyAxisPos = pointer;
            const centers = [];
            const extents = [];
            const magnifiable = [];
            for (let i = 0; i < entries.length; i++) {
                const e = entries[i];
                const mapped = e.mapToItem(dockSurface, e.width / 2, e.height / 2);
                // mapToItem includes the applied (animated) displacement
                // transform; subtract it to measure the stable REST center.
                centers.push((vert ? mapped.y : mapped.x) - e.appliedMagnifiedOffset);
                extents.push(vert ? e.height : e.width);
                magnifiable.push(e.magnifiedScale !== undefined);
            }
            const res = Magnification.resolve(centers, extents, magnifiable, pointer,
                ConfigService.dockMagnifyRadius, ConfigService.dockMagnifyMaxScale, Theme.spacingSmall);
            for (let i = 0; i < entries.length; i++) {
                const e = entries[i];
                e.magnifiedOffset = res.offsets[i];
                if (e.magnifiedScale !== undefined) e.magnifiedScale = res.scales[i];
            }
            dockWindow.magnifiedGrowth = Math.max(0, res.growth);
        }

        // Keyboard accessibility (local to this Dock surface). The Dock never requests
        // keyboard focus by itself: keyboardNavActive is only set through the explicit
        // requestKeyboardFocus() entry point (IPC: `qs ipc call dock focus`).
        property bool keyboardNavActive: false
        property var focusedDockItem: null
        onFocusedDockItemChanged: {
            if (focusedDockItem) dockNav.lastItem = focusedDockItem;
        }
        onKeyboardNavActiveChanged: {
            if (!keyboardNavActive && autoHide && !hasActivePopup && !hasActiveHoverPreview && !isDragging && !dockAreaHover.hovered && !dockHoverHandler.hovered && !edgeTriggerHover.hovered) {
                hideTimer.restart();
            }
        }

        function getFocusableDockItems() { return dockNav.items(); }
        function moveDockFocus(from, step) { return dockNav.move(from, step); }
        function focusDockBoundary(last) { return dockNav.boundary(last); }

        // Tab / Shift+Tab: walk the Dock; leaving either end hands focus back (no trap).
        function tabDockFocus(from, step) {
            if (dockNav.tabStep(from, step)) return true;
            dockWindow.releaseKeyboardFocus();
            return false;
        }

        function requestKeyboardFocus() {
            if (!dockWindow.visible) return false;
            dockWindow.keyboardNavActive = true;
            return dockNav.focusInitial();
        }

        function releaseKeyboardFocus() {
            if (dockWindow.focusedDockItem) {
                dockWindow.focusedDockItem.focus = false;
            }
            dockWindow.focusedDockItem = null;
            dockWindow.activePopupItem = null;
            dockWindow.keyboardNavActive = false;
        }

        DockKeyboardNav {
            id: dockNav
            layout: dockWindow.isVertical ? colLayout : rowLayout
        }

        IpcHandler {
            // First live screen: `dock`; additional live screens: `dock-<screen name>`.
            // Disabled immediately when this delegate's screen leaves `Quickshell.screens`
            // (e.g. Wayland compositor reconnect) so stale/placeholder delegates never
            // collide on `dock` / `dock-<name>` or register `dock-{ NULL SCREEN }`.
            enabled: dockWindow.hasValidScreen && dockWindow.ipcTarget.length > 0
            target: dockWindow.ipcTarget.length > 0 ? dockWindow.ipcTarget : dockWindow._inactiveIpcTarget
            function focus(): bool { return dockWindow.requestKeyboardFocus(); }
            function release(): bool { dockWindow.releaseKeyboardFocus(); return true; }
        }
        onHasActivePopupChanged: {
            if (hasActivePopup) {
                dockWindow.activeHoverPreviewItem = null;
            } else if (!hasActiveHoverPreview && !isDragging && !dockAreaHover.hovered && !dockHoverHandler.hovered && !edgeTriggerHover.hovered && autoHide) {
                hideTimer.restart();
            }
        }
        onHasActiveHoverPreviewChanged: {
            if (hasActiveHoverPreview) {
                hideTimer.stop();
            } else if (!hasActivePopup && !isDragging && !dockAreaHover.hovered && !dockHoverHandler.hovered && !edgeTriggerHover.hovered && autoHide) {
                hideTimer.restart();
            }
        }
        onIsDraggingChanged: {
            if (isDragging) {
                hideTimer.stop();
                dockWindow.activeHoverPreviewItem = null;
                dockWindow.resetMagnification();
            } else {
                // Drop finished with the pointer still over the dock: restore
                // magnification from the last known pointer position.
                if (dockHoverHandler.hovered && dockWindow.lastMagnifyPoint) {
                    dockWindow.updateMagnification(dockWindow.lastMagnifyPoint);
                }
                if (!hasActivePopup && !hasActiveHoverPreview && !dockAreaHover.hovered && !dockHoverHandler.hovered && !edgeTriggerHover.hovered && autoHide) {
                    hideTimer.restart();
                }
            }
        }
        onEdgeChanged: {
            // Layout axis switched (horizontal <-> vertical): clear stale state.
            dockWindow.activeHoverPreviewItem = null;
            dockWindow.resetMagnification();
            dockWindow.bumpIconGeometryEpoch();
        }
        onIsFloatingChanged: dockWindow.bumpIconGeometryEpoch()
        onOffsetChanged: dockWindow.bumpIconGeometryEpoch()
        onIconSizeChanged: {
            dockWindow.resetMagnification();
            dockWindow.bumpIconGeometryEpoch();
        }
        onIsRevealedChanged: {
            dockWindow.bumpIconGeometryEpoch();
            if (!dockWindow.isRevealed) {
                dockWindow.activeHoverPreviewItem = null;
            }
        }
        Component.onDestruction: {
            dockWindow.activeHoverPreviewItem = null;
            dockWindow.activePopupItem = null;
            dockWindow.activeDragItem = null;
        }
        onVisibleChanged: {
            dockWindow.bumpIconGeometryEpoch();
            if (!dockWindow.visible) {
                if (dockWindow.activeDragItem && dockWindow.activeDragItem.cancelDrag) {
                    dockWindow.activeDragItem.cancelDrag();
                }
                dockWindow.activeDragItem = null;
                dockWindow.activePopupItem = null;
                dockWindow.activeHoverPreviewItem = null;
                dockWindow.hoverRevealed = false;
                dockWindow.keyboardNavActive = false;
                dockWindow.focusedDockItem = null;
                dockWindow.resetMagnification();
            }
        }
        Connections {
            target: ConfigService
            function onLauncherVisibleChanged() {
                if (ConfigService.launcherVisible) {
                    dockWindow.activePopupItem = null;
                    dockWindow.activeHoverPreviewItem = null;
                }
            }
            function onSettingsVisibleChanged() {
                if (ConfigService.settingsVisible) {
                    dockWindow.activePopupItem = null;
                    dockWindow.activeHoverPreviewItem = null;
                }
            }
            function onDockMagnificationChanged() {
                if (!ConfigService.dockMagnification) dockWindow.resetMagnification();
            }
        }
        Connections {
            target: PopupService
            function onHasActivePopupChanged() {
                if (PopupService.hasActivePopup) {
                    dockWindow.activeHoverPreviewItem = null;
                }
            }
        }
        readonly property bool isRevealed: Intellihide.isRevealed(dockWindow.autoHide, intellihide, intellihideObstructed,
            hoverRevealed || dockAreaHover.hovered || dockHoverHandler.hovered || hasActivePopup || hasActiveHoverPreview || isDragging || keyboardNavActive)

        readonly property var unpinnedRunningApps: {
            const pinned = ApplicationService.pinnedApps || [];
            const running = WindowService.getFilteredRunningAppIds(ConfigService.dockWindowFilter, dockWindow.screenName) || [];
            const res = [];
            const seenCanon = {};
            for (let i = 0; i < running.length; i++) {
                const r = running[i];
                if (!r) continue;
                const app = ApplicationService.getAppById(r);
                const canonId = app ? app.id : r;
                const canonKey = String(canonId).toLowerCase().replace(/\.desktop$/, "");
                const rKey = String(r).toLowerCase().replace(/\.desktop$/, "");
                let isPinned = false;
                for (let p = 0; p < pinned.length; p++) {
                    const pRaw = pinned[p];
                    if (!pRaw) continue;
                    const pApp = ApplicationService.getAppById(pRaw);
                    const pCanonKey = String(pApp ? pApp.id : pRaw).toLowerCase().replace(/\.desktop$/, "");
                    const pRawKey = String(pRaw).toLowerCase().replace(/\.desktop$/, "");
                    if (pCanonKey === canonKey || pRawKey === rKey || pRawKey === canonKey || pCanonKey === rKey) {
                        isPinned = true;
                        break;
                    }
                }
                if (!isPinned && canonKey.length > 0 && !seenCanon[canonKey]) {
                    seenCanon[canonKey] = true;
                    res.push(canonId);
                }
            }
            return res;
        }

        anchors {
            bottom: dockWindow.edge === "bottom"
            top: dockWindow.edge === "top"
            left: dockWindow.edge === "left"
            right: dockWindow.edge === "right"
        }

        // PanelWindow spans to physical screen edge so autohide trigger is always on screen border
        margins {
            top: 0
            bottom: 0
            left: 0
            right: 0
        }

        // Static magnification envelope: PanelWindow size never mutates during
        // pointer movement, while exclusiveZone and mask stay strictly bound to
        // the rest dock surface so transparent headroom is click-through and
        // never reserved as work-area strut.
        implicitHeight: isVertical
            ? (colLayout.implicitHeight + 16 + dockWindow.magnifyAxisHeadroom + 24)
            : (dockWindow.iconSize + 16 + (isFloating ? offset : 0) + dockWindow.magnifyLiftHeadroom)
        implicitWidth: isVertical
            ? (dockWindow.iconSize + 16 + (isFloating ? offset : 0) + dockWindow.magnifyLiftHeadroom)
            : (rowLayout.implicitWidth + 16 + dockWindow.magnifyAxisHeadroom + 24)
        exclusionMode: ExclusionMode.Normal
        exclusiveZone: (!dockWindow.visible || autoHide || !ConfigService.dockReserveSpace) ? 0 : (dockWindow.iconSize + 16 + (isFloating ? offset : 0))

        WlrLayershell.layer: WlrLayer.Top
        WlrLayershell.namespace: "quickshell:dock"
        // None by default (never steals focus). OnDemand only after an explicit local request.
        WlrLayershell.keyboardFocus: keyboardNavActive ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None

        // Disable blur region completely when dock is hidden to prevent ghost blur artifacts.
        // The region mirrors dockSurface's corner radius: a Region is a sharp rect by default
        // (region.hpp radius=0), so an unrounded blur region paints blurred backdrop through
        // the surface's transparent rounded corners — floating dock corners then read as
        // unrounded (user-reported bottom-edge artifact). The mask stays a rect on purpose:
        // click-through at the corner pixels is harmless and single-rect regions keep the
        // protocol-level input-region contract unambiguous.
        BackgroundEffect.blurRegion: Region {
            item: (ConfigService.blurEnabled && dockWindow.isRevealed) ? dockRestArea : null
            radius: dockWindow.isFloating ? Theme.radiusLarge : 0
        }

        // Mask region for click-through: when hidden, ONLY physical edge trigger intercepts pointer.
        // When revealed, dockInteractiveArea keeps edge, offset gap, and surface active to prevent pointer-leave flicker.
        // Fixed mode (and the blur region above) tracks dockRestArea: Quickshell's Region builds
        // its rect from the item's mapToScene(), which bakes in the slide Translate, and only
        // re-evaluates on x/y/width/height changes — never on transform changes. Referencing
        // dockSurface directly froze the input region at the hidden (translated) position when
        // auto-hide/intellihide was disabled at runtime, leaving the dock visible with an
        // off-surface (effectively empty) input region: unclickable.
        mask: Region {
            item: !dockWindow.autoHide ? dockRestArea : (dockWindow.isRevealed ? dockInteractiveArea : edgeTrigger)
        }

        Timer {
            id: revealTimer
            interval: Math.max(10, ConfigService.dockRevealDelay)
            repeat: false
            onTriggered: {
                dockWindow.hoverRevealed = true;
            }
        }

        Timer {
            id: hideTimer
            interval: Math.max(50, ConfigService.dockHideDelay)
            repeat: false
            onTriggered: {
                if (!dockAreaHover.hovered && !dockHoverHandler.hovered && !edgeTriggerHover.hovered && !dockWindow.hasActivePopup && !dockWindow.hasActiveHoverPreview && !dockWindow.isDragging) {
                    dockWindow.hoverRevealed = false;
                }
            }
        }

        // Screen Edge Hotspot Trigger for Autohide Reveal - sits at physical display boundary
        Item {
            id: edgeTrigger
            visible: dockWindow.autoHide
            anchors {
                bottom: dockWindow.edge === "bottom" ? parent.bottom : undefined
                top: dockWindow.edge === "top" ? parent.top : undefined
                left: dockWindow.edge === "left" ? parent.left : undefined
                right: dockWindow.edge === "right" ? parent.right : undefined
                horizontalCenter: !dockWindow.isVertical ? parent.horizontalCenter : undefined
                verticalCenter: dockWindow.isVertical ? parent.verticalCenter : undefined
            }
            height: dockWindow.isVertical ? Math.max(180, dockSurface.implicitHeight) : 8
            width: dockWindow.isVertical ? 8 : Math.max(180, dockSurface.implicitWidth)

            HoverHandler {
                id: edgeTriggerHover
                onHoveredChanged: {
                    if (hovered) {
                        hideTimer.stop();
                        revealTimer.restart();
                    } else {
                        revealTimer.stop();
                        if (!dockAreaHover.hovered && !dockHoverHandler.hovered && !dockWindow.hasActivePopup && !dockWindow.hasActiveHoverPreview && !dockWindow.isDragging) {
                            hideTimer.restart();
                        }
                    }
                }
            }
        }

        // Interactive Region spanning from physical screen edge across floating offset to dock surface
        Item {
            id: dockInteractiveArea
            anchors {
                horizontalCenter: !dockWindow.isVertical ? parent.horizontalCenter : undefined
                verticalCenter: dockWindow.isVertical ? parent.verticalCenter : undefined
                bottom: dockWindow.edge === "bottom" ? parent.bottom : undefined
                top: dockWindow.edge === "top" ? parent.top : undefined
                left: dockWindow.edge === "left" ? parent.left : undefined
                right: dockWindow.edge === "right" ? parent.right : undefined
            }
            width: dockWindow.isVertical
                ? (dockSurface.implicitWidth + (dockWindow.isFloating ? dockWindow.offset : 0))
                : Math.max(dockSurface.implicitWidth + 24, 180)
            height: dockWindow.isVertical
                ? Math.max(dockSurface.implicitHeight + 24, 180)
                : (dockSurface.implicitHeight + (dockWindow.isFloating ? dockWindow.offset : 0))

            HoverHandler {
                id: dockAreaHover
                onHoveredChanged: {
                    if (hovered) {
                        revealTimer.stop();
                        hideTimer.stop();
                        dockWindow.hoverRevealed = true;
                    } else {
                        if (dockWindow.autoHide && !dockWindow.hasActivePopup && !dockWindow.hasActiveHoverPreview && !dockWindow.isDragging && !dockHoverHandler.hovered && !edgeTriggerHover.hovered) {
                            hideTimer.restart();
                        }
                    }
                }
            }
        }

        Surface {
            id: dockSurface
            anchors {
                horizontalCenter: !dockWindow.isVertical ? parent.horizontalCenter : undefined
                verticalCenter: dockWindow.isVertical ? parent.verticalCenter : undefined
                bottom: dockWindow.edge === "bottom" ? parent.bottom : undefined
                top: dockWindow.edge === "top" ? parent.top : undefined
                left: dockWindow.edge === "left" ? parent.left : undefined
                right: dockWindow.edge === "right" ? parent.right : undefined
                bottomMargin: (dockWindow.isFloating && dockWindow.edge === "bottom") ? dockWindow.offset : 0
                topMargin: (dockWindow.isFloating && dockWindow.edge === "top") ? dockWindow.offset : 0
                leftMargin: (dockWindow.isFloating && dockWindow.edge === "left") ? dockWindow.offset : 0
                rightMargin: (dockWindow.isFloating && dockWindow.edge === "right") ? dockWindow.offset : 0
            }
            // DOCK-004: + magnifiedGrowth so displaced/magnified icons stay inside
            // the background. The surface is anchored at its center and the layout
            // is centered in the surface, so this growth is symmetric and the
            // layout's rest geometry does not move.
            implicitHeight: dockWindow.isVertical ? (colLayout.implicitHeight + 16 + dockWindow.magnifiedGrowth) : (dockWindow.iconSize + 16)
            implicitWidth: dockWindow.isVertical ? (dockWindow.iconSize + 16) : (rowLayout.implicitWidth + 16 + dockWindow.magnifiedGrowth)
            elevation: dockWindow.isFloating ? 2 : 0
            radius: dockWindow.isFloating ? Theme.radiusLarge : 0
            borderVisible: dockWindow.isFloating
            color: Theme.glassSurfaceColor(ConfigService.dockOpacity)

            // Subtle inner edge hairline in attached mode for crisp separation
            // against maximized windows without adding outer borders.
            Rectangle {
                visible: !dockWindow.isFloating
                anchors.top: dockWindow.edge === "bottom" ? parent.top : undefined
                anchors.bottom: dockWindow.edge === "top" ? parent.bottom : undefined
                anchors.left: dockWindow.edge === "right" ? parent.left : (!dockWindow.isVertical ? parent.left : undefined)
                anchors.right: dockWindow.edge === "left" ? parent.right : (!dockWindow.isVertical ? parent.right : undefined)
                height: dockWindow.isVertical ? parent.height : 1
                width: dockWindow.isVertical ? 1 : parent.width
                color: Theme.divider
                z: 50
            }

            // Autohide Sliding Offset via Translate to avoid anchor conflicts
            transform: Translate {
                id: slideTrans
                y: {
                    if (!dockWindow.autoHide || dockWindow.isRevealed) return 0;
                    if (dockWindow.edge === "bottom") return dockSurface.height + dockWindow.offset + 24;
                    if (dockWindow.edge === "top") return -(dockSurface.height + dockWindow.offset + 24);
                    return 0;
                }
                x: {
                    if (!dockWindow.autoHide || dockWindow.isRevealed) return 0;
                    if (dockWindow.edge === "left") return -(dockSurface.width + dockWindow.offset + 24);
                    if (dockWindow.edge === "right") return dockSurface.width + dockWindow.offset + 24;
                    return 0;
                }

                Behavior on y {
                    enabled: !Theme.reducedMotion
                    NumberAnimation {
                        duration: dockWindow.isRevealed ? 180 : 220
                        easing.type: dockWindow.isRevealed ? Easing.OutCubic : Easing.InOutQuad
                    }
                }
                Behavior on x {
                    enabled: !Theme.reducedMotion
                    NumberAnimation {
                        duration: dockWindow.isRevealed ? 180 : 220
                        easing.type: dockWindow.isRevealed ? Easing.OutCubic : Easing.InOutQuad
                    }
                }
            }

            opacity: (!dockWindow.autoHide || dockWindow.isRevealed) ? 1.0 : 0.0
            Behavior on opacity {
                enabled: !Theme.reducedMotion
                NumberAnimation {
                    duration: dockWindow.isRevealed ? 160 : 200
                    easing.type: Easing.OutQuad
                }
            }

            // Compositor moved keyboard focus elsewhere (click on another window): drop nav state.
            Window.onActiveChanged: {
                if (!Window.active && dockWindow.keyboardNavActive) {
                    dockWindow.releaseKeyboardFocus();
                }
            }

            HoverHandler {
                id: dockHoverHandler
                onHoveredChanged: {
                    if (hovered) {
                        revealTimer.stop();
                        hideTimer.stop();
                        dockWindow.hoverRevealed = true;
                    } else {
                        dockWindow.resetMagnification();
                        if (dockWindow.autoHide && !dockWindow.hasActivePopup && !dockWindow.hasActiveHoverPreview && !dockWindow.isDragging && !dockAreaHover.hovered && !edgeTriggerHover.hovered) {
                            hideTimer.restart();
                        }
                    }
                }
                // DOCK-004: continuous pointer tracking on the layout axis.
                // Event-driven only (no timers); point.position is in
                // dockSurface coordinates.
                onPointChanged: {
                    if (hovered) dockWindow.updateMagnification(point.position);
                }
            }

            // Horizontal Dock Layout
            RowLayout {
                id: rowLayout
                visible: !dockWindow.isVertical
                anchors.centerIn: parent
                spacing: Theme.spacingSmall

                // Launcher toggle
                MagnifySlot {
                    dockWindowRef: dockWindow
                    IconButton {
                        parentWindow: dockWindow
                        edge: dockWindow.edge
                        size: dockWindow.iconSize
                        radius: Theme.radiusMedium
                        icon: "start-here-kde"
                        iconColor: Theme.primary
                        backgroundColor: Theme.alpha(Theme.primary, 0.14)
                        tooltip: I18n.tr("dock.applicationsTooltip")
                        active: ConfigService.launcherVisible && (ConfigService.launcherScreenName === "" || ConfigService.launcherScreenName === dockWindow.screenName)
                        onClicked: ConfigService.toggleLauncher(dockWindow.hasValidScreen ? dockWindow.modelData : "")
                    }
                }

                DockSeparator { isVertical: false; iconSize: dockWindow.iconSize }

                // Pinned apps and stacks (DOCK-011: merged ordered model)
                Repeater {
                    model: ApplicationService.dockEntries

                    DockItem {
                        required property var modelData
                        parentWindowRef: dockWindow
                        appId: modelData.kind === "stack" ? ("stack:" + modelData.stack.id) : modelData.appId
                        stack: modelData.kind === "stack" ? modelData.stack : null
                        app: modelData.kind === "stack" ? null : ApplicationService.getAppById(modelData.appId)
                    }
                }

                // Separator for unpinned running apps
                DockSeparator {
                    isVertical: false
                    iconSize: dockWindow.iconSize
                    acceptPinDrop: true
                    visible: dockWindow.unpinnedRunningApps.length > 0
                }

                // Unpinned running apps
                Repeater {
                    model: dockWindow.unpinnedRunningApps

                    DockItem {
                        required property var modelData
                        parentWindowRef: dockWindow
                        appId: modelData
                        app: ApplicationService.getAppById(modelData)
                    }
                }

                DockSeparator { isVertical: false; iconSize: dockWindow.iconSize }

                // Settings toggle
                MagnifySlot {
                    dockWindowRef: dockWindow
                    IconButton {
                        parentWindow: dockWindow
                        edge: dockWindow.edge
                        size: dockWindow.iconSize
                        radius: Theme.radiusMedium
                        icon: "preferences-system"
                        iconColor: Theme.foreground
                        backgroundColor: Theme.subtleFill
                        tooltip: I18n.tr("dock.settingsTooltip")
                        active: ConfigService.settingsVisible && (ConfigService.settingsScreenName === "" || ConfigService.settingsScreenName === dockWindow.screenName)
                        onClicked: ConfigService.toggleSettings(dockWindow.hasValidScreen ? dockWindow.modelData : "")
                    }
                }
            }

            // Vertical Dock Layout
            ColumnLayout {
                id: colLayout
                visible: dockWindow.isVertical
                anchors.centerIn: parent
                spacing: Theme.spacingSmall

                // Launcher toggle
                MagnifySlot {
                    dockWindowRef: dockWindow
                    IconButton {
                        parentWindow: dockWindow
                        edge: dockWindow.edge
                        size: dockWindow.iconSize
                        radius: Theme.radiusMedium
                        icon: "start-here-kde"
                        iconColor: Theme.primary
                        backgroundColor: Theme.alpha(Theme.primary, 0.14)
                        tooltip: I18n.tr("dock.applicationsTooltip")
                        active: ConfigService.launcherVisible && (ConfigService.launcherScreenName === "" || ConfigService.launcherScreenName === dockWindow.screenName)
                        onClicked: ConfigService.toggleLauncher(dockWindow.hasValidScreen ? dockWindow.modelData : "")
                    }
                }

                DockSeparator { isVertical: true; iconSize: dockWindow.iconSize }

                // Pinned apps and stacks (DOCK-011: merged ordered model)
                Repeater {
                    model: ApplicationService.dockEntries

                    DockItem {
                        required property var modelData
                        parentWindowRef: dockWindow
                        appId: modelData.kind === "stack" ? ("stack:" + modelData.stack.id) : modelData.appId
                        stack: modelData.kind === "stack" ? modelData.stack : null
                        app: modelData.kind === "stack" ? null : ApplicationService.getAppById(modelData.appId)
                    }
                }

                // Separator for unpinned running apps
                DockSeparator {
                    isVertical: true
                    iconSize: dockWindow.iconSize
                    acceptPinDrop: true
                    visible: dockWindow.unpinnedRunningApps.length > 0
                }

                // Unpinned running apps
                Repeater {
                    model: dockWindow.unpinnedRunningApps

                    DockItem {
                        required property var modelData
                        parentWindowRef: dockWindow
                        appId: modelData
                        app: ApplicationService.getAppById(modelData)
                    }
                }

                DockSeparator { isVertical: true; iconSize: dockWindow.iconSize }

                // Settings toggle
                MagnifySlot {
                    dockWindowRef: dockWindow
                    IconButton {
                        parentWindow: dockWindow
                        edge: dockWindow.edge
                        size: dockWindow.iconSize
                        radius: Theme.radiusMedium
                        icon: "preferences-system"
                        iconColor: Theme.foreground
                        backgroundColor: Theme.subtleFill
                        tooltip: I18n.tr("dock.settingsTooltip")
                        active: ConfigService.settingsVisible && (ConfigService.settingsScreenName === "" || ConfigService.settingsScreenName === dockWindow.screenName)
                        onClicked: ConfigService.toggleSettings(dockWindow.hasValidScreen ? dockWindow.modelData : "")
                    }
                }
            }
        }

        // Untransformed mirror of dockSurface's REST geometry (position and
        // size; the autohide slide Translate never touches x/y/width/height).
        // The mask and blur Regions must reference THIS item, not dockSurface:
        // Quickshell's Region bakes mapToScene() transforms into its rect and
        // never re-evaluates on transform-only changes, so a Region bound to
        // the translated surface would freeze at the hidden position. Must be
        // a sibling (not a child) of dockSurface: a child's mapToScene would
        // inherit the parent's Translate.
        Item {
            id: dockRestArea
            x: dockSurface.x
            y: dockSurface.y
            width: dockSurface.width
            height: dockSurface.height
            onXChanged: { if (!dockWindow.isMagnifying) dockWindow.bumpIconGeometryEpoch(); }
            onYChanged: { if (!dockWindow.isMagnifying) dockWindow.bumpIconGeometryEpoch(); }
            onWidthChanged: { if (!dockWindow.isMagnifying) dockWindow.bumpIconGeometryEpoch(); }
            onHeightChanged: { if (!dockWindow.isMagnifying) dockWindow.bumpIconGeometryEpoch(); }
        }
    }
}
