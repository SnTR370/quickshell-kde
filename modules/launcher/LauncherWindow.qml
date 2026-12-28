import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import Quickshell
import Quickshell.Wayland
import "../../services"
import "../../components"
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
        visible: ConfigService.launcherVisible && ConfigService.launcherScreenName !== "" && modelData.name === ConfigService.launcherScreenName
        color: "transparent"

        // Bounded centered desktop popup (0 anchors -> KWin centers inside the
        // usable work area on the invoking display). No 4-edge fullscreen
        // stretch and no invisible backdrop scrim trapping outside clicks.
        anchors {
            top: false
            bottom: false
            left: false
            right: false
        }

        implicitWidth: Math.min(760, Math.max(460, Math.round((modelData && modelData.width > 0 ? modelData.width : 1280) - 48)))
        implicitHeight: Math.min(540, Math.max(360, Math.round((modelData && modelData.height > 0 ? modelData.height : 800) - 96)))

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
        }
        onVisibleChanged: {
            if (launcherWin.visible) {
                launcherWin._hadWindowFocus = false;
                launcherWin._initialDesktopId = KWinService.currentDesktopId;
                launcherWin.selectedIndex = 0;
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
            color: Theme.alpha(Theme.background, Theme.popupOpacity)
            border.color: Theme.glassBorder
            border.width: 1
            Keys.onEscapePressed: launcherWin.closeLauncher()
            opacity: (Theme.reducedMotion || launcherWin._entered) ? 1.0 : 0.01
            scale: (Theme.reducedMotion || launcherWin._entered) ? 1.0 : 0.97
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
                anchors.margins: 18
                spacing: 14

                // Search Bar Row
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10

                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: 44
                        radius: Theme.radiusMedium
                        color: Theme.subtleFill
                        border.width: 1
                        border.color: searchInput.activeFocus ? Theme.alpha(Theme.primary, 0.72) : Theme.glassBorder
                        Behavior on border.color { ColorAnimation { duration: Theme.animDurationFast } }

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 14
                            anchors.rightMargin: 10
                            spacing: 10

                            SvgIcon {
                                icon: "search"
                                size: 18
                                color: searchInput.activeFocus ? Theme.primary : Theme.foregroundMuted
                            }

                            TextInput {
                                id: searchInput
                                Layout.fillWidth: true
                                color: Theme.foreground
                                selectionColor: Theme.alpha(Theme.primary, 0.35)
                                selectedTextColor: Theme.foreground
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeMedium + 2
                                selectByMouse: true
                                focus: launcherWin.visible
                                onTextChanged: launcherWin.selectedIndex = 0

                                Text {
                                    text: "Search applications..."
                                    color: Theme.foregroundMuted
                                    font.family: Theme.fontFamily
                                    font.pixelSize: Theme.fontSizeMedium + 2
                                    visible: searchInput.text.length === 0
                                }

                                Keys.onEscapePressed: launcherWin.closeLauncher()
                                Keys.onReturnPressed: launcherWin.launchSelected()
                                Keys.onEnterPressed: launcherWin.launchSelected()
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
                                    const cols = Math.max(1, Math.floor(appGrid.width / appGrid.cellWidth));
                                    launcherWin.moveSelection(cols);
                                    event.accepted = true;
                                }
                                Keys.onUpPressed: event => {
                                    const cols = Math.max(1, Math.floor(appGrid.width / appGrid.cellWidth));
                                    launcherWin.moveSelection(-cols);
                                    event.accepted = true;
                                }
                            }

                            IconButton {
                                size: 28
                                radius: 14
                                backgroundColor: Theme.subtleFill
                                icon: "edit-clear"
                                iconSize: 14
                                visible: searchInput.text.length > 0
                                onClicked: searchInput.text = ""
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
                        tooltip: "Close (Esc)"
                        onClicked: launcherWin.closeLauncher()
                    }
                }

                // Main Content (Clean Category Sidebar + Hairline Divider + App Grid)
                RowLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 12

                    // Category Sidebar (tonal glass strip without heavy nested card border)
                    Rectangle {
                        Layout.preferredWidth: 168
                        Layout.fillHeight: true
                        radius: Theme.radiusMedium
                        color: Theme.subtleFill
                        border.width: 0

                        ScrollView {
                            id: catScroll
                            anchors.fill: parent
                            anchors.margins: 6
                            clip: true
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
                                        Layout.fillWidth: true
                                        implicitHeight: 34
                                        radius: Theme.radiusSmall
                                        color: catItem.isCurrent
                                            ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.22 : 0.14)
                                            : (catMouse.pressed ? Theme.pressFill : (catMouse.containsMouse ? Theme.hoverFill : "transparent"))
                                        border.width: catItem.isCurrent ? 1 : 0
                                        border.color: Theme.alpha(Theme.primary, 0.45)
                                        Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }

                                        RowLayout {
                                            anchors.fill: parent
                                            anchors.leftMargin: 10
                                            anchors.rightMargin: 10
                                            spacing: 10

                                            SvgIcon {
                                                Layout.preferredWidth: 16
                                                Layout.preferredHeight: 16
                                                Layout.alignment: Qt.AlignVCenter
                                                icon: catItem.modelData.icon || "folder"
                                                size: 16
                                                color: catItem.isCurrent ? Theme.primary : Theme.foreground
                                            }

                                            Text {
                                                Layout.fillWidth: true
                                                Layout.minimumWidth: 0
                                                Layout.alignment: Qt.AlignVCenter
                                                text: catItem.modelData.name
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

                    Rectangle {
                        Layout.fillHeight: true
                        Layout.preferredWidth: 1
                        Layout.topMargin: 4
                        Layout.bottomMargin: 4
                        color: Theme.divider
                    }

                    // Applications Grid (open translucent surface, no heavy nested card)
                    Item {
                        Layout.fillWidth: true
                        Layout.fillHeight: true

                        GridView {
                            id: appGrid
                            anchors.fill: parent
                            anchors.margins: 4
                            cellWidth: 114
                            cellHeight: 116
                            clip: true
                            model: launcherWin.searchResults

                            delegate: AppGridItem {
                                required property var modelData
                                required property int index
                                width: appGrid.cellWidth - 8
                                height: appGrid.cellHeight - 8
                                app: modelData
                                isSelected: index === launcherWin.selectedIndex
                                onLaunched: launcherWin.closeLauncher()
                            }
                        }

                        // Empty search state
                        ColumnLayout {
                            anchors.centerIn: parent
                            visible: launcherWin.searchResults.length === 0
                            spacing: 6

                            SvgIcon {
                                Layout.alignment: Qt.AlignHCenter
                                icon: "edit-find"
                                size: 28
                                color: Theme.foregroundMuted
                            }

                            Text {
                                Layout.alignment: Qt.AlignHCenter
                                text: "No matching applications"
                                color: Theme.foregroundMuted
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeMedium
                            }
                        }
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 1
                    color: Theme.divider
                }

                // Footer / Power session row
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Text {
                        text: launcherWin.searchResults.length + (launcherWin.searchResults.length === 1 ? " application" : " applications") + "  •  Enter to launch, Right-click to pin"
                        color: Theme.foregroundMuted
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeCaption
                    }

                    Item { Layout.fillWidth: true }

                    IconButton {
                        icon: "system-lock-screen"
                        tooltip: "Lock Screen"
                        size: 32
                        radius: Theme.radiusMedium
                        backgroundColor: Theme.subtleFill
                        onClicked: launcherWin.dispatchSessionAction("lock")
                    }

                    IconButton {
                        icon: "system-log-out"
                        tooltip: "Log Out"
                        size: 32
                        radius: Theme.radiusMedium
                        backgroundColor: Theme.subtleFill
                        onClicked: launcherWin.dispatchSessionAction("logout")
                    }

                    IconButton {
                        icon: "system-reboot"
                        tooltip: "Restart"
                        size: 32
                        radius: Theme.radiusMedium
                        backgroundColor: Theme.alpha(Theme.warning, 0.13)
                        hoverColor: Theme.alpha(Theme.warning, 0.24)
                        iconColor: Theme.warning
                        onClicked: launcherWin.dispatchSessionAction("reboot")
                    }

                    IconButton {
                        icon: "system-shutdown"
                        tooltip: "Shut Down"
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
