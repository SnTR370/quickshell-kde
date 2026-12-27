import QtQuick
import QtQuick.Layouts
import "../../services"

Rectangle {
    id: root
    property bool isVertical: false
    property bool acceptPinDrop: false
    property int iconSize: ConfigService.dockIconSize
    readonly property int separatorSpan: Math.max(18, Math.min(44, Math.round(root.iconSize * 0.58)))
    // DOCK-004: lateral displacement along the layout axis, assigned by the
    // Dock magnification controller so separators move apart with the icons.
    property real magnifiedOffset: 0
    readonly property real appliedMagnifiedOffset: root.isVertical ? sepTranslate.y : sepTranslate.x
    readonly property bool dropTargeted: separatorDropArea.containsDrag

    implicitWidth: isVertical ? root.separatorSpan : 1.5
    implicitHeight: isVertical ? 1.5 : root.separatorSpan
    radius: 1

    // Transform-only displacement: rest layout geometry never changes.
    // Phase-locked SmoothedAnimation avoids restart storms during pointer sweeps.
    transform: Translate {
        id: sepTranslate
        x: root.isVertical ? 0 : root.magnifiedOffset
        y: root.isVertical ? root.magnifiedOffset : 0
        Behavior on x {
            SmoothedAnimation {
                velocity: -1
                duration: Theme.motionDuration(110)
                reversingMode: SmoothedAnimation.Immediate
            }
        }
        Behavior on y {
            SmoothedAnimation {
                velocity: -1
                duration: Theme.motionDuration(110)
                reversingMode: SmoothedAnimation.Immediate
            }
        }
    }
    color: dropTargeted ? Theme.primary : Theme.divider
    Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }
    Layout.alignment: Qt.AlignCenter
    activeFocusOnTab: false
    Accessible.role: Accessible.Separator
    Accessible.ignored: true

    DropArea {
        id: separatorDropArea
        visible: root.acceptPinDrop && root.visible
        enabled: root.acceptPinDrop && root.visible
        keys: ["quickshell-dock-item"]
        x: root.isVertical ? -14 : (ApplicationService.pinnedApps.length === 0 ? -52 : -14)
        y: root.isVertical ? (ApplicationService.pinnedApps.length === 0 ? -52 : -14) : -14
        width: root.isVertical ? 52 : (ApplicationService.pinnedApps.length === 0 ? 68 : 29)
        height: root.isVertical ? (ApplicationService.pinnedApps.length === 0 ? 68 : 29) : 52

        onDropped: drop => {
            if (!root.acceptPinDrop || !root.visible || !drop.source) {
                drop.accepted = false;
                return;
            }
            const src = drop.source;
            if (!src.appId || src.isPinned || !src.isRunning) {
                drop.accepted = false;
                return;
            }
            if (!ApplicationService.getAppById(src.appId) || ApplicationService.isPinned(src.appId)) {
                drop.accepted = false;
                return;
            }
            if (src.acceptDropTarget) {
                src.acceptDropTarget({
                    targetIndex: ApplicationService.pinnedApps.length,
                    targetAppId: ""
                });
                drop.accept(Qt.MoveAction);
            } else {
                drop.accepted = false;
            }
        }
    }
}
