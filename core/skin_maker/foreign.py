from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from typing import Callable, Container, Optional

import numpy as np

from core.skin_maker import depth, styles
from core.skin_maker.compose import compose_list
from core.skin_maker.layers import COLOR, AdjustLayer, GroupLayer, Layer, PixelLayer, VectorLayer, bits_of_all
from core.skin_maker.tiles import Surface, keys_in, make_cell
from core.skin_maker.work import run_all

INFO = "beamskin-studio"

PAINT_AREAS = "BeamSkin Studio: paint areas"


def info_text(picture) -> str:
    return json.dumps({"info": picture.info, "colorable": picture.colorable}, sort_keys=True)


def info_from(text) -> dict:
    try:
        found = json.loads(text)
        return found if isinstance(found, dict) and isinstance(found.get("info"), dict) else {}
    except ValueError:
        return {}


class Damaged(ValueError):
    pass


class TooMuch(ValueError):
    pass


@dataclass
class ExtraChannel:
    name: str
    surface: Surface
    color: tuple = (255, 0, 0)
    opacity: float = 0.5
    visible: bool = False


@dataclass
class SavedPath:
    name: str
    path: object
    working: bool = False


@dataclass
class Opened:
    width: int
    height: int
    layers: list
    left_out: int = 0
    channels: list = field(default_factory=list)
    paths: list = field(default_factory=list)
    guides: list = field(default_factory=list)
    flattened: set = field(default_factory=set)
    info: dict = field(default_factory=dict)
    bits: int = 8
    selection: object = None
    numbers: dict = field(default_factory=dict)
    active: object = None

    def sort_out(self) -> "Opened":
        for layer in self.layers:
            if isinstance(layer, GroupLayer) and layer.name == PAINT_AREAS:
                self.layers.remove(layer)
                for child in layer.children:
                    for one in (child, *(child.walk() if isinstance(child, GroupLayer) else ())):
                        one.channel = "palette"
                    child.parent = None
                    self.layers.append(child)
                break
        return self

    @property
    def colorable(self) -> bool:
        return any(layer.channel == "palette" for layer in self.layers)


def composed(layers: list, width: int, height: int, channel: str = COLOR) -> Surface:
    out = Surface(width, height, 4, bits_of_all(layers))

    def one(key):
        tile = compose_list(layers, key, 0, channel)
        return None if tile is None else make_cell(depth.with_bits(tile if tile.flags.owndata else tile.copy(), out.bits))
    keys = keys_in(out.rect)
    for key, cell in zip(keys, run_all(one, keys)):
        if cell is not None:
            out.cells[key] = cell
    return out


def _alone(layer: Layer) -> Layer:
    plain = copy.copy(layer)
    plain.opacity, plain.visible = 1.0, True
    plain.mode = "dissolve" if layer.mode == "dissolve" else "normal"
    return plain


class Plainer:

    def __init__(self, width: int, height: int, can: Container, modes: Container,
                 adjusts: Callable = lambda layer: False, progress: Callable = lambda done: None):
        self.width, self.height, self.can, self.modes, self.adjusts = width, height, can, modes, adjusts
        self.notes: set = set()
        self.progress = progress

    def made(self, layers: list, channel: str = COLOR) -> list:
        self.channel = channel
        return self._several([layer for layer in layers if self._of_channel(layer)], self.progress)

    def _of_channel(self, layer: Layer) -> bool:
        if isinstance(layer, GroupLayer):
            return any(self._of_channel(child) for child in layer.children) or not layer.children and self.channel == COLOR
        return layer.channel == self.channel

    def _acts_below(self, layer: Layer) -> bool:
        if not layer.visible or layer.opacity <= 0:
            return False
        if isinstance(layer, AdjustLayer):
            if self.adjusts(layer):
                return False
            self.notes.add("adjust")
            return True
        if isinstance(layer, GroupLayer) and layer.mode == "pass":
            return ("pass" not in self.can or "groups" not in self.can) and any(self._changes(child) for child in layer.children) and self._layered(
                layer) or any(self._acts_below(child) for child in layer.children)
        if layer.mode not in self.modes and layer.mode != "pass":
            self.notes.add("modes")
            return True
        return False

    def _changes(self, layer: Layer) -> bool:
        return layer.visible and (isinstance(layer, AdjustLayer) or layer.mode not in ("normal", "pass", "dissolve")
                                  or isinstance(layer, GroupLayer) and layer.mode == "pass" and any(self._changes(child) for child in layer.children))

    @staticmethod
    def _layered(layer: Layer) -> bool:
        return layer.opacity < 1 or layer.fill < 1 or layer.mask is not None and layer.mask_on or bool(styles.active(layer))

    def _several(self, layers: list, told: Callable = lambda done: None) -> list:
        runs = []
        for layer in layers:
            if layer.clip and runs and not isinstance(runs[-1][0], AdjustLayer):
                runs[-1].append(layer)
            else:
                runs.append([layer])
        first = max((i + 1 for i, run in enumerate(runs) if self._acts_below(run[0])), default=0)
        out = []
        if first:
            whole = PixelLayer(runs[first - 1][0].name, self._drawn([layer for run in runs[:first] for layer in run]))
            kept = [one for run in runs[:first] for one in self._kept(run)]
            if "groups" in self.can and kept:
                group = GroupLayer("Layers in one")
                group.visible = group.open = False
                for layer in kept:
                    group.add(layer)
                kept = [group]
            for layer in kept:
                layer.visible = False
            out = [*kept, whole]
        for i, run in enumerate(runs[first:]):
            out += self._one(run)
            told((first + i + 1) / len(runs))
        return out

    def _kept(self, run: list) -> list:
        if isinstance(run[0], AdjustLayer) and not self.adjusts(run[0]):
            return []
        if run[0].mode not in self.modes and run[0].mode != "pass":
            run = [copy.copy(run[0]), *run[1:]]
            run[0].mode = "normal"
        return self._one(run)

    def _drawn(self, layers: list) -> Surface:
        return composed(layers, self.width, self.height, self.channel)

    def _as_texels(self, run: list) -> PixelLayer:
        layer = run[0]
        clipped = [one for one in run[1:] if one.visible]
        out = PixelLayer(layer.name, self._drawn([_alone(layer), *clipped]))
        out.visible, out.opacity = layer.visible, layer.opacity
        out.mode = layer.mode if layer.mode in self.modes else "normal"
        out.lock_position, out.lock_alpha, out.lock_pixels = layer.lock_position, layer.lock_alpha, layer.lock_pixels
        return out

    def _one(self, run: list) -> list:
        layer, clipped = run[0], run[1:]
        if isinstance(layer, AdjustLayer):
            if self.adjusts(layer):
                return [self._copied(layer), *(self._copied(one) for one in clipped)]
            self.notes.add("adjust")
            return []
        why = None
        if styles.active(layer) and "styles" not in self.can:
            why = "styles"
        elif layer.mask is not None and layer.mask_on and "masks" not in self.can:
            why = "masks"
        elif layer.fill < 1 and "fill" not in self.can and (layer.mode not in ("normal", "multiply", "screen") or bool(styles.active(layer))):
            why = "styles"
        elif isinstance(layer, GroupLayer) and "groups" not in self.can:
            if layer.mode == "pass" and not clipped and not self._layered(layer):
                self.notes.add("groups")
                out = self._several(layer.children)
                for child in out:
                    child.visible = child.visible and layer.visible
                return out
            why = "groups"
        elif clipped and "clip" not in self.can and "groups" not in self.can:
            why = "clip"
        elif any(self._needs_drawing(one) for one in clipped):
            why = "clip"
        if why is not None:
            self.notes.add(why)
            return [self._as_texels(run)]
        base = self._single(layer)
        if not clipped:
            return [base]
        above = [self._single(one) for one in clipped]
        if "clip" in self.can:
            for one in above:
                one.clip = True
            return [base, *above]
        return [self._clipping_group(base, above)]

    def _needs_drawing(self, layer: Layer) -> bool:
        if isinstance(layer, AdjustLayer):
            return not self.adjusts(layer)
        return (layer.mode not in (*self.modes, "pass") or bool(styles.active(layer)) and "styles" not in self.can
                or layer.mask is not None and layer.mask_on and "masks" not in self.can or isinstance(layer, GroupLayer) and "groups" not in self.can)

    def _clipping_group(self, base: Layer, above: list) -> Layer:
        group = GroupLayer(base.name)
        group.mode = "normal" if base.mode == "pass" else base.mode
        group.visible, group.opacity, base.visible, base.opacity, base.mode = base.visible, base.opacity, True, 1.0, "normal"
        group.add(base)
        for one in above:
            one.clip = True
            group.add(one)
        return group

    def _single(self, layer: Layer) -> Layer:
        if isinstance(layer, GroupLayer):
            out = GroupLayer(layer.name)._take_props(layer)
            out.open = layer.open
            inner = [child for child in layer.children if self._of_channel(child)]
            for child in self._several(inner):
                out.add(child)
            if out.mode == "pass" and "pass" not in self.can:
                out.mode = "normal"
        elif isinstance(layer, VectorLayer) and "vector" not in self.can:
            self.notes.add({"text": "text", "smart": "smart"}.get(layer.content, "shapes"))
            out = PixelLayer(layer.name, layer.to_surface())._take_props(layer)
        else:
            out = self._copied(layer)
        if layer.fill < 1 and "fill" not in self.can:
            out.opacity, out.fill = out.opacity * layer.fill, 1.0
        if layer.mask is not None and not layer.mask_on and "masks" not in self.can:
            out.mask = None
        out.clip = False
        return out

    @staticmethod
    def _copied(layer: Layer) -> Layer:
        out = layer.duplicate()
        return out


def with_paint_areas(plainer: Plainer, layers: list) -> list:
    out = plainer.made(layers)
    areas = plainer.made([layer for layer in layers], "palette")
    if areas:
        group = GroupLayer(PAINT_AREAS)
        group.visible = group.open = False
        for layer in areas:
            group.add(layer)
        out.append(group)
    return out


def packed_rows(plane: np.ndarray) -> tuple:
    import io
    from PIL import Image
    buffer = io.BytesIO()
    Image.fromarray(np.ascontiguousarray(plane)).save(buffer, "TIFF", compression="packbits", tiffinfo={278: 1})
    data = buffer.getbuffer()
    tags = Image.open(io.BytesIO(data)).tag_v2
    starts, sizes = np.asarray(tags[273], np.int64).ravel(), np.asarray(tags[279], np.int64).ravel()
    if (starts[1:] == starts[:-1] + sizes[:-1]).all():
        return sizes, bytes(data[starts[0]:starts[-1] + sizes[-1]])
    return sizes, b"".join(bytes(data[a:a + n]) for a, n in zip(starts, sizes))


__all__ = ["PAINT_AREAS", "Damaged", "ExtraChannel", "Opened", "Optional", "Plainer", "SavedPath", "TooMuch", "composed", "packed_rows",
           "with_paint_areas"]
