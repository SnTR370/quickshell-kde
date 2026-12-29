import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland
import "../../services"
import "../../components"
import "../../services/core/ScreenGuard.js" as ScreenGuard
import "."
import "BarLayout.js" as BarLayout

Variants {
    id: root

    model: Quickshell.screens

    Component { id: modLauncher; LauncherButton {} }
    Component { id: modWorkspaces; WorkspacesModule {} }
    Component { id: modClock; ClockModule {} }
    Component { id: modMedia; MediaModule {} }
    Component { id: modTray; TrayModule {} }
    Component { id: modNetwork; NetworkModule {} }
    Component { id: modBattery; BatteryModule {} }
    Component { id: modAudio; AudioModule {} }
    Component { id: modBrightness; BrightnessModule {} }
    Component { id: modNotifications; NotificationsModule {} }
    Component { id: modControlCenter; ControlCenterButton {} }
    Component { id: modPower; PowerButton {} }

    function getModuleComponent(name) {
        switch (name) {
            case "launcher": return modLauncher;
            case "workspaces": return modWorkspaces;
            case "clock": return modClock;
            case "media": return modMedia;
            case "tray": return modTray;
            case "network": return modNetwork;
            case "battery": return modBattery;
            case "audio": return modAudio;
            case "brightness": return modBrightness;
            case "notifications": return modNotifications;
            case "controlcenter": return modControlCenter;
            case "power": return modPower;
            default: return null;
        }
    }

    PanelWindow {
        id: barWindow
        required property var modelData

        screen: modelData
        color: "transparent"
        readonly property bool hasValidScreen: ScreenGuard.isLiveScreen(modelData, Quickshell.screens)
        visible: ConfigService.barEnabled && barWindow.hasValidScreen && ConfigService.isScreenAllowed(modelData, ConfigService.barMonitors)

        readonly property string edge: ConfigService.barEdge
        readonly property bool isVertical: edge === "left" || edge === "right"
        readonly property bool isFloating: ConfigService.barFloating
        readonly property int offset: isFloating ? ConfigService.barEdgeOffset : 0
        readonly property int expectedExclusiveZone: barWindow.visible
            ? BarLayout.barExclusiveZone(ConfigService.barHeight, barWindow.isFloating, barWindow.offset, ConfigService.barReserveSpace)
            : 0
        property var activePopupItem: null

        onVisibleChanged: {
            if (!barWindow.visible) {
                barWindow.activePopupItem = null;
            }
        }

        Connections {
            target: ConfigService
            function onLauncherVisibleChanged() {
                if (ConfigService.launcherVisible) barWindow.activePopupItem = null;
            }
            function onSettingsVisibleChanged() {
                if (ConfigService.settingsVisible) barWindow.activePopupItem = null;
            }
        }

        readonly property var surfaceMargins: BarLayout.barSurfaceMargins(barWindow.edge, barWindow.isFloating, barWindow.offset)

        anchors {
            top: barWindow.isVertical || barWindow.edge === "top"
            bottom: barWindow.isVertical || barWindow.edge === "bottom"
            left: !barWindow.isVertical || barWindow.edge === "left"
            right: !barWindow.isVertical || barWindow.edge === "right"
        }

        // Keep PanelWindow flush to the physical screen edge (margins = 0) and
        // inset barSurface inside it, mirroring Dock.qml. Binding exclusionMode
        // declaratively to Auto vs Ignore (without writing exclusiveZone) lets
        // Quickshell's WlrLayershell::updateAutoExclusion() commit the exact
        // barWindowThickness strut on initial surface map and every resize in
        // Reserve Space mode, while switching cleanly to set_exclusive_zone(-1)
        // (0 strut, physical-edge anchored) in Overlay mode or when hidden.
        // The input mask stays bound to barSurface so floating margins pass
        // pointer events straight through.
        margins {
            top: 0
            bottom: 0
            left: 0
            right: 0
        }

        implicitHeight: barWindow.isVertical ? 0 : BarLayout.barWindowThickness(ConfigService.barHeight, barWindow.isFloating, barWindow.offset)
        implicitWidth: barWindow.isVertical ? BarLayout.barWindowThickness(ConfigService.barHeight, barWindow.isFloating, barWindow.offset) : 0
        exclusionMode: BarLayout.barExclusionMode(barWindow.visible, ConfigService.barReserveSpace) === "auto"
            ? ExclusionMode.Auto
            : ExclusionMode.Ignore

        WlrLayershell.layer: WlrLayer.Top
        WlrLayershell.namespace: "quickshell:bar"

        BackgroundEffect.blurRegion: Region {
            item: (ConfigService.blurEnabled && barWindow.visible) ? barSurface : null
            radius: barWindow.isFloating ? Theme.radiusMedium : 0
        }

        mask: Region {
            item: barSurface
        }

        Surface {
            id: barSurface
            anchors.fill: parent
            anchors.topMargin: barWindow.surfaceMargins.top
            anchors.bottomMargin: barWindow.surfaceMargins.bottom
            anchors.leftMargin: barWindow.surfaceMargins.left
            anchors.rightMargin: barWindow.surfaceMargins.right
            elevation: barWindow.isFloating ? 2 : 0
            radius: barWindow.isFloating ? Theme.radiusMedium : 0
            borderVisible: barWindow.isFloating
            color: Theme.glassSurfaceColor(ConfigService.barOpacity)

            // Subtle screen-facing hairline divider in attached mode so the bar
            // separates cleanly from maximized windows without adding borders.
            Rectangle {
                visible: !barWindow.isFloating
                anchors.bottom: barWindow.edge === "top" ? parent.bottom : undefined
                anchors.top: barWindow.edge === "bottom" ? parent.top : undefined
                anchors.right: barWindow.edge === "left" ? parent.right : (!barWindow.isVertical ? parent.right : undefined)
                anchors.left: barWindow.edge === "right" ? parent.left : (!barWindow.isVertical ? parent.left : undefined)
                height: barWindow.isVertical ? parent.height : 1
                width: barWindow.isVertical ? 1 : parent.width
                color: Theme.divider
                z: 50
            }

            // Horizontal Bar Layout
            Item {
                id: horizontalLayout
                visible: !barWindow.isVertical
                anchors.fill: parent
                anchors.leftMargin: BarStyle.edgePadding
                anchors.rightMargin: BarStyle.edgePadding

                // Left Section
                RowLayout {
                    id: leftSection
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    height: parent.height
                    spacing: BarStyle.moduleSpacing

                    Repeater {
                        model: ConfigService.visibleBarLeft
                        Loader {
                            required property var modelData
                            sourceComponent: root.getModuleComponent(modelData)
                            Layout.alignment: Qt.AlignVCenter
                            Layout.fillHeight: true
                            onLoaded: {
                                if (item && item.hasOwnProperty("barWindowRef")) item.barWindowRef = barWindow;
                                if (item && item.hasOwnProperty("surfaceEdge")) item.surfaceEdge = Qt.binding(() => barWindow.edge);
                            }
                            Connections {
                                target: item
                                ignoreUnknownSignals: true
                                function onPopupOpenChanged() {
                                    if (item.popupOpen) {
                                        barWindow.activePopupItem = item;
                                    } else if (barWindow.activePopupItem === item) {
                                        barWindow.activePopupItem = null;
                                    }
                                }
                            }
                            Connections {
                                target: barWindow
                                function onActivePopupItemChanged() {
                                    if (item && item.hasOwnProperty("popupOpen") && barWindow.activePopupItem !== item && item.popupOpen) {
                                        item.popupOpen = false;
                                    }
                                }
                            }
                        }
                    }
                }

                // Center Section: pinned to the output midpoint. BarLayout.js
                // only shifts it when edge content would physically collide.
                RowLayout {
                    id: centerSection
                    y: 0
                    height: parent.height
                    x: BarLayout.centerAxis(parent.width, implicitWidth,
                                            leftSection.implicitWidth, rightSection.implicitWidth,
                                            BarStyle.sectionSpacing)
                    Behavior on x { NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing } }
                    spacing: BarStyle.moduleSpacing

                    Repeater {
                        model: ConfigService.visibleBarCenter
                        Loader {
                            required property var modelData
                            sourceComponent: root.getModuleComponent(modelData)
                            Layout.alignment: Qt.AlignVCenter
                            Layout.fillHeight: true
                            onLoaded: {
                                if (item && item.hasOwnProperty("barWindowRef")) item.barWindowRef = barWindow;
                                if (item && item.hasOwnProperty("surfaceEdge")) item.surfaceEdge = Qt.binding(() => barWindow.edge);
                            }
                            Connections {
                                target: item
                                ignoreUnknownSignals: true
                                function onPopupOpenChanged() {
                                    if (item.popupOpen) {
                                        barWindow.activePopupItem = item;
                                    } else if (barWindow.activePopupItem === item) {
                                        barWindow.activePopupItem = null;
                                    }
                                }
                            }
                            Connections {
                                target: barWindow
                                function onActivePopupItemChanged() {
                                    if (item && item.hasOwnProperty("popupOpen") && barWindow.activePopupItem !== item && item.popupOpen) {
                                        item.popupOpen = false;
                                    }
                                }
                            }
                        }
                    }
                }

                // Right Section
                RowLayout {
                    id: rightSection
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    height: parent.height
                    spacing: BarStyle.moduleSpacing

                    Repeater {
                        model: ConfigService.visibleBarRight
                        Loader {
                            required property var modelData
                            sourceComponent: root.getModuleComponent(modelData)
                            Layout.alignment: Qt.AlignVCenter
                            Layout.fillHeight: true
                            onLoaded: {
                                if (item && item.hasOwnProperty("barWindowRef")) item.barWindowRef = barWindow;
                                if (item && item.hasOwnProperty("surfaceEdge")) item.surfaceEdge = Qt.binding(() => barWindow.edge);
                            }
                            Connections {
                                target: item
                                ignoreUnknownSignals: true
                                function onPopupOpenChanged() {
                                    if (item.popupOpen) {
                                        barWindow.activePopupItem = item;
                                    } else if (barWindow.activePopupItem === item) {
                                        barWindow.activePopupItem = null;
                                    }
                                }
                            }
                            Connections {
                                target: barWindow
                                function onActivePopupItemChanged() {
                                    if (item && item.hasOwnProperty("popupOpen") && barWindow.activePopupItem !== item && item.popupOpen) {
                                        item.popupOpen = false;
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // Vertical Bar Layout
            Item {
                id: verticalLayout
                visible: barWindow.isVertical
                anchors.fill: parent
                anchors.topMargin: BarStyle.edgePadding
                anchors.bottomMargin: BarStyle.edgePadding

                // Top Section
                ColumnLayout {
                    id: topSection
                    anchors.top: parent.top
                    width: parent.width
                    spacing: BarStyle.moduleSpacing

                    Repeater {
                        model: ConfigService.visibleBarLeft
                        Loader {
                            required property var modelData
                            sourceComponent: root.getModuleComponent(modelData)
                            Layout.alignment: Qt.AlignHCenter
                            Layout.fillWidth: true
                            onLoaded: {
                                if (item && item.hasOwnProperty("barWindowRef")) item.barWindowRef = barWindow;
                                if (item && item.hasOwnProperty("surfaceEdge")) item.surfaceEdge = Qt.binding(() => barWindow.edge);
                            }
                            Connections {
                                target: item
                                ignoreUnknownSignals: true
                                function onPopupOpenChanged() {
                                    if (item.popupOpen) {
                                        barWindow.activePopupItem = item;
                                    } else if (barWindow.activePopupItem === item) {
                                        barWindow.activePopupItem = null;
                                    }
                                }
                            }
                            Connections {
                                target: barWindow
                                function onActivePopupItemChanged() {
                                    if (item && item.hasOwnProperty("popupOpen") && barWindow.activePopupItem !== item && item.popupOpen) {
                                        item.popupOpen = false;
                                    }
                                }
                            }
                        }
                    }
                }

                // Center Section: same collision rule on the vertical axis.
                ColumnLayout {
                    id: centerSectionV
                    width: parent.width
                    y: BarLayout.centerAxis(parent.height, implicitHeight,
                                            topSection.implicitHeight, bottomSection.implicitHeight,
                                            BarStyle.sectionSpacing)
                    Behavior on y { NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing } }
                    spacing: BarStyle.moduleSpacing

                    Repeater {
                        model: ConfigService.visibleBarCenter
                        Loader {
                            required property var modelData
                            sourceComponent: root.getModuleComponent(modelData)
                            Layout.alignment: Qt.AlignHCenter
                            Layout.fillWidth: true
                            onLoaded: {
                                if (item && item.hasOwnProperty("barWindowRef")) item.barWindowRef = barWindow;
                                if (item && item.hasOwnProperty("surfaceEdge")) item.surfaceEdge = Qt.binding(() => barWindow.edge);
                            }
                            Connections {
                                target: item
                                ignoreUnknownSignals: true
                                function onPopupOpenChanged() {
                                    if (item.popupOpen) {
                                        barWindow.activePopupItem = item;
                                    } else if (barWindow.activePopupItem === item) {
                                        barWindow.activePopupItem = null;
                                    }
                                }
                            }
                            Connections {
                                target: barWindow
                                function onActivePopupItemChanged() {
                                    if (item && item.hasOwnProperty("popupOpen") && barWindow.activePopupItem !== item && item.popupOpen) {
                                        item.popupOpen = false;
                                    }
                                }
                            }
                        }
                    }
                }

                // Bottom Section
                ColumnLayout {
                    id: bottomSection
                    anchors.bottom: parent.bottom
                    width: parent.width
                    spacing: BarStyle.moduleSpacing

                    Repeater {
                        model: ConfigService.visibleBarRight
                        Loader {
                            required property var modelData
                            sourceComponent: root.getModuleComponent(modelData)
                            Layout.alignment: Qt.AlignHCenter
                            Layout.fillWidth: true
                            onLoaded: {
                                if (item && item.hasOwnProperty("barWindowRef")) item.barWindowRef = barWindow;
                                if (item && item.hasOwnProperty("surfaceEdge")) item.surfaceEdge = Qt.binding(() => barWindow.edge);
                            }
                            Connections {
                                target: item
                                ignoreUnknownSignals: true
                                function onPopupOpenChanged() {
                                    if (item.popupOpen) {
                                        barWindow.activePopupItem = item;
                                    } else if (barWindow.activePopupItem === item) {
                                        barWindow.activePopupItem = null;
                                    }
                                }
                            }
                            Connections {
                                target: barWindow
                                function onActivePopupItemChanged() {
                                    if (item && item.hasOwnProperty("popupOpen") && barWindow.activePopupItem !== item && item.popupOpen) {
                                        item.popupOpen = false;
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
