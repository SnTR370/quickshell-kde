import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import "../../services"
import "../../components"
import "../../services/notifications/NotificationHistory.js" as History
import "."

ColumnLayout {
    id: root

    property real uiScale: 1.0
    property bool useInternalScroll: true
    property bool showHeader: true
    property var parentWindow: null

    // View mode: grouped by application (default) or flat chronological feed.
    property bool groupedView: true
    property var collapsedGroups: ({})
    property real nowMs: Date.now()

    signal closeRequested()
    signal openSettingsRequested()

    function s(px, minPx) {
        const sc = Math.max(0.80, Math.min(1.30, Number(root.uiScale) || 1.0));
        const floor = (minPx !== undefined && minPx > 0) ? minPx : 1;
        return Math.max(floor, Math.round(px * sc));
    }

    function isGroupCollapsed(groupKey) {
        return Boolean(root.collapsedGroups && root.collapsedGroups[groupKey] === true);
    }

    function toggleGroupCollapsed(groupKey) {
        const next = Object.assign({}, root.collapsedGroups || {});
        next[groupKey] = !next[groupKey];
        root.collapsedGroups = next;
    }

    readonly property bool hasAnyKdeConnect: {
        const list = NotificationService.notificationsHistory || [];
        for (let i = 0; i < list.length; i++) {
            if (list[i] && list[i].isKdeConnect) return true;
        }
        return false;
    }

    spacing: root.s(10, 7)

    // Keep relative timestamps fresh strictly while the center is visible and non-empty
    Timer {
        interval: 30000
        repeat: true
        running: root.visible && NotificationService.historyCount > 0
        onTriggered: root.nowMs = Date.now()
    }

    onVisibleChanged: {
        if (root.visible) {
            root.nowMs = Date.now();
        }
    }

    // Optional Standalone Header (shown inside NotificationCenterPopup; omitted
    // inside Control Center where the parent provides the back/title header)
    RowLayout {
        visible: root.showHeader
        Layout.fillWidth: true
        spacing: root.s(10, 7)

        Rectangle {
            implicitWidth: root.s(30, 26)
            implicitHeight: root.s(30, 26)
            radius: Math.round(implicitWidth / 2)
            color: NotificationService.doNotDisturb
                ? Theme.alpha(Theme.warning, Theme.isDarkTheme ? 0.18 : 0.13)
                : Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.18 : 0.13)
            border.width: 1
            border.color: NotificationService.doNotDisturb
                ? Theme.alpha(Theme.warning, 0.36)
                : Theme.alpha(Theme.primary, 0.34)

            SvgIcon {
                anchors.centerIn: parent
                icon: NotificationService.doNotDisturb ? "notifications-disabled" : "notifications"
                fallbackIcon: "dialog-information"
                size: root.s(15, 13)
                color: NotificationService.doNotDisturb ? Theme.warning : Theme.primary
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 1

            RowLayout {
                Layout.fillWidth: true
                spacing: 6

                Text {
                    text: I18n.tr("notifications.title")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: root.s(Theme.fontSizeMedium, 12)
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }

                Badge {
                    visible: NotificationService.unreadCount > 0
                    text: History.formatBadgeCount(NotificationService.unreadCount)
                    badgeColor: NotificationService.hasCriticalUnread ? Theme.error : Theme.primary
                }
            }

            Text {
                text: NotificationService.doNotDisturb
                    ? I18n.tr("notifications.dndActiveSubtitle")
                    : (NotificationService.historyCount > 0
                        ? I18n.trn("notifications.countOne", "notifications.countMany", NotificationService.historyCount)
                        : I18n.tr("notifications.allCaughtUp"))
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: root.s(Math.max(10, Theme.fontSizeCaption - 1), 9)
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
        }

        IconButton {
            parentWindow: root.parentWindow
            size: root.s(26, 22)
            radius: Math.round(size / 2)
            backgroundColor: Theme.subtleFill
            icon: "window-close"
            iconSize: root.s(13, 11)
            iconColor: Theme.foreground
            tooltip: I18n.tr("common.close")
            onClicked: root.closeRequested()
        }
    }

    // Action Toolbar: Do Not Disturb + View Mode + Mark Read / Clear All
    RowLayout {
        Layout.fillWidth: true
        spacing: root.s(6, 4)

        // Do Not Disturb Toggle Pill
        Rectangle {
            id: dndPill
            implicitWidth: dndRow.implicitWidth + root.s(16, 12)
            implicitHeight: root.s(28, 24)
            radius: Theme.radiusSmall
            color: NotificationService.doNotDisturb
                ? Theme.alpha(Theme.warning, Theme.isDarkTheme ? 0.22 : 0.15)
                : (dndMouse.pressed ? Theme.pressFill : (dndMouse.containsMouse ? Theme.hoverFill : Theme.subtleFill))
            border.width: 1
            border.color: NotificationService.doNotDisturb
                ? Theme.alpha(Theme.warning, 0.55)
                : Theme.divider
            Behavior on color { enabled: !Theme.reducedMotion; ColorAnimation { duration: Theme.animDurationFast } }

            RowLayout {
                id: dndRow
                anchors.centerIn: parent
                spacing: 5

                SvgIcon {
                    icon: NotificationService.doNotDisturb ? "notifications-disabled" : "notifications"
                    fallbackIcon: "dialog-information"
                    size: root.s(13, 11)
                    color: NotificationService.doNotDisturb ? Theme.warning : Theme.foregroundMuted
                }

                Text {
                    text: I18n.tr("notifications.dnd")
                    color: NotificationService.doNotDisturb ? Theme.foreground : Theme.foregroundMuted
                    font.family: Theme.fontFamily
                    font.pixelSize: root.s(Theme.fontSizeCaption, 10)
                    font.weight: NotificationService.doNotDisturb ? Font.DemiBold : Font.Medium
                }
            }

            MouseArea {
                id: dndMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                Accessible.role: Accessible.CheckBox
                Accessible.name: I18n.tr("notifications.dnd")
                Accessible.checked: NotificationService.doNotDisturb
                onClicked: NotificationService.toggleDoNotDisturb()
            }
        }

        // Grouped / Chronological view toggle (only when history is non-empty)
        Rectangle {
            visible: NotificationService.historyCount > 0
            implicitWidth: viewModeLabel.implicitWidth + root.s(14, 10)
            implicitHeight: root.s(28, 24)
            radius: Theme.radiusSmall
            color: viewMouse.pressed ? Theme.pressFill : (viewMouse.containsMouse ? Theme.hoverFill : Theme.subtleFill)
            border.width: 1
            border.color: Theme.divider

            Text {
                id: viewModeLabel
                anchors.centerIn: parent
                text: root.groupedView ? I18n.tr("notifications.viewGrouped") : I18n.tr("notifications.viewChronological")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: root.s(Theme.fontSizeCaption, 10)
                font.weight: Font.Medium
            }

            MouseArea {
                id: viewMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                Accessible.role: Accessible.Button
                Accessible.name: viewModeLabel.text
                onClicked: root.groupedView = !root.groupedView
            }
        }

        Item { Layout.fillWidth: true }

        // Mark all read button (when unread notifications exist)
        IconButton {
            visible: NotificationService.unreadCount > 0
            parentWindow: root.parentWindow
            size: root.s(26, 22)
            radius: Theme.radiusSmall
            backgroundColor: Theme.subtleFill
            icon: "checkmark"
            fallbackIcon: "dialog-ok-apply"
            iconSize: root.s(13, 11)
            iconColor: Theme.primary
            tooltip: I18n.tr("notifications.markAllRead")
            accessibleName: I18n.tr("notifications.markAllRead")
            onClicked: NotificationService.markAllRead()
        }

        // Clear All button
        IconButton {
            visible: NotificationService.historyCount > 0
            parentWindow: root.parentWindow
            text: I18n.tr("notifications.clearAll")
            size: root.s(26, 22)
            radius: Theme.radiusSmall
            backgroundColor: Theme.subtleFill
            iconColor: Theme.foregroundMuted
            tooltip: I18n.tr("notifications.clearAllTooltip")
            accessibleName: I18n.tr("notifications.clearAll")
            onClicked: NotificationService.clearHistory()
        }
    }

    Rectangle {
        Layout.fillWidth: true
        Layout.preferredHeight: 1
        color: Theme.divider
    }

    // Honest Server Status Banner: Server Disabled (Plasma default)
    Rectangle {
        visible: !ConfigService.notificationsEnabled
        Layout.fillWidth: true
        implicitHeight: disabledCol.implicitHeight + root.s(18, 14)
        radius: Theme.radiusMedium
        color: Theme.subtleFill
        border.width: 1
        border.color: Theme.divider

        ColumnLayout {
            id: disabledCol
            anchors.fill: parent
            anchors.margins: root.s(9, 7)
            spacing: root.s(6, 4)

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                SvgIcon {
                    icon: "dialog-information"
                    size: 16
                    color: Theme.primary
                }

                Text {
                    text: I18n.tr("notifications.serverDisabledTitle")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: root.s(Theme.fontSizeSmall, 10)
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                }
            }

            Text {
                text: I18n.tr("notifications.serverDisabledDesc")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: root.s(Theme.fontSizeCaption, 10)
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 6

                IconButton {
                    text: I18n.tr("notifications.enableServer")
                    size: root.s(26, 22)
                    radius: Theme.radiusSmall
                    backgroundColor: Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.20 : 0.14)
                    iconColor: Theme.primary
                    onClicked: ConfigService.setNotificationsEnabled(true)
                }

                Item { Layout.fillWidth: true }
            }
        }
    }

    // Honest Server Status Banner: D-Bus Ownership Conflict (e.g. plasmashell owns org.freedesktop.Notifications)
    Rectangle {
        visible: ConfigService.notificationsEnabled && NotificationService.serverStatus === "conflict"
        Layout.fillWidth: true
        implicitHeight: conflictCol.implicitHeight + root.s(18, 14)
        radius: Theme.radiusMedium
        color: Theme.alpha(Theme.warning, Theme.isDarkTheme ? 0.14 : 0.10)
        border.width: 1
        border.color: Theme.alpha(Theme.warning, 0.45)

        ColumnLayout {
            id: conflictCol
            anchors.fill: parent
            anchors.margins: root.s(9, 7)
            spacing: root.s(6, 4)

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                SvgIcon {
                    icon: "dialog-warning"
                    size: 16
                    color: Theme.warning
                }

                Text {
                    text: I18n.tr("notifications.serverConflictTitle")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: root.s(Theme.fontSizeSmall, 10)
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                }
            }

            Text {
                text: NotificationService.serverOwnerName.length > 0
                    ? I18n.tr("notifications.serverConflictOwner", { owner: NotificationService.serverOwnerName })
                    : I18n.tr("notifications.serverConflictGeneric")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: root.s(Theme.fontSizeCaption, 10)
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 6

                IconButton {
                    text: I18n.tr("notifications.retryOwnership")
                    icon: "view-refresh"
                    size: root.s(26, 22)
                    radius: Theme.radiusSmall
                    backgroundColor: Theme.subtleFill
                    iconColor: Theme.foreground
                    onClicked: NotificationService.checkServerOwnership()
                }

                Item { Layout.fillWidth: true }
            }
        }
    }

    // Useful Empty State
    Rectangle {
        visible: NotificationService.historyCount === 0
        Layout.fillWidth: true
        Layout.fillHeight: root.useInternalScroll
        implicitHeight: Math.max(root.s(156, 128), emptyCol.implicitHeight + root.s(32, 24))
        radius: Theme.radiusMedium
        color: Theme.subtleFill
        border.width: 1
        border.color: Theme.divider

        ColumnLayout {
            id: emptyCol
            anchors.centerIn: parent
            width: Math.max(0, parent.width - root.s(32, 24))
            spacing: root.s(8, 6)

            Rectangle {
                Layout.alignment: Qt.AlignHCenter
                implicitWidth: root.s(42, 34)
                implicitHeight: root.s(42, 34)
                radius: Math.round(implicitWidth / 2)
                color: NotificationService.doNotDisturb
                    ? Theme.alpha(Theme.warning, Theme.isDarkTheme ? 0.16 : 0.12)
                    : Theme.panelFill
                border.width: 1
                border.color: Theme.divider

                SvgIcon {
                    anchors.centerIn: parent
                    icon: NotificationService.doNotDisturb ? "notifications-disabled" : "notifications"
                    fallbackIcon: "dialog-information"
                    size: root.s(20, 16)
                    color: NotificationService.doNotDisturb ? Theme.warning : Theme.foregroundMuted
                }
            }

            Text {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                text: NotificationService.doNotDisturb
                    ? I18n.tr("notifications.emptyDndTitle")
                    : I18n.tr("notifications.emptyTitle")
                color: Theme.foreground
                font.family: Theme.fontFamily
                font.pixelSize: root.s(Theme.fontSizeSmall + 1, 11)
                font.weight: Font.DemiBold
                wrapMode: Text.Wrap
            }

            Text {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                text: NotificationService.doNotDisturb
                    ? I18n.tr("notifications.emptyDndHint")
                    : I18n.tr("notifications.emptyHint")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: root.s(Theme.fontSizeCaption, 10)
                wrapMode: Text.Wrap
            }
        }
    }

    // Scrollable History List (when standalone in NotificationCenterPopup)
    ScrollView {
        id: historyScroll
        visible: root.useInternalScroll && NotificationService.historyCount > 0
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        contentWidth: availableWidth
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

        ColumnLayout {
            width: Math.max(0, historyScroll.availableWidth)
            spacing: root.s(8, 6)

            // Grouped by Application (chronologically ordered)
            Repeater {
                model: root.groupedView ? NotificationService.groupedHistory : []

                Rectangle {
                    id: groupCard
                    required property var modelData
                    readonly property bool collapsed: {
                        void(root.collapsedGroups);
                        return root.isGroupCollapsed(groupCard.modelData.groupKey);
                    }
                    Layout.fillWidth: true
                    implicitHeight: groupCol.implicitHeight + root.s(14, 10)
                    radius: Theme.radiusMedium
                    color: Theme.panelFill
                    border.width: 1
                    border.color: groupCard.modelData.hasCritical && groupCard.modelData.unreadCount > 0
                        ? Theme.alpha(Theme.error, 0.45)
                        : Theme.divider

                    ColumnLayout {
                        id: groupCol
                        anchors.fill: parent
                        anchors.margins: root.s(7, 5)
                        spacing: root.s(6, 4)

                        // App Group Header Row
                        RowLayout {
                            Layout.fillWidth: true
                            Layout.leftMargin: 2
                            Layout.rightMargin: 2
                            spacing: root.s(7, 5)

                            Item {
                                Layout.fillWidth: true
                                implicitHeight: grpHdrRow.implicitHeight

                                RowLayout {
                                    id: grpHdrRow
                                    anchors.fill: parent
                                    spacing: root.s(7, 5)

                                    SvgIcon {
                                        icon: groupCard.modelData.appIcon || (groupCard.modelData.isKdeConnect ? "kdeconnect" : "dialog-information")
                                        fallbackIcon: groupCard.modelData.isKdeConnect ? "smartphone" : "dialog-information"
                                        size: root.s(16, 14)
                                        color: groupCard.modelData.hasCritical ? Theme.error : Theme.primary
                                    }

                                    Text {
                                        text: groupCard.modelData.appName || I18n.tr("common.notification")
                                        color: Theme.foreground
                                        font.family: Theme.fontFamily
                                        font.pixelSize: root.s(Theme.fontSizeSmall, 10)
                                        font.weight: Font.DemiBold
                                        textFormat: Text.PlainText
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }

                                    Badge {
                                        visible: Boolean(groupCard.modelData.isKdeConnect)
                                        text: "KDE Connect"
                                        badgeColor: Theme.accent
                                    }

                                    Badge {
                                        text: String(groupCard.modelData.count)
                                        badgeColor: groupCard.modelData.unreadCount > 0
                                            ? (groupCard.modelData.hasCritical ? Theme.error : Theme.primary)
                                            : Theme.foregroundMuted
                                    }

                                    SvgIcon {
                                        icon: groupCard.collapsed ? "go-next" : "go-down"
                                        fallbackIcon: "arrow-down"
                                        size: root.s(12, 10)
                                        color: Theme.foregroundMuted
                                    }
                                }

                                MouseArea {
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: root.toggleGroupCollapsed(groupCard.modelData.groupKey)
                                }
                            }

                            IconButton {
                                parentWindow: root.parentWindow
                                size: root.s(22, 18)
                                radius: Theme.radiusSmall
                                icon: "window-close"
                                iconSize: root.s(11, 10)
                                iconColor: Theme.foregroundMuted
                                tooltip: I18n.tr("notifications.dismissGroup")
                                accessibleName: I18n.tr("notifications.dismissGroup")
                                onClicked: NotificationService.dismissGroup(groupCard.modelData.groupKey)
                            }
                        }

                        // Group Items
                        ColumnLayout {
                            visible: !groupCard.collapsed
                            Layout.fillWidth: true
                            spacing: root.s(5, 4)

                            Repeater {
                                model: groupCard.modelData.items

                                NotificationHistoryItem {
                                    required property var modelData
                                    entry: modelData
                                    nowMs: root.nowMs
                                    uiScale: root.uiScale
                                    showAppHeader: false
                                }
                            }
                        }
                    }
                }
            }

            // Flat Chronological Feed
            Repeater {
                model: !root.groupedView ? NotificationService.notificationsHistory : []

                NotificationHistoryItem {
                    required property var modelData
                    entry: modelData
                    nowMs: root.nowMs
                    uiScale: root.uiScale
                    showAppHeader: true
                }
            }
        }
    }

    // Inline Non-Scrolling History List (when embedded in Control Center's single ScrollView)
    ColumnLayout {
        visible: !root.useInternalScroll && NotificationService.historyCount > 0
        Layout.fillWidth: true
        spacing: root.s(8, 6)

        Repeater {
            model: root.groupedView ? NotificationService.groupedHistory : []

            Rectangle {
                id: inlineGroupCard
                required property var modelData
                readonly property bool collapsed: {
                    void(root.collapsedGroups);
                    return root.isGroupCollapsed(inlineGroupCard.modelData.groupKey);
                }
                Layout.fillWidth: true
                implicitHeight: inlineGroupCol.implicitHeight + root.s(14, 10)
                radius: Theme.radiusMedium
                color: Theme.panelFill
                border.width: 1
                border.color: inlineGroupCard.modelData.hasCritical && inlineGroupCard.modelData.unreadCount > 0
                    ? Theme.alpha(Theme.error, 0.45)
                    : Theme.divider

                ColumnLayout {
                    id: inlineGroupCol
                    anchors.fill: parent
                    anchors.margins: root.s(7, 5)
                    spacing: root.s(6, 4)

                    RowLayout {
                        Layout.fillWidth: true
                        Layout.leftMargin: 2
                        Layout.rightMargin: 2
                        spacing: root.s(7, 5)

                        Item {
                            Layout.fillWidth: true
                            implicitHeight: inlineGrpRow.implicitHeight

                            RowLayout {
                                id: inlineGrpRow
                                anchors.fill: parent
                                spacing: root.s(7, 5)

                                SvgIcon {
                                    icon: inlineGroupCard.modelData.appIcon || (inlineGroupCard.modelData.isKdeConnect ? "kdeconnect" : "dialog-information")
                                    fallbackIcon: inlineGroupCard.modelData.isKdeConnect ? "smartphone" : "dialog-information"
                                    size: root.s(16, 14)
                                    color: inlineGroupCard.modelData.hasCritical ? Theme.error : Theme.primary
                                }

                                Text {
                                    text: inlineGroupCard.modelData.appName || I18n.tr("common.notification")
                                    color: Theme.foreground
                                    font.family: Theme.fontFamily
                                    font.pixelSize: root.s(Theme.fontSizeSmall, 10)
                                    font.weight: Font.DemiBold
                                    textFormat: Text.PlainText
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }

                                Badge {
                                    visible: Boolean(inlineGroupCard.modelData.isKdeConnect)
                                    text: "KDE Connect"
                                    badgeColor: Theme.accent
                                }

                                Badge {
                                    text: String(inlineGroupCard.modelData.count)
                                    badgeColor: inlineGroupCard.modelData.unreadCount > 0
                                        ? (inlineGroupCard.modelData.hasCritical ? Theme.error : Theme.primary)
                                        : Theme.foregroundMuted
                                }

                                SvgIcon {
                                    icon: inlineGroupCard.collapsed ? "go-next" : "go-down"
                                    fallbackIcon: "arrow-down"
                                    size: root.s(12, 10)
                                    color: Theme.foregroundMuted
                                }
                            }

                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: root.toggleGroupCollapsed(inlineGroupCard.modelData.groupKey)
                            }
                        }

                        IconButton {
                            parentWindow: root.parentWindow
                            size: root.s(22, 18)
                            radius: Theme.radiusSmall
                            icon: "window-close"
                            iconSize: root.s(11, 10)
                            iconColor: Theme.foregroundMuted
                            tooltip: I18n.tr("notifications.dismissGroup")
                            accessibleName: I18n.tr("notifications.dismissGroup")
                            onClicked: NotificationService.dismissGroup(inlineGroupCard.modelData.groupKey)
                        }
                    }

                    ColumnLayout {
                        visible: !inlineGroupCard.collapsed
                        Layout.fillWidth: true
                        spacing: root.s(5, 4)

                        Repeater {
                            model: inlineGroupCard.modelData.items

                            NotificationHistoryItem {
                                required property var modelData
                                entry: modelData
                                nowMs: root.nowMs
                                uiScale: root.uiScale
                                showAppHeader: false
                            }
                        }
                    }
                }
            }
        }

        Repeater {
            model: !root.groupedView ? NotificationService.notificationsHistory : []

            NotificationHistoryItem {
                required property var modelData
                entry: modelData
                nowMs: root.nowMs
                uiScale: root.uiScale
                showAppHeader: true
            }
        }
    }

    // Honest local-history footnote (never claims unsupported remote device dismissal)
    Text {
        visible: NotificationService.historyCount > 0
        Layout.fillWidth: true
        text: root.hasAnyKdeConnect
            ? I18n.tr("notifications.remoteHistoryNote")
            : I18n.tr("notifications.sessionHistoryNote")
        color: Theme.foregroundMuted
        font.family: Theme.fontFamily
        font.pixelSize: root.s(Math.max(9, Theme.fontSizeCaption - 1), 9)
        wrapMode: Text.Wrap
        horizontalAlignment: Text.AlignHCenter
    }
}
