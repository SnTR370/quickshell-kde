import QtQuick
import QtQuick.Layouts
import Quickshell.Services.SystemTray
import "../../services"
import "../../components"
import "."

ColumnLayout {
    id: root

    property string highlightKey: ""

    readonly property var trayEntries: {
        void(I18n.language);
        const _policies = ConfigService.trayItemPolicies || {};
        const liveItems = SystemTray.items ? SystemTray.items.values : [];
        const seen = {};
        const list = [];

        for (let i = 0; i < liveItems.length; i++) {
            const it = liveItems[i];
            if (!it) continue;
            const st = it.status;
            const key = ConfigService.getTrayItemId(it, liveItems);
            if (!key || seen[key]) continue;
            seen[key] = true;
            const stLower = String(st).toLowerCase();
            const isPassive = (st === Status.Passive || st === 0 || stLower === "passive");
            const isAttention = (st === Status.NeedsAttention || st === 2 || stLower === "needsattention");
            const stLabel = isPassive
                ? I18n.tr("settings.tray.statusPassive")
                : (isAttention ? I18n.tr("settings.tray.statusAttention") : I18n.tr("settings.tray.statusActive"));
            // Store live item reference instead of reading it.icon inside the
            // trayEntries array builder so per-item NewIcon updates refresh
            // only that delegate's SvgIcon without tearing down all rows.
            list.push({
                key: key,
                label: it.tooltipTitle || it.title || key,
                liveItem: it,
                connected: true,
                isAttention: isAttention,
                statusText: stLabel
            });
        }

        for (const savedKey in _policies) {
            if (!seen[savedKey] && !ConfigService.isLegacyTrayKeyCovered(savedKey, liveItems)) {
                seen[savedKey] = true;
                list.push({
                    key: savedKey,
                    label: savedKey,
                    liveItem: null,
                    connected: false,
                    isAttention: false,
                    statusText: I18n.tr("settings.tray.statusDisconnected")
                });
            }
        }

        return list;
    }

    Layout.fillWidth: true
    spacing: 18

    SettingsSection {
        title: I18n.tr("settings.tray.title")
        description: I18n.tr("settings.tray.desc")
        sectionKey: "tray-items"
        activeHighlightKey: root.highlightKey

        Text {
            visible: root.trayEntries.length === 0
            text: I18n.tr("settings.tray.empty")
            color: Theme.foregroundMuted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeSmall
        }

        Repeater {
            model: root.trayEntries

            ColumnLayout {
                id: trayEntryRow
                required property var modelData
                required property int index
                readonly property string activePolicy: {
                    const _p = ConfigService.trayItemPolicies;
                    return ConfigService.getTrayItemPolicy(trayEntryRow.modelData.key);
                }
                Layout.fillWidth: true
                spacing: 8

                Rectangle {
                    visible: trayEntryRow.index > 0
                    Layout.fillWidth: true
                    Layout.preferredHeight: 1
                    color: Theme.divider
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10

                    Rectangle {
                        implicitWidth: 30
                        implicitHeight: 30
                        radius: Theme.radiusSmall
                        color: Theme.subtleFill
                        border.width: 1
                        border.color: Theme.divider

                        SvgIcon {
                            anchors.centerIn: parent
                            icon: (trayEntryRow.modelData.liveItem && trayEntryRow.modelData.liveItem.icon && String(trayEntryRow.modelData.liveItem.icon).length > 0)
                                ? String(trayEntryRow.modelData.liveItem.icon)
                                : "application-x-executable"
                            fallbackIcon: "application-x-executable"
                            size: 16
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        spacing: 2

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6

                            Text {
                                text: trayEntryRow.modelData.label
                                color: trayEntryRow.modelData.connected ? Theme.foreground : Theme.foregroundMuted
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeSmall + 1
                                font.weight: Font.Medium
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                            }

                            Badge {
                                text: trayEntryRow.modelData.statusText
                                badgeColor: trayEntryRow.modelData.connected
                                    ? (trayEntryRow.modelData.isAttention ? Theme.warning : Theme.primary)
                                    : Theme.foregroundMuted
                            }
                        }

                        Text {
                            text: trayEntryRow.modelData.key
                            color: Theme.foregroundMuted
                            font.family: Theme.fontFamilyMono
                            font.pixelSize: Math.max(9, Theme.fontSizeCaption - 1)
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                    }

                    SettingsSegmentedControl {
                        itemHeight: 26
                        currentId: trayEntryRow.activePolicy
                        options: [
                            { id: "auto", label: I18n.tr("common.auto") },
                            { id: "always", label: I18n.tr("settings.tray.alwaysVisible") },
                            { id: "hidden", label: I18n.tr("settings.tray.hidden") }
                        ]
                        onSelected: polId => ConfigService.setTrayItemPolicy(trayEntryRow.modelData.key, polId)
                    }
                }
            }
        }
    }
}
