import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"

ColumnLayout {
    id: root

    property string title: ""
    property string description: ""
    property string sectionKey: ""
    property string activeHighlightKey: ""
    property string actionText: ""
    property string actionIcon: ""
    property string actionTooltip: ""
    property bool actionEnabled: true

    signal actionClicked()

    default property alias content: bodyCol.data
    readonly property bool isHighlighted: root.sectionKey.length > 0 && root.activeHighlightKey === root.sectionKey

    Layout.fillWidth: true
    spacing: 8

    RowLayout {
        visible: root.title.length > 0 || root.actionText.length > 0
        Layout.fillWidth: true
        spacing: 8

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2

            Text {
                visible: root.title.length > 0
                text: root.title
                color: Theme.foreground
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeBody
                font.weight: Font.DemiBold
                Layout.fillWidth: true
            }

            Text {
                visible: root.description.length > 0
                text: root.description
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeCaption
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }

        IconButton {
            visible: root.actionText.length > 0
            text: root.actionText
            icon: root.actionIcon
            iconSize: 12
            size: 26
            radius: Theme.radiusSmall
            enabled: root.actionEnabled
            backgroundColor: Theme.subtleFill
            iconColor: Theme.foreground
            tooltip: root.actionTooltip
            onClicked: root.actionClicked()
        }
    }

    Surface {
        Layout.fillWidth: true
        implicitHeight: bodyCol.implicitHeight + 24
        elevation: 0
        radius: Theme.radiusMedium
        color: root.isHighlighted
            ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.14 : 0.09)
            : Theme.subtleFill
        border.color: root.isHighlighted
            ? Theme.alpha(Theme.primary, 0.65)
            : Theme.divider
        border.width: 1

        Behavior on color {
            enabled: !Theme.reducedMotion
            ColorAnimation { duration: Theme.animDurationNormal }
        }
        Behavior on border.color {
            enabled: !Theme.reducedMotion
            ColorAnimation { duration: Theme.animDurationNormal }
        }

        ColumnLayout {
            id: bodyCol
            anchors.fill: parent
            anchors.margins: 12
            spacing: 10
        }
    }
}
