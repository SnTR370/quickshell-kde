import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "../controlcenter"

AnchoredPopup {
    id: root

    accessibleName: I18n.tr("power.batteryAndPower")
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
                text: PowerService.isPresent ? I18n.tr("power.batteryAndPower") : I18n.tr("power.title")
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
                tooltip: I18n.tr("power.advancedSettings")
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
