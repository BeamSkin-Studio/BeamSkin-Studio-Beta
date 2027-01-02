from __future__ import annotations

from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QByteArray, QMimeData, QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainterPath, QTransform
from PySide6.QtWidgets import QApplication

from core.skin_maker import depth, formats, ops, plugins
from core.skin_maker import selection as sel
from core.skin_maker.compose import together
from core.skin_maker.document import Document, Locked
from core.skin_maker.filters import FILTERS
from core.skin_maker.layers import COLOR, PALETTE, AdjustLayer, GroupLayer, Layer, MaskLayer, PixelLayer, VectorLayer
from core.skin_maker.scripts.finding import is_panel, is_script
from core.skin_maker.tiles import MAX_SIDE, Surface, from_pixels, image_of, pixels_of
from core.user_errors import describe
from gui.confirmation_dialog import ask_choice
from gui.skin_maker import dialogs
from gui.skin_maker.filter_dialog import FilterDialog
from gui.skin_maker.kit import Cancelled, L
from gui.skin_maker.smart_commands import is_smart
from gui.skin_maker.tools import cells_of
from gui.widgets import notify

_CLIP = "application/x-beamskin-layer"
_LARGEST = 4096 * 4096
_ALL = 1 << 20


class Clip:

    def __init__(self, surface: Optional[Surface] = None, layers: tuple = (), foreign: bool = False, mask: Optional[Surface] = None):
        self._surface, self.layers, self.foreign, self.mask = surface, layers, foreign, mask
        self._box: Optional[QRect] = None

    @property
    def surface(self) -> Surface:
        if self._surface is None:
            first = self.layers[0]
            size = next(((one.surface.width, one.surface.height) if isinstance(one, PixelLayer) else (one.width, one.height)
                         for layer in self.layers for one in (layer, *(layer.walk() if isinstance(layer, GroupLayer) else ()))
                         if not isinstance(one, GroupLayer)), (1, 1))
            self._surface = together(list(self.layers), *size, first.channel)
        return self._surface

    def with_bits(self, bits: int) -> "Clip":
        if self.surface.bits == bits:
            return self
        return Clip(self.surface.with_bits(bits), foreign=self.foreign, mask=self.mask)

    @property
    def box(self) -> QRect:
        if self._box is None:
            self._box = self.surface.bounds()
        return self._box


class EditCommands:
    def _edit_actions(self) -> None:
        a = self._action
        a("undo", L("Undo"), self.undo, "undo")
        a("redo", L("Redo"), self.redo, "redo")
        a("step_back", L("Step back"), self.undo)
        a("cut", L("Cut"), lambda: self.copy(True), "cut")
        a("copy", L("Copy"), self.copy, "duplicate")
        a("copy_merged", L("Copy merged"), self.copy_merged)
        a("paste", L("Paste"), self.paste, "paste")
        a("paste_in_place", L("Paste in place"), lambda: self.paste("place"))
        a("paste_into", L("Paste into the selection"), lambda: self.paste("into"))
        a("paste_new_layer", L("Paste into a new layer"), lambda: self.paste("layer"))
        a("paste_new_image", L("Paste into a new picture"), lambda: self.paste("picture"))
        a("erase_selected", L("Erase"), self.erase)
        a("fill", L("Fill..."), self.fill_dialog, "bucket")
        a("fill_first", L("Fill with the first color"), lambda: self.fill(self.session.first))
        a("fill_second", L("Fill with the second color"), lambda: self.fill(self.session.second))
        a("fill_first_kept", L("Fill what is there with the first color"), lambda: self.fill(self.session.first, True))
        a("fill_second_kept", L("Fill what is there with the second color"), lambda: self.fill(self.session.second, True))
        a("stroke", L("Stroke..."), self.stroke_dialog)
        a("transform", L("Transform"), lambda: self.transform("free"), "move")
        a("transform_again", L("Transform again"), self.transform_again)
        a("transform_again_copy", L("Transform again with a copy"), lambda: self.transform_again(True))
        a("transform_skew", L("Skew"), lambda: self.transform("skew"))
        a("transform_distort", L("Distort"), lambda: self.transform("distort"))
        a("transform_perspective", L("Perspective"), lambda: self.transform("perspective"))
        a("flip_h", L("Flip horizontally"), lambda: self.turn(L("Flip horizontally"), -1, 1), "flip_h")
        a("flip_v", L("Flip vertically"), lambda: self.turn(L("Flip vertically"), 1, -1), "flip_v")
        a("turn_right", L("Rotate 90° clockwise"), lambda: self.turn(L("Rotate"), 1, 1, 90), "turn")
        a("turn_left", L("Rotate 90° counterclockwise"), lambda: self.turn(L("Rotate"), 1, 1, -90))
        a("turn_half", L("Rotate 180°"), lambda: self.turn(L("Rotate"), -1, -1))
        a("swap_colors", L("Swap the colors"), self.session.swap_colors, "swap")
        a("default_colors", L("Black and white colors"), self._default_colors)
        a("swap_active", L("Change the other color"), lambda: self.colors.switch())

        a("select_all", L("Select all"), self.select_all)
        a("deselect", L("Deselect"), lambda: self._select(None, L("Deselect")), "deselect")
        a("reselect", L("Reselect"), self.reselect)
        a("select_invert", L("Invert the selection"), self.invert_selection)
        a("select_layer", L("Select what is on the layer"), self.select_layer)
        a("color_range", L("Color range..."), self.color_range)
        a("feather", L("Feather..."), lambda: self.change_selection("feather"))
        a("expand", L("Expand..."), lambda: self.change_selection("expand"))
        a("contract", L("Contract..."), lambda: self.change_selection("contract"))
        a("border", L("Border..."), lambda: self.change_selection("border"))
        a("smooth", L("Smooth..."), lambda: self.change_selection("smooth"))
        a("sharpen_selection", L("Sharpen the edge"), lambda: self._changed_selection(L("Sharpen the edge"), sel.sharpened))
        a("holes", L("Remove holes"), lambda: self._changed_selection(L("Remove holes"), sel.without_holes))
        a("grow", L("Grow to similar colors"), lambda: self.select_alike(True))
        a("similar", L("Select similar colors"), lambda: self.select_alike(False))
        a("transform_selection", L("Transform the selection"), self.transform_selection)
        a("quick_mask", L("Paint the selection (quick mask)"), self.quick_mask, "quick_mask", True)

        a("image_size", L("Image size..."), lambda: self.resize_document(False))
        a("canvas_size", L("Canvas size..."), lambda: self.resize_document(True))
        a("crop", L("Crop to the selection"), self.crop, "crop")
        a("trim", L("Trim the empty edges"), self.trim)
        for name, text, step in (("image_right", L("Rotate the picture 90° clockwise"), (1, 1, 90)),
                                 ("image_left", L("Rotate the picture 90° counterclockwise"), (1, 1, 270)),
                                 ("image_half", L("Rotate the picture 180°"), (1, 1, 180)),
                                 ("image_flip_h", L("Flip the picture horizontally"), (-1, 1, 0)),
                                 ("image_flip_v", L("Flip the picture vertically"), (1, -1, 0))):
            a(name, text, lambda s=step, t=text: self._change_size(
                lambda progress, _c: self.session.document.turned_image(*s, t, progress), t))
        a("image_duplicate", L("Duplicate the picture"), self.duplicate_document)
        for bits in depth.BITS:
            a(f"bits_{bits}", L("{bits} bits per channel", bits=bits), lambda _on, bits=bits: self._set_bits(bits), "", True)
        a("colorable", L("Colorable skin (vehicle paints)"), self._set_colorable, "palette", True)

        a("repeat_filter", L("Repeat the last filter"), lambda: self.repeat_filter(False))
        a("reshow_filter", L("Last filter..."), lambda: self.repeat_filter(True))
        a("size_down", L("Smaller brush"), lambda: self._brush_size(False))
        a("size_up", L("Larger brush"), lambda: self._brush_size(True))
        a("size_down_far", L("Much smaller brush"), lambda: self._brush_size(False, 5))
        a("size_up_far", L("Much larger brush"), lambda: self._brush_size(True, 5))
        a("hardness_down", L("Softer brush"), lambda: self._brush_hardness(-25))
        a("hardness_up", L("Harder brush"), lambda: self._brush_hardness(25))
        for name, label, to in (("brush_next", "Next brush", 1), ("brush_previous", "Previous brush", -1), ("brush_first", "First brush", -_ALL),
                                ("brush_last", "Last brush", _ALL)):
            a(name, L(label), lambda by=to: self._step_brush(by))

    NEEDS = {
        "selection": ("deselect", "feather", "expand", "contract", "border", "smooth", "sharpen_selection", "holes", "grow", "similar",
                      "transform_selection", "crop", "zoom_selection", "paste_into", "stroke", "selection_save", "path_from_selection"),
        "path": ("path_to_selection", "path_fill", "path_stroke", "path_shape"),
        "channel": ("selection_load",),
        "layer": ("layers_all", "layer_duplicate", "layer_delete", "layer_merge", "layer_rename", "layer_properties", "layer_hide", "layer_lock",
                  "layer_lock_alpha", "layer_up", "layer_down", "layer_top", "layer_bottom", "go_up", "go_down", "go_top", "go_bottom",
                  "layer_clip", "layer_style", "smart_new", "flip_h", "flip_v", "turn_right", "turn_left", "turn_half", "transform", "transform_skew",
                  "transform_distort", "transform_perspective", "select_layer", "layer_via_copy", "layer_via_cut", "copy", "cut",
                  "fill", "fill_first", "fill_second", "fill_first_kept", "fill_second_kept", "erase_selected"),
        "plain": ("mask_show", "mask_hide"),
        "plain and selection": ("mask_selection", "mask_unselected"),
        "mask": ("mask_delete", "mask_off", "mask_to_selection", "mask_invert", "mask_feather"),
        "mask on pixels": ("mask_apply",),
        "raster": ("layer_rasterize",),
        "smart": ("smart_copy", "smart_edit", "smart_export", "smart_replace", "smart_layers"),
        "skin": ("to_project", "to_other_skin"),
        "group": ("layer_ungroup",),
        "last selection": ("reselect",),
        "last filter": ("repeat_filter", "reshow_filter"),
        "last transform": ("transform_again", "transform_again_copy"),
        "several documents": ("next_document", "previous_document"),
        "guides": ("guides_clear",),
        "undo": ("undo", "step_back"),
        "redo": ("redo",),
    }

    def _conditions(self) -> dict:
        document = self.session.document
        active, chosen = document.active, document.selection is not None
        mask = active is not None and active.mask is not None
        moving = self.session.tools["move"].change is not None
        return {
            "path": 0 <= document.path_at < len(document.paths), "channel": bool(document.channels), "selection": chosen, "layer": active is not None or document.quick is not None, "plain": active is not None and not mask,
            "plain and selection": active is not None and not mask and chosen, "mask": mask,
            "mask on pixels": mask and isinstance(active, PixelLayer),
            "raster": isinstance(active, VectorLayer) or active is not None and bool(active.styles),
            "smart": is_smart(active), "skin": self._inside_of(document)[0] is None and bool(document.info.get("car")),
            "group": isinstance(active, GroupLayer), "last selection": not chosen and document.last_selection is not None,
            "last filter": self._last_filter is not None and self._last_filter[0] in FILTERS,
            "last transform": self.session.tools["move"].last is not None, "several documents": len(self.documents) > 1,
            "guides": bool(document.guides), "undo": document.position > 0 or moving, "redo": document.position < len(document.steps)}

    def undo(self) -> None:
        tool = self.session.tool
        if tool.noted is None and tool.cancel():
            self.canvas.update()
            return
        self.session.travel(self.session.document.position - 1)

    def redo(self) -> None:
        self.session.travel(self.session.document.position + 1)

    _clip: Optional[Clip] = None

    def _keep(self, clip: Clip) -> None:
        self._clip = clip
        mime = QMimeData()
        mime.setData(_CLIP, QByteArray(str(id(clip)).encode()))
        box = clip.box if clip.layers and self._small(clip.layers) or not clip.layers else QRect()
        if 0 < box.width() * box.height() <= _LARGEST:
            mime.setImageData(image_of(np.ascontiguousarray(depth.as_bytes(clip.surface.read(box)))).copy())
        QGuiApplication.clipboard().setMimeData(mime)

    @staticmethod
    def _small(layers) -> bool:
        box = QRect()
        for layer in layers:
            box = box.united(layer.bounds())
        return box.width() * box.height() <= _LARGEST

    def copy(self, cut: bool = False) -> None:
        self.session.settle()
        document = self.session.document
        if document.selection is None and not document.on_mask and document.quick is None:
            layers = document.chosen()
            if not layers:
                raise Locked("Select a layer first.")
            self._keep(Clip(layers=tuple(layer.duplicate() for layer in layers)))
            if cut and self.session.profile.paste_into:
                self.erase()
            elif cut:
                self.delete_layer(L("Cut"))
            return
        source = document.quick or (document.active.mask if document.on_mask else document.active)
        if source is None or isinstance(source, (GroupLayer, AdjustLayer)):
            raise Locked("Select a layer first.")
        if isinstance(source, MaskLayer):
            source.solidify()
        surface, _box, _rest = document.lift(source.to_surface() if isinstance(source, VectorLayer) else source.surface)
        surface._trim()
        mask = document.selection
        if not surface.cells:
            self.session.message.emit(L("There is nothing to copy here on this layer."), "info")
            return
        self._keep(Clip(surface, mask=mask))
        if cut:
            self.erase(L("Cut"))

    def copy_merged(self) -> None:
        self.session.settle()
        document = self.session.document
        picture, channel, selection = document.snapshot(), self.session.channel, document.selection

        def work(_progress, _cancelled):
            whole = together([picture.root], picture.width, picture.height, channel)
            return whole if selection is None else document.lift(whole)[0]
        surface = self.run_blocking(work, L("Copy merged"))
        surface._trim()
        if surface.cells:
            self._keep(Clip(surface, mask=selection))
        else:
            self.session.message.emit(L("There is nothing to copy here."), "info")

    def _clipboard(self) -> Optional[Clip]:
        mime = QGuiApplication.clipboard().mimeData() or QMimeData()
        if self._clip is not None and bytes(mime.data(_CLIP)).decode() == str(id(self._clip)):
            return self._clip
        if mime.hasImage():
            image = QGuiApplication.clipboard().image()
            if not image.isNull():
                return Clip(from_pixels(pixels_of(image, 16 if image.depth() > 32 else 8)), foreign=True)
        elif mime.hasUrls():
            self.open_dropped([u.toLocalFile() for u in mime.urls() if u.isLocalFile()])
            return None
        self.session.message.emit(L("There is no picture to paste."), "info")
        return None

    def paste(self, how: str = "") -> None:
        self.session.settle()
        clip, document = self._clipboard(), self.session.document
        if clip is None:
            return
        if how == "picture":
            self._paste_picture(clip)
            return
        onto = self.session.profile.paste_into and how == ""
        if clip.layers and not onto and how != "into" and self._paste_layers(clip.layers):
            return
        if clip.box.isEmpty():
            self.session.message.emit(L("There is no picture to paste."), "info")
            return
        clip = clip.with_bits(document.bits)
        if self.session.profile.open_steps and how != "into":
            self._float(clip.surface, clip.mask, None if clip.foreign else clip.box.topLeft(), L("Paste"),
                        "" if onto and (isinstance(document.active, PixelLayer) or document.quick is not None) else L("Pasted"))
            return
        made = self._landed(clip, how == "place" or self.session.profile.paste_into)
        if onto and isinstance(document.active, PixelLayer) or onto and document.quick is not None:
            self._use_tool("move")
            self.session.tool.take(document.float_in(made), L("Paste"))
            return
        with document.one_step(L("Paste")):
            layer = document.add_pixels(L("Pasted"), made, L("Paste"))
            if how == "into" and document.selection is not None:
                document.set_mask(layer, document.new_mask("selection", layer), L("Paste"))
                document.on_mask = False
            if document.selection is not None:
                document.select(None, L("Deselect"))
        if self.session.profile.paste_into or how == "into":
            self._use_tool("move")

    def _float(self, surface: Surface, mask: Optional[Surface], place: Optional[QPoint], label: str, layer: str = "") -> bool:
        document, size = self.session.document, surface.bounds().size()
        if not layer:
            document.paintable()
        if not self._has_room(size.width(), size.height()):
            return False
        if mask is None:
            path = QPainterPath()
            path.addRect(QRectF(surface.bounds()))
            mask = sel.from_path(surface.width, surface.height, path, False)
        self._use_tool("move")
        with document.one_step(label):
            if layer:
                document.add_pixels(layer, None, label)
            if document.quick is None:
                document.select(None, L("Deselect"))
            self.session.tool.take(document.float_in(surface, self._place_for(size, place), mask), label)
        self.session.tell_open()
        return True

    def _place_for(self, size, place: Optional[QPoint]) -> QPoint:
        document, box = self.session.document, QRect(place or QPoint(0, 0), size)
        if not document.rect.contains(box):
            box.moveTopLeft(QPoint(document.width // 2 - size.width() // 2, document.height // 2 - size.height() // 2))
        seen = self.canvas.seen()
        if not seen.intersects(QRectF(box)):
            middle = seen.center()
            box.moveTopLeft(QPoint(max(0, min(round(middle.x() - size.width() / 2), document.width - size.width())),
                                   max(0, min(round(middle.y() - size.height() / 2), document.height - size.height()))))
        return box.topLeft()

    def _has_room(self, width: int, height: int) -> bool:
        document = self.session.document
        if width <= document.width and height <= document.height:
            return True
        size = max(width, document.width), max(height, document.height)
        text = L("It has {width} × {height} pixels, the canvas {canvas_width} × {canvas_height}. If the canvas keeps its size, you can "
                 "move and scale the picture first: what is outside of the canvas is only cut off when you finish.",
                 width=width, height=height, canvas_width=document.width, canvas_height=document.height)
        if size[0] * document.height != size[1] * document.width:
            text += " " + L("A larger canvas would have other proportions than before, and the skin would no longer fit the vehicle.")
        choices = [("keep", L("Keep canvas size"))]
        if max(size) <= MAX_SIDE:
            choices.insert(0, ("expand", L("Expand canvas")))
        choice = ask_choice(self, L("The picture is larger than the canvas"), text, choices, cancel_text=L("Cancel"))
        if choice == "expand":
            self._resize_canvas(size, QPointF(0, 0))
        return choice is not None

    def _resize_canvas(self, size: tuple, anchor: QPointF) -> None:
        document, old = self.session.document, self.session.document.rect
        with document.one_step(L("Canvas size")):
            self._change_size(lambda progress, _c: document.resized_canvas(*size, anchor, progress), L("Canvas size"))
            lowest = document.root.children[0] if document.root.children else None
            if not self.session.profile.open_steps or not isinstance(lowest, PixelLayer):
                return
            old.translate(round((size[0] - old.width()) * anchor.x()), round((size[1] - old.height()) * anchor.y()))
            inner, path = QPainterPath(), QPainterPath()
            inner.addRect(QRectF(old))
            path.addRect(QRectF(document.rect))
            new = sel.from_path(*size, path.subtracted(inner), False)
            if new.cells:
                self.session.apply(ops.FillOp(self.session.second, new.bounds(), selection=new), L("Canvas size"), lowest)

    def _paste_layers(self, layers: tuple) -> bool:
        document, made = self.session.document, []
        for layer in layers:
            if isinstance(layer, VectorLayer) and layer.mask is None:
                new = VectorLayer(layer.name, layer.content, layer.settings, layer.matrix, document.width, document.height)._take_props(layer)
            else:
                one = next((c for c in (layer, *(layer.walk() if isinstance(layer, GroupLayer) else ())) if not isinstance(c, GroupLayer)), None)
                size = (one.surface.width, one.surface.height) if isinstance(one, PixelLayer) else (
                    (one.width, one.height) if one is not None else (document.width, document.height))
                if size != (document.width, document.height):
                    return False
                new = layer.duplicate()
            made.append(new)
        with document.one_step(L("Paste")):
            for new in made:
                document.insert(new, L("Paste"))
            document.more = made[:-1]
        document.layers_changed.emit()
        return True

    def _landed(self, clip: Clip, in_place: bool) -> Surface:
        document, box, surface = self.session.document, clip.box, clip.surface
        scale = min(1.0, document.width / box.width(), document.height / box.height())
        if scale < 1:
            matrix = (QTransform.fromTranslate(-box.x(), -box.y()) * QTransform.fromScale(scale, scale) * QTransform.fromTranslate(
                round((document.width - box.width() * scale) / 2), round((document.height - box.height() * scale) / 2)))
            return formats.placed(surface, document, matrix)
        if in_place and not clip.foreign:
            x, y = box.x(), box.y()
        else:
            if document.selection is not None:
                middle = QPointF(document.selection.bounds().center()) + QPointF(0.5, 0.5)
            else:
                middle = self.canvas.seen().center()
            x, y = round(middle.x() - box.width() / 2), round(middle.y() - box.height() / 2)
        x = max(0, min(x, document.width - box.width()))
        y = max(0, min(y, document.height - box.height()))
        if (x, y) == (box.x(), box.y()) and (surface.width, surface.height) == (document.width, document.height):
            return surface.copy()
        return formats.placed(surface, document, QTransform.fromTranslate(x - box.x(), y - box.y()))

    def _paste_picture(self, clip: Clip) -> None:
        box = clip.box
        if box.isEmpty():
            self.session.message.emit(L("There is no picture to paste."), "info")
            return
        document = Document(box.width(), box.height(), bits=clip.surface.bits)
        document.root.children[0].surface = from_pixels(clip.surface.read(box))
        document.root.children[0].name = L("Pasted")
        self.add_document(document, L("Untitled"))

    def _selected_area(self) -> QRect:
        document = self.session.document
        return document.rect if document.selection is None else document.selection.bounds()

    def erase(self, label: str = "") -> None:
        self.session.settle()
        document = self.session.document
        layer = document.paintable()
        if isinstance(layer, MaskLayer) or layer.lock_alpha:
            op = ops.FillOp(self.session.second, self._selected_area(), selection=document.selection, keep_alpha=layer.lock_alpha)
        else:
            op = ops.FillOp(QColor(0, 0, 0), self._selected_area(), selection=document.selection, erase=True)
        with document.one_step(label or L("Erase")):
            self.session.apply(op, label or L("Erase"), layer)
            if self.session.profile.open_steps and document.selection is not None:
                document.select(None, L("Deselect"))

    def fill(self, color: QColor, kept: bool = False, mode: str = "normal", opacity: float = 1.0, pattern: str = "") -> None:
        self.session.settle()
        document = self.session.document
        layer = document.paintable()
        self.session.apply(ops.FillOp(color, self._selected_area(), (pattern, self.session.second) if pattern else (),
                                      selection=document.selection, mode=mode, opacity=opacity,
                                      keep_alpha=layer.lock_alpha or kept), L("Fill"), layer)

    def _colors(self) -> tuple:
        return self.session.first, self.session.second

    def fill_dialog(self) -> None:
        self.session.settle()
        self.session.document.paintable()
        sheet = dialogs.FillDialog(self, self._colors, self.store.get("fill", {}))
        if sheet.exec():
            self.store.set("fill", sheet.values)
            v = sheet.values
            drawn = v["filled"] == "pattern"
            self.fill(self.session.first if drawn else sheet.color(), v["kept"], v["mode"], v["opacity"] / 100, v["picture"] if drawn else "")

    def stroke_dialog(self) -> None:
        self.session.settle()
        document = self.session.document
        layer, selection = document.paintable(), document.selection
        sheet = dialogs.StrokeDialog(self, self._colors, self.store.get("stroke", {}))
        if not sheet.exec():
            return
        self.store.set("stroke", sheet.values)
        v = sheet.values
        line = self.run_blocking(lambda _p, _c: sel.outline(selection, v["width"], v["where"]), L("Stroke"))
        if line.cells:
            self.session.apply(ops.FillOp(sheet.color(), line.bounds(), selection=line, mode=v["mode"], opacity=v["opacity"] / 100,
                                          keep_alpha=layer.lock_alpha or v["kept"]), L("Stroke"), layer)

    def transform(self, kind: str) -> None:
        self._use_tool("move")
        self.session.set_option("move", "kind", kind)
        self.session.tool.begin()
        self.canvas.update()

    def transform_again(self, copy: bool = False) -> None:
        self._use_tool("move")
        self.session.tool.again(copy)

    def transform_selection(self) -> None:
        self._use_tool("move_selection")
        self.session.tool.begin()
        self.canvas.update()

    def turn(self, label: str, sx: float, sy: float, degrees: float = 0) -> None:
        self.session.settle()
        document = self.session.document
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            document.turn(label, sx, sy, degrees)
        finally:
            QApplication.restoreOverrideCursor()

    def _default_colors(self) -> None:
        self.session.set_first(QColor(0, 0, 0))
        self.session.set_second(QColor(255, 255, 255))

    def _brush_size(self, up: bool, times: int = 1) -> None:
        name = self.session.tool.name
        if "size" not in self.session.options[name] or name == "text":
            return
        size = self.session.options[name]["size"]
        step = max(1, round(size * 0.12)) * times
        limit = next(s for s in self.session.tool.settings if s.key == "size")
        self.session.set_option(name, "size", int(min(limit.high, max(limit.low, size + (step if up else -step)))))

    def _step_brush(self, by: int) -> None:
        if any(s.key == "tip" for s in self.session.tool.shown):
            self.docks["brushes"].widget().step(by)

    def _brush_hardness(self, step: int) -> None:
        name = self.session.tool.name
        if "hardness" in self.session.options[name]:
            self.session.set_option(name, "hardness", min(100, max(0, self.session.options[name]["hardness"] + step)))

    _last_filter: Optional[tuple] = None

    def filter(self, name: str, values: Optional[dict] = None, ask: bool = True) -> None:
        if is_panel(FILTERS[name]):
            found = FILTERS[name]
            self.panels.open(found.owner, found.host["panel"], found.host["entry"])
            return
        self.session.settle()
        if is_script(FILTERS[name]):
            self._scripted(name, values, ask)
            return
        if FILTERS[name].host is not None:
            self._hosted(name, values, ask)
            return
        document = self.session.document
        layer = document.paintable()
        if isinstance(layer, MaskLayer):
            layer.solidify()
        label, shown = self.actions[name].text().removesuffix("..."), None
        if FILTERS[name].params and ask:
            sheet = FilterDialog(self, name, layer, values)
            self._beside(sheet)
            done = sheet.ask()
            op, shown, values = sheet.op(), sheet.shown, dict(sheet.values)
            sheet.deleteLater()
            if not done:
                return
        else:
            colors = (self.session.first.getRgb(), self.session.second.getRgb())
            values = dict(values if values is not None else FILTERS[name].defaults())
            op = ops.FilterOp(name, values, layer.surface, document.selection, colors)
        self._last_filter = (name, values)
        try:
            self.session.apply(op, label, layer, shown)
        except (Cancelled, Locked):
            raise
        except Exception as e:
            print(f"[WARNING] skin_maker: {name}: {type(e).__name__}: {e}")
            notify(self, L("“{name}” could not be applied.", name=label) + " " + (
                plugins.explain(e, FILTERS[name].owner) if FILTERS[name].owner else describe(e)), kind="error")

    def _beside(self, sheet) -> None:
        corner = self.canvas.mapToGlobal(self.canvas.rect().topRight())
        sheet.adjustSize()
        sheet.move(corner.x() - self.canvas.covered()[1] - sheet.width() - 24, corner.y() + 24)

    def repeat_filter(self, ask: bool) -> None:
        if self._last_filter is not None and self._last_filter[0] in FILTERS:
            self.filter(*self._last_filter, ask)

    def _select(self, selection: Optional[Surface], label: str) -> None:
        self.session.settle()
        self.session.document.select(selection, label)

    def select_all(self) -> None:
        document = self.session.document
        self._select(sel.from_rect(document.width, document.height, document.rect), L("Select all"))

    def reselect(self) -> None:
        document = self.session.document
        if document.selection is None and document.last_selection is not None:
            self._select(document.last_selection, L("Reselect"))

    def invert_selection(self) -> None:
        document = self.session.document
        if document.selection is None:
            self.select_all()
        else:
            self._select(sel.inverted(document.selection), L("Invert the selection"))

    def _changed_selection(self, label: str, make: Callable) -> None:
        self.session.settle()
        document = self.session.document
        old = document.selection
        if old is not None:
            document.select(self.run_blocking(lambda _p, _c: make(old), label), label)

    def change_selection(self, kind: str) -> None:
        self.session.settle()
        title, name, most, make = {
            "feather": (L("Feather"), L("Radius"), 1000, sel.feather), "expand": (L("Expand"), L("Pixels"), 500, sel.expand),
            "contract": (L("Contract"), L("Pixels"), 500, lambda old, by: sel.expand(old, -by)),
            "border": (L("Border"), L("Width"), 500, sel.outline), "smooth": (L("Smooth"), L("Radius"), 250, sel.smooth)}[kind]
        kept = dict(self.store.get("amounts", {}))
        first = kept.get(kind, 10)
        sheet = dialogs.AmountDialog(self, title, name, first if isinstance(first, int) else 10, 1, most)
        if not sheet.exec():
            return
        amount = kept[kind] = sheet.box.value()
        self.store.set("amounts", kept)
        self._changed_selection(title, lambda old: make(old, amount))

    def select_alike(self, contiguous: bool) -> None:
        self.session.settle()
        document, options = self.session.document, self.session.options["wand"]
        old, layer = document.selection, document.active
        if old is None:
            return
        cell_at = cells_of(self.session, layer, options["all_layers"])
        label = L("Grow to similar colors") if contiguous else L("Select similar colors")
        document.select(self.run_blocking(lambda progress, _c: sel.alike(old, cell_at, options["tolerance"], contiguous, progress), label), label)

    def color_range(self) -> None:
        self.session.settle()
        document = self.session.document
        sheet = dialogs.ColorRangeDialog(self, document, self._colors, self.session.channel, self.store.get("color_range", {}))
        if not sheet.exec():
            return
        self.store.set("color_range", sheet.values)
        cell_at = cells_of(self.session, document.active, True)
        what, fuzziness, old = sheet.what(), sheet.values["fuzziness"], document.selection

        def work(progress, cancelled):
            made = sel.by_color(cell_at, document.width, document.height, what, fuzziness, progress, cancelled)
            return made if made is None or old is None else sel.combine(old, made, sel.INTERSECT)
        document.select(self.run_blocking(work, L("Color range")), L("Color range"))

    def select_layer(self, layer: Optional[Layer] = None, mode: str = sel.REPLACE) -> None:
        self.session.settle()
        document = self.session.document
        layer = layer or document.active
        if layer is None or isinstance(layer, AdjustLayer):
            raise Locked("Select a layer first.")
        if isinstance(layer, GroupLayer):
            source = together([layer], document.width, document.height, self.session.channel)
        else:
            source = layer.to_surface() if isinstance(layer, VectorLayer) else layer.surface
        made = Surface(document.width, document.height, 1, source.bits)
        for key, cell in list(source.cells.items()):
            alpha = np.ascontiguousarray(cell.array()[..., 3])
            if alpha.any():
                made.put(key, alpha.copy())
        self._take_selection(made, mode, L("Select what is on the layer"))

    def _take_selection(self, made: Surface, mode: str, label: str) -> None:
        document = self.session.document
        document.select(sel.combine(document.selection, made, mode), label)
        if document.selection is None:
            self.session.message.emit(L("Nothing is selected: there is nothing on this layer."), "info")

    def quick_mask(self, on: bool) -> None:
        document = self.session.document
        if document is not None:
            self.session.settle()
            document.set_quick(on)

    def _change_size(self, work: Callable, label: str) -> None:
        self.session.settle()
        self.session.document.set_quick(False)
        self.run_blocking(work, label)()

    def resize_document(self, canvas: bool) -> None:
        self.session.settle()
        document = self.session.document
        sheet = dialogs.SizeDialog(self, document, canvas)
        if not sheet.exec():
            return
        size = (sheet.width_.value(), sheet.height_.value())
        if size == (document.width, document.height):
            return
        if canvas:
            self._resize_canvas(size, QPointF(*sheet.anchor))
        else:
            self._change_size(lambda progress, _c: document.resized_image(*size, progress), L("Image size"))

    def crop(self, area: Optional[QRect] = None) -> None:
        document = self.session.document
        if area is None and document.selection is not None:
            area = document.selection.bounds()
        if area is not None and not area.isEmpty() and area != document.rect:
            self._change_size(lambda progress, _c: document.cropped(area, progress), L("Crop"))

    def trim(self) -> None:
        self.session.settle()
        picture = self.session.document.snapshot()
        box = self.run_blocking(picture.filled_box, L("Trim the empty edges"))
        if box.isEmpty() or box == picture.rect:
            self.session.message.emit(L("There is nothing to trim: the picture is not empty at its edges."), "info")
        else:
            self.crop(box)

    def duplicate_document(self) -> None:
        self.session.settle()
        document = self.session.document
        self.add_document(document.twin(), L("{name} copy", name=document.name))

    def _set_bits(self, bits: int) -> None:
        document = self.session.document
        try:
            if document is not None and document.bits != bits:
                self.session.settle()
                label = L("{bits} bits per channel", bits=bits)
                self.run_blocking(lambda progress, _c: document.in_bits(bits, progress, label), label)()
        finally:
            self._update_actions()

    def _set_colorable(self, on: bool) -> None:
        document = self.session.document
        if document is None or document.colorable == on:
            return
        self.session.settle()
        document.colorable = on
        if on and not any(layer.channel == PALETTE for layer in document.layers()):
            self._add_palette_layer()
        document.layers_changed.emit()
        self._layers_changed()
        self._show_paints()
        self.viewport.refresh()
        self._picture_changed(document)

    def _add_palette_layer(self) -> None:
        document = self.session.document
        layer = PixelLayer(L("Paint mask"), Surface(document.width, document.height))
        layer.channel = PALETTE
        document.insert(layer, L("New layer"), (document.root, len(document.root.children)))
        self.session.message.emit(L("Paint on the paint mask with red, green or blue: these areas get the vehicle’s paint 1, 2 or 3."), "info")

    def _channel_of(self, layer: Optional[Layer]) -> str:
        return COLOR if layer is None or isinstance(layer, GroupLayer) else layer.channel
