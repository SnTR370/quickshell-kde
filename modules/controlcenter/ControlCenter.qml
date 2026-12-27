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
    property string activePage: "overview"
    signal closeRequested()

    function resetPage() {
        root.activePage = "overview";
    }

    function openAdvancedForPage() {
        if (root.activePage === "network") {
            root.closeRequested();
            NetworkService.openNetworkSettings();
        } else if (root.activePage === "audio") {
            root.closeRequested();
            AudioService.openVolumeControl();
        } else if (root.activePage === "display") {
            root.closeRequested();
            KWinService.toggleKdeSettings("kcm_kscreen");
        } else if (root.activePage === "power") {
            root.closeRequested();
            KWinService.toggleKdeSettings("kcm_powerdevilprofilesconfig");
        }
    }

    readonly property string activePageTitle: {
        if (root.activePage === "network") return "Network";
        if (root.activePage === "audio") return "Audio";
        if (root.activePage === "display") return "Display & Brightness";
        if (root.activePage === "power") return PowerService.isPresent ? "Battery & Power" : "Power";
        return "Control Center";
    }

    readonly property string activePageAdvancedTooltip: {
        if (root.activePage === "network") return "Advanced Network Settings";
        if (root.activePage === "audio") return "Advanced Audio Settings";
        if (root.activePage === "display") return "Advanced Display Settings";
        if (root.activePage === "power") return "Advanced Power Settings";
        return "Shell Settings";
    }

    implicitWidth: 386
    readonly property real activeBodyHeight: root.activePage === "overview"
        ? mainCol.implicitHeight
        : detailCol.implicitHeight
    readonly property real naturalHeight: headerRow.implicitHeight + activeBodyHeight + 44
    implicitHeight: maxHeight > 0 ? Math.min(naturalHeight, maxHeight) : naturalHeight
    elevation: embeddedInPopup ? 0 : 2
    radius: embeddedInPopup ? 0 : Theme.radiusLarge
    color: embeddedInPopup ? "transparent" : Theme.alpha(Theme.background, Theme.popupOpacity)
    border.color: embeddedInPopup ? "transparent" : Theme.glassBorder
    border.width: embeddedInPopup ? 0 : 1

    Keys.onEscapePressed: event => {
        if (root.activePage !== "overview") {
            root.activePage = "overview";
            event.accepted = true;
        } else {
            root.closeRequested();
            event.accepted = true;
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 12

        // Top Header Row (adapts between Overview and inline Detail pages)
        RowLayout {
            id: headerRow
            Layout.fillWidth: true
            spacing: 10

            IconButton {
                visible: root.activePage !== "overview"
                parentWindow: root.parentWindow
                size: 30
                radius: 15
                backgroundColor: Theme.subtleFill
                icon: "go-previous"
                iconSize: 15
                iconColor: Theme.foreground
                tooltip: "Back to Control Center"
                onClicked: root.activePage = "overview"
            }

            Rectangle {
                visible: root.activePage === "overview"
                implicitWidth: 32
                implicitHeight: 32
                radius: 16
                color: Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.18 : 0.13)
                border.width: 1
                border.color: Theme.alpha(Theme.primary, 0.34)

                SvgIcon {
                    anchors.centerIn: parent
                    icon: "configure"
                    size: 16
                    color: Theme.primary
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 1

                Text {
                    text: root.activePageTitle
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeMedium
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                }

                Text {
                    text: root.activePage === "overview"
                        ? (KWinService.isKWin ? "KDE Plasma • Wayland" : "Desktop Controls")
                        : "Quick Settings"
                    color: Theme.foregroundMuted
                    font.family: Theme.fontFamily
                    font.pixelSize: Math.max(10, Theme.fontSizeCaption - 1)
                    Layout.fillWidth: true
                }
            }

            IconButton {
                parentWindow: root.parentWindow
                size: 28
                radius: 14
                backgroundColor: Theme.subtleFill
                icon: "preferences-system"
                iconSize: 14
                iconColor: Theme.foreground
                tooltip: root.activePageAdvancedTooltip
                onClicked: {
                    if (root.activePage !== "overview") {
                        root.openAdvancedForPage();
                    } else {
                        // Second Settings entry point besides the Dock button,
                        // so a layout without the Dock can never lock the user
                        // out of the Settings window.
                        ConfigService.toggleSettings(root.parentWindow && root.parentWindow.screen ? root.parentWindow.screen : null);
                        root.closeRequested();
                    }
                }
            }

            IconButton {
                parentWindow: root.parentWindow
                size: 28
                radius: 14
                backgroundColor: Theme.subtleFill
                icon: "window-close"
                iconSize: 14
                iconColor: Theme.foreground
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

            Item {
                width: Math.max(0, contentScroll.availableWidth)
                implicitHeight: root.activePage === "overview" ? mainCol.implicitHeight : detailCol.implicitHeight

                // Overview Page
                ColumnLayout {
                    id: mainCol
                    visible: root.activePage === "overview"
                    width: parent.width
                    spacing: 12

                    // Quick Settings 2x2 Grid (all primary clicks stay in-shell)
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
                            showChevron: true
                            tooltip: "Manage Wi-Fi & Wired Connections"
                            onClicked: root.activePage = "network"
                        }

                        // 2. Power / Battery Tile
                        QuickTile {
                            parentWindow: root.parentWindow
                            icon: !PowerService.isPresent ? "battery-ac-adapter" : (PowerService.isCharging ? "battery-charging" : (PowerService.percentage > 0.8 ? "battery-100" : (PowerService.percentage > 0.6 ? "battery-080" : (PowerService.percentage > 0.4 ? "battery-060" : (PowerService.percentage > 0.2 ? "battery-040" : "battery-020")))))
                            iconColor: PowerService.isPresent ? (PowerService.isCharging ? Theme.success : (PowerService.percentage <= 0.2 ? Theme.error : (PowerService.percentage <= 0.4 ? Theme.warning : Theme.foreground))) : Theme.primary
                            title: PowerService.isPresent ? "Battery" : "Power"
                            subtitle: PowerService.isPresent ? (Math.round(PowerService.percentage * 100) + "% • " + PowerService.stateText) : (PowerService.activeProfileName || "AC Connected")
                            active: PowerService.isCharging || PowerService.powerProfilesAvailable
                            activeColor: PowerService.isCharging ? Theme.success : Theme.primary
                            showChevron: true
                            tooltip: "Battery Status & Power Profiles"
                            onClicked: root.activePage = "power"
                        }

                        // 3. Audio Tile
                        QuickTile {
                            parentWindow: root.parentWindow
                            icon: AudioService.isHeadphone ? "audio-headphones" : "audio-speakers"
                            iconColor: AudioService.muted ? Theme.error : Theme.primary
                            title: "Audio"
                            subtitle: AudioService.muted ? "Muted" : (Math.round(AudioService.volume * 100) + "% • " + AudioService.sinkDescription)
                            active: !AudioService.muted
                            activeColor: Theme.primary
                            showChevron: true
                            tooltip: "Output & Input Devices"
                            onClicked: root.activePage = "audio"
                        }

                        // 4. Display Tile
                        QuickTile {
                            parentWindow: root.parentWindow
                            icon: "video-display"
                            iconColor: Theme.warning
                            title: "Display"
                            subtitle: BrightnessService.supported
                                ? (BrightnessService.percentage + "%" + (BrightnessService.displays && BrightnessService.displays.length > 1 ? (" • " + BrightnessService.displays.length + " displays") : ""))
                                : "Unsupported"
                            active: BrightnessService.supported
                            activeColor: Theme.warning
                            showChevron: true
                            tooltip: "Per-Display Brightness Controls"
                            onClicked: root.activePage = "display"
                        }
                    }

                    // Immediate Quick Sliders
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

                    // Clean unboxed session & power toolbar (KDE native confirmation)
                    SessionRow {
                        id: sessionRowItem
                        Layout.fillWidth: true
                        Layout.topMargin: 2
                        parentWindow: root.parentWindow
                        onActionTriggered: root.closeRequested()
                    }
                }

                // Inline Contextual Detail Pages
                ColumnLayout {
                    id: detailCol
                    visible: root.activePage !== "overview"
                    width: parent.width
                    spacing: 10

                    NetworkPanel {
                        visible: root.activePage === "network"
                        active: root.visible && root.activePage === "network"
                        Layout.fillWidth: true
                        maxListHeight: 280
                        onOpenSettingsRequested: root.closeRequested()
                    }

                    AudioDevicePanel {
                        visible: root.activePage === "audio"
                        Layout.fillWidth: true
                        parentWindow: root.parentWindow
                        maxDeviceListHeight: 160
                    }

                    ColumnLayout {
                        visible: root.activePage === "display"
                        Layout.fillWidth: true
                        spacing: 10

                        BrightnessControl {
                            Layout.fillWidth: true
                            showWhenUnsupported: true
                            parentWindow: root.parentWindow
                            onActionTriggered: root.closeRequested()
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8

                            IconButton {
                                text: "Refresh Displays"
                                icon: "view-refresh"
                                size: 30
                                radius: Theme.radiusSmall
                                backgroundColor: Theme.subtleFill
                                iconColor: Theme.foreground
                                onClicked: BrightnessService.refresh()
                            }

                            Item { Layout.fillWidth: true }

                            IconButton {
                                text: "Display Settings"
                                icon: "preferences-desktop-display"
                                size: 30
                                radius: Theme.radiusSmall
                                backgroundColor: Theme.subtleFill
                                iconColor: Theme.foreground
                                onClicked: root.openAdvancedForPage()
                            }
                        }
                    }

                    PowerPanel {
                        visible: root.activePage === "power"
                        Layout.fillWidth: true
                    }
                }
            }
        }
    }
}
