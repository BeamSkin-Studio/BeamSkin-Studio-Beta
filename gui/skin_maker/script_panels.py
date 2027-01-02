from __future__ import annotations

import json
import mimetypes
import os
import queue
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional
from urllib.parse import unquote

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, QPoint, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QApplication, QDialog, QDockWidget, QMenu, QVBoxLayout, QWidget
from shiboken6 import isValid

from core.skin_maker import formats
from core.skin_maker.filters import Given
from core.skin_maker.scripts import panel_web, panels, staying
from core.skin_maker.scripts.raster import ScriptError, Stopped
from gui.skin_maker.floating import PanelTitle
from gui.skin_maker.header import under_title
from gui.skin_maker.kit import COLORS, Cancelled, L, icon, sound
from gui.skin_maker.script_commands import _Questions
from gui.widgets import notify

SCHEME = "beamplug"
_QUICK = 0.15
_MOST_TEXT = 300
_KINDS = {".html": "text/html", ".htm": "text/html", ".xhtml": "application/xhtml+xml", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".json": "application/json",
          ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp", ".woff": "font/woff", ".woff2": "font/woff2",
          ".ttf": "font/ttf", ".otf": "font/otf", ".wasm": "application/wasm", ".txt": "text/plain", ".xml": "text/xml"}
_LANGUAGES = {"en_us": "en_US", "en_gb": "en_GB", "sv": "sv_SE", "es": "es_ES", "pt": "pt_BR", "zh": "zh_CN"}
_WITH_DOCUMENTS = ("script", "begin", "start")


@dataclass(eq=False)
class _Wish:
    name: str
    given: list = field(default_factory=list)
    body: bytes = b""
    job: object = None
    answer: bytes = b"null"
    results: object = None
    failed: str = ""
    done: threading.Event = field(default_factory=threading.Event)
    alone: bool = False


class _Worker(threading.Thread):

    def __init__(self):
        super().__init__(name="skin-maker-panel", daemon=True)
        self._jobs: queue.SimpleQueue = queue.SimpleQueue()
        self.start()

    def do(self, job: Optional[Callable]) -> None:
        self._jobs.put(job)

    def run(self) -> None:
        while (job := self._jobs.get()) is not None:
            job()


def _error(text: str, number: int = 8800) -> bytes:
    return json.dumps({"$x": text, "number": number}).encode()


def _web():
    from gui.skin_maker.viewport3d import register_schemes
    register_schemes()
    from PySide6 import QtWebEngineCore, QtWebEngineWidgets
    return QtWebEngineCore, QtWebEngineWidgets


@sound
class _Dock(QDockWidget):

    def __init__(self, host: "Host", title: str, size: tuple, least: tuple):
        super().__init__(title, host.window)
        self.host, self.more = host, []
        self.setObjectName(f"added {host.plugin.id}")
        under_title(self)
        self.topLevelChanged.connect(lambda _on: under_title(self))
        flags = QDockWidget.DockWidgetFeature
        self.setFeatures(flags.DockWidgetMovable | flags.DockWidgetFloatable | flags.DockWidgetClosable)
        self.toggleViewAction().setIcon(icon("plugin"))
        bar = PanelTitle(self)
        bar.set_look(host.window.session.profile.windows)
        self.setTitleBarWidget(bar)
        self.holder = _Holder(size, least)
        self.setWidget(self.holder)

    def add_to_menu(self, menu: QMenu) -> None:
        _rows(menu, self.more, self.host.chosen)
        if self.more:
            menu.addSeparator()

    def closeEvent(self, event):
        super().closeEvent(event)
        QTimer.singleShot(0, self.host, self.host.closed)


class _Holder(QWidget):

    def __init__(self, size: tuple, least: tuple):
        super().__init__()
        self.wanted = QSize(*size)
        self.setMinimumSize(min(600, max(120, least[0])), min(500, max(60, least[1])))
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)

    def sizeHint(self) -> QSize:
        return self.wanted

    def put(self, view: QWidget) -> None:
        self.layout().addWidget(view)
        view.show()


def _rows(menu: QMenu, rows: list, chosen: Callable) -> None:
    for one in rows:
        text = str(one.get("label") or "")
        if text.strip("-") == "":
            menu.addSeparator()
        elif one.get("items"):
            _rows(menu.addMenu(text.replace("&", "&&")), one["items"], chosen)
        else:
            action = menu.addAction(text.replace("&", "&&"), lambda id_=one.get("id"): chosen(id_))
            action.setEnabled(bool(one.get("enabled", True)))
            if one.get("checked"):
                action.setCheckable(True)
                action.setChecked(True)


@sound
class _Window(QDialog):

    def __init__(self, host: "Host", title: str, width: int, height: int, resize: bool, waits: bool):
        super().__init__(host.window)
        self.host, self.over = host, False
        self.setWindowTitle(title)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setWindowModality(Qt.WindowModality.ApplicationModal if waits else Qt.WindowModality.NonModal)
        self.holder = _Holder((width, height), (0, 0))
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.holder)
        self.fit(width, height)
        if not resize:
            self.setFixedSize(self.size())

    def fit(self, width: int, height: int) -> None:
        room = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        size = QSize(max(80, min(width, room.width() - 40)), max(40, min(height, room.height() - 80)))
        if self.minimumSize() == self.maximumSize():
            self.setFixedSize(size)
        else:
            self.resize(size)

    def reject(self) -> None:
        self.host.dialog_closed(self)

    def closeEvent(self, event):
        if not self.over:
            event.ignore()
            self.host.dialog_closed(self)


@sound
class Host(QObject):
    _finished = Signal(object)
    _fetched = Signal(object)
    _heard = Signal(str, object)
    _stopping = Signal()

    def __init__(self, panels_: "Panels", plugin, about: panels.About, entry: panels.Entry):
        super().__init__(panels_.window)
        self.panels, self.window, self.plugin, self.about, self.entry = panels_, panels_.window, plugin, about, entry
        self.label, self.web = entry.title or about.name, panel_web.Web(about.places)
        self.id = re.sub(r"[^a-z0-9]+", "-", f"{plugin.id}-{entry.id if about.kind == panels.CEP else ''}".lower()).strip("-") or "panel"
        self.worker, self.questions = _Worker(), _Questions(self.window, self.label)
        self.stay = staying.Stay(about.folder, about.name, self.questions)
        self.stay.cancelled = self.questions.cancelled = lambda: self.gone or self._stop()
        self.talk = self.room = self.files = self.page = self.view = self.profile = None
        self.dock: Optional[_Dock] = None
        self.dialogs: list = []
        self.gone, self._ready, self._shown = False, False, ""
        self._stop: Callable = lambda: False
        self._waiting, self._now, self._modal = [], None, None
        self._then: list = []
        self._known: dict = {}
        self._said: set = set()
        self._listens, self._news = False, set()
        self._next_time, self._news_time = QTimer(self), QTimer(self)
        for timer, work in ((self._next_time, self._next), (self._news_time, self._tell_news)):
            timer.setSingleShot(True)
            timer.timeout.connect(work)
        self._finished.connect(self._finish, Qt.ConnectionType.QueuedConnection)
        self._fetched.connect(self._reply, Qt.ConnectionType.QueuedConnection)
        self._heard.connect(self.panels.send, Qt.ConnectionType.QueuedConnection)
        self._stopping.connect(lambda: self._tell("cancel"), Qt.ConnectionType.QueuedConnection)
        session = self.window.session
        session.document_changed.connect(lambda: self._new("document"))
        self._ask(_Wish("start"))

    def _make_page(self) -> None:
        core, widgets = _web()
        host = self

        @sound
        class Served(core.QWebEngineUrlSchemeHandler):
            def requestStarted(self, job):
                host._requested(job)

        @sound
        class Gate(core.QWebEngineUrlRequestInterceptor):
            def interceptRequest(self, info):
                if not host._may_load(info.requestUrl()):
                    info.block(True)

        @sound
        class Page(core.QWebEnginePage):
            def javaScriptConsoleMessage(self, level, message, line, source):
                print(f"[DEBUG] skin_maker: panel {host.label!a}: {message} ({source.rsplit('/', 1)[-1]}, line {line})")

            def acceptNavigationRequest(self, url, kind, main):
                if main and url.scheme() in ("http", "https") and host.about.kind == panels.UXP:
                    host._open_web(url)
                    return False
                return True
        place = os.path.join(self.app._own_folder(), "web", self.id)
        self.profile = core.QWebEngineProfile(self.id, self)
        self.profile.setPersistentStoragePath(place)
        self.profile.setCachePath(os.path.join(place, "cache"))
        self._served, self._gate = Served(self), Gate(self)
        self.profile.installUrlSchemeHandler(SCHEME.encode(), self._served)
        self.profile.setUrlRequestInterceptor(self._gate)
        script, points = core.QWebEngineScript(), core.QWebEngineScript
        script.setName("skin maker")
        script.setInjectionPoint(points.InjectionPoint.DocumentCreation)
        script.setWorldId(points.ScriptWorldId.MainWorld)
        script.setRunsOnSubFrames(self.about.kind == panels.CEP)
        script.setSourceCode(self._inside())
        self.profile.scripts().insert(script)
        self.view = widgets.QWebEngineView()
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.page = Page(self.profile, self.view)
        self.page.setBackgroundColor(QColor(COLORS["frame_bg"]))
        self.page.newWindowRequested.connect(lambda asked: self._open_web(asked.requestedUrl()))
        self.page.renderProcessTerminated.connect(lambda *_how: self._crashed())
        settings, which = self.page.settings(), core.QWebEngineSettings.WebAttribute
        for name in ("LocalContentCanAccessRemoteUrls", "LocalContentCanAccessFileUrls", "JavascriptCanPaste", "JavascriptCanAccessClipboard"):
            settings.setAttribute(getattr(which, name), True)
        settings.setAttribute(which.PlaybackRequiresUserGesture, False)
        self.view.setPage(self.page)
        self.view.resize(*self.entry.size)
        self.page.load(QUrl(f"{SCHEME}://{self.id}/{self._start_page()}"))

    def _start_page(self) -> str:
        page = self.entry.page or self.about.page
        return "~~/start.html" if page.lower().endswith((".js", ".cjs")) else QUrl.toPercentEncoding(page, b"/").data().decode()

    def _inside(self) -> str:
        from core.localization import get_current_language
        from core.skin_maker.scripts.photoshop import _file
        places = {"plugin": self.about.folder, "data": self.app._own_folder(), "temp": self.app._temp_folder(), "documents": self.files._place(b"", "myDocuments")}
        ground, text, size = QColor(COLORS["frame_bg"]), QColor(COLORS["text"]), 12
        about = {"kind": self.about.kind, "id": self.about.id, "name": self.about.name, "version": self.about.version, "windows": os.name == "nt", "places": {k: v.replace("\\", "/") for k, v in places.items()},
                 "page": self.entry.page or self.about.page, "language": _LANGUAGES.get(get_current_language(), "en_US"), "theme": "dark" if ground.lightness() < 128 else "light",
                 "ownControls": self.about.own_controls, "extension": self.entry.id, "node": self.entry.node, "mixed": False,
                 "extensions": [{"id": one.id, "name": one.title, "mainPath": one.page, "basePath": places["plugin"], "windowType": "Panel", "width": one.size[0], "height": one.size[1]} for one in self.about.entries]}
        about["beside"] = about["page"].rpartition("/")[0]

        def color(c: QColor) -> dict:
            return {"antialiasLevel": 0, "type": 1, "color": {"red": c.red(), "green": c.green(), "blue": c.blue(), "alpha": 255}}
        about["host"] = {"appName": "PHXS", "appId": "PHXS", "appVersion": "26.0.0", "appLocale": about["language"], "appUILocale": about["language"], "isAppOnline": True, "isAppOffline": False, "appSkinInfo": {
            "baseFontFamily": QApplication.font().family(), "baseFontSize": size, "systemHighlightColor": color(QColor(COLORS["accent"]))["color"],
            **{name + more: color(ground) for name in ("appBarBackgroundColor", "panelBackgroundColor") for more in ("", "SRGB")}}}
        parts = [f"(function () {{\nif (location.protocol !== \"{SCHEME}:\") return;\n"]
        if self.about.kind == panels.UXP:
            look = _file("panel.css")
            words = {"scheme": "dark" if ground.lightness() < 128 else "light", "ground": ground.name(), "text": text.name(), "faint": COLORS["text_secondary"], "line": COLORS["border"], "field": COLORS["card_bg"],
                     "hover": COLORS["card_hover"], "accent": COLORS["accent"], "link": COLORS["accent"], "font": f'"{QApplication.font().family()}", sans-serif'}
            for name, value in words.items():
                look = look.replace("{" + name + "}", value)
            parts.append("const look = document.createElement('style'); look.textContent = " + json.dumps(look) + ";\n"
                         "(function put() { const into = document.head || document.documentElement; if (into) into.insertBefore(look, into.firstChild); else new MutationObserver((_all, own) => { if (document.documentElement) { own.disconnect(); put(); } }).observe(document, {childList: true}); })();\n"
                         "const world = function (bridge, G) { with (G) { return (" + _file("photoshop.js").strip().removesuffix(";") + ")(bridge, G); } };\n")
        else:
            parts.append("const world = null;\n")
        return "".join([*parts, "(", _file("panel.js").strip(), ")(", json.dumps(about), ", world);\n})();"])

    def _may_load(self, url: QUrl) -> bool:
        kind = url.scheme()
        if kind in (SCHEME, "data", "blob", "about", "devtools", "chrome"):
            return kind != SCHEME or url.host() == self.id
        if kind == "file":
            try:
                self.stay.studio.g.may(url.toLocalFile())
                return True
            except ScriptError:
                return False
        if kind in ("http", "https", "ws", "wss"):
            return panel_web.fits(url.toString(), self.about.places)
        return False

    def _requested(self, job) -> None:
        from PySide6.QtWebEngineCore import QWebEngineUrlRequestJob as Job
        url = job.requestUrl()
        path = url.path()
        if url.host() != self.id:
            job.fail(Job.Error.RequestDenied)
        elif path == "/~~/start.html":
            _give(job, f'<!DOCTYPE html><html><head><meta charset="utf-8"></head><body><script src="/{self.entry.page or self.about.page}"></script></body></html>'.encode(), "text/html")
        elif not path.startswith("/~/"):
            found = panels.file_of(self.about.folder, path)
            if found is None:
                job.fail(Job.Error.UrlNotFound)
                return
            ending = os.path.splitext(found)[1].lower()
            with open(found, "rb") as f:
                data = f.read()
            _give(job, data, _KINDS.get(ending) or mimetypes.guess_type(found)[0] or "application/octet-stream")
        elif job.initiator().scheme() != SCHEME or job.initiator().host() != self.id:
            job.fail(Job.Error.RequestDenied)
        else:
            source = job.requestBody()
            if source is not None and not source.isOpen():
                source.open(QIODevice.OpenModeFlag.ReadOnly)
            body, asked = bytes(source.readAll()) if source is not None else b"", bytes(url.query(QUrl.ComponentFormattingOption.FullyEncoded), "ascii").decode()
            if not asked:
                asked, body = body.decode("utf-8", "replace"), b""
            else:
                asked = unquote(asked)
            self._ask(_Wish(path[3:], json.loads(asked or "[]"), body, job))

    def _ask(self, wish: _Wish) -> None:
        if self.gone:
            return
        if wish.name == "window":
            QTimer.singleShot(0, self, lambda: self._window(wish))
        elif wish.name == "progress":
            if self._modal is not None:
                self._modal.share = float(wish.given[0] or 0)
            self._reply(wish)
        elif wish.name == "net":
            threading.Thread(target=self._fetch, args=(wish,), name="skin-maker-panel-web", daemon=True).start()
        else:
            self._waiting.append(wish)
            self._next_time.start(0)

    def _fetch(self, wish: _Wish) -> None:
        wish.answer = self.web.ask(*wish.given, wish.body)
        try:
            self._fetched.emit(wish)
        except RuntimeError:
            pass

    def _next(self) -> None:
        if self.gone or self._now is not None or not self._waiting:
            return
        wish = self._waiting[0]
        whole = self._modal is None and (wish.name in _WITH_DOCUMENTS or wish.name.startswith("b/"))
        try:
            changes = whole and (wish.name in _WITH_DOCUMENTS or self.talk.may_change(wish.name[2:], wish.given))
        except (ValueError, IndexError, TypeError, AttributeError):
            changes = whole
        if whole and not self._free(changes):
            self._next_time.start(30)
            return
        self._waiting.pop(0)
        if wish.name == "begin" and self._modal is not None:
            wish.answer = _error("Photoshop is busy with another task of this panel.", 9)
            self._reply(wish)
            self._next_time.start(0)
            return
        self._now = wish
        if whole:
            self._look(changes)
        if wish.name == "begin":
            self._work_alone(wish)
            return
        wish.alone = whole
        self.worker.do(lambda: self._do(wish, changes or wish.name == "end"))
        if whole:
            if not wish.done.wait(_QUICK):
                self._wait(wish)
            self._finish(wish)

    def _wait(self, wish: _Wish) -> None:
        def wait(_progress, cancelled):
            self._stop = cancelled
            while not wish.done.wait(0.03) and not self.gone:
                pass
            return True
        try:
            self.window.run_blocking(wait, self.label)
        except Cancelled:
            wish.done.wait(3)
        finally:
            self._stop = lambda: False

    def _free(self, changes: bool) -> bool:
        window, ours = self.window, self._in_use()
        if window._busy is not None or window._asking is not None:
            return False
        top = QApplication.activeModalWidget()
        if top is not None and top not in self.dialogs or QApplication.mouseButtons() != Qt.MouseButton.NoButton and not ours:
            return False
        tool = window.session.tool
        return not (changes and not ours and tool is not None and window.session.document is not None and (tool.is_busy() or tool.closes and tool.is_open()))

    def _in_use(self) -> bool:
        at = QApplication.focusWidget()
        return at is not None and self.view is not None and (at is self.view or self.view.isAncestorOf(at))

    def _look(self, changes: bool) -> None:
        session, window = self.window.session, self.window
        if changes:
            session.settle()
            if session.document is not None and session.document.quick is not None:
                session.document.set_quick(False)
        for document in window.documents:
            if document not in self._known:
                self._known[document] = self._watch(document)
        for document in [d for d in self._known if d not in window.documents]:
            del self._known[document]
        self.stay.look(list(window.documents), session.document, tuple((c.redF(), c.greenF(), c.blueF(), c.alphaF()) for c in (session.first, session.second)),
                       session.options.get("brush", {}).get("size", 20))

    def _watch(self, document) -> list:
        changed = self.stay.changed

        def touch(*_what):
            changed.add(document)
        kept = [(getattr(document, name), touch) for name in ("changed", "target_changed", "layers_changed", "selection_changed", "history_changed", "resized", "kept_changed")]
        kept += [(document.history_changed, lambda: self._new("history")), (document.target_changed, lambda: self._new("layer"))]
        for signal, work in kept:
            signal.connect(work)
        return kept

    def _do(self, wish: _Wish, changes: bool) -> None:
        try:
            wish.answer = self._answer(wish)
            if changes:
                wish.results = self.stay.results(self._modal.label if self._modal is not None else self.label)
        except Stopped:
            wish.answer, wish.failed = _error("It was cancelled."), "stopped"
        except RecursionError:
            wish.answer, wish.failed = _error("It calls itself without an end."), "It calls itself without an end."
        except Exception as e:
            if not isinstance(e, ScriptError):
                print(f"[WARNING] skin_maker: panel {self.label!a}: {wish.name}: {type(e).__name__}: {e}")
            at = getattr(e, "at", 0)
            wish.failed = str(e) if isinstance(e, ScriptError) else f"{type(e).__name__}: {e}"
            wish.answer = _error(wish.failed + (f" (line {at})" if at and "(line " not in wish.failed else ""))
        finally:
            wish.done.set()
            if not wish.alone:
                try:
                    self._finished.emit(wish)
                except RuntimeError:
                    pass

    def _answer(self, wish: _Wish) -> bytes:
        kind, _slash, name = wish.name.partition("/")
        given = wish.given
        if kind == "b":
            return self.talk.answer(name, given, wish.body)
        if kind == "files":
            return self.files.do(name, given, wish.body)
        if kind == "script":
            return self.room.run(given[0]).encode()
        if kind == "module":
            return json.dumps(staying.module_file(self.about.folder, given[0], given[1])).encode()
        if kind == "store":
            return self._store(*given)
        if kind == "question":
            return json.dumps(self._question(*given)).encode()
        if kind == "start":
            self._start()
        if kind in ("start", "end"):
            return b"null"
        if kind == "send":
            self._heard.emit("", given[0])
            return b"null"
        raise ScriptError(f"The panel asks for “{wish.name}”, which isn’t there.")

    def _start(self) -> None:
        if self.about.kind == panels.UXP:
            self.talk = staying.Talk(self.stay, os.path.join(self.about.folder, self.entry.page or self.about.page), self.about.name)
            self.app = self.talk.app
        else:
            self.room = staying.Room(self.stay, self.entry.script, self.about.name, lambda kind, data: self._heard.emit(kind, data))
            self.app = self.room.app
        self.files = staying.Files(self.app, self.about.folder)

    def _store(self, name: str, values: Optional[dict] = None) -> bytes:
        path = os.path.join(self.app._own_folder(), "secure.json" if name == "secure" else "local.json")
        if values is not None:
            with open(path + ".part", "w", encoding="utf-8") as f:
                json.dump(values, f)
            os.replace(path + ".part", path)
            return b"null"
        try:
            with open(path, "rb") as f:
                return f.read() or b"null"
        except OSError:
            return b"null"

    def _question(self, kind: str, text: str, value: str = "", types: Optional[list] = None):
        if kind not in ("message", "confirm", "prompt", "file", "files", "folder", "save"):
            raise ScriptError(f"There is no question “{kind}”.")
        found = self.stay.run.ask(kind, text=text, **({"value": value} if value else {}), **({"types": types} if types else {}))
        if found and kind in ("file", "files", "folder", "save"):
            self.stay.studio.g.chosen_files.update(found if isinstance(found, list) else [found])
            return [one.replace("\\", "/") for one in found] if isinstance(found, list) else found.replace("\\", "/")
        return found

    def _finish(self, wish: _Wish) -> None:
        if self.gone or self._now is not wish:
            return
        if wish.name == "end" and self._modal is not None:
            self._modal.end = wish
            self._modal.over.set()
            return
        self._now = None
        self._take(wish)
        self._reply(wish)
        if wish.name == "start":
            self._started(wish)
        self._next_time.start(0)

    def _take(self, wish: _Wish) -> None:
        if wish.failed or not wish.done.is_set():
            self.stay.changed |= set(self.stay.loans)
            if wish.name == "script":
                wish.answer = b"EvalScript error."
                self._complain(wish.failed if wish.failed != "stopped" else "")
        elif wish.results:
            self._put(wish.results)
        for text in self.stay.told() + (self._missing() if self.talk is not None else []):
            self._complain(text, "info")

    def _missing(self) -> list:
        out = list(dict.fromkeys(self.app._missing))
        self.app._missing.clear()
        return out

    def _put(self, results: staying.Results) -> None:
        window, stay = self.window, self.stay
        front = stay.front_of(results)
        for document, put in results.puts:
            if document in window.documents:
                put()
        for image, opened in results.new:
            document = formats.foreign_document(opened, parent=window)
            stay.made[document] = image
            window.add_document(document, image.name or L("Untitled"))
            front = document if image is results.front else front
        for document in results.closed:
            stay.loans.pop(document, None)
            if document in window.documents:
                window.close_document(window.documents.index(document))
        if front is not None and front is not window.session.document and front in window.documents:
            window.tabs.setCurrentIndex(window.documents.index(front))
        if results.colors:
            for color, take in zip(results.colors, (window.session.set_first, window.session.set_second)):
                take(QColor.fromRgbF(*(min(1.0, max(0.0, v)) for v in color)))

    def _reply(self, wish: _Wish) -> None:
        if wish.job is not None and isValid(wish.job):
            _give(wish.job, wish.answer, "text/plain;charset=utf-8" if not wish.name.endswith(("/taken", "/readBytes", "/read", "net")) else "application/octet-stream")
        wish.job = None

    def _work_alone(self, wish: _Wish) -> None:
        modal = self._modal = _Modal(str(wish.given[0] if wish.given and wish.given[0] else self.label))
        self._now = None

        def wait(progress, cancelled):
            self._stop, asked, shown = cancelled, 0.0, 0.0
            while not modal.over.wait(0.03) and not self.gone:
                if cancelled():
                    if not asked:
                        asked = time.monotonic()
                        self._stopping.emit()
                    elif time.monotonic() - asked > 5:
                        return True
                elif modal.share != shown:
                    shown = modal.share
                    progress(min(0.99, max(0.0, shown)))
            return True
        self._reply(wish)
        self._next_time.start(0)
        stopped = False
        try:
            self.window.run_blocking(wait, modal.label)
            stopped = self._stop()
        except Cancelled:
            stopped = True
        finally:
            self._stop, self._modal, self._now = lambda: False, None, None
        if self.gone:
            return
        end = modal.end
        if end is None:
            self._complain(L("It did not answer any more and was closed."))
            self.close()
            return
        end.failed = end.failed or ("stopped" if stopped else "")
        self._take(end)
        self._reply(end)
        self._next_time.start(0)

    def _window(self, wish: _Wish) -> None:
        if self.gone:
            return
        what, given = wish.given
        work = getattr(self, "_do_" + str(what), None)
        found = work(*given) if work is not None else None
        wish.answer = json.dumps(found).encode()
        self._reply(wish)

    def _open_web(self, url: QUrl) -> None:
        if url.scheme() in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)

    def _do_web(self, address="") -> None:
        self._open_web(QUrl(address))

    def _do_folder(self, path="") -> None:
        if os.path.isdir(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    @staticmethod
    def _do_copy(text="") -> None:
        QGuiApplication.clipboard().setText(text)

    @staticmethod
    def _do_paste() -> str:
        return QGuiApplication.clipboard().text()

    def _do_menu(self, _id="", rows=()) -> None:
        if self.dock is not None:
            self.dock.more = list(rows or ())
            self.dock.titleBarWidget().set_look(self.window.session.profile.windows)

    def _do_ready(self) -> None:
        self._ready = True
        waiting, self._then = self._then, []
        for name, given in waiting:
            self._tell(name, *given)

    def _do_listens(self) -> None:
        self._listens = True

    def _do_nothing(self, _id="") -> None:
        self._complain(L("This command does nothing here."))

    def _do_failed(self, text="") -> None:
        self._complain(str(text))

    def _do_close(self) -> None:
        self.close()

    def _do_open(self, id_="") -> None:
        entry = next((one for one in self.about.entries if one.id == id_), None)
        if entry is not None:
            self.panels.open(self.plugin, self.about, entry)

    def _do_size(self, width=0, height=0) -> None:
        over = self.dialogs[-1] if self.dialogs else None
        if over is not None:
            over.fit(int(width), int(height))
        elif self.dock is not None and self.dock.isFloating():
            self.dock.resize(int(width) + 2, int(height) + self.dock.titleBarWidget().height() + 2)

    def _do_title(self, text="") -> None:
        for one in (self.dock, *self.dialogs):
            if one is not None:
                one.setWindowTitle(Given(text))

    def _do_dialog(self, on, title="", width=0, height=0, resize="none") -> None:
        if on:
            self._open_dialog(title, int(width), int(height), resize != "none", True)
        elif self.dialogs:
            self._shut_dialog(self.dialogs[-1])

    def _open_dialog(self, title: str, width: int, height: int, resize: bool, waits: bool) -> None:
        window = _Window(self, title or self.label, width or 300, height or 200, resize, waits)
        self.dialogs.append(window)
        window.holder.put(self.view)
        window.show()
        self.view.setFocus()

    def _shut_dialog(self, window: _Window) -> None:
        self.dialogs.remove(window)
        window.over = True
        if self.dialogs:
            self.dialogs[-1].holder.put(self.view)
        elif self.dock is not None:
            self.dock.holder.put(self.view)
        else:
            self.view.setParent(None)
            self.view.hide()
        window.hide()
        window.deleteLater()

    def dialog_closed(self, window: _Window) -> None:
        if self.about.kind == panels.CEP:
            self.close()
        else:
            self._tell("closeDialog")

    def _complain(self, text: str, kind: str = "warning") -> None:
        text = text.strip()
        if text and text not in self._said:
            self._said.add(text)
            notify(self.window, f"{self.label}: {text[:_MOST_TEXT]}", kind=kind)

    def _tell(self, name: str, *given) -> None:
        if self.gone:
            return
        if not self._ready or self.page is None:
            self._then.append((name, given))
            return
        self.page.runJavaScript(f"__skinMaker.{name}(" + ", ".join(json.dumps(one) for one in given) + ")")

    def chosen(self, id_: str) -> None:
        self._tell("menu", id_)

    def hear(self, event: dict) -> None:
        self._tell("event", str(event.get("type", "")), event.get("data", ""), {k: v for k, v in event.items() if k not in ("type", "data")})

    def _new(self, what: str) -> None:
        if self._listens and not self.gone:
            self._news.add(what)
            self._news_time.start(60)

    def _tell_news(self) -> None:
        if self.gone or self._now is not None or self._modal is not None or not self._free(False):
            self._news_time.start(100)
            return
        news, self._news = self._news, set()
        self._look(False)
        document = self.window.session.document
        loan = self.stay.loans.get(document)
        if loan is None:
            return
        layer = loan.image.active
        found = {"document": {"_target": [{"_ref": "document", "_id": loan.image.id}], "documentID": loan.image.id},
                 "layer": {"_target": [{"_ref": "layer", "_name": getattr(layer, "name", "")}], "layerID": [getattr(layer, "id", 0)], "makeVisible": False},
                 "history": {"documentID": loan.image.id, "name": ""}}
        for what in sorted(news):
            if self.about.kind == panels.UXP:
                self._tell("event", "historyStateChanged" if what == "history" else "select", found[what])
            elif what == "document":
                name = str(loan.image.name).replace("&", "&amp;").replace("<", "&lt;")
                self._tell("event", "documentAfterActivate", f"<documentAfterActivate><name>{name}</name><url></url></documentAfterActivate>")
            else:
                self._tell("event", "com.adobe.PhotoshopJSONCallback" + self.entry.id, "ver1," + json.dumps({"eventID": 1936483188, "eventData": {"null": found[what]["_target"][0] if what == "layer" else {}}}))

    def _started(self, wish: _Wish) -> None:
        if wish.failed:
            self._complain(wish.failed)
            self.close()
            return
        try:
            self._make_page()
        except Exception as e:
            print(f"[WARNING] skin_maker: panel {self.label!a}: {type(e).__name__}: {e}")
            self._complain(L("It needs the browser part of Qt, which is missing here."))
            self.close()
            return
        self._show(self.entry)

    def open(self, entry: panels.Entry) -> None:
        if self.view is None:
            self.entry = entry
        else:
            self._show(entry)

    def _show(self, entry: panels.Entry) -> None:
        if entry.kind == "command":
            self._tell("run", entry.id)
            return
        if entry.kind == "hidden":
            return
        if entry.kind in ("dialog", "window"):
            if not self.dialogs:
                self._open_dialog(entry.title, *entry.size, True, entry.kind == "dialog")
            self.dialogs[-1].activateWindow()
        elif self.dock is None:
            self.dock = _Dock(self, Given(entry.title or self.about.name), entry.size, entry.least)
            self.window.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
            self.dock.holder.put(self.view)
            self.dock.setFloating(True)
            canvas = self.window.canvas
            self.dock.resize(entry.size[0] + 2, entry.size[1] + self.dock.titleBarWidget().sizeHint().height() + 2)
            corner = canvas.mapToGlobal(QPoint(canvas.width() - self.dock.width() - 24, 24))
            self.dock.move(max(0, corner.x()), corner.y())
            self.dock.show()
        else:
            self.dock.setWindowTitle(Given(entry.title or self.about.name))
            self.dock.show()
            self.dock.raise_()
        self._shown = entry.id
        self._tell("show", entry.id)

    def _crashed(self) -> None:
        if not self.gone:
            self._complain(L("Its page has crashed."))
            self.close()

    def closed(self) -> None:
        if not self.gone and self.dock is not None and self.dock.isHidden():
            self.close()

    def close(self) -> None:
        if self.gone:
            return
        self.gone = True
        self.panels.hosts.pop(self.id, None)
        for timer in (self._next_time, self._news_time):
            timer.stop()
        for kept in self._known.values():
            for signal, work in kept:
                try:
                    signal.disconnect(work)
                except (RuntimeError, TypeError):
                    pass
        self._known.clear()
        for wish in self._waiting:
            if wish.job is not None and isValid(wish.job):
                wish.job.fail(wish.job.Error.RequestAborted)
        self._waiting.clear()
        if self._modal is not None:
            self._modal.over.set()
        for window in self.dialogs:
            window.over = True
            window.hide()
        if self.view is not None:
            self.view.hide()
            self.view.setParent(None)
            self.page.deleteLater()
            self.view.deleteLater()
        for window in (self.dock, *self.dialogs):
            if window is not None:
                window.hide()
                window.deleteLater()
        self.dialogs, app = [], getattr(self, "app", None)

        def over():
            self.talk = self.room = self.files = None
            if app is not None:
                app._end()
        self.worker.do(over)
        self.worker.do(None)
        QTimer.singleShot(3000, self, self.deleteLater)


@dataclass
class _Modal:
    label: str
    over: threading.Event = field(default_factory=threading.Event)
    share: float = 0.0
    end: Optional[_Wish] = None


def _give(job, data: bytes, kind: str) -> None:
    buffer = QBuffer(job)
    buffer.setData(QByteArray(data))
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    job.reply(kind.encode(), buffer)


class Panels(QObject):

    def __init__(self, window: QWidget):
        super().__init__(window)
        self.window = window
        self.hosts: dict = {}

    def open(self, plugin, about: panels.About, entry: panels.Entry) -> None:
        host = next((one for one in self.hosts.values() if one.plugin.path == plugin.path and (about.kind == panels.UXP or one.entry.id == entry.id)), None)
        if host is not None:
            host.open(entry)
            return
        host = Host(self, plugin, about, entry)
        self.hosts[host.id] = host

    def send(self, kind: str, event) -> None:
        event = {"type": kind, "data": event, "scope": "APPLICATION", "appId": "PHXS", "extensionId": ""} if kind else event
        for host in list(self.hosts.values()):
            if host.about.kind == panels.CEP:
                host.hear(event)

    def docks(self) -> list:
        return [host.dock for host in self.hosts.values() if host.dock is not None]

    def keep(self, there: list) -> None:
        now = {plugin.path: plugin.digest for plugin in there if plugin.filters}
        for host in list(self.hosts.values()):
            if now.get(host.plugin.path) != host.plugin.digest:
                host.close()

    def close(self) -> None:
        for host in list(self.hosts.values()):
            host.close()


__all__ = ["Panels", "SCHEME"]
