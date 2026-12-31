from __future__ import annotations

import io
import struct
import threading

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
    from PIL import DdsImagePlugin, Image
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


BCN_BLOCK_BYTES = {1: 8, 2: 16, 3: 16, 4: 8, 5: 16, 6: 16, 7: 16}
_BAND_ROWS = 128
_MANY_ROWS = 1024
_POOL = None
_POOL_LOCK = threading.Lock()


def _pool():
    global _POOL
    with _POOL_LOCK:
        if _POOL is None:
            import os
            from concurrent.futures import ThreadPoolExecutor
            _POOL = ThreadPoolExecutor(max_workers=max(1, min(8, (os.cpu_count() or 2))),
                                       thread_name_prefix="bcn-decode")
        return _POOL


def _bcn_plan(im):
    tile = getattr(im, "tile", None)
    if getattr(im, "format", None) != "DDS" or not tile or len(tile) != 1:
        return None
    name, extents, offset, args = tile[0]
    if name != "bcn" or not isinstance(args, tuple) or not args or args[0] not in BCN_BLOCK_BYTES:
        return None
    width, height = im.size
    if tuple(extents) != (0, 0, width, height) or width <= 0 or height <= 0 or offset < 0:
        return None
    if getattr(im, "fp", None) is None:
        return None
    row_bytes = ((width + 3) // 4) * BCN_BLOCK_BYTES[args[0]]
    return offset, args, width, height, row_bytes, (height + 3) // 4


def decoded(im):
    from PIL import Image
    plan = _bcn_plan(im)
    if plan is None:
        im.load()
        return im
    _offset, args, width, height, row_bytes, rows = plan
    fp = im.fp
    try:
        start = fp.tell()
        data = fp.read(row_bytes * rows)
    except (OSError, ValueError):
        return _fallback(im, fp, None)
    if len(data) != row_bytes * rows:
        return _fallback(im, fp, start)
    view = memoryview(data)
    config = getattr(im, "decoderconfig", ())

    def band(first: int, last: int):
        top, bottom = first * 4, min(height, last * 4)
        part = Image.new(im.mode, (width, bottom - top))
        decoder = Image._getdecoder(im.mode, "bcn", args, config)
        try:
            decoder.setimage(part.im, (0, 0, width, bottom - top))
            consumed, err = decoder.decode(view[first * row_bytes:last * row_bytes])
        finally:
            decoder.cleanup()
        return part if consumed < 0 and err >= 0 else None

    count = max(1, min(rows // _BAND_ROWS, 16))
    if count == 1:
        whole = band(0, rows)
        return whole if whole is not None else _fallback(im, fp, start)
    edges = [rows * i // count for i in range(count + 1)]
    parts = list(_pool().map(band, edges[:-1], edges[1:]))
    if any(part is None for part in parts):
        return _fallback(im, fp, start)
    out = Image.new(im.mode, im.size)
    for first, part in zip(edges, parts):
        out.paste(part, (0, first * 4))
    return out


_LAYOUTS = {"RGBA": ("RGBA", 4), "RGB": ("RGBX", 4), "L": ("L", 1)}


def _on_array(pixels, mode: str):
    from PIL import Image
    return Image.frombuffer(mode, (pixels.shape[1], pixels.shape[0]), pixels, "raw", mode, 0, 1)


def _decode_into(pixels, mode: str, pil_mode: str, args, config, blocks, row_bytes: int) -> bool:
    from PIL import Image
    height, width = pixels.shape[:2]
    rows = (height + 3) // 4

    def band(first: int, last: int) -> bool:
        part = _on_array(pixels[first * 4:min(height, last * 4)], mode)
        decoder = Image._getdecoder(pil_mode, "bcn", args, config)
        try:
            decoder.setimage(part.im, (0, 0, *part.size))
            consumed, err = decoder.decode(blocks[first * row_bytes:last * row_bytes])
        finally:
            decoder.cleanup()
        return consumed < 0 and err >= 0

    count = min(rows // _BAND_ROWS, 16) if rows >= _MANY_ROWS else 1
    if count <= 1:
        return band(0, rows)
    edges = [rows * i // count for i in range(count + 1)]
    return all(list(_pool().map(band, edges[:-1], edges[1:])))


def _shrunk(pixels, mode: str, cap: int):
    import numpy as np
    from PIL import Image
    if max(pixels.shape[:2]) <= cap:
        return pixels
    image = _on_array(pixels, mode)
    image.thumbnail((cap, cap), Image.Resampling.LANCZOS)
    out = np.empty((image.height, image.width, *pixels.shape[2:]), np.uint8)
    _on_array(out, mode).im.paste(image.im, (0, 0, image.width, image.height))
    return out


def _grey(pixels):
    import numpy as np
    wide = np.multiply(pixels, 0x010101, dtype=np.uint32)
    wide |= np.uint32(0xFF000000)
    return wide.view(np.uint8).reshape(*wide.shape, 4)


def load_rgba(data, cap: int, opaque: bool = False):
    import numpy as np
    view = memoryview(data)
    if len(view) < 148 or view[:4] != b"DDS ":
        return None
    try:
        im = open_image(bytes(view[:148]))
    except Exception:
        return None
    plan = _bcn_plan(im)
    if plan is None or im.mode not in _LAYOUTS:
        return None
    _offset, args, width, height, row_bytes, rows = plan
    start = im.fp.tell()
    blocks = view[start:start + row_bytes * rows]
    if len(blocks) != row_bytes * rows:
        return None
    config = getattr(im, "decoderconfig", ())
    if args == (5, "BC5") and max(width, height) > cap:
        both = np.frombuffer(blocks, "<u8").reshape(-1, 2)
        wide = None
        for channel in (0, 1):
            pixels = np.empty((height, width), np.uint8)
            if not _decode_into(pixels, "L", "L", (4, "BC4"), config,
                                memoryview(both[:, channel].copy()).cast("B"), row_bytes // 2):
                return None
            pixels = _shrunk(pixels, "L", cap)
            if wide is None:
                wide = pixels.astype(np.uint32)
            else:
                wide |= np.left_shift(pixels, 8, dtype=np.uint32)
        wide |= np.uint32(0xFF000000)
        return wide.view(np.uint8).reshape(*wide.shape, 4)
    mode, depth = _LAYOUTS[im.mode]
    pixels = np.empty((height, width, 4) if depth == 4 else (height, width), np.uint8)
    if not _decode_into(pixels, mode, im.mode, args, config, blocks, row_bytes):
        return None
    if opaque and depth == 4:
        pixels[:, :, 3] = 255
    pixels = _shrunk(pixels, mode, cap)
    if depth == 1:
        return _grey(pixels)
    if im.mode == "RGB":
        pixels[:, :, 3] = 255
    return pixels


def _fallback(im, fp, start):
    if start is not None:
        try:
            fp.seek(start)
        except (OSError, ValueError):
            pass
    im.load()
    return im
