import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "../controlcenter"

AnchoredPopup {
    id: root

    accessibleName: I18n.tr("power.batteryAndPower")
    backgroundOpacity: ConfigService.batteryPopupOpacity
    uiScale: ConfigService.batteryPopupScale
    implicitWidth: root.clampPopupWidth(root.sp(320, 260))
    implicitHeight: root.clampPopupHeight(popupLayout.implicitHeight + root.sp(28, 20))

    ColumnLayout {
        id: popupLayout
        anchors.fill: parent
        anchors.margins: root.sp(14, 10)
        spacing: root.sp(10, 7)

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
            uiScale: root.uiScale
        }
    }
}
