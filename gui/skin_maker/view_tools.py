from __future__ import annotations

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath

from gui.skin_maker.tool_base import LEFT, RIGHT, Setting, Tool, knob, painted, squared


class Pan(Tool):
    name, label = "pan", "Hand"
    help = "Drag to move the view, double-click to see all of it. The space bar does the same with every tool."
    lends = False
    _at = None

    def press(self, at, button, keys, pressure):
        self._at = self.canvas.to_screen(at)

    def move(self, at, buttons, keys, pressure):
        if self._at is not None:
            now = self.canvas.to_screen(at)
            step, self._at = now - self._at, now
            self.canvas.scroll(step.x(), step.y())

    def release(self, at, button, keys, pressure):
        self._at = None

    def double_click(self, at, button, keys, pressure):
        self.canvas.fit()

    def cursor(self):
        return Qt.CursorShape.OpenHandCursor


class Zoom(Tool):
    name, label, menu, lends = "zoom", "Zoom", False, False
    help = "Click to zoom in, Alt or right-click to zoom out. Drag a frame to fill the view with it."
    looks = {"photoshop": (Setting("scrub", "Scrubby zoom", True, "bool"),)}
    start = _pulled = None

    def press(self, at, button, keys, pressure):
        if self.session.profile.id in self.looks and self.value("scrub") and button == LEFT:
            self._pulled = [self.canvas.to_screen(at), self.canvas.scale, False, keys != "alt"]
        elif button == RIGHT or keys == "alt":
            self.canvas.zoom_step(False, self.canvas.to_screen(at))
        elif button == LEFT:
            self.start = self.end = QPointF(at)

    def move(self, at, buttons, keys, pressure):
        if self._pulled is not None:
            spot, scale, far, _nearer = self._pulled
            way = self.canvas.to_screen(at).x() - spot.x()
            if far or abs(way) > 3:
                self._pulled[2] = True
                self.canvas.zoom_to(scale * 2 ** (way / 120), spot)
        elif self.start is not None:
            self.end = QPointF(at)

    def release(self, at, button, keys, pressure):
        if self._pulled is not None:
            (spot, _scale, far, nearer), self._pulled = self._pulled, None
            if not far:
                self.canvas.zoom_step(nearer, spot)
            return
        if self.start is None:
            return
        box, self.start = QRectF(self.start, self.end).normalized(), None
        if max(box.width(), box.height()) * self.canvas.scale < 6:
            self.canvas.zoom_step(True, self.canvas.to_screen(at))
        else:
            self.canvas.show_area(box)

    def draw(self, p):
        if self.start is not None:
            path = QPainterPath()
            path.addRect(self.canvas.to_screen_rect(QRectF(self.start, self.end).normalized()))
            painted(p, path, True)


class Crop(Tool):
    name, label = "crop", "Crop"
    settings = (Setting("ratio", "Proportions", "free", "choice", choices=(("free", "Free"), ("same", "Like the picture"), ("1:1", "1 : 1"), ("2:1", "2 : 1"), ("1:2", "1 : 2"))),)
    help = "Drag a frame around what should stay, then press Enter. Esc drops it."
    lends = menu = False
    box = None
    _drag = None
    HANDLES = ((0, 0), (0.5, 0), (1, 0), (1, 0.5), (1, 1), (0.5, 1), (0, 1), (0, 0.5))

    def enter(self):
        self.box = self._drag = None
        if self.document is not None and self.document.selection is not None:
            self.box = QRectF(self.document.selection.bounds())

    def is_busy(self):
        return self._drag is not None

    def pending(self):
        return False

    def _ratio(self):
        name = self.value("ratio")
        return {"free": None, "same": self.document.width / self.document.height, "1:1": 1.0, "2:1": 2.0, "1:2": 0.5}[name]

    def _spots(self) -> list:
        return [self.canvas.to_screen(QPointF(self.box.left() + fx * self.box.width(), self.box.top() + fy * self.box.height()))
                for fx, fy in self.HANDLES]

    def _hit(self, at):
        if self.box is None:
            return "new"
        spot = self.canvas.to_screen(at)
        for i, there in enumerate(self._spots()):
            if (there - spot).manhattanLength() < 12:
                return i
        return "in" if self.box.contains(at) else "new"

    def press(self, at, button, keys, pressure):
        if button == LEFT:
            hit = self._hit(at)
            self._drag = (hit, self.canvas.snapped(at) if hit == "new" else QPointF(at), self.box)

    def move(self, at, buttons, keys, pressure):
        if self._drag is None:
            hit = self._hit(at)
            c = Qt.CursorShape
            self.canvas.setCursor({"new": c.CrossCursor, "in": c.SizeAllCursor}.get(hit) or (
                c.SizeFDiagCursor, c.SizeVerCursor, c.SizeBDiagCursor, c.SizeHorCursor)[hit % 4])
            return
        hit, start, old = self._drag
        if hit == "in":
            box = old.translated(at - start)
            self.box = box.translated(self.canvas.snap_box(box))
            return
        at, ratio = self.canvas.snapped(at), self._ratio()
        if hit == "new":
            fixed, fx, fy = start, 1, 1
        else:
            fx, fy = self.HANDLES[hit]
            fixed = QPointF(old.left() if fx else old.right(), old.top() if fy else old.bottom())
            if fx == 0.5:
                at.setX(old.right() if fixed.x() == old.left() else old.left())
            if fy == 0.5:
                at.setY(old.bottom() if fixed.y() == old.top() else old.top())
        if "shift" in keys and ratio is None:
            at = squared(fixed, at)
        elif ratio is not None:
            wide, high = at.x() - fixed.x(), at.y() - fixed.y()
            if fy == 0.5 or fx != 0.5 and abs(wide) > abs(high) * ratio:
                at.setY(fixed.y() + (abs(wide) / ratio) * (-1 if high < 0 else 1))
            else:
                at.setX(fixed.x() + abs(high) * ratio * (-1 if wide < 0 else 1))
        self.box = QRectF(fixed, at).normalized()

    def release(self, at, button, keys, pressure):
        self._drag = None
        if self.box is not None:
            self.box = QRectF(self._whole())
            if self.box.width() * self.canvas.scale < 4 or self.box.height() * self.canvas.scale < 4:
                self.box = None

    def _whole(self) -> QRect:
        a, b = self.box.topLeft(), self.box.bottomRight()
        return QRect(round(a.x()), round(a.y()), max(1, round(b.x()) - round(a.x())), max(1, round(b.y()) - round(a.y())))

    def double_click(self, at, button, keys, pressure):
        if self.box is not None and self.box.contains(at):
            self.apply()

    def apply(self) -> None:
        if self.box is not None:
            area = self._whole()
            self.box = None
            self.session.command("crop", area)

    def cancel(self):
        old, self.box, self._drag = self.box, None, None
        return old is not None

    def finish(self):
        self.box = self._drag = None

    def key(self, key, keys):
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.box is not None:
            self.apply()
            return True
        return super().key(key, keys)

    def draw(self, p):
        if self.box is None:
            return
        box, outside = self.canvas.to_screen_rect(self.box), QPainterPath()
        outside.addRect(QRectF(self.canvas.rect()))
        outside.addRect(box)
        p.fillPath(outside, QColor(0, 0, 0, 130))
        path = QPainterPath()
        path.addRect(box)
        for i in (1, 2):
            path.moveTo(box.left() + box.width() * i / 3, box.top())
            path.lineTo(box.left() + box.width() * i / 3, box.bottom())
            path.moveTo(box.left(), box.top() + box.height() * i / 3)
            path.lineTo(box.right(), box.top() + box.height() * i / 3)
        painted(p, path)
        for spot in self._spots():
            knob(p, spot)
        area = self._whole()
        self.canvas.label(p, box.bottomRight(), f"{area.width()} × {area.height()}")
