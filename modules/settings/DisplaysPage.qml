import QtQuick
import QtQuick.Layouts
import Quickshell
import "../../services"
import "../../components"
import "../../services/core/ScreenGuard.js" as ScreenGuard
import "."
import "SettingsNavigation.js" as SettingsNav

ColumnLayout {
    id: root

    property string highlightKey: ""
    // Session-only expanded output editor state (never persisted)
    property string expandedProfileScreen: ""
    signal closeRequested()

    readonly property var connectedScreenNames: {
        const screens = ScreenGuard.validScreens(Quickshell.screens);
        const names = [];
        for (let i = 0; i < screens.length; i++) {
            const n = ScreenGuard.safeScreenName(screens[i], screens);
            if (n.length > 0) names.push(n);
        }
        return names;
    }

    readonly property var barSelectionSummary: SettingsNav.summarizeMonitorSelection(
        ConfigService.barMonitors, root.connectedScreenNames
    )

    readonly property var dockSelectionSummary: SettingsNav.summarizeMonitorSelection(
        ConfigService.dockMonitors, root.connectedScreenNames
    )

    readonly property int disconnectedProfileCount: {
        const profiles = ConfigService.dockMonitorProfiles || {};
        const screens = ScreenGuard.validScreens(Quickshell.screens);
        const connected = {};
        for (let i = 0; i < screens.length; i++) {
            const n = ScreenGuard.safeScreenName(screens[i], screens);
            if (n.length > 0) connected[n] = true;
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

    function formatScreenMeta(scr) {
        if (!ScreenGuard.isLiveScreen(scr, Quickshell.screens)) return "";
        const parts = [];
        try {
            if (scr.model) parts.push(String(scr.model));
        } catch (e) {}
        const rect = ScreenGuard.safeScreenRect(scr, Quickshell.screens);
        if (rect) parts.push(Math.round(rect.width) + "×" + Math.round(rect.height));
        return parts.join(" · ");
    }

    function edgeLabel(edge) {
        if (edge === "top") return I18n.tr("common.top");
        if (edge === "bottom") return I18n.tr("common.bottom");
        if (edge === "left") return I18n.tr("common.left");
        if (edge === "right") return I18n.tr("common.right");
        return String(edge || "");
    }

    Layout.fillWidth: true
    spacing: 18

    // 1. Bar & Dock Output Display Assignment
    SettingsSection {
        title: I18n.tr("settings.displays.assignmentTitle")
        description: I18n.tr("settings.displays.assignmentDesc")
        sectionKey: "display-outputs"
        activeHighlightKey: root.highlightKey
        actionText: I18n.tr("settings.displays.kdeDisplaySettings")
        actionIcon: "preferences-desktop-display"
        actionTooltip: I18n.tr("settings.displays.kdeDisplaySettingsTooltip")
        onActionClicked: {
            KWinService.openKdeSettings("kcm_kscreen");
            root.closeRequested();
        }

        // Top Bar Output Displays
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 8

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                Text {
                    text: I18n.tr("settings.displays.barOutputs")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall + 1
                    font.weight: Font.DemiBold
                }

                Badge {
                    text: root.barSelectionSummary.totalCount > 0
                        ? (root.barSelectionSummary.allSelected
                            ? I18n.tr("settings.displays.allDisplaysCount", { included: root.barSelectionSummary.includedCount, total: root.barSelectionSummary.totalCount })
                            : (root.barSelectionSummary.includedCount === 0
                                ? I18n.tr("settings.displays.noneSelectedCount", { total: root.barSelectionSummary.totalCount })
                                : I18n.tr("settings.displays.someSelectedCount", { included: root.barSelectionSummary.includedCount, total: root.barSelectionSummary.totalCount })))
                        : (root.barSelectionSummary.isNoneToken ? I18n.tr("settings.displays.noneSelected") : I18n.tr("settings.displays.allDisplays"))
                    badgeColor: root.barSelectionSummary.allSelected
                        ? Theme.primary
                        : (root.barSelectionSummary.noneSelected ? Theme.foregroundMuted : Theme.accent)
                }

                Item { Layout.fillWidth: true }

                Rectangle {
                    id: barAllBtn
                    implicitWidth: barAllLabel.implicitWidth + 24
                    implicitHeight: 28
                    radius: Theme.radiusSmall
                    color: root.barSelectionSummary.allSelected
                        ? Theme.primary
                        : (bAllMouse.pressed ? Theme.pressFill : (bAllMouse.containsMouse ? Theme.hoverFill : Theme.subtleFill))
                    border.width: 1
                    border.color: (root.barSelectionSummary.allSelected || barAllBtn.activeFocus) ? Theme.primary : Theme.divider

                    activeFocusOnTab: true
                    Accessible.role: Accessible.Button
                    Accessible.name: I18n.tr("settings.displays.barOutputs") + " - " + I18n.tr("settings.displays.allDisplays")
                    Accessible.checked: root.barSelectionSummary.allSelected
                    Accessible.focusable: true
                    Accessible.focused: barAllBtn.activeFocus
                    Accessible.onPressAction: ConfigService.setBarMonitors("all")

                    Keys.onPressed: event => {
                        if (event.key === Qt.Key_Space || event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                            event.accepted = true;
                            ConfigService.setBarMonitors("all");
                        }
                    }

                    Text {
                        id: barAllLabel
                        anchors.centerIn: parent
                        text: I18n.tr("settings.displays.allDisplays")
                        color: root.barSelectionSummary.allSelected ? Theme.contrastColor(Theme.primary) : Theme.foreground
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeSmall
                        font.weight: root.barSelectionSummary.allSelected ? Font.DemiBold : Font.Medium
                    }

                    MouseArea {
                        id: bAllMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: ConfigService.setBarMonitors("all")
                    }
                }
            }

            Text {
                visible: root.connectedScreenNames.length === 0
                text: I18n.tr("settings.displays.noConnected")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeCaption
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 6

                Repeater {
                    model: Quickshell.screens

                    Rectangle {
                        id: barMonitorRow
                        required property var modelData
                        readonly property string screenName: ScreenGuard.safeScreenName(modelData, Quickshell.screens)
                        readonly property string screenMeta: root.formatScreenMeta(modelData)
                        readonly property bool isIncluded: ConfigService.isScreenAllowed(modelData, ConfigService.barMonitors)

                        Layout.fillWidth: true
                        implicitHeight: Math.max(48, barRowLayout.implicitHeight + 16)
                        radius: Theme.radiusSmall
                        color: barMonitorRow.isIncluded
                            ? (barRowMouse.pressed
                                ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.24 : 0.18)
                                : (barRowMouse.containsMouse
                                    ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.19 : 0.14)
                                    : Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.13 : 0.09)))
                            : (barRowMouse.pressed
                                ? Theme.pressFill
                                : (barRowMouse.containsMouse
                                    ? Theme.hoverFill
                                    : Theme.subtleFill))
                        border.width: barMonitorRow.activeFocus ? 2 : 1
                        border.color: barMonitorRow.activeFocus
                            ? Theme.primary
                            : (barMonitorRow.isIncluded ? Theme.alpha(Theme.primary, 0.52) : Theme.divider)

                        Behavior on color {
                            enabled: !Theme.reducedMotion
                            ColorAnimation { duration: Theme.animDurationFast }
                        }

                        activeFocusOnTab: true
                        Accessible.role: Accessible.CheckBox
                        Accessible.name: I18n.tr("settings.displays.barOutputs") + " " + barMonitorRow.screenName
                        Accessible.checked: barMonitorRow.isIncluded
                        Accessible.focusable: true
                        Accessible.focused: barMonitorRow.activeFocus
                        Accessible.onPressAction: ConfigService.toggleBarMonitor(barMonitorRow.screenName)

                        Keys.onPressed: event => {
                            if (event.key === Qt.Key_Space || event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                                event.accepted = true;
                                ConfigService.toggleBarMonitor(barMonitorRow.screenName);
                            }
                        }

                        RowLayout {
                            id: barRowLayout
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            spacing: 10

                            Rectangle {
                                implicitWidth: 28
                                implicitHeight: 28
                                radius: Theme.radiusSmall
                                color: barMonitorRow.isIncluded
                                    ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.22 : 0.14)
                                    : Theme.subtleFill

                                SvgIcon {
                                    anchors.centerIn: parent
                                    icon: "video-display"
                                    size: 15
                                    color: barMonitorRow.isIncluded ? Theme.primary : Theme.foregroundMuted
                                }
                            }

                            ColumnLayout {
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                spacing: 2

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 8

                                    Text {
                                        text: barMonitorRow.screenName
                                        color: Theme.foreground
                                        font.family: Theme.fontFamily
                                        font.pixelSize: Theme.fontSizeSmall + 1
                                        font.weight: Font.DemiBold
                                    }

                                    Text {
                                        visible: barMonitorRow.screenMeta.length > 0
                                        text: barMonitorRow.screenMeta
                                        color: Theme.foregroundMuted
                                        font.family: Theme.fontFamily
                                        font.pixelSize: Theme.fontSizeCaption
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                    }
                                }

                                Text {
                                    text: barMonitorRow.isIncluded
                                        ? I18n.tr("settings.displays.barIncluded")
                                        : I18n.tr("settings.displays.barExcluded")
                                    color: Theme.foregroundMuted
                                    font.family: Theme.fontFamily
                                    font.pixelSize: Theme.fontSizeCaption
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                }
                            }

                            // Pure visual toggle pill; full-row MouseArea handles clicks cleanly
                            Rectangle {
                                implicitWidth: 40
                                implicitHeight: 22
                                radius: 11
                                color: barMonitorRow.isIncluded
                                    ? Theme.primary
                                    : Theme.alpha(Theme.foreground, Theme.isDarkTheme ? 0.14 : 0.16)
                                border.width: 1
                                border.color: barMonitorRow.isIncluded
                                    ? Theme.alpha(Theme.contrastColor(Theme.primary), 0.22)
                                    : Theme.glassBorder

                                Rectangle {
                                    width: 16
                                    height: 16
                                    radius: 8
                                    y: 3
                                    x: barMonitorRow.isIncluded ? (parent.width - width - 3) : 3
                                    color: barMonitorRow.isIncluded ? Theme.contrastColor(Theme.primary) : Theme.foreground

                                    Behavior on x {
                                        enabled: !Theme.reducedMotion
                                        NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing }
                                    }
                                }
                            }
                        }

                        MouseArea {
                            id: barRowMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: ConfigService.toggleBarMonitor(barMonitorRow.screenName)
                        }
                    }
                }
            }

            Text {
                visible: root.barSelectionSummary.noneSelected
                text: I18n.tr("settings.displays.barNoneNote")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeCaption
                wrapMode: Text.Wrap
                Layout.fillWidth: true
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

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                Text {
                    text: I18n.tr("settings.displays.dockOutputs")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall + 1
                    font.weight: Font.DemiBold
                }

                Badge {
                    text: root.dockSelectionSummary.totalCount > 0
                        ? (root.dockSelectionSummary.allSelected
                            ? I18n.tr("settings.displays.allDisplaysCount", { included: root.dockSelectionSummary.includedCount, total: root.dockSelectionSummary.totalCount })
                            : I18n.tr("settings.displays.someSelectedCount", { included: root.dockSelectionSummary.includedCount, total: root.dockSelectionSummary.totalCount }))
                        : I18n.tr("settings.displays.allDisplays")
                    badgeColor: root.dockSelectionSummary.allSelected ? Theme.primary : Theme.accent
                }

                Item { Layout.fillWidth: true }

                Rectangle {
                    id: dockAllBtn
                    implicitWidth: dockAllLabel.implicitWidth + 24
                    implicitHeight: 28
                    radius: Theme.radiusSmall
                    color: root.dockSelectionSummary.allSelected
                        ? Theme.primary
                        : (dAllMouse.pressed ? Theme.pressFill : (dAllMouse.containsMouse ? Theme.hoverFill : Theme.subtleFill))
                    border.width: 1
                    border.color: (root.dockSelectionSummary.allSelected || dockAllBtn.activeFocus) ? Theme.primary : Theme.divider

                    activeFocusOnTab: true
                    Accessible.role: Accessible.Button
                    Accessible.name: I18n.tr("settings.displays.dockOutputs") + " - " + I18n.tr("settings.displays.allDisplays")
                    Accessible.checked: root.dockSelectionSummary.allSelected
                    Accessible.focusable: true
                    Accessible.focused: dockAllBtn.activeFocus
                    Accessible.onPressAction: ConfigService.setDockMonitors("all")

                    Keys.onPressed: event => {
                        if (event.key === Qt.Key_Space || event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                            event.accepted = true;
                            ConfigService.setDockMonitors("all");
                        }
                    }

                    Text {
                        id: dockAllLabel
                        anchors.centerIn: parent
                        text: I18n.tr("settings.displays.allDisplays")
                        color: root.dockSelectionSummary.allSelected ? Theme.contrastColor(Theme.primary) : Theme.foreground
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeSmall
                        font.weight: root.dockSelectionSummary.allSelected ? Font.DemiBold : Font.Medium
                    }

                    MouseArea {
                        id: dAllMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: ConfigService.setDockMonitors("all")
                    }
                }
            }

            Text {
                visible: root.connectedScreenNames.length === 0
                text: I18n.tr("settings.displays.noConnected")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeCaption
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 6

                Repeater {
                    model: Quickshell.screens

                    Rectangle {
                        id: dockMonitorRow
                        required property var modelData
                        readonly property string screenName: ScreenGuard.safeScreenName(modelData, Quickshell.screens)
                        readonly property string screenMeta: root.formatScreenMeta(modelData)
                        readonly property bool isIncluded: ConfigService.isScreenAllowed(modelData, ConfigService.dockMonitors)
                        readonly property bool isLastActive: isIncluded && root.dockSelectionSummary.includedCount <= 1

                        Layout.fillWidth: true
                        implicitHeight: Math.max(48, dockRowLayout.implicitHeight + 16)
                        radius: Theme.radiusSmall
                        color: dockMonitorRow.isIncluded
                            ? (dockRowMouse.pressed && !dockMonitorRow.isLastActive
                                ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.24 : 0.18)
                                : (dockRowMouse.containsMouse && !dockMonitorRow.isLastActive
                                    ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.19 : 0.14)
                                    : Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.13 : 0.09)))
                            : (dockRowMouse.pressed
                                ? Theme.pressFill
                                : (dockRowMouse.containsMouse
                                    ? Theme.hoverFill
                                    : Theme.subtleFill))
                        border.width: dockMonitorRow.activeFocus ? 2 : 1
                        border.color: dockMonitorRow.activeFocus
                            ? Theme.primary
                            : (dockMonitorRow.isIncluded ? Theme.alpha(Theme.primary, 0.52) : Theme.divider)

                        Behavior on color {
                            enabled: !Theme.reducedMotion
                            ColorAnimation { duration: Theme.animDurationFast }
                        }

                        activeFocusOnTab: true
                        Accessible.role: Accessible.CheckBox
                        Accessible.name: I18n.tr("settings.displays.dockOutputs") + " " + dockMonitorRow.screenName
                        Accessible.checked: dockMonitorRow.isIncluded
                        Accessible.focusable: true
                        Accessible.focused: dockMonitorRow.activeFocus
                        Accessible.onPressAction: {
                            if (!dockMonitorRow.isLastActive) {
                                ConfigService.toggleDockMonitor(dockMonitorRow.screenName);
                            }
                        }

                        Keys.onPressed: event => {
                            if (event.key === Qt.Key_Space || event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                                event.accepted = true;
                                if (!dockMonitorRow.isLastActive) {
                                    ConfigService.toggleDockMonitor(dockMonitorRow.screenName);
                                }
                            }
                        }

                        RowLayout {
                            id: dockRowLayout
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            spacing: 10

                            Rectangle {
                                implicitWidth: 28
                                implicitHeight: 28
                                radius: Theme.radiusSmall
                                color: dockMonitorRow.isIncluded
                                    ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.22 : 0.14)
                                    : Theme.subtleFill

                                SvgIcon {
                                    anchors.centerIn: parent
                                    icon: "video-display"
                                    size: 15
                                    color: dockMonitorRow.isIncluded ? Theme.primary : Theme.foregroundMuted
                                }
                            }

                            ColumnLayout {
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                spacing: 2

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 8

                                    Text {
                                        text: dockMonitorRow.screenName
                                        color: Theme.foreground
                                        font.family: Theme.fontFamily
                                        font.pixelSize: Theme.fontSizeSmall + 1
                                        font.weight: Font.DemiBold
                                    }

                                    Text {
                                        visible: dockMonitorRow.screenMeta.length > 0
                                        text: dockMonitorRow.screenMeta
                                        color: Theme.foregroundMuted
                                        font.family: Theme.fontFamily
                                        font.pixelSize: Theme.fontSizeCaption
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                    }
                                }

                                Text {
                                    text: dockMonitorRow.isLastActive
                                        ? I18n.tr("settings.displays.dockLastActive")
                                        : (dockMonitorRow.isIncluded
                                            ? I18n.tr("settings.displays.dockIncluded")
                                            : I18n.tr("settings.displays.dockExcluded"))
                                    color: Theme.foregroundMuted
                                    font.family: Theme.fontFamily
                                    font.pixelSize: Theme.fontSizeCaption
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                }
                            }

                            Badge {
                                visible: dockMonitorRow.isLastActive
                                text: I18n.tr("settings.displays.lastActiveBadge")
                                badgeColor: Theme.primary
                            }

                            // Pure visual toggle pill; full-row MouseArea handles clicks cleanly
                            Rectangle {
                                implicitWidth: 40
                                implicitHeight: 22
                                radius: 11
                                opacity: dockMonitorRow.isLastActive ? 0.65 : 1.0
                                color: dockMonitorRow.isIncluded
                                    ? Theme.primary
                                    : Theme.alpha(Theme.foreground, Theme.isDarkTheme ? 0.14 : 0.16)
                                border.width: 1
                                border.color: dockMonitorRow.isIncluded
                                    ? Theme.alpha(Theme.contrastColor(Theme.primary), 0.22)
                                    : Theme.glassBorder

                                Rectangle {
                                    width: 16
                                    height: 16
                                    radius: 8
                                    y: 3
                                    x: dockMonitorRow.isIncluded ? (parent.width - width - 3) : 3
                                    color: dockMonitorRow.isIncluded ? Theme.contrastColor(Theme.primary) : Theme.foreground

                                    Behavior on x {
                                        enabled: !Theme.reducedMotion
                                        NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing }
                                    }
                                }
                            }
                        }

                        MouseArea {
                            id: dockRowMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: dockMonitorRow.isLastActive ? Qt.ForbiddenCursor : Qt.PointingHandCursor
                            onClicked: {
                                if (!dockMonitorRow.isLastActive) {
                                    ConfigService.toggleDockMonitor(dockMonitorRow.screenName);
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // 2. Per-Monitor Dock Profiles (DOCK-012)
    SettingsSection {
        title: I18n.tr("settings.displays.profilesTitle")
        description: I18n.tr("settings.displays.profilesDesc")
        sectionKey: "display-profiles"
        activeHighlightKey: root.highlightKey

        Text {
            visible: root.disconnectedProfileCount > 0
            text: I18n.tr("settings.displays.disconnectedProfiles", { count: root.disconnectedProfileCount })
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
                readonly property string screenName: ScreenGuard.safeScreenName(modelData, Quickshell.screens)
                readonly property var overrides: ConfigService.getDockMonitorProfile(profRow.screenName)
                readonly property var eff: ConfigService.effectiveDockProfile(profRow.screenName)
                readonly property bool hasOverride: overrides !== null
                readonly property bool expanded: root.expandedProfileScreen === profRow.screenName

                Layout.fillWidth: true
                implicitHeight: profRowCol.implicitHeight + 20
                radius: Theme.radiusSmall
                color: Theme.panelFill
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
                                    text: profRow.hasOverride ? I18n.tr("common.customOverride") : I18n.tr("common.inherited")
                                    badgeColor: profRow.hasOverride ? Theme.primary : Theme.foregroundMuted
                                }
                            }

                            Text {
                                text: profRow.hasOverride
                                    ? I18n.tr("settings.displays.overriddenKeys", { keys: Object.keys(profRow.overrides).join(", ") })
                                    : I18n.tr("settings.displays.inheritingDefaults", { edge: root.edgeLabel(profRow.eff.edge), size: profRow.eff.iconSize })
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
                            tooltip: profRow.expanded ? I18n.tr("settings.displays.collapseOverrides") : I18n.tr("settings.displays.customizeOverrides")
                            onClicked: root.toggleExpandedProfileScreen(profRow.screenName)
                        }

                        IconButton {
                            visible: profRow.hasOverride
                            text: I18n.tr("common.resetAll")
                            icon: "edit-undo"
                            iconSize: 12
                            size: 26
                            radius: Theme.radiusSmall
                            backgroundColor: Theme.subtleFill
                            iconColor: Theme.error
                            tooltip: I18n.tr("settings.displays.resetMonitorTooltip")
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
                            title: I18n.tr("settings.displays.edgePlacement")
                            description: I18n.tr("settings.displays.effective", { value: root.edgeLabel(profRow.eff.edge) })
                            badgeText: (profRow.overrides && profRow.overrides.edge !== undefined) ? I18n.tr("common.override") : I18n.tr("common.inherited")
                            badgeColor: (profRow.overrides && profRow.overrides.edge !== undefined) ? Theme.primary : Theme.foregroundMuted

                            SettingsSegmentedControl {
                                currentId: (profRow.overrides && profRow.overrides.edge !== undefined) ? profRow.overrides.edge : ""
                                options: [
                                    { id: "", label: I18n.tr("common.default") },
                                    { id: "bottom", label: I18n.tr("common.bottom") },
                                    { id: "top", label: I18n.tr("common.top") },
                                    { id: "left", label: I18n.tr("common.left") },
                                    { id: "right", label: I18n.tr("common.right") }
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
                            title: I18n.tr("settings.displays.floatingMode")
                            description: I18n.tr("settings.displays.effective", {
                                value: profRow.eff.floating ? I18n.tr("common.floating") : I18n.tr("common.attached")
                            })
                            badgeText: (profRow.overrides && profRow.overrides.floating !== undefined) ? I18n.tr("common.override") : I18n.tr("common.inherited")
                            badgeColor: (profRow.overrides && profRow.overrides.floating !== undefined) ? Theme.primary : Theme.foregroundMuted

                            SettingsSwitch {
                                checked: profRow.eff.floating
                                accessibleName: profRow.screenName + " " + I18n.tr("settings.displays.floatingMode")
                                onToggled: ConfigService.setDockMonitorProfileKey(profRow.screenName, "floating", !profRow.eff.floating)
                            }

                            IconButton {
                                visible: profRow.overrides && profRow.overrides.floating !== undefined
                                text: I18n.tr("common.default")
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
                            title: I18n.tr("settings.displays.iconSize")
                            description: (profRow.overrides && profRow.overrides.iconSize !== undefined)
                                ? I18n.tr("settings.displays.overrideActive")
                                : I18n.tr("settings.displays.inheritedFromGlobal")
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
                            title: I18n.tr("settings.dock.edgeOffset")
                            description: (profRow.overrides && profRow.overrides.edgeOffset !== undefined)
                                ? I18n.tr("settings.displays.overrideActive")
                                : I18n.tr("settings.displays.inheritedFromGlobal")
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
                            title: I18n.tr("settings.dock.autoHideTitle")
                            description: I18n.tr("settings.displays.effective", {
                                value: profRow.eff.autoHide ? I18n.tr("common.on") : I18n.tr("common.off")
                            })
                            badgeText: (profRow.overrides && profRow.overrides.autoHide !== undefined) ? I18n.tr("common.override") : I18n.tr("common.inherited")
                            badgeColor: (profRow.overrides && profRow.overrides.autoHide !== undefined) ? Theme.primary : Theme.foregroundMuted

                            SettingsSwitch {
                                checked: profRow.eff.autoHide
                                accessibleName: profRow.screenName + " " + I18n.tr("settings.dock.autoHideTitle")
                                onToggled: ConfigService.setDockMonitorProfileKey(profRow.screenName, "autoHide", !profRow.eff.autoHide)
                            }

                            IconButton {
                                visible: profRow.overrides && profRow.overrides.autoHide !== undefined
                                text: I18n.tr("common.default")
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
                            title: I18n.tr("settings.dock.intellihideTitle")
                            description: I18n.tr("settings.displays.effective", {
                                value: profRow.eff.intellihide ? I18n.tr("common.on") : I18n.tr("common.off")
                            })
                            badgeText: (profRow.overrides && profRow.overrides.intellihide !== undefined) ? I18n.tr("common.override") : I18n.tr("common.inherited")
                            badgeColor: (profRow.overrides && profRow.overrides.intellihide !== undefined) ? Theme.primary : Theme.foregroundMuted

                            SettingsSwitch {
                                checked: profRow.eff.intellihide
                                accessibleName: profRow.screenName + " " + I18n.tr("settings.dock.intellihideTitle")
                                onToggled: ConfigService.setDockMonitorProfileKey(profRow.screenName, "intellihide", !profRow.eff.intellihide)
                            }

                            IconButton {
                                visible: profRow.overrides && profRow.overrides.intellihide !== undefined
                                text: I18n.tr("common.default")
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
            text: I18n.tr("settings.displays.noDisplays")
            color: Theme.foregroundMuted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeSmall
        }
    }
}
