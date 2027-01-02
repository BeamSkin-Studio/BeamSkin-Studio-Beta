from __future__ import annotations

import itertools
import math
import zlib
from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QFont, QFontDatabase, QFontMetricsF, QImage, QPainter, QPainterPath, QPainterPathStroker, QTransform

from core.skin_maker import blend as blending
from core.skin_maker import depth, selection
from core.skin_maker.effects import widened
from core.skin_maker.filters import FILTERS
from core.skin_maker.ops import FilterOp, compute
from core.skin_maker.tiles import MAX_SIDE, from_pixels, premultiplied, straight
from core.skin_maker.work import run_all

LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)
_ROWS = 256
ERASING = {"behind", "erase", "color_erase"}


class ScriptError(Exception):
    pass


class NeedsGimp(ScriptError):
    pass


class Stopped(BaseException):
    pass


class World:

    def __init__(self, cancelled: Callable = lambda: False):
        self.images, self.items, self._ids, self.cancelled = {}, {}, itertools.count(1), cancelled
        self.clipboard: Optional[tuple] = None
        self.named: dict = {}

    def number(self) -> int:
        return next(self._ids)

    def look(self) -> None:
        if self.cancelled():
            raise Stopped()


def floats(px: np.ndarray) -> np.ndarray:
    return px.astype(np.float32) / (255 if px.dtype == np.uint8 else 65535)


def whole(values: np.ndarray, kind) -> np.ndarray:
    full = 255 if kind == np.uint8 else 65535
    return (np.clip(np.nan_to_num(values), 0, 1) * np.float32(full) + np.float32(0.5)).astype(kind)


def grey(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., :3] @ LUMA


def _premul(f: np.ndarray) -> np.ndarray:
    return np.concatenate([f[..., :3] * f[..., 3:], f[..., 3:]], -1)


def _unpremul(f: np.ndarray) -> np.ndarray:
    alpha = f[..., 3:]
    return np.concatenate([np.clip(f[..., :3] / np.maximum(alpha, 1e-6), 0, 1), np.clip(alpha, 0, 1)], -1)


def _checked(width, height) -> tuple:
    width, height = int(round(width)), int(round(height))
    if width < 1 or height < 1 or width > MAX_SIDE or height > MAX_SIDE:
        raise ScriptError(f"A picture or layer of {width} x {height} pixels is not possible (1 to {MAX_SIDE}).")
    return width, height


def resized(px: np.ndarray, width: int, height: int, how: str = "cubic") -> np.ndarray:
    from PIL import Image
    width, height = _checked(width, height)
    if px.shape[:2] == (height, width):
        return px.copy()
    way = {"none": Image.Resampling.NEAREST, "linear": Image.Resampling.BILINEAR, "lanczos": Image.Resampling.LANCZOS}.get(how, Image.Resampling.BICUBIC)
    if how == "none" or px.ndim == 2 and px.dtype == np.uint8:
        if px.ndim == 2 and px.dtype == np.uint8:
            return np.array(Image.fromarray(px).resize((width, height), way))
        rows = np.minimum((np.arange(height) + 0.5) * px.shape[0] / height, px.shape[0] - 1).astype(int)
        columns = np.minimum((np.arange(width) + 0.5) * px.shape[1] / width, px.shape[1] - 1).astype(int)
        return px[rows][:, columns].copy()
    if px.dtype == np.uint8:
        return np.array(Image.fromarray(px, "RGBA").convert("RGBa").resize((width, height), way).convert("RGBA"))
    f = floats(px)
    planes = f[..., None] if px.ndim == 2 else _premul(f)
    made = np.stack([np.asarray(Image.fromarray(np.ascontiguousarray(planes[..., i])).resize((width, height), way)) for i in range(planes.shape[2])], -1)
    return whole(made[..., 0] if px.ndim == 2 else _unpremul(made), px.dtype)


def warped(px: np.ndarray, back: np.ndarray, left: int, top: int, width: int, height: int, how: str = "cubic") -> np.ndarray:
    from PIL import Image
    width, height = _checked(width, height)
    m = back @ np.array([[1, 0, left], [0, 1, top], [0, 0, 1]], float)
    m = m / m[2, 2] if abs(m[2, 2]) > 1e-12 else m
    way = Image.Resampling.NEAREST if how == "none" else Image.Resampling.BILINEAR if how == "linear" else Image.Resampling.BICUBIC
    numbers = tuple(m.ravel()[:8])
    shrinks = math.sqrt(abs(np.linalg.det(m[:2, :2])))
    if shrinks > 1.5 and how != "none":
        less = min(px.shape[0], px.shape[1], int(shrinks))
        small = resized(px, max(1, px.shape[1] // less), max(1, px.shape[0] // less))
        change = np.diag([small.shape[1] / px.shape[1], small.shape[0] / px.shape[0], 1.0])
        return warped(small, change @ back, left, top, width, height, how)
    f = None if px.dtype == np.uint8 else floats(px)
    planes = (px[..., None] if px.ndim == 2 else np.asarray(Image.fromarray(px, "RGBA").convert("RGBa"))) if f is None else f[..., None] if px.ndim == 2 else _premul(f)
    made = np.stack([np.asarray(Image.fromarray(np.ascontiguousarray(planes[..., i])).transform((width, height), Image.Transform.PERSPECTIVE, numbers, way))
                     for i in range(planes.shape[2])], -1)
    if px.ndim == 2:
        return made[..., 0].copy() if f is None else whole(made[..., 0], px.dtype)
    if f is None:
        made[..., :3] = np.minimum(made[..., :3], made[..., 3:])
        return np.array(Image.fromarray(np.ascontiguousarray(made), "RGBa").convert("RGBA"))
    return whole(_unpremul(made), px.dtype)


def blurred(plane: np.ndarray, across: float, down: float, box: bool = False) -> np.ndarray:
    passes = 1 if box else 3
    out = plane[..., None] if plane.ndim == 2 else plane
    for axis, size in ((1, across), (0, down)):
        if size > 0.01:
            lines = np.moveaxis(out, axis, 0)
            radius = size if box else depth._box_radius(float(size), passes)
            for _ in range(passes):
                lines = depth._means(lines, radius)
            out = np.moveaxis(lines, 0, axis)
    return out[..., 0] if plane.ndim == 2 else out


class Item:
    kind = "item"

    def __init__(self, image: "Image", name: str):
        self.image, self.name, self.visible, self.linked = image, str(name), True, False
        self.parent: Optional[Group] = None
        self.id = image.world.number()
        self.notes: dict = {}
        self.there = True
        image.world.items[self.id] = self

    def gone(self) -> None:
        self.there = False
        self.image.world.items.pop(self.id, None)


class Drawable(Item):
    x = y = 0
    lock_alpha = False
    _px: Optional[np.ndarray] = None
    _later: Optional[tuple] = None

    @property
    def px(self) -> np.ndarray:
        if self._later is not None:
            self._px, self._later = self._later[2](), None
        return self._px

    @px.setter
    def px(self, new: np.ndarray) -> None:
        self._px, self._later = new, None

    def give_later(self, width: int, height: int, texels: Callable) -> None:
        self._px, self._later = None, (width, height, texels)

    @property
    def width(self) -> int:
        return self.px.shape[1] if self._later is None else self._later[0]

    @property
    def height(self) -> int:
        return self.px.shape[0] if self._later is None else self._later[1]

    @property
    def rect(self) -> tuple:
        return self.x, self.y, self.width, self.height

    def touched(self) -> None:
        self.changed = True

    changed = False

    def read(self, rows: slice = slice(None)) -> np.ndarray:
        f = floats(self.px[rows])
        return f if f.ndim == 3 else np.concatenate([np.repeat(f[..., None], 3, -1), np.ones((*f.shape, 1), np.float32)], -1)

    def write(self, f: np.ndarray, rows: slice = slice(None)) -> None:
        self.px[rows] = whole(f if self.px.ndim == 3 else f if f.ndim == 2 else f[..., 0], self.px.dtype)
        self.touched()

    def chosen(self, rows: slice = slice(None)) -> Optional[np.ndarray]:
        found = self.image.selection
        if found is None or self.image.choosing is self:
            return None
        top, bottom, _step = rows.indices(self.height)
        return self.image.part_of(found, self.x, self.y + top, self.width, bottom - top)[..., None]

    def change(self, make: Callable, whole_selection: bool = False) -> None:
        self.image.world.look()

        def some(top: int):
            rows = slice(top, min(self.height, top + _ROWS))
            mask = None if whole_selection else self.chosen(rows)
            if mask is not None and not mask.any():
                return
            old = self.read(rows)
            new = make(old.copy(), rows)
            self._mixed(old, new, mask, rows)
        run_all(some, range(0, self.height, _ROWS), cancelled=self.image.world.cancelled)
        self.image.world.look()
        self.touched()

    def put(self, new: np.ndarray, whole_selection: bool = False) -> None:
        self.change(lambda _old, rows: new[rows], whole_selection)

    def _mixed(self, old: np.ndarray, new: np.ndarray, mask: Optional[np.ndarray], rows: slice) -> None:
        if self.px.ndim == 3:
            if self.image.mode == "gray":
                new = np.concatenate([np.repeat(grey(new)[..., None], 3, -1), new[..., 3:]], -1)
            if not all(self.image.parts):
                new = np.where(np.array(self.image.parts), new, old)
        if self.lock_alpha and self.px.ndim == 3:
            new = np.concatenate([new[..., :3], old[..., 3:]], -1)
        if mask is not None:
            if self.px.ndim == 3:
                a, b = old[..., 3:] * (1 - mask), new[..., 3:] * mask
                alpha = a + b
                color = (old[..., :3] * a + new[..., :3] * b) / np.maximum(alpha, 1e-6)
                new = np.concatenate([np.where(alpha > 1e-6, color, np.where(mask > 0.5, new[..., :3], old[..., :3])), alpha], -1)
            else:
                new = old + (new - old) * mask
        self.px[rows] = whole(new if self.px.ndim == 3 else new[..., 0], self.px.dtype)

    def filtered(self, name: str, colors: Optional[tuple] = None, **values) -> None:
        self.image.world.look()
        made = self.made_by(name, colors, **values)
        self.put(made)

    def made_by(self, name: str, colors: Optional[tuple] = None, **values) -> np.ndarray:
        filter_ = FILTERS[name]
        surface = from_pixels(premultiplied(self._straight()))
        op = FilterOp(name, {**filter_.defaults(), **values}, surface, None, colors or ((0, 0, 0, 255), (255, 255, 255, 255)))
        found = compute(op, surface, cancelled=self.image.world.cancelled)
        self.image.world.look()
        if op.error is not None:
            raise op.error
        for key, cell in (found or {}).items():
            surface.put(key, cell)
        texels = straight(surface.read(QRect(0, 0, self.width, self.height)))
        out = texels.astype(np.float32) / 255
        if self.px.ndim == 3:
            hidden = out[..., 3] == 0
            out[hidden, :3] = floats(self.px[hidden])[:, :3] if hidden.any() else 0
        return out

    def _straight(self) -> np.ndarray:
        if self.px.ndim == 3:
            return self.px
        full = 255 if self.px.dtype == np.uint8 else 65535
        return np.dstack([self.px, self.px, self.px, np.full_like(self.px, full)])

    def moved(self, back: np.ndarray, box: tuple, how: str = "cubic") -> None:
        left, top, width, height = box
        here = np.array([[1, 0, -self.x], [0, 1, -self.y], [0, 0, 1]], float) @ back
        self.px = warped(self.px, here, left, top, width, height, how)
        self.x, self.y = left, top
        self.touched()

    def turned(self, quarters: int, flip: str = "") -> None:
        px = self.px[:, ::-1] if "h" in flip else self.px
        px = px[::-1] if "v" in flip else px
        self.px = np.ascontiguousarray(np.rot90(px, -quarters))
        self.touched()

    def resize(self, width: int, height: int, dx: int, dy: int, fill: Optional[tuple] = None) -> None:
        width, height = _checked(width, height)
        new = np.zeros((height, width, *self.px.shape[2:]), self.px.dtype)
        if fill is not None:
            new[:] = whole(np.asarray(fill, np.float32)[:4 if new.ndim == 3 else 1] if new.ndim == 3 else np.float32(fill[0]), new.dtype)
        x0, y0, x1, y1 = max(0, dx), max(0, dy), min(width, dx + self.width), min(height, dy + self.height)
        if x1 > x0 and y1 > y0:
            new[y0:y1, x0:x1] = self.px[y0 - dy:y1 - dy, x0 - dx:x1 - dx]
        self.px, self.x, self.y = new, self.x - dx, self.y - dy
        self.touched()


class Layer(Drawable):
    kind = "layer"

    def __init__(self, image: "Image", name: str, px: np.ndarray, x: int = 0, y: int = 0, opacity: float = 1.0, mode: str = "normal"):
        super().__init__(image, name)
        self.px, self.x, self.y, self.opacity, self.mode = px, int(x), int(y), float(opacity), mode
        self.mask: Optional[Mask] = None
        self.mask_on = True
        self.has_alpha, self.lock_position = True, False
        self.text: Optional[dict] = None
        self.source = None
        self.like = None
        self.vector = None
        self.clip = False
        self.styles, self.fill, self.adjust = {}, 1.0, None

    def still_vector(self) -> bool:
        if self.vector is None or self._later is not None:
            return self.vector is not None
        from core.skin_maker.scripts.runner import drawn
        before = drawn(self.vector, QRect(0, 0, self.width, self.height), depth.bits_of(self.px))
        if before.shape != self.px.shape or not np.array_equal(before, self.px):
            self.vector = None
        return self.vector is not None

    def moved_by(self, dx: float, dy: float) -> None:
        self.x, self.y = self.x + int(round(dx)), self.y + int(round(dy))
        if self.mask is not None:
            self.mask.x, self.mask.y = self.x, self.y

    def copy(self, image: Optional["Image"] = None) -> "Layer":
        later = self._later
        new = Layer(image or self.image, self.name, self.px.copy() if later is None else None, self.x, self.y, self.opacity, self.mode)
        if later is not None:
            new.give_later(*later)
            new.like = self.source or self.like
        for name in ("visible", "linked", "has_alpha", "lock_alpha", "mask_on", "clip", "styles", "fill", "adjust", "vector"):
            setattr(new, name, getattr(self, name))
        new.text = dict(self.text) if self.text else None
        if self.mask is not None:
            new.mask = Mask(new, self.mask.px.copy(), self.mask.name)
        return new

    def flat(self, rows: slice = slice(None), opacity: bool = True) -> np.ndarray:
        f = self.read(rows)
        if self.mask is not None and self.mask_on:
            f[..., 3] *= floats(self.mask.px[rows])
        if opacity:
            f[..., 3] *= self.opacity
        return f

    def follow(self, matrix: QTransform, width: int, height: int) -> bool:
        text = self.text
        if self.still_vector():
            from core.skin_maker.scripts.runner import drawn
            self.vector = self.vector.duplicate()
            self.vector.change(matrix=self.vector.matrix * QTransform.fromTranslate(self.x, self.y) * matrix)
            self.give_later(width, height, lambda vector=self.vector: drawn(vector, QRect(0, 0, width, height), self.image.bits))
            self.x = self.y = 0
        elif text and (self._later is not None or text.get("sum") == zlib.crc32(self.px)):
            _path, wide, _high, ascent = text_outline(text)
            shift = text.get("shift", (0, 0))
            across = {"center": wide / 2, "right": wide}.get(text.get("align", "left"), 0.0)
            base = (QTransform(*text["base"]) if text.get("base") else QTransform.fromTranslate(across, ascent)) * QTransform.fromTranslate(self.x - shift[0], self.y - shift[1]) * matrix
            much = math.sqrt(abs(matrix.determinant()))
            for name in ("size", "spacing", "leading", "line_spacing", "indent"):
                if text.get(name):
                    text[name] *= much
            if text.get("box"):
                text["box"] = tuple(v * much for v in text["box"])
            base = QTransform.fromScale(1 / much, 1 / much) * base
            text.update(base=[base.m11(), base.m12(), base.m13(), base.m21(), base.m22(), base.m23(), base.m31(), base.m32(), base.m33()], shift=(0, 0))
            self.x = self.y = 0
            draw_text(self)
        else:
            return False
        if self.mask is not None:
            self.mask.x, self.mask.y = self.x, self.y
            if self.mask.px.shape != (self.height, self.width):
                self.mask.px = resized(self.mask.px, self.width, self.height)
        return True

    def apply_mask(self) -> None:
        if self.mask is not None:
            self.change(lambda f, rows: np.concatenate([f[..., :3], f[..., 3:] * floats(self.mask.px[rows])[..., None]], -1), True)
            self.drop_mask()
            self.has_alpha = True

    def drop_mask(self) -> None:
        if self.mask is not None:
            self.mask.gone()
            self.mask = None

    def moved(self, back, box, how="cubic"):
        if self.mask is not None:
            self.mask.moved(back, box, how)
        super().moved(back, box, how)

    def turned(self, quarters, flip=""):
        if self.mask is not None:
            self.mask.turned(quarters, flip)
        super().turned(quarters, flip)

    def resize(self, width, height, dx, dy, fill=None):
        if self.mask is not None:
            self.mask.resize(width, height, dx, dy)
        super().resize(width, height, dx, dy, fill)

    def scale(self, width: int, height: int, how: str = "cubic") -> None:
        for one in (self, self.mask):
            if one is not None:
                one.px = resized(one.px, width, height, how)
                one.touched()


class Mask(Drawable):
    kind = "mask"

    def __init__(self, layer: Layer, px: np.ndarray, name: str = ""):
        super().__init__(layer.image, name or f"{layer.name} mask")
        self.layer, self.px, self.x, self.y = layer, px, layer.x, layer.y


class Channel(Drawable):
    kind = "channel"

    def __init__(self, image: "Image", name: str, px: np.ndarray, color: tuple = (1.0, 0.0, 0.0), opacity: float = 0.5):
        super().__init__(image, name)
        self.px, self.color, self.opacity = px, tuple(color), opacity
        self.visible = False


class Group(Item):
    kind = "group"

    def __init__(self, image: "Image", name: str):
        super().__init__(image, name)
        self.children: list = []
        self.opacity, self.mode, self.mask, self.mask_on, self.source, self.clip = 1.0, "pass", None, True, None, False
        self.has_alpha, self.lock_alpha, self.lock_position, self.text, self.changed = True, False, False, None, False
        self.x = self.y = 0
        self.styles, self.fill, self.adjust, self.like = {}, 1.0, None, None

    def walk(self):
        for child in self.children:
            yield child
            if isinstance(child, Group):
                yield from child.walk()

    @property
    def rect(self) -> tuple:
        boxes = [one.rect for one in self.walk() if isinstance(one, Layer)]
        if not boxes:
            return 0, 0, 1, 1
        left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
        return left, top, max(b[0] + b[2] for b in boxes) - left, max(b[1] + b[3] for b in boxes) - top

    width, height = (property(lambda self, i=i: self.rect[i]) for i in (2, 3))

    def copy(self, image: Optional["Image"] = None) -> "Group":
        new = Group(image or self.image, self.name)
        for name in ("visible", "opacity", "mode", "clip", "styles", "fill", "mask_on"):
            setattr(new, name, getattr(self, name))
        for child in self.children:
            made = child.copy(image)
            made.parent = new
            new.children.append(made)
        return new

    def moved_by(self, dx, dy):
        for one in self.children:
            one.moved_by(dx, dy)

    def gone(self):
        for child in list(self.children):
            child.gone()
        super().gone()


class Path(Item):
    kind = "path"

    def __init__(self, image: "Image", name: str, strokes: Optional[list] = None):
        super().__init__(image, name)
        self.strokes: dict = {i + 1: (list(points), closed) for i, (points, closed) in enumerate(strokes or [])}
        self.visible = False

    def add(self, points: list, closed: bool) -> int:
        number = max(self.strokes, default=0) + 1
        self.strokes[number] = ([tuple(map(float, p)) for p in points], bool(closed))
        return number

    def outline(self) -> QPainterPath:
        out = QPainterPath()
        for points, closed in self.strokes.values():
            if not points:
                continue
            out.moveTo(points[0][2], points[0][3])
            for a, b in zip(points, points[1:] + points[:1] if closed else points[1:]):
                if a[4:] == a[2:4] and b[:2] == b[2:4]:
                    out.lineTo(*b[2:4])
                else:
                    out.cubicTo(a[4], a[5], b[0], b[1], b[2], b[3])
            if closed:
                out.closeSubpath()
        return out

    def take(self, path: QPainterPath) -> None:
        points: list = []

        def end():
            if points:
                closed = len(points) > 1 and abs(points[0][2] - points[-1][2]) < 1e-6 and abs(points[0][3] - points[-1][3]) < 1e-6
                if closed:
                    points[0][:2] = points[-1][:2]
                    points.pop()
                self.add(points, closed)
                points.clear()
        i = 0
        while i < path.elementCount():
            e = path.elementAt(i)
            if e.isMoveTo():
                end()
                points.append([e.x, e.y] * 3)
            elif e.isLineTo():
                points.append([e.x, e.y] * 3)
            else:
                second, last = path.elementAt(i + 1), path.elementAt(i + 2)
                points[-1][4:] = e.x, e.y
                points.append([second.x, second.y, last.x, last.y, last.x, last.y])
                i += 2
            i += 1
        end()


class Image:
    def __init__(self, world: World, width: int, height: int, bits: int = 8, mode: str = "rgb"):
        self.world, (self.width, self.height), self.bits, self.mode = world, _checked(width, height), bits, mode
        self.id, self.name, self.resolution = world.number(), "Untitled", (72.0, 72.0)
        self.root, self.channels, self.paths, self.guides = [], [], [], {}
        self._selection, self._chosen_later = None, None
        self.choosing = None
        self.active: Optional[Item] = None
        self.active_channel: Optional[Channel] = None
        self.floating: Optional[Layer] = None
        self.parts = [True, True, True, True]
        self.notes: dict = {}
        self.own = False
        world.images[self.id] = self

    @property
    def selection(self) -> Optional[np.ndarray]:
        if self._chosen_later is not None:
            self._selection, self._chosen_later = self._chosen_later(), None
        return self._selection

    @selection.setter
    def selection(self, new: Optional[np.ndarray]) -> None:
        self._selection, self._chosen_later = new, None

    @property
    def kind(self):
        return np.uint16 if self.bits > 8 else np.uint8

    def empty(self, width: int, height: int, channels: int = 4) -> np.ndarray:
        width, height = _checked(width, height)
        return np.zeros((height, width, 4) if channels > 1 else (height, width), self.kind)

    def layers(self) -> list:
        out = []
        for one in self.root:
            out.append(one)
            if isinstance(one, Group):
                out += one.walk()
        return out

    def siblings(self, item: Item) -> list:
        if item.kind == "channel":
            return self.channels
        if item.kind == "path":
            return self.paths
        return item.parent.children if item.parent is not None else self.root

    def insert(self, item: Item, index: Optional[int] = None, parent: Optional[Group] = None) -> Item:
        if item.kind == "channel":
            self.channels.insert(len(self.channels) if index is None else max(0, index), item)
            return item
        if item.kind == "path":
            self.paths.insert(0 if index is None else max(0, index), item)
            return item
        if index is None or index < 0:
            over = self.active if self.active in self.layers() else None
            if over is not None and parent is None:
                parent = over.parent
            there = parent.children if parent is not None else self.root
            index = there.index(over) if over in there else 0
        item.parent = parent
        (parent.children if parent is not None else self.root).insert(min(index, len(parent.children if parent is not None else self.root)), item)
        item.there = True
        self.active = item
        return item

    def take_out(self, item: Item) -> None:
        there = self.siblings(item)
        if item not in there:
            raise ScriptError(f"“{item.name}” is not in this picture.")
        at = there.index(item)
        there.remove(item)
        if item is self.floating:
            self.floating = None
        if self.active is item or isinstance(item, Group) and self.active in list(item.walk()):
            self.active = there[min(at, len(there) - 1)] if there else item.parent
        if self.active_channel is item:
            self.active_channel = None
        item.parent = None

    def remove(self, item: Item) -> None:
        self.take_out(item)
        item.gone()

    def move(self, item: Item, index: int, parent: Optional[Group] = None) -> None:
        there, active = self.siblings(item), self.active
        there.remove(item)
        item.parent = parent if item.kind not in ("channel", "path") else None
        there = self.siblings(item)
        there.insert(max(0, min(index, len(there))), item)
        self.active = active

    def new_layer(self, name: str, fill: Optional[tuple] = None, **how) -> Layer:
        layer = Layer(self, name, self.empty(self.width, self.height), **how)
        if fill is not None:
            layer.px[:] = whole(np.asarray(fill, np.float32), layer.px.dtype)
        return layer

    def _drawn(self, target: np.ndarray, items: list, top: int, all_: bool = False) -> None:
        bottom = top + target.shape[0]
        runs: list = []
        for item in reversed(items):
            runs[-1].append(item) if item.clip and runs else runs.append([item])
        for run in runs:
            item = run[0]
            if not (item.visible or all_) or item.opacity <= 0:
                continue
            if isinstance(item, Group):
                inner = target if item.mode == "pass" and item.opacity >= 1 and len(run) == 1 and item.mask is None else np.zeros_like(target)
                self._drawn(inner, item.children, top)
                if inner is target:
                    continue
                texels, place, mode = inner, (0, top), "normal" if item.mode == "pass" else item.mode
            else:
                y0, y1 = max(top, item.y), min(bottom, item.y + item.height)
                if y0 >= y1 or item.x >= self.width or item.x + item.width <= 0:
                    continue
                f = item.flat(slice(y0 - item.y, y1 - item.y), False)
                texels, place, mode = premultiplied(whole(f, self.kind)), (item.x, y0), item.mode
            for one in run[1:]:
                if one.visible and one.opacity > 0:
                    above = np.zeros_like(target)
                    self._drawn(above, [_Plain(one)], top)
                    there = texels if place == (0, top) and texels.shape == target.shape else self._placed(texels, place, target.shape, top)
                    blending.blend(there, above, one.mode if one.mode != "pass" else "normal", one.opacity, keep_alpha=True)
                    texels, place = there, (0, top)
            x0, x1 = max(0, place[0]), min(self.width, place[0] + texels.shape[1])
            if x1 <= x0:
                continue
            part = np.ascontiguousarray(texels[:, x0 - place[0]:x1 - place[0]])
            rows = np.ascontiguousarray(target[place[1] - top:place[1] - top + part.shape[0], x0:x1])
            blending.blend(rows, part, mode if mode in blending.MODES else "normal", item.opacity, spot=(x0, place[1]))
            target[place[1] - top:place[1] - top + part.shape[0], x0:x1] = rows

    @staticmethod
    def _placed(texels: np.ndarray, place: tuple, shape: tuple, top: int) -> np.ndarray:
        out = np.zeros(shape, texels.dtype)
        x0, x1 = max(0, place[0]), min(shape[1], place[0] + texels.shape[1])
        if x1 > x0:
            out[place[1] - top:place[1] - top + texels.shape[0], x0:x1] = texels[:, x0 - place[0]:x1 - place[0]]
        return out

    def composed(self, items: Optional[list] = None) -> np.ndarray:
        self.world.look()
        if any(one.styles or one.adjust or one.fill < 1 for one in self.layers()):
            from core.skin_maker.scripts.runner import composed
            return composed(self, self.root if items is None else items)
        out = np.zeros((self.height, self.width, 4), self.kind)

        def some(top: int):
            rows = np.zeros((min(_ROWS, self.height - top), self.width, 4), self.kind)
            self._drawn(rows, self.root if items is None else items, top)
            made = straight(rows)
            out[top:top + len(rows)] = made if self.bits <= 8 else whole(made / 255, self.kind)
        run_all(some, range(0, self.height, _ROWS), cancelled=self.world.cancelled)
        self.world.look()
        return out

    def merge(self, items: list, name: str, box: Optional[tuple] = None, mode: str = "normal") -> Layer:
        order = [one for one in self.layers() if one in items]
        if not order:
            raise ScriptError("There are no layers to merge.")
        if box is None:
            boxes = [one.rect for one in order]
            left, top = max(0, min(b[0] for b in boxes)), max(0, min(b[1] for b in boxes))
            right, bottom = min(self.width, max(b[0] + b[2] for b in boxes)), min(self.height, max(b[1] + b[3] for b in boxes))
            box = left, top, max(1, right - left), max(1, bottom - top)
        lowest = order[-1]
        parent, index = lowest.parent, self.siblings(lowest).index(lowest)
        px = self.composed(order)[box[1]:box[1] + box[3], box[0]:box[0] + box[2]].copy()
        made = Layer(self, name, px, box[0], box[1], mode=mode)
        there = self.siblings(lowest)
        index -= sum(one in there[:index] for one in order)
        for one in order:
            if one.there and one in self.siblings(one):
                self.remove(one)
        self.insert(made, index, parent)
        return made

    def flatten(self, back: Optional[tuple]) -> Layer:
        px = self.composed()
        if back is not None:
            f = floats(px)
            color = f[..., :3] * f[..., 3:] + np.asarray(back[:3], np.float32) * (1 - f[..., 3:])
            px = whole(np.concatenate([color, np.ones_like(f[..., 3:])], -1), self.kind)
        name = next((one.name for one in reversed(self.root) if one.visible), "Background")
        for one in list(self.root):
            self.remove(one)
        self.floating = None
        made = Layer(self, name, px)
        made.has_alpha = back is None
        return self.insert(made, 0)

    def part_of(self, plane: np.ndarray, x: int, y: int, width: int, height: int) -> np.ndarray:
        if x == 0 and width == self.width and 0 <= y and y + height <= self.height:
            return plane[y:y + height]
        out = np.zeros((height, width), plane.dtype)
        x0, y0, x1, y1 = max(0, x), max(0, y), min(self.width, x + width), min(self.height, y + height)
        if x1 > x0 and y1 > y0:
            out[y0 - y:y1 - y, x0 - x:x1 - x] = plane[y0:y1, x0:x1]
        return out

    def placed(self, plane: np.ndarray, x: int, y: int) -> np.ndarray:
        out = np.zeros((self.height, self.width), np.float32)
        x0, y0, x1, y1 = max(0, x), max(0, y), min(self.width, x + plane.shape[1]), min(self.height, y + plane.shape[0])
        if x1 > x0 and y1 > y0:
            out[y0:y1, x0:x1] = plane[y0 - y:y1 - y, x0 - x:x1 - x]
        return out

    def select(self, new: Optional[np.ndarray], how: str = "replace") -> None:
        old = self.selection
        if how == "add" and new is not None:
            new = new if old is None else np.maximum(old, new)
        elif how == "subtract" and new is not None:
            new = np.zeros((self.height, self.width), np.float32) if old is None else np.minimum(old, 1 - new)
        elif how == "intersect" and new is not None:
            new = np.zeros((self.height, self.width), np.float32) if old is None else np.minimum(old, new)
        self.selection = None if new is None or not new.any() else new.astype(np.float32, copy=False)

    def bounds(self) -> tuple:
        if self.selection is None:
            return False, 0, 0, self.width, self.height
        rows, columns = np.flatnonzero(self.selection.any(1)), np.flatnonzero(self.selection.any(0))
        return True, int(columns[0]), int(rows[0]), int(columns[-1]) + 1, int(rows[-1]) + 1

    def filled(self, path: QPainterPath, smooth: bool = True) -> np.ndarray:
        image = QImage(self.width, self.height, QImage.Format.Format_Grayscale8)
        image.fill(0)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, smooth)
        painter.fillPath(path, Qt.GlobalColor.white)
        painter.end()
        rows = np.frombuffer(image.constBits(), np.uint8).reshape(self.height, image.bytesPerLine())[:, :self.width]
        return rows.astype(np.float32) / 255

    def feathered(self, plane: np.ndarray, radius: float) -> np.ndarray:
        deviation = radius / 3.5
        return plane if deviation <= 0.01 else np.clip(blurred(plane, deviation, deviation), 0, 1)

    def grow(self, by: float, square: bool = False, edge_counts: bool = False) -> None:
        if self.selection is None or not by:
            return
        alpha = self.selection
        if by < 0 and not edge_counts:
            alpha = np.pad(alpha, 1)
            made = widened(alpha * 255, by)[1:-1, 1:-1] / 255
        else:
            made = widened(alpha * 255, by) / 255
        self.select(made)

    def border(self, width: float) -> None:
        if self.selection is not None:
            inner, outer = self.selection, self.selection
            self.select(np.clip(widened(outer * 255, width) / 255 - widened(np.pad(inner, 1) * 255, -width)[1:-1, 1:-1] / 255, 0, 1))

    def like(self, drawable: Optional[Drawable], x: float, y: float, threshold: float, together: bool, merged: bool = False, diagonal: bool = False,
             color: Optional[tuple] = None, smooth: bool = True) -> np.ndarray:
        px = self.composed() if merged or drawable is None else drawable._straight()
        ox, oy = (0, 0) if merged or drawable is None else (drawable.x, drawable.y)
        f = floats(px)
        ix, iy = int(x), int(y)
        if color is None:
            if not (0 <= ix < f.shape[1] and 0 <= iy < f.shape[0]):
                return np.zeros((self.height, self.width), np.float32)
            wanted = f[iy, ix]
        else:
            wanted = np.array([*color[:3], 1], np.float32)
        apart = np.abs(f - wanted)
        apart = np.where((f[..., 3] == 0) & (wanted[3] == 0), 0, np.where((f[..., 3] == 0) != (wanted[3] == 0), 1, apart.max(-1)))
        if threshold <= 0:
            there = (apart < 0.5 / 255).astype(np.float32)
        elif smooth:
            there = np.clip((1.5 - apart / threshold) * 2, 0, 1)
        else:
            there = (apart <= threshold).astype(np.float32)
        if together:
            seeds = np.zeros(there.shape, bool)
            seeds[iy, ix] = True
            there = there * selection._flood(there > 0, seeds)
        return self.placed(there, ox, oy)

    def everything(self) -> list:
        return [one for one in self.layers() if isinstance(one, Layer)]

    def _planes(self, change: Callable) -> None:
        if self.selection is not None:
            self.selection = change(whole(self.selection, np.uint16)).astype(np.float32) / 65535
        for channel in self.channels:
            channel.px = change(channel.px)
            channel.touched()

    def _paths(self, matrix: QTransform) -> None:
        for path in self.paths:
            path.strokes = {n: ([tuple(v for i in (0, 2, 4) for v in matrix.map(*map(float, p[i:i + 2]))) for p in points], closed)
                            for n, (points, closed) in path.strokes.items()}

    def scale(self, width: int, height: int, how: str = "cubic") -> None:
        width, height = _checked(width, height)
        sx, sy = width / self.width, height / self.height
        for one in self.everything():
            if one.follow(QTransform.fromScale(sx, sy), width, height):
                continue
            right, bottom = round((one.x + one.width) * sx), round((one.y + one.height) * sy)
            x, y = round(one.x * sx), round(one.y * sy)
            one.scale(max(1, right - x), max(1, bottom - y), how)
            one.x, one.y = x, y
            if one.mask is not None:
                one.mask.x, one.mask.y = x, y
            one.text = None
        self._planes(lambda plane: resized(plane, width, height, how))
        self._paths(QTransform.fromScale(sx, sy))
        self.width, self.height = width, height

    def crop(self, width: int, height: int, left: int, top: int, cut: bool = True) -> None:
        width, height = _checked(width, height)
        for one in self.everything():
            one.moved_by(-left, -top)
            if cut and one.text is None and one.vector is None and (one.x < 0 or one.y < 0 or one.x + one.width > width or one.y + one.height > height):
                x0, y0, x1, y1 = max(0, one.x), max(0, one.y), min(width, one.x + one.width), min(height, one.y + one.height)
                if x1 <= x0 or y1 <= y0:
                    one.px, one.x, one.y = self.empty(1, 1), 0, 0
                    one.drop_mask()
                else:
                    one.resize(x1 - x0, y1 - y0, one.x - x0, one.y - y0)
                    if one.mask is not None:
                        one.mask.x, one.mask.y = one.x, one.y

        def plane(px):
            out = np.zeros((height, width), px.dtype)
            x0, y0, x1, y1 = max(0, left), max(0, top), min(self.width, left + width), min(self.height, top + height)
            if x1 > x0 and y1 > y0:
                out[y0 - top:y1 - top, x0 - left:x1 - left] = px[y0:y1, x0:x1]
            return out
        self._planes(plane)
        self._paths(QTransform.fromTranslate(-left, -top))
        self.width, self.height = width, height
        if self.selection is not None and not self.selection.any():
            self.selection = None

    def turn(self, quarters: int, flip: str = "") -> None:
        w, h, quarters = self.width, self.height, quarters % 4
        cos, sin = ((1, 0), (0, 1), (-1, 0), (0, -1))[quarters]
        size = (h, w) if quarters % 2 else (w, h)
        matrix = (QTransform.fromTranslate(-w / 2, -h / 2) * QTransform.fromScale(-1 if "h" in flip else 1, -1 if "v" in flip else 1)
                  * QTransform(cos, sin, -sin, cos, 0, 0) * QTransform.fromTranslate(size[0] / 2, size[1] / 2))
        for one in self.everything():
            if (one.text or one.vector is not None) and one.mask is None and one.follow(matrix, *size):
                continue
            x = w - one.x - one.width if "h" in flip else one.x
            y = h - one.y - one.height if "v" in flip else one.y
            place = {0: (x, y), 1: (h - y - one.height, x), 2: (w - x - one.width, h - y - one.height), 3: (y, w - x - one.width)}[quarters]
            one.turned(quarters, flip)
            for part in (one, one.mask):
                if part is not None:
                    part.x, part.y = place
            one.text = None

        def plane(px):
            px = px[:, ::-1] if "h" in flip else px
            return np.ascontiguousarray(np.rot90(px[::-1] if "v" in flip else px, -quarters))
        self._planes(plane)
        self.width, self.height = size
        self._paths(matrix)

    def copy(self) -> "Image":
        new = Image(self.world, self.width, self.height, self.bits, self.mode)
        new.name, new.resolution, new.guides = self.name, self.resolution, dict(self.guides)
        pairs = []
        for one in self.root:
            made = one.copy(new)
            new.root.append(made)
            pairs += zip([one, *(one.walk() if isinstance(one, Group) else ())], [made, *(made.walk() if isinstance(made, Group) else ())])
        new.active = next((b for a, b in pairs if a is self.active), new.root[0] if new.root else None)
        new.selection = None if self.selection is None else self.selection.copy()
        new.channels = [Channel(new, c.name, c.px.copy(), c.color, c.opacity) for c in self.channels]
        new.paths = [Path(new, p.name, list(p.strokes.values())) for p in self.paths]
        return new

    def gone(self) -> None:
        for one in [*self.root, *self.channels, *self.paths]:
            one.gone()
        self.world.images.pop(self.id, None)


class _Plain:

    def __init__(self, of):
        self._of = of

    def __getattr__(self, name):
        return getattr(self._of, name)

    opacity, mode, clip, visible = 1.0, "normal", False, True

    @property
    def __class__(self):
        return self._of.__class__


def painted(drawable: Drawable, source: np.ndarray | Callable, cover: np.ndarray | Callable | None = None, mode: str = "normal", opacity: float = 1.0) -> None:
    def make(old, rows):
        new = source(rows) if callable(source) else source[rows] if source.ndim == 3 else np.broadcast_to(source, old.shape)
        alpha = new[..., 3:] * opacity
        if cover is not None:
            alpha = alpha * (cover(rows) if callable(cover) else cover[rows])[..., None]
        if mode == "erase":
            return np.concatenate([old[..., :3], old[..., 3:] * (1 - alpha)], -1)
        if mode == "replace":
            amount = alpha / np.maximum(new[..., 3:], 1e-6)
            made = _premul(old) * (1 - amount) + _premul(np.asarray(new)) * amount
            return np.where(made[..., 3:] > 1e-6, _unpremul(made), np.concatenate([old[..., :3], made[..., 3:]], -1))
        if mode == "color_erase":
            return _without(old, new, alpha)
        below = old[..., 3:]
        if mode == "behind":
            total = below + alpha * (1 - below)
            color = (old[..., :3] * below + new[..., :3] * alpha * (1 - below)) / np.maximum(total, 1e-6)
        else:
            color = new[..., :3]
            if mode not in ("normal", "pass"):
                color = color * (1 - below) + mixed(old[..., :3], color, mode) * below
            total = alpha + below * (1 - alpha)
            color = (color * alpha + old[..., :3] * below * (1 - alpha)) / np.maximum(total, 1e-6)
        return np.concatenate([np.where(total > 1e-6, color, old[..., :3]), total], -1)
    drawable.change(make)


def mixed(below: np.ndarray, above: np.ndarray, mode: str) -> np.ndarray:
    ones = np.ones((*below.shape[:2], 1), np.float32)
    a, b = (premultiplied(whole(np.concatenate([np.broadcast_to(c, below.shape), ones], -1), np.uint16)) for c in (below, above))
    blending.blend(a, b, mode if mode in blending.MODES else "normal")
    return a[..., 2::-1].astype(np.float32) / 65535


def _without(old: np.ndarray, color: np.ndarray, amount) -> np.ndarray:
    rgb, out = old[..., :3], color[..., :3]
    need = np.where(rgb > out, (rgb - out) / np.maximum(1 - out, 1e-6), (out - rgb) / np.maximum(out, 1e-6))
    alpha = np.clip(need.max(-1, keepdims=True), 0, 1)
    alpha = 1 - amount * (1 - alpha)
    return np.concatenate([np.clip((rgb - out) / np.maximum(alpha, 1e-6) + out, 0, 1), old[..., 3:] * alpha], -1)


def tip(size: float, hardness: float = 1.0, aspect: float = 1.0, angle: float = 0.0, picture: Optional[np.ndarray] = None) -> np.ndarray:
    size = max(1.0, float(size))
    if picture is not None:
        big = max(picture.shape[:2])
        made = picture
        if abs(size - big) > 0.5:
            made = resized(picture, max(1, round(picture.shape[1] * size / big)), max(1, round(picture.shape[0] * size / big)))
        if angle % 360:
            made = _turned(made, angle)
        return floats(made)
    half = math.ceil(size / 2) + 1
    axis = np.arange(-half, half + 1, dtype=np.float32)
    x, y = axis[None], axis[:, None]
    turn = math.radians(angle)
    x, y = x * math.cos(turn) - y * math.sin(turn), (x * math.sin(turn) + y * math.cos(turn)) * max(1e-3, aspect)
    far, radius = np.hypot(x, y), size / 2
    edge = np.clip(radius + 0.5 - far, 0, 1)
    if hardness < 0.995 and radius > 1:
        fade = np.clip((far / radius - hardness) / max(1e-3, 1 - hardness), 0, 1)
        edge = edge * (1 - fade * fade * (3 - 2 * fade))
    return edge


def _turned(px: np.ndarray, degrees: float) -> np.ndarray:
    turn = math.radians(degrees)
    h, w = px.shape[:2]
    width, height = (math.ceil(abs(a * math.cos(turn)) + abs(b * math.sin(turn))) for a, b in ((w, h), (h, w)))
    c, s = math.cos(turn), math.sin(turn)
    back = np.array([[c, -s, w / 2 - c * width / 2 + s * height / 2], [s, c, h / 2 - s * width / 2 - c * height / 2], [0, 0, 1]])
    return warped(px, back, 0, 0, max(1, width), max(1, height))


def along(points: list, gap: float) -> list:
    out, left = [tuple(points[0])], gap
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        length = math.hypot(x1 - x0, y1 - y0)
        at = left
        while at <= length:
            t = at / length
            out.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
            at += gap
        left = at - length
    return out


def stroke_cover(shape: tuple, points: list, dab: np.ndarray, gap: float, whole_texels: bool = False, builds: bool = False, chance=None) -> np.ndarray:
    out = np.zeros(shape if dab.ndim == 2 else (*shape, 4), np.float32)
    h, w = dab.shape[:2]
    for x, y in along(points, max(0.5, gap)):
        if chance is not None:
            x, y = x + chance(), y + chance()
        left, top = int(round(x - w / 2)) if w % 2 == 0 else int(math.floor(x)) - w // 2, int(round(y - h / 2)) if h % 2 == 0 else int(math.floor(y)) - h // 2
        x0, y0, x1, y1 = max(0, left), max(0, top), min(shape[1], left + w), min(shape[0], top + h)
        if x1 <= x0 or y1 <= y0:
            continue
        part, here = dab[y0 - top:y1 - top, x0 - left:x1 - left], out[y0:y1, x0:x1]
        if dab.ndim == 3:
            a = part[..., 3:]
            total = a + here[..., 3:] * (1 - a)
            here[..., :3] = (part[..., :3] * a + here[..., :3] * here[..., 3:] * (1 - a)) / np.maximum(total, 1e-6)
            here[..., 3:] = total
        elif builds:
            here += part * (1 - here)
        else:
            np.maximum(here, part, out=here)
    return (out >= 0.5).astype(np.float32) if whole_texels and dab.ndim == 2 else out


def stroked(path: QPainterPath, width: float, cap: str = "butt", join: str = "miter", miter: float = 10.0, dashes: Optional[list] = None) -> QPainterPath:
    pen = QPainterPathStroker()
    pen.setWidth(max(0.01, width))
    pen.setCapStyle({"round": Qt.PenCapStyle.RoundCap, "square": Qt.PenCapStyle.SquareCap}.get(cap, Qt.PenCapStyle.FlatCap))
    pen.setJoinStyle({"round": Qt.PenJoinStyle.RoundJoin, "bevel": Qt.PenJoinStyle.BevelJoin}.get(join, Qt.PenJoinStyle.MiterJoin))
    pen.setMiterLimit(miter)
    if dashes:
        pen.setDashPattern(dashes)
    return pen.createStroke(path)


def flat_points(path: QPainterPath) -> list:
    return [[(p.x(), p.y()) for p in polygon] for polygon in path.toSubpathPolygons()]


def gradient(colors: Callable, form: str, start: tuple, end: tuple, x0: int, width: int, repeat: str = "none", reverse: bool = False, offset: float = 0.0) -> Callable:
    (ax, ay), (bx, by) = start, end
    dx, dy = bx - ax, by - ay
    far = max(1e-9, dx * dx + dy * dy)

    def made(rows):
        y = np.arange(rows.start or 0, rows.stop, dtype=np.float32)[:, None] + 0.5 - ay
        x = np.arange(x0, x0 + width, dtype=np.float32)[None] + 0.5 - ax
        t, across = (x * dx + y * dy) / far, (y * dx - x * dy) / far
        if form == "bilinear":
            t = np.abs(t)
        elif form == "radial":
            t = np.hypot(t, across)
        elif form == "square":
            t = np.maximum(np.abs(x), np.abs(y)) / max(1e-6, max(abs(dx), abs(dy)))
        elif form == "diamond":
            t = np.abs(t) + np.abs(across)
        elif form == "conical":
            t = np.abs(np.arctan2(across, t)) / math.pi
        elif form == "angle":
            t = np.arctan2(across, t) / (2 * math.pi) % 1
        elif form in ("spiral", "spiral_back"):
            turn = np.arctan2(across, t) / (2 * math.pi)
            t = (np.hypot(t, across) + (turn if form == "spiral_back" else -turn)) % 1
        t = np.broadcast_to(t, (y.shape[0], x.shape[1]))
        if offset:
            t = np.where(t < offset, 0, (t - offset) / max(1e-6, 1 - offset))
        t = t % 1 if repeat == "wrap" else 1 - np.abs(t % 2 - 1) if repeat == "mirror" else np.clip(t, 0, 1)
        return colors(1 - t if reverse else t)
    return made


def between(stops: list) -> Callable:
    at = [s[0] for s in stops]
    planes = [[s[1][i] for s in stops] for i in range(4)]
    return lambda t: np.stack([np.interp(t, at, plane) for plane in planes], -1).astype(np.float32)


_STYLES = (("semi-bold", 600), ("semibold", 600), ("demi-bold", 600), ("extra-bold", 800), ("extrabold", 800), ("ultra-bold", 800), ("bold", 700), ("heavy", 900),
           ("black", 900), ("medium", 500), ("semi-light", 350), ("extra-light", 200), ("light", 300), ("thin", 100), ("regular", 400), ("normal", 400), ("book", 400))


def font_of(name: str, size: float, **how) -> QFont:
    families = {f.casefold(): f for f in QFontDatabase.families()}
    text, weight, italic = str(name or "").strip().strip("@"), 400, False
    wanted = {"sans": "", "sans-serif": "", "sans serif": "", "serif": "times new roman", "monospace": "courier new"}
    plain = text.replace(",", " ").split("#")[0].strip()
    if plain.casefold() not in families:
        plain = plain.replace("-", " ") if " " not in plain else plain
        words = [w for w in (plain.removesuffix("PSMT").removesuffix("MT")).split()]
        while words:
            last = words[-1].casefold()
            both = [n for n in ("bolditalic", "boldoblique") if last == n]
            if last in ("italic", "oblique", "it") or both:
                italic, weight = True, 700 if both else weight
            elif (found := dict(_STYLES).get(last)) is not None:
                weight = found
            elif last not in ("condensed", "semi-condensed", "roman") or len(words) == 1:
                break
            words.pop()
        plain = " ".join(words)
    low = plain.casefold()
    low = wanted.get(low, low)
    family = families.get(low) or next((f for n, f in families.items() if n.replace(" ", "") == low.replace(" ", "")), "") if low else ""
    font = QFont(family) if family else QFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family())
    font.setWeight(QFont.Weight(how.get("weight") or weight) if (how.get("weight") or weight) in {w.value for w in QFont.Weight} else QFont.Weight.Normal)
    if how.get("bold"):
        font.setBold(True)
    font.setItalic(bool(italic or how.get("italic")))
    font.setPixelSize(256)
    font.setStyleStrategy(QFont.StyleStrategy.ForceOutline)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


def text_outline(text: dict) -> tuple:
    font, size = font_of(text.get("font", ""), 0, bold=text.get("bold"), italic=text.get("italic")), max(0.5, float(text["size"]))
    scale = size / 256
    if text.get("spacing"):
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, text["spacing"] / scale)
    font.setUnderline(bool(text.get("underline")))
    font.setStrikeOut(bool(text.get("strikeout")))
    metrics = QFontMetricsF(font)
    lines = []
    for line in str(text["text"]).replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        box = text.get("box")
        if not box:
            lines.append(line)
            continue
        now = ""
        for word in line.split(" "):
            longer = f"{now} {word}" if now else word
            if now and metrics.horizontalAdvance(longer) * scale > box[0]:
                lines.append(now)
                now = word
            else:
                now = longer
        lines.append(now)
    widths = [metrics.horizontalAdvance(line) for line in lines]
    wide = text["box"][0] / scale if text.get("box") else max(widths, default=0)
    step = text["leading"] / scale if text.get("leading") else metrics.lineSpacing() + text.get("line_spacing", 0) / scale
    path = QPainterPath()
    for i, (line, width) in enumerate(zip(lines, widths)):
        x = {"center": (wide - width) / 2, "right": wide - width}.get(text.get("align", "left"), 0.0) + (text.get("indent", 0) / scale if not i else 0)
        path.addText(QPointF(x, metrics.ascent() + i * step), font, line)
    high = text["box"][1] / scale if text.get("box") else metrics.ascent() + metrics.descent() + (len(lines) - 1) * step
    return QTransform.fromScale(scale, scale).map(path), wide * scale, high * scale, metrics.ascent() * scale


def text_place(text: dict, width: float, ascent: float) -> QTransform:
    across = {"center": width / 2, "right": width}.get(text.get("align", "left"), 0.0)
    return QTransform.fromTranslate(-across, -ascent) * QTransform(*text["base"])


def draw_text(layer: Layer) -> None:
    text = layer.text
    path, width, height, _ascent = text_outline(text)
    if text.get("base"):
        path = text_place(text, width, _ascent).map(path)
        box = path.boundingRect() if not path.isEmpty() else QRectF(0, 0, 1, 1)
    else:
        box = QRectF(0, 0, width, height).united(path.boundingRect()) if not path.isEmpty() else QRectF(0, 0, max(1, width), max(1, height))
    left, top = math.floor(box.left() + 1e-6), math.floor(box.top() + 1e-6)
    wide, high = _checked(min(MAX_SIDE, max(1, math.ceil(box.right() - left))), min(MAX_SIDE, max(1, math.ceil(box.bottom() - top))))
    image = QImage(wide, high, QImage.Format.Format_Grayscale8)
    image.fill(0)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, text.get("smooth", True))
    painter.translate(-left, -top)
    painter.fillPath(path, Qt.GlobalColor.white)
    painter.end()
    cover = np.frombuffer(image.constBits(), np.uint8).reshape(high, image.bytesPerLine())[:, :wide]
    layer.px = np.empty((high, wide, 4), layer.image.kind)
    layer.px[..., :3] = whole(np.asarray(text["color"][:3], np.float32), layer.px.dtype)
    layer.px[..., 3] = depth.with_bits(cover.copy(), layer.image.bits)
    old = text.get("shift", (0, 0))
    text["shift"] = left, top
    layer.x, layer.y = layer.x + left - old[0], layer.y + top - old[1]
    layer.touched()
    text["sum"] = zlib.crc32(layer.px)
