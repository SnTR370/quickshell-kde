import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "."

ColumnLayout {
    id: root

    property string highlightKey: ""
    property bool compact: false
    signal navigateRequested(string pageId, string subpageId, string sectionKey)

    readonly property string effectiveThemeId: ThemeService.appliedThemeId.length > 0
        ? ThemeService.appliedThemeId
        : Theme.activeThemeId

    Layout.fillWidth: true
    spacing: 18

    // 1. Themes
    SettingsSection {
        title: "Theme"
        description: "Select a visual identity for the shell. The active highlight reflects the actually applied theme."
        sectionKey: "themes"
        activeHighlightKey: root.highlightKey

        // Honest error banner when theme loading fails
        Rectangle {
            visible: ThemeService.lastThemeError.length > 0
            Layout.fillWidth: true
            implicitHeight: errRow.implicitHeight + 16
            radius: Theme.radiusSmall
            color: Theme.alpha(Theme.error, 0.14)
            border.width: 1
            border.color: Theme.alpha(Theme.error, 0.45)

            RowLayout {
                id: errRow
                anchors.fill: parent
                anchors.margins: 8
                spacing: 8

                SvgIcon {
                    icon: "dialog-warning"
                    size: 16
                    color: Theme.error
                }

                Text {
                    text: "Theme could not be applied: " + ThemeService.lastThemeError
                    color: Theme.error
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeCaption
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }
        }

        GridLayout {
            Layout.fillWidth: true
            columns: root.compact ? 2 : 3
            columnSpacing: 10
            rowSpacing: 10

            Repeater {
                model: ThemeService.availableThemes

                Rectangle {
                    id: themeCard
                    required property var modelData
                    readonly property bool isApplied: root.effectiveThemeId === modelData.id
                    readonly property bool isLoadingThis: ThemeService.themeLoadInFlight && ThemeService.requestedThemeId === modelData.id
                    readonly property color swatchBg: modelData.swatchBg || Theme.background
                    readonly property color swatchAccent: modelData.swatchAccent || Theme.primary

                    Layout.fillWidth: true
                    implicitHeight: 92
                    radius: Theme.radiusMedium
                    color: themeCard.isApplied
                        ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.18 : 0.12)
                        : (tMouse.pressed ? Theme.pressFill : (tMouse.containsMouse ? Theme.hoverFill : Theme.alpha(Theme.background, Theme.isDarkTheme ? 0.30 : 0.45)))
                    border.width: themeCard.isApplied ? 2 : 1
                    border.color: themeCard.isApplied
                        ? Theme.primary
                        : (themeCard.activeFocus ? Theme.alpha(Theme.primary, 0.72) : Theme.glassBorder)

                    Behavior on color { enabled: !Theme.reducedMotion; ColorAnimation { duration: Theme.animDurationFast } }
                    Behavior on border.color { enabled: !Theme.reducedMotion; ColorAnimation { duration: Theme.animDurationFast } }

                    activeFocusOnTab: true
                    Accessible.role: Accessible.Button
                    Accessible.name: "Theme " + themeCard.modelData.name
                    Accessible.checked: themeCard.isApplied
                    Accessible.focusable: true
                    Accessible.focused: themeCard.activeFocus
                    Accessible.onPressAction: ThemeService.saveThemeSelection(themeCard.modelData.id)

                    Keys.onPressed: event => {
                        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) {
                            event.accepted = true;
                            ThemeService.saveThemeSelection(themeCard.modelData.id);
                        }
                    }

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 8
                        spacing: 7

                        // Mini desktop glass swatch preview
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            radius: Theme.radiusSmall
                            color: themeCard.swatchBg
                            border.width: 1
                            border.color: Theme.alpha(themeCard.swatchAccent, 0.35)
                            clip: true

                            // Subtle accent wash
                            Rectangle {
                                anchors.right: parent.right
                                anchors.top: parent.top
                                width: parent.width * 0.55
                                height: parent.height
                                gradient: Gradient {
                                    orientation: Gradient.Horizontal
                                    GradientStop { position: 0.0; color: "transparent" }
                                    GradientStop { position: 1.0; color: Theme.alpha(themeCard.swatchAccent, 0.24) }
                                }
                            }

                            // Mini bar strip
                            Rectangle {
                                anchors.top: parent.top
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.margins: 5
                                height: 6
                                radius: 3
                                color: Theme.alpha(themeCard.swatchAccent, 0.32)

                                Rectangle {
                                    anchors.left: parent.left
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.leftMargin: 3
                                    width: 14
                                    height: 3
                                    radius: 1.5
                                    color: themeCard.swatchAccent
                                }
                            }

                            // Mini floating dock pill
                            Rectangle {
                                anchors.bottom: parent.bottom
                                anchors.horizontalCenter: parent.horizontalCenter
                                anchors.bottomMargin: 5
                                width: 42
                                height: 10
                                radius: 4
                                color: Theme.alpha(themeCard.swatchAccent, 0.24)
                                border.width: 1
                                border.color: Theme.alpha(themeCard.swatchAccent, 0.5)

                                Row {
                                    anchors.centerIn: parent
                                    spacing: 4
                                    Repeater {
                                        model: 4
                                        Rectangle {
                                            required property int index
                                            width: 5
                                            height: 5
                                            radius: 1.5
                                            color: index === 1 ? themeCard.swatchAccent : Theme.alpha(themeCard.swatchAccent, 0.65)
                                        }
                                    }
                                }
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6

                            Rectangle {
                                implicitWidth: 10
                                implicitHeight: 10
                                radius: 5
                                color: themeCard.swatchAccent
                            }

                            Text {
                                text: themeCard.modelData.name
                                color: Theme.foreground
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeSmall
                                font.weight: themeCard.isApplied ? Font.DemiBold : Font.Medium
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }

                            Text {
                                visible: themeCard.isLoadingThis
                                text: "Applying…"
                                color: Theme.primary
                                font.family: Theme.fontFamily
                                font.pixelSize: Math.max(9, Theme.fontSizeCaption - 1)
                            }

                            SvgIcon {
                                visible: themeCard.isApplied && !themeCard.isLoadingThis
                                icon: "checkmark"
                                size: 13
                                color: Theme.primary
                            }
                        }
                    }

                    MouseArea {
                        id: tMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: ThemeService.saveThemeSelection(themeCard.modelData.id)
                    }
                }
            }
        }
    }

    // 2. Visual Effects & Motion
    SettingsSection {
        title: "Visual Effects & Motion"
        sectionKey: "effects"
        activeHighlightKey: root.highlightKey

        SettingsRow {
            title: "KWin Background Blur"
            description: "Applies compositor frosted-glass blur behind translucent surfaces (Bar, Dock, Control Center, and popups)."

            SettingsSwitch {
                checked: ConfigService.blurEnabled
                accessibleName: "KWin Background Blur"
                onToggled: ConfigService.setBlurEnabled(!ConfigService.blurEnabled)
            }
        }

        SettingsRow {
            showDivider: true
            title: "Reduced Motion"
            description: "Disables shell pop-in, scale, and bounce animations across the bar, dock, control center, and popups for instant transitions."

            SettingsSwitch {
                checked: ConfigService.reducedMotion
                accessibleName: "Reduced Motion"
                onToggled: ConfigService.setReducedMotion(!ConfigService.reducedMotion)
            }
        }
    }

    // 3. Cross-navigation to canonical per-surface appearance pages (no duplicate controls)
    SettingsSection {
        title: "Surface Sizing & Opacity"
        description: "Each shell surface keeps its own independent size, glass opacity, and reset controls on its dedicated page."

        Flow {
            Layout.fillWidth: true
            spacing: 8

            IconButton {
                text: "Top Bar Appearance"
                icon: "view-split-top-bottom"
                size: 30
                radius: Theme.radiusSmall
                backgroundColor: Theme.subtleFill
                iconColor: Theme.foreground
                onClicked: root.navigateRequested("bar", "", "appearance")
            }

            IconButton {
                text: "Dock Appearance"
                icon: "view-grid"
                size: 30
                radius: Theme.radiusSmall
                backgroundColor: Theme.subtleFill
                iconColor: Theme.foreground
                onClicked: root.navigateRequested("dock", "appearance", "dock-appearance")
            }

            IconButton {
                text: "Control Center Appearance"
                icon: "configure"
                size: 30
                radius: Theme.radiusSmall
                backgroundColor: Theme.subtleFill
                iconColor: Theme.foreground
                onClicked: root.navigateRequested("controlcenter", "", "cc-appearance")
            }
        }
    }
}
