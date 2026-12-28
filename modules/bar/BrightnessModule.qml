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
    readonly property bool isSettingsActive: KWinService.activeKdeSettingsModule === "kcm_kscreen"
    color: brightMouse.pressed ? Theme.pressFill
        : ((root.popupOpen || root.isSettingsActive) ? Theme.alpha(Theme.warning, 0.18)
        : (brightMouse.containsMouse ? Theme.hoverFill : "transparent"))
    visible: BrightnessService.supported

    readonly property string iconName: {
        if (BrightnessService.brightness > 0.5) return "brightness-high";
        return "brightness-low";
    }

    RowLayout {
        id: layout
        anchors.centerIn: parent
        spacing: BarStyle.moduleSpacing

        SvgIcon {
            icon: root.iconName
            size: BarStyle.iconSize
            color: Theme.warning
        }

        Text {
            text: BrightnessService.percentage + "%"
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
        sourceComponent: BrightnessPopup {
            parentWindow: root.barWindowRef || root.Window.window
            anchorItem: root
            edge: root.surfaceEdge
            popupKind: "brightness"
            onClosed: root.popupOpen = false
        }
    }

    Tooltip {
        parentWindow: root.barWindowRef
        anchorItem: root
        edge: root.surfaceEdge
        text: BrightnessService.isReadOnly ? I18n.tr("bar.brightnessReadOnlyTooltip") : (BrightnessService.controlledDisplayName ? (BrightnessService.controlledDisplayName + ": " + BrightnessService.percentage + "%") : I18n.tr("bar.brightnessTooltip"))
        show: brightMouse.containsMouse && !root.popupOpen
    }

    MouseArea {
        id: brightMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        acceptedButtons: Qt.LeftButton | Qt.RightButton

        onClicked: mouse => {
            if (mouse.button === Qt.RightButton) {
                root.popupOpen = false;
                PopupService.closeActivePopup();
                KWinService.toggleKdeSettings("kcm_kscreen");
            } else {
                PopupService.toggle(root, root.popupOpen, v => { root.popupOpen = v; }, "brightness");
            }
        }

        onWheel: wheel => {
            if (!BrightnessService.controllable) return;
            if (wheel.angleDelta.y > 0) {
                BrightnessService.increaseBrightness(0.05);
            } else {
                BrightnessService.decreaseBrightness(0.05);
            }
        }
    }
}
