import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "."

ColumnLayout {
    id: root

    property string highlightKey: ""
    signal navigateRequested(string pageId, string subpageId, string sectionKey)

    readonly property bool isVerticalEdge: ConfigService.barEdge === "left" || ConfigService.barEdge === "right"
    readonly property bool hasCustomBarOpacity: ConfigService.hasSurfaceOpacityOverride("bar")

    function slotLabel(slotName) {
        if (slotName === "left") return I18n.tr("settings.bar.slotLeft");
        if (slotName === "center") return I18n.tr("settings.bar.slotCenter");
        return I18n.tr("settings.bar.slotRight");
    }

    Layout.fillWidth: true
    spacing: 18

    // Contextual Live Top Bar Preview
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: 112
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

        // Sample maximized app window demonstrating Reserve Space vs Overlay
        Rectangle {
            readonly property int barInset: (!ConfigService.barEnabled || !ConfigService.barReserveSpace)
                ? 0
                : (Math.round(Math.min(40, Math.max(16, ConfigService.barHeight * 0.65))) + (ConfigService.barFloating ? Math.min(12, Math.round(ConfigService.barEdgeOffset * 0.6)) : 0))
            anchors.fill: parent
            anchors.topMargin: ConfigService.barEdge === "top" ? (barInset + 6) : 10
            anchors.bottomMargin: ConfigService.barEdge === "bottom" ? (barInset + 6) : 10
            anchors.leftMargin: ConfigService.barEdge === "left" ? (barInset + 6) : 18
            anchors.rightMargin: ConfigService.barEdge === "right" ? (barInset + 6) : 18
            radius: Theme.radiusSmall
            color: Theme.alpha(Theme.surface, Theme.isDarkTheme ? 0.62 : 0.72)
            border.width: 1
            border.color: Theme.divider

            Text {
                anchors.centerIn: parent
                text: !ConfigService.barEnabled
                    ? I18n.tr("settings.bar.hidden")
                    : (ConfigService.barReserveSpace ? I18n.tr("settings.bar.workAreaPreserved") : I18n.tr("settings.bar.overlayMode"))
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeCaption
            }
        }

        // Live preview Bar surface
        Surface {
            visible: ConfigService.barEnabled
            readonly property int scaledThick: Math.round(Math.min(40, Math.max(16, ConfigService.barHeight * 0.65)))
            readonly property int scaledGap: ConfigService.barFloating ? Math.min(12, Math.round(ConfigService.barEdgeOffset * 0.6)) : 0
            anchors.top: (root.isVerticalEdge || ConfigService.barEdge === "top") ? parent.top : undefined
            anchors.bottom: (root.isVerticalEdge || ConfigService.barEdge === "bottom") ? parent.bottom : undefined
            anchors.left: (!root.isVerticalEdge || ConfigService.barEdge === "left") ? parent.left : undefined
            anchors.right: (!root.isVerticalEdge || ConfigService.barEdge === "right") ? parent.right : undefined
            anchors.topMargin: (ConfigService.barEdge === "top" || root.isVerticalEdge) ? scaledGap : 0
            anchors.bottomMargin: (ConfigService.barEdge === "bottom" || root.isVerticalEdge) ? scaledGap : 0
            anchors.leftMargin: (ConfigService.barEdge === "left" || !root.isVerticalEdge) ? scaledGap : 0
            anchors.rightMargin: (ConfigService.barEdge === "right" || !root.isVerticalEdge) ? scaledGap : 0
            height: root.isVerticalEdge ? undefined : scaledThick
            width: root.isVerticalEdge ? scaledThick : undefined
            elevation: ConfigService.barFloating ? 2 : 0
            radius: ConfigService.barFloating ? Theme.radiusSmall : 0
            borderVisible: ConfigService.barFloating
            color: Theme.alpha(Theme.background, ConfigService.barOpacity)
            border.color: Theme.glassBorder

            RowLayout {
                visible: !root.isVerticalEdge
                anchors.fill: parent
                anchors.leftMargin: 10
                anchors.rightMargin: 10
                spacing: 8

                Rectangle { implicitWidth: 28; implicitHeight: 8; radius: 4; color: Theme.primary }
                Item { Layout.fillWidth: true }
                Text {
                    text: "12:00 • " + ConfigService.barHeight + " px • " + Math.round(ConfigService.barOpacity * 100) + "%"
                    color: Theme.foreground
                    font.family: Theme.fontFamilyMono
                    font.pixelSize: Math.max(9, Theme.fontSizeCaption - 1)
                    font.weight: Font.DemiBold
                }
                Item { Layout.fillWidth: true }
                Rectangle { implicitWidth: 10; implicitHeight: 10; radius: 5; color: Theme.accent }
                Rectangle { implicitWidth: 10; implicitHeight: 10; radius: 5; color: Theme.warning }
            }
        }
    }

    // 1. General
    SettingsSection {
        title: I18n.tr("settings.bar.general")
        sectionKey: "general"
        activeHighlightKey: root.highlightKey

        SettingsRow {
            title: I18n.tr("settings.bar.enableTitle")
            description: I18n.tr("settings.bar.enableDesc")

            SettingsSwitch {
                checked: ConfigService.barEnabled
                accessibleName: I18n.tr("settings.bar.enableTitle")
                onToggled: ConfigService.setBarEnabled(!ConfigService.barEnabled)
            }
        }
    }

    // 2. Top Bar Modules (Phase 2 — independent persistent visibility controls)
    SettingsSection {
        title: I18n.tr("settings.bar.modulesTitle")
        description: I18n.tr("settings.bar.modulesDesc")
        sectionKey: "modules"
        activeHighlightKey: root.highlightKey
        actionText: ConfigService.hiddenBarModuleCount > 0 ? I18n.tr("common.showAll") : ""
        actionIcon: "view-visible"
        actionTooltip: I18n.tr("settings.bar.showAllModulesTooltip")
        onActionClicked: ConfigService.resetBarModuleVisibility()

        Repeater {
            model: ModuleRegistry.registeredModules

            ColumnLayout {
                id: modRow
                required property var modelData
                required property int index
                readonly property string moduleId: modelData.id
                readonly property bool isVisibleModule: {
                    void(ConfigService.barModuleVisibility);
                    return ConfigService.isBarModuleVisible(modRow.moduleId);
                }
                readonly property string moduleSlot: {
                    void(ConfigService.barLeft);
                    void(ConfigService.barCenter);
                    void(ConfigService.barRight);
                    return ConfigService.getBarModuleSlot(modRow.moduleId);
                }
                readonly property string localizedTitle: {
                    void(I18n.language);
                    return ModuleRegistry.localizedName(modRow.moduleId);
                }
                readonly property string localizedDesc: {
                    void(I18n.language);
                    return ModuleRegistry.localizedDescription(modRow.moduleId);
                }

                Layout.fillWidth: true
                spacing: 8

                Rectangle {
                    visible: modRow.index > 0
                    Layout.fillWidth: true
                    Layout.preferredHeight: 1
                    color: Theme.divider
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10

                    Rectangle {
                        implicitWidth: 28
                        implicitHeight: 28
                        radius: Theme.radiusSmall
                        color: modRow.isVisibleModule
                            ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.18 : 0.12)
                            : Theme.subtleFill
                        border.width: 1
                        border.color: modRow.isVisibleModule ? Theme.alpha(Theme.primary, 0.35) : Theme.divider

                        SvgIcon {
                            anchors.centerIn: parent
                            icon: modRow.modelData.icon || "application-x-executable"
                            size: 14
                            color: modRow.isVisibleModule ? Theme.primary : Theme.foregroundMuted
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        spacing: 2

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6

                            Text {
                                text: modRow.localizedTitle
                                color: modRow.isVisibleModule ? Theme.foreground : Theme.foregroundMuted
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeSmall + 1
                                font.weight: Font.Medium
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                            }

                            Badge {
                                text: root.slotLabel(modRow.moduleSlot)
                                badgeColor: modRow.isVisibleModule ? Theme.primary : Theme.foregroundMuted
                            }
                        }

                        Text {
                            text: modRow.localizedDesc
                            color: Theme.foregroundMuted
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSizeCaption
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                        }
                    }

                    SettingsSwitch {
                        checked: modRow.isVisibleModule
                        accessibleName: modRow.localizedTitle
                        onToggled: ConfigService.setBarModuleVisible(modRow.moduleId, !modRow.isVisibleModule)
                    }
                }
            }
        }
    }

    // 3. Appearance (single canonical home for Bar size & opacity)
    SettingsSection {
        title: I18n.tr("settings.bar.appearanceTitle")
        description: I18n.tr("settings.bar.appearanceDesc")
        sectionKey: "appearance"
        activeHighlightKey: root.highlightKey
        actionText: I18n.tr("settings.bar.resetAppearance")
        actionIcon: "edit-undo"
        actionTooltip: I18n.tr("settings.bar.resetAppearanceTooltip")
        onActionClicked: ConfigService.resetBarAppearance()

        SettingsSliderRow {
            title: I18n.tr("settings.bar.height")
            minimumValue: 24
            maximumValue: 64
            stepSize: 2
            value: ConfigService.barHeight
            valueText: ConfigService.barHeight + " px"
            onValueModified: val => ConfigService.setBarHeight(Math.round(val))
        }

        SettingsSliderRow {
            showDivider: true
            title: I18n.tr("settings.bar.opacity")
            description: root.hasCustomBarOpacity
                ? I18n.tr("common.customOverride")
                : I18n.tr("common.followingGlobal")
            minimumValue: 0.20
            maximumValue: 1.00
            stepSize: 0.02
            value: ConfigService.barOpacity
            valueText: Math.round(ConfigService.barOpacity * 100) + "%"
            showResetAction: root.hasCustomBarOpacity
            resetActionText: I18n.tr("common.followGlobal")
            onValueModified: val => ConfigService.setBarOpacity(parseFloat(val.toFixed(2)))
            onResetRequested: ConfigService.clearSurfaceOpacityOverride("bar")
        }

        SettingsRow {
            showDivider: true
            title: I18n.tr("settings.bar.surfaceMode")
            description: ConfigService.barFloating
                ? I18n.tr("settings.bar.surfaceFloatingDesc")
                : I18n.tr("settings.bar.surfaceAttachedDesc")

            SettingsSegmentedControl {
                currentId: ConfigService.barFloating ? "floating" : "attached"
                options: [
                    { id: "floating", label: I18n.tr("common.floating") },
                    { id: "attached", label: I18n.tr("common.attached") }
                ]
                onSelected: optId => ConfigService.setBarFloating(optId === "floating")
            }
        }

        SettingsSliderRow {
            visible: ConfigService.barFloating
            showDivider: true
            title: I18n.tr("settings.bar.edgeOffset")
            minimumValue: 0
            maximumValue: 32
            stepSize: 1
            value: ConfigService.barEdgeOffset
            valueText: ConfigService.barEdgeOffset + " px"
            onValueModified: val => ConfigService.setBarEdgeOffset(Math.round(val))
        }
    }

    // 4. Placement & Work Area Policy
    SettingsSection {
        title: I18n.tr("settings.bar.placementTitle")
        sectionKey: "placement"
        activeHighlightKey: root.highlightKey

        SettingsRow {
            title: I18n.tr("settings.bar.screenEdge")
            description: I18n.tr("settings.bar.screenEdgeDesc")

            SettingsSegmentedControl {
                currentId: ConfigService.barEdge
                options: [
                    { id: "top", label: I18n.tr("common.top") },
                    { id: "bottom", label: I18n.tr("common.bottom") },
                    { id: "left", label: I18n.tr("common.left") },
                    { id: "right", label: I18n.tr("common.right") }
                ]
                onSelected: edgeId => ConfigService.setBarEdge(edgeId)
            }
        }

        SettingsRow {
            showDivider: true
            title: I18n.tr("settings.bar.workAreaPolicy")
            description: ConfigService.barReserveSpace
                ? I18n.tr("settings.bar.reserveSpaceDesc")
                : I18n.tr("settings.bar.overlayDesc")
            descriptionColor: ConfigService.barReserveSpace ? Theme.foregroundMuted : Theme.warning

            SettingsSegmentedControl {
                currentId: ConfigService.barReserveSpace ? "reserve" : "overlay"
                options: [
                    { id: "reserve", label: I18n.tr("settings.bar.reserveSpace") },
                    { id: "overlay", label: I18n.tr("settings.bar.overlay") }
                ]
                onSelected: modeId => ConfigService.setBarReserveSpace(modeId === "reserve")
            }
        }

        SettingsRow {
            showDivider: true
            title: I18n.tr("settings.bar.outputDisplays")
            description: ConfigService.barMonitors === "none"
                ? I18n.tr("settings.bar.outputsNone")
                : (ConfigService.barMonitors === "all"
                    ? I18n.tr("settings.bar.outputsAll")
                    : I18n.tr("settings.bar.outputsSelected"))

            IconButton {
                text: I18n.tr("settings.bar.manageDisplays")
                icon: "video-display"
                size: 28
                radius: Theme.radiusSmall
                backgroundColor: Theme.subtleFill
                iconColor: Theme.foreground
                onClicked: root.navigateRequested("displays", "", "display-outputs")
            }
        }
    }
}
