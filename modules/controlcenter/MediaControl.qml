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
    visible: MprisService.hasAvailablePlayers
    Layout.fillWidth: true
    implicitHeight: MprisService.hasAvailablePlayers ? (mediaLayout.implicitHeight + root._pad * 2) : 0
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
                icon: MprisService.isActivePlayerRemote ? "smartphone" : "media-playback-start"
                fallbackIcon: "media-playback-start"
                size: root.s(14, 11)
                color: Theme.accent
            }

            Text {
                text: MprisService.hasPlayers
                    ? (MprisService.playerIdentity || I18n.tr("media.title"))
                    : I18n.tr("media.title")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: root.s(Theme.fontSizeSmall - 1, 9)
                font.bold: true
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
        }

        // Notice when only remote players (e.g. KDE Connect) are present and
        // automatic remote participation is disabled.
        Text {
            visible: !MprisService.hasPlayers && MprisService.remotePlayerCount > 0
            text: I18n.tr("media.remotePausedNotice")
            color: Theme.foregroundMuted
            font.family: Theme.fontFamily
            font.pixelSize: root.s(Theme.fontSizeCaption, 9)
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }

        // Body: Album art + Track Details + Playback Controls
        RowLayout {
            visible: MprisService.hasPlayers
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
                    text: MprisService.trackTitle || I18n.tr("media.noTrack")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: root.s(Theme.fontSizeSmall + 1, 10)
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }

                Text {
                    text: MprisService.trackArtist || I18n.tr("media.unknownArtist")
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
                    enabled: MprisService.canTogglePlaying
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

        // Shared Source Selector (explicit local / remote pick + Auto reset)
        Flow {
            visible: MprisService.availablePlayers.length > 1 || (!MprisService.hasPlayers && MprisService.remotePlayerCount > 0)
            Layout.fillWidth: true
            spacing: 5

            Repeater {
                model: MprisService.availablePlayers

                Rectangle {
                    id: ccSrcChip
                    required property var modelData
                    implicitWidth: ccChipRow.implicitWidth + 12
                    implicitHeight: root.s(24, 20)
                    radius: Theme.radiusSmall
                    color: ccSrcChip.modelData.selected
                        ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.24 : 0.16)
                        : (ccChipMouse.containsMouse ? Theme.hoverFill : Theme.subtleFill)
                    border.width: 1
                    border.color: ccSrcChip.modelData.selected ? Theme.alpha(Theme.primary, 0.55) : Theme.divider

                    RowLayout {
                        id: ccChipRow
                        anchors.centerIn: parent
                        spacing: 4

                        SvgIcon {
                            icon: ccSrcChip.modelData.isRemote ? "smartphone" : "audio-x-generic"
                            fallbackIcon: "media-playback-start"
                            size: root.s(11, 9)
                            color: ccSrcChip.modelData.selected ? Theme.primary : Theme.foregroundMuted
                        }

                        Text {
                            text: (ccSrcChip.modelData.identity || I18n.tr("media.title"))
                                + (ccSrcChip.modelData.isRemote ? (" · " + I18n.tr("media.remoteSource")) : "")
                            color: ccSrcChip.modelData.selected ? Theme.foreground : Theme.foregroundMuted
                            font.family: Theme.fontFamily
                            font.pixelSize: root.s(Math.max(10, Theme.fontSizeCaption - 1), 9)
                            font.weight: ccSrcChip.modelData.selected ? Font.DemiBold : Font.Medium
                        }
                    }

                    MouseArea {
                        id: ccChipMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: MprisService.selectPlayer(ccSrcChip.modelData.key)
                    }
                }
            }

            IconButton {
                visible: MprisService.hasExplicitSelection
                text: I18n.tr("media.autoSource")
                size: root.s(24, 20)
                radius: Theme.radiusSmall
                backgroundColor: Theme.subtleFill
                iconColor: Theme.primary
                onClicked: MprisService.clearExplicitSelection()
            }
        }
    }
}
