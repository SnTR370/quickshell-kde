import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import Quickshell
import "../../services"
import "../../components"

AnchoredPopup {
    id: root

    accessibleName: I18n.tr("brightness.title")
    backgroundOpacity: ConfigService.brightnessPopupOpacity
    uiScale: ConfigService.brightnessPopupScale
    implicitWidth: root.clampPopupWidth(root.sp(326, 260))
    implicitHeight: root.clampPopupHeight(Math.min(popupLayout.implicitHeight + root.sp(28, 20), root.sp(460, 360)))

    ColumnLayout {
        id: popupLayout
        anchors.fill: parent
        anchors.margins: root.sp(14, 10)
        spacing: root.sp(12, 8)

        // Header
        RowLayout {
            Layout.fillWidth: true
            spacing: 10

            Rectangle {
                implicitWidth: 30
                implicitHeight: 30
                radius: 15
                color: Theme.alpha(Theme.warning, Theme.isDarkTheme ? 0.18 : 0.13)
                border.width: 1
                border.color: Theme.alpha(Theme.warning, 0.36)

                SvgIcon {
                    anchors.centerIn: parent
                    icon: "brightness-high"
                    size: 16
                    color: Theme.warning
                }
            }

            Text {
                text: I18n.tr("brightness.title")
                color: Theme.foreground
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeMedium
                font.weight: Font.DemiBold
                Layout.fillWidth: true
            }

            IconButton {
                size: 28
                radius: 14
                backgroundColor: Theme.subtleFill
                icon: "view-refresh"
                iconSize: 14
                iconColor: Theme.foreground
                tooltip: I18n.tr("brightness.refreshTooltip")
                onClicked: BrightnessService.refresh()
            }

            IconButton {
                size: 28
                radius: 14
                backgroundColor: Theme.subtleFill
                icon: "preferences-system"
                iconSize: 15
                iconColor: Theme.foreground
                tooltip: I18n.tr("brightness.advancedSettings")
                onClicked: {
                    root.close();
                    KWinService.toggleKdeSettings("kcm_kscreen");
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: Theme.divider
        }

        // Scrollable list of connected displays (stays compact on multi-monitor setups)
        ScrollView {
            id: dispScroll
            visible: BrightnessService.displays && BrightnessService.displays.length > 0
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(dispListCol.implicitHeight, root.sp(260, 190))
            clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

            ColumnLayout {
                id: dispListCol
                width: Math.max(0, dispScroll.availableWidth)
                spacing: 10

                Repeater {
                    model: BrightnessService.displayIds

                    ColumnLayout {
                        id: displayRow
                        required property string modelData
                        readonly property var disp: BrightnessService.displayForName(displayRow.modelData, BrightnessService.displays)
                        readonly property bool isControllable: BrightnessService.isDisplayControllable(displayRow.disp)
                        readonly property real dispRatio: BrightnessService.displayRatio(displayRow.disp)
                        visible: displayRow.disp !== null
                        Layout.fillWidth: true
                        spacing: 6

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8

                            SvgIcon {
                                icon: (displayRow.disp && displayRow.disp.isInternal) ? "video-display-brightness" : "video-display"
                                size: 16
                                color: displayRow.isControllable ? Theme.warning : Theme.foregroundMuted
                            }

                            Text {
                                text: displayRow.disp ? (displayRow.disp.label || displayRow.disp.dbusName) : displayRow.modelData
                                color: displayRow.isControllable ? Theme.foreground : Theme.foregroundMuted
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeSmall
                                font.bold: true
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }

                            Badge {
                                text: (displayRow.disp && displayRow.disp.isInternal) ? I18n.tr("brightness.internal") : I18n.tr("brightness.external")
                                badgeColor: (displayRow.disp && displayRow.disp.isInternal) ? Theme.primary : Theme.accent
                            }

                            Badge {
                                visible: !displayRow.isControllable
                                text: I18n.tr("common.unsupported")
                                badgeColor: Theme.foregroundMuted
                            }

                            Text {
                                visible: displayRow.isControllable
                                text: Math.round(displayRow.dispRatio * 100) + "%"
                                color: Theme.foreground
                                font.family: Theme.fontFamilyMono
                                font.pixelSize: Theme.fontSizeSmall
                                font.weight: Font.DemiBold
                                Layout.preferredWidth: 38
                                horizontalAlignment: Text.AlignRight
                            }
                        }

                        Slider {
                            preserveValueBinding: true
                            enabled: displayRow.isControllable
                            Layout.fillWidth: true
                            trackHeight: 7
                            handleSize: 15
                            value: displayRow.dispRatio
                            minimumValue: 0.0
                            maximumValue: 1.0
                            stepSize: 0.02
                            progressColor: displayRow.isControllable ? Theme.warning : Theme.foregroundMuted
                            onValueModified: val => {
                                if (displayRow.isControllable) {
                                    BrightnessService.setBrightnessForDisplay(displayRow.modelData, val);
                                }
                            }
                        }
                    }
                }
            }
        }

        // Fallback if no dynamic displays detected
        ColumnLayout {
            visible: !BrightnessService.displays || BrightnessService.displays.length === 0
            Layout.fillWidth: true
            spacing: 6

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                SvgIcon {
                    icon: "video-display-brightness"
                    size: 16
                    color: Theme.warning
                }

                Badge {
                    visible: BrightnessService.isReadOnly
                    text: I18n.tr("brightness.telemetryOnly")
                    badgeColor: Theme.foregroundMuted
                }

                Text {
                    text: BrightnessService.percentage + "%"
                    color: Theme.foreground
                    font.family: Theme.fontFamilyMono
                    font.pixelSize: Theme.fontSizeSmall
                    font.weight: Font.DemiBold
                }
            }

            // Static non-interactive bar for read-only mode
            Rectangle {
                visible: BrightnessService.isReadOnly
                Layout.fillWidth: true
                implicitHeight: 6
                radius: 3
                color: Theme.alpha(Theme.foreground, Theme.isDarkTheme ? 0.14 : 0.12)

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
                visible: BrightnessService.isReadOnly
                text: I18n.tr("brightness.readOnlyNotice")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: 10
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }

            // Interactive slider only when writable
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
        }
    }
}
