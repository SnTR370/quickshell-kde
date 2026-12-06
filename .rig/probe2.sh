#!/bin/bash
# Legacy KWin rig probe #2 — verifies script lifecycle + script->D-Bus delivery.
# Requires explicit opt-in: QS_KDE_WAYLAND_RIG_TESTS=1 bash .rig/probe2.sh --run-legacy-rig
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=_rig_guard.sh
. "$REPO/.rig/_rig_guard.sh"
rig_require_opt_in "probe2.sh" "${1:-}"

rig_make_testroot "qs-probe2"
SOCK="$(rig_unique_socket "kwinp2")"

cat > "$TESTROOT/scripts/probe2.js" <<'EOF'
var desktops = workspace.desktops;
print("PROBE2 desktops=" + desktops.length);
if (desktops.length < 2) {
    callDBus("org.kde.KWin", "/VirtualDesktopManager",
             "org.kde.KWin.VirtualDesktopManager", "createDesktop",
             "1", "probe2-second");
}
var cd = workspace.currentDesktop;
print("PROBE2 currentDesktop typeof=" + typeof cd + " value=" + cd);
print("PROBE2 windowList n=" + workspace.windowList().length);
workspace.windowAdded.connect(function(w) {
    print("PROBE2 windowAdded " + (w ? w.internalId : "null"));
});
callDBus("org.kde.KWin", "/KWin", "org.kde.KWin", "nextDesktop");
EOF

cat > "$TESTROOT/scripts/testwin.qml" <<'WQML'
import QtQuick
import QtQuick.Window
Window {
    width: 400; height: 300; visible: true; title: "probe2-win"
    Component.onCompleted: console.log("TESTWIN created")
    Timer { interval: 3000; running: true; onTriggered: Qt.exit(0) }
}
WQML

cat > "$TESTROOT/scripts/run-inner.sh" <<'INNER'
#!/bin/bash
set -eu
KWINPID=""
cleanup_inner() {
    [ -n "$KWINPID" ] && kill "$KWINPID" 2>/dev/null || true
    wait 2>/dev/null || true
}
trap cleanup_inner EXIT INT TERM

export QT_LOGGING_RULES="kwin_*.debug=true;*.debug=false"
env -u QT_QPA_PLATFORM -u WAYLAND_DISPLAY \
    kwin_wayland --virtual --width 1280 --height 800 --no-lockscreen \
    --no-global-shortcuts --no-kactivities --socket "$SOCK" \
    >"$TESTROOT/logs/kwin.log" 2>&1 &
KWINPID=$!

for _ in $(seq 1 150); do [ -S "$XDG_RUNTIME_DIR/$SOCK" ] && [ ! -L "$XDG_RUNTIME_DIR/$SOCK" ] && break; sleep 0.1; done
if [ ! -S "$XDG_RUNTIME_DIR/$SOCK" ] || [ -L "$XDG_RUNTIME_DIR/$SOCK" ]; then
    echo "RIG-FAIL: kwin socket never appeared"
    exit 1
fi

for _ in $(seq 1 150); do qdbus6 org.kde.KWin /KWin org.kde.KWin.activeOutputName >/dev/null 2>&1 && break; sleep 0.1; done
echo "RIG-OK: kwin up on socket $SOCK"

echo "== desktop state before script =="
qdbus6 org.kde.KWin /VirtualDesktopManager org.kde.KWin.VirtualDesktopManager.current
BEFORE_COUNT=$(qdbus6 --literal org.kde.KWin /VirtualDesktopManager org.kde.KWin.VirtualDesktopManager.desktops 2>/dev/null | grep -o "Argument: (u\?iss)" | wc -l || true)
echo "desktop count before: $BEFORE_COUNT"

echo "== loadScript =="
ID=$(qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.loadScript "$TESTROOT/scripts/probe2.js" quickshell-probe2 2>&1)
echo "loadScript id=[$ID]"
case "$ID" in ''|*[!0-9]*) echo "RIG-FAIL: loadScript returned non-numeric"; exit 1;; esac

echo "isScriptLoaded before run: $(qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.isScriptLoaded quickshell-probe2)"

echo "== run script =="
qdbus6 "org.kde.KWin" "/Scripting/Script${ID}" org.kde.kwin.Script.run 2>&1
sleep 1.5

echo "== desktop state after script (callDBus nextDesktop effect) =="
AFTER_COUNT=$(qdbus6 --literal org.kde.KWin /VirtualDesktopManager org.kde.KWin.VirtualDesktopManager.desktops 2>/dev/null | grep -o "Argument: (u\?iss)" | wc -l || true)
echo "desktop count after: $AFTER_COUNT"

echo "== create a test window (timeout -k guarded) =="
QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY="$SOCK" timeout -k 2 8 \
    /usr/lib/qt6/bin/qml -platform wayland "$TESTROOT/scripts/testwin.qml" \
    >"$TESTROOT/logs/testwin.log" 2>&1 || true
sleep 0.5

echo "== window enumeration via /WindowsRunner =="
qdbus6 --literal org.kde.KWin /WindowsRunner org.kde.krunner1.Match "" 2>&1 | grep -o '"[0-9a-f-]\{8,\}"' | sort -u | head -5 || true

echo "== unloadScript =="
qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.unloadScript quickshell-probe2
echo "isScriptLoaded after unload: $(qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.isScriptLoaded quickshell-probe2)"

kill "$KWINPID" 2>/dev/null || true
wait "$KWINPID" 2>/dev/null || true
KWINPID=""
echo "== kwin.log size: $(wc -c < "$TESTROOT/logs/kwin.log") =="
grep -a "PROBE2" "$TESTROOT/logs/kwin.log" || echo "(no PROBE2 lines in log)"
INNER
chmod 700 "$TESTROOT/scripts/run-inner.sh"

rig_run_isolated "$REPO" \
    --extra-env "XDG_CURRENT_DESKTOP=KDE" \
    --extra-env "KDE_FULL_SESSION=true" \
    --extra-env "QT_FORCE_STDERR_LOGGING=1" \
    --extra-env "TESTROOT=$TESTROOT" \
    --extra-env "SOCK=$SOCK" \
    -- bash "$TESTROOT/scripts/run-inner.sh"
