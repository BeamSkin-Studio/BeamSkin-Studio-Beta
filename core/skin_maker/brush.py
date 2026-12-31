from __future__ import annotations

import colorsys
import math
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QRect
from PySide6.QtGui import QColor

from core.skin_maker import brush_tips, depth, fast, patterns
from core.skin_maker.blend import blend, fast_mode, wide_mode
from core.skin_maker.fast import kinds, wide
from core.skin_maker.tiles import (DEST_IN, DEST_OUT, TILE, Cell, Surface, draw, empty, keys_in, mix, premultiplied, solid_cell, straight)

PAINT, ERASE, CLONE, SMUDGE = "paint", "erase", "clone", "smudge"
HEAL, BLUR, SHARPEN, DODGE, BURN, SPONGE, RECOLOR = "heal", "blur", "sharpen", "dodge", "burn", "sponge", "recolor"
MAX_SIZE = 5000
_LUMA = np.float32([0.3, 0.59, 0.11])


@dataclass
class Brush:
    size: float = 60.0
    hardness: float = 0.8
    opacity: float = 1.0
    flow: float = 1.0
    spacing: float = 0.12
    roundness: float = 1.0
    angle: float = 0.0
    pencil: bool = False
    pressure_size: bool = True
    pressure_opacity: bool = False
    tip: str = brush_tips.ROUND
    scatter: float = 0.0
    size_jitter: float = 0.0
    angle_jitter: float = 0.0
    follow: bool = False
    flow_jitter: float = 0.0
    hue_jitter: float = 0.0
    saturation_jitter: float = 0.0
    light_jitter: float = 0.0
    second_jitter: float = 0.0
    fade: float = 0.0
    repeat: str = "none"
    fades: tuple = ()
    fast: tuple = ()
    chance_color: bool = False
    light_press: bool = False
    colors: tuple = ()
    second: tuple = (255, 255, 255)


_TIPS: OrderedDict = OrderedDict()


def tip(brush: Brush, size: float, fx: float = 0.0, fy: float = 0.0, angle: Optional[float] = None, number: int = 0) -> np.ndarray:
    angle = brush.angle if angle is None else angle
    key = (brush.tip, round(size, 2), brush.hardness, brush.roundness, angle, brush.pencil, fx, fy, number)
    made = _TIPS.get(key)
    if made is not None:
        _TIPS.move_to_end(key)
        return made
    if brush.tip != brush_tips.ROUND and brush_tips.picture(brush.tip) is not None:
        made = brush_tips.placed(brush.tip, max(1.0, size), angle, brush.roundness, number)
        if brush.pencil:
            made = (made >= 0.5).astype(np.float32)
    else:
        made = _round(brush, size, fx, fy, angle)
    _TIPS[key] = made
    while len(_TIPS) > 48 or (len(_TIPS) > 2 and sum(t.nbytes for t in _TIPS.values()) > 256 << 20):
        _TIPS.popitem(last=False)
    return made


def _round(brush: Brush, size: float, fx: float, fy: float, angle: float) -> np.ndarray:
    radius = max(0.5, size / 2)
    half = math.ceil(radius) + 1
    axis = np.arange(-half, half + 1, dtype=np.float32)
    x, y = axis[None] - fx, axis[:, None] - fy
    if brush.roundness < 0.999:
        turn = math.radians(angle)
        x, y = (x * math.cos(turn) + y * math.sin(turn),
                (y * math.cos(turn) - x * math.sin(turn)) / max(0.02, brush.roundness))
    distance = np.sqrt(x * x + y * y)
    if brush.pencil:
        return (distance <= radius).astype(np.float32)
    edge = np.clip(radius + 0.5 - distance, 0, 1)
    hard = min(1.0, max(0.0, brush.hardness))
    if hard < 0.995 and radius > 1:
        fade = np.clip((distance / radius - hard) / (1 - hard), 0, 1)
        edge = edge * (1 - fade * fade * (3 - 2 * fade))
    return edge


class Stroke:

    def __init__(self, edit, brush: Brush, kind: str = PAINT, color: Optional[QColor] = None,
                 selection: Optional[Surface] = None, mode: str = "normal", keep_alpha: bool = False,
                 source: Optional[Surface] = None, offset: tuple = (0, 0),
                 mirror: Optional[Callable] = None, how: Optional[dict] = None, pattern: tuple = ()):
        self.edit, self.brush, self.kind, self.selection = edit, brush, kind, selection
        self.mode, self.keep_alpha, self.source, self.offset = mode, keep_alpha, source, offset
        self.how = how or {}
        self.mirror = mirror
        self._chance = np.random.default_rng()
        self._pictures = brush_tips.count(brush.tip) if brush.tip != brush_tips.ROUND else 1
        self._picture = 0
        self._way = 0.0
        self._gone = self._speed = 0.0
        self._when = time.perf_counter()
        self._own_color: Optional[tuple] = None
        self._retouched_tiles: dict = {}
        color = color or QColor(0, 0, 0)
        self.bits = edit.surface.bits
        self.color = (color.blue(), color.green(), color.red()) if self.bits == 8 else (
            color.blueF() * 255, color.greenF() * 255, color.redF() * 255)
        self.alpha = color.alphaF() if kind == PAINT else 1.0
        self._line = None
        if kind == PAINT and brush.colors and (brush.chance_color or "color" in brush.fades):
            from core.skin_maker import gradients
            self._line = gradients.table(gradients.resolved(brush.colors, color, QColor(*brush.second)))
        self._varied = kind == PAINT and (self._line is not None or bool(
            brush.hue_jitter or brush.saturation_jitter or brush.light_jitter or brush.second_jitter))
        self.pattern = (lambda key: patterns.drawn(pattern[0], color, pattern[1], key)) if pattern and kind == PAINT and (
            patterns.known(pattern[0])) and pattern[0] != patterns.SOLID else None
        if self.pattern is not None:
            self.alpha = 1.0
        self.rect = QRect(0, 0, edit.surface.width, edit.surface.height)
        self.tiles: dict = {}
        self.changed: set = set()
        self._waiting: dict = {}
        self._last = None
        self._rest = 0.0
        self._colored: OrderedDict = OrderedDict()
        self._smudged: dict = {}

    def move_to(self, x: float, y: float, pressure: float = 1.0) -> QRect:
        if self._last is None:
            self._dab(x, y, pressure)
            self._rest = self._gap(pressure)
        else:
            x0, y0, p0 = self._last
            way = math.hypot(x - x0, y - y0)
            if way > 0.5:
                self._way = math.degrees(math.atan2(y - y0, x - x0))
            if self.brush.fast:
                now = time.perf_counter()
                quick, self._when = way / max(0.001, now - self._when), now
                self._speed += (quick / (quick + 14 * self.brush.size + 400) - self._speed) * 0.4
            at, before = self._rest, self._gone
            while at <= way:
                t = at / way if way else 0
                p = p0 + (pressure - p0) * t
                self._gone = before + at
                self._dab(x0 + (x - x0) * t, y0 + (y - y0) * t, p)
                at += self._gap(p)
            self._rest, self._gone = at - way, before + way
        self._last = (x, y, pressure)
        return self._apply()

    def stay(self) -> QRect:
        if self._last is not None:
            self._dab(*self._last)
        return self._apply()

    def _size(self, pressure: float) -> float:
        brush = self.brush
        if self.kind == SMUDGE:
            return max(1.0, brush.size)
        size = brush.size * (pressure if brush.pressure_size else 1.15 - pressure if brush.light_press else 1)
        if "size" in brush.fades:
            size *= 1 - self._faded()
        if "size" in brush.fast:
            size *= 1 - 0.8 * self._speed
        return max(1.0, size)

    def _faded(self) -> float:
        brush = self.brush
        if not brush.fade:
            return 0.0
        far = self._gone / brush.fade
        if brush.repeat == "none":
            return min(1.0, far)
        return far % 1 if brush.repeat == "loop" else 1 - abs(far % 2 - 1)

    def _color_now(self) -> Optional[tuple]:
        brush, chance = self.brush, self._chance
        color, much = self.color, 1.0
        if self._line is not None:
            at = chance.random() if brush.chance_color else self._faded()
            b, g, r, a = (float(v) for v in self._line[round(at * 64) * (len(self._line) - 1) // 64])
            much = a / 255
            color = tuple(min(255, round(v / much)) for v in (b, g, r)) if much > 0.004 else color
        if brush.second_jitter:
            part = brush.second_jitter * chance.integers(0, 9) / 8
            color = tuple(round(v + (w - v) * part) for v, w in zip(color, brush.second[2::-1]))
        if brush.hue_jitter or brush.saturation_jitter or brush.light_jitter:
            h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in color[::-1]))
            dh, ds, dv = (chance.integers(-6, 7) / 6 for _ in range(3))
            h, s, v = (h + dh * brush.hue_jitter / 2) % 1, s + ds * brush.saturation_jitter, v + dv * brush.light_jitter
            color = tuple(round(c * 255) for c in colorsys.hsv_to_rgb(h, min(1, max(0, s)), min(1, max(0, v))))[::-1]
        return color, much

    def _gap(self, pressure: float) -> float:
        spacing = min(self.brush.spacing, 0.25) if self.kind == SMUDGE else self.brush.spacing
        return max(0.5, self._size(pressure) * spacing)

    def _dab(self, x: float, y: float, pressure: float) -> None:
        brush, size, angle = self.brush, self._size(pressure), self.brush.angle
        flow = brush.flow * (pressure if brush.pressure_opacity else 1)
        if brush.fades or brush.fast:
            if "size" in brush.fades and self._faded() > 0.995:
                return
            flow *= (1 - self._faded() if "flow" in brush.fades else 1) * (1 - 0.7 * self._speed if "flow" in brush.fast else 1)
        if brush.flow_jitter:
            flow *= 1 - brush.flow_jitter * self._chance.random()
        if self._varied:
            self._own_color, much = self._color_now()
            flow *= much
        if flow < 0.002:
            return
        if brush.scatter:
            dx, dy = self._chance.normal(0, 0.5, 2) * brush.scatter * size
            x, y = x + dx, y + dy
        if brush.size_jitter:
            size = max(1.0, size * (1 - brush.size_jitter * self._chance.integers(0, 9) / 9))
        if brush.follow or brush.angle_jitter:
            angle += (self._way if brush.follow else 0) + brush.angle_jitter * self._chance.uniform(-180, 180)
            angle = round(angle / 10) * 10 % 360
        if self._pictures > 1:
            self._picture = int(self._chance.integers(0, self._pictures))
        places = [(x, y, 1.0, 1, 0)]
        if self.mirror is not None:
            places += [(*(*place, 1)[:4], i + 1) for i, place in enumerate(self.mirror(x, y))]
        for px, py, scale, turned, number in places:
            if self.kind == SMUDGE:
                self._smudge(px, py, size * scale, flow, number)
            else:
                self._stamp(px, py, size * scale, flow, angle * turned)

    def _placed(self, x: float, y: float, size: float, angle: float) -> tuple:
        size = round(size * 4) / 4 if size < 64 else round(size)
        cx, cy = math.floor(x), math.floor(y)
        fx = fy = 0.0
        if size < 48 and not self.brush.pencil:
            fx, fy = round((x - cx - 0.5) * 4) / 4, round((y - cy - 0.5) * 4) / 4
        cover = tip(self.brush, size, fx, fy, angle, self._picture)
        half = cover.shape[0] // 2
        return cover, cx - half, cy - half, (size, fx, fy, angle, self._picture)

    def _stamp(self, x: float, y: float, size: float, flow: float, angle: float) -> None:
        cover, left, top, key = self._placed(x, y, size, angle)
        area = QRect(left, top, cover.shape[1], cover.shape[0]).intersected(self.rect)
        if area.isEmpty():
            return
        color = self._own_color or self.color
        key = (*key, color)
        dab = self._colored.get(key)
        if dab is None:
            if self.bits > 8:
                dab = (cover[..., None] * (np.float32([*color, 255]) * np.float32(257)) + np.float32(0.5)).astype(np.uint16)
            else:
                alpha = (cover * 255 + 0.5).astype(np.uint8)
                dab = np.empty((*alpha.shape, 4), np.uint8)
                whole = alpha.astype(np.uint16)
                for i, value in enumerate(color):
                    dab[..., i] = (whole * value + 127) // 255
                dab[..., 3] = alpha
            if self.kind == PAINT and self.brush.tip != brush_tips.ROUND and brush_tips.colored(self.brush.tip):
                own = brush_tips.placed(self.brush.tip, max(1.0, key[0]), angle, self.brush.roundness, self._picture, True)
                dab = np.ascontiguousarray(depth.with_bits(own, self.bits)) if own.shape == dab.shape else dab
            self._colored[key] = dab
            if len(self._colored) > 24:
                self._colored.popitem(last=False)
        for tile_key in keys_in(area):
            tile = self.tiles.get(tile_key)
            if tile is None:
                tile = self.tiles[tile_key] = empty(4, self.bits)
            x, y = left - tile_key[0] * TILE, top - tile_key[1] * TILE
            if fast.ON:
                self._waiting.setdefault(tile_key, (tile, []))[1].append((dab, x, y, flow))
            else:
                draw(tile, dab, opacity=flow, x=x, y=y)
            self.changed.add(tile_key)

    def _put_dabs(self) -> None:
        if self._waiting:
            (fast if self.bits == 8 else wide).dabs(self._waiting)
            self._waiting.clear()

    def _smudge(self, x: float, y: float, size: float, strength: float, number: int) -> None:
        cover, left, top, _key = self._placed(x, y, size, self.brush.angle)
        area = QRect(left, top, cover.shape[1], cover.shape[0])
        if not area.intersects(self.rect):
            return
        now = np.zeros((*cover.shape, 4), np.float32)
        keys = keys_in(area.intersected(self.rect))
        spots = []
        for key in keys:
            tile = self.tiles.get(key)
            if tile is None:
                old = self.edit.before(key)
                tile = self.tiles[key] = empty(4, self.bits) if old is None else old.copy()
            tx, ty = key[0] * TILE, key[1] * TILE
            x0, y0 = max(left, tx), max(top, ty)
            x1, y1 = min(left + cover.shape[1], tx + TILE), min(top + cover.shape[0], ty + TILE)
            spot = (np.s_[y0 - ty:y1 - ty, x0 - tx:x1 - tx], np.s_[y0 - top:y1 - top, x0 - left:x1 - left], tile, key)
            now[spot[1]] = tile[spot[0]]
            spots.append(spot)
        carried = self._smudged.get(number)
        if carried is None or carried.shape != now.shape:
            self._smudged[number] = now
            return
        amount = cover[..., None] * min(strength, 0.98)
        mixed = now + (carried - now) * amount
        self._smudged[number] = carried + (mixed - carried) * 0.35
        out = (mixed + 0.5).clip(0, 255 if self.bits == 8 else 65535).astype(depth.kind(self.bits))
        for inside, part, tile, key in spots:
            tile[inside] = out[part]
            self.changed.add(key)

    def _apply(self) -> QRect:
        self._put_dabs()
        if fast.ON and self.kind in (PAINT, ERASE) and self.pattern is None:
            how = (fast_mode if self.bits == 8 else wide_mode)(self.mode) if self.kind == PAINT else kinds.ERASE
            if how is not None:
                return self._apply_fast(how)
        dirty = QRect()
        for key in self.changed:
            made = self.tiles[key]
            old = self.edit.before(key)
            mask = None
            if self.selection is not None:
                mask = self.selection.tile(key)
                if mask is None:
                    continue
            area = QRect(key[0] * TILE, key[1] * TILE, TILE, TILE)
            if self.kind == SMUDGE:
                new = mix(old, made, mask) if mask is not None else made.copy()
                if self.keep_alpha:
                    kept = empty(4, self.bits) if old is None else old.copy()
                    blend(kept, new, "normal", 1.0, True)
                    new = kept
            elif self.kind in _CHANGES:
                if old is None and self.kind != BLUR:
                    continue
                cover = made[..., 3]
                if mask is not None:
                    cover = ((cover.astype(np.uint16) * depth.as_bytes(mask) + 127) // 255 if self.bits == 8
                             else cover * (depth.as_words(mask) * np.float32(1 / 65535)) + np.float32(0.5))
                if self.brush.opacity < 1:
                    cover = cover * np.float32(self.brush.opacity) + 0.5
                new = mix(old, self._retouched(key, old), cover.astype(depth.kind(self.bits)))
                if self.keep_alpha and old is not None and self.kind == BLUR:
                    kept = old.copy()
                    blend(kept, new, "normal", 1.0, True)
                    new = kept
            else:
                if self.kind in (CLONE, HEAL):
                    picture = self._healed(key) if self.kind == HEAL else self._taken(area.translated(-self.offset[0], -self.offset[1]))
                    draw(picture, made, DEST_IN)
                    made = picture
                    if mask is not None:
                        draw(made, mask, DEST_IN)
                elif self.pattern is not None:
                    cover, made = made, depth.with_bits(self.pattern(key), self.bits).copy()
                    draw(made, cover, DEST_IN)
                    if mask is not None:
                        draw(made, mask, DEST_IN)
                elif mask is not None:
                    made = made.copy()
                    draw(made, mask, DEST_IN)
                new = empty(4, self.bits) if old is None else old.copy()
                if self.kind == ERASE:
                    draw(new, made, DEST_OUT, self.brush.opacity)
                else:
                    blend(new, made, self.mode, self.brush.opacity * self.alpha,
                          self.keep_alpha or self.kind == HEAL and not self.how.get("onto"))
            self.edit.put(key, new)
            dirty = dirty.united(area)
        self.changed.clear()
        return dirty.intersected(self.rect)

    def _apply_fast(self, how: tuple) -> QRect:
        opacity = self.brush.opacity * (self.alpha if self.kind == PAINT else 1)
        p, keys, dirty = (fast if self.bits == 8 else wide).Programs(), [], QRect()
        for key in self.changed:
            mask = 255 if self.selection is None else self.selection.tile(key)
            if mask is None:
                continue
            old = self.edit.before(key)
            dirty = dirty.united(QRect(key[0] * TILE, key[1] * TILE, TILE, TILE))
            if old is None and self.kind == ERASE:
                continue
            p.begin(old)
            p.layer(self.tiles[key], mask if isinstance(mask, int) else depth.with_bits(mask, self.bits), how, opacity, self.keep_alpha and self.kind == PAINT)
            keys.append(key)
        for key, new in zip(keys, p.run()):
            cell = solid_cell(new, 4, self.bits) if isinstance(new, int) and new else Cell(new) if isinstance(new, np.ndarray) else None
            if cell is not None and ((key[0] + 1) * TILE > self.rect.width() or (key[1] + 1) * TILE > self.rect.height()):
                cell = cell.array().copy()
            self.edit.put(key, cell)
        self.changed.clear()
        return dirty.intersected(self.rect)

    def _taken(self, area: QRect) -> np.ndarray:
        return depth.with_bits(self.source.read(area), self.bits)

    def _retouched(self, key: tuple, old: Optional[np.ndarray]) -> np.ndarray:
        made = self._retouched_tiles.get(key)
        if made is None:
            made = self._retouched_tiles[key] = _CHANGES[self.kind](self, key, empty(4, self.bits) if old is None else old)
        return made

    def _near(self, key: tuple, more: int) -> np.ndarray:
        area = QRect(key[0] * TILE - more, key[1] * TILE - more, TILE + 2 * more, TILE + 2 * more)
        inside = area.intersected(self.rect)
        out = np.zeros((inside.height(), inside.width(), 4), depth.kind(self.bits))
        for spot in keys_in(inside):
            tile = self.edit.before(spot)
            if tile is not None:
                part = QRect(spot[0] * TILE, spot[1] * TILE, TILE, TILE).intersected(inside)
                to, fro = part.translated(-inside.topLeft()), part.translated(-spot[0] * TILE, -spot[1] * TILE)
                out[to.top():to.bottom() + 1, to.left():to.right() + 1] = tile[fro.top():fro.bottom() + 1, fro.left():fro.right() + 1]
        return np.pad(out, ((inside.top() - area.top(), area.bottom() - inside.bottom()),
                            (inside.left() - area.left(), area.right() - inside.right()), (0, 0)), "edge")

    def _blurred(self, texels: np.ndarray, radius: float, more: int) -> np.ndarray:
        from PIL import Image, ImageFilter
        if self.bits > 8:
            return depth.as_words(depth.blurred(depth.fine(texels), radius)[more:more + TILE, more:more + TILE])
        soft = np.asarray(Image.fromarray(np.ascontiguousarray(texels), "RGBA").filter(ImageFilter.GaussianBlur(radius)))
        return soft[more:more + TILE, more:more + TILE]

    def _blur(self, key, _old):
        radius = self.how.get("radius", 4.0)
        more = int(radius * 3) + 2
        return self._blurred(self._near(key, more), radius, more).copy()

    def _sharpen(self, key, old):
        radius = self.how.get("radius", 2.0)
        more = int(radius * 3) + 2
        soft = straight(self._blurred(self._near(key, more), radius, more)).astype(np.float32)
        out = straight(old)
        color = out[..., :3].astype(np.float32)
        out[..., :3] = (color + (color - soft[..., :3]) * 1.5 + depth.half(out)).clip(0, 255)
        return premultiplied(out)

    def _light(self, _key, old):
        out, darker = straight(old), self.kind == BURN
        v, where = out[..., :3].astype(np.float32) / 255, self.how.get("range", "midtones")
        if where == "highlights":
            v = v * (2 / 3 if darker else 4 / 3)
        elif where == "shadows":
            v = np.maximum(0, v - 1 / 3) * 1.5 if darker else 1 / 3 + v * (2 / 3)
        else:
            v = v ** (1.6 if darker else 0.625)
        out[..., :3] = (v * 255 + depth.half(out)).clip(0, 255)
        return premultiplied(out)

    def _sponge(self, _key, old):
        out = straight(old)
        color = out[..., :3].astype(np.float32)
        grey = (color @ _LUMA)[..., None]
        out[..., :3] = (grey + (color - grey) * (2.0 if self.how.get("more") else 0.0) + depth.half(out)).clip(0, 255)
        return premultiplied(out)

    def _recolor(self, _key, old):
        out = straight(old)
        color, fro, to = out[..., :3].astype(np.float32), np.float32(self.how["from"]), np.float32(self.how["to"])
        reach = max(1.0, self.how.get("tolerance", 50) / 100 * 255)
        far = np.sqrt(((color - fro) ** 2).mean(-1))
        near = np.clip((reach - far) / max(1.0, reach * 0.25) + 1, 0, 1)[..., None]
        if self.how.get("shade", True):
            made = to + color - fro
        else:
            from core.skin_maker.blend import _with_luma
            made = _with_luma(np.broadcast_to(to / 255, color.shape), color @ _LUMA / 255) * 255
        out[..., :3] = (color + (made - color) * near + depth.half(out)).clip(0, 255)
        return premultiplied(out)

    def _healed(self, key: tuple) -> np.ndarray:
        picture = self._taken(QRect(key[0] * TILE - self.offset[0], key[1] * TILE - self.offset[1], TILE, TILE))
        if self._shift is None:
            return picture
        field, (left, top), size = self._shift
        spots = []
        for start, first, count in ((key[1] * TILE, top, field.shape[0]), (key[0] * TILE, left, field.shape[1])):
            at = ((np.arange(TILE, dtype=np.float32) + start + 0.5) / size - 0.5 - first).clip(0, count - 1)
            low = np.minimum(at.astype(np.intp), max(0, count - 2))
            spots.append((low, np.minimum(low + 1, count - 1), at - low))
        (y0, y1, fy), (x0, x1, fx) = spots
        fx, fy = fx[None, :, None], fy[:, None, None]
        over = field[y0][:, x0] * (1 - fx) + field[y0][:, x1] * fx
        under = field[y1][:, x0] * (1 - fx) + field[y1][:, x1] * fx
        out = straight(picture)
        out[..., :3] = (out[..., :3] + over * (1 - fy) + under * fy + depth.half(out)).clip(0, 255)
        return premultiplied(out)

    def end(self) -> QRect:
        if self.kind != HEAL or not self.tiles:
            return QRect()
        keys = list(self.tiles)
        around = {(x + dx, y + dy) for x, y in keys for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
        around = [key for key in around if self.rect.intersects(QRect(key[0] * TILE, key[1] * TILE, TILE, TILE))]
        left, top = min(x for x, _y in around), min(y for _x, y in around)
        across, down = max(x for x, _y in around) - left + 1, max(y for _x, y in around) - top + 1
        size = 1
        while max(across, down) * TILE // size > 768 and size < 64:
            size *= 2
        n = TILE // size
        field = np.zeros((down * n, across * n, 3), np.float32)
        known, inside = np.zeros(field.shape[:2], bool), np.zeros(field.shape[:2], bool)
        for key in around:
            area = QRect(key[0] * TILE, key[1] * TILE, TILE, TILE)
            here = self.source.read(area) if self.how.get("onto") else self.edit.before(key)
            cover = self.tiles.get(key)
            free = np.ones((TILE, TILE), bool) if cover is None else cover[..., 3] == 0
            if self.selection is not None and cover is not None:
                mask = self.selection.tile(key)
                free = free | (mask == 0) if mask is not None else np.ones((TILE, TILE), bool)
            spot = np.s_[(key[1] - top) * n:(key[1] - top + 1) * n, (key[0] - left) * n:(key[0] - left + 1) * n]
            blocks = free.reshape(n, size, n, size)
            inside[spot] = ~blocks.all((1, 3))
            if here is None:
                continue
            here, there = straight(here), straight(self.source.read(area.translated(-self.offset[0], -self.offset[1])))
            use = (free & (here[..., 3] > 0) & (there[..., 3] > 0)).astype(np.float32)
            count = use.reshape(n, size, n, size).sum((1, 3))
            far = (here[..., :3].astype(np.float32) - there[..., :3]) * use[..., None]
            field[spot] = far.reshape(n, size, n, size, 3).sum((1, 3)) / np.maximum(count, 1)[..., None]
            known[spot] = (count > 0) & ~inside[spot]
        self._shift = _filled(field, known, inside), (left * n, top * n), size
        self.changed.update(keys)
        return self._apply()

    _shift = None


def _grown(mask: np.ndarray, by: int) -> np.ndarray:
    for _ in range(by):
        more = mask.copy()
        more[1:] |= mask[:-1]
        more[:-1] |= mask[1:]
        more[:, 1:] |= mask[:, :-1]
        more[:, :-1] |= mask[:, 1:]
        mask = more
    return mask


def _filled(field: np.ndarray, known: np.ndarray, inside: np.ndarray) -> np.ndarray:
    known = known & _grown(inside, 4)
    if not known.any():
        return np.zeros_like(field)
    field = np.where(known[..., None], field, 0)
    height, width = known.shape
    if min(height, width) > 3 and not (known | ~inside).all():
        high, wide = (height + 1) // 2, (width + 1) // 2
        padded = np.zeros((high * 2, wide * 2, 4), np.float32)
        padded[:height, :width, :3], padded[:height, :width, 3] = field, known
        small = padded.reshape(high, 2, wide, 2, 4).sum((1, 3))
        within = np.zeros((high * 2, wide * 2), bool)
        within[:height, :width] = inside
        coarse = _filled(small[..., :3] / np.maximum(small[..., 3:], 1), small[..., 3] > 0, within.reshape(high, 2, wide, 2).any((1, 3)))
        field = np.where(known[..., None], field, np.repeat(np.repeat(coarse, 2, 0), 2, 1)[:height, :width])
    free = (inside & ~known)[..., None]
    around = np.pad(known | inside, 1).astype(np.float32)
    count = np.maximum(around[:-2, 1:-1] + around[2:, 1:-1] + around[1:-1, :-2] + around[1:-1, 2:], 1)[..., None]
    for _ in range(24):
        a = np.pad(field * around[1:-1, 1:-1, None], ((1, 1), (1, 1), (0, 0)))
        field = np.where(free, (a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:]) / count, field)
    return field


_CHANGES = {BLUR: Stroke._blur, SHARPEN: Stroke._sharpen, DODGE: Stroke._light, BURN: Stroke._light, SPONGE: Stroke._sponge,
            RECOLOR: Stroke._recolor}
