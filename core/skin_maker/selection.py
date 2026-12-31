from __future__ import annotations

import math
import os
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QPainter, QPainterPath

from core.skin_maker import depth
from core.skin_maker.effects import widened
from core.skin_maker.tiles import TILE, Cell, Surface, _halve, empty, keys_in, painting, solid_cell, straight, tile_rect
from core.skin_maker.work import run_all

REPLACE, ADD, SUBTRACT, INTERSECT, INVERT = "replace", "add", "subtract", "intersect", "invert"
EACH, PREMULTIPLIED, STRAIGHT = "each", "premultiplied", "straight"
_BLOCK = 4


def from_rect(width: int, height: int, rect: QRect) -> Surface:
    out = Surface(width, height, 1)
    rect = rect.intersected(out.rect)
    for key in keys_in(rect):
        area = tile_rect(key)
        if rect.contains(area):
            out.put(key, solid_cell(255, 1))
            continue
        part = rect.intersected(area).translated(-area.topLeft())
        tile = empty(1)
        tile[part.top():part.bottom() + 1, part.left():part.right() + 1] = 255
        out.put(key, tile)
    return out


def from_path(width: int, height: int, path: QPainterPath, smooth: bool = True) -> Surface:
    out = Surface(width, height, 1)
    for key in keys_in(path.boundingRect().toAlignedRect().intersected(out.rect)):
        tile = empty(1)
        with painting(tile) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, smooth)
            painter.translate(-key[0] * TILE, -key[1] * TILE)
            painter.fillPath(path, Qt.GlobalColor.black)
        out.put(key, tile)
    out._trim()
    return out


def ellipse(rect: QRectF) -> QPainterPath:
    path = QPainterPath()
    path.addEllipse(rect)
    return path


def lasso(points) -> QPainterPath:
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(QPointF(*point))
    path.closeSubpath()
    return path


def combine(old: Surface | None, new: Surface, mode: str) -> Surface | None:
    if old is None:
        return inverted(new) if mode == SUBTRACT else new
    if mode == REPLACE:
        return new
    bits = max(old.bits, new.bits)
    old, new, full = old.with_bits(bits), new.with_bits(bits), 255 if bits == 8 else 65535
    out = Surface(new.width, new.height, 1, bits)
    for key in set(old.cells) | set(new.cells):
        a, b = old.tile(key), new.tile(key)
        if mode == ADD:
            tile = b if a is None else a if b is None else np.maximum(a, b)
        elif mode == SUBTRACT:
            tile = None if a is None else a if b is None else np.minimum(a, full - b)
        elif mode == INVERT:
            tile = b if a is None else a if b is None else np.where(a > b, a - b, b - a)
        else:
            tile = None if a is None or b is None else np.minimum(a, b)
        if tile is not None:
            source = old if tile is a else new if tile is b else None
            out.put(key, tile if source is None else source.cells[key])
    return out


def inverted(selection: Surface) -> Surface:
    out, full = Surface(selection.width, selection.height, 1, selection.bits), 255 if selection.bits == 8 else 65535
    for key in keys_in(out.rect):
        cell = selection.cells.get(key)
        out.put(key, solid_cell(full, 1, out.bits) if cell is None else None if cell.full else full - cell.array())
    out._trim()
    return out


def _changed(source: Surface, margin: int, fn: Callable, tiles: int = _BLOCK) -> Surface:
    out = Surface(source.width, source.height, 1, source.bits)
    reach = -(-margin // TILE)
    wanted = set()
    for x, y in source.cells:
        near = [(x + dx, y + dy) for dy in range(-reach, reach + 1) for dx in range(-reach, reach + 1)]
        first = source.cells[(x, y)]
        if first.solid is not None and all(source.cells.get(k) is first for k in near
                                           if tile_rect(k).intersects(source.rect)):
            out.put((x, y), first)
        else:
            wanted.update(near)
    side = tiles * TILE
    area = source.rect
    blocks: dict = {}
    for x, y in wanted:
        if x >= 0 and y >= 0 and (x, y) not in out.cells and tile_rect((x, y)).intersects(area):
            blocks.setdefault((x // tiles, y // tiles), []).append((x, y))

    def work(place):
        block = QRect(place[0] * side, place[1] * side, side, side)
        done = fn(depth.worked(source.read(block.adjusted(-margin, -margin, margin, margin))), block)
        for x, y in blocks[place]:
            px, py = margin + x * TILE - block.x(), margin + y * TILE - block.y()
            out.put((x, y), np.ascontiguousarray(done[py:py + TILE, px:px + TILE]).copy())
    if len(blocks) < 3:
        for place in blocks:
            work(place)
    else:
        with ThreadPoolExecutor(max(2, min(8, (os.cpu_count() or 4) - 2))) as pool:
            list(pool.map(work, blocks))
    out._trim()
    return out


def feather(selection: Surface, radius: float) -> Surface:
    from PIL import Image, ImageFilter
    if radius <= 0:
        return selection

    def blur(texels, _block):
        if texels.dtype != np.uint8:
            return depth.blurred(texels, radius / 2)
        return np.asarray(Image.fromarray(texels).filter(ImageFilter.GaussianBlur(radius / 2)))
    return _changed(selection, int(radius * 1.5) + 2, blur)


def _outside(texels: np.ndarray, block: QRect, margin: int, picture: QRect, value: Optional[int] = None) -> np.ndarray:
    around = block.adjusted(-margin, -margin, margin, margin)
    if picture.contains(around):
        return texels
    part = around.intersected(picture).translated(-around.topLeft())
    inside = texels[part.top():part.bottom() + 1, part.left():part.right() + 1]
    room = ((part.top(), around.height() - 1 - part.bottom()), (part.left(), around.width() - 1 - part.right()))
    return np.pad(inside, room, "edge") if value is None else np.pad(inside, room, constant_values=value)


def _by_edge(selection: Surface, far: float, fn: Callable, beyond: int = 0) -> Surface:
    from PIL import Image
    level = max(0, math.ceil(math.log2(max(far, 1) / 32)))
    size = 1 << level
    margin = (math.ceil(far / size) + 2) * size

    def work(texels, block):
        if beyond:
            texels = _outside(texels, block, margin, selection.rect, beyond)
        if not level:
            return fn(texels, 1)
        small = texels
        for _ in range(level):
            small = _halve(small)
        return np.asarray(Image.fromarray(fn(small, 1 / size)).resize(texels.shape[::-1], Image.Resampling.BILINEAR))
    return _changed(selection, margin, work, max(2, 2 * level))


def expand(selection: Surface, radius: int) -> Surface:
    by = max(-500, min(500, int(radius)))
    return _by_edge(selection, abs(by), lambda t, scale: widened(t, by * scale), 255 if by < 0 else 0) if by else selection


def outline(selection: Surface, width: float, where: str = "center") -> Surface:
    outer = {"outside": width, "inside": 0}.get(where, width / 2)
    inner = width - outer
    return _by_edge(selection, max(outer, inner), lambda t, scale: np.minimum(widened(t, outer * scale), 255 - widened(t, -inner * scale)))


def smooth(selection: Surface, radius: int) -> Surface:
    from PIL import Image, ImageFilter
    margin = radius + 2

    def most(texels, block):
        near = _outside(texels, block, margin, selection.rect)
        near = Image.fromarray(near).filter(ImageFilter.BoxBlur(radius)) if texels.dtype == np.uint8 else depth.blurred(near, radius, 1)
        return ((np.asarray(near, np.float32) - 127.5) * (radius + 0.5) + 127.5).clip(0, 255).astype(texels.dtype)
    return _changed(selection, margin, most)


def sharpened(selection: Surface) -> Surface:
    return _changed(selection, 0, lambda t, _block: (t >= 128).view(np.uint8) * np.uint8(255))


def _matches(array: np.ndarray, color: np.ndarray, tolerance: int, way: str):
    if way == EACH:
        return (np.where(array > color, array - color, color - array) <= tolerance).all(-1)
    if way == STRAIGHT:
        array, color = straight(array), straight(color.reshape(1, 1, 4))[0, 0]
    apart = array.astype(np.int32) - color.astype(np.int32)
    reach = max(1.0, 255 * (tolerance / 100) ** 2) if tolerance else 0
    return (apart * apart).sum(-1) <= (2 * reach) ** 2


def _flood(area: np.ndarray, seeds: np.ndarray) -> np.ndarray:
    def runs(a):
        starts = a.copy()
        starts[:, 1:] &= ~a[:, :-1]
        return np.cumsum(starts.ravel(), dtype=np.int32).reshape(a.shape)
    rows, columns = runs(area), runs(area.T)
    filled = seeds & area
    count = -1
    while True:
        for ids, view, mask in ((rows, filled, area), (columns, filled.T, area.T)):
            hit = np.zeros(int(ids[-1, -1]) + 1, bool)
            hit[ids[view]] = True
            view |= hit[ids] & mask
        now = int(np.count_nonzero(filled))
        if now == count:
            return filled
        count = now


def _within(found, key: tuple, width: int, height: int):
    right, bottom = width - key[0] * TILE, height - key[1] * TILE
    if (right < TILE or bottom < TILE) and found is not False:
        found = np.ones((TILE, TILE), bool) if found is True else found
        found[max(0, bottom):], found[:, max(0, right):] = False, False
    return True if isinstance(found, np.ndarray) and found.all() else found


def spilled(area: Callable, starts: dict, width: int, height: int, progress: Callable = lambda done: None) -> dict:
    filled: dict = {}
    waiting = dict(starts)
    columns, rows = (width - 1) // TILE + 1, (height - 1) // TILE + 1
    while waiting:
        key, seeds = waiting.popitem()
        mask, have = area(key), filled.get(key)
        if mask is False or have is True or not seeds.any():
            continue
        if mask is True:
            now = filled[key] = True
        else:
            seeds = seeds & mask
            if have is not None:
                if not (seeds & ~have).any():
                    continue
                seeds |= have
            elif not seeds.any():
                continue
            now = filled[key] = _flood(mask, seeds)
        for dx, dy, edge, put in ((-1, 0, np.s_[:, 0], np.s_[:, -1]), (1, 0, np.s_[:, -1], np.s_[:, 0]),
                                  (0, -1, np.s_[0], np.s_[-1]), (0, 1, np.s_[-1], np.s_[0])):
            near = (key[0] + dx, key[1] + dy)
            if not (0 <= near[0] < columns and 0 <= near[1] < rows) or filled.get(near) is True:
                continue
            border = True if now is True else now[edge]
            if border is not True and not border.any():
                continue
            if near not in waiting:
                waiting[near] = np.zeros((TILE, TILE), bool)
            waiting[near][put] |= border
        progress(len(filled) / (columns * rows))
    return filled


def _plain(cell_at: Callable) -> Callable:
    def at(key):
        cell = cell_at(key)
        return cell if cell is None else cell.with_bits(8)
    return at


def _stored(out: Surface, key: tuple, found) -> None:
    out.put(key, solid_cell(255, 1) if found is True else found.view(np.uint8) * np.uint8(255))


def wand(cell_at: Callable, width: int, height: int, x: int, y: int, tolerance: int,
         contiguous: bool = True, progress: Callable = lambda done: None, way: str = EACH,
         inside: Optional[Callable] = None) -> Surface:
    out = Surface(width, height, 1)
    if not (0 <= x < width and 0 <= y < height):
        return out
    start, cell_at = (x // TILE, y // TILE), _plain(cell_at)
    cell = cell_at(start)
    color = np.zeros(4, np.uint8) if cell is None else cell.array()[y % TILE, x % TILE].copy()
    seen: dict = {}

    def area(key):
        if key not in seen:
            cell: Cell | None = cell_at(key)
            there = True if inside is None else inside(key)
            if there is False:
                found = False
            elif cell is None or cell.solid is not None:
                texels = np.zeros((1, 1, 4), np.uint8) if cell is None else cell.array()[:1, :1]
                found = there if _matches(texels, color, tolerance, way)[0, 0] else False
            else:
                found = _matches(cell.array(), color, tolerance, way)
                if there is not True:
                    found &= there
            if isinstance(found, np.ndarray) and found is there:
                found = found.copy()
            seen[key] = _within(found, key, width, height)
        return seen[key]

    if not contiguous:
        keys = keys_in(out.rect)
        for i, key in enumerate(keys):
            found = area(key)
            if found is not False:
                _stored(out, key, found)
            seen.clear()
            if not i % 64:
                progress(i / len(keys))
        return out
    first = np.zeros((TILE, TILE), bool)
    first[y % TILE, x % TILE] = True
    for key, found in spilled(area, {start: first}, width, height, progress).items():
        _stored(out, key, found)
    return out


def alike(selection: Surface, cell_at: Callable, tolerance: int, contiguous: bool, progress: Callable = lambda done: None) -> Surface:
    colors, clear, cell_at, exact = np.zeros((128, 128, 128), bool), False, _plain(cell_at), selection
    selection = selection.with_bits(8)
    for key, mask in selection.cells.items():
        cell = cell_at(key)
        if cell is None:
            clear = True
            continue
        texels = cell.array()[:1, 0] if cell.solid is not None else cell.array()[mask.array() >= 128]
        there = texels[:, 3] >= 128
        clear |= not there.all()
        blue, green, red = (texels[there, i] >> 1 for i in range(3))
        colors[blue, green, red] = True
    by = (tolerance + 1) // 2
    for axis in range(3) if by else ():
        found = np.concatenate([np.zeros_like(colors.take([0], axis), np.int32), np.cumsum(colors, axis, np.int32)], axis)
        steps = np.arange(128)
        colors = found.take(np.minimum(steps + by + 1, 128), axis) > found.take(np.maximum(steps - by, 0), axis)
    seen: dict = {}

    def area(key):
        if key not in seen:
            cell = cell_at(key)
            if cell is None:
                found = clear
            else:
                texels = cell.array()[:1, :1] if cell.solid is not None else cell.array()
                found = np.where(texels[..., 3] >= 128, colors[texels[..., 0] >> 1, texels[..., 1] >> 1, texels[..., 2] >> 1], clear)
                found = bool(found[0, 0]) if cell.solid is not None else found
            seen[key] = _within(found, key, selection.width, selection.height)
        return seen[key]
    made = Surface(selection.width, selection.height, 1)
    if contiguous:
        starts = {key: cell.array() >= 128 for key, cell in selection.cells.items()}
        for key, found in spilled(area, starts, selection.width, selection.height, progress).items():
            _stored(made, key, found)
    else:
        keys = keys_in(selection.rect)
        for i, key in enumerate(keys):
            found = area(key)
            if found is not False:
                _stored(made, key, found)
            seen.clear()
            if not i % 64:
                progress(i / len(keys))
    return combine(exact, made, ADD)


def without_holes(selection: Surface, progress: Callable = lambda done: None) -> Surface:
    width, height, full = selection.width, selection.height, 255 if selection.bits == 8 else 65535
    seen: dict = {}

    def area(key):
        if key not in seen:
            cell = selection.cells.get(key)
            found = True if cell is None else cell.solid <= full // 2 if cell.solid is not None else cell.array() <= full // 2
            seen[key] = _within(found, key, width, height)
        return seen[key]
    starts = {}
    last_x, last_y = (width - 1) // TILE, (height - 1) // TILE
    for x, y in keys_in(selection.rect):
        seeds = np.zeros((TILE, TILE), bool)
        for there, line in ((x == 0, np.s_[:, 0]), (x == last_x, np.s_[:, (width - 1) % TILE]), (y == 0, np.s_[0]),
                            (y == last_y, np.s_[(height - 1) % TILE])):
            if there:
                seeds[line] = True
        if seeds.any():
            starts[(x, y)] = seeds
    around = spilled(area, starts, width, height, progress)
    out = Surface(width, height, 1, selection.bits)
    for key in keys_in(out.rect):
        free, old = around.get(key), selection.cells.get(key)
        if free is True:
            out.put(key, old)
            continue
        made = np.full((TILE, TILE), full, depth.kind(out.bits))
        if free is not None:
            near = free.copy()
            near[1:] |= free[:-1]
            near[:-1] |= free[1:]
            near[:, 1:] |= free[:, :-1]
            near[:, :-1] |= free[:, 1:]
            made[near] = 0 if old is None else old.array()[near]
        found = _within(True, key, width, height)
        if found is not True:
            made[~found] = 0
        out.put(key, made)
    out._trim()
    return out


def by_color(cell_at: Callable, width: int, height: int, what, fuzziness: int, progress: Callable = lambda done: None,
             cancelled: Callable = lambda: False) -> Optional[Surface]:
    out, bits = Surface(width, height, 1), set()

    def one(key):
        cell = cell_at(key)
        if cell is None:
            return None
        bits.add(cell.bits)
        made = color_mask(cell.array()[:1, :1] if cell.solid is not None else cell.array(), what, fuzziness)
        if cell.solid is not None and made[0, 0]:
            made = np.full((TILE, TILE), made[0, 0], made.dtype)
        elif not made.any():
            return None
        inside = _within(True, key, width, height)
        if inside is not True:
            made[~inside] = 0
        return made
    keys = keys_in(out.rect)
    found = run_all(one, keys, progress, cancelled)
    out.bits = max(bits, default=8)
    for key, made in zip(keys, found or ()):
        out.put(key, made)
    return None if found is None else out


def color_mask(texels: np.ndarray, what, fuzziness: int) -> np.ndarray:
    alpha, fine = depth.worked(texels[..., 3]), texels.dtype != np.uint8
    color = straight(texels)[..., :3]
    if isinstance(what, str):
        light = color.astype(np.float32) @ np.float32([0.3, 0.59, 0.11])
        near = {"highlights": light - (255 - 105), "shadows": 105 - light}.get(what, 80 - np.abs(light - 128))
        made = (near * 255 / max(1, fuzziness) + 127.5).clip(0, 255)
    else:
        far = np.abs(color - np.float32(what)).max(-1) if fine else np.abs(color.astype(np.int16) - np.int16(what)).max(-1).astype(np.float32)
        half = fuzziness / 2
        made = (255 * (1 - (far - half) / (half + 1))).clip(0, 255)
    made = made * (alpha / np.float32(255))
    return made.astype(np.float32) if fine else (made + 0.5).astype(np.uint8)
