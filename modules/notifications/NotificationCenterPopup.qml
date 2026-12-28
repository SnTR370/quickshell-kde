import QtQuick
import "../../services"
import "../../components"
import "."

AnchoredPopup {
    id: root

    accessibleName: I18n.tr("notifications.title")
    backgroundOpacity: ConfigService.notificationCenterOpacity
    uiScale: ConfigService.notificationCenterScale
    implicitWidth: root.clampPopupWidth(root.sp(386, 304))
    implicitHeight: root.clampPopupHeight(root.sp(500, 320))

    onVisibleChanged: {
        if (root.visible && ConfigService.notificationsEnabled && NotificationService.serverStatus === "conflict") {
            NotificationService.checkServerOwnership();
        }
    }

    // Closing the Notification Center after viewing transitions unread items to read
    // so newly arrived items stay visually highlighted while the user reviews them.
    onClosed: {
        if (NotificationService.unreadCount > 0) {
            NotificationService.markAllRead();
        }
    }

    NotificationCenterPanel {
        anchors.fill: parent
        anchors.margins: root.sp(14, 10)
        uiScale: root.uiScale
        useInternalScroll: true
        showHeader: true
        parentWindow: root
        onCloseRequested: root.close()
    }
}
