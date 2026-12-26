from __future__ import annotations

from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLineEdit, QMenu, QPushButton, QScrollArea, QSizePolicy, QToolTip, QVBoxLayout,
                               QWidget, QWidgetAction)

from core.skin_maker import presets
from core.skin_maker.tiles import image_of
from gui.skin_maker.fields import NumberField, dim_label, tool_button
from gui.skin_maker.kit import COLORS, L, look_of, sound
from gui.skin_maker.session import Session


def color_popup(parent: QWidget, at: QPoint, color: QColor, chosen: Callable, more: list = ()) -> None:
    menu, inner = QMenu(parent), QWidget()
    column = QVBoxLayout(inner)
    column.setContentsMargins(10, 8, 10, 10)
    square, code = Square(), QLineEdit()
    square.setFixedSize(230, 150)
    square.set(color)
    code.setMaxLength(7)
    code.setText(color.name())

    def take(c):
        code.setText(c.name())
        chosen(c)

    def typed():
        c = QColor(code.text() if code.text().startswith("#") else "#" + code.text())
        if c.isValid():
            square.set(c)
            chosen(c)
    square.chosen.connect(take)
    code.editingFinished.connect(typed)
    column.addWidget(square)
    if more:
        row = QHBoxLayout()
        for text, run in more:
            button = QPushButton(text)
            button.clicked.connect(lambda _c=False, go=run: (go(), menu.close()))
            row.addWidget(button)
        column.addLayout(row)
    column.addWidget(code)
    action = QWidgetAction(menu)
    action.setDefaultWidget(inner)
    menu.addAction(action)
    menu.exec(at)
    menu.deleteLater()


@sound
class Square(QWidget):
    chosen = Signal(QColor)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(150, 84)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.hue, self.saturation, self.value, self.alpha = 24, 255, 255, 255
        self._on, self._image, self._image_hue = "", None, -1

    def set(self, color: QColor) -> None:
        if color.hsvHue() >= 0 and color.hsvSaturation() > 0:
            self.hue = color.hsvHue()
        self.saturation, self.value, self.alpha = color.hsvSaturation(), color.value(), color.alpha()
        self.update()

    def _areas(self) -> tuple:
        w, h = self.width(), self.height()
        return QRectF(1, 1, w - 28, h - 2), QRectF(w - 19, 1, 18, h - 2)

    def paintEvent(self, _event):
        square, strip = self._areas()
        if self._image_hue != self.hue:
            c = QColor.fromHsv(self.hue, 255, 255)
            s, v = np.linspace(0, 1, 64)[None, :, None], np.linspace(1, 0, 64)[:, None, None]
            full = np.array([c.blue(), c.green(), c.red()], np.float32)
            texels = np.full((64, 64, 4), 255, np.uint8)
            texels[..., :3] = (255 + (full - 255) * s) * v
            self._image = QImage(texels.tobytes(), 64, 64, 256, QImage.Format.Format_RGB32).copy()
            self._image_hue = self.hue
        up = look_of() == "photoshop"
        with QPainter(self) as p:
            p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
            p.drawImage(square, self._image)
            colors = QLinearGradient(strip.topLeft(), strip.bottomLeft())
            for i in range(7):
                colors.setColorAt(1 - i / 6 if up else i / 6, QColor.fromHsv(i * 60 % 360, 255, 255))
            p.fillRect(strip, colors)
            x = square.left() + self.saturation / 255 * square.width()
            y = square.bottom() - self.value / 255 * square.height()
            for color, radius in ((QColor(0, 0, 0), 6.5), (QColor(255, 255, 255), 5.5)):
                p.setPen(QPen(color, 1.4))
                p.drawEllipse(QPointF(x, y), radius, radius)
            y = strip.top() + (1 - self.hue / 360 if up else self.hue / 360) * strip.height()
            for color, w in ((QColor(0, 0, 0), 4), (QColor(255, 255, 255), 2)):
                p.setPen(QPen(color, w))
                p.drawLine(QPointF(strip.left(), y), QPointF(strip.right(), y))

    def mousePressEvent(self, event):
        self._on = "strip" if event.position().x() > self._areas()[0].right() + 4 else "square"
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        square, strip = self._areas()
        at = event.position()
        if self._on == "strip":
            down = (at.y() - strip.top()) / strip.height()
            self.hue = int(min(359, max(0, (1 - down if look_of() == "photoshop" else down) * 360)))
        else:
            self.saturation = int(min(255, max(0, (at.x() - square.left()) / square.width() * 255)))
            self.value = int(min(255, max(0, (square.bottom() - at.y()) / square.height() * 255)))
        self.update()
        self.chosen.emit(QColor.fromHsv(self.hue, self.saturation, self.value, self.alpha))


@sound
class Pair(QWidget):
    chosen = Signal(bool)

    def __init__(self, session: Session, parent=None):
        super().__init__(parent)
        self.session, self.second = session, False
        self.setFixedSize(54, 44)
        self.setToolTip(L("First and second color. Click one to change it."))

    def paintEvent(self, _event):
        with QPainter(self) as p:
            for color, area, active in ((self.session.second, QRectF(20, 13, 30, 28), self.second),
                                        (self.session.first, QRectF(3, 3, 30, 28), not self.second)):
                p.fillRect(area, QColor("#ffffff"))
                p.fillRect(QRectF(area.left(), area.top(), area.width() / 2, area.height() / 2), QColor("#b0b0b0"))
                p.fillRect(area, color)
                p.setPen(QPen(QColor(COLORS["accent"] if active else COLORS["border"]), 2 if active else 1))
                p.drawRect(area)

    def mousePressEvent(self, event):
        at = event.position()
        self.second = not QRectF(3, 3, 30, 28).contains(at)
        self.update()
        self.chosen.emit(self.second)


@sound
class Wheel(QWidget):
    chosen = Signal(QColor)
    _image: Optional[QImage] = None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(150, 150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.hue, self.saturation, self.value, self.alpha = 0, 0, 0, 255

    def set(self, color: QColor) -> None:
        if color.hsvHue() >= 0 and color.hsvSaturation() > 0:
            self.hue = color.hsvHue()
        self.saturation, self.value, self.alpha = color.hsvSaturation(), color.value(), color.alpha()
        self.update()

    def _place(self) -> tuple:
        radius = min(self.width(), self.height()) / 2 - 3
        return QPointF(self.width() / 2, self.height() / 2), radius

    @classmethod
    def _made(cls) -> QImage:
        if cls._image is None:
            side = 320
            y, x = np.mgrid[0:side, 0:side] - (side - 1) / 2
            far = np.hypot(x, y) / (side / 2 - 1)
            sixth = np.degrees(np.arctan2(y, x)) % 360 / 60
            pure = np.stack([np.clip(np.abs((sixth + shift) % 6 - 3) - 1, 0, 1) for shift in (2, 4, 0)], -1)
            texels = np.empty((side, side, 4), np.uint8)
            alpha = np.clip((1 - far) * side / 2 + 0.5, 0, 1)
            texels[..., :3] = (1 - (1 - pure) * np.clip(far, 0, 1)[..., None]) * 255 * alpha[..., None]
            texels[..., 3] = alpha * 255
            cls._image = image_of(texels).copy()
        return cls._image

    def paintEvent(self, _event):
        middle, radius = self._place()
        with QPainter(self) as p:
            p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
            p.drawImage(QRectF(middle.x() - radius, middle.y() - radius, 2 * radius, 2 * radius), self._made())
            turn, far = np.radians(self.hue), self.saturation / 255 * radius
            spot = middle + QPointF(np.cos(turn) * far, np.sin(turn) * far)
            for color, r in ((QColor(255, 255, 255), 5.5), (QColor(0, 0, 0), 4.2)):
                p.setPen(QPen(color, 1.5))
                p.drawEllipse(spot, r, r)

    def mousePressEvent(self, event):
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        middle, radius = self._place()
        way = event.position() - middle
        if self.value == 0:
            self.value = 255
        self.hue = int(np.degrees(np.arctan2(way.y(), way.x())) % 360)
        self.saturation = int(min(1.0, np.hypot(way.x(), way.y()) / radius) * 255)
        self.update()
        self.chosen.emit(QColor.fromHsv(self.hue, self.saturation, self.value, self.alpha))


class ColorPanel(QWidget):

    def __init__(self, session: Session, parent=None):
        super().__init__(parent)
        self.session, self._setting = session, False
        column = QVBoxLayout(self)
        column.setContentsMargins(8, 8, 8, 8)
        column.setSpacing(7)
        self.square = Square()
        self.square.chosen.connect(self._choose)
        flat = look_of() == "photoshop"
        row = QHBoxLayout()
        self.pair = Pair(session)
        self.pair.chosen.connect(lambda _s: self.show_colors())
        if flat:
            top = QHBoxLayout()
            top.addWidget(self.pair, 0, Qt.AlignmentFlag.AlignTop)
            top.addWidget(self.square, 1)
            column.addLayout(top, 1)
        else:
            column.addWidget(self.square, 1)
            row.addWidget(self.pair)
        row.addWidget(tool_button("swap", L("Swap the colors"), session.swap_colors, size=16))
        self.hex = QLineEdit()
        self.hex.setMaxLength(9)
        self.hex.setFixedWidth(74)
        self.hex.setAccessibleName(L("Color code"))
        self.hex.editingFinished.connect(self._typed)
        self._more = tool_button("more", L("Red, green and blue as numbers"), checkable=True, size=16)
        self._more.toggled.connect(self._show_numbers)
        row.addWidget(self._more)
        if not flat:
            row.addStretch(1)
        row.addWidget(dim_label("#"))
        row.addWidget(self.hex)
        column.addLayout(row)
        self.parts = {}
        for key, name, high, unit in (("red", L("Red"), 255, ""), ("green", L("Green"), 255, ""), ("blue", L("Blue"), 255, ""),
                                      ("hue", L("Hue"), 359, "°"), ("saturation", L("Saturation"), 100, "%"),
                                      ("value", L("Brightness"), 100, "%"), ("alpha", L("Opacity"), 100, "%")):
            short = flat and key in ("red", "green", "blue")
            field = NumberField(name[:1] if short else name, 0, 0, high, unit, slider=not short, upright=not short, plain=short)
            field.changed.connect(lambda _v, k=key: self._mix(k))
            self.parts[key] = field
            field.setToolTip(name)
            (row if short else column).addWidget(field)
        if flat:
            row.addStretch(1)
        self._always = ("red", "green", "blue") if flat else ("alpha",)
        session.colors_changed.connect(self.show_colors)
        self._show_numbers(False)
        self.show_colors()

    def _show_numbers(self, on: bool) -> None:
        for key, field in self.parts.items():
            field.setVisible(on or key in self._always)

    def switch(self) -> None:
        self.pair.second = not self.pair.second
        self.show_colors()

    def _color(self) -> QColor:
        return self.session.second if self.pair.second else self.session.first

    def _choose(self, color: QColor) -> None:
        self._setting = True
        (self.session.set_second if self.pair.second else self.session.set_first)(color)
        self._setting = False
        self._numbers()

    def _mix(self, key: str) -> None:
        p = {k: field.value() for k, field in self.parts.items()}
        alpha = round(p["alpha"] * 2.55)
        if key in ("hue", "saturation", "value"):
            color = QColor.fromHsv(int(p["hue"]), round(p["saturation"] * 2.55), round(p["value"] * 2.55), alpha)
            self.square.hue = int(p["hue"])
        else:
            color = QColor(int(p["red"]), int(p["green"]), int(p["blue"]), alpha)
        self._choose(color)
        self.square.set(self._color())

    def _typed(self) -> None:
        text = self.hex.text().strip().lstrip("#")
        if len(text) == 3:
            text = "".join(c * 2 for c in text)
        color = QColor(f"#{text}") if len(text) == 6 else QColor()
        if color.isValid():
            color.setAlpha(self._color().alpha())
            self._choose(color)
            self.square.set(self._color())
        else:
            self._numbers()

    def _numbers(self) -> None:
        c = self._color()
        for key, value in (("red", c.red()), ("green", c.green()), ("blue", c.blue()), ("alpha", c.alpha() / 2.55),
                           ("hue", c.hsvHue() if c.hsvSaturation() and c.hsvHue() >= 0 else self.square.hue),
                           ("saturation", c.hsvSaturation() / 2.55), ("value", c.value() / 2.55)):
            self.parts[key].set(value)
        self.hex.setText(c.name()[1:])
        self.pair.update()

    def show_colors(self) -> None:
        if not self._setting:
            self.square.set(self._color())
            self._numbers()


_SWATCHES = ("#000000", "#3b3b3b", "#7f7f7f", "#c3c3c3", "#ffffff", "#5b2a16", "#8a1c1c", "#c81e1e", "#ff3b30", "#ff6600",
             "#ff9f0a", "#ffd60a", "#ffee58", "#c6e03a", "#34c759", "#1e7d34", "#0b3d1f", "#00c7be", "#32ade6", "#007aff",
             "#0b3d91", "#101d42", "#5856d6", "#af52de", "#ff2d92", "#f7c1d4", "#d9c39a", "#a8752e")


@sound
class _Swatches(QWidget):
    pressed = Signal(object, str)

    def __init__(self):
        super().__init__()
        self.shown: list = []
        self.setAccessibleName(L("Swatches"))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def show_all(self, shown: list) -> None:
        self.shown = shown
        self.updateGeometry()
        self.update()

    def _steps(self) -> tuple:
        return (10, 23) if len(self.shown) <= 60 else (max(10, self.width() // 17), 17)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, _width):
        across, high = self._steps()
        return max(1, -(-len(self.shown) // across)) * high

    def sizeHint(self):
        return QSize(200, self.heightForWidth(self.width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.height() != self.heightForWidth(self.width()):
            self.updateGeometry()

    def _place(self, i: int) -> QRectF:
        across, high = self._steps()
        wide = (self.width() + 3) / across
        return QRectF(i % across * wide, i // across * high, wide - 3, high - 3)

    def _at(self, spot) -> int:
        across, high = self._steps()
        i = int(spot.y() // high) * across + min(across - 1, int(spot.x() * across / (self.width() + 3)))
        return i if 0 <= i < len(self.shown) else -1

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor(COLORS["border"]), 1))
            for i, (name, _title) in enumerate(self.shown):
                place = self._place(i)
                if place.intersects(QRectF(event.rect())):
                    p.setBrush(QColor(name))
                    p.drawRoundedRect(place.adjusted(0.5, 0.5, -0.5, -0.5), 3, 3)

    def mousePressEvent(self, event):
        i = self._at(event.position())
        if i >= 0:
            self.pressed.emit(event.button(), self.shown[i][0])

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            i = self._at(event.pos())
            name, title = self.shown[i] if i >= 0 else ("", "")
            QToolTip.showText(event.globalPos(), f"{title}\n{name}" if title else name, self)
            return True
        return super().event(event)


class SwatchesPanel(QWidget):

    def __init__(self, session: Session, parent=None):
        super().__init__(parent)
        self.session = session
        column = QVBoxLayout(self)
        column.setContentsMargins(8, 8, 8, 8)
        self.sets = QComboBox()
        self.sets.setAccessibleName(L("Set"))
        self.sets.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.sets.currentIndexChanged.connect(lambda _i: self.fill())
        column.addWidget(self.sets)
        self.grid = _Swatches()
        self.grid.pressed.connect(self._click)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.grid.setObjectName("bare")
        self.scroll.setWidget(self.grid)
        column.addWidget(self.scroll, 1)
        row = QHBoxLayout()
        row.addWidget(tool_button("add", L("Keep the first color here"), self._keep, size=16))
        self.more = tool_button("open", L("Add files..."), lambda _c=False: session.command("add_preset_files", presets.SWATCHES), size=16)
        row.addWidget(self.more)
        row.addWidget(dim_label(L("Right-click for the second color, middle-click to remove")), 1)
        column.addLayout(row)
        session.swatches_changed.connect(self.fill)
        session.presets_changed.connect(self.renew)
        self.renew()

    def renew(self) -> None:
        was, there = self.sets.currentData(), presets.listed(presets.SWATCHES)
        self.sets.blockSignals(True)
        self.sets.clear()
        self.sets.addItem(L("My own"), "")
        for one in there:
            self.sets.addItem(one.name, one.path)
        self.sets.setCurrentIndex(max(0, self.sets.findData(was)))
        self.sets.blockSignals(False)
        self.sets.setVisible(bool(there))
        self.fill()

    set_look = renew

    @property
    def colors(self) -> list:
        return [c for c in self.session.store.get("swatches", list(_SWATCHES)) if isinstance(c, str) and QColor(c).isValid()]

    def fill(self) -> None:
        path = self.sets.currentData()
        one = next((one for one in presets.listed(presets.SWATCHES) if one.path == path), None) if path else None
        self.grid.show_all([(c, "") for c in self.colors] if one is None else [
            (str(i.get("color")), str(i.get("name", ""))) for i in one.items if QColor(str(i.get("color"))).isValid()])

    def _click(self, button, name: str) -> None:
        if button == Qt.MouseButton.MiddleButton:
            if not self.sets.currentData():
                QTimer.singleShot(0, self, lambda: self._drop(name))
        else:
            (self.session.set_second if button == Qt.MouseButton.RightButton else self.session.set_first)(QColor(name))

    def _drop(self, name: str) -> None:
        if name in self.colors:
            self._save([c for c in self.colors if c != name])

    def _keep(self) -> None:
        name = self.session.first.name()
        if name not in self.colors:
            self._save(self.colors + [name])
        self.sets.setCurrentIndex(0)

    def _save(self, colors: list) -> None:
        self.session.store.set("swatches", colors)
        self.session.store.save()
        self.session.swatches_changed.emit()
