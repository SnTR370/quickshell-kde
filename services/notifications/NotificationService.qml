pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.Notifications
import "../config"
import "../applications"
import "../core/Log.js" as Log
import "NotificationBadges.js" as Badges
import "NotificationHistory.js" as History

Singleton {
    id: root

    // Session-local bounded notification history (in memory only; never persisted
    // to disk without explicit consent and never logged).
    property var notificationsHistory: []
    property var activeToasts: []
    property int maxHistory: History.DEFAULT_MAX_HISTORY

    // Honest D-Bus ownership status for org.freedesktop.Notifications:
    // "disabled" | "starting" | "active" | "conflict" | "unavailable"
    property string serverStatus: ConfigService.notificationsEnabled ? "starting" : "disabled"
    property string serverOwnerName: ""

    // DOCK-009: active-notification set. A notification is ACTIVE from the
    // moment the shell's own NotificationServer receives it until its
    // native closed() signal fires. The shell closes notifications only
    // through real close paths:
    //   - the user dismisses the toast or history entry -> dismiss()
    //   - a client-supplied positive expireTimeout elapses -> expire()
    //   - the sending client withdraws it (CloseNotification) -> closed(3)
    //   - the user activates the app's dock icon (attention given) -> dismiss()
    // Transient notifications (freedesktop: do not persist after display)
    // are expired by the shell once their toast hides, and -1/0 expire
    // timeouts persist until attended (documented server default).
    // Counts are exact server state, never estimates. When
    // ConfigService.notificationsEnabled is false the shell runs no
    // notification server, so this set stays empty and the dock shows no
    // badges (honest degradation — Plasma's own daemon owns the data).
    property var activeNotifications: []

    readonly property int historyCount: root.notificationsHistory ? root.notificationsHistory.length : 0
    readonly property int unreadCount: History.countUnread(root.notificationsHistory)
    readonly property bool hasUnread: root.unreadCount > 0
    readonly property bool hasCriticalUnread: History.hasCriticalUnread(root.notificationsHistory)
    readonly property var groupedHistory: History.buildGroups(root.notificationsHistory)
    readonly property bool doNotDisturb: ConfigService.doNotDisturb

    signal toastAdded(var notification)
    signal toastRemoved(var id)

    // Merged per-app badge state (canonical app key -> {count, critical,
    // progress}). Recomputed whenever the active set or the application
    // list changes (both are referenced directly so a late app scan
    // re-matches already-active notifications); matching goes through
    // ApplicationService.getAppById so unmatched notifications badge
    // nothing.
    readonly property var notificationBadges: {
        const _apps = ApplicationService.applications;
        const _active = root.activeNotifications;
        return Badges.buildBadges(_active,
            function(candidate) { return ApplicationService.getAppById(candidate); });
    }

    function _removeToastById(nid) {
        const toasts = [];
        for (let i = 0; i < root.activeToasts.length; i++) {
            if (root.activeToasts[i] && root.activeToasts[i].id !== nid) {
                toasts.push(root.activeToasts[i]);
            }
        }
        root.activeToasts = toasts;
    }

    // Disabling the shell's notification server drops its tracked
    // notifications (the objects are destroyed with the server), so the
    // active set is cleared to match the new server state exactly.
    Connections {
        target: ConfigService
        function onNotificationsEnabledChanged() {
            if (!ConfigService.notificationsEnabled) {
                ownershipSettleTimer.stop();
                root.activeNotifications = [];
                root.activeToasts = [];
                // Mark any prior session history entries inactive so stale
                // action objects from the destroyed server are released.
                let nextHist = root.notificationsHistory;
                for (let i = 0; i < nextHist.length; i++) {
                    if (nextHist[i] && nextHist[i].active) {
                        nextHist = History.markHistoryClosed(nextHist, nextHist[i].id, History.CLOSE_REQUESTED);
                    }
                }
                root.notificationsHistory = nextHist;
                root.serverStatus = "disabled";
                root.serverOwnerName = "";
            } else {
                root.serverStatus = "starting";
                root.serverOwnerName = "";
                ownershipSettleTimer.restart();
            }
        }
        function onDoNotDisturbChanged() {
            if (ConfigService.doNotDisturb && root.activeToasts.length > 0) {
                // Suppress currently visible toasts without erasing history
                // or active notifications.
                root.clearAllToasts();
            }
        }
    }

    // One-shot non-competing ownership probe for org.freedesktop.Notifications.
    // Runs only after enabling the server (or when explicitly retried by the
    // user) so QS-KDE honestly detects another active daemon (e.g. plasmashell)
    // without polling or stealing D-Bus ownership.
    Timer {
        id: ownershipSettleTimer
        interval: 350
        repeat: false
        running: ConfigService.notificationsEnabled
        onTriggered: root.checkServerOwnership()
    }

    Process {
        id: ownershipProbe
        property string _buf: ""
        command: [
            "sh", "-c",
            "self_pid=$PPID; " +
            "owner=$(gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus " +
            "--method org.freedesktop.DBus.GetNameOwner org.freedesktop.Notifications 2>/dev/null | sed -n \"s/^('\\([^']*\\)',)$/\\1/p\"); " +
            "if [ -z \"$owner\" ]; then echo 'NONE'; exit 0; fi; " +
            "pid=$(gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus " +
            "--method org.freedesktop.DBus.GetConnectionUnixProcessID \"$owner\" 2>/dev/null | sed -n 's/^(uint32 \\([0-9]*\\),)$/\\1/p'); " +
            "if [ -n \"$pid\" ] && [ \"$pid\" = \"$self_pid\" ]; then echo 'SELF'; exit 0; fi; " +
            "comm=''; if [ -n \"$pid\" ] && [ -r \"/proc/$pid/comm\" ]; then comm=$(head -n1 \"/proc/$pid/comm\"); fi; " +
            "echo \"OTHER:$comm\""
        ]
        stdout: SplitParser {
            onRead: data => {
                ownershipProbe._buf += String(data || "") + "\n";
            }
        }
        onExited: (code, _status) => {
            const line = ownershipProbe._buf.trim();
            ownershipProbe._buf = "";
            if (!ConfigService.notificationsEnabled) {
                root.serverStatus = "disabled";
                root.serverOwnerName = "";
                return;
            }
            if (code !== 0 || line.length === 0) {
                if (root.serverStatus === "starting") {
                    root.serverStatus = "unavailable";
                }
                return;
            }
            if (line === "SELF") {
                root.serverStatus = "active";
                root.serverOwnerName = "";
            } else if (line.indexOf("OTHER:") === 0) {
                root.serverStatus = "conflict";
                root.serverOwnerName = line.slice(6).trim();
            } else if (line === "NONE") {
                root.serverStatus = "unavailable";
                root.serverOwnerName = "";
            }
        }
    }

    function checkServerOwnership() {
        if (!ConfigService.notificationsEnabled) {
            root.serverStatus = "disabled";
            root.serverOwnerName = "";
            return false;
        }
        if (ownershipProbe.running) return true;
        ownershipProbe._buf = "";
        ownershipProbe.running = true;
        return true;
    }

    Loader {
        id: serverLoader
        active: ConfigService.notificationsEnabled
        sourceComponent: Component {
            NotificationServer {
                id: server
                keepOnReload: true
                persistenceSupported: true
                bodySupported: true
                bodyMarkupSupported: true
                bodyHyperlinksSupported: true
                bodyImagesSupported: true
                actionsSupported: true
                actionIconsSupported: true
                imageSupported: true

                onNotification: notification => {
                    root.handleNotification(notification);
                }
            }
        }
    }

    function handleNotification(n) {
        if (!n) return;
        // Receiving a native notification proves this server owns the bus name.
        if (root.serverStatus !== "active") {
            root.serverStatus = "active";
            root.serverOwnerName = "";
        }

        // Privacy: never log private notification summaries, bodies, or action payloads.
        // DOCK-009: keep the notification alive in the server and follow
        // its native lifecycle (verified against Quickshell 0.3.2): tracked
        // objects emit closed(reason) for every close path, and a client
        // replacement (replaces_id) updates the SAME object in place via
        // hintsChanged/urgencyChanged/expireTimeoutChanged/summaryChanged/
        // bodyChanged/actionsChanged without a new notification signal.
        try {
            n.tracked = true;
            n.closed.connect(function(reason) { root.handleClosed(n.id, reason); });
            n.hintsChanged.connect(function() { root.refreshActive(n); });
            n.urgencyChanged.connect(function() { root.refreshActive(n); });
            n.expireTimeoutChanged.connect(function() { root.refreshActive(n); });
            if (n.summaryChanged) n.summaryChanged.connect(function() { root.refreshActive(n); });
            if (n.bodyChanged) n.bodyChanged.connect(function() { root.refreshActive(n); });
            if (n.actionsChanged) n.actionsChanged.connect(function() { root.refreshActive(n); });
            if (n.appNameChanged) n.appNameChanged.connect(function() { root.refreshActive(n); });
            if (n.appIconChanged) n.appIconChanged.connect(function() { root.refreshActive(n); });
        } catch (e) {
            Log.warn("NotificationService", "Notification lifecycle tracking failed");
        }

        const now = Date.now();
        const badgeItem = Badges.makeBadgeItem(n, now);
        const existingHist = History.findHistoryEntry(root.notificationsHistory, badgeItem.id);
        const histEntry = History.makeHistoryEntry(n, now, existingHist);

        // Upsert into bounded session-local history (replacements update in place).
        root.notificationsHistory = History.upsertHistory(
            root.notificationsHistory,
            histEntry,
            root.maxHistory
        );

        // Track in the active set (id upsert: replacements never add counts).
        root.activeNotifications = Badges.upsertActive(root.activeNotifications, badgeItem);

        // Respect Do Not Disturb: suppress temporary toasts while preserving
        // history, unread counts, and active dock badges.
        if (History.shouldShowToast(histEntry, ConfigService.doNotDisturb)) {
            root.activeToasts = Badges.upsertActive(root.activeToasts, badgeItem);
            root.toastAdded(badgeItem);
        }
    }

    // A tracked notification closed (any reason). The server state is
    // authoritative: drop it from the active set and any visible toast, while
    // retaining its history entry marked inactive (so toast/timeout expiry
    // never erases notification history and stale actions cannot be invoked).
    function handleClosed(id, reason) {
        const nid = Number(id);
        root.activeNotifications = Badges.removeActive(root.activeNotifications, nid);
        root._removeToastById(nid);
        root.notificationsHistory = History.markHistoryClosed(root.notificationsHistory, nid, reason);
        root.toastRemoved(id);
    }

    // A tracked notification was replaced in place by its client: rebuild
    // its active and history snapshots so progress/urgency/summary/body/actions
    // stay live without creating duplicates.
    function refreshActive(n) {
        if (!n) return;
        const nid = Number(n.id);
        const now = Date.now();
        const nextActive = root.activeNotifications.slice();
        let activeUpdated = false;
        for (let i = 0; i < nextActive.length; i++) {
            if (nextActive[i] && nextActive[i].id === nid) {
                nextActive[i] = Badges.makeBadgeItem(n, now);
                root.activeNotifications = nextActive;
                activeUpdated = true;
                break;
            }
        }
        const existingHist = History.findHistoryEntry(root.notificationsHistory, nid);
        if (existingHist || activeUpdated) {
            const histEntry = History.makeHistoryEntry(n, now, existingHist);
            root.notificationsHistory = History.upsertHistory(
                root.notificationsHistory,
                histEntry,
                root.maxHistory
            );
        }
        // Also refresh any currently visible toast in place
        const nextToasts = root.activeToasts.slice();
        for (let t = 0; t < nextToasts.length; t++) {
            if (nextToasts[t] && nextToasts[t].id === nid) {
                nextToasts[t] = Badges.makeBadgeItem(n, now);
                root.activeToasts = nextToasts;
                break;
            }
        }
    }

    // Route a close through the native Notification object. "mode" is
    // "dismiss" (user/attention) or "expire" (timeout). If the closed
    // signal is unavailable the entry is removed directly so state never
    // leaks; removal is idempotent.
    function closeNotification(id, mode) {
        const nid = Number(id);
        const reason = (mode === "expire") ? History.CLOSE_EXPIRED : History.CLOSE_DISMISSED;
        for (let i = 0; i < root.activeNotifications.length; i++) {
            const it = root.activeNotifications[i];
            if (it && it.id === nid && it.raw) {
                try {
                    if (mode === "expire") it.raw.expire();
                    else it.raw.dismiss();
                } catch (e) {
                    Log.warn("NotificationService", "Failed to close notification");
                }
            }
        }
        root.activeNotifications = Badges.removeActive(root.activeNotifications, nid);
        root.notificationsHistory = History.markHistoryClosed(root.notificationsHistory, nid, reason);
    }

    // Hide a toast. closeNotification routes user dismissals to the server
    // (the notification is dealt with); the toast auto-timeout passes false
    // so the notification stays active and its dock badge + unread history
    // persist until attended. Transient notifications are expired server-side
    // once their toast hides per the freedesktop transient hint.
    function dismissToast(id, closeNotification = true) {
        const nid = Number(id);
        root._removeToastById(nid);
        root.toastRemoved(id);
        if (closeNotification) {
            root.closeNotification(nid, "dismiss");
        } else {
            for (let i = 0; i < root.activeNotifications.length; i++) {
                if (root.activeNotifications[i]
                    && root.activeNotifications[i].id === nid
                    && root.activeNotifications[i].transient) {
                    root.closeNotification(nid, "expire");
                    break;
                }
            }
        }
    }

    // Invoke a supported native notification action safely. Never invokes on
    // inactive/expired entries and never logs action payloads.
    function invokeAction(id, actionObj) {
        const nid = Number(id);
        const entry = History.findHistoryEntry(root.notificationsHistory, nid);
        if (!History.canInvokeAction(entry, actionObj)) {
            return false;
        }
        try {
            actionObj.rawAction.invoke();
        } catch (e) {
            Log.warn("NotificationService", "Failed to invoke notification action");
            return false;
        }
        root.notificationsHistory = History.markRead(root.notificationsHistory, nid);
        if (!entry.resident) {
            root.dismissToast(nid, true);
        }
        return true;
    }

    // Remove a single notification from local Notification Center history and
    // dismiss its native server notification if it is still active.
    function dismissHistoryItem(id) {
        const nid = Number(id);
        const res = History.removeHistoryItem(root.notificationsHistory, nid);
        root.notificationsHistory = res.history;
        root._removeToastById(nid);
        for (let i = 0; i < res.removedActiveIds.length; i++) {
            root.closeNotification(res.removedActiveIds[i], "dismiss");
        }
        return res.removed;
    }

    // Remove an entire application group from local history and dismiss any
    // still-active native notifications belonging to that group.
    function dismissGroup(groupKey) {
        const res = History.removeHistoryGroup(root.notificationsHistory, groupKey);
        root.notificationsHistory = res.history;
        for (let i = 0; i < res.removedIds.length; i++) {
            root._removeToastById(res.removedIds[i]);
        }
        for (let j = 0; j < res.removedActiveIds.length; j++) {
            root.closeNotification(res.removedActiveIds[j], "dismiss");
        }
        return res.removedIds.length;
    }

    function markRead(id) {
        root.notificationsHistory = History.markRead(root.notificationsHistory, id);
    }

    function markAllRead() {
        root.notificationsHistory = History.markAllRead(root.notificationsHistory);
    }

    function setDoNotDisturb(enabled) {
        ConfigService.setDoNotDisturb(Boolean(enabled));
    }

    function toggleDoNotDisturb() {
        ConfigService.setDoNotDisturb(!ConfigService.doNotDisturb);
    }

    // DOCK-009: attention given — activating an app's dock icon dismisses
    // that app's active notifications. Returns the dismissed count.
    function dismissAppNotifications(appKey) {
        if (!appKey) return 0;
        const ids = Badges.activeIdsForApp(root.activeNotifications, appKey,
            function(candidate) { return ApplicationService.getAppById(candidate); });
        for (let i = 0; i < ids.length; i++) {
            root.closeNotification(ids[i], "dismiss");
        }
        return ids.length;
    }

    // Honor client-supplied positive expireTimeouts (freedesktop
    // expire_timeout) through the native expire() path. One low-rate
    // sweeper; -1 (never) and 0 (server default: persist until attended)
    // never trigger it.
    Timer {
        id: expireSweeper
        interval: 1000
        repeat: true
        running: root.activeNotifications.length > 0
        onTriggered: {
            const ids = Badges.expiredIds(root.activeNotifications, Date.now());
            for (let i = 0; i < ids.length; i++) {
                root.closeNotification(ids[i], "expire");
            }
        }
    }

    // DOCK-009: badge lookups for the dock row.
    function badgeForApp(appKey) {
        return Badges.badgeForApp(root.notificationBadges, appKey);
    }

    function badgeForStack(memberAppKeys) {
        return Badges.aggregateStackBadge(root.notificationBadges, memberAppKeys);
    }

    function clearAllToasts() {
        root.activeToasts = [];
    }

    function clearHistory() {
        const res = History.clearHistory(root.notificationsHistory);
        root.notificationsHistory = [];
        root.activeToasts = [];
        for (let i = 0; i < res.removedActiveIds.length; i++) {
            root.closeNotification(res.removedActiveIds[i], "dismiss");
        }
        return res.removedIds.length;
    }
}
