import QtQuick
import org.kde.taskmanager as TaskManager
import org.kde.pipewire as PipeWire

// Isolated KDE-native stream adapter loaded dynamically by WindowPreviewSurface.
// Keeps org.kde.taskmanager and org.kde.pipewire imports out of WindowChooserPopup
// so missing Plasma/PipeWire QML modules degrade cleanly to static icon fallbacks.
//
// Lifecycle invariants (verified against plasma-workspace 6.8.3 + kpipewire 6.8.3):
//   1. ScreencastingRequest activates only while `active && windowUuid.length > 0`.
//   2. PipeWireSourceItem is created inside an inner Loader gated on `scRequest.nodeId > 0`:
//      - Guarantees teardown when KWin emits `closed` (`nodeId` -> 0), avoiding
//        KPipeWire's stuck `objectSerial` sentinel (`quint64(-1)` cannot be
//        represented accurately in QML JS Number).
//      - Tracks `_hadNode` -> `_streamClosed` so KWin-initiated close after a
//        valid node tears down immediately instead of stalling until watchdog timeout.
//      - Always binds `nodeId` alongside `objectSerial` (when v6 serial > 0) so
//        `PipeWireSourceItem::componentComplete()` (which checks `d->m_nodeId != 0`)
//        triggers `refresh()` exactly once and selects `objectSerial` inside
//        `refresh()`.
//   3. Strictly requires StreamState.Streaming + ready + positive dimensions
//      before reporting `ready: true` (prevents paused/stale textures from
//      masquerading as live frames).
Item {
    id: root

    property string windowUuid: ""
    property bool active: false
    property bool allowDmaBuf: true
    property PipeWire.PipeWireSourceItem _streamItem: null
    property bool _hadNode: false
    property bool _streamClosed: false
    property bool _hadLiveFrame: false

    readonly property int nodeId: scRequest.nodeId
    readonly property var objectSerial: scRequest.objectSerial
    readonly property size streamSize: root._streamItem ? root._streamItem.streamSize : Qt.size(0, 0)
    readonly property rect paintedRect: root._streamItem ? root._streamItem.paintedRect : Qt.rect(0, 0, 0, 0)
    readonly property bool usingDmaBuf: root._streamItem ? root._streamItem.usingDmaBuf : false
    readonly property int streamState: root._streamItem
        ? root._streamItem.state
        : PipeWire.PipeWireSourceItem.StreamState.Unconnected
    readonly property string streamError: root._streamItem ? root._streamItem.error() : ""
    readonly property bool streamClosed: root._streamClosed
    readonly property bool hadLiveFrame: root._hadLiveFrame
    readonly property bool hasError: root._streamItem
        ? (root._streamItem.state === PipeWire.PipeWireSourceItem.StreamState.Error
            || root.streamError.length > 0)
        : false
    // Strictly require active Streaming state, first frame, and positive dimensions.
    readonly property bool ready: root._streamItem !== null
        && pipewireLoader.item !== null
        && !root._streamClosed
        && root._streamItem.state === PipeWire.PipeWireSourceItem.StreamState.Streaming
        && root._streamItem.ready
        && root._streamItem.streamSize.width > 0
        && root._streamItem.streamSize.height > 0
        && scRequest.nodeId > 0

    onReadyChanged: {
        if (root.ready) root._hadLiveFrame = true;
    }

    onWindowUuidChanged: {
        root._hadNode = false;
        root._streamClosed = false;
        root._hadLiveFrame = false;
    }

    onActiveChanged: {
        if (!root.active) {
            root._hadNode = false;
            root._streamClosed = false;
            root._hadLiveFrame = false;
        }
    }

    TaskManager.ScreencastingRequest {
        id: scRequest
        uuid: (root.active && !root._streamClosed) ? root.windowUuid : ""

        onNodeIdChanged: {
            if (scRequest.nodeId > 0) {
                root._hadNode = true;
                root._streamClosed = false;
            } else if (root._hadNode && root.active && root.windowUuid.length > 0) {
                // KWin emitted `closed` after previously creating a stream node.
                // Mark closed immediately so WindowPreviewSurface tears down
                // this host rather than hanging until the watchdog expires.
                root._streamClosed = true;
            }
        }
    }

    Loader {
        id: pipewireLoader
        anchors.fill: parent
        active: root.active && root.windowUuid.length > 0 && scRequest.nodeId > 0 && !root._streamClosed && scRequest.uuid === root.windowUuid
        sourceComponent: scRequest.objectSerial > 0 ? serialStreamComponent : nodeIdStreamComponent
    }

    Component {
        id: serialStreamComponent
        PipeWire.PipeWireSourceItem {
            id: serialPwItem
            anchors.fill: parent
            smooth: true
            allowDmaBuf: root.allowDmaBuf
            nodeId: scRequest.nodeId
            objectSerial: scRequest.objectSerial
            Component.onCompleted: root._streamItem = serialPwItem
            Component.onDestruction: {
                if (root._streamItem === serialPwItem) root._streamItem = null;
            }
        }
    }

    Component {
        id: nodeIdStreamComponent
        PipeWire.PipeWireSourceItem {
            id: nodeIdPwItem
            anchors.fill: parent
            smooth: true
            allowDmaBuf: root.allowDmaBuf
            nodeId: scRequest.nodeId
            Component.onCompleted: root._streamItem = nodeIdPwItem
            Component.onDestruction: {
                if (root._streamItem === nodeIdPwItem) root._streamItem = null;
            }
        }
    }
}
