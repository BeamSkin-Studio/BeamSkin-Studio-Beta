from __future__ import annotations

from functools import lru_cache
from typing import Optional

import numpy as np
from PySide6.QtGui import QPainter

from core.skin_maker import depth, fast
from core.skin_maker.fast import wide
from core.skin_maker.tiles import ATOP, OVER, draw, premultiplied, straight

_LUMA = np.array([0.3, 0.59, 0.11], np.float32)
_TINY = 1e-6


def _with_luma(color, luma):
    color = color + (luma - color @ _LUMA)[..., None]
    middle = (color @ _LUMA)[..., None]
    low, high = color.min(-1, keepdims=True), color.max(-1, keepdims=True)
    color = np.where(low < 0, middle + (color - middle) * middle / np.maximum(middle - low, 1e-6), color)
    return np.where(high > 1, middle + (color - middle) * (1 - middle) / np.maximum(high - middle, 1e-6), color)


def _with_saturation(color, saturation):
    low, high = color.min(-1, keepdims=True), color.max(-1, keepdims=True)
    return (color - low) * saturation[..., None] / np.maximum(high - low, 1e-6)


def _burn(b, s):
    return 1 - np.minimum(1, (1 - b) / np.maximum(s, _TINY))


def _dodge(b, s):
    return np.minimum(1, b / np.maximum(1 - s, _TINY))


def _vivid(b, s):
    made = np.where(s <= 0.5, _burn(b, 2 * s), _dodge(b, 2 * s - 1))
    return np.where(s <= 0, 0, np.where(s >= 1, 1, made))


def _by_luma(brighter: bool):
    def pick(b, s):
        over = ((s @ _LUMA) > (b @ _LUMA)) == brighter
        return np.where(over[..., None], s, b)
    return pick


_M = QPainter.CompositionMode
_MENU = {
    "normal": ("Normal", OVER),
    "dissolve": ("Dissolve", "dissolve"),
    1: None,
    "darken": ("Darken", _M.CompositionMode_Darken),
    "multiply": ("Multiply", _M.CompositionMode_Multiply),
    "color_burn": ("Color burn", _M.CompositionMode_ColorBurn),
    "linear_burn": ("Linear burn", lambda b, s: b + s - 1),
    "darker_color": ("Darker color", _by_luma(False)),
    2: None,
    "lighten": ("Lighten", _M.CompositionMode_Lighten),
    "screen": ("Screen", _M.CompositionMode_Screen),
    "color_dodge": ("Color dodge", _M.CompositionMode_ColorDodge),
    "add": ("Linear dodge (add)", _M.CompositionMode_Plus),
    "lighter_color": ("Lighter color", _by_luma(True)),
    3: None,
    "overlay": ("Overlay", _M.CompositionMode_Overlay),
    "soft_light": ("Soft light", _M.CompositionMode_SoftLight),
    "hard_light": ("Hard light", _M.CompositionMode_HardLight),
    "vivid_light": ("Vivid light", _vivid),
    "linear_light": ("Linear light", lambda b, s: b + 2 * s - 1),
    "pin_light": ("Pin light", lambda b, s: np.where(s <= 0.5, np.minimum(b, 2 * s), np.maximum(b, 2 * s - 1))),
    "hard_mix": ("Hard mix", lambda b, s: (b + s > np.where(b > 0.5, 0.9999, 1.0001)).astype(np.float32)),
    4: None,
    "difference": ("Difference", _M.CompositionMode_Difference),
    "exclusion": ("Exclusion", _M.CompositionMode_Exclusion),
    "subtract": ("Subtract", lambda b, s: b - s),
    "divide": ("Divide", lambda b, s: b / np.maximum(s, _TINY)),
    "grain_extract": ("Grain extract", lambda b, s: b - s + 128 / 255),
    "grain_merge": ("Grain merge", lambda b, s: b + s - 128 / 255),
    5: None,
    "hue": ("Hue", lambda b, s: _with_luma(_with_saturation(s, np.ptp(b, axis=-1)), b @ _LUMA)),
    "saturation": ("Saturation", lambda b, s: _with_luma(_with_saturation(b, np.ptp(s, axis=-1)), b @ _LUMA)),
    "color": ("Color", lambda b, s: _with_luma(s, b @ _LUMA)),
    "luminosity": ("Luminosity", lambda b, s: _with_luma(b, s @ _LUMA)),
    6: None,
    "reflect": ("Reflect", lambda b, s: np.minimum(1, b * b / np.maximum(1 - s, _TINY))),
    "glow": ("Glow", lambda b, s: np.minimum(1, s * s / np.maximum(1 - b, _TINY))),
    "negation": ("Negation", lambda b, s: 1 - np.abs(1 - b - s)),
    "xor": ("Xor", lambda b, s: (np.round(b * 255).astype(np.uint8) ^ np.round(s * 255).astype(np.uint8)) / np.float32(255)),
}
MODES = {name: entry for name, entry in _MENU.items() if entry is not None}
LINES = tuple(before for before, line in zip(list(_MENU), list(_MENU)[1:]) if _MENU[line] is None)


def _dissolved(target: np.ndarray, source: np.ndarray, opacity: float, spot: tuple) -> None:
    from core.skin_maker.plugin_api import _hash
    y, x = np.indices(source.shape[:2])
    there = _hash(x + spot[0], y + spot[1], 5) * 255 < depth.worked(source[..., 3]) * opacity
    color = straight(source)
    color[..., 3] = np.where(there, 255, 0)
    draw(target, premultiplied(color), OVER)


_FILLED = {"color_burn": (1.0, _burn), "linear_burn": (1.0, lambda b, s: b + s - 1), "color_dodge": (0.0, _dodge),
           "add": (0.0, lambda b, s: b + s), "vivid_light": (0.5, _vivid), "linear_light": (0.5, lambda b, s: b + 2 * s - 1),
           "difference": (0.0, lambda b, s: np.abs(b - s)), "hard_mix": (None, None)}


def _with_fill(mode: str, fill: float):
    neutral, mix = _FILLED[mode]

    def mixed(b, s):
        if neutral is None:
            made = b + fill / (1 - fill) * (b + s - 1)
        else:
            made = mix(b, neutral + fill * (s - neutral))
        return b + (np.clip(made, 0, 1) - b) / fill
    return mixed


_WHOLE = {
    "linear_burn": lambda b, s: np.maximum(b, ~s) - ~s,
    "subtract": lambda b, s: np.maximum(b, s) - s,
    "linear_light": lambda b, s: _whole(b.astype(np.int16) + 2 * s.astype(np.int16) - 255),
    "pin_light": lambda b, s: np.maximum(np.minimum(b, np.minimum(s, 127) * 2 + (s > 127)), (np.maximum(s, 128) - 128) * 2 + (s > 127)),
    "grain_extract": lambda b, s: _whole(b.astype(np.int16) - s + 128),
    "grain_merge": lambda b, s: _whole(b.astype(np.int16) + s - 128),
    "negation": lambda b, s: 255 - np.abs(255 - b.astype(np.int16) - s).astype(np.uint8),
    "xor": lambda b, s: b ^ s,
}


def _whole(values: np.ndarray) -> np.ndarray:
    return np.minimum(np.maximum(values, 0), 255).astype(np.uint8)


@lru_cache(32)
def _table(mode: str, fill: float) -> np.ndarray:
    b, s = np.meshgrid(*[np.arange(256, dtype=np.float32) / 255] * 2, indexing="ij")
    if fill < 1:
        neutral, mix = _FILLED[mode]
        made = b + fill / (1 - fill) * (b + s - 1) if neutral is None else mix(b, neutral + fill * (s - neutral))
    else:
        made = MODES[mode][1](b, s)
    return (np.clip(made, 0, 1) * 255 + 0.5).astype(np.uint8).ravel()


_QT_NUMBERS = {name: i for i, name in enumerate(("normal", "darken", "multiply", "color_burn", "lighten", "screen", "color_dodge", "add", "overlay",
                                                 "soft_light", "hard_light", "difference", "exclusion"))}
_OWN_NUMBERS = {name: 33 + i for i, name in enumerate(("hue", "saturation", "color", "luminosity", "darker_color", "lighter_color"))}


@lru_cache(64)
def fast_mode(mode: str, fill: float = 1.0) -> Optional[tuple]:
    if mode not in MODES:
        mode = "normal"
    if mode == "dissolve" or 0 < fill < 1 and mode in _FILLED:
        return None
    number = _QT_NUMBERS.get(mode) or _OWN_NUMBERS.get(mode)
    if number is not None or mode == "normal":
        return number or 0, None
    pairs = np.arange(1 << 16).reshape(256, 256)
    below, above = (np.repeat(v.astype(np.uint8)[..., None], 4, -1) for v in (pairs >> 8, pairs & 255))
    return 32, np.ascontiguousarray(_mixed(mode, below, above, 1.0)[..., 0]).ravel()


def _planes(texels: np.ndarray) -> list:
    return [texels[..., i].astype(np.float32) for i in range(3)]


def _luma(p: list) -> np.ndarray:
    return p[0] * 0.3 + p[1] * 0.59 + p[2] * 0.11


def _spread(p: list) -> tuple:
    return np.minimum(np.minimum(p[0], p[1]), p[2]), np.maximum(np.maximum(p[0], p[1]), p[2])


def _saturated(p: list, like: list) -> list:
    (low, high), (least, most) = _spread(p), _spread(like)
    by = (most - least) / np.maximum(high - low, 1e-4)
    return [(v - low) * by for v in p]


def _lit(p: list, luma: np.ndarray) -> list:
    more = luma - _luma(p)
    low, high = _spread(p)
    by = np.minimum(luma / np.maximum(luma - low - more, 1e-4), (255 - luma) / np.maximum(high + more - luma, 1e-4))
    by = np.minimum(by, 1, out=by)
    more -= luma
    return [(v + more) * by + luma for v in p]


_TOGETHER = {
    "hue": lambda b, s: _lit(_saturated(s, b), _luma(b)),
    "saturation": lambda b, s: _lit(_saturated(b, s), _luma(b)),
    "color": lambda b, s: _lit(s, _luma(b)),
    "luminosity": lambda b, s: _lit(b, _luma(s)),
}
_WEIGHTS = np.array([30, 59, 11, 0], np.uint16)


def _mixed(mode: str, b: np.ndarray, s: np.ndarray, fill: float) -> np.ndarray:
    if fill >= 1:
        if mode in _WHOLE:
            return _WHOLE[mode](b, s)
        if mode in _TOGETHER:
            made = np.empty_like(b)
            for i, plane in enumerate(_TOGETHER[mode](_planes(b), _planes(s))):
                plane += 0.5
                made[..., i] = np.minimum(np.maximum(plane, 0, out=plane), 255, out=plane)
            return made
        if mode in ("darker_color", "lighter_color"):
            over = ((s @ _WEIGHTS) > (b @ _WEIGHTS)) == (mode == "lighter_color")
            return np.where(over, s.view(np.uint32)[..., 0], b.view(np.uint32)[..., 0]).view(np.uint8).reshape(b.shape)
    pairs = np.empty((*b.shape, 2), np.uint8)
    pairs[..., 0], pairs[..., 1] = s, b
    return _table(mode, fill)[pairs.view("<u2")[..., 0]]


def _by_numbers(target: np.ndarray, source: np.ndarray, mode: str, opacity: float, fill: float = 1.0) -> None:
    there = target[..., 3]
    everywhere = there.min() == 255
    if fill < 1 and not everywhere:
        _by_parts(target, source, _with_fill(mode, fill), opacity * fill, False)
        return
    under, over = straight(target), straight(source)
    made = _mixed(mode, under, over, fill)
    if not everywhere:
        there = there[..., None].astype(np.uint16)
        made = ((made * there + over * (255 - there) + 127) // 255).astype(np.uint8)
    made[..., 3] = over[..., 3]
    draw(target, premultiplied(made), OVER, opacity)


_WIDE_NUMBERS = {**_QT_NUMBERS, **_OWN_NUMBERS,
                 **{name: 64 + i for i, name in enumerate(("linear_burn", "vivid_light", "linear_light", "pin_light", "hard_mix", "subtract", "divide",
                                                           "grain_extract", "grain_merge", "reflect", "glow", "negation", "xor"))}}


def wide_mode(mode: str, fill: float = 1.0) -> Optional[tuple]:
    if mode not in MODES:
        mode = "normal"
    if mode == "dissolve" or 0 < fill < 1 and mode in _FILLED:
        return None
    return _WIDE_NUMBERS[mode], None


def _soft(d, s, da, sa):
    twice, of = 2 * s, d / np.maximum(da, 1e-9)
    more = np.where(4 * d <= da, ((16 * of - 12) * of + 3) * of, np.sqrt(of) - of)
    return np.where(twice < sa, d * (sa + (twice - sa) * (1 - of)), d * sa + da * (twice - sa) * more)


def _burnt(d, s, da, sa):
    both, whole = s * da + d * sa, sa * da
    made = np.where(s <= 0, d * sa, sa * (both - whole) / np.maximum(s, 1e-9))
    return np.where(both < whole - 1e-7, 0, made)


def _dodged(d, s, da, sa):
    both, whole = s * da + d * sa, sa * da
    made = np.where(sa <= s, 0, d * sa / np.maximum(1 - s / np.maximum(sa, 1e-9), 1e-9))
    return np.where(whole + 1e-7 < both, whole, made)


def _hard(d, s, da, sa, dark):
    return np.where(dark, 2 * s * d, sa * da - 2 * (da - d) * (sa - s))


_COVERED = {
    "darken": lambda d, s, da, sa: np.minimum(s * da, d * sa),
    "lighten": lambda d, s, da, sa: np.maximum(s * da, d * sa),
    "multiply": lambda d, s, da, sa: s * d,
    "screen": lambda d, s, da, sa: s * da + d * sa - s * d,
    "overlay": lambda d, s, da, sa: _hard(d, s, da, sa, 2 * d < da),
    "hard_light": lambda d, s, da, sa: _hard(d, s, da, sa, 2 * s < sa),
    "difference": lambda d, s, da, sa: s * da + d * sa - 2 * np.minimum(s * da, d * sa),
    "exclusion": lambda d, s, da, sa: s * da + d * sa - 2 * s * d,
    "soft_light": _soft, "color_burn": _burnt, "color_dodge": _dodged,
}


def _in_full(mode: str, b: np.ndarray, s: np.ndarray) -> np.ndarray:
    if mode in _TOGETHER:
        planes = _TOGETHER[mode](*([v[..., i] * 255 for i in range(3)] for v in (b, s)))
        return np.stack(planes, -1) / 255
    if mode == "xor":
        return (np.rint(b * 65535).astype(np.uint16) ^ np.rint(s * 65535).astype(np.uint16)) / np.float32(65535)
    return MODES[mode][1](b, s)


def _by_hand(target: np.ndarray, source: np.ndarray, mode: str, opacity: float, keep: bool) -> None:
    d, s = target / np.float32(65535), source / np.float32(65535)
    before = d[..., 3:].copy()
    if keep:
        d /= np.maximum(before, 1e-6)
        d[..., 3] = 1
    da, sa = d[..., 3:], s[..., 3:]
    if mode == "add":
        out = np.minimum(d + s, 1)
    else:
        if mode in _COVERED:
            both = _COVERED[mode](d, s, da, sa)
        else:
            colors = [np.minimum((v / np.maximum(a, 1e-6))[..., 2::-1], 1) for v, a in ((d, da), (s, sa))]
            both = np.zeros_like(d)
            both[..., :3] = (sa * da * np.clip(_in_full(mode, *colors), 0, 1))[..., ::-1]
        alpha = sa + da - sa * da
        out = np.minimum(both + s * (1 - da) + d * (1 - sa), alpha)
        out[..., 3:] = alpha
    out = d + (out - d) * np.float32(opacity)
    if keep:
        out *= before
        out[..., 3:] = before
    there = source.any(-1)
    target[there] = (np.clip(out[there], 0, 1) * np.float32(65535) + np.float32(0.5)).astype(np.uint16)


def _by_parts(target: np.ndarray, source: np.ndarray, mix, opacity: float, bounded: bool = True) -> None:
    under, over = straight(target).astype(np.float32) / 255, straight(source).astype(np.float32) / 255
    cb, cs = under[..., :3], over[..., :3]
    ab, as_ = under[..., 3:], over[..., 3:] * opacity
    mixed = mix(cb, cs)
    if bounded:
        mixed = np.clip(mixed, 0, 1)
    alpha = as_ + ab * (1 - as_)
    color = as_ * (1 - ab) * cs + as_ * ab * mixed + (1 - as_) * ab * cb
    out = np.concatenate([color / np.maximum(alpha, 1e-6), alpha], -1)
    if target.dtype != np.uint8:
        target[...] = premultiplied((out * 255).astype(np.float32))
        return
    target[...] = premultiplied((out * 255 + 0.5).clip(0, 255).astype(np.uint8))


def blend(target: np.ndarray, source: np.ndarray, mode: str = "normal", opacity: float = 1.0,
          keep_alpha: bool = False, spot: tuple = (0, 0), fill: float = 1.0) -> None:
    qt_mode = MODES.get(mode, MODES["normal"])[1]
    special = 0 < fill < 1 and mode in _FILLED
    source = depth.like(source, target)
    if target.dtype != np.uint8 and qt_mode is not OVER and (number := wide_mode(mode, fill)):
        if fast.ON:
            wide.blend(target, source, number[0], opacity * fill, keep_alpha)
        else:
            _by_hand(target, source, mode, opacity * fill, keep_alpha)
        return
    if qt_mode is OVER and keep_alpha:
        draw(target, source, ATOP, opacity * fill)
        return
    if keep_alpha:
        before = target[..., 3].copy()
        solid = straight(target)
        solid[..., 3] = 255
        target[...] = premultiplied(solid)
    if special and target.dtype != np.uint8:
        _by_parts(target, source, _with_fill(mode, fill), opacity * fill, False)
    elif special:
        _by_numbers(target, source, mode, opacity, fill)
    elif qt_mode == "dissolve":
        _dissolved(target, source, opacity * fill, spot)
    elif callable(qt_mode):
        _by_numbers(target, source, mode, opacity * fill)
    else:
        draw(target, source, qt_mode, opacity * fill)
    if keep_alpha:
        color = straight(target)
        color[..., 3] = depth.worked(before)
        target[...] = premultiplied(color)
