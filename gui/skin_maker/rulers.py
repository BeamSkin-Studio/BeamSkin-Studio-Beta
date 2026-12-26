from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QGridLayout, QWidget

from gui.skin_maker.kit import COLORS, L, sound

_NEAR = 8
WIDE = 20


class Aids:
    KEYS = ("rulers", "grid", "guides", "snap", "extras")

    def __init__(self, canvas):
        self.canvas = canvas
        self.rulers, self.grid, self.guides, self.snap, self.extras, self.step = False, False, True, True, True, 64
        self.held = None
        self._others = None

    def take(self, kept: dict) -> None:
        for key in self.KEYS:
            if isinstance(kept.get(key), bool):
                setattr(self, key, kept[key])
        if isinstance(kept.get("step"), int) and 2 <= kept["step"] <= 4096:
            self.step = kept["step"]

    def kept(self) -> dict:
        return {"step": self.step, **{key: getattr(self, key) for key in self.KEYS}}

    def _pixel_grid(self) -> bool:
        return self.canvas.session.profile.pixel_grid

    def _caught(self, axis: str, values) -> float:
        canvas, document = self.canvas, self.canvas.document
        if document is None or not self.snap:
            return 0.0
        side = document.width if axis == "x" else document.height
        lines = [0, side / 2, side]
        if self.guides and self.extras:
            lines += [at for one, at in document.guides if one == axis]
        best = _NEAR / canvas.scale
        found = 0.0
        for value in values:
            near = list(lines)
            if self.grid and self.extras and not self._pixel_grid():
                near.append(round(value / self.step) * self.step)
            for line in near:
                if abs(line - value) < best:
                    best, found = abs(line - value), line - value
        return found

    def point(self, at: QPointF) -> QPointF:
        return QPointF(at.x() + self._caught("x", (at.x(),)), at.y() + self._caught("y", (at.y(),)))

    def box(self, box: QRectF) -> QPointF:
        return QPointF(self._caught("x", (box.left(), box.center().x(), box.right())),
                       self._caught("y", (box.top(), box.center().y(), box.bottom())))

    def guide_at(self, spot: QPointF):
        document = self.canvas.document
        if document is None or not (self.guides and self.extras):
            return None
        at = self.canvas.to_picture(spot)
        for one in document.guides:
            if abs((at.x() if one[0] == "x" else at.y()) - one[1]) * self.canvas.scale < 4:
                return one
        return None

    def grab(self, guide, new: bool = False) -> None:
        document = self.canvas.document
        self.held, self._others = guide, list(document.guides)
        if not new:
            self._others.remove(guide)
        self.guides = self.extras = True

    def drag(self, spot: QPointF) -> None:
        at, axis = self.canvas.to_picture(spot), self.held[0]
        where = at.x() if axis == "x" else at.y()
        self.held = (axis, float(round(where + (self._caught(axis, (where,)) if self.grid else 0))))
        self.canvas.update()

    def drop(self) -> None:
        document, (axis, where), others = self.canvas.document, self.held, self._others
        self.held = self._others = None
        inside = 0 <= where <= (document.width if axis == "x" else document.height)
        document.set_guides(others + [(axis, where)] if inside else others, L("Guides"))
        self.canvas.update()

    def paint(self, p: QPainter) -> None:
        canvas, document = self.canvas, self.canvas.document
        if document is None or not self.extras:
            return
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        box = canvas.to_screen_rect(QRectF(document.rect)).intersected(QRectF(canvas.rect()))
        if self.grid and not box.isEmpty():
            step = 1 if self._pixel_grid() else self.step
            while step * canvas.scale < 7 and not self._pixel_grid():
                step *= 2
            if step * canvas.scale >= 4:
                a, b = canvas.to_picture(box.topLeft()), canvas.to_picture(box.bottomRight())
                for color, shift in ((QColor(0, 0, 0, 70), 0), (QColor(255, 255, 255, 70), 1)):
                    p.setPen(QPen(color, 1))
                    for i in range(math.ceil(a.x() / step), math.floor(b.x() / step) + 1):
                        x = canvas.to_screen(QPointF(i * step, 0)).x() + shift
                        p.drawLine(QPointF(x, box.top()), QPointF(x, box.bottom()))
                    for i in range(math.ceil(a.y() / step), math.floor(b.y() / step) + 1):
                        y = canvas.to_screen(QPointF(0, i * step)).y() + shift
                        p.drawLine(QPointF(box.left(), y), QPointF(box.right(), y))
        if self.guides:
            p.setPen(QPen(QColor("#16c8d8"), 1))
            for axis, where in [*(document.guides if self.held is None else self._others), *([self.held] if self.held else [])]:
                spot = canvas.to_screen(QPointF(where, where))
                if axis == "x":
                    p.drawLine(QPointF(spot.x(), 0), QPointF(spot.x(), canvas.height()))
                else:
                    p.drawLine(QPointF(0, spot.y()), QPointF(canvas.width(), spot.y()))
        p.restore()


@sound
class Ruler(QWidget):

    def __init__(self, canvas, across: bool):
        super().__init__()
        self.canvas, self.across = canvas, across
        self.setFixedHeight(WIDE) if across else self.setFixedWidth(WIDE)
        self.setCursor(Qt.CursorShape.SplitVCursor if across else Qt.CursorShape.SplitHCursor)
        self.setToolTip(L("Drag a guide from here onto the picture"))
        canvas.zoomed.connect(self.update)
        canvas.moved.connect(lambda _at: self.update())

    def paintEvent(self, _event):
        canvas = self.canvas
        with QPainter(self) as p:
            p.fillRect(self.rect(), QColor(COLORS["topbar_bg"]))
            if canvas.document is None:
                return
            step = next((s * 10 ** e for e in range(0, 6) for s in (1, 2, 5) if s * 10 ** e * canvas.scale >= 48), 100000)
            length = self.width() if self.across else self.height()
            begin = canvas.origin.x() if self.across else canvas.origin.y()
            font = p.font()
            font.setPixelSize(9)
            p.setFont(font)
            small = step / 10 if step * canvas.scale >= 80 and step >= 10 else step / 5 if step >= 5 else step / 2 if step == 2 else step
            i = math.floor(begin / small)
            while (i * small - begin) * canvas.scale < length:
                at = (i * small - begin) * canvas.scale
                full = abs(i * small / step - round(i * small / step)) < 1e-6
                p.setPen(QPen(QColor(COLORS["text_secondary"] if full else COLORS["text_muted"]), 1))
                far = 0 if full else WIDE - 5
                p.drawLine(QPointF(at, far), QPointF(at, WIDE)) if self.across else p.drawLine(QPointF(far, at), QPointF(WIDE, at))
                if full:
                    text = str(round(i * small))
                    if self.across:
                        p.drawText(QPointF(at + 3, 9), text)
                    else:
                        p.save()
                        p.translate(9, at + 3)
                        p.rotate(90)
                        p.drawText(QPointF(0, 0), text)
                        p.restore()
                i += 1
            if canvas.pointer is not None:
                at = canvas.pointer.x() if self.across else canvas.pointer.y()
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(COLORS["accent"]))
                tip = [QPointF(at, WIDE), QPointF(at - 4, WIDE - 6), QPointF(at + 4, WIDE - 6)]
                p.drawPolygon(QPolygonF(tip if self.across else [QPointF(q.y(), q.x()) for q in tip]))

    def _spot(self, event) -> QPointF:
        return QPointF(self.canvas.mapFromGlobal(event.globalPosition()))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.canvas.document is not None and not self.canvas.only_view:
            self.canvas.aids.grab(("y" if self.across else "x", -1.0), True)

    def mouseMoveEvent(self, event):
        if self.canvas.aids.held is not None:
            self.canvas.aids.drag(self._spot(event))

    def mouseReleaseEvent(self, _event):
        if self.canvas.aids.held is not None:
            self.canvas.aids.drop()


class Framed(QWidget):

    def __init__(self, canvas):
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(0)
        self.corner = QWidget()
        self.corner.setFixedSize(WIDE, WIDE)
        self.parts = (self.corner, Ruler(canvas, True), Ruler(canvas, False))
        grid.addWidget(self.parts[0], 0, 0)
        grid.addWidget(self.parts[1], 0, 1)
        grid.addWidget(self.parts[2], 1, 0)
        grid.addWidget(canvas, 1, 1)
        self.show_rulers(False)

    def show_rulers(self, on: bool) -> None:
        for part in self.parts:
            part.setVisible(on)
