from __future__ import annotations

import math
import threading
from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF, QTransform

from core.skin_maker import adjustments, depth, effects, fast, gradients, lookup, patterns
from core.skin_maker.blend import blend
from core.skin_maker.fast import wide
from core.skin_maker.filters import FILTERS, Once, Place, table_of, through
from core.skin_maker.tiles import (DEST_IN, DEST_OUT, PLUS, TILE, Surface, _halve, draw, empty, image_of, keys_in,
                                   make_cell, mix, painting, premultiplied, straight, tile_rect)
from core.skin_maker.work import CREW, run_all


class Op:
    region = QRect()
    slow = False
    few = False
    error: Optional[Exception] = None
    known: dict = {}

    def render(self, source: Surface, key: tuple, level: int) -> Optional[np.ndarray]:
        raise NotImplementedError


def compute(op: Op, source: Surface, progress: Callable = lambda done: None,
            cancelled: Callable = lambda: False) -> Optional[dict]:
    keys = keys_in(op.region.intersected(source.rect))

    def one(key):
        return _within(source, key, op.known[key] if key in op.known else op.render(source, key, 0))
    if fast.ON and hasattr(op, "prepare"):
        cells = []
        for start in range(0, len(keys), 128):
            if cancelled():
                return None
            progress(start / len(keys))
            op.prepare(keys[start:start + 128], 0)
            cells += [one(key) for key in keys[start:start + 128]]
        return dict(zip(keys, cells))
    cells = [one(key) for key in keys] if len(keys) < 4 and not op.slow else run_all(one, keys, progress, cancelled, op.few)
    if op.error is not None:
        raise op.error
    return None if cells is None else dict(zip(keys, cells))


def _within(source: Surface, key: tuple, array):
    right, bottom = source.width - key[0] * TILE, source.height - key[1] * TILE
    if array is not None and (right < TILE or bottom < TILE):
        array = array.copy()
        array[max(0, bottom):], array[:, max(0, right):] = 0, 0
    old = source.tile(key)
    return source.cells.get(key) if array is old else make_cell(array)


BLACK, WHITE = (0, 0, 0, 255), (255, 255, 255, 255)


def _read_on(source: Surface, area: QRect, level: int) -> np.ndarray:
    whole = QRect(0, 0, max(1, source.width >> level), max(1, source.height >> level))
    if whole.contains(area):
        return source.read(area, level)
    near = area.intersected(whole)
    if near.isEmpty():
        near = QRect(min(max(area.x(), 0), whole.right()), min(max(area.y(), 0), whole.bottom()), 1, 1)
        if area.x() <= whole.right() and area.right() >= 0:
            near.setLeft(max(0, area.x()))
            near.setRight(min(whole.right(), area.right()))
        if area.y() <= whole.bottom() and area.bottom() >= 0:
            near.setTop(max(0, area.y()))
            near.setBottom(min(whole.bottom(), area.bottom()))
    texels = source.read(near, level)
    if area.contains(near):
        out = np.empty((area.height(), area.width(), *texels.shape[2:]), texels.dtype)
        x0, y0 = near.x() - area.x(), near.y() - area.y()
        x1, y1 = x0 + near.width(), y0 + near.height()
        out[y0:y1, x0:x1] = texels
        out[y0:y1, :x0], out[y0:y1, x1:] = texels[:, :1], texels[:, -1:]
        out[:y0], out[y1:] = out[y0:y0 + 1], out[y1 - 1:y1]
        return out
    rows = np.clip(np.arange(area.y(), area.y() + area.height()) - near.y(), 0, near.height() - 1)
    columns = np.clip(np.arange(area.x(), area.x() + area.width()) - near.x(), 0, near.width() - 1)
    return texels[rows[:, None], columns[None]]


def _around(key: tuple, reach: int) -> QRect:
    return QRect(key[0] * TILE - reach, key[1] * TILE - reach, TILE + 2 * reach, TILE + 2 * reach)


def _rgb(value: str, colors: tuple) -> tuple:
    if value in ("first", "second"):
        return tuple(colors[value == "second"][:3])
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


class FilterOp(Op):
    def __init__(self, filter_id: str, values: dict, source: Surface, selection: Optional[Surface] = None,
                 colors: tuple = (BLACK, WHITE)):
        self.filter, self.values, self.selection = FILTERS[filter_id], dict(values), selection
        self.colors, self.once, self.slow = colors, Once(), not self.filter.table
        self.few = getattr(self.filter.owner, "kind", "") == "python"
        if self.filter.owner is None:
            for p in self.filter.params:
                if p.kind == "color":
                    self.values[p.key] = _rgb(self.values[p.key], colors)
        reach = self.filter.reach(self.values)
        self._draws = self.filter.placed and self.filter.draws
        region = source.rect if self._draws else source.bounds().adjusted(-reach, -reach, reach, reach)
        region = region.intersected(source.rect)
        self.region = region if selection is None else region.intersected(selection.bounds())
        box = source.rect if selection is None else selection.bounds()
        self._box = (box.left(), box.top(), box.right() + 1, box.bottom() + 1)
        self.table = table_of(self.filter, self.values, source.bits) if self.filter.table else None

    def _mask(self, level: int) -> Optional[np.ndarray]:
        if self.selection is None:
            return None
        width, height = (max(1, side >> level) for side in (self.selection.width, self.selection.height))
        return depth.as_bytes(self.selection.read(QRect(0, 0, width, height), level))

    def render(self, source, key, level):
        old = source.tile(key, level)
        mask = None
        if self.selection is not None:
            mask = self.selection.tile(key, level)
            if mask is None:
                return old
        if self.error is not None:
            return old
        try:
            with depth.working(source.bits):
                new = self._from_full(source, key, level, old) if self.filter.fine and 0 < level <= 2 else self._made(source, key, level, old)
        except Exception as e:
            self.error = e
            return old
        return new if mask is None or new is old else mix(old, new, mask)

    def _from_full(self, source, key, level, old):
        side = TILE >> level
        out = empty(4, source.bits)
        for y in range(1 << level):
            for x in range(1 << level):
                spot = (key[0] << level) + x, (key[1] << level) + y
                made = self._made(source, spot, 0, source.tile(spot))
                if made is not None:
                    for _ in range(level):
                        made = _halve(made)
                    out[y * side:(y + 1) * side, x * side:(x + 1) * side] = made
        return out if old is not None or out.any() else None

    def _made(self, source, key, level, old):
        filter_, values = self.filter, self.filter.scaled(self.values, level)
        reach, kind = filter_.reach(values), depth.kind(source.bits)

        def finished(new):
            return premultiplied(new) if not filter_.premultiplied else np.array(new, np.uint8, order="C") if kind is np.uint8 else np.ascontiguousarray(depth.as_words(new))
        if filter_.placed:
            if not self._draws and not source.read(_around(key, reach), level).any():
                return old
            place = Place(lambda *area: depth.worked(_read_on(source, QRect(*area[:4]), area[4])), key[0] * TILE, key[1] * TILE, TILE,
                          level, (source.width, source.height), self._box, self.colors, self.once, self._mask, source.bits)
            return finished(filter_.apply(place, values))
        if reach:
            texels = _read_on(source, _around(key, reach), level)
            if not texels.any():
                return old
            new = filter_.apply(depth.worked(texels) if filter_.premultiplied else straight(texels), values)
            return finished(new[reach:reach + TILE, reach:reach + TILE])
        if old is None:
            return None
        one_color = source.cell(key, level).solid is not None
        texels = straight(old[:1, :1] if one_color else old)
        if self.table is not None:
            texels = through(self.table, texels)
        else:
            texels = filter_.apply(texels, values)
        new = premultiplied(texels)
        return np.broadcast_to(new, (TILE, TILE, 4)).copy() if one_color else new


_NOTHING = object()


class Progressive(Op):

    def __init__(self, op: Op, ready: Callable, before: Optional["Progressive"] = None):
        self.op, self.region, self._ready, self.few = op, op.region, ready, op.few
        self._lock = threading.Lock()
        self._made: dict = {}
        self._asked: set = set()
        self._stopped = False
        self._shown = {}
        if before is not None:
            before.stop()
            with before._lock:
                self._shown = {**before._shown, **before._made}

    @property
    def error(self):
        return self.op.error

    @property
    def waiting(self) -> int:
        return len(self._asked) - len(self._made)

    def made(self) -> dict:
        with self._lock:
            return {key: made for (level, key), made in self._made.items() if not level}

    def render(self, source, key, level):
        spot = (level, key)
        with self._lock:
            if spot in self._made:
                return self._made[spot]
            asked, shown = spot in self._asked, self._shown.get(spot, _NOTHING)
        if not asked and not self._stopped:
            self._asked.add(spot)
            CREW.submit(self, lambda: self._work(source, key, level))
        return source.tile(key, level) if shown is _NOTHING else shown

    def _work(self, source, key, level) -> None:
        if not self._stopped:
            made = self.op.render(source, key, level)
            with self._lock:
                self._made[(level, key)] = made
                self._shown.pop((level, key), None)
            if not self._stopped:
                self._ready(key, level)

    def stop(self) -> None:
        if not self._stopped:
            self._stopped = True
            CREW.drop(self)


class PaintOp(Op):

    def __init__(self, region: QRect, selection: Optional[Surface] = None, opacity: float = 1.0,
                 mode: str = "normal", keep_alpha: bool = False, erase: bool = False):
        self.selection, self.opacity, self.mode = selection, opacity, mode
        self.keep_alpha, self.erase = keep_alpha, erase
        self.region = region if selection is None else region.intersected(selection.bounds())

    def paint(self, painter: QPainter) -> None:
        raise NotImplementedError

    def _drawn(self, key: tuple, level: int, bits: int = 8) -> np.ndarray:
        made = empty(4, bits)
        with painting(made) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.translate(-key[0] * TILE, -key[1] * TILE)
            painter.scale(1 / (1 << level), 1 / (1 << level))
            self.paint(painter)
        return made

    def render(self, source, key, level):
        old = source.tile(key, level)
        mask = None
        if self.selection is not None:
            mask = self.selection.tile(key, level)
            if mask is None:
                return old
        made = self._drawn(key, level, source.bits)
        if mask is not None:
            draw(made, mask, DEST_IN)
        new = empty(4, source.bits) if old is None else old.copy()
        if self.erase:
            draw(new, made, DEST_OUT, self.opacity)
        else:
            blend(new, made, self.mode, self.opacity, self.keep_alpha)
        return new


class FillOp(PaintOp):
    def __init__(self, color: QColor, region: QRect, pattern: tuple = (), **how):
        super().__init__(region, **how)
        self.color, self.pattern = color, pattern

    def _drawn(self, key, level, bits=8):
        made = super()._drawn(key, level, bits) if not self.pattern else None
        if made is None:
            made = patterns.drawn(self.pattern[0], self.color, self.pattern[1], key, level)
            made = super()._drawn(key, level, bits) if made is None else made.copy() if bits == 8 else depth.as_words(made)
        return made

    def paint(self, painter):
        painter.fillRect(QRectF(self.region), self.color)


class PathOp(PaintOp):
    def __init__(self, path: QPainterPath, region: QRect, fill: Optional[QColor], line: Optional[QPen] = None,
                 smooth: bool = True, **how):
        width = math.ceil(line.widthF()) + 2 if line is not None else 2
        super().__init__(path.boundingRect().toAlignedRect().adjusted(-width, -width, width, width)
                         .intersected(region), **how)
        self.path, self.fill, self.line, self.smooth = path, fill, line, smooth

    def paint(self, painter):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, self.smooth)
        painter.setPen(self.line if self.line is not None else Qt.PenStyle.NoPen)
        painter.setBrush(self.fill if self.fill is not None else Qt.BrushStyle.NoBrush)
        painter.drawPath(self.path)


class GradientOp(PaintOp):

    def __init__(self, form: str, start: QPointF, end: QPointF, stops, region: QRect, reverse: bool = False, repeat: str = "none",
                 only_alpha: bool = False, **how):
        super().__init__(region, **how)
        self.form, self.start, self.end, self.repeat, self.only_alpha = form, start, end, repeat, only_alpha
        if reverse:
            stops = [(1 - at, color) for at, color in reversed(stops)]
        self.colors = gradients.table(stops)

    def _drawn(self, key, level, bits=8):
        return gradients.drawn(self.form, self.start, self.end, self.colors, key, level, self.repeat, bits=bits)

    def render(self, source, key, level):
        if not self.only_alpha:
            return super().render(source, key, level)
        old = source.tile(key, level)
        mask = self.selection.tile(key, level) if self.selection is not None else None
        if old is None or self.selection is not None and mask is None:
            return old
        new = old.copy()
        draw(new, self._drawn(key, level, source.bits), DEST_IN)
        if source.bits > 8 and self.opacity < 1:
            cover = np.full((TILE, TILE), 65535, np.uint16) if mask is None else depth.as_words(mask)
            return mix(old, new, (cover * np.float32(self.opacity) + np.float32(0.5)).astype(np.uint16))
        return new if mask is None and self.opacity >= 1 else mix(old, new, (
            np.full((TILE, TILE), 255, np.uint8) if mask is None else mask) if self.opacity >= 1 else (
            (255 if mask is None else mask) * np.full((TILE, TILE), self.opacity, np.float32) + 0.5).astype(np.uint8))


def _over_rest(rest: Optional[np.ndarray], moved: Optional[np.ndarray]) -> Optional[np.ndarray]:
    if rest is None or moved is None:
        return moved if rest is None else rest
    out, full = rest.copy(), 255 if rest.dtype == np.uint8 else 65535
    a, b = rest[..., 3], moved[..., 3]
    soft = (a > 0) & (a < full) & (b > 0) & (b < full)
    draw(out, moved)
    if soft.any():
        under, over = rest[soft].astype(np.float32), moved[soft].astype(np.float32)
        room = np.minimum(1, (full - over[:, 3:]) / under[:, 3:])
        both = over + under * room
        nearly = both[:, 3] >= full * (240 / 255)
        both[nearly] *= full / both[nearly][:, 3:]
        out[soft] = np.minimum(full, both + 0.5)
    return out


def is_exact(matrix: QTransform) -> bool:
    if not matrix.isAffine():
        return False
    parts = (matrix.m11(), matrix.m12(), matrix.m21(), matrix.m22())
    whole = all(abs(v - round(v)) < 1e-9 for v in (*parts, matrix.dx(), matrix.dy()))
    return whole and sorted(abs(round(v)) for v in parts) == [0, 0, 1, 1] and abs(parts[0]) == abs(parts[3])


class TransformOp(Op):

    def __init__(self, lifted: Surface, bounds: QRect, matrix: QTransform, rest: Optional[Surface] = None,
                 smooth: bool = True, within: Optional[QRect] = None):
        self.lifted, self.bounds, self.matrix, self.rest, self.smooth = lifted, bounds, matrix, rest, smooth
        self.back, self.possible = matrix.inverted()
        self.exact = self.possible and is_exact(matrix)
        self.frame = matrix.map(QPolygonF(QRectF(bounds).adjusted(-2, -2, 2, 2)))
        self.landing = self.frame.boundingRect().toAlignedRect().adjusted(-2, -2, 2, 2)
        self.region = bounds.united(self.landing).intersected(lifted.rect) if within is None else self.landing.intersected(within)
        stretch = math.sqrt(abs(matrix.determinant())) if self.possible else 1
        self.halvings = math.floor(-math.log2(max(stretch, 1e-6)))
        self._ready: dict = {}

    def prepare(self, keys: list, level: int) -> None:
        if not fast.ON or not self.possible:
            return
        if len(self._ready) + len(keys) > 512:
            self._ready.clear()
        todo, jobs = [], []
        for key in keys:
            if (level, key) in self._ready:
                continue
            area = tile_rect(key, level)
            found = self._from(area, level) if area.intersects(self.landing) else None
            if found is None:
                self._ready[(level, key)] = None
                continue
            source, at = found
            size = 1 << at
            todo.append((key, keys_in(QRectF(source.x() / size, source.y() / size, source.width() / size, source.height() / size).toAlignedRect()
                                      .adjusted(-1, -1, 1, 1).intersected(QRect(0, 0, *self.lifted.size_at(at)))), at))
            m = QTransform.fromScale(1 << level, 1 << level) * QTransform.fromTranslate(area.x(), area.y()) * self.back * QTransform.fromScale(1 / size, 1 / size)
            jobs.append((m.m11(), m.m21(), m.m31(), m.m12(), m.m22(), m.m32(), m.m13(), m.m23(), m.m33()))
        for at in {at for _key, _spots, at in todo}:
            self.lifted.prepare(list({spot for _key, spots, size_ in todo for spot in spots if size_ == at}), at)
        given = [({spot: texels for spot in spots if (texels := self.lifted.tile(spot, at)) is not None}, m) for (_key, spots, at), m in zip(todo, jobs)]
        whole = level == 0 and (self.exact or self.matrix.type() in (QTransform.TransformationType.TxNone, QTransform.TransformationType.TxTranslate))
        warped = fast.warped if self.lifted.bits == 8 else wide.warped
        made = warped(given, self.lifted.channels, self.smooth and not whole) if given else ()
        for (key, _spots, _at), texels in zip(todo, made):
            self._ready[(level, key)] = texels

    def render(self, _source, key, level):
        rest = self.rest.tile(key, level) if self.rest is not None else None
        if (level, key) not in self._ready:
            self.prepare([key], level)
        moved = self._ready[(level, key)] if (level, key) in self._ready else self._moved(key, level) if self.possible else None
        if rest is not None and moved is not None:
            moved = depth.like(moved, rest)
        return moved if self.lifted.channels == 1 else _over_rest(rest, moved)

    def _from(self, area: QRect, level: int) -> Optional[tuple]:
        at = max(0, level + self.halvings)
        if self.matrix.isAffine():
            source = self.back.mapRect(QRectF(area))
        else:
            part = self.frame.intersected(QPolygonF(QRectF(area)))
            if part.isEmpty():
                return None
            source = self.back.map(part).boundingRect()
            at = max(0, level + self._halvings(part))
        source = source.intersected(QRectF(self.bounds.adjusted(-4, -4, 4, 4)))
        if source.isEmpty():
            return None
        while (source.width() * source.height()) / (1 << 2 * at) > 1 << 25:
            at += 1
        return source, at

    def _moved(self, key, level):
        area = tile_rect(key, level)
        if not area.intersects(self.landing):
            return None
        if self.exact and level == 0:
            return self._turned(area)
        found = self._from(area, level)
        if found is None:
            return None
        source, at = found
        size = 1 << at
        left, top = math.floor(source.left() / size) - 2, math.floor(source.top() / size) - 2
        part = QRect(left, top, math.ceil(source.right() / size) + 2 - left, math.ceil(source.bottom() / size) + 2 - top)
        texels = self.lifted.read(part, at)
        if not texels[::31, ::31].any() and not texels.any():
            return None
        out = empty(self.lifted.channels, self.lifted.bits)
        with painting(out) as painter:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self.smooth)
            painter.setTransform(QTransform.fromScale(size, size) * QTransform.fromTranslate(left * size, top * size)
                                 * self.matrix * QTransform.fromTranslate(-area.x(), -area.y())
                                 * QTransform.fromScale(1 / (1 << level), 1 / (1 << level)))
            painter.drawImage(0, 0, image_of(texels))
        return out

    def _halvings(self, part: QPolygonF) -> int:
        least = math.inf
        for i in range(part.count()):
            x, y = part[i].x(), part[i].y()
            there = [self.back.map(QPointF(x + dx, y + dy)) for dx, dy in ((0, 0), (0.5, 0), (0, 0.5))]
            across, down = there[1] - there[0], there[2] - there[0]
            least = min(least, 4 * abs(across.x() * down.y() - across.y() * down.x()))
        return math.floor(0.5 * math.log2(max(least, 1e-6)) + 0.25)

    def _turned(self, area: QRect):
        m = self.matrix
        source = self.back.mapRect(QRectF(area))
        part = QRect(round(source.x()), round(source.y()), round(source.width()), round(source.height()))
        texels = self.lifted.read(part)
        if round(m.m11()):
            flip_x, flip_y = m.m11() < 0, m.m22() < 0
        else:
            texels = texels.swapaxes(0, 1)
            flip_x, flip_y = m.m21() < 0, m.m12() < 0
        texels = texels[::-1 if flip_y else 1, ::-1 if flip_x else 1]
        return np.ascontiguousarray(texels).copy() if texels.any() else None


__all__ = ["Op", "FilterOp", "PaintOp", "FillOp", "PathOp", "GradientOp", "TransformOp", "compute", "is_exact", "PLUS"]
