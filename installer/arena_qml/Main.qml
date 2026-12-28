import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

ApplicationWindow {
    id: win

    width: 960
    height: 660
    minimumWidth: 720
    minimumHeight: 500
    visible: true
    title: "QS-KDE Arena Manager"
    color: pal.windowBg

    Component.onCompleted: {
        if (Screen.desktopAvailableWidth > 0) {
            win.width = Math.max(win.minimumWidth, Math.min(960, Screen.desktopAvailableWidth - 40));
        }
        if (Screen.desktopAvailableHeight > 0) {
            win.height = Math.max(win.minimumHeight, Math.min(660, Screen.desktopAvailableHeight - 60));
        }
    }

    property string activePage: "overview"
    property string pendingActionId: ""
    property string pendingTitle: ""
    property string pendingPreviewText: ""
    property bool pendingDestructive: false

    ThemePalette {
        id: pal
        dark: arenaBridge.isDarkTheme
    }

    readonly property var navItems: [
        { id: "overview", title: "Overview", subtitle: "Installation state, launch controls, and quick actions" },
        { id: "releases", title: "Releases", subtitle: "Official GitHub releases from " + arenaBridge.canonicalRepo },
        { id: "recovery", title: "Installed & Recovery", subtitle: "Rollback, repair, autostart, and clean uninstall" },
        { id: "diagnostics", title: "Diagnostics & Logs", subtitle: "Host dependency checks and live Arena output" }
    ]

    function currentNavMeta() {
        for (let i = 0; i < navItems.length; i++) {
            if (navItems[i].id === activePage) return navItems[i];
        }
        return navItems[0];
    }

    Connections {
        target: arenaBridge
        function onPreviewReady(actionId, title, previewText, isDestructive) {
            win.pendingActionId = actionId;
            win.pendingTitle = title;
            win.pendingPreviewText = previewText;
            win.pendingDestructive = isDestructive;
            confirmDialog.open();
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // =====================================================================
        // LEFT SIDEBAR NAVIGATION (matches QS-KDE Settings hierarchy)
        // =====================================================================
        Rectangle {
            Layout.preferredWidth: win.width >= 900 ? 232 : 204
            Layout.fillHeight: true
            color: pal.sidebarBg

            Rectangle {
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.right: parent.right
                width: 1
                color: pal.divider
            }

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 16
                spacing: 14

                // Brand header with official QS-KDE emblem
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10

                    Image {
                        visible: arenaBridge.appIconUrl.length > 0
                        source: arenaBridge.appIconUrl
                        Layout.preferredWidth: 34
                        Layout.preferredHeight: 34
                        sourceSize.width: 68
                        sourceSize.height: 68
                        fillMode: Image.PreserveAspectFit
                        smooth: true
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1

                        Text {
                            text: "QS-KDE"
                            color: pal.textPrimary
                            font.family: pal.fontFamily
                            font.pixelSize: 17
                            font.weight: Font.Bold
                        }

                        Text {
                            text: "Arena Manager · v" + arenaBridge.managerVersion
                            color: pal.textSecondary
                            font.family: pal.fontFamily
                            font.pixelSize: 12
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                    }
                }

                // Current status compact indicator
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: sideStatusCol.implicitHeight + 16
                    radius: pal.radiusMedium
                    color: pal.surface
                    border.width: 1
                    border.color: pal.border

                    ColumnLayout {
                        id: sideStatusCol
                        anchors.fill: parent
                        anchors.margins: 10
                        spacing: 4

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6

                            Rectangle {
                                width: 8
                                height: 8
                                radius: 4
                                color: arenaBridge.needsRepair
                                    ? pal.warning
                                    : (arenaBridge.installed ? pal.success : pal.textSecondary)
                            }

                            Text {
                                text: arenaBridge.installed
                                    ? ("Installed: " + arenaBridge.currentVersion)
                                    : "Not installed"
                                color: pal.textPrimary
                                font.family: pal.fontFamily
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                        }

                        Text {
                            text: arenaBridge.shellRunning
                                ? "Managed shell running"
                                : (arenaBridge.installed ? "Managed shell stopped" : "Ready to install official release")
                            color: pal.textSecondary
                            font.family: pal.fontFamily
                            font.pixelSize: 11
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                    }
                }

                // Navigation entries
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4

                    Repeater {
                        model: win.navItems

                        Rectangle {
                            id: navRow
                            required property var modelData
                            readonly property bool active: win.activePage === modelData.id

                            Layout.fillWidth: true
                            implicitHeight: 38
                            radius: pal.radiusSmall
                            activeFocusOnTab: true
                            color: navRow.active
                                ? pal.primarySubtle
                                : (navMouse.containsMouse ? pal.surfaceHover : "transparent")
                            border.width: (navRow.active || navRow.activeFocus) ? 1 : 0
                            border.color: navRow.activeFocus
                                ? pal.primary
                                : Qt.rgba(pal.primary.r, pal.primary.g, pal.primary.b, 0.35)

                            Keys.onReturnPressed: win.activePage = navRow.modelData.id
                            Keys.onSpacePressed: win.activePage = navRow.modelData.id

                            Rectangle {
                                visible: navRow.active
                                anchors.left: parent.left
                                anchors.verticalCenter: parent.verticalCenter
                                anchors.leftMargin: 3
                                width: 3
                                height: 18
                                radius: 1.5
                                color: pal.primary
                            }

                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.leftMargin: 14
                                anchors.rightMargin: 10
                                text: navRow.modelData.title
                                color: navRow.active ? pal.textPrimary : pal.textSecondary
                                font.family: pal.fontFamily
                                font.pixelSize: 13
                                font.weight: navRow.active ? Font.DemiBold : Font.Medium
                                elide: Text.ElideRight
                            }

                            MouseArea {
                                id: navMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: win.activePage = navRow.modelData.id
                            }
                        }
                    }
                }

                Item { Layout.fillHeight: true }

                // Appearance switcher (System / Dark / Light)
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 6

                    Text {
                        text: "APPEARANCE"
                        color: pal.textSecondary
                        font.family: pal.fontFamily
                        font.pixelSize: 10
                        font.weight: Font.DemiBold
                        font.letterSpacing: 0.7
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 4

                        Repeater {
                            model: [
                                { id: "system", label: "Auto" },
                                { id: "dark", label: "Dark" },
                                { id: "light", label: "Light" }
                            ]

                            Rectangle {
                                id: themeBtn
                                required property var modelData
                                readonly property bool selected: arenaBridge.themeMode === modelData.id

                                Layout.fillWidth: true
                                implicitHeight: 28
                                radius: pal.radiusSmall
                                color: themeBtn.selected ? pal.primary : pal.surface
                                border.width: 1
                                border.color: themeBtn.selected ? pal.primary : pal.border

                                Text {
                                    anchors.centerIn: parent
                                    text: themeBtn.modelData.label
                                    color: themeBtn.selected ? pal.textOnAccent : pal.textPrimary
                                    font.family: pal.fontFamily
                                    font.pixelSize: 11
                                    font.weight: themeBtn.selected ? Font.DemiBold : Font.Medium
                                }

                                MouseArea {
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: arenaBridge.setThemeMode(themeBtn.modelData.id)
                                }
                            }
                        }
                    }

                    Text {
                        text: "Independent of QS-KDE runtime"
                        color: pal.textSecondary
                        font.family: pal.fontFamily
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
            }
        }

        // =====================================================================
        // RIGHT MAIN CONTENT PANE
        // =====================================================================
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            // Top Page Header
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 68
                color: pal.windowBg

                Rectangle {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    height: 1
                    color: pal.divider
                }

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 24
                    anchors.rightMargin: 24
                    spacing: 12

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2

                        Text {
                            text: win.currentNavMeta().title
                            color: pal.textPrimary
                            font.family: pal.fontFamily
                            font.pixelSize: 18
                            font.weight: Font.Bold
                        }

                        Text {
                            text: win.currentNavMeta().subtitle
                            color: pal.textSecondary
                            font.family: pal.fontFamily
                            font.pixelSize: 12
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                    }

                    Button {
                        text: "Refresh"
                        enabled: !arenaBridge.busy
                        onClicked: {
                            arenaBridge.refreshStatus();
                            if (win.activePage === "releases") arenaBridge.refreshReleases();
                        }
                        background: Rectangle {
                            implicitWidth: 84
                            implicitHeight: 32
                            radius: pal.radiusSmall
                            color: parent.down ? pal.surfaceHover : (parent.hovered ? pal.surfaceHover : pal.surface)
                            border.width: 1
                            border.color: pal.border
                        }
                        contentItem: Text {
                            text: parent.text
                            color: parent.enabled ? pal.textPrimary : pal.textSecondary
                            font.family: pal.fontFamily
                            font.pixelSize: 12
                            font.weight: Font.Medium
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                    }
                }
            }

            // Busy / Progress Strip
            Rectangle {
                visible: arenaBridge.busy
                Layout.fillWidth: true
                implicitHeight: 42
                color: pal.primarySubtle

                Rectangle {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    height: 1
                    color: pal.divider
                }

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 24
                    anchors.rightMargin: 24
                    spacing: 12

                    BusyIndicator {
                        running: arenaBridge.busy
                        implicitWidth: 20
                        implicitHeight: 20
                    }

                    Text {
                        text: arenaBridge.busyLabel || "Working…"
                        color: pal.textPrimary
                        font.family: pal.fontFamily
                        font.pixelSize: 12
                        font.weight: Font.Medium
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }

                    ProgressBar {
                        visible: arenaBridge.progressValue >= 0
                        from: 0
                        to: 1
                        value: Math.max(0, arenaBridge.progressValue)
                        Layout.preferredWidth: 160
                    }
                }
            }

            // Operation Result Feedback Banner
            Rectangle {
                visible: arenaBridge.bannerText.length > 0 && !arenaBridge.busy
                Layout.fillWidth: true
                implicitHeight: bannerRow.implicitHeight + 16
                color: arenaBridge.bannerKind === "error"
                    ? pal.dangerSubtle
                    : (arenaBridge.bannerKind === "success" ? pal.successSubtle : pal.primarySubtle)

                Rectangle {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    height: 1
                    color: pal.divider
                }

                RowLayout {
                    id: bannerRow
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.leftMargin: 24
                    anchors.rightMargin: 16
                    spacing: 10

                    Text {
                        text: arenaBridge.bannerText
                        color: arenaBridge.bannerKind === "error"
                            ? pal.danger
                            : (arenaBridge.bannerKind === "success" ? pal.success : pal.textPrimary)
                        font.family: pal.fontFamily
                        font.pixelSize: 12
                        font.weight: Font.Medium
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }

                    Button {
                        visible: arenaBridge.bannerKind === "error" && win.activePage !== "diagnostics"
                        text: "View Logs"
                        onClicked: win.activePage = "diagnostics"
                        background: Rectangle {
                            implicitHeight: 26
                            implicitWidth: 78
                            radius: pal.radiusSmall
                            color: pal.surface
                            border.width: 1
                            border.color: pal.border
                        }
                        contentItem: Text {
                            text: parent.text
                            color: pal.textPrimary
                            font.family: pal.fontFamily
                            font.pixelSize: 11
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                    }

                    Button {
                        text: "Dismiss"
                        onClicked: arenaBridge.dismissBanner()
                        background: Rectangle {
                            implicitHeight: 26
                            implicitWidth: 66
                            radius: pal.radiusSmall
                            color: "transparent"
                        }
                        contentItem: Text {
                            text: parent.text
                            color: pal.textSecondary
                            font.family: pal.fontFamily
                            font.pixelSize: 11
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                    }
                }
            }

            // Single Scrollable Content Owner
            ScrollView {
                id: pageScroll
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                contentWidth: availableWidth
                ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

                Item {
                    width: pageScroll.availableWidth
                    implicitHeight: pageStack.implicitHeight + 48

                    ColumnLayout {
                        id: pageStack
                        anchors.top: parent.top
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.margins: 24
                        spacing: 16

                        OverviewPage {
                            visible: win.activePage === "overview"
                            Layout.fillWidth: true
                            theme: pal
                            onNavigateRequested: pageId => win.activePage = pageId
                        }

                        ReleasesPage {
                            visible: win.activePage === "releases"
                            Layout.fillWidth: true
                            theme: pal
                        }

                        RecoveryPage {
                            visible: win.activePage === "recovery"
                            Layout.fillWidth: true
                            theme: pal
                        }

                        DiagnosticsPage {
                            visible: win.activePage === "diagnostics"
                            Layout.fillWidth: true
                            theme: pal
                        }
                    }
                }
            }
        }
    }

    // =========================================================================
    // DRY-RUN PREVIEW (READ-ONLY) & EXPLICIT CONFIRMATION DIALOG
    // =========================================================================
    Dialog {
        id: confirmDialog
        modal: true
        anchors.centerIn: parent
        width: Math.min(680, win.width - 64)
        height: Math.min(460, win.height - 64)
        padding: 20

        readonly property bool isReadOnlyPreview: win.pendingActionId === ""
        readonly property string confirmActionLabel: {
            if (win.pendingActionId === "uninstall") return "Confirm Uninstall";
            if (win.pendingActionId === "rollback") return "Confirm Rollback";
            if (win.pendingActionId === "repair") return "Confirm Repair";
            if (win.pendingActionId.indexOf("release_apply:update:") === 0) return "Confirm Update";
            if (win.pendingActionId.indexOf("release_apply:install:") === 0) return "Confirm Install";
            return "Confirm";
        }

        background: Rectangle {
            radius: pal.radiusLarge
            color: pal.surface
            border.width: 1
            border.color: pal.border
        }

        contentItem: ColumnLayout {
            spacing: 12

            Text {
                text: win.pendingTitle
                color: pal.textPrimary
                font.family: pal.fontFamily
                font.pixelSize: 16
                font.weight: Font.Bold
                Layout.fillWidth: true
            }

            Text {
                text: confirmDialog.isReadOnlyPreview
                    ? "Dry-run preview only — no installation state, running shell, or autostart settings were modified."
                    : (win.pendingDestructive
                        ? "Review the exact Arena dry-run plan below. Your configuration under ~/.config/quickshell-kde is preserved."
                        : "Review the planned details below before confirming changes.")
                color: confirmDialog.isReadOnlyPreview ? pal.primary : pal.textSecondary
                font.family: pal.fontFamily
                font.pixelSize: 12
                font.weight: confirmDialog.isReadOnlyPreview ? Font.Medium : Font.Normal
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                radius: pal.radiusSmall
                color: pal.windowBg
                border.width: 1
                border.color: pal.border
                clip: true

                ScrollView {
                    anchors.fill: parent
                    anchors.margins: 10
                    clip: true

                    TextArea {
                        readOnly: true
                        selectByMouse: true
                        text: win.pendingPreviewText
                        color: pal.textPrimary
                        font.family: pal.monoFamily
                        font.pixelSize: 11
                        wrapMode: TextEdit.Wrap
                        background: null
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 10

                Item { Layout.fillWidth: true }

                Button {
                    text: confirmDialog.isReadOnlyPreview ? "Close" : "Cancel"
                    onClicked: confirmDialog.close()
                    background: Rectangle {
                        implicitWidth: 88
                        implicitHeight: 34
                        radius: pal.radiusSmall
                        color: confirmDialog.isReadOnlyPreview ? pal.primary : pal.surfaceSubtle
                        border.width: confirmDialog.isReadOnlyPreview ? 0 : 1
                        border.color: pal.border
                    }
                    contentItem: Text {
                        text: parent.text
                        color: confirmDialog.isReadOnlyPreview ? pal.textOnAccent : pal.textPrimary
                        font.family: pal.fontFamily
                        font.pixelSize: 12
                        font.weight: confirmDialog.isReadOnlyPreview ? Font.DemiBold : Font.Medium
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }

                Button {
                    visible: !confirmDialog.isReadOnlyPreview
                    text: confirmDialog.confirmActionLabel
                    enabled: !arenaBridge.busy && !confirmDialog.isReadOnlyPreview
                    onClicked: {
                        const act = win.pendingActionId;
                        confirmDialog.close();
                        arenaBridge.executeConfirmedAction(act);
                    }
                    background: Rectangle {
                        implicitWidth: Math.max(126, confirmActionTxt.implicitWidth + 28)
                        implicitHeight: 34
                        radius: pal.radiusSmall
                        color: win.pendingDestructive ? pal.danger : pal.primary
                    }
                    contentItem: Text {
                        id: confirmActionTxt
                        text: parent.text
                        color: pal.textOnAccent
                        font.family: pal.fontFamily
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
