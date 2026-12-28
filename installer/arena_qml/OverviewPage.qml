import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root

    property var theme: null
    signal navigateRequested(string pageId)

    spacing: 16

    // 1. Primary Installation Status Card
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: heroCol.implicitHeight + 36
        radius: root.theme.radiusLarge
        color: root.theme.surface
        border.width: 1
        border.color: root.theme.border

        ColumnLayout {
            id: heroCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 18
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                spacing: 10

                Text {
                    text: arenaBridge.installed
                        ? ("QS-KDE " + arenaBridge.currentVersion)
                        : "QS-KDE is not installed"
                    color: root.theme.textPrimary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 18
                    font.weight: Font.Bold
                    Layout.fillWidth: true
                }

                StatusPill {
                    theme: root.theme
                    text: arenaBridge.installed
                        ? (arenaBridge.shellRunning ? "Running" : "Stopped")
                        : "Not Installed"
                    tone: arenaBridge.installed
                        ? (arenaBridge.shellRunning ? "ok" : "muted")
                        : "info"
                }

                StatusPill {
                    visible: arenaBridge.needsRepair
                    theme: root.theme
                    text: "Needs Repair"
                    tone: "warning"
                }
            }

            Text {
                text: arenaBridge.installed
                    ? ("Active release under " + (arenaBridge.status.data_root || "~/.local/share/quickshell-kde")
                        + ". Your Plasma panels and user configuration remain under your control.")
                    : "Install an official QS-KDE release per-user with no root privileges. Existing Plasma panels and configuration remain untouched."
                color: root.theme.textSecondary
                font.family: root.theme.fontFamily
                font.pixelSize: 13
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }

            // Primary Action Row
            Flow {
                Layout.fillWidth: true
                spacing: 10

                Button {
                    visible: !arenaBridge.installed
                    text: arenaBridge.latestComparison.latest_tag
                        ? ("Install " + arenaBridge.latestComparison.latest_tag)
                        : "Choose Release to Install"
                    enabled: !arenaBridge.busy
                    onClicked: root.navigateRequested("releases")
                    background: Rectangle {
                        implicitWidth: Math.max(150, btnInstLbl.implicitWidth + 28)
                        implicitHeight: 36
                        radius: root.theme.radiusSmall
                        color: parent.hovered ? root.theme.primaryHover : root.theme.primary
                    }
                    contentItem: Text {
                        id: btnInstLbl
                        text: parent.text
                        color: root.theme.textOnAccent
                        font.family: root.theme.fontFamily
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }

                Button {
                    visible: arenaBridge.installed && !arenaBridge.shellRunning
                    text: "Launch QS-KDE"
                    enabled: !arenaBridge.busy && !arenaBridge.needsRepair
                    onClicked: arenaBridge.launchShell()
                    background: Rectangle {
                        implicitWidth: 140
                        implicitHeight: 36
                        radius: root.theme.radiusSmall
                        color: parent.enabled
                            ? (parent.hovered ? root.theme.primaryHover : root.theme.primary)
                            : root.theme.surfaceSubtle
                    }
                    contentItem: Text {
                        text: parent.text
                        color: parent.enabled ? root.theme.textOnAccent : root.theme.textSecondary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }

                Button {
                    visible: arenaBridge.installed && arenaBridge.shellRunning
                    text: "Stop QS-KDE"
                    enabled: !arenaBridge.busy
                    onClicked: arenaBridge.stopShell()
                    background: Rectangle {
                        implicitWidth: 128
                        implicitHeight: 36
                        radius: root.theme.radiusSmall
                        color: root.theme.surfaceSubtle
                        border.width: 1
                        border.color: root.theme.border
                    }
                    contentItem: Text {
                        text: parent.text
                        color: root.theme.textPrimary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 13
                        font.weight: Font.Medium
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }

                Button {
                    visible: arenaBridge.installed && arenaBridge.latestComparison.state === "update-available"
                    text: "Update to " + arenaBridge.latestComparison.latest_tag
                    enabled: !arenaBridge.busy
                    onClicked: root.navigateRequested("releases")
                    background: Rectangle {
                        implicitWidth: Math.max(150, updLbl.implicitWidth + 24)
                        implicitHeight: 36
                        radius: root.theme.radiusSmall
                        color: root.theme.primarySubtle
                        border.width: 1
                        border.color: root.theme.primary
                    }
                    contentItem: Text {
                        id: updLbl
                        text: parent.text
                        color: root.theme.primary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }

                Button {
                    text: "Run Diagnostics"
                    enabled: !arenaBridge.busy
                    onClicked: {
                        root.navigateRequested("diagnostics");
                        arenaBridge.runDoctor();
                    }
                    background: Rectangle {
                        implicitWidth: 134
                        implicitHeight: 36
                        radius: root.theme.radiusSmall
                        color: root.theme.surfaceSubtle
                        border.width: 1
                        border.color: root.theme.border
                    }
                    contentItem: Text {
                        text: parent.text
                        color: root.theme.textPrimary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 13
                        font.weight: Font.Medium
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }
        }
    }

    // 2. Quick Summary Grid (Release Status + Host Health + Config/Autostart)
    RowLayout {
        Layout.fillWidth: true
        spacing: 14

        // Official Release Summary
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            implicitHeight: relSumCol.implicitHeight + 28
            radius: root.theme.radiusMedium
            color: root.theme.surface
            border.width: 1
            border.color: root.theme.border

            ColumnLayout {
                id: relSumCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 14
                spacing: 6

                Text {
                    text: "OFFICIAL RELEASE"
                    color: root.theme.textSecondary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 10
                    font.weight: Font.DemiBold
                    font.letterSpacing: 0.7
                }

                Text {
                    text: arenaBridge.releasesLoading
                        ? "Checking GitHub…"
                        : (arenaBridge.releasesError.length > 0
                            ? (arenaBridge.releasesErrorKind === "tls"
                                ? "TLS Trust Error"
                                : (arenaBridge.releasesErrorKind === "api" ? "GitHub API Error" : "Network Error"))
                            : (arenaBridge.latestComparison.latest_tag || "No release loaded"))
                    color: arenaBridge.releasesError.length > 0 ? root.theme.danger : root.theme.textPrimary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 15
                    font.weight: Font.Bold
                }

                Text {
                    text: arenaBridge.releasesError.length > 0
                        ? arenaBridge.releasesError
                        : (arenaBridge.latestComparison.label || "Source: " + arenaBridge.canonicalRepo)
                    color: arenaBridge.releasesError.length > 0 ? root.theme.danger : root.theme.textSecondary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 12
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }
        }

        // Host Dependencies Summary
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            implicitHeight: docSumCol.implicitHeight + 28
            radius: root.theme.radiusMedium
            color: root.theme.surface
            border.width: 1
            border.color: root.theme.border

            ColumnLayout {
                id: docSumCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 14
                spacing: 6

                Text {
                    text: "HOST ENVIRONMENT"
                    color: root.theme.textSecondary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 10
                    font.weight: Font.DemiBold
                    font.letterSpacing: 0.7
                }

                readonly property bool depsOk: Boolean(
                    arenaBridge.doctorInfo.dependencies_ok !== undefined
                        ? arenaBridge.doctorInfo.dependencies_ok
                        : arenaBridge.doctorInfo.ok
                )
                readonly property var compatInfo: arenaBridge.doctorInfo.runtime_compat || ({})
                readonly property string compatStatus: String(compatInfo.status || "not_verified")

                RowLayout {
                    spacing: 8
                    Text {
                        text: {
                            if (!docSumCol.depsOk) return "Missing Dependencies";
                            if (docSumCol.compatStatus === "warning") return "Compatibility Warning";
                            if (docSumCol.compatStatus === "verified") return "Dependencies & Qt Aligned";
                            return "Dependencies Present";
                        }
                        color: root.theme.textPrimary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 15
                        font.weight: Font.Bold
                    }
                    StatusPill {
                        theme: root.theme
                        text: {
                            if (!docSumCol.depsOk) return "Check Doctor";
                            if (docSumCol.compatStatus === "warning") return "Compat Warning";
                            if (docSumCol.compatStatus === "verified") return "Qt Aligned";
                            return "Not Verified";
                        }
                        tone: {
                            if (!docSumCol.depsOk) return "danger";
                            if (docSumCol.compatStatus === "warning") return "warning";
                            if (docSumCol.compatStatus === "verified") return "ok";
                            return "info";
                        }
                    }
                }

                Text {
                    text: {
                        const qsLine = "Quickshell " + (arenaBridge.doctorInfo.quickshell_version || "not found")
                            + " (requires " + (arenaBridge.doctorInfo.quickshell_min || "0.3.2") + "+)";
                        if (docSumCol.compatStatus === "warning" && docSumCol.compatInfo.summary) {
                            return qsLine + " · " + docSumCol.compatInfo.summary;
                        }
                        if (docSumCol.compatStatus === "not_verified") {
                            return qsLine + " · Qt build compatibility not verified.";
                        }
                        if (docSumCol.compatStatus === "verified" && docSumCol.compatInfo.built_qt) {
                            return qsLine + " · Built Qt " + docSumCol.compatInfo.built_qt + " matches linked Qt.";
                        }
                        return qsLine;
                    }
                    color: docSumCol.compatStatus === "warning" ? root.theme.warning : root.theme.textSecondary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 12
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }
        }
    }

    // 3. Login Autostart & User Configuration Card
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: cfgCol.implicitHeight + 28
        radius: root.theme.radiusMedium
        color: root.theme.surface
        border.width: 1
        border.color: root.theme.border

        ColumnLayout {
            id: cfgCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 16
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2

                    Text {
                        text: "Start QS-KDE automatically at KDE login"
                        color: root.theme.textPrimary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                    }

                    Text {
                        text: arenaBridge.autostartForeign
                            ? "A non-Arena autostart file exists; Arena will not overwrite it."
                            : (arenaBridge.installed
                                ? "Off by default. Disabling autostart returns the next login cleanly to Plasma."
                                : "Available once QS-KDE is installed (disabled by default during installation).")
                        color: root.theme.textSecondary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 12
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }

                Switch {
                    id: autostartSwitch
                    enabled: arenaBridge.installed && !arenaBridge.busy && !arenaBridge.autostartForeign
                    checked: arenaBridge.autostartEnabled
                    onToggled: arenaBridge.setAutostart(checked)

                    indicator: Rectangle {
                        implicitWidth: 42
                        implicitHeight: 24
                        x: autostartSwitch.leftPadding
                        y: (autostartSwitch.height - height) / 2
                        radius: 12
                        color: autostartSwitch.checked
                            ? (autostartSwitch.enabled ? root.theme.primary : root.theme.primarySubtle)
                            : root.theme.surfaceSubtle
                        border.width: 1
                        border.color: autostartSwitch.checked ? root.theme.primary : root.theme.border

                        Rectangle {
                            x: autostartSwitch.checked ? parent.width - width - 3 : 3
                            anchors.verticalCenter: parent.verticalCenter
                            width: 18
                            height: 18
                            radius: 9
                            color: autostartSwitch.checked
                                ? root.theme.textOnAccent
                                : (autostartSwitch.enabled ? root.theme.textSecondary : root.theme.border)
                            Behavior on x { NumberAnimation { duration: 120 } }
                        }
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 1
                color: root.theme.divider
            }

            Text {
                text: "User configuration: "
                    + (arenaBridge.status.user_config_dir || "~/.config/quickshell-kde")
                    + (arenaBridge.status.user_config_exists ? " (present — preserved across updates, rollbacks, and uninstall)." : " (created on first shell launch).")
                color: root.theme.textSecondary
                font.family: root.theme.fontFamily
                font.pixelSize: 12
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
    }
}
