import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "."

Surface {
    id: root

    implicitHeight: isVertical ? BarStyle.verticalItemHeight : BarStyle.itemHeight
    implicitWidth: layout.implicitWidth + BarStyle.horizontalPadding
    elevation: 0
    radius: Theme.radiusSmall
    borderVisible: false
    color: audioMouse.pressed ? Theme.pressFill
        : (root.popupOpen ? Theme.alpha(Theme.primary, 0.18)
        : (audioMouse.containsMouse ? Theme.hoverFill : "transparent"))

    property var barWindowRef: null
    property string surfaceEdge: "top"
    property bool popupOpen: false

    readonly property bool isVertical: surfaceEdge === "left" || surfaceEdge === "right"

    readonly property string iconName: {
        if (AudioService.muted) return "audio-volume-muted";
        if (AudioService.isHeadphone) return "audio-headphones";
        if (AudioService.volume > 0.66) return "audio-volume-high";
        if (AudioService.volume > 0.33) return "audio-volume-medium";
        if (AudioService.volume > 0.0) return "audio-volume-low";
        return "audio-volume-muted";
    }

    RowLayout {
        id: layout
        anchors.centerIn: parent
        spacing: BarStyle.moduleSpacing

        SvgIcon {
            icon: root.iconName
            size: BarStyle.iconSize
            color: AudioService.muted ? Theme.error : Theme.primary
        }

        Text {
            text: AudioService.muted ? I18n.tr("audio.muted") : (Math.round(AudioService.volume * 100) + "%")
            color: AudioService.muted ? Theme.error : Theme.foreground
            font.family: Theme.fontFamilyMono
            font.pixelSize: BarStyle.fontSize
            font.weight: Font.DemiBold
            visible: !root.isVertical
        }
    }

    Loader {
        id: popupLoader
        active: root.popupOpen
        sourceComponent: AudioPopup {
            parentWindow: root.barWindowRef || root.Window.window
            anchorItem: root
            edge: root.surfaceEdge
            popupKind: "audio"
            onClosed: root.popupOpen = false
        }
    }

    MouseArea {
        id: audioMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        acceptedButtons: Qt.LeftButton | Qt.RightButton

        onClicked: mouse => {
            if (mouse.button === Qt.RightButton) {
                PopupService.closeActivePopup();
                AudioService.openVolumeControl();
            } else {
                PopupService.toggle(root, root.popupOpen, v => { root.popupOpen = v; }, "audio");
            }
        }

        onWheel: wheel => {
            if (wheel.angleDelta.y > 0) {
                AudioService.increaseVolume(0.05);
            } else {
                AudioService.decreaseVolume(0.05);
            }
        }
    }
}
