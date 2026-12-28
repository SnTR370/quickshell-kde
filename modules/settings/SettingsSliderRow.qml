import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "SettingsNavigation.js" as SettingsNav

ColumnLayout {
    id: root

    property string title: ""
    property string description: ""
    property color descriptionColor: Theme.foregroundMuted
    property real value: 0
    property real minimumValue: 0
    property real maximumValue: 100
    property real stepSize: 1
    property string valueText: ""
    property real sliderWidth: 196
    property bool showDivider: false
    property bool showResetAction: false
    property string resetActionText: I18n.tr("common.default")

    readonly property bool outOfRange: SettingsNav.isOutOfSliderRange(root.value, root.minimumValue, root.maximumValue)

    signal valueModified(real newValue)
    signal resetRequested()

    Layout.fillWidth: true
    spacing: 8

    Rectangle {
        visible: root.showDivider
        Layout.fillWidth: true
        Layout.preferredHeight: 1
        color: Theme.divider
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 12

        ColumnLayout {
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            spacing: 2

            RowLayout {
                Layout.fillWidth: true
                spacing: 6

                Text {
                    text: root.title
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall + 1
                    font.weight: Font.Medium
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                }

                Badge {
                    visible: root.outOfRange
                    text: I18n.tr("common.custom")
                    badgeColor: Theme.warning
                }
            }

            Text {
                visible: root.description.length > 0 || root.outOfRange
                text: root.outOfRange
                    ? ((root.description.length > 0 ? (root.description + " ") : "") + I18n.tr("settings.slider.outOfRange"))
                    : root.description
                color: root.outOfRange ? Theme.warning : root.descriptionColor
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeCaption
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }

        Slider {
            preserveValueBinding: true
            accessibleName: root.title
            implicitWidth: root.sliderWidth
            minimumValue: root.minimumValue
            maximumValue: root.maximumValue
            stepSize: root.stepSize
            value: root.value
            onValueModified: val => root.valueModified(val)
        }

        Rectangle {
            implicitWidth: Math.max(54, valLabel.implicitWidth + 12)
            implicitHeight: 24
            radius: Theme.radiusSmall
            color: Theme.alpha(Theme.background, Theme.isDarkTheme ? 0.45 : 0.65)
            border.width: 1
            border.color: root.outOfRange ? Theme.alpha(Theme.warning, 0.55) : Theme.divider

            Text {
                id: valLabel
                anchors.centerIn: parent
                text: root.valueText
                color: root.outOfRange ? Theme.warning : Theme.foreground
                font.family: Theme.fontFamilyMono
                font.pixelSize: Theme.fontSizeSmall
                font.weight: Font.DemiBold
            }
        }

        IconButton {
            visible: root.showResetAction
            text: root.resetActionText
            size: 24
            radius: Theme.radiusSmall
            backgroundColor: Theme.subtleFill
            iconColor: Theme.foregroundMuted
            onClicked: root.resetRequested()
        }
    }
}
