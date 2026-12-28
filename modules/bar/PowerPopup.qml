import QtQuick
import QtQuick.Layouts
import Quickshell
import "../../services"
import "../../components"

AnchoredPopup {
    id: root

    backgroundOpacity: ConfigService.powerPopupOpacity
    uiScale: ConfigService.powerPopupScale
    implicitWidth: root.clampPopupWidth(root.sp(204, 170))
    implicitHeight: root.clampPopupHeight(powerCol.implicitHeight + root.sp(20, 14))

    property bool dryRun: false
    signal actionTriggered()
    signal sessionActionRequested(string action)

    function triggerSessionAction(action) {
        root.sessionActionRequested(action);
        root.actionTriggered();
        return SessionService.dispatch(action, root.dryRun);
    }

    ColumnLayout {
        id: powerCol
        anchors.fill: parent
        anchors.margins: root.sp(10, 7)
        spacing: root.sp(5, 3)

        Text {
            text: I18n.tr("session.title")
            color: Theme.foregroundMuted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeCaption
            font.weight: Font.DemiBold
            Layout.leftMargin: 6
            Layout.bottomMargin: 2
        }

        Rectangle {
            Layout.fillWidth: true
            height: 1
            color: Theme.divider
        }

        // Lock
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: root.sp(32, 26)
            radius: Theme.radiusSmall
            color: lockMouse.pressed ? Theme.pressFill : (lockMouse.containsMouse ? Theme.hoverFill : "transparent")
            Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 8
                spacing: 8

                SvgIcon {
                    icon: "system-lock-screen"
                    size: 16
                    color: Theme.foreground
                }

                Text {
                    text: I18n.tr("session.lock")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                }
            }

            MouseArea {
                id: lockMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.triggerSessionAction("lock")
            }
        }

        // Log Out
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: root.sp(32, 26)
            radius: Theme.radiusSmall
            color: logoutMouse.pressed ? Theme.pressFill : (logoutMouse.containsMouse ? Theme.hoverFill : "transparent")
            Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 8
                spacing: 8

                SvgIcon {
                    icon: "system-log-out"
                    size: 16
                    color: Theme.foreground
                }

                Text {
                    text: I18n.tr("session.logoutEllipsis")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                }
            }

            MouseArea {
                id: logoutMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.triggerSessionAction("logout")
            }
        }

        // Restart
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: root.sp(32, 26)
            radius: Theme.radiusSmall
            color: rebootMouse.pressed ? Theme.alpha(Theme.warning, 0.24) : (rebootMouse.containsMouse ? Theme.alpha(Theme.warning, 0.14) : "transparent")
            Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 8
                spacing: 8

                SvgIcon {
                    icon: "system-reboot"
                    size: 16
                    color: Theme.warning
                }

                Text {
                    text: I18n.tr("session.rebootEllipsis")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                }
            }

            MouseArea {
                id: rebootMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.triggerSessionAction("reboot")
            }
        }

        // Shut Down
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: root.sp(32, 26)
            radius: Theme.radiusSmall
            color: shutdownMouse.pressed ? Theme.alpha(Theme.error, 0.26) : (shutdownMouse.containsMouse ? Theme.alpha(Theme.error, 0.16) : "transparent")
            Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 8
                spacing: 8

                SvgIcon {
                    icon: "system-shutdown"
                    size: 16
                    color: Theme.error
                }

                Text {
                    text: I18n.tr("session.shutdownEllipsis")
                    color: Theme.error
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                    font.bold: true
                }
            }

            MouseArea {
                id: shutdownMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.triggerSessionAction("shutdown")
            }
        }

        // Fail-closed confirmation error banner (shown only after a failed prompt)
        Rectangle {
            Layout.fillWidth: true
            visible: SessionService.lastError.length > 0
            implicitHeight: errorText.implicitHeight + 10
            radius: Theme.radiusSmall
            color: Theme.alpha(Theme.error, 0.14)
            border.color: Theme.alpha(Theme.error, 0.45)
            border.width: 1

            Text {
                id: errorText
                anchors.fill: parent
                anchors.margins: 5
                text: SessionService.lastErrorSummary + "\n" + SessionService.lastError
                color: Theme.error
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeCaption
                wrapMode: Text.Wrap
            }
        }
    }
}
