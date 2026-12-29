import QtQuick
import Quickshell
import Quickshell.Wayland
import "../../services"
import "../../services/core/ScreenGuard.js" as ScreenGuard
import "."

Variants {
    id: root

    model: Quickshell.screens

    PanelWindow {
        id: osdWindow
        required property var modelData

        screen: modelData
        color: "transparent"
        readonly property bool hasValidScreen: ScreenGuard.isLiveScreen(modelData, Quickshell.screens)
        // Disabled by default in KDE Plasma sessions (ConfigService.osdEnabled === false)
        // so Plasma remains the single owner of audio/brightness OSD animations.
        // Preserved as an opt-in standalone fallback when running without Plasma.
        visible: ConfigService.osdEnabled && osdTimer.running && osdWindow.hasValidScreen && KWinService.isTargetOverlayScreen(modelData)

        anchors {
            bottom: true
        }

        margins {
            bottom: 100
        }

        implicitWidth: 240
        implicitHeight: 80
        exclusionMode: ExclusionMode.Normal
        exclusiveZone: 0

        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.namespace: "quickshell:osd"

        BackgroundEffect.blurRegion: Region {
            item: (ConfigService.blurEnabled && osdWindow.visible) ? osdCard : null
            radius: osdCard.radius
        }

        BrightnessOSD {
            id: osdCard
            anchors.centerIn: parent
            visible: osdWindow.visible
            opacity: osdWindow.visible ? 1.0 : 0.0
            scale: (Theme.reducedMotion || osdWindow.visible) ? 1.0 : 0.94

            Behavior on opacity { NumberAnimation { duration: Theme.animDurationFast } }
            Behavior on scale { NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing } }
        }

        Timer {
            id: osdTimer
            interval: 1800
            repeat: false
        }

        Connections {
            target: ConfigService
            function onOsdEnabledChanged() {
                if (!ConfigService.osdEnabled) {
                    osdTimer.stop();
                }
            }
        }

        Connections {
            target: BrightnessService
            function onOsdPulse() {
                if (!ConfigService.osdEnabled) return;
                osdTimer.restart();
            }
        }
    }
}
