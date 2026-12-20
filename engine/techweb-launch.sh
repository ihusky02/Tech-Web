#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# techweb-launch.sh - Adaptive Chromium Ozone-Wayland launcher for Sailfish OS (Browser & WebApp/PWA modes)
#
# Usage:
#   techweb-launch.sh --url "https://example.com" [--profile default] [--webapp-id ytmusic] [--title "YouTube Music"] [--gpu auto|accelerated|safe_gles|software] [--scale 2.5] [--ua mobile|desktop]
set -euo pipefail

PATH="/usr/sbin:/sbin:${PATH}"
export PATH

UNSHARE_RUN_ARGS="-U -r -m"
if unshare -U -c --keep-caps -m true >/dev/null 2>&1; then
    UNSHARE_RUN_ARGS="-U -c --keep-caps -m"
elif unshare -U -r --map-auto -m true >/dev/null 2>&1; then
    UNSHARE_RUN_ARGS="-U -r --map-auto -m"
fi

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
DATA_DIR="${HOME}/.local/share/harbour-tech-web"
ENGINE_DIR="${DATA_DIR}/engine"
ROOTFS="${ENGINE_DIR}/rootfs"
PROFILES_DIR="${DATA_DIR}/profiles"
PROFILE_JSON="${DATA_DIR}/gpu_profile.json"
CRASH_STATE="${DATA_DIR}/gpu_crash_count"
LOG_FILE="${DATA_DIR}/engine_last.log"

URL="https://duckduckgo.com"
PROFILE_NAME="default"
WEBAPP_ID=""
TITLE="Tech-Web"
GPU_MODE="auto"
SCALE_FACTOR=""
UA_MODE="mobile"
WINDOW_W="1080"
WINDOW_H="2340"

while [ $# -gt 0 ]; do
    case "$1" in
        --url)       URL="${2:-$URL}"; shift 2 ;;
        --profile)   PROFILE_NAME="${2:-default}"; shift 2 ;;
        --webapp-id) WEBAPP_ID="${2:-}"; shift 2 ;;
        --title)     TITLE="${2:-Tech-Web}"; shift 2 ;;
        --gpu)       GPU_MODE="${2:-auto}"; shift 2 ;;
        --scale)     SCALE_FACTOR="${2:-}"; shift 2 ;;
        --ua)        UA_MODE="${2:-mobile}"; shift 2 ;;
        --width)     WINDOW_W="${2:-1080}"; shift 2 ;;
        --height)    WINDOW_H="${2:-2340}"; shift 2 ;;
        *)           shift ;;
    esac
done

mkdir -p "$DATA_DIR" "$PROFILES_DIR"

if [ ! -x "${ROOTFS}/usr/bin/chromium" ]; then
    echo "ERROR: Tech-Web Chromium engine is not installed yet. Run Install Engine inside Tech-Web." >&2
    exit 2
fi

if [ -n "$WEBAPP_ID" ]; then
    PROFILE_NAME="webapp-${WEBAPP_ID}"
fi
USER_DATA_HOST="${PROFILES_DIR}/${PROFILE_NAME}"
mkdir -p "$USER_DATA_HOST"

# Read computed hardware/GPU defaults from gpu_profile.json if available
eval "$(python3 - "$PROFILE_JSON" "$GPU_MODE" "$SCALE_FACTOR" "$WINDOW_W" "$WINDOW_H" << 'PY'
import json, os, shlex, sys
pfile, gpu_arg, scale_arg, w_arg, h_arg = sys.argv[1:6]
cfg = {}
if os.path.isfile(pfile):
    try:
        with open(pfile, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception:
        cfg = {}
gpu = gpu_arg if gpu_arg and gpu_arg != "auto" else cfg.get("effectiveMode", "safe_gles")
scale = scale_arg if scale_arg else str(cfg.get("scaleFactor", "2.5"))
w = str(cfg.get("screenWidth", w_arg))
h = str(cfg.get("screenHeight", h_arg))
ram_mb = int(cfg.get("ramTotalMb", 4096))
renderer_limit = 2 if ram_mb < 3500 else (3 if ram_mb < 6000 else 5)
js_heap = 256 if ram_mb < 3500 else (384 if ram_mb < 6000 else 512)
print(f"RESOLVED_GPU={shlex.quote(gpu)}")
print(f"RESOLVED_SCALE={shlex.quote(scale)}")
print(f"RESOLVED_W={shlex.quote(w)}")
print(f"RESOLVED_H={shlex.quote(h)}")
print(f"RENDERER_LIMIT={renderer_limit}")
print(f"JS_HEAP_MB={js_heap}")
PY
)"

# Sync Sailfish OS DNS into rootfs before launch
rm -f "${ROOTFS}/etc/resolv.conf" 2>/dev/null || true
cp -L /etc/resolv.conf "${ROOTFS}/etc/resolv.conf" 2>/dev/null || true

# Start nested Qt 5.15 Wayland XdgShell compositor if opt-qt5 is installed on Sailfish OS
SOCK_NAME="wayland-techweb"
HOST_XDG_RT="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
COMPOSITOR_PID=""
CHROME_PID=""
rm -f "${HOST_XDG_RT}/${SOCK_NAME}" "${HOST_XDG_RT}/${SOCK_NAME}.lock" 2>/dev/null || true

cleanup() {
    if [ -n "$CHROME_PID" ]; then
        kill "$CHROME_PID" 2>/dev/null || true
    fi
    if [ -n "$COMPOSITOR_PID" ]; then
        kill "$COMPOSITOR_PID" 2>/dev/null || true
    fi
    rm -f "${HOST_XDG_RT}/${SOCK_NAME}" "${HOST_XDG_RT}/${SOCK_NAME}.lock" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

if [ -x /opt/qt5/bin/qmlscene ] && [ -f "${SCRIPT_DIR}/techweb-compositor.qml" ]; then
    env -u QMLSCENE_DEVICE -u QT_QUICK_BACKEND -u QT_IM_MODULE \
        LD_LIBRARY_PATH="/opt/qt5/lib64:/opt/qt5/lib:${LD_LIBRARY_PATH:-}" \
        QML2_IMPORT_PATH="/opt/qt5/lib64/qt5/qml:/opt/qt5/qml" \
        QT_PLUGIN_PATH="/opt/qt5/lib64/qt5/plugins:/opt/qt5/plugins" \
        QT_QPA_PLATFORM="wayland" \
        QT_WAYLAND_SHELL_INTEGRATION="wl-shell" \
        QT_WAYLAND_DISABLE_WINDOWDECORATION="1" \
        WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-../../display/wayland-0}" \
        /opt/qt5/bin/qmlscene \
            -I /opt/qt5/lib64/qt5/qml \
            "${SCRIPT_DIR}/techweb-compositor.qml" \
            >>"$LOG_FILE" 2>&1 &
    COMPOSITOR_PID=$!
    # Wait up to 4s for compositor socket
    for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16; do
        [ -S "${HOST_XDG_RT}/${SOCK_NAME}" ] && break
        sleep 0.25
    done
fi

run_chromium_once() {
    mode="$1"
    if [ "$UA_MODE" = "mobile" ]; then
        ua_str="Mozilla/5.0 (Linux; Android 14; SailfishOS; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36 TechWeb/0.1"
    else
        ua_str="Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 TechWeb/0.1"
    fi

    set -- \
        "--no-sandbox" \
        "--ozone-platform=wayland" \
        "--enable-features=UseOzonePlatform,OverlayScrollbar,MediaSessionService" \
        "--touch-events=enabled" \
        "--force-device-scale-factor=${RESOLVED_SCALE}" \
        "--window-size=${RESOLVED_W},${RESOLVED_H}" \
        "--user-data-dir=/techweb-profile" \
        "--no-first-run" \
        "--no-default-browser-check" \
        "--disable-background-media-suspend" \
        "--autoplay-policy=no-user-gesture-required" \
        "--renderer-process-limit=${RENDERER_LIMIT}" \
        "--js-flags=--max-old-space-size=${JS_HEAP_MB}" \
        "--user-agent=${ua_str}" \
        "--class=harbour-tech-web"

    case "$mode" in
        accelerated)
            set -- "$@" \
                "--use-gl=egl" \
                "--enable-gpu-rasterization" \
                "--enable-zero-copy" \
                "--ignore-gpu-blocklist" \
                "--enable-accelerated-video-decode"
            ;;
        safe_gles)
            set -- "$@" \
                "--use-gl=angle" \
                "--use-angle=gles-egl" \
                "--disable-gpu-vsync" \
                "--disable-zero-copy"
            ;;
        software|*)
            set -- "$@" \
                "--disable-gpu" \
                "--disable-gpu-compositing" \
                "--use-gl=swiftshader" \
                "--enable-unsafe-swiftshader"
            ;;
    esac

    if [ -n "$WEBAPP_ID" ]; then
        set -- "$@" "--app=${URL}"
    else
        set -- "$@" "${URL}"
    fi

    target_sock="${SOCK_NAME}"
    if [ ! -S "${HOST_XDG_RT}/${SOCK_NAME}" ]; then
        # Direct host socket fallback
        target_sock="wayland-0"
    fi

    unshare ${UNSHARE_RUN_ARGS} /bin/sh -c '
        set -e
        PATH=/usr/sbin:/sbin:/usr/bin:/bin
        ROOTFS="$1"; HOST_RT="$2"; PROF="$3"; SOCK="$4"; shift 4
        mkdir -p "$ROOTFS/techweb-profile" "$ROOTFS/run/techweb-rt" "$ROOTFS/run/pulse"
        mount --rbind /proc "$ROOTFS/proc" 2>/dev/null || mount -t proc proc "$ROOTFS/proc" || true
        mount --rbind /sys "$ROOTFS/sys" 2>/dev/null || true
        mount --rbind /dev "$ROOTFS/dev" 2>/dev/null || true
        mount --bind "$PROF" "$ROOTFS/techweb-profile"
        mount --bind "$HOST_RT" "$ROOTFS/run/techweb-rt"
        if [ -d /run/display ]; then
            mkdir -p "$ROOTFS/run/display"
            mount --bind /run/display "$ROOTFS/run/display" 2>/dev/null || true
        fi
        if [ -d /run/dbus ]; then
            mkdir -p "$ROOTFS/run/dbus"
            mount --bind /run/dbus "$ROOTFS/run/dbus" 2>/dev/null || true
        fi
        exec chroot "$ROOTFS" /usr/bin/env -i \
            HOME=/techweb-profile \
            PATH=/usr/local/bin:/usr/bin:/bin \
            XDG_RUNTIME_DIR=/run/techweb-rt \
            WAYLAND_DISPLAY="$SOCK" \
            DBUS_SESSION_BUS_ADDRESS="unix:path=/run/techweb-rt/dbus/user_bus_socket" \
            PULSE_SERVER="unix:/run/techweb-rt/pulse/native" \
            LANG=C.UTF-8 \
            /usr/bin/chromium "$@"
    ' _ "$ROOTFS" "$HOST_XDG_RT" "$USER_DATA_HOST" "$target_sock" "$@" >>"$LOG_FILE" 2>&1 &
    CHROME_PID=$!
    wait "$CHROME_PID"
    local_rc=$?
    CHROME_PID=""
    return "$local_rc"
}

START_TS="$(date +%s)"
set +e
run_chromium_once "$RESOLVED_GPU"
RC=$?
set -e
ELAPSED=$(( $(date +%s) - START_TS ))

# Automatic GPU crash recovery: if Chromium dies quickly (<6s) in accelerated/safe_gles, step down gracefully
if [ "$RC" -ne 0 ] && [ "$ELAPSED" -lt 6 ]; then
    if [ "$RESOLVED_GPU" = "accelerated" ]; then
        echo "Tech-Web: accelerated GPU exited early (rc=$RC, ${ELAPSED}s); falling back to safe_gles" >>"$LOG_FILE"
        echo "1" > "$CRASH_STATE"
        run_chromium_once "safe_gles" || run_chromium_once "software"
    elif [ "$RESOLVED_GPU" = "safe_gles" ]; then
        echo "Tech-Web: safe_gles exited early (rc=$RC, ${ELAPSED}s); falling back to software" >>"$LOG_FILE"
        echo "2" > "$CRASH_STATE"
        run_chromium_once "software"
    fi
else
    rm -f "$CRASH_STATE" 2>/dev/null || true
fi
