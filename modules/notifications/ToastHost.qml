import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland
import "../../services"
import "../../services/core/ScreenGuard.js" as ScreenGuard
import "."

Variants {
    id: root

    model: Quickshell.screens

    PanelWindow {
        id: toastWin
        required property var modelData

        screen: modelData
        color: "transparent"
        readonly property bool hasValidScreen: ScreenGuard.isLiveScreen(modelData, Quickshell.screens)
        visible: toastWin.hasValidScreen && ConfigService.notificationsEnabled && NotificationService.activeToasts.length > 0

        anchors {
            top: true
            right: true
        }

        margins {
            top: 54
            right: 16
        }

        implicitWidth: 340
        implicitHeight: toastColumn.implicitHeight + 20
        exclusionMode: ExclusionMode.Normal
        exclusiveZone: 0

        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.namespace: "quickshell:notifications"

        BackgroundEffect.blurRegion: Region {
            item: (ConfigService.blurEnabled && toastWin.visible && NotificationService.activeToasts.length > 0) ? toastColumn : null
            radius: Theme.radiusLarge
        }

        ColumnLayout {
            id: toastColumn
            anchors.top: parent.top
            anchors.right: parent.right
            spacing: 8

            Repeater {
                model: NotificationService.activeToasts

                NotificationCard {
                    required property var modelData
                    notification: modelData
                    onDismissed: (id, byUser) => NotificationService.dismissToast(id, byUser)
                }
            }
        }
    }
}
