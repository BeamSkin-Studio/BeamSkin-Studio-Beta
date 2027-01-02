from __future__ import annotations

import math

import numpy as np

from core.skin_maker.scripts import kernels as K
from core.skin_maker.scripts import raster
from core.skin_maker.scripts.gimp import PROCS, Array, Flag, _palette, proc
from core.skin_maker.scripts.gimp_filters import _color, distance, op
from core.skin_maker.scripts.raster import Path, ScriptError, whole


def _also(names: str, like: str) -> None:
    for name in names.split():
        PROCS.setdefault(name, PROCS[like])


_also("gimp-image-insert-path", "gimp-image-insert-vectors")
_also("gimp-image-remove-path", "gimp-image-remove-vectors")
_also("gimp-image-import-paths-from-file", "gimp-vectors-import-from-file")
_also("gimp-image-import-paths-from-string", "gimp-vectors-import-from-string")
_also("gimp-image-export-path-to-string", "gimp-vectors-export-to-string")
_also("gimp-drawable-get-type", "gimp-drawable-type")
_also("gimp-drawable-get-type-with-alpha", "gimp-drawable-type-with-alpha")
_also("gimp-palette-get-entry-color", "gimp-palette-entry-get-color")
_also("gimp-palette-set-entry-color", "gimp-palette-entry-set-color")
_also("gimp-palette-get-entry-name", "gimp-palette-entry-get-name")


@proc("gimp-image-export-path-to-file gimp-vectors-export-to-file", "I file:s P=-")
def _path_to_file(g, image, file, path):
    with open(g.may(file), "w", encoding="utf-8") as f:
        f.write(PROCS["gimp-vectors-export-to-string"].fn(g, image, path))


@proc("gimp-image-set-selected-channels", "I items:M")
def _choose_channels(g, image, items):
    image.active_channel = items[0] if items else None


@proc("gimp-image-set-selected-paths", "I items:*")
def _choose_paths(g, image, items):
    image.active_path = (items or [None])[0]


@proc("gimp-image-get-default-new-layer-mode gimp-get-default-new-layer-mode", "image:*=-")
def _new_mode(g, _image):
    return 28


@proc("gimp-image-policy-rotate gimp-image-policy-color-profile gimp-image-convert-color-profile gimp-image-set-color-profile gimp-image-get-color-profile gimp-image-get-effective-color-profile "
      "gimp-image-add-sample-point gimp-image-delete-sample-point gimp-image-grid-set-spacing gimp-channel-set-show-masked gimp-context-set-dynamics-name gimp-image-set-palette", "a:*=- b:*=- c:*=- d:*=-")
def _nothing(g, *_rest):
    return None


@proc("gimp-image-grid-get-spacing gimp-monitor-get-resolution", "image:*=-")
def _spacing(g, _image):
    return (10.0, 10.0) if _image is not None else (96.0, 96.0)


@proc("gimp-channel-get-show-masked", "channel:*=-")
def _show_masked(g, _channel):
    return Flag(0)


@proc("gimp-context-get-dynamics-name", "")
def _dynamics_name(g):
    return "Dynamics Off"


@proc("gimp-dynamics-get-name-list", "text:s=")
def _dynamics(g, _text):
    return Array(["Dynamics Off"])


@proc("gimp-get-default-unit", "")
def _unit(g):
    return 0


@proc("gimp-buffer-rename", "name:s new:s")
def _buffer_name(g, name, new):
    g.buffers[new] = g.buffers.pop(name)
    return new


@proc("gimp-vectors-stroke-flip-free", "path:P stroke:i x1:n y1:n x2:n y2:n")
def _stroke_mirrored(g, path: Path, stroke, x1, y1, x2, y2):
    points, closed = path.strokes[stroke]
    long = math.hypot(x2 - x1, y2 - y1) or 1.0
    nx, ny = (y1 - y2) / long, (x2 - x1) / long

    def other(p):
        out = []
        for x, y in zip(p[::2], p[1::2]):
            far = 2 * ((x - x1) * nx + (y - y1) * ny)
            out += [x - far * nx, y - far * ny]
        return tuple(out)
    path.strokes[stroke] = [other(p) for p in points], closed


def _segment_reader(which: int):
    def get(g, name, segment):
        color = g.gradients[name][2 * segment + which][1]
        made = g.color(tuple(color[:3]))
        opacity = (color[3] if len(color) > 3 else 255) / 2.55
        return made if g.newer else (made, opacity)
    return get


proc("gimp-gradient-segment-get-left-color", "name:s segment:i")(_segment_reader(0))
proc("gimp-gradient-segment-get-right-color", "name:s segment:i")(_segment_reader(1))


@proc("gimp-gradient-segment-get-middle-pos", "name:s segment:i")
def _middle(g, name, segment):
    return (g.gradients[name][2 * segment][0] + g.gradients[name][2 * segment + 1][0]) / 2


@proc("gimp-gradient-segment-get-blending-function gimp-gradient-segment-get-coloring-type", "name:s segment:i")
def _form_of(g, name, _segment):
    return 0


def _range(g, name, start, end) -> tuple:
    stops = g.gradients[name]
    end = len(stops) // 2 - 1 if end < 0 else end
    return stops[:2 * start], stops[2 * start:2 * end + 2], stops[2 * end + 2:]


@proc("gimp-gradient-segment-range-flip", "name:s start:i end:i=-1")
def _range_flip(g, name, start, end):
    before, part, after = _range(g, name, start, end)
    a, b = part[0][0], part[-1][0]
    g.gradients[name] = before + [[a + b - at, color] for at, color in reversed(part)] + after


@proc("gimp-gradient-segment-range-replicate", "name:s start:i end:i count:i")
def _range_again(g, name, start, end, count):
    before, part, after = _range(g, name, start, end)
    a, b = part[0][0], part[-1][0]
    g.gradients[name] = before + [[a + (b - a) * i / count + (at - a) / count, color] for i in range(max(1, count)) for at, color in part] + after


@proc("gimp-gradient-segment-range-split-midpoint", "name:s start:i end:i=-1")
def _range_split(g, name, start, end):
    end = len(g.gradients[name]) // 2 - 1 if end < 0 else end
    for segment in range(end, start - 1, -1):
        PROCS["gimp-gradient-segment-range-split-uniform"].fn(g, name, segment, segment, 2)


@proc("gimp-gradient-segment-range-delete", "name:s start:i end:i=-1")
def _range_delete(g, name, start, end):
    before, part, after = _range(g, name, start, end)
    if not before and not after:
        raise ScriptError("A gradient has to keep one segment.")
    if before and after:
        middle = (part[0][0] + part[-1][0]) / 2
        before[-1][0] = after[0][0] = middle
    elif before:
        before[-1][0] = 1.0
    else:
        after[0][0] = 0.0
    g.gradients[name] = before + after


@proc("gimp-gradient-segment-range-redistribute-handles", "name:s start:i end:i=-1")
def _range_even(g, name, start, end):
    before, part, after = _range(g, name, start, end)
    a, b, count = part[0][0], part[-1][0], len(part) // 2
    for i, stop in enumerate(part):
        stop[0] = a + (b - a) * ((i + 1) // 2) / count


def _range_blend(which: slice):
    def blend(g, name, start, end):
        _before, part, _after = _range(g, name, start, end)
        (a, first), (b, last) = part[0], part[-1]
        first, last = (np.array((*c[:3], c[3] if len(c) > 3 else 255), float) for c in (first, last))
        for stop in part:
            now = np.array((*stop[1][:3], stop[1][3] if len(stop[1]) > 3 else 255), float)
            now[which] = (first + (last - first) * ((stop[0] - a) / max(1e-9, b - a)))[which]
            stop[1] = tuple(now)
    return blend


proc("gimp-gradient-segment-range-blend-colors", "name:s start:i end:i=-1")(_range_blend(slice(0, 3)))
proc("gimp-gradient-segment-range-blend-opacity", "name:s start:i end:i=-1")(_range_blend(slice(3, 4)))


@proc("gimp-gradient-segment-range-move", "name:s start:i end:i by:n squeeze:b=1")
def _range_move(g, name, start, end, by, _squeeze):
    before, part, after = _range(g, name, start, end)
    low, high = before[-2][0] if before else 0.0, after[1][0] if after else 1.0
    by = max(low - part[0][0], min(high - part[-1][0], by))
    for stop in part:
        stop[0] += by
    if before:
        before[-1][0] = part[0][0]
    if after:
        after[0][0] = part[-1][0]
    return by


@proc("gimp-palette-duplicate", "name:s")
def _palette_copy(g, name):
    g.palettes[name + " copy"] = [list(one) for one in _palette(g, name)]
    return name + " copy"


@proc("gimp-palette-rename", "name:s new:s")
def _palette_name(g, name, new):
    g.palettes[new] = [list(one) for one in _palette(g, name)]
    g.palettes.pop(name, None)
    return new


@proc("gimp-palette-set-entry-name gimp-palette-entry-set-name", "name:s at:i text:s")
def _entry_named(g, name, at, text):
    _palette(g, name)[at][0] = text


def _other(d, aux) -> np.ndarray:
    if aux is None:
        return np.zeros((d.height, d.width, 4), np.float32)
    f = np.zeros((d.height, d.width, 4), np.float32)
    got = aux.read()
    x, y = aux.x - d.x, aux.y - d.y
    x0, y0, x1, y1 = max(0, x), max(0, y), min(d.width, x + aux.width), min(d.height, y + aux.height)
    if x1 > x0 and y1 > y0:
        f[y0:y1, x0:x1] = got[y0 - y:y1 - y, x0 - x:x1 - x]
    return f


def _two(name: str, work, start: str = "value=0") -> None:
    @op(name, start)
    def _do(g, d, v):
        aux = v.get("aux")
        b = _other(d, aux)[..., :3] if aux is not None else np.full((d.height, d.width, 3), v["value"], np.float32)
        d.change(lambda f, rows: np.concatenate([work(f[..., :3], b[rows]), f[..., 3:]], -1))


_two("gegl:add", lambda a, b: a + b)
_two("gegl:subtract", lambda a, b: a - b)
_two("gegl:multiply", lambda a, b: a * b, "value=1")
_two("gegl:divide", lambda a, b: np.divide(a, b, out=np.zeros_like(a), where=b != 0), "value=1")
_two("gegl:gamma", lambda a, b: np.maximum(a, 0) ** b, "value=1")
_two("gegl:min", lambda a, b: np.minimum(a, b), "value=1")
_two("gegl:max", lambda a, b: np.maximum(a, b))
for _name, _mode in (("screen", "screen"), ("overlay", "overlay"), ("darken", "darken"), ("lighten", "lighten"), ("color-dodge", "color_dodge"), ("color-burn", "color_burn"), ("hard-light", "hard_light"), ("soft-light", "soft_light"),
                     ("difference", "difference"), ("exclusion", "exclusion"), ("svg-multiply", "multiply")):
    def _blend(g, d, v, mode=_mode):
        raster.painted(d, _other(d, v.get("aux")), None, mode)
    op(f"gegl:{_name} svg:{_name}")(_blend)


@op("gegl:over svg:src-over gegl:src-over gimp:normal")
def _over(g, d, v):
    raster.painted(d, _other(d, v.get("aux")))


@op("svg:dst-over gegl:dst-over")
def _under(g, d, v):
    raster.painted(d, _other(d, v.get("aux")), None, "behind")


def _share(name: str, work) -> None:
    @op(f"svg:{name} gegl:{name}")
    def _do(g, d, v):
        b = _other(d, v.get("aux"))

        def make(f, rows):
            other = b[rows]
            in_b, in_a = work(other[..., 3:], f[..., 3:])
            alpha = other[..., 3:] * in_b + f[..., 3:] * in_a
            color = (other[..., :3] * other[..., 3:] * in_b + f[..., :3] * f[..., 3:] * in_a) / np.maximum(alpha, 1e-6)
            return np.concatenate([color, alpha], -1)
        d.change(make)


for _name, _work in {"src": lambda b, a: (1, 0), "src-in": lambda b, a: (a, 0), "src-out": lambda b, a: (1 - a, 0), "src-atop": lambda b, a: (a, 1 - b), "dst-in": lambda b, a: (0, b), "dst-out": lambda b, a: (0, 1 - b),
                     "dst-atop": lambda b, a: (1 - a, b), "xor": lambda b, a: (1 - a, 1 - b), "clear": lambda b, a: (0, 0)}.items():
    _share(_name, _work)


@op("gegl:weighted-blend")
def _weighted(g, d, v):
    raster.painted(d, _other(d, v.get("aux")))


@op("gegl:nop gegl:copy gegl:cache gegl:convert-format gegl:cast-format gegl:convert-space gegl:cast-space")
def _same(g, d, v):
    return None


def _placed(d, back: np.ndarray, how: str = "cubic") -> None:
    old = raster.Layer(d.image, d.name, whole(d.read(), np.uint16))
    d.put(raster.floats(raster.warped(old.px, back, 0, 0, d.width, d.height, how)))


def _sampling(v) -> str:
    return {"nearest": "none", "linear": "linear", "0": "none", "1": "linear"}.get(str(v.get("sampler")), "cubic")


@op("gegl:translate", "x=0 y=0 sampler=linear")
def _translate(g, d, v):
    _placed(d, np.array([[1, 0, -v["x"]], [0, 1, -v["y"]], [0, 0, 1]], float), _sampling(v))


@op("gegl:scale-ratio", "x=1 y=1 origin-x=0 origin-y=0 sampler=linear")
def _scale(g, d, v):
    x, y = v["x"] or 1, v["y"] or 1
    _placed(d, np.array([[1 / x, 0, v["origin-x"] * (1 - 1 / x)], [0, 1 / y, v["origin-y"] * (1 - 1 / y)], [0, 0, 1]], float), _sampling(v))


@op("gegl:scale-size gegl:scale-size-keepaspect", "x=100 y=100 sampler=linear")
def _scale_to(g, d, v):
    x, y = v["x"] / d.width, v["y"] / d.height
    x, y = (x if x > 0 else y), (y if y > 0 else x)
    _placed(d, np.array([[1 / x, 0, 0], [0, 1 / y, 0], [0, 0, 1]], float), _sampling(v))


@op("gegl:rotate gegl:rotate-on-center", "degrees=0 origin-x=0 origin-y=0 sampler=linear center=0")
def _rotate(g, d, v):
    turn = math.radians(v["degrees"])
    c, s, x, y = math.cos(turn), math.sin(turn), v["origin-x"] or d.width / 2, v["origin-y"] or d.height / 2
    _placed(d, np.array([[c, -s, x - c * x + s * y], [s, c, y - s * x - c * y], [0, 0, 1]], float), _sampling(v))


@op("gegl:reflect", "x=0 y=0 origin-x=0 origin-y=0")
def _reflect(g, d, v):
    long = v["x"] ** 2 + v["y"] ** 2 or 1
    a, b = v["x"], v["y"]
    m = np.array([[(a * a - b * b) / long, 2 * a * b / long], [2 * a * b / long, (b * b - a * a) / long]])
    o = np.array([v["origin-x"], v["origin-y"]])
    _placed(d, np.vstack([np.column_stack([m, o - m @ o]), [0, 0, 1]]))


@op("gegl:crop", "x=0 y=0 width=10 height=10 reset-origin=0")
def _crop(g, d, v):
    f, x, y = d.read(), int(v["x"]), int(v["y"])
    out = np.zeros_like(f)
    rows, columns = slice(max(0, y), max(0, y + int(v["height"]))), slice(max(0, x), max(0, x + int(v["width"])))
    out[rows, columns] = f[rows, columns]
    if v["reset-origin"]:
        out = np.roll(out, (-max(0, y), -max(0, x)), (0, 1))
    d.put(out)


@op("gegl:tile", "offset-x=0 offset-y=0")
def _tile(g, d, v):
    f = d.read()
    seen = np.argwhere(f[..., 3] > 0)
    if len(seen):
        h, w = seen.max(0) + 1
        d.put(f[(np.arange(d.height)[:, None] + int(v["offset-y"])) % h, (np.arange(d.width)[None] + int(v["offset-x"])) % w])


@op("gegl:tile-paper", "tile-width=155 tile-height=56 move-rate=25 bg-color=black centering=1 wrap-around=0 background-type=transparent fractional-type=force seed=0")
def _paper(g, d, v):
    kind = {"transparent": 0, "invert": 1, "image": 2, "color": 5}.get(str(v["background-type"]), 0)
    PROCS["plug-in-papertile"].fn(g, d.image, d, v["tile-width"], v["move-rate"], 0, False, False, kind, _color(g, v["bg-color"]), 0)


@op("gegl:recursive-transform", "transform= first-level=0 iterations=3 fade-opacity=1 fade-color=transparent paste-below=0")
def _again(g, d, v):
    text = str(v["transform"] or "")
    m = np.eye(3)
    import re
    for name, values in re.findall(r"(\w+)\s*\(([^)]*)\)", text):
        n = [float(x) for x in re.findall(r"[-+.\deE]+", values)]
        one = np.eye(3)
        if name == "matrix":
            one = np.array(n, float).reshape(3, 3) if len(n) == 9 else np.array([[n[0], n[2], n[4]], [n[1], n[3], n[5]], [0, 0, 1]], float)
        elif name == "translate":
            one[0, 2], one[1, 2] = n[0], n[1] if len(n) > 1 else 0
        elif name == "scale":
            one[0, 0], one[1, 1] = n[0], n[1] if len(n) > 1 else n[0]
        elif name == "rotate":
            c, s = math.cos(math.radians(n[0])), math.sin(math.radians(n[0]))
            one[:2, :2] = [[c, -s], [s, c]]
        m = m @ one
    start = raster.Layer(d.image, d.name, whole(d.read(), np.uint16))
    out = raster.Layer(d.image, d.name, start.px.copy() if v["first-level"] <= 0 else np.zeros_like(start.px))
    way = np.eye(3)
    for i in range(1, int(v["iterations"]) + 1):
        way = way @ m
        if i < v["first-level"]:
            continue
        g.world.look()
        made = raster.floats(raster.warped(start.px, np.linalg.inv(way), 0, 0, d.width, d.height, "linear"))
        made[..., 3] *= v["fade-opacity"] ** i
        raster.painted(out, made, None, "normal" if v["paste-below"] else "behind")
    d.put(out.read())


def _gradient_op(name: str, start: str, share) -> None:
    @op(name, start)
    def _do(g, d, v):
        one, two = (np.asarray(_color(g, v[k]), np.float32) for k in ("start-color", "end-color"))
        y, x = np.mgrid[0:d.height, 0:d.width].astype(np.float32)
        t = np.clip(share(x, y, v), 0, 1)[..., None]
        d.put(one + (two - one) * t)


_gradient_op("gegl:linear-gradient", "start-x=25 start-y=25 end-x=150 end-y=150 start-color=black end-color=white", lambda x, y, v: (lambda dx, dy: ((x - v["start-x"]) * dx + (y - v["start-y"]) * dy) / ((dx * dx + dy * dy) or 1))(
    v["end-x"] - v["start-x"], v["end-y"] - v["start-y"]))
_gradient_op("gegl:radial-gradient", "start-x=25 start-y=25 end-x=50 end-y=50 start-color=black end-color=white",
             lambda x, y, v: np.hypot(x - v["start-x"], y - v["start-y"]) / (math.hypot(v["end-x"] - v["start-x"], v["end-y"] - v["start-y"]) or 1))


@op("gegl:rectangle", "x=42 y=42 width=23 height=42 color=green")
def _rectangle(g, d, v):
    f, x, y = d.read(), int(v["x"]), int(v["y"])
    f[max(0, y):max(0, y + int(v["height"])), max(0, x):max(0, x + int(v["width"]))] = _color(g, v["color"])
    d.put(f)


@op("gegl:spiral", "type=linear x=0.5 y=0.5 radius=100 base=2 balance=0 rotation=0 direction=cw color1=black color2=white width=1024 height=768")
def _spiral(g, d, v):
    y, x = np.mgrid[0:d.height, 0:d.width].astype(np.float32)
    x, y = x - v["x"] * d.width, y - v["y"] * d.height
    turn = np.arctan2(y, x) * (1 if str(v["direction"]) == "cw" else -1) / (2 * math.pi)
    far = np.hypot(x, y) / max(1.0, v["radius"])
    at = (np.log(np.maximum(far, 1e-6)) / math.log(max(1.0001, v["base"])) if str(v["type"]) == "logarithmic" else far) - turn + v["rotation"] / 360
    t = ((at % 1) < (1 - v["balance"]) / 2)[..., None]
    d.put(np.where(t, np.asarray(_color(g, v["color1"]), np.float32), np.asarray(_color(g, v["color2"]), np.float32)))


@op("gegl:linear-sinusoid", "x-period=128 y-period=128 x-amplitude=1 y-amplitude=1 x-phase=0 y-phase=0 angle=90 exponent=0 x-offset=0 y-offset=0 rotation=0")
def _sinusoid(g, d, v):
    y, x = np.mgrid[0:d.height, 0:d.width].astype(np.float32)
    turn = math.radians(v["rotation"])
    a, b = x * math.cos(turn) - y * math.sin(turn), x * math.sin(turn) + y * math.cos(turn)
    t = 0.5 + 0.25 * (v["x-amplitude"] * np.cos(2 * math.pi * (a - v["x-offset"]) / v["x-period"] + v["x-phase"]) + v["y-amplitude"] * np.cos(2 * math.pi * (b - v["y-offset"]) / v["y-period"] + v["y-phase"]))
    t = np.clip(t, 0, 1) ** (2 ** v["exponent"])
    d.put(np.stack([t, t, t, np.ones_like(t)], -1).astype(np.float32))


@op("gegl:fractal-trace", "fractal=mandelbrot X1=-1 X2=0.5 Y1=-1 Y2=1 JX=0.5 JY=0.5 depth=3 bailout=10000 abyss-policy=none")
def _trace(g, d, v):
    w, h = d.width, d.height

    def way(x, y):
        a, b = v["X1"] + x * (v["X2"] - v["X1"]) / w, v["Y1"] + y * (v["Y2"] - v["Y1"]) / h
        julia = str(v["fractal"]) == "julia"
        cx, cy = (v["JX"], v["JY"]) if julia else (a, b)
        zx, zy, on = a.copy(), b.copy(), np.ones(a.shape, bool)
        for _i in range(max(1, int(v["depth"]))):
            zx, zy = np.where(on, zx * zx - zy * zy + cx, zx), np.where(on, 2 * zx * zy + cy, zy)
            on = on & (zx * zx + zy * zy < v["bailout"])
        return (zx - v["X1"]) * w / (v["X2"] - v["X1"]), (zy - v["Y1"]) * h / (v["Y2"] - v["Y1"])
    K.remapped(d, way, {"none": "none", "loop": "wrap", "clamp": "smear"}.get(str(v["abyss-policy"]), "none"))


@op("gegl:fractal-explorer", "fractaltype=mandelbrot iter=50 zoom=300 shiftx=0 shifty=0 cx=-0.75 cy=0.2 redstretch=1 greenstretch=1 bluestretch=1 redmode=cos greenmode=cos bluemode=sin redinvert=0 greeninvert=0 blueinvert=0 ncolors=256 useloglog=0")
def _fractal(g, d, v):
    left, right, top, bottom = -2.0, 2.0, -1.5, 1.5
    y, x = np.mgrid[0:d.height, 0:d.width].astype(np.float32)
    a, b = left + x * (right - left) / d.width, top + y * (bottom - top) / d.height
    kind, iterations = str(v["fractaltype"]), max(1, int(v["iter"]))
    zx, zy = (np.zeros_like(a), np.zeros_like(b)) if kind == "mandelbrot" else (a, b)
    cx, cy = (a, b) if kind == "mandelbrot" else (v["cx"], v["cy"])
    count, on = np.zeros(a.shape, np.float32), np.ones(a.shape, bool)
    for _i in range(iterations):
        g.world.look()
        xx, yy = zx * zx - zy * zy, 2 * zx * zy
        if "barnsley" in kind:
            xx, yy = np.where(zx >= 0, zx - 1, zx + 1) * v["cx"] - zy * v["cy"], np.where(zx >= 0, zx - 1, zx + 1) * v["cy"] + zy * v["cx"]
        else:
            xx, yy = xx + cx, yy + cy
        zx, zy = np.where(on, xx, zx), np.where(on, yy, zy)
        on = on & (zx * zx + zy * zy < 4)
        count += on
    t = count / iterations
    planes = [{"sin": 0.5 + 0.5 * np.sin(t * 2 * math.pi * v[f"{c}stretch"]), "cos": 0.5 + 0.5 * np.cos(t * 2 * math.pi * v[f"{c}stretch"])}.get(str(v[f"{c}mode"]), t * v[f"{c}stretch"]) for c in ("red", "green", "blue")]
    planes = [1 - p if v[f"{c}invert"] else p for p, c in zip(planes, ("red", "green", "blue"))]
    d.put(np.stack([*planes, np.ones_like(t)], -1).astype(np.float32))


@op("gegl:convolution-matrix", " ".join(f"{c}{i}=0" for c in "abcde" for i in range(1, 6)) + " divisor=1 offset=0 red=1 green=1 blue=1 alpha=1 normalize=1 border=clamp alpha-weight=1")
def _matrix(g, d, v):
    kernel = np.array([[v[f"{c}{i}"] for c in "abcde"] for i in range(1, 6)])
    divide, offset = v["divisor"], v["offset"]
    if v["normalize"]:
        total = kernel.sum()
        divide, offset = (total or 1), (0 if total > 0 else 1 if total < 0 else 0.5)
    K.neighbours(d, kernel, divide, offset, {"loop": "wrap", "black": "none", "none": "none"}.get(str(v["border"]), "smear"), False, tuple(bool(v[c]) for c in ("red", "green", "blue")))


@op("gegl:wavelet-blur", "radius=1")
def _wavelet(g, d, v):
    f, far = d.read(), max(0, int(round(v["radius"])))
    f[..., :3] *= f[..., 3:]
    for axis, size in ((0, d.height), (1, d.width)):
        at = np.arange(size)
        f = 0.5 * f + 0.25 * np.take(f, np.clip(at - far, 0, size - 1), axis) + 0.25 * np.take(f, np.clip(at + far, 0, size - 1), axis)
    f[..., :3] /= np.maximum(f[..., 3:], 1e-6)
    d.put(f)


@op("gegl:component-extract", "component=rgb-r invert=0 linear=0")
def _component(g, d, v):
    from core.skin_maker import plugin_api as api
    name = str(v["component"])

    def make(f, rows):
        if name.startswith("rgb-"):
            t = f[..., "rgb".index(name[-1])]
        elif name.startswith("hsv-") or name == "hue":
            t = api.to_hsv(f[..., :3])[..., "hsv".index(name[-1]) if name != "hue" else 0]
        elif name.startswith("cmyk-"):
            black = 1 - f[..., :3].max(-1)
            t = black if name.endswith("k") else (1 - f[..., "cmy".index(name[-1])] - black) / np.maximum(1 - black, 1e-6)
        elif name == "alpha":
            t = f[..., 3]
        else:
            t = raster.grey(f)
        t = 1 - t if v["invert"] else t
        return np.stack([t, t, t, np.ones_like(t)], -1)
    d.change(make)


@op("gegl:rgb-clip", "clip-low=1 low-limit=0 clip-high=1 high-limit=1")
def _clip(g, d, v):
    low, high = v["low-limit"] if v["clip-low"] else 0, v["high-limit"] if v["clip-high"] else 1
    d.change(lambda f, rows: np.concatenate([np.clip(f[..., :3], low, high), f[..., 3:]], -1))


@op("gegl:red-eye-removal", "threshold=0.4")
def _red_eye(g, d, v):
    def make(f, rows):
        r, gr, b = (f[..., i] * s for i, s in enumerate((0.5133333, 1, 0.1933333)))
        hit = (r >= gr - (2 * v["threshold"] - 1)) & (r >= b - (2 * v["threshold"] - 1))
        f[..., 0] = np.where(hit, np.clip((gr + b) / (2 * 0.5133333), 0, 1), f[..., 0])
        return f
    d.change(make)


@op("gegl:noise-cie-lch", "lightness-distance=40 chroma-distance=40 hue-distance=3 seed=0 holdness=2")
def _noise_lch(g, d, v):
    K.noise_hsv(d, int(v["holdness"]), v["hue-distance"] / 180, v["chroma-distance"] / 100, v["lightness-distance"] / 100, int(v["seed"]))


@op("gegl:distance-transform", "metric=euclidean edge-handling=0 threshold-lo=0.0001 threshold-hi=1 averaging=0 normalize=1")
def _distance(g, d, v):
    f = d.read()
    far = distance(raster.grey(f) * f[..., 3] > v["threshold-lo"])
    far = far / max(1e-6, far.max()) if v["normalize"] else far / 255
    d.put(np.stack([far, far, far, np.ones_like(far)], -1).astype(np.float32))


@op("gegl:image-gradient", "output-mode=magnitude")
def _slope(g, d, v):
    light = raster.grey(d.read())
    down, across = np.gradient(light)
    far, way = np.hypot(across, down), (np.arctan2(down, across) / (2 * math.pi)) % 1
    planes = {"magnitude": (far,) * 3, "direction": (way,) * 3}.get(str(v["output-mode"]), (far, way, np.zeros_like(far)))
    d.put(np.stack([*planes, np.ones_like(far)], -1).astype(np.float32))


@op("gegl:local-threshold", "radius=200 aa-factor=1 low=0.5 high=0.5")
def _local(g, d, v):
    light = raster.grey(d.read())
    around = raster.blurred(light, v["radius"] / 2, v["radius"] / 2)
    t = (light > around * 2 * v["low"]).astype(np.float32)
    d.change(lambda f, rows: np.concatenate([np.repeat(t[rows][..., None], 3, -1), f[..., 3:]], -1))


@op("gegl:c2g gegl:stress", "radius=300 samples=4 iterations=10 enhance-shadows=0")
def _c2g(g, d, v):
    f = d.read()
    light, far = raster.grey(f), min(max(d.width, d.height), v["radius"]) / 3
    low, high = (raster.blurred(x, far, far) for x in (f[..., :3].min(-1), f[..., :3].max(-1)))
    t = np.clip((light - low * 0.9) / np.maximum(high * 1.1 - low * 0.9, 1e-3), 0, 1)
    d.change(lambda old, rows: np.concatenate([np.repeat(t[rows][..., None], 3, -1), old[..., 3:]], -1))


@op("gegl:fattal02 gegl:mantiuk06 gegl:reinhard05", "alpha=1 beta=0.9 saturation=0.8 noise=0 contrast=0.1 detail=1 brightness=0 chromatic=0 light=1")
def _tone(g, d, v):
    light = raster.grey(d.read())
    far = max(d.width, d.height) / 30
    gain = (0.5 / np.maximum(raster.blurred(light, far, far), 0.05)) ** 0.35
    d.change(lambda f, rows: np.concatenate([np.clip(f[..., :3] * gain[rows][..., None], 0, 1), f[..., 3:]], -1))
