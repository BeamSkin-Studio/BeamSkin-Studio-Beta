from __future__ import annotations

import builtins
import math
import os
import re
import sys
import threading
import traceback
import types
from contextlib import contextmanager
from typing import Callable, Optional

import numpy as np

from core.skin_maker import depth
from core.skin_maker.scripts import gimp_names, old_python
from core.skin_maker.scripts.common import Run, Script, Setting, key_of, label_of, menu_of
from core.skin_maker.scripts.gimp import PROCS, Array, Color, Flag, Gimp, SelectionItem, gimp_for
from core.skin_maker.scripts.raster import Channel, Group, Image, Item, Layer, Mask, NeedsGimp, Path, ScriptError, Stopped, World
from core.skin_maker.work import set_interrupt

_ONE = threading.Lock()
_KINDS = "INT8 INT16 INT32 INT FLOAT STRING VALUE COLOR COLOUR REGION DISPLAY IMAGE LAYER CHANNEL DRAWABLE VECTORS TOGGLE BOOL BOOLEAN SLIDER SPINNER ADJUSTMENT FONT FILE BRUSH PATTERN GRADIENT RADIO TEXT " \
         "PALETTE FILENAME DIRNAME OPTION ITEM CUSTOM INT8ARRAY INT16ARRAY INT32ARRAY INTARRAY FLOATARRAY STRINGARRAY".split()


def _source(path: str) -> str:
    with open(path, "rb") as f:
        data = f.read()
    coded = re.search(rb"coding[:=]\s*([-\w.]+)", b"\n".join(data.splitlines()[:2]))
    for form in ("utf-8-sig", coded[1].decode() if coded else "utf-8", "latin-1"):
        try:
            return data.decode(form)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("latin-1")


class RGB:

    def __init__(self, r=0, g=0, b=0, a=255):
        if isinstance(r, RGB):
            self.r, self.g, self.b, self.a = r.r, r.g, r.b, r.a
            return
        if isinstance(r, str):
            r, g, b, a = (v * 255 for v in Gimp.color(r))
            r, g, b, a = (int(round(v)) for v in (r, g, b, a))
        elif isinstance(r, (tuple, list)):
            r, g, b, a = (*r, 255)[:4]
        self.r, self.g, self.b, self.a = (min(1.0, max(0.0, v if isinstance(v, float) else v / 255)) for v in (r, g, b, a))

    def rgba4(self) -> tuple:
        return self.r, self.g, self.b, self.a

    def _whole(self) -> tuple:
        return tuple(int(round(v * 255)) for v in self.rgba4())
    red, green, blue, alpha = (property(lambda self, i=i: self._whole()[i]) for i in range(4))

    def __getitem__(self, at):
        return self._whole()[at]

    def __len__(self):
        return 4

    def __iter__(self):
        return iter(self._whole())

    def __eq__(self, other):
        return isinstance(other, (RGB, tuple, list)) and tuple(other)[:3] == self._whole()[:3]

    __hash__ = None

    def __repr__(self):
        return "RGB ({}, {}, {}, {})".format(*self._whole())

    def _with(self, other, work) -> "RGB":
        other = other if isinstance(other, RGB) else RGB(*((other,) * 3 if isinstance(other, (int, float)) else other))
        return RGB(*(min(1.0, max(0.0, float(work(x, y)))) for x, y in zip(self.rgba4()[:3], other.rgba4()[:3])), self.a)

    def __add__(self, other):
        return self._with(other, lambda x, y: x + y)

    def __sub__(self, other):
        return self._with(other, lambda x, y: x - y)

    def __mul__(self, by):
        return RGB(*(min(1.0, v * float(by)) for v in self.rgba4()[:3]), self.a)
    add, subtract, multiply, __truediv__ = __add__, __sub__, __mul__, lambda self, by: self * (1 / by)

    def set(self, r=None, g=None, b=None, a=None):
        now = list(self.rgba4())
        for i, v in enumerate((r, g, b, a)):
            if v is not None:
                now[i] = v if isinstance(v, float) else v / 255
        self.r, self.g, self.b, self.a = now

    def set_alpha(self, a):
        self.a = a if isinstance(a, float) else a / 255

    def parse_name(self, name):
        self.__init__(str(name))
    parse_hex = parse_css = parse_name

    def luminance(self):
        return 0.2126 * self.r + 0.7152 * self.g + 0.0722 * self.b

    def intensity(self):
        return self.luminance()

    def to_hsv(self):
        import colorsys
        return HSV(*colorsys.rgb_to_hsv(self.r, self.g, self.b), self.a)

    def to_hsl(self):
        import colorsys
        h, l, s = colorsys.rgb_to_hls(self.r, self.g, self.b)
        return HSL(h, s, l, self.a)

    def gamma(self, by):
        self.r, self.g, self.b = (v ** (1 / by) for v in (self.r, self.g, self.b))

    def clamp(self):
        pass


class HSV:
    _form = ("h", "s", "v")

    def __init__(self, h=0.0, s=0.0, v=0.0, a=1.0):
        self.h, self.s, self.v, self.a = (x / (360 if i == 0 else 100 if i < 3 else 255) if isinstance(x, int) else x for i, x in enumerate((h, s, v, a)))

    def __iter__(self):
        return iter((int(round(self.h * 360)), int(round(self.s * 100)), int(round(self.v * 100)), int(round(self.a * 255))))

    def __getitem__(self, at):
        return tuple(self)[at]

    def __len__(self):
        return 4

    def to_rgb(self):
        import colorsys
        return RGB(*(float(x) for x in colorsys.hsv_to_rgb(self.h % 1, self.s, self.v)), float(self.a))


class HSL(HSV):
    l = property(lambda self: self.v, lambda self, new: setattr(self, "v", new))

    def to_rgb(self):
        import colorsys
        return RGB(*(float(x) for x in colorsys.hls_to_rgb(self.h % 1, self.v, self.s)), float(self.a))


def _asked(name: str, back: Callable = lambda v: v) -> property:
    def get(self):
        return back(self._host.ask(name, self))

    def put(self, v):
        first, _, rest = name.partition("-get-")
        self._host.ask(f"{first}-set-{rest}" if rest else name.replace("-is-", "-set-"), self, v)
    return property(get, put)


class Thing:
    _names: tuple = ()

    def __init__(self, host, it):
        object.__setattr__(self, "_host", host)
        object.__setattr__(self, "_it", it)

    def __eq__(self, other):
        return isinstance(other, Thing) and other._it is self._it

    def __ne__(self, other):
        return not self == other

    def __hash__(self):
        return hash(id(self._it))

    def __repr__(self):
        return f"<gimp.{type(self).__name__} '{getattr(self._it, 'name', '')}'>"

    ID = property(lambda self: self._it.id)

    def __getattr__(self, name: str):
        if name.startswith("_"):
            raise AttributeError(name)
        for first in self._names:
            for word in (f"{first}-{name}", f"{first}-get-{name}"):
                word = word.replace("_", "-")
                if word in PROCS:
                    if "-get-" in word and "get_" not in name and len(PROCS[word].args) == 1:
                        return self._host.ask(word, self)
                    return lambda *args, w=word, **named: self._host.ask(w, self, *args, **named)
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")


class PyImage(Thing):
    _names = ("gimp-image", "gimp-image-undo", "gimp-selection")
    width, height = property(lambda self: self._it.width), property(lambda self: self._it.height)
    base_type, name, resolution = _asked("gimp-image-base-type"), property(lambda self: self._it.name), _asked("gimp-image-get-resolution", tuple)
    filename = property(lambda self: self._host.ask("gimp-image-get-filename", self) or None, lambda self, v: self._host.ask("gimp-image-set-filename", self, v))
    uri, dirty, unit, tattoo_state = filename, property(lambda self: True), property(lambda self: 0, lambda self, v: None), property(lambda self: 0)
    active_layer, active_channel, active_vectors = _asked("gimp-image-get-active-layer"), _asked("gimp-image-get-active-channel"), _asked("gimp-image-get-active-vectors")
    active_drawable, selection, floating_selection = _asked("gimp-image-get-active-drawable"), _asked("gimp-image-get-selection"), _asked("gimp-image-get-floating-sel")
    layers = property(lambda self: [self._host.out(one) for one in self._it.root])
    channels = property(lambda self: [self._host.out(one) for one in self._it.channels])
    vectors = property(lambda self: [self._host.out(one) for one in self._it.paths])
    colormap = cmap = property(lambda self: "")

    def add_layer(self, layer, position=-1):
        self._host.ask("gimp-image-insert-layer", self, layer, None, position)

    def insert_layer(self, layer, parent=None, position=-1):
        self._host.ask("gimp-image-insert-layer", self, layer, parent, position)

    def merge_visible_layers(self, how=1):
        return self._host.ask("gimp-image-merge-visible-layers", self, how)

    def undo_group_start(self, *_a):
        pass
    undo_group_end = undo_freeze = undo_thaw = enable_undo = disable_undo = clean_all = free_shadow = undo_group_start

    def duplicate(self):
        return self._host.ask("gimp-image-duplicate", self)

    def resize(self, width, height, x=0, y=0):
        self._host.ask("gimp-image-resize", self, width, height, x, y)

    def parasite_find(self, _name):
        return None

    def parasite_list(self):
        return ()
    parasite_attach = attach_new_parasite = parasite_detach = undo_group_start


class PyItem(Thing):
    _names = ("gimp-item", "gimp-drawable")
    name = property(lambda self: self._it.name, lambda self, v: self._host.ask("gimp-item-set-name", self, v))
    visible = property(lambda self: bool(self._it.visible), lambda self, v: self._host.ask("gimp-item-set-visible", self, bool(v)))
    linked = property(lambda self: bool(self._it.linked), lambda self, v: setattr(self._it, "linked", bool(v)))
    tattoo = property(lambda self: self._it.id, lambda self, v: None)
    image = property(lambda self: self._host.out(self._it.image))
    parent = property(lambda self: self._host.out(self._it.parent) if self._it.parent is not None else None)

    def parasite_find(self, name):
        return self._it.notes.get(name)

    def parasite_list(self):
        return tuple(self._it.notes)

    def parasite_attach(self, one):
        self._it.notes[one.name] = one

    def attach_new_parasite(self, name, flags, data):
        self._it.notes[name] = Parasite(name, flags, data)

    def parasite_detach(self, name):
        self._it.notes.pop(name, None)


class PyDrawable(PyItem):
    width, height = property(lambda self: self._it.width), property(lambda self: self._it.height)
    bpp, type, type_with_alpha = _asked("gimp-drawable-bpp"), _asked("gimp-drawable-type"), _asked("gimp-drawable-type-with-alpha")
    has_alpha, is_rgb, is_gray, is_indexed = (_asked(f"gimp-drawable-{name}", bool) for name in ("has-alpha", "is-rgb", "is-gray", "is-indexed"))
    offsets = property(lambda self: (self._it.x, self._it.y))
    mask_bounds = property(lambda self: tuple(self._host.ask("gimp-drawable-mask-bounds", self)[1:]))
    mask_intersect = property(lambda self: self._host.ask("gimp-drawable-mask-intersect", self)[1:])
    is_layer, is_channel, is_layer_mask = (property(lambda self, k=k: isinstance(self._it, k)) for k in ((Layer, Group), Channel, Mask))
    children = property(lambda self: [self._host.out(one) for one in getattr(self._it, "children", ())])

    def flush(self):
        pass

    def update(self, *_a):
        pass
    merge_shadow = free_shadow = update

    def fill(self, how=0):
        self._host.ask("gimp-drawable-fill", self, how)

    def get_pixel(self, x, y=None):
        x, y = x if y is None else (x, y)
        found = self._host.ask("gimp-drawable-get-pixel", self, x, y)
        return tuple(found[-1] if isinstance(found, tuple) and found and isinstance(found[-1], (list, tuple)) else found)

    def set_pixel(self, x, y, values=None):
        (x, y), values = (x, y) if values is None else ((x, y), values)
        self._host.ask("gimp-drawable-set-pixel", self, x, y, _numbers(values))

    def get_pixel_rgn(self, x, y, width, height, dirty=True, shadow=False):
        return PixelRgn(self, x, y, width, height)

    def get_tile(self, _shadow, row, column):
        return Tile(self, row, column)

    def get_tile2(self, _shadow, x, y):
        return Tile(self, y // 64, x // 64)

    def get_data(self, _form=""):
        return _as_text(_planes(self._it, self._it.px))


class PyLayer(PyDrawable):
    _names = ("gimp-layer", "gimp-drawable", "gimp-item")
    opacity = property(lambda self: self._it.opacity * 100, lambda self, v: self._host.ask("gimp-layer-set-opacity", self, v))
    mode = _asked("gimp-layer-get-mode")
    lock_alpha = preserve_trans = property(lambda self: bool(self._it.lock_alpha), lambda self, v: setattr(self._it, "lock_alpha", bool(v)))
    mask = property(lambda self: self._host.out(self._it.mask) if self._it.mask is not None else None)
    apply_mask = property(lambda self: bool(self._it.mask_on), lambda self, v: setattr(self._it, "mask_on", bool(v)))
    edit_mask = show_mask = property(lambda self: False, lambda self, v: None)
    is_floating_sel = property(lambda self: self._it.image.floating is self._it)
    layers = PyDrawable.children

    def copy(self, add_alpha=False):
        return self._host.ask("gimp-layer-copy", self, add_alpha)

    def remove_mask(self, mode=0):
        self._host.ask("gimp-layer-remove-mask", self, mode)


class PyChannel(PyDrawable):
    _names = ("gimp-channel", "gimp-drawable", "gimp-item")
    opacity = property(lambda self: getattr(self._it, "opacity", 1) * 100, lambda self, v: setattr(self._it, "opacity", v / 100))
    color = colour = _asked("gimp-channel-get-color")
    layer = property(lambda self: self._host.out(self._it.layer))
    show_masked = property(lambda self: False, lambda self, v: None)

    def copy(self):
        return self._host.ask("gimp-channel-copy", self)


class PyPath(PyItem):
    _names = ("gimp-vectors", "gimp-item")
    strokes = property(lambda self: [PyStroke(self, number) for number in self._it.strokes])

    def remove_stroke(self, stroke):
        self._it.strokes.pop(getattr(stroke, "ID", stroke), None)

    def to_selection(self, op=2, antialias=True, feather=False, rx=0, ry=0):
        self._host.ask("gimp-vectors-to-selection", self, op, antialias, feather, rx, ry)


class PyStroke:

    def __init__(self, path, points=(), closed=False):
        self._path = path
        self.ID = points if isinstance(points, int) else path._it.add([tuple(points[i:i + 6]) for i in range(0, len(points), 6)], closed)
    type, vectors = 0, property(lambda self: self._path)

    @property
    def points(self):
        points, closed = self._path._it.strokes[self.ID]
        return [v for p in points for v in p], closed
    control_points = property(lambda self: self.points[0])
    closed = property(lambda self: self.points[1])

    def __getattr__(self, name):
        word = f"gimp-vectors-stroke-{name}".replace("_", "-")
        if name.startswith("_") or word not in PROCS:
            raise AttributeError(name)
        return lambda *args: self._path._host.ask(word, self._path, self.ID, *args)

    def conicto(self, x0, y0, x1, y1):
        self._path._host.ask("gimp-vectors-bezier-stroke-conicto", self._path, self.ID, x0, y0, x1, y1)

    def cubicto(self, *at):
        self._path._host.ask("gimp-vectors-bezier-stroke-cubicto", self._path, self.ID, *at)

    def lineto(self, x, y):
        self._path._host.ask("gimp-vectors-bezier-stroke-lineto", self._path, self.ID, x, y)


class Parasite:
    def __init__(self, name, flags=0, data=""):
        self.name, self.flags, self.data = name, flags, data


def _numbers(v) -> list:
    return [ord(c) for c in v] if isinstance(v, str) else [int(x) for x in v]


def _planes(it, px: np.ndarray) -> np.ndarray:
    px = depth.as_bytes(px)
    if px.ndim == 2:
        return px[..., None]
    gray = it.image.mode == "gray"
    return px[..., ([0] if gray else [0, 1, 2]) + ([3] if it.has_alpha else [])]


def _as_text(px: np.ndarray) -> str:
    return np.ascontiguousarray(px).tobytes().decode("latin-1")


class PixelRgn:

    def __init__(self, drawable, x, y, w, h):
        self._of, self._it = drawable, drawable._it
        self.x, self.y, self.w, self.h = (int(v) for v in (x, y, w, h))
        self.drawable, self.bpp, self.dirty, self.shadow = drawable, _planes(self._it, self._it.px[:1, :1]).shape[-1], True, False
        self.rowstride = self.w * self.bpp

    def resize(self, x, y, w, h):
        self.x, self.y, self.w, self.h = int(x), int(y), int(w), int(h)

    def _spot(self, at) -> tuple:
        if not isinstance(at, tuple):
            at = (at, slice(None))
        out = []
        for one, start, size in zip(at, (self.x, self.y), (self.w, self.h)):
            if isinstance(one, slice):
                out.append(slice(start if one.start is None else int(one.start), start + size if one.stop is None else int(one.stop)))
            else:
                out.append(slice(int(one), int(one) + 1))
        return out[1], out[0]

    def __getitem__(self, at):
        return _as_text(_planes(self._it, self._it.px[self._spot(at)]))

    def __setitem__(self, at, values):
        _put(self._it, self._spot(at), values)


def _put(it, spot: tuple, values) -> None:
    data = np.frombuffer(values.encode("latin-1") if isinstance(values, str) else bytes(values), np.uint8)
    there = it.px[spot]
    shown = _planes(it, there[:1, :1]).shape[-1]
    if data.size == shown and there.shape[0] * there.shape[1] > 1:
        data = np.tile(data, there.shape[0] * there.shape[1])
    data = depth.with_bits(data.reshape(*there.shape[:2], shown), it.image.bits)
    if it.px.ndim == 2:
        it.px[spot] = data[..., 0]
    else:
        colors = 1 if it.image.mode == "gray" else 3
        there[..., :3] = data[..., :colors]
        if it.has_alpha:
            there[..., 3] = data[..., colors]
    it.touched()


class Tile:

    def __init__(self, drawable, row, column):
        self.drawable, self._it = drawable, drawable._it
        self._x, self._y = int(column) * 64, int(row) * 64
        self.ewidth, self.eheight = max(0, min(64, self._it.width - self._x)), max(0, min(64, self._it.height - self._y))
        self.bpp, self.dirty, self.shadow, self.ref_count, self.tile_num = _planes(self._it, self._it.px[:1, :1]).shape[-1], True, False, 1, 0

    def flush(self, *_a):
        pass
    ref = unref = flush

    def _spot(self, at) -> tuple:
        x, y = at if isinstance(at, tuple) else (at % self.ewidth, at // self.ewidth)
        return slice(self._y + y, self._y + y + 1), slice(self._x + x, self._x + x + 1)

    def __getitem__(self, at):
        return _as_text(_planes(self._it, self._it.px[self._spot(at)]))

    def __setitem__(self, at, values):
        _put(self._it, self._spot(at), values)

    data = property(lambda self: _as_text(_planes(self._it, self._it.px[self._y:self._y + self.eheight, self._x:self._x + self.ewidth])))


class _Procedure:

    def __init__(self, host, name: str):
        self._host, self._name = host, name
        found = PROCS.get(name)
        self.proc_name, self.__name__, self.params = name, name, tuple((0, a.name, a.name) for a in found.args) if found else ()
        self.nparams, self.return_vals, self.nreturn_vals, self.proc_blurb = len(self.params), (), 0, ""

    def __call__(self, *args, **named):
        named.pop("run_mode", None)
        return self._host.ask(self._name, *args, **named)


class _Pdb:
    def __init__(self, host):
        self._host = host

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return self[name]

    def __getitem__(self, name):
        name = name.replace("_", "-")
        if name not in self._host.own and not self._host.gimp.knows(name):
            raise ScriptError(f"The script uses “{name}” of GIMP, which isn’t available here.")
        return _Procedure(self._host, name)

    def query(self, name=".*", *_more):
        return [n for n in PROCS if re.search(name, n)]

    def __contains__(self, name):
        return self._host.gimp.knows(name.replace("_", "-"))
    has_key = __contains__


class Host:

    def __init__(self, gimp: Gimp, path: str):
        self.gimp, self.path, self.own, self.scripts, self.pdb = gimp, path, {}, {}, _Pdb(self)
        gimp.other = self._other

    def into(self, v):
        if isinstance(v, Thing):
            return v._it
        if isinstance(v, RGB):
            return Color(v.rgba4())
        if isinstance(v, (HSV, HSL)):
            return Color(v.to_rgb().rgba4())
        if isinstance(v, (list, tuple)):
            return [self.into(x) for x in v]
        return v

    def out(self, v):
        if isinstance(v, Image):
            return PyImage(self, v)
        if isinstance(v, (SelectionItem, Channel, Mask)):
            return PyChannel(self, v)
        if isinstance(v, (Layer, Group)):
            return PyLayer(self, v)
        if isinstance(v, Path):
            return PyPath(self, v)
        if isinstance(v, Color):
            return RGB(*(float(x) for x in v))
        if isinstance(v, Flag):
            return int(v)
        if isinstance(v, (Array, list)):
            return tuple(self.out(x) for x in v)
        return v

    def ask(self, name: str, *args, **named):
        name = name.replace("_", "-")
        if name in self.own:
            return self._other(name, args)
        found = self.gimp.call(name, [self.into(a) for a in args], {k.replace("_", "-"): self.into(v) for k, v in named.items()})
        if isinstance(found, tuple) and not isinstance(found, Color):
            out = []
            for one in found:
                if isinstance(one, Array) and one.counted:
                    out.append(len(one))
                out.append(self.out(one))
            return tuple(out)
        if isinstance(found, Array) and found.counted:
            return len(found), self.out(found)
        return self.out(found)

    def _other(self, name, args):
        return self.own[name](*args)

    def modules(self) -> dict:
        host, g = self, self.gimp
        names = {name.replace("-", "_"): number for name, number in gimp_names.constants(False).items()}
        enums = types.ModuleType("gimpenums")
        enums.__dict__.update({**names, "TRUE": 1, "FALSE": 0, "RUN_INTERACTIVE": 0, "RUN_NONINTERACTIVE": 1, "RUN_WITH_LAST_VALS": 2, "PLUGIN": 1, "EXTENSION": 2, "TEMPORARY": 3, "INTERNAL": 0})
        enums.__dict__.update({f"PDB_{kind}": i for i, kind in enumerate(("INT32", "INT16", "INT8", "FLOAT", "STRING", "INT32ARRAY", "INT16ARRAY", "INT8ARRAY", "FLOATARRAY", "STRINGARRAY", "COLOR", "ITEM", "DISPLAY",
                                                                          "IMAGE", "LAYER", "CHANNEL", "DRAWABLE", "SELECTION", "COLORARRAY", "VECTORS", "PARASITE", "STATUS", "END"))})
        color = types.ModuleType("gimpcolor")
        color.__dict__.update(RGB=RGB, HSV=HSV, HSL=HSL, CMYK=RGB, rgb_parse_name=RGB, rgb_parse_css=RGB, rgb_parse_hex=RGB, rgb_names=lambda: {}, RGB_LUMINANCE_RED=0.2126, RGB_LUMINANCE_GREEN=0.7152, RGB_LUMINANCE_BLUE=0.0722)
        gimp = _GimpModule("gimp")
        gimp.__dict__.update(_host=host, pdb=self.pdb, error=ScriptError, Parasite=Parasite, pi=math.pi, version=(2, 10, 38), directory=g.folder, data_directory=g.folder, locale_directory=g.folder, plug_in_directory=g.folder,
                             sysconf_directory=g.folder, default_display=None, Image=self._new_image, Layer=self._new_layer, GroupLayer=self._new_group, Channel=self._new_channel, Vectors=self._new_path,
                             VectorsBezierStroke=PyStroke, Display=self._show, Drawable=PyDrawable, Item=PyItem, PixelRgn=PixelRgn, Tile=Tile, Selection=PyChannel,
                             display_new=self._show, delete=self._delete, message=lambda text: g.said.append(str(text)), progress_init=lambda *text: g.progress(0), progress_update=lambda share: g.progress(float(share)),
                             progress_install=lambda *a: None, progress_uninstall=lambda *a: None, displays_flush=lambda: g.world.look(), displays_reconnect=lambda *a: None, image_list=lambda: [self.out(one) for one in list(g.world.images.values())],
                             get_foreground=lambda: self.out(g.ctx["foreground"]), get_background=lambda: self.out(g.ctx["background"]), set_foreground=lambda *c: self._color("foreground", c),
                             set_background=lambda *c: self._color("background", c), tile_width=lambda: 64, tile_height=lambda: 64, tile_cache_size=lambda *a: None, tile_cache_ntiles=lambda *a: None, gtkrc=lambda: "",
                             get_progname=lambda: "gimp", main=self._old_main, quit=self._quit, exit=self._quit, install_procedure=self._installed, install_temp_proc=self._installed, uninstall_temp_proc=lambda *a: None,
                             menu_register=self._menu, domain_register=lambda *a: None, set_data=self._kept.__setitem__, get_data=lambda key: self._kept.get(key, ""), user_directory=lambda *a: g.folder, personal_rc_file=lambda name: os.path.join(g.folder, name),
                             extension_ack=lambda: None, extension_enable=lambda: None, extension_process=lambda *a: None, getpid=os.getpid, parasite_find=lambda name: g.notes.get(name), parasite_list=lambda: tuple(g.notes),
                             parasite_attach=lambda one: g.notes.__setitem__(one.name, one), parasite_detach=lambda name: g.notes.pop(name, None), attach_new_parasite=lambda name, flags, data: g.notes.__setitem__(name, Parasite(name, flags, data)),
                             vectors_import_from_string=lambda image, text, *more: self.ask("gimp-vectors-import-from-string", image, text), vectors_import_from_file=lambda image, path, *more: self.ask("gimp-vectors-import-from-file", image, path),
                             **{f"{kind}s_get_list": (lambda text="", k=kind: list(self.ask(f"gimp-{k}s-get-list", text)[-1])) for kind in ("font", "brushe", "pattern", "gradient", "palette")})
        fu = types.ModuleType("gimpfu")
        fu.__dict__.update({**{k: v for k, v in enums.__dict__.items() if not k.startswith("__")}, **{f"PF_{kind}": kind for kind in _KINDS}})
        fu.__dict__.update(gimp=gimp, pdb=self.pdb, gimpenums=enums, gimpcolor=color, register=self._register, main=lambda: None, fail=self._fail, N_=lambda text: text, _=lambda text: text, error=ScriptError, CancelError=_Cancel,
                           ngettext=lambda one, many, n: one if n == 1 else many, gettext=types.SimpleNamespace(install=lambda *a, **k: None, gettext=lambda text: text), domain_register=lambda *a: None, os=os, sys=sys, math=math)
        plugin = types.ModuleType("gimpplugin")

        class Plugin:
            def start(self):
                host._classes(self)
            quit = query = init = start
        plugin.__dict__.update(plugin=Plugin, pdb=self.pdb, gimp=gimp)
        found = {"gimp": gimp, "gimpfu": fu, "gimpenums": enums, "gimpcolor": color, "gimpplugin": plugin, "gimpui": _no_window("gimpui"), "gimpshelf": types.ModuleType("gimpshelf")}
        found["gimpshelf"].shelf = self._kept
        found["gimpthumb"] = found["gimpshelf"]
        for name in ("gtk", "gobject", "glib", "pygtk", "gtk.gdk", "cairo", "pango", "Tkinter", "tkMessageBox", "tkFileDialog"):
            found[name] = _no_window(name)
        return found

    _kept: dict = {}

    def _new_image(self, width, height, type=0):
        return self.ask("gimp-image-new", width, height, type)

    def _new_layer(self, image, name, width, height, type=1, opacity=100, mode=28):
        return self.ask("gimp-layer-new", image, width, height, type, name, opacity, mode)

    def _new_group(self, image, name=None, opacity=100, mode=28):
        made = self.ask("gimp-layer-group-new", image)
        made.name = name or made.name
        return made

    def _new_channel(self, image, name, width, height, opacity=50, color=(0, 0, 0)):
        return self.ask("gimp-channel-new", image, width, height, name, opacity, color)

    def _new_path(self, image, name):
        return self.ask("gimp-vectors-new", image, name)

    def _show(self, image):
        self.gimp.show(self.into(image))
        return types.SimpleNamespace(ID=1, image=image)

    def _delete(self, thing):
        if isinstance(thing, Thing):
            self.ask("gimp-image-delete" if isinstance(thing, PyImage) else "gimp-item-delete", thing)

    def _color(self, which: str, c: tuple):
        c = c[0] if len(c) == 1 else c
        self.gimp.ctx[which] = Color(c.rgba4()) if isinstance(c, RGB) else Gimp.color(c)

    @staticmethod
    def _quit(*_a):
        raise SystemExit()

    def _fail(self, text):
        raise ScriptError(str(text))

    def _register(self, name, blurb="", help="", author="", copyright="", date="", label="", imagetypes="", params=(), results=(), function=None, menu=None, domain=None, on_query=None, on_run=None):
        label, needs = str(label or ""), False
        if not menu and label.startswith("<"):
            menu, _, label = label.rpartition("/")
            needs = not menu.startswith(("<Toolbox>", "<Load>", "<Save>"))
        elif not menu and not label:
            menu, needs = "", bool(imagetypes)
        asked, taken = [], set()
        for one in params or ():
            kind, _name, text, default, extra = (*one, None, None, None)[:5]
            asked.append((str(kind), self._setting(str(kind), label_of(text or _name or ""), default, extra, taken, [k for k, _s in asked])))
        proc = str(name) if str(name).startswith(("python-", "python_")) else f"python-fu-{name}"
        self._note(Script(proc.replace("_", "-"), label_of(label or name), menu_of(menu or ""), re.sub(r"\s+", " ", str(blurb or "")).strip(), str(author or "").strip(), [s for _k, s in asked if s is not None],
                          needs or any(k in ("IMAGE", "DRAWABLE") or k == "LAYER" and s is None for k, s in asked)), function, asked, needs)

    def _note(self, script: Script, function, asked: list, needs: bool) -> None:
        def run(run_: Run):
            image, drawable = self.out(run_.image) if run_.image else None, self.out(run_.drawable) if run_.drawable else None
            args = [image, drawable] if needs else []
            for kind, setting in asked:
                if setting is None:
                    args.append({"IMAGE": image, "DISPLAY": None}.get(kind, drawable))
                else:
                    args.append(self._value(kind, setting, run_.values.get(setting.key, setting.default)))
            return function(*args)
        script.run = run
        self.scripts[script.name] = script
        self.own[script.name] = function

    def _setting(self, kind: str, label: str, default, extra, taken: set, before: list) -> Optional[Setting]:
        if kind in ("IMAGE", "DISPLAY", "REGION") or kind in ("DRAWABLE", "LAYER", "ITEM") and "DRAWABLE" not in before and "LAYER" not in before:
            return None
        key = key_of(label, taken)
        if kind in ("SLIDER", "SPINNER", "ADJUSTMENT"):
            low, high, step = (*(extra or (0, 100, 1)), 1)[:3]
            whole_ = all(float(v).is_integer() for v in (low, high, step, default or 0)) and not any(isinstance(v, float) for v in (default, step))
            return Setting(key, label, "int" if whole_ else "float", (int if whole_ else float)(default or 0), low, high)
        if kind in ("INT8", "INT16", "INT32", "INT", "FLOAT"):
            value = default if isinstance(default, (int, float)) else 0
            far = max(1000.0, abs(value) * 10)
            return Setting(key, label, "float" if kind == "FLOAT" else "int", float(value) if kind == "FLOAT" else int(value), -far, far)
        if kind in ("TOGGLE", "BOOL", "BOOLEAN"):
            return Setting(key, label, "bool", bool(default))
        if kind in ("COLOR", "COLOUR"):
            try:
                color = default.rgba4() if isinstance(default, RGB) else Gimp.color(default if default is not None else "black")
            except ScriptError:
                color = (0, 0, 0)
            return Setting(key, label, "color", "#%02x%02x%02x" % tuple(round(v * 255) for v in color[:3]))
        if kind == "OPTION":
            return Setting(key, label, "choice", int(default or 0), choices=tuple((i, str(text)) for i, text in enumerate(extra or ("-",))))
        if kind == "RADIO":
            return Setting(key, label, "choice", default, choices=tuple((value, label_of(text)) for text, value in extra or ()))
        named = {"FONT": "font", "BRUSH": "brush", "PATTERN": "pattern", "GRADIENT": "gradient", "PALETTE": "palette", "FILE": "file", "FILENAME": "file", "DIRNAME": "folder", "TEXT": "lines", "DRAWABLE": "layer",
                 "LAYER": "layer", "ITEM": "layer", "CHANNEL": "channel", "VECTORS": "path"}.get(kind, "text")
        return Setting(key, label, named, "" if default is None else default if isinstance(default, str) else str(default) if named == "text" else default[0] if isinstance(default, (list, tuple)) and default else "")

    def _value(self, kind: str, setting: Setting, value):
        if kind in ("COLOR", "COLOUR"):
            return RGB(*(float(v) for v in Gimp.color(value)))
        if kind == "VALUE" and isinstance(value, str):
            try:
                return eval(value, {"__builtins__": {}})
            except Exception:
                return value
        if isinstance(value, (Item, Image)):
            return self.out(value)
        if kind in ("TOGGLE", "BOOL", "BOOLEAN"):
            return bool(value)
        return value

    def _old_main(self, _init=None, _quit=None, query=None, run=None):
        self._runs = run
        if query is not None:
            query()

    def _classes(self, plugin):
        self._runs = lambda name, params: getattr(plugin, name.replace("-", "_"))(*params)
        plugin.query()

    def _installed(self, name, blurb="", help="", author="", copyright="", date="", label="", imagetypes="", type=1, params=(), results=(), *_run):
        label, menu = str(label or ""), ""
        if label.startswith("<"):
            menu, _, label = label.rpartition("/")
        asked, taken = [], set()
        for one in params or ():
            kind, key, text = (*one, "", "")[:3]
            kind = {0: "INT32", 1: "INT16", 2: "INT8", 3: "FLOAT", 4: "STRING", 10: "COLOR", 13: "IMAGE", 14: "LAYER", 15: "CHANNEL", 16: "DRAWABLE", 19: "VECTORS"}.get(kind, "STRING")
            asked.append(("RUN", None) if key in ("run_mode", "run-mode") else (kind, self._setting(kind, label_of(text or key), None, None, taken, [k for k, _s in asked])))

        def function(*args):
            return self._runs(name, args)
        kinds = [("RUN" if k == "RUN" else k, s) for k, s in asked]
        script = Script(str(name), label_of(label or name), menu_of(menu), str(blurb or ""), str(author or ""), [s for _k, s in asked if s is not None], any(k in ("IMAGE", "DRAWABLE") for k, _s in asked))

        def run(run_: Run):
            image, drawable = self.out(run_.image) if run_.image else None, self.out(run_.drawable) if run_.drawable else None
            return function(*[1 if k == "RUN" else {"IMAGE": image}.get(k, drawable) if s is None else self._value(k, s, run_.values.get(s.key, s.default)) for k, s in kinds])
        script.run = run
        self.scripts[script.name], self.own[script.name] = script, function

    def _menu(self, name, path):
        if name in self.scripts:
            self.scripts[name].menu = menu_of(path)


class _Cancel(Exception):
    pass


class _GimpModule(types.ModuleType):

    def __getattr__(self, name):
        if name.startswith("__") or not self._host.gimp.knows("gimp-" + name.replace("_", "-")):
            raise AttributeError(f"module 'gimp' has no attribute '{name}'")
        return _Procedure(self._host, "gimp-" + name.replace("_", "-"))


def _no_window(name: str) -> types.ModuleType:
    class NoWindow:
        def __init__(self, *_a, **_k):
            raise NeedsGimp("This plug-in opens a window of its own that is made with GTK, which comes with GIMP.")

        def __init_subclass__(cls, **_k):
            pass

    class Module(types.ModuleType):
        def __getattr__(self, what):
            if what.startswith("__"):
                raise AttributeError(what)
            if what in ("require", "threads_init", "check_version", "gimp_ui_init", "install"):
                return lambda *a, **k: None
            if what.isupper() or "_" in what and what.split("_")[0].isupper():
                return 0
            return Module(f"{name}.{what}") if what == "gdk" else NoWindow
    return Module(name)


class Imports:

    def __init__(self, folder: str, made: dict, old: bool):
        self.folder, self.made, self.old = folder, dict(made), old
        self.builtins = {**builtins.__dict__, "__import__": self, "_": lambda text: text, "N_": lambda text: text, **(old_python.names() if old else {})}

    def __call__(self, name, globals=None, locals=None, fromlist=(), level=0):
        if level == 0:
            found = self._own(name)
            if found is not None:
                if fromlist or "." not in name:
                    for one in fromlist or ():
                        if one != "*" and not hasattr(found, one) and (part := self._own(f"{name}.{one}")) is not None:
                            setattr(found, one, part)
                    return found
                return self._own(name.partition(".")[0]) or found
        elif globals and globals.get("__package__") is None:
            found = self._own(name) if name else types.SimpleNamespace(**{one: self._own(one) for one in fromlist})
            if found is not None:
                return found
        return builtins.__import__(name, globals, locals, fromlist, level)

    def _own(self, name: str):
        if name not in self.made:
            path = os.path.join(self.folder, *name.split("."))
            path = os.path.join(path, "__init__.py") if os.path.isdir(path) else path + ".py"
            found = old_python.module(name) if self.old else None
            if found is None and os.path.isfile(path):
                found = self.made[name] = types.ModuleType(name)
                found.__dict__.update(__file__=path, __builtins__=self.builtins)
                source = _source(path)
                exec(old_python.compiled(source, path) if self.old else compile(source, path, "exec", dont_inherit=True), found.__dict__)
            self.made[name] = found
        return self.made[name]


@contextmanager
def stoppable(world: World):
    thread, over = threading.get_ident(), threading.Event()

    def watch():
        while not over.wait(0.1):
            if world.cancelled():
                if not over.wait(0.4):
                    set_interrupt(thread, Stopped)
                return
    threading.Thread(target=watch, name="skin-maker-stops", daemon=True).start()
    try:
        yield
    finally:
        over.set()


def _is_new(source: str) -> bool:
    return bool(re.search(r"""require_version\s*\(\s*['"]Gimp['"]|from\s+gi\.repository\s+import""", source))


def _opened(path: str, gimp: Gimp):
    source, folder = _source(path), os.path.dirname(os.path.abspath(path))
    if _is_new(source):
        from core.skin_maker.scripts import gimp_python3
        host = gimp_python3.Host(gimp, path)
        code, old = compile(source, path, "exec", dont_inherit=True), False
    else:
        host, old = Host(gimp, path), True
        code = old_python.compiled(source, path)
    return host, code, {"__name__": "__main__", "__file__": path, "__builtins__": Imports(folder, host.modules(), old).builtins}


@contextmanager
def _running(path: str, gimp: Gimp):
    with _ONE:
        try:
            host, code, names = _opened(path, gimp)
        except SyntaxError as e:
            raise _at(ScriptError(f"{e.msg}"), e.lineno) from e
        arguments, sys.argv = sys.argv, [path]
        try:
            with stoppable(gimp.world):
                try:
                    exec(code, names)
                except SystemExit:
                    pass
                yield host
        except (ScriptError, Stopped, MemoryError) as e:
            raise _at(e, _line(e, path))
        except SystemExit:
            pass
        except Exception as e:
            print(f"[WARNING] skin_maker: {os.path.basename(path)!a}: " + "".join(traceback.format_exception(e))[-1500:])
            raise _at(ScriptError(f"{type(e).__name__}: {e}"), _line(e, path)) from e
        finally:
            sys.argv = arguments


def _at(error: BaseException, line) -> BaseException:
    if line:
        error.at = line
    return error


def _line(error: BaseException, path: str) -> int:
    return next((frame.lineno for frame in reversed(traceback.extract_tb(error.__traceback__)) if os.path.normcase(frame.filename) == os.path.normcase(path)), 0)


def scripts_of(path: str) -> list:
    with _running(path, Gimp(World(), os.path.dirname(path))) as host:
        return list(host.scripts.values())


def start(path: str, name: str, run: Run) -> None:
    with _running(path, gimp_for(run, os.path.dirname(path))) as host:
        script = host.scripts.get(name)
        if script is None:
            raise ScriptError(f"There is no “{name}” in the file (any more).")
        script.run(run)
