import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "ControlCenterPolicy.js" as ControlCenterPolicy

Surface {
    id: root

    property var parentWindow: null
    property real uiScale: 1.0
    signal actionTriggered()

    function s(px, minPx) {
        return ControlCenterPolicy.scaledPx(px, root.uiScale, minPx);
    }

    readonly property int _pad: root.s(12, 8)
    Layout.fillWidth: true
    implicitHeight: mainLayout.implicitHeight + root._pad * 2
    elevation: 0
    radius: Theme.radiusMedium
    color: Theme.subtleFill
    border.color: Theme.divider

    ColumnLayout {
        id: mainLayout
        anchors.fill: parent
        anchors.margins: root._pad
        spacing: root.s(10, 7)

        // Header
        RowLayout {
            Layout.fillWidth: true
            spacing: root.s(8, 6)

            SvgIcon {
                icon: AudioService.isHeadphone ? "audio-headphones" : "audio-speakers"
                size: root.s(16, 13)
                color: AudioService.muted ? Theme.error : Theme.primary
            }

            Text {
                text: I18n.tr("audio.volume")
                color: Theme.foreground
                font.family: Theme.fontFamily
                font.pixelSize: root.s(Theme.fontSizeSmall, 10)
                font.bold: true
            }

            Text {
                text: "• " + AudioService.sinkDescription
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: root.s(Theme.fontSizeSmall - 1, 9)
                elide: Text.ElideRight
                Layout.fillWidth: true
            }

            IconButton {
                parentWindow: root.parentWindow
                size: root.s(24, 20)
                icon: "preferences-system"
                iconSize: root.s(14, 11)
                iconColor: Theme.foreground
                tooltip: I18n.tr("audio.settings")
                onClicked: {
                    root.actionTriggered();
                    AudioService.openVolumeControl();
                }
            }
        }

        // Output Slider Row
        RowLayout {
            Layout.fillWidth: true
            spacing: root.s(8, 6)

            IconButton {
                parentWindow: root.parentWindow
                size: root.s(28, 24)
                radius: Math.round(size / 2)
                backgroundColor: AudioService.muted ? Theme.alpha(Theme.error, 0.16) : Theme.subtleFill
                icon: AudioService.muted ? "audio-volume-muted" : (AudioService.volume > 0.5 ? "audio-volume-high" : (AudioService.volume > 0 ? "audio-volume-low" : "audio-volume-muted"))
                iconSize: root.s(15, 12)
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

        // Separator for input
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            implicitHeight: 1
            color: Theme.divider
        }

        // Input / Microphone Slider Row
        RowLayout {
            Layout.fillWidth: true
            spacing: root.s(8, 6)

            IconButton {
                parentWindow: root.parentWindow
                size: root.s(28, 24)
                radius: Math.round(size / 2)
                backgroundColor: AudioService.inputMuted ? Theme.alpha(Theme.error, 0.16) : Theme.subtleFill
                icon: AudioService.inputMuted ? "microphone-sensitivity-muted" : "audio-input-microphone"
                iconSize: root.s(15, 12)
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
    }
}
