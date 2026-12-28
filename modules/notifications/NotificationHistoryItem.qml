import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "../../services/notifications/NotificationHistory.js" as History

Rectangle {
    id: root

    property var entry: null
    property real nowMs: Date.now()
    property real uiScale: 1.0
    property bool showAppHeader: true

    property bool expanded: false

    function s(px, minPx) {
        const sc = Math.max(0.80, Math.min(1.30, Number(root.uiScale) || 1.0));
        const floor = (minPx !== undefined && minPx > 0) ? minPx : 1;
        return Math.max(floor, Math.round(px * sc));
    }

    readonly property bool isUnread: Boolean(root.entry && !root.entry.read)
    readonly property bool isCritical: Boolean(root.entry && root.entry.urgency === History.URGENCY_CRITICAL)
    readonly property bool isActive: Boolean(root.entry && root.entry.active)
    readonly property bool isKdeConnect: Boolean(root.entry && root.entry.isKdeConnect)
    readonly property var supportedActions: (root.entry && root.entry.active && root.entry.actions) ? root.entry.actions : []
    readonly property string timeLabel: {
        void(I18n.language);
        if (!root.entry) return "";
        return History.formatTimestamp(root.entry.updatedAt || root.entry.timestamp, root.nowMs, {
            justNow: I18n.tr("notifications.justNow"),
            minutesAgo: function(m) { return I18n.tr("notifications.minutesAgo", { count: m }); },
            formatTime: function(d) { return I18n.formatTime(d, false); },
            formatShortDate: function(d) { return I18n.formatShortDate(d); }
        });
    }

    Layout.fillWidth: true
    implicitHeight: cardCol.implicitHeight + root.s(18, 14)
    radius: Theme.radiusMedium
    color: root.isCritical && root.isUnread
        ? Theme.alpha(Theme.error, Theme.isDarkTheme ? 0.14 : 0.10)
        : (root.isUnread
            ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.12 : 0.08)
            : (cardMouse.containsMouse ? Theme.hoverFill : Theme.subtleFill))
    border.width: 1
    border.color: root.isCritical && root.isUnread
        ? Theme.alpha(Theme.error, 0.55)
        : (root.isUnread ? Theme.alpha(Theme.primary, 0.36) : Theme.divider)

    Behavior on color { enabled: !Theme.reducedMotion; ColorAnimation { duration: Theme.animDurationFast } }
    Behavior on border.color { enabled: !Theme.reducedMotion; ColorAnimation { duration: Theme.animDurationFast } }

    MouseArea {
        id: cardMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: (root.entry && (root.entry.expandable || bodyText.truncated || root.isUnread))
            ? Qt.PointingHandCursor
            : Qt.ArrowCursor
        onClicked: {
            if (!root.entry) return;
            if (!root.entry.read) {
                NotificationService.markRead(root.entry.id);
            }
            if (root.entry.expandable || bodyText.truncated) {
                root.expanded = !root.expanded;
            }
        }
    }

    ColumnLayout {
        id: cardCol
        anchors.fill: parent
        anchors.margins: root.s(9, 7)
        spacing: root.s(5, 4)

        // Top metadata row: optional app icon/name + KDE Connect origin + timestamp + unread dot + dismiss
        RowLayout {
            Layout.fillWidth: true
            spacing: root.s(6, 5)

            SvgIcon {
                visible: root.showAppHeader
                icon: (root.entry && root.entry.appIcon) ? root.entry.appIcon : (root.isKdeConnect ? "kdeconnect" : "dialog-information")
                fallbackIcon: root.isKdeConnect ? "smartphone" : "dialog-information"
                size: root.s(15, 13)
                color: root.isCritical ? Theme.error : Theme.primary
            }

            Text {
                visible: root.showAppHeader
                text: (root.entry && root.entry.appName) ? root.entry.appName : I18n.tr("common.notification")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: root.s(Theme.fontSizeCaption, 10)
                font.weight: Font.DemiBold
                textFormat: Text.PlainText
                elide: Text.ElideRight
                Layout.maximumWidth: root.s(140, 100)
            }

            Badge {
                visible: root.showAppHeader && root.isKdeConnect
                text: "KDE Connect"
                badgeColor: Theme.accent
            }

            Text {
                visible: Boolean(root.entry && root.entry.originName && root.entry.originName.length > 0)
                text: root.entry ? root.entry.originName : ""
                color: Theme.accent
                font.family: Theme.fontFamily
                font.pixelSize: root.s(Math.max(10, Theme.fontSizeCaption - 1), 9)
                font.weight: Font.Medium
                textFormat: Text.PlainText
                elide: Text.ElideRight
                Layout.maximumWidth: root.s(110, 80)
            }

            Item { Layout.fillWidth: true }

            Rectangle {
                visible: root.isUnread
                implicitWidth: 6
                implicitHeight: 6
                radius: 3
                color: root.isCritical ? Theme.error : Theme.primary
            }

            Text {
                visible: root.timeLabel.length > 0
                text: root.timeLabel
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: root.s(Math.max(10, Theme.fontSizeCaption - 1), 9)
                textFormat: Text.PlainText
            }

            IconButton {
                size: root.s(20, 18)
                radius: Theme.radiusSmall
                icon: "window-close"
                iconSize: root.s(11, 10)
                iconColor: Theme.foregroundMuted
                tooltip: I18n.tr("notifications.dismissItem")
                accessibleName: I18n.tr("notifications.dismissItem")
                onClicked: {
                    if (root.entry) {
                        NotificationService.dismissHistoryItem(root.entry.id);
                    }
                }
            }
        }

        // Summary / Title
        Text {
            visible: text.length > 0
            text: (root.entry && root.entry.summary) ? root.entry.summary : ""
            color: Theme.foreground
            font.family: Theme.fontFamily
            font.pixelSize: root.s(Theme.fontSizeSmall + 1, 11)
            font.weight: Font.DemiBold
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            maximumLineCount: root.expanded ? 0 : 2
            elide: root.expanded ? Text.ElideNone : Text.ElideRight
            Layout.fillWidth: true
        }

        // Body text (safe plain text, expandable when long)
        Text {
            id: bodyText
            visible: text.length > 0
            text: (root.entry && root.entry.plainBody) ? root.entry.plainBody : ""
            color: Theme.foregroundMuted
            font.family: Theme.fontFamily
            font.pixelSize: root.s(Theme.fontSizeSmall, 10)
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            maximumLineCount: root.expanded ? 0 : 3
            elide: root.expanded ? Text.ElideNone : Text.ElideRight
            Layout.fillWidth: true
        }

        // Expand / Collapse toggle for long entries
        RowLayout {
            visible: Boolean(root.entry && (root.entry.expandable || bodyText.truncated))
            Layout.fillWidth: true

            Rectangle {
                implicitWidth: expLabel.implicitWidth + 10
                implicitHeight: root.s(20, 18)
                radius: Theme.radiusSmall
                color: expMouse.pressed ? Theme.pressFill : (expMouse.containsMouse ? Theme.hoverFill : "transparent")

                Text {
                    id: expLabel
                    anchors.centerIn: parent
                    text: root.expanded ? I18n.tr("notifications.showLess") : I18n.tr("notifications.showMore")
                    color: Theme.primary
                    font.family: Theme.fontFamily
                    font.pixelSize: root.s(Math.max(10, Theme.fontSizeCaption - 1), 9)
                    font.weight: Font.DemiBold
                }

                MouseArea {
                    id: expMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    Accessible.role: Accessible.Button
                    Accessible.name: expLabel.text
                    onClicked: {
                        if (root.entry && !root.entry.read) {
                            NotificationService.markRead(root.entry.id);
                        }
                        root.expanded = !root.expanded;
                    }
                }
            }

            Item { Layout.fillWidth: true }
        }

        // Live progress bar when active notification carries a freedesktop value hint
        Rectangle {
            visible: Boolean(root.entry && root.entry.active && typeof root.entry.progress === "number")
            Layout.fillWidth: true
            implicitHeight: 5
            radius: 2.5
            color: Theme.alpha(Theme.foreground, Theme.isDarkTheme ? 0.14 : 0.12)

            Rectangle {
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                width: Math.max(0, Math.min(parent.width, parent.width * ((root.entry && typeof root.entry.progress === "number") ? root.entry.progress : 0)))
                radius: 2.5
                color: root.isCritical ? Theme.error : Theme.primary
                Behavior on width { enabled: !Theme.reducedMotion; NumberAnimation { duration: Theme.animDurationFast } }
            }
        }

        // Supported native notification actions (strictly hidden once notification closes)
        Flow {
            visible: root.supportedActions.length > 0
            Layout.fillWidth: true
            Layout.topMargin: 2
            spacing: 6

            Repeater {
                model: root.supportedActions

                Rectangle {
                    id: actBtn
                    required property var modelData
                    implicitWidth: actLabel.implicitWidth + 16
                    implicitHeight: root.s(24, 21)
                    radius: Theme.radiusSmall
                    color: actMouse.pressed ? Theme.pressFill : (actMouse.containsMouse ? Theme.hoverFill : Theme.panelFill)
                    border.width: 1
                    border.color: actMouse.containsMouse ? Theme.alpha(Theme.primary, 0.55) : Theme.divider
                    Behavior on color { enabled: !Theme.reducedMotion; ColorAnimation { duration: Theme.animDurationFast } }

                    Text {
                        id: actLabel
                        anchors.centerIn: parent
                        text: (actBtn.modelData && (actBtn.modelData.text || actBtn.modelData.identifier))
                            ? (actBtn.modelData.text || actBtn.modelData.identifier)
                            : I18n.tr("common.action")
                        color: Theme.foreground
                        font.family: Theme.fontFamily
                        font.pixelSize: root.s(Theme.fontSizeCaption, 10)
                        font.weight: Font.Medium
                        textFormat: Text.PlainText
                    }

                    MouseArea {
                        id: actMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        Accessible.role: Accessible.Button
                        Accessible.name: actLabel.text
                        onClicked: {
                            if (root.entry && actBtn.modelData) {
                                NotificationService.invokeAction(root.entry.id, actBtn.modelData);
                            }
                        }
                    }
                }
            }
        }
    }
}
