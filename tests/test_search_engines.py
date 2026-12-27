#!/usr/bin/env python3
"""Tests for Tech-Web first-run & settings search engine selection (Google listed first)."""

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "techapps-settings" / "plugin"))

import parental_core as pc
import search_engines as se
import techweb_backend as tb
import techweb_settings_helper as tsh


def _load_bridge_module():
    path = ROOT / "engine" / "techweb-control-bridge.py"
    spec = importlib.util.spec_from_file_location("techweb_control_bridge_test", str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class SearchEngineTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self._orig_env = os.environ.get("TECHWEB_DATA_DIR")
        os.environ["TECHWEB_DATA_DIR"] = str(self.data_dir)
        self._orig_iter = pc.PBKDF2_ITERATIONS
        pc.PBKDF2_ITERATIONS = 100_000

    def tearDown(self):
        pc.PBKDF2_ITERATIONS = self._orig_iter
        if self._orig_env is None:
            os.environ.pop("TECHWEB_DATA_DIR", None)
        else:
            os.environ["TECHWEB_DATA_DIR"] = self._orig_env
        self._tmp.cleanup()

    def test_google_is_first_and_default(self):
        engines = se.list_search_engines("pl")
        self.assertGreaterEqual(len(engines), 5)
        self.assertEqual(engines[0]["id"], "google")
        self.assertEqual(engines[0]["name"], "Google")
        self.assertEqual(se.DEFAULT_SEARCH_ENGINE_ID, "google")

        st = se.get_configured_search_engine(self.data_dir, lang="pl")
        self.assertTrue(st["ok"])
        self.assertEqual(st["engineId"], "google")
        self.assertEqual(st["homeUrl"], "https://www.google.com")
        self.assertFalse(st["configured"])

    def test_normalize_url_and_search_queries_across_engines(self):
        # Default (Google)
        self.assertEqual(se.normalize_url("", base_dir=self.data_dir), "https://www.google.com")
        self.assertEqual(se.normalize_url("sailfish os", base_dir=self.data_dir), "https://www.google.com/search?q=sailfish+os")
        self.assertEqual(se.normalize_url("example.com", base_dir=self.data_dir), "https://example.com")
        self.assertEqual(se.normalize_url("http://localhost:8080", base_dir=self.data_dir), "http://localhost:8080")

        # Switch to DuckDuckGo
        res = se.set_configured_search_engine("duckduckgo", base_dir=self.data_dir)
        self.assertTrue(res["ok"])
        self.assertTrue(res["configured"])
        self.assertEqual(se.normalize_url("", base_dir=self.data_dir), "https://duckduckgo.com")
        self.assertEqual(se.normalize_url("sailfish os", base_dir=self.data_dir), "https://duckduckgo.com/?q=sailfish+os")

        # Switch to Startpage & Brave & Ecosia & Qwant & Bing
        expected_queries = {
            "startpage": "https://www.startpage.com/do/search?query=tech+web",
            "brave": "https://search.brave.com/search?q=tech+web",
            "ecosia": "https://www.ecosia.org/search?q=tech+web",
            "qwant": "https://www.qwant.com/?q=tech+web",
            "bing": "https://www.bing.com/search?q=tech+web",
        }
        for eid, expected in expected_queries.items():
            r = se.set_configured_search_engine(eid, base_dir=self.data_dir)
            self.assertTrue(r["ok"], eid)
            self.assertEqual(se.normalize_url("tech web", base_dir=self.data_dir), expected)

        # Invalid engine ID rejected
        bad = se.set_configured_search_engine("not-a-real-engine", base_dir=self.data_dir)
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["errorCode"], "invalid_search_engine")

    def test_first_run_setup_persists_chosen_search_engine_for_adult_and_child(self):
        res = tb.complete_initial_profile_setup("adult", "", "brave")
        self.assertTrue(res["ok"])
        self.assertEqual(res["searchEngine"], "brave")
        self.assertEqual(res["searchEngineHomeUrl"], "https://search.brave.com")

        st = tb.get_search_engine_status()
        self.assertEqual(st["engineId"], "brave")
        self.assertTrue(st["configured"])
        self.assertEqual(tb.normalize_url("hello world"), "https://search.brave.com/search?q=hello+world")

    def test_first_run_child_persists_search_engine_and_locks_subsequent_edits(self):
        res = tb.complete_initial_profile_setup("child", "123456", "ecosia")
        self.assertTrue(res["ok"])
        self.assertTrue(res["isChild"])
        self.assertEqual(res["searchEngine"], "ecosia")

        # Direct in-app backend edit is blocked while in Child mode
        blocked_backend = tb.set_search_engine("bing")
        self.assertFalse(blocked_backend["ok"])
        self.assertEqual(blocked_backend["errorCode"], "guardian_pin_required")

        # TechApps settings helper blocks without PIN and allows with valid Guardian PIN
        blocked_tsh = tsh.save_settings({"searchEngine": "bing"}, pin="")
        self.assertFalse(blocked_tsh["ok"])
        self.assertEqual(blocked_tsh["searchEngine"], "ecosia")

        allowed_tsh = tsh.save_settings({"searchEngine": "google"}, pin="123456")
        self.assertTrue(allowed_tsh["ok"])
        self.assertEqual(allowed_tsh["searchEngine"], "google")
        self.assertTrue(allowed_tsh["searchEngineConfigured"])

    def test_control_bridge_dynamically_uses_updated_search_engine(self):
        bridge = _load_bridge_module()
        # Starts with default Google
        self.assertEqual(bridge._normalize_url("weather"), "https://www.google.com/search?q=weather")
        self.assertEqual(bridge._normalize_url(""), "https://www.google.com")

        # User changes search engine in Settings while browser is running
        tsh.save_settings({"searchEngine": "qwant"})
        self.assertEqual(bridge._normalize_url("weather"), "https://www.qwant.com/?q=weather")
        self.assertEqual(bridge._normalize_url(""), "https://www.qwant.com")

    def test_qml_and_shell_scripts_list_google_first_and_wire_search_engine(self):
        first_run_qml = (ROOT / "qml" / "pages" / "FirstRunProfilePage.qml").read_text(encoding="utf-8")
        search_page_qml = (ROOT / "qml" / "pages" / "SearchEnginePage.qml").read_text(encoding="utf-8")
        techapps_qml = (ROOT / "techapps-settings" / "plugin" / "TechWebSettingsPage.qml").read_text(encoding="utf-8")
        entry_sh = (ROOT / "engine" / "techweb-entry.sh").read_text(encoding="utf-8")
        launch_sh = (ROOT / "engine" / "techweb-launch.sh").read_text(encoding="utf-8")

        # Google appears before DuckDuckGo in all UI option lists
        self.assertLess(first_run_qml.index('"google"'), first_run_qml.index('"duckduckgo"'))
        self.assertLess(search_page_qml.index('"google"'), search_page_qml.index('"duckduckgo"'))
        self.assertLess(techapps_qml.index('"google"'), techapps_qml.index('"duckduckgo"'))

        # Shell entry & launcher wire searchEngineConfigured and TECHWEB_HOME_URL
        self.assertIn("SEARCH_CONFIGURED", entry_sh)
        self.assertIn("SEARCH_HOME_URL", launch_sh)
        self.assertIn("TECHWEB_HOME_URL", launch_sh)


if __name__ == "__main__":
    unittest.main()
