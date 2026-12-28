import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "."

ColumnLayout {
    id: root

    property string highlightKey: ""
    property bool compact: false
    // Session-only preview selection (never persisted or auto-applied on click)
    property string pendingPresetId: ""
    property string presetResultMessage: ""

    function localizedPresetName(preset) {
        if (!preset) return "";
        const key = "preset." + preset.id + ".name";
        const translated = I18n.tr(key);
        return translated !== key ? translated : preset.name;
    }

    function localizedPresetDesc(preset) {
        if (!preset) return "";
        const key = "preset." + preset.id + ".desc";
        const translated = I18n.tr(key);
        return translated !== key ? translated : preset.description;
    }

    Layout.fillWidth: true
    spacing: 18

    SettingsSection {
        title: I18n.tr("settings.layout.title")
        description: I18n.tr("settings.layout.desc")
        sectionKey: "presets"
        activeHighlightKey: root.highlightKey

        GridLayout {
            Layout.fillWidth: true
            columns: root.compact ? 1 : 3
            columnSpacing: 10
            rowSpacing: 10

            Repeater {
                model: ConfigService.layoutPresetList

                Rectangle {
                    id: presetBtn
                    required property var modelData
                    readonly property bool isActive: ConfigService.layoutPresetMatches(modelData.id)
                    readonly property bool isPending: root.pendingPresetId === modelData.id
                    readonly property var barSpec: modelData.bar || ({})
                    readonly property var dockSpec: modelData.dock || ({})
                    readonly property string displayName: {
                        void(I18n.language);
                        return root.localizedPresetName(modelData);
                    }
                    readonly property string displayDesc: {
                        void(I18n.language);
                        return root.localizedPresetDesc(modelData);
                    }

                    Layout.fillWidth: true
                    implicitHeight: 164
                    radius: Theme.radiusMedium
                    color: presetBtn.isPending
                        ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.22 : 0.14)
                        : (presetBtn.isActive
                            ? Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.12 : 0.08)
                            : (prMouse.pressed ? Theme.pressFill : (prMouse.containsMouse ? Theme.hoverFill : Theme.alpha(Theme.background, Theme.isDarkTheme ? 0.28 : 0.45))))
                    border.width: (presetBtn.isPending || presetBtn.isActive) ? 2 : 1
                    border.color: presetBtn.isPending
                        ? Theme.primary
                        : (presetBtn.isActive ? Theme.alpha(Theme.primary, 0.55) : Theme.glassBorder)

                    Behavior on color { enabled: !Theme.reducedMotion; ColorAnimation { duration: Theme.animDurationFast } }
                    Behavior on border.color { enabled: !Theme.reducedMotion; ColorAnimation { duration: Theme.animDurationFast } }

                    activeFocusOnTab: true
                    Accessible.role: Accessible.Button
                    Accessible.name: presetBtn.displayName
                    Accessible.checked: presetBtn.isActive
                    Accessible.focusable: true
                    Accessible.focused: presetBtn.activeFocus
                    Accessible.onPressAction: {
                        root.presetResultMessage = "";
                        root.pendingPresetId = presetBtn.modelData.id;
                    }

                    Keys.onPressed: event => {
                        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) {
                            event.accepted = true;
                            root.presetResultMessage = "";
                            root.pendingPresetId = presetBtn.modelData.id;
                        }
                    }

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 10
                        spacing: 8

                        // Miniature visual desktop representation
                        Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: 68
                            radius: Theme.radiusSmall
                            color: Theme.alpha(Theme.background, Theme.isDarkTheme ? 0.65 : 0.80)
                            border.width: 1
                            border.color: Theme.divider
                            clip: true

                            Rectangle {
                                anchors.fill: parent
                                gradient: Gradient {
                                    orientation: Gradient.Horizontal
                                    GradientStop { position: 0.0; color: Theme.alpha(Theme.primary, 0.14) }
                                    GradientStop { position: 1.0; color: Theme.alpha(Theme.accent, 0.10) }
                                }
                            }

                            Rectangle {
                                anchors.horizontalCenter: parent.horizontalCenter
                                anchors.verticalCenter: parent.verticalCenter
                                width: parent.width * 0.54
                                height: 28
                                radius: 4
                                color: Theme.alpha(Theme.foreground, Theme.isDarkTheme ? 0.08 : 0.12)
                                border.width: 1
                                border.color: Theme.divider
                            }

                            Rectangle {
                                visible: presetBtn.barSpec.enabled !== false
                                anchors.top: presetBtn.barSpec.edge === "top" ? parent.top : undefined
                                anchors.bottom: presetBtn.barSpec.edge === "bottom" ? parent.bottom : undefined
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.margins: presetBtn.barSpec.floating ? 5 : 0
                                height: presetBtn.barSpec.floating ? 8 : 10
                                radius: presetBtn.barSpec.floating ? 4 : 0
                                color: Theme.alpha(Theme.primary, 0.72)
                            }

                            Rectangle {
                                visible: presetBtn.dockSpec.enabled === true
                                anchors.bottom: parent.bottom
                                anchors.horizontalCenter: parent.horizontalCenter
                                anchors.bottomMargin: presetBtn.dockSpec.floating ? 5 : 0
                                width: presetBtn.dockSpec.autoHide ? 44 : 62
                                height: presetBtn.dockSpec.autoHide ? 7 : 12
                                radius: presetBtn.dockSpec.floating ? 4 : 0
                                opacity: presetBtn.dockSpec.autoHide ? 0.65 : 1.0
                                color: Theme.alpha(Theme.accent, 0.78)
                                border.width: presetBtn.dockSpec.autoHide ? 1 : 0
                                border.color: Theme.foregroundMuted
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6

                            SvgIcon {
                                icon: presetBtn.modelData.icon
                                fallbackIcon: "preferences-desktop"
                                size: 14
                                color: Theme.primary
                            }

                            Text {
                                text: presetBtn.displayName
                                color: Theme.foreground
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeSmall + 1
                                font.weight: Font.DemiBold
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }

                            Badge {
                                visible: presetBtn.isActive
                                text: I18n.tr("common.active")
                                badgeColor: Theme.primary
                            }

                            Badge {
                                visible: presetBtn.isPending && !presetBtn.isActive
                                text: I18n.tr("common.preview")
                                badgeColor: Theme.accent
                            }
                        }

                        Text {
                            text: presetBtn.displayDesc
                            color: Theme.foregroundMuted
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSizeCaption
                            wrapMode: Text.Wrap
                            elide: Text.ElideRight
                            maximumLineCount: 3
                            Layout.fillWidth: true
                        }
                    }

                    MouseArea {
                        id: prMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            root.presetResultMessage = "";
                            root.pendingPresetId = presetBtn.modelData.id;
                        }
                    }
                }
            }
        }

        // Exact change preview before applying anything
        Rectangle {
            id: presetPreview
            visible: root.pendingPresetId !== ""
            Layout.fillWidth: true
            implicitHeight: previewCol.implicitHeight + 20
            radius: Theme.radiusSmall
            color: Theme.alpha(Theme.background, Theme.isDarkTheme ? 0.36 : 0.55)
            border.color: Theme.alpha(Theme.primary, 0.45)
            border.width: 1

            readonly property var pendingChanges: root.pendingPresetId !== ""
                ? (ConfigService.getLayoutPresetDiff(root.pendingPresetId) || [])
                : []

            ColumnLayout {
                id: previewCol
                anchors.fill: parent
                anchors.margins: 10
                spacing: 8

                Text {
                    readonly property var pendingPreset: root.pendingPresetId !== ""
                        ? ConfigService.getLayoutPreset(root.pendingPresetId)
                        : null
                    text: I18n.tr("settings.layout.whatChanges", {
                        name: pendingPreset ? root.localizedPresetName(pendingPreset) : ""
                    })
                    color: Theme.foreground
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall + 1
                    font.weight: Font.DemiBold
                }

                Text {
                    visible: presetPreview.pendingChanges.length === 0
                    text: I18n.tr("settings.layout.alreadyActive")
                    color: Theme.foregroundMuted
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                Repeater {
                    model: presetPreview.pendingChanges

                    RowLayout {
                        id: changeRow
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: 6

                        Text {
                            text: changeRow.modelData.label
                            color: Theme.foregroundMuted
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSizeCaption
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }

                        Text {
                            text: changeRow.modelData.fromText
                            color: Theme.foregroundMuted
                            font.family: Theme.fontFamilyMono
                            font.pixelSize: Theme.fontSizeCaption
                            elide: Text.ElideMiddle
                        }

                        Text {
                            text: "→"
                            color: Theme.foregroundMuted
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSizeCaption
                        }

                        Text {
                            text: changeRow.modelData.toText
                            color: Theme.foreground
                            font.family: Theme.fontFamilyMono
                            font.pixelSize: Theme.fontSizeCaption
                            font.weight: Font.DemiBold
                            elide: Text.ElideMiddle
                        }
                    }
                }

                Text {
                    visible: root.presetResultMessage !== ""
                    text: root.presetResultMessage
                    color: Theme.primary
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSmall
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Item { Layout.fillWidth: true }

                    IconButton {
                        text: I18n.tr("common.cancel")
                        size: 28
                        radius: Theme.radiusSmall
                        backgroundColor: Theme.subtleFill
                        iconColor: Theme.foreground
                        onClicked: {
                            root.pendingPresetId = "";
                            root.presetResultMessage = "";
                        }
                    }

                    IconButton {
                        text: I18n.tr("settings.layout.applyPreset")
                        size: 28
                        radius: Theme.radiusSmall
                        enabled: presetPreview.pendingChanges.length > 0
                        backgroundColor: enabled ? Theme.primary : Theme.surfaceVariant
                        iconColor: enabled ? Theme.contrastColor(Theme.primary) : Theme.foregroundMuted
                        onClicked: {
                            const res = ConfigService.applyLayoutPreset(root.pendingPresetId);
                            root.presetResultMessage = res.ok
                                ? (res.alreadyActive ? I18n.tr("settings.layout.alreadyActiveMsg") : I18n.tr("settings.layout.applied"))
                                : I18n.tr("settings.layout.applyError", { reason: res.reason });
                        }
                    }
                }
            }
        }
    }
}
