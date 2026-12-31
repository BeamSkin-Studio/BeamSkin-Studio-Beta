from __future__ import annotations

import os
import threading
import weakref
import zlib
from collections import OrderedDict
from contextlib import contextmanager
from itertools import islice
from typing import Iterable

import numpy as np
from PySide6.QtCore import QRect
from PySide6.QtGui import QImage, QPainter

from core.skin_maker import depth, fast
from core.skin_maker.fast import wide
from core.skin_maker.work import run_all

TILE = 256
MAX_SIDE = 16384

SOURCE = QPainter.CompositionMode.CompositionMode_Source
OVER = QPainter.CompositionMode.CompositionMode_SourceOver
ATOP = QPainter.CompositionMode.CompositionMode_SourceAtop
DEST_IN = QPainter.CompositionMode.CompositionMode_DestinationIn
DEST_OUT = QPainter.CompositionMode.CompositionMode_DestinationOut
PLUS = QPainter.CompositionMode.CompositionMode_Plus

try:
    import zstandard as _zstd
except ImportError:
    _zstd = None


def _pack(array: np.ndarray) -> bytes:
    data = memoryview(np.ascontiguousarray(array)).cast("B")
    return _zstd.ZstdCompressor(level=1).compress(data) if _zstd else zlib.compress(data, 1)


def _unpack(data: bytes, shape: tuple, kind=np.uint8) -> np.ndarray:
    raw = _zstd.ZstdDecompressor().decompress(data) if _zstd else zlib.decompress(data)
    array = np.frombuffer(raw, kind).reshape(shape)
    return array


def _physical_memory() -> int:
    try:
        if os.name == "nt":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                    (name, ctypes.c_ulonglong) for name in "abcdefg"]
            status = Status()
            status.length = ctypes.sizeof(status)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            return int(status.a)
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except Exception:
        return 8 << 30


class _Budget:

    def __init__(self):
        self.limit = min(8 << 30, max(512 << 20, _physical_memory() // 4))
        self.used = 0
        self.lock = threading.RLock()
        self.order: OrderedDict = OrderedDict()
        self._news, self._packer = threading.Event(), None

    def touch(self, cell: "Cell") -> None:
        self.order.move_to_end(id(cell))

    def add(self, cell: "Cell") -> None:
        self.order[id(cell)] = weakref.ref(cell)
        self.used += cell.bytes
        if self.used > self.limit:
            self._make_room(cell)

    def _make_room(self, cell=None) -> None:
        most = self.limit + (self.limit >> 3)
        while self.used > self.limit and len(self.order) > 64:
            key = next(iter(self.order))
            old = self.order[key]()
            if old is not None and old._packed is None and self.used <= most:
                if self._packer is None:
                    self._packer = threading.Thread(target=self._pack_oldest, name="skin-maker-packer", daemon=True)
                    self._packer.start()
                self._news.set()
                return
            del self.order[key]
            if old is not None and old is not cell:
                self.used -= old.bytes
                old.squeeze()

    def _pack_oldest(self) -> None:
        while True:
            self._news.wait()
            self._news.clear()
            while True:
                with self.lock:
                    if self.used <= self.limit:
                        break
                    oldest = [old for ref in islice(self.order.values(), 48) if (old := ref()) is not None and old._packed is None]
                for old in oldest:
                    raw = old._raw
                    if raw is not None and old._packed is None:
                        old._packed = _pack(raw)
                with self.lock:
                    before = self.used
                    self._make_room()
                    if not oldest and self.used == before:
                        break
                del oldest

    def forget(self, key: int, size: int) -> None:
        if self.order.pop(key, None) is not None:
            self.used -= size


BUDGET = _Budget()


class Cell:
    __slots__ = ("_raw", "_packed", "shape", "kind", "solid", "_box", "__weakref__")

    def __init__(self, array: np.ndarray, solid=None):
        array.flags.writeable = False
        self._raw, self._packed, self.shape, self.kind, self.solid, self._box = array, None, array.shape, array.dtype.type, solid, None
        if solid is None:
            with BUDGET.lock:
                BUDGET.add(self)

    @classmethod
    def from_packed(cls, data: bytes, zstd: bool, shape: tuple, bits: int = 8) -> "Cell":
        size = shape[0] * shape[1] * (shape[2] if len(shape) > 2 else 1) * (bits // 8)
        if not zstd or _zstd is None or _zstd.frame_content_size(data) != size:
            raw = _zstd.ZstdDecompressor().decompress(data) if zstd else zlib.decompress(data)
            return cls(np.frombuffer(raw, depth.kind(bits)).reshape(shape).copy())
        cell = cls.__new__(cls)
        cell._raw, cell._packed, cell.shape, cell.kind, cell.solid, cell._box = None, data, shape, depth.kind(bits), None, None
        return cell

    def packed(self) -> bytes:
        raw = self._raw
        return self._packed or _pack(raw)

    @property
    def bits(self) -> int:
        return 8 if self.kind is np.uint8 else 16

    @property
    def full(self) -> bool:
        return self.solid is not None and len(self.shape) == 2 and self.solid == (255 if self.kind is np.uint8 else 65535)

    def with_bits(self, bits: int) -> "Cell":
        if bits == self.bits:
            return self
        if self.solid is None:
            return make_cell(depth.with_bits(self.array(), bits))
        channels = 4 if len(self.shape) > 2 else 1
        if channels == 1:
            return solid_cell(int(depth.with_bits(np.array([self.solid], self.kind), bits)[0]), 1, bits)
        return solid_cell(_number(depth.with_bits(self.array()[0, 0], bits)), 4, bits)

    @property
    def bytes(self) -> int:
        size = self.bits // 8
        for side in self.shape:
            size *= side
        return size

    @property
    def packed_size(self) -> int:
        if self.solid is not None:
            return 0
        return len(self._packed) if self._raw is None else self.bytes

    def array(self) -> np.ndarray:
        if self.solid is not None:
            return self._raw
        with BUDGET.lock:
            if self._raw is None:
                raw = _unpack(self._packed, self.shape, self.kind)
                raw.flags.writeable = False
                self._raw = raw
                BUDGET.add(self)
            else:
                BUDGET.touch(self)
            return self._raw

    def _take(self, raw: np.ndarray) -> None:
        with BUDGET.lock:
            if self._raw is None:
                raw.flags.writeable = False
                self._raw = raw
                BUDGET.add(self)

    def box(self) -> tuple:
        if self._box is None:
            if self.solid is not None:
                self._box = (0, 0, TILE, TILE)
            else:
                array = self.array()
                seen = array[..., 3] != 0 if array.ndim == 3 else array != 0
                rows, columns = np.flatnonzero(seen.any(axis=1)), np.flatnonzero(seen.any(axis=0))
                self._box = (int(columns[0]), int(rows[0]), int(columns[-1]) + 1, int(rows[-1]) + 1) if len(rows) else ()
        return self._box

    def squeeze(self) -> None:
        if self._packed is None:
            self._packed = _pack(self._raw)
        self._raw = None

    def __del__(self):
        try:
            if self.solid is None:
                with BUDGET.lock:
                    BUDGET.forget(id(self), self.bytes)
        except Exception:
            pass


def unpack(cells: Iterable) -> None:
    waiting = [cell for cell in cells if cell is not None and cell._raw is None]
    if len(waiting) > 7:
        for cell, raw in zip(waiting, run_all(lambda cell: _unpack(cell._packed, cell.shape, cell.kind), waiting)):
            cell._take(raw)


_SOLID: dict = {}


def _number(texel: np.ndarray) -> int:
    return int(np.ascontiguousarray(texel).view(np.uint32 if texel.dtype == np.uint8 else np.uint64)[0])


def solid_cell(value, channels: int = 4, bits: int = 8) -> Cell:
    key = (int(value), channels, bits)
    cell = _SOLID.get(key)
    if cell is None:
        if bits > 8:
            array = (np.full((TILE, TILE), key[0], np.uint64).view(np.uint16).reshape(TILE, TILE, 4) if channels == 4
                     else np.full((TILE, TILE), key[0], np.uint16))
        elif channels == 4:
            array = np.full((TILE, TILE), key[0], np.uint32).view(np.uint8).reshape(TILE, TILE, 4)
        else:
            array = np.full((TILE, TILE), key[0], np.uint8)
        if len(_SOLID) > 512:
            _SOLID.clear()
        cell = _SOLID[key] = Cell(array, key[0])
    return cell


def make_cell(array: np.ndarray | None) -> Cell | None:
    if array is None:
        return None
    bits = depth.bits_of(array)
    flat = array.view(np.uint32 if bits == 8 else np.uint64).reshape(TILE, TILE) if array.ndim == 3 else array
    first = flat[0, 0]
    if first == flat[-1, -1] and first == flat[128, 128] and (flat == first).all():
        return solid_cell(first, 4 if array.ndim == 3 else 1, bits) if first else None
    return Cell(array)


_SWAPPED = np.array([2, 1, 0, 3])


def _wide_image(array: np.ndarray) -> tuple:
    if array.ndim == 3:
        texels = np.ascontiguousarray(array[..., _SWAPPED])
    else:
        texels = np.zeros((*array.shape, 4), np.uint16)
        texels[..., 3] = array
    return QImage(texels.data, array.shape[1], array.shape[0], texels.strides[0], QImage.Format.Format_RGBA64_Premultiplied), texels


def image_of(array: np.ndarray) -> QImage:
    height, width = array.shape[:2]
    if array.dtype != np.uint8:
        image, _texels = _wide_image(depth.as_words(array))
        return image.copy()
    if array.ndim == 3:
        return QImage(array.data, width, height, array.strides[0], QImage.Format.Format_ARGB32_Premultiplied)
    return QImage(array.data, width, height, array.strides[0], QImage.Format.Format_Alpha8)


@contextmanager
def painting(array: np.ndarray, mode=OVER, opacity: float = 1.0):
    texels = None
    if array.dtype == np.uint8:
        image = image_of(array)
    else:
        image, texels = _wide_image(array)
    painter = QPainter(image)
    try:
        painter.setCompositionMode(mode)
        painter.setOpacity(opacity)
        yield painter
    finally:
        painter.end()
        if texels is not None:
            array[...] = texels[..., _SWAPPED] if array.ndim == 3 else texels[..., 3]


def draw(target: np.ndarray, source: np.ndarray, mode=OVER, opacity: float = 1.0, x: int = 0, y: int = 0) -> None:
    if target.dtype != np.uint8 or source.dtype != np.uint8:
        _draw_wide(target, source, mode, opacity, x, y)
        return
    with painting(target, mode, opacity) as painter:
        painter.drawImage(x, y, image_of(source))


_LIES_OVER, _ADDS = 0, 7


def _draw_wide(target: np.ndarray, source: np.ndarray, mode, opacity: float, x: int, y: int) -> None:
    if target.dtype == np.uint8:
        draw(target, depth.as_bytes(source), mode, opacity, x, y)
        return
    left, top = max(0, x), max(0, y)
    right, bottom = min(target.shape[1], x + source.shape[1]), min(target.shape[0], y + source.shape[0])
    if right <= left or bottom <= top:
        return
    part, source = target[top:bottom, left:right], depth.as_words(source[top - y:bottom - y, left - x:right - x])
    if mode in (DEST_IN, DEST_OUT):
        if fast.ON and part.ndim == 3:
            wide.masked(part, source, opacity, mode == DEST_OUT)
            return
        light = (source[..., 3] if source.ndim == 3 else source) * np.float32(opacity / 65535)
        light = 1 - light if mode == DEST_OUT else light + np.float32(1 - opacity)
        part[...] = part * (light[..., None] if part.ndim == 3 else light) + np.float32(0.5)
    elif mode in (OVER, ATOP, PLUS) and source.ndim == part.ndim == 3:
        if fast.ON:
            wide.blend(part, source, _ADDS if mode == PLUS else _LIES_OVER, opacity, mode == ATOP)
            return
        below, above = part.astype(np.float32), source * np.float32(1 if mode == PLUS else opacity)
        rest = 1 - above[..., 3:] / 65535
        if mode == ATOP:
            made = above * (below[..., 3:] / 65535) + below * rest
            made[..., 3] = below[..., 3]
        elif mode == PLUS:
            made = below + (np.minimum(above + below, 65535) - below) * np.float32(opacity)
        else:
            made = above + below * rest
        part[...] = np.minimum(made + np.float32(0.5), 65535)
    else:
        with painting(target, mode, opacity) as painter:
            painter.drawImage(left, top, image_of(source))


def finer(new: np.ndarray, old: np.ndarray) -> np.ndarray:
    same = (new == premultiplied(depth.as_bytes(straight(old)))).all(-1)
    out = depth.as_words(new)
    out[same] = old[same]
    return out


def pixels_of(image: QImage, bits: int = 8) -> np.ndarray:
    if bits > 8:
        image = image.convertToFormat(QImage.Format.Format_RGBA64_Premultiplied)
        width, height = image.width(), image.height()
        flat = np.frombuffer(image.constBits(), np.uint16).reshape(height, image.bytesPerLine() // 2)
        return np.ascontiguousarray(flat[:, :width * 4].reshape(height, width, 4)[..., _SWAPPED])
    image = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    width, height = image.width(), image.height()
    return np.frombuffer(image.constBits(), np.uint8).reshape(height, image.bytesPerLine())[
        :, :width * 4].reshape(height, width, 4).copy()


def premultiplied(rgba: np.ndarray) -> np.ndarray:
    if rgba.dtype != np.uint8:
        rgba = depth.fine(rgba)
        if fast.ON:
            return wide.premultiplied(rgba)
        rgba = np.clip(rgba, 0, 255)
        out = np.empty(rgba.shape, np.uint16)
        for i in range(3):
            out[..., 2 - i] = rgba[..., i] * (rgba[..., 3] * np.float32(257 / 255)) + np.float32(0.5)
        out[..., 3] = rgba[..., 3] * np.float32(257) + np.float32(0.5)
        return out
    height, width = rgba.shape[:2]
    source = np.ascontiguousarray(rgba)
    return pixels_of(QImage(source.data, width, height, width * 4, QImage.Format.Format_RGBA8888))


def straight(bgra: np.ndarray) -> np.ndarray:
    if bgra.dtype != np.uint8:
        if fast.ON:
            return wide.straight(depth.as_words(bgra))
        texels = depth.fine(bgra)
        alpha = texels[..., 3:]
        return np.concatenate([np.minimum(texels[..., 2::-1] * 255 / np.maximum(alpha, 1e-6), 255), alpha], -1, dtype=np.float32)
    height, width = bgra.shape[:2]
    source = np.ascontiguousarray(bgra)
    image = QImage(source.data, width, height, width * 4, QImage.Format.Format_ARGB32_Premultiplied)
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    return np.frombuffer(image.constBits(), np.uint8).reshape(height, width, 4).copy()


def premul_value(rgba) -> int:
    r, g, b, a = (int(v) for v in rgba)
    r, g, b = ((v * a + 127) // 255 for v in (r, g, b))
    return a << 24 | r << 16 | g << 8 | b


def _halve(array: np.ndarray) -> np.ndarray:
    if array.dtype != np.uint8:
        exact = array.dtype == np.uint16
        wide_ = array.astype(np.uint32) if exact else array
        rows = wide_[0::2] + wide_[1::2]
        sums = rows[:, 0::2] + rows[:, 1::2]
        return ((sums + 2) >> 2).astype(np.uint16) if exact else sums / 4
    if array.ndim == 2:
        wide = array.astype(np.uint16)
        rows = wide[0::2] + wide[1::2]
        return ((rows[:, 0::2] + rows[:, 1::2] + 2) >> 2).astype(np.uint8)
    if fast.ON:
        return fast.shrunk(array if array.strides[1:] == (4, 1) else np.ascontiguousarray(array))
    texels = np.ascontiguousarray(array).view(np.uint32)[..., 0]
    a, b = texels[0::2], texels[1::2]
    rows = (a & b) + (((a ^ b) >> 1) & 0x7F7F7F7F)
    a, b = rows[:, 0::2], rows[:, 1::2]
    out = (a | b) - (((a ^ b) >> 1) & 0x7F7F7F7F)
    return np.ascontiguousarray(out).view(np.uint8).reshape(*out.shape, 4)


def mix(old: np.ndarray | None, new: np.ndarray | None, mask: np.ndarray | None) -> np.ndarray:
    if mask is None:
        return empty() if new is None else new.copy()
    if new is None:
        new = empty() if old is None else np.zeros_like(old)
    elif old is not None:
        old = depth.like(old, new)
    out = new.copy()
    draw(out, mask, DEST_IN)
    if old is not None:
        rest = old.copy()
        draw(rest, mask, DEST_OUT)
        draw(out, rest, PLUS)
    return out


def cut(array: np.ndarray, mask: np.ndarray, inside: bool = True) -> np.ndarray:
    out = array.copy()
    draw(out, mask, DEST_IN if inside else DEST_OUT)
    return out


def empty(channels: int = 4, bits: int = 8) -> np.ndarray:
    return np.zeros((TILE, TILE, 4) if channels == 4 else (TILE, TILE), depth.kind(bits))


def tile_rect(key: tuple, level: int = 0) -> QRect:
    side = TILE << level
    return QRect(key[0] * side, key[1] * side, side, side)


def keys_in(rect: QRect, level: int = 0) -> list:
    if rect.isEmpty():
        return []
    shift = 8 + level
    x0, x1 = max(0, rect.left()) >> shift, rect.right() >> shift
    y0, y1 = max(0, rect.top()) >> shift, rect.bottom() >> shift
    return [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]


class Surface:
    def __init__(self, width: int, height: int, channels: int = 4, bits: int = 8):
        self.width, self.height, self.channels, self.bits = int(width), int(height), channels, bits
        self.cells: dict = {}
        self._mips: list = [None]
        self._lock = threading.RLock()

    @property
    def rect(self) -> QRect:
        return QRect(0, 0, self.width, self.height)

    def size_at(self, level: int) -> tuple:
        return max(1, (self.width + (1 << level) - 1) >> level), max(1, (self.height + (1 << level) - 1) >> level)

    def copy(self) -> "Surface":
        out = Surface(self.width, self.height, self.channels, self.bits)
        with self._lock:
            out.cells = dict(self.cells)
            out._mips = [None] + [dict(m) for m in self._mips[1:]]
        return out

    def with_bits(self, bits: int, progress=lambda done: None) -> "Surface":
        if bits == self.bits:
            return self
        out = Surface(self.width, self.height, self.channels, bits)
        cells = list({id(cell): cell for cell in self.cells.values()}.values())
        made = {}
        for start in range(0, len(cells), 256):
            some = cells[start:start + 256]
            made.update(zip(map(id, some), [cell.with_bits(bits) for cell in some] if len(some) < 8 else run_all(lambda cell: cell.with_bits(bits), some)))
            progress((start + len(some)) / len(cells))
        out.cells = {key: made[id(cell)] for key, cell in self.cells.items() if made[id(cell)] is not None}
        return out

    def cell(self, key: tuple, level: int = 0) -> Cell | None:
        if level <= 0:
            return self.cells.get(key)
        with self._lock:
            while len(self._mips) <= level:
                self._mips.append({})
            made = self._mips[level]
            if key in made:
                return made[key]
            if fast.ON:
                self.prepare([key], level)
                return made[key]
            x, y = key[0] * 2, key[1] * 2
            parts = [self.cell((x + dx, y + dy), level - 1) for dy in (0, 1) for dx in (0, 1)]
            first = parts[0]
            if all(part is first for part in parts) and (first is None or first.solid is not None):
                out = first
            else:
                whole = empty(self.channels, self.bits)
                half = TILE // 2
                for i, part in enumerate(parts):
                    if part is None:
                        continue
                    dx, dy = i % 2 * half, i // 2 * half
                    whole[dy:dy + half, dx:dx + half] = (
                        part.array()[:half, :half] if part.solid is not None else _halve(part.array()))
                out = make_cell(whole)
            made[key] = out
            return out

    def prepare(self, keys: list, level: int) -> None:
        if not fast.ON:
            return
        if level > 0:
            self._prepare_smaller(keys, level)
        made = self.cells if level <= 0 else self._mips[level]
        unpack(made.get(key) for key in keys)

    def _prepare_smaller(self, keys: list, level: int) -> None:
        with self._lock:
            while len(self._mips) <= level:
                self._mips.append({})
            missing = {key for key in keys if key not in self._mips[level]}
            if not missing:
                return
            todo = [missing]
            for size in range(level - 1, 0, -1):
                made = self._mips[size]
                missing = {spot for x, y in missing for spot in ((2 * x, 2 * y), (2 * x + 1, 2 * y), (2 * x, 2 * y + 1), (2 * x + 1, 2 * y + 1))
                           if spot not in made}
                todo.append(missing)
            for size in range(1, level + 1):
                self._make_smaller(list(todo[level - size]), size)

    def _make_smaller(self, keys: list, level: int) -> None:
        below, made = (self.cells if level == 1 else self._mips[level - 1]), self._mips[level]
        for start in range(0, len(keys), 256):
            jobs, of = [], []
            unpack(below.get((2 * x + dx, 2 * y + dy)) for x, y in keys[start:start + 256] for dx in (0, 1) for dy in (0, 1))
            for key in keys[start:start + 256]:
                x, y = key[0] * 2, key[1] * 2
                four = below.get((x, y)), below.get((x + 1, y)), below.get((x, y + 1)), below.get((x + 1, y + 1))
                first = four[0]
                if (first is None or first.solid is not None) and four[1] is first and four[2] is first and four[3] is first:
                    made[key] = first
                else:
                    of.append(key)
                    jobs.append([None if part is None else part.array() if part.solid is None else part.solid for part in four])
            halved = fast.halved if self.bits == 8 else wide.halved
            for key, texels in zip(of, halved(jobs, self.channels) if jobs else ()):
                made[key] = None if texels is None else solid_cell(texels, self.channels, self.bits) if isinstance(texels, int) else Cell(texels)

    def tile(self, key: tuple, level: int = 0) -> np.ndarray | None:
        cell = self.cell(key, level)
        return None if cell is None else cell.array()

    def put(self, key: tuple, value) -> None:
        if value is not None and not isinstance(value, Cell) and value.dtype != depth.kind(self.bits):
            value = depth.with_bits(value, self.bits)
        cell = value if value is None or isinstance(value, Cell) else make_cell(value)
        if cell is not None and cell.bits != self.bits:
            cell = cell.with_bits(self.bits)
        with self._lock:
            if cell is None:
                self.cells.pop(key, None)
            else:
                self.cells[key] = cell
            x, y = key
            for made in self._mips[1:]:
                x, y = x >> 1, y >> 1
                made.pop((x, y), None)

    def read(self, rect: QRect, level: int = 0) -> np.ndarray:
        width, height = rect.width(), rect.height()
        out = np.zeros((height, width, 4) if self.channels == 4 else (height, width), depth.kind(self.bits))
        left, top = rect.left(), rect.top()
        for ty in range(max(0, top) // TILE, (top + height - 1) // TILE + 1):
            for tx in range(max(0, left) // TILE, (left + width - 1) // TILE + 1):
                array = self.tile((tx, ty), level)
                if array is None:
                    continue
                x0, y0 = max(left, tx * TILE), max(top, ty * TILE)
                x1, y1 = min(left + width, (tx + 1) * TILE), min(top + height, (ty + 1) * TILE)
                out[y0 - top:y1 - top, x0 - left:x1 - left] = array[
                    y0 - ty * TILE:y1 - ty * TILE, x0 - tx * TILE:x1 - tx * TILE]
        return out

    def write(self, array: np.ndarray, x: int = 0, y: int = 0) -> None:
        array = depth.with_bits(array, self.bits)
        height, width = array.shape[:2]
        x0, y0, x1, y1 = max(0, x), max(0, y), min(self.width, x + width), min(self.height, y + height)
        for ty in range(y0 // TILE, (y1 - 1) // TILE + 1) if y1 > y0 else ():
            for tx in range(x0 // TILE, (x1 - 1) // TILE + 1) if x1 > x0 else ():
                ax0, ay0 = max(x0, tx * TILE), max(y0, ty * TILE)
                ax1, ay1 = min(x1, (tx + 1) * TILE), min(y1, (ty + 1) * TILE)
                part = array[ay0 - y:ay1 - y, ax0 - x:ax1 - x]
                if part.shape[:2] == (TILE, TILE):
                    tile = np.ascontiguousarray(part).copy()
                else:
                    old = self.tile((tx, ty))
                    tile = empty(self.channels, self.bits) if old is None else old.copy()
                    tile[ay0 - ty * TILE:ay1 - ty * TILE, ax0 - tx * TILE:ax1 - tx * TILE] = part
                self.put((tx, ty), tile)

    def fill(self, value) -> None:
        if isinstance(value, Cell):
            cell = value.with_bits(self.bits)
        else:
            number = depth.color(value, self.bits) if self.channels == 4 else int(value) * (257 if self.bits > 8 else 1)
            cell = solid_cell(number, self.channels, self.bits) if value else None
        with self._lock:
            self.cells = {} if cell is None else {key: cell for key in keys_in(self.rect)}
            self._mips = [None]
        if cell is not None:
            self._trim()

    def _trim(self) -> None:
        if self.width % TILE == 0 and self.height % TILE == 0:
            return
        for (tx, ty), cell in list(self.cells.items()):
            right, bottom = self.width - tx * TILE, self.height - ty * TILE
            if right < TILE or bottom < TILE:
                array = cell.array().copy()
                array[max(0, bottom):] = 0
                array[:, max(0, right):] = 0
                self.put((tx, ty), array)

    def bounds(self) -> QRect:
        if not self.cells:
            return QRect()
        xs, ys = [k[0] for k in self.cells], [k[1] for k in self.cells]
        left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
        x0, y0, x1, y1 = (right + 1) * TILE, (bottom + 1) * TILE, 0, 0
        outer = [(key, cell) for key, cell in self.cells.items() if key[0] in (left, right) or key[1] in (top, bottom)]
        if fast.ON:
            new = [cell for _key, cell in outer if cell._box is None and cell.solid is None]
            for cell, box in zip(new, boxes([cell.array() for cell in new]) if new else ()):
                cell._box = box
        for (tx, ty), cell in outer:
            box = cell.box()
            if not box:
                continue
            x0, y0 = min(x0, tx * TILE + box[0]), min(y0, ty * TILE + box[1])
            x1, y1 = max(x1, tx * TILE + box[2]), max(y1, ty * TILE + box[3])
        return QRect(int(x0), int(y0), int(x1 - x0), int(y1 - y0)).intersected(self.rect) if x1 > x0 else QRect()

    def memory(self) -> int:
        return sum(cell.packed_size for cell in set(self.cells.values()))


def boxes(tiles: list) -> list:
    return fast.boxes([tile if tile.dtype == np.uint8 else ((tile[..., 3] if tile.ndim == 3 else tile) != 0).view(np.uint8) for tile in tiles])


def from_pixels(array: np.ndarray, width: int = 0, height: int = 0, x: int = 0, y: int = 0) -> Surface:
    out = Surface(width or array.shape[1], height or array.shape[0], 4 if array.ndim == 3 else 1, depth.bits_of(array))
    out.write(array, x, y)
    return out
