import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "../media"
import "."

Surface {
    id: root

    property var barWindowRef: null
    property string surfaceEdge: "top"
    property bool popupOpen: false

    readonly property bool isVertical: surfaceEdge === "left" || surfaceEdge === "right"

    visible: MprisService.hasPlayers
    implicitHeight: isVertical ? BarStyle.verticalItemHeight : BarStyle.itemHeight
    implicitWidth: layout.implicitWidth + BarStyle.horizontalPadding
    elevation: 0
    radius: Theme.radiusSmall
    borderVisible: false
    color: mediaMouse.pressed ? Theme.pressFill
        : (root.popupOpen ? Theme.alpha(Theme.primary, 0.18)
        : (mediaMouse.containsMouse ? Theme.hoverFill
        : (MprisService.isPlaying ? Theme.alpha(Theme.primary, 0.10) : "transparent")))

    MouseArea {
        id: mediaMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: PopupService.toggle(root, root.popupOpen, v => { root.popupOpen = v; }, "media")
    }

    RowLayout {
        id: layout
        anchors.centerIn: parent
        spacing: BarStyle.moduleSpacing

        IconButton {
            size: BarStyle.controlSize
            iconSize: BarStyle.iconSize
            radius: size / 2
            icon: MprisService.isPlaying ? "media-playback-pause" : "media-playback-start"
            iconColor: MprisService.isPlaying ? Theme.primary : Theme.accent
            enabled: MprisService.canTogglePlaying
            onClicked: MprisService.playPause()
        }

        Text {
            text: (MprisService.trackArtist ? (MprisService.trackArtist + " - ") : "") + (MprisService.trackTitle || I18n.tr("media.unknownTrack"))
            color: Theme.foreground
            font.family: Theme.fontFamily
            font.pixelSize: BarStyle.fontSize
            font.weight: Font.Medium
            elide: Text.ElideRight
            visible: !root.isVertical
            Layout.maximumWidth: BarStyle.mediaMaxWidth
            Layout.preferredWidth: Math.min(implicitWidth, BarStyle.mediaMaxWidth)
        }
    }

    // Lazy-loaded Media Popup
    Loader {
        id: mediaPopupLoader
        active: root.popupOpen && MprisService.hasPlayers
        sourceComponent: MediaPopup {
            parentWindow: root.barWindowRef || root.Window.window
            anchorItem: root
            edge: root.surfaceEdge
            popupKind: "media"
            onClosed: root.popupOpen = false
        }
    }
}
