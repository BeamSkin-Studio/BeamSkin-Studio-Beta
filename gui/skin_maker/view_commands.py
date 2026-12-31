from __future__ import annotations

import os

import numpy as np
from PySide6.QtCore import QRect, QRectF

from core.skin_maker import brush_tips, depth, presets
from core.skin_maker.layers import GroupLayer
from core.skin_maker.tiles import straight
from gui.skin_maker import dialogs
from gui.skin_maker.kit import L
from gui.skin_maker.rulers import Aids

_AIDS = (("rulers", "Rulers"), ("grid", "Grid"), ("guides", "Guides"), ("snap", "Snap"), ("extras", "Show the helping lines"))


class ViewCommands:
    VIEWING = ("zoom_in", "zoom_out", "zoom_fit", "zoom_full", "zoom_selection", "toggle_template", "template_top", "locate",
               *(name for name, _label in _AIDS))

    def _view_actions(self) -> None:
        a = self._action
        a("zoom_in", L("Zoom in"), lambda: self.canvas.zoom_step(True, self.canvas.pointer), "zoom")
        a("zoom_out", L("Zoom out"), lambda: self.canvas.zoom_step(False, self.canvas.pointer), "zoom_out")
        a("zoom_fit", L("Fit to the window"), lambda: self.canvas.fit(), "fit")
        a("zoom_full", L("Actual pixels"), lambda: self.canvas.zoom_to(1 / self.canvas.devicePixelRatioF()))
        a("zoom_selection", L("Zoom to the selection"), self.zoom_selection)
        for name, label in _AIDS:
            a(name, L(label), lambda on, n=name: self._aid(n, on), name if name in ("grid", "rulers") else "", True)
        a("guides_clear", L("Clear the guides"), lambda: self.session.document.set_guides([], L("Clear the guides")))
        a("grid_size", L("Grid size..."), self.grid_size)
        a("mask_over", L("Show the mask in red"), self._mask_over, "", True)
        a("next_document", L("Next picture"), lambda: self.step_document(1))
        a("previous_document", L("Previous picture"), lambda: self.step_document(-1))
        a("brush_new", L("New brush shape..."), self.new_brush)

    def zoom_selection(self) -> None:
        if self.session.document.selection is not None:
            self.canvas.show_area(QRectF(self.session.document.selection.bounds()))

    def step_document(self, step: int) -> None:
        if self.documents:
            self.tabs.setCurrentIndex((self.tabs.currentIndex() + step) % len(self.documents))

    def _take_aids(self) -> None:
        self.canvas.aids.take(self.store.get("view", {}))
        self.framed.show_rulers(self.canvas.aids.rulers)
        self._show_aids()

    def _show_aids(self) -> None:
        for name in Aids.KEYS:
            self._check(name, getattr(self.canvas.aids, name))

    def _aid(self, name: str, on: bool) -> None:
        aids = self.canvas.aids
        setattr(aids, name, on)
        if name == "rulers":
            self.framed.show_rulers(on)
        elif name in ("grid", "guides") and on:
            aids.extras = True
            self._show_aids()
        self.store.set("view", aids.kept())
        self.canvas.update()

    def grid_size(self) -> None:
        sheet = dialogs.AmountDialog(self, L("Grid size"), L("Distance"), self.canvas.aids.step, 2, 4096)
        if sheet.exec():
            self.canvas.aids.step = sheet.box.value()
            self._aid("grid", True)
            self._show_aids()

    def _mask_over(self, on: bool) -> None:
        document = self.session.document
        if document is not None:
            document.mask_over = on
            if on and document.active is not None and document.active.mask is not None:
                document.on_mask = True
            document.target_changed.emit()

    def new_brush(self) -> None:
        self.session.settle()
        document, layer = self.session.document, self.session.document.active
        area = document.rect if document.selection is None else document.selection.bounds()
        if layer is not None and not isinstance(layer, GroupLayer) and layer.kind != "adjust":
            area = area.intersected(layer.bounds())
        else:
            layer = None
        if area.isEmpty():
            self.session.message.emit(L("There is nothing here to make a brush shape from."), "info")
            return
        level = 0
        while max(area.width(), area.height()) >> level > 2 * brush_tips.MOST and level < document.levels:
            level += 1
        small = QRect(area.x() >> level, area.y() >> level, max(1, area.width() >> level), max(1, area.height() >> level))
        if layer is None:
            texels = document.read(small, level)
        else:
            source = layer.to_surface() if layer.kind == "vector" else layer.surface
            texels = depth.as_bytes(source.read(small, level))
        alpha = texels[..., 3].astype(np.float32)
        light = straight(texels)[..., :3].astype(np.float32) @ np.float32([0.3, 0.59, 0.11])
        coverage = alpha * (1 - light / 255)
        if coverage.max(initial=0) < 13:
            coverage = alpha
        if document.selection is not None:
            coverage = coverage * (depth.as_bytes(document.selection.read(small, level)).reshape(coverage.shape) / np.float32(255))
        if coverage.max(initial=0) < 1:
            self.session.message.emit(L("There is nothing here to make a brush shape from."), "info")
            return
        sheet = dialogs.NameDialog(self, L("New brush shape"), L("Brush {number}", number=len(brush_tips.names(brush_tips.folder)) - len(
            brush_tips.MADE) + 1))
        if not sheet.exec():
            return
        made = brush_tips.keep(brush_tips.folder, sheet.name.text(), (coverage + 0.5).clip(0, 255).astype(np.uint8))
        if "tip" not in self.session.options.get(self.session.tool.name, {}):
            self._use_tool("brush")
        self.session.set_option(self.session.tool.name, "tip", made)

    def _take_brushes(self) -> None:
        base = os.path.dirname(os.path.abspath(self.store.path))
        brush_tips.folder, presets.folder = os.path.join(base, "skin_maker_brushes"), os.path.join(base, "skin_maker_presets")
