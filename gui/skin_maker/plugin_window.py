from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from typing import Callable, Optional

from PySide6.QtCore import QFile, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

from core.skin_maker import adding, file_plugins, plugins, presets, programs, wine
from core.skin_maker import hosts as hosting
from core.skin_maker.filters import FILTERS
from core.skin_maker.plugin_examples import EXAMPLES, guide
from core.skin_maker.scripts import finding, gimp_program
from core.user_errors import describe
from gui.confirmation_dialog import ask_choice
from gui.skin_maker.dialogs import Sheet
from gui.skin_maker.fields import dim_label, tool_button
from gui.skin_maker.host_dialog import reason
from gui.skin_maker.kit import COLORS, L, Task, pixmap, sound
from gui.skin_maker.session import Cancelled
from gui.widgets import notify

OWN, PRESETS = "own", "presets"


def _language() -> str:
    from core.localization import get_current_language
    return get_current_language() or "en"


def amounts(counts: dict) -> str:
    words = {presets.BRUSHES: L("brushes: {count}"), presets.PATTERNS: L("patterns: {count}"), presets.GRADIENTS: L("gradients: {count}"),
             presets.SWATCHES: L("colors: {count}"), presets.STYLES: L("layer styles: {count}"), presets.CURVES: L("curves: {count}"),
             presets.LEVELS: L("levels: {count}"), presets.TABLES: L("color tables: {count}"), presets.SHAPES: L("shapes: {count}")}
    return ", ".join(words[kind].replace("{count}", str(count)) for kind, count in counts.items() if count)


class Plugins(QObject):
    changed = Signal()

    def __init__(self, window: QWidget):
        super().__init__(window)
        self.window, self.store = window, window.store
        base = os.path.dirname(os.path.abspath(self.store.path))
        self.folder = os.path.join(base, "skin_maker_plugins")
        self.hosts = hosting.Hosts(os.path.join(base, "skin_maker_addons"))
        self.own: list = []
        self.hosted: list = []
        self.busy = False
        self._seen, self._task, self._then = None, None, []

    @property
    def found(self) -> list:
        return [*self.own, *(p for p in self.hosted if p.state != plugins.EMPTY)]

    def _look(self) -> tuple:
        out = []
        for path in [path for plugin in plugins.find(self.folder) for path in plugin.files] + hosted_files(self.folder):
            try:
                there = os.stat(path)
            except OSError:
                continue
            out.append((path, there.st_mtime_ns, there.st_size))
        return tuple(out)

    def look_again(self) -> None:
        if self._task is None and self._seen is not None and self._look() != self._seen:
            self.load(self._tell_problems)

    def _allowed(self) -> dict:
        return {k: v for k, v in self.store.get("plugins_allowed", {}).items() if isinstance(v, dict)}

    def load(self, then: Optional[Callable] = None) -> None:
        if then is not None:
            self._then.append(then)
        if self._task is not None:
            self._seen = None
            return
        folder, language, allowed = self.folder, _language(), self._allowed()
        seen = self._seen = self._look()

        def done(found):
            self.own = found
            self._run(lambda: self._load_hosted(folder, allowed), finish)

        def finish(found):
            self._task = None
            if self._seen is not seen:
                self.load()
                return
            self.hosted = found
            there = {p.id for p in (*self.own, *found)}
            if set(allowed) - there:
                self.store.set("plugins_allowed", {k: v for k, v in self._allowed().items() if k in there})
            self.busy = False
            self._show()
            waiting, self._then = self._then, []
            for call in waiting:
                call()

        self.busy = True
        self._run(lambda: plugins.load(folder, allowed, language), done)

    def _run(self, work: Callable, done: Callable) -> None:
        def failed(error):
            self._task, self.busy = None, False
            print(f"[WARNING] skin_maker: plugins: {type(error).__name__}: {error}")
            self.changed.emit()
        self._task = Task(lambda _p, _c: work(), self)
        self._task.done.connect(done)
        self._task.failed.connect(failed)
        self._task.start()

    def _show(self) -> None:
        plugins.register(self.found)
        self.changed.emit()

    def _load_hosted(self, folder: str, allowed: dict) -> list:
        path, known = os.path.join(self.hosts.folder, "known.json"), {}
        try:
            with open(path, encoding="utf-8") as f:
                known = {k: v for k, v in json.load(f).items() if isinstance(v, dict)}
        except (OSError, ValueError, AttributeError):
            pass
        before = json.dumps(known)
        out = plugins.load_hosted(folder, allowed, self.hosts, known)
        now = json.dumps(known)
        if now != before:
            try:
                os.makedirs(self.hosts.folder, exist_ok=True)
                with open(path + ".part", "w", encoding="utf-8") as f:
                    f.write(now)
                os.replace(path + ".part", path)
            except OSError as e:
                print(f"[WARNING] skin_maker: {path}: {type(e).__name__}: {e}")
        return out

    @staticmethod
    def problem(plugin) -> str:
        return reason(plugin.code, plugin.kind, plugin.problem) if plugin.code else plugin.problem

    def _tell_problems(self) -> None:
        for plugin in self.found:
            if plugin.state == plugins.BROKEN:
                notify(self.window, L("The plugin “{name}” does not work: {reason}", name=plugin.name, reason=self.problem(plugin)), kind="warning")

    def at(self, path: str):
        path = os.path.normcase(os.path.abspath(path))
        return next((p for p in (*self.own, *self.hosted) if os.path.normcase(os.path.abspath(p.path)) == path), None)

    def allow(self, plugin, always: bool = False, then: Optional[Callable] = None) -> None:
        self._note([plugin], always)
        self.load(then)

    def _note(self, some: list, always: bool = False) -> None:
        allowed = self._allowed()
        for plugin in some:
            allowed[plugin.id] = {"digest": plugin.digest or plugins.digest(plugin.files), "always": always}
        self.store.set("plugins_allowed", allowed)
        self.store.save()

    def ask(self, parent: QWidget, plugin) -> None:
        choice = ask_choice(parent, L("Allow “{name}”?", name=plugin.name), L(
            "This plugin is a Python program. It can do everything that you can do on this computer: read, change and delete files, "
            "and use the internet. Allow it only when you trust where it comes from.") if plugin.kind in (plugins.PYTHON, finding.GIMP_PYTHON) else self._warning([plugin]),
            [("once", L("Allow")), ("always", L("Allow, also after changes"))], kind="warning", cancel_text=L("Cancel"))
        if choice is not None:
            self.allow(plugin, choice == "always", lambda: self._tell_ready(plugin.path))

    @staticmethod
    def _warning(some: list) -> str:
        if all(plugin.kind == finding.PANEL for plugin in some):
            return L("Panels of Photoshop are web pages. They can see and change the skins that are open in the Skin Maker, and use the internet. They ask you before "
                     "they use other files. Allow them only when you trust where they come from.")
        return L("Plugins for Paint.NET, Photoshop and GIMP are programs. They can do everything that you can do on this computer: read, change "
                 "and delete files, and use the internet. Allow them only when you trust where they come from.")

    def _tell_ready(self, path: str) -> None:
        plugin = self.at(path)
        if plugin is None:
            return
        if plugin.state == plugins.EMPTY:
            notify(self.window, L("There is no effect in “{name}”.", name=os.path.basename(path)), kind="warning")
        if plugin.state == plugins.READY:
            if plugin.filters:
                notify(self.window, L("“{name}” is in the menus now.", name=plugin.name), kind="success")
            self._tell_formats([plugin])
        elif plugin.state == plugins.BROKEN:
            notify(self.window, L("The plugin “{name}” does not work: {reason}", name=plugin.name, reason=self.problem(plugin)), kind="error")

    def _tell_formats(self, some: list) -> None:
        kinds = file_plugins.endings([form for plugin in some for form in plugin.formats])
        if kinds:
            notify(self.window, L("Files of these kinds work now: {kinds}.", kinds=_few(kinds, 12)), kind="success")

    def _write(self, name: str, text: str) -> str:
        os.makedirs(self.folder, exist_ok=True)
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path

    def write_guide(self) -> str:
        text, path = guide(FILTERS), os.path.join(self.folder, "GUIDE.txt")
        try:
            with open(path, encoding="utf-8") as f:
                if f.read() == text:
                    return path
        except OSError:
            pass
        return self._write("GUIDE.txt", text)

    def create(self, number: int) -> None:
        _label, name, text = EXAMPLES[number]
        stem, ext = os.path.splitext(name)
        there = {os.path.splitext(n)[0].lower() for n in os.listdir(self.folder)} if os.path.isdir(self.folder) else set()
        count = 1
        while (stem if count == 1 else f"{stem}_{count}") in there:
            count += 1
        if count > 1:
            text = re.sub(r'("name": ")([^"]*)"', rf'\g<1>\g<2> {count}"', text, count=1)
            stem = f"{stem}_{count}"
        path = self._write(stem + ext, text)
        self.write_guide()
        plugin = next(p for p in plugins.find(self.folder) if p.path == path)
        if plugin.kind == plugins.PYTHON:
            self.allow(plugin, True, lambda: self._tell_ready(path))
        else:
            self.load(lambda: self._tell_ready(path))

    def add(self, parent: QWidget, paths: list) -> None:
        room, loose = tempfile.mkdtemp(prefix="beamskin_add_"), L("Added files")
        try:
            def work(progress, cancelled):
                found = adding.sort_out(paths, room, cancelled)
                there = [place for _path, place in found.hosted if os.path.exists(os.path.join(self.folder, place))]
                counts, failed = adding.take_presets(found, loose, progress, cancelled)
                return found, counts, failed, there
            found, counts, failed, there = self.window.run_blocking(work, L("Adding"), parent)
            if there and ask_choice(parent, L("Replace what is there?"), L("There are plugins with these names already: {names}.",
                                                                         names=_few([os.path.splitext(os.path.basename(p))[0] for p in there])),
                                    [("yes", L("Replace"))], cancel_text=L("Cancel")) is None:
                found.copies, found.hosted = [], []
            if found.copies:
                self.hosts.close()
                self.window.run_blocking(lambda progress, _c: adding.put(found, self.folder, progress) or True, L("Adding"), parent)
            if counts:
                notify(self.window, L("Added: {parts}.", parts=amounts(counts)), kind="success")
                self.window.presets_changed(counts)
            for path in found.own:
                self._add_own(parent, path)
            self._tell_cannot([*found.cannot, *failed], found.empty)
            if found.hosted:
                self._added([os.path.join(self.folder, place) for _kind, place in found.hosted], parent)
        except Cancelled:
            pass
        except OSError as e:
            print(f"[WARNING] skin_maker: adding: {type(e).__name__}: {e}")
            notify(self.window, L("It could not be added.") + " " + describe(e), kind="error")
        finally:
            shutil.rmtree(room, ignore_errors=True)

    def _tell_cannot(self, some: list, empty: list) -> None:
        words = {"kind": L("Plugins of this kind only work in Photoshop itself. Most kinds of pictures open here without a plugin."),
                 "installer": L("It is a program that installs something. Look for the plugin itself: a .dll, .8bf or .zip file."),
                 "dll": L("It is no plugin for Paint.NET."), "system": L("It was made for another kind of computer."),
                 "scripts": L("It is locked with Adobe’s own encoding (JSXBIN), which only Photoshop can read. Ask its author for the .jsx file."),
                 "packed": L("Unpack it first, then add the folder."), "damaged": L("It is damaged, or there is nothing in it that can be used."),
                 "unknown": L("The Skin Maker cannot use files of this kind.")}
        for why in dict.fromkeys(why for _name, why in some):
            names = [name for name, w in some if w == why]
            notify(self.window, L("“{name}” could not be added.", name=_few(names)) + " " + words.get(why, why), kind="warning")
        if empty:
            notify(self.window, L("There is nothing in “{name}” that can be added.", name=_few(empty)), kind="warning")

    def _added(self, paths: list, parent: QWidget) -> None:
        new = [os.path.normcase(os.path.abspath(path)) for path in paths]
        some = sorted((p for p in [*plugins.find_hosted(self.folder), *finding.find(self.folder)] if os.path.normcase(os.path.abspath(p.path)) in new),
                      key=lambda p: new.index(os.path.normcase(os.path.abspath(p.path))))
        if not some:
            return
        names, programs_ = _few([p.name for p in some]), [p for p in some if p.kind in hosting.NAMES or p.kind in finding.ASKING_KINDS]
        if programs_ and ask_choice(parent if parent.isVisible() else self.window, L("Allow “{name}”?", name=_few([p.name for p in programs_])), self._warning(programs_), [("yes", L("Allow"))],
                      kind="warning", cancel_text=L("Not now")) is None:
            self.load()
            return
        if programs_:
            self._note(programs_)
        if os.name != "nt" and wine.find() and not wine.ready() and any(p.kind in hosting.NAMES for p in some):
            notify(self.window, L("Setting up Wine for plugins. This takes up to a minute and happens only once."), kind="info")
        elif any(p.kind == hosting.PAINTNET for p in some) and not hosting.ready():
            notify(self.window, L("The Skin Maker is getting ready for plugins of Paint.NET. This takes a few seconds and happens only once."), kind="info")
        elif any(p.kind == finding.GIMP_PROGRAM and gimp_program.there(p.path) for p in some):
            notify(self.window, L("GIMP is looking at its new plug-ins in the background. This can take a few seconds."), kind="info")

        def tell():
            now = [p for p in (self.at(plugin.path) for plugin in some) if p is not None]
            ready = [f.label for p in now if p.state == plugins.READY for f in p.filters]
            if ready:
                notify(self.window, L("“{name}” is in the menus now.", name=ready[0]) if len(ready) == 1 else L(
                    "{count} effects are in the menus now.", count=len(ready)), kind="success")
            self._tell_formats([p for p in now if p.state == plugins.READY])
            for p in now:
                if p.state == plugins.BROKEN or p.state == plugins.EMPTY and len(some) == 1:
                    self._tell_ready(p.path)
            if not ready and len(some) > 1 and all(p.state == plugins.EMPTY for p in now):
                notify(self.window, L("There is no effect in “{name}”.", name=names), kind="warning")
        self.load(tell)

    def take_paintnet(self, parent: QWidget) -> None:
        self.add(parent, programs.paintnet_plugins())

    def _add_own(self, parent: QWidget, path: str) -> None:
        name = os.path.basename(os.path.normpath(path))
        stem, ext = os.path.splitext(name)
        ext, made, target = ext.lower(), None, os.path.join(self.folder, name)
        same = os.path.normcase(os.path.abspath(path)) == os.path.normcase(target)
        try:
            if os.path.isdir(path):
                data = None
            else:
                with open(path, "rb") as f:
                    data = f.read(4 << 20)
                if ext == ".cs":
                    from core.skin_maker import codelab
                    made = codelab.convert(data.decode("utf-8-sig", "replace"), stem)
                    name, data = codelab.file_name(stem), made.encode()
                    target = os.path.join(self.folder, name)
            if os.path.exists(target) and not same and ask_choice(parent, L("Replace “{name}”?", name=name), L("There is a plugin with this file name already."),
                                                                  [("yes", L("Replace"))], cancel_text=L("Cancel")) is None:
                return
            os.makedirs(self.folder, exist_ok=True)
            if data is None:
                if not same:
                    shutil.copytree(path, target, dirs_exist_ok=True)
            else:
                with open(target, "wb") as f:
                    f.write(data)
        except Exception as e:
            text = str(e) if type(e).__name__ in ("NotPossible", "ValueError") else describe(e)
            notify(self.window, L("“{name}” could not be added.", name=os.path.basename(path)) + " " + text, kind="error")
            return
        plugin = next((p for p in plugins.find(self.folder) if p.path == target), None)
        if made is not None and plugin is not None:
            self.allow(plugin, False, lambda: self._tell_ready(target))
            return

        def look():
            found = self.at(target)
            if found is not None and found.state == plugins.ASKING:
                self.ask(parent if parent.isVisible() else self.window, found)
            else:
                self._tell_ready(target)
        self.load(look)

    def choose(self, parent: QWidget, folder: bool = False) -> None:
        start = self.store.get("plugins_from", "")
        if folder:
            path = QFileDialog.getExistingDirectory(parent, L("Add a folder"), start)
            paths = [path] if path else []
        else:
            every = " ".join(f"*{ext}" for ext in sorted(adding.USED))
            paths, _kind = QFileDialog.getOpenFileNames(parent, L("Add plugins and presets"), start, L("Plugins and presets") + f" ({every});;" + L("All files") + " (*)")
        if paths:
            self.store.set("plugins_from", os.path.dirname(paths[0]))
            self.add(parent, paths)

    def take_gimp(self, parent: QWidget, page: str = PRESETS) -> None:
        if page == OWN:
            self.add(parent, programs.gimp_plugins())
            return
        folders = [os.path.join(place, sub) for place in programs.gimp_data() for sub in ("brushes", "patterns", "gradients", "palettes")]
        self.add(parent, [path for path in folders if os.path.isdir(path)])

    def remove(self, parent: QWidget, plugin) -> None:
        if ask_choice(parent, L("Remove “{name}”?", name=plugin.name), L("It goes to the recycle bin: {path}", path=plugin.path),
                      [("yes", L("Remove"))], cancel_text=L("Cancel")) is None:
            return
        self.hosts.forget(plugin.kind)
        if not QFile(self._all_of(plugin)).moveToTrash():
            notify(self.window, L("“{name}” could not be removed.", name=plugin.name), kind="error")
        self.load()

    def _all_of(self, plugin) -> str:
        folder = os.path.dirname(plugin.path)
        if plugin.kind != finding.GIMP_PROGRAM or os.path.normcase(os.path.dirname(folder)) != os.path.normcase(os.path.join(os.path.abspath(self.folder), "GIMP")):
            return plugin.path
        others = [path for path, _kind in finding.files(self.folder) if path != plugin.path and os.path.normcase(path).startswith(os.path.normcase(folder) + os.sep)]
        return plugin.path if others else folder

    def remove_set(self, parent: QWidget, one) -> bool:
        if ask_choice(parent, L("Remove “{name}”?", name=one.name), L("It goes to the recycle bin: {path}", path=one.path), [("yes", L("Remove"))],
                      cancel_text=L("Cancel")) is None:
            return False
        presets.remove(one)
        self.window.presets_changed({one.kind: 0})
        return True

    def open_folder(self, page: str = "") -> None:
        self.write_guide()
        folder = presets.folder if page == PRESETS else self.folder
        os.makedirs(folder, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def open_guide(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.write_guide()))

    @staticmethod
    def show_file(plugin) -> None:
        if os.name == "nt":
            subprocess.Popen(["explorer", "/select,", os.path.normpath(plugin.path)])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(plugin.path)))

    def examples_menu(self, menu: QMenu) -> QMenu:
        for i, (label, _file, _text) in enumerate(EXAMPLES):
            menu.addAction(L(label), lambda n=i: self.create(n))
        return menu


def hosted_files(folder: str) -> list:
    endings = (".dll", ".cs", ".8bf", ".dlc", ".py", ".jsxinc", ".html", ".json", ".xml", *finding.ENDINGS)
    return [os.path.join(root, name) for kind in PROGRAMS for root, _dirs, names in os.walk(os.path.join(folder, kind))
            for name in sorted(names) if name.lower().endswith(endings)]


def _few(names: list, most: int = 4) -> str:
    names = list(dict.fromkeys(names))
    return ", ".join(names[:most]) + (" ..." if len(names) > most else "")


PROGRAMS = tuple(dict.fromkeys([*hosting.NAMES.values(), *finding.FOLDERS.values()]))


@sound
class _Drop(QFrame):

    def __init__(self, found: Plugins, dialog):
        super().__init__()
        self.plugins, self.dialog = found, dialog
        self.setAcceptDrops(True)
        self.setObjectName("drop")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 12, 12, 12)
        row.setSpacing(12)
        sign = QLabel()
        sign.setPixmap(pixmap("add", COLORS["accent"], 26))
        row.addWidget(sign)
        column = QVBoxLayout()
        column.setSpacing(2)
        title = QLabel(L("Drop plugins and presets here"))
        title.setStyleSheet("font-weight:700;")
        column.addWidget(title)
        text = dim_label(L("Plugins for Paint.NET (.dll, .cs) and Photoshop (.8bf), scripts, actions and panels of Photoshop (.jsx, .psjs, .atn, .ccx, .zxp), scripts (.scm, .py) and compiled plug-ins of GIMP, and brushes, "
                           "patterns, gradients, colors and styles of all three: as files, folders or .zip files."))
        text.setWordWrap(True)
        column.addWidget(text)
        row.addLayout(column, 1)
        for text, folder in ((L("Choose files..."), False), (L("Choose a folder..."), True)):
            button = QPushButton(text)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _c=False, f=folder: found.choose(dialog, f))
            row.addWidget(button)
        self._mark(False)

    def _mark(self, over: bool) -> None:
        color = COLORS["accent"] if over else COLORS["border"]
        self.setStyleSheet(f"QFrame#drop{{background:{COLORS['card_bg']};border:2px dashed {color};border-radius:10px;}}")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self._mark(True)

    def dragLeaveEvent(self, _event):
        self._mark(False)

    def dropEvent(self, event):
        self._mark(False)
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        event.acceptProposedAction()
        QTimer.singleShot(0, self.dialog, lambda: self.plugins.add(self.dialog, paths))


@sound
class PluginsDialog(Sheet):

    def __init__(self, window: QWidget, found: Plugins, page: str = ""):
        super().__init__(window, L("Plugins and presets"), L("Close"), 860)
        self.plugins = found
        self.footer.itemAt(0).widget().hide()
        self.rows.addWidget(_Drop(found, self))
        tabs = QHBoxLayout()
        tabs.setSpacing(4)
        self._tabs = QButtonGroup(self)
        self._tabs.setExclusive(True)
        self.page = page or OWN
        for i, (key, name) in enumerate(((OWN, L("Plugins")), (PRESETS, L("Brushes and presets")))):
            button = QPushButton(name)
            button.setCheckable(True)
            button.setAutoDefault(False)
            button.setProperty("page", key)
            button.setChecked(key == self.page)
            button.setStyleSheet(f"QPushButton:checked{{background:{COLORS['accent']};color:{COLORS['accent_text']};}}")
            button.clicked.connect(lambda _c=False, k=key: self._turn(k))
            self._tabs.addButton(button, i)
            tabs.addWidget(button)
        tabs.addStretch(1)
        self.rows.addLayout(tabs)
        self.state = QLabel()
        self.state.setWordWrap(True)
        self.state.setTextFormat(Qt.TextFormat.PlainText)
        self.rows.addWidget(self.state)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFixedHeight(330)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rows.addWidget(self.scroll)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.new = QPushButton(L("New plugin"))
        self.new.setMenu(found.examples_menu(QMenu(self.new)))
        self.paintnet = QPushButton(L("Take over the plugins of my Paint.NET"))
        self.paintnet.setToolTip(L("They are copied, and work here without Paint.NET"))
        self.paintnet.clicked.connect(lambda: found.take_paintnet(self))
        self.gimp = QPushButton()
        self.gimp.clicked.connect(lambda: found.take_gimp(self, self.page))
        self.guide = QPushButton(L("How to make a plugin"))
        self.guide.clicked.connect(lambda: found.open_guide())
        folder, again = QPushButton(L("Open the folder")), QPushButton(L("Reload"))
        folder.clicked.connect(lambda: found.open_folder(self.page))
        again.clicked.connect(lambda: found.load())
        others = QHBoxLayout()
        others.setSpacing(6)
        for line, buttons in ((others, (self.paintnet, self.gimp)), (row, (self.new, folder, self.guide, again))):
            for button in buttons:
                button.setAutoDefault(False)
                line.addWidget(button)
            line.addStretch(1)
            self.rows.addLayout(line)
        self.finish()
        found.changed.connect(self._fill)
        self._fill()

    def _turn(self, page: str) -> None:
        self.page = page
        self._fill()

    def _fill(self) -> None:
        page, found = self.page, self.plugins
        for button in self._tabs.buttons():
            button.setChecked(button.property("page") == page)
        self.new.setVisible(page == OWN)
        self.guide.setVisible(page == OWN)
        self.gimp.setVisible(bool(programs.gimp_data() if page == PRESETS else programs.gimp_plugins()))
        self.gimp.setText(L("Take over what my GIMP has") if page == PRESETS else L("Take over the plug-ins of my GIMP"))
        self.gimp.setToolTip(L("Its brushes, patterns, gradients and palettes") if page == PRESETS else L("The plug-ins and scripts you have added there. They are copied."))
        self.paintnet.setVisible(page == OWN and bool(programs.paintnet_plugins()))
        self.state.setText(L("Effects, adjustments and scripts for the menus. They work here without Paint.NET and Photoshop. Compiled plug-ins of GIMP need "
                             "GIMP on this computer. Plugins that are programs themselves need your permission.") if page == OWN else
                           L("They are in the panels and in the lists of the tools."))
        self.state.setStyleSheet(f"color:{COLORS['text_secondary']};")
        host = QWidget()
        column = QVBoxLayout(host)
        column.setContentsMargins(0, 0, 6, 0)
        column.setSpacing(6)
        if page == PRESETS:
            rows = [self._set_row(one) for kind in presets.KINDS for one in presets.listed(kind)]
        else:
            rows = [self._row(p) for p in found.found]
        if found.busy and page != PRESETS:
            wait = dim_label(L("Looking at the plugins..."))
            wait.setAlignment(Qt.AlignmentFlag.AlignCenter)
            column.addWidget(wait)
        for row in rows:
            column.addWidget(row)
        if not rows and not found.busy:
            empty = dim_label(L("There are no plugins yet. “New plugin” makes one from an example that you can change.") if page == OWN else
                              L("There is nothing here yet. Drop files above to add them."))
            empty.setWordWrap(True)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            column.addStretch(1)
            column.addWidget(empty)
        column.addStretch(1)
        self.scroll.setWidget(host)

    def _entry(self, sign: str, bright: bool, title: str, texts: list) -> tuple:
        card = QFrame()
        card.setObjectName("plugin")
        card.setStyleSheet(f"QFrame#plugin{{background:{COLORS['card_bg']};border:1px solid {COLORS['border']};border-radius:8px;}}")
        row = QHBoxLayout(card)
        row.setContentsMargins(10, 8, 8, 8)
        row.setSpacing(10)
        picture = QLabel()
        picture.setPixmap(pixmap(sign, COLORS["accent"] if bright else COLORS["text_muted"], 22))
        row.addWidget(picture, 0, Qt.AlignmentFlag.AlignTop)
        column = QVBoxLayout()
        column.setSpacing(2)
        name = QLabel(title)
        name.setTextFormat(Qt.TextFormat.PlainText)
        name.setStyleSheet("font-weight:700;")
        column.addWidget(name)
        for text, color in texts:
            if text:
                label = dim_label(text)
                label.setTextFormat(Qt.TextFormat.PlainText)
                label.setWordWrap(True)
                if color:
                    label.setStyleSheet(f"color:{color};")
                column.addWidget(label)
        row.addLayout(column, 1)
        return card, row

    def _set_row(self, one) -> QWidget:
        signs = {presets.BRUSHES: "brush", presets.PATTERNS: "patterns", presets.GRADIENTS: "gradient", presets.SWATCHES: "palette",
                 presets.STYLES: "style", presets.SHAPES: "shape", presets.CURVES: "adj_curves", presets.LEVELS: "adj_levels", presets.TABLES: "adj_color_lookup"}
        card, row = self._entry(_known_sign(signs.get(one.kind, "")), True, one.name, [(amounts({one.kind: len(one.items)}), COLORS["text_muted"])])

        def away():
            if self.plugins.remove_set(self, one):
                self._fill()
        row.addWidget(tool_button("delete", L("Remove"), lambda _c=False: away(), size=16), 0, Qt.AlignmentFlag.AlignTop)
        return card

    def _row(self, plugin) -> QWidget:
        ready = plugin.state == plugins.READY
        parts = [os.path.basename(plugin.path)]
        if plugin.author:
            parts.append(L("Plugin by {name}", name=plugin.author))
        program = hosting.NAMES.get(plugin.kind) or finding.FOLDERS.get(plugin.kind)
        if program:
            parts.append(L("for {program}", program=program))
        elif ready:
            parts.append((L("Adjustments") if plugin.adjustment else L("Effects")) + (f" › {plugin.menu}" if plugin.menu else ""))
        problem = self.plugins.problem(plugin) if plugin.state == plugins.BROKEN else L("Not allowed yet: it does not run.") if (
            plugin.state == plugins.ASKING) else ""
        card, row = self._entry("plugin", ready, f"{plugin.name}  {plugin.version}".rstrip(),
                               [(plugin.about, ""), (self._kinds(plugin), ""), ("  ·  ".join(parts), COLORS["text_muted"]), (problem, COLORS["warning"])])
        if ready and plugin.kind in hosting.NAMES and plugin.filters and plugin.filters[0].host.get("icon"):
            row.itemAt(0).widget().setPixmap(self.plugins.window.actions[plugin.filters[0].id].icon().pixmap(22, 22))
        if plugin.state == plugins.ASKING:
            button = QPushButton(L("Allow..."))
            button.setAutoDefault(False)
            button.clicked.connect(lambda _c=False: self.plugins.ask(self, plugin))
            row.addWidget(button, 0, Qt.AlignmentFlag.AlignTop)
        for sign, text, run in (("open", L("Show the file"), lambda: self.plugins.show_file(plugin)),
                                ("delete", L("Remove"), lambda: self.plugins.remove(self, plugin))):
            row.addWidget(tool_button(sign, text, lambda _c=False, go=run: go(), size=16), 0, Qt.AlignmentFlag.AlignTop)
        return card


    @staticmethod
    def _kinds(plugin) -> str:
        load, save = (", ".join(dict.fromkeys(e for form in plugin.formats for e in getattr(form, key))) for key in ("load", "save"))
        return "  ·  ".join(text for text in (L("Opens {kinds}", kinds=load) if load else "", L("Saves {kinds}", kinds=save) if save else "") if text)


def _known_sign(name: str) -> str:
    from gui.skin_maker.kit import _ICONS
    return name if name in _ICONS else "add"
