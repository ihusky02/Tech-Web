#!/usr/bin/env python3
"""Tests for Tech-Web interactive Bookmarks & Folders store."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))

import bookmarks_store as bs


class BookmarksFoldersTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self._orig_env = os.environ.get("TECHWEB_DATA_DIR")
        os.environ["TECHWEB_DATA_DIR"] = str(self.data_dir)

    def tearDown(self):
        if self._orig_env is None:
            os.environ.pop("TECHWEB_DATA_DIR", None)
        else:
            os.environ["TECHWEB_DATA_DIR"] = self._orig_env
        self._tmp.cleanup()

    def test_default_bookmarks_are_standalone_at_root(self):
        tree = bs.get_bookmarks_tree(self.data_dir)
        self.assertTrue(tree["ok"])
        self.assertFalse(tree["readOnly"])
        self.assertEqual(tree["folders"], [])
        self.assertGreaterEqual(len(tree["rootBookmarks"]), 3)

    def test_create_folders_and_add_grouped_and_standalone_pages(self):
        r1 = bs.create_folder("Wiadomości", self.data_dir)
        self.assertTrue(r1["ok"])
        self.assertEqual([f["name"] for f in r1["folders"]], ["Wiadomości"])
        self.assertEqual(r1["folders"][0]["count"], 0)

        # Case-insensitive duplicate does not create a second folder
        r1_dup = bs.create_folder("wiadomości", self.data_dir)
        self.assertTrue(r1_dup["ok"])
        self.assertTrue(r1_dup.get("alreadyExists"))
        self.assertEqual(len(r1_dup["folders"]), 1)

        # Add page inside folder
        r2 = bs.add_bookmark("Onet", "onet.pl", folder="Wiadomości", base_dir=self.data_dir)
        self.assertTrue(r2["ok"])
        self.assertEqual(r2["folders"][0]["count"], 1)
        self.assertEqual(r2["folderBookmarks"]["Wiadomości"][0]["url"], "https://onet.pl")

        # Add standalone website (no folder)
        r3 = bs.add_bookmark("Wikipedia", "https://pl.wikipedia.org", folder="", base_dir=self.data_dir)
        self.assertTrue(r3["ok"])
        self.assertTrue(any(b["url"] == "https://pl.wikipedia.org" for b in r3["rootBookmarks"]))

        # Move standalone page into folder
        wiki_id = next(b["id"] for b in r3["rootBookmarks"] if b["url"] == "https://pl.wikipedia.org")
        r4 = bs.move_bookmark(wiki_id, folder="Wiadomości", base_dir=self.data_dir)
        self.assertTrue(r4["ok"])
        self.assertEqual(r4["folders"][0]["count"], 2)
        self.assertFalse(any(b["id"] == wiki_id for b in r4["rootBookmarks"]))

        # Deleting folder moves its pages safely back to root
        r5 = bs.delete_folder("Wiadomości", self.data_dir)
        self.assertTrue(r5["ok"])
        self.assertEqual(r5["folders"], [])
        self.assertTrue(any(b["url"] == "https://onet.pl" for b in r5["rootBookmarks"]))
        self.assertTrue(any(b["url"] == "https://pl.wikipedia.org" for b in r5["rootBookmarks"]))

        # Deleting bookmark hides it cleanly
        r6 = bs.delete_bookmark(wiki_id, self.data_dir)
        self.assertTrue(r6["ok"])
        self.assertFalse(any(b["id"] == wiki_id for b in r6["rootBookmarks"]))

    def test_child_bookmarks_tree_is_read_only(self):
        tree = bs.get_bookmarks_tree(
            self.data_dir,
            child_bookmarks=[{"id": "c1", "title": "Wikipedia", "url": "https://pl.m.wikipedia.org"}],
        )
        self.assertTrue(tree["ok"])
        self.assertTrue(tree["readOnly"])
        self.assertEqual(len(tree["rootBookmarks"]), 1)
        self.assertEqual(tree["folders"], [])

    def test_compositor_replaces_quick_bookmarks_with_interactive_bookmarks(self):
        comp_txt = (ROOT / "engine" / "techweb-compositor.qml").read_text(encoding="utf-8")
        content_js = (ROOT / "engine" / "techweb-control-ext" / "content.js").read_text(encoding="utf-8")
        bg_js = (ROOT / "engine" / "techweb-control-ext" / "background.js").read_text(encoding="utf-8")
        self.assertNotIn("SZYBKIE ZAKŁADKI", comp_txt)
        self.assertIn("openBookmarksManager()", comp_txt)
        self.assertIn("/bookmarks/folder/create", comp_txt)
        self.assertIn("/bookmarks/move", comp_txt)
        self.assertIn("id: bmActionsRow", comp_txt)
        self.assertIn("anchors.right: parent.right", comp_txt)
        self.assertIn("openPageActionMenu(", comp_txt)
        self.assertIn("openBookmarkDestinationPicker(", comp_txt)
        self.assertIn("savePendingBookmarkToFolder(", comp_txt)
        self.assertIn("longpress_action", content_js)
        self.assertIn("/ext/longpress", bg_js)


if __name__ == "__main__":
    unittest.main()
