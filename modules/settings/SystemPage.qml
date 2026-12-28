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

    // 1. KDE Keyboard, Clipboard & Media Integration (Phases 1.2 & 6)
    SettingsSection {
        title: I18n.tr("settings.system.desktopIntegrationTitle")
        description: I18n.tr("settings.system.desktopIntegrationDesc")
        sectionKey: "system-desktop"
        activeHighlightKey: root.highlightKey

        SettingsRow {
            title: I18n.tr("settings.system.clipboardTitle")
            description: {
                if (ClipboardService.mode === "hosted") return I18n.tr("settings.system.clipboardDescHosted");
                if (ClipboardService.mode === "external") return I18n.tr("settings.system.clipboardDescExternal");
                if (ClipboardService.mode === "unavailable") return I18n.tr("settings.system.clipboardDescUnavailable");
                return I18n.tr("settings.system.clipboardDescDisabled");
            }
            badgeText: {
                if (ClipboardService.mode === "hosted") return I18n.tr("settings.system.clipboardBadgeHosted");
                if (ClipboardService.mode === "external") return I18n.tr("settings.system.clipboardBadgeExternal");
                if (ClipboardService.mode === "unavailable") return I18n.tr("settings.system.clipboardBadgeUnavailable");
                return I18n.tr("common.disabled");
            }
            badgeColor: {
                if (ClipboardService.mode === "hosted" || ClipboardService.mode === "external") return Theme.success;
                if (ClipboardService.mode === "unavailable") return Theme.warning;
                return Theme.foregroundMuted;
            }

            IconButton {
                visible: ClipboardService.available
                text: I18n.tr("settings.system.clipboardOpenBtn")
                icon: "klipper"
                fallbackIcon: "edit-paste"
                size: 28
                radius: Theme.radiusSmall
                backgroundColor: Theme.subtleFill
                iconColor: Theme.foreground
                onClicked: ClipboardService.openClipboardHistory()
            }

            SettingsSwitch {
                checked: ConfigService.clipboardHistoryEnabled
                accessibleName: I18n.tr("settings.system.clipboardTitle")
                onToggled: ConfigService.setClipboardHistoryEnabled(!ConfigService.clipboardHistoryEnabled)
            }
        }

        SettingsRow {
            showDivider: true
            title: I18n.tr("settings.system.mediaPolicyTitle")
            description: ConfigService.mediaAllowRemotePlayers
                ? I18n.tr("settings.system.mediaPolicyDescOn")
                : I18n.tr("settings.system.mediaPolicyDescOff")

            SettingsSwitch {
                checked: ConfigService.mediaAllowRemotePlayers
                accessibleName: I18n.tr("settings.system.mediaPolicyTitle")
                onToggled: ConfigService.setMediaAllowRemotePlayers(!ConfigService.mediaAllowRemotePlayers)
            }
        }
    }

    // 2. Standalone Session Integrations
    SettingsSection {
        title: I18n.tr("settings.system.standaloneTitle")
        description: I18n.tr("settings.system.standaloneDesc")
        sectionKey: "system-standalone"
        activeHighlightKey: root.highlightKey

        SettingsRow {
            title: I18n.tr("settings.system.notificationsTitle")
            description: ConfigService.notificationsEnabled
                ? I18n.tr("settings.system.notificationsOnDesc")
                : I18n.tr("settings.system.notificationsOffDesc")
            badgeText: ConfigService.notificationsEnabled ? I18n.tr("settings.system.optedIn") : I18n.tr("settings.system.plasmaDefault")
            badgeColor: ConfigService.notificationsEnabled ? Theme.warning : Theme.primary

            SettingsSwitch {
                checked: ConfigService.notificationsEnabled
                accessibleName: I18n.tr("settings.system.notificationsTitle")
                onToggled: ConfigService.setNotificationsEnabled(!ConfigService.notificationsEnabled)
            }
        }

        SettingsRow {
            showDivider: true
            title: I18n.tr("settings.system.osdTitle")
            description: ConfigService.osdEnabled
                ? I18n.tr("settings.system.osdOnDesc")
                : I18n.tr("settings.system.osdOffDesc")
            badgeText: ConfigService.osdEnabled ? I18n.tr("settings.system.optedIn") : I18n.tr("settings.system.plasmaNative")
            badgeColor: ConfigService.osdEnabled ? Theme.warning : Theme.primary

            SettingsSwitch {
                checked: ConfigService.osdEnabled
                accessibleName: I18n.tr("settings.system.osdTitle")
                onToggled: ConfigService.setOsdEnabled(!ConfigService.osdEnabled)
            }
        }
    }

    // 3. Compositor & Session Telemetry
    SettingsSection {
        title: I18n.tr("settings.system.compositorTitle")
        sectionKey: "system-session"
        activeHighlightKey: root.highlightKey

        SettingsRow {
            title: I18n.tr("settings.system.compositor")
            description: KWinService.isKWin ? I18n.tr("settings.system.kwinWayland") : I18n.tr("settings.system.waylandSession")
            badgeText: KWinService.isWayland ? "Wayland" : I18n.tr("common.other")
            badgeColor: Theme.primary
        }

        SettingsRow {
            showDivider: true
            title: I18n.tr("settings.system.runningWindows")
            description: I18n.tr("settings.system.runningWindowsDesc")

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
            title: I18n.tr("settings.system.connectedDisplays")
            description: I18n.tr("settings.system.activeOutputDesc", {
                output: KWinService.activeOutputName || I18n.tr("common.default")
            })

            Text {
                text: String(KWinService.screenCount)
                color: Theme.foreground
                font.family: Theme.fontFamilyMono
                font.pixelSize: Theme.fontSizeSmall + 1
                font.weight: Font.DemiBold
            }
        }
    }

    // 4. Deliberate Secondary KDE System Actions
    SettingsSection {
        title: I18n.tr("settings.system.advancedKdeTitle")
        description: I18n.tr("settings.system.advancedKdeDesc")

        Flow {
            Layout.fillWidth: true
            spacing: 8

            IconButton {
                text: I18n.tr("settings.system.kdeSystemSettings")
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
                text: I18n.tr("settings.system.displaySettings")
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

            IconButton {
                text: I18n.tr("settings.system.shortcutsSettings")
                icon: "configure-shortcuts"
                fallbackIcon: "preferences-desktop-keyboard"
                size: 32
                radius: Theme.radiusSmall
                backgroundColor: Theme.subtleFill
                iconColor: Theme.foreground
                onClicked: {
                    KWinService.openKdeSettings("kcm_keys");
                    root.closeRequested();
                }
            }
        }
    }
}
