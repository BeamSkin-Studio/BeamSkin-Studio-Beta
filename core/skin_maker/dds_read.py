from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np

from core.skin_maker.dds import ARRAY, CUBE, FLAT, VOLUME, level_bytes
from core.skin_maker import depth
from core.skin_maker.dds_kinds import KINDS, Kind, fine_from_light, from_light, unpack

_BY_DXGI = {number: kind for kind in KINDS.values() if kind.id != "bc1a" for number in (kind.dxgi, kind.marked) if number}
_BY_DXGI.update({number: KINDS[id_] for number, id_ in (
    (1, "rgba32f"), (9, "rgba16"), (23, "rgb10"), (27, "rgba8"), (39, "r32f"), (48, "rg8"), (53, "r16"), (60, "r8"), (70, "bc1"), (73, "bc2"),
    (76, "bc3"), (79, "bc4"), (82, "bc5"), (90, "rgba"), (92, "bgrx"), (94, "bc6h"), (96, "bc6h"), (97, "bc7"))})
_BY_CODE = {b"DXT1": "bc1", b"DXT2": "bc2", b"DXT3": "bc2", b"DXT4": "bc3", b"DXT5": "bc3", b"ATI1": "bc4", b"BC4U": "bc4", b"BC4S": "bc4s",
            b"ATI2": "bc5", b"BC5U": "bc5", b"BC5S": "bc5s"}
_BY_CODE.update({number.to_bytes(4, "little"): id_ for number, id_ in ((36, "rgba16"), (111, "r16f"), (113, "rgba16f"), (114, "r32f"), (116, "rgba32f"))})
_DECODED = {"bc1": 71, "bc2": 74, "bc3": 77, "bc4": 80, "bc4s": 84, "bc5": 83, "bc5s": 84, "bc6h": 95, "bc7": 98}
_WEIGHTS = np.array([0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64], np.int64)


@dataclass
class Found:
    kind: Kind
    width: int
    height: int
    contents: str
    pictures: int
    levels: int
    start: int
    premultiplied: bool
    signed: bool = False

    @property
    def bits(self) -> int:
        return 16 if self.kind.deep and self.kind.id[:3] not in ("bc4", "bc5") else 8

    def place(self, picture: int) -> int:
        if self.contents == VOLUME:
            return self.start + picture * level_bytes(self.width, self.height, self.kind)
        chain = sum(level_bytes(max(1, self.width >> i), max(1, self.height >> i), self.kind) for i in range(self.levels))
        return self.start + picture * chain


def _place(mask: int) -> tuple:
    if not mask:
        return 0, 0
    at = (mask & -mask).bit_length() - 1
    bits = (mask >> at).bit_length()
    if mask >> at != (1 << bits) - 1:
        raise ValueError("a mask with gaps")
    return at, bits


def look(data) -> Optional[Found]:
    if len(data) < 128 or bytes(data[:4]) != b"DDS ":
        return None
    height, width, _pitch, depth, levels = struct.unpack_from("<5I", data, 12)
    flags, code, bits, *masks = struct.unpack_from("<I4s5I", data, 80)
    more, start, count, premultiplied, dxgi = struct.unpack_from("<I", data, 112)[0], 128, 1, code in (b"DXT2", b"DXT4"), 0
    cube = bool(more & 0x200)
    if flags & 0x4 and code == b"DX10":
        if len(data) < 148:
            return None
        dxgi, _dimension, misc, count, misc2 = struct.unpack_from("<5I", data, 128)
        start, premultiplied, cube = 148, misc2 & 7 == 2, bool(misc & 4)
        kind = _BY_DXGI.get(dxgi)
    elif flags & 0x4:
        kind = KINDS.get(_BY_CODE.get(code, ""))
    elif flags & 0x80000 and bits == 16:
        kind = KINDS["rg8s"]
    elif flags & (0x40 | 0x20000 | 0x2) and bits in (8, 16, 24, 32):
        grey = bool(flags & 0x20000)
        try:
            places = tuple(_place(mask) if i < 3 or flags & 0x3 else (0, 0) for i, mask in enumerate(masks))
        except ValueError:
            return None
        if grey:
            places = (places[0], (0, 0), (0, 0), places[3])
        kind = Kind("old", "", channels="la" if grey else "rgba", bits=bits, places=places)
    else:
        kind = None
    if kind is None or not width or not height:
        return None
    contents, pictures = FLAT, 1
    if more & 0x200000 and depth > 1:
        contents, pictures = VOLUME, depth
    elif cube and max(1, count) == 1:
        contents, pictures = CUBE, 6
    elif count > 1 or cube:
        contents, pictures = ARRAY, count * (6 if cube else 1)
    return Found(kind, width, height, contents, pictures, max(1, levels), start, premultiplied, dxgi == 96)


def _one_line(blocks: np.ndarray, texels: np.ndarray, width: int) -> None:
    low, high = blocks[:, 0], blocks[:, 1]
    ours = np.flatnonzero(low & np.uint64(31) == 3)
    if not len(ours):
        return
    low, high = low[ours], high[ours]

    def end(at):
        q = np.stack([low >> np.uint64(at + 10 * i) & np.uint64(1023) for i in range(3)], 1)
        if at == 35:
            q[:, 2] |= (high & np.uint64(1)) << np.uint64(9)
        q = q.astype(np.int64)
        return np.where(q == 0, 0, np.where(q == 1023, 0xFFFF, q * 64 + 32))
    a, b = end(5), end(35)
    steps = np.stack([high >> np.uint64(1) & np.uint64(7)] + [high >> np.uint64(4 * i) & np.uint64(15) for i in range(1, 16)], 1)
    weight = _WEIGHTS[steps.astype(np.int64)][..., None]
    half = ((a[:, None] * (64 - weight) + b[:, None] * weight + 32) >> 6) * 31 >> 6
    light = half.astype(np.uint16).view(np.float16).astype(np.float32)
    made = from_light(light) if texels.dtype == np.uint8 else depth.as_words(fine_from_light(light))
    across, down = ours % ((width + 3) // 4) * 4, ours // ((width + 3) // 4) * 4
    for i in range(16):
        x, y = across + i % 4, down + i // 4
        inside = (x < width) & (y < texels.shape[0])
        texels[y[inside], x[inside], :3] = made[inside, i]


def _blocks(found: Found, data, count: int) -> np.ndarray:
    from core.model_preview import dds_compat
    kind = found.kind.id
    if kind == "bc4s":
        data = np.repeat(np.frombuffer(data, "<u8"), 2).tobytes()
    head = b"DDS " + struct.pack("<7I44x", 124, 0x1007, count, found.width, 0, 0, 1) + struct.pack("<2I4s5I", 32, 4, b"DX10", 0, 0, 0, 0, 0)
    head += struct.pack("<4I4x", 0x1000, 0, 0, 0) + struct.pack("<5I", 96 if found.signed else _DECODED[kind], 3, 0, 1, 0)
    texels = dds_compat.load_rgba(head + bytes(data), 1 << 20)
    if texels is None:
        raise ValueError("the blocks cannot be read")
    if kind == "bc4s":
        texels = np.concatenate([np.repeat(texels[..., :1], 3, -1), texels[..., 3:]], -1)
    elif kind == "bc5s":
        texels = texels.copy()
        texels[..., 2] = 0
    elif kind == "bc6h":
        light = texels[..., :3] / np.float32(255)
        texels = depth.as_words(texels)
        texels[..., :3] = depth.as_words(fine_from_light(light))
        if not found.signed:
            _one_line(np.frombuffer(data, "<u8").reshape(-1, 2), texels, found.width)
    return texels


def reader(found: Found, data, picture: int = 0) -> Callable:
    view, start, kind = memoryview(data), found.place(picture), found.kind
    if start + level_bytes(found.width, found.height, kind) > len(view):
        raise ValueError("the file is too short")

    def rows(top: int, count: int) -> np.ndarray:
        part = view[start + level_bytes(found.width, top, kind):start + level_bytes(found.width, top + count, kind)]
        return _blocks(found, part, count) if kind.block else unpack(part, kind, count, found.width, found.bits > 8)
    return rows
