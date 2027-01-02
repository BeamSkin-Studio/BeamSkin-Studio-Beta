from __future__ import annotations

import io
import os
import re
from typing import Optional

from PySide6.QtWidgets import QComboBox, QFileDialog, QMenu, QVBoxLayout, QWidget, QWidgetAction

from core.skin_maker import formats, project_files
from core.skin_maker import vehicle as cars
from core.skin_maker.drawn_panels import DrawnPanels
from core.user_errors import describe
from gui.confirmation_dialog import ask_choice
from gui.skin_maker.canvas import Template
from gui.skin_maker.fields import dim_label
from gui.skin_maker.kit import L, Slider, Task

_KEPT = 6
_DRAWN = "*drawn"


class TemplateCommands:
    def _template_actions(self) -> None:
        a = self._action
        a("toggle_template", L("Show the UV template"), self._template_shown, "template", True)
        a("template_top", L("UV template on top"), self._template_top, "", True)
        a("template_own", L("Use my own UV template..."), self.choose_template, "open")
        a("stop_at_edges", L("Bucket and wand stop at panel edges"), self._panel_edges, "", True)
        self._check("toggle_template", True)
        self._check("template_top", True)
        edges = [options["panel"] for options in self.session.options.values() if "panel" in options]
        self._check("stop_at_edges", all(edges))
        self._panel_edges(all(edges))
        self.session.options_changed.connect(self._panel_option)

    def _template_menu(self) -> QMenu:
        menu = QMenu(self)
        for name in ("toggle_template", "template_top", "stop_at_edges"):
            menu.addAction(self.actions[name])
        inner = QWidget()
        column = QVBoxLayout(inner)
        column.setContentsMargins(12, 6, 12, 8)
        column.addWidget(dim_label(L("Opacity")))
        slider = Slider()
        slider.setRange(5, 100)
        slider.setValue(60)
        slider.setMinimumWidth(210)
        slider.setAccessibleName(L("Opacity of the UV template"))
        slider.valueChanged.connect(self._template_opacity)
        column.addWidget(slider)
        column.addWidget(dim_label(L("Lines")))
        lines = QComboBox()
        for text, value in ((L("Contrast"), "contrast"), (L("As they are"), ""), (L("Black"), "#000000"), (L("White"), "#ffffff"),
                            (L("Orange"), "#ff6600"), (L("Blue"), "#2f9bff")):
            lines.addItem(text, value)

        def colored(_i):
            self.canvas.template_color = lines.currentData()
            self.canvas.refresh()
        lines.currentIndexChanged.connect(colored)
        column.addWidget(lines)
        column.addWidget(dim_label(L("Picture")))
        self.template_choice = QComboBox()
        self.template_choice.currentIndexChanged.connect(self._template_chosen)
        column.addWidget(self.template_choice)
        action = QWidgetAction(menu)
        action.setDefaultWidget(inner)
        menu.addAction(action)
        menu.addSeparator()
        menu.addAction(self.actions["template_own"])
        return menu

    def _slot(self) -> str:
        document = self.session.document
        return cars.MAIN if document is None else document.info.get("slot", cars.MAIN)

    def _template_key(self) -> str:
        carid, variant = self.car()
        return "/".join((carid or "", variant or "", self._slot()))

    def _own_templates(self) -> list:
        kept, key = self.store.get("own_templates", {}), self._template_key()
        found = [path for path in kept.get(key, []) if isinstance(path, str)]
        for other, paths in kept.items():
            found += [path for path in paths if other != key and self._is_named_for(path, other) and path not in found]
        return [path for path in found if os.path.isfile(path)]

    def _is_named_for(self, path, key: str) -> bool:
        carid = self.car()[0].lower()
        return (bool(carid) and isinstance(path, str) and key.split("/")[-1] == self._slot()
                and re.match(re.escape(carid) + r"(?![a-z0-9])", os.path.basename(path).lower()) is not None)

    def _wanted_template(self) -> str:
        chosen, key = self.store.get("template", {}), self._template_key()
        return chosen[key] if key in chosen else next((p for other, p in chosen.items() if self._is_named_for(p, other)), "")

    def _template_size(self) -> Optional[tuple]:
        pictures = getattr(self, "_pictures", {}).get(self._slot()) or ()
        for template in pictures[:1]:
            try:
                from PIL import Image
                size = Image.open(io.BytesIO(template.read())).size
                return project_files.export_size(*size)
            except Exception as e:
                print(f"[WARNING] skin_maker: template {template.label}: {type(e).__name__}: {e}")
        shape = getattr(getattr(self, "scene", None), "shapes", {}).get(self._slot())
        if shape:
            return (4096, round(4096 / shape)) if shape >= 1 else (round(4096 * shape), 4096)
        return None

    def _fill_templates(self) -> None:
        box, wanted = self.template_choice, self._wanted_template()
        box.blockSignals(True)
        box.clear()
        for path in self._own_templates():
            box.addItem(os.path.basename(path), (path, cars.Template(os.path.basename(path), lambda p=path: _read(p))))
        for template in getattr(self, "_pictures", {}).get(self._slot()) or ():
            box.addItem(template.label, (template.label, template))
        box.addItem(L("Drawn from the 3D model"), (_DRAWN, None))
        names = [box.itemData(i)[0] for i in range(box.count())]
        first = next((i for i, name in enumerate(names) if not os.path.isabs(name)), 0)
        box.setCurrentIndex(names.index(wanted) if wanted in names else first)
        box.blockSignals(False)
        self._load_template()

    def _template_chosen(self, _i) -> None:
        if self.template_choice.currentData() is not None:
            self.store.set("template", {**self.store.get("template", {}), self._template_key(): self.template_choice.currentData()[0]})
        self._load_template()

    def choose_template(self) -> None:
        pictures = " ".join(f"*{ext}" for ext in formats.PICTURES)
        path, _kind = QFileDialog.getOpenFileName(self, L("Use my own UV template"), self._folder(), L("Pictures") + f" ({pictures})")
        if path:
            self.store.set("folder", os.path.dirname(path))
            self.use_template(path)

    def use_template(self, path: str) -> None:
        path, key = os.path.abspath(path), self._template_key()
        own = [path, *(p for p in self._own_templates() if os.path.normcase(p) != os.path.normcase(path))]
        self.store.set("own_templates", {**self.store.get("own_templates", {}), key: own[:_KEPT]})
        self.store.set("template", {**self.store.get("template", {}), key: path})
        self.store.save()
        self.actions["toggle_template"].setChecked(True)
        self._fill_templates()

    def _is_for_template(self, path: str) -> Optional[bool]:
        if not cars.is_template(path):
            return False
        choice = ask_choice(self, L("Is this a UV template?"),
                            L("“{name}” looks like a UV template. As the template it only lies over your skin to help you, and never "
                              "appears on the vehicle. As a layer it becomes a part of the skin.", name=os.path.basename(path)),
                            [("template", L("Use as the UV template")), ("layer", L("Import as layer"))], cancel_text=L("Cancel"))
        return None if choice is None else choice == "template"

    def _edges(self):
        template = self.canvas.template
        return self._panels() if template is None else template.edges

    def _panels(self):
        scene, slot = getattr(self, "scene", None), self._slot()
        if scene is None:
            return None
        kept = getattr(self, "_panels_of", None)
        if kept is None or kept[0] is not scene:
            kept = self._panels_of = (scene, {})
        if slot not in kept[1]:
            kept[1][slot] = cars.panels(scene, slot)
        return kept[1][slot]

    def _load_template(self) -> None:
        chosen, document = self.template_choice.currentData(), self.session.document
        scene, slot = getattr(self, "scene", None), self._slot()
        if document is None or scene is None or chosen is None:
            return
        name, template = chosen
        token = self._template_token = object()
        ratio = document.width / document.height
        width = 4096 if ratio >= 1 else round(4096 * ratio)

        def work(_progress, _cancelled):
            panels = self._panels()
            if os.path.isabs(name):
                picture = cars.template_picture(template.read())
                return Template(picture, edges=DrawnPanels(picture, panels))
            if template is None:
                return Template(cars.drawn_template(scene, width, max(1, round(width / ratio)), slot), panels)
            picture = cars.template_picture(template.read())
            if cars.shows(picture, panels.lines()):
                return Template(picture, panels)
            return Template(picture, edges=DrawnPanels(picture, panels))

        def done(made):
            if self._template_token is token:
                self.canvas.template = made
                self.canvas.refresh()

        def failed(error):
            if self._template_token is token:
                self.canvas.template = None
                self.canvas.refresh()
                self.session.message.emit(L("The UV template could not be loaded.") + " " + describe(error), "warning")
        task = Task(work, self)
        task.done.connect(done)
        task.failed.connect(failed)
        task.start()

    def _template_shown(self, on: bool) -> None:
        if hasattr(self, "canvas"):
            self.canvas.template_on = on
            self.canvas.refresh()

    def _template_top(self, on: bool) -> None:
        if hasattr(self, "canvas"):
            self.canvas.template_top = on
            self.canvas.refresh()

    def _panel_edges(self, on: bool) -> None:
        for name, options in self.session.options.items():
            if "panel" in options:
                self.session.set_option(name, "panel", on)

    def _panel_option(self, tool: str) -> None:
        on = self.session.options.get(tool, {}).get("panel")
        if on is not None and on != self.actions["stop_at_edges"].isChecked():
            self._check("stop_at_edges", on)
            self._panel_edges(on)

    def _template_opacity(self, value: int) -> None:
        self.canvas.template_opacity = value / 100
        self.canvas.refresh()


def _read(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()
