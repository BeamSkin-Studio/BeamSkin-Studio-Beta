from __future__ import annotations

import math
import os
import re
from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QPainterPath, QTransform

from core.skin_maker import brush_tips, gradients, patterns, presets
from core.skin_maker.scripts import kernels, raster
from core.skin_maker.scripts.raster import (Channel, Drawable, Group, Image, Item, Layer, Mask, NeedsGimp, Path, ScriptError, World, floats, painted, whole)
from core.skin_maker.xcf import _NEW_MODES, _NUMBERS, _OLD_MODES

PROCS: dict = {}
VERSION = "2.10.38"


class Color(tuple):
    pass


class Array(list):
    counted = True


class Plain(Array):
    counted = False


class Flag(int):
    pass


class Missing(NeedsGimp):
    pass


class Arg:
    __slots__ = ("name", "kind", "default", "needed")

    def __init__(self, name, kind, default, needed):
        self.name, self.kind, self.default, self.needed = name, kind, default, needed


_NAMED = {"I": "image", "D": "drawable", "L": "layer", "T": "item", "P": "path", "H": "channel", "C": "color", "R": "run-mode"}


class Proc:

    def __init__(self, name: str, fn: Callable, spec: str):
        self.name, self.fn, self.args = name, fn, []
        for one in spec.split():
            left, has, default = one.partition("=")
            title, _, kind = left.rpartition(":")
            self.args.append(Arg(title or _NAMED.get(kind, kind), kind, (None if default == "-" else float(default) if re.fullmatch(r"-?[\d.]+", default) else default) if has else None, not has))


def proc(names: str, spec: str = "") -> Callable:
    def keep(fn):
        for name in names.split():
            PROCS[name] = Proc(name, fn, spec)
        return fn
    return keep


def mode_name(value) -> str:
    if isinstance(value, str):
        value = value.lower().replace("_", "-").removeprefix("layer-mode-").removesuffix("-mode").removesuffix("-legacy")
        from core.skin_maker.scripts.gimp_names import ENUMS
        value = ENUMS["LayerMode"][1].get(value.upper(), 28)
    value = int(value)
    special = {2: "behind", 29: "behind", 22: "color_erase", 57: "color_erase", 58: "erase", 62: "replace"}
    return special.get(value) or (_OLD_MODES[value] if 0 <= value < len(_OLD_MODES) else _NEW_MODES.get(value, "normal"))


def mode_number(name: str) -> int:
    return _NUMBERS.get(name, 28)


_BACK = {"clip": 0, "text": 1}
_HOW = {0: "none", 1: "linear", 2: "cubic", 3: "lanczos", 4: "lanczos"}
_OPS = {0: "add", 1: "subtract", 2: "replace", 3: "intersect"}
_FORMS = {0: "linear", 1: "bilinear", 2: "radial", 3: "square", 4: "conical", 5: "angle", 6: "burst", 7: "burst_sphere", 8: "burst_dimple", 9: "spiral", 10: "spiral_back"}
_UNITS = {0: 0.0, 1: 1.0, 2: 1 / 25.4, 3: 1 / 72, 4: 1 / 6}


class SelectionItem(Channel):
    kind = "selection"

    def __init__(self, image: Image):
        self._px, self._of = None, None
        super().__init__(image, "Selection Mask", np.zeros((1, 1), np.uint8))

    @property
    def px(self):
        now = self.image.selection
        if self._px is None or self._of is not now or self._px.shape != (self.image.height, self.image.width):
            self._of = now
            self._px = np.zeros((self.image.height, self.image.width), self.image.kind) if now is None else whole(now, self.image.kind)
        return self._px

    @px.setter
    def px(self, new):
        self._px = new

    def chosen(self, rows=slice(None)):
        return None

    def touched(self):
        px = self._px
        self.image.select(floats(px) if px.any() else None)
        self._of = self.image.selection


_START = {"foreground": Color((0, 0, 0, 1)), "background": Color((1, 1, 1, 1)), "opacity": 100.0, "paint-mode": 0, "brush": "2. Hardness 050", "brush-size": 20.0, "brush-aspect-ratio": 0.0,
          "brush-angle": 0.0, "brush-spacing": 0.1, "brush-hardness": 0.5, "brush-force": 0.5, "pattern": "Pine", "gradient": "FG to BG (RGB)", "font": "Sans-serif", "palette": "Default",
          "dynamics": "Dynamics Off", "dynamics-enabled": 0, "paint-method": "gimp-paintbrush", "antialias": 1, "feather": 0, "feather-radius": (10.0, 10.0), "sample-merged": 0,
          "sample-criterion": 0, "sample-threshold": 15 / 255, "sample-transparent": 0, "diagonal-neighbors": 0, "interpolation": 2, "transform-direction": 0, "transform-resize": 0,
          "transform-recursion": 3, "line-width": 6.0, "line-width-unit": 0, "line-cap-style": 0, "line-join-style": 0, "line-miter-limit": 10.0, "line-dash-offset": 0.0, "line-dash-pattern": (),
          "stroke-method": 0, "distance-metric": 0, "gradient-repeat-mode": 0, "gradient-reverse": 0, "gradient-blend-color-space": 0, "ink-size": 16.0, "ink-angle": 0.0, "ink-size-sensitivity": 1.0,
          "ink-tilt-sensitivity": 0.4, "ink-speed-sensitivity": 0.8, "ink-blob-type": 0, "ink-blob-aspect-ratio": 1.0, "ink-blob-angle": 0.0, "mypaint-brush": "", "emulate-brush-dynamics": 0}


class Gimp:
    def __init__(self, world: World, folder: str = "", newer: bool = False):
        self.world, self.folder, self.newer = world, folder, newer
        self.ctx, self.stack = dict(_START), []
        self.said: list = []
        self.shown: list = []
        self.progress: Callable = lambda share, text="": None
        self.chosen_files: set = set()
        self.open_file: Callable = None
        self.save_file: Callable = None
        self.brushes: dict = {}
        self.patterns: dict = {}
        self.gradients: dict = {}
        self.palettes: dict = {}
        self.buffers: dict = {}
        self.clipboard: Optional[tuple] = None
        self.notes: dict = {}
        self.other: Callable = None
        self.selections: dict = {}

    def call(self, name: str, args: list, named: Optional[dict] = None):
        self.world.look()
        name = name.replace("_", "-")
        found = PROCS.get(name)
        if found is None:
            made = self._context(name, args)
            if made is not None:
                return made[0]
            found = self._other_name(name)
            if found is None:
                raise Missing(f"The script uses “{name}” of GIMP, which isn’t available here.", )
        try:
            return found.fn(self, *self.take(found, list(args), dict(named or {})))
        except ScriptError:
            raise
        except MemoryError:
            raise
        except (TypeError, ValueError, IndexError, KeyError, AttributeError, ZeroDivisionError, OverflowError) as e:
            raise ScriptError(f"“{name}” could not work with what the script gave it ({type(e).__name__}: {e}).") from e

    def knows(self, name: str) -> bool:
        name = name.replace("_", "-")
        return name in PROCS or self._other_name(name) is not None or re.match(r"gimp-context-(get|set|is|are|list|enable)-", name) is not None

    @staticmethod
    def _other_name(name: str) -> Optional[Proc]:
        for old, new in (("-path-", "-vectors-"), ("-paths", "-vectors"), ("gimp-path-", "gimp-vectors-"), ("-selected-layer", "-active-layer"), ("gimp-drawable-", "gimp-item-"), ("gimp-layer-", "gimp-item-"),
                         ("gimp-channel-", "gimp-item-"), ("gimp-vectors-", "gimp-item-"), ("gimp-layer-", "gimp-drawable-"), ("gimp-channel-", "gimp-drawable-"), ("gimp-group-layer-", "gimp-layer-group-")):
            if old in name and name.replace(old, new) in PROCS:
                return PROCS[name.replace(old, new)]
        return None

    def _context(self, name: str, args: list) -> Optional[tuple]:
        found = re.fullmatch(r"gimp-context-(get|set)-(.+)", name)
        if not found or found[2] not in self.ctx:
            return None
        if found[1] == "get":
            value = self.ctx[found[2]]
            if isinstance(value, tuple) and not isinstance(value, Color) and found[2] == "line-dash-pattern":
                return Array(value),
            return value,
        old, new = self.ctx[found[2]], [a for a in args]
        if isinstance(old, Color):
            new = self.color(new[0])
        elif found[2] == "line-dash-pattern":
            new = tuple(float(v) for v in (new[-1] if isinstance(new[-1], (list, tuple)) else ()))
        elif isinstance(old, tuple):
            new = tuple(float(v) for v in new)
        elif isinstance(old, str):
            new = self.name_of(new[0])
        else:
            new = (float if isinstance(old, float) else int)(new[0] if not isinstance(new[0], str) else self._word(found[2], new[0]))
        self.ctx[found[2]] = new
        return None,

    @staticmethod
    def _word(key: str, text: str):
        from core.skin_maker.scripts.gimp_names import constants
        return constants().get(text.upper().replace("_", "-"), 0)

    def take(self, found: Proc, args: list, named: dict) -> list:
        out, at = [], 0
        if type(found) is not Proc:
            return args
        for arg in found.args:
            if arg.kind == "R":
                if at < len(args) and isinstance(args[at], (int, float)) and not isinstance(args[at], bool) and 0 <= args[at] <= 2 and len(args) > 1:
                    at += 1
                continue
            given = named.pop(arg.name, named.pop(arg.name + "s", _BACK) if arg.kind in "DM" else _BACK)
            if given is _BACK:
                if at < len(args):
                    given = args[at]
                    at += 1
                    if arg.kind in "AEM" and isinstance(given, (int, float)) and not isinstance(given, bool) and at < len(args) and isinstance(args[at], (list, tuple)):
                        given = list(args[at])[:int(given)] if arg.kind != "M" else args[at]
                        at += 1
                elif arg.needed:
                    raise ScriptError(f"“{found.name}” needs more values than the script gave it ({arg.name}).")
                else:
                    given = arg.default
                    if arg.kind in "nib" and isinstance(given, float) and arg.kind != "n":
                        given = int(given)
                    if given is None or arg.kind in "sm*":
                        out.append(given if arg.kind != "m" else mode_name(given or 0))
                        continue
            out.append(self.one(arg.kind, given))
        return out

    def one(self, kind: str, v):
        if kind == "I":
            return self.image(v)
        if kind in "DLTPH":
            if isinstance(v, (list, tuple)):
                if not v:
                    raise ScriptError("The script got no layer to work on.")
                v = v[0]
            return self.item(v, kind)
        if kind == "M":
            return [self.item(one, "D") for one in (v if isinstance(v, (list, tuple)) else [v])]
        if kind == "C":
            return self.color(v)
        if kind == "n":
            return float(v)
        if kind == "i":
            return int(round(v)) if isinstance(v, float) else int(v)
        if kind == "b":
            return bool(v)
        if kind == "s":
            return self.name_of(v)
        if kind == "m":
            return mode_name(v)
        if kind == "A":
            return [float(x) for x in v]
        if kind == "E":
            return list(v)
        return v

    def image(self, v) -> Image:
        found = v if isinstance(v, Image) else self.world.images.get(int(v)) if isinstance(v, (int, float)) else getattr(v, "_it", None)
        if not isinstance(found, Image) or found.id not in self.world.images:
            raise ScriptError("The script uses a picture that isn’t there (any more).")
        return found

    def item(self, v, kind: str = "T", fail: bool = True):
        found = v if isinstance(v, Item) else self.world.items.get(int(v)) if isinstance(v, (int, float)) else getattr(v, "_it", None)
        fits = found is not None and {"D": lambda: isinstance(found, Drawable) or isinstance(found, Group), "L": lambda: isinstance(found, (Layer, Group)), "P": lambda: isinstance(found, Path),
                                      "H": lambda: isinstance(found, (Channel, Mask))}.get(kind, lambda: True)()
        if not fits:
            if not fail:
                return None
            raise ScriptError({"P": "The script uses a path that isn’t there (any more).", "H": "The script uses a channel that isn’t there (any more)."}.get(
                kind, "The script uses a layer that isn’t there (any more)."))
        return found

    @staticmethod
    def name_of(v) -> str:
        v = getattr(v, "name", v)
        return str(v() if callable(v) else v[0] if isinstance(v, (list, tuple)) and v else v)

    @staticmethod
    def color(v) -> Color:
        if isinstance(v, Color):
            return v
        if hasattr(v, "rgba4"):
            return Color(v.rgba4())
        if isinstance(v, str):
            found = QColor(v if not re.fullmatch(r"[0-9a-fA-F]{6}", v) else "#" + v)
            if not found.isValid():
                raise ScriptError(f"“{v}” is no color.")
            return Color((found.redF(), found.greenF(), found.blueF(), found.alphaF()))
        v = list(v)
        if len(v) < 3:
            raise ScriptError("A color needs three numbers.")
        small = any(isinstance(x, float) and not float(x).is_integer() for x in v[:3]) and max(v[:3]) <= 1
        rgb = [min(1.0, max(0.0, x if small else x / 255)) for x in v[:3]]
        alpha = float(v[3]) if len(v) > 3 else 1.0
        return Color((*rgb, alpha if alpha <= 1 else alpha / 255))

    def may(self, path: str) -> str:
        full = os.path.abspath(str(path).removeprefix("file:///" if re.match(r"file:///[A-Za-z]:", str(path)) else "file://"))
        for one in (self.folder, *self.chosen_files):
            if one:
                one = os.path.abspath(one)
                if full == one or os.path.isdir(one) and os.path.normcase(full).startswith(os.path.normcase(one) + os.sep):
                    return full
        raise ScriptError(f"Scripts can only use files that you pick for them or that lie beside them, not “{os.path.basename(full)}”.")

    def brush(self, size: Optional[float] = None) -> tuple:
        name = self.ctx["brush"]
        size = self.ctx["brush-size"] if size is None else size
        aspect = self.ctx["brush-aspect-ratio"]
        own = self.brushes.get(name)
        kept = own or self.kept(presets.BRUSHES, name)
        spacing = max(0.01, self.ctx["brush-spacing"])
        if own and own.get("shape") is not None:
            ratio = 1 / max(1.0, own.get("aspect", 1.0)) * (1 - min(0.95, abs(aspect) / 20))
            dab = raster.tip(size, own.get("hardness", 1.0), 1 / max(0.05, ratio), own.get("angle", 0.0) + self.ctx["brush-angle"]) if own["shape"] == 0 else self._cornered(size, own["shape"], self.ctx["brush-angle"])
            return dab, spacing * size
        if own and own.get("pixels") is not None:
            return raster.tip(size, picture=own["pixels"], angle=self.ctx["brush-angle"]), spacing * size
        if kept:
            one, item = kept
            picture = brush_tips.picture(presets.tip_of(one, item)) if hasattr(brush_tips, "picture") and item.get("file") else None
            if picture is not None:
                px = picture if picture.dtype == np.uint8 else whole(picture, np.uint8)
                return raster.tip(size, picture=px, angle=self.ctx["brush-angle"]), spacing * size
        hardness = self.ctx["brush-hardness"]
        if re.search(r"square|block", name, re.I):
            return self._cornered(size, 1, self.ctx["brush-angle"]), spacing * size
        return raster.tip(size, hardness, 1 + abs(aspect) / 5, self.ctx["brush-angle"] + (90 if aspect < 0 else 0)), spacing * size

    @staticmethod
    def _cornered(size: float, shape: int, angle: float) -> np.ndarray:
        px = np.full((max(1, round(size)),) * 2, 255, np.uint8)
        return raster.tip(size, picture=px, angle=angle + (45 if shape == 2 else 0))

    @staticmethod
    def kept(kind: str, name: str) -> Optional[tuple]:
        for one in presets.listed(kind):
            for item in one.items:
                if str(item.get("name", "")).casefold() == name.casefold():
                    return one, item
        return None

    def set_brush(self, name: str) -> None:
        self.ctx["brush"] = name
        found = re.search(r"\(0*(\d+)\)", name)
        if found and re.search(r"circle|fuzzy|round", name, re.I):
            self.ctx["brush-size"] = float(found[1])
        hard = re.search(r"hardness\s*0*(\d+)", name, re.I)
        self.ctx["brush-hardness"] = min(1.0, int(hard[1]) / 100) if hard else 0.5 if re.search(r"fuzzy|soft", name, re.I) else 1.0

    def pattern(self, name: Optional[str] = None) -> np.ndarray:
        name = self.ctx["pattern"] if name is None else name
        if name in self.patterns:
            return self.patterns[name]
        if re.fullmatch(r"(?i)clipboard( image)?|\[clipboard\]", name) and self.clipboard is not None:
            return floats(self.clipboard[0])
        kept = self.kept(presets.PATTERNS, name)
        if kept:
            from core.skin_maker.formats import read_picture
            from core.skin_maker.scripts.runner import texels_of
            made = floats(texels_of(read_picture(presets.file_of(*kept))))
            self.patterns[name] = made
            return made
        key = next((k for k, v in patterns.PATTERNS.items() if str(v[0]).casefold() == name.casefold()), None)
        bits = patterns.PATTERNS[key][1] if key else _LIKE.get(re.sub(r"[^a-z]", "", name.lower()))
        if bits:
            rows = np.unpackbits(np.frombuffer(bytes.fromhex(bits), np.uint8).reshape(8, 1), axis=1).astype(np.float32)
            return np.dstack([1 - rows] * 3 + [np.ones_like(rows)])
        raise Missing(f"The script needs GIMP’s pattern “{name}”. Import it under Presets, or choose another pattern.")

    def patterned(self, drawable: Drawable, name: Optional[str] = None) -> Callable:
        tile = self.pattern(name)
        h, w = tile.shape[:2]
        return lambda rows: tile[((np.arange(rows.start or 0, rows.stop) + drawable.y) % h)[:, None], ((np.arange(drawable.width) + drawable.x) % w)[None]]

    def gradient(self, name: Optional[str] = None) -> Callable:
        name = self.ctx["gradient"] if name is None else name
        fore, back = self.ctx["foreground"], self.ctx["background"]
        if name in self.gradients:
            return raster.between([(at, self.color(c) if not isinstance(c, str) else {"first": fore, "second": back}[c]) for at, c in self.gradients[name]])
        low = name.casefold()
        if "transparent" in low and "fg" in low or low == "foreground to transparent":
            return raster.between([(0, fore), (1, (*fore[:3], 0))])
        if "fg to bg" in low or low.startswith("foreground to background") or not name:
            if "hardedge" in low.replace(" ", ""):
                return raster.between([(0, fore), (0.4999, fore), (0.5, back), (1, back)])
            if "hsv" in low or "hue" in low:
                return _by_hue(fore, back, "counter" in low or "ccw" in low)
            return raster.between([(0, fore), (1, back)])
        kept = self.kept(presets.GRADIENTS, name)
        stops = kept[1].get("stops") if kept else next((s for n, s in gradients.PRESETS if n.casefold() == low), None)
        if stops is None:
            stops = _GRADIENTS.get(low)
        if not stops:
            raise Missing(f"The script needs GIMP’s gradient “{name}”. Import it under Presets, or choose another gradient.")
        named = {"first": fore, "second": back}
        return raster.between([(at, (*(named[c] if c in named else self.color(c))[:3], (named[c][3] if c in named else 1) * a)) for at, c, a in stops])

    def fill_color(self, kind) -> tuple:
        if isinstance(kind, str):
            from core.skin_maker.scripts.gimp_names import constants
            kind = constants(self.newer).get(kind.upper().replace("_", "-"), 0)
        kind = int(kind)
        if self.newer:
            kind = {2: 6, 3: 2, 4: 3, 5: 4}.get(kind, kind)
        return {0: self.ctx["foreground"], 1: self.ctx["background"], 2: Color((1, 1, 1, 1)), 3: Color((0, 0, 0, 0)), 4: "pattern", 6: Color((0.466, 0.466, 0.466, 1))}.get(kind, self.ctx["background"])

    def source(self, drawable: Drawable, kind):
        found = self.fill_color(kind)
        return self.patterned(drawable) if found == "pattern" else np.asarray(found, np.float32)

    def fill(self, drawable: Drawable, kind, everywhere: bool) -> None:
        source = self.source(drawable, kind)
        if not callable(source) and source[3] == 0 and isinstance(drawable, Layer) and not drawable.has_alpha:
            source = np.asarray(self.ctx["background"], np.float32)
        drawable.change(lambda old, rows: source(rows) if callable(source) else np.broadcast_to(source, old.shape), everywhere)

    def selection_item(self, image: Image) -> SelectionItem:
        if image.id not in self.selections:
            self.selections[image.id] = SelectionItem(image)
        return self.selections[image.id]

    def cut(self, drawable: Drawable, take: bool) -> Optional[tuple]:
        image = drawable.image
        there, left, top, right, bottom = image.bounds()
        left, top = max(left, drawable.x) if there else drawable.x, max(top, drawable.y) if there else drawable.y
        right, bottom = (min(right, drawable.x + drawable.width), min(bottom, drawable.y + drawable.height)) if there else (drawable.x + drawable.width, drawable.y + drawable.height)
        if right <= left or bottom <= top:
            return None
        part = drawable._straight()[top - drawable.y:bottom - drawable.y, left - drawable.x:right - drawable.x].copy()
        if there and image.selection is not None:
            share = image.selection[top:bottom, left:right]
            part[..., 3] = whole(floats(part[..., 3]) * share, part.dtype)
        if take:
            if isinstance(drawable, Layer) and not drawable.has_alpha or not isinstance(drawable, Layer):
                back = np.asarray(self.ctx["background"] if isinstance(drawable, Layer) else (0, 0, 0, 1), np.float32)
                drawable.change(lambda old, rows: np.broadcast_to(back, old.shape))
            else:
                drawable.change(lambda old, rows: np.concatenate([old[..., :3], np.zeros_like(old[..., 3:])], -1))
        return part, left, top

    def float_over(self, drawable: Drawable, px: np.ndarray, x: int, y: int, name: str = "Floating Selection") -> Layer:
        image = drawable.image
        if image.floating is not None:
            self.anchor(image.floating)
        made = Layer(image, name, px if px.dtype == image.kind else whole(floats(px), image.kind), x, y)
        made.attached = drawable
        over = drawable if isinstance(drawable, Layer) else drawable.layer if isinstance(drawable, Mask) else image.active
        parent = over.parent if over is not None else None
        there = image.siblings(over) if over is not None else image.root
        image.insert(made, there.index(over) if over in there else 0, parent)
        image.floating = made
        return made

    def anchor(self, layer: Layer) -> None:
        image, target = layer.image, getattr(layer, "attached", None)
        if target is None or not target.there:
            image.floating = None
            return
        kept, image.selection = image.selection, None
        self.stamp(target, layer.px, layer.x, layer.y, layer.mode, layer.opacity)
        image.selection = kept
        image.remove(layer)
        image.floating = None
        if isinstance(target, Layer):
            image.active = target

    def stamp(self, target: Drawable, px: np.ndarray, x: int, y: int, mode: str = "normal", opacity: float = 1.0) -> None:
        dx, dy = x - target.x, y - target.y
        x0, y0, x1, y1 = max(0, dx), max(0, dy), min(target.width, dx + px.shape[1]), min(target.height, dy + px.shape[0])
        if x1 <= x0 or y1 <= y0:
            return

        def rows_of(rows):
            out = np.zeros((rows.stop - rows.start, target.width, 4), np.float32)
            a, b = max(rows.start, y0), min(rows.stop, y1)
            if b > a:
                out[a - rows.start:b - rows.start, x0:x1] = floats(px[a - dy:b - dy, x0 - dx:x1 - dx])
            return out
        painted(target, rows_of, None, mode, opacity)

    def paint(self, drawable: Drawable, points: list, source, mode: Optional[str] = None, hard: bool = False, dab: Optional[np.ndarray] = None, builds: bool = False) -> None:
        made, gap = self.brush()
        dab = made if dab is None else dab
        pairs = list(zip(points[::2], points[1::2]))
        if not pairs:
            return
        if len(pairs) == 1:
            pairs = pairs * 2
        cover = raster.stroke_cover((drawable.height, drawable.width), pairs, dab, gap, hard, builds)
        if cover.ndim == 3:
            source, cover = cover, None
        painted(drawable, source, cover, mode or mode_name(self.ctx["paint-mode"]), self.ctx["opacity"] / 100)

    def stroke(self, drawable: Drawable, path: QPainterPath, tool: Optional[str] = None) -> None:
        path = QTransform.fromTranslate(-drawable.x, -drawable.y).map(path)
        if self.ctx["stroke-method"] == 0 and tool is None:
            width = self.ctx["line-width"] * (drawable.image.resolution[0] * _UNITS.get(int(self.ctx["line-width-unit"]), 0) or 1)
            dashes = [v / max(0.01, width) * width for v in self.ctx["line-dash-pattern"]] or None
            outline = raster.stroked(path, width, ("butt", "round", "square")[int(self.ctx["line-cap-style"]) % 3], ("miter", "round", "bevel")[int(self.ctx["line-join-style"]) % 3],
                                     self.ctx["line-miter-limit"], dashes)
            painted(drawable, np.asarray(self.ctx["foreground"], np.float32), self.covered(drawable, outline), mode_name(self.ctx["paint-mode"]), self.ctx["opacity"] / 100)
            return
        tool = tool or self.ctx["paint-method"]
        for line in raster.flat_points(path):
            points = [v for p in line for v in p]
            if "eraser" in tool:
                self.erase(drawable, points)
            elif "airbrush" in tool:
                self.paint(drawable, points, np.asarray(self.ctx["foreground"], np.float32), builds=True)
            elif "smudge" in tool:
                PROCS["gimp-smudge-default"].fn(self, drawable, points)
            elif "convolve" in tool:
                PROCS["gimp-convolve-default"].fn(self, drawable, points)
            else:
                self.paint(drawable, points, np.asarray(self.ctx["foreground"], np.float32), hard="pencil" in tool)

    def erase(self, drawable: Drawable, points: list, hard: bool = False) -> None:
        if isinstance(drawable, Layer) and drawable.has_alpha:
            self.paint(drawable, points, np.ones(4, np.float32), "erase", hard)
        else:
            self.paint(drawable, points, np.asarray(self.ctx["background"], np.float32), "normal", hard)

    def covered(self, drawable: Drawable, path: QPainterPath) -> np.ndarray:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QImage, QPainter
        image = QImage(drawable.width, drawable.height, QImage.Format.Format_Grayscale8)
        image.fill(0)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, bool(self.ctx["antialias"]))
        painter.fillPath(path, Qt.GlobalColor.white)
        painter.end()
        return np.frombuffer(image.constBits(), np.uint8).reshape(drawable.height, image.bytesPerLine())[:, :drawable.width].astype(np.float32) / 255

    def choose(self, image: Image, plane: np.ndarray, op, feather: Optional[float] = None) -> None:
        radius = feather if feather is not None else max(self.ctx["feather-radius"]) if self.ctx["feather"] else 0
        image.select(image.feathered(plane, radius) if radius else plane, _OPS.get(int(op), "replace"))

    def transformed(self, item: Item, matrix: np.ndarray, clip=None, how: Optional[str] = None, floating: bool = True):
        how = how or _HOW.get(int(self.ctx["interpolation"]), "cubic")
        if isinstance(item, Path):
            change = QTransform(*matrix.T.ravel())
            item.strokes = {n: ([tuple(v for i in (0, 2, 4) for v in change.map(*map(float, p[i:i + 2]))) for p in points], closed) for n, (points, closed) in item.strokes.items()}
            return item
        if isinstance(item, Group):
            for one in item.walk():
                if isinstance(one, Layer):
                    self.transformed(one, matrix, clip, how, False)
            return item
        image = item.image
        if floating and image.selection is not None and isinstance(item, (Layer, Channel, Mask)) and not isinstance(item, SelectionItem):
            found = self.cut(item, True)
            if found is not None:
                item = self.float_over(item, *found)
                image.selection = None
        clip = int(self.ctx["transform-resize"] if clip is None else clip)
        if not isinstance(item, Layer):
            clip = 1
        box = item.rect
        if clip != 1:
            corners = [matrix @ np.array([x, y, 1.0]) for x in (item.x, item.x + item.width) for y in (item.y, item.y + item.height)]
            xs, ys = [c[0] / c[2] for c in corners], [c[1] / c[2] for c in corners]
            left, top, right, bottom = (math.floor(min(xs) + 1e-6), math.floor(min(ys) + 1e-6), math.ceil(max(xs) - 1e-6), math.ceil(max(ys) - 1e-6))
            if clip >= 2:
                xs, ys = sorted(xs), sorted(ys)
                left, top, right, bottom = math.ceil(xs[1]), math.ceil(ys[1]), math.floor(xs[2]), math.floor(ys[2])
            box = left, top, max(1, right - left), max(1, bottom - top)
        item.text = None if isinstance(item, Layer) else getattr(item, "text", None)
        item.moved(np.linalg.inv(matrix), box, how)
        if isinstance(item, Layer) and clip != 1:
            item.has_alpha = True
        return item

    def add_mask(self, layer: Layer, kind: int) -> Mask:
        kind, full = int(kind), 255 if layer.px.dtype == np.uint8 else 65535
        px = np.zeros((layer.height, layer.width), layer.px.dtype)
        if kind == 0:
            px[:] = full
        elif kind in (2, 3):
            px[:] = layer.px[..., 3]
            if kind == 3:
                layer.px[..., 3] = full
                layer.touched()
        elif kind == 4:
            chosen = layer.image.selection
            px[:] = full if chosen is None else whole(layer.image.part_of(chosen, layer.x, layer.y, layer.width, layer.height), px.dtype)
        elif kind == 5:
            px[:] = whole(raster.grey(floats(layer.px)) * floats(layer.px[..., 3]), px.dtype)
        elif kind == 6 and layer.image.active_channel is not None:
            px[:] = layer.image.part_of(layer.image.active_channel.px, layer.x, layer.y, layer.width, layer.height)
        mask = Mask(layer, px)
        return mask

    def show(self, image: Image) -> int:
        if image not in self.shown:
            self.shown.append(image)
        return image.id


def gimp_for(run, folder: str, newer: bool = False) -> Gimp:
    from core.skin_maker.scripts import runner
    gimp = Gimp(run.world, folder, newer)
    gimp.ctx["foreground"], gimp.ctx["background"] = (Color(c) for c in run.colors)
    gimp.ctx["brush-size"] = float(run.brush)
    gimp.said, gimp.shown, gimp.chosen_files, gimp.progress = run.said, run.shown, run.files, run.progress
    gimp.open_file = lambda g, path: runner.read_file(g.world, path)
    gimp.save_file = lambda g, image, path, item: runner.write_file(image, path, item)
    return gimp


def _by_hue(fore: tuple, back: tuple, other: bool) -> Callable:
    from core.skin_maker import plugin_api as api
    a, b = (api.to_hsv(np.array(c[:3], np.float32)) for c in (fore, back))
    way = (b[0] - a[0]) % 1
    way = way - 1 if other else way

    def colors(t):
        hsv = np.stack([(a[0] + way * t) % 1, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t], -1)
        return np.concatenate([api.from_hsv(hsv), (fore[3] + (back[3] - fore[3]) * t)[..., None]], -1).astype(np.float32)
    return colors


_LIKE = {"stripes": "ffff0000ffff0000", "stripesfine": "ff00ff00ff00ff00", "warning": "c1e070381c0e0783", "pinkmarble": None, "bricks": "ff808080ff080808", "redcubes": "0102040818244281",
         "gradientstripes": "cccccccccccccccc", "chequer": "f0f0f0f00f0f0f0f", "checkerboard": "f0f0f0f00f0f0f0f", "bluegrid": "ff80808080808080", "bluesquares": "ff80808080808080", "amethyst": None}
_GRADIENTS = {
    "full saturation spectrum ccw": ((0, "#ff0000", 1), (1 / 6, "#ffff00", 1), (1 / 3, "#00ff00", 1), (0.5, "#00ffff", 1), (2 / 3, "#0000ff", 1), (5 / 6, "#ff00ff", 1), (1, "#ff0000", 1)),
    "full saturation spectrum cw": ((0, "#ff0000", 1), (1 / 6, "#ff00ff", 1), (1 / 3, "#0000ff", 1), (0.5, "#00ffff", 1), (2 / 3, "#00ff00", 1), (5 / 6, "#ffff00", 1), (1, "#ff0000", 1)),
    "abstract 1": None, "golden": ((0, "#7a4d0b", 1), (0.3, "#f7dd86", 1), (0.55, "#b57d1e", 1), (0.8, "#fff1b0", 1), (1, "#8a5a12", 1)),
    "flare rays size 1": ((0, "#ffffff", 1), (1, "#ffffff", 0)), "incandescent": ((0, "#000000", 1), (0.45, "#dc1e00", 1), (0.8, "#ffdc32", 1), (1, "#ffffff", 1)),
    "horizon 1": ((0, "#1c3f8f", 1), (0.48, "#ffffff", 1), (0.5, "#4a2f16", 1), (1, "#d9b07a", 1)), "horizon 2": ((0, "#274f9c", 1), (0.5, "#ffffff", 1), (0.52, "#5a3a1c", 1), (1, "#e6c493", 1)),
    "blinds": ((0, "first", 1), (0.499, "first", 1), (0.5, "second", 1), (1, "second", 1)), "crown molding": ((0, "#404040", 1), (0.3, "#ffffff", 1), (0.5, "#808080", 1), (0.7, "#e0e0e0", 1), (1, "#505050", 1)),
    "greens": ((0, "#002000", 1), (0.5, "#20a020", 1), (1, "#e0ffe0", 1)), "deep sea": ((0, "#000000", 1), (0.3, "#001a4d", 1), (0.7, "#0f6a8c", 1), (1, "#c8f5f0", 1)),
    "sunrise": ((0, "#3a1a5a", 1), (0.45, "#e0502a", 1), (0.7, "#ffb040", 1), (1, "#fff5c8", 1)), "three bars sin": ((0, "first", 0), (1 / 6, "first", 1), (1 / 3, "first", 0), (0.5, "first", 1), (2 / 3, "first", 0), (5 / 6, "first", 1), (1, "first", 0)),
    "tropical colors": ((0, "#ff4060", 1), (0.33, "#ffd040", 1), (0.66, "#20c090", 1), (1, "#2060d0", 1)), "metallic something": ((0, "#303438", 1), (0.3, "#e8ecf0", 1), (0.5, "#70767c", 1), (0.75, "#f6f8fa", 1), (1, "#50565c", 1)),
    "yellow contrast": ((0, "#000000", 1), (0.5, "#ffc000", 1), (1, "#ffffff", 1)), "yellow orange": ((0, "#ffe000", 1), (1, "#ff6a00", 1)), "burning paper": ((0, "#000000", 0), (0.45, "#1a0a00", 1), (0.6, "#c05010", 1), (1, "#f5e6c8", 1)),
}


@proc("gimp-context-push")
def _push(g):
    g.stack.append(dict(g.ctx))


@proc("gimp-context-pop")
def _pop(g):
    if g.stack:
        g.ctx = g.stack.pop()


@proc("gimp-context-set-defaults")
def _defaults(g):
    g.ctx.update({k: v for k, v in _START.items() if k not in ("foreground", "background", "brush", "brush-size", "pattern", "gradient", "font", "palette", "opacity", "paint-mode")})


@proc("gimp-context-set-default-colors gimp-palette-set-default-colors")
def _default_colors(g):
    g.ctx["foreground"], g.ctx["background"] = _START["foreground"], _START["background"]


@proc("gimp-context-swap-colors gimp-palette-swap-colors")
def _swap(g):
    g.ctx["foreground"], g.ctx["background"] = g.ctx["background"], g.ctx["foreground"]


def _same(names: str, key: str, kind: str) -> None:
    for name in names.split():
        if "-get-" in name:
            PROCS[name] = Proc(name, lambda g, k=key: g.ctx[k], "")
        else:
            PROCS[name] = Proc(name, lambda g, v, *_m, k=key: g.ctx.__setitem__(k, v), f"v:{kind}")


_same("gimp-palette-get-foreground gimp-palette-set-foreground gimp-context-get-foreground", "foreground", "C")
_same("gimp-palette-get-background gimp-palette-set-background gimp-context-get-background", "background", "C")
_same("gimp-brushes-get-opacity gimp-brushes-set-opacity", "opacity", "n")
_same("gimp-brushes-get-paint-mode gimp-brushes-set-paint-mode", "paint-mode", "i")
_same("gimp-gradients-get-gradient gimp-gradients-set-gradient gimp-gradients-get-active gimp-gradients-set-active", "gradient", "s")
_same("gimp-patterns-set-pattern gimp-patterns-set-active", "pattern", "s")
_same("gimp-context-get-sample-threshold", "sample-threshold", "n")
_same("gimp-palettes-get-palette gimp-palettes-set-palette", "palette", "s")


@proc("gimp-context-set-brush gimp-brushes-set-brush", "v:s")
def _set_brush(g, name):
    g.set_brush(name)


@proc("gimp-context-set-brush-default-size")
def _brush_size(g):
    found = re.search(r"\(0*(\d+)\)", g.ctx["brush"])
    own = g.brushes.get(g.ctx["brush"])
    g.ctx["brush-size"] = float(own["radius"] * 2 if own and "radius" in own else found[1] if found else 51)


@proc("gimp-context-set-brush-default-hardness gimp-context-set-brush-default-spacing")
def _brush_default(g):
    g.ctx["brush-spacing"] = 0.1


@proc("gimp-context-set-sample-threshold-int", "v:n")
def _threshold_int(g, v):
    g.ctx["sample-threshold"] = v / 255


@proc("gimp-context-get-sample-threshold-int")
def _get_threshold_int(g):
    return int(round(g.ctx["sample-threshold"] * 255))


@proc("gimp-context-set-gradient-fg-bg-rgb")
def _fg_bg(g):
    g.ctx["gradient"] = "FG to BG (RGB)"


@proc("gimp-context-set-gradient-fg-bg-hsv-cw")
def _fg_bg_hsv(g):
    g.ctx["gradient"] = "FG to BG (HSV clockwise hue)"


@proc("gimp-context-set-gradient-fg-bg-hsv-ccw")
def _fg_bg_ccw(g):
    g.ctx["gradient"] = "FG to BG (HSV counter-clockwise)"


@proc("gimp-context-set-gradient-fg-transparent")
def _fg_clear(g):
    g.ctx["gradient"] = "FG to Transparent"


@proc("gimp-context-list-paint-methods")
def _methods(g):
    return Array(["gimp-airbrush", "gimp-clone", "gimp-convolve", "gimp-dodgeburn", "gimp-eraser", "gimp-heal", "gimp-paintbrush", "gimp-pencil", "gimp-smudge"])


@proc("gimp-context-enable-dynamics", "v:b")
def _dynamics(g, v):
    g.ctx["dynamics-enabled"] = int(v)


@proc("gimp-context-are-dynamics-enabled")
def _dynamics_on(g):
    return Flag(g.ctx["dynamics-enabled"])


@proc("gimp-image-new", "width:i height:i type:i=0")
def _image_new(g, width, height, kind):
    return Image(g.world, width, height, 8, "gray" if kind == 1 else "rgb")


@proc("gimp-image-new-with-precision", "width:i height:i type:i precision:i")
def _image_new_bits(g, width, height, kind, precision):
    return Image(g.world, width, height, 8 if precision < 200 else 16, "gray" if kind == 1 else "rgb")


@proc("gimp-image-duplicate gimp-channel-ops-duplicate", "I")
def _image_copy(g, image):
    return image.copy()


@proc("gimp-image-delete", "I")
def _image_delete(g, image):
    if not image.own and image not in g.shown:
        image.gone()


@proc("gimp-image-width gimp-image-get-width", "I")
def _image_width(g, image):
    return image.width


@proc("gimp-image-height gimp-image-get-height", "I")
def _image_height(g, image):
    return image.height


@proc("gimp-image-base-type gimp-image-get-base-type", "I")
def _base_type(g, image):
    return {"gray": 1, "indexed": 2}.get(image.mode, 0)


@proc("gimp-image-get-precision", "I")
def _precision(g, image):
    return 250 if image.bits > 8 else 150


@proc("gimp-image-resize", "I width:i height:i x:i=0 y:i=0")
def _image_resize(g, image, width, height, x, y):
    image.crop(width, height, -x, -y, False)


@proc("gimp-image-resize-to-layers", "I")
def _to_layers(g, image):
    boxes = [one.rect for one in image.everything()]
    if boxes:
        left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
        image.crop(max(b[0] + b[2] for b in boxes) - left, max(b[1] + b[3] for b in boxes) - top, left, top, False)


@proc("gimp-image-scale", "I width:i height:i")
def _image_scale(g, image, width, height):
    image.scale(width, height, _HOW.get(int(g.ctx["interpolation"]), "cubic"))


@proc("gimp-image-scale-full", "I width:i height:i how:i")
def _image_scale_full(g, image, width, height, how):
    image.scale(width, height, _HOW.get(how, "cubic"))


@proc("gimp-image-crop", "I width:i height:i x:i=0 y:i=0")
def _image_crop(g, image, width, height, x, y):
    image.crop(width, height, x, y)


@proc("gimp-crop", "I width:i height:i x:i=0 y:i=0")
def _old_crop(g, image, width, height, x, y):
    image.crop(width, height, x, y)


@proc("gimp-image-flip", "I way:i")
def _image_flip(g, image, way):
    image.turn(0, "h" if way == 0 else "v")


@proc("gimp-image-rotate", "I way:i")
def _image_rotate(g, image, way):
    image.turn(way + 1)


@proc("gimp-image-list gimp-get-images")
def _images(g):
    return Array(list(g.world.images.values()))


@proc("gimp-image-get-layers", "I")
def _layers(g, image):
    return Array(image.root)


@proc("gimp-image-get-channels", "I")
def _channels(g, image):
    return Array(image.channels)


@proc("gimp-image-get-vectors gimp-path-list", "I")
def _vectors(g, image):
    return Array(image.paths)


@proc("gimp-image-get-selected-layers gimp-image-get-selected-drawables", "I")
def _selected_layers(g, image):
    return Array([image.active] if image.active is not None else [])


@proc("gimp-image-get-selected-channels", "I")
def _selected_channels(g, image):
    return Array([image.active_channel] if image.active_channel is not None else [])


@proc("gimp-image-get-selected-vectors gimp-image-get-selected-paths", "I")
def _selected_paths(g, image):
    return Array(image.paths[:1])


@proc("gimp-image-set-selected-layers", "I items:M")
def _select_layers(g, image, items):
    image.active, image.active_channel = (items[0] if items else None), None


@proc("gimp-image-get-active-drawable gimp-image-active-drawable", "I")
def _active_drawable(g, image):
    found = image.active_channel or image.active
    return getattr(found, "mask", None) if getattr(found, "editing_mask", False) and getattr(found, "mask", None) is not None else found


@proc("gimp-image-get-active-layer", "I")
def _active_layer(g, image):
    return image.active


@proc("gimp-image-set-active-layer", "I L")
def _set_active_layer(g, image, layer):
    image.active, image.active_channel = layer, None
    return layer


@proc("gimp-image-get-active-channel", "I")
def _active_channel(g, image):
    return image.active_channel


@proc("gimp-image-set-active-channel", "I H")
def _set_active_channel(g, image, channel):
    image.active_channel = channel
    return channel


@proc("gimp-image-unset-active-channel", "I")
def _unset_channel(g, image):
    found, image.active_channel = image.active_channel, None
    return found


@proc("gimp-image-get-active-vectors", "I")
def _active_path(g, image):
    return getattr(image, "active_path", None) or (image.paths[0] if image.paths else None)


@proc("gimp-image-set-active-vectors", "I P")
def _set_active_path(g, image, path):
    image.active_path = path


@proc("gimp-image-get-selection", "I")
def _selection(g, image):
    return g.selection_item(image)


@proc("gimp-image-get-floating-sel gimp-image-floating-selection", "I")
def _floating(g, image):
    return image.floating


@proc("gimp-image-floating-sel-attached-to", "I")
def _attached(g, image):
    return getattr(image.floating, "attached", None)


@proc("gimp-image-pick-color gimp-color-picker", "I D x:n y:n merged:b=0 average:b=0 radius:n=1")
def _pick(g, image, drawable, x, y, merged, average, radius):
    px = image.composed() if merged else drawable._straight()
    x, y = int(x), int(y)
    if not merged:
        x, y = (x - drawable.x, y - drawable.y) if g.newer else (x, y)
    if not (0 <= x < px.shape[1] and 0 <= y < px.shape[0]):
        raise ScriptError("The script wants a color from outside the layer.")
    r = int(radius) if average else 0
    part = floats(px[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1]).reshape(-1, 4)
    return Color(part.mean(0).tolist())


@proc("gimp-image-pick-correlate-layer", "I x:i y:i")
def _layer_at(g, image, x, y):
    return next((one for one in image.everything() if one.visible and 0 <= x - one.x < one.width and 0 <= y - one.y < one.height and one.px[y - one.y, x - one.x, 3] > 63), None)


def _first_place(g, image, item, position) -> None:
    image.insert(item, None if position is None or position < 0 else position)


@proc("gimp-image-add-layer", "I L position:i=-1")
def _add_layer(g, image, layer, position):
    layer.image = image
    image.insert(layer, 0 if position < 0 else position)


@proc("gimp-image-insert-layer", "I L parent:*=- position:i=-1")
def _insert_layer(g, image, layer, parent, position):
    parent = g.item(parent, "T", False) if parent not in (None, 0, -1, False) else None
    layer.image = image
    parent = parent if isinstance(parent, Group) else None
    image.insert(layer, None if position < 0 else position, parent)


@proc("gimp-image-remove-layer gimp-image-remove-item", "I T")
def _remove_layer(g, image, item):
    image.remove(item)


@proc("gimp-image-add-channel", "I H position:i=-1")
def _add_channel(g, image, channel, position):
    image.insert(channel, None if position < 0 else position)
    image.active_channel = channel


@proc("gimp-image-insert-channel", "I H parent:*=- position:i=-1")
def _insert_channel(g, image, channel, _parent, position):
    _add_channel(g, image, channel, position)


@proc("gimp-image-remove-channel", "I H")
def _remove_channel(g, image, channel):
    image.remove(channel)


@proc("gimp-image-add-vectors", "I P position:i=-1")
def _add_path(g, image, path, position):
    image.insert(path, None if position < 0 else position)


@proc("gimp-image-insert-vectors", "I P parent:*=- position:i=-1")
def _insert_path(g, image, path, _parent, position):
    image.insert(path, None if position < 0 else position)


@proc("gimp-image-remove-vectors", "I P")
def _remove_path(g, image, path):
    image.remove(path)


@proc("gimp-image-get-item-position gimp-image-get-layer-position gimp-image-get-channel-position gimp-image-get-vectors-position", "I T")
def _position(g, image, item):
    there = image.siblings(item)
    return there.index(item) if item in there else -1


def _shifted(names: str, where: Callable) -> None:
    def move(g, image, item):
        there = image.siblings(item)
        at = there.index(item)
        image.move(item, min(len(there) - 1, max(0, where(at, len(there)))), item.parent)
        return Flag(1)
    for name in names.split():
        for kind in ("item", "layer", "channel", "vectors"):
            PROCS[name.replace("*", kind)] = Proc(name.replace("*", kind), move, "I T")


_shifted("gimp-image-raise-*", lambda at, _n: at - 1)
_shifted("gimp-image-lower-*", lambda at, _n: at + 1)
_shifted("gimp-image-raise-*-to-top", lambda _at, _n: 0)
_shifted("gimp-image-lower-*-to-bottom", lambda _at, n: n - 1)


@proc("gimp-image-reorder-item", "I T parent:*=- position:i=0")
def _reorder(g, image, item, parent, position):
    parent = g.item(parent, "T", False) if parent not in (None, 0, -1, False) else None
    image.move(item, max(0, position), parent if isinstance(parent, Group) else None)


@proc("gimp-image-flatten", "I")
def _flatten(g, image):
    if image.floating is not None:
        g.anchor(image.floating)
    return image.flatten(g.ctx["background"])


@proc("gimp-image-merge-visible-layers", "I type:i=1")
def _merge_visible(g, image, kind):
    if image.floating is not None:
        g.anchor(image.floating)
    if kind == 3:
        return _flatten(g, image)
    some = [one for one in image.root if one.visible]
    if not some:
        raise ScriptError("There are no visible layers to merge.")
    box = None if kind == 0 else (0, 0, image.width, image.height) if kind == 1 else some[-1].rect
    if kind == 1:
        box = None
    return image.merge([x for one in some for x in [one, *(one.walk() if isinstance(one, Group) else ())]] if any(isinstance(o, Group) for o in some) else some, some[-1].name, box)


@proc("gimp-image-merge-down", "I L type:i=0")
def _merge_down(g, image, layer, kind):
    there = image.siblings(layer)
    below = next((one for one in there[there.index(layer) + 1:] if one.visible), None)
    if below is None:
        raise ScriptError("There is no layer below to merge with.")
    made = image.merge([layer, below], below.name, below.rect if kind == 2 else None, below.mode if not isinstance(below, Group) else "normal")
    return made


@proc("gimp-image-merge-layer-group gimp-group-layer-merge", "I L=-")
def _merge_group(g, image, group):
    return image.merge([group], group.name)


@proc("gimp-layer-group-merge", "L")
def _merge_group_3(g, group):
    return group.image.merge([group], group.name)


@proc("gimp-image-add-layer-mask", "I L mask:H")
def _add_mask_old(g, image, layer, mask):
    _add_mask(g, layer, mask)


@proc("gimp-layer-add-mask", "L mask:H")
def _add_mask(g, layer, mask):
    if mask.px.shape != layer.px.shape[:2]:
        raise ScriptError("The mask does not have the size of its layer.")
    layer.mask, mask.layer, mask.x, mask.y = mask, layer, layer.x, layer.y
    layer.editing_mask = True


@proc("gimp-image-remove-layer-mask", "I L mode:i")
def _remove_mask_old(g, image, layer, mode):
    _remove_mask(g, layer, mode)


@proc("gimp-layer-remove-mask", "L mode:i=0")
def _remove_mask(g, layer, mode):
    layer.apply_mask() if mode == 0 else layer.drop_mask()


@proc("gimp-image-get-resolution", "I")
def _resolution(g, image):
    return image.resolution


@proc("gimp-image-set-resolution", "I x:n y:n")
def _set_resolution(g, image, x, y):
    image.resolution = x, y


@proc("gimp-image-get-filename gimp-image-get-file gimp-image-get-uri gimp-image-get-xcf-file gimp-image-get-exported-uri gimp-image-get-imported-uri", "I")
def _filename(g, image):
    return getattr(image, "path", "")


@proc("gimp-image-set-filename gimp-image-set-file", "I name:s")
def _set_filename(g, image, name):
    image.path, image.name = name, os.path.basename(name)


@proc("gimp-image-get-name", "I")
def _image_name(g, image):
    return image.name


@proc("gimp-image-get-component-active gimp-image-get-component-visible", "I which:i")
def _component(g, image, which):
    return Flag(image.parts[{5: 3}.get(which, which)] if which != 3 else True)


@proc("gimp-image-set-component-active", "I which:i on:b")
def _set_component(g, image, which, on):
    image.parts[{5: 3}.get(which, which)] = on


@proc("gimp-image-get-layer-by-name gimp-image-get-channel-by-name gimp-image-get-vectors-by-name", "I name:s")
def _by_name(g, image, name):
    return next((one for one in [*image.layers(), *image.channels, *image.paths] if one.name == name), None)


@proc("gimp-image-get-layer-by-tattoo gimp-image-get-channel-by-tattoo gimp-image-get-vectors-by-tattoo", "I tattoo:i")
def _by_tattoo(g, image, tattoo):
    return next((one for one in [*image.layers(), *image.channels, *image.paths] if one.id == tattoo), None)


@proc("gimp-image-convert-rgb gimp-convert-rgb", "I")
def _to_rgb(g, image):
    image.mode = "rgb"


@proc("gimp-image-convert-grayscale gimp-convert-grayscale", "I")
def _to_grey(g, image):
    kept, image.selection = image.selection, None
    for one in image.everything():
        kernels.desaturated(one, "luma")
    image.selection, image.mode = kept, "gray"


@proc("gimp-image-convert-indexed gimp-convert-indexed", "I dither:i palette-type:i=0 colors:i=256 alpha:b=0 unused:b=0 palette:s=")
def _to_indexed(g, image, dither, kind, colors, alpha, unused, palette):
    from PIL import Image as Pil
    for one in image.everything():
        rgb = Pil.fromarray(raster.depth.as_bytes(one.px)[..., :3].copy(), "RGB")
        if kind == 3:
            made = rgb.convert("1").convert("RGB")
        elif kind == 2:
            made = rgb.convert("P", palette=Pil.Palette.WEB, dither=Pil.Dither.FLOYDSTEINBERG if dither else Pil.Dither.NONE).convert("RGB")
        else:
            few = rgb.quantize(max(2, min(256, colors)), Pil.Quantize.MEDIANCUT)
            made = rgb.quantize(palette=few, dither=Pil.Dither.FLOYDSTEINBERG if dither else Pil.Dither.NONE).convert("RGB")
        one.px[..., :3] = raster.depth.with_bits(np.array(made), image.bits)
        one.px[..., 3] = np.where(one.px[..., 3] > (127 if image.bits <= 8 else 32767), 255 if image.bits <= 8 else 65535, 0)
        one.touched()
    image.mode = "indexed"


@proc("gimp-image-add-hguide", "I place:i")
def _hguide(g, image, place):
    number = max(image.guides, default=0) + 1
    image.guides[number] = "h", place
    return number


@proc("gimp-image-add-vguide", "I place:i")
def _vguide(g, image, place):
    number = max(image.guides, default=0) + 1
    image.guides[number] = "v", place
    return number


@proc("gimp-image-delete-guide", "I number:i")
def _no_guide(g, image, number):
    image.guides.pop(number, None)


@proc("gimp-image-find-next-guide", "I number:i")
def _next_guide(g, image, number):
    return min((n for n in image.guides if n > number), default=0)


@proc("gimp-image-get-guide-orientation", "I number:i")
def _guide_way(g, image, number):
    return 0 if image.guides[number][0] == "h" else 1


@proc("gimp-image-get-guide-position", "I number:i")
def _guide_place(g, image, number):
    return image.guides[number][1]


@proc("gimp-image-get-colormap gimp-image-get-cmap gimp-image-get-palette", "I")
def _colormap(g, image):
    return Array([])


@proc("gimp-image-select-rectangle", "I op:i x:n y:n width:n height:n")
def _rectangle(g, image, op, x, y, width, height):
    path = QPainterPath()
    path.addRect(QRectF(x, y, width, height))
    g.choose(image, image.filled(path), op)


@proc("gimp-rect-select", "I x:n y:n width:n height:n op:i feather:b=0 radius:n=0")
def _rect_old(g, image, x, y, width, height, op, feather, radius):
    path = QPainterPath()
    path.addRect(QRectF(x, y, width, height))
    g.choose(image, image.filled(path), op, radius if feather else 0)


@proc("gimp-image-select-round-rectangle", "I op:i x:n y:n width:n height:n rx:n ry:n")
def _round_rectangle(g, image, op, x, y, width, height, rx, ry):
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y, width, height), rx, ry)
    g.choose(image, image.filled(path, bool(g.ctx["antialias"])), op)


@proc("gimp-round-rect-select", "I x:n y:n width:n height:n rx:n ry:n op:i antialias:b=1 feather:b=0 rx2:n=0 ry2:n=0")
def _round_old(g, image, x, y, width, height, rx, ry, op, antialias, feather, fx, _fy):
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y, width, height), rx, ry)
    g.choose(image, image.filled(path, antialias), op, fx if feather else 0)


@proc("gimp-image-select-ellipse", "I op:i x:n y:n width:n height:n")
def _ellipse(g, image, op, x, y, width, height):
    path = QPainterPath()
    path.addEllipse(QRectF(x, y, width, height))
    g.choose(image, image.filled(path, bool(g.ctx["antialias"])), op)


@proc("gimp-ellipse-select", "I x:n y:n width:n height:n op:i antialias:b=1 feather:b=0 radius:n=0")
def _ellipse_old(g, image, x, y, width, height, op, antialias, feather, radius):
    path = QPainterPath()
    path.addEllipse(QRectF(x, y, width, height))
    g.choose(image, image.filled(path, antialias), op, radius if feather else 0)


def _polygon(points: list) -> QPainterPath:
    path = QPainterPath()
    for i in range(0, len(points) - 1, 2):
        (path.lineTo if i else path.moveTo)(points[i], points[i + 1])
    path.closeSubpath()
    return path


@proc("gimp-image-select-polygon", "I op:i points:A")
def _select_polygon(g, image, op, points):
    g.choose(image, image.filled(_polygon(points), bool(g.ctx["antialias"])), op)


@proc("gimp-free-select", "I points:A op:i antialias:b=1 feather:b=0 radius:n=0")
def _free_old(g, image, points, op, antialias, feather, radius):
    g.choose(image, image.filled(_polygon(points), antialias), op, radius if feather else 0)


@proc("gimp-image-select-color", "I op:i D C")
def _select_color(g, image, op, drawable, color):
    g.choose(image, image.like(drawable, 0, 0, g.ctx["sample-threshold"], False, bool(g.ctx["sample-merged"]), False, color, bool(g.ctx["antialias"])), op)


@proc("gimp-by-color-select", "D C threshold:n op:i antialias:b=1 feather:b=0 radius:n=0 merged:b=0")
def _by_color_old(g, drawable, color, threshold, op, antialias, feather, radius, merged):
    image = drawable.image
    g.choose(image, image.like(drawable, 0, 0, threshold / 255, False, merged, False, color, antialias), op, radius if feather else 0)


@proc("gimp-by-color-select-full", "D C threshold:n op:i antialias:b=1 feather:b=0 radius:n=0 ry:n=0 merged:b=0 clear:b=0 criterion:i=0")
def _by_color_full(g, drawable, color, threshold, op, antialias, feather, radius, _ry, merged, _clear, _criterion):
    _by_color_old(g, drawable, color, threshold, op, antialias, feather, radius, merged)


@proc("gimp-image-select-contiguous-color", "I op:i D x:n y:n")
def _select_near(g, image, op, drawable, x, y):
    g.choose(image, image.like(drawable, x, y, g.ctx["sample-threshold"], True, bool(g.ctx["sample-merged"]), bool(g.ctx["diagonal-neighbors"]), None, bool(g.ctx["antialias"])), op)


@proc("gimp-fuzzy-select", "D x:n y:n threshold:n op:i antialias:b=1 feather:b=0 radius:n=0 merged:b=0")
def _fuzzy_old(g, drawable, x, y, threshold, op, antialias, feather, radius, merged):
    image = drawable.image
    g.choose(image, image.like(drawable, x, y, threshold / 255, True, merged, False, None, antialias), op, radius if feather else 0)


@proc("gimp-fuzzy-select-full", "D x:n y:n threshold:n op:i antialias:b=1 feather:b=0 radius:n=0 ry:n=0 merged:b=0 clear:b=0 criterion:i=0")
def _fuzzy_full(g, drawable, x, y, threshold, op, antialias, feather, radius, _ry, merged, _clear, _criterion):
    _fuzzy_old(g, drawable, x, y, threshold, op, antialias, feather, radius, merged)


def _plane_of(g, item) -> np.ndarray:
    image = item.image
    if isinstance(item, Path):
        return image.filled(item.outline(), bool(g.ctx["antialias"]))
    if isinstance(item, Group):
        return floats(image.composed([item])[..., 3]).astype(np.float32)
    px = floats(item.px[..., 3] if item.px.ndim == 3 else item.px)
    return image.placed(px, item.x, item.y)


@proc("gimp-image-select-item", "I op:i T")
def _select_item(g, image, op, item):
    g.choose(image, _plane_of(g, item), op)


@proc("gimp-selection-layer-alpha gimp-selection-load gimp-selection-layer-mask", "T")
def _from_item(g, item):
    g.choose(item.image, _plane_of(g, item), 2, 0)


@proc("gimp-selection-combine", "H op:i")
def _combine(g, channel, op):
    g.choose(channel.image, _plane_of(g, channel), op, 0)


@proc("gimp-vectors-to-selection", "P op:i antialias:b=1 feather:b=0 rx:n=0 ry:n=0")
def _path_selection(g, path, op, antialias, feather, rx, _ry):
    g.choose(path.image, path.image.filled(path.outline(), antialias), op, rx if feather else 0)


@proc("gimp-path-to-selection", "I name:s op:i antialias:b=1 feather:b=0 rx:n=0 ry:n=0")
def _old_path_selection(g, image, name, op, antialias, feather, rx, ry):
    _path_selection(g, _by_name(g, image, name), op, antialias, feather, rx, ry)


@proc("gimp-selection-bounds", "I")
def _bounds(g, image):
    there, *box = image.bounds()
    return Flag(there), *box


@proc("gimp-selection-value", "I x:i y:i")
def _value(g, image, x, y):
    return int(round(float(image.selection[y, x]) * 255)) if image.selection is not None and 0 <= x < image.width and 0 <= y < image.height else 0


@proc("gimp-selection-is-empty", "I")
def _is_empty(g, image):
    return Flag(image.selection is None)


@proc("gimp-selection-none gimp-selection-clear", "I")
def _none(g, image):
    image.selection = None


@proc("gimp-selection-all", "I")
def _all(g, image):
    image.selection = np.ones((image.height, image.width), np.float32)


@proc("gimp-selection-invert", "I")
def _invert(g, image):
    image.select(1 - image.selection if image.selection is not None else np.ones((image.height, image.width), np.float32))


@proc("gimp-selection-sharpen", "I")
def _sharpen(g, image):
    if image.selection is not None:
        image.select((image.selection >= 0.5).astype(np.float32))


@proc("gimp-selection-feather", "I radius:n")
def _feather(g, image, radius):
    if image.selection is not None:
        image.select(image.feathered(image.selection, radius))


@proc("gimp-selection-grow", "I by:i")
def _grow(g, image, by):
    image.grow(by)


@proc("gimp-selection-shrink", "I by:i")
def _shrink(g, image, by):
    image.grow(-by)


@proc("gimp-selection-border", "I by:i")
def _border(g, image, by):
    image.border(by)


@proc("gimp-selection-flood", "I")
def _flood(g, image):
    if image.selection is not None:
        from core.skin_maker import selection
        open_ = np.pad(image.selection < 0.5, 1, constant_values=True)
        seeds = np.zeros(open_.shape, bool)
        seeds[0], seeds[-1], seeds[:, 0], seeds[:, -1] = True, True, True, True
        image.select(np.maximum(image.selection, (open_ & ~selection._flood(open_, seeds))[1:-1, 1:-1]))


@proc("gimp-selection-translate", "I dx:i dy:i")
def _move_selection(g, image, dx, dy):
    if image.selection is not None:
        image.select(image.placed(image.selection, dx, dy))


@proc("gimp-selection-save", "I")
def _save_selection(g, image):
    px = np.zeros((image.height, image.width), image.kind) if image.selection is None else whole(image.selection, image.kind)
    return image.insert(Channel(image, "Selection Mask copy", px))


@proc("gimp-selection-float", "D dx:i=0 dy:i=0")
def _float(g, drawable, dx, dy):
    found = g.cut(drawable, True)
    if found is None:
        raise ScriptError("There is nothing selected on this layer.")
    made = g.float_over(drawable, found[0], found[1] + dx, found[2] + dy)
    drawable.image.selection = None
    return made


@proc("gimp-item-is-valid gimp-drawable-is-valid gimp-image-is-valid", "v:*")
def _is_valid(g, v):
    number = v if isinstance(v, (int, float)) else getattr(v, "id", -1)
    return Flag(number in g.world.items or number in g.world.images)


@proc("gimp-image-id-is-valid", "v:*")
def _is_image(g, v):
    return Flag((v if isinstance(v, (int, float)) else getattr(v, "id", -1)) in g.world.images)


def _kind_test(name: str, test: Callable) -> None:
    PROCS[f"gimp-item-is-{name}"] = PROCS[f"gimp-item-id-is-{name}"] = PROCS[f"gimp-drawable-is-{name}"] = Proc(name, lambda g, v: Flag(test(g.item(v, "T", False))), "v:*")


_kind_test("layer", lambda v: isinstance(v, (Layer, Group)))
_kind_test("text-layer", lambda v: isinstance(v, Layer) and bool(v.text))
_kind_test("channel", lambda v: isinstance(v, (Channel, Mask)))
_kind_test("layer-mask", lambda v: isinstance(v, Mask))
_kind_test("selection", lambda v: isinstance(v, SelectionItem))
_kind_test("vectors", lambda v: isinstance(v, Path))
_kind_test("path", lambda v: isinstance(v, Path))
_kind_test("drawable", lambda v: isinstance(v, (Drawable, Group)))
_kind_test("group", lambda v: isinstance(v, Group))
_kind_test("group-layer", lambda v: isinstance(v, Group))


@proc("gimp-layer-is-floating-sel", "L")
def _is_floating(g, layer):
    return Flag(layer is layer.image.floating)


@proc("gimp-item-get-image gimp-drawable-get-image gimp-drawable-image", "T")
def _image_of(g, item):
    return item.image


@proc("gimp-item-get-parent", "T")
def _parent(g, item):
    return item.parent


@proc("gimp-item-get-children", "T")
def _children(g, item):
    return Array(getattr(item, "children", ()))


@proc("gimp-item-get-name gimp-drawable-name gimp-layer-get-name gimp-channel-get-name", "T")
def _name(g, item):
    return item.name


@proc("gimp-item-set-name gimp-drawable-set-name gimp-layer-set-name gimp-channel-set-name", "T name:s")
def _set_name(g, item, name):
    item.name = name


def _kept(name: str, attribute: str, kind: str = "b", default=False) -> None:
    PROCS[f"gimp-item-get-{name}"] = Proc(name, lambda g, item: Flag(getattr(item, attribute, default)) if kind == "b" else getattr(item, attribute, default), "T")
    PROCS[f"gimp-item-set-{name}"] = Proc(name, lambda g, item, v: setattr(item, attribute, v), f"T v:{kind}")


_kept("visible", "visible", "b", True)
_kept("linked", "linked")
_kept("expanded", "expanded", "b", True)
_kept("lock-content", "lock_content")
_kept("lock-position", "lock_position")
_kept("lock-visibility", "lock_visibility")
_kept("color-tag", "color_tag", "i", 0)
for _old, _new in (("gimp-layer-get-visible", "gimp-item-get-visible"), ("gimp-layer-set-visible", "gimp-item-set-visible"), ("gimp-drawable-get-visible", "gimp-item-get-visible"), ("gimp-drawable-set-visible", "gimp-item-set-visible"),
                   ("gimp-layer-get-linked", "gimp-item-get-linked"), ("gimp-layer-set-linked", "gimp-item-set-linked"), ("gimp-drawable-set-linked", "gimp-item-set-linked"), ("gimp-drawable-get-linked", "gimp-item-get-linked")):
    PROCS[_old] = PROCS[_new]


@proc("gimp-item-get-tattoo gimp-drawable-get-tattoo gimp-layer-get-tattoo", "T")
def _tattoo(g, item):
    return getattr(item, "tattoo", item.id)


@proc("gimp-item-set-tattoo", "T v:i")
def _set_tattoo(g, item, v):
    item.tattoo = v


@proc("gimp-item-delete gimp-drawable-delete gimp-layer-delete gimp-channel-delete", "T")
def _delete(g, item):
    there = item.image.siblings(item)
    if item not in there:
        item.gone()


@proc("gimp-drawable-width gimp-drawable-get-width", "D")
def _width(g, d):
    return d.width


@proc("gimp-drawable-height gimp-drawable-get-height", "D")
def _height(g, d):
    return d.height


@proc("gimp-drawable-offsets gimp-drawable-get-offsets", "D")
def _offsets(g, d):
    return d.rect[:2]


@proc("gimp-drawable-type gimp-drawable-type-with-alpha", "D")
def _type(g, d):
    grey_ = d.image.mode == "gray" or not isinstance(d, (Layer, Group))
    return (2 if grey_ else 4 if d.image.mode == "indexed" else 0) + int(isinstance(d, (Layer, Group)) and d.has_alpha)


@proc("gimp-drawable-type-with-alpha", "D")
def _type_alpha(g, d):
    return {"gray": 3, "indexed": 5}.get(d.image.mode, 1)


@proc("gimp-drawable-has-alpha", "D")
def _has_alpha(g, d):
    return Flag(isinstance(d, (Layer, Group)) and d.has_alpha)


@proc("gimp-drawable-is-rgb", "D")
def _is_rgb(g, d):
    return Flag(isinstance(d, (Layer, Group)) and d.image.mode == "rgb")


@proc("gimp-drawable-is-gray", "D")
def _is_gray(g, d):
    return Flag(not isinstance(d, (Layer, Group)) or d.image.mode == "gray")


@proc("gimp-drawable-is-indexed", "D")
def _is_indexed(g, d):
    return Flag(d.image.mode == "indexed")


@proc("gimp-drawable-bpp gimp-drawable-get-bpp", "D")
def _bpp(g, d):
    return ((1 if _is_gray(g, d) else 3) + int(_has_alpha(g, d))) * (2 if d.image.bits > 8 and g.newer else 1)


@proc("gimp-drawable-get-format", "D")
def _format(g, d):
    return ("Y'" if _is_gray(g, d) else "R'G'B'") + ("A" if _has_alpha(g, d) else "") + (" u16" if d.image.bits > 8 else " u8")


@proc("gimp-drawable-mask-bounds", "D")
def _mask_bounds(g, d):
    there, left, top, right, bottom = d.image.bounds()
    if not there:
        return Flag(0), 0, 0, d.width, d.height
    x0, y0, x1, y1 = max(0, left - d.x), max(0, top - d.y), min(d.width, right - d.x), min(d.height, bottom - d.y)
    return (Flag(1), x0, y0, x1, y1) if x1 > x0 and y1 > y0 else (Flag(0), 0, 0, d.width, d.height)


@proc("gimp-drawable-mask-intersect", "D")
def _mask_intersect(g, d):
    there, x0, y0, x1, y1 = _mask_bounds(g, d)
    return Flag(there or d.image.selection is None), x0, y0, x1 - x0, y1 - y0


@proc("gimp-drawable-get-pixel", "D x:i y:i")
def _get_pixel(g, d, x, y):
    if not (0 <= x < d.width and 0 <= y < d.height):
        raise ScriptError(f"There is no pixel {x}, {y} on “{d.name}”.")
    values = [int(v) for v in np.atleast_1d(raster.depth.as_bytes(d.px[y:y + 1, x:x + 1])[0, 0])]
    if len(values) == 4:
        values = (values[:1] if _is_gray(g, d) else values[:3]) + (values[3:] if d.has_alpha else [])
    return Array(values)


@proc("gimp-drawable-set-pixel", "D x:i y:i values:E")
def _set_pixel(g, d, x, y, values):
    values = [float(v) for v in values]
    full = [v / 255 for v in values]
    if d.px.ndim == 3:
        full = ([full[0]] * 3 + full[1:] if len(full) < 3 else full)
        full = full[:4] + [1.0] * (4 - len(full))
        d.px[y, x] = whole(np.array(full, np.float32), d.px.dtype)
    else:
        d.px[y, x] = whole(np.float32(full[0]), d.px.dtype)
    d.touched()


@proc("gimp-drawable-fill", "D fill:*=0")
def _fill(g, d, kind):
    g.fill(d, kind, True)


@proc("gimp-drawable-offset gimp-channel-ops-offset", "D wrap:b fill:i x:i y:i color:C=-")
def _offset(g, d, wrap, fill, x, y, _color=None):
    wrap = wrap or fill == 2
    px = np.roll(d.px, (y, x), (0, 1))
    if not wrap:
        back = np.asarray(g.ctx["background"] if fill == 0 else (0, 0, 0, 0), np.float32)
        color = whole(back, px.dtype) if px.ndim == 3 else whole(back, px.dtype)[0]
        px[:max(0, y)], px[:, :max(0, x)] = color, color
        if y < 0:
            px[y:] = color
        if x < 0:
            px[:, x:] = color
    d.put(Drawable.read(_Texels(px)), True)


class _Texels:

    def __init__(self, px):
        self.px = px


@proc("gimp-drawable-update gimp-drawable-merge-shadow gimp-drawable-free-shadow gimp-displays-flush gimp-image-undo-group-start gimp-image-undo-group-end gimp-image-undo-disable "
      "gimp-image-undo-enable gimp-image-undo-freeze gimp-image-undo-thaw gimp-undo-push-group-start gimp-undo-push-group-end gimp-image-clean-all gimp-image-freeze-layers gimp-image-thaw-layers "
      "gimp-image-freeze-channels gimp-image-thaw-channels gimp-image-freeze-vectors gimp-image-thaw-vectors gimp-image-set-unit gimp-image-set-tattoo-state gimp-brushes-refresh gimp-patterns-refresh "
      "gimp-gradients-refresh gimp-palettes-refresh gimp-fonts-refresh gimp-dynamics-refresh gimp-display-delete gimp-image-set-component-visible gimp-context-set-paint-method-dummy gimp-message-set-handler "
      "gimp-register-magic-load-handler gimp-register-load-handler gimp-register-save-handler gimp-plugin-menu-register gimp-plugin-domain-register gimp-plugin-help-register gimp-plugin-icon-register "
      "gimp-image-grid-set-spacing gimp-image-grid-set-offset gimp-image-grid-set-style gimp-image-grid-set-foreground-color gimp-image-grid-set-background-color gimp-layer-set-edit-mask-dummy "
      "gimp-item-set-lock-content-dummy gimp-floating-sel-rigor gimp-floating-sel-relax gimp-layer-set-composite-mode gimp-layer-set-blend-space gimp-layer-set-composite-space gimp-procedural-db-set-data "
      "gimp-display-present gimp-image-set-colormap gimp-image-set-cmap gimp-image-set-color-profile gimp-image-set-color-profile-from-file gimp-image-convert-color-profile gimp-image-convert-set-dither-matrix "
      "gimp-plugin-set-pdb-error-handler gimp-vectors-stroke-dummy gimp-plugin-enable-precision gimp-help", "")
def _nothing(g):
    return None


@proc("gimp-image-undo-is-enabled", "I")
def _undo_on(g, image):
    return Flag(1)


@proc("gimp-image-is-dirty", "I")
def _dirty(g, image):
    return Flag(1)


@proc("gimp-image-get-unit gimp-image-get-tattoo-state gimp-image-grid-get-style gimp-layer-get-blend-space gimp-layer-get-composite-space gimp-layer-get-composite-mode", "v:*=-")
def _zero(g, v):
    return 0


@proc("gimp-image-convert-precision", "I precision:i")
def _to_precision(g, image, precision):
    bits = 8 if precision < 200 else 16
    if bits == image.bits:
        return
    for one in [*image.everything(), *[m for m in (one.mask for one in image.everything()) if m is not None], *image.channels]:
        one.px = raster.depth.with_bits(one.px, bits)
        one.touched()
    image.bits = bits


@proc("gimp-layer-new", "I a:* b:* c:* d:* opacity:n=100 mode:m=28")
def _layer_new(g, image, a, b, c, d, opacity, mode):
    if isinstance(a, str):
        name, width, height, kind = a, b, c, d
    else:
        width, height, kind, name = a, b, c, d
    layer = Layer(image, str(name), image.empty(int(width), int(height)), opacity=min(1, opacity / 100), mode=mode if mode in raster.blending.MODES else "normal")
    layer.has_alpha = int(kind) % 2 == 1
    if not layer.has_alpha:
        layer.px[..., 3] = 255 if image.bits <= 8 else 65535
    return layer


@proc("gimp-layer-group-new gimp-group-layer-new", "I name:s=-")
def _group_new(g, image, name):
    return Group(image, name or "Layer Group")


@proc("gimp-layer-new-from-drawable", "D I")
def _layer_from(g, d, image):
    if isinstance(d, Group):
        px = d.image.composed([d])
        x, y, w, h = d.rect
        return Layer(image, d.name, px[max(0, y):y + h, max(0, x):x + w].copy(), max(0, x), max(0, y))
    px = d._straight().copy()
    made = Layer(image, d.name + (" copy" if d.image is image else ""), px if px.dtype == image.kind else raster.depth.with_bits(px, image.bits), d.x, d.y)
    if isinstance(d, Layer):
        made.opacity, made.mode, made.has_alpha, made.visible = d.opacity, d.mode, d.has_alpha, d.visible
        made.text = dict(d.text) if d.text else None
        if d.mask is not None:
            made.mask = Mask(made, raster.depth.with_bits(d.mask.px.copy(), image.bits), d.mask.name)
    else:
        made.has_alpha = False
    return made


@proc("gimp-layer-new-from-visible", "I dest:I name:s=-")
def _layer_from_visible(g, image, dest, name):
    px = image.composed()
    return Layer(dest, name or "Visible", px if px.dtype == dest.kind else raster.depth.with_bits(px, dest.bits))


@proc("gimp-layer-copy", "L alpha:b=0")
def _layer_copy(g, layer, alpha):
    made = layer.copy()
    made.name += " copy"
    made.has_alpha = made.has_alpha or alpha
    return made


@proc("gimp-layer-add-alpha", "L")
def _add_alpha(g, layer):
    layer.has_alpha = True


@proc("gimp-layer-flatten", "L")
def _layer_flat(g, layer):
    back = np.asarray(g.ctx["background"][:3], np.float32)
    layer.change(lambda f, rows: np.concatenate([f[..., :3] * f[..., 3:] + back * (1 - f[..., 3:]), np.ones_like(f[..., 3:])], -1), True)
    layer.has_alpha = False


@proc("gimp-layer-scale", "L width:i height:i local:b=0")
def _layer_scale(g, layer, width, height, local):
    _scaled(g, layer, width, height, local, _HOW.get(int(g.ctx["interpolation"]), "cubic"))


@proc("gimp-layer-scale-full", "L width:i height:i local:b how:i")
def _layer_scale_full(g, layer, width, height, local, how):
    _scaled(g, layer, width, height, local, _HOW.get(how, "cubic"))


def _scaled(g, layer, width, height, local, how):
    x, y, w, h = layer.rect
    if isinstance(layer, Group):
        sx, sy = width / w, height / h
        for one in layer.walk():
            if isinstance(one, Layer):
                place = x + (one.x - x) * sx, y + (one.y - y) * sy
                one.scale(max(1, round(one.width * sx)), max(1, round(one.height * sy)), how)
                one.moved_by(place[0] - one.x, place[1] - one.y)
        return
    layer.scale(width, height, how)
    if layer.text:
        layer.text = None
    if local:
        layer.moved_by((w - width) // 2, (h - height) // 2)


@proc("gimp-layer-resize", "L width:i height:i dx:i dy:i")
def _layer_resize(g, layer, width, height, dx, dy):
    layer.resize(width, height, dx, dy, None if layer.has_alpha else g.ctx["background"])


@proc("gimp-layer-resize-to-image-size", "L")
def _to_image_size(g, layer):
    if isinstance(layer, Layer):
        layer.resize(layer.image.width, layer.image.height, layer.x, layer.y, None if layer.has_alpha else g.ctx["background"])


@proc("gimp-layer-translate gimp-item-transform-translate gimp-drawable-translate", "T dx:n dy:n")
def _translate(g, item, dx, dy):
    if isinstance(item, Path):
        return g.transformed(item, np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1]], float))
    if isinstance(item, (Layer, Group)):
        item.moved_by(dx, dy)
    elif isinstance(item, Drawable):
        item.x, item.y = 0, 0
        moved = np.zeros_like(item.px)
        h, w = item.px.shape[:2]
        dx, dy = int(round(dx)), int(round(dy))
        x0, y0, x1, y1 = max(0, dx), max(0, dy), min(w, w + dx), min(h, h + dy)
        if x1 > x0 and y1 > y0:
            moved[y0:y1, x0:x1] = item.px[y0 - dy:y1 - dy, x0 - dx:x1 - dx]
        item.px = moved
        item.touched()
    return item


@proc("gimp-layer-set-offsets", "L x:i y:i")
def _set_offsets(g, layer, x, y):
    layer.moved_by(x - layer.rect[0], y - layer.rect[1])


@proc("gimp-layer-create-mask", "L type:i=0")
def _create_mask(g, layer, kind):
    return g.add_mask(layer, kind)


@proc("gimp-layer-get-mask gimp-layer-mask", "L")
def _get_mask(g, layer):
    return layer.mask


@proc("gimp-layer-from-mask", "H")
def _from_mask(g, mask):
    return getattr(mask, "layer", None)


@proc("gimp-layer-get-opacity gimp-layer-opacity gimp-channel-get-opacity", "T")
def _opacity(g, item):
    return item.opacity * 100


@proc("gimp-layer-set-opacity gimp-channel-set-opacity", "T v:n")
def _set_opacity(g, item, v):
    item.opacity = min(1.0, max(0.0, v / 100))


@proc("gimp-layer-get-mode gimp-layer-mode", "L")
def _mode(g, layer):
    return 61 if layer.mode == "pass" else mode_number(layer.mode)


@proc("gimp-layer-set-mode", "L mode:m")
def _set_mode(g, layer, mode):
    layer.mode = mode if mode in raster.blending.MODES or mode == "pass" and isinstance(layer, Group) else "normal"


@proc("gimp-layer-get-lock-alpha gimp-layer-get-preserve-trans gimp-layer-preserve-trans", "L")
def _lock_alpha(g, layer):
    return Flag(layer.lock_alpha)


@proc("gimp-layer-set-lock-alpha gimp-layer-set-preserve-trans", "L v:b")
def _set_lock_alpha(g, layer, v):
    layer.lock_alpha = v


@proc("gimp-layer-get-apply-mask gimp-layer-apply-mask", "L")
def _mask_on(g, layer):
    return Flag(layer.mask_on)


@proc("gimp-layer-set-apply-mask", "L v:b")
def _set_mask_on(g, layer, v):
    layer.mask_on = v


@proc("gimp-layer-get-edit-mask gimp-layer-get-show-mask gimp-layer-edit-mask gimp-layer-show-mask", "L")
def _edit_mask(g, layer):
    return Flag(getattr(layer, "editing_mask", False))


@proc("gimp-layer-set-edit-mask", "L v:b")
def _set_edit_mask(g, layer, v):
    layer.editing_mask = v


@proc("gimp-layer-set-show-mask", "L v:b")
def _set_show_mask(g, layer, v):
    return None


@proc("gimp-channel-new", "I a:* b:* c:* opacity:n=50 color:C=black")
def _channel_new(g, image, a, b, c, opacity, color):
    name, width, height = (a, b, c) if isinstance(a, str) else (c, a, b)
    return Channel(image, str(name), image.empty(int(width), int(height), 1), g.color(color)[:3], opacity / 100)


@proc("gimp-channel-new-from-component", "I which:i name:s")
def _channel_from(g, image, which, name):
    px = image.composed()
    plane = px[..., {5: 3}.get(which, min(which, 2))] if which != 3 else whole(raster.grey(floats(px)), px.dtype)
    return Channel(image, name, plane.copy())


@proc("gimp-channel-copy", "H")
def _channel_copy(g, channel):
    return Channel(channel.image, channel.name + " copy", channel.px.copy(), getattr(channel, "color", (1, 0, 0)), getattr(channel, "opacity", 0.5))


@proc("gimp-channel-combine-masks", "H other:H op:i x:i=0 y:i=0")
def _channel_combine(g, channel, other, op, x, y):
    a, b = floats(channel.px), np.zeros(channel.px.shape, np.float32)
    source = floats(other.px)
    x0, y0, x1, y1 = max(0, x), max(0, y), min(a.shape[1], x + source.shape[1]), min(a.shape[0], y + source.shape[0])
    if x1 > x0 and y1 > y0:
        b[y0:y1, x0:x1] = source[y0 - y:y1 - y, x0 - x:x1 - x]
    channel.px[:] = whole({0: np.maximum, 1: lambda p, q: np.minimum(p, 1 - q), 3: np.minimum}.get(op, lambda p, q: q)(a, b), channel.px.dtype)
    channel.touched()


@proc("gimp-channel-get-color", "H")
def _channel_color(g, channel):
    return Color((*channel.color[:3], 1))


@proc("gimp-channel-set-color", "H C")
def _set_channel_color(g, channel, color):
    channel.color = color[:3]


@proc("gimp-edit-copy gimp-drawable-edit-copy", "M")
def _copy(g, ds):
    found = g.cut(ds[0], False) if isinstance(ds[0], Drawable) else (ds[0].image.composed([ds[0]]), 0, 0)
    g.clipboard = found or g.clipboard
    return Flag(found is not None)


@proc("gimp-edit-cut", "M")
def _cut(g, ds):
    found = g.cut(ds[0], True)
    g.clipboard = found or g.clipboard
    return Flag(found is not None)


@proc("gimp-edit-copy-visible", "I")
def _copy_visible(g, image):
    there, left, top, right, bottom = image.bounds()
    px = image.composed()[top:bottom, left:right].copy()
    if there:
        px[..., 3] = whole(floats(px[..., 3]) * image.selection[top:bottom, left:right], px.dtype)
    g.clipboard = px, left, top
    return Flag(1)


def _paste_at(g, d, into: bool, found: Optional[tuple]):
    if found is None:
        raise ScriptError("The script wants to paste, but nothing was copied.")
    px, _x, _y = found
    image = d.image
    there, left, top, right, bottom = image.bounds()
    if not there:
        left, top, right, bottom = d.x, d.y, d.x + d.width, d.y + d.height
    x, y = left + (right - left - px.shape[1]) // 2, top + (bottom - top - px.shape[0]) // 2
    px = px.copy()
    if into and there:
        px[..., 3] = whole(floats(px[..., 3]) * image.part_of(image.selection, x, y, px.shape[1], px.shape[0]), px.dtype)
    made = g.float_over(d, px, x, y, "Pasted Layer")
    if not into or there:
        image.selection = None
    return made


@proc("gimp-edit-paste", "D into:b=0")
def _paste(g, d, into):
    made = _paste_at(g, d, into, g.clipboard)
    return Array([made]) if g.newer else made


def _as_new(g, found) -> Image:
    if found is None:
        raise ScriptError("The script wants to paste, but nothing was copied.")
    image = Image(g.world, found[0].shape[1], found[0].shape[0], 16 if found[0].dtype == np.uint16 else 8)
    image.insert(Layer(image, "Pasted Layer", found[0].copy()))
    return image


@proc("gimp-edit-paste-as-new gimp-edit-paste-as-new-image")
def _paste_new(g):
    return _as_new(g, g.clipboard)


@proc("gimp-edit-named-copy gimp-edit-named-cut", "M name:s")
def _named_copy(g, ds, name):
    g.buffers[name] = g.cut(ds[0], False)
    return name


@proc("gimp-edit-named-cut", "M name:s")
def _named_cut(g, ds, name):
    g.buffers[name] = g.cut(ds[0], True)
    return name


@proc("gimp-edit-named-copy-visible", "I name:s")
def _named_visible(g, image, name):
    kept = g.clipboard
    _copy_visible(g, image)
    g.buffers[name], g.clipboard = g.clipboard, kept
    return name


@proc("gimp-edit-named-paste", "D name:s into:b=0")
def _named_paste(g, d, name, into):
    return _paste_at(g, d, into, g.buffers.get(name))


@proc("gimp-edit-named-paste-as-new gimp-edit-named-paste-as-new-image", "name:s")
def _named_new(g, name):
    return _as_new(g, g.buffers.get(name))


@proc("gimp-buffers-get-list gimp-buffers-get-name-list", "filter:s=")
def _buffers(g, _filter):
    return Array(list(g.buffers))


@proc("gimp-buffer-delete", "name:s")
def _buffer_delete(g, name):
    g.buffers.pop(name, None)


@proc("gimp-buffer-get-width", "name:s")
def _buffer_width(g, name):
    return g.buffers[name][0].shape[1]


@proc("gimp-buffer-get-height", "name:s")
def _buffer_height(g, name):
    return g.buffers[name][0].shape[0]


@proc("gimp-edit-clear gimp-drawable-edit-clear", "D")
def _clear(g, d):
    if isinstance(d, Layer) and d.has_alpha:
        d.change(lambda f, rows: np.concatenate([f[..., :3], np.zeros_like(f[..., 3:])], -1))
    else:
        g.fill(d, 1, False) if isinstance(d, Layer) else d.change(lambda f, rows: np.zeros_like(f))
    return Flag(1)


@proc("gimp-edit-fill gimp-drawable-edit-fill", "D fill:*=0")
def _edit_fill(g, d, kind):
    source = g.source(d, kind)
    if not callable(source) and source[3] == 0:
        _clear(g, d)
    else:
        painted(d, source, None, mode_name(g.ctx["paint-mode"]), g.ctx["opacity"] / 100)
    return Flag(1)


@proc("gimp-edit-bucket-fill gimp-bucket-fill", "D fill:i mode:m opacity:n threshold:n=255 merged:b=0 x:n=0 y:n=0")
def _bucket(g, d, kind, mode, opacity, threshold, merged, x, y):
    _bucket_full(g, d, kind, mode, opacity, threshold, merged, True, 0, x, y)


@proc("gimp-edit-bucket-fill-full", "D fill:i mode:m opacity:n threshold:n merged:b transparent:b criterion:i x:n y:n")
def _bucket_full(g, d, kind, mode, opacity, threshold, merged, _transparent, _criterion, x, y):
    source = g.patterned(d) if kind == 2 else np.asarray(g.ctx["foreground" if kind == 0 else "background"], np.float32)
    cover = None
    image = d.image
    if image.selection is None:
        cover = image.part_of(image.like(d, x, y, threshold / 255, True, merged), d.x, d.y, d.width, d.height)
    painted(d, source, cover, mode, opacity / 100)


@proc("gimp-drawable-edit-bucket-fill", "D fill:i x:n y:n")
def _bucket_new(g, d, kind, x, y):
    image, source = d.image, g.source(d, kind)
    cover = image.part_of(image.like(d, x, y, g.ctx["sample-threshold"], True, bool(g.ctx["sample-merged"]), bool(g.ctx["diagonal-neighbors"]), None, bool(g.ctx["antialias"])), d.x, d.y, d.width, d.height)
    painted(d, source, cover, mode_name(g.ctx["paint-mode"]), g.ctx["opacity"] / 100)


def _blend(g, d, colors, mode, form, opacity, offset, repeat, reverse, x1, y1, x2, y2):
    form = _FORMS.get(int(form), "linear")
    cover = None
    if form.startswith("burst"):
        from core.skin_maker.scripts.gimp_filters import distance
        plane = np.ones((d.height, d.width), np.float32) if d.image.selection is None else d.image.part_of(d.image.selection, d.x, d.y, d.width, d.height)
        far = distance(plane >= 0.5)
        t = 1 - far / max(1.0, float(far.max()))
        t = np.sqrt(np.maximum(0, 1 - (1 - t) ** 2)) if form == "burst_sphere" else 1 - np.sqrt(np.maximum(0, 1 - t ** 2)) if form == "burst_dimple" else t
        t = 1 - t if reverse else t

        def source(rows):
            return colors(t[rows])
    else:
        source = raster.gradient(colors, form, (x1, y1), (x2, y2), 0, d.width, {1: "wrap", 2: "mirror"}.get(int(repeat), "none"), bool(reverse), min(0.99, offset / 100))
    painted(d, source, cover, mode, opacity / 100)


@proc("gimp-edit-blend gimp-blend", "D blend:i mode:m form:i opacity:n offset:n repeat:i reverse:b supersample:b depth:n threshold:n dither:b x1:n y1:n x2:n y2:n")
def _edit_blend(g, d, blend, mode, form, opacity, offset, repeat, reverse, _super, _depth, _threshold, _dither, x1, y1, x2, y2):
    colors = g.gradient(("FG to BG (RGB)", "FG to BG (HSV clockwise hue)", "FG to Transparent", None)[int(blend) % 4])
    _blend(g, d, colors, mode, form, opacity, offset, repeat, reverse, x1, y1, x2, y2)


@proc("gimp-drawable-edit-gradient-fill", "D form:i offset:n supersample:b depth:n threshold:n dither:b x1:n y1:n x2:n y2:n")
def _gradient_fill(g, d, form, offset, _super, _depth, _threshold, _dither, x1, y1, x2, y2):
    _blend(g, d, g.gradient(), mode_name(g.ctx["paint-mode"]), form, g.ctx["opacity"], offset, g.ctx["gradient-repeat-mode"], g.ctx["gradient-reverse"], x1, y1, x2, y2)


def _selection_path(g, image) -> QPainterPath:
    from core.skin_maker.tracing import outline_path
    plane = np.ones((image.height, image.width), np.float32) if image.selection is None else image.selection
    return outline_path(plane >= 0.5)


@proc("gimp-edit-stroke gimp-drawable-edit-stroke-selection", "D")
def _stroke(g, d):
    kept, d.image.selection = d.image.selection, None
    path_image = d.image
    path_image.selection = kept
    path = _selection_path(g, path_image)
    path_image.selection = None
    try:
        g.stroke(d, path)
    finally:
        path_image.selection = kept
    return Flag(1)


@proc("gimp-edit-stroke-vectors gimp-drawable-edit-stroke-item", "D T")
def _stroke_item(g, d, item):
    if isinstance(item, Path):
        g.stroke(d, item.outline())
    else:
        kept = d.image.selection
        d.image.select(_plane_of(g, item))
        path = _selection_path(g, d.image)
        d.image.selection = kept
        g.stroke(d, path)


@proc("gimp-path-stroke-current", "I")
def _stroke_current(g, image):
    g.stroke(image.active, image.paths[0].outline())


@proc("gimp-floating-sel-anchor", "L")
def _anchor(g, layer):
    g.anchor(layer)


@proc("gimp-floating-sel-to-layer", "L")
def _to_layer(g, layer):
    layer.image.floating = None
    layer.name = "Pasted Layer" if layer.name == "Floating Selection" else layer.name


@proc("gimp-floating-sel-remove", "L")
def _float_remove(g, layer):
    layer.image.remove(layer)


@proc("gimp-floating-sel-attach", "L D")
def _attach(g, layer, d):
    layer.attached, d.image.floating = d, layer


@proc("gimp-pencil", "D strokes:A")
def _pencil(g, d, points):
    g.paint(d, points, np.asarray(g.ctx["foreground"], np.float32), hard=True)


@proc("gimp-paintbrush", "D fade:n strokes:A method:i=0 gradient-length:n=0")
def _paintbrush(g, d, _fade, points, method, _length):
    g.paint(d, points, np.asarray(g.ctx["foreground"], np.float32), builds=method == 1)


@proc("gimp-paintbrush-default gimp-airbrush-default", "D strokes:A")
def _paintbrush_default(g, d, points):
    g.paint(d, points, np.asarray(g.ctx["foreground"], np.float32))


@proc("gimp-airbrush", "D pressure:n strokes:A")
def _airbrush(g, d, pressure, points):
    kept, g.ctx["opacity"] = g.ctx["opacity"], g.ctx["opacity"] * pressure / 100
    g.paint(d, points, np.asarray(g.ctx["foreground"], np.float32), builds=True)
    g.ctx["opacity"] = kept


@proc("gimp-eraser", "D strokes:A hardness:i=0 method:i=0")
def _eraser(g, d, points, hardness, _method):
    g.erase(d, points, hardness == 0)


@proc("gimp-eraser-default", "D strokes:A")
def _eraser_default(g, d, points):
    g.erase(d, points)


def _clone_from(g, d, source, kind, sx, sy, points):
    if kind == 1:
        g.paint(d, points, g.patterned(d))
        return
    f, dx, dy = source.read(), int(round(sx - points[0])), int(round(sy - points[1]))

    def rows_of(rows):
        y, x = np.arange(rows.start, rows.stop) + dy, np.arange(d.width) + dx
        there = ((y >= 0) & (y < source.height))[:, None] & ((x >= 0) & (x < source.width))[None]
        return f[np.clip(y, 0, source.height - 1)[:, None], np.clip(x, 0, source.width - 1)[None]] * there[..., None]
    g.paint(d, points, rows_of)


@proc("gimp-clone", "D source:D type:i x:n y:n strokes:A")
def _clone(g, d, source, kind, x, y, points):
    _clone_from(g, d, source, kind, x, y, points)


@proc("gimp-clone-default", "D strokes:A")
def _clone_default(g, d, points):
    _clone_from(g, d, d, 0, points[0], points[1], points)


@proc("gimp-heal", "D source:D x:n y:n strokes:A")
def _heal(g, d, source, x, y, points):
    f, blur = source.read(), max(1.0, g.ctx["brush-size"] / 4)
    there = d.read()
    light = np.stack([raster.blurred(there[..., i], blur, blur) for i in range(3)], -1)
    from_ = np.stack([raster.blurred(f[..., i], blur, blur) for i in range(3)], -1)
    dx, dy = int(round(x - points[0])), int(round(y - points[1]))

    def rows_of(rows):
        iy, ix = np.clip(np.arange(rows.start, rows.stop) + dy, 0, source.height - 1)[:, None], np.clip(np.arange(d.width) + dx, 0, source.width - 1)[None]
        return np.concatenate([np.clip(f[iy, ix, :3] - from_[iy, ix] + light[rows], 0, 1), there[rows][..., 3:]], -1)
    g.paint(d, points, rows_of)


@proc("gimp-heal-default gimp-dodgeburn-default", "D strokes:A")
def _no_default(g, d, points):
    return None


@proc("gimp-convolve", "D pressure:n type:i strokes:A")
def _convolve(g, d, pressure, kind, points):
    f, r = d.read(), max(0.5, pressure / 25)
    soft = np.stack([raster.blurred(f[..., i], r, r) for i in range(4)], -1)
    g.paint(d, points, soft if kind == 0 else np.clip(f + (f - soft) * 1.5, 0, 1), "replace")


@proc("gimp-convolve-default", "D strokes:A")
def _convolve_default(g, d, points):
    _convolve(g, d, 50, 0, points)


@proc("gimp-dodgeburn", "D exposure:n type:i mode:i strokes:A")
def _dodgeburn(g, d, exposure, kind, mode, points):
    f, share = d.read(), exposure / 100
    rgb = f[..., :3]
    weight = ((1 - rgb) ** 2, 4 * rgb * (1 - rgb) + 0.2, rgb ** 2)[int(mode) % 3] * share
    made = np.concatenate([np.clip(rgb + (1 - rgb) * weight * 0.5 if kind == 0 else rgb * (1 - weight * 0.5), 0, 1), f[..., 3:]], -1)
    g.paint(d, points, made, "replace")


@proc("gimp-smudge", "D pressure:n strokes:A")
def _smudge(g, d, pressure, points):
    dab, gap = g.brush()
    dab = dab if dab.ndim == 2 else dab[..., 3]
    f = d.read()
    h, w = dab.shape
    held, rate = None, min(0.98, pressure / 100)
    for x, y in raster.along(list(zip(points[::2], points[1::2])), max(1.0, gap / 2)):
        left, top = int(x) - w // 2, int(y) - h // 2
        iy, ix = np.clip(np.arange(top, top + h), 0, d.height - 1)[:, None], np.clip(np.arange(left, left + w), 0, d.width - 1)[None]
        here = f[iy, ix]
        if held is not None:
            held = held * rate + here * (1 - rate)
            x0, y0, x1, y1 = max(0, left), max(0, top), min(d.width, left + w), min(d.height, top + h)
            if x1 > x0 and y1 > y0:
                part = (slice(y0 - top, y1 - top), slice(x0 - left, x1 - left))
                share = dab[part][..., None]
                f[y0:y1, x0:x1] = f[y0:y1, x0:x1] * (1 - share) + held[part] * share
        else:
            held = here
    d.put(f)


@proc("gimp-smudge-default", "D strokes:A")
def _smudge_default(g, d, points):
    _smudge(g, d, 50, points)


def _around(x: float, y: float, matrix: np.ndarray) -> np.ndarray:
    return np.array([[1, 0, x], [0, 1, y], [0, 0, 1]], float) @ matrix @ np.array([[1, 0, -x], [0, 1, -y], [0, 0, 1]], float)


def quad(box: tuple, corners: list) -> np.ndarray:
    left, top, width, height = box
    rows, out = [], []
    for (u, v), (x, y) in zip(((0, 0), (1, 0), (0, 1), (1, 1)), zip(corners[::2], corners[1::2])):
        u, v = left + u * width, top + v * height
        rows += [[u, v, 1, 0, 0, 0, -u * x, -v * x], [0, 0, 0, u, v, 1, -u * y, -v * y]]
        out += [x, y]
    return np.append(np.linalg.solve(np.array(rows, float), np.array(out, float)), 1).reshape(3, 3)


def _box_of(g, item) -> tuple:
    if isinstance(item, Path):
        r = item.outline().boundingRect()
        return r.x(), r.y(), r.width(), r.height()
    there, left, top, right, bottom = item.image.bounds()
    return (left, top, right - left, bottom - top) if there and isinstance(item, Drawable) else item.rect


def _forward(g, matrix: np.ndarray) -> np.ndarray:
    return np.linalg.inv(matrix) if int(g.ctx["transform-direction"]) == 1 else matrix


@proc("gimp-item-transform-flip-simple gimp-drawable-transform-flip-simple", "T way:i auto:b=1 axis:n=0 clip:*=-")
def _flip_simple(g, item, way, auto, axis, _clip):
    x, y, w, h = _box_of(g, item)
    whole_ = isinstance(item, Layer) and item.image.selection is None and (auto or abs(axis - (x + w / 2 if way == 0 else y + h / 2)) < 1e-6)
    if whole_:
        item.turned(0, "h" if way == 0 else "v")
        return item
    middle = (x + w / 2 if way == 0 else y + h / 2) if auto else axis
    return g.transformed(item, _around(middle, 0, np.diag([-1.0, 1, 1])) if way == 0 else _around(0, middle, np.diag([1.0, -1, 1])), None if _clip is None else int(_clip), "none")


@proc("gimp-flip", "D way:i")
def _flip_old(g, d, way):
    return _flip_simple(g, d, way, True, 0, None)


@proc("gimp-item-transform-flip", "T x0:n y0:n x1:n y1:n")
def _flip_line(g, item, x0, y0, x1, y1):
    turn = 2 * math.atan2(y1 - y0, x1 - x0)
    return g.transformed(item, _forward(g, _around(x0, y0, np.array([[math.cos(turn), math.sin(turn), 0], [math.sin(turn), -math.cos(turn), 0], [0, 0, 1]]))))


@proc("gimp-item-transform-rotate-simple gimp-drawable-transform-rotate-simple", "T way:i auto:b=1 x:n=0 y:n=0 clip:*=-")
def _rotate_simple(g, item, way, auto, cx, cy, _clip):
    x, y, w, h = _box_of(g, item)
    if auto:
        cx, cy = x + w / 2, y + h / 2
    if isinstance(item, Layer) and item.image.selection is None:
        quarters = way + 1
        turn = ((1, 0), (0, 1), (-1, 0), (0, -1))[quarters % 4]
        corners = [(cx + (px - cx) * turn[0] - (py - cy) * turn[1], cy + (px - cx) * turn[1] + (py - cy) * turn[0]) for px, py in ((x, y), (x + w, y + h))]
        item.turned(quarters)
        item.moved_by(math.floor(min(corners[0][0], corners[1][0])) - item.x, math.floor(min(corners[0][1], corners[1][1])) - item.y)
        item.text = None
        return item
    c, s = ((0, 1), (-1, 0), (0, -1))[way % 3]
    return g.transformed(item, _around(cx, cy, np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], float)), None, "none")


@proc("gimp-item-transform-rotate gimp-drawable-transform-rotate-default", "T angle:n auto:b=1 x:n=0 y:n=0")
def _rotate(g, item, angle, auto, cx, cy):
    x, y, w, h = _box_of(g, item)
    if auto:
        cx, cy = x + w / 2, y + h / 2
    return g.transformed(item, _forward(g, _around(cx, cy, np.array([[math.cos(angle), -math.sin(angle), 0], [math.sin(angle), math.cos(angle), 0], [0, 0, 1]]))))


@proc("gimp-rotate", "D interpolation:b angle:n")
def _rotate_old(g, d, interpolation, angle):
    return g.transformed(d, _around(*(lambda b: (b[0] + b[2] / 2, b[1] + b[3] / 2))(_box_of(g, d)), np.array([[math.cos(angle), -math.sin(angle), 0], [math.sin(angle), math.cos(angle), 0], [0, 0, 1]])), 0,
                         "cubic" if interpolation else "none")


@proc("gimp-drawable-transform-rotate", "D angle:n auto:b x:n y:n direction:i interpolation:i supersample:b recursion:i clip:i")
def _rotate_210(g, d, angle, auto, x, y, direction, interpolation, _s, _r, clip):
    kept = dict(g.ctx)
    g.ctx.update({"transform-direction": direction, "interpolation": interpolation, "transform-resize": clip})
    made = _rotate(g, d, angle, auto, x, y)
    g.ctx = kept
    return made


@proc("gimp-item-transform-scale gimp-drawable-transform-scale-default", "T x0:n y0:n x1:n y1:n")
def _scale_to(g, item, x0, y0, x1, y1):
    x, y, w, h = _box_of(g, item)
    return g.transformed(item, _forward(g, np.array([[(x1 - x0) / max(1e-6, w), 0, x0 - x * (x1 - x0) / max(1e-6, w)], [0, (y1 - y0) / max(1e-6, h), y0 - y * (y1 - y0) / max(1e-6, h)], [0, 0, 1]], float)))


@proc("gimp-scale", "D interpolation:b x0:n y0:n x1:n y1:n")
def _scale_old(g, d, _interpolation, x0, y0, x1, y1):
    return _scale_to(g, d, x0, y0, x1, y1)


@proc("gimp-drawable-transform-scale", "D x0:n y0:n x1:n y1:n direction:i=0 interpolation:i=2 supersample:b=0 recursion:i=3 clip:i=0")
def _scale_210(g, d, x0, y0, x1, y1, direction, interpolation, _s, _r, clip):
    kept = dict(g.ctx)
    g.ctx.update({"transform-direction": direction, "interpolation": interpolation, "transform-resize": clip})
    made = _scale_to(g, d, x0, y0, x1, y1)
    g.ctx = kept
    return made


@proc("gimp-item-transform-perspective gimp-drawable-transform-perspective-default gimp-drawable-transform-perspective", "T x0:n y0:n x1:n y1:n x2:n y2:n x3:n y3:n")
def _perspective(g, item, *corners):
    return g.transformed(item, _forward(g, quad(_box_of(g, item), list(corners))))


@proc("gimp-perspective", "D interpolation:b x0:n y0:n x1:n y1:n x2:n y2:n x3:n y3:n")
def _perspective_old(g, d, _interpolation, *corners):
    return _perspective(g, d, *corners)


@proc("gimp-item-transform-shear gimp-drawable-transform-shear-default gimp-drawable-transform-shear", "T way:i magnitude:n")
def _shear(g, item, way, magnitude):
    x, y, w, h = _box_of(g, item)
    share = magnitude / max(1e-6, h if way == 0 else w)
    return g.transformed(item, _forward(g, _around(x + w / 2, y + h / 2, np.array([[1, share if way == 0 else 0, 0], [0 if way == 0 else share, 1, 0], [0, 0, 1]], float))))


@proc("gimp-shear", "D interpolation:b way:i magnitude:n")
def _shear_old(g, d, _interpolation, way, magnitude):
    return _shear(g, d, way, magnitude)


@proc("gimp-item-transform-2d gimp-drawable-transform-2d-default gimp-drawable-transform-2d", "T sx:n sy:n scale-x:n scale-y:n angle:n dx:n dy:n")
def _transform_2d(g, item, sx, sy, scale_x, scale_y, angle, dx, dy):
    c, s = math.cos(angle), math.sin(angle)
    return g.transformed(item, _forward(g, np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1]], float) @ np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]) @ np.diag([scale_x, scale_y, 1]) @ np.array([[1, 0, -sx], [0, 1, -sy], [0, 0, 1]], float)))


@proc("gimp-item-transform-matrix gimp-drawable-transform-matrix-default gimp-drawable-transform-matrix", "T a:n b:n c:n d:n e:n f:n g:n h:n i:n")
def _transform_matrix(g, item, *numbers):
    return g.transformed(item, _forward(g, np.array(numbers[:9], float).reshape(3, 3)))


def _text_size(image, size: float, unit: int) -> float:
    per = _UNITS.get(int(unit), 0)
    return size * per * image.resolution[1] if per else size


def _font_name(v) -> str:
    return Gimp.name_of(v)


@proc("gimp-text-fontname", "I drawable:* x:n y:n text:s border:i antialias:b size:n unit:i font:*")
def _text(g, image, drawable, x, y, text, border, antialias, size, unit, font):
    return _text_made(g, image, drawable, x, y, text, border, antialias, _text_size(image, size, 0 if unit == 0 else 3), font)


@proc("gimp-text-font", "I drawable:* x:n y:n text:s border:i antialias:b size:n font:*")
def _text_3(g, image, drawable, x, y, text, border, antialias, size, font):
    return _text_made(g, image, drawable, x, y, text, border, antialias, size, font)


@proc("gimp-text", "I drawable:* x:n y:n text:s border:i antialias:b size:n unit:i foundry:s=* family:s=Sans weight:s=medium slant:s=r a:s=* b:s=* c:s=* d:s=*")
def _text_oldest(g, image, drawable, x, y, text, border, antialias, size, unit, _foundry, family, weight, slant, *_rest):
    font = family + (" Bold" if "bold" in weight else "") + (" Italic" if slant in ("i", "o") else "")
    return _text_made(g, image, drawable, x, y, text, border, antialias, size, font)


def _text_made(g, image, drawable, x, y, text, border, antialias, size, font):
    target = g.item(drawable, "D", False) if drawable not in (None, -1) else None
    layer = Layer(image, text.split("\n")[0][:30] or "Text", image.empty(1, 1), int(x) + max(0, border), int(y) + max(0, border))
    layer.text = {"text": text, "font": _font_name(font), "size": size, "color": g.ctx["foreground"], "smooth": bool(antialias), "align": "left"}
    raster.draw_text(layer)
    if border > 0:
        layer.resize(layer.width + 2 * border, layer.height + 2 * border, border, border)
    if target is None:
        return image.insert(layer, 0)
    layer.gone()
    return g.float_over(target, layer.px, layer.x, layer.y)


@proc("gimp-text-get-extents-fontname", "text:s size:n unit:i font:*")
def _extents(g, text, size, _unit, font):
    return _extents_3(g, text, size, font)


@proc("gimp-text-get-extents-font", "text:s size:n font:*")
def _extents_3(g, text, size, font):
    _path, width, height, ascent = raster.text_outline({"text": text, "font": _font_name(font), "size": size})
    return math.ceil(width), math.ceil(height), math.ceil(ascent), -math.ceil(height - ascent)


@proc("gimp-text-get-extents", "text:s size:n unit:i foundry:s=* family:s=Sans weight:s=medium slant:s=r")
def _extents_old(g, text, size, _unit, _foundry, family, weight, slant):
    return _extents_3(g, text, size, family)


@proc("gimp-text-layer-new", "I text:s font:* size:n unit:*=0")
def _text_layer(g, image, text, font, size, unit):
    layer = Layer(image, text.split("\n")[0][:30] or "Text", image.empty(1, 1))
    layer.text = {"text": text, "font": _font_name(font), "size": _text_size(image, size, unit if isinstance(unit, (int, float)) else 0), "color": g.ctx["foreground"], "smooth": True, "align": "left"}
    raster.draw_text(layer)
    return layer


def _text_part(names: str, key: str, kind: str, into: Callable = lambda v: v, back: Callable = lambda v: v, default=0) -> None:
    def put(g, layer, v, *_more):
        if not layer.text:
            raise ScriptError("This is no text layer (any more).")
        layer.text[key] = into(v)
        raster.draw_text(layer)
    PROCS[f"gimp-text-layer-set-{names}"] = Proc(names, put, f"L v:{kind} more:*=-")
    PROCS[f"gimp-text-layer-get-{names}"] = Proc(names, lambda g, layer: back((layer.text or {}).get(key, default)), "L")


_ALIGN = {0: "left", 1: "right", 2: "center", 3: "left"}
_text_part("text", "text", "s", default="")
_text_part("markup", "text", "s", lambda v: re.sub(r"<[^>]*>", "", v), default="")
_text_part("font", "font", "s", default="Sans")
_text_part("antialias", "smooth", "b", back=lambda v: Flag(v))
_text_part("color", "color", "C", default=Color((0, 0, 0, 1)))
_text_part("justification", "align", "i", lambda v: _ALIGN.get(v, "left"), lambda v: {"left": 0, "right": 1, "center": 2}.get(v, 0), "left")
_text_part("indent", "indent", "n")
_text_part("line-spacing", "line_spacing", "n")
_text_part("letter-spacing", "spacing", "n")
_text_part("kerning", "kerning", "b")
_text_part("hint-style", "hint", "i")
_text_part("language", "language", "s", default="en")
_text_part("base-direction", "direction", "i")


@proc("gimp-text-layer-set-font-size", "L size:n unit:*=0")
def _font_size(g, layer, size, unit):
    layer.text["size"] = _text_size(layer.image, size, unit if isinstance(unit, (int, float)) else 0)
    raster.draw_text(layer)


@proc("gimp-text-layer-get-font-size", "L")
def _get_font_size(g, layer):
    return float(layer.text["size"]), 0


@proc("gimp-text-layer-resize", "L width:n height:n")
def _text_box(g, layer, width, height):
    layer.text["box"] = width, height
    raster.draw_text(layer)


@proc("gimp-vectors-new", "I name:s")
def _path_new(g, image, name):
    return Path(image, name)


@proc("gimp-vectors-copy", "P")
def _path_copy(g, path):
    return Path(path.image, path.name + " copy", list(path.strokes.values()))


@proc("gimp-vectors-new-from-text-layer", "I L")
def _path_from_text(g, image, layer):
    if not layer.text:
        raise ScriptError("This is no text layer (any more).")
    path = Path(image, layer.name)
    shift = layer.text.get("shift", (0, 0))
    path.take(QTransform.fromTranslate(layer.x - shift[0], layer.y - shift[1]).map(raster.text_outline(layer.text)[0]))
    return path


@proc("gimp-vectors-get-strokes", "P")
def _strokes(g, path):
    return Array(list(path.strokes))


@proc("gimp-vectors-stroke-get-points", "P stroke:i")
def _stroke_points(g, path, number):
    points, closed = path.strokes[number]
    return 0, Array([float(v) for p in points for v in p]), Flag(closed)


@proc("gimp-vectors-stroke-new-from-points", "P type:i points:A closed:b")
def _stroke_from(g, path, _kind, points, closed):
    return path.add([points[i:i + 6] for i in range(0, len(points) - 5, 6)], closed)


@proc("gimp-vectors-bezier-stroke-new-moveto", "P x:n y:n")
def _moveto(g, path, x, y):
    return path.add([(x, y, x, y, x, y)], False)


@proc("gimp-vectors-bezier-stroke-lineto", "P stroke:i x:n y:n")
def _lineto(g, path, number, x, y):
    path.strokes[number][0].append((x, y, x, y, x, y))


@proc("gimp-vectors-bezier-stroke-cubicto", "P stroke:i x0:n y0:n x1:n y1:n x2:n y2:n")
def _cubicto(g, path, number, x0, y0, x1, y1, x2, y2):
    points = path.strokes[number][0]
    points[-1] = (*points[-1][:4], x0, y0)
    points.append((x1, y1, x2, y2, x2, y2))


@proc("gimp-vectors-bezier-stroke-conicto", "P stroke:i x0:n y0:n x1:n y1:n")
def _conicto(g, path, number, x0, y0, x1, y1):
    x, y = path.strokes[number][0][-1][2:4]
    _cubicto(g, path, number, x + (x0 - x) * 2 / 3, y + (y0 - y) * 2 / 3, x1 + (x0 - x1) * 2 / 3, y1 + (y0 - y1) * 2 / 3, x1, y1)


@proc("gimp-vectors-bezier-stroke-new-ellipse", "P x:n y:n rx:n ry:n angle:n=0")
def _path_ellipse(g, path, x, y, rx, ry, angle):
    made = QPainterPath()
    made.addEllipse(QRectF(-rx, -ry, 2 * rx, 2 * ry))
    before = set(path.strokes)
    path.take((QTransform.fromTranslate(x, y).rotateRadians(-angle)).map(made))
    return next(iter(set(path.strokes) - before))


@proc("gimp-vectors-remove-stroke", "P stroke:i")
def _stroke_remove(g, path, number):
    path.strokes.pop(number, None)


@proc("gimp-vectors-stroke-close", "P stroke:i")
def _stroke_close(g, path, number):
    path.strokes[number] = path.strokes[number][0], True


@proc("gimp-vectors-stroke-get-length", "P stroke:i precision:n=1")
def _stroke_length(g, path, number, _precision):
    return float(Path(path.image, "", [path.strokes[number]]).outline().length())


@proc("gimp-vectors-stroke-get-point-at-dist", "P stroke:i dist:n precision:n=1")
def _point_at(g, path, number, far, _precision):
    line = Path(path.image, "", [path.strokes[number]]).outline()
    t = line.percentAtLength(far)
    p = line.pointAtPercent(t)
    slope = line.slopeAtPercent(t)
    return p.x(), p.y(), slope if math.isfinite(slope) else 1e6, Flag(far <= line.length())


@proc("gimp-vectors-stroke-interpolate", "P stroke:i precision:n=1")
def _interpolate(g, path, number, _precision):
    points, closed = path.strokes[number]
    flat = raster.flat_points(Path(path.image, "", [(points, closed)]).outline())
    return Array([v for p in (flat[0] if flat else []) for v in p]), Flag(closed)


@proc("gimp-vectors-stroke-translate", "P stroke:i dx:n dy:n")
def _stroke_move(g, path, number, dx, dy):
    points, closed = path.strokes[number]
    path.strokes[number] = [tuple(v + (dx, dy)[i % 2] for i, v in enumerate(p)) for p in points], closed


@proc("gimp-vectors-stroke-scale", "P stroke:i sx:n sy:n")
def _stroke_scale(g, path, number, sx, sy):
    points, closed = path.strokes[number]
    path.strokes[number] = [tuple(v * (sx, sy)[i % 2] for i, v in enumerate(p)) for p in points], closed


@proc("gimp-vectors-stroke-rotate", "P stroke:i x:n y:n angle:n")
def _stroke_turn(g, path, number, x, y, angle):
    points, closed = path.strokes[number]
    change = QTransform.fromTranslate(x, y).rotate(angle).translate(-x, -y)
    path.strokes[number] = [tuple(v for i in (0, 2, 4) for v in change.map(float(p[i]), float(p[i + 1]))) for p in points], closed


@proc("gimp-vectors-stroke-flip", "P stroke:i way:i axis:n")
def _stroke_flip(g, path, number, way, axis):
    points, closed = path.strokes[number]
    path.strokes[number] = [tuple(2 * axis - v if i % 2 == way else v for i, v in enumerate(p)) for p in points], closed


@proc("gimp-vectors-import-from-string", "I text:s length:i=0 merge:b=0 scale:b=0")
def _path_import(g, image, text, _length, _merge, _scale):
    from core.skin_maker.scripts.svg_paths import paths_of
    made = []
    for name, path in paths_of(text):
        one = Path(image, name or "Imported Path")
        one.take(path)
        made.append(image.insert(one))
    return Array(made)


@proc("gimp-vectors-import-from-file", "I file:s merge:b=0 scale:b=0")
def _path_file(g, image, file, merge, scale):
    with open(g.may(file), encoding="utf-8", errors="replace") as f:
        return _path_import(g, image, f.read(), 0, merge, scale)


@proc("gimp-vectors-export-to-string", "I P=-")
def _path_export(g, image, path):
    from core.skin_maker.formats import _path_data
    return "\n".join(['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d">' % (image.width, image.height),
                      *(f'<path id="{p.name}" fill="none" stroke="black" d="{_path_data(p.outline())}"/>' for p in ([path] if path else image.paths)), "</svg>"])


@proc("gimp-brush-new", "name:s")
def _brush_new(g, name):
    while name in g.brushes:
        name += " #1"
    g.brushes[name] = {"shape": 0, "radius": 5.0, "hardness": 1.0, "aspect": 1.0, "angle": 0.0, "spikes": 2, "spacing": 20}
    return name


@proc("gimp-brush-duplicate", "name:s")
def _brush_copy(g, name):
    new = name + " copy"
    g.brushes[new] = dict(g.brushes.get(name) or {"shape": 0, "radius": 10.0, "hardness": 1.0, "aspect": 1.0, "angle": 0.0, "spikes": 2, "spacing": 20})
    return new


@proc("gimp-brush-delete", "name:s")
def _brush_delete(g, name):
    g.brushes.pop(name, None)


@proc("gimp-brush-rename", "name:s new:s")
def _brush_rename(g, name, new):
    g.brushes[new] = g.brushes.pop(name)
    return new


@proc("gimp-brush-is-generated gimp-brush-is-editable", "name:s")
def _brush_made(g, name):
    return Flag(name in g.brushes)


@proc("gimp-brush-get-info", "name:s")
def _brush_info(g, name):
    kept = dict(g.ctx)
    g.set_brush(name)
    size = round(g.brushes[name]["radius"] * 2) if name in g.brushes else round(g.ctx["brush-size"])
    g.ctx = kept
    return size, size, 1, 0


@proc("gimp-brushes-get-brush")
def _brush_now(g):
    return g.ctx["brush"], round(g.ctx["brush-size"]), round(g.ctx["brush-size"]), round(g.ctx["brush-spacing"] * 100)


@proc("gimp-brushes-get-spacing gimp-brush-get-spacing", "name:s=-")
def _spacing(g, name):
    return round((g.brushes.get(name) or {}).get("spacing", g.ctx["brush-spacing"] * 100))


@proc("gimp-brushes-set-spacing", "v:n")
def _set_spacing_old(g, v):
    g.ctx["brush-spacing"] = v / 100


@proc("gimp-brush-set-spacing", "name:s v:n")
def _set_spacing(g, name, v):
    if name in g.brushes:
        g.brushes[name]["spacing"] = v
    if name == g.ctx["brush"]:
        g.ctx["brush-spacing"] = v / 100


for _name, _key, _letter in (("shape", "shape", "i"), ("radius", "radius", "n"), ("hardness", "hardness", "n"), ("aspect-ratio", "aspect", "n"), ("angle", "angle", "n"), ("spikes", "spikes", "i")):
    def _put(g, name, v, key=_key):
        g.brushes[name][key] = v
        if key == "radius" and name == g.ctx["brush"]:
            g.ctx["brush-size"] = v * 2
        return v
    PROCS[f"gimp-brush-set-{_name}"] = Proc(_name, _put, f"name:s v:{_letter}")
    PROCS[f"gimp-brush-get-{_name}"] = Proc(_name, lambda g, name, key=_key: (g.brushes.get(name) or {"shape": 0, "radius": 10.0, "hardness": 1.0, "aspect": 1.0, "angle": 0.0, "spikes": 2})[key], "name:s")


def _names(g, kind: str, more, wanted: str) -> Array:
    names = [*more, *(str(i.get("name", "")) for one in presets.listed(kind) for i in one.items)]
    try:
        return Array([n for n in names if n and re.search(wanted or "", n, re.I)])
    except re.error:
        return Array([n for n in names if n])


@proc("gimp-brushes-get-list gimp-brushes-list", "filter:s=")
def _brush_names(g, wanted):
    return _names(g, presets.BRUSHES, [*g.brushes, *(f"2. Hardness {n:03d}" for n in (25, 50, 75, 100)), *(f"Circle ({n:02d})" for n in range(1, 20, 2)), *(f"Circle Fuzzy ({n:02d})" for n in range(3, 20, 2))], wanted)


@proc("gimp-patterns-get-list gimp-patterns-list", "filter:s=")
def _pattern_names(g, wanted):
    return _names(g, presets.PATTERNS, [*g.patterns, *(str(v[0]) for v in patterns.PATTERNS.values())], wanted)


@proc("gimp-gradients-get-list gimp-gradients-list", "filter:s=")
def _gradient_names(g, wanted):
    return _names(g, presets.GRADIENTS, [*g.gradients, "FG to BG (RGB)", "FG to BG (Hardedge)", "FG to BG (HSV clockwise hue)", "FG to BG (HSV counter-clockwise)", "FG to Transparent", *(n.title() for n, s in _GRADIENTS.items() if s),
                                         *(n for n, _s in gradients.PRESETS)], wanted)


@proc("gimp-palettes-get-list gimp-palettes-list", "filter:s=")
def _palette_names(g, wanted):
    return _names(g, "", list(g.palettes), wanted)


@proc("gimp-fonts-get-list gimp-fonts-list", "filter:s=")
def _font_names(g, wanted):
    from PySide6.QtGui import QFontDatabase
    return Array([n for n in QFontDatabase.families() if wanted.lower() in n.lower()])


@proc("gimp-dynamics-get-list", "filter:s=")
def _no_dynamics(g, _wanted):
    return Array(["Dynamics Off"])


@proc("gimp-pattern-get-info", "name:s")
def _pattern_info(g, name):
    tile = g.pattern(name)
    return tile.shape[1], tile.shape[0], 3


@proc("gimp-patterns-get-pattern")
def _pattern_now(g):
    tile = g.pattern()
    return g.ctx["pattern"], tile.shape[1], tile.shape[0]


@proc("gimp-gradient-new", "name:s")
def _gradient_new(g, name):
    while name in g.gradients:
        name += " #1"
    g.gradients[name] = [[0.0, (0, 0, 0, 255)], [1.0, (255, 255, 255, 255)]]
    return name


@proc("gimp-gradient-duplicate", "name:s")
def _gradient_copy(g, name):
    at, colors = np.linspace(0, 1, 65), g.gradient(name)(np.linspace(0, 1, 65))
    g.gradients[name + " copy"] = [[float(t), tuple(float(v) * 255 for v in c)] for t, c in zip(at, colors)]
    return name + " copy"


@proc("gimp-gradient-delete", "name:s")
def _gradient_delete(g, name):
    g.gradients.pop(name, None)


@proc("gimp-gradient-rename", "name:s new:s")
def _gradient_rename(g, name, new):
    g.gradients[new] = g.gradients.pop(name)
    return new


@proc("gimp-gradient-is-editable", "name:s")
def _gradient_own(g, name):
    return Flag(name in g.gradients)


@proc("gimp-gradient-get-number-of-segments", "name:s")
def _segments(g, name):
    return max(1, len(g.gradients[name]) // 2)


def _segment_color(which: int):
    def put(g, name, segment, color, opacity=100.0):
        g.gradients[name][2 * segment + which][1] = (*(v * 255 for v in color[:3]), opacity * 2.55)
    return put


PROCS["gimp-gradient-segment-set-left-color"] = Proc("left", _segment_color(0), "name:s segment:i C opacity:n=100")
PROCS["gimp-gradient-segment-set-right-color"] = Proc("right", _segment_color(1), "name:s segment:i C opacity:n=100")


@proc("gimp-gradient-segment-range-split-uniform", "name:s start:i end:i count:i")
def _split(g, name, start, _end, count):
    stops = g.gradients[name]
    a, b = stops[2 * start], stops[2 * start + 1]
    colors = g.gradient(name)
    new = []
    for i in range(max(1, count)):
        for t in (i / count, (i + 1) / count):
            at = a[0] + (b[0] - a[0]) * t
            new.append([at, tuple(float(v) * 255 for v in colors(np.array([at]))[0])])
    stops[2 * start:2 * start + 2] = new


@proc("gimp-gradient-segment-set-left-pos", "name:s segment:i at:n")
def _left_pos(g, name, segment, at):
    g.gradients[name][2 * segment][0] = at
    if segment:
        g.gradients[name][2 * segment - 1][0] = at
    return at


@proc("gimp-gradient-segment-set-right-pos", "name:s segment:i at:n")
def _right_pos(g, name, segment, at):
    g.gradients[name][2 * segment + 1][0] = at
    if 2 * segment + 2 < len(g.gradients[name]):
        g.gradients[name][2 * segment + 2][0] = at
    return at


@proc("gimp-gradient-segment-get-left-pos", "name:s segment:i")
def _get_left(g, name, segment):
    return g.gradients[name][2 * segment][0]


@proc("gimp-gradient-segment-get-right-pos", "name:s segment:i")
def _get_right(g, name, segment):
    return g.gradients[name][2 * segment + 1][0]


@proc("gimp-gradient-segment-set-middle-pos gimp-gradient-segment-range-set-blending-function gimp-gradient-segment-range-set-coloring-type", "name:s a:*=- b:*=- c:*=-")
def _segment_more(g, name, *_rest):
    return 0.5


@proc("gimp-gradient-get-uniform-samples gimp-gradients-sample-uniform", "a:* b:*=- c:*=-")
def _samples(g, a, b, c):
    name, count, back = (a, b, c) if isinstance(a, str) else (None, a, b)
    made = g.gradient(name)(np.linspace(0, 1, max(2, int(count))))
    return Array([float(v) for v in (made[::-1] if back else made).ravel()])


@proc("gimp-gradient-get-custom-samples gimp-gradients-sample-custom", "name:s places:A reverse:b=0")
def _custom_samples(g, name, places, back):
    return Array([float(v) for v in g.gradient(name)(np.array([1 - p if back else p for p in places])).ravel()])


@proc("gimp-palette-new", "name:s")
def _palette_new(g, name):
    while name in g.palettes:
        name += " #1"
    g.palettes[name] = []
    return name


@proc("gimp-palette-add-entry", "name:s entry:s C")
def _palette_add(g, name, entry, color):
    g.palettes.setdefault(name, []).append([entry, color])
    return len(g.palettes[name]) - 1


def _palette(g, name) -> list:
    if name in g.palettes:
        return g.palettes[name]
    for one in presets.listed(presets.SWATCHES):
        if one.name.casefold() == name.casefold():
            g.palettes[name] = [[str(i.get("name", "")), g.color(i["color"])] for i in one.items if i.get("color")]
            return g.palettes[name]
    raise Missing(f"The script needs GIMP’s palette “{name}”. Import it under Presets, or choose another palette.")


@proc("gimp-palette-get-info gimp-palette-get-color-count", "name:s")
def _palette_info(g, name):
    return len(_palette(g, name))


@proc("gimp-palette-get-colors", "name:s")
def _palette_colors(g, name):
    return Array([c for _n, c in _palette(g, name)])


@proc("gimp-palette-entry-get-color", "name:s at:i")
def _entry(g, name, at):
    return _palette(g, name)[at][1]


@proc("gimp-palette-entry-set-color", "name:s at:i C")
def _set_entry(g, name, at, color):
    _palette(g, name)[at][1] = color


@proc("gimp-palette-entry-get-name", "name:s at:i")
def _entry_name(g, name, at):
    return _palette(g, name)[at][0]


@proc("gimp-palette-delete", "name:s")
def _palette_delete(g, name):
    g.palettes.pop(name, None)


@proc("gimp-palette-delete-entry", "name:s at:i")
def _entry_delete(g, name, at):
    del _palette(g, name)[at]


@proc("gimp-palette-set-columns gimp-palette-get-columns", "name:s v:i=0")
def _columns(g, name, _v):
    return 0


@proc("gimp-message", "text:s")
def _message(g, text):
    if text.strip():
        g.said.append(text.strip())


@proc("gimp-message-get-handler")
def _handler(g):
    return 0


@proc("gimp-version")
def _version(g):
    return "3.0.4" if g.newer else VERSION


@proc("gimp-getpid")
def _pid(g):
    return 1


@proc("gimp-quit", "force:b=0")
def _quit(g, _force):
    raise raster.Stopped()


@proc("gimp-progress-init gimp-progress-set-text", "text:s= display:*=-")
def _progress_text(g, text, _display):
    g.progress(0.0, text)


@proc("gimp-progress-update", "share:n")
def _progress(g, share):
    g.progress(min(1.0, max(0.0, share)), "")


@proc("gimp-progress-pulse gimp-progress-end gimp-progress-uninstall gimp-progress-cancel gimp-progress-get-window-handle")
def _progress_end(g):
    return 0


@proc("gimp-display-new", "I")
def _display(g, image):
    return g.show(image)


@proc("gimp-display-is-valid gimp-display-id-is-valid", "v:*")
def _display_there(g, v):
    return Flag(True)


@proc("gimp-default-display")
def _default_display(g):
    return 1


@proc("gimp-procedural-db-proc-exists gimp-pdb-proc-exists", "name:s")
def _exists(g, name):
    return Flag(g.knows(name))


@proc("gimp-procedural-db-get-data gimp-procedural-db-get-data-size", "name:s")
def _no_data(g, name):
    raise ScriptError(f"Nothing was kept as “{name}”.")


def _note_store(g, target):
    return g.notes if target is None else target.notes


for _prefix, _spec in (("gimp", ""), ("gimp-image", "I "), ("gimp-item", "T "), ("gimp-drawable", "T "), ("gimp-vectors", "P ")):
    def _attach_note(g, *args):
        target, note = (args if len(args) > 1 else (None, args[0]))
        name, flags, data = list(note)[:3] if isinstance(note, (list, tuple)) or hasattr(note, "__iter__") else (note.name, note.flags, note.data)
        _note_store(g, target)[str(name)] = (str(name), flags, data)

    def _detach_note(g, *args):
        _note_store(g, args[0] if len(args) > 1 else None).pop(args[-1], None)

    def _get_note(g, *args):
        found = _note_store(g, args[0] if len(args) > 1 else None).get(args[-1])
        if found is None:
            raise ScriptError(f"There is no note “{args[-1]}”.")
        return Plain(found)
    PROCS[f"{_prefix}-attach-parasite"] = Proc(f"{_prefix}-attach-parasite", _attach_note, _spec + "note:*")
    PROCS[f"{_prefix}-detach-parasite"] = Proc(f"{_prefix}-detach-parasite", _detach_note, _spec + "name:s")
    PROCS[f"{_prefix}-get-parasite"] = PROCS[f"{_prefix}-parasite-find"] = Proc(f"{_prefix}-get-parasite", _get_note, _spec + "name:s")
    PROCS[f"{_prefix}-get-parasite-list"] = PROCS[f"{_prefix}-parasite-list"] = Proc("list", lambda g, *a: Array(list(_note_store(g, a[0] if a else None))), _spec.strip())


@proc("gimp-gimprc-query", "name:s")
def _gimprc(g, name):
    return {"default-image-width": "1920", "default-image-height": "1080"}.get(name, "")


@proc("gimp-temp-name gimp-temp-file", "ending:s=xcf")
def _temp(g, ending):
    import tempfile
    folder = tempfile.mkdtemp(prefix="bss_script_")
    g.chosen_files.add(folder)
    return os.path.join(folder, f"picture.{ending}")


@proc("gimp-file-load file-png-load file-jpeg-load file-xcf-load file-psd-load file-gif-load file-bmp-load file-tiff-load file-tga-load gimp-xcf-load file-dds-load file-webp-load", "R path:s other:s=-")
def _load(g, path, _other):
    return g.open_file(g, g.may(path))


@proc("gimp-file-load-layer", "R I path:s")
def _load_layer(g, image, path):
    return Array(_load_layers(g, image, path))[0]


@proc("gimp-file-load-layers", "R I path:s")
def _load_layers(g, image, path):
    other = g.open_file(g, g.may(path))
    made = [_layer_from(g, one, image) for one in other.everything()]
    return Array(made or [])


@proc("gimp-file-save gimp-xcf-save file-png-save file-png-save2 file-png-save-defaults file-jpeg-save file-psd-save file-gif-save file-bmp-save file-tiff-save file-tga-save file-xcf-save file-dds-save file-webp-save "
      "file-png-export file-jpeg-export file-tiff-export file-webp-export file-tga-export file-dds-export file-bmp-export file-psd-export", "R I a:* b:*=- c:*=- d:*=-")
def _save(g, image, a, b, c, d):
    path = next(v for v in (a, b, c, d) if isinstance(v, str))
    one = g.item(a, "D", False) if not isinstance(a, str) else None
    g.save_file(g, image, g.may(path), one if one is not None and len(image.root) > 1 and not path.lower().endswith((".xcf", ".psd", ".ora")) else None)


@proc("gimp-file-save-thumbnail gimp-file-load-thumbnail", "I=- path:s=-")
def _no_thumbnail(g, _image, _path):
    return None


from core.skin_maker.scripts import gimp_filters, gimp_more
