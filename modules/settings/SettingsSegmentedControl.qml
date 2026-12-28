import QtQuick
import QtQuick.Layouts
import "../../services"

Rectangle {
    id: root

    // Array of { id, label } objects
    property var options: []
    property string currentId: ""
    property bool fillWidth: false
    property int itemHeight: 30

    signal selected(string optionId)

    Layout.fillWidth: root.fillWidth
    implicitWidth: segRow.implicitWidth + 6
    implicitHeight: root.itemHeight + 6
    radius: Theme.radiusSmall + 2
    color: Theme.alpha(Theme.background, Theme.isDarkTheme ? 0.36 : 0.42)
    border.width: 1
    border.color: Theme.divider

    RowLayout {
        id: segRow
        anchors.fill: parent
        anchors.margins: 3
        spacing: 3

        Repeater {
            model: root.options

            Rectangle {
                id: segBtn
                required property var modelData
                readonly property bool isSelected: root.currentId === modelData.id

                Layout.fillWidth: root.fillWidth
                implicitWidth: segLabel.implicitWidth + 18
                implicitHeight: root.itemHeight
                radius: Theme.radiusSmall
                color: segBtn.isSelected
                    ? Theme.primary
                    : (segMouse.pressed ? Theme.pressFill : (segMouse.containsMouse ? Theme.hoverFill : "transparent"))
                border.width: segBtn.activeFocus ? 1 : 0
                border.color: Theme.alpha(Theme.primary, 0.85)

                Behavior on color {
                    enabled: !Theme.reducedMotion
                    ColorAnimation { duration: Theme.animDurationFast }
                }

                activeFocusOnTab: root.visible && root.enabled
                Accessible.role: Accessible.Button
                Accessible.name: segBtn.modelData.labelKey ? I18n.tr(segBtn.modelData.labelKey) : segBtn.modelData.label
                Accessible.checked: segBtn.isSelected
                Accessible.focusable: true
                Accessible.focused: segBtn.activeFocus
                Accessible.onPressAction: root.selected(segBtn.modelData.id)

                Keys.onPressed: event => {
                    if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) {
                        event.accepted = true;
                        root.selected(segBtn.modelData.id);
                    }
                }

                Text {
                    id: segLabel
                    anchors.centerIn: parent
                    text: segBtn.modelData.labelKey ? I18n.tr(segBtn.modelData.labelKey) : segBtn.modelData.label
                    color: segBtn.isSelected ? Theme.contrastColor(Theme.primary) : Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                    font.weight: segBtn.isSelected ? Font.DemiBold : Font.Medium
                }

                MouseArea {
                    id: segMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.selected(segBtn.modelData.id)
                }
            }
        }
    }
}
