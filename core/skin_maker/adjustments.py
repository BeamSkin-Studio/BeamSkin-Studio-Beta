from __future__ import annotations

import numpy as np

from core.skin_maker import depth
from core.skin_maker.filters import FILTERS, Filter, Param, Place, _same_for_all, every, grey_of
from core.skin_maker.tiles import straight

_X = np.arange(256, dtype=np.float64)
_LUMA = np.array([0.299, 0.587, 0.114], np.float32)


def _rgb(texels: np.ndarray) -> np.ndarray:
    return texels[..., :3].astype(np.float32) / 255


def _with(texels: np.ndarray, rgb: np.ndarray) -> np.ndarray:
    out = texels.copy()
    out[..., :3] = np.clip(rgb * 255 + depth.half(out), 0, 255)
    return out


def _relit(rgb: np.ndarray, luma: np.ndarray) -> np.ndarray:
    rgb = rgb + (luma - rgb @ _LUMA)[..., None]
    luma = luma[..., None]
    low, high = rgb.min(-1, keepdims=True), rgb.max(-1, keepdims=True)
    rgb = np.where(low < 0, luma + (rgb - luma) * luma / np.maximum(luma - low, 1e-6), rgb)
    return np.where(high > 1, luma + (rgb - luma) * (1 - luma) / np.maximum(high - luma, 1e-6), rgb)


def to_linear(v):
    return np.where(v <= 0.04045, v / 12.92, ((np.maximum(v, 0) + 0.055) / 1.055) ** 2.4)


def from_linear(v):
    v = np.maximum(v, 0)
    return np.where(v <= 0.0031308, v * 12.92, 1.055 * v ** (1 / 2.4) - 0.055)


def _exposure(v):
    light = np.maximum((every() / 255) ** 2.2 * 2.0 ** v["exposure"] + v["offset"], 0) ** (1 / max(0.01, v["gamma"]))
    return _same_for_all(light ** (1 / 2.2) * 255)


def _solarize(_v):
    return _same_for_all(np.minimum(every(), 255 - every()))


def _vibrance(texels, v):
    rgb = _rgb(texels)
    grey = (rgb @ _LUMA)[..., None]
    size = np.ptp(rgb, axis=-1)[..., None]
    amount = v["vibrance"] / 100
    factor = 1 + amount * (1 - size) * (1.2 if amount > 0 else 1)
    factor = factor * (1 + v["saturation"] / 100)
    return _with(texels, grey + (rgb - grey) * factor)


def _hsl(rgb):
    high, low = rgb.max(-1), rgb.min(-1)
    size, light = high - low, (high + low) / 2
    safe = np.where(size > 0, size, 1)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    hue = np.where(high == r, (g - b) / safe, np.where(high == g, (b - r) / safe + 2, (r - g) / safe + 4)) % 6
    return hue, size / np.maximum(1 - np.abs(2 * light - 1), 1e-6), light


def _of_hsl(hue, saturation, light):
    chroma = (1 - np.abs(2 * light - 1)) * np.minimum(saturation, 1)
    base = light - chroma / 2
    return np.stack([base + chroma * np.clip(np.abs((hue + shift) % 6 - 3) - 1, 0, 1) for shift in (0, 4, 2)], -1)


_TONES = (("shadows", "Shadows"), ("midtones", "Midtones"), ("highlights", "Highlights"))


def _color_balance(texels, v):
    rgb = _rgb(texels)
    light = (rgb.max(-1) + rgb.min(-1)) / 2
    a, b = 0.25, 0.333
    parts = {"shadows": np.clip((light - b) / -a + 0.5, 0, 1),
             "midtones": np.clip((light - b) / a + 0.5, 0, 1) * np.clip((light + b - 1) / -a + 0.5, 0, 1),
             "highlights": np.clip((light + b - 1) / a + 0.5, 0, 1)}
    out = rgb.copy()
    for tone, part in parts.items():
        for i, channel in enumerate("rgb"):
            if v[f"{tone}_{channel}"]:
                out[..., i] += part * (v[f"{tone}_{channel}"] / 100 * 0.7)
    out = np.clip(out, 0, 1)
    if v["keep"]:
        hue, saturation, _light = _hsl(out)
        out = _of_hsl(hue, saturation, light)
    return _with(texels, out)


_SIX = (("reds", "Reds"), ("yellows", "Yellows"), ("greens", "Greens"), ("cyans", "Cyans"), ("blues", "Blues"),
        ("magentas", "Magentas"))


def _black_white(texels, v):
    rgb = _rgb(texels)
    ordered = np.sort(rgb, -1)
    low, middle, high = ordered[..., 0], ordered[..., 1], ordered[..., 2]
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    red, green = (r >= g) & (r >= b), (g >= b) & ~((r >= g) & (r >= b))
    first = np.where(red, v["reds"], np.where(green, v["greens"], v["blues"])) / 100
    second = np.where(red, np.where(g >= b, v["yellows"], v["magentas"]),
                      np.where(green, np.where(r >= b, v["yellows"], v["cyans"]), np.where(g >= r, v["cyans"], v["magentas"]))) / 100
    grey = np.clip(low + (middle - low) * second + (high - middle) * first, 0, 1)
    if not v["tint"]:
        return _with(texels, np.repeat(grey[..., None], 3, -1))
    color = np.array(v["tint_color"], np.float32) / 255
    return _with(texels, _relit(np.broadcast_to(color, (*grey.shape, 3)), grey))


def _photo_filter(texels, v):
    rgb, density = _rgb(texels), v["density"] / 100
    made = rgb * (1 - density + density * np.array(v["color"], np.float32) / 255)
    return _with(texels, _relit(made, rgb @ _LUMA) if v["keep"] else made)


_OUTPUT = (("r", "Red"), ("g", "Green"), ("b", "Blue"))


def _channel_mixer(texels, v):
    rgb = _rgb(texels)
    if v["mono"]:
        grey = rgb @ np.array([v["m_r"], v["m_g"], v["m_b"]], np.float32) / 100 + v["m_c"] / 100
        return _with(texels, np.repeat(grey[..., None], 3, -1))
    table = np.array([[v[f"{out}_{of}"] for of in "rgb"] for out in "rgb"], np.float32) / 100
    return _with(texels, rgb @ table.T + np.array([v[f"{out}_c"] for out in "rgb"], np.float32) / 100)


def _threshold(texels, v):
    out = texels.copy()
    out[..., :3] = np.where(grey_of(texels) >= v["level"] - (0.5 if texels.dtype != np.uint8 else 0), 255, 0)[..., None]
    return out


def _gradient_map(texels, v):
    luma = _rgb(texels) @ _LUMA
    if v["reverse"]:
        luma = 1 - luma
    dark, light = (np.array(v[key], np.float32) / 255 for key in ("dark", "light"))
    luma = luma[..., None]
    if v["three"]:
        middle = np.array(v["middle"], np.float32) / 255
        made = np.where(luma < 0.5, dark + (middle - dark) * luma * 2, middle + (light - middle) * (luma * 2 - 1))
    else:
        made = dark + (light - dark) * luma
    return _with(texels, made)


_NINE = (*_SIX, ("whites", "Whites"), ("neutrals", "Neutrals"), ("blacks", "Blacks"))


def _selective_color(texels, v):
    rgb = _rgb(texels)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    ordered = np.sort(rgb, -1)
    low, middle, high = ordered[..., 0], ordered[..., 1], ordered[..., 2]
    top, bottom = high - middle, middle - low
    parts = {"reds": np.where(r == high, top, 0), "yellows": np.where(b == low, bottom, 0),
             "greens": np.where(g == high, top, 0), "cyans": np.where(r == low, bottom, 0),
             "blues": np.where(b == high, top, 0), "magentas": np.where(g == low, bottom, 0),
             "whites": np.maximum(low - 0.5, 0) * 2, "blacks": np.maximum(0.5 - high, 0) * 2,
             "neutrals": 1 - np.abs(high - 0.5) - np.abs(low - 0.5)}
    out = rgb.copy()
    for name, part in parts.items():
        black = v[f"{name}_k"] / 100
        for i, ink in enumerate("cmy"):
            amount = v[f"{name}_{ink}"] / 100
            if amount or black:
                change = (-1 - amount) * black - amount
                if v["method"] == "relative":
                    change = change * (1 - rgb[..., i])
                out[..., i] += np.clip(change, -rgb[..., i], 1 - rgb[..., i]) * part
    return _with(texels, out)


def _invert_alpha(place, _v):
    out = straight(place.texels())
    out[..., 3] = 255 - out[..., 3]
    return out


def _sepia(texels, v):
    grey = _rgb(texels) @ _LUMA
    made = np.stack([grey ** (1 / 1.2), grey, grey ** (1 / 0.8)], -1)
    rgb, amount = _rgb(texels), v["amount"] / 100
    return _with(texels, rgb + (made - rgb) * amount)


def _temperature(texels, v):
    rgb = _rgb(texels)
    warm, tint = v["temperature"] / 100, v["tint"] / 100
    gains = np.array([1 + 0.35 * warm + 0.12 * tint, 1 - 0.25 * tint, 1 - 0.45 * warm + 0.12 * tint], np.float32)
    made = from_linear(to_linear(rgb) * gains)
    return _with(texels, _relit(made, rgb @ _LUMA))


def _shadows_highlights(texels, v):
    from PIL import Image, ImageFilter
    rgb, alpha = _rgb(texels), texels[..., 3]
    luma = rgb @ _LUMA

    def near(values):
        if texels.dtype != np.uint8:
            return depth.blurred(values, v["radius"] / 2)
        made = Image.fromarray(values.astype(np.uint8)).filter(ImageFilter.GaussianBlur(v["radius"] / 2))
        return np.asarray(made, np.float32)
    around = near(luma * alpha + depth.half(texels)) / np.maximum(near(alpha), 1)
    around = np.clip(np.where(near(alpha) < 1, luma, around), 0, 1)
    dark, bright = np.clip(1 - around * 2, 0, 1), np.clip(around * 2 - 1, 0, 1)
    lift, press = 2 ** (-1.6 * v["shadows"] / 100 * dark ** 0.7), 2 ** (-1.6 * v["highlights"] / 100 * bright ** 0.7)
    made = 1 - (1 - np.clip(luma, 1e-4, 1) ** lift) ** press
    return _with(texels, _relit(rgb * (made / np.maximum(luma, 1e-3))[..., None], made))


def _color_to_alpha(texels, v):
    rgb, color = _rgb(texels), np.array(v["color"], np.float32) / 255
    room = np.where(rgb > color, 1 - color, color)
    away = (np.abs(rgb - color) / np.maximum(room, 1e-6)).max(-1)
    low, high = v["low"] / 100, max(v["high"], v["low"] + 0.01) / 100
    alpha = np.clip((away - low) / (high - low), 0, 1)
    out, half = texels.copy(), depth.half(texels)
    made = (rgb - color) / np.maximum(alpha, 1e-6)[..., None] + color
    out[..., :3] = np.clip(np.where(alpha[..., None] > 0, made, rgb) * 255 + half, 0, 255)
    out[..., 3] = texels[..., 3] * alpha + half
    return out


def _looked_up(place: Place, make) -> np.ndarray:
    def table():
        found = place.chosen()
        if not len(found):
            return None
        made = np.asarray(make(found), np.float64)
        return np.clip(made, 0, 255) if place.fine else np.clip(made + 0.5, 0, 255).astype(np.uint8)
    tables, out = place.once("table", table), straight(place.texels())
    if tables is not None:
        for i in range(3):
            out[..., i] = np.interp(out[..., i], _X, tables[i]) if place.fine else tables[i][out[..., i]]
    return out


def _ends(values: np.ndarray, share: float) -> tuple:
    sums = np.cumsum(np.bincount(values, minlength=256))
    low, high = np.searchsorted(sums, sums[-1] * share, "right"), np.searchsorted(sums, sums[-1] * (1 - share), "left")
    return int(min(low, 254)), int(max(high, min(low, 254) + 1))


_SHARE = 0.001


def _stretched(low, high, gamma=1.0):
    return np.clip((_X - low) / (high - low), 0, 1) ** gamma * 255


def _auto_level(place, _v):
    return _looked_up(place, lambda found: [_stretched(*_ends(found[:, i], _SHARE)) for i in range(3)])


def _auto_contrast(place, _v):
    def make(found):
        ends = [_ends(found[:, i], _SHARE) for i in range(3)]
        return [_stretched(min(e[0] for e in ends), max(e[1] for e in ends))] * 3
    return _looked_up(place, make)


def _auto_color(place, _v):
    def make(found):
        rows = [_stretched(*_ends(found[:, i], _SHARE)) for i in range(3)]
        means = [np.clip(rows[i][found[:, i]].mean() / 255, 0.02, 0.98) for i in range(3)]
        goal = np.mean(means)
        return [(row / 255) ** np.clip(np.log(goal) / np.log(mean), 0.2, 5) * 255 for row, mean in zip(rows, means)]
    return _looked_up(place, make)


def _equalize(place, _v):
    def make(found):
        luma = np.round(found[:, :3] @ _LUMA).astype(np.intp)
        sums = np.cumsum(np.bincount(luma, minlength=256)).astype(np.float64)
        first = sums[np.flatnonzero(sums)[0]]
        return [(sums - first) / max(1, sums[-1] - first) * 255] * 3
    return _looked_up(place, make)


def _sliders(prefix: str, names: tuple, when: tuple, low: int = -100, high: int = 100, unit: str = "", defaults: dict = {}) -> tuple:
    return tuple(Param(f"{prefix}_{key}", label, defaults.get(f"{prefix}_{key}", 0), low, high, unit=unit, when=when) for key, label in names)


_INKS = (("c", "Cyan"), ("m", "Magenta"), ("y", "Yellow"), ("k", "Black"))
_MIX = (("r", "Red"), ("g", "Green"), ("b", "Blue"), ("c", "Constant"))

FILTERS.update({f.id: f for f in (
    Filter("exposure", "Exposure", _exposure, (
        Param("exposure", "Exposure", 0.0, -10, 10, "float"), Param("offset", "Offset", 0.0, -0.5, 0.5, "float"),
        Param("gamma", "Gamma", 1.0, 0.1, 9.99, "float")), table=True),
    Filter("vibrance", "Vibrance", _vibrance, (
        Param("vibrance", "Vibrance", 0, -100, 100), Param("saturation", "Saturation", 0, -100, 100))),
    Filter("color_balance", "Color balance", _color_balance, (
        Param("tone", "Tones", "midtones", kind="choice", choices=_TONES),
        *(p for tone, _label in _TONES for p in _sliders(tone, (
            ("r", "Cyan – red"), ("g", "Magenta – green"), ("b", "Yellow – blue")), ("tone", (tone,)))),
        Param("keep", "Preserve luminosity", True, kind="bool"))),
    Filter("black_white", "Black and white (mixer)", _black_white, (
        *(Param(key, label, default, -200, 300, unit="%") for (key, label), default in zip(_SIX, (40, 60, 40, 60, 20, 80))),
        Param("tint", "Tint", False, kind="bool"), Param("tint_color", "Color", "#e1d3b3", kind="color", when=("tint", (True,))))),
    Filter("photo_filter", "Photo filter", _photo_filter, (
        Param("color", "Color", "#ec8a00", kind="color"), Param("density", "Density", 25, 0, 100, unit="%"),
        Param("keep", "Preserve luminosity", True, kind="bool"))),
    Filter("channel_mixer", "Channel mixer", _channel_mixer, (
        Param("mono", "Monochrome", False, kind="bool"),
        Param("output", "Output channel", "r", kind="choice", choices=_OUTPUT, when=("mono", (False,))),
        *(p for out in "rgb" for p in _sliders(out, _MIX, (("mono", (False,)), ("output", (out,))), -200, 200, "%", {f"{out}_{out}": 100})),
        *_sliders("m", _MIX, ("mono", (True,)), -200, 200, "%", {"m_r": 40, "m_g": 40, "m_b": 20}))),
    Filter("threshold", "Threshold", _threshold, (Param("level", "Threshold", 128, 1, 255),)),
    Filter("gradient_map", "Gradient map", _gradient_map, (
        Param("dark", "Dark parts", "first", kind="color"), Param("three", "Another color between them", False, kind="bool"),
        Param("middle", "Midtones", "#808080", kind="color", when=("three", (True,))),
        Param("light", "Light parts", "second", kind="color"), Param("reverse", "Reverse", False, kind="bool"))),
    Filter("selective_color", "Selective color", _selective_color, (
        Param("range", "Colors", "reds", kind="choice", choices=_NINE),
        *(p for name, _label in _NINE for p in _sliders(name, _INKS, ("range", (name,)), unit="%")),
        Param("method", "Method", "relative", kind="choice", choices=(("relative", "Relative"), ("absolute", "Absolute"))))),
    Filter("invert_alpha", "Invert alpha", _invert_alpha, placed=True),
    Filter("sepia", "Sepia", _sepia, (Param("amount", "Amount", 100, 0, 100, unit="%"),)),
    Filter("temperature", "Temperature / tint", _temperature, (
        Param("temperature", "Temperature", 0, -100, 100), Param("tint", "Tint", 0, -100, 100))),
    Filter("shadows_highlights", "Shadows / highlights", _shadows_highlights, (
        Param("shadows", "Shadows", 40, -100, 100), Param("highlights", "Highlights", 0, -100, 100),
        Param("radius", "Radius", 30.0, 1, 250, "float", texels=True, unit="px", curved=True)),
        reach=lambda v: int(v["radius"] * 1.5) + 2),
    Filter("color_to_alpha", "Color to alpha", _color_to_alpha, (
        Param("color", "Color", "#ffffff", kind="color"), Param("low", "Transparent up to", 0, 0, 100, unit="%"),
        Param("high", "Opaque from", 100, 0, 100, unit="%"))),
    Filter("solarize", "Solarize", _solarize, table=True),
    Filter("equalize", "Equalize", _equalize, placed=True, draws=False),
    Filter("auto_level", "Auto levels", _auto_level, placed=True, draws=False),
    Filter("auto_contrast", "Auto contrast", _auto_contrast, placed=True, draws=False),
    Filter("auto_color", "Auto color", _auto_color, placed=True, draws=False),
)})
