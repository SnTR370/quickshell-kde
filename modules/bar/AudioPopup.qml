import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import Quickshell
import "../../services"
import "../../components"

AnchoredPopup {
    id: root

    accessibleName: I18n.tr("audio.title")
    backgroundOpacity: ConfigService.audioPopupOpacity
    uiScale: ConfigService.audioPopupScale
    implicitWidth: root.clampPopupWidth(root.sp(332, 266))
    implicitHeight: root.clampPopupHeight(Math.min(popupLayout.implicitHeight + root.sp(28, 20), root.sp(520, 400)))

    ColumnLayout {
        id: popupLayout
        anchors.fill: parent
        anchors.margins: root.sp(14, 10)
        spacing: root.sp(10, 7)

        // Output Header
        RowLayout {
            Layout.fillWidth: true
            spacing: 10

            Rectangle {
                implicitWidth: 30
                implicitHeight: 30
                radius: 15
                color: AudioService.muted ? Theme.alpha(Theme.error, 0.16) : Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.18 : 0.13)
                border.width: 1
                border.color: AudioService.muted ? Theme.alpha(Theme.error, 0.4) : Theme.alpha(Theme.primary, 0.34)

                SvgIcon {
                    anchors.centerIn: parent
                    icon: AudioService.isHeadphone ? "audio-headphones" : "audio-speakers"
                    size: 16
                    color: AudioService.muted ? Theme.error : Theme.primary
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 1

                Text {
                    text: I18n.tr("audio.title")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeMedium
                    font.weight: Font.DemiBold
                }

                Text {
                    text: AudioService.sinkDescription
                    color: Theme.foregroundMuted
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeCaption
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
            }

            IconButton {
                size: 28
                radius: 14
                backgroundColor: Theme.subtleFill
                icon: "preferences-system"
                iconSize: 15
                iconColor: Theme.foreground
                tooltip: I18n.tr("audio.advancedSettings")
                onClicked: {
                    AudioService.openVolumeControl();
                    root.close();
                }
            }
        }

        // Output Volume Control
        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            IconButton {
                size: 28
                radius: 14
                backgroundColor: AudioService.muted ? Theme.alpha(Theme.error, 0.16) : Theme.subtleFill
                icon: AudioService.muted ? "audio-volume-muted" : "audio-volume-high"
                iconSize: 15
                iconColor: AudioService.muted ? Theme.error : Theme.primary
                tooltip: AudioService.muted ? I18n.tr("audio.unmute") : I18n.tr("audio.mute")
                onClicked: AudioService.toggleMute()
            }

            Slider {
                preserveValueBinding: true
                Layout.fillWidth: true
                trackHeight: 7
                handleSize: 15
                value: AudioService.volume
                minimumValue: 0.0
                maximumValue: 1.5
                stepSize: 0.02
                progressColor: AudioService.muted ? Theme.error : Theme.primary
                onValueModified: val => AudioService.setVolume(val, false)
            }

            Text {
                text: AudioService.muted ? I18n.tr("audio.muted") : (Math.round(AudioService.volume * 100) + "%")
                color: AudioService.muted ? Theme.error : Theme.foreground
                font.family: Theme.fontFamilyMono
                font.pixelSize: Theme.fontSizeSmall
                font.weight: Font.DemiBold
                Layout.preferredWidth: 42
                horizontalAlignment: Text.AlignRight
            }
        }

        // Output Devices List
        ScrollView {
            id: popupOutScroll
            visible: AudioService.outputDevices.length > 0
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(popupOutCol.implicitHeight, root.sp(120, 92))
            clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

            ColumnLayout {
                id: popupOutCol
                width: Math.max(0, popupOutScroll.availableWidth)
                spacing: 3

                Repeater {
                    model: AudioService.outputDevices

                    Rectangle {
                        id: outRow
                        required property var modelData
                        readonly property bool isSelected: Boolean(AudioService.defaultSink && modelData && AudioService.defaultSink.id === modelData.id)
                        Layout.fillWidth: true
                        implicitHeight: root.sp(30, 24)
                        radius: Theme.radiusSmall
                        color: outRow.isSelected
                            ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.22 : 0.14)
                            : (outRowMouse.pressed ? Theme.pressFill : (outRowMouse.containsMouse ? Theme.hoverFill : Theme.subtleFill))
                        border.width: outRow.isSelected ? 1 : 0
                        border.color: Theme.alpha(Theme.primary, 0.48)
                        Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 8
                            anchors.rightMargin: 8
                            spacing: 8

                            SvgIcon {
                                icon: AudioService.deviceIcon(outRow.modelData, true)
                                size: 14
                                color: outRow.isSelected ? Theme.primary : Theme.foregroundMuted
                            }

                            Text {
                                text: AudioService.deviceName(outRow.modelData, true)
                                color: Theme.foreground
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeSmall
                                font.weight: outRow.isSelected ? Font.DemiBold : Font.Normal
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                            }

                            SvgIcon {
                                visible: outRow.isSelected
                                icon: "checkmark"
                                size: 13
                                color: Theme.primary
                            }
                        }

                        MouseArea {
                            id: outRowMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: AudioService.selectOutputDevice(outRow.modelData)
                        }
                    }
                }
            }
        }

        // Separator
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: Theme.divider
        }

        // Input Header & Control
        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            IconButton {
                size: 28
                radius: 14
                backgroundColor: AudioService.inputMuted ? Theme.alpha(Theme.error, 0.16) : Theme.subtleFill
                icon: AudioService.inputMuted ? "microphone-sensitivity-muted" : "audio-input-microphone"
                iconSize: 15
                iconColor: AudioService.inputMuted ? Theme.error : Theme.accent
                tooltip: AudioService.inputMuted ? I18n.tr("audio.unmuteMic") : I18n.tr("audio.muteMic")
                onClicked: AudioService.toggleInputMute()
            }

            Slider {
                preserveValueBinding: true
                Layout.fillWidth: true
                trackHeight: 7
                handleSize: 15
                value: AudioService.inputVolume
                minimumValue: 0.0
                maximumValue: 1.0
                stepSize: 0.02
                progressColor: AudioService.inputMuted ? Theme.error : Theme.accent
                onValueModified: val => AudioService.setInputVolume(val, false)
            }

            Text {
                text: AudioService.inputMuted ? I18n.tr("audio.muted") : (Math.round(AudioService.inputVolume * 100) + "%")
                color: AudioService.inputMuted ? Theme.error : Theme.foreground
                font.family: Theme.fontFamilyMono
                font.pixelSize: Theme.fontSizeSmall
                font.weight: Font.DemiBold
                Layout.preferredWidth: 42
                horizontalAlignment: Text.AlignRight
            }
        }

        // Input Devices List
        ScrollView {
            id: popupInScroll
            visible: AudioService.inputDevices.length > 0
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(popupInCol.implicitHeight, root.sp(100, 78))
            clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

            ColumnLayout {
                id: popupInCol
                width: Math.max(0, popupInScroll.availableWidth)
                spacing: 3

                Repeater {
                    model: AudioService.inputDevices

                    Rectangle {
                        id: inRow
                        required property var modelData
                        readonly property bool isSelected: Boolean(AudioService.defaultSource && modelData && AudioService.defaultSource.id === modelData.id)
                        Layout.fillWidth: true
                        implicitHeight: root.sp(30, 24)
                        radius: Theme.radiusSmall
                        color: inRow.isSelected
                            ? Theme.alpha(Theme.accent, Theme.isDarkTheme ? 0.22 : 0.14)
                            : (inRowMouse.pressed ? Theme.pressFill : (inRowMouse.containsMouse ? Theme.hoverFill : Theme.subtleFill))
                        border.width: inRow.isSelected ? 1 : 0
                        border.color: Theme.alpha(Theme.accent, 0.48)
                        Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 8
                            anchors.rightMargin: 8
                            spacing: 8

                            SvgIcon {
                                icon: "audio-input-microphone"
                                size: 14
                                color: inRow.isSelected ? Theme.accent : Theme.foregroundMuted
                            }

                            Text {
                                text: AudioService.deviceName(inRow.modelData, false)
                                color: Theme.foreground
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeSmall
                                font.weight: inRow.isSelected ? Font.DemiBold : Font.Normal
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                            }

                            SvgIcon {
                                visible: inRow.isSelected
                                icon: "checkmark"
                                size: 13
                                color: Theme.accent
                            }
                        }

                        MouseArea {
                            id: inRowMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: AudioService.selectInputDevice(inRow.modelData)
                        }
                    }
                }
            }
        }
    }
}
