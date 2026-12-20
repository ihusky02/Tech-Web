#!/usr/bin/env python3
"""techweb-control-bridge.py - Clean local HTTP bridge between Tech-Web QML compositor
and the built-in Tech-Web MV3 control extension (zero --remote-debugging-port needed).

Binds strictly to 127.0.0.1.
"""

from __future__ import annotations

import http.server
import json
import os
import re
import sys
import threading
import urllib.parse
from typing import Any, Dict, List


def _normalize_url(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return "https://duckduckgo.com"
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", s):
        return s
    if " " not in s and "." in s:
        return "https://" + s
    return "https://duckduckgo.com/?q=" + urllib.parse.quote_plus(s)


class ControlState:
    def __init__(self, initial_url: str = "", initial_title: str = "Tech-Web") -> None:
        self.lock = threading.Lock()
        self.cmd_cond = threading.Condition(self.lock)
        self.commands: List[Dict[str, Any]] = []
        self.state: Dict[str, Any] = {
            "ok": True,
            "url": initial_url,
            "title": initial_title,
            "canGoBack": True,
            "canGoForward": False,
            "tabs": [],
        }
        self.focus: Dict[str, Any] = {
            "ok": True,
            "focused": False,
            "placeholder": "",
            "isPassword": False,
            "seq": 0,
        }

    def push_command(self, cmd: Dict[str, Any]) -> None:
        with self.cmd_cond:
            self.commands.append(cmd)
            if len(self.commands) > 64:
                self.commands = self.commands[-64:]
            self.cmd_cond.notify_all()

    def poll_commands(self, timeout: float = 15.0) -> List[Dict[str, Any]]:
        with self.cmd_cond:
            if not self.commands:
                self.cmd_cond.wait(timeout=timeout)
            out = list(self.commands)
            self.commands.clear()
            return out

    def update_state(self, data: Dict[str, Any]) -> None:
        with self.lock:
            self.state = {
                "ok": True,
                "url": str(data.get("url") or self.state.get("url") or ""),
                "title": str(data.get("title") or self.state.get("title") or "Tech-Web"),
                "canGoBack": bool(data.get("canGoBack", True)),
                "canGoForward": bool(data.get("canGoForward", False)),
                "tabs": data.get("tabs") if isinstance(data.get("tabs"), list) else [],
            }

    def update_focus(self, data: Dict[str, Any]) -> None:
        with self.lock:
            seq = int(self.focus.get("seq") or 0) + 1
            self.focus = {
                "ok": True,
                "focused": bool(data.get("focused")),
                "placeholder": str(data.get("placeholder") or "")[:60],
                "isPassword": bool(data.get("isPassword")),
                "seq": seq,
            }

    def get_state(self) -> Dict[str, Any]:
        with self.lock:
            return dict(self.state)

    def get_focus(self) -> Dict[str, Any]:
        with self.lock:
            return dict(self.focus)


def make_handler(ctrl: ControlState):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_json(self, obj: Dict[str, Any], code: int = 200) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> Dict[str, Any]:
            n = int(self.headers.get("Content-Length") or "0")
            if n <= 0 or n > 65536:
                return {}
            raw = self.rfile.read(n)
            try:
                return json.loads(raw.decode("utf-8", errors="replace"))
            except Exception:
                return {}

        def do_OPTIONS(self) -> None:
            self._send_json({"ok": True})

        def do_GET(self) -> None:
            path = urllib.parse.urlparse(self.path).path
            if path == "/state":
                self._send_json(ctrl.get_state())
            elif path == "/focus":
                self._send_json(ctrl.get_focus())
            elif path == "/ext/poll":
                cmds = ctrl.poll_commands(timeout=15.0)
                self._send_json({"ok": True, "commands": cmds})
            elif path == "/bookmarks":
                bm_path = os.path.expanduser("~/.local/share/harbour-tech-web/bookmarks.json")
                bms = []
                if os.path.isfile(bm_path):
                    try:
                        with open(bm_path, "r", encoding="utf-8") as f:
                            bms = json.load(f)
                    except Exception:
                        bms = []
                self._send_json({"ok": True, "bookmarks": bms})
            else:
                self._send_json({"ok": False, "error": "Not found"}, 404)

        def do_POST(self) -> None:
            path = urllib.parse.urlparse(self.path).path
            body = self._read_json()
            if path == "/ext/state":
                ctrl.update_state(body)
                self._send_json({"ok": True})
            elif path == "/ext/focus":
                ctrl.update_focus(body)
                self._send_json({"ok": True})
            elif path == "/navigate":
                ctrl.push_command({"action": "navigate", "url": _normalize_url(str(body.get("url") or ""))})
                self._send_json({"ok": True})
            elif path == "/back":
                ctrl.push_command({"action": "back"})
                self._send_json({"ok": True})
            elif path == "/forward":
                ctrl.push_command({"action": "forward"})
                self._send_json({"ok": True})
            elif path == "/reload":
                ctrl.push_command({"action": "reload"})
                self._send_json({"ok": True})
            elif path == "/text":
                ctrl.push_command({
                    "action": "text",
                    "text": str(body.get("text") or ""),
                    "enter": bool(body.get("enter")),
                })
                self._send_json({"ok": True})
            elif path == "/key":
                ctrl.push_command({"action": "key", "key": str(body.get("key") or "Enter")})
                self._send_json({"ok": True})
            elif path == "/blur":
                ctrl.push_command({"action": "blur"})
                ctrl.update_focus({"focused": False, "placeholder": "", "isPassword": False})
                self._send_json({"ok": True})
            elif path == "/newtab":
                ctrl.push_command({"action": "newtab", "url": _normalize_url(str(body.get("url") or "https://duckduckgo.com"))})
                self._send_json({"ok": True})
            elif path == "/switchtab":
                ctrl.push_command({"action": "switchtab", "id": str(body.get("id") or "")})
                self._send_json({"ok": True})
            elif path == "/closetab":
                ctrl.push_command({"action": "closetab", "id": str(body.get("id") or "")})
                self._send_json({"ok": True})
            else:
                self._send_json({"ok": False, "error": "Not found"}, 404)

    return Handler


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("Usage: techweb-control-bridge.py <bridge_port> [initial_url] [initial_title]")
    bridge_port = int(sys.argv[1])
    init_url = sys.argv[2] if len(sys.argv) > 2 else ""
    init_title = sys.argv[3] if len(sys.argv) > 3 else "Tech-Web"
    ctrl = ControlState(init_url, init_title)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", bridge_port), make_handler(ctrl))
    srv.daemon_threads = True
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
