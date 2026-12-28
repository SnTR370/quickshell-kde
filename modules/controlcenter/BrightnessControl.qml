import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "ControlCenterPolicy.js" as ControlCenterPolicy

Surface {
    id: root

    property bool showWhenUnsupported: true
    property var parentWindow: null
    property real uiScale: 1.0
    readonly property bool showHeaderDisplayName: BrightnessService.supported && (!BrightnessService.displays || BrightnessService.displays.length <= 1) && BrightnessService.controlledDisplayName.length > 0
    signal actionTriggered()

    function s(px, minPx) {
        return ControlCenterPolicy.scaledPx(px, root.uiScale, minPx);
    }

    readonly property int _pad: root.s(12, 8)
    visible: BrightnessService.supported || showWhenUnsupported
    Layout.fillWidth: true
    implicitHeight: mainLayout.implicitHeight + root._pad * 2
    elevation: 0
    radius: Theme.radiusMedium
    color: Theme.subtleFill
    border.color: Theme.divider

    ColumnLayout {
        id: mainLayout
        anchors.fill: parent
        anchors.margins: root._pad
        spacing: root.s(10, 7)

        // Header
        RowLayout {
            Layout.fillWidth: true
            spacing: root.s(8, 6)

            SvgIcon {
                icon: BrightnessService.brightness > 0.5 ? "brightness-high" : "brightness-low"
                size: root.s(16, 13)
                color: BrightnessService.supported ? Theme.warning : Theme.foregroundMuted
            }

            Text {
                text: I18n.tr("brightness.shortTitle")
                color: Theme.foreground
                font.family: Theme.fontFamily
                font.pixelSize: root.s(Theme.fontSizeSmall, 10)
                font.bold: true
            }

            Text {
                text: BrightnessService.controlledDisplayName ? ("• " + BrightnessService.controlledDisplayName) : ""
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: root.s(Theme.fontSizeSmall - 1, 9)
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
                size: root.s(24, 20)
                icon: "preferences-system"
                iconSize: root.s(14, 11)
                iconColor: Theme.foreground
                tooltip: I18n.tr("brightness.displaySettings")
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
                text: I18n.tr("brightness.unavailableDisplay")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall
                Layout.fillWidth: true
            }

            Badge {
                text: I18n.tr("common.unsupported")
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
                            font.pixelSize: root.s(Theme.fontSizeSmall - 1, 9)
                            font.bold: true
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }

                        Badge {
                            text: dispItem.disp && dispItem.disp.isInternal ? I18n.tr("brightness.internal") : I18n.tr("brightness.external")
                            badgeColor: dispItem.disp && dispItem.disp.isInternal ? Theme.primary : Theme.accent
                        }

                        Badge {
                            visible: !dispItem.isControllable
                            text: I18n.tr("common.unsupported")
                            badgeColor: Theme.foregroundMuted
                        }

                        Text {
                            visible: dispItem.isControllable
                            text: Math.round(dispItem.dispRatio * 100) + "%"
                            color: Theme.foreground
                            font.family: Theme.fontFamilyMono
                            font.pixelSize: root.s(Theme.fontSizeSmall, 10)
                            font.weight: Font.DemiBold
                            Layout.preferredWidth: root.s(38, 32)
                            horizontalAlignment: Text.AlignRight
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: root.s(8, 6)

                        SvgIcon {
                            icon: (dispItem.disp && dispItem.disp.isInternal) ? "video-display-brightness" : "video-display"
                            size: root.s(16, 13)
                            color: dispItem.isControllable ? Theme.warning : Theme.foregroundMuted
                        }

                        Slider {
                            preserveValueBinding: true
                            enabled: dispItem.isControllable
                            Layout.fillWidth: true
                            implicitHeight: root.s(24, 20)
                            trackHeight: root.s(7, 5)
                            handleSize: root.s(15, 12)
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
                    text: I18n.tr("brightness.telemetryOnly")
                    badgeColor: Theme.foregroundMuted
                }

                Text {
                    text: I18n.tr("brightness.readOnlyNotice")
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
                    size: root.s(16, 13)
                    color: Theme.warning
                }

                // Interactive slider
                Slider {
                    preserveValueBinding: true
                    visible: !BrightnessService.isReadOnly
                    Layout.fillWidth: true
                    implicitHeight: root.s(24, 20)
                    trackHeight: root.s(7, 5)
                    handleSize: root.s(15, 12)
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
                    implicitHeight: root.s(6, 5)
                    radius: Math.round(implicitHeight / 2)
                    color: Theme.alpha(Theme.foreground, Theme.isDarkTheme ? 0.14 : 0.12)

                    Rectangle {
                        anchors.left: parent.left
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        width: Math.min(parent.width, parent.width * BrightnessService.brightness)
                        radius: parent.radius
                        color: Theme.foregroundMuted
                    }
                }

                Text {
                    text: BrightnessService.percentage + "%"
                    color: Theme.foreground
                    font.family: Theme.fontFamilyMono
                    font.pixelSize: root.s(Theme.fontSizeSmall, 10)
                    font.weight: Font.DemiBold
                    Layout.preferredWidth: root.s(38, 32)
                    horizontalAlignment: Text.AlignRight
                }
            }
        }
    }
}
