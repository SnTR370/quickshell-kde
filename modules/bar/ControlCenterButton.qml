import QtQuick
import "../../services"
import "../../components"
import "../controlcenter"
import "."

Item {
    id: root

    property var barWindowRef: null
    property string surfaceEdge: barWindowRef ? barWindowRef.edge : ConfigService.barEdge
    property bool popupOpen: false

    onPopupOpenChanged: {
        if (barWindowRef && barWindowRef.activePopupItem !== undefined) {
            if (popupOpen) {
                barWindowRef.activePopupItem = root;
            } else if (barWindowRef.activePopupItem === root) {
                barWindowRef.activePopupItem = null;
            }
        }
    }

    onVisibleChanged: {
        if (!root.visible && root.popupOpen) {
            root.popupOpen = false;
        }
    }

    Connections {
        target: ConfigService
        function onLauncherVisibleChanged() {
            if (ConfigService.launcherVisible && root.popupOpen) {
                root.popupOpen = false;
            }
        }
        function onSettingsVisibleChanged() {
            if (ConfigService.settingsVisible && root.popupOpen) {
                root.popupOpen = false;
            }
        }
    }

    Component.onDestruction: {
        if (barWindowRef && barWindowRef.activePopupItem === root) {
            barWindowRef.activePopupItem = null;
        }
    }

    implicitWidth: BarStyle.controlSize
    implicitHeight: BarStyle.itemHeight

    IconButton {
        id: ccIcon
        anchors.centerIn: parent
        parentWindow: root.barWindowRef
        edge: root.surfaceEdge
        size: BarStyle.controlSize
        iconSize: BarStyle.iconSize
        icon: "configure"
        iconColor: root.popupOpen ? Theme.contrastColor(Theme.primary) : Theme.primary
        active: root.popupOpen
        activeColor: Theme.primary
        hoverColor: Theme.alpha(Theme.primary, 0.15)
        tooltip: root.popupOpen ? "" : I18n.tr("bar.controlCenterTooltip")
        onClicked: PopupService.toggle(ccIcon, root.popupOpen, v => { root.popupOpen = v; }, "controlcenter")
    }

    // Lazy-loaded Control Center Popup (starts closed, only instantiated when popupOpen is true)
    Loader {
        id: ccPopupLoader
        active: root.popupOpen
        sourceComponent: ControlCenterPopup {
            parentWindow: root.barWindowRef || root.Window.window
            anchorItem: ccIcon
            edge: root.surfaceEdge
            popupKind: "controlcenter"
            onClosed: root.popupOpen = false
        }
    }
}
