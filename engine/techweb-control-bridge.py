#!/usr/bin/env python3
"""techweb-control-bridge.py - Clean local HTTP bridge between Tech-Web QML compositor
and the built-in Tech-Web MV3 control extension (zero --remote-debugging-port needed).

Binds strictly to 127.0.0.1.
"""

from __future__ import annotations

import atexit
import http.server
import importlib.util
import json
import os
import re
import signal
import stat
import subprocess
import sys
import threading
import time
import urllib.parse
from typing import Any, Dict, List, Optional, Set

OTP_HANDOFF_PATH = os.path.expanduser("~/.local/share/harbour-fishmessage/otp_handoff.json")
OTP_MAX_BYTES = 512
OTP_MAX_TTL_SECONDS = 120
_OTP_STRICT_RE = re.compile(r"^[0-9]{4,8}$")
_OTP_SENDER_CLEAN_RE = re.compile(r"[^A-Za-z0-9 ._-]+")


def _unlink_otp_safely() -> None:
    try:
        if os.path.lexists(OTP_HANDOFF_PATH):
            os.unlink(OTP_HANDOFF_PATH)
    except OSError:
        pass


def read_validated_otp() -> Optional[Dict[str, Any]]:
    """Read and strictly validate FishMessage OTP handoff (defense-in-depth).

    Rejects symlinks, foreign UIDs, oversized files, expired TTLs, and ANY
    character outside ^[0-9]{4,8}$.
    """
    try:
        st = os.lstat(OTP_HANDOFF_PATH)
    except OSError:
        return None

    # Reject symlinks, special files, foreign owners, or oversized payloads
    if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode):
        return None
    if st.st_uid != os.getuid():
        return None
    if st.st_size <= 0 or st.st_size > OTP_MAX_BYTES:
        _unlink_otp_safely()
        return None

    try:
        with open(OTP_HANDOFF_PATH, "rb") as f:
            raw = f.read(OTP_MAX_BYTES + 1)
        if len(raw) > OTP_MAX_BYTES:
            _unlink_otp_safely()
            return None
        data = json.loads(raw.decode("ascii"))
    except Exception:
        _unlink_otp_safely()
        return None

    if not isinstance(data, dict) or data.get("v") != 1:
        _unlink_otp_safely()
        return None

    code = data.get("code")
    if not isinstance(code, str) or not _OTP_STRICT_RE.fullmatch(code):
        _unlink_otp_safely()
        return None

    try:
        ts = int(data.get("ts") or 0)
        ttl = min(OTP_MAX_TTL_SECONDS, max(10, int(data.get("ttl") or OTP_MAX_TTL_SECONDS)))
    except Exception:
        _unlink_otp_safely()
        return None

    now = int(time.time())
    age = now - ts
    if age < -10 or age > ttl:
        _unlink_otp_safely()
        return None

    sender = _OTP_SENDER_CLEAN_RE.sub("", str(data.get("sender") or "")).strip()[:24] or "SMS"
    return {
        "code": code,
        "sender": sender,
        "ts": ts,
        "remainingSec": max(0, ttl - max(0, age)),
    }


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
        self.ui_cond = threading.Condition(self.lock)
        self.ui_ver = 1
        self.commands: List[Dict[str, Any]] = []
        self.state: Dict[str, Any] = {
            "ok": True,
            "url": initial_url,
            "title": initial_title,
            "canGoBack": True,
            "canGoForward": False,
            "tabs": [],
            "raiseSeq": 0,
        }
        self.focus: Dict[str, Any] = {
            "ok": True,
            "focused": False,
            "placeholder": "",
            "isPassword": False,
            "seq": 0,
        }
        self._last_otp_sig = ""
        self._otp_cached: Dict[str, Any] = {"ok": True, "hasOtp": False, "code": "", "sender": ""}
        t = threading.Thread(target=self._otp_watcher_loop, daemon=True)
        t.start()

    def _notify_ui_locked(self) -> None:
        self.ui_ver += 1
        self.ui_cond.notify_all()

    def _otp_watcher_loop(self) -> None:
        """Watch FishMessage OTP file off the UI thread and wake long-poll immediately on change."""
        while True:
            otp = read_validated_otp()
            if otp:
                sig = f"{otp['code']}|{otp['sender']}|{otp['ts']}"
                obj: Dict[str, Any] = {"ok": True, "hasOtp": True, **otp}
            else:
                sig = ""
                obj = {"ok": True, "hasOtp": False, "code": "", "sender": ""}
            with self.lock:
                if sig != self._last_otp_sig:
                    self._last_otp_sig = sig
                    self._otp_cached = obj
                    self._notify_ui_locked()
            time.sleep(0.75)

    def wait_ui_snapshot(self, since_ver: int, timeout: float = 25.0) -> Dict[str, Any]:
        with self.ui_cond:
            if since_ver >= self.ui_ver:
                self.ui_cond.wait(timeout=timeout)
            return {
                "ok": True,
                "ver": self.ui_ver,
                "state": dict(self.state),
                "focus": dict(self.focus),
                "otp": dict(self._otp_cached),
            }

    def clear_otp_cache(self) -> None:
        with self.lock:
            self._last_otp_sig = ""
            self._otp_cached = {"ok": True, "hasOtp": False, "code": "", "sender": ""}
            self._notify_ui_locked()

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
                "raiseSeq": int(self.state.get("raiseSeq") or 0),
            }
            self._notify_ui_locked()

    def bump_raise(self) -> int:
        with self.lock:
            nxt = int(self.state.get("raiseSeq") or 0) + 1
            self.state["raiseSeq"] = nxt
            self._notify_ui_locked()
            return nxt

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
            self._notify_ui_locked()

    def get_state(self) -> Dict[str, Any]:
        with self.lock:
            return dict(self.state)

    def get_focus(self) -> Dict[str, Any]:
        with self.lock:
            return dict(self.focus)


class RendererPowerManager:
    """Safely freezes/resumes ONLY Tech-Web web-page renderer processes while minimized.

    Never touches Tech-Music, never touches Chromium's MV3 extension service worker,
    and skips freezing if Tech-Web is actively playing audio via PulseAudio.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._frozen_pids: Set[int] = set()
        self._enabled = True

    def _collect_techweb_tree(self) -> tuple:
        my_uid = os.getuid()
        parent_map: Dict[int, int] = {}
        cmd_map: Dict[int, str] = {}
        root_browsers: Set[int] = set()

        for entry in os.listdir("/proc"):
            if not entry.isdigit():
                continue
            pid = int(entry)
            try:
                st = os.stat(f"/proc/{pid}")
                if st.st_uid != my_uid:
                    continue
                cmd = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\x00", b" ").decode("utf-8", "replace").strip()
                if not cmd:
                    continue
                ppid = 0
                for line in open(f"/proc/{pid}/status", "r", encoding="utf-8", errors="ignore"):
                    if line.startswith("PPid:"):
                        ppid = int(line.split()[1])
                        break
                parent_map[pid] = ppid
                cmd_map[pid] = cmd
                if "chromium" in cmd and "--user-data-dir=/techweb-profile" in cmd and "--type=" not in cmd:
                    root_browsers.add(pid)
            except OSError:
                continue

        # Collect all descendants of Tech-Web's browser PIDs
        children_of: Dict[int, List[int]] = {}
        for pid, ppid in parent_map.items():
            children_of.setdefault(ppid, []).append(pid)

        tree_pids: Set[int] = set(root_browsers)
        stack = list(root_browsers)
        while stack:
            cur = stack.pop()
            for ch in children_of.get(cur, ()):
                if ch not in tree_pids:
                    tree_pids.add(ch)
                    stack.append(ch)

        page_renderers: List[int] = []
        for pid in tree_pids:
            cmd = cmd_map.get(pid, "")
            if "--type=renderer" in cmd and "--extension-process" not in cmd:
                page_renderers.append(pid)
        return tree_pids, page_renderers

    def _has_active_audio(self, tree_pids: Set[int]) -> bool:
        if not tree_pids:
            return False
        try:
            res = subprocess.run(
                ["pactl", "list", "sink-inputs"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=1.5,
                check=False,
            )
            if res.returncode != 0:
                return False
            blocks = res.stdout.decode("utf-8", errors="replace").split("Sink Input #")[1:]
            for blk in blocks:
                if "Corked: no" not in blk:
                    continue
                m = re.search(r'application\.process\.id\s*=\s*"(\d+)"', blk)
                if m and int(m.group(1)) in tree_pids:
                    return True
        except Exception:
            pass
        return False

    def sleep_renderers(self) -> Dict[str, Any]:
        with self._lock:
            if not self._enabled:
                return {"ok": True, "frozenCount": 0, "skipped": "disabled"}
            tree_pids, renderers = self._collect_techweb_tree()
            if self._has_active_audio(tree_pids):
                return {"ok": True, "frozenCount": 0, "skipped": "audio_playing"}
            frozen = 0
            for pid in renderers:
                try:
                    os.kill(pid, signal.SIGSTOP)
                    self._frozen_pids.add(pid)
                    frozen += 1
                except OSError:
                    pass
            return {"ok": True, "frozenCount": frozen, "skipped": ""}

    def wake_renderers(self) -> Dict[str, Any]:
        with self._lock:
            resumed = 0
            targets = set(self._frozen_pids)
            # Also scan live Tech-Web renderers in case any stopped PID wasn't tracked
            try:
                _tree, live_renderers = self._collect_techweb_tree()
                targets.update(live_renderers)
            except Exception:
                pass
            for pid in targets:
                try:
                    os.kill(pid, signal.SIGCONT)
                    resumed += 1
                except OSError:
                    pass
            self._frozen_pids.clear()
            return {"ok": True, "resumedCount": resumed}


def _load_sailfish_sensors():
    try:
        mod_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "techweb-sailfish-sensors.py")
        if os.path.isfile(mod_path):
            spec = importlib.util.spec_from_file_location("techweb_sailfish_sensors", mod_path)
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return mod.SailfishSensorBridge()
    except Exception:
        pass
    return None


def make_handler(ctrl: ControlState, power: RendererPowerManager, sensors: Any = None):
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
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if path == "/ui/events":
                qs = urllib.parse.parse_qs(parsed.query)
                try:
                    since = int((qs.get("since") or ["0"])[0])
                except Exception:
                    since = 0
                self._send_json(ctrl.wait_ui_snapshot(since, timeout=25.0))
            elif path == "/state":
                self._send_json(ctrl.get_state())
            elif path == "/focus":
                self._send_json(ctrl.get_focus())
            elif path == "/otp":
                otp = read_validated_otp()
                if otp:
                    self._send_json({"ok": True, "hasOtp": True, **otp})
                else:
                    self._send_json({"ok": True, "hasOtp": False, "code": "", "sender": ""})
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
            elif path == "/sensors/status":
                if sensors is not None:
                    self._send_json(sensors.get_status())
                else:
                    self._send_json({"ok": False, "error": "Sensor bridge unavailable"})
            elif path == "/sensors/location":
                if sensors is None:
                    self._send_json({"ok": False, "code": 2, "message": "Sensor bridge unavailable"})
                else:
                    qs = urllib.parse.parse_qs(parsed.query)
                    hi = str((qs.get("highAccuracy") or ["0"])[0]).lower() in ("1", "true", "yes")
                    try:
                        mw = float((qs.get("maxWait") or ["3.0"])[0])
                    except Exception:
                        mw = 3.0
                    self._send_json(sensors.get_location(high_accuracy=hi, max_wait=mw))
            elif path == "/sensors/motion":
                if sensors is None:
                    self._send_json({"ok": False, "allowed": False})
                else:
                    self._send_json(sensors.get_motion_snapshot())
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
                power.wake_renderers()
                ctrl.push_command({"action": "navigate", "url": _normalize_url(str(body.get("url") or ""))})
                self._send_json({"ok": True})
            elif path == "/open-app":
                power.wake_renderers()
                ctrl.push_command({"action": "openapp", "url": _normalize_url(str(body.get("url") or ""))})
                self._send_json({"ok": True})
            elif path == "/back":
                power.wake_renderers()
                ctrl.push_command({"action": "back"})
                self._send_json({"ok": True})
            elif path == "/forward":
                power.wake_renderers()
                ctrl.push_command({"action": "forward"})
                self._send_json({"ok": True})
            elif path == "/reload":
                power.wake_renderers()
                ctrl.push_command({"action": "reload"})
                self._send_json({"ok": True})
            elif path == "/text":
                power.wake_renderers()
                ctrl.push_command({
                    "action": "text",
                    "text": str(body.get("text") or ""),
                    "enter": bool(body.get("enter")),
                })
                self._send_json({"ok": True})
            elif path == "/key":
                power.wake_renderers()
                ctrl.push_command({"action": "key", "key": str(body.get("key") or "Enter")})
                self._send_json({"ok": True})
            elif path == "/blur":
                ctrl.push_command({"action": "blur"})
                ctrl.update_focus({"focused": False, "placeholder": "", "isPassword": False})
                self._send_json({"ok": True})
            elif path == "/raise":
                power.wake_renderers()
                seq = ctrl.bump_raise()
                self._send_json({"ok": True, "raiseSeq": seq})
            elif path == "/power/sleep":
                self._send_json(power.sleep_renderers())
            elif path == "/power/wake":
                self._send_json(power.wake_renderers())
            elif path == "/open-settings":
                try:
                    env = dict(os.environ)
                    uid = os.getuid()
                    rt = env.get("XDG_RUNTIME_DIR") or f"/run/user/{uid}"
                    env["XDG_RUNTIME_DIR"] = rt
                    if not env.get("WAYLAND_DISPLAY"):
                        env["WAYLAND_DISPLAY"] = "../../display/wayland-0" if os.path.exists("/run/display/wayland-0") else "wayland-0"
                    if not env.get("DBUS_SESSION_BUS_ADDRESS"):
                        env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={rt}/dbus/user_bus_socket"
                    subprocess.Popen(
                        ["sailfish-qml", "harbour-tech-web"],
                        env=env,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        start_new_session=True,
                    )
                    self._send_json({"ok": True})
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, 500)
            elif path == "/otp/consume":
                otp = read_validated_otp()
                _unlink_otp_safely()
                ctrl.clear_otp_cache()
                if otp and _OTP_STRICT_RE.fullmatch(otp["code"]):
                    ctrl.push_command({"action": "otp", "code": otp["code"]})
                    self._send_json({"ok": True, "code": otp["code"]})
                else:
                    self._send_json({"ok": False, "error": "no_valid_otp"})
            elif path == "/otp/dismiss":
                _unlink_otp_safely()
                ctrl.clear_otp_cache()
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


class _ReusableThreadingHTTPServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("Usage: techweb-control-bridge.py <bridge_port> [initial_url] [initial_title]")
    bridge_port = int(sys.argv[1])
    init_url = sys.argv[2] if len(sys.argv) > 2 else ""
    init_title = sys.argv[3] if len(sys.argv) > 3 else "Tech-Web"
    ctrl = ControlState(init_url, init_title)
    power = RendererPowerManager()
    sensors = _load_sailfish_sensors()
    atexit.register(power.wake_renderers)
    if sensors is not None:
        atexit.register(sensors.close)

    def _on_sig(_signum, _frame):
        try:
            power.wake_renderers()
            if sensors is not None:
                sensors.close()
        finally:
            os._exit(0)

    signal.signal(signal.SIGTERM, _on_sig)
    signal.signal(signal.SIGINT, _on_sig)

    srv = _ReusableThreadingHTTPServer(("127.0.0.1", bridge_port), make_handler(ctrl, power, sensors))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        power.wake_renderers()
        if sensors is not None:
            sensors.close()


if __name__ == "__main__":
    main()
