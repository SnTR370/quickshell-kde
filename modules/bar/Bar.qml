import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland
import "../../services"
import "../../components"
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
        visible: ConfigService.barEnabled && ConfigService.isScreenAllowed(modelData, ConfigService.barMonitors)

        readonly property string edge: ConfigService.barEdge
        readonly property bool isVertical: edge === "left" || edge === "right"
        readonly property bool isFloating: ConfigService.barFloating
        readonly property int offset: isFloating ? ConfigService.barEdgeOffset : 0
        property var activePopupItem: null

        function _applyExclusionPolicy() {
            const zone = barWindow.visible ? BarLayout.barExclusiveZone(ConfigService.barHeight, barWindow.isFloating, barWindow.offset, ConfigService.barReserveSpace) : 0;
            const mode = BarLayout.barExclusionMode(barWindow.visible, ConfigService.barReserveSpace);
            if (mode === "normal" && zone > 0) {
                // Reserved workspace mode: stack cleanly with any existing
                // panels and reserve the exact bar footprint (including any
                // floating gap, zero margin double-counting).
                barWindow.exclusionMode = ExclusionMode.Normal;
                barWindow.exclusiveZone = zone;
            } else {
                // Intentional overlay / hidden bar: Quickshell 0.3.2 resets
                // exclusionMode back to Normal whenever exclusiveZone is set,
                // so zero exclusiveZone FIRST, then switch to Ignore so KWin
                // reserves 0 px AND anchors strictly to the physical edge.
                barWindow.exclusiveZone = 0;
                barWindow.exclusionMode = ExclusionMode.Ignore;
            }
        }

        Component.onCompleted: barWindow._applyExclusionPolicy()

        onVisibleChanged: {
            if (!barWindow.visible) {
                barWindow.activePopupItem = null;
            }
            barWindow._applyExclusionPolicy();
        }
        onEdgeChanged: barWindow._applyExclusionPolicy()
        onIsFloatingChanged: barWindow._applyExclusionPolicy()
        onOffsetChanged: barWindow._applyExclusionPolicy()
        onImplicitWidthChanged: barWindow._applyExclusionPolicy()
        onImplicitHeightChanged: barWindow._applyExclusionPolicy()

        Connections {
            target: ConfigService
            function onLauncherVisibleChanged() {
                if (ConfigService.launcherVisible) barWindow.activePopupItem = null;
            }
            function onSettingsVisibleChanged() {
                if (ConfigService.settingsVisible) barWindow.activePopupItem = null;
            }
            function onBarReserveSpaceChanged() {
                barWindow._applyExclusionPolicy();
            }
            function onBarHeightChanged() {
                barWindow._applyExclusionPolicy();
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
        // inset barSurface inside it, mirroring Dock.qml. _applyExclusionPolicy()
        // explicitly manages ExclusionMode.Normal (reserved work area) vs
        // ExclusionMode.Ignore (physical-edge intentional overlay) so floating
        // appearance never implies overlay behavior and margins are never
        // double-counted with struts. The input mask stays bound to barSurface
        // so the floating gap passes clicks straight through.
        margins {
            top: 0
            bottom: 0
            left: 0
            right: 0
        }

        implicitHeight: barWindow.isVertical ? 0 : BarLayout.barWindowThickness(ConfigService.barHeight, barWindow.isFloating, barWindow.offset)
        implicitWidth: barWindow.isVertical ? BarLayout.barWindowThickness(ConfigService.barHeight, barWindow.isFloating, barWindow.offset) : 0
        exclusionMode: ExclusionMode.Normal
        exclusiveZone: 0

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
            color: Theme.alpha(Theme.background, ConfigService.barOpacity)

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
                        model: ConfigService.barLeft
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
                        model: ConfigService.barCenter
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
                        model: ConfigService.barRight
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
                        model: ConfigService.barLeft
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
                        model: ConfigService.barCenter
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
                        model: ConfigService.barRight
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
