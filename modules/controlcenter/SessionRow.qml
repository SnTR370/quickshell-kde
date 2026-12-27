import QtQuick
import QtQuick.Layouts
import Quickshell
import "../../services"
import "../../components"

RowLayout {
    id: root

    property bool dryRun: false
    property var parentWindow: null
    signal actionTriggered()
    signal sessionActionRequested(string action)

    function dispatchSessionAction(action) {
        root.sessionActionRequested(action);
        root.actionTriggered();
        return SessionService.dispatch(action, root.dryRun);
    }

    spacing: 6
    Layout.fillWidth: true

    IconButton {
        parentWindow: root.parentWindow
        size: 34
        radius: Theme.radiusMedium
        backgroundColor: Theme.subtleFill
        icon: "preferences-system"
        iconSize: 16
        iconColor: Theme.foreground
        tooltip: "KDE System Settings"
        onClicked: root.dispatchSessionAction("settings")
    }

    Item {
        Layout.fillWidth: true
    }

    IconButton {
        parentWindow: root.parentWindow
        size: 34
        radius: Theme.radiusMedium
        backgroundColor: Theme.subtleFill
        icon: "system-lock-screen"
        iconSize: 16
        iconColor: Theme.foreground
        tooltip: "Lock Screen"
        onClicked: root.dispatchSessionAction("lock")
    }

    IconButton {
        parentWindow: root.parentWindow
        size: 34
        radius: Theme.radiusMedium
        backgroundColor: Theme.subtleFill
        icon: "system-log-out"
        iconSize: 16
        iconColor: Theme.foreground
        tooltip: "Log Out"
        onClicked: root.dispatchSessionAction("logout")
    }

    IconButton {
        parentWindow: root.parentWindow
        size: 34
        radius: Theme.radiusMedium
        backgroundColor: Theme.alpha(Theme.warning, 0.13)
        hoverColor: Theme.alpha(Theme.warning, 0.24)
        icon: "system-reboot"
        iconSize: 16
        iconColor: Theme.warning
        tooltip: "Restart"
        onClicked: root.dispatchSessionAction("reboot")
    }

    IconButton {
        parentWindow: root.parentWindow
        size: 34
        radius: Theme.radiusMedium
        backgroundColor: Theme.alpha(Theme.error, 0.14)
        hoverColor: Theme.alpha(Theme.error, 0.25)
        icon: "system-shutdown"
        iconSize: 16
        iconColor: Theme.error
        tooltip: "Shut Down"
        onClicked: root.dispatchSessionAction("shutdown")
    }
}
