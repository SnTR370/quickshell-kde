import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import Quickshell
import Quickshell.Wayland
import "../../services"
import "../../components"
import "../../services/core/ScreenGuard.js" as ScreenGuard
import "../dock/LivePreviewPolicy.js" as LivePreviewPolicy
import "SettingsNavigation.js" as SettingsNav
import "."

Variants {
    id: root

    model: Quickshell.screens

    PanelWindow {
        id: settingsWin
        required property var modelData

        screen: modelData
        readonly property bool hasValidScreen: ScreenGuard.isLiveScreen(modelData, Quickshell.screens)
        readonly property string screenName: settingsWin.hasValidScreen ? ScreenGuard.safeScreenName(modelData, Quickshell.screens) : ""
        readonly property var screenRect: settingsWin.hasValidScreen ? ScreenGuard.safeScreenRect(modelData, Quickshell.screens) : null
        visible: settingsWin.hasValidScreen && ConfigService.settingsVisible && ConfigService.settingsScreenName !== "" && settingsWin.screenName === ConfigService.settingsScreenName
        color: "transparent"

        // Genuinely bounded centered desktop window (~1000x720 where screen
        // space permits, strictly capped to screen bounds). No 4-edge stretch
        // and no fullscreen scrim so the desktop, Bar, and Dock stay directly
        // observable and interactive while tuning settings.
        anchors {
            top: false
            bottom: false
            left: false
            right: false
        }

        readonly property var bounds: SettingsNav.windowBounds(
            settingsWin.screenRect ? settingsWin.screenRect.width : 1280,
            settingsWin.screenRect ? settingsWin.screenRect.height : 800,
            ConfigService.settingsScale)

        implicitWidth: bounds.width
        implicitHeight: bounds.height

        exclusionMode: ExclusionMode.Normal
        exclusiveZone: 0

        WlrLayershell.layer: WlrLayer.Top
        WlrLayershell.namespace: "quickshell:settings"
        WlrLayershell.keyboardFocus: visible ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None

        BackgroundEffect.blurRegion: Region {
            item: (ConfigService.blurEnabled && settingsWin.visible) ? mainContainer : null
            radius: mainContainer.radius
        }

        mask: Region {
            item: mainContainer
        }

        // Session-only navigation & search state (never persisted, never writes config)
        property string activePage: "appearance"
        property string activeDockSubpage: "appearance"
        property string searchQuery: ""
        property int selectedSearchIndex: 0
        property string activeHighlightKey: ""
        readonly property var currentPageMeta: SettingsNav.getPage(settingsWin.activePage)
        readonly property var searchResults: {
            void(I18n.language);
            return SettingsNav.searchSettings(settingsWin.searchQuery, function(k) { return I18n.tr(k); });
        }
        readonly property bool isSearching: settingsWin.searchQuery.trim().length > 0

        onSearchQueryChanged: {
            settingsWin.selectedSearchIndex = 0;
        }

        // Native Live Preview capability probe state (lazy, zero capture streams)
        property bool livePreviewModulesProbed: false
        property bool livePreviewModulesAvailable: false
        property int _livePreviewProbeGeneration: 0

        readonly property string _lpSessionType: Quickshell.env("XDG_SESSION_TYPE") || ""
        readonly property string _lpWaylandDisplay: Quickshell.env("WAYLAND_DISPLAY") || ""
        readonly property string _lpRhiBackend: Quickshell.env("QSG_RHI_BACKEND") || ""
        readonly property string _lpQuickBackend: Quickshell.env("QT_QUICK_BACKEND") || ""
        readonly property bool _lpSandboxed: (Quickshell.env("FLATPAK_ID") || "").length > 0
            || (Quickshell.env("SNAP") || "").length > 0
            || (Quickshell.env("SNAP_NAME") || "").length > 0
            || (Quickshell.env("container") || "").toLowerCase() === "flatpak"
        readonly property string _lpGraphicsApi: {
            const api = mainContainer.GraphicsInfo.api;
            if (api === GraphicsInfo.OpenGL) return "opengl";
            if (api === GraphicsInfo.Vulkan) return "vulkan";
            if (api === GraphicsInfo.Software) return "software";
            if (api === GraphicsInfo.Null) return "null";
            return "";
        }
        readonly property var livePreviewCapability: LivePreviewPolicy.evaluateCapability({
            enabled: ConfigService.dockLivePreviews,
            isLiveKWinSession: WindowService.isLiveKWinSession,
            isWayland: KWinService.isWayland,
            waylandDisplay: settingsWin._lpWaylandDisplay,
            sessionType: settingsWin._lpSessionType,
            sandboxed: settingsWin._lpSandboxed,
            modulesAvailable: settingsWin.livePreviewModulesProbed ? settingsWin.livePreviewModulesAvailable : true,
            rhiBackend: settingsWin._lpRhiBackend,
            quickBackend: settingsWin._lpQuickBackend,
            graphicsApi: settingsWin._lpGraphicsApi
        })
        readonly property var livePreviewStatus: LivePreviewPolicy.describeCapability(settingsWin.livePreviewCapability)

        // Probes only whether org.kde.taskmanager + org.kde.pipewire QML modules
        // compile cleanly. Destroys the temporary Component immediately and never
        // instantiates a screencast request or PipeWire stream.
        function ensureLivePreviewCapabilityProbe() {
            if (settingsWin.livePreviewModulesProbed) return;
            settingsWin.livePreviewModulesProbed = true;
            settingsWin._livePreviewProbeGeneration += 1;
            const probeGen = settingsWin._livePreviewProbeGeneration;
            const comp = Qt.createComponent(Qt.resolvedUrl("../dock/NativePipeWireStreamHost.qml"), Component.PreferSynchronous);
            if (!comp) {
                settingsWin.livePreviewModulesAvailable = false;
                return;
            }
            const finish = function() {
                if (probeGen === settingsWin._livePreviewProbeGeneration) {
                    settingsWin.livePreviewModulesAvailable = (comp.status === Component.Ready);
                }
                comp.destroy();
            };
            if (comp.status === Component.Loading) {
                comp.statusChanged.connect(finish);
            } else {
                finish();
            }
        }

        function resetScrollToTop() {
            if (settingsScroll.ScrollBar.vertical) {
                settingsScroll.ScrollBar.vertical.position = 0;
            }
        }

        function navigateTo(pageId, subpageId, sectionKey) {
            if (SettingsNav.isValidPage(pageId)) {
                settingsWin.activePage = pageId;
            }
            if (pageId === "dock" && subpageId && SettingsNav.isValidDockSubpage(subpageId)) {
                settingsWin.activeDockSubpage = subpageId;
            }
            settingsWin.searchQuery = "";
            settingsWin.resetScrollToTop();
            if (sectionKey && sectionKey.length > 0) {
                settingsWin.activeHighlightKey = sectionKey;
                highlightTimer.restart();
            } else {
                settingsWin.activeHighlightKey = "";
                highlightTimer.stop();
            }
        }

        function activateSearchResult(item) {
            if (!item) return;
            settingsWin.navigateTo(item.pageId, item.subpageId, item.sectionKey);
        }

        function closeSettings() {
            ConfigService.settingsVisible = false;
            ConfigService.settingsScreenName = "";
        }

        onVisibleChanged: {
            if (visible) {
                settingsWin.ensureLivePreviewCapabilityProbe();
            } else {
                settingsWin.searchQuery = "";
                settingsWin.activeHighlightKey = "";
                highlightTimer.stop();
            }
        }

        Component.onDestruction: {
            settingsWin._livePreviewProbeGeneration += 1;
        }

        Timer {
            id: highlightTimer
            interval: 2200
            repeat: false
            onTriggered: settingsWin.activeHighlightKey = ""
        }

        Surface {
            id: mainContainer
            anchors.fill: parent
            elevation: 2
            radius: Theme.radiusLarge
            color: Theme.glassSurfaceColor(ConfigService.settingsOpacity)
            border.color: Theme.glassBorder
            border.width: 1
            focus: settingsWin.visible
            Keys.onEscapePressed: settingsWin.closeSettings()

            RowLayout {
                anchors.fill: parent
                spacing: 0

                // =============================================================
                // LEFT PERSISTENT SIDEBAR (Brand + Search + Grouped Navigation)
                // =============================================================
                // Uses clip: true with a single right-extended rounded Rectangle
                // so the left edge matches mainContainer's radius cleanly with
                // zero overlapping translucent layers along the right seam.
                Item {
                    Layout.preferredWidth: settingsWin.bounds.sidebarWidth
                    Layout.fillHeight: true
                    clip: true

                    Rectangle {
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.topMargin: 1
                        anchors.bottomMargin: 1
                        anchors.leftMargin: 1
                        anchors.rightMargin: -Theme.radiusLarge
                        radius: Math.max(0, Theme.radiusLarge - 1)
                        color: Theme.panelFill
                    }

                    // Right hairline separator
                    Rectangle {
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        anchors.right: parent.right
                        width: 1
                        color: Theme.divider
                    }

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 14
                        spacing: 12

                        // Brand Header
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 9

                            Rectangle {
                                implicitWidth: 30
                                implicitHeight: 30
                                radius: 15
                                color: Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.20 : 0.14)
                                border.width: 1
                                border.color: Theme.alpha(Theme.primary, 0.38)

                                SvgIcon {
                                    anchors.centerIn: parent
                                    icon: "preferences-system"
                                    size: 15
                                    color: Theme.primary
                                }
                            }

                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 0

                                Text {
                                    text: "QS-KDE"
                                    color: Theme.foreground
                                    font.family: Theme.fontFamily
                                    font.pixelSize: Theme.fontSizeBody
                                    font.weight: Font.DemiBold
                                    Layout.fillWidth: true
                                }

                                Text {
                                    text: I18n.tr("settings.title")
                                    color: Theme.foregroundMuted
                                    font.family: Theme.fontFamily
                                    font.pixelSize: Math.max(10, Theme.fontSizeCaption - 1)
                                    Layout.fillWidth: true
                                }
                            }
                        }

                        // Settings Search Field
                        Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: 34
                            radius: Theme.radiusSmall
                            color: Theme.inputFill
                            border.width: 1
                            border.color: searchInput.activeFocus ? Theme.primary : Theme.glassBorder

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 9
                                anchors.rightMargin: 6
                                spacing: 6

                                SvgIcon {
                                    icon: "edit-find"
                                    size: 13
                                    color: searchInput.activeFocus ? Theme.primary : Theme.foregroundMuted
                                }

                                TextInput {
                                    id: searchInput
                                    Layout.fillWidth: true
                                    verticalAlignment: TextInput.AlignVCenter
                                    color: Theme.foreground
                                    selectionColor: Theme.alpha(Theme.primary, 0.4)
                                    selectedTextColor: Theme.foreground
                                    font.family: Theme.fontFamily
                                    font.pixelSize: Theme.fontSizeSmall
                                    selectByMouse: true
                                    clip: true
                                    text: settingsWin.searchQuery
                                    onTextEdited: settingsWin.searchQuery = text
                                    Accessible.role: Accessible.EditableText
                                    Accessible.name: I18n.tr("settings.searchPlaceholder")

                                    Text {
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: I18n.tr("settings.searchPlaceholder")
                                        color: Theme.foregroundMuted
                                        font.family: Theme.fontFamily
                                        font.pixelSize: Theme.fontSizeSmall
                                        visible: searchInput.text.length === 0
                                    }

                                    Keys.onDownPressed: event => {
                                        if (settingsWin.searchResults.length > 0) {
                                            settingsWin.selectedSearchIndex = (settingsWin.selectedSearchIndex + 1) % settingsWin.searchResults.length;
                                            event.accepted = true;
                                        }
                                    }
                                    Keys.onUpPressed: event => {
                                        if (settingsWin.searchResults.length > 0) {
                                            settingsWin.selectedSearchIndex = (settingsWin.selectedSearchIndex - 1 + settingsWin.searchResults.length) % settingsWin.searchResults.length;
                                            event.accepted = true;
                                        }
                                    }
                                    Keys.onReturnPressed: event => {
                                        if (settingsWin.searchResults.length > 0) {
                                            const idx = Math.max(0, Math.min(settingsWin.searchResults.length - 1, settingsWin.selectedSearchIndex));
                                            settingsWin.activateSearchResult(settingsWin.searchResults[idx]);
                                            event.accepted = true;
                                        }
                                    }
                                    Keys.onEnterPressed: event => {
                                        if (settingsWin.searchResults.length > 0) {
                                            const idx = Math.max(0, Math.min(settingsWin.searchResults.length - 1, settingsWin.selectedSearchIndex));
                                            settingsWin.activateSearchResult(settingsWin.searchResults[idx]);
                                            event.accepted = true;
                                        }
                                    }
                                    Keys.onEscapePressed: event => {
                                        if (settingsWin.searchQuery.length > 0) {
                                            settingsWin.searchQuery = "";
                                            event.accepted = true;
                                        } else {
                                            settingsWin.closeSettings();
                                            event.accepted = true;
                                        }
                                    }
                                }

                                IconButton {
                                    visible: settingsWin.searchQuery.length > 0
                                    size: 20
                                    radius: 10
                                    icon: "window-close"
                                    iconSize: 10
                                    iconColor: Theme.foregroundMuted
                                    tooltip: I18n.tr("settings.clearSearch")
                                    onClicked: settingsWin.searchQuery = ""
                                }
                            }
                        }

                        // Sidebar Body: Search Results OR Grouped Navigation
                        ScrollView {
                            id: navScroll
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            clip: true
                            contentWidth: availableWidth
                            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

                            ColumnLayout {
                                width: Math.max(0, navScroll.availableWidth)
                                spacing: 14

                                // Search Results View
                                ColumnLayout {
                                    visible: settingsWin.isSearching
                                    Layout.fillWidth: true
                                    spacing: 4

                                    Text {
                                        text: settingsWin.searchResults.length > 0
                                            ? I18n.trn("settings.matchesOne", "settings.matchesMany", settingsWin.searchResults.length)
                                            : I18n.tr("settings.noMatches")
                                        color: Theme.foregroundMuted
                                        font.family: Theme.fontFamily
                                        font.pixelSize: 10
                                        font.weight: Font.DemiBold
                                        Layout.leftMargin: 6
                                    }

                                    Text {
                                        visible: settingsWin.searchResults.length === 0
                                        text: I18n.tr("settings.noMatchesHint")
                                        color: Theme.foregroundMuted
                                        font.family: Theme.fontFamily
                                        font.pixelSize: Theme.fontSizeCaption
                                        wrapMode: Text.Wrap
                                        Layout.fillWidth: true
                                        Layout.margins: 6
                                    }

                                    Repeater {
                                        model: settingsWin.searchResults

                                        Rectangle {
                                            id: srRow
                                            required property var modelData
                                            required property int index
                                            readonly property bool isKeySelected: settingsWin.selectedSearchIndex === index
                                            Layout.fillWidth: true
                                            implicitHeight: srCol.implicitHeight + 12
                                            radius: Theme.radiusSmall
                                            color: srRow.isKeySelected
                                                ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.24 : 0.16)
                                                : (srMouse.pressed ? Theme.pressFill : (srMouse.containsMouse ? Theme.hoverFill : "transparent"))
                                            border.width: srRow.isKeySelected ? 1 : 0
                                            border.color: Theme.alpha(Theme.primary, 0.55)

                                            ColumnLayout {
                                                id: srCol
                                                anchors.fill: parent
                                                anchors.margins: 6
                                                spacing: 2

                                                RowLayout {
                                                    Layout.fillWidth: true
                                                    spacing: 6

                                                    SvgIcon {
                                                        icon: srRow.modelData.icon
                                                        fallbackIcon: "preferences-desktop"
                                                        size: 13
                                                        color: Theme.primary
                                                    }

                                                    Text {
                                                        text: srRow.modelData.title
                                                        color: Theme.foreground
                                                        font.family: Theme.fontFamily
                                                        font.pixelSize: Theme.fontSizeSmall
                                                        font.weight: Font.DemiBold
                                                        elide: Text.ElideRight
                                                        Layout.fillWidth: true
                                                    }
                                                }

                                                Text {
                                                    text: srRow.modelData.breadcrumb
                                                    color: Theme.primary
                                                    font.family: Theme.fontFamily
                                                    font.pixelSize: Math.max(9, Theme.fontSizeCaption - 1)
                                                    elide: Text.ElideRight
                                                    Layout.fillWidth: true
                                                }
                                            }

                                            MouseArea {
                                                id: srMouse
                                                anchors.fill: parent
                                                hoverEnabled: true
                                                cursorShape: Qt.PointingHandCursor
                                                onEntered: settingsWin.selectedSearchIndex = srRow.index
                                                onClicked: settingsWin.activateSearchResult(srRow.modelData)
                                            }
                                        }
                                    }
                                }

                                // Grouped Sidebar Navigation
                                ColumnLayout {
                                    visible: !settingsWin.isSearching
                                    Layout.fillWidth: true
                                    spacing: 14

                                    Repeater {
                                        model: SettingsNav.NAV_GROUPS

                                        ColumnLayout {
                                            id: navGroup
                                            required property var modelData
                                            Layout.fillWidth: true
                                            spacing: 3

                                            Text {
                                                text: navGroup.modelData.titleKey ? I18n.tr(navGroup.modelData.titleKey) : navGroup.modelData.title
                                                color: Theme.foregroundMuted
                                                font.family: Theme.fontFamily
                                                font.pixelSize: 10
                                                font.weight: Font.DemiBold
                                                font.letterSpacing: 0.7
                                                Layout.leftMargin: 8
                                                Layout.bottomMargin: 2
                                            }

                                            Repeater {
                                                model: navGroup.modelData.pages

                                                Rectangle {
                                                    id: navItem
                                                    required property var modelData
                                                    readonly property bool isCurrent: settingsWin.activePage === modelData.id

                                                    Layout.fillWidth: true
                                                    implicitHeight: 34
                                                    radius: Theme.radiusSmall
                                                    color: navItem.isCurrent
                                                        ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.22 : 0.14)
                                                        : (navMouse.pressed ? Theme.pressFill : (navMouse.containsMouse ? Theme.hoverFill : "transparent"))
                                                    border.width: (navItem.isCurrent || navItem.activeFocus) ? 1 : 0
                                                    border.color: navItem.isCurrent ? Theme.alpha(Theme.primary, 0.50) : Theme.alpha(Theme.primary, 0.75)

                                                    Behavior on color {
                                                        enabled: !Theme.reducedMotion
                                                        ColorAnimation { duration: Theme.animDurationFast }
                                                    }

                                                    activeFocusOnTab: true
                                                    Accessible.role: Accessible.Button
                                                    Accessible.name: navItem.modelData.titleKey ? I18n.tr(navItem.modelData.titleKey) : navItem.modelData.title
                                                    Accessible.checked: navItem.isCurrent
                                                    Accessible.focusable: true
                                                    Accessible.focused: navItem.activeFocus
                                                    Accessible.onPressAction: settingsWin.navigateTo(navItem.modelData.id, "", "")

                                                    Keys.onPressed: event => {
                                                        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) {
                                                            event.accepted = true;
                                                            settingsWin.navigateTo(navItem.modelData.id, "", "");
                                                        }
                                                    }

                                                    // Subtle left accent pill for active page
                                                    Rectangle {
                                                        visible: navItem.isCurrent
                                                        anchors.left: parent.left
                                                        anchors.verticalCenter: parent.verticalCenter
                                                        anchors.leftMargin: 3
                                                        width: 3
                                                        height: 16
                                                        radius: 1.5
                                                        color: Theme.primary
                                                    }

                                                    RowLayout {
                                                        anchors.fill: parent
                                                        anchors.leftMargin: 12
                                                        anchors.rightMargin: 10
                                                        spacing: 9

                                                        SvgIcon {
                                                            icon: navItem.modelData.icon
                                                            fallbackIcon: "preferences-desktop"
                                                            size: 15
                                                            color: navItem.isCurrent ? Theme.primary : Theme.foregroundMuted
                                                        }

                                                        Text {
                                                            text: navItem.modelData.titleKey ? I18n.tr(navItem.modelData.titleKey) : navItem.modelData.title
                                                            color: navItem.isCurrent ? Theme.foreground : Theme.foregroundMuted
                                                            font.family: Theme.fontFamily
                                                            font.pixelSize: Theme.fontSizeSmall + 1
                                                            font.weight: navItem.isCurrent ? Font.DemiBold : Font.Medium
                                                            elide: Text.ElideRight
                                                            Layout.fillWidth: true
                                                        }
                                                    }

                                                    MouseArea {
                                                        id: navMouse
                                                        anchors.fill: parent
                                                        hoverEnabled: true
                                                        cursorShape: Qt.PointingHandCursor
                                                        onClicked: settingsWin.navigateTo(navItem.modelData.id, "", "")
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

                // =============================================================
                // RIGHT CONTENT PANE (Page Header + Single Scrollable Content)
                // =============================================================
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 0

                    // Page Header Bar
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.leftMargin: 22
                        Layout.rightMargin: 18
                        Layout.topMargin: 16
                        Layout.bottomMargin: 14
                        spacing: 12

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2

                            Text {
                                text: settingsWin.currentPageMeta.titleKey ? I18n.tr(settingsWin.currentPageMeta.titleKey) : settingsWin.currentPageMeta.title
                                color: Theme.foreground
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeHeading
                                font.weight: Font.DemiBold
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }

                            Text {
                                text: settingsWin.currentPageMeta.subtitleKey ? I18n.tr(settingsWin.currentPageMeta.subtitleKey) : settingsWin.currentPageMeta.subtitle
                                color: Theme.foregroundMuted
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeCaption
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                        }

                        IconButton {
                            size: 30
                            radius: 15
                            backgroundColor: Theme.subtleFill
                            icon: "window-close"
                            iconSize: 14
                            iconColor: Theme.foreground
                            tooltip: I18n.tr("settings.closeTooltip")
                            onClicked: settingsWin.closeSettings()
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 1
                        color: Theme.divider
                    }

                    // Single Independent Scroll Area for Active Page
                    ScrollView {
                        id: settingsScroll
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        contentWidth: availableWidth
                        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

                        Item {
                            id: pageHost
                            width: Math.max(0, settingsScroll.availableWidth)
                            readonly property real activePageHeight: {
                                if (settingsWin.activePage === "appearance") return appearancePage.implicitHeight;
                                if (settingsWin.activePage === "layout") return layoutPage.implicitHeight;
                                if (settingsWin.activePage === "bar") return barPage.implicitHeight;
                                if (settingsWin.activePage === "dock") return dockPage.implicitHeight;
                                if (settingsWin.activePage === "launcher") return launcherPage.implicitHeight;
                                if (settingsWin.activePage === "controlcenter") return ccPage.implicitHeight;
                                if (settingsWin.activePage === "displays") return displaysPage.implicitHeight;
                                if (settingsWin.activePage === "tray") return trayPage.implicitHeight;
                                return systemPage.implicitHeight;
                            }
                            implicitHeight: activePageHeight + 44
                            height: Math.max(settingsScroll.availableHeight, implicitHeight)

                            AppearancePage {
                                id: appearancePage
                                visible: settingsWin.activePage === "appearance"
                                x: 22
                                y: 18
                                width: Math.max(0, pageHost.width - 44)
                                compact: settingsWin.bounds.compact
                                highlightKey: settingsWin.activeHighlightKey
                                onNavigateRequested: (pageId, subId, secKey) => settingsWin.navigateTo(pageId, subId, secKey)
                            }

                            DesktopLayoutPage {
                                id: layoutPage
                                visible: settingsWin.activePage === "layout"
                                x: 22
                                y: 18
                                width: Math.max(0, pageHost.width - 44)
                                compact: settingsWin.bounds.compact
                                highlightKey: settingsWin.activeHighlightKey
                            }

                            TopBarPage {
                                id: barPage
                                visible: settingsWin.activePage === "bar"
                                x: 22
                                y: 18
                                width: Math.max(0, pageHost.width - 44)
                                highlightKey: settingsWin.activeHighlightKey
                                onNavigateRequested: (pageId, subId, secKey) => settingsWin.navigateTo(pageId, subId, secKey)
                            }

                            DockPage {
                                id: dockPage
                                visible: settingsWin.activePage === "dock"
                                x: 22
                                y: 18
                                width: Math.max(0, pageHost.width - 44)
                                activeSubpage: settingsWin.activeDockSubpage
                                highlightKey: settingsWin.activeHighlightKey
                                livePreviewStatus: settingsWin.livePreviewStatus
                                onSubpageSelected: subId => {
                                    settingsWin.activeDockSubpage = subId;
                                    settingsWin.resetScrollToTop();
                                }
                                onNavigateRequested: (pageId, subId, secKey) => settingsWin.navigateTo(pageId, subId, secKey)
                            }

                            LauncherPage {
                                id: launcherPage
                                visible: settingsWin.activePage === "launcher"
                                x: 22
                                y: 18
                                width: Math.max(0, pageHost.width - 44)
                                highlightKey: settingsWin.activeHighlightKey
                                onCloseRequested: settingsWin.closeSettings()
                            }

                            ControlCenterPage {
                                id: ccPage
                                visible: settingsWin.activePage === "controlcenter"
                                x: 22
                                y: 18
                                width: Math.max(0, pageHost.width - 44)
                                highlightKey: settingsWin.activeHighlightKey
                            }

                            DisplaysPage {
                                id: displaysPage
                                visible: settingsWin.activePage === "displays"
                                x: 22
                                y: 18
                                width: Math.max(0, pageHost.width - 44)
                                highlightKey: settingsWin.activeHighlightKey
                                onCloseRequested: settingsWin.closeSettings()
                            }

                            SystemTrayPage {
                                id: trayPage
                                visible: settingsWin.activePage === "tray"
                                x: 22
                                y: 18
                                width: Math.max(0, pageHost.width - 44)
                                highlightKey: settingsWin.activeHighlightKey
                            }

                            SystemPage {
                                id: systemPage
                                visible: settingsWin.activePage === "system"
                                x: 22
                                y: 18
                                width: Math.max(0, pageHost.width - 44)
                                highlightKey: settingsWin.activeHighlightKey
                                onCloseRequested: settingsWin.closeSettings()
                            }
                        }
                    }
                }
            }
        }
    }
}
