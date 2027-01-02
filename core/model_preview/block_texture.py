from __future__ import annotations

import itertools
import struct
import threading
from typing import Callable, Optional

_FOURCC = {b"DXT1": "bc1-rgba-unorm", b"DXT3": "bc2-rgba-unorm", b"DXT5": "bc3-rgba-unorm",
           b"ATI1": "bc4-r-unorm", b"BC4U": "bc4-r-unorm", b"ATI2": "bc5-rg-unorm", b"BC5U": "bc5-rg-unorm"}
_DXGI = {71: "bc1-rgba-unorm", 72: "bc1-rgba-unorm", 74: "bc2-rgba-unorm", 75: "bc2-rgba-unorm",
         77: "bc3-rgba-unorm", 78: "bc3-rgba-unorm", 80: "bc4-r-unorm", 83: "bc5-rg-unorm",
         98: "bc7-rgba-unorm", 99: "bc7-rgba-unorm"}
_BLOCK_BYTES = {"bc1-rgba-unorm": 8, "bc4-r-unorm": 8}
_CHANNELS = {"bc4-r-unorm": 1, "bc5-rg-unorm": 2}
_KEYS = itertools.count(-2, -1)
_DECODED = 2048
_LARGEST = 16384
_LARGE_MAP = 1 << 22


def _format_of(data) -> tuple:
    if len(data) < 148 or data[:4] != b"DDS ":
        return None, 0
    if struct.unpack_from("<I", data, 112)[0] & 0x200200:
        return None, 0
    if not struct.unpack_from("<I", data, 80)[0] & 0x4:
        return None, 0
    code = bytes(data[84:88])
    if code != b"DX10":
        return _FOURCC.get(code), 128
    dxgi, dimension, misc, count = struct.unpack_from("<4I", data, 128)
    if dimension != 3 or misc & 0x4 or count > 1:
        return None, 0
    return _DXGI.get(dxgi), 148


def open_blocks(data, cap: int, again: Callable, decode: Callable,
                decoded: int = _DECODED) -> Optional["BlockTexture"]:
    kind, at = _format_of(data)
    if kind is None:
        return None
    height, width = struct.unpack_from("<2I", data, 12)
    count = max(1, struct.unpack_from("<I", data, 28)[0])
    block = _BLOCK_BYTES.get(kind, 16)
    if min(width, height) < 4:
        return None
    if max(width, height) >> (count - 1) > 4:
        shrink = max(1, max(width, height) // decoded)
        if (width & (width - 1) or height & (height - 1) or shrink > 4 or width < 64 * shrink
                or height < 8 * shrink or len(data) < at + width * height // 16 * block):
            return None
        return LoneBlocks(kind, (width, height), at, shrink, int(max(width, height) // shrink > cap),
                          data, again, decode)
    levels = []
    for i in range(min(count, max(width, height).bit_length())):
        w, h = max(1, width >> i), max(1, height >> i)
        size = (w + 3) // 4 * ((h + 3) // 4) * block
        levels.append((w, h, at, size))
        at += size
    if len(data) < at:
        return None
    while len(levels) > 1 and max(levels[0][:2]) > min(cap * 2, _LARGEST):
        del levels[0]
    if levels[0][0] % 4 or levels[0][1] % 4:
        return None
    texture = BlockTexture(kind, levels, data, again, decode)
    texture.decoded = decoded
    return texture


class BlockTexture:
    decoded = _DECODED
    lone = False

    def __init__(self, kind: str, levels: list, data, again: Callable, decode: Callable):
        self.kind = kind
        self.block_bytes = _BLOCK_BYTES.get(kind, 16)
        self.channels = _CHANNELS.get(kind, 4)
        self._levels = levels
        self._data, self._again, self._decode = data, again, decode
        self._same = (len(data), bytes(data[:148]))
        self._key = next(_KEYS)
        self._picture = None
        self._lock = threading.Lock()

    def width(self) -> int:
        return self._levels[0][0]

    def height(self) -> int:
        return self._levels[0][1]

    def isNull(self) -> bool:
        return False

    def cacheKey(self) -> int:
        return self._key

    def sizeInBytes(self) -> int:
        data = self._data
        return len(data) if data is not None else 0

    def _first(self, skip: int) -> int:
        first = min(max(0, skip), len(self._levels) - 1)
        while first and (self._levels[first][0] % 4 or self._levels[first][1] % 4):
            first -= 1
        return first

    def skip_to(self, side: int) -> int:
        return next((i for i, level in enumerate(self._levels) if max(level[:2]) <= side), 0)

    def card_bytes(self, skip: int = 0) -> int:
        return sum(level[3] for level in self._levels[self._first(skip):])

    def blocks(self, skip: int = 0) -> tuple:
        data = self._data
        if data is None:
            data = self._read_again()
        return data, self._levels[self._first(skip):]

    def _read_again(self):
        try:
            data = self._again()
        except Exception as e:
            raise OSError(f"the texture file cannot be read again: {type(e).__name__}: {e}") from e
        if (len(data), bytes(data[:148])) != self._same:
            raise OSError("the texture file has changed")
        return data

    def release(self) -> None:
        self._data = None

    def picture(self):
        with self._lock:
            if self._picture is None:
                try:
                    self._picture = self._decode()
                except Exception as e:
                    print(f"[WARNING] model_preview: texture: {type(e).__name__}: {e}")
            return self._picture


class LoneBlocks(BlockTexture):

    def __init__(self, kind: str, size: tuple, start: int, shrink: int, halvings: int, data,
                 again: Callable, decode: Callable):
        super().__init__(kind, [(*size, start, size[0] * size[1] // 16 * _BLOCK_BYTES.get(kind, 16))],
                         data, again, decode)
        self.channels = 4
        self.size, self.start, self.shrink, self.halvings = size, start, shrink, halvings
        self.opaque = False
        self._whole = None

    def width(self) -> int:
        return self.size[0] // self.shrink >> self.halvings

    def height(self) -> int:
        return self.size[1] // self.shrink >> self.halvings

    def whole(self) -> BlockTexture:
        with self._lock:
            if self._whole is None:
                self._whole = BlockTexture(self.kind, self._levels, b"", self._again, self._decode)
                self._whole._same, self._whole._data = self._same, self._data
                self._whole.lone = True
            return self._whole


class ValueMap(BlockTexture):

    def __init__(self, texels, left_out: int, again: Callable, decode: Callable):
        height, width = texels.shape
        self.size, self.left_out = (width, height), left_out
        levels = [(max(1, width >> i), max(1, height >> i), 0, max(1, width >> i) * max(1, height >> i))
                  for i in range(max(width, height).bit_length())]
        super().__init__("r8unorm", levels[left_out:], b"", again, decode)
        self.channels = 1
        self._data = texels

    def sizeInBytes(self) -> int:
        data = self._data
        return data.nbytes if data is not None else 0

    def _first(self, skip: int) -> int:
        return min(max(0, skip), len(self._levels) - 1)

    def texels(self):
        data = self._data
        if data is None:
            try:
                data = self._again()
            except Exception as e:
                raise OSError(f"the texture file cannot be read again: {type(e).__name__}: {e}") from e
            if data is None or data.shape != self.size[::-1]:
                raise OSError("the texture file has changed")
        return data


def open_values(data, cap: int, again: Callable, decode: Callable) -> Optional[ValueMap]:
    from core.model_preview import mip_cache, png_pixels
    size = png_pixels.size_of(data)
    if size is None or size[0] * size[1] < _LARGE_MAP or any(side & (side - 1) for side in size):
        return None
    mip_cache.expect_values()
    texels = png_pixels.load_red(data)
    if texels is None:
        return None
    left_out = 0
    while max(size) >> left_out > cap * 2:
        left_out += 1
    return ValueMap(texels, left_out, lambda: png_pixels.load_red(again()), decode)


def _says_where_paint_is(loaded, vpath: str, channels: int) -> bool:
    from core.model_preview import bng_material as bm
    uses = [map_type == bm.OPACITY and i > 0 or map_type == bm.PALETTE and channels > 2
            for i, layer in enumerate(loaded.material.layers)
            for map_type, used in layer.maps.items() if used == vpath]
    return bool(uses) and all(uses)


def as_drawn(loaded, vpath: str):
    from core.model_preview import bng_material as bm
    image = loaded.images.get(vpath)
    if isinstance(image, LoneBlocks):
        mask = not image.opaque and _says_where_paint_is(loaded, vpath, _CHANNELS.get(image.kind, 4))
        return image.whole() if mask else image
    if not isinstance(image, BlockTexture) or image.channels > 2:
        return image
    if loaded.srgb.get(vpath):
        return image.picture()
    if image.channels == 1:
        for layer in loaded.material.layers:
            for map_type, used in layer.maps.items():
                if used == vpath and (map_type in bm.COLOR_MAPS or map_type in (bm.NORMAL, bm.NORMAL_DETAIL)):
                    return image.picture()
    return image
