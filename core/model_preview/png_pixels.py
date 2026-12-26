from __future__ import annotations

import struct

_KINDS = {0: ("L", "L"), 2: ("RGB", "RGBX"), 6: ("RGBA", "RGBA")}
_MOST = 1 << 28


def size_of(data) -> tuple | None:
    if len(data) < 57 or bytes(data[:8]) != b"\x89PNG\r\n\x1a\n" or bytes(data[12:16]) != b"IHDR":
        return None
    width, height, depth, colour, packing, filters, interlaced = struct.unpack_from(">2I5B", data, 16)
    if depth != 8 or colour not in _KINDS or packing or filters or interlaced:
        return None
    return (width, height) if 0 < width * height <= _MOST else None


def _decode(data) -> tuple | None:
    import numpy as np
    from PIL import Image

    from core.model_preview.dds_compat import _on_array

    size = size_of(data)
    if size is None:
        return None
    view, at, parts = memoryview(data), 8, []
    while at + 12 <= len(view):
        length, name = struct.unpack_from(">I4s", view, at)
        if name == b"IDAT":
            parts.append(view[at + 8:at + 8 + length])
        elif name == b"tRNS":
            return None
        elif name == b"IEND":
            break
        at += 12 + length
    if not parts:
        return None
    mode, memory = _KINDS[view[25]]
    width, height = size
    pixels = np.empty((height, width) if memory == "L" else (height, width, 4), np.uint8)
    target = _on_array(pixels, memory)
    decoder = Image._getdecoder(mode, "zip", (mode, 0), ())
    try:
        decoder.setimage(target.im, (0, 0, width, height))
        used, error = decoder.decode(parts[0] if len(parts) == 1 else b"".join(parts))
    finally:
        decoder.cleanup()
    return (pixels, memory) if used < 0 and error >= 0 else None


def load_rgba(data, cap: int):
    from core.model_preview.dds_compat import _grey, _shrunk
    made = _decode(data)
    if made is None:
        return None
    pixels = _shrunk(*made, cap)
    return _grey(pixels) if made[1] == "L" else pixels


def load_red(data):
    import numpy as np
    made = _decode(data)
    if made is None or made[1] == "L":
        return made and made[0]
    red = np.empty(made[0].shape[:2], np.uint8)
    np.copyto(red, made[0][..., 0])
    return red
