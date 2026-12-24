import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import "../../services"
import "../../components"
import "."

Surface {
    id: root

    property bool embeddedInPopup: false
    property var parentWindow: null
    property real maxHeight: 0
    signal closeRequested()

    implicitWidth: 380
    readonly property real naturalHeight: headerRow.implicitHeight + mainCol.implicitHeight + 44
    implicitHeight: maxHeight > 0 ? Math.min(naturalHeight, maxHeight) : naturalHeight
    elevation: embeddedInPopup ? 0 : 2
    radius: embeddedInPopup ? 0 : Theme.radiusLarge
    color: embeddedInPopup ? "transparent" : Theme.alpha(Theme.background, Theme.popupOpacity)
    border.color: embeddedInPopup ? "transparent" : Theme.glassBorder
    border.width: embeddedInPopup ? 0 : 1

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 12

        // Top Header Row
        RowLayout {
            id: headerRow
            Layout.fillWidth: true
            spacing: 10

            Rectangle {
                implicitWidth: 30
                implicitHeight: 30
                radius: Theme.radiusSmall
                color: Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.16 : 0.12)
                border.width: 1
                border.color: Theme.alpha(Theme.primary, 0.30)

                SvgIcon {
                    anchors.centerIn: parent
                    icon: "configure"
                    size: 16
                    color: Theme.primary
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 0

                Text {
                    text: "Control Center"
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeMedium
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                }

                Text {
                    text: KWinService.isKWin ? "KDE Plasma • Wayland" : "Desktop Controls"
                    color: Theme.foregroundMuted
                    font.family: Theme.fontFamily
                    font.pixelSize: Math.max(10, Theme.fontSizeCaption - 1)
                    Layout.fillWidth: true
                }
            }

            IconButton {
                parentWindow: root.parentWindow
                size: 28
                radius: Theme.radiusSmall
                backgroundColor: Theme.subtleFill
                icon: "preferences-system"
                iconSize: 14
                iconColor: Theme.foregroundMuted
                tooltip: "Shell Settings"
                onClicked: {
                    // Second Settings entry point besides the Dock button,
                    // so a layout without the Dock can never lock the user
                    // out of the Settings window.
                    ConfigService.toggleSettings(root.parentWindow && root.parentWindow.screen ? root.parentWindow.screen : null);
                    root.closeRequested();
                }
            }

            IconButton {
                parentWindow: root.parentWindow
                size: 28
                radius: Theme.radiusSmall
                backgroundColor: Theme.subtleFill
                icon: "window-close"
                iconSize: 14
                iconColor: Theme.foregroundMuted
                tooltip: "Close"
                onClicked: root.closeRequested()
            }
        }

        ScrollView {
            id: contentScroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

            ColumnLayout {
                id: mainCol
                width: contentScroll.availableWidth
                spacing: 12

                // Quick Settings 2x2 Grid
                GridLayout {
                    Layout.fillWidth: true
                    columns: 2
                    rowSpacing: 8
                    columnSpacing: 8

                    // 1. Network Tile
                    QuickTile {
                        parentWindow: root.parentWindow
                        icon: !NetworkService.connected ? "network-disconnect" : (NetworkService.connectionType === "ethernet" ? "network-wired" : "network-wireless")
                        iconColor: NetworkService.connected ? Theme.primary : Theme.error
                        title: "Network"
                        subtitle: !NetworkService.connected ? "Disconnected" : (NetworkService.connectionType === "ethernet" ? (NetworkService.activeDeviceName || "Ethernet") : (NetworkService.ssid || "Wi-Fi"))
                        active: NetworkService.connected
                        activeColor: Theme.primary
                        badgeText: (NetworkService.connected && NetworkService.signalStrength >= 0) ? (NetworkService.signalStrength + "%") : ""
                        badgeColor: Theme.primary
                        tooltip: "Network Settings (kcm_networkmanagement)"
                        onClicked: {
                            root.closeRequested();
                            NetworkService.openNetworkSettings();
                        }
                    }

                    // 2. Power / Battery Tile
                    QuickTile {
                        parentWindow: root.parentWindow
                        icon: PowerService.isCharging ? "battery-charging" : (PowerService.percentage > 0.8 ? "battery-100" : (PowerService.percentage > 0.6 ? "battery-080" : (PowerService.percentage > 0.4 ? "battery-060" : (PowerService.percentage > 0.2 ? "battery-040" : "battery-020"))))
                        iconColor: PowerService.isCharging ? Theme.success : (PowerService.percentage <= 0.2 ? Theme.error : (PowerService.percentage <= 0.4 ? Theme.warning : Theme.foreground))
                        title: PowerService.isPresent ? "Battery" : "Power"
                        subtitle: PowerService.isPresent ? (Math.round(PowerService.percentage * 100) + "% • " + (PowerService.isCharging ? "Charging" : (PowerService.isPluggedIn ? "Full" : "On Battery"))) : "AC Connected"
                        active: PowerService.isCharging
                        activeColor: Theme.success
                        tooltip: "Power Management (kcm_powerdevilprofilesconfig)"
                        onClicked: {
                            root.closeRequested();
                            KWinService.toggleKdeSettings("kcm_powerdevilprofilesconfig");
                        }
                    }

                    // 3. Audio Tile
                    QuickTile {
                        parentWindow: root.parentWindow
                        icon: AudioService.isHeadphone ? "audio-headphones" : "audio-speakers"
                        iconColor: AudioService.muted ? Theme.error : Theme.primary
                        title: "Audio"
                        subtitle: AudioService.muted ? "Muted" : (Math.round(AudioService.volume * 100) + "%")
                        active: !AudioService.muted
                        activeColor: Theme.primary
                        tooltip: "Audio Settings (kcm_pulseaudio)"
                        onClicked: {
                            root.closeRequested();
                            AudioService.openVolumeControl();
                        }
                    }

                    // 4. Display Tile
                    QuickTile {
                        parentWindow: root.parentWindow
                        icon: "video-display"
                        iconColor: Theme.warning
                        title: "Display"
                        subtitle: BrightnessService.supported ? (BrightnessService.percentage + "%") : "KScreen"
                        active: BrightnessService.supported
                        activeColor: Theme.warning
                        tooltip: "Display Settings (kcm_kscreen)"
                        onClicked: {
                            root.closeRequested();
                            KWinService.toggleKdeSettings("kcm_kscreen");
                        }
                    }
                }

                // Sliders
                VolumeControl {
                    Layout.fillWidth: true
                    parentWindow: root.parentWindow
                    onActionTriggered: root.closeRequested()
                }

                BrightnessControl {
                    Layout.fillWidth: true
                    parentWindow: root.parentWindow
                    onActionTriggered: root.closeRequested()
                }

                // Media Widget (Dynamic MPRIS player)
                MediaControl {
                    Layout.fillWidth: true
                }

                // Footer Separator
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 1
                    implicitHeight: 1
                    color: Theme.divider
                }

                // Session and Power Controls inside cohesive footer capsule
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: sessionRowItem.implicitHeight + 12
                    radius: Theme.radiusMedium
                    color: Theme.alpha(Theme.surfaceElevated, 0.58)
                    border.width: 1
                    border.color: Theme.glassBorder

                    SessionRow {
                        id: sessionRowItem
                        anchors.fill: parent
                        anchors.margins: 6
                        parentWindow: root.parentWindow
                        onActionTriggered: root.closeRequested()
                    }
                }
            }
        }
    }
}
