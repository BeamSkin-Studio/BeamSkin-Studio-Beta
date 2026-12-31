from __future__ import annotations

import base64
import binascii
import zlib
from functools import lru_cache
from typing import Optional

import numpy as np

from core.skin_maker import depth, presets
from core.skin_maker.filters import FILTERS, Filter, Param

SIDE = 25


def packed(name: str, table: np.ndarray) -> str:
    raw = zlib.compress((np.clip(table, 0, 1) * 65535 + 0.5).astype("<u2").tobytes(), 9)
    return f"{name.replace('|', ' ')}|{base64.b64encode(raw).decode()}"


@lru_cache(8)
def _unpacked(value: str) -> Optional[np.ndarray]:
    try:
        flat = np.frombuffer(zlib.decompress(base64.b64decode(value.partition("|")[2])), "<u2")
        side = round((flat.size / 3) ** (1 / 3))
        return flat.reshape(side, side, side, 3).astype(np.float32) / 65535
    except (ValueError, binascii.Error, zlib.error):
        return None


def _grid() -> np.ndarray:
    v = np.linspace(0, 1, SIDE, dtype=np.float32)
    b, g, r = np.meshgrid(v, v, v, indexing="ij")
    return np.stack([r, g, b], -1)


def applied(table: np.ndarray, rgb: np.ndarray) -> np.ndarray:
    side = table.shape[0]
    at = np.clip(rgb, 0, 1) * (side - 1)
    low = np.minimum(at.astype(np.intp), side - 2)
    part = (at - low).astype(np.float32)
    out = np.zeros(rgb.shape, np.float32)
    for corner in range(8):
        bits = [corner >> i & 1 for i in range(3)]
        weight = np.ones(rgb.shape[:-1], np.float32)
        for i, bit in enumerate(bits):
            weight = weight * (part[..., i] if bit else 1 - part[..., i])
        out += weight[..., None] * table[low[..., 2] + bits[2], low[..., 1] + bits[1], low[..., 0] + bits[0]]
    return out


def from_file(path: str) -> str:
    with open(path, "rb") as f:
        name, values, low, high = presets.cube(f.read())
    grid = _grid()
    grid = (grid - np.float32(low)) / np.maximum(np.float32(high) - np.float32(low), 1e-6)
    if values.ndim == 4:
        made = applied(values, grid)
    else:
        steps = np.linspace(0, 1, len(values))
        made = np.stack([np.interp(grid[..., i], steps, values[:, i]) for i in range(3)], -1)
    return packed(name, made)


def _luma(c):
    return (c @ np.float32([0.299, 0.587, 0.114]))[..., None]


def _curve(c, amount):
    return c + amount * (c - 0.5) * (1 - np.abs(2 * c - 1)) * 2


LOOKS = {
    "Warm evening": lambda c: _curve(c, 0.12) * np.float32([1.08, 0.99, 0.84]) + np.float32([0.02, 0.0, 0.0]),
    "Cold morning": lambda c: _curve(c, 0.08) * np.float32([0.88, 0.99, 1.08]) + np.float32([0.0, 0.01, 0.03]),
    "Bleached": lambda c: _curve(_luma(c) * 0.55 + c * 0.45, 0.35),
    "Old photo": lambda c: 0.07 + 0.86 * (_luma(c) * 0.35 + c * 0.65) * np.float32([1.04, 1.0, 0.86]),
    "Teal and orange": lambda c: c + (1 - _luma(c)) ** 2 * np.float32([-0.10, 0.03, 0.10]) + _luma(c) ** 2 * np.float32([0.09, 0.02, -0.11]),
    "Night": lambda c: (_luma(c) * 0.6 + c * 0.4) ** 1.35 * np.float32([0.62, 0.8, 1.12]),
}


@lru_cache(16)
def built_in(name: str) -> str:
    return packed(name, LOOKS[name](_grid()))


def listed() -> list:
    out = [(name, lambda n=name: built_in(n)) for name in LOOKS]
    for one in presets.listed(presets.TABLES):
        out += [(item.get("name", ""), lambda p=presets.file_of(one, item): from_file(p)) for item in one.items if item.get("file")]
    return out


def _lookup(texels, v):
    table = _unpacked(v["table"]) if v["table"] else None
    if table is None or not v["amount"]:
        return texels
    rgb = texels[..., :3].astype(np.float32) / 255
    made = applied(table, rgb)
    made = rgb + (made - rgb) * (v["amount"] / 100)
    out = texels.copy()
    out[..., :3] = np.clip(made * 255 + depth.half(out), 0, 255)
    return out


FILTERS["color_lookup"] = Filter("color_lookup", "Color lookup", _lookup, (
    Param("table", "Look", "", kind="table"), Param("amount", "Amount", 100, 0, 100, unit="%")))
