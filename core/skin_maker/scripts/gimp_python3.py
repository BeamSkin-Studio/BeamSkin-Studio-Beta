from __future__ import annotations

import inspect
import math
import os
import re
import tempfile
import types
from typing import Callable, Optional

import numpy as np

from core.skin_maker.scripts import gimp_names, gimp_python
from core.skin_maker.scripts.common import Run, Script, Setting, label_of, menu_of
from core.skin_maker.scripts.gimp import PROCS, Color, Flag, Gimp, Missing, SelectionItem
from core.skin_maker.scripts.gimp_filters import Kept, run_op
from core.skin_maker.scripts.raster import Channel, Group, Image, Item, Layer, Mask, NeedsGimp, Path, ScriptError, World, floats, resized, whole

_READWRITE = 3
_KINDS = ("font", "brush", "pattern", "gradient", "palette")
_TOLD = re.compile(r"gimp-(drawable-get-offsets|image-get-resolution|selection-bounds|image-pick-color|drawable-histogram|text-get-extents-font|brush-get-(info|angle|radius|hardness|aspect-ratio|shape|spikes)|"
                   r"(path|vectors)-stroke-get-point-at-dist|gradient-segment-get-\w+-pos|context-get-line-dash-pattern|image-get-guide-position)$")
_ORDER = {"gimp-layer-new": "image name width height type opacity mode", "gimp-channel-new": "image name width height opacity color", "gimp-file-save": "run-mode image file options",
          "gimp-file-load": "run-mode file", "gimp-gradient-get-uniform-samples": "gradient num-samples reverse", "gimp-text-font": "image drawable x y text border antialias size font"}
_NAMES = {"vectors": "path", "drawables": "drawable", "layers": "layer", "items": "item"}


def _linear(v: float) -> float:
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def _shown(v: float) -> float:
    return v * 12.92 if v <= 0.0031308 else 1.055 * max(v, 0.0) ** (1 / 2.4) - 0.055


class GeglColor:
    _light = True

    def __init__(self, text: str = "black", **_k):
        self.rgba = (0.0, 0.0, 0.0, 1.0)
        if text:
            self._read(str(text))

    def _read(self, text: str) -> None:
        plain = re.fullmatch(r"\s*rgba?\(([^%]*)\)\s*", text)
        values = [float(v) for v in re.findall(r"[-\d.e]+", plain[1])] if plain else []
        if self._light and len(values) >= 3 and max(values) <= 1:
            self.set_rgba(*values)
        else:
            self.rgba = tuple(float(v) for v in Gimp.color(text))

    @classmethod
    def new(cls, text: str = "black"):
        return cls(text)

    def set_rgba(self, r, g, b, a=1.0):
        self.rgba = tuple(_shown(float(v)) if self._light else float(v) for v in (r, g, b)) + (float(a),)

    def get_rgba(self):
        return tuple(_linear(v) if self._light else v for v in self.rgba[:3]) + (self.rgba[3],)

    def set_rgba_with_space(self, r, g, b, a, _space=None):
        self.set_rgba(r, g, b, a)

    def get_rgba_with_space(self, _space=None):
        return self.get_rgba()

    def duplicate(self):
        made = type(self)()
        made.rgba = self.rgba
        return made

    def get_bytes(self, form):
        return Bytes(Form(form).write(np.array([[self.rgba]], np.float32)).tobytes())

    def set_bytes(self, form, data):
        self.rgba = tuple(float(v) for v in Form(form).read(data, 1, 1)[0, 0])

    def get_format(self):
        return "R'G'B'A float"

    def get_hsva(self, *_a):
        import colorsys
        return (*colorsys.rgb_to_hsv(*self.rgba[:3]), self.rgba[3])

    def set_hsva(self, h, s, v, a=1.0, *_a):
        import colorsys
        self.rgba = (*colorsys.hsv_to_rgb(h % 1, s, v), float(a))

    def get_hsla(self, *_a):
        import colorsys
        h, l, s = colorsys.rgb_to_hls(*self.rgba[:3])
        return h, s, l, self.rgba[3]

    def set_hsla(self, h, s, l, a=1.0, *_a):
        import colorsys
        self.rgba = (*colorsys.hls_to_rgb(h % 1, l, s), float(a))

    def is_perceptually_identical(self, other):
        return max(abs(x - y) for x, y in zip(self.rgba, other.rgba)) < 0.004

    def __eq__(self, other):
        return isinstance(other, GeglColor) and other.rgba == self.rgba

    __hash__ = None


class GimpRGB(GeglColor):
    _light = False
    r, g, b, a = (property(lambda self, i=i: self.rgba[i], lambda self, v, i=i: setattr(self, "rgba", (*self.rgba[:i], float(v), *self.rgba[i + 1:]))) for i in range(4))

    def set(self, r, g, b):
        self.rgba = (float(r), float(g), float(b), self.rgba[3])

    def set_alpha(self, a):
        self.a = a

    def parse_css(self, text, *_a):
        self._read(str(text))
        return True
    parse_name = parse_hex = parse_css_numeric = parse_css


class Bytes:

    def __init__(self, data=b""):
        self._data = bytes(data)

    @classmethod
    def new(cls, data):
        return cls(data)

    def get_data(self):
        return self._data

    def get_size(self):
        return len(self._data)

    def __bytes__(self):
        return self._data

    def __len__(self):
        return len(self._data)


class Form:
    _SIZES = {"u8": np.uint8, "u16": np.uint16, "u32": np.uint32, "half": np.float16, "float": np.float32, "double": np.float64}

    def __init__(self, text):
        self.text = str(getattr(text, "text", text))
        names, _, size = self.text.strip().rpartition(" ")
        found = re.fullmatch(r"(R(['~]?)(a?)G\2\3B\2\3|Y(['~]?)(a?))(A?)", names)
        if not found or size not in self._SIZES:
            raise ScriptError(f"The plug-in reads texels as “{self.text}”, which isn’t available here.")
        self.gray, self.alpha, self.type = names[0] == "Y", bool(found[6]), self._SIZES[size]
        self.light, self.times = not (found[2] or found[4]), bool(found[3] or found[5])
        self.parts = (1 if self.gray else 3) + self.alpha
        self.bytes = self.parts * np.dtype(self.type).itemsize

    def write(self, px: np.ndarray) -> np.ndarray:
        rgb, a = px[..., :3], px[..., 3:4]
        if self.light:
            rgb = np.where(rgb <= 0.04045, rgb / 12.92, (np.maximum(rgb, 0) + 0.055) ** 2.4 / 1.055 ** 2.4)
        if self.gray:
            rgb = rgb @ np.array([[0.2126], [0.7152], [0.0722]], np.float32) if np.ptp(rgb[:1], -1).any() or np.ptp(rgb, -1).any() else rgb[..., :1]
        out = np.concatenate([rgb * a if self.times else rgb, a] if self.alpha else [rgb], -1)
        if np.issubdtype(self.type, np.integer):
            out = np.clip(out.astype(np.float64 if self.type is np.uint32 else np.float32), 0, 1) * np.iinfo(self.type).max + 0.5
        return np.ascontiguousarray(out.astype(self.type))

    def read(self, data, w: int, h: int) -> np.ndarray:
        data = data.get_data() if isinstance(data, Bytes) else data
        got = np.frombuffer(bytes(data) if isinstance(data, (list, tuple)) else data, np.uint8)
        if got.size < w * h * self.bytes:
            raise ScriptError(f"The plug-in gave {got.size} bytes for {w} x {h} texels of “{self.text}”, which takes {w * h * self.bytes}.")
        px = got[:w * h * self.bytes].view(self.type).reshape(h, w, self.parts).astype(np.float32)
        if np.issubdtype(self.type, np.integer):
            px /= np.iinfo(self.type).max
        a = px[..., -1:] if self.alpha else np.ones((h, w, 1), np.float32)
        rgb = np.repeat(px[..., :1], 3, -1) if self.gray else px[..., :3]
        if self.times:
            rgb = np.divide(rgb, a, out=np.zeros_like(rgb), where=a > 0)
        if self.light:
            rgb = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * np.maximum(rgb, 0) ** (1 / 2.4) - 0.055)
        return np.concatenate([rgb, a], -1).astype(np.float32)


class _Typed(type):
    __gtype__ = property(lambda cls: cls)

    def __getattr__(cls, name):
        if not name.startswith("_") and isinstance(cls.__dict__.get("_names", None), tuple) and _now:
            found = _now[-1].word(cls._names, name)
            if found:
                return lambda *args, **named: _now[-1].told(found, *args, **named)
        raise AttributeError(f"type object '{cls.__name__}' has no attribute '{name}'")


_now: list = []


class Thing(metaclass=_Typed):
    _names: tuple = ()

    def __init__(self, it):
        self._it = it

    def __eq__(self, other):
        return isinstance(other, Thing) and other._it is self._it

    def __hash__(self):
        return hash(id(self._it))

    def __repr__(self):
        return f"<Gimp.{type(self).__name__} '{getattr(self._it, 'name', '')}'>"

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        found = _now[-1].word(self._names, name) if _now else ""
        if not found:
            raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")
        return lambda *args, **named: _now[-1].told(found, self, *args, **named)

    @classmethod
    def get_by_id(cls, number):
        try:
            return _now[-1].out(_now[-1].gimp.image(number) if issubclass(cls, GimpImage) else _now[-1].gimp.item(number))
        except ScriptError:
            return None

    def get_id(self):
        return self._it.id

    def is_valid(self):
        return not getattr(self._it, "deleted", False)

    @property
    def props(self):
        return _Props(self)

    def get_property(self, name):
        return getattr(self, "get_" + name.replace("-", "_"))()

    def _notes(self) -> dict:
        return self._it.__dict__.setdefault("notes", {})

    def attach_parasite(self, one):
        self._notes()[one.name] = one
        return True

    def detach_parasite(self, name):
        self._notes().pop(name, None)
        return True

    def get_parasite(self, name):
        return self._notes().get(name)

    def get_parasite_list(self):
        return list(self._notes())


class _Props:
    def __init__(self, of):
        self._of = of

    def __getattr__(self, name):
        return self._of.get_property(name)


class GimpImage(Thing):
    _names = ("gimp-image", "gimp-image-undo")

    @classmethod
    def new(cls, width, height, kind=0):
        return _now[-1].ask("gimp-image-new", width, height, kind)

    @classmethod
    def new_with_precision(cls, width, height, kind=0, _precision=150):
        return cls.new(width, height, kind)

    def get_name(self):
        return self._it.name

    def get_layers(self):
        return [_now[-1].out(one) for one in self._it.root]
    list_layers = get_layers

    def get_channels(self):
        return [_now[-1].out(one) for one in self._it.channels]
    list_channels = get_channels

    def get_paths(self):
        return [_now[-1].out(one) for one in self._it.paths]
    list_paths = list_vectors = get_vectors = get_paths

    def get_selected_drawables(self):
        found = _now[-1].ask("gimp-image-get-active-drawable", self)
        return [found] if found is not None else []
    list_selected_drawables = get_selected_drawables

    def get_file(self):
        path = _now[-1].ask("gimp-image-get-filename", self)
        return File(path) if path else None
    get_xcf_file = get_imported_file = get_exported_file = get_file

    def set_file(self, file):
        _now[-1].ask("gimp-image-set-filename", self, file.get_path())
        return True

    def undo_group_start(self, *_a):
        return True
    undo_group_end = undo_freeze = undo_thaw = undo_enable = undo_disable = clean_all = unset_active_channel = undo_group_start

    def undo_is_enabled(self):
        return True

    def get_unit(self):
        return Unit(1)

    def set_unit(self, _unit):
        return True

    def get_metadata(self):
        return None
    get_color_profile = get_effective_color_profile = get_simulation_profile = get_metadata


class GimpItem(Thing):
    _names = ("gimp-item",)

    def get_image(self):
        return _now[-1].out(self._it.image)

    def get_name(self):
        return self._it.name

    def get_parent(self):
        return _now[-1].out(self._it.parent) if self._it.parent is not None else None

    def get_children(self):
        return [_now[-1].out(one) for one in getattr(self._it, "children", ())]
    list_children = get_children
    is_layer, is_drawable, is_channel, is_layer_mask, is_selection, is_group, is_text_layer, is_path, is_group_layer, is_vectors = (
        (lambda self, kind=kind: isinstance(self, globals()[kind])) for kind in
        ("GimpLayer", "GimpDrawable", "GimpChannel", "LayerMask", "Selection", "GroupLayer", "TextLayer", "GimpPath", "GroupLayer", "GimpPath"))


class GimpDrawable(GimpItem):
    _names = ("gimp-drawable", "gimp-item")

    def get_width(self):
        return self._it.width

    def get_height(self):
        return self._it.height

    def get_buffer(self):
        return Buffer(self._it)

    def get_shadow_buffer(self):
        kept = self._it.__dict__.get("_shadow")
        if kept is None:
            kept = self._it._shadow = Buffer(None, _now[-1].seen(self._it).read())
        return kept

    def merge_shadow(self, _undo=True):
        kept = self._it.__dict__.pop("_shadow", None)
        if kept is not None:
            self._it.put(kept.px)
        return True

    def update(self, *_a):
        return True

    def free_shadow(self):
        self._it.__dict__.pop("_shadow", None)
        return True

    def get_format(self):
        return Form("Y u8" if self._it.px.ndim == 2 else "R'G'B'A " + ("u8" if self._it.image.bits == 8 else "u16"))

    def get_pixel(self, x, y):
        made = GeglColor()
        px = floats(_now[-1].seen(self._it).px[int(y):int(y) + 1, int(x):int(x) + 1])
        if px.size == 0:
            raise ScriptError("The plug-in asked for a texel outside of the layer.")
        made.rgba = (float(px[0, 0]),) * 3 + (1.0,) if px.ndim == 2 else tuple(float(v) for v in px[0, 0])
        return made

    def set_pixel(self, x, y, color):
        Buffer(self._it).put(int(x), int(y), np.array([[_now[-1].into(color)]], np.float32))
        return True

    def get_filters(self):
        return [Filter(one) for one in _now[-1].waiting if one.drawable is self._it]

    def append_filter(self, filter_):
        filter_._it.drawable = self._it
        _now[-1].waiting.append(filter_._it)

    def merge_filter(self, filter_):
        _now[-1].settle()
        _now[-1].gimp.call("gimp-drawable-merge-filter", [self._it, filter_._it])

    def merge_filters(self):
        _now[-1].settle()


class GimpLayer(GimpDrawable):
    _names = ("gimp-layer", "gimp-drawable", "gimp-item")

    @classmethod
    def new(cls, image, name, width, height, kind=1, opacity=100.0, mode=28):
        return _now[-1].ask("gimp-layer-new", image, name, width, height, kind, opacity, mode)

    @classmethod
    def new_from_drawable(cls, drawable, image):
        return _now[-1].ask("gimp-layer-new-from-drawable", drawable, image)

    @classmethod
    def new_from_visible(cls, image, dest, name=None):
        return _now[-1].ask("gimp-layer-new-from-visible", image, dest, name or "Visible")

    @classmethod
    def new_from_pixbuf(cls, *_a):
        raise OwnWindow()
    new_from_surface = new_from_pixbuf

    def get_mask(self):
        return _now[-1].out(self._it.mask) if self._it.mask is not None else None

    def copy(self, *_a):
        return _now[-1].ask("gimp-layer-copy", self)


class TextLayer(GimpLayer):
    _names = ("gimp-text-layer", "gimp-layer", "gimp-drawable", "gimp-item")

    @classmethod
    def new(cls, image, text, font, size, unit=0):
        return _now[-1].ask("gimp-text-layer-new", image, text, font, size, unit)


class GroupLayer(GimpLayer):
    _names = ("gimp-layer", "gimp-group-layer", "gimp-drawable", "gimp-item")

    @classmethod
    def new(cls, image, name=None):
        return _now[-1].ask("gimp-layer-group-new", image, name)


class GimpChannel(GimpDrawable):
    _names = ("gimp-channel", "gimp-drawable", "gimp-item")

    @classmethod
    def new(cls, image, name, width=None, height=None, opacity=50.0, color=None):
        return _now[-1].ask("gimp-channel-new", image, name, width or image._it.width, height or image._it.height, opacity, color or GeglColor("black"))

    @classmethod
    def new_from_component(cls, image, component, name):
        return _now[-1].ask("gimp-channel-new-from-component", image, component, name)


class LayerMask(GimpChannel):
    _names = ("gimp-channel", "gimp-drawable", "gimp-item")


class Selection(GimpChannel):
    _names = ("gimp-selection", "gimp-channel", "gimp-drawable", "gimp-item")


class GimpPath(GimpItem):
    _names = ("gimp-path", "gimp-vectors", "gimp-item")

    @classmethod
    def new(cls, image, name):
        return _now[-1].ask("gimp-vectors-new", image, name)

    @classmethod
    def new_from_text_layer(cls, image, layer):
        return _now[-1].ask("gimp-vectors-new-from-text-layer", image, layer)

    def get_strokes(self):
        return list(self._it.strokes)


class Display:
    def __init__(self, image):
        self._image = image

    @classmethod
    def new(cls, image):
        _now[-1].settle()
        _now[-1].gimp.show(image._it)
        return cls(image)

    def delete(self):
        return True

    def present(self):
        pass

    def get_id(self):
        return 1

    def is_valid(self):
        return True


class Resource(metaclass=_Typed):
    _kind = ""

    def __init__(self, name: str):
        self._name = str(name)

    @classmethod
    def get_by_name(cls, name):
        kind = cls._kind
        if kind != "font" and _now and str(name).casefold() not in {str(one).casefold() for one in _now[-1].all_of(kind)} and Gimp.kept(kind, str(name)) is None:
            return None
        return cls(name)

    @classmethod
    def new(cls, name):
        return cls(_now[-1].gimp.call(f"gimp-{cls._kind}-new", [str(name)]))

    def get_name(self):
        return self._name

    def get_id(self):
        return self._name

    def is_valid(self):
        return True

    def duplicate(self):
        return type(self)(_now[-1].gimp.call(f"gimp-{self._kind}-duplicate", [self._name]))

    def rename(self, name):
        self._name = str(_now[-1].gimp.call(f"gimp-{self._kind}-rename", [self._name, str(name)]) or name)
        return True

    def __eq__(self, other):
        return isinstance(other, Resource) and (other._kind, other._name) == (self._kind, self._name)

    def __hash__(self):
        return hash((self._kind, self._name))

    def __getattr__(self, name):
        found = _now[-1].word((f"gimp-{self._kind}",), name) if _now and not name.startswith("_") else ""
        if not found:
            raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")
        return lambda *args: _now[-1].told(found, self._name, *args)


_RESOURCES = {kind: type(Resource)(kind.capitalize(), (Resource,), {"_kind": kind, "_names": (f"gimp-{kind}",)}) for kind in _KINDS}


class Unit(metaclass=_Typed):
    _ALL = {0: ("pixels", "px", 0.0), 1: ("inches", "in", 1.0), 2: ("millimeters", "mm", 25.4), 3: ("points", "pt", 72.0), 4: ("picas", "pc", 6.0), 65536: ("percent", "%", 0.0)}
    PIXEL, INCH, MM, POINT, PICA, PERCENT = 0, 1, 2, 3, 4, 65536

    def __init__(self, number: int = 0):
        self.number = number
    pixel, inch, mm, point, pica, percent = (classmethod(lambda cls, n=n: cls(n)) for n in (0, 1, 2, 3, 4, 65536))

    @classmethod
    def get_by_id(cls, number):
        return cls(number)

    def get_id(self):
        return self.number

    def get_name(self):
        return self._ALL[self.number][0]

    def get_abbreviation(self):
        return self._ALL[self.number][1]
    get_symbol = get_abbreviation

    def get_factor(self):
        return self._ALL[self.number][2]

    def __eq__(self, other):
        return getattr(other, "number", other) == self.number

    def __hash__(self):
        return hash(self.number)


class Filter:

    def __init__(self, it: Kept):
        self._it = it

    @classmethod
    def new(cls, drawable, operation, name=""):
        return cls(_now[-1].gimp.call("gimp-drawable-filter-new", [drawable._it, str(operation), str(name or "")]))

    def get_config(self):
        return _OpConfig(self._it)

    def set_opacity(self, v):
        self._it.opacity = float(v)
        return True

    def get_opacity(self):
        return self._it.opacity

    def set_blend_mode(self, v):
        _now[-1].gimp.call("gimp-drawable-filter-set-blend-mode", [self._it, v])
        return True

    def set_visible(self, v):
        self._it.visible = bool(v)
        return True

    def get_visible(self):
        return self._it.visible

    def set_aux_input(self, name, drawable):
        self._it.values[str(name)] = drawable._it

    def get_name(self):
        return self._it.name

    def get_operation_name(self):
        return self._it.op

    def update(self):
        pass

    def is_valid(self):
        return True

    def delete(self):
        if self._it in _now[-1].waiting:
            _now[-1].waiting.remove(self._it)
        return True


class _OpConfig:
    def __init__(self, it: Kept):
        object.__setattr__(self, "_it", it)

    def set_property(self, name, value):
        self._it.values[str(name).replace("_", "-")] = _now[-1].into(value)

    def get_property(self, name):
        from core.skin_maker.scripts.gimp_filters import OPS
        name = str(name).replace("_", "-")
        return self._it.values.get(name, OPS[self._it.op if ":" in self._it.op else "gegl:" + self._it.op][1].get(name))
    props = property(lambda self: self)
    __getattr__, __setattr__ = lambda self, name: self.get_property(name), lambda self, name, value: self.set_property(name, value)


class Rectangle:
    def __init__(self, x=0, y=0, width=0, height=0):
        self.x, self.y, self.width, self.height = int(x), int(y), int(width), int(height)

    @classmethod
    def new(cls, x=0, y=0, width=0, height=0):
        return cls(x, y, width, height)

    def set(self, x, y, width, height):
        self.__init__(x, y, width, height)

    def dup(self):
        return Rectangle(self.x, self.y, self.width, self.height)

    def __iter__(self):
        return iter((self.x, self.y, self.width, self.height))


class Buffer:

    def __init__(self, it=None, px: Optional[np.ndarray] = None, x: int = 0, y: int = 0, form: str = ""):
        self._it, self.px, self._x, self._y, self._form = it, px, x, y, form

    @classmethod
    def new(cls, form, x, y, width, height):
        return cls(None, np.zeros((int(height), int(width), 4), np.float32), int(x), int(y), form=str(getattr(form, "text", form)))

    def texels(self) -> np.ndarray:
        return _now[-1].seen(self._it).px if self._it is not None else self.px

    def _size(self) -> tuple:
        return (self._it.width, self._it.height) if self._it is not None else self.px.shape[1::-1]

    def get_width(self):
        return self._size()[0]

    def get_height(self):
        return self._size()[1]

    def get_x(self):
        return self._x

    def get_y(self):
        return self._y

    def get_extent(self):
        return Rectangle(self._x, self._y, *self._size())

    def get_abyss(self):
        return self.get_extent()

    def get_format(self):
        return Form(self._form) if self._form else Form("R'G'B'A " + ("u8" if self._it is None or self._it.image.bits == 8 else "u16"))

    def get(self, rect=None, scale=1.0, form=None, abyss=0, *_a):
        rect = rect or self.get_extent()
        form, px, w, h = Form(form) if form else self.get_format(), self.texels(), *self._size()
        rows, columns = (np.arange(start, start + size) for start, size in ((rect.y - self._y, rect.height), (rect.x - self._x, rect.width)))
        inside = rect.width > 0 and rect.height > 0 and rows[0] >= 0 and columns[0] >= 0 and rows[-1] < h and columns[-1] < w
        if inside:
            got = px[rows[0]:rows[-1] + 1, columns[0]:columns[-1] + 1]
        elif int(abyss) == 2:
            got = px[rows % h][:, columns % w]
        else:
            got = px[np.clip(rows, 0, h - 1)][:, np.clip(columns, 0, w - 1)].copy()
            if int(abyss) != 1:
                got[(rows < 0) | (rows >= h)] = 0
                got[:, (columns < 0) | (columns >= w)] = 0
        if got.dtype == np.uint8 and got.ndim == 3 and scale == 1 and form.type is np.uint8 and not (form.light or form.times or form.gray):
            return np.ascontiguousarray(got[..., :form.parts]).tobytes()
        got = floats(got)
        if got.ndim == 2:
            form.light = form.light and not form.gray
            got = np.stack([got] * 3 + [np.ones_like(got)], -1)
        if scale != 1:
            got = floats(resized(whole(got, np.uint16), max(1, round(rect.width * scale)), max(1, round(rect.height * scale)), "linear"))
        return form.write(got).tobytes()

    def set(self, rect, form, data, *_a):
        rect = rect or self.get_extent()
        form = Form(form) if form else self.get_format()
        if self._it is not None and self._it.px.ndim == 2 and form.gray:
            form.light = False
        self.put(rect.x - self._x, rect.y - self._y, form.read(data, rect.width, rect.height))

    def put(self, x: int, y: int, px: np.ndarray) -> None:
        to = self.texels()
        h, w = to.shape[:2]
        x0, y0, x1, y1 = max(0, x), max(0, y), min(w, x + px.shape[1]), min(h, y + px.shape[0])
        if x1 <= x0 or y1 <= y0:
            return
        px = px[y0 - y:y1 - y, x0 - x:x1 - x]
        px = px[..., 0] if to.ndim == 2 else px
        to[y0:y1, x0:x1] = px if to.dtype == np.float32 else whole(px, to.dtype)
        if self._it is not None:
            if to.ndim == 3 and not getattr(self._it, "has_alpha", True):
                to[y0:y1, x0:x1, 3] = np.iinfo(to.dtype).max
            self._it.touched()

    def flush(self, *_a):
        pass

    def dup(self):
        return Buffer(None, floats(self.texels()).copy(), self._x, self._y)

    def copy(self, rect, abyss, to, to_rect=None, *_a):
        rect, to_rect = rect or self.get_extent(), to_rect or rect or self.get_extent()
        form = "R'G'B'A float"
        to.set(Rectangle(to_rect.x, to_rect.y, rect.width, rect.height), form, self.get(rect, 1.0, form, abyss))

    def clear(self, rect=None):
        rect = rect or self.get_extent()
        self.put(rect.x - self._x, rect.y - self._y, np.zeros((rect.height, rect.width, 4), np.float32))

    def set_color(self, rect, color):
        rect = rect or self.get_extent()
        self.put(rect.x - self._x, rect.y - self._y, np.broadcast_to(np.array(color.rgba, np.float32), (rect.height, rect.width, 4)))


class Node:

    def __init__(self, operation: str = "", **given):
        self.operation, self.values, self.inputs, self.children = operation, {}, {}, []
        for name, value in given.items():
            self.set_property(name, value)

    @classmethod
    def new(cls):
        return cls()

    def create_child(self, operation):
        made = Node(operation)
        self.children.append(made)
        return made

    def add_child(self, node):
        self.children.append(node)
        return node

    def remove_child(self, node):
        self.children.remove(node)
        return node

    def set_property(self, name, value):
        if name == "operation":
            self.operation = str(value)
        else:
            self.values[str(name).replace("_", "-")] = value

    def get_property(self, name):
        return self.operation if name == "operation" else self.values.get(str(name).replace("_", "-"))

    def get_operation(self):
        return self.operation

    def link(self, to):
        to.inputs["input"] = self
        return to

    def link_many(self, *to):
        for one, other in zip((self, *to), to):
            if other is not None:
                one.link(other)

    def connect_to(self, _output, to, pad):
        to.inputs[pad] = self
        return True

    def connect_from(self, pad, source, _output="output"):
        self.inputs[pad] = source
        return True
    connect = connect_from

    def disconnect(self, pad):
        return self.inputs.pop(pad, None) is not None

    def get_input_proxy(self, _name="input"):
        return self.__dict__.setdefault("_in", Node("gegl:nop"))

    def get_output_proxy(self, _name="output"):
        return self.__dict__.setdefault("_out", Node("gegl:nop"))

    def _name(self) -> str:
        return self.operation if ":" in self.operation else "gegl:" + self.operation

    def made(self, size: tuple) -> Layer:
        host, name = _now[-1], self._name()
        if not self.operation or name in ("gegl:nop", "gegl:cache"):
            source = self.__dict__.get("_out") if not self.operation else None
            found = (source or self).inputs.get("input")
            if found is None:
                raise ScriptError("A filter of the plug-in has nothing to work on.")
            return found.made(size)
        image = Image(World(host.gimp.world.cancelled), *size, 16)
        if name == "gegl:buffer-source":
            px = floats(self.values["buffer"].texels())
            return Layer(image, self.operation, whole(px if px.ndim == 3 else np.stack([px] * 3 + [np.ones_like(px)], -1), np.uint16))
        layer = self.inputs["input"].made(size) if "input" in self.inputs else Layer(image, self.operation, np.zeros((size[1], size[0], 4), np.uint16))
        given = {k: host.into(v) for k, v in self.values.items()}
        given.update({pad: one.made(size) for pad, one in self.inputs.items() if pad != "input"})
        run_op(host.gimp, layer, self.operation, given)
        return layer

    def process(self):
        if self._name() not in ("gegl:write-buffer", "gegl:buffer-sink"):
            if self.children:
                for one in self.children:
                    if one._name() in ("gegl:write-buffer", "gegl:buffer-sink"):
                        one.process()
                return
            raise ScriptError(f"The plug-in ends its filters with “{self.operation}”, which isn’t available here.")
        to = self.values["buffer"]
        to.put(0, 0, floats(self.inputs["input"].made(to._size()).px))

    def blit_buffer(self, buffer, roi=None, *_a):
        buffer.put(0, 0, floats(self.made(buffer._size()).px))


class GError(Exception):

    def __init__(self, message="", domain="", code=0):
        super().__init__(message)
        self.message, self.domain, self.code = str(message), domain, code

    @classmethod
    def new_literal(cls, domain, message="", code=0):
        return cls(message, domain, code)


class Value:

    def __init__(self, kind=None, value=None):
        self.kind, self.value = kind, value

    def init(self, kind):
        self.kind = kind

    def __getattr__(self, name):
        if name.startswith("get_"):
            return lambda: self.value
        if name.startswith("set_"):
            return lambda v: setattr(self, "value", v)
        raise AttributeError(name)


class Values(list):
    error = ""

    @classmethod
    def new(cls, _n=0):
        return cls()

    @classmethod
    def new_from_values(cls, values):
        return cls(getattr(v, "value", v) for v in values)

    def index(self, at):
        if not 0 <= at < len(self):
            raise ScriptError(f"The plug-in asks a procedure for result {at}, but it has only {len(self)}.")
        return self[at]

    def length(self):
        return len(self)

    def insert(self, at, value):
        value = getattr(value, "value", value)
        self.append(value) if at < 0 else super().insert(at, value)
        return self

    def append(self, value):
        super().append(getattr(value, "value", value))
        return self


class Property:

    def __init__(self, getter=None, setter=None, type=None, default=None, nick="", blurb="", flags=_READWRITE, minimum=None, maximum=None):
        self.get, self.put, self.type, self.default, self.nick, self.blurb, self.minimum, self.maximum, self.name = getter, setter, type, default, nick, blurb, minimum, maximum, ""

    def __call__(self, getter):
        self.get = getter
        return self
    getter = __call__

    def setter(self, put):
        self.put = put
        return self

    def __set_name__(self, _cls, name):
        self.name = name

    def __get__(self, obj, _cls=None):
        if obj is None:
            return self
        return self.get(obj) if self.get else obj.__dict__.get("_" + self.name, self.default)

    def __set__(self, obj, value):
        self.put(obj, value) if self.put else obj.__dict__.__setitem__("_" + self.name, value)


class GObjectBase(metaclass=_Typed):
    def __init__(self, *_a, **given):
        for name, value in given.items():
            setattr(self, name, value)

    def get_property(self, name):
        return getattr(self, name.replace("-", "_"))

    def set_property(self, name, value):
        setattr(self, name.replace("-", "_"), value)

    def connect(self, *_a):
        return 0
    props = property(lambda self: self)


class File:

    def __init__(self, path: str):
        self._path = os.path.abspath(str(path))

    @classmethod
    def new_for_path(cls, path):
        return cls(path)

    @classmethod
    def new_for_uri(cls, uri):
        from urllib.parse import unquote, urlparse
        found = unquote(urlparse(str(uri)).path)
        return cls(found.lstrip("/") if re.match(r"/[A-Za-z]:", found) else found)
    new_for_commandline_arg = parse_name = new_for_path

    def get_path(self):
        return self._path
    peek_path = get_parse_name = get_path

    def get_uri(self):
        import pathlib
        return pathlib.Path(self._path).as_uri()

    def get_basename(self):
        return os.path.basename(self._path)

    def get_parent(self):
        return File(os.path.dirname(self._path))

    def get_child(self, name):
        return File(os.path.join(self._path, name))

    def query_exists(self, *_a):
        return os.path.exists(self._path)

    def load_contents(self, *_a):
        with open(self._path, "rb") as f:
            return True, f.read(), ""

    def __fspath__(self):
        return self._path

    def __eq__(self, other):
        return isinstance(other, File) and os.path.normcase(other._path) == os.path.normcase(self._path)

    def __hash__(self):
        return hash(os.path.normcase(self._path))


class Choice:

    def __init__(self):
        self.all: list = []

    @classmethod
    def new(cls):
        return cls()

    def add(self, nick, number, label, _help=""):
        self.all.append((str(nick), number, label_of(label)))

    def get_id(self, nick):
        return next((number for name, number, _l in self.all if name == nick), 0)

    def get_label(self, nick):
        return next((label for name, _n, label in self.all if name == nick), "")

    def list_nicks(self):
        return [name for name, _n, _l in self.all]

    def is_valid(self, nick):
        return nick in self.list_nicks()

    def set_sensitive(self, *_a):
        pass


class Parasite:

    def __init__(self, name, flags=0, data=b""):
        self.name, self.flags, self.data = name, flags, data.encode("utf-8") if isinstance(data, str) else bytes(data)

    @classmethod
    def new(cls, name, flags, data):
        return cls(name, flags, data)

    def get_name(self):
        return self.name

    def get_flags(self):
        return self.flags

    def get_data(self):
        return self.data


class PlugIn(GObjectBase):

    def do_query_procedures(self):
        return []

    def do_init_procedures(self):
        return []

    def do_create_procedure(self, _name):
        return None

    def add_temp_procedure(self, procedure):
        pass
    remove_temp_procedure = add_menu_branch = set_translation_domain = set_help_domain = persistent_enable = persistent_process = extension_enable = add_temp_procedure

    @staticmethod
    def error_quark():
        return "gimp-plug-in"


class Wanted:

    def __init__(self, name: str, kind: str, nick="", blurb="", default=None, low=None, high=None, choices=(), extra=None):
        self.name, self.kind, self.nick, self.blurb, self.default, self.low, self.high, self.choices, self.extra = name.replace("_", "-"), kind, nick, blurb, default, low, high, choices, extra

    def setting(self) -> Optional[Setting]:
        label, key, tip = label_of(self.nick or self.name.replace("-", " ").capitalize()), self.name, re.sub(r"\s+", " ", str(self.blurb or "")).strip()
        if self.kind in ("int", "uint", "double"):
            low, high = (max(-1e9, min(1e9, v)) if isinstance(v, (int, float)) and not math.isnan(v) else d for v, d in ((self.low, 0), (self.high, 100)))
            form = float if self.kind == "double" else int
            return Setting(key, label, "float" if form is float else "int", form(self.default or 0), form(low), form(high), help=tip)
        if self.kind == "boolean":
            return Setting(key, label, "bool", bool(self.default), help=tip)
        if self.kind in ("choice", "enum", "unit"):
            return Setting(key, label, "choice", self.default, choices=tuple(self.choices), help=tip)
        if self.kind == "color":
            return Setting(key, label, "color", "#%02x%02x%02x" % tuple(min(255, max(0, round(v * 255))) for v in (self.default or GeglColor()).rgba[:3]), help=tip)
        if self.kind in _KINDS:
            return Setting(key, label, self.kind, getattr(self.default, "_name", None) or "", help=tip)
        if self.kind == "file":
            return Setting(key, label, "folder" if self.extra in (2, 3) else "file", self.default.get_path() if isinstance(self.default, File) else "", help=tip)
        if self.kind in ("layer", "drawable", "item", "channel", "path", "vectors", "text-layer", "group-layer"):
            return Setting(key, label, {"channel": "channel", "path": "path", "vectors": "path"}.get(self.kind, "layer"), "", help=tip)
        if self.kind == "string":
            return Setting(key, label, "lines" if "\n" in str(self.default or "") else "text", str(self.default or ""), help=tip)
        return None

    def value(self, v):
        if self.kind == "color":
            made = GeglColor()
            made.rgba = tuple(float(x) for x in Gimp.color(v))
            return made
        if self.kind in _KINDS:
            return _RESOURCES[self.kind](v) if v else self.start()
        if self.kind == "file":
            return File(v) if v else None
        if self.kind == "unit":
            return Unit(v)
        if isinstance(v, (Item, Image)):
            return _now[-1].out(v)
        return v

    def start(self):
        if self.default is None and self.kind in _KINDS and _now:
            return _RESOURCES[self.kind](_now[-1].gimp.ctx.get(self.kind) or "")
        return self.default.duplicate() if isinstance(self.default, GeglColor) else list(self.default) if isinstance(self.default, (list, tuple)) else self.default


class Config:

    def __init__(self, procedure):
        self.__dict__.update(_of=procedure, _values={one.name: one.start() for one in procedure.wanted})

    def get_property(self, name):
        name = str(name).replace("_", "-")
        if name not in self._values and name not in self._of.names():
            raise ScriptError(f"The plug-in asks for a setting that it doesn’t have (“{name}”).")
        return self._values.get(name)

    def set_property(self, name, value):
        self._values[str(name).replace("_", "-")] = getattr(value, "value", value) if isinstance(value, Value) else value
    set_core_object_array = set_color_array = set_property
    get_core_object_array = get_color_array = get_property

    def get_choice_id(self, name):
        one = next(one for one in self._of.wanted if one.name == name.replace("_", "-"))
        return one.extra.get_id(self.get_property(name))

    def find_property(self, name):
        return next((one for one in self._of.wanted if one.name == name.replace("_", "-")), None)

    def begin_run(self, *_a):
        return None
    end_run = begin_export = end_export = connect = reset = save_metadata = begin_run

    def index(self, at):
        return list(self._values.values())[at]

    def length(self):
        return len(self._values)
    props = property(lambda self: self)
    __getattr__, __setattr__ = lambda self, name: self.get_property(name) if not name.startswith("__") else object.__getattribute__(self, name), lambda self, name, value: self.set_property(name, value)


class Procedure(metaclass=_Typed):
    kind = "plain"

    def __init__(self, plugin=None, name="", *more, **_k):
        self.plugin, self.name, self.wanted, self.label, self.menus, self.about, self.author = plugin, str(name), [], "", [], "", ""
        self.function = next((one for one in more if callable(one) and not isinstance(one, type)), None)
        self.data = more[-1] if more and more[-1] is not self.function else None

    @classmethod
    def new(cls, *args, **named):
        return cls(*args, **named)

    def set_menu_label(self, text):
        self.label = str(text)

    def add_menu_path(self, text):
        self.menus.append(str(text))

    def set_documentation(self, blurb="", *_more):
        self.about = re.sub(r"\s+", " ", str(blurb or "")).strip()

    def set_attribution(self, author="", *_more):
        self.author = str(author or "").strip()

    def get_name(self):
        return self.name

    def get_menu_label(self):
        return self.label

    def get_plug_in(self):
        return self.plugin

    def new_return_values(self, status=3, error=None):
        made = Values([int(status)])
        made.error = str(getattr(error, "message", error) or "") if error is not None else ""
        return made

    def names(self):
        return {one.name for one in self.wanted}

    def create_config(self):
        return Config(self)

    def run(self, config=None):
        return self.function(self, config or Config(self), self.data) if self.kind == "plain" else self.call(1, *(config.get_property(n) for n in ("image", "drawables")), config)

    def call(self, mode, image, drawables, config):
        takes = _takes(self.function)
        return self.function(self, mode, image, *((len(drawables),) if takes == 7 else ()), drawables, config, self.data)

    def add_argument_from_property(self, of, name):
        found = getattr(type(of), name.replace("-", "_"), None)
        if isinstance(found, Property):
            kind, low, high, default = found.type, found.minimum, found.maximum, found.default
            nick, blurb = found.nick, found.blurb
        else:
            one = getattr(of, "__gproperties__", {})[name]
            (kind, nick, blurb), rest = one[:3], list(one[3:-1])
            low, high, default = rest if len(rest) == 3 else (None, None, rest[-1] if rest else None)
        kind = {int: "int", float: "double", bool: "boolean", str: "string"}.get(kind, kind)
        if isinstance(kind, type):
            kind = {"GeglColor": "color", "GimpRGB": "color", "File": "file"}.get(kind.__name__, getattr(kind, "_kind", "") or ("enum" if hasattr(kind, "_all") else "other"))
        choices = [(number, text.replace("_", " ").capitalize()) for text, number in found.type._all.items()] if kind == "enum" else ()
        self.wanted.append(Wanted(name, kind, nick, blurb, default, low, high, choices))
    add_aux_argument_from_property = add_argument_from_property

    def add_return_value_from_property(self, *_a):
        pass

    def __getattr__(self, name):
        found = re.fullmatch(r"add_(\w+?)(_aux)?_(argument|return_value)", name)
        if found:
            return lambda *args, **named: self._add(found[1].replace("_", "-"), *args, **named) if found[3] == "argument" else None
        if re.match(r"(set|add)_", name):
            return lambda *_a, **_k: None
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")

    def _add(self, kind: str, name, nick="", blurb="", *more):
        made = Wanted(name, kind, nick, blurb)
        if kind in ("int", "uint", "double"):
            made.low, made.high, made.default = more[:3]
        elif kind in ("boolean", "string"):
            made.default = more[0] if more else None
        elif kind == "choice":
            made.extra, made.default = more[:2]
            made.choices = [(nick_, label) for nick_, _number, label in made.extra.all]
        elif kind == "enum":
            made.default = int(more[1])
            made.choices = [(number, text.replace("_", " ").capitalize()) for text, number in more[0]._all.items()]
        elif kind == "color":
            made.default = more[1] if len(more) > 1 and isinstance(more[1], GeglColor) else None
        elif kind == "unit":
            made.default = getattr(more[2], "number", more[2]) if len(more) > 2 else 0
            made.choices = [(number, names[0].capitalize()) for number, names in Unit._ALL.items()]
        elif kind in _KINDS:
            made.default = more[1] if len(more) > 1 and isinstance(more[1], Resource) else None
        elif kind == "file":
            made.extra, made.default = (more[0] if more else 0), next((one for one in more if isinstance(one, File)), None)
        elif kind.endswith("-array"):
            made.default = next((one for one in more if isinstance(one, (list, tuple))), None)
        self.wanted.append(made)


class ImageProcedure(Procedure):
    kind = "image"


class LoadProcedure(Procedure):
    kind = "load"


class ExportProcedure(Procedure):
    kind = "export"


class _Command:

    def __init__(self, name: str):
        self.name = name
        found = PROCS.get(name)
        order = _ORDER.get(name)
        self.takes = order.split() if order else [one.name for one in found.args] if found else []
        self.wanted = []

    def names(self):
        return set(self.takes) | {name + "s" for name in self.takes}

    def get_name(self):
        return self.name

    def get_arguments(self):
        return [types.SimpleNamespace(name=name) for name in self.takes]

    def create_config(self):
        return Config(self)

    def run(self, config=None):
        values, host = dict(config._values if config else {}), _now[-1]
        named = {}
        for name, value in values.items():
            one = name if name in self.takes else next((other for other in (_NAMES.get(name), name.rstrip("s"), *(k for k, v in _NAMES.items() if v == name)) if other in self.takes), name)
            named[one] = value
        rest = [one for one in named if one not in self.takes]
        if rest and self.takes:
            print(f"[WARNING] skin_maker: {self.name} has no setting {rest}")
        if self.name in _ORDER:
            last = max((i for i, name in enumerate(self.takes) if name in named), default=-1)
            return host.results(self.name, [named.get(name) for name in self.takes[:last + 1]], {})
        return host.results(self.name, [], named) if self.takes else host.results(self.name, list(values.values()), {})


class Pdb:
    def lookup_procedure(self, name):
        host, name = _now[-1], str(name).replace("_", "-")
        if name in host.procedures:
            return host.procedures[name]
        if name not in PROCS and not host.gimp.knows(name):
            host.missing = name
            return None
        return _Command(name)

    def procedure_exists(self, name):
        name = str(name).replace("_", "-")
        return name in _now[-1].procedures or _now[-1].gimp.knows(name)

    def run_procedure(self, name, values=(), *_a):
        return _now[-1].results(str(name), [getattr(v, "value", v) if isinstance(v, Value) else v for v in values], {})
    run_procedure_array = run_procedure_argv = run_procedure

    def run_procedure_config(self, name, config):
        return _Command(str(name)).run(config)

    def query_procedures(self, *_a):
        return list(PROCS)

    def get_last_error(self):
        return ""

    def get_last_status(self):
        return 3


class OwnWindow(NeedsGimp):
    def __init__(self, *_a, **_k):
        super().__init__("This plug-in opens a window of its own that is made with GTK, which comes with GIMP.")


class _Easy:

    def __init__(self, *_a, **_k):
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: _Easy()

    def __iter__(self):
        return iter(())


class ProcedureDialog(_Easy):
    new = classmethod(lambda cls, *a, **k: cls())

    def run(self):
        return True


class _NoWindow(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name.isupper() or cls.__name__ in ("ResponseType", "Orientation", "Align", "Stock"):
            return 0
        return OwnWindow.stop


OwnWindow.stop = staticmethod(lambda *a, **k: (_ for _ in ()).throw(OwnWindow()))


class _Windows(types.ModuleType):

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name in ("init", "init_check", "set_locale"):
            return lambda *a, **k: True
        made = _NoWindow(name, (), {"__init__": lambda self, *a, **k: OwnWindow.stop(), "__init_subclass__": classmethod(lambda cls, **k: None)}) if name[:1].isupper() else OwnWindow.stop
        setattr(self, name, made)
        return made


def _takes(function: Callable) -> int:
    try:
        found = inspect.signature(function).parameters.values()
    except (TypeError, ValueError):
        return 0
    return 0 if any(one.kind in (one.VAR_POSITIONAL, one.VAR_KEYWORD) for one in found) else len(found)


class _Repository(types.ModuleType):

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        setattr(self, name, _Windows(name))
        return getattr(self, name)


class _GimpModule(types.ModuleType):

    def __getattr__(self, name):
        host = _now[-1] if _now else None
        word = "gimp-" + name.replace("_", "-")
        if name.startswith("__") or host is None or not host.gimp.knows(word):
            raise AttributeError(f"Gimp has no “{name}” here.")
        return lambda *args, **named: host.told(word, *args, **named)


class Host:

    def __init__(self, gimp: Gimp, path: str):
        gimp.newer = True
        self.gimp, self.path, self.scripts, self.procedures, self.waiting, self.missing = gimp, path, {}, {}, [], ""
        self.notes: dict = {}

    def into(self, v):
        if isinstance(v, (Thing, Filter)):
            return v._it
        if isinstance(v, GeglColor):
            return Color(v.rgba)
        if isinstance(v, Resource):
            return v._name
        if isinstance(v, File):
            return v.get_path()
        if isinstance(v, Unit):
            return v.number
        if isinstance(v, Value):
            return self.into(v.value)
        if isinstance(v, (list, tuple)):
            return [self.into(x) for x in v]
        return v

    def out(self, v, kind: str = ""):
        if isinstance(v, Image):
            return GimpImage(v)
        if isinstance(v, SelectionItem):
            return Selection(v)
        if isinstance(v, Mask):
            return LayerMask(v)
        if isinstance(v, Channel):
            return GimpChannel(v)
        if isinstance(v, Group):
            return GroupLayer(v)
        if isinstance(v, Layer):
            return (TextLayer if getattr(v, "text", None) else GimpLayer)(v)
        if isinstance(v, Path):
            return GimpPath(v)
        if isinstance(v, Kept):
            return Filter(v)
        if isinstance(v, Color):
            made = GeglColor()
            made.rgba = tuple(float(x) for x in v)
            return made
        if isinstance(v, Flag):
            return bool(v)
        if isinstance(v, str) and kind:
            return _RESOURCES[kind](v)
        if isinstance(v, (list, tuple)):
            return type(v)(self.out(x, kind) for x in v) if type(v) in (list, tuple) else [self.out(x, kind) for x in v]
        return v

    def seen(self, it):
        self.settle()
        return it

    def settle(self) -> None:
        while self.waiting:
            one = self.waiting.pop(0)
            if one.visible:
                one.run(self.gimp)

    def all_of(self, kind: str) -> list:
        return list(self.gimp.call(f"gimp-{kind}{'es' if kind == 'brush' else 's'}-get-list", [""]))

    def word(self, names: tuple, name: str) -> str:
        name = name.replace("_", "-")
        for first in names:
            if f"{first}-{name}" in PROCS:
                return f"{first}-{name}"
        return next((f"{first}-{name}" for first in names if self.gimp.knows(f"{first}-{name}")), "")

    def _call(self, name: str, args, named: dict):
        self.settle()
        found = re.search(r"-(font|brush|pattern|gradient|palette)e?s?(-get-list)?$", name) if "-get-" in name or "-new" in name else None
        return self.gimp.call(name, [self.into(a) for a in args], {k.replace("_", "-"): self.into(v) for k, v in named.items()}), found[1] if found else ""

    def ask(self, name: str, *args, **named):
        return self.out(*self._call(name, args, named))

    def told(self, name: str, *args, **named):
        got = self.ask(name, *args, **named)
        if got is None:
            return None if "-get-" in name else True
        if _TOLD.match(name):
            return (True, *(got if isinstance(got, tuple) else (got,)))
        return got

    def results(self, name: str, args: list, named: dict) -> Values:
        name = name.replace("_", "-")
        if name in self.procedures:
            return self.procedures[name].run(None)
        got = self.ask(name, *args, **named)
        return Values([3, *(got if isinstance(got, tuple) else () if got is None else (got,))])

    def modules(self) -> dict:
        _now[:] = [self]
        g, gimp = self.gimp, _GimpModule("Gimp")
        for name, (_before, numbers) in gimp_names.ENUMS.items():
            numbers = {k.replace("-", "_"): v for k, v in (gimp_names.FILLS_3 if name == "FillType" else numbers).items()}
            gimp.__dict__[name] = _Typed(name, (), {**numbers, "_all": {k: v for k, v in numbers.items() if not k[0].isdigit()}})
        gimp.__dict__.update({kind.capitalize(): one for kind, one in _RESOURCES.items()})
        gimp.__dict__.update(
            PlugIn=PlugIn, Procedure=Procedure, ImageProcedure=ImageProcedure, LoadProcedure=LoadProcedure, ExportProcedure=ExportProcedure, SaveProcedure=ExportProcedure, ThumbnailProcedure=LoadProcedure, VectorLoadProcedure=LoadProcedure,
            BatchProcedure=Procedure, ProcedureConfig=Config, Image=GimpImage, Item=GimpItem, Drawable=GimpDrawable, Layer=GimpLayer, TextLayer=TextLayer, GroupLayer=GroupLayer, Channel=GimpChannel, LayerMask=LayerMask,
            Selection=Selection, Path=GimpPath, Vectors=GimpPath, Display=Display, DrawableFilter=Filter, Resource=Resource, Unit=Unit, RGB=GimpRGB, Choice=Choice, Parasite=Parasite, ValueArray=Values, PlugInError=types.SimpleNamespace(quark=lambda: ""),
            MAJOR_VERSION=3, MINOR_VERSION=0, MICRO_VERSION=4, VERSION="3.0.4", PARASITE_PERSISTENT=1, PARASITE_UNDOABLE=2, CHECK_SIZE_SM=4, MIN_IMAGE_SIZE=1, MAX_IMAGE_SIZE=524288, version=lambda: "3.0.4",
            main=self._main, quit=self._quit, get_pdb=Pdb, message=self._say, get_images=lambda: [self.out(one) for one in list(g.world.images.values())], list_images=lambda: [self.out(one) for one in list(g.world.images.values())],
            progress_init=lambda text="": g.progress(0, str(text or "")) or True, progress_update=lambda share: g.progress(float(share)) or True, progress_set_text=lambda text: True, progress_pulse=lambda: True, progress_end=lambda: True,
            progress_init_printf=lambda text="": True, displays_flush=lambda: g.world.look(), displays_reconnect=lambda *a: True, file_load=self._load, file_save=self._save, file_load_layer=lambda _m, image, file: self._load_layers(image, file)[0],
            file_load_layers=lambda _m, image, file: self._load_layers(image, file), directory=lambda: g.folder, directory_file=lambda *names: File(os.path.join(g.folder, *(n for n in names if n))), data_directory=lambda: g.folder,
            plug_in_directory=lambda: g.folder, user_directory=lambda *a: os.path.expanduser("~"), temp_directory=tempfile.gettempdir, temp_file=self._temp_file, locale_directory=lambda: g.folder, get_progname=lambda: "gimp-3.0",
            get_parasite=self.notes.get, attach_parasite=lambda one: self.notes.__setitem__(one.name, one) or True, detach_parasite=lambda name: self.notes.pop(name, None) is None or True, get_parasite_list=lambda: list(self.notes),
            color_parse_css=GeglColor, color_parse_name=GeglColor, color_parse_hex=GeglColor, default_display=lambda: None, get_color_configuration=lambda: None, context_get_resource=lambda kind: None, edit_paste=self._paste,
            **{f"{kind}{'es' if kind == 'brush' else 's'}_get_list": (lambda text="", k=kind: [_RESOURCES[k](name) for name in self.gimp.call(f"gimp-{k}{'es' if k == 'brush' else 's'}-get-list", [text or ""])]) for kind in _KINDS})
        ui = _Windows("GimpUi")
        ui.__dict__.update(init=lambda *a: True, ProcedureDialog=ProcedureDialog, ExportProcedureDialog=ProcedureDialog, SaveProcedureDialog=ProcedureDialog, VectorLoadProcedureDialog=ProcedureDialog, ProcedureConfigDialog=ProcedureDialog,
                           ColorAreaType=types.SimpleNamespace(FLAT=0, SMALL_CHECKS=1, LARGE_CHECKS=2), dialogs_show_help_button=lambda *a: None, export_image=lambda image, *a: (1, image), window_set_transient=lambda *a: None,
                           ExportReturn=types.SimpleNamespace(CANCEL=0, IGNORE=1, EXPORT=2))
        gegl = types.ModuleType("Gegl")
        gegl.__dict__.update(Color=GeglColor, Rectangle=Rectangle, Buffer=Buffer, Node=Node, init=lambda *a: None, exit=lambda: None, AbyssPolicy=types.SimpleNamespace(NONE=0, CLAMP=1, LOOP=2, BLACK=3, WHITE=4), AUTO_ROWSTRIDE=0,
                             format=Form, MAJOR_VERSION=0, SamplerType=types.SimpleNamespace(NEAREST=0, LINEAR=1, CUBIC=2, NOHALO=3, LOHALO=4), list_operations=lambda: sorted(_operations()), has_operation=lambda name: name in _operations(),
                             AccessMode=types.SimpleNamespace(READ=1, WRITE=2, READWRITE=3), BlitFlags=types.SimpleNamespace(DEFAULT=0, CACHE=1, DIRTY=2), config=lambda: types.SimpleNamespace(props=types.SimpleNamespace(), set_property=lambda *a: None, get_property=lambda *a: None))
        gobject = types.ModuleType("GObject")
        gobject.__dict__.update(Property=Property, property=Property, Value=Value, Object=GObjectBase, GObject=GObjectBase, ParamFlags=types.SimpleNamespace(READABLE=1, WRITABLE=2, READWRITE=3, CONSTRUCT=4, DEFAULT=0), type_register=lambda *a: None,
                                PARAM_READWRITE=3, PARAM_READABLE=1, SignalFlags=types.SimpleNamespace(RUN_FIRST=1, RUN_LAST=2), type_name=lambda kind: getattr(kind, "__name__", str(kind)), signal_new=lambda *a: 0, idle_add=self._at_once,
                                **{f"TYPE_{name}": kind for name, kind in (("INT", int), ("UINT", int), ("INT64", int), ("UINT64", int), ("LONG", int), ("UCHAR", int), ("CHAR", int), ("DOUBLE", float), ("FLOAT", float), ("BOOLEAN", bool), ("STRING", str),
                                                                           ("STRV", list), ("OBJECT", object), ("PYOBJECT", object), ("NONE", None), ("BYTES", bytes), ("ENUM", int))})
        glib = types.ModuleType("GLib")
        glib.__dict__.update(Error=GError, GError=GError, Bytes=Bytes, MAXINT=2 ** 31 - 1, MAXINT32=2 ** 31 - 1, MININT=-2 ** 31, MININT32=-2 ** 31, MAXUINT=2 ** 32 - 1, MAXUINT32=2 ** 32 - 1, MAXDOUBLE=1.7976931348623157e308, MAXFLOAT=3.4e38, MINDOUBLE=2.2e-308,
                             MAXINT64=2 ** 63 - 1, MAXUINT64=2 ** 64 - 1, PRIORITY_DEFAULT=0, dgettext=lambda _d, text: text, gettext=lambda text: text, dpgettext2=lambda _d, _c, text: text, dngettext=lambda _d, one, many, n: one if n == 1 else many,
                             get_home_dir=lambda: os.path.expanduser("~"), get_tmp_dir=tempfile.gettempdir, get_user_data_dir=lambda: g.folder, get_user_config_dir=lambda: g.folder, get_user_cache_dir=tempfile.gettempdir, quark_from_string=lambda text: text,
                             quark_to_string=str, markup_escape_text=lambda text, *a: str(text), filename_display_name=str, path_get_basename=os.path.basename, path_get_dirname=os.path.dirname, build_filenamev=lambda parts: os.path.join(*parts),
                             idle_add=self._at_once, timeout_add=lambda *a: 0, source_remove=lambda *a: True, get_monotonic_time=lambda: int(__import__("time").monotonic() * 1e6), random_int=lambda: int(np.random.randint(0, 2 ** 31)),
                             random_double=lambda: float(np.random.random()), random_int_range=lambda a, b: int(np.random.randint(a, b)), log_set_handler=lambda *a: 0, set_prgname=lambda *a: None, get_prgname=lambda: "gimp")
        gio = types.ModuleType("Gio")
        gio.__dict__.update(File=File, FileCreateFlags=types.SimpleNamespace(NONE=0, REPLACE_DESTINATION=2), FileQueryInfoFlags=types.SimpleNamespace(NONE=0), FileType=types.SimpleNamespace(UNKNOWN=0, REGULAR=1, DIRECTORY=2), file_new_for_path=File, Cancellable=_Easy)
        babl = types.ModuleType("Babl")
        babl.__dict__.update(format=Form, init=lambda: None, format_get_encoding=lambda form: form.text, get_name=lambda form: form.text, format_get_bytes_per_pixel=lambda form: form.bytes, format_get_n_components=lambda form: form.parts,
                             format_has_alpha=lambda form: form.alpha, format_with_space=lambda form, _space=None: Form(form), space=lambda *_a: None)
        repository = _Repository("gi.repository")
        repository.__dict__.update(Gimp=gimp, GimpUi=ui, Gegl=gegl, GObject=gobject, GLib=glib, Gio=gio, Babl=babl)
        gi = types.ModuleType("gi")
        gi.__dict__.update(repository=repository, require_version=lambda *a: None, require_versions=lambda *a: None, require_foreign=lambda *a: None, version_info=(3, 50, 0), __version__="3.50.0",
                           types=types.SimpleNamespace(GObjectMeta=_Typed))
        return {"gi": gi, "gi.repository": repository, **{f"gi.repository.{name}": one for name, one in repository.__dict__.items() if isinstance(one, types.ModuleType)}}

    def _say(self, text):
        self.gimp.said.append(str(text))
        return True

    @staticmethod
    def _quit(*_a):
        raise SystemExit()

    @staticmethod
    def _at_once(function, *args):
        function(*args)
        return 0

    @staticmethod
    def _temp_file(ending="tmp"):
        number, path = tempfile.mkstemp("." + str(ending or "tmp"))
        os.close(number)
        return File(path)

    def _load(self, _mode, file):
        return self.out(self.gimp.call("gimp-file-load", [file.get_path()]))

    def _save(self, _mode, image, file, *_options):
        if not isinstance(file, File):
            file = next(one for one in _options if isinstance(one, File))
        self.settle()
        self.gimp.call("gimp-file-save", [1, image._it, file.get_path()])
        return True

    def _load_layers(self, image, file) -> list:
        made = self.gimp.call("gimp-file-load-layer", [1, image._it, file.get_path()])
        return [self.out(one) for one in (made if isinstance(made, list) else [made])]

    def _paste(self, drawable, into=False):
        found = self.ask("gimp-edit-paste", drawable, bool(into))
        return found if isinstance(found, list) else [found]

    def _main(self, kind, *_argv):
        plugin = kind()
        for name in [*(plugin.do_query_procedures() or ()), *(plugin.do_init_procedures() or ())]:
            made = plugin.do_create_procedure(name)
            if isinstance(made, Procedure):
                self.procedures[made.name] = made
        menu = [one for one in self.procedures.values() if one.label or one.menus]
        for one in menu or self.procedures.values():
            if one.function is not None:
                self._note(one)

    def _note(self, one: Procedure) -> None:
        asked = []
        for wanted in one.wanted:
            first = one.kind == "plain" and wanted.kind in ("image", "drawable", "layer", "run-mode") and not any(w.kind == wanted.kind for w, _s in asked)
            setting = None if first or wanted.name == "run-mode" else wanted.setting()
            asked.append((wanted, setting))
        needs = one.kind in ("image", "export") or any(w.kind in ("image", "drawable") for w, _s in asked)
        settings = [s for _w, s in asked if s is not None]
        if one.kind == "load":
            settings.insert(0, Setting("-file", "File", "file", ""))
        script = Script(one.name, label_of(one.label or one.name), menu_of(one.menus[0] if one.menus else ""), one.about, one.author, settings, needs)
        script.run = lambda run: self._run(one, asked, run)
        self.scripts[script.name] = script

    def _run(self, one: Procedure, asked: list, run: Run) -> None:
        _now[:] = [self]
        image, drawable = self.out(run.image) if run.image else None, self.out(run.drawable) if run.drawable else None
        drawables = [drawable] if drawable is not None else []
        config = Config(one)
        for wanted, setting in asked:
            if setting is not None:
                config.set_property(wanted.name, wanted.value(run.values.get(setting.key, setting.default)))
            elif one.kind == "plain" and wanted.kind in ("image", "drawable", "layer"):
                config.set_property(wanted.name, image if wanted.kind == "image" else drawable)
            elif wanted.name == "run-mode":
                config.set_property(wanted.name, 1)
            elif wanted.kind == "core-object-array" and wanted.default is None:
                config.set_property(wanted.name, drawables)

        def call(mode: int):
            if one.kind == "image":
                return one.call(mode, image, drawables, config)
            if one.kind == "load":
                file = File(run.values.get("-file") or run.ask("file", title=one.label, save=False) or self._quit())
                return one.function(one, mode, file, *((None, 0) if _takes(one.function) != 5 else ()), config, one.data)
            if one.kind == "export":
                file = File(run.ask("save", title=one.label) or self._quit())
                more = (None, None) if _takes(one.function) == 8 else (None,)
                return one.function(one, mode, image, file, *more, config, one.data)
            return one.function(one, config, one.data)
        try:
            try:
                got = call(0)
            except OwnWindow:
                got = call(1)
            self.settle()
        except GError as e:
            raise self._at(ScriptError(e.message or "The plug-in stopped."), e) from e
        except (AttributeError, TypeError) as e:
            if self.missing and "None" in str(e):
                raise self._at(Missing(f"The script uses “{self.missing}” of GIMP, which isn’t available here."), e) from e
            raise
        got = got[0] if isinstance(got, tuple) and got and isinstance(got[0], Values) else got
        if isinstance(got, Values) and got and got[0] in (0, 1):
            raise ScriptError(got.error or "The plug-in says that it didn’t work.")
        if one.kind == "load" and isinstance(got, Values):
            for made in got[1:]:
                if isinstance(made, GimpImage):
                    self.gimp.show(made._it)

    def _at(self, error: ScriptError, came: BaseException) -> ScriptError:
        line = gimp_python._line(came, self.path)
        if line:
            error.at = line
        return error


def _operations() -> dict:
    from core.skin_maker.scripts.gimp_filters import OPS
    return OPS
