#!/usr/bin/env bash
# Native KGlobalAccel command target for QS-KDE Super/Meta launcher toggle.
# Queries KWin's current active output name and triggers the running QS-KDE
# instance via Quickshell's built-in IPC socket (works even when the Top Bar
# is hidden on all displays).
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SHELL_QML="${QS_KDE_SHELL_QML:-$(cd "$SCRIPT_DIR/../../.." && pwd)/shell.qml}"

ACTIVE_OUT=""
if command -v qdbus6 >/dev/null 2>&1; then
    ACTIVE_OUT="$(qdbus6 org.kde.KWin /KWin org.kde.KWin.activeOutputName 2>/dev/null | tr -d '\r\n')" || ACTIVE_OUT=""
fi

if ! command -v quickshell >/dev/null 2>&1; then
    exit 1
fi

if [ -n "$ACTIVE_OUT" ]; then
    exec quickshell ipc -p "$SHELL_QML" call launcher toggle "$ACTIVE_OUT"
else
    exec quickshell ipc -p "$SHELL_QML" call launcher toggle ""
fi
