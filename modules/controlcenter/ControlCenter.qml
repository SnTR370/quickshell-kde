import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import "../../services"
import "../../components"
import "../notifications"
import "../../services/notifications/NotificationHistory.js" as History
import "ControlCenterPolicy.js" as ControlCenterPolicy
import "."

Surface {
    id: root

    property bool embeddedInPopup: false
    property var parentWindow: null
    property real maxWidth: 0
    property real maxHeight: 0
    property string activePage: "overview"
    property string _previousPage: "overview"
    readonly property real uiScale: ControlCenterPolicy.clampScale(ConfigService.controlCenterScale)
    signal closeRequested()

    function s(px, minPx) {
        return ControlCenterPolicy.scaledPx(px, root.uiScale, minPx);
    }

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
        } else if (root.activePage === "notifications") {
            root.closeRequested();
            KWinService.toggleKdeSettings("kcm_notifications");
        }
    }

    readonly property string activePageTitle: {
        if (root.activePage === "network") return I18n.tr("network.title");
        if (root.activePage === "audio") return I18n.tr("audio.title");
        if (root.activePage === "display") return I18n.tr("cc.displayAndBrightness");
        if (root.activePage === "power") return PowerService.isPresent ? I18n.tr("power.batteryAndPower") : I18n.tr("power.title");
        if (root.activePage === "notifications") return I18n.tr("notifications.title");
        return I18n.tr("cc.title");
    }

    readonly property string activePageAdvancedTooltip: {
        if (root.activePage === "network") return I18n.tr("network.advancedSettings");
        if (root.activePage === "audio") return I18n.tr("audio.advancedSettings");
        if (root.activePage === "display") return I18n.tr("brightness.advancedSettings");
        if (root.activePage === "power") return I18n.tr("power.advancedSettings");
        if (root.activePage === "notifications") return I18n.tr("notifications.advancedSettings");
        return I18n.tr("cc.shellSettingsTooltip");
    }

    readonly property real _outerMargin: root.s(14, 10)
    readonly property real _layoutSpacing: root.s(12, 8)
    readonly property real _chromeHeight: root._outerMargin * 2 + root._layoutSpacing + 4
    readonly property real _minFloor: root.s(420, 340)

    implicitWidth: ControlCenterPolicy.popupWidth(root.uiScale, root.maxWidth)
    // Keep popup height strictly page-independent (anchored to overview natural
    // height) so switching between Overview and Network/Audio/Display/Power
    // never resizes the mapped Wayland xdg_popup surface.
    readonly property real naturalHeight: ControlCenterPolicy.stablePopupHeight(
        mainCol.implicitHeight, headerRow.implicitHeight, 0, root._minFloor, root._chromeHeight)
    implicitHeight: ControlCenterPolicy.stablePopupHeight(
        mainCol.implicitHeight, headerRow.implicitHeight, root.maxHeight, root._minFloor, root._chromeHeight)

    onActivePageChanged: {
        if (root._previousPage === "notifications" && root.activePage !== "notifications" && NotificationService.unreadCount > 0) {
            NotificationService.markAllRead();
        }
        root._previousPage = root.activePage;
        if (root.activePage === "notifications" && ConfigService.notificationsEnabled && NotificationService.serverStatus === "conflict") {
            NotificationService.checkServerOwnership();
        }
        if (contentScroll.ScrollBar.vertical) {
            contentScroll.ScrollBar.vertical.position = 0;
        }
    }
    elevation: embeddedInPopup ? 0 : 2
    radius: embeddedInPopup ? 0 : Theme.radiusLarge
    color: embeddedInPopup ? "transparent" : Theme.glassSurfaceColor(ConfigService.controlCenterOpacity)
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
        anchors.margins: root._outerMargin
        spacing: root._layoutSpacing

        // Top Header Row (adapts between Overview and inline Detail pages)
        RowLayout {
            id: headerRow
            Layout.fillWidth: true
            spacing: root.s(10, 7)

            IconButton {
                visible: root.activePage !== "overview"
                parentWindow: root.parentWindow
                size: root.s(30, 24)
                radius: Math.round(size / 2)
                backgroundColor: Theme.subtleFill
                icon: "go-previous"
                iconSize: root.s(15, 12)
                iconColor: Theme.foreground
                tooltip: I18n.tr("cc.backTooltip")
                onClicked: root.activePage = "overview"
            }

            Rectangle {
                visible: root.activePage === "overview"
                implicitWidth: root.s(32, 26)
                implicitHeight: root.s(32, 26)
                radius: Math.round(implicitWidth / 2)
                color: Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.18 : 0.13)
                border.width: 1
                border.color: Theme.alpha(Theme.primary, 0.34)

                SvgIcon {
                    anchors.centerIn: parent
                    icon: "configure"
                    size: root.s(16, 13)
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
                    font.pixelSize: root.s(Theme.fontSizeMedium, 11)
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                }

                Text {
                    text: root.activePage === "overview"
                        ? (KWinService.isKWin ? "KDE Plasma • Wayland" : I18n.tr("cc.desktopControls"))
                        : I18n.tr("cc.quickSettings")
                    color: Theme.foregroundMuted
                    font.family: Theme.fontFamily
                    font.pixelSize: root.s(Math.max(10, Theme.fontSizeCaption - 1), 9)
                    Layout.fillWidth: true
                }
            }

            IconButton {
                parentWindow: root.parentWindow
                size: root.s(28, 24)
                radius: Math.round(size / 2)
                backgroundColor: Theme.subtleFill
                icon: "preferences-system"
                iconSize: root.s(14, 11)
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
                size: root.s(28, 24)
                radius: Math.round(size / 2)
                backgroundColor: Theme.subtleFill
                icon: "window-close"
                iconSize: root.s(14, 11)
                iconColor: Theme.foreground
                tooltip: I18n.tr("common.close")
                onClicked: root.closeRequested()
            }
        }

        ScrollView {
            id: contentScroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

            Item {
                id: pageViewport
                readonly property real activeContentHeight: {
                    if (root.activePage === "network") return networkPage.implicitHeight;
                    if (root.activePage === "audio") return audioPage.implicitHeight;
                    if (root.activePage === "display") return displayPage.implicitHeight;
                    if (root.activePage === "power") return powerPage.implicitHeight;
                    if (root.activePage === "notifications") return notificationsPage.implicitHeight;
                    return mainCol.implicitHeight;
                }
                width: Math.max(0, contentScroll.availableWidth)
                height: ControlCenterPolicy.viewportContentHeight(contentScroll.availableHeight, activeContentHeight)
                implicitHeight: activeContentHeight

                // Overview Page
                ColumnLayout {
                    id: mainCol
                    visible: root.activePage === "overview"
                    x: 0
                    y: 0
                    width: parent.width
                    spacing: root._layoutSpacing

                    // Quick Settings 2x2 Grid (all primary clicks stay in-shell)
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2
                        rowSpacing: root.s(8, 6)
                        columnSpacing: root.s(8, 6)

                        // 1. Network Tile
                        QuickTile {
                            parentWindow: root.parentWindow
                            uiScale: root.uiScale
                            icon: !NetworkService.connected ? "network-disconnect" : (NetworkService.connectionType === "ethernet" ? "network-wired" : "network-wireless")
                            iconColor: NetworkService.connected ? Theme.primary : Theme.error
                            title: I18n.tr("cc.tileNetwork")
                            subtitle: !NetworkService.connected ? I18n.tr("network.disconnected") : (NetworkService.connectionType === "ethernet" ? (NetworkService.activeDeviceName || "Ethernet") : (NetworkService.ssid || I18n.tr("network.wifi")))
                            active: NetworkService.connected
                            activeColor: Theme.primary
                            badgeText: (NetworkService.connected && NetworkService.signalStrength >= 0) ? (NetworkService.signalStrength + "%") : ""
                            badgeColor: Theme.primary
                            showChevron: true
                            tooltip: I18n.tr("network.title")
                            onClicked: root.activePage = "network"
                        }

                        // 2. Power / Battery Tile
                        QuickTile {
                            parentWindow: root.parentWindow
                            uiScale: root.uiScale
                            icon: !PowerService.isPresent ? "battery-ac-adapter" : (PowerService.isCharging ? "battery-charging" : (PowerService.percentage > 0.8 ? "battery-100" : (PowerService.percentage > 0.6 ? "battery-080" : (PowerService.percentage > 0.4 ? "battery-060" : (PowerService.percentage > 0.2 ? "battery-040" : "battery-020")))))
                            iconColor: PowerService.isPresent ? (PowerService.isCharging ? Theme.success : (PowerService.percentage <= 0.2 ? Theme.error : (PowerService.percentage <= 0.4 ? Theme.warning : Theme.foreground))) : Theme.primary
                            title: PowerService.isPresent ? I18n.tr("power.batteryAndPower") : I18n.tr("cc.tilePower")
                            subtitle: PowerService.isPresent ? (Math.round(PowerService.percentage * 100) + "% • " + I18n.powerStateLabel(PowerService.stateText)) : (PowerService.activeProfileName || I18n.tr("power.acConnected"))
                            active: PowerService.isCharging || PowerService.powerProfilesAvailable
                            activeColor: PowerService.isCharging ? Theme.success : Theme.primary
                            showChevron: true
                            tooltip: I18n.tr("power.batteryAndPower")
                            onClicked: root.activePage = "power"
                        }

                        // 3. Audio Tile
                        QuickTile {
                            parentWindow: root.parentWindow
                            uiScale: root.uiScale
                            icon: AudioService.isHeadphone ? "audio-headphones" : "audio-speakers"
                            iconColor: AudioService.muted ? Theme.error : Theme.primary
                            title: I18n.tr("cc.tileAudio")
                            subtitle: AudioService.muted ? I18n.tr("audio.muted") : (Math.round(AudioService.volume * 100) + "% • " + AudioService.sinkDescription)
                            active: !AudioService.muted
                            activeColor: Theme.primary
                            showChevron: true
                            tooltip: I18n.tr("audio.title")
                            onClicked: root.activePage = "audio"
                        }

                        // 4. Display Tile
                        QuickTile {
                            parentWindow: root.parentWindow
                            uiScale: root.uiScale
                            icon: "video-display"
                            iconColor: Theme.warning
                            title: I18n.tr("cc.tileDisplay")
                            subtitle: BrightnessService.supported
                                ? (BrightnessService.percentage + "%" + (BrightnessService.displays && BrightnessService.displays.length > 1 ? (" • " + BrightnessService.displays.length) : ""))
                                : I18n.tr("common.unsupported")
                            active: BrightnessService.supported
                            activeColor: Theme.warning
                            showChevron: true
                            tooltip: I18n.tr("brightness.title")
                            onClicked: root.activePage = "display"
                        }
                    }

                    // Always-available Notification Center & Do Not Disturb entry row
                    // (keeps Notification Center accessible even if the Top Bar indicator is hidden)
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: root.s(8, 6)

                        QuickTile {
                            Layout.fillWidth: true
                            parentWindow: root.parentWindow
                            uiScale: root.uiScale
                            icon: NotificationService.doNotDisturb ? "notifications-disabled" : "notifications"
                            iconColor: NotificationService.hasCriticalUnread
                                ? Theme.error
                                : (NotificationService.doNotDisturb ? Theme.warning : Theme.primary)
                            title: I18n.tr("notifications.title")
                            subtitle: NotificationService.doNotDisturb
                                ? I18n.tr("notifications.dndActiveSubtitle")
                                : (NotificationService.unreadCount > 0
                                    ? I18n.trn("bar.notificationsUnreadOne", "bar.notificationsUnreadMany", NotificationService.unreadCount)
                                    : (NotificationService.historyCount > 0
                                        ? I18n.trn("notifications.countOne", "notifications.countMany", NotificationService.historyCount)
                                        : I18n.tr("notifications.allCaughtUp")))
                            active: NotificationService.hasUnread || NotificationService.doNotDisturb
                            activeColor: NotificationService.hasCriticalUnread
                                ? Theme.error
                                : (NotificationService.doNotDisturb ? Theme.warning : Theme.primary)
                            badgeText: NotificationService.unreadCount > 0
                                ? History.formatBadgeCount(NotificationService.unreadCount)
                                : ""
                            badgeColor: NotificationService.hasCriticalUnread ? Theme.error : Theme.primary
                            showChevron: true
                            tooltip: I18n.tr("notifications.openCenterTooltip")
                            onClicked: root.activePage = "notifications"
                        }

                        IconButton {
                            parentWindow: root.parentWindow
                            size: root.s(46, 38)
                            radius: Theme.radiusMedium
                            icon: NotificationService.doNotDisturb ? "notifications-disabled" : "notifications"
                            fallbackIcon: "dialog-information"
                            iconSize: root.s(18, 15)
                            active: NotificationService.doNotDisturb
                            activeColor: Theme.warning
                            backgroundColor: Theme.subtleFill
                            iconColor: Theme.foregroundMuted
                            tooltip: NotificationService.doNotDisturb
                                ? I18n.tr("notifications.dndDisableTooltip")
                                : I18n.tr("notifications.dndEnableTooltip")
                            accessibleName: I18n.tr("notifications.dnd")
                            onClicked: NotificationService.toggleDoNotDisturb()
                        }
                    }

                    // Immediate Quick Sliders
                    VolumeControl {
                        Layout.fillWidth: true
                        uiScale: root.uiScale
                        parentWindow: root.parentWindow
                        onActionTriggered: root.closeRequested()
                    }

                    BrightnessControl {
                        Layout.fillWidth: true
                        uiScale: root.uiScale
                        parentWindow: root.parentWindow
                        onActionTriggered: root.closeRequested()
                    }

                    // Media Widget (Dynamic MPRIS player)
                    MediaControl {
                        Layout.fillWidth: true
                        uiScale: root.uiScale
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
                        uiScale: root.uiScale
                        parentWindow: root.parentWindow
                        onActionTriggered: root.closeRequested()
                    }
                }

                // Inline Contextual Detail Pages (independent siblings so
                // inactive pages never contribute spacing or layout distortion
                // and all scrolling is owned by the single outer ScrollView).
                NetworkPanel {
                    id: networkPage
                    visible: root.activePage === "network"
                    active: root.visible && root.activePage === "network"
                    useInternalScroll: false
                    uiScale: root.uiScale
                    x: 0
                    y: 0
                    width: parent.width
                    onOpenSettingsRequested: root.closeRequested()
                }

                AudioDevicePanel {
                    id: audioPage
                    visible: root.activePage === "audio"
                    useInternalScroll: false
                    uiScale: root.uiScale
                    x: 0
                    y: 0
                    width: parent.width
                    parentWindow: root.parentWindow
                }

                ColumnLayout {
                    id: displayPage
                    visible: root.activePage === "display"
                    x: 0
                    y: 0
                    width: parent.width
                    spacing: root.s(10, 7)

                    BrightnessControl {
                        Layout.fillWidth: true
                        uiScale: root.uiScale
                        showWhenUnsupported: true
                        parentWindow: root.parentWindow
                        onActionTriggered: root.closeRequested()
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: root.s(8, 6)

                        IconButton {
                            text: I18n.tr("brightness.refreshTooltip")
                            icon: "view-refresh"
                            size: root.s(30, 24)
                            radius: Theme.radiusSmall
                            backgroundColor: Theme.subtleFill
                            iconColor: Theme.foreground
                            onClicked: BrightnessService.refresh()
                        }

                        Item { Layout.fillWidth: true }

                        IconButton {
                            text: I18n.tr("brightness.displaySettings")
                            icon: "preferences-desktop-display"
                            size: root.s(30, 24)
                            radius: Theme.radiusSmall
                            backgroundColor: Theme.subtleFill
                            iconColor: Theme.foreground
                            onClicked: root.openAdvancedForPage()
                        }
                    }
                }

                PowerPanel {
                    id: powerPage
                    visible: root.activePage === "power"
                    uiScale: root.uiScale
                    x: 0
                    y: 0
                    width: parent.width
                }

                NotificationCenterPanel {
                    id: notificationsPage
                    visible: root.activePage === "notifications"
                    useInternalScroll: false
                    showHeader: false
                    uiScale: root.uiScale
                    parentWindow: root.parentWindow
                    x: 0
                    y: 0
                    width: parent.width
                    onCloseRequested: root.closeRequested()
                }
            }
        }
    }
}
