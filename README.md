<p align="center">
  <img src="icons/harbour-tech-web-512.png" alt="Tech-Web Icon" width="128" />
</p>

<h1 align="center">Tech-Web</h1>

<p align="center">
  <strong>Adaptive Chromium Browser &amp; Shared WebApp/PWA Engine for Sailfish OS</strong><br/>
  Isolated Chromium Ozone-Wayland Runtime &bull; GPU &amp; Screen Auto-Profiler &bull; WebApp Launcher (YouTube Music) &bull; E2EE Google Drive Sync &bull; GitHub Auto-Update
</p>

---

## Overview

Built exclusively for Sailfish OS, **Tech-Web** (`harbour-tech-web`) is a modern web browser powered by an adaptive Chromium engine designed to handle today's demanding web standards without compromise. Beyond everyday browsing, it serves as a shared rendering engine for isolated Progressive Web Apps such as YouTube Music, letting them launch directly from the Sailfish app grid with their own icons and sessions. At startup, Tech-Web automatically inspects the device's screen geometry, available memory, and GPU driver capabilities, stepping smoothly between hardware-accelerated rendering, safe GLES, and software fallback to stay responsive across different hardware. Security and privacy sit at the core of the experience, combining process isolation with an end-to-end encrypted local password vault and bookmark store. With a lightweight Chrome companion extension, users can seamlessly keep their bookmarks and passwords synchronized across devices through their own encrypted Google Drive app folder. Finally, built-in GitHub Releases integration ensures Tech-Web stays up to date automatically whenever a new version tag is published.

### Key Features
- **Modern Chromium Ozone-Wayland engine on Sailfish OS:** Runs an up-to-date Chromium (`aarch64`) inside a lightweight unprivileged user-namespace runtime (`unshare -U -r -m`) stored under `~/.local/share/harbour-tech-web/engine/`, bridging cleanly to Sailfish OS Wayland (`opt-qt5-qtwayland` XdgShell compositor) and PulseAudio.
- **Shared WebApp / PWA Runtime:** Launch **YouTube Music** and any custom web app in frameless `--app=` windows with isolated profiles, background audio enabled, and one-tap **Sailfish App Grid** shortcuts—all sharing one single Chromium engine.
- **Adaptive Hardware, GPU & Screen Profiler:** Automatically inspects your Sailfish OS device's GPU (`Adreno` / `KGSL` / `DRM` / `Vulkan`), RAM tier, and display resolution/pixelRatio to choose optimal rendering flags (`Full GPU EGL`, `Safe GLES`, or `SwiftShader` software fallback) with automatic crash-recovery step-down if a mobile GPU driver fails.
- **End-to-End Encrypted Google Drive Sync + Chrome Companion Extension:** Because Google closed Chrome Sync API to third-party browsers, Tech-Web pairs a native **AES-256-GCM + PBKDF2-SHA256** encrypted vault (`techweb-sync-v1.enc` stored in your private Google Drive `appDataFolder`) with a lightweight Manifest V3 Chrome extension in [`chrome-extension/`](chrome-extension/) for two-way bookmark sync and Chrome CSV password import.
- **GitHub Releases Tag Auto-Updater:** Checks `ihusky02/Tech-Web` GitHub Releases for new tags, verifies SHA-256 checksums, and atomically updates the QML/Python/engine runtime without root.

## Installation on Sailfish OS

```bash
git clone https://github.com/ihusky02/Tech-Web.git
cd Tech-Web
chmod +x install.sh
./install.sh root@192.168.100.121
```

For full Wayland `xdg-shell` embedding on Sailfish OS Lipstick, install `opt-qt5-qtwayland` and `opt-qt5-qtdeclarative-tools` from Sailfish OS Chum:
```bash
zypper install opt-qt5-qtwayland opt-qt5-qtdeclarative-tools
```
Then open **Tech-Web** on your phone and tap **Install Chromium engine**.

## Chrome Sync Companion Extension
1. Open `chrome://extensions` in desktop Google Chrome and enable **Developer mode**.
2. Click **Load unpacked** and select [`chrome-extension/`](chrome-extension/).
3. Configure your Google OAuth Client ID (with `drive.appdata` scope) in both `chrome-extension/manifest.json` and **Tech-Web → Google Drive Sync**, unlock both with the same master password, and sync!

## License
Licensed under **GPL-3.0-or-later** — see [`LICENSE`](LICENSE).
