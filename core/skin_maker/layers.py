from __future__ import annotations

import itertools
import threading
from collections import OrderedDict
from typing import Optional

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QTransform

from core.skin_maker import depth, fast, inside
from core.skin_maker.filters import FILTERS, table_of, through
from core.skin_maker.shapes import is_line, shape_path, special_line, stroked
from core.skin_maker.tiles import TILE, Surface, make_cell, painting, tile_rect
from core.skin_maker.work import WORKERS, run_all

COLOR, PALETTE = "color", "palette"
_KNOWN = np.uint32(0xFF000000)
_IDS = itertools.count(1)


class Layer:
    kind = "layer"
    bits = 8
    PROPS = ("name", "visible", "opacity", "mode", "lock_pixels", "lock_position", "lock_alpha", "channel", "clip", "fill",
             "mask_on", "styles")

    def __init__(self, name: str):
        self.id = next(_IDS)
        self.name = name
        self.visible, self.opacity, self.mode = True, 1.0, "normal"
        self.lock_pixels = self.lock_position = self.lock_alpha = False
        self.channel = COLOR
        self.parent: Optional[GroupLayer] = None
        self.clip = False
        self.mask: Optional[MaskLayer] = None
        self.mask_on = True
        self.styles: dict = {}
        self.fill = 1.0
        self.drawn: OrderedDict = OrderedDict()

    def props(self) -> dict:
        return {name: getattr(self, name) for name in self.PROPS}

    def tile(self, key: tuple, level: int) -> Optional[np.ndarray]:
        return None

    def bounds(self) -> QRect:
        return QRect()

    def duplicate(self) -> "Layer":
        raise NotImplementedError

    def _take_props(self, other: "Layer") -> "Layer":
        for name, value in other.props().items():
            setattr(self, name, value)
        self.mask = None if other.mask is None else other.mask.duplicate(self)
        return self


class PixelLayer(Layer):
    kind = "pixels"

    def __init__(self, name: str, surface: Surface):
        super().__init__(name)
        self.surface = surface
        self.live = None

    @property
    def bits(self) -> int:
        return self.surface.bits

    def tile(self, key, level):
        if self.live is not None and self.live.region.intersects(tile_rect(key, level)):
            return self.live.render(self.surface, key, level)
        return self.surface.tile(key, level)

    def bounds(self):
        return self.surface.bounds()

    def duplicate(self):
        return PixelLayer(self.name, self.surface.copy())._take_props(self)


class MaskLayer(PixelLayer):
    kind = "mask"

    def __init__(self, surface: Surface, outside: int = 255, owner: Optional[Layer] = None):
        self.owner = owner
        super().__init__("", surface)
        self.outside = outside

    @property
    def channel(self) -> str:
        return COLOR if self.owner is None else self.owner.channel

    @channel.setter
    def channel(self, _value) -> None:
        pass

    @property
    def parent(self):
        return None if self.owner is None else self.owner.parent

    @parent.setter
    def parent(self, _value) -> None:
        pass

    def shown(self, key: tuple, level: int):
        if self.live is None:
            cell = self.surface.cell(key, level)
            if cell is None:
                return self.outside
            return self.value(key, level) if cell.solid is not None else (cell.array(), self.outside)
        texels = self.tile(key, level)
        return self.outside if texels is None else (texels, self.outside)

    def value(self, key: tuple, level: int):
        if self.live is None:
            cell = self.surface.cell(key, level)
            if cell is None:
                return self.outside
            texels = cell.array() if cell.solid is None else cell.array()[:1, :1]
        else:
            texels = self.tile(key, level)
            if texels is None:
                return self.outside
        if texels.dtype != np.uint8:
            found = depth.fine(texels)
            light = found[..., 0] * np.float32(29 / 256) + found[..., 1] * np.float32(150 / 256) + found[..., 2] * np.float32(77 / 256)
            if self.outside:
                light = light + (255 - found[..., 3]) * np.float32(self.outside / 255)
            if light.size == 1:
                light = min(255.0, float(light[0, 0]))
                return round(light) if abs(light - round(light)) < 0.002 else light
            return np.minimum(light, 255)
        flat = np.ascontiguousarray(texels).view(np.uint32)[..., 0]
        light = ((flat & 255) * 29 + ((flat >> 8) & 255) * 150 + ((flat >> 16) & 255) * 77 + 128) >> 8
        if self.outside:
            light = np.minimum(light + (255 - (flat >> 24)) * self.outside // 255, 255)
        return int(light[0, 0]) if light.size == 1 else light.astype(np.uint8)

    def solidify(self) -> None:
        from core.skin_maker.tiles import OVER, draw, keys_in, solid_cell
        ground = solid_cell(depth.color(0xFF000000 | self.outside * 0x010101, self.bits), 4, self.bits)
        for key in keys_in(self.surface.rect):
            cell = self.surface.cells.get(key)
            if cell is None:
                self.surface.put(key, ground)
            elif cell.solid is None or cell.solid >> (24 if self.bits == 8 else 48) != (255 if self.bits == 8 else 65535):
                under = ground.array().copy()
                draw(under, cell.array(), OVER)
                self.surface.put(key, under)

    def selection(self) -> Surface:
        from core.skin_maker.tiles import keys_in, solid_cell
        out, times = Surface(self.surface.width, self.surface.height, 1, self.bits), 1 if self.bits == 8 else 257
        for key in keys_in(out.rect):
            value = self.value(key, 0)
            out.put(key, (solid_cell(round(value * times), 1, self.bits) if value else None) if isinstance(value, (int, float)) else value)
        out._trim()
        return out

    def duplicate(self, owner: Optional[Layer] = None):
        return MaskLayer(self.surface.copy(), self.outside, owner)


class AdjustLayer(Layer):
    kind = "adjust"

    def __init__(self, name: str, filter_id: str, values: dict, width: int, height: int):
        super().__init__(name)
        self.width, self.height = width, height
        self._lock = threading.Lock()
        self.change(filter_id, values)

    @staticmethod
    def possible(filter_) -> bool:
        return (filter_.group == "adjust" and not filter_.placed and filter_.reach(filter_.defaults()) == 0
                and filter_.owner is None and filter_.id != "color_to_alpha")

    def change(self, filter_id: str, values: dict) -> None:
        self.filter_id, self.values, self._table, self._fine_table = filter_id, dict(values), None, None

    def _numbers(self, filter_) -> dict:
        values = {**filter_.defaults(), **self.values}
        for p in filter_.params:
            if p.kind == "color" and isinstance(values[p.key], str):
                text = values[p.key] if values[p.key].startswith("#") else {"first": "#000000"}.get(values[p.key], "#ffffff")
                values[p.key] = tuple(int(text[i:i + 2], 16) for i in (1, 3, 5))
        return values

    def table(self, bits: int = 8) -> Optional[np.ndarray]:
        filter_ = FILTERS.get(self.filter_id)
        if filter_ is None or bits > 8 and not filter_.table:
            return None
        if bits > 8:
            if self._fine_table is None:
                self._fine_table = table_of(filter_, self._numbers(filter_), bits)
            return self._fine_table
        if self._table is None:
            self._table = np.ascontiguousarray(filter_.apply(self._numbers(filter_))[:3], np.uint8) if filter_.table else np.zeros(1 << 24, np.uint32)
        return self._table

    def learn(self, colors: np.ndarray) -> None:
        filter_, table = FILTERS[self.filter_id], self.table()
        values = self._numbers(filter_)
        plain = values.get("colorize") or not any(value for key, value in values.items() if "_" in key)
        if fast.ON and self.filter_id == "hue_saturation" and plain and abs(values["hue"]) <= 360:
            much = values["tint"] if values["colorize"] else values["saturation"]
            fast.hues(np.ascontiguousarray(colors), table, values["hue"], much, values["lightness"], values["colorize"])
            return

        def one(part):
            row = (part | _KNOWN).view(np.uint8).reshape(1, -1, 4)
            table[part] = np.ascontiguousarray(filter_.apply(row, values)).view(np.uint32).ravel() | _KNOWN
        if len(colors) < 20000:
            one(colors)
        else:
            run_all(one, np.array_split(colors, min(WORKERS * 4, len(colors) // 8000)))

    def changed(self, texels: np.ndarray) -> np.ndarray:
        filter_ = FILTERS.get(self.filter_id)
        if filter_ is None:
            return texels
        if texels.dtype != np.uint8:
            if filter_.table:
                return depth.fine(through(self.table(16), texels))
            with depth.working(16):
                out = np.array(filter_.apply(texels, self._numbers(filter_)), np.float32)
            out[..., 3] = texels[..., 3]
            return out
        table = self.table()
        if filter_.table:
            out = texels.copy()
            for i in range(3):
                out[..., i] = table[i][texels[..., i]]
            return out
        flat = np.ascontiguousarray(texels).view(np.uint32)[..., 0]
        colors = (flat & 0xFFFFFF).ravel()
        with self._lock:
            found = table[colors]
            new = colors[found < _KNOWN]
            if len(new):
                number = np.arange(len(new), dtype=np.uint32)
                table[new] = number
                new = new[table[new] == number]
        if len(new):
            row = (new | _KNOWN).view(np.uint8).reshape(1, -1, 4)
            made = np.ascontiguousarray(filter_.apply(row, self._numbers(filter_))).view(np.uint32).ravel() | _KNOWN
            with self._lock:
                table[new] = made
                found = table[colors]
        return (found.reshape(flat.shape) & 0xFFFFFF | flat & _KNOWN).view(np.uint8).reshape(texels.shape)

    def bounds(self):
        return QRect(0, 0, self.width, self.height)

    def duplicate(self):
        return AdjustLayer(self.name, self.filter_id, self.values, self.width, self.height)._take_props(self)


TEXT_DEFAULTS = {
    "text": "", "family": "Arial", "size": 200.0, "bold": False, "italic": False, "underline": False, "strikeout": False,
    "spacing": 0.0, "kerning": True, "line_height": 1.0, "align": "left",
    "fill": (255, 255, 255, 255), "line": None, "line_width": 0.0,
}
SHAPE_DEFAULTS = {
    "shape": "rect", "width": 100.0, "height": 100.0, "radius": 0.0, "sides": 5, "inner": 0.5,
    "fill": (255, 255, 255, 255), "line": None, "line_width": 0.0, "points": (),
    "closed": False, "dash": "solid", "start": "flat", "end": "flat",
}


def text_path(p: dict) -> QPainterPath:
    font = QFont(p["family"])
    font.setPixelSize(256)
    font.setBold(bool(p["bold"]))
    font.setItalic(bool(p["italic"]))
    font.setUnderline(bool(p.get("underline")))
    font.setStrikeOut(bool(p.get("strikeout")))
    font.setKerning(bool(p["kerning"]))
    font.setStyleStrategy(QFont.StyleStrategy.ForceOutline)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    scale = max(0.01, p["size"]) / 256
    if p["spacing"]:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, p["spacing"] / scale)
    metrics = QFontMetricsF(font)
    path = QPainterPath()
    for i, line in enumerate(str(p["text"]).split("\n")):
        width = metrics.horizontalAdvance(line)
        x = {"center": -width / 2, "right": -width}.get(p["align"], 0.0)
        path.addText(QPointF(x, i * metrics.lineSpacing() * p["line_height"]), font, line)
    return QTransform.fromScale(scale, scale).map(path)


def _color(value) -> Optional[QColor]:
    return None if not value or not value[3] else QColor(*(int(v) for v in value))


def paint_path(painter: QPainter, path: QPainterPath, p: dict, line_first: bool) -> None:
    fill, line = _color(p["fill"]), _color(p["line"])
    if is_line(p):
        line, fill = line or fill, (line or fill) if p["shape"] == "arrow" else None
    pen = None
    if line is not None and p["line_width"] > 0 and special_line(p):
        if fill is not None:
            painter.fillPath(path, fill)
        painter.fillPath(stroked(path, p), line)
        return
    if line is not None and p["line_width"] > 0:
        pen = QPen(line, p["line_width"], Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.MiterJoin
                   if not line_first else Qt.PenJoinStyle.RoundJoin)
    if pen is not None and line_first:
        painter.strokePath(path, pen)
    if fill is not None:
        painter.fillPath(path, fill)
    if pen is not None and not line_first:
        painter.strokePath(path, pen)


class VectorLayer(Layer):
    kind = "vector"

    def __init__(self, name: str, content: str, settings: dict, matrix: QTransform, width: int, height: int):
        super().__init__(name)
        self.content, self.width, self.height, self.bits = content, width, height, 8
        self.settings, self.matrix = dict(settings), QTransform(matrix)
        self.live_matrix: Optional[QTransform] = None
        self._forget()

    def _forget(self) -> None:
        self._path = self._svg = None
        self._made: OrderedDict = OrderedDict()

    def change(self, settings: Optional[dict] = None, matrix: Optional[QTransform] = None,
               live_matrix: Optional[QTransform] = None) -> None:
        if settings is not None:
            self.settings = dict(settings)
            self._forget()
        if matrix is not None:
            self.matrix = QTransform(matrix)
        self.live_matrix = live_matrix
        self._made.clear()

    def shown_matrix(self) -> QTransform:
        return self.matrix if self.live_matrix is None else self.matrix * self.live_matrix

    def path(self) -> QPainterPath:
        if self._path is None:
            self._path = text_path(self.settings) if self.content == "text" else shape_path(self.settings)
        return self._path

    def _picture(self):
        if self._svg is None:
            from core.skin_maker.svg import Picture
            self._svg = Picture(self.settings["data"])
        return self._svg

    def own_rect(self) -> QRectF:
        if self.content in ("svg", "smart"):
            return QRectF(0, 0, self.settings["width"], self.settings["height"])
        around = self.settings["line_width"] / 2 if self.settings["line"] else 0
        if self.content == "shape" and special_line(self.settings):
            around *= 4.2
        return self.path().boundingRect().adjusted(-around, -around, around, around)

    def reach(self) -> QRect:
        if self.content == "smart":
            return inside.box(self.settings, self.shown_matrix()).toAlignedRect().adjusted(-2, -2, 2, 2)
        return self.shown_matrix().mapRect(self.own_rect()).toAlignedRect().adjusted(-2, -2, 2, 2)

    def bounds(self):
        return self.reach().intersected(QRect(0, 0, self.width, self.height))

    def paint(self, painter: QPainter) -> None:
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        if self.content == "smart":
            inside.paint(painter, self.settings, self.shown_matrix())
            return
        painter.setTransform(self.shown_matrix(), True)
        if self.content == "svg":
            self._picture().paint(painter, self.own_rect())
        else:
            paint_path(painter, self.path(), self.settings, self.content == "text")

    _SIDE = 4

    def tile(self, key, level):
        if self.content == "smart":
            drawn = inside.still(self.settings, self.shown_matrix(), self.width, self.height, self.bits)
            if drawn is not None:
                return drawn.tile(key, level)
        found = (level, key)
        if found in self._made:
            self._made.move_to_end(found)
            cell = self._made[found]
            return None if cell is None else cell.array()
        if not tile_rect(key, level).intersects(self.bounds()):
            return None
        side = self._SIDE * TILE
        bx, by = key[0] // self._SIDE, key[1] // self._SIDE
        block = np.zeros((side, side, 4), depth.kind(self.bits))
        with painting(block) as painter:
            painter.translate(-bx * side, -by * side)
            painter.scale(1 / (1 << level), 1 / (1 << level))
            painter.setClipRect(QRect(0, 0, self.width, self.height))
            self.paint(painter)
        for y in range(self._SIDE):
            for x in range(self._SIDE):
                part = block[y * TILE:(y + 1) * TILE, x * TILE:(x + 1) * TILE]
                self._made[(level, (bx * self._SIDE + x, by * self._SIDE + y))] = make_cell(
                    np.ascontiguousarray(part).copy() if part.any() else None)
        while len(self._made) > 1024:
            self._made.popitem(last=False)
        cell = self._made.get(found)
        return None if cell is None else cell.array()

    def to_surface(self) -> Surface:
        from core.skin_maker.tiles import keys_in
        out = Surface(self.width, self.height, 4, self.bits)
        for key in keys_in(self.bounds()):
            tile = self.tile(key, 0)
            if tile is not None:
                out.put(key, tile)
        return out

    def duplicate(self):
        out = VectorLayer(self.name, self.content, self.settings, self.matrix, self.width, self.height)._take_props(self)
        out.bits = self.bits
        return out


def bits_of_all(layers: list) -> int:
    return max((max(layer.bits, layer.mask.bits if layer.mask is not None else 8) for layer in layers), default=8)


class GroupLayer(Layer):
    kind = "group"

    def __init__(self, name: str):
        super().__init__(name)
        self.mode = "pass"
        self.children: list = []
        self.open = True

    @property
    def bits(self) -> int:
        return bits_of_all(self.children)

    def add(self, layer: Layer, index: Optional[int] = None) -> None:
        layer.parent = self
        self.children.insert(len(self.children) if index is None else index, layer)

    def walk(self):
        for child in self.children:
            yield child
            if isinstance(child, GroupLayer):
                yield from child.walk()

    def bounds(self):
        out = QRect()
        for child in self.children:
            out = out.united(child.bounds())
        return out

    def duplicate(self):
        out = GroupLayer(self.name)._take_props(self)
        for child in self.children:
            out.add(child.duplicate())
        return out
