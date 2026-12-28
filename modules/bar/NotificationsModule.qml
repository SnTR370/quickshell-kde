import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "../notifications"
import "../../services/notifications/NotificationHistory.js" as History
import "."

Surface {
    id: root

    property var barWindowRef: null
    property string surfaceEdge: barWindowRef ? barWindowRef.edge : ConfigService.barEdge
    property bool popupOpen: false

    readonly property bool isVertical: surfaceEdge === "left" || surfaceEdge === "right"
    readonly property int unreadCount: NotificationService.unreadCount
    readonly property bool hasUnread: NotificationService.hasUnread
    readonly property bool hasCritical: NotificationService.hasCriticalUnread
    readonly property bool dndActive: NotificationService.doNotDisturb
    readonly property string badgeLabel: History.formatBadgeCount(root.unreadCount)

    readonly property string tooltipText: {
        void(I18n.language);
        if (root.popupOpen) return "";
        if (root.dndActive) {
            return root.unreadCount > 0
                ? I18n.tr("bar.notificationsDndUnreadTooltip", { count: root.unreadCount })
                : I18n.tr("bar.notificationsDndTooltip");
        }
        if (root.unreadCount > 0) {
            return I18n.trn("bar.notificationsUnreadOne", "bar.notificationsUnreadMany", root.unreadCount);
        }
        return I18n.tr("bar.notificationsTooltip");
    }

    function toggleCenter() {
        PopupService.toggle(root, root.popupOpen, v => { root.popupOpen = v; }, "notifications");
    }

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

    implicitHeight: root.isVertical ? BarStyle.verticalItemHeight : BarStyle.itemHeight
    implicitWidth: root.isVertical
        ? BarStyle.controlSize
        : Math.max(BarStyle.controlSize, contentRow.implicitWidth + (root.hasUnread ? BarStyle.horizontalPadding : 8))
    elevation: 0
    radius: Theme.radiusSmall
    borderVisible: root.activeFocus
    border.color: Theme.accent
    border.width: root.activeFocus ? 2 : 0
    color: notifMouse.pressed
        ? Theme.pressFill
        : (root.popupOpen
            ? Theme.alpha(Theme.primary, 0.20)
            : (notifMouse.containsMouse
                ? Theme.hoverFill
                : (root.hasCritical
                    ? Theme.alpha(Theme.error, 0.14)
                    : (root.dndActive ? Theme.alpha(Theme.warning, 0.10) : "transparent"))))

    activeFocusOnTab: root.visible && root.enabled
    Accessible.role: Accessible.Button
    Accessible.name: root.tooltipText.length > 0 ? root.tooltipText : I18n.tr("notifications.title")
    Accessible.focusable: true
    Accessible.focused: root.activeFocus
    Accessible.onPressAction: root.toggleCenter()

    Keys.onPressed: event => {
        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) {
            event.accepted = true;
            root.toggleCenter();
        } else if (event.key === Qt.Key_Escape && root.popupOpen) {
            event.accepted = true;
            root.popupOpen = false;
        }
    }

    RowLayout {
        id: contentRow
        anchors.centerIn: parent
        spacing: Math.max(3, BarStyle.moduleSpacing - 2)

        Item {
            implicitWidth: BarStyle.iconSize + (root.isVertical && root.hasUnread ? 4 : 0)
            implicitHeight: BarStyle.iconSize

            SvgIcon {
                anchors.centerIn: parent
                icon: root.dndActive ? "notifications-disabled" : "notifications"
                fallbackIcon: "dialog-information"
                size: BarStyle.iconSize
                color: root.popupOpen
                    ? Theme.primary
                    : (root.hasCritical
                        ? Theme.error
                        : (root.dndActive
                            ? Theme.warning
                            : (root.hasUnread ? Theme.primary : Theme.foreground)))
            }

            // Compact dot in vertical bars when space is too narrow for numeric pill
            Rectangle {
                visible: root.isVertical && root.hasUnread
                anchors.top: parent.top
                anchors.right: parent.right
                width: 6
                height: 6
                radius: 3
                color: root.hasCritical ? Theme.error : Theme.primary
            }
        }

        // Unread count pill in horizontal bars
        Rectangle {
            visible: !root.isVertical && root.hasUnread
            implicitWidth: Math.max(16, countLabel.implicitWidth + 8)
            implicitHeight: 16
            radius: 8
            color: root.hasCritical ? Theme.error : Theme.primary

            Text {
                id: countLabel
                anchors.centerIn: parent
                text: root.badgeLabel
                color: Theme.contrastColor(root.hasCritical ? Theme.error : Theme.primary)
                font.family: Theme.fontFamilyMono
                font.pixelSize: Math.max(9, BarStyle.captionSize - 1)
                font.weight: Font.Bold
            }
        }
    }

    Tooltip {
        parentWindow: root.barWindowRef || root.Window.window
        anchorItem: root
        edge: root.surfaceEdge
        text: root.tooltipText
        show: root.tooltipText.length > 0 && notifMouse.containsMouse && !notifMouse.pressed
    }

    MouseArea {
        id: notifMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        acceptedButtons: Qt.LeftButton | Qt.MiddleButton
        onClicked: mouse => {
            if (mouse.button === Qt.MiddleButton) {
                NotificationService.toggleDoNotDisturb();
            } else {
                root.toggleCenter();
            }
        }
    }

    Loader {
        id: centerPopupLoader
        active: root.popupOpen
        sourceComponent: NotificationCenterPopup {
            parentWindow: root.barWindowRef || root.Window.window
            anchorItem: root
            edge: root.surfaceEdge
            popupKind: "notifications"
            onClosed: root.popupOpen = false
        }
    }
}
