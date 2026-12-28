import QtQuick
import "../../services"
import "../../components"
import "."

Item {
    id: root

    property var barWindowRef: null
    property string surfaceEdge: "top"

    implicitWidth: BarStyle.controlSize
    implicitHeight: BarStyle.itemHeight

    IconButton {
        anchors.centerIn: parent
        parentWindow: root.barWindowRef
        edge: root.surfaceEdge
        size: Math.min(root.implicitHeight, BarStyle.controlSize)
        iconSize: BarStyle.iconSize
        icon: "start-here-kde"
        iconColor: Theme.primary
        active: ConfigService.launcherVisible
        activeColor: Theme.alpha(Theme.primary, 0.2)
        hoverColor: Theme.alpha(Theme.primary, 0.12)
        tooltip: I18n.tr("bar.launcherTooltip")
        onClicked: ConfigService.toggleLauncher(root.barWindowRef ? root.barWindowRef.screen : null)
    }
}
