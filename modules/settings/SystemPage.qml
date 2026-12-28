import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "."

ColumnLayout {
    id: root

    property string highlightKey: ""
    signal closeRequested()

    Layout.fillWidth: true
    spacing: 18

    // 1. Standalone Session Integrations
    SettingsSection {
        title: "Standalone Integration"
        description: "In a standard KDE Plasma session, Plasma owns desktop notifications and volume/brightness OSDs natively. Keep these disabled under Plasma to avoid duplicate popups; enable only in standalone KWin sessions."
        sectionKey: "system-standalone"
        activeHighlightKey: root.highlightKey

        SettingsRow {
            title: "Desktop Notification Server"
            description: ConfigService.notificationsEnabled
                ? "Preference enabled: QS-KDE attempts to claim org.freedesktop.Notifications (if Plasma's notification service already owns the bus name, Plasma remains active)."
                : "Preference disabled (recommended for KDE Plasma): Plasma handles desktop notifications without conflict."
            badgeText: ConfigService.notificationsEnabled ? "Opted In" : "Plasma Default"
            badgeColor: ConfigService.notificationsEnabled ? Theme.warning : Theme.primary

            SettingsSwitch {
                checked: ConfigService.notificationsEnabled
                accessibleName: "Desktop Notification Server"
                onToggled: ConfigService.setNotificationsEnabled(!ConfigService.notificationsEnabled)
            }
        }

        SettingsRow {
            showDivider: true
            title: "Standalone Brightness OSD"
            description: ConfigService.osdEnabled
                ? "Preference enabled: QS-KDE shows its own brightness OSD overlay (volume feedback remains KDE native)."
                : "Preference disabled (recommended for KDE Plasma): native KDE OSD handles volume and brightness without duplicate animations."
            badgeText: ConfigService.osdEnabled ? "Opted In" : "Plasma Native"
            badgeColor: ConfigService.osdEnabled ? Theme.warning : Theme.primary

            SettingsSwitch {
                checked: ConfigService.osdEnabled
                accessibleName: "Standalone Brightness OSD"
                onToggled: ConfigService.setOsdEnabled(!ConfigService.osdEnabled)
            }
        }
    }

    // 2. Compositor & Session Telemetry
    SettingsSection {
        title: "Compositor & Session"
        sectionKey: "system-session"
        activeHighlightKey: root.highlightKey

        SettingsRow {
            title: "Compositor"
            description: KWinService.isKWin ? "KWin Wayland (KDE Plasma 6)" : "Wayland Session"
            badgeText: KWinService.isWayland ? "Wayland" : "Other"
            badgeColor: Theme.primary
        }

        SettingsRow {
            showDivider: true
            title: "Running Windows"
            description: "Tracked user application windows across connected outputs."

            Text {
                text: String(WindowService.windowCount)
                color: Theme.foreground
                font.family: Theme.fontFamilyMono
                font.pixelSize: Theme.fontSizeSmall + 1
                font.weight: Font.DemiBold
            }
        }

        SettingsRow {
            showDivider: true
            title: "Connected Displays"
            description: "Active output: " + (KWinService.activeOutputName || "Default")

            Text {
                text: String(KWinService.screenCount)
                color: Theme.foreground
                font.family: Theme.fontFamilyMono
                font.pixelSize: Theme.fontSizeSmall + 1
                font.weight: Font.DemiBold
            }
        }
    }

    // 3. Deliberate Secondary KDE System Actions
    SettingsSection {
        title: "Advanced KDE Settings"
        description: "Open external KDE Plasma system modules for hardware, input, or display arrangement changes outside QS-KDE."

        Flow {
            Layout.fillWidth: true
            spacing: 8

            IconButton {
                text: "KDE System Settings"
                icon: "systemsettings"
                size: 32
                radius: Theme.radiusSmall
                backgroundColor: Theme.subtleFill
                iconColor: Theme.foreground
                onClicked: {
                    KWinService.openKdeSettings();
                    root.closeRequested();
                }
            }

            IconButton {
                text: "Display Settings"
                icon: "preferences-desktop-display"
                size: 32
                radius: Theme.radiusSmall
                backgroundColor: Theme.subtleFill
                iconColor: Theme.foreground
                onClicked: {
                    KWinService.openKdeSettings("kcm_kscreen");
                    root.closeRequested();
                }
            }
        }
    }
}
