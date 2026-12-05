import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "."

Surface {
    id: root

    property var barWindowRef: null
    property string surfaceEdge: "top"

    readonly property bool isVertical: surfaceEdge === "left" || surfaceEdge === "right"

    implicitHeight: isVertical ? BarStyle.verticalItemHeight : BarStyle.itemHeight
    implicitWidth: rowLayout.implicitWidth + BarStyle.horizontalPadding
    radius: Theme.radiusSmall
    borderVisible: false
    color: "transparent"

    RowLayout {
        id: rowLayout
        anchors.centerIn: parent
        spacing: Math.max(2, BarStyle.moduleSpacing - 1)

        Repeater {
            model: KWinService.desktops

            Rectangle {
                id: wsItem
                required property var modelData
                required property int index

                implicitWidth: modelData.active ? BarStyle.workspaceActiveWidth : BarStyle.workspaceInactiveWidth
                implicitHeight: BarStyle.workspaceHeight
                radius: Theme.radiusSmall
                color: modelData.active ? Theme.primary : (wsMouse.containsMouse ? Theme.hover : "transparent")

                Behavior on implicitWidth { NumberAnimation { duration: Theme.animDurationFast; easing.type: Easing.OutCubic } }
                Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }

                Text {
                    anchors.centerIn: parent
                    text: String(modelData.index !== undefined ? (modelData.index + 1) : (index + 1))
                    color: modelData.active ? Theme.contrastColor(Theme.primary) : (wsMouse.containsMouse ? Theme.foreground : Theme.foregroundMuted)
                    font.family: Theme.fontFamily
                    font.pixelSize: BarStyle.fontSize
                    font.bold: modelData.active
                }

                MouseArea {
                    id: wsMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        if (modelData.id) {
                            KWinService.setCurrentDesktop(modelData.id);
                        } else {
                            KWinService.setCurrentDesktop(modelData.index !== undefined ? modelData.index : index);
                        }
                    }
                }
            }
        }
    }

    MouseArea {
        anchors.fill: parent
        z: -1
        onWheel: wheel => {
            if (wheel.angleDelta.y > 0) {
                KWinService.previousDesktop();
            } else {
                KWinService.nextDesktop();
            }
        }
    }
}
