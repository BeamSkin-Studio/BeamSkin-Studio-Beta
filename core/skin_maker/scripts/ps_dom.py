from __future__ import annotations

import colorsys
import fnmatch
import math
import os
import re
import shutil
import sys
import tempfile
import time
from typing import Callable, Optional

import numpy as np

from core.skin_maker.scripts import raster
from core.skin_maker.scripts.codes import CODES, code_of, word_of
from core.skin_maker.scripts.gimp import Color, Missing
from core.skin_maker.scripts.ps_commands import NOT_NOW, Enum, FilePath, Kind, Ref, Step, Studio, Unit, color_of, mode_of, mode_word, move, about, said, seen_box
from core.skin_maker.scripts.raster import Channel as RasterChannel
from core.skin_maker.scripts.raster import Group, Image, Layer, Path, ScriptError, floats, whole

VERSION = "26.0.0"


class PsError(ScriptError):

    def __init__(self, text: str, number: int = 8800):
        super().__init__(text)
        self.number = number


def none_such(what: str = "") -> PsError:
    return PsError(f"No such element{f': “{what}”' if what else ''}.", 1302)


class Length(float):
    unit = "px"

    def __new__(cls, value, unit="px"):
        made = super().__new__(cls, value)
        made.unit = unit
        return made


class Const(str):
    kind = ""

    def __new__(cls, kind, value):
        made = super().__new__(cls, value)
        made.kind = kind
        return made


_UNITS = {"PIXELS": "px", "INCHES": "in", "CM": "cm", "MM": "mm", "POINTS": "pt", "PICAS": "pc", "PERCENT": "%"}
_INCH = {"in": 1.0, "cm": 1 / 2.54, "mm": 1 / 25.4, "pt": 1 / 72, "pc": 1 / 6, "ft": 12.0}


def _px(v) -> Unit:
    return Unit(v, "pixelsUnit")


def _pc(v) -> Unit:
    return Unit(v, "percentUnit")


def _word(v, default: str = "") -> str:
    return str(v).casefold().replace("_", "").replace(" ", "") if v is not None else default


_MODES = {"normal": "normal", "dissolve": "dissolve", "darken": "darken", "multiply": "multiply", "colorburn": "colorBurn", "linearburn": "linearBurn", "darkercolor": "darkerColor", "lighten": "lighten", "screen": "screen",
          "colordodge": "colorDodge", "lineardodge": "linearDodge", "lightercolor": "lighterColor", "overlay": "overlay", "softlight": "softLight", "hardlight": "hardLight", "vividlight": "vividLight", "linearlight": "linearLight",
          "pinlight": "pinLight", "hardmix": "hardMix", "difference": "difference", "exclusion": "exclusion", "subtract": "blendSubtraction", "divide": "blendDivide", "hue": "hue", "saturation": "saturation", "colorblend": "color", "color": "color",
          "luminosity": "luminosity", "passthrough": "passThrough", "behind": "behind", "clear": "clear"}
_MODE_CONST = {"colorBurn": "COLORBURN", "linearBurn": "LINEARBURN", "darkerColor": "DARKERCOLOR", "colorDodge": "COLORDODGE", "linearDodge": "LINEARDODGE", "lighterColor": "LIGHTERCOLOR", "softLight": "SOFTLIGHT", "hardLight": "HARDLIGHT",
               "vividLight": "VIVIDLIGHT", "linearLight": "LINEARLIGHT", "pinLight": "PINLIGHT", "hardMix": "HARDMIX", "blendSubtraction": "SUBTRACT", "subtract": "SUBTRACT", "blendDivide": "DIVIDE", "divide": "DIVIDE", "color": "COLORBLEND",
               "passThrough": "PASSTHROUGH", "add": "LINEARDODGE"}


def _mode(v) -> Enum:
    return Enum("blendMode", _MODES.get(_word(v, "normal"), "normal"))


class Thing:
    _name = ""

    def __init__(self, ps: "App"):
        self._ps = ps
        self._more: dict = {}

    @property
    def typename(self) -> str:
        return self._name or type(self).__name__

    def toString(self) -> str:
        return f"[{self.typename}{f' {self._said()}' if self._said() else ''}]"

    def _said(self) -> str:
        return ""


class Collection(Thing):

    def _items(self) -> list:
        return []

    @property
    def length(self) -> int:
        return len(self._items())

    def _named(self, name):
        return next((one for one in self._items() if one.name == name), None)

    def getByName(self, name):
        found = self._named(name)
        if found is None:
            raise none_such(str(name))
        return found

    def removeAll(self):
        for one in list(self._items()):
            one.remove()

    def index(self, one):
        return self._items().index(one)


class _Part(Thing):

    def __init__(self, ps, whole_):
        super().__init__(ps)
        self._whole = whole_

    def _get(self) -> tuple:
        raise NotImplementedError

    def _put(self, *values):
        raise NotImplementedError


def _worded(v):
    return type(v)({word_of(k): _worded(x) for k, x in v.items()}) if type(v) is dict else [_worded(x) for x in v] if type(v) is list else v


def _number_of(at: int, low: float, high: float):
    def get(self):
        return self._get()[at]

    def put(self, v):
        now = list(self._get())
        now[at] = min(high, max(low, float(v)))
        self._put(*now)
    return property(get, put)


class RGBColor(_Part):
    def _get(self):
        return tuple(v * 255 for v in self._whole._rgb())

    def _put(self, r, g, b):
        self._whole._take((r / 255, g / 255, b / 255), "RGB")
    red, green, blue = (_number_of(i, 0, 255) for i in range(3))

    @property
    def hexValue(self):
        return "%02X%02X%02X" % tuple(min(255, max(0, round(v))) for v in self._get())

    @hexValue.setter
    def hexValue(self, v):
        text = str(v).strip().lstrip("#")
        if not re.fullmatch(r"[0-9a-fA-F]{6}", text):
            raise PsError(f"“{v}” is no colour: it has to be six hexadecimal digits.", 1242)
        self._put(*(int(text[i:i + 2], 16) for i in (0, 2, 4)))


class HSBColor(_Part):
    def _get(self):
        kept = self._whole._kept.get("HSB")
        if kept and kept[1] == self._whole._rgb():
            return kept[0]
        h, s, v = colorsys.rgb_to_hsv(*self._whole._rgb())
        return h * 360, s * 100, v * 100

    def _put(self, h, s, b):
        self._whole._take(colorsys.hsv_to_rgb(h / 360 % 1, s / 100, b / 100), "HSB")
        self._whole._kept["HSB"] = (h, s, b), self._whole._rgb()
    hue, saturation, brightness = _number_of(0, 0, 360), _number_of(1, 0, 100), _number_of(2, 0, 100)


class CMYKColor(_Part):
    def _get(self):
        kept = self._whole._kept.get("CMYK")
        if kept and kept[1] == self._whole._rgb():
            return kept[0]
        r, g, b = self._whole._rgb()
        k = 1 - max(r, g, b)
        return tuple((1 - v - k) / (1 - k) * 100 if k < 1 else 0.0 for v in (r, g, b)) + (k * 100,)

    def _put(self, c, m, y, k):
        self._whole._take(tuple((1 - v / 100) * (1 - k / 100) for v in (c, m, y)), "CMYK")
        self._whole._kept["CMYK"] = (c, m, y, k), self._whole._rgb()
    cyan, magenta, yellow, black = (_number_of(i, 0, 100) for i in range(4))


class GrayColor(_Part):
    def _get(self):
        r, g, b = self._whole._rgb()
        return ((1 - (0.299 * r + 0.587 * g + 0.114 * b)) * 100,)

    def _put(self, v):
        self._whole._take((1 - v / 100,) * 3, "GRAYSCALE")
    gray = _number_of(0, 0, 100)


class LabColor(_Part):
    def _get(self):
        kept = self._whole._kept.get("LAB")
        if kept and kept[1] == self._whole._rgb():
            return kept[0]
        light = np.array([v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in self._whole._rgb()])
        x, y, z = (np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]) @ light) / (0.9505, 1.0, 1.089)
        fx, fy, fz = (v ** (1 / 3) if v > 0.008856 else 7.787 * v + 16 / 116 for v in (x, y, z))
        return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)

    def _put(self, l, a, b):
        from core.skin_maker.scripts.ps_commands import rgb
        self._whole._take(rgb({"luminance": l, "a": a, "b": b}), "LAB")
        self._whole._kept["LAB"] = (l, a, b), self._whole._rgb()
    l, a, b = _number_of(0, 0, 100), _number_of(1, -128, 127), _number_of(2, -128, 127)


class NoColor(Thing):
    pass


class SolidColor(Thing):

    def __init__(self, ps, color=(0.0, 0.0, 0.0), which: str = ""):
        super().__init__(ps)
        self._color, self._which, self._kept, self._model = tuple(color)[:3], which, {}, "RGB"
        self._parts: dict = {}

    def _rgb(self) -> tuple:
        return tuple(self._ps._studio.g.ctx[self._which][:3]) if self._which else self._color

    def _take(self, color, model: str) -> None:
        color = tuple(min(1.0, max(0.0, float(v))) for v in color)
        self._model = model
        if self._which:
            self._ps._studio.g.ctx[self._which] = Color((*color, 1.0))
        else:
            self._color = color

    def _part(self, kind):
        return self._parts.setdefault(kind, kind(self._ps, self))

    def _from(self, v) -> None:
        if isinstance(v, SolidColor):
            self._take(v._rgb(), v._model)
        elif isinstance(v, _Part):
            self._take(v._whole._rgb(), self._model)
        elif isinstance(v, dict):
            from core.skin_maker.scripts.ps_commands import rgb
            self._take(rgb(v, (0, 0, 0)), "RGB")
    rgb, hsb, cmyk, lab, gray = (property(lambda self, k=k: self._part(k), lambda self, v, k=k: self._from(v)) for k in (RGBColor, HSBColor, CMYKColor, LabColor, GrayColor))

    @property
    def nearestWebColor(self):
        return SolidColor(self._ps, tuple(round(v * 5) / 5 for v in self._rgb())).rgb

    @property
    def model(self):
        return Const("ColorModel", self._model)

    @model.setter
    def model(self, v):
        self._model = str(v)

    def isEqual(self, other):
        return isinstance(other, SolidColor) and all(abs(a - b) < 0.002 for a, b in zip(self._rgb(), other._rgb()))

    def _said(self):
        return self._part(RGBColor).hexValue


class ActionDescriptor(Thing):

    def __init__(self, ps, d: Optional[dict] = None):
        super().__init__(ps)
        self._d = d if d is not None else {}

    def _put(self, key, v):
        self._d[self._ps._key(key)] = v

    def putBoolean(self, key, v):
        self._put(key, bool(v))

    def putClass(self, key, v):
        self._put(key, Kind(self._ps._key(v)))

    def putData(self, key, v):
        self._put(key, str(v))

    def putDouble(self, key, v):
        self._put(key, float(v))

    def putEnumerated(self, key, kind, v):
        self._put(key, Enum(self._ps._key(kind), self._ps._key(v)))

    def putInteger(self, key, v):
        self._put(key, int(v))
    putLargeInteger = putInteger

    def putList(self, key, v):
        self._put(key, v._list)

    def putObject(self, key, kind, v):
        self._put(key, {**v._d, "_": self._ps._key(kind)})

    def putPath(self, key, v):
        self._put(key, FilePath(self._ps._path(v)))

    def putReference(self, key, v):
        self._put(key, v._ref)

    def putString(self, key, v):
        self._put(key, str(v))

    def putUnitDouble(self, key, unit, v):
        self._put(key, Unit(float(v), self._ps._key(unit)))

    def _get(self, key):
        word = self._ps._key(key)
        if word not in self._d:
            raise PsError(f"The requested property “{word}” does not exist.", 1302)
        return self._d[word]

    def _keys(self) -> list:
        return [k for k in self._d if k != "_"]

    @property
    def count(self):
        return len(self._keys())

    def hasKey(self, key):
        return self._ps._key(key) in self._d

    def getKey(self, at):
        keys = self._keys()
        if not 0 <= at < len(keys):
            raise none_such()
        return self._ps._id(keys[int(at)])

    def getType(self, key):
        return self._ps._type_of(self._get(key))

    def getBoolean(self, key):
        return bool(self._get(key))

    def getClass(self, key):
        v = self._get(key)
        return self._ps._id(v.get("_", "") if isinstance(v, dict) else str(v))

    def getData(self, key):
        return str(self._get(key))

    def getDouble(self, key):
        return float(self._get(key))
    getUnitDoubleValue = getDouble

    def getEnumerationType(self, key):
        return self._ps._id(self._get(key).kind)

    def getEnumerationValue(self, key):
        return self._ps._id(said(self._get(key)))

    def getInteger(self, key):
        return int(round(float(self._get(key))))
    getLargeInteger = getInteger

    def getList(self, key):
        return ActionList(self._ps, self._get(key))

    def getObjectType(self, key):
        return self._ps._id(self._get(key).get("_", "object"))

    def getObjectValue(self, key):
        return ActionDescriptor(self._ps, self._get(key))

    def getPath(self, key):
        return self._ps.File(str(self._get(key)))

    def getReference(self, key):
        return ActionReference(self._ps, self._get(key))

    def getString(self, key):
        v = self._get(key)
        return said(v) if isinstance(v, (str, Enum)) else str(v)

    def getUnitDoubleType(self, key):
        return self._ps._id(getattr(self._get(key), "unit", "noneUnit"))

    def clear(self):
        self._d.clear()

    def erase(self, key):
        self._d.pop(self._ps._key(key), None)

    def isEqual(self, other):
        return isinstance(other, type(self)) and other._d == self._d

    def toStream(self):
        raise Missing("The script wants the bytes of Photoshop’s own notation (toStream), which aren’t available here.")


class ActionList(Thing):
    def __init__(self, ps, items: Optional[list] = None):
        super().__init__(ps)
        self._list = items if items is not None else []

    def _one(self, at) -> ActionDescriptor:
        if not 0 <= int(at) < len(self._list):
            raise none_such()
        return ActionDescriptor(self._ps, {"target": self._list[int(at)]})

    def _add(self, name: str, *args) -> None:
        made = ActionDescriptor(self._ps)
        getattr(made, name)("target", *args)
        self._list.append(made._d["target"])

    @property
    def count(self):
        return len(self._list)

    def clear(self):
        self._list.clear()

    def isEqual(self, other):
        return isinstance(other, ActionList) and other._list == self._list


for _name in ("Boolean", "Class", "Data", "Double", "Enumerated", "Integer", "LargeInteger", "List", "Object", "Path", "Reference", "String", "UnitDouble"):
    setattr(ActionList, f"put{_name}", (lambda name: lambda self, a=None, b=None: self._add(name, *((a, b) if name in ("putEnumerated", "putObject", "putUnitDouble") else (a,))))(f"put{_name}"))
for _name in ("getType", "getBoolean", "getClass", "getData", "getDouble", "getUnitDoubleValue", "getEnumerationType", "getEnumerationValue", "getInteger", "getLargeInteger", "getList", "getObjectType", "getObjectValue", "getPath", "getReference",
              "getString", "getUnitDoubleType"):
    setattr(ActionList, _name, (lambda name: lambda self, at=0: getattr(self._one(at), name)("target"))(_name))


class ActionReference(Thing):
    def __init__(self, ps, ref: Optional[Ref] = None):
        super().__init__(ps)
        self._ref = ref if ref is not None else Ref()

    def putClass(self, kind):
        self._ref.append(Step(self._ps._key(kind), "class"))

    def putEnumerated(self, kind, type_, v):
        kind, type_ = self._ps._key(kind), self._ps._key(type_)
        self._ref.append(Step(kind, "channel" if type_ == "channel" else "ordinal", Enum(type_, self._ps._key(v))))

    def putIdentifier(self, kind, v):
        self._ref.append(Step(self._ps._key(kind), "id", int(v)))

    def putIndex(self, kind, v):
        self._ref.append(Step(self._ps._key(kind), "index", int(v)))

    def putName(self, kind, v):
        self._ref.append(Step(self._ps._key(kind), "name", str(v)))

    def putOffset(self, kind, v):
        self._ref.append(Step(self._ps._key(kind), "offset", int(v)))

    def putProperty(self, kind, v):
        self._ref.append(Step(self._ps._key(kind), "property", self._ps._key(v)))

    def _first(self) -> Step:
        if not self._ref:
            raise none_such()
        return self._ref[0]

    def getContainer(self):
        if len(self._ref) < 2:
            raise none_such()
        return ActionReference(self._ps, Ref(self._ref[1:]))

    def getDesiredClass(self):
        return self._ps._id(self._first().thing)

    def getEnumeratedType(self):
        return self._ps._id(self._first().value.kind)

    def getEnumeratedValue(self):
        return self._ps._id(said(self._first().value))

    def getForm(self):
        return Const("ReferenceFormType", {"class": "CLASSTYPE", "name": "NAME", "index": "INDEX", "id": "IDENTIFIER", "offset": "OFFSET", "property": "PROPERTY"}.get(self._first().form, "ENUMERATED"))

    def _value(self):
        return self._first().value

    def getIdentifier(self, _kind=None):
        return self._value()

    def getIndex(self, _kind=None):
        return self._value()

    def getName(self, _kind=None):
        return self._value()

    def getOffset(self, _kind=None):
        return self._value()

    def getProperty(self, _kind=None):
        return self._ps._id(str(self._value()))


ALL_KINDS = {"levels": "LEVELS", "curves": "CURVES", "color_balance": "COLORBALANCE", "brightness_contrast": "BRIGHTNESSCONTRAST", "hue_saturation": "HUESATURATION", "selective_color": "SELECTIVECOLOR", "channel_mixer": "CHANNELMIXER",
             "gradient_map": "GRADIENTMAP", "photo_filter": "PHOTOFILTER", "invert": "INVERSION", "threshold": "THRESHOLD", "posterize": "POSTERIZE", "exposure": "EXPOSURE", "vibrance": "VIBRANCE", "black_white": "BLACKANDWHITE"}


class _Layer(Thing):

    def __init__(self, ps, item):
        super().__init__(ps)
        self._item = item

    def _said(self):
        return self._item.name

    def _here(self):
        if not self._item.there:
            raise PsError("This layer isn’t there any more.", 1302)
        return self._item

    def _do(self, name: str, /, **d):
        item, s = self._here(), self._ps._studio
        before, doc, on = s.chosen(item.image), s.doc, s.on
        s.doc = item.image
        s.choose([item], item.image)
        if before == [item]:
            s.on = on
        try:
            return s.play(name, d)
        finally:
            still = [one for one in before if one.there]
            if still and before != [item]:
                s.choose(still, item.image)
            s.doc = doc

    @property
    def name(self):
        return self._here().name

    @name.setter
    def name(self, v):
        self._here().name = str(v)

    @property
    def visible(self):
        return self._here().visible

    @visible.setter
    def visible(self, v):
        self._here().visible = bool(v)

    @property
    def opacity(self):
        return round(self._here().opacity * 100, 4)

    @opacity.setter
    def opacity(self, v):
        if not 0 <= float(v) <= 100:
            raise PsError("The opacity has to be from 0 to 100.", 1242)
        self._here().opacity = float(v) / 100

    @property
    def fillOpacity(self):
        return round(getattr(self._here(), "fill", 1.0) * 100, 4)

    @fillOpacity.setter
    def fillOpacity(self, v):
        self._here().fill = min(1.0, max(0.0, float(v) / 100))

    @property
    def blendMode(self):
        word = mode_word(self._here().mode)
        return Const("BlendMode", _MODE_CONST.get(word, word.upper()))

    @blendMode.setter
    def blendMode(self, v):
        self._here().mode = mode_of(_mode(v))

    @property
    def id(self):
        return self._item.id

    @property
    def itemIndex(self):
        flat = self._ps._studio.numbered(self._here().image)
        return flat.index(self._item) + 1

    @property
    def parent(self):
        item = self._here()
        return self._ps._of(item.parent if item.parent is not None else item.image)

    @property
    def allLocked(self):
        return bool(self._here().lock_alpha and self._item.lock_position) if isinstance(self._item, Layer) else bool(getattr(self._here(), "lock_position", False))

    @allLocked.setter
    def allLocked(self, v):
        self._here().lock_alpha = self._item.lock_position = bool(v)

    def _bounds(self, box: tuple) -> list:
        image = self._item.image
        return [self._ps._unit(v, along, image) for v, along in zip(box, (image.width, image.height) * 2)]

    @property
    def bounds(self):
        return self._bounds(seen_box(self._here()))

    @property
    def boundsNoEffects(self):
        return self.bounds

    @property
    def linkedLayers(self):
        return [self._ps._of(one) for one in self._here().image.layers() if one.linked and one is not self._item] if self._here().linked else []

    def link(self, other):
        self._here().linked = other._here().linked = True

    def unlink(self):
        self._here().linked = False

    @property
    def xmpMetadata(self):
        return XMPMetadata(self._ps, self._item.notes)

    def remove(self):
        item = self._here()
        image, s = item.image, self._ps._studio
        chosen = s.chosen(image)
        image.remove(item)
        still = [one for one in chosen if one.there and one in image.layers()]
        s.choose(still or ([image.active] if image.active else []), image)

    def _place(self, relative, where, made=None):
        item, image = made or self._here(), self._here().image
        word, target = _word(where, "placebefore"), getattr(relative, "_item", None)
        if isinstance(relative, Document):
            other = relative._image
            if other is not image and made is None:
                made = item.copy(other)
                image.remove(item)
                other.insert(made, 0)
                return made
            image.move(item, len(image.root) if word == "placeatend" else 0, None) if made is None else other.insert(item, len(other.root) if word == "placeatend" else 0)
            return item
        if target is None:
            raise PsError("The script moves a layer without saying where to.", 1220)
        if made is not None and item not in image.layers():
            target.image.insert(item, 0)
        if target.image is not item.image:
            raise PsError("The two layers are in different pictures.", 1220)
        image = target.image
        if target is item or isinstance(item, Group) and target in list(item.walk()):
            raise PsError("A group can’t be moved into itself.", 1220)
        if isinstance(target, Group) and word in ("inside", "placeinside", "placeatbeginning", "placeatend"):
            image.move(item, len(target.children) if word == "placeatend" else 0, target)
            return item
        there = image.siblings(target)
        at = there.index(target)
        if item in there and there.index(item) < at:
            at -= 1
        image.move(item, {"placebefore": at, "placeafter": at + 1, "placeatbeginning": 0, "placeatend": len(there)}.get(word, at), target.parent)
        return item

    def move(self, relative, where=None):
        made = self._place(relative, where)
        if made is not self._item:
            self._ps._forget(self._item, made, self)
            self._item = made

    def duplicate(self, relative=None, where=None):
        item, s = self._here(), self._ps._studio
        other = relative._image if isinstance(relative, Document) else relative._item.image if isinstance(relative, _Layer) else item.image
        made = item.copy(other)
        made.name = item.name + " copy" if other is item.image else item.name
        made.notes.update({k: v for k, v in item.notes.items() if k != "open"})
        if relative is None:
            item.image.insert(made, item.image.siblings(item).index(item), item.parent)
        else:
            self._place(relative, where, made)
        s.choose([made], other)
        return self._ps._of(made)

    def merge(self):
        item, s = self._here(), self._ps._studio
        doc, s.doc = s.doc, item.image
        try:
            s.choose([item], item.image)
            s.play("mergeLayers")
            return self._ps._of(item.image.active)
        finally:
            s.doc = doc if doc in s.docs else s.doc

    def translate(self, dx=0, dy=0):
        image = self._here().image
        self._do("move", to={"_": "offset", "horizontal": _px(self._ps._px(dx, image.width)), "vertical": _px(self._ps._px(dy, image.height))})

    def _about(self, anchor) -> dict:
        word = _word(anchor, "middlecenter")
        return {"freeTransformCenterState": Enum("quadCenterState", {"topleft": "QCSCorner0", "topright": "QCSCorner1", "bottomright": "QCSCorner2", "bottomleft": "QCSCorner3", "topcenter": "QCSSide0", "middleright": "QCSSide1",
                                                                     "bottomcenter": "QCSSide2", "middleleft": "QCSSide3"}.get(word, "QCSAverage"))}

    def rotate(self, angle, anchor=None):
        self._do("transform", angle=Unit(float(angle), "angleUnit"), **self._about(anchor))

    def resize(self, horizontal=100, vertical=None, anchor=None):
        self._do("transform", width=_pc(float(horizontal if horizontal is not None else 100)), height=_pc(float(vertical if vertical is not None else 100)), **self._about(anchor))


class LayerSet(_Layer):
    @property
    def layers(self):
        return self._ps._list(Layers, self._here())

    @property
    def artLayers(self):
        return self._ps._list(ArtLayers, self._here())

    @property
    def layerSets(self):
        return self._ps._list(LayerSets, self._here())

    @property
    def enabledChannels(self):
        return []


class ArtLayer(_Layer):
    @property
    def kind(self):
        item = self._here()
        if item.text:
            return Const("LayerKind", "TEXT")
        if item.adjust is not None:
            return Const("LayerKind", ALL_KINDS.get(item.adjust.filter_id, "NORMAL"))
        if item.vector is not None and item.vector.content == "smart":
            return Const("LayerKind", "SMARTOBJECT" if item.still_vector() else "NORMAL")
        kind = word_of((item.notes.get("type") or {}).get("_", "")) if isinstance(item.notes.get("type"), dict) else ""
        return Const("LayerKind", {"solidColorLayer": "SOLIDFILL", "gradientLayer": "GRADIENTFILL", "patternLayer": "PATTERNFILL"}.get(kind, "SOLIDFILL" if item.vector is not None else "NORMAL"))

    @kind.setter
    def kind(self, v):
        if _word(v) != "text":
            raise Missing("The script makes another kind of layer out of one, which isn’t possible here.")
        item, s = self._here(), self._ps._studio
        item.text = {"text": "", "font": "Arial", "size": 12 * item.image.resolution[0] / 72, "color": (*s.g.ctx["foreground"][:3], 1.0), "align": "left", "base": [1, 0, 0, 0, 1, 0, 0, 0, 1]}
        raster.draw_text(item)

    @property
    def isBackgroundLayer(self):
        return self._here().image.notes.get("background") is self._item

    @isBackgroundLayer.setter
    def isBackgroundLayer(self, v):
        notes = self._here().image.notes
        if v:
            self._item.image.move(self._item, len(self._item.image.root), None)
            notes["background"] = self._item
            self._item.name, self._item.opacity, self._item.mode = "Background", 1.0, "normal"
        elif notes.get("background") is self._item:
            del notes["background"]
            self._item.name = "Layer 0"

    @property
    def grouped(self):
        return bool(self._here().clip)

    @grouped.setter
    def grouped(self, v):
        self._here().clip = bool(v)

    @property
    def transparentPixelsLocked(self):
        return bool(self._here().lock_alpha)

    @transparentPixelsLocked.setter
    def transparentPixelsLocked(self, v):
        self._here().lock_alpha = bool(v)

    @property
    def positionLocked(self):
        return bool(self._here().lock_position)

    @positionLocked.setter
    def positionLocked(self, v):
        self._here().lock_position = bool(v)

    @property
    def pixelsLocked(self):
        return bool(self._here().notes.get("locked"))

    @pixelsLocked.setter
    def pixelsLocked(self, v):
        self._here().notes["locked"] = bool(v)

    @property
    def textItem(self):
        item = self._here()
        if not item.text:
            raise PsError("This layer has no text.", 8800)
        return item.notes.setdefault("text item", TextItem(self._ps, item))

    def rasterize(self, target=None):
        self._do("rasterizeLayer")

    def clear(self):
        self._do("delete")

    def copy(self, merge=False):
        self._do("copyMerged" if merge else "copy")

    def cut(self):
        self._do("cut")

    def applyStyle(self, name):
        self._do("applyStyle", using=Ref([Step("style", "name", str(name))]))

    def adjustBrightnessContrast(self, brightness=0, contrast=0):
        self._do("brightnessContrast", brightness=float(brightness), center=float(contrast), useLegacy=False)

    def adjustColorBalance(self, shadows=None, midtones=None, highlights=None, preserveLuminosity=True):
        self._do("colorBalance", shadowLevels=shadows or [0, 0, 0], midtoneLevels=midtones or [0, 0, 0], highlightLevels=highlights or [0, 0, 0], preserveLuminosity=bool(preserveLuminosity))

    def adjustCurves(self, curve):
        self._do("curves", adjustment=[{"curve": [{"_": "paint", "horizontal": float(x), "vertical": float(y)} for x, y in curve]}])

    def adjustLevels(self, inputRangeStart=0, inputRangeEnd=255, inputRangeGamma=1, outputRangeStart=0, outputRangeEnd=255):
        self._do("levels", adjustment=[{"input": [inputRangeStart, inputRangeEnd], "gamma": float(inputRangeGamma), "output": [outputRangeStart, outputRangeEnd]}])

    def autoContrast(self):
        self._do("levels", autoContrast=True)

    def autoLevels(self):
        self._do("levels", auto=True)

    def desaturate(self):
        self._do("desaturate")

    def equalize(self):
        self._do("equalize")

    def invert(self):
        self._do("invert")

    def posterize(self, levels):
        self._do("posterize", levels=int(levels))

    def threshold(self, level):
        self._do("threshold", level=int(level))

    def mixChannels(self, outputChannels, monochrome=False):
        names = ("red", "green", "blue", "constant")
        rows = [dict(zip(names, map(float, one))) for one in outputChannels]
        self._do("channelMixer", monochromatic=bool(monochrome), **(dict(gray=rows[0]) if monochrome else dict(zip(("red", "green", "blue"), rows))))

    def photoFilter(self, fillColor=None, density=25, preserveLuminosity=True):
        self._do("photoFilter", density=float(density if density is not None else 25), preserveLuminosity=preserveLuminosity is not False, **({"color": color_of(fillColor._rgb())} if isinstance(fillColor, SolidColor) else {}))

    def selectiveColor(self, selectionMethod, *ranges):
        names = ("reds", "yellows", "greens", "cyans", "blues", "magentas", "whites", "neutrals", "blacks")
        self._do("selectiveColor", method=Enum("correctionMethod", "absolute" if _word(selectionMethod) == "absolute" else "relative"),
                 colorCorrection=[{"colors": Enum("colors", name), **dict(zip(("cyan", "magenta", "yellow", "black"), map(float, one)))} for name, one in zip(names, ranges) if one])

    def shadowHighlight(self, shadowAmount=50, shadowWidth=50, shadowRadius=30, highlightAmount=0, highlightWidth=50, highlightRadius=30, *_rest):
        self._do("adaptCorrect", shadowMode={"amount": shadowAmount, "radius": shadowRadius}, highlightMode={"amount": highlightAmount, "radius": highlightRadius})

    def _len(self, v, along: str = "width"):
        return _px(self._ps._px(v, getattr(self._item.image, along), plain="px"))

    def applyAddNoise(self, amount, distribution=None, monochromatic=False):
        self._do("addNoise", noise=_pc(float(amount)), distribution=Enum("distribution", "gaussianDistribution" if _word(distribution).startswith("gauss") else "uniformDistribution"), monochromatic=bool(monochromatic))

    def applyGaussianBlur(self, radius):
        self._do("gaussianBlur", radius=self._len(radius))

    def applyMotionBlur(self, angle, radius):
        self._do("motionBlur", angle=float(angle), distance=self._len(radius))

    def applyRadialBlur(self, amount, blurMethod=None, blurQuality=None, blurCenter=None):
        image, d = self._here().image, {}
        if blurCenter:
            d["center"] = {"horizontal": self._ps._px(blurCenter[0], image.width) / image.width, "vertical": self._ps._px(blurCenter[1], image.height) / image.height}
        self._do("radialBlur", amount=float(amount), blurMethod=Enum("blurMethod", "zoom" if _word(blurMethod) == "zoom" else "spin"), **d)

    def applySmartBlur(self, radius, threshold=25, blurQuality=None, mode=None):
        self._do("smartBlur", radius=float(radius), threshold=float(threshold), mode=Enum("mode", {"edgeonly": "edgeOnly", "overlayedge": "overlayEdge"}.get(_word(mode), "normal")))

    def applyLensBlur(self, source=None, focalDistance=0, invertDepthMap=False, shape=None, radius=15, bladeCurvature=0, rotation=0, brightness=0, threshold=0, amount=0, *_rest):
        self._do("lensBlur", blurRadius=float(radius if radius is not None else 15), specularBrightness=float(brightness or 0))

    def applyUnSharpMask(self, amount, radius, threshold=0):
        self._do("unsharpMask", amount=float(amount), radius=self._len(radius), threshold=float(threshold or 0))

    def applyHighPass(self, radius):
        self._do("highPass", radius=self._len(radius))

    def applyMedianNoise(self, radius):
        self._do("median", radius=self._len(radius))

    def applyMaximum(self, radius):
        self._do("maximum", radius=self._len(radius))

    def applyMinimum(self, radius):
        self._do("minimum", radius=self._len(radius))

    def applyDustAndScratches(self, radius, threshold=0):
        self._do("dustAndScratches", radius=self._len(radius), threshold=float(threshold or 0))

    def applyCustomFilter(self, characteristics, scale=1, offset=0):
        self._do("custom", matrix=list(characteristics), scale=float(scale or 1), offset=float(offset or 0))

    def applyDeInterlace(self, eliminateFields=None, _createFields=None):
        self._do("deInterlace", interlaceEliminate=Enum("x", "eliminateOddFields" if "odd" in _word(eliminateFields) else "eliminateEvenFields"))

    def applyDiffuseGlow(self, graininess=6, glowAmount=10, clearAmount=15):
        self._do("diffuseGlow", graininess=float(graininess), glowAmount=float(glowAmount), clearAmount=float(clearAmount))

    def _edges(self, v):
        return Enum("fillMode", {"wraparound": "wrap", "setttobackground": "background", "settobackground": "background"}.get(_word(v), "repeat"))

    def applyDisplace(self, horizontalScale, verticalScale, displacementType=None, undefinedAreas=None, displacementMapFile=None):
        self._do("displace", horizontalScale=float(horizontalScale), verticalScale=float(verticalScale), displacementMap=Enum("x", "tile" if _word(displacementType) == "tile" else "stretchToFit"), undefinedArea=self._edges(undefinedAreas),
                 displaceFile=self._ps._path(displacementMapFile))

    def applyGlassEffect(self, distortion=5, smoothness=3, scaling=100, *_rest):
        self._do("glass", distortion=float(distortion), smoothness=float(smoothness), scaling=float(scaling))

    def applyLensFlare(self, brightness=100, flareCenter=None, _lensType=None):
        image = self._here().image
        x, y = flareCenter or (image.width / 2, image.height / 2)
        self._do("lensFlare", brightness=float(brightness), flareCenter={"horizontal": self._ps._px(x, image.width) / image.width, "vertical": self._ps._px(y, image.height) / image.height})

    def applyNTSC(self):
        self._do("NTSCColors")

    def applyOceanRipple(self, size=9, magnitude=9):
        self._do("oceanRipple", rippleSize=float(size), rippleMagnitude=float(magnitude))

    def applyOffset(self, horizontal=0, vertical=0, undefinedAreas=None):
        self._do("offset", horizontal=self._len(horizontal), vertical=self._len(vertical, "height"), fill=self._edges(undefinedAreas))

    def applyPinch(self, amount):
        self._do("pinch", amount=float(amount))

    def applyPolarCoordinates(self, conversion=None):
        self._do("polar", convert=Enum("conversion", "polarToRectangular" if _word(conversion).startswith("polar") else "rectangularToPolar"))

    def applyRipple(self, amount, size=None):
        self._do("ripple", amount=float(amount), rippleSize=Enum("rippleSize", _word(size, "medium")))

    def applyShear(self, curve, undefinedAreas=None):
        self._do("shear", shearPoints=[{"horizontal": float(x), "vertical": float(y)} for x, y in curve], undefinedArea=self._edges(undefinedAreas))

    def applySpherize(self, amount, mode=None):
        self._do("spherize", amount=float(amount), spherizeMode=Enum("x", {"horizontal": "horizontalOnly", "vertical": "verticalOnly"}.get(_word(mode), "normal")))

    def applyTextureFill(self, _file=None):
        self._do("textureFill")

    def applyTwirl(self, angle):
        self._do("twirl", angle=float(angle))

    def applyWave(self, generatorNumber=5, minimumWavelength=10, maximumWavelength=120, minimumAmplitude=5, maximumAmplitude=35, horizontalScale=100, verticalScale=100, waveType=None, undefinedAreas=None, randomSeed=1):
        self._do("wave", numberOfGenerators=int(generatorNumber), wavelengthMin=float(minimumWavelength), wavelengthMax=float(maximumWavelength), amplitudeMin=float(minimumAmplitude), amplitudeMax=float(maximumAmplitude),
                 scaleHorizontal=float(horizontalScale), scaleVertical=float(verticalScale), waveType=Enum("x", {"triangular": "triangle", "square": "square"}.get(_word(waveType), "sine")), undefinedArea=self._edges(undefinedAreas),
                 randomSeed=int(randomSeed or 1))

    def applyZigZag(self, amount, ridges=5, style=None):
        self._do("zigZag", amount=float(amount), numberOfRipples=float(ridges), zigZagType=Enum("x", {"aroundcenter": "aroundCenter", "outfromcenter": "outFromCenter"}.get(_word(style), "pondRipples")))


for _name, _event in (("applyAverage", "average"), ("applyBlur", "blurEvent"), ("applyBlurMore", "blurMore"), ("applyClouds", "clouds"), ("applyDespeckle", "despeckle"), ("applyDifferenceClouds", "differenceClouds"), ("applySharpen", "sharpenEvent"),
                      ("applySharpenEdges", "sharpenEdges"), ("applySharpenMore", "sharpenMore")):
    setattr(ArtLayer, _name, (lambda event: lambda self: self._do(event) and None)(_event))


class TextItem(Thing):

    def __init__(self, ps, item):
        super().__init__(ps)
        self._item = item

    def _said(self):
        return self._item.text["text"]

    def _set(self, **new) -> None:
        text = self._item.text
        if text is None:
            raise PsError("This layer is a picture now.", 8800)
        text.update(new)
        if "size" in new and not text.get("own leading"):
            text["leading"] = text["size"] * 1.2
        raster.draw_text(self._item)

    def _own(self, name: str, default=None):
        return self._item.text.get(name, default)

    @property
    def contents(self):
        return self._own("text", "").replace("\n", "\r")

    @contents.setter
    def contents(self, v):
        text = str(v).replace("\r\n", "\n").replace("\r", "\n").replace("\x03", "\n")
        if self._item.name == self._own("text", "").replace("\n", " ").strip()[:40] or re.fullmatch(r"Layer \d+", self._item.name):
            self._item.name = text.replace("\n", " ").strip()[:40] or self._item.name
        self._set(text=text)

    def _type(self, v, default_px: float = 0.0) -> float:
        res = self._item.image.resolution[0]
        unit = getattr(v, "unit", None) or self._ps.preferences._type_unit()
        return float(v) * (1 if unit == "px" else res * _INCH.get(unit, 1 / 72))

    def _typed(self, px: float) -> Length:
        unit = self._ps.preferences._type_unit()
        return Length(round(px if unit == "px" else px / self._item.image.resolution[0] / _INCH[unit], 4), unit)

    @property
    def size(self):
        return self._typed(self._own("size", 12))

    @size.setter
    def size(self, v):
        self._set(size=max(0.5, self._type(v)))

    @property
    def font(self):
        return self._own("font", "")

    @font.setter
    def font(self, v):
        self._set(font=str(getattr(v, "postScriptName", v)))

    @property
    def color(self):
        found = SolidColor(self._ps, self._own("color", (0, 0, 0)))
        found._take = lambda color, model, take=found._take: (take(color, model), self._set(color=(*found._color, 1.0)))[0]
        return found

    @color.setter
    def color(self, v):
        if isinstance(v, SolidColor):
            self._set(color=(*v._rgb(), 1.0))

    @property
    def position(self):
        item = self._item
        base = self._own("base") or [1, 0, 0, 0, 1, 0, item.x, item.y, 1]
        return [self._ps._unit(base[6], item.image.width, item.image), self._ps._unit(base[7], item.image.height, item.image)]

    @position.setter
    def position(self, v):
        image = self._item.image
        x, y = self._ps._px(v[0], image.width), self._ps._px(v[1], image.height)
        base = list(self._own("base") or [1, 0, 0, 0, 1, 0, 0, 0, 1])
        base[6:8] = [x, y]
        self._item.x = self._item.y = 0
        self._set(base=base, shift=(0, 0))

    @property
    def justification(self):
        return Const("Justification", self._own("align", "left").upper())

    @justification.setter
    def justification(self, v):
        word = _word(v)
        self._set(align="center" if "center" in word else "right" if word.startswith("right") else "left")

    @property
    def kind(self):
        return Const("TextType", "PARAGRAPHTEXT" if self._own("box") else "POINTTEXT")

    @kind.setter
    def kind(self, v):
        self._set(box=(self._own("box") or (self._item.image.width / 2, self._item.image.height / 2)) if _word(v) == "paragraphtext" else None)

    def _side(self, at: int):
        box = self._own("box")
        size = self._item.image.width if not at else self._item.image.height
        return self._ps._unit(box[at] if box else (self._item.width, self._item.height)[at], size, self._item.image)

    def _put_side(self, at: int, v):
        box = list(self._own("box") or (self._item.image.width / 2, self._item.image.height / 2))
        box[at] = max(1.0, self._ps._px(v, (self._item.image.width, self._item.image.height)[at]))
        self._set(box=tuple(box))
    width = property(lambda self: self._side(0), lambda self, v: self._put_side(0, v))
    height = property(lambda self: self._side(1), lambda self, v: self._put_side(1, v))

    def _flag(name: str):
        return property(lambda self: bool(self._own(name)), lambda self, v: self._set(**{name: bool(v)}))
    fauxBold, fauxItalic = _flag("bold"), _flag("italic")

    def _line(name: str, kind: str, on: str, off: str):
        return property(lambda self: Const(kind, on if self._own(name) else off), lambda self, v: self._set(**{name: not str(v).endswith("OFF")}))
    underline, strikeThru = _line("underline", "UnderlineType", "UNDERLINELEFT", "UNDERLINEOFF"), _line("strikeout", "StrikeThruType", "STRIKEBOX", "STRIKEOFF")

    @property
    def tracking(self):
        return round(self._own("spacing", 0) / max(0.1, self._own("size", 12)) * 1000)

    @tracking.setter
    def tracking(self, v):
        self._set(spacing=float(v) / 1000 * self._own("size", 12))

    @property
    def leading(self):
        return self._typed(self._own("leading", self._own("size", 12) * 1.2))

    @leading.setter
    def leading(self, v):
        self._item.text["own leading"] = True
        self._set(leading=self._type(v))

    @property
    def useAutoLeading(self):
        return not self._own("own leading")

    @useAutoLeading.setter
    def useAutoLeading(self, v):
        self._item.text["own leading"] = not v
        if v:
            self._set(leading=self._own("size", 12) * 1.2)

    @property
    def firstLineIndent(self):
        return self._typed(self._own("indent", 0))

    @firstLineIndent.setter
    def firstLineIndent(self, v):
        self._set(indent=self._type(v))

    @property
    def capitalization(self):
        return Const("TextCase", "NORMAL")

    @capitalization.setter
    def capitalization(self, v):
        if _word(v) == "allcaps":
            self._set(text=self._own("text", "").upper())

    @property
    def antiAliasMethod(self):
        return Const("AntiAlias", "STRONG" if self._own("smooth", True) else "NONE")

    @antiAliasMethod.setter
    def antiAliasMethod(self, v):
        self._set(smooth=_word(v) != "none")

    @property
    def direction(self):
        return Const("Direction", "HORIZONTAL")

    @property
    def parent(self):
        return self._ps._of(self._item)

    def createPath(self):
        image = self._item.image
        path, width, _height, ascent = raster.text_outline(self._item.text)
        made = image.insert(Path(image, "Work Path"))
        made.take(raster.text_place(self._item.text, width, ascent).map(path))
        self._ps._studio.path = made

    def convertToShape(self):
        self._ps._of(self._item).rasterize()


class _Items(Collection):
    def __init__(self, ps, owner):
        super().__init__(ps)
        self._owner = owner

    _kinds: tuple = (Layer, Group)

    def _items(self):
        there = self._owner.root if isinstance(self._owner, Image) else self._owner.children
        return [self._ps._of(one) for one in there if isinstance(one, self._kinds)]

    @property
    def parent(self):
        return self._ps._of(self._owner)

    def _new(self, make: str, **u):
        image = self._owner if isinstance(self._owner, Image) else self._owner.image
        s = self._ps._studio
        doc, s.doc = s.doc, image
        try:
            over = image.active
            s.play("make", {"target": Ref([Step(make, "class")]), "using": u})
            made = image.active
            group = None if isinstance(self._owner, Image) else self._owner
            if made.parent is not group:
                image.move(made, 0, group)
            elif isinstance(over, Group) and over is group:
                image.move(made, 0, group)
        finally:
            s.doc = doc
        return self._ps._of(made)


class ArtLayers(_Items):
    _kinds = (Layer,)

    def add(self):
        return self._new("layer")


class LayerSets(_Items):
    _kinds = (Group,)

    def add(self):
        return self._new("layerSection")


class Layers(_Items):
    pass


class Channel(Thing):

    def __init__(self, ps, image: Image, part):
        super().__init__(ps)
        self._image, self._part = image, part

    @property
    def name(self):
        return self._part.name if isinstance(self._part, RasterChannel) else self._part.capitalize()

    @name.setter
    def name(self, v):
        self._own().name = str(v)

    def _own(self) -> RasterChannel:
        if not isinstance(self._part, RasterChannel):
            raise PsError("This can’t be done to one of the colour channels.", 8800)
        return self._part

    @property
    def kind(self):
        return Const("ChannelType", "MASKEDAREA" if isinstance(self._part, RasterChannel) else "COMPONENT")

    @kind.setter
    def kind(self, _v):
        self._own()

    @property
    def visible(self):
        return bool(self._part.visible) if isinstance(self._part, RasterChannel) else True

    @visible.setter
    def visible(self, v):
        if isinstance(self._part, RasterChannel):
            self._part.visible = bool(v)

    @property
    def opacity(self):
        return self._own().opacity * 100

    @opacity.setter
    def opacity(self, v):
        self._own().opacity = float(v) / 100

    @property
    def color(self):
        return SolidColor(self._ps, self._own().color)

    @color.setter
    def color(self, v):
        self._own().color = tuple(v._rgb())

    @property
    def histogram(self):
        from core.skin_maker.scripts.ps_commands import channel_plane
        return [int(n) for n in np.bincount((channel_plane(self._ps._studio, self._part, self._image) * 255 + 0.5).astype(np.int64).ravel(), minlength=256)]

    @property
    def parent(self):
        return self._ps._of(self._image)

    def duplicate(self, _target=None):
        from core.skin_maker.scripts.ps_commands import channel_plane
        made = self._image.insert(RasterChannel(self._image, f"{self.name} copy", whole(channel_plane(self._ps._studio, self._part, self._image), self._image.kind)))
        return self._ps._channel(self._image, made)

    def remove(self):
        self._image.remove(self._own())

    def merge(self):
        self.remove()


class Channels(Collection):
    def __init__(self, ps, image):
        super().__init__(ps)
        self._image = image

    def _items(self):
        return [self._ps._channel(self._image, one) for one in ("red", "green", "blue", *self._image.channels)]

    def _named(self, name):
        return next((one for one in self._items() if one.name.casefold() == str(name).casefold()), None)

    def add(self):
        made = self._image.insert(RasterChannel(self._image, f"Alpha {len(self._image.channels) + 1}", np.zeros((self._image.height, self._image.width), self._image.kind)))
        self._ps._studio.on = made
        return self._ps._channel(self._image, made)

    def removeAll(self):
        for one in list(self._image.channels):
            self._image.remove(one)

    @property
    def parent(self):
        return self._ps._of(self._image)


class PathItem(Thing):
    def __init__(self, ps, item):
        super().__init__(ps)
        self._item = item

    @property
    def name(self):
        return self._item.name

    @name.setter
    def name(self, v):
        self._item.name = str(v)

    @property
    def kind(self):
        return Const("PathKind", "WORKPATH" if self._item.name == "Work Path" else "NORMALPATH")

    @kind.setter
    def kind(self, _v):
        pass

    @property
    def parent(self):
        return self._ps._of(self._item.image)

    @property
    def subPathItems(self):
        return [SubPathItem(self._ps, points, closed) for points, closed in self._item.strokes.values()]

    def _do(self, name: str, /, **d):
        s = self._ps._studio
        doc, kept, s.doc, s.path = s.doc, s.path, self._item.image, self._item
        try:
            s.play(name, d)
        finally:
            s.doc, s.path = doc, kept if kept is not None and kept.there else self._item if self._item.there else None

    def select(self):
        self._ps._studio.path = self._item

    def deselect(self):
        self._ps._studio.path = None

    def remove(self):
        self._item.image.remove(self._item)

    def duplicate(self, name=None):
        image = self._item.image
        return self._ps._of(image.insert(Path(image, str(name or f"{self.name} copy"), list(self._item.strokes.values()))))

    def makeSelection(self, feather=0, antiAlias=True, operation=None):
        how = {"extend": "addTo", "diminish": "subtractFrom", "intersect": "intersectWith"}.get(_word(operation), "set")
        self._do(how, target=Ref([Step("channel", "property", "selection")]), to=Ref([Step("path", "ordinal", Enum("ordinal", "targetEnum"))]), antiAlias=antiAlias is not False, **({"feather": _px(float(feather))} if feather else {}))

    def fillPath(self, fillColor=None, mode=None, opacity=100, preserveTransparency=False, feather=0, _whole=None, antiAlias=True):
        self._do("fill", target=Ref([Step("path", "ordinal", Enum("ordinal", "targetEnum"))]), using=Enum("fillContents", "color"), color=color_of(fillColor._rgb() if isinstance(fillColor, SolidColor) else self._ps._studio.g.ctx["foreground"]),
                 mode=_mode(mode), opacity=_pc(float(opacity if opacity is not None else 100)), preserveTransparency=bool(preserveTransparency))

    def strokePath(self, tool=None, _simulatePressure=False):
        self._do("stroke", target=Ref([Step("path", "ordinal", Enum("ordinal", "targetEnum"))]), using=Kind({"pencil": "pencilTool", "eraser": "eraserTool", "smudge": "smudgeTool", "blur": "blurTool"}.get(_word(tool), "paintbrushTool")))

    def makeClippingPath(self, _flatness=None):
        pass


class SubPathItem(Thing):
    def __init__(self, ps, points, closed):
        super().__init__(ps)
        self._points, self._closed = points, closed

    @property
    def closed(self):
        return bool(self._closed)

    @property
    def operation(self):
        return Const("ShapeOperation", "SHAPEXOR")

    @property
    def pathPoints(self):
        return [PathPoint(self._ps, one) for one in self._points]


class PathPoint(Thing):
    def __init__(self, ps, point):
        super().__init__(ps)
        self._point = point
    leftDirection, anchor, rightDirection = (property(lambda self, i=i: [float(v) for v in self._point[i:i + 2]]) for i in (0, 2, 4))

    @property
    def kind(self):
        return Const("PointKind", "CORNERPOINT" if tuple(self._point[:2]) == tuple(self._point[2:4]) == tuple(self._point[4:]) else "SMOOTHPOINT")


class PathItems(Collection):
    def __init__(self, ps, image):
        super().__init__(ps)
        self._image = image

    def _items(self):
        return [self._ps._of(one) for one in self._image.paths]

    @property
    def parent(self):
        return self._ps._of(self._image)

    def add(self, name, entirePath):
        from PySide6.QtGui import QPainterPath
        from core.skin_maker.scripts.ps_commands import _joined
        every, image, per = QPainterPath(), self._image, self._image.resolution[0] / 72
        for sub in entirePath if isinstance(entirePath, list) else [entirePath]:
            points = [tuple(tuple(float(v) * per for v in point.get(k) or point["anchor"]) for k in ("rightDirection", "anchor", "leftDirection")) for point in sub.get("entireSubPath", ())]
            if not points:
                continue
            one = QPainterPath()
            one.moveTo(*points[0][1])
            for a, b in zip(points, points[1:] + (points[:1] if sub.get("closed") else [])):
                one.lineTo(*b[1]) if a[2] == a[1] and b[0] == b[1] else one.cubicTo(*a[2], *b[0], *b[1])
            if sub.get("closed"):
                one.closeSubpath()
            how = str(sub.get("operation") or "SHAPEXOR").upper()
            every = every.subtracted(one) if how == "SHAPESUBTRACT" else every.intersected(one) if how == "SHAPEINTERSECT" else every.united(one) if how == "SHAPEADD" and not every.isEmpty() else _joined(every, one)
        made = image.insert(Path(image, str(name)))
        made.take(every)
        self._ps._studio.path = made
        return self._ps._of(made)


class Selection(Thing):
    def __init__(self, ps, image):
        super().__init__(ps)
        self._image = image

    _SEL = Ref([Step("channel", "property", "selection")])

    def _do(self, name: str, /, **d):
        s = self._ps._studio
        doc, s.doc = s.doc, self._image
        try:
            return s.play(name, d)
        finally:
            s.doc = doc

    def _need(self):
        if self._image.selection is None:
            raise PsError("Nothing is selected.", 1302)

    @property
    def parent(self):
        return self._ps._of(self._image)

    @property
    def bounds(self):
        self._need()
        _there, left, top, right, bottom = self._image.bounds()
        return [self._ps._unit(v, along, self._image) for v, along in zip((left, top, right, bottom), (self._image.width, self._image.height) * 2)]

    @property
    def solid(self):
        self._need()
        _there, left, top, right, bottom = self._image.bounds()
        return bool((self._image.selection[top:bottom, left:right] > 0.99).all())

    def select(self, region, type=None, feather=0, antiAlias=True):
        points = [{"_": "paint", "horizontal": _px(self._ps._px(x, self._image.width)), "vertical": _px(self._ps._px(y, self._image.height))} for x, y in region]
        self._do({"extend": "addTo", "diminish": "subtractFrom", "intersect": "intersectWith"}.get(_word(type), "set"), target=self._SEL, to={"_": "polygon", "points": points}, antiAlias=antiAlias is not False,
                 **({"feather": _px(self._ps._px(feather))} if feather else {}))

    def selectAll(self):
        self._do("set", target=self._SEL, to=Enum("ordinal", "allEnum"))

    def deselect(self):
        self._do("set", target=self._SEL, to=Enum("ordinal", "none"))

    def invert(self):
        self._need()
        self._do("inverse")

    def clear(self):
        self._need()
        self._do("delete")

    def cut(self):
        self._do("cut")

    def copy(self, merge=False):
        self._do("copyMerged" if merge else "copy")

    def expand(self, by):
        self._do("expand", by=_px(self._ps._px(by)))

    def contract(self, by):
        self._do("contract", by=_px(self._ps._px(by)))

    def feather(self, by):
        self._do("feather", radius=_px(self._ps._px(by)))

    def smooth(self, radius):
        self._do("smoothness", radius=_px(float(radius)))

    def selectBorder(self, width):
        self._do("border", width=_px(self._ps._px(width)))

    def grow(self, tolerance=32, antiAlias=True):
        self._do("grow", tolerance=int(tolerance), antiAlias=bool(antiAlias))

    def similar(self, tolerance=32, antiAlias=True):
        self._do("similar", tolerance=int(tolerance), antiAlias=bool(antiAlias))

    def fill(self, fillType, mode=None, opacity=100, preserveTransparency=False):
        if isinstance(fillType, HistoryState):
            return self._do("fill", using=Enum("fillContents", "history"), state=fillType._state, mode=_mode(mode), opacity=_pc(float(opacity if opacity is not None else 100)), preserveTransparency=bool(preserveTransparency))
        color = fillType._rgb() if isinstance(fillType, SolidColor) else fillType._whole._rgb() if isinstance(fillType, _Part) else self._ps._studio.g.ctx["foreground"]
        self._do("fill", using=Enum("fillContents", "color"), color=color_of(color), mode=_mode(mode), opacity=_pc(float(opacity if opacity is not None else 100)), preserveTransparency=bool(preserveTransparency))

    def stroke(self, strokeColor, width=1, location=None, mode=None, opacity=100, preserveTransparency=False):
        color = strokeColor._rgb() if isinstance(strokeColor, SolidColor) else self._ps._studio.g.ctx["foreground"]
        self._do("stroke", width=_px(self._ps._px(width, plain="px")), location=Enum("strokeLocation", _word(location, "center") or "center"), color=color_of(color), mode=_mode(mode), opacity=_pc(float(opacity if opacity is not None else 100)),
                 preserveTransparency=bool(preserveTransparency))

    def _from(self, channel):
        from core.skin_maker.scripts.ps_commands import channel_plane
        return channel_plane(self._ps._studio, channel._part, self._image)

    def load(self, from_, combination=None, inverting=False):
        plane = self._from(from_)
        self._image.select(1 - plane if inverting else plane, {"extend": "add", "diminish": "subtract", "intersect": "intersect"}.get(_word(combination), "replace"))

    def combine(self, channel, op=None):
        self.load(channel, op)

    def store(self, into, combination=None):
        self._need()
        own, new = into._own(), self._image.selection
        old = floats(own.px)
        new = {"extend": np.maximum, "diminish": lambda a, b: a * (1 - b), "intersect": np.minimum}.get(_word(combination), lambda _a, b: b)(old, new)
        own.px = whole(new.astype(np.float32), own.px.dtype)
        own.touched()

    def makeWorkPath(self, tolerance=2):
        self._do("make", target=Ref([Step("path", "class")]), **{"from": self._SEL})

    def _about(self, anchor):
        return _Layer._about(self, anchor)

    def translate(self, dx=0, dy=0):
        self._do("move", to={"_": "offset", "horizontal": _px(self._ps._px(dx, self._image.width)), "vertical": _px(self._ps._px(dy, self._image.height))})

    def translateBoundary(self, dx=0, dy=0):
        self._do("move", target=self._SEL, to={"_": "offset", "horizontal": _px(self._ps._px(dx, self._image.width)), "vertical": _px(self._ps._px(dy, self._image.height))})

    def rotate(self, angle, anchor=None):
        self._do("transform", angle=float(angle), **self._about(anchor))

    def resize(self, horizontal=100, vertical=100, anchor=None):
        self._do("transform", width=_pc(float(horizontal)), height=_pc(float(vertical if vertical is not None else 100)), **self._about(anchor))

    def rotateBoundary(self, angle, anchor=None):
        self._do("transform", target=self._SEL, angle=float(angle), **self._about(anchor))

    def resizeBoundary(self, horizontal=100, vertical=100, anchor=None):
        self._do("transform", target=self._SEL, width=_pc(float(horizontal)), height=_pc(float(vertical if vertical is not None else 100)), **self._about(anchor))


class HistoryState(Thing):

    def __init__(self, ps, image, state):
        super().__init__(ps)
        self._image, self._state = image, state

    @property
    def name(self):
        return self._state.name

    @property
    def snapshot(self):
        return self._state.snapshot

    @property
    def parent(self):
        return self._ps._of(self._image)


class HistoryStates(Collection):
    def __init__(self, ps, image):
        super().__init__(ps)
        self._image = image

    def _items(self):
        return [self._ps._state(self._image, one) for one in self._ps._studio.history(self._image).every()]


class XMPMetadata(Thing):
    def __init__(self, ps, notes):
        super().__init__(ps)
        self._notes = notes

    @property
    def rawData(self):
        return self._notes.get("xmp", '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"></rdf:RDF></x:xmpmeta>')

    @rawData.setter
    def rawData(self, v):
        self._notes["xmp"] = str(v)


class DocumentInfo(Thing):

    @property
    def exif(self):
        return []


class Guide(Thing):
    def __init__(self, ps, image, number):
        super().__init__(ps)
        self._image, self._number = image, number

    def _now(self) -> tuple:
        return self._image.guides[self._number]

    @property
    def direction(self):
        return Const("Direction", "VERTICAL" if self._now()[0] in ("v", 1, True, "vertical") else "HORIZONTAL")

    @property
    def coordinate(self):
        return self._ps._unit(self._now()[1], 0, self._image)

    def remove(self):
        self._image.guides.pop(self._number, None)


class Guides(Collection):
    def __init__(self, ps, image):
        super().__init__(ps)
        self._image = image

    def _items(self):
        return [Guide(self._ps, self._image, number) for number in self._image.guides]

    def add(self, direction, coordinate):
        down = _word(direction) == "vertical"
        s = self._ps._studio
        doc, s.doc = s.doc, self._image
        try:
            s.play("make", {"new": {"_": "guide", "position": _px(self._ps._px(coordinate, self._image.width if down else self._image.height)), "orientation": Enum("orientation", "vertical" if down else "horizontal")}})
        finally:
            s.doc = doc
        return self._items()[-1]


class ColorSampler(Thing):

    def __init__(self, ps, image, spot):
        super().__init__(ps)
        self._image, self._spot = image, spot

    @property
    def color(self):
        x, y = (min(size - 1, max(0, math.floor(v))) for v, size in zip(self._spot, (self._image.width, self._image.height)))
        px = floats(self._image.composed()[y:y + 1, x:x + 1])[0, 0]
        if px[3] <= 0:
            raise PsError("There is nothing at this place.", 8800)
        return SolidColor(self._ps, tuple(float(v) for v in px[:3]))

    @property
    def position(self):
        return [self._ps._unit(v, along, self._image) for v, along in zip(self._spot, (self._image.width, self._image.height))]

    def move(self, position):
        self._spot = tuple(self._ps._px(v, along) for v, along in zip(position, (self._image.width, self._image.height)))

    def remove(self):
        self._image.notes["samplers"].remove(self)


class ColorSamplers(Collection):
    def __init__(self, ps, image):
        super().__init__(ps)
        self._image = image

    def _items(self):
        return self._image.notes.setdefault("samplers", [])

    def add(self, position):
        made = ColorSampler(self._ps, self._image, (0, 0))
        made.move(position)
        self._items().append(made)
        return made


class LayerComp(Thing):

    def __init__(self, ps, image, name, comment=""):
        super().__init__(ps)
        self._image, self.name, self.comment = image, name, comment
        self.recapture()

    def recapture(self):
        self._seen = {one: (one.visible, one.opacity, one.mode) for one in self._image.layers()}

    def apply(self):
        for one, (visible, opacity, mode) in self._seen.items():
            if one.there:
                one.visible, one.opacity, one.mode = visible, opacity, mode

    def remove(self):
        self._image.notes["comps"].remove(self)


class LayerComps(Collection):
    def __init__(self, ps, image):
        super().__init__(ps)
        self._image = image

    def _items(self):
        return self._image.notes.setdefault("comps", [])

    def add(self, name, comment="", *_rest):
        made = LayerComp(self._ps, self._image, str(name), str(comment or ""))
        self._items().append(made)
        return made


class Document(Thing):
    def __init__(self, ps, image):
        super().__init__(ps)
        self._image = image
        self._selection, self._info = Selection(ps, image), DocumentInfo(ps)
        self.pixelAspectRatio = 1

    def _said(self):
        return self.name

    def _do(self, name: str, /, **d):
        s = self._ps._studio
        doc, s.doc = s.doc, self._image
        try:
            return s.play(name, d)
        finally:
            s.doc = doc if doc in s.docs else s.doc

    @property
    def name(self):
        return self._ps._studio.title(self._image)

    @property
    def id(self):
        return self._image.id

    @property
    def parent(self):
        return self._ps

    @property
    def fullName(self):
        file = self._image.notes.get("file")
        if not file:
            raise PsError("The document has not yet been saved.", 8103)
        return self._ps.File(file)

    @property
    def path(self):
        return self.fullName.parent

    @property
    def saved(self):
        return bool(self._image.notes.get("file"))

    @saved.setter
    def saved(self, _v):
        pass

    @property
    def width(self):
        return self._ps._unit(self._image.width, self._image.width, self._image)

    @property
    def height(self):
        return self._ps._unit(self._image.height, self._image.height, self._image)

    @property
    def resolution(self):
        return self._image.resolution[0]

    @property
    def mode(self):
        return Const("DocumentMode", "GRAYSCALE" if self._image.mode == "gray" else "RGB")

    @property
    def bitsPerChannel(self):
        return Const("BitsPerChannelType", "SIXTEEN" if self._image.bits > 8 else "EIGHT")

    @bitsPerChannel.setter
    def bitsPerChannel(self, v):
        if (self._image.bits > 8) != (_word(v) in ("sixteen", "thirtytwo", "16", "32")):
            self._do("convertMode", depth=16 if self._image.bits <= 8 else 8)

    @property
    def layers(self):
        return self._ps._list(Layers, self._image)

    @property
    def artLayers(self):
        return self._ps._list(ArtLayers, self._image)

    @property
    def layerSets(self):
        return self._ps._list(LayerSets, self._image)

    @property
    def backgroundLayer(self):
        found = self._image.notes.get("background")
        if found is None or not found.there:
            raise none_such("Background")
        return self._ps._of(found)

    @property
    def activeLayer(self):
        found = self._image.active
        if found is None:
            raise none_such()
        return self._ps._of(found)

    @activeLayer.setter
    def activeLayer(self, v):
        item = v._here()
        if item.image is not self._image:
            raise PsError("This layer is in another picture.", 1220)
        on = self._ps._studio.on
        self._ps._studio.choose([item], self._image)
        if on == "mask" and item.mask is not None:
            self._ps._studio.on = on

    @property
    def selection(self):
        return self._selection

    @property
    def channels(self):
        return self._ps._list(Channels, self._image)

    @property
    def componentChannels(self):
        return [self._ps._channel(self._image, one) for one in ("red", "green", "blue")]

    @property
    def activeChannels(self):
        s = self._ps._studio
        if isinstance(s.on, RasterChannel):
            return [self._ps._channel(self._image, s.on)]
        return [self._ps._channel(self._image, one) for one, on in zip(("red", "green", "blue"), self._image.parts) if on]

    @activeChannels.setter
    def activeChannels(self, v):
        s, parts = self._ps._studio, [one._part for one in v]
        own = [one for one in parts if isinstance(one, RasterChannel)]
        s.on = own[0] if own and len(own) == len(parts) else "layer"
        names = [one for one in parts if isinstance(one, str)] or ["red", "green", "blue"]
        self._image.parts = [one in names for one in ("red", "green", "blue")] + [len(names) == 3]

    @property
    def pathItems(self):
        return self._ps._list(PathItems, self._image)

    @property
    def guides(self):
        return self._ps._list(Guides, self._image)

    @property
    def layerComps(self):
        return self._ps._list(LayerComps, self._image)

    @property
    def quickMaskMode(self):
        quick = self._ps._studio.quick
        return quick is not None and quick.image is self._image

    @quickMaskMode.setter
    def quickMaskMode(self, v):
        from core.skin_maker.scripts.ps_extra import quick_mask
        quick_mask(self._ps._studio, bool(v))

    @property
    def historyStates(self):
        return self._ps._list(HistoryStates, self._image)

    @property
    def colorSamplers(self):
        return self._ps._list(ColorSamplers, self._image)

    @property
    def countItems(self):
        return []

    @property
    def activeHistoryState(self):
        return self._ps._state(self._image, self._ps._studio.history(self._image).now())

    @activeHistoryState.setter
    def activeHistoryState(self, v):
        studio = self._ps._studio
        kept, studio.doc = studio.doc, self._image
        try:
            studio.go_back(v._state)
        finally:
            studio.doc = kept
    activeHistoryBrushSource = property(lambda self: self._ps._state(self._image, self._ps._studio.history(self._image).source()), lambda self, v: None)

    @property
    def histogram(self):
        f = floats(self._image.composed())
        return [int(n) for n in np.bincount((raster.grey(f) * 255 + 0.5).astype(np.int64).ravel(), minlength=256)]

    @property
    def info(self):
        return self._info

    @property
    def colorProfileName(self):
        return "sRGB IEC61966-2.1"

    @colorProfileName.setter
    def colorProfileName(self, _v):
        pass

    @property
    def colorProfileType(self):
        return Const("ColorProfile", "WORKING")

    @colorProfileType.setter
    def colorProfileType(self, _v):
        pass

    @property
    def managed(self):
        return True

    @property
    def xmpMetadata(self):
        return XMPMetadata(self._ps, self._image.notes)

    def changeMode(self, mode, _options=None):
        word = _word(mode)
        if word in ("cmyk", "lab", "multichannel", "bitmap", "duotone", "indexedcolor"):
            if word in ("bitmap", "indexedcolor"):
                return
            raise Missing("The script changes the picture to colours for printing, which the Skin Maker doesn’t have.")
        self._do("convertMode", to=Kind("grayscaleMode" if word == "grayscale" else "RGBColorMode"))

    def convertProfile(self, *_args):
        pass

    def close(self, saving=None):
        self._do("close", saving=Enum("yesNo", "yes" if "savechanges" == _word(saving) else "no"))

    def save(self):
        self._do("save")

    def saveAs(self, saveIn, options=None, asCopy=False, _extensionType=None):
        path, kind = self._ps._path(saveIn), options.get("typename", "") if isinstance(options, dict) else ""
        as_ = {"_": {"PhotoshopSaveOptions": "photoshop35Format", "PNGSaveOptions": "PNGFormat", "JPEGSaveOptions": "JPEG", "TiffSaveOptions": "TIFF", "BMPSaveOptions": "bMPFormat", "TargaSaveOptions": "targaFormat",
                     "GIFSaveOptions": "gIFFormat"}.get(kind, "")}
        if kind in ("PDFSaveOptions", "EPSSaveOptions", "RawSaveOptions", "DCS1_SaveOptions", "DCS2_SaveOptions", "PICTFileSaveOptions", "SGIRGBSaveOptions", "PixarSaveOptions"):
            raise Missing(f"The script saves as {kind.split('Save')[0].split('_')[0]}, which the Skin Maker can’t write.")
        if kind == "JPEGSaveOptions":
            as_["extendedQuality"] = float(options.get("quality", 8) if options.get("quality") is not None else 8)
        if not as_["_"] and os.path.splitext(path)[1] == "":
            as_["_"] = "photoshop35Format"
        self._do("save", **{"as": as_, "in": path, "copy": bool(asCopy)})

    def exportDocument(self, exportIn, exportAs=None, options=None):
        path, options = self._ps._path(exportIn), options if isinstance(options, dict) else {}
        if "illustrator" in _word(exportAs):
            raise Missing("The script exports paths to Illustrator, which isn’t possible here.")
        form = _word(options.get("format"))
        ext = os.path.splitext(path)[1].casefold()
        kind = "JPEG" if "jpeg" in form or ext in (".jpg", ".jpeg") else "gIFFormat" if "gif" in form or ext == ".gif" else "PNGFormat"
        if os.path.isdir(path):
            path = os.path.join(path, os.path.splitext(self.name)[0])
        self._do("save", **{"as": {"_": kind, "extendedQuality": float(options.get("quality", 60) or 60) * 12 / 100}, "in": path, "copy": True})

    def duplicate(self, name=None, mergeLayersOnly=False):
        self._do("duplicate", target=Ref([Step("document", "class")]), merged=bool(mergeLayersOnly), **({"name": str(name)} if name else {}))
        self._ps._studio.doc = self._ps._studio.docs[-1]
        return self._ps._of(self._ps._studio.doc)

    def flatten(self):
        self._do("flattenImage")
        self._image.notes["background"] = self._image.active

    def mergeVisibleLayers(self):
        self._do("mergeVisible")

    def rasterizeAllLayers(self):
        self._do("rasterizeAll")

    def crop(self, bounds, angle=0, width=None, height=None):
        image = self._image
        l, t, r, b = (_px(self._ps._px(v, along)) for v, along in zip(bounds, (image.width, image.height) * 2))
        size = {"width": _px(self._ps._px(width, image.width)), "height": _px(self._ps._px(height, image.height))} if width and height else {}
        self._do("crop", to={"_": "rectangle", "left": l, "top": t, "right": r, "bottom": b}, angle=float(angle or 0), **size)

    def resizeCanvas(self, width=None, height=None, anchor=None):
        word, image = _word(anchor, "middlecenter"), self._image
        self._do("canvasSize", width=_px(self._ps._px(width, image.width) if width else image.width), height=_px(self._ps._px(height, image.height) if height else image.height),
                 horizontal=Enum("horizontalLocation", "left" if word.endswith("left") else "right" if word.endswith("right") else "center"), vertical=Enum("verticalLocation", "top" if word.startswith("top") else "bottom" if word.startswith("bottom") else "center"))

    def resizeImage(self, width=None, height=None, resolution=None, resampleMethod=None, _amount=None):
        image, word, d = self._image, _word(resampleMethod), {}
        if word == "none":
            if resolution:
                image.resolution = (float(resolution),) * 2
            return
        if width:
            d["width"] = _px(self._ps._px(width, image.width))
        if height:
            d["height"] = _px(self._ps._px(height, image.height))
        if resolution:
            old, image.resolution = image.resolution[0], (float(resolution),) * 2
            if not d:
                d = {"width": _px(image.width * float(resolution) / old), "height": _px(image.height * float(resolution) / old)}
        if d:
            self._do("imageSize", interpolation=Enum("interpolationType", "nearestNeighbor" if word.startswith("nearest") else "bilinear" if word == "bilinear" else "bicubic"), **d)

    def rotateCanvas(self, angle):
        self._do("rotate", target=Ref([Step("document", "class")]), angle=Unit(float(angle), "angleUnit"))

    def flipCanvas(self, direction):
        self._do("flip", target=Ref([Step("document", "class")]), axis=Enum("orientation", _word(direction)))

    def revealAll(self):
        self._do("revealAll")

    def suspendHistory(self, _name="", _work=""):
        pass

    def trim(self, type=None, top=True, left=True, bottom=True, right=True):
        self._do("trim", trimBasedOn=Enum("trimBasedOn", {"topleft": "topLeftPixelColor", "bottomright": "bottomRightPixelColor"}.get(_word(type), "transparency")), top=top is not False, left=left is not False, bottom=bottom is not False, right=right is not False)

    def paste(self, intoSelection=False):
        self._do("pasteInto" if intoSelection and self._image.selection is not None else "paste")
        return self._ps._of(self._image.active)

    def splitChannels(self):
        from core.skin_maker.scripts.ps_commands import channel_plane
        out, s = [], self._ps._studio
        for name in ("red", "green", "blue"):
            plane = channel_plane(s, name, self._image)[..., None]
            made = Image(s.world, self._image.width, self._image.height, self._image.bits)
            made.name = f"{os.path.splitext(self.name)[0]}_{name.capitalize()}"
            layer = made.insert(made.new_layer("Background"))
            layer.px = whole(np.concatenate([plane, plane, plane, np.ones_like(plane)], -1), made.kind)
            out.append(self._ps._of(s.open(made)))
        return out

    def _nothing(self, *_args):
        raise Missing("The script prints, counts or measures in Photoshop, which the Skin Maker doesn’t do.")
    print = autoCount = recordMeasurements = trap = importAnnotations = _nothing


class Documents(Collection):
    def _items(self):
        return [self._ps._of(one) for one in self._ps._studio.docs]

    def _named(self, name):
        return next((one for one in self._items() if one.name == name), None) or next((one for one in self._items() if os.path.splitext(one.name)[0] == name), None)

    def add(self, width=500, height=500, resolution=72, name=None, mode=None, initialFill=None, _pixelAspectRatio=1, bitsPerChannel=None, _profile=None):
        shell = Image(self._ps._studio.world, 1, 1)
        shell.resolution = (float(resolution or 72),) * 2
        fill = _word(initialFill, "white")
        self._ps._studio.play("make", {"new": {"_": "document", "name": str(name or f"Untitled-{len(self._items()) + 1}"), "width": _px(self._ps._px(500 if width is None else width, 0, shell)), "height": _px(self._ps._px(500 if height is None else height, 0, shell)),
                                               "resolution": float(resolution or 72), "depth": 16 if _word(bitsPerChannel) in ("sixteen", "thirtytwo") else 8,
                                               "fill": Enum("fill", "transparency" if fill == "transparent" else "backgroundColor" if fill == "backgroundcolor" else "white")}})
        shell.gone()
        made = self._ps._studio.doc
        if fill != "transparent":
            made.notes["background"] = made.root[0]
        return self._ps._of(made)


class TextFont(Thing):
    def __init__(self, ps, family, style, name):
        super().__init__(ps)
        self.family, self.style, self.postScriptName, self.name = family, style, name, f"{family} {style}"


class TextFonts(Collection):
    _all: Optional[list] = None

    def _items(self):
        if self._all is None:
            from PySide6.QtGui import QFontDatabase
            self._all = []
            for family in QFontDatabase.families():
                if not family.startswith("@"):
                    for style in QFontDatabase.styles(family) or ["Regular"]:
                        plain = style.replace(" ", "")
                        self._all.append(TextFont(self._ps, family, style, family.replace(" ", "") + ("" if plain in ("Regular", "Normal", "Roman") else f"-{plain}")))
        return self._all

    def _named(self, name):
        return next((one for one in self._items() if name in (one.name, one.postScriptName, one.family)), None)


class Preferences(Thing):

    def __init__(self, ps):
        super().__init__(ps)
        self.rulerUnits, self.typeUnits = Const("Units", "PIXELS"), Const("TypeUnits", "POINTS")
        self.numberOfHistoryStates, self.maximizeCompatibility, self.pixelDoubling, self.askBeforeSavingLayeredTIFF = 50, Const("QueryStateType", "ALWAYS"), False, True

    def _unit(self) -> str:
        return _UNITS.get(str(self.rulerUnits), "px")

    def _type_unit(self) -> str:
        return {"PIXELS": "px", "MM": "mm"}.get(str(self.typeUnits), "pt")


def _native(text: str) -> str:
    from urllib.parse import unquote
    text = str(text)
    if text.startswith("file://"):
        text = text[7:]
        text = text[1:] if re.match(r"/[A-Za-z]:", text) else text
    if "%" in text:
        text = unquote(text)
    if text == "~" or text.startswith(("~/", "~\\")):
        text = os.path.expanduser("~") + text[1:]
    if sys.platform == "win32":
        match = re.match(r"/([A-Za-z])(/|$)(.*)", text, re.S)
        text = f"{match[1].upper()}:\\{match[3]}" if match else text
        text = text.replace("/", "\\")
    return text


def _uri(path: str) -> str:
    from urllib.parse import quote
    path = path.replace("\\", "/")
    home = os.path.expanduser("~").replace("\\", "/")
    if path == home or path.startswith(home + "/"):
        return "~" + quote(path[len(home):])
    return quote("/" + path[0].lower() + path[2:]) if re.match(r"[A-Za-z]:", path) else quote(path)


class _Entry(Thing):

    def __init__(self, ps, path: str = ""):
        super().__init__(ps)
        found = _native(path)
        self._where = os.path.normpath(found if os.path.isabs(found) else os.path.join(ps._folder or os.getcwd(), found)) if path else ""
        self.error = ""

    def _said(self):
        return self._where

    def toString(self):
        return _uri(self._where)

    @property
    def fsName(self):
        return self._where

    @property
    def fullName(self):
        return _uri(self._where)
    absoluteURI = relativeURI = fullName

    @property
    def name(self):
        from urllib.parse import quote
        return quote(os.path.basename(self._where))

    @property
    def displayName(self):
        return os.path.basename(self._where)
    localizedName = displayName

    @property
    def path(self):
        return _uri(os.path.dirname(self._where))

    @property
    def parent(self):
        up = os.path.dirname(self._where)
        return self._ps.Folder(up) if up and up != self._where else None

    @property
    def modified(self):
        return {"$date": os.path.getmtime(self._where) * 1000} if os.path.exists(self._where) else None

    @property
    def created(self):
        return {"$date": os.path.getctime(self._where) * 1000} if os.path.exists(self._where) else None

    @property
    def alias(self):
        return False

    def resolve(self):
        return self

    def getRelativeURI(self, base=None):
        return _uri(os.path.relpath(self._where, _native(base) if base else None)).lstrip("/")

    def _ok(self, work: Callable) -> bool:
        try:
            work()
            self.error = ""
            return True
        except OSError as e:
            self.error = str(e.strerror or e)
            return False

    def execute(self):
        raise Missing("The script wants to start another program, which scripts can’t do here.")


class File(_Entry):
    def __init__(self, ps, path=""):
        super().__init__(ps, path)
        self.encoding, self.lineFeed, self._open, self._at, self._mode, self._text = "UTF-8", "Windows" if sys.platform == "win32" else "Unix", False, 0, "", ""
        self.type, self.creator, self.readonly, self.hidden = "", "", False, False

    @property
    def exists(self):
        return os.path.isfile(self._where)

    @property
    def length(self):
        return os.path.getsize(self._where) if self.exists else 0

    @length.setter
    def length(self, _v):
        pass

    @property
    def eof(self):
        return not self._open or self._at >= len(self._text)

    def _form(self) -> str:
        word = str(self.encoding or "UTF-8").upper()
        return {"BINARY": "latin-1", "ASCII": "latin-1", "UTF8": "utf-8", "UTF-8": "utf-8", "UTF-16": "utf-16", "UTF-16LE": "utf-16-le", "UTF-16BE": "utf-16-be", "UCS-2LE": "utf-16-le", "UCS-2BE": "utf-16-be"}.get(word, "utf-8")

    def _read_all(self) -> str:
        with open(self._ps._may(self._where), "rb") as f:
            data = f.read()
        binary = str(self.encoding).upper() == "BINARY"
        if not binary and data.startswith(b"\xef\xbb\xbf"):
            data, self.encoding = data[3:], "UTF-8"
        elif not binary and data[:2] in (b"\xff\xfe", b"\xfe\xff"):
            return data.decode("utf-16")
        try:
            text = data.decode(self._form())
        except UnicodeDecodeError:
            text = data.decode("cp1252", "replace")
        return text if binary else text.replace("\r\n", "\n").replace("\r", "\n")

    def open(self, mode="r", *_rest):
        mode = str(mode or "r")
        self._mode, self._text, self._at = mode, "", 0

        def work():
            if mode in ("r", "e", "a") and (mode == "r" or os.path.exists(self._where)):
                self._text = self._read_all()
            if mode != "r":
                self._ps._may(self._where)
                if not os.path.isdir(os.path.dirname(self._where)):
                    raise FileNotFoundError(2, "There is no such folder")
            self._at = len(self._text) if mode == "a" else 0
        self._open = self._ok(work)
        return self._open

    def close(self):
        if self._open and self._mode != "r":
            text = self._text if str(self.encoding).upper() == "BINARY" else self._text.replace("\n", "\r\n" if str(self.lineFeed).casefold() == "windows" else "\n")

            def work():
                with open(self._ps._may(self._where), "wb") as f:
                    f.write(text.encode(self._form(), "replace"))
            self._ok(work)
        was, self._open = self._open, False
        return was and not self.error

    def read(self, chars=None):
        if not self._open and not self.open("r"):
            return ""
        end = len(self._text) if chars is None else self._at + int(chars)
        found, self._at = self._text[self._at:end], min(len(self._text), end)
        return found

    def readch(self):
        return self.read(1)

    def readln(self):
        if not self._open:
            return ""
        end = self._text.find("\n", self._at)
        end = len(self._text) if end < 0 else end
        found, self._at = self._text[self._at:end], end + 1
        return found

    def write(self, *texts):
        if not self._open or self._mode == "r":
            return False
        new = "".join(str(t) for t in texts)
        self._text = self._text[:self._at] + new + self._text[self._at + len(new):]
        self._at += len(new)
        return True

    def writeln(self, *texts):
        return self.write(*texts, "\n")

    def seek(self, pos, mode=0):
        self._at = min(len(self._text), max(0, int(pos) + {0: 0, 1: self._at, 2: len(self._text)}.get(int(mode or 0), 0)))
        return True

    def tell(self):
        return self._at

    def remove(self):
        return self._ok(lambda: os.remove(self._ps._may(self._where)))

    def rename(self, name):
        new = os.path.join(os.path.dirname(self._where), os.path.basename(_native(name)))

        def work():
            if os.path.exists(new):
                raise FileExistsError(17, "There is already a file with this name")
            os.rename(self._ps._may(self._where), self._ps._may(new))
            self._where = new
        return self._ok(work)

    def copy(self, target):
        to = self._ps._path(target)
        to = os.path.join(to, os.path.basename(self._where)) if os.path.isdir(to) else to
        return self._ok(lambda: shutil.copyfile(self._ps._may(self._where), self._ps._may(to)))

    def changePath(self, path):
        self._where = os.path.normpath(os.path.join(os.path.dirname(self._where), _native(path)))
        return True

    def createAlias(self, _target=None):
        return False

    def openDlg(self, prompt="", filter=None, multiSelect=False):
        return self._ps._pick(prompt, filter, multiSelect, self._where)

    def saveDlg(self, prompt="", filter=None):
        return self._ps._pick_new(prompt, filter, self._where)


class Folder(_Entry):
    @property
    def exists(self):
        return os.path.isdir(self._where)

    def create(self):
        return self._ok(lambda: os.makedirs(self._ps._may(self._where), exist_ok=True))

    def _entries(self, mask="*") -> list:
        if not self.exists:
            return []
        masks = [one.strip().casefold() for one in re.split(r"[;,]", str(mask or "*"))] or ["*"]
        names = sorted(os.listdir(self._where), key=str.casefold)
        out = [os.path.join(self._where, name) for name in names if any(fnmatch.fnmatchcase(name.casefold(), m.replace("[", "[[]")) for m in masks)]
        return [self._ps.Folder(one) if os.path.isdir(one) else self._ps.File(one) for one in out]

    def getFiles(self, mask="*"):
        return self._entries(mask)

    def remove(self):
        return self._ok(lambda: os.rmdir(self._ps._may(self._where)))

    def rename(self, name):
        new = os.path.join(os.path.dirname(self._where), os.path.basename(_native(name)))

        def work():
            os.rename(self._ps._may(self._where), self._ps._may(new))
            self._where = new
        return self._ok(work)

    def changePath(self, path):
        self._where = os.path.normpath(os.path.join(self._where, _native(path)))
        return True

    def selectDlg(self, prompt="", *_rest):
        return self._ps._pick_folder(prompt, self._where)


class App(Thing):
    _name = "Application"

    def __init__(self, studio: Studio, folder: str = "", title: str = ""):
        super().__init__(self)
        self._studio, self._folder, self._title = studio, folder, title
        self._held: dict = {}
        self._lists: dict = {}
        self._words: dict = {}
        self._numbers: dict = {}
        self._options: dict = {}
        self._temp = ""
        self._modern = False
        self._missing: list = []
        self.preferences = Preferences(self)
        self.displayDialogs = self.playbackDisplayDialogs = Const("DialogModes", "NO")
        self.notifiersEnabled, self.playbackParameters = False, None
        self._colors = {name: SolidColor(self, which=name) for name in ("foreground", "background")}

    def _state(self, image, state):
        kept = self._held.get(id(state))
        if kept is None or kept[0] is not state:
            kept = self._held[id(state)] = state, HistoryState(self, image, state)
        return kept[1]

    def _of(self, one):
        if one is None:
            return None
        kept = self._held.get(id(one))
        if kept is not None and kept[0] is one:
            return kept[1]
        made = {Group: LayerSet, Layer: ArtLayer, Image: Document, Path: PathItem}[type(one)](self, one)
        self._held[id(one)] = one, made
        return made

    def _forget(self, old, new, wrapper) -> None:
        self._held.pop(id(old), None)
        self._held[id(new)] = new, wrapper

    def _list(self, kind, owner):
        key = kind.__name__, id(owner)
        kept = self._lists.get(key)
        if kept is None or kept[0] is not owner:
            kept = self._lists[key] = owner, kind(self, owner)
        return kept[1]

    def _channel(self, image, part):
        key = "channel", id(image), part if isinstance(part, str) else id(part)
        kept = self._lists.get(key)
        if kept is None or kept[0] is not part:
            kept = self._lists[key] = part, Channel(self, image, part)
        return kept[1]

    def _px(self, v, along: float = 0, image: Optional[Image] = None, plain: str = "") -> float:
        if v is None:
            return 0.0
        if isinstance(v, str):
            match = re.fullmatch(r"\s*(-?[\d.]+)\s*([a-zA-Z%]*)\s*", v)
            if not match:
                raise PsError(f"“{v}” is no length.", 1242)
            v = Length(float(match[1]), match[2].lower() or self.preferences._unit())
        unit = getattr(v, "unit", "") or plain or self.preferences._unit()
        if unit == "%":
            return float(v) / 100 * along
        image = image or self._studio.doc
        return float(v) * (1.0 if unit not in _INCH else _INCH[unit] * (image.resolution[0] if image is not None else 72.0))

    def _unit(self, px: float, along: float, image: Image) -> Length:
        unit = self.preferences._unit()
        value = px / max(1, along) * 100 if unit == "%" else px / image.resolution[0] / _INCH[unit] if unit in _INCH else px
        return Length(round(value, 6), unit)

    def _id(self, word: str) -> int:
        word = word_of(word) if len(word) == 4 else word
        code = code_of(word)
        if code != word and len(code) == 4:
            return int.from_bytes(code.encode("latin-1", "replace"), "big")
        if word not in self._numbers:
            self._numbers[word] = len(self._numbers) + 1
            self._words[self._numbers[word]] = word
        return self._numbers[word]

    def _key(self, number) -> str:
        if isinstance(number, str):
            return word_of(number)
        number = int(number)
        if number in self._words:
            return word_of(self._words[number])
        if number > 0xFFFF:
            return word_of(number.to_bytes(4, "big").decode("latin-1")) if number < 1 << 32 else str(number)
        raise PsError(f"There is no command or word with the number {number}.", 1302)

    @staticmethod
    def _type_of(v) -> Const:
        return Const("DescValueType", "BOOLEANTYPE" if isinstance(v, bool) else "UNITDOUBLE" if isinstance(v, Unit) else "ENUMERATEDTYPE" if isinstance(v, Enum) else "CLASSTYPE" if isinstance(v, Kind) else "ALIASTYPE" if isinstance(v, FilePath)
                     else "STRINGTYPE" if isinstance(v, str) else "INTEGERTYPE" if isinstance(v, int) else "DOUBLETYPE" if isinstance(v, float) else "REFERENCETYPE" if isinstance(v, Ref) else "LISTTYPE" if isinstance(v, list) else "OBJECTTYPE")

    def charIDToTypeID(self, text):
        return self._id(str(text).ljust(4)[:4])

    def stringIDToTypeID(self, text):
        return self._id(str(text))

    def typeIDToCharID(self, number):
        code = code_of(self._key(number))
        return code if len(code) == 4 else ""

    def typeIDToStringID(self, number):
        return self._words.get(int(number)) or self._key(number)

    def executeAction(self, event, descriptor=None, _dialogs=None):
        found = self._studio.play(self._key(event), {k: v for k, v in descriptor._d.items()} if descriptor is not None else {})
        return ActionDescriptor(self, found if isinstance(found, dict) else {})

    def executeActionGet(self, reference):
        from core.skin_maker.scripts.ps_looks import looks_of
        return ActionDescriptor(self, _worded(looks_of(self, reference._ref)))

    @property
    def documents(self):
        return self._lists.setdefault(("documents",), (self, Documents(self)))[1]

    @property
    def activeDocument(self):
        if self._studio.doc is None:
            raise none_such()
        return self._of(self._studio.doc)

    @activeDocument.setter
    def activeDocument(self, v):
        if v._image not in self._studio.docs:
            raise PsError("This picture is closed.", 1302)
        self._studio.doc = v._image

    def open(self, document, _as=None, _smart=False):
        self._studio.g.chosen_files.add(self._may(self._path(document)))
        self._studio.play("open", {"target": FilePath(self._path(document))})
        return self._of(self._studio.doc)

    def load(self, document):
        self.doAction
        raise Missing(f"The script loads “{os.path.basename(self._path(document))}” into Photoshop. Add brushes, actions and patterns to the Skin Maker yourself, and run the script again.")

    def openDialog(self):
        return self._pick("Open", None, True, "") or []

    @property
    def foregroundColor(self):
        return self._colors["foreground"]

    @foregroundColor.setter
    def foregroundColor(self, v):
        self._colors["foreground"]._from(v)

    @property
    def backgroundColor(self):
        return self._colors["background"]

    @backgroundColor.setter
    def backgroundColor(self, v):
        self._colors["background"]._from(v)

    @property
    def fonts(self):
        return self._lists.setdefault(("fonts",), (self, TextFonts(self)))[1]

    @property
    def currentTool(self):
        return self._studio.tool

    @currentTool.setter
    def currentTool(self, v):
        self._studio.tool = str(v)

    name = property(lambda self: "Adobe Photoshop")
    version = scriptingVersion = property(lambda self: VERSION)
    build = scriptingBuildDate = property(lambda self: "BeamSkin Studio Skin Maker")
    locale = property(lambda self: "en_US")
    freeMemory = property(lambda self: 4 << 30)
    colorSettings = property(lambda self: "sRGB", lambda self, v: None)
    systemInformation = property(lambda self: f"Adobe Photoshop Version: {VERSION} (scripts run by BeamSkin Studio)")
    recentFiles = property(lambda self: [])
    windowsFileTypes = property(lambda self: ["*.PSD", "*.PNG", "*.JPG", "*.TGA", "*.BMP", "*.DDS", "*.TIF"])
    macintoshFileTypes = property(lambda self: ["8BPS", "PNGf", "JPEG"])

    @property
    def path(self):
        return self.Folder(self._own_folder())

    @property
    def preferencesFolder(self):
        return self.Folder(self._own_folder())

    def bringToFront(self):
        pass

    def beep(self):
        pass

    def refresh(self):
        self._studio.world.look()
    refreshFonts = togglePalettes = bringToFront

    def purge(self, _target=None):
        pass

    def featureEnabled(self, _name=None):
        return True

    def toolSupportsBrushes(self, tool=None):
        return str(tool or "").casefold().startswith(("paintbrush", "pencil", "eraser", "clone", "smudge"))

    def isQuicktimeAvailable(self):
        return False

    def showColorPicker(self):
        from PySide6.QtGui import QColor
        color = self._colors["foreground"]
        found = self._ask("color", value=QColor.fromRgbF(*color._rgb()).name())
        if not found:
            return False
        chosen = QColor(found)
        color._take((chosen.redF(), chosen.greenF(), chosen.blueF()), "RGB")
        return True

    def runMenuItem(self, number):
        word = self._key(number)
        self._studio.play({"undoEvent": "undo", "fitOnScreen": "redraw", "actualPixels": "redraw", "zoomIn": "redraw", "zoomOut": "redraw"}.get(word, word), {})

    def doAction(self, action, from_=""):
        from core.skin_maker.scripts.ps_commands import do_action
        do_action(self._studio, str(action), str(from_ or ""))

    def putCustomOptions(self, key, descriptor, _persistent=True):
        import json
        from core.skin_maker.scripts.ps_looks import plain_of
        self._options[str(key)] = descriptor._d
        try:
            with open(os.path.join(self._own_folder(), "options_" + re.sub(r"\W+", "_", str(key))[:80] + ".json"), "w", encoding="utf-8") as f:
                json.dump(plain_of(descriptor._d), f)
        except (OSError, TypeError, ValueError):
            pass

    def getCustomOptions(self, key):
        import json
        from core.skin_maker.scripts.ps_looks import value_of
        if str(key) not in self._options:
            try:
                with open(os.path.join(self._own_folder(), "options_" + re.sub(r"\W+", "_", str(key))[:80] + ".json"), encoding="utf-8") as f:
                    self._options[str(key)] = value_of(json.load(f))
            except (OSError, ValueError) as e:
                raise none_such(str(key)) from e
        return ActionDescriptor(self, self._options[str(key)])

    def eraseCustomOptions(self, key):
        self._options.pop(str(key), None)
        try:
            os.remove(os.path.join(self._own_folder(), "options_" + re.sub(r"\W+", "_", str(key))[:80] + ".json"))
        except OSError:
            pass

    def doProgress(self, _text="", _work=""):
        pass
    doForcedProgress = doProgressTask = doProgressSubTask = doProgress

    def updateProgress(self, done, total=100):
        self._studio.run.progress(float(done) / max(1e-6, float(total or 1))) if self._studio.run is not None else None
        return True

    def changeProgressText(self, _text=""):
        pass

    def system(self, _command=None):
        raise Missing("The script wants to start another program, which scripts can’t do here.")

    def makeContactSheet(self, *_args):
        raise Missing("The script makes a contact sheet or a PDF, which the Skin Maker doesn’t do.")
    makePDFPresentation = makePhotoGallery = makePhotomerge = batch = makeContactSheet

    def File(self, path=""):
        return File(self, path._where if isinstance(path, _Entry) else str(path if path is not None else ""))

    def Folder(self, path=""):
        return Folder(self, path._where if isinstance(path, _Entry) else str(path if path is not None else ""))

    def _path(self, v) -> str:
        if isinstance(v, _Entry):
            return v._where
        if not v:
            raise PsError("The script uses a file without saying which one.", 1220)
        return File(self, str(v))._where

    def _ask(self, kind: str, **what):
        return self._studio.run.ask(kind, **what) if self._studio.run is not None else None

    def _own_folder(self) -> str:
        from core.skin_maker.scripts.common import own_folder
        found = os.path.join(own_folder(), re.sub(r"[^\w\- ]+", "_", self._title or "script")[:60])
        os.makedirs(found, exist_ok=True)
        self._studio.g.chosen_files.add(found)
        return found

    def _temp_folder(self) -> str:
        if not self._temp:
            self._temp = tempfile.mkdtemp(prefix="bss_script_")
            self._studio.g.chosen_files.add(self._temp)
        return self._temp

    def _may(self, path: str) -> str:
        try:
            return self._studio.g.may(path)
        except ScriptError:
            folder = path if os.path.isdir(path) else os.path.dirname(path)
            if self._ask("access", folder=folder):
                self._studio.g.chosen_files.add(folder)
                return os.path.abspath(path)
            raise

    def _special(self, name: str):
        from PySide6.QtCore import QStandardPaths
        place = QStandardPaths.StandardLocation
        found = {"desktop": place.DesktopLocation, "myDocuments": place.DocumentsLocation}.get(name)
        if found is not None:
            return self.Folder(QStandardPaths.writableLocation(found))
        return self.Folder(self._temp_folder() if name == "temp" else self._folder if name == "current" else self._own_folder())

    def _picked(self, path: str):
        self._studio.g.chosen_files.add(path)
        return self.File(path)

    def _pick(self, prompt="", filter_=None, many=False, start=""):
        if many:
            found = self._ask("files", text=str(prompt or ""), **_types(filter_))
            return [self._picked(one) for one in found] if found else None
        found = self._ask("file", text=str(prompt or ""), start=start, **_types(filter_))
        return self._picked(found) if found else None

    def _pick_new(self, prompt="", filter_=None, start=""):
        found = self._ask("save", text=str(prompt or ""), start=start, **_types(filter_))
        return self._picked(found) if found else None

    def _pick_folder(self, prompt="", start=""):
        found = self._ask("folder", text=str(prompt or ""), start=start)
        if not found:
            return None
        self._studio.g.chosen_files.add(found)
        return self.Folder(found)

    def _end(self) -> None:
        if self._temp:
            shutil.rmtree(self._temp, ignore_errors=True)


def _types(text) -> dict:
    if not isinstance(text, str) or "*" not in text:
        return {}
    name, _colon, masks = text.split(",")[0].rpartition(":")
    masks = [one.strip() for one in masks.split(";") if one.strip() and one.strip() not in ("*", "*.*")]
    return {"types": masks, "name": name.strip()} if masks else {}
