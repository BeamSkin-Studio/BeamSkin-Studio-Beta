from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QFrame, QGridLayout, QMenu, QToolButton, QWidget

from core.skin_maker.profiles import Profile
from gui.skin_maker.color_icons import look
from gui.skin_maker.fields import tool_button
from gui.skin_maker.kit import COLORS, L, chosen_frame, look_of, sound, titled

_HOLD = 280


@sound
class _ToolButton(QToolButton):
    def __init__(self, box: "Toolbox", group: tuple):
        super().__init__()
        self.box, self.group, self.name = box, group, group[0]
        self.setCheckable(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setIconSize(QSize(20, 20))
        if box.session.profile.windows:
            self.setObjectName("tool")
            self.setFixedSize(34 if self.name == "shape" else 25, 25)
        else:
            self.setFixedSize(*((36, 32) if look_of() == "gimp" else (30, 28) if look_of() else (32, 30)))
        self.clicked.connect(lambda: box.use(self.name))
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(_HOLD)
        self._timer.timeout.connect(self.open)
        self.show_tool(self.name)

    def show_tool(self, name: str) -> None:
        self.name = name
        text = self.box.title(name)
        self.setIcon(tool_icon(name, self.box.session.profile, True))
        self.setToolTip(text)
        self.setAccessibleName(text)

    def open(self) -> None:
        self.setDown(False)
        menu = QMenu(self)
        for name in self.group:
            action = menu.addAction(tool_icon(name, self.box.session.profile), self.box.title(name), lambda n=name: self.box.use(n))
            action.setCheckable(True)
            action.setChecked(name == self.name)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(self.mapToGlobal(QPoint(self.width() + 2, 0)))

    def mousePressEvent(self, event):
        if len(self.group) > 1:
            if event.button() == Qt.MouseButton.RightButton:
                self.open()
                return
            self._timer.start()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._timer.stop()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        if self.isChecked() and self.objectName() == "tool":
            with QPainter(self) as p:
                chosen_frame(p, self.rect())
        super().paintEvent(event)
        if len(self.group) > 1:
            with QPainter(self) as p:
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(COLORS["text_secondary"]))
                x, y = self.width() - 3.5, self.height() - 3.5
                p.drawPolygon(QPolygonF([QPointF(x, y), QPointF(x - 5, y), QPointF(x, y - 5)]))


@sound
class ColorBox(QWidget):

    def __init__(self, session, actions: dict, pick: Callable):
        super().__init__()
        self.session, self.actions, self.pick = session, actions, pick
        self.setFixedSize(36, 42)
        self.setAccessibleName(L("Colors"))
        self.setMouseTracking(True)
        session.colors_changed.connect(self.update)

    FIRST, SECOND = QRect(3, 11, 20, 20), QRect(13, 21, 20, 20)
    PLAIN, SWAP = QRect(1, 0, 11, 10), QRect(23, 7, 13, 13)

    def paintEvent(self, _event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            for area, color in ((self.SECOND, self.session.second), (self.FIRST, self.session.first)):
                p.setPen(QPen(QColor("#ffffff"), 1.4))
                p.setBrush(color)
                p.drawRect(QRectF(area).adjusted(0.5, 0.5, -0.5, -0.5))
                p.setPen(QPen(QColor("#000000"), 0.8))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(QRectF(area).adjusted(-0.6, -0.6, 0.6, 0.6))
            p.setPen(QPen(QColor("#888888"), 0.8))
            p.setBrush(QColor("#ffffff"))
            p.drawRect(QRectF(5, 3.5, 6, 6))
            p.setBrush(QColor("#000000"))
            p.drawRect(QRectF(1.5, 0.5, 6, 6))
            p.setPen(QPen(QColor(COLORS["text"]), 1.2))
            p.drawPolyline(QPolygonF([QPointF(24.5, 10.5), QPointF(31.5, 10.5), QPointF(31.5, 17.5)]))
            for tip, a, b in (((24.5, 10.5), (2.4, -2.2), (2.4, 2.2)), ((31.5, 17.5), (-2.2, -2.4), (2.2, -2.4))):
                p.drawLine(QPointF(*tip), QPointF(tip[0] + a[0], tip[1] + a[1]))
                p.drawLine(QPointF(*tip), QPointF(tip[0] + b[0], tip[1] + b[1]))

    def _at(self, event) -> str:
        at = event.position().toPoint()
        for name, area in (("plain", self.PLAIN), ("swap", self.SWAP), ("first", self.FIRST), ("second", self.SECOND)):
            if area.contains(at):
                return name
        return ""

    def mouseMoveEvent(self, event):
        self.setToolTip({"plain": L("Black and white colors"), "swap": L("Swap the colors"), "first": L("First color"),
                         "second": L("Second color")}.get(self._at(event), ""))

    def mousePressEvent(self, event):
        name = self._at(event)
        if name in ("plain", "swap"):
            self.actions["default_colors" if name == "plain" else "swap_colors"].trigger()
        elif name:
            self.pick(name, self.mapToGlobal(QPoint(self.width() + 4, 0)))


class Toolbox(QWidget):

    def __init__(self, session, actions: dict, use: Callable, pick: Callable):
        super().__init__()
        profile: Profile = session.profile
        self.session, self.use, self.buttons = session, use, []
        if profile.windows:
            self._make_window(profile)
            return
        grid = QGridLayout(self)
        grid.setContentsMargins(2, 2, 2, 2)
        grid.setSpacing(2)
        row, columns, look = 0, profile.columns, look_of()
        if look == "gimp":
            grid.setSpacing(0)
        elif look:
            columns = 2 if session.store.get("tool_columns", 1) == 2 else 1
            grid.setSpacing(1)
            change = tool_button("columns" if columns == 1 else "column", L("One or two columns"), lambda _c=False: self._change(3 - columns), size=12)
            change.setStyleSheet("padding:0; border:none;")
            change.setFixedSize(20, 14)
            grid.addWidget(change, row, 0, 1, columns, Qt.AlignmentFlag.AlignLeft)
            row += 1
        for i, part in enumerate(profile.toolbox):
            if i:
                line = QFrame()
                line.setObjectName("line")
                line.setFixedHeight(1)
                grid.addWidget(line, row, 0, 1, columns)
                row += 1
            groups = [tuple(n for n in ((e,) if isinstance(e, str) else e) if n in session.tools) for e in part]
            groups = [g for g in groups if g]
            for j, group in enumerate(groups):
                button = _ToolButton(self, group)
                grid.addWidget(button, row + j // columns, j % columns)
                self.buttons.append(button)
            row += (len(groups) + columns - 1) // columns
        if profile.color_box:
            grid.addWidget(ColorBox(session, actions, pick), row, 0, 1, columns, Qt.AlignmentFlag.AlignHCenter)
            row += 1
            if "quick_mask" in actions and look != "gimp":
                mask = tool_button("quick_mask", actions["quick_mask"].text(), checkable=True, size=18)
                mask.setDefaultAction(actions["quick_mask"])
                grid.addWidget(mask, row, 0, 1, columns, Qt.AlignmentFlag.AlignHCenter)
                row += 1
        grid.setRowStretch(row, 1)
        if look == "gimp":
            grid.setColumnStretch(columns, 1)

    def _change(self, columns: int) -> None:
        self.session.store.set("tool_columns", columns)
        self.session.command("_fill_toolbox")

    def _make_window(self, profile: Profile) -> None:
        grid = QGridLayout(self)
        grid.setContentsMargins(1, 1, 0, 2)
        grid.setSpacing(0)
        grid.setSizeConstraint(QGridLayout.SizeConstraint.SetMinimumSize)
        names = [name for name in profile.toolbox[0] if name in self.session.tools]
        for i, name in enumerate(names):
            button = _ToolButton(self, (name,))
            if i == len(names) - 1 and i % 2 == 0:
                grid.addWidget(button, i // 2, 0, 1, 2, Qt.AlignmentFlag.AlignHCenter)
            else:
                grid.addWidget(button, i // 2, i % 2)
            self.buttons.append(button)
        grid.setRowStretch((len(names) + 1) // 2, 1)

    def title(self, name: str) -> str:
        profile = self.session.profile
        key = profile.tool_key(name)
        return tool_title(self.session, name) + (f" ({key})" if key else "")

    def show_tool(self, name: str) -> None:
        for button in self.buttons:
            if name in button.group:
                button.show_tool(name)
            button.setChecked(name in button.group)


def tool_icon(name: str, profile: Profile, on: bool = False):
    return look(profile, name, on=on)


def tool_title(session, name: str) -> str:
    return titled(L(session.profile.tool_names.get(name, session.tools[name].label)))
