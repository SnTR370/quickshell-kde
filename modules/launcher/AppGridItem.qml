import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"

Item {
    id: root

    property var app: null
    property bool isSelected: false

    signal launched()

    implicitWidth: 104
    implicitHeight: 106

    readonly property bool isPinned: (root.app && root.app.id) ? ApplicationService.isPinned(root.app.id) : false

    Rectangle {
        id: bgRect
        anchors.fill: parent
        radius: Theme.radiusMedium
        color: appMouse.pressed
            ? Theme.pressFill
            : (root.isSelected
                ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.22 : 0.14)
                : (appMouse.containsMouse ? Theme.hoverFill : "transparent"))
        border.width: (root.isSelected || appMouse.containsMouse) ? 1 : 0
        border.color: root.isSelected ? Theme.alpha(Theme.primary, 0.58) : Theme.glassBorder
        scale: Theme.reducedMotion ? 1.0 : (appMouse.pressed ? 0.96 : (appMouse.containsMouse ? 1.02 : 1.0))

        Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }
        Behavior on border.color { ColorAnimation { duration: Theme.animDurationFast } }
        Behavior on scale { NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing } }

        Rectangle {
            visible: root.isPinned
            anchors.top: parent.top
            anchors.right: parent.right
            anchors.margins: 7
            width: 5
            height: 5
            radius: 2.5
            color: Theme.primary
            opacity: 0.90
        }

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 8
            spacing: 7

            SvgIcon {
                icon: (root.app && root.app.icon) ? root.app.icon : "application-x-executable"
                size: 42
                Layout.preferredWidth: 42
                Layout.preferredHeight: 42
                Layout.alignment: Qt.AlignHCenter
            }

            Text {
                text: (root.app && root.app.name) ? root.app.name : ""
                color: Theme.foreground
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall
                font.weight: root.isSelected ? Font.DemiBold : Font.Medium
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                maximumLineCount: 2
                wrapMode: Text.Wrap
            }
        }
    }

    Tooltip {
        text: (root.app && root.app.comment) ? root.app.comment : (root.app ? root.app.name : "")
        show: (root.app && root.app.comment && root.app.comment.length > 0) && appMouse.containsMouse && !appMouse.pressed
    }

    MouseArea {
        id: appMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        acceptedButtons: Qt.LeftButton | Qt.RightButton

        onClicked: mouse => {
            if (mouse.button === Qt.RightButton) {
                if (root.app) ApplicationService.togglePin(root.app.id);
            } else {
                if (root.app) {
                    ApplicationService.launch(root.app);
                    root.launched();
                }
            }
        }
    }
}
