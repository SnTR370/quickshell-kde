import QtQuick
import QtQuick.Layouts
import Quickshell
import "../../services"
import "../../components"

AnchoredPopup {
    id: root

    accessibleName: I18n.tr("media.title")
    backgroundOpacity: ConfigService.mediaPopupOpacity
    uiScale: ConfigService.mediaPopupScale
    implicitWidth: root.clampPopupWidth(root.sp(344, 276))
    implicitHeight: root.clampPopupHeight(popupLayout.implicitHeight + root.sp(28, 20))

    ColumnLayout {
        id: popupLayout
        anchors.fill: parent
        anchors.margins: root.sp(14, 10)
        spacing: root.sp(12, 8)

        // Header: Player identity, local/remote + status badge and close button
        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            SvgIcon {
                icon: MprisService.isActivePlayerRemote ? "smartphone" : "media-playback-start"
                fallbackIcon: "media-playback-start"
                size: 15
                color: Theme.accent
            }

            Text {
                text: MprisService.playerIdentity || I18n.tr("media.title")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall
                font.weight: Font.DemiBold
                elide: Text.ElideRight
                Layout.fillWidth: true
            }

            Badge {
                visible: MprisService.hasPlayers && MprisService.isActivePlayerRemote
                text: I18n.tr("media.remoteSource")
                badgeColor: Theme.accent
            }

            Badge {
                visible: MprisService.hasPlayers
                text: MprisService.isPlaying ? I18n.tr("media.playing") : I18n.tr("media.paused")
                badgeColor: MprisService.isPlaying ? Theme.success : Theme.foregroundMuted
            }

            IconButton {
                size: 24
                icon: "window-close"
                iconSize: 13
                backgroundColor: Theme.subtleFill
                iconColor: Theme.foreground
                tooltip: I18n.tr("common.close")
                onClicked: root.close()
            }
        }

        // Track info card
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: root.sp(70, 56)
            radius: Theme.radiusMedium
            color: Theme.subtleFill
            border.width: 1
            border.color: Theme.divider

            RowLayout {
                anchors.fill: parent
                anchors.margins: root.sp(8, 6)
                spacing: root.sp(12, 8)

                Rectangle {
                    implicitWidth: root.sp(52, 42)
                    implicitHeight: root.sp(52, 42)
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
                        text: MprisService.trackTitle || I18n.tr("media.noTrack")
                        color: Theme.foreground
                        font.family: Theme.fontFamily
                        font.pixelSize: root.sp(Theme.fontSizeMedium, 11)
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }

                    Text {
                        text: MprisService.trackArtist || I18n.tr("media.unknownArtist")
                        color: Theme.foregroundMuted
                        font.family: Theme.fontFamily
                        font.pixelSize: root.sp(Theme.fontSizeSmall, 10)
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                }
            }
        }

        // Playback controls
        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            spacing: root.sp(14, 10)

            IconButton {
                size: root.sp(32, 26)
                radius: Math.round(size / 2)
                backgroundColor: Theme.subtleFill
                icon: "media-skip-backward"
                iconSize: root.sp(15, 12)
                iconColor: Theme.foreground
                enabled: MprisService.canGoPrevious
                onClicked: MprisService.previous()
            }

            IconButton {
                size: root.sp(42, 34)
                icon: MprisService.isPlaying ? "media-playback-pause" : "media-playback-start"
                iconSize: root.sp(19, 15)
                iconColor: Theme.contrastColor(Theme.primary)
                backgroundColor: Theme.primary
                hoverColor: Qt.lighter(Theme.primary, 1.1)
                radius: Math.round(size / 2)
                enabled: MprisService.canTogglePlaying
                onClicked: MprisService.playPause()
            }

            IconButton {
                size: root.sp(32, 26)
                radius: Math.round(size / 2)
                backgroundColor: Theme.subtleFill
                icon: "media-skip-forward"
                iconSize: root.sp(15, 12)
                iconColor: Theme.foreground
                enabled: MprisService.canGoNext
                onClicked: MprisService.next()
            }
        }

        // Deterministic shared player source selector (shown when >1 players or remote player exists)
        ColumnLayout {
            visible: MprisService.availablePlayers.length > 1 || MprisService.remotePlayerCount > 0
            Layout.fillWidth: true
            spacing: 6

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 1
                color: Theme.divider
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 6

                Text {
                    text: I18n.tr("media.sourceLabel")
                    color: Theme.foregroundMuted
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeCaption
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                }

                IconButton {
                    visible: MprisService.hasExplicitSelection
                    text: I18n.tr("media.autoSource")
                    size: 22
                    radius: Theme.radiusSmall
                    backgroundColor: Theme.subtleFill
                    iconColor: Theme.primary
                    onClicked: MprisService.clearExplicitSelection()
                }
            }

            Flow {
                Layout.fillWidth: true
                spacing: 6

                Repeater {
                    model: MprisService.availablePlayers

                    Rectangle {
                        id: srcChip
                        required property var modelData
                        implicitWidth: chipRow.implicitWidth + 14
                        implicitHeight: 26
                        radius: Theme.radiusSmall
                        color: srcChip.modelData.selected
                            ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.24 : 0.16)
                            : (chipMouse.containsMouse ? Theme.hoverFill : Theme.subtleFill)
                        border.width: 1
                        border.color: srcChip.modelData.selected ? Theme.alpha(Theme.primary, 0.55) : Theme.divider

                        RowLayout {
                            id: chipRow
                            anchors.centerIn: parent
                            spacing: 5

                            SvgIcon {
                                icon: srcChip.modelData.isRemote ? "smartphone" : "audio-x-generic"
                                fallbackIcon: "media-playback-start"
                                size: 12
                                color: srcChip.modelData.selected ? Theme.primary : Theme.foregroundMuted
                            }

                            Text {
                                text: (srcChip.modelData.identity || I18n.tr("media.title"))
                                    + (srcChip.modelData.isRemote ? (" (" + I18n.tr("media.remoteSource") + ")") : "")
                                color: srcChip.modelData.selected ? Theme.foreground : Theme.foregroundMuted
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeCaption
                                font.weight: srcChip.modelData.selected ? Font.DemiBold : Font.Medium
                            }
                        }

                        MouseArea {
                            id: chipMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: MprisService.selectPlayer(srcChip.modelData.key)
                        }
                    }
                }
            }
        }
    }
}
