from __future__ import annotations

import math

import numpy as np
from PySide6.QtGui import QColor

from core.skin_maker.tiles import TILE

FORMS = {"linear": "Linear", "reflected": "Reflected", "radial": "Radial", "diamond": "Diamond", "square": "Square", "angle": "Angle",
         "conical": "Conical", "spiral": "Spiral (clockwise)", "spiral_back": "Spiral (counterclockwise)"}
REPEATS = {"none": "None", "wrap": "Again and again", "mirror": "Back and forth"}
_STEPS = 1024

PLAIN = ((0.0, "first", 1.0), (1.0, "second", 1.0))
PRESETS = (
    ("First to second color", PLAIN),
    ("First color to transparent", ((0.0, "first", 1.0), (1.0, "first", 0.0))),
    ("Black, white", ((0.0, "#000000", 1.0), (1.0, "#ffffff", 1.0))),
    ("Rainbow", ((0.0, "#ff0000", 1.0), (0.17, "#ffff00", 1.0), (0.33, "#00ff00", 1.0), (0.5, "#00ffff", 1.0), (0.67, "#0000ff", 1.0),
                 (0.83, "#ff00ff", 1.0), (1.0, "#ff0000", 1.0))),
    ("Fire", ((0.0, "#1a0500", 1.0), (0.3, "#b3140a", 1.0), (0.6, "#ff7a00", 1.0), (0.85, "#ffd84a", 1.0), (1.0, "#fffbe0", 1.0))),
    ("Sunset", ((0.0, "#1b1a4b", 1.0), (0.4, "#8b2f7a", 1.0), (0.7, "#f2603c", 1.0), (1.0, "#ffd27a", 1.0))),
    ("Chrome", ((0.0, "#2b6fb8", 1.0), (0.45, "#ffffff", 1.0), (0.5, "#5a4128", 1.0), (0.65, "#d9a84e", 1.0), (1.0, "#ffffff", 1.0))),
    ("Steel", ((0.0, "#5d646b", 1.0), (0.25, "#d9dee2", 1.0), (0.5, "#7b838a", 1.0), (0.75, "#eef1f3", 1.0), (1.0, "#666d74", 1.0))),
    ("Gold", ((0.0, "#7a4d0b", 1.0), (0.3, "#f7dd86", 1.0), (0.55, "#b57d1e", 1.0), (0.8, "#fff1b0", 1.0), (1.0, "#8a5a12", 1.0))),
    ("Stripe that fades out", ((0.0, "first", 0.0), (0.5, "first", 1.0), (1.0, "first", 0.0))),
)


def valid(value):
    try:
        out = tuple(sorted((min(1.0, max(0.0, float(at))), str(color), min(1.0, max(0.0, float(alpha)))) for at, color, alpha in value))
    except (TypeError, ValueError):
        return None
    good = len(out) >= 2 and all(color in ("first", "second") or len(color) == 7 and QColor(color).isValid() for _at, color, _alpha in out)
    return out if good else None


def resolved(stops, first: QColor, second: QColor) -> tuple:
    out = []
    for at, color, alpha in stops:
        c = QColor(first if color == "first" else second if color == "second" else color)
        c.setAlphaF(c.alphaF() * alpha)
        out.append((at, c))
    return tuple(out)


def table(stops) -> np.ndarray:
    at = np.linspace(0, 1, _STEPS)
    where = [stop[0] for stop in stops]
    colors = [(c.blue() * c.alphaF(), c.green() * c.alphaF(), c.red() * c.alphaF(), 255 * c.alphaF()) for _at, c in stops]
    return np.stack([np.interp(at, where, [c[i] for c in colors]) for i in range(4)], -1).astype(np.float32)


def position(form: str, along: np.ndarray, across: np.ndarray) -> np.ndarray:
    if form == "radial":
        return np.hypot(along, across)
    if form == "diamond":
        return np.abs(along) + np.abs(across)
    if form == "square":
        return np.maximum(np.abs(along), np.abs(across))
    if form == "reflected":
        return np.abs(along)
    if form in ("angle", "conical", "spiral", "spiral_back"):
        turn = np.arctan2(across, along) / (2 * math.pi)
        if form == "conical":
            return np.abs(turn) * 2
        if form == "angle":
            return -turn % 1
        return (np.hypot(along, across) + (turn if form == "spiral_back" else -turn)) % 1
    return along


def _repeated(t: np.ndarray, repeat: str) -> np.ndarray:
    if repeat == "wrap":
        return t % 1
    if repeat == "mirror":
        return 1 - np.abs(t % 2 - 1)
    return t.clip(0, 1)


def _grain(key: tuple) -> np.ndarray:
    x = np.arange(TILE, dtype=np.float32) + key[0] * TILE % 4096
    y = (np.arange(TILE, dtype=np.float32) + key[1] * TILE % 4096)[:, None]
    return 52.9829189 * ((0.06711056 * x + 0.00583715 * y) % 1) % 1


def drawn(form: str, start, end, colors: np.ndarray, key: tuple, level: int, repeat: str = "none", grain: bool = True, bits: int = 8) -> np.ndarray:
    dx, dy = end.x() - start.x(), end.y() - start.y()
    far = max(1e-4, dx * dx + dy * dy)
    size = 1 << level
    x = ((np.arange(TILE, dtype=np.float32) + 0.5) + key[0] * TILE) * size - np.float32(start.x())
    y = (((np.arange(TILE, dtype=np.float32) + 0.5) + key[1] * TILE) * size - np.float32(start.y()))[:, None]
    t = _repeated(position(form, (x * dx + y * dy) / far, (y * dx - x * dy) / far), repeat)
    if bits > 8:
        t = t * (_STEPS - 1)
        low = t.astype(np.int32)
        below = colors[low]
        made = below + (colors[np.minimum(low + 1, _STEPS - 1)] - below) * (t - low)[..., None].astype(np.float32)
        return (made * np.float32(257) + np.float32(0.5)).astype(np.uint16)
    made = colors[(t * (_STEPS - 1) + 0.5).astype(np.int32)]
    return (made + (_grain(key)[..., None] if grain and not level else 0.5)).clip(0, 255).astype(np.uint8)


__all__ = ["FORMS", "PLAIN", "PRESETS", "REPEATS", "drawn", "position", "resolved", "table", "valid"]
