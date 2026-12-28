import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "."

ColumnLayout {
    id: root

    property string highlightKey: ""

    readonly property bool hasCustomOpacity: ConfigService.hasSurfaceOpacityOverride("controlCenter")

    Layout.fillWidth: true
    spacing: 18

    // Contextual Live Control Center Preview
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: ccPreviewSurface.implicitHeight + 28
        radius: Theme.radiusMedium
        clip: true
        border.width: 1
        border.color: Theme.divider
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0.0; color: Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.34 : 0.26) }
            GradientStop { position: 0.5; color: Theme.alpha(Theme.accent, Theme.isDarkTheme ? 0.24 : 0.18) }
            GradientStop { position: 1.0; color: Theme.alpha(Theme.success, Theme.isDarkTheme ? 0.26 : 0.20) }
        }

        Surface {
            id: ccPreviewSurface
            anchors.centerIn: parent
            readonly property real pScale: ConfigService.controlCenterScale
            width: Math.min(parent.width - 28, Math.round(386 * pScale * 0.72))
            implicitHeight: ccPreviewCol.implicitHeight + Math.round(20 * pScale)
            elevation: 2
            radius: Theme.radiusLarge
            color: Theme.alpha(Theme.background, ConfigService.controlCenterOpacity)
            border.color: Theme.glassBorder
            border.width: 1

            ColumnLayout {
                id: ccPreviewCol
                anchors.fill: parent
                anchors.margins: Math.max(8, Math.round(10 * ccPreviewSurface.pScale))
                spacing: Math.max(5, Math.round(7 * ccPreviewSurface.pScale))

                RowLayout {
                    Layout.fillWidth: true
                    spacing: Math.max(5, Math.round(7 * ccPreviewSurface.pScale))

                    SvgIcon {
                        icon: "configure"
                        size: Math.max(12, Math.round(14 * ccPreviewSurface.pScale))
                        color: Theme.primary
                    }

                    Text {
                        text: I18n.tr("settings.cc.previewTitle")
                        color: Theme.foreground
                        font.family: Theme.fontFamily
                        font.pixelSize: Math.max(10, Math.round(12 * ccPreviewSurface.pScale))
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }

                    Text {
                        text: Math.round(386 * ccPreviewSurface.pScale) + " px • " + Math.round(ConfigService.controlCenterOpacity * 100) + "%"
                        color: Theme.foregroundMuted
                        font.family: Theme.fontFamilyMono
                        font.pixelSize: Math.max(9, Math.round(10 * ccPreviewSurface.pScale))
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: Math.max(5, Math.round(7 * ccPreviewSurface.pScale))

                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: Math.max(22, Math.round(28 * ccPreviewSurface.pScale))
                        radius: Theme.radiusSmall
                        color: Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.22 : 0.14)
                        border.width: 1
                        border.color: Theme.alpha(Theme.primary, 0.45)

                        Text {
                            anchors.centerIn: parent
                            text: I18n.tr("cc.tileNetwork")
                            color: Theme.foreground
                            font.family: Theme.fontFamily
                            font.pixelSize: Math.max(9, Math.round(11 * ccPreviewSurface.pScale))
                            font.weight: Font.Medium
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: Math.max(22, Math.round(28 * ccPreviewSurface.pScale))
                        radius: Theme.radiusSmall
                        color: Theme.subtleFill
                        border.width: 1
                        border.color: Theme.divider

                        Text {
                            anchors.centerIn: parent
                            text: I18n.tr("cc.tileAudio")
                            color: Theme.foreground
                            font.family: Theme.fontFamily
                            font.pixelSize: Math.max(9, Math.round(11 * ccPreviewSurface.pScale))
                            font.weight: Font.Medium
                        }
                    }
                }

                // Mini volume slider bar demonstrating crisp foreground unaffected by background alpha
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: Math.max(6, Math.round(7 * ccPreviewSurface.pScale))
                    radius: Math.round(implicitHeight / 2)
                    color: Theme.surfaceVariant

                    Rectangle {
                        anchors.left: parent.left
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        width: parent.width * 0.68
                        radius: parent.radius
                        color: Theme.primary
                    }
                }
            }
        }
    }

    SettingsSection {
        title: I18n.tr("settings.cc.sectionTitle")
        description: I18n.tr("settings.cc.sectionDesc")
        sectionKey: "cc-appearance"
        activeHighlightKey: root.highlightKey
        actionText: I18n.tr("settings.cc.reset")
        actionIcon: "edit-undo"
        actionTooltip: I18n.tr("settings.cc.resetTooltip")
        onActionClicked: ConfigService.resetControlCenterAppearance()

        SettingsSliderRow {
            title: I18n.tr("settings.cc.scale")
            description: I18n.tr("settings.cc.scaleDesc")
            minimumValue: 0.80
            maximumValue: 1.30
            stepSize: 0.05
            value: ConfigService.controlCenterScale
            valueText: Math.round(ConfigService.controlCenterScale * 100) + "%"
            onValueModified: val => ConfigService.setControlCenterScale(parseFloat(val.toFixed(2)))
        }

        SettingsSliderRow {
            showDivider: true
            title: I18n.tr("settings.cc.opacity")
            description: root.hasCustomOpacity
                ? (I18n.tr("common.customOverride") + " · " + I18n.tr("settings.cc.opacityDesc"))
                : (I18n.tr("common.followingGlobal") + " · " + I18n.tr("settings.cc.opacityDesc"))
            minimumValue: 0.20
            maximumValue: 1.00
            stepSize: 0.02
            value: ConfigService.controlCenterOpacity
            valueText: Math.round(ConfigService.controlCenterOpacity * 100) + "%"
            showResetAction: root.hasCustomOpacity
            resetActionText: I18n.tr("common.followGlobal")
            onValueModified: val => ConfigService.setControlCenterOpacity(parseFloat(val.toFixed(2)))
            onResetRequested: ConfigService.clearSurfaceOpacityOverride("controlCenter")
        }
    }
}
