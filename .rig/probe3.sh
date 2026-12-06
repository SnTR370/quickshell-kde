#!/bin/bash
# Legacy KWin 6.8 callDBus marshalling/callback probe against the bridge.
# Requires explicit opt-in: QS_KDE_WAYLAND_RIG_TESTS=1 bash .rig/probe3.sh --run-legacy-rig
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=_rig_guard.sh
. "$REPO/.rig/_rig_guard.sh"
rig_require_opt_in "probe3.sh" "${1:-}"

TEMPLATE="$REPO/services/kwin/scripts/kwin-event-bridge.js"
BRIDGE_DIR="$REPO/services/kwin/bridge"
rig_make_testroot "qs-probe3"
SOCK="$(rig_unique_socket "kwinp3")"

cat > "$TESTROOT/scripts/harness.qml" <<EOF
import QtQuick
import "file:$BRIDGE_DIR"
Item {
    KWinEventBridge {
        id: bridge
        onBatchReceived: jsonText => console.log("BATCH:" + jsonText)
        onDesynchronized: reason => console.log("DESYNC:" + reason)
    }
    Component.onCompleted: console.log("HARNESS-START-RESULT:" + bridge.start("$TEMPLATE"))
    Timer { interval: 20000; running: true; onTriggered: Qt.exit(0) }
}
EOF

cat > "$TESTROOT/scripts/probe3.js" <<'EOF'
print("PROBE3 start");
var BUS = "__BUS__";
var PAYLOAD = JSON.stringify({v:1,gen:999999,seq:1,type:"desktop",desktop:"probe3-marker"});
try { callDBus(BUS, "/org/quickshell/kwinbridge", "org.quickshell.kwinbridge", "record", PAYLOAD); print("PROBE3 sent-nocallback"); } catch (e) { print("PROBE3 nocallback ERR " + e); }
try { callDBus("org.dead.service", "/", "", "foo", "x", function () { print("PROBE3 one-cb SUCCESS-cb"); }); print("PROBE3 sent-onecb"); } catch (e) { print("PROBE3 onecb ERR " + e); }
try { callDBus("org.dead.service", "/", "", "foo", "x", function () { print("PROBE3 two-cb SUCCESS-cb"); }, function (e) { print("PROBE3 two-cb ERROR-cb " + e); }); print("PROBE3 sent-twocb"); } catch (e) { print("PROBE3 twocb ERR " + e); }
try { callDBus(BUS, "/org/quickshell/kwinbridge", "org.quickshell.kwinbridge", "record", PAYLOAD, function () { print("PROBE3 realbridge SUCCESS-cb"); }); print("PROBE3 sent-realcb"); } catch (e) { print("PROBE3 realcb ERR " + e); }
print("PROBE3 done");
EOF

PLUGIN_HASH=$(printf %s "$TEMPLATE" | sha256sum | cut -c1-8)
BUS_NAME="org.quickshell.kwineventbridge.$PLUGIN_HASH"
sed -i "s/__BUS__/$BUS_NAME/" "$TESTROOT/scripts/probe3.js"

cat > "$TESTROOT/scripts/run-inner.sh" <<'INNER'
#!/bin/bash
set -eu
KWINPID=""
HARN=""
cleanup_inner() {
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
[ -S "$XDG_RUNTIME_DIR/$SOCK" ] && [ ! -L "$XDG_RUNTIME_DIR/$SOCK" ] || { echo "PROBE3-FAIL: kwin socket never appeared"; exit 1; }
for _ in $(seq 1 150); do qdbus6 org.kde.KWin /KWin org.kde.KWin.activeOutputName >/dev/null 2>&1 && break; sleep 0.1; done

QT_QPA_PLATFORM=offscreen timeout -k 3 20 /usr/lib/qt6/bin/qml -platform offscreen "$TESTROOT/scripts/harness.qml" >"$TESTROOT/logs/harness.log" 2>&1 &
HARN=$!
for _ in $(seq 1 100); do grep -aq "HARNESS-START-RESULT:true" "$TESTROOT/logs/harness.log" 2>/dev/null && break; sleep 0.2; done
sleep 0.5

ID=$(qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.loadScript "$TESTROOT/scripts/probe3.js" probe3)
qdbus6 "org.kde.KWin" "/Scripting/Script${ID}" org.kde.kwin.Script.run
sleep 3
kill "$HARN" 2>/dev/null || true
wait "$HARN" 2>/dev/null || true
HARN=""
echo "=== PROBE3 prints from kwin.log:"
grep -a "PROBE3" "$TESTROOT/logs/kwin.log" || echo "(none)"
echo "=== harness batches:"
grep -a "BATCH:\|DESYNC" "$TESTROOT/logs/harness.log" || echo "(none)"
kill "$KWINPID" 2>/dev/null || true
wait "$KWINPID" 2>/dev/null || true
KWINPID=""
INNER
chmod 700 "$TESTROOT/scripts/run-inner.sh"

rig_run_isolated "$REPO" \
    --extra-env "XDG_CURRENT_DESKTOP=KDE" \
    --extra-env "KDE_FULL_SESSION=true" \
    --extra-env "QT_FORCE_STDERR_LOGGING=1" \
    --extra-env "TESTROOT=$TESTROOT" \
    --extra-env "BUS_NAME=$BUS_NAME" \
    --extra-env "SOCK=$SOCK" \
    -- bash "$TESTROOT/scripts/run-inner.sh"
