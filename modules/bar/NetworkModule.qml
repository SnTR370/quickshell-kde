import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "."

Surface {
    id: root

    property var barWindowRef: null
    property string surfaceEdge: "top"

    readonly property bool isVertical: surfaceEdge === "left" || surfaceEdge === "right"

    implicitHeight: isVertical ? BarStyle.verticalItemHeight : BarStyle.itemHeight
    implicitWidth: layout.implicitWidth + BarStyle.horizontalPadding
    elevation: 0
    radius: Theme.radiusSmall
    borderVisible: false
    readonly property bool isSettingsActive: KWinService.activeKdeSettingsModule === "kcm_networkmanagement"
    color: netMouse.pressed ? Theme.pressFill
        : (root.isSettingsActive ? Theme.alpha(Theme.primary, 0.16)
        : (netMouse.containsMouse ? Theme.hoverFill : "transparent"))

    readonly property string iconName: {
        if (!NetworkService.connected) return "network-disconnect";
        if (NetworkService.connectionType === "ethernet") return "network-wired";
        return "network-wireless";
    }

    readonly property string tooltipText: {
        if (!NetworkService.connected) return "Network: Disconnected";
        if (NetworkService.connectionType === "ethernet") return "Wired Connection (" + (NetworkService.activeDeviceName || "Ethernet") + ")";
        let text = "Wi-Fi: " + (NetworkService.ssid || "Connected");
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
            text: NetworkService.connected ? (NetworkService.connectionType === "ethernet" ? "Wired" : (NetworkService.ssid || "Connected")) : "Offline"
            color: NetworkService.connected ? Theme.foreground : Theme.alpha(Theme.foreground, 0.72)
            font.family: Theme.fontFamily
            font.pixelSize: BarStyle.fontSize
            font.weight: Font.Medium
            elide: Text.ElideRight
            visible: !root.isVertical
            Layout.maximumWidth: 100
        }
    }

    Tooltip {
        parentWindow: root.barWindowRef
        anchorItem: root
        edge: root.surfaceEdge
        text: root.tooltipText
        show: netMouse.containsMouse
    }

    MouseArea {
        id: netMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: KWinService.toggleKdeSettings("kcm_networkmanagement")
    }
}
