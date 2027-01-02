from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QLocale
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLineEdit, QSpinBox, QToolButton, QVBoxLayout, QWidget

from core.skin_maker import dds, fast, formats, png, project_files
from core.skin_maker.dds_kinds import KINDS
from core.skin_maker.layers import COLOR, PALETTE
from gui.skin_maker.dialogs import Sheet, speeds
from gui.skin_maker.fields import dim_label
from gui.skin_maker.kit import L

_GROUPS = (("bc7", "bc3", "bc1"), ("bc1a", "bc2", "bc4", "bc4s", "bc5", "bc5s", "bc6h"), ("rgba", "rgba8", "bgrx", "bgr", "rgb10"),
           ("565", "5551", "4444", "la8", "rg8", "rg8s", "r8", "a8"), ("r16", "rgba16", "rgba16f", "rgba32f", "rgb11f", "r16f", "r32f"))
_BACKGROUNDS = (("White", "#ffffff"), ("Black", "#000000"), ("First color", "first"), ("Second color", "second"))


def _choice(items: list, value=None) -> QComboBox:
    box = QComboBox()
    for item in items:
        if item is None:
            box.insertSeparator(box.count())
        else:
            box.addItem(*item)
    _choose(box, value)
    return box


def _choose(box: QComboBox, value) -> None:
    at = next((i for i in range(box.count()) if type(box.itemData(i)) is type(value) and box.itemData(i) == value), -1)
    if at >= 0:
        box.setCurrentIndex(at)


def _size_text(size: int) -> str:
    if size < 1 << 20:
        return f"{QLocale().toString(max(1, round(size / 1024)))} KB"
    return f"{QLocale().toString(size / (1 << 20), 'f', 1)} MB"


class ExportDialog(Sheet):

    def __init__(self, parent, document, ext: str, colors: Callable, kept: dict):
        super().__init__(parent, L("Export picture"), L("Export"), 520, icon="💾")
        self.ext, self._document, self._colors = ext, document, colors
        self._boxes: dict = {}
        self._usual: dict = {}
        self._lines: dict = {}
        self._busy = True
        self._pages = len(formats.pages(document)) if ext == ".dds" else 0
        self.sizes = QComboBox()
        if ext != ".svg":
            self._line("size", L("Size"), self.sizes)
        self.channel = _choice([(L("Artwork"), COLOR), (L("Paint mask"), PALETTE)])
        if document.colorable:
            self._line("picture", L("Picture"), self.channel)
            self.channel.currentIndexChanged.connect(self._look)
        self._more = QWidget()
        self._more_rows = QVBoxLayout(self._more)
        self._more_rows.setContentsMargins(0, 0, 0, 0)
        self._more_rows.setSpacing(self.rows.spacing())
        self.size_text = dim_label("")
        if ext == ".dds":
            self._dds()
        elif ext == ".png":
            self._png()
        elif ext in (".jpg", ".jpeg"):
            self._number("quality", L("Quality"), 92, 1, 100, "%")
            self._pick("detail", L("Color detail"), [(L("Automatic (full from 90% quality)"), -1), (L("Full (4:4:4)"), 0), (L("Half (4:2:2)"), 1),
                                                     (L("Quarter (4:2:0): thin colored lines can look wrong"), 2)], -1)
            self._check("smaller", L("Smaller file, takes a little longer"), False)
            self.tell(L("JPG has no transparency. Transparent areas become white."))
        else:
            self.tell(L("Text, shapes and SVG layers stay editable. Painted layers are put in as pictures."))
        if self._more_rows.count():
            self._more_button()
        self._put(kept)
        self._busy = False
        self.sizes.currentIndexChanged.connect(self._look)
        self._sizes()
        self.finish()
        self._look()

    def _line(self, name: str, label: str, *widgets, more: bool = False) -> None:
        host = QWidget()
        row = QHBoxLayout(host)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        if label:
            text = dim_label(label)
            text.setFixedWidth(130)
            text.setWordWrap(True)
            row.addWidget(text)
        else:
            row.addSpacing(138)
        wide = False
        for widget in widgets:
            stretch = isinstance(widget, (QLineEdit, QComboBox))
            wide = wide or stretch
            row.addWidget(widget, 1 if stretch else 0)
        if not wide:
            row.addStretch(1)
        self._lines[name] = host
        (self._more_rows if more else self.rows).addWidget(host)

    def _add(self, name: str, widget, usual) -> None:
        self._boxes[name], self._usual[name] = widget, usual

    def _pick(self, name: str, label: str, items: list, usual, more: bool = False) -> QComboBox:
        box = _choice(items, usual)
        box.setAccessibleName(label)
        box.currentIndexChanged.connect(self._look)
        self._add(name, box, usual)
        self._line(name, label, box, more=more)
        return box

    def _check(self, name: str, text: str, usual: bool, more: bool = False) -> QCheckBox:
        box = QCheckBox(text)
        box.setChecked(usual)
        box.toggled.connect(self._look)
        self._add(name, box, usual)
        self._line(name, "", box, more=more)
        return box

    def _number(self, name: str, label: str, usual: int, low: int, high: int, unit: str = "", hint: str = "", more: bool = False) -> QSpinBox:
        box = QSpinBox()
        box.setRange(low, high)
        box.setValue(usual)
        box.setSuffix(unit)
        box.setFixedWidth(100)
        box.setAccessibleName(label)
        self._add(name, box, usual)
        self._line(name, label, box, *([dim_label(hint)] if hint else []), more=more)
        return box

    def _texts(self, first: str, second: str) -> None:
        boxes = []
        for name in (first, second):
            box = QLineEdit()
            box.setAccessibleName(L(name))
            self._add(name, box, "")
            boxes.append(box)
        self._line(first, L(first), boxes[0], dim_label(L(second)), boxes[1], more=True)

    def _more_button(self) -> None:
        host = QWidget()
        row = QHBoxLayout(host)
        row.setContentsMargins(0, 0, 0, 0)
        self.more = QToolButton()
        self.more.setObjectName("flat")
        self.more.setCheckable(True)
        self.more.toggled.connect(self._open_more)
        usual = QToolButton()
        usual.setObjectName("flat")
        usual.setText(L("Usual settings"))
        usual.clicked.connect(lambda _c=False: self._reset())
        row.addWidget(self.more)
        row.addStretch(1)
        row.addWidget(self.size_text)
        row.addSpacing(10)
        row.addWidget(usual)
        self.rows.addWidget(host)
        self.rows.addWidget(self._more)
        self._open_more(False)

    def _open_more(self, on: bool) -> None:
        self.more.setText(("▾  " if on else "▸  ") + L("More options"))
        self._more.setVisible(on)

    def _dds(self) -> None:
        def text(id_):
            kind = KINDS[id_]
            notes = [L(note) for note in kind.notes]
            return f"{kind.name} ({', '.join(notes if kind.block else [L('{count} bit', count=kind.bits), *notes])})"
        items: list = []
        for group in _GROUPS:
            items += ([None] if items else []) + [(text(id_), id_) for id_ in group]
        self._pick("kind", L("Compression"), items, dds.BC7).setMaxVisibleItems(40)
        self._pick("color", L("Colors"), [(L("sRGB, for what one sees"), True), (L("Linear, for data like roughness or normal maps"), False)], True)
        self._pick("speed", L("Compression speed"), speeds(), dds.MEDIUM if fast.ON else dds.FAST)
        self._pick("channel", L("Made from"), [(L("Brightness"), "light"), (L("Red"), "red"), (L("Green"), "green"), (L("Blue"), "blue"),
                                               (L("Transparency"), "alpha")], "light")
        self._pick("background", L("Background"), [(L("None: the pure colors"), "")] + [(L(name), value) for name, value in _BACKGROUNDS], "")
        self._check("dither", L("Dithering: patterns instead of visible steps"), False)
        self._pick("levels", L("Mipmaps"), [(L("All (needed for skins)"), 0), (L("None"), 1)], 0)
        self._pick("scaling", L("Mipmaps made"), [(L("Average (the usual way)"), "box"), (L("Softer"), "triangle"), (L("Sharper (Lanczos)"), "sharp"),
                                                  (L("Nearest pixel"), "nearest")], "box", more=True)
        self._check("light", L("Mix the mipmaps as light (gamma-correct)"), False, more=True)
        contents = [(L("One picture"), dds.FLAT)]
        if formats.cube_side(self._document.width, self._document.height):
            contents.append((L("Cube map: the picture is an unfolded cube"), dds.CUBE))
        if self._pages > 1:
            contents += [(L("Texture array: one picture for each layer"), dds.ARRAY), (L("Volume texture: one slice for each layer"), dds.VOLUME)]
        self._pick("contents", L("Contents"), contents, dds.FLAT, more=True).currentIndexChanged.connect(self._sizes)
        self._check("old", L("Old header for DirectX 9 programs"), False, more=True)
        self._check("premultiplied", L("Premultiplied transparency"), False, more=True)
        self._boxes["kind"].currentIndexChanged.connect(self._usual_header)

    def _png(self) -> None:
        self._pick("colors", L("Colors"), [(L("RGB with transparency"), png.RGBA), (L("RGB without transparency"), png.RGB), (L("Gray with transparency"), png.GRAY_ALPHA),
                                           (L("Gray"), png.GRAY), (L("Palette, up to 256 colors"), png.PALETTE), None,
                                           (L("Automatic: the smallest that loses nothing"), png.AUTO)], png.RGBA)
        self._pick("bits", L("Bits per channel"), [(str(bits), bits) for bits in (1, 2, 4, 8, 16)], self._document.bits)
        self._number("count", L("Number of colors"), 256, 2, 256)
        self._check("dither", L("Dithering: patterns instead of visible steps"), True)
        self._pick("channel", L("Made from"), [(L("Brightness"), "light"), (L("Red"), "red"), (L("Green"), "green"), (L("Blue"), "blue"),
                                               (L("Transparency"), "alpha")], "light")
        self._pick("background", L("Background"), [(L(name), value) for name, value in _BACKGROUNDS] + [(L("None: the pure colors"), "")], "#ffffff")
        self._number("level", L("Compression"), 4, 0, 9, hint=L("0 is fast, 9 makes the smallest file"))
        self._check("interlaced", L("Interlaced: shows a rough picture while it loads"), False, more=True)
        self._pick("space", L("Color information"), [("sRGB", png.SRGB), (L("sRGB, also for old programs"), png.SRGB_OLD), (L("sRGB as an ICC profile"), png.PROFILE),
                                                     (L("None"), png.NO_SPACE)], png.SRGB, more=True)
        self._number("dpi", L("Resolution"), 0, 0, 2400, " ppi", more=True).setSpecialValueText(L("None"))
        self._pick("backdrop", L("Shown on"), [(L("None"), "")] + [(L(name), value) for name, value in _BACKGROUNDS], "", more=True)
        self._texts("Title", "Author")
        self._texts("Description", "Copyright")
        date = QCheckBox(L("Write down the date"))
        self._add("date", date, False)
        self._lines["dpi"].layout().addWidget(date)

    def value(self, name: str):
        box = self._boxes[name]
        if isinstance(box, QComboBox):
            return box.currentData()
        return box.isChecked() if isinstance(box, QCheckBox) else box.value() if isinstance(box, QSpinBox) else box.text()

    def _set(self, name: str, value) -> None:
        box = self._boxes[name]
        if isinstance(box, QComboBox):
            _choose(box, value)
        elif type(value) is type(self._usual[name]):
            (box.setChecked if isinstance(box, QCheckBox) else box.setValue if isinstance(box, QSpinBox) else box.setText)(value)

    def _put(self, values: dict) -> None:
        for name in self._boxes:
            if name in values:
                self._set(name, values[name])
        if self._more_rows.count():
            self.more.setChecked(values.get("more") is True)

    def _reset(self) -> None:
        self._busy = True
        for name, usual in self._usual.items():
            self._set(name, usual)
        self._busy = False
        self._sizes()

    def kept_settings(self) -> dict:
        out = {name: self.value(name) for name in self._boxes if name not in ("contents", "Title", "Description")}
        if self._more_rows.count():
            out["more"] = self.more.isChecked()
        return out

    def _color_of(self, name: str) -> Optional[tuple]:
        value = self.value(name)
        if not value:
            return None
        color = self._colors()[value == "second"] if value in ("first", "second") else QColor(value)
        return QColor(color).getRgb()[:3]

    def options(self):
        v = self.value
        if self.ext == ".dds":
            kind = KINDS[v("kind")]
            return dds.Options(kind.id, v("color") if kind.marked or kind.light else True, v("old") if kind.old and kind.dxgi else None, v("levels"),
                               v("scaling"), v("light"), v("speed"), v("dither"), v("channel"), v("premultiplied") and kind.alpha,
                               v("contents"))
        if self.ext == ".png":
            texts = {name: v(name) for name in ("Title", "Author", "Description", "Copyright")}
            return png.Options(v("colors"), v("bits"), v("count"), v("dither"), v("level"), v("interlaced"), v("space"), v("dpi"), self._color_of("backdrop"),
                               v("channel"), texts, v("date"))
        if self.ext in (".jpg", ".jpeg"):
            return formats.JpgOptions(v("quality"), v("detail"), v("smaller"))
        return None

    def _matted(self) -> bool:
        if self.ext == ".dds":
            return not KINDS[self.value("kind")].alpha
        return self.ext == ".png" and self.value("colors") in (png.RGB, png.GRAY)

    def settings(self) -> dict:
        out = {"channel": self.channel.currentData(), "size": None if self.ext == ".svg" else self.sizes.currentData(), "options": self.options()}
        if self._matted():
            out["matte"] = self._color_of("background")
        return out

    def _sizes(self, *_args) -> None:
        if self._busy:
            return
        w, h = self._document.width, self._document.height
        own, contents = (w, h), self.value("contents") if self.ext == ".dds" else dds.FLAT
        side = formats.cube_side(w, h) if contents == dds.CUBE else 0
        if side:
            fit = project_files.export_size(side, side)[0]
            first, name = (w // side * fit, h // side * fit), lambda size: f"6 × {size[0] * side // w} × {size[0] * side // w}"
        else:
            first, name = project_files.export_size(w, h) if self.ext == ".dds" else own, lambda size: f"{size[0]} × {size[1]}"
        least = first[0] * side // w if side else min(first)
        sizes = [(first[0] >> i, first[1] >> i) for i in range(12) if i == 0 or least >> i >= 4]
        if contents == dds.VOLUME:
            sizes = [size for size in sizes if max(size) <= dds.VOLUME_SIDE] or sizes[-1:]
        self._busy = True
        self.sizes.clear()
        for size in sizes[:4]:
            self.sizes.addItem(name(size), size)
        if first != own and (contents != dds.VOLUME or max(own) <= dds.VOLUME_SIDE):
            self.sizes.addItem(L("{size} (its own size)", size=name(own)), own)
        self._busy = False
        self._look()

    def _usual_header(self, *_args) -> None:
        kind = KINDS[self.value("kind")]
        self._boxes["old"].setChecked(dds.Options(kind.id).old_header)

    def _show(self, **shown) -> None:
        for name, on in shown.items():
            self._lines[name].setVisible(bool(on))

    def _look(self, *_args) -> None:
        if self._busy or not self.sizes.count():
            return
        if self.ext == ".dds":
            self._look_dds()
        elif self.ext == ".png":
            self._look_png()

    def _look_dds(self) -> None:
        kind, options, contents = KINDS[self.value("kind")], self.options(), self.value("contents")
        size = self.sizes.currentData()
        side = formats.cube_side(*size) if contents == dds.CUBE else 0
        one, pictures = (side, side) if side else size, 6 if side else 1 if contents == dds.FLAT else self._pages
        box, most = self._boxes["levels"], dds.level_count(*one, dds.Options(contents=contents), pictures)
        if box.count() != max(2, most):
            chosen, self._busy = box.currentData(), True
            while box.count() > 2:
                box.removeItem(2)
            for count in range(2, most):
                box.addItem(L("{count} levels", count=count), count)
            _choose(box, chosen)
            self._busy, options = False, self.options()
        several = options.levels != 1
        self._show(color=kind.light or kind.marked and not options.old_header, speed=kind.id in dds.SPEEDY and fast.ON, channel=kind.channels in ("l", "la"),
                   background=not kind.alpha, dither=kind.coarse, scaling=several, light=several, contents=self._boxes["contents"].count() > 1,
                   old=kind.old and kind.dxgi and contents != dds.ARRAY, premultiplied=kind.alpha)
        self.size_text.setText(L("File size: {size}", size=_size_text(dds.file_size(*one, options, pictures))))
        good = all(dds.is_power_of_two(side) for side in one)
        self.ok.setEnabled(contents != dds.ARRAY or bool(kind.dxgi))
        if not self.ok.isEnabled():
            self.tell(L("A texture array cannot have this kind of colors."), "warning")
        elif not options.for_skins:
            self.tell(L("Not for a skin: the game shows those right only as BC7, BC3 or BC1 with sRGB colors and all mipmaps."), "warning")
        elif not good:
            self.tell(L("Not for a skin: the game needs sides like 1024, 2048 or 4096."), "warning")
        elif size != (self._document.width, self._document.height) and self.sizes.currentIndex() == 0:
            self.tell(L("The game needs sides like 1024, 2048 or 4096, so the picture is scaled."), "warning")
        else:
            self.tell("")

    def _look_png(self) -> None:
        colors, bits = self.value("colors"), self._boxes["bits"]
        gray = colors == png.GRAY
        if not gray and bits.currentData() < 8:
            _choose(bits, 8)
            return
        for i in range(3):
            bits.view().setRowHidden(i, not gray)
            bits.model().item(i).setEnabled(gray)
        few = gray and bits.currentData() < 8
        self._show(bits=colors not in (png.PALETTE, png.AUTO), count=colors == png.PALETTE, dither=colors == png.PALETTE or few,
                   channel=colors in (png.GRAY, png.GRAY_ALPHA), background=self._matted(), backdrop=colors not in (png.PALETTE, png.AUTO))
        if colors not in (png.PALETTE, png.AUTO) and bits.currentData() == 16 and self._document.bits == 8:
            self.tell(L("This picture has 8 bits per channel: 16 bits make the file larger, not finer."))
        elif colors not in (png.RGBA, png.RGB) or bits.currentData() == 16 or self.value("interlaced"):
            self.tell(L("For a skin in the game, RGB with 8 bits and without interlacing is the safe choice."))
        else:
            self.tell("")
