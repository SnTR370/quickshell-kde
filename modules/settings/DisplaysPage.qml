import QtQuick
import QtQuick.Layouts
import Quickshell
import "../../services"
import "../../components"
import "."

ColumnLayout {
    id: root

    property string highlightKey: ""
    // Session-only expanded output editor state (never persisted)
    property string expandedProfileScreen: ""
    signal closeRequested()

    readonly property int disconnectedProfileCount: {
        const profiles = ConfigService.dockMonitorProfiles || {};
        const screens = Quickshell.screens || [];
        const connected = {};
        for (let i = 0; i < screens.length; i++) {
            if (screens[i] && screens[i].name) connected[screens[i].name] = true;
        }
        let count = 0;
        for (const name in profiles) {
            if (!connected[name]) count += 1;
        }
        return count;
    }

    function toggleExpandedProfileScreen(name) {
        root.expandedProfileScreen = (root.expandedProfileScreen === name) ? "" : name;
    }

    Layout.fillWidth: true
    spacing: 18

    // 1. Bar & Dock Output Display Assignment
    SettingsSection {
        title: "Shell Output Assignment"
        description: "Choose whether the Top Bar and Dock appear on all connected monitors or only selected outputs."
        sectionKey: "display-outputs"
        activeHighlightKey: root.highlightKey
        actionText: "KDE Display Settings"
        actionIcon: "preferences-desktop-display"
        actionTooltip: "Open KDE System Settings for resolution, refresh rate, and monitor arrangement"
        onActionClicked: {
            KWinService.openKdeSettings("kcm_kscreen");
            root.closeRequested();
        }

        // Bar Output Displays
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 8

            Text {
                text: "Bar Output Displays"
                color: Theme.foreground
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall + 1
                font.weight: Font.Medium
            }

            Flow {
                Layout.fillWidth: true
                spacing: 8

                Rectangle {
                    id: barAllBtn
                    implicitWidth: barAllLabel.implicitWidth + 24
                    implicitHeight: 32
                    radius: Theme.radiusSmall
                    color: (ConfigService.barMonitors === "all")
                        ? Theme.primary
                        : (bAllMouse.pressed ? Theme.pressFill : (bAllMouse.containsMouse ? Theme.hoverFill : Theme.alpha(Theme.background, Theme.isDarkTheme ? 0.36 : 0.45)))
                    border.width: 1
                    border.color: (ConfigService.barMonitors === "all") ? Theme.primary : Theme.divider

                    Text {
                        id: barAllLabel
                        anchors.centerIn: parent
                        text: "All Displays"
                        color: (ConfigService.barMonitors === "all") ? Theme.contrastColor(Theme.primary) : Theme.foreground
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeSmall
                        font.weight: (ConfigService.barMonitors === "all") ? Font.DemiBold : Font.Medium
                    }

                    MouseArea {
                        id: bAllMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: ConfigService.setBarMonitors("all")
                    }
                }

                Repeater {
                    model: Quickshell.screens

                    Rectangle {
                        id: bScrBtn
                        required property var modelData
                        readonly property bool isAllowed: ConfigService.isScreenAllowed(modelData, ConfigService.barMonitors)
                        readonly property bool selectedIndividually: ConfigService.barMonitors !== "all" && isAllowed
                        implicitWidth: Math.min(260, bScrLabel.implicitWidth + 24)
                        implicitHeight: 32
                        radius: Theme.radiusSmall
                        color: bScrBtn.selectedIndividually
                            ? Theme.primary
                            : (bScrMouse.pressed ? Theme.pressFill : (bScrMouse.containsMouse ? Theme.hoverFill : Theme.alpha(Theme.background, Theme.isDarkTheme ? 0.36 : 0.45)))
                        border.width: 1
                        border.color: bScrBtn.selectedIndividually ? Theme.primary : Theme.divider

                        Text {
                            id: bScrLabel
                            anchors.centerIn: parent
                            width: parent.width - 16
                            horizontalAlignment: Text.AlignHCenter
                            text: bScrBtn.modelData.name + (bScrBtn.modelData.model ? (" (" + bScrBtn.modelData.model + ")") : "")
                            color: bScrBtn.selectedIndividually ? Theme.contrastColor(Theme.primary) : Theme.foreground
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSizeSmall
                            font.weight: bScrBtn.selectedIndividually ? Font.DemiBold : Font.Medium
                            elide: Text.ElideRight
                        }

                        MouseArea {
                            id: bScrMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: ConfigService.toggleBarMonitor(bScrBtn.modelData.name)
                        }
                    }
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: Theme.divider
        }

        // Dock Output Displays
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 8

            Text {
                text: "Dock Output Displays"
                color: Theme.foreground
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall + 1
                font.weight: Font.Medium
            }

            Flow {
                Layout.fillWidth: true
                spacing: 8

                Rectangle {
                    id: dockAllBtn
                    implicitWidth: dockAllLabel.implicitWidth + 24
                    implicitHeight: 32
                    radius: Theme.radiusSmall
                    color: (ConfigService.dockMonitors === "all")
                        ? Theme.primary
                        : (dAllMouse.pressed ? Theme.pressFill : (dAllMouse.containsMouse ? Theme.hoverFill : Theme.alpha(Theme.background, Theme.isDarkTheme ? 0.36 : 0.45)))
                    border.width: 1
                    border.color: (ConfigService.dockMonitors === "all") ? Theme.primary : Theme.divider

                    Text {
                        id: dockAllLabel
                        anchors.centerIn: parent
                        text: "All Displays"
                        color: (ConfigService.dockMonitors === "all") ? Theme.contrastColor(Theme.primary) : Theme.foreground
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeSmall
                        font.weight: (ConfigService.dockMonitors === "all") ? Font.DemiBold : Font.Medium
                    }

                    MouseArea {
                        id: dAllMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: ConfigService.setDockMonitors("all")
                    }
                }

                Repeater {
                    model: Quickshell.screens

                    Rectangle {
                        id: dScrBtn
                        required property var modelData
                        readonly property bool isAllowed: ConfigService.isScreenAllowed(modelData, ConfigService.dockMonitors)
                        readonly property bool selectedIndividually: ConfigService.dockMonitors !== "all" && isAllowed
                        implicitWidth: Math.min(260, dScrLabel.implicitWidth + 24)
                        implicitHeight: 32
                        radius: Theme.radiusSmall
                        color: dScrBtn.selectedIndividually
                            ? Theme.primary
                            : (dScrMouse.pressed ? Theme.pressFill : (dScrMouse.containsMouse ? Theme.hoverFill : Theme.alpha(Theme.background, Theme.isDarkTheme ? 0.36 : 0.45)))
                        border.width: 1
                        border.color: dScrBtn.selectedIndividually ? Theme.primary : Theme.divider

                        Text {
                            id: dScrLabel
                            anchors.centerIn: parent
                            width: parent.width - 16
                            horizontalAlignment: Text.AlignHCenter
                            text: dScrBtn.modelData.name + (dScrBtn.modelData.model ? (" (" + dScrBtn.modelData.model + ")") : "")
                            color: dScrBtn.selectedIndividually ? Theme.contrastColor(Theme.primary) : Theme.foreground
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSizeSmall
                            font.weight: dScrBtn.selectedIndividually ? Font.DemiBold : Font.Medium
                            elide: Text.ElideRight
                        }

                        MouseArea {
                            id: dScrMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: ConfigService.toggleDockMonitor(dScrBtn.modelData.name)
                        }
                    }
                }
            }
        }
    }

    // 2. Per-Monitor Dock Profiles (DOCK-012)
    SettingsSection {
        title: "Per-Monitor Dock Profiles"
        description: "Override Dock layout per connected display while keeping global Dock settings as inherited defaults. Pinned apps and stacks remain shared across monitors; profiles for disconnected monitors are preserved automatically."
        sectionKey: "display-profiles"
        activeHighlightKey: root.highlightKey

        Text {
            visible: root.disconnectedProfileCount > 0
            text: root.disconnectedProfileCount + " saved profile(s) for temporarily disconnected monitor(s) are preserved and will reapply when reconnected."
            color: Theme.foregroundMuted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeCaption
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }

        Repeater {
            model: Quickshell.screens

            Rectangle {
                id: profRow
                required property var modelData
                readonly property string screenName: modelData ? modelData.name : ""
                readonly property var overrides: ConfigService.getDockMonitorProfile(profRow.screenName)
                readonly property var eff: ConfigService.effectiveDockProfile(profRow.screenName)
                readonly property bool hasOverride: overrides !== null
                readonly property bool expanded: root.expandedProfileScreen === profRow.screenName

                Layout.fillWidth: true
                implicitHeight: profRowCol.implicitHeight + 20
                radius: Theme.radiusSmall
                color: Theme.alpha(Theme.background, Theme.isDarkTheme ? 0.30 : 0.48)
                border.width: 1
                border.color: profRow.expanded ? Theme.alpha(Theme.primary, 0.45) : Theme.divider

                ColumnLayout {
                    id: profRowCol
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 10

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8

                        SvgIcon {
                            icon: "video-display"
                            size: 16
                            color: profRow.hasOverride ? Theme.primary : Theme.foregroundMuted
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 6

                                Text {
                                    text: profRow.screenName + (profRow.modelData && profRow.modelData.model ? (" (" + profRow.modelData.model + ")") : "")
                                    color: Theme.foreground
                                    font.family: Theme.fontFamily
                                    font.pixelSize: Theme.fontSizeSmall + 1
                                    font.weight: Font.DemiBold
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }

                                Badge {
                                    text: profRow.hasOverride ? "Custom Override" : "Inherited"
                                    badgeColor: profRow.hasOverride ? Theme.primary : Theme.foregroundMuted
                                }
                            }

                            Text {
                                text: profRow.hasOverride
                                    ? ("Overridden keys: " + Object.keys(profRow.overrides).join(", "))
                                    : ("Inheriting global Dock defaults (" + profRow.eff.edge + ", " + profRow.eff.iconSize + " px)")
                                color: profRow.hasOverride ? Theme.primary : Theme.foregroundMuted
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeCaption
                                elide: Text.ElideMiddle
                                Layout.fillWidth: true
                            }
                        }

                        IconButton {
                            size: 26
                            radius: Theme.radiusSmall
                            icon: profRow.expanded ? "arrow-up" : "arrow-down"
                            backgroundColor: Theme.subtleFill
                            iconColor: Theme.foreground
                            tooltip: profRow.expanded ? "Collapse overrides" : "Customize monitor overrides"
                            onClicked: root.toggleExpandedProfileScreen(profRow.screenName)
                        }

                        IconButton {
                            visible: profRow.hasOverride
                            text: "Reset All"
                            icon: "edit-undo"
                            iconSize: 12
                            size: 26
                            radius: Theme.radiusSmall
                            backgroundColor: Theme.subtleFill
                            iconColor: Theme.error
                            tooltip: "Reset all overrides for this monitor back to global defaults"
                            onClicked: ConfigService.clearDockMonitorProfile(profRow.screenName)
                        }
                    }

                    // Per-output override editor
                    ColumnLayout {
                        visible: profRow.expanded
                        Layout.fillWidth: true
                        spacing: 10

                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 1
                            color: Theme.divider
                        }

                        // Edge Placement
                        SettingsRow {
                            title: "Edge Placement"
                            description: "Effective: " + profRow.eff.edge
                            badgeText: (profRow.overrides && profRow.overrides.edge !== undefined) ? "Override" : "Inherited"
                            badgeColor: (profRow.overrides && profRow.overrides.edge !== undefined) ? Theme.primary : Theme.foregroundMuted

                            SettingsSegmentedControl {
                                currentId: (profRow.overrides && profRow.overrides.edge !== undefined) ? profRow.overrides.edge : ""
                                options: [
                                    { id: "", label: "Default" },
                                    { id: "bottom", label: "Bottom" },
                                    { id: "top", label: "Top" },
                                    { id: "left", label: "Left" },
                                    { id: "right", label: "Right" }
                                ]
                                onSelected: edgeId => {
                                    if (edgeId === "") {
                                        ConfigService.clearDockMonitorProfileKey(profRow.screenName, "edge");
                                    } else {
                                        ConfigService.setDockMonitorProfileKey(profRow.screenName, "edge", edgeId);
                                    }
                                }
                            }
                        }

                        // Floating Mode
                        SettingsRow {
                            showDivider: true
                            title: "Floating Mode"
                            description: "Effective: " + (profRow.eff.floating ? "Floating" : "Attached")
                            badgeText: (profRow.overrides && profRow.overrides.floating !== undefined) ? "Override" : "Inherited"
                            badgeColor: (profRow.overrides && profRow.overrides.floating !== undefined) ? Theme.primary : Theme.foregroundMuted

                            SettingsSwitch {
                                checked: profRow.eff.floating
                                accessibleName: profRow.screenName + " floating dock override"
                                onToggled: ConfigService.setDockMonitorProfileKey(profRow.screenName, "floating", !profRow.eff.floating)
                            }

                            IconButton {
                                visible: profRow.overrides && profRow.overrides.floating !== undefined
                                text: "Default"
                                size: 24
                                radius: Theme.radiusSmall
                                backgroundColor: Theme.subtleFill
                                iconColor: Theme.foregroundMuted
                                onClicked: ConfigService.clearDockMonitorProfileKey(profRow.screenName, "floating")
                            }
                        }

                        // Icon Size
                        SettingsSliderRow {
                            showDivider: true
                            title: "Icon Size"
                            description: (profRow.overrides && profRow.overrides.iconSize !== undefined) ? "Override active" : "Inherited from global Dock"
                            minimumValue: 20
                            maximumValue: 128
                            stepSize: 2
                            sliderWidth: 156
                            value: profRow.eff.iconSize
                            valueText: profRow.eff.iconSize + " px"
                            showResetAction: Boolean(profRow.overrides && profRow.overrides.iconSize !== undefined)
                            onValueModified: val => ConfigService.setDockMonitorProfileKey(profRow.screenName, "iconSize", Math.round(val))
                            onResetRequested: ConfigService.clearDockMonitorProfileKey(profRow.screenName, "iconSize")
                        }

                        // Edge Offset
                        SettingsSliderRow {
                            showDivider: true
                            title: "Floating Edge Offset"
                            description: (profRow.overrides && profRow.overrides.edgeOffset !== undefined) ? "Override active" : "Inherited from global Dock"
                            minimumValue: 0
                            maximumValue: 64
                            stepSize: 1
                            sliderWidth: 156
                            value: profRow.eff.edgeOffset
                            valueText: profRow.eff.edgeOffset + " px"
                            showResetAction: Boolean(profRow.overrides && profRow.overrides.edgeOffset !== undefined)
                            onValueModified: val => ConfigService.setDockMonitorProfileKey(profRow.screenName, "edgeOffset", Math.round(val))
                            onResetRequested: ConfigService.clearDockMonitorProfileKey(profRow.screenName, "edgeOffset")
                        }

                        // Auto-hide
                        SettingsRow {
                            showDivider: true
                            title: "Auto-hide"
                            description: "Effective: " + (profRow.eff.autoHide ? "On" : "Off")
                            badgeText: (profRow.overrides && profRow.overrides.autoHide !== undefined) ? "Override" : "Inherited"
                            badgeColor: (profRow.overrides && profRow.overrides.autoHide !== undefined) ? Theme.primary : Theme.foregroundMuted

                            SettingsSwitch {
                                checked: profRow.eff.autoHide
                                accessibleName: profRow.screenName + " auto-hide override"
                                onToggled: ConfigService.setDockMonitorProfileKey(profRow.screenName, "autoHide", !profRow.eff.autoHide)
                            }

                            IconButton {
                                visible: profRow.overrides && profRow.overrides.autoHide !== undefined
                                text: "Default"
                                size: 24
                                radius: Theme.radiusSmall
                                backgroundColor: Theme.subtleFill
                                iconColor: Theme.foregroundMuted
                                onClicked: ConfigService.clearDockMonitorProfileKey(profRow.screenName, "autoHide")
                            }
                        }

                        // Intellihide
                        SettingsRow {
                            showDivider: true
                            title: "Intellihide"
                            description: "Effective: " + (profRow.eff.intellihide ? "On" : "Off")
                            badgeText: (profRow.overrides && profRow.overrides.intellihide !== undefined) ? "Override" : "Inherited"
                            badgeColor: (profRow.overrides && profRow.overrides.intellihide !== undefined) ? Theme.primary : Theme.foregroundMuted

                            SettingsSwitch {
                                checked: profRow.eff.intellihide
                                accessibleName: profRow.screenName + " intellihide override"
                                onToggled: ConfigService.setDockMonitorProfileKey(profRow.screenName, "intellihide", !profRow.eff.intellihide)
                            }

                            IconButton {
                                visible: profRow.overrides && profRow.overrides.intellihide !== undefined
                                text: "Default"
                                size: 24
                                radius: Theme.radiusSmall
                                backgroundColor: Theme.subtleFill
                                iconColor: Theme.foregroundMuted
                                onClicked: ConfigService.clearDockMonitorProfileKey(profRow.screenName, "intellihide")
                            }
                        }
                    }
                }
            }
        }

        Text {
            visible: Quickshell.screens.length === 0
            text: "No displays detected."
            color: Theme.foregroundMuted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeSmall
        }
    }
}
