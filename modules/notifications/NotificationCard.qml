import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"

Surface {
    id: root

    property var notification: null
    // byUser is true for explicit dismissals (close button, action invoked)
    // and false for the auto-timeout: only user dismissals close the server
    // notification, so its dock badge persists until attended (DOCK-009).
    signal dismissed(var id, bool byUser)

    implicitWidth: 328
    implicitHeight: layout.implicitHeight + 22
    elevation: 2
    radius: Theme.radiusLarge
    color: Theme.glassSurfaceColor(ConfigService.popupOpacity)
    border.color: root.notification && root.notification.urgency === 2 ? Theme.alpha(Theme.error, 0.75) : Theme.glassBorder
    border.width: 1

    Timer {
        id: autoDismissTimer
        interval: 5000
        running: true
        repeat: false
        onTriggered: {
            if (root.notification) {
                root.dismissed(root.notification.id, false);
            }
        }
    }

    ColumnLayout {
        id: layout
        anchors.fill: parent
        anchors.margins: 12
        spacing: 8

        // Header: App icon, name, and dismiss button
        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            SvgIcon {
                icon: (root.notification && root.notification.appIcon) ? root.notification.appIcon : "dialog-information"
                fallbackIcon: "dialog-information"
                size: 20
            }

            Text {
                text: (root.notification && root.notification.appName) ? root.notification.appName : I18n.tr("common.notification")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall
                font.bold: true
                textFormat: Text.PlainText
                elide: Text.ElideRight
                Layout.fillWidth: true
            }

            IconButton {
                size: 20
                icon: "window-close"
                iconColor: Theme.foregroundMuted
                onClicked: {
                    if (root.notification) {
                        root.dismissed(root.notification.id, true);
                    }
                }
            }
        }

        // Summary Title
        Text {
            text: (root.notification && root.notification.summary) ? root.notification.summary : ""
            color: Theme.foreground
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeMedium
            font.bold: true
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            Layout.fillWidth: true
            visible: text.length > 0
        }

        // Body Text
        Text {
            text: (root.notification && root.notification.body) ? root.notification.body : ""
            color: Theme.foregroundMuted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeSmall
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            maximumLineCount: 3
            elide: Text.ElideRight
            Layout.fillWidth: true
            visible: text.length > 0
        }

        // Action buttons
        RowLayout {
            Layout.fillWidth: true
            spacing: 6
            visible: root.notification && root.notification.actions && root.notification.actions.length > 0

            Repeater {
                model: (root.notification && root.notification.actions) ? root.notification.actions : []

                Rectangle {
                    id: actBtn
                    required property var modelData
                    implicitHeight: 24
                    implicitWidth: actLabel.implicitWidth + 16
                    radius: Theme.radiusSmall
                    color: actMouse.pressed ? Theme.pressFill : (actMouse.containsMouse ? Theme.hoverFill : Theme.subtleFill)
                    border.width: 1
                    border.color: Theme.divider

                    Text {
                        id: actLabel
                        anchors.centerIn: parent
                        text: actBtn.modelData.text || actBtn.modelData.identifier || I18n.tr("common.action")
                        color: Theme.foreground
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeSmall
                    }

                    MouseArea {
                        id: actMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            actBtn.modelData.invoke();
                            root.dismissed(root.notification.id, true);
                        }
                    }
                }
            }
        }
    }
}
