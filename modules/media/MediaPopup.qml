import QtQuick
import QtQuick.Layouts
import Quickshell
import "../../services"
import "../../components"

AnchoredPopup {
    id: root

    implicitWidth: 336
    implicitHeight: 196

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 12

        // Header: Player identity, status badge and close button
        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            SvgIcon {
                icon: "media-playback-start"
                size: 15
                color: Theme.accent
            }

            Text {
                text: MprisService.playerIdentity || "Media Player"
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall
                font.weight: Font.DemiBold
                elide: Text.ElideRight
                Layout.fillWidth: true
            }

            Badge {
                text: MprisService.isPlaying ? "Playing" : "Paused"
                badgeColor: MprisService.isPlaying ? Theme.success : Theme.foregroundMuted
            }

            IconButton {
                size: 24
                icon: "window-close"
                iconSize: 13
                backgroundColor: Theme.subtleFill
                iconColor: Theme.foregroundMuted
                onClicked: root.close()
            }
        }

        // Track info card
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 70
            radius: Theme.radiusMedium
            color: Theme.alpha(Theme.surfaceElevated, Theme.isDarkTheme ? 0.44 : 0.68)
            border.width: 1
            border.color: Theme.glassBorder

            RowLayout {
                anchors.fill: parent
                anchors.margins: 8
                spacing: 12

                Rectangle {
                    implicitWidth: 52
                    implicitHeight: 52
                    radius: Theme.radiusSmall
                    color: Theme.surfaceVariant
                    border.width: 1
                    border.color: Theme.glassBorder
                    clip: true

                    Image {
                        id: popupArtImg
                        anchors.fill: parent
                        source: MprisService.trackArtUrl
                        sourceSize: Qt.size(104, 104)
                        asynchronous: true
                        visible: source.toString().length > 0 && status === Image.Ready
                        fillMode: Image.PreserveAspectCrop
                    }

                    SvgIcon {
                        anchors.centerIn: parent
                        icon: "audio-x-generic"
                        size: 24
                        visible: !popupArtImg.visible
                        color: Theme.foregroundMuted
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3

                    Text {
                        text: MprisService.trackTitle || "No Track Playing"
                        color: Theme.foreground
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeMedium
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }

                    Text {
                        text: MprisService.trackArtist || "Unknown Artist"
                        color: Theme.foregroundMuted
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeSmall
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                }
            }
        }

        // Playback controls
        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            spacing: 14

            IconButton {
                size: 32
                radius: 16
                backgroundColor: Theme.subtleFill
                icon: "media-skip-backward"
                iconSize: 15
                iconColor: Theme.foreground
                enabled: MprisService.canGoPrevious
                onClicked: MprisService.previous()
            }

            IconButton {
                size: 42
                icon: MprisService.isPlaying ? "media-playback-pause" : "media-playback-start"
                iconSize: 19
                iconColor: Theme.contrastColor(Theme.primary)
                backgroundColor: Theme.primary
                hoverColor: Qt.lighter(Theme.primary, 1.1)
                radius: 21
                onClicked: MprisService.playPause()
            }

            IconButton {
                size: 32
                radius: 16
                backgroundColor: Theme.subtleFill
                icon: "media-skip-forward"
                iconSize: 15
                iconColor: Theme.foreground
                enabled: MprisService.canGoNext
                onClicked: MprisService.next()
            }
        }
    }
}
