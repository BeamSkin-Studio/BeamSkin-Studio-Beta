from __future__ import annotations

import math
import sys
import threading
import time
from collections import OrderedDict

from core.model_preview import limits

MAX_AGE = 120.0

_LOCK = threading.Lock()
_WAITING: "OrderedDict[int, object]" = OrderedDict()
_SIZES: dict = {}
_BORN: dict = {}
_TOTAL = [0]
_UPLOADER = [None]
_WANTED = [True]
_VALUES_COME = [False]


def picture(data: bytes):
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    from PySide6.QtGui import QImage, QImageReader

    held = QByteArray(data)
    file = QBuffer(held)
    file.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(file)
    return reader.read() if reader.canRead() else QImage()


def as_rgba(image):
    from PySide6.QtGui import QImage

    rgba, w, h = QImage.Format_RGBA8888, image.width(), image.height()
    names = {QImage.Format_ARGB32: ("RGBA", "BGRA"), QImage.Format_RGB32: ("RGB", "BGRX")}.get(image.format())
    if names is None or w * h < 1 << 16 or sys.byteorder != "little":
        return image.convertToFormat(rgba)
    try:
        import numpy as np
        from PIL import Image
        pixels = np.empty((h, w, 4), np.uint8)
        target = Image.frombuffer("RGBA", (w, h), pixels, "raw", "RGBA", 0, 1)
        decoder = Image._getdecoder(names[0], "raw", (names[1], image.bytesPerLine(), 1), ())
        try:
            decoder.setimage(target.im, (0, 0, w, h))
            done, error = decoder.decode(image.constBits())
        finally:
            decoder.cleanup()
        if done >= 0 or error < 0:
            raise ValueError("not all of the picture")
    except Exception:
        return image.convertToFormat(rgba)
    return QImage(pixels, w, h, w * 4, rgba)


def set_uploader(uploader) -> None:
    _UPLOADER[0] = uploader
    if uploader is not None and _VALUES_COME[0]:
        expect_values()


def expect_values() -> None:
    _VALUES_COME[0] = _UPLOADER[0] is None
    if _UPLOADER[0] is not None:
        _UPLOADER[0].expect_values()


def set_wanted(wanted: bool) -> None:
    _WANTED[0] = wanted
    if not wanted:
        _UPLOADER[0] = None
        clear()


def hand_over() -> None:
    while _UPLOADER[0] is not None:
        with _LOCK:
            key, image = next(((key, what) for key, what in _WAITING.items()
                               if not isinstance(what, list)), (None, None))
            if key is None:
                return
            _drop(key)
        put(image)


def _drop(key) -> None:
    _WAITING.pop(key, None)
    _BORN.pop(key, None)
    _TOTAL[0] -= _SIZES.pop(key, 0)


_COPY_HELD = 1 << 18


def build_chain(image) -> list:
    import numpy as np
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage

    if not isinstance(image, QImage):
        image = image.picture()
    img = image.convertToFormat(QImage.Format_RGBA8888)
    w, h = img.width(), img.height()
    levels = int(math.floor(math.log2(max(w, h)))) + 1
    rows = np.frombuffer(img.constBits(), np.uint8).reshape(h, img.bytesPerLine())[:, :w * 4]
    flipped = np.empty((h, w * 4), np.uint8)
    np.copyto(flipped, rows[::-1])
    del rows
    out = [(w, h, flipped.reshape(-1))]
    level_img = QImage(flipped, w, h, w * 4, QImage.Format_RGBA8888)
    for level in range(levels):
        lw, lh = level_img.width(), level_img.height()
        if level:
            size = lw * lh * 4
            view = memoryview(level_img.constBits())[:size]
            out.append((lw, lh, bytes(view) if size <= _COPY_HELD
                        else np.frombuffer(view, np.uint8).copy()))
        if level + 1 < levels:
            level_img = level_img.scaled(max(1, lw // 2), max(1, lh // 2),
                                         Qt.IgnoreAspectRatio, Qt.SmoothTransformation
                                         ).convertToFormat(QImage.Format_RGBA8888)
    return out


def _key(image):
    try:
        return int(image.cacheKey())
    except Exception:
        return None


def put(image) -> None:
    key = _key(image)
    if key is None or image.isNull() or not _WANTED[0]:
        return
    uploader = _UPLOADER[0]
    if uploader is None:
        waiting, size = image, image.sizeInBytes()
    elif uploader.add(key, image) or uploader.makes_levels(image):
        return
    else:
        waiting = build_chain(image)
        size = sum(len(level[2]) for level in waiting)
    now = time.monotonic()
    with _LOCK:
        for old in [k for k, born in _BORN.items() if now - born > MAX_AGE]:
            _drop(old)
        if key in _WAITING:
            _WAITING.move_to_end(key)
            return
        _WAITING[key] = waiting
        _SIZES[key] = size
        _BORN[key] = now
        _TOTAL[0] += size
        while _TOTAL[0] > limits.chain_bytes() and len(_WAITING) > 1:
            _drop(next(iter(_WAITING)))


def has(image) -> bool:
    key = _key(image)
    uploader = _UPLOADER[0]
    if uploader is not None and uploader.has(key):
        return True
    with _LOCK:
        return key in _WAITING


def take(image):
    key = _key(image)
    if key is None:
        return None
    with _LOCK:
        waiting = _WAITING.get(key)
        _drop(key)
    return waiting if isinstance(waiting, list) else None


def clear() -> None:
    uploader = _UPLOADER[0]
    if uploader is not None:
        uploader.clear()
    with _LOCK:
        _WAITING.clear()
        _SIZES.clear()
        _BORN.clear()
        _TOTAL[0] = 0
