from __future__ import annotations

import gzip
import math
import struct
import zlib
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QRect
from PySide6.QtGui import QPainterPath

from core.skin_maker import depth, fast
from core.skin_maker.fast import loops
from core.skin_maker.foreign import INFO, Damaged, ExtraChannel, Opened, Plainer, SavedPath, info_from, info_text, with_paint_areas
from core.skin_maker.layers import GroupLayer, Layer, MaskLayer, PixelLayer
from core.skin_maker.tiles import MAX_SIDE, Surface, premultiplied, straight
from core.skin_maker.work import WORKERS, run_all

_SIDE = 64
(_END, _COLORMAP, _ACTIVE, _FLOATING, _OPACITY, _MODE, _VISIBLE, _LOCK_ALPHA, _APPLY_MASK, _OFFSETS, _COLOR, _COMPRESSION, _GUIDES,
 _RESOLUTION, _PARASITES, _VECTORS, _LOCK_CONTENT, _GROUP, _ITEM_PATH, _GROUP_FLAGS, _LOCK_POSITION, _FLOAT_OPACITY, _COMPOSITE, _COMPOSITE_SPACE,
 _BLEND_SPACE, _FLOAT_COLOR, _PATHS, _SELECTED, _TATTOO) = (0, 1, 2, 5, 6, 7, 8, 10, 11, 15, 16, 17, 18, 19, 21, 25, 28, 29, 30, 31, 32, 33, 35, 36, 37, 38, 23, 4, 20)
_OLD_MODES = ("normal", "dissolve", "normal", "multiply", "screen", "overlay", "difference", "add", "subtract", "darken", "lighten", "hue", "saturation",
              "color", "luminosity", "divide", "color_dodge", "color_burn", "hard_light", "soft_light", "grain_extract", "grain_merge", "normal")
_NEW_MODES = {23: "overlay", 24: "hue", 25: "saturation", 26: "color", 27: "luminosity", 28: "normal", 29: "normal", 30: "multiply", 31: "screen",
              32: "difference", 33: "add", 34: "subtract", 35: "darken", 36: "lighten", 37: "hue", 38: "saturation", 39: "color", 40: "luminosity",
              41: "divide", 42: "color_dodge", 43: "color_burn", 44: "hard_light", 45: "soft_light", 46: "grain_extract", 47: "grain_merge",
              48: "vivid_light", 49: "pin_light", 50: "linear_light", 51: "hard_mix", 52: "exclusion", 53: "linear_burn", 54: "darker_color",
              55: "lighter_color", 56: "luminosity", 61: "pass"}
_NUMBERS = {"dissolve": 1, **{name: number for number, name in reversed(_NEW_MODES.items())}, "normal": 28, "hue": 37, "saturation": 38, "color": 39,
            "luminosity": 40, "darker_color": 54, "lighter_color": 55, "soft_light": 45}
_CLIPPED = 2


class _File:
    def __init__(self, data):
        self.data, self.view, self.long = data, memoryview(data), False

    def at(self, spot: int) -> "_Spot":
        if not 0 <= spot < len(self.data):
            raise Damaged("a place outside the file")
        return _Spot(self, spot)


class _Spot:
    def __init__(self, file: _File, at: int):
        self.file, self.pos = file, at

    def take(self, count: int):
        if count < 0 or self.pos + count > len(self.file.data):
            raise Damaged("the file ends too early")
        self.pos += count
        return self.file.view[self.pos - count:self.pos]

    def ints(self, form: str) -> tuple:
        return struct.unpack(">" + form, self.take(struct.calcsize(">" + form)))

    def one(self, form: str = "I"):
        return self.ints(form)[0]

    def offset(self) -> int:
        return self.one("Q" if self.file.long else "I")

    def text(self) -> str:
        length = self.one()
        return bytes(self.take(length)).rstrip(b"\0").decode("utf-8", "replace")

    def offsets(self) -> list:
        out = []
        while (spot := self.offset()):
            out.append(spot)
        return out

    def props(self) -> dict:
        out = {}
        while True:
            kind, length = self.ints("II")
            if kind == _END:
                return out
            if kind == _COLORMAP and length:
                count = self.one()
                out[kind] = self.take(3 * count)
                continue
            out[kind] = self.take(length)


def _unpacked(data: np.ndarray, starts: np.ndarray, size: int) -> np.ndarray:
    count = len(starts)
    at, done, which = starts.astype(np.int64), np.zeros(count, np.int64), np.arange(count)
    padded = np.concatenate([data, np.zeros(4, np.uint8)])
    limit = len(data)
    found = []
    while len(which):
        if (at >= limit).any():
            raise Damaged("the texels end too early")
        code = padded[at].astype(np.int64)
        long = (padded[at + 1].astype(np.int64) << 8) | padded[at + 2]
        wide = (code == 127) | (code == 128)
        length = np.where(wide, long, np.where(code < 127, code + 1, 256 - code))
        plain = code >= 128
        source = at + np.where(wide, 3, 1)
        length = np.minimum(length, size - done)
        found.append((which, done, source, length, plain))
        at = source + np.where(plain, length, 1)
        done = done + np.maximum(length, 1)
        rest = done < size
        if not rest.all():
            at, done, which = at[rest], done[rest], which[rest]
    which, done, source, length, plain = (np.concatenate(part) for part in zip(*found))
    where = which * size + done
    order = np.argsort(where, kind="stable")
    where, source, length, plain = where[order], source[order], length[order], plain[order]
    index = np.repeat(np.where(plain, source - where, source), length)
    index += np.arange(len(index)) * np.repeat(plain, length)
    if len(index) != count * size:
        raise Damaged("texels are missing")
    return padded[np.minimum(index, limit)]


class _Format:

    def __init__(self, version: int, precision: int):
        first = {0: 150, 1: 250, 2: 300, 3: 500, 4: 600}
        if version < 7 and precision in first:
            precision = first[precision]
        elif version < 7 and precision >= 400:
            precision += 100
        family = precision // 100
        if family not in (1, 2, 3, 5, 6, 7):
            raise Damaged(f"numbers of kind {precision}")
        self.type = {1: "u1", 2: "u2", 3: "u4", 5: "f2", 6: "f4", 7: "f8"}[family]
        self.linear = precision % 100 == 0
        self.order = ">" if version >= 12 else "<"
        self.bytes = int(self.type[1])
        self.bits = 8 if self.type == "u1" else 16

    def texels(self, raw: np.ndarray, channels: int, plain: int) -> np.ndarray:
        if self.type == "u1" and not self.linear:
            return raw
        values = np.ascontiguousarray(raw).view(self.order + self.type)
        if self.type == "u2" and not self.linear:
            return values.astype(np.uint16)
        if self.type[0] == "u":
            values = values.astype(np.float32) / float((1 << 8 * self.bytes) - 1)
        values = np.clip(np.nan_to_num(values.astype(np.float32)), 0, 1)
        if self.linear:
            colors = channels - plain
            part = values[..., :colors]
            values[..., :colors] = np.where(part <= 0.0031308, part * 12.92, 1.055 * np.maximum(part, 1e-9) ** (1 / 2.4) - 0.055)
        return (values * 255 + 0.5).astype(np.uint8) if self.bits == 8 else (values.astype(np.float64) * 65535 + 0.5).astype(np.uint16)


def _drawable(file: _File, spot: int, form: _Format, packing: int, plain: Optional[int], take: Callable, size: tuple) -> None:
    r = file.at(spot)
    width, height, bpp = r.ints("III")
    if (width, height) != size:
        raise Damaged("texels of another size")
    if bpp % form.bytes or not bpp:
        raise Damaged("texels of another kind")
    r = file.at(r.offset())
    r.take(8)
    columns, rows = -(-width // _SIDE), -(-height // _SIDE)
    long = 8 if file.long else 4
    offsets = np.frombuffer(r.take(columns * rows * long), ">u8" if file.long else ">u4").astype(np.int64)
    if (offsets <= 0).any() or (offsets >= len(file.data)).any():
        raise Damaged("a tile outside the file")
    channels = bpp // form.bytes
    whole = np.frombuffer(file.data, np.uint8)

    def band(top_row):
        for tall in ([min(_SIDE, height - top_row * _SIDE)] if top_row == rows - 1 else [_SIDE]):
            out = np.empty((tall, width, channels), depth.kind(form.bits))
            mine = offsets[top_row * columns:(top_row + 1) * columns]
            full = width // _SIDE
            groups = [(np.arange(full), _SIDE)] + ([(np.array([full]), width - full * _SIDE)] if width % _SIDE else [])
            for which, wide in groups:
                if not len(which):
                    continue
                size_ = wide * tall * bpp
                if packing == 1 and fast.ON:
                    raw = loops.unpack(whole, mine[which], size_, bpp)
                    if raw is None:
                        raise Damaged("the texels end too early")
                elif packing == 1:
                    low = int(mine[which].min())
                    high = min(len(whole), int(mine[which].max()) + size_ * 3 // 2 + 256)
                    raw = _unpacked(whole[low:high], mine[which] - low, size_).reshape(len(which), bpp, -1).transpose(0, 2, 1)
                elif packing == 2:
                    raw = np.stack([np.frombuffer(zlib.decompressobj().decompress(file.view[o:o + size_ * 3 // 2 + 256], size_).ljust(size_, b"\0"), np.uint8)
                                    for o in mine[which]]).reshape(len(which), -1, bpp)
                else:
                    raw = np.stack([whole[o:o + size_] for o in mine[which]]).reshape(len(which), -1, bpp)
                raw = form.texels(raw, channels, channels if plain is None else plain).reshape(len(which), tall, wide, channels)
                for i, column in enumerate(which):
                    out[:, column * _SIDE:column * _SIDE + wide] = raw[i]
            return out
    def several(first):
        return first, np.concatenate([band(row) for row in range(first, min(rows, first + 4))])
    step = 4 * WORKERS
    for begin in range(0, rows, step):
        for first, texels in run_all(several, range(begin, min(rows, begin + step), 4)):
            take(0, first * _SIDE, texels)


def _path_of(strokes: list) -> QPainterPath:
    path = QPainterPath()
    for closed, spots in strokes:
        knots = [spots[i:i + 3] for i in range(0, len(spots) - 2, 3)]
        if not knots:
            continue
        path.moveTo(*knots[0][1])
        for a, b in zip(knots, knots[1:] + knots[:1] if closed else knots[1:]):
            path.cubicTo(*a[2], *b[0], *b[1])
        if closed:
            path.closeSubpath()
    return path


def _strokes(r: _Spot, count: int) -> list:
    out = []
    for _ in range(min(count, 100_000)):
        _kind, closed, axes, spots = r.ints("4I")
        if not 2 <= axes <= 16:
            raise Damaged("a path")
        numbers = np.frombuffer(r.take(spots * (4 + 4 * axes)), ">f4").reshape(spots, axes + 1)
        out.append((bool(closed), [(float(x), float(y)) for x, y in numbers[:, 1:3]]))
    return out


def _old_paths(data) -> list:
    r = _File(bytes(data)).at(0)
    _version, _active, count = r.ints("III")
    out = []
    for _ in range(min(count, 10_000)):
        name = r.text()
        _tattoo, _visible, _linked, parasites, strokes = r.ints("5I")
        for _ in range(parasites):
            r.text()
            r.one()
            r.take(r.one())
        out.append(SavedPath(name, _path_of(_strokes(r, strokes))))
    return out


def _new_path(file: _File, spot: int) -> SavedPath:
    r = file.at(spot)
    name = r.text()
    r.take(4)
    r.props()
    _version, count = r.ints("II")
    return SavedPath(name, _path_of(_strokes(r, count)))


def _oldest_paths(data) -> list:
    r = _File(bytes(data)).at(0)
    _active, count = r.ints("II")
    out = []
    for _ in range(min(count, 10_000)):
        name = r.text()
        _linked, _state, closed, spots, version = r.ints("IBIII")
        r.take({1: 0, 2: 4, 3: 8}.get(version, 0))
        points = [r.ints("I2i" if version == 1 else "I2f") for _ in range(spots)]
        strokes: list = []
        for kind, x, y in points:
            if kind == 3 or not strokes:
                strokes.append([])
            strokes[-1].append((float(x), float(y)))
        turned = [(bool(closed), [s[-1] if closed else s[0], *s[:-1]] if closed else [s[0], *s, *([s[-1]] if len(s) % 3 == 1 else [])]) for s in strokes if s]
        out.append(SavedPath(name, _path_of(turned)))
    return out


def _opacity(props: dict) -> float:
    if _FLOAT_OPACITY in props:
        return min(1.0, max(0.0, struct.unpack(">f", props[_FLOAT_OPACITY])[0]))
    return min(255, struct.unpack(">I", props[_OPACITY])[0]) / 255 if _OPACITY in props else 1.0


def _number(props: dict, kind: int, default: int = 0) -> int:
    return struct.unpack(">i", props[kind][:4])[0] if kind in props and len(props[kind]) >= 4 else default


def _info(data: bytes) -> dict:
    at = 0
    try:
        while at < len(data):
            size = struct.unpack_from(">I", data, at)[0]
            name = data[at + 4:at + 4 + size].rstrip(b"\0")
            length = struct.unpack_from(">I", data, at + 8 + size)[0]
            at += 12 + size
            if name == INFO.encode():
                return info_from(data[at:at + length].rstrip(b"\0").decode("utf-8", "replace"))
            at += length
    except struct.error:
        pass
    return {}


def read_xcf(data: bytes, progress: Callable = lambda done: None) -> Opened:
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    if data[:9] != b"gimp xcf " or len(data) < 30:
        raise Damaged("no picture of GIMP")
    version = 0 if data[9:13] == b"file" else int(data[10:13])
    file = _File(data)
    file.long = version >= 11
    r = file.at(14)
    width, height, kind = r.ints("III")
    form = _Format(version, r.one() if version >= 4 else 0)
    if not width or not height or kind > 2:
        raise Damaged("no picture of GIMP")
    out, full = Opened(width, height, [], bits=form.bits), 255 if form.bits == 8 else 65535
    if max(width, height) > MAX_SIDE:
        return out
    props = r.props()
    packing = props[_COMPRESSION][0] if _COMPRESSION in props else 0
    palette = np.frombuffer(props[_COLORMAP], np.uint8).reshape(-1, 3) if _COLORMAP in props else np.zeros((1, 3), np.uint8)
    if _GUIDES in props:
        for i in range(0, len(props[_GUIDES]) - 4, 5):
            at, way = struct.unpack_from(">ib", props[_GUIDES], i)
            out.guides.append(("y" if way == 1 else "x", float(at)))
    if _PARASITES in props:
        out.info = _info(bytes(props[_PARASITES]))
    layers, channels = r.offsets(), r.offsets()
    if _VECTORS in props or _PATHS in props:
        try:
            out.paths = _old_paths(props[_VECTORS]) if _VECTORS in props else _oldest_paths(props[_PATHS])
        except (Damaged, ValueError, struct.error) as e:
            print(f"[WARNING] skin_maker: the paths of a GIMP file not read: {e}")
    if version >= 18:
        for spot in r.offsets():
            try:
                out.paths.append(_new_path(file, spot))
            except (Damaged, ValueError, struct.error) as e:
                print(f"[WARNING] skin_maker: a path of a GIMP file not read: {e}")
    places: dict = {}
    made, highest = [], 0
    for i, spot in enumerate(layers):
        r = file.at(spot)
        wide, tall, look = r.ints("III")
        name, own = r.text(), r.props()
        hierarchy, mask = r.offset(), r.offset()
        if version >= 20 and r.offsets():
            out.flattened.add("filters")
        progress(i / len(layers))
        if _FLOATING in own:
            out.left_out += 1
            continue
        way = tuple(np.frombuffer(own[_ITEM_PATH], ">u4").tolist()) if _ITEM_PATH in own else (highest,)
        highest += len(way) == 1
        left, top = struct.unpack(">2i", own[_OFFSETS]) if _OFFSETS in own else (0, 0)
        if _GROUP in own:
            layer = GroupLayer(name)
            layer.open = bool(_number(own, _GROUP_FLAGS) & 1)
            places[way] = layer
        else:
            surface, alpha = Surface(width, height, 4, form.bits), look % 2 == 1

            def take(x, y, texels, family=look // 2, alpha=alpha, surface=surface, left=left, top=top):
                rgba = np.full((*texels.shape[:2], 4), full, texels.dtype)
                rgba[..., :3] = texels[..., :3] if family == 0 else texels[..., :1] if family == 1 else palette[np.minimum(texels[..., 0], len(palette) - 1)]
                if alpha:
                    rgba[..., 3] = texels[..., -1]
                surface.write(premultiplied(rgba), left + x, top + y)
            _drawable(file, hierarchy, form, packing, int(alpha), take, (wide, tall))
            layer = PixelLayer(name, surface)
            if b"gimp-text-layer" in bytes(own.get(_PARASITES, b"")):
                out.flattened.add("text")
        number = _number(own, _MODE)
        mode = _OLD_MODES[number] if 0 <= number < len(_OLD_MODES) else _NEW_MODES.get(number, "normal")
        layer.mode = "normal" if mode == "pass" and not isinstance(layer, GroupLayer) else mode
        layer.visible, layer.opacity = bool(_number(own, _VISIBLE, 1)), _opacity(own)
        layer.lock_alpha, layer.lock_pixels = bool(_number(own, _LOCK_ALPHA)), bool(_number(own, _LOCK_CONTENT))
        layer.lock_position = bool(_number(own, _LOCK_POSITION))
        layer.clip = _number(own, _COMPOSITE) == _CLIPPED
        if mask:
            r = file.at(mask)
            size = r.ints("II")
            r.text()
            r.props()
            surface = Surface(width, height, 4, form.bits)

            def take(x, y, texels, surface=surface, left=left, top=top):
                value = texels[..., 0]
                surface.write(np.dstack([value, value, value, np.full_like(value, full)]), left + x, top + y)
            _drawable(file, r.offset(), form, packing, None, take, size)
            layer.mask = MaskLayer(surface, 255 if isinstance(layer, GroupLayer) else 0, layer)
            layer.mask_on = bool(_number(own, _APPLY_MASK, 1))
        made.append((way, layer))
        out.numbers[layer] = _number(own, _TATTOO)
        if _ACTIVE in own:
            out.active = layer
    tops = []
    for way, layer in made:
        parent = places.get(way[:-1]) if len(way) > 1 else None
        if parent is None:
            tops.append(layer)
        else:
            parent.children.append(layer)
            layer.parent = parent

    def turned(several: list) -> list:
        several.reverse()
        for i, layer in enumerate(several):
            if isinstance(layer, GroupLayer):
                turned(layer.children)
            layer.clip = layer.clip and i > 0
        return several
    out.layers = turned(tops)
    for spot in channels:
        r = file.at(spot)
        size = r.ints("II")
        name, own = r.text(), r.props()
        surface = Surface(width, height, 1, form.bits)
        _drawable(file, r.offset(), form, packing, None, lambda x, y, texels: surface.write(np.ascontiguousarray(texels[..., 0]), x, y), size)
        if _SELECTED in own:
            out.selection = surface if surface.cells else None
            continue
        color = tuple(own[_COLOR][:3]) if _COLOR in own else (255, 0, 0)
        out.channels.append(ExtraChannel(name, surface, color, _opacity(own), bool(_number(own, _VISIBLE))))
    progress(1.0)
    return out


def _prop(kind: int, form: str = "", *values) -> bytes:
    data = struct.pack(">" + form, *values)
    return struct.pack(">II", kind, len(data)) + data


def _name(text: str) -> bytes:
    data = text.encode("utf-8") + b"\0"
    return struct.pack(">I", len(data)) + data


class _Out:

    def __init__(self, f, picture, progress: Callable, pack: bool = True):
        self.f, self.picture, self.progress, self.pack = f, picture, progress, zlib.compress if pack else lambda data, _level: bytes(data)
        self.width, self.height, self.kind = picture.width, picture.height, np.dtype("u1" if picture.bits == 8 else "<u2")
        self.pool = ThreadPoolExecutor(WORKERS, thread_name_prefix="xcf")
        self.whole = self.width * self.height <= 8192 * 8192
        self.numbers: dict = getattr(picture, "numbers", {})

    def put(self, at: int, *offsets) -> None:
        here = self.f.tell()
        self.f.seek(at)
        self.f.write(struct.pack(f">{len(offsets)}Q", *offsets))
        self.f.seek(here)

    def texels(self, read: Callable, box: QRect, channels: int) -> int:
        f, width, height, bpp = self.f, box.width(), box.height(), channels * self.kind.itemsize
        start = f.tell()
        level = start + 12 + 16
        columns, rows = -(-width // _SIDE), -(-height // _SIDE)
        f.write(struct.pack(">IIIQQ", width, height, bpp, level, 0) + struct.pack(">II", width, height))
        table = f.tell()
        f.write(bytes(8 * (columns * rows + 1)))

        def row(number):
            tall = min(_SIDE, height - number * _SIDE)
            band = depth.with_bits(read(QRect(box.left(), box.top() + number * _SIDE, width, tall)), 8 * self.kind.itemsize)
            if not band.any():
                return [self.pack(bytes(min(_SIDE, width - x * _SIDE) * tall * bpp), 1) for x in (0, columns - 1)[:columns]] + [None]
            return [self.pack(np.ascontiguousarray(band[:, x * _SIDE:(x + 1) * _SIDE], self.kind), 3) for x in range(columns)]
        offsets, at = [], f.tell()
        step = WORKERS * 4
        for begin in range(0, rows, step):
            for tiles in self.pool.map(row, range(begin, min(rows, begin + step))):
                if tiles[-1] is None:
                    tiles = tiles[:1] * (columns - 1) + [tiles[-2]]
                for data in tiles:
                    offsets.append(at)
                    at += len(data)
                f.write(b"".join(tiles))
        here = f.tell()
        f.seek(table)
        f.write(np.asarray(offsets, ">u8").tobytes())
        f.seek(here)
        return start

    def box(self, surface: Optional[Surface]) -> QRect:
        whole = QRect(0, 0, self.width, self.height)
        if self.whole or surface is None:
            return whole
        found = surface.bounds()
        return QRect(0, 0, 1, 1) if found.isEmpty() else found

    def layer(self, layer: Layer, way: tuple) -> int:
        f, group = self.f, isinstance(layer, GroupLayer)
        box = self._box_of(layer)
        start = f.tell()
        props = [_prop(_OPACITY, "I", round(layer.opacity * 255)), _prop(_FLOAT_OPACITY, "f", layer.opacity), _prop(_VISIBLE, "I", layer.visible),
                 _prop(_LOCK_CONTENT, "I", layer.lock_pixels), _prop(_LOCK_ALPHA, "I", layer.lock_alpha), _prop(_LOCK_POSITION, "I", layer.lock_position),
                 _prop(_APPLY_MASK, "I", layer.mask is not None and layer.mask_on), _prop(_OFFSETS, "ii", box.left(), box.top()),
                 _prop(_MODE, "I", _NUMBERS.get(layer.mode, 28))]
        how = _CLIPPED if layer.clip else 1 if layer.mode != "pass" else 0
        props += [_prop(_COMPOSITE, "i", how), _prop(_COMPOSITE_SPACE, "i", 2 if layer.mode != "pass" else 0), _prop(_BLEND_SPACE, "i", 2 if layer.mode != "pass" else 0)]
        if group:
            props = [_prop(_GROUP), *props, _prop(_GROUP_FLAGS, "I", int(layer.open))]
        if layer in self.numbers:
            props.append(_prop(_TATTOO, "I", self.numbers[layer]))
        if len(way) > 1:
            props.append(_prop(_ITEM_PATH, f"{len(way)}I", *way))
        f.write(struct.pack(">III", box.width(), box.height(), 1) + _name(layer.name) + b"".join(props) + _prop(_END))
        spot = f.tell()
        f.write(bytes(16))
        if group:
            texels = self.texels(lambda area: np.zeros((area.height(), area.width(), 4), np.uint8), box, 4)
        else:
            texels = self.texels(lambda area: straight(layer.surface.read(area)), box, 4)
        mask = 0
        if layer.mask is not None:
            mask, value = f.tell(), layer.mask
            f.write(struct.pack(">II", box.width(), box.height()) + _name(layer.name + " mask") + _prop(_OPACITY, "I", 255) + _prop(_VISIBLE, "I", 1)
                    + _prop(_COLOR, "3B", 0, 0, 0) + _prop(_END))
            inner = f.tell()
            f.write(bytes(8))
            self.put(inner, self.texels(lambda area: _values(value, area), box, 1))
        self.put(spot, texels, mask)
        return start

    def _box_of(self, layer: Layer) -> QRect:
        if not isinstance(layer, GroupLayer):
            return self.box(layer.surface)
        out = QRect()
        for child in layer.children:
            out = out.united(self._box_of(child))
        return QRect(0, 0, 1, 1) if out.isEmpty() else out

    def channel(self, channel: ExtraChannel, selected: bool = False) -> int:
        f, start = self.f, self.f.tell()
        f.write(struct.pack(">II", self.width, self.height) + _name(channel.name) + _prop(_OPACITY, "I", round(channel.opacity * 255))
                + _prop(_VISIBLE, "I", channel.visible) + _prop(_COLOR, "3B", *channel.color) + (_prop(_SELECTED) if selected else b"") + _prop(_END))
        spot = f.tell()
        f.write(bytes(8))
        self.put(spot, self.texels(lambda area: channel.surface.read(area)[..., None], QRect(0, 0, self.width, self.height), 1))
        return start

    def write(self, layers: list) -> None:
        f, picture = self.f, self.picture
        channels, everything = list(getattr(picture, "channels", ())), []
        selection = getattr(picture, "selection", None)
        if selection is not None:
            channels.append(ExtraChannel("Selection Mask", selection))

        def listed(several: list, way: tuple) -> None:
            for i, layer in enumerate(reversed(several)):
                everything.append((layer, (*way, i)))
                if isinstance(layer, GroupLayer):
                    listed(layer.children, (*way, i))
        listed(layers, ())
        props = [_prop(_COMPRESSION, "B", 2 if self.pack is zlib.compress else 0), _prop(_RESOLUTION, "ff", 72.0, 72.0)]
        if picture.guides:
            props.append(struct.pack(">II", _GUIDES, 5 * len(picture.guides)) + b"".join(
                struct.pack(">ib", round(at), 1 if axis == "y" else 2) for axis, at in picture.guides))
        if self.numbers:
            props.append(_prop(_TATTOO, "I", max(self.numbers.values())))
        about = info_text(picture).encode() + b"\0"
        about = _name(INFO) + struct.pack(">II", 1, len(about)) + about
        props.append(struct.pack(">II", _PARASITES, len(about)) + about)
        paths = [p for p in getattr(picture, "paths", ()) if not p.path.isEmpty()]
        if paths:
            data = struct.pack(">III", 1, 0, len(paths)) + b"".join(_path_out(p, i) for i, p in enumerate(paths))
            props.append(struct.pack(">II", _VECTORS, len(data)) + data)
        f.write(b"gimp xcf v011\0" + struct.pack(">IIII", self.width, self.height, 0, 150 if self.kind.itemsize == 1 else 250) + b"".join(props) + _prop(_END))
        table = f.tell()
        f.write(bytes(8 * (len(everything) + 1 + len(channels) + 1)))
        offsets = []
        for i, (layer, way) in enumerate(everything):
            offsets.append(self.layer(layer, way))
            self.progress((i + 1) / (len(everything) + len(channels)))
        offsets.append(0)
        for i, channel in enumerate(channels):
            offsets.append(self.channel(channel, selection is not None and channel is channels[-1]))
            self.progress((len(everything) + i + 1) / (len(everything) + len(channels)))
        self.put(table, *offsets)


def _values(mask: MaskLayer, area: QRect) -> np.ndarray:
    from core.skin_maker.tiles import TILE, keys_in
    out = np.full((area.height(), area.width()), mask.outside, np.uint8 if mask.bits == 8 else np.float32)
    for key in keys_in(area):
        spot = QRect(key[0] * TILE, key[1] * TILE, TILE, TILE).intersected(area)
        value = mask.value(key, 0)
        y, x = spot.top() - key[1] * TILE, spot.left() - key[0] * TILE
        out[spot.top() - area.top():spot.bottom() - area.top() + 1, spot.left() - area.left():spot.right() - area.left() + 1] = (
            value if np.ndim(value) == 0 else value[y:y + spot.height(), x:x + spot.width()])
    return out[..., None]


def _path_out(saved: SavedPath, number: int) -> bytes:
    kinds = QPainterPath.ElementType
    strokes, knots = [], []

    def end():
        nonlocal knots
        if len(knots) > 1:
            closed = len(knots) > 2 and math.dist(knots[0][1], knots[-1][1]) < 1e-3
            if closed:
                knots[0][0] = knots.pop()[0]
            strokes.append((closed, knots))
        knots = []
    path, i = saved.path, 0
    while i < path.elementCount():
        e = path.elementAt(i)
        at = (e.x, e.y)
        if e.type == kinds.MoveToElement:
            end()
            knots = [[at, at, at]]
        elif e.type == kinds.LineToElement:
            knots.append([at, at, at])
        elif e.type == kinds.CurveToElement:
            second, last = path.elementAt(i + 1), path.elementAt(i + 2)
            knots[-1][2] = at
            knots.append([(second.x, second.y), (last.x, last.y), (last.x, last.y)])
            i += 2
        i += 1
    end()
    out = _name(saved.name or "Path") + struct.pack(">5I", number + 1, 0, 0, 0, len(strokes))
    for closed, knots in strokes:
        out += struct.pack(">4I", 1, closed, 2, 3 * len(knots))
        for knot in knots:
            out += b"".join(struct.pack(">I2f", kind, *spot) for kind, spot in zip((1, 0, 1), knot))
    return out


def write_xcf(path: str, picture, progress: Callable = lambda done: None, plain: bool = False) -> set:
    plainer = Plainer(picture.width, picture.height, ("groups", "pass", "masks"), _NUMBERS)
    layers = picture.root.children if plain else with_paint_areas(plainer, picture.root.children)
    with open(path, "wb") as f:
        out = _Out(f, picture, progress, not plain)
        try:
            out.write(layers)
        finally:
            out.pool.shutdown(cancel_futures=True)
    return plainer.notes


__all__ = ["read_xcf", "write_xcf"]
