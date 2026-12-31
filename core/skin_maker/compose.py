from __future__ import annotations

from typing import Optional

import numpy as np

from core.skin_maker import depth, fast, styles
from core.skin_maker.blend import blend, fast_mode, wide_mode
from core.skin_maker.fast import wide
from core.skin_maker.fast.kinds import DEPTH, UNKNOWN
from core.skin_maker.layers import AdjustLayer, GroupLayer, Layer, PixelLayer, bits_of_all
from core.skin_maker.tiles import TILE, Surface, cut, empty, keys_in, make_cell, premultiplied, solid_cell, straight
from core.skin_maker.work import run_all

_AT_ONCE = 256


def _weighed(tile: Optional[np.ndarray], value) -> Optional[np.ndarray]:
    if tile is None or isinstance(value, int) and value == 255:
        return tile
    if isinstance(value, (int, float)):
        if not value:
            return None
        value = np.full((TILE, TILE), value, np.uint8 if isinstance(value, int) else np.float32)
    return cut(tile, depth.like(value, tile))


def _between(old: Optional[np.ndarray], new: Optional[np.ndarray], amount: float, value) -> Optional[np.ndarray]:
    if old is None and new is None:
        return None
    weight = np.asarray(value, np.float32)[..., None] * np.float32(amount / 255)
    if old is not None and new is not None:
        old = depth.like(old, new)
    a, b = (0 if tile is None else tile.astype(np.float32) for tile in (old, new))
    return np.broadcast_to(a + (b - a) * weight + 0.5, (TILE, TILE, 4)).astype((old if new is None else new).dtype)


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
                out, own = empty(4, depth.bits_of(tile)), True
            elif not own:
                out, own = out.copy(), True
            blend(out, tile, its_mode or mode, opacity, spot=_spot(key), fill=fill)
    return out


class _ByHand(Exception):
    pass


def _light(layer: Layer, key: tuple, level: int):
    return 255 if layer.mask is None or not layer.mask_on else layer.mask.shown(key, level)


def _how(p: fast.Programs, mode: str, fill: float) -> tuple:
    found = (wide_mode if isinstance(p, wide.Programs) else fast_mode)("normal" if mode == "pass" else mode, fill if fill < 1 else 1.0)
    if found is None:
        raise _ByHand
    return found


def _plan_own(p: fast.Programs, layer: Layer, key: tuple, level: int, channel: str, how: tuple = (0, None), opacity: float = 1.0,
              keep: bool = False) -> None:
    if isinstance(layer, GroupLayer):
        p.push()
        _plan(p, layer.children, key, level, channel)
        light = _light(layer, key, level)
        if not isinstance(light, int) or light < 255:
            p.weigh(light)
        p.pop(how, opacity, keep)
    elif layer.channel == channel:
        texels = layer.tile(key, level)
        if texels is not None:
            p.layer(texels, _light(layer, key, level), how, opacity, keep)


def _plan_adjusted(p: fast.Programs, layer: AdjustLayer, key: tuple, level: int) -> None:
    table = layer.table(16 if isinstance(p, wide.Programs) else 8)
    if table is None:
        raise _ByHand
    p.looked_up(table, _light(layer, key, level), _how(p, layer.mode, 1.0), layer.opacity, layer.learn)


def _plan(p: fast.Programs, layers: list, key: tuple, level: int, channel: str) -> None:
    if p.depth >= DEPTH:
        raise _ByHand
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
            if layer.channel == channel:
                _plan_adjusted(p, layer, key, level)
            continue
        opacity = layer.opacity * layer.fill
        if styles.active(layer):
            for texels, mode, much in styles.drawn(layer, clipped, key, level, channel):
                fill = 1.0 if mode else layer.fill
                p.layer(texels, 255, _how(p, mode or layer.mode, fill), much * layer.opacity * fill)
        elif isinstance(layer, GroupLayer) and layer.mode == "pass" and not clipped:
            light = _light(layer, key, level)
            whole = opacity >= 1 and isinstance(light, int) and light == 255
            if not whole:
                p.mark()
            _plan(p, layer.children, key, level, channel)
            if not whole:
                p.between(light, opacity)
        elif not clipped:
            _plan_own(p, layer, key, level, channel, _how(p, layer.mode, layer.fill), opacity)
        else:
            p.push()
            _plan_own(p, layer, key, level, channel)
            for above in clipped:
                if not above.visible or above.opacity <= 0:
                    continue
                if isinstance(above, AdjustLayer):
                    if above.channel == channel:
                        _plan_adjusted(p, above, key, level)
                elif styles.active(above):
                    for texels, mode, much in styles.drawn(above, (), key, level, channel):
                        fill = 1.0 if mode else above.fill
                        p.layer(texels, 255, _how(p, mode or above.mode, fill), above.opacity * much * fill, True)
                else:
                    _plan_own(p, above, key, level, channel, _how(p, above.mode, above.fill), above.opacity * above.fill, True)
            p.pop(_how(p, layer.mode, layer.fill), opacity)


def compose_layers(layers: list, keys: list, level: int, channel: str) -> list:
    if not fast.ON:
        return [compose_list(layers, key, level, channel) for key in keys]
    bits = bits_of_all(layers)
    pictures = _pictures(layers, channel) if level or len(keys) > 7 else ()
    out = []
    for start in range(0, len(keys), _AT_ONCE):
        some = keys[start:start + _AT_ONCE]
        for picture in pictures:
            if picture.live is None:
                picture.surface.prepare(some, level)
            elif hasattr(picture.live, "prepare"):
                picture.live.prepare(some, level)
        p, made, waiting, by_hand = (fast if bits == 8 else wide).Programs(), [None] * len(some), [], []
        for i, key in enumerate(some):
            p.begin()
            try:
                _plan(p, layers, key, level, channel)
                only = p.only()
            except _ByHand:
                p.forget()
                if bits == 8:
                    made[i] = compose_list(layers, key, level, channel)
                else:
                    by_hand.append(i)
                continue
            if only is False:
                waiting.append(i)
            else:
                p.forget()
                made[i] = only
        for i, texels in zip(waiting, p.run()):
            if texels is UNKNOWN:
                texels = compose_list(layers, some[i], level, channel)
            elif isinstance(texels, int):
                texels = solid_cell(texels, 4, bits).array() if texels else None
            made[i] = texels
        for i, texels in zip(by_hand, [compose_list(layers, some[i], level, channel) for i in by_hand] if len(by_hand) < 3 else
                             run_all(lambda i: compose_list(layers, some[i], level, channel), by_hand)):
            made[i] = texels
        out += made
    return out


def _pictures(layers: list, channel: str) -> list:
    out = []
    for layer in layers:
        if not layer.visible or layer.opacity <= 0:
            continue
        if isinstance(layer, GroupLayer):
            out += _pictures(layer.children, channel)
        elif isinstance(layer, PixelLayer) and layer.channel == channel:
            out.append(layer)
        if layer.mask is not None and layer.mask_on:
            out.append(layer.mask)
    return out


def compose_many(root: GroupLayer, keys: list, level: int, channel: str) -> list:
    return compose_layers(root.children, keys, level, channel)


def compose(root: GroupLayer, key: tuple, level: int, channel: str) -> Optional[np.ndarray]:
    return compose_layers(root.children, [key], level, channel)[0]


def together(layers: list, width: int, height: int, channel: str) -> Surface:
    out = Surface(width, height, 4, bits_of_all(layers))
    own = layers[0].surface.cells if layers and isinstance(layers[0], PixelLayer) else {}
    keys = keys_in(out.rect)
    for start in range(0, len(keys), _AT_ONCE):
        some = keys[start:start + _AT_ONCE]
        for key, tile in zip(some, compose_layers(layers, some, 0, channel)):
            if tile is not None:
                shared = own.get(key)
                out.put(key, shared if shared is not None and shared.array() is tile else make_cell(tile))
    return out


__all__ = ["compose", "compose_layers", "compose_list", "compose_many", "content", "own_tile", "together"]
