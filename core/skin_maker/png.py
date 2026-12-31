from __future__ import annotations

import base64
import struct
import time
import zlib
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np

from core.skin_maker import depth
from core.skin_maker.dds_kinds import one_channel, order
from core.skin_maker.tiles import TILE, straight
from core.skin_maker.work import WORKERS

AUTO, RGBA, RGB, GRAY_ALPHA, GRAY, PALETTE = "auto", "rgba", "rgb", "graya", "gray", "palette"
_TYPES = {GRAY: 0, RGB: 2, PALETTE: 3, GRAY_ALPHA: 4, RGBA: 6}
_CHANNELS = {GRAY: 1, RGB: 3, PALETTE: 1, GRAY_ALPHA: 2, RGBA: 4}
SRGB, SRGB_OLD, PROFILE, NO_SPACE = "srgb", "old", "profile", ""
TEXTS = ("Title", "Author", "Description", "Copyright", "Comment")

_PASSES = ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2))


@dataclass
class Options:
    colors: str = RGBA
    bits: int = 8
    count: int = 256
    dither: bool = True
    level: int = 4
    interlaced: bool = False
    space: str = SRGB
    dpi: float = 0
    backdrop: Optional[tuple] = None
    channel: str = "light"
    texts: dict = field(default_factory=dict)
    date: bool = False

    @property
    def alpha(self) -> bool:
        return self.colors not in (RGB, GRAY)


def _chunk(name: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(data, zlib.crc32(name)))


_PROFILE = (
    "AAACTGxjbXMEQAAAbW50clJHQiBYWVogB+oADAAfAAsADQA4YWNzcE1TRlQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAPbWAAEAAAAA0y1sY21zAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAALZGVzYwAAAQgAAAA2Y3BydAAAAUAAAABMd3RwdAAAAYwAAAAUY2hhZAAAAaAAAAAs"
    "clhZWgAAAcwAAAAUYlhZWgAAAeAAAAAUZ1hZWgAAAfQAAAAUclRSQwAAAggAAAAgZ1RSQwAAAggAAAAgYlRSQwAAAggAAAAgY2hybQAAAigAAAAkbWx1YwAA"
    "AAAAAAABAAAADGVuVVMAAAAaAAAAHABzAFIARwBCACAAYgB1AGkAbAB0AC0AaQBuAABtbHVjAAAAAAAAAAEAAAAMZW5VUwAAADAAAAAcAE4AbwAgAGMAbwBw"
    "AHkAcgBpAGcAaAB0ACwAIAB1AHMAZQAgAGYAcgBlAGUAbAB5WFlaIAAAAAAAAPbWAAEAAAAA0y1zZjMyAAAAAAABDEIAAAXe///zJQAAB5MAAP2Q///7of//"
    "/aIAAAPcAADAblhZWiAAAAAAAABvoAAAOPUAAAOQWFlaIAAAAAAAACSfAAAPhAAAtsNYWVogAAAAAAAAYpcAALeHAAAY2XBhcmEAAAAAAAMAAAACZmYAAPKn"
    "AAANWQAAE9AAAApbY2hybQAAAAAAAwAAAACj1wAAVHsAAEzNAACZmgAAJmYAAA9c")


def _space(kind: str) -> bytes:
    if kind == PROFILE:
        return _chunk(b"iCCP", b"sRGB\0\0" + zlib.compress(base64.b64decode(_PROFILE), 9))
    if kind == SRGB:
        return _chunk(b"sRGB", b"\0")
    if kind == SRGB_OLD:
        return (_chunk(b"sRGB", b"\0") + _chunk(b"gAMA", struct.pack(">I", 45455))
                + _chunk(b"cHRM", struct.pack(">8I", 31270, 32900, 64000, 33000, 30000, 60000, 15000, 6000)))
    return b""


def _text(name: str, text: str) -> bytes:
    text = text.replace("\r\n", "\n")
    key = name.encode("latin-1") + b"\0"
    try:
        plain = text.encode("latin-1")
    except UnicodeEncodeError:
        data = text.encode("utf-8")
        packed = len(data) > 1024
        return _chunk(b"iTXt", key + bytes([packed, 0]) + b"\0\0" + (zlib.compress(data, 9) if packed else data))
    return _chunk(b"zTXt", key + b"\0" + zlib.compress(plain, 9)) if len(plain) > 1024 else _chunk(b"tEXt", key + plain)


def _about(options: Options) -> bytes:
    out = b""
    if options.dpi > 0:
        out += _chunk(b"pHYs", struct.pack(">2IB", *[max(1, round(options.dpi / 0.0254))] * 2, 1))
    if options.date:
        now = time.gmtime()
        out += _chunk(b"tIME", struct.pack(">H5B", *now[:5], min(now[5], 59)))
        out += _text("Creation Time", time.strftime("%Y-%m-%dT%H:%M:%SZ", now))
    for name, text in options.texts.items():
        if text.strip():
            out += _text(name, text.strip())
    if out:
        out += _text("Software", "BeamSkin Studio")
    return out


def _changes(texels: np.ndarray) -> np.ndarray:
    flat = np.ascontiguousarray(texels).view(np.uint32).reshape(-1)
    keep = np.ones(len(flat), bool)
    np.not_equal(flat[1:], flat[:-1], out=keep[1:])
    return flat[keep]


class _Look:
    MANY = 256

    def __init__(self):
        self.opaque = self.gray = True
        self.depth = 1
        self.colors: Optional[np.ndarray] = np.empty(0, np.uint32)
        self.wide = False

    def add(self, texels: np.ndarray) -> None:
        if texels.dtype != np.uint8:
            words, texels = depth.as_words(texels), depth.as_bytes(texels)
            if self.wide or (words != depth.as_words(texels)).any():
                self.wide, self.colors, self.depth, texels = True, None, 16, words
        full = 255 if texels.dtype == np.uint8 else 65535
        self.opaque = self.opaque and bool((texels[..., 3] == full).all())
        self.gray = self.gray and bool((texels[..., 0] == texels[..., 1]).all() and (texels[..., 0] == texels[..., 2]).all())
        if self.colors is not None:
            some = _changes(texels)
            found = np.unique(some[:4096])
            if len(found) <= self.MANY:
                found = np.unique(np.concatenate([self.colors, some]))
            self.colors = found if len(found) <= self.MANY else None
        if self.gray and self.depth < 8:
            shades = np.flatnonzero(np.bincount(texels[..., 0].reshape(-1), minlength=256))
            while self.depth < 8 and (shades % (255 // ((1 << self.depth) - 1))).any():
                self.depth *= 2

    def chosen(self) -> tuple:
        if self.wide:
            return ((GRAY if self.opaque else GRAY_ALPHA) if self.gray else RGB if self.opaque else RGBA), 16
        palette = 8 if self.colors is None else _palette_bits(len(self.colors))
        if self.gray and self.opaque and (self.colors is None or self.depth <= palette):
            return GRAY, self.depth
        if self.colors is not None:
            return PALETTE, 8
        if self.gray:
            return GRAY_ALPHA, 8
        return (RGB if self.opaque else RGBA), 8


def _palette_bits(count: int) -> int:
    return 1 if count <= 2 else 2 if count <= 4 else 4 if count <= 16 else 8


class _Cells:

    def __init__(self, opaque: bool):
        self.bits = (6, 6, 6, 0) if opaque else (5, 5, 5, 4)
        size = 1 << sum(self.bits)
        self.count, self.sums = np.zeros(size, np.int64), np.zeros((4, size), np.float64)

    def of(self, texels: np.ndarray) -> np.ndarray:
        out = np.zeros(texels.shape[:-1], np.uint32)
        for i, bits in enumerate(self.bits):
            if bits:
                most = (1 << bits) - 1
                out = out << np.uint32(bits) | (texels[..., i].astype(np.uint32) * most + 127) // 255
        return out

    def middles(self, cells: np.ndarray) -> np.ndarray:
        out, at = np.full((len(cells), 4), 255, np.float32), 0
        for i in range(3, -1, -1):
            if self.bits[i]:
                most = (1 << self.bits[i]) - 1
                out[:, i] = (cells >> at & most) * (255 / most)
                at += self.bits[i]
        return out

    def add(self, texels: np.ndarray) -> None:
        cells = self.of(texels).reshape(-1)
        size = len(self.count)
        self.count += np.bincount(cells, minlength=size)
        for i in range(4):
            self.sums[i] += np.bincount(cells, texels[..., i].reshape(-1), size)


def _apart(colors: np.ndarray) -> np.ndarray:
    out = colors.astype(np.float32).copy()
    out[:, :3] *= out[:, 3:] / 255
    return out * np.array([0.8, 1.2, 0.6, 1.0], np.float32)


def _next_to(places: np.ndarray, palette: np.ndarray) -> np.ndarray:
    out, squares = np.empty(len(places), np.int64), (palette * palette).sum(1)
    for at in range(0, len(places), 16384):
        out[at:at + 16384] = (squares - 2 * places[at:at + 16384] @ palette.T).argmin(1)
    return out


def _made_palette(cells: _Cells, count: int) -> np.ndarray:
    used = np.flatnonzero(cells.count)
    weight = cells.count[used].astype(np.float64)
    colors = (cells.sums[:, used] / weight).T
    places = _apart(colors).astype(np.float64)

    def box(members):
        part, w = places[members], weight[members]
        middle = (part * w[:, None]).sum(0) / w.sum()
        spread = ((part - middle) ** 2 * w[:, None]).sum(0)
        return spread.max(), int(spread.argmax()), middle, members
    boxes = [box(np.arange(len(used)))]
    while len(boxes) < count:
        widest = max(range(len(boxes)), key=lambda i: boxes[i][0])
        spread, axis, middle, members = boxes[widest]
        if spread <= 1e-6:
            break
        below = places[members, axis] <= middle[axis]
        boxes[widest] = box(members[below])
        boxes.append(box(members[~below]))
    palette = np.array([b[2] for b in boxes])
    for _ in range(6 if len(used) > len(boxes) else 0):
        nearest = _next_to(places.astype(np.float32), palette.astype(np.float32))
        total = np.bincount(nearest, weight, len(palette))
        there = total > 0
        for i in range(4):
            palette[there, i] = np.bincount(nearest, places[:, i] * weight, len(palette))[there] / total[there]
    nearest = _next_to(places.astype(np.float32), palette.astype(np.float32))
    total = np.bincount(nearest, weight, len(palette))
    there = total > 0
    out = np.stack([np.bincount(nearest, colors[:, i] * weight, len(palette))[there] / total[there] for i in range(4)], 1)
    return np.unique(np.clip(out + 0.5, 0, 255).astype(np.uint8), axis=0)


class _Palette:

    def __init__(self, colors: np.ndarray, cells: Optional[_Cells], dither: bool):
        self.colors = colors[np.argsort(colors[:, 3], kind="stable")]
        self._cells, self._table = cells, None
        self.bits = _palette_bits(len(colors))
        self._push = 0.0
        if cells is None:
            numbers = np.ascontiguousarray(self.colors).view(np.uint32)[:, 0]
            self._order = np.argsort(numbers)
            self._numbers = numbers[self._order]
            return
        self._table = np.full(len(cells.count), -1, np.int16)
        if dither:
            self._push = min(64.0, 160 / max(2, len(colors)) ** (1 / 3))

    def of(self, texels: np.ndarray, top: int) -> np.ndarray:
        if self._cells is None:
            flat = np.ascontiguousarray(texels).view(np.uint32)[..., 0]
            return self._order[np.searchsorted(self._numbers, flat)].astype(np.uint8)
        if self._push:
            shift = ((order(top, *texels.shape[:2]) - 0.5) * self._push).astype(np.int16)
            colors = np.clip(texels[..., :3] + shift[..., None], 0, 255).astype(np.uint8)
            texels = np.concatenate([colors, texels[..., 3:]], -1)
        cells = self._cells.of(texels)
        new = np.unique(cells[self._table[cells] < 0])
        if len(new):
            self._table[new] = _next_to(_apart(self._cells.middles(new)), _apart(self.colors))
        return self._table[cells].astype(np.uint8)

    def chunks(self) -> bytes:
        alphas = self.colors[:, 3][self.colors[:, 3] < 255]
        return _chunk(b"PLTE", self.colors[:, :3].tobytes()) + (_chunk(b"tRNS", alphas.tobytes()) if len(alphas) else b"")


def _shades(gray: np.ndarray, bits: int, dither: bool, top: int) -> np.ndarray:
    most = (1 << bits) - 1
    push = order(top, *gray.shape) if dither else np.float32(0.5)
    return np.minimum((gray * np.float32(most / 255) + push * np.float32(0.9999)).astype(np.uint8), most)


def _joined(values: np.ndarray, bits: int) -> np.ndarray:
    each = 8 // bits
    rows, columns = values.shape
    full = np.zeros((rows, -(-columns // each) * each), np.uint8)
    full[:, :columns] = values
    out = np.zeros((rows, full.shape[1] // each), np.uint8)
    for i in range(each):
        out |= full[:, i::each] << (8 - bits * (i + 1))
    return out


def _filtered(raw: np.ndarray, above: np.ndarray, back: int, how: str) -> np.ndarray:
    rows, size = raw.shape
    out = np.empty((rows, size + 1), np.uint8)
    if how == "none":
        out[:, 0], out[:, 1:] = 0, raw
        return out
    up = np.concatenate([above[None], raw[:-1]])
    if how == "up":
        out[:, 0] = 2
        np.subtract(raw, up, out=out[:, 1:])
        return out
    some = max(1, (1 << 18) // size)
    for at in range(0, rows, some):
        _best_of_five(raw[at:at + some], up[at:at + some], back, out[at:at + some])
    return out


def _best_of_five(raw: np.ndarray, up: np.ndarray, back: int, out: np.ndarray) -> None:
    left, corner = np.zeros_like(raw), np.zeros_like(raw)
    left[:, back:], corner[:, back:] = raw[:, :-back], up[:, :-back]
    a, b, c = left.astype(np.int16), up.astype(np.int16), corner.astype(np.int16)
    pa, pb = np.abs(b - c), np.abs(a - c)
    pc = np.abs(a + b - 2 * c)
    paeth = np.where((pa <= pb) & (pa <= pc), left, np.where(pb <= pc, up, corner))
    least = None
    for number, guess in enumerate((None, left, up, ((a + b) >> 1).astype(np.uint8), paeth)):
        made = raw if guess is None else raw - guess
        cost = np.minimum(made, 0 - made).sum(1, dtype=np.int64)
        if least is None:
            least, out[:, 0], out[:, 1:] = cost, 0, made
            continue
        better = np.flatnonzero(cost < least)
        out[better, 0], out[better, 1:], least[better] = number, made[better], cost[better]


def _both(first: int, second: int, size: int) -> int:
    base = 65521
    a, b = first & 0xFFFF, first >> 16
    c, d = second & 0xFFFF, second >> 16
    return (a + c - 1) % base | ((b + d + size % base * (a - 1)) % base) << 16


def write(path: str, width: int, height: int, rows: Callable, progress: Callable = lambda done: None,
          options: Optional[Options] = None) -> None:
    options = options or Options()
    kind, bits, palette = options.colors, options.bits, None
    auto = kind == AUTO

    def bands(from_: float, to: float):
        for top in range(0, height, TILE):
            count = min(TILE, height - top)
            yield top, straight(rows(top, count))
            progress(from_ + (to - from_) * (top + count) / height)
    begin = 0.0
    if kind in (AUTO, PALETTE):
        look = _Look()
        look.gray = auto
        for _top, texels in bands(0, 0.3):
            look.add(texels if auto else depth.as_bytes(texels))
            if look.colors is None and not look.opaque and not look.gray:
                break
        begin = 0.3
        if auto:
            kind, bits = look.chosen()
        if kind == PALETTE:
            if look.colors is not None and (auto or len(look.colors) <= options.count):
                colors = np.ascontiguousarray(look.colors).view(np.uint8).reshape(-1, 4)
                palette = _Palette(colors, None, False)
            else:
                cells = _Cells(look.opaque)
                for _top, texels in bands(0.3, 0.5):
                    cells.add(depth.as_bytes(texels))
                palette = _Palette(_made_palette(cells, max(2, options.count)), cells, options.dither)
                begin = 0.5
            bits = palette.bits
    elif kind == GRAY:
        bits = bits if bits in (1, 2, 4, 16) else 8
    else:
        bits = 16 if bits == 16 else 8
    back = max(1, _CHANNELS[kind] * bits // 8)

    def packed(texels: np.ndarray, top: int) -> np.ndarray:
        fine = bits == 16 and texels.dtype != np.uint8
        if not fine:
            texels = depth.as_bytes(texels)
        if kind == PALETTE:
            return palette.of(texels, top)[..., None]
        if kind in (GRAY, GRAY_ALPHA):
            gray = one_channel(texels, options.channel)
            if bits < 8:
                return _shades(gray, bits, options.dither, top)[..., None]
            made = gray[..., None] if kind == GRAY else np.stack([gray, texels[..., 3]], -1)
        else:
            made = texels if kind == RGBA else texels[..., :3]
        if fine:
            return np.ascontiguousarray(depth.as_words(made).astype(">u2")).view(np.uint8)
        return np.repeat(made, 2, -1) if bits == 16 else made

    how = "none" if kind == PALETTE or bits < 8 or not options.level else "best" if options.level >= 6 else "up"

    def squeeze(raw, above, last):
        lines = _filtered(raw, above, back, how)
        packer = zlib.compressobj(options.level, zlib.DEFLATED, -15)
        return packer.compress(lines) + packer.flush(zlib.Z_FINISH if last else zlib.Z_SYNC_FLUSH), zlib.adler32(lines), lines.size

    head = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">2I5B", width, height, bits, _TYPES[kind], 0, 0, options.interlaced))
    head += _space(options.space) + (palette.chunks() if palette else b"")
    if options.backdrop is not None and palette is None:
        r, g, b = options.backdrop
        if kind in (GRAY, GRAY_ALPHA):
            shade = int(one_channel(np.array([[[r, g, b, 255]]], np.uint8))[0, 0])
            head += _chunk(b"bKGD", struct.pack(">H", shade * 257 if bits == 16 else round(shade * ((1 << bits) - 1) / 255)))
        else:
            head += _chunk(b"bKGD", struct.pack(">3H", *(v * 257 if bits == 16 else v for v in (r, g, b))))
    head += _about(options)
    passes = _PASSES if options.interlaced else ((0, 0, 1, 1),)
    above: list = [None] * len(passes)
    waiting: deque = deque()
    kept: list = [[] for _ in passes]
    check, first = 1, True
    with open(path, "wb") as f, ThreadPoolExecutor(WORKERS, thread_name_prefix="png") as pool:
        f.write(head)

        def store(made: tuple):
            nonlocal check, first
            data, part, size = made
            check = _both(check, part, size)
            f.write(_chunk(b"IDAT", (b"\x78\x5e" if first else b"") + data))
            first = False
        for top, texels in bands(begin, 1.0):
            values = packed(texels, top)
            for i, (x, y, right, down) in enumerate(passes):
                part = values[y::down, x::right]
                if not part.size:
                    continue
                raw = _joined(part[..., 0], bits) if bits < 8 else np.ascontiguousarray(part).reshape(len(part), -1)
                before = np.zeros(raw.shape[1], np.uint8) if above[i] is None else above[i]
                above[i] = raw[-1].copy()
                job = pool.submit(squeeze, raw, before, not options.interlaced and top + len(texels) >= height)
                (kept[i] if options.interlaced else waiting).append(job)
            while len(waiting) > WORKERS * 2:
                store(waiting.popleft().result())
        for job in [job for jobs in kept for job in jobs] or waiting:
            store(job.result())
        if options.interlaced:
            f.write(_chunk(b"IDAT", b"\x03\x00"))
        f.write(_chunk(b"IDAT", struct.pack(">I", check)) + _chunk(b"IEND", b""))
