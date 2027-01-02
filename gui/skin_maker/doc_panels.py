from __future__ import annotations

from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QColorDialog, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu, QPushButton,
                               QScrollArea, QSizePolicy, QStyle, QStyledItemDelegate, QToolButton, QVBoxLayout, QWidget)

from core.skin_maker import depth
from core.skin_maker import selection as sel
from core.skin_maker.document import Locked
from core.skin_maker.filters import FILTERS
from core.skin_maker.layers import AdjustLayer, GroupLayer, VectorLayer
from core.skin_maker.tiles import TILE
from gui.skin_maker.fields import NumberField, dim_label, tool_button
from gui.skin_maker.filter_dialog import SettingsDialog
from gui.skin_maker.kit import COLORS, L, look_of, pixmap, sound

_ROW = Qt.ItemDataRole.UserRole
_EYE = 26
_PARTS = (("rgb", "RGB"), ("r", "Red"), ("g", "Green"), ("b", "Blue"))
_KEYS = {"ctrl": sel.REPLACE, "ctrl+shift": sel.ADD, "ctrl+alt": sel.SUBTRACT, "ctrl+alt+shift": sel.INTERSECT}


def _keys(event) -> str:
    held = event.modifiers()
    return "+".join(name for name, key in (("ctrl", Qt.KeyboardModifier.ControlModifier), ("alt", Qt.KeyboardModifier.AltModifier),
                                           ("shift", Qt.KeyboardModifier.ShiftModifier)) if held & key)


class _Rows(QStyledItemDelegate):

    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel

    def sizeHint(self, _option, _index):
        return QSize(80, 34)

    def paint(self, p, option, index):
        row = index.data(_ROW)
        if row is None:
            return
        area, look = option.rect, look_of()
        if row["key"] in self.panel.marked():
            p.fillRect(area if look != "photoshop" else area.adjusted(_EYE, 0, 0, 0), QColor(COLORS["chosen"]))
        elif option.state & QStyle.StateFlag.State_MouseOver:
            p.fillRect(area.adjusted(_EYE, 0, 0, 0), QColor(COLORS["card_hover"]))
        left = area.left() + 4
        if self.panel.eyes:
            if row.get("seen"):
                p.drawPixmap(QRect(area.left() + 5, area.center().y() - 7, 15, 15), pixmap("eye", COLORS["text"], 20))
            left = area.left() + _EYE + 4
            p.setPen(QColor(COLORS["border"]))
            p.drawLine(area.left() + _EYE, area.top(), area.left() + _EYE, area.bottom())
        picture = self.panel.pictures.get(row["key"])
        place = QRect(left, area.top() + 4, 38, 26)
        p.fillRect(place, QColor("#3a3a3a"))
        if picture is not None:
            p.drawPixmap(place, picture)
        p.setPen(QColor(COLORS["border"]))
        p.drawLine(area.bottomLeft(), area.bottomRight())
        p.setPen(QColor(COLORS["text"]))
        font = p.font()
        font.setItalic(bool(row.get("open")))
        p.setFont(font)
        room = area.adjusted(left - area.left() + 46, 0, -8, 0)
        if row.get("shortcut"):
            p.setPen(QColor(COLORS["text_muted"]))
            p.drawText(room, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, row["shortcut"])
            p.setPen(QColor(COLORS["text"]))
            room.adjust(0, 0, -50, 0)
        p.drawText(room, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   p.fontMetrics().elidedText(row["name"], Qt.TextElideMode.ElideRight, room.width()))

    def setModelData(self, editor, _model, index):
        self.panel.rename(index.data(_ROW)["key"], editor.text().strip())

    def setEditorData(self, editor, index):
        editor.setText(index.data(_ROW)["name"])

    def updateEditorGeometry(self, editor, option, _index):
        editor.setGeometry(option.rect.adjusted((_EYE if self.panel.eyes else 0) + 48, 5, -6, -5))


@sound
class _List(QListWidget):
    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setMouseTracking(True)
        self.setItemDelegate(_Rows(panel))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)

    def _menu(self, at):
        item = self.itemAt(at)
        self.panel.menu(item.data(_ROW)["key"] if item is not None else None, self.viewport().mapToGlobal(at))

    def mousePressEvent(self, event):
        item = self.itemAt(event.position().toPoint())
        if item is None:
            if event.button() == Qt.MouseButton.LeftButton:
                self.panel.beside()
        elif event.button() == Qt.MouseButton.LeftButton:
            key = item.data(_ROW)["key"]
            self.panel.pressed(key, "eye" if self.panel.eyes and event.position().x() < _EYE else "", _keys(event))

    def mouseMoveEvent(self, event):
        QAbstractItemView.mouseMoveEvent(self, event)

    def mouseReleaseEvent(self, _event):
        pass

    def mouseDoubleClickEvent(self, event):
        item = self.itemAt(event.position().toPoint())
        if item is not None and event.button() == Qt.MouseButton.LeftButton and event.position().x() > _EYE and self.panel.can_rename(item.data(_ROW)["key"]):
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
            self.editItem(item)

    def show_rows(self, found: list) -> None:
        there = [self.item(i).data(_ROW) for i in range(self.count())]
        if [r["key"] for r in there] != [r["key"] for r in found]:
            self.clear()
            for _row in found:
                self.addItem(QListWidgetItem())
        for i, row in enumerate(found):
            self.item(i).setData(_ROW, row)
            self.item(i).setData(Qt.ItemDataRole.AccessibleTextRole, row["name"])
        self.viewport().update()


class _KeptPanel(QWidget):
    eyes = False

    def __init__(self, session):
        super().__init__()
        self.session, self._document, self.pictures = session, None, {}
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 3)
        column.setSpacing(3)
        self.list = _List(self)
        column.addWidget(self.list, 1)
        self.foot = QHBoxLayout()
        self.foot.setContentsMargins(6, 0, 6, 0)
        self.foot.setSpacing(2)
        column.addLayout(self.foot)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(300)
        self._timer.timeout.connect(self._draw)
        self.buttons()
        session.document_changed.connect(self._take)
        self._take()

    def buttons(self) -> None: pass
    def rows(self) -> list: return []
    def marked(self) -> tuple: return ()
    def pressed(self, key, part: str, keys: str) -> None: pass
    def beside(self) -> None: pass
    def can_rename(self, key) -> bool: return False
    def rename(self, key, name: str) -> None: pass
    def menu(self, key, at) -> None: pass
    def small(self, key, size: QSize) -> Optional[QPixmap]: return None

    def _button(self, icon: str, tip: str, run: Callable) -> QToolButton:
        button = tool_button(icon, tip, lambda _c=False: self.session.guarded(run), size=17)
        self.foot.addWidget(button)
        return button

    def set_look(self) -> None:
        self.fill()

    def _signals(self, document) -> tuple:
        return ((document.kept_changed, self.fill), (document.target_changed, self.fill), (document.layers_changed, self.fill),
                (document.changed, self._soon), (document.resized, self.fill))

    def _take(self) -> None:
        if self._document is not None:
            for signal, slot in self._signals(self._document):
                signal.disconnect(slot)
        self._document = self.session.document
        if self._document is not None:
            for signal, slot in self._signals(self._document):
                signal.connect(slot)
        self.fill()

    def _soon(self, _area=None) -> None:
        if self.isVisible() and not self._timer.isActive():
            self._timer.start()

    def showEvent(self, event):
        super().showEvent(event)
        self.fill()

    def fill(self) -> None:
        self.setEnabled(self._document is not None)
        if self.isVisible():
            self.list.show_rows(self.rows() if self._document is not None else [])
            self._soon()

    def _draw(self) -> None:
        if self._document is None or not self.isVisible():
            return
        self.pictures = {}
        for i in range(self.list.count()):
            key = self.list.item(i).data(_ROW)["key"]
            made = self.small(key, QSize(38, 26))
            if made is not None:
                made.setDevicePixelRatio(2)
                self.pictures[key] = made
        self.list.viewport().update()

    def _size(self) -> tuple:
        document = self._document
        level = document.levels
        return level, max(1, document.width >> level), max(1, document.height >> level)


class ChannelsPanel(_KeptPanel):
    eyes = True

    def buttons(self):
        self.foot.addStretch(1)
        self._button("select_rect", L("Load the channel as a selection"), self._load)
        self._button("mask", L("Save the selection as a channel"), lambda: self._new(True))
        self._button("add", L("New channel"), lambda: self._new(False))
        self._button("delete", L("Delete the channel"), self._delete)
        self.foot.addStretch(1)
        self.chosen: Optional[int] = None

    def rows(self):
        document, canvas = self._document, self.session.canvas
        seen = canvas.parts if canvas is not None else "rgb"
        keys = {"rgb": "Ctrl+2", "r": "Ctrl+3", "g": "Ctrl+4", "b": "Ctrl+5"} if look_of() == "photoshop" else {}
        out = [{"key": key, "name": L(name), "seen": set(key) <= set(seen), "shortcut": keys.get(key, "")} for key, name in _PARTS
               if key != "rgb" or look_of() == "photoshop"]
        if document.active is not None and document.active.mask is not None:
            out.append({"key": "mask", "name": L("{name} mask", name=document.active.name), "seen": document.mask_over or document.show_mask, "open": True})
        out += [{"key": i, "name": channel.name, "seen": channel.visible} for i, channel in enumerate(document.channels)]
        if self.chosen is not None and self.chosen >= len(document.channels):
            self.chosen = None
        return out

    def marked(self):
        if self._document is None:
            return ()
        if self.chosen is not None:
            return (self.chosen,)
        if self._document.on_mask:
            return ("mask",)
        parts = self._document.parts
        return ("rgb", "r", "g", "b") if parts == "rgb" else tuple(parts)

    def choose_parts(self, parts: str, seen: Optional[str] = None) -> None:
        self.chosen = None
        self._document.parts = parts
        self.session.canvas.show_parts(parts if seen is None else seen)
        if self._document.on_mask:
            self._document.on_mask = False
        self.fill()

    def pressed(self, key, part, keys):
        document, canvas = self._document, self.session.canvas
        if part == "eye":
            if key == "mask":
                self.session.command("_mask_over", not document.mask_over)
            elif isinstance(key, int):
                self.session.command("channel_see", key, not document.channels[key].visible)
            else:
                now = set(canvas.parts) ^ set(key) if len(key) == 1 else set("rgb")
                canvas.show_parts("".join(c for c in "rgb" if c in now) or "rgb")
            self.fill()
        elif keys in _KEYS:
            if isinstance(key, int):
                self.session.guarded(self.session.command, "channel_load", key, _KEYS[keys])
            elif key == "mask":
                self.session.guarded(self.session.command, "select_mask", None, _KEYS[keys])
            else:
                self.session.guarded(self.session.command, "select_light", key, _KEYS[keys])
        elif isinstance(key, int):
            self.chosen = key
            self.fill()
        elif key == "mask":
            self.chosen, document.on_mask = None, True
            self.fill()
        elif look_of() == "gimp":
            now = set(document.parts) ^ {key}
            self.choose_parts("".join(c for c in "rgb" if c in now) or key, canvas.parts)
        elif keys == "shift" and key != "rgb":
            now = (set(document.parts) if document.parts != "rgb" else set()) ^ {key}
            self.choose_parts("".join(c for c in "rgb" if c in now) or key)
        else:
            self.choose_parts(key)

    def can_rename(self, key):
        return isinstance(key, int)

    def rename(self, key, name):
        if name and name != self._document.channels[key].name:
            self.session.command("channel_change", key, L("Rename channel"), name=name)

    def _need(self) -> int:
        if self.chosen is None:
            raise Locked("Choose a saved channel first.")
        return self.chosen

    def _load(self):
        if self.chosen is None and self._document.on_mask:
            self.session.command("select_mask")
        elif self.chosen is None:
            self.session.command("select_light", self._document.parts, sel.REPLACE)
        else:
            self.session.command("channel_load", self.chosen)

    def _new(self, selection: bool):
        if selection and self._document.selection is None:
            raise Locked("Select something first.")
        self.chosen = self.session.command("channel_new", selection)
        self.fill()

    def _delete(self):
        i, self.chosen = self._need(), None
        self.session.command("channel_delete", i)

    def menu(self, key, at):
        menu, window = QMenu(self), self.session.command
        if isinstance(key, int):
            self.chosen = key
            self.fill()
            menu.addAction(L("Load the channel as a selection"), lambda: self.session.guarded(window, "channel_load", key))
            menu.addAction(L("Color of the overlay..."), lambda: self._color(key))
            menu.addAction(L("Delete the channel"), lambda: self.session.guarded(self._delete))
            menu.addSeparator()
        menu.addAction(L("Save the selection as a channel"), lambda: self.session.guarded(self._new, True))
        menu.addAction(L("New channel"), lambda: self.session.guarded(self._new, False))
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(at)

    def _color(self, key: int):
        channel = self._document.channels[key]
        color = QColorDialog.getColor(QColor(*channel.color[:3]), self, L("Color of the overlay"))
        if color.isValid():
            self.session.command("channel_change", key, L("Color of the overlay"), color=color.getRgb()[:3])

    def small(self, key, size):
        from gui.skin_maker.panels import thumbnail
        document = self._document
        level, width, height = self._size()
        if isinstance(key, int) or key == "mask":
            if key == "mask":
                value = document.active.mask.value((0, 0), level) if document.active is not None and document.active.mask is not None else 0
            else:
                value = document.channels[key].surface.tile((0, 0), level)
            texels = np.full((TILE, TILE, 4), 255, np.uint8)
            texels[..., :3] = 0 if value is None else round(value) if not np.ndim(value) else depth.as_bytes(value).reshape(TILE, TILE, 1)
            return thumbnail(texels, width, height, size)
        texels = document.tile((0, 0), level, self.session.channel)
        if texels is not None and key != "rgb":
            texels = texels.copy()
            texels[..., :3] = texels[..., {"b": 0, "g": 1, "r": 2}[key], None]
        return thumbnail(texels, width, height, size)


class PathsPanel(_KeptPanel):
    def buttons(self):
        run = self.session.command
        self.foot.addStretch(1)
        self._button("bucket", L("Fill the path"), lambda: run("path_fill"))
        self._button("brush", L("Stroke the path with the brush"), lambda: run("path_stroke"))
        self._button("select_ellipse", L("Selection from the path"), lambda: run("path_to_selection"))
        self._button("lasso", L("Path from the selection"), lambda: run("path_from_selection"))
        self._button("shape", L("Shape layer from the path"), lambda: run("path_shape"))
        self._button("add", L("New path"), self._new)
        self._button("delete", L("Delete the path"), self._delete)
        self.foot.addStretch(1)

    def rows(self):
        out = [{"key": i, "name": L("Work path") if p.working and p.name in ("", "Work path") else p.name, "open": p.working}
               for i, p in enumerate(self._document.paths)]
        layer = self._document.active
        if isinstance(layer, VectorLayer) and layer.content == "shape":
            out.append({"key": "layer", "name": L("{name} shape path", name=layer.name), "open": True})
        return out

    def marked(self):
        return (self._document.path_at,) if self._document is not None else ()

    def _choose(self, i: int) -> None:
        self._document.path_at = i
        self._document.kept_changed.emit()
        self.session.canvas.update()

    def pressed(self, key, _part, keys):
        if key == "layer":
            return
        self._choose(key)
        if keys in _KEYS:
            self.session.guarded(self.session.command, "path_to_selection", _KEYS[keys])

    def beside(self):
        if self._document is not None and self._document.path_at >= 0:
            self._choose(-1)

    def can_rename(self, key):
        return key != "layer"

    def rename(self, key, name):
        path = self._document.paths[key]
        if name and (name != path.name or path.working):
            self.session.command("path_change", key, L("Rename path"), name=name, working=False)

    def _new(self):
        from PySide6.QtGui import QPainterPath
        self.session.command("path_keep", QPainterPath(), L("New path"),
                             L("Path {number}", number=sum(1 for p in self._document.paths if not p.working) + 1))

    def _delete(self):
        if self._document.path_at < 0:
            raise Locked("Choose a path first.")
        self.session.command("path_delete", self._document.path_at)

    def menu(self, key, at):
        menu, run = QMenu(self), self.session.command
        if isinstance(key, int):
            self._choose(key)
            for text, name in ((L("Fill the path"), "path_fill"), (L("Stroke the path with the brush"), "path_stroke"),
                               (L("Selection from the path"), "path_to_selection"), (L("Shape layer from the path"), "path_shape")):
                menu.addAction(text, lambda n=name: self.session.guarded(run, n))
            menu.addAction(L("New custom shape..."), lambda: self.session.guarded(run, "new_shape"))
            menu.addSeparator()
            menu.addAction(L("Delete the path"), lambda: self.session.guarded(self._delete))
        menu.addAction(L("Path from the selection"), lambda: self.session.guarded(run, "path_from_selection"))
        menu.addAction(L("New path"), lambda: self.session.guarded(self._new))
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(at)

    def small(self, key, size):
        document = self._document
        path = document.active.shown_matrix().map(document.active.path()) if key == "layer" else document.paths[key].path
        made = QPixmap(size * 2)
        made.fill(QColor("#9a9a9a"))
        scale = min(made.width() / document.width, made.height() / document.height)
        with QPainter(made) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.translate((made.width() - document.width * scale) / 2, (made.height() - document.height * scale) / 2)
            p.scale(scale, scale)
            p.fillRect(QRectF(document.rect), QColor("#c8c8c8"))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#ffffff"))
            p.drawPath(path)
        return made


class _AdjustPanel(SettingsDialog):

    def __init__(self, window, layer):
        self._step = QTimer()
        self._step.setSingleShot(True)
        self._step.setInterval(450)
        super().__init__(window, layer.filter_id, layer, {**FILTERS[layer.filter_id].defaults(), **layer.values})
        self._step.setParent(self)
        self._step.timeout.connect(self.keep)
        self._before = dict(layer.values)
        self.setWindowFlags(Qt.WindowType.Widget)
        self.setObjectName("bare")
        self.setMinimumWidth(0)
        self.setStyleSheet("")
        self.layout().setContentsMargins(4, 4, 4, 4)
        self.layout().setSpacing(8)

    def buttons(self, *more, ok: str = ""):
        row = super().buttons(*more, ok=ok)
        for i in range(row.count()):
            widget = row.itemAt(i).widget()
            if widget is not None and widget not in more:
                widget.hide()
        return row

    def _texels(self, area, level):
        document, layer = self.session.document, self.layer
        seen, layer.visible = layer.visible, False
        kept, document._composed = document._composed, type(document._composed)()
        try:
            return document.read(area, level, layer.channel)
        finally:
            layer.visible, document._composed = seen, kept

    def _own(self, value):
        return self.window_._own_color(value)

    def _show(self) -> None:
        self.layer.change(self.layer.filter_id, {key: self._own(value) for key, value in self.values.items()})
        self.session.document.touch(None, self.layer.channel, self.layer)
        self._step.start()

    def keep(self) -> None:
        self._step.stop()
        if self._timer.isActive():
            self._timer.stop()
            self._show()
            self._step.stop()
        before, self._before = self._before, dict(self.layer.values)
        if before != self._before:
            self.session.document.change_adjustment(self.layer, dict(self._before), L(self.filter.label), before)

    def is_same(self) -> bool:
        return self._step.isActive() or self._timer.isActive() or self._before == self.layer.values

    def keyPressEvent(self, event):
        event.ignore()

    def reject(self):
        pass


class PropertiesPanel(QWidget):

    def __init__(self, session, actions: dict):
        super().__init__()
        self.session, self.actions, self._document = session, actions, None
        self._shows, self._numbers, self._part = None, {}, None
        column = QVBoxLayout(self)
        column.setContentsMargins(6, 6, 4, 4)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        column.addWidget(self.scroll)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._fill)
        session.document_changed.connect(self._take)
        session.settlers.append(self.keep)
        self._take()

    def set_look(self) -> None:
        self._shows = None
        self._soon()

    def keep(self) -> None:
        if isinstance(self._part, _AdjustPanel) and self._part._step.isActive():
            self._part.keep()

    def _take(self) -> None:
        old = self._document
        if old is not None:
            for signal in (old.layers_changed, old.target_changed, old.history_changed, old.resized):
                signal.disconnect(self._soon)
        self._document = document = self.session.document
        if document is not None:
            for signal in (document.layers_changed, document.target_changed, document.history_changed, document.resized):
                signal.connect(self._soon)
        self._soon()

    def _soon(self) -> None:
        self._timer.start()

    def showEvent(self, event):
        super().showEvent(event)
        self._soon()

    def _fill(self) -> None:
        document = self._document
        if not self.isVisible():
            return
        layer = document.active if document is not None else None
        on_mask = document is not None and layer is not None and layer.mask is not None and document.on_mask and not isinstance(layer, AdjustLayer)
        shows = (document, layer, layer.filter_id if isinstance(layer, AdjustLayer) else "", on_mask, len(document.chosen()) > 1 if document else False,
                 layer is not None and layer.mask is not None)
        if shows == self._shows and not (isinstance(self._part, _AdjustPanel) and not self._part.is_same()):
            self._measure()
            return
        if isinstance(self._part, _AdjustPanel):
            self._part._step.stop()
        self._shows, self._numbers, self._part = shows, {}, None
        inner = QWidget()
        column = QVBoxLayout(inner)
        column.setContentsMargins(2, 2, 6, 2)
        column.setSpacing(8)
        if document is None:
            column.addStretch(1)
        elif shows[4]:
            self._head(column, "layers", L("{number} layers", number=len(document.chosen())))
            self._align(column, True)
        elif layer is None:
            self._head(column, "new", L("Document"))
            self._picture(column)
        elif on_mask:
            self._head(column, "mask", L("Layer mask"))
            self._mask(column)
        elif isinstance(layer, AdjustLayer):
            filter_ = FILTERS.get(layer.filter_id)
            self._head(column, "adjust", L(filter_.label) if filter_ is not None else layer.name)
            if filter_ is None or not filter_.params:
                column.addWidget(dim_label(L("This adjustment has no settings.")))
            else:
                self._part = _AdjustPanel(self.session.command("_self"), layer)
                column.addWidget(self._part)
            row = QHBoxLayout()
            row.addStretch(1)
            for name in ("layer_clip", "layer_hide", "layer_delete"):
                row.addWidget(self._action(name, {"layer_clip": "clip", "layer_hide": "eye", "layer_delete": "delete"}[name]))
            row.addStretch(1)
            column.addLayout(row)
        else:
            kind = ("folder", L("Group")) if isinstance(layer, GroupLayer) else (
                {"text": ("text", L("Text layer")), "smart": ("vector", L("Smart object"))}.get(layer.content, ("shape", L("Shape layer")))) if isinstance(layer, VectorLayer) else (
                "layers", L("Pixel layer"))
            self._head(column, *kind)
            if getattr(layer, "content", "") == "smart":
                column.addWidget(dim_label(layer.settings["name"]))
            self._transform(column)
            self._align(column, False)
            self._quick(column, layer)
        column.addStretch(1)
        inner.setObjectName("bare")
        self.scroll.setWidget(inner)
        self._measure()

    def _head(self, column, sign: str, text: str) -> None:
        row = QHBoxLayout()
        picture, name = QLabel(), QLabel(text)
        picture.setPixmap(pixmap(sign, COLORS["text"], 18))
        name.setStyleSheet("font-weight:700;")
        row.addWidget(picture)
        row.addWidget(name, 1)
        column.addLayout(row)

    def _title(self, column, text: str) -> None:
        label = QLabel(text)
        label.setStyleSheet("font-weight:700; padding-top:4px;")
        column.addWidget(label)

    def _action(self, name: str, sign: str = "") -> QToolButton:
        action = self.actions[name]
        button = tool_button(sign or "more", action.text().rstrip("."), lambda _c=False: action.trigger(), size=17)
        return button

    def _push(self, name: str) -> QPushButton:
        action = self.actions[name]
        button = QPushButton(action.text())
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        button.setToolTip(action.text())
        button.setEnabled(action.isEnabled())
        button.clicked.connect(lambda _c=False: action.trigger())
        return button

    def _grid_of(self, column, names: tuple) -> None:
        grid = QGridLayout()
        grid.setSpacing(5)
        for i, name in enumerate(n for n in names if n in self.actions):
            grid.addWidget(self._push(name), i // 2, i % 2)
        column.addLayout(grid)

    def _transform(self, column) -> None:
        self._title(column, L("Transform"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        for i, (key, label) in enumerate((("w", L("W")), ("x", "X"), ("h", L("H")), ("y", "Y"))):
            field = NumberField(label, 0, 1 if key in "wh" else -40000, 40000, "px", False, False)
            field.box.setFixedWidth(96)
            field.changed.connect(lambda _v, k=key: self._placed(k))
            self._numbers[key] = field
            grid.addWidget(field, i // 2, i % 2)
        column.addLayout(grid)
        row = QHBoxLayout()
        row.addStretch(1)
        self.keeps = tool_button("clip", L("Keep the proportions"), checkable=True, size=16)
        self.keeps.setChecked(True)
        row.addWidget(self.keeps)
        for name, sign in (("turn_left", "undo"), ("turn_right", "redo"), ("flip_h", "flip_h"), ("flip_v", "flip_v")):
            row.addWidget(self._action(name, sign))
        row.addStretch(1)
        column.addLayout(row)

    def _align(self, column, several: bool) -> None:
        from gui.skin_maker.panel_commands import ALIGN
        self._title(column, L("Align and distribute"))
        row = QHBoxLayout()
        row.setSpacing(3)
        for key, _label, sign in ALIGN:
            row.addWidget(self._action(f"align_{key}", sign))
        if several:
            row.addSpacing(8)
            row.addWidget(self._action("spread_across", "spread_across"))
            row.addWidget(self._action("spread_down", "spread_down"))
        row.addStretch(1)
        column.addLayout(row)

    def _quick(self, column, layer) -> None:
        self._title(column, L("Quick actions"))
        names = ("layer_ungroup", "layer_merge") if isinstance(layer, GroupLayer) else (
            "smart_edit", "smart_replace", "smart_export", "layer_rasterize") if getattr(layer, "content", "") == "smart" else ("layer_style", "layer_rasterize") if isinstance(layer, VectorLayer) else (
            "layer_style", "select_layer", "path_from_selection", "layer_via_copy")
        self._grid_of(column, names)

    def _mask(self, column) -> None:
        self._grid_of(column, ("mask_to_selection", "mask_apply", "mask_off", "mask_delete", "mask_invert", "mask_feather", "mask_over"))

    def _picture(self, column) -> None:
        document = self._document
        column.addWidget(dim_label(f"{document.width} × {document.height} px"))
        self._title(column, L("Rulers and grids"))
        self._grid_of(column, ("rulers", "grid", "guides", "snap"))
        self._title(column, L("Quick actions"))
        self._grid_of(column, ("image_size", "canvas_size", "crop", "trim"))

    def _box(self) -> QRectF:
        document, layer = self._document, self._document.active
        box = QRectF()
        for one in [layer, *layer.walk()] if isinstance(layer, GroupLayer) else [layer]:
            if not isinstance(one, (GroupLayer, AdjustLayer)):
                box = box.united(QRectF(one.bounds()))
        if document.selection is not None and layer.kind == "pixels":
            box = box.intersected(QRectF(document.selection.bounds()))
        return box

    def _measure(self) -> None:
        if not self._numbers or self._document is None or self._document.active is None:
            return
        box = self._box()
        for key, value in (("x", box.x()), ("y", box.y()), ("w", box.width()), ("h", box.height())):
            self._numbers[key].set(value)
            self._numbers[key].setEnabled(not box.isEmpty())

    def _placed(self, key: str) -> None:
        box, values = self._box(), {k: f.value() for k, f in self._numbers.items()}
        if self.keeps.isChecked() and key in "wh" and box.width() and box.height():
            scale = values[key] / (box.width() if key == "w" else box.height())
            values["w"], values["h"] = box.width() * scale, box.height() * scale
        self.session.guarded(self.session.command, "place_layer", values["x"], values["y"], values["w"], values["h"])
        self._measure()


_SIGNS = ("brightness_contrast", "levels", "curves", "exposure", "vibrance", "hue_saturation", "color_balance", "black_white", "photo_filter",
          "channel_mixer", "color_lookup", "invert", "posterize", "threshold", "gradient_map", "selective_color")


class AdjustmentsPanel(QWidget):

    def __init__(self, session, actions: dict):
        super().__init__()
        self.session, self.actions = session, actions
        self.setLayout(QVBoxLayout())
        self.layout().setContentsMargins(6, 6, 4, 4)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.layout().addWidget(self.scroll)
        self.set_look()

    def set_look(self) -> None:
        inner = QWidget()
        grid = QGridLayout(inner)
        grid.setContentsMargins(0, 0, 4, 0)
        grid.setSpacing(4)
        names = [name for name in _SIGNS if f"adjust:{name}" in self.actions]
        names += [f.id for f in FILTERS.values() if f"adjust:{f.id}" in self.actions and f.id not in names]
        for i, name in enumerate(names):
            action = self.actions[f"adjust:{name}"]
            button = QToolButton()
            button.setIcon(pixmap(f"adj_{name}" if name in _SIGNS else "adjust", COLORS["text"], 20))
            button.setIconSize(QSize(20, 20))
            button.setText(L(FILTERS[name].label))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            button.setToolTip(L(FILTERS[name].label))
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda _c=False, a=action: a.trigger())
            grid.addWidget(button, i // 2, i % 2)
        grid.setRowStretch(len(names), 1)
        inner.setObjectName("bare")
        self.scroll.setWidget(inner)
