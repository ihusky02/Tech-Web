#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# techweb-entry.sh - Single-Window Sailfish OS entrypoint for Tech-Web
#
# When the Chromium engine is installed, opens (or raises) the single Tech-Web browser window
# directly so browsing never spawns a second window. Settings & Updates remain one tap away
# inside the bottom drawer. Prefers user runtime updates in ~/.local/share/harbour-tech-web/runtime/.
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
DATA_DIR="${HOME}/.local/share/harbour-tech-web"
ROOTFS="${DATA_DIR}/engine/rootfs"
LOG_FILE="${DATA_DIR}/engine_last.log"

mkdir -p "$DATA_DIR"

if [ "${1:-}" = "--settings" ] || [ "${1:-}" = "--updates" ] || [ ! -x "${ROOTFS}/usr/bin/chromium" ]; then
    if [ "${1:-}" = "--updates" ]; then
        printf "updates\n" > "${DATA_DIR}/.start_page" 2>/dev/null || true
    fi
    exec sailfish-qml harbour-tech-web
fi

LAUNCHER="${SCRIPT_DIR}/techweb-launch.sh"
if [ -f "${DATA_DIR}/runtime/engine/techweb-launch.sh" ]; then
    chmod 0755 "${DATA_DIR}/runtime/engine/techweb-launch.sh" 2>/dev/null || true
    LAUNCHER="${DATA_DIR}/runtime/engine/techweb-launch.sh"
fi

URL="${1:-}"
if [ -n "$URL" ]; then
    exec sh "$LAUNCHER" --url "$URL" >>"$LOG_FILE" 2>&1
else
    exec sh "$LAUNCHER" >>"$LOG_FILE" 2>&1
fi
