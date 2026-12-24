#!/usr/bin/env python3
"""Unit tests for Tech-Web -> Tech-Calendar bridge parsing & handoff."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

BRIDGE_PATH = Path(__file__).resolve().parent.parent / "engine" / "techweb-control-bridge.py"
spec = importlib.util.spec_from_file_location("techweb_bridge", str(BRIDGE_PATH))
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


class TestTechWebCalendarBridge(unittest.TestCase):
    def test_google_calendar_template_url(self) -> None:
        url = (
            "https://calendar.google.com/calendar/render?action=TEMPLATE"
            "&text=Konferencja+Sailfish+OS"
            "&dates=20261229T090000Z/20261229T170000Z"
            "&location=Helsinki"
            "&details=Agenda+spotkania"
        )
        draft = bridge.parse_google_calendar_url(url, fallback_url="https://sailfishos.org/conf", source_label="sailfishos.org")
        self.assertEqual(draft["v"], 1)
        self.assertEqual(draft["action"], "calendar.draft_event")
        self.assertEqual(draft["sourceApp"], "tech-web")
        self.assertEqual(draft["title"], "Konferencja Sailfish OS")
        self.assertEqual(draft["startIso"], "2026-12-29T09:00:00Z")
        self.assertEqual(draft["endIso"], "2026-12-29T17:00:00Z")
        self.assertEqual(draft["location"], "Helsinki")
        self.assertEqual(draft["sourceRef"]["url"], "https://sailfishos.org/conf")

    def test_jsonld_detected_event(self) -> None:
        raw = {
            "pageUrl": "https://tickets.example.pl/koncert",
            "event": {
                "kind": "jsonld",
                "title": "Koncert Zimowy",
                "startIso": "2026-12-30T20:00:00+01:00",
                "endIso": "2026-12-30T22:30:00+01:00",
                "location": "Filharmonia — ul. Złota 5",
                "description": "Koncert symfoniczny",
                "url": "https://tickets.example.pl/koncert",
                "sourceLabel": "tickets.example.pl",
            },
        }
        draft = bridge.build_web_calendar_draft(raw)
        self.assertEqual(draft["title"], "Koncert Zimowy")
        self.assertEqual(draft["sourceLabel"], "tickets.example.pl")
        self.assertEqual(draft["startIso"], "2026-12-30T20:00:00+01:00")
        self.assertEqual(draft["location"], "Filharmonia — ul. Złota 5")

    def test_webpage_and_selection_fallback(self) -> None:
        raw = {
            "title": "Artykuł o wydarzeniu",
            "url": "https://example.org/news",
            "host": "example.org",
            "selection": "Start 29 grudnia o 18:00 w sali A",
        }
        draft = bridge.build_web_calendar_draft(raw)
        self.assertEqual(draft["sourceApp"], "tech-web")
        self.assertEqual(draft["title"], "Artykuł o wydarzeniu")
        self.assertIn("Start 29 grudnia", draft["description"])
        self.assertIn("https://example.org/news", draft["description"])

    def test_inbox_write_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            orig_dir = bridge.CALENDAR_INBOX_DIR
            orig_file = bridge.CALENDAR_INBOX_FILE
            bridge.CALENDAR_INBOX_DIR = Path(td)
            bridge.CALENDAR_INBOX_FILE = Path(td) / "calendar_draft.json"
            try:
                ok, err = bridge._write_calendar_inbox({
                    "v": 1,
                    "action": "calendar.draft_event",
                    "sourceApp": "tech-web",
                    "title": "Test Event",
                })
                self.assertTrue(ok, err)
                data = json.loads(bridge.CALENDAR_INBOX_FILE.read_text(encoding="utf-8"))
                self.assertEqual(data["title"], "Test Event")
                self.assertIn("ts", data)
            finally:
                bridge.CALENDAR_INBOX_DIR = orig_dir
                bridge.CALENDAR_INBOX_FILE = orig_file


if __name__ == "__main__":
    unittest.main()
