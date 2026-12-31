from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from core import mod_output

_ROWS = 64


def on_white(texels: np.ndarray) -> np.ndarray | None:
    out = np.empty_like(texels)

    def band(top: int) -> bool:
        part, made = texels[top:top + _ROWS], out[top:top + _ROWS]
        alpha = part[..., 3:]
        if alpha.min() == 255:
            made[:] = part
            return False
        alpha = alpha.astype(np.uint16)
        made[..., :3] = (part[..., :3] * alpha + (255 - alpha) * 255 + 127) // 255
        made[..., 3] = 255
        return True

    tops = range(0, len(texels), _ROWS)
    if texels.size < 1 << 22:
        found = [band(top) for top in tops]
    else:
        with ThreadPoolExecutor(max(1, min(8, (os.cpu_count() or 2) - 2)), "base-map") as pool:
            found = list(pool.map(band, tops))
    return out if any(found) else None


def _texels(path: str) -> np.ndarray | None:
    from core.model_preview import png_pixels
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n" or len(data) < 57:
        return None
    if data[25] in (0, 2) and data.find(b"tRNS", 0, max(0, data.find(b"IDAT"))) < 0:
        return None
    pixels = png_pixels.load_rgba(data, 1 << 20)
    if pixels is not None:
        return pixels
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    with Image.open(path) as picture:
        return np.asarray(picture.convert("RGBA"))


def _write(src: str, dst: str) -> bool:
    texels = _texels(src)
    white = on_white(texels) if texels is not None else None
    if white is None:
        return False
    from core.skin_maker import png
    height, width = white.shape[:2]
    png.write(dst, width, height, lambda top, count: white[top:top + count][..., [2, 1, 0, 3]],
              options=png.Options(colors=png.RGB))
    print(f"[DEBUG] base_map: the see-through parts are white in the mod: {src!r}")
    return True


def place(src: str, dst: str) -> None:
    links = mod_output.current()
    key = os.path.normcase(os.path.abspath(src)), "on white"
    made = links.made.get(key) if links is not None else None
    if made is None:
        made = os.path.join(links.folder(), f"{len(links.made)}.png") if links is not None else dst
        try:
            changed = _write(src, made)
        except Exception as e:
            print(f"[WARNING] base_map: {src!r}: {type(e).__name__}: {e}")
            changed = False
        if not changed:
            made = src
        if links is not None:
            links.made[key] = made
    if made != dst:
        mod_output.place(made, dst)
