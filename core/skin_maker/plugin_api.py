from __future__ import annotations

import collections
import colorsys
import fractions
import functools
import itertools
import random as _random
import statistics
import string

import numpy as np

from core.skin_maker import depth as _depth
from core.skin_maker.fast import loops as _loops

API = 1
_LUMA = np.array([0.299, 0.587, 0.114], np.float32)


class PluginError(Exception):
    pass


class Settings(dict):

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(f"This plugin has no setting “{name}”. It has: {', '.join(self) or 'none'}.") from None


def floats(texels: np.ndarray) -> np.ndarray:
    wide = texels.astype(np.float32)
    alpha = wide[..., 3:]
    out = np.empty(wide.shape, np.float32)
    if texels.dtype == np.uint8:
        out[..., :3] = wide[..., 2::-1] / np.maximum(alpha, 1)
    else:
        out[..., :3] = np.minimum(wide[..., 2::-1] / np.maximum(alpha, 1e-6), 1)
    out[..., 3:] = alpha / 255
    return out


def texels(picture: np.ndarray) -> np.ndarray:
    picture = np.clip(np.nan_to_num(picture, nan=0.0, posinf=1.0, neginf=0.0), 0, 1).astype(np.float32, copy=False)
    if _depth.is_fine():
        out = np.empty(picture.shape, np.float32)
        out[..., 3:] = picture[..., 3:] * 255
        out[..., 2::-1] = picture[..., :3] * out[..., 3:]
        return out
    alpha = np.round(picture[..., 3:] * 255)
    out = np.empty(picture.shape, np.uint8)
    out[..., 2::-1] = picture[..., :3] * alpha + 0.5
    out[..., 3:] = alpha
    return out


def kept(made: np.ndarray, seen: np.ndarray, source: np.ndarray) -> np.ndarray:
    same = ((np.clip(made, 0, 1) * 255 + 0.5).astype(np.uint8) == seen).all(-1, keepdims=True)
    return np.where(same, source, made)


def finished(made, source: np.ndarray, uint8: bool = False) -> np.ndarray:
    if made is None:
        raise PluginError("render() returned nothing. It must return the new picture.")
    made = np.asarray(made)
    if made.dtype == np.uint8 or uint8 and made.dtype.kind in "iu":
        made = made.astype(np.float32) / 255
    elif made.dtype.kind not in "fiub":
        raise PluginError(f"render() returned an array of {made.dtype}. It must be numbers from 0 to 1.")
    height, width = source.shape[:2]
    if made.ndim == 2:
        made = made[..., None]
    if made.ndim != 3 or made.shape[2] not in (1, 3, 4):
        raise PluginError(f"render() returned an array with the shape {made.shape}. It must be ({height}, {width}, 4).")
    try:
        made = np.broadcast_to(made, (height, width, made.shape[2]))
    except ValueError:
        raise PluginError(f"render() returned an array with the shape {made.shape}. It must be ({height}, {width}, 4).") from None
    if made.shape[2] == 4:
        return made
    return np.concatenate([np.broadcast_to(made, (height, width, 3)), source[..., 3:]], -1)


def clamp(x, low=0.0, high=1.0):
    return np.clip(x, low, high)


def mix(a, b, t):
    a, b, t = np.asarray(a, np.float32), np.asarray(b, np.float32), np.asarray(t, np.float32)
    if t.ndim == 2 and max(a.ndim, b.ndim) != 2:
        t = t[..., None]
    return a + (b - a) * t


def step(edge, x):
    return (np.asarray(x) >= edge).astype(np.float32)


def smoothstep(low, high, x):
    t = np.clip((np.asarray(x, np.float32) - low) / np.where(np.asarray(high) == low, 1e-6, np.asarray(high) - low), 0, 1)
    return t * t * (3 - 2 * t)


def rotate(x, y, degrees, middle=(0.0, 0.0)):
    turn = np.radians(degrees)
    dx, dy = x - middle[0], y - middle[1]
    return dx * np.cos(turn) - dy * np.sin(turn) + middle[0], dx * np.sin(turn) + dy * np.cos(turn) + middle[1]


def luma(picture):
    return np.asarray(picture, np.float32)[..., :3] @ _LUMA


def to_hsv(rgb):
    rgb = np.asarray(rgb, np.float32)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    high, low = np.maximum(np.maximum(r, g), b), np.minimum(np.minimum(r, g), b)
    size = high - low
    safe = np.where(size > 0, size, 1)
    hue = np.where(high == r, (g - b) / safe, np.where(high == g, (b - r) / safe + 2, (r - g) / safe + 4)) / 6 % 1
    return np.stack([hue, size / np.where(high > 0, high, 1), high, *(rgb[..., i] for i in range(3, rgb.shape[-1]))], -1)


def from_hsv(hsv):
    hsv = np.asarray(hsv, np.float32)
    hue, saturation, value = hsv[..., 0] % 1 * 6, np.clip(hsv[..., 1], 0, 1), hsv[..., 2]
    parts = [value * (1 - saturation * (1 - np.clip(np.abs((hue + shift) % 6 - 3) - 1, 0, 1))) for shift in (0, 4, 2)]
    return np.stack([*parts, *(hsv[..., i] for i in range(3, hsv.shape[-1]))], -1)


def over(above, below):
    above, below = np.broadcast_arrays(np.asarray(above, np.float32), np.asarray(below, np.float32))
    a, b = above[..., 3:], below[..., 3:]
    alpha = a + b * (1 - a)
    color = (above[..., :3] * a + below[..., :3] * b * (1 - a)) / np.maximum(alpha, 1e-6)
    return np.concatenate([color, alpha], -1)


def blend(below, above, mode="normal", opacity=1.0):
    from core.skin_maker.blend import MODES
    from core.skin_maker.blend import blend as draw
    if mode not in MODES:
        raise PluginError(f"There is no blend mode “{mode}”. There are: {', '.join(MODES)}.")
    height, width = np.asarray(below).shape[:2]
    target = texels(np.broadcast_to(below, (height, width, 4))).copy()
    draw(target, texels(np.broadcast_to(np.asarray(above, np.float32), (height, width, 4))), mode, float(opacity))
    return floats(target)


def _hash(x, y, seed):
    made = _loops.chance(x, y, seed)
    if made is not None:
        return made
    with np.errstate(over="ignore"):
        h = (np.asarray(x).astype(np.int64).astype(np.uint32) * np.uint32(374761393)
             + np.asarray(y).astype(np.int64).astype(np.uint32) * np.uint32(668265263)
             + np.uint32(int(seed) & 0xFFFFFFFF) * np.uint32(2246822519))
        h = (h ^ (h >> np.uint32(13))) * np.uint32(1274126177)
        h = (h ^ (h >> np.uint32(16))) * np.uint32(2654435769)
        h ^= h >> np.uint32(15)
    return h.astype(np.float32) * np.float32(1 / 4294967296)


def random(x, y, seed=0):
    return _hash(np.floor(np.asarray(x) + 0.5), np.floor(np.asarray(y) + 0.5), seed)


def noise(x, y, size=100.0, seed=0, octaves=4, roughness=0.5):
    x, y = np.broadcast_arrays(np.asarray(x, np.float32), np.asarray(y, np.float32))
    total, weight, amount = np.zeros(x.shape, np.float32), 0.0, 1.0
    size = max(1e-3, float(size))
    for i in range(max(1, int(octaves))):
        if _loops.clouds(total, x, y, size, amount, seed + i * 101):
            weight, amount, size = weight + amount, amount * roughness, size / 2
            if amount < 1e-3 or size < 0.25:
                break
            continue
        px, py = x / size, y / size
        x0, y0 = np.floor(px), np.floor(py)
        fx, fy = px - x0, py - y0
        fx, fy = fx * fx * fx * (fx * (fx * 6 - 15) + 10), fy * fy * fy * (fy * (fy * 6 - 15) + 10)
        a, b, c, d = (_hash(x0 + dx, y0 + dy, seed + i * 101) for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)))
        upper = a + (b - a) * fx
        total += (upper + (c + (d - c) * fx - upper) * fy) * amount
        weight += amount
        amount *= roughness
        size /= 2
        if amount < 1e-3 or size < 0.25:
            break
    return total / weight


def _planes(picture):
    picture = np.asarray(picture, np.float32)
    return picture[..., None] if picture.ndim == 2 else picture


def blur(picture, radius):
    from PIL import Image, ImageFilter
    planes = _planes(picture)
    if radius <= 0.05:
        return np.array(picture, np.float32)
    if planes.shape[2] == 4:
        weighted = np.concatenate([planes[..., :3] * planes[..., 3:], planes[..., 3:]], -1)
    else:
        weighted = planes
    if _depth.is_fine():
        weighted = np.clip(weighted, 0, 1)
        made = np.stack([_depth.blurred(weighted[..., i], float(radius)) for i in range(weighted.shape[2])], -1)
    else:
        made = np.stack([np.asarray(Image.fromarray(np.ascontiguousarray(np.clip(weighted[..., i], 0, 1) * 255 + 0.5).astype(np.uint8))
                                    .filter(ImageFilter.GaussianBlur(float(radius))), np.float32) for i in range(weighted.shape[2])], -1) / 255
    if planes.shape[2] == 4:
        made[..., :3] /= np.maximum(made[..., 3:], 1e-6)
        made = np.clip(made, 0, 1)
    return made[..., 0] if np.ndim(picture) == 2 else made


def median(picture, radius=1):
    from PIL import Image, ImageFilter
    planes, size = _planes(picture), 2 * int(min(7, max(1, radius))) + 1
    if _depth.is_fine():
        made = np.stack([np.asarray(Image.fromarray(np.ascontiguousarray(np.clip(planes[..., i], 0, 1), np.float32))
                                    .filter(ImageFilter.MedianFilter(size)), np.float32) for i in range(planes.shape[2])], -1)
    else:
        made = np.stack([np.asarray(Image.fromarray(np.ascontiguousarray(np.clip(planes[..., i], 0, 1) * 255 + 0.5).astype(np.uint8))
                                    .filter(ImageFilter.MedianFilter(size)), np.float32) for i in range(planes.shape[2])], -1) / 255
    return made[..., 0] if np.ndim(picture) == 2 else made


def kernel(picture, weights):
    planes, weights = _planes(picture), np.asarray(weights, np.float32)
    if weights.ndim != 2 or not weights.shape[0] % 2 or not weights.shape[1] % 2:
        raise PluginError("A kernel needs an odd number of rows and columns.")
    down, right = weights.shape[0] // 2, weights.shape[1] // 2
    padded = np.pad(planes, ((down, down), (right, right), (0, 0)), "edge")
    out = np.zeros(planes.shape, np.float32)
    height, width = planes.shape[:2]
    for y in range(weights.shape[0]):
        for x in range(weights.shape[1]):
            if weights[y, x]:
                out += padded[y:y + height, x:x + width] * weights[y, x]
    if planes.shape[2] == 4:
        out[..., 3] = planes[..., 3]
    return out[..., 0] if np.ndim(picture) == 2 else out


class Context:

    def __init__(self, place, settings: Settings, reach: int, prepare=None):
        self._place, self._reach, self._prepare = place, reach, prepare
        self.settings = settings
        self.width, self.height = place.size
        self.scale = place.scale
        self.selection = place.selection
        self.first, self.second = (tuple(v / 255 for v in color) for color in (place.first, place.second))
        self._grid = None

    @property
    def x(self) -> np.ndarray:
        if self._grid is None:
            self._grid = self._place.grid(self._reach)
        return self._grid[0]

    @property
    def y(self) -> np.ndarray:
        self.x
        return self._grid[1]

    @property
    def u(self) -> np.ndarray:
        return (self.x + 0.5) / self.width

    @property
    def v(self) -> np.ndarray:
        return (self.y + 0.5) / self.height

    @property
    def center(self) -> tuple:
        return self._place.middle

    def spot(self, point) -> tuple:
        return self._place.spot(point)

    def sample(self, x, y, edge="clamp", smooth=True) -> np.ndarray:
        if edge not in ("clamp", "wrap", "mirror", "none"):
            raise PluginError("edge must be \"clamp\", \"wrap\", \"mirror\" or \"none\".")
        return floats(self._place.sample(x, y, edge, smooth))

    def overview(self, size: int = 512) -> np.ndarray:
        level = 0
        while max(self._place.size) >> level > max(16, min(4096, size)):
            level += 1
        return self._place.once(("overview", level), lambda: floats(self._place.whole(level)))

    @property
    def prepared(self):
        return None if self._prepare is None else self._place.once("prepared", lambda: self._prepare(self))
