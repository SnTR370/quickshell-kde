#!/usr/bin/env python3
"""
Behavioral regression tests for the native QS-KDE Notification Center (ab.0.2).

Covers:
  1. Receiving notifications (chronological ordering, icons/titles/bodies/timestamps,
     plain-text sanitization).
  2. KDE Connect phone notifications (metadata detection, grouping, originName,
     honest local-vs-remote dismissal semantics).
  3. Unread counts and read-state transitions (arrival, read, mark-all-read,
     badge formatting including 99+, toast expiry keeps unread vs dismissal/withdrawal).
  4. Notification replacement (`replaces_id` in-place update without duplicates)
     and expiration (history retained as inactive with actions disabled).
  5. Individual dismissal, group dismissal, and clear-all behavior.
  6. Do Not Disturb (toasts silenced while history, unread counts, and active
     dock badges stay accurate).
  7. Supported and unsupported notification actions (live vs expired/closed,
     resident vs non-resident, zero payload logging).
  8. Bounded session-local history (cap enforcement, zero disk persistence or
     private content logging, D-Bus ownership conflict handling).
  9. Unified surface appearance (Global Opacity + independent per-popup opacity
     and scale for `"notifications"`, Apply to All Surfaces live inheritance).
 10. Top Bar indicator visibility (independent toggle with zero gaps, keyboard &
     focus support, multi-monitor anchoring) and always-available Control Center access.
 11. Complete EN/TR localization parity and locale-aware timestamps.
 12. Opt-in isolated offscreen D-Bus E2E (`QS_KDE_OFFSCREEN_TESTS=1` via
     `tests/qs_test_env.py`) driving the REAL NotificationServer over private D-Bus
     plus real NotificationCenterPopup, NotificationsModule, and ControlCenter.

Layering contract (AGENTS.md):
  - Standard `python3 -m unittest discover -s tests` executes ONLY pure Python,
    Node `vm`, and static contract checks (zero Quickshell / D-Bus launches).
  - The offscreen D-Bus runtime test skips by default unless
    `QS_KDE_OFFSCREEN_TESTS=1` is explicitly set.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from qs_test_env import (
    isolated_probe_env,
    isolated_probe_workspace,
    require_offscreen_tests,
    run_isolated_dbus_session,
    write_probe,
)


def _read(relpath: str) -> str:
    with open(os.path.join(REPO_DIR, relpath), "r", encoding="utf-8") as fh:
        return fh.read()


def _run_node_module(js_relpath: str, expr: str):
    if shutil.which("node") is None:
        raise unittest.SkipTest("node is not installed")
    src = _read(js_relpath)
    cleaned = re.sub(r"^\s*\.pragma\s+library\s*$", "", src, flags=re.MULTILINE)
    runner = (
        "const vm = require('vm');\n"
        "const ctx = { Math, Number, String, Boolean, Array, Object, Date, JSON, isFinite, parseInt, parseFloat };\n"
        "vm.createContext(ctx);\n"
        f"vm.runInContext({json.dumps(cleaned)}, ctx);\n"
        f"const __res = vm.runInContext({json.dumps('(function(){ ' + expr + ' })()')}, ctx);\n"
        "process.stdout.write(JSON.stringify(__res));\n"
    )
    proc = subprocess.run(
        ["node", "-e", runner],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"Node evaluation failed for {js_relpath} (rc={proc.returncode}):\n"
            f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
        )
    return json.loads(proc.stdout)


# =============================================================================
# 1. Pure NotificationHistory.js Behavioral Logic (Node vm)
# =============================================================================


class TestNotificationHistoryPolicy(unittest.TestCase):
    def test_receiving_chronological_grouping_and_kde_connect_notifications(self):
        res = _run_node_module(
            "services/notifications/NotificationHistory.js",
            """
            let hist = [];
            const n1 = {
                id: 1, appName: "Firefox", desktopEntry: "firefox", appIcon: "firefox",
                summary: "Download Complete", body: "<b>archive.tar.gz</b><br/>finished &amp; ready",
                urgency: 1, actions: []
            };
            const n2 = {
                id: 2, appName: "KDE Connect", desktopEntry: "org.kde.kdeconnect.daemon", appIcon: "kdeconnect",
                summary: "Mom", body: "Are you home?", urgency: 1,
                hints: { "x-kde-origin-name": "Messages" }, actions: []
            };
            const n3 = {
                id: 3, appName: "Firefox", desktopEntry: "firefox", appIcon: "firefox",
                summary: "Security Alert", body: "Sign-in detected", urgency: 2, actions: []
            };
            const n4 = {
                id: 4, appName: "KDE Connect", desktopEntry: "org.kde.kdeconnect.daemon", appIcon: "kdeconnect",
                summary: "Calendar", body: "Meeting in 10m", urgency: 1,
                hints: { "x-kde-origin-name": "Google Calendar" }, actions: []
            };

            hist = upsertHistory(hist, makeHistoryEntry(n1, 1000), 50);
            hist = upsertHistory(hist, makeHistoryEntry(n2, 2000), 50);
            hist = upsertHistory(hist, makeHistoryEntry(n3, 3000), 50);
            hist = upsertHistory(hist, makeHistoryEntry(n4, 4000), 50);

            const groups = buildGroups(hist);
            return {
                chronologicalIds: hist.map(h => h.id),
                sanitizedBody: hist.find(h => h.id === 1).plainBody,
                kdeFlags: hist.map(h => ({ id: h.id, kde: h.isKdeConnect, origin: h.originName })),
                groupSummary: groups.map(g => ({
                    key: g.groupKey,
                    count: g.count,
                    unread: g.unreadCount,
                    critical: g.hasCritical,
                    kde: g.isKdeConnect,
                    itemIds: g.items.map(i => i.id)
                }))
            };
            """,
        )
        # Newest-first chronological feed
        self.assertEqual(res["chronologicalIds"], [4, 3, 2, 1])
        # Safe plain-text HTML stripping
        self.assertEqual(res["sanitizedBody"], "archive.tar.gz\nfinished & ready")
        # Verified KDE Connect classification + origin extraction
        kde_by_id = {row["id"]: row for row in res["kdeFlags"]}
        self.assertFalse(kde_by_id[1]["kde"])
        self.assertTrue(kde_by_id[2]["kde"])
        self.assertEqual(kde_by_id[2]["origin"], "Messages")
        self.assertTrue(kde_by_id[4]["kde"])
        self.assertEqual(kde_by_id[4]["origin"], "Google Calendar")

        # Groups ordered chronologically by latest item; items inside each group newest-first
        self.assertEqual(len(res["groupSummary"]), 2)
        self.assertEqual(res["groupSummary"][0]["key"], "kdeconnect")
        self.assertTrue(res["groupSummary"][0]["kde"])
        self.assertEqual(res["groupSummary"][0]["itemIds"], [4, 2])
        self.assertEqual(res["groupSummary"][1]["key"], "app:firefox")
        self.assertTrue(res["groupSummary"][1]["critical"])
        self.assertEqual(res["groupSummary"][1]["itemIds"], [3, 1])

    def test_unread_counts_read_transitions_and_badge_formatting(self):
        res = _run_node_module(
            "services/notifications/NotificationHistory.js",
            """
            let hist = [];
            hist = upsertHistory(hist, makeHistoryEntry({ id: 10, appName: "Mail", summary: "A", body: "1", urgency: 1 }, 1000), 50);
            hist = upsertHistory(hist, makeHistoryEntry({ id: 11, appName: "Mail", summary: "B", body: "2", urgency: 2 }, 2000), 50);
            const initialUnread = countUnread(hist);
            const initialCritical = hasCriticalUnread(hist);

            hist = markRead(hist, 11);
            const afterReadCrit = countUnread(hist);
            const stillCritical = hasCriticalUnread(hist);

            hist = markAllRead(hist);
            const afterMarkAll = countUnread(hist);

            return {
                initialUnread,
                initialCritical,
                afterReadCrit,
                stillCritical,
                afterMarkAll,
                badges: [formatBadgeCount(0), formatBadgeCount(1), formatBadgeCount(42), formatBadgeCount(99), formatBadgeCount(100)]
            };
            """,
        )
        self.assertEqual(res["initialUnread"], 2)
        self.assertTrue(res["initialCritical"])
        self.assertEqual(res["afterReadCrit"], 1)
        self.assertFalse(res["stillCritical"])
        self.assertEqual(res["afterMarkAll"], 0)
        self.assertEqual(res["badges"], ["", "1", "42", "99", "99+"])

    def test_replacement_updates_in_place_and_expiry_retains_history(self):
        res = _run_node_module(
            "services/notifications/NotificationHistory.js",
            """
            let hist = [];
            const orig = {
                id: 7, appName: "Downloader", desktopEntry: "dl", summary: "Downloading",
                body: "30%", urgency: 1, hints: { value: 30 },
                actions: [{ identifier: "open", text: "Open", invoke: function() {} }]
            };
            hist = upsertHistory(hist, makeHistoryEntry(orig, 1000), 50);
            hist = markRead(hist, 7);

            // Client replaces id=7 with new body/progress -> updates in place, no duplicate, unread again
            const replaced = {
                id: 7, appName: "Downloader", desktopEntry: "dl", summary: "Download Complete",
                body: "100%", urgency: 1, hints: { value: 100 },
                actions: [{ identifier: "open", text: "Open", invoke: function() {} }]
            };
            const existing = findHistoryEntry(hist, 7);
            hist = upsertHistory(hist, makeHistoryEntry(replaced, 2500, existing), 50);
            const afterReplace = {
                len: hist.length,
                summary: hist[0].summary,
                progress: hist[0].progress,
                createdAt: hist[0].timestamp,
                updatedAt: hist[0].updatedAt,
                read: hist[0].read,
                active: hist[0].active,
                actionCount: hist[0].actions.length
            };

            // Native timeout expiration (CLOSE_EXPIRED=1) MUST NOT delete history,
            // MUST mark inactive + drop live actions, and MUST keep unread=false->unread!
            hist = markHistoryClosed(hist, 7, CLOSE_EXPIRED);
            const afterExpire = {
                len: hist.length,
                active: hist[0].active,
                read: hist[0].read,
                closedReason: hist[0].closedReason,
                actionCount: hist[0].actions.length,
                rawIsNull: hist[0].raw === null
            };

            // Explicit user dismissal or client withdrawal marks read=true
            hist = upsertHistory(hist, makeHistoryEntry({ id: 8, appName: "Chat", summary: "Hi", body: "Msg" }, 3000), 50);
            hist = markHistoryClosed(hist, 8, CLOSE_REQUESTED);
            const afterClientClose = findHistoryEntry(hist, 8);

            return { afterReplace, afterExpire, afterClientCloseRead: afterClientClose.read, afterClientCloseActive: afterClientClose.active };
            """,
        )
        self.assertEqual(res["afterReplace"]["len"], 1)
        self.assertEqual(res["afterReplace"]["summary"], "Download Complete")
        self.assertEqual(res["afterReplace"]["progress"], 1.0)
        self.assertEqual(res["afterReplace"]["createdAt"], 1000)
        self.assertEqual(res["afterReplace"]["updatedAt"], 2500)
        self.assertFalse(res["afterReplace"]["read"])
        self.assertTrue(res["afterReplace"]["active"])
        self.assertEqual(res["afterReplace"]["actionCount"], 1)

        self.assertEqual(res["afterExpire"]["len"], 1)
        self.assertFalse(res["afterExpire"]["active"])
        self.assertFalse(res["afterExpire"]["read"])
        self.assertEqual(res["afterExpire"]["closedReason"], 1)
        self.assertEqual(res["afterExpire"]["actionCount"], 0)
        self.assertTrue(res["afterExpire"]["rawIsNull"])

        self.assertTrue(res["afterClientCloseRead"])
        self.assertFalse(res["afterClientCloseActive"])

    def test_expiration_units_explicit_milliseconds_and_replacement_semantics(self):
        """NotificationHistory.js must interpret expireTimeout explicitly in
        milliseconds without any `< 100` seconds heuristic, preserving -1
        (default), 0 (non-expiring), short ms, normal ms, and replacement."""
        hist_src = _read("services/notifications/NotificationHistory.js")
        self.assertNotIn("et >= 100", hist_src)
        self.assertNotIn("et * 1000", hist_src)

        res = _run_node_module(
            "services/notifications/NotificationHistory.js",
            """
            const normalized = {
                short25: normalizeExpireTimeoutMs(25),
                short50: normalizeExpireTimeoutMs(50),
                short99: normalizeExpireTimeoutMs(99),
                exact100: normalizeExpireTimeoutMs(100),
                normal2000: normalizeExpireTimeoutMs(2000),
                normal5000: normalizeExpireTimeoutMs(5000),
                nativeDefault: normalizeExpireTimeoutMs(-1),
                negativeOther: normalizeExpireTimeoutMs(-500),
                nonExpiring: normalizeExpireTimeoutMs(0),
                missing: normalizeExpireTimeoutMs(undefined),
                nullVal: normalizeExpireTimeoutMs(null),
                nanVal: normalizeExpireTimeoutMs("not-a-number"),
            };

            let hist = [];
            // 1. Short 50ms notification received, then replaced with 2500ms, then expired
            hist = upsertHistory(hist, makeHistoryEntry({
                id: 50, appName: "Build", summary: "Step 1", body: "Fast", expireTimeout: 50
            }, 1000), 50);
            const t1 = findHistoryEntry(hist, 50).expireTimeout;

            hist = upsertHistory(hist, makeHistoryEntry({
                id: 50, appName: "Build", summary: "Step 2", body: "Slower", expireTimeout: 2500
            }, 1020, findHistoryEntry(hist, 50)), 50);
            const t2 = findHistoryEntry(hist, 50).expireTimeout;

            hist = markHistoryClosed(hist, 50, CLOSE_EXPIRED);
            const afterExpire = findHistoryEntry(hist, 50);

            // 2. Default (-1) and non-expiring (0) entries preserve exact semantics
            hist = upsertHistory(hist, makeHistoryEntry({
                id: 51, appName: "Mail", summary: "Default", body: "Body", expireTimeout: -1
            }, 2000), 50);
            hist = upsertHistory(hist, makeHistoryEntry({
                id: 52, appName: "Alarm", summary: "Sticky", body: "Body", expireTimeout: 0
            }, 2100), 50);

            return {
                normalized,
                t1,
                t2,
                expiredRetained: Boolean(afterExpire),
                expiredActive: afterExpire ? afterExpire.active : true,
                expiredTimeoutKept: afterExpire ? afterExpire.expireTimeout : -999,
                defaultEntryTimeout: findHistoryEntry(hist, 51).expireTimeout,
                nonExpiringEntryTimeout: findHistoryEntry(hist, 52).expireTimeout,
            };
            """,
        )
        self.assertEqual(res["normalized"], {
            "short25": 25,
            "short50": 50,
            "short99": 99,
            "exact100": 100,
            "normal2000": 2000,
            "normal5000": 5000,
            "nativeDefault": -1,
            "negativeOther": -1,
            "nonExpiring": 0,
            "missing": 0,
            "nullVal": 0,
            "nanVal": 0,
        })
        self.assertEqual(res["t1"], 50)
        self.assertEqual(res["t2"], 2500)
        self.assertTrue(res["expiredRetained"])
        self.assertFalse(res["expiredActive"])
        self.assertEqual(res["expiredTimeoutKept"], 2500)
        self.assertEqual(res["defaultEntryTimeout"], -1)
        self.assertEqual(res["nonExpiringEntryTimeout"], 0)

    def test_individual_group_and_clear_all_dismissal(self):
        res = _run_node_module(
            "services/notifications/NotificationHistory.js",
            """
            let hist = [];
            hist = upsertHistory(hist, makeHistoryEntry({ id: 1, appName: "AppA", desktopEntry: "appa", summary: "A1" }, 100), 50);
            hist = upsertHistory(hist, makeHistoryEntry({ id: 2, appName: "AppA", desktopEntry: "appa", summary: "A2" }, 200), 50);
            hist = upsertHistory(hist, makeHistoryEntry({ id: 3, appName: "AppB", desktopEntry: "appb", summary: "B1" }, 300), 50);
            hist = upsertHistory(hist, makeHistoryEntry({ id: 4, appName: "AppC", desktopEntry: "appc", summary: "C1" }, 400), 50);
            // Expire id=1 so only id=2 is still active in AppA
            hist = markHistoryClosed(hist, 1, CLOSE_EXPIRED);

            const rItem = removeHistoryItem(hist, 3);
            const rGroup = removeHistoryGroup(rItem.history, "app:appa");
            const rClear = clearHistory(rGroup.history);

            return {
                rItemRemoved: rItem.removed,
                rItemActiveIds: rItem.removedActiveIds,
                rItemRemaining: rItem.history.map(h => h.id),
                rGroupRemovedIds: rGroup.removedIds,
                rGroupActiveIds: rGroup.removedActiveIds,
                rGroupRemaining: rGroup.history.map(h => h.id),
                rClearRemovedIds: rClear.removedIds,
                rClearActiveIds: rClear.removedActiveIds,
                rClearRemainingLen: rClear.history.length
            };
            """,
        )
        self.assertTrue(res["rItemRemoved"])
        self.assertEqual(res["rItemActiveIds"], [3])
        self.assertEqual(res["rItemRemaining"], [4, 2, 1])

        self.assertEqual(sorted(res["rGroupRemovedIds"]), [1, 2])
        # Only active notification id=2 should be routed to native closeNotification()
        self.assertEqual(res["rGroupActiveIds"], [2])
        self.assertEqual(res["rGroupRemaining"], [4])

        self.assertEqual(res["rClearRemovedIds"], [4])
        self.assertEqual(res["rClearActiveIds"], [4])
        self.assertEqual(res["rClearRemainingLen"], 0)

    def test_do_not_disturb_supported_actions_expandable_and_bounded_history(self):
        res = _run_node_module(
            "services/notifications/NotificationHistory.js",
            """
            const entryWithActions = makeHistoryEntry({
                id: 50,
                appName: "Chat",
                summary: "New message",
                body: "x".repeat(160),
                resident: true,
                actions: [
                    { identifier: "default", text: "", invoke: function() {} },
                    { identifier: "reply", text: "Open Chat", invoke: function() {} },
                    { identifier: "broken", text: "No Callback" }
                ]
            }, 5000);

            const canLive = canInvokeAction(entryWithActions, entryWithActions.actions[0]);
            const closedList = markHistoryClosed([entryWithActions], 50, CLOSE_EXPIRED);
            const canAfterClose = canInvokeAction(closedList[0], entryWithActions.actions[0]);
            const canUnsupported = canInvokeAction(entryWithActions, { identifier: "broken", text: "No Callback", supported: false, rawAction: null });

            // Bounded history: push 70 entries into cap=50
            let bounded = [];
            for (let i = 1; i <= 70; i++) {
                bounded = upsertHistory(bounded, makeHistoryEntry({ id: i, appName: "Bot", summary: "Msg " + i }, i * 1000), 50);
            }

            // Relative + locale timestamp formatting
            const tJustNow = formatTimestamp(100000, 100030, { justNow: "Şimdi" });
            const tMins = formatTimestamp(100000, 100000 + 5 * 60000, { minutesAgo: m => m + " dk önce" });
            const tSameDay = formatTimestamp(new Date(2026, 4, 10, 9, 15).getTime(), new Date(2026, 4, 10, 14, 0).getTime(), { formatTime: () => "09:15" });
            const tOlder = formatTimestamp(new Date(2026, 4, 9, 18, 45).getTime(), new Date(2026, 4, 10, 14, 0).getTime(), { formatShortDate: () => "9 May", formatTime: () => "18:45" });

            return {
                dndOffToast: shouldShowToast(entryWithActions, false),
                dndOnToast: shouldShowToast(entryWithActions, true),
                visibleActionIds: entryWithActions.actions.map(a => a.identifier),
                hasDefaultAction: Boolean(entryWithActions.defaultAction && entryWithActions.defaultAction.supported),
                expandable: entryWithActions.expandable,
                resident: entryWithActions.resident,
                canLive,
                canAfterClose,
                canUnsupported,
                boundedLen: bounded.length,
                boundedNewest: bounded[0].id,
                boundedOldest: bounded[bounded.length - 1].id,
                clampChecks: [clampMaxHistory(0), clampMaxHistory(500), clampMaxHistory(NaN)],
                timestamps: { tJustNow, tMins, tSameDay, tOlder }
            };
            """,
        )
        self.assertTrue(res["dndOffToast"])
        self.assertFalse(res["dndOnToast"])
        # Silent unlabeled "default" and unsupported "broken" omitted from button list
        self.assertEqual(res["visibleActionIds"], ["reply"])
        self.assertTrue(res["hasDefaultAction"])
        self.assertTrue(res["expandable"])
        self.assertTrue(res["resident"])
        self.assertTrue(res["canLive"])
        self.assertFalse(res["canAfterClose"])
        self.assertFalse(res["canUnsupported"])
        self.assertEqual(res["boundedLen"], 50)
        self.assertEqual(res["boundedNewest"], 70)
        self.assertEqual(res["boundedOldest"], 21)
        self.assertEqual(res["clampChecks"], [1, 200, 50])
        self.assertEqual(res["timestamps"], {
            "tJustNow": "Şimdi",
            "tMins": "5 dk önce",
            "tSameDay": "09:15",
            "tOlder": "9 May · 18:45",
        })


# =============================================================================
# 2. Appearance, Top Bar, Control Center, Privacy & Localization Contracts
# =============================================================================


class TestNotificationCenterIntegrationContracts(unittest.TestCase):
    def test_unified_surface_appearance_includes_notification_center(self):
        res = _run_node_module(
            "services/config/SurfaceAppearance.js",
            """
            const hasKey = QUICK_POPUP_KEYS.indexOf("notifications") !== -1
                && SURFACE_KEYS.indexOf("notifications") !== -1;
            let ov = setOverride({}, "popup", 0.62);
            const inheritsShared = effectiveOpacity("notifications", 0.78, ov);
            ov = setOverride(ov, "notifications", 0.44);
            const customOp = effectiveOpacity("notifications", 0.78, ov);
            const afterGlobal = effectiveOpacity("notifications", 0.32, clearAllOverrides());

            let sc = setScale({}, "notifications", 1.15);
            const customScale = effectiveScale("notifications", sc);
            const resetScale = effectiveScale("notifications", clearAllScales());
            return { hasKey, inheritsShared, customOp, afterGlobal, customScale, resetScale };
            """,
        )
        self.assertTrue(res["hasKey"])
        self.assertAlmostEqual(res["inheritsShared"], 0.62, places=2)
        self.assertAlmostEqual(res["customOp"], 0.44, places=2)
        self.assertAlmostEqual(res["afterGlobal"], 0.32, places=2)
        self.assertAlmostEqual(res["customScale"], 1.15, places=2)
        self.assertAlmostEqual(res["resetScale"], 1.00, places=2)

        popup_qml = _read("modules/notifications/NotificationCenterPopup.qml")
        self.assertIn("AnchoredPopup {", popup_qml)
        self.assertIn("backgroundOpacity: ConfigService.notificationCenterOpacity", popup_qml)
        self.assertIn("uiScale: ConfigService.notificationCenterScale", popup_qml)
        self.assertIn("root.clampPopupWidth(", popup_qml)
        self.assertIn("root.clampPopupHeight(", popup_qml)

        app_page = _read("modules/settings/AppearancePage.qml")
        self.assertIn('{ key: "notifications", labelKey: "settings.appearance.popup.notifications"', app_page)

    def test_top_bar_visibility_and_always_available_control_center_access(self):
        # Independent Top Bar visibility with zero gaps
        res = _run_node_module(
            "services/config/BarModules.js",
            """
            const ids = ["launcher", "workspaces", "clock", "media", "tray", "network", "battery", "audio", "brightness", "notifications", "controlcenter", "power"];
            const right = ["media", "tray", "network", "battery", "audio", "brightness", "notifications", "controlcenter", "power"];
            const visOff = setModuleVisible({}, "notifications", false, ids);
            const filteredOff = filterVisibleSlot(right, visOff);
            const visOn = setModuleVisible(visOff, "notifications", true, ids);
            const filteredOn = filterVisibleSlot(right, visOn);
            return { filteredOff, filteredOn, hiddenCount: hiddenModuleCount(visOff, ids) };
            """,
        )
        self.assertNotIn("notifications", res["filteredOff"])
        self.assertEqual(len(res["filteredOff"]), 8)
        self.assertIn("notifications", res["filteredOn"])
        self.assertEqual(res["hiddenCount"], 1)

        # Registered in ModuleRegistry, Bar, and NotificationsModule
        reg = _read("services/core/ModuleRegistry.qml")
        self.assertIn('id: "notifications"', reg)
        bar = _read("modules/bar/Bar.qml")
        self.assertIn("Component { id: modNotifications; NotificationsModule {} }", bar)
        self.assertIn('case "notifications": return modNotifications;', bar)

        mod = _read("modules/bar/NotificationsModule.qml")
        self.assertIn("activeFocusOnTab:", mod)
        self.assertIn("Keys.onPressed:", mod)
        self.assertIn("PopupService.toggle(", mod)
        self.assertIn("parentWindow: root.barWindowRef || root.Window.window", mod)
        self.assertIn("edge: root.surfaceEdge", mod)

        # Control Center always provides Notification Center + DND access even if Top Bar indicator is hidden
        cc = _read("modules/controlcenter/ControlCenter.qml")
        self.assertIn('root.activePage = "notifications"', cc)
        self.assertIn("NotificationCenterPanel {", cc)
        self.assertIn("NotificationService.toggleDoNotDisturb()", cc)

    def test_privacy_single_server_and_zero_payload_logging(self):
        svc = _read("services/notifications/NotificationService.qml")
        # Single NotificationServer reused (only 1 declaration, gated on ConfigService.notificationsEnabled)
        self.assertEqual(svc.count("NotificationServer {"), 1)
        self.assertIn("persistenceSupported: true", svc)
        # Never log private summaries, bodies, or action payloads
        for line in svc.splitlines():
            if "Log." in line or "console." in line:
                for forbidden in ("summary", "body", "plainBody", "actionObj", "replyText", "n.appName"):
                    self.assertNotIn(forbidden, line, f"NotificationService must not log private content: {line}")
        # No disk persistence of notification history
        self.assertNotIn("JsonStore", svc)
        self.assertNotIn("FileView", svc)
        # Ownership conflict check present without polling
        self.assertIn("function checkServerOwnership()", svc)
        self.assertIn("org.freedesktop.Notifications", svc)

        # Safe plain text rendering in history cards & toasts
        hist_item = _read("modules/notifications/NotificationHistoryItem.qml")
        self.assertIn("textFormat: Text.PlainText", hist_item)
        toast_card = _read("modules/notifications/NotificationCard.qml")
        self.assertIn("textFormat: Text.PlainText", toast_card)

        # Honest copy: never promises remote phone dismissal
        en = _read("services/i18n/translations/en.js")
        tr = _read("services/i18n/translations/tr.js")
        self.assertIn("notifications.remoteHistoryNote", en)
        self.assertIn("notifications.remoteHistoryNote", tr)
        self.assertNotIn("dismiss on phone", en.lower())

    def test_en_and_tr_translation_key_parity_for_notification_center(self):
        en = _run_node_module("services/i18n/translations/en.js", "return MESSAGES;")
        tr = _run_node_module("services/i18n/translations/tr.js", "return MESSAGES;")
        required_keys = [
            "module.notifications.name",
            "module.notifications.desc",
            "bar.notificationsTooltip",
            "bar.notificationsUnreadOne",
            "bar.notificationsUnreadMany",
            "bar.notificationsDndTooltip",
            "bar.notificationsDndUnreadTooltip",
            "notifications.title",
            "notifications.dnd",
            "notifications.dndActiveSubtitle",
            "notifications.allCaughtUp",
            "notifications.countOne",
            "notifications.countMany",
            "notifications.viewGrouped",
            "notifications.viewChronological",
            "notifications.markAllRead",
            "notifications.clearAll",
            "notifications.dismissItem",
            "notifications.dismissGroup",
            "notifications.showMore",
            "notifications.showLess",
            "notifications.justNow",
            "notifications.minutesAgo",
            "notifications.emptyTitle",
            "notifications.emptyHint",
            "notifications.emptyDndTitle",
            "notifications.emptyDndHint",
            "notifications.serverDisabledTitle",
            "notifications.serverConflictTitle",
            "notifications.sessionHistoryNote",
            "notifications.remoteHistoryNote",
            "settings.appearance.popup.notifications",
        ]
        for k in required_keys:
            self.assertIn(k, en, f"Missing EN key: {k}")
            self.assertIn(k, tr, f"Missing TR key: {k}")
            self.assertTrue(len(en[k].strip()) > 0, f"Empty EN key: {k}")
            self.assertTrue(len(tr[k].strip()) > 0, f"Empty TR key: {k}")
        # Full catalog parity (zero accidental drift)
        self.assertEqual(set(en.keys()), set(tr.keys()))


# =============================================================================
# 3. Opt-in Isolated Offscreen D-Bus Runtime E2E (Real NotificationServer + UI)
# =============================================================================


OFFSCREEN_E2E_QML = r"""import QtQuick
import Quickshell
import "./services"
import "./components"
import "./modules/bar"
import "./modules/notifications"
import "./modules/controlcenter"

FloatingWindow {
    id: win
    implicitWidth: 920
    implicitHeight: 620
    visible: true

    property int step: 0
    property var report: ({})

    NotificationsModule {
        id: barMod
        x: 16; y: 16
        barWindowRef: win
        surfaceEdge: "top"
    }

    NotificationCenterPanel {
        id: centerPanel
        x: 16; y: 64
        width: 386
        height: 480
        uiScale: ConfigService.notificationCenterScale
        parentWindow: win
    }

    ControlCenter {
        id: ccPanel
        x: 420; y: 64
        width: 386
        height: 480
        embeddedInPopup: false
        parentWindow: win
    }

    Timer {
        id: readyTimer
        interval: 250
        running: true
        repeat: false
        onTriggered: {
            ConfigService.setNotificationsEnabled(true);
            ConfigService.setDoNotDisturb(false);
            console.log("NC_E2E_SERVER_READY");
            pollTimer.start();
        }
    }

    // Watch incoming D-Bus notifications sent by the outer isolated Python driver
    // (running inside the same private D-Bus session) and verify live state.
    Timer {
        id: pollTimer
        interval: 120
        repeat: true
        running: false
        onTriggered: {
            const hist = NotificationService.notificationsHistory || [];
            if (win.step === 0 && hist.length >= 2) {
                win.step = 1;
                win.report.phase1Count = hist.length;
                win.report.phase1Unread = NotificationService.unreadCount;
                win.report.phase1Toasts = NotificationService.activeToasts.length;
                win.report.phase1Groups = NotificationService.groupedHistory.length;
                win.report.phase1HasKdeConnect = NotificationService.groupedHistory.some(g => g.isKdeConnect);
                win.report.barUnread = barMod.unreadCount;
                win.report.serverStatus = NotificationService.serverStatus;

                // Auto-expire toast for first notification -> history & unread MUST survive
                const firstId = hist[hist.length - 1].id;
                win.report.firstId = firstId;
                NotificationService.dismissToast(firstId, false);
                win.report.afterToastExpireHistoryCount = NotificationService.historyCount;
                win.report.afterToastExpireUnread = NotificationService.unreadCount;

                // Enable Do Not Disturb -> visible toasts silenced, history preserved
                NotificationService.setDoNotDisturb(true);
                win.report.afterDndOnToasts = NotificationService.activeToasts.length;
                win.report.afterDndOnHistory = NotificationService.historyCount;
                console.log("NC_E2E_PHASE1_DONE:" + firstId);
            } else if (win.step === 1 && hist.length >= 3) {
                win.step = 2;
                // Under DND, 3rd notification arrived in history/unread with ZERO toasts
                win.report.phase2Count = hist.length;
                win.report.phase2Unread = NotificationService.unreadCount;
                win.report.phase2ToastsUnderDnd = NotificationService.activeToasts.length;

                // Open Control Center inline notifications page and verify panel binding
                ccPanel.activePage = "notifications";
                win.report.ccNotifPageTitle = ccPanel.activePageTitle;

                // Verify replacement updated existing entry (summary updated in place)
                const replacedEntry = hist.find(h => h.id === win.report.firstId);
                win.report.replacedSummary = replacedEntry ? replacedEntry.summary : "";

                // Dismiss KDE Connect group, then clear all
                const kdeGroup = NotificationService.groupedHistory.find(g => g.isKdeConnect);
                if (kdeGroup) {
                    NotificationService.dismissGroup(kdeGroup.groupKey);
                }
                win.report.afterGroupDismissCount = NotificationService.historyCount;

                NotificationService.markAllRead();
                win.report.afterMarkAllReadUnread = NotificationService.unreadCount;

                NotificationService.clearHistory();
                win.report.afterClearCount = NotificationService.historyCount;
                win.report.afterClearActive = NotificationService.activeNotifications.length;

                console.log("NC_E2E_RESULT:" + JSON.stringify(win.report));
                Qt.quit();
            }
        }
    }
}
"""


OFFSCREEN_E2E_DRIVER = r"""
import os, subprocess, sys, time

probe_path = sys.argv[1]
workspace = sys.argv[2]

def gdbus_notify(app_name, replaces_id, app_icon, summary, body, hints_expr="{}"):
    cmd = [
        "gdbus", "call", "--session",
        "--dest", "org.freedesktop.Notifications",
        "--object-path", "/org/freedesktop/Notifications",
        "--method", "org.freedesktop.Notifications.Notify",
        app_name, str(replaces_id), app_icon, summary, body,
        "[]", hints_expr, "0"
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
    assert r.returncode == 0, f"gdbus Notify failed: {r.stderr}"
    # Parse "(uint32 1,)"
    import re
    m = re.search(r"uint32\s+(\d+)", r.stdout)
    assert m, f"Unexpected Notify return: {r.stdout}"
    return int(m.group(1))

proc = subprocess.Popen(
    ["quickshell", "-p", probe_path, "--no-duplicate"],
    cwd=workspace,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
    bufsize=1,
)

lines = []
phase1_sent = False
phase2_sent = False
first_id = 0
deadline = time.monotonic() + 25.0

try:
    while time.monotonic() < deadline:
        line = proc.stdout.readline()
        if not line:
            if proc.poll() is not None:
                break
            time.sleep(0.05)
            continue
        lines.append(line)
        sys.stdout.write(line)
        sys.stdout.flush()
        if "NC_E2E_SERVER_READY" in line and not phase1_sent:
            phase1_sent = True
            # Wait briefly for org.freedesktop.Notifications registration on private bus
            for _ in range(30):
                chk = subprocess.run(
                    ["gdbus", "call", "--session", "--dest", "org.freedesktop.DBus",
                     "--object-path", "/org/freedesktop/DBus",
                     "--method", "org.freedesktop.DBus.NameHasOwner",
                     "org.freedesktop.Notifications"],
                    capture_output=True, text=True, timeout=5
                )
                if "true" in chk.stdout:
                    break
                time.sleep(0.1)
            first_id = gdbus_notify(
                "Firefox", 0, "firefox",
                "SECRET_SUMMARY_DO_NOT_LOG_1", "SECRET_BODY_PRIVATE_PAYLOAD_1",
                "{'desktop-entry': <'firefox'>}"
            )
            gdbus_notify(
                "KDE Connect", 0, "kdeconnect",
                "SECRET_PHONE_TITLE", "SECRET_PHONE_BODY",
                "{'desktop-entry': <'org.kde.kdeconnect.daemon'>, 'x-kde-origin-name': <'Messages'>}"
            )
        elif "NC_E2E_PHASE1_DONE:" in line and not phase2_sent:
            phase2_sent = True
            # 1) Replace first notification in place (must NOT duplicate)
            gdbus_notify(
                "Firefox", first_id, "firefox",
                "REPLACED_OK", "Updated body",
                "{'desktop-entry': <'firefox'>}"
            )
            # 2) Send 3rd notification while Do Not Disturb is ON
            gdbus_notify(
                "Terminal", 0, "utilities-terminal",
                "Build Finished", "All tasks completed",
                "{'desktop-entry': <'org.kde.konsole'>}"
            )
        elif "NC_E2E_RESULT:" in line:
            break
    proc.wait(timeout=5)
finally:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except Exception:
            proc.kill()
"""


class TestNotificationCenterOffscreenE2E(unittest.TestCase):
    def test_real_dbus_server_history_dnd_kdeconnect_and_privacy(self):
        require_offscreen_tests("Notification Center isolated offscreen D-Bus E2E")
        for binary in ("quickshell", "dbus-run-session", "gdbus"):
            if shutil.which(binary) is None:
                raise unittest.SkipTest(f"{binary} is not available")

        with tempfile.TemporaryDirectory(prefix="qs-nc-e2e-") as tmp:
            env = isolated_probe_env(tmp)
            workspace = isolated_probe_workspace(os.path.join(tmp, "workspace"))
            probe = write_probe(workspace, OFFSCREEN_E2E_QML)
            driver = os.path.join(tmp, "driver.py")
            with open(driver, "w", encoding="utf-8") as fh:
                fh.write(OFFSCREEN_E2E_DRIVER)

            proc = run_isolated_dbus_session(
                [sys.executable, driver, probe, workspace],
                env=env,
                timeout=35,
                cwd=workspace,
            )
            combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
            marker = "NC_E2E_RESULT:"
            self.assertIn(marker, combined, f"Missing E2E result marker:\n{combined[-3500:]}")
            line = [l for l in combined.splitlines() if marker in l][-1]
            res = json.loads(line.split(marker, 1)[1])

            # Zero QML binding loops or private content leaks in logs
            self.assertNotIn("Binding loop detected", combined)
            # Strip the JSON result line itself before verifying logs never printed private payloads
            log_without_result = "\n".join(l for l in combined.splitlines() if marker not in l)
            self.assertNotIn("SECRET_SUMMARY_DO_NOT_LOG_1", log_without_result)
            self.assertNotIn("SECRET_BODY_PRIVATE_PAYLOAD_1", log_without_result)
            self.assertNotIn("SECRET_PHONE_TITLE", log_without_result)
            self.assertNotIn("SECRET_PHONE_BODY", log_without_result)

            # Behavioral assertions from real D-Bus server + real QML UI
            self.assertEqual(res["phase1Count"], 2)
            self.assertEqual(res["phase1Unread"], 2)
            self.assertEqual(res["phase1Toasts"], 2)
            self.assertEqual(res["phase1Groups"], 2)
            self.assertTrue(res["phase1HasKdeConnect"])
            self.assertEqual(res["barUnread"], 2)
            self.assertEqual(res["serverStatus"], "active")

            # Toast expiration must NOT erase history or clear unread count
            self.assertEqual(res["afterToastExpireHistoryCount"], 2)
            self.assertEqual(res["afterToastExpireUnread"], 2)

            # Enabling DND clears active toasts while retaining history; new notification suppressed from toasts
            self.assertEqual(res["afterDndOnToasts"], 0)
            self.assertEqual(res["afterDndOnHistory"], 2)
            self.assertEqual(res["phase2Count"], 3)
            self.assertEqual(res["phase2ToastsUnderDnd"], 0)

            # Control Center inline Notifications page active
            self.assertTrue(len(res["ccNotifPageTitle"]) > 0)

            # Replacement updated in place
            self.assertEqual(res["replacedSummary"], "REPLACED_OK")

            # Group dismissal removed KDE Connect entry, markAllRead zeroed unread, clearHistory emptied all
            self.assertEqual(res["afterGroupDismissCount"], 2)
            self.assertEqual(res["afterMarkAllReadUnread"], 0)
            self.assertEqual(res["afterClearCount"], 0)
            self.assertEqual(res["afterClearActive"], 0)


if __name__ == "__main__":
    unittest.main()
