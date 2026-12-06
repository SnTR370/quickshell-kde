#!/bin/bash
# Legacy KWin virtual socket diagnostic script.
# Requires explicit opt-in: QS_KDE_WAYLAND_RIG_TESTS=1 bash .rig/kwin-diag.sh --run-legacy-rig
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=_rig_guard.sh
. "$REPO/.rig/_rig_guard.sh"
rig_require_opt_in "kwin-diag.sh" "${1:-}"

rig_make_testroot "qs-kwin-diag"
SOCK="$(rig_unique_socket "kwinih")"

cat > "$TESTROOT/scripts/diag-inner.sh" <<'INNER'
#!/bin/bash
set -eu
KWINPID=""
trap '[ -n "$KWINPID" ] && kill "$KWINPID" 2>/dev/null || true; wait 2>/dev/null || true' EXIT INT TERM
export QT_LOGGING_RULES="kwin_*.debug=true;*.debug=false"
env -u QT_QPA_PLATFORM -u WAYLAND_DISPLAY \
    kwin_wayland --virtual --width 1280 --height 800 --no-lockscreen \
    --no-global-shortcuts --no-kactivities --socket "$SOCK" \
    >"$TESTROOT/logs/kwin.log" 2>&1 &
KWINPID=$!
for i in $(seq 1 20); do
    sleep 0.5
    ENTRIES="$(ls -1 "$XDG_RUNTIME_DIR" 2>/dev/null | tr '\n' ' ')"
    echo "t=$((i*5))00ms runtime=[$ENTRIES]"
done
echo "--- kwin alive?"; kill -0 "$KWINPID" && echo yes || echo no
kill "$KWINPID" 2>/dev/null || true
wait "$KWINPID" 2>/dev/null || true
KWINPID=""
echo "--- kwin.log first 60 lines:"
head -60 "$TESTROOT/logs/kwin.log"
echo "--- kwin.log size: $(wc -c < "$TESTROOT/logs/kwin.log")"
INNER
chmod 700 "$TESTROOT/scripts/diag-inner.sh"

rig_run_isolated "$REPO" \
    --extra-env "XDG_CURRENT_DESKTOP=KDE" \
    --extra-env "KDE_FULL_SESSION=true" \
    --extra-env "TESTROOT=$TESTROOT" \
    --extra-env "SOCK=$SOCK" \
    -- bash "$TESTROOT/scripts/diag-inner.sh"
