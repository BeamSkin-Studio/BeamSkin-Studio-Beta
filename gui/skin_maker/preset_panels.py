from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QMenu, QStyle, QStyledItemDelegate,
                               QToolButton, QVBoxLayout, QWidget)

from core.skin_maker import brush as brushes
from core.skin_maker import brush_tips, gradients, patterns, presets, shapes
from core.skin_maker.presets import BRUSHES, GRADIENTS, PATTERNS, SHAPES, STYLES
from gui.skin_maker.fields import NumberField, dim_label, tool_button
from gui.skin_maker.kit import COLORS, L, look_of, sound

FONTS = "fonts"
MINE = "My own"
_ENTRY = Qt.ItemDataRole.UserRole


@dataclass(frozen=True)
class Entry:
    key: str
    name: str
    value: object
    set: Optional[presets.Set] = None
    item: Optional[dict] = None

    def __eq__(self, other):
        return isinstance(other, Entry) and other.key == self.key

    def __hash__(self):
        return hash(self.key)


def entries(kind: str, store) -> list:
    out = []
    if kind == BRUSHES:
        there = brush_tips.names(brush_tips.folder)
        out.append((L("Built in"), [Entry(name, L(label), {"tip": name}) for name, label, own in there if not own]))
        out.append((L(MINE), [Entry(name, label, {"tip": name}) for name, label, own in there if own]))
    elif kind == PATTERNS:
        out.append((L("Built in"), [Entry(name, L(label), name) for name, (label, _rows) in patterns.PATTERNS.items()]))
    elif kind == GRADIENTS:
        out.append((L("Built in"), [Entry(f"made{i}", L(name), stops) for i, (name, stops) in enumerate(gradients.PRESETS)]))
        own = [stops for stops in (gradients.valid(v) for v in store.get("gradients", [])) if stops]
        out.append((L(MINE), [Entry(f"own{stops}", L("Gradient {number}", number=i + 1), stops) for i, stops in enumerate(own)]))
    elif kind == STYLES:
        out.append((L("Built in"), [Entry("none", L("No style"), {}), *(Entry(f"made{i}", L(name), value) for i, (name, value) in enumerate(_styles()))]))
    elif kind == SHAPES:
        out.append((L("Built in"), [Entry(name, L(label), name) for name, label in shapes.SHAPES.items() if name not in shapes.LINES]))
    elif kind == FONTS:
        out.append(("", [Entry(family, family, family) for family in QFontDatabase.families() if not family.startswith("@")]))
        return out
    for one in presets.listed(kind):
        found = []
        for i, item in enumerate(one.items):
            value = _value(kind, one, item)
            if value is not None:
                found.append(Entry(f"{one.path}|{i}|{item.get('name')}|{item.get('file', '')}", str(item.get("name") or one.name), value, one, item))
        if one.name == MINE:
            place = next((i for i, (title, _old) in enumerate(out) if title == L(MINE)), None)
            if place is not None:
                out[place] = (out[place][0], out[place][1] + found)
                continue
        out.append((L(MINE) if one.name == MINE else one.name, found))
    return [(title, found) for title, found in out if found]


def _value(kind: str, one, item: dict):
    if kind == BRUSHES:
        return {**{key: item[key] for key in item if key not in ("name", "file", "turns", "in_order")}, "tip": presets.tip_of(one, item)}
    if kind == PATTERNS:
        return patterns.OWN + presets.file_of(one, item)
    if kind == GRADIENTS:
        return gradients.valid(item.get("stops"))
    if kind == STYLES:
        return item.get("styles") if isinstance(item.get("styles"), dict) else None
    return item if item.get("points") else None


def _styles() -> tuple:
    def on(**more):
        return {"on": True, **more}
    return (("Drop shadow", {"shadow": on()}), ("Raised edge", {"bevel": on()}),
            ("Dark outline", {"stroke": on(color="#000000", size=6)}), ("White outline", {"stroke": on(color="#ffffff", size=6)}),
            ("Sticker", {"stroke": on(color="#ffffff", size=10), "shadow": on()}),
            ("Neon", {"outer_glow": on(color="#20d0ff", size=40), "stroke": on(color="#20d0ff", size=3)}))


_drawn: OrderedDict = OrderedDict()


def picture(kind: str, entry: Entry, size: QSize) -> QPixmap:
    key = (kind, entry.key, size.width(), size.height(), look_of())
    if key not in _drawn:
        made = QPixmap(size * 2)
        made.fill(Qt.GlobalColor.transparent)
        with QPainter(made) as p:
            p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.TextAntialiasing)
            try:
                _PAINT[kind](p, QRectF(made.rect()), entry.value)
            except (KeyError, ValueError, TypeError, IndexError, OSError) as e:
                print(f"[WARNING] skin_maker: preset {entry.name!a}: {type(e).__name__}: {e}")
        made.setDevicePixelRatio(2)
        _drawn[key] = made
        while len(_drawn) > 3000:
            _drawn.popitem(last=False)
    _drawn.move_to_end(key)
    return _drawn[key]


def _brush(p, area, value) -> None:
    white = look_of() == "gimp"
    p.fillRect(area, QColor("#ffffff" if white else COLORS["card_bg"]))
    side = min(area.width(), area.height()) - 8
    small = min(1.0, max(0.25, value.get("size", 60) / 40)) if value.get("tip") == brush_tips.ROUND else 1.0
    tip = value.get("tip", brush_tips.ROUND)
    if tip != brush_tips.ROUND and brush_tips.colored(tip):
        texels = np.ascontiguousarray(brush_tips.placed(tip, side, value.get("angle", 0), value.get("roundness", 100) / 100, 0, True))
        image = QImage(texels.data, texels.shape[1], texels.shape[0], 4 * texels.shape[1], QImage.Format.Format_ARGB32_Premultiplied)
    else:
        cover = brushes.tip(brushes.Brush(tip=tip, hardness=value.get("hardness", 80) / 100, roundness=value.get("roundness", 100) / 100,
                                          angle=value.get("angle", 0)), side * small)
        color = QColor("#000000" if white else COLORS["text"])
        texels = np.empty((*cover.shape, 4), np.uint8)
        texels[..., 0], texels[..., 1], texels[..., 2], texels[..., 3] = color.red(), color.green(), color.blue(), (cover * 255).clip(0, 255)
        image = QImage(texels.data, cover.shape[1], cover.shape[0], 4 * cover.shape[1], QImage.Format.Format_RGBA8888)
    p.drawImage(QPointF(area.center().x() - image.width() / 2, area.center().y() - image.height() / 2), image)


def _checked(p, area) -> None:
    p.fillRect(area, QColor("#ffffff"))
    for y in range(int(area.height()) // 12 + 1):
        for x in range(y % 2, int(area.width()) // 12 + 1, 2):
            p.fillRect(QRectF(area.x() + x * 12, area.y() + y * 12, 12, 12).intersected(area), QColor("#cccccc"))


def _pattern(p, area, value) -> None:
    from core.skin_maker.tiles import image_of
    if value.startswith(patterns.OWN):
        texels = patterns.picture(value)
        if texels is None:
            return
        _checked(p, area)
        image = image_of(np.ascontiguousarray(texels))
        scale = max(area.width() / image.width(), area.height() / image.height()) if max(image.width(), image.height()) > area.width() else 1.0
        if scale < 1:
            p.scale(scale, scale)
        p.fillRect(QRectF(0, 0, area.width() / min(1, scale), area.height() / min(1, scale)), image)
    else:
        texels = patterns.tile(value, QColor("#ffffff"), QColor("#202020"))[:64, :64]
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        p.scale(3, 3)
        p.drawImage(0, 0, image_of(np.ascontiguousarray(texels)).copy())


def _gradient(p, area, value) -> None:
    from PySide6.QtGui import QLinearGradient
    _checked(p, area)
    line = QLinearGradient(area.topLeft(), area.topRight())
    for at, color in gradients.resolved(value, _colors[0], _colors[1]):
        line.setColorAt(at, color)
    p.fillRect(area, line)


_colors = [QColor("#ff6600"), QColor("#ffffff")]


def _style(p, area, value) -> None:
    from core.skin_maker.document import Document
    from core.skin_maker.styles import STYLES
    from core.skin_maker.tiles import image_of
    side = 220
    document = Document(side, side)
    path = QPainterPath()
    path.addRoundedRect(QRectF(50, 50, side - 100, side - 100), 16, 16)
    from core.skin_maker import selection as sel
    from core.skin_maker.ops import FillOp
    layer = document.active or document.add_pixels("x")
    document.apply(FillOp(QColor("#8d99a6"), document.rect, selection=sel.from_path(side, side, path)), "x", layer)
    layer.styles = {key: {**STYLES[key].defaults(), **settings, "on": True} for key, settings in value.items() if key in STYLES}
    document._forget_styled()
    p.fillRect(area, QColor("#d9d9d9"))
    p.drawImage(area, image_of(np.ascontiguousarray(document.read(document.rect))).copy(), QRectF(0, 0, side, side))
    if not value:
        p.setPen(QPen(QColor("#d03030"), 4))
        p.drawLine(area.bottomLeft() + QPointF(8, -8), area.topRight() + QPointF(-8, 8))


def _shape(p, area, value) -> None:
    from core.skin_maker.layers import SHAPE_DEFAULTS
    inner = area.adjusted(12, 12, -12, -12)
    if isinstance(value, dict):
        path, wide = presets.path_of(value["points"]), value.get("wide", 1.0)
        width, height = (inner.width(), inner.width() / wide) if wide >= 1 else (inner.height() * wide, inner.height())
    else:
        width, height = inner.width(), inner.height()
        path = shapes.shape_path({**SHAPE_DEFAULTS, "shape": value, "width": width, "height": height, "radius": 12.0, "sides": 5, "inner": 0.5})
    p.translate(inner.center().x() - width / 2, inner.center().y() - height / 2)
    if isinstance(value, dict):
        p.scale(width, height)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(COLORS["text"]))
    p.drawPath(path)


def _font(p, area, value) -> None:
    font = QFont(value)
    font.setPixelSize(int(area.height() * 0.56))
    p.setFont(font)
    p.setPen(QColor(COLORS["text"]))
    p.drawText(area, Qt.AlignmentFlag.AlignCenter, "Aa")


_PAINT: dict = {BRUSHES: _brush, PATTERNS: _pattern, GRADIENTS: _gradient, STYLES: _style, SHAPES: _shape, FONTS: _font}
_SIZES = {BRUSHES: QSize(44, 44), PATTERNS: QSize(44, 44), GRADIENTS: QSize(58, 30), STYLES: QSize(48, 48), SHAPES: QSize(40, 40),
          FONTS: QSize(44, 40)}


class _Cell(QStyledItemDelegate):
    def __init__(self, grid: "Grid"):
        super().__init__(grid)
        self.grid = grid

    def sizeHint(self, _option, _index):
        return self.grid.cell + QSize(4, 4 + (13 if self.grid.numbers else 0))

    def paint(self, p, option, index):
        entry = index.data(_ENTRY)
        if entry is None:
            return
        place = QRect(option.rect.topLeft() + QPoint(2, 2), self.grid.cell)
        p.drawPixmap(place, picture(self.grid.kind, entry, self.grid.cell))
        if self.grid.numbers and entry.value.get("size"):
            font = p.font()
            font.setPixelSize(9)
            p.setFont(font)
            p.setPen(QColor(COLORS["text_secondary"]))
            p.drawText(QRect(place.left(), place.bottom() + 1, place.width(), 12), Qt.AlignmentFlag.AlignCenter, str(entry.value["size"]))
        chosen, over = entry.key == self.grid.current, bool(option.state & QStyle.StateFlag.State_MouseOver)
        if chosen or over:
            p.setPen(QPen(QColor(COLORS["accent"] if chosen else COLORS["text_muted"]), 2 if chosen else 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(place.adjusted(0, 0, -1, -1))


@sound
class Grid(QListWidget):
    chosen = Signal(object)
    used = Signal(object)

    def __init__(self, kind: str):
        super().__init__()
        self.kind, self.current, self.cell = kind, "", _SIZES[kind]
        self.numbers = kind == BRUSHES and look_of() == "photoshop"
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Static)
        self.setUniformItemSizes(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMouseTracking(True)
        self.setSpacing(0)
        self.setItemDelegate(_Cell(self))
        self.itemClicked.connect(lambda item: self.chosen.emit(item.data(_ENTRY)))
        self.itemDoubleClicked.connect(lambda item: self.used.emit(item.data(_ENTRY)))

    def show_all(self, found: list) -> None:
        self.clear()
        for entry in found:
            item = QListWidgetItem()
            item.setData(_ENTRY, entry)
            size = entry.value.get("size") if self.kind == BRUSHES else None
            item.setToolTip(f"{entry.name} ({size} px)" if size else entry.name)
            item.setData(Qt.ItemDataRole.AccessibleTextRole, entry.name)
            self.addItem(item)

    def mark(self, key: str) -> None:
        if key != self.current:
            self.current = key
            self.viewport().update()


class Chooser(QWidget):
    chosen = Signal(object)
    used = Signal(object)

    def __init__(self, kind: str, session, small: bool = False):
        super().__init__()
        self.kind, self.session, self._found = kind, session, []
        self._shown_as = None
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(5)
        row = QHBoxLayout()
        row.setSpacing(5)
        self.search = QLineEdit()
        self.search.setPlaceholderText(L("Search"))
        self.search.setAccessibleName(L("Search"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _t: self._later())
        row.addWidget(self.search, 1)
        self.sets = QComboBox()
        self.sets.setAccessibleName(L("Set"))
        self.sets.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.sets.setMinimumContentsLength(8)
        self.sets.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.sets.currentIndexChanged.connect(lambda _i: self._narrow())
        row.addWidget(self.sets, 1)
        column.addLayout(row)
        self.grid = Grid(kind)
        self.grid.chosen.connect(self.chosen)
        self.grid.used.connect(self.used)
        column.addWidget(self.grid, 1)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self._narrow)
        if small:
            self.setFixedSize(330, 300)
        self.fill()

    def _later(self) -> None:
        self._timer.start()

    def fill(self) -> None:
        self._found = entries(self.kind, self.session.store)
        was = self.sets.currentData()
        self.sets.blockSignals(True)
        self.sets.clear()
        self.sets.addItem(L("All sets"), "")
        for title, _found in self._found:
            self.sets.addItem(title, title)
        self.sets.setCurrentIndex(max(0, self.sets.findData(was)))
        self.sets.setVisible(len(self._found) > 1)
        self.sets.blockSignals(False)
        self._narrow()

    def _narrow(self) -> None:
        wanted, words = self.sets.currentData(), self.search.text().casefold().split()
        self.grid.show_all([entry for title, found in self._found if wanted in ("", None, title) for entry in found
                            if all(word in entry.name.casefold() for word in words)])

    def all(self) -> list:
        return [entry for _title, found in self._found for entry in found]

    def restyle(self) -> None:
        self.grid.numbers = self.kind == BRUSHES and look_of() == "photoshop"
        self.fill()


_BRUSH_KEYS = ("tip", "size", "spacing", "angle", "roundness", "hardness", "scatter", "size_jitter", "angle_jitter", "follow", "pressure_size")


def _brush_tool(session) -> str:
    name = session.tool.name if session.tool is not None else ""
    return name if name and any(s.key == "tip" for s in session.tool.shown) else "brush"


def use(kind: str, entry: Entry, session, choose_tool: bool = False) -> None:
    from gui.skin_maker.tools import fitting
    if kind == BRUSHES:
        name = _brush_tool(session)
        if session.tool is None or session.tool.name != name:
            session.command("_use_tool", name)
        tool, options = session.tools[name], session.options[name]
        for s in tool.shown:
            if s.key in entry.value:
                options[s.key] = fitting(s, type(s.default)(entry.value[s.key]))
            elif s.key in _BRUSH_KEYS and len(entry.value) > 1 and s.key != "size":
                options[s.key] = s.default
        session.options_changed.emit(name)
    elif kind == PATTERNS:
        for name in ("bucket", "pattern_stamp"):
            if name in session.options:
                session.options[name]["picture"] = entry.value
                if "filled" in session.options[name]:
                    session.options[name]["filled"] = "pattern"
                session.options_changed.emit(name)
        if choose_tool:
            session.command("_use_tool", "bucket")
    elif kind == GRADIENTS:
        session.set_option("gradient", "stops", entry.value)
        if choose_tool:
            session.command("_use_tool", "gradient")
    elif kind == STYLES:
        session.guarded(session.command, "use_style", entry.value, entry.name)
    elif kind == SHAPES:
        session.set_option("shape_custom", "custom", _name_of(SHAPES, entry))
        if choose_tool:
            session.command("_use_tool", "shape_custom")
    elif kind == FONTS:
        session.set_option("text", "family", entry.value)
        if choose_tool:
            session.command("_use_tool", "text")


_ADDS = {BRUSHES: "Keep the brush as it is set now", PATTERNS: "New pattern from what is selected", GRADIENTS: "Keep the gradient of the tool",
         STYLES: "New style from the layer"}


def _texts():
    return (L("Keep the brush as it is set now"), L("New pattern from what is selected"), L("Keep the gradient of the tool"),
            L("New style from the layer"), L("My own"), L("Raised edge"), L("Dark outline"), L("White outline"), L("Sticker"), L("Neon"))


class PresetsPanel(QWidget):

    def __init__(self, kind: str, session):
        super().__init__()
        self.kind, self.session, self._last = kind, session, None
        self._stale = True
        self._column = column = QVBoxLayout(self)
        column.setContentsMargins(6, 6, 6, 4)
        column.setSpacing(5)
        self.size_field = NumberField(L("Size"), 60, 1, 2000, "px", curved=True, upright=True)
        self.size_field.changed.connect(lambda v: self._set("size", v))
        column.addWidget(self.size_field)
        self.chooser = Chooser(kind, session)
        self.chooser.chosen.connect(lambda entry: self._use(entry, False))
        self.chooser.used.connect(lambda entry: self._use(entry, True))
        grid = self.chooser.grid
        grid.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        grid.customContextMenuRequested.connect(self._menu)
        column.addWidget(self.chooser, 1)
        self.gap_field = NumberField(L("Spacing"), 12, 1, 300, "%", upright=True)
        self.gap_field.changed.connect(lambda v: self._set("spacing", v))
        column.addWidget(self.gap_field)
        self.foot = QHBoxLayout()
        self.foot.setSpacing(2)
        column.addLayout(self.foot)
        if kind in _ADDS:
            self.foot.addWidget(tool_button("add", L(_ADDS[kind]), lambda _c=False: session.guarded(self._add), size=16))
        if kind != FONTS:
            self.foot.addWidget(tool_button("open", L("Add files..."), lambda _c=False: session.command("add_preset_files", kind), size=16))
        self.foot.addStretch(1)
        if kind != FONTS:
            self.away = tool_button("delete", L("Delete"), lambda _c=False: self._drop(self._entry()), size=16)
            self.foot.addWidget(self.away)
        session.presets_changed.connect(self.fill)
        session.options_changed.connect(lambda _name: self._renew())
        session.tool_changed.connect(self._renew)
        if kind == GRADIENTS:
            session.colors_changed.connect(self._recolor)
        self.set_look()

    def set_look(self) -> None:
        look = look_of()
        self.size_field.setVisible(self.kind == BRUSHES and look == "photoshop")
        self.gap_field.setVisible(self.kind == BRUSHES and look == "gimp")
        self._stale = True
        if self.isVisible():
            self._fill_now()

    def showEvent(self, event):
        super().showEvent(event)
        if self._stale:
            self._fill_now()

    def fill(self) -> None:
        self._stale = True
        if self.isVisible():
            self._fill_now()

    def _fill_now(self) -> None:
        self._stale = False
        if self.kind == GRADIENTS:
            _colors[:] = self.session.first, self.session.second
        self.chooser.restyle()
        self._renew()

    def _recolor(self) -> None:
        _colors[:] = self.session.first, self.session.second
        for key in [key for key in _drawn if key[0] == GRADIENTS]:
            del _drawn[key]
        self.chooser.grid.viewport().update()

    def _entry(self) -> Optional[Entry]:
        return next((entry for entry in self.chooser.all() if entry.key == self.chooser.grid.current), None)

    def _renew(self) -> None:
        session, key = self.session, ""
        if self._stale or not self.isVisible() or session.tool is None:
            return
        if self.kind == BRUSHES:
            options = session.options[_brush_tool(session)]
            last = self._last
            if last is not None and last.value.get("tip") == options["tip"] and all(
                    options.get(k) == v for k, v in last.value.items() if k in ("roundness", "angle", "hardness") and k in options):
                key = last.key
            else:
                key = next((e.key for e in self.chooser.all() if len(e.value) == 1 and e.value["tip"] == options["tip"]), "")
            self.size_field.set(options["size"])
            self.gap_field.set(options.get("spacing", 12))
        elif self.kind == PATTERNS:
            key = next((e.key for e in self.chooser.all() if e.value == session.options["bucket"]["picture"]), "")
        elif self.kind == GRADIENTS:
            key = next((e.key for e in self.chooser.all() if e.value == session.options["gradient"]["stops"]), "")
        elif self.kind == FONTS:
            key = session.options["text"]["family"]
        elif self._last is not None:
            key = self._last.key
        self.chooser.grid.mark(key)

    def _set(self, name: str, value) -> None:
        tool = _brush_tool(self.session)
        self.session.set_option(tool, name, value)

    def step(self, by: int) -> None:
        if self._stale:
            self._fill_now()
        found = self.chooser.all()
        if found:
            now = self._last if self._last in found else self._entry()
            at = found.index(now) if now in found else -1 if by > 0 else len(found)
            self._use(found[max(0, min(len(found) - 1, at + by))], False)

    def _use(self, entry: Entry, choose_tool: bool) -> None:
        if entry is None:
            return
        self._last = entry
        use(self.kind, entry, self.session, choose_tool)
        self.chooser.grid.mark(entry.key)
        self._renew()

    def _add(self) -> None:
        session = self.session
        if self.kind == PATTERNS:
            session.command("new_pattern")
            return
        if self.kind == GRADIENTS:
            stops = session.options["gradient"]["stops"]
            session.command("keep_preset", GRADIENTS, {"stops": [list(s) for s in stops]}, L("Gradient"))
        elif self.kind == STYLES:
            layer = session.document.active if session.document is not None else None
            if layer is None or not any(s.get("on") for s in layer.styles.values()):
                session.message.emit(L("The layer has no styles. Give it some first."), "info")
                return
            session.command("keep_preset", STYLES, {"styles": {k: dict(v) for k, v in layer.styles.items() if v.get("on")}}, layer.name)
        else:
            name = _brush_tool(session)
            options = {k: v for k, v in session.options[name].items() if k in _BRUSH_KEYS}
            session.command("keep_brush", options)

    def _drop(self, entry: Optional[Entry]) -> None:
        if entry is None:
            return
        store = self.session.store
        if entry.set is not None:
            presets.drop(entry.set, entry.item)
        elif self.kind == GRADIENTS and entry.key.startswith("own"):
            store.set("gradients", [list(map(list, g)) for g in (gradients.valid(v) for v in store.get("gradients", [])) if g and g != entry.value])
            store.save()
        elif self.kind == BRUSHES and str(entry.value.get("tip", "")).startswith(brush_tips.OWN):
            brush_tips.forget(entry.value["tip"])
        else:
            self.session.message.emit(L("This one is built in and stays."), "info")
            return
        for options in self.session.options.values():
            if self.kind == BRUSHES and entry.value.get("tip") != brush_tips.ROUND and options.get("tip") == entry.value.get("tip"):
                options["tip"] = brush_tips.ROUND
            if self.kind == PATTERNS and options.get("picture") == entry.value:
                options["picture"] = "large_checks"
        self.session.presets_changed.emit()
        self._renew()

    def _menu(self, at) -> None:
        item = self.chooser.grid.itemAt(at)
        entry = item.data(_ENTRY) if item is not None else None
        menu = QMenu(self)
        if entry is not None:
            menu.addAction(L("Use it"), lambda: self._use(entry, True))
            if self.kind == GRADIENTS:
                menu.addAction(L("Put it over the layer"), lambda: self.session.guarded(self._overlay, entry))
            if entry.set is not None or entry.key.startswith("own"):
                menu.addSeparator()
                menu.addAction(L("Delete"), lambda: self._drop(entry))
            if entry.set is not None and len(entry.set.items) > 1:
                menu.addAction(L("Delete the set “{name}”", name=entry.set.name), lambda: self.session.command("drop_preset_set", entry.set))
            menu.addSeparator()
        if self.kind != FONTS:
            menu.addAction(L("Add files..."), lambda: self.session.command("add_preset_files", self.kind))
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(self.chooser.grid.viewport().mapToGlobal(at))

    def _overlay(self, entry: Entry) -> None:
        ends = gradients.resolved(entry.value, self.session.first, self.session.second)
        self.session.command("use_style", {"gradient_overlay": {"on": True, "from": ends[0][1].name(), "to": ends[-1][1].name()}}, entry.name, True)


_PARTS = (("Brush tip shape", ("tip", "size", "angle", "roundness", "hardness", "spacing")),
          ("Shape dynamics", ("size_jitter", "angle_jitter", "follow", "pressure_size", "fade", "fades", "colors")),
          ("Scattering", ("scatter",)),
          ("Color dynamics", ("second_jitter", "hue_jitter", "saturation_jitter", "light_jitter")),
          ("Transfer", ("flow_jitter", "pressure_opacity")),
          ("Smoothing and airbrush", ("smoothing", "airbrush")))


@sound
class _Sample(QWidget):

    def __init__(self, session):
        super().__init__()
        self.session, self._picture, self._asked = session, None, None
        self.setFixedHeight(74)
        self.setAccessibleName(L("Preview"))
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._make)

    def renew(self) -> None:
        if self.isVisible():
            self._timer.start()

    def showEvent(self, event):
        super().showEvent(event)
        self._timer.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._timer.start()

    def _make(self) -> None:
        from core.skin_maker.document import Document
        from core.skin_maker.tiles import image_of
        tool = self.session.tool
        if tool is None or not hasattr(tool, "brush"):
            self._picture = None
            self.update()
            return
        brush, width, height = tool.brush(), max(60, self.width()) * 2, self.height() * 2
        large = brush.size
        brush.size = min(large, height * 0.42)
        brush.fade *= brush.size / max(1, large) if large > brush.size else 1
        if brush.fade:
            brush.fade = min(brush.fade, width * 0.8)
        document = Document(width, height)
        layer = document.active or document.add_pixels("x")
        edit = document.edit(layer, "x")
        stroke = brushes.Stroke(edit, brush, brushes.PAINT, QColor(COLORS["text"]) if not (brush.hue_jitter or brush.second_jitter) else self.session.first)
        stroke._chance = np.random.default_rng(4)
        for i in range(61):
            t = i / 60
            press = 0.25 + 0.75 * np.sin(np.pi * t) if brush.pressure_size or brush.pressure_opacity else 1.0
            stroke.move_to(width * (0.08 + 0.84 * t), height / 2 - np.sin(2 * np.pi * t) * height * 0.2, float(press))
        self._picture = image_of(np.ascontiguousarray(document.read(document.rect))).copy()
        self.update()

    def paintEvent(self, _event):
        with QPainter(self) as p:
            p.fillRect(self.rect(), QColor(COLORS["card_bg"]))
            if self._picture is not None:
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                p.drawImage(QRectF(0, 0, self._picture.width() / 2, self._picture.height() / 2), self._picture)


class BrushSettings(QWidget):

    def __init__(self, session):
        from PySide6.QtWidgets import QScrollArea
        super().__init__()
        self.session, self._fields, self._stale = session, {}, True
        column = QVBoxLayout(self)
        column.setContentsMargins(6, 6, 6, 4)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        column.addWidget(self.scroll, 1)
        self.sample = _Sample(session)
        column.addWidget(self.sample)
        session.tool_changed.connect(self.set_look)
        session.options_changed.connect(self._renew)
        session.colors_changed.connect(self.sample.renew)

    def showEvent(self, event):
        super().showEvent(event)
        if self._stale:
            self._fill()

    def set_look(self) -> None:
        self._stale = True
        if self.isVisible():
            self._fill()

    def _fill(self) -> None:
        from PySide6.QtWidgets import QLabel

        from gui.skin_maker.fields import field_for
        from gui.skin_maker.pickers import picker_for
        self._stale, self._fields, tool = False, {}, self.session.tool
        inner = QWidget()
        column = QVBoxLayout(inner)
        column.setContentsMargins(2, 2, 8, 2)
        column.setSpacing(6)
        there = {s.key: s for s in tool.shown} if tool is not None else {}
        if "size" in there and "spacing" in there:
            for title, keys in _PARTS:
                mine = [there[key] for key in keys if key in there]
                if not mine:
                    continue
                head = QLabel(L(title))
                head.setStyleSheet("font-weight:700; padding-top:4px;")
                column.addWidget(head)
                for s in mine:
                    field = picker_for(s, tool.value(s.key), True, self.session)
                    if field is None:
                        field = field_for(s, tool.value(s.key), lambda value, key=s.key: self._set(key, value), True)
                    else:
                        field.changed.connect(lambda value, key=s.key: self._set(key, value))
                    self._fields[s.key] = field
                    column.addWidget(field)
        else:
            text = dim_label(L("Choose a painting tool to see how its brush is set."))
            text.setWordWrap(True)
            column.addWidget(text)
        column.addStretch(1)
        inner.setObjectName("bare")
        self.scroll.setWidget(inner)
        self._look()
        self.sample.setVisible(bool(self._fields))
        self.sample.renew()

    def _set(self, key: str, value) -> None:
        self.session.set_option(self.session.tool.name, key, value)

    def _look(self) -> None:
        options = self.session.options.get(self.session.tool.name, {}) if self.session.tool is not None else {}
        for key, on in (("fades", bool(options.get("fade"))), ("colors", bool(options.get("fade")) and options.get("fades") == "color")):
            if key in self._fields:
                self._fields[key].setVisible(on)

    def _renew(self, name: str) -> None:
        if self._stale or self.session.tool is None or name != self.session.tool.name:
            return
        for key, field in self._fields.items():
            field.put(self.session.options[name][key])
        self._look()
        self.sample.renew()


def _name_of(kind: str, entry: Entry) -> str:
    return presets.shape_name(entry.set, entry.item) if kind == SHAPES and entry.set is not None else entry.value


class PictureField(QWidget):
    changed = Signal(object)

    def __init__(self, label: str, value: str, session, kind: str, upright: bool = False):
        super().__init__()
        self._value, self.session, self.kind = value, session, kind
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        if upright:
            name = dim_label(label)
            name.setMinimumWidth(74)
            row.addWidget(name)
        self.button = QToolButton()
        self.button.setIconSize(QSize(24, 24))
        self.button.setAccessibleName(label)
        self.button.setToolTip(label)
        self.button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.button.clicked.connect(self._open)
        row.addWidget(self.button)
        if upright:
            row.addStretch(1)
        self.put(value)

    def put(self, value) -> None:
        self._value = value
        shown = (presets.shape_of(value) or value) if self.kind == SHAPES else value
        self.button.setIcon(QIcon(picture(self.kind, Entry(f"field {value}", value, shown), QSize(24, 24))))

    def _open(self) -> None:
        choose_from(self.button, self.kind, self.session, self._take, lambda entry: _name_of(self.kind, entry) == self._value)

    def _take(self, entry: Entry) -> None:
        self.put(_name_of(self.kind, entry))
        self.changed.emit(self._value)


def choose_from(under: QWidget, kind: str, session, take: Callable, current: Callable = lambda entry: False) -> None:
    from gui.skin_maker.pickers import _popup
    inner = QWidget()
    column = QVBoxLayout(inner)
    column.setContentsMargins(8, 8, 8, 8)
    chooser = Chooser(kind, session, True)
    column.addWidget(chooser)
    row = QHBoxLayout()
    menu = _popup(under, inner)
    more = tool_button("open", L("Add files..."), lambda _c=False: (menu.close(), QTimer.singleShot(0, lambda: session.command("add_preset_files", kind))), size=16)
    row.addWidget(more)
    row.addWidget(dim_label(L("Add files...")))
    row.addStretch(1)
    column.addLayout(row)
    chooser.grid.mark(next((entry.key for entry in chooser.all() if current(entry)), ""))

    def chosen(entry):
        menu.close()
        take(entry)
    chooser.chosen.connect(chosen)
    menu.popup(under.mapToGlobal(QPoint(0, under.height() + 2)))
