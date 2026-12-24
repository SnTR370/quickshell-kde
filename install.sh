#!/bin/sh
# quickshell-kde arena installer bootstrap.
#
# Convenience entrypoint for the normal per-user install/update flow. It
# never uses root, never installs packages and never touches a running
# Plasma session. All real work is done by installer/arena_installer.py.
#
#   ./install.sh                       install this checkout for the current user
#   ./install.sh --dry-run             show the plan, change nothing
#   ./install.sh --build-bridge        also build the optional native KWin bridge
#   ./install.sh --enable-autostart    start the shell at login (opt-in)
#   ./install.sh update [args...]      upgrade from this checkout
#   ./install.sh doctor                diagnose dependencies / installation
#   ./install.sh <other-command> ...   forward any installer command
#
# Environment:
#   PYTHON              python interpreter to use (default: python3)
#   ARENA_SKIP_DOCTOR=1 skip the pre-install doctor summary

set -eu

DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
INSTALLER="$DIR/installer/arena_installer.py"
PY="${PYTHON:-python3}"

if [ "$(id -u)" -eq 0 ]; then
    echo "error: the arena installer is per-user only; do not run it as root." >&2
    echo "       run it as your normal desktop user instead." >&2
    exit 2
fi

if ! command -v "$PY" >/dev/null 2>&1; then
    echo "error: python3 is required but was not found on PATH." >&2
    exit 1
fi

if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)'; then
    echo "error: Python 3.9+ is required for the arena installer." >&2
    exit 1
fi

if [ ! -f "$INSTALLER" ]; then
    echo "error: $INSTALLER is missing; run this script from a full checkout." >&2
    exit 1
fi

cmd="install"
if [ "$#" -gt 0 ]; then
    case "$1" in
        install|update)
            cmd="$1"
            shift
            ;;
        doctor|list|rollback|uninstall|repair|activate|deactivate|prune)
            # These commands do not take a source argument.
            exec "$PY" "$INSTALLER" "$@"
            ;;
    esac
fi

if [ "${ARENA_SKIP_DOCTOR:-0}" != "1" ] && command -v "$PY" >/dev/null 2>&1; then
    if ! "$PY" "$INSTALLER" doctor >/dev/null 2>&1; then
        echo "warning: 'doctor' reported problems; the shell may not start." >&2
        echo "         run '$PY $INSTALLER doctor' for actionable details." >&2
    fi
fi

exec "$PY" "$INSTALLER" "$cmd" "$DIR" "$@"
