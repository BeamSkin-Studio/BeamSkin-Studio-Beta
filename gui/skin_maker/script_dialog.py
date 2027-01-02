from __future__ import annotations

import os
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from core.skin_maker import gradients, patterns, presets
from core.skin_maker.filters import Given, Param
from gui.confirmation_dialog import ask_choice
from gui.skin_maker.dialogs import Sheet
from gui.skin_maker.fields import _named, dim_label, field_for
from gui.skin_maker.kit import L, sound

_BRUSHES = ("1. Pixel", "2. Hardness 025", "2. Hardness 050", "2. Hardness 075", "2. Hardness 100", "2. Block 01")
_GRADIENTS = ("FG to BG (RGB)", "FG to Transparent", "FG to BG (Hardedge)")


def _names(kind: str, usual: str) -> list:
    if kind == "font":
        found = [family for family in QFontDatabase.families() if not family.startswith("@")]
    else:
        own = {"pattern": presets.PATTERNS, "brush": presets.BRUSHES, "gradient": presets.GRADIENTS, "palette": presets.SWATCHES}[kind]
        found = [str(item["name"]) for one in presets.listed(own) for item in one.items if item.get("name")] if kind != "palette" else [one.name for one in presets.listed(own)]
        found = {"pattern": [str(v[0]) for v in patterns.PATTERNS.values()], "brush": list(_BRUSHES), "gradient": [*_GRADIENTS, *(str(name) for name, _stops in gradients.PRESETS)]}.get(kind, []) + found
    return list(dict.fromkeys([*([usual] if usual else []), *found]))


@sound
class ScriptDialog(Sheet):

    def __init__(self, window: QWidget, label: str, script, values: dict, document):
        super().__init__(window, label, L("Run"), 520)
        self.values, self._script, self._fields, self._document = dict(values), script, {}, document
        self._colors = lambda: (window.session.first, window.session.second)
        for text in (script.about, L("Plugin by {name}", name=script.author) if script.author else ""):
            if text and text != label:
                note = dim_label(text)
                note.setTextFormat(Qt.TextFormat.PlainText)
                note.setWordWrap(True)
                self.rows.addWidget(note)
        page = QWidget()
        page.setObjectName("page")
        rows = QVBoxLayout(page)
        rows.setContentsMargins(0, 0, 8, 0)
        rows.setSpacing(10)
        for one in script.settings:
            field = self._field(one)
            if one.help:
                field.setToolTip(one.help)
            self._fields[one.key] = field
            rows.addWidget(field)
        rows.addStretch(1)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setStyleSheet("QScrollArea,QScrollArea>QWidget>QWidget#page{background:transparent;}")
        area.setWidget(page)
        self.rows.addWidget(area)
        for widget in (self, *self.findChildren(QWidget)):
            widget.ensurePolished()
        rows.invalidate()
        area.setFixedHeight(min(page.sizeHint().height(), round(window.screen().availableSize().height() * 0.55)) + 4)
        line = QHBoxLayout()
        again = QPushButton(L("Reset"))
        again.setAutoDefault(False)
        again.clicked.connect(self._reset)
        line.addWidget(again)
        line.addStretch(1)
        self.rows.addLayout(line)
        self.finish()

    def _set(self, key: str, value) -> None:
        self.values[key] = value

    def _reset(self) -> None:
        for one in self._script.settings:
            self.values[one.key] = one.default
            self._fields[one.key].put(one.default)

    def _field(self, one) -> QWidget:
        value, label, changed = self.values[one.key], one.label, lambda v, key=one.key: self._set(key, v)
        if one.kind in ("font", "pattern", "brush", "gradient", "palette"):
            return _listing(label, _names(one.kind, str(one.default or "")), str(value or ""), changed)
        if one.kind in ("layer", "channel", "path"):
            document = self._document
            there = [] if document is None else {"layer": [x.name for x in reversed(document.layers())], "channel": [x.name for x in document.channels], "path": [x.name for x in document.paths]}[one.kind]
            chosen = next((i for i, x in enumerate(reversed(document.layers())) if x is document.active), 0) if document is not None and one.kind == "layer" else 0
            self.values[one.key] = chosen
            param = Param(one.key, Given(label), chosen, kind="choice", choices=tuple((i, Given(text)) for i, text in enumerate(there)) or ((0, Given("-")),))
            return field_for(param, chosen, changed, True)
        if one.kind in ("file", "folder"):
            return _place(self, label, str(value or ""), one.kind, changed)
        if one.kind == "lines":
            return _lines(label, str(value or ""), changed)
        if one.kind == "choice":
            choices = tuple((number, Given(str(text))) for number, text in one.choices)
            if value not in [c[0] for c in choices]:
                value = self.values[one.key] = one.default if one.default in [c[0] for c in choices] else choices[0][0]
            return field_for(Param(one.key, Given(label), value, kind="choice", choices=choices), value, changed, True)
        if one.kind == "color":
            def take(v):
                named = {"first": self._colors()[0].name(), "second": self._colors()[1].name()}
                changed(named.get(v, v))
            return field_for(Param(one.key, Given(label), value, kind="color"), value, take, True, self._colors)
        if one.kind in ("int", "float"):
            low, high = (one.low, one.high) if one.high > one.low else (one.low, one.low + 1)
            value = self.values[one.key] = min(high, max(low, value if isinstance(value, (int, float)) else one.default))
            if one.kind == "int":
                low, high, value = int(low), int(high), int(value)
            return field_for(Param(one.key, Given(label), value, low, high, one.kind, curved=low >= 0 and high - low > 400), value, changed, True)
        return field_for(Param(one.key, Given(label), value, kind="bool" if one.kind == "bool" else "text"), value, changed, True)


def _listing(label: str, names: list, value: str, changed: Callable) -> QWidget:
    box = QComboBox()
    box.setEditable(True)
    box.setAccessibleName(label)
    box.setMaxVisibleItems(20)
    box.addItems(names)
    box.setCurrentText(value or (names[0] if names else ""))
    box.setMinimumWidth(220)
    box.currentTextChanged.connect(changed)
    host = _named(label, box, True, 1)
    host.put = lambda v: (box.blockSignals(True), box.setCurrentText(str(v or "")), box.blockSignals(False))
    return host


def _lines(label: str, value: str, changed: Callable) -> QWidget:
    host = QWidget()
    host.setObjectName("bare")
    rows = QVBoxLayout(host)
    rows.setContentsMargins(0, 0, 0, 0)
    rows.setSpacing(4)
    rows.addWidget(dim_label(label))
    box = QPlainTextEdit(value)
    box.setAccessibleName(label)
    box.setFixedHeight(96)
    box.setTabChangesFocus(True)
    box.textChanged.connect(lambda: changed(box.toPlainText()))
    rows.addWidget(box)
    host.put = lambda v: (box.blockSignals(True), box.setPlainText(str(v or "")), box.blockSignals(False))
    return host


def _place(dialog: QWidget, label: str, value: str, kind: str, changed: Callable) -> QWidget:
    line, button = QLineEdit(value), QPushButton("...")
    line.setAccessibleName(label)
    line.textChanged.connect(changed)
    button.setAutoDefault(False)
    button.setFixedWidth(40)

    def choose():
        path = QFileDialog.getExistingDirectory(dialog, label, line.text()) if kind == "folder" else QFileDialog.getOpenFileName(dialog, label, line.text(), L("All files") + " (*)")[0]
        if path:
            line.setText(os.path.normpath(path))
    button.clicked.connect(choose)
    host = _named(label, line, True, 1)
    host.layout().addWidget(button)
    host.put = lambda v: (line.blockSignals(True), line.setText(str(v or "")), line.blockSignals(False))
    return host


@sound
class _Prompt(Sheet):

    def __init__(self, window: QWidget, title: str, text: str, value: str):
        super().__init__(window, title, L("OK"), 420)
        if text:
            note = QLabel(text)
            note.setTextFormat(Qt.TextFormat.PlainText)
            note.setWordWrap(True)
            self.rows.addWidget(note)
        self.line = QLineEdit(value)
        self.rows.addWidget(self.line)
        self.finish()
        self.line.selectAll()
        self.line.setFocus()


@sound
class _Color(Sheet):

    def __init__(self, window: QWidget, title: str, value: str):
        super().__init__(window, title, L("OK"), 320)
        from gui.skin_maker.colors import Square
        self.color = QColor(value)
        square, self.code = Square(), QLineEdit(self.color.name())
        square.setFixedSize(276, 180)
        square.set(self.color)

        def take(color: QColor):
            self.color = QColor(color)
            self.code.setText(color.name())

        def typed(text: str):
            color = QColor(text if text.startswith("#") else "#" + text)
            if color.isValid():
                self.color = color
                square.set(color)
        square.chosen.connect(take)
        self.code.textEdited.connect(typed)
        self.code.setMaxLength(7)
        self.code.setAccessibleName(title)
        self.rows.addWidget(square)
        self.rows.addWidget(self.code)
        self.finish()


def answer(window: QWidget, label: str, kind: str, what: dict):
    from gui.skin_maker.script_windows import show, top_of
    if kind == "window":
        return show(window, label, **what)
    window = top_of(window)
    title, text = str(what.get("title") or label), str(what.get("text") or "")
    if kind == "message":
        ask_choice(window, title, text, [], kind=what.get("sign", "info"), cancel_text=L("Close"))
        return None
    if kind == "confirm":
        return ask_choice(window, title, text, [("yes", str(what.get("yes") or L("Yes")))], cancel_text=str(what.get("no") or L("No"))) == "yes"
    if kind == "prompt":
        sheet = _Prompt(window, title, text, str(what.get("value") or ""))
        found = sheet.line.text() if sheet.exec() else None
        sheet.deleteLater()
        return found
    if kind in ("file", "files", "save", "folder"):
        every, start = L("All files") + " (*)", str(what.get("start") or "")
        kinds = f"{what['name'] if what.get('name') else L('Files')} ({' '.join(what['types'])});;{every}" if what.get("types") else every
        if kind == "folder":
            return QFileDialog.getExistingDirectory(window, text or title, start) or None
        if kind == "save":
            return QFileDialog.getSaveFileName(window, text or title, start, kinds)[0] or None
        if kind == "files":
            return QFileDialog.getOpenFileNames(window, text or title, start, kinds)[0] or None
        return QFileDialog.getOpenFileName(window, text or title, start, kinds)[0] or None
    if kind == "access":
        return ask_choice(window, label, L("The script wants to use files in “{folder}”. Only allow it if you trust the script.", folder=str(what.get("folder") or "")), [("yes", L("Allow"))], kind="warning", cancel_text=L("Don’t allow")) == "yes"
    if kind == "color":
        sheet = _Color(window, label, str(what.get("value") or "#000000"))
        found = sheet.color.name() if sheet.exec() else None
        sheet.deleteLater()
        return found
    raise ValueError(kind)
