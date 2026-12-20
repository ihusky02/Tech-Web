<p align="center">
  <img src="icons/harbour-tech-web-512.png" alt="Tech-Web Icon" width="128" />
</p>

<h1 align="center">Tech-Web</h1>

<p align="center">
  <strong>Adaptive Chromium Browser &amp; Shared WebApp/PWA Engine for Sailfish OS</strong><br/>
  Touch-First Mobile Shell &bull; Unprivileged Chromium Ozone-Wayland Runtime &bull; Shared WebApp Launcher &bull; E2EE Google Drive Sync &bull; GitHub Auto-Update
</p>

<p align="center">
  <img src="screenshots/tech-web-sailfish.png" alt="Tech-Web browsing YouTube on Sailfish OS" width="280" />
  &nbsp;&nbsp;&nbsp;
  <img src="screenshots/tech-web-keyboard.png" alt="Tech-Web bottom address dock and built-in touch keyboard" width="280" />
</p>

---

## Overview

Built exclusively for Sailfish OS, **Tech-Web** (`harbour-tech-web`) is a modern web browser powered by an adaptive Chromium engine designed to handle today's demanding web standards without compromise. Beyond everyday browsing, it serves as a shared rendering engine for isolated Progressive Web Apps such as YouTube Music, letting them launch directly from the Sailfish app grid with their own icons and sessions. At startup, Tech-Web automatically inspects the device's screen geometry, available memory, and GPU driver capabilities, stepping smoothly between hardware-accelerated rendering, safe GLES, and software fallback to stay responsive across different hardware. Security and privacy sit at the core of the experience, combining process isolation with an end-to-end encrypted local password vault and bookmark store. With a lightweight Chrome companion extension, users can seamlessly keep their bookmarks and passwords synchronized across devices through their own encrypted Google Drive app folder. Finally, built-in GitHub Releases integration ensures Tech-Web stays up to date automatically whenever a new version tag is published.

## Key Features

- **Modern Sandboxed Chromium Ozone-Wayland Engine without Waydroid or Flatpak:** Runs an up-to-date Debian `aarch64` Chromium runtime inside an unprivileged `pivot_root` user-namespace container (`unshare`) with Chromium's real multi-process Linux sandbox enabled (no `--no-sandbox`, no `--test-type`, and no `--remote-debugging-port`), bridging cleanly to Sailfish OS Lipstick via a lightweight Qt 5.15 `XdgShell` compositor, native PulseAudio, and D-Bus session bus (MPRIS2 media controls).
- **Touch-First, One-Handed Mobile Interface:** Strips away desktop browser chrome in favor of a full-screen web viewport with a bottom-anchored thumb navigation bar (Back, Forward, live URL/search pill, keyboard toggle, tabs & quick-bookmarks drawer) and a one-handed Silica home hub.
- **Built-in Touch Keyboard with Long-Press Polish Diacritics & Auto-Popup:** Includes a fast, zero-dependency QML touch keyboard (`QWERTY`, symbols, and 280 ms long-press Polish diacritics `ą ć ę ł ń ó ś ź ż`) that automatically pops up when tapping web search boxes or forms (including YouTube / YouTube Music Shadow DOM inputs and masked password fields).
- **Shared WebApp / PWA Runtime:** Launch **YouTube Music**, YouTube, GitHub, Google Drive, or any custom web app in isolated per-app profiles with dedicated Wayland sockets, background audio playback, and one-tap **Sailfish App Grid** shortcuts—all sharing a single Chromium engine.
- **Adaptive Hardware, GPU & Screen Profiler:** Inspects the device's GPU (`Adreno` / `KGSL` / `DRM` / `Vulkan`), RAM tier, and display resolution to pick optimal DPI scaling, 2× Retina rendering with hardware GPU upscaling for smooth scrolling, multi-threaded rasterization, and automatic crash fallback.
- **End-to-End Encrypted Google Drive Sync + Chrome MV3 Companion:** Combines a local **AES-256-GCM + PBKDF2-SHA256** (250,000 iterations) encrypted password vault and bookmark store with a Manifest V3 Chrome extension in [`chrome-extension/`](chrome-extension/) syncing via your private Google Drive `appDataFolder`, plus Chrome CSV password import.
- **GitHub Releases Tag Auto-Updater:** Checks `ihusky02/Tech-Web` GitHub Releases for new version tags, verifies SHA-256 checksums, and atomically updates the QML, Python, and engine scripts without root.

## Installation on Sailfish OS

Install the Qt 5.15 Wayland compositor bridge from Sailfish OS Chum:
```bash
zypper install opt-qt5-qtwayland opt-qt5-qtdeclarative-tools
```

Then deploy Tech-Web from your computer over SSH (or locally with `devel-su ./install.sh`):
```bash
git clone https://github.com/ihusky02/Tech-Web.git
cd Tech-Web
chmod +x install.sh
./install.sh root@192.168.100.121
```

Open **Tech-Web** from the Sailfish OS App Grid and tap **Install Chromium engine**.

## Chrome Sync Companion Extension

1. Open `chrome://extensions` in desktop Google Chrome and enable **Developer mode**.
2. Click **Load unpacked** and select [`chrome-extension/`](chrome-extension/).
3. Configure your Google OAuth Client ID (with the `drive.appdata` scope) in both `chrome-extension/manifest.json` and **Tech-Web → Google Drive Sync**, unlock both with the same master password, and sync.

## License

Licensed under **GPL-3.0-or-later** — see [`LICENSE`](LICENSE).
