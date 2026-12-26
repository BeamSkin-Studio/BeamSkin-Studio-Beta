from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor

from core.skin_maker import ops
from core.skin_maker.document import Document, Locked
from core.skin_maker.layers import COLOR
from core.skin_maker.profiles import PHOTOSHOP, Profile
from core.skin_maker.tiles import keys_in
from gui.skin_maker.kit import Cancelled, L

MIRROR_OFF, MIRROR_CAR, MIRROR_VERTICAL, MIRROR_HORIZONTAL = "off", "car", "vertical", "horizontal"


class Session(QObject):
    document_changed = Signal()
    colors_changed = Signal()
    tool_changed = Signal()
    swatches_changed = Signal()
    presets_changed = Signal()
    options_changed = Signal(str)
    view_changed = Signal()
    message = Signal(str, str)
    hint = Signal(str)
    open_changed = Signal(bool)

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.document: Optional[Document] = None
        self.profile: Profile = PHOTOSHOP
        self.first, self.second = QColor("#ff6600"), QColor("#ffffff")
        self.tool = None
        self.tools: dict = {}
        self.options: dict = {}
        self.mirror = MIRROR_OFF
        self.surface = None
        self.channel = COLOR
        self.canvas = None
        self.panels: Callable = lambda: None
        self._was_open = False
        self.settlers: list = []
        self.command: Callable = lambda name, *args, **named: None
        self.run: Callable = lambda fn, label: fn(lambda done: None, lambda: False)

    def set_first(self, color: QColor) -> None:
        if color != self.first:
            self.first = QColor(color)
            self.colors_changed.emit()

    def set_second(self, color: QColor) -> None:
        if color != self.second:
            self.second = QColor(color)
            self.colors_changed.emit()

    def swap_colors(self) -> None:
        self.first, self.second = self.second, self.first
        self.colors_changed.emit()

    def use_tool(self, name: str) -> None:
        tool = self.tools.get(name)
        if tool is None or tool is self.tool:
            return
        if self.tool is not None:
            self.tool.leave()
        self.last_tool = self.tool.name if self.tool is not None else name
        self.tool = tool
        tool.enter()
        self.tool_changed.emit()
        self.tell_open()

    def settle(self) -> None:
        for keep in self.settlers:
            keep()
        if self.tool is not None:
            self.tool.finish()
            self.tell_open()

    def put_open(self, tool, noted: Optional[tuple]) -> None:
        if noted is None:
            tool.put(None)
        else:
            if tool is not self.tool:
                self.use_tool(tool.name)
            state, options, first, second = noted
            colors = first is not None and (first, second) != (self.first, self.second)
            self.options[tool.name].update(options)
            if colors:
                self.first, self.second = QColor(first), QColor(second)
            tool.put(state)
        tool.noted = noted
        if noted is not None:
            self.options_changed.emit(tool.name)
            if colors:
                self.colors_changed.emit()
        self.tell_open()

    def drop_open(self) -> None:
        if self.tool.noted is None:
            self.tool.cancel()
        while self.tool.noted is not None and self.document.undo():
            pass
        self.tell_open()

    def travel(self, position: int) -> None:
        for keep in self.settlers:
            keep()
        if self.tool.noted is None:
            self.settle()
        elif self.tool.held():
            return
        self.document.go_to(position)
        self.tell_open()
        if self.canvas is not None:
            self.canvas.update()

    def tell_open(self) -> None:
        now = self.tool is not None and self.document is not None and self.tool.closes and self.tool.is_open()
        if now != self._was_open:
            self._was_open = now
            self.open_changed.emit(now)

    def option(self, tool: str, key: str):
        return self.options[tool][key]

    def set_option(self, tool: str, key: str, value) -> None:
        if self.options[tool].get(key) != value:
            self.options[tool][key] = value
            self.options_changed.emit(tool)

    _digits = ("", 0.0)

    def digit(self, number: int, flow: bool) -> None:
        from time import monotonic
        text, when = self._digits
        text = text + str(number) if len(text) == 1 and monotonic() - when < 0.6 else str(number)
        self._digits = (text, monotonic())
        value = (int(text) or 100) if len(text) == 2 and text != "00" else (number or 10) * 10
        if len(text) == 2 and text[0] == "0":
            value = max(1, number)
        options = self.options.get(self.tool.name, {})
        key = "flow" if flow else "opacity"
        if key in options:
            self.set_option(self.tool.name, key, value)
        elif not flow:
            self.command("set_props", L("Layer opacity"), opacity=value / 100)

    def mirrored(self) -> Optional[Callable]:
        document = self.document
        if self.mirror == MIRROR_OFF or document is None:
            return None
        width, height = document.width, document.height
        if self.mirror == MIRROR_VERTICAL:
            return lambda x, y: [(width - x, y, 1.0, -1)]
        if self.mirror == MIRROR_HORIZONTAL:
            return lambda x, y: [(x, height - y, 1.0, -1)]
        surface = self.surface
        if surface is None:
            return None

        def across(x, y):
            found = surface.opposite(x / width, y / height)
            return [(found[0] * width, found[1] * height, found[2])] if found else []
        return across

    def guarded(self, fn: Callable, *args):
        try:
            return fn(*args)
        except Locked as e:
            self.message.emit(L(str(e)), "warning")
        except Cancelled:
            pass
        return None

    def apply(self, op, label: str, layer=None, shown=None) -> None:
        document = self.document
        layer = layer or document.paintable()
        if not op.slow and len(keys_in(op.region.intersected(document.rect))) <= 48:
            document.apply(op, label, layer)
            return
        old = layer.live
        layer.live = shown if op.slow else op
        document.touch(op.region, layer.channel, layer)
        tiles = None
        try:
            tiles = self.run(lambda progress, cancelled: ops.compute(op, layer.surface, progress, cancelled), label)
        finally:
            layer.live = old
            if tiles is None:
                document.touch(op.region, layer.channel, layer)
        if tiles is None:
            raise Cancelled()
        document.apply(op, label, layer, tiles)


def _texts():
    return (L("Select a layer first."), L("Select a layer inside the group to paint on it."),
            L("This is a text, shape or SVG layer. Rasterize it to paint on it."), L("This layer is locked."),
            L("This layer is hidden."), L("There is nothing to move on this layer."), L("Select something first."),
            L("This is an adjustment layer. Add a mask to it to paint where it works."), L("Nothing on this layer is selected."),
            L("An adjustment layer has no styles."))
