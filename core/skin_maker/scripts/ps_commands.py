from __future__ import annotations

import math
import os
import re
from typing import Callable, NamedTuple, Optional

import numpy as np
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath, QTransform

from core.skin_maker import blend, gradients
from core.skin_maker.layers import AdjustLayer
from core.skin_maker.scripts import raster
from core.skin_maker.scripts.codes import code_of, word_of
from core.skin_maker.scripts.gimp import Color, Gimp, Missing
from core.skin_maker.scripts.ps_history import History
from core.skin_maker.scripts.raster import Channel, Drawable, Group, Image, Item, Layer, Mask, Path, ScriptError, floats, painted, whole

NOT_NOW = "The command “{}” is not available right now."


class Unit(float):
    unit = "noneUnit"

    def __new__(cls, value, unit="noneUnit"):
        made = super().__new__(cls, value)
        made.unit = unit
        return made

    def __reduce__(self):
        return Unit, (float(self), self.unit)


class Enum(NamedTuple):
    kind: str
    value: str


class Kind(str):
    pass


class FilePath(str):
    pass


class Step(NamedTuple):
    thing: str
    form: str
    value: object = None


class Ref(list):
    pass


def said(v, default="") -> str:
    return v.value if isinstance(v, Enum) else str(v) if isinstance(v, str) else default


def settings(d, *names, default=None):
    for name in names:
        if name in d:
            return d[name]
    return default


def coded(v):
    if isinstance(v, dict):
        return {code_of(k): coded(x) for k, x in v.items()}
    if isinstance(v, list):
        return [coded(x) for x in v]
    return code_of(v.value) if isinstance(v, Enum) else float(v) if isinstance(v, Unit) else v


_MODES = {"normal": "normal", "dissolve": "dissolve", "darken": "darken", "multiply": "multiply", "colorBurn": "color_burn", "linearBurn": "linear_burn", "darkerColor": "darker_color", "lighten": "lighten", "screen": "screen",
          "colorDodge": "color_dodge", "linearDodge": "add", "lighterColor": "lighter_color", "overlay": "overlay", "softLight": "soft_light", "hardLight": "hard_light", "vividLight": "vivid_light", "linearLight": "linear_light",
          "pinLight": "pin_light", "hardMix": "hard_mix", "difference": "difference", "exclusion": "exclusion", "blendSubtraction": "subtract", "subtract": "subtract", "blendDivide": "divide", "divide": "divide", "hue": "hue",
          "saturation": "saturation", "color": "color", "luminosity": "luminosity", "passThrough": "pass", "add": "add", "behind": "behind", "clear": "erase"}


def mode_of(v, default="normal") -> str:
    return _MODES.get(said(v), default)


def mode_word(name: str) -> str:
    return next((word for word, ours in _MODES.items() if ours == name), "normal")


def rgb(d, default=None) -> Optional[tuple]:
    if not isinstance(d, dict):
        return default
    import colorsys
    if "red" in d:
        return tuple(min(1.0, max(0.0, float(d.get(k, 0)) / 255)) for k in ("red", "green", "blue"))
    if "redFloat" in d:
        return tuple(float(d.get(k, 0)) for k in ("redFloat", "greenFloat", "blueFloat"))
    if "hue" in d:
        return colorsys.hsv_to_rgb(float(d["hue"]) / 360 % 1, float(d.get("saturation", 0)) / 100, float(d.get("brightness", 0)) / 100)
    if "gray" in d:
        return (1 - float(d["gray"]) / 100,) * 3
    if "cyan" in d:
        k = 1 - float(d.get("black", 0)) / 100
        return tuple((1 - float(d.get(name, 0)) / 100) * k for name in ("cyan", "magenta", "yellow"))
    if "luminance" in d:
        y = (float(d["luminance"]) + 16) / 116
        xyz = [(t ** 3 if t ** 3 > 0.008856 else (t - 16 / 116) / 7.787) * n for t, n in ((float(d.get("a", 0)) / 500 + y, 0.9505), (y, 1.0), (y - float(d.get("b", 0)) / 200, 1.089))]
        light = np.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]]) @ xyz
        return tuple(float(min(1, max(0, v * 12.92 if v <= 0.0031308 else 1.055 * max(v, 0) ** (1 / 2.4) - 0.055))) for v in light)
    return rgb(d["color"], default) if isinstance(d.get("color"), dict) else default


def color_of(c) -> dict:
    return {"_": "RGBColor", "red": c[0] * 255, "green": c[1] * 255, "blue": c[2] * 255}


def hexed(c) -> str:
    return "#%02x%02x%02x" % tuple(min(255, max(0, round(v * 255))) for v in c[:3])


COMMANDS: dict = {}


def does(names: str) -> Callable:
    def keep(fn):
        for name in names.split():
            COMMANDS[name] = fn
        return fn
    return keep


class Studio:

    def __init__(self, gimp: Gimp, run=None):
        self.g, self.world, self.run = gimp, gimp.world, run
        self.docs: list = []
        self.doc: Optional[Image] = None
        self.label = ""
        self.on = "layer"
        self.last: Optional[tuple] = None
        self.copied: Optional[tuple] = None
        self.style: Optional[dict] = None
        self.path: Optional[Path] = None
        self.tool = "moveTool"
        self.light = 120.0
        self.sets: Callable = lambda: []
        self.depth = 0
        self.remembers, self.outer = False, True
        self.histories: dict = {}
        self.quick: Optional[Channel] = None
        for image in ([run.image] if run is not None and run.image is not None else []) + list(getattr(run, "others", ())):
            self.open(image, False)
        if run is not None and run.image is not None:
            self.doc = run.image
            if run.drawable is not None and isinstance(run.drawable, (Layer, Group)):
                run.image.active = run.drawable

    def open(self, image: Image, show: bool = True) -> Image:
        self.docs.append(image)
        self.doc = image
        if show:
            self.g.show(image)
        return image

    def close(self, image: Image) -> None:
        if image in self.docs:
            self.docs.remove(image)
        if image in self.g.shown:
            self.g.shown.remove(image)
        if self.doc is image:
            self.doc = self.docs[-1] if self.docs else None
        if self.run is None or image is not self.run.image:
            image.gone()

    def image(self) -> Image:
        if self.doc is None:
            raise ScriptError("There is no open picture.")
        return self.doc

    def chosen(self, image: Optional[Image] = None) -> list:
        image = image or self.image()
        also = [one for one in image.notes.get("also", ()) if one.there]
        if image.active is not None and image.active not in also:
            also = [image.active]
        return [one for one in image.layers() if one in also]

    def choose(self, items: list, image: Optional[Image] = None) -> None:
        image = image or self.image()
        image.active = items[-1] if items else None
        image.notes["also"] = list(items)
        self.on = "layer"

    def layer(self) -> Item:
        found = self.image().active
        if found is None:
            raise ScriptError(NOT_NOW.format(self.label))
        return found

    def drawable(self) -> Drawable:
        if isinstance(self.on, Channel) and (self.on in self.image().channels or self.on is self.quick):
            return self.on
        found = self.layer()
        if self.on == "mask" and found.mask is not None:
            return found.mask
        if not isinstance(found, Layer) or found.adjust is not None:
            raise ScriptError(f"The command “{self.label}” needs a layer with a picture, and “{found.name}” has none.")
        return found

    def numbered(self, image: Optional[Image] = None) -> list:
        out: list = []

        def go(items):
            for one in reversed(items):
                if isinstance(one, Group):
                    out.append(None)
                    go(one.children)
                out.append(one)
        go((image or self.image()).root)
        return out

    @staticmethod
    def first(image: Image) -> int:
        found = image.notes.get("background")
        return 0 if found is not None and found in image.root else 1

    def keep(self, d: Drawable) -> None:
        self.last = d, d.px.copy(), d.x, d.y

    def px(self, v, along: float = 0, image: Optional[Image] = None) -> float:
        if v is None:
            return 0.0
        unit = getattr(v, "unit", "pixelsUnit")
        if unit == "percentUnit":
            return float(v) / 100 * along
        per = (image or self.doc).resolution[0] if (image or self.doc) else 72.0
        return float(v) * {"distanceUnit": per / 72, "pointsUnit": per / 72, "millimetersUnit": per / 25.4}.get(unit, 1.0)

    def spot(self, d: dict, image: Optional[Image] = None) -> tuple:
        image = image or self.image()
        return self.px(d.get("horizontal"), image.width), self.px(d.get("vertical"), image.height)

    def box(self, d: dict) -> QRectF:
        image = self.image()
        left, right = (self.px(d.get(k), image.width) for k in ("left", "right"))
        top, bottom = (self.px(d.get(k), image.height) for k in ("top", "bottom"))
        return QRectF(QPointF(left, top), QPointF(right, bottom)).normalized()

    def find_image(self, step: Step) -> Image:
        if step.form in ("ordinal", "class"):
            if said(step.value) in ("last", "first") and self.docs:
                return self.docs[-1 if said(step.value) == "last" else 0]
            return self.image()
        for at, one in enumerate(self.docs):
            if step.form == "id" and one.id == step.value or step.form == "index" and at + 1 == step.value or step.form == "name" and self.title(one).casefold() == str(step.value).casefold():
                return one
        if step.form == "name":
            for one in self.docs:
                if os.path.splitext(self.title(one))[0].casefold() == os.path.splitext(str(step.value))[0].casefold():
                    return one
        if step.form == "offset" and self.docs:
            return self.docs[(self.docs.index(self.image()) + int(step.value)) % len(self.docs)]
        raise ScriptError(f"There is no open picture “{step.value}”.")

    @staticmethod
    def title(image: Image) -> str:
        file = image.notes.get("file")
        return os.path.basename(file) if file else image.name

    def find_layers(self, steps: list, image: Image) -> list:
        out = []
        for step in steps:
            every = image.layers()
            if step.form in ("class", "ordinal"):
                word = said(step.value)
                if word in ("", "targetEnum", "target"):
                    out += self.chosen(image)
                elif word in ("front", "last"):
                    out += every[:1]
                elif word in ("back", "first"):
                    out += every[-1:]
                elif word in ("forward", "backward", "next", "previous"):
                    flat = [one for one in self.numbered(image) if one is not None]
                    at = flat.index(image.active) if image.active in flat else 0
                    out.append(flat[min(len(flat) - 1, max(0, at + (1 if word in ("forward", "next") else -1)))])
                elif word in ("all", "allEnum"):
                    out += every
                continue
            if step.form == "name":
                found = [one for one in every if one.name == step.value] or [one for one in every if one.name.casefold() == str(step.value).casefold()]
            elif step.form == "id":
                found = [one for one in every if one.id == step.value]
            elif step.form == "property" and step.value == "background":
                found = [one for one in every if one is image.notes.get("background") or one.name == "Background"][-1:]
            elif step.form == "index":
                flat = self.numbered(image)
                at = step.value - self.first(image)
                found = [flat[at]] if 0 <= at < len(flat) and flat[at] is not None else []
            elif step.form == "offset":
                flat = [one for one in self.numbered(image) if one is not None]
                at = (flat.index(image.active) if image.active in flat else 0) + int(step.value)
                found = flat[at:at + 1] if at >= 0 else []
            else:
                found = self.chosen(image)
            if not found:
                raise ScriptError(f"There is no layer “{step.value}” in this picture." if step.form == "name" else NOT_NOW.format(self.label))
            out.append(found[0])
        return list(dict.fromkeys(out))

    def find_channel(self, step: Step, image: Image):
        if step.form == "ordinal" or step.form == "channel":
            return said(step.value)
        if step.form == "name":
            known = {"rgb": "RGB", "red": "red", "green": "green", "blue": "blue"}.get(str(step.value).casefold())
            return known or next((one for one in image.channels if one.name.casefold() == str(step.value).casefold()), None) or self._no(f"There is no channel “{step.value}” in this picture.")
        if step.form == "index":
            if step.value <= 3:
                return ("RGB", "red", "green", "blue")[step.value]
            at = step.value - 4 - (1 if getattr(image.active, "mask", None) is not None and not image.channels else 0)
            return image.channels[at] if 0 <= at < len(image.channels) else self._no(NOT_NOW.format(self.label))
        if step.form == "id":
            return next((one for one in image.channels if one.id == step.value), None) or self._no(NOT_NOW.format(self.label))
        return "targetEnum"

    @staticmethod
    def _no(text: str):
        raise ScriptError(text)

    def target(self, d: dict) -> tuple:
        ref = d.get("target")
        ref = ref if isinstance(ref, Ref) else Ref(x for one in ref or () for x in (one if isinstance(one, list) else [one])) if isinstance(ref, list) else Ref()
        steps = [one for one in ref if one.form != "property" or one.value == "background"]
        image = self.find_image(next(one for one in steps if one.thing == "document")) if any(one.thing == "document" for one in steps) else self.doc
        first = ref[0] if ref else Step("", "class")
        return first, [one for one in steps if one.thing == first.thing], image, [one for one in steps if one.thing in LAYERS]

    def layers_of(self, d: dict) -> list:
        first, _steps, image, steps = self.target(d)
        if image is None:
            raise ScriptError("There is no open picture.")
        return self.find_layers(steps, image) if steps else self.chosen(image)

    def play(self, name: str, d: Optional[dict] = None) -> dict:
        name, d = name if name in COMMANDS else word_of(name), d or {}
        self.world.look()
        fn = COMMANDS.get(name)
        if fn is None:
            raise Missing(f"The script uses Photoshop’s command “{name}”, which isn’t available here.")
        before, self.label, outer = self.label, _words(name), self.outer
        self.depth += 1
        self.outer = outer and name == "play"
        try:
            if self.depth > 60:
                raise ScriptError("The actions play each other without an end.")
            if self.remembers and outer and self.doc is not None and name not in _NO_STEPS and not (name in ("select", "set", "get") and self.target(d)[0].thing not in LAYERS | {"channel", "selection", "document", "path"}) \
                    and not (name == "select" and not any(one.thing == "channel" for one in self.target(d)[1])) and not (name == "make" and "snapshot" in str(d.get("new") or d.get("target"))):
                self.history().before(self.label)
            return fn(self, d) or {}
        except (TypeError, ValueError, KeyError, IndexError, AttributeError, ZeroDivisionError, OverflowError) as e:
            if isinstance(e, ScriptError):
                raise
            raise ScriptError(f"The command “{self.label}” could not work with what it was given ({type(e).__name__}: {e}).") from e
        finally:
            self.label, self.outer = before, outer
            self.depth -= 1

    def history(self, image: Optional[Image] = None) -> History:
        image = image or self.image()
        if image.id not in self.histories:
            self.histories[image.id] = History(image)
        return self.histories[image.id]

    def go_back(self, state=None, by: int = 0) -> None:
        history = self.history()
        if state is not None:
            history.go(state)
        elif self.remembers:
            history.step(by)
        else:
            raise Missing("The script goes back in Photoshop’s history, which it can’t do here.")
        self.on, self.path, self.last = "layer", None, None


_NO_STEPS = set("open save close copy copyMerged copyEvent copyMergedEvent get play stop undo undoEvent redo stepBackward stepForward revert reset export exportDocument AdobeScriptAutomation_Scripts purge redraw notify".split())
LAYERS = {"layer", "contentLayer", "adjustmentLayer", "textLayer", "layerSection", "backgroundLayer", "artboardSection"}


def _words(name: str) -> str:
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name)
    return text[:1].upper() + text[1:].lower()


@does("open")
def _open(s: Studio, d: dict):
    path = d.get("target")
    path = path if isinstance(path, str) else d.get("in")
    if not isinstance(path, str):
        path = s.run.ask("file", title="Open") if s.run is not None else None
        if not path:
            raise raster.Stopped()
        s.g.chosen_files.add(path)
    from core.skin_maker.scripts import runner
    s.open(runner.read_file(s.world, s.g.may(path)))


@does("close")
def _close(s: Studio, d: dict):
    _first, _steps, image, _layers = s.target(d)
    image = image or s.image()
    owner = (image.notes.get("inside") or (None,))[0]
    if said(d.get("saving")) == "yes" and (image.notes.get("file") or owner is not None):
        before, s.doc = s.doc, image
        _save(s, {"in": image.notes["file"]} if image.notes.get("file") else {})
        s.doc = before
    s.close(image)
    if owner in s.docs:
        s.doc = owner


@does("save")
def _save(s: Studio, d: dict):
    from core.skin_maker.scripts import runner
    image, form, path = s.image(), d.get("as"), d.get("in") or s.image().notes.get("file")
    if not path and image.notes.get("inside"):
        from core.skin_maker.scripts.ps_smart import put_back
        put_back(s, image)
        return
    kind = form.get("_", "") if isinstance(form, dict) else said(form) or str(form or "")
    low = kind.casefold()
    ext = next((e for word, e in (("photoshop35", ".psd"), ("photoshop", ".psd"), ("largedocument", ".psb"), ("png", ".png"), ("jpeg", ".jpg"), ("tiff", ".tif"), ("bmp", ".bmp"), ("targa", ".tga"), ("gif", ".gif"), ("webp", ".webp"),
                                  ("dds", ".dds"), ("jpeg2000", ".jp2")) if word in low), "")
    if not path:
        path = s.run.ask("save", title="Save", value=s.title(image)) if s.run is not None else None
        if not path:
            raise raster.Stopped()
        s.g.chosen_files.add(path)
    path = str(path)
    if os.path.isdir(path):
        path = os.path.join(path, os.path.splitext(s.title(image))[0] + (ext or ".psd"))
    if ext and os.path.splitext(path)[1].casefold() not in (ext, ".jpeg" if ext == ".jpg" else ext, ".tiff" if ext == ".tif" else ext):
        path += ext
    options = None
    if ext == ".jpg" and isinstance(form, dict):
        from core.skin_maker.formats import JpgOptions
        options = JpgOptions(quality=min(100, max(1, round(float(form.get("extendedQuality", 10)) / 12 * 100))))
    runner.write_file(image, s.g.may(path), None, options)
    if not d.get("copy"):
        image.notes["file"] = path


@does("imageSize")
def _image_size(s: Studio, d: dict):
    image = s.image()
    if "resolution" in d:
        old, new = image.resolution[0], float(d["resolution"]) * (2.54 if getattr(d["resolution"], "unit", "") == "centimetersUnit" else 1)
        image.resolution = (new, new)
        if "width" not in d and "height" not in d:
            if said(d.get("interpolation")) in ("", "none") and "interpolation" not in d:
                return
            d = {**d, "width": Unit(image.width * new / max(1e-6, old), "pixelsUnit")}
    w = s.px(d["width"], image.width) if "width" in d else None
    h = s.px(d["height"], image.height) if "height" in d else None
    w = w if w is not None else image.width * h / image.height if h is not None else image.width
    h = h if h is not None else image.height * w / image.width
    how = {"nearestNeighbor": "none", "nearestNeighborType": "none", "bilinear": "linear"}.get(said(settings(d, "interpolation", "interfaceIconFrameDimmed", "intersect")), "cubic")
    image.scale(max(1, round(w)), max(1, round(h)), how)


_SIDES = {"left": 0, "center": 0.5, "right": 1, "top": 0, "bottom": 1}


@does("canvasSize")
def _canvas_size(s: Studio, d: dict):
    image, near = s.image(), bool(d.get("relative"))
    w, h = (round(s.px(d[k], size) + (size if near else 0)) if k in d else size for k, size in (("width", image.width), ("height", image.height)))
    across, down = _SIDES.get(said(d.get("horizontal")), 0.5), _SIDES.get(said(d.get("vertical")), 0.5)
    image.crop(w, h, -int(math.floor((w - image.width) * across + 1e-6)), -int(math.floor((h - image.height) * down + 1e-6)), False)


@does("crop")
def _crop(s: Studio, d: dict):
    image, to = s.image(), d.get("to")
    if isinstance(to, dict):
        box = s.box(to)
        left, top, right, bottom = round(box.left()), round(box.top()), round(box.right()), round(box.bottom())
        if float(d.get("angle", 0)):
            turn = -math.radians(float(d["angle"]))
            c, sin, mx, my = math.cos(turn), math.sin(turn), box.center().x(), box.center().y()
            m = np.array([[c, -sin, mx - c * mx + sin * my], [sin, c, my - sin * mx - c * my], [0, 0, 1]])
            for one in image.everything():
                move(s, one, m)
    else:
        there, left, top, right, bottom = image.bounds()
        if not there:
            return
    image.crop(max(1, right - left), max(1, bottom - top), left, top, bool(d.get("delete", True)))
    image.select(None)
    if "width" in d and "height" in d and float(d["width"]) and float(d["height"]):
        image.scale(round(s.px(d["width"])), round(s.px(d["height"])))


@does("trim")
def _trim(s: Studio, d: dict):
    image = s.image()
    px, based = image.composed(), said(d.get("trimBasedOn"), "transparency")
    same = px[..., 3] == 0 if based.startswith("transparen") else (px == px[-1 if based.startswith("bottomRight") else 0, -1 if based.startswith("bottomRight") else 0]).all(-1)
    rows, columns = np.flatnonzero(~same.all(1)), np.flatnonzero(~same.all(0))
    if not len(rows) or not len(columns):
        return
    top, bottom = rows[0] if d.get("top", True) else 0, rows[-1] + 1 if d.get("bottom", True) else image.height
    left, right = columns[0] if d.get("left", True) else 0, columns[-1] + 1 if d.get("right", True) else image.width
    image.crop(int(right - left), int(bottom - top), int(left), int(top))


@does("revealAll")
def _reveal_all(s: Studio, _d: dict):
    image = s.image()
    boxes = [(0, 0, image.width, image.height)] + [one.rect for one in image.everything()]
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    image.crop(max(b[0] + b[2] for b in boxes) - left, max(b[1] + b[3] for b in boxes) - top, left, top, False)


@does("flattenImage")
def _flatten(s: Studio, _d: dict):
    image = s.image()
    made = image.flatten(s.g.ctx["background"])
    made.name = "Background"
    s.choose([made], image)


@does("mergeVisible")
def _merge_visible(s: Studio, d: dict):
    image = s.image()
    if d.get("duplicate"):
        active = image.active
        if isinstance(active, Layer) and active.px[..., 3].any():
            active = image.insert(image.new_layer("Layer"), 0)
        px = image.composed()
        active.px, active.x, active.y = px, 0, 0
        active.touched()
        return
    seen = [one for one in image.layers() if one.visible and all(p.visible for p in _parents(one)) and not isinstance(one, Group)]
    if seen:
        name = image.active.name if image.active in seen else seen[-1].name
        for group in [one for one in image.root if isinstance(one, Group) and one.visible]:
            _ungroup_all(image, group)
        s.choose([image.merge(seen, name)], image)


def _parents(item: Item):
    while item.parent is not None:
        item = item.parent
        yield item


def _ungroup_all(image: Image, group: Group) -> None:
    if group.opacity < 1 or group.mode != "pass" or group.mask is not None:
        made = image.merge([one for one in group.walk() if isinstance(one, Layer)], group.name)
        made.opacity, made.mode = group.opacity, "normal" if group.mode == "pass" else group.mode
    for one in list(group.children):
        at = image.siblings(group).index(group)
        group.children.remove(one)
        one.parent = group.parent
        image.siblings(group).insert(at, one)
        if isinstance(one, Group):
            _ungroup_all(image, one)
    if group in image.siblings(group):
        image.remove(group)


@does("mergeLayers mergeLayersOld mergeSpriteLayers mergeAlignedLayers")
def _merge(s: Studio, d: dict):
    image, items = s.image(), s.layers_of(d)
    if len(items) == 1:
        one = items[0]
        if isinstance(one, Group):
            box = None
            inside = [x for x in one.walk() if isinstance(x, Layer) and x.visible]
            if not inside:
                made = image.insert(image.new_layer(one.name), image.siblings(one).index(one), one.parent)
            else:
                made = Layer(image, one.name, image.composed([one]), 0, 0)
                image.insert(made, image.siblings(one).index(one), one.parent)
            image.remove(one)
            s.choose([made], image)
            return box
        there = image.siblings(one)
        at = there.index(one)
        below = next((x for x in there[at + 1:] if x.visible), None)
        if below is None:
            raise ScriptError(NOT_NOW.format(s.label))
        items, name = [one, below], below.name
    else:
        name = items[0].name
        items = [x for one in items for x in ([one] if not isinstance(one, Group) else list(one.walk()))]
    lowest = next((one for one in reversed(image.layers()) if one in items), None)
    mode, opacity = (lowest.mode, lowest.opacity) if isinstance(lowest, Layer) and len(items) == 2 else ("normal", 1.0)
    if mode != "normal" or opacity < 1:
        lowest.mode, lowest.opacity = "normal", 1.0
    groups = [one for one in items if isinstance(one, Group)]
    made = image.merge([one for one in items if not isinstance(one, Group)], name, mode=mode)
    made.opacity = opacity
    for group in groups:
        if group in image.siblings(group) and not list(group.walk()):
            image.remove(group)
    s.choose([made], image)


@does("convertMode")
def _convert(s: Studio, d: dict):
    to = d.get("to")
    word = (to.get("_", "") if isinstance(to, dict) else said(to) or str(to or "")).casefold()
    if "gray" in word or "bitmap" in word or "duotone" in word:
        for one in s.image().everything():
            one.change(lambda f, rows: np.concatenate([np.repeat(raster.grey(f)[..., None], 3, -1), f[..., 3:]], -1), True)
    depth = d.get("depth")
    if depth in (8, 16) and s.image().bits != depth:
        s.g.call("gimp-image-convert-precision", [s.image(), 150 if depth == 8 else 250])


@does("make")
def _make(s: Studio, d: dict):
    first, _steps, image, _layers = s.target(d)
    new = d.get("new")
    thing = word_of(new.get("_", "")) if isinstance(new, dict) else str(new or "") or first.thing
    made = MAKERS.get(thing)
    if made is None:
        raise Missing(f"The script makes a “{thing or 'thing'}” with Photoshop’s “make”, which isn’t available here.")
    return made(s, {**d, "using": d.get("using") if d.get("using") is not None else new if isinstance(new, dict) else {}})


def _make_document(s: Studio, d: dict):
    u = d["using"]
    res = float(u.get("resolution", 72))
    shell = Image(s.world, 1, 1)
    shell.resolution = (res, res)
    w, h = (max(1, round(s.px(u.get(k, 500), 0, shell))) for k in ("width", "height"))
    image = Image(s.world, w, h, 16 if u.get("depth") in (16, 32) else 8)
    image.name, image.resolution = str(u.get("name", "Untitled")), (res, res)
    fill = said(u.get("fill"), "white")
    color = {"white": (1, 1, 1, 1), "backgroundColor": (*s.g.ctx["background"][:3], 1), "black": (0, 0, 0, 1)}.get(fill)
    image.insert(image.new_layer("Background" if color else "Layer 1", color))
    s.open(image)
    s.choose([image.active], image)


def _make_layer(s: Studio, d: dict):
    image, u = s.image(), d["using"] if isinstance(d["using"], dict) else {}
    layer = image.new_layer(u.get("name") or _free_name(image, "Layer"))
    over = s.chosen(image)
    parent = over[0].parent if over else None
    at = image.siblings(over[0]).index(over[0]) if over else 0
    if over and isinstance(over[0], Group) and over[0].notes.get("open"):
        parent, at = over[0], 0
    image.insert(layer, at + (1 if d.get("below") else 0), parent)
    s.choose([layer], image)
    _dress(s, layer, u)
    return {"layerID": layer.id}


def _free_name(image: Image, word: str) -> str:
    taken = [int(m[1]) for one in image.layers() if (m := re.fullmatch(re.escape(word) + r" (\d+)", one.name))]
    return f"{word} {max(taken, default=0) + 1}"


def _make_group(s: Studio, d: dict):
    image, u = s.image(), d["using"] if isinstance(d["using"], dict) else {}
    source = d.get("from")
    items = s.find_layers([one for one in source if one.thing in LAYERS], image) if isinstance(source, Ref) else []
    group = Group(image, u.get("name") or d.get("name") or _free_name(image, "Group"))
    over = items or s.chosen(image)
    parent = over[0].parent if over else None
    image.insert(group, image.siblings(over[0]).index(over[0]) if over else 0, parent)
    items = [one for one in items if not any(p in items for p in _parents(one))]
    for at, one in enumerate(items):
        image.move(one, at, group)
    s.choose([group], image)
    _dress(s, group, u)
    return {"layerSectionStart": group.id}


def _make_channel(s: Studio, d: dict):
    image, at, using = s.image(), d.get("at"), d.get("using")
    steps = at if isinstance(at, Ref) else []
    if any(one.thing == "channel" and said(one.value) in ("mask", "userMask") for one in steps):
        layer = s.layer()
        if layer.mask is not None:
            raise ScriptError(NOT_NOW.format(s.label))
        word = said(using, "revealAll")
        if isinstance(layer, Group):
            full = 255 if image.bits == 8 else 65535
            layer.mask = Mask(layer, np.full((image.height, image.width), full, image.kind))
            layer.mask.x = layer.mask.y = 0
        else:
            _widen(layer)
            layer.mask = s.g.add_mask(layer, 0)
        chosen = image.selection if word in ("revealSelection", "hideSelection") else None
        if chosen is not None:
            plane = image.part_of(chosen, layer.mask.x, layer.mask.y, layer.mask.width, layer.mask.height)
            layer.mask.px = whole(plane if word == "revealSelection" else 1 - plane, layer.mask.px.dtype)
            image.select(None)
        elif word in ("hideAll", "hideSelection"):
            layer.mask.px[...] = 0
        elif word == "transparency" and isinstance(layer, Layer):
            layer.mask.px = layer.px[..., 3].copy()
        layer.mask.touched()
        s.on = "mask"
        return None
    u = using if isinstance(using, dict) else {}
    name = u.get("name") or d.get("name") or f"Alpha {len(image.channels) + 1}"
    made = image.insert(Channel(image, name, np.zeros((image.height, image.width), image.kind)))
    s.on = made
    return None


def _widen(layer: Layer) -> None:
    image = layer.image
    if layer.text or layer.vector is not None:
        return
    x0, y0, x1, y1 = min(0, layer.x), min(0, layer.y), max(image.width, layer.x + layer.width), max(image.height, layer.y + layer.height)
    if (x0, y0, x1 - x0, y1 - y0) != layer.rect:
        layer.resize(x1 - x0, y1 - y0, layer.x - x0, layer.y - y0)
        layer.x, layer.y = x0, y0


def _make_adjustment(s: Studio, d: dict):
    from core.skin_maker.scripts.ps_filters import adjustment
    image, u = s.image(), d["using"] if isinstance(d["using"], dict) else {}
    kind = u.get("type")
    kind = kind if isinstance(kind, dict) else {"_": str(kind or "")}
    name, values = adjustment(s, kind.get("_", ""), kind)
    layer = image.new_layer(u.get("name") or _free_name(image, _words(word_of(kind.get("_", "")))))
    layer.adjust = AdjustLayer(layer.name, name, values, image.width, image.height)
    layer.notes["type"] = kind
    _over_chosen(s, layer)
    if u.get("group"):
        layer.clip = True
    _dress(s, layer, u)
    return {"layerID": layer.id}


def _over_chosen(s: Studio, layer: Item) -> None:
    image, over = s.image(), s.chosen()
    image.insert(layer, image.siblings(over[0]).index(over[0]) if over else 0, over[0].parent if over else None)
    if image.selection is not None and isinstance(layer, Layer):
        layer.mask = s.g.add_mask(layer, 4)
        image.select(None)
    s.choose([layer], image)


def paint_kind(s: Studio, kind: dict, box: Optional[tuple] = None) -> Callable:
    image, word = s.image(), word_of(kind.get("_", ""))
    if "gradient" in word.casefold():
        g = kind.get("gradient") if isinstance(kind.get("gradient"), dict) else {}
        x, y, w, h = box or (0, 0, image.width, image.height)
        turn, form = math.radians(float(kind.get("angle", 90))), GRADIENTS.get(said(kind.get("type"), "linear"), "linear")
        share = float(kind.get("scale", 100)) / 100
        long = (abs(w * math.cos(turn)) + abs(h * math.sin(turn))) / 2 * share
        off = kind.get("offset") if isinstance(kind.get("offset"), dict) else {}
        mx, my = x + w / 2 + s.px(off.get("horizontal"), w), y + h / 2 + s.px(off.get("vertical"), h)
        dx, dy = math.cos(turn) * long, -math.sin(turn) * long
        start, end = ((mx, my), (mx + dx, my + dy)) if form not in ("linear",) else ((mx - dx, my - dy), (mx + dx, my + dy))
        return raster.gradient(raster.between(stops_of(s, g)), form, start, end, 0, image.width, "none", bool(kind.get("reverse")))
    if "pattern" in word.casefold():
        tile = pattern_tile(s, kind.get("pattern"))
        scale = float(kind.get("scale", 100)) / 100
        if abs(scale - 1) > 1e-3:
            tile = floats(raster.resized(whole(tile, np.uint16), max(1, round(tile.shape[1] * scale)), max(1, round(tile.shape[0] * scale)), "linear"))
        return lambda rows: tile[np.arange(rows.start or 0, rows.stop) % tile.shape[0]][:, np.arange(image.width) % tile.shape[1]]
    color = np.asarray((*(rgb(kind.get("color")) or s.g.ctx["foreground"][:3]), 1), np.float32)
    return lambda rows: np.broadcast_to(color, (rows.stop - (rows.start or 0), image.width, 4))


GRADIENTS = {"linear": "linear", "radial": "radial", "angle": "angle", "reflected": "bilinear", "diamond": "diamond", "shapeburst": "square"}


def stops_of(s: Studio, g: dict) -> list:
    named = {"foregroundColor": s.g.ctx["foreground"][:3], "backgroundColor": s.g.ctx["background"][:3]}
    colors = sorted(((float(one.get("location", 0)) / 4096, named.get(said(one.get("type"))) or rgb(one.get("color")) or (0, 0, 0)) for one in g.get("colors", ()) if isinstance(one, dict)), key=lambda one: one[0])
    clear = sorted(((float(one.get("location", 0)) / 4096, float(one.get("opacity", 100)) / 100) for one in g.get("transparency", ()) if isinstance(one, dict)), key=lambda one: one[0])
    if not colors:
        name = str(g.get("name", ""))
        try:
            look = s.g.gradient(name)
            return [(t, tuple(float(v) for v in look(np.array([t]))[0])) for t in np.linspace(0, 1, 33)]
        except ScriptError:
            colors = [(0, named["foregroundColor"]), (1, named["backgroundColor"])]
    clear = clear or [(0, 1.0), (1, 1.0)]
    out = []
    for at in sorted({one[0] for one in colors} | {one[0] for one in clear} | {0.0, 1.0}):
        color = tuple(float(np.interp(at, [c[0] for c in colors], [c[1][i] for c in colors])) for i in range(3))
        out.append((at, (*color, float(np.interp(at, [c[0] for c in clear], [c[1] for c in clear])))))
    return out


def pattern_tile(s: Studio, d) -> np.ndarray:
    name = str(d.get("name", "")) if isinstance(d, dict) else ""
    if name in s.g.patterns or Gimp.kept("patterns", name) is not None or not isinstance(d, dict):
        return s.g.pattern(name or None)
    return s.g.pattern(name)


def _make_content(s: Studio, d: dict):
    image, u = s.image(), d["using"] if isinstance(d["using"], dict) else {}
    kind = u.get("type") if isinstance(u.get("type"), dict) else {"_": "solidColorLayer"}
    if word_of(kind.get("_", "")) not in ("solidColorLayer", "gradientLayer", "patternLayer"):
        return _make_adjustment(s, d)
    shape = u.get("shape") if isinstance(u.get("shape"), dict) else None
    layer = image.new_layer(u.get("name") or _free_name(image, "Shape" if shape else {"gradientLayer": "Gradient Fill", "patternLayer": "Pattern Fill"}.get(word_of(kind.get("_", "")), "Color Fill")))
    layer.notes.update(type=kind, shape=shape, line=u.get("strokeStyle"))
    fill_content(s, layer)
    _over_chosen(s, layer)
    _dress(s, layer, u)
    return {"layerID": layer.id}


def fill_content(s: Studio, layer: Layer) -> None:
    image, kind, shape, line = layer.image, layer.notes.get("type") or {}, layer.notes.get("shape"), layer.notes.get("line")
    px = np.zeros((image.height, image.width, 4), np.float32)
    path = shape_of(s, shape) if shape else None
    box = path.boundingRect().getRect() if path is not None else None
    there = image.filled(path) if path is not None else None
    line = line if isinstance(line, dict) else {}
    if line.get("fillEnabled", True):
        px[:] = paint_kind(s, kind, box)(slice(0, image.height))
        if there is not None:
            px[..., 3] *= there
    if path is not None and line.get("strokeEnabled"):
        width, where = s.px(line.get("strokeStyleLineWidth", Unit(1, "pixelsUnit"))), said(line.get("strokeStyleLineAlignment"), "strokeStyleAlignCenter")
        outer = raster.stroked(path, width * (1 if where.endswith("Center") else 2))
        cover = image.filled(outer)
        cover = cover * there if where.endswith("Inside") else cover * (1 - there) if where.endswith("Outside") else cover
        ink = paint_kind(s, line.get("strokeStyleContent") or {"_": "solidColorLayer"}, box)(slice(0, image.height))
        alpha = ink[..., 3:] * cover[..., None] * float(line.get("strokeStyleOpacity", 100)) / 100
        total = alpha + px[..., 3:] * (1 - alpha)
        px = np.concatenate([(ink[..., :3] * alpha + px[..., :3] * px[..., 3:] * (1 - alpha)) / np.maximum(total, 1e-6), total], -1)
    layer.px, layer.x, layer.y = whole(px, image.kind), 0, 0
    layer.touched()


def shape_of(s: Studio, d: dict) -> QPainterPath:
    word, path = word_of(d.get("_", "")), QPainterPath()
    if word in ("rectangle", "roundedRect"):
        corners = [s.px(d.get(k)) for k in ("topLeft", "topRight", "bottomRight", "bottomLeft")] if "topLeft" in d or "topRight" in d else [s.px(d.get("radius"))] * 4
        box = s.box(d)
        most = min(box.width(), box.height()) / 2
        a, b, c, e = (min(most, max(0.0, v)) for v in corners)
        if not any((a, b, c, e)):
            path.addRect(box)
            return path
        left, top, right, bottom = box.left(), box.top(), box.right(), box.bottom()
        path.moveTo(left + a, top)
        path.lineTo(right - b, top)
        path.arcTo(right - 2 * b, top, 2 * b, 2 * b, 90, -90)
        path.lineTo(right, bottom - c)
        path.arcTo(right - 2 * c, bottom - 2 * c, 2 * c, 2 * c, 0, -90)
        path.lineTo(left + e, bottom)
        path.arcTo(left, bottom - 2 * e, 2 * e, 2 * e, 270, -90)
        path.lineTo(left, top + a)
        path.arcTo(left, top, 2 * a, 2 * a, 180, -90)
        path.closeSubpath()
    elif word == "ellipse":
        path.addEllipse(s.box(d))
    elif word in ("polygon", "lasso") and isinstance(d.get("points"), list):
        for i, one in enumerate(d["points"]):
            path.lineTo(*s.spot(one)) if i else path.moveTo(*s.spot(one))
        path.closeSubpath()
    elif word == "line" and isinstance(d.get("start"), dict):
        (x0, y0), (x1, y1), width = s.spot(d["start"]), s.spot(d["end"]), s.px(d.get("width", 1))
        line = QPainterPath(QPointF(x0, y0))
        line.lineTo(x1, y1)
        path = raster.stroked(line, max(0.5, width))
    elif "pathComponents" in d or word in ("pathClass", "path"):
        path = path_of(s, d)
    else:
        raise Missing(f"The script draws a “{word}”, which isn’t available here.")
    return path


def path_of(s: Studio, d: dict) -> QPainterPath:
    out = QPainterPath()
    for part in d.get("pathComponents", ()):
        one = QPainterPath()
        for sub in settings(part, "subpathListKey", "subpath", "subpathList", default=()):
            points = sub.get("points", ())
            if not points:
                continue
            spots = []
            for p in points:
                here = s.spot(p["anchor"])
                spots.append((s.spot(p["backward"]) if isinstance(p.get("backward"), dict) else here, here, s.spot(p["forward"]) if isinstance(p.get("forward"), dict) else here))
            one.moveTo(*spots[0][1])
            for a, b in zip(spots, spots[1:] + (spots[:1] if sub.get("closedSubpath") else [])):
                one.lineTo(*b[1]) if a[2] == a[1] and b[0] == b[1] else one.cubicTo(*a[2], *b[0], *b[1])
            if sub.get("closedSubpath"):
                one.closeSubpath()
        how = said(part.get("shapeOperation"), "add")
        one.setFillRule(out.fillRule())
        out = {"subtract": out.subtracted, "intersectWith": out.intersected, "intersect": out.intersected}.get(how, out.united if not out.isEmpty() and how == "addToShape" else lambda x: _joined(out, x))(one)
    return out


def _joined(a: QPainterPath, b: QPainterPath) -> QPainterPath:
    made = QPainterPath(a)
    made.addPath(b)
    return made


def _make_path(s: Studio, d: dict):
    image, source = s.image(), d.get("from")
    path = Path(image, str(d.get("name") or "Work Path"))
    if isinstance(source, Ref) and source and (source[0].value == "selection" or source[0].thing == "selection"):
        if image.selection is None:
            raise ScriptError(NOT_NOW.format(s.label))
        made = s.g.call("plug-in-sel2path", [1, image, None]) if s.g.knows("plug-in-sel2path") else None
        if made is None and image.paths:
            path = image.paths[0]
        path.name = str(d.get("name") or "Work Path")
        image.select(None)
    elif isinstance(d.get("to", source), dict):
        path.take(shape_of(s, d.get("to", source)))
    if path not in image.paths:
        image.insert(path)
    s.path = path


def _make_guide(s: Studio, d: dict):
    image, u = s.image(), d.get("using") or d.get("new") or {}
    down = said(u.get("orientation")) == "vertical"
    s.g.call("gimp-image-add-vguide" if down else "gimp-image-add-hguide", [image, round(s.px(u.get("position"), image.width if down else image.height))])


def _make_text(s: Studio, d: dict):
    from core.skin_maker.scripts.raster import draw_text
    image, u = s.image(), d["using"] if isinstance(d["using"], dict) else {}
    layer = Layer(image, u.get("name") or str(u.get("textKey", "")).replace("\r", " ").strip()[:40] or _free_name(image, "Layer"), image.empty(1, 1))
    layer.text = {"text": "", "font": "Arial", "size": 12 * image.resolution[0] / 72, "color": tuple(s.g.ctx["foreground"][:3]) + (1.0,), "align": "left", "base": [1, 0, 0, 0, 1, 0, 0, 0, 1]}
    take_text(s, layer, u)
    draw_text(layer)
    _over_chosen(s, layer)
    _dress(s, layer, {k: v for k, v in u.items() if k != "color"})
    return {"layerID": layer.id}


def take_text(s: Studio, layer: Layer, u: dict) -> None:
    image, text = layer.image, layer.text
    if "textKey" in u:
        text["text"] = str(u["textKey"]).replace("\r\n", "\n").replace("\r", "\n").replace("\x03", "\n")
    spot = u.get("textClickPoint")
    if isinstance(spot, dict):
        x, y = s.spot(spot, image)
        text["base"] = [1, 0, 0, 0, 1, 0, x, y, 1]
        text["shift"], layer.x, layer.y = (0, 0), 0, 0
    for shape in u.get("textShape", ()):
        if said(shape.get("char")) == "box" and isinstance(shape.get("bounds"), dict):
            b = shape["bounds"]
            text["box"] = tuple(abs(s.px(b.get(a)) - s.px(b.get(c))) for a, c in (("right", "left"), ("bottom", "top")))
    for one in u.get("textStyleRange", ())[:1]:
        style = one.get("textStyle") or {}
        name = style.get("fontPostScriptName") or " ".join(str(style[k]) for k in ("fontName", "fontStyleName") if style.get(k))
        if name:
            text["font"] = name
        size = settings(style, "impliedFontSize", "size")
        if size is not None:
            text["size"] = s.px(size, 0, image) if getattr(size, "unit", "noneUnit") != "noneUnit" else float(size)
        if "color" in style:
            text["color"] = (*rgb(style["color"], (0, 0, 0)), 1.0)
        for key, name_ in (("syntheticBold", "bold"), ("syntheticItalic", "italic")):
            if key in style:
                text[name_] = bool(style[key])
        if "tracking" in style:
            text["spacing"] = float(style["tracking"]) / 1000 * text["size"]
        if "underline" in style:
            text["underline"] = said(style["underline"]) not in ("underlineOff", "")
        if "strikethrough" in style:
            text["strikeout"] = said(style["strikethrough"]) not in ("strikethroughOff", "")
        if style.get("autoLeading") is False and "leading" in style:
            text["leading"] = s.px(style["leading"], 0, image)
        elif "autoLeading" in style or "leading" not in text:
            text["leading"] = text["size"] * 1.2
        if said(style.get("fontCaps")) == "allCaps":
            text["text"] = text["text"].upper()
    for one in u.get("paragraphStyleRange", ())[:1]:
        style = one.get("paragraphStyle") or {}
        if "align" in style:
            text["align"] = {"center": "center", "right": "right"}.get(said(style["align"]), "left")
        if "firstLineIndent" in style:
            text["indent"] = s.px(style["firstLineIndent"], 0, image)


MAKERS = {"document": _make_document, "layer": _make_layer, "artLayer": _make_layer, "layerSection": _make_group, "artboardSection": _make_group, "channel": _make_channel, "adjustmentLayer": _make_adjustment, "contentLayer": _make_content,
          "textLayer": _make_text, "path": _make_path, "workPath": _make_path, "guide": _make_guide, "snapshot": lambda s, d: s.history().snapshot(str(d.get("name") or "")) and None,
          "pattern": lambda s, d: _make_pattern(s, d), "gradient": lambda s, d: None, "brush": lambda s, d: None, "style": lambda s, d: None}


def _make_pattern(s: Studio, d: dict):
    image = s.image()
    there, left, top, right, bottom = image.bounds()
    name = str((d["using"] if isinstance(d["using"], dict) else {}).get("name") or d.get("name") or "Pattern")
    s.g.patterns[name] = image.composed()[top:bottom, left:right].copy()


def _dress(s: Studio, item: Item, u: dict) -> None:
    if "name" in u:
        item.name = str(u["name"])
    if "opacity" in u:
        item.opacity = min(1.0, max(0.0, float(u["opacity"]) / 100))
    if "fillOpacity" in u:
        item.fill = min(1.0, max(0.0, float(u["fillOpacity"]) / 100))
    if "mode" in u:
        item.mode = mode_of(u["mode"])
    if "group" in u and isinstance(u["group"], bool):
        item.clip = u["group"]
    if isinstance(u.get("layerEffects"), dict):
        set_effects(s, item, u["layerEffects"])
    if "userMaskEnabled" in u:
        item.mask_on = bool(u["userMaskEnabled"])
    if isinstance(u.get("layerLocking"), dict):
        _lock(item, u["layerLocking"])
    if isinstance(item, Layer) and item.px is not None and item.mask is not None:
        item.mask.x, item.mask.y = item.x, item.y


def set_effects(s: Studio, item: Item, d: dict) -> None:
    from core.skin_maker.psd import styles_of
    if "globalLightingAngle" in d:
        s.light = float(d["globalLightingAngle"])
    item.styles = styles_of(coded(d), s.light)
    item.notes["effects"] = d


def _lock(item: Item, d: dict) -> None:
    every = bool(d.get("protectAll"))
    if "protectTransparency" in d or every:
        item.lock_alpha = every or bool(d.get("protectTransparency"))
    if "protectPosition" in d or every:
        item.lock_position = every or bool(d.get("protectPosition"))


@does("applyLocking")
def _apply_locking(s: Studio, d: dict):
    for one in s.layers_of(d):
        one.lock_alpha = one.lock_position = False
        _lock(one, d.get("layerLocking") or {})


@does("set")
def _set(s: Studio, d: dict):
    first, steps, image, _layers = s.target(d)
    to, prop = d.get("to"), first.value if first.form == "property" else ""
    if first.thing == "color" or prop in ("foregroundColor", "backgroundColor"):
        which = "background" if "background" in str(prop) or "background" in said(first.value) else "foreground"
        found = rgb(to)
        if found is not None:
            s.g.ctx[which] = Color((*found, 1.0))
        return None
    if prop == "selection" or first.thing == "selection":
        return _select(s, d, "replace")
    if first.thing in LAYERS:
        for one in s.layers_of(d):
            _set_layer(s, one, to if isinstance(to, dict) else {}, prop, to)
        return None
    if first.thing == "layerEffects" or prop == "layerEffects":
        for one in s.layers_of(d):
            set_effects(s, one, to if isinstance(to, dict) else {})
        return None
    if first.thing == "channel":
        found = s.find_channel(first, image)
        if isinstance(found, Channel) and isinstance(to, dict):
            if "name" in to:
                found.name = str(to["name"])
            if "color" in to:
                found.color = rgb(to["color"], found.color)
            if "opacity" in to:
                found.opacity = float(to["opacity"]) / 100
        return None
    if first.thing == "document":
        if prop == "quickMask":
            from core.skin_maker.scripts.ps_extra import quick_mask
            return quick_mask(s, to is not False)
        if isinstance(to, dict) and "resolution" in to:
            image.resolution = (float(to["resolution"]),) * 2
        return None
    if first.thing in ("path", "workPath"):
        if isinstance(to, dict):
            s.path = s.path if s.path in image.paths and first.form == "ordinal" else None
            if s.path is None:
                s.path = image.insert(Path(image, "Work Path"))
            s.path.strokes = {}
            s.path.take(shape_of(s, to))
        return None
    if prop in ("textStyle", "paragraphStyle") or first.thing in ("textStyle", "paragraphStyle"):
        from core.skin_maker.scripts.raster import draw_text
        for one in s.layers_of({"target": Ref(x for x in d["target"] if x.thing in LAYERS)}) if any(x.thing in LAYERS for x in d["target"]) else s.chosen():
            if isinstance(one, Layer) and one.text and isinstance(to, dict):
                key = first.value if first.form == "property" else first.thing
                take_text(s, one, {f"{key}Range": [{"from": 0, "to": 1, key: to}]})
                draw_text(one)
        return None
    if prop in ("brush", "currentToolOptions") or first.thing in ("brush", "application"):
        brush = to.get("brush", to) if isinstance(to, dict) else {}
        for key, name in (("masterDiameter", "brush-size"), ("diameter", "brush-size")):
            if isinstance(brush, dict) and key in brush:
                s.g.ctx[name] = s.px(brush[key])
        if isinstance(brush, dict) and "hardness" in brush:
            s.g.ctx["brush-hardness"] = float(brush["hardness"]) / 100
        if isinstance(to, dict) and "opacity" in to:
            s.g.ctx["opacity"] = float(to["opacity"])
        return None
    raise Missing(f"The script changes “{prop or first.thing}” with Photoshop’s “set”, which isn’t available here.")


def _set_layer(s: Studio, one: Item, to: dict, prop: str, value) -> None:
    from core.skin_maker.scripts.raster import draw_text
    if prop and not to:
        to = {prop: value}
    _dress(s, one, to)
    kind = word_of(to.get("_", ""))
    if isinstance(one, Layer) and one.adjust is not None and (kind and kind not in LAYERS or isinstance(to.get("type"), dict)):
        from core.skin_maker.scripts.ps_filters import adjustment
        new = to["type"] if isinstance(to.get("type"), dict) else to
        name, values = adjustment(s, new.get("_", ""), new, one.adjust)
        one.adjust = AdjustLayer(one.name, name, values, one.image.width, one.image.height)
        one.notes["type"] = new
    elif isinstance(one, Layer) and one.notes.get("type") and (kind in ("solidColorLayer", "gradientLayer", "patternLayer") or isinstance(to.get("type"), dict) or "strokeStyle" in to):
        new = to["type"] if isinstance(to.get("type"), dict) else to if kind in ("solidColorLayer", "gradientLayer", "patternLayer") else {}
        one.notes["type"] = {**one.notes["type"], **new}
        if isinstance(to.get("strokeStyle"), dict):
            one.notes["line"] = {**(one.notes.get("line") or {}), **to["strokeStyle"]}
        fill_content(s, one)
    elif isinstance(one, Layer) and one.text and (kind == "textLayer" or {"textKey", "textStyleRange", "paragraphStyleRange", "textClickPoint"} & set(to)):
        take_text(s, one, to)
        draw_text(one)


@does("select")
def _select_(s: Studio, d: dict):
    first, _steps, image, _layers = s.target(d)
    if first.thing in LAYERS:
        found = s.find_layers([one for one in d["target"] if one.thing in LAYERS], image)
        how = said(d.get("selectionModifier"))
        if how == "addToSelection":
            found = list(dict.fromkeys(s.chosen(image) + found))
        elif how == "addToSelectionContinuous":
            flat = image.layers()
            both = [flat.index(one) for one in (*s.chosen(image), *found)]
            found = flat[min(both):max(both) + 1]
        elif how == "removeFromSelection":
            found = [one for one in s.chosen(image) if one not in found]
        if d.get("makeVisible") and not how:
            for one in found:
                one.visible = True
        s.choose(found, image)
        s.doc = image
    elif first.thing == "channel":
        found = s.find_channel(first, image)
        if isinstance(found, Channel):
            s.on, image.active_channel = found, found
        elif found in ("mask", "userMask"):
            if s.layer().mask is None:
                raise ScriptError(NOT_NOW.format(s.label))
            s.on = "mask"
        else:
            s.on = "layer"
            image.parts = [found in ("RGB", "targetEnum", "CMYK", "composite", name) for name in ("red", "green", "blue")] + [found not in ("red", "green", "blue")]
    elif first.thing == "document":
        s.doc = image if first.form != "offset" else s.find_image(first)
    elif first.thing in ("path", "workPath"):
        s.path = next((one for one in image.paths if first.form == "name" and one.name == first.value), image.paths[first.value - 1] if first.form == "index" and 0 < first.value <= len(image.paths) else image.paths[0] if image.paths else None)
    elif first.thing in ("snapshot", "historyState"):
        _go_back(s, first)
    elif first.thing == "brush":
        if first.form == "name":
            s.g.set_brush(str(first.value))
    elif first.thing.endswith("Tool") or first.thing in ("menuItem", "tool"):
        s.tool = first.thing
    elif first.thing in ("pattern", "gradient", "style", "character"):
        return None
    else:
        raise Missing(f"The script chooses a “{first.thing}” with Photoshop’s “select”, which isn’t available here.")
    return None


def _go_back(s: Studio, step: Step) -> None:
    history = s.history()
    every = history.snapshots if step.thing == "snapshot" else history.states
    if step.form == "offset":
        return s.go_back(by=int(step.value))
    if step.form in ("ordinal", "historyState"):
        word = said(step.value)
        return s.go_back(by=-1 if word in ("previous", "backward") else 1 if word in ("next", "forward") else 0) if word not in ("first", "last") else s.go_back(every[0 if word == "first" else -1] if every else None)
    found = next((one for one in [*reversed(history.states), *reversed(history.snapshots)] if one.name == step.value), None) if step.form == "name" else every[step.value - 1] if step.form == "index" and 0 < step.value <= len(every) else None
    if found is None:
        raise ScriptError(f"There is no “{step.value}” in the history of this picture.")
    s.go_back(found)


@does("undo undoEvent stepBackward")
def _undo(s: Studio, _d: dict):
    s.go_back(by=-1)


@does("redo stepForward")
def _redo(s: Studio, _d: dict):
    s.go_back(by=1)


@does("revert")
def _revert(s: Studio, _d: dict):
    s.go_back(s.history().states[0])


@does("deselect")
def _deselect(s: Studio, d: dict):
    first, _steps, image, _layers = s.target(d)
    if first.thing in ("path", "workPath"):
        s.path = None
    elif first.thing in ("", "selection", "channel") or first.value == "selection":
        image.select(None)


@does("selectNoLayers")
def _choose_none(s: Studio, _d: dict):
    s.choose([])


@does("selectAllLayers")
def _choose_all(s: Studio, _d: dict):
    s.choose(list(s.image().root))


@does("hide show")
def _hide(s: Studio, d: dict, on: Optional[bool] = None):
    target = d.get("target")
    groups = target if isinstance(target, list) and target and isinstance(target[0], Ref) else [target] if target else []
    on = s.label == "Show" if on is None else on
    for ref in groups or [Ref([Step("layer", "ordinal", Enum("ordinal", "targetEnum"))])]:
        ref = ref if isinstance(ref, Ref) else Ref([ref])
        if ref[0].thing == "channel":
            continue
        for one in s.layers_of({"target": ref}):
            one.visible = on


@does("delete")
def _delete(s: Studio, d: dict):
    first, _steps, image, _layers = s.target(d)
    if first.thing in ("", "selection") or first.value == "selection":
        drawable = s.drawable()
        s.keep(drawable)
        if image.selection is not None or True:
            s.g.cut(drawable, True)
    elif first.thing == "channel":
        found = s.find_channel(first, image)
        if isinstance(found, Channel):
            image.remove(found)
            s.on = "layer"
        else:
            layer = s.layer()
            if layer.mask is None:
                raise ScriptError(NOT_NOW.format(s.label))
            if d.get("apply") and isinstance(layer, Layer):
                layer.apply_mask()
            else:
                layer.mask.gone()
                layer.mask = None
            s.on = "layer"
    elif first.thing in LAYERS:
        found = s.layers_of(d)
        for one in found:
            if one.there and one in image.siblings(one):
                image.remove(one)
        s.choose([image.active] if image.active else [], image)
    elif first.thing in ("layerEffects", "dropShadow", "innerShadow", "outerGlow", "innerGlow", "bevelEmboss", "chromeFX", "solidFill", "gradientFill", "frameFX"):
        gone = {"dropShadow": "shadow", "innerShadow": "inner_shadow", "outerGlow": "outer_glow", "innerGlow": "inner_glow", "bevelEmboss": "bevel", "chromeFX": "satin", "solidFill": "color_overlay", "gradientFill": "gradient_overlay",
                "frameFX": "stroke"}.get(first.thing)
        for one in s.chosen(image):
            one.styles = {k: v for k, v in one.styles.items() if gone and k != gone}
    elif first.thing in ("path", "workPath"):
        found = s.path if s.path in image.paths else next((one for one in image.paths if one.name == first.value), image.paths[0] if image.paths else None)
        if found is not None:
            image.remove(found)
        s.path = None
    elif first.thing == "document":
        s.close(image)
    elif first.thing == "guide":
        image.guides.clear()
    elif first.thing in ("historyState", "snapshot"):
        history = s.history()
        history.snapshots = [one for one in history.snapshots if first.form == "name" and one.name != first.value]
    else:
        raise Missing(f"The script deletes a “{first.thing}”, which isn’t available here.")


@does("disableLayerStyle enableLayerStyle")
def _styles_on(s: Studio, d: dict):
    for one in s.layers_of(d):
        one.styles = {k: {**v, "on": s.label.startswith("Enable")} for k, v in one.styles.items()}


@does("copyEffects")
def _copy_effects(s: Studio, _d: dict):
    one = s.layer()
    s.style = {"styles": one.styles, "effects": one.notes.get("effects"), "opacity": one.opacity, "fill": one.fill, "mode": one.mode}


@does("pasteEffects")
def _paste_effects(s: Studio, d: dict):
    for one in s.layers_of(d):
        if s.style:
            one.styles, one.fill, one.opacity, one.mode = dict(s.style["styles"]), s.style["fill"], s.style["opacity"], s.style["mode"]
            one.notes["effects"] = s.style["effects"]


@does("applyStyle")
def _apply_style(s: Studio, d: dict):
    ref = d.get("using")
    name = ref[0].value if isinstance(ref, Ref) and ref else ""
    from core.skin_maker import presets
    found = Gimp.kept(presets.STYLES, str(name)) if hasattr(presets, "STYLES") else None
    if found is None:
        raise ScriptError(f"The script needs Photoshop’s style “{name}”. Import it under Presets first.")
    for one in s.layers_of(d):
        one.styles = dict(found[1].get("styles") or {})


@does("duplicate")
def _duplicate(s: Studio, d: dict):
    first, _steps, image, _layers = s.target(d)
    to = d.get("to")
    if first.value == "selection" or first.thing == "selection" or first.thing == "channel":
        return _keep_channel(s, d, first, image)
    if first.thing == "document":
        made = image.copy()
        made.name = str(d.get("name") or f"{os.path.splitext(s.title(image))[0]} copy")
        if d.get("merged"):
            made.flatten(None)
        s.open(made)
        return None
    if first.thing in LAYERS or not first.thing:
        where = image
        if isinstance(to, Ref) and any(one.thing == "document" for one in to):
            step = next(one for one in to if one.thing == "document")
            if step.form == "class":
                where = Image(s.world, image.width, image.height, image.bits)
                where.name, where.resolution = str(d.get("documentName") or "Untitled"), image.resolution
                s.open(where)
                s.doc = where
            else:
                where = s.find_image(step)
        elif isinstance(to, Ref) and to and to[0].thing == "document":
            where = s.find_image(to[0])
        names, out = d.get("name"), []
        for i, one in enumerate(s.layers_of(d)):
            made = one.copy(where)
            made.name = (names[i] if isinstance(names, list) else names) or (one.name + " copy" if where is image else one.name)
            if where is image:
                image.insert(made, image.siblings(one).index(one), one.parent)
            else:
                where.insert(made, 0)
            made.notes.update({k: v for k, v in one.notes.items() if k != "open"})
            out.append(made)
        if s.doc is where:
            s.choose(out, where)
        return None
    raise Missing(f"The script duplicates a “{first.thing}”, which isn’t available here.")


def _keep_channel(s: Studio, d: dict, first: Step, image: Image):
    if first.thing == "channel" and first.value != "selection":
        found = s.find_channel(first, image)
        plane = channel_plane(s, found, image)
    else:
        plane = image.selection if image.selection is not None else np.zeros((image.height, image.width), np.float32)
    to = d.get("to")
    target = s.find_channel(to[0], image) if isinstance(to, Ref) and to and to[0].form != "class" else None
    if isinstance(target, Channel):
        target.px = whole(plane, image.kind)
        target.touched()
        return None
    made = image.insert(Channel(image, str(d.get("name") or f"Alpha {len(image.channels) + 1}"), whole(plane, image.kind)))
    if first.thing == "channel" and first.value != "selection":
        s.on = made
    return None


def channel_plane(s: Studio, found, image: Image) -> np.ndarray:
    if isinstance(found, Channel):
        return floats(found.px)
    if found in ("mask", "userMask"):
        mask = s.layer().mask
        if mask is None:
            raise ScriptError(NOT_NOW.format(s.label))
        return image.placed(floats(mask.px), mask.x, mask.y)
    if found in ("transparency", "transparencyEnum"):
        layer = s.layer()
        if isinstance(layer, Group):
            return floats(image.composed([layer])[..., 3])
        return image.placed(floats(layer.px[..., 3]), layer.x, layer.y)
    f = floats(image.composed())
    return f[..., ("red", "green", "blue").index(found)] * f[..., 3] if found in ("red", "green", "blue") else raster.grey(f) * f[..., 3]


@does("move")
def _move(s: Studio, d: dict):
    first, _steps, image, _layers = s.target(d)
    to = d.get("to")
    if isinstance(to, dict) and ("horizontal" in to or "vertical" in to):
        dx, dy = s.spot(to)
        if first.value == "selection" or first.thing == "selection":
            if image.selection is not None:
                image.select(image.placed(image.selection, round(dx), round(dy)))
            return
        for one in s.layers_of(d):
            shift(s, one, dx, dy)
        return
    items = s.layers_of(d)
    if isinstance(to, Ref) and to:
        reorder(s, items, to[0], d.get("adjustment", True))


def shift(s: Studio, one: Item, dx: float, dy: float) -> None:
    image = one.image
    if isinstance(one, Layer) and image.selection is not None and one is image.active and s.on == "layer":
        found = s.g.cut(one, True)
        if found is not None:
            s.g.stamp(_wide(one), found[0], found[1] + round(dx), found[2] + round(dy))
            image.select(image.placed(image.selection, round(dx), round(dy)))
        return
    if (isinstance(one, Layer) and (one.text or one.vector is not None)) and one.follow(QTransform.fromTranslate(dx, dy), image.width, image.height):
        return
    one.moved_by(dx, dy)


def _wide(layer: Layer) -> Layer:
    _widen(layer)
    return layer


def reorder(s: Studio, items: list, step: Step, _adjust=True) -> None:
    image = s.image()
    for one in items if said(step.value) not in ("front", "next", "forward") else reversed(items):
        there, word = image.siblings(one), said(step.value)
        at = there.index(one)
        if step.form == "index":
            flat = [x for x in s.numbered(image) if x is not one]
            place = min(len(flat), max(0, int(step.value) - (1 if int(step.value) > s.numbered(image).index(one) else 0)))
            below = flat[place - 1] if place > 0 else None
            if place == 0:
                image.move(one, len(image.root), None)
            elif below is None:
                group = next(x for x in flat[place:] if isinstance(x, Group) and _end_of(s, flat, x) == place - 1)
                image.move(one, len(group.children), group)
            else:
                image.move(one, image.siblings(below).index(below), below.parent)
        elif word in ("front",):
            image.move(one, 0, None if one.parent is None else one.parent)
        elif word == "back":
            image.move(one, len(there), one.parent)
        elif word in ("next", "forward"):
            image.move(one, max(0, at - 1), one.parent)
        elif word in ("previous", "backward"):
            image.move(one, at + 1, one.parent)


def _end_of(s: Studio, flat: list, group: Group) -> int:
    at, open_ = flat.index(group) - 1, 1
    while at >= 0:
        if isinstance(flat[at], Group):
            open_ += 1
        elif flat[at] is None:
            open_ -= 1
            if not open_:
                return at
        at -= 1
    return -1


@does("copyToLayer cutToLayer")
def _to_layer(s: Studio, _d: dict):
    image, one = s.image(), s.layer()
    if image.selection is None or not isinstance(one, Layer):
        if s.label.startswith("Cut"):
            raise ScriptError(NOT_NOW.format(s.label))
        return _duplicate(s, {"name": _free_name(image, "Layer")})
    found = s.g.cut(one, s.label.startswith("Cut"))
    if found is None:
        raise ScriptError("Nothing of this layer is selected.")
    made = Layer(image, _free_name(image, "Layer"), found[0], found[1], found[2])
    image.insert(made, image.siblings(one).index(one), one.parent)
    image.select(None)
    s.choose([made], image)


@does("group groupLayer createClippingMask")
def _clip(s: Studio, d: dict):
    for one in s.layers_of(d):
        one.clip = True


@does("ungroup releaseClippingMask ungroupLayer")
def _unclip(s: Studio, d: dict):
    image = s.image()
    for one in s.layers_of(d):
        if isinstance(one, Group) and not one.clip:
            at, parent, inside = image.siblings(one).index(one), one.parent, list(one.children)
            for child in reversed(inside):
                image.move(child, at, parent)
            image.remove(one)
            s.choose(inside, image)
        else:
            one.clip = False


@does("ungroupLayersEvent")
def _ungroup(s: Studio, d: dict):
    _unclip(s, d)


@does("rasterizeLayer rasterizePlaced rasterizeTypeLayer rasterizeContent rasterizeTypeSheetList rasterizeAll")
def _rasterize(s: Studio, d: dict):
    for one in s.layers_of(d) if not s.label.endswith("all") else s.image().everything():
        if isinstance(one, Layer):
            px = one.px
            one.text = one.vector = None
            one.px = px
            one.touched()
            one.notes.pop("type", None)
            if said(d.get("what")) == "layerStyle" and one.styles:
                px = s.image().composed([one])
                one.px, one.x, one.y, one.styles = px, 0, 0, {}


@does("align")
def _align(s: Studio, d: dict):
    image, items, how = s.image(), s.layers_of(d), said(d.get("using"))
    boxes = {one: seen_box(one) for one in items}
    there, left, top, right, bottom = image.bounds()
    if not there and len(items) > 1 and not d.get("alignToCanvas"):
        left, top = min(b[0] for b in boxes.values()), min(b[1] for b in boxes.values())
        right, bottom = max(b[2] for b in boxes.values()), max(b[3] for b in boxes.values())
    for one, (x0, y0, x1, y1) in boxes.items():
        dx = {"ADSLefts": left - x0, "ADSRights": right - x1, "ADSCentersV": (left + right - x0 - x1) / 2}.get(how, 0)
        dy = {"ADSTops": top - y0, "ADSBottoms": bottom - y1, "ADSCentersH": (top + bottom - y0 - y1) / 2}.get(how, 0)
        if dx or dy:
            one.moved_by(round(dx), round(dy)) if not (isinstance(one, Layer) and one.follow(QTransform.fromTranslate(dx, dy), image.width, image.height)) else None


@does("distort distribute distribution")
def _distribute(s: Studio, d: dict):
    how, items = said(d.get("using")), s.layers_of(d)
    at = {"ADSLefts": lambda b: b[0], "ADSRights": lambda b: b[2], "ADSCentersV": lambda b: (b[0] + b[2]) / 2, "ADSTops": lambda b: b[1], "ADSBottoms": lambda b: b[3], "ADSCentersH": lambda b: (b[1] + b[3]) / 2}.get(how)
    if at is None or len(items) < 3:
        return
    across = how in ("ADSLefts", "ADSRights", "ADSCentersV")
    items = sorted(items, key=lambda one: at(seen_box(one)))
    first, last = at(seen_box(items[0])), at(seen_box(items[-1]))
    for i, one in enumerate(items[1:-1], 1):
        by = first + (last - first) * i / (len(items) - 1) - at(seen_box(one))
        one.moved_by(round(by) if across else 0, 0 if across else round(by))


def seen_box(one: Item) -> tuple:
    parts = [one] if isinstance(one, Layer) else [x for x in one.walk() if isinstance(x, Layer)]
    boxes = []
    for part in parts:
        if part.adjust is not None:
            continue
        there = part.px[..., 3] > 0
        rows, columns = np.flatnonzero(there.any(1)), np.flatnonzero(there.any(0))
        if len(rows):
            boxes.append((part.x + int(columns[0]), part.y + int(rows[0]), part.x + int(columns[-1]) + 1, part.y + int(rows[-1]) + 1))
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)) if boxes else (0, 0, 0, 0)


def move(s: Studio, one: Item, m: np.ndarray, how: str = "cubic") -> None:
    if isinstance(one, Group):
        for child in one.children:
            move(s, child, m, how)
        return
    if isinstance(one, Layer) and one.adjust is not None:
        return
    flat = abs(m[2, 0]) < 1e-12 and abs(m[2, 1]) < 1e-12
    if flat and isinstance(one, Layer) and one.follow(QTransform(m[0, 0], m[1, 0], m[0, 1], m[1, 1], m[0, 2], m[1, 2]), one.image.width, one.image.height):
        return
    if flat and np.allclose(m[:2, :2], np.eye(2)) and abs(m[0, 2] - round(m[0, 2])) < 1e-6 and abs(m[1, 2] - round(m[1, 2])) < 1e-6:
        one.moved_by(round(m[0, 2]), round(m[1, 2]))
        return
    s.g.transformed(one, m, 0, how, False)


def about(x: float, y: float, a: np.ndarray, to: tuple = (0.0, 0.0)) -> np.ndarray:
    o = np.array([x, y])
    return np.vstack([np.column_stack([a, o - a @ o + np.array(to)]), [0, 0, 1]])


_CORNERS = {"QCSAverage": (0.5, 0.5), "QCSCorner0": (0, 0), "QCSCorner1": (1, 0), "QCSCorner2": (1, 1), "QCSCorner3": (0, 1), "QCSSide0": (0.5, 0), "QCSSide1": (1, 0.5), "QCSSide2": (0.5, 1), "QCSSide3": (0, 0.5)}


@does("transform")
def _transform(s: Studio, d: dict):
    image, first = s.image(), s.target(d)[0]
    how = {"nearestNeighbor": "none", "bilinear": "linear"}.get(said(settings(d, "intersect", "interpolation")), "cubic")
    on_selection = first.value == "selection" or first.thing == "selection"
    if on_selection:
        there, left, top, right, bottom = image.bounds()
        items = []
    else:
        items = s.layers_of(d)
        parts = [seen_box(one) for one in items]
        parts = [b for b in parts if b[2] > b[0]] or [(0, 0, image.width, image.height)]
        left, top, right, bottom = min(b[0] for b in parts), min(b[1] for b in parts), max(b[2] for b in parts), max(b[3] for b in parts)
        if image.selection is not None:
            there, x0, y0, x1, y1 = image.bounds()
            left, top, right, bottom = max(left, x0), max(top, y0), min(right, x1), min(bottom, y1)
    m = matrix_of(s, d, (left, top, right, bottom))
    if on_selection:
        if image.selection is not None:
            image.select(floats(raster.warped(whole(image.selection, np.uint16), np.linalg.inv(m), 0, 0, image.width, image.height, "linear")))
        return
    for one in items:
        if isinstance(one, Layer) and image.selection is not None:
            found = s.g.cut(one, True)
            if found is not None:
                part = Layer(image, one.name, found[0], found[1], found[2])
                part.moved(np.linalg.inv(m), _box_of(m, part.rect), how)
                s.g.stamp(_wide(one), part.px, part.x, part.y)
                part.gone()
            continue
        move(s, one, m, how)
    if image.selection is not None:
        image.select(floats(raster.warped(whole(image.selection, np.uint16), np.linalg.inv(m), 0, 0, image.width, image.height, "linear")))


def _box_of(m: np.ndarray, rect: tuple) -> tuple:
    corners = [m @ np.array([x, y, 1.0]) for x in (rect[0], rect[0] + rect[2]) for y in (rect[1], rect[1] + rect[3])]
    xs, ys = [c[0] / c[2] for c in corners], [c[1] / c[2] for c in corners]
    left, top = math.floor(min(xs) + 1e-6), math.floor(min(ys) + 1e-6)
    return left, top, max(1, math.ceil(max(xs) - 1e-6) - left), max(1, math.ceil(max(ys) - 1e-6) - top)


def matrix_of(s: Studio, d: dict, box: tuple) -> np.ndarray:
    left, top, right, bottom = box
    w, h = right - left, bottom - top
    if isinstance(d.get("quadrilateral"), list) and isinstance(d.get("rectangle"), dict):
        r, q = d["rectangle"], [float(v) for v in d["quadrilateral"]]
        a = [(float(r.get(x, 0)), float(r.get(y, 0))) for x, y in (("left", "top"), ("right", "top"), ("right", "bottom"), ("left", "bottom"))]
        rows, ends = [], []
        for (x, y), (u, v) in zip(a, zip(q[::2], q[1::2])):
            rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
            ends += [u, v]
        return np.append(np.linalg.solve(np.array(rows, float), np.array(ends, float)), 1).reshape(3, 3)
    state = said(d.get("freeTransformCenterState"), "QCSAverage")
    if state == "QCSIndependent" and isinstance(d.get("position"), dict):
        x, y = s.spot(d["position"])
    else:
        share = _CORNERS.get(state, (0.5, 0.5))
        x, y = left + w * share[0], top + h * share[1]
    off = d.get("offset") if isinstance(d.get("offset"), dict) else {}
    sx = s.px(d["width"], w) / max(1e-9, w) if "width" in d else 1.0
    sy = s.px(d["height"], h) / max(1e-9, h) if "height" in d else 1.0
    if d.get("linked") and ("width" in d) != ("height" in d):
        sx = sy = sx if "width" in d else sy
    skew = d.get("skew") if isinstance(d.get("skew"), dict) else {}
    kx, ky = (math.tan(math.radians(float(skew.get(k, 0)))) for k in ("horizontal", "vertical"))
    turn = math.radians(float(d.get("angle", 0)))
    c, n = math.cos(turn), math.sin(turn)
    return about(x, y, np.array([[c, -n], [n, c]]) @ np.array([[1, -kx], [ky, 1]]) @ np.diag([sx or 1e-6, sy or 1e-6]), s.spot(off) if off else (0.0, 0.0))


@does("rotate")
def _rotate(s: Studio, d: dict):
    first, _steps, image, _layers = s.target(d)
    angle = float(settings(d, "angle", "by", default=0))
    if first.thing == "document" or not first.thing:
        if angle % 90 == 0:
            image.turn(int(angle // 90))
            return
        turn = math.radians(angle)
        c, n, w, h = abs(math.cos(turn)), abs(math.sin(turn)), image.width, image.height
        nw, nh = round(w * c + h * n), round(w * n + h * c)
        m = about(w / 2, h / 2, np.array([[math.cos(turn), -math.sin(turn)], [math.sin(turn), math.cos(turn)]]), ((nw - w) / 2, (nh - h) / 2))
        for one in image.root:
            move(s, one, m)
        image.width, image.height, image.selection = nw, nh, None
        for one in image.channels:
            one.px = np.zeros((nh, nw), one.px.dtype)
        return
    _transform(s, {**d, "angle": Unit(angle, "angleUnit")})


@does("flip")
def _flip(s: Studio, d: dict):
    first, _steps, image, _layers = s.target(d)
    down = said(d.get("axis")) == "vertical"
    if first.thing == "document":
        image.turn(0, "v" if down else "h")
        return
    _transform(s, {**d, "width": Unit(100 if down else -100, "percentUnit"), "height": Unit(-100 if down else 100, "percentUnit")})


def _selected(s: Studio, to, d: dict) -> Optional[np.ndarray]:
    image = s.image()
    if isinstance(to, dict):
        word = word_of(to.get("_", ""))
        smooth = bool(d.get("antiAlias", True))
        if "horizontal" in to and word in ("paint", "point", ""):
            x, y = s.spot(to)
            layer = image.active if isinstance(image.active, Layer) else None
            return image.like(None if d.get("merged") else layer, x - (0 if d.get("merged") or layer is None else layer.x), y - (0 if d.get("merged") or layer is None else layer.y), float(d.get("tolerance", 32)) / 255,
                              bool(d.get("contiguous", True)), bool(d.get("merged")), smooth=smooth)
        return image.filled(shape_of(s, to), smooth)
    if isinstance(to, Ref) and to:
        step = to[0]
        if step.thing in ("path", "workPath"):
            path = s.path if s.path in image.paths and step.form in ("ordinal", "class") else next((one for one in image.paths if one.name == step.value), image.paths[0] if image.paths else None)
            if path is None:
                raise ScriptError(NOT_NOW.format(s.label))
            return image.filled(path.outline(), bool(d.get("antiAlias", True)))
        if step.thing == "channel":
            keep = image.active
            layers = [one for one in to if one.thing in LAYERS]
            if layers:
                image.active = s.find_layers(layers, image)[0]
            try:
                plane = channel_plane(s, s.find_channel(step, image), image)
            finally:
                image.active = keep
            return 1 - plane if d.get("invert") else plane
    raise Missing(f"The script selects “{to}”, which isn’t available here.")


def _select(s: Studio, d: dict, how: str):
    image, to = s.image(), d.get("to")
    word = said(to)
    if isinstance(to, Enum):
        if word in ("none",):
            image.notes["selected"] = image.selection
            image.select(None)
        elif word in ("all", "allEnum"):
            image.select(np.ones((image.height, image.width), np.float32))
        elif word in ("previous",):
            image.select(image.notes.get("selected"))
        return None
    plane = _selected(s, to, d)
    if d.get("feather"):
        plane = image.feathered(plane, s.px(d["feather"]) * 3.5 / 2)
    image.select(plane, how)
    return None


@does("addTo")
def _add_to(s: Studio, d: dict):
    _select(s, d, "add") if "to" in d else _with_channel(s, d, "add")


@does("subtract subtractFrom")
def _subtract_from(s: Studio, d: dict):
    _select(s, d, "subtract") if "to" in d else _with_channel(s, d, "subtract")


@does("intersectWith intersect interfaceWhite")
def _intersect_with(s: Studio, d: dict):
    _select(s, d, "intersect") if "to" in d else _with_channel(s, d, "intersect")


def _with_channel(s: Studio, d: dict, how: str) -> None:
    image = s.image()
    channel = next((one for one in d.get("target", ()) if isinstance(one, Step) and one.thing == "channel" and one.value != "selection"), None)
    if channel is None:
        raise ScriptError(NOT_NOW.format(s.label))
    image.select(channel_plane(s, s.find_channel(channel, image), image), how)


def _need_selection(s: Studio) -> Image:
    if s.image().selection is None:
        raise ScriptError(f"The command “{s.label}” needs something that is selected.")
    return s.image()


@does("inverse")
def _inverse(s: Studio, _d: dict):
    image = _need_selection(s)
    image.select(1 - image.selection)


@does("feather")
def _feather(s: Studio, d: dict):
    image = _need_selection(s)
    image.select(image.feathered(image.selection, s.px(d.get("radius", 0)) * 3.5 / 2))


@does("expand")
def _expand(s: Studio, d: dict):
    _need_selection(s).grow(s.px(d.get("by", 1)))


@does("contract")
def _contract(s: Studio, d: dict):
    _need_selection(s).grow(-s.px(d.get("by", 1)), edge_counts=bool(d.get("selectionModifyEffectAtCanvasBounds", True)))


@does("border")
def _border(s: Studio, d: dict):
    _need_selection(s).border(s.px(d.get("width", 1)) / 2)


@does("smoothness")
def _smooth(s: Studio, d: dict):
    image = _need_selection(s)
    by = s.px(d.get("radius", 1)) / 2
    image.select(np.clip((raster.blurred(image.selection, by, by) - 0.5) * max(1.0, by) + 0.5, 0, 1))


@does("grow similar")
def _grow(s: Studio, d: dict):
    image, layer = _need_selection(s), s.layer()
    far, f = float(d.get("tolerance", 32)) / 255, layer.read() if isinstance(layer, Layer) else floats(image.composed())
    chosen = image.part_of(image.selection, layer.x, layer.y, f.shape[1], f.shape[0]) > 0.5
    if not chosen.any():
        return
    low, high = f[chosen].min(0) - far, f[chosen].max(0) + far
    there = ((f >= low) & (f <= high)).all(-1).astype(np.float32)
    if s.label == "Grow":
        from core.skin_maker import selection
        there = there * selection._flood(there > 0, chosen)
    image.select(image.placed(np.maximum(there, chosen), layer.x, layer.y))


@does("colorRange")
def _color_range(s: Studio, d: dict):
    image, far = s.image(), max(1.0, float(d.get("fuzziness", 40))) / 200
    f = floats(image.composed())
    word = said(d.get("colors"))
    if word in ("shadows", "midtones", "highlights"):
        light = raster.grey(f)
        plane = {"shadows": np.clip((0.33 - light) * 6, 0, 1), "highlights": np.clip((light - 0.67) * 6, 0, 1), "midtones": np.clip((0.25 - np.abs(light - 0.5)) * 8, 0, 1)}[word]
    elif word in ("reds", "radius", "yellow", "yellows", "greens", "cyans", "cyan", "blues", "magenta", "magentas"):
        from core.skin_maker.plugin_api import to_hsv
        hsv = to_hsv(f[..., :3])
        at = {"r": 0, "y": 1 / 6, "g": 2 / 6, "c": 3 / 6, "b": 4 / 6, "m": 5 / 6}[word[0]]
        plane = np.clip(1.5 - np.abs((hsv[..., 0] - at + 0.5) % 1 - 0.5) * 12, 0, 1) * hsv[..., 1]
    else:
        low, high = (rgb(d.get(k)) for k in ("minimum", "maximum"))
        color = low or high or s.g.ctx["foreground"][:3]
        mid = np.array([(a + b) / 2 for a, b in zip(low or color, high or color)], np.float32)
        half = np.array([abs(a - b) / 2 for a, b in zip(low or color, high or color)], np.float32)
        plane = np.clip(1 - np.maximum(np.abs(f[..., :3] - mid) - half, 0).max(-1) / far, 0, 1)
    plane = plane * f[..., 3]
    plane = 1 - plane if d.get("invert") else plane
    image.select(plane, "replace" if image.selection is None else "intersect")


def _ink(s: Studio, d: dict, drawable: Drawable):
    using = said(d.get("using"), "") or said(d.get("fillContents"), "")
    named = {"foregroundColor": s.g.ctx["foreground"][:3], "backgroundColor": s.g.ctx["background"][:3], "black": (0, 0, 0), "white": (1, 1, 1), "gray": (0.5, 0.5, 0.5)}
    if using == "pattern" or "pattern" in d and using in ("", "pattern"):
        return s.g.patterned(drawable, str(d["pattern"].get("name", "")) if isinstance(d.get("pattern"), dict) else None)
    if using in ("history", "saved", "snapshot"):
        state = d.get("state") or s.history().source()
        found = (state.kept or s.history().now().kept).texels(drawable)
        if found is None:
            raise ScriptError(NOT_NOW.format(s.label))
        full = np.zeros((drawable.height, drawable.width, 4), np.float32)
        px, x, y = found[0], found[1] - drawable.x, found[2] - drawable.y
        x0, y0, x1, y1 = max(0, x), max(0, y), min(drawable.width, x + px.shape[1]), min(drawable.height, y + px.shape[0])
        if x1 > x0 and y1 > y0 and px.ndim == 3:
            full[y0:y1, x0:x1] = floats(px[y0 - y:y1 - y, x0 - x:x1 - x])
        return full
    if using == "contentAware":
        return None
    color = named.get(using) or rgb(d.get("color")) or s.g.ctx["foreground"][:3]
    return np.asarray((*color, 1.0), np.float32)


@does("fill")
def _fill(s: Studio, d: dict):
    image, drawable = s.image(), s.drawable()
    s.keep(drawable)
    if isinstance(drawable, Layer):
        _widen(drawable)
    ink, mode, much = _ink(s, d, drawable), mode_of(d.get("mode")), float(d.get("opacity", 100)) / 100
    cover = None
    source = d.get("from")
    if isinstance(source, dict) and "horizontal" in source:
        x, y = s.spot(source)
        plane = image.like(None if d.get("merged") else drawable, x - (0 if d.get("merged") else drawable.x), y - (0 if d.get("merged") else drawable.y), float(d.get("tolerance", 32)) / 255, bool(d.get("contiguous", True)),
                           bool(d.get("merged")), smooth=bool(d.get("antiAlias", True)))
        cover = image.part_of(plane, drawable.x, drawable.y, drawable.width, drawable.height)
    first = s.target(d)[0]
    if first.thing in ("path", "workPath"):
        path = s.path if s.path in image.paths else image.paths[0] if image.paths else None
        if path is None:
            raise ScriptError(NOT_NOW.format(s.label))
        cover = image.part_of(image.filled(path.outline()), drawable.x, drawable.y, drawable.width, drawable.height)
    if ink is None:
        return _heal(s, drawable)
    kept, drawable.lock_alpha = drawable.lock_alpha, drawable.lock_alpha or bool(d.get("preserveTransparency"))
    try:
        painted(drawable, ink, cover, mode, much)
    finally:
        drawable.lock_alpha = kept


def _heal(s: Studio, d: Drawable) -> None:
    image = s.image()
    if image.selection is None:
        raise ScriptError(f"The command “{s.label}” needs something that is selected.")
    hole = image.part_of(image.selection, d.x, d.y, d.width, d.height) > 0.01
    f = d.read()
    known = (~hole).astype(np.float32) * (f[..., 3] > 0)
    out, left = f.copy(), hole.copy()
    for size in (2, 4, 8, 16, 32, 64, 128, 256):
        weight = raster.blurred(known, size, size)
        color = raster.blurred(f[..., :3] * known[..., None], size, size) / np.maximum(weight, 1e-6)[..., None]
        now = left & (weight > 0.02)
        out[now, :3], out[now, 3] = color[now], 1
        left &= ~now
        if not left.any():
            break
    d.put(out)


@does("stroke")
def _stroke(s: Studio, d: dict):
    image, drawable, first = s.image(), s.drawable(), s.target(d)[0]
    s.keep(drawable)
    if first.thing in ("path", "workPath") or "using" in d and "width" not in d:
        path = s.path if s.path in image.paths else image.paths[0] if image.paths else None
        if path is None:
            raise ScriptError(NOT_NOW.format(s.label))
        if isinstance(drawable, Layer):
            _widen(drawable)
        tool = str(d.get("using") or "paintbrushTool")
        s.g.stroke(drawable, path.outline(), {"eraserTool": "gimp-eraser", "pencilTool": "gimp-pencil", "smudgeTool": "gimp-smudge", "blurTool": "gimp-convolve"}.get(tool, "gimp-paintbrush"))
        return
    if image.selection is None:
        if not isinstance(drawable, Layer):
            raise ScriptError(f"The command “{s.label}” needs something that is selected.")
        chosen = image.placed(floats(drawable.px[..., 3]), drawable.x, drawable.y)
    else:
        chosen = image.selection
    if isinstance(drawable, Layer):
        _widen(drawable)
    width, where = s.px(d.get("width", 1)), said(d.get("location"), "center")
    from core.skin_maker.effects import widened
    out_, in_ = {"inside": (0, width), "outside": (width, 0)}.get(where, (width / 2, width / 2))
    outer = widened(chosen * 255, out_) / 255 if out_ else chosen
    inner = widened(np.pad(chosen, 1) * 255, -in_)[1:-1, 1:-1] / 255 if in_ else chosen
    cover = image.part_of(np.clip(outer - inner, 0, 1).astype(np.float32), drawable.x, drawable.y, drawable.width, drawable.height)
    kept, image.selection = image.selection, None
    lock, drawable.lock_alpha = drawable.lock_alpha, drawable.lock_alpha or bool(d.get("preserveTransparency"))
    try:
        painted(drawable, np.asarray((*(rgb(d.get("color")) or s.g.ctx["foreground"][:3]), 1.0), np.float32), cover, mode_of(d.get("mode")), float(d.get("opacity", 100)) / 100)
    finally:
        image.selection, drawable.lock_alpha = kept, lock


@does("gradient gradientClassEvent")
def _gradient(s: Studio, d: dict):
    drawable = s.drawable()
    s.keep(drawable)
    if isinstance(drawable, Layer):
        _widen(drawable)
    (x0, y0), (x1, y1) = s.spot(d["from"]), s.spot(d["to"])
    ox, oy = drawable.x, drawable.y
    g = d.get("gradient")
    g = g if isinstance(g, dict) else {"colors": [{"color": color_of(s.g.ctx["foreground"]), "location": 0}, {"color": color_of(s.g.ctx["background"]), "location": 4096}]}
    stops = stops_of(s, g)
    if d.get("useMask", d.get("transparency")) is False:
        stops = [(at, (*c[:3], 1.0)) for at, c in stops]
    painted(drawable, raster.gradient(raster.between(stops), GRADIENTS.get(said(d.get("type"), "linear"), "linear"), (x0 - ox, y0 - oy), (x1 - ox, y1 - oy), 0, drawable.width, "none", bool(d.get("reverse"))), None, mode_of(d.get("mode")),
            float(d.get("opacity", 100)) / 100)


@does("copy cut")
def _copy(s: Studio, _d: dict):
    drawable = s.drawable()
    if s.label == "Cut":
        s.keep(drawable)
    found = s.g.cut(drawable, s.label == "Cut")
    if found is None or not found[0][..., 3].any():
        raise ScriptError("There is nothing selected on this layer that could be copied.")
    s.copied = found
    s.g.clipboard = found


@does("copyMerged")
def _copy_merged(s: Studio, _d: dict):
    image = s.image()
    there, left, top, right, bottom = image.bounds()
    px = image.composed()[top:bottom, left:right].copy()
    if image.selection is not None:
        px[..., 3] = whole(floats(px[..., 3]) * image.selection[top:bottom, left:right], px.dtype)
    s.copied = s.g.clipboard = (px, left, top)


@does("paste pasteInto pasteOutside")
def _paste(s: Studio, d: dict):
    image = s.image()
    if s.copied is None:
        raise ScriptError("Nothing has been copied yet.")
    px, x, y = s.copied
    px = px if px.dtype == image.kind else whole(floats(px), image.kind)
    there, left, top, right, bottom = image.bounds()
    if s.on == "mask" or isinstance(s.on, Channel):
        s.g.stamp(s.drawable(), px, x, y)
        return
    if not (d.get("inPlace") or said(d.get("as")) == "pasteInPlace") or x + px.shape[1] > image.width or y + px.shape[0] > image.height:
        x, y = (left + right - px.shape[1]) // 2, (top + bottom - px.shape[0]) // 2
    layer, over = Layer(image, _free_name(image, "Layer"), px.copy(), x, y), s.chosen()
    image.insert(layer, image.siblings(over[0]).index(over[0]) if over else 0, over[0].parent if over else None)
    if there and not s.label == "Paste":
        layer.mask = s.g.add_mask(layer, 4)
        if s.label.endswith("outside"):
            layer.mask.px = np.iinfo(layer.mask.px.dtype).max - layer.mask.px
    image.select(None)
    s.choose([layer], image)


@does("fade")
def _fade(s: Studio, d: dict):
    if s.last is None or not s.last[0].there or s.last[0].px.shape != s.last[1].shape:
        raise ScriptError(NOT_NOW.format(s.label))
    drawable, before, x, y = s.last
    made, much, mode = drawable.px, float(d.get("opacity", 100)) / 100, mode_of(d.get("mode"))
    new, old = floats(made), floats(before)
    if new.ndim == 2:
        drawable.px = whole(old + (new - old) * much, made.dtype)
    else:
        color = new[..., :3] if mode == "normal" else raster.mixed(old[..., :3], new[..., :3], mode)
        alpha = old[..., 3:] + (new[..., 3:] - old[..., 3:]) * much
        mixed = (old[..., :3] * old[..., 3:] * (1 - much) + color * new[..., 3:] * much) / np.maximum(alpha, 1e-6)
        drawable.px = whole(np.concatenate([np.where(alpha > 1e-6, mixed, new[..., :3]), alpha], -1), made.dtype)
    drawable.touched()


@does("applyImage applyImageEvent")
def _apply_image(s: Studio, d: dict):
    w = d.get("with") if isinstance(d.get("with"), dict) else d
    drawable, source = s.drawable(), w.get("to")
    image, other = s.image(), s.image()
    s.keep(drawable)
    items, channel = None, "RGB"
    if isinstance(source, Ref):
        for one in source:
            if one.thing == "document":
                other = s.find_image(one)
        for one in source:
            if one.thing in LAYERS and said(one.value) not in ("merged",):
                items = s.find_layers([one], other)
            elif one.thing == "channel":
                channel = s.find_channel(one, other)
    px = floats(other.composed(items))
    if isinstance(channel, Channel) or channel in ("red", "green", "blue", "mask", "transparency"):
        plane = channel_plane(s, channel, other) if items is None or isinstance(channel, Channel) else px[..., ("red", "green", "blue").index(channel)] if channel in ("red", "green", "blue") else px[..., 3]
        px = np.stack([plane, plane, plane, np.ones_like(plane)], -1)
    if w.get("invert"):
        px[..., :3] = 1 - px[..., :3]
    if px.shape[:2] != (image.height, image.width):
        raise ScriptError("The two pictures don’t have the same size.")
    px = px[max(0, drawable.y):drawable.y + drawable.height, max(0, drawable.x):drawable.x + drawable.width]
    full = np.zeros((drawable.height, drawable.width, 4), np.float32)
    full[max(0, -drawable.y):max(0, -drawable.y) + px.shape[0], max(0, -drawable.x):max(0, -drawable.x) + px.shape[1]] = px
    painted(drawable, full, None, mode_of(w.get("calculation") or w.get("mode")), float(w.get("opacity", 100)) / 100)


@does("exchange")
def _exchange(s: Studio, _d: dict):
    s.g.ctx["foreground"], s.g.ctx["background"] = s.g.ctx["background"], s.g.ctx["foreground"]


@does("reset")
def _reset(s: Studio, d: dict):
    if s.target(d)[0].thing in ("color", "", "application"):
        s.g.ctx["foreground"], s.g.ctx["background"] = Color((0, 0, 0, 1)), Color((1, 1, 1, 1))


@does("blendImageFadeInMissing toggleLayerFX batchPlayNothing notify purge redraw toggleOthers setBrushStroke historyStateChanged invokeCommand makeVisible freeTransform releaseDocument assignProfile convertToProfile profileToProfile proofSetup proofColors")
def _nothing(s: Studio, _d: dict):
    return None


@does("play")
def _play(s: Studio, d: dict):
    ref = d.get("target")
    action = next((one.value for one in ref if one.thing in ("action", "command") and one.form in ("name", "index")), None) if isinstance(ref, Ref) else None
    group = next((one.value for one in ref if one.thing == "actionSet"), "") if isinstance(ref, Ref) else ""
    do_action(s, str(action or ""), str(group or ""))


def do_action(s: Studio, name: str, group: str = "") -> None:
    every = s.sets()
    found = next((steps for g, n, steps in every if n.casefold() == name.casefold() and (not group or g.casefold() == group.casefold())), None) or next((steps for _g, n, steps in every if n.casefold() == name.casefold()), None)
    if found is None:
        raise ScriptError(f"The action “{name}” isn’t there. Add the .atn file it is in.")
    run_steps(s, found)


def run_steps(s: Studio, steps: list) -> None:
    for i, (name, d, *_rest) in enumerate(steps):
        if s.run is not None and len(steps) > 1 and s.depth == 0:
            s.run.progress(i / len(steps))
        try:
            s.play(name, d)
        except ScriptError as e:
            if not getattr(e, "at", 0) and s.depth == 0:
                e.at = i + 1
            raise


@does("stop")
def _stop(s: Studio, d: dict):
    text = str(d.get("message") or "")
    if s.run is None or not text:
        return
    if d.get("continue"):
        if not s.run.ask("confirm", text=text, yes="Continue", no="Stop"):
            raise raster.Stopped()
    else:
        s.run.ask("message", text=text)
        raise raster.Stopped()
