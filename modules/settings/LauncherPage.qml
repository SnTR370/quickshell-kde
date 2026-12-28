import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "."

ColumnLayout {
    id: root

    property string highlightKey: ""
    signal closeRequested()

    readonly property bool dockFallbackActive: ConfigService.launcherPlacement === "dock" && !ConfigService.dockEnabled
    readonly property bool hasCustomOpacity: ConfigService.hasSurfaceOpacityOverride("launcher")

    Layout.fillWidth: true
    spacing: 18

    // Contextual Live Launcher Preview
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: 148
        radius: Theme.radiusMedium
        border.width: 1
        border.color: Theme.divider
        clip: true
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0.0; color: Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.30 : 0.22) }
            GradientStop { position: 0.5; color: Theme.alpha(Theme.accent, Theme.isDarkTheme ? 0.22 : 0.16) }
            GradientStop { position: 1.0; color: Theme.alpha(Theme.success, Theme.isDarkTheme ? 0.22 : 0.16) }
        }

        // Mini Dock strip when Dock is enabled
        Surface {
            visible: ConfigService.dockEnabled
            anchors.bottom: ConfigService.dockEdge !== "top" ? parent.bottom : undefined
            anchors.top: ConfigService.dockEdge === "top" ? parent.top : undefined
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.margins: 6
            width: 82
            height: 12
            radius: 6
            elevation: 1
            color: Theme.alpha(Theme.background, ConfigService.dockOpacity)
            border.color: Theme.glassBorder
        }

        // Live preview Launcher card demonstrating placement, scale, and opacity
        Surface {
            id: launcherPreview
            readonly property real pScale: ConfigService.launcherScale
            readonly property bool dockAttachedVisual: ConfigService.launcherPlacement === "dock" && ConfigService.dockEnabled
            width: Math.min(parent.width - 36, Math.round(188 * pScale))
            height: Math.min(parent.height - (dockAttachedVisual ? 34 : 24), Math.round(92 * pScale))
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.verticalCenter: dockAttachedVisual ? undefined : parent.verticalCenter
            anchors.bottom: (dockAttachedVisual && ConfigService.dockEdge !== "top") ? parent.bottom : undefined
            anchors.top: (dockAttachedVisual && ConfigService.dockEdge === "top") ? parent.top : undefined
            anchors.bottomMargin: (dockAttachedVisual && ConfigService.dockEdge !== "top") ? 22 : 0
            anchors.topMargin: (dockAttachedVisual && ConfigService.dockEdge === "top") ? 22 : 0
            elevation: 2
            radius: Theme.radiusMedium
            color: Theme.alpha(Theme.background, ConfigService.launcherOpacity)
            border.color: Theme.glassBorder
            border.width: 1

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 8
                spacing: 6

                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: 16
                    radius: 5
                    color: Theme.subtleFill
                    border.width: 1
                    border.color: Theme.divider

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 6
                        anchors.rightMargin: 6
                        spacing: 4

                        SvgIcon { icon: "edit-find"; size: 9; color: Theme.primary }
                        Text {
                            text: I18n.tr("settings.launcher.previewTitle")
                            color: Theme.foreground
                            font.family: Theme.fontFamily
                            font.pixelSize: 9
                            font.weight: Font.DemiBold
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                        Text {
                            text: Math.round(ConfigService.launcherScale * 100) + "% • " + Math.round(ConfigService.launcherOpacity * 100) + "%"
                            color: Theme.foregroundMuted
                            font.family: Theme.fontFamilyMono
                            font.pixelSize: 8
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 6

                    Rectangle {
                        Layout.preferredWidth: 38
                        Layout.fillHeight: true
                        radius: 4
                        color: Theme.subtleFill
                    }

                    GridLayout {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        columns: 4
                        columnSpacing: 5
                        rowSpacing: 5

                        Repeater {
                            model: 8
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                radius: 4
                                color: index === 0 ? Theme.alpha(Theme.primary, 0.25) : Theme.subtleFill
                                border.width: index === 0 ? 1 : 0
                                border.color: Theme.alpha(Theme.primary, 0.55)
                            }
                        }
                    }
                }
            }
        }
    }

    // 1. Placement & Layout
    SettingsSection {
        title: I18n.tr("settings.launcher.placementSection")
        description: I18n.tr("settings.launcher.placementSectionDesc")
        sectionKey: "launcher-placement"
        activeHighlightKey: root.highlightKey

        SettingsRow {
            title: I18n.tr("settings.launcher.placementRow")
            description: ConfigService.launcherPlacement === "dock"
                ? I18n.tr("settings.launcher.placementDockDesc")
                : I18n.tr("settings.launcher.placementCenterDesc")

            SettingsSegmentedControl {
                currentId: ConfigService.launcherPlacement
                options: [
                    { id: "center", label: I18n.tr("settings.launcher.placementCenter") },
                    { id: "dock", label: I18n.tr("settings.launcher.placementDock") }
                ]
                onSelected: mode => ConfigService.setLauncherPlacement(mode)
            }
        }

        Text {
            visible: root.dockFallbackActive
            text: I18n.tr("settings.launcher.dockUnavailableNote")
            color: Theme.warning
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeCaption
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
    }

    // 2. Appearance & Sizing
    SettingsSection {
        title: I18n.tr("settings.launcher.appearanceSection")
        description: I18n.tr("settings.launcher.appearanceSectionDesc")
        sectionKey: "launcher-appearance"
        activeHighlightKey: root.highlightKey
        actionText: I18n.tr("settings.launcher.resetAppearance")
        actionIcon: "edit-undo"
        actionTooltip: I18n.tr("settings.launcher.resetAppearanceTooltip")
        onActionClicked: ConfigService.resetLauncherAppearance()

        SettingsSliderRow {
            title: I18n.tr("settings.launcher.scale")
            description: I18n.tr("settings.launcher.scaleDesc")
            minimumValue: 0.80
            maximumValue: 1.30
            stepSize: 0.05
            value: ConfigService.launcherScale
            valueText: Math.round(ConfigService.launcherScale * 100) + "%"
            onValueModified: val => ConfigService.setLauncherScale(parseFloat(val.toFixed(2)))
        }

        SettingsSliderRow {
            showDivider: true
            title: I18n.tr("settings.launcher.opacity")
            description: root.hasCustomOpacity
                ? I18n.tr("common.customOverride")
                : I18n.tr("common.followingGlobal")
            minimumValue: 0.20
            maximumValue: 1.00
            stepSize: 0.02
            value: ConfigService.launcherOpacity
            valueText: Math.round(ConfigService.launcherOpacity * 100) + "%"
            showResetAction: root.hasCustomOpacity
            resetActionText: I18n.tr("common.followGlobal")
            onValueModified: val => ConfigService.setLauncherOpacity(parseFloat(val.toFixed(2)))
            onResetRequested: ConfigService.clearSurfaceOpacityOverride("launcher")
        }
    }

    // 3. Keyboard Activation (Native Super / Meta)
    SettingsSection {
        title: I18n.tr("settings.launcher.keyboardSection")
        description: I18n.tr("settings.launcher.keyboardSectionDesc")
        sectionKey: "launcher-keyboard"
        activeHighlightKey: root.highlightKey

        SettingsRow {
            title: I18n.tr("settings.launcher.superToggle")
            description: ConfigService.launcherSuperShortcut
                ? I18n.tr("settings.launcher.superDescEnabled")
                : I18n.tr("settings.launcher.superDescDisabled")
            badgeText: {
                if (ShortcutService.status === "active") return I18n.tr("settings.launcher.superStatusActive");
                if (ShortcutService.status === "pending") return I18n.tr("settings.launcher.superStatusPending");
                if (ShortcutService.status === "conflict") return I18n.tr("settings.launcher.superStatusConflict");
                if (ShortcutService.status === "unavailable") return I18n.tr("settings.launcher.superStatusUnavailable");
                return I18n.tr("settings.launcher.superStatusDisabled");
            }
            badgeColor: {
                if (ShortcutService.status === "active") return Theme.success;
                if (ShortcutService.status === "conflict") return Theme.warning;
                if (ShortcutService.status === "pending") return Theme.accent;
                return Theme.foregroundMuted;
            }

            SettingsSwitch {
                checked: ConfigService.launcherSuperShortcut
                accessibleName: I18n.tr("settings.launcher.superToggle")
                onToggled: ConfigService.setLauncherSuperShortcut(!ConfigService.launcherSuperShortcut)
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            Text {
                visible: ShortcutService.lastMessage.length > 0
                text: ShortcutService.lastMessage
                color: ShortcutService.status === "conflict" || ShortcutService.status === "error"
                    ? Theme.warning
                    : Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeCaption
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }

            Item {
                visible: ShortcutService.lastMessage.length === 0
                Layout.fillWidth: true
            }

            IconButton {
                text: I18n.tr("settings.launcher.openKdeShortcuts")
                icon: "configure-shortcuts"
                fallbackIcon: "preferences-desktop-keyboard"
                size: 28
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
