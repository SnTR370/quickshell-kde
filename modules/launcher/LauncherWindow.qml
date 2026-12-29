import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import Quickshell
import Quickshell.Wayland
import "../../services"
import "../../components"
import "../../services/core/ScreenGuard.js" as ScreenGuard
import "LauncherGeometry.js" as LauncherGeometry
import "."

Variants {
    id: root

    property bool dryRun: false
    signal sessionActionRequested(string action)

    model: Quickshell.screens

    PanelWindow {
        id: launcherWin
        required property var modelData

        screen: modelData
        readonly property bool hasValidScreen: ScreenGuard.isLiveScreen(modelData, Quickshell.screens)
        readonly property string screenName: launcherWin.hasValidScreen ? ScreenGuard.safeScreenName(modelData, Quickshell.screens) : ""
        readonly property var screenRect: launcherWin.hasValidScreen ? ScreenGuard.safeScreenRect(modelData, Quickshell.screens) : null
        visible: launcherWin.hasValidScreen && ConfigService.launcherVisible && ConfigService.launcherScreenName !== "" && launcherWin.screenName === ConfigService.launcherScreenName
        color: "transparent"

        readonly property bool dockAvailableOnScreen: launcherWin.hasValidScreen
            && ConfigService.dockEnabled
            && ConfigService.isScreenAllowed(modelData, ConfigService.dockMonitors)
        readonly property bool barVisibleOnScreen: launcherWin.hasValidScreen
            && ConfigService.barEnabled
            && ConfigService.isScreenAllowed(modelData, ConfigService.barMonitors)
        readonly property var dockProfile: ConfigService.effectiveDockProfile(launcherWin.screenName)

        readonly property var layoutSpec: LauncherGeometry.computeLayout({
            placement: ConfigService.launcherPlacement,
            scale: ConfigService.launcherScale,
            screenWidth: launcherWin.screenRect ? launcherWin.screenRect.width : 1280,
            screenHeight: launcherWin.screenRect ? launcherWin.screenRect.height : 800,
            dockAvailable: launcherWin.dockAvailableOnScreen,
            dockProfile: launcherWin.dockProfile,
            bar: {
                visible: launcherWin.barVisibleOnScreen,
                edge: ConfigService.barEdge,
                height: ConfigService.barHeight,
                floating: ConfigService.barFloating,
                edgeOffset: ConfigService.barEdgeOffset
            }
        })

        // Bounded centered OR dock-attached desktop popup (never fullscreen,
        // never an invisible backdrop scrim trapping outside clicks).
        anchors {
            top: launcherWin.layoutSpec.anchors.top
            bottom: launcherWin.layoutSpec.anchors.bottom
            left: launcherWin.layoutSpec.anchors.left
            right: launcherWin.layoutSpec.anchors.right
        }

        margins {
            top: launcherWin.layoutSpec.margins.top
            bottom: launcherWin.layoutSpec.margins.bottom
            left: launcherWin.layoutSpec.margins.left
            right: launcherWin.layoutSpec.margins.right
        }

        implicitWidth: launcherWin.layoutSpec.width
        implicitHeight: launcherWin.layoutSpec.height

        exclusionMode: ExclusionMode.Normal
        exclusiveZone: 0
        WlrLayershell.layer: WlrLayer.Top
        WlrLayershell.namespace: "quickshell:launcher"
        WlrLayershell.keyboardFocus: visible ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None

        BackgroundEffect.blurRegion: Region {
            item: (ConfigService.blurEnabled && launcherWin.visible) ? mainContainer : null
            radius: mainContainer.radius
        }

        mask: Region {
            item: mainContainer
        }

        property string selectedCategory: "all"
        property var searchResults: ApplicationService.search(searchInput.text, selectedCategory)
        property int selectedIndex: 0
        property bool _hadWindowFocus: false
        property bool _entered: false
        property bool _destroyed: false
        property string _initialDesktopId: ""

        function _completeEnter() {
            if (!launcherWin || launcherWin._destroyed || !launcherWin.visible) return;
            launcherWin._entered = true;
        }

        Component.onDestruction: {
            launcherWin._destroyed = true;
        }

        onSearchResultsChanged: {
            if (!launcherWin.searchResults || launcherWin.searchResults.length === 0) {
                launcherWin.selectedIndex = 0;
            } else if (launcherWin.selectedIndex >= launcherWin.searchResults.length) {
                launcherWin.selectedIndex = 0;
            }
        }
        onSelectedCategoryChanged: {
            launcherWin.selectedIndex = 0;
            appGrid.contentY = 0;
        }
        onVisibleChanged: {
            if (launcherWin.visible) {
                launcherWin._hadWindowFocus = false;
                launcherWin._initialDesktopId = KWinService.currentDesktopId;
                launcherWin.selectedIndex = 0;
                appGrid.contentY = 0;
                if (Theme.reducedMotion) {
                    launcherWin._entered = true;
                } else {
                    launcherWin._entered = false;
                    Qt.callLater(launcherWin._completeEnter);
                }
                searchInput.forceActiveFocus();
            } else {
                launcherWin._hadWindowFocus = false;
                launcherWin._entered = false;
                launcherWin._initialDesktopId = "";
            }
        }

        Connections {
            target: PopupService
            function onHasActivePopupChanged() {
                if (PopupService.hasActivePopup && launcherWin.visible) {
                    launcherWin.closeLauncher();
                }
            }
        }

        Connections {
            target: KWinService
            function onDesktopChanged(_idx, id) {
                if (!launcherWin.visible) return;
                if (launcherWin._initialDesktopId !== "" && id !== "" && id !== launcherWin._initialDesktopId) {
                    launcherWin.closeLauncher();
                }
            }
            function onShowingDesktopChanged() {
                if (launcherWin.visible) {
                    launcherWin.closeLauncher();
                }
            }
        }

        function moveSelection(delta) {
            const count = launcherWin.searchResults ? launcherWin.searchResults.length : 0;
            if (count <= 0) return;
            launcherWin.selectedIndex = Math.max(0, Math.min(count - 1, launcherWin.selectedIndex + delta));
            appGrid.positionViewAtIndex(launcherWin.selectedIndex, GridView.Contain);
        }

        function cycleCategory(step) {
            const cats = ApplicationService.categories || [];
            if (cats.length === 0) return;
            let idx = 0;
            for (let i = 0; i < cats.length; i++) {
                if (cats[i].id === launcherWin.selectedCategory) {
                    idx = i;
                    break;
                }
            }
            const next = (idx + step + cats.length) % cats.length;
            launcherWin.selectedCategory = cats[next].id;
            searchInput.forceActiveFocus();
        }

        function launchSelected() {
            const list = launcherWin.searchResults || [];
            if (list.length === 0) return;
            const idx = Math.max(0, Math.min(list.length - 1, launcherWin.selectedIndex));
            ApplicationService.launch(list[idx]);
            launcherWin.closeLauncher();
        }

        function closeLauncher() {
            ConfigService.launcherVisible = false;
            ConfigService.launcherScreenName = "";
            searchInput.text = "";
            launcherWin.selectedIndex = 0;
        }

        function dispatchSessionAction(action) {
            root.sessionActionRequested(action);
            launcherWin.closeLauncher();
            return SessionService.dispatch(action, root.dryRun);
        }

        // Bounded Glass Card Container matching PanelWindow geometry 1:1
        Surface {
            id: mainContainer
            anchors.fill: parent
            elevation: 2
            radius: Theme.radiusLarge
            color: Theme.glassSurfaceColor(ConfigService.launcherOpacity)
            border.color: Theme.glassBorder
            border.width: 1
            Keys.onEscapePressed: launcherWin.closeLauncher()
            opacity: (Theme.reducedMotion || launcherWin._entered) ? 1.0 : 0.01
            scale: (Theme.reducedMotion || launcherWin._entered) ? 1.0 : 0.97
            transformOrigin: {
                if (launcherWin.layoutSpec.effectivePlacement !== "dock") return Item.Center;
                switch (launcherWin.layoutSpec.dockEdge) {
                    case "bottom": return Item.Bottom;
                    case "top": return Item.Top;
                    case "left": return Item.Left;
                    case "right": return Item.Right;
                    default: return Item.Center;
                }
            }
            Behavior on opacity { NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing } }
            Behavior on scale { NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing } }

            // Outside-click dismissal without trapping clicks: attached to the
            // Item-derived mainContainer (not PanelWindow, which is not an Item).
            // Clicking any external window or the desktop passes straight through
            // while KWin moves keyboard focus away, triggering Window.active -> false.
            Window.onActiveChanged: {
                if (!launcherWin.visible) return;
                if (Window.active) {
                    launcherWin._hadWindowFocus = true;
                    searchInput.forceActiveFocus();
                } else if (launcherWin._hadWindowFocus) {
                    launcherWin.closeLauncher();
                }
            }

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: launcherWin.layoutSpec.outerMargin
                spacing: Math.round(12 * launcherWin.layoutSpec.scale)

                // Refined Search Header Row
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10

                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: Math.round(44 * Math.min(1.15, Math.max(0.92, launcherWin.layoutSpec.scale)))
                        radius: Theme.radiusMedium
                        color: Theme.inputFill
                        border.width: searchInput.activeFocus ? 1.5 : 1
                        border.color: searchInput.activeFocus ? Theme.alpha(Theme.primary, 0.80) : Theme.glassBorder
                        Behavior on border.color { ColorAnimation { duration: Theme.animDurationFast } }

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 14
                            anchors.rightMargin: 10
                            spacing: 10

                            SvgIcon {
                                icon: "edit-find"
                                fallbackIcon: "search"
                                size: 17
                                color: searchInput.activeFocus ? Theme.primary : Theme.foregroundMuted
                            }

                            TextInput {
                                id: searchInput
                                Layout.fillWidth: true
                                verticalAlignment: TextInput.AlignVCenter
                                color: Theme.foreground
                                selectionColor: Theme.alpha(Theme.primary, 0.35)
                                selectedTextColor: Theme.foreground
                                font.family: Theme.fontFamily
                                font.pixelSize: Math.round((Theme.fontSizeMedium + 2) * Math.min(1.12, Math.max(0.92, launcherWin.layoutSpec.scale)))
                                selectByMouse: true
                                clip: true
                                focus: launcherWin.visible
                                Accessible.role: Accessible.EditableText
                                Accessible.name: I18n.tr("launcher.searchPlaceholder")
                                onTextChanged: {
                                    launcherWin.selectedIndex = 0;
                                    appGrid.contentY = 0;
                                }

                                Text {
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: I18n.tr("launcher.searchPlaceholder")
                                    color: Theme.foregroundMuted
                                    font.family: Theme.fontFamily
                                    font.pixelSize: searchInput.font.pixelSize
                                    visible: searchInput.text.length === 0
                                }

                                Keys.onEscapePressed: event => {
                                    if (searchInput.text.length > 0) {
                                        searchInput.text = "";
                                        event.accepted = true;
                                    } else {
                                        launcherWin.closeLauncher();
                                        event.accepted = true;
                                    }
                                }
                                Keys.onReturnPressed: launcherWin.launchSelected()
                                Keys.onEnterPressed: launcherWin.launchSelected()
                                Keys.onTabPressed: event => {
                                    launcherWin.cycleCategory((event.modifiers & Qt.ShiftModifier) ? -1 : 1);
                                    event.accepted = true;
                                }
                                Keys.onBacktabPressed: event => {
                                    launcherWin.cycleCategory(-1);
                                    event.accepted = true;
                                }
                                Keys.onRightPressed: event => {
                                    if (searchInput.cursorPosition >= searchInput.text.length) {
                                        launcherWin.moveSelection(1);
                                        event.accepted = true;
                                    }
                                }
                                Keys.onLeftPressed: event => {
                                    if (searchInput.cursorPosition === 0) {
                                        launcherWin.moveSelection(-1);
                                        event.accepted = true;
                                    }
                                }
                                Keys.onDownPressed: event => {
                                    launcherWin.moveSelection(appGrid.gridMetrics.columns);
                                    event.accepted = true;
                                }
                                Keys.onUpPressed: event => {
                                    launcherWin.moveSelection(-appGrid.gridMetrics.columns);
                                    event.accepted = true;
                                }
                                Keys.onPressed: event => {
                                    if (event.key === Qt.Key_Home && searchInput.text.length === 0) {
                                        launcherWin.selectedIndex = 0;
                                        appGrid.positionViewAtIndex(0, GridView.Beginning);
                                        event.accepted = true;
                                    } else if (event.key === Qt.Key_End && searchInput.text.length === 0 && launcherWin.searchResults.length > 0) {
                                        launcherWin.selectedIndex = launcherWin.searchResults.length - 1;
                                        appGrid.positionViewAtIndex(launcherWin.selectedIndex, GridView.End);
                                        event.accepted = true;
                                    }
                                }
                            }

                            IconButton {
                                size: 26
                                radius: 13
                                backgroundColor: Theme.subtleFill
                                icon: "edit-clear"
                                iconSize: 13
                                tooltip: I18n.tr("launcher.clearSearch")
                                visible: searchInput.text.length > 0
                                onClicked: {
                                    searchInput.text = "";
                                    searchInput.forceActiveFocus();
                                }
                            }
                        }
                    }

                    IconButton {
                        size: 36
                        radius: 18
                        backgroundColor: Theme.subtleFill
                        icon: "window-close"
                        iconSize: 15
                        iconColor: Theme.foreground
                        tooltip: I18n.tr("launcher.closeTooltip")
                        onClicked: launcherWin.closeLauncher()
                    }
                }

                // Main Content (Refined Category Sidebar + Hairline Divider + Responsive App Grid)
                RowLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 12

                    // Category Sidebar
                    Rectangle {
                        Layout.preferredWidth: launcherWin.layoutSpec.sidebarWidth
                        Layout.fillHeight: true
                        radius: Theme.radiusMedium
                        color: Theme.panelFill
                        border.width: 1
                        border.color: Theme.divider

                        ScrollView {
                            id: catScroll
                            anchors.fill: parent
                            anchors.margins: 6
                            clip: true
                            contentWidth: availableWidth
                            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

                            ColumnLayout {
                                width: Math.max(0, catScroll.availableWidth)
                                spacing: 3

                                Repeater {
                                    model: ApplicationService.categories

                                    Rectangle {
                                        id: catItem
                                        required property var modelData
                                        readonly property bool isCurrent: launcherWin.selectedCategory === modelData.id
                                        readonly property string catLabel: modelData.nameKey ? I18n.tr(modelData.nameKey) : modelData.name
                                        Layout.fillWidth: true
                                        implicitHeight: 34
                                        radius: Theme.radiusSmall
                                        color: catItem.isCurrent
                                            ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.22 : 0.14)
                                            : (catMouse.pressed ? Theme.pressFill : (catMouse.containsMouse ? Theme.hoverFill : "transparent"))
                                        border.width: catItem.isCurrent ? 1 : 0
                                        border.color: Theme.alpha(Theme.primary, 0.48)
                                        Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }

                                        // Subtle active indicator pill matching Settings navigation
                                        Rectangle {
                                            visible: catItem.isCurrent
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
                                            anchors.leftMargin: 11
                                            anchors.rightMargin: 10
                                            spacing: 9

                                            SvgIcon {
                                                Layout.preferredWidth: 16
                                                Layout.preferredHeight: 16
                                                Layout.alignment: Qt.AlignVCenter
                                                icon: catItem.modelData.icon || "folder"
                                                size: 16
                                                color: catItem.isCurrent ? Theme.primary : Theme.foregroundMuted
                                            }

                                            Text {
                                                Layout.fillWidth: true
                                                Layout.minimumWidth: 0
                                                Layout.alignment: Qt.AlignVCenter
                                                text: catItem.catLabel
                                                color: catItem.isCurrent ? Theme.foreground : Theme.alpha(Theme.foreground, 0.84)
                                                font.family: Theme.fontFamily
                                                font.pixelSize: Theme.fontSizeSmall + 1
                                                font.weight: catItem.isCurrent ? Font.DemiBold : Font.Medium
                                                elide: Text.ElideRight
                                                maximumLineCount: 1
                                            }
                                        }

                                        MouseArea {
                                            id: catMouse
                                            anchors.fill: parent
                                            hoverEnabled: true
                                            cursorShape: Qt.PointingHandCursor
                                            onClicked: {
                                                launcherWin.selectedCategory = catItem.modelData.id;
                                                searchInput.forceActiveFocus();
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }

                    // Applications Grid Container
                    Item {
                        id: gridContainer
                        Layout.fillWidth: true
                        Layout.fillHeight: true

                        GridView {
                            id: appGrid
                            anchors.fill: parent
                            anchors.rightMargin: gridScrollBar.visible ? 8 : 0
                            readonly property var gridMetrics: LauncherGeometry.computeGridMetrics(
                                appGrid.width,
                                launcherWin.layoutSpec.tileMinWidth,
                                launcherWin.layoutSpec.tileHeight
                            )
                            cellWidth: gridMetrics.cellWidth
                            cellHeight: gridMetrics.cellHeight
                            clip: true
                            boundsBehavior: Flickable.StopAtBounds
                            model: launcherWin.searchResults

                            ScrollBar.vertical: ScrollBar {
                                id: gridScrollBar
                                policy: appGrid.contentHeight > appGrid.height ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff
                            }

                            delegate: Item {
                                required property var modelData
                                required property int index
                                width: appGrid.cellWidth
                                height: appGrid.cellHeight

                                AppGridItem {
                                    anchors.fill: parent
                                    anchors.margins: 4
                                    app: parent.modelData
                                    iconSize: launcherWin.layoutSpec.iconSize
                                    isSelected: parent.index === launcherWin.selectedIndex
                                    onLaunched: launcherWin.closeLauncher()
                                }
                            }
                        }

                        // Empty search state
                        ColumnLayout {
                            anchors.centerIn: parent
                            visible: launcherWin.searchResults.length === 0
                            spacing: 6
                            width: Math.min(parent.width - 32, 320)

                            SvgIcon {
                                Layout.alignment: Qt.AlignHCenter
                                icon: "edit-find"
                                size: 30
                                color: Theme.foregroundMuted
                            }

                            Text {
                                Layout.alignment: Qt.AlignHCenter
                                text: I18n.tr("launcher.noMatches")
                                color: Theme.foreground
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeMedium
                                font.weight: Font.DemiBold
                            }

                            Text {
                                Layout.alignment: Qt.AlignHCenter
                                Layout.fillWidth: true
                                horizontalAlignment: Text.AlignHCenter
                                wrapMode: Text.Wrap
                                text: I18n.tr("launcher.noMatchesHint")
                                color: Theme.foregroundMuted
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeCaption
                            }
                        }
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 1
                    color: Theme.divider
                }

                // Footer / Count + Hint + Session Actions Row
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Text {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        elide: Text.ElideRight
                        text: I18n.trn("launcher.countOne", "launcher.countMany", launcherWin.searchResults.length)
                            + "  •  " + I18n.tr("launcher.footerHint")
                        color: Theme.foregroundMuted
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeCaption
                    }

                    RowLayout {
                        spacing: 6

                        IconButton {
                            icon: "system-lock-screen"
                            tooltip: I18n.tr("session.lock")
                            size: 32
                            radius: Theme.radiusMedium
                            backgroundColor: Theme.subtleFill
                            onClicked: launcherWin.dispatchSessionAction("lock")
                        }

                        IconButton {
                            icon: "system-log-out"
                            tooltip: I18n.tr("session.logout")
                            size: 32
                            radius: Theme.radiusMedium
                            backgroundColor: Theme.subtleFill
                            onClicked: launcherWin.dispatchSessionAction("logout")
                        }

                        IconButton {
                            icon: "system-reboot"
                            tooltip: I18n.tr("session.reboot")
                            size: 32
                            radius: Theme.radiusMedium
                            backgroundColor: Theme.alpha(Theme.warning, 0.13)
                            hoverColor: Theme.alpha(Theme.warning, 0.24)
                            iconColor: Theme.warning
                            onClicked: launcherWin.dispatchSessionAction("reboot")
                        }

                        IconButton {
                            icon: "system-shutdown"
                            tooltip: I18n.tr("session.shutdown")
                            size: 32
                            radius: Theme.radiusMedium
                            backgroundColor: Theme.alpha(Theme.error, 0.14)
                            hoverColor: Theme.alpha(Theme.error, 0.25)
                            iconColor: Theme.error
                            onClicked: launcherWin.dispatchSessionAction("shutdown")
                        }
                    }
                }
            }
        }
    }
}
