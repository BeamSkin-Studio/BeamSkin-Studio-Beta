from __future__ import annotations

import os
import threading
import weakref
import zlib
from collections import OrderedDict
from contextlib import contextmanager

import numpy as np
from PySide6.QtCore import QRect
from PySide6.QtGui import QImage, QPainter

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
    data = memoryview(array).cast("B")
    return _zstd.ZstdCompressor(level=1).compress(data) if _zstd else zlib.compress(data, 1)


def _unpack(data: bytes, shape: tuple) -> np.ndarray:
    raw = _zstd.ZstdDecompressor().decompress(data) if _zstd else zlib.decompress(data)
    array = np.frombuffer(raw, np.uint8).reshape(shape)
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

    def touch(self, cell: "Cell") -> None:
        self.order.move_to_end(id(cell))

    def add(self, cell: "Cell") -> None:
        self.order[id(cell)] = weakref.ref(cell)
        self.used += cell.bytes
        while self.used > self.limit and len(self.order) > 64:
            _key, ref = self.order.popitem(last=False)
            old = ref()
            if old is not None and old is not cell:
                self.used -= old.bytes
                old.squeeze()

    def forget(self, key: int, size: int) -> None:
        if self.order.pop(key, None) is not None:
            self.used -= size


BUDGET = _Budget()


class Cell:
    __slots__ = ("_raw", "_packed", "shape", "solid", "_box", "__weakref__")

    def __init__(self, array: np.ndarray, solid=None):
        array.flags.writeable = False
        self._raw, self._packed, self.shape, self.solid, self._box = array, None, array.shape, solid, None
        if solid is None:
            with BUDGET.lock:
                BUDGET.add(self)

    @property
    def bytes(self) -> int:
        size = 1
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
                raw = _unpack(self._packed, self.shape)
                raw.flags.writeable = False
                self._raw = raw
                BUDGET.add(self)
            else:
                BUDGET.touch(self)
            return self._raw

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


_SOLID: dict = {}


def solid_cell(value, channels: int = 4) -> Cell:
    key = (int(value), channels)
    cell = _SOLID.get(key)
    if cell is None:
        if channels == 4:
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
    flat = array.view(np.uint32).reshape(TILE, TILE) if array.ndim == 3 else array
    first = flat[0, 0]
    if first == flat[-1, -1] and first == flat[128, 128] and (flat == first).all():
        return solid_cell(first, 4 if array.ndim == 3 else 1) if first else None
    return Cell(array)


def image_of(array: np.ndarray) -> QImage:
    height, width = array.shape[:2]
    if array.ndim == 3:
        return QImage(array.data, width, height, array.strides[0], QImage.Format.Format_ARGB32_Premultiplied)
    return QImage(array.data, width, height, array.strides[0], QImage.Format.Format_Alpha8)


@contextmanager
def painting(array: np.ndarray, mode=OVER, opacity: float = 1.0):
    image = image_of(array)
    painter = QPainter(image)
    try:
        painter.setCompositionMode(mode)
        painter.setOpacity(opacity)
        yield painter
    finally:
        painter.end()


def draw(target: np.ndarray, source: np.ndarray, mode=OVER, opacity: float = 1.0, x: int = 0, y: int = 0) -> None:
    with painting(target, mode, opacity) as painter:
        painter.drawImage(x, y, image_of(source))


def pixels_of(image: QImage) -> np.ndarray:
    image = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    width, height = image.width(), image.height()
    return np.frombuffer(image.constBits(), np.uint8).reshape(height, image.bytesPerLine())[
        :, :width * 4].reshape(height, width, 4).copy()


def premultiplied(rgba: np.ndarray) -> np.ndarray:
    height, width = rgba.shape[:2]
    source = np.ascontiguousarray(rgba)
    return pixels_of(QImage(source.data, width, height, width * 4, QImage.Format.Format_RGBA8888))


def straight(bgra: np.ndarray) -> np.ndarray:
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
    if array.ndim == 2:
        wide = array.astype(np.uint16)
        rows = wide[0::2] + wide[1::2]
        return ((rows[:, 0::2] + rows[:, 1::2] + 2) >> 2).astype(np.uint8)
    texels = np.ascontiguousarray(array).view(np.uint32)[..., 0]
    a, b = texels[0::2], texels[1::2]
    rows = (a & b) + (((a ^ b) >> 1) & 0x7F7F7F7F)
    a, b = rows[:, 0::2], rows[:, 1::2]
    out = (a | b) - (((a ^ b) >> 1) & 0x7F7F7F7F)
    return np.ascontiguousarray(out).view(np.uint8).reshape(*out.shape, 4)


def mix(old: np.ndarray | None, new: np.ndarray | None, mask: np.ndarray | None) -> np.ndarray:
    if mask is None:
        return empty() if new is None else new.copy()
    out = empty() if new is None else new.copy()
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


def empty(channels: int = 4) -> np.ndarray:
    return np.zeros((TILE, TILE, 4) if channels == 4 else (TILE, TILE), np.uint8)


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
    def __init__(self, width: int, height: int, channels: int = 4):
        self.width, self.height, self.channels = int(width), int(height), channels
        self.cells: dict = {}
        self._mips: list = [None]
        self._lock = threading.RLock()

    @property
    def rect(self) -> QRect:
        return QRect(0, 0, self.width, self.height)

    def size_at(self, level: int) -> tuple:
        return max(1, (self.width + (1 << level) - 1) >> level), max(1, (self.height + (1 << level) - 1) >> level)

    def copy(self) -> "Surface":
        out = Surface(self.width, self.height, self.channels)
        with self._lock:
            out.cells = dict(self.cells)
            out._mips = [None] + [dict(m) for m in self._mips[1:]]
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
            x, y = key[0] * 2, key[1] * 2
            parts = [self.cell((x + dx, y + dy), level - 1) for dy in (0, 1) for dx in (0, 1)]
            first = parts[0]
            if all(part is first for part in parts) and (first is None or first.solid is not None):
                out = first
            else:
                whole = empty(self.channels)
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

    def tile(self, key: tuple, level: int = 0) -> np.ndarray | None:
        cell = self.cell(key, level)
        return None if cell is None else cell.array()

    def put(self, key: tuple, value) -> None:
        cell = value if value is None or isinstance(value, Cell) else make_cell(value)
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
        out = np.zeros((height, width, 4) if self.channels == 4 else (height, width), np.uint8)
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
                    tile = empty(self.channels) if old is None else old.copy()
                    tile[ay0 - ty * TILE:ay1 - ty * TILE, ax0 - tx * TILE:ax1 - tx * TILE] = part
                self.put((tx, ty), tile)

    def fill(self, value) -> None:
        cell = solid_cell(value, self.channels) if value else None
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
        for (tx, ty), cell in self.cells.items():
            if tx not in (left, right) and ty not in (top, bottom):
                continue
            box = cell.box()
            if not box:
                continue
            x0, y0 = min(x0, tx * TILE + box[0]), min(y0, ty * TILE + box[1])
            x1, y1 = max(x1, tx * TILE + box[2]), max(y1, ty * TILE + box[3])
        return QRect(int(x0), int(y0), int(x1 - x0), int(y1 - y0)).intersected(self.rect) if x1 > x0 else QRect()

    def memory(self) -> int:
        return sum(cell.packed_size for cell in set(self.cells.values()))


def from_pixels(array: np.ndarray, width: int = 0, height: int = 0, x: int = 0, y: int = 0) -> Surface:
    out = Surface(width or array.shape[1], height or array.shape[0], 4 if array.ndim == 3 else 1)
    out.write(array, x, y)
    return out
