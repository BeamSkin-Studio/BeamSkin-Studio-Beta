from __future__ import annotations
from typing import Dict, Callable

from PySide6.QtCore    import QPointF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui     import QColor, QDesktopServices, QPainter, QPen
from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QPushButton, QComboBox,
    QScrollArea, QVBoxLayout, QHBoxLayout,
)

from gui.theme   import COLORS, font
from gui.state   import state
from gui.widgets import ToggleSwitch

try:
    from core.localization import t, set_language, get_available_languages, get_current_language
except ImportError as _exc:
    print(f"[DEBUG] settings_tab: import failed ({_exc}), using fallback")
    def t(key, **kw):
        return key
    def set_language(lang):
        return False
    def get_available_languages():
        return {}
    def get_current_language():
        return 'en_US'

from core.user_errors import describe

try:
    from utils.debug import toggle_debug_mode
except ImportError as _exc:
    print(f"[DEBUG] settings_tab: import failed ({_exc}), using fallback")
    toggle_debug_mode = None


try:
    from core.settings import is_discord_presence_enabled, set_discord_presence_enabled
except ImportError as _exc:
    print(f"[WARNING] settings_tab: Discord setting unavailable ({_exc})")
    is_discord_presence_enabled = lambda: False
    set_discord_presence_enabled = lambda v: None

try:
    from core.model_preview import renderers as _renderers
except Exception as _exc:
    print(f"[WARNING] settings_tab: renderer options unavailable ({type(_exc).__name__}: {_exc})")
    _renderers = None


def _tf(key: str, default: str, **kw) -> str:
    text = t(key, default=default)
    if not isinstance(text, str) or text == key:
        text = default
    try:
        return text.format(**kw)
    except Exception:
        return text


def _muted() -> str:
    return COLORS.get("text_muted", COLORS["text_secondary"])


def _lbl_qss(color_key: str = "text", size: int = 13, bold: bool = False) -> str:
    return (
        f"QLabel {{ color:{COLORS[color_key]}; background:transparent; border:none;"
        f" font-size:{size}px; font-weight:{'bold' if bold else 'normal'}; }}"
        f"QLabel:disabled {{ color:{_muted()}; }}"
    )


def _panel_qss(name: str, radius: int = 10) -> str:
    return f"""
        QFrame#{name} {{
            background:{COLORS['card_bg']};
            border:1px solid {COLORS['border']};
            border-radius:{radius}px;
        }}
    """


def _row_qss() -> str:
    return f"""
        QFrame#stRow {{
            background:{COLORS['frame_bg']};
            border:1px solid {COLORS['border']};
            border-radius:8px;
        }}
        QFrame#stRow:hover {{ border-color:{COLORS['accent']}; }}
    """


def _btn_primary_qss() -> str:
    hover = COLORS.get('accent_hover', COLORS['accent'])
    return f"""
        QPushButton {{
            background:{COLORS['accent']};
            color:{COLORS['accent_text']};
            border:none; border-radius:8px; padding:4px 18px; font-weight:bold;
        }}
        QPushButton:hover {{ background:{hover}; }}
        QPushButton:disabled {{
            background:{COLORS['border']};
            color:{_muted()};
        }}
    """


def _btn_outline_qss() -> str:
    return f"""
        QPushButton {{
            background:transparent;
            color:{COLORS['text']};
            border:1px solid {COLORS['border']};
            border-radius:8px; padding:4px 18px; font-weight:bold;
        }}
        QPushButton:hover {{
            background:{COLORS.get('card_hover', COLORS['card_bg'])};
            border-color:{COLORS['accent']};
        }}
        QPushButton:disabled {{
            color:{_muted()};
        }}
    """


def _link_qss() -> str:
    return f"""
        QPushButton {{
            color:{COLORS['accent']}; background:transparent; border:none;
            text-decoration:underline; padding:0; font-size:12px; text-align:left;
        }}
        QPushButton:hover {{ color:{COLORS.get('accent_hover', COLORS['accent'])}; }}
    """


def _choice_qss(kind: str) -> str:
    return f"""
        {kind} {{
            background:{COLORS['card_bg']};
            color:{COLORS['text']};
            border:1px solid {COLORS['border']};
            border-radius:8px;
            padding:4px 28px 4px 10px;
            text-align:left;
        }}
        {kind}:hover, {kind}:focus {{ border-color:{COLORS['accent']}; }}
        QComboBox::drop-down {{ border:none; width:0; }}
        QComboBox::down-arrow {{ image:none; width:0; height:0; }}
        QComboBox QAbstractItemView {{
            background:{COLORS['card_bg']};
            color:{COLORS['text']};
            selection-background-color:{COLORS['accent']};
            selection-color:{COLORS.get('accent_text', COLORS['text'])};
            border:1px solid {COLORS['border']};
        }}
    """


def _draw_chevron(widget: QWidget) -> None:
    with QPainter(widget) as p:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(COLORS["text_secondary"]), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x, y = widget.width() - 16, widget.height() / 2
        p.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])


class _Choice(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        _draw_chevron(self)

    def wheelEvent(self, event):
        event.ignore()


class _ChoiceButton(QPushButton):
    def paintEvent(self, event):
        super().paintEvent(event)
        _draw_chevron(self)


class _Row(QFrame):

    def __init__(self, control: QWidget):
        super().__init__()
        self.setObjectName("stRow")
        self._switch = control if isinstance(control, ToggleSwitch) else None

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        switch = self._switch
        if switch is not None and switch.isEnabled() and event.button() == Qt.LeftButton and (
                not switch.geometry().contains(event.position().toPoint())):
            switch.toggle()


class _ThemeToggle(QWidget):
    _BTN_W = 100
    _BTN_H = 32

    def __init__(self, parent: QWidget = None):
        super().__init__(parent)
        self.setFixedHeight(self._BTN_H)

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        self._dark_btn, self._light_btn = QPushButton(), QPushButton()
        for btn in (self._dark_btn, self._light_btn):
            btn.setFixedSize(self._BTN_W, self._BTN_H)
            btn.setCursor(Qt.PointingHandCursor)
            row.addWidget(btn)

        self._dark_btn.clicked.connect(lambda: self._select("dark"))
        self._light_btn.clicked.connect(lambda: self._select("light"))

        self._refresh_styles(state.theme_mode)

    def _select(self, mode: str) -> None:
        if mode == state.theme_mode:
            return
        state.set_theme(mode)
        self._refresh_styles(mode)

    def _refresh_styles(self, active: str) -> None:
        self._dark_btn.setText(t("settings.dark", default="Dark"))
        self._light_btn.setText(t("settings.light", default="Light"))
        for btn, side, on in ((self._dark_btn, "left", active == "dark"), (self._light_btn, "right", active != "dark")):
            colors = (f"background:{COLORS['accent']}; color:{COLORS['accent_text']}; border:1px solid {COLORS['accent']};" if on else
                      f"background:{COLORS['card_bg']}; color:{COLORS['text_secondary']}; border:1px solid {COLORS['border']};")
            hover = "" if on else f"QPushButton:hover {{ background:{COLORS['card_hover']}; color:{COLORS['text']}; }}"
            btn.setStyleSheet(f"""
                QPushButton {{
                    {colors} font-weight:bold; padding:0;
                    border-top-{side}-radius:8px; border-bottom-{side}-radius:8px;
                }}
                {hover}
            """)


def _dress(widget: QWidget, qss: str) -> None:
    if widget.styleSheet() != qss:
        widget.setStyleSheet(qss)


class SettingsTab(QWidget):
    _cache_size_ready = Signal(object, object)
    _cache_cleared = Signal(object, object)
    _cache_limited = Signal()

    def __init__(
        self,
        parent: QWidget,
        main_container=None,
        menu_frame=None,
        menu_buttons: Dict = None,
        switch_view_callback: Callable = None,
        notification_callback: Callable = None,
        **_kwargs,
    ):
        super().__init__(parent)
        self.setStyleSheet(f"background:{COLORS['app_bg']};")

        self._notify_cb          = notification_callback
        self._menu_buttons       = menu_buttons or {}
        self._switch_view_cb     = switch_view_callback

        if not hasattr(state, 'texture_previews_enabled'):
            state.texture_previews_enabled = True

        self._section_labels: list = []
        self._cards: list = []
        self._rows: list = []
        self._row_titles: list = []
        self._row_descs: list = []
        self._row_status: list = []
        self._texts: list = []

        self._cache_deleting = 0
        self._cache_counting = False
        self._cache_recount = False
        self._cache_size = None
        self._cache_size_ready.connect(self._on_cache_size)
        self._cache_cleared.connect(self._on_cache_cleared)
        self._cache_limited.connect(self._on_cache_limited)
        self._cache_timer = QTimer(self)
        self._cache_timer.setInterval(5000)
        self._cache_timer.timeout.connect(
            lambda: None if self._cache_counting else self._refresh_cache_size())
        self._setup_ui()

    _PAGE_WIDTH = 900

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._topbar = QFrame()
        self._topbar.setObjectName("stTopbar")
        self._topbar.setFixedHeight(60)
        top_row = QHBoxLayout(self._topbar)
        top_row.setContentsMargins(20, 0, 20, 0)
        self._main_title = QLabel()
        self._say(self._main_title, lambda: t("settings.title", default="Settings"))
        top_row.addWidget(self._main_title)
        top_row.addStretch()
        outer.addWidget(self._topbar)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self._page = page = QWidget()
        across = QHBoxLayout(page)
        across.setContentsMargins(0, 0, 0, 0)
        column = QWidget()
        column.setMaximumWidth(self._PAGE_WIDTH)
        across.addStretch(1)
        across.addWidget(column, 100)
        across.addStretch(1)
        col = QVBoxLayout(column)
        col.setContentsMargins(20, 20, 20, 20)
        col.setSpacing(12)
        self._scroll.setWidget(page)

        outer.addWidget(self._scroll, 1)

        self._build_general(col)
        self._build_folders(col)
        self._build_preview(col)
        self._build_cache(col)
        self._build_updates(col)
        self._build_advanced(col)
        col.addStretch(1)
        self._populate_limit_combos()

        self._restyle()

    def _build_general(self, col: QVBoxLayout) -> None:
        rows = self._section(col, lambda: t("settings.general", default="General"))

        self._lang_btn = _ChoiceButton()
        self._lang_btn.setFixedHeight(34)
        self._lang_btn.setMinimumWidth(220)
        self._lang_btn.setCursor(Qt.PointingHandCursor)
        self._lang_btn.clicked.connect(self._open_language_selector)
        self._show_language()
        self._setting_row(rows, lambda: t("settings.language", default="Language"), None, self._lang_btn)

        self._theme_toggle = _ThemeToggle()
        self._setting_row(rows, lambda: t("settings.theme", default="Theme"), None, self._theme_toggle)

        self._confirm_save_checkbox = self._switch(state.confirm_on_save, self._on_confirm_save_toggled)
        self._setting_row(
            rows, lambda: t("settings.confirm_on_save", default="Confirm Before Saving"),
            lambda: t("settings.confirm_on_save_desc", default=(
                "Asks every time you save a project, and names the file that will be overwritten.")),
            self._confirm_save_checkbox)

        self._preview_toggle = self._switch(getattr(state, 'texture_previews_enabled', True), self._on_texture_previews_toggled)
        self._setting_row(
            rows, lambda: t("settings.texture_previews", default="Texture Previews (.dds / .png)"),
            lambda: t("settings.texture_previews_desc",
                      default="Show image previews when selecting .dds or .png textures. "
                              "Disable for faster performance with very large files."),
            self._preview_toggle)

        self._discord_toggle = self._switch(is_discord_presence_enabled(), self._on_discord_presence_toggled)
        self._setting_row(
            rows, lambda: t("settings.discord_presence", default="Show on Discord"),
            lambda: t("settings.discord_presence_desc",
                      default="While Discord is open, your Discord profile shows that you are using "
                              "BeamSkin Studio and which car you are making a skin for. Project names "
                              "are never shown."),
            self._discord_toggle)

    def _build_folders(self, col: QVBoxLayout) -> None:
        def name() -> str:
            return t("settings.folders", default="Folders")
        rows = self._section(col, name)
        try:
            from gui.components.path_configuration import PathConfigurationSection
            self._path_section = PathConfigurationSection(self._page, notification_callback=self.show_notification)
            rows.addWidget(self._path_section)
        except Exception as e:
            print(f"[WARNING] PathConfigurationSection unavailable: {type(e).__name__}: {e}")
            missing = QLabel("Path configuration — unavailable in this build")
            self._row_descs.append(missing)
            rows.addWidget(missing)

    def _build_preview(self, col: QVBoxLayout) -> None:
        rows = self._section(col, lambda: t("settings.preview_3d", default="3D preview"))
        if _renderers is not None:
            self._renderer_combo = self._limit_combo(270)
            self._populate_renderer_combo()
            self._renderer_combo.currentIndexChanged.connect(self._on_renderer_changed)
            self._renderer_status = self._setting_row(
                rows, lambda: _tf("settings.preview_renderer", "3D Preview Renderer"),
                lambda: _tf("settings.preview_renderer_desc", (
                    "Automatic picks the best working renderer and switches by itself if one "
                    "fails. Choose a specific one to force it, for example if Automatic picked "
                    "something slower than your system can do.")),
                self._renderer_combo, more=True)
            self._refresh_renderer_status()

        self._ram_combo = self._limit_combo()
        self._ram_combo.currentIndexChanged.connect(self._on_ram_limit_changed)
        self._setting_row(rows, self._ram_title, self._ram_desc_text, self._ram_combo)

        self._vram_combo = self._limit_combo()
        self._vram_combo.currentIndexChanged.connect(self._on_vram_limit_changed)
        self._vram_usage_lbl = self._setting_row(rows, self._vram_title, self._vram_desc_text, self._vram_combo, more=True)

    def _build_cache(self, col: QVBoxLayout) -> None:
        rows = self._section(col, lambda: self._cache_text("cache", "Cache"))
        self._cache_clear_btn = QPushButton(self._cache_text("cache_clear", "Clear cache"))
        self._cache_clear_btn.setMinimumHeight(34)
        self._cache_clear_btn.setCursor(Qt.PointingHandCursor)
        self._cache_clear_btn.clicked.connect(self._on_clear_cache)
        self._cache_size_lbl = self._setting_row(
            rows, lambda: self._cache_text("cache_files", "Stored files"), self._cache_desc_text, self._cache_clear_btn, more=True)

        self._disk_combo = self._limit_combo()
        self._disk_combo.currentIndexChanged.connect(self._on_disk_limit_changed)
        self._setting_row(rows, self._disk_title, self._disk_desc_text, self._disk_combo)

    def _build_updates(self, col: QVBoxLayout) -> None:
        rows = self._section(col, lambda: t("settings.updates", default="Updates"))
        try:
            from core.updater import CURRENT_VERSION as _cv
        except Exception as _exc:
            print(f"[WARNING] _build_updates: {type(_exc).__name__}: {_exc}")
            _cv = 'unknown'
        self._ver_value = QLabel(_cv)
        self._ver_value.setAlignment(Qt.AlignCenter)

        self._changelog_btn = QPushButton()
        self._say(self._changelog_btn, lambda: t("settings.view_changelog", default="Changelog History"))
        self._changelog_btn.clicked.connect(self._on_view_changelog)
        self._check_update_btn = QPushButton()
        self._say(self._check_update_btn, self._check_text)
        self._check_update_btn.clicked.connect(self._on_check_for_updates)

        side = QWidget()
        row = QHBoxLayout(side)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        for button in (self._changelog_btn, self._check_update_btn):
            button.setMinimumHeight(34)
            button.setCursor(Qt.PointingHandCursor)
            row.addWidget(button)
        self._setting_row(rows, lambda: t("settings.current_version", default="Current version"), None, side, beside=self._ver_value)

        self._skip_container = QWidget()
        skip_row = QHBoxLayout(self._skip_container)
        skip_row.setContentsMargins(14, 0, 14, 0)
        skip_row.setSpacing(8)
        self._skip_lbl = QLabel("")
        self._row_descs.append(self._skip_lbl)
        self._skip_clear_btn = QPushButton()
        self._say(self._skip_clear_btn, lambda: t("settings.clear_skipped", default="Clear"))
        self._skip_clear_btn.setCursor(Qt.PointingHandCursor)
        self._skip_clear_btn.clicked.connect(self._on_clear_skipped_version)
        skip_row.addWidget(self._skip_lbl)
        skip_row.addWidget(self._skip_clear_btn)
        skip_row.addStretch(1)
        rows.addWidget(self._skip_container)
        self._refresh_skip_indicator()

    def _build_advanced(self, col: QVBoxLayout) -> None:
        rows = self._section(col, lambda: t("settings.advanced", default="Advanced"))

        self._report_btn = QPushButton()
        self._say(self._report_btn, lambda: t("problem_report.create", default="Create report"))
        self._report_btn.setMinimumHeight(34)
        self._report_btn.setCursor(Qt.PointingHandCursor)
        self._report_btn.clicked.connect(self._on_report)
        self._log_open_btn = QPushButton()
        self._say(self._log_open_btn, lambda: t("settings.open_log", default="Open the log"))
        self._log_open_btn.setCursor(Qt.PointingHandCursor)
        self._log_open_btn.clicked.connect(self._open_log)
        self._setting_row(
            rows, lambda: t("problem_report.title", default="Report a problem"),
            lambda: t("problem_report.settings_desc", default=(
                "Makes one file with everything needed to find out what went wrong. You choose where to send it.")),
            self._report_btn, under=self._log_open_btn)

        self._debug_checkbox = self._switch(False, self._on_debug_toggled)
        self._setting_row(
            rows, lambda: t("settings.debug_mode", default="Debug mode"),
            lambda: t("settings.debug_mode_desc", default="Opens a window with the app's log, to find out what went wrong."),
            self._debug_checkbox)

        self._testing_checkbox = self._switch(state.testing_mode, self._on_testing_toggled)
        self._setting_row(
            rows, lambda: t("settings.testing", default="Developer Testing Mode"),
            lambda: t("settings.testing_desc", default=(
                "For developers: adds a “Testing” page that tries every kind of skin on every vehicle, checks the "
                "exported files and takes pictures of them in BeamNG.drive.")),
            self._testing_checkbox)

    def _say(self, widget, text) -> None:
        self._texts.append((widget, text))
        widget.setText(text())

    @staticmethod
    def _switch(on: bool, changed) -> ToggleSwitch:
        switch = ToggleSwitch()
        switch.setChecked(bool(on))
        switch.stateChanged.connect(changed)
        return switch

    @staticmethod
    def _put(switch: ToggleSwitch, on: bool) -> None:
        switch.blockSignals(True)
        switch.setChecked(bool(on))
        switch.blockSignals(False)

    def _section(self, col: QVBoxLayout, name) -> QVBoxLayout:
        card = QFrame()
        card.setObjectName("stCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(10, 10, 10, 12)
        lay.setSpacing(8)
        self._cards.append(card)
        header = QHBoxLayout()
        header.setContentsMargins(6, 6, 6, 4)
        header.setSpacing(8)
        marker = QFrame()
        marker.setFixedSize(3, 16)
        marker.setObjectName("stMarker")
        header.addWidget(marker)
        label = QLabel()
        self._say(label, name)
        self._section_labels.append(label)
        header.addWidget(label, 1)
        lay.addLayout(header)
        col.addWidget(card)
        return lay

    def _setting_row(self, rows: QVBoxLayout, title, desc, control: QWidget, more: bool = False,
                     beside: QWidget = None, under: QWidget = None):
        row = _Row(control)
        h = QHBoxLayout(row)
        h.setContentsMargins(14, 10, 14, 10)
        h.setSpacing(14)
        text_col = QVBoxLayout()
        text_col.setSpacing(3)
        title_lbl = QLabel()
        self._say(title_lbl, title)
        self._row_titles.append(title_lbl)
        if beside is None:
            text_col.addWidget(title_lbl)
        else:
            line = QHBoxLayout()
            line.setSpacing(10)
            line.addWidget(title_lbl)
            line.addWidget(beside)
            line.addStretch(1)
            text_col.addLayout(line)
        if desc is not None:
            desc_lbl = QLabel()
            desc_lbl.setWordWrap(True)
            self._say(desc_lbl, desc)
            self._row_descs.append(desc_lbl)
            text_col.addWidget(desc_lbl)
        status = None
        if more:
            status = QLabel()
            status.setWordWrap(True)
            self._row_status.append(status)
            text_col.addWidget(status)
        if under is not None:
            text_col.addWidget(under, 0, Qt.AlignLeft)
        h.addLayout(text_col, 1)
        h.addWidget(control, 0, Qt.AlignVCenter)
        self._rows.append(row)
        rows.addWidget(row)
        return status

    def _restyle(self):
        _dress(self, f"background:{COLORS['app_bg']};")
        _dress(self._topbar, f"""
            QFrame#stTopbar {{
                background-color:{COLORS.get('topbar_bg', COLORS['frame_bg'])};
                border-bottom:1px solid {COLORS['border']};
            }}
        """)
        _dress(self._main_title, _lbl_qss(size=20, bold=True))
        _dress(self._scroll, f"""
            QScrollArea {{ background:{COLORS['app_bg']}; border:none; }}
        """)
        _dress(self._page, f"background:{COLORS['app_bg']};")

        for card in self._cards:
            _dress(card, _panel_qss("stCard"))
        for row in self._rows:
            _dress(row, _row_qss())
        for lbl in self._row_titles:
            _dress(lbl, _lbl_qss(size=14, bold=True))
        for lbl in self._row_descs:
            _dress(lbl, _lbl_qss("text_secondary", 12))
        for lbl in self._row_status:
            _dress(lbl, _lbl_qss("text", 12))
        for lbl in self._section_labels:
            _dress(lbl, _lbl_qss(size=15, bold=True))
        for box in (self._disk_combo, self._ram_combo, self._vram_combo, getattr(self, "_renderer_combo", None)):
            if box is not None:
                _dress(box, _choice_qss("QComboBox"))
        _dress(self._lang_btn, _choice_qss("QPushButton"))
        for button in (self._cache_clear_btn, self._changelog_btn, self._report_btn):
            _dress(button, _btn_outline_qss())
        _dress(self._check_update_btn, _btn_primary_qss())
        _dress(self._ver_value, _lbl_qss("accent", 14, bold=True))
        for button in (self._skip_clear_btn, self._log_open_btn):
            _dress(button, _link_qss())
        for holder in (self._skip_container, self._check_update_btn.parentWidget()):
            _dress(holder, "background:transparent;")
        for m in self.findChildren(QFrame, "stMarker"):
            _dress(m, f"background:{COLORS['accent']};border:none;border-radius:1px;")
        self._theme_toggle._refresh_styles(state.theme_mode)

    def _show_language(self) -> None:
        info = get_available_languages().get(get_current_language(), {"native": "English"})
        native, name = info.get("native", "English"), info.get("name", "")
        self._lang_btn.setText(native if not name or name == native or native in name else f"{native} ({name})")

    def _renderer_label(self, rid: str) -> str:
        known = {_renderers.AUTO: ("renderer_auto", "Automatic (recommended)"), _renderers.GL: ("renderer_gl", "OpenGL (graphics card)"),
                 _renderers.GL_SOFTWARE: ("renderer_software", "OpenGL (without the graphics card, slow)"),
                 _renderers.WGPU_AUTO: ("renderer_native", "Best for this computer (wgpu)")}
        return _tf(f"settings.{known[rid][0]}", known[rid][1]) if rid in known else _renderers.label_for(rid)

    def _renderer_tip(self, opt) -> str:
        known = {
            _renderers.AUTO: ("renderer_auto_tip", "Shows materials and light as in the game where the computer can do it, and "
                                                   "uses the simpler OpenGL preview where it can't."),
            _renderers.GL: ("renderer_gl_tip", "The simpler preview, drawn by the graphics card. Needs a restart."),
            _renderers.GL_SOFTWARE: ("renderer_software_tip", "Works on every computer, also over remote desktop or with broken "
                                                              "graphics drivers. Needs a restart."),
            _renderers.WGPU_AUTO: ("renderer_native_tip", "Direct3D 12, Vulkan or Metal, whichever fits this computer.")}
        tip = _tf(f"settings.{known[opt.id][0]}", known[opt.id][1]) if opt.id in known else ""
        missing = "" if opt.available else _tf(
            "settings.preview_renderer_wgpu", "Direct3D 12 / Vulkan / Metal need the optional package: pip install wgpu")
        return "\n".join(part for part in (tip, missing) if part)

    def _populate_renderer_combo(self):
        combo = self._renderer_combo
        combo.blockSignals(True)
        combo.clear()
        for opt in _renderers.list_options():
            label = self._renderer_label(opt.id)
            combo.addItem(label if opt.available else _tf("settings.renderer_missing", "{name} (not available)", name=label), opt.id)
            i = combo.count() - 1
            combo.setItemData(i, self._renderer_tip(opt) or None, Qt.ToolTipRole)
            if not opt.available:
                item = combo.model().item(i)
                if item is not None:
                    item.setEnabled(False)
        idx = combo.findData(_renderers.get_preference())
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        combo.blockSignals(False)

    def _refresh_renderer_status(self):
        if _renderers is None or not hasattr(self, "_renderer_status"):
            return
        pref = _renderers.get_preference()
        active = _renderers.get_active()
        last = _renderers.get_last()
        lines = []
        lines.append(
            _tf("settings.preview_renderer_active", "In use: {name}", name=active)
            if active else
            _tf("settings.preview_renderer_last", "Last used: {name}", name=last["name"])
            if last.get("name") and last.get("setting") == pref else
            _tf("settings.preview_renderer_idle",
                "In use: not detected yet, open the 3D preview to see it."))
        if pref == _renderers.AUTO:
            lines.append(_tf("settings.preview_renderer_auto_note",
                             "Automatic mode: falls back to another renderer if one fails."))
        else:
            lines.append(_tf("settings.preview_renderer_forced_note",
                             "Forced: {name}. No automatic fallback, switch back to "
                             "Automatic if the preview stays blank.",
                             name=self._renderer_label(pref)))
        if _renderers.restart_required(pref):
            lines.append(_tf("settings.preview_renderer_restart",
                             "Restart BeamSkin Studio to apply the OpenGL mode change."))
        if not _renderers.wgpu_installed():
            lines.append(_tf("settings.preview_renderer_wgpu",
                             "Direct3D 12 / Vulkan / Metal need the optional package: pip install wgpu"))
        self._renderer_status.setText("\n".join(lines))

    def _on_renderer_changed(self, index: int):
        rid = self._renderer_combo.itemData(index)
        if not rid or _renderers is None:
            return
        print(f"[DEBUG] _on_renderer_changed: 3D preview renderer -> {rid}")
        restart = _renderers.set_preference(rid)
        label = self._renderer_label(rid)
        if restart:
            self.show_notification(
                "warning",
                _tf("settings.preview_renderer_saved_restart",
                    "{name} saved. Restart BeamSkin Studio to apply it.", name=label))
        else:
            self.show_notification(
                "success",
                _tf("settings.preview_renderer_saved",
                    "3D preview renderer set to {name}.", name=label))
        self._refresh_renderer_status()
        QTimer.singleShot(800, self._refresh_renderer_status)

    _DISK_CHOICES = (-1, 1, 2, 3, 5, 10, 15, 20, 30, 50, 75, 100, 0)
    _RAM_CHOICES = (0, 256, 512, 768, 1024, 1536, 2048, 3072, 4096, 6144,
                    8192, 12288, 16384, 24576, 32768)
    _VRAM_CHOICES = (0, 256, 512, 768, 1024, 1536, 2048, 3072, 4096, 5120, 6144,
                     8192, 10240, 12288, 16384, 20480, 24576)

    @staticmethod
    def _cache_text(key: str, default: str, **kw) -> str:
        return _tf(f"settings.{key}", default, **kw)

    def _disk_title(self) -> str:
        return self._cache_text("cache_disk_limit", "Cache size limit")

    def _ram_title(self) -> str:
        return self._cache_text("ram_limit", "3D preview memory")

    def _vram_title(self) -> str:
        return self._cache_text("vram_limit", "3D preview video memory")

    def _cache_desc_text(self) -> str:
        return self._cache_text(
            "cache_desc",
            "Game and mod files the 3D preview and UV exporter extracted or read, kept in the temp "
            "folder so vehicles load faster next time. Clearing it is safe: the next load of each "
            "vehicle takes longer while it fills again.")

    def _disk_desc_text(self) -> str:
        return self._cache_text(
            "cache_disk_limit_desc",
            "Space the cache may take. When it's full, the files used longest ago are removed first. "
            "Files used in the last hour always stay. Off keeps nothing between sessions: every "
            "vehicle loads like the first time, and the files needed while the app runs are deleted "
            "when it closes.")

    def _ram_desc_text(self) -> str:
        return self._cache_text(
            "ram_limit_desc",
            "Memory the 3D preview keeps for parsed vehicle models and for textures waiting for the "
            "graphics card. A lower limit uses less memory and loads a bit slower. The preview looks "
            "the same.")

    def _vram_desc_text(self) -> str:
        return self._cache_text(
            "vram_limit_desc",
            "Video memory for the 3D preview's textures (Direct3D 12 / Vulkan renderers). If a vehicle "
            "needs more, all its textures are shown at half resolution, or a quarter, until they fit. "
            "No limit always shows them at full resolution.")

    @staticmethod
    def _limit_combo(width: int = 220) -> QComboBox:
        combo = _Choice()
        combo.setFixedSize(width, 34)
        combo.setCursor(Qt.PointingHandCursor)
        combo.setMaxVisibleItems(12)
        return combo

    def _populate_limit_combos(self):
        from core.cache_files import format_size
        from core.model_preview import limits
        try:
            from core.settings import (get_cache_disk_limit_gb, get_preview_ram_limit_mb,
                                       get_preview_vram_limit_mb)
        except ImportError:
            return
        none = self._cache_text("limit_none", "No limit")

        def size_mb(v: int) -> str:
            return f"{v} MB" if v < 1024 else f"{v / 1024:g} GB"

        installed = limits.physical_memory() // (1024 * 1024)
        ram_choices = tuple(v for v in self._RAM_CHOICES if not installed or v < installed)
        specs = (
            (self._disk_combo, self._DISK_CHOICES, get_cache_disk_limit_gb(),
             lambda v: (none if v == 0 else self._cache_text("cache_off", "Off") if v < 0
                        else f"{v} GB")),
            (self._ram_combo, ram_choices, get_preview_ram_limit_mb(),
             lambda v: (self._cache_text("limit_auto", "Automatic ({size})",
                                         size=format_size(limits.auto_ram_bytes()))
                        if v == 0 else size_mb(v))),
            (self._vram_combo, self._VRAM_CHOICES, get_preview_vram_limit_mb(),
             lambda v: none if v == 0 else size_mb(v)),
        )
        for combo, choices, current, label in specs:
            combo.blockSignals(True)
            combo.clear()
            values = list(choices) if current in choices else sorted(set(choices) | {current},
                                                                     key=lambda v: (v == 0, v))
            for value in values:
                combo.addItem(label(value), value)
            combo.setCurrentIndex(max(0, combo.findData(current)))
            combo.blockSignals(False)

    def _limit_saved(self, title: str, combo: QComboBox):
        self.show_notification("success", self._cache_text(
            "limit_saved", "{name} set to {value}.", name=title, value=combo.currentText()))

    def _on_disk_limit_changed(self, index: int):
        value = self._disk_combo.itemData(index)
        if value is None:
            return
        from core.settings import set_cache_disk_limit_gb
        set_cache_disk_limit_gb(int(value))
        self._limit_saved(self._disk_title(), self._disk_combo)
        self._show_cache_deleting()

        def run():
            try:
                if int(value) < 0:
                    from core.cache_files import clear_cache
                    clear_cache()
                else:
                    from core.model_preview.disk_cache import trim
                    trim()
            except Exception as e:
                print(f"[WARNING] cache limit: {type(e).__name__}: {e}")
            self._cache_limited.emit()

        import threading
        threading.Thread(target=run, name="cache-limit", daemon=True).start()

    def _on_cache_limited(self):
        self._cache_deleting -= 1
        self._refresh_cache_size()

    def _show_cache_deleting(self):
        self._cache_deleting += 1
        self._cache_clear_btn.setEnabled(False)
        self._cache_size_lbl.setText(self._cache_text("cache_size_counting", "Working out the size…"))

    def _on_ram_limit_changed(self, index: int):
        value = self._ram_combo.itemData(index)
        if value is None:
            return
        from core.settings import set_preview_ram_limit_mb
        set_preview_ram_limit_mb(int(value))
        self._limit_saved(self._ram_title(), self._ram_combo)

    def _on_vram_limit_changed(self, index: int):
        value = self._vram_combo.itemData(index)
        if value is None:
            return
        from core.settings import set_preview_vram_limit_mb
        set_preview_vram_limit_mb(int(value))
        self._limit_saved(self._vram_title(), self._vram_combo)
        try:
            from gui.components.wgpu_viewport import limits_changed
            limits_changed()
        except Exception as e:
            print(f"[WARNING] VRAM limit: {type(e).__name__}: {e}")
        QTimer.singleShot(1500, self._refresh_vram_usage)

    def _refresh_vram_usage(self):
        if not hasattr(self, "_vram_usage_lbl"):
            return
        usage = []
        try:
            import sys
            if "gui.components.wgpu_viewport" in sys.modules:
                usage = sys.modules["gui.components.wgpu_viewport"].texture_usage()
        except Exception as e:
            print(f"[WARNING] VRAM usage: {type(e).__name__}: {e}")
        if not usage:
            self._vram_usage_lbl.setText(self._cache_text(
                "vram_usage_none", "Open the 3D preview to see how much video memory its textures need."))
            return
        from core.cache_files import format_size
        need, skip = max(usage)
        if skip:
            text = self._cache_text(
                "vram_usage_reduced",
                "Open 3D preview: its textures need {size} at full resolution, shown at 1/{scale} "
                "resolution to fit the limit.", size=format_size(need), scale=2 ** skip)
        else:
            text = self._cache_text(
                "vram_usage", "Open 3D preview: its textures need {size} at full resolution.",
                size=format_size(need))
        self._vram_usage_lbl.setText(text)

    def _refresh_cache_size(self):
        if not hasattr(self, "_cache_size_lbl") or self._cache_deleting:
            return
        if self._cache_counting:
            self._cache_recount = True
            return
        self._cache_counting = True
        if self._cache_size is None:
            self._cache_size_lbl.setText(self._cache_text("cache_size_counting", "Working out the size…"))

        def run():
            try:
                from core.cache_files import cache_size
                size, count = cache_size()
            except Exception as e:
                print(f"[WARNING] cache size: {type(e).__name__}: {e}")
                size, count = None, None
            self._cache_size_ready.emit(size, count)

        import threading
        threading.Thread(target=run, name="cache-size", daemon=True).start()

    def _on_cache_size(self, size, count):
        self._cache_counting = False
        again, self._cache_recount = self._cache_recount, False
        if self._cache_deleting:
            return
        if again:
            self._refresh_cache_size()
            return
        if size is None:
            self._cache_size = None
            self._cache_size_lbl.setText("")
            self._cache_clear_btn.setEnabled(True)
            return
        from core.cache_files import format_size
        self._cache_size = int(size)
        self._cache_size_lbl.setText(self._cache_text(
            "cache_size", "Using {size} in {count} files.", size=format_size(size), count=f"{count:,}"))
        self._cache_clear_btn.setEnabled(size > 0)

    def _on_clear_cache(self):
        if self._cache_deleting:
            return
        from core.cache_files import format_size
        from gui.confirmation_dialog import askyesno
        size = self._cache_size
        if not askyesno(
                self, self._cache_text("cache_clear_title", "Clear the cache?"),
                self._cache_text("cache_clear_confirm",
                                 "The cache uses {size}. Vehicles you open next load slower while it "
                                 "fills again.", size=format_size(size or 0)),
                COLORS, icon="🧹", danger=True):
            return
        self._show_cache_deleting()
        self._cache_clear_btn.setText(self._cache_text("cache_clearing", "Clearing…"))

        def run():
            try:
                from core.cache_files import clear_cache
                freed, kept = clear_cache()
            except Exception as e:
                print(f"[WARNING] clear cache: {type(e).__name__}: {e}")
                freed, kept = 0, 0
            self._cache_cleared.emit(freed, kept)

        import threading
        threading.Thread(target=run, name="cache-clear", daemon=True).start()

    def _on_cache_cleared(self, freed, kept):
        from core.cache_files import format_size
        self._cache_deleting -= 1
        self._cache_clear_btn.setText(self._cache_text("cache_clear", "Clear cache"))
        if kept:
            text = self._cache_text("cache_cleared_kept",
                                    "Cache cleared, {size} freed. {kept} stays because the 3D preview "
                                    "is using it right now.", size=format_size(freed), kept=format_size(kept))
        else:
            text = self._cache_text("cache_cleared", "Cache cleared, {size} freed.", size=format_size(freed))
        self.show_notification("success", text)
        self._refresh_cache_size()

    def _check_text(self) -> str:
        return (t("settings.check_for_updates", default="Check for Updates") if self._check_update_btn.isEnabled() else
                t("settings.checking_updates", default="Checking…"))

    def _on_check_for_updates(self):
        print("[DEBUG] SettingsTab._on_check_for_updates: triggered by user")
        self._check_update_btn.setEnabled(False)
        self._check_update_btn.setText(self._check_text())

        def _done():
            self._check_update_btn.setEnabled(True)
            self._check_update_btn.setText(self._check_text())
            self._refresh_skip_indicator()

        try:
            from core.updater import check_for_updates_manual
            check_for_updates_manual(on_done=_done)
        except Exception as e:
            print(f"[WARNING] check_for_updates_manual unavailable: {e}")
            self.show_notification("error", t("settings.update_check_failed", default="Checking for updates failed.") + " " + describe(e))
            _done()

    def _on_view_changelog(self):
        print("[DEBUG] SettingsTab._on_view_changelog: opening changelog history")
        from PySide6.QtWidgets import QToolTip
        QToolTip.hideText()
        QTimer.singleShot(50, self._open_changelog_browser)

    def _open_changelog_browser(self):
        try:
            from gui.components.changelog_dialog import show_changelog_browser
            show_changelog_browser(self.window())
        except Exception as e:
            print(f"[WARNING] show_changelog_browser unavailable: {e}")
            self.show_notification("error", t("settings.changelog_failed", default="The changelog couldn’t be opened.") + " " + describe(e))

    def _on_clear_skipped_version(self):
        print("[DEBUG] SettingsTab._on_clear_skipped_version: clearing skipped version")
        try:
            from core.updater import set_skipped_version
            set_skipped_version("")
        except Exception as e:
            print(f"[WARNING] set_skipped_version unavailable: {e}")
        self._refresh_skip_indicator()
        self.show_notification(
            "success",
            t("settings.skipped_cleared", default="Skipped version cleared — updates will be shown again.")
        )

    def _refresh_skip_indicator(self):
        try:
            from core.updater import get_skipped_version
            skipped = get_skipped_version()
        except Exception as _exc:
            print(f"[WARNING] _refresh_skip_indicator: {type(_exc).__name__}: {_exc}")
            skipped = ''
        if skipped:
            self._skip_lbl.setText(
                t("settings.skipped_version", skipped=skipped,
                  default=f"Skipped version: {skipped}")
            )
            self._skip_container.show()
        else:
            self._skip_container.hide()

    def _on_debug_toggled(self, checked: bool):
        print(f"[DEBUG] _on_debug_toggled: debug mode -> {checked}")
        if toggle_debug_mode is None:
            return
        root_app = self._find_root_app()
        if root_app:
            toggle_debug_mode(
                root_app, state.colors,
                on_close=lambda: (
                self._debug_checkbox.blockSignals(True),
                self._debug_checkbox.setChecked(False),
                self._debug_checkbox.blockSignals(False),
            ))


    def _on_report(self):
        from gui.components.report_dialog import open_report
        open_report(self)

    def _open_log(self):
        import os
        import tempfile
        from utils import session_log
        path = os.path.join(tempfile.gettempdir(), "BeamSkinStudio_log.txt")
        try:
            from core.problem_report import clean
            with open(path, "w", encoding="utf-8") as f:
                f.write(clean(session_log.text()))
            opened = QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        except OSError as e:
            print(f"[WARNING] _open_log: {type(e).__name__}: {e}")
            opened = False
        if not opened:
            self.show_notification("error", t("settings.log_open_failed", default="The log couldn’t be opened."))

    def _on_testing_toggled(self, checked: bool):
        print(f"[DEBUG] _on_testing_toggled: testing mode -> {checked}")
        state.set_testing_mode(checked)


    def _on_confirm_save_toggled(self, checked: bool):
        print(f"[DEBUG] _on_confirm_save_toggled: confirm_on_save -> {checked}")
        state.set_confirm_on_save(checked)


    def _on_discord_presence_toggled(self, checked: bool):
        set_discord_presence_enabled(checked)
        try:
            from core.discord_presence import presence
            presence().set_enabled(checked)
        except Exception as e:
            print(f"[WARNING] _on_discord_presence_toggled: {type(e).__name__}: {e}")

    def _on_texture_previews_toggled(self, checked: bool):
        print(f"[DEBUG] _on_texture_previews_toggled: previews enabled -> {checked}")
        state.set_texture_previews_enabled(checked)


    def _open_language_selector(self):
        print("[DEBUG] _open_language_selector: opening language picker dialog")
        available = get_available_languages()
        current   = get_current_language()
        dlg = _LanguageSelectorDialog(self, available, current)
        if dlg.exec():
            new_lang = dlg.selected_lang
            if new_lang != current:
                ok = set_language(new_lang)
                if ok:
                    lang_info = available.get(new_lang, {"native": new_lang})
                    self._refresh_all_ui()
                    self.show_notification(
                        "success",
                        t("settings.language_changed", language=lang_info.get("native", new_lang))
                    )
                else:
                    self.show_notification(
                        "error",
                        t("settings.language_change_failed",
                          name=available.get(new_lang, {}).get("native", new_lang)))


    def show_notification(self, type: str, message: str):
        print(f"[DEBUG] show_notification: [{type}] {message!r}")
        if self._notify_cb:
            self._notify_cb(message, type)
        else:
            from gui.confirmation_dialog import InfoDialog
            title = {
                "error":   t("common.error", default="Error"),
                "warning": t("common.warning", default="Warning"),
            }.get(type, t("common.info", default="Info"))
            InfoDialog(self, title, message, COLORS,
                       type=type if type in ("error", "warning", "success") else "info").exec()


    def _find_root_app(self):
        from PySide6.QtWidgets import QApplication
        for w in QApplication.topLevelWidgets():
            if hasattr(w, "tabs"):
                return w
        widget = self.parent()
        for _ in range(15):
            if widget is None:
                break
            if hasattr(widget, "tabs"):
                return widget
            widget = widget.parent()
        return None

    def _refresh_all_ui(self):
        root = self._find_root_app()
        if not root:
            return

        if hasattr(root, "_refresh_all_tabs"):
            try:
                root._refresh_all_tabs()
                return
            except Exception as e:
                print(f"[WARNING] _refresh_all_ui delegation failed: {e}")

        if hasattr(root, "tabs"):
            for name, tab in root.tabs.items():
                if hasattr(tab, "refresh_ui"):
                    try:
                        tab.refresh_ui()
                    except Exception as e:
                        print(f"[ERROR] refresh_ui {name}: {e}")
        if hasattr(root, "topbar"):
            try:
                root.topbar.refresh_ui()
            except Exception as _exc:
                print(f"[WARNING] _refresh_all_ui: {type(_exc).__name__}: {_exc}")
        if hasattr(root, "sidebar"):
            try:
                root.sidebar.refresh_ui(
                    getattr(root, "_add_vehicle_from_sidebar", None)
                )
                gen = root.tabs.get("generator") if hasattr(root, "tabs") else None
                if gen and hasattr(gen, "set_sidebar_references"):
                    gen.set_sidebar_references(
                        root.sidebar._mod_entry,
                        root.sidebar._author_entry,
                    )
            except Exception as _exc:
                print(f"[WARNING] _refresh_all_ui: {type(_exc).__name__}: {_exc}")

    def showEvent(self, event):
        super().showEvent(event)
        self._refresh_renderer_status()
        self._refresh_vram_usage()
        self._refresh_cache_size()
        self._cache_timer.start()
        if hasattr(self, "_path_section") and hasattr(self._path_section, "reload_paths"):
            try:
                self._path_section.reload_paths()
            except Exception as e:
                print(f"[WARNING] path reload on show: {e}")


    def hideEvent(self, event):
        super().hideEvent(event)
        self._cache_timer.stop()

    def refresh_ui(self):
        for widget, text in self._texts:
            widget.setText(text())
        self._show_language()
        self._restyle()
        self._put(self._preview_toggle, getattr(state, 'texture_previews_enabled', True))
        self._put(self._testing_checkbox, state.testing_mode)
        self._put(self._confirm_save_checkbox, state.confirm_on_save)
        if hasattr(self, "_path_section"):
            try:
                self._path_section.refresh_ui()
            except Exception as e:
                print(f"[WARNING] PathConfigurationSection.refresh_ui: {type(e).__name__}: {e}")
        if hasattr(self, "_renderer_combo"):
            self._populate_renderer_combo()
            self._refresh_renderer_status()
        self._populate_limit_combos()
        self._refresh_vram_usage()
        if not self._cache_deleting:
            self._cache_clear_btn.setText(self._cache_text("cache_clear", "Clear cache"))
        self._cache_size = None
        self._refresh_cache_size()
        self._refresh_skip_indicator()


class _LanguageSelectorDialog:
    def __init__(self, parent: QWidget, available: dict, current: str):
        from PySide6.QtWidgets import (
            QDialog, QScrollArea, QVBoxLayout,
            QLineEdit, QWidget, QPushButton
        )

        self.selected_lang = current
        self._dialog = QDialog(parent, Qt.Dialog | Qt.FramelessWindowHint)
        self._dialog.setWindowTitle(t("settings.select_language_title"))
        self._dialog.setModal(True)
        self._dialog.resize(480, 520)
        self._dialog.setAttribute(Qt.WA_TranslucentBackground)
        self._dialog.setStyleSheet("")

        frame = QFrame(self._dialog)
        frame.setObjectName("langFrame")
        frame.setStyleSheet(f"""
            QFrame#langFrame {{
                background:{COLORS['app_bg']};
                color:{COLORS['text']};
                border:1px solid {COLORS['border']};
                border-radius:12px;
            }}
        """)
        wrapper = QVBoxLayout(self._dialog)
        wrapper.setContentsMargins(0, 0, 0, 0)
        wrapper.addWidget(frame)

        col = QVBoxLayout(frame)
        col.setContentsMargins(16, 16, 16, 16)
        col.setSpacing(10)

        title_row = QHBoxLayout()
        title_row.setContentsMargins(4, 0, 4, 0)
        title_row.setSpacing(8)
        marker = QFrame()
        marker.setFixedSize(3, 18)
        marker.setStyleSheet(
            f"background:{COLORS['accent']};border:none;border-radius:1px;"
        )
        title_row.addWidget(marker)
        title = QLabel(t("settings.select_language_title"))
        title.setStyleSheet(_lbl_qss(size=18, bold=True))
        title_row.addWidget(title)
        title_row.addStretch()
        col.addLayout(title_row)

        search = QLineEdit()
        search.setPlaceholderText(t("language_selection.search", default="Search languages…"))
        search.setFixedHeight(36)
        search.setFont(font(12))
        search.setStyleSheet(f"""
            QLineEdit {{
                background:{COLORS['frame_bg']};
                color:{COLORS['text']};
                border:1px solid {COLORS['border']};
                border-radius:8px;
                padding:4px 10px;
                selection-background-color:{COLORS['accent']};
            }}
            QLineEdit:focus {{ border-color:{COLORS.get('border_focus', COLORS['accent'])}; }}
        """)
        col.addWidget(search)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll_area.setStyleSheet(
            "QScrollArea { background:transparent; border:none; }"
        )
        scroll_content = QWidget()
        scroll_content.setStyleSheet(f"background:{COLORS['app_bg']};")
        self._list_col = QVBoxLayout(scroll_content)
        self._list_col.setContentsMargins(0, 0, 0, 0)
        self._list_col.setSpacing(6)
        scroll_area.setWidget(scroll_content)
        col.addWidget(scroll_area, 1)

        self._available = available
        self._current   = current
        self._build_list("")
        search.textChanged.connect(self._build_list)

        cancel_btn = QPushButton(t("common.cancel"))
        cancel_btn.setFont(font(12, "bold"))
        cancel_btn.setFixedHeight(36)
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.setStyleSheet(_btn_outline_qss())
        cancel_btn.clicked.connect(self._dialog.reject)
        col.addWidget(cancel_btn)

    def _build_list(self, filter_text: str = ""):
        while self._list_col.count():
            item = self._list_col.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        ft = filter_text.lower()
        sorted_langs = sorted(
            self._available.items(),
            key=lambda x: x[1].get("native", "")
        )
        for lang_code, lang_info in sorted_langs:
            native = lang_info.get("native", lang_code)
            name   = lang_info.get("name", "")
            if ft and ft not in native.lower() and ft not in name.lower():
                continue
            is_current = (lang_code == self._current)
            btn = QPushButton(
                f"  {native}" + (f"  ({name})" if name and name != native else "")
                + ("  ✓" if is_current else "")
            )
            btn.setFont(font(13, "bold" if is_current else "normal"))
            btn.setFixedHeight(44)
            btn.setCursor(Qt.PointingHandCursor)
            bg     = COLORS['accent'] if is_current else COLORS['frame_bg']
            hover  = COLORS['accent_hover'] if is_current else COLORS.get('card_hover', COLORS['card_bg'])
            fg     = COLORS['accent_text'] if is_current else COLORS['text']
            border = COLORS['accent'] if is_current else COLORS['border']
            btn.setStyleSheet(f"""
                QPushButton {{
                    background:{bg};
                    color:{fg};
                    border-radius:8px;
                    border:1px solid {border};
                    text-align:left;
                    padding:0 12px;
                }}
                QPushButton:hover {{
                    background:{hover};
                    border-color:{COLORS['accent']};
                }}
            """)
            _lc = lang_code
            btn.clicked.connect(lambda checked=False, lc=_lc: self._select(lc))
            self._list_col.addWidget(btn)

        if self._list_col.count() == 0:
            empty = QLabel(t("settings.no_languages"))
            empty.setFont(font(13))
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet(
                f"color:{COLORS['text_secondary']};background:transparent;padding:20px;"
            )
            self._list_col.addWidget(empty)

        self._list_col.addStretch(1)

    def _select(self, lang_code: str):
        self.selected_lang = lang_code
        self._dialog.accept()

    def exec(self) -> bool:
        return bool(self._dialog.exec())
