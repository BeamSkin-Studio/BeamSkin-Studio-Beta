from __future__ import annotations

import json
import os
import struct
import sys
import zlib

import numpy as np

from core.model_preview import disk_cache

_VERSION = 1
_HEADER = struct.Struct("<I")


def loader_signature(loader, takes_full: bool):
    module_name = getattr(loader, "__module__", None)
    qualname = getattr(loader, "__qualname__", "") or ""
    module = sys.modules.get(module_name or "")
    if module is None or not qualname or "<" in qualname or "." in qualname:
        return None
    try:
        from PySide6 import __version__ as pyside_version
        from PySide6.QtCore import qVersion
        try:
            from PIL import __version__ as pil_version
        except Exception:
            pil_version = None
        from core.model_preview import dds_compat, mip_cache, preview_jobs
        code = disk_cache.code_signature(module, preview_jobs, mip_cache, dds_compat,
                                         sys.modules[__name__])
    except Exception:
        return None
    return (code, module_name, qualname, bool(takes_full), pyside_version, qVersion(), pil_version)


def entry_path(stamp, cap: int, signature) -> str | None:
    if stamp is None or signature is None or not disk_cache.enabled():
        return None
    return disk_cache.path_for("textures", disk_cache.key_for("texture", _VERSION, stamp, cap, signature),
                               ".bin")


def store(path: str | None, image, chain) -> None:
    if not path or image is None or not chain:
        return
    try:
        from PySide6.QtGui import QImage
        w, h = image.width(), image.height()
        if (image.format() != QImage.Format_RGBA8888 or image.bytesPerLine() != w * 4
                or (chain[0][0], chain[0][1]) != (w, h)):
            return
        header = json.dumps({"levels": [[lw, lh] for lw, lh, _ in chain]}).encode("ascii")
        body = zlib.compress(b"".join(level[2] for level in chain), 1)
    except Exception:
        return

    def write(f):
        f.write(_HEADER.pack(len(header)))
        f.write(header)
        f.write(body)

    disk_cache.write_atomic(path, write)


def load(path: str | None):
    if not path or not os.path.isfile(path):
        return None
    try:
        from PySide6.QtGui import QImage
        with open(path, "rb") as f:
            data = f.read()
        (size,) = _HEADER.unpack_from(data, 0)
        start = _HEADER.size + size
        levels = json.loads(data[_HEADER.size:start].decode("ascii"))["levels"]
        body = memoryview(zlib.decompress(data[start:]))
        del data
        chain, offset = [], 0
        for lw, lh in levels:
            end = offset + int(lw) * int(lh) * 4
            chain.append((int(lw), int(lh), body[offset:end]))
            offset = end
        if not chain or offset != len(body):
            raise ValueError("size does not match")
        w, h, bits = chain[0]
        image = QImage(w, h, QImage.Format_RGBA8888)
        if image.isNull() or image.bytesPerLine() != w * 4:
            raise ValueError("unreadable image")
        rows = np.frombuffer(bits, dtype=np.uint8).reshape(h, w * 4)
        np.frombuffer(image.bits(), dtype=np.uint8).reshape(h, w * 4)[:] = rows[::-1]
    except Exception as e:
        print(f"[DEBUG] model preview: cached texture unreadable, decoding again: {type(e).__name__}: {e}")
        disk_cache.remove(path)
        return None
    disk_cache.touch(path)
    return image, chain
