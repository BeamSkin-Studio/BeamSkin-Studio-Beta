from __future__ import annotations

import ctypes

import numpy as np

from core.skin_maker import fast
from core.skin_maker.fast import kinds as _k
from core.skin_maker.fast.kinds import BETWEEN, BYTES, TABLE, TILE

FULL = 65535


def _declared() -> None:
    library, spot, whole, long, real = fast._LIBRARY, ctypes.c_void_p, ctypes.c_int, ctypes.c_int64, ctypes.c_float
    for name in ("wide_layers", "wide_halve", "wide_dabs", "wide_warp"):
        getattr(library, name).argtypes = [spot, whole]
    for name, arguments in (("wide_blend", [spot, long, spot, long, whole, whole, whole, real, whole]),
                            ("wide_masked", [spot, long, spot, long, whole, whole, whole, real, whole]),
                            ("wide_bytes", [spot, spot, long]), ("wide_straight", [spot, spot, long]), ("wide_premultiplied", [spot, spot, long]),
                            ("fine_places", [spot, spot, spot, long, spot, whole, whole, whole, whole])):
        getattr(library, name).argtypes, getattr(library, name).restype = arguments, None
    library.fine_blur.argtypes = [spot, whole, whole, whole, ctypes.c_double, whole]


if fast.ON:
    _declared()


def _words(array: np.ndarray) -> np.ndarray:
    from core.skin_maker.depth import as_words
    return np.ascontiguousarray(as_words(array))


def as_bytes(array: np.ndarray) -> np.ndarray:
    array = np.ascontiguousarray(array)
    out = np.empty(array.shape, np.uint8)
    fast._LIBRARY.wide_bytes(fast.where(out), fast.where(array), array.size)
    return out


def straight(bgra: np.ndarray) -> np.ndarray:
    bgra = np.ascontiguousarray(bgra)
    out = np.empty(bgra.shape, np.float32)
    fast._LIBRARY.wide_straight(fast.where(out), fast.where(bgra), bgra.size // 4)
    return out


def premultiplied(rgba: np.ndarray) -> np.ndarray:
    rgba = np.ascontiguousarray(rgba, np.float32)
    out = np.empty(rgba.shape, np.uint16)
    fast._LIBRARY.wide_premultiplied(fast.where(out), fast.where(rgba), rgba.size // 4)
    return out


def _spot(array: np.ndarray, x: int, y: int) -> int:
    return array.__array_interface__["data"][0] + y * array.strides[0] + x * array.strides[1]


def _met(target: np.ndarray, source: np.ndarray, x: int, y: int):
    left, top = max(0, x), max(0, y)
    return left, top, min(target.shape[1], x + source.shape[1]) - left, min(target.shape[0], y + source.shape[0]) - top


def blend(target: np.ndarray, source: np.ndarray, mode: int = 0, opacity: float = 1.0, keep: bool = False, x: int = 0, y: int = 0) -> None:
    source = _words(source)
    left, top, width, height = _met(target, source, x, y)
    if width > 0 and height > 0:
        fast._LIBRARY.wide_blend(_spot(target, left, top), target.strides[0], _spot(source, left - x, top - y), source.strides[0], width, height,
                                 mode, opacity, keep)


def masked(target: np.ndarray, mask: np.ndarray, opacity: float = 1.0, outside: bool = False) -> None:
    mask = _words(mask)
    fast._LIBRARY.wide_masked(_spot(target, 0, 0), target.strides[0], fast.where(mask), mask.strides[0], 4 if mask.ndim == 3 else 1,
                              target.shape[1], target.shape[0], opacity, outside)


class Programs(fast.Programs):
    _ALL = FULL

    def _new(self) -> np.ndarray:
        return np.empty((TILE, TILE, 4), np.uint16)

    def _mask(self, mask) -> tuple:
        if isinstance(mask, (int, float)):
            return 0, round(mask * 257), 0
        texels, outside = mask if isinstance(mask, tuple) else (mask, 255)
        texels = _words(texels)
        self._held.append(texels)
        return fast.where(texels), round(outside * 257), 0 if isinstance(mask, tuple) else BYTES

    def layer(self, texels, mask=255, mode=(0, None), opacity=1.0, keep=False) -> None:
        super().layer(_words(texels), mask, mode, opacity, keep)

    def between(self, mask, amount: float) -> None:
        self.depth -= 1
        spot, value, flags = self._mask(mask)
        self._ops.append((BETWEEN, 0, 0, flags, 0, spot, 0, value, amount, 0, 0))

    def looked_up(self, table, mask=255, mode=(0, None), opacity=1.0, learn=None) -> None:
        spot, value, flags = self._mask(mask)
        self._held.append(table)
        self._ops.append((TABLE, mode[0], int(opacity * 256), flags, 0, spot, fast.where(table), value, opacity, 0, 0))

    def run(self) -> list:
        if not self.outs:
            return []
        ops = np.array(self._ops, _k.OP) if self._ops else np.zeros(1, _k.OP)
        jobs = np.zeros(len(self.outs), _k.WIDE_JOB)
        at = np.array([*self._starts, len(self._ops)], np.int64)
        places = np.array(self._jobs, np.uint64).reshape(-1, 2)
        jobs["out"], jobs["under"] = places[:, 0], places[:, 1]
        jobs["ops"], jobs["count"] = fast.where(ops) + at[:-1].astype(np.uint64) * _k.OP.itemsize, np.diff(at)
        fast._call("wide_layers", jobs)
        return [out if state == 0 else None if state == 1 else int(color)
                for out, state, color in zip(self.outs, jobs["state"].tolist(), jobs["color"].tolist())]


def warped(jobs: list, channels: int, smooth: bool) -> list:
    rows, outs, held = np.zeros(len(jobs), _k.WARP), [], []
    for i, (tiles, matrix) in enumerate(jobs):
        out = np.empty((TILE, TILE, 4) if channels == 4 else (TILE, TILE), np.uint16)
        outs.append(out)
        left, top = min((x for x, _y in tiles), default=0), min((y for _x, y in tiles), default=0)
        across, down = max((x for x, _y in tiles), default=-1) - left + 1, max((y for _x, y in tiles), default=-1) - top + 1
        grid = np.zeros(max(1, across * down), np.uint64)
        for (x, y), texels in tiles.items():
            texels = _words(texels)
            held.append(texels)
            grid[(y - top) * across + x - left] = fast.where(texels)
        held.append(grid)
        rows[i] = (fast.where(out), fast.where(grid), matrix, across, down, left, top, channels, smooth, 0, 0)
    fast._call("wide_warp", rows)
    return [None if state else out for out, state in zip(outs, rows["state"].tolist())]


def halved(parts: list, channels: int = 4) -> list:
    jobs, outs = np.zeros(len(parts), _k.WIDE_HALF), []
    for i, four in enumerate(parts):
        out = np.empty((TILE, TILE, 4) if channels == 4 else (TILE, TILE), np.uint16)
        outs.append(out)
        kind, spot, color = [0] * 4, [0] * 4, [0] * 4
        for j, part in enumerate(four):
            if isinstance(part, int):
                kind[j], color[j] = 1, part
            elif part is not None:
                kind[j], spot[j] = 2, fast.where(part)
        jobs[i] = (fast.where(out), spot, color, 0, kind, channels, 0)
    fast._call("wide_halve", jobs)
    return [out if state == 0 else None if state == 1 else int(color)
            for out, state, color in zip(outs, jobs["state"].tolist(), jobs["all"].tolist())]


def dabs(tiles: dict) -> None:
    rows, jobs = [], []
    for texels, list_ in tiles.values():
        first = len(rows)
        for dab, x, y, opacity in list_:
            height, width = dab.shape[:2]
            left, top = max(0, x), max(0, y)
            wide, high = min(TILE, x + width) - left, min(TILE, y + height) - top
            if wide > 0 and high > 0:
                rows.append((fast.where(dab) + (top - y) * dab.strides[0] + (left - x) * 8, dab.strides[0], left, top, wide, high, opacity, 0))
        if len(rows) > first:
            jobs.append((fast.where(texels), first, len(rows) - first))
    if not jobs:
        return
    table, made = np.array(rows, _k.WIDE_DAB), np.zeros(len(jobs), _k.DABS)
    for i, (tile, first, count) in enumerate(jobs):
        made[i] = tile, fast.where(table) + first * _k.WIDE_DAB.itemsize, count, 0
    fast._call("wide_dabs", made)


def places(texels: np.ndarray, x: np.ndarray, y: np.ndarray, left: int, top: int, smooth: bool) -> np.ndarray:
    out = np.empty((*x.shape, 4), np.float32)
    texels, x, y = (np.ascontiguousarray(v, np.float32) for v in (texels, x, y))
    fast._LIBRARY.fine_places(fast.where(out), fast.where(x), fast.where(y), x.size, fast.where(texels), texels.shape[1], left, top, smooth)
    return out


def blur(texels: np.ndarray, radius: float, passes: int) -> None:
    height, width = texels.shape[:2]
    if not fast._LIBRARY.fine_blur(fast.where(texels), width, height, 4 if texels.ndim == 3 else 1, radius, passes):
        raise MemoryError("skin_maker: no memory for the fast library")
