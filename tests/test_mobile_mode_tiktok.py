#!/usr/bin/env python3
"""Tests for Tech-Web True Mobile Mode (Client Hints + 385px CSS zoom) and TikTok browser-login fixes."""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class MobileModeAndTikTokTests(unittest.TestCase):
    def test_mobile_mode_client_hints_zoom_and_clean_ua(self):
        launch_sh = (ROOT / "engine" / "techweb-launch.sh").read_text(encoding="utf-8")
        bg_js = (ROOT / "engine" / "techweb-control-ext" / "background.js").read_text(encoding="utf-8")
        sensors_js = (ROOT / "engine" / "techweb-control-ext" / "page-sensors.js").read_text(encoding="utf-8")
        comp_qml = (ROOT / "engine" / "techweb-compositor.qml").read_text(encoding="utf-8")
        bridge_py = (ROOT / "engine" / "techweb-control-bridge.py").read_text(encoding="utf-8")

        # Clean standard Android 14 Chrome Mobile UA (no non-standard SailfishOS/TechWeb tokens)
        self.assertIn("Linux; Android 14; Pixel 8", launch_sh)
        self.assertNotIn("TechWeb/0.1", launch_sh)
        self.assertIn("TECHWEB_VIEWPORT_MODE", launch_sh)
        self.assertIn("default_zoom_level", launch_sh)

        # MV3 DNR Client Hints + per-tab 1.30x (~385 CSS px) mobile zoom
        self.assertIn("Sec-CH-UA-Mobile", bg_js)
        self.assertIn("Sec-CH-UA-Platform", bg_js)
        self.assertIn("MOBILE_ZOOM = 1.30", bg_js)
        self.assertIn("chrome.tabs.setZoom", bg_js)

        # MAIN-world navigator.userAgentData mobile spoof
        self.assertIn("userAgentData", sensors_js)
        self.assertIn("maxTouchPoints", sensors_js)

        # Live toggle wired in compositor & bridge
        self.assertIn("setViewportMode(", comp_qml)
        self.assertIn('"/viewport-mode"', bridge_py)

    def test_tiktok_in_browser_login_and_responsive_modal_fix(self):
        manifest = json.loads((ROOT / "engine" / "techweb-control-ext" / "manifest.json").read_text(encoding="utf-8"))
        css_paths = [
            css
            for cs in manifest.get("content_scripts", [])
            for css in cs.get("css", [])
        ]
        self.assertIn("tiktok-fix.css", css_paths)

        tiktok_css = (ROOT / "engine" / "techweb-control-ext" / "tiktok-fix.css").read_text(encoding="utf-8")
        self.assertIn("max-width: 100vw !important", tiktok_css)
        self.assertIn("DivLoginContainer", tiktok_css)

        bg_js = (ROOT / "engine" / "techweb-control-ext" / "background.js").read_text(encoding="utf-8")
        content_js = (ROOT / "engine" / "techweb-control-ext" / "content.js").read_text(encoding="utf-8")
        rules = json.loads((ROOT / "engine" / "techweb-control-ext" / "rules_adblock.json").read_text(encoding="utf-8"))
        launch_sh = (ROOT / "engine" / "techweb-launch.sh").read_text(encoding="utf-8")
        self.assertIn("resolveTikTokAppTrapUrl", bg_js)
        self.assertIn("https://www.tiktok.com/search?q=", bg_js)
        self.assertIn("https://www.tiktok.com/login/phone-or-email/email", bg_js)
        self.assertIn("https://www.tiktok.com/login/phone-or-email/email", content_js)
        self.assertIn("ensureMobileViewportMeta", content_js)
        self.assertTrue(any(r.get("condition", {}).get("urlFilter") == "||snssdk1233.onelink.me^" for r in rules))
        self.assertIn("excluded_schemes", launch_sh)
        self.assertIn("DNR_TIKTOK_RULE_ID", bg_js)
        self.assertIn('requestDomains: ["tiktok.com"]', bg_js)


if __name__ == "__main__":
    unittest.main()
