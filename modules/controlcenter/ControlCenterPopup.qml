import QtQuick
import "../../services"
import "../../components"
import "ControlCenterPolicy.js" as ControlCenterPolicy
import "."

AnchoredPopup {
    id: root

    accessibleName: I18n.tr("cc.title")
    // Modulates only the popup surface glass background (never text/icons/sliders)
    backgroundOpacity: ConfigService.controlCenterOpacity

    readonly property real screenMaxWidth: {
        const scr = (root.parentWindow && root.parentWindow.screen) ? root.parentWindow.screen : null;
        if (scr && scr.width > 0) {
            return Math.max(280, scr.width - 24);
        }
        return 640;
    }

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

    implicitWidth: ControlCenterPolicy.popupWidth(ConfigService.controlCenterScale, root.screenMaxWidth)
    implicitHeight: ControlCenterPolicy.lockedPopupHeight(
        root.visible, root._lockedHeight, controlCenter.implicitHeight, root.screenMaxHeight)

    Connections {
        target: ConfigService
        function onControlCenterScaleChanged() {
            if (root.visible) {
                root._lockedHeight = 0;
                Qt.callLater(function() {
                    if (root && !root._destroyed && root.visible) {
                        root._lockedHeight = root._computedHeight;
                    }
                });
            }
        }
    }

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
        maxWidth: root.screenMaxWidth
        maxHeight: root.screenMaxHeight
        onCloseRequested: root.close()
    }
}
