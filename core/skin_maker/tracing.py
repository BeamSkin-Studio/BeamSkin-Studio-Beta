from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QRect
from PySide6.QtGui import QPainterPath

from core.skin_maker import depth
from core.skin_maker.tiles import Surface

_SIDE = 2048
_MOST = 4000


def path_of(selection: Surface, tolerance: float = 1.5) -> QPainterPath:
    box, level = selection.bounds(), 0
    while max(box.width(), box.height()) >> level > _SIDE:
        level += 1
    size = 1 << level
    small = QRect(box.x() >> level, box.y() >> level, (box.width() >> level) + 1, (box.height() >> level) + 1)
    mask = depth.as_bytes(selection.read(small, level))
    mask = (mask if mask.ndim == 2 else mask[..., -1]) >= 128
    path = QPainterPath()
    path.setFillRule(path.fillRule().OddEvenFill)
    loops = [_thinned(loop, tolerance / size + 0.4) for loop in _loops(mask)]
    loops = sorted((loop for loop in loops if len(loop) > 2), key=len, reverse=True)
    count = 0
    for loop in loops:
        count += len(loop)
        if count > _MOST:
            break
        _add(path, [((x + small.x()) * size, (y + small.y()) * size) for x, y in loop])
    return path


def _loops(mask: np.ndarray) -> list:
    m = np.pad(mask, 1)
    after: dict = {}

    def edges(there, start, end):
        for y, x in zip(*np.nonzero(there)):
            after.setdefault((int(x) + start[0], int(y) + start[1]), []).append((int(x) + end[0], int(y) + end[1]))
    inside = m[1:-1, 1:-1]
    edges(inside & ~m[:-2, 1:-1], (0, 0), (1, 0))
    edges(inside & ~m[1:-1, 2:], (1, 0), (1, 1))
    edges(inside & ~m[2:, 1:-1], (1, 1), (0, 1))
    edges(inside & ~m[1:-1, :-2], (0, 1), (0, 0))
    out = []
    while after:
        start = at = next(iter(after))
        loop, way = [start], None
        while True:
            ends = after[at]
            if len(ends) > 1 and way is not None:
                ends.sort(key=lambda e: way[0] * (e[1] - at[1]) - way[1] * (e[0] - at[0]))
            to = ends.pop()
            if not ends:
                del after[at]
            way, at = (to[0] - at[0], to[1] - at[1]), to
            if at == start:
                break
            loop.append(at)
        out.append(loop)
    return out


def _thinned(loop: list, tolerance: float) -> list:
    points = np.array(loop, np.float64)
    if len(points) < 4:
        return loop
    points = (points + np.roll(points, -1, 0)) / 2
    corner = _square_corners(np.array(loop, np.float64), 5)
    if corner is not None:
        return corner
    far = int(np.argmax(((points - points[0]) ** 2).sum(1)))
    keep = np.zeros(len(points) + 1, bool)
    closed = np.vstack([points, points[:1]])
    keep[[0, far, len(points)]] = True
    todo = [(0, far), (far, len(points))]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        way, between = closed[b] - closed[a], closed[a + 1:b] - closed[a]
        length = math.hypot(*way)
        off = np.abs(way[0] * between[:, 1] - way[1] * between[:, 0]) / length if length > 1e-9 else np.hypot(*between.T)
        i = int(np.argmax(off))
        if off[i] > tolerance:
            keep[a + 1 + i] = True
            todo += [(a, a + 1 + i), (a + 1 + i, b)]
    return [tuple(p) for p in closed[:-1][keep[:-1]]]


def _square_corners(points: np.ndarray, least: int):
    before, after = points - np.roll(points, 1, 0), np.roll(points, -1, 0) - points
    corners = points[(before != after).any(1)]
    if not 4 <= len(corners) <= 64:
        return None
    sides = np.abs(np.roll(corners, -1, 0) - corners).sum(1)
    return [tuple(p) for p in corners] if sides.min() >= least else None


def _add(path: QPainterPath, points: list) -> None:
    n = len(points)

    def turn(i):
        (ax, ay), (bx, by), (cx, cy) = points[i - 1], points[i], points[(i + 1) % n]
        a, b = math.atan2(by - ay, bx - ax), math.atan2(cy - by, cx - bx)
        return abs((b - a + math.pi) % (2 * math.pi) - math.pi)
    sharp = [turn(i) > 0.9 for i in range(n)]

    def handle(i, to, sign):
        if sharp[i]:
            return points[i]
        (ax, ay), (bx, by), (cx, cy) = points[i - 1], points[i], points[(i + 1) % n]
        dx, dy = cx - ax, cy - ay
        length = math.hypot(dx, dy) or 1
        far = math.hypot(points[to][0] - bx, points[to][1] - by) / 3
        return bx + sign * dx / length * far, by + sign * dy / length * far
    path.moveTo(*points[0])
    for i in range(n):
        j = (i + 1) % n
        if sharp[i] and sharp[j]:
            path.lineTo(*points[j])
        else:
            path.cubicTo(*handle(i, j, 1), *handle(j, i, -1), *points[j])
    path.closeSubpath()


def outline_path(mask: np.ndarray, tolerance: float = 0.9) -> QPainterPath:
    path = QPainterPath()
    path.setFillRule(path.fillRule().OddEvenFill)
    for loop in _loops(mask):
        loop = _thinned(loop, tolerance)
        if len(loop) > 2:
            _add(path, loop)
    return path
