import QtQuick
import "../services"

Rectangle {
    id: root

    property real elevation: 1
    property bool borderVisible: true

    color: Theme.alpha(Theme.surface, Theme.barOpacity)
    radius: Theme.radiusMedium
    border.color: Theme.glassBorder
    border.width: borderVisible ? 1 : 0

    // Subtle top-to-bottom optical sheen on elevated translucent glass surfaces
    // (pure Qt Quick Gradient, zero shader cost) for material depth over any
    // wallpaper without muddy gradients or heavy box borders.
    Rectangle {
        id: glassSheen
        anchors.fill: parent
        anchors.margins: root.borderVisible ? 1 : 0
        radius: Math.max(0, root.radius - (root.borderVisible ? 1 : 0))
        visible: root.elevation >= 1 && root.width > 4 && root.height > 4
        gradient: Gradient {
            GradientStop { position: 0.0; color: Theme.glassSheenTop }
            GradientStop { position: 0.36; color: "transparent" }
            GradientStop { position: 1.0; color: Theme.glassSheenBottom }
        }
        z: 99
    }

    // Subtle 1px inner specular highlight on elevated bordered glass surfaces.
    // Lightweight rectangle outline (no shader pass) that gives floating bars,
    // docks, and popups crisp edge definition in both dark and light themes.
    Rectangle {
        id: innerRim
        anchors.fill: parent
        anchors.margins: 1
        radius: Math.max(0, root.radius - 1)
        color: "transparent"
        border.width: 1
        border.color: Theme.glassHighlight
        visible: root.borderVisible && root.elevation >= 1 && root.width > 4 && root.height > 4
        z: 100
    }

    Behavior on color { ColorAnimation { duration: Theme.animDurationNormal } }
    Behavior on border.color { ColorAnimation { duration: Theme.animDurationNormal } }
}
