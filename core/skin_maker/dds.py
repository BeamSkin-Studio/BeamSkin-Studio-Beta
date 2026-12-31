from __future__ import annotations

import os
import struct
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np

from core.skin_maker import depth, fast
from core.skin_maker.dds_kinds import KINDS, Kind, fine_from_light, from_light, light_of, one_channel, pack
from core.skin_maker.tiles import _halve, straight

BC7, BC3, BC1, RGBA = "bc7", "bc3", "bc1", "rgba"
BAND = 256
_CHUNK = 4096
_WORKERS = max(2, min(12, (os.cpu_count() or 4) - 1))
FLAT, CUBE, ARRAY, VOLUME = "flat", "cube", "array", "volume"
FAST, MEDIUM, SLOW = "fast", "medium", "slow"
SPEEDS = (FAST, MEDIUM, SLOW)
SPEEDY = ("bc7", "bc3", "bc2", "bc1", "bc1a")
VOLUME_SIDE = 2048


def _lanczos(taps: int) -> tuple:
    at = np.arange(taps) - (taps - 1) / 2
    return tuple(np.sinc(at / 2) * np.sinc(at / (taps / 2)))


SCALINGS = {"box": (1, 1), "triangle": (1, 3, 3, 1), "sharp": _lanczos(12), "nearest": (1, 0)}


@dataclass
class Options:
    kind: str = BC7
    color: bool = True
    old: Optional[bool] = None
    levels: int = 0
    scaling: str = "box"
    light: bool = False
    speed: str = FAST
    dither: bool = False
    channel: str = "light"
    premultiplied: bool = False
    contents: str = FLAT

    @property
    def old_header(self) -> bool:
        kind = KINDS[self.kind]
        if self.contents == ARRAY or kind.old is None:
            return False
        return not kind.dxgi or (not kind.block if self.old is None else self.old)

    @property
    def marked(self) -> bool:
        return self.color and bool(KINDS[self.kind].marked) and not self.old_header

    @property
    def for_skins(self) -> bool:
        return self.kind in (BC7, BC3, BC1) and self.marked and self.levels == 0 and self.contents == FLAT and not self.premultiplied


def is_power_of_two(value: int) -> bool:
    return value > 0 and value & (value - 1) == 0


if fast.ON:
    from core.skin_maker.fast import blocks as _careful


def _blocks_of(texels: np.ndarray) -> np.ndarray:
    height, width = texels.shape[:2]
    return texels.reshape(height // 4, 4, width // 4, 4, 4).swapaxes(1, 2).reshape(-1, 16, 4)


def _line(points: np.ndarray) -> tuple:
    middle = points.mean(1, keepdims=True)
    offset = points - middle
    spread = np.einsum("bic,bid->bcd", offset, offset)
    axis = np.einsum("bcc->bc", spread)
    axis = np.take_along_axis(spread, axis.argmax(1)[:, None, None], 1)[:, 0]
    for _ in range(4):
        axis = np.einsum("bcd,bd->bc", spread, axis)
        axis /= np.abs(axis).max(1, keepdims=True) + 1e-12
    axis /= np.sqrt((axis * axis).sum(1, keepdims=True)) + 1e-12
    along = np.einsum("bic,bc->bi", offset, axis)
    return (middle[:, 0] + along.min(1)[:, None] * axis, middle[:, 0] + along.max(1)[:, None] * axis)


def _steps(points, first, last, count: int) -> np.ndarray:
    way = last - first
    along = np.einsum("bic,bc->bi", points - first[:, None], way)
    along /= (way * way).sum(1)[:, None] + 1e-9
    return np.clip(along * (count - 1) + 0.5, 0, count - 1).astype(np.uint8)


def _refit(points, part) -> tuple:
    rest = 1 - part
    aa, bb, ab = (rest * rest).sum(1), (part * part).sum(1), (rest * part).sum(1)
    size = aa * bb - ab * ab
    fine = size > 1e-4
    size = np.where(fine, size, 1)[:, None]
    x, y = np.einsum("bi,bic->bc", rest, points), np.einsum("bi,bic->bc", part, points)
    return ((x * bb[:, None] - y * ab[:, None]) / size, (y * aa[:, None] - x * ab[:, None]) / size, fine)


def _solid_table() -> np.ndarray:
    ends = np.arange(128)
    wide = ends << 1 | ends >> 6
    made = (43 * wide[:, None] + 21 * wide[None] + 32) >> 6
    apart = np.abs(ends[:, None] - ends[None])
    out = np.zeros((256, 2), np.uint64)
    for value in range(256):
        cost = np.abs(made - value) * 1000 + apart
        out[value] = np.unravel_index(cost.argmin(), cost.shape)
    return out


_SOLID7 = _solid_table()
_ONES = sum(1 << (1 + 2 * i) for i in range(15)) | 1


def _bc7_solid(colors: np.ndarray) -> np.ndarray:
    ends = _SOLID7[colors[:, :3]]
    alpha = colors[:, 3].astype(np.uint64)
    low = np.full(len(colors), 32, np.uint64)
    for channel in range(3):
        low |= ends[:, channel, 0] << np.uint64(8 + 14 * channel) | ends[:, channel, 1] << np.uint64(15 + 14 * channel)
    low |= alpha << np.uint64(50) | alpha << np.uint64(58)
    high = alpha >> np.uint64(6) | np.uint64(_ONES << 2 | _ONES << 33)
    return np.stack([low, high], 1)


_WEIGHTS = np.array([0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64], np.float32) / 64


def _bc7_ends(ends: np.ndarray, opaque: np.ndarray) -> tuple:
    ends = np.clip(ends, 0, 255)
    even = np.clip(np.floor(ends / 2 + 0.5), 0, 127)
    odd = np.clip(np.floor((ends - 1) / 2 + 0.5), 0, 127)
    worse = ((even * 2 - ends) ** 2).sum(1) > ((odd * 2 + 1 - ends) ** 2).sum(1)
    bit = worse | opaque
    seven = np.where(bit[:, None], odd, even)
    return seven, bit, seven * 2 + bit[:, None]


def _bc7(blocks: np.ndarray) -> np.ndarray:
    points = blocks.astype(np.float32)
    opaque = (blocks[..., 3] == 255).all(1)
    first, last = _line(points)
    part = _WEIGHTS[_steps(points, first, last, 16)]
    better_first, better_last, fine = _refit(points, part)
    first = np.where(fine[:, None], better_first, first)
    last = np.where(fine[:, None], better_last, last)
    a, abit, a8 = _bc7_ends(first, opaque)
    b, bbit, b8 = _bc7_ends(last, opaque)
    steps = _steps(points, a8, b8, 16)
    turn = steps[:, 0] > 7
    steps = np.where(turn[:, None], 15 - steps, steps).astype(np.uint64)
    a, b = np.where(turn[:, None], b, a).astype(np.uint64), np.where(turn[:, None], a, b).astype(np.uint64)
    abit, bbit = np.where(turn, bbit, abit).astype(np.uint64), np.where(turn, abit, bbit).astype(np.uint64)
    low = np.full(len(blocks), 64, np.uint64)
    for channel in range(4):
        low |= a[:, channel] << np.uint64(7 + 14 * channel) | b[:, channel] << np.uint64(14 + 14 * channel)
    low |= abit << np.uint64(63)
    high = bbit | steps[:, 0] << np.uint64(1)
    for i in range(1, 16):
        high |= steps[:, i] << np.uint64(4 * i)
    return np.stack([low, high], 1)


def _to_565(ends: np.ndarray) -> tuple:
    scale = np.array([31, 63, 31], np.float32) / 255
    small = np.clip(ends * scale + 0.5, 0, [31, 63, 31]).astype(np.uint32)
    code = small[:, 0] << 11 | small[:, 1] << 5 | small[:, 2]
    r, g, b = small.T
    return code, np.stack([r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2], 1).astype(np.float32)


def _bc1(blocks: np.ndarray) -> np.ndarray:
    points = blocks[..., :3].astype(np.float32)
    first, last = _line(points)
    part = _steps(points, first, last, 4) / np.float32(3)
    better_first, better_last, fine = _refit(points, part)
    first = np.where(fine[:, None], better_first, first)
    last = np.where(fine[:, None], better_last, last)
    a, _ = _to_565(first)
    b, _ = _to_565(last)
    a, b = np.maximum(a, b), np.minimum(a, b)

    def wide(code):
        r, g, b_ = code >> 11, code >> 5 & 63, code & 31
        return np.stack([r << 3 | r >> 2, g << 2 | g >> 4, b_ << 3 | b_ >> 2], 1).astype(np.float32)
    steps = _steps(points, wide(a), wide(b), 4)
    steps[a == b] = 0
    codes = np.array([0, 2, 3, 1], np.uint32)[steps]
    bits = np.zeros(len(blocks), np.uint32)
    for i in range(16):
        bits |= codes[:, i] << np.uint32(2 * i)
    return (a | b << np.uint32(16)).astype(np.uint64) | bits.astype(np.uint64) << np.uint64(32)


def _bc4(values: np.ndarray) -> np.ndarray:
    high, low = values.max(1), values.min(1)
    if values.dtype != np.uint8:
        high, low = np.ceil(high - np.float32(0.02)), np.floor(low + np.float32(0.02))
    room = np.maximum(high.astype(np.float32) - low, 1)[:, None]
    steps = np.clip((high[:, None] - values.astype(np.float32)) / room * 7 + 0.5, 0, 7).astype(np.uint8)
    codes = np.array([0, 2, 3, 4, 5, 6, 7, 1], np.uint64)[steps]
    codes[high == low] = 0
    out = high.astype(np.uint64) | low.astype(np.uint64) << np.uint64(8)
    for i in range(16):
        out |= codes[:, i] << np.uint64(16 + 3 * i)
    return out


def _bc4_signed(values: np.ndarray) -> np.ndarray:
    values = np.maximum(values, 1)
    out = _bc4(values)
    return out ^ np.uint64(0x8080)


def _bc1_holes(blocks: np.ndarray) -> np.ndarray:
    out, seen = _bc1(blocks), blocks[..., 3] >= 128
    some = np.flatnonzero(~seen.all(1))
    if not len(some):
        return out
    seen, points = seen[some], blocks[some, :, :3].astype(np.float32)
    count = seen.sum(1)
    mean = (points * seen[..., None]).sum(1) / np.maximum(count, 1)[:, None]
    points = np.where(seen[..., None], points, mean[:, None])
    first, last = _line(points)
    a, a8 = _to_565(first)
    b, b8 = _to_565(last)
    turn = a > b
    a, b = np.where(turn, b, a), np.where(turn, a, b)
    a8, b8 = np.where(turn[:, None], b8, a8), np.where(turn[:, None], a8, b8)
    codes = np.array([0, 2, 1], np.uint32)[_steps(points, a8, b8, 3)]
    codes[~seen] = 3
    bits = np.zeros(len(some), np.uint32)
    for i in range(16):
        bits |= codes[:, i] << np.uint32(2 * i)
    empty = count == 0
    a[empty] = b[empty] = 0
    out[some] = (a | b << np.uint32(16)).astype(np.uint64) | bits.astype(np.uint64) << np.uint64(32)
    return out


def _bc2_alpha(values: np.ndarray) -> np.ndarray:
    steps = ((values.astype(np.uint64) * 15 + 127) // 255).astype(np.uint64)
    out = np.zeros(len(values), np.uint64)
    for i in range(16):
        out |= steps[:, i] << np.uint64(4 * i)
    return out


def _bc6h(blocks: np.ndarray, color: bool) -> np.ndarray:
    light = light_of(blocks[..., :3]) if color else blocks[..., :3] * np.float32(1 / 255)
    points = light.astype(np.float16).view(np.uint16).astype(np.float32) * np.float32(64 / 31)
    first, last = _line(points)
    part = _WEIGHTS[_steps(points, first, last, 16)]
    better_first, better_last, fine = _refit(points, part)
    first = np.where(fine[:, None], better_first, first)
    last = np.where(fine[:, None], better_last, last)
    a, b = (np.clip(np.floor((end - 32) / 64 + 0.5), 0, 495) for end in (first, last))
    steps = _steps(points, np.where(a > 0, a * 64 + 32, 0), np.where(b > 0, b * 64 + 32, 0), 16)
    turn = steps[:, 0] > 7
    steps = np.where(turn[:, None], 15 - steps, steps).astype(np.uint64)
    a, b = np.where(turn[:, None], b, a).astype(np.uint64), np.where(turn[:, None], a, b).astype(np.uint64)
    low = np.full(len(blocks), 3, np.uint64)
    for channel in range(3):
        low |= a[:, channel] << np.uint64(5 + 10 * channel) | b[:, channel] << np.uint64(35 + 10 * channel)
    high = b[:, 2] >> np.uint64(9) | steps[:, 0] << np.uint64(1)
    for i in range(1, 16):
        high |= steps[:, i] << np.uint64(4 * i)
    return np.stack([low, high], 1)


def _bc7_blocks(part: np.ndarray, speed: str) -> np.ndarray:
    words = np.ascontiguousarray(part).view(np.uint32)[..., 0]
    same = (words == words[:, :1]).all(1)
    made = np.empty((len(part), 2), np.uint64)
    if same.any():
        made[same] = _bc7_solid(part[same, 0])
    if not same.all():
        made[~same] = _bc7(part[~same]) if speed == FAST else _careful.bc7(part[~same], speed == SLOW)
    return made


def _compressed(part: np.ndarray, options: Options) -> np.ndarray:
    kind, speed = options.kind, options.speed if fast.ON else FAST
    if kind == BC7:
        return _bc7_blocks(part, speed)
    if kind == "bc6h":
        return _bc6h(part, options.color)
    if kind in ("bc4", "bc4s"):
        return (_bc4 if kind == "bc4" else _bc4_signed)(one_channel(part, options.channel))[:, None]
    if kind in ("bc5", "bc5s"):
        one = _bc4 if kind == "bc5" else _bc4_signed
        return np.stack([one(part[..., 0]), one(part[..., 1])], 1)
    if kind == "bc1a":
        return (_bc1_holes(part) if speed == FAST else _careful.bc1(part, speed == SLOW, True, True))[:, None]
    colors = _bc1(part) if speed == FAST else _careful.bc1(part, speed == SLOW, three=kind == BC1)
    if kind == BC1:
        return colors[:, None]
    return np.stack([_bc4(part[..., 3]) if kind == BC3 else _bc2_alpha(part[..., 3]), colors], 1)


def encode(texels: np.ndarray, kind: str, options: Optional[Options] = None, top: int = 0) -> bytes:
    options = options or Options(kind)
    if not KINDS[kind].block:
        return pack(texels, KINDS[kind], options.channel, options.color, options.dither, top)
    if not KINDS[kind].deep:
        texels = depth.as_bytes(texels)
    blocks = _blocks_of(texels)
    out = np.empty((len(blocks), KINDS[kind].bits // 4), np.uint64)
    for at in range(0, len(blocks), _CHUNK):
        out[at:at + _CHUNK] = _compressed(blocks[at:at + _CHUNK], options)
    return out.tobytes()


def level_bytes(width: int, height: int, kind: Kind) -> int:
    if kind.block:
        return ((width + 3) // 4) * ((height + 3) // 4) * kind.bits * 2
    return width * height * kind.bits // 8


def level_count(width: int, height: int, options: Options, depth: int = 1) -> int:
    most = max(width, height, depth if options.contents == VOLUME else 1).bit_length()
    return min(options.levels, most) if options.levels > 0 else most


def file_size(width: int, height: int, options: Options, pictures: int = 1) -> int:
    kind, total = KINDS[options.kind], 0
    for level in range(level_count(width, height, options, pictures)):
        many = max(1, pictures >> level) if options.contents == VOLUME else pictures
        total += level_bytes(max(1, width >> level), max(1, height >> level), kind) * many
    return total + (128 if options.old_header else 148)


def header(width: int, height: int, levels: int, options: Options, pictures: int = 1) -> bytes:
    kind, contents = KINDS[options.kind], options.contents
    flags = 0x1007 | (0x80000 if kind.block else 0x8) | (0x20000 if levels > 1 else 0) | (0x800000 if contents == VOLUME else 0)
    pitch = level_bytes(width, height, kind) if kind.block else (width * kind.bits + 7) // 8
    caps = 0x1000 | (0x400008 if levels > 1 else 0) | (0x8 if contents in (CUBE, VOLUME) else 0)
    more = {CUBE: 0xFE00, VOLUME: 0x200000}.get(contents, 0)
    if options.old_header:
        shape_flags, code, bits, masks = kind.old
        if options.premultiplied:
            code = {b"DXT5": b"DXT4", b"DXT3": b"DXT2"}.get(code, code)
    else:
        shape_flags, code, bits, masks = 0x4, b"DX10", 0, (0, 0, 0, 0)
    out = (b"DDS " + struct.pack("<7I44x", 124, flags, height, width, pitch, pictures if contents == VOLUME else 0, levels)
           + struct.pack("<2I4s5I", 32, shape_flags, code, bits, *masks) + struct.pack("<4I4x", caps, more, 0, 0))
    if options.old_header:
        return out
    return out + struct.pack("<5I", kind.marked if options.marked else kind.dxgi, 4 if contents == VOLUME else 3, 0x4 if contents == CUBE else 0,
                             pictures if contents == ARRAY else 1, 2 if options.premultiplied else 0)


def _half(texels: np.ndarray) -> np.ndarray:
    if texels.shape[0] == 1:
        texels = np.repeat(texels, 2, 0)
    if texels.shape[1] == 1:
        texels = np.repeat(texels, 2, 1)
    return _halve(texels)


class _Means:

    def __init__(self, width: int, height: int):
        self._width, self._height = width, height

    def feed(self, texels: np.ndarray, last: bool) -> np.ndarray:
        rows = len(texels) if self._height == 1 else len(texels) & ~1
        columns = max(1, self._width & ~1)
        if not rows:
            return texels[:0, :max(1, self._width >> 1)]
        return _half(np.ascontiguousarray(texels[:rows, :columns]))


class _Weighted:

    def __init__(self, width: int, height: int, scaling: str):
        weights = np.array(SCALINGS[scaling], np.float32)
        self._weights = weights / weights.sum()
        self._left, self._out, self._kept = max(1, height >> 1), max(1, width >> 1), None

    def feed(self, texels: np.ndarray, last: bool) -> np.ndarray:
        taps = len(self._weights)
        rows = texels
        if self._kept is not None:
            rows = np.concatenate([self._kept, texels])
        elif len(texels):
            rows = np.concatenate([np.repeat(texels[:1], taps // 2 - 1, 0), texels])
        if last and len(rows):
            rows = np.concatenate([rows, np.repeat(rows[-1:], taps // 2, 0)])
        count = min(self._left, max(0, (len(rows) - taps) // 2 + 1))
        self._left -= count
        self._kept = rows[2 * count:]
        if not count:
            return np.zeros((0, self._out, 4), np.float32)
        half = sum(rows[k:k + 2 * count:2] * weight for k, weight in enumerate(self._weights) if weight)
        half = np.pad(half, ((0, 0), (taps // 2 - 1, taps // 2), (0, 0)), "edge")
        return sum(half[:, k:k + 2 * self._out:2] * weight for k, weight in enumerate(self._weights) if weight)


def _as_floats(texels: np.ndarray, light: bool) -> np.ndarray:
    if not light:
        return texels[..., [2, 1, 0, 3]] * np.float32(1 / (255 if texels.dtype == np.uint8 else 65535))
    plain = straight(texels)
    out = np.empty(plain.shape, np.float32)
    out[..., 3] = plain[..., 3] * np.float32(1 / 255)
    out[..., :3] = light_of(plain[..., :3]) * out[..., 3:]
    return out


def _from_floats(texels: np.ndarray, light: bool, fine: bool = False) -> np.ndarray:
    alpha = np.clip(texels[..., 3:], 0, 1)
    if fine:
        colors = texels[..., :3] / np.maximum(alpha, 1e-6)
        colors = fine_from_light(colors) if light else np.clip(colors, 0, 1) * 255
        return np.concatenate([np.where(alpha > 0, colors, 0), alpha * 255], -1, dtype=np.float32)
    out = np.empty(texels.shape, np.uint8)
    colors = texels[..., :3] / np.maximum(alpha, 1 / 1024)
    out[..., :3] = from_light(colors) if light else (np.clip(colors, 0, 1) * 255 + 0.5).astype(np.uint8)
    out[..., 3] = (alpha[..., 0] * 255 + 0.5).astype(np.uint8)
    out[out[..., 3] == 0] = 0
    return out


def write(path: str, width: int, height: int, rows, kind: str = BC7, mipmaps: bool = True,
          progress: Callable = lambda done: None, color: bool = True, premultiplied: bool = True,
          options: Optional[Options] = None) -> None:
    options = options or Options(kind, color, levels=0 if mipmaps else 1)
    sources = list(rows) if isinstance(rows, (list, tuple)) else [rows]
    if options.contents == CUBE and (len(sources) != 6 or width != height):
        raise ValueError("A cube needs six square pictures.")
    if options.contents == FLAT and len(sources) != 1:
        raise ValueError("Several pictures need a kind of file that holds them.")
    what, volume = KINDS[options.kind], options.contents == VOLUME
    levels = level_count(width, height, options, len(sources))
    sides = [(max(1, width >> level), max(1, height >> level)) for level in range(levels)]
    sizes = [level_bytes(*side, what) for side in sides]
    head = header(width, height, levels, options, len(sources))
    starts, at = [[0] * levels for _ in sources], len(head)
    if volume:
        for level in range(levels):
            for i in range(max(1, len(sources) >> level)):
                starts[i][level] = at
                at += sizes[level]
    else:
        for i in range(len(sources)):
            for level in range(levels):
                starts[i][level] = at
                at += sizes[level]
    floats = premultiplied and (options.light or options.scaling != "box")
    waiting: deque = deque()
    wide: set = set()

    def work(texels, top):
        if texels.dtype == np.float32:
            texels = _from_floats(texels, options.light, bool(wide))
        elif premultiplied:
            texels = straight(texels)
        if options.premultiplied and what.alpha:
            texels = texels.copy()
            texels[..., :3] = ((texels[..., :3].astype(np.uint16) * texels[..., 3:] + 127) // 255 if texels.dtype == np.uint8
                               else texels[..., :3] * texels[..., 3:] * np.float32(1 / 255))
        if what.block and (texels.shape[0] % 4 or texels.shape[1] % 4):
            texels = np.pad(texels, ((0, -texels.shape[0] % 4), (0, -texels.shape[1] % 4), (0, 0)), "edge")
        return encode(texels, options.kind, options, top)

    with open(path, "wb") as f, ThreadPoolExecutor(_WORKERS, thread_name_prefix="dds") as pool:
        f.write(head)
        f.truncate(at)

        def flush(most: int):
            while len(waiting) > most:
                place, future = waiting.popleft()
                data = future.result()
                f.seek(place)
                f.write(data)

        def store(picture: int, level: int, top: int, texels: np.ndarray):
            wide = texels.shape[1]
            rows_a_job = max(4, min(BAND, (1 << 20) // max(1, wide) // 4 * 4))
            for y in range(0, texels.shape[0], rows_a_job):
                waiting.append((starts[picture][level] + level_bytes(wide, top + y, what),
                                pool.submit(work, texels[y:y + rows_a_job], top + y)))
            flush(_WORKERS * 3)

        def halver(level: int):
            return _Weighted(*sides[level], options.scaling) if floats else _Means(*sides[level])

        def one(picture: int, source: Callable, told: Callable):
            halvers = [halver(level) for level in range(levels - 1)]
            parts: list = [[] for _ in range(levels)]
            tops = [0] * levels

            def feed(level: int, texels: np.ndarray, last: bool):
                if len(texels):
                    store(picture, level, tops[level], texels)
                    tops[level] += len(texels)
                if level + 1 >= levels:
                    return
                parts[level + 1].append(halvers[level].feed(texels, last))
                have = sum(len(part) for part in parts[level + 1])
                while have >= BAND or last:
                    ready = np.concatenate(parts[level + 1])
                    band, rest = ready[:BAND], ready[BAND:]
                    parts[level + 1], have = [rest], len(rest)
                    feed(level + 1, band, last and not have)
                    if not have:
                        break
            for top in range(0, height, BAND):
                count = min(BAND, height - top)
                band = source(top, count)
                if band.dtype != np.uint8:
                    wide.add(True)
                feed(0, _as_floats(band, options.light) if floats else band, top + count >= height)
                told(min(1.0, (top + BAND) / height))

        if not volume:
            for i, source in enumerate(sources):
                one(i, source, lambda done, i=i: progress((i + done) / len(sources)))
            flush(0)
            return
        slices: list = []
        for i, source in enumerate(sources):
            texels = np.concatenate([source(top, min(BAND, height - top)) for top in range(0, height, BAND)])
            if texels.dtype != np.uint8:
                wide.add(True)
            texels = _as_floats(texels, options.light) if floats else texels
            store(i, 0, 0, texels)
            if levels > 1:
                slices.append(halver(0).feed(texels, True))
            progress((i + 1) / len(sources))
        for level in range(1, levels):
            if len(slices) > 1:
                slices = [(a + b) / 2 if floats else ((a.astype(np.uint32) + b + 1) >> 1).astype(a.dtype) for a, b in zip(slices[0::2], slices[1::2])]
            for i, texels in enumerate(slices):
                store(i, level, 0, texels)
            if level + 1 < levels:
                slices = [halver(level).feed(texels, True) for texels in slices]
        flush(0)
