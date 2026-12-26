from __future__ import annotations

import os
from typing import Optional

import numpy as np
from PySide6.QtCore import QPointF, QRect, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (QAbstractSpinBox, QFrame, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QSpinBox,
                               QToolButton, QWidget)

from core.skin_maker import palettes
from gui.skin_maker.color_icons import color_icon
from gui.skin_maker.colors import Wheel
from gui.skin_maker.kit import COLORS, L, sound, web_folder
from gui.skin_maker.session import Session

_CELL, _ACROSS = 12, 16
_WIDE, _GAP, _NUMBERS = _CELL * _ACROSS, 22, 156


def _checks(p: QPainter, area: QRect, side: int = 4) -> None:
    p.fillRect(area, QColor("#ffffff"))
    p.save()
    p.setClipRect(area, Qt.ClipOperation.IntersectClip)
    for y in range(area.top(), area.bottom() + 1, side):
        for x in range(area.left() + (y - area.top()) // side % 2 * side, area.right() + 1, 2 * side):
            p.fillRect(x, y, side, side, QColor("#bdbdbd"))
    p.restore()


@sound
class _Pair(QWidget):
    FIRST, SECOND = QRect(0, 0, 35, 35), QRect(18, 18, 35, 35)
    SWAP, PLAIN = QRect(38, 0, 16, 16), QRect(0, 37, 16, 16)

    def __init__(self, window: "ColorsWindow"):
        super().__init__()
        self.window_, self.session = window, window.session
        self.setFixedSize(54, 54)
        self.setMouseTracking(True)
        self.setAccessibleName(L("Colors"))

    def paintEvent(self, _event):
        second = self.window_.second
        with QPainter(self) as p:
            order = [(self.SECOND, self.session.second, second), (self.FIRST, self.session.first, not second)]
            for area, color, active in order:
                p.fillRect(area, QColor("#000000"))
                p.fillRect(area.adjusted(1, 1, -1, -1), QColor("#ffffff"))
                inside = area.adjusted(2, 2, -2, -2)
                if color.alpha() < 255:
                    _checks(p, inside)
                p.fillRect(inside, color)
                if active:
                    p.setRenderHint(QPainter.RenderHint.Antialiasing)
                    low, middle = area.bottom() - 0.5, area.center().x() + 0.5
                    p.setPen(QPen(QColor("#000000" if color.lightness() > 150 and color.alpha() > 100 else "#ffffff"), 1))
                    p.setBrush(QColor("#ffffff"))
                    p.drawPolygon(QPolygonF([QPointF(middle - 4.5, low), QPointF(middle, low - 7), QPointF(middle + 4.5, low)]))
                    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            x, y = self.PLAIN.left(), self.PLAIN.top()
            for at, color in ((QRect(x + 5, y + 5, 9, 9), "#ffffff"), (QRect(x + 1, y + 1, 9, 9), "#000000")):
                p.fillRect(at, QColor("#8a8a8a"))
                p.fillRect(at.adjusted(1, 1, -1, -1), QColor(color))
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor("#4a86c5"), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.setBrush(Qt.BrushStyle.NoBrush)
            x, y = self.SWAP.left(), self.SWAP.top()
            path = QPainterPath(QPointF(x + 3, y + 5.5))
            path.cubicTo(QPointF(x + 8, y + 3.5), QPointF(x + 10.5, y + 6), QPointF(x + 9.5, y + 12))
            for a, tip, b in (((6, 2), (2.5, 5.5), (6.5, 8.5)), ((6.5, 9), (9.7, 12.7), (12.5, 8.8))):
                path.moveTo(QPointF(x + a[0], y + a[1]))
                path.lineTo(QPointF(x + tip[0], y + tip[1]))
                path.lineTo(QPointF(x + b[0], y + b[1]))
            p.drawPath(path)

    def _at(self, event) -> str:
        at = event.position().toPoint()
        return next((name for name, area in (("first", self.FIRST), ("second", self.SECOND), ("swap", self.SWAP), ("plain", self.PLAIN))
                     if area.contains(at)), "")

    def mouseMoveEvent(self, event):
        self.setToolTip({"first": L("First color"), "second": L("Second color"), "swap": L("Swap the colors") + " (X)",
                         "plain": L("Black and white colors")}.get(self._at(event), ""))

    def mousePressEvent(self, event):
        name = self._at(event)
        if name == "swap":
            self.session.swap_colors()
        elif name == "plain":
            self.session.set_first(QColor(0, 0, 0))
            self.session.set_second(QColor(255, 255, 255))
        elif name:
            self.window_.aim(name == "second")


@sound
class _SpokedWheel(Wheel):
    taken = Signal(QColor, bool)

    def __init__(self):
        super().__init__()
        self.setFixedSize(142, 142)

    def paintEvent(self, event):
        super().paintEvent(event)
        middle, radius = self._place()
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor(0, 0, 0, 14), 1))
            for i in range(24):
                turn = np.radians(i * 15)
                way = QPointF(np.cos(turn), np.sin(turn))
                p.drawLine(middle + way * radius * 0.2, middle + way * radius)

    def mouseMoveEvent(self, event):
        middle, radius = self._place()
        way, keys = event.position() - middle, event.modifiers()
        hue = np.degrees(np.arctan2(way.y(), way.x())) % 360
        far = min(1.0, np.hypot(way.x(), way.y()) / radius)
        if keys & Qt.KeyboardModifier.ShiftModifier:
            hue = round(hue / 15) * 15 % 360
        if self.value == 0:
            self.value = 255
        if not keys & Qt.KeyboardModifier.AltModifier:
            self.hue = int(hue) % 360
        if not keys & Qt.KeyboardModifier.ControlModifier:
            self.saturation = int(far * 255)
        self.update()
        buttons = event.buttons() or event.button()
        self.taken.emit(QColor.fromHsv(self.hue, self.saturation, self.value, self.alpha), bool(buttons & Qt.MouseButton.RightButton))


@sound
class _Strip(QWidget):
    moved = Signal(int)

    def __init__(self, high: int):
        super().__init__()
        self.high, self.value, self.colors, self.checked = high, 0, np.zeros((1, 2, 3)), False
        self.setFixedSize(73, 20)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def show_value(self, value: int, colors: list, checked: bool = False) -> None:
        self.value, self.colors, self.checked = value, colors, checked
        self.update()

    def paintEvent(self, _event):
        wide, bar = self.width() - 6, QRect(3, 3, self.width() - 6, 11)
        with QPainter(self) as p:
            if self.checked:
                _checks(p, bar)
            texels = np.empty((1, len(self.colors), 4), np.uint8)
            for i, c in enumerate(self.colors):
                texels[0, i] = (c.blue(), c.green(), c.red(), c.alpha())
            image = QImage(texels.tobytes(), len(self.colors), 1, 4 * len(self.colors), QImage.Format.Format_ARGB32).copy()
            p.drawImage(bar, image)
            x = 3 + self.value / self.high * wide
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor("#ffffff"), 1.2))
            p.setBrush(QColor("#000000"))
            p.drawPolygon(QPolygonF([QPointF(x, 11.5), QPointF(x - 2.8, 18.5), QPointF(x + 2.8, 18.5)]))

    def mousePressEvent(self, event):
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        self.moved.emit(round(min(1.0, max(0.0, (event.position().x() - 3) / (self.width() - 6))) * self.high))


@sound
class _Grid(QWidget):
    used = Signal(str, bool)
    placed = Signal(int)

    def __init__(self):
        super().__init__()
        self.colors, self.rows, self.adding, self._lit = palettes.usual(), 2, False, False
        self._over = -1
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(L("Palette"))
        self._blink = QTimer(self)
        self._blink.setInterval(400)
        self._blink.timeout.connect(self._step)
        self.set_rows(2)

    def set_rows(self, rows: int) -> None:
        self.rows = rows
        self.setFixedSize(_WIDE, rows * _CELL)

    def set_adding(self, on: bool) -> None:
        self.adding = self._lit = on
        (self._blink.start if on else self._blink.stop)()
        self.update()

    def _step(self) -> None:
        self._lit = not self._lit
        self.update()

    def paintEvent(self, _event):
        with QPainter(self) as p:
            for i, code in enumerate(self.colors[:self.rows * _ACROSS]):
                spot, color = QRect(i % _ACROSS * _CELL, i // _ACROSS * _CELL, _CELL, _CELL), QColor(f"#{code}")
                if color.alpha() < 255:
                    _checks(p, spot, 6)
                p.fillRect(spot, color)
            if self._over >= 0:
                spot = QRect(self._over % _ACROSS * _CELL, self._over // _ACROSS * _CELL, _CELL, _CELL)
                p.setPen(QColor(0, 0, 0))
                p.drawRect(spot.adjusted(0, 0, -1, -1))
                p.setPen(QColor(255, 255, 255))
                p.drawRect(spot.adjusted(1, 1, -2, -2))
            if self._lit:
                p.setPen(QPen(QColor(COLORS["accent"]), 4))
                p.drawRect(self.rect())

    def _at(self, event) -> int:
        at = event.position().toPoint()
        if not self.rect().contains(at):
            return -1
        return at.y() // _CELL * _ACROSS + at.x() // _CELL

    def mouseMoveEvent(self, event):
        now = self._at(event)
        if now != self._over:
            self._over = now
            self.setToolTip("" if now < 0 else "#" + self.colors[now][2:].upper())
            self.update()

    def leaveEvent(self, _event):
        self._over = -1
        self.update()

    def mousePressEvent(self, event):
        i = self._at(event)
        if i < 0:
            return
        if self.adding:
            self.placed.emit(i)
        elif event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):
            self.used.emit(self.colors[i], event.button() == Qt.MouseButton.RightButton)


class _Heading(QWidget):
    def __init__(self, text: str):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(QLabel(text))
        line = QFrame()
        line.setObjectName("line")
        line.setFixedHeight(1)
        row.addWidget(line, 1)


class ColorsWindow(QWidget):
    widened = Signal(bool)

    def __init__(self, session: Session, parent=None):
        super().__init__(parent)
        self.session, self.second, self._mixing = session, False, False
        whole = QHBoxLayout(self)
        whole.setContentsMargins(8, 8, 8, 8)
        whole.setSpacing(_GAP)
        left = QWidget()
        left.setObjectName("bare")
        left.setFixedWidth(_WIDE)
        self.pair, self.wheel, self.grid = _Pair(self), _SpokedWheel(), _Grid()
        self.pair.setParent(left)
        self.wheel.setParent(left)
        self.grid.setParent(left)
        self._more = QPushButton(left)
        self._more.setCheckable(True)
        self._more.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._more.setStyleSheet("QPushButton{background:#fdfdfd;color:#1b1b1b;border:1px solid #d0d0d0;border-radius:3px;padding:0 4px;}"
                                 "QPushButton:hover{background:#e5f1fb;border-color:#0078d7;}")
        self._more.toggled.connect(self._numbers_toggled)
        self.add = QToolButton(left)
        self.add.setObjectName("tool")
        self.add.setCheckable(True)
        self.add.setIconSize(QSize(16, 16))
        self.add.setFixedSize(18, 18)
        self.add.setToolTip(L("Add the color to the palette: click this, then the place for it"))
        self.add.setAccessibleName(L("Add the color to the palette"))
        self.add.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.add.toggled.connect(self.grid.set_adding)
        self.lists = QToolButton(left)
        self.lists.setObjectName("flat")
        self.lists.setIcon(color_icon("palettes"))
        self.lists.setText("▾")
        self.lists.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.lists.setIconSize(QSize(16, 16))
        self.lists.setToolTip(L("Palettes"))
        self.lists.setAccessibleName(L("Palettes"))
        self.lists.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.lists.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._menu = QMenu(self.lists)
        self._menu.aboutToShow.connect(self._fill_menu)
        self.lists.setMenu(self._menu)
        self.pair.move(0, 0)
        self.wheel.move(_WIDE - 142, 28)
        self._more.setGeometry(_WIDE - 72, 0, 72, 21)
        self.add.move(0, 152)
        self.lists.setGeometry(19, 151, 42, 20)
        self.grid.move(0, 177)
        self._left = left
        whole.addWidget(left, 0, Qt.AlignmentFlag.AlignTop)
        self.numbers = self._make_numbers()
        whole.addWidget(self.numbers, 0, Qt.AlignmentFlag.AlignTop)
        whole.addStretch(1)
        self.wheel.taken.connect(self._take)
        self.grid.used.connect(lambda code, other: self._take(QColor(f"#{code}"), other))
        self.grid.placed.connect(self._place)
        self.grid.colors = palettes.valid(session.store.get("palette", None))
        session.colors_changed.connect(self.show_colors)
        more = bool(session.store.get("colors_more", False))
        self._more.setChecked(more)
        self._show_numbers(more)
        self.show_colors()

    def _make_numbers(self) -> QWidget:
        host = QWidget()
        host.setObjectName("bare")
        host.setFixedWidth(_NUMBERS)
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(3)
        edge = (f"border:1px solid {COLORS['field_edge']};border-radius:0;background:{COLORS['card_bg']};color:{COLORS['text']};"
                "padding:0 2px;min-height:17px;")
        self.strips, self.boxes, row = {}, {}, 0
        for key, name, high in (("", "RGB", 0), ("red", "R", 255), ("green", "G", 255), ("blue", "B", 255), ("hex", "Hex", 0),
                                ("", "HSV", 0), ("hue", "H", 360), ("saturation", "S", 100), ("value", "V", 100),
                                ("", L("Opacity - Alpha"), 0), ("alpha", "", 255)):
            if not key:
                grid.addWidget(_Heading(name), row, 0, 1, 3)
            elif key == "hex":
                grid.addWidget(QLabel(f"{name}:"), row, 0, 1, 2)
                self.hex = QLineEdit()
                self.hex.setMaxLength(9)
                self.hex.setFixedSize(56, 20)
                self.hex.setAlignment(Qt.AlignmentFlag.AlignRight)
                self.hex.setAccessibleName(L("Color code"))
                self.hex.setStyleSheet(f"QLineEdit{{{edge}}}")
                self.hex.editingFinished.connect(self._typed)
                grid.addWidget(self.hex, row, 2)
            else:
                if name:
                    grid.addWidget(QLabel(f"{name}:"), row, 0)
                strip, box = _Strip(high), QSpinBox()
                box.setRange(0, high)
                box.setKeyboardTracking(False)
                box.setFixedSize(56, 20)
                box.setAlignment(Qt.AlignmentFlag.AlignRight)
                box.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.UpDownArrows)
                box.setAccessibleName({"red": L("Red"), "green": L("Green"), "blue": L("Blue"), "hue": L("Hue"), "saturation": L("Saturation"),
                                       "value": L("Brightness"), "alpha": L("Opacity")}[key])
                web = web_folder().replace("\\", "/")
                box.setStyleSheet(f"QSpinBox{{{edge}}} QSpinBox::up-button,QSpinBox::down-button{{width:14px;border:none;background:#f0f0f0;"
                                  "subcontrol-origin:border;margin:1px;}"
                                  "QSpinBox::up-button{subcontrol-position:top right;margin-bottom:0;} QSpinBox::down-button{subcontrol-position:bottom right;margin-top:0;}"
                                  "QSpinBox::up-button:hover,QSpinBox::down-button:hover{background:#cfe6fa;}"
                                  f"QSpinBox::up-arrow{{image:url(\"{web}/up.svg\");width:7px;height:4px;}}"
                                  f"QSpinBox::down-arrow{{image:url(\"{web}/down.svg\");width:7px;height:4px;}}")
                strip.moved.connect(lambda v, k=key: self._mix(k, v))
                box.valueChanged.connect(lambda v, k=key: None if self._mixing else self._mix(k, v))
                grid.addWidget(strip, row, 1)
                grid.addWidget(box, row, 2)
                self.strips[key], self.boxes[key] = strip, box
            row += 1
        return host

    def _numbers_toggled(self, on: bool) -> None:
        self.session.store.set("colors_more", on)
        self.widened.emit(on)
        self._show_numbers(on)

    def _show_numbers(self, on: bool) -> None:
        self._more.setText(("<< " + L("Less")) if on else (L("More") + " >>"))
        self.numbers.setVisible(on)
        self.grid.set_rows(6 if on else 2)
        self._left.setFixedHeight(177 + self.grid.height())

    def sizes(self) -> QSize:
        wide = self._more.isChecked()
        return QSize(16 + _WIDE + (_GAP + _NUMBERS if wide else 0), 16 + 177 + (6 if wide else 2) * _CELL)

    def aim(self, second: bool) -> None:
        self.second = second
        self.show_colors()

    def switch(self) -> None:
        self.aim(not self.second)

    def _color(self) -> QColor:
        return self.session.second if self.second else self.session.first

    def _take(self, color: QColor, other: bool = False) -> None:
        self._mixing = True
        try:
            (self.session.set_second if self.second != other else self.session.set_first)(color)
        finally:
            self._mixing = False
        self._numbers()

    def _hsv(self) -> tuple:
        c = self._color()
        return self.wheel.hue, round(c.hsvSaturation() / 2.55), round(c.value() / 2.55)

    def _mix(self, key: str, value: int) -> None:
        c = QColor(self._color())
        if key in ("red", "green", "blue", "alpha"):
            {"red": c.setRed, "green": c.setGreen, "blue": c.setBlue, "alpha": c.setAlpha}[key](value)
        else:
            hue, saturation, bright = self._hsv()
            hue, saturation, bright = (value if key == "hue" else hue, value if key == "saturation" else saturation, value if key == "value" else bright)
            self.wheel.hue = hue % 360
            c = QColor.fromHsv(hue % 360, round(saturation * 2.55), round(bright * 2.55), c.alpha())
        self._take(c)

    def _typed(self) -> None:
        text = self.hex.text().strip().lstrip("#")
        if len(text) == 3:
            text = "".join(c * 2 for c in text)
        color = QColor(f"#{text}") if len(text) in (6, 8) else QColor()
        if color.isValid():
            if len(text) == 6:
                color.setAlpha(self._color().alpha())
            self._take(color)
        else:
            self._numbers()

    def show_colors(self) -> None:
        if not self._mixing:
            self._numbers()

    def _numbers(self) -> None:
        c = QColor(self._color())
        self.wheel.set(c)
        hue, saturation, value = self._hsv()
        values = {"red": c.red(), "green": c.green(), "blue": c.blue(), "hue": hue, "saturation": saturation, "value": value, "alpha": c.alpha()}
        r, g, b = c.red(), c.green(), c.blue()
        full, bright = round(saturation * 2.55), round(value * 2.55)
        strips = {"red": [QColor(0, g, b), QColor(255, g, b)], "green": [QColor(r, 0, b), QColor(r, 255, b)],
                  "blue": [QColor(r, g, 0), QColor(r, g, 255)], "hue": [QColor.fromHsv(i * 10 % 360, 255, 255) for i in range(37)],
                  "saturation": [QColor.fromHsv(hue % 360, i * 15, bright) for i in range(18)],
                  "value": [QColor.fromHsv(hue % 360, full, i * 15) for i in range(18)],
                  "alpha": [QColor(r, g, b, i * 15) for i in range(18)]}
        self._mixing = True
        try:
            for key, now in values.items():
                colors = strips[key]
                if len(colors) == 2:
                    a, z = colors
                    colors = [QColor(a.red() + (z.red() - a.red()) * i // 17, a.green() + (z.green() - a.green()) * i // 17,
                                     a.blue() + (z.blue() - a.blue()) * i // 17) for i in range(18)]
                self.strips[key].show_value(now, colors, key == "alpha")
                self.boxes[key].setValue(now)
            self.hex.setText(c.name()[1:].upper())
        finally:
            self._mixing = False
        self.add.setIcon(self._add_icon(c))
        self.pair.update()

    @staticmethod
    def _add_icon(color: QColor):
        made = QPixmap(32, 32)
        made.fill(QColor("#8a8a8a"))
        with QPainter(made) as p:
            p.fillRect(2, 2, 28, 28, QColor(color.rgb()))
            for pen in (QPen(QColor("#ffffff"), 9), QPen(QColor("#3f9a76"), 4)):
                p.setPen(pen)
                p.drawLine(23, 15, 23, 30)
                p.drawLine(15, 23, 30, 23)
        made.setDevicePixelRatio(2)
        return QIcon(made)

    def _keep(self, colors: list) -> None:
        self.grid.colors = palettes.valid(colors)
        self.grid.update()
        self.session.store.set("palette", list(self.grid.colors))
        self.session.store.save()

    def _place(self, i: int) -> None:
        c, colors = self._color(), list(self.grid.colors)
        colors[i] = f"{c.alpha():02x}{c.name()[1:]}"
        self.add.setChecked(False)
        self._keep(colors)

    def _fill_menu(self) -> None:
        self._menu.clear()
        first, _others = palettes.folders()
        groups = palettes.listed()
        mine = next((g for g in groups if os.path.dirname(g[0][1]) == first), [])
        for name, path in mine:
            self._menu.addAction(name, lambda p=path: self.load(p))
        if mine:
            self._menu.addSeparator()
        self._menu.addAction(L("Save current palette as..."), self.save_as)
        self._menu.addAction(L("Open palettes folder"), self._open_folder)
        self._menu.addSeparator()
        self._menu.addAction(L("Reset to default palette"), lambda: self._keep(palettes.usual()))
        for group in groups:
            if group is not mine:
                self._menu.addSeparator()
                for name, path in group:
                    self._menu.addAction(name, lambda p=path: self.load(p))

    def load(self, path: str) -> None:
        try:
            self._keep(palettes.read(path))
        except (OSError, ValueError) as e:
            print(f"[WARNING] skin_maker: palette {path}: {type(e).__name__}: {e}")
            self.session.message.emit(L("The palette “{name}” could not be read.", name=os.path.basename(path)), "warning")

    def _folder(self) -> Optional[str]:
        folder, _others = palettes.folders()
        try:
            os.makedirs(folder, exist_ok=True)
            return folder
        except OSError as e:
            print(f"[WARNING] skin_maker: palettes folder: {type(e).__name__}: {e}")
            self.session.message.emit(L("The palettes folder could not be opened."), "warning")
            return None

    def save_as(self) -> None:
        folder = self._folder()
        if folder is None:
            return
        path, _kind = QFileDialog.getSaveFileName(self.session.canvas.window(), L("Save current palette as"), folder, L("Palettes") + " (*.txt)")
        if not path:
            return
        try:
            palettes.write(path if path.lower().endswith(".txt") else path + ".txt", self.grid.colors)
        except OSError as e:
            print(f"[WARNING] skin_maker: palette {path}: {type(e).__name__}: {e}")
            self.session.message.emit(L("The palette could not be saved."), "error")

    def _open_folder(self) -> None:
        folder = self._folder()
        if folder is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
