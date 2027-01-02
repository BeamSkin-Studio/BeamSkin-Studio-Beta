from __future__ import annotations

import copy
import time
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import replace
from typing import Callable, Iterable, Optional

import numpy as np
from PySide6.QtCore import QObject, QPoint, QPointF, QRect, QRectF, Signal
from PySide6.QtGui import QColor, QTransform

from core.skin_maker import depth, fast, ops, selection as sel, styles
from core.skin_maker.compose import compose, compose_many, together
from core.skin_maker.layers import COLOR, PALETTE, AdjustLayer, GroupLayer, Layer, MaskLayer, PixelLayer, VectorLayer
from core.skin_maker.tiles import (MAX_SIDE, TILE, Cell, Surface, boxes, cut, keys_in, premul_value,
                                   premultiplied, solid_cell, straight, tile_rect)
from core.skin_maker.work import run_all

_KEPT_TILES = 1536
_HISTORY_BYTES = 2 << 30
_HISTORY_STEPS = 300


class Locked(Exception):
    pass


class Step:
    __slots__ = ("label", "undo", "redo", "cells", "merge", "when")

    def __init__(self, label: str, undo: Callable, redo: Callable, cells: Iterable = (), merge=None):
        self.label, self.undo, self.redo, self.merge = label, undo, redo, merge
        self.cells, self.when = list(cells), time.monotonic()

    def memory(self) -> int:
        return sum(cell.packed_size for cell in self.cells)


class Edit:

    def __init__(self, document: "Document", layer: PixelLayer, label: str):
        self.document, self.layer, self.label = document, layer, label
        self.surface = layer.surface
        self.old: dict = {}
        self._kept = [i for i, part in enumerate("rgb") if part not in document.parts] if (
            layer.channel == COLOR and not isinstance(layer, MaskLayer)) else []

    def before(self, key: tuple) -> Optional[np.ndarray]:
        cell = self.old[key] if key in self.old else self.surface.cells.get(key)
        return None if cell is None else cell.array()

    def put(self, key: tuple, value) -> None:
        if key not in self.old:
            self.old[key] = self.surface.cells.get(key)
        if self._kept:
            value = self._only_some(self.old[key], value)
        if isinstance(value, np.ndarray):
            right, bottom = self.surface.width - key[0] * TILE, self.surface.height - key[1] * TILE
            if right < TILE or bottom < TILE:
                value[max(0, bottom):], value[:, max(0, right):] = 0, 0
        self.surface.put(key, value)

    def _only_some(self, old, new) -> Optional[np.ndarray]:
        if old is None:
            return None
        new = new.array() if isinstance(new, Cell) else new
        was = straight(old.array())
        if new is not None:
            now = straight(new)
            for i in range(3):
                if i not in self._kept:
                    was[..., i] = np.where(new[..., 3] > 0, now[..., i], was[..., i])
        return premultiplied(was)

    def rect(self) -> QRect:
        out = QRect()
        for key in self.old:
            out = out.united(tile_rect(key))
        return out.intersected(self.surface.rect)

    def commit(self) -> None:
        changes = {key: (cell, self.surface.cells.get(key)) for key, cell in self.old.items()
                   if cell is not self.surface.cells.get(key)}
        if not changes:
            return
        surface, area, document, layer = self.surface, self.rect(), self.document, self.layer

        def put(which):
            for key, pair in changes.items():
                surface.put(key, pair[which])
            document.touch(area, layer.channel, layer)
        document.push(Step(self.label, lambda: put(0), lambda: put(1),
                           [cell for pair in changes.values() for cell in pair if cell is not None]))
        document.touch(area, layer.channel, layer)

    def cancel(self) -> None:
        area = self.rect()
        for key, cell in self.old.items():
            self.surface.put(key, cell)
        self.document.touch(area, self.layer.channel, self.layer)


class Transform:
    new = False
    base = QTransform()
    within: Optional[QRect] = None
    mask: Optional[Surface] = None

    def __init__(self, document: "Document", layers: list):
        self.document, self.matrix, self.smooth = document, QTransform(), True
        self.selection = document.selection
        self.parts = []
        self.bounds = QRect()
        self._shown = QRect()
        self._landed: Optional[QRect] = None
        for layer in layers:
            if isinstance(layer, VectorLayer):
                box = layer.reach()
                self.parts.append((layer, None, box, None))
            else:
                lifted, box, rest = document.lift(layer.surface)
                self.parts.append((layer, lifted, box, rest))
            if not isinstance(layer, MaskLayer) or len(layers) == 1:
                self.bounds = self.bounds.united(box)
        if self.selection is not None:
            self._mask_box = self.selection.bounds()
            if not layers:
                self.bounds = QRect(self._mask_box)

    @classmethod
    def floating(cls, document: "Document", layer: PixelLayer, surface: Surface, at: Optional[QPoint] = None,
                 mask: Optional[Surface] = None) -> "Transform":
        change, box = cls(document, []), surface.bounds()
        change.new, change.selection, change.mask, change.bounds = True, None, mask, box
        if at is not None:
            change.base = QTransform.fromTranslate(at.x() - box.x(), at.y() - box.y())
            change.within, change.bounds = document.rect, QRect(at, box.size())
        change.parts = [(layer, surface, box, layer.surface.copy())]
        change.set(QTransform())
        return change

    def _op(self, lifted: Surface, box: QRect, rest: Optional[Surface]) -> ops.TransformOp:
        return ops.TransformOp(lifted, box, self.base * self.matrix, rest, self.smooth, self.within)

    def leave_copy(self) -> None:
        self._landed = None
        self.parts = [(layer, lifted, box, None if lifted is None else layer.surface.copy()) for layer, lifted, box, _rest in self.parts]

    def set(self, matrix: QTransform, smooth: bool = True) -> None:
        self.matrix, self.smooth = QTransform(matrix), smooth
        area, landed = QRect(), QRect()
        for layer, lifted, box, rest in self.parts:
            if lifted is None:
                area = area.united(layer.reach())
                layer.change(live_matrix=self.matrix)
                landed = landed.united(layer.reach())
            else:
                layer.live = self._op(lifted, box, rest)
                area = area.united(layer.live.region)
                landed = landed.united(layer.live.landing)
        area = area.united(landed)
        if self.parts:
            self.document.touch(area.united(self._shown) if self._landed is None else landed.united(self._landed))
        self._shown, self._landed = area, landed
        if self.selection is not None:
            self.document.see_selection(self.matrix)

    def cancel(self) -> None:
        self._landed = None
        for layer, lifted, _box, _rest in self.parts:
            if lifted is None:
                layer.change()
            else:
                layer.live = None
        if self.parts:
            self.document.touch(self._shown)
        if self.selection is not None:
            self.document.see_selection(None)

    def moved_selection(self) -> Optional[Surface]:
        if self.selection is None and self.mask is None:
            return None
        op = self._op(self.mask, self.mask.bounds(), None) if self.selection is None else self._op(self.selection, self._mask_box, None)
        out = Surface(self.document.width, self.document.height, 1, op.lifted.bits)
        for key in keys_in(op.landing.intersected(out.rect)):
            out.put(key, op.render(None, key, 0))
        out._trim()
        return out

    def result(self, progress=lambda done: None) -> list:
        out = []
        for layer, lifted, box, rest in self.parts:
            if lifted is None:
                out.append(None)
                continue
            out.append(ops.compute(self._op(lifted, box, rest), layer.surface, progress))
        return out

    def commit(self, label: str, results: Optional[list] = None) -> None:
        results = self.result() if results is None else results
        moved = self.moved_selection()
        self.cancel()
        with self.document.one_step(label):
            for (layer, lifted, _box, _rest), tiles in zip(self.parts, results):
                if lifted is None:
                    self.document.change_vector(layer, label, matrix=layer.matrix * self.matrix)
                    continue
                edit = self.document.edit(layer, label)
                for key, cell in tiles.items():
                    edit.put(key, cell)
                edit.commit()
            if moved is not None:
                self.document.select(moved, label)


class Document(QObject):
    changed = Signal(QRect)
    target_changed = Signal()
    layers_changed = Signal()
    selection_changed = Signal()
    history_changed = Signal()
    resized = Signal()
    kept_changed = Signal()

    def __init__(self, width: int, height: int, background: Optional[QColor] = None, parent=None, bits: int = 8):
        super().__init__(parent)
        self.width, self.height = self._checked(width, height)
        self.bits = bits
        self.root = GroupLayer("")
        self._active: Optional[Layer] = None
        self._on_mask = False
        self.more: list = []
        self.quick: Optional[MaskLayer] = None
        self.show_mask = False
        self.mask_over = False
        self._styled: Optional[list] = None
        self.selection: Optional[Surface] = None
        self.last_selection: Optional[Surface] = None
        self.moving: Optional[QTransform] = None
        self.guides: list = []
        self.earlier: dict = {}
        self.earlier_at = 0
        self.path_at = -1
        self.parts = "rgb"
        self.channels: list = []
        self.paths: list = []
        self.colorable = False
        self.path = ""
        self.info: dict = {}
        self.steps: list = []
        self.position = 0
        self._saved_at = 0
        self._group: Optional[list] = None
        self._composed: OrderedDict = OrderedDict()
        surface = Surface(self.width, self.height, 4, bits)
        if background is not None:
            surface.fill(premul_value(background.getRgb()))
        self.layers_changed.connect(self._forget_styled)
        self.root.add(PixelLayer("Background", surface))
        self.active = self.root.children[0]

    @staticmethod
    def _checked(width, height) -> tuple:
        width, height = int(width), int(height)
        if not (1 <= width <= MAX_SIDE and 1 <= height <= MAX_SIDE):
            raise ValueError(f"A picture can have 1 to {MAX_SIDE} pixels a side, not {width} x {height}.")
        return width, height

    @property
    def rect(self) -> QRect:
        return QRect(0, 0, self.width, self.height)

    @property
    def levels(self) -> int:
        level = 0
        while max(self.width, self.height) >> level > TILE:
            level += 1
        return level

    def layers(self) -> list:
        return list(self.root.walk())

    @property
    def active(self) -> Optional[Layer]:
        return self._active

    @active.setter
    def active(self, layer: Optional[Layer]) -> None:
        if layer is not self._active:
            self._active, self.more = layer, []
            self.on_mask = isinstance(layer, AdjustLayer)

    @property
    def on_mask(self) -> bool:
        return self._on_mask and self._active is not None and self._active.mask is not None

    @on_mask.setter
    def on_mask(self, on: bool) -> None:
        shown, self._on_mask = self.show_mask, bool(on)
        if not on:
            self.show_mask = False
        if shown and not self.show_mask:
            self._composed.clear()
            self.changed.emit(self.rect)
        self.target_changed.emit()

    def view_mask(self, on: bool) -> None:
        self.show_mask = on and self.on_mask
        self._composed.clear()
        self.changed.emit(self.rect)

    def chosen(self) -> list:
        wanted = {layer for layer in (self._active, *self.more) if layer is not None}

        def inside(layer):
            above = layer.parent
            while above is not None and above not in wanted:
                above = above.parent
            return above is not None
        return [layer for layer in self.layers() if layer in wanted and not inside(layer)]

    def _forget_styled(self) -> None:
        self._styled = None

    def _with_styles(self, area: QRect, layer: Optional[Layer]) -> QRect:
        if self._styled is None:
            self._styled = [one for one in self.layers() if styles.active(one)]
        if not self._styled:
            return area
        layer = layer.owner if isinstance(layer, MaskLayer) else layer
        belongs = set()
        above = layer
        while above is not None:
            belongs.add(above)
            above = above.parent
        out = QRect(area)
        for one in self._styled:
            if layer is None or one in belongs or any(b.clip and b.parent is one.parent for b in belongs):
                if styles.forget(one, area):
                    out = out.united(self.area_of(one))
                around = styles.around(one)
                out = out.united(area.adjusted(-around, -around, around, around))
        return out

    def touch(self, area: Optional[QRect] = None, channel: Optional[str] = None, layer: Optional[Layer] = None) -> None:
        if layer is not None and layer is self.quick:
            self.changed.emit(self.rect if area is None else area)
            return
        area = self.rect if area is None else self._with_styles(area, layer).intersected(self.rect)
        if area.isEmpty():
            return
        if area == self.rect:
            self._with_styles(area, layer)
        if area == self.rect:
            self._composed.clear()
        else:
            for found in [f for f in self._composed if (channel is None or f[0] == channel)
                          and tile_rect(f[2], f[1]).intersects(area)]:
                del self._composed[found]
        self.changed.emit(area)

    def tile(self, key: tuple, level: int = 0, channel: str = COLOR, keep: bool = True, fine: bool = False) -> Optional[np.ndarray]:
        return self.tiles([key], level, channel, keep, fine)[0]

    def tiles(self, keys: list, level: int = 0, channel: str = COLOR, keep: bool = True, fine: bool = False) -> list:
        if fine and self.bits > 8:
            return [None if texels is None else depth.as_words(texels) for texels in compose_many(self.root, keys, level, channel)]
        out, missing = [None] * len(keys), []
        for i, key in enumerate(keys):
            found = (channel, level, key)
            if found in self._composed:
                self._composed.move_to_end(found)
                out[i] = self._composed[found]
            else:
                missing.append(i)
        if missing:
            wanted = [keys[i] for i in missing]
            made = ([self._mask_tile(key, level) for key in wanted] if self.show_mask and self.on_mask
                    else compose_many(self.root, wanted, level, channel))
            for i, texels in zip(missing, made):
                out[i] = texels = None if texels is None else depth.as_bytes(texels)
                if keep:
                    self._composed[(channel, level, keys[i])] = texels
            while len(self._composed) > _KEPT_TILES:
                self._composed.popitem(last=False)
        return out

    def _mask_tile(self, key: tuple, level: int) -> np.ndarray:
        value = self._active.mask.value(key, level)
        if isinstance(value, (int, float)):
            return solid_cell(0xFF000000 | round(value) * 0x010101).array()
        out = np.repeat(depth.as_bytes(value)[..., None], 4, -1)
        out[..., 3] = 255
        return out

    def read(self, area: QRect, level: int = 0, channel: str = COLOR, fine: bool = False) -> np.ndarray:
        out = np.zeros((area.height(), area.width(), 4), depth.kind(self.bits if fine else 8))
        keys = keys_in(area.intersected(QRect(0, 0, 1 << 20, 1 << 20)))
        for key, tile in zip(keys, self.tiles(keys, level, channel, True, fine)):
            if tile is None:
                continue
            part = tile_rect(key).intersected(area)
            to, fro = part.translated(-area.topLeft()), part.translated(-key[0] * TILE, -key[1] * TILE)
            out[to.top():to.bottom() + 1, to.left():to.right() + 1] = tile[
                fro.top():fro.bottom() + 1, fro.left():fro.right() + 1]
        return out

    def color_at(self, x: int, y: int, layer: Optional[Layer] = None, channel: str = COLOR,
                 reach: int = 0) -> Optional[QColor]:
        if not (0 <= x < self.width and 0 <= y < self.height):
            return None
        area = QRect(x - reach, y - reach, 2 * reach + 1, 2 * reach + 1)
        if layer is None:
            texels = self.read(area, 0, channel, True)
        else:
            texels = np.zeros((area.height(), area.width(), 4), depth.kind(layer.bits))
            for key in keys_in(area):
                tile = layer.tile(key, 0)
                if tile is not None:
                    part = tile_rect(key).intersected(area)
                    to, fro = part.translated(-area.topLeft()), part.translated(-key[0] * TILE, -key[1] * TILE)
                    texels[to.top():to.bottom() + 1, to.left():to.right() + 1] = tile[
                        fro.top():fro.bottom() + 1, fro.left():fro.right() + 1]
        blue, green, red, alpha = texels.reshape(-1, 4).mean(0)
        if texels.dtype != np.uint8:
            return None if alpha < 128 else QColor.fromRgba64(*(min(65535, round(v * 65535 / alpha)) for v in (red, green, blue)))
        if alpha < 1:
            return None
        return QColor(*(min(255, round(v * 255 / alpha)) for v in (red, green, blue)))

    def snapshot(self) -> "Snapshot":
        return Snapshot(self)

    def push(self, step: Step) -> None:
        if self._group is not None:
            self._group.append(step)
            return
        last = self.steps[-1] if self.steps and self.position == len(self.steps) else None
        if (last is not None and step.merge is not None and last.merge == step.merge
                and step.when - last.when < 1.5 and self._saved_at != self.position):
            last.redo, last.when = step.redo, step.when
        else:
            if self._saved_at > self.position:
                self._saved_at = -1
            del self.steps[self.position:]
            self.steps.append(step)
            self.position += 1
            self._limit()
        self.history_changed.emit()

    def _limit(self) -> None:
        used = 0
        for i in range(len(self.steps) - 1, -1, -1):
            used += self.steps[i].memory()
            if (used > _HISTORY_BYTES or len(self.steps) - i > _HISTORY_STEPS) and i < len(self.steps) - 1:
                del self.steps[:i + 1]
                self.position -= i + 1
                self._saved_at -= i + 1
                self.earlier_at -= i + 1
                return

    @contextmanager
    def one_step(self, label: str, merge=None):
        if self._group is not None:
            yield
            return
        self._group = []
        try:
            yield
        finally:
            steps, self._group = self._group, None
            if steps:
                def undo():
                    for step in reversed(steps):
                        step.undo()

                def redo():
                    for step in steps:
                        step.redo()
                self.push(Step(label, undo, redo, [cell for step in steps for cell in step.cells], merge))

    def undo(self) -> bool:
        return self.go_to(self.position - 1)

    def redo(self) -> bool:
        return self.go_to(self.position + 1)

    def go_to(self, position: int) -> bool:
        if not 0 <= position <= len(self.steps) or position == self.position:
            return False
        while self.position > position:
            self.position -= 1
            self.steps[self.position].undo()
        while self.position < position:
            self.steps[self.position].redo()
            self.position += 1
        self.history_changed.emit()
        return True

    def remember(self, position: Optional[int] = None) -> None:
        back = self.position
        if position not in (None, back):
            self.go_to(position)
        self.earlier = {layer.id: layer.surface.copy() for layer in self.layers() if isinstance(layer, PixelLayer)}
        self.earlier_at = self.position
        if self.position != back:
            self.go_to(back)
        self.history_changed.emit()

    def forget_undone(self) -> None:
        del self.steps[self.position:]
        if self._saved_at > self.position:
            self._saved_at = -1
        self.history_changed.emit()

    def mark_changed(self) -> None:
        self._saved_at = -1
        self.history_changed.emit()

    @property
    def modified(self) -> bool:
        return self.position != self._saved_at

    def mark_saved(self) -> None:
        self._saved_at = self.position
        self.history_changed.emit()

    def _do(self, label: str, redo: Callable, undo: Callable, merge=None, cells: Iterable = ()) -> None:
        redo()
        self.push(Step(label, undo, redo, cells, merge))

    def paintable(self, layer: Optional[Layer] = None) -> PixelLayer:
        if self.quick is not None and layer is None:
            return self.quick
        mask = self.on_mask and (layer is None or layer is self.active)
        layer = layer or self.active
        if layer is None:
            raise Locked("Select a layer first.")
        if not mask:
            if isinstance(layer, GroupLayer):
                raise Locked("Select a layer inside the group to paint on it.")
            if isinstance(layer, VectorLayer):
                raise Locked("This is a smart object. Edit its contents, or rasterize it to paint on it." if layer.content == "smart" else
                             "This is a text, shape or SVG layer. Rasterize it to paint on it.")
            if isinstance(layer, AdjustLayer):
                raise Locked("This is an adjustment layer. Add a mask to it to paint where it works.")
        if layer.lock_pixels:
            raise Locked("This layer is locked.")
        above = layer
        while above is not None:
            if not above.visible:
                raise Locked("This layer is hidden.")
            above = above.parent
        return layer.mask if mask else layer

    def edit(self, layer: PixelLayer, label: str) -> Edit:
        return Edit(self, layer, label)

    def apply(self, op: ops.Op, label: str, layer: Optional[PixelLayer] = None, tiles: Optional[dict] = None) -> None:
        layer = layer or self.paintable()
        layer.live = None
        edit = self.edit(layer, label)
        for key, cell in (ops.compute(op, layer.surface) if tiles is None else tiles).items():
            edit.put(key, cell)
        edit.commit()
        self.touch(op.region, layer.channel, layer)

    def lift(self, surface: Surface) -> tuple:
        if self.selection is None:
            return surface.copy(), surface.bounds(), None
        lifted, rest = Surface(self.width, self.height, 4, surface.bits), surface.copy()
        for key, mask in self.selection.cells.items():
            cell = surface.cells.get(key)
            if cell is None:
                continue
            if mask.full:
                lifted.put(key, cell)
                rest.put(key, None)
            else:
                lifted.put(key, cut(cell.array(), mask.array()))
                rest.put(key, cut(cell.array(), mask.array(), inside=False))
        return lifted, self.selection.bounds(), rest

    def transform(self, layers: Optional[list] = None) -> Transform:
        if layers is None and (self.on_mask or self.quick is not None):
            return Transform(self, [self.paintable()])
        flat = []
        for layer in self.chosen() if layers is None else layers:
            flat += [layer, *layer.walk()] if isinstance(layer, GroupLayer) else [layer]
        if not flat:
            raise Locked("Select a layer first.")
        if any(layer.lock_position or layer.lock_pixels for layer in flat):
            raise Locked("This layer is locked.")
        moved = [layer for layer in flat if isinstance(layer, (PixelLayer, VectorLayer))]
        if self.selection is None:
            moved += [layer.mask for layer in flat if layer.mask is not None]
        if not moved:
            raise Locked("Select a layer first.")
        return Transform(self, moved)

    def transform_selection(self) -> Transform:
        if self.selection is None:
            raise Locked("Select something first.")
        return Transform(self, [])

    def float_in(self, surface: Surface, at: Optional[QPoint] = None, mask: Optional[Surface] = None) -> Transform:
        return Transform.floating(self, self.paintable(), surface.with_bits(self.bits), at, mask)

    def turn(self, label: str, scale_x: float = 1, scale_y: float = 1, degrees: float = 0) -> None:
        change = self.transform()
        box = QRectF(change.selection.bounds() if change.selection is not None else self.rect)
        middle = box.center()
        matrix = (QTransform.fromTranslate(-middle.x(), -middle.y()) * QTransform.fromScale(scale_x, scale_y)
                  * QTransform().rotate(degrees))
        x, y = middle.x(), middle.y()
        if degrees % 180 and (box.width() + box.height()) % 2:
            x, y = x + 0.5, y + 0.5
        matrix = matrix * QTransform.fromTranslate(x, y)
        matrix = QTransform(*(round(v, 9) + 0.0 for v in (matrix.m11(), matrix.m12(), matrix.m21(), matrix.m22(),
                                                          matrix.dx(), matrix.dy())))
        change.matrix = matrix
        change.commit(label)

    def flip(self, horizontal: bool, label: str = "Flip") -> None:
        self.turn(label, -1 if horizontal else 1, 1 if horizontal else -1)

    def _as_selection(self, found: Optional[Surface]) -> Optional[Surface]:
        return found.with_bits(self.bits) if found is not None and found.cells else None

    def select(self, selection: Optional[Surface], label: str = "Select") -> None:
        selection = self._as_selection(selection)
        old = self.selection
        if old is None and selection is None:
            return
        self._do(label, lambda: self._put_selection(selection), lambda: self._put_selection(old),
                 cells=() if selection is None else selection.cells.values())

    def _put_selection(self, value: Optional[Surface]) -> None:
        if self.selection is not None and value is None:
            self.last_selection = self.selection
        self.selection = value
        self.selection_changed.emit()

    def select_again(self, step: Step, selection: Optional[Surface]) -> bool:
        if not self.steps or self.position != len(self.steps) or self.steps[-1] is not step:
            return False
        selection = self._as_selection(selection)
        step.redo = lambda: self._put_selection(selection)
        step.cells = [] if selection is None else list(selection.cells.values())
        step.redo()
        return True

    def set_guides(self, guides: list, label: str) -> None:
        old, new = list(self.guides), list(guides)
        if old == new:
            return

        def put(value):
            self.guides = list(value)
            self.selection_changed.emit()
        self._do(label, lambda: put(new), lambda: put(old))

    def keep(self, label: str, channels: Optional[list] = None, paths: Optional[list] = None, merge=None) -> None:
        old = list(self.channels), list(self.paths)
        new = old[0] if channels is None else list(channels), old[1] if paths is None else list(paths)

        def put(value):
            self.channels, self.paths = list(value[0]), list(value[1])
            self.kept_changed.emit()
        self._do(label, lambda: put(new), lambda: put(old), merge,
                 () if channels is None else [cell for c in channels for cell in c.surface.cells.values()])

    def see_selection(self, matrix: Optional[QTransform]) -> None:
        self.moving = matrix
        self.selection_changed.emit()

    def select_path(self, path, mode: str, smooth: bool = True, label: str = "Select") -> None:
        self.select(sel.combine(self.selection, sel.from_path(self.width, self.height, path, smooth), mode), label)

    def fitted(self, layer: Layer) -> Layer:
        for one in [layer, *layer.walk()] if isinstance(layer, GroupLayer) else [layer]:
            if isinstance(one, PixelLayer):
                one.surface = one.surface.with_bits(self.bits)
            elif isinstance(one, VectorLayer) and one.bits != self.bits:
                one.bits = self.bits
                one.change()
            if one.mask is not None:
                one.mask.surface = one.mask.surface.with_bits(self.bits)
        return layer

    def in_bits(self, bits: int, progress=lambda done: None, label: str = "Bits per channel") -> Callable:
        layers, old_bits = self.layers(), self.bits
        holders = [layer for layer in layers if isinstance(layer, PixelLayer)] + [layer.mask for layer in layers if layer.mask is not None]
        holders += [self.quick] if self.quick is not None else []
        old, new = [holder.surface for holder in holders], []
        for i, surface in enumerate(old):
            new.append(surface.with_bits(bits, lambda done, i=i: progress((i + done) / len(old))))
        old_selection, old_kept = self.selection, self.channels
        new_selection = None if old_selection is None else old_selection.with_bits(bits)
        new_kept = [replace(c, surface=c.surface.with_bits(bits)) for c in self.channels]

        def put(value, surfaces, selection, kept):
            self.bits = value
            for holder, surface in zip(holders, surfaces):
                holder.surface = surface
            for layer in self.layers():
                if isinstance(layer, VectorLayer):
                    layer.bits = value
                    layer.change()
                layer.drawn.clear()
            self.selection, self.channels = selection, list(kept)
            self.selection_changed.emit()
            self.kept_changed.emit()
            self.target_changed.emit()
            self._show_layers()
        cells = [cell for surface in new for cell in surface.cells.values()]
        return lambda: self._do(label, lambda: put(bits, new, new_selection, new_kept),
                                lambda: put(old_bits, old, old_selection, old_kept), cells=cells)

    def _place(self) -> tuple:
        layer = self.active
        if layer is None:
            return self.root, len(self.root.children)
        if isinstance(layer, GroupLayer) and layer.open:
            return layer, len(layer.children)
        return layer.parent, layer.parent.children.index(layer) + 1

    def _show_layers(self, area: Optional[QRect] = None) -> None:
        self.layers_changed.emit()
        self.touch(area)

    def area_of(self, layer: Layer) -> QRect:
        around = max([styles.reach(one) for one in ([layer, *layer.walk()] if isinstance(layer, GroupLayer) else [layer])])
        return layer.bounds().adjusted(-around, -around, around, around)

    def _clipped_from(self, group: GroupLayer, index: int) -> QRect:
        out = QRect()
        for layer in group.children[index:]:
            if not layer.clip:
                break
            out = out.united(self.area_of(layer))
        return out

    def insert(self, layer: Layer, label: str, place: Optional[tuple] = None) -> Layer:
        group, index = place or self._place()
        before = self.active
        self.fitted(layer)

        def redo():
            group.add(layer, index)
            self.active = layer
            self._show_layers(self.area_of(layer).united(self._clipped_from(group, index + 1)))

        def undo():
            group.children.remove(layer)
            self.active = before
            self._show_layers(self.area_of(layer).united(self._clipped_from(group, index)))
        self._do(label, redo, undo)
        return layer

    def add_pixels(self, name: str, surface: Optional[Surface] = None, label: str = "New layer",
                   channel: Optional[str] = None) -> PixelLayer:
        layer = PixelLayer(name, surface or Surface(self.width, self.height, 4, self.bits))
        layer.channel = channel or (self.active.channel if self.active is not None and self.colorable else COLOR)
        layer.clip = self._inside_clip()
        return self.insert(layer, label)

    def layer_via(self, name: str, cut: bool, label: str) -> Layer:
        layer = self.active
        if layer is None or isinstance(layer, (GroupLayer, AdjustLayer)):
            raise Locked("Select a layer first.")
        if cut:
            self.on_mask = False
            layer = self.paintable()
        lifted, _box, rest = self.lift(layer.to_surface() if isinstance(layer, VectorLayer) else layer.surface)
        lifted._trim()
        if not lifted.cells:
            raise Locked("Nothing on this layer is selected.")
        with self.one_step(label):
            if cut and rest is not None:
                edit = self.edit(layer, label)
                for key in self.selection.cells:
                    edit.put(key, rest.cells.get(key))
                edit.commit()
            made = PixelLayer(name, lifted)
            for prop in ("opacity", "mode", "channel", "clip", "fill", "styles"):
                setattr(made, prop, getattr(layer, prop))
            self.insert(made, label, (layer.parent, layer.parent.children.index(layer) + 1))
            self.select(None)
        return made

    def _inside_clip(self) -> bool:
        group, index = self._place()
        return index < len(group.children) and group.children[index].clip

    def add_adjustment(self, name: str, filter_id: str, values: dict) -> AdjustLayer:
        layer = AdjustLayer(name, filter_id, values, self.width, self.height)
        if self.active is not None and self.colorable:
            layer.channel = self.active.channel
        layer.clip = self._inside_clip()
        layer.mask = self.new_mask("show" if self.selection is None else "selection", layer)
        with self.one_step("New adjustment layer"):
            self.insert(layer, "New adjustment layer")
            self.select(None)
        self.on_mask = True
        return layer

    def add_vector(self, name: str, content: str, settings: dict, matrix: QTransform, label: str) -> VectorLayer:
        layer = VectorLayer(name, content, settings, matrix, self.width, self.height)
        if self.active is not None and self.colorable:
            layer.channel = self.active.channel
        return self.insert(layer, label)

    def add_group(self, name: str, layers: Iterable = ()) -> GroupLayer:
        with self.one_step("New group"):
            layers = list(layers)
            place = None
            if layers:
                top = layers[-1]
                place = top.parent, top.parent.children.index(top) + 1
            group = self.insert(GroupLayer(name), "New group", place)
            for layer in layers:
                self.move(layer, group, len(group.children))
            if layers and layers[0].clip:
                self.set_props(layers[0], clip=False)
            self.active = group
        self.layers_changed.emit()
        return group

    def remove(self, layer: Layer, label: str = "Delete layer") -> None:
        group, index, before = layer.parent, layer.parent.children.index(layer), self.active
        left = [c for c in group.children if c is not layer]
        if before is layer or isinstance(layer, GroupLayer) and before in layer.walk():
            after = left[min(max(0, index - 1), len(left) - 1)] if left else (group if group is not self.root else None)
        else:
            after = before

        def redo():
            group.children.remove(layer)
            self.active = after
            self._show_layers(self.area_of(layer).united(self._clipped_from(group, index)))

        def undo():
            group.add(layer, index)
            self.active = before
            self._show_layers(self.area_of(layer).united(self._clipped_from(group, index + 1)))
        self._do(label, redo, undo)

    def move(self, layer: Layer, group: GroupLayer, index: int, label: str = "Move layer") -> bool:
        above = group
        while above is not None:
            if above is layer:
                return False
            above = above.parent
        old_group, old_index = layer.parent, layer.parent.children.index(layer)
        if old_group is group and old_index == index:
            return False

        def put(to, at):
            was, here = layer.parent, layer.parent.children.index(layer)
            was.children.remove(layer)
            area = self.area_of(layer).united(self._clipped_from(was, here))
            to.add(layer, at)
            self._show_layers(area.united(self._clipped_from(to, at + 1)))
        self._do(label, lambda: put(group, index), lambda: put(old_group, old_index))
        return True

    def duplicate(self, layer: Layer, name: str) -> Layer:
        copy = layer.duplicate()
        copy.name = name
        return self.insert(copy, "Duplicate layer", (layer.parent, layer.parent.children.index(layer) + 1))

    def set_props(self, layer: Layer, label: str = "Layer settings", **props) -> None:
        old = {name: getattr(layer, name) for name in props}
        if old == props:
            return

        def put(values):
            area = self.area_of(layer) if set(values) & self._SEEN else None
            for name, value in values.items():
                setattr(layer, name, value)
            self.layers_changed.emit()
            if area is not None:
                if "styles" in values:
                    layer.drawn.clear()
                if "clip" in values and layer.parent is not None:
                    area = area.united(self._clipped_from(layer.parent, layer.parent.children.index(layer) + 1))
                self.touch(area.united(self.area_of(layer)), None, None if "clip" in values else layer)
        self._do(label, lambda: put(props), lambda: put(old), merge=(layer.id, *sorted(props)))

    _SEEN = {"visible", "opacity", "mode", "channel", "clip", "fill", "mask_on", "styles"}

    def change_adjustment(self, layer: AdjustLayer, values: dict, label: str, before: Optional[dict] = None) -> None:
        old = dict(layer.values if before is None else before)
        if old == values:
            return

        def put(what):
            layer.change(layer.filter_id, what)
            self.layers_changed.emit()
            self.touch(None, layer.channel, layer)
        self._do(label, lambda: put(values), lambda: put(old))

    def new_mask(self, how: str, owner: Layer) -> MaskLayer:
        mask = MaskLayer(Surface(self.width, self.height, 4, self.bits), 255 if how in ("show", "unselected") else 0, owner)
        if how in ("selection", "unselected") and self.selection is not None:
            full, grey = (255, 0x010101) if self.bits == 8 else (65535, 0x000100010001)
            for key, cell in self.selection.with_bits(self.bits).cells.items():
                if cell.solid is not None:
                    value = cell.solid if how == "selection" else full - cell.solid
                    mask.surface.put(key, solid_cell(full << 3 * self.bits | value * grey, 4, self.bits))
                    continue
                values = cell.array() if how == "selection" else full - cell.array()
                texels = np.repeat(values[..., None], 4, -1)
                texels[..., 3] = full
                mask.surface.put(key, texels)
        return mask

    def set_mask(self, layer: Layer, mask: Optional[MaskLayer], label: str) -> None:
        old = (layer.mask, layer.mask_on)
        if mask is not None:
            mask.surface = mask.surface.with_bits(self.bits)

        def put(value, on):
            layer.mask, layer.mask_on = value, on
            if value is not None:
                value.owner = layer
            self.layers_changed.emit()
            self.touch(self.area_of(layer), None, layer)
            if layer is self.active:
                self.on_mask = value is not None
        self._do(label, lambda: put(mask, True), lambda: put(*old))

    def apply_mask(self, layer: PixelLayer) -> None:
        with self.one_step("Apply mask"):
            edit = self.edit(layer, "Apply mask")
            for key, cell in list(layer.surface.cells.items()):
                value = layer.mask.value(key, 0)
                if isinstance(value, (int, float)):
                    if value == 255:
                        continue
                    value = np.full((TILE, TILE), value, np.uint8 if isinstance(value, int) else np.float32)
                edit.put(key, cut(cell.array(), value))
            edit.commit()
            self.set_mask(layer, None, "Apply mask")

    def set_quick(self, on: bool) -> None:
        if on == (self.quick is not None):
            return
        if on:
            mask = self.new_mask("show" if self.selection is None else "selection", None)
            old = self.selection

            def begin():
                self.quick, self.selection = mask, None
                self.selection_changed.emit()
                self.target_changed.emit()

            def back():
                self.quick, self.selection = None, old
                self.selection_changed.emit()
                self.target_changed.emit()
            self._do("Quick mask", begin, back)
            return
        mask, made, old = self.quick, self.quick.selection(), self.selection
        if not made.cells or len(made.cells) == len(keys_in(self.rect)) and all(
                cell.full or int(made.read(tile_rect(key).intersected(self.rect)).min()) == (255 if made.bits == 8 else 65535)
                for key, cell in made.cells.items()):
            made = None

        def end():
            self.quick, self.selection = None, made
            self.selection_changed.emit()
            self.target_changed.emit()

        def again():
            self.quick, self.selection = mask, old
            self.selection_changed.emit()
            self.target_changed.emit()
        self._do("Quick mask", end, again)

    def change_vector(self, layer: VectorLayer, label: str, settings: Optional[dict] = None,
                      matrix: Optional[QTransform] = None, merge=None) -> None:
        old = (layer.settings, QTransform(layer.matrix))
        new = (dict(settings) if settings is not None else layer.settings, QTransform(matrix or layer.matrix))

        def put(values):
            area = self.area_of(layer)
            layer.change(*values)
            self.layers_changed.emit()
            self.touch(area.united(self.area_of(layer)), None, layer)
        self._do(label, lambda: put(new), lambda: put(old), merge=merge)

    def _replace(self, old: list, layer: Layer, label: str) -> None:
        group = old[0].parent
        index = min(group.children.index(o) for o in old)
        children, before = list(group.children), self.active
        self.fitted(layer)
        area = QRect(self.area_of(layer)).united(self._clipped_from(group, max(group.children.index(o) for o in old) + 1))
        for o in old:
            area = area.united(self.area_of(o))

        def redo():
            for o in old:
                group.children.remove(o)
            group.add(layer, index)
            self.active = layer
            self._show_layers(area)

        def undo():
            group.children[:] = children
            self.active = before
            self._show_layers(area)
        self._do(label, redo, undo)

    def rasterize(self, layer: VectorLayer) -> PixelLayer:
        pixels = PixelLayer(layer.name, layer.to_surface())._take_props(layer)
        self._replace([layer], pixels, "Rasterize")
        return pixels

    def rasterize_styles(self, layer: Layer) -> PixelLayer:
        plain = copy.copy(layer)
        plain.mode, plain.opacity, plain.visible, plain.clip = "normal", 1.0, True, False
        pixels = self._merged([plain], layer.name, layer.channel)
        pixels.mode, pixels.opacity, pixels.visible, pixels.clip = layer.mode if layer.mode != "pass" else "normal", layer.opacity, layer.visible, layer.clip
        self._replace([layer], pixels, "Rasterize")
        return pixels

    def _merged(self, layers: list, name: str, channel: str) -> PixelLayer:
        layer = PixelLayer(name, together(layers, self.width, self.height, channel))
        layer.channel = channel
        return layer

    def merge_down(self, layer: Layer) -> bool:
        if isinstance(layer, GroupLayer):
            channels = {c.channel for c in layer.walk() if not isinstance(c, GroupLayer)} or {COLOR}
            if len(channels) > 1:
                return False
            self._replace([layer], self._merged([layer], layer.name, channels.pop()), "Merge group")
            return True
        index, group = layer.parent.children.index(layer), layer.parent.children
        clipped = []
        for above in group[index + 1:] if not layer.clip else ():
            if not above.clip:
                break
            clipped.append(above)
        if clipped:
            plain = copy.copy(layer)
            plain.mode, plain.opacity, plain.visible = "normal", 1.0, True
            merged = self._merged([plain, *clipped], layer.name, layer.channel)
            merged.mode, merged.opacity, merged.visible = layer.mode, layer.opacity, layer.visible
            self._replace([layer, *clipped], merged, "Merge clipped layers")
            return True
        if index == 0:
            return False
        below = group[index - 1]
        if isinstance(below, (GroupLayer, AdjustLayer)) or below.channel != layer.channel:
            return False
        plain = copy.copy(below)
        plain.mode, plain.clip, plain.visible = "normal", False, True
        if layer.clip and not below.clip or not layer.clip:
            merged = self._merged([plain, layer], below.name, layer.channel)
        else:
            above = copy.copy(layer)
            above.clip = False
            merged = self._merged([plain, above], below.name, layer.channel)
        merged.mode, merged.clip = below.mode, below.clip
        self._replace([below, layer], merged, "Merge down")
        return True

    def merge(self, layers: list, name: str) -> bool:
        flat = [one for layer in layers for one in ([layer, *layer.walk()] if isinstance(layer, GroupLayer) else [layer])]
        channels = {one.channel for one in flat if not isinstance(one, GroupLayer)}
        if len(channels) != 1:
            return False
        with self.one_step("Merge layers"):
            merged = self._merged(layers, name, channels.pop())
            top = layers[-1]
            self.insert(merged, "Merge layers", (top.parent, top.parent.children.index(top) + 1))
            for layer in layers:
                self.remove(layer, "Merge layers")
            self.active = merged
        self.layers_changed.emit()
        return True

    def merge_visible(self, name: str, keep: bool = False) -> bool:
        seen = [layer for layer in self.root.children if layer.visible]
        flat = [one for layer in seen for one in ([layer, *layer.walk()] if isinstance(layer, GroupLayer) else [layer])]
        used = {one.channel for one in flat if not isinstance(one, GroupLayer)}
        channels = [c for c in (COLOR, PALETTE) if c in used]
        if not channels:
            return False
        label = "Merge visible"
        with self.one_step(label):
            made = [self._merged([self.root], name if c == COLOR else "Paint areas", c) for c in channels]
            place = len(self.root.children) if keep else self.root.children.index(seen[-1]) + 1
            for i, layer in enumerate(made):
                self.insert(layer, label, (self.root, place + i))
            for layer in () if keep else seen:
                self.remove(layer, label)
            self.active = made[-1]
        self.layers_changed.emit()
        return True

    def flatten(self, name: str = "Background") -> None:
        old, before = list(self.root.children), self.active
        used = {layer.channel for layer in self.layers() if not isinstance(layer, GroupLayer)}
        new = [self._merged([self.root], name if c == COLOR else "Paint areas", c)
               for c in (COLOR, PALETTE) if c in used]
        for layer in new:
            layer.parent = self.root

        def put(children, active):
            self.root.children[:] = children
            self.active = active
            self._show_layers()
        if new:
            self._do("Flatten", lambda: put(new, new[0]), lambda: put(old, before))

    def _resized(self, width: int, height: int, matrix: QTransform, label: str, progress) -> Callable:
        width, height = self._checked(width, height)
        old_size, old_root, old_active = (self.width, self.height), self.root.children, self.active
        old_selection = self.selection
        box, twin = QRect(0, 0, width, height), {}

        def texels(old: Surface) -> Surface:
            source = Surface(max(width, self.width), max(height, self.height), old.channels, old.bits)
            source.cells = dict(old.cells)
            surface = Surface(width, height, old.channels, old.bits)
            op = ops.TransformOp(source, self.rect, matrix)
            op.region = op.landing.intersected(box)
            surface.cells = {k: c for k, c in (ops.compute(op, surface, progress) or {}).items() if c is not None}
            cells = set(old.cells.values())
            if len(cells) == 1 and len(old.cells) == len(keys_in(self.rect)) and abs(matrix.determinant()) != 1:
                only = cells.pop()
                if only.solid is not None:
                    surface.fill(only)
            return surface
        larger = abs(matrix.determinant()) ** 0.5

        def changed(layer: Layer) -> Layer:
            if isinstance(layer, GroupLayer):
                new = GroupLayer(layer.name)
                new.open = layer.open
                for child in layer.children:
                    new.add(changed(child))
            elif isinstance(layer, VectorLayer):
                new = VectorLayer(layer.name, layer.content, layer.settings, layer.matrix * matrix, width, height)
                new.bits = layer.bits
            elif isinstance(layer, AdjustLayer):
                new = AdjustLayer(layer.name, layer.filter_id, layer.values, width, height)
            else:
                new = PixelLayer(layer.name, texels(layer.surface))
            twin[layer] = new
            new._take_props(layer)
            if layer.mask is not None:
                new.mask = MaskLayer(texels(layer.mask.surface), layer.mask.outside, new)
            if larger != 1 and layer.styles:
                new.styles = {name: {k: v * larger if k in ("size", "distance", "soften") else v for k, v in s.items()}
                              for name, s in layer.styles.items()}
            return new
        new_root = [changed(layer) for layer in self.root.children]
        new_active = twin.get(self.active, new_root[-1] if new_root else None)
        old_guides, new_guides = self.guides, []
        for axis, at in old_guides:
            spot = matrix.map(QPointF(at, at))
            if abs(matrix.m12()) > abs(matrix.m11()):
                axis = "y" if axis == "x" else "x"
            place = spot.x() if axis == "x" else spot.y()
            if 0 <= place <= (width if axis == "x" else height):
                new_guides.append((axis, place))
        old_kept = self.channels, self.paths
        new_kept = [replace(c, surface=texels(c.surface)) for c in self.channels], [replace(p, path=matrix.map(p.path)) for p in self.paths]

        def put(size, children, active, selection, guides, kept):
            self.width, self.height = size
            self.guides = list(guides)
            self.channels, self.paths = kept
            self.root.children = children
            for child in children:
                child.parent = self.root
            self.active, self.selection, self.last_selection = active, selection, None
            self._composed.clear()
            self.resized.emit()
            self.selection_changed.emit()
            self.kept_changed.emit()
            self._show_layers()
        return lambda: self._do(label, lambda: put((width, height), new_root, new_active, None, new_guides, new_kept),
                                lambda: put(old_size, old_root, old_active, old_selection, old_guides, old_kept))

    def resized_image(self, width: int, height: int, progress=lambda done: None) -> Callable:
        return self._resized(width, height, QTransform.fromScale(width / self.width, height / self.height),
                             "Image size", progress)

    def resized_canvas(self, width: int, height: int, anchor: QPointF = QPointF(0.5, 0.5),
                       progress=lambda done: None) -> Callable:
        dx, dy = round((width - self.width) * anchor.x()), round((height - self.height) * anchor.y())
        return self._resized(width, height, QTransform.fromTranslate(dx, dy), "Canvas size", progress)

    def cropped(self, area: QRect, progress=lambda done: None) -> Callable:
        return self._resized(area.width(), area.height(), QTransform.fromTranslate(-area.x(), -area.y()), "Crop", progress)

    def turned_image(self, scale_x: float, scale_y: float, degrees: int, label: str, progress=lambda done: None) -> Callable:
        quarter = degrees % 180 != 0
        width, height = (self.height, self.width) if quarter else (self.width, self.height)
        cos, sin = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[degrees % 360]
        matrix = (QTransform.fromTranslate(-self.width / 2, -self.height / 2) * QTransform.fromScale(scale_x, scale_y)
                  * QTransform(cos, sin, -sin, cos, 0, 0) * QTransform.fromTranslate(width / 2, height / 2))
        return self._resized(width, height, matrix, label, progress)

    def twin(self) -> "Document":
        new = Document(self.width, self.height, bits=self.bits)
        new.root.children.clear()
        for layer in self.root.children:
            new.root.add(layer.duplicate())
        for old, made in zip(self.layers(), new.layers()):
            if isinstance(old, GroupLayer):
                made.open = old.open
            if old is self.active:
                new.active = made
        if self.active not in self.layers():
            new.active = None
        new.colorable, new.guides, new.info = self.colorable, list(self.guides), dict(self.info)
        new.channels, new.paths = list(self.channels), list(self.paths)
        return new


class Snapshot:

    def __init__(self, document: Document):
        self.width, self.height, self.colorable, self.bits = document.width, document.height, document.colorable, document.bits
        self.info, self.guides = dict(document.info), list(document.guides)
        self.channels, self.paths = list(document.channels), list(document.paths)
        self.root = GroupLayer("")
        for layer in document.root.children:
            self.root.add(layer.duplicate())
        old, new = document.layers(), self.layers()
        self.active_index = old.index(document.active) if document.active in old else -1
        for before, after in zip(old, new):
            if isinstance(before, GroupLayer):
                after.open = before.open

    @property
    def rect(self) -> QRect:
        return QRect(0, 0, self.width, self.height)

    def layers(self) -> list:
        return list(self.root.walk())

    def tile(self, key: tuple, level: int = 0, channel: str = COLOR, fine: bool = False) -> Optional[np.ndarray]:
        made = compose(self.root, key, level, channel)
        return None if made is None else depth.with_bits(made, self.bits if fine else 8)

    def tiles(self, keys: list, level: int = 0, channel: str = COLOR, fine: bool = False) -> list:
        bits = self.bits if fine else 8
        return [None if made is None else depth.with_bits(made, bits) for made in compose_many(self.root, keys, level, channel)]

    def filled_box(self, progress: Callable = lambda done: None, cancelled: Callable = lambda: False) -> Optional[QRect]:
        if fast.ON:
            out, keys = QRect(), keys_in(self.rect)
            for start in range(0, len(keys), 256):
                progress(start / len(keys))
                if cancelled():
                    return None
                there = [(key, tile) for key, tile in zip(keys[start:start + 256], self.tiles(keys[start:start + 256], fine=True)) if tile is not None]
                for (key, _tile), box in zip(there, boxes([tile for _key, tile in there]) if there else ()):
                    if box:
                        out = out.united(QRect(key[0] * TILE + box[0], key[1] * TILE + box[1], box[2] - box[0], box[3] - box[1]))
            return out.intersected(self.rect)

        def one(key):
            tile = self.tile(key, fine=True)
            there = None if tile is None else tile[..., 3] > 0
            if there is None or not there.any():
                return QRect()
            rows, columns = np.flatnonzero(there.any(1)), np.flatnonzero(there.any(0))
            return QRect(QPoint(int(columns[0]), int(rows[0])), QPoint(int(columns[-1]), int(rows[-1]))).translated(key[0] * TILE, key[1] * TILE)
        found = run_all(one, keys_in(self.rect), progress, cancelled)
        if found is None:
            return None
        out = QRect()
        for box in found:
            out = out.united(box)
        return out.intersected(self.rect)

    def rows(self, top: int, count: int, channel: str = COLOR, fine: bool = False) -> np.ndarray:
        out = np.zeros((count, self.width, 4), depth.kind(self.bits if fine else 8))
        for ty in range(top // TILE, (top + count - 1) // TILE + 1):
            y0 = ty * TILE - top
            keys = [(tx, ty) for tx in range((self.width - 1) // TILE + 1)]
            for (tx, _ty), tile in zip(keys, self.tiles(keys, 0, channel, fine)):
                if tile is not None:
                    part = out[y0:y0 + TILE, tx * TILE:(tx + 1) * TILE]
                    part[...] = tile[:part.shape[0], :part.shape[1]]
        return out


__all__ = ["Document", "Snapshot", "Edit", "Transform", "Step", "Locked", "Cell"]
