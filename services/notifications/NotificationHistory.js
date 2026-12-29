.pragma library

// Pure, session-local Notification Center history, grouping, read/unread,
// KDE Connect identification, action safety, and timestamp helpers
// (no QML dependencies; unit-testable under Node vm).
//
// Privacy contract:
//   - History lives strictly in memory (session-local) and is bounded by
//     maxHistory so memory consumption never grows unbounded.
//   - Never writes notification summaries, bodies, or action payloads to disk
//     or diagnostic logs.
//
// Lifecycle contract:
//   - Temporary toast expiration hides the toast without erasing history.
//   - Closing a native notification (expired, dismissed, or client-withdrawn)
//     marks the history entry inactive (`active: false`, `raw: null`) so stale
//     D-Bus actions are never offered or invoked on closed objects.
//   - `replaces_id` updates the existing history entry in place rather than
//     duplicating notifications.

var DEFAULT_MAX_HISTORY = 50;
var MIN_MAX_HISTORY = 1;
var MAX_MAX_HISTORY = 200;

var URGENCY_LOW = 0;
var URGENCY_NORMAL = 1;
var URGENCY_CRITICAL = 2;

var CLOSE_EXPIRED = 1;
var CLOSE_DISMISSED = 2;
var CLOSE_REQUESTED = 3;

function toArray(value) {
    if (value === null || value === undefined) return [];
    if (Array.isArray(value)) return value;
    if (typeof value === "object" && typeof value.length === "number") {
        var arr = [];
        for (var i = 0; i < value.length; i++) arr.push(value[i]);
        return arr;
    }
    return [];
}

function clampMaxHistory(limit) {
    var n = Number(limit);
    if (!Number.isFinite(n)) return DEFAULT_MAX_HISTORY;
    return Math.max(MIN_MAX_HISTORY, Math.min(MAX_MAX_HISTORY, Math.trunc(n)));
}

function normalizeProgress(hints) {
    if (!hints || typeof hints !== "object") return null;
    var raw = hints["value"];
    if (typeof raw !== "number" || !isFinite(raw)) return null;
    var v = raw > 1 ? raw / 100 : raw;
    if (v < 0) v = 0;
    if (v > 1) v = 1;
    return v;
}

// Strip basic Freedesktop notification HTML markup to safe plain text so
// untrusted notification bodies never break layouts or inject rich text.
function sanitizeBodyText(rawBody) {
    var s = String(rawBody || "");
    if (!s) return "";
    s = s.replace(/<br\s*\/?>/gi, "\n");
    s = s.replace(/<\/p\s*>/gi, "\n");
    s = s.replace(/<[^>]*>/g, "");
    s = s.replace(/&amp;/g, "&")
         .replace(/&lt;/g, "<")
         .replace(/&gt;/g, ">")
         .replace(/&quot;/g, "\"")
         .replace(/&#39;/g, "'");
    return s.replace(/\n{3,}/g, "\n\n").trim();
}

// Identify KDE Connect remote phone notifications strictly from verified
// Freedesktop/KDE metadata (never fragile title/body guessing).
function isKdeConnectNotification(n) {
    if (!n || typeof n !== "object") return false;
    var de = String(n.desktopEntry || "").trim().toLowerCase().replace(/\.desktop$/, "");
    if (de === "kdeconnect" ||
        de === "org.kde.kdeconnect" ||
        de === "org.kde.kdeconnect.daemon" ||
        de === "org.kde.kdeconnect.app" ||
        de.indexOf("org.kde.kdeconnect.") === 0) {
        return true;
    }
    var app = String(n.appName || "").trim().toLowerCase();
    if (app === "kde connect" || app === "kdeconnect") {
        return true;
    }
    var icon = String(n.appIcon || "").trim().toLowerCase();
    if (icon === "kdeconnect" || icon === "kdeconnect-tray") {
        return true;
    }
    var hints = (n.hints && typeof n.hints === "object") ? n.hints : null;
    if (hints) {
        var hDe = String(hints["desktop-entry"] || "").trim().toLowerCase().replace(/\.desktop$/, "");
        if (hDe === "kdeconnect" || hDe === "org.kde.kdeconnect" || hDe.indexOf("org.kde.kdeconnect.") === 0) {
            return true;
        }
        if (hints["x-kde-reply-placeholder-text"] && app.indexOf("kde connect") !== -1) {
            return true;
        }
    }
    return false;
}

function extractOriginName(n) {
    if (!n || typeof n !== "object") return "";
    var hints = (n.hints && typeof n.hints === "object") ? n.hints : null;
    if (!hints) return "";
    var origin = hints["x-kde-origin-name"];
    return (typeof origin === "string") ? origin.trim() : "";
}

function resolveGroupKey(n, isRemote) {
    if (isRemote) {
        return "kdeconnect";
    }
    var de = String((n && n.desktopEntry) || "").trim().toLowerCase().replace(/\.desktop$/, "");
    if (de) return "app:" + de;
    var app = String((n && n.appName) || "").trim().toLowerCase();
    if (app) return "name:" + app;
    return "unknown";
}

function resolveGroupLabel(n, isRemote, fallbackLabel) {
    if (isRemote) {
        var rawApp = String((n && n.appName) || "").trim();
        return rawApp || "KDE Connect";
    }
    var app = String((n && n.appName) || "").trim();
    if (app) return app;
    var de = String((n && n.desktopEntry) || "").trim().replace(/\.desktop$/i, "");
    if (de) return de;
    return String(fallbackLabel || "Notification");
}

function normalizeActions(rawActions) {
    var list = toArray(rawActions);
    var out = [];
    var defaultAction = null;
    for (var i = 0; i < list.length; i++) {
        var act = list[i];
        if (!act || typeof act !== "object") continue;
        var ident = String(act.identifier || "").trim();
        var text = String(act.text || "").trim();
        var supported = (typeof act.invoke === "function");
        var desc = {
            identifier: ident,
            text: text,
            supported: supported,
            rawAction: supported ? act : null
        };
        if (ident === "default") {
            if (!defaultAction) defaultAction = desc;
            // Include "default" as a visible button only when it carries an
            // explicit human-readable label.
            if (text.length > 0 && supported) {
                out.push(desc);
            }
            continue;
        }
        if ((text.length > 0 || ident.length > 0) && supported) {
            out.push({
                identifier: ident,
                text: text || ident,
                supported: true,
                rawAction: act
            });
        }
    }
    return {
        actions: out,
        defaultAction: defaultAction
    };
}

function isExpandableText(summary, plainBody) {
    var b = String(plainBody || "");
    var s = String(summary || "");
    if (b.length > 120) return true;
    if (b.indexOf("\n") !== -1 && (b.split("\n").length > 3 || b.length > 72)) return true;
    if (s.length > 72 && b.length > 0) return true;
    return false;
}

// Normalize freedesktop expireTimeout (explicitly milliseconds at the input
// boundary, matching the Freedesktop Notifications D-Bus specification and
// verified Quickshell 0.3.2 runtime behavior):
//   - Negative values (e.g. -1): native server-default semantics (-1).
//   - 0 or missing/non-finite: non-expiring semantics (0).
//   - Positive values (> 0): exact duration in milliseconds (no magnitude-based
//     unit conversion).
function normalizeExpireTimeoutMs(rawTimeout) {
    if (rawTimeout === null || rawTimeout === undefined || rawTimeout === "") return 0;
    var et = Number(rawTimeout);
    if (!isFinite(et)) return 0;
    if (et < 0) return -1;
    if (et === 0) return 0;
    return et;
}

function makeHistoryEntry(n, nowMs, existingEntry) {
    var hints = (n && n.hints && typeof n.hints === "object") ? n.hints : null;
    var et = normalizeExpireTimeoutMs(n && n.expireTimeout);
    var remote = isKdeConnectNotification(n);
    var origin = extractOriginName(n);
    var summary = String((n && n.summary) || "").trim();
    var rawBody = String((n && n.body) || "");
    var plainBody = sanitizeBodyText(rawBody);
    var actInfo = normalizeActions(n && n.actions);
    var ts = Number(nowMs) || 0;
    var createdAt = (existingEntry && Number(existingEntry.timestamp) > 0)
        ? Number(existingEntry.timestamp)
        : ts;
    var contentChanged = !existingEntry
        || existingEntry.summary !== summary
        || existingEntry.plainBody !== plainBody;

    return {
        id: n ? Number(n.id) : 0,
        raw: n ? n : null,
        appName: resolveGroupLabel(n, remote, ""),
        appIcon: String((n && n.appIcon) || ""),
        desktopEntry: String((n && n.desktopEntry) || ""),
        groupKey: resolveGroupKey(n, remote),
        groupLabel: resolveGroupLabel(n, remote, ""),
        isKdeConnect: remote,
        originName: origin,
        summary: summary,
        body: plainBody,
        plainBody: plainBody,
        urgency: Number((n && n.urgency) || 0),
        actions: actInfo.actions,
        defaultAction: actInfo.defaultAction,
        transient: !!(n && n.transient),
        resident: !!(n && n.resident),
        expireTimeout: et,
        progress: normalizeProgress(hints),
        image: String((n && n.image) || ""),
        timestamp: createdAt,
        updatedAt: ts,
        read: existingEntry ? (contentChanged ? false : Boolean(existingEntry.read)) : false,
        active: true,
        closedReason: 0,
        expandable: isExpandableText(summary, plainBody)
    };
}

// Upsert a notification into chronological history (newest-first).
// Replacements (same id) update in place without duplicating entries.
// Bounds total history strictly to `maxHistory`.
function upsertHistory(history, entry, maxHistory) {
    var list = toArray(history).slice();
    var cap = clampMaxHistory(maxHistory);
    if (!entry) return list.slice(0, cap);

    for (var i = 0; i < list.length; i++) {
        if (list[i] && list[i].id === entry.id) {
            list[i] = entry;
            return list.slice(0, cap);
        }
    }
    list.unshift(entry);
    if (list.length > cap) {
        list.length = cap;
    }
    return list;
}

// Update an existing entry when its native notification closes.
// Never deletes history on toast expiration; marks inactive and drops live raw
// references so stale D-Bus actions can never be invoked after closure.
function markHistoryClosed(history, id, reason) {
    var nid = Number(id);
    var closeCode = Number(reason) || 0;
    var list = toArray(history).slice();
    for (var i = 0; i < list.length; i++) {
        var it = list[i];
        if (!it || it.id !== nid) continue;
        var markAsRead = it.read || closeCode === CLOSE_DISMISSED || closeCode === CLOSE_REQUESTED;
        list[i] = {
            id: it.id,
            raw: null,
            appName: it.appName,
            appIcon: it.appIcon,
            desktopEntry: it.desktopEntry,
            groupKey: it.groupKey,
            groupLabel: it.groupLabel,
            isKdeConnect: it.isKdeConnect,
            originName: it.originName,
            summary: it.summary,
            body: it.body,
            plainBody: it.plainBody,
            urgency: it.urgency,
            actions: [],
            defaultAction: null,
            transient: it.transient,
            resident: it.resident,
            expireTimeout: it.expireTimeout,
            progress: it.progress,
            image: it.image,
            timestamp: it.timestamp,
            updatedAt: it.updatedAt,
            read: markAsRead,
            active: false,
            closedReason: closeCode,
            expandable: it.expandable
        };
        break;
    }
    return list;
}

function findHistoryEntry(history, id) {
    var nid = Number(id);
    var list = toArray(history);
    for (var i = 0; i < list.length; i++) {
        if (list[i] && list[i].id === nid) return list[i];
    }
    return null;
}

function markRead(history, id) {
    var nid = Number(id);
    var list = toArray(history).slice();
    var changed = false;
    for (var i = 0; i < list.length; i++) {
        var it = list[i];
        if (it && it.id === nid && !it.read) {
            var copy = Object.assign({}, it, { read: true });
            list[i] = copy;
            changed = true;
            break;
        }
    }
    return changed ? list : toArray(history);
}

function markAllRead(history) {
    var list = toArray(history);
    var changed = false;
    var out = new Array(list.length);
    for (var i = 0; i < list.length; i++) {
        var it = list[i];
        if (it && !it.read) {
            out[i] = Object.assign({}, it, { read: true });
            changed = true;
        } else {
            out[i] = it;
        }
    }
    return changed ? out : list;
}

function countUnread(history) {
    var list = toArray(history);
    var count = 0;
    for (var i = 0; i < list.length; i++) {
        if (list[i] && !list[i].read) count += 1;
    }
    return count;
}

function hasCriticalUnread(history) {
    var list = toArray(history);
    for (var i = 0; i < list.length; i++) {
        if (list[i] && !list[i].read && list[i].urgency === URGENCY_CRITICAL) {
            return true;
        }
    }
    return false;
}

function removeHistoryItem(history, id) {
    var nid = Number(id);
    var list = toArray(history);
    var next = [];
    var removedActiveIds = [];
    var removed = false;
    for (var i = 0; i < list.length; i++) {
        var it = list[i];
        if (!it) continue;
        if (it.id === nid) {
            removed = true;
            if (it.active) removedActiveIds.push(it.id);
        } else {
            next.push(it);
        }
    }
    return {
        history: next,
        removed: removed,
        removedActiveIds: removedActiveIds
    };
}

function removeHistoryGroup(history, groupKey) {
    var target = String(groupKey || "");
    var list = toArray(history);
    var next = [];
    var removedIds = [];
    var removedActiveIds = [];
    for (var i = 0; i < list.length; i++) {
        var it = list[i];
        if (!it) continue;
        if (it.groupKey === target) {
            removedIds.push(it.id);
            if (it.active) removedActiveIds.push(it.id);
        } else {
            next.push(it);
        }
    }
    return {
        history: next,
        removedIds: removedIds,
        removedActiveIds: removedActiveIds
    };
}

function clearHistory(history) {
    var list = toArray(history);
    var removedIds = [];
    var removedActiveIds = [];
    for (var i = 0; i < list.length; i++) {
        var it = list[i];
        if (!it) continue;
        removedIds.push(it.id);
        if (it.active) removedActiveIds.push(it.id);
    }
    return {
        history: [],
        removedIds: removedIds,
        removedActiveIds: removedActiveIds
    };
}

// Group notifications by application while maintaining chronological ordering
// (most recent notification first both across groups and inside each group).
function buildGroups(history) {
    var list = toArray(history);
    var map = {};
    var groups = [];
    for (var i = 0; i < list.length; i++) {
        var it = list[i];
        if (!it) continue;
        var key = it.groupKey || "unknown";
        var g = map[key];
        if (!g) {
            g = {
                groupKey: key,
                appName: it.groupLabel || it.appName || "",
                appIcon: it.appIcon || (it.isKdeConnect ? "kdeconnect" : "dialog-information"),
                isKdeConnect: Boolean(it.isKdeConnect),
                count: 0,
                unreadCount: 0,
                hasCritical: false,
                latestTimestamp: Number(it.updatedAt || it.timestamp) || 0,
                items: []
            };
            map[key] = g;
            groups.push(g);
        }
        g.items.push(it);
        g.count += 1;
        if (!it.read) g.unreadCount += 1;
        if (it.urgency === URGENCY_CRITICAL) g.hasCritical = true;
        var ts = Number(it.updatedAt || it.timestamp) || 0;
        if (ts > g.latestTimestamp) g.latestTimestamp = ts;
        if (!g.appIcon && it.appIcon) g.appIcon = it.appIcon;
    }
    groups.sort(function(a, b) {
        return b.latestTimestamp - a.latestTimestamp;
    });
    return groups;
}

// Determine whether a temporary toast overlay should be shown on arrival.
// Under Do Not Disturb, toasts are suppressed while history & badges stay live.
function shouldShowToast(entry, doNotDisturb) {
    if (!entry) return false;
    if (Boolean(doNotDisturb)) return false;
    return true;
}

function canInvokeAction(entry, actionObj) {
    if (!entry || !entry.active) return false;
    if (!actionObj || !actionObj.supported) return false;
    return Boolean(actionObj.rawAction && typeof actionObj.rawAction.invoke === "function");
}

function formatBadgeCount(count) {
    var n = Math.max(0, Math.trunc(Number(count) || 0));
    if (n <= 0) return "";
    if (n > 99) return "99+";
    return String(n);
}

// Relative + locale-aware timestamp formatting.
// `labels` provides localized strings: { justNow, minutesAgo(n), hoursAgo(n) }
// and optional `formatTime(date)` / `formatShortDate(date)` helpers.
function formatTimestamp(timestampMs, nowMs, labels) {
    var ts = Number(timestampMs) || 0;
    var now = Number(nowMs) || 0;
    var lbl = labels || {};
    if (ts <= 0) return "";
    var diffSec = Math.floor((now - ts) / 1000);
    if (diffSec < 60) {
        return lbl.justNow || "Just now";
    }
    var diffMin = Math.floor(diffSec / 60);
    if (diffMin < 60) {
        if (typeof lbl.minutesAgo === "function") return lbl.minutesAgo(diffMin);
        return diffMin + "m ago";
    }
    var d = new Date(ts);
    var cur = new Date(now);
    var sameDay = (d.getFullYear() === cur.getFullYear() &&
                   d.getMonth() === cur.getMonth() &&
                   d.getDate() === cur.getDate());
    if (sameDay) {
        if (typeof lbl.formatTime === "function") return lbl.formatTime(d);
        var hh = String(d.getHours()).padStart(2, "0");
        var mm = String(d.getMinutes()).padStart(2, "0");
        return hh + ":" + mm;
    }
    if (typeof lbl.formatShortDate === "function" && typeof lbl.formatTime === "function") {
        return lbl.formatShortDate(d) + " · " + lbl.formatTime(d);
    }
    return d.toISOString().slice(0, 10);
}
