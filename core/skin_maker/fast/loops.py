from __future__ import annotations

import math

import numpy as np

from core.skin_maker import fast
from core.skin_maker.fast import kinds as _k

LARGEST = 40


def places(texels: np.ndarray, x: np.ndarray, y: np.ndarray, left: int, top: int, smooth: bool) -> np.ndarray:
    out = np.empty((*x.shape, 4), np.uint8)
    texels, x, y = np.ascontiguousarray(texels), np.ascontiguousarray(x, np.float32), np.ascontiguousarray(y, np.float32)
    fast._LIBRARY.fast_places(fast.where(out), fast.where(x), fast.where(y), x.size, fast.where(texels), texels.shape[1], left, top, smooth)
    return out


def pile(total: np.ndarray, matrix, low, high, texels: np.ndarray, left: int, top: int) -> None:
    texels = np.ascontiguousarray(texels)
    matrix, low, high = (np.array(v, np.float32) for v in (matrix, low, high))
    fast._LIBRARY.fast_pile(fast.where(total), total.shape[0], fast.where(matrix), fast.where(low), fast.where(high), fast.where(texels),
                            texels.shape[1], left, top)


def unpack(data: np.ndarray, starts: np.ndarray, size: int, channels: int):
    out, starts = np.empty((len(starts), size // channels, channels), np.uint8), np.ascontiguousarray(starts, np.int64)
    return out if fast._LIBRARY.fast_unpack(fast.where(out), fast.where(data), len(data), fast.where(starts), len(starts), size, channels) else None


def _around(name: str, texels: np.ndarray, radius: float, reach: int, share: float = 0, weight=None, marks: int = 0, more: tuple = ()) -> np.ndarray:
    if texels.dtype != np.uint8:
        name, texels = name + "_fine", np.ascontiguousarray(texels, np.float32)
    texels = np.ascontiguousarray(texels)
    height, width, channels = texels.shape
    out = np.empty((height - 2 * reach, width - 2 * reach, channels), np.float32)
    tall = int(radius + 0.5)
    half = np.array([int(math.sqrt((radius + 0.5) ** 2 - dy * dy)) for dy in range(-tall, tall + 1)], np.int32)
    row = np.array([(fast.where(out), fast.where(texels), fast.where(half), 0 if weight is None else fast.where(weight), width, height,
                     channels, reach, tall, marks, share, 0)], _k.AROUND)
    if not getattr(fast._LIBRARY, name)(fast.where(row), *more):
        raise MemoryError("skin_maker: no memory for the fast library")
    return out


def ranked(texels: np.ndarray, radius: float, share: float, reach: int) -> np.ndarray:
    return _around("fast_ranked", texels, radius, reach, share)


def rank(texels: np.ndarray, side: int, place: int, reach: int) -> np.ndarray:
    return _around("fast_rank", texels, side // 2, reach, more=(side, place))


def similar(texels: np.ndarray, radius: float, threshold: float, marks: np.ndarray, reach: int) -> np.ndarray:
    if texels.dtype != np.uint8:
        return _around("fast_similar", texels, radius, reach, 2.5 * threshold, marks=len(marks))
    values = np.arange(256, dtype=np.float32)
    weight = np.clip(1 - np.abs(values[None] - marks[:, None]) / (2.5 * threshold), 0, 1).astype(np.float32)
    return _around("fast_similar", texels, radius, reach, 0, np.stack([weight, weight * values]), len(marks))


def oil(texels: np.ndarray, grey: np.ndarray, size: int, steps: int) -> np.ndarray:
    height, width = grey.shape
    out = np.zeros((height, width, 4), np.float32)
    wide = texels.dtype != np.uint8
    if wide:
        texels = np.rint(np.clip(texels, 0, 255) * 257).astype(np.uint16)
    texels, grey = np.ascontiguousarray(texels), np.ascontiguousarray(grey)
    (fast._LIBRARY.fast_oil_wide if wide else fast._LIBRARY.fast_oil)(fast.where(out), fast.where(texels), fast.where(grey), width, height, size, steps)
    return out


def escape(x: np.ndarray, y: np.ndarray, cx: np.ndarray, cy: np.ndarray, most: int, bound: float) -> tuple:
    count = len(x)
    parts = [np.pad(np.ascontiguousarray(v, np.float64), (0, -count % 16), "edge") for v in (x, y, cx, cy)]
    step, far = np.empty(len(parts[0]), np.int32), np.empty(len(parts[0]), np.float64)
    fast._LIBRARY.fast_escape(fast.where(step), fast.where(far), *(fast.where(v) for v in parts), len(step), most, bound)
    return step[:count], far[:count]


def _reaches(limit: float, *places) -> bool:
    return all(isinstance(v, np.ndarray) and v.dtype == np.float32 and v.shape == places[0].shape and v.size for v in places) and all(
        -limit < float(v.min()) and float(v.max()) < limit for v in places)


def chance(x, y, seed: int):
    if not fast.ON or getattr(x, "size", 0) < 4096 or not _reaches(1 << 30, x, y):
        return None
    out, x, y = np.empty(x.shape, np.float32), np.ascontiguousarray(x), np.ascontiguousarray(y)
    fast._LIBRARY.fast_chance(fast.where(out), fast.where(x), fast.where(y), x.size, int(seed) & 0xFFFFFFFF)
    return out


def clouds(total: np.ndarray, x: np.ndarray, y: np.ndarray, size: float, amount: float, seed: int) -> bool:
    if not fast.ON or x.size < 1024 or not _reaches((1 << 30) * min(size, 1.0), x, y):
        return False
    x, y = np.ascontiguousarray(x), np.ascontiguousarray(y)
    fast._LIBRARY.fast_clouds(fast.where(total), fast.where(x), fast.where(y), x.size, size, amount, int(seed) & 0xFFFFFFFF)
    return True
