from __future__ import annotations

import math
from typing import Callable

import numpy as np

from core.skin_maker import plugin_api as api
from core.skin_maker.effects import widened
from core.skin_maker.scripts import kernels as K
from core.skin_maker.scripts import raster
from core.skin_maker.scripts.gimp import PROCS, Array, Color, Gimp, Missing, Proc, mode_name, proc
from core.skin_maker.scripts.raster import Group, Image, Layer, ScriptError, floats, painted, whole

OPS: dict = {}


def op(names: str, settings: str = "") -> Callable:
    start = {}
    for one in settings.split():
        key, _, value = one.partition("=")
        try:
            start[key] = float(value)
        except ValueError:
            start[key] = value

    def keep(fn):
        for name in names.split():
            OPS[name] = fn, start
        return fn
    return keep


def run_op(g: Gimp, d, name: str, given: dict) -> None:
    found = OPS.get(name if ":" in name else "gegl:" + name)
    if found is None:
        raise Missing(f"The script uses GIMP’s filter “{name}”, which isn’t available here.")
    fn, start = found
    values = {**start, **{str(k).replace("_", "-"): v for k, v in given.items()}}
    for key, value in values.items():
        if isinstance(start.get(key), float) and not isinstance(value, str) and value is not None:
            values[key] = float(value)
    fn(g, d, values)


def distance(mask: np.ndarray) -> np.ndarray:
    h, w = mask.shape
    less = max(1, math.ceil(max(h, w) / 1024))
    small = np.pad(mask[::less, ::less], 1)
    up = np.zeros(small.shape, np.float32)
    for y in range(1, small.shape[0]):
        up[y] = np.where(small[y], up[y - 1] + 1, 0)
    down = np.zeros(small.shape, np.float32)
    for y in range(small.shape[0] - 2, -1, -1):
        down[y] = np.where(small[y], down[y + 1] + 1, 0)
    near = np.minimum(up, down) ** 2
    x = np.arange(small.shape[1], dtype=np.float32)
    apart = (x[:, None] - x[None]) ** 2
    out = np.stack([(near[y][None] + apart).min(1) for y in range(small.shape[0])])
    out = np.sqrt(out)[1:-1, 1:-1] * less
    if less > 1:
        out = np.maximum(0, floats(raster.resized(whole(out / 65535, np.uint16), w, h, "linear")) * 65535)
    return out * mask


def _color(g, v, default=(0, 0, 0, 1)) -> tuple:
    return tuple(g.color(v)) if v not in (None, "") else default


def _edge(v) -> str:
    v = {0: "smear", 1: "wrap", 2: "none"}.get(int(v), "smear") if isinstance(v, (int, float)) else str(v)
    return {"clamp": "smear", "loop": "wrap", "black": "none", "background": "none", "nearest": "smear"}.get(v, v)


_CHANNELS = "vrgbal"


@proc("gimp-drawable-brightness-contrast", "D brightness:n contrast:n")
def _brightness(g, d, brightness, contrast):
    if d.px.ndim == 2:
        slope = math.tan((contrast + 1) * math.pi / 4)
        K.through_table(d, lambda v: ((v * (1 + brightness) if brightness < 0 else v + (1 - v) * brightness) - 0.5) * slope + 0.5, "v")
        return
    slope, half = math.tan((min(0.9999, contrast) + 1) * math.pi / 4), brightness / 2
    K.through_table(d, lambda v: ((v * (1 + half) if half < 0 else v + (1 - v) * half) - 0.5) * slope + 0.5, "v")


@proc("gimp-brightness-contrast", "D brightness:n contrast:n")
def _brightness_old(g, d, brightness, contrast):
    _brightness(g, d, brightness / 127, contrast / 127)


@proc("gimp-drawable-levels", "D channel:i low:n high:n clamp-in:b gamma:n out-low:n out-high:n clamp-out:b=0")
def _levels(g, d, channel, low, high, _clamp, gamma, out_low, out_high, _clamp_out):
    K.through_table(d, K.levels(low, high, gamma, out_low, out_high), _CHANNELS[channel])


@proc("gimp-levels", "D channel:i low:n high:n gamma:n out-low:n out-high:n")
def _levels_old(g, d, channel, low, high, gamma, out_low, out_high):
    K.through_table(d, K.levels(low / 255, high / 255, gamma, out_low / 255, out_high / 255), _CHANNELS[channel])


@proc("gimp-drawable-levels-stretch gimp-levels-stretch gimp-levels-auto", "D")
def _levels_auto(g, d):
    K.stretched(d, "auto", 0.006)


@proc("gimp-drawable-curves-spline", "D channel:i points:A")
def _curves(g, d, channel, points):
    K.through_table(d, K.curve(list(zip(points[::2], points[1::2]))), _CHANNELS[channel])


@proc("gimp-curves-spline", "D channel:i points:A")
def _curves_old(g, d, channel, points):
    _curves(g, d, channel, [p / 255 for p in points])


@proc("gimp-drawable-curves-explicit", "D channel:i values:A")
def _explicit(g, d, channel, values):
    K.through_table(d, lambda v: np.interp(v, np.linspace(0, 1, len(values)), values), _CHANNELS[channel])


@proc("gimp-curves-explicit", "D channel:i values:A")
def _explicit_old(g, d, channel, values):
    _explicit(g, d, channel, [v / 255 for v in values])


@proc("gimp-drawable-desaturate gimp-desaturate-full", "D way:i=0")
def _desaturate(g, d, way):
    K.desaturated(d, ("lightness", "luma", "average", "luminance", "value")[way % 5])


@proc("gimp-desaturate", "D")
def _desaturate_old(g, d):
    K.desaturated(d, "lightness")


@proc("gimp-drawable-invert gimp-invert", "D linear:b=0")
def _invert(g, d, linear):
    d.change(lambda f, rows: np.concatenate([K.from_linear(1 - K.to_linear(f[..., :3])) if linear else 1 - f[..., :3], f[..., 3:]], -1))


@proc("gimp-drawable-equalize gimp-equalize", "D mask-only:b=0")
def _equalize(g, d, _only):
    d.filtered("equalize")


@proc("gimp-drawable-posterize gimp-posterize", "D levels:i")
def _posterize(g, d, levels):
    n = max(2, levels) - 1
    K.through_table(d, lambda v: np.round(v * n) / n, "v")


@proc("gimp-drawable-threshold", "D channel:i low:n high:n=1")
def _threshold(g, d, channel, low, high):
    K.threshold(d, low, high, "v" if channel in (0, 5) else _CHANNELS[channel])


@proc("gimp-threshold", "D low:n high:n=255")
def _threshold_old(g, d, low, high):
    K.threshold(d, low / 255, high / 255)


@proc("gimp-drawable-hue-saturation gimp-hue-saturation", "D range:i hue:n lightness:n saturation:n overlap:n=0")
def _hue_saturation(g, d, which, hue, lightness, saturation, overlap):
    K.hue_saturation(d, ("all", "reds", "yellows", "greens", "cyans", "blues", "magentas")[which % 7], hue, lightness, saturation, overlap)


@proc("gimp-drawable-colorize-hsl gimp-colorize", "D hue:n saturation:n lightness:n")
def _colorize(g, d, hue, saturation, lightness):
    K.colorized(d, hue, saturation, lightness)


@proc("gimp-drawable-color-balance gimp-color-balance", "D mode:i keep:b cyan-red:n magenta-green:n yellow-blue:n")
def _balance(g, d, mode, keep, red, green, blue):
    tone = ("shadows", "midtones", "highlights")[mode % 3]
    d.filtered("color_balance", keep=keep, **{f"{tone}_r": int(red), f"{tone}_g": int(green), f"{tone}_b": int(blue)})


@proc("gimp-drawable-shadows-highlights", "D shadows:n highlights:n whitepoint:n=0 radius:n=100 compress:n=50 a:n=100 b:n=50")
def _shadows(g, d, shadows, highlights, _white, radius, _compress, _a, _b):
    d.filtered("shadows_highlights", shadows=int(shadows), highlights=int(-highlights), radius=min(250, max(1, radius)))


@proc("gimp-drawable-histogram", "D channel:i start:n end:n")
def _histogram(g, d, channel, start, end):
    return K.histogram(d, _CHANNELS[channel], start, end)


@proc("gimp-histogram", "D channel:i start:i end:i")
def _histogram_old(g, d, channel, start, end):
    return K.histogram(d, _CHANNELS[channel], start / 255, end / 255)


@proc("gimp-drawable-extract-component", "D component:i invert:b=0 linear:b=0")
def _extract(g, d, component, invert, _linear):
    def make(f, _rows):
        hsv = api.to_hsv(f) if 3 <= component <= 5 else None
        v = f[..., component] if component < 3 else hsv[..., component - 3] if component <= 5 else raster.grey(f) if component < 20 else f[..., 3]
        f[..., :3] = (1 - v if invert else v)[..., None]
        return f
    d.change(make)


@op("gegl:gaussian-blur", "std-dev-x=1.5 std-dev-y=1.5")
def _gauss(g, d, v):
    K.gauss(d, v["std-dev-x"], v["std-dev-y"], _edge(v.get("abyss-policy", "smear")))


@proc("plug-in-gauss", "R I D horizontal:n vertical:n method:i=0")
def _plug_gauss(g, image, d, x, y, _method):
    K.gauss(d, K.deviation(x / 2) if x else 0, K.deviation(y / 2) if y else 0)


@proc("plug-in-gauss-iir2 plug-in-gauss-rle2", "R I D horizontal:n vertical:n")
def _gauss_2(g, image, d, x, y):
    _plug_gauss(g, image, d, x, y, 0)


@proc("plug-in-gauss-iir plug-in-gauss-rle", "R I D radius:n horizontal:b vertical:b")
def _gauss_1(g, image, d, radius, across, down):
    _plug_gauss(g, image, d, radius if across else 0, radius if down else 0, 0)


@proc("plug-in-sel-gauss", "R I D radius:n most:n")
def _sel_gauss(g, image, d, radius, most):
    K.selective_gauss(d, radius, most / 255)


@op("gegl:gaussian-blur-selective", "blur-radius=5 max-delta=0.2")
def _sel_gauss_op(g, d, v):
    K.selective_gauss(d, v["blur-radius"], v["max-delta"])


@proc("plug-in-blur", "R I D")
def _blur(g, image, d):
    K.neighbours(d, np.ones((3, 3)), 9, alpha=True)


@op("gegl:box-blur", "radius=4")
def _box(g, d, v):
    d.filtered("box_blur", radius=min(250, v["radius"]))


@op("gegl:median-blur", "radius=3 percentile=50 alpha-percentile=50")
def _median(g, d, v):
    d.filtered("median", radius=min(100, abs(v["radius"])), share=int(v["percentile"]))


@proc("plug-in-despeckle", "R I D radius:n type:i=1 black:n=-1 white:n=256")
def _despeckle(g, image, d, radius, _kind, _black, _white):
    d.filtered("median", radius=min(100, max(1, radius)), share=50)


@proc("plug-in-mblur", "R I D type:i length:n angle:n x:n=-1 y:n=-1")
def _mblur(g, image, d, kind, length, angle, x, y):
    K.motion(d, ("linear", "radial", "zoom")[kind % 3], length, angle, None if x < 0 else (x, y))


@proc("plug-in-mblur-inward", "R I D type:i length:n angle:n x:n=-1 y:n=-1")
def _mblur_in(g, image, d, kind, length, angle, x, y):
    _mblur(g, image, d, kind, length, angle, x, y)


@op("gegl:motion-blur-linear", "length=10 angle=0")
def _motion_linear(g, d, v):
    K.motion(d, "linear", v["length"], v["angle"])


@op("gegl:motion-blur-circular", "center-x=0.5 center-y=0.5 angle=5")
def _motion_round(g, d, v):
    K.motion(d, "radial", 0, v["angle"], (v["center-x"] * d.width, v["center-y"] * d.height))


@op("gegl:motion-blur-zoom", "center-x=0.5 center-y=0.5 factor=0.1")
def _motion_zoom(g, d, v):
    K.motion(d, "zoom", v["factor"] * 256, 0, (v["center-x"] * d.width, v["center-y"] * d.height))


@op("gegl:unsharp-mask", "std-dev=3 scale=0.5 threshold=0")
def _unsharp(g, d, v):
    d.filtered("sharpen", amount=int(min(500, v["scale"] * 100)), radius=min(100, max(0.1, v["std-dev"])), threshold=int(v["threshold"] * 255))


@proc("plug-in-unsharp-mask", "R I D radius:n amount:n threshold:n=0")
def _plug_unsharp(g, image, d, radius, amount, threshold):
    d.filtered("sharpen", amount=int(min(500, amount * 100)), radius=min(100, max(0.1, radius)), threshold=int(min(255, threshold)))


@proc("plug-in-sharpen", "R I D percent:n")
def _sharpen(g, image, d, percent):
    share = min(99, max(1, percent)) / 100
    K.neighbours(d, np.array([[-1, -1, -1], [-1, 8 / share, -1], [-1, -1, -1]]), 8 / share - 8)


@op("gegl:pixelize", "size-x=16 size-y=16")
def _pixelize_op(g, d, v):
    K.mosaic_blocks(d, v["size-x"], v["size-y"])


@proc("plug-in-pixelize", "R I D width:n")
def _pixelize(g, image, d, width):
    K.mosaic_blocks(d, width, width)


@proc("plug-in-pixelize2", "R I D width:n height:n")
def _pixelize_2(g, image, d, width, height):
    K.mosaic_blocks(d, width, height)


@op("gegl:noise-reduction gegl:mean-curvature-blur gegl:snn-mean gegl:bilateral-filter", "iterations=4")
def _denoise(g, d, v):
    d.filtered("surface_blur", radius=min(50, max(2, float(v.get("iterations", 4)))), threshold=12)


@op("gegl:high-pass", "std-dev=4 contrast=1")
def _high_pass(g, d, v):
    d.filtered("high_pass", radius=min(250, max(0.1, v["std-dev"])))


@proc("plug-in-nlfilt", "R I D alpha:n radius:n filter:i")
def _nlfilt(g, image, d, _alpha, radius, _kind):
    d.filtered("median", radius=max(1, radius * 2), share=50)


@proc("plug-in-antialias", "R I D")
def _antialias(g, image, d):
    K.smoothed_corners(d)


@op("gegl:antialias")
def _antialias_op(g, d, v):
    K.smoothed_corners(d)


@proc("plug-in-deinterlace", "R I D even:i=1")
def _deinterlace(g, image, d, even):
    K.deinterlaced(d, bool(even))


@proc("plug-in-destripe", "R I D width:i=36 histogram:b=0")
def _destripe(g, image, d, width, _histogram):
    f = K.all_of(d)
    lines = f.mean(0, keepdims=True)
    soft = np.stack([raster.blurred(lines[..., i], width / 4, 0) for i in range(4)], -1)
    f[..., :3] = np.clip(f[..., :3] + (soft - lines)[..., :3], 0, 1)
    d.put(f)


def _seed(g, v) -> int:
    return int(v) & 0xffffffff


@proc("plug-in-rgb-noise plug-in-noisify", "R I D independent:b correlated-or-red:n a:n=0 b:n=0 c:n=-1 d:n=-1")
def _rgb_noise(g, image, d, independent, *numbers):
    pass


def _noisify(g, image, d, independent, red, green, blue, alpha):
    K.noise_rgb(d, (red, green, blue, alpha), not independent, False, 1)


PROCS["plug-in-noisify"] = Proc("plug-in-noisify", _noisify, "R I D independent:b red:n green:n blue:n=0 alpha:n=0")
PROCS["plug-in-rgb-noise"] = Proc("plug-in-rgb-noise", lambda g, image, d, independent, correlated, *amounts: K.noise_rgb(d, tuple(amounts), not independent, correlated, 1),
                                  "R I D independent:b correlated:b red:n green:n blue:n=0 alpha:n=0")


@op("gegl:noise-rgb", "independent=1 correlated=0 linear=1 gaussian=1 red=0.2 green=0.2 blue=0.2 alpha=0 seed=0")
def _noise_rgb_op(g, d, v):
    K.noise_rgb(d, (v["red"], v["green"], v["blue"], v["alpha"]), not v["independent"], bool(v["correlated"]), _seed(g, v["seed"]), bool(v["gaussian"]))


@proc("plug-in-hsv-noise plug-in-scatter-hsv", "R I D hold:i hue:n saturation:n value:n")
def _hsv_noise(g, image, d, hold, hue, saturation, value):
    K.noise_hsv(d, hold, hue, saturation if saturation <= 1 else saturation / 255, value if value <= 1 else value / 255, 1)


@op("gegl:noise-hsv", "holdness=2 hue-distance=3 saturation-distance=0.04 value-distance=0.04 seed=0")
def _noise_hsv_op(g, d, v):
    K.noise_hsv(d, int(v["holdness"]), v["hue-distance"], v["saturation-distance"], v["value-distance"], _seed(g, v["seed"]))


@proc("plug-in-randomize-hurl", "R I D share:n repeat:n=1 randomize:b=0 seed:n=0")
def _hurl(g, image, d, share, repeat, _randomize, seed):
    K.noise_random(d, "hurl", share, repeat, _seed(g, seed))


@proc("plug-in-randomize-pick", "R I D share:n repeat:n=1 randomize:b=0 seed:n=0")
def _pick(g, image, d, share, repeat, _randomize, seed):
    K.noise_random(d, "pick", share, repeat, _seed(g, seed))


@proc("plug-in-randomize-slur", "R I D share:n repeat:n=1 randomize:b=0 seed:n=0")
def _slur(g, image, d, share, repeat, _randomize, seed):
    K.noise_random(d, "slur", share, repeat, _seed(g, seed))


for _way in ("hurl", "pick", "slur"):
    OPS[f"gegl:noise-{_way}"] = (lambda g, d, v, way=_way: K.noise_random(d, way, v["pct-random"], v["repeat"], _seed(g, v["seed"]))), {"pct-random": 50.0, "repeat": 1.0, "seed": 0.0}


@proc("plug-in-spread", "R I D across:n down:n")
def _spread(g, image, d, across, down):
    K.spread(d, across, down, 1)


@op("gegl:noise-spread", "amount-x=5 amount-y=5 seed=0")
def _spread_op(g, d, v):
    K.spread(d, v["amount-x"], v["amount-y"], _seed(g, v["seed"]))


@proc("plug-in-solid-noise", "R I D tileable:b turbulent:b seed:n detail:i=1 x:n=4 y:n=4")
def _solid(g, image, d, tileable, turbulent, seed, detail, x, y):
    K.solid_noise(d, tileable, turbulent, _seed(g, seed), min(15, detail), x, y)


@op("gegl:noise-solid", "x-size=4 y-size=4 detail=1 tileable=0 turbulent=0 seed=0")
def _solid_op(g, d, v):
    K.solid_noise(d, bool(v["tileable"]), bool(v["turbulent"]), _seed(g, v["seed"]), int(v["detail"]), v["x-size"], v["y-size"])


@proc("plug-in-plasma", "R I D seed:n turbulence:n")
def _plasma(g, image, d, seed, turbulence):
    K.plasma(d, _seed(g, seed), turbulence)


@op("gegl:plasma", "turbulence=1 seed=0")
def _plasma_op(g, d, v):
    K.plasma(d, _seed(g, v["seed"]), v["turbulence"])


@op("gegl:perlin-noise gegl:simplex-noise gegl:cell-noise", "scale=1 iterations=3 seed=0")
def _noise_op(g, d, v):
    K.solid_noise(d, False, False, _seed(g, v["seed"]), int(v["iterations"]), d.width / 64 * v["scale"], d.height / 64 * v["scale"])


@proc("plug-in-edge", "R I D amount:n wrap:i=1 type:i=0")
def _edge_(g, image, d, amount, wrap, kind):
    K.edges(d, amount / 2, {1: "wrap", 2: "smear", 3: "none"}.get(wrap, "smear"), ("sobel", "prewitt", "gradient", "sobel", "sobel", "laplace")[kind % 6])


@op("gegl:edge", "amount=2 algorithm=sobel")
def _edge_op(g, d, v):
    K.edges(d, v["amount"] / 2, _edge(v.get("border-behavior", "smear")), {"gradient": "gradient", "laplace": "laplace", "prewitt": "prewitt"}.get(str(v["algorithm"]), "sobel"))


@proc("plug-in-sobel", "R I D horizontal:b=1 vertical:b=1 keep-sign:b=1")
def _sobel(g, image, d, across, down, keep):
    K.edges(d, 0.5, "smear", "sobel", down, across, keep)


@op("gegl:edge-sobel", "horizontal=1 vertical=1 keep-sign=1")
def _sobel_op(g, d, v):
    K.edges(d, 0.5, "smear", "sobel", bool(v["vertical"]), bool(v["horizontal"]), bool(v["keep-sign"]))


@proc("plug-in-laplace", "R I D")
def _laplace(g, image, d):
    K.edges(d, 1, "smear", "laplace")


@op("gegl:edge-laplace")
def _laplace_op(g, d, v):
    K.edges(d, 1, "smear", "laplace")


@proc("plug-in-dog", "R I D inner:n outer:n normalize:b=1 invert:b=1")
def _dog(g, image, d, inner, outer, normalize, invert):
    K.two_gauss(d, K.deviation(inner), K.deviation(outer), normalize, invert)


@op("gegl:difference-of-gaussians", "radius1=1 radius2=2")
def _dog_op(g, d, v):
    K.two_gauss(d, v["radius1"], v["radius2"], False, False)


@proc("plug-in-neon", "R I D radius:n amount:n")
def _neon(g, image, d, radius, amount):
    K.neon(d, radius, amount)


@op("gegl:edge-neon", "radius=5 amount=0")
def _neon_op(g, d, v):
    K.neon(d, v["radius"], v["amount"])


@proc("plug-in-emboss", "R I D azimuth:n elevation:n depth:i emboss:b=1")
def _emboss(g, image, d, azimuth, elevation, depth, emboss):
    K.emboss(d, azimuth, elevation, depth, not emboss)


@op("gegl:emboss", "type=emboss azimuth=30 elevation=45 depth=20")
def _emboss_op(g, d, v):
    K.emboss(d, v["azimuth"], v["elevation"], v["depth"], v["type"] in ("bumpmap", 1))


@proc("plug-in-bump-map", "R I D map:D azimuth:n elevation:n depth:n x:i=0 y:i=0 water:n=0 ambient:n=0 compensate:b=1 invert:b=0 type:i=0")
def _bump(g, image, d, bumps, azimuth, elevation, depth, x, y, water, ambient, compensate, invert, kind):
    K.bump_map(d, bumps, azimuth, elevation, depth, x, y, water / 255 if water > 1 else water, ambient / 255 if ambient > 1 else ambient, compensate, invert, ("linear", "spherical", "sinusoidal")[kind % 3])


@proc("plug-in-bump-map-tiled", "R I D map:D azimuth:n elevation:n depth:n x:i=0 y:i=0 water:n=0 ambient:n=0 compensate:b=1 invert:b=0 type:i=0")
def _bump_tiled(g, image, d, bumps, azimuth, elevation, depth, x, y, water, ambient, compensate, invert, kind):
    K.bump_map(d, bumps, azimuth, elevation, depth, x, y, water / 255 if water > 1 else water, ambient / 255 if ambient > 1 else ambient, compensate, invert, ("linear", "spherical", "sinusoidal")[kind % 3], True)


@op("gegl:bump-map", "type=linear compensate=1 invert=0 tiled=0 azimuth=135 elevation=45 depth=3 offset-x=0 offset-y=0 waterlevel=0 ambient=0")
def _bump_op(g, d, v):
    K.bump_map(d, v.get("aux") or d, v["azimuth"], v["elevation"], v["depth"], int(v["offset-x"]), int(v["offset-y"]), v["waterlevel"], v["ambient"], bool(v["compensate"]), bool(v["invert"]), str(v["type"]), bool(v["tiled"]))


@proc("plug-in-convmatrix", "R I D matrix:A alpha:b divisor:n offset:n channels:A border:i=0")
def _matrix(g, image, d, matrix, alpha, divisor, offset, channels, border):
    on = [bool(v) for v in channels]
    on = on[1:4] if len(on) >= 5 else (on + [True] * 3)[:3]
    K.neighbours(d, np.array(matrix[:25]).reshape(5, 5), divisor, offset / 255, {0: "smear", 1: "wrap", 2: "none"}.get(border, "smear"), alpha, tuple(on))


@proc("plug-in-lighting", "R I D bump:*=- env:*=- do-bump:b=0 do-env:b=0 bump-type:i=0 light:i=0 color:C=white x:n=0 y:n=0 z:n=1 dx:n=0 dy:n=0 dz:n=0 ambient:n=0.2 diffuse:n=0.5 a:n=0 b:n=0 c:n=0 d:n=0 e:n=0")
def _lighting(g, image, d, bump, _env, do_bump, _do_env, _kind, _light, color, x, y, z, _dx, _dy, _dz, ambient, diffuse, *_rest):
    bump = g.item(bump, "D", False) if do_bump else None
    K.lighting(d, 0.5 + x / 2, 0.5 + y / 2, max(0.1, z), color, ambient, diffuse * 2, bump)


@proc("plug-in-flarefx", "R I D x:n y:n")
def _flare(g, image, d, x, y):
    cx, cy, size = d.width / 2, d.height / 2, d.width

    def make(f, rows):
        gx, gy = K.grid(d, rows)
        rgb = f[..., :3]

        def add(px, py, radius, color, ring=False, power=2.0):
            far = np.hypot(gx - px, gy - py) / max(1, radius)
            value = np.clip(1 - np.abs(far - 1) * 8, 0, 1) if ring else np.clip(1 - far, 0, 1) ** power
            rgb[:] = 1 - (1 - rgb) * (1 - value[..., None] * np.asarray(color, np.float32))
        add(x, y, size * 0.0375, (0.94, 0.94, 0.94), power=0.6)
        add(x, y, size * 0.078, (0.94, 0.94, 0.94))
        add(x, y, size * 0.1625, (0.94, 0.16, 0.16), power=3)
        add(x, y, size * 0.11, (0.3, 0.12, 0.06), True)
        for t, r, color in ((-0.1, 0.027, (0, 0.05, 0.1)), (0.3, 0.01, (0.1, 0.3, 0.2)), (0.5, 0.04, (0.2, 0.15, 0.05)), (0.7, 0.075, (0.15, 0.1, 0.2)), (1.2, 0.1, (0.05, 0.15, 0.1)), (1.6, 0.05, (0.2, 0.1, 0.1))):
            add(cx + (cx - x) * t, cy + (cy - y) * t, size * r, color, power=0.5)
        return f
    d.change(make)


@op("gegl:lens-flare", "pos-x=0.5 pos-y=0.5")
def _flare_op(g, d, v):
    _flare(g, d.image, d, v["pos-x"] * d.width, v["pos-y"] * d.height)


@proc("plug-in-nova", "R I D x:n y:n color:C radius:n spokes:i hue:n=0")
def _nova(g, image, d, x, y, color, radius, spokes, _hue):
    rng = np.random.default_rng(1)
    rays = rng.random(max(1, spokes) + 1)

    def make(f, rows):
        gx, gy = K.grid(d, rows)
        u, v = (gx - x) / max(1, radius), (gy - y) / max(1, radius)
        far = np.hypot(u, v) + 1e-6
        turn = (np.arctan2(u, v) / (2 * math.pi) + 0.51) * spokes
        i = np.floor(turn).astype(int) % max(1, spokes)
        part = turn - np.floor(turn)
        ray = rays[i] * (1 - part) + rays[(i + 1) % max(1, spokes)] * part
        w = 1 / (far + 0.001) * 0.9
        light = np.clip(w, 0, 1)
        shine = np.clip((ray * ray * np.clip(w, 0, None) ** 1)[..., None], 0, 1)
        made = f[..., :3] * (1 - light[..., None]) + np.asarray(color[:3], np.float32) * light[..., None]
        f[..., :3] = np.clip(made + shine * light[..., None], 0, 1)
        return f
    d.change(make)


@op("gegl:supernova", "center-x=0.5 center-y=0.5 radius=20 spokes-count=100 color=#0000ff")
def _nova_op(g, d, v):
    _nova(g, d.image, d, v["center-x"] * d.width, v["center-y"] * d.height, g.color(v["color"]), v["radius"], int(v["spokes-count"]), 0)


@proc("plug-in-sparkle", "R I D lum:n flare:n length:n points:n angle:n density:n=1 transparency:n=0 hue:n=0 saturation:n=0 lightness:n=0 preserve:b=0 inverse:b=0 border:b=0 color:i=0")
def _sparkle(g, image, d, share, flare, length, points, angle, _density, transparency, *_rest):
    K.sparkle(d, share, length, int(points), angle, min(1, flare) * (1 - transparency), 1)


@proc("plug-in-displace", "R I D x:n y:n do-x:b do-y:b map-x:* map-y:* type:i=2")
def _displace(g, image, d, x, y, do_x, do_y, map_x, map_y, kind):
    K.displaced(d, g.item(map_x, "D", False), g.item(map_y, "D", False), x if do_x else 0, y if do_y else 0, {1: "wrap", 2: "smear", 3: "none"}.get(kind, "smear"))


@proc("plug-in-displace-polar", "R I D x:n y:n do-x:b do-y:b map-x:* map-y:* type:i=2")
def _displace_polar(g, image, d, x, y, do_x, do_y, map_x, map_y, kind):
    K.displaced(d, g.item(map_x, "D", False), g.item(map_y, "D", False), x if do_x else 0, y if do_y else 0, {1: "wrap", 2: "smear", 3: "none"}.get(kind, "smear"), True)


@op("gegl:displace", "amount-x=0 amount-y=0 displace-mode=cartesian abyss-policy=clamp")
def _displace_op(g, d, v):
    K.displaced(d, v.get("aux"), v.get("aux2") or v.get("aux"), v["amount-x"], v["amount-y"], _edge(v["abyss-policy"]), str(v["displace-mode"]) == "polar")


@proc("plug-in-waves", "R I D amplitude:n phase:n wavelength:n type:b=0 reflective:b=0")
def _waves(g, image, d, amplitude, phase, wavelength, kind, reflect):
    K.waves(d, amplitude, math.radians(phase), wavelength, reflect, "wrap" if kind else "smear")


@op("gegl:waves", "x=0.5 y=0.5 amplitude=25 period=100 phi=0")
def _waves_op(g, d, v):
    K.waves(d, v["amplitude"], v["phi"] * 2 * math.pi, v["period"])


@proc("plug-in-whirl-pinch", "R I D whirl:n pinch:n radius:n")
def _whirl(g, image, d, whirl, pinch, radius):
    K.whirl_pinch(d, whirl, pinch, radius)


@op("gegl:whirl-pinch", "whirl=90 pinch=0 radius=1")
def _whirl_op(g, d, v):
    K.whirl_pinch(d, v["whirl"], v["pinch"], v["radius"])


@proc("plug-in-ripple", "R I D period:n amplitude:n orientation:i=0 edges:i=0 waveform:i=0 antialias:b=1 tile:b=1")
def _ripple(g, image, d, period, amplitude, way, edges, form, smooth, _tile):
    K.ripple(d, period, amplitude, way == 1, {0: "smear", 1: "wrap", 2: "none"}.get(edges, "smear"), form == 1, smooth)


@op("gegl:ripple", "amplitude=25 period=200 phi=0 angle=0 wave-type=sine")
def _ripple_op(g, d, v):
    turn = math.radians(v["angle"])
    remap = (lambda x, y: (lambda by: (x - math.sin(turn) * by * 0 + by * math.sin(turn), y + by * math.cos(turn)))(
        v["amplitude"] * np.sin(2 * math.pi * ((x * math.cos(turn) - y * math.sin(turn)) / max(0.01, v["period"]) + v["phi"]))))
    K.remapped(d, remap, _edge(v.get("abyss-policy", "smear")))


@proc("plug-in-polar-coords", "R I D circle:n angle:n backwards:b inverse:b polar:b")
def _polar(g, image, d, circle, angle, back, top, to_polar):
    K.polar(d, circle, angle, back, top, to_polar)


@op("gegl:polar-coordinates", "depth=100 angle=0 bw=0 top=1 polar=1")
def _polar_op(g, d, v):
    K.polar(d, v["depth"], v["angle"], bool(v["bw"]), bool(v["top"]), bool(v["polar"]))


@proc("plug-in-lens-distortion", "R I D x:n y:n main:n edge:n rescale:n brighten:n")
def _lens(g, image, d, x, y, main, edge, zoom, brighten):
    K.lens(d, main, edge, zoom, x, y, brighten)


@op("gegl:lens-distortion", "main=0 edge=0 zoom=0 x-shift=0 y-shift=0 brighten=0")
def _lens_op(g, d, v):
    K.lens(d, v["main"], v["edge"], v["zoom"], v["x-shift"], v["y-shift"], v["brighten"])


@proc("plug-in-applylens", "R I D refraction:n keep:b=1 background:b=0 transparent:b=0")
def _apply_lens(g, image, d, refraction, keep, back, clear):
    f = K.all_of(d)
    a, b = d.width / 2, d.height / 2
    c = min(a, b)

    def make(rows):
        x, y = K.grid(d, rows)
        u, v = x - a, y - b
        inside = (u / a) ** 2 + (v / b) ** 2 < 1
        z = np.sqrt(np.maximum(1e-6, (1 - (u / a) ** 2 - (v / b) ** 2))) * c

        def bent(p):
            n = np.arccos(np.clip(p / np.sqrt(p * p + z * z), -1, 1))
            first = math.pi / 2 - n
            second = np.arcsin(np.clip(np.sin(first) / max(1, refraction), -1, 1))
            return p - np.tan(math.pi / 2 - n - second) * z
        made = K.sampled(raster._premul(f), np.where(inside, a + bent(u), x), np.where(inside, b + bent(v), y))
        out = raster._unpremul(made)
        if not keep:
            out[~inside] = (*g.ctx["background"][:3], 1) if back else (0, 0, 0, 0)
        return out
    d.put(K.rows_of(d, make))


@op("gegl:apply-lens", "refraction-index=1.7 keep-surroundings=0")
def _apply_lens_op(g, d, v):
    _apply_lens(g, d.image, d, v["refraction-index"], bool(v["keep-surroundings"]), False, True)


@op("gegl:spherize", "mode=radial angle-of-view=0 curvature=1 amount=1")
def _spherize(g, d, v):
    d.filtered("bulge", amount=int(min(100, max(-200, 60 * v["curvature"] * v["amount"]))), size=1.0)


@proc("plug-in-shift", "R I D amount:n orientation:i=1")
def _shift(g, image, d, amount, way):
    K.shifted(d, amount, way == 1, "wrap", 1)


@op("gegl:shift", "shift=5 direction=horizontal seed=0")
def _shift_op(g, d, v):
    K.shifted(d, v["shift"], str(v["direction"]) == "vertical", "wrap", _seed(g, v["seed"]))


@proc("plug-in-wind", "R I D threshold:n direction:i strength:n algorithm:i=0 edge:i=0")
def _wind(g, image, d, _threshold, way, strength, _algorithm, _edge_kind):
    f = d
    if way in (2, 3):
        raster.Drawable.turned(f, 1)
        d.filtered("wind", strength=min(300, max(1, strength)), to_left=way == 2, seed=1)
        raster.Drawable.turned(f, 3)
    else:
        d.filtered("wind", strength=min(300, max(1, strength)), to_left=way == 0, seed=1)


@op("gegl:wind", "style=wind direction=left edge=leading threshold=10 strength=10 seed=0")
def _wind_op(g, d, v):
    _wind(g, d.image, d, v["threshold"], {"left": 0, "right": 1, "top": 2, "bottom": 3}.get(str(v["direction"]), 0), v["strength"], 0, 0)


@proc("plug-in-curve-bend", "R I D rotation:n smoothing:b=1 antialias:b=1 work:b=0 type:i=0 ux:A=- uy:A=- lx:A=- ly:A=- uval:E=- lval:E=-")
def _curve_bend(g, image, d, _rotation, _smooth, _anti, _work, _kind, ux, uy, lx, ly, *_rest):
    def line(x, y):
        pairs = [(a, b) for a, b in zip(x or (), y or ()) if a >= 0 and b >= 0] or [(0, 0.5), (1, 0.5)]
        curve = K.curve(pairs)
        return lambda t: (0.5 - curve(t)) * d.height
    K.bent(d, line(ux, uy), line(lx, ly))
    return d


@proc("plug-in-vinvert", "R I D")
def _value_invert(g, image, d):
    def make(f, _rows):
        hsv = api.to_hsv(f)
        hsv[..., 2] = 1 - hsv[..., 2]
        return np.concatenate([api.from_hsv(hsv)[..., :3], f[..., 3:]], -1)
    d.change(make)


@op("gegl:value-invert")
def _value_invert_op(g, d, v):
    _value_invert(g, d.image, d)


@proc("plug-in-oilify plug-in-oilify-enhanced", "R I D size:n mode:i=1 a:*=- b:*=- c:*=- d:*=-")
def _oilify(g, image, d, size, *_rest):
    d.filtered("oil_painting", size=int(min(12, max(1, size / 2))), coarseness=60)


@op("gegl:oilify", "mask-radius=4 exponent=8 intensities=128")
def _oilify_op(g, d, v):
    d.filtered("oil_painting", size=int(min(12, max(1, v["mask-radius"]))), coarseness=int(min(100, max(3, v["intensities"] / 2))))


@proc("plug-in-cartoon", "R I D radius:n black:n")
def _cartoon(g, image, d, radius, black):
    K.cartoon(d, radius, black)


@op("gegl:cartoon", "mask-radius=7 pct-black=0.2")
def _cartoon_op(g, d, v):
    K.cartoon(d, v["mask-radius"], v["pct-black"])


@proc("plug-in-photocopy", "R I D radius:n sharpness:n black:n white:n")
def _photocopy(g, image, d, radius, sharpness, black, white):
    K.cartoon(d, radius, black, True, sharpness, white)


@op("gegl:photocopy", "mask-radius=8 sharpness=0.8 black=0.2 white=0.2")
def _photocopy_op(g, d, v):
    K.cartoon(d, v["mask-radius"], v["black"], True, v["sharpness"], v["white"])


@proc("plug-in-softglow", "R I D radius:n brightness:n sharpness:n")
def _softglow(g, image, d, radius, brightness, sharpness):
    K.softglow(d, radius, brightness, sharpness)


@op("gegl:softglow", "glow-radius=10 brightness=0.3 sharpness=0.85")
def _softglow_op(g, d, v):
    K.softglow(d, v["glow-radius"], v["brightness"], v["sharpness"])


@op("gegl:bloom", "threshold=50 softness=25 radius=10 strength=50")
def _bloom(g, d, v):
    f = K.all_of(d)
    light = np.clip((raster.grey(f) - v["threshold"] / 100) / max(0.01, v["softness"] / 100), 0, 1)[..., None] * f[..., :3]
    soft = np.stack([raster.blurred(light[..., i], v["radius"], v["radius"]) for i in range(3)], -1)
    d.put(np.concatenate([np.clip(f[..., :3] + soft * v["strength"] / 50, 0, 1), f[..., 3:]], -1))


@proc("plug-in-cubism", "R I D size:n saturation:n background:i=0")
def _cubism(g, image, d, size, saturation, back):
    K.cubes(d, size, saturation, 1, None if back == 0 else g.ctx["background"])


@op("gegl:cubism", "tile-size=10 tile-saturation=2.5 seed=0")
def _cubism_op(g, d, v):
    K.cubes(d, v["tile-size"], v["tile-saturation"], _seed(g, v["seed"]))


@proc("plug-in-mosaic", "R I D size:n height:n=4 spacing:n=1 neatness:n=0.65 split:b=0 light:n=135 variation:n=0.2 antialias:b=1 average:b=1 type:i=1 smooth:b=1 grout:i=0")
def _mosaic(g, image, d, size, height, spacing, neatness, _split, light, variation, *_rest):
    _mosaic_drawn(d, size, height, spacing, neatness, variation)


def _mosaic_drawn(d, size, height, spacing, neatness, variation):
    from core.skin_maker.effects import _cells
    f = K.all_of(d)
    size = max(4.0, float(size))

    def make(rows):
        x, y = K.grid(d, rows)
        u, v, apart = _mosaic_cells(x, y, size, 1 - min(1, neatness))
        iy, ix = np.clip(v, 0, d.height - 1).astype(int), np.clip(u, 0, d.width - 1).astype(int)
        out = f[iy, ix].copy()
        shade = 1 + (api.random(u, v, 5) - 0.5)[..., None] * variation
        edge = np.clip(apart / max(0.5, spacing), 0, 1)[..., None]
        bevel = np.clip(1 - (apart - spacing) / max(1, height), 0, 1)[..., None] * 0.15
        out[..., :3] = np.clip(out[..., :3] * shade * (1 - bevel), 0, 1) * edge
        return out
    d.put(K.rows_of(d, make))


def _mosaic_cells(x, y, size, loose):
    cx, cy = np.floor(x / size), np.floor(y / size)
    first, second = np.full(x.shape, 1e9, np.float32), np.full(x.shape, 1e9, np.float32)
    u, v = np.zeros_like(x), np.zeros_like(y)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            i, j = cx + dx, cy + dy
            px = (i + 0.5 + (api.random(i, j, 1) - 0.5) * loose) * size
            py = (j + 0.5 + (api.random(i, j, 2) - 0.5) * loose) * size
            far = np.hypot(x - px, y - py)
            closer = far < first
            second = np.where(closer, first, np.minimum(second, far))
            u, v, first = np.where(closer, px, u), np.where(closer, py, v), np.where(closer, far, first)
    return u, v, (second - first) / 2


@op("gegl:mosaic", "tile-size=15 tile-height=4 tile-neatness=0.65 color-variation=0.2 tile-spacing=1")
def _mosaic_op(g, d, v):
    _mosaic_drawn(d, v["tile-size"], v["tile-height"], v["tile-spacing"], v["tile-neatness"], v["color-variation"])


@proc("plug-in-apply-canvas", "R I D direction:i depth:n")
def _canvas(g, image, d, direction, depth):
    K.canvas(d, direction, depth)


@op("gegl:texturize-canvas", "direction=top-right depth=4")
def _canvas_op(g, d, v):
    K.canvas(d, {"top-left": 1, "bottom-left": 2, "bottom-right": 3}.get(str(v["direction"]), 0), v["depth"])


@proc("plug-in-newsprint", "R I D size:n gray:n=100 angle:n=45 spot:i=0 red:n=15 spot2:i=0 green:n=75 spot3:i=0 blue:n=0 spot4:i=0 oversample:i=1")
def _newsprint(g, image, d, size, _grey, angle, spot, red, _a, green, _b, blue, *_rest):
    K.newsprint(d, size, (angle,) if image.mode == "gray" else (red, green, blue), ("round", "line", "diamond", "round", "diamond")[spot % 5])


@op("gegl:newsprint", "color-model=white-on-black pattern=line period=12 angle=45")
def _newsprint_op(g, d, v):
    K.newsprint(d, v["period"], (v["angle"],) if "black" in str(v["color-model"]) else (15, 75, 0), {"line": "line", "diamond": "diamond"}.get(str(v["pattern"]), "round"))


@proc("plug-in-jigsaw", "R I D across:i down:i style:i=0 blend:n=3 lines:n=0.5")
def _jigsaw(g, image, d, across, down, _style, bevel, light):
    K.jigsaw(d, across, down, bevel, light)


@proc("plug-in-van-gogh-lic", "R I D length:n noise:n=2 min:n=-10 max:n=10 light:n=90 density:n=90 speed:n=10 step:n=1 effect:*=- c:i=0 operator:i=0 convolve:i=1")
def _van_gogh(g, image, d, length, *_rest):
    f = raster._premul(K.all_of(d))
    plane = raster.blurred(raster.grey(f), 2, 2)
    gy, gx = np.gradient(plane)
    far = np.hypot(gx, gy) + 1e-6
    ux, uy = -gy / far, gx / far
    steps = int(min(40, max(2, length)))

    def make(rows):
        x, y = K.grid(d, rows)
        total = np.zeros((*x.shape, 4), np.float32)
        for sign in (1, -1):
            px, py = x.copy(), y.copy()
            for _ in range(steps):
                iy, ix = np.clip(py, 0, d.height - 1).astype(int), np.clip(px, 0, d.width - 1).astype(int)
                px, py = px + ux[iy, ix] * sign, py + uy[iy, ix] * sign
                total += f[np.clip(py, 0, d.height - 1).astype(int), np.clip(px, 0, d.width - 1).astype(int)]
        return raster._unpremul(total / (2 * steps))
    d.put(K.rows_of(d, make))


@proc("plug-in-checkerboard", "R I D psychobilly:b size:n")
def _checker(g, image, d, psychobilly, size):
    K.checkerboard(d, size, g.ctx["foreground"], g.ctx["background"], psychobilly)


@op("gegl:checkerboard", "x=16 y=16 color1=black color2=white")
def _checker_op(g, d, v):
    K.checkerboard(d, v["x"], g.color(v["color1"]), g.color(v["color2"]))


@proc("plug-in-grid", "R I D h-width:n h-space:n h-offset:n h-color:C h-opacity:n v-width:n v-space:n v-offset:n v-color:C v-opacity:n i-width:n=0 i-space:n=0 i-offset:n=0 i-color:C=black i-opacity:n=0")
def _grid(g, image, d, hw, hs, ho, hc, ha, vw, vs, vo, vc, va, _iw, _is, _io, ic, ia):
    K.lines(d, (hw, hs, ho, (*hc[:3], ha / 255)), (vw, vs, vo, (*vc[:3], va / 255)), (None, None, None, (*ic[:3], ia / 255)) if ia else None)


@op("gegl:grid", "x=32 y=32 x-offset=0 y-offset=0 line-width=4 line-height=4 line-color=black")
def _grid_op(g, d, v):
    color = g.color(v["line-color"])
    K.lines(d, (v["line-height"], v["y"], v["y-offset"], color), (v["line-width"], v["x"], v["x-offset"], color))


@proc("plug-in-diffraction", "R I D red:n=0.815 green:n=1.221 blue:n=1.123 a:n=0.821 b:n=0.821 c:n=0.974 d:n=0.61 e:n=0.677 f:n=0.636 brightness:n=0.066 scattering:n=37.126 polarization:n=-0.437")
def _diffraction(g, image, d, *numbers):
    K.diffraction(d, list(numbers))


@op("gegl:diffraction-patterns", "brightness=0.066 scattering=37.126 polarization=-0.437")
def _diffraction_op(g, d, v):
    K.diffraction(d, [0.815, 1.221, 1.123, 0.821, 0.821, 0.974, 0.61, 0.677, 0.636, v["brightness"], v["scattering"], v["polarization"]])


@proc("plug-in-sinus", "R I D x:n y:n complexity:n seed:n tiling:b perturb:b colors:i color1:C color2:C alpha1:n alpha2:n blend:i=0 power:n=0")
def _sinus(g, image, d, x, y, complexity, seed, tiling, perturb, colors, one, two, a1, a2, blend, power):
    if colors == 0:
        one, two = (0, 0, 0, 1), (1, 1, 1, 1)
    elif colors == 1:
        one, two = g.ctx["foreground"], g.ctx["background"]
    K.sinus(d, x, y, complexity, _seed(g, seed), tiling, perturb, (*one[:3], a1 if colors else 1), (*two[:3], a2 if colors else 1), blend, power)


@op("gegl:sinus", "x-scale=15 y-scale=15 complexity=1 seed=0 tiling=1 perturbation=1 color1=yellow color2=blue blend-power=0")
def _sinus_op(g, d, v):
    K.sinus(d, v["x-scale"], v["y-scale"], v["complexity"], _seed(g, v["seed"]), bool(v["tiling"]), bool(v["perturbation"]), g.color(v["color1"]), g.color(v["color2"]), 0, v["blend-power"])


@proc("plug-in-maze", "R I D width:i height:i tileable:b=0 algorithm:i=0 seed:n=0 multiple:i=0 offset:i=0")
def _maze(g, image, d, width, height, _tile, _algorithm, seed, *_rest):
    K.maze(d, width, height, _seed(g, seed), g.ctx["foreground"], g.ctx["background"])


@op("gegl:maze", "x=16 y=16 seed=0 fg-color=black bg-color=white")
def _maze_op(g, d, v):
    K.maze(d, int(v["x"]), int(v["y"]), _seed(g, v["seed"]), g.color(v["fg-color"]), g.color(v["bg-color"]))


@proc("plug-in-illusion", "R I D division:i type:i=0")
def _illusion(g, image, d, division, kind):
    f = raster._premul(K.all_of(d))
    cx, cy, half = d.width / 2, d.height / 2, math.hypot(d.width, d.height) / 2

    def make(rows):
        x, y = K.grid(d, rows)
        dx, dy = (x - cx) / max(1, half), (y - cy) / max(1, half)
        turn = np.floor(np.arctan2(dy, dx) * division / math.pi + 1e-6) * math.pi / division + math.pi / (2 * division)
        far = np.hypot(dx, dy)
        u, v = (x - np.cos(turn) * half / 2, y - np.sin(turn) * half / 2) if kind == 0 else (x - np.sin(turn) * half / 2, y - np.cos(turn) * half / 2)
        other = f[np.clip(v, 0, d.height - 1).astype(int), np.clip(u, 0, d.width - 1).astype(int)]
        share = np.clip(far, 0, 1)[..., None]
        return raster._unpremul((1 - share) * f[rows] + share * other)
    d.put(K.rows_of(d, make))


@op("gegl:illusion", "division=8 illusion-type=type1")
def _illusion_op(g, d, v):
    _illusion(g, d.image, d, int(v["division"]), 1 if str(v["illusion-type"]) == "type2" else 0)


@proc("plug-in-fractal-trace", "R I D x1:n x2:n y1:n y2:n depth:i outside:i=0")
def _fractal_trace(g, image, d, x1, x2, y1, y2, depth, outside):
    def way(x, y):
        a, b = x1 + (x2 - x1) * x / d.width, y1 + (y2 - y1) * y / d.height
        u, v = a.copy(), b.copy()
        for _ in range(max(1, min(50, depth))):
            going = u * u + v * v < 4
            u, v = np.where(going, u * u - v * v + a, u), np.where(going, 2 * u * v + b, v)
        return (u - x1) / (x2 - x1) * d.width, (v - y1) / (y2 - y1) * d.height
    K.remapped(d, way, {0: "wrap", 1: "none"}.get(outside, "smear"))


@proc("plug-in-glasstile", "R I D width:n height:n")
def _glass(g, image, d, width, height):
    def way(x, y):
        def one(v, size, shift):
            cell = np.floor(v / size) * size + size / 2
            return cell + (v - cell) * 2
        return one(x, max(2, width), 0), one(y, max(2, height), 0)
    K.remapped(d, way, "smear")


@op("gegl:tile-glass", "tile-width=25 tile-height=25")
def _glass_op(g, d, v):
    _glass(g, d.image, d, v["tile-width"], v["tile-height"])


@proc("plug-in-papertile", "R I D size:n move:n=25 fractional:i=0 wrap:b=0 centering:b=0 background:i=0 color:C=black alpha:i=0")
def _paper(g, image, d, size, move, _fraction, _wrap, _center, back, color, _alpha):
    f = K.all_of(d)
    out = np.zeros_like(f) if back == 0 else 1 - f if back == 1 else np.broadcast_to(np.asarray((g.ctx["foreground"] if back == 3 else g.ctx["background"] if back == 4 else color), np.float32), f.shape).copy()
    rng, size = np.random.default_rng(1), max(2, int(size))
    places = [(y, x) for y in range(0, d.height, size) for x in range(0, d.width, size)]
    rng.shuffle(places)
    most = size * move / 100
    for y, x in places[:100000]:
        turn, far = rng.uniform(0, 2 * math.pi), rng.uniform(0, most)
        ny, nx = int(y + math.sin(turn) * far), int(x + math.cos(turn) * far)
        part = f[y:y + size, x:x + size]
        y0, x0, y1, x1 = max(0, ny), max(0, nx), min(d.height, ny + part.shape[0]), min(d.width, nx + part.shape[1])
        if y1 > y0 and x1 > x0:
            out[y0:y1, x0:x1] = part[y0 - ny:y1 - ny, x0 - nx:x1 - nx]
    d.put(out)


@proc("plug-in-make-seamless", "R I D")
def _seamless(g, image, d):
    K.seamless(d)


@op("gegl:tile-seamless")
def _seamless_op(g, d, v):
    K.seamless(d)


@proc("plug-in-small-tiles", "R I D each:i")
def _small_tiles(g, image, d, each):
    K.tiles(d, each)


@proc("plug-in-tile", "R I D width:i height:i new:b=1")
def _tile(g, image, d, width, height, new):
    f = d._straight()
    made = f[np.arange(height)[:, None] % f.shape[0], np.arange(width)[None] % f.shape[1]].copy()
    if not new:
        image.crop(width, height, 0, 0, False)
        d.px, d.x, d.y = made, 0, 0
        d.touched()
        return None
    other = Image(g.world, width, height, image.bits, image.mode)
    return other, other.insert(Layer(other, d.name, made))


@proc("plug-in-erase-every-other-row plug-in-erase-rows", "R I D rows:i even:i type:i=0")
def _erase_rows(g, image, d, rows, even, kind):
    K.erased_lines(d, rows == 0, even == 0, "erase" if kind == 0 else "fill", g.ctx["background"])


@proc("plug-in-video", "R I D pattern:i additive:b=1 rotated:b=0")
def _video(g, image, d, pattern, additive, turned):
    K.video(d, pattern, additive, turned)


@op("gegl:video-degradation", "pattern=striped additive=1 rotated=0")
def _video_op(g, d, v):
    K.video(d, 1, bool(v["additive"]), bool(v["rotated"]))


@proc("plug-in-engrave", "R I D height:n limit:b=0")
def _engrave(g, image, d, height, limit):
    f = K.all_of(d)
    size = max(2, int(height))
    light = raster.grey(f)
    rows = np.arange(0, d.height, size)
    means = np.add.reduceat(light, rows, 0) / np.diff(np.append(rows, d.height))[:, None]
    at = np.arange(d.height)
    on = (at % size)[:, None] < means[at // size] * (size if not limit else size - 1)
    f[..., :3] = on[..., None]
    d.put(f)


@op("gegl:engrave", "row-height=10 limit=0")
def _engrave_op(g, d, v):
    _engrave(g, d.image, d, v["row-height"], bool(v["limit"]))


@op("gegl:vignette", "shape=circle color=black radius=1.2 softness=0.8 gamma=2 proportion=1 squeeze=0 x=0.5 y=0.5 rotation=0")
def _vignette(g, d, v):
    color = np.asarray(g.color(v["color"]), np.float32)

    def make(f, rows):
        x, y = K.grid(d, rows)
        u, w = (x - v["x"] * d.width) / d.width * 2, (y - v["y"] * d.height) / d.height * 2
        far = np.hypot(u, w) if str(v["shape"]) == "circle" else np.maximum(np.abs(u), np.abs(w)) if str(v["shape"]) == "square" else np.abs(u) + np.abs(w)
        t = np.clip((far - v["radius"] * (1 - v["softness"])) / max(1e-3, v["radius"] * v["softness"]), 0, 1) ** v["gamma"]
        return f * (1 - t[..., None]) + np.concatenate([np.broadcast_to(color[:3], f[..., :3].shape), f[..., 3:]], -1) * t[..., None]
    d.change(make)


@proc("plug-in-colortoalpha", "R I D color:C")
def _to_alpha(g, image, d, color):
    painted(d, np.asarray((*color[:3], 1), np.float32), None, "color_erase")
    d.has_alpha = True


@op("gegl:color-to-alpha", "color=white transparency-threshold=0 opacity-threshold=1")
def _to_alpha_op(g, d, v):
    low, high = v["transparency-threshold"], v["opacity-threshold"]
    color = g.color(v["color"])
    if low <= 0 and high >= 1:
        _to_alpha(g, d.image, d, color)
    else:
        d.filtered("color_to_alpha", color="#%02x%02x%02x" % tuple(round(c * 255) for c in color[:3]), low=int(low * 100), high=int(high * 100))
    d.has_alpha = True


@proc("plug-in-semiflatten", "R I D color:C=-")
def _semiflatten(g, image, d, color=None):
    back = np.asarray((color or g.ctx["background"])[:3], np.float32)
    d.change(lambda f, rows: np.where(f[..., 3:] > 0, np.concatenate([f[..., :3] * f[..., 3:] + back * (1 - f[..., 3:]), np.ones_like(f[..., 3:])], -1), f))


@proc("plug-in-threshold-alpha", "R I D threshold:n")
def _threshold_alpha(g, image, d, threshold):
    level = threshold / 255 if threshold > 1 else threshold
    d.change(lambda f, rows: np.concatenate([f[..., :3], (f[..., 3:] > level).astype(np.float32)], -1))


@proc("plug-in-c-astretch plug-in-autostretch-hsv-dummy", "R I D")
def _stretch(g, image, d):
    K.stretched(d, "channels")


@proc("plug-in-normalize", "R I D")
def _normalize(g, image, d):
    K.stretched(d, "all")


@proc("plug-in-autostretch-hsv", "R I D")
def _stretch_hsv(g, image, d):
    K.stretched(d, "hsv")


@proc("plug-in-color-enhance", "R I D")
def _enhance(g, image, d):
    f = K.all_of(d)
    hsv = api.to_hsv(f)
    some = hsv[..., 1][f[..., 3] > 0]
    low, high = (float(some.min()), float(some.max())) if some.size else (0, 1)
    if high > low:
        hsv[..., 1] = (hsv[..., 1] - low) / (high - low)
    d.put(np.concatenate([api.from_hsv(hsv)[..., :3], f[..., 3:]], -1))


OPS["gegl:stretch-contrast"] = (lambda g, d, v: K.stretched(d, "all" if v.get("keep-colors", 1) else "channels")), {"keep-colors": 1.0}
OPS["gegl:stretch-contrast-hsv"] = (lambda g, d, v: K.stretched(d, "hsv")), {}
OPS["gegl:color-enhance"] = (lambda g, d, v: _enhance(g, d.image, d)), {}
OPS["gegl:invert-gamma"] = OPS["gegl:invert"] = (lambda g, d, v: _invert(g, d, False)), {}
OPS["gegl:invert-linear"] = (lambda g, d, v: _invert(g, d, True)), {}
OPS["gegl:gray"] = (lambda g, d, v: K.desaturated(d, "luminance")), {}
OPS["gegl:sepia"] = (lambda g, d, v: d.filtered("sepia", amount=int(v["scale"] * 100))), {"scale": 1.0}
OPS["gegl:posterize"] = (lambda g, d, v: _posterize(g, d, int(v["levels"]))), {"levels": 8.0}
OPS["gegl:threshold"] = (lambda g, d, v: K.threshold(d, v["value"], v["high"])), {"value": 0.5, "high": 1.0}
OPS["gegl:brightness-contrast"] = (lambda g, d, v: K.through_table(d, lambda t: (t - 0.5) * v["contrast"] + 0.5 + v["brightness"], "v")), {"contrast": 1.0, "brightness": 0.0}
OPS["gegl:levels"] = (lambda g, d, v: K.through_table(d, lambda t: v["out-low"] + (t - v["in-low"]) / max(1e-6, v["in-high"] - v["in-low"]) * (v["out-high"] - v["out-low"]), "v")), {"in-low": 0.0, "in-high": 1.0, "out-low": 0.0, "out-high": 1.0}
OPS["gegl:exposure"] = (lambda g, d, v: d.filtered("exposure", exposure=min(10, max(-10, v["exposure"])))), {"exposure": 0.0, "black-level": 0.0}
OPS["gegl:saturation"] = (lambda g, d, v: d.change(lambda f, rows: np.concatenate([np.clip(raster.grey(f)[..., None] + (f[..., :3] - raster.grey(f)[..., None]) * v["scale"], 0, 1), f[..., 3:]], -1))), {"scale": 1.0}
OPS["gegl:hue-chroma"] = (lambda g, d, v: d.filtered("hue_saturation", hue=int(v["hue"]), saturation=int(min(100, max(-100, v["chroma"]))), lightness=int(min(100, max(-100, v["lightness"]))))), {"hue": 0.0, "chroma": 0.0, "lightness": 0.0}
OPS["gegl:color-temperature"] = (lambda g, d, v: d.filtered("temperature", temperature=int(min(100, max(-100, (v["intended-temperature"] - v["original-temperature"]) / 55))), tint=0)), {"original-temperature": 6500.0, "intended-temperature": 6500.0}
OPS["gegl:shadows-highlights"] = (lambda g, d, v: _shadows(g, d, v["shadows"], v["highlights"], 0, v["radius"], 0, 0, 0)), {"shadows": 0.0, "highlights": 0.0, "radius": 100.0}
OPS["gegl:opacity"] = (lambda g, d, v: d.change(lambda f, rows: np.concatenate([f[..., :3], np.clip(f[..., 3:] * v["value"], 0, 1)], -1))), {"value": 1.0}
OPS["gegl:color"] = (lambda g, d, v: d.change(lambda f, rows: np.broadcast_to(np.asarray(g.color(v["value"]), np.float32), f.shape))), {"value": "black"}
OPS["gegl:color-overlay"] = (lambda g, d, v: d.change(lambda f, rows: np.concatenate([f[..., :3] * (1 - g.color(v["value"])[3]) + np.asarray(g.color(v["value"])[:3], np.float32) * g.color(v["value"])[3], f[..., 3:]], -1))), {"value": "black"}
OPS["gegl:noise-gaussian"] = OPS["gegl:noise-rgb"]


@op("gegl:channel-mixer gegl:mono-mixer", "rr-gain=1 rg-gain=0 rb-gain=0 gr-gain=0 gg-gain=1 gb-gain=0 br-gain=0 bg-gain=0 bb-gain=1 preserve-luminosity=0 red=0.333 green=0.333 blue=0.333")
def _mixer_op(g, d, v):
    _mixed(d, [[v[f"{a}{b}-gain"] for b in "rgb"] for a in "rgb"])


def _mixed(d, matrix):
    m = np.asarray(matrix, np.float32)
    d.change(lambda f, rows: np.concatenate([np.clip(f[..., :3] @ m.T, 0, 1), f[..., 3:]], -1))


OPS["gegl:mono-mixer"] = (lambda g, d, v: _mixed(d, [[v["red"], v["green"], v["blue"]]] * 3)), {"red": 0.333, "green": 0.333, "blue": 0.333}


@proc("plug-in-colors-channel-mixer", "R I D mono:b rr:n rg:n rb:n gr:n gg:n gb:n br:n bg:n bb:n")
def _channel_mixer(g, image, d, mono, *n):
    _mixed(d, [n[:3]] * 3 if mono else [n[:3], n[3:6], n[6:9]])


@proc("plug-in-gradmap", "R I D gradient:*=-")
def _gradmap(g, image, d, gradient=None):
    K.mapped(d, g.gradient(g.name_of(gradient) if gradient else None))


@proc("plug-in-palettemap", "R I D palette:*=-")
def _palettemap(g, image, d, palette=None):
    from core.skin_maker.scripts.gimp import _palette
    colors = [c for _n, c in _palette(g, g.name_of(palette) if palette else g.ctx["palette"])]
    K.mapped(d, lambda t: np.asarray(colors, np.float32)[np.clip((t * len(colors)).astype(int), 0, len(colors) - 1)])


@proc("plug-in-max-rgb", "R I D hold-max:i")
def _max_rgb(g, image, d, hold):
    def make(f, _rows):
        rgb = f[..., :3]
        best = rgb.max(-1, keepdims=True) if hold else rgb.min(-1, keepdims=True)
        f[..., :3] = np.where(rgb == best, rgb, 0)
        return f
    d.change(make)


@proc("plug-in-exchange", "R I D from-red:n from-green:n from-blue:n to-red:n to-green:n to-blue:n red-threshold:n green-threshold:n blue-threshold:n")
def _exchange(g, image, d, *n):
    n = [v if max(n) <= 1 else v / 255 for v in n]

    def make(f, _rows):
        hit = (np.abs(f[..., :3] - np.asarray(n[:3], np.float32)) <= np.asarray(n[6:9], np.float32) + 1e-6).all(-1)
        f[hit, :3] = np.clip(f[hit, :3] - np.asarray(n[:3], np.float32) + np.asarray(n[3:6], np.float32), 0, 1)
        return f
    d.change(make)


@op("gegl:color-exchange", "from-color=white to-color=black red-threshold=0 green-threshold=0 blue-threshold=0")
def _exchange_op(g, d, v):
    _exchange(g, d.image, d, *g.color(v["from-color"])[:3], *g.color(v["to-color"])[:3], v["red-threshold"], v["green-threshold"], v["blue-threshold"])


@proc("plug-in-alienmap2", "R I D r-frequency:n r-angle:n g-frequency:n g-angle:n b-frequency:n b-angle:n rgb:i=0 r:b=1 g:b=1 b:b=1")
def _alien(g, image, d, rf, ra, gf, ga, bf, ba, model, r, g_, b):
    K.rotated_colors(d, {"rgb": model == 0, "frequency": (rf, gf, bf), "angle": (ra, ga, ba), "on": (r, g_, b)})


@op("gegl:alien-map", "color-model=rgb cpn-1-frequency=1 cpn-2-frequency=1 cpn-3-frequency=1 cpn-1-phaseshift=0 cpn-2-phaseshift=0 cpn-3-phaseshift=0 cpn-1-keep=0 cpn-2-keep=0 cpn-3-keep=0")
def _alien_op(g, d, v):
    K.rotated_colors(d, {"rgb": str(v["color-model"]) != "hsl", "frequency": [v[f"cpn-{i}-frequency"] for i in (1, 2, 3)], "angle": [v[f"cpn-{i}-phaseshift"] for i in (1, 2, 3)],
                         "on": [not v[f"cpn-{i}-keep"] for i in (1, 2, 3)]})


@proc("plug-in-retinex", "R I D scale:i count:i mode:i dynamic:n")
def _retinex(g, image, d, scale, count, mode, dynamic):
    K.retinex(d, scale, count, mode, dynamic)


@proc("plug-in-dilate", "R I D a:*=- b:*=- c:*=- d:*=- e:*=- f:*=-")
def _dilate(g, image, d, *_rest):
    K.spread_light(d, "light")


@proc("plug-in-erode", "R I D a:*=- b:*=- c:*=- d:*=- e:*=- f:*=-")
def _erode(g, image, d, *_rest):
    K.spread_light(d, "dark")


@proc("plug-in-vpropagate", "R I D mode:i channel:i=7 rate:n=1 directions:i=15 low:n=0 high:n=255")
def _propagate(g, image, d, mode, _channel, rate, _way, low, high):
    K.spread_light(d, "light" if mode == 0 else "dark", low / 255, high / 255, rate=rate)


@op("gegl:value-propagate", "mode=white lower-threshold=0 upper-threshold=1 rate=1")
def _propagate_op(g, d, v):
    K.spread_light(d, "dark" if str(v["mode"]) == "black" else "light", v["lower-threshold"], v["upper-threshold"], rate=v["rate"])


@proc("plug-in-sample-colorize", "R I D sample:D hold:b=1 original:b=0 subcolors:b=1 smooth:b=1 a:n=0 b:n=255 c:n=1 d:n=0 e:n=255 sample-size:n=5")
def _sample_colorize(g, image, d, sample, *_rest):
    f = K.all_of(sample).reshape(-1, 4)
    f = f[f[:, 3] > 0]
    light = np.clip((raster.grey(f) * 255).astype(int), 0, 255)
    counts = np.bincount(light, minlength=256)
    there = np.flatnonzero(counts)
    means = np.stack([np.bincount(light, f[:, i], 256)[there] / counts[there] for i in range(3)], -1)
    K.mapped(d, lambda t: np.stack([*(np.interp(t * 255, there, means[:, i]) for i in range(3)), np.ones_like(t)], -1).astype(np.float32))


@proc("plug-in-redeye plug-in-red-eye-removal", "R I D threshold:i=50")
def _red_eye(g, image, d, threshold):
    def make(f, _rows):
        r, other = f[..., 0], np.maximum(f[..., 1], f[..., 2])
        f[..., 0] = np.where(r * 0.5133 >= other * (1.3 - threshold / 100), other, r)
        return f
    d.change(make)


@proc("plug-in-autocrop", "R I D=-")
def _autocrop(g, image, d):
    box = _content(image.composed())
    if box:
        image.crop(box[2], box[3], box[0], box[1])


@proc("plug-in-autocrop-layer", "R I D")
def _autocrop_layer(g, image, d):
    box = _content(d._straight())
    if box:
        d.resize(box[2], box[3], -box[0], -box[1])


@proc("plug-in-zealouscrop", "R I D")
def _zealous(g, image, d):
    px = d._straight()
    corner = px[0, 0]
    same = (px == corner).all(-1) if corner[3] else px[..., 3] == 0
    rows, columns = np.flatnonzero(~same.all(1)), np.flatnonzero(~same.all(0))
    if len(rows) and len(columns):
        d.px = np.ascontiguousarray(px[rows][:, columns])
        d.touched()
        image.crop(len(columns), len(rows), 0, 0)


def _content(px: np.ndarray):
    corner = px[0, 0]
    other = px[..., 3] > 0 if corner[3] == 0 else (px != corner).any(-1)
    rows, columns = np.flatnonzero(other.any(1)), np.flatnonzero(other.any(0))
    return (int(columns[0]), int(rows[0]), int(columns[-1] - columns[0] + 1), int(rows[-1] - rows[0] + 1)) if len(rows) else None


_PARTS = {"RGB": ("red", "green", "blue"), "RGBA": ("red", "green", "blue", "alpha"), "HSV": ("hue", "saturation", "value"), "HSL": ("hue", "saturation", "lightness"), "Alpha": ("alpha",),
          "CMY": ("cyan", "magenta", "yellow"), "CMYK": ("cyan", "magenta", "yellow", "black"), "LAB": ("L", "A", "B"), "Red": ("red",), "Green": ("green",), "Blue": ("blue",),
          "YCbCr_ITU_R709": ("luma", "blueness", "redness"), "YCbCr_ITU_R470": ("luma", "blueness", "redness"), "Value": ("value",), "Hue": ("hue",), "Saturation": ("saturation",)}


def _apart(f: np.ndarray, kind: str) -> list:
    rgb = f[..., :3]
    low = kind.split("_")[0].upper()
    if low == "HSV" or kind in ("Hue", "Saturation", "Value"):
        hsv = api.to_hsv(rgb)
        return [hsv[..., i] for i in range(3)] if low == "HSV" else [hsv[..., ("Hue", "Saturation", "Value").index(kind)]]
    if low == "HSL":
        from core.skin_maker.adjustments import _hsl
        return [np.asarray(v) / (360 if i == 0 and np.max(v) > 1 else 1) for i, v in enumerate(_hsl(rgb))]
    if low == "CMY":
        return [1 - rgb[..., i] for i in range(3)]
    if low == "CMYK":
        ink = 1 - rgb
        black = ink.min(-1)
        return [*((ink[..., i] - black) / np.maximum(1e-6, 1 - black) for i in range(3)), black]
    if low == "LAB":
        lab = _lab(rgb)
        return [lab[..., 0] / 100, lab[..., 1] / 255 + 0.5, lab[..., 2] / 255 + 0.5]
    if low == "YCBCR":
        y = raster.grey(rgb)
        return [y, (rgb[..., 2] - y) / 1.8556 + 0.5, (rgb[..., 0] - y) / 1.5748 + 0.5]
    if low == "ALPHA":
        return [f[..., 3]]
    if low in ("RED", "GREEN", "BLUE"):
        return [rgb[..., ("RED", "GREEN", "BLUE").index(low)]]
    return [rgb[..., i] for i in range(3)] + ([f[..., 3]] if low == "RGBA" else [])


def _together(planes: list, kind: str) -> np.ndarray:
    low = kind.split("_")[0].upper()
    if low == "HSV":
        rgb = api.from_hsv(np.stack(planes[:3], -1))
    elif low == "HSL":
        from core.skin_maker.adjustments import _of_hsl
        rgb = np.asarray(_of_hsl(*planes[:3]))
        rgb = np.moveaxis(rgb, 0, -1) if rgb.shape[0] == 3 and rgb.shape[-1] != 3 else rgb
    elif low == "CMY":
        rgb = 1 - np.stack(planes[:3], -1)
    elif low == "CMYK":
        rgb = np.stack([(1 - p) * (1 - planes[3]) for p in planes[:3]], -1)
    elif low == "LAB":
        rgb = _from_lab(np.stack([planes[0] * 100, (planes[1] - 0.5) * 255, (planes[2] - 0.5) * 255], -1))
    elif low == "YCBCR":
        y, cb, cr = planes[:3]
        r, b = y + (cr - 0.5) * 1.5748, y + (cb - 0.5) * 1.8556
        rgb = np.stack([r, (y - 0.2126 * r - 0.0722 * b) / 0.7152, b], -1)
    else:
        rgb = np.stack((planes * 3)[:3], -1)
    alpha = planes[3] if low == "RGBA" and len(planes) > 3 else np.ones(planes[0].shape, np.float32)
    return np.concatenate([np.clip(rgb, 0, 1), alpha[..., None]], -1).astype(np.float32)


_TO_XYZ = np.array([[0.4360747, 0.3850649, 0.1430804], [0.2225045, 0.7168786, 0.0606169], [0.0139322, 0.0971045, 0.7141733]], np.float32)
_WHITE = np.array([0.9642, 1.0, 0.8249], np.float32)


def _lab(rgb: np.ndarray) -> np.ndarray:
    xyz = K.to_linear(rgb) @ _TO_XYZ.T / _WHITE
    f = np.where(xyz > 0.008856, np.cbrt(np.maximum(xyz, 1e-9)), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def _from_lab(lab: np.ndarray) -> np.ndarray:
    y = (lab[..., 0] + 16) / 116
    f = np.stack([y + lab[..., 1] / 500, y, y - lab[..., 2] / 200], -1)
    xyz = np.where(f > 0.206893, f ** 3, (f - 16 / 116) / 7.787) * _WHITE
    return K.from_linear(np.clip(xyz @ np.linalg.inv(_TO_XYZ).T, 0, 1))


@proc("plug-in-decompose plug-in-decompose-registered", "R I D type:s layers:b=1 registration:b=0")
def _decompose(g, image, d, kind, layers, _registration):
    names = _PARTS.get(kind, _PARTS.get(kind.capitalize(), _PARTS["RGB"]))
    planes, made = _apart(K.all_of(d), kind), []
    for name, plane in zip(names, planes):
        px = whole(np.dstack([plane] * 3 + [np.ones_like(plane)]), image.kind)
        if layers and made:
            made[0].insert(Layer(made[0], name, px), len(made[0].root))
        else:
            one = Image(g.world, d.width, d.height, image.bits, "gray")
            one.insert(Layer(one, name, px))
            made.append(one)
    made[0].decomposed = kind, d, image
    return (*made, *([None] * (4 - len(made))))


def _grey_of(d) -> np.ndarray:
    return raster.grey(K.all_of(d))


@proc("plug-in-compose plug-in-drawable-compose", "R I d1:* d2:*=- d3:*=- d4:*=- type:s=RGB")
def _compose(g, image, d1, d2, d3, d4, kind):
    parts = [one for one in (g.item(v, "D", False) for v in (d1, d2, d3, d4)) if one is not None]
    if len(parts) == 1 and len(image.everything()) > 1:
        parts = image.everything()
    made = Image(g.world, parts[0].width, parts[0].height, image.bits)
    made.insert(Layer(made, "Background", whole(_together([_grey_of(one) for one in parts], kind), made.kind)))
    return made


@proc("plug-in-recompose", "R I D")
def _recompose(g, image, d):
    if not hasattr(image, "decomposed"):
        raise ScriptError("This picture was not made by taking another one apart.")
    kind, target, _other = image.decomposed
    target.put(np.concatenate([_together([_grey_of(one) for one in image.everything()], kind)[..., :3], K.all_of(target)[..., 3:]], -1))


@proc("plug-in-guillotine", "R I D=-")
def _guillotine(g, image, d):
    rows = sorted({0, image.height, *(p for w, p in image.guides.values() if w == "h")})
    columns = sorted({0, image.width, *(p for w, p in image.guides.values() if w == "v")})
    made = []
    for top, bottom in zip(rows, rows[1:]):
        for left, right in zip(columns, columns[1:]):
            one = image.copy()
            one.crop(right - left, bottom - top, left, top)
            one.guides = {}
            made.append(one)
    return Array(made)


@proc("plug-in-qbist", "R I D pattern:*=- oversampling:*=-")
def _qbist(g, image, d, *_rest):
    K.sinus(d, 8, 8, 2, 7, False, True, (*g.ctx["foreground"][:3], 1), (*g.ctx["background"][:3], 1), 2)


def _shadow_layer(g, image, layer, x: float, y: float, blur: float, color, opacity: float, grow: float = 0):
    far = math.ceil(3 * blur + grow) + 1
    alpha = floats(layer.px[..., 3]) if layer.px.ndim == 3 else np.ones(layer.px.shape[:2], np.float32)
    chosen = layer.chosen()
    if chosen is not None:
        alpha = alpha * chosen[..., 0]
    alpha = np.pad(alpha, far)
    if grow:
        alpha = np.asarray(widened(alpha * 255, grow)) / 255
    alpha = K.drop_shadow(alpha, blur)
    px = np.empty((*alpha.shape, 4), np.float32)
    px[..., :3], px[..., 3] = np.asarray(color[:3], np.float32), alpha
    made = Layer(image, "Drop Shadow", whole(px, image.kind), layer.x - far + round(x), layer.y - far + round(y), opacity)
    there = image.siblings(layer)
    image.insert(made, there.index(layer) + 1, layer.parent)
    image.active = layer
    return made


@proc("script-fu-drop-shadow", "R=- I D x:n y:n blur:n color:C opacity:n resize:b=1")
def _drop_shadow(g, image, d, x, y, blur, color, opacity, resize):
    made = _shadow_layer(g, image, d if isinstance(d, Layer) else image.active, x, y, blur / 3.5, color, opacity / 100)
    if resize and image.selection is None:
        PROCS["gimp-image-resize-to-layers"].fn(g, image)
    return made


@op("gegl:dropshadow", "x=20 y=20 radius=10 grow-shape=circle grow-radius=0 color=black opacity=0.5")
def _shadow_op(g, d, v):
    f, blur, grow = K.all_of(d), v["radius"], v["grow-radius"]
    alpha = f[..., 3]
    alpha = np.asarray(widened(alpha * 255, grow)) / 255 if grow else alpha
    alpha = K.drop_shadow(alpha, blur)
    dx, dy = round(v["x"]), round(v["y"])
    there = np.zeros_like(alpha)
    y0, x0, y1, x1 = max(0, dy), max(0, dx), min(d.height, d.height + dy), min(d.width, d.width + dx)
    if y1 > y0 and x1 > x0:
        there[y0:y1, x0:x1] = alpha[y0 - dy:y1 - dy, x0 - dx:x1 - dx]
    color = g.color(v["color"])
    under = np.concatenate([np.broadcast_to(np.asarray(color[:3], np.float32), f[..., :3].shape), np.clip(there * v["opacity"] * color[3], 0, 1)[..., None]], -1)
    d.put(api.over(f, under))


@op("gegl:styles", "enableoutline=0 outline=2 outlinecolor=black enableshadow=0 shadowx=10 shadowy=10 shadowradius=10 shadowcolor=black shadowopacity=0.5")
def _styles_op(g, d, v):
    if v["enableshadow"]:
        run_op(g, d, "gegl:dropshadow", {"x": v["shadowx"], "y": v["shadowy"], "radius": v["shadowradius"], "color": v["shadowcolor"], "opacity": v["shadowopacity"]})
    if v["enableoutline"]:
        run_op(g, d, "gegl:dropshadow", {"x": 0, "y": 0, "radius": 0, "grow-radius": v["outline"], "color": v["outlinecolor"], "opacity": 1})


@op("gegl:long-shadow", "angle=45 length=100 color=black")
def _long_shadow(g, d, v):
    f = K.all_of(d)
    turn, steps = math.radians(v["angle"]), int(min(2000, max(1, v["length"])))
    alpha, done = f[..., 3].copy(), 1
    while done < steps:
        by = min(done, steps - done)
        dx, dy = round(math.cos(turn) * by), round(math.sin(turn) * by)
        moved = np.zeros_like(alpha)
        y0, x0, y1, x1 = max(0, dy), max(0, dx), min(d.height, d.height + dy), min(d.width, d.width + dx)
        if y1 > y0 and x1 > x0:
            moved[y0:y1, x0:x1] = alpha[y0 - dy:y1 - dy, x0 - dx:x1 - dx]
        alpha = np.maximum(alpha, moved)
        done += by
    color = np.asarray(g.color(v["color"])[:3], np.float32)
    d.put(api.over(f, np.concatenate([np.broadcast_to(color, f[..., :3].shape), alpha[..., None]], -1)))


@proc("script-fu-tile-blur", "I D radius:n vertical:b=1 horizontal:b=1 type:*=-")
def _tile_blur(g, image, d, radius, down, across, _kind):
    K.gauss(d, K.deviation(radius / 2) if across else 0, K.deviation(radius / 2) if down else 0, "wrap")


@proc("script-fu-round-corners", "I D radius:n shadow:b=0 x:n=8 y:n=8 blur:n=15 background:b=0 copy:b=0")
def _round_corners(g, image, d, radius, shadow, x, y, blur, back, copy):
    image = image.copy() if copy else image
    layer = image.active
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QPainterPath
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, image.width, image.height), radius, radius)
    plane = image.part_of(image.filled(path), layer.x, layer.y, layer.width, layer.height)
    layer.change(lambda f, rows: np.concatenate([f[..., :3], f[..., 3:] * plane[rows][..., None]], -1), True)
    layer.has_alpha = True
    if shadow:
        _drop_shadow(g, image, layer, x, y, blur, (0, 0, 0), 80, True)
    if back:
        image.insert(image.new_layer("Background", (*g.ctx["background"][:3], 1)), len(image.root))
    if copy:
        g.show(image)


@proc("script-fu-fuzzy-border", "I D color:C size:n blur:b=1 granularity:n=4 shadow:b=0 opacity:n=100 copy:b=0 flatten:b=0")
def _fuzzy_border(g, image, d, color, size, blur, granularity, _shadow, _opacity, copy, flatten):
    image = image.copy() if copy else image
    layer = image.new_layer("Fuzzy Border")
    y, x = np.mgrid[0:image.height, 0:image.width].astype(np.float32)
    far = np.minimum(np.minimum(x, image.width - 1 - x), np.minimum(y, image.height - 1 - y))
    rough = api.noise(x, y, max(2, granularity * 2), 3, 3) * size
    alpha = np.clip((rough - far) / (size * 0.3 if blur else 1) + 0.5, 0, 1)
    layer.put(np.concatenate([np.broadcast_to(np.asarray(color[:3], np.float32), (*alpha.shape, 3)), alpha[..., None]], -1), True)
    image.insert(layer, 0)
    if flatten:
        image.flatten(g.ctx["background"])
    if copy:
        g.show(image)


@proc("script-fu-add-bevel", "I D thickness:n copy:b=0 keep:b=0")
def _add_bevel(g, image, d, thickness, copy, keep):
    image = image.copy() if copy else image
    layer = image.active
    plane = floats(layer.px[..., 3])
    chosen = layer.chosen()
    plane = plane * chosen[..., 0] if chosen is not None else plane
    far = np.clip(distance(plane >= 0.5) / max(1, thickness), 0, 1)
    bump = Layer(image, "Bumpmap", whole(np.dstack([far] * 3 + [np.ones_like(far)]), image.kind), layer.x, layer.y)
    K.bump_map(layer, bump, 125, 45, 3)
    if keep:
        image.insert(bump, len(image.root))
    else:
        bump.gone()
    if copy:
        g.show(image)


@proc("script-fu-old-photo", "I D defocus:b=1 border:n=20 sepia:b=1 mottle:b=0 copy:b=0")
def _old_photo(g, image, d, defocus, border, sepia, mottle, copy):
    image = image.copy() if copy else image
    layer = image.flatten(g.ctx["background"]) if len(image.root) > 1 else image.active
    if defocus:
        K.gauss(layer, 0.7, 0.7)
    if border:
        _fuzzy_border(g, image, layer, (1, 1, 1), border, True, 8, False, 100, False, False)
        layer = image.merge(list(image.root), layer.name)
    if sepia:
        d = layer
        K.desaturated(d, "lightness")
        d.filtered("sepia", amount=100)
    if mottle:
        K.noise_rgb(layer, (0.1, 0.1, 0.1, 0), True, False, 1)
    if copy:
        g.show(image)


class Kept:

    def __init__(self, drawable, name: str, title: str = ""):
        self.drawable, self.op, self.name, self.values, self.mode, self.opacity, self.visible = drawable, name, title or name, {}, "replace", 1.0, True

    def run(self, g: Gimp) -> None:
        d = self.drawable
        if self.mode in ("replace", "normal") and self.opacity >= 1:
            run_op(g, d, self.op, self.values)
            return
        before = d.px.copy()
        run_op(g, d, self.op, self.values)
        made, d.px = floats(d.px), before
        painted(d, made, None, "normal" if self.mode == "replace" else self.mode, self.opacity)


@proc("gimp-drawable-filter-new", "D op:s name:s=")
def _filter_new(g, d, name, title):
    if (name if ":" in name else "gegl:" + name) not in OPS:
        raise Missing(f"The script uses GIMP’s filter “{name}”, which isn’t available here.")
    return Kept(d, name, title)


@proc("gimp-drawable-filter-configure", "filter:* mode:m opacity:n=1 settings:*=-")
def _filter_configure(g, found, mode, opacity, settings=None):
    found.mode, found.opacity = mode, opacity
    for key, value in zip((settings or [])[::2], (settings or [])[1::2]):
        found.values[str(key)] = value


@proc("gimp-drawable-filter-set-visible", "filter:* v:b")
def _filter_visible(g, found, v):
    found.visible = v


@proc("gimp-drawable-filter-set-opacity", "filter:* v:n")
def _filter_opacity(g, found, v):
    found.opacity = v


@proc("gimp-drawable-filter-set-blend-mode", "filter:* v:m")
def _filter_mode(g, found, v):
    found.mode = v


@proc("gimp-drawable-filter-set-aux-input", "filter:* name:s D")
def _filter_aux(g, found, name, d):
    found.values[name] = d


@proc("gimp-drawable-filter-update gimp-drawable-filter-delete", "filter:*")
def _filter_update(g, found):
    return None


@proc("gimp-drawable-merge-filter gimp-drawable-append-filter", "D filter:*")
def _merge_filter(g, d, found):
    found.drawable = d
    if found.visible:
        found.run(g)


@proc("gimp-drawable-merge-filters", "D")
def _merge_filters(g, d):
    return None


def merge_new(g: Gimp, args: list):
    d, name, rest = g.item(args[0], "D"), str(args[1]), list(args[2:])
    title = rest.pop(0) if rest and isinstance(rest[0], str) else ""
    mode = mode_name(rest.pop(0)) if rest and isinstance(rest[0], (int, float)) else "replace"
    opacity = float(rest.pop(0)) if rest and isinstance(rest[0], (int, float)) else 1.0
    made = Kept(d, name, title)
    made.mode, made.opacity = mode, opacity
    for key, value in zip(rest[::2], rest[1::2]):
        made.values[str(key)] = g.item(value, "D", False) if str(key).startswith("aux") else value
    made.run(g)


class _Merge(Proc):
    def __init__(self, name):
        super().__init__(name, lambda g, *args: merge_new(g, list(args)), "")


for _name in ("gimp-drawable-merge-new-filter", "gimp-drawable-append-new-filter"):
    PROCS[_name] = _Merge(_name)


@proc("gimp-drawable-apply-operation-by-name", "D op:s settings:*=-")
def _by_name(g, d, name, settings):
    run_op(g, d, name, dict(zip(settings[::2], settings[1::2])) if isinstance(settings, (list, tuple)) else settings or {})
