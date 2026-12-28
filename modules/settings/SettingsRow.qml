import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"

ColumnLayout {
    id: root

    property string title: ""
    property string description: ""
    property color descriptionColor: Theme.foregroundMuted
    property string badgeText: ""
    property color badgeColor: Theme.primary
    property bool showDivider: false

    default property alias control: controlSlot.data

    Layout.fillWidth: true
    spacing: 8

    Rectangle {
        visible: root.showDivider
        Layout.fillWidth: true
        Layout.preferredHeight: 1
        color: Theme.divider
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 12

        ColumnLayout {
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            spacing: 2

            RowLayout {
                Layout.fillWidth: true
                spacing: 6

                Text {
                    text: root.title
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall + 1
                    font.weight: Font.Medium
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                }

                Badge {
                    visible: root.badgeText.length > 0
                    text: root.badgeText
                    badgeColor: root.badgeColor
                }
            }

            Text {
                visible: root.description.length > 0
                text: root.description
                color: root.descriptionColor
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeCaption
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }

        RowLayout {
            id: controlSlot
            Layout.alignment: Qt.AlignVCenter
            spacing: 8
        }
    }
}
