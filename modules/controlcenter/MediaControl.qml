import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "ControlCenterPolicy.js" as ControlCenterPolicy

Surface {
    id: root

    property real uiScale: 1.0

    function s(px, minPx) {
        return ControlCenterPolicy.scaledPx(px, root.uiScale, minPx);
    }

    readonly property int _pad: root.s(12, 8)
    visible: MprisService.hasPlayers
    Layout.fillWidth: true
    implicitHeight: MprisService.hasPlayers ? (mediaLayout.implicitHeight + root._pad * 2) : 0
    elevation: 0
    radius: Theme.radiusMedium
    color: Theme.subtleFill
    border.color: Theme.divider

    ColumnLayout {
        id: mediaLayout
        anchors.fill: parent
        anchors.margins: root._pad
        spacing: root.s(10, 7)

        // Header
        RowLayout {
            Layout.fillWidth: true
            spacing: root.s(8, 6)

            SvgIcon {
                icon: "media-playback-start"
                size: root.s(14, 11)
                color: Theme.accent
            }

            Text {
                text: MprisService.playerIdentity || "Media Player"
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: root.s(Theme.fontSizeSmall - 1, 9)
                font.bold: true
                elide: Text.ElideRight
                Layout.fillWidth: true
            }

            Badge {
                text: MprisService.isPlaying ? "Playing" : "Paused"
                badgeColor: MprisService.isPlaying ? Theme.success : Theme.foregroundMuted
            }
        }

        // Body: Album art + Track Details + Playback Controls
        RowLayout {
            Layout.fillWidth: true
            spacing: root.s(10, 7)

            // Album Art Thumbnail
            Rectangle {
                Layout.preferredWidth: root.s(52, 42)
                Layout.preferredHeight: root.s(52, 42)
                radius: Theme.radiusMedium
                color: Theme.surfaceVariant
                border.width: 1
                border.color: Theme.glassBorder
                clip: true

                Image {
                    id: artImage
                    anchors.fill: parent
                    source: MprisService.trackArtUrl
                    sourceSize: Qt.size(100, 100)
                    asynchronous: true
                    visible: source.toString().length > 0 && status === Image.Ready
                    fillMode: Image.PreserveAspectCrop
                }

                SvgIcon {
                    anchors.centerIn: parent
                    icon: "audio-x-generic"
                    size: root.s(22, 18)
                    color: Theme.foregroundMuted
                    visible: !artImage.visible
                }
            }

            // Track info
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 3

                Text {
                    text: MprisService.trackTitle || "No Track Playing"
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: root.s(Theme.fontSizeSmall + 1, 10)
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }

                Text {
                    text: MprisService.trackArtist || "Unknown Artist"
                    color: Theme.foregroundMuted
                    font.family: Theme.fontFamily
                    font.pixelSize: root.s(Theme.fontSizeSmall - 1, 9)
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
            }

            // Controls
            RowLayout {
                spacing: root.s(5, 4)

                IconButton {
                    size: root.s(28, 24)
                    radius: Math.round(size / 2)
                    backgroundColor: Theme.subtleFill
                    icon: "media-skip-backward"
                    iconSize: root.s(13, 11)
                    iconColor: Theme.foreground
                    enabled: MprisService.canGoPrevious
                    onClicked: MprisService.previous()
                }

                IconButton {
                    size: root.s(34, 28)
                    icon: MprisService.isPlaying ? "media-playback-pause" : "media-playback-start"
                    iconSize: root.s(16, 13)
                    iconColor: Theme.contrastColor(Theme.primary)
                    backgroundColor: Theme.primary
                    hoverColor: Qt.lighter(Theme.primary, 1.1)
                    radius: Math.round(size / 2)
                    onClicked: MprisService.playPause()
                }

                IconButton {
                    size: root.s(28, 24)
                    radius: Math.round(size / 2)
                    backgroundColor: Theme.subtleFill
                    icon: "media-skip-forward"
                    iconSize: root.s(13, 11)
                    iconColor: Theme.foreground
                    enabled: MprisService.canGoNext
                    onClicked: MprisService.next()
                }
            }
        }
    }
}
