#!/bin/bash
# Internal helper script executed ONLY inside probe-session.sh's isolated D-Bus session.
set -euo pipefail

if [ "${QS_KDE_INTERNAL_RIG_INNER:-0}" != "1" ]; then
    echo "REFUSED: probe-inner.sh must not be invoked directly." >&2
    echo "Run via: QS_KDE_WAYLAND_RIG_TESTS=1 bash .rig/probe-session.sh --run-legacy-rig" >&2
    exit 2
fi

: "${TESTROOT:?}"
: "${SOCK:?}"

KWINPID=""
cleanup_inner() {
    [ -n "$KWINPID" ] && kill "$KWINPID" 2>/dev/null || true
    wait 2>/dev/null || true
}
trap cleanup_inner EXIT INT TERM

env -u QT_QPA_PLATFORM -u WAYLAND_DISPLAY \
    kwin_wayland --virtual --width 1280 --height 800 --no-lockscreen \
    --no-global-shortcuts --no-kactivities --socket "$SOCK" \
    >"$TESTROOT/logs/kwin.log" 2>&1 &
KWINPID=$!

for _ in $(seq 1 150); do [ -S "$XDG_RUNTIME_DIR/$SOCK" ] && [ ! -L "$XDG_RUNTIME_DIR/$SOCK" ] && break; sleep 0.1; done
if [ ! -S "$XDG_RUNTIME_DIR/$SOCK" ] || [ -L "$XDG_RUNTIME_DIR/$SOCK" ]; then
    echo "FAIL: kwin socket never appeared"
    exit 1
fi

for _ in $(seq 1 150); do qdbus6 org.kde.KWin /KWin org.kde.KWin.activeOutputName >/dev/null 2>&1 && break; sleep 0.1; done
echo "== kwin up; scripting interface =="
qdbus6 org.kde.KWin /Scripting 2>&1 | head -12

echo "== loadScript =="
ID=$(qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.loadScript "$TESTROOT/scripts/probe1.js" quickshell-probe 2>&1)
echo "loadScript returned: [$ID]"

echo "== script object introspect =="
qdbus6 "org.kde.KWin" "/Scripting/Script${ID}" 2>&1 | head -15

echo "== run script =="
qdbus6 "org.kde.KWin" "/Scripting/Script${ID}" org.kde.kwin.Script.run 2>&1
sleep 1

echo "== open a test window =="
cat > "$TESTROOT/scripts/testwin.qml" <<'WQML'
import QtQuick
import QtQuick.Window
Window {
    width: 400; height: 300; visible: true; title: "probe-win"
    Component.onCompleted: console.log("TESTWIN created")
    Timer { interval: 2500; running: true; onTriggered: Qt.exit(0) }
}
WQML
QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY="$SOCK" timeout -k 2 6 \
    /usr/lib/qt6/bin/qml -platform wayland "$TESTROOT/scripts/testwin.qml" \
    >"$TESTROOT/logs/testwin.log" 2>&1 || true

sleep 1
echo "== unload script =="
qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.unloadScript quickshell-probe 2>&1
sleep 0.5
kill "$KWINPID" 2>/dev/null || true
wait "$KWINPID" 2>/dev/null || true
KWINPID=""

echo "== kwin log: PROBE lines =="
grep -a "PROBE" "$TESTROOT/logs/kwin.log" || echo "NO PROBE OUTPUT"
echo "== kwin log tail =="
tail -5 "$TESTROOT/logs/kwin.log"
