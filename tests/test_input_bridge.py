#!/usr/bin/env python3
"""Unit tests for Tech-Web atomic Enter/blur bridge handling and compositor touch scaling."""

import importlib.util
import io
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRIDGE_PATH = ROOT / "engine" / "techweb-control-bridge.py"
spec = importlib.util.spec_from_file_location("techweb_bridge_input", str(BRIDGE_PATH))
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


class TestTechWebInputBridge(unittest.TestCase):
    def test_key_enter_with_blur_after_is_atomic_and_clears_focus(self) -> None:
        ctrl = bridge.ControlState("https://www.google.com/", "Google")
        power = bridge.RendererPowerManager()
        ctrl.update_focus({"focused": True, "placeholder": "Szukaj", "isPassword": False})
        self.assertTrue(ctrl.get_focus()["focused"])

        handler_cls = bridge.make_handler(ctrl, power, None)
        h = handler_cls.__new__(handler_cls)
        payload = json.dumps({"key": "Enter", "blurAfter": True}).encode("utf-8")
        h.path = "/key"
        h.headers = {"Content-Length": str(len(payload))}
        h.rfile = io.BytesIO(payload)
        sent = {}
        h._send_json = lambda obj, code=200: sent.update({"obj": obj, "code": code})

        h.do_POST()
        self.assertEqual(sent["code"], 200)
        self.assertTrue(sent["obj"]["ok"])

        # Focus state must be cleared immediately so UI does not re-open keyboard,
        # while only a single atomic key command (no racing separate blur) is queued.
        self.assertFalse(ctrl.get_focus()["focused"])
        cmds = ctrl.poll_commands(timeout=0.5)
        self.assertEqual(cmds, [{"action": "key", "key": "Enter", "blurAfter": True}])

    def test_compositor_uses_surface_size_transform_and_atomic_submit(self) -> None:
        qml = (ROOT / "engine" / "techweb-compositor.qml").read_text(encoding="utf-8")
        self.assertIn("readonly property real surfW:", qml)
        self.assertIn("readonly property real surfH:", qml)
        self.assertIn("xScale: hostWin.width / Math.max(1, surfaceContainer.width)", qml)
        self.assertIn("yScale: hostWin.viewportHeight / Math.max(1, surfaceContainer.height)", qml)
        self.assertIn("function submitWebInput()", qml)
        self.assertIn('"blurAfter": true', qml)


if __name__ == "__main__":
    unittest.main()
