from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Callable

import numpy as np


class Given(str):
    pass


@dataclass(frozen=True)
class Param:
    key: str
    label: str
    default: object
    low: float = 0
    high: float = 100
    kind: str = "int"
    choices: tuple = ()
    texels: bool = False
    unit: str = ""
    curved: bool = False
    when: object = ()
    help: str = ""

    def useful(self, values: dict) -> bool:
        if callable(self.when):
            return bool(self.when(values))
        asked = self.when if self.when and isinstance(self.when[0], tuple) else (self.when,) if self.when else ()
        return all(values[key] in wanted for key, wanted in asked)


@dataclass(frozen=True)
class Filter:
    id: str
    label: str
    apply: Callable
    params: tuple = ()
    group: str = "adjust"
    table: bool = False
    premultiplied: bool = False
    reach: Callable = field(default=lambda values: 0)
    placed: bool = False
    draws: bool = True
    fine: bool = False
    menu: str = ""
    owner: object = None

    def defaults(self) -> dict:
        return {p.key: p.default for p in self.params}

    def scaled(self, values: dict, level: int) -> dict:
        if not level:
            return values
        return {**values, **{p.key: values[p.key] / (1 << level) for p in self.params if p.texels}}


class Once:

    def __init__(self):
        self._lock, self._made = threading.Lock(), {}

    def __call__(self, key, make: Callable):
        with self._lock:
            entry = self._made.setdefault(key, [threading.Lock(), False, None])
        with entry[0]:
            if not entry[1]:
                entry[2], entry[1] = make(), True
        return entry[2]


_AT_ONCE = 1 << 22


class Place:

    def __init__(self, read: Callable, left: int, top: int, side: int, level: int, size: tuple, selection: tuple,
                 colors: tuple, once: Once, mask: Callable = lambda level: None):
        self._read = read
        self.left, self.top, self.side, self.level = left, top, side, level
        self.size, self.selection = size, selection
        self.first, self.second = colors
        self.once = once
        self._mask = mask

    @property
    def scale(self) -> float:
        return 1 / (1 << self.level)

    @property
    def middle(self) -> tuple:
        return self.spot((0, 0))

    def spot(self, point: tuple) -> tuple:
        left, top, right, bottom = self.selection
        return left + (point[0] + 1) / 2 * (right - left) - 0.5, top + (point[1] + 1) / 2 * (bottom - top) - 0.5

    def texels(self, reach: int = 0) -> np.ndarray:
        side = self.side + 2 * reach
        return self._read(self.left - reach, self.top - reach, side, side, self.level)

    def grid(self, reach: int = 0) -> tuple:
        size = 1 << self.level
        x, y = (((np.arange(at - reach, at + self.side + reach, dtype=np.float32) + 0.5) * size - 0.5) for at in (self.left, self.top))
        return np.meshgrid(x, y)

    def whole(self, level: int) -> np.ndarray:
        width, height = (max(1, v >> level) for v in self.size)
        return self.once(("whole", level), lambda: self._read(0, 0, width, height, level))

    def chosen(self) -> np.ndarray:
        def make():
            level = 0
            while (self.size[0] >> level) * (self.size[1] >> level) > 1 << 22:
                level += 1
            texels, mask = self.whole(level), self._mask(level)
            seen = texels[..., 3] > 0
            if mask is not None:
                seen &= mask[:seen.shape[0], :seen.shape[1]] > 127
            found = texels[seen].astype(np.float32)
            found[:, :3] = found[:, 2::-1] * 255 / found[:, 3:]
            return np.clip(found + 0.5, 0, 255).astype(np.uint8)
        return self.once("chosen", make)

    def sample(self, x: np.ndarray, y: np.ndarray, edge: str = "clamp", smooth: bool = True, area: float = 1) -> np.ndarray:
        x, y = np.broadcast_arrays(np.asarray(x, np.float32), np.asarray(y, np.float32))
        height, width = x.shape
        out = np.empty((height, width, 4), np.uint8)
        step = 64 if height * width > 64 * 64 and self._far(x, y) else max(height, width)
        for top in range(0, height, step):
            for left in range(0, width, step):
                part = np.s_[top:top + step, left:left + step]
                out[part] = self._sampled(x[part], y[part], edge, smooth, area)
        return out

    def _far(self, x, y) -> bool:
        return (float(np.ptp(x)) + 1) * (float(np.ptp(y)) + 1) > (2 * self.side << self.level) ** 2

    def _sampled(self, x, y, edge, smooth, area) -> np.ndarray:
        level = self.level
        while area >= 2 << level and max(self.size) >> level > 1:
            level += 1
        if smooth and min(x.shape) > 1:
            gap = max(float(np.median(np.abs(d))) for v in (x, y) for d in (v[::8, 1::8] - v[::8, :-1:8], v[1::8, ::8] - v[:-1:8, ::8]))
            while gap >= 2 << level and max(self.size) >> level > 1:
                level += 1
        width, height = self.size
        inside = None
        if edge == "none":
            inside = (x > -0.5) & (x < width - 0.5) & (y > -0.5) & (y < height - 0.5)
        elif edge in ("wrap", "mirror"):
            x, y = (_folded(v, size, edge) for v, size in ((x, width), (y, height)))
        x, y = np.clip(np.nan_to_num(x), -1, width), np.clip(np.nan_to_num(y), -1, height)
        while (float(np.ptp(x)) / (1 << level) + 3) * (float(np.ptp(y)) / (1 << level) + 3) > _AT_ONCE:
            level += 1
        size = 1 << level
        x, y = (x + 0.5) / size - 0.5, (y + 0.5) / size - 0.5
        if not smooth:
            x, y = np.round(x), np.round(y)
        x0, y0 = np.floor(x), np.floor(y)
        left, top = int(x0.min()), int(y0.min())
        texels = self._read(left, top, int(x0.max()) - left + 2, int(y0.max()) - top + 2, level)
        flat = np.ascontiguousarray(texels).view(np.uint32)[..., 0].ravel()
        at = ((y0 - top) * texels.shape[1] + (x0 - left)).astype(np.intp)
        if smooth:
            to_x, to_y = (((v - v0) * 256 + 0.5).astype(np.uint32) for v, v0 in ((x, x0), (y, y0)))
            a, b, c, d = (flat[at + i] for i in (0, 1, texels.shape[1], texels.shape[1] + 1))
            made = _way(_way(a, b, to_x), _way(c, d, to_x), to_y).view(np.uint8).reshape(*at.shape, 4)
        else:
            made = flat[at].view(np.uint8).reshape(*at.shape, 4).copy()
        if inside is not None:
            made[~inside] = 0
        return made


_ODD, _EVEN, _HALF = np.uint32(0x00FF00FF), np.uint32(0xFF00FF00), np.uint32(0x00800080)


def _way(a: np.ndarray, b: np.ndarray, t: np.ndarray) -> np.ndarray:
    rest = np.uint32(256) - t
    low = ((((a & _ODD) * rest + (b & _ODD) * t + _HALF) >> np.uint32(8)) & _ODD)
    return low | (((a >> np.uint32(8)) & _ODD) * rest + ((b >> np.uint32(8)) & _ODD) * t + _HALF) & _EVEN


def _folded(v: np.ndarray, size: int, edge: str) -> np.ndarray:
    v = v + 0.5
    if edge == "wrap":
        return v % size - 0.5
    return size - np.abs(v % (2 * size) - size) - 0.5


def _same_for_all(row) -> np.ndarray:
    return np.repeat(np.clip(np.asarray(row, np.float64) + 0.5, 0, 255).astype(np.uint8)[None], 3, 0)


_X = np.arange(256, dtype=np.float64)


def _spline(x, y, at: np.ndarray) -> np.ndarray:
    x, y = np.asarray(x, np.float64), np.asarray(y, np.float64)
    at, h = np.clip(at, x[0], x[-1]), np.diff(x)
    rows, right = np.eye(len(x)), np.zeros(len(x))
    for i in range(1, len(x) - 1):
        rows[i, i - 1:i + 2] = h[i - 1], 2 * (h[i - 1] + h[i]), h[i]
        right[i] = 6 * ((y[i + 1] - y[i]) / h[i] - (y[i] - y[i - 1]) / h[i - 1])
    bend = np.linalg.solve(rows, right)
    i = np.clip(np.searchsorted(x, at, "right") - 1, 0, len(x) - 2)
    t = at - x[i]
    return (y[i] + t * ((y[i + 1] - y[i]) / h[i] - h[i] * (2 * bend[i] + bend[i + 1]) / 6) + t * t * bend[i] / 2
            + t ** 3 * (bend[i + 1] - bend[i]) / (6 * h[i]))


_BENT = ((0.5198, -0.119), (-0.7139, 1.6994), (7.8038, -10.0391), (-14.4155, 20.9776), (10.1046, -15.0718))


def _brightness_contrast(v):
    if v["legacy"]:
        shift, contrast = min(100, max(-100, v["brightness"])), v["contrast"]
        if contrast > 0:
            return _same_for_all((_X + shift - 127) * (100 / max(1e-3, 100 - contrast)) + 127)
        return _same_for_all((_X - 127) * (1 + contrast / 100) + 127 + shift)
    much = v["brightness"] / 150
    at = np.linspace(0, 1, 1025)
    off = much * at * (1 - at) * sum((a + b * abs(much)) * at ** i for i, (a, b) in enumerate(_BENT))
    bright = np.interp(_X / 255, np.maximum.accumulate(at - off), np.maximum.accumulate(at + off))
    move = v["contrast"] / 4
    return _same_for_all(_spline((0, 63, 191, 255), (0, 63 - move, 191 + move, 255), bright * 255))


_CHANNELS = (("rgb", "All channels"), ("r", "Red"), ("g", "Green"), ("b", "Blue"))


def _levels_row(v, before: str) -> np.ndarray:
    low, high = v[before + "black"], max(v[before + "white"], v[before + "black"] + 1)
    row = np.clip((_X - low) / (high - low), 0, 1) ** (1 / max(0.01, v[before + "gamma"]))
    return _same_for_all(row * (v[before + "out_white"] - v[before + "out_black"]) + v[before + "out_black"])[0]


def _levels(v):
    whole = _levels_row(v, "")
    return np.stack([whole[_levels_row(v, f"{name}_")] for name in "rgb"])


def curve_row(points) -> np.ndarray:
    points = sorted({float(x): float(y) for x, y in points}.items())
    if len(points) < 2:
        return _X.copy()
    return np.clip(_spline(*zip(*points), _X), 0, 255)


def _curves(v):
    whole = _same_for_all(curve_row(v["curve"]["rgb"]))[0]
    return np.stack([whole[_same_for_all(curve_row(v["curve"].get(name) or STRAIGHT_LINE))[0]] for name in "rgb"])


_HUES = (("reds", "Reds"), ("yellows", "Yellows"), ("greens", "Greens"), ("cyans", "Cyans"), ("blues", "Blues"), ("magentas", "Magentas"))


def _saturated(saturation, amount):
    return np.minimum(np.where(amount > 0, saturation / np.maximum(1.01 - amount, 0.01), saturation * (1 + amount)), 1)


def _hue_saturation(texels, v):
    rgb = texels[..., :3].astype(np.float32) / 255
    own = [(v.get(f"{name}_at") or tuple((i * 60 + d) % 360 for d in (-45, -15, 15, 45)), *(v[f"{name}_{key}"] for key in "hsl"))
           for i, (name, _label) in enumerate(_HUES)] if not v["colorize"] else []
    own = [entry for entry in own if any(entry[1:])]
    if not v["colorize"]:
        rgb = _lifted(rgb, v["lightness"] / 100)
    high, low = rgb.max(-1), rgb.min(-1)
    size = high - low
    if v["colorize"]:
        light = (high + low) / 2
        light = _lifted(light, v["lightness"] / 100)
        hue = np.full(light.shape, v["hue"] % 360 / 60, np.float32)
        saturation = np.full(light.shape, v["tint"] / 100, np.float32)
    else:
        safe = np.where(size > 0, size, 1)
        r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
        hue = np.where(high == r, (g - b) / safe, np.where(high == g, (b - r) / safe + 2, (r - g) / safe + 4))
        turn, more = np.float32(v["hue"] / 60), np.zeros_like(hue)
        lift = np.zeros_like(hue)
        for (begin, *rest), own_hue, own_saturation, own_light in own:
            full, last, end = ((d - begin) % 360 for d in rest)
            part = np.interp((hue * 60 - begin) % 360, (0, full, last, end, 360), (0, 1, 1, 0, 0)).astype(np.float32)
            turn, more, lift = turn + part * own_hue / 60, more + part * own_saturation / 100, lift + part * own_light / 100
        if own:
            high, low = high - np.clip(-lift, 0, 1) * size, low + np.clip(lift, 0, 1) * size
            size = high - low
        light = (high + low) / 2
        hue = (hue + turn) % 6
        saturation = size / np.maximum(1 - np.abs(2 * light - 1), 1e-6)
        saturation = _saturated(saturation, np.float32(v["saturation"] / 100))
        if own:
            saturation = _saturated(saturation, np.clip(more, -1, 1))
    chroma = (1 - np.abs(2 * light - 1)) * saturation
    base = light - chroma / 2
    out = texels.copy()
    for i, shift in enumerate((0, 4, 2)):
        out[..., i] = np.clip((base + chroma * np.clip(np.abs((hue + shift) % 6 - 3) - 1, 0, 1)) * 255 + 0.5, 0, 255)
    return out


def _lifted(values, amount: float):
    return values * (1 - amount) + amount if amount > 0 else values * (1 + amount)


def _grey(texels, _v):
    out = texels.copy()
    luma = (texels[..., :3].astype(np.uint32) @ np.array([77, 150, 29], np.uint32) + 128) >> 8
    out[..., :3] = luma[..., None]
    return out


def _posterize(v):
    steps = max(2, int(v["steps"]))
    return _same_for_all(np.floor(_X * steps / 256) / (steps - 1) * 255)


def _blurred(texels, radius):
    from PIL import Image, ImageFilter
    return np.asarray(Image.fromarray(texels, "RGBA").filter(ImageFilter.GaussianBlur(radius)))


def _blur(texels, v):
    return _blurred(texels, v["radius"]) if v["radius"] > 0.05 else texels


def _sharpen(texels, v):
    if v["radius"] <= 0.05:
        return texels
    wide = texels.astype(np.int16)
    difference = wide - _blurred(texels, v["radius"])
    difference[np.abs(difference) < v["threshold"]] = 0
    out = wide + (difference * (v["amount"] / 100)).astype(np.int16)
    out[..., 3] = texels[..., 3]
    return np.clip(out, 0, out[..., 3:]).astype(np.uint8)


STRAIGHT_LINE = ((0, 0), (255, 255))


def _of_all(v) -> bool:
    return v["colorize"] or v["range"] == "all"


FILTERS = {f.id: f for f in (
    Filter("brightness_contrast", "Brightness / contrast", _brightness_contrast, (
        Param("brightness", "Brightness", 0, -150, 150), Param("contrast", "Contrast", 0, -100, 100),
        Param("legacy", "Use legacy", False, kind="bool", help="Every color changes by the same amount, so bright and dark parts can lose detail.")),
        table=True),
    Filter("hue_saturation", "Hue / saturation", _hue_saturation, (
        Param("range", "Colors", "all", kind="choice", choices=(("all", "All colors"), *_HUES), when=("colorize", (False,))),
        Param("hue", "Hue", 0, -180, 180, when=_of_all), Param("saturation", "Saturation", 0, -100, 100, when=(("colorize", (False,)), ("range", ("all",)))),
        Param("tint", "Saturation", 25, 0, 100, when=("colorize", (True,))), Param("lightness", "Lightness", 0, -100, 100, when=_of_all),
        *(Param(f"{name}_{key}", label, 0, -most, most, when=(("colorize", (False,)), ("range", (name,))))
          for name, _label in _HUES for key, label, most in (("h", "Hue", 180), ("s", "Saturation", 100), ("l", "Lightness", 100))),
        Param("colorize", "Colorize", False, kind="bool"))),
    Filter("levels", "Levels", _levels, (
        Param("channel", "Channel", "rgb", kind="choice", choices=_CHANNELS),
        *(Param(before + key, label, default, low, high, kind) for before in ("", "r_", "g_", "b_") for key, label, default, low, high, kind in (
            ("black", "Input black", 0, 0, 254, "int"), ("gamma", "Midtones", 1.0, 0.1, 9.99, "float"), ("white", "Input white", 255, 1, 255, "int"),
            ("out_black", "Output black", 0, 0, 255, "int"), ("out_white", "Output white", 255, 0, 255, "int")))), table=True),
    Filter("curves", "Curves", _curves, (Param("curve", "Curve", {"rgb": STRAIGHT_LINE}, kind="curve"),), table=True),
    Filter("invert", "Invert colors", lambda v: _same_for_all(255 - _X), table=True),
    Filter("greyscale", "Black and white", _grey),
    Filter("posterize", "Posterize", _posterize, (Param("steps", "Steps", 6, 2, 64),), table=True),
    Filter("blur", "Gaussian blur", _blur, (Param("radius", "Radius", 8.0, 0, 250, "float", texels=True),),
           "effect", premultiplied=True, reach=lambda v: int(v["radius"] * 3) + 2),
    Filter("sharpen", "Sharpen", _sharpen, (
        Param("amount", "Amount", 100, 0, 500), Param("radius", "Radius", 2.0, 0.1, 100, "float", texels=True),
        Param("threshold", "Threshold", 0, 0, 255)),
        "effect", premultiplied=True, reach=lambda v: int(v["radius"] * 3) + 2),
)}
