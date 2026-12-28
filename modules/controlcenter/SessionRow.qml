import QtQuick
import QtQuick.Layouts
import Quickshell
import "../../services"
import "../../components"
import "ControlCenterPolicy.js" as ControlCenterPolicy

RowLayout {
    id: root

    property bool dryRun: false
    property var parentWindow: null
    property real uiScale: 1.0
    signal actionTriggered()
    signal sessionActionRequested(string action)

    function s(px, minPx) {
        return ControlCenterPolicy.scaledPx(px, root.uiScale, minPx);
    }

    function dispatchSessionAction(action) {
        root.sessionActionRequested(action);
        root.actionTriggered();
        return SessionService.dispatch(action, root.dryRun);
    }

    spacing: root.s(6, 4)
    Layout.fillWidth: true

    IconButton {
        parentWindow: root.parentWindow
        size: root.s(34, 28)
        radius: Theme.radiusMedium
        backgroundColor: Theme.subtleFill
        icon: "preferences-system"
        iconSize: root.s(16, 13)
        iconColor: Theme.foreground
        tooltip: "KDE System Settings"
        onClicked: root.dispatchSessionAction("settings")
    }

    Item {
        Layout.fillWidth: true
    }

    IconButton {
        parentWindow: root.parentWindow
        size: root.s(34, 28)
        radius: Theme.radiusMedium
        backgroundColor: Theme.subtleFill
        icon: "system-lock-screen"
        iconSize: root.s(16, 13)
        iconColor: Theme.foreground
        tooltip: "Lock Screen"
        onClicked: root.dispatchSessionAction("lock")
    }

    IconButton {
        parentWindow: root.parentWindow
        size: root.s(34, 28)
        radius: Theme.radiusMedium
        backgroundColor: Theme.subtleFill
        icon: "system-log-out"
        iconSize: root.s(16, 13)
        iconColor: Theme.foreground
        tooltip: "Log Out"
        onClicked: root.dispatchSessionAction("logout")
    }

    IconButton {
        parentWindow: root.parentWindow
        size: root.s(34, 28)
        radius: Theme.radiusMedium
        backgroundColor: Theme.alpha(Theme.warning, 0.13)
        hoverColor: Theme.alpha(Theme.warning, 0.24)
        icon: "system-reboot"
        iconSize: root.s(16, 13)
        iconColor: Theme.warning
        tooltip: "Restart"
        onClicked: root.dispatchSessionAction("reboot")
    }

    IconButton {
        parentWindow: root.parentWindow
        size: root.s(34, 28)
        radius: Theme.radiusMedium
        backgroundColor: Theme.alpha(Theme.error, 0.14)
        hoverColor: Theme.alpha(Theme.error, 0.25)
        icon: "system-shutdown"
        iconSize: root.s(16, 13)
        iconColor: Theme.error
        tooltip: "Shut Down"
        onClicked: root.dispatchSessionAction("shutdown")
    }
}
