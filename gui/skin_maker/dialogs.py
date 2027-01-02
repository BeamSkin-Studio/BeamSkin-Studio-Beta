from __future__ import annotations

import math
from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QSpinBox, QToolButton,
                               QVBoxLayout, QWidget)

from core import names
from core.localization import t
from core.skin_maker import dds, depth, fast, patterns, project_files
from core.skin_maker.selection import color_mask
from core.skin_maker.tiles import MAX_SIDE, image_of, straight
from gui.components.dialog_kit import DialogShell, accent_button, outline_button
from gui.skin_maker.fields import ColorField, NumberField, dim_label, fill_modes
from gui.skin_maker.kit import COLORS, L, look_of, sound, window_style


class Sheet(DialogShell):

    def __init__(self, parent, title: str, ok: str, width: int = 460, icon: str = "", subtitle: str = ""):
        super().__init__(parent, title, width, icon=icon, subtitle=subtitle)
        self.form = QWidget()
        self.form.setStyleSheet(window_style() + "QWidget{background:transparent;}")
        self.rows = QVBoxLayout(self.form)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(12)
        self._names: list = []
        self.body.addWidget(self.form)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setObjectName("dim")
        self.rows.addWidget(self.note)
        self.note.hide()
        cancel, self.ok = outline_button(L("Cancel")), accent_button(ok)
        cancel.clicked.connect(self.reject)
        self.ok.clicked.connect(self.accept)
        self.ok.setDefault(True)
        self.footer.addWidget(cancel, 1)
        self.footer.addWidget(self.ok, 1)

    def finish(self) -> None:
        for name in self._names:
            name.setFixedWidth(max(120, *(one.sizeHint().width() for one in self._names)))
        self.rows.addWidget(self.note)
        self.add_footer()

    def row(self, label: str, *widgets) -> QHBoxLayout:
        line = QHBoxLayout()
        line.setSpacing(8)
        name = dim_label(label)
        self._names.append(name)
        line.addWidget(name)
        for widget in widgets:
            line.addWidget(widget, 1 if isinstance(widget, (QLineEdit, QComboBox)) else 0)
        if not any(isinstance(w, (QLineEdit, QComboBox)) for w in widgets):
            line.addStretch(1)
        self.rows.addLayout(line)
        return line

    def tell(self, text: str, kind: str = "") -> None:
        self.note.setText(text)
        self.note.setStyleSheet(f"color:{COLORS['warning'] if kind == 'warning' else COLORS['text_secondary']};")
        self.note.setVisible(bool(text))


def speeds() -> list:
    all_ = [(L("Fast (some colors can be wrong)"), dds.FAST), (L("Medium (good colors)"), dds.MEDIUM), (L("Slow (best colors)"), dds.SLOW)]
    return all_ if fast.ON else all_[:1]


def side_box(value: int, least: int = 1) -> QSpinBox:
    box = QSpinBox()
    box.setRange(least, MAX_SIDE)
    box.setValue(value)
    box.setSuffix(" px")
    box.setFixedWidth(100)
    return box


class NewDialog(Sheet):
    SIZES = ((2048, 1024), (2048, 2048), (4096, 2048), (4096, 4096), (8192, 4096), (8192, 8192), (16384, 8192), (16384, 16384))

    def __init__(self, parent, size: Optional[tuple], colorable: bool = False):
        super().__init__(parent, L("New skin"), L("Create"), icon="🎨")
        self.sizes = QComboBox()
        if size and size not in self.SIZES:
            self.sizes.addItem(L("Like the UV template: {width} × {height}", width=size[0], height=size[1]), size)
        for w, h in self.SIZES:
            self.sizes.addItem(L("{width} × {height} (UV template)", width=w, height=h) if (w, h) == size else f"{w} × {h}", (w, h))
        self.sizes.setCurrentIndex(max(0, self.sizes.findData(size or (4096, 4096))))
        self.width_, self.height_ = side_box(4096), side_box(4096)
        self.sizes.currentIndexChanged.connect(self._take)
        self.row(L("Preset"), self.sizes)
        self.row(L("Size"), self.width_, QLabel("×"), self.height_)
        self.background = QComboBox()
        for name, value in ((L("White"), "#ffffff"), (L("First color"), "first"), (L("Black"), "#000000"), (L("Transparent"), "")):
            self.background.addItem(name, value)
        self.row(L("Background"), self.background)
        self.bits = QComboBox()
        for bits in depth.BITS:
            self.bits.addItem(str(bits), bits)
        self.bits.setToolTip(L("16 bits have finer steps between the colors, for example in soft gradients. The skin needs twice the memory."))
        self.row(L("Bits per channel"), self.bits)
        self.colorable = QCheckBox(L("Colorable: the paint can be chosen in the game"))
        self.colorable.setChecked(colorable)
        self.rows.addWidget(self.colorable)
        for box in (self.width_, self.height_):
            box.valueChanged.connect(self._look)
        self._take()
        self.finish()

    def _take(self) -> None:
        size = self.sizes.currentData()
        self.width_.setValue(size[0])
        self.height_.setValue(size[1])

    def _look(self) -> None:
        w, h = self.width_.value(), self.height_.value()
        good = dds.is_power_of_two(w) and dds.is_power_of_two(h)
        self.tell("" if good else L("The game needs sides like 1024, 2048 or 4096. The export will be scaled to {width} × {height}.",
                                    width=project_files.export_size(w, h)[0], height=project_files.export_size(w, h)[1]), "warning")


class SizeDialog(Sheet):

    def __init__(self, parent, document, canvas: bool):
        super().__init__(parent, L("Canvas size") if canvas else L("Image size"), L("Apply"))
        self.canvas = canvas
        ratio = document.width / document.height
        self.width_, self.height_ = side_box(document.width), side_box(document.height)
        self.row(L("Size"), self.width_, QLabel("×"), self.height_)
        self.anchor = (0.5, 0.5)
        if canvas:
            host, grid = QWidget(), QGridLayout()
            grid.setSpacing(3)
            host.setLayout(grid)
            group = QButtonGroup(self)
            for y in range(3):
                for x in range(3):
                    button = QToolButton()
                    button.setText("■" if x == y == 1 else "□")
                    button.setCheckable(True)
                    button.setChecked(x == y == 1)
                    button.setFixedSize(26, 26)
                    button.toggled.connect(lambda on, at=(x / 2, y / 2), b=button: self._anchor(on, at, b))
                    group.addButton(button)
                    grid.addWidget(button, y, x)
            self.row(L("The picture stays"), host)
        else:
            keep = QCheckBox(L("Keep the proportions"))
            keep.setChecked(True)
            self.rows.addWidget(keep)
            busy = []

            def follow(box, factor):
                def fit(value):
                    if keep.isChecked() and not busy:
                        busy.append(1)
                        box.setValue(min(MAX_SIDE, max(1, round(value * factor))))
                        busy.pop()
                return fit
            self.width_.valueChanged.connect(follow(self.height_, 1 / ratio))
            self.height_.valueChanged.connect(follow(self.width_, ratio))
        self.finish()

    def _anchor(self, on, at, button) -> None:
        button.setText("■" if on else "□")
        if on:
            self.anchor = at


class AmountDialog(Sheet):

    def __init__(self, parent, title: str, label: str, value: int, low: int, high: int, unit: str = " px"):
        super().__init__(parent, title, L("Apply"), 380)
        self.box = QSpinBox()
        self.box.setRange(low, high)
        self.box.setValue(value)
        self.box.setSuffix(unit)
        self.box.setFixedWidth(110)
        self.row(label, self.box)
        self.finish()
        self.box.setFocus()
        self.box.selectAll()


class NameDialog(Sheet):
    def __init__(self, parent, title: str, name: str):
        super().__init__(parent, title, L("OK"), 380)
        self.name = QLineEdit(name)
        self.name.textChanged.connect(lambda text: self.ok.setEnabled(bool(text.strip())))
        self.row(L("Name"), self.name)
        self.finish()
        self.name.setFocus()
        self.name.selectAll()


class ProjectDialog(Sheet):

    def __init__(self, parent, vehicle: str, skins: list, chosen: Optional[dict], name: str, colorable: bool, stays_white: Callable,
                 speed: str = dds.MEDIUM):
        super().__init__(parent, L("Use in project"), L("Add to project"), 520, icon="🎨", subtitle=vehicle)
        self.vehicle, self.skins, self.colorable, self.stays_white = vehicle, skins, colorable, stays_white
        self.names = [skin.get("name", "") for skin in skins]
        self.where = QComboBox()
        self.where.addItem(L("New skin"))
        for skin in skins:
            self.where.addItem(skin.get("name", ""))
            if skin is chosen:
                self.where.setCurrentIndex(self.where.count() - 1)
        self.row(L("Skin"), self.where)
        self.skin = QLineEdit(name)
        self.new_row = self.row(L("Skin name"), self.skin)
        self.row(L("Goes into"), QLabel(t("project.base_Color_Map") + " + " + t("project.color_Palette_Map") if colorable else t("project.dds_texture")))
        self.speed = QComboBox()
        for text, value in speeds():
            self.speed.addItem(text, value)
        self.speed.setCurrentIndex(max(0, self.speed.findData(speed)))
        if self.speed.count() > 1 and not colorable:
            self.row(L("Compression speed"), self.speed)
        self.where.currentIndexChanged.connect(self._look)
        self.skin.textChanged.connect(self._look)
        self.finish()
        self._look()
        if self.target() is None:
            self.skin.setFocus()
            self.skin.selectAll()

    def target(self) -> Optional[dict]:
        return self.skins[self.where.currentIndex() - 1] if self.where.currentIndex() > 0 else None

    def name(self) -> str:
        return names.clean(self.skin.text())

    def _look(self, *_args) -> None:
        skin, name = self.target(), self.name()
        for i in range(self.new_row.count()):
            if self.new_row.itemAt(i).widget() is not None:
                self.new_row.itemAt(i).widget().setVisible(skin is None)
        other = names.same_folder(name, self.names) if skin is None and name else ""
        why = names.taken(name, other, self.vehicle) if other else names.problem(name) if skin is None and name else ""
        if why:
            self.tell(why, "warning")
        else:
            if skin is None:
                text = L("Adds the skin to your project. Generate Mod on the Project page then puts it in the game.")
            elif bool(skin.get("is_colorable")) == self.colorable:
                text = L("Replaces the picture of this skin. Its other settings stay as they are.")
            elif self.colorable:
                text = L("This skin had a DDS texture until now and becomes colorable. Its other settings stay as they are.")
            else:
                text = L("This skin was colorable until now and gets a DDS texture instead. Its other settings stay as they are.")
            if self.stays_white(skin or {}):
                text += " " + L("This vehicle has two textures. The one that is not open here stays white.")
            self.tell(text)
        self.ok.setEnabled(not why and (skin is not None or bool(name)))
        self.ok.setText(L("Add to project") if skin is None else L("Replace the picture"))


class KeysDialog(Sheet):

    def __init__(self, parent, title: str, rows: list):
        super().__init__(parent, title, L("Close"), 640)
        self.footer.itemAt(0).widget().hide()
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(4)
        half = math.ceil(len(rows) / 2)
        for i, (name, keys) in enumerate(rows):
            column = 0 if i < half else 2
            grid.addWidget(QLabel(name), i % half, column)
            grid.addWidget(dim_label(keys), i % half, column + 1)
        self.rows.addLayout(grid)
        self.finish()


class _Painted(Sheet):
    FIRST: dict = {}

    def __init__(self, parent, title: str, ok: str, colors: Callable, kept: dict):
        super().__init__(parent, title, ok, 420)
        self.values = {"use": "first", "kept": False, "mode": "normal", "opacity": 100, **self.FIRST}
        self.values.update({key: value for key, value in kept.items() if type(value) is type(self.values.get(key))})
        self._begin()
        self.paint = ColorField(L("Color"), self.values["use"], colors, True)
        self.paint.changed.connect(lambda v: self.values.update(use=v))
        self.rows.addWidget(self.paint)
        self.mode = QComboBox()
        fill_modes(self.mode, False)
        self.mode.setCurrentIndex(max(0, self.mode.findData(self.values["mode"])))
        self.mode.currentIndexChanged.connect(lambda _i: self.values.update(mode=self.mode.currentData() or "normal"))
        self.row(L("Blend mode"), self.mode)
        self._number("opacity", L("Opacity"), 1, 100, "%")
        only = QCheckBox(L("Leave empty places empty"))
        only.setChecked(self.values["kept"])
        only.toggled.connect(lambda on: self.values.update(kept=on))
        self.rows.addWidget(only)
        self.finish()

    def _begin(self) -> None:
        pass

    def _number(self, key: str, label: str, low: int, high: int, unit: str) -> None:
        field = NumberField(label, self.values[key], low, high, unit, upright=True, curved=high > 100)
        field.changed.connect(lambda v: self.values.update({key: v}))
        self.rows.addWidget(field)

    def color(self) -> QColor:
        return self.paint.color()


class FillDialog(_Painted):
    FIRST = {"filled": "color", "picture": "large_checks"}

    def __init__(self, parent, colors: Callable, kept: dict):
        super().__init__(parent, L("Fill"), L("Fill"), colors, kept)
        self._look()

    def _begin(self) -> None:
        if not look_of():
            self.values["filled"] = "color"
            return
        from gui.skin_maker.preset_panels import PATTERNS, PictureField
        if not patterns.known(self.values["picture"]):
            self.values["picture"] = self.FIRST["picture"]
        what = QComboBox()
        for key, text in (("color", L("Color")), ("pattern", L("Pattern"))):
            what.addItem(text, key)
        what.setCurrentIndex(max(0, what.findData(self.values["filled"])))
        what.currentIndexChanged.connect(lambda _i: (self.values.update(filled=what.currentData()), self._look()))
        self.row(L("Contents"), what)
        self.pattern = PictureField(L("Pattern"), self.values["picture"], self.parent().session, PATTERNS, True)
        self.pattern.changed.connect(lambda v: self.values.update(picture=v))
        self.rows.addWidget(self.pattern)

    def _look(self) -> None:
        if hasattr(self, "pattern"):
            self.pattern.setVisible(self.values["filled"] == "pattern")
            self.paint.setVisible(self.values["filled"] == "color")


class StrokeDialog(_Painted):
    FIRST = {"width": 3, "where": "center"}

    def __init__(self, parent, colors: Callable, kept: dict):
        super().__init__(parent, L("Stroke"), L("Apply"), colors, kept)

    def _begin(self) -> None:
        self._number("width", L("Width"), 1, 250, "px")
        where = QComboBox()
        for key, text in (("inside", L("Inside")), ("center", L("Center")), ("outside", L("Outside"))):
            where.addItem(text, key)
        where.setCurrentIndex(max(0, where.findData(self.values["where"])))
        where.currentIndexChanged.connect(lambda _i: self.values.update(where=where.currentData()))
        self.row(L("Position"), where)


@sound
class _Spots(QLabel):
    picked = Signal(float, float)

    def mousePressEvent(self, event):
        self.picked.emit(event.position().x() / self.width(), event.position().y() / self.height())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            x, y = event.position().x() / self.width(), event.position().y() / self.height()
            if 0 <= x < 1 and 0 <= y < 1:
                self.picked.emit(x, y)


class ColorRangeDialog(Sheet):

    def __init__(self, parent, document, colors: Callable, channel: str, kept: dict):
        super().__init__(parent, L("Color range"), L("Select"), 420, subtitle=L("Click into the picture to choose the color."))
        level = min(document.levels, max(0, math.ceil(math.log2(max(document.width, document.height) / 720))))
        width, height = max(1, document.width >> level), max(1, document.height >> level)
        self._texels = document.read(QRect(0, 0, width, height), level, channel)
        self.values = {"what": "", "fuzziness": 40}
        if kept.get("what") in ("highlights", "midtones", "shadows"):
            self.values["what"] = kept["what"]
        if isinstance(kept.get("fuzziness"), int):
            self.values["fuzziness"] = min(200, max(0, kept["fuzziness"]))
        self._color = colors()[0].getRgb()[:3]
        self.source = QComboBox()
        for key, text in (("", L("The color")), ("highlights", L("Highlights")), ("midtones", L("Midtones")), ("shadows", L("Shadows"))):
            self.source.addItem(text, key)
        self.source.setCurrentIndex(self.source.findData(self.values["what"]))
        self.source.currentIndexChanged.connect(self._source)
        self.sample = QLabel()
        self.sample.setFixedSize(28, 22)
        self.row(L("Select"), self.source, self.sample)
        field = NumberField(L("Fuzziness"), self.values["fuzziness"], 0, 200, "", upright=True)
        field.changed.connect(lambda v: (self.values.update(fuzziness=v), self._show()))
        self.rows.addWidget(field)
        self.shown = QComboBox()
        self.shown.addItem(L("What gets selected"), True)
        self.shown.addItem(L("The picture"), False)
        self.shown.currentIndexChanged.connect(lambda _i: self._show())
        self.row(L("Preview"), self.shown)
        scale = min(380 / width, 300 / height)
        self.spots = _Spots()
        self.spots.setFixedSize(max(1, round(width * scale)), max(1, round(height * scale)))
        self.spots.setScaledContents(True)
        self.spots.setCursor(Qt.CursorShape.CrossCursor)
        self.spots.picked.connect(self._pick)
        self.rows.addWidget(self.spots, 0, Qt.AlignmentFlag.AlignHCenter)
        self.finish()
        self._show()

    def what(self):
        return self.values["what"] or self._color

    def _source(self, _i) -> None:
        self.values["what"] = self.source.currentData()
        self._show()

    def _pick(self, x: float, y: float) -> None:
        height, width = self._texels.shape[:2]
        texel = straight(self._texels[int(y * height):int(y * height) + 1, int(x * width):int(x * width) + 1])[0, 0]
        if not texel[3]:
            return
        self._color = tuple(int(c) for c in texel[:3])
        self.source.setCurrentIndex(0)
        self._show()

    def _show(self) -> None:
        self.sample.setStyleSheet(f"background:{QColor(*self._color).name()};border:1px solid {COLORS['border']};border-radius:4px;")
        self.sample.setVisible(not self.values["what"])
        texels = self._texels
        if self.shown.currentData():
            made = color_mask(texels, self.what(), self.values["fuzziness"])
            texels = np.full(texels.shape, 255, np.uint8)
            texels[..., :3] = made[..., None]
        self.spots.setPixmap(QPixmap.fromImage(image_of(np.ascontiguousarray(texels)).copy()))


@sound
class LayerDialog(Sheet):

    def __init__(self, parent, document, layer):
        super().__init__(parent, L("Layer properties"), L("OK"), 400)
        self._document, self._layer = document, layer
        self._before = {key: getattr(layer, key) for key in ("visible", "mode", "opacity")}
        self.name = QLineEdit(layer.name)
        self.row(L("Name"), self.name)
        self.seen = QCheckBox(L("Visible"))
        self.seen.setChecked(layer.visible)
        self.rows.addWidget(self.seen)
        self.mode = QComboBox()
        fill_modes(self.mode, layer.kind == "group")
        self.mode.setCurrentIndex(max(0, self.mode.findData(layer.mode)))
        self.row(L("Blend mode"), self.mode)
        self.opacity = NumberField(L("Opacity"), round(layer.opacity * 100), 0, 100, "%", upright=True)
        self.rows.addWidget(self.opacity)
        self.seen.toggled.connect(self._show)
        self.mode.currentIndexChanged.connect(self._show)
        self.opacity.changed.connect(self._show)
        self.finish()
        self.name.setFocus()
        self.name.selectAll()

    def values(self) -> dict:
        opacity = self.opacity.value()
        if opacity == round(self._before["opacity"] * 100):
            opacity = self._before["opacity"] * 100
        return {"name": self.name.text().strip() or self._layer.name, "visible": self.seen.isChecked(),
                "mode": self.mode.currentData() or self._before["mode"], "opacity": opacity / 100}

    def _put(self, values: dict) -> None:
        for key in self._before:
            setattr(self._layer, key, values[key])
        self._document.touch(None, None, self._layer)

    def _show(self, *_args) -> None:
        self._put(self.values())

    def done(self, result: int) -> None:
        self._put(self._before)
        super().done(result)
