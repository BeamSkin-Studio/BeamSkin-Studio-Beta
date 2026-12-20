from __future__ import annotations

import json
import os
import socket
import struct
import sys
import tempfile
import threading
import time
import uuid
from typing import Optional

CLIENT_ID = "1473397602383953974"

_OP_HANDSHAKE, _OP_FRAME, _OP_CLOSE = 0, 1, 2
_IPC_NAME = "discord-ipc-{}"
_RETRY_SECONDS = 15
_MIN_SEND_GAP = 4.0


def _log(msg: str) -> None:
    print(f"[DEBUG] discord_presence: {msg}")


class _Pipe:

    def __init__(self):
        self._f = None
        self._sock = None

    @staticmethod
    def _unix_dirs() -> list:
        base = [os.environ.get(k) for k in ("XDG_RUNTIME_DIR", "TMPDIR", "TMP", "TEMP")]
        base = [b for b in base if b] + [tempfile.gettempdir(), "/tmp"]
        dirs = []
        for b in base:
            for sub in ("", "app/com.discordapp.Discord", "snap.discord", ".flatpak/com.discordapp.Discord/xdg-run"):
                d = os.path.join(b, sub) if sub else b
                if d not in dirs:
                    dirs.append(d)
        return dirs

    def open(self) -> bool:
        for i in range(10):
            if sys.platform == "win32":
                try:
                    self._f = open("\\\\?\\pipe\\" + _IPC_NAME.format(i), "r+b", buffering=0)
                    return True
                except OSError:
                    continue
            else:
                for d in self._unix_dirs():
                    path = os.path.join(d, _IPC_NAME.format(i))
                    if not os.path.exists(path):
                        continue
                    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    try:
                        s.settimeout(5)
                        s.connect(path)
                        self._sock = s
                        return True
                    except OSError:
                        s.close()
        return False

    def _write(self, data: bytes) -> None:
        if self._f is not None:
            self._f.write(data)
        else:
            self._sock.sendall(data)

    def _read_exact(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self._f.read(n - len(buf)) if self._f is not None else self._sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("Discord closed the connection")
            buf += chunk
        return buf

    def send(self, op: int, payload: dict) -> dict:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self._write(struct.pack("<II", op, len(body)) + body)
        r_op, length = struct.unpack("<II", self._read_exact(8))
        reply = json.loads(self._read_exact(length).decode("utf-8")) if length else {}
        if r_op == _OP_CLOSE:
            raise ConnectionError(f"Discord refused the connection: {reply.get('message', reply)}")
        return reply

    def close(self) -> None:
        for closer in (self._f, self._sock):
            if closer is not None:
                try:
                    closer.close()
                except OSError:
                    pass
        self._f = self._sock = None


class DiscordPresence:

    def __init__(self, client_id: str = CLIENT_ID):
        self._client_id = client_id
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._wanted: Optional[dict] = None
        self._enabled = True
        self._stopping = False
        self._thread: Optional[threading.Thread] = None
        self.started_at = int(time.time())

    def start(self, enabled: bool = True) -> None:
        self._enabled = bool(enabled)
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="discord-presence", daemon=True)
            self._thread.start()

    def update(self, activity: Optional[dict]) -> None:
        with self._lock:
            if activity == self._wanted:
                return
            self._wanted = activity
        self._wake.set()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self._wake.set()

    def stop(self, timeout: float = 1.5) -> None:
        self._stopping = True
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self) -> None:
        pipe: Optional[_Pipe] = None
        shown: Optional[dict] = None
        last_try = last_send = 0.0
        while True:
            want_shown = self._enabled and not self._stopping
            with self._lock:
                wanted = self._wanted if want_shown else None
            try:
                if pipe is None and wanted is not None and time.time() - last_try >= _RETRY_SECONDS:
                    last_try = time.time()
                    pipe = self._connect()
                    shown = None
                if pipe is not None and wanted != shown:
                    gap = _MIN_SEND_GAP - (time.time() - last_send)
                    if gap > 0 and not self._stopping:
                        self._wake.wait(gap)
                        self._wake.clear()
                        continue
                    self._set_activity(pipe, wanted)
                    shown, last_send = wanted, time.time()
                if pipe is not None and wanted is None and not want_shown:
                    pipe.close()
                    pipe = None
            except (OSError, ValueError, ConnectionError, struct.error) as e:
                _log(f"connection lost ({type(e).__name__}: {e})")
                if pipe is not None:
                    pipe.close()
                pipe, shown = None, None
            if self._stopping and pipe is None:
                return
            self._wake.wait(_RETRY_SECONDS if pipe is None else 30)
            self._wake.clear()

    def _connect(self) -> Optional[_Pipe]:
        pipe = _Pipe()
        if not pipe.open():
            return None
        try:
            reply = pipe.send(_OP_HANDSHAKE, {"v": 1, "client_id": self._client_id})
        except (OSError, ValueError, ConnectionError, struct.error) as e:
            _log(f"handshake failed: {e}")
            pipe.close()
            return None
        user = (reply.get("data") or {}).get("user") or {}
        _log(f"connected to Discord ({'user ready' if user else reply.get('evt')})")
        return pipe

    @staticmethod
    def _set_activity(pipe: _Pipe, activity: Optional[dict]) -> None:
        reply = pipe.send(_OP_FRAME, {
            "cmd": "SET_ACTIVITY",
            "args": {"pid": os.getpid(), "activity": activity},
            "nonce": str(uuid.uuid4()),
        })
        if reply.get("evt") == "ERROR":
            _log(f"Discord rejected the activity: {(reply.get('data') or {}).get('message')}")


_presence: Optional[DiscordPresence] = None


def presence() -> DiscordPresence:
    global _presence
    if _presence is None:
        _presence = DiscordPresence()
    return _presence
