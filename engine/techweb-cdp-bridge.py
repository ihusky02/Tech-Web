#!/usr/bin/env python3
"""techweb-cdp-bridge.py - Lightweight local HTTP-to-CDP bridge for Tech-Web mobile compositor.

Binds strictly to 127.0.0.1 and translates simple HTTP/JSON calls from Qt 5.15 QML
(XMLHttpRequest) into Chrome DevTools Protocol WebSocket commands using pure Python stdlib.
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import os
import re
import secrets
import socket
import struct
import sys
import threading
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple


class CDPWebSocket:
    """Minimal RFC 6455 client over loopback TCP for Chromium CDP."""

    def __init__(self, ws_url: str, timeout: float = 3.0) -> None:
        parsed = urllib.parse.urlparse(ws_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 9222
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query

        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        key = base64.b64encode(secrets.token_bytes(16)).decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode("ascii"))
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("WebSocket handshake closed")
            buf += chunk
        header, self._leftover = buf.split(b"\r\n\r\n", 1)
        if b" 101 " not in header.splitlines()[0]:
            raise RuntimeError("WebSocket upgrade failed")
        self._msg_id = 0

    def close(self) -> None:
        try:
            self.sock.close()
        except Exception:
            pass

    def _recv_exact(self, n: int) -> bytes:
        out = bytearray()
        if self._leftover:
            take = min(n, len(self._leftover))
            out.extend(self._leftover[:take])
            self._leftover = self._leftover[take:]
        while len(out) < n:
            chunk = self.sock.recv(n - len(out))
            if not chunk:
                raise EOFError("WebSocket closed")
            out.extend(chunk)
        return bytes(out)

    def _send_text(self, text: str) -> None:
        payload = text.encode("utf-8")
        mask = secrets.token_bytes(4)
        length = len(payload)
        header = bytearray([0x81])
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def _recv_frame(self) -> Tuple[int, bytes]:
        b1, b2 = self._recv_exact(2)
        opcode = b1 & 0x0F
        masked = bool(b2 & 0x80)
        length = b2 & 0x7F
        if length == 126:
            length = struct.unpack("!H", self._recv_exact(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", self._recv_exact(8))[0]
        mask = self._recv_exact(4) if masked else b""
        data = self._recv_exact(length)
        if masked:
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        return opcode, data

    def call(self, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        self._msg_id += 1
        cid = self._msg_id
        msg = {"id": cid, "method": method, "params": params or {}}
        self._send_text(json.dumps(msg))
        for _ in range(40):
            opcode, data = self._recv_frame()
            if opcode == 0x8:
                raise EOFError("WebSocket close frame")
            if opcode == 0x9:
                # Ping -> ignore/continue
                continue
            if opcode in (0x1, 0x0):
                try:
                    obj = json.loads(data.decode("utf-8", errors="replace"))
                except Exception:
                    continue
                if obj.get("id") == cid:
                    return obj
        raise TimeoutError(f"CDP call timed out: {method}")


def _normalize_url(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return "https://duckduckgo.com"
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", s):
        return s
    if " " not in s and "." in s:
        return "https://" + s
    return "https://duckduckgo.com/?q=" + urllib.parse.quote_plus(s)


class BridgeState:
    def __init__(self, cdp_port: int) -> None:
        self.cdp_port = cdp_port
        self.active_id: Optional[str] = None
        self._ws: Optional[CDPWebSocket] = None
        self._ws_url: Optional[str] = None
        self.lock = threading.Lock()

    def _get_ws_locked(self) -> Optional[CDPWebSocket]:
        page = self.active_page()
        if not page or not page.get("webSocketDebuggerUrl"):
            self._close_ws_locked()
            return None
        ws_url = str(page["webSocketDebuggerUrl"])
        if self._ws is not None and self._ws_url == ws_url:
            return self._ws
        self._close_ws_locked()
        self._ws = CDPWebSocket(ws_url, timeout=2.5)
        self._ws_url = ws_url
        return self._ws

    def _close_ws_locked(self) -> None:
        if self._ws is not None:
            self._ws.close()
        self._ws = None
        self._ws_url = None

    def _call_ws_locked(self, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        for attempt in range(2):
            ws = self._get_ws_locked()
            if ws is None:
                return {"ok": False, "error": "No active Chromium page"}
            try:
                res = ws.call(method, params)
                return {"ok": True, "result": res.get("result", {})}
            except Exception as exc:
                self._close_ws_locked()
                if attempt == 1:
                    return {"ok": False, "error": str(exc)}
        return {"ok": False, "error": "CDP call failed"}

    def list_pages(self) -> List[Dict[str, Any]]:
        url = f"http://127.0.0.1:{self.cdp_port}/json/list"
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                items = json.loads(resp.read().decode("utf-8", errors="replace"))
        except Exception:
            return []
        pages = [
            it for it in items
            if it.get("type") == "page" and not str(it.get("url") or "").startswith("devtools://")
        ]
        return pages

    def active_page(self) -> Optional[Dict[str, Any]]:
        pages = self.list_pages()
        if not pages:
            return None
        if self.active_id:
            for p in pages:
                if p.get("id") == self.active_id:
                    return p
        self.active_id = str(pages[0].get("id") or "")
        return pages[0]

    def cdp_call(self, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        with self.lock:
            return self._call_ws_locked(method, params)

    def check_focus(self) -> Dict[str, Any]:
        js = (
            "(function(){"
            "var e=document.activeElement;"
            "while(e&&e.shadowRoot&&e.shadowRoot.activeElement){e=e.shadowRoot.activeElement;}"
            "if(!e)return {focused:false,ph:'',val:''};"
            "var t=(e.tagName||'').toUpperCase();"
            "var tp=(e.type||'text').toLowerCase();"
            "var bad={button:1,submit:1,reset:1,checkbox:1,radio:1,file:1,hidden:1,image:1,range:1,color:1};"
            "var ed=(t==='TEXTAREA')||(t==='INPUT'&&!bad[tp]&&!e.readOnly&&!e.disabled)||!!e.isContentEditable;"
            "if(!ed)return {focused:false,ph:'',val:''};"
            "return {focused:true,ph:String(e.placeholder||e.getAttribute('aria-label')||'').slice(0,60),isPwd:(tp==='password')};"
            "})()"
        )
        with self.lock:
            r = self._call_ws_locked("Runtime.evaluate", {"expression": js, "returnByValue": True})
        if not r.get("ok"):
            return {"ok": False, "focused": False, "placeholder": "", "isPassword": False}
        val = ((r.get("result") or {}).get("result") or {}).get("value") or {}
        if not isinstance(val, dict):
            return {"ok": True, "focused": False, "placeholder": "", "isPassword": False}
        return {
            "ok": True,
            "focused": bool(val.get("focused")),
            "placeholder": str(val.get("ph") or ""),
            "isPassword": bool(val.get("isPwd")),
        }

    def blur_active(self) -> Dict[str, Any]:
        js = (
            "(function(){"
            "var e=document.activeElement;"
            "while(e&&e.shadowRoot&&e.shadowRoot.activeElement){e=e.shadowRoot.activeElement;}"
            "if(e&&typeof e.blur==='function')e.blur();"
            "})()"
        )
        with self.lock:
            return self._call_ws_locked("Runtime.evaluate", {"expression": js})

    def get_state(self) -> Dict[str, Any]:
        pages = self.list_pages()
        page = None
        if pages:
            if self.active_id:
                for p in pages:
                    if p.get("id") == self.active_id:
                        page = p
                        break
            if page is None:
                page = pages[0]
                self.active_id = str(page.get("id") or "")

        tabs = [
            {
                "id": str(p.get("id") or ""),
                "title": str(p.get("title") or p.get("url") or "Tab")[:60],
                "url": str(p.get("url") or ""),
                "active": bool(page and p.get("id") == page.get("id")),
            }
            for p in pages
        ]
        can_back = False
        can_fwd = False
        if page and page.get("webSocketDebuggerUrl"):
            try:
                r = self.cdp_call("Page.getNavigationHistory")
                hist = r.get("result") or {}
                idx = int(hist.get("currentIndex", 0))
                entries = hist.get("entries") or []
                can_back = idx > 0
                can_fwd = idx < (len(entries) - 1)
            except Exception:
                pass
        return {
            "ok": page is not None,
            "url": str((page or {}).get("url") or ""),
            "title": str((page or {}).get("title") or "Tech-Web"),
            "canGoBack": can_back,
            "canGoForward": can_fwd,
            "tabs": tabs,
        }

    def go_history(self, delta: int) -> Dict[str, Any]:
        with self.lock:
            res = self._call_ws_locked("Page.getNavigationHistory")
            if not res.get("ok"):
                return {"ok": False}
            hist = res.get("result") or {}
            idx = int(hist.get("currentIndex", 0))
            entries = hist.get("entries") or []
            target_idx = idx + delta
            if 0 <= target_idx < len(entries):
                entry_id = entries[target_idx]["id"]
                self._call_ws_locked("Page.navigateToHistoryEntry", {"entryId": entry_id})
                return {"ok": True}
            return {"ok": False}

    def insert_text(self, text: str, press_enter: bool = False) -> Dict[str, Any]:
        with self.lock:
            if text:
                self._call_ws_locked("Input.insertText", {"text": text})
            if press_enter:
                self._call_ws_locked("Input.dispatchKeyEvent", {
                    "type": "rawKeyDown",
                    "key": "Enter",
                    "code": "Enter",
                    "windowsVirtualKeyCode": 13,
                    "nativeVirtualKeyCode": 13,
                })
                self._call_ws_locked("Input.dispatchKeyEvent", {
                    "type": "char",
                    "text": "\r",
                    "unmodifiedText": "\r",
                })
                self._call_ws_locked("Input.dispatchKeyEvent", {
                    "type": "keyUp",
                    "key": "Enter",
                    "code": "Enter",
                    "windowsVirtualKeyCode": 13,
                    "nativeVirtualKeyCode": 13,
                })
            return {"ok": True}

    def send_key(self, key_name: str) -> Dict[str, Any]:
        key_map = {
            "Backspace": ("Backspace", "Backspace", 8),
            "Enter": ("Enter", "Enter", 13),
            "Escape": ("Escape", "Escape", 27),
            "Tab": ("Tab", "Tab", 9),
        }
        k, code, vk = key_map.get(key_name, ("Enter", "Enter", 13))
        with self.lock:
            self._call_ws_locked("Input.dispatchKeyEvent", {
                "type": "rawKeyDown",
                "key": k,
                "code": code,
                "windowsVirtualKeyCode": vk,
                "nativeVirtualKeyCode": vk,
            })
            if k == "Enter":
                self._call_ws_locked("Input.dispatchKeyEvent", {
                    "type": "char",
                    "text": "\r",
                    "unmodifiedText": "\r",
                })
            self._call_ws_locked("Input.dispatchKeyEvent", {
                "type": "keyUp",
                "key": k,
                "code": code,
                "windowsVirtualKeyCode": vk,
                "nativeVirtualKeyCode": vk,
            })
            return {"ok": True}


def make_handler(state: BridgeState):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_json(self, obj: Dict[str, Any], code: int = 200) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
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

        def do_GET(self) -> None:
            path = urllib.parse.urlparse(self.path).path
            try:
                if path == "/state":
                    self._send_json(state.get_state())
                elif path == "/focus":
                    self._send_json(state.check_focus())
                elif path == "/bookmarks":
                    bm_path = os.path.expanduser("~/.local/share/harbour-tech-web/bookmarks.json")
                    bms = []
                    if os.path.isfile(bm_path):
                        with open(bm_path, "r", encoding="utf-8") as f:
                            bms = json.load(f)
                    self._send_json({"ok": True, "bookmarks": bms})
                else:
                    self._send_json({"ok": False, "error": "Not found"}, 404)
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 500)

        def do_POST(self) -> None:
            path = urllib.parse.urlparse(self.path).path
            body = self._read_json()
            try:
                if path == "/navigate":
                    target = _normalize_url(str(body.get("url") or ""))
                    self._send_json(state.cdp_call("Page.navigate", {"url": target}))
                elif path == "/back":
                    self._send_json(state.go_history(-1))
                elif path == "/forward":
                    self._send_json(state.go_history(1))
                elif path == "/reload":
                    self._send_json(state.cdp_call("Page.reload", {"ignoreCache": False}))
                elif path == "/text":
                    self._send_json(state.insert_text(str(body.get("text") or ""), bool(body.get("enter"))))
                elif path == "/key":
                    self._send_json(state.send_key(str(body.get("key") or "Enter")))
                elif path == "/blur":
                    self._send_json(state.blur_active())
                elif path == "/newtab":
                    target = _normalize_url(str(body.get("url") or "https://duckduckgo.com"))
                    url = f"http://127.0.0.1:{state.cdp_port}/json/new?{urllib.parse.quote(target, safe=':/?&=')}"
                    req = urllib.request.Request(url, method="PUT")
                    try:
                        with urllib.request.urlopen(req, timeout=2.0) as resp:
                            data = json.loads(resp.read().decode("utf-8", errors="replace"))
                            if data.get("id"):
                                state.active_id = str(data["id"])
                    except Exception:
                        state.cdp_call("Page.navigate", {"url": target})
                    self._send_json({"ok": True})
                elif path == "/switchtab":
                    tid = str(body.get("id") or "")
                    if tid:
                        state.active_id = tid
                        try:
                            urllib.request.urlopen(f"http://127.0.0.1:{state.cdp_port}/json/activate/{tid}", timeout=1.5).read()
                        except Exception:
                            pass
                    self._send_json({"ok": True})
                elif path == "/closetab":
                    tid = str(body.get("id") or "")
                    if tid:
                        try:
                            urllib.request.urlopen(f"http://127.0.0.1:{state.cdp_port}/json/close/{tid}", timeout=1.5).read()
                        except Exception:
                            pass
                        if state.active_id == tid:
                            state.active_id = None
                    self._send_json({"ok": True})
                else:
                    self._send_json({"ok": False, "error": "Not found"}, 404)
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 500)

    return Handler


def main() -> None:
    if len(sys.argv) < 3:
        sys.exit("Usage: techweb-cdp-bridge.py <bridge_port> <cdp_port>")
    bridge_port = int(sys.argv[1])
    cdp_port = int(sys.argv[2])
    state = BridgeState(cdp_port)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", bridge_port), make_handler(state))
    srv.daemon_threads = True
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
