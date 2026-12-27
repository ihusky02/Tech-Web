#!/usr/bin/env python3
"""techweb_settings_helper.py - Drop-in TechApps Settings plugin helper for Tech-Web."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict

TW_DATA = Path.home() / ".local" / "share" / "harbour-tech-web"
TW_SETTINGS = TW_DATA / "settings.json"
TW_GPU = TW_DATA / "gpu_profile.json"
TW_CHANNEL = TW_DATA / "update_channel"
TW_CRASH = TW_DATA / "gpu_crash_count"
TW_WIDEVINE_SO = TW_DATA / "engine" / "widevine" / "_platform_specific" / "linux_arm64" / "libwidevinecdm.so"
TW_CHROMIUM = TW_DATA / "engine" / "rootfs" / "usr" / "bin" / "chromium"
TW_SYS = Path("/usr/share/harbour-tech-web")

TW_PERM_DEFAULTS: Dict[str, int] = {
    "geolocation": 3,
    "media_stream_camera": 3,
    "media_stream_mic": 3,
    "sensors": 2,
    "notifications": 2,
    "clipboard": 3,
}


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.is_file():
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _read_ver() -> str:
    for p in (TW_DATA / "runtime" / "VERSION", TW_SYS / "VERSION"):
        try:
            if p.is_file():
                v = p.read_text(encoding="utf-8").strip()
                if v:
                    return v
        except Exception:
            pass
    return "0.2.7"


def _read_channel() -> str:
    try:
        if TW_CHANNEL.is_file():
            v = TW_CHANNEL.read_text(encoding="utf-8").strip().lower()
            if v in ("stable", "alpha"):
                return v
    except Exception:
        pass
    return "stable"


def _write_channel(channel: str) -> str:
    ch = "alpha" if str(channel).strip().lower() == "alpha" else "stable"
    TW_CHANNEL.parent.mkdir(parents=True, exist_ok=True)
    TW_CHANNEL.write_text(ch + "\n", encoding="utf-8")
    return ch


def get_settings() -> Dict[str, Any]:
    settings = _read_json(TW_SETTINGS, {})
    if not isinstance(settings, dict):
        settings = {}
    gpu_prof = _read_json(TW_GPU, {})
    if not isinstance(gpu_prof, dict):
        gpu_prof = {}
    saved_perms = settings.get("sitePermissions") if isinstance(settings.get("sitePermissions"), dict) else {}
    perms: Dict[str, int] = {}
    for k, dv in TW_PERM_DEFAULTS.items():
        try:
            v = int(saved_perms.get(k, dv))
        except Exception:
            v = dv
        perms[k] = v if v in (1, 2, 3) else dv

    return {
        "version": _read_ver(),
        "engineInstalled": TW_CHROMIUM.is_file() and os.access(str(TW_CHROMIUM), os.X_OK),
        "gpuModel": str(gpu_prof.get("gpuModel") or "Unknown"),
        "gpuMode": str(settings.get("gpuMode") or gpu_prof.get("preferredMode") or "auto"),
        "effectiveMode": str(gpu_prof.get("effectiveMode") or "software"),
        "recommendedMode": str(gpu_prof.get("recommendedMode") or "software"),
        "scaleOverride": float(settings.get("scaleOverride") or 0.0),
        "scaleFactor": float(gpu_prof.get("scaleFactor") or 3.0),
        "defaultUa": str(settings.get("defaultUa") or gpu_prof.get("defaultUa") or "mobile"),
        "drmInstalled": TW_WIDEVINE_SO.is_file(),
        "drmEnabled": bool(settings.get("drmEnabled", False)) and TW_WIDEVINE_SO.is_file(),
        "sitePermissions": perms,
        "updateChannel": _read_channel(),
        "crashFallbackCount": int(gpu_prof.get("crashFallbackCount") or 0),
    }


def save_settings(patch: Dict[str, Any]) -> Dict[str, Any]:
    settings = _read_json(TW_SETTINGS, {})
    if not isinstance(settings, dict):
        settings = {}
    gpu_prof = _read_json(TW_GPU, {})
    if not isinstance(gpu_prof, dict):
        gpu_prof = {}

    if isinstance(patch, dict):
        if "gpuMode" in patch and patch["gpuMode"] in ("auto", "accelerated", "safe_gles", "software"):
            mode = str(patch["gpuMode"])
            settings["gpuMode"] = mode
            gpu_prof["preferredMode"] = mode
            gpu_prof["effectiveMode"] = str(gpu_prof.get("recommendedMode") or "software") if mode == "auto" else mode
            if TW_CRASH.is_file():
                try:
                    TW_CRASH.unlink()
                except OSError:
                    pass
            gpu_prof["crashFallbackCount"] = 0

        if "scaleOverride" in patch:
            try:
                sc = float(patch["scaleOverride"])
            except Exception:
                sc = 0.0
            if 1.0 <= sc <= 3.5:
                settings["scaleOverride"] = round(sc, 2)
                gpu_prof["scaleFactor"] = round(sc, 2)
            else:
                settings.pop("scaleOverride", None)
                gpu_prof["scaleFactor"] = float(gpu_prof.get("autoScaleFactor") or 3.0)

        if "defaultUa" in patch and patch["defaultUa"] in ("mobile", "desktop"):
            settings["defaultUa"] = str(patch["defaultUa"])
            gpu_prof["defaultUa"] = str(patch["defaultUa"])

        if "drmEnabled" in patch:
            settings["drmEnabled"] = bool(patch["drmEnabled"]) and TW_WIDEVINE_SO.is_file()

        if "sitePermissions" in patch and isinstance(patch["sitePermissions"], dict):
            cur_p = settings.get("sitePermissions") if isinstance(settings.get("sitePermissions"), dict) else dict(TW_PERM_DEFAULTS)
            for k, dv in TW_PERM_DEFAULTS.items():
                if k in patch["sitePermissions"]:
                    try:
                        v = int(patch["sitePermissions"][k])
                    except Exception:
                        v = dv
                    if v in (1, 2, 3):
                        cur_p[k] = v
            settings["sitePermissions"] = cur_p

        if "updateChannel" in patch:
            _write_channel(str(patch["updateChannel"]))

    _write_json(TW_SETTINGS, settings)
    if gpu_prof:
        _write_json(TW_GPU, gpu_prof)
    return get_settings()


def get_summary() -> Dict[str, str]:
    tw = get_settings()
    gpu_lbl = tw.get("effectiveMode") or tw.get("gpuMode") or "auto"
    drm_lbl = "DRM" if tw.get("drmEnabled") else "No DRM"
    return {
        "version": tw["version"],
        "summary": f"GPU: {gpu_lbl} • {tw.get('scaleFactor', 3.0)}x • {drm_lbl}",
    }
