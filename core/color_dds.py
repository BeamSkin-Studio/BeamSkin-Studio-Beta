from __future__ import annotations

import os
import shutil
import struct

import numpy as np

from core import mod_output

_MARKED = {71: 72, 70: 72, 74: 75, 73: 75, 77: 78, 76: 78, 98: 99, 97: 99}
_UNMARKED = {72: 71, 75: 74, 78: 77, 99: 98}
_FOURCC = {b"DXT1": 72, b"DXT2": 75, b"DXT3": 75, b"DXT4": 78, b"DXT5": 78}
_PLAIN = {27: (0, 1, 2, 3), 28: (0, 1, 2, 3), 29: (0, 1, 2, 3), 87: (2, 1, 0, 3), 90: (2, 1, 0, 3),
          91: (2, 1, 0, 3), 88: (2, 1, 0, -1), 92: (2, 1, 0, -1), 93: (2, 1, 0, -1)}
_BYTE_OF = {0xFF: 0, 0xFF00: 1, 0xFF0000: 2, 0xFF000000: 3}
_DX10 = struct.Struct("<5I")
_HEAD = 128


def _is_flat(head: bytes) -> bool:
    return len(head) >= _HEAD and head[:4] == b"DDS " and not struct.unpack_from("<I", head, 112)[0] & 0x200200


def _dxgi(head: bytes) -> int | None:
    flags, code = struct.unpack_from("<I4s", head, 80)
    if flags & 0x4 and code == b"DX10" and len(head) >= _HEAD + _DX10.size:
        return struct.unpack_from("<I", head, _HEAD)[0]
    return None


def marked_head(head: bytes, color: bool = True) -> tuple[bytes, int] | None:
    if not _is_flat(head):
        return None
    dxgi = _dxgi(head)
    if dxgi is not None:
        wanted = (_MARKED if color else _UNMARKED).get(dxgi)
        if wanted is None:
            return None
        return head[:_HEAD] + struct.pack("<I", wanted) + head[_HEAD + 4:_HEAD + _DX10.size], _HEAD + _DX10.size
    flags, code = struct.unpack_from("<I4s", head, 80)
    wanted = _FOURCC.get(code) if color and flags & 0x4 else None
    if wanted is None:
        return None
    shape = struct.pack("<2I4s5I", 32, 0x4, b"DX10", 0, 0, 0, 0, 0)
    return head[:76] + shape + head[108:_HEAD] + _DX10.pack(wanted, 3, 0, 1, 0), _HEAD


def plain_texels(path: str) -> tuple[np.ndarray, tuple] | None:
    with open(path, "rb") as f:
        head = f.read(_HEAD + _DX10.size)
    if not _is_flat(head):
        return None
    height, width = struct.unpack_from("<2I", head, 12)
    dxgi, start, size = _dxgi(head), _HEAD, 4
    if dxgi is not None:
        order, start = _PLAIN.get(dxgi), _HEAD + _DX10.size
    else:
        flags, _, bits, *masks = struct.unpack_from("<I4s5I", head, 80)
        if not flags & 0x40 or bits not in (24, 32):
            return None
        size = bits // 8
        order = tuple(_BYTE_OF.get(mask, -1) for mask in masks[:3]) + (
            _BYTE_OF.get(masks[3], -1) if flags & 0x1 else -1,)
        if min(order[:3]) < 0 or max(order) >= size:
            return None
    if order is None or not width or not height or os.path.getsize(path) < start + width * height * size:
        return None
    return np.memmap(path, np.uint8, "r", start, (height, width, size)), order


def _write_bc7(texels: np.ndarray, order: tuple, dst: str, color: bool) -> None:
    from core.skin_maker import dds
    height, width = texels.shape[:2]

    def rows(top, count):
        part = np.asarray(texels[top:top + count])
        out = np.full((part.shape[0], width, 4), 255, np.uint8)
        for channel, place in enumerate(order):
            if place >= 0:
                out[..., channel] = part[..., place]
        return out
    dds.write(dst, width, height, rows, dds.BC7, color=color, premultiplied=False)


def copy_texture(src: str, dst: str, color: bool) -> None:
    if os.path.exists(dst) and os.path.samefile(src, dst):
        raise shutil.SameFileError(f"{src!r} and {dst!r} are the same file")
    with open(src, "rb") as source:
        head = source.read(_HEAD + _DX10.size)
    found = marked_head(head, color)
    if found is not None:
        mod_output.place(src, dst, *found)
        print(f"[DEBUG] copy_texture: marked as {'colours' if color else 'data'}: {src!r}")
        return
    plain = plain_texels(src) if _is_flat(head) else None
    if plain is not None:
        texels, order = plain
        if all(side & (side - 1) == 0 for side in texels.shape[:2]):
            links = mod_output.current()
            if links is None:
                _write_bc7(texels, order, dst, color)
            else:
                key = os.path.normcase(os.path.abspath(src)), color
                if key not in links.made:
                    made = os.path.join(links.folder(), f"{len(links.made)}.dds")
                    _write_bc7(texels, order, made, color)
                    links.made[key] = made
                mod_output.place(links.made[key], dst)
            print(f"[DEBUG] copy_texture: uncompressed, written as BC7: {src!r}")
            return
    mod_output.place(src, dst)
