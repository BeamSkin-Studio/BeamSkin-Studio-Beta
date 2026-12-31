from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Callable, Optional

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

from core.skin_maker import patterns
from core.skin_maker import selection as sel
from core.skin_maker.blend import MODES
from core.skin_maker.document import Step
from core.skin_maker.layers import MaskLayer
from core.skin_maker.tiles import Surface, make_cell
from gui.skin_maker.kit import L
from gui.skin_maker.session import Session

LEFT, RIGHT = Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton


@dataclass(frozen=True)
class Setting:
    key: str
    label: str
    default: object
    kind: str = "int"
    low: float = 0
    high: float = 100
    unit: str = ""
    choices: tuple = ()
    curved: bool = False
    slider: bool = True
    more: bool = False
    when: tuple = ()
    look: str = ""
    signs: tuple = ()
    say: str = "all"
    beside: bool = False


MODE = Setting("mode", "Mode", "normal", "choice", choices=tuple((name, label) for name, (label, _mode) in MODES.items()))
OPACITY = Setting("opacity", "Opacity", 100, "int", 1, 100, "%")


PANEL = Setting("panel", "Stop at body panel edges", True, "bool")
SPOT_SETTINGS = (
    Setting("contiguous", "Flood mode", True, "choice", look="menu", choices=((True, "Contiguous"), (False, "Global")),
            signs=("flood_near", "flood_all"), say="name"),
    Setting("percent", "Tolerance", 50, "int", 0, 100, "%", look="bar"),
    Setting("compare", "Tolerance alpha mode", sel.PREMULTIPLIED, "choice", look="menu", beside=True,
            choices=((sel.PREMULTIPLIED, "Premultiplied"), (sel.STRAIGHT, "Straight")), signs=("alpha_mixed", "alpha_apart"), say="sign"),
    Setting("all_layers", "Sampling", False, "choice", look="menu", choices=((True, "Image"), (False, "Layer")),
            signs=("sample_image", "sample_layer")), PANEL)
PATTERN = Setting("pattern", "Fill", patterns.SOLID, "choice", look="box", choices=patterns.NAMES)
PICTURE = (Setting("filled", "Fill with", "color", "choice", choices=(("color", "First color"), ("pattern", "Pattern"))),
           Setting("picture", "Pattern", "large_checks", "pattern", when=("filled", ("pattern",)), beside=True))
_BARS = {"hardness": "Hardness", "spacing": "Spacing", "tolerance": "Tolerance"}


def restyled(settings: tuple, tool: str) -> tuple:
    out = []
    for s in settings:
        if s.key == "size" and s.kind == "int" and tool != "text":
            s = replace(s, label="Brush size", look="size")
        elif s.key == "line_width" and tool in ("pen", "shape"):
            s = replace(s, label="Brush size", look="size")
        elif s.key in _BARS and s.unit == "%":
            s = replace(s, look="bar", more=False, high=min(s.high, 300))
        elif s.key == "mode" and s.kind == "choice":
            s = replace(s, label="Blend mode", look="menu", signs=("flask",), say="value")
        elif s.kind == "choice" and not s.look:
            s = replace(s, look="menu")
        elif s.key in ("opacity", "flow"):
            s = replace(s, more=True)
        out.append(s)
    first = ("size", "line_width", "hardness", "spacing", "pattern", "tolerance")
    return tuple(sorted(out, key=lambda s: first.index(s.key) if s.key in first else len(first)))


def painted(p: QPainter, shape, dashed: bool = False) -> None:
    for color, width in ((QColor(0, 0, 0, 150), 2.6), (QColor(255, 255, 255), 1.1)):
        p.setPen(QPen(color, width, Qt.PenStyle.DashLine if dashed and color.value() else Qt.PenStyle.SolidLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(shape)


def knob(p: QPainter, at: QPointF, full: bool = False, round_: bool = False) -> None:
    p.setPen(QPen(QColor(0, 0, 0), 1))
    p.setBrush(QColor("#2f9bff") if full else QColor(255, 255, 255))
    box = QRectF(at.x() - 4, at.y() - 4, 8, 8)
    p.drawEllipse(box) if round_ else p.drawRect(box)


def straightened(start: QPointF, at: QPointF, step: float = 15) -> QPointF:
    dx, dy = at.x() - start.x(), at.y() - start.y()
    turn = math.radians(round(math.degrees(math.atan2(dy, dx)) / step) * step)
    length = math.hypot(dx, dy)
    return QPointF(start.x() + length * math.cos(turn), start.y() + length * math.sin(turn))


def squared(start: QPointF, at: QPointF) -> QPointF:
    side = max(abs(at.x() - start.x()), abs(at.y() - start.y()))
    return QPointF(start.x() + math.copysign(side, at.x() - start.x()), start.y() + math.copysign(side, at.y() - start.y()))


class Tool:
    name = ""
    label = ""
    settings: tuple = ()
    looks: dict = {}
    closes = False
    help = ""
    open_help = ""
    menu = True
    lends = True

    def __init__(self, session: Session):
        self.session = session

    @classmethod
    def every_setting(cls) -> list:
        return [*cls.settings, *(s for shown in cls.looks.values() for s in shown)]

    @property
    def shown(self) -> tuple:
        profile = self.session.profile
        if profile.id in self.looks:
            return self.looks[profile.id]
        return restyled(self.settings, self.name) if profile.strip else self.settings

    def value(self, key: str):
        return self.session.options[self.name][key]

    def pattern(self, second: bool) -> tuple:
        other = self.session.first if second else self.session.second
        if any(s.key == "picture" for s in self.shown):
            return (self.value("picture"), other) if self.value("filled") == "pattern" else ()
        if not any(s.key == "pattern" for s in self.shown) or self.value("pattern") == patterns.SOLID:
            return ()
        return self.value("pattern"), self.session.first if second else self.session.second

    @property
    def document(self):
        return self.session.document

    @property
    def canvas(self):
        return self.session.canvas

    @property
    def mouse(self):
        return self.session.profile.mouse

    def enter(self): pass
    def leave(self): self.finish()
    def finish(self): pass
    def cancel(self) -> bool: return False
    def press(self, at, button, keys, pressure): pass
    def move(self, at, buttons, keys, pressure): pass
    def release(self, at, button, keys, pressure): pass
    def double_click(self, at, button, keys, pressure): self.press(at, button, keys, pressure)
    def changed(self): pass

    def key(self, key, keys) -> bool:
        ends = key == Qt.Key.Key_Escape
        if (self.session.profile.open_steps or self.noted is not None) and (ends or key in (Qt.Key.Key_Return, Qt.Key.Key_Enter)):
            return self._ended()
        return ends and self.cancel()

    def _ended(self) -> bool:
        if self.held():
            return self.noted is not None or self.cancel()
        if self.noted is not None or self.closes and self.is_open():
            self.finish()
            return True
        return self.cancel() or self._deselect()

    def _deselect(self) -> bool:
        if self.document is None or self.document.selection is None:
            return False
        self.document.select(None, L("Deselect"))
        return True

    def held(self) -> bool:
        return self.is_busy()

    noted: Optional[tuple] = None
    colored = False
    shaped_by: Optional[tuple] = None

    def state(self):
        return None

    def put(self, state) -> None:
        pass

    def note(self, label: str = "", merge=None, work: Optional[Callable] = None, cells=()) -> None:
        session = self.session
        if not session.profile.open_steps:
            return
        state, before = self.state(), self.noted
        options = session.options[self.name]
        now = None if state is None else (state, {key: options[key] for key in (options if self.shaped_by is None else self.shaped_by)},
                                          *((QColor(session.first), QColor(session.second)) if self.colored else (None, None)))
        if now == before and work is None:
            return
        if label:
            pass
        elif before is None:
            label = L(session.profile.tool_names.get(self.name, self.label))
        elif now is not None and now[2:] != before[2:]:
            label, merge = L("Change color"), ("open", self.name, "color")
        elif now is not None and now[1] != before[1]:
            label, merge = L("Change settings"), ("open", self.name, *(key for key in now[1] if now[1][key] != before[1].get(key)))
        with self.document.one_step(label or L("Move"), merge):
            if work is not None:
                work()
            self.document.push(Step(label, lambda: session.put_open(self, before), lambda: session.put_open(self, now), cells))
        self.noted = now

    def closing(self, work: Callable) -> None:
        before, self.noted = self.noted, None
        if before is None:
            work()
            return
        with self.document.one_step(L("Finish")):
            self.document.push(Step("", lambda: self.session.put_open(self, before), lambda: self.session.put_open(self, None)))
            work()

    def draw(self, p: QPainter): pass
    def cursor(self): return Qt.CursorShape.CrossCursor

    def is_busy(self) -> bool:
        return getattr(self, "stroke", None) is not None or getattr(self, "start", None) is not None

    def pending(self) -> bool:
        return self.is_busy()

    def is_open(self) -> bool:
        return self.pending()

    def reach(self) -> Optional[float]:
        return None


def cells_of(session, layer, all_layers: bool) -> Callable:
    document = session.document
    if all_layers or layer is None or layer.kind not in ("pixels", "mask"):
        picture, channel = document.snapshot(), _channel_of(session, layer)
        return lambda key: make_cell(picture.tile(key, 0, channel, True))
    if isinstance(layer, MaskLayer):
        layer.solidify()
    return layer.surface.copy().cells.get


def _channel_of(session, layer) -> str:
    return session.channel if layer is None or layer.kind == "group" else layer.channel


class SpotTool(Tool):
    origin = None
    _pull = None
    _pulls = 0
    _global = False
    _every = False
    closes = True
    FOUND_BY = ("tolerance", "percent", "compare", "contiguous", "all_layers", "panel")

    def __init__(self, session: Session):
        super().__init__(session)
        self._timer = QTimer(session)
        self._timer.setSingleShot(True)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._soon)
        self._cells: dict = {}
        self._known: tuple = ()

    def begin(self, at, layer) -> None:
        self.origin, self._layer, self._cells = QPointF(math.floor(at.x()) + 0.5, math.floor(at.y()) + 0.5), layer, {}
        for every in (False, True) if self.session.profile.live_fill else (self._looks_at_all(),):
            self._cells[every] = cells_of(self.session, self._layer, every)
        self._known = self._found_by()

    def _looks_at_all(self) -> bool:
        return self._every or self.value("all_layers")

    def _found_by(self) -> tuple:
        return tuple(self.session.options[self.name].get(key) for key in self.FOUND_BY)

    def found(self) -> Surface:
        session, document, canvas = self.session, self.document, self.canvas
        x, y = math.floor(self.origin.x()), math.floor(self.origin.y())
        width, height, cell_at = document.width, document.height, self._cells[self._looks_at_all()]
        options = session.options[self.name]
        near, inside = options.get("contiguous", False) and not self._global, None
        panels = session.panels() if near and options.get("panel") and canvas.template_on else None
        if panels is not None:
            inside = panels.area(panels.at(self.origin.x() / width, self.origin.y() / height), width, height)
        live = session.profile.live_fill
        how = {"way": options.get("compare", sel.EACH) if live else sel.EACH, "inside": inside}
        tolerance = self.value("percent" if live else "tolerance")
        if width * height <= 4096 * 2048:
            return sel.wand(cell_at, width, height, x, y, tolerance, near, **how)
        return session.run(lambda progress, cancelled: sel.wand(cell_at, width, height, x, y, tolerance, near, progress, **how),
                           L("Finding similar colors"))

    def _handle(self) -> QPointF:
        return self.canvas.to_screen(self.origin) + QPointF(17, 17)

    def take_handle(self, at) -> bool:
        if self.origin is None or (self._handle() - self.canvas.to_screen(at)).manhattanLength() > 15:
            return False
        self._pull = QPointF(at) - self.origin
        self._pulls += 1
        return True

    def move(self, at, buttons, keys, pressure):
        if self._pull is None:
            return
        spot = at - self._pull
        x = min(self.document.width - 1, max(0, math.floor(spot.x()))) + 0.5
        y = min(self.document.height - 1, max(0, math.floor(spot.y()))) + 0.5
        if (x, y) != (self.origin.x(), self.origin.y()):
            self.origin = QPointF(x, y)
            if self.document.width * self.document.height <= 4096 * 4096:
                self._timer.start()

    def release(self, at, button, keys, pressure):
        if self._pull is not None:
            self._pull = None
            self._timer.stop()
            self._soon()

    def _soon(self) -> None:
        if self.origin is not None:
            self.session.guarded(self.again)
            self.session.tell_open()
            self.canvas.update()

    def again(self) -> None:
        pass

    def changed(self):
        if self.origin is not None:
            self._timer.start()

    def double_click(self, at, button, keys, pressure):
        self.take_handle(at)

    def is_busy(self):
        return self._pull is not None

    def is_open(self):
        return self.origin is not None

    def _over(self) -> None:
        self._timer.stop()
        self.origin = self._pull = None
        self._cells = {}

    def key(self, key, keys):
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.origin is not None:
            self.finish()
            return True
        return super().key(key, keys)

    def over_handle(self) -> bool:
        at = self.canvas.pointer
        return self._pull is not None or (
            self.origin is not None and at is not None and (self._handle() - at).manhattanLength() <= 15)

    def cursor(self):
        return Qt.CursorShape.SizeAllCursor if self.over_handle() else Qt.CursorShape.CrossCursor

    def draw(self, p):
        if self.origin is None:
            return
        spot, at = self.canvas.to_screen(self.origin), self._handle()
        cross = QPainterPath()
        for dx, dy in ((5, 0), (0, 5)):
            cross.moveTo(spot - QPointF(dx, dy))
            cross.lineTo(spot + QPointF(dx, dy))
        painted(p, cross)
        p.setPen(QPen(QColor(0, 0, 0), 1))
        p.setBrush(QColor(255, 255, 255))
        p.drawRect(QRectF(at.x() - 8, at.y() - 8, 16, 16))
        arrows = QPainterPath()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            tip = at + QPointF(dx * 6, dy * 6)
            arrows.moveTo(at)
            arrows.lineTo(tip)
            arrows.moveTo(tip + QPointF(-dx * 2 + dy * 2, -dy * 2 + dx * 2))
            arrows.lineTo(tip)
            arrows.lineTo(tip + QPointF(-dx * 2 - dy * 2, -dy * 2 - dx * 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#1f5fa8"), 1.3))
        p.drawPath(arrows)
