import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "."

ColumnLayout {
    id: root

    property string highlightKey: ""
    property bool compact: false
    signal navigateRequested(string pageId, string subpageId, string sectionKey)

    readonly property string effectiveThemeId: ThemeService.appliedThemeId.length > 0
        ? ThemeService.appliedThemeId
        : Theme.activeThemeId

    // Session-only selected quick popup for independent scale & opacity editing
    property string selectedPopupKey: "calendar"
    readonly property var quickPopupCatalog: [
        { key: "calendar", labelKey: "settings.appearance.popup.calendar", icon: "office-calendar" },
        { key: "media", labelKey: "settings.appearance.popup.media", icon: "media-playback-start" },
        { key: "audio", labelKey: "settings.appearance.popup.audio", icon: "audio-volume-high" },
        { key: "brightness", labelKey: "settings.appearance.popup.brightness", icon: "brightness-high" },
        { key: "network", labelKey: "settings.appearance.popup.network", icon: "network-wireless" },
        { key: "battery", labelKey: "settings.appearance.popup.battery", icon: "battery-good" },
        { key: "power", labelKey: "settings.appearance.popup.power", icon: "system-shutdown" },
        { key: "notifications", labelKey: "settings.appearance.popup.notifications", icon: "notifications" },
        { key: "menus", labelKey: "settings.appearance.popup.menus", icon: "application-menu" }
    ]

    function selectedPopupLabel() {
        void(I18n.language);
        for (let i = 0; i < root.quickPopupCatalog.length; i++) {
            if (root.quickPopupCatalog[i].key === root.selectedPopupKey) {
                return I18n.tr(root.quickPopupCatalog[i].labelKey);
            }
        }
        return root.selectedPopupKey;
    }

    readonly property real selectedPopupOpacity: {
        void(ConfigService.globalOpacity);
        void(ConfigService.surfaceOpacityOverrides);
        return ConfigService.surfaceOpacity(root.selectedPopupKey);
    }
    readonly property bool selectedPopupHasOpacityOverride: {
        void(ConfigService.surfaceOpacityOverrides);
        return ConfigService.hasSurfaceOpacityOverride(root.selectedPopupKey);
    }
    readonly property real selectedPopupScale: {
        void(ConfigService.surfaceScales);
        return ConfigService.surfaceScale(root.selectedPopupKey);
    }
    readonly property bool selectedPopupHasScaleOverride: {
        void(ConfigService.surfaceScales);
        return ConfigService.hasSurfaceScaleOverride(root.selectedPopupKey);
    }

    Layout.fillWidth: true
    spacing: 18

    // 1. Themes
    SettingsSection {
        title: I18n.tr("settings.appearance.themeTitle")
        description: I18n.tr("settings.appearance.themeDesc")
        sectionKey: "themes"
        activeHighlightKey: root.highlightKey

        // Honest error banner when theme loading fails
        Rectangle {
            visible: ThemeService.lastThemeError.length > 0
            Layout.fillWidth: true
            implicitHeight: errRow.implicitHeight + 16
            radius: Theme.radiusSmall
            color: Theme.alpha(Theme.error, 0.14)
            border.width: 1
            border.color: Theme.alpha(Theme.error, 0.45)

            RowLayout {
                id: errRow
                anchors.fill: parent
                anchors.margins: 8
                spacing: 8

                SvgIcon {
                    icon: "dialog-warning"
                    size: 16
                    color: Theme.error
                }

                Text {
                    text: I18n.tr("settings.appearance.themeError", { error: ThemeService.lastThemeError })
                    color: Theme.error
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeCaption
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }
        }

        GridLayout {
            Layout.fillWidth: true
            columns: root.compact ? 2 : 3
            columnSpacing: 10
            rowSpacing: 10

            Repeater {
                model: ThemeService.availableThemes

                Rectangle {
                    id: themeCard
                    required property var modelData
                    readonly property bool isApplied: root.effectiveThemeId === modelData.id
                    readonly property bool isLoadingThis: ThemeService.themeLoadInFlight && ThemeService.requestedThemeId === modelData.id
                    readonly property color swatchBg: modelData.swatchBg || Theme.background
                    readonly property color swatchAccent: modelData.swatchAccent || Theme.primary

                    Layout.fillWidth: true
                    implicitHeight: 92
                    radius: Theme.radiusMedium
                    color: themeCard.isApplied
                        ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.18 : 0.12)
                        : (tMouse.pressed ? Theme.pressFill : (tMouse.containsMouse ? Theme.hoverFill : Theme.subtleFill))
                    border.width: themeCard.isApplied ? 2 : 1
                    border.color: themeCard.isApplied
                        ? Theme.primary
                        : (themeCard.activeFocus ? Theme.alpha(Theme.primary, 0.72) : Theme.glassBorder)

                    Behavior on color { enabled: !Theme.reducedMotion; ColorAnimation { duration: Theme.animDurationFast } }
                    Behavior on border.color { enabled: !Theme.reducedMotion; ColorAnimation { duration: Theme.animDurationFast } }

                    activeFocusOnTab: true
                    Accessible.role: Accessible.Button
                    Accessible.name: themeCard.modelData.name
                    Accessible.checked: themeCard.isApplied
                    Accessible.focusable: true
                    Accessible.focused: themeCard.activeFocus
                    Accessible.onPressAction: ThemeService.saveThemeSelection(themeCard.modelData.id)

                    Keys.onPressed: event => {
                        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) {
                            event.accepted = true;
                            ThemeService.saveThemeSelection(themeCard.modelData.id);
                        }
                    }

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 8
                        spacing: 7

                        // Mini desktop glass swatch preview
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            radius: Theme.radiusSmall
                            color: themeCard.swatchBg
                            border.width: 1
                            border.color: Theme.alpha(themeCard.swatchAccent, 0.35)
                            clip: true

                            Rectangle {
                                anchors.right: parent.right
                                anchors.top: parent.top
                                width: parent.width * 0.55
                                height: parent.height
                                gradient: Gradient {
                                    orientation: Gradient.Horizontal
                                    GradientStop { position: 0.0; color: "transparent" }
                                    GradientStop { position: 1.0; color: Theme.alpha(themeCard.swatchAccent, 0.24) }
                                }
                            }

                            Rectangle {
                                anchors.top: parent.top
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.margins: 5
                                height: 6
                                radius: 3
                                color: Theme.alpha(themeCard.swatchAccent, 0.32)

                                Rectangle {
                                    anchors.left: parent.left
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.leftMargin: 3
                                    width: 14
                                    height: 3
                                    radius: 1.5
                                    color: themeCard.swatchAccent
                                }
                            }

                            Rectangle {
                                anchors.bottom: parent.bottom
                                anchors.horizontalCenter: parent.horizontalCenter
                                anchors.bottomMargin: 5
                                width: 42
                                height: 10
                                radius: 4
                                color: Theme.alpha(themeCard.swatchAccent, 0.24)
                                border.width: 1
                                border.color: Theme.alpha(themeCard.swatchAccent, 0.5)

                                Row {
                                    anchors.centerIn: parent
                                    spacing: 4
                                    Repeater {
                                        model: 4
                                        Rectangle {
                                            required property int index
                                            width: 5
                                            height: 5
                                            radius: 1.5
                                            color: index === 1 ? themeCard.swatchAccent : Theme.alpha(themeCard.swatchAccent, 0.65)
                                        }
                                    }
                                }
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6

                            Rectangle {
                                implicitWidth: 10
                                implicitHeight: 10
                                radius: 5
                                color: themeCard.swatchAccent
                            }

                            Text {
                                text: themeCard.modelData.name
                                color: Theme.foreground
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeSmall
                                font.weight: themeCard.isApplied ? Font.DemiBold : Font.Medium
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }

                            Text {
                                visible: themeCard.isLoadingThis
                                text: I18n.tr("settings.appearance.applying")
                                color: Theme.primary
                                font.family: Theme.fontFamily
                                font.pixelSize: Math.max(9, Theme.fontSizeCaption - 1)
                            }

                            SvgIcon {
                                visible: themeCard.isApplied && !themeCard.isLoadingThis
                                icon: "checkmark"
                                size: 13
                                color: Theme.primary
                            }
                        }
                    }

                    MouseArea {
                        id: tMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: ThemeService.saveThemeSelection(themeCard.modelData.id)
                    }
                }
            }
        }
    }

    // 2. Unified Surface Opacity & Global Overrides (Phase 4)
    SettingsSection {
        title: I18n.tr("settings.appearance.globalOpacitySection")
        description: I18n.tr("settings.appearance.globalOpacitySectionDesc")
        sectionKey: "global-opacity"
        activeHighlightKey: root.highlightKey
        actionText: I18n.tr("settings.appearance.applyAll")
        actionIcon: "dialog-ok-apply"
        actionTooltip: I18n.tr("settings.appearance.applyAllTooltip")
        onActionClicked: ConfigService.applyGlobalOpacityToAll()

        SettingsSliderRow {
            title: I18n.tr("settings.appearance.globalOpacity")
            description: I18n.tr("settings.appearance.globalOpacityDesc")
            minimumValue: 0.20
            maximumValue: 1.00
            stepSize: 0.02
            value: ConfigService.globalOpacity
            valueText: Math.round(ConfigService.globalOpacity * 100) + "%"
            onValueModified: val => ConfigService.setGlobalOpacity(parseFloat(val.toFixed(2)))
        }

        Text {
            text: ConfigService.surfaceOpacityOverrideCount > 0
                ? I18n.tr("settings.appearance.overridesActive", { count: ConfigService.surfaceOpacityOverrideCount })
                : I18n.tr("settings.appearance.overridesNone")
            color: ConfigService.surfaceOpacityOverrideCount > 0 ? Theme.primary : Theme.foregroundMuted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeCaption
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }

        SettingsSliderRow {
            showDivider: true
            title: I18n.tr("settings.appearance.popupOpacity")
            description: ConfigService.hasSurfaceOpacityOverride("popup")
                ? (I18n.tr("common.customOverride") + " · " + I18n.tr("settings.appearance.popupOpacityDesc"))
                : (I18n.tr("common.followingGlobal") + " · " + I18n.tr("settings.appearance.popupOpacityDesc"))
            minimumValue: 0.20
            maximumValue: 1.00
            stepSize: 0.02
            value: ConfigService.popupOpacity
            valueText: Math.round(ConfigService.popupOpacity * 100) + "%"
            showResetAction: ConfigService.hasSurfaceOpacityOverride("popup")
            resetActionText: I18n.tr("common.followGlobal")
            onValueModified: val => ConfigService.setPopupOpacity(parseFloat(val.toFixed(2)))
            onResetRequested: ConfigService.clearSurfaceOpacityOverride("popup")
        }

        SettingsSliderRow {
            showDivider: true
            title: I18n.tr("settings.appearance.settingsOpacity")
            description: ConfigService.hasSurfaceOpacityOverride("settings")
                ? (I18n.tr("common.customOverride") + " · " + I18n.tr("settings.appearance.settingsOpacityDesc"))
                : (I18n.tr("common.followingGlobal") + " · " + I18n.tr("settings.appearance.settingsOpacityDesc"))
            minimumValue: 0.20
            maximumValue: 1.00
            stepSize: 0.02
            value: ConfigService.settingsOpacity
            valueText: Math.round(ConfigService.settingsOpacity * 100) + "%"
            showResetAction: ConfigService.hasSurfaceOpacityOverride("settings")
            resetActionText: I18n.tr("common.followGlobal")
            onValueModified: val => ConfigService.setSettingsOpacity(parseFloat(val.toFixed(2)))
            onResetRequested: ConfigService.clearSurfaceOpacityOverride("settings")
        }

        SettingsSliderRow {
            showDivider: true
            title: I18n.tr("settings.appearance.settingsScale")
            description: I18n.tr("settings.appearance.settingsScaleDesc")
            minimumValue: 0.85
            maximumValue: 1.15
            stepSize: 0.05
            value: ConfigService.settingsScale
            valueText: Math.round(ConfigService.settingsScale * 100) + "%"
            showResetAction: Math.abs(ConfigService.settingsScale - ConfigService.defaultSettingsScale) > 0.001
            resetActionText: I18n.tr("common.default")
            onValueModified: val => ConfigService.setSettingsScale(parseFloat(val.toFixed(2)))
            onResetRequested: ConfigService.setSettingsScale(ConfigService.defaultSettingsScale)
        }
    }

    // 2b. Independent Quick Popups & Menus (Per-Popup Scale & Opacity)
    SettingsSection {
        title: I18n.tr("settings.appearance.quickPopupsTitle")
        description: I18n.tr("settings.appearance.quickPopupsDesc")
        sectionKey: "popup-surfaces"
        activeHighlightKey: root.highlightKey
        actionText: I18n.tr("settings.appearance.resetAllPopups")
        actionIcon: "edit-undo"
        actionTooltip: I18n.tr("settings.appearance.resetAllPopupsTooltip")
        onActionClicked: ConfigService.resetAllQuickPopupAppearances()

        Flow {
            Layout.fillWidth: true
            spacing: 6

            Repeater {
                model: root.quickPopupCatalog

                Rectangle {
                    id: popupChip
                    required property var modelData
                    readonly property bool isSelected: root.selectedPopupKey === modelData.key
                    readonly property bool hasCustom: {
                        void(ConfigService.surfaceOpacityOverrides);
                        void(ConfigService.surfaceScales);
                        return ConfigService.hasSurfaceOpacityOverride(modelData.key)
                            || ConfigService.hasSurfaceScaleOverride(modelData.key);
                    }
                    implicitWidth: popupChipRow.implicitWidth + 16
                    implicitHeight: 30
                    radius: Theme.radiusSmall
                    color: popupChip.isSelected
                        ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.24 : 0.16)
                        : (pChipMouse.containsMouse ? Theme.hoverFill : Theme.subtleFill)
                    border.width: 1
                    border.color: popupChip.isSelected
                        ? Theme.primary
                        : (popupChip.hasCustom ? Theme.alpha(Theme.primary, 0.45) : Theme.divider)

                    RowLayout {
                        id: popupChipRow
                        anchors.centerIn: parent
                        spacing: 6

                        SvgIcon {
                            icon: popupChip.modelData.icon
                            fallbackIcon: "preferences-desktop"
                            size: 13
                            color: popupChip.isSelected ? Theme.primary : Theme.foregroundMuted
                        }

                        Text {
                            text: I18n.tr(popupChip.modelData.labelKey)
                            color: popupChip.isSelected ? Theme.foreground : Theme.foregroundMuted
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSizeCaption
                            font.weight: popupChip.isSelected ? Font.DemiBold : Font.Medium
                        }

                        Rectangle {
                            visible: popupChip.hasCustom
                            implicitWidth: 6
                            implicitHeight: 6
                            radius: 3
                            color: Theme.primary
                        }
                    }

                    MouseArea {
                        id: pChipMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.selectedPopupKey = popupChip.modelData.key
                    }
                }
            }
        }

        SettingsSliderRow {
            showDivider: true
            title: I18n.tr("settings.appearance.popupScaleLabel", { name: root.selectedPopupLabel() })
            description: I18n.tr("settings.appearance.popupScaleDesc")
            minimumValue: 0.80
            maximumValue: 1.30
            stepSize: 0.05
            value: root.selectedPopupScale
            valueText: Math.round(root.selectedPopupScale * 100) + "%"
            showResetAction: root.selectedPopupHasScaleOverride
            resetActionText: I18n.tr("common.default")
            onValueModified: val => ConfigService.setSurfaceScale(root.selectedPopupKey, parseFloat(val.toFixed(2)))
            onResetRequested: ConfigService.clearSurfaceScale(root.selectedPopupKey)
        }

        SettingsSliderRow {
            showDivider: true
            title: I18n.tr("settings.appearance.popupOpacityLabel", { name: root.selectedPopupLabel() })
            description: root.selectedPopupHasOpacityOverride
                ? I18n.tr("common.customOverride")
                : (ConfigService.hasSurfaceOpacityOverride("popup")
                    ? I18n.tr("settings.appearance.popupFollowingShared")
                    : I18n.tr("common.followingGlobal"))
            minimumValue: 0.20
            maximumValue: 1.00
            stepSize: 0.02
            value: root.selectedPopupOpacity
            valueText: Math.round(root.selectedPopupOpacity * 100) + "%"
            showResetAction: root.selectedPopupHasOpacityOverride
            resetActionText: I18n.tr("common.followGlobal")
            onValueModified: val => ConfigService.setSurfaceOpacityOverride(root.selectedPopupKey, parseFloat(val.toFixed(2)))
            onResetRequested: ConfigService.clearSurfaceOpacityOverride(root.selectedPopupKey)
        }
    }

    // 3. Visual Effects & Motion
    SettingsSection {
        title: I18n.tr("settings.appearance.effectsTitle")
        sectionKey: "effects"
        activeHighlightKey: root.highlightKey

        SettingsRow {
            title: I18n.tr("settings.appearance.blurTitle")
            description: I18n.tr("settings.appearance.blurDesc")

            SettingsSwitch {
                checked: ConfigService.blurEnabled
                accessibleName: I18n.tr("settings.appearance.blurTitle")
                onToggled: ConfigService.setBlurEnabled(!ConfigService.blurEnabled)
            }
        }

        SettingsRow {
            showDivider: true
            title: I18n.tr("settings.appearance.reducedMotionTitle")
            description: I18n.tr("settings.appearance.reducedMotionDesc")

            SettingsSwitch {
                checked: ConfigService.reducedMotion
                accessibleName: I18n.tr("settings.appearance.reducedMotionTitle")
                onToggled: ConfigService.setReducedMotion(!ConfigService.reducedMotion)
            }
        }
    }

    // 4. Language & Locale (Phase 5)
    SettingsSection {
        title: I18n.tr("settings.appearance.languageSection")
        description: I18n.tr("settings.appearance.languageSectionDesc")
        sectionKey: "language"
        activeHighlightKey: root.highlightKey

        SettingsRow {
            title: I18n.tr("settings.appearance.languageRow")
            description: I18n.tr("settings.appearance.languageActiveDesc", {
                locale: I18n.qtLocaleName,
                lang: I18n.language === "tr" ? I18n.tr("common.turkish") : I18n.tr("common.english")
            })

            SettingsSegmentedControl {
                currentId: ConfigService.languageOverride
                options: [
                    { id: "system", label: I18n.tr("common.systemDefault") },
                    { id: "en", label: I18n.tr("common.english") },
                    { id: "tr", label: I18n.tr("common.turkish") }
                ]
                onSelected: langId => ConfigService.setLanguageOverride(langId)
            }
        }
    }

    // 5. Cross-navigation to canonical per-surface appearance pages (no duplicate controls)
    SettingsSection {
        title: I18n.tr("settings.appearance.surfaceLinksTitle")
        description: I18n.tr("settings.appearance.surfaceLinksDesc")

        Flow {
            Layout.fillWidth: true
            spacing: 8

            IconButton {
                text: I18n.tr("settings.appearance.linkBar")
                icon: "view-split-top-bottom"
                size: 30
                radius: Theme.radiusSmall
                backgroundColor: Theme.subtleFill
                iconColor: Theme.foreground
                onClicked: root.navigateRequested("bar", "", "appearance")
            }

            IconButton {
                text: I18n.tr("settings.appearance.linkDock")
                icon: "view-grid"
                size: 30
                radius: Theme.radiusSmall
                backgroundColor: Theme.subtleFill
                iconColor: Theme.foreground
                onClicked: root.navigateRequested("dock", "appearance", "dock-appearance")
            }

            IconButton {
                text: I18n.tr("settings.appearance.linkLauncher")
                icon: "start-here-kde"
                size: 30
                radius: Theme.radiusSmall
                backgroundColor: Theme.subtleFill
                iconColor: Theme.foreground
                onClicked: root.navigateRequested("launcher", "", "launcher-appearance")
            }

            IconButton {
                text: I18n.tr("settings.appearance.linkControlCenter")
                icon: "configure"
                size: 30
                radius: Theme.radiusSmall
                backgroundColor: Theme.subtleFill
                iconColor: Theme.foreground
                onClicked: root.navigateRequested("controlcenter", "", "cc-appearance")
            }
        }
    }
}
