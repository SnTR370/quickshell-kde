import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "ControlCenterPolicy.js" as ControlCenterPolicy

ColumnLayout {
    id: root

    property real uiScale: 1.0
    spacing: root.s(10, 7)

    function s(px, minPx) {
        return ControlCenterPolicy.scaledPx(px, root.uiScale, minPx);
    }

    readonly property int pct: Math.max(0, Math.min(100, Math.round(PowerService.percentage * 100)))
    readonly property color statusAccent: PowerService.isPresent
        ? (PowerService.isCharging ? Theme.success : (root.pct <= 20 ? Theme.error : (root.pct <= 40 ? Theme.warning : Theme.primary)))
        : Theme.primary

    // Battery / AC Power Summary Card
    Surface {
        Layout.fillWidth: true
        implicitHeight: summaryCol.implicitHeight + 22
        elevation: 0
        radius: Theme.radiusMedium
        color: Theme.subtleFill
        border.color: Theme.divider

        ColumnLayout {
            id: summaryCol
            anchors.fill: parent
            anchors.margins: 12
            spacing: 8

            RowLayout {
                Layout.fillWidth: true
                spacing: 10

                Rectangle {
                    implicitWidth: root.s(34, 28)
                    implicitHeight: root.s(34, 28)
                    radius: Math.round(implicitWidth / 2)
                    color: Theme.alpha(root.statusAccent, Theme.isDarkTheme ? 0.20 : 0.14)
                    border.width: 1
                    border.color: Theme.alpha(root.statusAccent, 0.40)

                    SvgIcon {
                        anchors.centerIn: parent
                        icon: !PowerService.isPresent
                            ? "battery-ac-adapter"
                            : (PowerService.isCharging ? "battery-charging" : (root.pct > 80 ? "battery-100" : (root.pct > 60 ? "battery-080" : (root.pct > 40 ? "battery-060" : (root.pct > 20 ? "battery-040" : "battery-020")))))
                        size: root.s(17, 14)
                        color: root.statusAccent
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2

                    Text {
                        text: PowerService.isPresent ? (root.pct + "% • " + PowerService.stateText) : "AC Power Connected"
                        color: Theme.foreground
                        font.family: Theme.fontFamily
                        font.pixelSize: root.s(Theme.fontSizeSmall + 1, 10)
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }

                    Text {
                        text: PowerService.isPresent
                            ? (PowerService.remainingTimeText.length > 0
                                ? PowerService.remainingTimeText
                                : (PowerService.isPluggedIn ? "Connected to AC adapter" : "Running on battery"))
                            : "No internal battery detected on this system"
                        color: Theme.foregroundMuted
                        font.family: Theme.fontFamily
                        font.pixelSize: root.s(Theme.fontSizeCaption, 9)
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                }

                Badge {
                    visible: PowerService.powerWattsText.length > 0
                    text: PowerService.powerWattsText
                    badgeColor: root.statusAccent
                }
            }

            // Clean charge level bar (battery systems only)
            Rectangle {
                visible: PowerService.isPresent
                Layout.fillWidth: true
                implicitHeight: 7
                radius: 3.5
                color: Theme.alpha(Theme.foreground, Theme.isDarkTheme ? 0.12 : 0.10)

                Rectangle {
                    anchors.left: parent.left
                    anchors.top: parent.top
                    anchors.bottom: parent.bottom
                    width: Math.max(0, Math.min(parent.width, parent.width * (root.pct / 100.0)))
                    radius: 3.5
                    color: root.statusAccent
                    Behavior on width { NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing } }
                }
            }

            // Secondary metadata (power source + battery health when genuinely supported)
            RowLayout {
                visible: PowerService.isPresent && (PowerService.healthSupported || PowerService.batteryModel.length > 0)
                Layout.fillWidth: true
                spacing: 8

                Text {
                    visible: PowerService.batteryModel.length > 0
                    text: PowerService.batteryModel
                    color: Theme.foregroundMuted
                    font.family: Theme.fontFamily
                    font.pixelSize: Math.max(10, Theme.fontSizeCaption - 1)
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }

                Item {
                    visible: PowerService.batteryModel.length === 0
                    Layout.fillWidth: true
                }

                Text {
                    visible: PowerService.healthSupported && PowerService.healthPercentage > 0
                    text: "Health " + Math.round(PowerService.healthPercentage) + "%"
                    color: Theme.foregroundMuted
                    font.family: Theme.fontFamilyMono
                    font.pixelSize: Math.max(10, Theme.fontSizeCaption - 1)
                }
            }
        }
    }

    // Power Profiles Section (honestly hidden/explained when unsupported)
    Surface {
        Layout.fillWidth: true
        implicitHeight: profilesCol.implicitHeight + 22
        elevation: 0
        radius: Theme.radiusMedium
        color: Theme.subtleFill
        border.color: Theme.divider

        ColumnLayout {
            id: profilesCol
            anchors.fill: parent
            anchors.margins: 12
            spacing: 8

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                SvgIcon {
                    icon: "speedometer"
                    size: 15
                    color: PowerService.powerProfilesAvailable ? Theme.primary : Theme.foregroundMuted
                }

                Text {
                    text: "Power Profile"
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                }

                Badge {
                    visible: PowerService.powerProfilesAvailable && PowerService.activeProfileName.length > 0
                    text: PowerService.activeProfileName
                    badgeColor: Theme.primary
                }
            }

            RowLayout {
                visible: PowerService.powerProfilesAvailable && PowerService.availableProfiles.length > 0
                Layout.fillWidth: true
                spacing: 6

                Repeater {
                    model: PowerService.availableProfiles

                    Rectangle {
                        id: profBtn
                        required property var modelData
                        readonly property bool isCurrent: PowerService.activeProfile === modelData.id
                        Layout.fillWidth: true
                        implicitHeight: root.s(34, 28)
                        radius: Theme.radiusSmall
                        color: profBtn.isCurrent
                            ? Theme.primary
                            : (profMouse.pressed ? Theme.pressFill : (profMouse.containsMouse ? Theme.hoverFill : Theme.subtleFill))
                        border.width: 1
                        border.color: profBtn.isCurrent ? Theme.alpha(Theme.contrastColor(Theme.primary), 0.25) : Theme.divider
                        Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }

                        Text {
                            anchors.centerIn: parent
                            text: profBtn.modelData.name
                            color: profBtn.isCurrent ? Theme.contrastColor(Theme.primary) : Theme.foreground
                            font.family: Theme.fontFamily
                            font.pixelSize: root.s(Theme.fontSizeCaption, 9)
                            font.weight: profBtn.isCurrent ? Font.DemiBold : Font.Medium
                            elide: Text.ElideRight
                        }

                        MouseArea {
                            id: profMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: PowerService.setPowerProfile(profBtn.modelData.id)
                        }
                    }
                }
            }

            Text {
                visible: PowerService.powerProfilesAvailable && PowerService.degradationText.length > 0
                text: PowerService.degradationText
                color: Theme.warning
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeCaption
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }

            Text {
                visible: !PowerService.powerProfilesAvailable
                text: "Power profiles unavailable on this system (no active power-profiles-daemon or tuned-ppd service)."
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeCaption
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
    }
}
