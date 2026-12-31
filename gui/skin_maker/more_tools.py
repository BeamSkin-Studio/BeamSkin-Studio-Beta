from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtGui import QPainterPath, QPainterPathStroker, QPolygonF, QTransform

from core.skin_maker import depth
from core.skin_maker import selection as sel
from core.skin_maker.tiles import TILE, Surface, keys_in
from gui.skin_maker.draw_tools import Pen
from gui.skin_maker.kit import L
from gui.skin_maker.select_tools import _FEATHER, _MODE, _SMOOTH, PolygonLasso, SelectTool
from gui.skin_maker.tool_base import LEFT, RIGHT, Setting, Tool, knob, painted, straightened

_ALL = Setting("all_layers", "Look at all layers", True, "bool")


def _seen(tool, area: QRect, level: int) -> np.ndarray:
    document, layer = tool.document, tool.document.active
    if tool.value("all_layers") or layer is None or layer.kind != "pixels":
        return document.read(area, level, tool.session.channel)
    return depth.as_bytes(layer.surface.read(area, level))


class QuickSelect(SelectTool):
    name, label = "quick_select", "Quick selection"
    settings = (Setting("mode", "Mode", sel.REPLACE, "choice", choices=(
                    (sel.REPLACE, "New selection"), (sel.ADD, "Add"), (sel.SUBTRACT, "Subtract")), signs=("sel_new", "sel_add", "sel_subtract")),
                Setting("size", "Size", 40, "int", 2, 1000, "px", curved=True), _ALL)
    help = "Drag over what you want to select. It grows up to the edges."
    _grown = None

    def press(self, at, button, keys, pressure):
        if button != LEFT or self._grown is not None:
            return
        self._mode, self._before = self.mode(keys, button), self.document.selection
        self._grown, self._last, self.start, self._levels = Surface(self.document.width, self.document.height, 1), QPointF(at), at, 0
        self._dab(at)
        self._show()

    def move(self, at, buttons, keys, pressure):
        if self._grown is None:
            return
        step, way = max(1.0, self.value("size") / 3), at - self._last
        count = int(math.hypot(way.x(), way.y()) / step)
        for i in range(1, count + 1):
            self._dab(self._last + way * (i / count))
        if count:
            self._last = QPointF(at)
            self._show()

    def _dab(self, at) -> None:
        size, level = self.value("size"), 0
        while size >> level > 40 and level < self.document.levels:
            level += 1
        scale, far = 1 << level, size * 2.2 + 12
        x0, y0 = max(0, math.floor(at.x() - far)) >> level, max(0, math.floor(at.y() - far)) >> level
        x1, y1 = (min(self.document.width - 1, math.ceil(at.x() + far)) >> level) + 1, (min(self.document.height - 1, math.ceil(at.y() + far)) >> level) + 1
        if x1 <= x0 or y1 <= y0:
            return
        texels = _seen(self, QRect(x0, y0, x1 - x0, y1 - y0), level).astype(np.float32)
        y, x = np.ogrid[y0:y1, x0:x1]
        far2 = ((x + 0.5) * scale - at.x()) ** 2 + ((y + 0.5) * scale - at.y()) ** 2
        disc = far2 <= max(size / 2, scale) ** 2
        if not disc.any():
            return
        under = texels[disc]
        middle = np.median(under, 0)
        near = under[np.abs(under - middle).max(-1) <= max(24, np.abs(under - middle).max(-1).mean() * 1.6)]
        spread = near.std(0) * 2.4 + 13
        alike = (((texels - near.mean(0)) / spread) ** 2).max(-1) <= 1
        found = sel._flood(alike | disc, disc)
        self._levels = max(self._levels, level)
        self._add(found if not level else np.repeat(np.repeat(found, scale, 0), scale, 1), x0 * scale, y0 * scale)

    def _add(self, found: np.ndarray, left: int, top: int) -> None:
        found = found[:self.document.height - top, :self.document.width - left]
        area = QRect(left, top, found.shape[1], found.shape[0])
        for key in keys_in(area):
            part = QRect(key[0] * TILE, key[1] * TILE, TILE, TILE).intersected(area)
            here = found[part.top() - top:part.bottom() + 1 - top, part.left() - left:part.right() + 1 - left]
            if not here.any():
                continue
            cell = self._grown.cells.get(key)
            tile = np.zeros((TILE, TILE), np.uint8) if cell is None else cell.array().reshape(TILE, TILE).copy()
            inside = np.s_[part.top() - key[1] * TILE:part.bottom() + 1 - key[1] * TILE, part.left() - key[0] * TILE:part.right() + 1 - key[0] * TILE]
            tile[inside] = np.maximum(tile[inside], here.astype(np.uint8) * 255)
            self._grown.put(key, tile)

    def _made(self, smooth: bool):
        grown = sel.smooth(self._grown, max(1, 1 << self._levels)) if smooth else self._grown.copy()
        return sel.combine(self._before, grown, self._mode)

    def _show(self) -> None:
        self.document._put_selection(self._made(False))

    def release(self, at, button, keys, pressure):
        if self._grown is None:
            return
        made = self._made(True)
        self._end()
        self.document.select(made, L(self.label))
        if self.value("mode") == sel.REPLACE and self.document.selection is not None:
            self.session.set_option(self.name, "mode", sel.ADD)

    def _end(self) -> None:
        self.document._put_selection(self._before)
        self._grown = self.start = None

    def cancel(self):
        if self._grown is None:
            return False
        self._end()
        return True

    def enter(self):
        if self.document is not None and self.document.selection is None:
            self.session.options[self.name]["mode"] = sel.REPLACE

    def key(self, key, keys):
        return Tool.key(self, key, keys)

    def reach(self):
        return None

    def draw(self, p):
        at = self.canvas.pointer
        if at is not None:
            path = QPainterPath()
            radius = self.value("size") * self.canvas.scale / 2
            path.addEllipse(at, radius, radius)
            for dx, dy in ((4, 0), (0, 4)) if self.value("mode") != sel.SUBTRACT else ((4, 0),):
                path.moveTo(at - QPointF(dx, dy))
                path.lineTo(at + QPointF(dx, dy))
            painted(p, path)


class MagneticLasso(PolygonLasso):
    name, label = "magnetic_lasso", "Magnetic lasso"
    settings = (_MODE, _FEATHER, _SMOOTH, Setting("width", "Width", 14, "int", 2, 60, "px"), Setting("contrast", "Contrast", 10, "int", 1, 100, "%"),
                Setting("frequency", "Frequency", 57, "int", 0, 100, more=True), _ALL)
    help = "Click at an edge and move along it. Click to hold the line at a place, double-click or press Enter to close it."
    tail: list = []

    def press(self, at, button, keys, pressure):
        if button == LEFT and self.start is not None:
            self._hold(at)
            near = self.canvas.to_screen(self.points[0]) - self.canvas.to_screen(at)
            if len(self.points) > 8 and near.manhattanLength() < 10:
                self.close()
            return
        self.tail, begins = [], self.start is None
        super().press(at, button, keys, pressure)
        if begins and self.start is not None:
            self.points = [self._edge(at)]
            self.start = self.points[0]

    def move(self, at, buttons, keys, pressure):
        if self._outline is not None:
            self.drag(at)
            return
        if self.start is None:
            return
        self.tail = self._way(self.points[-1], at)
        if self.tail and sum(math.hypot(b.x() - a.x(), b.y() - a.y()) for a, b in zip(self.tail, self.tail[1:])) * self.canvas.scale > 160 - 1.3 * self.value("frequency"):
            half = len(self.tail) // 2
            self.points += self.tail[:half]
            self.tail = self.tail[half:]

    def _hold(self, at) -> None:
        self.points += self._way(self.points[-1], at) or [QPointF(at)]
        self.tail = []

    def close(self):
        self.points += self.tail
        self.tail = []
        super().close()

    def _sharpness(self, area: QRect, level: int) -> np.ndarray:
        texels = _seen(self, area.adjusted(-1, -1, 1, 1), level).astype(np.float32)
        across, down = texels[1:-1, 2:] - texels[1:-1, :-2], texels[2:, 1:-1] - texels[:-2, 1:-1]
        return np.sqrt((across ** 2 + down ** 2).max(-1)) / 255

    def _place(self) -> tuple:
        level = 0
        while (1 << (level + 1)) * self.canvas.scale <= 1.01 and level < self.document.levels:
            level += 1
        return level, max(2, round(self.value("width") / self.canvas.scale / (1 << level)))

    def _edge(self, at) -> QPointF:
        level, far = self._place()
        size = 1 << level
        x, y = int(at.x()) >> level, int(at.y()) >> level
        found = self._sharpness(QRect(x - far, y - far, 2 * far + 1, 2 * far + 1), level)
        axis = np.arange(-far, far + 1)
        found = found * (1 - 0.6 * np.hypot(axis[None], axis[:, None]) / (far * 1.5))
        i = int(np.argmax(found))
        if found.flat[i] < self.value("contrast") / 100:
            return QPointF(at)
        return QPointF((x - far + i % (2 * far + 1) + 0.5) * size, (y - far + i // (2 * far + 1) + 0.5) * size)

    def _way(self, a: QPointF, b: QPointF) -> list:
        level, far = self._place()
        size = 1 << level
        dx, dy = (b.x() - a.x()) / size, (b.y() - a.y()) / size
        length = math.hypot(dx, dy)
        steps = min(1500, math.ceil(length))
        if steps < 3:
            return [QPointF(b)] if steps else []
        ux, uy = dx / length, dy / length
        t, side = np.arange(steps + 1) * (length / steps), np.arange(-far, far + 1)
        x = a.x() / size + ux * t[:, None] - uy * side[None]
        y = a.y() / size + uy * t[:, None] + ux * side[None]
        left, top = int(np.floor(x.min())), int(np.floor(y.min()))
        area = QRect(left, top, int(np.floor(x.max())) - left + 1, int(np.floor(y.max())) - top + 1)
        sharp = self._sharpness(area, level)[(np.floor(y) - top).astype(np.intp), (np.floor(x) - left).astype(np.intp)]
        least = self.value("contrast") / 100
        cost = 1 - np.clip(sharp / max(least * 3, 1e-3), 0, 1) * (sharp >= least) + 0.12 * np.abs(side) / far
        cost[0] = np.where(side == 0, 0, 1e6)
        came = np.zeros(cost.shape, np.int8)
        best = cost[0].copy()
        for i in range(1, steps + 1):
            around = np.pad(best, 1, constant_values=1e6)
            three = np.stack([around[1:-1], around[:-2] + 0.15, around[2:] + 0.15])
            choice = three.argmin(0)
            came[i] = np.array([0, -1, 1], np.int8)[choice]
            best = three.min(0) + cost[i]
        at = int(np.argmin(best + 0.4 * np.abs(side) / far * 2))
        out = []
        for i in range(steps, 0, -1):
            out.append(QPointF(float(x[i, at]) * size, float(y[i, at]) * size))
            at += int(came[i, at])
        return out[::-1]

    def key(self, key, keys):
        if self.start is not None and key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            self.points = self.points[:max(1, len(self.points) - 40)]
            return True
        return super().key(key, keys)

    def draw(self, p):
        if self.start is not None:
            path = QPainterPath()
            path.addPolygon(QPolygonF([self.canvas.to_screen(q) for q in (*self.points, *self.tail)]))
            path.addEllipse(self.canvas.to_screen(self.points[0]), 4, 4)
            painted(p, path)


class Measure(Tool):
    name, label = "measure", "Ruler"
    help = "Drag from one point to another to measure. Hold Shift for steps of 15 degrees."
    settings = ()
    start = end = _held = None

    def is_busy(self):
        return self._held is not None

    def pending(self):
        return False

    def press(self, at, button, keys, pressure):
        if button != LEFT:
            return
        self._held = "end"
        if self.start is not None:
            for name in ("start", "end"):
                if (self.canvas.to_screen(getattr(self, name)) - self.canvas.to_screen(at)).manhattanLength() < 10:
                    self._held = name
                    return
        self.start = self.end = self.canvas.snapped(at)

    def move(self, at, buttons, keys, pressure):
        if self._held is not None and buttons & LEFT:
            other = self.end if self._held == "start" else self.start
            setattr(self, self._held, straightened(other, at) if "shift" in keys else self.canvas.snapped(at))

    def release(self, at, button, keys, pressure):
        self._held = None
        if self.start is not None and (self.end - self.start).manhattanLength() * self.canvas.scale < 3:
            self.start = self.end = None

    def finish(self):
        self._held = None

    def cancel(self):
        old, self.start, self.end, self._held = self.start, None, None, None
        return old is not None

    def enter(self):
        self.start = self.end = self._held = None

    def draw(self, p):
        if self.start is None:
            return
        a, b = self.canvas.to_screen(self.start), self.canvas.to_screen(self.end)
        path = QPainterPath(a)
        path.lineTo(b)
        painted(p, path)
        knob(p, a, round_=True)
        knob(p, b, round_=True)
        way = self.end - self.start
        self.canvas.label(p, b, L("{length} px, {angle}°   (W {width}, H {height})", length=round(math.hypot(way.x(), way.y()), 1),
                                  angle=round(math.degrees(math.atan2(-way.y(), way.x())), 1), width=round(abs(way.x())), height=round(abs(way.y()))))


class DirectSelect(Pen):
    name, label, closes = "direct_select", "Direct selection", False
    settings, looks = (), {}
    help = "Drag the points and handles of a path. Alt and a click turn a corner into a curve."
    _from = None

    def value(self, key):
        return {"draw": "path", "make": "path", "line_width": 1, "dash": "solid", "begin": "flat", "ending": "flat"}.get(key, False)

    def changed(self):
        pass

    def enter(self):
        self.nodes, self._held, self._spot, self._from = [], None, None, None

    def _choose_at(self, at) -> bool:
        document, spot = self.document, self.canvas.to_screen(at)
        near = QPainterPathStroker()
        near.setWidth(12)
        for i in reversed(range(len(document.paths))):
            line = self.canvas.screen_transform().map(document.paths[i].path)
            if near.createStroke(line).contains(spot) or line.contains(spot) and self.name == "path_select":
                if document.path_at != i:
                    document.path_at = i
                    document.kept_changed.emit()
                return True
        return False

    def press(self, at, button, keys, pressure):
        near = self._near(at)
        if near is not None:
            if button == RIGHT:
                self._remove(*near)
            elif button == LEFT:
                self._held, self._drawn = near, False
                if keys == "alt" and near[1] == 0:
                    self._turn(*near)
        elif button == LEFT and not self._choose_at(at) and self.document.path_at >= 0:
            self.document.path_at = -1
            self.document.kept_changed.emit()


class PathSelect(DirectSelect):
    name, label = "path_select", "Path selection"
    help = "Click a path to choose it, drag it to move it."

    def press(self, at, button, keys, pressure):
        if button != LEFT:
            return
        if self._choose_at(at):
            self._from = QPointF(at), self.document.paths[self.document.path_at].path, self.document.path_at
        elif self.document.path_at >= 0:
            self.document.path_at = -1
            self.document.kept_changed.emit()

    def is_busy(self):
        return self._from is not None

    def held(self):
        return self._from is not None

    def move(self, at, buttons, keys, pressure):
        if self._from is not None and buttons & LEFT:
            start, path, i = self._from
            way = at - start
            self.session.command("path_change", i, L("Move the path"), ("path", i, start.x(), start.y()),
                                 path=QTransform.fromTranslate(way.x(), way.y()).map(path))

    def release(self, at, button, keys, pressure):
        self._from = None

    def finish(self):
        self._from = None

    def cancel(self):
        return False

    def draw(self, p):
        pass


__all__ = ["DirectSelect", "MagneticLasso", "Measure", "PathSelect", "QuickSelect"]
