import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"

Item {
    id: root

    property var app: null
    property bool isSelected: false
    property int iconSize: 42

    signal launched()

    implicitWidth: 104
    implicitHeight: 108

    readonly property bool isPinned: (root.app && root.app.id) ? ApplicationService.isPinned(root.app.id) : false
    readonly property string displayName: (root.app && root.app.name) ? root.app.name : ""
    readonly property string tooltipBody: {
        if (!root.app) return "";
        const n = root.displayName;
        const c = (root.app.comment || "").trim();
        if (c.length > 0 && c.toLowerCase() !== n.toLowerCase()) {
            return n + " — " + c;
        }
        return n;
    }

    Rectangle {
        id: bgRect
        anchors.fill: parent
        radius: Theme.radiusMedium
        color: appMouse.pressed
            ? Theme.pressFill
            : (root.isSelected
                ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.22 : 0.14)
                : (appMouse.containsMouse ? Theme.hoverFill : "transparent"))
        border.width: (root.isSelected || appMouse.containsMouse) ? 1 : 0
        border.color: root.isSelected ? Theme.alpha(Theme.primary, 0.62) : Theme.glassBorder
        scale: Theme.reducedMotion ? 1.0 : (appMouse.pressed ? 0.96 : (appMouse.containsMouse ? 1.02 : 1.0))

        Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }
        Behavior on border.color { ColorAnimation { duration: Theme.animDurationFast } }
        Behavior on scale { NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing } }

        // Subtle pinned-to-dock dot indicator
        Rectangle {
            visible: root.isPinned
            anchors.top: parent.top
            anchors.right: parent.right
            anchors.margins: 7
            width: 6
            height: 6
            radius: 3
            color: Theme.primary
            opacity: 0.92
        }

        ColumnLayout {
            anchors.fill: parent
            anchors.topMargin: 10
            anchors.bottomMargin: 8
            anchors.leftMargin: 6
            anchors.rightMargin: 6
            spacing: 7

            SvgIcon {
                icon: (root.app && root.app.icon) ? root.app.icon : "application-x-executable"
                fallbackIcon: "application-x-executable"
                size: root.iconSize
                Layout.preferredWidth: root.iconSize
                Layout.preferredHeight: root.iconSize
                Layout.alignment: Qt.AlignHCenter
            }

            Text {
                id: nameLabel
                text: root.displayName
                color: Theme.foreground
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall
                font.weight: root.isSelected ? Font.DemiBold : Font.Medium
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignTop
                elide: Text.ElideRight
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumWidth: 0
                maximumLineCount: 2
                wrapMode: Text.WrapAtWordBoundaryOrAnywhere
                lineHeight: 1.15
                clip: true
            }
        }
    }

    Tooltip {
        text: root.tooltipBody
        show: root.tooltipBody.length > 0 && (nameLabel.truncated || (root.app && root.app.comment && root.app.comment.length > 0)) && appMouse.containsMouse && !appMouse.pressed
    }

    MouseArea {
        id: appMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        Accessible.role: Accessible.Button
        Accessible.name: root.displayName

        onClicked: mouse => {
            if (mouse.button === Qt.RightButton) {
                if (root.app) ApplicationService.togglePin(root.app.id);
            } else {
                if (root.app) {
                    ApplicationService.launch(root.app);
                    root.launched();
                }
            }
        }
    }
}
