from __future__ import annotations

import math
from dataclasses import replace

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QPolygonF, QTransform

from core.skin_maker import selection as sel
from gui.skin_maker.kit import L
from gui.skin_maker.tool_base import (LEFT, PANEL, RIGHT, SPOT_SETTINGS, Setting, SpotTool, Tool, painted, squared,
                                      straightened)

_MODE = Setting("mode", "Mode", sel.REPLACE, "choice", choices=(
    (sel.REPLACE, "New selection"), (sel.ADD, "Add"), (sel.SUBTRACT, "Subtract"), (sel.INTERSECT, "Intersect")),
                signs=("sel_new", "sel_add", "sel_subtract", "sel_intersect"))
_MODES = Setting("mode", "Selection mode", sel.REPLACE, "choice", look="menu", choices=(
    (sel.REPLACE, "Replace"), (sel.ADD, "Add (union)"), (sel.SUBTRACT, "Subtract"), (sel.INTERSECT, "Intersect"), (sel.INVERT, "Invert (“xor”)")))
_FEATHER = Setting("feather", "Feather", 0, "int", 0, 500, "px", slider=False)
_SMOOTH = Setting("smooth", "Smooth edge", True, "bool")
_QUALITY = Setting("smooth", "Selection quality", True, "choice", look="menu", choices=((True, "Antialiased"), (False, "Pixelated")),
                   signs=("edge_smooth", "edge_hard"), say="sign")
_ARROWS = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}


class SelectTool(Tool):
    start = None
    _outline = None

    def is_busy(self):
        return self.start is not None or self._outline is not None

    def takes(self, button) -> bool:
        return button == LEFT or button == RIGHT and self.mouse.right_button == "second"

    def mode(self, keys, button=LEFT) -> str:
        mouse, keys = self.mouse, f"{keys}+right" if button == RIGHT and keys else keys
        for wanted, mode in ((mouse.intersect, sel.INTERSECT), (mouse.add, sel.ADD), (mouse.subtract, sel.SUBTRACT),
                             (mouse.invert, sel.INVERT)):
            if wanted and keys == wanted:
                return mode
        return self.value("mode")

    def take(self, path, smooth=None):
        document, session = self.document, self.session
        mode, feather, old = self._mode, self.value("feather"), document.selection
        smooth = self.value("smooth") if smooth is None else smooth

        def work(_progress, _cancelled):
            made = sel.from_path(document.width, document.height, path, smooth)
            if feather:
                made = sel.feather(made, feather)
            return sel.combine(old, made, mode)
        area = path.boundingRect()
        small = area.width() * area.height() < 4096 * 4096 and not (old is not None and len(old.cells) > 1500)
        made = work(None, None) if small else session.run(work, L("Select"))
        document.select(made, L("Select"))

    def grab(self, at, keys) -> bool:
        selection = self.document.selection
        if keys or not self.mouse.drag_outline or self.value("mode") != sel.REPLACE or selection is None:
            return False
        x, y = math.floor(at.x()), math.floor(at.y())
        if not self.document.rect.contains(x, y):
            return False
        cell = selection.cells.get((x // 256, y // 256))
        if cell is None or (cell.solid if cell.solid is not None else cell.array()[y % 256, x % 256]) < (128 if selection.bits == 8 else 32768):
            return False
        self._outline = (self.document.transform_selection(), QPointF(at))
        return True

    def drag(self, at) -> None:
        change, start = self._outline
        change.set(QTransform.fromTranslate(round(at.x() - start.x()), round(at.y() - start.y())))

    def drop(self) -> None:
        change, self._outline = self._outline[0], None
        if change.matrix.isIdentity():
            change.cancel()
            self.document.select(None, L("Deselect"))
        else:
            change.commit(L("Move the selection"))

    def key(self, key, keys):
        if key in _ARROWS and self.mouse.drag_outline and not self.is_busy() and self.document.selection is not None:
            far = self.mouse.far_nudge if "shift" in keys else 1
            change = self.document.transform_selection()
            change.set(QTransform.fromTranslate(_ARROWS[key][0] * far, _ARROWS[key][1] * far))
            change.commit(L("Move the selection"))
            return True
        return super().key(key, keys)

    def cancel(self):
        if self._outline is not None:
            change, self._outline = self._outline[0], None
            change.cancel()
            return True
        if self.start is None:
            return False
        self.start = None
        return True

    def finish(self):
        self.cancel()


class SelectRect(SelectTool):
    name, label = "select_rect", "Rectangle select"
    settings = (_MODE, _FEATHER, Setting("fixed", "Size", "free", "choice", choices=(
                    ("free", "Free"), ("ratio", "Fixed proportions"), ("size", "Fixed size"))),
                Setting("wide", "Width", 1, "int", 1, 16384, slider=False, when=("fixed", ("ratio", "size"))),
                Setting("high", "Height", 1, "int", 1, 16384, slider=False, when=("fixed", ("ratio", "size"))))
    looks = {"paintnet": (_MODES, Setting("fixed", "Draw mode", "free", "choice", look="menu", choices=(
                              ("free", "Any size"), ("ratio", "Fixed ratio"), ("size", "Fixed size"))),
                          *settings[3:], replace(_FEATHER, more=True))}
    help = "Drag a rectangle. Hold Shift for a square, Alt to begin in the middle, and the space bar to move it."
    round = False

    def press(self, at, button, keys, pressure):
        if self.takes(button) and self.start is None and not self.grab(at, keys):
            self._mode, self._keys, self._button = self.mode(keys, button), keys, button
            self.start = self.end = self.canvas.snapped(at)
            self._middle = False
            if self.value("fixed") == "size":
                self.end = self.start + QPointF(self.value("wide"), self.value("high"))

    def slide(self, step) -> None:
        self.start, self.end = self.start + step, self.end + step

    def _box(self) -> QRectF:
        start = self.start * 2 - self.end if self._middle else self.start
        box = QRectF(start, self.end).normalized()
        if not self.round:
            box = QRectF(QPointF(round(box.left()), round(box.top())), QPointF(round(box.right()), round(box.bottom())))
        return box

    def move(self, at, buttons, keys, pressure):
        if self._outline is not None:
            self.drag(at)
            return
        if self.start is None:
            return
        at, fixed = self.canvas.snapped(at), self.value("fixed")
        if fixed == "size":
            self.start, self.end = at, at + QPointF(self.value("wide"), self.value("high"))
            return
        self._keys = "+".join(k for k in self._keys.split("+") if k and k in keys)
        self._middle = "alt" in keys and "alt" not in self._keys
        self.end = at
        if fixed == "ratio":
            across, down = at.x() - self.start.x(), at.y() - self.start.y()
            unit = max(abs(across) / self.value("wide"), abs(down) / self.value("high"))
            self.end = self.start + QPointF(math.copysign(unit * self.value("wide"), across), math.copysign(unit * self.value("high"), down))
        elif "shift" in keys and "shift" not in self._keys:
            self.end = squared(self.start, at)

    def release(self, at, button, keys, pressure):
        if self._outline is not None:
            self.drop()
            return
        if self.start is None or button != self._button:
            return
        box = self._box()
        self.start = None
        if max(box.width(), box.height()) * self.canvas.scale < 3 or box.isEmpty():
            if self._mode == sel.REPLACE:
                self.document.select(None, L("Deselect"))
            return
        path = sel.ellipse(box) if self.round else QPainterPath()
        if not self.round:
            path.addRect(box)
        self.take(path, None if self.round else True)

    def draw(self, p):
        if self.start is not None:
            path = QPainterPath()
            box = self._box()
            on_screen = self.canvas.to_screen_rect(box)
            path.addEllipse(on_screen) if self.round else path.addRect(on_screen)
            painted(p, path, True)
            self.canvas.label(p, on_screen.bottomRight(), f"{round(box.width())} × {round(box.height())}")


class SelectEllipse(SelectRect):
    name, label, round = "select_ellipse", "Ellipse select", True
    settings = (*SelectRect.settings[:2], _SMOOTH, *SelectRect.settings[2:])
    looks = {"paintnet": (*SelectRect.looks["paintnet"][:-1], _QUALITY, replace(_FEATHER, more=True))}
    help = "Drag an ellipse. Hold Shift for a circle, Alt to begin in the middle, and the space bar to move it."


class Lasso(SelectTool):
    name, label = "lasso", "Lasso"
    settings = (_MODE, _FEATHER, _SMOOTH)
    looks = {"paintnet": (_MODES, _QUALITY, replace(_FEATHER, more=True))}
    help = "Draw around what you want to select."
    _free = False

    def press(self, at, button, keys, pressure):
        if button == RIGHT and self.start is not None and not self.takes(RIGHT):
            self.close()
        if not self.takes(button) or self.start is not None and not self._free:
            return
        if self.start is not None:
            self._add(at, keys)
            return
        if self.grab(at, keys):
            return
        self._mode, self.start, self.points, self._button = self.mode(keys, button), QPointF(at), [QPointF(at)], button
        self._free = False

    def _add(self, at, keys) -> None:
        near = self.canvas.to_screen(self.points[0]) - self.canvas.to_screen(at)
        if len(self.points) > 3 and near.manhattanLength() < 9:
            self.close()
            return
        self.points[-1] = straightened(self.points[-2], at) if "shift" in keys else QPointF(at)
        self.points.append(QPointF(self.points[-1]))

    def move(self, at, buttons, keys, pressure):
        if self._outline is not None:
            self.drag(at)
        elif self.start is None:
            return
        elif self._free and not buttons & (LEFT | RIGHT):
            self.points[-1] = straightened(self.points[-2], at) if "shift" in keys and len(self.points) > 1 else QPointF(at)
        else:
            self.points.append(QPointF(at))

    def release(self, at, button, keys, pressure):
        if self._outline is not None:
            self.drop()
            return
        if self.start is None or button != self._button:
            return
        if self._free:
            return
        path = QPolygonF(self.points).boundingRect()
        small = max(path.width(), path.height()) * self.canvas.scale < 4
        if self.mouse.free_select and (small or (self.canvas.to_screen(self.points[0]) - self.canvas.to_screen(at)).manhattanLength() > 12):
            self._free = True
            self.points.append(QPointF(at))
            return
        if small:
            self.start = None
            if self._mode == sel.REPLACE:
                self.document.select(None, L("Deselect"))
            return
        self.close()

    def double_click(self, at, button, keys, pressure):
        if self.start is not None:
            self.close()

    def close(self):
        points, self.start, self._free = self.points, None, False
        if len(points) > 2:
            self.take(sel.lasso([(q.x(), q.y()) for q in points]))

    def key(self, key, keys):
        if self.start is not None and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.close()
            return True
        if self.start is not None and self._free and key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete) and len(self.points) > 2:
            del self.points[-2]
            return True
        return super().key(key, keys)

    def slide(self, step) -> None:
        self.points = [q + step for q in self.points]
        self.start = self.start + step

    def draw(self, p):
        if self.start is not None:
            path = QPainterPath()
            path.addPolygon(QPolygonF([self.canvas.to_screen(q) for q in self.points]))
            if self._free:
                path.addEllipse(self.canvas.to_screen(self.points[0]), 4, 4)
            painted(p, path)


class PolygonLasso(Lasso):
    name, label = "polygon", "Polygon lasso"
    help = "Click the corners. Double-click or press Enter to close the shape."

    def press(self, at, button, keys, pressure):
        begins = self.start is None
        super().press(at, button, keys, pressure)
        if begins and self.start is not None:
            self._free = True
            self.points.append(QPointF(at))

    def release(self, at, button, keys, pressure):
        if self._outline is not None:
            self.drop()

    def move(self, at, buttons, keys, pressure):
        super().move(at, Qt.MouseButton.NoButton, keys, pressure)


class Wand(SpotTool, SelectTool):
    name, label = "wand", "Magic wand"
    settings = (_MODE, Setting("tolerance", "Tolerance", 24, "int", 0, 255), Setting("contiguous", "Only connected", True, "bool"),
                Setting("all_layers", "Look at all layers", False, "bool"), PANEL, _FEATHER)
    looks = {"paintnet": (_MODES, *SPOT_SETTINGS, replace(_FEATHER, more=True))}
    help = "Click a color to select what looks like it."
    _step = None

    def _contiguous(self, keys) -> bool:
        return "shift" not in keys or self.mouse.add == "shift"

    def press(self, at, button, keys, pressure):
        if button == LEFT and self.take_handle(at) or not self.takes(button) or self._pull is not None:
            return
        document, live = self.document, self.session.profile.live_fill
        self.finish()
        if not document.rect.contains(math.floor(at.x()), math.floor(at.y())):
            if live:
                document.select(None, L("Deselect"))
            return
        self._global = not self._contiguous(keys)
        self._mode = self.mode(keys.replace("+shift", "").replace("shift", "") if live else keys, button)
        self._mode_set, self._before = self.value("mode"), document.selection
        layer = document.active
        self._every = layer is None or layer.kind != "pixels"
        self.begin(at, layer or document.root)
        try:
            self._select()
        finally:
            if not live or self._step is None and self.noted is None:
                self._over()

    def _select(self) -> None:
        self._answered = self._asked()
        document, found = self.document, self.found()
        if self.value("feather"):
            found = sel.feather(found, self.value("feather"))
        made = sel.combine(self._before, found, self._mode)
        if self.session.profile.open_steps:
            self.note(L("Move") if self.noted is not None and self.noted[0][0] != self.origin else "",
                      ("spot", self._pulls), lambda: document.select(made, L("Select")))
        elif self._step is None:
            last = document.steps[-1] if document.steps else None
            document.select(made, L(self.session.profile.tool_names.get(self.name, self.label)))
            now = document.steps[-1] if document.steps else None
            self._step = now if now is not last else None
        elif not document.select_again(self._step, made):
            self._over()

    def _asked(self) -> tuple:
        return self._found_by(), self.value("mode"), self.value("feather"), self.origin

    def changed(self):
        if self.origin is not None and self._asked() != self._answered:
            super().changed()

    def again(self):
        if self.value("mode") != self._mode_set:
            self._mode = self._mode_set = self.value("mode")
        if self._asked() != self._answered:
            self._select()

    def state(self):
        return None if self.origin is None else (
            self.origin, self._layer, self._cells, self._known, self._mode, self._mode_set, self._before, self._global, self._every,
            self._answered)

    def put(self, state):
        self._over()
        if state is not None:
            (self.origin, self._layer, self._cells, self._known, self._mode, self._mode_set, self._before, self._global,
             self._every, self._answered) = state

    def _over(self):
        super()._over()
        self._step = None

    def finish(self):
        if self.origin is not None:
            if self.noted is not None and self._timer.isActive():
                self.again()
            self._over()
            self.closing(lambda: None)

    def cancel(self):
        if self.origin is None:
            return False
        self._over()
        return True


class SelectColor(Wand):
    name, label = "select_color", "Select by color"
    settings = tuple(s for s in Wand.settings if s.key not in ("contiguous", "panel"))
    help = "Click a color to select it everywhere in the picture."

    def _contiguous(self, keys):
        return False
