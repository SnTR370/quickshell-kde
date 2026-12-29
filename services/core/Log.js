.pragma library

const LogLevel = {
    DEBUG: 0,
    INFO: 1,
    WARN: 2,
    ERROR: 3
};

let currentLevel = LogLevel.DEBUG;

function _pad2(n) {
    return (n < 10 ? "0" : "") + String(n);
}

// Format local wall-clock time with explicit ISO-8601 UTC offset (e.g.
// "23:09:54+03:00" or "20:09:54Z") so QML logs align cleanly with Quickshell
// and systemd journal timestamps without UTC/local ambiguity.
function formatTimestamp(date) {
    const d = (date instanceof Date && !isNaN(date.getTime())) ? date : new Date();
    const hh = _pad2(d.getHours());
    const mm = _pad2(d.getMinutes());
    const ss = _pad2(d.getSeconds());
    const offsetMin = -d.getTimezoneOffset(); // minutes east of UTC
    if (offsetMin === 0) {
        return `${hh}:${mm}:${ss}Z`;
    }
    const sign = offsetMin > 0 ? "+" : "-";
    const absMin = Math.abs(offsetMin);
    const offH = _pad2(Math.floor(absMin / 60));
    const offM = _pad2(absMin % 60);
    return `${hh}:${mm}:${ss}${sign}${offH}:${offM}`;
}

function format(levelStr, tag, msg, date) {
    const timestamp = formatTimestamp(date);
    return `[${timestamp}] [${levelStr}] [${tag}] ${msg}`;
}

function debug(tag, msg) {
    if (currentLevel <= LogLevel.DEBUG) {
        console.log(format("DEBUG", tag, msg));
    }
}

function info(tag, msg) {
    if (currentLevel <= LogLevel.INFO) {
        console.log(format("INFO ", tag, msg));
    }
}

function warn(tag, msg) {
    if (currentLevel <= LogLevel.WARN) {
        console.warn(format("WARN ", tag, msg));
    }
}

function error(tag, msg) {
    if (currentLevel <= LogLevel.ERROR) {
        console.error(format("ERROR", tag, msg));
    }
}
