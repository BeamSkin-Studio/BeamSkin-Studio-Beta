from __future__ import annotations

import threading
from contextlib import contextmanager

import numpy as np

from core.skin_maker import fast
from core.skin_maker.fast import wide

BITS = (8, 16)
_state = threading.local()


def kind(bits: int) -> type:
    return np.uint16 if bits > 8 else np.uint8


def bits_of(array: np.ndarray) -> int:
    return 8 if array.dtype == np.uint8 else 16


def half(array: np.ndarray) -> float:
    return 0.5 if array.dtype == np.uint8 else 0.0


def as_bytes(array: np.ndarray) -> np.ndarray:
    if array.dtype == np.uint8:
        return array
    if array.dtype == np.uint16:
        if fast.ON:
            return wide.as_bytes(array)
        return ((array.astype(np.uint32) * 255 + 32895) >> 16).astype(np.uint8)
    return (np.clip(array, 0, 255) + 0.5).astype(np.uint8)


def as_words(array: np.ndarray) -> np.ndarray:
    if array.dtype == np.uint16:
        return array
    if array.dtype == np.uint8:
        return array * np.uint16(257)
    return (np.clip(array, 0, 255) * np.float32(257) + np.float32(0.5)).astype(np.uint16)


def with_bits(array: np.ndarray, bits: int) -> np.ndarray:
    return as_words(array) if bits > 8 else as_bytes(array)


def like(array: np.ndarray, other: np.ndarray) -> np.ndarray:
    return array if array.dtype == other.dtype else with_bits(array, bits_of(other))


def fine(array: np.ndarray) -> np.ndarray:
    if array.dtype == np.uint16:
        return array * np.float32(1 / 257)
    return array if array.dtype == np.float32 else array.astype(np.float32)


def worked(array: np.ndarray) -> np.ndarray:
    return array if array.dtype == np.uint8 else fine(array)


def color(value: int, bits: int) -> int:
    if bits <= 8:
        return int(value)
    return sum((int(value) >> 8 * i & 255) * 257 << 16 * i for i in range(4))


@contextmanager
def working(bits: int):
    before = getattr(_state, "fine", False)
    _state.fine = bits > 8
    try:
        yield
    finally:
        _state.fine = before


def is_fine() -> bool:
    return getattr(_state, "fine", False)


def _box_radius(radius: float, passes: int) -> float:
    square = radius * radius / passes
    whole = np.floor((np.sqrt(12 * square + 1) - 1) / 2)
    return float(whole + (2 * whole + 1) * (whole * (whole + 1) - 3 * square) / (6 * (square - (whole + 1) ** 2)))


def _means(lines: np.ndarray, radius: float) -> np.ndarray:
    whole, count = int(radius), len(lines)
    part = (1 - (whole * 2 + 1) / (radius * 2 + 1)) / 2
    at = np.arange(-whole - 1, count + whole + 1).clip(0, count - 1)
    wide_ = lines[at]
    sums = np.cumsum(wide_, 0, np.float64)
    inner = sums[2 * whole + 1:2 * whole + 1 + count] - sums[:count]
    return (inner / (radius * 2 + 1) + (wide_[:count].astype(np.float64) + wide_[2 * whole + 2:]) * part).astype(np.float32)


def blurred(array: np.ndarray, radius: float, passes: int = 3) -> np.ndarray:
    out = np.array(array, np.float32, order="C")
    size = _box_radius(radius, passes) if passes > 1 else radius
    if size <= 0 or not out.size:
        return out
    if fast.ON:
        wide.blur(out, size, passes)
        return out
    for _way in range(2):
        for _ in range(passes):
            out = _means(out, size)
        out = out.swapaxes(0, 1)
    return np.ascontiguousarray(out)


__all__ = ["BITS", "as_bytes", "as_words", "bits_of", "blurred", "color", "fine", "half", "is_fine", "kind", "like", "with_bits", "worked", "working"]
