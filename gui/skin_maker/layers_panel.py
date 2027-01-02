from __future__ import annotations

from typing import Optional

import numpy as np
from PySide6.QtCore import QEvent, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QStyle,
                               QStyledItemDelegate, QToolButton, QVBoxLayout, QWidget)

from core.skin_maker import depth
from core.skin_maker import selection as sel
from core.skin_maker import styles
from core.skin_maker.blend import MODES
from core.skin_maker.filters import FILTERS
from core.skin_maker.layers import COLOR, PALETTE, AdjustLayer, GroupLayer, VectorLayer
from core.skin_maker.tiles import TILE
from gui.skin_maker.canvas import held
from gui.skin_maker.fields import NumberField, _named, fill_modes, main_window, tool_button
from gui.skin_maker.kit import COLORS, L, chosen_frame, look_of, pixmap, sound
from gui.skin_maker.layer_commands import ADJUST, rows
from gui.skin_maker.session import Session

_EYE, _STEP = 26, 14
_LAYER = Qt.ItemDataRole.UserRole


@sound
class _Row(QStyledItemDelegate):

    def __init__(self, panel: "LayersPanel"):
        super().__init__(panel)
        self.panel = panel

    def sizeHint(self, _option, _index):
        return QSize(120, 62 if self.panel.windows else {"photoshop": 38, "gimp": 34}.get(look_of(), 40))

    def parts(self, row: QRect, layer) -> dict:
        thumb, windows = self.panel.thumb, self.panel.windows
        depth, above = 0, layer.parent
        while above is not None and above.parent is not None:
            depth, above = depth + 1, above.parent
        out = {"eye": QRect(row.right() - _EYE + 1 if windows else row.left(), row.top(), _EYE, row.height())}
        gimp = look_of() == "gimp"
        if gimp:
            out |= {"lock": QRect(row.left() + _EYE, row.top(), _EYE, row.height()),
                    "fx": QRect(row.left() + 2 * _EYE, row.top(), _EYE, row.height())}
            out = {name: place for name, place in out.items() if name == "eye" or (
                bool(layer.styles) if name == "fx" else layer.lock_pixels or layer.lock_position or layer.lock_alpha)}
        x, y = row.left() + (6 if windows else (3 if gimp else 1) * _EYE + 4 + (4 if look_of() else 0)) + depth * _STEP, row.top() + (row.height() - thumb.height()) // 2
        if isinstance(layer, GroupLayer):
            out["arrow"] = QRect(x, row.top(), 16, row.height())
            x += 16
        if layer.clip:
            out["clip"] = QRect(x, row.top(), 14, row.height())
            x += 14
        wide = thumb.width() if not isinstance(layer, (GroupLayer, AdjustLayer)) else 26
        out["thumb"] = QRect(x, y, wide, thumb.height())
        x += wide + 5
        if layer.mask is not None:
            out["mask"] = QRect(x, y, thumb.width(), thumb.height())
            x += thumb.width() + 5
        right = row.right() - (_EYE if windows else 4)
        for name, there in (("lock", layer.lock_pixels or layer.lock_position or layer.lock_alpha), ("fx", bool(layer.styles)),
                            ("paint", layer.channel == PALETTE and self.panel.session.document.colorable and not isinstance(layer, GroupLayer))):
            if there and name not in out:
                right -= 18
                out[name] = QRect(right, row.top() + (row.height() - 16) // 2, 16, 16)
        out["name"] = QRect(x, row.top(), max(10, right - x - 2), row.height())
        return out

    def paint(self, p, option, index):
        layer = index.data(_LAYER)
        document = self.panel.session.document
        if layer is None or document is None:
            return
        chosen = bool(option.state & QStyle.StateFlag.State_Selected)
        active, parts, seen = layer is document.active, self.parts(option.rect, layer), layer.visible
        p.save()
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        if (chosen or active) and self.panel.windows:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            chosen_frame(p, option.rect) if active else p.fillRect(option.rect, QColor(COLORS["chosen"]))
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
        elif (chosen or active) and look_of():
            p.fillRect(option.rect, QColor(COLORS["chosen"]))
        elif chosen or active:
            p.fillRect(option.rect, QColor(COLORS["card_hover"]))
            if active:
                p.fillRect(QRect(option.rect.left(), option.rect.top(), 2, option.rect.height()), QColor(COLORS["accent"]))
        text = QColor(COLORS["text"] if seen else COLORS["text_muted"])

        def sign(name, where, color, size):
            c = QRectF(where).center()
            p.drawPixmap(QRectF(c.x() - size / 2, c.y() - size / 2, size, size), pixmap(name, color, 20), QRectF(0, 0, 40, 40))
        if self.panel.windows:
            c = QRectF(parts["eye"]).center()
            box = QRectF(c.x() - 7, c.y() - 7, 14, 14)
            p.setPen(QPen(QColor("#5fa4e6" if seen else COLORS["text_secondary"]), 1))
            p.setBrush(QColor("#2f7fd0" if seen else "transparent"))
            p.drawRoundedRect(box, 2.5, 2.5)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if seen:
                sign("check", parts["eye"], "#ffffff", 11)
        elif look_of():
            if seen:
                sign("eye", parts["eye"], text.name(), 17)
        else:
            sign("eye" if seen else "eye_off", parts["eye"], text.name(), 17)
        if "arrow" in parts:
            sign("group_open" if layer.open else "group_closed", parts["arrow"], text.name(), 12)
        if "clip" in parts:
            sign("clip", parts["clip"], COLORS["text_secondary"], 14)
        for name in ("thumb", "mask"):
            if name not in parts:
                continue
            if name == "thumb" and isinstance(layer, (GroupLayer, AdjustLayer)):
                sign("folder" if isinstance(layer, GroupLayer) else "adjust", parts[name], text.name(), 20)
            else:
                picture = self.panel.pictures.get((layer.id, name))
                if picture is not None:
                    p.setOpacity(1 if seen else 0.45)
                    p.drawPixmap(parts[name], picture)
                    if self.panel.windows:
                        side = picture.deviceIndependentSize()
                        wide, high = self.panel.shape_of(side)
                        c = QRectF(parts[name]).center()
                        p.setPen(QPen(QColor(150, 150, 150, 120), 1))
                        p.drawRect(QRectF(c.x() - wide / 2, c.y() - high / 2, wide, high))
                    p.setOpacity(1)
            if name == "mask" and not layer.mask_on:
                p.setPen(QPen(QColor("#ff4040"), 2))
                box = QRectF(parts[name]).adjusted(2, 2, -2, -2)
                p.drawLine(box.topLeft(), box.bottomRight())
                p.drawLine(box.topRight(), box.bottomLeft())
            if active and layer.mask is not None and (name == "mask") == document.on_mask:
                p.setPen(QPen(QColor("#ffffff"), 1.6))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(QRectF(parts[name]).adjusted(-1, -1, 1, 1))
        for name, icon in (("lock", "lock"), ("fx", "style"), ("paint", "palette")):
            if name in parts:
                sign(icon, parts[name], COLORS["accent"] if name == "paint" or name == "fx" and styles.active(layer) else COLORS["text_secondary"], 15)
        p.setPen(text)
        font = option.font
        font.setUnderline(self._under_clipped(layer))
        font.setBold(look_of() == "gimp" and active)
        p.setFont(font)
        place = parts["name"]
        p.drawText(place, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   p.fontMetrics().elidedText(layer.name.replace("\n", " "), Qt.TextElideMode.ElideRight, place.width()))
        if look_of() == "photoshop":
            p.setPen(QPen(QColor(COLORS["app_bg"]), 1))
            p.drawLine(option.rect.left() + _EYE + 2, option.rect.top(), option.rect.left() + _EYE + 2, option.rect.bottom())
        if not self.panel.windows and look_of() != "gimp":
            p.setPen(QPen(QColor(COLORS["border"] if not look_of() else COLORS["app_bg"]), 1))
            p.drawLine(option.rect.bottomLeft(), option.rect.bottomRight())
        p.restore()

    @staticmethod
    def _under_clipped(layer) -> bool:
        if layer.clip or layer.parent is None:
            return False
        siblings = layer.parent.children
        i = siblings.index(layer) + 1
        return i < len(siblings) and siblings[i].clip

    def createEditor(self, parent, _option, _index):
        return QLineEdit(parent)

    def setEditorData(self, editor, index):
        editor.setText(index.data(_LAYER).name)
        editor.selectAll()

    def setModelData(self, editor, _model, index):
        self.panel.rename(index.data(_LAYER), editor.text().strip())

    def updateEditorGeometry(self, editor, option, index):
        place = self.parts(option.rect, index.data(_LAYER))["name"]
        editor.setGeometry(place.adjusted(-6, 5, 0, -5))


@sound
class _List(QListWidget):
    def __init__(self, panel: "LayersPanel"):
        super().__init__()
        self.panel = panel
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.EditKeyPressed)
        self.setUniformItemSizes(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setAccessibleName(L("Layers"))
        self._sweep: Optional[bool] = None

    def _part(self, event) -> tuple:
        spot = event.position().toPoint()
        item = self.itemAt(spot)
        if item is None:
            return None, "", spot
        layer = item.data(_LAYER)
        for name, area in self.itemDelegate().parts(self.visualItemRect(item), layer).items():
            if area.contains(spot):
                return layer, name, spot
        return layer, "name", spot

    def mousePressEvent(self, event):
        layer, part, spot = self._part(event)
        if layer is not None and event.button() == Qt.MouseButton.LeftButton and self.panel.clicked(
                layer, part, held(event.modifiers()), self.visualItemRect(self.itemAt(spot)), spot):
            self._sweep = layer.visible if part == "eye" and not held(event.modifiers()) else None
            return
        super().mousePressEvent(event)
        if layer is not None and event.button() == Qt.MouseButton.LeftButton and not held(event.modifiers()):
            self.panel.aim(layer, part)

    def mouseMoveEvent(self, event):
        if self._sweep is not None:
            layer, _part, _spot = self._part(event)
            if layer is not None and layer.visible != self._sweep:
                self.panel.show_layer(layer, self._sweep)
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._sweep is not None:
            self._sweep = None
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        layer, part, _spot = self._part(event)
        if layer is not None and event.button() == Qt.MouseButton.LeftButton:
            self.panel.double_clicked(layer, part)

    def dropEvent(self, event):
        item, place = self.itemAt(event.position().toPoint()), self.dropIndicatorPosition()
        event.setDropAction(Qt.DropAction.IgnoreAction)
        event.accept()
        where = QAbstractItemView.DropIndicatorPosition
        self.panel.dropped(item.data(_LAYER) if item is not None else None,
                           "on" if place == where.OnItem else "above" if place == where.AboveItem else "below")

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            item = self.itemAt(self.viewport().mapFromGlobal(event.globalPos()))
            if item is not None:
                item.setToolTip(self.panel.told(item.data(_LAYER)))
        return super().event(event)


@sound
class _Heads(QWidget):

    def __init__(self):
        super().__init__()
        self.setFixedHeight(28)

    def paintEvent(self, _event):
        with QPainter(self) as p:
            p.fillRect(self.rect(), QColor(COLORS["frame_bg"]))
            p.setPen(QColor("#4b4b4b"))
            p.drawRect(self.rect().adjusted(0, 0, -1, -1))
            for i, name in enumerate(("eye", "lock", "style")):
                p.drawPixmap(QRectF(i * _EYE + 6, 6, 16, 16), pixmap(name, COLORS["text"], 20), QRectF(0, 0, 40, 40))
                p.drawLine((i + 1) * _EYE + 1, 0, (i + 1) * _EYE + 1, self.height())


def every(group: GroupLayer) -> list:
    out = []
    for layer in reversed(group.children):
        out.append(layer)
        if isinstance(layer, GroupLayer):
            out += every(layer)
    return out


_SIEVES = (("kind", "Kind"), ("name", "Name"), ("effect", "Effect"), ("mode", "Mode"), ("attribute", "Attribute"))
_KINDS = (("layers", "Pixel layers"), ("adjust", "Adjustment layers"), ("text", "Text layers"), ("shape", "Shape layers"), ("folder", "Groups"))
_TRAITS = (("visible", "Visible"), ("hidden", "Hidden"), ("locked", "Locked"), ("mask", "With a mask"), ("clip", "Clipped"), ("styles", "With styles"),
           ("empty", "Empty"))


def _texts():
    return (L("Kind"), L("Name"), L("Effect"), L("Mode"), L("Attribute"), L("Pixel layers"), L("Adjustment layers"), L("Text layers"), L("Shape layers"),
            L("Groups"), L("Visible"), L("Hidden"), L("Locked"), L("With a mask"), L("Clipped"), L("With styles"), L("Empty"))


class Sieve(QWidget):
    changed = Signal()

    def __init__(self, session: Session):
        super().__init__()
        self.session = session
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(3)
        self.by = QComboBox()
        self.by.setAccessibleName(L("Filter the layers by"))
        self.by.setToolTip(L("Filter the layers by"))
        self.by.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        for key, label in _SIEVES:
            self.by.addItem(L(label), key)
        self.by.currentIndexChanged.connect(lambda _i: self._look())
        row.addWidget(self.by, 1)
        self.kinds = {}
        for sign, label in _KINDS:
            button = tool_button(sign, L(label), checkable=True, size=15)
            button.toggled.connect(lambda _on: self._tell())
            self.kinds[sign] = button
            row.addWidget(button)
        self.name = QLineEdit()
        self.name.setAccessibleName(L("Name"))
        self.name.setClearButtonEnabled(True)
        self.name.textChanged.connect(lambda _t: self._tell())
        row.addWidget(self.name, 2)
        self.choice = QComboBox()
        self.choice.setAccessibleName(L("Filter the layers by"))
        self.choice.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.choice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.choice.setMinimumContentsLength(8)
        self.choice.currentIndexChanged.connect(lambda _i: self._tell())
        row.addWidget(self.choice, 2)
        self.switch = tool_button("live", L("Switch the filter on or off"), checkable=True, size=14)
        self.switch.setChecked(True)
        self.switch.toggled.connect(lambda _on: self.changed.emit())
        row.addWidget(self.switch)
        self._look()

    def _look(self) -> None:
        by = self.by.currentData()
        for button in self.kinds.values():
            button.setVisible(by == "kind")
        self.name.setVisible(by == "name")
        self.choice.setVisible(by in ("effect", "mode", "attribute"))
        self.choice.blockSignals(True)
        self.choice.clear()
        for key, label in ((name, style.label) for name, style in styles.STYLES.items()) if by == "effect" else (
                (name, label) for name, (label, _mode) in MODES.items()) if by == "mode" else _TRAITS:
            self.choice.addItem(L(label), key)
        self.choice.blockSignals(False)
        self._tell()

    def _tell(self) -> None:
        self.switch.blockSignals(True)
        self.switch.setChecked(True)
        self.switch.blockSignals(False)
        self.changed.emit()

    def is_on(self) -> bool:
        by = self.by.currentData()
        asked = any(b.isChecked() for b in self.kinds.values()) if by == "kind" else bool(self.name.text().strip()) if by == "name" else True
        return self.switch.isChecked() and asked

    def lets(self, layer) -> bool:
        by, wanted = self.by.currentData(), self.choice.currentData()
        if by == "kind":
            kind = "folder" if isinstance(layer, GroupLayer) else "adjust" if isinstance(layer, AdjustLayer) else (
                "text" if layer.content == "text" else "shape") if isinstance(layer, VectorLayer) else "layers"
            return self.kinds[kind].isChecked()
        if by == "name":
            return self.name.text().strip().casefold() in layer.name.casefold()
        if by == "effect":
            return wanted in styles.active(layer)
        if by == "mode":
            return layer.mode == wanted
        return {"visible": layer.visible, "hidden": not layer.visible, "locked": layer.lock_pixels or layer.lock_position or layer.lock_alpha,
                "mask": layer.mask is not None, "clip": layer.clip, "styles": bool(styles.active(layer)),
                "empty": layer.kind == "pixels" and not layer.surface.cells}[wanted]


class LayersPanel(QWidget):
    def __init__(self, session: Session, actions: dict, parent=None):
        super().__init__(parent)
        self.session, self.actions = session, actions
        self._document, self._filling = None, False
        self._shape: list = []
        self._solo: Optional[tuple] = None
        self.pictures: dict = {}
        column = QVBoxLayout(self)
        column.setContentsMargins(8, 8, 8, 6)
        column.setSpacing(7)
        self.head = QWidget()
        self._head_look = None
        QVBoxLayout(self.head).setContentsMargins(0, 0, 0, 0)
        self._make_head()
        column.addWidget(self.head)
        self.channel = QComboBox()
        self.channel.addItem(L("Artwork"), COLOR)
        self.channel.addItem(L("Paint mask (red, green, blue = paint 1, 2, 3)"), PALETTE)
        self.channel.setAccessibleName(L("What the layer is for"))
        self.channel.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.channel.setMinimumContentsLength(12)
        self.channel.currentIndexChanged.connect(lambda _i: self._set("channel", self.channel.currentData(), L("Layer type")))
        column.addWidget(self.channel)
        self.heads = _Heads()
        column.addWidget(self.heads)
        self.list = _List(self)
        self.list.setItemDelegate(_Row(self))
        self.list.itemSelectionChanged.connect(self._chosen)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        column.addWidget(self.list, 1)
        self.foot = QHBoxLayout()
        self.foot.setSpacing(2)
        column.addLayout(self.foot)
        self._thumbs = QTimer(self)
        self._thumbs.setSingleShot(True)
        self._thumbs.setInterval(350)
        self._thumbs.timeout.connect(self.draw_pictures)
        self.set_look()
        session.document_changed.connect(self._take)
        self._take()

    def _make_head(self) -> None:
        look = look_of()
        if look == self._head_look:
            return
        self._head_look, outer = look, self.head.layout()
        while outer.count():
            old = outer.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        body = QWidget()
        body.setObjectName("bare")
        outer.addWidget(body)
        inner = QVBoxLayout(body)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(4 if look else 7)
        self.sieve = None
        if look == "photoshop":
            self.sieve = Sieve(self.session)
            self.sieve.changed.connect(self.fill)
            inner.addWidget(self.sieve)
        row = QHBoxLayout()
        self.mode = QComboBox()
        self.mode.setToolTip(L("How the layer is mixed with what is under it"))
        self.mode.setAccessibleName(L("Blend mode"))
        self.mode.setMaxVisibleItems(40)
        self.mode.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.mode.currentIndexChanged.connect(lambda _i: self._set("mode", self.mode.currentData(), L("Blend mode")))
        self.mode.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.mode.setMinimumContentsLength(8)
        self.opacity = NumberField(L("Opacity"), 100, 0, 100, "%", slider=False, upright=look == "gimp")
        self.opacity.changed.connect(lambda v: self._set("opacity", v / 100, L("Layer opacity")))
        if look == "gimp":
            row.addWidget(_named(L("Mode"), self.mode, True, 1), 1)
            inner.addLayout(row)
            inner.addWidget(self.opacity)
        else:
            row.addWidget(self.mode, 1)
            row.addWidget(self.opacity)
            inner.addLayout(row)
        row = QHBoxLayout()
        row.setSpacing(2)
        if look:
            row.addWidget(QLabel(L("Lock") + ":"))
            row.addSpacing(4)
        self.locks = {}
        for name, key, tip in (("lock_alpha", "lock_alpha", L("Lock transparent areas")), ("move", "lock_position", L("Lock its position")),
                               ("lock", "lock_pixels", L("Lock the layer"))):
            button = tool_button(name, tip, checkable=True, size=16)
            button.toggled.connect(lambda on, k=key, t=tip: self._set(k, on, t))
            self.locks[key] = button
            row.addWidget(button)
        row.addStretch(1)
        self.inside = NumberField(L("Fill"), 100, 0, 100, "%", slider=False)
        self.inside.setToolTip(L("Opacity of the layer without its styles"))
        self.inside.changed.connect(lambda v: self._set("fill", v / 100, L("Fill opacity")))
        row.addWidget(self.inside)
        inner.addLayout(row)
        self.inside.setVisible(look != "gimp")

    def set_look(self) -> None:
        profile, look = self.session.profile, look_of()
        self._make_head()
        self.heads.setVisible(look == "gimp")
        self.layout().setSpacing({"photoshop": 5, "gimp": 0}.get(look, 7))
        self.windows = profile.windows
        self.thumb = QSize(52, 52) if self.windows else QSize(36, 24) if look else QSize(44, 30)
        self.pictures.clear()
        self._shape = []
        self.layout().setContentsMargins(*((0, 0, 0, 4) if self.windows else (4, 4, 4, 2) if look == "gimp" else (6, 6, 6, 3) if look else (8, 8, 8, 6)))
        self.foot.setContentsMargins(*((4, 0, 4, 0) if self.windows else (0, 0, 0, 0)))
        self.foot.setSpacing(1 if self.windows else 2)
        self.head.setVisible(profile.layer_head)
        while self.foot.count():
            item = self.foot.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()
                item.widget().deleteLater()
        if look == "photoshop":
            self.foot.addStretch(1)
        for name in profile.layer_buttons:
            if look == "gimp" and self.foot.count():
                self.foot.addStretch(1)
            button = QToolButton()
            if name == "*adjustment_layers":
                button = tool_button("adjust", L("New adjustment layer"), size=17)
                menu = QMenu(button)
                menu.addActions([self.actions[ADJUST + f.id] for f in FILTERS.values() if ADJUST + f.id in self.actions])
                button.setMenu(menu)
                button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            else:
                button.setDefaultAction(self.actions[name])
            button.setIconSize(QSize(17, 17))
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            if self.windows:
                button.setObjectName("step")
                button.setFixedSize(23, 22)
            self.foot.addWidget(button)
        if look != "gimp":
            self.foot.addStretch(1)
        if self._document is not None:
            self.fill()

    def shape_of(self, room) -> tuple:
        document = self._document
        scale = min(room.width() / document.width, room.height() / document.height)
        return document.width * scale, document.height * scale

    def _take(self) -> None:
        old = self._document
        if old is not None:
            old.layers_changed.disconnect(self.fill)
            old.changed.disconnect(self._soon)
            old.resized.disconnect(self.fill)
            old.target_changed.disconnect(self._target)
        self._document, self._solo = self.session.document, None
        self.pictures.clear()
        if self._document is not None:
            self._document.layers_changed.connect(self.fill)
            self._document.changed.connect(self._soon)
            self._document.resized.connect(self.fill)
            self._document.target_changed.connect(self._target)
        self.fill()

    def _soon(self, _area=None) -> None:
        if not self._thumbs.isActive():
            self._thumbs.start()

    def _target(self) -> None:
        self.list.viewport().update()

    def fill(self) -> None:
        document = self._document
        self.setEnabled(document is not None)
        self._filling = True
        try:
            shown = rows(document.root) if document is not None else []
            if document is not None and self.sieve is not None and self.sieve.is_on():
                shown = [layer for layer in every(document.root) if self.sieve.lets(layer)]
            if shown != self._shape:
                self._shape = list(shown)
                place = self.list.verticalScrollBar().value()
                self.list.clear()
                for layer in shown:
                    item = QListWidgetItem()
                    item.setData(_LAYER, layer)
                    item.setData(Qt.ItemDataRole.AccessibleTextRole, layer.name)
                    flags = (Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsDragEnabled | Qt.ItemFlag.ItemIsEditable)
                    item.setFlags(flags | Qt.ItemFlag.ItemIsDropEnabled if isinstance(layer, GroupLayer) else flags)
                    self.list.addItem(item)
                self.list.verticalScrollBar().setValue(place)
                self._soon()
            if document is None:
                return
            wanted = {document.active, *document.more}
            for i, layer in enumerate(shown):
                item = self.list.item(i)
                if item.isSelected() != (layer in wanted):
                    item.setSelected(layer in wanted)
                if layer is document.active and self.list.currentRow() != i:
                    self.list.setCurrentRow(i, self.list.selectionModel().SelectionFlag.NoUpdate)
                if (layer.id, "mask") not in self.pictures and layer.mask is not None:
                    self._soon()
            self._show_settings(document.active)
            self.list.viewport().update()
        finally:
            self._filling = False

    def _show_settings(self, layer) -> None:
        for widget in (self.mode, self.opacity, self.inside, self.channel, *self.locks.values()):
            widget.setEnabled(layer is not None)
        self.channel.setVisible(bool(self._document.colorable))
        if layer is None:
            return
        group = isinstance(layer, GroupLayer)
        if self.mode.count() == 0 or (self.mode.findData("pass") >= 0) != group:
            fill_modes(self.mode, group)
        self.mode.setCurrentIndex(max(0, self.mode.findData(layer.mode)))
        self.opacity.set(round(layer.opacity * 100))
        self.inside.set(round(layer.fill * 100))
        self.inside.setEnabled(not isinstance(layer, AdjustLayer))
        self.channel.setEnabled(not group)
        self.channel.setCurrentIndex(self.channel.findData(layer.channel))
        for key, button in self.locks.items():
            button.setChecked(getattr(layer, key))

    def told(self, layer) -> str:
        out = [layer.name]
        if layer.mode not in ("normal", "pass"):
            out.append(L(MODES[layer.mode][0]) if layer.mode in MODES else layer.mode)
        if layer.opacity < 1:
            out.append(f"{layer.opacity:.0%}")
        if layer.lock_pixels:
            out.append(L("locked"))
        out += [L(styles.STYLES[name].label) for name in styles.active(layer)]
        return ", ".join(out)

    def draw_pictures(self) -> None:
        from gui.skin_maker.panels import thumbnail
        document = self._document
        if document is None or not self.isVisible():
            return
        level = document.levels
        w, h = max(1, document.width >> level), max(1, document.height >> level)
        there = {}
        for layer in self._shape:
            if not isinstance(layer, (GroupLayer, AdjustLayer)):
                made = thumbnail(layer.tile((0, 0), level), w, h, self.thumb, self.windows)
                if isinstance(layer, VectorLayer):
                    with QPainter(made) as p:
                        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                        p.fillRect(QRectF(made.width() - 26, made.height() - 26, 26, 26), QColor(0, 0, 0, 170))
                        name = "pen" if layer.settings.get("shape") == "path" else {"smart": "new"}.get(layer.content, layer.content)
                        p.drawPixmap(QRectF(made.width() - 25, made.height() - 25, 24, 24), pixmap(
                            name if name in ("text", "shape", "pen", "new") else "vector", "#ffffff", 20), QRectF(0, 0, 40, 40))
                made.setDevicePixelRatio(2)
                there[(layer.id, "thumb")] = made
            if layer.mask is not None:
                value = layer.mask.value((0, 0), level)
                texels = np.full((TILE, TILE, 4), 255, np.uint8)
                texels[..., :3] = depth.as_bytes(value)[..., None] if np.ndim(value) else round(value)
                made = thumbnail(texels, w, h, self.thumb, self.windows)
                made.setDevicePixelRatio(2)
                there[(layer.id, "mask")] = made
        self.pictures = there
        self.list.viewport().update()

    def _set(self, key: str, value, label: str) -> None:
        document = self._document
        if self._filling or document is None or document.active is None or value is None or getattr(document.active, key) == value:
            return
        self.session.settle()
        self.session.guarded(lambda: self.session.command("set_props", label, **{key: value}))

    def show_layer(self, layer, on: bool) -> None:
        self._document.set_props(layer, L("Show or hide"), visible=on)

    def _alone(self, layer) -> None:
        document = self._document
        keep = {layer}
        above = layer.parent
        while above is not None:
            keep.add(above)
            above = above.parent
        inside = set(layer.walk()) if isinstance(layer, GroupLayer) else set()
        others = [one for one in document.layers() if one not in keep and one not in inside]
        if self._solo is not None and self._solo[0] is layer:
            before = self._solo[1]
            self._solo = None
        else:
            before = {}
            self._solo = (layer, {one: one.visible for one in others})
        with document.one_step(L("Show or hide")):
            for one in others:
                document.set_props(one, L("Show or hide"), visible=before.get(one, False))
            document.set_props(layer, L("Show or hide"), visible=True)

    def _chosen(self) -> None:
        if self._filling:
            return
        items = self.list.selectedItems()
        if not items:
            self.fill()
            return
        self.session.settle()
        document, layers = self._document, [item.data(_LAYER) for item in items]
        current = self.list.currentItem()
        active = current.data(_LAYER) if current is not None and current.isSelected() else layers[0]
        document.active = active
        document.more = [layer for layer in layers if layer is not active]
        document.layers_changed.emit()
        self.session.canvas.update()

    def clicked(self, layer, part: str, keys: str, row: QRect, spot) -> bool:
        document, window = self._document, self.session.command
        modes = {"ctrl": sel.REPLACE, "ctrl+shift": sel.ADD, "ctrl+alt": sel.SUBTRACT, "ctrl+alt+shift": sel.INTERSECT}
        if part == "eye":
            self._alone(layer) if keys == "alt" else self.show_layer(layer, not layer.visible)
        elif part == "arrow":
            layer.open = not layer.open
            if not layer.open and document.active in layer.walk():
                document.active = layer
            document.layers_changed.emit()
        elif part == "thumb" and keys in modes and not isinstance(layer, AdjustLayer):
            self.session.guarded(window, "select_layer", layer, modes[keys])
        elif part == "mask" and keys in modes:
            self.session.guarded(window, "select_mask", layer, modes[keys])
        elif part == "mask" and keys == "shift":
            document.set_props(layer, L("Switch the mask off") if layer.mask_on else L("Switch the mask on"), mask_on=not layer.mask_on)
        elif part == "mask" and keys == "alt":
            on = not (document.show_mask and document.active is layer)
            document.active = layer
            document.on_mask = True
            document.view_mask(on)
            document.layers_changed.emit()
        elif keys == "alt" and min(spot.y() - row.top(), row.bottom() - spot.y()) < 9:
            other = layer
            if spot.y() - row.top() < 9:
                siblings = layer.parent.children
                i = siblings.index(layer) + 1
                if i >= len(siblings):
                    return True
                other = siblings[i]
            self.session.guarded(window, "clip", other)
        elif part == "paint":
            return False
        else:
            return False
        return True

    def aim(self, layer, part: str) -> None:
        document = self._document
        if layer is document.active and layer.mask is not None and part in ("thumb", "mask"):
            document.on_mask = part == "mask" or isinstance(layer, AdjustLayer)

    def double_clicked(self, layer, part: str) -> None:
        window = main_window(self)
        if part in ("eye", "arrow"):
            return
        if self.session.profile.layer_head is False:
            self.session.guarded(window.layer_properties)
        elif part == "name":
            self.rename_active()
        elif isinstance(layer, VectorLayer) and layer.content == "text" and part == "thumb":
            window.edit_text(layer)
        elif isinstance(layer, VectorLayer) and layer.content == "smart" and part == "thumb":
            self.session.guarded(window.smart_edit)
        elif isinstance(layer, AdjustLayer) and part == "thumb":
            self.session.guarded(window.edit_adjustment, layer)
        elif part in ("thumb", "fx") and not isinstance(layer, AdjustLayer):
            self.session.guarded(window.layer_style)

    def rename_active(self) -> None:
        for i, layer in enumerate(self._shape):
            if layer is self._document.active:
                self.list.scrollToItem(self.list.item(i))
                self.list.editItem(self.list.item(i))

    def rename(self, layer, name: str) -> None:
        if name and name != layer.name:
            self._document.set_props(layer, L("Rename layer"), name=name)

    def dropped(self, other, place: str) -> None:
        self.session.settle()
        document, layers = self._document, self._document.chosen()
        if other in layers:
            return
        if other is None:
            group, over = document.root, None
            index = 0
        elif isinstance(other, GroupLayer) and (place == "on" or place == "below" and other.open):
            group, index, over = other, None, None
        else:
            group, over = other.parent, other
            index = None

        def move():
            with document.one_step(L("Move layer")):
                after = None
                for layer in layers:
                    siblings = [c for c in group.children if c is not layer]
                    if after is not None:
                        at = siblings.index(after) + 1
                    elif over is not None:
                        at = siblings.index(over) + (place == "above")
                    else:
                        at = len(siblings) if index is None else index
                    if document.move(layer, group, at, L("Move layer")) or layer.parent is group:
                        after = layer
            document.layers_changed.emit()
        QTimer.singleShot(0, self, move)

    def _menu(self, spot) -> None:
        if self.list.itemAt(spot) is None:
            return
        menu, layer = QMenu(self), self._document.active
        names: list = ["layer_properties", "layer_rename", "layer_style", None, "layer_duplicate", "layer_merge", "layer_clip", None]
        if isinstance(layer, VectorLayer) or layer.styles:
            names.append("layer_rasterize")
        names += ["smart_edit", "smart_replace", "smart_export", "smart_layers"] if getattr(layer, "content", "") == "smart" else ["smart_new"]
        if isinstance(layer, GroupLayer):
            names.append("layer_ungroup")
        else:
            names.append("layer_group")
        names += [None, *(("mask_off", "mask_apply", "mask_delete", "mask_to_selection") if layer.mask is not None else (
            "mask_show", "mask_hide", "mask_selection")), None, "select_layer", "flip_h", "flip_v", None, "layer_delete"]
        if isinstance(layer, AdjustLayer):
            menu.addAction(L("Change the adjustment..."), lambda: self.session.guarded(main_window(self).edit_adjustment, layer))
        for name in names:
            menu.addAction(self.actions[name]) if name else menu.addSeparator()
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(self.list.viewport().mapToGlobal(spot))


