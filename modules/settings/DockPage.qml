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
            root.stackMessage = "Folder stack added.";
            root.newStackTitle = "";
            root.newStackPath = "";
        } else {
            root.stackMessage = "Folder stack needs a title and an absolute folder path.";
        }
    }

    function addAppsStack() {
        const id = ConfigService.addDockStack("apps", root.newStackTitle, "");
        if (id) {
            root.stackMessage = "App stack added — drag applications onto it, or expand it below to add some.";
            root.newStackTitle = "";
        } else {
            root.stackMessage = "App stack needs a title.";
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
                text: "Dock Disabled"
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
            title: "General"
            sectionKey: "dock-general"
            activeHighlightKey: root.highlightKey

            SettingsRow {
                title: "Enable Dock"
                description: "Show the application launcher and taskbar dock."

                SettingsSwitch {
                    checked: ConfigService.dockEnabled
                    accessibleName: "Enable Dock"
                    onToggled: ConfigService.setDockEnabled(!ConfigService.dockEnabled)
                }
            }
        }

        SettingsSection {
            title: "Appearance"
            description: "Opacity modulates dock background glass material only — app icons and indicators stay at full contrast."
            sectionKey: "dock-appearance"
            activeHighlightKey: root.highlightKey
            actionText: "Reset Dock Appearance"
            actionIcon: "edit-undo"
            actionTooltip: "Reset Dock icon size, opacity, and edge offset to defaults"
            onActionClicked: ConfigService.resetDockAppearance()

            SettingsSliderRow {
                title: "Dock Icon Size"
                minimumValue: 28
                maximumValue: 72
                stepSize: 2
                value: ConfigService.dockIconSize
                valueText: ConfigService.dockIconSize + " px"
                onValueModified: val => ConfigService.setDockIconSize(Math.round(val))
            }

            SettingsSliderRow {
                showDivider: true
                title: "Dock Opacity"
                minimumValue: 0.20
                maximumValue: 1.00
                stepSize: 0.02
                value: ConfigService.dockOpacity
                valueText: Math.round(ConfigService.dockOpacity * 100) + "%"
                onValueModified: val => ConfigService.setDockOpacity(parseFloat(val.toFixed(2)))
            }

            SettingsRow {
                showDivider: true
                title: "Surface Mode"
                description: ConfigService.dockFloating
                    ? "Floating glass island offset from the monitor edge."
                    : "Flush attached dock resting on the screen edge."

                SettingsSegmentedControl {
                    currentId: ConfigService.dockFloating ? "floating" : "attached"
                    options: [
                        { id: "floating", label: "Floating" },
                        { id: "attached", label: "Attached" }
                    ]
                    onSelected: optId => ConfigService.setDockFloating(optId === "floating")
                }
            }

            SettingsSliderRow {
                visible: ConfigService.dockFloating
                showDivider: true
                title: "Floating Edge Offset"
                minimumValue: 0
                maximumValue: 32
                stepSize: 1
                value: ConfigService.dockEdgeOffset
                valueText: ConfigService.dockEdgeOffset + " px"
                onValueModified: val => ConfigService.setDockEdgeOffset(Math.round(val))
            }
        }

        SettingsSection {
            title: "Placement"
            sectionKey: "dock-placement"
            activeHighlightKey: root.highlightKey

            SettingsRow {
                title: "Screen Edge"
                description: "Global default screen edge (can be overridden per display)."

                SettingsSegmentedControl {
                    currentId: ConfigService.dockEdge
                    options: [
                        { id: "bottom", label: "Bottom" },
                        { id: "top", label: "Top" },
                        { id: "left", label: "Left" },
                        { id: "right", label: "Right" }
                    ]
                    onSelected: edgeId => ConfigService.setDockEdge(edgeId)
                }
            }

            SettingsRow {
                showDivider: true
                title: "Reserve Screen Space (Struts)"
                description: ConfigService.dockReserveSpace
                    ? "Maximized windows tile clear of the dock (ignored while auto-hide or intellihide is active)."
                    : "Overlay mode: windows may extend behind the dock."

                SettingsSwitch {
                    checked: ConfigService.dockReserveSpace
                    accessibleName: "Reserve Screen Space"
                    onToggled: ConfigService.setDockReserveSpace(!ConfigService.dockReserveSpace)
                }
            }

            SettingsRow {
                showDivider: true
                title: "Displays & Per-Monitor Overrides"
                description: "Configure which outputs show the dock or customize layout per monitor."

                IconButton {
                    text: "Open Displays"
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
            title: "Auto-Hide & Intellihide"
            description: "Both hiding preferences are preserved independently. When Intellihide is enabled, it takes precedence over Auto-hide."
            sectionKey: "dock-hiding"
            activeHighlightKey: root.highlightKey

            SettingsRow {
                title: "Auto-hide Dock on Inactivity"
                description: "Slide the dock away when the pointer leaves and reveal it at the screen edge."
                badgeText: (ConfigService.dockAutoHide && ConfigService.dockIntellihide) ? "Overridden by Intellihide" : ""
                badgeColor: Theme.accent

                SettingsSwitch {
                    checked: ConfigService.dockAutoHide
                    accessibleName: "Auto-hide Dock on Inactivity"
                    onToggled: ConfigService.setDockAutoHide(!ConfigService.dockAutoHide)
                }
            }

            SettingsRow {
                showDivider: true
                title: "Intellihide"
                description: "Hide only when a window on the current desktop overlaps the dock footprint; stays revealed on clear desktops."

                SettingsSwitch {
                    checked: ConfigService.dockIntellihide
                    accessibleName: "Intellihide"
                    onToggled: ConfigService.setDockIntellihide(!ConfigService.dockIntellihide)
                }
            }
        }

        SettingsSection {
            title: "Pointer Magnification"
            sectionKey: "dock-magnification"
            activeHighlightKey: root.highlightKey

            SettingsRow {
                title: "Magnify Dock Icons"
                description: "Smooth pointer-follow parabolic zoom and neighbor displacement."

                SettingsSwitch {
                    checked: ConfigService.dockMagnification
                    accessibleName: "Magnify Dock Icons"
                    onToggled: ConfigService.setDockMagnification(!ConfigService.dockMagnification)
                }
            }

            SettingsSliderRow {
                visible: ConfigService.dockMagnification
                showDivider: true
                title: "Magnification Strength"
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
                title: "Magnification Radius"
                minimumValue: 24
                maximumValue: 240
                stepSize: 2
                value: ConfigService.dockMagnifyRadius
                valueText: ConfigService.dockMagnifyRadius + " px"
                onValueModified: val => ConfigService.setDockMagnifyRadius(Math.round(val))
            }
        }

        SettingsSection {
            title: "Shortcuts & Window Filtering"
            sectionKey: "dock-shortcuts"
            activeHighlightKey: root.highlightKey

            SettingsRow {
                title: "Meta+1..9 Pinned Shortcuts"
                description: ConfigService.dockMetaShortcuts
                    ? "KWin global shortcuts active: Meta+1..9 launches, activates, or cycles pinned applications."
                    : "Opt-in KWin global shortcuts to activate or cycle pinned dock applications."

                SettingsSwitch {
                    checked: ConfigService.dockMetaShortcuts
                    accessibleName: "Meta+1..9 Pinned Shortcuts"
                    onToggled: ConfigService.setDockMetaShortcuts(!ConfigService.dockMetaShortcuts)
                }
            }

            SettingsRow {
                showDivider: true
                title: "Dock Window Filter"
                description: "Limit running indicators, previews, and unpinned icons to the active virtual desktop and/or monitor."

                SettingsSegmentedControl {
                    currentId: ConfigService.dockWindowFilter
                    options: [
                        { id: "all", label: "All" },
                        { id: "desktop", label: "Desktop" },
                        { id: "monitor", label: "Monitor" },
                        { id: "desktop-and-monitor", label: "Both" }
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
            title: "Live Window Previews"
            description: "Hovering or choosing a running application displays native KDE/KWin PipeWire thumbnails. Settings never starts capture streams while inspecting capabilities."
            sectionKey: "dock-previews"
            activeHighlightKey: root.highlightKey
            actionText: (ConfigService.dockLivePreviews !== true || ConfigService.dockLivePreviewMaxStreams !== 6) ? "Reset Preview Defaults" : ""
            actionIcon: "edit-undo"
            onActionClicked: ConfigService.resetDockLivePreviewDefaults()

            SettingsRow {
                title: "Enable Live Window Previews"
                description: "When disabled or unsupported, falls back cleanly to compact icon + title rows."

                SettingsSwitch {
                    checked: ConfigService.dockLivePreviews
                    accessibleName: "Enable Live Window Previews"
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
                title: "Max Concurrent Preview Streams"
                description: ConfigService.dockLivePreviewMaxStreams > 8
                    ? "Only visible chooser cards capture while open. Values above 8 may increase GPU memory usage on large displays."
                    : "Only visible chooser cards capture while open; streams release immediately on close. Default: 6 (range 1–12)."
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
                text: "Enable live previews to configure the concurrent stream budget (default: 6, range 1–12)."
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
            title: "Create New Stack"
            description: "Pin folder shortcuts or grouped application collections directly in the Dock."
            sectionKey: "dock-stacks"
            activeHighlightKey: root.highlightKey

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                TextField {
                    Layout.fillWidth: true
                    placeholderText: "Stack title"
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                    text: root.newStackTitle
                    onTextChanged: root.newStackTitle = text
                }

                TextField {
                    Layout.fillWidth: true
                    placeholderText: "Absolute folder path (folder stacks only)"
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
                    text: "Add Folder Stack"
                    size: 28
                    radius: Theme.radiusSmall
                    icon: "folder-new"
                    backgroundColor: Theme.subtleFill
                    iconColor: Theme.foreground
                    onClicked: root.addFolderStack()
                }

                IconButton {
                    text: "Add App Stack"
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
            title: "Dock Stacks"
            description: "Click a stack in the Dock to open it; drag apps onto an app stack to add them; expand below to manage memberships or folder paths."

            Text {
                visible: (ConfigService.dockStacks || []).length === 0
                text: "No stacks yet. Create a folder or application stack above."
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
                                text: stackRow.isFolderStack ? "Folder" : ((stackRow.modelData.appIds ? stackRow.modelData.appIds.length : 0) + " Apps")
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
                                tooltip: stackRow.expanded ? "Collapse" : "Edit Stack"
                                onClicked: root.toggleExpandedStack(stackRow.modelData.id)
                            }

                            IconButton {
                                size: 26
                                radius: Theme.radiusSmall
                                icon: "edit-delete"
                                backgroundColor: Theme.subtleFill
                                iconColor: Theme.error
                                tooltip: "Remove Stack"
                                onClicked: {
                                    if (ConfigService.removeDockStack(stackRow.modelData.id)) {
                                        root.stackMessage = "Stack removed.";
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
                                                tooltip: "Remove from stack"
                                                onClicked: ConfigService.removeAppFromDockStack(stackRow.modelData.id, memberChip.modelData)
                                            }
                                        }
                                    }
                                }
                            }

                            Text {
                                visible: !(stackRow.modelData.appIds && stackRow.modelData.appIds.length > 0)
                                text: "No applications yet — search below or drag icons onto the stack in the Dock."
                                color: Theme.foregroundMuted
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeCaption
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }

                            TextField {
                                Layout.fillWidth: true
                                placeholderText: "Search applications to add…"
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
                                    placeholderText: "Absolute folder path (e.g. /home/user/Downloads)"
                                    color: Theme.foreground
                                    font.family: Theme.fontFamily
                                    font.pixelSize: Theme.fontSizeSmall
                                    text: stackRow.modelData.path || ""
                                }

                                IconButton {
                                    size: 28
                                    radius: Theme.radiusSmall
                                    text: "Save Path"
                                    icon: "document-save"
                                    backgroundColor: Theme.subtleFill
                                    iconColor: Theme.foreground
                                    onClicked: {
                                        if (ConfigService.setDockStackPath(stackRow.modelData.id, folderPathField.text)) {
                                            root.stackMessage = "Stack folder updated.";
                                        } else {
                                            root.stackMessage = "Invalid folder path (must be absolute, no ..).";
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
