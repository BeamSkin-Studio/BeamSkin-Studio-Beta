from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QPolygonF, QTransform

from core.skin_maker.document import Locked
from core.skin_maker.tiles import keys_in
from gui.skin_maker.kit import L
from gui.skin_maker.tool_base import LEFT, RIGHT, Setting, Tool, knob, painted

_FLAT = ((0.0, 0.0),) * 4


class Move(Tool):
    name, label = "move", "Move and transform"
    settings = (Setting("kind", "Handles", "free", "choice", choices=(
                    ("free", "Scale and rotate"), ("skew", "Skew"), ("distort", "Distort"), ("perspective", "Perspective"))),
                Setting("smooth", "Smooth", True, "bool"), Setting("auto_select", "Click selects the layer", False, "bool"))
    help = "Drag to move, the handles to scale, outside of the frame to rotate. Enter applies, Esc cancels."
    open_help = ("Drag to move, the handles to scale, outside of the frame to rotate. Enter or Esc puts it down, Undo takes back "
                 "one change at a time.")
    lends = False
    shaped_by = ("smooth",)

    HANDLES = ((0, 0), (0.5, 0), (1, 0), (1, 0.5), (1, 1), (0.5, 1), (0, 1), (0, 0.5))
    _CORNERS = (0, 2, 4, 6)

    def __init__(self, session):
        super().__init__(session)
        self.change = None
        self._drag = None
        self.values = None
        self.quad = _FLAT
        self.last = None
        self._label = ""

    def enter(self):
        self.change, self._drag, self.values, self.quad = None, None, None, _FLAT

    def is_busy(self):
        return self._drag is not None

    def pending(self):
        return self.change is not None

    def state(self):
        return None if self.change is None else (self.change, self.values, self.quad, self._label, self._bounds)

    def put(self, state):
        old, self.change, self._drag, self.values, self.quad = self.change, None, None, None, _FLAT
        if old is not None and (state is None or state[0] is not old):
            old.cancel()
        if state is not None:
            self.change, self.values, self.quad, self._label, self._bounds = state
            self.change.set(self.matrix(), self.value("smooth"))
        self.session.options_changed.emit(self.name)

    def _open(self):
        return self.document.transform()

    def _box(self) -> QRectF:
        if self.change is not None:
            return QRectF(self._bounds)
        document = self.document
        if document is None:
            return QRectF()
        if document.selection is not None:
            return QRectF(document.selection.bounds())
        if document.quick is not None or document.on_mask:
            return QRectF((document.quick or document.active.mask).bounds())
        box = QRectF()
        for layer in document.chosen():
            for one in (layer, *(layer.walk() if layer.kind == "group" else ())):
                if one.lock_position or one.lock_pixels:
                    return QRectF()
                if one.visible and one.kind in ("pixels", "vector"):
                    box = box.united(QRectF(one.reach() if one.kind == "vector" else one.bounds()))
        return box

    def matrix(self, values=None, quad=None) -> QTransform:
        values, quad = values or self.values, quad or self.quad
        if values is None:
            return QTransform()
        x, y, sx, sy, angle = values
        box = QRectF(self._bounds)
        c = box.center()
        out = (QTransform.fromTranslate(-c.x(), -c.y()) * QTransform.fromScale(sx, sy) * QTransform().rotate(angle)
               * QTransform.fromTranslate(c.x() + x, c.y() + y))
        if quad != _FLAT:
            out = _pulled(box, quad) * out
        return out

    def begin(self) -> None:
        if self.change is not None:
            return
        self._take(self._open())

    def _take(self, change, label: str = "") -> None:
        if change.bounds.isEmpty():
            raise Locked("There is nothing to move on this layer.")
        self._bounds, self._label = QRectF(change.bounds), label
        self.change, self.values, self.quad = change, (0.0, 0.0, 1.0, 1.0, 0.0), _FLAT
        self.session.options_changed.emit(self.name)

    def take(self, change, label: str) -> None:
        self.finish()
        self._take(change, label)
        self.note(label, cells=[cell for _l, lifted, _b, _r in change.parts if lifted is not None for cell in lifted.cells.values()])
        self.canvas.update()

    def again(self, copy: bool = False) -> None:
        if self.last is not None:
            self.finish()
            last = self.last
            if copy:
                self._leave_copy()
            self.begin()
            self.set_values(*last)

    def set_values(self, values, quad=None) -> None:
        self.begin()
        x, y, sx, sy, angle = values
        sx = math.copysign(max(abs(sx), 0.001), sx or 1)
        sy = math.copysign(max(abs(sy), 0.001), sy or 1)
        self.values = (x, y, sx, sy, angle)
        self.quad = quad or self.quad
        self.change.set(self.matrix(), self.value("smooth"))
        if self._drag is None:
            self.note(self._what(), ("open", self.name, self._what()))
        self.session.options_changed.emit(self.name)

    def _what(self) -> str:
        _c, old, quad, _l, _b = self.noted[0] if self.noted is not None else (None, (0.0, 0.0, 1.0, 1.0, 0.0), _FLAT, "", None)
        if self.quad != quad:
            return L("Distort")
        return L("Scale") if self.values[2:4] != old[2:4] else L("Rotate") if self.values[4] != old[4] else L("Move")

    def changed(self):
        if self.change is not None and self.change.smooth != self.value("smooth"):
            self.change.set(self.matrix(), self.value("smooth"))
            self.note()

    def finish(self, deselect: bool = False):
        change, self.change, self._drag = self.change, None, None
        if change is None:
            return
        if self.noted is not None:
            self.closing(lambda: self._put_down(change, deselect))
        else:
            self._put_down(change, deselect)

    def _put_down(self, change, deselect: bool) -> None:
        values, quad, label = self.values, self.quad, self._label
        self.values, self.quad = None, _FLAT
        if change.matrix.isIdentity() and not change.new:
            change.cancel()
        else:
            moved_only = values[2:] == (1.0, 1.0, 0.0) and quad == _FLAT
            label = label or (L("Move") if moved_only else L("Transform"))
            if not change.matrix.isIdentity():
                self.last = (values, quad)
            small = sum(len(keys_in(box)) for _l, lifted, box, _r in change.parts if lifted is not None) <= 64
            results = None if small else self.session.run(lambda progress, cancelled: change.result(progress), label)
            change.commit(label, results)
        if deselect:
            self._deselect()
        self.session.options_changed.emit(self.name)

    def _ended(self):
        if self._drag is None and self.change is not None:
            self.finish(True)
            return True
        return super()._ended()

    def cancel(self):
        if self.change is None:
            return False
        change, self.change, self.values, self.quad, self._drag = self.change, None, None, _FLAT, None
        change.cancel()
        self.session.options_changed.emit(self.name)
        return True

    def _corners(self) -> list:
        box, matrix = self._box(), self.matrix()
        return [self.canvas.to_screen(matrix.map(QPointF(box.left() + box.width() * fx, box.top() + box.height() * fy)))
                for fx, fy in self.HANDLES]

    def _hit(self, at) -> str:
        if self._box().isEmpty():
            return "inside"
        spot, corners = self.canvas.to_screen(at), self._corners()
        for i, corner in enumerate(corners):
            if (corner - spot).manhattanLength() < 12:
                return str(i)
        frame = QPolygonF([corners[i] for i in self._CORNERS])
        return "inside" if frame.containsPoint(spot, Qt.FillRule.WindingFill) else "turn"

    def press(self, at, button, keys, pressure):
        if button not in (LEFT, RIGHT) or self._drag is not None:
            return
        hit = "turn" if button == RIGHT else self._hit(at)
        if self.change is None and button == LEFT and self.value("auto_select") and self.document.selection is None and hit in ("inside", "turn"):
            layer = self._layer_at(at)
            if layer is not None and layer is not self.document.active:
                self.document.active = layer
                self.document.layers_changed.emit()
                hit = "inside"
        if hit == "turn" and button == LEFT and self.change is None and self.document.selection is None and self._far(at):
            hit = "inside"
        if hit == "inside" and self.mouse.copy and keys == self.mouse.copy:
            self._leave_copy()
        self.begin()
        self._drag = (hit, QPointF(at), self.values, self.quad, self.matrix())

    def _leave_copy(self) -> None:
        self.finish()
        if self.document.selection is None and not self.document.on_mask and self.document.quick is None:
            self.session.command("duplicate")
        else:
            change = self._open()
            change.leave_copy()
            self._take(change, L("Move a copy"))

    def _far(self, at) -> bool:
        corners = self._corners()
        frame = QPolygonF([corners[i] for i in self._CORNERS]).boundingRect().adjusted(-60, -60, 60, 60)
        return not frame.contains(self.canvas.to_screen(at))

    def _layer_at(self, at):
        x, y = math.floor(at.x()), math.floor(at.y())
        for layer in reversed(self.document.layers()):
            if layer.kind in ("pixels", "vector") and layer.visible and not layer.lock_position:
                color = self.document.color_at(x, y, layer)
                if color is not None and color.alpha() > 12:
                    return layer
        return None

    def move(self, at, buttons, keys, pressure):
        if self._drag is None:
            self.canvas.setCursor(self._cursor_for(self._hit(at)))
            return
        hit, start, values, quad, matrix = self._drag
        way = at - start
        if hit == "inside":
            self._shift(way, values, keys)
        elif hit == "turn":
            x, y, sx, sy, angle = values
            c = matrix.map(QRectF(self._bounds).center())
            turned = angle + math.degrees(math.atan2(at.y() - c.y(), at.x() - c.x()) - math.atan2(start.y() - c.y(), start.x() - c.x()))
            if "shift" in keys:
                turned = round(turned / 15) * 15
            self.set_values((x, y, sx, sy, (turned + 180) % 360 - 180))
        else:
            kind = {"ctrl": "distort", "ctrl+shift": "skew", "ctrl+alt+shift": "perspective"}.get(keys, self.value("kind"))
            if kind == "free":
                self._scale(int(hit), way, values, keys)
            else:
                self._pull(int(hit), kind, way, values, quad)

    def _shift(self, way, values, keys) -> None:
        x, y, sx, sy, angle = values
        dx, dy = way.x(), way.y()
        if "shift" in keys:
            dx, dy = (dx, 0) if abs(dx) > abs(dy) else (0, dy)
        box = self.matrix((x + dx, y + dy, sx, sy, angle)).mapRect(QRectF(self._bounds))
        near = self.canvas.snap_box(box)
        dx, dy = dx + (near.x() if dx or "shift" not in keys else 0), dy + (near.y() if dy or "shift" not in keys else 0)
        if (sx, sy, angle) == (1.0, 1.0, 0.0):
            dx, dy = round(x + dx) - x, round(y + dy) - y
        self.set_values((x + dx, y + dy, sx, sy, angle))

    def _scale(self, handle, way, values, keys) -> None:
        x, y, sx, sy, angle = values
        fx, fy = self.HANDLES[handle]
        step = QTransform().rotate(-angle).map(way)
        w, h = self._bounds.width(), self._bounds.height()
        around = 2 if "alt" in keys else 1
        nsx = sx + (0 if fx == 0.5 else around * step.x() * (1 if fx else -1) / w)
        nsy = sy + (0 if fy == 0.5 else around * step.y() * (1 if fy else -1) / h)
        if fx != 0.5 and fy != 0.5 and self.mouse.keep_ratio != ("shift" in keys):
            factor = nsx / sx if abs(nsx / sx - 1) > abs(nsy / sy - 1) else nsy / sy
            nsx, nsy = sx * factor, sy * factor
        shift = QPointF(0, 0)
        if around == 1:
            shift = QTransform().rotate(angle).map(QPointF(
                0 if fx == 0.5 else (nsx - sx) * w / 2 * (1 if fx else -1), 0 if fy == 0.5 else (nsy - sy) * h / 2 * (1 if fy else -1)))
        self.set_values((x + shift.x(), y + shift.y(), nsx, nsy, angle))

    def _pull(self, handle, kind, way, values, quad) -> None:
        x, y, sx, sy, angle = values
        step = (QTransform().rotate(-angle) * QTransform.fromScale(1 / sx, 1 / sy)).map(way)
        dx, dy = step.x() / self._bounds.width(), step.y() / self._bounds.height()
        moves = {}
        if handle % 2:
            a, b = {1: (0, 1), 3: (1, 2), 5: (3, 2), 7: (0, 3)}[handle]
            level = handle in (1, 5)
            if kind == "skew":
                dx, dy = (dx, 0) if level else (0, dy)
            moves = {a: (dx, dy), b: (dx, dy)}
            if kind == "perspective":
                moves = {a: (dx, 0), b: (dx, 0)} if level else {a: (0, dy), b: (0, dy)}
        else:
            corner = handle // 2
            if kind == "distort":
                moves = {corner: (dx, dy)}
            else:
                level = abs(step.x()) > abs(step.y())
                other = {0: 1, 1: 0, 2: 3, 3: 2}[corner] if level else {0: 3, 3: 0, 1: 2, 2: 1}[corner]
                moves = {corner: (dx, 0) if level else (0, dy)}
                if kind == "perspective":
                    moves[other] = (-dx, 0) if level else (0, -dy)
        made = tuple((q[0] + moves.get(i, (0, 0))[0], q[1] + moves.get(i, (0, 0))[1]) for i, q in enumerate(quad))
        if _pulled(self._bounds, made) is not None:
            self.set_values(values, made)

    def release(self, at, button, keys, pressure):
        drag, self._drag = self._drag, None
        if drag is None or not self.session.profile.open_steps:
            return
        if self.values != drag[2] or self.quad != drag[3]:
            self.note(self._what())
        elif self.noted is None:
            self.cancel()

    def double_click(self, at, button, keys, pressure):
        self.finish()

    def nudge(self, dx, dy) -> None:
        self.begin()
        x, y, sx, sy, angle = self.values
        self.set_values((x + dx, y + dy, sx, sy, angle))

    def key(self, key, keys):
        ways = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        if key in ways:
            far = self.mouse.far_nudge if "shift" in keys or "ctrl" in keys else 1
            self.nudge(ways[key][0] * far, ways[key][1] * far)
            return True
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.change is not None and not self.session.profile.open_steps:
            self.finish()
            return True
        return super().key(key, keys)

    def _cursor_for(self, hit):
        c = Qt.CursorShape
        return {"inside": c.SizeAllCursor, "turn": c.CrossCursor, "0": c.SizeFDiagCursor, "4": c.SizeFDiagCursor,
                "2": c.SizeBDiagCursor, "6": c.SizeBDiagCursor, "1": c.SizeVerCursor, "5": c.SizeVerCursor,
                "3": c.SizeHorCursor, "7": c.SizeHorCursor}[hit]

    def cursor(self):
        return Qt.CursorShape.SizeAllCursor

    def draw(self, p):
        if self._box().isEmpty():
            return
        corners = self._corners()
        path = QPainterPath()
        path.addPolygon(QPolygonF([corners[i] for i in (*self._CORNERS, 0)]))
        painted(p, path)
        for corner in corners:
            knob(p, corner)


def _pulled(box: QRectF, quad):
    flat = [box.topLeft(), box.topRight(), box.bottomRight(), box.bottomLeft()]
    out = [corner + QPointF(q[0] * box.width(), q[1] * box.height()) for corner, q in zip(flat, quad)]
    for i in range(4):
        a, b, c = out[i], out[(i + 1) % 4], out[(i + 2) % 4]
        if (b.x() - a.x()) * (c.y() - b.y()) - (b.y() - a.y()) * (c.x() - b.x()) <= 1e-3 * box.width() * box.height():
            return None
    made = QTransform.quadToQuad(QPolygonF(flat), QPolygonF(out))
    return made if isinstance(made, QTransform) else made[0] if made else None


class MoveSelection(Move):
    name, label = "move_selection", "Move the selection"
    settings = tuple(s for s in Move.settings if s.key == "kind")
    open_help, shaped_by = "", ()
    help = "Drag to move the selection without what is in it, the handles to scale it."

    def _open(self):
        return self.document.transform_selection()

    def value(self, key):
        return True if key == "smooth" else False if key == "auto_select" else super().value(key)

    def _box(self):
        if self.change is None and (self.document is None or self.document.selection is None):
            return QRectF()
        return QRectF(self._bounds) if self.change is not None else QRectF(self.document.selection.bounds())

    def finish(self, deselect: bool = False):
        self._label = L("Move the selection")
        super().finish()

    def _leave_copy(self): pass
