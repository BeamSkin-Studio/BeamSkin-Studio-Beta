from __future__ import annotations

import math
import os
import struct
import tempfile
import threading
import time
import uuid
import weakref
from typing import Optional

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF
from PySide6.QtGui import QPainter, QPolygonF, QTransform

from core.skin_maker.tiles import TILE, Surface, image_of, keys_in, make_cell
from core.skin_maker.work import run_all

SMART = "smart"
_lock = threading.RLock()
_MOST = 1 << 30


class Seen:
    _all: "weakref.WeakSet" = weakref.WeakSet()

    def __init__(self):
        self.known, self.surface, self.used = False, None, 0.0

    def put(self, surface: Optional[Surface]) -> None:
        with _lock:
            self.known, self.surface, self.used = True, surface, time.monotonic()
            Seen._all.add(self)
            there, size = sorted((one for one in Seen._all if one.surface is not None), key=lambda one: -one.used), 0
            for i, one in enumerate(there):
                size += len(one.surface.cells) * TILE * TILE * one.surface.bits // 2
                if i and size > _MOST:
                    one.known, one.surface = False, None


def ending(data, name: str) -> str:
    start = bytes(data[:16])
    for sign, ext in ((b"8BPS\0\2", ".psb"), (b"8BPS", ".psd"), (b"\x89PNG", ".png"), (b"\xff\xd8", ".jpg"), (b"DDS ", ".dds"), (b"GIF8", ".gif"), (b"gimp xcf", ".xcf"),
                      (b"PDN3", ".pdn"), (b"II*\0", ".tif"), (b"MM\0*", ".tif"), (b"BM", ".bmp"), (b"%PDF", ".pdf")):
        if start.startswith(sign):
            return ext
    return os.path.splitext(name)[1].lower() or ".psb"


def opened(data, name: str):
    from core.skin_maker import formats
    with tempfile.TemporaryDirectory(prefix="bss_inside_") as folder:
        path = os.path.join(folder, "picture" + ending(data, name))
        with open(path, "wb") as f:
            f.write(data)
        return formats.read_any(path)


def packed(snapshot, name: str, quick: bool = False) -> tuple:
    from core.skin_maker import formats
    stem, notes = os.path.splitext(name)[0] or "Smart object", set()
    with tempfile.TemporaryDirectory(prefix="bss_inside_") as folder:
        kind = ".psd" if name.lower().endswith(".psd") and max(snapshot.width, snapshot.height) <= 30000 else ".psb"
        for ext in (formats.PROJECT,) if quick else (kind, formats.PROJECT):
            path = os.path.join(folder, "picture" + ext)
            if ext == formats.PROJECT:
                formats.save_project(path, snapshot)
            else:
                notes = formats.write_layers(path, snapshot)
            if not notes or ext == formats.PROJECT:
                with open(path, "rb") as f:
                    return f.read(), stem + ext
    raise OSError(name)


def made_of(layers: list, width: int, height: int, bits: int, name: str, quick: bool = False) -> tuple:
    from core.skin_maker.document import Document
    from core.skin_maker.foreign import composed
    document = Document(width, height, None, bits=bits)
    document.root.children.clear()
    for layer in layers:
        one = layer.duplicate()
        for part in (one, *(one.walk() if hasattr(one, "walk") else ())):
            part.channel = "color"
        document.root.add(document.fitted(one))
    where = document.snapshot().filled_box()
    where = where if where is not None and not where.isEmpty() else document.rect
    if where != document.rect:
        document.cropped(where)()
    data, name = packed(document.snapshot(), name, quick)
    out = {"data": data, "name": name, "uid": str(uuid.uuid4()), "width": where.width(), "height": where.height(), "seen": Seen()}
    out["seen"].put(composed(document.root.children, document.width, document.height))
    return out, QTransform.fromTranslate(where.x(), where.y())


def layers_of(settings: dict, matrix: QTransform, width: int, height: int, bits: int) -> list:
    from core.skin_maker import formats
    document = formats.foreign_document(opened(settings["data"], settings["name"]))
    if document.bits != bits:
        document.in_bits(bits)()
    scale = QTransform.fromScale(settings["width"] / document.width, settings["height"] / document.height)
    if (document.width, document.height) != (width, height) or scale * matrix != QTransform():
        document._resized(width, height, scale * matrix, "", lambda done: None)()
    out = list(document.root.children)
    document.root.children = []
    for layer in out:
        layer.parent = None
    return out


_KNOWN_THERE = (".psd", ".psb", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".gif", ".bmp")


def for_photoshop(settings: dict) -> tuple:
    data, name = settings["data"], settings["name"]
    if ending(data, name) in _KNOWN_THERE:
        return data, name, set()
    from core.skin_maker import formats
    from core.skin_maker.scripts.runner import _plainly
    try:
        found = opened(data, name)
        with tempfile.TemporaryDirectory(prefix="bss_inside_") as folder:
            path = os.path.join(folder, "picture.psb")
            notes = formats.write_layers(path, _plainly(found))
            with open(path, "rb") as f:
                return f.read(), os.path.splitext(name)[0] + ".psb", notes
    except (OSError, ValueError) as e:
        print(f"[WARNING] skin_maker: what is in {name!a} not changed for Photoshop: {type(e).__name__}: {e}")
        return data, name, set()


def picture(settings: dict) -> Optional[Surface]:
    from core.skin_maker.foreign import composed
    data = settings.get("data")
    if not data:
        return None
    with _lock:
        seen = settings.setdefault("seen", Seen())
        if seen.known:
            seen.used = time.monotonic()
            return seen.surface
    try:
        found = opened(data, settings["name"])
        made = composed(found.layers, found.width, found.height)
    except (OSError, ValueError, MemoryError) as e:
        print(f"[WARNING] skin_maker: what is in {settings['name']!a} cannot be read: {type(e).__name__}: {e}")
        made = None
    seen.put(made)
    return made


def settings_of(data: bytes, name: str, uid: str = "") -> dict:
    out = {"data": bytes(data), "name": name, "uid": uid or str(uuid.uuid4()), "seen": Seen()}
    made = picture(out)
    if made is None:
        raise ValueError(name)
    return {**out, "width": made.width, "height": made.height}


def _plain(settings: dict) -> bool:
    return not settings.get("bent") and picture(settings) is not None


def still(settings: dict, matrix: QTransform, width: int, height: int, bits: int) -> Optional[Surface]:
    drawn = settings.get("drawn")
    return drawn if drawn is not None and (drawn.width, drawn.height, drawn.bits) == (width, height, bits) and matrix == settings["at"] else None


def box(settings: dict, matrix: QTransform) -> QRectF:
    if settings.get("bent") and settings.get("drawn") is not None:
        return (settings["at"].inverted()[0] * matrix).mapRect(QRectF(settings["drawn"].bounds()))
    return matrix.mapRect(QRectF(0, 0, settings["width"], settings["height"]))


def paint(painter: QPainter, settings: dict, matrix: QTransform) -> None:
    if _plain(settings):
        surface = picture(settings)
        place = QTransform.fromScale(settings["width"] / surface.width, settings["height"] / surface.height) * matrix
    elif settings.get("drawn") is not None:
        surface, place = settings["drawn"], settings["at"].inverted()[0] * matrix
    else:
        return
    painter.setTransform(place, True)
    whole = painter.transform()
    back, good = whole.inverted()
    if not good:
        return
    target = QRectF(painter.viewport())
    if painter.hasClipping():
        target = target.intersected(whole.mapRect(painter.clipBoundingRect()))
    much, level = abs(whole.determinant()) ** 0.5, 0
    while much < 0.75 and min(surface.width, surface.height) >> level + 1:
        much, level = much * 2, level + 1
    part = QRectF(surface.rect)
    if whole.isAffine():
        room = 3 << level
        part = part.intersected(back.mapRect(target).adjusted(-room, -room, room, room))
    if part.isEmpty():
        return
    step = 1 << level
    left, top = int(part.left()) // step, int(part.top()) // step
    right, bottom = -(int(-part.right() - 0.999) // step), -(int(-part.bottom() - 0.999) // step)
    right, bottom = min(right, -(-surface.width // step)), min(bottom, -(-surface.height // step))
    texels = surface.read(QRect(left, top, right - left, bottom - top), level)
    painter.drawImage(QRectF(left * step, top * step, (right - left) * step, (bottom - top) * step), image_of(texels))


def mesh_of(warp: dict, width: float, height: float) -> Optional[list]:
    found = warp.get("customEnvelopeWarp")
    if not isinstance(found, dict) or not isinstance(found.get("meshPoints"), dict):
        return None
    xs, ys = (found["meshPoints"].get(key) or [] for key in ("Hrzn", "Vrtc"))
    lines = []
    for key, long in (("quiltSliceX", width), ("quiltSliceY", height)):
        some = found.get(key)
        some = next((v for v in some.values() if isinstance(v, list)), []) if isinstance(some, dict) else some or []
        lines.append([float(v) for v in some] if len(some) > 1 else [0.0, float(long)])
    across, down = ((len(line) - 1) * 3 + 1 for line in lines)
    if len(xs) != len(ys) or len(xs) != across * down or any(b <= a for line in lines for a, b in zip(line, line[1:])):
        return None
    return [*lines, [[float(x), float(y)] for x, y in zip(xs, ys)]]


def _nodes(mesh: list, parts: int = 24) -> tuple:
    lines_x, lines_y, points = mesh
    t = np.linspace(0, 1, parts + 1)
    weight = np.stack([(1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3], 1)
    columns = (len(lines_x) - 1) * 3 + 1
    net = np.asarray(points, float).reshape(-1, columns, 2)

    def spread(net, lines):
        curves = [np.tensordot(weight, net[i * 3:i * 3 + 4], (1, 0)) for i in range(len(lines) - 1)]
        return np.concatenate([curve[bool(i):] for i, curve in enumerate(curves)])
    there = spread(np.swapaxes(spread(net, lines_y), 0, 1), lines_x).swapaxes(0, 1)
    across, down = (np.concatenate([np.linspace(a, b, parts + 1)[bool(i):] for i, (a, b) in enumerate(zip(line, line[1:]))]) for line in (lines_x, lines_y))
    return np.stack(np.meshgrid(across, down), -1), there


def _bent(settings: dict, matrix: QTransform, width: int, height: int, bits: int) -> Surface:
    source, out = picture(settings), Surface(width, height, 4, bits)
    start, there = _nodes(settings["mesh"])
    m = np.array([[matrix.m11(), matrix.m12(), matrix.m13()], [matrix.m21(), matrix.m22(), matrix.m23()], [matrix.m31(), matrix.m32(), matrix.m33()]])
    spots = np.dstack([there, np.ones(there.shape[:2])]) @ m
    spots = spots[..., :2] / spots[..., 2:]
    start = start * (source.width / settings["width"], source.height / settings["height"])
    a, b, c, d = (np.concatenate([start[y, x], spots[y, x]], -1).reshape(-1, 4) for y in (slice(-1), slice(1, None)) for x in (slice(-1), slice(1, None)))
    threes = np.concatenate([np.stack([a, b, d], 1), np.stack([a, d, c], 1)])
    low, high = threes[..., 2:].min(1), threes[..., 2:].max(1)
    one, two = threes[:, 1] - threes[:, 0], threes[:, 2] - threes[:, 0]
    size = [abs(one[:, i] * two[:, i + 1] - one[:, i + 1] * two[:, i]).sum() for i in (0, 2)]
    much, level = (size[1] / max(1e-9, size[0])) ** 0.5, 0
    while much < 0.75 and min(source.width, source.height) >> level + 1:
        much, level = much * 2, level + 1
    texels = source.read(QRect(0, 0, -(-source.width >> level), -(-source.height >> level)), level).astype(np.float32)
    texels *= np.float32((255 if bits == 8 else 65535) / (255 if source.bits == 8 else 65535))
    fine, area = 2, QRect(0, 0, width, height).intersected(QRectF(*low.min(0), *(high.max(0) - low.min(0))).toAlignedRect())

    def one(key):
        left, top = key[0] * TILE, key[1] * TILE
        seen = np.flatnonzero((high[:, 0] > left) & (low[:, 0] < left + TILE) & (high[:, 1] > top) & (low[:, 1] < top + TILE))
        where = np.full((TILE * fine, TILE * fine, 2), np.nan, np.float32)
        for i in seen:
            (u0, v0, x0, y0), (u1, v1, x1, y1), (u2, v2, x2, y2) = threes[i]
            full = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
            x_from, x_to = (min(TILE * fine, max(0, int(np.ceil((v - left) * fine - 0.5 + end)))) for v, end in ((low[i, 0], -1e-3), (high[i, 0], 1e-3)))
            y_from, y_to = (min(TILE * fine, max(0, int(np.ceil((v - top) * fine - 0.5 + end)))) for v, end in ((low[i, 1], -1e-3), (high[i, 1], 1e-3)))
            if x_to <= x_from or y_to <= y_from or abs(full) < 1e-12:
                continue
            x = (np.arange(x_from, x_to) + 0.5) / fine + left - x0
            y = ((np.arange(y_from, y_to) + 0.5) / fine + top - y0)[:, None]
            s, t = (x * (y2 - y0) - y * (x2 - x0)) / full, (y * (x1 - x0) - x * (y1 - y0)) / full
            inner = (s >= -1e-6) & (t >= -1e-6) & (s + t <= 1 + 1e-6)
            where[y_from:y_to, x_from:x_to][inner] = np.stack([u0 + s * (u1 - u0) + t * (u2 - u0), v0 + s * (v1 - v0) + t * (v2 - v0)], -1)[inner]
        there = ~np.isnan(where[..., 0])
        if not there.any():
            return None
        x, y = where[there].T / (1 << level) - 0.5
        x, y = np.clip(x, 0, texels.shape[1] - 1), np.clip(y, 0, texels.shape[0] - 1)
        xi, yi = np.minimum(x.astype(np.int32), max(0, texels.shape[1] - 2)), np.minimum(y.astype(np.int32), max(0, texels.shape[0] - 2))
        xf, yf = (x - xi)[:, None], (y - yi)[:, None]
        xn, yn = np.minimum(xi + 1, texels.shape[1] - 1), np.minimum(yi + 1, texels.shape[0] - 1)
        many = np.zeros((TILE * fine, TILE * fine, 4), np.float32)
        many[there] = (texels[yi, xi] * (1 - xf) + texels[yi, xn] * xf) * (1 - yf) + (texels[yn, xi] * (1 - xf) + texels[yn, xn] * xf) * yf
        mean = many.reshape(TILE, fine, TILE, fine, 4).mean((1, 3)) + 0.5
        mean[max(0, height - top):], mean[:, max(0, width - left):] = 0, 0
        return make_cell(mean.astype(np.uint8 if bits == 8 else np.uint16)) if mean.max() >= 1 else None
    keys = keys_in(area) if not area.isEmpty() else []
    out.cells = {key: cell for key, cell in zip(keys, run_all(one, keys)) if cell is not None}
    return out


def replaced(settings: dict, matrix: QTransform, data: bytes, name: str, width: int, height: int, bits: int) -> tuple:
    new = settings_of(data, name, settings["uid"])
    old = picture(settings)
    across, down = (settings["width"] / old.width, settings["height"] / old.height) if old is not None else (1.0, 1.0)
    new["width"], new["height"] = new["width"] * across, new["height"] * down
    same = (new["width"], new["height"]) == (settings["width"], settings["height"])
    if settings.get("mesh"):
        x, y = new["width"] / settings["width"], new["height"] / settings["height"]
        lines_x, lines_y, points = settings["mesh"]
        new.update(bent=True, mesh=[[v * x for v in lines_x], [v * y for v in lines_y], [[a * x, b * y] for a, b in points]])
    if not same:
        matrix = QTransform.fromTranslate((settings["width"] - new["width"]) / 2, (settings["height"] - new["height"]) / 2) * matrix
        if matrix.type() == QTransform.TransformationType.TxTranslate:
            matrix = QTransform.fromTranslate(math.floor(matrix.dx() + 0.5), math.floor(matrix.dy() + 0.5))
    if new.get("mesh"):
        new.update(drawn=_bent(new, matrix, width, height, bits), at=QTransform(matrix))
        words = blocks(settings, matrix) if same else None
        if words:
            new["blocks"] = words
    return new, matrix


def loses(settings: dict) -> bool:
    return bool(settings.get("bent")) and not settings.get("mesh")


def placed(width: float, height: float, corners) -> Optional[QTransform]:
    spots = [QPointF(x, y) for x, y in zip(corners[::2], corners[1::2])]
    found = QTransform.quadToQuad(QPolygonF([QPointF(0, 0), QPointF(width, 0), QPointF(width, height), QPointF(0, height)]), QPolygonF(spots))
    return found if isinstance(found, QTransform) and abs(found.determinant()) > 1e-12 else None


def corners(settings: dict, matrix: QTransform) -> list:
    w, h = settings["width"], settings["height"]
    return [v for x, y in ((0, 0), (w, 0), (w, h), (0, h)) for spot in [matrix.map(QPointF(x, y))] for v in (spot.x(), spot.y())]


def blocks(settings: dict, matrix: QTransform) -> Optional[dict]:
    kept = settings.get("blocks")
    if not kept or matrix == settings["at"]:
        return kept or None
    if b"FEid" in kept or b"FXid" in kept:
        return None
    now, out = struct.pack(">8d", *corners(settings, matrix)), {}
    for key, data in kept.items():
        data = bytes(data)
        if key == b"PlLd":
            at = 9 + data[8] + 16
            out[key] = data[:at] + now + data[at + 64:]
            continue
        for name in (b"\0\0\0\0Trnf", struct.pack(">I", 18) + b"nonAffineTransform"):
            at = data.find(name + b"VlLs" + struct.pack(">I", 8) + b"doub")
            if at >= 0:
                at += len(name) + 8
                data = data[:at] + b"".join(b"doub" + now[i:i + 8] for i in range(0, 64, 8)) + data[at + 96:]
        out[key] = data
    return out


def alone(settings: dict) -> dict:
    old, new = settings["uid"], str(uuid.uuid4())
    words = {key: data.replace(old.encode("utf-16-be"), new.encode("utf-16-be")).replace(old.encode("latin-1", "replace"), new.encode())
             for key, data in (settings.get("blocks") or {}).items()} if len(old) == len(new) else {}
    return {**settings, "uid": new, "blocks": words}


def same_file(layers, uid: str) -> list:
    return [layer for layer in layers if getattr(layer, "content", "") == SMART and layer.settings["uid"] == uid]


__all__ = ["SMART", "Seen", "alone", "blocks", "box", "corners", "ending", "for_photoshop", "layers_of", "loses", "made_of", "mesh_of", "opened", "packed", "paint", "picture", "placed", "replaced", "same_file", "settings_of", "still"]
