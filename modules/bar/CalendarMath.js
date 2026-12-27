.pragma library

// Pure deterministic calendar math (zero QML/Qt dependencies; Node vm testable).
// Months are 1-indexed (1 = January .. 12 = December).
// qtFirstDayOfWeek follows Qt::DayOfWeek (1 = Monday .. 7 = Sunday).

function normalizeFirstDayJs(qtFirstDayOfWeek) {
    var d = Math.trunc(Number(qtFirstDayOfWeek));
    if (!Number.isFinite(d) || d < 1 || d > 7) d = 1; // Default Monday (ISO)
    // Map Qt::DayOfWeek (1=Mon..6=Sat, 7=Sun) -> JS getDay() (0=Sun, 1=Mon..6=Sat).
    return d % 7;
}

function daysInMonth(year, month) {
    var y = Math.trunc(Number(year));
    var m = Math.trunc(Number(month));
    if (!Number.isFinite(y) || !Number.isFinite(m) || m < 1 || m > 12) return 30;
    return new Date(y, m, 0).getDate();
}

function stepMonth(year, month, delta) {
    var y = Math.trunc(Number(year));
    var m = Math.trunc(Number(month));
    var d = Math.trunc(Number(delta) || 0);
    var total = (y * 12) + (m - 1) + d;
    var nextYear = Math.floor(total / 12);
    var nextMonth = ((total % 12) + 12) % 12 + 1;
    return { year: nextYear, month: nextMonth };
}

// Rotate a 7-entry array indexed by JS getDay() (0=Sun..6=Sat) to begin on
// qtFirstDayOfWeek (1=Mon..7=Sun).
function orderedWeekdays(qtFirstDayOfWeek, sunToSatLabels) {
    var labels = (Array.isArray(sunToSatLabels) && sunToSatLabels.length === 7)
        ? sunToSatLabels
        : ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    var start = normalizeFirstDayJs(qtFirstDayOfWeek);
    var out = [];
    for (var i = 0; i < 7; i++) {
        out.push(labels[(start + i) % 7]);
    }
    return out;
}

// Build a stable 6-week (42-cell) calendar grid for (year, month).
function buildMonthGrid(year, month, qtFirstDayOfWeek, todayYear, todayMonth, todayDay) {
    var y = Math.trunc(Number(year));
    var m = Math.trunc(Number(month));
    var firstJs = normalizeFirstDayJs(qtFirstDayOfWeek);
    var firstOfMonthJs = new Date(y, m - 1, 1).getDay();
    var leading = (firstOfMonthJs - firstJs + 7) % 7;

    var prev = stepMonth(y, m, -1);
    var prevDays = daysInMonth(prev.year, prev.month);
    var curDays = daysInMonth(y, m);
    var next = stepMonth(y, m, 1);

    var cells = [];
    for (var i = 0; i < 42; i++) {
        var cy, cm, cd, inMonth;
        if (i < leading) {
            cy = prev.year;
            cm = prev.month;
            cd = prevDays - leading + 1 + i;
            inMonth = false;
        } else if (i < leading + curDays) {
            cy = y;
            cm = m;
            cd = i - leading + 1;
            inMonth = true;
        } else {
            cy = next.year;
            cm = next.month;
            cd = i - (leading + curDays) + 1;
            inMonth = false;
        }
        cells.push({
            year: cy,
            month: cm,
            day: cd,
            inCurrentMonth: inMonth,
            isToday: (cy === todayYear && cm === todayMonth && cd === todayDay)
        });
    }
    return cells;
}
