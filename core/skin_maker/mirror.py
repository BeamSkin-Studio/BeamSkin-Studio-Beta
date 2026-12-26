from __future__ import annotations

from typing import Optional

import numpy as np

_GRID = 256
_CELL = 0.08
_FAR = 0.05


def _filled(low: np.ndarray, high: np.ndarray, size: tuple) -> tuple:
    count = (high - low + 1).prod(1)
    owner = np.repeat(np.arange(len(low)), count)
    inside = np.arange(len(owner)) - np.repeat(np.cumsum(count) - count, count)
    cell = np.zeros(len(owner), np.int64)
    for axis in range(low.shape[1]):
        side = (high - low + 1)[owner, axis]
        cell = cell * size[axis] + low[owner, axis] + inside % side
        inside //= side
    order = np.argsort(cell, kind="stable")
    starts = np.searchsorted(cell[order], np.arange(int(np.prod(size)) + 1))
    return starts, owner[order]


class CarSurface:

    def __init__(self, vertices: np.ndarray, parts: list):
        picked = [(i, p) for i, p in enumerate(parts) if p["skin"]]
        rows = [vertices[p["first"]:p["first"] + p["count"] // 3 * 3] for _i, p in picked]
        flat = np.concatenate(rows) if rows else np.empty((0, 10), np.float32)
        triangles = flat.reshape(-1, 3, 10).astype(np.float64)
        owner = np.concatenate([np.full(p["count"] // 3, i) for i, p in picked]) if picked else np.empty(0, int)
        uv = triangles[:, :, 8:10].copy()
        uv[:, :, 1] = 1 - uv[:, :, 1]
        uv -= np.floor(uv.min(1, keepdims=True) + 1e-6)
        area = self._cross(uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0])
        side = np.cross(triangles[:, 1, :3] - triangles[:, 0, :3], triangles[:, 2, :3] - triangles[:, 0, :3])
        size = np.linalg.norm(side, axis=1)
        good = (np.abs(area) > 1e-12) & (size > 1e-10) & (uv.max((1, 2)) <= 1.001)
        self.uv, self.at = uv[good], triangles[good][:, :, :3]
        self.normal = triangles[good][:, :, 3:6].mean(1)
        self.owner, self.area = owner[good], area[good]
        self.stretch = np.sqrt(np.abs(area[good]) / size[good])
        self.names = [p["node"] for p in parts]
        if len(self.uv):
            low = np.clip((self.uv.min(1) * _GRID).astype(int), 0, _GRID - 1)
            high = np.clip((self.uv.max(1) * _GRID).astype(int), 0, _GRID - 1)
            self._uv_cells = _filled(low, high, (_GRID, _GRID))
            self._origin = self.at.min((0, 1)) - _CELL
            self._size = tuple(((self.at.max((0, 1)) - self._origin) / _CELL).astype(int) + 2)
            low = ((self.at.min(1) - self._origin) / _CELL).astype(int)
            high = ((self.at.max(1) - self._origin) / _CELL).astype(int)
            self._cells = _filled(low, high, self._size)

    @staticmethod
    def _cross(a, b):
        return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]

    def _under(self, u: float, v: float) -> Optional[tuple]:
        if not len(self.uv) or not (0 <= u < 1 and 0 <= v < 1):
            return None
        starts, lists = self._uv_cells
        cell = int(u * _GRID) * _GRID + int(v * _GRID)
        near = lists[starts[cell]:starts[cell + 1]]
        if not len(near):
            return None
        a, b, c = self.uv[near, 0], self.uv[near, 1], self.uv[near, 2]
        point = np.array([u, v])
        w1 = self._cross(point - a, c - a) / self.area[near]
        w2 = self._cross(b - a, point - a) / self.area[near]
        w0 = 1 - w1 - w2
        inside = np.minimum(np.minimum(w0, w1), w2)
        best = int(inside.argmax())
        if inside[best] < -1e-3:
            return None
        return int(near[best]), np.array([w0[best], w1[best], w2[best]])

    def part_at(self, u: float, v: float) -> str:
        found = self._under(u, v)
        return self.names[self.owner[found[0]]] if found else ""

    def spot_at(self, u: float, v: float) -> Optional[tuple]:
        found = self._under(u, v)
        if found is None:
            return None
        triangle, weights = found
        normal = self.normal[triangle]
        return (weights @ self.at[triangle]).tolist(), (normal / (np.linalg.norm(normal) or 1)).tolist()

    def opposite(self, u: float, v: float) -> Optional[tuple]:
        found = self._under(u, v)
        if found is None:
            return None
        triangle, weights = found
        spot = weights @ self.at[triangle]
        normal = self.normal[triangle] * (-1, 1, 1)
        spot[0] = -spot[0]
        cell = np.floor((spot - self._origin) / _CELL).astype(int)
        if (cell < 0).any() or (cell >= self._size).any():
            return None
        starts, lists = self._cells
        near = []
        for x in range(max(0, cell[0] - 1), min(self._size[0], cell[0] + 2)):
            for y in range(max(0, cell[1] - 1), min(self._size[1], cell[1] + 2)):
                row = (x * self._size[1] + y) * self._size[2]
                near.append(lists[starts[row + max(0, cell[2] - 1)]:starts[row + min(self._size[2], cell[2] + 2)]])
        near = np.unique(np.concatenate(near))
        near = near[self.normal[near] @ normal > 0.2] if len(near) else near
        if not len(near):
            return None
        weights, distance = self._nearest(spot, self.at[near])
        best = int(distance.argmin())
        if distance[best] > _FAR:
            return None
        other = int(near[best])
        u2, v2 = weights[best] @ self.uv[other]
        return float(u2), float(v2), float(np.clip(self.stretch[other] / self.stretch[triangle], 0.2, 5))

    @staticmethod
    def _nearest(point: np.ndarray, corners: np.ndarray) -> tuple:
        a, b, c = corners[:, 0], corners[:, 1], corners[:, 2]
        ab, ac, ap = b - a, c - a, point - a
        d00, d01, d11 = (ab * ab).sum(1), (ab * ac).sum(1), (ac * ac).sum(1)
        d20, d21 = (ap * ab).sum(1), (ap * ac).sum(1)
        size = d00 * d11 - d01 * d01
        size = np.where(np.abs(size) < 1e-18, 1e-18, size)
        w1, w2 = (d11 * d20 - d01 * d21) / size, (d00 * d21 - d01 * d20) / size
        best = np.stack([1 - w1 - w2, w1, w2], 1)
        out = best.min(1) < 0
        reach = np.full(len(corners), np.inf)
        for i, j in ((0, 1), (1, 2), (2, 0)):
            start, way = corners[:, i], corners[:, j] - corners[:, i]
            t = np.clip(((point - start) * way).sum(1) / np.maximum((way * way).sum(1), 1e-18), 0, 1)
            far = np.linalg.norm(start + way * t[:, None] - point, axis=1)
            nearer = out & (far < reach)
            reach = np.where(nearer, far, reach)
            on_edge = np.zeros((len(corners), 3))
            on_edge[:, i], on_edge[:, j] = 1 - t, t
            best = np.where(nearer[:, None], on_edge, best)
        spots = np.einsum("nk,nkd->nd", best, corners)
        return best, np.linalg.norm(spots - point, axis=1)
