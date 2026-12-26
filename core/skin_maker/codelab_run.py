from __future__ import annotations

import time

import numpy as np

from core.skin_maker import plugin_api as api

_LOW, _HIGH = -(1 << 31), (1 << 31) - 1
_ROUNDS, _SECONDS = 200_000, 60


def no(mask):
    return ~mask if isinstance(mask, np.ndarray) else not mask


def both(a, b):
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        return b if a is True else a if b is True else False if a is False or b is False else np.logical_and(a, b)
    return bool(a) and bool(b)


def minus(a, b):
    return both(a, no(b))


def some(mask) -> bool:
    return bool(mask.any()) if isinstance(mask, np.ndarray) else bool(mask)


def within(grid, low, high):
    return both(_plain(grid >= low), _plain(grid < high))


def _plain(mask):
    return True if np.all(mask) else mask if np.any(mask) else False


def pick(condition, a, b):
    if not isinstance(condition, np.ndarray) or condition.ndim == 0:
        return a if condition else b
    if isinstance(a, Record):
        return type(a)(*(pick(condition, getattr(a, n), getattr(b, n)) for n in a.__slots__))
    if isinstance(a, (str, Array)) or isinstance(b, (str, Array)):
        raise api.PluginError("Texts and arrays cannot be different from pixel to pixel.")
    made = np.where(condition, a, b)
    if made.dtype == np.int64 and np.ndim(a) == np.ndim(b) == 0 and _LOW <= min(a, b) and max(a, b) <= _HIGH:
        made = made.astype(np.int32)
    return made


def put(mask, old, new):
    return pick(mask, new, old)


class Rounds:

    def __init__(self):
        self.count, self.start = 0, time.monotonic()

    def next(self) -> None:
        self.count += 1
        if self.count > _ROUNDS or not self.count % 64 and time.monotonic() - self.start > _SECONDS:
            raise api.PluginError("A loop of this plugin does not come to an end.")


def whole(x):
    if isinstance(x, np.ndarray):
        return x.astype(np.int32, copy=False) if x.dtype.kind in "iub" else np.clip(np.nan_to_num(np.trunc(x)), _LOW, _HIGH).astype(np.int32)
    x = float(x) if not isinstance(x, int) else x
    return 0 if x != x else int(min(_HIGH, max(_LOW, x)))


def wrap(x, bits: int = 32, signed: bool = True):
    x = _int64(x) if isinstance(x, np.ndarray) else int(x)
    x = x & ((1 << bits) - 1)
    if signed:
        x = x - ((x >> (bits - 1)) << bits)
    return x.astype(np.int32) if isinstance(x, np.ndarray) and (bits < 32 or signed and bits == 32) else x


def _int64(x):
    if x.dtype.kind == "f":
        x = np.clip(np.nan_to_num(np.trunc(x)), -(1 << 62), 1 << 62)
    return x.astype(np.int64, copy=False)


def byte(x):
    return whole(x) & 255 if not isinstance(x, np.ndarray) or x.dtype.kind == "f" else (x & 255).astype(np.int32, copy=False)


def long(x):
    return _int64(x) if isinstance(x, np.ndarray) else int(x)


def real(x):
    return x.astype(np.float64, copy=False) if isinstance(x, np.ndarray) else float(x)


def div(a, b):
    if not isinstance(a, np.ndarray) and not isinstance(b, np.ndarray):
        return 0 if b == 0 else abs(int(a)) // abs(int(b)) * (1 if (a < 0) == (b < 0) else -1)
    safe = np.where(np.equal(b, 0), 1, b) if isinstance(b, np.ndarray) else b or 1
    made = np.abs(a) // np.abs(safe)
    made = np.where(np.less(a, 0) == np.less(safe, 0), made, -made)
    made = np.where(np.equal(b, 0), 0, made) if isinstance(b, np.ndarray) else made if b else made * 0
    return made if made.dtype == np.int32 or _long(a) or _long(b) else made.astype(np.int32)


def _long(x) -> bool:
    return isinstance(x, np.ndarray) and x.dtype == np.int64


def mod(a, b):
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        return np.fmod(a, np.where(np.equal(b, 0), 1, b) if np.any(np.equal(b, 0)) and np.result_type(a, b).kind != "f" else b)
    if isinstance(a, int) and isinstance(b, int):
        return a - b * div(a, b) if b else 0
    return float(np.fmod(a, b))


def per(a, b):
    return np.divide(a, b) if isinstance(a, np.ndarray) or isinstance(b, np.ndarray) else float(np.divide(float(a), float(b)))


def power(a, b):
    return np.power(real(a), real(b)) if isinstance(a, np.ndarray) or isinstance(b, np.ndarray) else float(np.float64(a) ** np.float64(b))


def limit(x, low, high):
    return np.minimum(np.maximum(x, low), high) if any(isinstance(v, np.ndarray) for v in (x, low, high)) else min(max(x, low), high)


def lesser(a, b):
    return np.minimum(a, b) if isinstance(a, np.ndarray) or isinstance(b, np.ndarray) else min(a, b)


def greater(a, b):
    return np.maximum(a, b) if isinstance(a, np.ndarray) or isinstance(b, np.ndarray) else max(a, b)


def number(name: str, *of):
    made = getattr(np, name)(*of)
    return made if isinstance(made, np.ndarray) else made.item()


class Record:
    __slots__ = ()

    def __init__(self, *values):
        for name, value in zip(self.__slots__, values):
            setattr(self, name, value)

    def but(self, mask, name: str, value):
        return type(self)(*(put(mask, getattr(self, n), value) if n == name else getattr(self, n) for n in self.__slots__))

    def same(self, other):
        out = True
        for name in self.__slots__:
            out = both(out, np.equal(getattr(self, name), getattr(other, name)))
        return out


class Hsv(Record):
    __slots__ = ("h", "s", "v")

    def color(self):
        h, s, v = mod(self.h, 360) / 60, self.s / 100, self.v / 100
        sector, rest = number("floor", h), h - number("floor", h)
        p, q, t = v * (1 - s), v * (1 - s * rest), v * (1 - s * (1 - rest))

        def one(*by_sector):
            made = by_sector[5]
            for i in range(5):
                made = pick(np.equal(sector, i), by_sector[i], made)
            return whole(made * 255) & 255
        return Color(one(p, p, t, v, v, q), one(t, v, v, q, p, p), one(v, q, p, p, t, v), 255)


class Color(Record):
    __slots__ = ("b", "g", "r", "a")

    @property
    def intensity(self):
        return (7471 * self.b + 38470 * self.g + 19595 * self.r) >> 16

    def channel(self, i):
        out = self.a
        for number_, name in enumerate("bgr"):
            out = pick(np.equal(i, number_), getattr(self, name), out)
        return out

    def but_channel(self, mask, i, value):
        out = self
        for number_, name in enumerate("bgra"):
            out = out.but(both(mask, np.equal(i, number_)), name, value)
        return out

    def hsv(self):
        r, g, b = (real(v) / 255 for v in (self.r, self.g, self.b))
        high, low = greater(greater(r, g), b), lesser(lesser(r, g), b)
        size = high - low
        safe = pick(size > 0, size, 1.0)
        hue = pick(np.equal(r, high), (g - b) / safe, pick(np.equal(g, high), 2 + (b - r) / safe, 4 + (r - g) / safe)) * 60
        hue = pick(hue < 0, hue + 360, hue)
        return Hsv(whole(pick(size > 0, hue, 0.0)), whole(pick(size > 0, size / pick(high > 0, high, 1.0), 0.0) * 100), whole(high * 100))


CLEAR = Color(0, 0, 0, 0)


def color(value) -> Color:
    r, g, b, a = (int(v * 255 + 0.5) for v in value)
    return Color(b, g, r, a)


def clamped(b, g, r, a=255) -> Color:
    return Color(*(limit(whole(v), 0, 255) for v in (b, g, r, a)))


def lerp(a: Color, b: Color, t) -> Color:
    return clamped(*(getattr(a, n) + (getattr(b, n) - getattr(a, n)) * t + 0.5 for n in Color.__slots__))


def gray(c: Color) -> Color:
    return Color(c.intensity, c.intensity, c.intensity, c.a)


def inverted(c: Color) -> Color:
    return Color(255 - c.b, 255 - c.g, 255 - c.r, c.a)


def turned(c: Color, hue, saturation, lightness) -> Color:
    strength = div(abs(lightness) * 255, 100)
    toward = Color(*[255 if lightness > 0 else 0] * 3, strength)
    c = blend("Normal", Color(c.b, c.g, c.r, 255), toward).but(True, "a", c.a)
    gray_, factor = c.intensity, div(saturation * 1024, 100)
    b, g, r = (limit((gray_ * 1024 + (v - gray_) * factor) >> 10, 0, 255) for v in (c.b, c.g, c.r))
    turned_ = Color(b, g, r, c.a).hsv()
    return Hsv(mod(turned_.h + hue + 360, 360), turned_.s, turned_.v).color().but(True, "a", c.a)


_MODES = {
    "Normal": lambda a, b: b,
    "Multiply": lambda a, b: a * b / 255,
    "Additive": lambda a, b: a + b,
    "ColorBurn": lambda a, b: np.where(b == 0, 0, 255 - (255 - a) * 255 / np.maximum(b, 1)),
    "ColorDodge": lambda a, b: np.where(b == 255, 255, a * 255 / np.maximum(255 - b, 1)),
    "Reflect": lambda a, b: np.where(b == 255, 255, a * a / np.maximum(255 - b, 1)),
    "Glow": lambda a, b: np.where(a == 255, 255, b * b / np.maximum(255 - a, 1)),
    "Overlay": lambda a, b: np.where(a < 128, 2 * a * b / 255, 255 - 2 * (255 - a) * (255 - b) / 255),
    "Difference": lambda a, b: np.abs(a - b),
    "Negation": lambda a, b: 255 - np.abs(255 - a - b),
    "Lighten": np.maximum,
    "Darken": np.minimum,
    "Screen": lambda a, b: a + b - a * b / 255,
    "Xor": lambda a, b: (a.astype(np.int32) ^ b.astype(np.int32)).astype(np.float64),
}
MODES = tuple(_MODES)


def blend(mode: str, below: Color, above: Color) -> Color:
    if mode not in _MODES:
        raise api.PluginError(f"There is no blend mode “{mode}”.")
    under, over = np.asarray(below.a, np.float64) / 255, np.asarray(above.a, np.float64) / 255
    alpha = over + under * (1 - over)
    out = []
    for name in "bgr":
        a, b = np.asarray(getattr(below, name), np.float64), np.asarray(getattr(above, name), np.float64)
        mixed = np.clip(_MODES[mode](a, b), 0, 255)
        made = (over * (1 - under) * b + over * under * mixed + (1 - over) * under * a) / np.where(alpha > 0, alpha, 1)
        out.append((made + 0.5).astype(np.int32))
    return Color(*out, (alpha * 255 + 0.5).astype(np.int32))


class Area(Record):
    __slots__ = ("left", "top", "right", "bottom")

    def holds(self, x, y):
        return both(both(x >= self.left, x < self.right), both(y >= self.top, y < self.bottom))


class Source:

    def __init__(self, picture: np.ndarray, ctx):
        self.ctx = ctx
        self.x, self.y = (np.floor(v + 0.5).astype(np.int32) for v in (ctx.x, ctx.y))
        self.here = Color(*(picture[..., i].astype(np.int32) for i in (2, 1, 0, 3)))
        self.width, self.height = ctx.width, ctx.height
        self.selection = Area(*(int(v) for v in ctx.selection))
        self.area = Area(int(self.x.min()), int(self.y.min()), int(self.x.max()) + 1, int(self.y.max()) + 1)

    def at(self, x, y) -> Color:
        return self.here if x is self.x and y is self.y else self._read(x, y, "clamp", False)

    def smooth(self, x, y, edge: str = "none") -> Color:
        return self._read(x, y, edge, True)

    def _read(self, x, y, edge, smooth) -> Color:
        x, y = (np.broadcast_to(np.asarray(v, np.float32), self.x.shape) for v in (x, y))
        found = (self.ctx.sample(x, y, edge, smooth) * 255 + 0.5).astype(np.int32)
        return Color(*(found[..., i] for i in (2, 1, 0, 3)))

    def blurred(self, picture: Color, radius) -> Color:
        made = api.blur(self.finish(picture) / np.float32(255), float(radius) * 0.41 * self.ctx.scale)
        return Color(*((made[..., i] * 255 + 0.5).astype(np.int32) for i in (2, 1, 0, 3)))

    def finish(self, made: Color) -> np.ndarray:
        out = np.empty((*self.x.shape, 4), np.uint8)
        for i, name in enumerate("rgba"):
            out[..., i] = np.asarray(getattr(made, name)) & 255
        return out


class Random:

    def __init__(self, src: Source, seed=0):
        self.src, self.seed, self.calls = src, int(np.max(seed)), 0

    def number(self, single: bool = False):
        self.calls += 1
        seed = (self.seed * 7919 + self.calls * 104729) & 0x7FFFFFFF
        if single:
            return float(api.random(np.float32(self.calls), np.float32(0), seed)) * 0.99999994
        return api.random(self.src.x, self.src.y, seed).astype(np.float64) * 0.99999994

    def between(self, low, high, single: bool = False):
        return low + whole(self.number(single) * greater(high - low, 0))


class Array:

    def __init__(self, sizes: tuple, items: list):
        self.sizes, self.items = sizes, items
        self.length = len(items)

    @classmethod
    def new(cls, sizes: tuple, item):
        count = 1
        for size in sizes:
            if isinstance(size, np.ndarray):
                raise api.PluginError("The size of an array cannot be different from pixel to pixel.")
            count *= max(0, int(size))
        if count > 1 << 20:
            raise api.PluginError("An array of this plugin is too large.")
        return cls(tuple(int(s) for s in sizes), [item] * count)

    def _place(self, at: tuple):
        place = 0
        for i, size in zip(at, self.sizes):
            place = place * size + limit(i, 0, max(0, size - 1))
        return place

    def get(self, *at):
        place = self._place(at)
        if not isinstance(place, np.ndarray):
            return self.items[place] if self.items else 0
        if isinstance(self.items[0], Record):
            kind = type(self.items[0])
            return kind(*(Array((self.length,), [getattr(c, n) for c in self.items]).get(place) for n in kind.__slots__))
        if not any(isinstance(item, np.ndarray) for item in self.items):
            table = np.array(self.items)
            return (table.astype(np.int32) if table.dtype == np.int64 and np.abs(table).max() <= _HIGH else table)[place]
        shape = np.broadcast_shapes(place.shape, *(np.shape(item) for item in self.items))
        table = np.stack([np.broadcast_to(item, shape) for item in self.items])
        return np.take_along_axis(table, np.broadcast_to(place, shape)[None].astype(np.intp), 0)[0]

    def put(self, mask, value, *at) -> None:
        place = self._place(at)
        if not isinstance(place, np.ndarray):
            if self.items:
                self.items[place] = put(mask, self.items[place], value)
            return
        for i in range(int(place.min()), int(place.max()) + 1):
            here = both(mask, place == i)
            if some(here):
                self.items[i] = put(here, self.items[i], value)

    def sort(self) -> None:
        if any(isinstance(item, np.ndarray) for item in self.items):
            self.items = list(np.sort(np.stack(np.broadcast_arrays(*self.items)), 0))
        else:
            self.items.sort()
