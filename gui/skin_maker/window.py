from __future__ import annotations

import base64
import math
import os
from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QByteArray, QEvent, QEventLoop, QPoint, QPointF, QRect, QRectF, QSize, QSizeF, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QKeySequence, QPageLayout, QPainter, QPixmap, QTransform
from PySide6.QtWidgets import (QApplication, QComboBox, QDockWidget, QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QMainWindow, QMenu, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QToolBar, QToolButton,
                               QVBoxLayout, QWidget, QWidgetAction)

from core import names
from core.skin_maker import adding, dds, fast, formats, mod_export, plugins, presets, programs
from core.skin_maker import vehicle as cars
from core.skin_maker.document import Document
from core.skin_maker.filters import FILTERS, Given
from core.skin_maker.layers import COLOR, GroupLayer, PixelLayer, VectorLayer
from core.skin_maker.profiles import PHOTOSHOP, PROFILES
from core.skin_maker.tiles import TILE, image_of, keys_in
from core.skin_maker.work import sharing
from core.user_errors import describe
from gui.confirmation_dialog import ask_choice
from gui.icon_helper import set_window_icon
from gui.skin_maker import dialogs
from gui.skin_maker.canvas import Canvas
from gui.skin_maker.color_icons import look
from gui.skin_maker.colors import ColorPanel, SwatchesPanel, color_popup
from gui.skin_maker.colors_window import ColorsWindow
from gui.skin_maker.commands import EditCommands
from gui.skin_maker.doc_panels import AdjustmentsPanel, ChannelsPanel, PathsPanel, PropertiesPanel
from gui.skin_maker.export_dialog import ExportDialog
from gui.skin_maker.fields import field_for, tool_button
from gui.skin_maker.floating import Floats, PanelTitle
from gui.skin_maker.host_commands import HostCommands
from gui.skin_maker.header import PICTURE, Documents, Header, short_name, take_title_bar, under_title
from gui.skin_maker.kit import COLORS, L, Slider, Store, Task, icon, sound, titled, use_colors, window_style
from gui.skin_maker.layer_commands import ADJUST, LayerCommands
from gui.skin_maker.layers_panel import LayersPanel
from gui.skin_maker.outside_commands import OutsideCommands
from gui.skin_maker.panels import HistoryPanel, OptionsArea, OptionsBar, thumbnail
from gui.skin_maker.panel_commands import PanelCommands
from gui.skin_maker.plugin_window import Plugins, PluginsDialog
from gui.skin_maker.preset_panels import FONTS, BrushSettings, PresetsPanel
from gui.skin_maker.recovery import Recovery
from gui.skin_maker.rulers import Framed
from gui.skin_maker.session import (MIRROR_CAR, MIRROR_HORIZONTAL, MIRROR_OFF, MIRROR_VERTICAL, Cancelled, Session)
from gui.skin_maker.template_commands import TemplateCommands
from gui.skin_maker.toolbox import Toolbox, tool_icon, tool_title
from gui.skin_maker.tools import fit_options, make_tools
from gui.skin_maker.view_commands import ViewCommands
from gui.widgets import notify

_LIVE_MS = 1500
_STATE = 4
_PANELS = ("view3d", "color", "swatches", "layers", "history", "options", "tools")


def _listed(parts: set) -> str:
    words = {"adjust": L("adjustment layers"), "modes": L("some blend modes"), "styles": L("layer styles"), "masks": L("layer masks"),
             "groups": L("groups"), "clip": L("clipping masks"), "text": L("text layers"), "shapes": L("shape layers"), "smart": L("smart objects"),
             "filters": L("layer filters"), "left_out": L("layers that were left out")}
    return ", ".join(text for name, text in words.items() if name in parts)


class _Busy(QFrame):

    def __init__(self, window: QWidget, label: str, cancel: Callable):
        super().__init__(window)
        self.setObjectName("busy")
        self.setStyleSheet("QFrame#busy{background:rgba(0,0,0,110);} "
                           f"QFrame#card{{background:{COLORS['card_bg']};border:1px solid {COLORS['border']};border-radius:12px;}}")
        self.setGeometry(window.rect())
        column = QVBoxLayout(self)
        column.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card = QFrame()
        card.setObjectName("card")
        card.setFixedWidth(340)
        inner = QVBoxLayout(card)
        inner.setContentsMargins(20, 16, 20, 16)
        inner.setSpacing(12)
        inner.addWidget(QLabel(label + "..."))
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 0)
        inner.addWidget(self.bar)
        self.button = QPushButton(L("Cancel"))
        self.button.clicked.connect(cancel)
        inner.addWidget(self.button, 0, Qt.AlignmentFlag.AlignRight)
        column.addWidget(card)
        self.show()
        self.raise_()

    def progress(self, done: float) -> None:
        self.bar.setRange(0, 100)
        self.bar.setValue(round(done * 100))


_SCREENS = ("Standard screen mode", "Full screen mode with menu bar", "Full screen mode")


@sound
class SkinMakerWindow(EditCommands, LayerCommands, ViewCommands, TemplateCommands, HostCommands, OutsideCommands, PanelCommands, QMainWindow):
    def __init__(self, author: str = "", mod_name: str = "", carid: str = "", variant: str = "", store: Optional[Store] = None,
                 mods_folder: str = ""):
        super().__init__()
        fast.use_memory()
        take_title_bar(self)
        self.author, self.mod_name, self.mods_folder = author, mod_name, mods_folder
        self.store = store or Store()
        self.session = Session(self.store, self)
        self.session.run = self.run_blocking
        self.session.command = lambda name, *args, **named: getattr(self, name)(*args, **named)
        self.session.panels = self._edges
        self._take_brushes()
        self.session.message.connect(lambda text, kind: notify(self, text, kind=kind))
        self.documents: list = []
        self._busy: Optional[_Busy] = None
        self._loading = 0
        self._load_task: Optional[Task] = None
        self._export_task: Optional[Task] = None
        self._export_again = False
        self._entries: list = []
        self._car_key: Optional[tuple] = None
        self._last_of: dict = {}
        self._started, self.scene = False, None
        set_window_icon(self)
        self.session.profile = PROFILES.get(self.store.get("workspace", ""), PHOTOSHOP)
        use_colors(self.session.profile.colors, self.session.profile.look)
        self.setStyleSheet(window_style(self.session.profile.windows))
        self.setMinimumSize(1200, 660)
        room = self.screen().availableSize()
        self.resize(max(1200, round(room.width() * 0.85)), max(660, round(room.height() * 0.85)))
        self.setDockOptions(QMainWindow.DockOption.AllowTabbedDocks | QMainWindow.DockOption.AllowNestedDocks
                            | QMainWindow.DockOption.AnimatedDocks)
        make_tools(self.session)
        colors = self.store.get("colors", [])
        if len(colors) == 2 and all(isinstance(c, str) and QColor(c).isValid() for c in colors):
            self.session.first, self.session.second = QColor(colors[0]), QColor(colors[1])

        self.actions: dict = {}
        self.plugins = Plugins(self)
        self.plugins.changed.connect(self._plugins_changed)
        self._make_actions()
        self._make_center()
        self._make_docks()
        self._make_menus()
        self._make_status()
        self._live_timer = QTimer(self)
        self._live_timer.setSingleShot(True)
        self._live_timer.setInterval(_LIVE_MS)
        self._live_timer.timeout.connect(self._save_live)
        self._tab_timer = QTimer(self)
        self._tab_timer.setSingleShot(True)
        self._tab_timer.setInterval(600)
        self._tab_timer.timeout.connect(lambda: self._tab_pictures(True))
        self._cursor_timer = QTimer(self)
        self._cursor_timer.setSingleShot(True)
        self._cursor_timer.setInterval(30)
        self._cursor_timer.timeout.connect(self._show_cursor)
        self.recovery = Recovery(self)
        self.session.tool_changed.connect(self._tool_changed)
        self.session.use_tool("brush")
        self._fill_cars(carid or self.store.get("car", "etk800"), variant if carid else self.store.get("variant", ""))
        self._apply_profile(first=True)
        geometry = self.store.get("geometry", "")
        if geometry:
            self.restoreGeometry(QByteArray.fromBase64(geometry.encode()))
        self._update_actions()

    def _action(self, name: str, text: str, run: Callable, icon_name: str = "", checkable: bool = False) -> QAction:
        action = QAction(text, self)
        action.setProperty("own", text)
        if icon_name:
            action.setProperty("drawn", icon_name)
            action.setIcon(look(self.session.profile, name, icon_name, on=checkable))
        action.setCheckable(checkable)
        if checkable:
            action.toggled.connect(lambda on: None if self._checking else self.session.guarded(run, on))
        else:
            action.triggered.connect(lambda _c=False: self.session.guarded(run))
        self.actions[name] = action
        self.addAction(action)
        return action

    _checking = False

    def _check(self, name: str, on: bool) -> None:
        self._checking = True
        try:
            self.actions[name].setChecked(on)
        finally:
            self._checking = False

    def _make_actions(self) -> None:
        a = self._action
        a("new", L("New..."), self.new, "new")
        a("open", L("Open..."), self.open, "open")
        a("save", L("Save"), self.save, "save")
        a("save_as", L("Save as..."), lambda: self.save(True))
        a("import", L("Import as layer..."), self.import_files, "add")
        a("export", L("Export picture..."), self.export, "export")
        a("print", L("Print..."), self.print_picture, "print")
        a("quick_export", L("Save to mod"), self.quick_export, "live")
        a("export_target", L("Save to another skin..."), lambda: self.quick_export(True))
        a("live_save", L("Save to mod after every change"), self._live_toggled, "live", True)
        for text, speed in dialogs.speeds() if fast.ON else ():
            a(f"speed_{speed}", text, lambda _on, speed=speed: self._set_mod_speed(speed), "", True)
        a("close", L("Close"), lambda: self.close_document(self.tabs.currentIndex()))

        self._edit_actions()
        self._layer_actions()
        self._filter_actions()
        a("plugins", L("Plugins and presets..."), self.manage_plugins, "plugin")
        a("plugins_new", L("New plugin"), lambda: None).setMenu(self.plugins.examples_menu(QMenu(self)))
        a("plugins_add", L("Add plugins and presets..."), lambda: self.plugins.choose(self))
        for kind, name in programs.NAMES.items():
            a(f"edit_{kind}", f"{name}...", lambda k=kind: self.edit_in(k)).setVisible(bool(programs.program(kind)))
        a("plugins_folder", L("Open the plugins folder"), self.plugins.open_folder)
        a("plugins_guide", L("How to make a plugin"), self.plugins.open_guide)
        a("plugins_reload", L("Reload the plugins"), lambda: self.plugins.load(self.plugins._tell_problems))

        self._view_actions()
        self._panel_actions()
        self._template_actions()
        a("toggle_3d", L("Show the 3D view"), lambda: self._toggle_dock("view3d"))
        a("locate", L("Show this spot on the vehicle"), self.locate, "locate")
        a("hide_panels", L("Hide the panels"), self._hide_panels)
        a("hide_docks", L("Hide the panels, but not the tools"), lambda: self._hide_panels(False))
        for mode, label in enumerate(_SCREENS):
            a(f"screen_{mode}", L(label), lambda _on, n=mode: self._set_screen(n), "", True)
        a("screen_next", L("Next screen mode"), lambda: self._set_screen((self._screen + 1) % 3))
        a("screen_gimp", L("Full screen"), lambda _on: self._set_screen(0 if self._screen else 3), "", True)
        self._check("screen_0", True)
        a("panels_reset", L("Reset the panels"), lambda: self._apply_profile(reset=True))
        a("keys", L("Keyboard shortcuts"), self.show_keys)
        self._tool_actions: dict = {}

    def _filter_actions(self) -> None:
        for name in [n for n in self.actions if n.startswith(plugins.PREFIX)]:
            action = self.actions.pop(name)
            self.removeAction(action)
            action.deleteLater()
        for f in FILTERS.values():
            if f.id not in self.actions:
                asks = f.params or f.host is not None and f.host.get("asks", True)
                text = L(f.label) + ("..." if asks else "")
                action = self._action(f.id, text if f.owner is None else Given(text), lambda name=f.id: self.filter(name), "plugin" if f.owner is not None else "")
                if f.host is not None and f.host.get("icon"):
                    picture = QPixmap()
                    if picture.loadFromData(base64.b64decode(f.host["icon"])):
                        action.setIcon(QIcon(picture))
                        action.setProperty("drawn", "")

    def _make_center(self) -> None:
        central = QWidget()
        central.setObjectName("central")
        column = QVBoxLayout(central)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.canvas = Canvas(self.session)
        self.framed = Framed(self.canvas)
        self._take_aids()
        strip = QFrame()
        strip.setObjectName("strip")
        row = QHBoxLayout(strip)
        row.setContentsMargins(6, 3, 8, 3)
        row.setSpacing(6)
        self.tabs = Documents()
        self.tabs.currentChanged.connect(self._tab_changed)
        self.tabs.close_asked.connect(self.close_document)
        row.addWidget(self.tabs, 3)
        extras = QWidget()
        extras.setObjectName("bare")
        self._strip = row
        row.addWidget(extras, 1)
        row = QHBoxLayout(extras)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        self.mirror_box = QComboBox()
        self.mirror_box.setToolTip(L("What is painted appears on the other side too"))
        self.mirror_box.setAccessibleName(L("Mirror"))
        for text, value in ((L("Mirror: off"), MIRROR_OFF), (L("Mirror: other side of the vehicle"), MIRROR_CAR),
                            (L("Mirror: left and right half"), MIRROR_VERTICAL), (L("Mirror: top and bottom half"), MIRROR_HORIZONTAL)):
            self.mirror_box.addItem(icon("mirror"), text, value)
        self.mirror_box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mirror_box.currentIndexChanged.connect(self._mirror_changed)
        self.mirror_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.mirror_box.setMinimumContentsLength(10)
        self.mirror_box.setMaximumWidth(270)
        row.addWidget(self.mirror_box, 1)
        self._icons_beside = []
        for name in ("locate", "toggle_template"):
            button = QToolButton()
            button.setDefaultAction(self.actions[name])
            button.setIconSize(QSize(16, 16))
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self._icons_beside.append(button)
            row.addWidget(button)
        self.template_box = QToolButton()
        self.template_box.setIcon(icon("template"))
        self.template_box.setText(L("UV template"))
        self.template_box.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.template_box.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.template_box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.template_box.setMenu(self._template_menu())
        row.addWidget(self.template_box)
        self.workspace_box = QComboBox()
        self.workspace_box.setToolTip(L("Panels, tools and keys like in another editor"))
        self.workspace_box.setAccessibleName(L("Workspace"))
        for profile in PROFILES.values():
            self.workspace_box.addItem(profile.name, profile.id)
        self.workspace_box.setCurrentIndex(self.workspace_box.findData(self.session.profile.id))
        self.workspace_box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.workspace_box.currentIndexChanged.connect(lambda _i: self.set_workspace(self.workspace_box.currentData()))
        row.addWidget(self.workspace_box)
        self.save_button = QPushButton(L("Save to mod"))
        self.save_button.setObjectName("accent")
        self.save_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.save_button.clicked.connect(self.actions["quick_export"].trigger)
        for button in (self.save_button, self.template_box):
            button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        row.addWidget(self.save_button)
        live = QToolButton()
        live.setDefaultAction(self.actions["live_save"])
        live.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        row.addWidget(live)

        self._extras = extras
        self.header = Header(self, self.tabs, extras, self._strip)
        self.setMenuWidget(self.header)
        self.options_host = QToolBar(L("Tool settings"), self)
        self.options_host.setObjectName("options_bar")
        self.options_host.setMovable(False)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.options_host)
        self._options = [OptionsBar(self.session, False)]
        self._options_area = OptionsArea(self._options[0])
        self.options_host.addWidget(self._options_area)
        self._bar_end = QWidget()
        self._bar_end.setObjectName("bare")
        self._bar_end.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        QHBoxLayout(self._bar_end).setContentsMargins(6, 0, 2, 0)
        self._bar_end_there = self.options_host.addWidget(self._bar_end)
        column.addWidget(strip)
        column.addWidget(self.framed, 1)
        self.foot = QWidget()
        self.foot.setObjectName("foot")
        self.foot.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.foot.setFixedHeight(26)
        QHBoxLayout(self.foot).setContentsMargins(0, 1, 8, 1)
        column.addWidget(self.foot)
        self.setCentralWidget(central)
        self.canvas.moved.connect(self._pointer_moved)
        self.canvas.zoomed.connect(self._show_zoom)
        self.canvas.menu_asked.connect(self._canvas_menu)

    def _canvas_menu(self, at: QPointF) -> None:
        menu, tool = QMenu(self), self.session.tool
        if hasattr(tool, "stroke"):
            host = QWidget()
            host.setObjectName("bare")
            column = QVBoxLayout(host)
            column.setContentsMargins(12, 6, 12, 6)
            for setting in tool.shown:
                if setting.key in ("size", "hardness", "opacity"):
                    column.addWidget(field_for(setting, tool.value(setting.key),
                                               lambda value, key=setting.key: self.session.set_option(tool.name, key, value), True))
            action = QWidgetAction(menu)
            action.setDefaultWidget(host)
            menu.addAction(action)
            menu.addSeparator()
        document = self.session.document
        if tool.name == "move":
            for layer in self._layers_at(self.canvas.to_picture(at)):
                action = menu.addAction(layer.name, lambda one=layer: self._choose_layer(one))
                action.setCheckable(True)
                action.setChecked(layer is document.active)
            menu.addSeparator()
        chosen = document.selection is not None
        for name in ("cut", "copy", "paste", None, "transform", "flip_h", "flip_v", None,
                     *(("deselect", "select_invert", "feather", None, "layer_via_copy", "layer_via_cut", "transform_selection", "fill", "stroke")
                       if chosen else ("select_all", "reselect", "select_layer")), None, "locate"):
            if name is None:
                menu.addSeparator()
            else:
                menu.addAction(self.actions[name])
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(self.canvas.mapToGlobal(at).toPoint())

    def _layers_at(self, at: QPointF) -> list:
        x, y = math.floor(at.x()), math.floor(at.y())
        document = self.session.document
        if not document.rect.contains(x, y):
            return []
        out = []
        for layer in reversed(document.layers()):
            above, seen = layer, True
            while above is not None and seen:
                seen, above = above.visible, above.parent
            if seen and layer.kind in ("pixels", "vector"):
                texels = layer.tile((x // TILE, y // TILE), 0)
                if texels is not None and texels[y % TILE, x % TILE, 3]:
                    out.append(layer)
        return out[:20]

    def _choose_layer(self, layer) -> None:
        self.session.settle()
        self.session.document.active = layer
        self.session.document.layers_changed.emit()

    def _dock(self, name: str, title: str, widget: QWidget) -> QDockWidget:
        dock = QDockWidget(title, self)
        dock.setObjectName(name)
        under_title(dock)
        dock.topLevelChanged.connect(lambda _on: under_title(dock))
        self._fill_dock(dock, widget)
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable | QDockWidget.DockWidgetFeature.DockWidgetFloatable
                         | QDockWidget.DockWidgetFeature.DockWidgetClosable)
        dock.setTitleBarWidget(PanelTitle(dock))
        self.docks[name] = dock
        return dock

    @staticmethod
    def _fill_dock(dock: QDockWidget, widget: QWidget) -> None:
        widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        dock.setWidget(widget)

    def _make_docks(self) -> None:
        self.docks: dict = {}
        self.viewport = self._new_view()
        self._dock("view3d", L("Vehicle"), self._car_panel())
        self._dock("color", L("Color"), QWidget())
        self._dock("swatches", L("Swatches"), SwatchesPanel(self.session))
        self.layers = LayersPanel(self.session, self.actions)
        self._dock("layers", L("Layers"), self.layers)
        self.history = HistoryPanel(self.session, self.actions)
        self._dock("history", L("History"), self.history)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self._options.append(OptionsBar(self.session, True))
        scroll.setWidget(self._options[1])
        host = QWidget()
        inside = QVBoxLayout(host)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.setSpacing(0)
        inside.addWidget(scroll, 1)
        self.options_foot = QWidget()
        row = QHBoxLayout(self.options_foot)
        row.setContentsMargins(6, 2, 6, 2)
        row.addStretch(1)
        row.addWidget(tool_button("reset", L("The settings of the tool as in the beginning"), lambda _c=False: self._options[1].reset(), size=16))
        inside.addWidget(self.options_foot)
        self._dock("options", L("Tool settings"), host)
        self._dock("tools", L("Tools"), QWidget())
        for name, title in ((presets.BRUSHES, L("Brushes")), (presets.PATTERNS, L("Patterns")), (presets.GRADIENTS, L("Gradients")),
                            (presets.STYLES, L("Styles")), (presets.SHAPES, L("Shapes")), (FONTS, L("Fonts"))):
            self._dock(name, title, PresetsPanel(name, self.session))
        self._dock("brush_settings", L("Brush settings"), BrushSettings(self.session))
        self._dock("channels", L("Channels"), ChannelsPanel(self.session))
        self._dock("paths", L("Paths"), PathsPanel(self.session))
        self._dock("properties", L("Properties"), PropertiesPanel(self.session, self.actions))
        self._dock("adjustments", L("Adjustments"), AdjustmentsPanel(self.session, self.actions))
        self.floats = Floats(self, self.docks, self.canvas)
        self.canvas.covered = self.floats.covered
        central = self.centralWidget()
        central.toast_area = lambda: central.rect().adjusted(0, 0, -self.floats.covered()[1], 0)
        self.toolbox = QToolBar(L("Tools"), self)
        self.toolbox.setObjectName("toolbox")
        self.toolbox.setMovable(True)
        self.addToolBar(Qt.ToolBarArea.LeftToolBarArea, self.toolbox)

    def _new_view(self, web: bool = False) -> QWidget:
        view = None
        if not web:
            try:
                from gui.skin_maker.car_view import CarView, usable
                view = CarView() if usable() else None
            except Exception as e:
                print(f"[WARNING] skin_maker: the 3D view is a web page: {type(e).__name__}: {e}")
        if view is None:
            from gui.skin_maker.viewport3d import Viewport3D
            view = Viewport3D()
        else:
            view.failed.connect(self._view_failed, Qt.ConnectionType.QueuedConnection)
        view.detail = self._detail_most(view) or 16384
        view.picked.connect(self._picked_3d)
        view.hovered.connect(self._hovered_3d)
        view.located.connect(self._located_3d)
        view.loaded.connect(self._car_shown)
        return view

    def _view_failed(self, _why: str) -> None:
        old = self.viewport
        if old.in_browser:
            return
        self.viewport = view = self._new_view(True)
        old.parentWidget().layout().replaceWidget(old, view)
        old.stop()
        old.hide()
        old.deleteLater()
        view.show()
        if self._started:
            view.start()
        for name, value in (("plain", self.plain_button.isChecked()), ("showPaint", self.paint_show.isChecked()),
                            ("picking", self.session.tool.name == "picker")):
            view.set_option(name, value)
        if self.scene is not None:
            view.set_scene(self.scene)
            self._assign_documents()
            self._show_paints()

    def _car_panel(self) -> QWidget:
        host = QWidget()
        column = QVBoxLayout(host)
        column.setContentsMargins(8, 8, 8, 8)
        column.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.car_box, self.body_box, self.config_box, self.slot_box = QComboBox(), QComboBox(), QComboBox(), QComboBox()
        for box, name in ((self.car_box, L("Vehicle")), (self.body_box, L("Body")), (self.config_box, L("Configuration")),
                          (self.slot_box, L("Texture"))):
            box.setAccessibleName(name)
            box.setToolTip(name)
            box.setMaxVisibleItems(24)
            box.setMinimumContentsLength(8)
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            box.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        row.addWidget(self.car_box, 3)
        row.addWidget(self.body_box, 2)
        column.addLayout(row)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(self.config_box, 3)
        row.addWidget(self.slot_box, 2)
        column.addLayout(row)
        self.slot_box.addItem(L("Vehicle texture"), cars.MAIN)
        self.slot_box.addItem(L("Second texture (box, body)"), cars.SECOND)
        self.slot_box.hide()
        self.car_box.currentIndexChanged.connect(self._car_chosen)
        self.body_box.currentIndexChanged.connect(self._body_chosen)
        self.config_box.currentIndexChanged.connect(self._config_chosen)
        self.slot_box.currentIndexChanged.connect(self._slot_chosen)
        column.addWidget(self.viewport, 1)
        row = QHBoxLayout()
        row.setSpacing(2)
        for name, text in (("corner", L("Corner")), ("front", L("Front")), ("back", L("Back")), ("left", L("Left")),
                           ("right", L("Right")), ("top", L("Top"))):
            button = QToolButton()
            button.setText(text)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda _c=False, n=name: self.viewport.set_view(n))
            row.addWidget(button)
        row.addStretch(1)
        self.plain_button = tool_button("template", L("Without light: the exact colors"), checkable=True, size=16)
        self.plain_button.toggled.connect(lambda on: self.viewport.set_option("plain", on))
        row.addWidget(self.plain_button)
        self.detail_box = QComboBox()
        self.detail_box.setToolTip(L("Size of the skin on the vehicle. Smaller is faster."))
        self.detail_box.setAccessibleName(L("Detail on the vehicle"))
        self.detail_box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.detail_box.currentIndexChanged.connect(self._detail_chosen)
        row.addWidget(self.detail_box)
        column.addLayout(row)
        self.paint_row = QWidget()
        row = QHBoxLayout(self.paint_row)
        row.setContentsMargins(0, 0, 0, 0)
        self.paint_show = QToolButton()
        self.paint_show.setText(L("Vehicle paints"))
        self.paint_show.setToolTip(L("Show the skin with or without the vehicle’s paints"))
        self.paint_show.setCheckable(True)
        self.paint_show.setChecked(True)
        self.paint_show.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.paint_show.toggled.connect(lambda on: self.viewport.set_option("showPaint", on))
        row.addWidget(self.paint_show)
        self.paint_buttons = []
        for i in range(3):
            button = QPushButton(str(i + 1))
            button.setFixedSize(34, 24)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setToolTip(L("Paint {number}: click to give it the first color", number=i + 1))
            button.clicked.connect(lambda _c=False, n=i: self._set_paint(n))
            self.paint_buttons.append(button)
            row.addWidget(button)
        row.addStretch(1)
        self.paint_row.hide()
        column.addWidget(self.paint_row)
        self.paints: list = []
        return host

    def _make_menus(self) -> None:
        self._recent = QMenu(L("Open recent"), self)
        self._recent.aboutToShow.connect(self._fill_recent)
        self._menus: list = []
        self._space_actions = {}
        self._space_group = QActionGroup(self)
        for profile in PROFILES.values():
            action = self._space_actions[profile.id] = QAction(profile.name, self)
            action.setCheckable(True)
            action.triggered.connect(lambda _c=False, name=profile.id: self.set_workspace(name))
            self._space_group.addAction(action)
        for name, dock in self.docks.items():
            self.actions[f"panel_{name}"] = dock.toggleViewAction()
            dock.toggleViewAction().triggered.connect(lambda on, n=name: self._give_place(n) if on else None)

    def menuBar(self):
        return self.header.menus

    def menu_letters(self) -> set:
        return {text[text.index("&") + 1].casefold() for text in (a.text().replace("&&", "") for a in self.menuBar().actions()) if "&" in text}

    def _fill_menus(self) -> None:
        bar, profile = self.menuBar(), self.session.profile
        bar.clear()
        bar.set_look(profile.windows)
        for menu in self._menus:
            menu.deleteLater()
        self._menus, self._submenus = [], {}
        for name, action in self.actions.items():
            if action.property("own"):
                action.setText(self._named(name))
        named = set()

        def collect(entries):
            for entry in entries:
                collect(entry[1:]) if isinstance(entry, tuple) else named.add(entry)
        collect((*profile.menus, *profile.gear))
        self._unplaced = [f for f in FILTERS.values() if f.id not in named and f.owner is None]
        for title, *entries in profile.menus:
            menu = self._menu(titled(L(title)), entries)
            if not menu.isEmpty():
                bar.add(menu)

    def _menu(self, title: str, entries) -> QMenu:
        menu = QMenu(title, self)
        self._menus.append(menu)
        for entry in entries:
            if entry is None:
                menu.addSeparator()
            elif isinstance(entry, tuple):
                part = self._menu(titled(L(entry[0])), entry[1:])
                if not part.isEmpty():
                    menu.addMenu(part)
                    for name in (entry[0], L(entry[0])):
                        self._submenus[(title, name.casefold().rstrip("s"))] = part
            elif entry == "*tools":
                for part in self.session.profile.toolbox:
                    for group in part:
                        for name in (group,) if isinstance(group, str) else group:
                            if name in self.session.tools:
                                action = menu.addAction(tool_icon(name, self.session.profile), tool_title(self.session, name),
                                                        lambda n=name: self._use_tool(n))
                                key = self.session.profile.tool_key(name)
                                if key:
                                    action.setText(f"{action.text()}\t{key}")
            elif entry == "*recent":
                menu.addMenu(self._recent)
            elif entry == "*panels":
                menu.addActions([dock.toggleViewAction() for dock in self.docks.values()])
            elif entry == "*workspaces":
                menu.addActions(list(self._space_actions.values()))
            elif entry == "*adjustment_layers":
                menu.addActions([self.actions[ADJUST + f.id] for f in FILTERS.values() if ADJUST + f.id in self.actions])
            elif entry in ("*adjustments", "*effects"):
                self._add_filters(menu, title, "adjust" if entry == "*adjustments" else "effect")
            elif entry in self.actions:
                menu.addAction(self.actions[entry])
        return menu

    def _add_filters(self, menu: QMenu, title: str, group: str) -> None:
        rest = [self.actions[f.id] for f in self._unplaced if f.group == group]
        if rest:
            menu.addSeparator()
            (menu if group == "adjust" else menu.addMenu(L("More"))).addActions(rest)
        first = True
        for f in FILTERS.values():
            if f.owner is None or f.group != group:
                continue
            name = L(f.menu[1:]) if f.menu.startswith("*") else f.menu
            key = (title, name.casefold().rstrip("s"))
            if not f.menu:
                if first:
                    menu.addSeparator()
                    first = False
                menu.addAction(self.actions[f.id])
                continue
            if key not in self._submenus:
                self._submenus[key] = menu.addMenu(name.replace("&", "&&"))
                self._submenus[key].setProperty("plugins", True)
            part = self._submenus[key]
            if part.actions() and part.actions()[-1].text() and not part.property("plugins"):
                part.addSeparator()
            part.setProperty("plugins", True)
            part.addAction(self.actions[f.id])

    def _plugins_changed(self) -> None:
        self._filter_actions()
        self._fill_menus()
        self._fill_header()
        self._update_actions()

    def show_panel(self, name: str) -> None:
        if name in _PANELS or name in self.session.profile.panels:
            self.docks[name].show()
            self._give_place(name)
            self.docks[name].raise_()

    def _give_place(self, name: str) -> None:
        profile, dock = self.session.profile, self.docks[name]
        opened = self.store.get("opened_panels", {})
        if name not in profile.panels or name in opened.get(profile.id, []) or any(
                name in group for groups in profile.docks.values() for group in groups):
            return
        self.store.set("opened_panels", {**opened, profile.id: [*opened.get(profile.id, []), name]})
        beside = self.docks["brushes"] if profile.look == "gimp" else next(
            (self.docks[n] for n in ("brushes", "brush_settings", "styles", "shapes") if n != name and self.docks[n].isFloating()
             and self.docks[n].isVisible()), None)
        if beside is not None and beside.isVisible() and not beside.isFloating():
            self.tabifyDockWidget(beside, dock)
            QTimer.singleShot(0, dock, dock.raise_)
            return
        size = QSize(290, 430 if name == "brush_settings" else 330)
        edge = self.canvas.mapToGlobal(self.canvas.rect().topRight())
        at = QPoint(edge.x() - size.width() - 12, edge.y() + 12) if beside is None else beside.pos() + QPoint(-size.width() - 12, 0)
        dock.setFloating(True)
        dock.setGeometry(QRect(QPoint(max(at.x(), self.mapToGlobal(QPoint(8, 0)).x()), at.y()), size))
        dock.show()

    def presets_changed(self, counts: dict) -> None:
        self.session.presets_changed.emit()

    def manage_plugins(self) -> None:
        self.session.settle()
        PluginsDialog(self, self.plugins).exec()

    def _make_status(self) -> None:
        bar = self.statusBar()
        bar.setSizeGripEnabled(False)
        self.hint_icon, self.hint_label, self.part_label = QLabel(), QLabel(), QLabel()
        self.hint_icon.setContentsMargins(6, 0, 2, 0)
        bar.addWidget(self.hint_icon)
        self.spot_label, self.size_label, self.zoom_label = QLabel(), QLabel(), QLabel()
        bar.addWidget(self.hint_label, 1)
        for label in (self.part_label, self.spot_label, self.size_label, self.zoom_label):
            label.setObjectName("dim")
            label.setContentsMargins(8, 0, 8, 0)
            bar.addPermanentWidget(label)
        self.spot_label.setMinimumWidth(100)
        self.zoom_slider = Slider()
        self.zoom_slider.setRange(0, 1300)
        self.zoom_slider.setFixedWidth(110)
        self.zoom_slider.setAccessibleName(L("Zoom"))
        self.zoom_slider.valueChanged.connect(lambda v: self.canvas.zoom_to(2 ** (v / 100 - 7)))
        for item in ("zoom_fit", "zoom_out", self.zoom_slider, "zoom_in"):
            if isinstance(item, str):
                button = QToolButton()
                button.setDefaultAction(self.actions[item])
                button.setIconSize(QSize(15, 15))
                button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                item = button
            bar.addPermanentWidget(item)
        self.session.hint.connect(self.hint_label.setText)
        self.session.hint.connect(self.hint_label.setToolTip)
        self.zoom_box = QComboBox()
        self.zoom_box.setEditable(True)
        self.zoom_box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.zoom_box.addItems([f"{part:g}%" for part in (1600, 800, 400, 200, 100, 66.7, 50, 33.3, 25, 16.7, 12.5, 6.25)])
        self.zoom_box.setCompleter(None)
        self.zoom_box.setAccessibleName(L("Zoom"))
        self.zoom_box.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.zoom_box.activated.connect(lambda _i: self._zoom_typed())
        self.zoom_box.lineEdit().returnPressed.connect(self._zoom_typed)

    def _zoom_typed(self) -> None:
        try:
            part = float(self.zoom_box.currentText().replace(",", ".").rstrip("% "))
        except ValueError:
            part = 0
        if part > 0 and self.session.document is not None:
            self.canvas.zoom_to(min(128, max(1 / 256, part / 100 / self.canvas.devicePixelRatioF())))
        self._show_zoom()
        self.canvas.setFocus()

    def _fill_foot(self) -> None:
        look, bar, row = self.session.profile.look, self.statusBar(), self.foot.layout()
        bar.setVisible(not look)
        self.foot.setFixedHeight(32 if look == "gimp" else 26)
        self.foot.setVisible(bool(look))
        labels = (self.hint_icon, self.hint_label, self.part_label, self.spot_label, self.size_label, self.zoom_label)
        while row.count():
            row.takeAt(0)
        if not look:
            if self.hint_label.parentWidget() is self.foot:
                bar.insertWidget(0, self.hint_icon)
                bar.insertWidget(1, self.hint_label, 1)
                for i, label in enumerate(labels[2:], 2):
                    bar.insertPermanentWidget(i, label)
                for label in labels:
                    label.show()
            self.zoom_box.setParent(None)
            return
        if self.hint_label.parentWidget() is not self.foot:
            for label in labels:
                bar.removeWidget(label)
        self.zoom_box.setFixedWidth(64 if look == "photoshop" else 84)
        order = ((self.zoom_box, self.size_label, self.hint_label, self.part_label, self.spot_label) if look == "photoshop" else
                 (self.spot_label, self.zoom_box, self.size_label, self.hint_label, self.part_label))
        for widget in order:
            row.addWidget(widget, int(widget is self.hint_label))
            widget.show()
        for label in (self.hint_icon, self.zoom_label):
            label.setParent(self.foot)
            label.hide()

    def _name_tabs(self) -> None:
        look = self.session.profile.look
        for i, document in enumerate(self.documents):
            if look and look != "gimp" and document is self.session.document:
                zoom, layer = f"{100 * self.canvas.scale * self.canvas.devicePixelRatioF():.4g}", document.active
                document.tab_name = f"{document.name} @ {zoom}% ({layer.name + ', ' if layer is not None else ''}RGB/{document.bits})"
            text = "" if look == "gimp" else None if look != "photoshop" else (
                getattr(document, "tab_name", document.name) + (" *" if document.modified else ""))
            self.tabs.name(i, document.name, document.modified, text)

    def set_workspace(self, name: str) -> None:
        if name == self.session.profile.id or name not in PROFILES:
            return
        self.session.settle()
        self._keep_layout()
        ours = QApplication.activeWindow()
        ours = ours is self or ours in self.docks.values()
        self.session.profile = PROFILES[name]
        self.store.set("workspace", name)
        self._apply_profile()
        if ours:
            self.activateWindow()

    def _keep_layout(self) -> None:
        self._set_screen(0)
        if getattr(self, "_panels_hidden", None):
            self._hide_panels()
        layouts = dict(self.store.get("layouts", {}))
        layouts[self.session.profile.id] = bytes(self.saveState(_STATE + self.session.profile.layout).toBase64()).decode()
        self.store.set("layouts", layouts)
        self.store.set("rulers", {**self.store.get("rulers", {}), self.session.profile.id: self.canvas.aids.rulers})
        self.store.set("snaps", {**self.store.get("snaps", {}), self.session.profile.id: self.floats.kept()})

    def _apply_profile(self, first: bool = False, reset: bool = False) -> None:
        profile = self.session.profile
        self._set_screen(0)
        self._panels_hidden = None
        self.workspace_box.blockSignals(True)
        self.workspace_box.setCurrentIndex(self.workspace_box.findData(profile.id))
        self.workspace_box.blockSignals(False)
        for name, action in self._space_actions.items():
            action.setChecked(name == profile.id)
        use_colors(profile.colors, profile.look)
        self.setStyleSheet(window_style(profile.windows))
        self.tabs.setIconSize(PICTURE if profile.look == "gimp" else QSize(16, 16))
        fit_options(self.session)
        for bar in self._options:
            bar.rebuild()
        for name, action in self.actions.items():
            if action.property("drawn"):
                action.setIcon(look(profile, name, action.property("drawn"), on=action.isCheckable()))
        for name, dock in self.docks.items():
            dock.toggleViewAction().setIcon(look(profile, name, {"view3d": "car", "color": "palette", "swatches": "bucket",
                                                                 "options": "tools", "shapes": "shape_custom"}.get(name, name), on=True))
            dock.toggleViewAction().setVisible(name in _PANELS or name in profile.panels)
        self.docks["color"].setWindowTitle(L("Colors") if profile.windows else L("Color"))
        self._fill_menus()
        for name, action in self.actions.items():
            action.setShortcuts([QKeySequence(key) for key in profile.keys(name)])
        for action in self._tool_actions.values():
            self.removeAction(action)
            action.deleteLater()
        self._tool_actions = {}
        for key, tools in profile.tools.items():
            tools = tuple(t for t in tools if t in self.session.tools)
            steps = {key: 0 if profile.shift_cycles else 1}
            if len(tools) > 1 and not key.startswith("Shift+") and f"Shift+{key}" not in profile.tools:
                steps[f"Shift+{key}"] = 1 if profile.shift_cycles else -1
            for keys, step in steps.items() if tools else ():
                action = QAction(self)
                action.setShortcut(QKeySequence(keys))
                action.triggered.connect(lambda _c=False, group=tools, by=step: self._tool_key(group, by))
                self.addAction(action)
                self._tool_actions[keys] = action
        self._fill_toolbox()
        self._fill_colors()
        self.layers.set_look()
        self.history.set_look()
        for name in profile.panels:
            self.docks[name].widget().set_look()
        self.options_host.setVisible(profile.options == "top")
        self._options_area.set_look(profile.strip)
        self.options_foot.setVisible(profile.look == "gimp")
        self._fill_header()
        self._fill_foot()
        self._show_title()
        self._name_tabs()
        self._show_zoom()
        self._show_size()
        rulers = self.store.get("rulers", {}).get(profile.id)
        if rulers is None:
            rulers = True if profile.rulers else None if first else any(
                on for name, on in self.store.get("rulers", {}).items() if name in PROFILES and not PROFILES[name].rulers)
        if isinstance(rulers, bool) and rulers != self.canvas.aids.rulers:
            self._aid("rulers", rulers)
            self._show_aids()
        self.canvas.backdrop = QColor(profile.backdrop or COLORS["app_bg"])
        self._tab_pictures(True)
        areas = {"left": Qt.DockWidgetArea.LeftDockWidgetArea, "right": Qt.DockWidgetArea.RightDockWidgetArea}
        for dock in self.docks.values():
            dock.setFloating(False)
            self.removeDockWidget(dock)
        self.removeToolBar(self.toolbox)
        self.addToolBar(Qt.ToolBarArea.LeftToolBarArea, self.toolbox)
        in_panel = self._tools_in_panel()
        self.toolbox.setVisible(not in_panel)
        self.docks["tools"].toggleViewAction().setVisible(in_panel)
        placed = []
        for side, groups in profile.docks.items():
            above = None
            for group in groups:
                front = self.docks[group[0]]
                if above is None:
                    self.addDockWidget(areas[side], front)
                else:
                    self.splitDockWidget(above, front, Qt.Orientation.Vertical)
                above = front
            for group in groups:
                front = self.docks[group[0]]
                for name in group[1:]:
                    self.tabifyDockWidget(front, self.docks[name])
                for name in group:
                    self.docks[name].show()
                    placed.append(name)
                front.raise_()
        for name, dock in self.docks.items():
            if name not in placed:
                self.addDockWidget(areas["right"], dock)
                dock.hide()
        self.floats.set_look(profile.windows, profile.floating)
        self._layout_reset = reset
        if reset:
            self.store.set("opened_panels", {k: v for k, v in self.store.get("opened_panels", {}).items() if k != profile.id})
        if self.isVisible() or not profile.floating:
            self._restore_layout()
        if not first:
            self._tool_changed()
            self.canvas.update_cursor()

    def _restore_layout(self) -> None:
        profile = self.session.profile
        state = self.store.get("layouts", {}).get(profile.id)
        if isinstance(state, str) and not self._layout_reset and self.restoreState(
                QByteArray.fromBase64(state.encode()), _STATE + profile.layout):
            QTimer.singleShot(0, self, lambda: self._placed(profile, True))
        else:
            QTimer.singleShot(0, self, lambda: self._placed(profile, False))
        self.options_host.setVisible(profile.options == "top")

    def _placed(self, profile, restored: bool) -> None:
        if profile is not self.session.profile:
            return
        if restored:
            for name, dock in self.docks.items():
                if name not in _PANELS and name not in profile.panels:
                    dock.hide()
            self._size_colors()
            self.floats.restored(profile.floating, self.store.get("snaps", {}).get(profile.id, {}))
        else:
            self._size_docks(profile)
            QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
            self.floats.place(profile.floating)
        if self.canvas._fitted:
            self.canvas.fit()

    def _color_widened(self, wide: bool) -> None:
        dock = self.docks["color"]
        if not dock.isFloating():
            return
        place = dock.geometry()
        leftwards = place.center().x() > self.canvas.mapToGlobal(self.canvas.rect().center()).x()
        QTimer.singleShot(0, dock, lambda: self._size_colors(place, leftwards))

    def _size_colors(self, place: Optional[QRect] = None, leftwards: bool = False) -> None:
        dock = self.docks["color"]
        if not dock.isFloating() or not isinstance(self.colors, ColorsWindow):
            return
        place, size = QRect(place or dock.geometry()), self.colors.sizes()
        if leftwards:
            place.setLeft(place.right() - size.width() + 1)
        else:
            place.setWidth(size.width())
        place.setHeight(size.height() + dock.titleBarWidget().sizeHint().height())
        self.colors.layout().activate()
        dock.layout().invalidate()
        dock.layout().activate()
        dock.setGeometry(place)

    def _fill_header(self) -> None:
        profile, switches = self.session.profile, []
        if profile.windows:
            gear = self._menu(L("Settings"), profile.gear)
            gear.setIcon(look(profile, "settings"))
            help_ = self._menu(L("Help"), ("keys", "plugins_guide"))
            help_.setIcon(look(profile, "help"))
            switches = [*(self.docks[name].toggleViewAction() for name in ("tools", "history", "layers", "color", "view3d")), None, gear, help_]
        self._extras.setObjectName("beside" if profile.windows else "bare")
        self._extras.layout().setSpacing(4 if profile.windows else 6)
        self._extras.setStyleSheet("")
        at_end = profile.look == "photoshop"
        if at_end:
            self._strip.removeWidget(self._extras)
            self._bar_end.layout().addWidget(self._extras)
        self._bar_end_there.setVisible(at_end)
        for button in self._icons_beside:
            button.setVisible(profile.windows)
        self.header.set_look(profile.windows, [name and self.actions[name] for name in profile.commands], switches)

    def _tab_pictures(self, now: bool = False) -> None:
        if not self.session.profile.thumbnails:
            return
        if not now:
            if not self._tab_timer.isActive():
                self._tab_timer.start()
            return
        for i, document in enumerate(self.documents):
            level = document.levels
            size = QSize(document.width, document.height).scaled(PICTURE, Qt.AspectRatioMode.KeepAspectRatio).expandedTo(QSize(3, 3))
            made = thumbnail(document.tile((0, 0), level), max(1, document.width >> level), max(1, document.height >> level), size, True)
            with QPainter(made) as p:
                p.scale(made.width() / size.width(), made.height() / size.height())
                p.setPen(QColor(200, 200, 200, 150))
                p.drawRect(0, 0, size.width() - 1, size.height() - 1)
            made.setDevicePixelRatio(made.width() / size.width())
            self.tabs.setTabIcon(i, QIcon(made))

    def _size_docks(self, profile) -> None:
        for side, groups in profile.docks.items():
            fronts = [self.docks[g[0]] for g in groups]
            self.resizeDocks(fronts, [profile.widths.get(side, 320)] * len(fronts), Qt.Orientation.Horizontal)
            shares = [4 if g[0] in ("view3d", "layers", "options") else 2 if profile.look else 3 for g in groups]
            if groups[0][0] == "tools":
                shares = [0.2 * sum(shares[1:]), *shares[1:]]
            height = self.height()
            self.resizeDocks(fronts, [round(height * s / sum(shares)) for s in shares], Qt.Orientation.Vertical)

    def _tools_in_panel(self) -> bool:
        profile = self.session.profile
        return any(entry[0] == "tools" for entry in profile.floating) or any("tools" in g for groups in profile.docks.values() for g in groups)

    def _fill_toolbox(self) -> None:
        _emptied(self.toolbox)
        host = self._tools = Toolbox(self.session, self.actions, self._use_tool, self._pick_color)
        if self._tools_in_panel():
            old = self.docks["tools"].widget()
            self._fill_dock(self.docks["tools"], host)
            old.deleteLater()
        else:
            self.toolbox.addWidget(host)

    def _fill_colors(self) -> None:
        kind = ColorsWindow if self.session.profile.windows else ColorPanel
        old = self.docks["color"].widget()
        self.colors = kind(self.session)
        if kind is ColorsWindow:
            self.colors.widened.connect(self._color_widened)
        self._fill_dock(self.docks["color"], self.colors)
        old.deleteLater()

    def _pick_color(self, which: str, at) -> None:
        session = self.session
        first = which == "first"
        color_popup(self, at, session.first if first else session.second, session.set_first if first else session.set_second)

    def _use_tool(self, name: str) -> None:
        self.session.guarded(self.session.use_tool, name)
        self._tools.show_tool(self.session.tool.name)
        self.canvas.setFocus()

    def _tool_key(self, group: tuple, step: int) -> None:
        now = self.session.tool.name
        if now in group:
            self._use_tool(group[(group.index(now) + step) % len(group)])
        else:
            self._use_tool(self._last_of.get(group, group[0]))

    def _tool_changed(self) -> None:
        tool = self.session.tool
        for group in self.session.profile.tools.values():
            if tool.name in group:
                self._last_of[group] = tool.name
        if hasattr(self, "_tools"):
            self._tools.show_tool(tool.name)
        self.hint_icon.setPixmap(tool_icon(tool.name, self.session.profile).pixmap(QSize(18, 18)))
        key = getattr(self.session.profile.mouse, "source", "ctrl").capitalize()
        text = tool.open_help if self.session.profile.open_steps and tool.open_help else tool.help
        self.hint_label.setText(L(text, hold=key) if "{hold}" in text else L(text))
        self.hint_label.setToolTip(self.hint_label.text())
        self.viewport.set_option("picking", tool.name == "picker")

    def _toggle_dock(self, name: str) -> None:
        dock = self.docks[name]
        dock.setVisible(not dock.isVisible())
        if dock.isVisible():
            dock.raise_()

    def _hide_panels(self, tools: bool = True) -> None:
        if self._panels_hidden:
            for widget in self._panels_hidden:
                widget.show()
            self._panels_hidden = None
        else:
            bars = (self.toolbox, *((self.options_host,) if self.session.profile.look == "photoshop" else ())) if tools else ()
            self._panels_hidden = [w for w in (*self.docks.values(), *bars) if w.isVisible()]
            for widget in self._panels_hidden:
                widget.hide()

    _screen, _hid_for_screen, _screen_changes = 0, False, False

    def _set_screen(self, mode: int) -> None:
        before, self._screen = self._screen, mode
        if mode != before:
            look, alone = self.session.profile.look, mode == 2
            if not before:
                self._window_before = self.windowState() & ~Qt.WindowState.WindowMinimized, self.normalGeometry()
            if alone and not self._panels_hidden:
                self._hide_panels()
                self._hid_for_screen = True
            elif not alone and self._hid_for_screen:
                if self._panels_hidden:
                    self._hide_panels()
                self._hid_for_screen = False
            bare = mode > 1
            self.header.setVisible(not bare)
            self._strip.parentWidget().setVisible(not alone and not self.session.profile.windows)
            self.foot.setVisible(bool(look) and not bare)
            self.statusBar().setVisible(not look and not bare)
            self.framed.show_rulers(self.canvas.aids.rulers and not bare)
            self.canvas.backdrop = QColor("black" if alone else self.session.profile.backdrop or COLORS["app_bg"])
            handle, own_title = self.windowHandle(), getattr(Qt.WindowType, "ExpandedClientAreaHint", Qt.WindowType.Widget)
            self._screen_changes = True
            if mode:
                if handle is not None and not before:
                    handle.setFlags(handle.flags() & ~own_title)
                self.showFullScreen()
            else:
                state = self._window_before[0] if self.isFullScreen() else self.windowState()
                self.setWindowState(Qt.WindowState.WindowNoState)
                if handle is not None:
                    handle.setFlags(self.windowFlags())
                if state & Qt.WindowState.WindowMaximized:
                    self.setGeometry(self._window_before[1])
                    self.setWindowState(state)
            self._screen_changes = False
            if bare:
                notify(self, L("Press {shortcut} or Esc to leave the full screen.", shortcut="F" if alone else "F11"), kind="info")
        for name, on in ((f"screen_{n}", n == mode) for n in range(3)):
            self._check(name, on)
        self._check("screen_gimp", mode == 3)

    def show_keys(self) -> None:
        profile, rows = self.session.profile, []
        for key, tools in profile.tools.items():
            there = [tool_title(self.session, t) for t in tools if t in self.session.tools]
            if there:
                rows.append((", ".join(there), key))
        for name, action in self.actions.items():
            keys = profile.keys(name)
            if keys:
                rows.append((action.text().rstrip("."), ", ".join(QKeySequence(k).toString(QKeySequence.SequenceFormat.NativeText)
                                                                  for k in keys)))
        dialogs.KeysDialog(self, L("Keyboard shortcuts: {name}", name=profile.name), rows).exec()

    def _fill_cars(self, carid: str, variant: str) -> None:
        from gui.state import state
        names = {**(state.vehicle_ids or {}), **(state.added_vehicles or {})}
        self.car_box.blockSignals(True)
        for key, name in sorted(names.items(), key=lambda item: str(item[1]).lower()):
            self.car_box.addItem(str(name), key)
        index = self.car_box.findData(carid)
        self.car_box.setCurrentIndex(max(0, index if index >= 0 else self.car_box.findData("etk800")))
        self.car_box.blockSignals(False)
        self._fill_bodies(variant)

    def _fill_bodies(self, variant: str = "") -> None:
        from core.config import get_rebadges_for
        from gui.components.navigation import _get_vehicle_variants
        carid = self.car_box.currentData()
        self.body_box.blockSignals(True)
        self.body_box.clear()
        for suffix, label in _get_vehicle_variants(carid) if carid else ():
            self.body_box.addItem(label, suffix)
        for suffix, name in (get_rebadges_for(carid) if carid else {}).items():
            self.body_box.addItem(name, suffix)
        found = [i for i in range(self.body_box.count()) if self.body_box.itemData(i).lower() == variant.lower()]
        self.body_box.setCurrentIndex(found[0] if found else 0)
        self.body_box.setVisible(self.body_box.count() > 1)
        self.body_box.blockSignals(False)

    def car(self) -> tuple:
        return self.car_box.currentData() or "", self.body_box.currentData() or ""

    def _car_chosen(self, _i=None) -> None:
        self._fill_bodies()
        self._body_chosen()

    def _body_chosen(self, _i=None) -> None:
        self.session.settle()
        document = self.session.document
        carid, variant = self.car()
        if document is not None and (document.info.get("car"), document.info.get("variant", "")) != (carid, variant):
            document.info.update(car=carid, variant=variant, config="", target="", slot=cars.MAIN)
            self._live_off()
        self.load_car()

    def _config_chosen(self, i: int) -> None:
        entry = self.config_box.itemData(i)
        if self.session.document is not None and entry is not None:
            self.session.document.info["config"] = entry.key
        self.load_car(entry)

    def load_car(self, entry=None) -> None:
        carid, variant = self.car()
        if not carid:
            return
        self._loading += 1
        number = self._loading
        if self._load_task is not None:
            self._load_task.cancel()
        same = self._car_key == (carid, variant)
        entries = self._entries if same else None
        wanted = "" if self.session.document is None else self.session.document.info.get("config", "")

        def work(_progress, cancelled):
            from core.skin_maker.mirror import CarSurface
            found = entries if entries is not None else cars.configurations(carid, variant)
            chosen = entry or next((e for e in found if e.key == wanted), None) or cars.first_configuration(found, carid, variant)
            scene = cars.load_scene(carid, variant, chosen, cancelled)
            if scene is None:
                return None
            pictures = None
            if not same:
                pictures = {slot: cars.best_first(cars.templates(carid, variant, slot), scene, slot) for slot in scene.slots}
            return found, chosen, scene, CarSurface(scene.vertices, scene.parts), pictures
        task = self._load_task = Task(work, self)
        self.hint_label.setText(L("Loading the vehicle..."))

        def done(result):
            if number != self._loading or result is None:
                return
            self._load_task = None
            self._take_car((carid, variant), same, *result)

        def failed(error):
            if number == self._loading:
                self._load_task = None
                self._tool_changed()
                notify(self, L("The vehicle could not be loaded.") + " " + describe(error), kind="error")
                if not self.documents:
                    self.add_document(Document(4096, 4096, QColor("#ffffff")), L("Untitled"))
        task.done.connect(done)
        task.failed.connect(failed)
        task.start()

    def _take_car(self, key: tuple, same: bool, entries, chosen, scene, surface, pictures) -> None:
        self._car_key, self._entries = key, entries
        self.scene, self.session.surface = scene, surface
        self.config_box.blockSignals(True)
        if not same:
            self.config_box.clear()
            for entry in entries:
                self.config_box.addItem(entry.name, entry)
        for i, entry in enumerate(entries):
            if chosen is not None and entry.key == chosen.key:
                self.config_box.setCurrentIndex(i)
        self.config_box.setVisible(bool(entries))
        self.config_box.blockSignals(False)
        self.viewport.set_scene(scene, same)
        if not self.paints or not same:
            self.paints = [dict(p) for p in scene.paints]
        self._show_paints()
        self.slot_box.setVisible(len(scene.slots) > 1)
        self._tool_changed()
        if pictures is not None:
            self._pictures = pictures
        if not self.documents:
            size = self._template_size() or (4096, 4096)
            self.add_document(Document(*size, QColor("#ffffff")), L("Untitled"))
        else:
            self._fill_templates()
        self._assign_documents()

    def _car_shown(self) -> None:
        self._show_paints()

    def _show_paints(self) -> None:
        document = self.session.document
        self.paint_row.setVisible(bool(document is not None and document.colorable))
        for button, paint in zip(self.paint_buttons, self.paints):
            color = QColor.fromRgbF(*[max(0.0, min(1.0, _display(v))) for v in paint["color"][:3]])
            text = "#000000" if color.lightness() > 128 else "#ffffff"
            button.setStyleSheet(f"QPushButton{{background:{color.name()};color:{text};border:1px solid {COLORS['border']};"
                                 "border-radius:5px;padding:0;font-weight:700;}")
        if self.paints:
            self.viewport.set_paints(self.paints)

    def _set_paint(self, number: int) -> None:
        c = self.session.first
        if number < len(self.paints):
            self.paints[number]["color"] = [_linear(v) for v in (c.redF(), c.greenF(), c.blueF())] + [1.0]
            self._show_paints()

    def _detail_most(self, view) -> int:
        before = self.store.get("detail", 0)
        return self.store.get("detail_most", before if 0 < before < 4096 else 4096 if view.in_browser else 0)

    def _fill_detail(self) -> None:
        document = self.session.document
        if document is None:
            return
        sides, most = [max(document.width, document.height)], self._detail_most(self.viewport)
        while sides[0] >= 2048:
            sides.insert(0, sides[0] // 2)
        texts = [f"{side // 1024}K" if side % 1024 == 0 else f"{side} px" for side in sides]
        self.detail_box.blockSignals(True)
        if [self.detail_box.itemText(i) for i in range(self.detail_box.count())] != texts:
            self.detail_box.clear()
            for side, text in zip(sides, texts):
                self.detail_box.addItem(text, side if side != sides[-1] else 0)
        self.detail_box.setCurrentIndex(len(sides) - 1 if not most else max(0, sum(side <= most for side in sides) - 1))
        self.detail_box.blockSignals(False)

    def _detail_chosen(self, _i) -> None:
        most = self.detail_box.currentData()
        self.store.set("detail_most", most)
        self.viewport.detail = most or 16384
        self.viewport.refresh()

    def _document_for(self, slot: str) -> Optional[Document]:
        mine = [d for d in self.documents if (d.info.get("car"), d.info.get("variant", ""), d.info.get("slot", cars.MAIN))
                == (*self.car(), slot)]
        front = self.session.document
        return front if front in mine else max(mine, key=lambda d: getattr(d, "used", 0), default=None)

    def _assign_documents(self) -> None:
        for slot in (cars.MAIN, cars.SECOND):
            self.viewport.set_document(self._document_for(slot), slot)

    def _slot_chosen(self, _i) -> None:
        slot = self.slot_box.currentData()
        if self._slot() == slot or self.session.document is None:
            return
        other = self._document_for(slot)
        if other is not None:
            self.tabs.setCurrentIndex(self.documents.index(other))
            return
        front = self.session.document
        front.info["slot"], old = slot, front.info.get("slot", cars.MAIN)
        size = self._template_size() or (4096, 4096)
        front.info["slot"] = old
        document = Document(*size, QColor("#ffffff"), bits=front.bits)
        document.info = {**front.info, "slot": slot}
        document.colorable = front.colorable
        self.add_document(document, L("Second texture"))

    def add_document(self, document: Document, name: str) -> None:
        if "car" not in document.info:
            document.info.update(car=self.car()[0], variant=self.car()[1], slot=cars.MAIN, config=getattr(
                self.config_box.currentData(), "key", ""))
        document.name = name
        for layer in document.layers():
            if layer.name == "Background":
                layer.name = L("Background")
        document.setParent(self)
        if not document.earlier:
            document.remember()
        self.documents.append(document)
        document.history_changed.connect(lambda d=document: self._history_changed(d))
        document.changed.connect(lambda _area, d=document: self._picture_changed(d))
        document.layers_changed.connect(self._layers_changed)
        document.selection_changed.connect(self._update_actions)
        document.target_changed.connect(self._update_actions)
        document.kept_changed.connect(self._update_actions)
        document.resized.connect(self._show_size)
        self.tabs.blockSignals(True)
        index = self.tabs.add(name)
        self.tabs.setCurrentIndex(index)
        self.tabs.blockSignals(False)
        self._tab_changed(index)
        self._tab_pictures(True)
        self.header.arrange()

    def _tab_changed(self, index: int) -> None:
        self.session.settle()
        document = self.documents[index] if 0 <= index < len(self.documents) else None
        if document is self.session.document:
            return
        import time
        self.session.document = document
        self._live_off()
        self.canvas.set_document(document)
        self.session.document_changed.emit()
        if document is not None:
            document.used = time.monotonic()
            carid, variant = document.info.get("car", ""), document.info.get("variant", "")
            self.slot_box.blockSignals(True)
            self.slot_box.setCurrentIndex(self.slot_box.findData(self._slot()))
            self.slot_box.blockSignals(False)
            if (carid, variant) != self.car() and self.car_box.findData(carid) >= 0:
                self.car_box.blockSignals(True)
                self.car_box.setCurrentIndex(self.car_box.findData(carid))
                self.car_box.blockSignals(False)
                self._fill_bodies(variant)
                self.load_car()
            elif self._car_key is not None:
                self._fill_templates()
            self._assign_documents()
        self._layers_changed()
        self._show_paints()
        self._show_size()
        self._show_zoom()
        self._update_actions()
        self._show_title()

    def _history_changed(self, document) -> None:
        self._name_tabs()
        self._show_title()
        self._update_actions()

    def _show_title(self) -> None:
        document = self.session.document
        name = document.name if document is not None else ""
        if name and self.session.profile.windows:
            name = ("*" if document.modified else "") + short_name(name)
        elif name and self.session.profile.look == "gimp":
            name = f"{'*' if document.modified else ''}[{name}]-1.0 (RGB) {document.width}x{document.height}"
        self.header.set_title((f"{name} - " if name else "") + L("Live Skin Maker"))
        self.setWindowModified(False)

    def _layers_changed(self) -> None:
        document = self.session.document
        channel = COLOR
        if document is not None and document.colorable and document.active is not None:
            channel = document.active.channel if not isinstance(document.active, GroupLayer) else COLOR
        if channel != self.session.channel:
            self.session.channel = channel
            self.canvas.refresh()
        self._name_tabs()
        self._show_size()
        self._update_actions()

    _ALWAYS = ("new", "open", "toggle_3d", "hide_panels", "hide_docks", "screen_0", "screen_1", "screen_2", "screen_next", "screen_gimp",
               "panels_reset", "keys", "swap_colors", "default_colors", "swap_active",
               "toggle_template", "template_top", "stop_at_edges", "template_own", "rulers", "grid", "guides", "snap", "extras", "grid_size")

    def _update_actions(self) -> None:
        if not hasattr(self, "layers") or self._asking is not None:
            return
        document, on = self.session.document, self.actions
        there = document is not None
        if there:
            off = {name for need, met in self._conditions().items() if not met for name in self.NEEDS[need]}
        else:
            off = {name for name in on if name not in self._ALWAYS and not name.startswith(("panel_", "plugins"))}
        for name, action in on.items():
            if action.isEnabled() == (name in off):
                action.setEnabled(name not in off)
        if not there:
            return
        active = document.active
        for name, checked in (("colorable", document.colorable), ("quick_mask", document.quick is not None), ("mask_over", document.mask_over),
                              ("bits_8", document.bits == 8), ("bits_16", document.bits == 16),
                              *((f"speed_{speed}", speed == self._mod_speed()) for speed in dds.SPEEDS if fast.ON),
                              ("mask_off", active is not None and active.mask is not None and not active.mask_on)):
            self._check(name, checked)
        text = L("Merge layers") if len(document.chosen()) > 1 else L("Merge group") if isinstance(active, GroupLayer) else (
            self._named("layer_merge"))
        on["layer_merge"].setText(titled(text))

    def _named(self, name: str) -> str:
        names = self.session.profile.names
        return titled(L(names[name]) if name in names else self.actions[name].property("own"))

    def new(self) -> None:
        self.session.settle()
        sheet = dialogs.NewDialog(self, self._template_size(), bool(self.session.document and self.session.document.colorable))
        if not sheet.exec():
            return
        choice = sheet.background.currentData()
        color = None if not choice else self.session.first if choice == "first" else QColor(choice)
        document = Document(sheet.width_.value(), sheet.height_.value(), color, bits=sheet.bits.currentData())
        document.colorable = sheet.colorable.isChecked()
        self.add_document(document, L("Untitled"))
        if document.colorable:
            self._add_palette_layer()

    def _folder(self) -> str:
        folder = self.store.get("folder", "")
        if not os.path.isdir(folder):
            from core.settings import get_projects_dir
            folder = get_projects_dir()
        return folder if os.path.isdir(folder) else ""

    def _ask_files(self, title: str, several: bool) -> list:
        pictures = " ".join(f"*{ext}" for ext in formats.PICTURES)
        every = f"{pictures} *.svg" if ".svg" not in formats.PICTURES else pictures
        kinds = [L("Pictures") + f" ({every})"]
        if not several:
            kinds = [L("Skins and pictures") + f" (*{formats.PROJECT} {every})", L("Live skins") + f" (*{formats.PROJECT})", *kinds]
        paths, _kind = QFileDialog.getOpenFileNames(self, title, self._folder(), ";;".join(kinds))
        if paths:
            self.store.set("folder", os.path.dirname(paths[0]))
        return paths

    def open(self) -> None:
        self.session.settle()
        for path in self._ask_files(L("Open"), False):
            self.open_path(path)

    def open_path(self, path: str) -> bool:
        for i, document in enumerate(self.documents):
            if document.path and os.path.normcase(document.path) == os.path.normcase(path):
                self.tabs.setCurrentIndex(i)
                return True
        name = os.path.basename(path)
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == formats.PROJECT:
                loaded = self.run_blocking(lambda _p, _c: formats.load_project(path), L("Opening {name}", name=name))
                document = formats.project_document(loaded, path)
                self.add_document(document, os.path.splitext(name)[0])
                self._remember(path)
            elif ext == ".svg":
                settings = formats.svg_settings(path)
                scale = 4096 / max(settings["width"], settings["height"])
                document = Document(max(1, round(settings["width"] * scale)), max(1, round(settings["height"] * scale)), None)
                document.root.children.clear()
                document.root.add(VectorLayer(os.path.splitext(name)[0], "svg", settings, QTransform.fromScale(scale, scale),
                                              document.width, document.height))
                document.active = document.root.children[0]
                self.add_document(document, os.path.splitext(name)[0])
            elif ext in formats.LAYERED:
                found = self.run_blocking(lambda progress, _c: formats.read_layers(path, progress), L("Opening {name}", name=name))
                document = formats.foreign_document(found, path if ext in formats.SAVED_AS else "")
                document.lost = found.flattened | ({"left_out"} if found.left_out else set())
                self.add_document(document, os.path.splitext(name)[0])
                self._remember(path)
                self._say_left_out(name, found)
            else:
                found = self.run_blocking(lambda _p, _c: formats.read_pictures(path), L("Opening {name}", name=name))
                document = Document(found[0].width, found[0].height, None, bits=max(surface.bits for surface in found))
                document.root.children[0].surface = found[0].with_bits(document.bits)
                for i, surface in enumerate(found[1:], 2):
                    document.root.add(PixelLayer(L("Picture {number}", number=i), surface))
                self.add_document(document, os.path.splitext(name)[0])
            return True
        except Cancelled:
            return False
        except formats.TooNew:
            notify(self, L("“{name}” was made with a newer version of BeamSkin Studio.", name=name), kind="error")
        except formats.TooLarge:
            notify(self, L("“{name}” is larger than 16384 × 16384 pixels.", name=name), kind="error")
        except formats.Unreadable:
            notify(self, L("“{name}” is damaged, or not a picture that can be opened here.", name=name), kind="error")
        except Exception as e:
            print(f"[WARNING] skin_maker: open {path}: {type(e).__name__}: {e}")
            notify(self, L("“{name}” could not be opened.", name=name) + " " + describe(e), kind="error")
        return False

    def open_copy(self, path: str, name: str, own: str):
        try:
            loaded = self.run_blocking(lambda _p, _c: formats.load_project(path), L("Opening {name}", name=name))
        except Cancelled:
            return None
        except Exception as e:
            print(f"[WARNING] skin_maker: recovery copy {path}: {type(e).__name__}: {e}")
            notify(self, L("“{name}” could not be opened.", name=name) + " " + describe(e), kind="error")
            return None
        document = formats.project_document(loaded, own)
        self.add_document(document, name)
        document.mark_changed()
        return document

    def _say_left_out(self, name: str, found) -> None:
        if found.left_out:
            notify(self, L("Some layers of “{name}” cannot be shown here and were left out ({count}).", name=name, count=found.left_out), kind="warning")
        if found.flattened:
            notify(self, L("In “{name}” these are plain pixels now: {parts}.", name=name, parts=_listed(found.flattened)), kind="info")

    def open_dropped(self, paths: list) -> None:
        new = [path for path in paths if adding.wanted(path)]
        if new:
            self.plugins.add(self, new)
        for path in [path for path in paths if path not in new]:
            if path.lower().endswith(formats.PROJECT) or self.session.document is None:
                self.open_path(path)
            else:
                self.import_path(path)

    def _remember(self, path: str) -> None:
        recent = [path] + [p for p in self.store.get("recent", []) if isinstance(p, str) and p != path]
        self.store.set("recent", recent[:10])

    def _fill_recent(self) -> None:
        self._recent.clear()
        for path in self.store.get("recent", []):
            if isinstance(path, str) and os.path.isfile(path):
                self._recent.addAction(os.path.basename(path), lambda p=path: self.open_path(p)).setToolTip(path)
        if self._recent.isEmpty():
            self._recent.addAction(L("Nothing yet")).setEnabled(False)

    def import_files(self) -> None:
        self.session.settle()
        for path in self._ask_files(L("Import as layer"), True):
            self.import_path(path)

    def import_path(self, path: str) -> None:
        document, name = self.session.document, os.path.basename(path)
        title = os.path.splitext(name)[0]
        self.session.settle()
        try:
            if path.lower().endswith(".svg"):
                settings = formats.svg_settings(path)
                matrix = formats.fitted(settings["width"], settings["height"], document)
                scale = min(document.width / settings["width"], document.height / settings["height"]) * 0.5
                if settings["width"] * scale > settings["width"]:
                    matrix = QTransform.fromScale(scale, scale) * QTransform.fromTranslate(
                        (document.width - settings["width"] * scale) / 2, (document.height - settings["height"] * scale) / 2)
                document.add_vector(title, "svg", settings, matrix, L("Import"))
            elif path.lower().endswith(formats.LAYERED):
                def read(progress, _cancelled):
                    found = formats.read_layers(path, progress)
                    if len(found.layers) > 1 and (found.width, found.height) == (document.width, document.height):
                        return found, None
                    return found, self._imported(formats.composed(found.layers, found.width, found.height))
                found, surface = self.run_blocking(read, L("Opening {name}", name=name))
                if surface is not None:
                    if not self._add_imported(title, surface):
                        return
                else:
                    group = GroupLayer(title)
                    for layer in found.layers:
                        group.add(layer)
                    document.insert(group, L("Import"))
                self._say_left_out(name, found)
            else:
                for_template = self._is_for_template(path)
                if for_template is not False:
                    if for_template:
                        self.use_template(path)
                    return
                surface = self.run_blocking(lambda _p, _c: self._imported(formats.read_picture(path)), L("Opening {name}", name=name))
                if not self._add_imported(title, surface):
                    return
            self._use_tool("move")
        except Cancelled:
            pass
        except formats.TooLarge:
            notify(self, L("“{name}” is larger than 16384 × 16384 pixels.", name=name), kind="error")
        except formats.Unreadable:
            notify(self, L("“{name}” is damaged, or not a picture that can be opened here.", name=name), kind="error")
        except Exception as e:
            print(f"[WARNING] skin_maker: import {path}: {type(e).__name__}: {e}")
            notify(self, L("“{name}” could not be opened.", name=name) + " " + describe(e), kind="error")

    def _larger(self, surface) -> bool:
        document = self.session.document
        return self.session.profile.open_steps and (surface.width > document.width or surface.height > document.height)

    def _imported(self, surface):
        return surface if self._larger(surface) else formats.placed(surface, self.session.document)

    def _add_imported(self, title: str, surface) -> bool:
        if self._larger(surface):
            return self._float(surface, None, QPoint(0, 0), L("Import"), title)
        self.session.document.add_pixels(title, surface, L("Import"))
        return True

    def save(self, elsewhere: bool = False) -> bool:
        document = self.session.document
        if document is None:
            return False
        self.session.settle()
        path = document.path
        if elsewhere or not path:
            path = self._ask_place(document)
            if not path:
                return False
        ext, picture = os.path.splitext(path)[1].lower(), document.snapshot()
        foreign = ext in formats.SAVED_AS
        try:
            if foreign:
                notes = self.run_blocking(lambda progress, _c: (formats.write_layers(path, picture, progress, True),), L("Saving"))[0]
                choice = self._agreed(document, path, notes)
                formats.take_over(path, choice == "yes")
                if choice == "live":
                    document.path = os.path.splitext(path)[0] + formats.PROJECT
                    return self.save(True)
                if choice != "yes":
                    return False
            else:
                self.run_blocking(lambda progress, _c: formats.save_project(path, picture, progress) or True, L("Saving"))
        except Cancelled:
            if foreign:
                formats.take_over(path, False)
            return False
        except Exception as e:
            print(f"[WARNING] skin_maker: save {path}: {type(e).__name__}: {e}")
            text = (L("It is too large for a .psd file. Save it as .psb.") if type(e).__name__ == "TooMuch" else describe(e))
            notify(self, L("The skin could not be saved.") + " " + text, kind="error")
            return False
        document.lost = set()
        document.path, document.name = path, os.path.splitext(os.path.basename(path))[0]
        document.mark_saved()
        self.recovery.forget(document)
        self._remember(path)
        self._history_changed(document)
        notify(self, L("Saved “{name}”.", name=os.path.basename(path)), kind="success")
        return True

    def _ask_place(self, document) -> str:
        own = {"photoshop": ".psd", "gimp": ".xcf", "paintnet": ".pdn"}.get(self.session.profile.id)
        exts = sorted(formats.SAVED_AS, key=lambda e: (e != own, own != ".psd" or e != ".psb"))
        kinds = {formats.PROJECT: L("Live skins, keeps everything") + f" (*{formats.PROJECT})"}
        kinds.update({ext: f"{L(formats.SAVED_AS[ext])} (*{ext})" for ext in exts})
        now = os.path.splitext(document.path)[1].lower() if document.path else formats.PROJECT
        start = document.path or os.path.join(self._folder(), document.name + now)
        path, kind = QFileDialog.getSaveFileName(self, L("Save"), start, ";;".join(kinds.values()), kinds.get(now, ""))
        if not path:
            return ""
        chosen = next((ext for ext, text in kinds.items() if text == kind), formats.PROJECT)
        if os.path.splitext(path)[1].lower() not in kinds:
            path += chosen
        self.store.set("folder", os.path.dirname(path))
        return path

    def _agreed(self, document, path: str, notes: set) -> Optional[str]:
        ext = os.path.splitext(path)[1].lower()
        same = document.path and os.path.normcase(os.path.abspath(document.path)) == os.path.normcase(os.path.abspath(path))
        lost = getattr(document, "lost", set()) if same else set()
        known = getattr(document, "agreed", None)
        if known is None:
            known = document.agreed = {}
        if not lost and notes <= known.get(ext, set()):
            return "yes"
        texts = []
        if notes:
            texts.append(L("In a {ext} file these become plain pixels: {parts}.", ext=ext, parts=_listed(notes)))
        if lost:
            texts.append(L("“{name}” had parts that the Skin Maker cannot read. They are gone when it is replaced: {parts}.",
                           name=os.path.basename(path), parts=_listed(lost)))
        texts.append(L("A live skin (.bslive) keeps everything as it is here."))
        choice = ask_choice(self, L("Save as {ext}?", ext=ext), " ".join(texts),
                            [("yes", L("Save")), ("live", L("Save as a live skin"))], cancel_text=L("Cancel"))
        if choice == "yes":
            known[ext] = known.get(ext, set()) | notes
        return choice

    def export(self) -> None:
        document = self.session.document
        self.session.settle()
        kinds = ((".dds", L("DDS for the game")), (".png", "PNG"), (".jpg", "JPG"), (".svg", "SVG"))
        start = os.path.join(self._folder(), document.name)
        path, kind = QFileDialog.getSaveFileName(self, L("Export picture"), start, ";;".join(f"{n} (*{e})" for e, n in kinds))
        if not path:
            return
        ext = os.path.splitext(path)[1].lower()
        if ext not in (".dds", ".png", ".jpg", ".jpeg", ".svg"):
            ext = next(e for e, n in kinds if kind.startswith(n))
            path += ext
        self.store.set("folder", os.path.dirname(path))
        kept, key = dict(self.store.get("export", {})), ext.replace(".jpeg", ".jpg")[1:]
        if ext == ".png" and document.bits > 8:
            key += "16"
        known = kept.get(key)
        sheet = ExportDialog(self, document, ext, self._colors, known if isinstance(known, dict) else {})
        if not sheet.exec():
            return
        kept[key] = sheet.kept_settings()
        self.store.set("export", kept)
        picture, how = document.snapshot(), sheet.settings()
        try:
            self.run_blocking(lambda progress, _c: formats.write_picture(path, picture, progress=progress, **how) or True, L("Exporting"))
        except Cancelled:
            return
        except Exception as e:
            print(f"[WARNING] skin_maker: export {path}: {type(e).__name__}: {e}")
            notify(self, L("The picture could not be exported.") + " " + describe(e), kind="error")
            return
        notify(self, L("Exported “{name}”.", name=os.path.basename(path)), kind="success")

    def print_picture(self) -> None:
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        document = self.session.document
        self.session.settle()
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setDocName(document.name)
        printer.setPageOrientation(QPageLayout.Orientation.Landscape if document.width > document.height else QPageLayout.Orientation.Portrait)
        if QPrintDialog(printer, self).exec():
            self._print_on(printer)

    def _print_on(self, printer) -> None:
        document = self.session.document
        level = 0
        while max(document.width, document.height) >> level > 8192:
            level += 1
        width, height, picture = max(1, document.width >> level), max(1, document.height >> level), document.snapshot()

        def drawn(progress, cancelled):
            whole = np.full((height, width, 4), 255, np.uint8)
            keys = keys_in(QRect(0, 0, width, height))
            for i, key in enumerate(keys):
                if cancelled():
                    raise Cancelled()
                tile, (x, y) = picture.tile(key, level), (key[0] * TILE, key[1] * TILE)
                if tile is not None:
                    part = whole[y:y + TILE, x:x + TILE]
                    seen = tile[:part.shape[0], :part.shape[1]]
                    part[..., :3] = seen[..., :3] + (255 - seen[..., 3:]).astype(np.uint8)
                progress((i + 1) / len(keys))
            return image_of(whole).copy()
        try:
            image = self.run_blocking(drawn, L("Printing"))
        except Cancelled:
            return
        page = QRectF(printer.pageLayout().paintRectPixels(printer.resolution()))
        size = QSizeF(width, height).scaled(page.size(), Qt.AspectRatioMode.KeepAspectRatio)
        p = QPainter()
        if not p.begin(printer):
            notify(self, L("The picture could not be printed."), kind="error")
            return
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(QRectF(QPointF((page.width() - size.width()) / 2, (page.height() - size.height()) / 2), size), image)
        p.end()

    def close_document(self, index: int) -> bool:
        if not 0 <= index < len(self.documents):
            return False
        document = self.documents[index]
        self.session.settle()
        if document.modified:
            self.tabs.setCurrentIndex(index)
            choice = ask_choice(self, L("Save the changes?"), L("“{name}” has changes that are not saved.", name=document.name),
                                [("save", L("Save")), ("drop", L("Don’t save"))], cancel_text=L("Cancel"))
            if choice is None or choice == "save" and not self.save():
                return False
        for slot in (cars.MAIN, cars.SECOND):
            if slot in self.viewport.shows(document):
                self.viewport.set_document(None, slot)
        self.documents.pop(index)
        self.recovery.forget(document)
        self.tabs.blockSignals(True)
        self.tabs.removeTab(index)
        self.tabs.blockSignals(False)
        self.header.arrange()
        if document is self.session.document:
            self._tab_changed(self.tabs.currentIndex())
        document.deleteLater()
        return True

    def _snapshots(self, document) -> dict:
        out = {}
        key = (document.info.get("car"), document.info.get("variant", ""))
        for d in sorted(self.documents, key=lambda d: getattr(d, "used", 0)):
            if (d.info.get("car"), d.info.get("variant", "")) == key:
                out[d.info.get("slot", cars.MAIN)] = d
        out[document.info.get("slot", cars.MAIN)] = document
        return {slot: d.snapshot() for slot, d in out.items()}

    def _mod_speed(self) -> str:
        there, chosen = [speed for _text, speed in dialogs.speeds()], self.store.get("mod_speed", dds.MEDIUM)
        return chosen if chosen in there else there[0]

    def _set_mod_speed(self, speed: str) -> None:
        if speed != self._mod_speed():
            self.store.set("mod_speed", speed)
        self._update_actions()

    def quick_export(self, ask: bool = False) -> None:
        document = self.session.document
        self.session.settle()
        carid, variant = document.info.get("car", ""), document.info.get("variant", "")
        folder = document.info.get("target", "")
        target = mod_export.target_at(folder, carid, variant) if folder else None
        if target is None or ask:
            found = mod_export.targets(carid, variant, self.mods_folder)
            sheet = dialogs.ModDialog(self, found, self.car_box.currentText(), self.mod_name,
                                      "" if document.name == L("Untitled") else document.name, folder, document.colorable, self._mod_speed())
            if not sheet.exec():
                self._live_off()
                return
            self._set_mod_speed(sheet.speed.currentData())
            target = sheet.target()
            if target is None:
                self._create_in_mod(document, names.clean(sheet.mod.currentText()), names.clean(sheet.skin.text()))
                return
            self._take_target(document, target)
        self._export_to(document, target, False)

    def _take_target(self, document, target) -> None:
        for d in self.documents:
            if (d.info.get("car"), d.info.get("variant", "")) == (document.info.get("car"), document.info.get("variant", "")):
                if d is document or not d.info.get("target"):
                    d.info["target"] = target.folder

    def _create_in_mod(self, document, mod: str, skin: str) -> None:
        snapshots, speed = self._snapshots(document), self._mod_speed()
        carid, variant = document.info["car"], document.info.get("variant", "")
        try:
            target = self.run_blocking(lambda progress, _c: mod_export.create(
                mod, skin, self.author, carid, variant, snapshots, self.mods_folder, progress, self.car_box.currentText(), speed),
                L("Saving to the mod"))
        except Cancelled:
            return
        except mod_export.ExportError as e:
            self._live_off()
            texts = {"exists": L("This mod already has a skin called “{name}”. Choose it from the list, or use another name.", name=skin),
                     "no_template": L("There is no skin template for this vehicle.")}
            notify(self, texts.get(e.reason, describe(e)), kind="error")
            return
        except Exception as e:
            self._live_off()
            print(f"[WARNING] skin_maker: new skin in {mod}: {type(e).__name__}: {e}")
            notify(self, L("The skin could not be saved to the mod.") + " " + describe(e), kind="error")
            return
        self._take_target(document, target)
        if document.name == L("Untitled"):
            document.name = skin
            self._history_changed(document)
        notify(self, L("“{name}” is in the mod “{mod}”. Reload the vehicle in the game (Ctrl+R) to see it.", name=skin, mod=target.mod),
               kind="success")

    def _export_to(self, document, target, quiet: bool) -> None:
        if self._export_task is not None:
            self._export_again = True
            return
        snapshots, speed = self._snapshots(document), self._mod_speed()
        task = self._export_task = Task(lambda progress, _c: mod_export.update(target, snapshots, progress, speed), self)
        self.save_button.setText(L("Saving..."))

        def finish():
            self._export_task = None
            self.save_button.setText(L("Save to mod"))
            if self._export_again:
                self._export_again = False
                self._live_timer.start()

        def done(files):
            finish()
            if quiet:
                self.hint_label.setText(L("Saved to “{name}”.", name=target.name))
            else:
                notify(self, L("Saved to “{name}” ({files}).", name=target.name,
                               files=", ".join(os.path.basename(f) for f in files)), kind="success")

        def failed(error):
            finish()
            self._live_off()
            if isinstance(error, mod_export.ExportError) and error.reason == "no_palette":
                text = L("This skin has no paint mask. Make a new skin for a colorable one.")
            elif isinstance(error, mod_export.ExportError):
                document.info["target"] = ""
                text = L("The skin’s folder is gone. Choose where to save it.")
            else:
                text = L("The skin could not be saved to the mod.") + " " + describe(error)
            notify(self, text, kind="error")
        task.done.connect(done)
        task.failed.connect(failed)
        task.start()

    def _live_toggled(self, on: bool) -> None:
        if not on:
            self._live_timer.stop()
            return
        self.quick_export()
        if not self.session.document.info.get("target"):
            self._live_off()

    def _live_off(self) -> None:
        if self.actions["live_save"].isChecked():
            self.actions["live_save"].setChecked(False)

    def _picture_changed(self, document) -> None:
        self._tab_pictures()
        if self.actions["live_save"].isChecked() and document in self.documents:
            self._live_timer.start()

    def _save_live(self) -> None:
        document = self.session.document
        if document is None or not self.actions["live_save"].isChecked():
            return
        tool = self.session.tool
        if QApplication.mouseButtons() != Qt.MouseButton.NoButton or tool.pending() or self._busy or (
                self._asking or QApplication.activeModalWidget() is not None):
            self._live_timer.start()
            return
        target = mod_export.target_at(document.info.get("target", ""), document.info.get("car", ""), document.info.get("variant", ""))
        if target is None:
            self._live_off()
            notify(self, L("The skin’s folder is gone. Choose where to save it."), kind="warning")
            return
        self._export_to(document, target, True)

    def _mirror_changed(self, _i) -> None:
        self.session.mirror = self.mirror_box.currentData()
        self.canvas.refresh()

    def _pointer_moved(self, at) -> None:
        self._pointer = at
        if not self._cursor_timer.isActive():
            self._cursor_timer.start()

    _pointer = None

    def _show_cursor(self) -> None:
        document, at = self.session.document, self._pointer
        if document is None or at is None or not (0 <= at.x() < document.width and 0 <= at.y() < document.height):
            self.spot_label.setText("")
            self.part_label.setText("")
            self.viewport.set_cursor()
            return
        self.spot_label.setText(f"{int(at.x())}, {int(at.y())}")
        u, v = at.x() / document.width, at.y() / document.height
        if self.session.surface is not None:
            self.part_label.setText(self.session.surface.part_at(u, v))
        size = self.session.options[self.session.tool.name].get("size", 0) if hasattr(self.session.tool, "stroke") else 0
        self.viewport.set_cursor(self._slot(), u, v, size / 2 / document.height)

    def _hit_document(self, hit: dict) -> Optional[Document]:
        return self._document_for(hit["slot"]) if hit.get("slot") else None

    def _picked_3d(self, hit: dict) -> None:
        document = self._hit_document(hit)
        if document is None:
            return
        reach = self.session.options["picker"]["reach"]
        color = document.color_at(int(hit["u"] * document.width), int(hit["v"] * document.height), None, COLOR, reach)
        if color is not None:
            self.session.set_first(color)

    def _hovered_3d(self, hit: dict) -> None:
        self.part_label.setText(hit.get("part", ""))
        document = self._hit_document(hit)
        spot = None
        if document is not None and document is self.session.document:
            spot = QPointF(hit["u"] * document.width, hit["v"] * document.height)
        self.canvas.set_marker(spot)

    def _located_3d(self, hit: dict) -> None:
        document = self._hit_document(hit)
        if document is None:
            return
        if document is not self.session.document:
            self.tabs.setCurrentIndex(self.documents.index(document))
        self.canvas.center_on(hit["u"] * document.width, hit["v"] * document.height)

    def locate(self) -> None:
        document = self.session.document
        spot = self.canvas.to_picture(self.canvas.pointer or QPointF(self.canvas.width() / 2, self.canvas.height() / 2))
        found = self.session.surface and self.session.surface.spot_at(spot.x() / document.width, spot.y() / document.height)
        if found:
            self.viewport.face(*found)
        else:
            self.session.message.emit(L("No part of the vehicle shows this spot."), "info")

    def _show_zoom(self) -> None:
        self.zoom_slider.blockSignals(True)
        self.zoom_slider.setValue(round((math.log2(self.canvas.scale) + 7) * 100))
        self.zoom_slider.blockSignals(False)
        self.zoom_label.setText(f"{self.canvas.scale * self.canvas.devicePixelRatioF():.0%}" if self.session.document else "")
        self.zoom_box.setEditText(f"{100 * self.canvas.scale * self.canvas.devicePixelRatioF():.4g}%" if self.session.document else "")
        if self.session.profile.look == "photoshop":
            self._name_tabs()

    def _show_size(self) -> None:
        document = self.session.document
        text = f"{document.width} × {document.height}" if document is not None else ""
        if text and self.session.profile.look == "photoshop":
            text = f"{document.width} px x {document.height} px"
        elif text and self.session.profile.look == "gimp":
            text = document.name
        if text and document.bits > 8 and self.session.profile.look != "photoshop":
            text += " · " + L("{bits} bits per channel", bits=document.bits)
        self.size_label.setText(text)
        self._fill_detail()

    def run_blocking(self, fn: Callable, label: str, over: Optional[QWidget] = None):
        if self._busy is not None:
            raise Cancelled()
        loop, result = QEventLoop(self), {}
        task = Task(fn, self)

        def end(kind, value):
            result[kind] = value
            loop.quit()
        task.done.connect(lambda value: end("done", value))
        task.failed.connect(lambda error: end("failed", error))
        self._over = over if over is not None and over.isVisible() else self
        self._busy = busy = _Busy(self._over, label, task.cancel)
        before, self._gate = self._gate, lambda widget: widget is busy.button
        busy.hide()
        late = QTimer(busy)
        late.setSingleShot(True)
        late.timeout.connect(busy.show)
        late.start(250)
        task.progress.connect(busy.progress)
        QApplication.instance().installEventFilter(self)
        try:
            with sharing():
                task.start()
                loop.exec()
        finally:
            QApplication.instance().removeEventFilter(self)
            self._busy, self._gate, self._over = None, before, None
            late.stop()
            busy.hide()
            busy.deleteLater()
        if "failed" in result:
            raise result["failed"]
        if task.is_cancelled() and result["done"] is None:
            raise Cancelled()
        return result["done"]

    _INPUT = {QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick, QEvent.Type.Wheel,
              QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.Shortcut, QEvent.Type.ShortcutOverride,
              QEvent.Type.TabletPress, QEvent.Type.TabletMove, QEvent.Type.TabletRelease, QEvent.Type.Drop}

    def eventFilter(self, watched, event):
        if self._gate is not None and event.type() == QEvent.Type.Shortcut and isinstance(watched, QAction):
            return self._busy is not None or watched.parent() is self and watched not in [self.actions[n] for n in self.VIEWING]
        if self._gate is not None and event.type() in self._INPUT and isinstance(watched, QWidget) and (
                watched.window() is self or watched.window() is self._over or watched.window() in self.docks.values()):
            return not self._gate(watched)
        return super().eventFilter(watched, event)

    _gate: Optional[Callable] = None
    _over: Optional[QWidget] = None

    def wait_for(self, dialog, on: bool) -> None:
        car = self.docks["view3d"]
        self._asking = dialog if on else None
        self._gate = (lambda widget: widget is self.canvas or any(
            host is widget or host.isAncestorOf(widget) for host in (car, self.statusBar()))) if on else None
        app = QApplication.instance()
        (app.installEventFilter if on else app.removeEventFilter)(self)
        self.canvas.only_view = on
        self.canvas.update_cursor()
        if on:
            for name, action in self.actions.items():
                action.setEnabled(name in self.VIEWING)
        else:
            self._update_actions()

    _asking = None

    def keyPressEvent(self, event):
        tool = self.session.tool
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape) and self.session.document is not None:
            if self.session.guarded(tool.key, event.key(), ""):
                self.session.tell_open()
                self.canvas.update()
                return
        if event.key() == Qt.Key.Key_Escape and self._screen:
            self._set_screen(0)
            return
        super().keyPressEvent(event)

    def changeEvent(self, event):
        super().changeEvent(event)
        if (event.type() == QEvent.Type.WindowStateChange and self._screen and not self._screen_changes
                and not self.isFullScreen() and not self.isMinimized()):
            self._set_screen(0)
        if event.type() == QEvent.Type.ActivationChange and self._started and self.isActiveWindow() and self._busy is None and (
                self._asking is None):
            self.plugins.look_again()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._started:
            self._started = True
            QTimer.singleShot(0, self, self._start)

    def _start(self) -> None:
        if self.session.profile.floating:
            self._restore_layout()
        self.canvas.setFocus()
        self.viewport.start()
        QTimer.singleShot(800, self, self.recovery.offer)
        self.load_car()
        self.plugins.load()

    def unsaved(self) -> list:
        return [d for d in self.documents if d.modified]

    def closeEvent(self, event):
        if self._busy is not None or self._asking is not None:
            event.ignore()
            if self._asking is not None:
                self._asking.activateWindow()
            return
        self.session.settle()
        if self._live_timer.isActive() and self._export_task is None:
            self._save_live()
        while self.documents:
            if not self.close_document(self.tabs.currentIndex()):
                event.ignore()
                return
        self._loading += 1
        if self._load_task is not None:
            self._load_task.cancel()
        if self._export_task is not None:
            self._export_task.join(30)
        self._keep_layout()
        carid, variant = self.car()
        for key, value in (("car", carid), ("variant", variant), ("tools", self.session.options),
                           ("colors", [self.session.first.name(), self.session.second.name()]),
                           ("geometry", bytes(self.saveGeometry().toBase64()).decode())):
            self.store.set(key, value)
        self.store.save()
        self.recovery.stop()
        self.viewport.stop()
        self._forget_outside()
        self.plugins.hosts.close()
        super().closeEvent(event)
        self.deleteLater()


def _emptied(bar: QToolBar) -> None:
    for action in bar.actions():
        bar.removeAction(action)
        if isinstance(action, QWidgetAction):
            action.deleteLater()


def _display(v: float) -> float:
    return v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def _linear(v: float) -> float:
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
