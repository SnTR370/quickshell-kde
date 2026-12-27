import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"

Rectangle {
    id: root

    property string icon: ""
    property color iconColor: Theme.foreground
    property string title: ""
    property string subtitle: ""
    property bool active: false
    property color activeColor: Theme.primary
    property string badgeText: ""
    property color badgeColor: Theme.primary
    property string tooltip: ""
    property var parentWindow: null
    property string surfaceEdge: "top"

    signal clicked()

    Layout.fillWidth: true
    implicitHeight: 62
    radius: Theme.radiusMedium
    color: root.active
        ? (mouseArea.pressed
            ? Theme.alpha(root.activeColor, Theme.isDarkTheme ? 0.30 : 0.24)
            : (mouseArea.containsMouse
                ? Theme.alpha(root.activeColor, Theme.isDarkTheme ? 0.24 : 0.19)
                : Theme.alpha(root.activeColor, Theme.isDarkTheme ? 0.18 : 0.13)))
        : (mouseArea.pressed
            ? Theme.pressFill
            : (mouseArea.containsMouse ? Theme.hoverFill : Theme.alpha(Theme.surfaceElevated, Theme.isDarkTheme ? 0.38 : 0.65)))
    border.color: root.active
        ? Theme.alpha(root.activeColor, mouseArea.containsMouse ? 0.78 : 0.48)
        : (mouseArea.containsMouse ? Theme.alpha(Theme.foregroundMuted, 0.34) : Theme.glassBorder)
    border.width: 1

    scale: Theme.reducedMotion ? 1.0 : (mouseArea.pressed ? 0.97 : 1.0)

    Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }
    Behavior on border.color { ColorAnimation { duration: Theme.animDurationFast } }
    Behavior on scale { NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing } }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 10
        anchors.rightMargin: 10
        spacing: 10

        // Circular Icon Medallion
        Rectangle {
            id: iconBadge
            Layout.preferredWidth: 36
            Layout.preferredHeight: 36
            radius: 18
            color: root.active ? root.activeColor : Theme.subtleFill
            border.color: root.active ? Theme.alpha(Theme.contrastColor(root.activeColor), 0.22) : Theme.glassBorder
            border.width: 1

            Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }

            SvgIcon {
                anchors.centerIn: parent
                icon: root.icon
                size: 17
                color: root.active ? Theme.contrastColor(root.activeColor) : root.iconColor
                visible: root.icon.length > 0
            }
        }

        // Title and Subtitle Text Column
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2

            Text {
                text: root.title
                color: Theme.foreground
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall + 1
                font.weight: Font.DemiBold
                elide: Text.ElideRight
                Layout.fillWidth: true
            }

            Text {
                text: root.subtitle
                color: root.active ? Theme.alpha(Theme.foreground, 0.80) : Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall - 1
                elide: Text.ElideRight
                Layout.fillWidth: true
                visible: root.subtitle.length > 0
            }
        }

        // Optional Trailing Badge
        Badge {
            text: root.badgeText
            badgeColor: root.badgeColor
            visible: root.badgeText.length > 0
        }
    }

    Tooltip {
        parentWindow: root.parentWindow
        anchorItem: root
        edge: root.surfaceEdge
        text: root.tooltip
        show: root.tooltip.length > 0 && mouseArea.containsMouse && !mouseArea.pressed
    }

    MouseArea {
        id: mouseArea
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.clicked()
    }
}
