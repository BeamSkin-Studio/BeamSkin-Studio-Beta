from __future__ import annotations

import json
import os
import sys
from bisect import bisect_right
from time import perf_counter
from typing import Optional

import numpy as np
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRect, Qt, QTimer, QUrl, Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from core.skin_maker.layers import COLOR, PALETTE
from core.skin_maker.tiles import TILE
from core.skin_maker.vehicle import MAIN, Scene
from gui.skin_maker.kit import L, sound, web_folder
from gui.skin_maker.kit import COLORS
from gui.theme import font

_SCHEME = b"beamskin"
_TICK_MS = 25
_FEW = 24
_LITTLE = 10 * TILE * TILE
_BATCH_S = 0.012
_QUIET_S = 0.15

_registered = False


def _allow_without_sandbox() -> None:
    def number(path: str) -> str:
        try:
            with open(path, encoding="ascii") as f:
                return f.read().strip()
        except OSError:
            return ""

    if not sys.platform.startswith("linux"):
        return
    if (number("/proc/sys/kernel/apparmor_restrict_unprivileged_userns") == "1"
            or number("/proc/sys/kernel/unprivileged_userns_clone") == "0"
            or number("/proc/sys/user/max_user_namespaces") == "0" or getattr(os, "geteuid", lambda: 1)() == 0):
        os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")


def register_schemes() -> None:
    global _registered
    if _registered:
        return
    from PySide6.QtWebEngineCore import QWebEngineUrlScheme
    flags = QWebEngineUrlScheme.Flag
    for name in (_SCHEME, b"beamplug"):
        scheme = QWebEngineUrlScheme(name)
        scheme.setSyntax(QWebEngineUrlScheme.Syntax.Host)
        scheme.setFlags(flags.SecureScheme | flags.LocalScheme | flags.LocalAccessAllowed | flags.CorsEnabled | flags.FetchApiAllowed)
        QWebEngineUrlScheme.registerScheme(scheme)
    _registered = True


def _web_file(name: str) -> bytes:
    with open(os.path.join(web_folder(), name), "rb") as f:
        return f.read()


class _Texture:

    def __init__(self, most: int):
        self.most = most
        self.full: dict = {}
        self.small: dict = {}
        self.smaller = 0
        self.turn = 0
        self.changed = 0.0

    def mark(self, left: int, top: int, right: int, bottom: int) -> None:
        if (right - left) * (bottom - top) > _LITTLE // 2:
            self.changed = perf_counter()
        self._add(self.full, 0, left, top, right, bottom)
        if self.smaller:
            self._add(self.small, self.smaller, left, top, right, bottom)
        by, waiting = self.smaller, self.small if self.smaller else self.full
        while by < self.most and (len(waiting) > _FEW or sum(
                (r - l) * (b - t) for l, t, r, b in waiting.values()) > _LITTLE):
            by += 1
            waiting = self._halved(waiting)
        if by != self.smaller:
            self.small, self.smaller, self.turn = waiting, by, 0

    @staticmethod
    def _add(waiting: dict, by: int, left: int, top: int, right: int, bottom: int) -> None:
        left, top = max(0, (left >> by) - 2), max(0, (top >> by) - 2)
        right, bottom = -(-right >> by) + 2, -(-bottom >> by) + 2
        for y in range(top // TILE, (bottom - 1) // TILE + 1):
            t, b = max(0, top - y * TILE), min(TILE, bottom - y * TILE)
            for x in range(left // TILE, (right - 1) // TILE + 1):
                l, r = max(0, left - x * TILE), min(TILE, right - x * TILE)
                old = waiting.get((x, y))
                waiting[(x, y)] = (l, t, r, b) if old is None else (
                    min(l, old[0]), min(t, old[1]), max(r, old[2]), max(b, old[3]))

    @staticmethod
    def _halved(waiting: dict) -> dict:
        out: dict = {}
        half = TILE // 2
        for (x, y), (l, t, r, b) in waiting.items():
            dx, dy = (x & 1) * half, (y & 1) * half
            l, t, r, b = (l >> 1) + dx, (t >> 1) + dy, (r + 1 >> 1) + dx, (b + 1 >> 1) + dy
            old = out.get((x >> 1, y >> 1))
            out[(x >> 1, y >> 1)] = (l, t, r, b) if old is None else (
                min(l, old[0]), min(t, old[1]), max(r, old[2]), max(b, old[3]))
        return out

    def is_done(self) -> bool:
        return not self.full and not self.small and not self.smaller


class _Feed:

    def __init__(self, document, slot: str):
        self.document, self.slot = document, slot
        self.level = 0
        self.textures = {}
        self.start(0)

    def start(self, level: int) -> None:
        self.level = level
        self.textures = {channel: _Texture(max(0, self.document.levels - level)) for channel in (COLOR, PALETTE)}

    def mark(self, area: QRect) -> None:
        area = area.intersected(self.document.rect)
        if area.isEmpty():
            return
        by = self.level
        for channel in self.channels():
            self.textures[channel].mark(area.left() >> by, area.top() >> by, (area.right() >> by) + 1,
                                        (area.bottom() >> by) + 1)

    def channels(self) -> tuple:
        return (COLOR, PALETTE) if self.document.colorable else (COLOR,)

    def size(self) -> tuple:
        return (max(1, -(-self.document.width >> self.level)), max(1, -(-self.document.height >> self.level)))


class Viewport3D(QWidget):
    in_browser = True
    ready = Signal()
    failed = Signal(str)
    loaded = Signal()
    picked = Signal(dict)
    hovered = Signal(dict)
    located = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scene: Optional[Scene] = None
        self.detail = 4096
        self._feeds: dict = {}
        self._numbers = 0
        self._sent: set = set()
        self._asking: list = []
        self._orders: list = []
        self._is_ready = self._scene_shown = False
        self._limit = 16384
        self._firsts: list = []
        self._waiting_scene = None
        self._options: dict = {}
        self._view = self._page = self._profile = self._handler = None
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        self._note = QLabel(L("Loading the 3D view..."))
        self._note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._note.setWordWrap(True)
        self._note.setFont(font(11))
        self._note.setStyleSheet(f"color:{COLORS['text_secondary']};background:#26282c;padding:16px;")
        column.addWidget(self._note)
        try:
            from PySide6.QtWidgets import QRhiWidget
            QRhiWidget(self).hide()
        except ImportError:
            pass
        self.setMinimumSize(240, 180)
        self._timer = QTimer(self)
        self._timer.setInterval(_TICK_MS)
        self._timer.timeout.connect(self._send)
        self._soon = QTimer(self)
        self._soon.setSingleShot(True)
        self._soon.setInterval(0)
        self._soon.timeout.connect(self._send)

    def start(self) -> None:
        if self._view is not None:
            return
        try:
            _allow_without_sandbox()
            register_schemes()
            from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineUrlSchemeHandler
            from PySide6.QtWebEngineWidgets import QWebEngineView
        except Exception as e:
            self._fail(f"{type(e).__name__}: {e}")
            return
        viewport = self

        @sound
        class Served(QWebEngineUrlSchemeHandler):
            def requestStarted(self, job):
                viewport._answer(job)

        @sound
        class Page(QWebEnginePage):
            def javaScriptConsoleMessage(self, level, message, line, source):
                print(f"[DEBUG] skin_maker 3D: {message} (line {line})")

        self._profile = QWebEngineProfile(self)
        self._handler = Served(self)
        self._profile.installUrlSchemeHandler(_SCHEME, self._handler)
        self._view = QWebEngineView(self)
        self._view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self._view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._page = Page(self._profile, self._view)
        from PySide6.QtGui import QColor
        self._page.setBackgroundColor(QColor("#26282c"))
        self._page.renderProcessTerminated.connect(lambda *_: self._fail(L("The 3D view stopped working.")))
        self._view.setPage(self._page)
        self._view.hide()
        self.layout().addWidget(self._view)
        self._page.load(QUrl("beamskin://live/index.html"))

    def stop(self) -> None:
        self._timer.stop()
        self._soon.stop()
        self._is_ready = False
        if self._view is not None:
            self._view.setPage(None)
            self._page.deleteLater()
            self._view.deleteLater()
            self._view = self._page = None
        self._asking.clear()
        self.scene = None

    def _fail(self, why: str) -> None:
        print(f"[WARNING] skin_maker: no 3D view: {why}")
        self._is_ready = False
        self._timer.stop()
        if self._view is not None:
            self._view.hide()
        self._note.setText(L("The 3D view could not be started. You can still edit and export the skin.") + "\n\n" + why)
        self._note.show()
        self.failed.emit(why)

    def _answer(self, job) -> None:
        name = job.requestUrl().path().lstrip("/")
        try:
            if self._page is None:
                raise KeyError(name)
            if name == "event":
                query = job.requestUrl().query(QUrl.ComponentFormattingOption.FullyDecoded)
                self._reply(job, b"", b"text/plain")
                event = json.loads(query)
                QTimer.singleShot(0, self, lambda: self._event(event))
            elif name in ("index.html", "viewer.js"):
                self._reply(job, _web_file(name), b"text/html" if name.endswith("html") else b"text/javascript")
            elif name.startswith("next/"):
                self._asked(job, int(name[5:]))
            elif name.startswith("scene/"):
                number, what = name[6:].split(".", 1)
                if int(number) != self._numbers_scene or self.scene is None:
                    raise KeyError(name)
                if what == "json":
                    self._reply(job, json.dumps(self._described()).encode(), b"application/json")
                elif what == "vertices":
                    self._reply(job, self.scene.vertices.tobytes())
                else:
                    self._reply(job, self.scene.textures[int(what.split(".")[1])][2])
            else:
                raise KeyError(name)
        except Exception as e:
            if not isinstance(e, KeyError):
                print(f"[WARNING] skin_maker 3D: {name}: {type(e).__name__}: {e}")
            from PySide6.QtWebEngineCore import QWebEngineUrlRequestJob
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)

    _numbers_scene = 0

    @staticmethod
    def _reply(job, data: bytes, kind: bytes = b"application/octet-stream") -> None:
        buffer = QBuffer(job)
        buffer.setData(QByteArray(data))
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        job.reply(kind, buffer)

    def _call(self, function: str, *values) -> None:
        if self._is_ready and self._page is not None:
            self._page.runJavaScript(f"viewer.{function}({','.join(json.dumps(v) for v in values)})")

    def _event(self, event: dict) -> None:
        kind = event.get("kind")
        if self._page is None:
            return
        if kind in ("pick", "hover", "locate"):
            found = self._described_hit(event)
            {"pick": self.picked, "hover": self.hovered, "locate": self.located}[kind].emit(found)
        elif kind == "ready":
            self._is_ready = True
            self._numbers, self._orders = 0, []
            self._sent.clear()
            self._limit = int(event.get("max") or 4096)
            self._note.hide()
            self._view.show()
            self._timer.start()
            for name, value in self._options.items():
                self._call("options", {name: value})
            if self.scene is not None:
                self._show_scene(False)
            for slot in list(self._feeds):
                self._restart(slot)
            self.ready.emit()
        elif kind == "loaded":
            self.loaded.emit()
        elif kind == "failed":
            self._fail(event.get("text", ""))
        elif kind == "lost":
            self._is_ready = False
            self._sent.clear()
            self._asking.clear()
            self._page.load(QUrl("beamskin://live/index.html"))
        elif kind == "error":
            print(f"[WARNING] skin_maker 3D: {event.get('text')}")

    def _described_hit(self, event: dict) -> dict:
        if event.get("nothing") or self.scene is None:
            return {}
        part = self.scene.parts[max(0, bisect_right(self._firsts, int(event["triangle"]) * 3) - 1)]
        slot = self.scene.materials[part["material"]]["slot"]
        return {"u": event["u"] % 1.0, "v": event["v"] % 1.0, "part": part["node"], "slot": slot}

    def set_scene(self, scene: Scene, keep_camera: bool = False) -> None:
        self.scene = scene
        self._firsts = [p["first"] for p in scene.parts]
        if self._is_ready:
            self._show_scene(keep_camera)

    def _show_scene(self, keep_camera: bool) -> None:
        self._numbers_scene += 1
        self._call("load", self._numbers_scene, keep_camera)

    def _described(self) -> dict:
        scene = self.scene
        skin = [p for p in scene.parts if p["skin"]] or scene.parts
        shown = np.concatenate([scene.vertices[p["first"]:p["first"] + p["count"], :3] for p in skin])
        low, high = shown.min(0), shown.max(0)
        low[1] = min(low[1], float(np.quantile(scene.vertices[:, 1], 0.0005)))
        return {"parts": [[p["first"], p["count"], p["material"]] for p in scene.parts],
                "materials": scene.materials, "paints": scene.paints, "bounds": [low.tolist(), high.tolist()],
                "textures": [None if t is None else {"w": t[0], "h": t[1], "color": bool(t[3])}
                             for t in scene.textures]}

    def set_paints(self, paints: Optional[list]) -> None:
        self._call("paints", paints)

    def set_option(self, name: str, value) -> None:
        self._options[name] = value
        self._call("options", {name: value})

    def set_view(self, name: str) -> None:
        self._call("view", name)

    def set_cursor(self, slot: str = "", u: float = 0, v: float = 0, radius: float = 0) -> None:
        self._call("cursor", slot, round(u, 5), round(v, 5), round(radius, 6))

    def face(self, at: list, normal: list) -> None:
        self._call("face", at, normal)

    def set_document(self, document, slot: str = MAIN) -> None:
        feed = self._feeds.get(slot)
        if feed is not None and feed.document is document:
            return
        if feed is not None:
            feed.document.changed.disconnect(feed.changed)
            feed.document.resized.disconnect(feed.resized)
            del self._feeds[slot]
            if document is None:
                self._order("dropSkin", slot)
        if document is None:
            return
        feed = _Feed(document, slot)

        def changed(area):
            feed.mark(area)
            self._wake()
        feed.changed = changed
        feed.resized = lambda: self._restart(slot)
        self._feeds[slot] = feed
        document.changed.connect(feed.changed)
        document.resized.connect(feed.resized)
        self._restart(slot)

    def shows(self, document) -> list:
        return [slot for slot, feed in self._feeds.items() if feed.document is document]

    def refresh(self) -> None:
        for slot in list(self._feeds):
            self._restart(slot)

    def _restart(self, slot: str) -> None:
        feed = self._feeds.get(slot)
        if feed is None:
            return
        side = min(self.detail, self._limit)
        level = 0
        while max(feed.document.width, feed.document.height) >> level > side:
            level += 1
        feed.start(level)
        for channel in feed.channels():
            self._order("skin", slot, channel, *feed.size())
        self._order("colorable", slot, bool(feed.document.colorable))
        feed.mark(feed.document.rect)

    def is_up_to_date(self) -> bool:
        return not self._sent and not self._orders and all(
            t.is_done() for f in self._feeds.values() for t in f.textures.values())

    def _order(self, function: str, *values) -> None:
        if self._is_ready:
            self._orders.append([function, *values])
            self._wake()

    def _wake(self) -> None:
        if self._asking and not self._soon.isActive():
            self._soon.start()

    def _asked(self, job, done: int) -> None:
        self._sent.discard(done)
        self._asking.append(job)
        job.destroyed.connect(lambda *_: self._asking.remove(job) if job in self._asking else None)
        self._wake()

    def _send(self) -> None:
        if not self._is_ready:
            return
        for feed in self._feeds.values():
            for channel, texture in feed.textures.items():
                while self._asking and self._send_some(feed, channel, texture):
                    pass
        if self._orders and self._asking:
            self._give(None, [])

    def _give(self, tiles: Optional[dict], parts: list) -> None:
        self._numbers += 1
        header = json.dumps({"number": self._numbers, "calls": self._orders, "tiles": tiles}).encode()
        self._orders = []
        self._sent.add(self._numbers)
        self._reply(self._asking.pop(0), b"".join([len(header).to_bytes(4, "little"), header, *parts]))

    def _send_some(self, feed: _Feed, channel: str, texture: _Texture) -> bool:
        started = perf_counter()
        if texture.small or not texture.smaller:
            waiting, by = (texture.small, texture.smaller) if texture.smaller else (texture.full, 0)
            if not waiting:
                return False
        elif started - texture.changed < _QUIET_S:
            return False
        else:
            waiting, by = texture.full, 0
        sharpen = texture.smaller and not by
        if not texture.turn:
            texture.turn = len(waiting)
        full, empty, parts, texels = [], [], [], 0
        while waiting and texture.turn and texels < _LITTLE and perf_counter() - started < _BATCH_S:
            key = next(iter(waiting))
            left, top, right, bottom = waiting.pop(key)
            texture.turn -= 1
            place = [key[0] * TILE + left, key[1] * TILE + top, right - left, bottom - top]
            tile = feed.document.tile(key, feed.level + by, channel)
            if tile is None:
                empty.append(place)
            else:
                full.append(place)
                parts.append(tile[top:bottom, left:right].tobytes())
                texels += place[2] * place[3]
        show = not texture.turn
        if sharpen:
            show, texture.turn = not waiting, 0
            if show:
                texture.smaller = 0
        self._give({"slot": feed.slot, "channel": channel, "full": full, "empty": empty, "level": by,
                    "show": show}, parts)
        return True
