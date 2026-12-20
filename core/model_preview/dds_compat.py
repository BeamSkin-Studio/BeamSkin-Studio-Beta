from __future__ import annotations

import io
import struct

SRGB_AS_UNORM = {72: 71, 75: 74, 78: 77}


def relabel_srgb_dds(data: bytes) -> bytes | None:
    if len(data) < 148 or data[:4] != b"DDS " or data[84:88] != b"DX10":
        return None
    fmt = struct.unpack_from("<I", data, 128)[0]
    if fmt not in SRGB_AS_UNORM:
        return None
    out = bytearray(data)
    struct.pack_into("<I", out, 128, SRGB_AS_UNORM[fmt])
    return bytes(out)


def open_image(source):
    from PIL import Image
    try:
        return Image.open(io.BytesIO(source) if isinstance(source, (bytes, bytearray)) else source)
    except NotImplementedError:
        if isinstance(source, (bytes, bytearray)):
            data = bytes(source)
        else:
            with open(source, "rb") as f:
                data = f.read()
        fixed = relabel_srgb_dds(data)
        if fixed is None:
            raise
        return Image.open(io.BytesIO(fixed))
