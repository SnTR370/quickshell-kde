import QtQuick
import "../../services"

Item {
    id: root

    property bool checked: false
    property string accessibleName: ""
    property color activeColor: Theme.primary

    signal toggled()

    implicitWidth: 42
    implicitHeight: 24
    opacity: root.enabled ? 1.0 : 0.45

    activeFocusOnTab: root.visible && root.enabled
    Accessible.role: Accessible.CheckBox
    Accessible.name: root.accessibleName
    Accessible.checked: root.checked
    Accessible.focusable: true
    Accessible.focused: root.activeFocus
    Accessible.onPressAction: if (root.enabled) root.toggled()

    Keys.onPressed: event => {
        if (!root.enabled) return;
        if (event.key === Qt.Key_Space || event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
            event.accepted = true;
            root.toggled();
        }
    }

    Rectangle {
        id: focusRing
        visible: root.activeFocus
        anchors.fill: track
        anchors.margins: -3
        radius: height / 2
        color: "transparent"
        border.width: 2
        border.color: Theme.alpha(Theme.primary, 0.72)
    }

    Rectangle {
        id: track
        anchors.centerIn: parent
        width: 40
        height: 22
        radius: 11
        color: root.checked
            ? (switchMouse.pressed ? Qt.darker(root.activeColor, 1.1) : root.activeColor)
            : (switchMouse.pressed ? Theme.pressFill : (switchMouse.containsMouse ? Theme.hoverFill : Theme.alpha(Theme.foreground, Theme.isDarkTheme ? 0.14 : 0.16)))
        border.width: 1
        border.color: root.checked
            ? Theme.alpha(Theme.contrastColor(root.activeColor), 0.22)
            : Theme.glassBorder

        Behavior on color {
            enabled: !Theme.reducedMotion
            ColorAnimation { duration: Theme.animDurationFast }
        }

        Rectangle {
            id: thumb
            width: 16
            height: 16
            radius: 8
            y: 3
            x: root.checked ? (track.width - width - 3) : 3
            color: root.checked ? Theme.contrastColor(root.activeColor) : Theme.foreground
            scale: switchMouse.pressed ? 0.92 : 1.0

            Behavior on x {
                enabled: !Theme.reducedMotion
                NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing }
            }
            Behavior on scale {
                enabled: !Theme.reducedMotion
                NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing }
            }
        }
    }

    MouseArea {
        id: switchMouse
        anchors.fill: parent
        enabled: root.enabled
        hoverEnabled: true
        cursorShape: root.enabled ? Qt.PointingHandCursor : Qt.ForbiddenCursor
        onClicked: root.toggled()
    }
}
