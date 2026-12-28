import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "LivePreviewPolicy.js" as LivePreviewPolicy

// Presentation surface for a single dock window preview slot.
// Contains no MouseArea (preserves WindowChooserPopup's exact keyboard/accessible
// MouseArea contract) and no static KDE PipeWire/TaskManager imports.
Rectangle {
    id: root

    property string windowUuid: ""
    property bool active: false
    property int generation: 0
    property bool capabilitySupported: false
    property bool allowDmaBuf: true
    property bool settled: false
    property bool slotAllocated: false
    property bool offscreen: false
    property bool minimized: false
    property bool maximized: false
    property bool otherDesktop: false
    property string fallbackIcon: "window-duplicate"
    property Component nativeHostComponent: null

    property int _boundGeneration: -1
    property string _boundUuid: ""
    property bool _timedOut: false
    property bool _failed: false

    readonly property var _hostItem: streamHostLoader.item
    readonly property string canonicalUuid: LivePreviewPolicy.canonicalWindowUuid(root.windowUuid)
    readonly property bool generationMatches: root._boundGeneration === root.generation
        && root._boundUuid === root.canonicalUuid
    readonly property bool streamRequested: root.active
        && root.capabilitySupported
        && root.slotAllocated
        && root.canonicalUuid.length > 0
        && root.nativeHostComponent !== null
        && !root._timedOut
        && !root._failed

    readonly property int nodeId: root._hostItem ? Number(root._hostItem.nodeId) : 0
    readonly property size streamSize: root._hostItem ? root._hostItem.streamSize : Qt.size(0, 0)
    readonly property bool usingDmaBuf: root._hostItem ? Boolean(root._hostItem.usingDmaBuf) : false
    readonly property bool hostReady: root._hostItem ? Boolean(root._hostItem.ready) : false
    readonly property bool hostHadLiveFrame: root._hostItem ? Boolean(root._hostItem.hadLiveFrame) : false
    readonly property bool hostError: root._hostItem ? Boolean(root._hostItem.hasError) : false
    readonly property bool hostClosed: root._hostItem ? Boolean(root._hostItem.streamClosed) : false
    readonly property int hostStreamState: root._hostItem
        ? Number(root._hostItem.streamState)
        : LivePreviewPolicy.STREAM_STATE_UNCONNECTED

    readonly property string previewState: LivePreviewPolicy.resolveSlotState({
        capabilitySupported: root.capabilitySupported,
        settled: root.settled,
        slotAllocated: root.slotAllocated,
        offscreen: root.offscreen,
        streamRequested: root.streamRequested,
        nodeId: root.nodeId,
        ready: root.hostReady,
        hadLiveFrame: root.hostHadLiveFrame,
        streamState: root._hostItem ? root.hostStreamState : null,
        streamClosed: root.hostClosed,
        streamWidth: root.streamSize.width,
        streamHeight: root.streamSize.height,
        timedOut: root._timedOut,
        failed: root._failed || root.hostError,
        minimized: root.minimized,
        generationMatches: root.generationMatches
    })
    readonly property bool isLive: root.previewState === "live"
    readonly property string fallbackLabel: LivePreviewPolicy.fallbackLabelForState(root.previewState, root.minimized)
    readonly property string liveStatusPill: root.minimized
        ? I18n.tr("dock.previewMinimized")
        : (root.otherDesktop ? I18n.tr("dock.previewOtherDesktop") : (root.maximized ? I18n.tr("dock.previewMaximized") : ""))

    radius: Theme.radiusSmall
    color: Theme.panelFill
    border.width: 1
    border.color: Theme.glassBorder
    clip: true

    function syncBinding() {
        root._boundGeneration = root.generation;
        root._boundUuid = root.canonicalUuid;
        root._timedOut = false;
        root._failed = false;
        if (root.streamRequested && !root.hostReady) {
            frameTimeoutTimer.restart();
        } else {
            frameTimeoutTimer.stop();
        }
    }

    onWindowUuidChanged: root.syncBinding()
    onGenerationChanged: root.syncBinding()
    onActiveChanged: root.syncBinding()
    onSlotAllocatedChanged: root.syncBinding()
    onCapabilitySupportedChanged: root.syncBinding()
    onNativeHostComponentChanged: root.syncBinding()
    onStreamRequestedChanged: {
        // Authoritative watchdog trigger: avoids QML binding-evaluation ordering
        // where onActiveChanged/onSlotAllocatedChanged fire before `streamRequested`
        // has updated to true.
        if (root.streamRequested && !root.hostReady) {
            frameTimeoutTimer.restart();
        } else if (!root.streamRequested) {
            frameTimeoutTimer.stop();
        }
    }
    onHostReadyChanged: {
        if (root.hostReady) {
            frameTimeoutTimer.stop();
        } else if (root.streamRequested && !root._timedOut && !root._failed && !root.hostClosed) {
            frameTimeoutTimer.restart();
        }
    }
    onHostErrorChanged: {
        if (root.hostError && LivePreviewPolicy.acceptCallback(root._boundGeneration, root.generation, root._boundUuid, root.canonicalUuid)) {
            root._failed = true;
            frameTimeoutTimer.stop();
        }
    }
    onHostClosedChanged: {
        if (root.hostClosed && LivePreviewPolicy.acceptCallback(root._boundGeneration, root.generation, root._boundUuid, root.canonicalUuid)) {
            root._failed = true;
            frameTimeoutTimer.stop();
        }
    }
    onHostStreamStateChanged: {
        if (root.hostStreamState === LivePreviewPolicy.STREAM_STATE_PAUSED
                && root.hostHadLiveFrame
                && root.streamRequested && !root._timedOut && !root._failed) {
            frameTimeoutTimer.restart();
        }
    }

    Component.onCompleted: root.syncBinding()
    Component.onDestruction: {
        frameTimeoutTimer.stop();
        root._boundGeneration = -1;
        root._boundUuid = "";
    }

    // Bounded frame-readiness watchdog: if KWin refuses the stream (e.g. <6.8
    // or sandboxed), PipeWire is unavailable, or an XWayland minimized/unpainted/
    // excluded window yields no live frame, release the host and fall back cleanly.
    Timer {
        id: frameTimeoutTimer
        interval: LivePreviewPolicy.DEFAULT_FRAME_TIMEOUT_MS
        repeat: false
        onTriggered: {
            if (!LivePreviewPolicy.acceptCallback(root._boundGeneration, root.generation, root._boundUuid, root.canonicalUuid)) {
                return;
            }
            if (!root.hostReady) {
                root._timedOut = true;
            }
        }
    }

    // Native KDE PipeWire stream host (lazy, torn down immediately on close/timeout/error).
    // IMPORTANT: Keep visible:true and opacity:1.0 while active so Qt Quick always runs
    // PipeWireSourceItem::updatePaintNode() (setting visible:false or opacity:0 suppresses
    // updatePaintNode and prevents PipeWireSourceItem from uploading the first frame and
    // transitioning ready -> true). The fallback curtain below covers the slot until isLive.
    Loader {
        id: streamHostLoader
        anchors.fill: parent
        anchors.margins: 2
        active: root.streamRequested
        sourceComponent: root.nativeHostComponent

        onLoaded: {
            const host = root._hostItem;
            if (!host) return;
            host.allowDmaBuf = Qt.binding(function() { return root.allowDmaBuf; });
            host.windowUuid = Qt.binding(function() { return root.canonicalUuid; });
            host.active = Qt.binding(function() { return root.streamRequested; });
        }

        onStatusChanged: {
            if (status === Loader.Error) {
                root._failed = true;
                frameTimeoutTimer.stop();
            }
        }
    }

    // Honest static fallback curtain (covers streamHostLoader until a real compositor
    // frame arrives, or remains transparent when no live stream is active so it does
    // not stack extra opacity on top of the preview slot frame).
    Rectangle {
        id: fallbackCurtain
        anchors.fill: parent
        anchors.margins: 1
        radius: Math.max(0, root.radius - 1)
        color: root.streamRequested ? Theme.alpha(Theme.background, Theme.isDarkTheme ? 0.42 : 0.48) : "transparent"
        visible: opacity > 0.01
        opacity: root.isLive ? 0.0 : 1.0
        Behavior on opacity { NumberAnimation { duration: Theme.animDurationFast } }

        ColumnLayout {
            anchors.centerIn: parent
            spacing: 6

            SvgIcon {
                Layout.alignment: Qt.AlignHCenter
                icon: root.fallbackIcon
                fallbackIcon: "window-duplicate"
                size: 32
                color: root.minimized ? Theme.foregroundMuted : Theme.accent
            }

            Text {
                Layout.alignment: Qt.AlignHCenter
                visible: root.fallbackLabel.length > 0
                text: root.fallbackLabel
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Math.max(10, Theme.fontSizeSmall - 2)
            }
        }
    }

    // Honest status badge for live minimized / other-desktop windows (no MouseArea).
    Rectangle {
        id: liveStatusBadge
        visible: root.isLive && root.liveStatusPill.length > 0
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 6
        radius: height / 2
        color: Theme.alpha(Theme.background, 0.78)
        border.width: 1
        border.color: Theme.glassBorder
        implicitWidth: statusPillText.implicitWidth + 12
        implicitHeight: statusPillText.implicitHeight + 5

        Text {
            id: statusPillText
            anchors.centerIn: parent
            text: root.liveStatusPill
            color: Theme.foreground
            font.family: Theme.fontFamily
            font.pixelSize: Math.max(9, Theme.fontSizeSmall - 2)
            font.weight: Font.Medium
        }
    }
}
