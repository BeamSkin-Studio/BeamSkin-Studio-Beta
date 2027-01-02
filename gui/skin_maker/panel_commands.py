from __future__ import annotations

import os
from dataclasses import replace
from typing import Optional

import numpy as np
from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainterPath, QTransform
from PySide6.QtWidgets import QCheckBox, QComboBox, QFileDialog

from core.skin_maker import adding, brush_tips, depth, presets, shapes, tracing
from core.skin_maker import brush as brushes
from core.skin_maker import selection as sel
from core.skin_maker.document import Locked
from core.skin_maker.foreign import ExtraChannel, SavedPath
from core.skin_maker.layers import SHAPE_DEFAULTS, AdjustLayer, GroupLayer, MaskLayer, VectorLayer
from core.skin_maker.styles import STYLES
from core.skin_maker.tiles import straight
from gui.skin_maker import dialogs
from gui.skin_maker.kit import L

ALIGN = (("left", "Align left edges", "align_left"), ("center", "Align horizontal centers", "align_center"), ("right", "Align right edges", "align_right"),
         ("top", "Align top edges", "align_top"), ("middle", "Align vertical centers", "align_middle"), ("bottom", "Align bottom edges", "align_bottom"))
_HOW = (("new", "New channel"), (sel.REPLACE, "Replace the channel"), (sel.ADD, "Add to the channel"), (sel.SUBTRACT, "Subtract from the channel"),
        (sel.INTERSECT, "Intersect with the channel"))
_LOAD = ((sel.REPLACE, "New selection"), (sel.ADD, "Add to the selection"), (sel.SUBTRACT, "Subtract from the selection"),
         (sel.INTERSECT, "Intersect with the selection"))


def _texts():
    return (L("Align left edges"), L("Align horizontal centers"), L("Align right edges"), L("Align top edges"), L("Align vertical centers"),
            L("Align bottom edges"), L("New channel"), L("Replace the channel"), L("Add to the channel"), L("Subtract from the channel"),
            L("Intersect with the channel"), L("New selection"), L("Add to the selection"), L("Subtract from the selection"),
            L("Intersect with the selection"))


class _ChannelDialog(dialogs.Sheet):

    def __init__(self, window, document, saves: bool, chosen: int):
        super().__init__(window, L("Save selection") if saves else L("Load selection"), L("OK"), 440)
        self.which = QComboBox()
        if saves:
            self.which.addItem(L("New channel"), -1)
        for i, channel in enumerate(document.channels):
            self.which.addItem(channel.name, i)
        self.which.setCurrentIndex(max(0, self.which.findData(chosen if not saves else -1)))
        self.row(L("Channel"), self.which)
        self.how = QComboBox()
        if saves:
            from PySide6.QtWidgets import QLineEdit
            self.name = QLineEdit(L("Channel {number}", number=len(document.channels) + 1))
            self.row(L("Name"), self.name)
        for key, label in _HOW[1:] if saves else _LOAD:
            if saves or key == sel.REPLACE or document.selection is not None:
                self.how.addItem(L(label), key)
        self.row(L("Operation"), self.how)
        self.inverted = QCheckBox(L("Inverted"))
        if not saves:
            self.rows.addWidget(self.inverted)
        else:
            def look():
                new = self.which.currentData() == -1
                self.name.setEnabled(new)
                self.how.setEnabled(not new)
            self.which.currentIndexChanged.connect(lambda _i: look())
            look()
        self.finish()


class PanelCommands:
    def _panel_actions(self) -> None:
        a = self._action
        a("pattern_new", L("New pattern..."), self.new_pattern)
        a("selection_save", L("Save selection..."), self.save_selection)
        a("selection_load", L("Load selection..."), self.load_selection)
        a("path_from_selection", L("Path from the selection"), self.path_from_selection)
        a("path_to_selection", L("Selection from the path"), self.path_to_selection)
        a("path_fill", L("Fill the path"), self.path_fill)
        a("path_stroke", L("Stroke the path with the brush"), self.path_stroke)
        a("path_shape", L("Shape layer from the path"), self.path_shape)
        a("shape_new", L("New custom shape..."), self.new_shape)
        for key, label, parts in (("all", L("All channels"), "rgb"), ("red", L("Red channel"), "r"), ("green", L("Green channel"), "g"),
                                  ("blue", L("Blue channel"), "b")):
            a(f"channel_{key}", label, lambda p=parts: self.docks["channels"].widget().choose_parts(p))
        a("mask_invert", L("Invert the mask"), self.mask_invert)
        a("mask_feather", L("Feather the mask..."), self.mask_feather)
        for key, label, sign in ALIGN:
            a(f"align_{key}", L(label), lambda k=key: self.align(k), sign)
        a("spread_across", L("Distribute horizontally"), lambda: self.spread(True), "spread_across")
        a("spread_down", L("Distribute vertically"), lambda: self.spread(False), "spread_down")

    def keep_preset(self, kind: str, item: dict, name: str) -> None:
        from gui.skin_maker.preset_panels import MINE
        there = next((one for one in presets.listed(kind) if one.name == MINE), None)
        sheet = dialogs.NameDialog(self, L("Name of the preset"), name if there is None else f"{name} {len(there.items) + 1}")
        if not sheet.exec():
            return
        try:
            presets.keep([presets.Found(kind, MINE, [{**item, "name": sheet.name.text().strip()}])], MINE)
        except OSError as e:
            self.session.message.emit(L("It could not be saved: {error}", error=e.strerror or str(e)), "error")
            return
        self.presets_changed({kind: 1})

    def keep_brush(self, options: dict) -> None:
        item, tip = {k: v for k, v in options.items() if k != "tip"}, options.get("tip", brush_tips.ROUND)
        if tip.startswith(brush_tips.OWN):
            item["frames"] = [np.array(frame) for frame in brush_tips._all(tip)]
        elif tip != brush_tips.ROUND:
            item["shape"] = tip
        self.keep_preset(presets.BRUSHES, item, L("Brush"))

    def drop_preset_set(self, one) -> None:
        self.plugins.remove_set(self, one)

    def add_preset_files(self, kind: str) -> None:
        every = " ".join(f"*{ext}" for ext, made in presets.ENDINGS.items() if made == kind)
        paths, _kind = QFileDialog.getOpenFileNames(self, L("Add files"), self.store.get("plugins_from", ""), L("Presets") + f" ({every} *.zip);;" + L("All files") + " (*)")
        if paths:
            self.store.set("plugins_from", os.path.dirname(paths[0]))
            self.plugins.add(self, [path for path in paths if adding.wanted(path)] or paths)

    def new_pattern(self) -> None:
        self.session.settle()
        document = self.session.document
        area = document.rect if document.selection is None else document.selection.bounds()
        if max(area.width(), area.height()) > 4096:
            self.session.message.emit(L("A pattern can be 4096 pixels wide and high at most. Select a smaller part first."), "info")
            return
        texels = straight(document.read(area, 0, self.session.channel))
        if not texels[..., 3].any():
            self.session.message.emit(L("There is nothing here to make a pattern from."), "info")
            return
        self.keep_preset(presets.PATTERNS, {"picture": np.ascontiguousarray(texels)}, L("Pattern"))

    def use_style(self, found: dict, _name: str = "", more: bool = False) -> None:
        self.session.settle()
        document, layers = self.session.document, [one for one in self.session.document.chosen() if not isinstance(one, AdjustLayer)]
        if not layers:
            raise Locked("Select a layer first." if document.active is None else "An adjustment layer has no styles.")
        made = {key: {**STYLES[key].defaults(), **values, "on": True} for key, values in found.items() if key in STYLES}
        for key, values in made.items():
            for p in STYLES[key].params:
                if p.kind == "color" and values.get(p.key) in ("first", "second"):
                    values[p.key] = getattr(self.session, values[p.key]).name()
        with document.one_step(L("Layer style")):
            for layer in layers:
                document.set_props(layer, L("Layer style"), styles={**layer.styles, **made} if more else made)

    def save_selection(self) -> None:
        self.session.settle()
        document = self.session.document
        if document.selection is None:
            raise Locked("Select something first.")
        if not document.channels:
            self.channel_new(True)
            return
        sheet = _ChannelDialog(self, document, True, -1)
        if not sheet.exec():
            return
        i = sheet.which.currentData()
        if i == -1:
            self.channel_new(True, sheet.name.text().strip())
            return
        channels = list(document.channels)
        made = sel.combine(channels[i].surface, document.selection, sheet.how.currentData())
        channels[i] = replace(channels[i], surface=(made or self._nothing()).copy())
        document.keep(L("Save selection"), channels=channels)

    def _nothing(self):
        from core.skin_maker.tiles import Surface
        return Surface(self.session.document.width, self.session.document.height, 1, self.session.document.bits)

    def load_selection(self, index: int = 0) -> None:
        self.session.settle()
        document = self.session.document
        if not document.channels:
            self.session.message.emit(L("There is no saved selection yet."), "info")
            return
        sheet = _ChannelDialog(self, document, False, index)
        if sheet.exec():
            made = document.channels[sheet.which.currentData()].surface.copy()
            if sheet.inverted.isChecked():
                made = sel.inverted(made)
            self._take_selection(made, sheet.how.currentData(), L("Load selection"))

    def channel_new(self, from_selection: bool, name: str = "") -> int:
        document = self.session.document
        names = {channel.name for channel in document.channels}
        number = 1
        while not name or name in names and number > 1:
            name, number = L("Channel {number}", number=number), number + 1
            if name in names:
                name = ""
        surface = document.selection.copy() if from_selection and document.selection is not None else self._nothing()
        document.keep(L("New channel"), channels=[*document.channels, ExtraChannel(name, surface)])
        return len(document.channels) - 1

    def channel_change(self, index: int, label: str, **what) -> None:
        document = self.session.document
        channels = list(document.channels)
        channels[index] = replace(channels[index], **what)
        document.keep(label, channels=channels)

    def channel_see(self, index: int, on: bool) -> None:
        document = self.session.document
        document.channels = [replace(c, visible=on) if i == index else c for i, c in enumerate(document.channels)]
        document.kept_changed.emit()

    def select_light(self, part: str, mode: str = sel.REPLACE) -> None:
        self.session.settle()
        document = self.session.document
        channel = self.session.channel
        from core.skin_maker.tiles import Surface, keys_in
        picture, made = document.snapshot(), Surface(document.width, document.height, 1, document.bits)

        def work(progress, _cancelled):
            keys = keys_in(document.rect)
            for i, key in enumerate(keys):
                texels = picture.tile(key, 0, channel, True)
                if texels is not None:
                    color = depth.fine(texels[..., :3])
                    value = color[..., {"b": 0, "g": 1, "r": 2}[part]] if len(part) == 1 else color @ np.float32([0.114, 0.587, 0.299])
                    if value.max() >= 1:
                        right, bottom = document.width - key[0] * 256, document.height - key[1] * 256
                        value = depth.with_bits(value, document.bits)
                        value[max(0, bottom):], value[:, max(0, right):] = 0, 0
                        made.put(key, value)
                progress((i + 1) / len(keys))
            return made
        self._take_selection(self.run_blocking(work, L("Select")), mode, L("Load selection"))

    def _self(self):
        return self

    def mask_invert(self) -> None:
        from core.skin_maker.ops import FilterOp
        self.session.settle()
        mask = self._mask_there()
        mask.solidify()
        self.session.apply(FilterOp("invert", {}, mask.surface, self.session.document.selection), L("Invert the mask"), mask)

    def mask_feather(self) -> None:
        self.session.settle()
        mask = self._mask_there()
        sheet = dialogs.AmountDialog(self, L("Feather the mask"), L("Radius"), self.store.get("mask_feather", 10), 1, 500)
        if sheet.exec():
            from core.skin_maker.ops import FilterOp
            self.store.set("mask_feather", sheet.box.value())
            mask.solidify()
            self.session.apply(FilterOp("blur", {"radius": float(sheet.box.value())}, mask.surface, self.session.document.selection), L("Feather the mask"), mask)

    def _mask_there(self) -> MaskLayer:
        layer = self.session.document.active
        if layer is None or layer.mask is None:
            raise Locked("This layer has no mask.")
        return layer.mask

    def channel_delete(self, index: int) -> None:
        document = self.session.document
        document.keep(L("Delete channel"), channels=[c for i, c in enumerate(document.channels) if i != index])

    def channel_load(self, index: int, mode: str = sel.REPLACE) -> None:
        self.session.settle()
        self._take_selection(self.session.document.channels[index].surface.copy(), mode, L("Load selection"))

    def _path(self) -> Optional[SavedPath]:
        document = self.session.document
        return document.paths[document.path_at] if document is not None and 0 <= document.path_at < len(document.paths) else None

    def _asked_path(self) -> QPainterPath:
        self.session.settle()
        chosen = self._path()
        if chosen is None:
            raise Locked("Choose a path first.")
        return chosen.path

    def path_keep(self, path: QPainterPath, label: str, name: str = "") -> None:
        document = self.session.document
        paths = [p for p in document.paths if name or not p.working]
        path = QPainterPath(path)
        with document.one_step(label):
            document.keep(label, paths=[*paths, SavedPath(name or L("Work path"), path, not name)])
        document.path_at = len(document.paths) - 1
        document.kept_changed.emit()

    def path_drawn(self, nodes: tuple, closed: bool) -> None:
        document, made = self.session.document, shapes.drawn_path(nodes, closed)
        chosen = self._path()
        if chosen is None:
            self.path_keep(made, L("Path"))
            return
        whole = QPainterPath(chosen.path)
        whole.addPath(made)
        self.path_change(document.path_at, L("Path"), path=whole)

    def path_change(self, index: int, label: str, merge=None, **what) -> None:
        document = self.session.document
        paths = list(document.paths)
        paths[index] = replace(paths[index], **what)
        document.keep(label, paths=paths, merge=merge)

    def path_delete(self, index: int) -> None:
        document = self.session.document
        document.keep(L("Delete path"), paths=[p for i, p in enumerate(document.paths) if i != index])
        document.path_at = -1
        document.kept_changed.emit()

    def path_from_selection(self) -> None:
        self.session.settle()
        selection = self.session.document.selection
        if selection is None:
            raise Locked("Select something first.")
        made = self.run_blocking(lambda _p, _c: tracing.path_of(selection), L("Path from the selection"))
        self.path_keep(made, L("Path from the selection"))

    def path_to_selection(self, mode: str = sel.REPLACE) -> None:
        path = self._asked_path()
        self.session.document.select_path(path, mode, True, L("Selection from the path"))

    def path_fill(self) -> None:
        from core.skin_maker.ops import PathOp
        path, document = self._asked_path(), self.session.document
        layer = document.paintable()
        self.session.apply(PathOp(path, document.rect, self.session.first, selection=document.selection, keep_alpha=layer.lock_alpha), L("Fill the path"), layer)

    def path_stroke(self) -> None:
        path, document = self._asked_path(), self.session.document
        layer = document.paintable()
        tool = self.session.tool if hasattr(self.session.tool, "brush") else self.session.tools["brush"]
        kind = brushes.ERASE if tool.kind == brushes.ERASE and not isinstance(layer, MaskLayer) else brushes.PAINT
        edit = document.edit(layer, L("Stroke the path with the brush"))
        try:
            for part in path.toSubpathPolygons(QTransform()):
                stroke = brushes.Stroke(edit, tool.brush(), kind, self.session.first, document.selection,
                                        self.session.options[tool.name].get("mode", "normal"), layer.lock_alpha, pattern=tool.pattern(False))
                for spot in part:
                    stroke.move_to(spot.x(), spot.y())
                edit = _Next(edit)
        except BaseException:
            _first(edit).cancel()
            raise
        _first(edit).commit()

    def path_shape(self) -> None:
        path, document = self._asked_path(), self.session.document
        parts = shapes.nodes_of(path)
        look = {**SHAPE_DEFAULTS, "fill": self.session.first.getRgb()}
        if len(parts) == 1:
            settings, matrix = {**look, "shape": "path", "points": tuple(parts[0][0]), "closed": parts[0][1]}, QTransform()
            if not parts[0][1]:
                settings.update(fill=None, line=self.session.first.getRgb(), line_width=float(self.session.options["pen"]["line_width"]))
        else:
            own, box = shapes.outline_of(path)
            settings, matrix = {**look, **own, "width": box.width(), "height": box.height()}, QTransform.fromTranslate(box.x(), box.y())
        document.add_vector(L("Path"), "shape", settings, matrix, L("Shape layer from the path"))

    def new_shape(self) -> None:
        self.session.settle()
        chosen, layer = self._path(), self.session.document.active
        if chosen is not None:
            path = chosen.path
        elif layer is not None and layer.kind == "vector":
            path = layer.shown_matrix().map(layer.path())
        else:
            self.session.message.emit(L("Choose a path, a shape layer or a text layer first."), "info")
            return
        own, box = shapes.outline_of(path)
        if box.isEmpty():
            return
        self.keep_preset(presets.SHAPES, {"points": [list(e) for e in own["outline"]], "wide": round(box.width() / box.height(), 4)}, L("Shape"))

    def place_layer(self, x: float, y: float, width: float, height: float) -> None:
        self.session.settle()
        change = self.session.document.transform()
        box = change.bounds
        if box.isEmpty():
            change.cancel()
            return
        scale = max(width, 0.01) / box.width(), max(height, 0.01) / box.height()
        change.set(QTransform.fromTranslate(-box.x(), -box.y()) * QTransform.fromScale(*scale) * QTransform.fromTranslate(x, y))
        change.commit(L("Scale") if abs(scale[0] - 1) + abs(scale[1] - 1) > 1e-6 else L("Move"))

    def _boxes(self) -> list:
        self.session.settle()
        document, out = self.session.document, []
        for layer in document.chosen():
            box = QRectF()
            for one in [layer, *layer.walk()] if isinstance(layer, GroupLayer) else [layer]:
                if not isinstance(one, (GroupLayer, AdjustLayer)):
                    box = box.united(_place(one))
            if not box.isEmpty():
                out.append((layer, box))
        if not out:
            raise Locked("There is nothing to move on this layer.")
        return out

    def _shifted(self, moves: list, label: str) -> None:
        document = self.session.document
        with document.one_step(label):
            kept = document.selection
            document.select(None, label)
            for layer, dx, dy in moves:
                if round(dx) or round(dy):
                    change = document.transform([layer])
                    change.set(QTransform.fromTranslate(round(dx), round(dy)))
                    change.commit(label)
            document.select(kept, label)

    def align(self, where: str) -> None:
        document, boxes = self.session.document, self._boxes()
        around = QRectF(document.rect)
        if document.selection is not None:
            around = QRectF(document.selection.bounds())
        elif len(boxes) > 1:
            around = QRectF()
            for _layer, box in boxes:
                around = around.united(box)
        to = {"left": lambda b: (around.left() - b.left(), 0), "right": lambda b: (around.right() - b.right(), 0),
              "center": lambda b: (around.center().x() - b.center().x(), 0), "top": lambda b: (0, around.top() - b.top()),
              "bottom": lambda b: (0, around.bottom() - b.bottom()), "middle": lambda b: (0, around.center().y() - b.center().y())}[where]
        self._shifted([(layer, *to(box)) for layer, box in boxes], L("Align"))

    def spread(self, across: bool) -> None:
        boxes = self._boxes()
        if len(boxes) < 3:
            self.session.message.emit(L("Select at least three layers to distribute them."), "info")
            return
        middle = (lambda b: b.center().x()) if across else (lambda b: b.center().y())
        boxes.sort(key=lambda one: middle(one[1]))
        first, last = middle(boxes[0][1]), middle(boxes[-1][1])
        moves = []
        for i, (layer, box) in enumerate(boxes):
            far = first + (last - first) * i / (len(boxes) - 1) - middle(box)
            moves.append((layer, far, 0) if across else (layer, 0, far))
        self._shifted(moves, L("Distribute"))


def _place(layer) -> QRectF:
    if not isinstance(layer, VectorLayer) or layer.content in ("svg", "smart"):
        return QRectF(layer.bounds())
    matrix, box = layer.shown_matrix(), layer.path().boundingRect()
    if layer.settings.get("line") is not None:
        half = layer.settings.get("line_width", 0) / 2
        box = box.adjusted(-half, -half, half, half)
    return matrix.mapRect(box)


class _Next:

    def __init__(self, edit):
        self.edit, self.surface, self._was = edit, edit.surface, {}

    def before(self, key):
        if key not in self._was:
            self._was[key] = self.surface.cells.get(key)
        cell = self._was[key]
        return None if cell is None else cell.array()

    def put(self, key, value) -> None:
        self.before(key)
        self.edit.put(key, value)


def _first(edit):
    while isinstance(edit, _Next):
        edit = edit.edit
    return edit
