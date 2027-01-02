from __future__ import annotations

import os
import zlib
from typing import Callable, Iterable, Optional

import numpy as np
from PySide6.QtCore import QRect
from PySide6.QtGui import QTransform

from core.skin_maker import depth
from core.skin_maker.blend import MODES
from core.skin_maker.document import Document, Snapshot
from core.skin_maker.foreign import ExtraChannel, Opened, SavedPath
from core.skin_maker.foreign import composed as _composed
from core.skin_maker.layers import COLOR, TEXT_DEFAULTS, AdjustLayer, GroupLayer, Layer, MaskLayer, PixelLayer, VectorLayer, text_path
from core.skin_maker.scripts import raster
from core.skin_maker.scripts.raster import Image, ScriptError, World, floats, whole
from core.skin_maker.tiles import TILE, Surface, keys_in, make_cell, premultiplied, straight, tile_rect
from core.skin_maker.work import run_all

_KEPT = ("name", "visible", "opacity", "mode", "clip", "fill", "mask_on", "styles", "lock_alpha", "lock_position")
_BAND = 512


def texels_of(surface: Surface, area: Optional[QRect] = None) -> np.ndarray:
    area = surface.rect if area is None else area
    if surface.channels != 4:
        return surface.read(area)
    out = np.empty((area.height(), area.width(), 4), depth.kind(surface.bits))

    def some(top: int):
        rows = straight(surface.read(QRect(area.left(), area.top() + top, area.width(), min(_BAND, area.height() - top))))
        out[top:top + len(rows)] = depth.with_bits(rows, surface.bits)
    run_all(some, range(0, area.height(), _BAND))
    return out


def surface_of(px: np.ndarray, width: int, height: int, x: int = 0, y: int = 0, old: Optional[Surface] = None) -> Surface:
    bits = depth.bits_of(px)
    out = Surface(width, height, 4 if px.ndim == 3 else 1, bits)
    known = old is not None and (old.width, old.height, old.bits, old.channels) == (width, height, bits, out.channels)
    area = QRect(x, y, px.shape[1], px.shape[0]).intersected(out.rect)

    def one(key):
        box = tile_rect(key).intersected(area)
        part = px[box.top() - y:box.bottom() + 1 - y, box.left() - x:box.right() + 1 - x]
        if not (part[..., 3] if part.ndim == 3 else part).any():
            return None
        texels = premultiplied(np.ascontiguousarray(part)) if part.ndim == 3 else part
        if part.shape[:2] != (TILE, TILE):
            full = np.zeros((TILE, TILE, *part.shape[2:]), texels.dtype)
            full[box.top() - key[1] * TILE:box.bottom() + 1 - key[1] * TILE, box.left() - key[0] * TILE:box.right() + 1 - key[0] * TILE] = texels
            texels = full
        before = old.cells.get(key) if known else None
        if before is not None and np.array_equal(before.array(), texels):
            return before
        return make_cell(np.ascontiguousarray(texels).copy())
    keys = keys_in(area) if not area.isEmpty() else []
    out.cells = {key: cell for key, cell in zip(keys, run_all(one, keys)) if cell is not None}
    return old if known and out.cells == old.cells else out


def _mask_of(px: np.ndarray, layer: Layer, width: int, height: int, x: int, y: int) -> MaskLayer:
    full = 255 if px.dtype == np.uint8 else 65535
    return MaskLayer(surface_of(np.dstack([px, px, px, np.full_like(px, full)]), width, height, x, y), 255, layer)


def composed(image: Image, items: list) -> np.ndarray:
    made = Surface(image.width, image.height, 4, image.bits)
    layers = [found for item in reversed(items) for found in [new_layer(item, image.width, image.height)] if found is not None]
    return texels_of(_composed(layers, image.width, image.height) if layers else made).astype(image.kind, copy=False)


def _taken_text(layer: VectorLayer) -> dict:
    s, color = layer.settings, tuple(v / 255 for v in (layer.settings["fill"] or (0, 0, 0, 0)))
    found = {"text": s["text"], "font": s["family"], "size": s["size"], "color": color, "align": s["align"], "bold": s["bold"], "italic": s["italic"], "underline": s.get("underline"),
             "strikeout": s.get("strikeout"), "spacing": s["spacing"], "smooth": True, "base": [getattr(layer.matrix, f"m{i}{j}")() for i in (1, 2, 3) for j in (1, 2, 3)]}
    if abs(s["line_height"] - 1) > 1e-6:
        found["leading"] = s["line_height"] * _line(found)
    return found


def _line(text: dict) -> float:
    from PySide6.QtGui import QFontMetricsF
    font = raster.font_of(text.get("font", ""), 0, bold=text.get("bold"), italic=text.get("italic"))
    return QFontMetricsF(font).lineSpacing() * float(text["size"]) / 256


def _given_text(item: raster.Layer, width: int, height: int, bits: int) -> Optional[VectorLayer]:
    text = item.text
    if not text or text.get("sum") is None or text["sum"] != zlib.crc32(item.px) or text.get("warp"):
        return None
    font = raster.font_of(text.get("font", ""), 0, bold=text.get("bold"), italic=text.get("italic"))
    path, wide, _high, ascent = raster.text_outline(text)
    shift = text.get("shift", (0, 0))
    place = QTransform.fromTranslate(item.x - shift[0], item.y - shift[1])
    if text.get("base"):
        matrix = raster.text_place(text, wide, ascent) * place
    else:
        matrix = place
    settings = {**TEXT_DEFAULTS, "text": str(text["text"]).replace("\r\n", "\n").replace("\r", "\n"), "family": font.family(), "size": float(text["size"]), "bold": font.bold(), "italic": font.italic(),
                "underline": bool(text.get("underline")), "strikeout": bool(text.get("strikeout")), "spacing": float(text.get("spacing") or 0), "align": text.get("align", "left"),
                "fill": tuple(round(v * 255) for v in (*text["color"][:3], 1.0))}
    line = _line(text)
    settings["line_height"] = text["leading"] / line if text.get("leading") else 1 + float(text.get("line_spacing") or 0) / line
    if settings["align"] not in ("left", "center", "right"):
        settings["align"] = "left"
    across = {"center": wide / 2, "right": wide}.get(settings["align"], 0.0)
    ours, theirs = text_path(settings).boundingRect().translated(across, ascent), path.boundingRect()
    if any(abs(a - b) > 0.02 * settings["size"] + 0.5 for a, b in zip(ours.getCoords(), theirs.getCoords())):
        return None
    layer = VectorLayer(item.name, "text", settings, QTransform.fromTranslate(across, ascent) * matrix, width, height)
    layer.bits = bits
    return layer


def new_layer(item, width: int, height: int) -> Optional[Layer]:
    bits = item.image.bits
    if isinstance(item, raster.Group):
        made = GroupLayer(item.name)
        for child in reversed(item.children):
            one = new_layer(child, width, height)
            if one is not None:
                made.add(one)
    else:
        like, here = item.like or item.source, None
        if item.adjust is not None:
            made = item.adjust.duplicate()
            made.width, made.height = width, height
        elif item.still_vector():
            made = item.vector.duplicate()
            made.width, made.height, made.bits = width, height, bits
            made.change(matrix=made.matrix * QTransform.fromTranslate(item.x, item.y))
        elif item._later is not None and like is not None and _size_of(like) == (width, height) and like.bits == bits and (item.x, item.y) == _start_of(like):
            made = like.duplicate()
        elif (here := _given_text(item, width, height, bits)) is not None:
            made = here
        else:
            made = PixelLayer(item.name, surface_of(item.px, width, height, item.x, item.y))
        made.mask = None
        made.lock_alpha = bool(item.lock_alpha)
        made.lock_position = bool(item.lock_position)
    _dress(made, item)
    if item.mask is not None:
        made.mask = _mask_of(item.mask.px, made, width, height, item.mask.x, item.mask.y)
    return made


def _size_of(layer: Layer) -> tuple:
    return (layer.surface.width, layer.surface.height) if isinstance(layer, PixelLayer) else (layer.width, layer.height)


def _start_of(layer: Layer) -> tuple:
    if isinstance(layer, VectorLayer) and layer.content == "text":
        box = _text_box(layer)
        return box.left(), box.top()
    return 0, 0


def _text_box(layer: VectorLayer) -> QRect:
    return layer.reach() if layer.settings["text"].strip() else QRect(0, 0, 1, 1)


def _mode(item) -> str:
    return item.mode if item.mode in MODES or item.mode == "pass" and isinstance(item, raster.Group) else "normal"


def _dress(layer: Layer, item) -> None:
    for name, value in _looks(item).items():
        setattr(layer, name, value)


def _looks(item) -> dict:
    return {"name": item.name, "visible": bool(item.visible), "opacity": min(1.0, max(0.0, float(item.opacity))), "mode": _mode(item), "clip": bool(item.clip), "fill": float(item.fill),
            "styles": dict(item.styles), "mask_on": bool(item.mask_on)}


def _channels(image: Image, bits: int) -> list:
    out = []
    for one in image.channels:
        kept = getattr(one, "source", None)
        if kept is not None and one._later is not None and (kept.surface.width, kept.surface.height, kept.surface.bits) == (image.width, image.height, bits):
            surface = kept.surface
        else:
            surface = surface_of(depth.with_bits(one.px, bits), image.width, image.height, one.x, one.y, kept.surface if kept is not None else None)
        color = tuple(round(255 * v) for v in one.color[:3])
        same = kept is not None and (kept.surface is surface, kept.name, tuple(kept.color), kept.visible) == (True, one.name, color, one.visible) and abs(kept.opacity - one.opacity) < 1e-6
        out.append(kept if same else ExtraChannel(one.name, surface, color, float(one.opacity), bool(one.visible)))
    return out


def _paths(image: Image) -> list:
    out = []
    for one in image.paths:
        kept, path = getattr(one, "source", None), one.outline()
        out.append(kept if kept is not None and kept.name == one.name and one.first == _points(one) else SavedPath(one.name, path))
    return out


def _points(path: raster.Path) -> list:
    return [([tuple(p) for p in points], closed) for points, closed in path.strokes.values()]


def _guides(image: Image) -> list:
    return [("y" if way == "h" else "x", float(at)) for way, at in image.guides.values()]


def opened(image: Image) -> Opened:
    layers = [found for item in reversed(image.root) for found in [new_layer(item, image.width, image.height)] if found is not None]
    if not layers:
        layers = [PixelLayer("Background", Surface(image.width, image.height, 4, image.bits))]
    return Opened(image.width, image.height, layers, channels=_channels(image, image.bits), paths=_paths(image), guides=_guides(image), bits=image.bits)


def _made(kind, old, *given):
    if type(old) is not kind:
        return kind(*given)
    number, there = old.id, old.world.images if kind is Image else old.image.world.items
    vars(old).clear()
    old.__init__(*given)
    del there[old.id]
    old.id, there[number] = number, old
    return old


def _item(image: Image, layer: Layer, items: Optional[dict], known: Optional[dict] = None):
    known = known or {}
    old = known.get(id(layer))
    old_mask = old.mask if old is not None else None
    if isinstance(layer, GroupLayer):
        item = _made(raster.Group, old, image, layer.name)
        for child in reversed(layer.children):
            one = _item(image, child, items, known)
            one.parent = item
            item.children.append(one)
    else:
        item = _made(raster.Layer, old, image, layer.name, None)
        width, height = image.width, image.height
        if isinstance(layer, PixelLayer):
            surface = layer.surface.copy()
            item.give_later(width, height, lambda: _fit(texels_of(surface), image))
        elif isinstance(layer, AdjustLayer):
            item.adjust = layer.duplicate()
            item.give_later(width, height, lambda: image.empty(width, height))
        else:
            still, box = layer.duplicate(), QRect(0, 0, width, height)
            if layer.content == "text" and layer.settings["text"].strip() and not layer.settings["line"]:
                box, item.text = _text_box(layer), _taken_text(layer)
                item.text["shift"] = box.left(), box.top()
                item.x, item.y = box.left(), box.top()

            else:
                item.vector = still

            def texels():
                px = drawn(still, box, image.bits)
                if item.text:
                    item.text["sum"] = zlib.crc32(px)
                return px
            item.give_later(box.width(), box.height(), texels)
        item.lock_alpha, item.lock_position = layer.lock_alpha, layer.lock_position
    for name in ("visible", "opacity", "mode", "clip", "fill", "mask_on"):
        setattr(item, name, getattr(layer, name))
    item.styles = dict(layer.styles)
    if layer.mask is not None:
        x, y, width, height = item.rect if isinstance(item, raster.Layer) else (0, 0, image.width, image.height)
        item.mask = _made(raster.Mask, old_mask, item, None)
        still_mask = layer.mask.duplicate()
        item.mask.give_later(width, height, lambda: _fit(still_mask.selection().read(QRect(x, y, width, height)), image))
        item.mask.source = layer.mask
    if items is not None:
        items[layer] = item
        item.source = layer
    else:
        item.like = layer
    return item


def _fit(px: np.ndarray, image: Image) -> np.ndarray:
    return depth.with_bits(px, image.bits)


def drawn(layer: VectorLayer, box: QRect, bits: int) -> np.ndarray:
    far = VectorLayer(layer.name, layer.content, layer.settings, layer.matrix * QTransform.fromTranslate(-box.left(), -box.top()), box.width(), box.height())
    far.bits = bits
    return texels_of(far.to_surface())


def picture_of(world: World, found: Opened, name: str = "") -> Image:
    image = Image(world, found.width, found.height, found.bits)
    image.name = name
    for layer in reversed(found.layers):
        image.root.append(_item(image, layer, None))
    _take_rest(image, found.channels, found.paths, found.guides, False)
    image.active = image.root[0] if image.root else None
    return image


def _take_rest(image: Image, channels: Iterable, paths: Iterable, guides: Iterable, own: bool, known: Optional[dict] = None) -> None:
    known = known or {}
    for one in channels:
        item = _made(raster.Channel, known.get(id(one)), image, one.name, None, tuple(v / 255 for v in one.color[:3]), one.opacity)
        item.visible, item.source = one.visible, one
        item.give_later(image.width, image.height, lambda surface=one.surface.copy(): _fit(surface.read(surface.rect), image))
        image.channels.append(item)
    for one in paths:
        item = _made(raster.Path, known.get(id(one)), image, one.name or "Path")
        item.take(one.path)
        item.source, item.first = one, _points(item)
        image.paths.append(item)
    image.guides = {i + 1: ("v" if axis == "x" else "h", int(round(at)) if own else at) for i, (axis, at) in enumerate(guides)}


class Loan:

    def __init__(self, world: World, document: Document, before: Optional["Loan"] = None):
        self.document, active = document, document.active
        self.channel = active.channel if active is not None and not isinstance(active, GroupLayer) else COLOR
        known, notes, resolution = ({}, {}, None) if before is None else (before.known(), before.image.notes, before.image.resolution)
        self.image = image = _made(Image, before and before.image, world, document.width, document.height, document.bits)
        if before is not None:
            image.notes, image.resolution = {k: v for k, v in notes.items() if k != "also"}, resolution
        self.layers, self.used, self.kept = {}, {}, []
        image.own, image.name = True, os.path.splitext(os.path.basename(document.path))[0] or "Untitled"
        self.items: dict = {}
        self.aside: list = []
        under = None
        for layer in document.root.children:
            if any(one.channel != self.channel for one in ([layer, *layer.walk()] if isinstance(layer, GroupLayer) else [layer]) if not isinstance(one, GroupLayer)):
                self.aside.append((layer, under))
            else:
                image.root.insert(0, _item(image, layer, self.items, known))
            under = layer
        if document.selection is not None:
            image._chosen_later = lambda found=document.selection.copy(): floats(found.read(found.rect))
        _take_rest(image, document.channels, document.paths, document.guides, True, known)
        self.guides = dict(image.guides)
        image.active = self.items.get(active)
        self.drawable = image.active
        if document.on_mask and image.active is not None and image.active.mask is not None:
            self.drawable = image.active.mask
        self.before = self._now()
        here = {id(one) for one in (*self.items.values(), *image.channels, *image.paths)}
        for item in known.values():
            if id(item) not in here:
                item.gone()

    def known(self) -> dict:
        image = self.image
        return {**{id(layer): item for layer, item in self.items.items()}, **{id(layer): item for item, layer in self.used.items()},
                **{id(one.source): one for one in (*image.channels, *image.paths) if getattr(one, "source", None) is not None}, **{id(kept): one for kept, one in self.kept}}

    @classmethod
    def taken_in(cls, world: World, document: Document, image: Image) -> "Loan":
        made = cls.__new__(cls)
        made.document, made.image, made.items, made.used, made.kept = document, image, {}, {}, []

        def pairs(items, layers):
            for item, layer in zip(items, layers):
                made.items[layer] = item
                if isinstance(item, raster.Group) and isinstance(layer, GroupLayer):
                    pairs(item.children, list(reversed(layer.children)))
        pairs(image.root, list(reversed(document.root.children)))
        for one, kept in (*zip(image.channels, document.channels), *zip(image.paths, document.paths)):
            one.source = kept
        return cls(world, document, made)

    def _now(self) -> dict:
        d = self.document
        return {"size": (d.width, d.height), "bits": d.bits, "root": list(d.root.children), "active": d.active, "selection": d.selection, "guides": list(d.guides),
                "channels": list(d.channels), "paths": list(d.paths), "layers": {layer: self._of(layer) for layer in d.layers()}}

    @staticmethod
    def _of(layer: Layer) -> dict:
        found = {name: getattr(layer, name) for name in _KEPT}
        found["mask"] = layer.mask
        if isinstance(layer, PixelLayer):
            found["surface"] = layer.surface
        elif isinstance(layer, GroupLayer):
            found["children"] = list(layer.children)
        else:
            found["width"], found["height"] = layer.width, layer.height
            if isinstance(layer, VectorLayer):
                found.update(bits=layer.bits, settings=layer.settings, matrix=QTransform(layer.matrix))
        return found

    def _put(self, state: dict) -> None:
        d = self.document
        other = (d.width, d.height) != state["size"]
        (d.width, d.height), d.bits = state["size"], state["bits"]
        for layer, values in state["layers"].items():
            for name, value in values.items():
                setattr(layer, name, list(value) if name == "children" else value)
            for child in values.get("children", ()):
                child.parent = layer
            if layer.mask is not None:
                layer.mask.owner = layer
            if isinstance(layer, VectorLayer):
                layer._forget()
            layer.drawn.clear()
        d.root.children = list(state["root"])
        for child in d.root.children:
            child.parent = d.root
        d.active, d.guides, d.channels, d.paths = state["active"], list(state["guides"]), list(state["channels"]), list(state["paths"])
        if d.path_at >= len(d.paths):
            d.path_at = -1
        if d.selection is not None and state["selection"] is None:
            d.last_selection = None if other else d.selection
        d.selection = state["selection"]
        d._composed.clear()
        if other:
            d.resized.emit()
        d.selection_changed.emit()
        d.kept_changed.emit()
        d.target_changed.emit()
        d._show_layers()

    def result(self, label: str) -> Optional[Callable]:
        image, old = self.image, self.before
        size, self.layers, self.used = (image.width, image.height), {}, {}
        root = [self._back(item) for item in reversed(image.root)]
        for layer, under in self.aside:
            self._keep_aside(layer, size)
            at = root.index(under) + 1 if under in root else 0 if under is None else len(root)
            root.insert(at, layer)
        selection = old["selection"]
        if image._chosen_later is None:
            found = image._selection
            made = None if found is None else surface_of(whole(found, depth.kind(image.bits)), *size, old=selection)
            selection = made if made is not None and made.cells else None
        if selection is not None and ((selection.width, selection.height) != size or selection.bits != image.bits):
            selection = selection.with_bits(image.bits) if (selection.width, selection.height) == size else surface_of(texels_of(selection, QRect(0, 0, *size)), *size)
        active = self.used.get(image.active)
        new = {"size": size, "bits": image.bits, "root": root, "active": active or (root[-1] if root else None), "selection": selection,
               "guides": old["guides"] if image.guides == self.guides else _guides(image), "channels": _channels(image, image.bits), "paths": _paths(image), "layers": self.layers}
        self.kept = [*zip(new["channels"], image.channels), *zip(new["paths"], image.paths)]
        if all(new[name] == old[name] for name in new if name not in ("layers", "active")) and all(old["layers"].get(layer) == values for layer, values in self.layers.items()):
            if new["active"] is old["active"]:
                return None
            return lambda: setattr(self.document, "active", new["active"])
        cells = [cell for layer, values in self.layers.items() for holder in (values.get("surface"), getattr(values.get("mask"), "surface", None)) if holder is not None for cell in holder.cells.values()]
        return lambda: self.document._do(label, lambda: self._put(new), lambda: self._put(old), cells=cells)

    def _keep_aside(self, layer: Layer, size: tuple) -> None:
        for one in [layer, *layer.walk()] if isinstance(layer, GroupLayer) else [layer]:
            found = self._of(one)
            if size != self.before["size"] or self.image.bits != self.before["bits"]:
                if "surface" in found:
                    found["surface"] = self._sized(one.surface, size)
                elif "width" in found:
                    found["width"], found["height"] = size
                    if "bits" in found:
                        found["bits"] = self.image.bits
                if one.mask is not None:
                    found["mask"] = MaskLayer(self._sized(one.mask.surface, size), one.mask.outside, one)
            self.layers[one] = found

    def _sized(self, surface: Surface, size: tuple) -> Surface:
        surface = surface.with_bits(self.image.bits)
        return surface if (surface.width, surface.height) == size else surface_of(texels_of(surface, QRect(0, 0, *size)), *size)

    def _back(self, item) -> Layer:
        layer, size, bits = item.source, (self.image.width, self.image.height), self.image.bits
        fits = size == self.before["size"] and bits == self.before["bits"]
        if layer is None or layer in self.layers or not self._still(item, layer):
            made = new_layer(item, *size) if not isinstance(item, raster.Group) else GroupLayer(item.name)
            if isinstance(item, raster.Group):
                _dress(made, item)
                if item.mask is not None:
                    made.mask = _mask_of(item.mask.px, made, *size, item.mask.x, item.mask.y)
                for child in reversed(item.children):
                    made.add(self._back(child))
            made.channel = self.channel
            self.layers[made] = self._of(made)
            self.used[item] = made
            return made
        found = {**self._of(layer), **_looks(item)}
        if layer.opacity != found["opacity"] and abs(layer.opacity - found["opacity"]) < 1e-6:
            found["opacity"] = layer.opacity
        self.layers[layer], self.used[item] = found, layer
        if isinstance(layer, GroupLayer):
            found["children"] = [self._back(child) for child in reversed(item.children)]
        else:
            found["lock_alpha"], found["lock_position"] = bool(item.lock_alpha), bool(item.lock_position)
            if isinstance(layer, PixelLayer):
                if item._later is None or not fits or (item.x, item.y) != (0, 0):
                    found["surface"] = surface_of(depth.with_bits(item.px, bits), *size, item.x, item.y, layer.surface)
            else:
                found["width"], found["height"] = size
                if isinstance(layer, VectorLayer):
                    found["bits"] = bits
                    self._vector(item, layer, found, size, bits)
        mask = item.mask
        if mask is None:
            found["mask"] = None
        elif not (fits and getattr(mask, "source", None) is layer.mask and layer.mask is not None and (mask._later is not None or self._same_mask(mask, layer.mask))
                  and (item.x, item.y) == (_start_of(layer) if not isinstance(layer, GroupLayer) else (item.x, item.y))):
            found["mask"] = _mask_of(depth.with_bits(mask.px, bits), layer, *size, mask.x, mask.y)
        return layer

    @staticmethod
    def _same_mask(mask: raster.Mask, old: MaskLayer) -> bool:
        return np.array_equal(mask.px, depth.with_bits(old.selection().read(QRect(mask.x, mask.y, mask.width, mask.height)), depth.bits_of(mask.px)))

    def _still(self, item, layer: Layer) -> bool:
        if isinstance(layer, (PixelLayer, GroupLayer)):
            return True
        if isinstance(layer, AdjustLayer):
            return item._later is not None or not item.px.any()
        if item._later is not None:
            return item.vector is not None or item.text is not None
        if layer.content == "text":
            return _given_text(item, self.image.width, self.image.height, self.image.bits) is not None
        return item.still_vector()

    @staticmethod
    def _vector(item, layer: VectorLayer, found: dict, size: tuple, bits: int) -> None:
        start = _start_of(layer)
        if item.vector is not None:
            if item.vector.settings != layer.settings:
                found["settings"] = item.vector.settings
            matrix = item.vector.matrix * QTransform.fromTranslate(item.x, item.y)
            if matrix != layer.matrix:
                found["matrix"] = matrix
        elif item._later is None:
            made = _given_text(item, *size, bits)
            same = (*(getattr(made.matrix, f"m{i}{j}")() for i in (1, 2, 3) for j in (1, 2, 3)),), (*(getattr(layer.matrix, f"m{i}{j}")() for i in (1, 2, 3) for j in (1, 2, 3)),)
            if max(abs(a - b) for a, b in zip(*same)) > 0.02:
                found["matrix"] = made.matrix
            new = {**layer.settings, **{k: v for k, v in made.settings.items() if k not in ("line", "line_width", "kerning") and _other(v, layer.settings.get(k))}}
            if new != layer.settings:
                found["settings"] = new
        elif (item.x, item.y) != start:
            found["matrix"] = layer.matrix * QTransform.fromTranslate(item.x - start[0], item.y - start[1])


def _other(a, b) -> bool:
    if isinstance(a, tuple) and isinstance(b, (tuple, list)):
        return tuple(a[:3]) != tuple(b[:3])
    return abs(a - b) > 1e-4 * max(1.0, abs(b)) if isinstance(a, float) and isinstance(b, (int, float)) else a != b


def _plainly(found: Opened) -> Snapshot:
    picture, root = Snapshot.__new__(Snapshot), GroupLayer("")
    for layer in found.layers:
        root.add(layer)
    picture.width, picture.height, picture.root, picture.bits = found.width, found.height, root, found.bits
    for name, value in (("channels", found.channels), ("paths", found.paths), ("guides", found.guides), ("info", {}), ("colorable", False), ("active_index", -1)):
        setattr(picture, name, value)
    return picture


_LAYERED = (".psd", ".psb", ".xcf", ".pdn")


def read_file(world: World, path: str) -> Image:
    from core.skin_maker import formats
    try:
        found = formats.read_any(path)
    except FileNotFoundError:
        raise ScriptError(f"The file “{os.path.basename(path)}” isn’t there.") from None
    except (OSError, ValueError) as e:
        raise ScriptError(f"The file “{os.path.basename(path)}” can’t be read ({type(e).__name__}).") from None
    image = picture_of(world, found, os.path.splitext(os.path.basename(path))[0])
    image.notes["file"] = path
    return image


def write_file(image: Image, path: str, item=None, options=None) -> None:
    from core.skin_maker import formats
    ext = os.path.splitext(path)[1].lower()
    found = opened(image)
    if item is not None:
        px = item._straight() if isinstance(item, raster.Drawable) else image.composed([item])
        found.layers = [PixelLayer(item.name, surface_of(px, px.shape[1], px.shape[0]))]
        found.width, found.height = px.shape[1], px.shape[0]
    picture = _plainly(found)
    try:
        if ext in _LAYERED:
            formats.write_layers(path, picture)
        elif ext in (".png", ".jpg", ".jpeg", ".dds", ".svg"):
            formats.write_picture(path, picture, options=options, matte=(255, 255, 255) if ext in (".jpg", ".jpeg") else None)
        else:
            from PIL import Image as Pillow
            px = depth.as_bytes(texels_of(_composed(found.layers, found.width, found.height)))
            made = Pillow.fromarray(px, "RGBA")
            if ext in (".bmp", ".ppm", ".pnm", ".pcx", ".jp2") and ext != ".jp2":
                ground = Pillow.new("RGB", made.size, (255, 255, 255))
                ground.paste(made, mask=made.getchannel("A"))
                made = ground
            part = f"{path}.{os.getpid()}.part"
            try:
                form = Pillow.registered_extensions().get(ext)
                if form is None:
                    raise ScriptError(f"The script wants to save a “{ext or os.path.basename(path)}” file. This kind isn’t possible.")
                made.save(part, form)
                os.replace(part, path)
            finally:
                if os.path.exists(part):
                    os.remove(part)
    except (OSError, ValueError) as e:
        raise ScriptError(f"The script could not save “{os.path.basename(path)}” ({type(e).__name__}: {e}).") from None

