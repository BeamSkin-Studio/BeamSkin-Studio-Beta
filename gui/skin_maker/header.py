from __future__ import annotations

from time import perf_counter
from typing import Optional

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QIcon, QPainter
from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QMenu, QMenuBar, QSizePolicy, QTabBar, QToolButton, QWidget

from gui.skin_maker.color_icons import color_icon, color_pixmap
from gui.skin_maker.fields import tool_button
from gui.skin_maker.kit import COLORS, L, chosen_frame, look_of, sound
from gui.theme import font

_ROW = 26
_TAB = 77
PICTURE = QSize(69, 36)
_NAME = 330
_ICON = 39
_NO_TITLE = "\u200b"


def under_title(widget: QWidget) -> None:
    if hasattr(Qt.WidgetAttribute, "WA_ContentsMarginsRespectsSafeArea"):
        widget.setAttribute(Qt.WidgetAttribute.WA_ContentsMarginsRespectsSafeArea, False)


def take_title_bar(window: QMainWindow) -> None:
    flags = Qt.WindowType
    if QGuiApplication.platformName() != "windows" or not hasattr(flags, "ExpandedClientAreaHint"):
        return
    window.setWindowFlags(window.windowFlags() | flags.ExpandedClientAreaHint | flags.NoTitleBarBackgroundHint)
    under_title(window)


@sound
class Menus(QMenuBar):

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.windows = False
        self._press, self._let_go = (0.0, None), True
        self.setNativeMenuBar(False)

    def set_look(self, windows: bool) -> None:
        self.windows = windows

    def add(self, menu: QMenu) -> None:
        if self.windows:
            taken = {action.text()[action.text().index("&") + 1].casefold() for action in self.actions() if "&" in action.text()}
            title = menu.title().replace("&", "&&")
            for i, letter in enumerate(title):
                if letter.isalpha() and letter.isascii() and letter.casefold() not in taken:
                    menu.setTitle(f"{title[:i]}&{title[i:]}")
                    break
        self.addMenu(menu)

    def mousePressEvent(self, event):
        action, now = self.actionAt(event.position().toPoint()), perf_counter()
        before, pressed = self._press
        if not self._let_go and action is not None and action is pressed and now - before < 0.2:
            return
        self._press, self._let_go = (now, action), False
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._let_go = True
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        if not self.windows:
            super().paintEvent(event)
            return
        with QPainter(self) as p:
            for action in self.actions():
                place = self.actionGeometry(action)
                if action is self.activeAction():
                    p.fillRect(place, QColor(COLORS["card_hover"]))
                p.setPen(QColor(COLORS["text"]))
                p.drawText(place, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextShowMnemonic, action.text())


@sound
class Documents(QTabBar):
    close_asked = Signal(int)

    def __init__(self):
        super().__init__()
        self.pictures = False
        self._over = self._pressed = -1
        under_title(self)
        self.setExpanding(False)
        self.setTabsClosable(False)
        self.setMovable(False)
        self.setDrawBase(False)
        self.setElideMode(Qt.TextElideMode.ElideMiddle)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMouseTracking(True)

    def add(self, name: str) -> int:
        index = self.addTab(name)
        self.name(index, name, False)
        self._button(index)
        return index

    def name(self, index: int, name: str, unsaved: bool, text: Optional[str] = None) -> None:
        text = ("• " if unsaved else "") + name if text is None else text
        if self.tabData(index) != unsaved:
            self.setTabData(index, unsaved)
        if self.tabText(index) != text:
            self.setTabText(index, text)
        if self.tabToolTip(index) != name:
            self.setTabToolTip(index, name)

    def _button(self, index: int) -> None:
        button = None
        if not self.pictures:
            boxed = look_of() == "gimp"
            button = tool_button("close_box" if boxed else "close", L("Close"), size=16 if boxed else 11)
            button.setFixedSize(18, 18)
            button.clicked.connect(lambda _c=False, b=button: self._close(b))
        old = self.tabButton(index, QTabBar.ButtonPosition.RightSide)
        self.setTabButton(index, QTabBar.ButtonPosition.RightSide, button)
        if old is not None:
            old.deleteLater()

    def _close(self, button: QToolButton) -> None:
        for i in range(self.count()):
            if self.tabButton(i, QTabBar.ButtonPosition.RightSide) is button:
                self.close_asked.emit(i)
                return

    def set_look(self, pictures: bool) -> None:
        self.pictures = pictures
        for i in range(self.count()):
            self._button(i)
            if not pictures:
                self.setTabIcon(i, QIcon())
        self.updateGeometry()
        self.update()

    def tabSizeHint(self, index):
        return QSize(_TAB, max(40, self.height())) if self.pictures else super().tabSizeHint(index)

    def minimumTabSizeHint(self, index):
        return self.tabSizeHint(index) if self.pictures else super().minimumTabSizeHint(index)

    def paintEvent(self, event):
        if not self.pictures:
            super().paintEvent(event)
            return
        with QPainter(self) as p:
            for i in range(self.count()):
                place = self.tabRect(i)
                if i == self.currentIndex():
                    chosen_frame(p, place)
                elif i == self._over:
                    chosen_frame(p, place, True)
                room = QRect(place.left() + (place.width() - PICTURE.width()) // 2, place.bottom() - 3 - PICTURE.height(),
                             PICTURE.width(), PICTURE.height())
                self.tabIcon(i).paint(p, room, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom)
                if self.tabData(i):
                    p.drawPixmap(place.left() + 4, place.top() + 6, color_pixmap("unsaved", 11))
                if i == self._over:
                    p.drawPixmap(self._cross(i), color_pixmap("close_document", 14))

    def _cross(self, index: int) -> QRect:
        place = self.tabRect(index)
        return QRect(place.right() - 17, place.top() + 4, 14, 14)

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        self._hover(self.tabAt(event.position().toPoint()))

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._hover(-1)

    def _hover(self, index: int) -> None:
        if self.pictures and index != self._over:
            self._over = index
            self.update()

    def _closes(self, event) -> int:
        at = event.position().toPoint()
        index = self.tabAt(at)
        cross = self.pictures and index >= 0 and event.button() == Qt.MouseButton.LeftButton and self._cross(index).contains(at)
        return index if cross or event.button() == Qt.MouseButton.MiddleButton else -1

    def mousePressEvent(self, event):
        self._pressed = self._closes(event)
        if self._pressed < 0:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        pressed, self._pressed = self._pressed, -1
        if pressed >= 0 and pressed == self._closes(event):
            self._over = -1
            self.close_asked.emit(pressed)
            return
        super().mouseReleaseEvent(event)


@sound
class Switch(QToolButton):

    def __init__(self, parent: QWidget, side: int = 22):
        super().__init__(parent)
        self.setObjectName("tool")
        self.setFixedSize(side, side)
        self.setIconSize(QSize(16, 16))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def paintEvent(self, event):
        if self.isChecked():
            with QPainter(self) as p:
                chosen_frame(p, self.rect())
        super().paintEvent(event)


@sound
class Header(QWidget):
    def __init__(self, window: QMainWindow, tabs: Documents, extras: QWidget, strip: QHBoxLayout):
        super().__init__(window)
        under_title(self)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.owner, self.tabs, self.extras, self._strip = window, tabs, extras, strip
        self._name_width = 0
        self.windows, self.look, self._top, self._handle = False, "", 0, None
        self.menus = Menus(self)
        self.commands, self.switches = QWidget(self), QWidget(self)
        for part in (self.menus, self.commands, self.switches, extras):
            under_title(part)
        for bar in (self.commands, self.switches):
            bar.setObjectName("bare")
            row = QHBoxLayout(bar)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(0)
        self.list = Switch(self)
        self.list.setIcon(color_icon("documents"))
        self.list.setToolTip(L("Open documents"))
        self.list.setAccessibleName(L("Open documents"))
        self.list.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        names = QMenu(self.list)
        names.aboutToShow.connect(lambda: self._fill_names(names))
        self.list.setMenu(names)
        self.title = ""
        self._own_title = bool(window.windowFlags() & getattr(Qt.WindowType, "ExpandedClientAreaHint", Qt.WindowType.Widget))
        self._press = (0.0, QPoint(), False)
        self._let_go = True

    def _fill_names(self, menu: QMenu) -> None:
        menu.clear()
        for i in range(self.tabs.count()):
            action = menu.addAction(self.tabs.tabIcon(i), self.tabs.tabText(i).replace("&", "&&"), lambda n=i: self.tabs.setCurrentIndex(n))
            if i == self.tabs.currentIndex():
                menu.setDefaultAction(action)

    def set_title(self, text: str) -> None:
        self.title = text
        if not self._own_title:
            self.owner.setWindowTitle(text)
            return
        if self.owner.windowTitle() != _NO_TITLE:
            self.owner.setWindowTitle(_NO_TITLE)
        self._tell_system()
        self.arrange()

    def _tell_system(self) -> None:
        if self._own_title and self.owner.windowHandle() is not None:
            import ctypes
            name = QGuiApplication.applicationDisplayName()
            ctypes.windll.user32.SetWindowTextW(ctypes.c_void_p(int(self.owner.winId())), f"{self.title} - {name}" if name else self.title)

    def _short(self, may: bool, room: int) -> None:
        box, short, beside = self.owner.template_box, Qt.ToolButtonStyle.ToolButtonIconOnly, Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        now = box.toolButtonStyle() == short
        wanted = may and self.extras.sizeHint().width() + (self._name_width if now else 0) > room
        if wanted != now:
            before = box.sizeHint().width()
            box.setToolButtonStyle(short if wanted else beside)
            box.setToolTip(box.text())
            if wanted:
                self._name_width = before - box.sizeHint().width()
            self.extras.layout().invalidate()

    @staticmethod
    def _emptied(row: QHBoxLayout) -> QHBoxLayout:
        while row.count():
            item = row.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()
                item.widget().deleteLater()
        return row

    def _gap(self, row: QHBoxLayout, width: int) -> None:
        line = QWidget()
        line.setObjectName("bare")
        line.setFixedWidth(width)
        inner = QHBoxLayout(line)
        inner.setContentsMargins(0, 0, 0, 0)
        mark = QWidget()
        mark.setObjectName("bar_mark")
        mark.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        mark.setFixedSize(1, 13)
        inner.addWidget(mark, 0, Qt.AlignmentFlag.AlignCenter)
        row.addWidget(line)

    def _icons(self, row: QHBoxLayout, actions, width: int, gap: int) -> None:
        for action in actions:
            if action is None:
                self._gap(row, gap)
                continue
            button = Switch(self)
            button.setFixedWidth(width)
            if isinstance(action, QMenu):
                button.setIcon(action.icon())
                button.setToolTip(action.title())
                button.setAccessibleName(action.title())
                button.setMenu(action)
                button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            else:
                button.setDefaultAction(action)
            row.addWidget(button)

    def set_look(self, windows: bool, commands: list = (), switches: list = ()) -> None:
        self.windows, self.look = windows, look_of()
        self._icons(self._emptied(self.commands.layout()), commands if windows else (), 23, 17)
        self._icons(self._emptied(self.switches.layout()), switches if windows else (), 23, 13)
        self.tabs.set_look(windows)
        self.menus.set_look(windows)
        for widget in (self.commands, self.switches, self.list):
            widget.setVisible(windows)
        if windows:
            self._strip.removeWidget(self.tabs)
            self._strip.removeWidget(self.extras)
            self.tabs.setParent(self)
            self.extras.setParent(self)
        else:
            if self.tabs.parentWidget() is self:
                self._strip.insertWidget(0, self.tabs, 3)
            if self.look == "gimp":
                self._strip.removeWidget(self.extras)
                self.extras.setParent(self)
            elif not self.look and self.extras.parentWidget() is not self._strip.parentWidget():
                self._strip.addWidget(self.extras, 1)
            self._strip.setContentsMargins(*((0, 0, 0, 0) if self.look else (6, 3, 8, 3)))
        self._strip.parentWidget().setVisible(not windows)
        self.tabs.show()
        self.extras.show()
        self.arrange()

    def event(self, event):
        if event.type() in (QEvent.Type.Show, QEvent.Type.LayoutRequest, QEvent.Type.Resize):
            self._watch()
            self.arrange()
        elif event.type() in (QEvent.Type.WindowActivate, QEvent.Type.WindowDeactivate):
            self.update()
        return super().event(event)

    def _in_title(self, event) -> bool:
        return event.button() == Qt.MouseButton.LeftButton and event.position().y() < self._top

    def mousePressEvent(self, event):
        self._pressed(event)

    def mouseDoubleClickEvent(self, event):
        self._pressed(event)

    def mouseReleaseEvent(self, event):
        self._let_go = True

    def _pressed(self, event) -> None:
        if not self._in_title(event):
            return
        at, now = event.globalPosition().toPoint(), perf_counter()
        before, place, was_double = self._press
        again = not self._let_go and now - before < 0.2
        if not again:
            double = (not was_double and now - before < QGuiApplication.styleHints().mouseDoubleClickInterval() / 1000
                      and (at - place).manhattanLength() < 10)
            self._press, self._let_go = (now, at, double), False
            if double:
                self.owner.showNormal() if self.owner.isMaximized() else self.owner.showMaximized()
        if not self._press[2] and self.owner.windowHandle() is not None:
            self.owner.windowHandle().startSystemMove()

    def _watch(self) -> None:
        handle = self.owner.windowHandle()
        if handle is not None and handle is not self._handle and hasattr(handle, "safeAreaMarginsChanged"):
            self._handle = handle
            handle.safeAreaMarginsChanged.connect(lambda *_: self.arrange())
            self._tell_system()

    def arrange(self) -> None:
        handle = self.owner.windowHandle()
        top = handle.safeAreaMargins().top() if handle is not None and hasattr(handle, "safeAreaMargins") else 0
        self._top = top
        width, menus = self.width(), self.menus.sizeHint()
        if not self.windows:
            if self.look == "photoshop" and top >= 24:
                self._short(False, 0)
                high = min(top, menus.height())
                self.menus.setGeometry(34, (top - high) // 2, menus.width(), high)
                self._high(top)
                self.update()
                return
            self._short(self.look == "gimp", width - menus.width() - 12)
            extras = min(self.extras.sizeHint().width(), max(200, width - menus.width() - 12)) if self.look == "gimp" else 0
            high = max(menus.height(), 28) if extras else menus.height()
            if extras:
                self.extras.setGeometry(width - 4 - extras, top, extras, high)
            self.menus.setGeometry(0, top, width - extras, high)
            self._high(top + high)
            return
        self.menus.setGeometry(4, top + 1, menus.width(), _ROW - 2)
        self.switches.setGeometry(width - 3 - self.switches.sizeHint().width(), top + 2, self.switches.sizeHint().width(), 22)
        row = top + _ROW
        self.commands.setGeometry(3, row, self.commands.sizeHint().width(), _ROW)
        title = _ICON + QFontMetrics(_font()).horizontalAdvance(self.title) if top else 0
        left = max(self.menus.geometry().right() + 2, self.commands.geometry().right(), title) + 10
        self._short(False, 0)
        extras = min(self.extras.sizeHint().width(), max(200, width - left - _TAB - 40))
        self.extras.setGeometry(width - 4 - extras, row, extras, _ROW)
        room = width - 4 - extras - left - 34
        wanted = self.tabs.count() * _TAB
        self.tabs.setGeometry(left, 0, max(_TAB, min(room, wanted)), row + _ROW - 1)
        self.list.move(self.tabs.geometry().right() + 4, top + 2)
        self._high(row + _ROW)
        self.update()

    def _high(self, height: int) -> None:
        if self.minimumHeight() != height or self.maximumHeight() != height:
            self.setFixedHeight(height)

    def sizeHint(self):
        return QSize(400, self.minimumHeight())

    def paintEvent(self, _event):
        with QPainter(self) as p:
            dark = QGuiApplication.styleHints().colorScheme() != Qt.ColorScheme.Light
            ours = QColor(COLORS["title_bg"])
            title = ours if (ours.lightness() < 128) == dark else QColor("#202020" if dark else "#f3f3f3")
            p.fillRect(QRect(0, 0, self.width(), self._top), title)
            if self._top:
                p.setFont(_font())
                shade = 255 if title.lightness() < 128 else 0
                p.setPen(QColor(shade, shade, shade, 255 if self.isActiveWindow() else 150))
                place = QRect(_ICON, 0, self.width() - _ICON - 150, self._top - 1)
                if self.look == "photoshop":
                    place.setLeft(self.menus.geometry().right() + 12)
                p.drawText(place, Qt.AlignmentFlag.AlignVCenter | (
                    Qt.AlignmentFlag.AlignHCenter if self.look == "photoshop" else Qt.AlignmentFlag.AlignLeft),
                    QFontMetrics(_font()).elidedText(self.title, Qt.TextElideMode.ElideMiddle, max(20, place.width())))
            if not self.windows:
                return
            line = self._top + _ROW - 1
            p.fillRect(QRect(0, self._top, self.width(), _ROW), ours)
            p.fillRect(QRect(0, line, self.width(), self.height() - line), QColor(COLORS["topbar_bg"]))
            box = QRect(3, self._top, self.menus.geometry().right() + 2 - 3, _ROW)
            p.setPen(QColor(COLORS["bar_line"]))
            p.drawLine(0, line, box.left(), line)
            p.drawLine(box.right(), line, self.width(), line)
            p.fillRect(box, QColor(COLORS["topbar_bg"]))
            p.drawLine(box.topLeft(), box.topRight())
            p.drawLine(box.topLeft(), box.bottomLeft())
            p.drawLine(box.topRight(), box.bottomRight())


def _font() -> QFont:
    return font(9)


def short_name(name: str) -> str:
    return QFontMetrics(_font()).elidedText(name, Qt.TextElideMode.ElideMiddle, _NAME)
