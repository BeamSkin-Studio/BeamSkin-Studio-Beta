from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainterPath, QTransform

from core.skin_maker import ops, presets, shapes
from core.skin_maker import selection as sel
from core.skin_maker.layers import SHAPE_DEFAULTS, TEXT_DEFAULTS, VectorLayer
from gui.skin_maker.kit import L
from gui.skin_maker.tool_base import LEFT, RIGHT, Setting, Tool, knob, painted, squared, straightened

_FILL = Setting("fill", "Fill", True, "bool")
_LINE = Setting("line", "Outline", False, "bool")
_DASH = Setting("dash", "Line style", "solid", "choice", choices=tuple(shapes.DASHES.items()), more=True)
_DRAWS = Setting("as_pixels", "Makes", False, "choice", choices=((False, "Shape layer"), (True, "Pixels")))
_AS_PIXELS = Setting("as_pixels", "Draw on this layer", False, "bool")


_KEPT = object()


class LayerOp(ops.PaintOp):

    def __init__(self, layer: VectorLayer, **how):
        super().__init__(layer.bounds(), **how)
        self.layer = layer

    def paint(self, painter):
        self.layer.paint(painter)


class Following(Tool):
    content = step = ""
    _known: Optional[dict] = None

    def _settings(self) -> dict:
        raise NotImplementedError

    def enter(self):
        self._known = self._settings()

    def _target(self):
        return self.document.active if self.document is not None else None

    def changed(self) -> None:
        old, now = self._known, self._settings()
        self._known = now
        layer = self._target()
        if old is None or layer is None or layer.kind != "vector" or layer.content != self.content or layer.lock_pixels:
            return
        new = {key: value for key, value in now.items() if value != old[key]}
        for key in ("fill", "line"):
            if new.get(key) and old[key] and not layer.settings[key]:
                del new[key]
        if any(layer.settings.get(key) != value for key, value in new.items()):
            self.document.change_vector(layer, L(self.step), {**layer.settings, **new}, merge=("settings", layer.id))

    def _made_of(self, name: str, settings: dict, matrix: QTransform) -> None:
        document = self.document
        if self.value("as_pixels"):
            layer = document.paintable()
            made = VectorLayer("", "shape", settings, matrix, document.width, document.height)
            self.session.apply(LayerOp(made, selection=document.selection, keep_alpha=layer.lock_alpha), L(self.label), layer)
        else:
            document.add_vector(L(name), "shape", settings, matrix, L(self.label))


class Shape(Following):
    name, label, content, step = "shape", "Shape", "shape", "Shape settings"
    settings = (Setting("shape", "Shape", "rect", "choice", choices=tuple(shapes.SHAPES.items())), _FILL, _LINE,
                Setting("line_width", "Outline width", 8, "int", 1, 1000, "px", slider=False),
                Setting("radius", "Corner radius", 40, "int", 0, 4000, "px", slider=False, when=("shape", ("rounded",))),
                Setting("sides", "Corners", 5, "int", 3, 60, slider=False, when=("shape", ("polygon", "star"))),
                Setting("inner", "Star depth", 50, "int", 5, 95, "%", slider=False, when=("shape", ("star",))), _AS_PIXELS, _DASH)
    help = ("Drag a shape. It uses the first color, and the second one for the outline. Hold Shift for equal sides, Alt to begin in the middle. "
            "The chosen shape follows changes here.")
    lends = False
    start = None
    _swapped = False

    def form(self) -> str:
        return self.value("shape")

    def _more(self) -> dict:
        return {"radius": float(self.value("radius")), "sides": self.value("sides"), "inner": self.value("inner") / 100}

    def _settings(self) -> dict:
        line = self.form() in shapes.LINES
        first, second = self.session.first.getRgb(), self.session.second.getRgb()
        if self._swapped:
            first, second = second, first
        return {**SHAPE_DEFAULTS, "shape": self.form(), **self._more(), "line_width": float(self.value("line_width")),
                "dash": self.value("dash"), "fill": first if line or self.value("fill") else None,
                "line": (first if line or not self.value("fill") else second) if line or self.value("line") else None}

    def press(self, at, button, keys, pressure):
        if button == LEFT or button == RIGHT and self.mouse.right_button == "second":
            if self.value("as_pixels"):
                self.document.paintable()
            self.start = self.end = self.canvas.snapped(at)
            self._swapped, self._middle = button == RIGHT, False

    def slide(self, step) -> None:
        self.start, self.end = self.start + step, self.end + step

    def move(self, at, buttons, keys, pressure):
        if self.start is None:
            return
        self.end, self._middle = self.canvas.snapped(at), "alt" in keys
        if "shift" in keys:
            self.end = straightened(self.start, at) if self.form() in shapes.LINES else squared(self.start, self.end)

    def _made(self) -> tuple:
        settings = self._settings()
        start = self.start * 2 - self.end if self._middle else self.start
        if settings["shape"] in shapes.LINES:
            place, size = start, self.end - start
        else:
            box = QRectF(start, self.end).normalized()
            place, size = box.topLeft(), box.bottomRight() - box.topLeft()
        settings.update(width=size.x(), height=size.y())
        return settings, QTransform.fromTranslate(place.x(), place.y())

    def release(self, at, button, keys, pressure):
        if self.start is None:
            return
        settings, matrix = self._made()
        small = max(abs(settings["width"]), abs(settings["height"])) * self.canvas.scale < 3
        self.start, self._swapped = None, False
        if not small:
            self._made_of(shapes.SHAPES.get(settings["shape"], "Shape"), settings, matrix)

    def cancel(self):
        old, self.start, self._swapped = self.start, None, False
        return old is not None

    def finish(self):
        self.cancel()

    def key(self, key, keys):
        if self.name == "shape" and key == Qt.Key.Key_A and keys in ("", "shift") and not self.is_busy():
            names = list(shapes.SHAPES)
            self.session.set_option(self.name, "shape", names[(names.index(self.value("shape")) + (-1 if keys else 1)) % len(names)])
            return True
        return super().key(key, keys)

    def _target(self):
        layer = super()._target()
        if self.start is not None or layer is None or layer.kind != "vector" or layer.content != "shape" or (
                layer.settings["shape"] in ("path", shapes.CUSTOM) or (layer.settings["shape"] in shapes.LINES) != (self.form() in shapes.LINES)):
            return None
        return layer if self.name == "shape" or layer.settings["shape"] == self.form() else None

    def draw(self, p):
        if self.start is None:
            return
        settings, matrix = self._made()
        painted(p, (matrix * self.canvas.screen_transform()).map(shapes.shape_path(settings)))
        box = self.canvas.to_screen_rect(matrix.mapRect(QRectF(0, 0, settings["width"], settings["height"])).normalized())
        self.canvas.label(p, box.bottomRight(), f"{abs(round(settings['width']))} × {abs(round(settings['height']))}")


class _OneShape(Shape):
    only = "rect"
    settings = (_DRAWS, _FILL, _LINE, Setting("line_width", "Outline width", 8, "int", 1, 1000, "px", slider=False), _DASH)

    def form(self):
        return self.only

    def _more(self):
        return {}


class ShapeRect(_OneShape):
    name, label = "shape_rect", "Rectangle"
    settings = (*_OneShape.settings[:-1], Setting("radius", "Corner radius", 0, "int", 0, 4000, "px", slider=False), _DASH)

    def form(self):
        return "rounded" if self.value("radius") else "rect"

    def _more(self):
        return {"radius": float(self.value("radius"))}


class ShapeEllipse(_OneShape):
    name, label, only = "shape_ellipse", "Ellipse", "ellipse"


class ShapeTriangle(_OneShape):
    name, label, only = "shape_triangle", "Triangle", "triangle"


class ShapePolygon(_OneShape):
    name, label = "shape_polygon", "Polygon"
    settings = (*_OneShape.settings[:-1], Setting("sides", "Corners", 5, "int", 3, 60, slider=False),
                Setting("inner", "Star depth", 100, "int", 5, 100, "%", slider=False), _DASH)

    def form(self):
        return "star" if self.value("inner") < 100 else "polygon"

    def _more(self):
        return {"sides": self.value("sides"), "inner": self.value("inner") / 100}


class ShapeLine(_OneShape):
    name, label = "shape_line", "Line"
    settings = (_DRAWS, Setting("line_width", "Width", 8, "int", 1, 1000, "px", slider=False), Setting("arrow", "Arrowhead", False, "bool"), _DASH)

    def form(self):
        return "arrow" if self.value("arrow") else "line"


class ShapeCustom(_OneShape):
    name, label = "shape_custom", "Custom shape"
    settings = (_DRAWS, Setting("custom", "Shape", "heart", "outline"), *_OneShape.settings[1:])

    def form(self):
        return shapes.CUSTOM if self.value("custom").startswith(presets.OWN) else self.value("custom")

    def _more(self):
        found = presets.shape_of(self.value("custom"))
        return {"outline": tuple(tuple(e) for e in found["points"]), "radius": 40.0} if found else {"radius": 40.0}


class Pen(Following):
    name, label, content, step, closes = "pen", "Pen", "shape", "Path settings", True
    settings = (Setting("draw", "Draw", "path", "choice", choices=(("path", "Point by point"), ("line", "Line or curve"))),
                Setting("make", "Makes", "shape", "choice", choices=(("shape", "Shape layer"), ("selection", "Selection"))),
                Setting("line_width", "Width", 8, "int", 1, 1000, "px", slider=False), Setting("dash", "Line style", "solid", "choice", choices=tuple(shapes.DASHES.items())),
                Setting("begin", "Beginning", "flat", "choice", choices=tuple(shapes.ENDS.items())),
                Setting("ending", "End", "flat", "choice", choices=tuple(shapes.ENDS.items())),
                Setting("line", "Outline", True, "bool", more=True), Setting("fill", "Fill closed paths", True, "bool", more=True),
                Setting("as_pixels", "Draw on this layer", False, "bool", more=True))
    _LOOKS = (settings[0], Setting("make", "Makes", "shape", "choice", choices=(("path", "Path"), ("shape", "Shape layer"), ("selection", "Selection"))), *settings[2:])
    looks = {"photoshop": _LOOKS, "gimp": _LOOKS}
    _part = 0
    help = "Click for corners, drag for curves. Click the first point to close the path, Enter ends it. Right-click a point to remove it."
    lends = menu = False
    shaped_by = ("draw",)
    nodes: list = []
    _held = None
    _drawn = False
    _spot = None

    def enter(self):
        super().enter()
        self.nodes, self._held, self._spot = [], None, None

    def is_busy(self):
        return bool(self.nodes) or self._held is not None

    def held(self):
        return self._held is not None

    def state(self):
        return tuple(self.nodes) or None

    def put(self, state):
        self.nodes, self._held, self._line = list(state or ()), None, None

    def _settings(self) -> dict:
        first, second = self.session.first.getRgb(), self.session.second.getRgb()
        return {**SHAPE_DEFAULTS, "shape": "path", "line_width": float(self.value("line_width")), "dash": self.value("dash"),
                "start": self.value("begin"), "end": self.value("ending"), "fill": second if self.value("fill") else None,
                "line": first if self.value("line") else None}

    def _target(self):
        layer = super()._target()
        good = layer is not None and layer.kind == "vector" and layer.content == "shape" and layer.settings["shape"] == "path"
        return layer if good and not self.nodes else None

    def _shown(self) -> tuple:
        layer = self._target()
        if self.nodes:
            return self.nodes, QTransform(), None
        parts = self._parts()
        if parts:
            self._part = min(self._part, len(parts) - 1)
            return parts[self._part][0], QTransform(), _KEPT
        return (layer.settings["points"], layer.shown_matrix(), layer) if layer is not None else ((), QTransform(), None)

    def _parts(self) -> list:
        document = self.document
        if document is None or not 0 <= document.path_at < len(document.paths):
            return []
        path = document.paths[document.path_at].path
        if self._known_path is None or self._known_path[0] is not path:
            self._known_path = path, shapes.nodes_of(path)
        return self._known_path[1]

    _known_path = None

    def _near(self, at):
        if not self.nodes and self._held is None:
            spot = self.canvas.to_screen(at)
            for i, (nodes, _closed) in enumerate(self._parts()):
                if any((self.canvas.to_screen(QPointF(*n[:2])) - spot).manhattanLength() < 10 for n in nodes):
                    self._part = i
                    break
        nodes, matrix, layer = self._shown()
        spot = self.canvas.to_screen(at)
        for part in (0, 2, 4):
            for i, node in enumerate(nodes):
                if part and node[part:part + 2] == node[:2]:
                    continue
                if (self.canvas.to_screen(matrix.map(QPointF(node[part], node[part + 1]))) - spot).manhattanLength() < 10:
                    return i, part, layer
        return None

    def over_handle(self) -> bool:
        if self._held is not None:
            return not self._drawn
        return self.canvas.pointer is not None and self._near(self.canvas.to_picture(self.canvas.pointer)) is not None

    def press(self, at, button, keys, pressure):
        near = self._near(at)
        if button == RIGHT and near is not None:
            self._remove(*near)
            return
        if button != LEFT:
            return
        at = self.canvas.snapped(at)
        if near is not None and (self.nodes and near[0] == 0 and near[1] == 0 and len(self.nodes) > 2 and self.value("draw") == "path"):
            self._finish(True)
            return
        if near is not None and (near[2] is not None or near[1] or near[0] < len(self.nodes) - 1 or self.value("draw") == "line"):
            self._held, self._drawn = near, False
            if keys == "alt" and near[1] == 0:
                self._turn(*near)
            return
        if self.value("draw") == "line" and self.nodes:
            self.finish()
        if self.value("as_pixels") and self.value("make") == "shape":
            self.document.paintable()
        if self.nodes and "shift" in keys:
            at = straightened(QPointF(*self.nodes[-1][:2]), at, 45)
        self.nodes = [*self.nodes, (at.x(), at.y()) * 3]
        self._spot, self._held, self._drawn = None, (len(self.nodes) - 1, 4, None), True

    def _turn(self, i, _part, layer) -> None:
        nodes = list(self._shown()[0])
        node = nodes[i]
        if node[2:4] != node[:2] or node[4:6] != node[:2]:
            nodes[i] = node[:2] * 3
        else:
            a, b = nodes[i - 1] if i else node, nodes[i + 1] if i + 1 < len(nodes) else node
            dx, dy = (b[0] - a[0]) / 6, (b[1] - a[1]) / 6
            nodes[i] = (*node[:2], node[0] - dx, node[1] - dy, node[0] + dx, node[1] + dy)
        self._held = None
        self._put(nodes, layer)

    def _remove(self, i, part, layer) -> None:
        nodes = list(self._shown()[0])
        if part:
            node = list(nodes[i])
            node[part:part + 2] = node[:2]
            nodes[i] = tuple(node)
        elif len(nodes) > 2 or layer is None:
            del nodes[i]
        self._put(nodes, layer)

    def _put(self, nodes, layer) -> None:
        if layer is _KEPT:
            parts, whole = list(self._parts()), QPainterPath()
            parts[self._part] = nodes, parts[self._part][1]
            for some, closed in parts:
                whole.addPath(shapes.drawn_path(some, closed))
            self.session.command("path_change", self.document.path_at, L("Change the path"), ("path", self.document.path_at), path=whole)
        elif layer is None:
            self.nodes = nodes
            if self._held is None:
                self.note(L("Change the path"))
        else:
            self.document.change_vector(layer, L("Change the path"), {**layer.settings, "points": tuple(nodes)}, merge=("path", layer.id))

    def move(self, at, buttons, keys, pressure):
        self._spot = QPointF(at)
        if self._held is None or not buttons & LEFT:
            return
        i, part, layer = self._held
        nodes, matrix, _layer = self._shown()
        nodes = list(nodes)
        if i >= len(nodes):
            return
        at = self.canvas.snapped(at)
        if self.value("draw") == "line" and self.nodes and len(self.nodes) == 1:
            start = QPointF(*self.nodes[0][:2])
            self._line = straightened(start, at) if "shift" in keys else at
            return
        node = list(nodes[i])
        spot = matrix.inverted()[0].map(at)
        x, y = spot.x(), spot.y()
        if part == 0:
            dx, dy = x - node[0], y - node[1]
            node = [v + (dy if n % 2 else dx) for n, v in enumerate(node)]
        else:
            if "shift" in keys:
                turned = straightened(QPointF(*node[:2]), QPointF(x, y), 45)
                x, y = turned.x(), turned.y()
            other = 6 - part
            smooth = keys != "alt" and (self.nodes and i == len(self.nodes) - 1 and self.value("draw") == "path" or self._opposite(node))
            node[part:part + 2] = x, y
            if smooth:
                node[other:other + 2] = 2 * node[0] - x, 2 * node[1] - y
        nodes[i] = tuple(node)
        self._put(nodes, layer)

    @staticmethod
    def _opposite(node) -> bool:
        a, b = QPointF(node[2] - node[0], node[3] - node[1]), QPointF(node[4] - node[0], node[5] - node[1])
        return (a + b).manhattanLength() < 0.01 * (1 + a.manhattanLength()) and a.manhattanLength() > 0

    _line = None

    def release(self, at, button, keys, pressure):
        self._held = None
        self._let_go()
        if self.nodes:
            self.note("" if self.noted is None else L("Change the path"))

    def _let_go(self) -> None:
        if self._line is not None:
            a, b, self._line = QPointF(*self.nodes[0][:2]), self._line, None
            if (b - a).manhattanLength() * self.canvas.scale < 4:
                self.nodes = []
                return
            third, last = a + (b - a) / 3, a + (b - a) * 2 / 3
            self.nodes = [(a.x(), a.y(), a.x(), a.y(), third.x(), third.y()), (b.x(), b.y(), last.x(), last.y(), b.x(), b.y())]
        elif self.value("draw") == "line" and len(self.nodes) == 1:
            self.nodes = []

    def double_click(self, at, button, keys, pressure):
        if self.nodes:
            self._finish(False)

    def _finish(self, closed: bool) -> None:
        nodes, self.nodes, self._held, self._line = tuple(self.nodes), [], None, None
        if nodes:
            self.closing(lambda: self._make(nodes, closed))

    def _make(self, nodes: tuple, closed: bool) -> None:
        if len(nodes) < 2:
            return
        if self.value("make") == "path":
            self.session.command("path_drawn", nodes, closed)
            return
        if self.value("make") == "selection":
            document = self.document
            path = shapes.drawn_path(nodes, True)
            document.select(sel.from_path(document.width, document.height, path, True), L("Select"))
            return
        settings = {**self._settings(), "points": nodes, "closed": closed}
        if not closed or not settings["fill"] and not settings["line"]:
            settings["line"] = settings["line"] or self.session.first.getRgb()
        self._made_of("Path", settings, QTransform())

    def finish(self):
        self._finish(False)

    def cancel(self):
        old, self.nodes, self._held, self._line = self.nodes, [], None, None
        return bool(old)

    def key(self, key, keys):
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.nodes:
            self.finish()
            return True
        if key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete) and self.nodes:
            self.nodes = self.nodes[:-1]
            self.note(L("Change the path"))
            return True
        return super().key(key, keys)

    def draw(self, p):
        nodes, matrix, layer = self._shown()
        if not nodes:
            return
        whole = matrix * self.canvas.screen_transform()
        path = whole.map(shapes.drawn_path(nodes, self._parts()[self._part][1] if layer is _KEPT else layer is not None and bool(layer.settings.get("closed"))))
        if self._line is not None:
            path.moveTo(whole.map(QPointF(*nodes[0][:2])))
            path.lineTo(self.canvas.to_screen(self._line))
        elif self.nodes and self._spot is not None and self._held is None and self.value("draw") == "path":
            last = nodes[-1]
            path.moveTo(whole.map(QPointF(*last[:2])))
            end = self.canvas.to_screen(self._spot)
            path.cubicTo(whole.map(QPointF(*last[4:6])), end, end)
        painted(p, path)
        for node in nodes:
            at = whole.map(QPointF(*node[:2]))
            for part in (2, 4):
                if node[part:part + 2] != node[:2]:
                    spot = whole.map(QPointF(*node[part:part + 2]))
                    arm = QPainterPath(at)
                    arm.lineTo(spot)
                    painted(p, arm)
                    knob(p, spot, round_=True)
            knob(p, at, full=True)


class Text(Following):
    name, label, content, step, closes = "text", "Text", "text", "Text settings", True
    settings = (Setting("family", "Font", "Arial", "font"), Setting("size", "Size", 200, "int", 4, 6000, "px", slider=False),
                Setting("bold", "Bold", False, "bool"), Setting("italic", "Italic", False, "bool"),
                Setting("underline", "Underline", False, "bool"), Setting("strikeout", "Strikethrough", False, "bool", more=True),
                Setting("align", "Align", "left", "choice", choices=(("left", "Left"), ("center", "Center"), ("right", "Right"))),
                Setting("spacing", "Letter spacing", 0, "int", -500, 2000, "px", slider=False, more=True),
                Setting("kerning", "Kerning", True, "bool", more=True),
                Setting("line_height", "Line height", 100, "int", 20, 400, "%", slider=False, more=True), _FILL, _LINE,
                Setting("line_width", "Outline width", 8, "int", 1, 1000, "px", slider=False, when=("line", (True,))))
    help = "Click to write. Click a text to change it. The chosen text follows changes of the settings and colors."
    _SAME = ("family", "bold", "italic", "underline", "strikeout", "align", "kerning")
    _quiet = False

    def __init__(self, session):
        super().__init__(session)
        self.layer = None
        self.box = None

    def pending(self):
        return self.layer is not None

    def _settings(self) -> dict:
        o = self.session.options[self.name]
        return {**TEXT_DEFAULTS, **{key: o[key] for key in self._SAME}, "size": float(o["size"]), "spacing": float(o["spacing"]),
                "line_height": o["line_height"] / 100, "fill": self.session.first.getRgb() if o["fill"] else None,
                "line": self.session.second.getRgb() if o["line"] else None, "line_width": float(o["line_width"])}

    def press(self, at, button, keys, pressure):
        if button != LEFT:
            return
        if self.layer is not None:
            self.finish()
        document = self.document
        for layer in reversed(document.layers()):
            if layer.kind == "vector" and layer.content == "text" and layer.visible and not layer.lock_pixels and QRectF(
                    layer.reach()).contains(at):
                document.active = layer
                document.layers_changed.emit()
                self.take_on(layer)
                self.write(layer, False)
                return
        layer = document.add_vector(L("Text"), "text", self._settings(), QTransform.fromTranslate(at.x(), at.y()), L("Text"))
        self.write(layer, True)

    def take_on(self, layer) -> None:
        s, session, o = {**TEXT_DEFAULTS, **layer.settings}, self.session, self.session.options[self.name]
        self._quiet = True
        try:
            for key in self._SAME:
                o[key] = s[key]
            for key, value in (("size", s["size"]), ("spacing", s["spacing"]), ("line_height", s["line_height"] * 100),
                               ("line_width", s["line_width"])):
                o[key] = round(value)
            o["fill"], o["line"] = bool(s["fill"]), bool(s["line"])
            if s["fill"]:
                session.set_first(QColor(*s["fill"]))
            if s["line"]:
                session.set_second(QColor(*s["line"]))
            session.options_changed.emit(self.name)
            self._known = self._settings()
        finally:
            self._quiet = False

    def write(self, layer, new: bool) -> None:
        from gui.skin_maker.panels import TextBox
        self.layer, self.new = layer, new
        self.box = TextBox(self.canvas, layer.settings["text"])
        self.box.changed.connect(self._typed)
        self.box.finished.connect(lambda: QTimer.singleShot(0, self.canvas, self.finish))
        self.box.dropped.connect(lambda: QTimer.singleShot(0, self.canvas, self.cancel))
        self.box.show_at(self.canvas.to_screen(QPointF(QRectF(layer.reach()).left(), QRectF(layer.reach()).bottom())))

    def _typed(self, text: str) -> None:
        if self.layer is not None:
            self.document.change_vector(self.layer, L("Text"), {**self.layer.settings, "text": text}, merge=("text", self.layer.id))

    def _target(self):
        return None if self._quiet else self.layer or super()._target()

    def finish(self):
        layer, self.layer = self.layer, None
        if self.box is not None:
            self.box.close_box()
            self.box = None
        if layer is None:
            return
        text = layer.settings["text"].strip()
        if not text and layer.parent is not None:
            self.document.remove(layer)
        elif text:
            name = " ".join(text.split())[:32]
            if layer.name != name and self.new:
                self.document.set_props(layer, L("Text"), name=name)
        self.canvas.setFocus()

    def cancel(self):
        if self.layer is None:
            return False
        self.finish()
        return True

    def cursor(self):
        return Qt.CursorShape.IBeamCursor
