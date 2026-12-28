import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "../controlcenter"

AnchoredPopup {
    id: root

    accessibleName: I18n.tr("network.title")
    backgroundOpacity: ConfigService.networkPopupOpacity
    uiScale: ConfigService.networkPopupScale
    implicitWidth: root.clampPopupWidth(root.sp(332, 266))
    implicitHeight: root.clampPopupHeight(Math.min(popupLayout.implicitHeight + root.sp(28, 20), root.sp(520, 400)))

    ColumnLayout {
        id: popupLayout
        anchors.fill: parent
        anchors.margins: root.sp(14, 10)
        spacing: root.sp(10, 7)

        RowLayout {
            Layout.fillWidth: true
            spacing: 10

            Rectangle {
                implicitWidth: 30
                implicitHeight: 30
                radius: 15
                color: NetworkService.connected
                    ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.18 : 0.13)
                    : Theme.subtleFill
                border.width: 1
                border.color: NetworkService.connected ? Theme.alpha(Theme.primary, 0.36) : Theme.divider

                SvgIcon {
                    anchors.centerIn: parent
                    icon: !NetworkService.connected
                        ? "network-disconnect"
                        : (NetworkService.connectionType === "ethernet" ? "network-wired" : "network-wireless")
                    size: 16
                    color: NetworkService.connected ? Theme.primary : Theme.foregroundMuted
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 1

                Text {
                    text: I18n.tr("network.title")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeMedium
                    font.weight: Font.DemiBold
                }

                Text {
                    text: !NetworkService.available
                        ? I18n.tr("common.unavailable")
                        : (NetworkService.connected
                            ? (NetworkService.connectionType === "ethernet"
                                ? (NetworkService.activeDeviceName || I18n.tr("bar.networkWired"))
                                : (NetworkService.ssid || I18n.tr("network.wifi")))
                            : I18n.tr("network.disconnected"))
                    color: Theme.foregroundMuted
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeCaption
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
            }

            IconButton {
                size: 28
                radius: 14
                backgroundColor: Theme.subtleFill
                icon: "preferences-system"
                iconSize: 15
                iconColor: Theme.foreground
                tooltip: I18n.tr("network.advancedSettings")
                onClicked: {
                    root.close();
                    NetworkService.openNetworkSettings();
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: Theme.divider
        }

        NetworkPanel {
            Layout.fillWidth: true
            active: root.visible
            uiScale: root.uiScale
            maxListHeight: root.sp(260, 190)
            onOpenSettingsRequested: root.close()
        }
    }
}
