from __future__ import annotations

import json
import os
import shutil
import time
import traceback
from typing import Optional

from PySide6.QtCore    import QAbstractListModel, QEvent, QItemSelection, QItemSelectionModel, QModelIndex, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui     import QColor, QFont, QImageReader, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QLineEdit, QListView, QPlainTextEdit,
    QProgressBar, QSizePolicy, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget,
)

from core import testing
from core.testing import game as games
from core.testing import mods, skins
from core.testing import store as states
from core.testing.run import Run
from gui.state import state
from gui.tabs.add_vehicles_tab import _button, _button_qss, _dress, _entry_qss, _frame_qss, _holder, _link_qss, _text
from gui.tabs.car_list import _get_default_image, _get_rebadge_images
from gui.tabs.settings_tab import _Choice, _choice_qss
from gui.theme import COLORS
from gui.widgets import ElidedLabel

_COLOR = {states.NEW: "text_muted", states.CHANGED: "warning", states.LOOK: "accent", states.PROBLEM: "error",
          states.WRONG: "error", states.RIGHT: "success", states.NONE: "text_muted"}
_SIGN = {states.NEW: "", states.CHANGED: "\u21bb", states.LOOK: "?", states.PROBLEM: "!", states.WRONG: "\u2715",
         states.RIGHT: "\u2713", states.NONE: "\u2013"}
_VIEWS = (
    ("all",      "All",         tuple(states.TITLES)),
    ("look",     "To look at",  (states.LOOK,)),
    ("problems", "Problems",    (states.PROBLEM, states.WRONG)),
    ("untested", "Not tested",  (states.NEW, states.CHANGED)),
    ("right",    "Right",       (states.RIGHT,)),
)
_TEST_SKINS, _PROJECT, _PROJECT_EVERYWHERE = range(3)
_PICTURE = QSize(224, 126)


def _time(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60} min {seconds % 60:02d} s" if seconds >= 60 else f"{seconds} s"


def _skins(count: int) -> str:
    return f"{count} skin" if count == 1 else f"{count} skins"


class _Model(QAbstractListModel):
    def __init__(self, page: "TestingTab"):
        super().__init__(page)
        self._page = page
        self.keys: list = []

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.keys)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or index.row() >= len(self.keys):
            return None
        if role in (Qt.DisplayRole, Qt.AccessibleTextRole):
            item = self._page.items.get(self.keys[index.row()])
            return f"{item.body.name}, {item.title}" if item else ""
        return None

    def show(self, keys: list) -> None:
        self.beginResetModel()
        self.keys = list(keys)
        self.endResetModel()

    def renew(self, key: str) -> None:
        if key in self.keys:
            index = self.index(self.keys.index(key))
            self.dataChanged.emit(index, index)


class _Tile(QStyledItemDelegate):

    def __init__(self, page: "TestingTab"):
        super().__init__(page)
        self._page = page

    def sizeHint(self, _option, _index) -> QSize:
        return QSize(_PICTURE.width() + 14, _PICTURE.height() + 58)

    def paint(self, painter, option, index) -> None:
        try:
            self._paint(painter, option, index)
        except Exception as e:
            print(f"[WARNING] testing page: {type(e).__name__}: {e}")

    def _paint(self, painter, option, index) -> None:
        page = self._page
        key = page.model.keys[index.row()]
        item, known = page.items[key], page.store.state(key)
        chosen = bool(option.state & QStyle.State_Selected)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        card = QRectF(option.rect).adjusted(3.5, 3.5, -3.5, -3.5)
        over = chosen or bool(option.state & QStyle.State_MouseOver)
        painter.setPen(QPen(QColor(COLORS["accent" if chosen else "border"]), 2 if chosen else 1))
        painter.setBrush(QColor(COLORS["card_hover" if over else "card_bg"]))
        painter.drawRoundedRect(card, 8, 8)

        area = QRect(int(card.x()) + 4, int(card.y()) + 4, _PICTURE.width(), _PICTURE.height())
        picture, real = page.small_picture(key)
        if picture is not None:
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(area), 6, 6)
            painter.setClipPath(clip)
            painter.setOpacity(1.0 if real and not page.store.outdated(key) else 0.28)
            size = picture.size() / picture.devicePixelRatio()
            painter.drawPixmap(area.x() + (area.width() - size.width()) // 2, area.y() + (area.height() - size.height()) // 2, picture)
            painter.setOpacity(1.0)
            painter.setClipping(False)

        color = QColor(COLORS[_COLOR[known]])
        sign = QRectF(area.right() - 25, area.y() + 6, 20, 20)
        if _SIGN[known]:
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(sign)
            painter.setPen(QColor(COLORS["accent_text"] if known != states.PROBLEM else "#ffffff"))
            painter.setFont(self._font(option, 12, True))
            painter.drawText(sign, Qt.AlignCenter, _SIGN[known])

        painter.setPen(QColor(COLORS["text"]))
        painter.setFont(self._font(option, 12, True))
        line = QRect(area.x() + 4, area.bottom() + 5, area.width() - 8, 19)
        painter.drawText(line, Qt.AlignVCenter | Qt.AlignLeft, painter.fontMetrics().elidedText(item.body.name, Qt.ElideRight, line.width()))
        line.translate(0, 18)
        painter.setFont(self._font(option, 11, False))
        painter.setPen(QColor(COLORS["text_secondary"]))
        painter.drawText(line, Qt.AlignVCenter | Qt.AlignLeft, item.title)
        painter.setPen(color)
        painter.drawText(line, Qt.AlignVCenter | Qt.AlignRight, states.TITLES[known])
        painter.restore()

    @staticmethod
    def _font(option, pixels: int, bold: bool) -> QFont:
        font = QFont(option.font)
        font.setPixelSize(pixels)
        font.setBold(bold)
        return font


class _Shot(QWidget):

    def __init__(self, title: str):
        super().__init__()
        self._title, self._path, self._picture, self._note = title, "", None, ""
        self.setMinimumHeight(110)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def show_file(self, path: str, note: str = "") -> None:
        self._path, self._note = path, note
        self._picture = QPixmap(path) if path else None
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(460, 259)

    def paintEvent(self, _event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            has = self._picture is not None and not self._picture.isNull()
            size = (self._picture.size() if has else QSize(16, 9)).scaled(self.size(), Qt.KeepAspectRatio)
            area = QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2, size.width(), size.height())
            path = QPainterPath()
            path.addRoundedRect(area, 7, 7)
            p.setClipPath(path)
            p.fillRect(area, QColor("#2b2b2b"))
            if has:
                p.drawPixmap(area, self._picture, QRectF(self._picture.rect()))
            font = QFont(self.font())
            font.setPixelSize(11)
            p.setFont(font)
            p.setPen(QColor("#b0b0b0"))
            p.drawText(area.adjusted(10, 7, -10, -7), Qt.AlignTop | Qt.AlignLeft, self._title + (f" \u2013 {self._note}" if self._note else ""))
            if not has:
                p.drawText(area, Qt.AlignCenter, "No picture yet")


class _Viewer(QFrame):

    def __init__(self, page: "TestingTab"):
        super().__init__()
        self.setObjectName("ttViewer")
        self.setFixedWidth(470)
        self._page, self._key = page, ""
        col = QVBoxLayout(self)
        col.setContentsMargins(12, 10, 12, 12)
        col.setSpacing(7)
        head = QHBoxLayout()
        self._name, self._state = ElidedLabel(""), QLabel()
        head.addWidget(self._name, 1)
        head.addWidget(self._state)
        col.addLayout(head)
        self._right = QLabel()
        self._right.setWordWrap(True)
        col.addWidget(self._right)
        self._shots = {"front": _Shot("Front"), "back": _Shot("Back")}
        for shot in self._shots.values():
            col.addWidget(shot, 1)
        self._problems = QPlainTextEdit()
        self._problems.setReadOnly(True)
        self._problems.setMaximumHeight(96)
        col.addWidget(self._problems)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.right_btn = _button(lambda: page.say(True), 38)
        self.wrong_btn = _button(lambda: page.say(False), 38)
        self._before_btn = _button(lambda: None, 38)
        self._before_btn.pressed.connect(lambda: self._show_pictures(True))
        self._before_btn.released.connect(lambda: self._show_pictures(False))
        for btn in (self.right_btn, self.wrong_btn):
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            row.addWidget(btn, 1)
        row.addWidget(self._before_btn)
        col.addLayout(row)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.again_btn = _button(page.test_selected, 32)
        self.game_btn = _button(page.show_in_game, 32)
        for btn in (self.again_btn, self.game_btn):
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            row.addWidget(btn, 1)
        col.addLayout(row)

    def dress(self) -> None:
        _dress(self, _frame_qss("ttViewer"))
        _text(self._name, "text", 15, True)
        _text(self._right, "text_secondary", 12)
        _text(self._state, "text_secondary", 12, True)
        _dress(self._problems, f"QPlainTextEdit {{ background:{COLORS['frame_bg']}; color:{COLORS['text']}; border:1px solid {COLORS['border']};"
                               f" border-radius:7px; padding:3px 5px; font-size:12px; }}")
        _dress(self.right_btn, _button_qss("primary"))
        for btn in (self.wrong_btn, self._before_btn, self.again_btn, self.game_btn):
            _dress(btn, _button_qss("plain"))
        self._before_btn.setText("Hold: before")
        self._before_btn.setToolTip("Shows the pictures that were right the last time, as long as you hold it.")
        self.show_skin(self._key)

    def show_skin(self, key: str) -> None:
        page, store = self._page, self._page.store
        self._key = key
        item, chosen, busy = page.items.get(key), page.selected(), page.busy
        many = len(chosen)
        self.right_btn.setText("Right (R)" if many < 2 else f"{many} are right (R)")
        self.wrong_btn.setText("Wrong (W)" if many < 2 else f"{many} are wrong (W)")
        self.again_btn.setText("Test it again" if many < 2 else f"Test {many} again")
        self.game_btn.setText("Show it in the game" if many < 2 else f"Show {many} in the game")
        judged = any(store.pictures(one) and not store.outdated(one) for one in chosen)
        self.right_btn.setEnabled(judged)
        self.wrong_btn.setEnabled(judged)
        self.again_btn.setEnabled(bool(chosen) and not busy)
        self.game_btn.setEnabled(bool(chosen) and not busy)
        if item is None:
            self._name.setText("Click a skin to see it large")
            self._state.clear()
            self._right.clear()
            self._problems.hide()
            self._before_btn.hide()
            for shot in self._shots.values():
                shot.show_file("")
            return
        known = store.state(key)
        self._name.setText(f"{item.body.name} \u2013 {item.title}")
        self._state.setText(states.TITLES[known])
        _text(self._state, _COLOR[known] if known not in (states.NEW, states.NONE) else "text_secondary", 12, True)
        kind = skins.BY_KEY.get(item.kind)
        self._right.setText(kind.right if kind else "The skin as it is in your project.")
        problems = [item.not_for_it] if item.not_for_it else store.problems(key)
        text = "\n".join(problems)
        if self._problems.toPlainText() != text:
            self._problems.setPlainText(text)
        self._problems.setVisible(bool(text))
        self._before_btn.setVisible(bool(store.pictures(key, True)))
        self._show_pictures(False)

    def _show_pictures(self, before: bool) -> None:
        store = self._page.store
        found = store.pictures(self._key, before)
        note = "as it was right" if before else "of an older test" if store.outdated(self._key) else ""
        for name, shot in self._shots.items():
            shot.show_file(found.get(name, ""), note)


class TestingTab(QWidget):
    def __init__(self, parent: Optional[QWidget] = None, notification_callback=None, **_kwargs):
        super().__init__(parent)
        self._notify = notification_callback or (lambda text, kind="info", duration=3000: print(f"[{kind.upper()}] {text}"))
        self.store, self.game, self.second = states.Store(), games.Game(), games.Game("second")
        self.items: dict = {}
        self.run: Optional[Run] = None
        self._view, self._small, self._result = "all", {}, ""
        self._game_since, self._looking, self._said = 0.0, False, {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_top())
        body = _holder()
        col = QVBoxLayout(body)
        col.setContentsMargins(20, 14, 20, 16)
        col.setSpacing(10)
        col.addWidget(self._build_controls())
        col.addLayout(self._build_views())
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(self._build_list(), 1)
        self.viewer = _Viewer(self)
        row.addWidget(self.viewer)
        col.addLayout(row, 1)
        outer.addWidget(body, 1)

        for key, run in (("R", lambda: self.say(True)), ("W", lambda: self.say(False))):
            QShortcut(QKeySequence(key), self, run, context=Qt.WidgetWithChildrenShortcut)
        self._timer = QTimer(self)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self._tick)
        QApplication.instance().aboutToQuit.connect(self.close_game)
        self.reload()
        self.refresh_ui()

    def _build_top(self) -> QFrame:
        self._topbar = QFrame()
        self._topbar.setObjectName("ttTopbar")
        self._topbar.setFixedHeight(60)
        row = QHBoxLayout(self._topbar)
        row.setContentsMargins(20, 0, 20, 0)
        row.setSpacing(16)
        self._title, self._about = QLabel(), ElidedLabel("")
        self._copy_btn = _button(self.copy_summary, 30)
        self._open_btn = _button(self.open_as_project, 30)
        self._delete_btn = _button(self.delete_files, 30)
        row.addWidget(self._title)
        row.addWidget(self._about, 1)
        for btn in (self._copy_btn, self._open_btn, self._delete_btn):
            row.addWidget(btn)
        return self._topbar

    def _build_controls(self) -> QFrame:
        self._controls = QFrame()
        self._controls.setObjectName("ttControls")
        col = QVBoxLayout(self._controls)
        col.setContentsMargins(12, 10, 12, 10)
        col.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(8)
        self._source, self._kind, self._origin = _Choice(), _Choice(), _Choice()
        self._source.addItems(["Test skins, made by the app", "The open project", "The open project, on every vehicle"])
        self._kind.addItem("Every kind of skin", "")
        for kind in skins.KINDS:
            self._kind.addItem(f"Only: {kind.title}", kind.key)
        self._origin.addItems(["All vehicles", "Only the game\u2019s vehicles", "Only added vehicles"])
        for choice in (self._source, self._kind, self._origin):
            choice.setFixedHeight(36)
            choice.currentIndexChanged.connect(lambda _i: self.reload())
            row.addWidget(choice)
        row.addStretch(1)
        self._files_btn = _button(lambda: self.start(only_files=True), 36)
        self._all_btn = _button(lambda: self.start(everything=True), 36)
        self._changed_btn = _button(self.start, 36)
        self._stop_btn = _button(self.stop, 36)
        for btn in (self._files_btn, self._all_btn, self._changed_btn, self._stop_btn):
            row.addWidget(btn)
        col.addLayout(row)
        self._bar = QProgressBar()
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(6)
        self._bar.hide()
        col.addWidget(self._bar)
        self._says = QLabel()
        self._says.setWordWrap(True)
        col.addWidget(self._says)
        return self._controls

    def _build_views(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(6)
        self._view_btns, group = {}, QButtonGroup(self)
        for name, _title, _states in _VIEWS:
            btn = _button(lambda n=name: self.set_view(n), 30)
            btn.setCheckable(True)
            btn.setChecked(name == self._view)
            group.addButton(btn)
            self._view_btns[name] = btn
            row.addWidget(btn)
        self._search = QLineEdit()
        self._search.setFixedHeight(30)
        self._search.setMaximumWidth(260)
        self._search.setClearButtonEnabled(True)
        self._search.setPlaceholderText("Search")
        self._search.textChanged.connect(lambda _t: self.fill())
        row.addStretch(1)
        self._hint = QLabel()
        row.addWidget(self._hint)
        row.addSpacing(6)
        row.addWidget(self._search)
        return row

    def _build_list(self) -> QListView:
        self.model = _Model(self)
        self.list = QListView()
        self.list.setModel(self.model)
        self.list.setItemDelegate(_Tile(self))
        self.list.setViewMode(QListView.IconMode)
        self.list.setResizeMode(QListView.Adjust)
        self.list.setMovement(QListView.Static)
        self.list.setUniformItemSizes(True)
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.setMouseTracking(True)
        self.list.selectionModel().selectionChanged.connect(lambda *_: self._show_current())
        self.list.selectionModel().currentChanged.connect(lambda *_: self._show_current())
        return self.list

    def refresh_ui(self) -> None:
        _dress(self._topbar, f"QFrame#ttTopbar {{ background-color:{COLORS['topbar_bg']}; border:none; border-bottom:1px solid {COLORS['border']}; }}")
        _dress(self._controls, _frame_qss("ttControls"))
        _text(self._title, "text", 18, True).setText("Testing")
        _text(self._about, "text_secondary", 12).setText("Every vehicle with every kind of skin, checked as files and in BeamNG.drive.")
        for btn, text, tip in (
                (self._copy_btn, "Copy the results", "As text: every problem, with what is known about it."),
                (self._open_btn, "Open as a project", "Puts these vehicles and skins on the Project page, to export or change them there."),
                (self._delete_btn, "Delete the test files", "The test mods, textures and the test\u2019s own BeamNG.drive user folder. What was right stays.")):
            _dress(btn, _link_qss())
            btn.setText(text)
            btn.setToolTip(tip)
        for btn, text, kind, tip in (
                (self._files_btn, "Check the files", "plain", "Makes all mods and checks every file in them, without the game."),
                (self._all_btn, "Test everything", "plain", "All skins in the game, also those that were right and have not changed."),
                (self._changed_btn, "Test what changed", "primary",
                 "Makes and checks all mods, and shows only those skins to the game that are new or different from what was right."),
                (self._stop_btn, "Stop", "delete", "")):
            _dress(btn, _button_qss(kind))
            btn.setText(text)
            btn.setToolTip(tip)
        for choice in (self._source, self._kind, self._origin):
            _dress(choice, _choice_qss("QComboBox"))
        for btn in self._view_btns.values():
            _dress(btn, _button_qss("plain"))
        _dress(self._search, _entry_qss(12))
        _text(self._says, "text_secondary", 12)
        _text(self._hint, "text_muted", 11).setText("Arrow keys: next    R: right    W: wrong    Ctrl+A: all")
        _dress(self._bar, f"QProgressBar {{ background:{COLORS['frame_bg']}; border:none; border-radius:3px; }}"
                          f"QProgressBar::chunk {{ background:{COLORS['accent']}; border-radius:3px; }}")
        _dress(self.list, "QListView { background:transparent; border:none; outline:0; }")
        self.viewer.dress()
        self._say_where_we_are()

    def _project(self) -> dict:
        try:
            return json.loads(json.dumps(self.window().tabs.get("generator").project_data))
        except Exception as e:
            print(f"[WARNING] testing page: no project: {type(e).__name__}: {e}")
            return {}

    def reload(self) -> None:
        if self.busy:
            return
        source, found = self._source.currentIndex(), []
        self._kind.setVisible(source == _TEST_SKINS)
        self._origin.setVisible(source != _PROJECT)
        try:
            bodies = [] if source == _PROJECT else skins.bodies()
        except Exception as e:
            traceback.print_exc()
            bodies = []
            self._notify(f"The list of vehicles could not be read. {type(e).__name__}", "error")
        only = self._origin.currentIndex()
        bodies = [body for body in bodies if not only or body.from_mod == (only == 2)]
        if source == _TEST_SKINS:
            kinds = [kind for kind in skins.KINDS if self._kind.currentData() in ("", kind.key)]
            found = [mods.Item(body, kind.key) for body in bodies for kind in kinds]
        else:
            cars = [(skins.Body(car.get("base_carid") or key, car.get("variant_suffix") or "", car.get("display_name") or key,
                                (car.get("base_carid") or key) in state.added_vehicles), car.get("skins") or [])
                    for key, car in (self._project().get("cars") or {}).items()]
            if source == _PROJECT:
                found = [mods.Item(body, f"project:{skin.get('name', '')}", skin) for body, some in cars for skin in some]
            else:
                every = {skin.get("name", ""): skin for _body, some in cars for skin in some}
                found = [mods.Item(body, f"project:{name}", skins.adapted(skin, body)) for body in bodies for name, skin in every.items()]
        self.items = {}
        for item in found:
            self.items.setdefault(item.key, item)
        self._small.clear()
        self.fill()

    def small_picture(self, key: str) -> tuple:
        files = self.store.pictures(key)
        path, body = files.get("front") or next(iter(files.values()), ""), self.items[key].body
        real = bool(path)
        if not real:
            rebadge = _get_rebadge_images(body.carid, body.suffix) if body.suffix else []
            path = rebadge[0][1] if rebadge else _get_default_image(body.carid) or ""
        if not path:
            return None, False
        known = self._small.get(path)
        stamp = os.path.getmtime(path) if real else 0
        if known is None or known[0] != stamp:
            ratio = self.devicePixelRatioF()
            reader = QImageReader(path)
            reader.setScaledSize(reader.size().scaled(_PICTURE * ratio, Qt.KeepAspectRatio))
            picture = QPixmap.fromImageReader(reader)
            picture.setDevicePixelRatio(ratio)
            known = self._small[path] = stamp, picture
        return (None if known[1].isNull() else known[1]), real

    def selected(self) -> list:
        return [self.model.keys[index.row()] for index in sorted(self.list.selectionModel().selectedIndexes(), key=lambda i: i.row())]

    def _current(self) -> str:
        index = self.list.currentIndex()
        return self.model.keys[index.row()] if index.isValid() and index.row() < len(self.model.keys) else ""

    def set_view(self, name: str) -> None:
        self._view = name
        self._view_btns[name].setChecked(True)
        self.fill()

    def fill(self, go_to: str = "") -> None:
        wanted = next(some for name, _title, some in _VIEWS if name == self._view)
        words = self._search.text().casefold().split()
        keys = []
        for key, item in self.items.items():
            if self.store.state(key) in wanted and all(
                    word in f"{item.body.name} {item.body.carid} {item.title}".casefold() for word in words):
                keys.append(key)
        self._count()
        if keys == self.model.keys and not go_to:
            self.list.viewport().update()
            self._show_current()
            return
        chosen, current = [go_to] if go_to else self.selected(), go_to or self._current()
        where = self.list.verticalScrollBar().value()
        self.model.show(keys)
        rows = {key: row for row, key in enumerate(keys)}
        select = QItemSelection()
        for key in chosen:
            if key in rows:
                index = self.model.index(rows[key])
                select.select(index, index)
        model = self.list.selectionModel()
        if current in rows:
            model.setCurrentIndex(self.model.index(rows[current]), QItemSelectionModel.NoUpdate)
        model.select(select, QItemSelectionModel.ClearAndSelect)
        self.list.doItemsLayout()
        self.list.verticalScrollBar().setValue(where)
        if go_to in rows:
            self.list.scrollTo(self.model.index(rows[go_to]))
        self._show_current()

    def _count(self) -> None:
        known = [self.store.state(key) for key in self.items]
        for name, title, some in _VIEWS:
            text = f"{title}  {sum(one in some for one in known)}"
            if self._view_btns[name].text() != text:
                self._view_btns[name].setText(text)

    def _show_current(self) -> None:
        chosen = self.selected()
        current = self._current()
        self.viewer.show_skin(current if current in chosen else chosen[0] if chosen else "")

    def say(self, right: bool) -> None:
        keys = self.selected()
        able = [key for key in keys if self.store.pictures(key) and not self.store.outdated(key)]
        if not able:
            if keys:
                self._notify("There are no pictures of it yet. Test it first.", "info")
            return
        rows = self.model.keys
        after = rows[rows.index(keys[-1]) + 1:] + rows[:rows.index(keys[0])][::-1]
        following = next((key for key in after if key not in able), "")
        self.store.say(able, right)
        self.fill(go_to=following)
        if len(able) < len(keys):
            self._notify(f"{_skins(len(keys) - len(able))} left out: not tested yet.", "info")

    @property
    def busy(self) -> bool:
        return self.run is not None and self.run.running

    def test_selected(self) -> None:
        self.start(keys=self.selected(), everything=True)

    def show_in_game(self) -> None:
        self.start(keys=self.selected(), look=True)

    def start(self, everything: bool = False, only_files: bool = False, keys: Optional[list] = None, look: bool = False) -> None:
        if self.busy:
            return
        if self._source.currentIndex() != _TEST_SKINS:
            self.reload()
        items = [self.items[key] for key in (keys if keys is not None else self.items) if key in self.items]
        if not items:
            self._notify("The open project has no skins." if self._source.currentIndex() else "There is nothing to test.", "info")
            return
        if not only_files:
            try:
                games.executable()
            except games.NoGame as e:
                self._notify(str(e), "error")
                return
            if not self.game.running and games.other_game_running():
                self._notify("BeamNG.drive is open. Close it first: the test starts its own.", "warning")
                return
        self._looking, self._said, self._game_since, self._result = False, {}, 0.0, ""
        self.run = Run(items, self.store, self.game, everything=everything, only_files=only_files, look=look, second=self.second).start()
        self._timer.start()
        self._tick()

    def stop(self) -> None:
        if self.busy:
            self.run.stop()
        elif self._looking:
            self.close_game()
        self._tick()

    def close_game(self) -> None:
        if self.busy:
            self.run.stop()
        self.game.stop()
        self.second.stop()

    def _tick(self) -> None:
        run = self.run
        if run is None:
            self._timer.stop()
            return
        news = set()
        while run.events:
            news.add(run.events.popleft())
        if news:
            if self._view == "all" and not self._search.text():
                for key in news:
                    self.model.renew(key)
                self._count()
                if self._current() in news:
                    self._show_current()
            else:
                self.fill()
        if run.running:
            if run.phase == Run.GAME and not self._game_since:
                self._game_since = time.monotonic()
        elif not self._looking:
            self._finished(run)
        else:
            self._watch_the_game()
        self._say_where_we_are()

    def _finished(self, run: Run) -> None:
        if run.look and not run.error and not run.stopping and self.game.running:
            self._looking = True
            self.fill()
            return
        self._timer.stop()
        known = [self.store.state(item.key) for item in run.items]
        count = {name: sum(one in some for one in known) for name, _title, some in _VIEWS}
        found = ", ".join(f"{count[name]} {title.lower()}" for name, title, _some in _VIEWS if name != "all" and count[name])
        took = _time(time.time() - run.began)
        if run.error:
            self._result = f"{run.error} So far: {found}."
        elif run.look:
            self._result = ""
        else:
            self._result = f"{'Stopped' if run.stopping else 'Finished'} after {took}: {found}."
            if run.game_items and run.unchanged and not run.stopping:
                self._result += f" {_skins(run.unchanged)} did not have to be shown to the game: nothing about them has changed."
            elif not run.game_items and not run.only_files and not run.stopping:
                self._result += " Nothing had to be shown to the game."
        self.fill()
        if run.error:
            self._notify(run.error, "error")
        elif not run.stopping and not run.look:
            self._notify(f"The test is finished: {found}.", "warning" if count["problems"] else "success")
            if not run.only_files and self._view == "all":
                self.set_view("problems" if count["problems"] else "look" if count["look"] else "all")

    def _watch_the_game(self) -> None:
        said = self.game.marks()
        new = {key: word for key, word in said.items() if self._said.get(key) != word and key in self.items}
        if new:
            self._said = said
            for right in (True, False):
                self.store.say([key for key, word in new.items() if (word == "right") == right], right, in_game=True)
            self.fill()
        if not self.game.running:
            self._looking = False
            self._timer.stop()

    def _say_where_we_are(self) -> None:
        run, text, part = self.run, self._result, None
        if self.busy:
            of = f"{run.done} of {run.total}"
            part = run.done / max(1, run.total)
            if run.stopping:
                text = "Stopping\u2026"
            elif run.phase == Run.FILES:
                text = f"Making the mods and checking their files: {of}"
            elif run.phase == Run.STARTING:
                text, part = f"Starting BeamNG.drive for {_skins(run.total)}\u2026", None
            else:
                text = f"In the game: {of}"
                if run.done >= 5 and self._game_since:
                    text += f", about {_time((time.monotonic() - self._game_since) / run.done * (run.total - run.done))} left"
                text += f". The game window{'s' if run.games > 1 else ''} can stay in the background."
        elif self._looking:
            text = "BeamNG.drive is open. The small window in the game goes from one skin to the next, and what you say there counts here."
        elif not text:
            tested = any(self.store.state(key) not in (states.NEW, states.NONE) for key in self.items)
            text = ("Only what is new or different from what was right goes to the game." if tested else
                    "The first test takes a few minutes: every skin is shown to the game. After that, only what is new or different.")
        self._says.setText(text)
        self._bar.setVisible(self.busy)
        if self.busy:
            self._bar.setRange(0, 0 if part is None else 1000)
            if part is not None:
                self._bar.setValue(int(part * 1000))
        active = self.busy or self._looking
        for btn in (self._files_btn, self._all_btn, self._changed_btn):
            btn.setVisible(not active)
        self._stop_btn.setVisible(active)
        self._stop_btn.setText("Close the game" if self._looking else "Stop")
        self._stop_btn.setEnabled(not (self.busy and run.stopping))
        for widget in (self._source, self._kind, self._origin, self._open_btn, self._delete_btn):
            widget.setEnabled(not active)
        if self.viewer.again_btn.isEnabled() == self.busy:
            self._show_current()

    def copy_summary(self) -> None:
        QApplication.clipboard().setText(self.store.summary(self.items))
        self._notify("The results are in the clipboard.", "success")

    def open_as_project(self) -> None:
        window = self.window()
        try:
            page = window.tabs.get("generator")
            if not page._confirm_discard_if_dirty("project.unsaved.load_message", "project.unsaved.load_title"):
                return
            work, cars = testing.folder("project"), {}
            for item in self.items.values():
                body = item.body
                if item.not_for_it or item.kind == "windows" and not mods.has_windows(body.carid):
                    continue
                if not item.skin:
                    item.skin = skins.make(body, item.kind, *mods.configuration_files(body, work, item.kind))
                car = cars.setdefault(f"{body.carid}_{body.suffix}" if body.suffix else body.carid, {
                    "base_carid": body.carid, "variant_suffix": body.suffix, "display_name": body.name, "skins": []})
                car["skins"].append(item.skin)
            path = os.path.join(work, "Test skins.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"mod_name": "beamskin_test", "author": "BeamSkin Studio", "cars": cars}, f, indent=1)
            page._load_project_from_path(path)
            window.switch_view("generator")
        except Exception as e:
            traceback.print_exc()
            self._notify(f"The project could not be made. {type(e).__name__}: {e}", "error")

    def delete_files(self) -> None:
        self.close_game()
        sizes, links = {}, {}
        for name in ("mods", "game", "second", "textures", "work", "project"):
            path = testing.folder(name)
            for root, _folders, files in os.walk(path):
                for one in files:
                    try:
                        found = os.stat(os.path.join(root, one))
                        sizes[found.st_ino], links[found.st_ino] = found.st_size, links.get(found.st_ino, found.st_nlink) - 1
                    except OSError:
                        pass
            shutil.rmtree(path, ignore_errors=True)
        freed = sum(size for number, size in sizes.items() if links[number] <= 0)
        self._notify(f"Deleted about {freed >> 20} MB. The next test makes the files again.", "success")

    def showEvent(self, event):
        super().showEvent(event)
        try:
            self.reload()
        except Exception as e:
            print(f"[WARNING] testing page: {type(e).__name__}: {e}")

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.DevicePixelRatioChange:
            self._small.clear()
