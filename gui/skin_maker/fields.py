from __future__ import annotations

import math
import random
from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QActionGroup, QColor, QFontDatabase, QIcon, QIntValidator, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (QApplication, QCheckBox, QButtonGroup, QComboBox, QDockWidget, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu,
                               QPushButton, QSizePolicy, QSpinBox, QToolButton, QVBoxLayout, QWidget, QWidgetAction)

from core.skin_maker import patterns
from core.skin_maker.blend import LINES, MODES
from core.skin_maker.tiles import image_of
from gui.skin_maker.color_icons import color_icon, color_pixmap
from gui.skin_maker.kit import COLORS, L, Slider, icon, look_of, sound
from gui.widgets import notify


def tool_button(name: str, tip: str, clicked: Optional[Callable] = None, checkable: bool = False, size: int = 18) -> QToolButton:
    button = QToolButton()
    button.setIcon(icon(name, on=COLORS["icon_on"] if checkable else ""))
    button.setIconSize(QSize(size, size))
    button.setToolTip(tip)
    button.setAccessibleName(tip)
    button.setCheckable(checkable)
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    if clicked is not None:
        button.clicked.connect(clicked)
    return button


def main_window(widget: QWidget) -> QWidget:
    window = widget.window()
    return window.parentWidget() if isinstance(window, QDockWidget) and window.parentWidget() is not None else window


def dim_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("dim")
    return label


@sound
class _Name(QLabel):

    def __init__(self, text: str, field: "NumberField"):
        super().__init__(text)
        self._field, self._from = field, None
        self.setCursor(Qt.CursorShape.SizeHorCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._from = (event.globalPosition().x(), self._field.value())

    def mouseMoveEvent(self, event):
        if self._from is not None:
            step = 10 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
            box = self._field.box
            box.setValue(type(box.value())(self._from[1] + (event.globalPosition().x() - self._from[0]) / 2 * step * box.singleStep()))

    def mouseReleaseEvent(self, _event):
        self._from = None


@sound
class _Scale(QWidget):
    HIGH, STEP = 25, 21

    def __init__(self, field: "NumberField", label: str, filled: bool):
        super().__init__()
        self.setObjectName("scale")
        self.setFixedHeight(self.HIGH)
        self.setMinimumWidth(118)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.field, self.label, self.filled, self._fine, self._held = field, label, filled, None, ""
        self.setMouseTracking(True)
        self.setToolTip(label)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 1, 2 * self.STEP + 1, 1)
        row.setSpacing(0)
        row.addStretch(1)
        row.addWidget(field.box)

    def _bar(self) -> QRect:
        return self.rect().adjusted(0, 0, -2 * self.STEP, 0)

    def paintEvent(self, _event):
        f, bar, on = self.field, self._bar(), self.isEnabled()
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            shape = QPainterPath()
            shape.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
            p.fillPath(shape, QColor(COLORS["frame_bg"]))
            p.save()
            p.setClipPath(shape)
            p.fillRect(bar, QColor(COLORS["bar_empty"]))
            if self.filled and on:
                full = QRect(bar)
                full.setWidth(round(bar.width() * f.part()))
                p.fillRect(full, QColor("#646464"))
            p.restore()
            p.setPen(QColor(COLORS["border"]))
            for x in (bar.right() + 1, bar.right() + 1 + self.STEP):
                p.drawLine(x, 1, x, self.height() - 2)
            p.drawPath(shape)
            room = bar.adjusted(6, 0, -f.box.width(), 0)
            p.setPen(QColor(COLORS["text" if on else "text_muted"]))
            p.drawText(room, Qt.AlignmentFlag.AlignVCenter, p.fontMetrics().elidedText(self.label, Qt.TextElideMode.ElideRight, room.width()))
            for i, there in enumerate((f.box.value() > f.box.minimum(), f.box.value() < f.box.maximum())):
                c = QPointF(bar.right() + 1.5 + self.STEP * (i + 0.5), self.height() / 2)
                p.setPen(QPen(QColor(COLORS["text"] if there and on else "#646464"), 2))
                p.drawLine(c - QPointF(5, 0), c + QPointF(5, 0))
                if i:
                    p.drawLine(c - QPointF(0, 5), c + QPointF(0, 5))

    def mousePressEvent(self, event):
        at, bar = event.position(), self._bar()
        if at.x() > bar.right():
            by = self.field.box.singleStep() * (5 if event.modifiers() & Qt.KeyboardModifier.ControlModifier else 1)
            self.field.box.setValue(self.field.box.value() + (by if at.x() > bar.right() + self.STEP else -by))
            return
        self._held = "bar"
        fine = event.button() == Qt.MouseButton.RightButton or event.modifiers() & Qt.KeyboardModifier.ControlModifier or not self.filled
        self._fine = (at.x(), self.field.value()) if fine else None
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        if not self._held:
            return
        x, box = event.position().x(), self.field.box
        if self._fine is not None:
            box.setValue(type(box.value())(self._fine[1] + (x - self._fine[0]) / 4 * box.singleStep()))
        else:
            self.field.take_part(min(1.0, max(0.0, x / max(1, self._bar().width() - 1))))

    def mouseReleaseEvent(self, _event):
        self._held = ""


class NumberField(QWidget):
    changed = Signal(object)

    def __init__(self, label: str, value, low, high, unit: str = "", whole: bool = True, slider: bool = True,
                 curved: bool = False, upright: bool = False, slider_width: int = 84, plain: bool = False, parent=None):
        super().__init__(parent)
        self._whole, self._curved, self._low, self._high = whole, curved, low, high
        self._setting = False
        self._scale = self._pull = None
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        look = look_of()
        pulled = look == "photoshop"
        name = _Name(label if upright or plain else f"{label}:", self) if pulled else dim_label(label)
        row.addWidget(name)
        self.box = QSpinBox() if whole else QDoubleSpinBox()
        self.box.setRange(low, high)
        self.box.setKeyboardTracking(False)
        self.box.setAccessibleName(label)
        self.box.setAlignment(Qt.AlignmentFlag.AlignRight)
        if not whole:
            self.box.setDecimals(2 if high <= 20 else 1)
            self.box.setSingleStep(0.05 if high <= 20 else 0.5)
        if unit:
            self.box.setSuffix(unit if unit in "%°" else f" {unit}")
        self.box.setFixedWidth(66 if not whole or high > 999 or unit == "px" else 56)
        self.slider = None
        self.box.valueChanged.connect(self._typed)
        self.box.editingFinished.connect(self._leave)
        if look == "gimp" and high - low <= 5000 and (slider or upright):
            name.hide()
            self.box.setSuffix("")
            self.box.setFixedWidth(46 if high > 999 or not whole else 36)
            self._scale = _Scale(self, label, slider or low >= 0 and high <= 100)
            row.addWidget(self._scale, 1)
            self.set(value)
            return
        if plain:
            self.box.setFixedWidth(46)
            self.box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        elif pulled and not upright and high - low <= 5000:
            self._box_with_slider(row)
            self.set(value)
            return
        if slider:
            self.slider = Slider()
            self.slider.setRange(0, 1000)
            self.slider.valueChanged.connect(self._slid)
            if upright:
                self.slider.setMinimumWidth(70)
            else:
                self.slider.setMinimumWidth(36)
                self.slider.setMaximumWidth(slider_width)
            row.addWidget(self.slider, 1)
        elif upright:
            row.addStretch(1)
        if upright:
            name.setMinimumWidth(74)
        row.addWidget(self.box)
        self.set(value)

    def _box_with_slider(self, row: QHBoxLayout) -> None:
        frame = QFrame()
        frame.setObjectName("value_box")
        frame.setFixedHeight(24)
        inner = QHBoxLayout(frame)
        inner.setContentsMargins(1, 0, 1, 0)
        inner.setSpacing(0)
        inner.addWidget(self.box)
        self.box.setFixedWidth(62 if self._high > 999 else 48)
        more = tool_button("arrow_down", self.box.accessibleName(), self._pull_up, size=10)
        more.setFixedSize(16, 20)
        inner.addWidget(more)
        row.setSpacing(5)
        row.addWidget(frame)

    def _pull_up(self) -> None:
        menu, slider = QMenu(self), Slider()
        slider.setRange(0, 1000)
        slider.setFixedWidth(160)
        slider.setValue(round(1000 * self.part()))
        slider.valueChanged.connect(lambda at: self.take_part(at / 1000))
        host = QWidget()
        host.setObjectName("bare")
        inside = QHBoxLayout(host)
        inside.setContentsMargins(8, 4, 8, 4)
        inside.addWidget(slider)
        action = QWidgetAction(menu)
        action.setDefaultWidget(host)
        menu.addAction(action)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(self.mapToGlobal(QPoint(self.width() - 176, self.height() + 2)))

    def part(self) -> float:
        t = max(0.0, min(1.0, (self.box.value() - self._low) / max(1e-9, self._high - self._low)))
        return t ** (1 / 3) if self._curved else t

    def take_part(self, t: float) -> None:
        self.box.setValue(type(self.box.value())(round(self._low + (t ** 3 if self._curved else t) * (self._high - self._low), 2)))

    def _leave(self) -> None:
        window = main_window(self)
        if hasattr(window, "canvas") and self.box.hasFocus():
            window.canvas.setFocus()

    def value(self):
        return self.box.value()

    def set(self, value) -> None:
        self._setting = True
        self.box.setValue(int(round(value)) if self._whole else value)
        if self.slider is not None:
            t = (value - self._low) / (self._high - self._low)
            self.slider.setValue(round(1000 * (max(0, t) ** (1 / 3) if self._curved else t)))
        if self._scale is not None:
            self._scale.update()
        self._setting = False

    def _slid(self, position: int) -> None:
        if self._setting:
            return
        t = position / 1000
        value = self._low + (t ** 3 if self._curved else t) * (self._high - self._low)
        self._setting = True
        self.box.setValue(int(round(value)) if self._whole else value)
        self._setting = False
        self.changed.emit(self.box.value())

    def _typed(self, value) -> None:
        if not self._setting:
            self.set(value)
            self.changed.emit(value)


@sound
class _Bar(QWidget):
    moved = Signal(int)

    def __init__(self, low: int, high: int, unit: str):
        super().__init__()
        self.low, self.high, self.unit, self.value = low, high, unit, low
        self.wide = 130
        self.setFixedHeight(23)
        self.setMinimumWidth(70)
        self.setMaximumWidth(174)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(self.wide, 23)

    def paintEvent(self, _event):
        text = f"{self.value}{self.unit}"
        with QPainter(self) as p:
            p.fillRect(self.rect(), QColor(COLORS["bar_empty"]))
            p.setPen(QColor(COLORS["bar_text"]))
            place = self.rect().adjusted(6, 0, -4, 0)
            p.drawText(place, Qt.AlignmentFlag.AlignVCenter, text)
            full = self.rect()
            full.setWidth(round(self.width() * (self.value - self.low) / max(1, self.high - self.low)))
            p.setClipRect(full)
            p.fillRect(full, QColor(COLORS["accent"]))
            p.setPen(QColor(COLORS["accent_text"]))
            p.drawText(place, Qt.AlignmentFlag.AlignVCenter, text)

    def mousePressEvent(self, event):
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            part = min(1.0, max(0.0, event.position().x() / max(1, self.width() - 1)))
            self.moved.emit(round(self.low + part * (self.high - self.low)))


def _stepper(sign: str, tip: str, run: Callable) -> QToolButton:
    button = tool_button(sign, tip, size=12)
    button.setIcon(color_icon(sign))
    button.setFixedSize(18, 20)
    button.setObjectName("step")
    button.setAutoRepeat(True)
    button.clicked.connect(lambda _c=False: run(5 if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier else 1))
    return button


class BarField(QWidget):
    changed = Signal(object)

    def __init__(self, label: str, value: int, low: int, high: int, unit: str, parent=None):
        super().__init__(parent)
        self.setObjectName("bare")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(3)
        row.addWidget(QLabel(f"{label}:"))
        self.bar = _Bar(low, high, unit)
        self.bar.setAccessibleName(label)
        row.addWidget(_stepper("minus", L("Less (Ctrl: five at once)"), lambda by: self.take(self.bar.value - by)))
        row.addWidget(self.bar)
        row.addWidget(_stepper("plus", L("More (Ctrl: five at once)"), lambda by: self.take(self.bar.value + by)))
        self.bar.moved.connect(self.take)
        self.put(value)

    def take(self, value: int) -> None:
        value = min(self.bar.high, max(self.bar.low, value))
        if value != self.bar.value:
            self.put(value)
            self.changed.emit(value)

    def put(self, value) -> None:
        self.bar.value = int(round(value))
        self.bar.update()


_SIZES = (*range(1, 16), *range(20, 100, 5), *range(100, 300, 25), *range(300, 1000, 100), 1000, 1500, 2000)


class SizeField(QWidget):
    changed = Signal(object)

    def __init__(self, label: str, value: int, low: int, high: int, parent=None):
        super().__init__(parent)
        self.setObjectName("bare")
        self._low, self._high, self._value = int(low), int(high), int(value)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(3)
        row.addWidget(QLabel(f"{label}:"))
        self.box = QComboBox()
        self.box.setEditable(True)
        self.box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.box.addItems([str(size) for size in _SIZES if low <= size <= high])
        self.box.setMaxVisibleItems(24)
        self.box.setFixedWidth(68)
        self.box.setAccessibleName(label)
        self.box.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.box.lineEdit().setValidator(QIntValidator(1, 99999, self.box))
        self.box.setCompleter(None)
        row.addWidget(_stepper("minus", L("Smaller (Ctrl: five at once)"), lambda by: self.take(self._value - by)))
        row.addWidget(self.box)
        row.addWidget(_stepper("plus", L("Larger (Ctrl: five at once)"), lambda by: self.take(self._value + by)))
        self.box.activated.connect(lambda _i: self._typed())
        self.box.lineEdit().editingFinished.connect(self._leave)
        self.put(value)

    def _typed(self) -> None:
        text = self.box.currentText()
        self.take(int(text)) if text.isdigit() else self.put(self._value)

    def _leave(self) -> None:
        self._typed()
        window = main_window(self)
        if hasattr(window, "canvas") and self.box.lineEdit().hasFocus():
            window.canvas.setFocus()

    def take(self, value: int) -> None:
        value = min(self._high, max(self._low, value))
        changed = value != self._value
        self.put(value)
        if changed:
            self.changed.emit(value)

    def put(self, value) -> None:
        self._value = int(round(value))
        self.box.setEditText(str(self._value))


@sound
class FlatButton(QToolButton):

    def __init__(self):
        super().__init__()
        self.setObjectName("flat")
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.sign = None
        self.says = True

    def sizeHint(self):
        width = (20 if self.sign is not None else 0) + (self.fontMetrics().horizontalAdvance(self.text()) + 2 if self.says else 0)
        return QSize(width + 18, 22)

    minimumSizeHint = sizeHint

    def paintEvent(self, _event):
        with QPainter(self) as p:
            if self.underMouse() and self.isEnabled():
                p.fillRect(self.rect(), QColor(COLORS["card_hover"]))
            x = 2
            if self.sign is not None:
                p.drawPixmap(x, (self.height() - 18) // 2, self.sign)
                x += 20
            if self.says:
                p.setPen(QColor(COLORS["text" if self.isEnabled() else "text_muted"]))
                p.drawText(self.rect().adjusted(x, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, self.text())
            right, middle = self.width() - 5, self.height() // 2
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(COLORS["text"]))
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.drawPolygon(QPolygonF([QPointF(right - 6, middle - 1), QPointF(right, middle - 1), QPointF(right - 3, middle + 2)]))


class MenuField(QWidget):
    changed = Signal(object)

    def __init__(self, label: str, value, choices, signs: tuple = (), say: str = "all", parent=None):
        super().__init__(parent)
        self.setObjectName("bare")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        if say in ("all", "name"):
            row.addWidget(QLabel(f"{label}:"))
        self.button = FlatButton()
        self.button.says = say in ("all", "value")
        self._signs = signs if len(signs) != 1 else signs * len(choices)
        self.button.setAccessibleName(label)
        self._name = label
        menu = QMenu(self.button)
        self._group = QActionGroup(menu)
        self._actions = []
        for i, (item, text) in enumerate(choices):
            action = menu.addAction(text)
            if len(signs) > 1:
                action.setIcon(color_icon(signs[i]))
            action.setCheckable(True)
            self._group.addAction(action)
            action.triggered.connect(lambda _c=False, v=item: self._take(v))
            self._actions.append((item, action))
        self.button.setMenu(menu)
        row.addWidget(self.button)
        self.put(value)

    def _take(self, value) -> None:
        self.put(value)
        self.changed.emit(value)

    def put(self, value) -> None:
        for i, (item, action) in enumerate(self._actions):
            if item == value:
                action.setChecked(True)
                self.button.sign = color_pixmap(self._signs[i], 18) if self._signs else None
                self.button.setText(action.text())
                self.button.updateGeometry()
                self.button.update()
                self.button.setToolTip(f"{self._name}: {action.text()}")
                return


class BoxField(QWidget):
    changed = Signal(object)

    def __init__(self, label: str, value, choices, parent=None):
        super().__init__(parent)
        self.setObjectName("bare")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        row.addWidget(QLabel(f"{label}:"))
        self.box = QComboBox()
        for item, text in choices:
            sign = _pattern_icon(item)
            self.box.addItem(sign, text, item) if sign is not None else self.box.addItem(text, item)
        self.box.setMaxVisibleItems(24)
        self.box.setFixedWidth(120)
        self.box.view().setMinimumWidth(230)
        self.box.setAccessibleName(label)
        self.box.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.box.activated.connect(lambda i: self.changed.emit(self.box.itemData(i)))
        row.addWidget(self.box)
        self.put(value)

    def put(self, value) -> None:
        self.box.setCurrentIndex(max(0, self.box.findData(value)))


def _pattern_icon(name: str) -> Optional[QIcon]:
    if name not in patterns.PATTERNS:
        return None
    texels = patterns.tile(name, QColor("#ffffff"), QColor("#202020"))[:16, :16]
    return QIcon(QPixmap.fromImage(image_of(np.ascontiguousarray(texels)).copy()))


class AngleField(QWidget):
    changed = Signal(object)

    def __init__(self, label: str, value: float, low: float, high: float, upright: bool = False, parent=None):
        super().__init__(parent)
        self.box = NumberField(label, value, low, high, "°", False, False, upright=upright)
        self.dial = _Dial(self.box)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(self.box, 1)
        row.addWidget(self.dial)
        self.dial.turned.connect(self._turned)
        self.box.changed.connect(lambda v: (self.dial.update(), self.changed.emit(v)))

    def _turned(self, value: float) -> None:
        self.box.set(value)
        self.changed.emit(self.box.value())

    def put(self, value) -> None:
        self.box.set(value)
        self.dial.update()


@sound
class _Dial(QWidget):
    turned = Signal(float)

    def __init__(self, box: NumberField):
        super().__init__()
        self.box = box
        self.setFixedSize(34, 34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor(COLORS["border"]), 1.5))
            p.setBrush(QColor(COLORS["card_bg"]))
            p.drawEllipse(QRectF(2, 2, 30, 30))
            turn = math.radians(self.box.value())
            end = QPointF(17 + 12 * math.cos(turn), 17 - 12 * math.sin(turn))
            p.setPen(QPen(QColor(COLORS["accent"]), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(17, 17), end)

    def mousePressEvent(self, event):
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        way = event.position() - QPointF(17, 17)
        if way.manhattanLength() > 2:
            value = math.degrees(math.atan2(-way.y(), way.x()))
            step = 15 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
            value = round(value / step) * step
            low, high = self.box.box.minimum(), self.box.box.maximum()
            self.turned.emit(min(high, max(low, value if value >= low else value + 360)))
            self.update()


class PointField(QWidget):
    changed = Signal(object)

    def __init__(self, label: str, value: tuple, picture=None, parent=None):
        super().__init__(parent)
        self._value = tuple(value)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        name = dim_label(label)
        name.setMinimumWidth(74)
        row.addWidget(name, 0, Qt.AlignmentFlag.AlignTop)
        self.pad = _Pad(self, picture)
        row.addWidget(self.pad)
        column = QVBoxLayout()
        column.setSpacing(4)
        self.boxes = []
        for axis, text in enumerate(("X", "Y")):
            box = NumberField(text, 0, -100, 100, "%", False, False)
            box.changed.connect(lambda v, i=axis: self._typed(i, v))
            self.boxes.append(box)
            column.addWidget(box)
        middle = QPushButton(L("Center"))
        middle.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        middle.clicked.connect(lambda: self.take((0.0, 0.0)))
        column.addWidget(middle)
        column.addStretch(1)
        row.addLayout(column)
        row.addStretch(1)
        self.put(value)

    def _typed(self, axis: int, value: float) -> None:
        now = list(self._value)
        now[axis] = value / 100
        self.take(tuple(now))

    def take(self, value: tuple) -> None:
        self.put(value)
        self.changed.emit(self._value)

    def put(self, value) -> None:
        self._value = tuple(min(1.0, max(-1.0, float(v))) for v in value)
        for box, v in zip(self.boxes, self._value):
            box.set(v * 100)
        self.pad.update()


@sound
class _Pad(QWidget):
    def __init__(self, field: PointField, picture=None):
        super().__init__()
        self.field, self.picture = field, picture
        size = QSize(120, 90)
        if picture is not None and not picture.isNull():
            size = (picture.size() / picture.devicePixelRatio()).scaled(150, 110, Qt.AspectRatioMode.KeepAspectRatio)
        self.setFixedSize(size)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def paintEvent(self, _event):
        with QPainter(self) as p:
            p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
            p.fillRect(self.rect(), QColor("#161616"))
            if self.picture is not None:
                p.setOpacity(0.7)
                p.drawPixmap(self.rect(), self.picture)
                p.setOpacity(1)
            w, h = self.width() - 1, self.height() - 1
            spot = QPointF((self.field._value[0] + 1) / 2 * w, (self.field._value[1] + 1) / 2 * h)
            for color, width in ((QColor(0, 0, 0, 170), 3), (QColor(COLORS["accent"]), 1.2)):
                p.setPen(QPen(color, width))
                p.drawLine(QPointF(spot.x(), 0), QPointF(spot.x(), h))
                p.drawLine(QPointF(0, spot.y()), QPointF(w, spot.y()))
            p.setPen(QPen(QColor(COLORS["border"]), 1))
            p.drawRect(0, 0, w, h)

    def mousePressEvent(self, event):
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        at = event.position()
        self.field.take((at.x() / (self.width() - 1) * 2 - 1, at.y() / (self.height() - 1) * 2 - 1))


class ColorField(QWidget):
    changed = Signal(object)

    def __init__(self, label: str, value: str, colors: Callable, upright: bool = False, parent=None):
        super().__init__(parent)
        self._value, self._colors = value, colors
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        name = dim_label(label)
        if upright:
            name.setMinimumWidth(74)
        row.addWidget(name)
        self.button = QPushButton()
        self.button.setFixedSize(64, 24)
        self.button.setAccessibleName(label)
        self.button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.button.clicked.connect(self._open)
        row.addWidget(self.button)
        self.text = dim_label("")
        row.addWidget(self.text)
        if upright:
            row.addStretch(1)
        self.put(value)

    def color(self) -> QColor:
        first, second = self._colors()
        return QColor(first if self._value == "first" else second if self._value == "second" else self._value[:7])

    def put(self, value) -> None:
        self._value = value if value in ("first", "second") or QColor(str(value)[:7]).isValid() else "first"
        color = self.color()
        self.button.setStyleSheet(f"QPushButton{{background:{color.name()};border:1px solid {COLORS['border']};border-radius:5px;}}")
        self.text.setText({"first": L("First color"), "second": L("Second color")}.get(self._value, color.name()))

    def take(self, value: str) -> None:
        self.put(value)
        self.changed.emit(self._value)

    def _open(self) -> None:
        from gui.skin_maker.colors import color_popup
        color_popup(self, self.button.mapToGlobal(self.button.rect().bottomLeft()), self.color(), lambda c: self.take(c.name()),
                    [(L("First color"), lambda: self.take("first")), (L("Second color"), lambda: self.take("second"))])


class IconsField(QWidget):
    changed = Signal(object)

    def __init__(self, label: str, value, choices, signs: tuple, upright: bool, parent=None):
        super().__init__(parent)
        self.setObjectName("bare")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(1)
        if upright:
            row.addWidget(QLabel(f"{label}:"))
            row.addSpacing(6)
        self._group, self._buttons = QButtonGroup(self), {}
        for (item, text), sign in zip(choices, signs):
            button = tool_button(sign, text, checkable=True, size=16)
            button.clicked.connect(lambda _c=False, v=item: self.changed.emit(v))
            self._group.addButton(button)
            self._buttons[item] = button
            row.addWidget(button)
        if upright:
            row.addStretch(1)
        self.put(value)

    def put(self, value) -> None:
        if value in self._buttons:
            self._buttons[value].setChecked(True)


def _named(label: str, widget: QWidget, upright: bool, stretch: int = 0) -> QWidget:
    if look_of() == "gimp" and isinstance(widget, QComboBox):
        host = QFrame()
        host.setObjectName("value_box")
        row = QHBoxLayout(host)
        row.setContentsMargins(6, 0, 0, 0)
        row.setSpacing(4)
        row.addWidget(QLabel(label))
        row.addWidget(widget, 1)
        widget.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        widget.setMinimumContentsLength(5)
        return host
    host = QWidget()
    host.setObjectName("bare")
    row = QHBoxLayout(host)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(6)
    name = QLabel(f"{label}:") if look_of() == "photoshop" and not upright else dim_label(label)
    if upright:
        name.setMinimumWidth(74)
    row.addWidget(name)
    row.addWidget(widget, stretch)
    if upright and not stretch:
        row.addStretch(1)
    return host


def field_for(setting, value, changed: Callable, upright: bool, colors: Optional[Callable] = None, picture=None) -> QWidget:
    label, kind, look = L(setting.label), setting.kind, getattr(setting, "look", "")
    if look:
        if look == "bar":
            field = BarField(label, value, setting.low, setting.high, setting.unit)
        elif look == "size":
            field = SizeField(label, value, setting.low, setting.high)
        elif look == "box":
            field = BoxField(label, value, [(item, L(text)) for item, text in setting.choices])
        else:
            field = MenuField(label, value, [(item, L(text)) for item, text in setting.choices], setting.signs, setting.say)
        field.changed.connect(changed)
        return field
    if kind == "bool":
        box = QCheckBox(label)
        box.setChecked(bool(value))
        box.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        box.toggled.connect(changed)
        box.put = lambda v: (box.blockSignals(True), box.setChecked(bool(v)), box.blockSignals(False))
        return box
    if kind == "choice" and look_of() and getattr(setting, "signs", ()):
        field = IconsField(label, value, [(item, L(text)) for item, text in setting.choices], setting.signs, upright)
        field.changed.connect(changed)
        return field
    if kind in ("choice", "font"):
        combo = QComboBox()
        combo.setAccessibleName(label)
        combo.setMaxVisibleItems(20)
        if kind == "font":
            for family in QFontDatabase.families():
                if not family.startswith("@"):
                    combo.addItem(family, family)
            combo.setFixedWidth(170)
        else:
            for item, text in setting.choices:
                combo.addItem(L(text), item)
        combo.setCurrentIndex(max(0, combo.findData(value)))
        combo.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        combo.currentIndexChanged.connect(lambda i: changed(combo.itemData(i)))
        host = _named(label, combo, upright, 1 if upright else 0)
        host.put = lambda v: (combo.blockSignals(True), combo.setCurrentIndex(max(0, combo.findData(v))), combo.blockSignals(False))
        return host
    if kind == "table":
        return _table_field(label, value, changed, upright)
    if kind == "text":
        line = QLineEdit(str(value))
        line.setAccessibleName(label)
        line.textChanged.connect(changed)
        host = _named(label, line, upright, 1)
        host.put = lambda v: (line.blockSignals(True), line.setText(str(v)), line.blockSignals(False))
        return host
    if kind == "seed":
        button = QPushButton(icon("dice"), L("New pattern"))
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(lambda: changed(random.randrange(1, 1 << 30)))
        host = _named(label, button, upright)
        host.put = lambda _v: None
        return host
    if kind == "angle":
        field = AngleField(label, value, setting.low, setting.high, upright)
    elif kind == "point":
        field = PointField(label, value, picture)
    elif kind == "color":
        field = ColorField(label, value, colors or (lambda: ("#000000", "#ffffff")), upright)
    else:
        field = NumberField(label, value, setting.low, setting.high, setting.unit, kind == "int", getattr(setting, "slider", True),
                            setting.curved, upright)
        field.put = field.set
    field.changed.connect(changed)
    return field


def _table_field(label: str, value: str, changed: Callable, upright: bool) -> QWidget:
    from PySide6.QtWidgets import QFileDialog

    from core.skin_maker import lookup
    combo = QComboBox()
    combo.setAccessibleName(label)
    combo.setMaxVisibleItems(20)
    combo.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
    host = _named(label, combo, upright, 1 if upright else 0)
    state = {"value": value, "makes": [], "at": 0}

    def fill():
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(L("None"))
        state["makes"] = [lambda: ""]
        name = state["value"].partition("|")[0]
        for title, make in lookup.listed():
            combo.addItem(L(title) if title in lookup.LOOKS else title, title)
            state["makes"].append(make)
        at = combo.findData(name) if name else 0
        if at < 0:
            combo.addItem(name, name)
            state["makes"].append(lambda kept=state["value"]: kept)
            at = combo.count() - 1
        combo.insertSeparator(combo.count())
        combo.addItem(L("From a file..."))
        combo.setCurrentIndex(at)
        state["at"] = at
        combo.blockSignals(False)

    def take(i):
        try:
            if i == combo.count() - 1:
                path, _kind = QFileDialog.getOpenFileName(main_window(combo), L("Color table"), "", L("Color tables") + " (*.cube)")
                if not path:
                    combo.blockSignals(True)
                    combo.setCurrentIndex(state["at"])
                    combo.blockSignals(False)
                    return
                state["value"] = lookup.from_file(path)
            else:
                state["value"] = state["makes"][i]()
        except (OSError, ValueError) as e:
            print(f"[WARNING] skin_maker: colour table: {type(e).__name__}: {e}")
            notify(main_window(combo), L("This file could not be read."), kind="warning")
        fill()
        changed(state["value"])

    def put(v):
        state["value"] = v
        fill()
    combo.activated.connect(take)
    host.put = put
    fill()
    return host


def fill_modes(box: QComboBox, group: bool) -> None:
    box.clear()
    if group:
        box.addItem(L("Pass through"), "pass")
        box.insertSeparator(box.count())
    for name, (label, _mode) in MODES.items():
        box.addItem(L(label), name)
        if name in LINES:
            box.insertSeparator(box.count())
