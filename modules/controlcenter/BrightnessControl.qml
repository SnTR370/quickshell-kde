import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"

Surface {
    id: root

    property bool showWhenUnsupported: true
    property var parentWindow: null
    readonly property bool showHeaderDisplayName: BrightnessService.supported && (!BrightnessService.displays || BrightnessService.displays.length <= 1) && BrightnessService.controlledDisplayName.length > 0
    signal actionTriggered()

    visible: BrightnessService.supported || showWhenUnsupported
    Layout.fillWidth: true
    implicitHeight: mainLayout.implicitHeight + 24
    elevation: 0
    radius: Theme.radiusMedium
    color: Theme.subtleFill
    border.color: Theme.divider

    ColumnLayout {
        id: mainLayout
        anchors.fill: parent
        anchors.margins: 12
        spacing: 10

        // Header
        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            SvgIcon {
                icon: BrightnessService.brightness > 0.5 ? "brightness-high" : "brightness-low"
                size: 16
                color: BrightnessService.supported ? Theme.warning : Theme.foregroundMuted
            }

            Text {
                text: "Brightness"
                color: Theme.foreground
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall
                font.bold: true
            }

            Text {
                text: BrightnessService.controlledDisplayName ? ("• " + BrightnessService.controlledDisplayName) : ""
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall - 1
                elide: Text.ElideRight
                Layout.fillWidth: true
                visible: root.showHeaderDisplayName
            }

            Item {
                Layout.fillWidth: true
                visible: !root.showHeaderDisplayName
            }

            IconButton {
                parentWindow: root.parentWindow
                size: 24
                icon: "preferences-system"
                iconSize: 14
                iconColor: Theme.foreground
                tooltip: "Display Settings"
                onClicked: {
                    root.actionTriggered();
                    KWinService.toggleKdeSettings("kcm_kscreen");
                }
            }
        }

        // State 1: Unsupported
        RowLayout {
            visible: !BrightnessService.supported
            Layout.fillWidth: true
            spacing: 8

            Text {
                text: "Backlight control unavailable on this display"
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall
                Layout.fillWidth: true
            }

            Badge {
                text: "Unsupported"
                badgeColor: Theme.foregroundMuted
            }
        }

        // State 2: Multiple detected displays (keyed by stable displayIds so
        // brightness drags never destroy/recreate delegates or break MouseArea grab)
        ColumnLayout {
            visible: BrightnessService.supported && BrightnessService.displays && BrightnessService.displays.length > 1
            Layout.fillWidth: true
            spacing: 8

            Repeater {
                model: BrightnessService.displayIds

                ColumnLayout {
                    id: dispItem
                    required property string modelData
                    readonly property var disp: BrightnessService.displayForName(dispItem.modelData, BrightnessService.displays)
                    readonly property bool isControllable: BrightnessService.isDisplayControllable(dispItem.disp)
                    readonly property real dispRatio: BrightnessService.displayRatio(dispItem.disp)
                    visible: dispItem.disp !== null
                    Layout.fillWidth: true
                    spacing: 4

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6

                        Text {
                            text: dispItem.disp ? (dispItem.disp.label || dispItem.disp.dbusName) : dispItem.modelData
                            color: dispItem.isControllable ? Theme.foreground : Theme.foregroundMuted
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSizeSmall - 1
                            font.bold: true
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }

                        Badge {
                            text: dispItem.disp && dispItem.disp.isInternal ? "Internal" : "External"
                            badgeColor: dispItem.disp && dispItem.disp.isInternal ? Theme.primary : Theme.accent
                        }

                        Badge {
                            visible: !dispItem.isControllable
                            text: "Unsupported"
                            badgeColor: Theme.foregroundMuted
                        }

                        Text {
                            visible: dispItem.isControllable
                            text: Math.round(dispItem.dispRatio * 100) + "%"
                            color: Theme.foreground
                            font.family: Theme.fontFamilyMono
                            font.pixelSize: Theme.fontSizeSmall
                            font.weight: Font.DemiBold
                            Layout.preferredWidth: 38
                            horizontalAlignment: Text.AlignRight
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8

                        SvgIcon {
                            icon: (dispItem.disp && dispItem.disp.isInternal) ? "video-display-brightness" : "video-display"
                            size: 16
                            color: dispItem.isControllable ? Theme.warning : Theme.foregroundMuted
                        }

                        Slider {
                            preserveValueBinding: true
                            enabled: dispItem.isControllable
                            Layout.fillWidth: true
                            trackHeight: 7
                            handleSize: 15
                            value: dispItem.dispRatio
                            minimumValue: 0.0
                            maximumValue: 1.0
                            stepSize: 0.02
                            progressColor: dispItem.isControllable ? Theme.warning : Theme.foregroundMuted
                            onValueModified: val => {
                                if (dispItem.isControllable) {
                                    BrightnessService.setBrightnessForDisplay(dispItem.modelData, val);
                                }
                            }
                        }
                    }
                }
            }
        }

        // State 3: Single display or fallback display
        ColumnLayout {
            visible: BrightnessService.supported && (!BrightnessService.displays || BrightnessService.displays.length <= 1)
            Layout.fillWidth: true
            spacing: 6

            // Read-Only Sysfs Notice
            RowLayout {
                visible: BrightnessService.isReadOnly
                Layout.fillWidth: true
                spacing: 8

                Badge {
                    text: "Telemetry Only"
                    badgeColor: Theme.foregroundMuted
                }

                Text {
                    text: "Backlight write control unavailable without KDE ScreenBrightness service"
                    color: Theme.foregroundMuted
                    font.family: Theme.fontFamily
                    font.pixelSize: 10
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
            }

            // Slider or static bar
            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                SvgIcon {
                    icon: "video-display-brightness"
                    size: 16
                    color: Theme.warning
                }

                // Interactive slider
                Slider {
                    preserveValueBinding: true
                    visible: !BrightnessService.isReadOnly
                    Layout.fillWidth: true
                    trackHeight: 7
                    handleSize: 15
                    value: BrightnessService.brightness
                    minimumValue: 0.0
                    maximumValue: 1.0
                    stepSize: 0.02
                    progressColor: Theme.warning
                    onValueModified: val => BrightnessService.setBrightness(val)
                }

                // Static progress bar if read-only
                Rectangle {
                    visible: BrightnessService.isReadOnly
                    Layout.fillWidth: true
                    implicitHeight: 6
                    radius: 3
                    color: Theme.surfaceVariant

                    Rectangle {
                        anchors.left: parent.left
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        width: Math.min(parent.width, parent.width * BrightnessService.brightness)
                        radius: 3
                        color: Theme.foregroundMuted
                    }
                }

                Text {
                    text: BrightnessService.percentage + "%"
                    color: Theme.foreground
                    font.family: Theme.fontFamilyMono
                    font.pixelSize: Theme.fontSizeSmall
                    font.weight: Font.DemiBold
                    Layout.preferredWidth: 38
                    horizontalAlignment: Text.AlignRight
                }
            }
        }
    }
}
