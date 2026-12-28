import QtQuick
import QtQuick.Layouts
import Quickshell
import "../../services"
import "../../components"
import "LivePreviewPolicy.js" as LivePreviewPolicy

AnchoredPopup {
    id: root

    property string appId: ""
    property var app: null
    property bool hoverMode: false
    property bool anchorHovered: false
    passive: root.hoverMode
    grabFocus: !root.hoverMode
    accessibleName: I18n.tr("dock.windowsSuffix", { name: ApplicationService.cleanAppName(root.app ? root.app.name : root.appId) })
    property string filterScreenName: ""
    readonly property var appWindows: WindowService.getFilteredWindowsForApp(root.appId, ConfigService.dockWindowFilter, root.filterScreenName)
    readonly property bool isPointerInside: root.anchorHovered || popupHoverHandler.hovered
    property int _hoverTimerGeneration: 0

    function _syncHoverDismiss() {
        if (LivePreviewPolicy.shouldArmHoverDismiss({
            hoverMode: root.hoverMode,
            visible: root.visible,
            anchorHovered: root.anchorHovered,
            popupHovered: popupHoverHandler.hovered
        })) {
            // Do not reset an already-running countdown so rapid spurious
            // property notifications never extend the finite grace period.
            if (!hoverCloseTimer.running) {
                root._hoverTimerGeneration += 1;
                hoverCloseTimer.armedGeneration = root._hoverTimerGeneration;
                hoverCloseTimer.restart();
            }
        } else {
            root._hoverTimerGeneration += 1;
            hoverCloseTimer.stop();
        }
    }

    onIsPointerInsideChanged: root._syncHoverDismiss()
    onAnchorHoveredChanged: root._syncHoverDismiss()
    onHoverModeChanged: root._syncHoverDismiss()

    // Lazy KDE-native PipeWire preview capability & lifecycle state.
    // Static org.kde.taskmanager / org.kde.pipewire imports stay isolated in
    // NativePipeWireStreamHost.qml so non-KDE/missing-module hosts degrade cleanly.
    property bool _nativeModulesProbed: false
    property bool _nativeModulesAvailable: false
    property Component _nativeHostComponent: null
    property int _probeGeneration: 0

    // Process-wide single-popup stream lease ensures concurrent multi-monitor
    // popups never exceed the global dockLivePreviewMaxStreams cap.
    readonly property string _leaseOwnerId: LivePreviewPolicy.nextLeaseOwnerId()
    property bool _hasStreamLease: false

    property int previewGeneration: 0
    property bool previewSettled: false
    property int _settleTimerGeneration: 0
    property string hoveredWindowUuid: ""
    property real settledContentY: 0

    readonly property string _sessionType: Quickshell.env("XDG_SESSION_TYPE") || ""
    readonly property string _waylandDisplay: Quickshell.env("WAYLAND_DISPLAY") || ""
    readonly property string _rhiBackend: Quickshell.env("QSG_RHI_BACKEND") || ""
    readonly property string _quickBackend: Quickshell.env("QT_QUICK_BACKEND") || ""
    readonly property bool _isSandboxed: (Quickshell.env("FLATPAK_ID") || "").length > 0
        || (Quickshell.env("SNAP") || "").length > 0
        || (Quickshell.env("SNAP_NAME") || "").length > 0
        || (Quickshell.env("container") || "").toLowerCase() === "flatpak"
    readonly property string _runtimeGraphicsApi: {
        const api = chooserLayout.GraphicsInfo.api;
        if (api === GraphicsInfo.OpenGL) return "opengl";
        if (api === GraphicsInfo.Vulkan) return "vulkan";
        if (api === GraphicsInfo.Software) return "software";
        if (api === GraphicsInfo.Null) return "null";
        return "";
    }

    property var capabilityOverride: null

    readonly property var _capabilityCtx: {
        const ov = root.capabilityOverride || {};
        return {
            enabled: ConfigService.dockLivePreviews,
            isLiveKWinSession: ov.isLiveKWinSession !== undefined ? ov.isLiveKWinSession : WindowService.isLiveKWinSession,
            isWayland: ov.isWayland !== undefined ? ov.isWayland : KWinService.isWayland,
            waylandDisplay: ov.waylandDisplay !== undefined ? ov.waylandDisplay : root._waylandDisplay,
            sessionType: ov.sessionType !== undefined ? ov.sessionType : root._sessionType,
            sandboxed: ov.sandboxed !== undefined ? ov.sandboxed : root._isSandboxed,
            rhiBackend: ov.rhiBackend !== undefined ? ov.rhiBackend : root._rhiBackend,
            quickBackend: ov.quickBackend !== undefined ? ov.quickBackend : root._quickBackend,
            graphicsApi: ov.graphicsApi !== undefined ? ov.graphicsApi : root._runtimeGraphicsApi
        };
    }

    readonly property var preProbeCapability: LivePreviewPolicy.evaluateCapability({
        enabled: root._capabilityCtx.enabled,
        isLiveKWinSession: root._capabilityCtx.isLiveKWinSession,
        isWayland: root._capabilityCtx.isWayland,
        waylandDisplay: root._capabilityCtx.waylandDisplay,
        sessionType: root._capabilityCtx.sessionType,
        sandboxed: root._capabilityCtx.sandboxed,
        modulesAvailable: true,
        rhiBackend: root._capabilityCtx.rhiBackend,
        quickBackend: root._capabilityCtx.quickBackend,
        graphicsApi: root._capabilityCtx.graphicsApi
    })

    readonly property var previewCapability: LivePreviewPolicy.evaluateCapability({
        enabled: root._capabilityCtx.enabled,
        isLiveKWinSession: root._capabilityCtx.isLiveKWinSession,
        isWayland: root._capabilityCtx.isWayland,
        waylandDisplay: root._capabilityCtx.waylandDisplay,
        sessionType: root._capabilityCtx.sessionType,
        sandboxed: root._capabilityCtx.sandboxed,
        modulesAvailable: root._nativeModulesAvailable,
        rhiBackend: root._capabilityCtx.rhiBackend,
        quickBackend: root._capabilityCtx.quickBackend,
        graphicsApi: root._capabilityCtx.graphicsApi
    })

    readonly property bool livePreviewsEnabled: root.previewCapability.supported
        && root._nativeHostComponent !== null

    readonly property var streamPlan: {
        void(WindowService.windowStateRevision);
        return LivePreviewPolicy.planActiveStreams(root.appWindows, {
            enabled: root.livePreviewsEnabled,
            popupVisible: root.visible,
            settled: root.previewSettled,
            hasLease: root._hasStreamLease,
            generation: root.previewGeneration,
            maxStreams: ConfigService.dockLivePreviewMaxStreams,
            windowStates: WindowService.windowStates,
            hoveredUuid: root.hoveredWindowUuid,
            viewport: root.livePreviewsEnabled ? {
                contentY: root.settledContentY,
                viewportHeight: windowListView.height,
                itemHeight: 170,
                spacing: 6
            } : null
        });
    }

    readonly property int maxWindowListHeight: {
        const scr = root.parentWindow ? root.parentWindow.screen : null;
        if (scr && scr.height > 0) {
            return Math.min(460, Math.max(200, Math.floor(scr.height * 0.62)));
        }
        return 460;
    }

    signal windowSelected()

    backgroundOpacity: ConfigService.menusOpacity
    uiScale: ConfigService.menusScale
    implicitWidth: root.clampPopupWidth(root.sp(
        root.livePreviewsEnabled
            ? ((root.hoverMode && root.appWindows.length <= 1) ? 286 : 308)
            : 268,
        220
    ))
    implicitHeight: root.clampPopupHeight(chooserLayout.implicitHeight + root.sp(20, 14))

    ListModel {
        id: windowListModel
    }

    function syncWindowListModel() {
        const fallbackTitle = ApplicationService.cleanAppName(root.app ? root.app.name : root.appId);
        const fallbackIcon = (root.app && root.app.icon) ? root.app.icon : "window-duplicate";
        const nextEntries = LivePreviewPolicy.normalizeWindowEntries(root.appWindows, fallbackTitle, fallbackIcon);
        const currentKeys = [];
        for (let i = 0; i < windowListModel.count; i++) {
            currentKeys.push(windowListModel.get(i).rowKey);
        }
        const ops = LivePreviewPolicy.diffWindowEntries(currentKeys, nextEntries);
        for (let k = 0; k < ops.length; k++) {
            const step = ops[k];
            if (step.op === "remove") {
                windowListModel.remove(step.index, 1);
            } else if (step.op === "move") {
                windowListModel.move(step.from, step.to, 1);
            } else if (step.op === "insert") {
                windowListModel.insert(step.index, step.entry);
            } else if (step.op === "update") {
                const row = windowListModel.get(step.index);
                const e = step.entry;
                if (row.rawId !== e.rawId) windowListModel.setProperty(step.index, "rawId", e.rawId);
                if (row.canonicalUuid !== e.canonicalUuid) windowListModel.setProperty(step.index, "canonicalUuid", e.canonicalUuid);
                if (row.windowTitle !== e.windowTitle) windowListModel.setProperty(step.index, "windowTitle", e.windowTitle);
                if (row.windowIcon !== e.windowIcon) windowListModel.setProperty(step.index, "windowIcon", e.windowIcon);
            }
        }
        if (root.hoveredWindowUuid.length > 0) {
            let stillPresent = false;
            for (let j = 0; j < nextEntries.length; j++) {
                if (nextEntries[j].canonicalUuid === root.hoveredWindowUuid) {
                    stillPresent = true;
                    break;
                }
            }
            if (!stillPresent) root.hoveredWindowUuid = "";
        }
    }

    function _releaseNativeHostComponent() {
        root._probeGeneration += 1;
        if (root._nativeHostComponent) {
            root._nativeHostComponent.destroy();
            root._nativeHostComponent = null;
        }
        root._nativeModulesAvailable = false;
        root._nativeModulesProbed = false;
    }

    function ensureNativeHostProbe() {
        if (!root.preProbeCapability.supported) {
            return;
        }
        if (root._nativeModulesProbed) {
            return;
        }
        root._nativeModulesProbed = true;
        root._probeGeneration += 1;
        const probeGen = root._probeGeneration;
        const comp = Qt.createComponent(Qt.resolvedUrl("NativePipeWireStreamHost.qml"), Component.PreferSynchronous);
        if (!comp) {
            root._nativeModulesAvailable = false;
            return;
        }
        const finalizeProbe = function() {
            if (probeGen !== root._probeGeneration) {
                comp.destroy();
                return;
            }
            if (comp.status === Component.Ready) {
                root._nativeHostComponent = comp;
                root._nativeModulesAvailable = true;
            } else if (comp.status === Component.Error) {
                root._nativeHostComponent = null;
                root._nativeModulesAvailable = false;
                comp.destroy();
            }
        };
        if (comp.status === Component.Loading) {
            comp.statusChanged.connect(finalizeProbe);
        } else {
            finalizeProbe();
        }
    }

    function _onLeaseRevoked() {
        root._hasStreamLease = false;
        previewSettleTimer.stop();
        scrollSettleTimer.stop();
        root.previewGeneration += 1;
        root.previewSettled = false;
        root._settleTimerGeneration = 0;
        root.hoveredWindowUuid = "";
    }

    function teardownPreviewStreams() {
        // Never stop hoverCloseTimer here: schedulePreviewActivation() calls
        // teardownPreviewStreams() when livePreviewsEnabled flips during probe
        // completion while the popup is already visible, and stopping the close
        // timer there silently aborts an in-flight hover dismissal.
        previewSettleTimer.stop();
        scrollSettleTimer.stop();
        root._hasStreamLease = false;
        LivePreviewPolicy.releaseStreamLease(root._leaseOwnerId);
        root.previewGeneration += 1;
        root.previewSettled = false;
        root._settleTimerGeneration = 0;
        root.hoveredWindowUuid = "";
    }

    function schedulePreviewActivation() {
        root.teardownPreviewStreams();
        windowListView.contentY = 0;
        root.settledContentY = 0;
        if (!root.visible) {
            return;
        }
        root.ensureNativeHostProbe();
        if (!root.livePreviewsEnabled) {
            return;
        }
        LivePreviewPolicy.claimStreamLease(root._leaseOwnerId, root._onLeaseRevoked);
        root._hasStreamLease = true;
        root._settleTimerGeneration = root.previewGeneration;
        previewSettleTimer.restart();
    }

    function scrollToKeyboardTarget(target) {
        if (!target || !windowListView || !windowListColumn) return;
        let row = target;
        while (row && row.parent && row.parent !== windowListColumn) {
            row = row.parent;
        }
        if (!row || row.parent !== windowListColumn) return;
        const nextY = LivePreviewPolicy.ensureRowVisibleContentY(
            windowListView.contentY,
            windowListView.height,
            windowListView.contentHeight,
            row.y,
            row.height
        );
        if (Math.abs(nextY - windowListView.contentY) > 0.5) {
            windowListView.contentY = nextY;
            root.settledContentY = nextY;
            scrollSettleTimer.stop();
        }
        if (row.canonicalUuid && row.canonicalUuid.length > 0) {
            root.hoveredWindowUuid = row.canonicalUuid;
        }
    }

    onKeyboardTargetChanged: root.scrollToKeyboardTarget(root.keyboardTarget)

    onAppWindowsChanged: {
        root.syncWindowListModel();
        if (root.hoverMode && root.visible && root.appWindows.length === 0) {
            root.close();
        }
    }
    onAppChanged: root.syncWindowListModel()
    onFilterScreenNameChanged: root.syncWindowListModel()
    onVisibleChanged: {
        root.schedulePreviewActivation();
        root._syncHoverDismiss();
    }
    onAppIdChanged: {
        root._hoverTimerGeneration += 1;
        hoverCloseTimer.stop();
        root.syncWindowListModel();
        root.schedulePreviewActivation();
        root._syncHoverDismiss();
    }
    onPreProbeCapabilityChanged: {
        if (root.visible && root.preProbeCapability.supported && !root._nativeModulesProbed) {
            root.schedulePreviewActivation();
        } else if (!root.preProbeCapability.supported) {
            root.teardownPreviewStreams();
        }
    }
    onLivePreviewsEnabledChanged: {
        if (root.visible && root.livePreviewsEnabled && !root.previewSettled && !previewSettleTimer.running) {
            root.schedulePreviewActivation();
        } else if (!root.livePreviewsEnabled) {
            root.teardownPreviewStreams();
        }
    }
    onClosed: {
        hoverCloseTimer.stop();
        root.teardownPreviewStreams();
    }

    Component.onCompleted: {
        root.syncWindowListModel();
        if (root.visible) {
            root.schedulePreviewActivation();
        }
        // AnchoredPopup initializes visible: true, so onVisibleChanged does
        // not fire on initial creation. Sync immediately so a preview opened
        // right as the pointer leaves the icon still arms hoverCloseTimer.
        root._syncHoverDismiss();
    }

    Component.onDestruction: {
        hoverCloseTimer.stop();
        root.teardownPreviewStreams();
        root._releaseNativeHostComponent();
    }

    // Grace timer for passive hover previews: keeps the preview alive while
    // moving the pointer across the gap between dock icon and preview card,
    // and closes cleanly once the pointer leaves both surfaces.
    Timer {
        id: hoverCloseTimer
        property int armedGeneration: 0
        interval: 260
        repeat: false
        onTriggered: {
            if (hoverCloseTimer.armedGeneration !== root._hoverTimerGeneration) return;
            if (root.hoverMode && root.visible && !root.isPointerInside) {
                root.close();
            }
        }
    }

    Timer {
        id: previewSettleTimer
        interval: LivePreviewPolicy.DEFAULT_DEBOUNCE_MS
        repeat: false
        onTriggered: {
            if (!root.visible || !root.livePreviewsEnabled || !root._hasStreamLease) {
                return;
            }
            if (root._settleTimerGeneration !== root.previewGeneration) {
                return;
            }
            root.settledContentY = windowListView.contentY;
            root.previewSettled = true;
        }
    }

    // Scroll-settle debounce: avoids spawning/destroying intermediate PipeWire
    // streams while the user scrolls rapidly across large (8–16+) window lists.
    Timer {
        id: scrollSettleTimer
        interval: LivePreviewPolicy.DEFAULT_SCROLL_SETTLE_MS
        repeat: false
        onTriggered: {
            if (!root.visible || !root.livePreviewsEnabled || !root.previewSettled) return;
            root.settledContentY = windowListView.contentY;
        }
    }

    // Non-MouseArea pointer tracker so hovering the preview card keeps a
    // passive hover preview open while preserving the exact MouseArea count.
    HoverHandler {
        id: popupHoverHandler
        onHoveredChanged: root._syncHoverDismiss()
    }

    ColumnLayout {
        id: chooserLayout
        anchors.fill: parent
        anchors.margins: 10
        spacing: 6

        // App Header
        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 2
            Layout.rightMargin: 2
            Layout.bottomMargin: 2
            spacing: 8

            Rectangle {
                implicitWidth: 26
                implicitHeight: 26
                radius: Theme.radiusSmall
                color: Theme.subtleFill
                border.width: 1
                border.color: Theme.glassBorder

                SvgIcon {
                    anchors.centerIn: parent
                    icon: root.app ? root.app.icon : root.appId
                    fallbackIcon: "application-x-executable"
                    size: 16
                }
            }

            Text {
                text: ApplicationService.cleanAppName(root.app ? root.app.name : root.appId)
                color: Theme.foreground
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeMedium
                font.weight: Font.DemiBold
                elide: Text.ElideRight
                Layout.fillWidth: true
            }

            Badge {
                text: I18n.trn("dock.windowCountOne", "dock.windowCountMany", root.appWindows.length)
                badgeColor: Theme.primary
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: Theme.divider
        }

        // Active Windows List (height-capped Flickable for large grouped window sets)
        Flickable {
            id: windowListView
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(windowListColumn.implicitHeight, root.maxWindowListHeight)
            contentWidth: width
            contentHeight: windowListColumn.implicitHeight
            clip: true
            interactive: contentHeight > height
            boundsBehavior: Flickable.StopAtBounds
            onContentYChanged: {
                if (!root.visible || !root.livePreviewsEnabled) {
                    root.settledContentY = contentY;
                } else if (!root.previewSettled) {
                    root.settledContentY = contentY;
                } else {
                    scrollSettleTimer.restart();
                }
            }

            // Subtle non-interactive scrollbar indicator for large multi-window lists
            Rectangle {
                id: scrollIndicatorThumb
                z: 20
                visible: windowListView.contentHeight > windowListView.height && windowListView.height > 0
                readonly property real thumbH: windowListView.contentHeight > 0
                    ? Math.max(24, (windowListView.height / windowListView.contentHeight) * windowListView.height)
                    : 0
                readonly property real maxScroll: Math.max(1, windowListView.contentHeight - windowListView.height)
                x: Math.max(0, windowListView.width - 4)
                y: windowListView.contentY + (Math.max(0, Math.min(windowListView.contentY, maxScroll)) / maxScroll) * Math.max(0, windowListView.height - thumbH)
                width: 3
                height: thumbH
                radius: 1.5
                color: Theme.alpha(Theme.foregroundMuted, 0.45)
            }

            ColumnLayout {
                id: windowListColumn
                width: windowListView.width
                spacing: root.livePreviewsEnabled ? 6 : 4

                Repeater {
                    model: windowListModel

                    Rectangle {
                        id: winRow
                        required property int index
                        required property string rawId
                        required property string canonicalUuid
                        required property string windowTitle
                        required property string windowIcon
                        readonly property string windowId: rawId
                        readonly property bool canClose: WindowService.canCloseWindow(windowId)
                        readonly property var windowState: (WindowService.windowStateRevision >= 0
                            && canonicalUuid.length > 0
                            && WindowService.windowStates)
                            ? WindowService.windowStates[canonicalUuid]
                            : null
                        readonly property bool isMinimized: !!(windowState && windowState.minimized)
                        readonly property bool isMaximized: !!(windowState && windowState.maximized)
                        readonly property bool isActiveWindow: WindowService.activeWindowId.length > 0
                            && (WindowService.cleanWindowId(windowId) === WindowService.activeWindowId
                                || (canonicalUuid.length > 0 && canonicalUuid === WindowService.activeWindowId))
                        readonly property bool isOtherDesktop: {
                            if (!windowState || windowState.onAllDesktops) return false;
                            const curDesk = KWinService.currentDesktopId;
                            if (!curDesk) return false;
                            const desks = windowState.desktops;
                            if (!Array.isArray(desks) || desks.length === 0) return false;
                            return desks.indexOf(curDesk) === -1;
                        }
                        readonly property var previewSlot: LivePreviewPolicy.slotForDelegate(root.streamPlan, winRow.index, winRow.windowId)
                        readonly property bool slotAllocated: winRow.previewSlot !== null
                        readonly property bool isOffscreen: LivePreviewPolicy.isDelegateOffscreen(root.streamPlan, winRow.index)

                        Layout.fillWidth: true
                        implicitHeight: root.livePreviewsEnabled ? 170 : 34
                        radius: root.livePreviewsEnabled ? Theme.radiusMedium : Theme.radiusSmall
                        color: winMouse.containsMouse
                            ? Theme.hoverFill
                            : (winRow.isActiveWindow
                                ? Theme.alpha(Theme.primary, 0.14)
                                : (root.livePreviewsEnabled ? Theme.subtleFill : "transparent"))
                        border.width: (winRow.isActiveWindow || root.livePreviewsEnabled) ? 1 : 0
                        border.color: winRow.isActiveWindow
                            ? Theme.alpha(Theme.primary, 0.65)
                            : (winMouse.containsMouse ? Theme.alpha(Theme.primary, 0.35) : Theme.divider)
                        Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }
                        Behavior on border.color { ColorAnimation { duration: Theme.animDurationFast } }

                        ColumnLayout {
                            anchors.fill: parent
                            spacing: 0

                            RowLayout {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 34
                                Layout.leftMargin: 10
                                Layout.rightMargin: 34
                                spacing: 7

                                Rectangle {
                                    visible: winRow.isActiveWindow
                                    implicitWidth: 6
                                    implicitHeight: 6
                                    radius: 3
                                    color: Theme.accent
                                }

                                SvgIcon {
                                    icon: winRow.windowIcon
                                    fallbackIcon: "window-duplicate"
                                    size: 15
                                    color: winRow.isMinimized ? Theme.foregroundMuted : Theme.accent
                                }

                                Text {
                                    text: winRow.windowTitle
                                    color: winRow.isMinimized ? Theme.foregroundMuted : Theme.foreground
                                    font.family: Theme.fontFamily
                                    font.pixelSize: Theme.fontSizeSmall
                                    font.weight: winRow.isActiveWindow ? Font.DemiBold : Font.Medium
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                            }

                            WindowPreviewSurface {
                                visible: root.livePreviewsEnabled
                                Layout.fillWidth: true
                                Layout.preferredHeight: root.livePreviewsEnabled ? 124 : 0
                                Layout.leftMargin: 6
                                Layout.rightMargin: 6
                                Layout.bottomMargin: 6
                                windowUuid: winRow.canonicalUuid
                                active: root.visible && root.livePreviewsEnabled && root.previewSettled && root._hasStreamLease && winRow.slotAllocated
                                generation: root.previewGeneration
                                capabilitySupported: root.previewCapability.supported
                                allowDmaBuf: root.previewCapability.allowDmaBuf
                                settled: root.previewSettled
                                slotAllocated: winRow.slotAllocated
                                offscreen: winRow.isOffscreen
                                minimized: winRow.isMinimized
                                maximized: winRow.isMaximized
                                otherDesktop: winRow.isOtherDesktop
                                fallbackIcon: winRow.windowIcon
                                nativeHostComponent: root._nativeHostComponent
                            }
                        }

                        MouseArea {
                            id: winMouse
                            Accessible.role: Accessible.MenuItem
                            Accessible.name: I18n.tr("dock.activateWindow", { title: winRow.windowTitle })
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onContainsMouseChanged: {
                                if (containsMouse && winRow.canonicalUuid.length > 0) {
                                    root.hoveredWindowUuid = winRow.canonicalUuid;
                                } else if (root.hoveredWindowUuid === winRow.canonicalUuid) {
                                    root.hoveredWindowUuid = "";
                                }
                            }
                            onClicked: {
                                WindowService.activateWindow(winRow.windowId);
                                root.windowSelected();
                            }
                        }

                        Rectangle {
                            id: chooserCloseBtn
                            anchors.top: parent.top
                            anchors.right: parent.right
                            anchors.topMargin: 6
                            anchors.rightMargin: 6
                            implicitWidth: 22
                            implicitHeight: 22
                            radius: Theme.radiusSmall
                            opacity: winRow.canClose ? 1.0 : 0.45
                            color: (winRow.canClose && chooserCloseMouse.containsMouse) ? Theme.alpha(Theme.error, 0.22) : "transparent"
                            Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }

                            SvgIcon {
                                anchors.centerIn: parent
                                icon: "window-close"
                                size: 13
                                color: (winRow.canClose && chooserCloseMouse.containsMouse) ? Theme.error : (winRow.canClose ? Theme.foreground : Theme.foregroundMuted)
                            }

                            MouseArea {
                                id: chooserCloseMouse
                                Accessible.role: Accessible.MenuItem
                                Accessible.name: I18n.tr("dock.closeWindow")
                                anchors.fill: parent
                                enabled: winRow.canClose
                                hoverEnabled: true
                                cursorShape: winRow.canClose ? Qt.PointingHandCursor : Qt.ArrowCursor
                                onClicked: {
                                    if (WindowService.closeWindow(winRow.windowId)) {
                                        root.windowSelected();
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        Rectangle {
            visible: !root.hoverMode || root.appWindows.length > 1
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: Theme.divider
        }

        // Action: New Window
        Rectangle {
            visible: !root.hoverMode || root.appWindows.length > 1
            Layout.fillWidth: true
            implicitHeight: 28
            radius: Theme.radiusSmall
            color: newWinMouse.containsMouse ? Theme.hoverFill : "transparent"
            Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 8
                anchors.rightMargin: 8
                spacing: 8

                SvgIcon {
                    icon: "list-add"
                    size: 14
                    color: Theme.foreground
                }

                Text {
                    text: I18n.tr("dock.newWindow")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                }
            }

            MouseArea {
                id: newWinMouse
                Accessible.role: Accessible.MenuItem
                Accessible.name: I18n.tr("dock.newWindow")
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: {
                    ApplicationService.launchAppId(root.appId);
                    root.windowSelected();
                }
            }
        }
    }
}
