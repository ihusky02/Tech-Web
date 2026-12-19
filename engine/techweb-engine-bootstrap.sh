#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# techweb-engine-bootstrap.sh - Install minimal isolated Debian ARM64 Chromium Ozone-Wayland runtime
# into ~/.local/share/harbour-tech-web/engine/rootfs without requiring Flatpak or Android VM.
set -euo pipefail

DATA_DIR="${HOME}/.local/share/harbour-tech-web"
ENGINE_DIR="${DATA_DIR}/engine"
ROOTFS="${ENGINE_DIR}/rootfs"
TMP_DIR="${ENGINE_DIR}/.bootstrap_tmp"
ARCH="$(uname -m)"

case "$ARCH" in
    aarch64|arm64) DEB_ARCH="arm64" ;;
    armv7l|armhf)  DEB_ARCH="armhf" ;;
    x86_64)        DEB_ARCH="amd64" ;;
    *)
        echo "ERROR: Unsupported architecture: ${ARCH}" >&2
        exit 1
        ;;
esac

# Official Debian cloud/container rootfs tarball mirror (bookworm minimal base, ~28 MB)
DEBIAN_SUITE="bookworm"
ROOTFS_URLS=(
    "https://github.com/debuerreotype/docker-debian-artifacts/raw/dist-${DEB_ARCH}/${DEBIAN_SUITE}/slim/oci/blobs/rootfs.tar.gz"
    "https://deb.debian.org/debian/pool/main/d/debootstrap/"
)

stage() {
    echo "STAGE:$1:$2"
}

if [ -x "${ROOTFS}/usr/bin/chromium" ] && [ "${1:-}" != "--force" ]; then
    stage "ready" "Chromium engine is already installed"
    exit 0
fi

mkdir -p "$ENGINE_DIR" "$TMP_DIR"
rm -rf "${ROOTFS}.new"
mkdir -p "${ROOTFS}.new"

stage "downloading" "Downloading minimal Debian ${DEBIAN_SUITE} (${DEB_ARCH}) runtime..."

TARBALL="${TMP_DIR}/debian-slim-${DEB_ARCH}.tar.gz"
if ! curl -fsSL --retry 3 --connect-timeout 20 -o "$TARBALL" "${ROOTFS_URLS[0]}"; then
    # Fallback: resolve latest rootfs tarball from Linux Containers image server (images.linuxcontainers.org)
    stage "downloading" "Trying LinuxContainers Debian ${DEBIAN_SUITE} (${DEB_ARCH}) mirror..."
    IMG_BASE="https://images.linuxcontainers.org/images/debian/${DEBIAN_SUITE}/${DEB_ARCH}/default"
    LATEST_DIR="$(curl -fsSL --connect-timeout 15 "${IMG_BASE}/" | grep -oE '[0-9]{8}_[0-9]{2}:[0-9]{2}/' | sort | tail -n 1 || true)"
    if [ -z "$LATEST_DIR" ]; then
        echo "ERROR: Could not locate Debian ${DEBIAN_SUITE} ${DEB_ARCH} base image." >&2
        exit 1
    fi
    TARBALL="${TMP_DIR}/debian-rootfs.tar.xz"
    curl -fsSL --retry 3 --connect-timeout 20 -o "$TARBALL" "${IMG_BASE}/${LATEST_DIR}rootfs.tar.xz"
fi

stage "extracting" "Extracting base runtime into user storage..."
unshare -U -r tar -xf "$TARBALL" -C "${ROOTFS}.new" --exclude='dev/*'

# Copy DNS resolver & basic /etc files from host Sailfish OS
mkdir -p "${ROOTFS}.new/etc" "${ROOTFS}.new/dev" "${ROOTFS}.new/proc" "${ROOTFS}.new/sys" "${ROOTFS}.new/tmp" "${ROOTFS}.new/run"
cp -L /etc/resolv.conf "${ROOTFS}.new/etc/resolv.conf" 2>/dev/null || printf "nameserver 1.1.1.1\nnameserver 8.8.8.8\n" > "${ROOTFS}.new/etc/resolv.conf"

# Configure apt to keep disk footprint minimal
cat > "${ROOTFS}.new/etc/apt/apt.conf.d/99techweb-minimal" << 'EOF'
APT::Install-Recommends "0";
APT::Install-Suggests "0";
Acquire::Languages "none";
EOF

stage "installing_chromium" "Installing Chromium Ozone-Wayland, Mesa GLES/EGL, audio & fonts..."

unshare -U -r -m /bin/sh -c "
set -e
mount --rbind /proc '${ROOTFS}.new/proc' 2>/dev/null || mount -t proc proc '${ROOTFS}.new/proc' || true
mount --rbind /sys '${ROOTFS}.new/sys' 2>/dev/null || true
mount --rbind /dev '${ROOTFS}.new/dev' 2>/dev/null || true
chroot '${ROOTFS}.new' /usr/bin/env -i \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    /bin/sh -c '
        apt-get update && \
        apt-get install -y --no-install-recommends \
            chromium \
            libegl-mesa0 \
            libgl1-mesa-dri \
            libgles2 \
            libwayland-client0 \
            libwayland-egl1 \
            libwayland-cursor0 \
            libxkbcommon0 \
            libpulse0 \
            ca-certificates \
            fonts-noto-core \
            fonts-noto-color-emoji && \
        apt-get clean && \
        rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*
    '
"

if [ ! -x "${ROOTFS}.new/usr/bin/chromium" ]; then
    echo "ERROR: Chromium binary missing after installation." >&2
    exit 1
fi

stage "verifying" "Verifying Chromium engine version..."
CHROMIUM_VER="$(unshare -U -r chroot "${ROOTFS}.new" /usr/bin/chromium --version 2>/dev/null || echo 'Chromium')"

rm -rf "${ROOTFS}.old"
if [ -d "$ROOTFS" ]; then
    mv "$ROOTFS" "${ROOTFS}.old"
fi
mv "${ROOTFS}.new" "$ROOTFS"
rm -rf "${ROOTFS}.old" "$TMP_DIR"

echo "${CHROMIUM_VER}" > "${ENGINE_DIR}/ENGINE_VERSION"
stage "ready" "Installed ${CHROMIUM_VER}"
