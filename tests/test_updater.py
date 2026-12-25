#!/usr/bin/env python3
"""Unit tests for Tech-Web updater channel auto-detection, start-page handoff, and engine log tail."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "python"))
import techweb_backend as tw  # noqa: E402


class TestTechWebUpdater(unittest.TestCase):
    def test_auto_detects_alpha_channel_from_version(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            orig_ch = tw.UPDATE_CHANNEL_FILE
            orig_rt = tw.RUNTIME_DIR
            tw.UPDATE_CHANNEL_FILE = Path(td) / "update_channel"
            tw.RUNTIME_DIR = Path(td) / "runtime"
            tw.RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
            (tw.RUNTIME_DIR / "VERSION").write_text("0.2.5-alpha.4\n", encoding="utf-8")
            try:
                info = tw.get_update_channel()
                self.assertEqual(info["channel"], "alpha")
                self.assertEqual(info["repo"], "ihusky02/Tech-Web-alpha")

                # Explicit stable override wins
                tw.UPDATE_CHANNEL_FILE.write_text("stable\n", encoding="utf-8")
                info2 = tw.get_update_channel()
                self.assertEqual(info2["channel"], "stable")
                self.assertEqual(info2["repo"], "ihusky02/Tech-Web")
            finally:
                tw.UPDATE_CHANNEL_FILE = orig_ch
                tw.RUNTIME_DIR = orig_rt

    def test_consume_start_page_is_single_use(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            orig_dir = tw.USER_DATA_DIR
            tw.USER_DATA_DIR = Path(td)
            try:
                flag = Path(td) / ".start_page"
                flag.write_text("updates\n", encoding="utf-8")
                self.assertEqual(tw.consume_start_page(), "updates")
                self.assertFalse(flag.exists())
                self.assertEqual(tw.consume_start_page(), "")
            finally:
                tw.USER_DATA_DIR = orig_dir

    def test_semver_alpha_ordering(self) -> None:
        self.assertGreater(tw._parse_ver("v0.2.5-alpha.4"), tw._parse_ver("0.2.5-alpha.3"))
        self.assertGreater(tw._parse_ver("v0.2.5"), tw._parse_ver("0.2.5-alpha.4"))

    def test_bidirectional_channel_switch_evaluation(self) -> None:
        # Alpha -> Stable upgrade
        has_upd, ch_sw = tw._evaluate_update("0.2.5-alpha.5", "v0.2.5", "stable")
        self.assertTrue(has_upd)
        self.assertTrue(ch_sw)

        # Stable -> Alpha switch even when alpha semver is lower than stable
        has_upd2, ch_sw2 = tw._evaluate_update("0.2.6", "v0.2.5-alpha.5", "alpha")
        self.assertTrue(has_upd2)
        self.assertTrue(ch_sw2)

        # Same channel, already up to date
        has_upd3, ch_sw3 = tw._evaluate_update("0.2.6", "v0.2.6", "stable")
        self.assertFalse(has_upd3)
        self.assertFalse(ch_sw3)

    def test_set_update_channel_persists_and_clears_cache(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            orig_dir = tw.USER_DATA_DIR
            orig_ch = tw.UPDATE_CHANNEL_FILE
            orig_meta = tw.UPDATE_META_FILE
            tw.USER_DATA_DIR = Path(td)
            tw.UPDATE_CHANNEL_FILE = Path(td) / "update_channel"
            tw.UPDATE_META_FILE = Path(td) / "update_check.json"
            tw.UPDATE_META_FILE.write_text('{"lastCheck": 9999999999}', encoding="utf-8")
            try:
                res_s = tw.set_update_channel("stable")
                self.assertEqual(res_s["channel"], "stable")
                self.assertEqual(res_s["repo"], "ihusky02/Tech-Web")
                self.assertFalse(tw.UPDATE_META_FILE.exists())

                res_a = tw.set_update_channel("alpha")
                self.assertEqual(res_a["channel"], "alpha")
                self.assertEqual(res_a["repo"], "ihusky02/Tech-Web-alpha")
            finally:
                tw.USER_DATA_DIR = orig_dir
                tw.UPDATE_CHANNEL_FILE = orig_ch
                tw.UPDATE_META_FILE = orig_meta


if __name__ == "__main__":
    unittest.main()
