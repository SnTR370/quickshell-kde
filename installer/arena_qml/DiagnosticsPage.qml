import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root

    property var theme: null

    spacing: 16

    // 1. Required Runtime Dependencies
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: depCol.implicitHeight + 30
        radius: root.theme.radiusMedium
        color: root.theme.surface
        border.width: 1
        border.color: root.theme.border

        ColumnLayout {
            id: depCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 16
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                Text {
                    text: "Host Dependency Diagnostics"
                    color: root.theme.textPrimary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 14
                    font.weight: Font.Bold
                    Layout.fillWidth: true
                }

                Button {
                    text: "Run Full Doctor"
                    enabled: !arenaBridge.busy
                    onClicked: arenaBridge.runDoctor()
                    background: Rectangle {
                        implicitWidth: 128
                        implicitHeight: 30
                        radius: root.theme.radiusSmall
                        color: root.theme.surfaceSubtle
                        border.width: 1
                        border.color: root.theme.border
                    }
                    contentItem: Text {
                        text: parent.text
                        color: parent.enabled ? root.theme.textPrimary : root.theme.textSecondary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 12
                        font.weight: Font.Medium
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4

                Repeater {
                    model: arenaBridge.doctorInfo.required_tools || []

                    RowLayout {
                        id: reqRow
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: 10

                        StatusPill {
                            theme: root.theme
                            text: reqRow.modelData.ok ? "OK" : "Missing"
                            tone: reqRow.modelData.ok ? "ok" : "danger"
                        }

                        Text {
                            text: reqRow.modelData.name
                            color: root.theme.textPrimary
                            font.family: root.theme.monoFamily
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                            Layout.preferredWidth: 120
                        }

                        Text {
                            text: reqRow.modelData.ok
                                ? (reqRow.modelData.path || "available")
                                : (reqRow.modelData.role + " (" + reqRow.modelData.package + ")")
                            color: root.theme.textSecondary
                            font.family: root.theme.fontFamily
                            font.pixelSize: 11
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                    }
                }
            }

            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: root.theme.divider }

            // Runtime Compatibility Check (explicitly separated from dependency presence)
            ColumnLayout {
                id: compatCol
                Layout.fillWidth: true
                spacing: 6

                readonly property var compatInfo: arenaBridge.doctorInfo.runtime_compat || ({})
                readonly property string compatStatus: String(compatInfo.status || "not_verified")

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Text {
                        text: "Quickshell / Qt Runtime Compatibility"
                        color: root.theme.textPrimary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                        Layout.fillWidth: true
                    }

                    StatusPill {
                        theme: root.theme
                        text: {
                            if (compatCol.compatStatus === "verified") return "Qt Version Aligned";
                            if (compatCol.compatStatus === "warning") return "Compatibility Warning";
                            return "Not Verified";
                        }
                        tone: {
                            if (compatCol.compatStatus === "verified") return "ok";
                            if (compatCol.compatStatus === "warning") return "warning";
                            return "info";
                        }
                    }
                }

                Text {
                    text: compatCol.compatInfo.summary || "Runtime compatibility could not be verified."
                    color: compatCol.compatStatus === "warning" ? root.theme.warning : root.theme.textSecondary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 12
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                Text {
                    visible: Boolean(compatCol.compatInfo.remediation)
                    text: "Guidance: " + (compatCol.compatInfo.remediation || "")
                    color: root.theme.textSecondary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }

            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: root.theme.divider }

            // TLS Trust Store Status (recoverable even if CA discovery fails)
            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                StatusPill {
                    theme: root.theme
                    text: arenaBridge.tlsStatus.ok ? "TLS Ready" : "TLS Error"
                    tone: arenaBridge.tlsStatus.ok ? "ok" : "danger"
                }

                Text {
                    text: arenaBridge.tlsStatus.ok
                        ? ("HTTPS CA trust store: " + (arenaBridge.tlsStatus.source || "verified"))
                        : ("HTTPS CA trust error: " + (arenaBridge.tlsStatus.error || "no CA bundle found"))
                    color: arenaBridge.tlsStatus.ok ? root.theme.textSecondary : root.theme.danger
                    font.family: root.theme.fontFamily
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }

            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: root.theme.divider }

            Text {
                text: "Optional KWin event bridge build tools: "
                    + (arenaBridge.doctorInfo.bridge_build_ready
                        ? ("ready (Qt " + (arenaBridge.doctorInfo.build_tools ? arenaBridge.doctorInfo.build_tools.qt_version : "6") + ")")
                        : "not all installed (snapshot fallback works without it)")
                color: root.theme.textSecondary
                font.family: root.theme.fontFamily
                font.pixelSize: 12
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
    }

    // 2. Live Operation Log
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: 300
        radius: root.theme.radiusMedium
        color: root.theme.surface
        border.width: 1
        border.color: root.theme.border

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 16
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                Text {
                    text: "Operation Log"
                    color: root.theme.textPrimary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 14
                    font.weight: Font.Bold
                    Layout.fillWidth: true
                }

                Button {
                    text: "Copy Log"
                    enabled: arenaBridge.logText.length > 0
                    onClicked: arenaBridge.copyLogToClipboard()
                    background: Rectangle {
                        implicitWidth: 84
                        implicitHeight: 28
                        radius: root.theme.radiusSmall
                        color: root.theme.surfaceSubtle
                        border.width: 1
                        border.color: root.theme.border
                    }
                    contentItem: Text {
                        text: parent.text
                        color: parent.enabled ? root.theme.textPrimary : root.theme.textSecondary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 11
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }

                Button {
                    text: "Clear"
                    enabled: arenaBridge.logText.length > 0
                    onClicked: arenaBridge.clearLog()
                    background: Rectangle {
                        implicitWidth: 66
                        implicitHeight: 28
                        radius: root.theme.radiusSmall
                        color: root.theme.surfaceSubtle
                        border.width: 1
                        border.color: root.theme.border
                    }
                    contentItem: Text {
                        text: parent.text
                        color: parent.enabled ? root.theme.textPrimary : root.theme.textSecondary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 11
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                radius: root.theme.radiusSmall
                color: root.theme.windowBg
                border.width: 1
                border.color: root.theme.divider
                clip: true

                ScrollView {
                    anchors.fill: parent
                    anchors.margins: 10
                    clip: true

                    TextArea {
                        readOnly: true
                        selectByMouse: true
                        text: arenaBridge.logText.length > 0
                            ? arenaBridge.logText
                            : "No operations recorded yet. Actions and Arena output appear here in real time."
                        color: arenaBridge.logText.length > 0 ? root.theme.textPrimary : root.theme.textSecondary
                        font.family: root.theme.monoFamily
                        font.pixelSize: 11
                        wrapMode: TextEdit.Wrap
                        background: null
                    }
                }
            }
        }
    }
}
