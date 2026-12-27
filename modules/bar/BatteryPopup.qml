import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "../controlcenter"

AnchoredPopup {
    id: root

    accessibleName: "Battery and Power"
    implicitWidth: 320
    implicitHeight: popupLayout.implicitHeight + 28

    ColumnLayout {
        id: popupLayout
        anchors.fill: parent
        anchors.margins: 14
        spacing: 10

        RowLayout {
            Layout.fillWidth: true
            spacing: 10

            Text {
                text: PowerService.isPresent ? "Battery & Power" : "Power"
                color: Theme.foreground
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeMedium
                font.weight: Font.DemiBold
                Layout.fillWidth: true
            }

            IconButton {
                size: 28
                radius: 14
                backgroundColor: Theme.subtleFill
                icon: "preferences-system"
                iconSize: 15
                iconColor: Theme.foreground
                tooltip: "Advanced Power Settings"
                onClicked: {
                    root.close();
                    KWinService.toggleKdeSettings("kcm_powerdevilprofilesconfig");
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: Theme.divider
        }

        PowerPanel {
            Layout.fillWidth: true
        }
    }
}
