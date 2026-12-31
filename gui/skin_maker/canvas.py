from __future__ import annotations

import math
from time import perf_counter
from typing import Optional

import numpy as np
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QCursor, QImage, QPainter, QPen, QPixmap, QPointingDevice, QRegion,
                           QTransform)
from PySide6.QtWidgets import QApplication, QDockWidget, QWidget

from core.skin_maker import depth, fast
from core.skin_maker.layers import COLOR
from core.skin_maker.tiles import TILE, image_of, painting
from gui.skin_maker import pointers
from gui.skin_maker.kit import COLORS, sound
from gui.skin_maker.rulers import Aids
from gui.skin_maker.session import MIRROR_CAR, MIRROR_HORIZONTAL, MIRROR_VERTICAL, Session
from gui.skin_maker.tool_base import SpotTool
from gui.skin_maker.uv_overlay import Template, paint_template

_BUSY_S = 0.022
_AT_ONCE = 48
_LOW, _HIGH = 1 / 128, 64


def held(modifiers) -> str:
    m = Qt.KeyboardModifier
    return "+".join(name for name, flag in (("ctrl", m.ControlModifier), ("alt", m.AltModifier),
                                            ("shift", m.ShiftModifier)) if modifiers & flag)


def _only(texels: np.ndarray, parts: str) -> None:
    if len(parts) == 1:
        texels[..., :3] = texels[..., {"b": 0, "g": 1, "r": 2}[parts], None]
    else:
        for i, part in enumerate("bgr"):
            if part not in parts:
                texels[..., i] = 0


def _redden(texels: np.ndarray, value, color: tuple = (235, 30, 40), opacity: float = 0.5) -> None:
    if value is not None and np.ndim(value):
        value = depth.as_bytes(value).reshape(value.shape[0], value.shape[1])
    value = 0 if value is None else value if np.ndim(value) else round(value)
    if isinstance(value, int):
        if value == 255:
            return
        value = np.full((1, 1), value, np.uint8)
    cover = ((255 - value.astype(np.uint16)) * 2 // 4)[..., None] if opacity == 0.5 else (
        (255 - value.astype(np.uint16)) * round(opacity * 256) // 256)[..., None]
    red = np.uint16((*color[::-1], 255))
    texels[...] = (texels.astype(np.uint16) * (255 - cover) + red * cover) // 255


@sound
class Canvas(QWidget):
    moved = Signal(object)
    zoomed = Signal()
    menu_asked = Signal(object)

    def __init__(self, session: Session, parent=None):
        super().__init__(parent)
        self.session = session
        session.canvas = self
        self.document = None
        self.scale, self.origin = 1.0, QPointF(0, 0)
        self.template: Optional[Template] = None
        self.template_on, self.template_opacity = True, 0.6
        self.template_top, self.template_color = True, "contrast"
        self._level, self._first, self._view = 0, (0, 0), None
        self._stale: set = set()
        self._base: Optional[QImage] = None
        self._base_dirty = QRegion()
        self._shown_for = None
        self._ants, self._ants_box, self._phase, self._ants_for = None, QRect(), 0, None
        self._pan, self._space, self._tablet = None, False, False
        self._near = None
        self._keys, self._button, self._shown_pointer = "", "", None
        self.pointer: Optional[QPointF] = None
        self.backdrop = QColor(COLORS["app_bg"])
        self.covered = lambda: (0, 0)
        self._fitted = True
        self.only_view = False
        self.marker: Optional[QPointF] = None
        self.aids = Aids(self)
        self.parts = "rgb"
        self._over: list = []
        self._lent, self._red = "", None
        self.setMouseTracking(True)
        self.setTabletTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setMinimumSize(200, 200)
        self._walk = QTimer(self)
        self._walk.setInterval(160)
        self._walk.timeout.connect(self._step_ants)
        square = QPixmap(16, 16)
        square.fill(QColor("#c9c9c9"))
        with QPainter(square) as p:
            p.fillRect(0, 0, 8, 8, QColor("#f4f4f4"))
            p.fillRect(8, 8, 8, 8, QColor("#f4f4f4"))
        self._checks = QBrush(square)
        session.view_changed.connect(self.refresh)
        session.tool_changed.connect(self.update_cursor)
        session.options_changed.connect(lambda *_: self.update())

    def set_document(self, document) -> None:
        if self.document is not None:
            self.document.view_state = (self.scale, QPointF(self.origin), self._fitted)
            for signal, slot in self._links:
                signal.disconnect(slot)
        self.document = document
        self._view = self._ants = self._ants_for = None
        if document is not None:
            self._links = [(document.changed, self._changed), (document.resized, self.fit),
                           (document.selection_changed, self._new_ants), (document.target_changed, self._look_at_mask), (document.kept_changed, self._kept_changed)]
            for signal, slot in self._links:
                signal.connect(slot)
            kept = getattr(document, "view_state", None)
            if kept:
                self.scale, self.origin, self._fitted = kept
            else:
                self.fit()
        self._new_ants()
        self._red = self._shown_red()
        self.parts = "rgb" if document is None else document.parts
        self._over = [] if document is None else [(c.surface, tuple(c.color[:3]), c.opacity) for c in document.channels if c.visible]
        self.refresh()

    def _show_mask_not(self) -> bool:
        return not self.document.show_mask

    def refresh(self) -> None:
        self._view = None
        self._all_dirty()

    def show_parts(self, parts: str) -> None:
        if parts != self.parts:
            self.parts = parts
            self.refresh()

    def _kept_changed(self) -> None:
        over = [(c.surface, tuple(c.color[:3]), c.opacity) for c in self.document.channels if c.visible]
        if over != self._over:
            self._over = over
            self.refresh()
        self.update()

    def _shown_red(self):
        document = self.document
        if document is None:
            return None
        return document.quick or (document.active.mask if document.mask_over and document.on_mask else None)

    def _look_at_mask(self) -> None:
        red = self._shown_red()
        if red is not self._red:
            self._red = red
            self.refresh()

    def _all_dirty(self) -> None:
        self._base_dirty = QRegion(self.rect())
        self.update()

    def _changed(self, area: QRect) -> None:
        if self._view is None:
            self.update()
            return
        size = TILE << self._level
        x0, y0 = self._first
        rows, columns = self._view.shape[0] // TILE, self._view.shape[1] // TILE
        for y in range(max(y0, area.top() // size), min(y0 + rows, area.bottom() // size + 1)):
            for x in range(max(x0, area.left() // size), min(x0 + columns, area.right() // size + 1)):
                self._stale.add((x, y))
        self._mark(area)

    def _mark(self, area: QRect) -> None:
        on_screen = self.to_screen_rect(QRectF(area)).toAlignedRect().adjusted(-2, -2, 2, 2).intersected(self.rect())
        if not on_screen.isEmpty():
            self._base_dirty += on_screen
            self.update(on_screen)

    def to_picture(self, point: QPointF) -> QPointF:
        return QPointF(point.x() / self.scale + self.origin.x(), point.y() / self.scale + self.origin.y())

    def to_screen(self, point: QPointF) -> QPointF:
        return QPointF((point.x() - self.origin.x()) * self.scale, (point.y() - self.origin.y()) * self.scale)

    def to_screen_rect(self, area: QRectF) -> QRectF:
        return QRectF(self.to_screen(area.topLeft()), area.size() * self.scale)

    def screen_transform(self) -> QTransform:
        return QTransform(self.scale, 0, 0, self.scale, -self.origin.x() * self.scale, -self.origin.y() * self.scale)

    def fit(self) -> None:
        document = self.document
        if document is None:
            return
        margin = 24
        left, right = self.covered()
        wide = self.width() - left - right
        self.scale = max(_LOW, min((wide - 2 * margin) / document.width,
                                   (self.height() - 2 * margin) / document.height, 8.0))
        self.origin = QPointF(document.width / 2 - (left + wide / 2) / self.scale,
                              document.height / 2 - self.height() / 2 / self.scale)
        self._fitted = True
        self._viewed()

    def zoom_to(self, scale: float, around: Optional[QPointF] = None) -> None:
        around = around or QPointF(self.width() / 2, self.height() / 2)
        fixed = self.to_picture(around)
        self.scale = max(_LOW, min(_HIGH, scale))
        self.origin = QPointF(fixed.x() - around.x() / self.scale, fixed.y() - around.y() / self.scale)
        self._fitted = False
        self._viewed()

    def zoom_step(self, up: bool, around: Optional[QPointF] = None) -> None:
        steps = [1 / 128, 1 / 64, 1 / 32, 1 / 24, 1 / 16, 1 / 12, 1 / 8, 1 / 6, 0.25, 1 / 3, 0.5, 2 / 3, 1, 1.5, 2, 3, 4, 6, 8,
                 12, 16, 24, 32, 48, 64]
        ratio = self.scale * self.devicePixelRatioF()
        found = (next((s for s in steps if s > ratio * 1.01), steps[-1]) if up else
                 next((s for s in reversed(steps) if s < ratio * 0.99), steps[0]))
        self.zoom_to(found / self.devicePixelRatioF(), around)

    def seen(self) -> QRectF:
        left, right = self.covered()
        area = QRectF(self.to_picture(QPointF(left, 0)), self.to_picture(QPointF(self.width() - right, self.height())))
        there = area.intersected(QRectF(self.document.rect))
        return there if not there.isEmpty() else QRectF(self.document.rect)

    def show_area(self, box: QRectF) -> None:
        left, right = self.covered()
        wide = max(50, self.width() - left - right)
        self.zoom_to(min(wide / max(1, box.width()), self.height() / max(1, box.height())))
        self.origin = QPointF(box.center().x() - (left + wide / 2) / self.scale, box.center().y() - self.height() / 2 / self.scale)
        self._viewed()

    def snapped(self, at: QPointF) -> QPointF:
        return self.aids.point(at)

    def snap_box(self, box: QRectF) -> QPointF:
        return self.aids.box(box)

    def label(self, p: QPainter, at: QPointF, text: str) -> None:
        box = QRectF(p.fontMetrics().boundingRect(text)).adjusted(-6, -3, 6, 3)
        box.moveTopLeft(QPointF(min(at.x() + 8, self.width() - box.width() - 4), min(at.y() + 8, self.height() - box.height() - 4)))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 170))
        p.drawRoundedRect(box, 4, 4)
        p.setPen(QColor(255, 255, 255))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def center_on(self, x: float, y: float, at_least: float = 0) -> None:
        self.scale = max(self.scale, at_least)
        self.origin = QPointF(x - self.width() / 2 / self.scale, y - self.height() / 2 / self.scale)
        self._fitted = False
        self._viewed()

    def scroll(self, dx: float, dy: float) -> None:
        document = self.document
        if document is None:
            return
        x, y = self.origin.x() - dx / self.scale, self.origin.y() - dy / self.scale
        w, h = self.width() / self.scale, self.height() / self.scale
        self.origin = QPointF(min(max(x, -w * 0.9), document.width - w * 0.1),
                              min(max(y, -h * 0.9), document.height - h * 0.1))
        self._fitted = False
        self._viewed()

    def _viewed(self) -> None:
        self._ants_for = None
        self._all_dirty()
        self.zoomed.emit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._base = None
        self.fit() if self._fitted else self._viewed()

    def _level_for(self) -> int:
        sharp = self.scale * self.devicePixelRatioF()
        return min(self.document.levels, max(0, math.floor(-math.log2(max(sharp, 1e-6)) + 1e-6)))

    def _collect(self) -> bool:
        document = self.document
        level = self._level_for()
        size = TILE << level
        a = self.to_picture(QPointF(0, 0))
        b = self.to_picture(QPointF(self.width(), self.height()))
        last_x, last_y = (document.width - 1) // size, (document.height - 1) // size
        x0, y0 = min(last_x, max(0, int(a.x() // size))), min(last_y, max(0, int(a.y() // size)))
        x1, y1 = max(x0, min(last_x, int(b.x() // size))), max(y0, min(last_y, int(b.y() // size)))
        columns, rows = x1 - x0 + 1, y1 - y0 + 1
        if self._view is None or level != self._level or (x0, y0) != self._first or self._view.shape[:2] != (
                rows * TILE, columns * TILE):
            old, old_first, old_level, stale = self._view, self._first, self._level, self._stale
            self._view = np.zeros((rows * TILE, columns * TILE, 4), np.uint8)
            self._first, self._level, self._stale = (x0, y0), level, set()
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    ox, oy = x - old_first[0], y - old_first[1]
                    if (old is not None and old_level == level and 0 <= ox < old.shape[1] // TILE
                            and 0 <= oy < old.shape[0] // TILE and (x, y) not in stale):
                        self._view[(y - y0) * TILE:(y - y0 + 1) * TILE, (x - x0) * TILE:(x - x0 + 1) * TILE] = old[
                            oy * TILE:(oy + 1) * TILE, ox * TILE:(ox + 1) * TILE]
                    else:
                        self._stale.add((x, y))
        started = perf_counter()
        channel = self.session.channel
        middle = self.to_picture(self.pointer or QPointF(self.width() / 2, self.height() / 2)) / size
        waiting = sorted(self._stale, key=lambda k: abs(k[0] + 0.5 - middle.x()) + abs(k[1] + 0.5 - middle.y()))
        at_once, made = (_AT_ONCE if fast.ON else 1), []
        for i, (x, y) in enumerate(waiting):
            if not i % at_once:
                if perf_counter() - started > _BUSY_S:
                    return False
                made = document.tiles(waiting[i:i + at_once], level, channel)
            texels = made[i % at_once]
            part = self._view[(y - y0) * TILE:(y - y0 + 1) * TILE, (x - x0) * TILE:(x - x0 + 1) * TILE]
            part[...] = 0 if texels is None else texels
            if self.parts != "rgb" and channel == COLOR and self._show_mask_not():
                _only(part, self.parts)
            if self._red is not None:
                _redden(part, self._red.value((x, y), level))
            for surface, color, opacity in self._over:
                _redden(part, surface.tile((x, y), level), color, opacity)
            self._stale.discard((x, y))
            self._mark(QRect(x * size, y * size, size, size))
        return True

    def _paint_base(self) -> None:
        ratio = self.devicePixelRatioF()
        size = self.size() * ratio
        if self._base is None or self._base.size() != size:
            self._base = QImage(size, QImage.Format.Format_RGB32)
            self._base.setDevicePixelRatio(ratio)
            self._base_dirty = QRegion(self.rect())
        if self._base_dirty.isEmpty():
            return
        document = self.document
        box = self.to_screen_rect(QRectF(document.rect))
        under = not self.template_top and self.template_on and self.template is not None
        if fast.ON and not under:
            self._show_picture(ratio, box)
        with QPainter(self._base) as p:
            p.setClipRegion(self._base_dirty)
            if not fast.ON or under:
                p.fillRect(self.rect(), self.backdrop)
                p.setBrushOrigin(box.topLeft())
                if self.session.channel == COLOR:
                    p.fillRect(box, self._checks)
                else:
                    p.fillRect(box, QColor("#2b2b2b"))
                if under:
                    self._paint_template(p, box)
                size = TILE << self._level
                area = QRectF(self._first[0] * size, self._first[1] * size, self._view.shape[1] << self._level,
                              self._view.shape[0] << self._level)
                p.save()
                p.setClipRect(box, Qt.ClipOperation.IntersectClip)
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self.scale * ratio < 2 and self.scale * ratio != 1)
                p.drawImage(self.to_screen_rect(area), image_of(self._view))
                p.restore()
            if self.template_top and not fast.ON:
                self._paint_template(p, box)
            if not fast.ON or under:
                p.setPen(QPen(QColor(COLORS["border"]), 1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(box.adjusted(-0.5, -0.5, 0.5, 0.5))
        self._base_dirty = QRegion()

    def _show_picture(self, ratio: float, box: QRectF) -> None:
        base, document, level = self._base, self.document, self._level
        screen = np.frombuffer(base.bits(), np.uint8).reshape(base.height(), base.bytesPerLine())
        sharp, size = self.scale * ratio, 1 << level
        left, top = self._first[0] * TILE, self._first[1] * TILE
        view = self._view[:max(1, -(-document.height // size) - top), :max(1, -(-document.width // size) - left)]
        ground = ((8 * ratio, 0xFFF4F4F4, 0xFFC9C9C9) if self.session.channel == COLOR else (0, 0xFF2B2B2B, 0xFF2B2B2B)) + (self.backdrop.rgb(),)
        areas = [(max(0, math.floor(a.left() * ratio)), max(0, math.floor(a.top() * ratio)), min(base.width(), math.ceil((a.right() + 1) * ratio)),
                  min(base.height(), math.ceil((a.bottom() + 1) * ratio)))
                 for a in (list(self._base_dirty) if self._base_dirty.rectCount() <= 12 else [self._base_dirty.boundingRect()])]
        for area in areas:
            fast.show(screen, area, view, (self.origin.x() / size - left, self.origin.y() / size - top), 1 / (sharp * size),
                      (box.left() * ratio, box.top() * ratio, box.right() * ratio, box.bottom() * ratio), sharp < 2 and sharp != 1, ground)
        if self.template is not None and self.template_on:
            self.template.show(screen, areas, self.rect(), box, ratio, self.template_color, self.template_opacity)
        left, top, right, bottom = (math.ceil(v * ratio - 0.5) for v in (box.left(), box.top(), box.right(), box.bottom()))
        pixels, line = screen[:, :base.width() * 4].view(np.uint32), max(1, round(ratio))
        for x0, y0, x1, y1 in ((left - line, top - line, right + line, top), (left - line, bottom, right + line, bottom + line),
                               (left - line, top, left, bottom), (right, top, right + line, bottom)):
            pixels[max(y0, 0):max(y1, 0), max(x0, 0):max(x1, 0)] = QColor(COLORS["border"]).rgb()

    def _paint_template(self, p: QPainter, box: QRectF) -> None:
        if self.template is None or not self.template_on:
            return
        paint_template(self.template, p, box, self.rect(), self.devicePixelRatioF(), self.template_color, self.template_opacity)

    def _new_ants(self) -> None:
        self._ants_for = None
        self.update()

    def _find_ants(self) -> None:
        document, ratio = self.document, self.devicePixelRatioF()
        key = (self.scale, self.origin.x(), self.origin.y(), self.width(), self.height())
        if self._ants_for == key:
            return
        self._ants_for = key
        self._ants = None
        selection = document.selection if self.aids.extras else None
        (self._walk.start if selection is not None else self._walk.stop)()
        if selection is None:
            return
        level, moving = self._level_for(), document.moving
        place = QRectF(selection.bounds()) if moving is None else moving.mapRect(QRectF(selection.bounds()))
        box = self.to_screen_rect(place).toAlignedRect().adjusted(-2, -2, 2, 2).intersected(self.rect())
        if box.isEmpty():
            return
        w, h = math.ceil(box.width() * ratio), math.ceil(box.height() * ratio)
        if moving is not None:
            area = QRect(selection.bounds().x() >> level, selection.bounds().y() >> level,
                         (selection.bounds().width() >> level) + 2, (selection.bounds().height() >> level) + 2)
            texels = depth.as_bytes(selection.read(area, level))
            made = np.zeros((h, w), np.uint8)
            with painting(made) as p:
                p.setTransform(QTransform.fromTranslate(area.x(), area.y()) * QTransform.fromScale(1 << level, 1 << level) * moving
                               * self.screen_transform() * QTransform.fromTranslate(-box.x(), -box.y()) * QTransform.fromScale(ratio, ratio))
                p.drawImage(0, 0, image_of(texels))
            self._outline(made >= 128, box)
            return
        xs = np.floor(((np.arange(w) + 0.5) / ratio + box.left()) / self.scale + self.origin.x()).astype(int) >> level
        ys = np.floor(((np.arange(h) + 0.5) / ratio + box.top()) / self.scale + self.origin.y()).astype(int) >> level
        area = QRect(QPoint(int(xs[0]), int(ys[0])), QPoint(int(xs[-1]), int(ys[-1])))
        mask = depth.as_bytes(selection.read(area, level))
        mask = mask.reshape(mask.shape[0], mask.shape[1]) >= 128
        self._outline(mask[np.ix_(ys - area.top(), xs - area.left())], box)

    def _outline(self, on: np.ndarray, box: QRect) -> None:
        padded = np.pad(on, 1)
        edge = on & ~(padded[:-2, 1:-1] & padded[2:, 1:-1] & padded[1:-1, :-2] & padded[1:-1, 2:])
        self._ants = (*np.nonzero(edge), on.shape)
        self._ants_box = box

    def _step_ants(self) -> None:
        if self.isVisible() and self._ants is not None:
            self._phase = (self._phase + 1) % 8
            self.update(self._ants_box)

    def _paint_ants(self, p: QPainter) -> None:
        self._find_ants()
        if self._ants is None:
            return
        ys, xs, shape = self._ants
        picture = np.zeros((*shape, 4), np.uint8)
        picture[ys, xs] = np.where((((xs + ys + self._phase) & 7) < 4)[:, None], np.uint8((0, 0, 0, 255)), np.uint8(255))
        image = image_of(picture)
        image.setDevicePixelRatio(self.devicePixelRatioF())
        p.drawImage(self._ants_box.topLeft(), image)

    def paintEvent(self, event):
        if self.document is None:
            with QPainter(self) as p:
                p.fillRect(self.rect(), self.backdrop)
            return
        complete = self._collect()
        self._paint_base()
        with QPainter(self) as p:
            p.drawImage(0, 0, self._base)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            self.aids.paint(p)
            self._paint_mirror(p)
            self._paint_ants(p)
            self._paint_path(p)
            self._paint_marker(p)
            if self.session.tool is not None and not self.only_view:
                self.session.tool.draw(p)
        if not complete:
            QTimer.singleShot(0, self, self.update)

    def set_marker(self, spot: Optional[QPointF]) -> None:
        if spot != self.marker:
            self.marker = spot
            self.update()

    def _paint_path(self, p: QPainter) -> None:
        document = self.document
        if 0 <= document.path_at < len(document.paths):
            shown = self.screen_transform().map(document.paths[document.path_at].path)
            for color, width in ((QColor(0, 0, 0, 120), 2.4), (QColor(COLORS["accent"]) if self.session.profile.look != "gimp" else QColor("#e0b000"), 1.1)):
                p.setPen(QPen(color, width))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(shown)

    def _paint_marker(self, p: QPainter) -> None:
        if self.marker is None:
            return
        c = self.to_screen(self.marker)
        for color, width in ((QColor(0, 0, 0, 160), 3), (QColor(COLORS["accent"]), 1.4)):
            p.setPen(QPen(color, width))
            p.drawEllipse(c, 9, 9)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                p.drawLine(c + QPointF(dx * 5, dy * 5), c + QPointF(dx * 14, dy * 14))

    def _paint_mirror(self, p: QPainter) -> None:
        mirror, document = self.session.mirror, self.document
        if mirror == MIRROR_VERTICAL:
            a, b = QPointF(document.width / 2, 0), QPointF(document.width / 2, document.height)
        elif mirror == MIRROR_HORIZONTAL:
            a, b = QPointF(0, document.height / 2), QPointF(document.width, document.height / 2)
        else:
            if mirror == MIRROR_CAR and self.pointer is not None and self.session.surface is not None and not self._pan:
                at = self.to_picture(self.pointer)
                found = self.session.surface.opposite(at.x() / document.width, at.y() / document.height)
                if found:
                    spot = self.to_screen(QPointF(found[0] * document.width, found[1] * document.height))
                    p.setPen(QPen(QColor(COLORS["accent"]), 1.5))
                    p.drawLine(spot + QPointF(-7, 0), spot + QPointF(7, 0))
                    p.drawLine(spot + QPointF(0, -7), spot + QPointF(0, 7))
            return
        p.setPen(QPen(QColor(COLORS["accent"]), 1.2, Qt.PenStyle.DashLine))
        p.drawLine(self.to_screen(a), self.to_screen(b))

    def _point(self) -> bool:
        name = (pointers.GRAB if self._pan is not None else pointers.HAND if self._space or self.only_view else
                None if self.session.tool is None else pointers.wanted(self.session.tool, self._keys, self._button))
        wanted = name and (name, self.devicePixelRatioF())
        if wanted and wanted != self._shown_pointer:
            self.setCursor(pointers.pointer(*wanted))
        self._shown_pointer = wanted
        return bool(name)

    def update_cursor(self) -> None:
        if self.session.profile.pointers and self._point():
            self.update()
            return
        self._shown_pointer = None
        if self._pan is not None:
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif self._space or self.only_view:
            nearer = "ctrl" in self._keys and self.session.profile.look == "photoshop"
            self.setCursor(QCursor(self.session.tools["zoom"].cursor()) if nearer else Qt.CursorShape.OpenHandCursor)
        elif self.session.tool is not None:
            self.setCursor(QCursor(self.session.tool.cursor()))
        self.update()

    def _tool_event(self, what: str, position: QPointF, button, modifiers, pressure: float = 1.0) -> None:
        tool = self.session.tool
        if tool is None or self.document is None or self.only_view:
            return
        self.session.guarded(getattr(tool, what), self.to_picture(position), button, held(modifiers), pressure)
        if what != "move":
            self.session.tell_open()
            self._button = "" if what == "release" else {Qt.MouseButton.LeftButton: "left", Qt.MouseButton.RightButton: "right"}.get(button, "")
        self._keys = held(modifiers)
        if self.session.profile.pointers:
            self._point()
        elif what == "move" and isinstance(tool, SpotTool):
            self.setCursor(QCursor(tool.cursor()))

    def mousePressEvent(self, event):
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        if self._tablet:
            return
        if (self._space and event.button() == Qt.MouseButton.LeftButton and "ctrl" in held(event.modifiers())
                and self.session.profile.look == "photoshop" and self.document is not None):
            self._near = self.session.tools["zoom"]
            self._near.press(self.to_picture(event.position()), event.button(), "alt" if "alt" in held(event.modifiers()) else "", 1.0)
            return
        if event.button() == Qt.MouseButton.MiddleButton or (self._space or self.only_view) and event.button() == Qt.MouseButton.LeftButton:
            self._pan = event.position()
            self.update_cursor()
            return
        tool, keys = self.session.tool, held(event.modifiers())
        left = event.button() == Qt.MouseButton.LeftButton and self.document is not None and not self.only_view
        if left and tool.name == "move" and not tool.pending() and self.aids.guide_at(event.position()) is not None:
            self.aids.grab(self.aids.guide_at(event.position()))
            return
        mouse = self.session.profile.mouse
        if left and mouse.move_key and tool.lends and not tool.is_busy() and keys in (
                mouse.move_key, "+".join(k for k in ("ctrl", "alt", "shift") if k in (mouse.move_key, mouse.copy))):
            self._lent = tool.name
            self.session.guarded(self.session.use_tool, "move")
            tool = self.session.tool
            if tool.name == "move":
                self.session.guarded(tool.press, self.to_picture(event.position()), event.button(), keys.replace(mouse.move_key, "").strip("+"), 1.0)
            return
        if (event.button() == Qt.MouseButton.RightButton and self.document is not None and tool.menu and not self.only_view
                and self.session.profile.mouse.right_button == "menu" and not held(event.modifiers()) and not tool.is_busy()):
            self.menu_asked.emit(event.position())
            return
        self._tool_event("press", event.position(), event.button(), event.modifiers())
        self.update()

    def mouseMoveEvent(self, event):
        if not self._tablet:
            self._go_to(event.position(), event.buttons(), event.modifiers(), 1.0)

    def _go_to(self, position, buttons, modifiers, pressure):
        old, self.pointer = self.pointer, position
        if self._near is not None:
            self._near.move(self.to_picture(position), buttons, "", 1.0)
            self.update()
            return
        if self._pan is not None:
            step = position - self._pan
            self._pan = position
            self.scroll(step.x(), step.y())
            return
        if self.aids.held is not None:
            self.aids.drag(position)
            return
        tool = self.session.tool
        both = self.session.profile.mouse.right_button == "second" and buttons & Qt.MouseButton.LeftButton and (
            buttons & Qt.MouseButton.RightButton)
        if (self._space or both) and old is not None and tool is not None and hasattr(tool, "slide") and tool.is_busy():
            tool.slide((position - old) / self.scale)
            self.update()
            return
        if self._lent:
            modifiers &= ~Qt.KeyboardModifier.ControlModifier
        self._tool_event("move", position, buttons, modifiers, pressure)
        self.moved.emit(self.to_picture(position))
        tool = self.session.tool
        reach = tool.reach() if tool is not None else None
        if reach is None or self.session.mirror == MIRROR_CAR:
            self.update()
        else:
            for spot in (old, position):
                if spot is not None:
                    self.update(QRectF(spot.x() - reach, spot.y() - reach, 2 * reach, 2 * reach).toAlignedRect())

    def mouseReleaseEvent(self, event):
        if self._near is not None:
            tool, self._near = self._near, None
            tool.release(self.to_picture(event.position()), event.button(), "", 1.0)
            self.update_cursor()
            return
        if self._pan is not None:
            self._pan = None
            self.update_cursor()
            return
        if self.aids.held is not None:
            self.session.guarded(self.aids.drop)
            return
        if self._lent:
            name, self._lent = self._lent, ""
            self._tool_event("release", event.position(), event.button(), event.modifiers())
            self.session.guarded(self.session.use_tool, name)
            self.update()
            return
        if not self._tablet:
            self._tool_event("release", event.position(), event.button(), event.modifiers())
            self.update()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self._space:
            self._tool_event("double_click", event.position(), event.button(), event.modifiers())
            self.update()

    def tabletEvent(self, event):
        if self._space or self.only_view or self._pan is not None or event.button() == Qt.MouseButton.MiddleButton:
            event.ignore()
            return
        kind = event.type()
        eraser = event.pointerType() == QPointingDevice.PointerType.Eraser
        if kind == QEvent.Type.TabletPress:
            self._tablet = True
            self.setFocus()
            if eraser and "eraser" in self.session.tools and self.session.tool.name != "eraser":
                self._before_eraser = self.session.tool.name
                self.session.use_tool("eraser")
            self._tool_event("press", event.position(), event.button(), event.modifiers(), event.pressure())
        elif kind == QEvent.Type.TabletMove:
            self._go_to(event.position(), event.buttons(), event.modifiers(), event.pressure())
        elif kind == QEvent.Type.TabletRelease:
            self._tool_event("release", event.position(), event.button(), event.modifiers(), event.pressure())
            QTimer.singleShot(50, self, self._pen_up)
            if getattr(self, "_before_eraser", ""):
                self.session.use_tool(self._before_eraser)
                self._before_eraser = ""
        self.update()
        event.accept()

    def _pen_up(self) -> None:
        self._tablet = False

    def enterEvent(self, event):
        window, active = self.window(), QApplication.activeWindow()
        if isinstance(active, QDockWidget) and active.parentWidget() is window:
            window.activateWindow()
            self.setFocus()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.pointer = None
        self.moved.emit(None)
        self.update()

    def wheelEvent(self, event):
        mouse = self.session.profile.mouse
        turn = event.angleDelta()
        step = turn.y() or turn.x()
        keys = held(event.modifiers())
        if keys == mouse.zoom:
            self.zoom_to(self.scale * 1.2 ** (step / 120), event.position())
        elif keys == mouse.sideways:
            self.scroll(step * 0.6, 0)
        elif not event.pixelDelta().isNull():
            self.scroll(event.pixelDelta().x(), event.pixelDelta().y())
        else:
            self.scroll(turn.x() * 0.6, turn.y() * 0.6)
        event.accept()

    def _hold(self, event, down: bool) -> None:
        now, one = event.modifiers(), {Qt.Key.Key_Control: Qt.KeyboardModifier.ControlModifier, Qt.Key.Key_Alt: Qt.KeyboardModifier.AltModifier,
                                       Qt.Key.Key_Shift: Qt.KeyboardModifier.ShiftModifier}.get(event.key())
        if one is not None:
            now = now | one if down else now & ~one
        self._keys = held(now)

    def keyPressEvent(self, event):
        self._hold(event, True)
        if event.key() == Qt.Key.Key_Space:
            if not event.isAutoRepeat():
                self._space = True
                self.update_cursor()
            return
        if self._space and event.key() == Qt.Key.Key_Control:
            self.update_cursor()
        tool = self.session.tool
        if tool is not None and self.document is not None and not self.only_view and self.session.guarded(
                tool.key, event.key(), held(event.modifiers())):
            self.session.tell_open()
            self.update()
            return
        number = (event.nativeVirtualKey() or event.key()) - 0x30
        if self.session.profile.mouse.numbers and 0 <= number <= 9 and held(event.modifiers()) in ("", "shift") and (
                self.document is not None and not self.only_view):
            self.session.guarded(self.session.digit, number, bool(held(event.modifiers())))
            return
        if event.key() in (Qt.Key.Key_Alt, Qt.Key.Key_Control, Qt.Key.Key_Shift):
            self.update_cursor()
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        self._hold(event, False)
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space = False
        self.update_cursor()
        super().keyReleaseEvent(event)

    def focusOutEvent(self, event):
        self._space, self._keys = False, ""
        if self.session.profile.pointers:
            self._point()
        super().focusOutEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and not self.only_view:
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            event.acceptProposedAction()
            self.window().open_dropped(paths)
