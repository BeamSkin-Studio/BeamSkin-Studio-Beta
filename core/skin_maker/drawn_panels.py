from __future__ import annotations

import math
import threading
from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QRect

from core.skin_maker import depth
from core.skin_maker import selection as sel
from core.skin_maker.islands import Panels, Spread, drawn_fill
from core.skin_maker.tiles import TILE, Surface, keys_in, solid_cell

_SEEN = 16
_SAME = 0.93


class DrawnPanels:
    def __init__(self, picture: Surface, model: Optional[Panels] = None):
        self._picture = picture
        self._land: tuple = (-1, None)
        self._last: tuple = (None, None, None)
        self._lock = threading.Lock()
        self._model = None
        self._taken: tuple = (None, {})
        if model is not None and len(model.uv):
            shown = _shown(picture, model)[model.panel]
            if shown.any():
                self._model = Panels(model.uv[shown], model.panel[shown])
                self._faces = Spread(self._model.uv)

    def at(self, u: float, v: float) -> tuple:
        return u, v

    def area(self, spot: tuple, width: int, height: int) -> Callable:
        level = max(0, math.floor(math.log2(max(1.0, self._picture.width / width))))
        with self._lock:
            land = self._all(level)
            across, down = land.width, land.height
            panel = -1 if self._model is None else self._model.at(*spot)
            if panel >= 0:
                found = self._of_model(land, panel)
            else:
                x, y = (max(0, min(size - 1, math.floor(at * size))) for at, size in zip(spot, (across, down)))
                rim = max(1, round(max(1, min(8, round(width / 2048))) * across / width))
                mask = self._found(land, x, y, rim)

                def found(key):
                    return _simple(mask.tile(key))
        if (across, down) == (width, height):
            return found

        def area(key: tuple):
            columns, rows = (((k * TILE + np.arange(TILE) + 0.5) * size / whole).astype(int).clip(0, size - 1)
                             for k, size, whole in zip(key, (across, down), (width, height)))
            out = np.zeros((TILE, TILE), bool)
            for ty in range(rows[0] // TILE, rows[-1] // TILE + 1):
                for tx in range(columns[0] // TILE, columns[-1] // TILE + 1):
                    texels = found((tx, ty))
                    if texels is not False:
                        to = np.ix_(rows // TILE == ty, columns // TILE == tx)
                        out[to] = True if texels is True else texels[np.ix_(rows[rows // TILE == ty] % TILE,
                                                                            columns[columns // TILE == tx] % TILE)]
            return True if out.all() else out if out.any() else False
        return area

    def _of_model(self, land: Surface, panel: int) -> Callable:
        area = self._model.area(panel, land.width, land.height)

        def found(key):
            texels = area(key)
            if not isinstance(texels, np.ndarray):
                return texels
            texels = texels & (_whole(self._covered(land, key)) | ~_whole(_simple(land.tile(key))))
            return texels if texels.any() else False
        return found

    def _covered(self, land: Surface, key: tuple):
        if self._model is None:
            return False
        if self._taken[0] is not land:
            self._taken = (land, {})
        made = self._taken[1]
        if key not in made:
            matrix = (land.width, land.height, key[0] * TILE, key[1] * TILE)
            faces = self._faces.seen(matrix, (TILE, TILE))
            texels = drawn_fill(faces, matrix, (TILE, TILE)) if len(faces) else None
            made[key] = False if texels is None or not texels.any() else True if texels.all() else texels
        return made[key]

    def _free(self, land: Surface, key: tuple):
        drawn, taken = _simple(land.tile(key)), self._covered(land, key)
        if drawn is False or taken is False:
            return drawn
        if taken is True:
            return False
        texels = _whole(drawn) & ~taken
        return texels if texels.any() else False

    def _found(self, land: Surface, x: int, y: int, rim: int) -> Surface:
        key, texel = (x // TILE, y // TILE), (y % TILE, x % TILE)

        def there(mask) -> bool:
            tile = None if mask is None else mask.tile(key)
            return tile is not None and bool(tile[texel])
        if not there(land):
            beside = sel.inverted(sel.expand(land, rim))
            return beside if there(beside) else sel.inverted(land)
        if self._last[0] is not land or not there(self._last[1]):
            seed = np.zeros((TILE, TILE), bool)
            seed[texel] = True
            panel = Surface(land.width, land.height, 1)
            for tile, texels in sel.spilled(lambda k: self._free(land, k), {key: seed}, land.width, land.height).items():
                panel.put(tile, solid_cell(255, 1) if texels is True else texels.view(np.uint8) * np.uint8(255))
            around = sel.combine(sel.sharpened(sel.expand(panel, rim)), land, sel.SUBTRACT)
            self._last = (land, panel, sel.combine(around, panel, sel.ADD))
        return self._last[2]

    def _all(self, level: int) -> Surface:
        if self._land[0] != level:
            size = self._picture.size_at(level)
            drawn, inner, all_ = Surface(*size, 1), 0, 0
            for key in keys_in(drawn.rect):
                cell = self._picture.cell(key, level)
                if cell is None:
                    continue
                if cell.solid is not None:
                    if depth.as_bytes(cell.array()[:1, :1])[0, 0, 3] > _SEEN:
                        drawn.put(key, solid_cell(255, 1))
                        all_, inner = all_ + (TILE - 4) ** 2, inner + (TILE - 4) ** 2
                    continue
                seen = depth.as_bytes(cell.array())[..., 3] > _SEEN
                drawn.put(key, seen.view(np.uint8) * np.uint8(255))
                middle = seen[2:-2, 2:-2]
                all_ += int(np.count_nonzero(middle))
                inner += int(np.count_nonzero(middle & seen[:-4, 2:-2] & seen[4:, 2:-2] & seen[2:-2, :-4] & seen[2:-2, 4:]))
            if inner * 2 < all_:
                drawn = sel.without_holes(drawn)
            self._land = (level, drawn)
        return self._land[1]


def _simple(tile):
    if tile is None:
        return False
    found = tile >= 128
    return True if found.all() else found if found.any() else False


def _whole(found) -> np.ndarray:
    return found if isinstance(found, np.ndarray) else np.full((TILE, TILE), found)


def _fill_of(picture: Surface) -> Optional[np.ndarray]:
    texels = [cell.array()[::16, ::16].reshape(-1, 4) for cell in picture.cells.values()]
    if not texels:
        return None
    drawn = np.concatenate(texels)
    drawn = drawn[drawn[:, 3] > _SEEN]
    colors, count = np.unique(np.ascontiguousarray(drawn).view(np.uint32).ravel(), return_counts=True)
    if not len(colors):
        return None
    most = colors[count.argmax()]
    if count.max() < 0.3 * count.sum() or len(drawn) < 0.1 * sum(map(len, texels)):
        return None
    return np.array([most], np.uint32).view(np.uint8)


def _shown(picture: Surface, model: Panels) -> np.ndarray:
    edges, owner = model.edges()
    way = (edges[:, 2:] - edges[:, :2]) * (picture.width, picture.height)
    long = np.hypot(*way.T)
    enough = long > 8
    edges, owner, long = edges[enough], owner[enough], long[enough]
    parts = (0.2, 0.4, 0.6, 0.8)
    spots = np.concatenate([edges[:, :2] * (1 - t) + edges[:, 2:] * t for t in parts]) * (picture.width, picture.height)
    spots = np.floor(spots).astype(int).clip(0, (picture.width - 1, picture.height - 1))
    found, near, fill = np.zeros(len(spots), bool), 2 if picture.width > 4096 else 1, _fill_of(picture)
    tiles = spots // TILE
    order = np.lexsort(tiles.T)
    starts = np.flatnonzero(np.r_[True, (np.diff(tiles[order], axis=0) != 0).any(1)]) if len(order) else []
    for first, last in zip(starts, [*starts[1:], len(order)]):
        which = order[first:last]
        tx, ty = (int(k) for k in tiles[which[0]])
        texels = picture.read(QRect(tx * TILE - near, ty * TILE - near, TILE + 2 * near, TILE + 2 * near))
        line = texels[..., 3] > _SEEN
        if fill is not None:
            line &= (np.abs(texels.astype(np.int16) - fill) > 40).any(-1)
        x, y = (spots[which] - (tx * TILE, ty * TILE)).T
        found[which] = np.any([line[y + dy, x + dx] for dy in range(2 * near + 1) for dx in range(2 * near + 1)], 0)
    owner, long, count = np.tile(owner, len(parts)), np.tile(long, len(parts)), len(model.size)
    return np.bincount(owner, long * found, count) > _SAME * np.maximum(np.bincount(owner, long, count), 1e-9)
