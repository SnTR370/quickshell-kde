import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "ControlCenterPolicy.js" as ControlCenterPolicy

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
    property bool showChevron: false
    property string tooltip: ""
    property var parentWindow: null
    property string surfaceEdge: "top"
    property real uiScale: 1.0

    function s(px, minPx) {
        return ControlCenterPolicy.scaledPx(px, root.uiScale, minPx);
    }

    signal clicked()

    Layout.fillWidth: true
    implicitHeight: root.s(62, 50)
    radius: Theme.radiusMedium
    color: root.active
        ? (mouseArea.pressed
            ? Theme.alpha(root.activeColor, Theme.isDarkTheme ? 0.30 : 0.22)
            : (mouseArea.containsMouse
                ? Theme.alpha(root.activeColor, Theme.isDarkTheme ? 0.25 : 0.18)
                : Theme.alpha(root.activeColor, Theme.isDarkTheme ? 0.19 : 0.13)))
        : (mouseArea.pressed
            ? Theme.pressFill
            : (mouseArea.containsMouse ? Theme.hoverFill : Theme.subtleFill))
    border.color: root.active
        ? Theme.alpha(root.activeColor, mouseArea.containsMouse ? 0.75 : 0.45)
        : (mouseArea.containsMouse ? Theme.glassBorder : Theme.divider)
    border.width: 1

    scale: Theme.reducedMotion ? 1.0 : (mouseArea.pressed ? 0.97 : 1.0)

    Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }
    Behavior on border.color { ColorAnimation { duration: Theme.animDurationFast } }
    Behavior on scale { NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing } }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: root.s(10, 8)
        anchors.rightMargin: root.s(10, 8)
        spacing: root.s(10, 7)

        // Circular Icon Medallion
        Rectangle {
            id: iconBadge
            Layout.preferredWidth: root.s(36, 28)
            Layout.preferredHeight: root.s(36, 28)
            radius: Math.round(Layout.preferredWidth / 2)
            color: root.active ? root.activeColor : Theme.subtleFill
            border.color: root.active ? Theme.alpha(Theme.contrastColor(root.activeColor), 0.22) : Theme.glassBorder
            border.width: 1

            Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }

            SvgIcon {
                anchors.centerIn: parent
                icon: root.icon
                size: root.s(17, 14)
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
                font.pixelSize: root.s(Theme.fontSizeSmall + 1, 10)
                font.weight: Font.DemiBold
                elide: Text.ElideRight
                Layout.fillWidth: true
            }

            Text {
                text: root.subtitle
                color: root.active ? Theme.alpha(Theme.foreground, 0.86) : Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: root.s(Theme.fontSizeSmall - 1, 9)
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

        // Subtle inline drill-down indicator
        SvgIcon {
            visible: root.showChevron
            icon: "go-next"
            size: root.s(13, 11)
            color: root.active ? Theme.alpha(Theme.foreground, 0.72) : Theme.foregroundMuted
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
