import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import "../../services"
import "../../components"
import "ControlCenterPolicy.js" as ControlCenterPolicy

ColumnLayout {
    id: root

    property var parentWindow: null
    property real maxDeviceListHeight: 150
    property bool useInternalScroll: true
    property real uiScale: 1.0
    spacing: root.s(10, 7)

    function s(px, minPx) {
        return ControlCenterPolicy.scaledPx(px, root.uiScale, minPx);
    }

    // Output Volume & Mute
    Surface {
        Layout.fillWidth: true
        implicitHeight: outCol.implicitHeight + 20
        elevation: 0
        radius: Theme.radiusMedium
        color: Theme.subtleFill
        border.color: Theme.divider

        ColumnLayout {
            id: outCol
            anchors.fill: parent
            anchors.margins: 10
            spacing: 8

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                SvgIcon {
                    icon: AudioService.isHeadphone ? "audio-headphones" : "audio-speakers"
                    size: 15
                    color: AudioService.muted ? Theme.error : Theme.primary
                }

                Text {
                    text: I18n.tr("audio.output")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                    font.weight: Font.DemiBold
                }

                Text {
                    text: "• " + AudioService.sinkDescription
                    color: Theme.foregroundMuted
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeCaption
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                IconButton {
                    parentWindow: root.parentWindow
                    size: 28
                    radius: 14
                    backgroundColor: AudioService.muted ? Theme.alpha(Theme.error, 0.16) : Theme.subtleFill
                    icon: AudioService.muted ? "audio-volume-muted" : (AudioService.volume > 0.5 ? "audio-volume-high" : (AudioService.volume > 0 ? "audio-volume-low" : "audio-volume-muted"))
                    iconSize: 15
                    iconColor: AudioService.muted ? Theme.error : Theme.primary
                    tooltip: AudioService.muted ? I18n.tr("audio.unmuteOutput") : I18n.tr("audio.muteOutput")
                    onClicked: AudioService.toggleMute()
                }

                Slider {
                    preserveValueBinding: true
                    Layout.fillWidth: true
                    implicitHeight: root.s(24, 20)
                    trackHeight: root.s(7, 5)
                    handleSize: root.s(15, 12)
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
                    font.pixelSize: root.s(Theme.fontSizeSmall, 10)
                    font.weight: Font.DemiBold
                    Layout.preferredWidth: root.s(42, 36)
                    horizontalAlignment: Text.AlignRight
                }
            }

            // Output Device Picker
            Rectangle {
                visible: AudioService.outputDevices.length > 0
                Layout.fillWidth: true
                Layout.preferredHeight: 1
                color: Theme.divider
            }

            ScrollView {
                id: outDevScroll
                visible: AudioService.outputDevices.length > 0
                Layout.fillWidth: true
                Layout.preferredHeight: root.useInternalScroll
                    ? Math.min(outDevCol.implicitHeight, root.maxDeviceListHeight)
                    : outDevCol.implicitHeight
                clip: true
                contentWidth: availableWidth
                wheelEnabled: root.useInternalScroll
                ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                ScrollBar.vertical.policy: root.useInternalScroll ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff

                ColumnLayout {
                    id: outDevCol
                    width: Math.max(0, outDevScroll.availableWidth)
                    spacing: 3

                    Repeater {
                        model: AudioService.outputDevices

                        Rectangle {
                            id: outDevRow
                            required property var modelData
                            readonly property bool isSelected: Boolean(AudioService.defaultSink && modelData && AudioService.defaultSink.id === modelData.id)
                            Layout.fillWidth: true
                            implicitHeight: root.s(32, 26)
                            radius: Theme.radiusSmall
                            color: outDevRow.isSelected
                                ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.22 : 0.14)
                                : (outDevMouse.pressed ? Theme.pressFill : (outDevMouse.containsMouse ? Theme.hoverFill : "transparent"))
                            border.width: outDevRow.isSelected ? 1 : 0
                            border.color: Theme.alpha(Theme.primary, 0.48)
                            Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 8
                                anchors.rightMargin: 8
                                spacing: 8

                                SvgIcon {
                                    icon: AudioService.deviceIcon(outDevRow.modelData, true)
                                    size: 14
                                    color: outDevRow.isSelected ? Theme.primary : Theme.foregroundMuted
                                }

                                Text {
                                    text: AudioService.deviceName(outDevRow.modelData, true)
                                    color: Theme.foreground
                                    font.family: Theme.fontFamily
                                    font.pixelSize: Theme.fontSizeSmall
                                    font.weight: outDevRow.isSelected ? Font.DemiBold : Font.Normal
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                }

                                SvgIcon {
                                    visible: outDevRow.isSelected
                                    icon: "checkmark"
                                    size: 13
                                    color: Theme.primary
                                }
                            }

                            MouseArea {
                                id: outDevMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: AudioService.selectOutputDevice(outDevRow.modelData)
                            }
                        }
                    }
                }
            }
        }
    }

    // Input / Microphone Volume, Mute & Device Picker
    Surface {
        Layout.fillWidth: true
        implicitHeight: inCol.implicitHeight + 20
        elevation: 0
        radius: Theme.radiusMedium
        color: Theme.subtleFill
        border.color: Theme.divider

        ColumnLayout {
            id: inCol
            anchors.fill: parent
            anchors.margins: 10
            spacing: 8

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                SvgIcon {
                    icon: AudioService.inputMuted ? "microphone-sensitivity-muted" : "audio-input-microphone"
                    size: 15
                    color: AudioService.inputMuted ? Theme.error : Theme.accent
                }

                Text {
                    text: I18n.tr("audio.input")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                    font.weight: Font.DemiBold
                }

                Text {
                    text: "• " + AudioService.sourceDescription
                    color: Theme.foregroundMuted
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeCaption
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                IconButton {
                    parentWindow: root.parentWindow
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
                    implicitHeight: root.s(24, 20)
                    trackHeight: root.s(7, 5)
                    handleSize: root.s(15, 12)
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
                    font.pixelSize: root.s(Theme.fontSizeSmall, 10)
                    font.weight: Font.DemiBold
                    Layout.preferredWidth: root.s(42, 36)
                    horizontalAlignment: Text.AlignRight
                }
            }

            Rectangle {
                visible: AudioService.inputDevices.length > 0
                Layout.fillWidth: true
                Layout.preferredHeight: 1
                color: Theme.divider
            }

            ScrollView {
                id: inDevScroll
                visible: AudioService.inputDevices.length > 0
                Layout.fillWidth: true
                Layout.preferredHeight: root.useInternalScroll
                    ? Math.min(inDevCol.implicitHeight, root.maxDeviceListHeight)
                    : inDevCol.implicitHeight
                clip: true
                contentWidth: availableWidth
                wheelEnabled: root.useInternalScroll
                ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                ScrollBar.vertical.policy: root.useInternalScroll ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff

                ColumnLayout {
                    id: inDevCol
                    width: Math.max(0, inDevScroll.availableWidth)
                    spacing: 3

                    Repeater {
                        model: AudioService.inputDevices

                        Rectangle {
                            id: inDevRow
                            required property var modelData
                            readonly property bool isSelected: Boolean(AudioService.defaultSource && modelData && AudioService.defaultSource.id === modelData.id)
                            Layout.fillWidth: true
                            implicitHeight: root.s(32, 26)
                            radius: Theme.radiusSmall
                            color: inDevRow.isSelected
                                ? Theme.alpha(Theme.accent, Theme.isDarkTheme ? 0.22 : 0.14)
                                : (inDevMouse.pressed ? Theme.pressFill : (inDevMouse.containsMouse ? Theme.hoverFill : "transparent"))
                            border.width: inDevRow.isSelected ? 1 : 0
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
                                    color: inDevRow.isSelected ? Theme.accent : Theme.foregroundMuted
                                }

                                Text {
                                    text: AudioService.deviceName(inDevRow.modelData, false)
                                    color: Theme.foreground
                                    font.family: Theme.fontFamily
                                    font.pixelSize: Theme.fontSizeSmall
                                    font.weight: inDevRow.isSelected ? Font.DemiBold : Font.Normal
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                }

                                SvgIcon {
                                    visible: inDevRow.isSelected
                                    icon: "checkmark"
                                    size: 13
                                    color: Theme.accent
                                }
                            }

                            MouseArea {
                                id: inDevMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: AudioService.selectInputDevice(inDevRow.modelData)
                            }
                        }
                    }
                }
            }
        }
    }
}
