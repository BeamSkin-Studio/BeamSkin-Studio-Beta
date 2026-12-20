from __future__ import annotations

import math
import threading
import time
from collections import OrderedDict

MAX_BYTES = 512 * 1024 * 1024
MAX_AGE = 120.0

_LOCK = threading.Lock()
_CHAINS: "OrderedDict[int, list]" = OrderedDict()
_SIZES: dict = {}
_BORN: dict = {}
_TOTAL = [0]


def _drop(key) -> None:
    _CHAINS.pop(key, None)
    _BORN.pop(key, None)
    _TOTAL[0] -= _SIZES.pop(key, 0)


def build_chain(image) -> list:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage

    img = image.convertToFormat(QImage.Format_RGBA8888).mirrored(False, True)
    w, h = img.width(), img.height()
    levels = int(math.floor(math.log2(max(w, h)))) + 1
    out = []
    level_img = img
    for level in range(levels):
        lw, lh = level_img.width(), level_img.height()
        out.append((lw, lh, bytes(memoryview(level_img.constBits())[:lw * lh * 4])))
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


def put(image, chain=None) -> None:
    key = _key(image)
    if key is None or image.isNull():
        return
    if chain is None:
        chain = build_chain(image)
    size = sum(len(level[2]) for level in chain)
    now = time.monotonic()
    with _LOCK:
        for old in [k for k, born in _BORN.items() if now - born > MAX_AGE]:
            _drop(old)
        if key in _CHAINS:
            _CHAINS.move_to_end(key)
            return
        _CHAINS[key] = chain
        _SIZES[key] = size
        _BORN[key] = now
        _TOTAL[0] += size
        while _TOTAL[0] > MAX_BYTES and len(_CHAINS) > 1:
            _drop(next(iter(_CHAINS)))


def has(image) -> bool:
    key = _key(image)
    with _LOCK:
        return key in _CHAINS


def take(image):
    key = _key(image)
    if key is None:
        return None
    with _LOCK:
        chain = _CHAINS.get(key)
        if chain is not None:
            _drop(key)
        return chain


def clear() -> None:
    with _LOCK:
        _CHAINS.clear()
        _SIZES.clear()
        _BORN.clear()
        _TOTAL[0] = 0
