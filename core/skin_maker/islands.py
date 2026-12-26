from __future__ import annotations

from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QByteArray, QDataStream, QIODevice, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen

from core.skin_maker.tiles import TILE, empty, painting


def _joined(first: np.ndarray, second: np.ndarray, count: int) -> np.ndarray:
    root = np.arange(count)
    while True:
        a, b = root[first], root[second]
        apart = a != b
        if not apart.any():
            return root
        np.minimum.at(root, np.maximum(a, b)[apart], np.minimum(a, b)[apart])
        while True:
            further = root[root]
            if (further == root).all():
                break
            root = further


class Panels:

    def __init__(self, uv: np.ndarray, mesh: np.ndarray):
        self.uv = np.asarray(uv, np.float64).reshape(-1, 3, 2)
        flat = np.round(self.uv.reshape(-1, 2), 6)
        named = np.concatenate([flat, np.repeat(np.asarray(mesh, np.float64), 3)[:, None]], 1)
        _points, corner = np.unique(named, axis=0, return_inverse=True)
        self.corners = corner.reshape(-1, 3)
        points = int(self.corners.max()) + 1 if len(self.corners) else 0
        root = _joined(self.corners[:, [0, 1]].ravel(), self.corners[:, [1, 2]].ravel(), points)
        _roots, self.panel = np.unique(root[self.corners[:, 0]] if points else np.empty(0, int), return_inverse=True)
        a, b = self.uv[:, 1] - self.uv[:, 0], self.uv[:, 2] - self.uv[:, 0]
        self._cross = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
        self.size = np.bincount(self.panel, np.abs(self._cross) / 2) if len(self.panel) else np.empty(0)
        self._kept: tuple = ((), {})

    def at(self, u: float, v: float) -> int:
        if not len(self.uv):
            return -1
        p, (a, b, c) = np.array([u, v]), (self.uv[:, i] for i in range(3))

        def side(s, t):
            return (t[:, 0] - s[:, 0]) * (p[1] - s[:, 1]) - (t[:, 1] - s[:, 1]) * (p[0] - s[:, 0])
        sides = np.stack([side(a, b), side(b, c), side(c, a)])
        inside = ((sides >= 0).all(0) | (sides <= 0).all(0)) & (self._cross != 0)
        found = np.unique(self.panel[inside])
        return int(found[self.size[found].argmax()]) if len(found) else -1

    def area(self, panel: int, width: int, height: int) -> Callable:
        wanted = (panel, width, height)
        if self._kept[0] != wanted:
            self._kept = (wanted, {})
        made = self._kept[1]
        spots = self.uv * (width, height)
        turned = self._cross < 0
        spots[turned] = spots[turned][:, ::-1]
        low, high = spots.min(1), spots.max(1)
        rim = max(1, min(8, round(width / 2048)))
        mine = self.panel == panel

        def path_of(which: np.ndarray, near: np.ndarray, origin: tuple) -> Optional[QPainterPath]:
            chosen = np.nonzero(which & near)[0]
            if not len(chosen):
                return None
            path = QPainterPath()
            path.setFillRule(Qt.FillRule.WindingFill)
            for a, b, c in (spots[chosen] - origin).tolist():
                path.moveTo(QPointF(*a))
                path.lineTo(QPointF(*b))
                path.lineTo(QPointF(*c))
                path.closeSubpath()
            return path

        def filled(path, wide: bool) -> np.ndarray:
            tile = empty(1)
            if path is not None:
                with painting(tile) as p:
                    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
                    p.setPen(QPen(QColor(0, 0, 0), 2 * rim, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                                  Qt.PenJoinStyle.RoundJoin) if wide else Qt.PenStyle.NoPen)
                    p.setBrush(QColor(0, 0, 0))
                    p.drawPath(path)
            return tile.reshape(TILE, TILE) > 127

        def work(key: tuple):
            origin = (key[0] * TILE, key[1] * TILE)
            near = ((high >= np.subtract(origin, rim)) & (low <= np.add(origin, TILE + rim))).all(1)
            if panel < 0:
                path = path_of(~mine, near, origin)
                found = ~filled(path, True) if path is not None else True
            else:
                path = path_of(mine, near, origin)
                if path is None:
                    return False
                own = filled(path, False)
                if not own.all():
                    own |= filled(path, True) & ~filled(path_of(~mine, near, origin), False)
                found = own
            if found is True or found.all():
                return True
            return found if found.any() else False

        def area(key: tuple):
            if key not in made:
                made[key] = work(key)
            return made[key]
        return area

    def lines(self) -> tuple:
        flat, _owner, outer = self._lines()
        return flat[outer], flat[~outer]

    def edges(self) -> tuple:
        return self._lines()[:2]

    def _lines(self) -> tuple:
        if not len(self.uv):
            return np.empty((0, 4), np.float32), np.empty(0, int), np.empty(0, bool)
        ends = np.sort(np.concatenate([self.corners[:, [0, 1]], self.corners[:, [1, 2]], self.corners[:, [2, 0]]]), 1)
        spots = np.concatenate([self.uv[:, [0, 1]], self.uv[:, [1, 2]], self.uv[:, [2, 0]]])
        long = np.linalg.norm(spots[:, 1] - spots[:, 0], axis=1).reshape(3, -1)
        longest = (long >= long.max(0) * 0.9999).ravel()
        _edges, first, which, count = np.unique(ends, axis=0, return_index=True, return_inverse=True, return_counts=True)
        diagonal = (np.bincount(which.ravel(), longest) >= 2) & (count == 2)
        real = ends[first, 0] != ends[first, 1]
        flat = spots[first].reshape(-1, 4).astype(np.float32)
        kept = real & ((count == 1) | ~diagonal)
        return flat[kept], self.panel[first % len(self.uv)][kept], (count == 1)[kept]


class Spread:

    def __init__(self, items: np.ndarray):
        self.items = items
        low, high = items.min(1), items.max(1)
        self._box = [np.ascontiguousarray(side) for side in (low[:, 0], low[:, 1], high[:, 0], high[:, 1])]

    def seen(self, matrix: tuple, size: tuple) -> np.ndarray:
        left, top, right, bottom = self._box
        sx, sy, x, y = matrix
        return self.items[(right >= (x - 1) / sx) & (left <= (x + size[1] + 1) / sx)
                          & (bottom >= (y - 1) / sy) & (top <= (y + size[0] + 1) / sy)]


_ELEMENT = np.dtype([("kind", ">i4"), ("x", ">f8"), ("y", ">f8")])


def drawn_fill(uv: np.ndarray, matrix: tuple, size: tuple) -> np.ndarray:
    out = np.zeros(size, bool)
    if not len(uv):
        return out
    spots = uv * matrix[:2] - matrix[2:]
    a, b = spots[:, 1] - spots[:, 0], spots[:, 2] - spots[:, 0]
    turned = a[:, 0] * b[:, 1] < a[:, 1] * b[:, 0]
    spots[turned] = spots[turned][:, ::-1]
    parts = np.zeros(len(spots) * 3, _ELEMENT)
    parts["kind"] = np.tile((0, 1, 1), len(spots))
    parts["x"], parts["y"] = spots.reshape(-1, 2).T
    data = QByteArray(b"".join([len(parts).to_bytes(4, "big"), parts.tobytes(), bytes(4), (1).to_bytes(4, "big")]))
    path = QPainterPath()
    QDataStream(data, QIODevice.OpenModeFlag.ReadOnly) >> path
    path.setFillRule(Qt.FillRule.WindingFill)
    image = QImage(size[1], size[0], QImage.Format.Format_Alpha8)
    image.fill(0)
    with QPainter(image) as p:
        p.fillPath(path, QColor(0, 0, 0))
    out[:] = np.frombuffer(image.constBits(), np.uint8).reshape(size[0], image.bytesPerLine())[:, :size[1]] > 127
    return out


def drawn_lines(lines: np.ndarray, matrix: tuple, size: tuple) -> np.ndarray:
    out = np.zeros(size, bool)
    start = lines[:, :2].astype(np.float64) * matrix[:2] - matrix[2:]
    way = lines[:, 2:].astype(np.float64) * matrix[:2] - matrix[2:] - start
    t0, t1 = np.zeros(len(lines)), np.ones(len(lines))
    for axis, limit in ((0, size[1]), (1, size[0])):
        still = np.abs(way[:, axis]) < 1e-9
        by = np.where(still, 1, way[:, axis])
        a, b = -start[:, axis] / by, (limit - start[:, axis]) / by
        gone = still & ((start[:, axis] < 0) | (start[:, axis] >= limit))
        t0 = np.where(still, np.where(gone, 2, t0), np.maximum(t0, np.minimum(a, b)))
        t1 = np.where(still, t1, np.minimum(t1, np.maximum(a, b)))
    seen = t0 <= t1
    start, way, t0, t1 = start[seen], way[seen], t0[seen], t1[seen]
    count = np.ceil(np.abs(way).max(1) * (t1 - t0)).astype(int) + 1
    owner = np.repeat(np.arange(len(count)), count)
    step = np.arange(len(owner)) - np.repeat(np.cumsum(count) - count, count)
    t = t0[owner] + (t1 - t0)[owner] * step / np.maximum(1, count - 1)[owner]
    x = (start[owner, 0] + way[owner, 0] * t).astype(int)
    y = (start[owner, 1] + way[owner, 1] * t).astype(int)
    there = (x >= 0) & (y >= 0) & (x < size[1]) & (y < size[0])
    out[y[there], x[there]] = True
    return out
