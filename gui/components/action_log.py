from __future__ import annotations

import os

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QAbstractSlider, QAbstractSpinBox, QApplication, QComboBox, QLabel,
    QLineEdit, QMenu, QMenuBar, QPlainTextEdit, QTabBar, QTextEdit, QWidget,
)

_PRESS, _TWICE, _KEY, _DROP = QEvent.MouseButtonPress, QEvent.MouseButtonDblClick, QEvent.KeyPress, QEvent.Drop
_KEYS = {Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Delete, *(getattr(Qt, f"Key_F{n}") for n in range(1, 13))}


def _short(text) -> str:
    text = " ".join(str(text or "").replace("&&", "\0").replace("&", "").replace("\0", "&").split())
    return f"\u201c{text[:79]}\u2026\u201d" if len(text) > 80 else f"\u201c{text}\u201d" if text else ""


def _name(widget: QWidget) -> str:
    return _short(widget.accessibleName() or widget.toolTip()) or widget.objectName() or type(widget).__name__


def what_is(widget: QWidget, where: QPoint) -> str:
    first, label = widget, ""
    while widget is not None:
        off = "" if widget.isEnabled() else " (greyed out)"
        at = widget.mapFromGlobal(where)
        if isinstance(widget, QAbstractButton):
            state = f" (it was {'on' if widget.isChecked() else 'off'})" if widget.isCheckable() else ""
            return f"button {_short(widget.text()) or _name(widget)}{state}{off}"
        if isinstance(widget, (QMenu, QMenuBar)):
            action = widget.actionAt(at)
            return f"menu entry {_short(action.text())}{'' if action.isEnabled() else ' (greyed out)'}" if action else "menu"
        if isinstance(widget, QTabBar):
            return f"tab {_short(widget.tabText(widget.tabAt(at))) or _name(widget)}{off}"
        if isinstance(widget, QComboBox):
            return f"list {_name(widget)} (it was {_short(widget.currentText())}){off}"
        if isinstance(widget, QAbstractItemView):
            index = widget.indexAt(widget.viewport().mapFromGlobal(where))
            row = _short(index.data(Qt.DisplayRole)) if index.isValid() else ""
            return f"row {row or index.row()} of {_name(widget)}{off}"
        if isinstance(widget, (QLineEdit, QAbstractSpinBox, QPlainTextEdit, QTextEdit)):
            hint = widget.placeholderText() if hasattr(widget, "placeholderText") else ""
            return f"text field {_short(hint) or _name(widget)}{off}"
        if isinstance(widget, QAbstractSlider):
            return f"slider {_name(widget)}{off}"
        if isinstance(widget, QLabel) and not label:
            label = _short(widget.text())
        if widget.isWindow():
            break
        widget = widget.parentWidget()
    if not label and first is not None and not first.isWindow():
        inside = first.findChild(QLabel)
        label = _short(inside.text()) if inside is not None else ""
    return f"{type(first).__name__}{' ' + label if label else ''}"


class _Watcher(QObject):
    def __init__(self, parent):
        super().__init__(parent)
        self._last, self._times = "", 0
        self._later = QTimer(self)
        self._later.setSingleShot(True)
        self._later.setInterval(150)
        self._later.timeout.connect(self.watch)

    def watch(self, *_):
        try:
            for window in QGuiApplication.allWindows():
                window.installEventFilter(self)
        except Exception as e:
            print(f"[DEBUG] action_log: {type(e).__name__}: {e}")

    def stop(self):
        self._later.stop()
        for window in QGuiApplication.allWindows():
            window.removeEventFilter(self)

    def say(self, text: str) -> None:
        if text == self._last:
            self._times += 1
            return
        if self._times > 1:
            print(f"[USER] ({self._times} times)")
        self._last, self._times = text, 1
        print(f"[USER] {text}")

    def eventFilter(self, _window, event):
        try:
            kind = event.type()
            if kind is _PRESS or kind is _TWICE:
                self._pressed(event)
            elif kind is _KEY:
                self._key(event)
            elif kind is _DROP:
                files = [os.path.basename(url.toLocalFile()) or "?" for url in event.mimeData().urls()]
                self.say(f"dropped {len(files)} file(s): {', '.join(files[:8])}")
        except Exception as e:
            print(f"[DEBUG] action_log: {type(e).__name__}: {e}")
        return False

    def _pressed(self, event) -> None:
        self._later.start()
        where = event.globalPosition().toPoint()
        widget = QApplication.widgetAt(where)
        if widget is None:
            return
        window = widget.window()
        how = {Qt.LeftButton: "clicked", Qt.RightButton: "right-clicked"}.get(event.button(), "pressed another mouse button on")
        title = "" if isinstance(window, QMenu) else window.windowTitle() or type(window).__name__
        self.say(f"{how} {what_is(widget, where)}{f' in {title}' if title else ''}")

    def _key(self, event) -> None:
        held = event.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)
        if event.isAutoRepeat() or held == (Qt.ControlModifier | Qt.AltModifier):
            return
        if (held and event.key() not in (Qt.Key_Control, Qt.Key_Alt, Qt.Key_AltGr, Qt.Key_Shift, Qt.Key_Meta)) or event.key() in _KEYS:
            self._later.start()
            self.say(f"pressed {QKeySequence(event.keyCombination()).toString(QKeySequence.PortableText)}")


_watcher: _Watcher | None = None


def start() -> None:
    global _watcher
    app = QApplication.instance()
    if _watcher is not None or app is None:
        return
    _watcher = _Watcher(app)
    app.focusWindowChanged.connect(_watcher.watch)
    app.aboutToQuit.connect(_watcher.stop)
    _watcher.watch()
