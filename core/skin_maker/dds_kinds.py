from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

from core.skin_maker import depth

_v = np.arange(256) / 255
LIGHT = np.where(_v <= 0.04045, _v / 12.92, ((_v + 0.055) / 1.055) ** 2.4).astype(np.float32)
_v = np.arange(65536) / 65535
_BACK = np.clip(np.where(_v <= 0.0031308, _v * 12.92, 1.055 * _v ** (1 / 2.4) - 0.055) * 255 + 0.5, 0, 255).astype(np.uint8)


def _light_of(shades: np.ndarray) -> np.ndarray:
    v = shades * np.float32(1 / 255)
    return np.where(v <= 0.04045, v * np.float32(1 / 12.92), (np.maximum(v, 0) * np.float32(1 / 1.055) + np.float32(0.055 / 1.055)) ** np.float32(2.4))


def light_of(shades: np.ndarray) -> np.ndarray:
    return LIGHT[shades] if shades.dtype == np.uint8 else _light_of(shades)


def fine_from_light(light: np.ndarray) -> np.ndarray:
    v = np.clip(np.nan_to_num(light.astype(np.float32), nan=0.0, posinf=1.0, neginf=0.0), 0, 1)
    return np.where(v <= 0.0031308, v * np.float32(12.92 * 255), np.float32(1.055 * 255) * v ** np.float32(1 / 2.4) - np.float32(0.055 * 255))


def from_light(light: np.ndarray) -> np.ndarray:
    return _BACK[(np.clip(np.nan_to_num(light, nan=0.0, posinf=1.0, neginf=0.0), 0, 1) * 65535 + 0.5).astype(np.uint16)]


@dataclass(frozen=True)
class Kind:
    id: str
    name: str
    notes: tuple = ()
    channels: str = "rgba"
    bits: int = 32
    dxgi: int = 0
    marked: int = 0
    old: Optional[tuple] = None
    places: tuple = ()
    number: str = ""

    @property
    def block(self) -> bool:
        return self.id.startswith("bc")

    @property
    def light(self) -> bool:
        return self.number in ("half", "float", "small")

    @property
    def alpha(self) -> bool:
        return "a" in self.channels

    @property
    def deep(self) -> bool:
        return self.light or self.id in ("rgba16", "bc4", "bc4s", "bc5", "bc5s") or any(bits > 8 for _at, bits in self.places)

    @property
    def coarse(self) -> bool:
        return bool(self.places) and any(0 < bits < 8 for _at, bits in self.places[:3])


def _masks(places: tuple) -> tuple:
    return tuple(((1 << bits) - 1) << at if bits else 0 for at, bits in places)


def _plain(id_: str, name: str, notes: tuple, channels: str, bits: int, places: tuple, dxgi: int = 0, marked: int = 0, flags: int = -1,
           number: str = "", old: bool = True) -> Kind:
    if flags < 0:
        flags = 0x41 if channels == "rgba" else 0x40
    return Kind(id_, name, notes, channels, bits, dxgi, marked, (flags, b"\0" * 4, bits, _masks(places)) if old else None, places, number)


def _code(text) -> tuple:
    return (0x4, text if isinstance(text, bytes) else int(text).to_bytes(4, "little"), 0, (0, 0, 0, 0))


_NONE = (0, 0)
KINDS = {kind.id: kind for kind in (
    Kind("bc7", "BC7", ("best quality", "what the game uses"), "rgba", 8, 98, 99),
    Kind("bc3", "BC3 / DXT5", ("with transparency",), "rgba", 8, 77, 78, _code(b"DXT5")),
    Kind("bc2", "BC2 / DXT3", ("transparency in 16 steps",), "rgba", 8, 74, 75, _code(b"DXT3")),
    Kind("bc1", "BC1 / DXT1", ("smallest", "no transparency"), "rgb", 4, 71, 72, _code(b"DXT1")),
    Kind("bc1a", "BC1 / DXT1", ("transparency on or off",), "rgba", 4, 71, 72, _code(b"DXT1")),
    Kind("bc4", "BC4 / ATI1", ("one channel",), "l", 4, 80, 0, _code(b"ATI1")),
    Kind("bc4s", "BC4 SNORM", ("one channel", "signed"), "l", 4, 81, 0, _code(b"BC4S"), number="signed"),
    Kind("bc5", "BC5 / ATI2", ("red and green", "for normal maps"), "rg", 8, 83, 0, _code(b"ATI2")),
    Kind("bc5s", "BC5 SNORM", ("red and green", "signed"), "rg", 8, 84, 0, _code(b"BC5S"), number="signed"),
    Kind("bc6h", "BC6H", ("HDR", "no transparency"), "rgb", 8, 95, number="half"),
    _plain("rgba", "B8G8R8A8", (), "rgba", 32, ((16, 8), (8, 8), (0, 8), (24, 8)), 87, 91),
    _plain("rgba8", "R8G8B8A8", (), "rgba", 32, ((0, 8), (8, 8), (16, 8), (24, 8)), 28, 29),
    _plain("bgrx", "B8G8R8X8", ("no transparency",), "rgb", 32, ((16, 8), (8, 8), (0, 8), _NONE), 88, 93),
    _plain("bgr", "B8G8R8", ("no transparency",), "rgb", 24, ((16, 8), (8, 8), (0, 8), _NONE)),
    _plain("rgb10", "R10G10B10A2", ("transparency in 4 steps",), "rgba", 32, ((0, 10), (10, 10), (20, 10), (30, 2)), 24),
    _plain("565", "B5G6R5", ("no transparency",), "rgb", 16, ((11, 5), (5, 6), (0, 5), _NONE), 85),
    _plain("5551", "B5G5R5A1", ("transparency on or off",), "rgba", 16, ((10, 5), (5, 5), (0, 5), (15, 1)), 86),
    _plain("4444", "B4G4R4A4", ("transparency in 16 steps",), "rgba", 16, ((8, 4), (4, 4), (0, 4), (12, 4)), 115),
    _plain("la8", "L8A8", ("gray and transparency",), "la", 16, ((0, 8), _NONE, _NONE, (8, 8)), flags=0x20001),
    _plain("rg8", "R8G8", ("red and green",), "rg", 16, ((0, 8), (8, 8), _NONE, _NONE), 49),
    _plain("rg8s", "R8G8 SNORM", ("red and green", "signed"), "rg", 16, ((0, 8), (8, 8), _NONE, _NONE), 51, flags=0x80000, number="signed"),
    _plain("r8", "R8", ("one channel",), "l", 8, ((0, 8), _NONE, _NONE, _NONE), 61, flags=0x20000),
    _plain("a8", "A8", ("transparency only",), "a", 8, (_NONE, _NONE, _NONE, (0, 8)), 65, flags=0x2),
    _plain("r16", "R16", ("one channel",), "l", 16, ((0, 16), _NONE, _NONE, _NONE), 56, flags=0x20000),
    Kind("rgba16", "R16G16B16A16", (), "rgba", 64, 11, 0, _code(36)),
    Kind("rgba16f", "R16G16B16A16 FLOAT", ("HDR",), "rgba", 64, 10, 0, _code(113), number="half"),
    Kind("rgba32f", "R32G32B32A32 FLOAT", ("HDR",), "rgba", 128, 2, 0, _code(116), number="float"),
    Kind("rgb11f", "R11G11B10 FLOAT", ("HDR", "no transparency"), "rgb", 32, 26, number="small"),
    Kind("r16f", "R16 FLOAT", ("one channel", "HDR"), "l", 16, 54, 0, _code(111), number="half"),
    Kind("r32f", "R32 FLOAT", ("one channel", "HDR"), "l", 32, 41, 0, _code(114), number="float"),
)}


def _squares(side: int) -> np.ndarray:
    if side == 1:
        return np.zeros((1, 1))
    small = _squares(side // 2) * 4
    return np.block([[small, small + 2], [small + 3, small + 1]])


_ORDER = ((_squares(8) + 0.5) / 64).astype(np.float32)


def order(top: int, height: int, width: int) -> np.ndarray:
    return np.tile(_ORDER, (height // 8 + 2, width // 8 + 1))[top % 8:top % 8 + height, :width]


CHANNELS = ("light", "red", "green", "blue", "alpha")


def one_channel(texels: np.ndarray, channel: str = "light") -> np.ndarray:
    if channel in CHANNELS[1:]:
        return texels[..., CHANNELS.index(channel) - 1]
    if texels.dtype != np.uint8:
        return texels[..., :3] @ np.array([13933 / 65536, 46871 / 65536, 4732 / 65536], np.float32)
    r, g, b = (texels[..., i].astype(np.uint32) for i in range(3))
    return ((13933 * r + 46871 * g + 4732 * b + 32768) >> 16).astype(np.uint8)


def _small_float(half: np.ndarray, bits: int) -> np.ndarray:
    drop = 15 - bits
    return np.minimum((half.astype(np.uint32) + (1 << (drop - 1))) >> drop, (0x7C00 >> drop) - 1)


def pack(texels: np.ndarray, kind: Kind, channel: str = "light", color: bool = True, dither: bool = False, top: int = 0) -> bytes:
    height, width = texels.shape[:2]
    if not kind.deep and not (dither and kind.coarse) or kind.number == "signed":
        texels = depth.as_bytes(texels)
    if kind.channels in ("l", "la"):
        grey = one_channel(texels, channel)
        texels = np.stack([grey, grey, grey, texels[..., 3]], -1)
    if kind.light:
        shades = texels[..., :3]
        out = np.empty((height, width, 4), np.float32)
        out[..., :3] = light_of(shades) if color else shades * np.float32(1 / 255)
        out[..., 3] = texels[..., 3] * np.float32(1 / 255)
        if kind.number == "small":
            r, g, b = (out[..., i].astype(np.float16).view(np.uint16) for i in range(3))
            return (_small_float(r, 11) | _small_float(g, 11) << 11 | _small_float(b, 10) << 22).astype("<u4").tobytes()
        if kind.channels == "l":
            out = np.ascontiguousarray(out[..., 0])
        return out.astype("<f2" if kind.number == "half" else "<f4").tobytes()
    if kind.id == "rgba16":
        return depth.as_words(texels).astype("<u2").tobytes()
    if kind.number == "signed":
        return np.maximum(texels[..., :2].astype(np.int16) - 128, -127).astype(np.int8).tobytes()
    if all(bits in (0, 8) for _at, bits in kind.places):
        out = np.full((height, width, kind.bits // 8), 255, np.uint8)
        for i, (at, bits) in enumerate(kind.places):
            if bits:
                out[..., at // 8] = texels[..., i]
        return out.tobytes()
    out = np.zeros((height, width), np.uint32)
    push = order(top, height, width) if dither and kind.coarse else 0.5
    for i, (at, bits) in enumerate(kind.places):
        if bits:
            most = (1 << bits) - 1
            step = texels[..., i] * np.float32(most / 255)
            out |= np.minimum((step + push * np.float32(0.9999)).astype(np.uint32), most) << np.uint32(at)
    return out.astype(f"<u{kind.bits // 8}").tobytes()


def _part(values: np.ndarray, at: int, bits: int, wide: bool = False) -> np.ndarray:
    most = (1 << bits) - 1
    part = values >> np.uint32(at) & np.uint32(most)
    if wide:
        return ((part.astype(np.uint64) * 65535 + most // 2) // most).astype(np.uint16)
    return part.astype(np.uint8) if bits == 8 else ((part.astype(np.uint64) * 255 + most // 2) // most).astype(np.uint8)


def unpack_whole(data, height: int, width: int, bits: int, places: tuple, grey: bool = False, wide: bool = False) -> np.ndarray:
    raw = np.frombuffer(data, np.uint8, height * width * (bits // 8)).reshape(height, width, bits // 8)
    out = np.zeros((height, width, 4), np.uint16 if wide else np.uint8)
    out[..., 3] = 65535 if wide else 255
    if not wide and all(n in (0, 8) and at % 8 == 0 for at, n in places):
        for i, (at, n) in enumerate(places):
            if n:
                out[..., i] = raw[..., at // 8]
    else:
        if bits == 24:
            raw = np.concatenate([raw, np.zeros((height, width, 1), np.uint8)], -1)
        values = np.ascontiguousarray(raw).view("<u4" if bits >= 24 else f"<u{bits // 8}")[..., 0].astype(np.uint32)
        for i, (at, n) in enumerate(places):
            if n:
                out[..., i] = _part(values, at, n, wide)
    if grey:
        out[..., 1] = out[..., 2] = out[..., 0]
    return out


def unpack(data, kind: Kind, height: int, width: int, wide: bool = False) -> np.ndarray:
    if kind.light:
        size = 1 if kind.channels == "l" else 4
        if kind.number == "small":
            v = np.frombuffer(data, "<u4", height * width).reshape(height, width)
            parts = [((v >> np.uint32(at) & np.uint32((1 << n) - 1)) << np.uint32(15 - n)).astype(np.uint16) for at, n in ((0, 11), (11, 11), (22, 10))]
            light = np.stack(parts, -1).view(np.float16).astype(np.float32)
            size = 3
        else:
            light = np.frombuffer(data, "<f2" if kind.number == "half" else "<f4", height * width * size).reshape(height, width, size)
            light = light.astype(np.float32)
        if wide:
            fine = np.full((height, width, 4), 255, np.float32)
            fine[..., :3] = fine_from_light(light[..., :3])
            if size == 4:
                fine[..., 3] = np.clip(np.nan_to_num(light[..., 3]), 0, 1) * 255
            return depth.as_words(fine)
        out = np.full((height, width, 4), 255, np.uint8)
        out[..., :3] = from_light(light[..., :3])
        if size == 4:
            out[..., 3] = (np.clip(np.nan_to_num(light[..., 3]), 0, 1) * 255 + 0.5).astype(np.uint8)
        return out
    if kind.id == "rgba16":
        values = np.frombuffer(data, "<u2", height * width * 4).reshape(height, width, 4)
        return values.astype(np.uint16) if wide else ((values.astype(np.uint32) * 255 + 32767) // 65535).astype(np.uint8)
    if kind.number == "signed":
        both = np.frombuffer(data, np.int8, height * width * 2).reshape(height, width, 2).astype(np.int16)
        out = np.zeros((height, width, 4), np.uint8)
        out[..., 3] = 255
        out[..., :2] = both + 128
        return out
    return unpack_whole(data, height, width, kind.bits, kind.places, kind.channels in ("l", "la"), wide)
