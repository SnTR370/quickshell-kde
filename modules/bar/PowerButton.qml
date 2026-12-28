import QtQuick
import "../../services"
import "../../components"
import "."

Item {
    id: root

    property var barWindowRef: null
    property string surfaceEdge: "top"
    property bool popupOpen: false

    implicitWidth: BarStyle.controlSize
    implicitHeight: BarStyle.itemHeight

    IconButton {
        id: powerIcon
        anchors.centerIn: parent
        parentWindow: root.barWindowRef
        edge: root.surfaceEdge
        size: BarStyle.controlSize
        iconSize: BarStyle.iconSize
        icon: "system-shutdown"
        iconColor: root.popupOpen ? Theme.contrastColor(Theme.error) : Theme.error
        active: root.popupOpen
        activeColor: Theme.error
        hoverColor: Theme.alpha(Theme.error, 0.15)
        tooltip: root.popupOpen ? "" : I18n.tr("bar.powerTooltip")
        onClicked: PopupService.toggle(powerIcon, root.popupOpen, v => { root.popupOpen = v; }, "power")
    }

    // Lazy-loaded Power Menu Popup
    Loader {
        id: powerPopupLoader
        active: root.popupOpen
        sourceComponent: PowerPopup {
            parentWindow: root.barWindowRef || root.Window.window
            anchorItem: powerIcon
            edge: root.surfaceEdge
            popupKind: "power"
            onActionTriggered: root.popupOpen = false
            onClosed: root.popupOpen = false
        }
    }
}
