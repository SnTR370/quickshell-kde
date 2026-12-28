import QtQuick
import Quickshell
import Quickshell.Widgets
import "../services"
import "IconResolver.js" as IconResolver

Item {
    id: root

    property string icon: ""
    property string fallbackIcon: ""
    property color color: Theme.foreground
    property real size: 20

    implicitWidth: size
    implicitHeight: size
    width: size
    height: size

    readonly property bool hasScheme: icon.indexOf("://") !== -1 || icon.startsWith("qspixmap:")
    readonly property bool isPath: icon.startsWith("/")

    readonly property string resolvedSource: IconResolver.resolveSource(
        root.icon,
        root.fallbackIcon,
        function(name) { return Quickshell.iconPath(name, true); },
        function(name, fb) { return Quickshell.iconPath(name, fb); }
    )

    readonly property string fallbackSource: IconResolver.formatDirectIcon(root.fallbackIcon)

    IconImage {
        id: iconImg
        anchors.fill: parent
        source: root.resolvedSource
        visible: root.resolvedSource.length > 0 && status === Image.Ready
    }

    // Secondary fallback when a file:// or dynamic SNI pixmap source fails at
    // load time with Image.Error.
    IconImage {
        id: fallbackImg
        anchors.fill: parent
        source: (!iconImg.visible && root.fallbackSource.length > 0 && (root.resolvedSource.length === 0 || iconImg.status === Image.Error))
            ? root.fallbackSource
            : ""
        visible: !iconImg.visible && status === Image.Ready
    }

    // Text fallback if icon image fails or if icon is a short text/nerd-font glyph
    Text {
        anchors.centerIn: parent
        visible: !iconImg.visible && !fallbackImg.visible && root.icon.length > 0 && root.icon.length <= 4
        text: root.icon
        color: root.color
        font.pixelSize: root.size * 0.8
        font.family: Theme.fontFamilyMono
    }
}
