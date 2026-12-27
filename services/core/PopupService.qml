pragma Singleton
import QtQuick
import Quickshell
import "../config"
import "PopupPolicy.js" as PopupPolicy

Singleton {
    id: root

    property var _state: PopupPolicy.createState()
    property var activePopup: null
    property var activeAnchor: null
    property string activeKind: ""
    readonly property bool hasActivePopup: activePopup !== null

    function _sync() {
        root.activePopup = root._state.activePopup;
        root.activeAnchor = root._state.activeAnchor;
        root.activeKind = root._state.activeKind;
    }

    function closeActivePopup() {
        const current = root._state.activePopup;
        if (!current) return false;
        PopupPolicy.recordClosed(root._state, current, false, Date.now());
        root._sync();
        if (typeof current.close === "function") {
            current.close();
        } else if (current.visible !== undefined) {
            current.visible = false;
        }
        return true;
    }

    function registerOpen(popup, anchor, kind) {
        if (!popup) return;
        const previous = PopupPolicy.recordOpen(root._state, popup, anchor, kind);
        root._sync();
        if (previous && previous !== popup) {
            if (typeof previous.close === "function") {
                previous.close();
            } else if (previous.visible !== undefined) {
                previous.visible = false;
            }
        }
    }

    function registerClosed(popup, external, fallbackAnchor, fallbackKind) {
        PopupPolicy.recordClosed(
            root._state,
            popup,
            Boolean(external),
            Date.now(),
            fallbackAnchor,
            fallbackKind
        );
        root._sync();
    }

    // Toggle a popup anchored to `anchor` with Wayland grabFocus safety:
    // - Clicking the trigger while open closes it.
    // - If the compositor's popup_done JUST dismissed THIS trigger+kind on the
    //   same click press before onClicked fired, suppress the accidental reopen.
    // - Before opening a new popup, close any currently open popup across all
    //   bars, docks, and monitors so two grabbing xdg_popups never overlap.
    function toggle(anchor, currentlyOpen, setOpenFn, kind) {
        if (typeof setOpenFn !== "function") return false;
        if (currentlyOpen) {
            setOpenFn(false);
            return false;
        }
        if (PopupPolicy.shouldSuppressReopen(root._state, anchor, kind, Date.now())) {
            PopupPolicy.clearExternalDismissal(root._state);
            return false;
        }
        root.closeActivePopup();
        setOpenFn(true);
        return true;
    }

    function canShowTooltip(tooltipParentWindow) {
        // Read reactive activePopup property so QML bindings re-evaluate
        // whenever a grabbing popup opens or closes.
        return root.activePopup === null || tooltipParentWindow === root.activePopup;
    }

    Connections {
        target: ConfigService
        function onLauncherVisibleChanged() {
            if (ConfigService.launcherVisible) root.closeActivePopup();
        }
        function onSettingsVisibleChanged() {
            if (ConfigService.settingsVisible) root.closeActivePopup();
        }
    }
}
