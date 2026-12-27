import QtQuick
import org.kde.taskmanager as TaskManager
import "IconGeometry.js" as IconGeometry

// Optional KDE-native minimize/restore icon geometry publisher.
//
// Loaded dynamically by Dock.qml so systems without org.kde.taskmanager degrade
// cleanly without breaking the dock. On KWin Wayland, libtaskmanager's
// WaylandTasksModel binds `org_kde_plasma_window_management` and sends
// `org_kde_plasma_window::set_minimized_geometry` for the delegate's owning
// PanelWindow wl_surface (automatically respecting fractional scaling, monitor
// output, edge, and floating offset).
//
// Note on KWin Wayland privilege policy: KWin restricts
// `org_kde_plasma_window_management` to system desktop entries declaring
// `X-KDE-Wayland-Interfaces=org_kde_plasma_window_management`. When KWin
// withholds that interface from an unprivileged quickshell process,
// `tasksModel.count` remains 0 (`available === false`) and every publish call
// is a zero-cost no-op — never faked with QML animations.
Item {
    id: root
    visible: false

    readonly property bool available: tasksModel.count > 0
    property var _uuidRowMap: ({})
    property string _uuidMapSig: ""

    signal modelUpdated()

    TaskManager.TasksModel {
        id: tasksModel
        groupMode: TaskManager.TasksModel.GroupDisabled
        filterByVirtualDesktop: false
        filterByScreen: false
        filterByActivity: false
        filterHidden: false

        onCountChanged: root._rebuildUuidMap()
        onRowsInserted: root._rebuildUuidMap()
        onRowsRemoved: root._rebuildUuidMap()
        onModelReset: root._rebuildUuidMap()
        onDataChanged: root._rebuildUuidMap()
    }

    function _rebuildUuidMap() {
        const map = {};
        const sigParts = [];
        const total = tasksModel.count;
        for (let r = 0; r < total; r++) {
            const idx = tasksModel.makeModelIndex(r);
            const rawIds = tasksModel.data(idx, TaskManager.AbstractTasksModel.WinIdList);
            const uuids = IconGeometry.extractWinIds(rawIds);
            for (let j = 0; j < uuids.length; j++) {
                map[uuids[j]] = r;
                sigParts.push(uuids[j] + ":" + r);
            }
        }
        const nextSig = sigParts.join("|");
        root._uuidRowMap = map;
        // Skip noisy modelUpdated broadcasts when unrelated roles (e.g. window
        // title or attention state) triggered onDataChanged without altering
        // UUID-to-row membership.
        if (nextSig !== root._uuidMapSig) {
            root._uuidMapSig = nextSig;
            root.modelUpdated();
        }
    }

    function publishForUuids(uuids, globalRect, delegateItem) {
        if (!root.available || !delegateItem || !uuids || uuids.length === 0) return 0;
        let published = 0;
        const rect = globalRect || Qt.rect(0, 0, 0, 0);
        for (let i = 0; i < uuids.length; i++) {
            const clean = IconGeometry.normalizeUuid(uuids[i]);
            if (!clean) continue;
            const row = root._uuidRowMap[clean];
            if (row === undefined || row < 0 || row >= tasksModel.count) continue;
            const idx = tasksModel.makeModelIndex(row);
            tasksModel.requestPublishDelegateGeometry(idx, rect, delegateItem);
            published += 1;
        }
        return published;
    }

    function clearForUuids(uuids, delegateItem) {
        if (!root.available || !uuids || uuids.length === 0) return 0;
        // Passing null delegate + empty rect clears minimized geometry cleanly
        // in WaylandTasksModel without re-sampling a still-visible delegate.
        let cleared = 0;
        const emptyRect = Qt.rect(0, 0, 0, 0);
        for (let i = 0; i < uuids.length; i++) {
            const clean = IconGeometry.normalizeUuid(uuids[i]);
            if (!clean) continue;
            const row = root._uuidRowMap[clean];
            if (row === undefined || row < 0 || row >= tasksModel.count) continue;
            const idx = tasksModel.makeModelIndex(row);
            tasksModel.requestPublishDelegateGeometry(idx, emptyRect, null);
            cleared += 1;
        }
        return cleared;
    }

    Component.onCompleted: root._rebuildUuidMap()
}
