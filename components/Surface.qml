import QtQuick
import "../services"

Rectangle {
    id: root

    property real elevation: 1
    property bool borderVisible: true

    color: Theme.glassSurfaceColor(ConfigService.popupOpacity)
    radius: Theme.radiusMedium
    border.color: Theme.glassBorder
    border.width: borderVisible ? 1 : 0

    // Subtle top ambient glass luminosity on elevated floating translucent
    // surfaces (elevation >= 2), scaled to the surface's own background alpha
    // so perceived opacity stays uniform across light/dark themes and matches
    // non-elevated surfaces. Declared first at z: 0 so material lighting always
    // paints strictly BEHIND foreground text, icons, and interactive controls.
    Rectangle {
        id: glassSheen
        anchors.fill: parent
        anchors.margins: root.borderVisible ? 1 : 0
        radius: Math.max(0, root.radius - (root.borderVisible ? 1 : 0))
        visible: root.elevation >= 2 && root.color.a > 0.001 && root.width > 4 && root.height > 4
        gradient: Gradient {
            GradientStop { position: 0.0; color: Theme.glassSheenColor(root.color.a) }
            GradientStop { position: 0.45; color: "transparent" }
        }
        z: 0
    }

    // Restrained 1px inner rim lighting on elevated bordered glass panels,
    // docks, and popups (elevation >= 2), strictly behind interactive content.
    Rectangle {
        id: innerRim
        anchors.fill: parent
        anchors.margins: 1
        radius: Math.max(0, root.radius - 1)
        color: "transparent"
        border.width: 1
        border.color: Theme.glassHighlightColor(root.color.a)
        visible: root.borderVisible && root.elevation >= 2 && root.color.a > 0.001 && root.width > 4 && root.height > 4
        z: 0
    }

    Behavior on color { ColorAnimation { duration: Theme.animDurationNormal } }
    Behavior on border.color { ColorAnimation { duration: Theme.animDurationNormal } }
}
