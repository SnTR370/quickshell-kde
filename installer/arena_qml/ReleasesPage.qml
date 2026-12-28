import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root

    property var theme: null
    property bool optAutostart: false
    property bool optBuildBridge: false

    spacing: 16

    // Top Error / Empty State
    Rectangle {
        visible: arenaBridge.releasesError.length > 0
        Layout.fillWidth: true
        implicitHeight: errCol.implicitHeight + 24
        radius: root.theme.radiusMedium
        color: root.theme.dangerSubtle
        border.width: 1
        border.color: Qt.rgba(root.theme.danger.r, root.theme.danger.g, root.theme.danger.b, 0.4)

        ColumnLayout {
            id: errCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 12
            spacing: 8

            Text {
                text: {
                    if (arenaBridge.releasesErrorKind === "tls") {
                        return "TLS certificate verification failed while contacting GitHub";
                    }
                    if (arenaBridge.releasesErrorKind === "api") {
                        return "GitHub Releases API returned an error";
                    }
                    return "Network error contacting GitHub";
                }
                color: root.theme.danger
                font.family: root.theme.fontFamily
                font.pixelSize: 13
                font.weight: Font.DemiBold
            }

            Text {
                text: arenaBridge.releasesError
                color: root.theme.textPrimary
                font.family: root.theme.fontFamily
                font.pixelSize: 12
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }

            Button {
                text: "Retry"
                enabled: !arenaBridge.busy
                onClicked: arenaBridge.refreshReleases()
                background: Rectangle {
                    implicitWidth: 82
                    implicitHeight: 30
                    radius: root.theme.radiusSmall
                    color: root.theme.surface
                    border.width: 1
                    border.color: root.theme.border
                }
                contentItem: Text {
                    text: parent.text
                    color: root.theme.textPrimary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 12
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }
        }
    }

    // Release Picker Strip
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: pickerCol.implicitHeight + 28
        radius: root.theme.radiusMedium
        color: root.theme.surface
        border.width: 1
        border.color: root.theme.border

        ColumnLayout {
            id: pickerCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 14
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                Text {
                    text: "Official Published Releases (" + arenaBridge.canonicalRepo + ")"
                    color: root.theme.textPrimary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                }

                Text {
                    visible: arenaBridge.releasesLoading
                    text: "Loading…"
                    color: root.theme.textSecondary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 12
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 5

                Repeater {
                    model: arenaBridge.availableReleases

                    Rectangle {
                        id: relRow
                        required property var modelData
                        readonly property bool isSel: arenaBridge.selectedReleaseTag === modelData.tag_name

                        Layout.fillWidth: true
                        implicitHeight: 38
                        radius: root.theme.radiusSmall
                        activeFocusOnTab: true
                        color: relRow.isSel
                            ? root.theme.primarySubtle
                            : (relMouse.containsMouse ? root.theme.surfaceHover : root.theme.surfaceSubtle)
                        border.width: (relRow.isSel || relRow.activeFocus) ? 1 : 1
                        border.color: (relRow.isSel || relRow.activeFocus) ? root.theme.primary : root.theme.divider

                        Keys.onReturnPressed: arenaBridge.selectRelease(relRow.modelData.tag_name)
                        Keys.onSpacePressed: arenaBridge.selectRelease(relRow.modelData.tag_name)

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            spacing: 8

                            Text {
                                text: relRow.modelData.tag_name
                                color: root.theme.textPrimary
                                font.family: root.theme.monoFamily
                                font.pixelSize: 12
                                font.weight: Font.Bold
                            }

                            Text {
                                text: relRow.modelData.name
                                color: root.theme.textSecondary
                                font.family: root.theme.fontFamily
                                font.pixelSize: 12
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }

                            Text {
                                text: relRow.modelData.published_date
                                color: root.theme.textSecondary
                                font.family: root.theme.fontFamily
                                font.pixelSize: 11
                            }

                            StatusPill {
                                theme: root.theme
                                text: relRow.modelData.status_label
                                tone: relRow.modelData.is_latest ? "info" : "muted"
                            }

                            StatusPill {
                                visible: Boolean(relRow.modelData.channel_label) && relRow.modelData.channel_label !== relRow.modelData.status_label
                                theme: root.theme
                                text: relRow.modelData.channel_label || ""
                                tone: relRow.modelData.channel === "stable" ? "ok" : "warning"
                            }

                            StatusPill {
                                visible: relRow.modelData.is_installed
                                theme: root.theme
                                text: "Installed"
                                tone: "ok"
                            }
                        }

                        MouseArea {
                            id: relMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: arenaBridge.selectRelease(relRow.modelData.tag_name)
                        }
                    }
                }
            }
        }
    }

    // Selected Release Details & Explicit Install / Update Controls
    Rectangle {
        visible: arenaBridge.selectedReleaseTag.length > 0
        Layout.fillWidth: true
        implicitHeight: detailCol.implicitHeight + 32
        radius: root.theme.radiusLarge
        color: root.theme.surface
        border.width: 1
        border.color: root.theme.border

        ColumnLayout {
            id: detailCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 16
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                Text {
                    text: arenaBridge.selectedRelease.name || arenaBridge.selectedReleaseTag
                    color: root.theme.textPrimary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 16
                    font.weight: Font.Bold
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }

                StatusPill {
                    visible: Boolean(arenaBridge.selectedRelease.channel_label)
                    theme: root.theme
                    text: arenaBridge.selectedRelease.channel_label || ""
                    tone: arenaBridge.selectedRelease.channel === "stable" ? "ok" : "warning"
                }

                StatusPill {
                    theme: root.theme
                    text: arenaBridge.selectedRelease.update_label || ""
                    tone: arenaBridge.selectedRelease.update_state === "up-to-date"
                        ? "ok"
                        : (arenaBridge.selectedRelease.update_state === "older-release" ? "warning" : "info")
                }
            }

            Text {
                text: "Tag: " + (arenaBridge.selectedRelease.tag_name || "")
                    + "  ·  Published: " + (arenaBridge.selectedRelease.published_date || "")
                    + "  ·  Commit: " + (arenaBridge.selectedRelease.commit_sha ? arenaBridge.selectedRelease.commit_sha.slice(0, 12) : "pinned on download")
                color: root.theme.textSecondary
                font.family: root.theme.monoFamily
                font.pixelSize: 11
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }

            Text {
                text: arenaBridge.selectedRelease.update_detail || ""
                color: root.theme.textPrimary
                font.family: root.theme.fontFamily
                font.pixelSize: 12
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }

            // Honest Trust & Integrity Box
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: trustTxt.implicitHeight + 16
                radius: root.theme.radiusSmall
                color: root.theme.surfaceSubtle
                border.width: 1
                border.color: root.theme.divider

                Text {
                    id: trustTxt
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.margins: 8
                    text: arenaBridge.selectedRelease.trust_summary || ""
                    color: root.theme.textSecondary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                }
            }

            // Options (Autostart OFF by default, Optional bridge OFF by default)
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 8

                ThemedCheckBox {
                    visible: !arenaBridge.installed
                    theme: root.theme
                    Layout.fillWidth: true
                    checked: root.optAutostart
                    enabled: !arenaBridge.busy
                    onToggled: root.optAutostart = checked
                    text: "Enable autostart at KDE login (off by default)"
                }

                ThemedCheckBox {
                    theme: root.theme
                    Layout.fillWidth: true
                    checked: root.optBuildBridge
                    enabled: !arenaBridge.busy && Boolean(arenaBridge.doctorInfo.bridge_build_ready)
                    onToggled: root.optBuildBridge = checked
                    text: arenaBridge.doctorInfo.bridge_build_ready
                        ? "Build optional native KWin event bridge locally (--build-bridge)"
                        : "Build optional native KWin event bridge (build tools absent — snapshot fallback will be used)"
                }
            }

            // Explicit Action Buttons (wrapping Flow keeps actions reachable on smaller displays)
            Flow {
                Layout.fillWidth: true
                spacing: 10

                Button {
                    text: arenaBridge.installed
                        ? (arenaBridge.selectedRelease.update_state === "up-to-date"
                            ? ("Reinstall " + arenaBridge.selectedReleaseTag)
                            : ("Update to " + arenaBridge.selectedReleaseTag))
                        : ("Install " + arenaBridge.selectedReleaseTag)
                    enabled: !arenaBridge.busy && arenaBridge.selectedReleaseTag.length > 0
                    onClicked: arenaBridge.requestInstallConfirmation(
                        !arenaBridge.installed && root.optAutostart,
                        root.optBuildBridge
                    )
                    background: Rectangle {
                        implicitWidth: Math.max(156, actLbl.implicitWidth + 28)
                        implicitHeight: 36
                        radius: root.theme.radiusSmall
                        color: parent.enabled
                            ? (parent.hovered ? root.theme.primaryHover : root.theme.primary)
                            : root.theme.surfaceSubtle
                    }
                    contentItem: Text {
                        id: actLbl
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
                    text: "Preview Plan (Dry-Run)"
                    enabled: !arenaBridge.busy && arenaBridge.selectedReleaseTag.length > 0
                    onClicked: arenaBridge.previewSelectedRelease(
                        !arenaBridge.installed && root.optAutostart,
                        root.optBuildBridge
                    )
                    background: Rectangle {
                        implicitWidth: 172
                        implicitHeight: 36
                        radius: root.theme.radiusSmall
                        color: parent.hovered ? root.theme.surfaceHover : root.theme.surfaceSubtle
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

            // Release Notes Box (safely sanitized RichText from Markdown — zero remote loads)
            Text {
                text: "Release Notes"
                color: root.theme.textPrimary
                font.family: root.theme.fontFamily
                font.pixelSize: 13
                font.weight: Font.DemiBold
            }

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 240
                radius: root.theme.radiusSmall
                color: root.theme.windowBg
                border.width: 1
                border.color: root.theme.divider
                clip: true

                ScrollView {
                    anchors.fill: parent
                    anchors.margins: 10
                    clip: true
                    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

                    TextArea {
                        readOnly: true
                        selectByMouse: true
                        textFormat: TextEdit.RichText
                        text: arenaBridge.selectedReleaseNotesHtml
                        color: root.theme.textPrimary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 12
                        wrapMode: TextEdit.Wrap
                        background: null
                        onLinkActivated: link => arenaBridge.openSafeExternalUrl(link)
                    }
                }
            }
        }
    }
}
