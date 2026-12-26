from __future__ import annotations

from typing import Optional

import numpy as np

from core.skin_maker import styles
from core.skin_maker.blend import blend
from core.skin_maker.layers import AdjustLayer, GroupLayer, Layer, PixelLayer
from core.skin_maker.tiles import TILE, Surface, cut, empty, keys_in, make_cell, premultiplied, straight


def _weighed(tile: Optional[np.ndarray], value) -> Optional[np.ndarray]:
    if tile is None or isinstance(value, int) and value == 255:
        return tile
    if isinstance(value, int):
        if not value:
            return None
        value = np.full((TILE, TILE), value, np.uint8)
    return cut(tile, value)


def _between(old: Optional[np.ndarray], new: Optional[np.ndarray], amount: float, value) -> Optional[np.ndarray]:
    if old is None and new is None:
        return None
    weight = np.asarray(value, np.float32)[..., None] * np.float32(amount / 255)
    a, b = (0 if tile is None else tile.astype(np.float32) for tile in (old, new))
    return np.broadcast_to(a + (b - a) * weight + 0.5, (TILE, TILE, 4)).astype(np.uint8)


def _mask(layer: Layer, key: tuple, level: int):
    return 255 if layer.mask is None or not layer.mask_on else layer.mask.value(key, level)


def _adjusted(layer: AdjustLayer, under: np.ndarray, key: tuple, level: int) -> np.ndarray:
    value = _mask(layer, key, level)
    if isinstance(value, int) and not value:
        return under
    made = layer.changed(straight(under))
    if layer.mode == "normal" and layer.opacity >= 1 and isinstance(value, int) and value == 255:
        return premultiplied(made)
    made[..., 3] = 255
    out = under.copy()
    blend(out, _weighed(premultiplied(made), value), layer.mode, layer.opacity, True, _spot(key))
    return out


def _spot(key: tuple) -> tuple:
    return key[0] * TILE, key[1] * TILE


def own_tile(layer: Layer, key: tuple, level: int, channel: str) -> Optional[np.ndarray]:
    if isinstance(layer, GroupLayer):
        tile = compose_list(layer.children, key, level, channel)
    elif layer.channel == channel:
        tile = layer.tile(key, level)
    else:
        return None
    return None if tile is None else _weighed(tile, _mask(layer, key, level))


def with_clipped(tile: np.ndarray, layers: list, key: tuple, level: int, channel: str) -> np.ndarray:
    own = False
    for layer in layers:
        if not layer.visible or layer.opacity <= 0:
            continue
        if isinstance(layer, AdjustLayer):
            if layer.channel == channel:
                tile, own = _adjusted(layer, tile, key, level), False
            continue
        for above, mode, opacity in drawn(layer, (), key, level, channel):
            if not own:
                tile, own = tile.copy(), True
            blend(tile, above, mode or ("normal" if layer.mode == "pass" else layer.mode), layer.opacity * opacity, True, _spot(key),
                  1.0 if mode else layer.fill)
    return tile


def content(layer: Layer, clipped: list, key: tuple, level: int, channel: str) -> Optional[np.ndarray]:
    tile = own_tile(layer, key, level, channel)
    return with_clipped(tile, clipped, key, level, channel) if clipped and tile is not None else tile


def drawn(layer: Layer, clipped, key: tuple, level: int, channel: str):
    if styles.active(layer):
        return styles.drawn(layer, clipped, key, level, channel)
    tile = content(layer, clipped, key, level, channel)
    return () if tile is None else ((tile, None, 1.0),)


def compose_list(layers: list, key: tuple, level: int, channel: str, under: Optional[np.ndarray] = None):
    out, own = under, False
    i = 0
    while i < len(layers):
        layer = layers[i]
        i += 1
        clipped = []
        if not isinstance(layer, AdjustLayer):
            while i < len(layers) and layers[i].clip:
                clipped.append(layers[i])
                i += 1
        if not layer.visible or layer.opacity <= 0:
            continue
        if isinstance(layer, AdjustLayer):
            if out is not None and layer.channel == channel:
                out, own = _adjusted(layer, out, key, level), False
            continue
        styled = styles.active(layer)
        if isinstance(layer, GroupLayer) and layer.mode == "pass" and not clipped and not styled:
            made = compose_list(layer.children, key, level, channel, out)
            if made is out:
                continue
            value = _mask(layer, key, level)
            if layer.opacity * layer.fill < 1 or not isinstance(value, int) or value < 255:
                out, own = _between(out, made, layer.opacity * layer.fill, value), True
            else:
                out, own = made, False
            continue
        mode = "normal" if layer.mode == "pass" else layer.mode
        for tile, its_mode, opacity in drawn(layer, clipped, key, level, channel):
            fill = 1.0 if its_mode else layer.fill
            opacity *= layer.opacity
            if out is None:
                if opacity * fill >= 1 and mode != "dissolve":
                    out, own = tile, False
                    continue
                out, own = empty(), True
            elif not own:
                out, own = out.copy(), True
            blend(out, tile, its_mode or mode, opacity, spot=_spot(key), fill=fill)
    return out


def compose(root: GroupLayer, key: tuple, level: int, channel: str) -> Optional[np.ndarray]:
    return compose_list(root.children, key, level, channel)


def together(layers: list, width: int, height: int, channel: str) -> Surface:
    out = Surface(width, height)
    own = layers[0].surface.cells if layers and isinstance(layers[0], PixelLayer) else {}
    for key in keys_in(out.rect):
        tile = compose_list(layers, key, 0, channel)
        if tile is not None:
            shared = own.get(key)
            out.put(key, shared if shared is not None and shared.array() is tile else make_cell(tile))
    return out


__all__ = ["compose", "compose_list", "content", "own_tile", "together"]
