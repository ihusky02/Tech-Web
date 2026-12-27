#!/usr/bin/env python3
"""Tests for Tech-Web Parental Control, Adult/Child profiles, 6-digit PIN, Audit Logs & TechApps integration."""

import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "techapps-settings" / "plugin"))

import parental_core as pc
import techweb_settings_helper as tsh


class ParentalControlTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self._orig_env = os.environ.get("TECHWEB_DATA_DIR")
        os.environ["TECHWEB_DATA_DIR"] = str(self.data_dir)
        # Keep PBKDF2 fast inside unit tests while staying >= PBKDF2_MIN_ITERATIONS
        self._orig_iter = pc.PBKDF2_ITERATIONS
        pc.PBKDF2_ITERATIONS = 100_000

    def tearDown(self):
        pc.PBKDF2_ITERATIONS = self._orig_iter
        if self._orig_env is None:
            os.environ.pop("TECHWEB_DATA_DIR", None)
        else:
            os.environ["TECHWEB_DATA_DIR"] = self._orig_env
        self._tmp.cleanup()

    def test_initial_state_requires_first_run_setup(self):
        st = pc.get_status(self.data_dir)
        self.assertTrue(st["ok"])
        self.assertFalse(st["setupCompleted"])
        self.assertEqual(st["activeProfile"], "adult")
        self.assertFalse(st["pinConfigured"])

    def test_first_run_adult_and_no_visit_logging_in_adult_mode(self):
        res = pc.complete_initial_setup("adult", "", base_dir=self.data_dir)
        self.assertTrue(res["ok"])
        self.assertTrue(res["setupCompleted"])
        self.assertFalse(res["isChild"])

        # Visits must NEVER be logged while in Adult profile
        v = pc.record_visit("https://example.com/private", title="Private", base_dir=self.data_dir)
        self.assertTrue(v["ok"])
        self.assertFalse(v["logged"])
        self.assertEqual(v.get("reason"), "adult_profile")

    def test_first_run_child_requires_6digit_pin_and_generates_recovery_code(self):
        bad = pc.complete_initial_setup("child", "1234", base_dir=self.data_dir)
        self.assertFalse(bad["ok"])

        bad2 = pc.complete_initial_setup("child", "abcdef", base_dir=self.data_dir)
        self.assertFalse(bad2["ok"])

        ok = pc.complete_initial_setup("child", "654321", base_dir=self.data_dir)
        self.assertTrue(ok["ok"])
        self.assertTrue(ok["isChild"])
        self.assertTrue(ok["pinConfigured"])
        self.assertEqual(ok["chromiumProfile"], "child")
        self.assertRegex(ok.get("recoveryCode", ""), r"^[A-Z0-9]{4}-[A-Z0-9]{4}$")

        # Raw PIN must NEVER appear in policy JSON
        raw_policy = (self.data_dir / "parental_policy.json").read_text(encoding="utf-8")
        self.assertNotIn("654321", raw_policy)

    def test_wrong_pin_attempts_logged_with_lockout_and_no_plaintext_pin(self):
        pc.complete_initial_setup("child", "135790", base_dir=self.data_dir)

        r1 = pc.verify_pin("000001", context="compositor_switch_to_adult", base_dir=self.data_dir)
        self.assertFalse(r1["ok"])
        self.assertEqual(r1["error"], "wrong_pin")
        self.assertEqual(r1["failedAttempts"], 1)
        self.assertEqual(r1["lockedRemainingSec"], 0)

        r2 = pc.verify_pin("000002", context="compositor_switch_to_adult", base_dir=self.data_dir)
        self.assertFalse(r2["ok"])
        self.assertEqual(r2["failedAttempts"], 2)

        # 3rd failed attempt triggers 30s lockout
        r3 = pc.verify_pin("000003", context="compositor_switch_to_adult", base_dir=self.data_dir)
        self.assertFalse(r3["ok"])
        self.assertEqual(r3["error"], "pin_locked")
        self.assertEqual(r3["failedAttempts"], 3)
        self.assertEqual(r3["lockedRemainingSec"], 30)

        # Even correct PIN is rejected while locked out
        r4 = pc.verify_pin("135790", context="compositor_switch_to_adult", base_dir=self.data_dir)
        self.assertFalse(r4["ok"])
        self.assertEqual(r4["error"], "pin_locked")
        self.assertGreater(r4["lockedRemainingSec"], 0)

        # Verify raw attempted PIN strings are NOT stored in SQLite
        conn = sqlite3.connect(str(self.data_dir / "parental_audit.db"))
        try:
            blob = json.dumps(conn.execute("SELECT event_type, context, details FROM security_events").fetchall())
            self.assertNotIn("000001", blob)
            self.assertNotIn("000002", blob)
            self.assertNotIn("000003", blob)
            self.assertNotIn("135790", blob)
        finally:
            conn.close()

    def test_child_visits_bypass_attempts_and_guardian_audit_report(self):
        setup = pc.complete_initial_setup("child", "246810", base_dir=self.data_dir)
        self.assertTrue(setup["ok"])

        v1 = pc.record_visit("https://pl.m.wikipedia.org/wiki/Kot", title="Kot – Wikipedia", base_dir=self.data_dir)
        self.assertTrue(v1["logged"])
        # Immediate duplicate within 10s should deduplicate
        v1_dup = pc.record_visit("https://pl.m.wikipedia.org/wiki/Kot", title="Kot – Wikipedia", base_dir=self.data_dir)
        self.assertFalse(v1_dup["logged"])
        self.assertTrue(v1_dup.get("dedup"))

        v2 = pc.record_visit("https://www.youtube.com/watch?v=abc", title="Video", base_dir=self.data_dir)
        self.assertTrue(v2["logged"])
        self.assertEqual(v2["domain"], "youtube.com")

        # Child attempts to open chrome://settings and tries wrong PIN twice
        self.assertTrue(pc.is_internal_bypass_url("chrome://settings"))
        self.assertTrue(pc.is_internal_bypass_url("chrome://extensions/"))
        pc.record_bypass_attempt("internal_page", details="chrome://settings", base_dir=self.data_dir)
        pc.record_visit("chrome://settings", title="Blocked internal page", status="blocked", reason="internal_url_blocked", base_dir=self.data_dir)
        pc.switch_profile("adult", pin="999999", context="compositor_switch_to_adult", terminate_old_session=False, base_dir=self.data_dir)

        st_before = pc.get_status(self.data_dir)
        self.assertGreaterEqual(st_before["unreadBypassCount"], 2)
        self.assertTrue(st_before["isChild"])

        # Guardian opens audit report with valid PIN
        report = pc.get_audit_report("246810", filter_type="all", base_dir=self.data_dir)
        self.assertTrue(report["ok"])
        self.assertFalse(report["integrity"]["tamperDetected"])
        self.assertEqual(report["summary"]["failedPinCount"], 1)
        self.assertEqual(report["summary"]["bypassCount"], 1)
        self.assertEqual(report["summary"]["totalVisits"], 3)
        self.assertEqual(report["summary"]["blockedVisits"], 1)

        # Profile switch Child -> Adult works with correct PIN
        sw = pc.switch_profile("adult", pin="246810", context="techapps_switch_profile", terminate_old_session=False, base_dir=self.data_dir)
        self.assertTrue(sw["ok"])
        self.assertFalse(sw["isChild"])

        # Adult -> Child works with 1 tap (no PIN entry needed once PIN is configured)
        sw_back = pc.switch_profile("child", pin="", context="techapps_switch_profile", terminate_old_session=False, base_dir=self.data_dir)
        self.assertTrue(sw_back["ok"])
        self.assertTrue(sw_back["isChild"])

    def test_recovery_code_resets_pin_even_after_lockout(self):
        setup = pc.complete_initial_setup("child", "112233", base_dir=self.data_dir)
        rec = setup["recoveryCode"]
        for _ in range(3):
            pc.verify_pin("000000", context="test_lock", base_dir=self.data_dir)
        self.assertGreater(pc.get_status(self.data_dir)["lockedRemainingSec"], 0)

        reset = pc.set_or_change_pin("778899", recovery_code=rec, base_dir=self.data_dir)
        self.assertTrue(reset["ok"])
        self.assertEqual(reset["lockedRemainingSec"], 0)
        self.assertTrue(pc.verify_pin("778899", context="after_reset", base_dir=self.data_dir)["ok"])

    def test_tamper_detection_catches_policy_and_sqlite_edits(self):
        pc.complete_initial_setup("child", "334455", base_dir=self.data_dir)
        pc.record_visit("https://example.org/", title="Example", base_dir=self.data_dir)
        self.assertFalse(pc.verify_audit_integrity(self.data_dir)["tamperDetected"])

        # Tamper with SQLite visit row directly
        conn = sqlite3.connect(str(self.data_dir / "parental_audit.db"))
        try:
            conn.execute("UPDATE visits SET domain = 'innocent.org'")
            conn.commit()
        finally:
            conn.close()
        integ = pc.verify_audit_integrity(self.data_dir)
        self.assertTrue(integ["tamperDetected"])
        self.assertTrue(integ["visitsTampered"])

        # Tamper with policy file directly (e.g. child tries flipping activeProfile to adult)
        pol_path = self.data_dir / "parental_policy.json"
        pol = json.loads(pol_path.read_text(encoding="utf-8"))
        pol["activeProfile"] = "adult"
        pol_path.write_text(json.dumps(pol), encoding="utf-8")
        integ2 = pc.verify_audit_integrity(self.data_dir)
        self.assertTrue(integ2["tamperDetected"])
        self.assertTrue(integ2["policyTampered"])

    def test_techapps_settings_helper_blocks_edits_in_child_mode_without_pin(self):
        pc.complete_initial_setup("child", "556677", base_dir=self.data_dir)

        blocked = tsh.save_settings({"defaultUa": "desktop"}, pin="")
        self.assertFalse(blocked["ok"])
        self.assertEqual(blocked["defaultUa"], "mobile")

        allowed = tsh.save_settings({"defaultUa": "desktop"}, pin="556677")
        self.assertTrue(allowed["ok"])
        self.assertEqual(allowed["defaultUa"], "desktop")

        orig_lang = os.environ.get("LC_ALL")
        try:
            os.environ["LC_ALL"] = "pl_PL.UTF-8"
            self.assertIn("Dziecko", tsh.get_summary()["summary"])
            os.environ["LC_ALL"] = "en_US.UTF-8"
            self.assertIn("Child", tsh.get_summary()["summary"])
            self.assertNotIn("Dziecko", tsh.get_summary()["summary"])
            os.environ["LC_ALL"] = "de_DE.UTF-8"
            self.assertIn("Kind", tsh.get_summary()["summary"])
            os.environ["LC_ALL"] = "fr_FR.UTF-8"
            self.assertIn("Enfant", tsh.get_summary()["summary"])
            os.environ["LC_ALL"] = "es_ES.UTF-8"
            self.assertIn("Niño", tsh.get_summary()["summary"])
        finally:
            if orig_lang is None:
                os.environ.pop("LC_ALL", None)
            else:
                os.environ["LC_ALL"] = orig_lang

    def test_child_bookmarks_and_error_codes_adapt_to_system_language(self):
        bms_en = pc.ensure_child_bookmarks(base_dir=self.data_dir / "en_prof", lang="en")
        self.assertTrue(any("en.m.wikipedia.org" in b["url"] for b in bms_en))

        bms_pl = pc.ensure_child_bookmarks(base_dir=self.data_dir / "pl_prof", lang="pl")
        self.assertTrue(any("pl.m.wikipedia.org" in b["url"] for b in bms_pl))

        bms_de = pc.ensure_child_bookmarks(base_dir=self.data_dir / "de_prof", lang="de")
        self.assertTrue(any("de.m.wikipedia.org" in b["url"] for b in bms_de))

        bad = pc.complete_initial_setup("child", "123", base_dir=self.data_dir)
        self.assertEqual(bad.get("errorCode"), "pin_6digits")

        pc.complete_initial_setup("child", "123456", base_dir=self.data_dir)
        bad_rec = pc.set_or_change_pin("654321", recovery_code="AAAA-BBBB", base_dir=self.data_dir)
        self.assertFalse(bad_rec["ok"])
        self.assertEqual(bad_rec.get("errorCode"), "wrong_recovery_code")

    def test_existing_adult_user_upgrade_preserves_profile_and_bookmarks(self):
        # Simulate pre-existing user data before parental control existed
        default_prof = self.data_dir / "profiles" / "default" / "Default"
        default_prof.mkdir(parents=True, exist_ok=True)
        sentinel_pref = default_prof / "Preferences"
        sentinel_pref.write_text('{"existing":true}', encoding="utf-8")
        bm_file = self.data_dir / "bookmarks.json"
        bm_file.write_text('[{"id":"bm_1","title":"My Site","url":"https://mysite.test"}]', encoding="utf-8")

        res = pc.complete_initial_setup("adult", "", base_dir=self.data_dir)
        self.assertTrue(res["ok"])
        self.assertEqual(res["chromiumProfile"], "default")
        self.assertEqual(sentinel_pref.read_text(encoding="utf-8"), '{"existing":true}')
        self.assertIn("mysite.test", bm_file.read_text(encoding="utf-8"))

    def test_launch_script_injects_system_ui_lang_into_compositor(self):
        launch_txt = (ROOT / "engine" / "techweb-launch.sh").read_text(encoding="utf-8")
        comp_txt = (ROOT / "engine" / "techweb-compositor.qml").read_text(encoding="utf-8")
        self.assertIn('RESOLVED_UI_LANG=', launch_txt)
        self.assertIn('property string uiLang: "en"', launch_txt)
        self.assertIn('property string uiLang: "en"', comp_txt)


if __name__ == "__main__":
    unittest.main()
