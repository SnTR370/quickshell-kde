import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import "../../services"
import "../../components"
import "SettingsNavigation.js" as SettingsNav
import "."

ColumnLayout {
    id: root

    property string activeSubpage: "appearance"
    property string highlightKey: ""
    property var livePreviewStatus: ({ tone: "muted", summary: "" })

    // DOCK-011: stack management session state (never persisted)
    property string newStackTitle: ""
    property string newStackPath: ""
    property string stackMessage: ""
    property string expandedStackId: ""
    property string stackQueryText: ""

    readonly property bool hasCustomDockOpacity: ConfigService.hasSurfaceOpacityOverride("dock")

    signal subpageSelected(string subId)
    signal navigateRequested(string pageId, string subpageId, string sectionKey)

    function toggleExpandedStack(id) {
        if (root.expandedStackId === id) {
            root.expandedStackId = "";
        } else {
            root.expandedStackId = id;
            root.stackQueryText = "";
        }
    }

    function addFolderStack() {
        const id = ConfigService.addDockStack("folder", root.newStackTitle, root.newStackPath);
        if (id) {
            root.stackMessage = I18n.tr("settings.dock.folderAdded");
            root.newStackTitle = "";
            root.newStackPath = "";
        } else {
            root.stackMessage = I18n.tr("settings.dock.folderInvalid");
        }
    }

    function addAppsStack() {
        const id = ConfigService.addDockStack("apps", root.newStackTitle, "");
        if (id) {
            root.stackMessage = I18n.tr("settings.dock.appsAdded");
            root.newStackTitle = "";
        } else {
            root.stackMessage = I18n.tr("settings.dock.appsInvalid");
        }
    }

    Layout.fillWidth: true
    spacing: 16

    // Subpage switcher (Appearance | Behavior | Window Previews | Stacks)
    SettingsSegmentedControl {
        fillWidth: true
        itemHeight: 32
        currentId: root.activeSubpage
        options: SettingsNav.DOCK_SUBPAGES
        onSelected: subId => root.subpageSelected(subId)
    }

    // =========================================================================
    // 6.1 DOCK — APPEARANCE
    // =========================================================================
    ColumnLayout {
        visible: root.activeSubpage === "appearance"
        Layout.fillWidth: true
        spacing: 18

        // Contextual live Dock preview
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 108
            radius: Theme.radiusMedium
            border.width: 1
            border.color: Theme.divider
            clip: true
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: Theme.alpha(Theme.accent, Theme.isDarkTheme ? 0.28 : 0.20) }
                GradientStop { position: 0.5; color: Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.24 : 0.16) }
                GradientStop { position: 1.0; color: Theme.alpha(Theme.success, Theme.isDarkTheme ? 0.22 : 0.16) }
            }

            Text {
                visible: !ConfigService.dockEnabled
                anchors.centerIn: parent
                text: I18n.tr("settings.dock.disabled")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall
            }

            Surface {
                visible: ConfigService.dockEnabled
                readonly property int previewIcon: Math.max(18, Math.min(44, Math.round(ConfigService.dockIconSize * 0.62)))
                readonly property int previewGap: ConfigService.dockFloating ? Math.min(14, Math.round(ConfigService.dockEdgeOffset * 0.7)) : 0
                anchors.bottom: ConfigService.dockEdge !== "top" ? parent.bottom : undefined
                anchors.top: ConfigService.dockEdge === "top" ? parent.top : undefined
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottomMargin: ConfigService.dockEdge !== "top" ? previewGap : 0
                anchors.topMargin: ConfigService.dockEdge === "top" ? previewGap : 0
                implicitWidth: dockPreviewIcons.implicitWidth + 18
                implicitHeight: previewIcon + 14
                elevation: ConfigService.dockFloating ? 2 : 0
                radius: ConfigService.dockFloating ? Theme.radiusMedium : 0
                borderVisible: ConfigService.dockFloating
                color: Theme.alpha(Theme.background, ConfigService.dockOpacity)
                border.color: Theme.glassBorder

                Row {
                    id: dockPreviewIcons
                    anchors.centerIn: parent
                    spacing: 6

                    Repeater {
                        model: [
                            { icon: "start-here-kde", accent: Theme.primary, running: false },
                            { icon: "system-file-manager", accent: Theme.accent, running: true },
                            { icon: "utilities-terminal", accent: Theme.foreground, running: true },
                            { icon: "preferences-system", accent: Theme.warning, running: false }
                        ]

                        Item {
                            id: previewIconSlot
                            required property var modelData
                            readonly property int sz: Math.max(18, Math.min(44, Math.round(ConfigService.dockIconSize * 0.62)))
                            width: sz
                            height: sz

                            Rectangle {
                                anchors.fill: parent
                                radius: Theme.radiusSmall
                                color: Theme.subtleFill
                                border.width: 1
                                border.color: Theme.divider

                                SvgIcon {
                                    anchors.centerIn: parent
                                    icon: previewIconSlot.modelData.icon
                                    size: Math.max(12, Math.round(previewIconSlot.sz * 0.56))
                                    color: previewIconSlot.modelData.accent
                                }
                            }

                            Rectangle {
                                visible: previewIconSlot.modelData.running
                                anchors.bottom: parent.bottom
                                anchors.horizontalCenter: parent.horizontalCenter
                                anchors.bottomMargin: -4
                                width: 8
                                height: 3
                                radius: 1.5
                                color: Theme.primary
                            }
                        }
                    }
                }
            }

            Text {
                anchors.top: parent.top
                anchors.right: parent.right
                anchors.margins: 8
                text: ConfigService.dockIconSize + " px • " + Math.round(ConfigService.dockOpacity * 100) + "% • " + ConfigService.dockEdge
                color: Theme.foreground
                font.family: Theme.fontFamilyMono
                font.pixelSize: Math.max(9, Theme.fontSizeCaption - 1)
                font.weight: Font.DemiBold
            }
        }

        SettingsSection {
            title: I18n.tr("settings.dock.general")
            sectionKey: "dock-general"
            activeHighlightKey: root.highlightKey

            SettingsRow {
                title: I18n.tr("settings.dock.enableTitle")
                description: I18n.tr("settings.dock.enableDesc")

                SettingsSwitch {
                    checked: ConfigService.dockEnabled
                    accessibleName: I18n.tr("settings.dock.enableTitle")
                    onToggled: ConfigService.setDockEnabled(!ConfigService.dockEnabled)
                }
            }
        }

        SettingsSection {
            title: I18n.tr("settings.dock.appearanceTitle")
            description: I18n.tr("settings.dock.appearanceDesc")
            sectionKey: "dock-appearance"
            activeHighlightKey: root.highlightKey
            actionText: I18n.tr("settings.dock.resetAppearance")
            actionIcon: "edit-undo"
            actionTooltip: I18n.tr("settings.dock.resetAppearanceTooltip")
            onActionClicked: ConfigService.resetDockAppearance()

            SettingsSliderRow {
                title: I18n.tr("settings.dock.iconSize")
                minimumValue: 28
                maximumValue: 72
                stepSize: 2
                value: ConfigService.dockIconSize
                valueText: ConfigService.dockIconSize + " px"
                onValueModified: val => ConfigService.setDockIconSize(Math.round(val))
            }

            SettingsSliderRow {
                showDivider: true
                title: I18n.tr("settings.dock.opacity")
                description: root.hasCustomDockOpacity
                    ? I18n.tr("common.customOverride")
                    : I18n.tr("common.followingGlobal")
                minimumValue: 0.20
                maximumValue: 1.00
                stepSize: 0.02
                value: ConfigService.dockOpacity
                valueText: Math.round(ConfigService.dockOpacity * 100) + "%"
                showResetAction: root.hasCustomDockOpacity
                resetActionText: I18n.tr("common.followGlobal")
                onValueModified: val => ConfigService.setDockOpacity(parseFloat(val.toFixed(2)))
                onResetRequested: ConfigService.clearSurfaceOpacityOverride("dock")
            }

            SettingsRow {
                showDivider: true
                title: I18n.tr("settings.dock.surfaceMode")
                description: ConfigService.dockFloating
                    ? I18n.tr("settings.dock.surfaceFloatingDesc")
                    : I18n.tr("settings.dock.surfaceAttachedDesc")

                SettingsSegmentedControl {
                    currentId: ConfigService.dockFloating ? "floating" : "attached"
                    options: [
                        { id: "floating", label: I18n.tr("common.floating") },
                        { id: "attached", label: I18n.tr("common.attached") }
                    ]
                    onSelected: optId => ConfigService.setDockFloating(optId === "floating")
                }
            }

            SettingsSliderRow {
                visible: ConfigService.dockFloating
                showDivider: true
                title: I18n.tr("settings.dock.edgeOffset")
                minimumValue: 0
                maximumValue: 32
                stepSize: 1
                value: ConfigService.dockEdgeOffset
                valueText: ConfigService.dockEdgeOffset + " px"
                onValueModified: val => ConfigService.setDockEdgeOffset(Math.round(val))
            }
        }

        SettingsSection {
            title: I18n.tr("settings.dock.placementTitle")
            sectionKey: "dock-placement"
            activeHighlightKey: root.highlightKey

            SettingsRow {
                title: I18n.tr("settings.dock.screenEdge")
                description: I18n.tr("settings.dock.screenEdgeDesc")

                SettingsSegmentedControl {
                    currentId: ConfigService.dockEdge
                    options: [
                        { id: "bottom", label: I18n.tr("common.bottom") },
                        { id: "top", label: I18n.tr("common.top") },
                        { id: "left", label: I18n.tr("common.left") },
                        { id: "right", label: I18n.tr("common.right") }
                    ]
                    onSelected: edgeId => ConfigService.setDockEdge(edgeId)
                }
            }

            SettingsRow {
                showDivider: true
                title: I18n.tr("settings.dock.reserveSpace")
                description: ConfigService.dockReserveSpace
                    ? I18n.tr("settings.dock.reserveSpaceOnDesc")
                    : I18n.tr("settings.dock.reserveSpaceOffDesc")

                SettingsSwitch {
                    checked: ConfigService.dockReserveSpace
                    accessibleName: I18n.tr("settings.dock.reserveSpace")
                    onToggled: ConfigService.setDockReserveSpace(!ConfigService.dockReserveSpace)
                }
            }

            SettingsRow {
                showDivider: true
                title: I18n.tr("settings.dock.displaysRow")
                description: I18n.tr("settings.dock.displaysRowDesc")

                IconButton {
                    text: I18n.tr("settings.dock.openDisplays")
                    icon: "video-display"
                    size: 28
                    radius: Theme.radiusSmall
                    backgroundColor: Theme.subtleFill
                    iconColor: Theme.foreground
                    onClicked: root.navigateRequested("displays", "", "display-profiles")
                }
            }
        }
    }

    // =========================================================================
    // 6.2 DOCK — BEHAVIOR
    // =========================================================================
    ColumnLayout {
        visible: root.activeSubpage === "behavior"
        Layout.fillWidth: true
        spacing: 18

        SettingsSection {
            title: I18n.tr("settings.dock.hidingTitle")
            description: I18n.tr("settings.dock.hidingDesc")
            sectionKey: "dock-hiding"
            activeHighlightKey: root.highlightKey

            SettingsRow {
                title: I18n.tr("settings.dock.autoHideTitle")
                description: I18n.tr("settings.dock.autoHideDesc")
                badgeText: (ConfigService.dockAutoHide && ConfigService.dockIntellihide) ? I18n.tr("settings.dock.overriddenByIntellihide") : ""
                badgeColor: Theme.accent

                SettingsSwitch {
                    checked: ConfigService.dockAutoHide
                    accessibleName: I18n.tr("settings.dock.autoHideTitle")
                    onToggled: ConfigService.setDockAutoHide(!ConfigService.dockAutoHide)
                }
            }

            SettingsRow {
                showDivider: true
                title: I18n.tr("settings.dock.intellihideTitle")
                description: I18n.tr("settings.dock.intellihideDesc")

                SettingsSwitch {
                    checked: ConfigService.dockIntellihide
                    accessibleName: I18n.tr("settings.dock.intellihideTitle")
                    onToggled: ConfigService.setDockIntellihide(!ConfigService.dockIntellihide)
                }
            }
        }

        SettingsSection {
            title: I18n.tr("settings.dock.magnificationTitle")
            sectionKey: "dock-magnification"
            activeHighlightKey: root.highlightKey

            SettingsRow {
                title: I18n.tr("settings.dock.magnifyTitle")
                description: I18n.tr("settings.dock.magnifyDesc")

                SettingsSwitch {
                    checked: ConfigService.dockMagnification
                    accessibleName: I18n.tr("settings.dock.magnifyTitle")
                    onToggled: ConfigService.setDockMagnification(!ConfigService.dockMagnification)
                }
            }

            SettingsSliderRow {
                visible: ConfigService.dockMagnification
                showDivider: true
                title: I18n.tr("settings.dock.magnifyStrength")
                minimumValue: 1.1
                maximumValue: 2.5
                stepSize: 0.05
                value: ConfigService.dockMagnifyMaxScale
                valueText: ConfigService.dockMagnifyMaxScale.toFixed(2) + "x"
                onValueModified: val => ConfigService.setDockMagnifyMaxScale(val)
            }

            SettingsSliderRow {
                visible: ConfigService.dockMagnification
                showDivider: true
                title: I18n.tr("settings.dock.magnifyRadius")
                minimumValue: 24
                maximumValue: 240
                stepSize: 2
                value: ConfigService.dockMagnifyRadius
                valueText: ConfigService.dockMagnifyRadius + " px"
                onValueModified: val => ConfigService.setDockMagnifyRadius(Math.round(val))
            }
        }

        SettingsSection {
            title: I18n.tr("settings.dock.shortcutsTitle")
            sectionKey: "dock-shortcuts"
            activeHighlightKey: root.highlightKey

            SettingsRow {
                title: I18n.tr("settings.dock.metaShortcutsTitle")
                description: ConfigService.dockMetaShortcuts
                    ? I18n.tr("settings.dock.metaShortcutsOnDesc")
                    : I18n.tr("settings.dock.metaShortcutsOffDesc")

                SettingsSwitch {
                    checked: ConfigService.dockMetaShortcuts
                    accessibleName: I18n.tr("settings.dock.metaShortcutsTitle")
                    onToggled: ConfigService.setDockMetaShortcuts(!ConfigService.dockMetaShortcuts)
                }
            }

            SettingsRow {
                showDivider: true
                title: I18n.tr("settings.dock.windowFilterTitle")
                description: I18n.tr("settings.dock.windowFilterDesc")

                SettingsSegmentedControl {
                    currentId: ConfigService.dockWindowFilter
                    options: [
                        { id: "all", label: I18n.tr("common.all") },
                        { id: "desktop", label: I18n.tr("settings.dock.filterDesktop") },
                        { id: "monitor", label: I18n.tr("settings.dock.filterMonitor") },
                        { id: "desktop-and-monitor", label: I18n.tr("common.both") }
                    ]
                    onSelected: mode => ConfigService.setDockWindowFilter(mode)
                }
            }
        }
    }

    // =========================================================================
    // 6.3 DOCK — WINDOW PREVIEWS
    // =========================================================================
    ColumnLayout {
        visible: root.activeSubpage === "previews"
        Layout.fillWidth: true
        spacing: 18

        SettingsSection {
            title: I18n.tr("settings.dock.previewsTitle")
            description: I18n.tr("settings.dock.previewsDesc")
            sectionKey: "dock-previews"
            activeHighlightKey: root.highlightKey
            actionText: (ConfigService.dockLivePreviews !== true || ConfigService.dockLivePreviewMaxStreams !== 6) ? I18n.tr("settings.dock.resetPreviews") : ""
            actionIcon: "edit-undo"
            onActionClicked: ConfigService.resetDockLivePreviewDefaults()

            SettingsRow {
                title: I18n.tr("settings.dock.enablePreviews")
                description: I18n.tr("settings.dock.enablePreviewsDesc")

                SettingsSwitch {
                    checked: ConfigService.dockLivePreviews
                    accessibleName: I18n.tr("settings.dock.enablePreviews")
                    onToggled: ConfigService.setDockLivePreviews(!ConfigService.dockLivePreviews)
                }
            }

            // Runtime capability status banner (from lazy zero-stream probe)
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: capRow.implicitHeight + 16
                radius: Theme.radiusSmall
                color: root.livePreviewStatus.tone === "warn"
                    ? Theme.alpha(Theme.warning, 0.14)
                    : (root.livePreviewStatus.tone === "ok" ? Theme.alpha(Theme.primary, 0.12) : Theme.alpha(Theme.background, Theme.isDarkTheme ? 0.30 : 0.45))
                border.width: 1
                border.color: root.livePreviewStatus.tone === "warn"
                    ? Theme.alpha(Theme.warning, 0.45)
                    : (root.livePreviewStatus.tone === "ok" ? Theme.alpha(Theme.primary, 0.35) : Theme.divider)

                RowLayout {
                    id: capRow
                    anchors.fill: parent
                    anchors.margins: 8
                    spacing: 8

                    SvgIcon {
                        icon: root.livePreviewStatus.tone === "warn" ? "dialog-warning" : "dialog-information"
                        size: 15
                        color: root.livePreviewStatus.tone === "warn"
                            ? Theme.warning
                            : (root.livePreviewStatus.tone === "ok" ? Theme.primary : Theme.foregroundMuted)
                    }

                    Text {
                        id: livePreviewCapabilityText
                        text: root.livePreviewStatus.summary
                        color: root.livePreviewStatus.tone === "warn" ? Theme.warning : Theme.foreground
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeCaption
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
            }

            SettingsSliderRow {
                visible: ConfigService.dockLivePreviews
                showDivider: true
                title: I18n.tr("settings.dock.maxStreams")
                description: ConfigService.dockLivePreviewMaxStreams > 8
                    ? I18n.tr("settings.dock.maxStreamsHighDesc")
                    : I18n.tr("settings.dock.maxStreamsNormalDesc")
                descriptionColor: ConfigService.dockLivePreviewMaxStreams > 8 ? Theme.warning : Theme.foregroundMuted
                minimumValue: 1
                maximumValue: 12
                stepSize: 1
                value: ConfigService.dockLivePreviewMaxStreams
                valueText: String(ConfigService.dockLivePreviewMaxStreams)
                onValueModified: val => ConfigService.setDockLivePreviewMaxStreams(Math.round(val))
            }

            Text {
                visible: !ConfigService.dockLivePreviews
                text: I18n.tr("settings.dock.previewsOffHint")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeCaption
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
    }

    // =========================================================================
    // 6.4 DOCK — STACKS
    // =========================================================================
    ColumnLayout {
        visible: root.activeSubpage === "stacks"
        Layout.fillWidth: true
        spacing: 18

        // Create new stacks
        SettingsSection {
            title: I18n.tr("settings.dock.createStackTitle")
            description: I18n.tr("settings.dock.createStackDesc")
            sectionKey: "dock-stacks"
            activeHighlightKey: root.highlightKey

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                TextField {
                    Layout.fillWidth: true
                    placeholderText: I18n.tr("settings.dock.stackTitlePlaceholder")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                    text: root.newStackTitle
                    onTextChanged: root.newStackTitle = text
                }

                TextField {
                    Layout.fillWidth: true
                    placeholderText: I18n.tr("settings.dock.stackPathPlaceholder")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                    text: root.newStackPath
                    onTextChanged: root.newStackPath = text
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                IconButton {
                    text: I18n.tr("settings.dock.addFolderStack")
                    size: 28
                    radius: Theme.radiusSmall
                    icon: "folder-new"
                    backgroundColor: Theme.subtleFill
                    iconColor: Theme.foreground
                    onClicked: root.addFolderStack()
                }

                IconButton {
                    text: I18n.tr("settings.dock.addAppStack")
                    size: 28
                    radius: Theme.radiusSmall
                    icon: "list-add"
                    backgroundColor: Theme.subtleFill
                    iconColor: Theme.foreground
                    onClicked: root.addAppsStack()
                }

                Item { Layout.fillWidth: true }
            }

            Text {
                visible: root.stackMessage.length > 0
                text: root.stackMessage
                color: Theme.primary
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeCaption
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }

        // Existing stacks list
        SettingsSection {
            title: I18n.tr("settings.dock.stacksTitle")
            description: I18n.tr("settings.dock.stacksDesc")

            Text {
                visible: (ConfigService.dockStacks || []).length === 0
                text: I18n.tr("settings.dock.noStacks")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall
            }

            Repeater {
                model: ConfigService.dockStacks

                Rectangle {
                    id: stackRow
                    required property var modelData
                    readonly property bool isFolderStack: modelData.type === "folder"
                    readonly property bool expanded: root.expandedStackId === modelData.id
                    Layout.fillWidth: true
                    implicitHeight: stackRowCol.implicitHeight + 18
                    radius: Theme.radiusSmall
                    color: Theme.alpha(Theme.background, Theme.isDarkTheme ? 0.30 : 0.48)
                    border.width: 1
                    border.color: stackRow.expanded ? Theme.alpha(Theme.primary, 0.45) : Theme.divider

                    ColumnLayout {
                        id: stackRowCol
                        anchors.fill: parent
                        anchors.margins: 9
                        spacing: 8

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8

                            SvgIcon {
                                icon: stackRow.modelData.icon || (stackRow.isFolderStack ? "folder" : "applications-all")
                                size: 18
                                color: Theme.primary
                            }

                            Text {
                                text: stackRow.modelData.title
                                color: Theme.foreground
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeSmall + 1
                                font.weight: Font.DemiBold
                                elide: Text.ElideRight
                            }

                            Badge {
                                text: stackRow.isFolderStack
                                    ? I18n.tr("settings.dock.stackFolderBadge")
                                    : I18n.tr("settings.dock.stackAppsBadge", {
                                        count: stackRow.modelData.appIds ? stackRow.modelData.appIds.length : 0
                                    })
                                badgeColor: stackRow.isFolderStack ? Theme.accent : Theme.primary
                            }

                            Text {
                                visible: stackRow.isFolderStack
                                text: stackRow.modelData.path || ""
                                color: Theme.foregroundMuted
                                font.family: Theme.fontFamilyMono
                                font.pixelSize: Theme.fontSizeCaption
                                elide: Text.ElideMiddle
                                Layout.fillWidth: true
                            }

                            Item { Layout.fillWidth: !stackRow.isFolderStack }

                            IconButton {
                                size: 26
                                radius: Theme.radiusSmall
                                icon: stackRow.expanded ? "arrow-up" : "arrow-down"
                                backgroundColor: Theme.subtleFill
                                iconColor: Theme.foreground
                                tooltip: stackRow.expanded ? I18n.tr("settings.dock.collapse") : I18n.tr("settings.dock.editStack")
                                onClicked: root.toggleExpandedStack(stackRow.modelData.id)
                            }

                            IconButton {
                                size: 26
                                radius: Theme.radiusSmall
                                icon: "edit-delete"
                                backgroundColor: Theme.subtleFill
                                iconColor: Theme.error
                                tooltip: I18n.tr("dock.removeStack")
                                onClicked: {
                                    if (ConfigService.removeDockStack(stackRow.modelData.id)) {
                                        root.stackMessage = I18n.tr("settings.dock.stackRemoved");
                                    }
                                }
                            }
                        }

                        // Expanded: app stack membership + search-add
                        ColumnLayout {
                            visible: stackRow.expanded && !stackRow.isFolderStack
                            Layout.fillWidth: true
                            spacing: 8

                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 1
                                color: Theme.divider
                            }

                            Flow {
                                visible: (stackRow.modelData.appIds || []).length > 0
                                Layout.fillWidth: true
                                spacing: 6

                                Repeater {
                                    model: stackRow.modelData.appIds || []

                                    Rectangle {
                                        id: memberChip
                                        required property var modelData
                                        readonly property var memberApp: ApplicationService.getAppById(modelData)
                                        implicitWidth: memberChipRow.implicitWidth + 12
                                        implicitHeight: 28
                                        radius: Theme.radiusSmall
                                        color: Theme.subtleFill
                                        border.width: 1
                                        border.color: Theme.divider

                                        RowLayout {
                                            id: memberChipRow
                                            anchors.centerIn: parent
                                            spacing: 6

                                            SvgIcon {
                                                icon: memberChip.memberApp ? memberChip.memberApp.icon : "application-x-executable"
                                                size: 14
                                            }

                                            Text {
                                                text: ApplicationService.cleanAppName(memberChip.memberApp ? memberChip.memberApp.name : memberChip.modelData)
                                                color: Theme.foreground
                                                font.family: Theme.fontFamily
                                                font.pixelSize: Theme.fontSizeCaption
                                            }

                                            IconButton {
                                                size: 18
                                                radius: 9
                                                icon: "window-close"
                                                iconSize: 10
                                                iconColor: Theme.error
                                                tooltip: I18n.tr("settings.dock.removeFromStack")
                                                onClicked: ConfigService.removeAppFromDockStack(stackRow.modelData.id, memberChip.modelData)
                                            }
                                        }
                                    }
                                }
                            }

                            Text {
                                visible: !(stackRow.modelData.appIds && stackRow.modelData.appIds.length > 0)
                                text: I18n.tr("settings.dock.stackEmptyApps")
                                color: Theme.foregroundMuted
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeCaption
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }

                            TextField {
                                Layout.fillWidth: true
                                placeholderText: I18n.tr("settings.dock.searchAppsToAdd")
                                color: Theme.foreground
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeSmall
                                text: root.stackQueryText
                                onTextChanged: root.stackQueryText = text
                            }

                            Flow {
                                visible: root.stackQueryText.trim().length > 1
                                Layout.fillWidth: true
                                spacing: 6

                                Repeater {
                                    model: root.stackQueryText.trim().length > 1
                                        ? ApplicationService.search(root.stackQueryText, "all").slice(0, 6)
                                        : []

                                    Rectangle {
                                        id: resultChip
                                        required property var modelData
                                        readonly property bool alreadyMember: (stackRow.modelData.appIds || []).indexOf(modelData.id) !== -1
                                        implicitWidth: chipRow.implicitWidth + 16
                                        implicitHeight: 28
                                        radius: Theme.radiusSmall
                                        color: resultChip.alreadyMember
                                            ? Theme.alpha(Theme.primary, 0.16)
                                            : (chipMouse.containsMouse ? Theme.hoverFill : Theme.subtleFill)
                                        border.width: 1
                                        border.color: resultChip.alreadyMember ? Theme.alpha(Theme.primary, 0.45) : Theme.divider

                                        RowLayout {
                                            id: chipRow
                                            anchors.centerIn: parent
                                            spacing: 6

                                            SvgIcon {
                                                icon: resultChip.modelData.icon || "application-x-executable"
                                                size: 14
                                            }

                                            Text {
                                                text: resultChip.alreadyMember
                                                    ? "✓ " + resultChip.modelData.name
                                                    : "+ " + resultChip.modelData.name
                                                color: Theme.foreground
                                                font.family: Theme.fontFamily
                                                font.pixelSize: Theme.fontSizeCaption
                                            }
                                        }

                                        MouseArea {
                                            id: chipMouse
                                            anchors.fill: parent
                                            hoverEnabled: true
                                            cursorShape: Qt.PointingHandCursor
                                            onClicked: {
                                                if (!resultChip.alreadyMember) {
                                                    ConfigService.addAppToDockStack(stackRow.modelData.id, resultChip.modelData.id);
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        // Expanded: folder stack path editor
                        ColumnLayout {
                            visible: stackRow.expanded && stackRow.isFolderStack
                            Layout.fillWidth: true
                            spacing: 6

                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 1
                                color: Theme.divider
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8

                                TextField {
                                    id: folderPathField
                                    Layout.fillWidth: true
                                    placeholderText: I18n.tr("settings.dock.folderPathExample")
                                    color: Theme.foreground
                                    font.family: Theme.fontFamily
                                    font.pixelSize: Theme.fontSizeSmall
                                    text: stackRow.modelData.path || ""
                                }

                                IconButton {
                                    size: 28
                                    radius: Theme.radiusSmall
                                    text: I18n.tr("settings.dock.savePath")
                                    icon: "document-save"
                                    backgroundColor: Theme.subtleFill
                                    iconColor: Theme.foreground
                                    onClicked: {
                                        if (ConfigService.setDockStackPath(stackRow.modelData.id, folderPathField.text)) {
                                            root.stackMessage = I18n.tr("settings.dock.folderPathUpdated");
                                        } else {
                                            root.stackMessage = I18n.tr("settings.dock.folderPathInvalid");
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
