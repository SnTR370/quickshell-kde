#!/bin/bash
# Legacy diagnostic rig for the KWin event bridge (superseded by tests/test_kwin_bridge_integration.py).
# Requires explicit opt-in: QS_KDE_WAYLAND_RIG_TESTS=1 bash .rig/e2e.sh --run-legacy-rig
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=_rig_guard.sh
. "$REPO/.rig/_rig_guard.sh"
rig_require_opt_in "e2e.sh" "${1:-}"

TEMPLATE="$REPO/services/kwin/scripts/kwin-event-bridge.js"
BRIDGE_DIR="$REPO/services/kwin/bridge"
rig_make_testroot "qs-ih-e2e"
SOCK="$(rig_unique_socket "kwine2e")"

PLUGIN_HASH=$(printf %s "$TEMPLATE" | sha256sum | cut -c1-8)
PLUGIN_NAME="quickshell-kwineventbridge-$PLUGIN_HASH"
BUS_NAME="org.quickshell.kwineventbridge.$PLUGIN_HASH"

cat > "$TESTROOT/scripts/e2ewin.qml" <<'EOF'
import QtQuick
import QtQuick.Window
Window {
    id: win
    width: 400; height: 300; visible: true; title: "e2e-window"
    property int step: 0
    Component.onCompleted: { win.x = 100; win.y = 100; console.log("WIN-CREATED") }
    Timer {
        interval: 1500; repeat: true; running: true
        onTriggered: {
            step++;
            switch (step) {
                case 1: win.x = 50; win.y = 500; console.log("WIN-MOVE"); break;
                case 2: win.width = 900; console.log("WIN-RESIZE"); break;
                case 3: win.showMinimized(); console.log("WIN-MINIMIZE"); break;
                case 4: win.showNormal(); win.requestActivate(); console.log("WIN-RESTORE"); break;
                case 5: win.visibility = Window.FullScreen; console.log("WIN-FULLSCREEN"); break;
                case 6: console.log("WIN-CLOSE"); Qt.exit(0); break;
            }
        }
    }
}
EOF

cat > "$TESTROOT/scripts/run-inner.sh" <<'INNER'
#!/bin/bash
set -eu
make_harness_qml() {
    cat > "$TESTROOT/scripts/harness.qml" <<EOF
import QtQuick
import "file:$BRIDGE_DIR"

Item {
    KWinEventBridge {
        id: bridge
        onBatchReceived: jsonText => console.log("BATCH:" + jsonText)
        onDesynchronized: reason => console.log("DESYNC:" + reason)
        onActiveChanged: console.log("ACTIVE:" + bridge.active)
        onConnectedChanged: console.log("CONNECTED:" + bridge.connected)
    }
    Component.onCompleted: {
        console.log("HARNESS-START-RESULT:" + bridge.start("$TEMPLATE"));
    }
    Timer { interval: ${1:-12000}; running: true; onTriggered: { console.log("HARNESS-EXIT"); Qt.exit(0); } }
}
EOF
}

wait_log() {
    for _ in $(seq 1 "$3"); do
        grep -aq "$2" "$1" 2>/dev/null && return 0
        sleep 0.2
    done
    echo "E2E-FAIL: marker [$2] not found in $1"
    return 1
}

run_harness() {
    make_harness_qml "$2"
    QT_QPA_PLATFORM=offscreen timeout -k 3 $(( $2 / 1000 + 8 )) \
        /usr/lib/qt6/bin/qml -platform offscreen "$TESTROOT/scripts/harness.qml" \
        > "$1" 2>&1 &
    HARN=$!
}

HARN=""
WINPID=""
KWINPID=""
cleanup_inner() {
    [ -n "$WINPID" ] && kill "$WINPID" 2>/dev/null || true
    [ -n "$HARN" ] && kill "$HARN" 2>/dev/null || true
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
[ -S "$XDG_RUNTIME_DIR/$SOCK" ] && [ ! -L "$XDG_RUNTIME_DIR/$SOCK" ] || { echo "E2E-FAIL: kwin socket never appeared"; exit 1; }
for _ in $(seq 1 150); do qdbus6 org.kde.KWin /KWin org.kde.KWin.activeOutputName >/dev/null 2>&1 && break; sleep 0.1; done
echo "E2E-STEP kwin-up"

echo "== phase A: bridge lifecycle + events =="
run_harness "$TESTROOT/logs/harnessA.log" 14000
wait_log "$TESTROOT/logs/harnessA.log" "HARNESS-START-RESULT:true" 100 || exit 1
sleep 0.6
echo "E2E-STEP harnessA-started"
echo "E2E-STEP scriptLoadedA=$(qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.isScriptLoaded "$PLUGIN_NAME")"

QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY="$SOCK" timeout -k 2 14 /usr/lib/qt6/bin/qml -platform wayland "$TESTROOT/scripts/e2ewin.qml" \
    >"$TESTROOT/logs/e2ewin.log" 2>&1 &
WINPID=$!

sleep 4.6
kdotool activate "$(kdotool search --name e2e-window | head -1)" 2>/dev/null || true
sleep 3.2

qdbus6 org.kde.KWin /VirtualDesktopManager org.kde.KWin.VirtualDesktopManager.createDesktop 1 e2e-second >/dev/null
qdbus6 org.kde.KWin /KWin org.kde.KWin.setCurrentDesktop 2 >/dev/null
DESK2=$(qdbus6 org.kde.KWin /VirtualDesktopManager org.kde.KWin.VirtualDesktopManager.current)
echo "E2E-DESK2:$DESK2"

SPOOF=$(qdbus6 "$BUS_NAME" /org/quickshell/kwinbridge record '{"v":1,"gen":1,"seq":1,"type":"desktop","desktop":"evil"}' 2>&1 || true)
echo "E2E-SPOOF-REPLY:[$SPOOF]"

wait "$WINPID" 2>/dev/null || true
WINPID=""
wait "$HARN" 2>/dev/null || true
HARN=""
echo "E2E-STEP harnessA-exited scriptLoadedAfterA=$(qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.isScriptLoaded "$PLUGIN_NAME")"

echo "== phase B: crash (SIGKILL) leaves an orphan =="
run_harness "$TESTROOT/logs/harnessB.log" 30000
wait_log "$TESTROOT/logs/harnessB.log" "HARNESS-START-RESULT:true" 100 || exit 1
sleep 1.0
kill -9 "$HARN" 2>/dev/null || true
wait "$HARN" 2>/dev/null || true
HARN=""
sleep 0.5
echo "E2E-STEP orphanAfterCrash=$(qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.isScriptLoaded "$PLUGIN_NAME")"

echo "== phase C: restart recovery cleans the orphan =="
run_harness "$TESTROOT/logs/harnessC.log" 5000
wait_log "$TESTROOT/logs/harnessC.log" "HARNESS-START-RESULT:true" 100 || exit 1
sleep 1.5
wait "$HARN" 2>/dev/null || true
HARN=""
echo "E2E-STEP scriptLoadedAfterC=$(qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.isScriptLoaded "$PLUGIN_NAME")"
echo "E2E-DONE"
INNER
chmod 700 "$TESTROOT/scripts/run-inner.sh"

rig_run_isolated "$REPO" \
    --extra-env "XDG_CURRENT_DESKTOP=KDE" \
    --extra-env "KDE_FULL_SESSION=true" \
    --extra-env "QT_FORCE_STDERR_LOGGING=1" \
    --extra-env "TESTROOT=$TESTROOT" \
    --extra-env "TEMPLATE=$TEMPLATE" \
    --extra-env "BRIDGE_DIR=$BRIDGE_DIR" \
    --extra-env "PLUGIN_NAME=$PLUGIN_NAME" \
    --extra-env "BUS_NAME=$BUS_NAME" \
    --extra-env "SOCK=$SOCK" \
    -- bash "$TESTROOT/scripts/run-inner.sh"
