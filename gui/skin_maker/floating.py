from __future__ import annotations

from dataclasses import astuple, dataclass
from typing import Optional

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter
from PySide6.QtWidgets import QApplication, QDockWidget, QFrame, QHBoxLayout, QLabel, QMenu, QSizePolicy, QWidget

from gui.skin_maker.kit import COLORS, L, icon, look_of, sound, titled

_SIDE, _TOP, _BETWEEN, _BOTTOM = 4, 5, 22, 4
_NEAR = 15
_FRAME = 5


@dataclass(frozen=True)
class Snap:
    right: bool
    bottom: bool
    x: int
    y: int

    def place(self, size: QSize, view: QRect) -> QPoint:
        x = view.right() + 1 - self.x - size.width() if self.right else view.left() + self.x
        y = view.bottom() + 1 - self.y - size.height() if self.bottom else view.top() + self.y
        return QPoint(x, y)


def snapped(place: QRect, view: QRect) -> Optional[Snap]:
    if not place.intersects(view):
        return None
    right, left = (abs(a - b) < _NEAR for a, b in ((place.right(), view.right()), (place.left(), view.left())))
    bottom, top = (abs(a - b) < _NEAR for a, b in ((place.bottom(), view.bottom()), (place.top(), view.top())))
    if not (right or left or bottom or top):
        return None
    return Snap(right, bottom, _SIDE if right or left else place.left() - view.left(),
                _BOTTOM if bottom else _TOP if top else place.top() - view.top())


@sound
class PanelTitle(QFrame):
    dragged = None
    _from: Optional[QPoint] = None

    def __init__(self, dock: QDockWidget):
        super().__init__(dock)
        from gui.skin_maker.fields import tool_button
        self.dock, self._windows = dock, False
        self._row = row = QHBoxLayout(self)
        row.setSpacing(0)
        self.name = QLabel()
        self.name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.name, 1)
        self.float_button = tool_button("float", L("Let the panel float, or put it back"),
                                        lambda _c=False: dock.setFloating(not dock.isFloating()), size=13)
        row.addWidget(self.float_button)
        self.close_button = tool_button("close", L("Close"), dock.close, size=12)
        row.addWidget(self.close_button)
        row.addStretch(0)
        self.menu_button = tool_button("flyout", L("Panel"), self._menu, size=14)
        self.menu_button.setFixedSize(22, 20)
        row.addWidget(self.menu_button)
        self._tabs: list = []
        dock.visibilityChanged.connect(lambda _on: self._told())
        dock.topLevelChanged.connect(lambda _on: self._show())
        dock.windowTitleChanged.connect(lambda _text: self._show())
        self.set_look(False)

    def set_look(self, windows: bool) -> None:
        self._windows = windows
        self._show()

    def group(self) -> list:
        window = self.dock.parentWidget()
        there = {self.dock}
        if not self.dock.isFloating() and hasattr(window, "tabifiedDockWidgets"):
            there |= {d for d in window.tabifiedDockWidgets(self.dock) if not d.isHidden() and not d.isFloating()}
        if not hasattr(window, "docks"):
            return [self.dock]
        order = [name for places in window.session.profile.docks.values() for group in places for name in group]
        names = sorted(window.docks, key=lambda name: order.index(name) if name in order else len(order))
        own = [window.docks[name] for name in names if window.docks[name] in there]
        return own + sorted((d for d in there if d not in own), key=lambda d: d.objectName())

    def _told(self) -> None:
        for dock in getattr(self.dock.parentWidget(), "docks", {}).values():
            if isinstance(dock.titleBarWidget(), PanelTitle):
                dock.titleBarWidget().update()

    def _menu(self, _c=False) -> None:
        menu = QMenu(self)
        if hasattr(self.dock, "add_to_menu"):
            self.dock.add_to_menu(menu)
        for one in self.group():
            action = menu.addAction(titled(one.windowTitle()), one.raise_)
            action.setCheckable(True)
            action.setChecked(one is self.dock)
        menu.addSeparator()
        menu.addAction(titled(L("Let the panel float, or put it back")), lambda: self.dock.setFloating(not self.dock.isFloating()))
        menu.addAction(L("Close"), self.dock.close)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(self.menu_button.mapToGlobal(QPoint(0, self.menu_button.height())))

    def paintEvent(self, event):
        look = look_of()
        if not look or self._windows:
            super().paintEvent(event)
            return
        x, room, self._tabs = 0, self.width() - 26, []
        bare = look == "gimp" and self.dock.objectName() == "tools"
        with QPainter(self) as p:
            if look == "photoshop":
                p.fillRect(self.rect(), QColor(COLORS["app_bg"]))
                group, wide = self.group(), p.fontMetrics()
                for dock in group:
                    text = titled(dock.windowTitle())
                    width = min(wide.horizontalAdvance(text) + 22, max(30, room // len(group)))
                    place = QRect(x, 0, width, self.height())
                    if dock is self.dock:
                        p.fillRect(place, QColor(COLORS["frame_bg"]))
                    p.setPen(QColor(COLORS["text"] if dock is self.dock else "#b4b4b4"))
                    p.drawText(place.adjusted(8, 0, -8, 0), Qt.AlignmentFlag.AlignCenter,
                               wide.elidedText(text, Qt.TextElideMode.ElideRight, width - 14))
                    self._tabs.append((place, dock))
                    x += width + 1
            else:
                p.fillRect(self.rect(), QColor(COLORS["frame_bg"]))
                if bare:
                    return
                p.setPen(QColor(COLORS["bar_line"]))
                p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
                for dock in self.group():
                    place = QRect(x + 3, 3, 36, self.height() - 4)
                    now = dock is self.dock
                    p.fillRect(place, QColor("#1e1e1e" if now else COLORS["frame_bg"]))
                    if now:
                        p.fillRect(place.adjusted(0, place.height() - 4, 0, 0), QColor("#4b4b4b"))
                    p.setPen(QColor(COLORS["bar_line"]))
                    p.drawRect(place)
                    dock.toggleViewAction().icon().paint(p, place.adjusted(8, 5, -8, -6))
                    self._tabs.append((place, dock))
                    x += 38

    def sizeHint(self):
        hint = super().sizeHint()
        return QSize(hint.width(), self.minimumHeight()) if look_of() and not self._windows else hint

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        return QSize(40, self.minimumHeight()) if look_of() and not self._windows else hint

    def _tab_at(self, at):
        return next((dock for place, dock in self._tabs if place.contains(at)), None)

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip and look_of() and not self._windows:
            dock = self._tab_at(event.pos())
            self.setToolTip(titled(dock.windowTitle()) if dock is not None else "")
        return super().event(event)

    def _show(self) -> None:
        look = "" if self._windows else look_of()
        bare = look == "gimp" and self.dock.objectName() == "tools" and not self.dock.isFloating()
        for widget in (self.name, self.close_button, self.float_button):
            widget.setVisible(not look)
        self.menu_button.setVisible(bool(look) and not bare or bool(getattr(self.dock, "more", None)))
        self.setMinimumHeight(0)
        self.setMaximumHeight(16777215)
        if look:
            self.menu_button.setIcon(icon("flyout" if look == "photoshop" else "tab_menu"))
            self.setObjectName("tabs_title")
            for widget in (self, self.menu_button):
                widget.style().unpolish(widget)
                widget.style().polish(widget)
            self._row.setContentsMargins(0, 0, 4, 0)
            self.setFixedHeight(4 if bare else 26 if look == "photoshop" else 38)
            self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            self.updateGeometry()
            self.update()
            return
        self.setToolTip("")
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        as_window, narrow = self._windows and self.dock.isFloating(), self.dock.objectName() == "tools"
        self.setObjectName("window_title" if as_window else "panel_title")
        self._row.setContentsMargins(*((8, 3, 1 if narrow else 3, 3) if as_window else (9, 2, 3, 2)))
        text = self.dock.windowTitle()
        self.name.setText(self.name.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, 26) if as_window and narrow else text)
        self.name.setMinimumWidth(0 if narrow else self.name.sizeHint().width())
        self.close_button.setIcon(icon("close", "#ffffff" if as_window else ""))
        self.close_button.setIconSize(QSize(10, 10) if as_window else QSize(12, 12))
        self.close_button.setFixedSize(*((18, 18) if as_window else (24, 24)))
        self.float_button.setIcon(icon("float"))
        self.float_button.setVisible(not as_window and not narrow)
        for widget in (self, self.name, self.close_button, self.float_button):
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def mousePressEvent(self, event):
        other = self._tab_at(event.position().toPoint()) if look_of() and not self._windows else None
        if other is not None and other is not self.dock and event.button() == Qt.MouseButton.LeftButton:
            other.raise_()
            return
        inside = self.dock.rect().adjusted(_FRAME, _FRAME, -_FRAME, 0).contains(self.mapTo(self.dock, event.position().toPoint()))
        if self.dragged is None or not self.dock.isFloating() or event.button() != Qt.MouseButton.LeftButton or not inside:
            event.ignore()
            return
        self._from = event.globalPosition().toPoint() - self.dock.pos()

    def mouseMoveEvent(self, event):
        if self._from is None:
            event.ignore()
        else:
            self.dragged(self.dock, event.globalPosition().toPoint() - self._from)

    def mouseReleaseEvent(self, event):
        if self._from is None:
            event.ignore()
        self._from = None

    def mouseDoubleClickEvent(self, event):
        if self.dragged is None:
            event.ignore()


@sound
class Floats(QObject):

    def __init__(self, window: QWidget, docks: dict, canvas: QWidget):
        super().__init__(window)
        self.window, self.docks, self.canvas = window, docks, canvas
        self.snaps: dict = {}
        self._tall: set = set()
        self._sized: set = set()
        self._placing = False
        self._last = QRect()
        self.see_through = False
        self._look = QTimer(self)
        self._look.setInterval(120)
        self._look.timeout.connect(self._fade)
        window.installEventFilter(self)
        canvas.installEventFilter(self)
        for dock in docks.values():
            dock.installEventFilter(self)

    def _area(self) -> QRect:
        return QRect(self.canvas.mapToGlobal(self.canvas.rect().topLeft()), self.canvas.size())

    def _ready(self) -> bool:
        return self.window.isVisible() and not self.window.isMinimized()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Move, QEvent.Type.Resize):
            if watched is self.window or watched is self.canvas:
                self.follow()
            elif event.type() == QEvent.Type.Resize and not self._placing and watched.objectName() in self.snaps:
                self._resized(watched)
        return False

    def set_look(self, windows: bool, layout: tuple = ()) -> None:
        self.see_through = windows
        self.snaps = {entry[0]: None for entry in layout} if windows else {}
        self._tall, self._sized = set(), set()
        for name, dock in self.docks.items():
            title = dock.titleBarWidget()
            title.set_look(windows)
            title.dragged = self.drag if name in self.snaps else None
            dock.setAllowedAreas(Qt.DockWidgetArea.NoDockWidgetArea if name in self.snaps else Qt.DockWidgetArea.AllDockWidgetAreas)
        self._look.start() if windows else self._look.stop()
        self._fade()

    def keep_above(self) -> None:
        ours = self.window.windowHandle()
        if ours is None or not self._ready():
            return
        for dock in self.docks.values():
            own = dock.windowHandle() if dock.isFloating() and dock.isVisible() else None
            if own is not None and own.transientParent() is not ours:
                dock.hide()
                own.setTransientParent(ours)
                dock.show()

    def _fade(self) -> None:
        self.keep_above()
        if self._sized and QGuiApplication.mouseButtons() == Qt.MouseButton.NoButton:
            for name in self._sized:
                self.snaps[name] = snapped(self.docks[name].geometry(), self._area())
            self._sized.clear()
        at, area = QCursor.pos(), self._area()
        for dock in self.docks.values():
            if not dock.isFloating() or not dock.isVisible():
                continue
            place = dock.geometry()
            over = place.contains(at)
            if not over and QGuiApplication.mouseButtons() != Qt.MouseButton.NoButton:
                continue
            clear = self.see_through and not over and area.intersects(place) and QApplication.activePopupWidget() is None
            wanted = 0.75 if clear else 1.0
            if abs(dock.windowOpacity() - wanted) > 0.01:
                dock.setWindowOpacity(wanted)

    def _put(self, dock: QDockWidget, place: QRect) -> None:
        self._placing = True
        try:
            dock.setGeometry(place)
        finally:
            self._placing = False

    def drag(self, dock: QDockWidget, to: QPoint) -> None:
        view, place = self._area(), QRect(to, dock.size())
        snap = self.snaps[dock.objectName()] = snapped(place, view)
        if snap is not None:
            place.moveTopLeft(snap.place(place.size(), view))
        self._put(dock, place)

    def _park(self, name: str) -> None:
        dock, snap = self.docks[name], self.snaps.get(name)
        if snap is not None and dock.isFloating():
            self._put(dock, QRect(snap.place(dock.size(), self._area()), dock.size()))

    def _resized(self, dock: QDockWidget) -> None:
        name = dock.objectName()
        if QGuiApplication.mouseButtons() != Qt.MouseButton.NoButton:
            self._sized.add(name)
            self._tall.discard(name)
        elif name not in self._sized:
            QTimer.singleShot(0, dock, lambda: self._park(name))

    def place(self, layout: tuple, only: tuple = ()) -> None:
        area = self._last = self._area()
        below = {}
        for name, side, where, width, height in layout:
            dock = self.docks[name]
            if only and name not in only:
                below[side] = dock.geometry().bottom() + 1
                continue
            shown = not only or dock.isVisible()
            dock.setFloating(True)
            dock.widget().adjustSize()
            least = dock.minimumSizeHint()
            width = max(width, least.width())
            top = area.top() + _TOP if where != "under" or side not in below else below[side] + _BETWEEN
            fills = not height
            if fills:
                height = area.bottom() + 1 - _BOTTOM - top
            (self._tall.add if fills else self._tall.discard)(name)
            snap = Snap(side == "right", where == "bottom" or fills, _SIDE, _BOTTOM if where == "bottom" or fills else top - area.top())
            size = QSize(width, max(height, least.height()))
            self._put(dock, QRect(snap.place(size, area), size))
            if name in self.snaps:
                self.snaps[name] = snap
            if shown:
                dock.show()
            below[side] = dock.geometry().bottom() + 1
        self.keep_above()

    def kept(self) -> dict:
        return {name: [*astuple(snap), name in self._tall] if snap is not None else [] for name, snap in self.snaps.items()}

    def restored(self, layout: tuple, kept: dict) -> None:
        area = self._last = self._area()
        screens = [s.availableGeometry() for s in QGuiApplication.screens()]
        lost = []
        for name, _side, _where, _width, height in layout:
            dock, last = self.docks[name], kept.get(name)
            place = dock.geometry()
            if not dock.isFloating() or not any(s.adjusted(0, 0, -40, -20).contains(place.topLeft()) for s in screens):
                lost.append(name)
                continue
            if name not in self.snaps:
                if not height:
                    self._tall.add(name)
                continue
            try:
                right, bottom, x, y, tall = last or (False,) * 5
                snap = Snap(bool(right), bool(bottom), int(x), int(y)) if last else snapped(place, area) if last is None else None
            except (TypeError, ValueError):
                snap, tall = snapped(place, area), False
            self.snaps[name] = snap
            if snap is not None and (tall or last is None and not height and snap.bottom):
                self._tall.add(name)
            self._park(name)
        if lost:
            self.place(layout, tuple(lost))
        self.keep_above()

    def follow(self) -> None:
        if not self._ready():
            return
        now, old = self._area(), self._last
        self._last = now
        if now == old or old.isEmpty():
            return
        for name, dock in self.docks.items():
            if not dock.isFloating():
                continue
            place = dock.geometry()
            taller = max(dock.minimumSizeHint().height(), place.height() + now.height() - old.height())
            if name in self.snaps:
                if self.snaps[name] is not None:
                    if name in self._tall:
                        place.setHeight(taller)
                    place.moveTopLeft(self.snaps[name].place(place.size(), now))
                    self._put(dock, place)
                continue
            if not old.intersects(place):
                continue
            middle = old.center()
            dx = now.right() - old.right() if place.center().x() > middle.x() else now.left() - old.left()
            if name in self._tall:
                place.translate(dx, now.top() - old.top())
                place.setHeight(taller)
            else:
                place.translate(dx, now.bottom() - old.bottom() if place.center().y() > middle.y() else now.top() - old.top())
            dock.setGeometry(place)

    def covered(self) -> tuple:
        area, left, right = self._area(), 0, 0
        for dock in self.docks.values():
            if dock.isFloating() and dock.isVisible() and self._ready():
                part = dock.geometry().intersected(area)
                if part.isEmpty():
                    continue
                if part.center().x() < area.center().x():
                    left = max(left, part.right() - area.left())
                else:
                    right = max(right, area.right() - part.left())
        return (left, right) if left + right < area.width() * 0.6 else (0, 0)
