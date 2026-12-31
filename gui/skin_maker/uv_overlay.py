from __future__ import annotations

import math
from typing import Optional

import numpy as np
from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from core.skin_maker import fast
from core.skin_maker.islands import Panels, Spread, drawn_fill, drawn_lines
from core.skin_maker.tiles import Surface, image_of

_COARSE = 1.4
_WHOLE = 4096


class Template:

    def __init__(self, picture: Surface, panels: Optional[Panels] = None, edges=None):
        self.picture, self.panels, self.edges = picture, panels, edges or panels
        if panels is not None:
            self._faces = Spread(panels.uv)
            self._lines = [Spread(lines.reshape(-1, 2, 2)) for lines in panels.lines()]
        self.width, self.height = picture.width, picture.height
        self.fill = self._found_fill() if panels is not None else 0
        self._whole: dict = {}
        self._view: tuple = ((), None)

    def _found_fill(self) -> int:
        level = max(0, math.ceil(math.log2(max(self.width, self.height) / 2048)))
        width, height = self.picture.size_at(level)
        alpha = self.picture.read(QRect(0, 0, width, height), level)[..., 3]
        count = np.bincount(alpha[alpha > 8], minlength=256)
        most = int(count[:200].argmax())
        return most if count[max(0, most - 2):most + 3].sum() > 0.3 * max(1, count.sum()) else 0

    @staticmethod
    def _tinted(texels: np.ndarray, color: str) -> np.ndarray:
        if not color:
            return texels
        c, alpha = QColor("#ffffff" if color == "contrast" else color), texels[..., 3].astype(np.uint16)
        made = np.empty(texels.shape, np.uint8)
        for i, value in enumerate((c.blue(), c.green(), c.red(), 255)):
            made[..., i] = alpha * value // 255
        return made

    def _region(self, level: int, area: QRect, color: str) -> tuple:
        width, height = self.picture.size_at(level)
        if max(width, height) > _WHOLE:
            area = area.intersected(QRect(0, 0, width, height))
            return self._tinted(self.picture.read(area, level), color), area
        if (level, color) not in self._whole:
            self._whole = {k: v for k, v in self._whole.items() if k[1] == color}
            self._whole[(level, color)] = self._tinted(self.picture.read(QRect(0, 0, width, height), level), color)
        return self._whole[(level, color)], QRect(0, 0, width, height)

    def draw(self, p: QPainter, box: QRectF, screen: QRect, ratio: float, color: str) -> None:
        area = QRectF(screen).intersected(box)
        if area.isEmpty():
            return
        sharp = box.width() * ratio / self.width
        if self.panels is not None and sharp > _COARSE:
            p.drawImage(screen.topLeft(), self._drawn(box, screen, ratio, color))
            return
        level = self._level(sharp)
        texels, place = self._cut(level, box, area, color)
        self._put(p, texels, place, box, level, sharp < 2)

    def show(self, screen: np.ndarray, areas: list, size: QRect, box: QRectF, ratio: float, color: str, opacity: float) -> None:
        area = QRectF(size).intersected(box)
        if area.isEmpty():
            return
        sharp = box.width() * ratio / self.width
        frame = box.left() * ratio, box.top() * ratio, box.right() * ratio, box.bottom() * ratio
        if self.panels is not None and sharp > _COARSE:
            image = self._drawn(box, size, ratio, color)
            texels = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)
            at, step, smooth = (0.0, 0.0), 1.0, False
        else:
            level = self._level(sharp)
            texels, place = self._cut(level, box, area, color)
            width, height = self.picture.size_at(level)
            step, smooth = (width / (box.width() * ratio), height / (box.height() * ratio)), sharp < 2
            at = -frame[0] * step[0] - place.left(), -frame[1] * step[1] - place.top()
        for part in areas:
            fast.show(screen, part, texels, at, step, frame, smooth, None, color == "contrast", opacity)

    def _level(self, sharp: float) -> int:
        level = max(0, math.floor(-math.log2(max(sharp, 1e-6)) + 0.3))
        while level and max(self.picture.size_at(level)) < 256:
            level -= 1
        return level

    def _cut(self, level: int, box: QRectF, area: QRectF, color: str) -> tuple:
        width, height = self.picture.size_at(level)
        sx, sy = width / box.width(), height / box.height()
        wanted = QRectF((area.left() - box.left()) * sx, (area.top() - box.top()) * sy, area.width() * sx, area.height() * sy)
        return self._region(level, wanted.toAlignedRect().adjusted(-2, -2, 2, 2), color)

    def _put(self, p: QPainter, texels: np.ndarray, place: QRect, box: QRectF, level: int, smooth: bool) -> None:
        width, height = self.picture.size_at(level)
        sx, sy = box.width() / width, box.height() / height
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, smooth)
        p.drawImage(QRectF(box.left() + place.left() * sx, box.top() + place.top() * sy, place.width() * sx, place.height() * sy),
                    image_of(np.ascontiguousarray(texels)))

    def _drawn(self, box: QRectF, screen: QRect, ratio: float, color: str) -> QImage:
        key = (box.x(), box.y(), box.width(), box.height(), screen.width(), screen.height(), ratio, color)
        if self._view[0] == key:
            return self._view[1]
        size = (math.ceil(screen.height() * ratio), math.ceil(screen.width() * ratio))
        matrix = (box.width() * ratio, box.height() * ratio, -(box.x() - screen.x()) * ratio, -(box.y() - screen.y()) * ratio)
        outline, inner = (lines.seen(matrix, size).reshape(-1, 4) for lines in self._lines)
        alpha = np.zeros(size, np.uint8)
        if self.fill:
            alpha[drawn_fill(self._faces.seen(matrix, size), matrix, size)] = self.fill
        alpha[drawn_lines(inner, matrix, size)] = 170
        edge = drawn_lines(outline, matrix, size)
        if ratio >= 1.5:
            edge[1:] |= edge[:-1]
            edge[:, 1:] |= edge[:, :-1]
        alpha[edge] = 255
        c, value = QColor("#ffffff" if color in ("", "contrast") else color), np.arange(256)
        shades = np.stack([value * v // 255 for v in (c.blue(), c.green(), c.red(), 255)], -1).astype(np.uint8)
        texels = np.ascontiguousarray(shades).view(np.uint32).ravel()[alpha]
        image = image_of(texels.view(np.uint8).reshape(*size, 4)).copy()
        image.setDevicePixelRatio(ratio)
        self._view = (key, image)
        return image


def paint_template(template: Template, p: QPainter, box: QRectF, screen: QRect, ratio: float, color: str, opacity: float) -> None:
    p.save()
    p.setOpacity(opacity)
    if color == "contrast":
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Difference)
    p.setClipRect(box, Qt.ClipOperation.IntersectClip)
    template.draw(p, box, screen, ratio, color)
    p.restore()
