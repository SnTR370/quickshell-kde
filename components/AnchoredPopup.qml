import QtQuick
import Quickshell
import Quickshell.Wayland
import "../services"

PopupWindow {
    id: root

    property var parentWindow: null
    property Item anchorItem: null
    property string edge: "top"
    property int offset: 8
    property string popupKind: "default"
    // Passive hover popups (e.g. dock hover window previews) never steal
    // keyboard focus, do not claim grabbing popup ownership in PopupService,
    // and dismiss immediately if an interactive popup opens.
    property bool passive: false
    property string initialDesktopId: ""
    property string initialActiveWindow: ""
    property string accessibleName: ""

    // True between becoming visible and the first authoritative active-window
    // refresh. The cached KWinService.activeWindowId may be stale, so the
    // baseline must come from that refresh; until then focus events are
    // treated as baseline syncs rather than legitimate dismissals.
    property bool _awaitingActiveWindowBaseline: false
    // Generation of the active-window query that was already in flight (or
    // last started) when we opened. Samples from it may predate the open, so
    // only a query started after this generation may establish the baseline.
    property int _baselineQueryGeneration: 0
    property bool _isOpen: false
    property bool _explicitClose: false
    property bool _entered: false
    property bool _destroyed: false

    visible: true
    // Native Wayland xdg_popup grab via Quickshell PopupWindow.grabFocus:
    // outside pointer/touch clicks trigger compositor popup_done (dismissing
    // across all monitors without any full-screen input blocker), and Escape
    // / keyboard events route directly to the popup surface. Passive hover
    // subclasses explicitly override `grabFocus: false` and `passive: true`.
    grabFocus: true

    function _completeEnter() {
        if (!root || root._destroyed || !root._isOpen) return;
        root._entered = true;
    }

    function _handleOpened() {
        if (root._isOpen || root._destroyed) return;
        root._isOpen = true;
        if (Theme.reducedMotion) {
            root._entered = true;
        } else {
            root._entered = false;
            Qt.callLater(root._completeEnter);
        }
        if (!root.passive) {
            PopupService.registerOpen(root, root.anchorItem, root.popupKind);
        }
        root.initialDesktopId = KWinService.currentDesktopId;
        if (root.passive) {
            root.initialActiveWindow = "";
            root._awaitingActiveWindowBaseline = false;
        } else if (WindowService.bridgeActiveEvents) {
            // Bridge pushes live KWin windowActivated events directly into
            // KWinService.activeWindowId, so the cached value is authoritative
            // without spawning a kdotool subprocess.
            root.initialActiveWindow = KWinService.activeWindowId;
            root._awaitingActiveWindowBaseline = false;
        } else {
            // Do not trust the cached value when polling: it may predate the
            // last focus change, and using it as the baseline makes the first
            // refresh look like a focus change (closing the popup immediately).
            root.initialActiveWindow = "";
            root._baselineQueryGeneration = KWinService.activeWindowQueryGeneration;
            root._awaitingActiveWindowBaseline = true;
            KWinService.refreshActiveWindow();
        }
    }

    function _handleClosed(externalDismiss) {
        if (!root._isOpen) return;
        root._isOpen = false;
        root._entered = false;
        root.setKeyboardTarget(null);
        root.initialDesktopId = "";
        root.initialActiveWindow = "";
        root._awaitingActiveWindowBaseline = false;
        if (!root.passive) {
            PopupService.registerClosed(root, externalDismiss, root.anchorItem, root.popupKind);
        }
        root.closed();
    }

    function close() {
        root._explicitClose = true;
        if (root.visible) {
            root.visible = false;
        } else if (root._isOpen) {
            root._handleClosed(false);
        } else {
            root.closed();
        }
        root._explicitClose = false;
    }

    Component.onCompleted: {
        if (root.visible) {
            root._handleOpened();
        }
    }

    Component.onDestruction: {
        root._destroyed = true;
        if (root._isOpen) {
            root._isOpen = false;
            if (!root.passive) {
                PopupService.registerClosed(root, false, root.anchorItem, root.popupKind);
            }
        }
    }

    // ---- Keyboard navigation ------------------------------------------------------
    // Popups are xdg_popups without a keyboard grab, so keys normally arrive through the
    // owner (e.g. the focused DockItem) which forwards them to handleKeyEvent(). The same
    // handler is bound to the popup surface for the case where the popup receives keys itself.
    // Actionable rows are the enabled, visible MouseAreas in popup content (tree order =
    // visual order). Disabled actions are skipped.
    property Item keyboardTarget: null
    property Item keyboardRing: null

    Component {
        id: keyboardRingComponent
        Rectangle {
            anchors.fill: parent
            anchors.margins: -1
            radius: Theme.radiusSmall
            color: "transparent"
            border.width: 2
            border.color: Theme.accent
            z: 100
        }
    }

    function isKeyboardAction(item) {
        return item.acceptedButtons !== undefined && item.containsMouse !== undefined && typeof item.clicked === "function";
    }

    function collectKeyboardActions(item, out) {
        const kids = item.children;
        for (let i = 0; i < kids.length; i++) {
            const c = kids[i];
            if (!c || !c.visible || c.enabled === false) continue;
            if (root.isKeyboardAction(c)) out.push(c);
            root.collectKeyboardActions(c, out);
        }
        return out;
    }

    function keyboardActions() {
        return root.collectKeyboardActions(popupContent, []);
    }

    function setKeyboardTarget(target) {
        if (root.keyboardRing) {
            root.keyboardRing.destroy();
            root.keyboardRing = null;
        }
        root.keyboardTarget = target;
        if (target) {
            root.keyboardRing = keyboardRingComponent.createObject(target);
        }
    }

    function focusFirstKeyboardAction() {
        const list = root.keyboardActions();
        if (list.length === 0) return false;
        root.setKeyboardTarget(list[0]);
        return true;
    }

    function moveKeyboardFocus(step) {
        const list = root.keyboardActions();
        if (list.length === 0) return false;
        const idx = list.indexOf(root.keyboardTarget);
        const next = idx >= 0 ? ((idx + step + list.length) % list.length) : (step >= 0 ? 0 : list.length - 1);
        root.setKeyboardTarget(list[next]);
        return true;
    }

    function focusKeyboardBoundary(last) {
        const list = root.keyboardActions();
        if (list.length === 0) return false;
        root.setKeyboardTarget(list[last ? list.length - 1 : 0]);
        return true;
    }

    function activateKeyboardTarget() {
        const t = root.keyboardTarget;
        if (!t || !t.visible || t.enabled === false) {
            return root.focusFirstKeyboardAction();
        }
        t.clicked(null);
        return true;
    }

    function handleKeyEvent(event) {
        if (!event) return false;
        const key = event.key;
        let handled = true;
        if (key === Qt.Key_Escape) {
            root.close();
        } else if (key === Qt.Key_Down || key === Qt.Key_Right || (key === Qt.Key_Tab && !(event.modifiers & Qt.ShiftModifier))) {
            root.moveKeyboardFocus(1);
        } else if (key === Qt.Key_Up || key === Qt.Key_Left || key === Qt.Key_Backtab || key === Qt.Key_Tab) {
            root.moveKeyboardFocus(-1);
        } else if (key === Qt.Key_Home) {
            root.focusKeyboardBoundary(false);
        } else if (key === Qt.Key_End) {
            root.focusKeyboardBoundary(true);
        } else if (key === Qt.Key_Return || key === Qt.Key_Enter || key === Qt.Key_Space) {
            if (!event.isAutoRepeat) root.activateKeyboardTarget();
        } else {
            handled = false;
        }
        if (handled) event.accepted = true;
        return handled;
    }

    onVisibleChanged: {
        if (visible) {
            root._handleOpened();
        } else {
            // If visible became false without root.close(), the compositor
            // dismissed this grabbing xdg_popup via popup_done (outside click).
            root._handleClosed(!root._explicitClose);
        }
    }

    Connections {
        target: PopupService
        function onHasActivePopupChanged() {
            if (root.passive && root.visible && PopupService.hasActivePopup) {
                root.close();
            }
        }
    }

    Connections {
        target: KWinService
        function onDesktopChanged(index, id) {
            if (!root.visible) return;
            if (root.initialDesktopId !== "" && id !== "" && id !== root.initialDesktopId) {
                root.close();
            }
        }
        function onShowingDesktopChanged() {
            root.close();
        }
        function onActiveWindowRefreshed(winId, generation) {
            if (!root.visible || root.passive) return;
            if (root._awaitingActiveWindowBaseline) {
                // Ignore samples from a query that was already running before
                // we opened: it may have observed the pre-open focus. Wait for
                // a query that started after the baseline generation.
                if (generation <= root._baselineQueryGeneration) return;
                root.initialActiveWindow = winId;
                root._awaitingActiveWindowBaseline = false;
                return;
            }
            if (winId !== "" && root.initialActiveWindow !== "" && winId !== root.initialActiveWindow) {
                root.close();
            }
        }
        function onActiveWindowChanged(winId) {
            if (!root.visible || root.passive) return;
            // While the baseline is pending, let onActiveWindowRefreshed apply
            // the generation rule; a change notification alone cannot tell us
            // whether its sample predates the open.
            if (root._awaitingActiveWindowBaseline) return;
            if (root.initialActiveWindow === "") {
                root.initialActiveWindow = winId;
            } else if (winId !== "" && winId !== root.initialActiveWindow) {
                root.close();
            }
        }
    }

    Timer {
        id: activeWinPollTimer
        interval: 200
        repeat: true
        running: root.visible && !root.passive && !WindowService.bridgeActiveEvents
        onTriggered: KWinService.refreshActiveWindow()
    }

    anchor.window: root.parentWindow
    anchor.item: root.anchorItem

    anchor.edges: {
        switch (root.edge) {
            case "top": return Edges.Bottom;
            case "bottom": return Edges.Top;
            case "left": return Edges.Right;
            case "right": return Edges.Left;
            default: return Edges.Bottom;
        }
    }

    anchor.gravity: {
        switch (root.edge) {
            case "top": return Edges.Bottom;
            case "bottom": return Edges.Top;
            case "left": return Edges.Right;
            case "right": return Edges.Left;
            default: return Edges.Bottom;
        }
    }

    anchor.adjustment: PopupAdjustment.Slide | PopupAdjustment.Flip

    anchor.margins.top: root.edge === "top" ? root.offset : 0
    anchor.margins.bottom: root.edge === "bottom" ? root.offset : 0
    anchor.margins.left: root.edge === "left" ? root.offset : 0
    anchor.margins.right: root.edge === "right" ? root.offset : 0

    color: "transparent"

    BackgroundEffect.blurRegion: Region {
        item: ConfigService.blurEnabled ? popupSurface : null
        radius: popupSurface.radius
    }

    default property alias content: popupContent.data
    property alias surface: popupSurface
    // Surface background alpha only (never modulates foreground text/icons/controls)
    property real backgroundOpacity: ConfigService.popupOpacity
    // Independent layout-level scale for quick popups (clamped 0.80..1.30; crisp text/icons)
    property real uiScale: 1.0

    function sp(px, minPx) {
        const sc = Math.max(0.80, Math.min(1.30, Number(root.uiScale) || 1.0));
        const floor = (minPx !== undefined && minPx > 0) ? minPx : 1;
        return Math.max(floor, Math.round(px * sc));
    }

    function clampPopupWidth(targetW) {
        const scr = root.parentWindow ? root.parentWindow.screen : null;
        const maxW = (scr && scr.width > 0) ? Math.max(220, Math.floor(scr.width - 48)) : 1200;
        return Math.min(maxW, Math.round(targetW));
    }

    function clampPopupHeight(targetH) {
        const scr = root.parentWindow ? root.parentWindow.screen : null;
        const maxH = (scr && scr.height > 0) ? Math.max(200, Math.floor(scr.height - 80)) : 800;
        return Math.min(maxH, Math.round(targetH));
    }

    Surface {
        id: popupSurface
        anchors.fill: parent
        elevation: 2
        radius: Theme.radiusLarge
        color: Theme.alpha(Theme.background, root.backgroundOpacity)
        border.color: Theme.glassBorder
        border.width: 1
        opacity: (Theme.reducedMotion || root._entered) ? 1.0 : 0.01
        scale: (Theme.reducedMotion || root._entered) ? 1.0 : 0.97
        transformOrigin: {
            switch (root.edge) {
                case "top": return Item.Top;
                case "bottom": return Item.Bottom;
                case "left": return Item.Left;
                case "right": return Item.Right;
                default: return Item.Center;
            }
        }
        Behavior on opacity {
            NumberAnimation {
                duration: Theme.animDurationFast
                easing.type: Theme.animEasing
            }
        }
        Behavior on scale {
            NumberAnimation {
                duration: Theme.animDurationFast
                easing.type: Theme.animEasing
            }
        }
        focus: root.visible && !root.passive
        Keys.onEscapePressed: root.close()
        Keys.onPressed: event => {
            root.handleKeyEvent(event);
        }
        Accessible.role: Accessible.PopupMenu
        Accessible.name: root.accessibleName

        Item {
            id: popupContent
            anchors.fill: parent
        }
    }
}
