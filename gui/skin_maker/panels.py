from __future__ import annotations

import html

import numpy as np
from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QListWidget, QMenu, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy,
                               QToolButton, QVBoxLayout, QWidget, QWidgetAction)

from core.skin_maker import depth
from core.skin_maker.tiles import image_of
from gui.skin_maker.fields import FlatButton, NumberField, dim_label, field_for, main_window, tool_button
from gui.skin_maker.color_icons import look
from gui.skin_maker.kit import COLORS, L, icon, look_of, pixmap, sound
from gui.skin_maker.pickers import picker_for, tip_icon
from gui.skin_maker.session import Session
from gui.skin_maker.toolbox import tool_icon, tool_title


def thumbnail(texels, width: int, height: int, size: QSize, checks: bool = False) -> QPixmap:
    made = QPixmap(size * 2)
    made.fill(Qt.GlobalColor.transparent if checks else QColor("#3a3a3a"))
    fitted = QSize(width, height).scaled(size * 2, Qt.AspectRatioMode.KeepAspectRatio)
    area = QRectF((made.width() - fitted.width()) / 2, (made.height() - fitted.height()) / 2, fitted.width(), fitted.height())
    with QPainter(made) as p:
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(area, QColor("#ffffff" if checks else "#8a8a8a"))
        if checks:
            made_of = QPixmap(16, 16)
            made_of.fill(QColor("#ffffff"))
            with QPainter(made_of) as q:
                q.fillRect(0, 0, 8, 8, QColor("#bfbfbf"))
                q.fillRect(8, 8, 8, 8, QColor("#bfbfbf"))
            p.drawTiledPixmap(area, made_of)
        if texels is not None:
            p.drawImage(area, image_of(np.ascontiguousarray(depth.as_bytes(texels[:height, :width]))))
    return made


_IN_BRUSH = ("size", "hardness", "tip", "spacing", "roundness", "angle")
_IN_PANEL = ("scatter", "size_jitter", "angle_jitter", "follow", "fade", "fades", "second_jitter", "hue_jitter", "saturation_jitter", "light_jitter",
             "flow_jitter", "colors", "pressure_size")
_IN_BAR = ("smoothing", "aligned")
_ORDER = {"mode": 0, "opacity": 1, "flow": 2}
_AS_GIMP = ("mode", "opacity", "tip", "size", "roundness", "angle", "spacing", "hardness", "flow", "strength", "dynamics", "fade_length", "repeat",
            "colors", "scatter")
_BESIDE = {"photoshop": (("path_to_selection", "Selection"), ("path_shape", "Shape")),
           "gimp": (("path_to_selection", "Selection from path"), ("path_fill", "Fill path"), ("path_stroke", "Stroke path"))}


@sound
class BrushButton(QToolButton):

    def __init__(self, fields: list, more=None):
        super().__init__()
        self.tip, self.size_ = "", ""
        self.setFixedSize(46, 32)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.setToolTip(L("Brush"))
        self.setAccessibleName(L("Brush"))
        menu, inner = QMenu(self), QWidget()
        inner.setObjectName("bare")
        column = QVBoxLayout(inner)
        column.setContentsMargins(12, 8, 12, 10)
        column.setSpacing(8)
        for field in fields:
            column.addWidget(field)
        if more is not None:
            button = QPushButton(L("Brush settings..."))
            button.clicked.connect(lambda _c=False: (menu.close(), more()))
            column.addWidget(button)
        inner.setMinimumWidth(270)
        action = QWidgetAction(menu)
        action.setDefaultWidget(inner)
        menu.addAction(action)
        self.setMenu(menu)

    def take(self, options: dict) -> None:
        self.tip, self.size_ = options.get("tip", ""), str(options.get("size", ""))
        self.update()

    def paintEvent(self, _event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            if self.underMouse():
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(COLORS["card_hover"]))
                p.drawRoundedRect(self.rect(), 3, 3)
            tip_icon(self.tip or "round").paint(p, 6, 1, 18, 18)
            p.setPen(QColor(COLORS["text"]))
            font = p.font()
            font.setPixelSize(10)
            p.setFont(font)
            p.drawText(0, 18, 30, 13, Qt.AlignmentFlag.AlignCenter, self.size_)
            p.drawPixmap(33, 11, 10, 10, pixmap("arrow_down", COLORS["text_secondary"], 10))


@sound
class OptionsBar(QWidget):

    def __init__(self, session: Session, upright: bool, parent=None):
        super().__init__(parent)
        self.session, self.upright = session, upright
        self._fields: dict = {}
        self._moving: dict = {}
        self._more = self._menu_column = self._title = self._finish = self._brush = None
        self._lying: list = []
        self._always = False
        self._shown = ""
        self._layout = QVBoxLayout(self) if upright else QHBoxLayout(self)
        self._layout.setContentsMargins(10, 8, 10, 8) if upright else self._layout.setContentsMargins(4, 0, 4, 0)
        self._layout.setSpacing(9 if upright else 14)
        session.tool_changed.connect(self.rebuild)
        session.options_changed.connect(self._renew)
        session.open_changed.connect(self._opened)
        self.rebuild()

    def rebuild(self) -> None:
        while self._layout.count():
            item = self._layout.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()
                item.widget().deleteLater()
        self._fields.clear()
        self._moving.clear()
        self._more, self._lying, self._brush = None, [], None
        look = look_of()
        self._layout.setSpacing((5 if look == "gimp" else 9) if self.upright else 14)
        self._layout.setContentsMargins(*((6, 4, 6, 4) if look == "gimp" else (10, 8, 10, 8)) if self.upright else (4, 0, 4, 0))
        tool = self.session.tool
        if tool is None:
            return
        self._shown = tool.name
        strip = self.session.profile.strip and not self.upright
        if not self.upright:
            self.setFixedHeight(26 if strip else 34)
        row = QWidget()
        row.setObjectName("bare")
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        if strip:
            name = L("Tool")
            title = QLabel(f"<u>{html.escape(name[:1])}</u>{html.escape(name[1:])}:")
            line.setSpacing(0)
            line.addWidget(title)
            line.addWidget(self._tool_list(tool, name[:1]))
        elif look:
            title = QLabel(tool_title(self.session, tool.name) if self.upright else "")
            title.setStyleSheet("font-weight:700;")
            if not self.upright:
                head = QLabel()
                head.setPixmap(pixmap(tool.name, COLORS["text"], 20))
                head.setToolTip(tool_title(self.session, tool.name))
                line.addWidget(head)
            line.addWidget(title)
        else:
            head = QLabel()
            head.setPixmap(pixmap(tool.name, COLORS["accent"], 18))
            head.setToolTip(L(tool.label))
            title = QLabel(L(tool.label))
            title.setStyleSheet("font-weight:600;")
            line.addWidget(head)
            line.addWidget(title)
        if self.upright:
            line.addStretch(1)
        self._layout.addWidget(row)
        hidden, brush, shown = [], [], tool.shown
        bar = look == "photoshop" and not self.upright
        in_brush = _IN_BRUSH if bar and any(s.key == "size" for s in shown) else ()
        if bar and in_brush:
            shown = sorted(shown, key=lambda s: _ORDER.get(s.key, 3))
        elif look == "gimp" and any(s.key == "size" for s in shown):
            shown = sorted(shown, key=lambda s: _AS_GIMP.index(s.key) if s.key in _AS_GIMP else len(_AS_GIMP))
        for setting in shown:
            if in_brush and setting.key in _IN_PANEL:
                continue
            away = setting.more and not (bar and setting.key in _IN_BAR)
            upright = self.upright or away or setting.key in in_brush
            field = picker_for(setting, tool.value(setting.key), upright, self.session)
            if field is None:
                field = field_for(setting, tool.value(setting.key), lambda value, key=setting.key: self._set(key, value), upright)
            else:
                field.changed.connect(lambda value, key=setting.key: self._set(key, value))
            self._fields[setting.key] = (setting, field)
            if setting.key in in_brush:
                brush.append((in_brush.index(setting.key), field))
            elif away and not self.upright:
                hidden.append(field)
            elif setting.beside and self._lying and not self.upright:
                self._join(field)
            else:
                self._layout.addWidget(field)
                self._lying.append((setting, field))
        if brush:
            self._brush = BrushButton([field for _place, field in sorted(brush, key=lambda one: one[0])],
                                      lambda: self.session.command("show_panel", "brush_settings"))
            self._layout.insertWidget(1, self._brush)
        if tool.name == "pen" and look in _BESIDE:
            self._add_buttons(_BESIDE[look])
        if tool.name in ("move", "move_selection"):
            self._add_numbers()
        if not self.upright:
            more = tool_button("more", L("More settings"))
            menu = QMenu(more)
            inner = QWidget()
            column = QVBoxLayout(inner)
            column.setContentsMargins(12, 10, 12, 10)
            column.setSpacing(9)
            for field in hidden:
                column.addWidget(field)
            action = QWidgetAction(menu)
            action.setDefaultWidget(inner)
            menu.addAction(action)
            more.setMenu(menu)
            more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            self._layout.addWidget(more)
            self._more, self._menu_column, self._title, self._always = more, column, title, bool(hidden)
        self._finish = None
        if strip and tool.closes:
            finish = self._finish = QToolButton()
            finish.setObjectName("flat")
            finish.setIcon(icon("check", "#6fbf8b"))
            finish.setIconSize(QSize(15, 15))
            finish.setText(L("Finish"))
            finish.setToolTip(L("Finish (Enter or Esc)") if self.session.profile.open_steps else L("Finish (Enter)"))
            finish.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            finish.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            finish.setEnabled(tool.is_open())
            finish.clicked.connect(lambda _c=False: (self.session.guarded(self.session.settle), self.session.canvas.update()))
            self._layout.addWidget(finish)
        self._layout.addStretch(1)
        self._renew(tool.name)
        if not self.upright:
            QTimer.singleShot(0, self, self.fit)

    def _add_buttons(self, which: tuple) -> None:
        for name, text in which:
            action, button = main_window(self).actions[name], QPushButton(L(text))
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setToolTip(action.text())
            button.clicked.connect(lambda _c=False, a=action: a.trigger())
            self._layout.addWidget(button)
            self._moving[name] = button

    def _join(self, field: QWidget) -> None:
        setting, before = self._lying.pop()
        self._layout.removeWidget(before)
        both = QWidget()
        both.setObjectName("bare")
        row = QHBoxLayout(both)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        row.addWidget(before)
        row.addWidget(field)
        self._layout.addWidget(both)
        self._lying.append((setting, both))

    def _tool_list(self, tool, letter: str) -> QToolButton:
        profile, session = self.session.profile, self.session
        button = FlatButton()
        button.sign, button.says = tool_icon(tool.name, profile).pixmap(QSize(18, 18), 2.0), False
        button.setToolTip(tool_title(session, tool.name))
        button.setAccessibleName(L("Tool"))
        menu = QMenu(button)
        for i, part in enumerate(profile.toolbox):
            if i:
                menu.addSeparator()
            for entry in part:
                for name in (entry,) if isinstance(entry, str) else entry:
                    if name in session.tools:
                        action = menu.addAction(tool_icon(name, profile), tool_title(session, name),
                                                lambda n=name: session.command("_use_tool", n))
                        if name == tool.name:
                            menu.setActiveAction(action)
                            menu.setDefaultAction(action)
        button.setMenu(menu)
        if letter and letter.casefold() not in getattr(main_window(self), "menu_letters", lambda: letter.casefold())():
            QShortcut(QKeySequence(f"Alt+{letter}"), button, button.showMenu)
        return button

    def paintEvent(self, _event):
        if not self.upright and look_of() == "photoshop" and self._layout.count():
            x = self._layout.itemAt(0).geometry().right() + 7
            with QPainter(self) as p:
                p.setPen(QColor(COLORS["border"]))
                p.drawLine(x, 0, x, self.height())
        if self.upright or not self.session.profile.strip:
            return
        there = [item.widget() for item in map(self._layout.itemAt, range(self._layout.count())) if item.widget() is not None]
        there = [widget for widget in there if not widget.isHidden()]
        with QPainter(self) as p:
            p.setPen(QColor(COLORS["border"]))
            for left, right in zip(there, there[1:]):
                x = (left.geometry().right() + right.geometry().left()) // 2
                p.drawLine(x, self.height() // 2 - 6, x, self.height() // 2 + 6)

    def _opened(self, is_open: bool) -> None:
        if self._finish is not None:
            self._finish.setEnabled(is_open)

    def fit(self) -> None:
        if self._more is None or self.parentWidget() is None:
            return
        room, options = self.parentWidget().width(), self.session.options[self._shown]
        for _setting, field in self._fields.values():
            if hasattr(field, "bar"):
                field.bar.wide = 174 if room > 1360 else 130
                field.bar.updateGeometry()
        gap, margins = self._layout.spacing(), self._layout.contentsMargins()
        seen = [(field, not setting.when or options[setting.when[0]] in setting.when[1]) for setting, field in self._lying]
        if self._brush is not None:
            margins.setLeft(margins.left() + self._brush.width() + gap)
        fixed = margins.left() + margins.right() + 18 + sum(w.sizeHint().width() + gap for w in self._moving.values() if not w.isHidden())
        title = self._title.sizeHint().width() + 10
        widths = [field.sizeHint().width() + gap if there else 0 for field, there in seen]
        button = self._more.sizeHint().width() + gap
        if self._finish is not None:
            fixed += self._finish.sizeHint().width() + gap
        if self.session.profile.strip:
            fixed += 46

        def fits(count: int, named: bool) -> bool:
            menu = self._always or any(there for _field, there in seen[count:])
            return fixed + title * named + sum(widths[:count]) + button * menu <= room
        count, named = len(seen), True
        if not fits(count, True):
            named = False
            while count and not fits(count, False):
                count -= 1
        self._title.setVisible(named and bool(self._title.text()))
        for i, (field, there) in enumerate(seen):
            column = self._menu_column.indexOf(field) >= 0
            if i < count and column:
                self._menu_column.removeWidget(field)
                self._layout.insertWidget(1 + i + (self._brush is not None), field)
                field.setVisible(there)
            elif i >= count and not column:
                self._layout.removeWidget(field)
                self._menu_column.insertWidget(i - count, field)
                field.setVisible(there)
        self._more.setVisible(self._always or any(there for _field, there in seen[count:]))
        self.update()

    def _set(self, key: str, value) -> None:
        self.session.set_option(self.session.tool.name, key, value)

    def _renew(self, name: str) -> None:
        if name != self._shown:
            return
        options = self.session.options[name]
        if self._brush is not None:
            self._brush.take(options)
        for key, (setting, field) in self._fields.items():
            field.put(options[key])
            if setting.when:
                field.setVisible(options[setting.when[0]] in setting.when[1])
        if self._more is not None and any(setting.when for setting, _field in self._lying):
            self.fit()
        if "apply" in self._moving:
            tool = self.session.tools[name]
            x, y, sx, sy, angle = tool.values or (0, 0, 1, 1, 0)
            for key, value in zip(("x", "y", "w", "h", "angle"), (x, y, sx * 100, sy * 100, angle)):
                self._moving[key].set(value)
            changing = self._moving["apply"].isHidden() != (tool.change is None)
            for key in ("apply", "cancel"):
                self._moving[key].setVisible(tool.change is not None)
            if changing:
                self.fit()

    def reset(self) -> None:
        tool = self.session.tool
        own = self.session.profile.presets.get(tool.name, {})
        for setting in tool.shown:
            self._set(setting.key, own.get(setting.key, setting.default))

    def _add_numbers(self) -> None:
        for key, label, low, high, unit in (("x", "X", -40000, 40000, "px"), ("y", "Y", -40000, 40000, "px"),
                                            ("w", L("W"), -10000, 10000, "%"), ("h", L("H"), -10000, 10000, "%"),
                                            ("angle", L("Angle"), -180, 180, "°")):
            field = NumberField(label, 0, low, high, unit, False, False, upright=self.upright)
            field.box.setFixedWidth(82)
            field.changed.connect(lambda _v: self._transform())
            self._moving[key] = field
            self._layout.addWidget(field)
        for key, label, accent in (("apply", L("Finish") if self.session.profile.open_steps else L("Apply"), True), ("cancel", L("Cancel"), False)):
            button = QPushButton(label)
            button.setObjectName("accent" if accent else "")
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            tool = self.session.tool
            button.clicked.connect(lambda _c=False, a=accent: self.session.guarded(tool.finish if a else self.session.drop_open))
            self._moving[key] = button
            self._layout.addWidget(button)

    def _transform(self) -> None:
        values = [self._moving[k].value() for k in ("x", "y", "w", "h", "angle")]
        values[2], values[3] = values[2] / 100, values[3] / 100
        self.session.guarded(self.session.tool.set_values, tuple(values))
        self.session.canvas.update()


@sound
class OptionsArea(QScrollArea):

    def __init__(self, bar: OptionsBar, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.set_look(False)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWidget(bar)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_look(self, strip: bool) -> None:
        self.setFixedHeight(26 if strip else 38)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.widget().fit()


@sound
class TextBox(QFrame):
    changed = Signal(str)
    finished = Signal()
    dropped = Signal()

    def __init__(self, canvas: QWidget, text: str):
        super().__init__(canvas)
        self.setStyleSheet(f"QFrame{{background:{COLORS['card_bg']};border:1px solid {COLORS['accent']};border-radius:8px;}}")
        column = QVBoxLayout(self)
        column.setContentsMargins(6, 6, 6, 6)
        self.edit = QPlainTextEdit(text)
        self.edit.setPlaceholderText(L("Type your text"))
        self.edit.setFixedHeight(62)
        self.edit.textChanged.connect(lambda: self.changed.emit(self.edit.toPlainText()))
        self.edit.installEventFilter(self)
        column.addWidget(self.edit)
        row = QHBoxLayout()
        note = dim_label(L("Enter for a new line, Esc to finish"))
        note.setStyleSheet("border:none;")
        row.addWidget(note, 1)
        done = QPushButton(L("Done"))
        done.setObjectName("accent")
        done.clicked.connect(self.finished)
        row.addWidget(done)
        column.addLayout(row)
        self.setFixedWidth(330)
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def show_at(self, spot: QPointF) -> None:
        self.adjustSize()
        room = self.parentWidget().rect().adjusted(8, 8, -8, -8)
        self.move(int(max(room.left(), min(spot.x(), room.right() - self.width()))),
                  int(max(room.top(), min(spot.y() + 14, room.bottom() - self.height()))))
        self.show()
        self.raise_()
        self.edit.setFocus()
        self.edit.selectAll()

    def close_box(self) -> None:
        self.blockSignals(True)
        self.hide()
        self.deleteLater()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride):
            finish = event.key() == Qt.Key.Key_Escape or (event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                                                         and event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            if event.type() == QEvent.Type.ShortcutOverride:
                event.accept()
                return not finish
            if finish:
                self.finished.emit()
                return True
        return super().eventFilter(watched, event)


_DOCUMENT_STEPS = ("Canvas size", "Image size", "Move layer", "Select", "New layer", "New group", "Duplicate layer",
                   "Delete layer", "Merge down", "Flatten", "Rasterize", "Merge group", "Flip", "Layer settings", "New adjustment layer",
                   "Quick mask", "Apply mask", "Merge clipped layers", "Merge layers", "Merge visible", "Crop")


class HistoryPanel(QWidget):
    def __init__(self, session: Session, actions: dict, parent=None):
        super().__init__(parent)
        self.session, self._document = session, None
        self._names: dict = {}
        column = QVBoxLayout(self)
        column.setContentsMargins(6, 6, 6, 6)
        self.list = QListWidget()
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list.itemClicked.connect(self._go)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        self.list.setIconSize(QSize(18, 18))
        column.addWidget(self.list)
        foot = QHBoxLayout()
        for name in ("undo", "redo"):
            button = QToolButton()
            button.setDefaultAction(actions[name])
            button.setIconSize(QSize(17, 17))
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            foot.addWidget(button)
        foot.addStretch(1)
        column.addLayout(foot)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self.fill)
        session.document_changed.connect(self._take)
        self._take()

    def _take(self) -> None:
        if self._document is not None:
            self._document.history_changed.disconnect(self._timer.start)
        self._document = self.session.document
        if self._document is not None:
            self._document.history_changed.connect(self._timer.start)
        self.fill()

    def set_look(self) -> None:
        self.list.clear()
        self._names = {}
        self.list.setStyleSheet("QListWidget::item{padding:1px 2px;border-radius:0;border:1px solid transparent;}"
                                f"QListWidget::item:selected{{border-color:{COLORS['accent']};}}" if self.session.profile.windows else "")
        self.layout().setContentsMargins(*((0, 0, 0, 4) if self.session.profile.windows else (6, 6, 6, 6)))
        self.fill()

    def _has_source(self) -> bool:
        return bool(self.session.profile.tool_key("history_brush"))

    def _menu(self, at) -> None:
        item = self.list.itemAt(at)
        if item is None or not self._has_source():
            return
        place, menu = self.list.row(item), QMenu(self)
        menu.addAction(L("The history brush paints this state"), lambda: self.session.guarded(self._remember, place))
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(self.list.viewport().mapToGlobal(at))

    def _remember(self, place: int) -> None:
        self.session.settle()
        self._document.remember(place)
        self.fill()

    def _icon(self, label: str, first: bool):
        if not self._names:
            for name, tool in self.session.tools.items():
                self._names[L(tool.label)] = self._names[L(self.session.profile.tool_names.get(name, tool.label))] = name
            for name, icon_name in (("New layer", "layer_new"), ("Delete layer", "layer_delete"), ("Duplicate layer", "layer_duplicate"),
                                    ("Merge down", "layer_merge"), ("Move layer", "layer_up"), ("Layer settings", "layer_properties"),
                                    ("Paste", "paste"), ("Cut", "cut"), ("Erase", "eraser"), ("Crop", "crop"), ("Deselect", "deselect"),
                                    ("Select", "select_rect"), ("Select all", "select_rect"), ("Fill", "bucket"), ("Import", "open"), ("Finish", "check"),
                                    ("Move", "move"), ("Scale", "move"), ("Rotate", "move"), ("Distort", "move"), ("Change color", "picker"),
                                    ("Change settings", "layer_properties"), ("Canvas size", "crop")):
                self._names[L(name)] = icon_name
        return look(self.session.profile, "open" if first else self._names.get(label, "layers"))

    def fill(self) -> None:
        document = self._document
        labels = [] if document is None else [L("Start"), *(L(step.label) if step.label in _DOCUMENT_STEPS else step.label for step in document.steps)]
        if labels != [self.list.item(i).text() for i in range(self.list.count())]:
            self.list.clear()
            self.list.addItems(labels)
            if self.session.profile.windows:
                for i, label in enumerate(labels):
                    self.list.item(i).setIcon(self._icon(label, i == 0))
                    self.list.item(i).setSizeHint(QSize(60, 21))
        for i in range(self.list.count()):
            done = i <= document.position
            self.list.item(i).setForeground(QColor(COLORS["text"] if done else COLORS["text_muted"]))
            source = self._has_source() and i == max(0, document.earlier_at)
            font = self.list.item(i).font()
            font.setItalic(source)
            self.list.item(i).setFont(font)
            self.list.item(i).setToolTip(L("The history brush paints this state") if source else "")
        if document is not None:
            self.list.setCurrentRow(document.position)
            self.list.scrollToItem(self.list.currentItem())

    def _go(self, item) -> None:
        row = self.list.row(item)
        if self.session.profile.open_steps and row == self._document.position and self.session.tool.noted is None:
            row -= 1
        self.session.travel(row)
