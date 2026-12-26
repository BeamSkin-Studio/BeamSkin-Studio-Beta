from __future__ import annotations

import os
import struct
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

import numpy as np

from core.skin_maker.tiles import _halve, straight

BC7, BC3, BC1, RGBA = "bc7", "bc3", "bc1", "rgba"
FORMATS = {BC7: "BC7 (best quality, the game's own)", BC3: "BC3 / DXT5", BC1: "BC1 / DXT1 (small, no transparency)",
           RGBA: "Uncompressed (very large)"}
BAND = 256
_CHUNK = 4096
_WORKERS = max(2, min(12, (os.cpu_count() or 4) - 1))


def is_power_of_two(value: int) -> bool:
    return value > 0 and value & (value - 1) == 0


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
    room = np.maximum(high.astype(np.float32) - low, 1)[:, None]
    steps = np.clip((high[:, None] - values.astype(np.float32)) / room * 7 + 0.5, 0, 7).astype(np.uint8)
    codes = np.array([0, 2, 3, 4, 5, 6, 7, 1], np.uint64)[steps]
    codes[high == low] = 0
    out = high.astype(np.uint64) | low.astype(np.uint64) << np.uint64(8)
    for i in range(16):
        out |= codes[:, i] << np.uint64(16 + 3 * i)
    return out


def encode(texels: np.ndarray, kind: str) -> bytes:
    if kind == RGBA:
        return texels[..., [2, 1, 0, 3]].tobytes()
    blocks = _blocks_of(texels)
    out = np.empty((len(blocks), 1 if kind == BC1 else 2), np.uint64)
    for at in range(0, len(blocks), _CHUNK):
        part = blocks[at:at + _CHUNK]
        if kind == BC7:
            words = np.ascontiguousarray(part).view(np.uint32)[..., 0]
            same = (words == words[:, :1]).all(1)
            made = np.empty((len(part), 2), np.uint64)
            if same.any():
                made[same] = _bc7_solid(part[same, 0])
            if not same.all():
                made[~same] = _bc7(part[~same])
            out[at:at + _CHUNK] = made
        elif kind == BC3:
            out[at:at + _CHUNK, 0] = _bc4(part[..., 3])
            out[at:at + _CHUNK, 1] = _bc1(part)
        else:
            out[at:at + _CHUNK, 0] = _bc1(part)
    return out.tobytes()


def _level_bytes(width: int, height: int, kind: str) -> int:
    if kind == RGBA:
        return width * height * 4
    return ((width + 3) // 4) * ((height + 3) // 4) * (8 if kind == BC1 else 16)


_DXGI = {BC7: (99, 98), BC3: (78, 77), BC1: (72, 71)}


def header(width: int, height: int, levels: int, kind: str, color: bool = True) -> bytes:
    flags = 0x1 | 0x2 | 0x4 | 0x1000 | (0x8 if kind == RGBA else 0x80000) | (0x20000 if levels > 1 else 0)
    pitch = width * 4 if kind == RGBA else _level_bytes(width, height, kind)
    caps = 0x1000 | (0x400008 if levels > 1 else 0)
    if kind == RGBA:
        shape = struct.pack("<2I4s5I", 32, 0x41, b"\0" * 4, 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000)
    else:
        shape = struct.pack("<2I4s5I", 32, 0x4, b"DX10", 0, 0, 0, 0, 0)
    out = b"DDS " + struct.pack("<7I44x", 124, flags, height, width, pitch, 0, levels) + shape + struct.pack(
        "<4I4x", caps, 0, 0, 0)
    return out if kind == RGBA else out + struct.pack("<5I", _DXGI[kind][0 if color else 1], 3, 0, 1, 0)


def _half(texels: np.ndarray) -> np.ndarray:
    if texels.shape[0] == 1:
        texels = np.repeat(texels, 2, 0)
    if texels.shape[1] == 1:
        texels = np.repeat(texels, 2, 1)
    return _halve(texels)


def write(path: str, width: int, height: int, rows: Callable, kind: str = BC7, mipmaps: bool = True,
          progress: Callable = lambda done: None, color: bool = True, premultiplied: bool = True) -> None:
    if not (is_power_of_two(width) and is_power_of_two(height)):
        raise ValueError(f"A DDS texture needs sides that are powers of two, not {width} x {height}.")
    levels = max(width, height).bit_length() if mipmaps else 1
    head = header(width, height, levels, kind, color)
    starts, at = [], len(head)
    for level in range(levels):
        starts.append(at)
        at += _level_bytes(max(1, width >> level), max(1, height >> level), kind)
    waiting: deque = deque()
    halves: list = [[] for _ in range(levels + 1)]

    def work(texels):
        if premultiplied:
            texels = straight(texels)
        if kind != RGBA and (texels.shape[0] % 4 or texels.shape[1] % 4):
            texels = np.pad(texels, ((0, -texels.shape[0] % 4), (0, -texels.shape[1] % 4), (0, 0)), "edge")
        return encode(texels, kind)

    with open(path, "wb") as f, ThreadPoolExecutor(_WORKERS, thread_name_prefix="dds") as pool:
        f.write(head)
        f.truncate(at)
        places = list(starts)

        def flush(most: int):
            while len(waiting) > most:
                level, future = waiting.popleft()
                data = future.result()
                f.seek(places[level])
                f.write(data)
                places[level] += len(data)

        def feed(level: int, texels: np.ndarray):
            rows_a_job = max(4, min(BAND, (1 << 20) // max(1, texels.shape[1]) // 4 * 4))
            for top in range(0, texels.shape[0], rows_a_job):
                waiting.append((level, pool.submit(work, texels[top:top + rows_a_job])))
            flush(_WORKERS * 3)
            if level + 1 >= levels:
                return
            halves[level + 1].append(_half(texels))
            tall = max(1, height >> (level + 1))
            have = sum(part.shape[0] for part in halves[level + 1])
            if have >= min(BAND, tall):
                part, halves[level + 1] = np.concatenate(halves[level + 1]), []
                feed(level + 1, part)
        for top in range(0, height, BAND):
            feed(0, rows(top, min(BAND, height - top)))
            progress(min(1.0, (top + BAND) / height))
        flush(0)
