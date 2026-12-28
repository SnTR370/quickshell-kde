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
                    ? "Bar Hidden"
                    : (ConfigService.barReserveSpace ? "Work Area Preserved" : "Overlay (Window Extends Behind Bar)")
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
        title: "General"
        sectionKey: "general"
        activeHighlightKey: root.highlightKey

        SettingsRow {
            title: "Enable Top Bar"
            description: "Show the QS-KDE status and quick-settings panel bar."

            SettingsSwitch {
                checked: ConfigService.barEnabled
                accessibleName: "Enable Top Bar"
                onToggled: ConfigService.setBarEnabled(!ConfigService.barEnabled)
            }
        }
    }

    // 2. Appearance (single canonical home for Bar size & opacity)
    SettingsSection {
        title: "Appearance"
        description: "Opacity adjusts background glass material only — text, icons, and indicators stay crisp."
        sectionKey: "appearance"
        activeHighlightKey: root.highlightKey
        actionText: "Reset Bar Appearance"
        actionIcon: "edit-undo"
        actionTooltip: "Reset Top Bar height, opacity, and edge offset to defaults"
        onActionClicked: ConfigService.resetBarAppearance()

        SettingsSliderRow {
            title: "Bar Height"
            minimumValue: 24
            maximumValue: 64
            stepSize: 2
            value: ConfigService.barHeight
            valueText: ConfigService.barHeight + " px"
            onValueModified: val => ConfigService.setBarHeight(Math.round(val))
        }

        SettingsSliderRow {
            showDivider: true
            title: "Bar Opacity"
            minimumValue: 0.20
            maximumValue: 1.00
            stepSize: 0.02
            value: ConfigService.barOpacity
            valueText: Math.round(ConfigService.barOpacity * 100) + "%"
            onValueModified: val => ConfigService.setBarOpacity(parseFloat(val.toFixed(2)))
        }

        SettingsRow {
            showDivider: true
            title: "Surface Mode"
            description: ConfigService.barFloating
                ? "Floating island separated from the screen edge with rounded glass corners."
                : "Edge-attached full-span panel flush against the monitor boundary."

            SettingsSegmentedControl {
                currentId: ConfigService.barFloating ? "floating" : "attached"
                options: [
                    { id: "floating", label: "Floating" },
                    { id: "attached", label: "Attached" }
                ]
                onSelected: optId => ConfigService.setBarFloating(optId === "floating")
            }
        }

        SettingsSliderRow {
            visible: ConfigService.barFloating
            showDivider: true
            title: "Floating Edge Offset"
            minimumValue: 0
            maximumValue: 32
            stepSize: 1
            value: ConfigService.barEdgeOffset
            valueText: ConfigService.barEdgeOffset + " px"
            onValueModified: val => ConfigService.setBarEdgeOffset(Math.round(val))
        }
    }

    // 3. Placement & Work Area Policy
    SettingsSection {
        title: "Placement"
        sectionKey: "placement"
        activeHighlightKey: root.highlightKey

        SettingsRow {
            title: "Screen Edge"
            description: "Anchor the panel bar to any horizontal or vertical display boundary."

            SettingsSegmentedControl {
                currentId: ConfigService.barEdge
                options: [
                    { id: "top", label: "Top" },
                    { id: "bottom", label: "Bottom" },
                    { id: "left", label: "Left" },
                    { id: "right", label: "Right" }
                ]
                onSelected: edgeId => ConfigService.setBarEdge(edgeId)
            }
        }

        SettingsRow {
            showDivider: true
            title: "Work Area Policy"
            description: ConfigService.barReserveSpace
                ? "Reserves exact bar space (including any floating gap) so maximized windows and desktop icons stay clear of the bar. Existing Plasma panels are left untouched."
                : "Overlay mode reserves zero work area and anchors to the physical screen edge — the bar can cover underlying window titlebars and desktop icons."
            descriptionColor: ConfigService.barReserveSpace ? Theme.foregroundMuted : Theme.warning

            SettingsSegmentedControl {
                currentId: ConfigService.barReserveSpace ? "reserve" : "overlay"
                options: [
                    { id: "reserve", label: "Reserve Space" },
                    { id: "overlay", label: "Overlay" }
                ]
                onSelected: modeId => ConfigService.setBarReserveSpace(modeId === "reserve")
            }
        }

        SettingsRow {
            showDivider: true
            title: "Output Displays"
            description: ConfigService.barMonitors === "none"
                ? "Hidden on all displays (no outputs selected)."
                : (ConfigService.barMonitors === "all"
                    ? "Currently shown on all connected displays."
                    : "Restricted to selected outputs.")

            IconButton {
                text: "Manage in Displays"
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
