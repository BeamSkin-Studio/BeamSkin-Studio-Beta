from __future__ import annotations

import os
import queue
from typing import Optional

from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QIcon, QImageReader, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QBoxLayout, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QProgressBar, QPushButton,
                               QRadioButton, QScrollArea, QSizePolicy, QSlider, QTabWidget, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from gui.components.dialog_kit import DialogShell
from gui.skin_maker.kit import COLORS, Slider, sound, window_style

FINE = 1000
MARGINS = {"dialog": 4, "palette": 4, "window": 4, "panel": 12, "tab": 12}
_ID = Qt.ItemDataRole.UserRole


class Controller(QObject):
    _mail = Signal(object)

    def __init__(self):
        super().__init__()
        self._events: queue.SimpleQueue = queue.SimpleQueue()

    def send(self, change: dict) -> None:
        try:
            self._mail.emit(change)
        except RuntimeError:
            pass

    def wait(self, seconds: float) -> Optional[dict]:
        try:
            return self._events.get(timeout=seconds)
        except queue.Empty:
            return None

    def happened(self, id_: int, kind: str, **more) -> None:
        self._events.put({"id": id_, "kind": kind, **more})


def show(window: QWidget, label: str, tree: dict) -> Controller:
    controller = Controller()
    made = ScriptWindow(top_of(window), label, tree, controller)
    controller._mail.connect(made.take, Qt.ConnectionType.QueuedConnection)
    controller.setParent(made)
    made.show()
    return controller


def top_of(window: QWidget) -> QWidget:
    open_ = [one for one in QApplication.topLevelWidgets() if isinstance(one, ScriptWindow) and one.isVisible()]
    return max(open_, key=lambda one: one.number) if open_ else window


def _sizes(v) -> Optional[tuple]:
    if not isinstance(v, (list, tuple)) or len(v) < 2:
        return None
    return tuple(int(one) if isinstance(one, (int, float)) and one >= 0 else None for one in v[:2])


def _box(v) -> Optional[tuple]:
    if isinstance(v, (list, tuple)) and len(v) == 4 and all(isinstance(one, (int, float)) for one in v):
        return int(v[0]), int(v[1]), int(v[2] - v[0]), int(v[3] - v[1])
    return None


def _picture(path) -> Optional[QPixmap]:
    if not isinstance(path, str) or not os.path.isfile(path):
        return None
    reader = QImageReader(path)
    reader.setDecideFormatFromContent(True)
    image = reader.read()
    return None if image.isNull() else QPixmap.fromImage(image)


def _aligned(v, across: bool) -> tuple:
    if isinstance(v, (list, tuple)):
        return str(v[0] or "") if v else "", str(v[1] or "") if len(v) > 1 else ""
    v = str(v or "").lower()
    if v in ("left", "right"):
        return v, ""
    if v in ("top", "bottom"):
        return "", v
    return ("", v) if across else (v, "")


@sound
class _Tree(QTreeWidget):

    def sizeHint(self) -> QSize:
        rows = max(4, min(12, self.topLevelItemCount()))
        width = sum(max(self.sizeHintForColumn(i), 40) for i in range(self.columnCount())) + 30
        return QSize(max(140, min(600, width)), rows * 24 + 6 + (26 if not self.isHeaderHidden() else 0))


@sound
class ScriptWindow(DialogShell):
    numbers = 0

    def __init__(self, parent: QWidget, label: str, tree: dict, controller: Controller):
        root = tree["tree"]
        self._modal = bool(tree.get("modal"))
        super().__init__(parent, str(root["v"].get("text") or label), 300)
        ScriptWindow.numbers += 1
        self.number, self.controller, self.root = ScriptWindow.numbers, controller, root["id"]
        self._ok, self._cancel, self._done = tree.get("ok") or 0, tree.get("cancel") or 0, False
        self._parts, self._kinds, self._values, self._rows, self._quiet = {}, {}, {}, {}, False
        if not self._modal:
            from gui.components import dialog_kit
            for guard in [one for one in dialog_kit._GUARDS if one._dialog is self]:
                self.removeEventFilter(guard)
                dialog_kit._GUARDS.remove(guard)
            self.setModal(False)
        self._card.setMinimumWidth(0)
        self._card.setMaximumWidth(16777215)
        page = QWidget()
        page.setObjectName("script_page")
        page.setStyleSheet(window_style() + f"""QWidget#script_page, QWidget#script_group {{ background:transparent; }}
            QFrame#script_panel {{ border:1px solid {COLORS['border']}; border-radius:6px; background:transparent; }} QFrame#script_line {{ background:{COLORS['border']}; border:none; }}
            QLabel#script_title {{ color:{COLORS['text_secondary']}; font-weight:600; }} QTreeWidget {{ background:{COLORS['card_bg']}; border:1px solid {COLORS['border']}; border-radius:6px; }}
            QTreeWidget::item {{ min-height:22px; }} QTreeWidget::item:selected {{ background:{COLORS['chosen']}; color:{COLORS['text']}; }} QTabWidget::pane {{ border:1px solid {COLORS['border']}; }}""")
        self._fill(page, root)
        self._parts[root["id"]], self._kinds[root["id"]] = page, root["type"]
        self._page = page
        for widget in (self, *self.findChildren(QWidget)):
            widget.ensurePolished()
        room, wish = self.screen().availableSize(), page.sizeHint()
        if wish.height() > room.height() * 0.75 or wish.width() > room.width() * 0.85:
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.Shape.NoFrame)
            area.setStyleSheet("QScrollArea{background:transparent;}")
            area.setWidget(page)
            area.setFixedSize(min(wish.width() + 14, round(room.width() * 0.85)), min(wish.height() + 4, round(room.height() * 0.75)))
            self.body.addWidget(area)
        else:
            self.body.addWidget(page)
        first = next((one for id_, one in self._parts.items() if self._kinds[id_] == "edittext"), None)
        if first is not None:
            first.setFocus()

    def _tell(self, id_: int, kind: str, **more) -> None:
        if not self._quiet and not self._done:
            self.controller.happened(id_, kind, **more)

    def reject(self) -> None:
        if self._cancel in self._parts and self._kinds.get(self._cancel) == "button":
            self._tell(self._cancel, "click")
        else:
            named = next((id_ for id_, one in self._parts.items() if self._kinds.get(id_) == "button" and one.property("word") in ("cancel", "close") and one.isEnabled()), 0)
            self._tell(named or self.root, "click" if named else "close")

    def accept(self) -> None:
        pass

    def closeEvent(self, event) -> None:
        if self._done:
            return super().closeEvent(event)
        event.ignore()
        self._tell(self.root, "close")

    def finish(self) -> None:
        self._done = True
        self.hide()
        self.deleteLater()

    def take(self, change: dict) -> None:
        name, value = change.get("name"), change.get("value")
        if name == "close":
            return self.finish()
        part = self._parts.get(change.get("id"))
        if part is None or self._done:
            return
        self._quiet = True
        try:
            self._change(change["id"], part, self._kinds[change["id"]], name, value)
        finally:
            self._quiet = False

    def _change(self, id_: int, part: QWidget, kind: str, name: str, value) -> None:
        if name == "text" or name == "title":
            if id_ == self.root:
                self.set_title(str(value or ""))
            elif isinstance(part, QPlainTextEdit):
                part.setPlainText(str(value or ""))
            elif isinstance(part, (QLabel, QLineEdit, QPushButton, QCheckBox, QRadioButton, QToolButton)):
                part.setText(str(value or "").replace("&", "&&") if isinstance(part, (QPushButton, QCheckBox, QRadioButton)) else str(value or ""))
            elif getattr(part, "title", None) is not None:
                part.title.setText(str(value or ""))
            self._values[id_] = value
        elif name in ("value", "minvalue", "maxvalue"):
            if isinstance(part, (QCheckBox, QRadioButton)):
                part.setAutoExclusive(False)
                part.setChecked(bool(value))
                part.setAutoExclusive(isinstance(part, QRadioButton))
            elif isinstance(part, QToolButton):
                part.setChecked(bool(value))
            elif isinstance(part, (QSlider, QProgressBar)):
                low, high, now = part.property("range")
                low, high, now = (value, high, now) if name == "minvalue" else (low, value, now) if name == "maxvalue" else (low, high, value)
                _ranged(part, low, high, now)
        elif name == "enabled":
            part.setEnabled(bool(value))
        elif name == "visible":
            if id_ != self.root:
                part.setVisible(bool(value))
            else:
                self.setVisible(bool(value))
        elif name == "items":
            self._listed(id_, part, value or [])
        elif name == "selection":
            self._choose(id_, part, value)
        elif name == "add":
            self._put_in(part, value, kind)
        elif name == "remove":
            gone = self._parts.pop(value, None)
            if gone is not None:
                gone.hide()
                gone.deleteLater()
        elif name == "active" and value:
            part.setFocus()
        elif name == "helpTip":
            part.setToolTip(str(value or ""))
        elif name in ("image", "icon"):
            _show_picture(part, value)
        elif name == "font" and isinstance(value, dict):
            _fonted(part, value)
        elif name in ("foregroundColor", "disabledForegroundColor") and name[0] == "f":
            _colored(part, value)
        elif name in ("size", "preferredSize", "minimumSize", "maximumSize"):
            _sized(part, name, value)
        elif name in ("bounds", "location") and part.property("free"):
            box = _box(value) or ((*_sizes(value), part.width(), part.height()) if _sizes(value) else None)
            if box:
                part.setGeometry(*(one or 0 for one in box))
        elif name == "readonly" and isinstance(part, (QLineEdit, QPlainTextEdit)):
            part.setReadOnly(bool(value))

    def _fill(self, host: QWidget, one: dict) -> None:
        v, kind = one["v"], one["type"]
        children = one["children"]
        free = [child for child in children if _box(child["v"].get("bounds")) or child["v"].get("location") and _sizes(child["v"]["location"])]
        if children and len(free) == len(children) and (_box(v.get("bounds")) or all(_box(child["v"].get("bounds")) for child in children)):
            return self._place(host, one)
        way = str(v.get("orientation") or ("row" if kind == "group" else "column")).lower()
        margins = v.get("margins")
        margins = MARGINS.get(kind, 0) if margins is None else margins
        left, top, right, bottom = (int(x or 0) for x in margins) if isinstance(margins, (list, tuple)) and len(margins) == 4 else (int(margins or 0),) * 4 if not isinstance(margins, (list, tuple, dict)) else (0, 0, 0, 0)
        rows = QGridLayout() if way == "stack" else QBoxLayout(QBoxLayout.Direction.LeftToRight if way == "row" else QBoxLayout.Direction.TopToBottom)
        if host.layout() is None:
            host.setLayout(rows)
        else:
            host.layout().addLayout(rows, 1)
        rows.setContentsMargins(left, top, right, bottom)
        rows.setSpacing(int(v["spacing"]) if isinstance(v.get("spacing"), (int, float)) else 10)
        usual = _aligned(v.get("alignChildren"), way == "row")
        host.lies, host.fills = (way, usual, rows), False
        if way != "stack":
            lead = usual[0] if way == "row" else usual[1]
            if lead in ("right", "bottom", "center"):
                rows.addStretch(1)
            host.behind = lead not in ("right", "bottom")
            if host.behind:
                rows.addStretch(1)
        for child in children:
            self._put_in(host, child, kind)

    def _put_in(self, host: QWidget, child: dict, _kind: str = "") -> None:
        if isinstance(host, QTabWidget):
            page = self._make(child)
            host.addTab(page, str(child["v"].get("text") or ""))
            return
        part, lies = self._make(child), getattr(host, "lies", None)
        if lies is None:
            part.setParent(host)
            part.setVisible(bool(child["v"].get("visible", True)))
            return
        way, usual, rows = lies
        across, down = (a or b for a, b in zip(_aligned(child["v"].get("alignment"), way == "row"), usual))
        across, down = across or ("left" if way == "row" else "center"), down or ("center" if way == "row" else "top")
        flags = {"left": Qt.AlignmentFlag.AlignLeft, "right": Qt.AlignmentFlag.AlignRight, "center": Qt.AlignmentFlag.AlignHCenter}.get(across, Qt.AlignmentFlag(0)) | {
            "top": Qt.AlignmentFlag.AlignTop, "bottom": Qt.AlignmentFlag.AlignBottom, "center": Qt.AlignmentFlag.AlignVCenter}.get(down, Qt.AlignmentFlag(0))
        line = child["type"] == "panel" and part.objectName() == "script_line"
        if line:
            flags = Qt.AlignmentFlag(0)
        if way == "stack":
            rows.addWidget(part, 0, 0, flags)
        else:
            fills, mask = (across, Qt.AlignmentFlag.AlignHorizontal_Mask) if way == "row" else (down, Qt.AlignmentFlag.AlignVertical_Mask)
            fills = fills == "fill"
            rows.insertWidget(rows.count() - (1 if host.behind else 0), part, 1 if fills else 0, flags & ~mask if fills else flags)
            if fills and not host.fills:
                host.fills = True
                for at in range(rows.count()):
                    if rows.itemAt(at).spacerItem() is not None:
                        rows.setStretch(at, 0)
        part.setVisible(bool(child["v"].get("visible", True)))

    def _place(self, host: QWidget, one: dict) -> None:
        right = bottom = 0
        for child in one["children"]:
            part = self._make(child)
            part.setParent(host)
            part.setProperty("free", True)
            box = _box(child["v"].get("bounds")) or (*(x or 0 for x in _sizes(child["v"]["location"])), part.sizeHint().width(), part.sizeHint().height())
            part.setMinimumSize(0, 0)
            part.setMaximumSize(16777215, 16777215)
            part.setGeometry(*box)
            part.setVisible(bool(child["v"].get("visible", True)))
            right, bottom = max(right, box[0] + box[2]), max(bottom, box[1] + box[3])
        own = _box(one["v"].get("bounds"))
        host.setMinimumSize(max(right + 8, own[2] if own else 0), max(bottom + 8, own[3] if own else 0))

    def _make(self, one: dict) -> QWidget:
        id_, kind, v, more = one["id"], one["type"], one["v"], one["more"]
        build = getattr(self, f"_make_{kind}", self._make_group)
        part = build(id_, v, more, one)
        self._parts[id_], self._kinds[id_] = part, kind
        part.setEnabled(bool(v.get("enabled", True)))
        if v.get("helpTip"):
            part.setToolTip(str(v["helpTip"]))
        if isinstance(v.get("font"), dict):
            _fonted(part, v["font"])
        if v.get("foregroundColor"):
            _colored(part, v["foregroundColor"])
        for name in ("minimumSize", "maximumSize", "preferredSize", "size"):
            if v.get(name) is not None:
                _sized(part, name, v[name])
        box = _box(v.get("bounds"))
        if box and box[2] > 0 and box[3] > 0:
            _sized(part, "size", box[2:])
        return part

    def _make_statictext(self, _id, v: dict, more: dict, _one) -> QWidget:
        text = str(v.get("text") or "")
        part = QLabel(text)
        part.setTextFormat(Qt.TextFormat.PlainText)
        part.setAlignment({"center": Qt.AlignmentFlag.AlignHCenter, "right": Qt.AlignmentFlag.AlignRight}.get(str(v.get("justify") or "left"), Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignVCenter)
        wide = part.fontMetrics().horizontalAdvance(text) if "\n" not in text else 0
        if more.get("multiline") or v.get("multiline") or wide > 560:
            part.setWordWrap(True)
            part.setMinimumWidth(min(max(wide, 120), 420))
        if isinstance(v.get("characters"), (int, float)):
            part.setMinimumWidth(_wide(part, v["characters"]))
        return part

    def _make_edittext(self, id_, v: dict, more: dict, _one) -> QWidget:
        text = str(v.get("text") or "")
        self._values[id_] = text
        if more.get("multiline") or v.get("multiline"):
            part = QPlainTextEdit(text)
            part.setTabChangesFocus(True)
            part.setMinimumSize(200, 70)
            part.textChanged.connect(lambda: self._tell(id_, "changing", value=part.toPlainText()))
            part.focusOutEvent = _left(part, lambda: self._typed(id_, part.toPlainText()))
        else:
            part = QLineEdit(text)
            if more.get("noecho"):
                part.setEchoMode(QLineEdit.EchoMode.Password)
            part.textEdited.connect(lambda now: self._tell(id_, "changing", value=now))
            part.editingFinished.connect(lambda: self._typed(id_, part.text()))
            part.returnPressed.connect(lambda: self._tell(id_, "enterkey"))
            part.setAlignment({"center": Qt.AlignmentFlag.AlignHCenter, "right": Qt.AlignmentFlag.AlignRight}.get(str(v.get("justify") or "left"), Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignVCenter)
            part.setMinimumWidth(_wide(part, v["characters"]) if isinstance(v.get("characters"), (int, float)) else max(60, min(420, part.fontMetrics().horizontalAdvance(text) + 24)))
        part.setReadOnly(bool(more.get("readonly") or v.get("readonly")))
        return part

    def _typed(self, id_: int, text: str) -> None:
        if text != self._values.get(id_):
            self._values[id_] = text
            self._tell(id_, "change", value=text)

    def _make_button(self, id_, v: dict, more: dict, one: dict) -> QWidget:
        text = str(v.get("text") or "")
        part = QPushButton(text.replace("&", "&&"))
        name = str(one.get("name") or more.get("name") or "").lower()
        word = name if name in ("ok", "cancel") else text.strip().lower()
        part.setProperty("word", word)
        part.setMinimumWidth(80 if len(text) > 2 else 60 if text else 30)
        main = id_ == self._ok or not self._ok and word == "ok"
        part.setAutoDefault(main)
        part.setDefault(main)
        if main:
            part.setObjectName("accent")
        part.clicked.connect(lambda: self._tell(id_, "click"))
        _show_picture(part, v.get("image"))
        return part

    def _make_iconbutton(self, id_, v: dict, more: dict, _one) -> QWidget:
        part = QToolButton()
        part.setText(str(v.get("title") or v.get("text") or ""))
        part.setCheckable(bool(more.get("toggle")))
        part.setChecked(bool(v.get("value")))
        part.clicked.connect(lambda: self._tell(id_, "click", **({"value": part.isChecked()} if part.isCheckable() else {})))
        _show_picture(part, v.get("image"))
        return part

    def _make_image(self, _id, v: dict, _more, _one) -> QWidget:
        part = QLabel()
        _show_picture(part, v.get("image"))
        return part

    def _make_checkbox(self, id_, v: dict, _more, one: dict) -> QWidget:
        part = (QRadioButton if one["type"] == "radiobutton" else QCheckBox)(str(v.get("text") or "").replace("&", "&&"))
        part.setChecked(bool(v.get("value")))
        part.clicked.connect(lambda: self._tell(id_, "click", value=part.isChecked()))
        return part
    _make_radiobutton = _make_checkbox

    def _make_slider(self, id_, v: dict, _more, _one) -> QWidget:
        part = Slider()
        part.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        part.setMinimumWidth(150)
        _ranged(part, v.get("minvalue", 0), v.get("maxvalue", 100), v.get("value", 0))
        part.valueChanged.connect(lambda at: self._slid(id_, part, at, "changing" if part.isSliderDown() else "change"))
        part.sliderReleased.connect(lambda: self._slid(id_, part, part.value(), "change"))
        return part
    _make_scrollbar = _make_slider

    def _slid(self, id_: int, part: QSlider, at: int, kind: str) -> None:
        if self._quiet:
            return
        low, high, _now = part.property("range")
        value = low + (high - low) * at / max(1, part.maximum())
        part.setProperty("range", (low, high, value))
        self._tell(id_, "changing", value=value)
        if kind == "change":
            self._tell(id_, "change", value=value)

    def _make_progressbar(self, _id, v: dict, _more, _one) -> QWidget:
        part = QProgressBar()
        part.setTextVisible(False)
        part.setMinimumWidth(220)
        part.setFixedHeight(8)
        _ranged(part, v.get("minvalue", 0), v.get("maxvalue", 100), v.get("value", 0))
        return part

    def _make_dropdownlist(self, id_, v: dict, _more, one: dict) -> QWidget:
        part = QComboBox()
        part.setMaxVisibleItems(20)
        part.setMinimumWidth(90)
        self._listed(id_, part, one.get("items") or [])
        self._choose(id_, part, one.get("selection"))
        part.activated.connect(lambda at: self._chosen(id_, [part.itemData(at)] if part.itemData(at) else []))
        return self._titled(part, v)

    def _titled(self, part: QWidget, v: dict) -> QWidget:
        if not v.get("title"):
            return part
        host = QWidget()
        host.setObjectName("script_group")
        row = QHBoxLayout(host)
        row.setContentsMargins(0, 0, 0, 0)
        host.title, host.inner = QLabel(str(v["title"])), part
        row.addWidget(host.title)
        row.addWidget(part, 1)
        return host

    def _chosen(self, id_: int, ids: list) -> None:
        if ids != self._rows.get(id_):
            self._rows[id_] = ids
            self._tell(id_, "change", value=ids)

    def _make_listbox(self, id_, v: dict, more: dict, one: dict) -> QWidget:
        part, flat = _Tree(), one["type"] == "listbox"
        part.setRootIsDecorated(not flat)
        part.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection if more.get("multiselect") else QAbstractItemView.SelectionMode.SingleSelection)
        columns = int(more.get("numberOfColumns") or 1) if flat else 1
        part.setColumnCount(max(1, columns))
        titles = more.get("columnTitles") or []
        part.setHeaderHidden(not (more.get("showHeaders") and titles))
        if titles:
            part.setHeaderLabels([str(t) for t in titles])
        for at, width in enumerate(more.get("columnWidths") or []):
            part.setColumnWidth(at, int(width))
        self._listed(id_, part, one.get("items") or [])
        self._choose(id_, part, one.get("selection"))
        part.itemSelectionChanged.connect(lambda: None if self._quiet else self._chosen(id_, [row.data(0, _ID) for row in part.selectedItems()]))
        part.itemDoubleClicked.connect(lambda *_a: self._tell(id_, "doubleclick"))
        part.itemExpanded.connect(lambda _row: self._tell(id_, "expand"))
        part.itemCollapsed.connect(lambda _row: self._tell(id_, "collapse"))
        return part
    _make_treeview = _make_listbox

    def _listed(self, id_: int, part: QWidget, items: list) -> None:
        part = getattr(part, "inner", part)
        before, self._quiet = self._quiet, True
        try:
            part.clear()
            if isinstance(part, QComboBox):
                for one in items:
                    if one["kind"] == "separator" or one["text"] == "-":
                        part.insertSeparator(part.count())
                    else:
                        part.addItem(one["text"], one["id"])
                part.setCurrentIndex(-1)
            elif isinstance(part, QTreeWidget):
                def add(rows: list, into) -> None:
                    for one in rows:
                        line = QTreeWidgetItem(into, [one["text"], *one["more"]])
                        line.setData(0, _ID, one["id"])
                        if not one.get("enabled", True):
                            line.setDisabled(True)
                        add(one["items"], line)
                add(items, part)
                part.expandAll()
                part.updateGeometry()
        finally:
            self._quiet = before

    def _choose(self, id_: int, part: QWidget, ids) -> None:
        part = getattr(part, "inner", part)
        before, self._quiet = self._quiet, True
        ids = ids if isinstance(ids, list) else [ids] if ids else []
        self._rows[id_] = ids
        try:
            if isinstance(part, QComboBox):
                part.setCurrentIndex(part.findData(ids[0]) if ids else -1)
            elif isinstance(part, QTabWidget):
                page = self._parts.get(ids[0]) if ids else None
                if page is not None:
                    part.setCurrentWidget(page)
            elif isinstance(part, QTreeWidget):
                part.clearSelection()
                rows = [part.topLevelItem(i) for i in range(part.topLevelItemCount())]
                while rows:
                    line = rows.pop(0)
                    rows += [line.child(i) for i in range(line.childCount())]
                    if line.data(0, _ID) in ids:
                        line.setSelected(True)
                        part.scrollToItem(line)
        finally:
            self._quiet = before

    def _make_tabbedpanel(self, id_, _v: dict, _more, one: dict) -> QWidget:
        part = QTabWidget()
        for child in one["children"]:
            self._put_in(part, child)
        self._choose(id_, part, one.get("selection"))

        def changed(at: int):
            page = part.widget(at)
            found = next((key for key, value in self._parts.items() if value is page), None)
            if found is not None:
                self._tell(id_, "change", value=found)
        part.currentChanged.connect(changed)
        return part

    def _make_group(self, _id, _v: dict, _more, one: dict) -> QWidget:
        part = QWidget()
        part.setObjectName("script_group")
        self._fill(part, one)
        return part
    _make_tab = _make_group

    def _make_panel(self, _id, v: dict, _more, one: dict) -> QWidget:
        part = QFrame()
        size = _sizes(v.get("size")) or _sizes(v.get("preferredSize")) or _sizes((_box(v.get("bounds")) or (0, 0, -1, -1))[2:])
        size = size if size and size != (None, None) else None
        if not one["children"] and not v.get("text") and (not size or min(x if x is not None else 99 for x in size) <= 10):
            part.setObjectName("script_line")
            part.setFixedHeight(1) if not size or size[0] is None or size[0] > 10 else part.setFixedWidth(1)
            part.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            return part
        part.setObjectName("script_panel")
        if v.get("text"):
            outer = QVBoxLayout(part)
            outer.setContentsMargins(0, 8, 0, 0)
            outer.setSpacing(0)
            title = QLabel(str(v["text"]))
            title.setObjectName("script_title")
            title.setTextFormat(Qt.TextFormat.PlainText)
            title.setContentsMargins(12, 0, 12, 0)
            outer.addWidget(title)
            part.title = title
            if all(_box(child["v"].get("bounds")) for child in one["children"]) and one["children"]:
                inner = QWidget()
                inner.setObjectName("script_group")
                outer.addWidget(inner, 1)
                self._place(inner, one)
                return part
        self._fill(part, one)
        return part


def _left(part: QPlainTextEdit, work):
    def out(event):
        try:
            QPlainTextEdit.focusOutEvent(part, event)
            work()
        except Exception as e:
            print(f"[WARNING] skin_maker: script window: {type(e).__name__}: {e}")
    return out


def _wide(part: QWidget, characters) -> int:
    return round(min(120, max(1, float(characters))) * QFontMetrics(part.font()).averageCharWidth()) + 22


def _ranged(part: QWidget, low, high, now) -> None:
    low, high, now = (float(x or 0) for x in (low, high, now))
    part.setProperty("range", (low, high, now))
    steps = max(1, round(high - low)) * (FINE if isinstance(part, QSlider) and high - low <= 2 else 10 if isinstance(part, QSlider) and high - low <= 200 else 1) if high - low < 100000 else 100000
    steps = steps if isinstance(part, QSlider) else 1000
    part.setRange(0, steps)
    if isinstance(part, QSlider):
        part.setSingleStep(max(1, steps // 100))
        part.setPageStep(max(1, steps // 10))
    part.setValue(round((min(high, max(low, now)) - low) / (high - low) * steps) if high > low else 0)


def _sized(part: QWidget, name: str, value) -> None:
    size = _sizes(value)
    if size is None or part.objectName() == "script_line":
        return
    for at, (fixed, least, most) in enumerate(((part.setFixedWidth, part.setMinimumWidth, part.setMaximumWidth), (part.setFixedHeight, part.setMinimumHeight, part.setMaximumHeight))):
        number = size[at]
        if number is None:
            continue
        if isinstance(part, (QLabel, QPushButton, QLineEdit, QComboBox, QCheckBox, QRadioButton)) and at == 1 and name != "maximumSize":
            number = max(number, part.minimumSizeHint().height())
        if name == "maximumSize":
            most(max(number, part.minimumWidth() if at == 0 else part.minimumHeight()))
        elif name == "size" and not isinstance(part, (QLabel, QPushButton, QCheckBox, QRadioButton)) and part.layout() is None:
            fixed(number)
        else:
            least(number)
            if name != "minimumSize" and isinstance(part, (QLineEdit, QComboBox, QTreeWidget, QPlainTextEdit, QSlider, QProgressBar)):
                fixed(number)


def _show_picture(part: QWidget, path) -> None:
    found = _picture(path)
    if found is None:
        return
    if isinstance(part, QLabel):
        part.setPixmap(found)
    elif isinstance(part, (QPushButton, QToolButton)):
        part.setIcon(QIcon(found))
        part.setIconSize(found.size().boundedTo(QSize(256, 256)))
        if isinstance(part, QToolButton) and part.text():
            part.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)


def _fonted(part: QWidget, value: dict) -> None:
    style, size = str(value.get("style") or ""), value.get("size")
    rule = (f"font-weight:{700 if 'BOLD' in style.upper() else 400};" + ("font-style:italic;" if "ITALIC" in style.upper() else "")
            + (f"font-size:{min(60, max(8, round(float(size))))}px;" if isinstance(size, (int, float)) else ""))
    part.setProperty("letters", rule)
    part.setStyleSheet(rule + str(part.property("ink") or ""))


def _colored(part: QWidget, value) -> None:
    if not isinstance(value, (list, tuple)) or len(value) < 3 or not all(isinstance(one, (int, float)) for one in value[:3]) or not isinstance(part, (QLabel, QCheckBox, QRadioButton)):
        return
    color = QColor.fromRgbF(*(min(1.0, max(0.0, float(one))) for one in value[:3]))
    if abs(color.lightnessF() - QColor(COLORS["frame_bg"]).lightnessF()) < 0.25:
        return
    part.setProperty("ink", f"color:{color.name()};")
    part.setStyleSheet(str(part.property("letters") or "") + f"color:{color.name()};")
