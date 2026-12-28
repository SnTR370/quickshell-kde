import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root

    property var theme: null

    spacing: 16

    // 1. Installed Releases Card
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: relListCol.implicitHeight + 30
        radius: root.theme.radiusMedium
        color: root.theme.surface
        border.width: 1
        border.color: root.theme.border

        ColumnLayout {
            id: relListCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 16
            spacing: 10

            Text {
                text: "Installed Releases"
                color: root.theme.textPrimary
                font.family: root.theme.fontFamily
                font.pixelSize: 14
                font.weight: Font.Bold
            }

            Text {
                visible: arenaBridge.installedReleases.length === 0
                text: "No installed releases recorded in Arena's manifest yet."
                color: root.theme.textSecondary
                font.family: root.theme.fontFamily
                font.pixelSize: 12
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 6

                Repeater {
                    model: arenaBridge.installedReleases

                    Rectangle {
                        id: instRow
                        required property var modelData

                        Layout.fillWidth: true
                        implicitHeight: 50
                        radius: root.theme.radiusSmall
                        color: root.theme.surfaceSubtle
                        border.width: 1
                        border.color: instRow.modelData.is_current ? root.theme.primary : root.theme.divider

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            spacing: 10

                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2

                                Text {
                                    text: instRow.modelData.version
                                    color: root.theme.textPrimary
                                    font.family: root.theme.monoFamily
                                    font.pixelSize: 13
                                    font.weight: Font.Bold
                                }

                                Text {
                                    text: "Files: " + (instRow.modelData.files || "?")
                                        + "  ·  Activated: " + (instRow.modelData.activated || "unknown")
                                        + "  ·  Bridge: " + (instRow.modelData.bridge_status || "absent")
                                    color: root.theme.textSecondary
                                    font.family: root.theme.fontFamily
                                    font.pixelSize: 11
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                            }

                            StatusPill {
                                visible: Boolean(instRow.modelData.is_current)
                                theme: root.theme
                                text: "Current"
                                tone: "ok"
                            }

                            StatusPill {
                                visible: Boolean(instRow.modelData.is_previous)
                                theme: root.theme
                                text: "Rollback Target"
                                tone: "info"
                            }

                            StatusPill {
                                visible: !instRow.modelData.on_disk
                                theme: root.theme
                                text: "Missing on Disk"
                                tone: "danger"
                            }
                        }
                    }
                }
            }
        }
    }

    // 2. Rollback & Repair Controls
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: recCol.implicitHeight + 30
        radius: root.theme.radiusMedium
        color: root.theme.surface
        border.width: 1
        border.color: root.theme.border

        ColumnLayout {
            id: recCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 16
            spacing: 14

            Text {
                text: "Rollback & Recovery"
                color: root.theme.textPrimary
                font.family: root.theme.fontFamily
                font.pixelSize: 14
                font.weight: Font.Bold
            }

            // Rollback row
            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2

                    Text {
                        text: "Rollback to Previous Release"
                        color: root.theme.textPrimary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                    }

                    Text {
                        text: arenaBridge.canRollback
                            ? ("Switch active release back to " + arenaBridge.previousVersion + " via Arena. Stops the managed shell first.")
                            : "No previous release is available for rollback."
                        color: root.theme.textSecondary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 12
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }

                Button {
                    text: "Preview Rollback"
                    enabled: arenaBridge.canRollback && !arenaBridge.busy
                    onClicked: arenaBridge.previewRollback()
                    background: Rectangle {
                        implicitWidth: 136
                        implicitHeight: 34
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

            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: root.theme.divider }

            // Repair row
            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2

                    Text {
                        text: "Repair Installation"
                        color: root.theme.textPrimary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                    }

                    Text {
                        text: arenaBridge.needsRepair
                            ? "Arena detected interrupted or inconsistent state. Preview and run Repair to converge cleanly."
                            : "Reconciles interrupted transactions, regenerates the Arena launcher, and cleans staging leftovers without touching user config."
                        color: arenaBridge.needsRepair ? root.theme.warning : root.theme.textSecondary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 12
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }

                Button {
                    text: "Preview Repair"
                    enabled: (arenaBridge.installed || arenaBridge.needsRepair) && !arenaBridge.busy
                    onClicked: arenaBridge.previewRepair()
                    background: Rectangle {
                        implicitWidth: 136
                        implicitHeight: 34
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

            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: root.theme.divider }

            // Uninstall row
            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2

                    Text {
                        text: "Uninstall QS-KDE"
                        color: root.theme.danger
                        font.family: root.theme.fontFamily
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                    }

                    Text {
                        text: "Removes Arena-owned releases, launcher, and autostart entry after showing a dry-run preview. Preserves ~/.config/quickshell-kde and Plasma panels."
                        color: root.theme.textSecondary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 12
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }

                Button {
                    text: "Preview Uninstall…"
                    enabled: (arenaBridge.installed || arenaBridge.needsRepair) && !arenaBridge.busy
                    onClicked: arenaBridge.previewUninstall()
                    background: Rectangle {
                        implicitWidth: 146
                        implicitHeight: 34
                        radius: root.theme.radiusSmall
                        color: parent.enabled ? root.theme.dangerSubtle : root.theme.surfaceSubtle
                        border.width: 1
                        border.color: parent.enabled ? root.theme.danger : root.theme.border
                    }
                    contentItem: Text {
                        text: parent.text
                        color: parent.enabled ? root.theme.danger : root.theme.textSecondary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }
        }
    }
}
