from __future__ import annotations

import math
import re
from typing import Callable, Optional

import numpy as np

from core.skin_maker.scripts import kernels as K
from core.skin_maker.scripts import raster
from core.skin_maker.scripts.codes import word_of
from core.skin_maker.scripts.gimp import Missing
from core.skin_maker.scripts.ps_commands import Enum, Ref, Studio, does, hexed, rgb, said, settings, stops_of
from core.skin_maker.scripts.raster import Layer, floats, whole

_CHANNELS = {"RGB": "", "composite": "", "red": "r_", "green": "g_", "blue": "b_", "gray": "", "targetEnum": ""}
_SIX = ("reds", "yellows", "greens", "cyans", "blues", "magentas")
_RANGES = {"radius": "reds", "red": "reds", "yellow": "yellows", "green": "greens", "cyan": "cyans", "blue": "blues", "magenta": "magentas", "white": "whites", "neutral": "neutrals", "black": "blacks"}


def _channel(one: dict) -> str:
    ref = one.get("channel")
    word = said(ref[0].value) if isinstance(ref, Ref) and ref else said(ref)
    return _CHANNELS.get(word if word in _CHANNELS else str(word).casefold(), "")


def _n(d: dict, *names, default=0) -> float:
    return float(settings(d, *names, default=default))


def adjustment(s: Studio, word: str, d: dict, old=None) -> tuple:
    word, start = word_of(word), dict(old.values) if old is not None else {}
    if word == "levels":
        out = {"channel": "rgb", **start}
        for one in d.get("adjustment", ()):
            before = _channel(one)
            black, white = (*(float(v) for v in one.get("input", (0, 255))), 255)[:2]
            low, high = (*(float(v) for v in one.get("output", (0, 255))), 255)[:2]
            out.update({before + "black": min(254, black), before + "white": max(1, white), before + "out_black": low, before + "out_white": high, before + "gamma": min(9.99, max(0.1, _n(one, "gamma", default=1)))})
        return "levels", out
    if word == "curves":
        curve = dict(start.get("curve") or {"rgb": ((0, 0), (255, 255))})
        for one in d.get("adjustment", ()):
            points = tuple(sorted((min(255.0, max(0.0, _n(p, "horizontal"))), min(255.0, max(0.0, _n(p, "vertical")))) for p in one.get("curve", ()) if isinstance(p, dict)))
            if not points and isinstance(one.get("mapping"), list):
                points = tuple((x, float(one["mapping"][x])) for x in (*range(0, len(one["mapping"]) - 1, 15), len(one["mapping"]) - 1))
            if points:
                curve[(_channel(one) or "rgb_")[:-1]] = points
        return "curves", {**start, "curve": curve}
    if word in ("brightnessContrast",):
        most = (-100, 100) if d.get("useLegacy") else (-150, 150)
        return "brightness_contrast", {"brightness": min(most[1], max(most[0], _n(d, "brightness", default=start.get("brightness", 0)))), "contrast": min(100, max(-100, _n(d, "center", "contrast", default=start.get("contrast", 0)))),
                                       "legacy": bool(d.get("useLegacy"))}
    if word == "hueSaturation":
        colorize, out = bool(d.get("colorize")), dict(start)
        out["colorize"] = colorize
        for one in d.get("adjustment", ()):
            h, t, l = _n(one, "hue"), _n(one, "saturation"), _n(one, "lightness", "light")
            at = int(_n(one, "localRange"))
            if at and not colorize and at <= 6:
                out.update({f"{_SIX[at - 1]}_h": h, f"{_SIX[at - 1]}_s": t, f"{_SIX[at - 1]}_l": l})
                if "beginRamp" in one:
                    out[f"{_SIX[at - 1]}_at"] = tuple(int(_n(one, k)) for k in ("beginRamp", "beginSustain", "endSustain", "endRamp"))
            else:
                out.update(hue=(h + 180) % 360 - 180 if h != 180 else 180, lightness=l, **({"tint": min(100, max(0, t))} if colorize else {"saturation": t}))
        return "hue_saturation", out
    if word == "colorBalance":
        out = dict(start)
        for key, name in (("shadowLevels", "shadows"), ("midtoneLevels", "midtones"), ("highlightLevels", "highlights")):
            out.update({f"{name}_{c}": float(v) for c, v in zip("rgb", d.get(key, ()))})
        return "color_balance", {**out, "keep": bool(d.get("preserveLuminosity", True))}
    if word == "exposure":
        return "exposure", {"exposure": _n(d, "exposure"), "offset": _n(d, "offset"), "gamma": min(9.99, max(0.1, _n(d, "gammaCorrection", "gamma", default=1)))}
    if word == "vibrance":
        return "vibrance", {"vibrance": _n(d, "vibrance", default=start.get("vibrance", 0)), "saturation": _n(d, "saturation", default=start.get("saturation", 0))}
    if word in ("blackAndWhite", "blackWhite"):
        return "black_white", {**{ours: _n(d, name, default=start.get(ours, std)) for ours, name, std in (("reds", "red", 40), ("yellows", "yellow", 60), ("greens", "green", 40), ("cyans", "cyan", 60), ("blues", "blue", 20), ("magentas", "magenta", 80))},
                               "tint": bool(d.get("useTint")), "tint_color": hexed(rgb(d.get("tintColor"), (0.88, 0.83, 0.70)))}
    if word == "photoFilter":
        return "photo_filter", {"color": hexed(rgb(d.get("color"), (0.925, 0.541, 0))), "density": _n(d, "density", default=25), "keep": bool(d.get("preserveLuminosity", True))}
    if word == "channelMixer":
        mono, out = bool(d.get("monochromatic")), {}
        for ours, name in (("m", "gray"),) if mono else (("r", "red"), ("g", "green"), ("b", "blue")):
            one = d.get(name)
            if isinstance(one, dict):
                out.update({f"{ours}_{c}": _n(one, k) for c, k in (("r", "red"), ("g", "green"), ("b", "blue"), ("c", "constrain"))})
                out[f"{ours}_c"] = _n(one, "constant", "constrain")
            elif isinstance(one, (list, tuple)):
                out.update({f"{ours}_{c}": float(v) for c, v in zip("rgb", one)})
        return "channel_mixer", {"mono": mono, **out}
    if word == "gradientMap":
        stops = stops_of(s, d.get("gradient") if isinstance(d.get("gradient"), dict) else {})
        middle = min(stops[1:-1], key=lambda one: abs(one[0] - 0.5), default=None)
        return "gradient_map", {"dark": hexed(stops[0][1]), "light": hexed(stops[-1][1]), "three": middle is not None, "middle": hexed(middle[1]) if middle else "#808080", "reverse": bool(d.get("reverse"))}
    if word == "selectiveColor":
        out = {**start, "method": "absolute" if said(d.get("method")) == "absolute" else "relative"}
        for one in settings(d, "colorCorrection", "colorCorrections", default=()):
            name = said(one.get("colors"))
            name = _RANGES.get(name.rstrip("s") if name not in _RANGES else name, name)
            out.update({f"{name}_{c}": _n(one, k) for c, k in (("c", "cyan"), ("m", "magenta"), ("y", "yellow"), ("k", "black"))})
        return "selective_color", out
    if word in ("posterize", "posterization"):
        return "posterize", {"steps": min(64, max(2, int(_n(d, "levels", default=4))))}
    if word == "threshold":
        return "threshold", {"level": min(255, max(1, int(_n(d, "level", default=128))))}
    if word == "invert":
        return "invert", {}
    raise Missing(f"The script uses Photoshop’s adjustment “{word}”, which isn’t available here.")


def _drawn_curve(d: dict) -> bool:
    return any(one.get("mapping") for one in d.get("adjustment", ()) if isinstance(one, dict))


@does("levels curves brightnessContrast hueSaturation colorBalance exposure vibrance blackAndWhite photoFilter channelMixer gradientMap selectiveColor posterize threshold invert")
def _adjust(s: Studio, d: dict):
    drawable = s.drawable()
    s.keep(drawable)
    word = _WORDS[s.label]
    if word == "levels" and any(d.get(k) for k in ("auto", "autoContrast", "autoBlackWhite", "autoNeutrals")):
        drawable.filtered("auto_color" if d.get("autoNeutrals") or d.get("autoBlackWhite") else "auto_contrast" if d.get("autoContrast") else "auto_level")
        return
    name, values = adjustment(s, word, d)
    drawable.filtered(name, _colors(s), **values)


_WORDS = {re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", w)[:1].upper() + re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", w)[1:].lower(): w for w in
          "levels curves brightnessContrast hueSaturation colorBalance exposure vibrance blackAndWhite photoFilter channelMixer gradientMap selectiveColor posterize threshold invert".split()}


def _colors(s: Studio) -> tuple:
    return tuple(tuple(round(v * 255) for v in s.g.ctx[k][:3]) + (255,) for k in ("foreground", "background"))


def _simple(names: str, work: Callable) -> None:
    @does(names)
    def _do(s: Studio, d: dict):
        drawable = s.drawable()
        s.keep(drawable)
        if isinstance(drawable, Layer) and s.image().selection is None:
            _room(s, drawable)
        work(s, d, drawable)


def _room(s: Studio, layer: Layer) -> None:
    from core.skin_maker.scripts.ps_commands import _widen
    _widen(layer)


def _table(name: str, ours: str, **how) -> None:
    def work(s, d, t):
        values = {}
        for key, v in how.items():
            word, start, times = (*v, 1)[:3] if isinstance(v, tuple) else (v, 0, 1)
            values[key] = s.px(d.get(word), t.width) * times if word in d and not isinstance(d[word], (bool, Enum, str)) else start
        t.filtered(ours, _colors(s), **values)
    _simple(name, work)


_simple("desaturate", lambda s, d, t: t.filtered("hue_saturation", saturation=-100))
_simple("equalize", lambda s, d, t: t.filtered("equalize"))
_simple("autoCutout autoTone", lambda s, d, t: t.filtered("auto_level"))


@does("adaptCorrect shadowHighlight")
def _shadows(s: Studio, d: dict):
    dark, light = (d.get(k) if isinstance(d.get(k), dict) else {} for k in ("shadowMode", "highlightMode"))
    drawable = s.drawable()
    s.keep(drawable)
    drawable.filtered("shadows_highlights", shadows=_n(dark, "amount", default=35), highlights=_n(light, "amount"), radius=min(250, max(1, _n(dark, "radius", default=30))))


@does("replaceColor")
def _replace_color(s: Studio, d: dict):
    drawable, far = s.drawable(), max(1.0, _n(d, "fuzziness", default=40)) / 200
    s.keep(drawable)
    low, high = np.array(rgb(d.get("minimum"), (0, 0, 0))), np.array(rgb(d.get("maximum"), (0, 0, 0)))
    f = drawable.read()
    much = np.clip(1 - np.maximum(np.abs(f[..., :3] - (low + high) / 2) - np.abs(high - low) / 2, 0).max(-1) / far, 0, 1)[..., None]
    made = drawable.made_by("hue_saturation", hue=_n(d, "hue"), saturation=_n(d, "saturation"), lightness=_n(d, "lightness"))
    drawable.put(np.concatenate([f[..., :3] + (made[..., :3] - f[..., :3]) * much, f[..., 3:]], -1).astype(np.float32))


_table("gaussianBlur", "blur", radius=("radius", 1))
_table("blur blurEvent", "blur", radius=("-", 0.8))
_table("boxblur boxBlur", "box_blur", radius=("radius", 10))
_simple("blurMethod blurMore", lambda s, d, t: t.filtered("blur", radius=2))
_simple("average", lambda s, d, t: t.filtered("average"))
_simple("motionBlur", lambda s, d, t: t.filtered("motion_blur", angle=_n(d, "angle"), distance=min(200, s.px(d.get("distance", 10)))) if s.px(d.get("distance", 10)) <= 200 else K.motion(t, "linear", s.px(d["distance"]), _n(d, "angle")))


def _radial(s, d, t):
    spot = d.get("center") if isinstance(d.get("center"), dict) else {}
    at = (_n(spot, "horizontal", default=0.5) * 2 - 1, _n(spot, "vertical", default=0.5) * 2 - 1)
    if said(settings(d, "blurMethod", "method"), "spin") == "zoom":
        t.filtered("zoom_blur", amount=min(100, _n(d, "amount", default=10)), center=at)
    else:
        t.filtered("radial_blur", angle=min(180, _n(d, "amount", default=10)), center=at)


_simple("radialBlur", _radial)
_simple("smartBlur", lambda s, d, t: _smart_blur(s, d, t))
_table("surfaceBlur", "surface_blur", radius=("radius", 5), threshold=("threshold", 15))
_simple("lensBlur bokeh", lambda s, d, t: t.filtered("bokeh", radius=min(100, _n(d, "blurRadius", "bkIr", "radius", default=15)), light=min(100, _n(d, "specularBrightness", "bkSb"))))
_simple("shapeBlur", lambda s, d, t: t.filtered("bokeh", radius=min(100, _n(d, "radius", default=5)), light=0))
_table("unsharpMask", "sharpen", amount=("amount", 50), radius=("radius", 1), threshold=("threshold", 0))
_simple("sharpen sharpenEvent", lambda s, d, t: t.filtered("sharpen", amount=70, radius=0.5))
_simple("sharpenMore sharpenEdges", lambda s, d, t: t.filtered("sharpen", amount=180 if s.label.endswith("more") else 90, radius=0.7, threshold=0 if s.label.endswith("more") else 12))
_simple("smartSharpen", lambda s, d, t: t.filtered("sharpen", amount=min(500, _n(d, "amount", default=100)), radius=min(100, max(0.1, _n(d, "radius", default=1)))))
_table("highPass", "high_pass", radius=("radius", 10))


def _smart_blur(s, d, t):
    mode = said(d.get("mode"), "normal")
    if mode in ("edgeOnly", "overlayEdge"):
        before = t.read()
        K.edges(t, 1)
        lines = raster.grey(t.read()) > _n(d, "threshold", default=25) / 255
        out = before if mode == "overlayEdge" else np.zeros_like(before) + np.array([0, 0, 0, 1], np.float32)
        out[lines, :3] = 1
        t.put(out)
        return
    t.filtered("surface_blur", radius=min(100, _n(d, "radius", default=3)), threshold=min(100, max(1, _n(d, "threshold", default=25))))


_simple("addNoise", lambda s, d, t: t.filtered("add_noise", amount=min(100, _n(d, "noise", "amount", default=10) / (1 if getattr(settings(d, "noise", "amount"), "unit", "") == "percentUnit" else 2.55)), color=0 if d.get("monochromatic") else 100,
                                               even=said(settings(d, "distribution", "distort")) not in ("gaussian", "gaussianDistribution"), seed=int(_n(d, "flashRandomSeed", "randomSeed", default=1)) % 100))
_simple("despeckle", lambda s, d, t: t.filtered("median", radius=1))
_table("median", "median", radius=("radius", 1))


def _dust(s, d, t):
    before = t.read()
    made, far = t.made_by("median", radius=min(100, _n(d, "radius", default=1))), _n(d, "threshold") / 255
    apart = np.abs(made[..., :3] - before[..., :3]).max(-1, keepdims=True) > far
    t.put(np.where(apart, made, before).astype(np.float32))


_simple("dustAndScratches", _dust)
_simple("denoise reduceNoise", lambda s, d, t: t.filtered("reduce_noise", radius=min(100, max(1, _n(d, "radius", default=3))), strength=40))

_EDGES = {"wrap": "wrap", "wrapAround": "wrap", "repeat": "smear", "repeatEdgePixels": "smear", "background": "none", "transparent": "none", "transparency": "none"}


def _edge(d: dict, start: str = "smear") -> str:
    return _EDGES.get(said(settings(d, "undefinedArea", "fill")), start)


def _offset(s, d, t):
    dx, dy = round(s.px(d.get("horizontal"), t.width)), round(s.px(d.get("vertical"), t.height))
    f, kind = t.read(), _edge(d, "none")
    y, x = np.arange(t.height) - dy, np.arange(t.width) - dx
    if kind == "wrap":
        made = f[y % t.height][:, x % t.width]
    else:
        made = f[np.clip(y, 0, t.height - 1)][:, np.clip(x, 0, t.width - 1)]
        if kind == "none":
            made = made.copy()
            made[(y < 0) | (y >= t.height)] = 0
            made[:, (x < 0) | (x >= t.width)] = 0
    t.put(made)


_simple("offset", _offset)
_simple("pinch", lambda s, d, t: K.whirl_pinch(t, 0, _n(d, "amount", default=50) / 100, 1))
_simple("twirl", lambda s, d, t: K.whirl_pinch(t, -_n(d, "angle", default=50), 0, 1))
_simple("polar polarCoordinates", lambda s, d, t: K.polar(t, 100, 0, False, True, said(settings(d, "convert", "conversion"), "rectangularToPolar") == "rectangularToPolar"))


def _spherize(s, d, t):
    much, way = _n(d, "amount", default=100) / 100, said(settings(d, "spherizeMode", "mode"), "normal")
    w, h = t.width / 2, t.height / 2

    def back(x, y):
        u, v = (x + 0.5) / w - 1, (y + 0.5) / h - 1
        if way == "horizontalOnly":
            far = np.abs(u)
        elif way == "verticalOnly":
            far = np.abs(v)
        else:
            far = np.hypot(u, v)
        inside = np.clip(far, 1e-6, 1)
        sphere = np.arcsin(inside) * 2 / math.pi if much >= 0 else np.sin(inside * math.pi / 2)
        to = (inside + (sphere - inside) * abs(much)) / inside
        to = np.where(far < 1, to, 1)
        return ((u * to if way != "verticalOnly" else u) + 1) * w - 0.5, ((v * to if way != "horizontalOnly" else v) + 1) * h - 0.5
    K.remapped(t, back)


_simple("spherize", _spherize)


def _ripple(s, d, t):
    size = {"small": 8, "medium": 20, "large": 45}.get(said(settings(d, "rippleSize", "size"), "medium"), 20)
    much = _n(d, "amount", default=100) / 100 * size / 5
    K.remapped(t, lambda x, y: (x + much * np.sin(2 * math.pi * y / size + np.sin(x / size)), y + much * np.sin(2 * math.pi * x / size + np.sin(y / size))))


_simple("ripple", _ripple)


def _wave(s, d, t):
    rng = np.random.default_rng(int(_n(d, "randomSeed", default=1)))
    kind, count = said(settings(d, "waveType", "type"), "sine"), max(1, min(999, int(_n(d, "numberOfGenerators", "generators", default=5))))
    lengths = rng.uniform(_n(d, "wavelengthMin", default=10), _n(d, "wavelengthMax", default=120), min(count, 60))
    highs = rng.uniform(_n(d, "amplitudeMin", default=5), _n(d, "amplitudeMax", default=35), min(count, 60)) / math.sqrt(min(count, 60))
    phases, sx, sy = rng.uniform(0, 1, min(count, 60)), _n(d, "scaleHorizontal", default=100) / 100, _n(d, "scaleVertical", default=100) / 100

    def swing(at):
        out = np.zeros_like(at)
        for long, high, phase in zip(lengths, highs, phases):
            turn = (at / max(1, long) + phase) % 1
            out += high * (np.sin(2 * math.pi * turn) if kind in ("sine", "waveSine") else 1 - 4 * np.abs(turn - 0.5) if kind in ("triangle", "waveTriangle") else np.where(turn < 0.5, 1, -1))
        return out
    K.remapped(t, lambda x, y: (x + sx * swing(y), y + sy * swing(x)), _edge(d))


_simple("wave", _wave)


def _zigzag(s, d, t):
    much, ridges, way = _n(d, "amount", default=10) / 100, max(1, _n(d, "numberOfRipples", "ridges", default=5)), said(settings(d, "zigZagType", "style"), "pondRipples")
    w, h = t.width / 2, t.height / 2

    def back(x, y):
        u, v = x - w, y - h
        far = np.hypot(u / w, v / h)
        swing = much * np.sin(far * ridges * 2 * math.pi) * np.clip(1 - far, 0, 1)
        if way == "aroundCenter":
            c, n = np.cos(swing * 2), np.sin(swing * 2)
            return w + u * c - v * n, h + u * n + v * c
        if way == "outFromCenter":
            return w + u * (1 + swing), h + v * (1 + swing)
        return x + swing * w * 0.3, y + swing * h * 0.3
    K.remapped(t, back)


_simple("zigZag", _zigzag)


def _shear(s, d, t):
    points = sorted((_n(p, "vertical"), _n(p, "horizontal")) for p in d.get("shearPoints", d.get("curve", ())) if isinstance(p, dict)) or [(0, 0), (255, 0)]
    low, high = points[0][0], points[-1][0]
    K.remapped(t, lambda x, y: (x - np.interp(low + y / t.height * (high - low), [p[0] for p in points], [p[1] for p in points]) / 128 * t.width / 2, y), _edge(d, "wrap"))


_simple("shear", _shear)


def _displace(s, d, t):
    from core.skin_maker.scripts import runner
    path = settings(d, "displaceFile", "displacementMap", "file")
    if not isinstance(path, str):
        raise raster.ScriptError("The script displaces a layer by a file, and doesn’t say which one.")
    other = runner.read_file(s.world, s.g.may(path))
    f = floats(other.composed())
    if said(settings(d, "displacementMapType", "displacementMap"), "stretchToFit") == "tile":
        f = f[np.arange(t.height) % f.shape[0]][:, np.arange(t.width) % f.shape[1]]
    else:
        f = floats(raster.resized(whole(f, np.uint16), t.width, t.height, "linear"))
    across, down = (f[..., 0] - 0.5) * 2, (f[..., 1] - 0.5) * 2
    by_x, by_y = _n(d, "horizontalScale", default=10) * 1.28, _n(d, "verticalScale", default=10) * 1.28
    K.remapped(t, lambda x, y: (x + by_x * across[np.clip(y.astype(int), 0, t.height - 1), np.clip(x.astype(int), 0, t.width - 1)], y + by_y * down[np.clip(y.astype(int), 0, t.height - 1), np.clip(x.astype(int), 0, t.width - 1)]), _edge(d))
    other.gone()


_simple("displace", _displace)
_simple("glass", lambda s, d, t: t.filtered("dents", scale=max(2, _n(d, "scaling", "scale", default=100) / 2), refraction=_n(d, "distortion", "distort", default=5) * 5, seed=1))
_simple("oceanRipple", lambda s, d, t: t.filtered("dents", scale=max(2, _n(d, "rippleSize", default=9) * 3), refraction=_n(d, "rippleMagnitude", "magnitude", default=9) * 4, seed=2))
_simple("lensCorrection", lambda s, d, t: K.lens(t, -_n(d, "distortion", "LnDa"), 0, 0, 0, 0, 0))

_simple("mosaic mosaicPlugin", lambda s, d, t: t.filtered("pixelate", size=max(1, round(s.px(d.get("cellSize", 10))))))
_simple("crystallize", lambda s, d, t: t.filtered("crystalize", size=max(2, _n(d, "cellSize", default=10)), seed=int(_n(d, "flashRandomSeed", "randomSeed", default=1)) % 100))
_simple("pointillize", lambda s, d, t: t.filtered("pointillize", _colors(s), size=max(3, _n(d, "cellSize", default=5)), seed=int(_n(d, "flashRandomSeed", "randomSeed", default=1)) % 100))
_simple("fragment", lambda s, d, t: t.filtered("fragment"))
_simple("facet", lambda s, d, t: t.filtered("oil_painting", size=1, coarseness=50))
_simple("colorHalftone", lambda s, d, t: t.filtered("halftone", size=max(4, 2 * _n(d, "radius", default=8)), angle=_n(d, "angle1", default=15), mode="color"))


def _mezzotint(s, d, t):
    rng, kind = np.random.default_rng(1), said(settings(d, "mezzotintType", "type"), "fineDots")
    long = {"shortLines": 8, "mediumLines": 20, "longLines": 50, "shortStrokes": 8, "mediumStrokes": 20, "longStrokes": 50}.get(kind, 1)
    noise = rng.random((t.height, t.width)).astype(np.float32)
    if long > 1:
        noise = raster.blurred(noise, long / 2, 0.01, True)
        noise = np.clip((noise - noise.mean()) / max(1e-6, noise.std()) * 0.25 + 0.5, 0, 1)
    t.change(lambda f, rows: np.concatenate([(f[..., :3] > noise[rows][..., None]).astype(np.float32), f[..., 3:]], -1))


_simple("mezzotint", _mezzotint)
_simple("maximum", lambda s, d, t: t.filtered("morphology", mode="dilate", radius=_n(d, "radius", default=1), shape="round" if said(d.get("preserveShape")) in ("roundness", "round") else "square"))
_simple("minimum", lambda s, d, t: t.filtered("morphology", mode="erode", radius=_n(d, "radius", default=1), shape="round" if said(d.get("preserveShape")) in ("roundness", "round") else "square"))


def _custom(s, d, t):
    numbers = [float(v) for v in d.get("matrix", ())] or [0.0] * 12 + [1.0] + [0.0] * 12
    K.neighbours(t, np.array(numbers[:25]).reshape(5, 5), _n(d, "scale", default=1) or 1, _n(d, "offset") / 255)


_simple("custom", _custom)

_simple("clouds", lambda s, d, t: t.put(t.made_by("clouds", _colors(s), scale=max(2.0, min(4000.0, max(t.width, t.height) / 4)), seed=int(_n(d, "flashRandomSeed", "randomSeed", default=1)) % 100, **{"from": "first", "to": "second"})))
_simple("differenceClouds", lambda s, d, t: t.filtered("clouds", _colors(s), scale=max(2.0, min(4000.0, max(t.width, t.height) / 4)), seed=int(_n(d, "flashRandomSeed", "randomSeed", default=1)) % 100, blend="difference", **{"from": "first", "to": "second"}))


def _fibers(s, d, t):
    rng = np.random.default_rng(int(_n(d, "randomSeed", default=1)))
    noise = raster.blurred(rng.random((t.height, t.width)).astype(np.float32), 0.6, max(2.0, _n(d, "variance", default=16) * 2))
    noise = np.clip((noise - noise.mean()) / max(1e-6, noise.std()) * (0.1 + _n(d, "strength", default=4) / 40) + 0.5, 0, 1)[..., None]
    a, b = (np.asarray((*s.g.ctx[k][:3], 1), np.float32) for k in ("foreground", "background"))
    t.put(a + (b - a) * noise)


_simple("fibers", _fibers)


def _flare(s, d, t):
    from core.skin_maker.scripts.gimp_filters import run_op
    spot = settings(d, "flareCenter", "center", default={})
    before = t.read()
    run_op(s.g, t, "gegl:lens-flare", {"pos-x": _n(spot, "horizontal", default=0.5), "pos-y": _n(spot, "vertical", default=0.5)})
    much = _n(d, "brightness", default=100) / 100
    if abs(much - 1) > 0.01:
        made = t.read()
        t.put(np.clip(before + (made - before) * much, 0, 1))


_simple("lensFlare", _flare)


def _lights(s, d, t):
    lights = [one for one in settings(d, "frontLight", "lightSource", "lights", default=()) if isinstance(one, dict)] or [{}]
    one = lights[0]
    at = one.get("position") if isinstance(one.get("position"), dict) else {}
    K.lighting(t, _n(at, "horizontal", default=0.5), _n(at, "vertical", default=0.4), 0.5, (*(rgb(one.get("color"), (1, 1, 1))), 1), 0.2 + _n(d, "ambientBrightness") / 100, 1 + _n(one, "intensity", default=35) / 100)


_simple("lightingEffects", _lights)

_simple("emboss", lambda s, d, t: t.filtered("emboss", angle=_n(d, "angle", default=135), height=max(1, round(_n(d, "height", default=3))), amount=_n(d, "amount", default=100)))


def _find_edges(s, d, t):
    K.edges(t, 1)
    t.filtered("invert")


_simple("findEdges", _find_edges)
_simple("solarize", lambda s, d, t: t.filtered("solarize"))
_simple("oilPaint", lambda s, d, t: t.filtered("oil_painting", size=min(12, max(1, round(1 + _n(d, "stylization", default=4)))), coarseness=50))
_simple("wind", lambda s, d, t: t.filtered("wind", strength={"wind": 40, "blast": 110, "stagger": 70}.get(said(settings(d, "windMethod", "method")), 40), to_left=said(settings(d, "direction", "windDirection")) in ("left", "right") and said(settings(d, "direction")) == "left"))
_simple("diffuse", lambda s, d, t: t.filtered("frosted_glass", radius=2, seed=1))
_simple("traceContour", lambda s, d, t: _contour(t, _n(d, "level", default=128) / 255))
_simple("deInterlace", lambda s, d, t: K.deinterlaced(t, said(settings(d, "interlaceEliminate", "eliminateFields")) not in ("eliminateOddFields",)))
_simple("NTSCColors", lambda s, d, t: t.filtered("hue_saturation", saturation=-8))


def _contour(t, level: float) -> None:
    f = t.read()
    out = np.ones_like(f)
    over = np.pad(f[..., :3] > level, ((1, 1), (1, 1), (0, 0)), "edge")
    here = over[1:-1, 1:-1]
    lines = here & ~(over[:-2, 1:-1] & over[2:, 1:-1] & over[1:-1, :-2] & over[1:-1, 2:])
    out[..., :3] = np.where(lines, 0, 1)
    out[..., 3] = f[..., 3]
    t.put(out)


def _tiles_(s, d, t):
    count, far = max(1, int(_n(d, "numberOfTiles", "tileNumber", default=10))), _n(d, "maximumOffset", "tileOffset", default=10) / 100
    size, rng, f = max(1, math.ceil(min(t.width, t.height) / count)), np.random.default_rng(1), t.read()
    kind = said(settings(d, "fillEmptyArea", "fillColor", "fill"))
    out = np.zeros_like(f) + np.asarray((*s.g.ctx["foreground" if kind.startswith("fore") else "background"][:3], 1), np.float32) if "inverse" not in kind.casefold() and "unaltered" not in kind.casefold() else f * [-1, -1, -1, 1] + [1, 1, 1, 0] if "inverse" in kind.casefold() else f.copy()
    for y in range(0, t.height, size):
        for x in range(0, t.width, size):
            dx, dy = (round(v) for v in rng.uniform(-far * size, far * size, 2))
            part = f[y:y + size, x:x + size]
            y0, x0, y1, x1 = max(0, y + dy), max(0, x + dx), min(t.height, y + dy + part.shape[0]), min(t.width, x + dx + part.shape[1])
            if y1 > y0 and x1 > x0:
                out[y0:y1, x0:x1] = part[y0 - y - dy:y1 - y - dy, x0 - x - dx:x1 - x - dx]
    t.put(out.astype(np.float32))


_simple("tiles", _tiles_)


def _extrude(s, d, t):
    size, deep, rng = max(2, int(_n(d, "extrudeSize", "size", default=30))), _n(d, "extrudeDepth", "depth", default=30), np.random.default_rng(1)
    f = t.read()
    out = f.copy()
    mx, my = t.width / 2, t.height / 2
    cells = [(math.hypot(x + size / 2 - mx, y + size / 2 - my), y, x) for y in range(0, t.height, size) for x in range(0, t.width, size)]
    for _far, y, x in sorted(cells, reverse=True)[:60000]:
        part = f[y:y + size, x:x + size]
        high = (rng.random() if said(settings(d, "extrudeRandom", "depthType")) not in ("levelBased",) else float(raster.grey(part).mean())) * deep / 100
        color = part.reshape(-1, 4).mean(0)
        for step in range(0, 11):
            far = 1 + high * step / 10
            x0, y0, x1, y1 = (round(c + (v - c) * far) for v, c in ((x, mx), (y, my), (x + part.shape[1], mx), (y + part.shape[0], my)))
            x0, y0, x1, y1 = max(0, x0), max(0, y0), min(t.width, x1), min(t.height, y1)
            if x1 > x0 and y1 > y0:
                out[y0:y1, x0:x1] = color * [0.6, 0.6, 0.6, 1] if step < 10 else color
    t.put(out.astype(np.float32))


_simple("extrude", _extrude)


@does("textureFill")
def _texture_fill(s: Studio, d: dict):
    raise Missing("The script uses Photoshop’s Texture Fill, which isn’t available here.")


def _grey_of(t) -> np.ndarray:
    return raster.grey(t.read())


def _two_colors(s, t, share: np.ndarray, paper: Optional[np.ndarray] = None) -> None:
    ink, back = (np.asarray(s.g.ctx[k][:3], np.float32) for k in ("foreground", "background"))
    back = np.broadcast_to(back, (*share.shape, 3)) if paper is None else paper
    alpha = t.read()[..., 3:]
    t.put(np.concatenate([back + (ink - back) * np.clip(share, 0, 1)[..., None], alpha], -1).astype(np.float32))


def _strokes(shape: tuple, long: float, angle: float, seed: int = 1) -> np.ndarray:
    rng = np.random.default_rng(seed)
    noise = rng.random(shape).astype(np.float32)
    steps, turn = max(2, int(long)), math.radians(angle)
    out = np.zeros(shape, np.float32)
    for i in range(0, steps, max(1, steps // 16)):
        out += np.roll(noise, (round(-math.sin(turn) * i), round(math.cos(turn) * i)), (0, 1))
    return (out - out.mean()) / max(1e-6, out.std()) / 2.5


def _lit(height: np.ndarray, much: float, angle: float = 135) -> np.ndarray:
    down, across = np.gradient(height)
    turn = math.radians(angle)
    return 1 + np.clip((across * -math.cos(turn) + down * math.sin(turn)) * much, -0.8, 0.8)


def _with_light(t, light: np.ndarray) -> None:
    t.change(lambda f, rows: np.concatenate([np.clip(f[..., :3] * light[rows][..., None], 0, 1), f[..., 3:]], -1))


def _edge_lines(t, width: float) -> np.ndarray:
    light = raster.blurred(_grey_of(t), width, width)
    down, across = np.gradient(light)
    return np.clip(np.hypot(across, down) * 6 * max(1.0, width), 0, 1)


def _brushed(name: str, angle: float, long: float, much: float, cross: bool = False, dark: float = 0.0, edge: float = 0.0) -> None:
    def work(s, d, t):
        stretch = max(2.0, _n(d, "strokeLength", "directionalLength", default=long))
        lines = _strokes((t.height, t.width), stretch, angle)
        if cross:
            light = _grey_of(t)
            lines = np.where(light > _n(d, "directionBalance", default=50) / 100, lines, _strokes((t.height, t.width), stretch, angle + 90, 2))
        K.motion(t, "linear", stretch, angle)
        f = t.read()
        rgb_ = np.clip(f[..., :3] * (1 + much * lines[..., None]), 0, 1)
        if dark:
            rgb_ = np.clip((rgb_ - dark * 0.5) * (1 + dark) + dark * 0.35, 0, 1)
        if edge:
            rgb_ = rgb_ * (1 - edge * _edge_lines(t, 1)[..., None])
        t.put(np.concatenate([rgb_, f[..., 3:]], -1).astype(np.float32))
    _simple(name, work)


_brushed("angledStrokes", 45, 15, 0.25, True)
_brushed("crosshatch", 45, 12, 0.35, True)
_brushed("darkStrokes", 45, 10, 0.3, True, 0.4)
_brushed("sumie", 45, 12, 0.3, False, 0.5)
_brushed("sprayedStrokes separationSetup", 0, 12, 0.2)
_brushed("roughPastels", 40, 10, 0.3)
_brushed("coloredPencil", 45, 8, 0.45, True, 0, 0.5)
_brushed("smudgeStick", 45, 6, 0.1, False, 0.2)
_brushed("dryBrush", 30, 4, 0.1)
_brushed("fresco", 45, 4, 0.12, True, 0.35)
_brushed("underpainting", 60, 10, 0.25)
_brushed("paintDaubs", 30, 5, 0.05, False, 0, 0)
_simple("accentedEdges", lambda s, d, t: _with_light(t, 1 + (_n(d, "edgeBrightness", default=38) / 50 - 0.5) * _edge_lines(t, max(0.5, _n(d, "edgeWidth", default=2) / 2))))
_simple("inkOutlines", lambda s, d, t: _with_light(t, 1 - 0.85 * _edge_lines(t, 0.8)))
_simple("posterEdges", lambda s, d, t: (_with_light(t, 1 - min(1, _n(d, "edgeIntensity", default=1) / 5 + 0.4) * _edge_lines(t, max(0.5, _n(d, "edgeThickness", default=2) / 2))), t.filtered("posterize", steps=max(2, 3 + int(_n(d, "posterization", "posterize", default=2)) * 2))))
_simple("cutout", lambda s, d, t: (t.filtered("median", radius=3 + _n(d, "edgeSimplicity", default=4)), t.filtered("posterize", steps=max(2, int(_n(d, "numberOfLevels", default=4))))))
_simple("paletteKnife", lambda s, d, t: t.filtered("oil_painting", size=min(12, max(1, round(_n(d, "strokeSize", default=25) / 4))), coarseness=60))
_simple("watercolor", lambda s, d, t: (t.filtered("median", radius=max(1, (15 - _n(d, "brushDetail", default=9)) / 2)), _with_light(t, 1 - 0.5 * _edge_lines(t, 1.2))))
_simple("filmGrain", lambda s, d, t: t.filtered("add_noise", amount=min(100, _n(d, "grain", "grainSize", default=4) * 2), color=0, even=False))
_simple("grain green", lambda s, d, t: t.filtered("add_noise", amount=min(100, _n(d, "intensity", default=40) / 2), color=100, even=False))
_simple("neonGlow", lambda s, d, t: _two_colors(s, t, _grey_of(t), None))
_simple("plasticWrap", lambda s, d, t: _plastic(s, d, t))
_simple("sponge", lambda s, d, t: _with_light(t, 1 + 0.3 * _strokes((t.height, t.width), 3, 0)))
_simple("spatter", lambda s, d, t: t.filtered("frosted_glass", radius=min(200, _n(d, "sprayRadius", default=10)), seed=1))
_simple("diffuseGlow", lambda s, d, t: _glowing(s, d, t))
_simple("glowingEdges", lambda s, d, t: _glowing_edges(d, t))


def _plastic(s, d, t):
    light = raster.blurred(_grey_of(t), *(max(1.0, _n(d, "smoothness", default=7)),) * 2)
    shine = np.clip(_lit(light, 12) - 1, 0, 1) * _n(d, "highlightStrength", default=15) / 12
    t.change(lambda f, rows: np.concatenate([1 - (1 - f[..., :3]) * (1 - np.clip(shine[rows], 0, 1)[..., None]), f[..., 3:]], -1))


def _glowing(s, d, t):
    light = _grey_of(t)
    share = np.clip(raster.blurred(np.clip(light * 2 - 1 + _n(d, "glowAmount", default=10) / 20, 0, 1), 6, 6) * 1.3, 0, 1)
    color = np.asarray(s.g.ctx["background"][:3], np.float32)
    t.change(lambda f, rows: np.concatenate([1 - (1 - f[..., :3]) * (1 - color * share[rows][..., None]), f[..., 3:]], -1))


def _glowing_edges(d, t):
    K.edges(t, 0.6 + _n(d, "edgeBrightness", default=6) / 10)
    if _n(d, "edgeWidth", default=2) > 1:
        t.filtered("morphology", mode="dilate", radius=_n(d, "edgeWidth", default=2) / 2, shape="round")


def _sketch(name: str, share: Callable) -> None:
    _simple(name, lambda s, d, t: _two_colors(s, t, share(d, t)))


def _soft_step(v: np.ndarray, at: float, sharp: float) -> np.ndarray:
    return np.clip((v - at) * sharp + 0.5, 0, 1)


_sketch("basRelief", lambda d, t: 1 - np.clip(_lit(raster.blurred(_grey_of(t), *(max(0.5, _n(d, "smoothness", default=3)),) * 2), 6) - 0.5, 0, 1))
_sketch("notePaper", lambda d, t: 1 - np.clip(_lit(_soft_step(raster.blurred(_grey_of(t), 1.5, 1.5), _n(d, "imageBalance", default=25) / 50, 4), 1.2) - 0.3 + 0.06 * _strokes((t.height, t.width), 2, 0), 0, 1))
_sketch("plaster", lambda d, t: np.clip(_lit(_soft_step(raster.blurred(_grey_of(t), 3, 3), _n(d, "imageBalance", default=20) / 50, 3), 4) - 0.4, 0, 1))
_sketch("stamp", lambda d, t: 1 - _soft_step(raster.blurred(_grey_of(t), *(max(0.5, _n(d, "smoothness", default=5) / 3),) * 2), _n(d, "lightDarkBalance", "lightDark", default=25) / 50, 20))
_sketch("tornEdges", lambda d, t: 1 - _soft_step(raster.blurred(_grey_of(t), 1.5, 1.5) + 0.06 * _strokes((t.height, t.width), 2, 0), _n(d, "imageBalance", default=25) / 50, 12))
_sketch("photocopy", lambda d, t: np.clip((raster.blurred(_grey_of(t), 4, 4) - _grey_of(t)) * _n(d, "darkness", default=8) * 1.5, 0, 1))
_sketch("graphicPen", lambda d, t: (_strokes((t.height, t.width), _n(d, "strokeLength", default=15), 45) * 0.5 + 0.5 > _grey_of(t) + 0.5 - _n(d, "lightDarkBalance", "lightDark", default=50) / 100).astype(np.float32))
_sketch("charcoal", lambda d, t: np.clip(_edge_lines(t, 1.5) * 1.2 + np.clip(0.5 - _grey_of(t), 0, 1) * (1 + _strokes((t.height, t.width), 12, 45)), 0, 1))
_sketch("chalkCharcoal", lambda d, t: np.clip(1 - _grey_of(t) + 0.3 * _strokes((t.height, t.width), 14, 45), 0, 1))
_sketch("conteCrayon", lambda d, t: np.clip(1 - _grey_of(t) * (1 + 0.15 * _strokes((t.height, t.width), 2, 0)), 0, 1))
_sketch("reticulation", lambda d, t: (np.random.default_rng(1).random((t.height, t.width)) * 0.8 + 0.1 > raster.blurred(_grey_of(t), 1, 1)).astype(np.float32))
_sketch("halftoneScreen", lambda d, t: _screened(d, t))
_simple("waterPaper", lambda s, d, t: (t.filtered("blur", radius=_n(d, "fiberLength", default=15) / 6), _with_light(t, 1 + 0.15 * _strokes((t.height, t.width), _n(d, "fiberLength", default=15), 0) + 0.15 * _strokes((t.height, t.width), 15, 90, 3))))


def _screened(d, t):
    size = max(2.0, _n(d, "halftoneSize", "size", default=1) * 4)
    y, x = np.mgrid[0:t.height, 0:t.width]
    kind = said(settings(d, "screenType", "patternType"), "dot")
    wave = np.sin(y * 2 * math.pi / size) if kind in ("line", "screenLine") else np.sin(np.hypot(x - t.width / 2, y - t.height / 2) * 2 * math.pi / size) if kind in ("circle", "screenCircle") else np.sin(x * math.pi / size) * np.sin(y * math.pi / size) * 2
    return np.clip((wave * 0.5 + 0.5 - _grey_of(t)) * (1 + _n(d, "center", "contrast", default=5)) + 0.5, 0, 1)


def _chrome(s, d, t):
    light = raster.blurred(_grey_of(t), *(max(1.0, 12 - _n(d, "smoothness", default=7)),) * 2)
    made = 0.5 + 0.5 * np.sin(light * math.pi * (4 + _n(d, "detail", default=4)))
    t.change(lambda f, rows: np.concatenate([np.repeat(made[rows][..., None], 3, -1), f[..., 3:]], -1))


_simple("chrome", _chrome)
_simple("texturizer", lambda s, d, t: K.canvas(t, 0, max(1, _n(d, "relief", default=4))))
_simple("craquelure", lambda s, d, t: _cracked(d, t))
_simple("mosaicTiles", lambda s, d, t: _with_light(t, _lit(_squares(t, max(4, int(_n(d, "tileSize", default=12)))), 1) * (0.55 + 0.45 * (_squares(t, max(4, int(_n(d, "tileSize", default=12)))) > 0))))
_simple("patchwork", lambda s, d, t: (t.filtered("pixelate", size=max(2, 4 + int(_n(d, "squareSize", default=4)) * 2)), _with_light(t, _lit(_squares(t, 4 + int(_n(d, "squareSize", default=4)) * 2), 1))))
_simple("stainedGlass", lambda s, d, t: _glass(s, d, t))


def _squares(t, size: int) -> np.ndarray:
    y, x = np.mgrid[0:t.height, 0:t.width]
    return np.minimum(np.minimum(x % size, size - 1 - x % size), np.minimum(y % size, size - 1 - y % size)).clip(0, 2).astype(np.float32) / 2


def _cracked(d, t):
    size = max(4.0, _n(d, "crackSpacing", default=15))
    t_ = Layer(t.image, "", whole(np.ones((t.height, t.width, 4), np.float32) * np.append(np.random.default_rng(1).random((t.height, t.width, 1)), np.ones((t.height, t.width, 1)), -1)[..., [0, 0, 0, 1]], np.uint8))
    cells = raster.grey(t_.made_by("crystalize", size=size * 2, seed=3))
    down, across = np.gradient(cells)
    _with_light(t, 1 - np.clip(raster.blurred(np.clip(np.hypot(down, across) * 8, 0, 1), 0.7, 0.7) * 0.8, 0, 0.8))


def _glass(s, d, t):
    before = t.read()
    t.filtered("crystalize", size=max(2, 2 * _n(d, "cellSize", default=10)), seed=1)
    made = t.read()
    down, across = np.gradient(raster.grey(made))
    lines = np.clip(raster.blurred((np.hypot(down, across) > 0.004).astype(np.float32), *(max(0.3, _n(d, "borderThickness", default=4) / 4),) * 2) * 3, 0, 1)[..., None]
    color = np.asarray(s.g.ctx["foreground"][:3], np.float32)
    t.put(np.concatenate([made[..., :3] * (1 - lines) + color * lines, before[..., 3:]], -1).astype(np.float32))


@does("filterGallery galleryEffects GEfc")
def _gallery(s: Studio, d: dict):
    for one in d.get("GEfs", d.get("effects")) or [d]:
        kind = one.get("GEfk", settings(one, "GEfk", "galleryEffect", "kind"))
        s.play(_GALLERY.get(said(kind) or str(kind), said(kind)), one)


_GALLERY = {"CntC": "conteCrayon", "PntD": "paintDaubs"}
