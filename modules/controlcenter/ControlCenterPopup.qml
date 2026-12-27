import QtQuick
import "../../services"
import "../../components"
import "ControlCenterPolicy.js" as ControlCenterPolicy
import "."

AnchoredPopup {
    id: root

    accessibleName: "Control Center"

    readonly property real screenMaxHeight: {
        const scr = (root.parentWindow && root.parentWindow.screen) ? root.parentWindow.screen : null;
        if (scr && scr.height > 0) {
            return Math.max(260, scr.height - (ConfigService.barHeight + (ConfigService.barFloating ? ConfigService.barEdgeOffset : 0) + 28));
        }
        return 620;
    }

    // Lock the mapped xdg_popup height while visible so inline page switches
    // (Overview <-> Network/Audio/Display/Power) or background updates (MPRIS,
    // Wi-Fi scan results) never resize a live Wayland PopupWindow surface.
    property real _lockedHeight: 0
    readonly property real _computedHeight: ControlCenterPolicy.lockedPopupHeight(
        false, 0, controlCenter.implicitHeight, root.screenMaxHeight)

    implicitWidth: controlCenter.implicitWidth
    implicitHeight: ControlCenterPolicy.lockedPopupHeight(
        root.visible, root._lockedHeight, controlCenter.implicitHeight, root.screenMaxHeight)

    onClosed: controlCenter.resetPage()
    Component.onCompleted: {
        if (root.visible && root._lockedHeight <= 0) {
            root._lockedHeight = root._computedHeight;
        }
    }
    onVisibleChanged: {
        if (root.visible) {
            root._lockedHeight = root._computedHeight;
        } else {
            controlCenter.resetPage();
            root._lockedHeight = 0;
        }
    }

    ControlCenter {
        id: controlCenter
        anchors.fill: parent
        embeddedInPopup: true
        parentWindow: root.visible ? root : null
        maxHeight: root.screenMaxHeight
        onCloseRequested: root.close()
    }
}
