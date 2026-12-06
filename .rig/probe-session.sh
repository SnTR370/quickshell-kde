#!/bin/bash
# Legacy KWin scripting probe #1 outer launcher.
# Requires explicit opt-in: QS_KDE_WAYLAND_RIG_TESTS=1 bash .rig/probe-session.sh --run-legacy-rig
set -euo pipefail

RIGDIR="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$RIGDIR/.." && pwd)"
# shellcheck source=_rig_guard.sh
. "$REPO/.rig/_rig_guard.sh"
rig_require_opt_in "probe-session.sh" "${1:-}"

rig_make_testroot "qs-probe1"
SOCK="$(rig_unique_socket "kwinih")"

cat > "$TESTROOT/scripts/probe1.js" <<'EOF'
print("PROBE hello");
print("PROBE currentDesktop typeof=" + typeof workspace.currentDesktop);
print("PROBE currentDesktop=" + workspace.currentDesktop);
try { print("PROBE currentDesktopId=" + workspace.currentDesktopId); } catch (e) { print("PROBE currentDesktopId ERR " + e); }
try { print("PROBE currentDesktop.toString=" + workspace.currentDesktop.toString()); } catch (e) { print("PROBE toString ERR " + e); }
try { print("PROBE desktops=" + JSON.stringify(workspace.desktops.map(function(d){ return d ? (d.id + "/" + d.name) : String(d); }))); } catch (e) { print("PROBE desktops ERR " + e); }
print("PROBE windowList n=" + workspace.windowList().length);
var wins = workspace.windowList();
for (var i = 0; i < wins.length; i++) {
  var w = wins[i];
  print("PROBE win internalId=" + w.internalId + " normalWindow=" + w.normalWindow + " output=" + (w.output ? w.output.name : "none"));
}
workspace.windowAdded.connect(function(w) { print("PROBE windowAdded " + w.internalId); });
workspace.windowRemoved.connect(function(w) { print("PROBE windowRemoved " + w.internalId); });
try {
  workspace.currentDesktopChanged.connect(function(a, b) { print("PROBE currentDesktopChanged args=" + a + "," + b + " cur=" + workspace.currentDesktop); });
} catch (e) { print("PROBE connect ERR " + e); }
print("PROBE done-initial");
EOF

rig_run_isolated "$REPO" \
    --extra-env "XDG_CURRENT_DESKTOP=KDE" \
    --extra-env "KDE_FULL_SESSION=true" \
    --extra-env "QS_KDE_INTERNAL_RIG_INNER=1" \
    --extra-env "TESTROOT=$TESTROOT" \
    --extra-env "SOCK=$SOCK" \
    -- bash "$RIGDIR/probe-inner.sh"
