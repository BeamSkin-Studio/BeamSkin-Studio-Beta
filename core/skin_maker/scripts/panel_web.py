from __future__ import annotations

import json
import re
import threading
from typing import Optional
from urllib.parse import urljoin, urlsplit

from core.skin_maker.scripts.raster import ScriptError
from utils.later import later

requests = later("requests")
_AT_ONCE, _MOST = 8, 1 << 30
_OWN = {"host", "content-length", "connection", "accept-encoding", "transfer-encoding"}
_USED_UP = {"content-encoding", "content-length", "transfer-encoding", "connection", "set-cookie"}


def fits(address: str, places: Optional[list]) -> bool:
    if places is None:
        return True
    at = urlsplit(address)
    host, kind = (at.hostname or "").lower(), {"ws": "http", "wss": "https"}.get(at.scheme, at.scheme)
    try:
        port = at.port or (80 if kind == "http" else 443)
    except ValueError:
        return False
    for place in places:
        match = re.match(r"(?:(\w+|\*)://)?([^/:]+)(?::(\d+|\*))?", place.strip().lower())
        if match is None:
            continue
        its_kind, its_host, its_port = match.groups()
        its_kind = {"ws": "http", "wss": "https"}.get(its_kind, its_kind)
        if its_kind in (None, "*", kind) and (its_host in ("*", host) or its_host.startswith("*.") and (host.endswith(its_host[1:]) or host == its_host[2:])) and its_port in (None, "*", str(port)):
            return True
    return False


class Web:

    def __init__(self, places: Optional[list]):
        self.places, self._session, self._room = places, None, threading.Semaphore(_AT_ONCE)

    def ask(self, method: str, address: str, headers: dict, body: bytes) -> bytes:
        with self._room:
            try:
                head, data = self._get(method, address, headers, body)
            except ScriptError as e:
                head, data = {"$x": str(e)}, b""
            except Exception as e:
                head, data = {"$x": f"{type(e).__name__}: {e}"}, b""
        told = json.dumps(head).encode()
        return len(told).to_bytes(4, "big") + told + data

    def _get(self, method: str, address: str, headers: dict, body: bytes) -> tuple:
        if self._session is None:
            self._session = requests.Session()
        headers = {str(k): str(v) for k, v in headers.items() if str(k).lower() not in _OWN}
        if not any(k.lower() == "user-agent" for k in headers):
            headers["User-Agent"] = "Mozilla/5.0"
        for _step in range(20):
            if urlsplit(address).scheme not in ("http", "https") or not fits(address, self.places):
                raise ScriptError(f"The panel’s own list of addresses does not have “{urlsplit(address).hostname}”.")
            found = self._session.request(method, address, headers=headers, data=body or None, timeout=(20, 120), allow_redirects=False, stream=True)
            with found:
                if found.is_redirect:
                    target = urljoin(address, found.headers["location"])
                    if found.status_code == 303 or found.status_code in (301, 302) and method == "POST":
                        method, body = "GET", b""
                        headers = {k: v for k, v in headers.items() if k.lower() != "content-type"}
                    if urlsplit(target)[:2] != urlsplit(address)[:2]:
                        headers = {k: v for k, v in headers.items() if k.lower() not in ("authorization", "cookie")}
                    address = target
                    continue
                parts, size = [], 0
                for part in found.iter_content(1 << 16):
                    parts.append(part)
                    size += len(part)
                    if size > _MOST:
                        raise ScriptError("The answer is too large.")
                return {"status": found.status_code, "text": found.reason or "", "url": address, "headers": {k.lower(): v for k, v in found.headers.items() if k.lower() not in _USED_UP}}, b"".join(parts)
        raise ScriptError("The address leads from one to the next without an end.")


__all__ = ["Web", "fits"]
