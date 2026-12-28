import QtQuick
import Quickshell
import Quickshell.Wayland
import "../services"
import "TooltipGeometry.js" as TooltipGeometry

Item {
    id: root

    property string text: ""
    property bool show: false
    property var parentWindow: null
    property Item anchorItem: null
    property string edge: "bottom"
    property int offset: 4

    // Logical-pixel ceiling for this output. PopupWindow sizes are logical,
    // so fractional display scaling is applied by the compositor without
    // changing this budget. The margin keeps a sliding tooltip off the edge.
    readonly property int _maxPopupWidth: TooltipGeometry.maxPopupWidth(
        (root.parentWindow && root.parentWindow.screen) ? root.parentWindow.screen.width : 0,
        8, 360)

    // Suppress sibling tooltip PopupWindows while another window owns a
    // grabbing xdg_popup so QtWayland never creates a non-child popup
    // alongside an active popup grab.
    readonly property bool _allowedByPopupGrab: PopupService.canShowTooltip(root.parentWindow)

    // When parentWindow is provided, render as an unclipped Wayland PopupWindow (Qt::ToolTip)
    Loader {
        id: popupLoader
        active: root.parentWindow !== null && root.show && root.text.length > 0 && root._allowedByPopupGrab
        sourceComponent: PopupWindow {
            id: pop
            // Quickshell PopupWindow defaults to a 100x100 window. Bind its
            // implicit size to the bubble so the Wayland positioner constrains
            // the real tooltip surface instead of a 100x100 placeholder.
            implicitWidth: popupBubble.width
            implicitHeight: popupBubble.height
            anchor.window: root.parentWindow
            anchor.item: root.anchorItem || root.parent
            anchor.edges: {
                switch (root.edge) {
                    case "top": return Edges.Bottom;
                    case "bottom": return Edges.Top;
                    case "left": return Edges.Right;
                    case "right": return Edges.Left;
                    default: return Edges.Top;
                }
            }
            anchor.gravity: {
                switch (root.edge) {
                    case "top": return Edges.Bottom;
                    case "bottom": return Edges.Top;
                    case "left": return Edges.Right;
                    case "right": return Edges.Left;
                    default: return Edges.Top;
                }
            }
            anchor.adjustment: PopupAdjustment.Slide | PopupAdjustment.Flip
            anchor.margins.top: root.edge === "top" ? root.offset : 0
            anchor.margins.bottom: root.edge === "bottom" ? root.offset : 0
            anchor.margins.left: root.edge === "left" ? root.offset : 0
            anchor.margins.right: root.edge === "right" ? root.offset : 0

            visible: root.show && root.text.length > 0 && root._allowedByPopupGrab
            grabFocus: false
            color: "transparent"

            BackgroundEffect.blurRegion: Region {
                item: (ConfigService.blurEnabled && pop.visible) ? popupBubble : null
                radius: popupBubble.radius
            }

            Rectangle {
                id: popupBubble
                width: Math.min(popupLabel.implicitWidth + 16, root._maxPopupWidth)
                height: popupLabel.implicitHeight + 8
                radius: Theme.radiusMedium
                color: Theme.alpha(Theme.card, Math.min(0.96, ConfigService.popupOpacity + 0.08))
                border.color: Theme.glassBorder
                border.width: 1

                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 1
                    radius: Math.max(0, parent.radius - 1)
                    color: "transparent"
                    border.width: 1
                    border.color: Theme.glassHighlight
                }

                Text {
                    id: popupLabel
                    anchors.centerIn: parent
                    width: Math.max(0, Math.min(implicitWidth, popupBubble.width - 16))
                    text: root.text
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                    font.weight: Font.Medium
                    elide: Text.ElideRight
                }
            }
        }
    }

    // Inline fallback when parentWindow is null (e.g. within full application windows)
    Item {
        id: inlineBubbleHost
        visible: root.parentWindow === null && root.show && root.text.length > 0
        anchors.horizontalCenter: parent ? parent.horizontalCenter : undefined
        anchors.bottom: parent ? parent.top : undefined
        anchors.bottomMargin: root.offset
        z: 9999

        Rectangle {
            id: bubble
            anchors.centerIn: parent
            width: Math.min(label.implicitWidth + 16, 360)
            height: label.implicitHeight + 8
            radius: Theme.radiusMedium
            color: Theme.alpha(Theme.card, Math.min(0.96, ConfigService.popupOpacity + 0.08))
            border.color: Theme.glassBorder
            border.width: 1
            opacity: inlineBubbleHost.visible ? 1.0 : 0.0
            scale: (Theme.reducedMotion || inlineBubbleHost.visible) ? 1.0 : 0.92

            Behavior on opacity { NumberAnimation { duration: Theme.animDurationFast } }
            Behavior on scale { NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing } }

            Text {
                id: label
                anchors.centerIn: parent
                width: Math.min(implicitWidth, 344)
                text: root.text
                color: Theme.foreground
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall
                font.weight: Font.Medium
                elide: Text.ElideRight
            }
        }
    }
}
