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
