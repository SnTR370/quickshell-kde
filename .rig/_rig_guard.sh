#!/bin/bash
# Safety guard and isolated session launcher for legacy diagnostic scripts in .rig/.
#
# Maintained automated Wayland rig coverage lives in `tests/`:
#   - tests/test_kwin_bridge_integration.py
#   - tests/test_dock_meta_shortcuts.py
#   - tests/test_milestone_3a.py (test_09)
#   - tests/test_runtime_ux.py (test_11)
#
# Legacy `.rig/*.sh` scripts are retained for manual compositor diagnostics only
# and refuse to execute unless BOTH:
#   1. QS_KDE_WAYLAND_RIG_TESTS=1 is set in the environment, AND
#   2. `--run-legacy-rig` is passed as the first argument (or QS_KDE_ALLOW_LEGACY_RIG=1).
set -euo pipefail

rig_require_opt_in() {
    local script_name="${1:-.rig script}"
    local arg1="${2:-}"
    if [ "${QS_KDE_WAYLAND_RIG_TESTS:-0}" != "1" ]; then
        echo "REFUSED: legacy rig '${script_name}' is disabled by default." >&2
        echo "Use maintained unittest suites instead, or opt in explicitly with:" >&2
        echo "  QS_KDE_WAYLAND_RIG_TESTS=1 bash .rig/${script_name} --run-legacy-rig" >&2
        exit 2
    fi
    if [ "$arg1" != "--run-legacy-rig" ] && [ "${QS_KDE_ALLOW_LEGACY_RIG:-0}" != "1" ]; then
        echo "REFUSED: legacy rig '${script_name}' requires '--run-legacy-rig' (or QS_KDE_ALLOW_LEGACY_RIG=1)." >&2
        echo "Example: QS_KDE_WAYLAND_RIG_TESTS=1 bash .rig/${script_name} --run-legacy-rig" >&2
        exit 2
    fi
}

rig_make_testroot() {
    local prefix="${1:-qs-rig}"
    TESTROOT="$(mktemp -d "/tmp/${prefix}-XXXXXX")"
    chmod 700 "$TESTROOT"
    mkdir -p "$TESTROOT/scripts" "$TESTROOT/logs"
    export TESTROOT
    trap 'rm -rf "$TESTROOT"' EXIT INT TERM
}

rig_unique_socket() {
    local prefix="${1:-qs-rig}"
    printf '%s-%s-%s' "$prefix" "$$" "$(od -An -N3 -tx1 /dev/urandom | tr -d ' \n')"
}

rig_wait_wayland_socket() {
    local sock_path="$1"
    local kwin_pid="${2:-}"
    for _ in $(seq 1 150); do
        if [ -n "$kwin_pid" ] && ! kill -0 "$kwin_pid" 2>/dev/null; then
            echo "RIG-FAIL: kwin_wayland exited before socket appeared ($sock_path)" >&2
            return 1
        fi
        if [ -S "$sock_path" ] && [ ! -L "$sock_path" ]; then
            return 0
        fi
        sleep 0.1
    done
    echo "RIG-FAIL: private Wayland socket never became ready: $sock_path" >&2
    return 1
}

rig_run_isolated() {
    local repo="$1"
    shift
    python3 "$repo/tests/qs_test_env.py" \
        --tmpdir "$TESTROOT" \
        --cwd "$repo" \
        --allow-kde-session-simulation \
        "$@"
}
