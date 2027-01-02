from __future__ import annotations

import base64
import gzip
import io
import re
import struct
import zlib
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional
from xml.sax.saxutils import quoteattr, unescape

import numpy as np
from PySide6.QtCore import QRect

from core.skin_maker import depth
from core.skin_maker.foreign import INFO, Damaged, Opened, Plainer, info_from, info_text, with_paint_areas
from core.skin_maker.layers import GroupLayer, Layer, PixelLayer
from core.skin_maker.tiles import MAX_SIDE, Surface, premultiplied, straight
from core.skin_maker.work import WORKERS

BLENDS = (("Normal", "normal"), ("Multiply", "multiply"), ("Additive", "add"), ("ColorBurn", "color_burn"), ("ColorDodge", "color_dodge"),
           ("Reflect", "reflect"), ("Glow", "glow"), ("Overlay", "overlay"), ("Difference", "difference"), ("Negation", "negation"),
           ("Lighten", "lighten"), ("Darken", "darken"), ("Screen", "screen"), ("Xor", "xor"))
_NUMBERS = {name: i for i, (_theirs, name) in enumerate(BLENDS)}
_PLAIN = {1: ("?", 1), 2: ("B", 1), 6: ("d", 8), 7: ("h", 2), 8: ("i", 4), 9: ("q", 8), 10: ("b", 1), 11: ("f", 4), 12: ("q", 8), 13: ("q", 8),
          14: ("H", 2), 15: ("I", 4), 16: ("Q", 8)}
_PIECE = 1 << 18


class _Object:
    def __init__(self, kind: str):
        self.kind, self.values = kind, {}

    def __getitem__(self, name: str):
        for key, value in self.values.items():
            if key == name or key.endswith("+" + name):
                return value
        return None


class _Pointer:
    def __init__(self, number: int):
        self.number = number


class _Objects:

    def __init__(self, data, at: int):
        self.data, self.at = data, at
        self.classes: dict = {}
        self.known: dict = {}
        self.blocks: list = []
        self.first = None
        while self._record() is not _Objects:
            pass

    def _take(self, count: int):
        if count < 0 or self.at + count > len(self.data):
            raise Damaged("the file ends too early")
        self.at += count
        return self.data[self.at - count:self.at]

    def _byte(self) -> int:
        return self._take(1)[0]

    def _int(self) -> int:
        return struct.unpack("<i", self._take(4))[0]

    def _text(self) -> str:
        length = shift = 0
        while True:
            part = self._byte()
            length |= (part & 127) << shift
            shift += 7
            if part < 128:
                return bytes(self._take(length)).decode("utf-8", "replace")
            if shift > 28:
                raise Damaged("a text without an end")

    def _value(self, kind: int):
        if kind in (5, 18):
            return self._text()
        if kind == 3:
            return chr(self._byte())
        if kind not in _PLAIN:
            raise Damaged(f"a value of kind {kind}")
        form, size = _PLAIN[kind]
        return struct.unpack("<" + form, self._take(size))[0]

    def _kinds(self, count: int) -> list:
        kinds, out = [self._byte() for _ in range(count)], []
        for kind in kinds:
            if kind in (0, 7):
                out.append(self._byte() if kind == 0 else (self._byte(), None)[1])
            else:
                if kind == 3:
                    self._text()
                elif kind == 4:
                    self._text()
                    self._int()
                out.append(None)
        return out

    def _filled(self, number: int, kind: tuple) -> _Object:
        name, members, types = kind
        out = self.known[number] = _Object(name)
        if self.first is None:
            self.first = out
        if name.endswith(".MemoryBlock"):
            self.blocks.append(out)
        for member, type_ in zip(members, types):
            out.values[member] = self._record() if type_ is None else self._value(type_)
        return out

    def _several(self, count: int, type_: Optional[int] = None) -> list:
        out = []
        while len(out) < count:
            if type_ is not None:
                out.append(self._value(type_))
                continue
            made = self._record()
            out += [None] * made if isinstance(made, int) and not isinstance(made, bool) else [made]
        return out

    def _record(self):
        while True:
            kind = self._byte()
            if kind == 0:
                self._take(16)
                return None
            if kind == 12:
                self._int()
                self._text()
                continue
            break
        if kind in (4, 5):
            number, name, count = self._int(), self._text(), self._int()
            if not 0 <= count < 10_000:
                raise Damaged("a class with too many values")
            members = [self._text() for _ in range(count)]
            types = self._kinds(count)
            if kind == 5:
                self._int()
            self.classes[number] = (name, members, types)
            return self._filled(number, self.classes[number])
        if kind == 1:
            number, like = self._int(), self._int()
            self.classes[number] = self.classes[like]
            return self._filled(number, self.classes[like])
        if kind == 6:
            number = self._int()
            self.known[number] = text = self._text()
            return text
        if kind == 8:
            return self._value(self._byte())
        if kind == 9:
            return _Pointer(self._int())
        if kind == 10:
            return None
        if kind == 11:
            return _Objects
        if kind == 13:
            return self._byte()
        if kind == 14:
            return self._int()
        if kind == 7:
            number, form, rank = self._int(), self._byte(), self._int()
            sizes = [self._int() for _ in range(rank)]
            if form > 2:
                [self._int() for _ in range(rank)]
            type_ = self._kinds(1)[0]
            total = 1
            for size in sizes:
                total *= size
            self.known[number] = out = self._several(total, type_)
            return out
        if kind in (15, 16, 17):
            number, count = self._int(), self._int()
            self.known[number] = out = self._several(count, self._byte() if kind == 15 else None)
            return out
        raise Damaged(f"a record of kind {kind}")

    def of(self, value):
        while isinstance(value, _Pointer):
            value = self.known.get(value.number)
        return value


def _memory(data, at: int, size: int, pool: ThreadPoolExecutor) -> tuple:
    out = np.zeros(size, np.uint8)
    packed, piece = data[at], struct.unpack_from(">I", data, at + 1)[0]
    if packed not in (0, 1) or not piece:
        raise Damaged("a piece of memory")
    at += 5

    def unpack(number, start, length):
        part = data[start:start + length]
        raw = part if packed else zlib.decompress(part, 31)
        begin = number * piece
        if begin >= size or len(raw) != min(piece, size - begin):
            raise Damaged("a piece of memory of another size")
        out[begin:begin + len(raw)] = np.frombuffer(raw, np.uint8)
    jobs = []
    for _ in range(-(-size // piece)):
        number, length = struct.unpack_from(">II", data, at)
        if at + 8 + length > len(data):
            raise Damaged("the file ends too early")
        jobs.append(pool.submit(unpack, number, at + 8, length))
        at += 8 + length
    for job in jobs:
        job.result()
    return out, at


def read_pdn(data: bytes, progress: Callable = lambda done: None) -> Opened:
    if data[:4] != b"PDN3":
        raise Damaged("no picture of Paint.NET")
    at = 7 + int.from_bytes(data[4:7], "little")
    if data[at:at + 2] != b"\0\1":
        raise Damaged("a picture of a very old Paint.NET")
    objects = _Objects(memoryview(data), at + 2)
    of, document = objects.of, objects.first
    width, height = document["width"], document["height"]
    if not isinstance(width, int) or not isinstance(height, int) or width < 1 or height < 1:
        raise Damaged("no picture of Paint.NET")
    out = Opened(width, height, [])
    about = re.search(f'<{INFO} about=(["\'])(.*?)\\1'.encode(), bytes(data[7:at - 2]))
    if about:
        out.info = info_from(unescape(about[2].decode("utf-8", "replace"), {"&quot;": '"'}))
    if max(width, height) > MAX_SIDE:
        return out
    several = of(document["layers"])
    found = [of(item) for item in (of(several["_items"]) or [])[:several["_size"]]]
    found = [layer for layer in found if layer is not None]
    texels = {id(of(of(layer["surface"])["scan0"])): layer for layer in found}
    made = {}
    where = objects.at
    with ThreadPoolExecutor(WORKERS, thread_name_prefix="pdn") as pool:
        blocks = [block for block in objects.blocks if block["deferred"] and not block["hasParent"]]
        for i, block in enumerate(blocks):
            size = block["length64"] if block["length64"] is not None else block["length"]
            layer = texels.get(id(block))
            limit = 4 * (width + 16) * height + (1 << 20)
            if not 0 <= size <= limit:
                raise Damaged("a piece of memory that is too large")
            memory, where = _memory(memoryview(data), where, size, pool)
            if layer is None:
                continue
            stride = of(layer["surface"])["stride"]
            if stride < 4 * width or stride * (height - 1) + 4 * width > size:
                raise Damaged("a layer of another size")
            surface = Surface(width, height)

            def band(top, memory=memory, stride=stride):
                rows = np.lib.stride_tricks.as_strided(memory[top * stride:], (min(256, height - top), 4 * width), (stride, 1))
                return premultiplied(rows.reshape(-1, width, 4)[..., [2, 1, 0, 3]])
            for top, part in zip(range(0, height, 256), pool.map(band, range(0, height, 256))):
                surface.write(part, 0, top)
            made[id(layer)] = surface
            progress((i + 1) / len(blocks))
    for layer in found:
        props = [of(value) for key, value in layer.values.items() if key.endswith("properties")]
        look = next((p for p in props if p["name"] is not None), None)
        surface = made.get(id(layer))
        if surface is None or look is None:
            out.left_out += 1
            continue
        new = PixelLayer(str(of(look["name"])), surface)
        new.visible, new.opacity = bool(look["visible"]), (255 if look["opacity"] is None else look["opacity"]) / 255
        mode = of(look["blendMode"])
        number = mode["value__"] if isinstance(mode, _Object) else None
        if number is None:
            op = next((of(p["blendOp"]) for p in props if p["blendOp"] is not None), None)
            name = "" if op is None else op.kind.rsplit("+", 1)[-1].removesuffix("BlendOp")
            number = next((i for i, (theirs, _ours) in enumerate(BLENDS) if theirs == name), 0)
        new.mode = BLENDS[number][1] if 0 <= number < len(BLENDS) else "normal"
        out.layers.append(new)
    return out


_VERSION = "5.112.9563.32325"
_MORE = "Culture=neutral, PublicKeyToken=null"
_PAIR = ("System.Collections.Generic.KeyValuePair`2[[System.String, mscorlib, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b77a5c561934e089],"
         "[System.String, mscorlib, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b77a5c561934e089]]")
_BOOL, _BYTE, _INT, _LONG = 1, 2, 8, 9


def _text(text: str) -> bytes:
    data = text.encode("utf-8")
    length, out = len(data), b""
    while length > 127:
        out += bytes((length & 127 | 128,))
        length >>= 7
    return out + bytes((length,)) + data


class _Written:

    def __init__(self):
        self.out, self.classes, self.last = [b"\0" + struct.pack("<4i", 1, -1, 1, 0)], {}, 0

    def number(self) -> int:
        self.last += 1
        return self.last

    def library(self, name: str) -> int:
        number = self.number()
        self.out.append(b"\x0c" + struct.pack("<i", number) + _text(f"{name}, Version={_VERSION}, {_MORE}"))
        return number

    def object(self, number: int, kind: str, library: Optional[int], members: tuple) -> None:
        self.out.append(self.described(number, kind, library, members))

    def described(self, number: int, kind: str, library: Optional[int], members: tuple) -> bytes:
        known = (kind, *(t for _name, t, _value in members))
        if known in self.classes:
            head = b"\1" + struct.pack("<2i", number, self.classes[known])
        else:
            self.classes[known] = number
            head = (b"\5" if library else b"\4") + struct.pack("<i", number) + _text(kind) + struct.pack("<i", len(members))
            head += b"".join(_text(name) for name, _type, _value in members)
            head += bytes(0 if isinstance(t, int) else 1 if t == "text" else 5 if t == "objects" else 3 if t[0] == "system" else 4 for _n, t, _v in members)
            for _name, t, _value in members:
                if isinstance(t, int):
                    head += bytes((t,))
                elif t not in ("text", "objects"):
                    head += _text(t[1]) if t[0] == "system" else _text(t[0]) + struct.pack("<i", t[1])
            head += struct.pack("<i", library) if library else b""
        for _name, t, value in members:
            head += struct.pack("<" + _PLAIN[t][0], value) if isinstance(t, int) else value
        return head


def _to(number: int) -> bytes:
    return b"\x09" + struct.pack("<i", number)


def _described(layers: list, width: int, height: int) -> bytes:
    w = _Written()
    w.last = 1
    data = w.library("PaintDotNet.Data")
    numbers = {name: w.number() for name in ("list", "version", "pairs", "none", "items")}
    pairs = ("system", _PAIR + "[]")
    w.object(1, "PaintDotNet.Document", data, (
        ("isDisposed", _BOOL, False), ("layers", ("PaintDotNet.LayerList", data), _to(numbers["list"])), ("width", _INT, width), ("height", _INT, height),
        ("savedWith", ("system", "System.Version"), _to(numbers["version"])), ("userMetadataItems", pairs, _to(numbers["pairs"]))))
    w.object(numbers["list"], "PaintDotNet.LayerList", data, (
        ("parent", ("PaintDotNet.Document", data), _to(1)), ("ArrayList+_items", "objects", _to(numbers["items"])),
        ("ArrayList+_size", _INT, len(layers)), ("ArrayList+_version", _INT, len(layers))))
    w.object(numbers["version"], "System.Version", None, tuple(
        (name, _INT, int(value)) for name, value in zip(("_Major", "_Minor", "_Build", "_Revision"), _VERSION.split("."))))
    nothing = struct.pack("<iBii", 0, 0, 1, 0)[4:]
    w.out.append(b"\7" + struct.pack("<i", numbers["pairs"]) + nothing + b"\3" + _text(_PAIR))
    own = [w.number() for _ in layers]
    w.out.append(b"\x10" + struct.pack("<2i", numbers["items"], len(layers)) + b"".join(_to(n) for n in own))
    core = w.library("PaintDotNet.Core")
    parts = [{name: w.number() for name in ("mix", "surface", "look", "op", "memory", "name", "mode")} for _ in layers]
    for number, part in zip(own, parts):
        w.object(number, "PaintDotNet.BitmapLayer", data, (
            ("properties", ("PaintDotNet.BitmapLayer+BitmapLayerProperties", data), _to(part["mix"])),
            ("surface", ("PaintDotNet.Surface", core), _to(part["surface"])), ("Layer+isDisposed", _BOOL, False), ("Layer+width", _INT, width),
            ("Layer+height", _INT, height), ("Layer+properties", ("PaintDotNet.Layer+LayerProperties", data), _to(part["look"]))))
    for i, (layer, part) in enumerate(zip(layers, parts)):
        number = _NUMBERS.get(layer.mode, 0)
        op = f"PaintDotNet.UserBlendOps+{BLENDS[number][0]}BlendOp"
        w.object(part["mix"], "PaintDotNet.BitmapLayer+BitmapLayerProperties", data, (("blendOp", (op, data), _to(part["op"])),))
        w.object(part["surface"], "PaintDotNet.Surface", core, (
            ("width", _INT, width), ("height", _INT, height), ("stride", _INT, 4 * width), ("scan0", ("PaintDotNet.MemoryBlock", core), _to(part["memory"]))))
        mode = w.described(-part["mode"], "PaintDotNet.LayerBlendMode", data, (("value__", _INT, number),))
        w.object(part["look"], "PaintDotNet.Layer+LayerProperties", data, (
            ("name", "text", b"\6" + struct.pack("<i", part["name"]) + _text(layer.name)), ("userMetadataItems", pairs, _to(numbers["none"])),
            ("visible", _BOOL, layer.visible), ("isBackground", _BOOL, i == 0), ("opacity", _BYTE, round(layer.opacity * 255)),
            ("blendMode", ("PaintDotNet.LayerBlendMode", data), mode)))
        w.object(part["op"], op, data, ())
    for part in parts:
        w.object(part["memory"], "PaintDotNet.MemoryBlock", core, (("length64", _LONG, 4 * width * height), ("hasParent", _BOOL, False), ("deferred", _BOOL, True)))
    w.out.append(b"\7" + struct.pack("<i", numbers["none"]) + nothing + b"\3" + _text(_PAIR))
    return b"".join(w.out) + b"\x0b"


def _small(picture) -> bytes:
    from core.skin_maker.formats import _preview
    from PIL import Image
    image = Image.open(io.BytesIO(_preview(picture)))
    image.thumbnail((256, 256))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def plain_layers(picture) -> tuple:
    plainer = Plainer(picture.width, picture.height, (), _NUMBERS)
    layers: list = []

    def flat(several: list, visible: bool = True) -> None:
        for layer in several:
            if isinstance(layer, GroupLayer):
                flat(layer.children, visible and layer.visible)
            else:
                layer.visible = layer.visible and visible
                layers.append(layer)
    flat(with_paint_areas(plainer, picture.root.children))
    return layers or [PixelLayer("Background", Surface(picture.width, picture.height))], plainer.notes


def write_pdn(path: str, picture, progress: Callable = lambda done: None) -> set:
    width, height, (layers, notes) = picture.width, picture.height, plain_layers(picture)
    head = (f'<pdnImage width="{width}" height="{height}" layers="{len(layers)}" savedWithVersion="{_VERSION}"><custom>'
            f'<thumb png="{base64.b64encode(_small(picture)).decode()}" /><{INFO} about={quoteattr(info_text(picture))} />'
            '</custom></pdnImage>').encode()
    rows = max(1, _PIECE // (4 * width))
    with open(path, "wb") as f, ThreadPoolExecutor(WORKERS, thread_name_prefix="pdn") as pool:
        f.write(b"PDN3" + len(head).to_bytes(3, "little") + head + b"\0\1" + _described(layers, width, height))
        for i, layer in enumerate(layers):
            piece = rows * 4 * width
            f.write(b"\0" + struct.pack(">I", piece))

            def packed(top, surface=layer.surface):
                texels = depth.as_bytes(straight(surface.read(QRect(0, top, width, min(rows, height - top)))))
                return gzip.compress(texels[..., [2, 1, 0, 3]].tobytes(), 3, mtime=0)
            waiting: deque = deque()
            tops = range(0, height, rows)
            for number, top in enumerate(tops):
                waiting.append((number, pool.submit(packed, top)))
                while waiting and (len(waiting) > 4 * WORKERS or number == len(tops) - 1):
                    which, job = waiting.popleft()
                    data = job.result()
                    f.write(struct.pack(">II", which, len(data)) + data)
            progress((i + 1) / len(layers))
    return notes


__all__ = ["BLENDS", "Layer", "plain_layers", "read_pdn", "write_pdn"]
