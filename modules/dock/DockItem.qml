import QtQuick
import "../../services"
import "../../components"
import "../../services/applications/FileDrop.js" as FileDrop
import "../../services/config/DockStacks.js" as DockStacks
import "IconGeometry.js" as IconGeometry
import "."

Item {
    id: root

    property var parentWindowRef: null
    property var app: null
    // DOCK-011: when non-null, this item is a dock stack (app group or
    // folder shortcut) and appId is its "stack:<id>" marker. Stack mode
    // reuses the same drag / drop / keyboard / magnification machinery as
    // pinned apps; only activation, popup content and drop semantics differ.
    property var stack: null
    property string appId: ""
    readonly property bool isStack: stack !== null
    readonly property bool isAppsStack: isStack && stack.type === "apps"
    readonly property bool isFolderStack: isStack && stack.type === "folder"
    property string appName: isStack ? String(stack.title || "") : ApplicationService.cleanAppName(app ? app.name : appId)
    property string appIcon: isStack ? DockStacks.stackIcon(stack) : (app ? app.icon : appId)
    property bool isRunning: isStack ? false : WindowService.isAppRunning(root.appId)
    property bool isPinned: isStack ? ConfigService.isDockPinned(root.appId) : ApplicationService.isPinned(root.appId)
    readonly property int pinnedIndex: isStack
        ? ConfigService.findDockPinnedIndex(root.appId, ConfigService.dockPinned)
        : ApplicationService.getPinnedIndex(root.appId)
    // DOCK-009: notification badge state sourced from the shell's own
    // notification server (exact active-notification state; empty when the
    // server is disabled). Apps resolve through the canonical application
    // id; apps stacks aggregate their members (count + critical only — a
    // merged progress value would be arbitrary); folder stacks and
    // unmatched notifications show nothing. Never estimated.
    readonly property var badge: {
        if (!ConfigService.notificationsEnabled) return null;
        if (root.isStack) {
            if (!root.isAppsStack || !root.stack || !root.stack.appIds) return null;
            const keys = [];
            const ids = root.stack.appIds;
            for (let i = 0; i < ids.length; i++) {
                const member = ApplicationService.getAppById(ids[i]);
                if (member && member.id) {
                    keys.push(String(member.id).toLowerCase().replace(/\.desktop$/, ""));
                }
            }
            return NotificationService.badgeForStack(keys);
        }
        const app = root.app || ApplicationService.getAppById(root.appId);
        if (!app || !app.id) return null;
        return NotificationService.badgeForApp(String(app.id).toLowerCase().replace(/\.desktop$/, ""));
    }
    readonly property bool canMoveLeft: !isStack && isPinned && ApplicationService.canMovePinned(root.appId, "left")
    readonly property bool canMoveRight: !isStack && isPinned && ApplicationService.canMovePinned(root.appId, "right")
    // Filtered view for THIS dock surface's own screen (not the Dock-visibility monitor list).
    readonly property string filterScreenName: (root.parentWindowRef && root.parentWindowRef.screenName !== undefined)
        ? root.parentWindowRef.screenName
        : ""
    readonly property var appWindows: WindowService.getFilteredWindowsForApp(root.appId, ConfigService.dockWindowFilter, root.filterScreenName)
    readonly property int windowCount: appWindows.length
    readonly property bool isCurrentAppActive: WindowService.activeWindowId !== "" && appWindows.some(w => WindowService.cleanWindowId(w.id) === WindowService.activeWindowId || w.id === WindowService.activeWindowId)
    // DOCK-012: icon size and dock edge follow the OWNING dock surface's
    // per-monitor profile when present; bare items without a parent window
    // (tests, drag mocks) fall back to the global settings.
    property real baseSize: (root.parentWindowRef && root.parentWindowRef.iconSize !== undefined)
        ? root.parentWindowRef.iconSize : ConfigService.dockIconSize
    property bool menuOpen: false
    property bool chooserOpen: false
    property bool stackOpen: false
    property bool hoverPreviewOpen: false
    readonly property bool isPopupOpen: menuOpen || chooserOpen || stackOpen
    // Combine MouseArea + passive HoverHandler + owning dock surface hover so
    // a stale QtWayland MouseArea.containsMouse after rapid pointer exit can
    // never keep a passive hover preview pinned open.
    readonly property bool isItemHovered: dockItemMouse.containsMouse
        && itemHoverHandler.hovered
        && (!root.parentWindowRef || root.parentWindowRef.isSurfaceHovered !== false)
    HoverHandler {
        id: itemHoverHandler
    }
    property bool tooltipActive: false
    property real bounceScale: 1.0
    property bool dragging: false
    property bool dragCancelled: false
    property bool suppressClick: false
    property var acceptedDropInfo: null
    property var _publishedGeomUuids: []
    property bool _geomSyncPending: false
    property bool _destroyed: false
    // DOCK-010: the drop-target highlight reacts to BOTH drop sources:
    // intra-dock item drags (keyed DropArea below) and external file drops.
    readonly property bool dropTargeted: itemDropArea.containsDrag
        || (externalFileDropArea.enabled && externalFileDropArea.containsDrag)
    // DOCK-004 pointer-driven magnification state, assigned imperatively by
    // the Dock controller (see Dock.qml updateMagnification). Defaults keep
    // the classic single-icon contract when magnification is enabled, and when
    // ConfigService.dockMagnification is disabled magnification stays 1.0.
    property real magnifiedScale: 1.0
    property real magnifiedOffset: 0.0
    readonly property real appliedMagnifiedOffset: root.isVerticalDock ? magTranslate.y : magTranslate.x
    // Magnified curve scale composes with the preserved single-icon contracts:
    // pressed (0.92) still wins, hover/popup floor (1.15) applies when
    // magnification is enabled, and the parabolic neighbor curve can only raise
    // the scale above the floor. When dockMagnification is disabled, icons stay
    // at 1.0 without unwanted zoom.
    readonly property real _magnifiedTargetScale: Math.max(((dockItemMouse.containsMouse || root.isPopupOpen) ? 1.15 : 1.0), root.magnifiedScale)
    readonly property real targetScale: (dockItemMouse.pressed ? 0.92 : (ConfigService.dockMagnification ? root._magnifiedTargetScale : 1.0)) * root.bounceScale
    z: root.dragging ? 10 : (root.dropTargeted ? 5 : 0)

    // Keyboard accessibility
    readonly property string accessibleLabel: root.appName
        + (root.isStack ? (", " + (root.isFolderStack ? "folder stack" : "application stack")) : "")
        + (root.windowCount > 1 ? (", " + root.windowCount + " windows")
           : (root.windowCount === 1 ? ", running" : ""))
        + (root.badge && root.badge.count > 0 ? (", " + root.badge.count + (root.badge.critical ? " urgent notifications" : " notifications")) : "")
        + (root.isPinned ? ", pinned" : "")
    readonly property string dockEdge: (root.parentWindowRef && root.parentWindowRef.edge !== undefined)
        ? root.parentWindowRef.edge : ConfigService.dockEdge
    readonly property bool isVerticalDock: root.parentWindowRef && root.parentWindowRef.isVertical !== undefined
        ? root.parentWindowRef.isVertical
        : (ConfigService.dockEdge === "left" || ConfigService.dockEdge === "right")
    activeFocusOnTab: root.visible && root.enabled && !root.dragging && (root.isPinned || root.isRunning)
    Accessible.role: Accessible.Button
    Accessible.name: root.accessibleLabel
    Accessible.description: root.menuOpen ? "Context menu open"
        : (root.stackOpen ? "Stack popup open"
        : (root.chooserOpen ? "Window chooser open" : ""))
    Accessible.focusable: true
    Accessible.focused: root.activeFocus
    Accessible.onPressAction: root.activateItem()

    onActiveFocusChanged: {
        if (root.parentWindowRef && root.parentWindowRef.focusedDockItem !== undefined) {
            if (root.activeFocus) {
                root.parentWindowRef.focusedDockItem = root;
            } else if (root.parentWindowRef.focusedDockItem === root) {
                root.parentWindowRef.focusedDockItem = null;
            }
        }
    }

    Timer {
        id: tooltipDwellTimer
        interval: 320
        repeat: false
        onTriggered: {
            if (root._destroyed) return;
            if (!root.isItemHovered || dockItemMouse.pressed || root.dragging || root.isPopupOpen) return;
            if (PopupService.hasActivePopup || (root.parentWindowRef && root.parentWindowRef.hasActivePopup)) return;
            if (root.parentWindowRef && root.parentWindowRef.isRevealed === false) return;
            if (!root.isStack && root.windowCount >= 1) {
                root.tooltipActive = false;
                root.hoverPreviewOpen = true;
            } else {
                if (root.parentWindowRef && root.parentWindowRef.activeHoverPreviewItem && root.parentWindowRef.activeHoverPreviewItem !== root) {
                    root.parentWindowRef.activeHoverPreviewItem = null;
                }
                root.tooltipActive = true;
            }
        }
    }

    SequentialAnimation {
        id: clickBounceAnim
        NumberAnimation { target: root; property: "bounceScale"; to: 0.86; duration: Theme.motionDuration(75); easing.type: Easing.OutQuad }
        NumberAnimation { target: root; property: "bounceScale"; to: 1.04; duration: Theme.motionDuration(105); easing.type: Easing.OutQuad }
        NumberAnimation { target: root; property: "bounceScale"; to: 1.0; duration: Theme.motionDuration(95); easing.type: Easing.OutCubic }
    }

    onMenuOpenChanged: {
        if (menuOpen) {
            chooserOpen = false;
            stackOpen = false;
            hoverPreviewOpen = false;
        }
        if (parentWindowRef && parentWindowRef.activePopupItem !== undefined) {
            if (menuOpen) {
                parentWindowRef.activePopupItem = root;
            } else if (parentWindowRef.activePopupItem === root && !root.chooserOpen && !root.stackOpen) {
                parentWindowRef.activePopupItem = null;
            }
        }
    }

    onChooserOpenChanged: {
        if (chooserOpen) {
            menuOpen = false;
            stackOpen = false;
            hoverPreviewOpen = false;
        }
        if (parentWindowRef && parentWindowRef.activePopupItem !== undefined) {
            if (chooserOpen) {
                parentWindowRef.activePopupItem = root;
            } else if (parentWindowRef.activePopupItem === root && !root.menuOpen && !root.stackOpen) {
                parentWindowRef.activePopupItem = null;
            }
        }
    }

    onStackOpenChanged: {
        if (stackOpen) {
            menuOpen = false;
            chooserOpen = false;
            hoverPreviewOpen = false;
        }
        if (parentWindowRef && parentWindowRef.activePopupItem !== undefined) {
            if (stackOpen) {
                parentWindowRef.activePopupItem = root;
            } else if (parentWindowRef.activePopupItem === root && !root.menuOpen && !root.chooserOpen) {
                parentWindowRef.activePopupItem = null;
            }
        }
    }

    onHoverPreviewOpenChanged: {
        if (hoverPreviewOpen) {
            root.tooltipActive = false;
        }
        if (parentWindowRef && parentWindowRef.activeHoverPreviewItem !== undefined) {
            if (hoverPreviewOpen) {
                parentWindowRef.activeHoverPreviewItem = root;
            } else if (parentWindowRef.activeHoverPreviewItem === root) {
                parentWindowRef.activeHoverPreviewItem = null;
            }
        }
    }

    Connections {
        target: root.parentWindowRef
        ignoreUnknownSignals: true
        function onActivePopupItemChanged() {
            if (root.parentWindowRef && root.parentWindowRef.activePopupItem !== root) {
                root.menuOpen = false;
                root.chooserOpen = false;
                root.stackOpen = false;
            }
            if (root.parentWindowRef && root.parentWindowRef.activePopupItem !== null) {
                root.hoverPreviewOpen = false;
            }
        }
        function onActiveHoverPreviewItemChanged() {
            if (root.parentWindowRef && root.parentWindowRef.activeHoverPreviewItem !== root) {
                root.hoverPreviewOpen = false;
            }
        }
        function onIconGeometryEpochChanged() {
            root.scheduleIconGeometrySync();
        }
    }

    function _runPendingIconGeometrySync() {
        if (!root || root._destroyed) return;
        root._geomSyncPending = false;
        root.syncIconGeometry();
    }

    function scheduleIconGeometrySync() {
        if (root._destroyed || root._geomSyncPending) return;
        const win = root.parentWindowRef;
        if (!win || typeof win.publishIconGeometry !== "function") return;
        const geomReady = win.anyIconGeometryAvailable !== undefined
            ? Boolean(win.anyIconGeometryAvailable)
            : Boolean(win.nativeIconGeometryAvailable);
        if (!geomReady && root._publishedGeomUuids.length === 0) return;
        root._geomSyncPending = true;
        // Pass the QML method reference (not an anonymous closure) so Qt ties
        // callback lifetime to this delegate QObject and cancels on destruction.
        Qt.callLater(root._runPendingIconGeometrySync);
    }

    function syncIconGeometry() {
        if (!root || root._destroyed || !iconContainer) return;
        const win = root.parentWindowRef;
        if (!win || typeof win.publishIconGeometry !== "function") return;
        const geomReady = win.anyIconGeometryAvailable !== undefined
            ? Boolean(win.anyIconGeometryAvailable)
            : Boolean(win.nativeIconGeometryAvailable);
        const nextUuids = root.isStack ? [] : IconGeometry.collectWindowUuids(root.appWindows);
        const diff = IconGeometry.diffUuids(root._publishedGeomUuids, nextUuids);
        if (diff.removed.length > 0 && typeof win.clearIconGeometry === "function") {
            win.clearIconGeometry(diff.removed, iconContainer, root.appId, root.appWindows);
        }
        const ok = IconGeometry.shouldPublish({
            dockVisible: Boolean(win.visible),
            dockRevealed: win.isRevealed !== false,
            itemVisible: root.visible,
            isDragging: root.dragging,
            isStack: root.isStack,
            windowCount: nextUuids.length,
            width: iconContainer.width,
            height: iconContainer.height
        });
        if (ok && geomReady) {
            const pt = iconContainer.mapToItem(null, 0, 0);
            const scrX = (win.modelData && win.modelData.x !== undefined) ? win.modelData.x : 0;
            const scrY = (win.modelData && win.modelData.y !== undefined) ? win.modelData.y : 0;
            const localRect = IconGeometry.buildLocalGeometryRect(pt.x, pt.y, iconContainer.width, iconContainer.height);
            const rect = IconGeometry.buildGeometryRect(pt.x, pt.y, iconContainer.width, iconContainer.height, scrX, scrY);
            if (rect.valid && localRect.valid) {
                win.publishIconGeometry(
                    nextUuids,
                    Qt.rect(rect.x, rect.y, rect.width, rect.height),
                    iconContainer,
                    Qt.rect(localRect.x, localRect.y, localRect.width, localRect.height),
                    root.appId,
                    root.appWindows
                );
                root._publishedGeomUuids = nextUuids;
                return;
            }
        }
        if (root._publishedGeomUuids.length > 0 && typeof win.clearIconGeometry === "function") {
            win.clearIconGeometry(root._publishedGeomUuids, iconContainer, root.appId, root.appWindows);
        }
        root._publishedGeomUuids = [];
    }

    onXChanged: root.scheduleIconGeometrySync()
    onYChanged: root.scheduleIconGeometrySync()
    onWidthChanged: root.scheduleIconGeometrySync()
    onHeightChanged: root.scheduleIconGeometrySync()
    onAppWindowsChanged: root.scheduleIconGeometrySync()
    onDraggingChanged: root.scheduleIconGeometrySync()
    onAppliedMagnifiedOffsetChanged: {
        if (!root.parentWindowRef || !root.parentWindowRef.isMagnifying) {
            root.scheduleIconGeometrySync();
        }
    }

    onVisibleChanged: {
        if (!root.visible) {
            if (root.dragging) root.cancelDrag();
            root.hoverPreviewOpen = false;
        }
        root.scheduleIconGeometrySync();
    }

    onEnabledChanged: {
        if (!root.enabled && root.dragging) {
            root.cancelDrag();
        }
    }

    onIsRunningChanged: {
        if (!root.isRunning && !root.isPinned && root.dragging) {
            root.cancelDrag();
        }
        if (!root.isRunning) {
            root.chooserOpen = false;
            root.hoverPreviewOpen = false;
        }
    }

    onWindowCountChanged: {
        if (root.windowCount <= 1 && root.chooserOpen) {
            root.chooserOpen = false;
        }
        if (root.windowCount === 0 && root.hoverPreviewOpen) {
            root.hoverPreviewOpen = false;
        }
    }

    onIsPinnedChanged: {
        if (root.dragging) {
            root.cancelDrag();
        }
    }

    onAppIdChanged: {
        if (root.dragging) {
            root.cancelDrag();
        }
        if (root.hoverPreviewOpen) {
            root.hoverPreviewOpen = false;
        }
    }

    onAppChanged: {
        if (root.dragging && !root.app && !root.isRunning) {
            root.cancelDrag();
        }
    }

    Component.onDestruction: {
        root._destroyed = true;
        root._geomSyncPending = false;
        if (root.dragging) {
            root.cancelDrag();
        }
        if (root._publishedGeomUuids.length > 0 && root.parentWindowRef && typeof root.parentWindowRef.clearIconGeometry === "function") {
            root.parentWindowRef.clearIconGeometry(root._publishedGeomUuids, iconContainer, root.appId, root.appWindows);
            root._publishedGeomUuids = [];
        }
        tooltipDwellTimer.stop();
        clickBounceAnim.stop();
        root.hoverPreviewOpen = false;
        if (parentWindowRef && parentWindowRef.activePopupItem === root) {
            parentWindowRef.activePopupItem = null;
        }
        if (parentWindowRef && parentWindowRef.activeHoverPreviewItem === root) {
            parentWindowRef.activeHoverPreviewItem = null;
        }
        if (parentWindowRef && parentWindowRef.activeDragItem === root) {
            parentWindowRef.activeDragItem = null;
        }
    }

    implicitWidth: baseSize + 8
    implicitHeight: baseSize + 8
    width: implicitWidth
    height: implicitHeight

    // DOCK-004: lateral displacement along the layout axis, making room for
    // magnified neighbors. Applied as a transform on the WHOLE item (mouse,
    // drop, indicator, and popup anchor areas included) so hit targets and
    // indicators follow the visual in lockstep while rest geometry stays fixed.
    // Phase-locked SmoothedAnimation avoids restart storms during pointer sweeps.
    transform: Translate {
        id: magTranslate
        x: root.isVerticalDock ? 0 : root.magnifiedOffset
        y: root.isVerticalDock ? root.magnifiedOffset : 0
        Behavior on x {
            SmoothedAnimation {
                velocity: -1
                duration: Theme.motionDuration(110)
                reversingMode: SmoothedAnimation.Immediate
            }
        }
        Behavior on y {
            SmoothedAnimation {
                velocity: -1
                duration: Theme.motionDuration(110)
                reversingMode: SmoothedAnimation.Immediate
            }
        }
    }

    function acceptDropTarget(info) {
        root.acceptedDropInfo = info;
    }

    function startDrag() {
        if (root.dragging || root.dragCancelled || !root.visible || !root.enabled) return;
        if (!root.isPinned && !root.isRunning) return;
        root.dragging = true;
        root.suppressClick = true;
        tooltipDwellTimer.stop();
        root.tooltipActive = false;
        root.menuOpen = false;
        root.chooserOpen = false;
        root.stackOpen = false;
        root.hoverPreviewOpen = false;
        if (root.parentWindowRef) {
            if (root.parentWindowRef.activePopupItem !== undefined) {
                root.parentWindowRef.activePopupItem = null;
            }
            if (root.parentWindowRef.activeDragItem !== undefined) {
                root.parentWindowRef.activeDragItem = root;
            }
        }
    }

    function resetDragVisuals() {
        root.dragging = false;
        dragProxy.x = 0;
        dragProxy.y = 0;
        if (root.parentWindowRef && root.parentWindowRef.activeDragItem === root) {
            root.parentWindowRef.activeDragItem = null;
        }
    }

    function cancelDrag() {
        root.dragCancelled = true;
        root.acceptedDropInfo = null;
        if (root.dragging) {
            root.suppressClick = true;
            dragProxy.Drag.cancel();
        }
        dockItemMouse.drag.target = null;
        root.resetDragVisuals();
    }

    function commitDrop(info) {
        if (!info || root.dragCancelled || !root.appId || !root.visible || !root.enabled) return false;
        if (root.isStack) {
            // This stack was dragged within the pinned row: reorder by ids
            // (or raw index) exactly like pinned apps. Stacks never join
            // other stacks.
            if (info.stackTarget) return false;
            if (!ConfigService.isDockPinned(root.appId)) return false;
            if (info.targetAppId) {
                if (!ConfigService.isDockPinned(info.targetAppId)) return false;
                return ConfigService.reorderDockPinnedByAppId(root.appId, info.targetAppId);
            }
            if (typeof info.targetIndex === "number" && info.targetIndex >= 0) {
                const fromIdx = ConfigService.findDockPinnedIndex(root.appId, ConfigService.dockPinned);
                if (fromIdx >= 0 && fromIdx !== info.targetIndex) {
                    return ConfigService.reorderDockPinned(fromIdx, info.targetIndex);
                }
            }
            return false;
        }
        if (info.stackTarget) {
            // This app was dropped onto an apps stack: it joins the stack.
            // Pinned apps additionally leave the flat row (the stack becomes
            // their dock home); running unpinned apps simply join.
            const targetStack = ConfigService.getDockStack(info.stackTarget);
            if (!targetStack || targetStack.type !== "apps") return false;
            if (root.isPinned) {
                if (!ApplicationService.isPinned(root.appId)) return false;
            } else if (root.isRunning) {
                if (!WindowService.isAppRunning(root.appId) || ApplicationService.isPinned(root.appId)) return false;
            } else {
                return false;
            }
            if (!ApplicationService.getAppById(root.appId)) return false;
            if (!ConfigService.addAppToDockStack(info.stackTarget, root.appId)) return false;
            if (root.isPinned) {
                ApplicationService.togglePin(root.appId);
            }
            return true;
        }
        if (root.isPinned) {
            if (!ApplicationService.isPinned(root.appId)) return false;
            if (info.targetAppId) {
                if (!ApplicationService.isPinned(info.targetAppId)) return false;
                return ApplicationService.reorderPinnedApps(root.appId, info.targetAppId);
            }
            if (typeof info.targetIndex === "number" && info.targetIndex >= 0) {
                const fromIdx = ApplicationService.getPinnedIndex(root.appId);
                if (fromIdx >= 0 && fromIdx !== info.targetIndex) {
                    return ApplicationService.reorderPinnedApps(fromIdx, info.targetIndex);
                }
            }
            return false;
        } else if (root.isRunning) {
            if (!WindowService.isAppRunning(root.appId) || ApplicationService.isPinned(root.appId)) return false;
            let resolvedIdx = info.targetIndex;
            if (info.targetAppId) {
                if (!ApplicationService.isPinned(info.targetAppId)) return false;
                const baseIdx = ApplicationService.getPinnedIndex(info.targetAppId);
                if (baseIdx < 0) return false;
                resolvedIdx = info.insertAfter ? (baseIdx + 1) : baseIdx;
            } else if (info.targetAppId === "") {
                resolvedIdx = ApplicationService.pinnedApps.length;
            }
            return ApplicationService.pinAppAt(root.appId, resolvedIdx);
        }
        return false;
    }

    function finishDrag() {
        if (!root.dragging) return false;
        root.acceptedDropInfo = null;
        const dropAction = dragProxy.Drag.drop();
        const info = root.acceptedDropInfo;
        root.acceptedDropInfo = null;
        root.resetDragVisuals();
        if (dropAction === Qt.MoveAction && info) {
            return root.commitDrop(info);
        }
        return false;
    }

    // DOCK-010: external (inter-process) file drop - open the dropped files
    // with this item's application. Takes the raw URI list (QUrl strings,
    // or text/uri-list text), filters it to local paths (FileDrop.js) and
    // dispatches ONE launch via ApplicationService.launchFiles. Returns true
    // when a launch command was built; rejected drops (non-file URIs,
    // non-launchable items, active intra-dock drag) are visible no-ops.
    // Launching is the ONLY side effect: no window activation, no focus
    // requests (Wayland focus-safety).
    function handleExternalFileDrop(rawUrls) {
        if (root.dragging || !root.visible || !root.enabled) return false;
        if (root.parentWindowRef && root.parentWindowRef.isDragging) return false;
        if (!(root.isPinned || root.isRunning) || !root.app) return false;
        const paths = FileDrop.localPathsFromUrls(rawUrls);
        if (paths.length === 0) return false;
        return ApplicationService.launchFiles(root.app, paths);
    }

    // DOCK-010: external file-drop target. Sits BELOW the keyed itemDropArea
    // in stacking order and is disabled during any intra-dock drag, so the
    // reordering/pinning DnD contract is untouched: internal drags carry the
    // "quickshell-dock-item" key and a Quick drag source and are handled
    // exclusively by itemDropArea; external OS drags (Dolphin, etc.) have no
    // keys/source and fall through to this area. Keyless by design - the
    // guards reject anything that is not a local-file drop on a launchable
    // app icon.
    DropArea {
        id: externalFileDropArea
        anchors.fill: parent
        enabled: root.visible && root.enabled && !root.dragging
            && !(root.parentWindowRef && root.parentWindowRef.isDragging)
            && (root.isPinned || root.isRunning) && root.app !== null

        onDropped: drop => {
            // Never intercept intra-dock (or any Quick-internal) drags.
            if (drop.source || root.dragging || (root.parentWindowRef && root.parentWindowRef.isDragging)) {
                drop.accepted = false;
                return;
            }
            const raw = (drop.hasUrls && drop.urls && drop.urls.length > 0)
                ? drop.urls
                : FileDrop.uriListFromText(drop.text);
            drop.accepted = root.handleExternalFileDrop(raw);
        }
    }

    DropArea {
        id: itemDropArea
        anchors.fill: parent
        enabled: root.isPinned && root.visible && !root.dragging
        keys: ["quickshell-dock-item"]

        onDropped: drop => {
            if (!root.isPinned || !root.visible || !drop.source) {
                drop.accepted = false;
                return;
            }
            const src = drop.source;
            if (src === root || !src.appId || root.pinnedIndex < 0) {
                drop.accepted = false;
                return;
            }
            // DOCK-011: this item is a stack target. App drops join an apps
            // stack (pinned apps move in, running apps join in place); stack
            // drops reorder the row. Folder stacks accept nothing.
            if (root.isStack) {
                if (src.isStack) {
                    if (src.appId === root.appId || !src.acceptDropTarget) {
                        drop.accepted = false;
                        return;
                    }
                    src.acceptDropTarget({ targetAppId: root.appId });
                    drop.accept(Qt.MoveAction);
                } else if (root.isAppsStack && (src.isPinned || src.isRunning)) {
                    if (!ApplicationService.getAppById(src.appId)) {
                        drop.accepted = false;
                        return;
                    }
                    if (src.isPinned && !ApplicationService.isPinned(src.appId)) {
                        drop.accepted = false;
                        return;
                    }
                    if (!src.acceptDropTarget) {
                        drop.accepted = false;
                        return;
                    }
                    src.acceptDropTarget({ stackTarget: root.stack.id });
                    drop.accept(Qt.MoveAction);
                } else {
                    drop.accepted = false;
                }
                return;
            }
            // DOCK-011: a stack was dropped onto this pinned app: reorder.
            if (src.isStack) {
                if (!src.acceptDropTarget || !ConfigService.isDockPinned(root.appId)) {
                    drop.accepted = false;
                    return;
                }
                src.acceptDropTarget({ targetAppId: root.appId });
                drop.accept(Qt.MoveAction);
                return;
            }
            if (src.isPinned) {
                if (ConfigService.dockAppIdsMatch(src.appId, root.appId) ||
                    src.pinnedIndex < 0 || src.pinnedIndex === root.pinnedIndex) {
                    drop.accepted = false;
                    return;
                }
                if (src.acceptDropTarget) {
                    src.acceptDropTarget({
                        targetIndex: root.pinnedIndex,
                        targetAppId: root.appId
                    });
                    drop.accept(Qt.MoveAction);
                } else {
                    drop.accepted = false;
                }
            } else if (src.isRunning) {
                if (!ApplicationService.getAppById(src.appId) || ApplicationService.isPinned(src.appId)) {
                    drop.accepted = false;
                    return;
                }
                let targetIdx = root.pinnedIndex;
                const isVert = root.parentWindowRef ? root.parentWindowRef.isVertical : (ConfigService.dockEdge === "left" || ConfigService.dockEdge === "right");
                const pos = isVert ? drop.y : drop.x;
                const span = isVert ? height : width;
                const insertAfter = (span > 0 && pos > span * 0.75);
                if (insertAfter) {
                    targetIdx = targetIdx + 1;
                }
                if (src.acceptDropTarget) {
                    src.acceptDropTarget({
                        targetIndex: targetIdx,
                        targetAppId: root.appId,
                        insertAfter: insertAfter
                    });
                    drop.accept(Qt.MoveAction);
                } else {
                    drop.accepted = false;
                }
            } else {
                drop.accepted = false;
            }
        }
    }

    Item {
        id: dragProxy
        width: root.width
        height: root.height
        Drag.active: root.dragging
        Drag.source: root
        Drag.hotSpot.x: width / 2
        Drag.hotSpot.y: height / 2
        Drag.keys: ["quickshell-dock-item"]
    }

    // DOCK-011: stack fan — an offset card behind the icon marks a group.
    // Declared before iconContainer so it stacks below it; anchored to the
    // icon container so it follows hover/press scale, with the same drag
    // translate so the fan never detaches mid-drag.
    Rectangle {
        id: stackFanCard
        visible: root.isStack
        anchors.centerIn: iconContainer
        anchors.horizontalCenterOffset: root.isVerticalDock ? 3 : 6
        anchors.verticalCenterOffset: root.isVerticalDock ? 6 : 3
        width: root.baseSize
        height: root.baseSize
        radius: Theme.radiusSmall
        color: Theme.alpha(Theme.background, 0.55)
        border.width: 1
        border.color: Theme.alpha(Theme.border, 0.9)
        scale: iconContainer.scale
        transform: Translate {
            x: root.dragging ? dragProxy.x : 0
            y: root.dragging ? dragProxy.y : 0
        }
    }

    // Outward bloom away from the dock edge during parabolic magnification so
    // the dock-facing baseline stays anchored cleanly inside the dock while
    // DockItem's pointer hitbox remains stable. Strictly 0 when magnification
    // or reduced motion is active.
    readonly property real _magnifyLift: (Theme.reducedMotion || root.dragging || !ConfigService.dockMagnification)
        ? 0.0
        : Math.max(0.0, root.targetScale - 1.0) * (root.baseSize * 0.52)
    readonly property real _liftX: root.dockEdge === "left" ? root._magnifyLift : (root.dockEdge === "right" ? -root._magnifyLift : 0.0)
    readonly property real _liftY: root.dockEdge === "bottom" ? -root._magnifyLift : (root.dockEdge === "top" ? root._magnifyLift : 0.0)

    Rectangle {
        id: iconContainer
        anchors.centerIn: parent
        width: root.baseSize
        height: root.baseSize
        radius: Theme.radiusMedium
        color: dockItemMouse.pressed ? Theme.alpha(Theme.primary, 0.28)
             : root.isPopupOpen ? Theme.alpha(Theme.primary, 0.22)
             : (dockItemMouse.containsMouse || root.hoverPreviewOpen) ? Theme.hoverFill
             : (root.isCurrentAppActive ? Theme.alpha(Theme.primary, 0.12) : "transparent")
        border.width: (root.isPopupOpen || root.dropTargeted || root.isCurrentAppActive || root.hoverPreviewOpen) ? 1 : 0
        border.color: root.dropTargeted ? Theme.primary
            : (root.isPopupOpen ? Theme.alpha(Theme.primary, 0.58)
            : (root.hoverPreviewOpen ? Theme.glassBorder : Theme.alpha(Theme.primary, 0.30)))
        scale: root.targetScale

        transform: Translate {
            x: root.dragging ? dragProxy.x : root._liftX
            y: root.dragging ? dragProxy.y : root._liftY
            Behavior on x {
                enabled: !root.dragging
                SmoothedAnimation {
                    velocity: -1
                    duration: Theme.motionDuration(110)
                    reversingMode: SmoothedAnimation.Immediate
                }
            }
            Behavior on y {
                enabled: !root.dragging
                SmoothedAnimation {
                    velocity: -1
                    duration: Theme.motionDuration(110)
                    reversingMode: SmoothedAnimation.Immediate
                }
            }
        }

        Behavior on scale {
            enabled: !clickBounceAnim.running
            SmoothedAnimation {
                velocity: -1
                duration: Theme.motionDuration(110)
                reversingMode: SmoothedAnimation.Immediate
            }
        }
        Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }
        Behavior on border.color { ColorAnimation { duration: Theme.animDurationFast } }

        // Visible keyboard focus indicator
        Rectangle {
            id: focusRing
            anchors.fill: parent
            anchors.margins: -2
            radius: Theme.radiusMedium + 2
            color: "transparent"
            border.width: 2
            border.color: Theme.accent
            visible: root.activeFocus
        }

        SvgIcon {
            anchors.centerIn: parent
            icon: root.appIcon || "application-x-executable"
            fallbackIcon: "application-x-executable"
            size: root.baseSize * 0.78
        }

        // DOCK-009: progress ring — the freedesktop "value" hint of an
        // active progress notification, drawn as an arc around the icon.
        // The value is the exact client-reported number (normalized from
        // 0..1 or percent), never estimated.
        Canvas {
            id: progressRing
            property real progress: (root.badge && typeof root.badge.progress === "number")
                ? root.badge.progress : 0
            anchors.centerIn: parent
            width: root.baseSize + 4
            height: root.baseSize + 4
            antialiasing: true
            opacity: (root.badge && typeof root.badge.progress === "number") ? 1.0 : 0.0
            visible: opacity > 0.0
            Behavior on opacity { NumberAnimation { duration: Theme.animDurationFast } }

            onPaint: {
                const ctx = getContext("2d");
                ctx.reset();
                if (root.badge === null || typeof root.badge.progress !== "number") return;
                const p = Math.max(0, Math.min(1, progressRing.progress));
                const cx = width / 2;
                const cy = height / 2;
                const r = Math.min(cx, cy) - 2;
                ctx.lineWidth = 2.5;
                ctx.strokeStyle = Theme.alpha(Theme.border, 0.7);
                ctx.beginPath();
                ctx.arc(cx, cy, r, 0, Math.PI * 2);
                ctx.stroke();
                if (p > 0) {
                    ctx.strokeStyle = Theme.primary;
                    ctx.beginPath();
                    ctx.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + (Math.PI * 2 * p));
                    ctx.stroke();
                }
            }
            onProgressChanged: progressRing.requestPaint()
            onVisibleChanged: progressRing.requestPaint()
        }

        // DOCK-009: urgency/attention indicator — a critical (freedesktop
        // urgency level 2) active notification pulses on the icon corner.
        Rectangle {
            id: urgencyDot
            visible: root.badge !== null && root.badge.critical
            anchors.top: iconContainer.top
            anchors.left: iconContainer.left
            anchors.topMargin: -4
            anchors.leftMargin: -4
            width: 8
            height: 8
            radius: 4
            color: Theme.error
            border.width: 1
            border.color: Theme.background

            SequentialAnimation on opacity {
                running: urgencyDot.visible
                loops: Animation.Infinite
                NumberAnimation { from: 1.0; to: 0.25; duration: 800; easing.type: Easing.InOutQuad }
                NumberAnimation { from: 0.25; to: 1.0; duration: 800; easing.type: Easing.InOutQuad }
            }
        }

        // DOCK-009: active-notification count badge (exact server state).
        // Takes precedence over the apps-stack member count — a pending
        // notification outranks a group size — and is tinted error-red for
        // critical urgency.
        Badge {
            visible: root.badge !== null && root.badge.count > 0
            anchors.top: iconContainer.top
            anchors.right: iconContainer.right
            anchors.topMargin: -6
            anchors.rightMargin: -6
            count: root.badge ? root.badge.count : 0
            badgeColor: (root.badge && root.badge.critical) ? Theme.error : Theme.primary
        }

        // DOCK-011: member count for app stacks (folder contents are live
        // and unbounded; no count is shown for them). Hidden while a
        // notification badge occupies the corner (see above).
        Badge {
            visible: root.isAppsStack && root.stack.appIds !== undefined && root.stack.appIds.length > 0
                && !(root.badge !== null && root.badge.count > 0)
            anchors.top: iconContainer.top
            anchors.right: iconContainer.right
            anchors.topMargin: -6
            anchors.rightMargin: -6
            count: (root.stack && root.stack.appIds) ? root.stack.appIds.length : 0
            badgeColor: Theme.primary
        }

    }

    // Running / active indicator cluster anchored to the screen-facing edge of
    // DockItem so it glides laterally in lockstep with magTranslate while
    // staying razor-sharp (unbloated by icon magnification scale) across all
    // four dock edges.
    Flow {
        id: runningIndicator
        flow: root.isVerticalDock ? Flow.TopToBottom : Flow.LeftToRight
        anchors.bottom: root.dockEdge === "bottom" ? parent.bottom : undefined
        anchors.top: root.dockEdge === "top" ? parent.top : undefined
        anchors.left: root.dockEdge === "left" ? parent.left : undefined
        anchors.right: root.dockEdge === "right" ? parent.right : undefined
        anchors.horizontalCenter: !root.isVerticalDock ? parent.horizontalCenter : undefined
        anchors.verticalCenter: root.isVerticalDock ? parent.verticalCenter : undefined
        anchors.bottomMargin: root.dockEdge === "bottom" ? -1 : 0
        anchors.topMargin: root.dockEdge === "top" ? -1 : 0
        anchors.leftMargin: root.dockEdge === "left" ? -1 : 0
        anchors.rightMargin: root.dockEdge === "right" ? -1 : 0
        spacing: 3
        visible: root.windowCount > 0 && !root.dragging
        opacity: (root.windowCount > 0 && !root.dragging) ? 1.0 : 0.0
        Behavior on opacity { NumberAnimation { duration: Theme.animDurationFast } }

        readonly property real mainSpan: root.isCurrentAppActive ? 10 : (root.windowCount >= 3 ? 3.5 : (root.windowCount === 2 ? 4.5 : 6))
        readonly property real dotSpan: root.windowCount >= 3 ? 3.5 : 4.5

        // Primary pill/dot
        Rectangle {
            width: root.isVerticalDock ? 3.5 : runningIndicator.mainSpan
            height: root.isVerticalDock ? runningIndicator.mainSpan : 3.5
            radius: 1.75
            color: root.isCurrentAppActive ? Theme.accent : Theme.primary
            opacity: root.isCurrentAppActive ? 1.0 : 0.82
            Behavior on width { NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing } }
            Behavior on height { NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing } }
            Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }
            Behavior on opacity { NumberAnimation { duration: Theme.animDurationFast } }
        }

        // Secondary dot (2+ windows)
        Rectangle {
            width: root.isVerticalDock ? 3.5 : runningIndicator.dotSpan
            height: root.isVerticalDock ? runningIndicator.dotSpan : 3.5
            radius: 1.75
            color: root.isCurrentAppActive ? Theme.accent : Theme.primary
            opacity: root.isCurrentAppActive ? 0.85 : 0.65
            visible: root.windowCount >= 2
        }

        // Tertiary dot (3+ windows)
        Rectangle {
            width: root.isVerticalDock ? 3.5 : 4
            height: root.isVerticalDock ? 4 : 3.5
            radius: 1.75
            color: root.isCurrentAppActive ? Theme.accent : Theme.primary
            opacity: root.isCurrentAppActive ? 0.72 : 0.55
            visible: root.windowCount >= 3
        }
    }

    Tooltip {
        parentWindow: root.parentWindowRef
        anchorItem: iconContainer
        edge: root.dockEdge
        offset: 6
        text: root.isStack
            ? (root.appName + (root.isAppsStack && root.stack.appIds && root.stack.appIds.length > 0
                ? (" (" + root.stack.appIds.length + " Apps)") : ""))
            : (root.appName + (root.windowCount > 1 ? (" (" + root.windowCount + " Windows)") : ""))
        show: root.tooltipActive && dockItemMouse.containsMouse && !dockItemMouse.pressed && !root.dragging && !root.isPopupOpen && !root.hoverPreviewOpen && !(root.parentWindowRef && root.parentWindowRef.hasActivePopup) && !(root.parentWindowRef && root.parentWindowRef.isDragging) && (root.parentWindowRef ? root.parentWindowRef.isRevealed : true)
    }

    // Lazy-loaded Passive Hover Window Preview (single-window & multi-window).
    // Uses a dedicated non-grabbing PopupWindow instance (hoverMode: true ->
    // grabFocus: false) so hover previews never steal keyboard focus and never
    // mutate grabFocus on an already-mapped PopupWindow.
    Loader {
        id: hoverPreviewLoader
        active: root.hoverPreviewOpen
            && !root.isPopupOpen
            && !root.dragging
            && !root.isStack
            && root.windowCount >= 1
            && !PopupService.hasActivePopup
            && (!root.parentWindowRef || (root.parentWindowRef.visible && root.parentWindowRef.isRevealed))
        onLoaded: {
            if (item && typeof item._syncHoverDismiss === "function") {
                item._syncHoverDismiss();
            }
        }
        sourceComponent: WindowChooserPopup {
            parentWindow: root.parentWindowRef || root.Window.window
            anchorItem: iconContainer
            edge: root.dockEdge
            offset: 6
            popupKind: "hover-preview"
            hoverMode: true
            anchorHovered: root.isItemHovered
            appId: root.appId
            filterScreenName: root.filterScreenName
            app: root.app
            onWindowSelected: root.hoverPreviewOpen = false
            onClosed: root.hoverPreviewOpen = false
        }
    }

    // Lazy-loaded Interactive Multi-Window Chooser Popup (click-triggered, grabFocus: true)
    Loader {
        id: chooserLoader
        active: root.chooserOpen && root.windowCount > 1
        sourceComponent: WindowChooserPopup {
            parentWindow: root.parentWindowRef || root.Window.window
            anchorItem: iconContainer
            edge: root.dockEdge
            popupKind: "chooser"
            hoverMode: false
            appId: root.appId
            filterScreenName: root.filterScreenName
            app: root.app
            onWindowSelected: root.chooserOpen = false
            onClosed: root.chooserOpen = false
        }
    }

    // Lazy-loaded Stack Popup (DOCK-011): app grid or folder listing.
    Loader {
        id: stackLoader
        active: root.stackOpen
        sourceComponent: StackPopup {
            parentWindow: root.parentWindowRef || root.Window.window
            anchorItem: iconContainer
            edge: root.dockEdge
            popupKind: "stack"
            stack: root.stack
            onClosed: root.stackOpen = false
        }
    }

    // Lazy-loaded Context Menu Popup (app menu, or the stack menu for stacks)
    Loader {
        id: menuLoader
        active: root.menuOpen
        sourceComponent: root.isStack ? stackMenuComponent : appMenuComponent

        Component {
            id: appMenuComponent
            DockMenu {
                parentWindow: root.parentWindowRef || root.Window.window
                anchorItem: iconContainer
                edge: root.dockEdge
                popupKind: "menu"
                appId: root.appId
                filterScreenName: root.filterScreenName
                app: root.app
                isRunning: root.isRunning
                isPinned: root.isPinned
                onActionTriggered: root.menuOpen = false
                onClosed: root.menuOpen = false
            }
        }

        Component {
            id: stackMenuComponent
            StackMenu {
                parentWindow: root.parentWindowRef || root.Window.window
                anchorItem: iconContainer
                edge: root.dockEdge
                popupKind: "menu"
                stack: root.stack
                onActionTriggered: root.menuOpen = false
                onClosed: root.menuOpen = false
            }
        }
    }

    // DOCK-009: activating the app's icon is attention — its active
    // notifications are dismissed (their dock badges clear with them).
    // Stack activation only opens the popup; members keep their badges
    // until the user actually opens the app.
    function attendToNotifications() {
        if (root.isStack) return;
        const app = root.app || ApplicationService.getAppById(root.appId);
        if (app && app.id) {
            NotificationService.dismissAppNotifications(
                String(app.id).toLowerCase().replace(/\.desktop$/, ""));
        }
    }

    // Primary activation (left click / Enter / Space): launch, toggle window, or window chooser.
    // Stacks toggle their popup (app grid / folder listing).
    function activateItem() {
        if (root.dragging) return false;
        root.hoverPreviewOpen = false;
        clickBounceAnim.restart();
        root.attendToNotifications();
        if (root.isStack) {
            root.menuOpen = false;
            root.chooserOpen = false;
            if (root.parentWindowRef && root.parentWindowRef.activePopupItem && !root.stackOpen) {
                root.parentWindowRef.activePopupItem = null;
            }
            PopupService.toggle(iconContainer, root.stackOpen, v => { root.stackOpen = v; }, "stack");
            return true;
        }
        if (root.windowCount === 0 && root.isRunning) {
            // App runs globally but has no window in the filtered view: never launch a duplicate.
            root.chooserOpen = false;
            PopupService.closeActivePopup();
            const pick = WindowService.pickActivation(root.appId, root.appWindows);
            if (pick.action === "activate") WindowService.activateWindow(pick.id);
        } else if (root.windowCount === 0) {
            root.menuOpen = false;
            root.chooserOpen = false;
            PopupService.closeActivePopup();
            if (root.parentWindowRef && root.parentWindowRef.activePopupItem) {
                root.parentWindowRef.activePopupItem = null;
            }
            if (root.app) {
                ApplicationService.launch(root.app);
            } else {
                ApplicationService.launchAppId(root.appId);
            }
        } else if (root.windowCount === 1) {
            root.menuOpen = false;
            root.chooserOpen = false;
            PopupService.closeActivePopup();
            if (root.parentWindowRef && root.parentWindowRef.activePopupItem) {
                root.parentWindowRef.activePopupItem = null;
            }
            WindowService.toggleWindow(root.appWindows[0].id);
        } else {
            const pick = WindowService.pickActivation(root.appId, root.appWindows);
            if (pick.action === "toggle" && !root.chooserOpen) {
                root.menuOpen = false;
                PopupService.closeActivePopup();
                if (root.parentWindowRef && root.parentWindowRef.activePopupItem) {
                    root.parentWindowRef.activePopupItem = null;
                }
                WindowService.toggleWindow(pick.id);
            } else {
                PopupService.toggle(iconContainer, root.chooserOpen, v => { root.chooserOpen = v; }, "chooser");
            }
        }
        return true;
    }

    function toggleContextMenu() {
        if (root.dragging) return false;
        root.hoverPreviewOpen = false;
        PopupService.toggle(iconContainer, root.menuOpen, v => { root.menuOpen = v; }, "menu");
        return true;
    }

    function launchNewInstance() {
        clickBounceAnim.restart();
        root.hoverPreviewOpen = false;
        root.chooserOpen = false;
        root.menuOpen = false;
        root.attendToNotifications();
        PopupService.closeActivePopup();
        if (root.parentWindowRef && root.parentWindowRef.activePopupItem) {
            root.parentWindowRef.activePopupItem = null;
        }
        ApplicationService.launchAppId(root.appId);
    }

    function currentPopupItem() {
        if (root.menuOpen && menuLoader.item) return menuLoader.item;
        if (root.chooserOpen && chooserLoader.item) return chooserLoader.item;
        if (root.stackOpen && stackLoader.item) return stackLoader.item;
        return null;
    }

    function _focusCurrentPopupFirstAction() {
        if (!root || root._destroyed) return;
        const popup = root.currentPopupItem();
        if (popup && popup.focusFirstKeyboardAction) popup.focusFirstKeyboardAction();
    }

    // Popups are xdg_popups without keyboard grab, so the focused Dock item forwards keys to them.
    function startPopupKeyboardNav() {
        if (root._destroyed) return;
        Qt.callLater(root._focusCurrentPopupFirstAction);
    }

    function handleKeyEvent(event) {
        if (root.isPopupOpen) {
            const popup = root.currentPopupItem();
            if (popup && popup.handleKeyEvent && popup.handleKeyEvent(event)) {
                event.accepted = true;
                return true;
            }
        }
        const win = root.parentWindowRef;
        const canNav = win && typeof win.moveDockFocus === "function";
        const key = event.key;
        if (key === Qt.Key_Return || key === Qt.Key_Enter || key === Qt.Key_Space) {
            event.accepted = true;
            if (!event.isAutoRepeat) {
                root.activateItem();
                if (root.isPopupOpen) root.startPopupKeyboardNav();
            }
        } else if (key === Qt.Key_Menu || (key === Qt.Key_F10 && (event.modifiers & Qt.ShiftModifier))) {
            event.accepted = true;
            if (root.toggleContextMenu() && root.isPopupOpen) root.startPopupKeyboardNav();
        } else if (canNav && ((!root.isVerticalDock && key === Qt.Key_Right) || (root.isVerticalDock && key === Qt.Key_Down))) {
            event.accepted = true;
            win.moveDockFocus(root, 1);
        } else if (canNav && ((!root.isVerticalDock && key === Qt.Key_Left) || (root.isVerticalDock && key === Qt.Key_Up))) {
            event.accepted = true;
            win.moveDockFocus(root, -1);
        } else if (canNav && (key === Qt.Key_Home || key === Qt.Key_End)) {
            event.accepted = true;
            win.focusDockBoundary(key === Qt.Key_End);
        } else if (canNav && typeof win.tabDockFocus === "function" && (key === Qt.Key_Tab || key === Qt.Key_Backtab)) {
            event.accepted = true;
            win.tabDockFocus(root, key === Qt.Key_Tab ? 1 : -1);
        } else if (key === Qt.Key_Escape) {
            event.accepted = true;
            if (win && win.activePopupItem) {
                win.activePopupItem = null;
            } else if (win && typeof win.releaseKeyboardFocus === "function") {
                win.releaseKeyboardFocus();
            } else {
                root.focus = false;
            }
        }
        return event.accepted;
    }

    Keys.onPressed: event => root.handleKeyEvent(event)

    function handleWheel(delta) {
        if (!delta) return false;
        tooltipDwellTimer.stop();
        root.tooltipActive = false;
        if (root.windowCount <= 1) return false;
        return WindowService.cycleAppWindows(root.appId, delta < 0, root.filterScreenName);
    }

    MouseArea {
        id: dockItemMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: root.dragging ? Qt.ClosedHandCursor : Qt.PointingHandCursor
        acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
        drag.target: (!root.dragCancelled && (root.isPinned || root.isRunning)) ? dragProxy : null
        drag.axis: Drag.XAndYAxis
        drag.threshold: 4
        drag.filterChildren: false

        Connections {
            target: dockItemMouse.drag
            function onActiveChanged() {
                if (dockItemMouse.drag.active && !root.dragCancelled) {
                    root.startDrag();
                }
            }
        }

        onPressed: mouse => {
            tooltipDwellTimer.stop();
            root.tooltipActive = false;
            root.suppressClick = false;
            root.acceptedDropInfo = null;
            if (mouse.button === Qt.LeftButton && (root.isPinned || root.isRunning)) {
                root.dragCancelled = false;
                dockItemMouse.drag.target = dragProxy;
            } else {
                root.dragCancelled = true;
                dockItemMouse.drag.target = null;
            }
        }

        onReleased: mouse => {
            if (root.dragging && !root.dragCancelled) {
                root.finishDrag();
            } else {
                root.resetDragVisuals();
            }
        }

        onCanceled: {
            root.cancelDrag();
        }

        onWheel: wheel => {
            if (root.dragging) return;
            const delta = wheel.angleDelta.y !== 0 ? wheel.angleDelta.y : wheel.angleDelta.x;
            if (delta === 0) return;
            wheel.accepted = true;
            root.handleWheel(delta);
        }

        onEntered: {
            if (!root.dragging && !root.isPopupOpen && !PopupService.hasActivePopup && !(root.parentWindowRef && root.parentWindowRef.hasActivePopup) && !(root.parentWindowRef && root.parentWindowRef.isDragging)) {
                tooltipDwellTimer.interval = (root.parentWindowRef && root.parentWindowRef.hasActiveHoverPreview && !root.hoverPreviewOpen) ? 140 : 320;
                tooltipDwellTimer.restart();
            }
        }

        onExited: {
            tooltipDwellTimer.stop();
            root.tooltipActive = false;
        }

        onClicked: mouse => {
            tooltipDwellTimer.stop();
            root.tooltipActive = false;
            if (root.suppressClick || root.dragging || root.dragCancelled && mouse.button === Qt.LeftButton) {
                root.suppressClick = false;
                return;
            }
            if (mouse.button === Qt.RightButton) {
                root.toggleContextMenu();
            } else if (mouse.button === Qt.MiddleButton) {
                root.launchNewInstance();
            } else {
                root.activateItem();
            }
        }
    }
}
