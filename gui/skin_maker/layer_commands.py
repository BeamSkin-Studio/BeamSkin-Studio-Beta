from __future__ import annotations

from typing import Optional

from core.skin_maker import selection as sel
from core.skin_maker.blend import MODES
from core.skin_maker.document import Locked
from core.skin_maker.filters import FILTERS
from core.skin_maker.layers import AdjustLayer, GroupLayer, Layer, MaskLayer, PixelLayer, VectorLayer
from gui.skin_maker import dialogs
from gui.skin_maker.filter_dialog import AdjustDialog
from gui.skin_maker.kit import L
from gui.skin_maker.style_dialog import StyleDialog

ADJUST = "adjust:"
MODE = "mode:"


def rows(group: GroupLayer) -> list:
    out = []
    for layer in reversed(group.children):
        out.append(layer)
        if isinstance(layer, GroupLayer) and layer.open:
            out += rows(layer)
    return out


class LayerCommands:
    def _layer_actions(self) -> None:
        a = self._action
        a("layer_new", L("New layer"), self.new_layer, "add")
        a("layer_group", L("New group"), self.group, "folder")
        a("layer_ungroup", L("Ungroup"), self.ungroup)
        a("layer_duplicate", L("Duplicate layer"), self.duplicate, "duplicate")
        a("layer_via_copy", L("Layer via copy"), lambda: self.layer_via(False))
        a("layer_via_cut", L("Layer via cut"), lambda: self.layer_via(True))
        a("layer_delete", L("Delete layer"), self.delete_layer, "delete")
        a("layer_merge", L("Merge down"), self.merge, "merge")
        a("merge_visible", L("Merge visible"), lambda: self.merge_visible(False))
        a("stamp_visible", L("New layer from what is visible"), lambda: self.merge_visible(True))
        a("flatten", L("Flatten"), self.flatten)
        a("layer_rasterize", L("Rasterize"), self.rasterize)
        a("layer_rename", L("Rename layer"), lambda: self.layers.rename_active(), "rename")
        a("layer_properties", L("Layer properties..."), self.layer_properties, "properties")
        a("layer_hide", L("Show or hide the layer"), lambda: self._flip_prop("visible", L("Show or hide")))
        a("layer_lock", L("Lock the layer"), lambda: self._flip_prop("lock_pixels", L("Lock the layer")))
        a("layer_lock_alpha", L("Lock transparent areas"), lambda: self._flip_prop("lock_alpha", L("Lock transparent areas")))
        a("layer_up", L("Layer up"), lambda: self.shift_layer(1), "up")
        a("layer_down", L("Layer down"), lambda: self.shift_layer(-1), "down")
        a("layer_top", L("Layer to the top"), lambda: self.shift_layer(1 << 20))
        a("layer_bottom", L("Layer to the bottom"), lambda: self.shift_layer(-1 << 20))
        a("go_up", L("Choose the layer above"), lambda: self.go_to_layer(-1))
        a("go_down", L("Choose the layer below"), lambda: self.go_to_layer(1))
        a("go_top", L("Choose the top layer"), lambda: self.go_to_layer(-1 << 20))
        a("go_bottom", L("Choose the bottom layer"), lambda: self.go_to_layer(1 << 20))
        a("layer_clip", L("Clip to the layer below"), self.clip)
        a("layer_style", L("Layer style..."), self.layer_style, "style")
        a("mask_add", L("Add a mask"), lambda: self.add_mask("show" if self.session.document.selection is None else "selection"), "mask")
        a("mask_show", L("Add a mask that shows everything"), lambda: self.add_mask("show"), "mask")
        a("mask_hide", L("Add a mask that hides everything"), lambda: self.add_mask("hide"))
        a("mask_selection", L("Add a mask that shows the selection"), lambda: self.add_mask("selection"))
        a("mask_unselected", L("Add a mask that hides the selection"), lambda: self.add_mask("unselected"))
        a("mask_delete", L("Delete the mask"), self.delete_mask)
        a("mask_apply", L("Apply the mask"), self.apply_mask)
        a("mask_off", L("Switch the mask off"), self.switch_mask, "", True)
        a("mask_to_selection", L("Selection from the mask"), self.select_mask)
        a("layers_all", L("All layers"), self.choose_all)
        for name, (label, _mode) in MODES.items():
            a(MODE + name, f"{L('Blend mode')}: {L(label)}", lambda mode=name: self.blend(mode))
        a("mode_next", L("Next blend mode"), lambda: self.step_blend(1))
        a("mode_previous", L("Previous blend mode"), lambda: self.step_blend(-1))
        for f in FILTERS.values():
            if AdjustLayer.possible(f):
                a(ADJUST + f.id, L(f.label) + ("..." if f.params else ""), lambda name=f.id: self.add_adjustment(name))

    def new_layer(self) -> None:
        self.session.settle()
        document = self.session.document
        count = sum(1 for layer in document.layers() if layer.kind == "pixels")
        document.add_pixels(L("Layer {number}", number=count + 1), label=L("New layer"))

    def group(self) -> None:
        self.session.settle()
        document = self.session.document
        document.add_group(L("Group"), document.chosen())

    def ungroup(self) -> None:
        self.session.settle()
        document, group = self.session.document, self.session.document.active
        if not isinstance(group, GroupLayer):
            return
        with document.one_step(L("Ungroup")):
            children = list(group.children)
            for child in children:
                document.move(child, group.parent, group.parent.children.index(group))
            document.remove(group)
            if children:
                document.active = children[-1]
        document.layers_changed.emit()

    def duplicate(self) -> None:
        self.session.settle()
        document = self.session.document
        layers = document.chosen()
        with document.one_step(L("Duplicate layer")):
            made = [document.duplicate(layer, L("{name} copy", name=layer.name)) for layer in layers]
        if made:
            document.active, document.more = made[-1], made[:-1]
            document.layers_changed.emit()

    def layer_via(self, cut: bool) -> None:
        self.session.settle()
        document = self.session.document
        if document.selection is not None:
            document.layer_via(L("Layer {number}", number=sum(1 for one in document.layers() if one.kind == "pixels") + 1), cut,
                               L("Layer via cut") if cut else L("Layer via copy"))
        elif not cut:
            self.duplicate()

    def delete_layer(self, label: str = "") -> None:
        if self.session.tool.noted is None:
            self.session.tool.cancel()
        else:
            self.session.settle()
        document = self.session.document
        layers = document.chosen()
        with document.one_step(label or L("Delete layer")):
            for layer in layers:
                document.remove(layer, label or L("Delete layer"))

    def merge(self) -> None:
        self.session.settle()
        document = self.session.document
        layers = document.chosen()
        if len(layers) > 1:
            if not self._long(lambda: document.merge(layers, layers[-1].name), L("Merge layers")):
                self.session.message.emit(L("Artwork and paint mask layers cannot be merged with each other."), "info")
        elif layers and not self._long(lambda: document.merge_down(layers[0]), L("Merge down")):
            self.session.message.emit(L("There is no layer below that it can be merged with."), "info")

    def merge_visible(self, keep: bool) -> None:
        self.session.settle()
        document = self.session.document
        name = L("Background") if not keep else L("Visible")
        if not self._long(lambda: document.merge_visible(name, keep), L("Merge visible")):
            self.session.message.emit(L("No layer is visible."), "info")

    def flatten(self) -> None:
        self.session.settle()
        self._long(lambda: self.session.document.flatten(L("Background")), L("Flatten"))

    def rasterize(self) -> None:
        self.session.settle()
        document, layer = self.session.document, self.session.document.active
        if layer is not None and layer.styles:
            self._long(lambda: document.rasterize_styles(layer), L("Rasterize"))
        elif isinstance(layer, VectorLayer):
            self._long(lambda: document.rasterize(layer), L("Rasterize"))

    def _flip_prop(self, name: str, label: str) -> None:
        document = self.session.document
        layer = document.active
        if layer is not None:
            self.session.settle()
            self.set_props(label, **{name: not getattr(layer, name)})

    def set_props(self, label: str, **props) -> None:
        document = self.session.document
        layers = [layer for layer in document.chosen() if not (isinstance(layer, AdjustLayer) and "fill" in props)]
        if len(layers) == 1:
            document.set_props(layers[0], label, **props)
            return
        with document.one_step(label, ("several", *(layer.id for layer in layers), *sorted(props))):
            for layer in layers:
                document.set_props(layer, label, **{key: value for key, value in props.items()
                                                    if not (key == "mode" and value == "pass" and not isinstance(layer, GroupLayer))})

    def _tool_blends(self) -> bool:
        tool = self.session.tool
        return any(s.key == "mode" and s.default in MODES for s in tool.shown) if tool is not None else False

    def blend(self, mode: str) -> None:
        if self._tool_blends():
            self.session.set_option(self.session.tool.name, "mode", mode)
        elif self.session.document.active is not None:
            self.session.settle()
            self.set_props(L("Blend mode"), mode=mode)

    def step_blend(self, step: int) -> None:
        layer, names = self.session.document.active, list(MODES)
        if self._tool_blends():
            now = self.session.options[self.session.tool.name]["mode"]
        elif layer is not None:
            now = layer.mode
            if isinstance(layer, GroupLayer):
                names.insert(0, "pass")
        else:
            return
        self.blend(names[(names.index(now) + step) % len(names)] if now in names else names[0])

    def choose_all(self) -> None:
        self.session.settle()
        document = self.session.document
        layers = rows(document.root)
        if layers:
            if document.active not in layers:
                document.active = layers[0]
            document.more = [layer for layer in layers if layer is not document.active]
            document.layers_changed.emit()
            self.canvas.update()

    def layer_properties(self) -> None:
        self.session.settle()
        document, layer = self.session.document, self.session.document.active
        if layer is None:
            return
        sheet = dialogs.LayerDialog(self, document, layer)
        if sheet.exec():
            document.set_props(layer, L("Layer properties"), **sheet.values())

    def layer_style(self, name: str = "") -> None:
        self.session.settle()
        document, layer = self.session.document, self.session.document.active
        if layer is None or isinstance(layer, AdjustLayer):
            raise Locked("An adjustment layer has no styles." if layer is not None else "Select a layer first.")
        sheet = StyleDialog(self, layer, name)
        self._beside(sheet)
        done = sheet.ask()
        sheet.deleteLater()
        if done:
            document.set_props(layer, L("Layer style"), **sheet.result_props())

    def clip(self, layer: Optional[Layer] = None) -> None:
        self.session.settle()
        document = self.session.document
        layer = layer or document.active
        if layer is None:
            return
        if not layer.clip and layer.parent.children.index(layer) == 0:
            self.session.message.emit(L("There is no layer below to clip it to."), "info")
            return
        document.set_props(layer, L("Clip to the layer below"), clip=not layer.clip)

    def shift_layer(self, step: int) -> None:
        self.session.settle()
        document = self.session.document
        layers = document.chosen()
        with document.one_step(L("Move layer")):
            for layer in reversed(layers) if step > 0 else layers:
                last = len(layer.parent.children) - 1
                index = layer.parent.children.index(layer)
                to = max(0, min(last, index + step))
                if abs(step) > last and len(layers) > 1:
                    same = [one for one in layers if one.parent is layer.parent]
                    to = last - (len(same) - 1 - same.index(layer)) if step > 0 else same.index(layer)
                elif layer.parent.children[to] in layers and layer.parent.children[to] is not layer:
                    continue
                if to != index:
                    document.move(layer, layer.parent, to, L("Move layer"))

    def go_to_layer(self, step: int) -> None:
        document = self.session.document
        there = rows(document.root)
        if not there:
            return
        now = there.index(document.active) if document.active in there else 0
        self.session.settle()
        document.active = there[max(0, min(len(there) - 1, now + step))]
        document.layers_changed.emit()

    def edit_text(self, layer) -> None:
        self._use_tool("text")
        tool = self.session.tool
        tool.take_on(layer)
        tool.write(layer, False)

    def add_mask(self, how: str) -> None:
        self.session.settle()
        document, layer = self.session.document, self.session.document.active
        if layer is None:
            raise Locked("Select a layer first.")
        if layer.mask is not None:
            self.session.message.emit(L("This layer has a mask already."), "info")
            return
        label = L("Add a mask")
        with document.one_step(label):
            document.set_mask(layer, document.new_mask(how, layer), label)
            if how in ("selection", "unselected"):
                document.select(None, label)

    def delete_mask(self) -> None:
        self.session.settle()
        document, layer = self.session.document, self.session.document.active
        if layer is not None and layer.mask is not None:
            document.set_mask(layer, None, L("Delete the mask"))

    def apply_mask(self) -> None:
        self.session.settle()
        document, layer = self.session.document, self.session.document.active
        if isinstance(layer, PixelLayer) and layer.mask is not None:
            self._long(lambda: document.apply_mask(layer), L("Apply the mask"))

    def switch_mask(self, off: bool) -> None:
        document, layer = self.session.document, self.session.document.active
        if layer is not None and layer.mask is not None:
            document.set_props(layer, L("Switch the mask off") if off else L("Switch the mask on"), mask_on=not off)

    def select_mask(self, layer: Optional[Layer] = None, mode: str = sel.REPLACE) -> None:
        self.session.settle()
        layer = layer or self.session.document.active
        if layer is not None and isinstance(layer.mask, MaskLayer):
            self._take_selection(layer.mask.selection(), mode, L("Selection from the mask"))

    def add_adjustment(self, name: str) -> None:
        self.session.settle()
        document, filter_ = self.session.document, FILTERS[name]
        values = {key: self._own_color(value) for key, value in filter_.defaults().items()}
        layer = document.add_adjustment(L(filter_.label), name, values)
        if self.session.profile.adjust_panel:
            self.show_panel("properties")
            return
        if filter_.params and not self._ask_adjustment(layer, True):
            document.undo()
            document.forget_undone()

    def _own_color(self, value):
        return {"first": self.session.first.name(), "second": self.session.second.name()}.get(value, value) if isinstance(value, str) else value

    def edit_adjustment(self, layer: AdjustLayer) -> None:
        self.session.settle()
        if self.session.profile.adjust_panel:
            self.show_panel("properties")
            return
        filter_ = FILTERS.get(layer.filter_id)
        if filter_ is None or not filter_.params:
            self.session.message.emit(L("This adjustment has no settings."), "info")
            return
        before = dict(layer.values)
        if self._ask_adjustment(layer, False):
            self.session.document.change_adjustment(layer, dict(layer.values), L(filter_.label), before)

    def _ask_adjustment(self, layer: AdjustLayer, new: bool) -> bool:
        sheet = AdjustDialog(self, layer, self._own_color)
        self._beside(sheet)
        done = sheet.ask()
        sheet.deleteLater()
        if done and new:
            self.session.document.touch(None, layer.channel, layer)
        return done

    def _long(self, work, label: str):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            return work()
        finally:
            QApplication.restoreOverrideCursor()

