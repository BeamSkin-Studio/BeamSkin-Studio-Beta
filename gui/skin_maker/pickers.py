from __future__ import annotations

import os
from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QIcon, QImage, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QMenu, QPushButton, QToolButton, QVBoxLayout, QWidget, QWidgetAction

from core.skin_maker import brush_tips, gradients
from gui.skin_maker.fields import ColorField, NumberField, dim_label
from gui.skin_maker.kit import COLORS, L, look_of, sound


def _popup(owner: QWidget, inner: QWidget) -> QMenu:
    menu = QMenu(owner)
    action = QWidgetAction(menu)
    action.setDefaultWidget(inner)
    menu.addAction(action)
    menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    return menu


def tip_icon(name: str, side: int = 36) -> QIcon:
    made = QPixmap(2 * side, 2 * side)
    made.fill(Qt.GlobalColor.transparent)
    picture = brush_tips.picture(name)
    with QPainter(made) as p:
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        if picture is None:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(COLORS["text"]))
            p.drawEllipse(QRectF(6, 6, 2 * side - 12, 2 * side - 12))
        else:
            color, texels = QColor(COLORS["text"]), np.empty((*picture.shape, 4), np.uint8)
            texels[..., 0], texels[..., 1], texels[..., 2], texels[..., 3] = color.red(), color.green(), color.blue(), picture
            image = QImage(texels.data, picture.shape[1], picture.shape[0], 4 * picture.shape[1], QImage.Format.Format_RGBA8888)
            p.drawImage(QRectF(4, 4, 2 * side - 8, 2 * side - 8), image)
    return QIcon(made)


class TipField(QWidget):
    changed = Signal(object)

    def __init__(self, label: str, value: str, upright: bool = False, session=None, parent=None):
        super().__init__(parent)
        self._value, self._session = value, session
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        if upright:
            name = dim_label(label)
            name.setMinimumWidth(74)
            row.addWidget(name)
        self.button = QToolButton()
        self.button.setIconSize(QSize(24, 24))
        self.button.setAccessibleName(label)
        self.button.setToolTip(label)
        self.button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.button.clicked.connect(self._open)
        row.addWidget(self.button)
        if upright:
            row.addStretch(1)
        self.put(value)

    def put(self, value) -> None:
        self._value = value
        self.button.setIcon(tip_icon(value))

    def _open(self) -> None:
        if self._session is not None:
            from gui.skin_maker.preset_panels import BRUSHES, choose_from, use
            choose_from(self.button, BRUSHES, self._session, lambda entry: use(BRUSHES, entry, self._session),
                        lambda entry: entry.value["tip"] == self._value)
            return
        inner = QWidget()
        column, grid = QVBoxLayout(inner), QGridLayout()
        column.setContentsMargins(8, 6, 8, 6)
        grid.setSpacing(4)
        column.addLayout(grid)
        menu = _popup(self, inner)
        everything = brush_tips.names(brush_tips.folder)
        if self._value.startswith(brush_tips.OWN) and self._value not in [name for name, _label, _own in everything]:
            everything.append((self._value, os.path.splitext(os.path.basename(self._value))[0], False))

        def take(name):
            menu.close()
            self.put(name)
            self.changed.emit(name)

        def drop(name):
            brush_tips.forget(name)
            take(brush_tips.ROUND)
        for i, (name, label, own) in enumerate(everything):
            button = QToolButton()
            button.setIcon(tip_icon(name))
            button.setIconSize(QSize(38, 38))
            button.setToolTip(L(label) if name in brush_tips.MADE else label)
            button.setCheckable(True)
            button.setChecked(name == self._value)
            button.clicked.connect(lambda _c=False, n=name: take(n))
            if own:
                button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                button.customContextMenuRequested.connect(lambda _at, n=name: drop(n))
                button.setToolTip(label + "\n" + L("Right-click to delete it"))
            grid.addWidget(button, i // 6, i % 6)
        column.addWidget(dim_label(L("Make your own: select something, then Edit > New brush shape.")))
        menu.popup(self.button.mapToGlobal(QPoint(0, self.button.height() + 2)))


def _strip(p: QPainter, area: QRectF, stops, colors: tuple) -> None:
    p.fillRect(area, QColor("#8a8a8a"))
    p.fillRect(area, QBrush(QColor("#5a5a5a"), Qt.BrushStyle.Dense4Pattern))
    line = QLinearGradient(area.topLeft(), area.topRight())
    for at, color in gradients.resolved(stops, *colors):
        line.setColorAt(at, color)
    p.fillRect(area, line)
    p.setPen(QPen(QColor(COLORS["border"]), 1))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRect(area)


@sound
class _Strip(QWidget):
    clicked = Signal()
    dropped = Signal()

    def __init__(self, stops, colors: Callable, tip: str = "", size=QSize(110, 20)):
        super().__init__()
        self.stops, self.colors = stops, colors
        self.setFixedSize(size)
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _event):
        with QPainter(self) as p:
            _strip(p, QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.stops, self.colors())

    def mousePressEvent(self, event):
        (self.dropped if event.button() == Qt.MouseButton.RightButton else self.clicked).emit()


@sound
class _Editor(QWidget):
    changed = Signal()

    def __init__(self, stops, colors: Callable):
        super().__init__()
        self.stops, self.colors, self.chosen, self._held = [tuple(s) for s in stops], colors, 0, False
        self.setFixedSize(340, 62)
        self.setAccessibleName(L("Colors of the gradient"))

    def _area(self) -> QRectF:
        return QRectF(10, 4, self.width() - 20, 34)

    def _x(self, at: float) -> float:
        return self._area().left() + at * self._area().width()

    def paintEvent(self, _event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            _strip(p, self._area(), self.stops, self.colors())
            for i, (at, color) in enumerate(gradients.resolved(self.stops, *self.colors())):
                x, y = self._x(at), self._area().bottom()
                p.setPen(QPen(QColor(COLORS["accent"] if i == self.chosen else "#dddddd"), 1.8))
                p.setBrush(QColor(color.red(), color.green(), color.blue()))
                p.drawPolygon(QPolygonF([QPointF(x, y + 1), QPointF(x + 7, y + 8), QPointF(x + 7, y + 21), QPointF(x - 7, y + 21), QPointF(x - 7, y + 8)]))

    def mousePressEvent(self, event):
        at = event.position()
        near = sorted((abs(self._x(s[0]) - at.x()), i) for i, s in enumerate(self.stops))
        if near[0][0] < 9 and at.y() > self._area().bottom() - 4:
            self.chosen = near[0][1]
            if event.button() == Qt.MouseButton.RightButton:
                self.remove()
                return
        elif event.button() == Qt.MouseButton.LeftButton:
            where = min(1.0, max(0.0, (at.x() - self._area().left()) / self._area().width()))
            line = gradients.table(gradients.resolved(self.stops, *self.colors()))
            b, g, r, a = line[round(where * (len(line) - 1))]
            color = QColor(*(min(255, round(float(v) * 255 / a)) for v in (r, g, b))) if a > 0.5 else QColor(255, 255, 255)
            self.stops.append((where, color.name(), round(float(a) / 255, 3)))
            self.chosen = len(self.stops) - 1
            self._sorted()
        self._held = True
        self.changed.emit()
        self.update()

    def mouseMoveEvent(self, event):
        if not self._held:
            return
        at, stop = event.position(), self.stops[self.chosen]
        if not -30 < at.y() < self.height() + 24 and len(self.stops) > 2:
            self._held = False
            self.remove()
            return
        self.stops[self.chosen] = (min(1.0, max(0.0, (at.x() - self._area().left()) / self._area().width())), *stop[1:])
        self._sorted()
        self.changed.emit()
        self.update()

    def mouseReleaseEvent(self, _event):
        self._held = False

    def _sorted(self) -> None:
        kept = self.stops[self.chosen]
        self.stops.sort(key=lambda s: s[0])
        self.chosen = self.stops.index(kept)

    def remove(self) -> None:
        if len(self.stops) > 2:
            del self.stops[self.chosen]
            self.chosen = min(self.chosen, len(self.stops) - 1)
            self.changed.emit()
            self.update()

    def set_stop(self, **new) -> None:
        at, color, alpha = self.stops[self.chosen]
        self.stops[self.chosen] = (new.get("at", at), new.get("color", color), new.get("alpha", alpha))
        self._sorted()
        self.changed.emit()
        self.update()


class GradientField(QWidget):
    changed = Signal(object)

    def __init__(self, label: str, value, colors: Callable, store, upright: bool = False, session=None, parent=None):
        super().__init__(parent)
        self._value, self._colors, self._store, self._session = value, colors, store, session
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        name = dim_label(label)
        if upright:
            name.setMinimumWidth(74)
        row.addWidget(name)
        self.strip = _Strip(value, colors, L("Click to choose or change the colors"))
        self.strip.clicked.connect(self._open)
        row.addWidget(self.strip)
        if upright:
            row.addStretch(1)

    def put(self, value) -> None:
        self._value = self.strip.stops = value
        self.strip.update()

    def _take(self, stops) -> None:
        self.put(tuple(stops))
        self.changed.emit(self._value)

    def _own(self) -> list:
        return [stops for stops in (gradients.valid(v) for v in self._store.get("gradients", [])) if stops]

    def _open(self) -> None:
        inner = QWidget()
        column = QVBoxLayout(inner)
        column.setContentsMargins(12, 10, 12, 10)
        column.setSpacing(8)
        editor = _Editor(self._value, self._colors)
        column.addWidget(editor)
        first = editor.stops[0]
        place = NumberField(L("Position"), first[0] * 100, 0, 100, "%", upright=True)
        color = ColorField(L("Color"), first[1], self._colors, True)
        alpha = NumberField(L("Opacity"), first[2] * 100, 0, 100, "%", upright=True)
        place.changed.connect(lambda v: editor.set_stop(at=v / 100))
        color.changed.connect(lambda v: editor.set_stop(color=v))
        alpha.changed.connect(lambda v: editor.set_stop(alpha=v / 100))
        for field in (place, color, alpha):
            column.addWidget(field)

        def show():
            at, name, opacity = editor.stops[editor.chosen]
            place.set(at * 100)
            color.put(name)
            alpha.set(opacity * 100)
            self._take(editor.stops)
        editor.changed.connect(show)
        column.addWidget(dim_label(L("Click the strip to add a color, right-click a color to remove it.")))
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background:{COLORS['border']};")
        column.addWidget(line)
        host = QWidget()
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(5)
        column.addWidget(host)

        def choose(stops):
            editor.stops, editor.chosen = [tuple(s) for s in stops], 0
            editor.update()
            show()

        def fill():
            while grid.count():
                grid.takeAt(0).widget().deleteLater()
            for i, (tip, stops, own) in enumerate([*((L(name), stops, False) for name, stops in gradients.PRESETS),
                                                   *((L("Right-click to delete it"), stops, True) for stops in self._own())]):
                strip = _Strip(stops, self._colors, tip, QSize(80, 18))
                strip.clicked.connect(lambda s=stops: choose(s))
                if own:
                    strip.dropped.connect(lambda s=stops: QTimer.singleShot(0, host, lambda: keep([g for g in self._own() if g != s])))
                grid.addWidget(strip, i // 4, i % 4)

        def keep(all_of_them):
            self._store.set("gradients", [list(map(list, g)) for g in all_of_them])
            self._store.save()
            fill()
        fill()
        button = QPushButton(L("Keep these colors"))
        button.clicked.connect(lambda: keep([*(g for g in self._own() if g != tuple(editor.stops)), tuple(editor.stops)]))
        column.addWidget(button)
        menu = _popup(self, inner)
        if self._session is not None:
            from gui.skin_maker.preset_panels import GRADIENTS, choose_from
            every = QPushButton(L("All gradients..."))
            every.clicked.connect(lambda: (menu.close(), QTimer.singleShot(0, self, lambda: choose_from(
                self.strip, GRADIENTS, self._session, lambda entry: self._take(entry.value), lambda entry: entry.value == self._value))))
            column.addWidget(every)
        menu.popup(self.strip.mapToGlobal(QPoint(0, self.strip.height() + 4)))


def picker_for(setting, value, upright: bool, session) -> Optional[QWidget]:
    if setting.kind == "tip":
        return TipField(L(setting.label), value, upright, session if look_of() else None)
    if setting.kind in ("pattern", "outline"):
        from gui.skin_maker.preset_panels import PATTERNS, SHAPES, PictureField
        return PictureField(L(setting.label), value, session, PATTERNS if setting.kind == "pattern" else SHAPES, upright)
    if setting.kind == "gradient":
        field = GradientField(L(setting.label), value, lambda: (session.first, session.second), session.store, upright, session if look_of() else None)
        session.colors_changed.connect(field.strip.update)
        return field
    return None
