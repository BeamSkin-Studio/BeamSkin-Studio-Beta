from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QPainterPath, QTransform

from core.skin_maker import depth
from core.skin_maker import brush as brushes
from core.skin_maker import brush_tips, gradients, ops
from core.skin_maker import selection as sel
from core.skin_maker.layers import MaskLayer
from gui.skin_maker.kit import L
from gui.skin_maker.tool_base import (LEFT, MODE, OPACITY, PANEL, PATTERN, PICTURE, RIGHT, SPOT_SETTINGS, Setting, SpotTool, Tool, knob, painted,
                                      restyled, straightened)

_PICTURE = Setting("picture", "Pattern", "large_checks", "pattern")
_SIZE = Setting("size", "Size", 60, "int", 1, 2000, "px", curved=True)
_HARD = Setting("hardness", "Hardness", 80, "int", 0, 100, "%")
_SOFT = Setting("hardness", "Hardness", 30, "int", 0, 100, "%")
_FLOW = Setting("flow", "Flow", 100, "int", 1, 100, "%")
_TIP = Setting("tip", "Brush shape", brush_tips.ROUND, "tip")
_SPACING = Setting("spacing", "Spacing", 12, "int", 1, 300, "%", slider=False, more=True)
_ROUND = Setting("roundness", "Roundness", 100, "int", 2, 100, "%", slider=False, more=True)
_ANGLE = Setting("angle", "Angle", 0, "int", -180, 180, "°", slider=False, more=True)
_CHANCE = (Setting("scatter", "Scatter", 0, "int", 0, 500, "%", slider=False, more=True),
           Setting("size_jitter", "Random size", 0, "int", 0, 100, "%", slider=False, more=True),
           Setting("angle_jitter", "Random angle", 0, "int", 0, 100, "%", slider=False, more=True),
           Setting("follow", "Turn with the stroke", False, "bool", more=True))
_VARIED = (Setting("fade", "Fades after", 0, "int", 0, 20000, "px", slider=False, more=True),
           Setting("fades", "What fades", "size", "choice", choices=(
               ("size", "Size"), ("flow", "Flow"), ("both", "Size and flow"), ("color", "Color of a gradient")), more=True),
           Setting("second_jitter", "Random second color", 0, "int", 0, 100, "%", slider=False, more=True),
           Setting("hue_jitter", "Random hue", 0, "int", 0, 100, "%", slider=False, more=True),
           Setting("saturation_jitter", "Random saturation", 0, "int", 0, 100, "%", slider=False, more=True),
           Setting("light_jitter", "Random brightness", 0, "int", 0, 100, "%", slider=False, more=True),
           Setting("flow_jitter", "Random flow", 0, "int", 0, 100, "%", slider=False, more=True))
_COLORS = Setting("colors", "Gradient", gradients.PRESETS[0][1], "gradient", more=True)
DYNAMICS = {"off": {}, "pressure_size": {"pressure_size": True}, "pressure_flow": {"pressure_opacity": True},
            "light_press": {"light_press": True}, "tapering": {"fades": ("size",)}, "fade_flow": {"fades": ("flow",)},
            "track": {"follow": True}, "speed": {"fast": ("size", "flow")}, "gradient": {"fades": ("color",)}, "random_color": {"chance_color": True},
            "confetti": {"chance_color": True, "size_jitter": 0.6, "angle_jitter": 1.0, "scatter": 1.0}}
_DYNAMICS = (Setting("dynamics", "Dynamics", "off", "choice", choices=(
                 ("off", "Dynamics off"), ("pressure_size", "Pressure: size"), ("pressure_flow", "Pressure: opacity"),
                 ("light_press", "Negative size: pressure"), ("tapering", "Fade tapering"), ("fade_flow", "Fade out"), ("track", "Track direction"),
                 ("speed", "Speed: size and opacity"), ("gradient", "Color from gradient"), ("random_color", "Random color"), ("confetti", "Confetti"))),
             Setting("fade_length", "Fade length", 400, "int", 1, 20000, "px", slider=False, when=(
                 "dynamics", ("tapering", "fade_flow", "gradient")), beside=True),
             Setting("repeat", "Repeat", "none", "choice", choices=(("none", "None"), ("loop", "Sawtooth wave"), ("triangle", "Triangular wave")),
                     when=("dynamics", ("tapering", "fade_flow", "gradient")), beside=True),
             Setting("colors", "Gradient", gradients.PRESETS[0][1], "gradient", when=("dynamics", ("gradient", "random_color", "confetti")), beside=True),
             Setting("scatter", "Jitter", 0, "int", 0, 500, "%"))
_SMOOTH = Setting("smoothing", "Smoothing", 0, "int", 0, 100, "%", slider=False, more=True)
_AIR = Setting("airbrush", "Airbrush: goes on while held", False, "bool", more=True)
_PRESS = Setting("pressure_size", "Pen pressure: size", True, "bool", more=True)
_PRESS2 = Setting("pressure_opacity", "Pen pressure: flow", False, "bool", more=True)


class BrushTool(Tool):
    kind = brushes.PAINT
    pencil = False
    label = "Brush"
    twin = ""
    _sizing = None
    _picking = False
    stroke = edit = None

    def enter(self):
        self.stroke = self.edit = None
        self._last = self._sizing = None

    def brush(self) -> brushes.Brush:
        o = self.session.options[self.name]

        def part(key, default=100):
            return o.get(key, default) / 100
        return brushes.Brush(**{**self._usual(o, part), **self._varied(o)})

    def _usual(self, o: dict, part) -> dict:
        return dict(
            size=o["size"], hardness=1.0 if self.pencil else part("hardness"), opacity=part("opacity"), flow=part("flow"),
            spacing=part("spacing", 12), roundness=part("roundness"), angle=o.get("angle", 0), pencil=self.pencil,
            pressure_size=o.get("pressure_size", False), pressure_opacity=o.get("pressure_opacity", False), tip=o.get("tip", brush_tips.ROUND),
            scatter=part("scatter", 0), size_jitter=part("size_jitter", 0), angle_jitter=part("angle_jitter", 0), follow=o.get("follow", False))

    def _varied(self, o: dict) -> dict:
        there, second = {s.key for s in self.shown}, self.session.second.getRgb()[:3]
        if "dynamics" in there:
            made = {"size_jitter": 0.0, "angle_jitter": 0.0, "follow": False, "pressure_size": False, "pressure_opacity": False,
                    **DYNAMICS[o["dynamics"]]}
            if made.get("scatter"):
                made["scatter"] = max(made["scatter"], o["scatter"] / 100)
            if "fades" in made:
                made.update(fade=float(o["fade_length"]), repeat=o["repeat"])
            return {**made, "colors": o["colors"], "second": second}
        if "hue_jitter" not in there:
            return {}
        jitters = {key: o[key] / 100 for key in ("second_jitter", "hue_jitter", "saturation_jitter", "light_jitter", "flow_jitter")}
        fades = {"both": ("size", "flow")}.get(o["fades"], (o["fades"],)) if o["fade"] else ()
        return {**jitters, "fade": float(o["fade"]), "fades": fades, "colors": o["colors"] if "color" in fades else (), "second": second}

    def _source(self, layer, second: bool):
        return {}

    def press(self, at, button, keys, pressure):
        mouse = self.mouse
        if button == RIGHT and "alt" in keys and self.stroke is None:
            self._sizing = (self.canvas.to_screen(at), self.value("size"), self.session.options[self.name].get("hardness"))
            return
        held = button == LEFT and mouse.pick and keys == mouse.pick
        if held and not self.twin or button == RIGHT and mouse.right_button != "second":
            if button == LEFT:
                self.session.tools["picker"].take(at, False)
                self._picking = True
            return
        if button not in (LEFT, RIGHT) or self.stroke is not None:
            return
        document = self.document
        layer = document.paintable()
        second = button == RIGHT
        color = self.session.second if second else self.session.first
        kind = self.session.tools[self.twin].kind if held else self.kind
        if kind == brushes.ERASE and (isinstance(layer, MaskLayer) or layer.lock_alpha):
            kind, color = brushes.PAINT, self.session.second
        if kind not in (brushes.PAINT, brushes.ERASE) and isinstance(layer, MaskLayer):
            layer.solidify()
        more = self._source(layer, second)
        if more is None:
            return
        self.edit = document.edit(layer, L(self.label))
        self.layer = layer
        self.stroke = brushes.Stroke(self.edit, self.brush(), kind, color, document.selection,
                                     self.session.options[self.name].get("mode", "normal"), layer.lock_alpha,
                                     mirror=self.session.mirrored(), pattern=self.pattern(second), **more)
        self._pull = QPointF(at)
        if "shift" in keys and self._last is not None:
            self._go(self._last, pressure)
        self._go(at, pressure)
        if self.session.options[self.name].get("airbrush"):
            self._timer = QTimer(self.canvas)
            self._timer.setInterval(50)
            self._timer.timeout.connect(self._stay)
            self._timer.start()

    _timer = None

    def _stay(self) -> None:
        if self.stroke is not None:
            self._show(self.stroke.stay())

    def _show(self, dirty) -> None:
        if not dirty.isEmpty():
            self.document.touch(dirty, self.layer.channel, self.layer)

    def _go(self, at, pressure):
        self._last, self._pressure = QPointF(at), pressure
        self._show(self.stroke.move_to(at.x(), at.y(), max(0.02, pressure)))

    def _resize(self, at) -> None:
        start, size, hardness = self._sizing
        way = self.canvas.to_screen(at) - start
        limit = next(s for s in self.settings if s.key == "size")
        self.session.set_option(self.name, "size", int(min(limit.high, max(limit.low, size + 2 * way.x() / self.canvas.scale))))
        if hardness is not None:
            self.session.set_option(self.name, "hardness", int(min(100, max(0, hardness - way.y() / 2))))

    def move(self, at, buttons, keys, pressure):
        if self._sizing is not None:
            self._resize(at)
        elif self._picking:
            self.session.tools["picker"].take(at, False)
        elif self.stroke is not None:
            lag = self.session.options[self.name].get("smoothing", 0) / 100
            self._aim = QPointF(at)
            if lag:
                self._pull += (QPointF(at) - self._pull) * (1 - 0.94 * lag ** 0.5)
                at = self._pull
            self._go(at, pressure)

    def release(self, at, button, keys, pressure):
        if self.stroke is not None and self.session.options[self.name].get("smoothing", 0) and self._pull != at:
            self._go(at, self._pressure)
        self._picking, self._sizing = False, None
        self.finish()

    def _over(self):
        if self._timer is not None:
            self._timer.stop()
            self._timer.deleteLater()
            self._timer = None
        edit, self.stroke, self.edit = self.edit, None, None
        return edit

    def finish(self):
        if self.stroke is not None:
            self._show(self.stroke.end())
            self._over().commit()

    def cancel(self):
        if self.stroke is None:
            return False
        self._over().cancel()
        return True

    def cursor(self):
        return Qt.CursorShape.CrossCursor if self.value("size") * self.canvas.scale < 6 else Qt.CursorShape.BlankCursor

    def reach(self):
        if self.session.options[self.name].get("smoothing") and self.stroke is not None:
            return None
        return self.value("size") * self.canvas.scale * (0.75 if self.session.options[self.name].get("tip", "round") != "round" else 0.5) + 12

    def draw(self, p):
        at = self.canvas.pointer if self._sizing is None else self._sizing[0]
        if at is None or self.canvas._space:
            return
        radius = self.value("size") * self.canvas.scale / 2
        if radius < 3:
            return
        o = self.session.options[self.name]
        path = QPainterPath()
        if o.get("tip", brush_tips.ROUND) == "square":
            path.addRect(-radius, -radius * o.get("roundness", 100) / 100, 2 * radius, 2 * radius * o.get("roundness", 100) / 100)
        else:
            path.addEllipse(QPointF(0, 0), radius, radius * o.get("roundness", 100) / 100)
        path = QTransform().translate(at.x(), at.y()).rotate(o.get("angle", 0)).map(path)
        if self.stroke is not None and o.get("smoothing"):
            path.moveTo(self.canvas.to_screen(self._pull))
            path.lineTo(at)
        painted(p, path)
        if radius > 14 and not self.session.profile.pointers:
            p.drawPoint(at)


class Brush(BrushTool):
    name = "brush"
    _plain = (_TIP, _SIZE, _HARD, OPACITY, _FLOW, MODE, _SPACING, _ROUND, _ANGLE, *_CHANCE, _SMOOTH, _AIR, _PRESS, _PRESS2)
    settings = (*_plain, *_VARIED, _COLORS)
    looks = {"paintnet": restyled((*_plain, PATTERN), "brush"),
             "gimp": (_TIP, _SIZE, _HARD, OPACITY, _FLOW, MODE, _SPACING, _ROUND, _ANGLE, *_DYNAMICS, _SMOOTH, _AIR)}
    help = "Drag to paint. Hold Shift and click for a straight line."


class Pencil(BrushTool):
    name, label, pencil = "pencil", "Pencil", True
    settings = (Setting("size", "Size", 4, "int", 1, 500, "px", curved=True), OPACITY, MODE)
    looks = {"photoshop": (_TIP, *settings, _SPACING, _ROUND, _ANGLE, *_CHANCE), "gimp": (_TIP, *settings, _SPACING, _ROUND, _ANGLE, *_DYNAMICS)}
    help = "Draws whole pixels without a soft edge."


class Airbrush(BrushTool):
    name, label = "airbrush", "Airbrush"
    settings = (_TIP, _SIZE, _SOFT, OPACITY, Setting("flow", "Flow", 15, "int", 1, 100, "%"), MODE, _SPACING, _ROUND, _ANGLE, *_DYNAMICS, _SMOOTH,
                Setting("airbrush", "Airbrush: goes on while held", True, "bool", more=True))
    help = "Drag to spray. It goes on while the button is held."


class PatternStamp(BrushTool):
    name, label = "pattern_stamp", "Pattern stamp"
    settings = (_TIP, _SIZE, _HARD, OPACITY, _FLOW, MODE, _PICTURE, _SPACING, _ROUND, _ANGLE, *_CHANCE, _SMOOTH, _PRESS, _PRESS2)
    help = "Drag to paint with a pattern."

    def pattern(self, second):
        return self.value("picture"), self.session.first if second else self.session.second


class Eraser(BrushTool):
    name, label, kind = "eraser", "Eraser", brushes.ERASE
    settings = (_TIP, _SIZE, _HARD, OPACITY, _FLOW, _SPACING, _ROUND, _ANGLE, *_CHANCE, _SMOOTH, _PRESS, _PRESS2)
    help = "Drag to make the layer transparent."


class MagicEraser(SpotTool):
    name, label, closes = "magic_eraser", "Magic eraser", False
    settings = (Setting("tolerance", "Tolerance", 24, "int", 0, 255), Setting("contiguous", "Only connected", True, "bool"),
                Setting("all_layers", "Look at all layers", False, "bool"), PANEL, OPACITY)
    help = "Click a color to erase what looks like it."

    def press(self, at, button, keys, pressure):
        document = self.document
        if button != LEFT or not document.rect.contains(math.floor(at.x()), math.floor(at.y())):
            return
        layer = document.paintable()
        self.begin(at, layer)
        try:
            area = self.found()
        finally:
            self._over()
        if document.selection is not None:
            area = sel.combine(document.selection, area, sel.INTERSECT)
        if area is not None and area.cells:
            hides = isinstance(layer, MaskLayer) or layer.lock_alpha
            self.session.apply(ops.FillOp(self.session.second if hides else QColor(0, 0, 0), area.bounds(), selection=area, keep_alpha=layer.lock_alpha,
                                          opacity=self.value("opacity") / 100, erase=not hides), L(self.label), layer)


class Smudge(BrushTool):
    name, label, kind = "smudge", "Smudge", brushes.SMUDGE
    settings = (_SIZE, _SOFT, Setting("flow", "Strength", 70, "int", 1, 100, "%"))
    help = "Drag to push the colors along."


class Blur(BrushTool):
    name, label, kind, twin = "blur_brush", "Blur brush", brushes.BLUR, "sharpen_brush"
    settings = (_SIZE, _SOFT, Setting("opacity", "Strength", 100, "int", 1, 100, "%"),
                Setting("radius", "Radius", 6, "int", 1, 100, "px", slider=False), _PRESS)
    help = "Drag to make it softer. Hold {hold} to do the opposite."

    def _source(self, layer, second):
        return {"how": {"radius": self.value("radius")}}


class Sharpen(Blur):
    name, label, kind, twin = "sharpen_brush", "Sharpen brush", brushes.SHARPEN, "blur_brush"
    settings = (_SIZE, _SOFT, Setting("opacity", "Strength", 60, "int", 1, 100, "%"),
                Setting("radius", "Radius", 2, "int", 1, 50, "px", slider=False), _PRESS)
    help = "Drag to make it crisper. Hold {hold} to do the opposite."


class Dodge(BrushTool):
    name, label, kind, twin = "dodge", "Dodge", brushes.DODGE, "burn"
    settings = (_SIZE, _SOFT, Setting("range", "Range", "midtones", "choice", choices=(
                    ("shadows", "Shadows"), ("midtones", "Midtones"), ("highlights", "Highlights"))),
                Setting("opacity", "Exposure", 40, "int", 1, 100, "%"), _FLOW, _PRESS)
    help = "Drag to make it lighter. Hold {hold} to do the opposite."

    def _source(self, layer, second):
        return {"how": {"range": self.value("range")}}


class Burn(Dodge):
    name, label, kind, twin = "burn", "Burn", brushes.BURN, "dodge"
    help = "Drag to make it darker. Hold {hold} to do the opposite."


class Sponge(BrushTool):
    name, label, kind = "sponge", "Sponge", brushes.SPONGE
    settings = (_SIZE, _SOFT, Setting("more", "Color", False, "choice", choices=((False, "Less color"), (True, "More color"))),
                Setting("opacity", "Strength", 50, "int", 1, 100, "%"), _FLOW, _PRESS)
    help = "Drag to make the colors weaker or stronger."

    def _source(self, layer, second):
        return {"how": {"more": self.value("more")}}


class Recolor(BrushTool):
    name, label, kind = "recolor", "Recolor", brushes.RECOLOR
    settings = (_SIZE, _HARD, Setting("tolerance", "Tolerance", 25, "int", 0, 100, "%"),
                Setting("sampling", "Replace", "once", "choice", choices=(("once", "The color you start on"), ("second", "The second color"))),
                Setting("shade", "Keep light and dark", True, "bool"), OPACITY, _PRESS)
    help = "Drag over a color to replace it with the first one. The right button does it the other way round."

    def _source(self, layer, second):
        to, old = (self.session.second, self.session.first) if second else (self.session.first, self.session.second)
        if self.value("sampling") == "once":
            at = self.canvas.to_picture(self.canvas.pointer)
            old = self.document.color_at(math.floor(at.x()), math.floor(at.y()), layer)
            if old is None:
                self.session.message.emit(L("There is no color to replace here on this layer."), "info")
                return None
        return {"how": {"from": old.getRgb()[:3], "to": to.getRgb()[:3], "tolerance": self.value("tolerance"), "shade": self.value("shade")}}


class HistoryBrush(BrushTool):
    name, label, kind = "history_brush", "History brush", brushes.CLONE
    settings = (_SIZE, _HARD, OPACITY, _FLOW, MODE, _PRESS)
    help = "Drag to paint back what was there before. The history panel shows from where."

    def _source(self, layer, second):
        was = self.document.earlier.get(layer.id)
        if was is None or (was.width, was.height) != (self.document.width, self.document.height):
            self.session.message.emit(L("This layer was not there at that point of the history."), "info")
            return None
        return {"source": was, "offset": (0, 0)}


class Clone(BrushTool):
    name, label, kind = "clone", "Clone stamp", brushes.CLONE
    settings = (_SIZE, _HARD, OPACITY, _FLOW, MODE, Setting("all_layers", "Look at all layers", False, "bool"),
                Setting("aligned", "Aligned", True, "bool", more=True), _PRESS)
    help = "Hold {hold} and click where to copy from, then paint."
    spot = offset = None

    def press(self, at, button, keys, pressure):
        if button == LEFT and keys == self.mouse.source:
            self.spot, self.offset = QPointF(at), None
            return
        super().press(at, button if button == LEFT or "alt" in keys else Qt.MouseButton.NoButton, keys, pressure)

    def _source(self, layer, second):
        if self.spot is None:
            self.session.message.emit(L("Hold {hold} and click where to copy from first.", hold=self.mouse.source.capitalize()), "info")
            return None
        at = self.canvas.to_picture(self.canvas.pointer)
        if self.offset is None or not self.value("aligned"):
            self.offset = (round(at.x() - self.spot.x()), round(at.y() - self.spot.y()))
        if self.value("all_layers") and not isinstance(layer, MaskLayer):
            return {"source": _Seen(self.document.snapshot(), layer.channel), "offset": self.offset, "how": {"onto": True}}
        return {"source": layer.surface.copy(), "offset": self.offset}

    def reach(self):
        return None

    def draw(self, p):
        super().draw(p)
        spot = self.spot
        if self.offset is not None and self.canvas.pointer is not None and (self.stroke is not None or self.value("aligned")):
            at = self.canvas.to_picture(self.canvas.pointer)
            spot = QPointF(at.x() - self.offset[0], at.y() - self.offset[1])
        if spot is not None:
            c = self.canvas.to_screen(spot)
            path = QPainterPath()
            for a, b in ((QPointF(-8, 0), QPointF(8, 0)), (QPointF(0, -8), QPointF(0, 8))):
                path.moveTo(c + a)
                path.lineTo(c + b)
            painted(p, path)


class _Seen:

    def __init__(self, picture, channel: str):
        self.picture, self.channel = picture, channel
        self.width, self.height, self.rect, self.bits = picture.width, picture.height, picture.rect, picture.bits
        self._tiles: dict = {}

    def read(self, area, level: int = 0):
        import numpy as np

        from core.skin_maker.tiles import TILE, keys_in, tile_rect
        out = np.zeros((area.height(), area.width(), 4), depth.kind(self.bits))
        for key in keys_in(area.intersected(self.rect)):
            if key not in self._tiles:
                self._tiles[key] = self.picture.tile(key, 0, self.channel, True)
            tile = self._tiles[key]
            if tile is not None:
                part = tile_rect(key).intersected(area)
                to, fro = part.translated(-area.topLeft()), part.translated(-key[0] * TILE, -key[1] * TILE)
                out[to.top():to.bottom() + 1, to.left():to.right() + 1] = tile[fro.top():fro.bottom() + 1, fro.left():fro.right() + 1]
        return out


class Heal(Clone):
    name, label, kind = "heal", "Healing brush", brushes.HEAL
    settings = (_SIZE, _HARD, OPACITY, Setting("all_layers", "Look at all layers", False, "bool"),
                Setting("aligned", "Aligned", True, "bool", more=True), _PRESS)
    help = "Hold {hold} and click where to copy from, then paint: the copy takes on the colors around it."


class SpotHeal(Heal):
    name, label = "spot_heal", "Spot healing brush"
    settings = (_SIZE, _HARD, Setting("all_layers", "Look at all layers", False, "bool"), _PRESS)
    help = "Click or drag over a spot to make it go away."

    def press(self, at, button, keys, pressure):
        self._at = at
        BrushTool.press(self, at, button if button == LEFT or "alt" in keys else Qt.MouseButton.NoButton, keys, pressure)

    def _source(self, layer, second):
        import numpy as np
        from PySide6.QtCore import QRect

        from core.skin_maker.tiles import straight
        at, size = self._at, max(8, self.value("size"))
        every = self.value("all_layers") and not isinstance(layer, MaskLayer)
        source = _Seen(self.document.snapshot(), layer.channel) if every else layer.surface.copy()
        half, step = math.ceil(size * 0.75), max(1, size // 24)
        x, y = math.floor(at.x()), math.floor(at.y())

        def seen(px, py):
            return straight(source.read(QRect(px - half, py - half, 2 * half, 2 * half))[::step, ::step]).astype(np.float32)
        axis = np.arange(0, 2 * half, step) - half + 0.5
        ring = np.hypot(axis[None], axis[:, None]) > size / 2
        here, best = seen(x, y), None
        for far in (1.6, 2.4, 3.4):
            for turn in range(12):
                dx, dy = (round(size * far * f(math.radians(turn * 30))) for f in (math.cos, math.sin))
                if not self.document.rect.contains(QRect(x + dx - half, y + dy - half, 2 * half, 2 * half)):
                    continue
                there = seen(x + dx, y + dy)
                if (there[..., 3] < 250).any() and not (here[ring][:, 3] < 250).any():
                    continue
                worth = float(np.abs(there - here)[ring].mean() + 0.5 * there[~ring].std() + far)
                if best is None or worth < best[0]:
                    best = worth, dx, dy
        if best is None:
            self.session.message.emit(L("There is no place near by to copy from. Use the healing brush instead."), "info")
            return None
        return {"source": source, "offset": (-best[1], -best[2]), **({"how": {"onto": True}} if every else {})}

    def draw(self, p):
        BrushTool.draw(self, p)


class Picker(Tool):
    name, label = "picker", "Color picker"
    settings = (Setting("reach", "Sample", 0, "choice", choices=((0, "One pixel"), (1, "3 × 3 average"), (2, "5 × 5 average"),
                                                                (5, "11 × 11 average"))),
                Setting("layer", "Only this layer", False, "bool"))
    looks = {"paintnet": (
        Setting("layer", "Sampling", False, "choice", look="menu", choices=((False, "Image"), (True, "Layer"))),
        Setting("reach", "Size", 0, "choice", look="menu", choices=(
            (0, "One pixel"), (1, "3 × 3 average"), (2, "5 × 5 average"), (5, "11 × 11 average"), (15, "31 × 31 average"), (25, "51 × 51 average"))),
        Setting("after", "After click", "stay", "choice", look="menu", choices=(
            ("stay", "Do not switch tool"), ("back", "Switch to previous tool"), ("pencil", "Switch to the pencil"))))}
    help = "Click on the picture or on the vehicle to take a color. The right button sets the second color."
    menu = False

    def take(self, at, second):
        document = self.document
        reach = self.session.options["picker"]["reach"]
        layer = document.active if self.session.options["picker"]["layer"] else None
        color = document.color_at(math.floor(at.x()), math.floor(at.y()), layer, self.session.channel, reach)
        if color is not None:
            (self.session.set_second if second else self.session.set_first)(color)

    def press(self, at, button, keys, pressure):
        self.move(at, button, keys, pressure)

    def move(self, at, buttons, keys, pressure):
        if buttons & (LEFT | RIGHT):
            self.take(at, not buttons & LEFT or keys == "alt")

    def release(self, at, button, keys, pressure):
        after = self.value("after") if self.session.profile.id in self.looks else "stay"
        if after != "stay":
            self.session.command("_use_tool", "pencil" if after == "pencil" else self.session.last_tool)

    def reach(self):
        return 2


class Bucket(SpotTool):
    name, label = "bucket", "Fill"
    settings = (Setting("tolerance", "Tolerance", 24, "int", 0, 255), OPACITY, MODE,
                Setting("contiguous", "Only connected", True, "bool"),
                Setting("all_layers", "Look at all layers", False, "bool"), PANEL)
    looks = {"paintnet": (SPOT_SETTINGS[0], PATTERN, *SPOT_SETTINGS[1:],
                          *restyled((MODE, OPACITY), "bucket")),
             "photoshop": (*PICTURE, *settings), "gimp": (*PICTURE, *settings)}
    help = "Click an area to fill it. The right button uses the second color."
    _area = None
    colored, shaped_by = True, (*SpotTool.FOUND_BY, "opacity", "mode", "pattern", "filled", "picture")

    def press(self, at, button, keys, pressure):
        mouse, live = self.mouse, self.session.profile.live_fill
        if button == LEFT and self.take_handle(at) or button not in (LEFT, RIGHT) or self._pull is not None:
            return
        if button == LEFT and mouse.pick and keys == mouse.pick:
            self.session.tools["picker"].take(at, False)
            return
        self.finish()
        document = self.document
        layer = document.paintable()
        if not document.rect.contains(math.floor(at.x()), math.floor(at.y())):
            return
        self._second, self._selection = button == RIGHT, document.selection
        self._global, self._every = "shift" in keys, live and "ctrl" in keys
        self.begin(at, layer)
        try:
            self._find()
            op = self._op()
            if op is not None and live:
                self._show(op)
                self.note()
                return
        except BaseException:
            self._over()
            raise
        self._over()
        if op is not None:
            self.session.apply(op, L("Fill"), layer)

    def _find(self) -> None:
        self._area = self.found()
        if self._selection is not None:
            self._area = sel.combine(self._selection, self._area, sel.INTERSECT)

    def _op(self):
        if self._area is None or not self._area.cells:
            return None
        return ops.FillOp(self.session.second if self._second else self.session.first, self._area.bounds(), selection=self._area,
                          opacity=self.value("opacity") / 100, mode=self.value("mode"), keep_alpha=self._layer.lock_alpha,
                          pattern=self.pattern(self._second))

    def _show(self, op) -> None:
        old, layer = self._layer.live, self._layer
        layer.live = op
        area = QRect() if op is None else op.region
        self.document.touch(area if old is None else area.united(old.region), layer.channel, layer)

    def again(self):
        if self._found_by() != self._known or self._spot != self.origin:
            self._known, self._spot = self._found_by(), self.origin
            self._find()
        self._show(self._op())
        if self._pull is None:
            self.note(L("Move") if self.noted is not None and self.noted[0][0] != self.origin else "")

    _spot = None

    def state(self):
        return None if self.origin is None else (
            self.origin, self._layer, self._cells, self._known, self._area, self._second, self._selection, self._global, self._every)

    def put(self, state):
        self.cancel()
        if state is not None:
            (self.origin, self._layer, self._cells, self._known, self._area, self._second, self._selection, self._global,
             self._every) = state
            self._spot = self.origin
            self._show(self._op())

    def begin(self, at, layer):
        super().begin(at, layer)
        self._spot = self.origin

    def pending(self):
        return self.origin is not None

    def finish(self):
        if self.origin is None:
            return
        if self._timer.isActive():
            self.again()
        op, layer = self._op(), self._layer
        self._over()

        def work():
            if op is not None and (layer.parent is not None or layer.kind == "mask"):
                self.session.apply(op, L(self.session.profile.tool_names.get(self.name, "Fill")), layer)
        self.closing(work)

    def _over(self):
        super()._over()
        self._layer.live, self._area = None, None

    def cancel(self):
        if self.origin is None:
            return False
        layer, op = self._layer, self._layer.live
        self._over()
        self.document.touch(None if op is None else op.region, layer.channel, layer)
        return True


class Gradient(Tool):
    closes = colored = True
    name, label = "gradient", "Gradient"
    settings = (Setting("stops", "Colors", gradients.PLAIN, "gradient"), Setting("kind", "Shape", "linear", "choice", choices=tuple(gradients.FORMS.items())),
                Setting("repeat", "Repeat", "none", "choice", choices=tuple(gradients.REPEATS.items())), OPACITY, MODE,
                Setting("reverse", "Reverse", False, "bool"), Setting("only_alpha", "Only transparency", False, "bool"))
    help = "Drag from the first color to the second. Drag its ends to adjust it, Enter applies it. Hold Shift for steps of 15°."
    start = end = None
    _held = ""
    _back = False
    _drawn = False

    def is_busy(self):
        return bool(self._held)

    def _near(self, at) -> str:
        if self.start is not None:
            spot = self.canvas.to_screen(at)
            for name, where in (("start", self.start), ("end", self.end), ("all", (self.start + self.end) / 2)):
                if (self.canvas.to_screen(where) - spot).manhattanLength() < 14:
                    return name
        return ""

    def over_handle(self) -> bool:
        if self._held:
            return not self._drawn
        return self.canvas.pointer is not None and bool(self._near(self.canvas.to_picture(self.canvas.pointer)))

    def pending(self):
        return self.start is not None

    def press(self, at, button, keys, pressure):
        if button not in (LEFT, RIGHT) or self._held:
            return
        if self.start is not None:
            name = self._near(at)
            if name:
                if button == RIGHT and name != "all":
                    self._back = not self._back
                    self._show()
                    self.note(L("Reverse"))
                else:
                    self._held, self._drawn, self._from = name, False, (QPointF(at), self.start, self.end)
                return
            self.finish()
        if button == RIGHT and self.mouse.right_button != "second":
            return
        self.layer = self.document.paintable()
        self.selection = self.document.selection
        self.start = self.end = self.canvas.snapped(at)
        self._held, self._drawn, self._back, self._from = "end", True, button == RIGHT, (QPointF(at), self.start, self.end)

    def _op(self):
        stops = gradients.resolved(self.value("stops"), self.session.first, self.session.second)
        return ops.GradientOp(self.value("kind"), self.start, self.end, stops, self.document.rect, self.value("reverse") != self._back,
                              self.value("repeat"), self.value("only_alpha"), selection=self.selection,
                              opacity=self.value("opacity") / 100, mode=self.value("mode"), keep_alpha=self.layer.lock_alpha)

    def _far(self) -> bool:
        return self.start is not None and (self.end - self.start).manhattanLength() * self.canvas.scale > 3

    def _show(self) -> None:
        self.layer.live = self._op() if self._far() else None
        self.document.touch(None if self.layer.live is None else self.layer.live.region, self.layer.channel, self.layer)

    def changed(self):
        if self.start is not None and not self._held:
            self._show()
            self.note()

    def state(self):
        return None if self.start is None else (self.start, self.end, self._back, self.layer, self.selection)

    def put(self, state):
        self.cancel()
        if state is not None:
            self.start, self.end, self._back, self.layer, self.selection = state
            self._show()

    def move(self, at, buttons, keys, pressure):
        if not self._held:
            return
        press, start, end = self._from
        if self._held == "all":
            self.start, self.end = start + (at - press), end + (at - press)
        else:
            other = end if self._held == "start" else start
            spot = straightened(other, at) if "shift" in keys else self.canvas.snapped(at)
            setattr(self, self._held, spot)
        self._show()

    def release(self, at, button, keys, pressure):
        if self._held:
            self._held = ""
            if not self._far() and self.noted is None:
                self.cancel()
            else:
                self.note("" if self.noted is None else L("Move"))

    def double_click(self, at, button, keys, pressure): pass

    def _over(self) -> None:
        self.start, self._held = None, ""
        self.layer.live = None

    def finish(self):
        if self.start is None:
            return
        op, layer, far = self._op(), self.layer, self._far()
        self._over()

        def work():
            if far and (layer.parent is not None or layer.kind == "mask"):
                self.session.apply(op, L("Gradient"), layer)
        self.closing(work)

    def cancel(self):
        if self.start is None:
            return False
        self._over()
        self.document.touch(None, self.layer.channel, self.layer)
        return True

    def key(self, key, keys):
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.start is not None:
            self.finish()
            return True
        return super().key(key, keys)

    def draw(self, p):
        if self.start is not None:
            a, b = self.canvas.to_screen(self.start), self.canvas.to_screen(self.end)
            path = QPainterPath(a)
            path.lineTo(b)
            painted(p, path)
            ends = [QColor(c) for _at, c in gradients.resolved(self.value("stops"), self.session.first, self.session.second)]
            back = self.value("reverse") != self._back
            for at, color in ((a, ends[-1 if back else 0]), (b, ends[0 if back else -1])):
                knob(p, at, round_=True)
                p.setBrush(QColor(color.red(), color.green(), color.blue()))
                p.drawEllipse(at, 5, 5)
            knob(p, (a + b) / 2)
