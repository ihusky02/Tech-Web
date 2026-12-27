#!/usr/bin/env python3
"""Tests for Tech-Web native Sailfish OS Maliit keyboard bridge and URL input long-press."""

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_maliit_mod():
    path = ROOT / "engine" / "techweb-maliit-im.py"
    spec = importlib.util.spec_from_file_location("techweb_maliit_im_test", str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class MaliitNativeKeyboardTests(unittest.TestCase):
    def test_preedit_and_commit_diff_handles_polish_predictions_and_backspaces(self):
        m = _load_maliit_mod()

        # Incremental typing
        self.assertEqual(m.compute_preedit_diff("", "k"), (0, "k"))
        self.assertEqual(m.compute_preedit_diff("k", "ko"), (0, "o"))
        self.assertEqual(m.compute_preedit_diff("ko", "kot"), (0, "t"))

        # Backspace during preedit
        self.assertEqual(m.compute_preedit_diff("kot", "ko"), (1, ""))

        # Polish autocorrect / diacritic replacement: "zolc" -> "żółć "
        self.assertEqual(m.compute_commit_diff("zolc", "żółć "), (4, "żółć "))

        # Prefix-preserving prediction completion: "kot" -> "kotek "
        self.assertEqual(m.compute_commit_diff("kot", "kotek "), (0, "ek "))

        # Explicit replace_len over surrounding text
        self.assertEqual(m.compute_commit_diff("ab", "xyz", replace_len=2), (4, "xyz"))

    def test_compositor_uses_native_maliit_keyboard_and_url_input_longpress(self):
        comp_txt = (ROOT / "engine" / "techweb-compositor.qml").read_text(encoding="utf-8")
        bridge_txt = (ROOT / "engine" / "techweb-control-bridge.py").read_text(encoding="utf-8")
        content_txt = (ROOT / "engine" / "techweb-control-ext" / "content.js").read_text(encoding="utf-8")

        # Native Maliit IM wiring
        self.assertIn("syncNativeKeyboard()", comp_txt)
        self.assertIn("applyNativeImEvent(", comp_txt)
        self.assertIn("active: !compositor.nativeImAvailable", comp_txt)
        self.assertIn('"/im/show"', bridge_txt)
        self.assertIn('"/im/hide"', bridge_txt)
        self.assertIn("cmd.backspaces", content_txt)

        # Long-press inside URL typing bar (addressDock -> urlInputHoldArea)
        self.assertIn("id: urlInputHoldArea", comp_txt)
        self.assertIn("onPressAndHold:", comp_txt)


if __name__ == "__main__":
    unittest.main()
