#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# techweb-entry.sh - Single-Window Sailfish OS entrypoint for Tech-Web
#
# When the Chromium engine is installed, opens (or raises) the single Tech-Web browser window
# directly so browsing never spawns a second window. Settings remain one tap away inside the
# bottom drawer (⚙ Ustawienia). On first run (before engine install), launches the Silica setup hub.
set -euo pipefail

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
DATA_DIR="${HOME}/.local/share/harbour-tech-web"
ROOTFS="${DATA_DIR}/engine/rootfs"
LOG_FILE="${DATA_DIR}/engine_last.log"

mkdir -p "$DATA_DIR"

if [ "${1:-}" = "--settings" ] || [ ! -x "${ROOTFS}/usr/bin/chromium" ]; then
    exec sailfish-qml harbour-tech-web
fi

URL="${1:-}"
if [ -n "$URL" ]; then
    exec "${SCRIPT_DIR}/techweb-launch.sh" --url "$URL" >>"$LOG_FILE" 2>&1
else
    exec "${SCRIPT_DIR}/techweb-launch.sh" >>"$LOG_FILE" 2>&1
fi
