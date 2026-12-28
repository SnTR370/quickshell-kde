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

    visible: PowerService.isPresent
    implicitHeight: isVertical ? BarStyle.verticalItemHeight : BarStyle.itemHeight
    implicitWidth: layout.implicitWidth + BarStyle.horizontalPadding
    elevation: 0
    radius: Theme.radiusSmall
    borderVisible: false
    color: batMouse.pressed ? Theme.pressFill
        : (root.popupOpen ? Theme.alpha(Theme.primary, 0.18)
        : (batMouse.containsMouse ? Theme.hoverFill : "transparent"))

    onVisibleChanged: {
        if (!root.visible && root.popupOpen) root.popupOpen = false;
    }

    readonly property string tooltipText: I18n.tr("bar.batteryTooltip", { percent: Math.round(PowerService.percentage * 100), state: I18n.powerStateLabel(PowerService.stateText) })

    readonly property string iconName: {
        if (PowerService.isCharging) return "battery-charging";
        if (PowerService.percentage > 0.8) return "battery-100";
        if (PowerService.percentage > 0.6) return "battery-080";
        if (PowerService.percentage > 0.4) return "battery-060";
        if (PowerService.percentage > 0.2) return "battery-040";
        return "battery-020";
    }

    readonly property color iconColor: {
        if (PowerService.isCharging) return Theme.success;
        if (PowerService.percentage <= 0.2) return Theme.error;
        if (PowerService.percentage <= 0.4) return Theme.warning;
        return Theme.foreground;
    }

    RowLayout {
        id: layout
        anchors.centerIn: parent
        spacing: BarStyle.moduleSpacing

        SvgIcon {
            icon: root.iconName
            size: BarStyle.iconSize
            color: root.iconColor
        }

        Text {
            text: Math.round(PowerService.percentage * 100) + "%"
            color: Theme.foreground
            font.family: Theme.fontFamilyMono
            font.pixelSize: BarStyle.fontSize
            font.weight: Font.DemiBold
            visible: !root.isVertical
        }
    }

    Loader {
        id: popupLoader
        active: root.popupOpen
        sourceComponent: BatteryPopup {
            parentWindow: root.barWindowRef || root.Window.window
            anchorItem: root
            edge: root.surfaceEdge
            popupKind: "battery"
            onClosed: root.popupOpen = false
        }
    }

    Tooltip {
        parentWindow: root.barWindowRef
        anchorItem: root
        edge: root.surfaceEdge
        text: root.tooltipText
        show: batMouse.containsMouse && !root.popupOpen
    }

    MouseArea {
        id: batMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: mouse => {
            if (mouse.button === Qt.RightButton) {
                root.popupOpen = false;
                PopupService.closeActivePopup();
                KWinService.toggleKdeSettings("kcm_powerdevilprofilesconfig");
            } else {
                PopupService.toggle(root, root.popupOpen, v => { root.popupOpen = v; }, "battery");
            }
        }
    }
}
