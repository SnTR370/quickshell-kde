import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "."

Surface {
    id: root

    property var barWindowRef: null
    property string surfaceEdge: "top"
    property bool popupOpen: false

    readonly property bool isVertical: surfaceEdge === "left" || surfaceEdge === "right"

    implicitHeight: isVertical ? BarStyle.verticalItemHeight : BarStyle.itemHeight
    implicitWidth: layout.implicitWidth + BarStyle.horizontalPadding
    elevation: 0
    radius: Theme.radiusSmall
    borderVisible: false
    color: netMouse.pressed ? Theme.pressFill
        : (root.popupOpen ? Theme.alpha(Theme.primary, 0.18)
        : (netMouse.containsMouse ? Theme.hoverFill : "transparent"))

    onVisibleChanged: {
        if (!root.visible && root.popupOpen) root.popupOpen = false;
    }

    readonly property string iconName: {
        if (!NetworkService.connected) return "network-disconnect";
        if (NetworkService.connectionType === "ethernet") return "network-wired";
        return "network-wireless";
    }

    readonly property string tooltipText: {
        if (!NetworkService.connected) return I18n.tr("bar.networkDisconnectedTooltip");
        if (NetworkService.connectionType === "ethernet") return I18n.tr("bar.networkWiredTooltip", { device: NetworkService.activeDeviceName || "Ethernet" });
        let text = I18n.tr("bar.networkWifiTooltip", { ssid: NetworkService.ssid || I18n.tr("bar.networkConnected") });
        if (NetworkService.signalStrength >= 0) {
            text += " (" + NetworkService.signalStrength + "%)";
        }
        return text;
    }

    RowLayout {
        id: layout
        anchors.centerIn: parent
        spacing: BarStyle.moduleSpacing

        SvgIcon {
            icon: root.iconName
            size: BarStyle.iconSize
            color: NetworkService.connected ? Theme.primary : Theme.error
        }

        Text {
            text: NetworkService.connected ? (NetworkService.connectionType === "ethernet" ? I18n.tr("bar.networkWired") : (NetworkService.ssid || I18n.tr("bar.networkConnected"))) : I18n.tr("bar.networkOffline")
            color: NetworkService.connected ? Theme.foreground : Theme.alpha(Theme.foreground, 0.72)
            font.family: Theme.fontFamily
            font.pixelSize: BarStyle.fontSize
            font.weight: Font.Medium
            elide: Text.ElideRight
            visible: !root.isVertical
            Layout.maximumWidth: 100
        }
    }

    Loader {
        id: popupLoader
        active: root.popupOpen
        sourceComponent: NetworkPopup {
            parentWindow: root.barWindowRef || root.Window.window
            anchorItem: root
            edge: root.surfaceEdge
            popupKind: "network"
            onClosed: root.popupOpen = false
        }
    }

    Tooltip {
        parentWindow: root.barWindowRef
        anchorItem: root
        edge: root.surfaceEdge
        text: root.tooltipText
        show: netMouse.containsMouse && !root.popupOpen
    }

    MouseArea {
        id: netMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: mouse => {
            if (mouse.button === Qt.RightButton) {
                root.popupOpen = false;
                PopupService.closeActivePopup();
                NetworkService.openNetworkSettings();
            } else {
                PopupService.toggle(root, root.popupOpen, v => { root.popupOpen = v; }, "network");
            }
        }
    }
}
