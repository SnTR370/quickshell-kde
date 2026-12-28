import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import Quickshell.Networking
import "../../services"
import "../../components"
import "../../services/network/NetworkPolicy.js" as NetworkPolicy
import "ControlCenterPolicy.js" as ControlCenterPolicy

ColumnLayout {
    id: root

    property bool active: true
    property real maxListHeight: 240
    property bool useInternalScroll: true
    property real uiScale: 1.0
    signal openSettingsRequested()

    function s(px, minPx) {
        return ControlCenterPolicy.scaledPx(px, root.uiScale, minPx);
    }

    property string authTargetSsid: ""
    property var authTargetNetwork: null
    property bool _scanHeld: false

    spacing: root.s(10, 7)

    function _syncScanLease() {
        const want = root.active && root.visible;
        if (want && !root._scanHeld) {
            root._scanHeld = true;
            NetworkService.acquireScan();
        } else if (!want && root._scanHeld) {
            root._scanHeld = false;
            NetworkService.releaseScan();
        }
    }

    function cancelAuthPrompt() {
        root.authTargetSsid = "";
        root.authTargetNetwork = null;
        pskInput.text = "";
    }

    onActiveChanged: {
        root._syncScanLease();
        if (!root.active) root.cancelAuthPrompt();
    }
    onVisibleChanged: {
        root._syncScanLease();
        if (!root.visible) root.cancelAuthPrompt();
    }
    Component.onCompleted: root._syncScanLease()
    Component.onDestruction: {
        root.cancelAuthPrompt();
        if (root._scanHeld) {
            root._scanHeld = false;
            NetworkService.releaseScan();
        }
    }

    // Backend unavailable state
    Surface {
        visible: !NetworkService.available
        Layout.fillWidth: true
        implicitHeight: unavailCol.implicitHeight + 20
        elevation: 0
        radius: Theme.radiusMedium
        color: Theme.subtleFill
        border.color: Theme.divider

        ColumnLayout {
            id: unavailCol
            anchors.fill: parent
            anchors.margins: 10
            spacing: 6

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                SvgIcon {
                    icon: "network-disconnect"
                    size: 16
                    color: Theme.warning
                }

                Text {
                    text: I18n.tr("network.nmUnavailable")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                }
            }

            Text {
                text: I18n.tr("network.nmUnavailableHint")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeCaption
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
    }

    // Active Wired Connection(s)
    Repeater {
        model: NetworkService.available ? NetworkService.wiredDevices : []

        Surface {
            id: wiredCard
            required property var modelData
            readonly property bool isConn: Boolean(modelData && modelData.connected)
            readonly property string speedText: modelData ? NetworkPolicy.formatLinkSpeed(modelData.linkSpeed) : ""
            Layout.fillWidth: true
            implicitHeight: wiredRow.implicitHeight + 18
            elevation: 0
            radius: Theme.radiusMedium
            color: wiredCard.isConn ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.16 : 0.11) : Theme.subtleFill
            border.color: wiredCard.isConn ? Theme.alpha(Theme.primary, 0.42) : Theme.divider

            RowLayout {
                id: wiredRow
                anchors.fill: parent
                anchors.margins: 10
                spacing: 10

                SvgIcon {
                    icon: wiredCard.isConn ? "network-wired" : "network-disconnect"
                    size: 18
                    color: wiredCard.isConn ? Theme.primary : Theme.foregroundMuted
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2

                    Text {
                        text: (wiredCard.modelData && wiredCard.modelData.name) ? I18n.tr("network.wiredDevice", { device: wiredCard.modelData.name }) : I18n.tr("network.wiredEthernet")
                        color: Theme.foreground
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeSmall
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }

                    Text {
                        text: wiredCard.isConn
                            ? (I18n.tr("network.connected") + (wiredCard.speedText ? (" • " + wiredCard.speedText) : "") + (NetworkService.connectivityText && NetworkService.connectivityText !== "Online" ? (" • " + NetworkService.connectivityText) : ""))
                            : (wiredCard.modelData && wiredCard.modelData.hasLink ? I18n.tr("network.cableDisconnected") : I18n.tr("network.unplugged"))
                        color: wiredCard.isConn ? Theme.alpha(Theme.foreground, 0.82) : Theme.foregroundMuted
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeCaption
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                }

                IconButton {
                    visible: wiredCard.isConn
                    text: I18n.tr("network.disconnect")
                    size: 26
                    radius: Theme.radiusSmall
                    backgroundColor: Theme.subtleFill
                    iconColor: Theme.foreground
                    onClicked: NetworkService.disconnectDevice(wiredCard.modelData)
                }

                IconButton {
                    visible: !wiredCard.isConn && Boolean(wiredCard.modelData && wiredCard.modelData.hasLink && wiredCard.modelData.network)
                    text: I18n.tr("network.connect")
                    size: 26
                    radius: Theme.radiusSmall
                    backgroundColor: Theme.primary
                    iconColor: Theme.contrastColor(Theme.primary)
                    onClicked: NetworkService.connectToNetwork(wiredCard.modelData.network)
                }
            }
        }
    }

    // Wi-Fi Master Toggle & Scan Bar
    Surface {
        visible: NetworkService.available && NetworkService.hasWifiDevice
        Layout.fillWidth: true
        implicitHeight: wifiHeaderRow.implicitHeight + 18
        elevation: 0
        radius: Theme.radiusMedium
        color: Theme.subtleFill
        border.color: Theme.divider

        RowLayout {
            id: wifiHeaderRow
            anchors.fill: parent
            anchors.margins: 10
            spacing: 10

            SvgIcon {
                icon: (NetworkService.wifiEnabled && NetworkService.wifiHardwareEnabled) ? "network-wireless" : "network-wireless-disconnected"
                size: 18
                color: (NetworkService.wifiEnabled && NetworkService.wifiHardwareEnabled) ? Theme.primary : Theme.foregroundMuted
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 1

                Text {
                    text: I18n.tr("network.wifi")
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                    font.weight: Font.DemiBold
                }

                Text {
                    text: !NetworkService.wifiHardwareEnabled
                        ? I18n.tr("network.wifiHardwareOff")
                        : (!NetworkService.wifiEnabled
                            ? I18n.tr("common.off")
                            : (NetworkService.activeWifi
                                ? (NetworkService.ssid + (NetworkService.signalStrength >= 0 ? (" • " + NetworkService.signalStrength + "%") : ""))
                                : (NetworkService.scanning ? I18n.tr("network.scanning") : I18n.tr("network.wifiNotConnected"))))
                    color: Theme.foregroundMuted
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeCaption
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
            }

            IconButton {
                visible: NetworkService.wifiEnabled && NetworkService.wifiHardwareEnabled
                size: 26
                radius: 13
                backgroundColor: Theme.subtleFill
                icon: "view-refresh"
                iconSize: 13
                iconColor: Theme.foreground
                tooltip: I18n.tr("network.rescanTooltip")
                onClicked: NetworkService.triggerRescan()
            }

            IconButton {
                text: (NetworkService.wifiEnabled && NetworkService.wifiHardwareEnabled) ? I18n.tr("common.on") : I18n.tr("common.off")
                enabled: NetworkService.wifiHardwareEnabled
                size: 26
                radius: Theme.radiusSmall
                backgroundColor: (NetworkService.wifiEnabled && NetworkService.wifiHardwareEnabled) ? Theme.primary : Theme.surfaceVariant
                iconColor: (NetworkService.wifiEnabled && NetworkService.wifiHardwareEnabled) ? Theme.contrastColor(Theme.primary) : Theme.foregroundMuted
                onClicked: NetworkService.toggleWifi()
            }
        }
    }

    // Status / Error Banner
    Rectangle {
        visible: NetworkService.statusMessage.length > 0
        Layout.fillWidth: true
        implicitHeight: statusRow.implicitHeight + 12
        radius: Theme.radiusSmall
        color: NetworkService.statusIsError ? Theme.alpha(Theme.error, 0.16) : Theme.alpha(Theme.primary, 0.14)
        border.width: 1
        border.color: NetworkService.statusIsError ? Theme.alpha(Theme.error, 0.42) : Theme.alpha(Theme.primary, 0.35)

        RowLayout {
            id: statusRow
            anchors.fill: parent
            anchors.margins: 8
            spacing: 8

            Text {
                text: NetworkService.statusMessage
                color: NetworkService.statusIsError ? Theme.error : Theme.foreground
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeCaption
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }

            IconButton {
                size: 20
                radius: 10
                icon: "window-close"
                iconSize: 11
                iconColor: Theme.foregroundMuted
                onClicked: NetworkService.clearStatus()
            }
        }
    }

    // Inline Passphrase Prompt (ephemeral, masked, never persisted by QS-KDE)
    Surface {
        visible: root.authTargetNetwork !== null && NetworkService.wifiEnabled
        Layout.fillWidth: true
        implicitHeight: pskCol.implicitHeight + 18
        elevation: 0
        radius: Theme.radiusMedium
        color: Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.12 : 0.08)
        border.color: Theme.alpha(Theme.primary, 0.45)

        ColumnLayout {
            id: pskCol
            anchors.fill: parent
            anchors.margins: 10
            spacing: 8

            Text {
                text: I18n.tr("network.passwordFor", { ssid: root.authTargetSsid })
                color: Theme.foreground
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall
                font.weight: Font.DemiBold
                elide: Text.ElideRight
                Layout.fillWidth: true
            }

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 34
                radius: Theme.radiusSmall
                color: Theme.alpha(Theme.background, Theme.isDarkTheme ? 0.65 : 0.85)
                border.width: 1
                border.color: pskInput.activeFocus ? Theme.primary : Theme.glassBorder

                TextInput {
                    id: pskInput
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    anchors.rightMargin: 10
                    verticalAlignment: TextInput.AlignVCenter
                    echoMode: TextInput.Password
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                    selectByMouse: true
                    clip: true

                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: I18n.tr("network.passphrasePlaceholder")
                        color: Theme.foregroundMuted
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeSmall
                        visible: pskInput.text.length === 0
                    }

                    Keys.onEscapePressed: root.cancelAuthPrompt()
                    Keys.onReturnPressed: {
                        if (pskInput.text.length > 0 && root.authTargetNetwork) {
                            const net = root.authTargetNetwork;
                            const secret = pskInput.text;
                            root.cancelAuthPrompt();
                            NetworkService.connectToNetwork(net, secret);
                        }
                    }
                    Keys.onEnterPressed: {
                        if (pskInput.text.length > 0 && root.authTargetNetwork) {
                            const net = root.authTargetNetwork;
                            const secret = pskInput.text;
                            root.cancelAuthPrompt();
                            NetworkService.connectToNetwork(net, secret);
                        }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                Item { Layout.fillWidth: true }

                IconButton {
                    text: I18n.tr("common.cancel")
                    size: 26
                    radius: Theme.radiusSmall
                    backgroundColor: Theme.subtleFill
                    iconColor: Theme.foreground
                    onClicked: root.cancelAuthPrompt()
                }

                IconButton {
                    text: I18n.tr("network.connect")
                    size: 26
                    radius: Theme.radiusSmall
                    enabled: pskInput.text.length > 0
                    backgroundColor: enabled ? Theme.primary : Theme.surfaceVariant
                    iconColor: enabled ? Theme.contrastColor(Theme.primary) : Theme.foregroundMuted
                    onClicked: {
                        if (pskInput.text.length > 0 && root.authTargetNetwork) {
                            const net = root.authTargetNetwork;
                            const secret = pskInput.text;
                            root.cancelAuthPrompt();
                            NetworkService.connectToNetwork(net, secret);
                        }
                    }
                }
            }
        }
    }

    // Available Wi-Fi Networks List
    ScrollView {
        id: wifiScroll
        visible: NetworkService.available && NetworkService.hasWifiDevice && NetworkService.wifiEnabled && NetworkService.wifiHardwareEnabled
        Layout.fillWidth: true
        Layout.preferredHeight: root.useInternalScroll
            ? Math.min(Math.max(44, wifiListCol.implicitHeight), root.maxListHeight)
            : Math.max(44, wifiListCol.implicitHeight)
        clip: true
        contentWidth: availableWidth
        wheelEnabled: root.useInternalScroll
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        ScrollBar.vertical.policy: root.useInternalScroll ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff

        ColumnLayout {
            id: wifiListCol
            width: Math.max(0, wifiScroll.availableWidth)
            spacing: 4

            Text {
                visible: NetworkService.wifiNetworks.length === 0
                text: NetworkService.scanning ? I18n.tr("network.searchingWifi") : I18n.tr("network.noWifiFound")
                color: Theme.foregroundMuted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSmall
                Layout.fillWidth: true
                Layout.margins: 8
            }

            Repeater {
                model: NetworkService.wifiNetworks

                Rectangle {
                    id: netRow
                    required property var modelData
                    readonly property bool isConn: Boolean(modelData && modelData.connected)
                    readonly property bool isConnecting: Boolean(modelData && (modelData.state === ConnectionState.Connecting || modelData.stateChanging))
                    readonly property int pct: modelData ? NetworkPolicy.signalPercent(modelData.signalStrength) : -1
                    readonly property bool secured: modelData ? NetworkPolicy.isSecured(modelData.security) : false
                    readonly property bool enterprise: modelData ? NetworkPolicy.isEnterpriseSecurity(modelData.security) : false
                    readonly property string secText: modelData ? NetworkPolicy.securityLabel(modelData.security) : ""

                    Layout.fillWidth: true
                    implicitHeight: root.s(42, 34)
                    radius: Theme.radiusSmall
                    color: netRow.isConn
                        ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.20 : 0.13)
                        : (netMouse.pressed ? Theme.pressFill : (netMouse.containsMouse ? Theme.hoverFill : Theme.subtleFill))
                    border.width: netRow.isConn ? 1 : 0
                    border.color: Theme.alpha(Theme.primary, 0.45)
                    Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }

                    MouseArea {
                        id: netMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            if (!netRow.modelData || netRow.isConn || netRow.isConnecting) return;
                            if (netRow.enterprise && !netRow.modelData.known) {
                                root.openSettingsRequested();
                                NetworkService.openNetworkSettings();
                                return;
                            }
                            if (NetworkPolicy.needsPassphrase(netRow.modelData)) {
                                root.authTargetNetwork = netRow.modelData;
                                root.authTargetSsid = String(netRow.modelData.name || "");
                                pskInput.text = "";
                                pskInput.forceActiveFocus();
                            } else {
                                root.cancelAuthPrompt();
                                NetworkService.connectToNetwork(netRow.modelData);
                            }
                        }
                    }

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: root.s(10, 8)
                        anchors.rightMargin: root.s(8, 6)
                        spacing: root.s(8, 6)

                        SvgIcon {
                            icon: NetworkPolicy.signalIconName(netRow.pct)
                            size: root.s(16, 13)
                            color: netRow.isConn ? Theme.primary : Theme.foreground
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            spacing: 1

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 5

                                Text {
                                    text: netRow.modelData ? String(netRow.modelData.name || "") : ""
                                    color: Theme.foreground
                                    font.family: Theme.fontFamily
                                    font.pixelSize: root.s(Theme.fontSizeSmall, 10)
                                    font.weight: netRow.isConn ? Font.DemiBold : Font.Medium
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                }

                                SvgIcon {
                                    visible: netRow.secured
                                    icon: "object-locked"
                                    size: root.s(11, 9)
                                    color: Theme.foregroundMuted
                                }
                            }

                            Text {
                                text: netRow.isConnecting
                                    ? I18n.tr("network.connecting")
                                    : (netRow.isConn
                                        ? (I18n.tr("network.connected") + (netRow.pct >= 0 ? (" • " + netRow.pct + "%") : ""))
                                        : ((netRow.modelData && netRow.modelData.known ? I18n.tr("network.saved") : (netRow.secText || I18n.tr("common.available")))
                                            + (netRow.pct >= 0 ? (" • " + netRow.pct + "%") : "")))
                                color: netRow.isConn ? Theme.alpha(Theme.foreground, 0.82) : Theme.foregroundMuted
                                font.family: Theme.fontFamily
                                font.pixelSize: root.s(Math.max(10, Theme.fontSizeCaption - 1), 9)
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                        }

                        IconButton {
                            visible: netRow.isConn
                            text: I18n.tr("network.disconnect")
                            size: root.s(24, 20)
                            radius: Theme.radiusSmall
                            backgroundColor: Theme.subtleFill
                            iconColor: Theme.foreground
                            onClicked: NetworkService.disconnectNetwork(netRow.modelData)
                        }

                        IconButton {
                            visible: !netRow.isConn && !netRow.isConnecting && Boolean(netRow.modelData && netRow.modelData.known)
                            size: root.s(24, 20)
                            radius: Math.round(size / 2)
                            backgroundColor: "transparent"
                            icon: "edit-delete"
                            iconSize: root.s(12, 10)
                            iconColor: Theme.foregroundMuted
                            tooltip: I18n.tr("network.forgetTooltip")
                            onClicked: NetworkService.forgetNetwork(netRow.modelData)
                        }
                    }
                }
            }
        }
    }
}
