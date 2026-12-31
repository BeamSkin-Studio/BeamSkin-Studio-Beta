from __future__ import annotations
import os
import threading
from typing import Callable, List, Optional, Tuple

from PySide6.QtCore import QObject, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import (
    QColor, QDesktopServices, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPixmap,
)
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QStackedWidget, QVBoxLayout, QWidget,
)

from core.localization import get_available_languages, get_current_language, set_language, t
from core.settings import data_dir_from, get_bundle_path, get_data_dir, set_data_dir
from gui.components.dialog_kit import (
    CARD_RADIUS, DialogShell, accent_button, lbl_qss, make_panel, make_scroll, outline_button,
)
from gui.icon_helper import logo_path
from gui.theme import COLORS
from gui.widgets import ElidedLabel
from utils import config_helper

WIDTH, HEIGHT = 900, 570
RAIL_WIDTH = 210
_BANNER_CAR = "sunburst2"


def _tint(color_key: str, alpha: int) -> str:
    c = QColor(COLORS[color_key])
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha})"


def _css(color_key: str, pixels: int, bold: bool = False) -> str:
    return f"{lbl_qss(color_key)}font-size:{pixels}px;font-weight:{'bold' if bold else 'normal'};"


def _text_label(pixels: int, bold: bool = False, color_key: str = "text") -> QLabel:
    label = QLabel()
    label.setWordWrap(True)
    label.setStyleSheet(_css(color_key, pixels, bold))
    return label


def _round_badge(label: QLabel, size: int, color_key: str, filled: bool = False) -> None:
    fill = COLORS[color_key] if filled else _tint(color_key, 38)
    text = COLORS["accent_text"] if filled else COLORS[color_key]
    label.setFixedSize(size, size)
    label.setAlignment(Qt.AlignCenter)
    label.setStyleSheet(f"background:{fill};color:{text};border:1px solid {_tint(color_key, 110)};"
                        f"border-radius:{size // 2}px;font-size:{size // 2 - 1}px;font-weight:bold;")


class _PathLabel(ElidedLabel):

    def setText(self, text: str) -> None:
        super().setText(text)
        self.setToolTip(text)

    def _elide(self) -> None:
        width = max(0, self.width())
        QLabel.setText(self, QFontMetrics(self.font()).elidedText(self._full, Qt.ElideMiddle, width)
                       if width else self._full)


class _LinkButton(QPushButton):

    def __init__(self):
        super().__init__()
        self.setCursor(Qt.PointingHandCursor)
        self.setAutoDefault(False)
        self.setStyleSheet(f"""
            QPushButton {{ color:{COLORS['accent']}; background:transparent; border:none; padding:2px 4px;
                           font-size:12px; font-weight:bold; }}
            QPushButton:hover, QPushButton:focus {{ text-decoration:underline; }}
        """)


class _LanguageTile(QPushButton):
    def __init__(self, code: str, info: dict):
        super().__init__()
        self.code = code
        name, native = info.get("name", code), info.get("native", "")
        self.setObjectName("langTile")
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(58)
        self.setAccessibleName(name)
        self.setStyleSheet(f"""
            QPushButton#langTile {{
                background:{COLORS['card_bg']}; border:1px solid {COLORS['border']}; border-radius:10px;
            }}
            QPushButton#langTile:hover, QPushButton#langTile:focus {{ border-color:{COLORS['text_secondary']}; }}
            QPushButton#langTile:checked {{
                background:{_tint('accent', 30)}; border:1px solid {COLORS['accent']};
            }}
        """)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 6, 10, 6)
        row.setSpacing(10)

        flag = QLabel(info.get("flag", "🌐"))
        flag.setFixedSize(32, 24)
        flag.setAlignment(Qt.AlignCenter)
        flag.setStyleSheet(f"background:{COLORS['border']};color:{COLORS['text']};border:none;border-radius:5px;"
                           "font-size:12px;font-weight:bold;")
        row.addWidget(flag)

        names = QVBoxLayout()
        names.setSpacing(0)
        names.addStretch()
        first = ElidedLabel(native or name)
        first.setStyleSheet(_css("text", 14, bold=True))
        names.addWidget(first)
        if native and native != name:
            second = ElidedLabel(name)
            second.setStyleSheet(_css("text_secondary", 12))
            names.addWidget(second)
        names.addStretch()
        row.addLayout(names, 1)

        self._tick = QLabel("✓")
        self._tick.setStyleSheet(_css("accent", 16, bold=True))
        row.addWidget(self._tick)
        self._tick.setVisible(False)
        self.toggled.connect(self._tick.setVisible)
        for label in self.findChildren(QLabel):
            label.setAttribute(Qt.WA_TransparentForMouseEvents)


class _Banner(QWidget):

    def __init__(self):
        super().__init__()
        self.setFixedHeight(204)
        self._picture = QPixmap(os.path.join(
            get_bundle_path(), "gui", "images", "vehicles", _BANNER_CAR, "default.jpg"))

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        area = QRectF(self.rect()).adjusted(0, 1, -1, 0)
        shape = QPainterPath()
        shape.moveTo(area.topLeft())
        shape.lineTo(area.right() - CARD_RADIUS, area.top())
        shape.arcTo(area.right() - 2 * CARD_RADIUS, area.top(), 2 * CARD_RADIUS, 2 * CARD_RADIUS, 90, -90)
        shape.lineTo(area.bottomRight())
        shape.lineTo(area.bottomLeft())
        painter.setClipPath(shape)
        page = QColor(COLORS["frame_bg"])
        painter.fillRect(self.rect(), page)
        if not self._picture.isNull():
            height = area.height() * 1.04
            width = height * self._picture.width() / self._picture.height()
            picture = QRectF(area.right() - width + 14, area.center().y() - height / 2, width, height)
            painter.drawPixmap(picture, self._picture, QRectF(self._picture.rect()))
            clear = QColor(page)
            clear.setAlpha(0)
            side = QLinearGradient(picture.left(), 0, picture.left() + picture.width() * 0.45, 0)
            side.setColorAt(0, page)
            side.setColorAt(1, clear)
            painter.fillRect(self.rect(), side)
            foot = QLinearGradient(0, area.bottom() - 50, 0, area.bottom())
            foot.setColorAt(0, clear)
            foot.setColorAt(1, page)
            painter.fillRect(self.rect(), foot)
        painter.end()


class _FolderCard(QFrame):

    def __init__(self, on_choose: Callable[[], None], on_check: Callable[[], None]):
        super().__init__()
        self.setObjectName("folderCard")
        self.setStyleSheet(f"QFrame#folderCard {{ background:{COLORS['card_bg']};"
                           f"border:1px solid {COLORS['border']}; border-radius:10px; }}")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 14, 16, 14)
        row.setSpacing(14)

        self._badge = QLabel()
        row.addWidget(self._badge, 0, Qt.AlignTop)

        col = QVBoxLayout()
        col.setSpacing(4)
        self.title = _text_label(15, bold=True)
        col.addWidget(self.title)
        self.use = _text_label(13, color_key="text_secondary")
        col.addWidget(self.use)
        self._path = _PathLabel()
        self._path.setStyleSheet(_css("text", 13, bold=True))
        col.addWidget(self._path)
        self._note = _text_label(13)
        col.addWidget(self._note)
        col.addStretch()
        row.addLayout(col, 1)

        buttons = QVBoxLayout()
        buttons.setSpacing(4)
        self.choose = outline_button("", height=34, font_size=11)
        self.choose.setAutoDefault(False)
        self.choose.clicked.connect(lambda: on_choose())
        buttons.addWidget(self.choose)
        self.check = _LinkButton()
        self.check.clicked.connect(lambda: on_check())
        buttons.addWidget(self.check, 0, Qt.AlignHCenter)
        buttons.addStretch()
        row.addLayout(buttons)

    def show_state(self, state: str, path: str = "", note: str = "", wrong: bool = False) -> None:
        glyph, color = {"searching": ("…", "text_secondary"), "found": ("✓", "success"),
                        "missing": ("!", "warning")}[state]
        self._badge.setText(glyph)
        _round_badge(self._badge, 32, color)
        self._path.setText(path)
        self._path.setVisible(bool(path))
        self._note.setText(note)
        self._note.setStyleSheet(_css("error" if wrong else "warning", 13))
        self._note.setVisible(bool(note))
        self.choose.setEnabled(state != "searching")
        self.choose.setText(t("setup_wizard.change") if state == "found" else t("setup_wizard.choose"))
        self.check.setVisible(state == "missing")


class _Finder(QObject):
    found = Signal(str, str)

    def start(self) -> None:
        threading.Thread(target=self._look, daemon=True, name="find-beamng").start()

    def _look(self) -> None:
        folders = []
        for find in (config_helper.find_beamng_install, config_helper.find_beamng_mods):
            try:
                folders.append(find())
            except Exception as e:
                print(f"[WARNING] setup_wizard: {find.__name__}: {type(e).__name__}: {e}")
                folders.append("")
        try:
            self.found.emit(*folders)
        except RuntimeError:
            pass


class SetupWizard(DialogShell):
    def __init__(self, parent: Optional[QWidget], on_complete: Callable[[dict], None]):
        super().__init__(parent, "", WIDTH, HEIGHT, escape_closes=False, header=False,
                         body_margins=(0, 0, 0, 0))
        self.on_complete = on_complete
        self.install = ""
        self.mods = ""
        self.data_dir = get_data_dir()
        self._searching = True
        self._wrong_install = self._wrong_mods = self._wrong_data = ""
        self._finished = False
        self._texts: List[Tuple[Callable[[str], None], str, dict]] = []

        self.body.setSpacing(0)
        columns = QHBoxLayout()
        columns.setContentsMargins(1, 1, 1, 1)
        columns.setSpacing(0)
        columns.addWidget(self._build_rail())
        right = QVBoxLayout()
        right.setSpacing(0)
        self._pages = QStackedWidget()
        self._pages.setStyleSheet("background:transparent;")
        for page in (self._build_welcome(), self._build_folders(), self._build_ready()):
            self._pages.addWidget(page)
        right.addWidget(self._pages, 1)
        right.addWidget(self._build_footer())
        columns.addLayout(right, 1)
        self.body.addLayout(columns, 1)

        self._finder = _Finder(self)
        self._finder.found.connect(self._on_found)
        self._go_to(0)
        self._refresh_texts()
        self._finder.start()

    def _text(self, setter: Callable[[str], None], key: str, **menu_names: str) -> None:
        self._texts.append((setter, key, menu_names))

    def _refresh_texts(self) -> None:
        self.setWindowTitle(t("setup_wizard.title"))
        for setter, key, names in self._texts:
            setter(t(key, **{name: t(other) for name, other in names.items()}))
        self._show_step()
        self._show_folders()

    def _label(self, key: str, pixels: int, bold: bool = False, color_key: str = "text", **names) -> QLabel:
        label = _text_label(pixels, bold, color_key)
        self._text(label.setText, key, **names)
        return label

    def _build_rail(self) -> QFrame:
        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(RAIL_WIDTH)
        rail.setStyleSheet(f"""
            QFrame#rail {{
                background:{COLORS['sidebar_bg']}; border:none; border-right:1px solid {COLORS['border']};
                border-top-left-radius:{CARD_RADIUS - 1}px; border-bottom-left-radius:{CARD_RADIUS - 1}px;
            }}
        """)
        col = QVBoxLayout(rail)
        col.setContentsMargins(24, 28, 16, 20)
        col.setSpacing(0)
        logo = QLabel()
        logo.setStyleSheet(lbl_qss())
        picture = QPixmap(logo_path())
        if not picture.isNull():
            ratio = self.devicePixelRatioF()
            picture = picture.scaled(round(140 * ratio), round(70 * ratio), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            picture.setDevicePixelRatio(ratio)
            logo.setPixmap(picture)
        col.addWidget(logo)
        col.addSpacing(34)

        self._steps = []
        keys = ("setup_wizard.step_language", "setup_wizard.step_game", "setup_wizard.step_ready")
        for number, key in enumerate(keys):
            if number:
                line = QFrame()
                line.setFixedSize(1, 22)
                holder = QHBoxLayout()
                holder.setContentsMargins(13, 5, 0, 5)
                holder.addWidget(line)
                holder.addStretch()
                line.setStyleSheet(f"background:{COLORS['border']};border:none;")
                col.addLayout(holder)
            row = QHBoxLayout()
            row.setSpacing(12)
            badge = QLabel()
            row.addWidget(badge)
            name = _text_label(14, bold=True)
            self._text(name.setText, key)
            row.addWidget(name, 1)
            col.addLayout(row)
            self._steps.append((badge, name))
        col.addStretch()

        from core.updater import CURRENT_VERSION
        version = _text_label(12, color_key="text_secondary")
        version.setText(CURRENT_VERSION)
        col.addWidget(version)
        return rail

    def _show_step(self) -> None:
        current = self._pages.currentIndex()
        for index, (badge, name) in enumerate(self._steps):
            badge.setText("✓" if index < current else str(index + 1))
            if index == current:
                _round_badge(badge, 26, "accent", filled=True)
            else:
                _round_badge(badge, 26, "success" if index < current else "text_secondary")
            name.setStyleSheet(_css("text" if index == current else "text_secondary", 14, bold=index == current))

    def _build_welcome(self) -> QWidget:
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        banner = _Banner()
        over = QHBoxLayout(banner)
        over.setContentsMargins(32, 24, 32, 16)
        words = QVBoxLayout()
        words.setSpacing(8)
        words.addStretch()
        words.addWidget(self._label("setup_wizard.title", 25, bold=True))
        words.addWidget(self._label("setup_wizard.welcome_text", 14, color_key="text_secondary"))
        words.addStretch()
        over.addLayout(words, 11)
        over.addStretch(12)
        col.addWidget(banner)

        lower = QVBoxLayout()
        lower.setContentsMargins(32, 18, 32, 14)
        lower.setSpacing(12)
        lower.addWidget(self._label("setup_wizard.language", 15, bold=True))
        tiles = QWidget()
        grid = QGridLayout(tiles)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(10)
        self._languages = QButtonGroup(self)
        current = get_current_language()
        languages = sorted(get_available_languages().items(), key=lambda item: item[1].get("name", item[0]))
        for index, (code, info) in enumerate(languages):
            tile = _LanguageTile(code, info)
            tile.setChecked(code == current)
            self._languages.addButton(tile)
            grid.addWidget(tile, index // 3, index % 3)
        for column in range(3):
            grid.setColumnStretch(column, 1)
        grid.setRowStretch(grid.rowCount(), 1)
        self._languages.buttonClicked.connect(lambda tile: self._choose_language(tile.code))
        lower.addWidget(make_scroll(tiles), 1)
        col.addLayout(lower, 1)
        return page

    def _choose_language(self, code: str) -> None:
        if code != get_current_language():
            set_language(code)
            self._refresh_texts()

    def _page(self, title_key: str) -> Tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(32, 30, 32, 14)
        col.setSpacing(8)
        col.addWidget(self._label(title_key, 25, bold=True))
        return page, col

    def _build_folders(self) -> QWidget:
        page, col = self._page("setup_wizard.game_title")
        self._folders_text = _text_label(14, color_key="text_secondary")
        col.addWidget(self._folders_text)
        col.addSpacing(10)

        self._install_card = _FolderCard(self._browse_install, self._look_again)
        self._text(self._install_card.title.setText, "setup_wizard.game_folder")
        self._text(self._install_card.use.setText, "setup_wizard.game_folder_use")
        self._mods_card = _FolderCard(self._browse_mods, self._look_again)
        self._text(self._mods_card.title.setText, "setup_wizard.mods_folder")
        self._text(self._mods_card.use.setText, "setup_wizard.mods_folder_use")
        for card in (self._install_card, self._mods_card):
            self._text(card.check.setText, "setup_wizard.check_again")
            col.addWidget(card)
            col.addSpacing(4)
        col.addStretch()

        data = QHBoxLayout()
        data.setSpacing(8)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(self._label("setup_wizard.data_folder", 12, color_key="text_secondary"))
        self._data_path = _PathLabel()
        self._data_path.setStyleSheet(_css("text", 12))
        words.addWidget(self._data_path)
        self._data_note = _text_label(12, color_key="error")
        words.addWidget(self._data_note)
        data.addLayout(words, 1)
        self._data_change = _LinkButton()
        self._text(self._data_change.setText, "setup_wizard.change")
        self._data_change.clicked.connect(self._browse_data)
        data.addWidget(self._data_change, 0, Qt.AlignTop)
        col.addLayout(data)
        return page

    def _look_again(self) -> None:
        self._searching = True
        self._wrong_install = self._wrong_mods = ""
        self._show_folders()
        self._finder.start()

    def _on_found(self, install: str, mods: str) -> None:
        self._searching = False
        self.install = self.install or install
        self.mods = self.mods or mods
        self._show_folders()

    def _show_folders(self) -> None:
        for card, path, wrong, wrong_key, missing_key in (
                (self._install_card, self.install, self._wrong_install,
                 "setup_wizard.game_wrong", "setup_wizard.game_missing"),
                (self._mods_card, self.mods, self._wrong_mods,
                 "setup_wizard.mods_wrong", "setup_wizard.mods_missing")):
            if wrong:
                note = t(wrong_key, folder=wrong)
            elif path or self._searching:
                note = ""
            else:
                note = t(missing_key, path=config_helper.beamng_install_example())
            card.show_state("found" if path else "searching" if self._searching else "missing",
                            path, note, wrong=bool(wrong))
        if self.install and self.mods:
            key = "game_text"
        elif self._searching:
            key = "game_text_searching"
        else:
            key = "game_text_no_mods" if self.install else "game_text_no_game"
        self._folders_text.setText(t(f"setup_wizard.{key}"))
        self._data_path.setText(self.data_dir)
        self._data_note.setText(t("setup_wizard.data_wrong", folder=self._wrong_data) if self._wrong_data else "")
        self._data_note.setVisible(bool(self._wrong_data))
        self._show_footer()

    def _ask_for_folder(self, title_key: str, start: str) -> str:
        while start and not os.path.isdir(start):
            above = os.path.dirname(start)
            start = above if above != start else ""
        path = QFileDialog.getExistingDirectory(self, t(title_key), start or os.path.expanduser("~"))
        return os.path.normpath(path) if path else ""

    def _browse_install(self) -> None:
        chosen = self._ask_for_folder("setup_wizard.choose_game_title",
                                      self.install or config_helper.beamng_install_example())
        if chosen:
            fitting = config_helper.beamng_install_from(chosen)
            self._wrong_install = "" if fitting else chosen
            self.install = fitting or self.install
            self._show_folders()

    def _browse_mods(self) -> None:
        chosen = self._ask_for_folder("setup_wizard.choose_mods_title",
                                      self.mods or os.path.dirname(config_helper.get_beamng_mods_path()))
        if chosen:
            fitting = config_helper.beamng_mods_from(chosen)
            self._wrong_mods = "" if fitting else chosen
            self.mods = fitting or self.mods
            self._show_folders()

    def _browse_data(self) -> None:
        chosen = self._ask_for_folder("setup_wizard.choose_data_title", self.data_dir)
        if chosen:
            fitting = data_dir_from(chosen)
            self._wrong_data = "" if fitting else chosen
            self.data_dir = fitting or self.data_dir
            self._show_folders()

    def _build_ready(self) -> QWidget:
        page, col = self._page("setup_wizard.ready_title")
        col.addWidget(self._label("setup_wizard.ready_text", 14, color_key="text_secondary"))
        col.addSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(10)
        names = ({"skin_maker": "menu.skin_maker", "car_list": "menu.carlist"},
                 {"project": "menu.generator", "generate": "project.generate_mod"}, {})
        for number, menu_names in enumerate(names, 1):
            card, inner = make_panel(f"how{number}", margins=(18, 20, 18, 20), spacing=8)
            badge = QLabel(str(number))
            _round_badge(badge, 36, "accent")
            inner.addWidget(badge)
            inner.addSpacing(2)
            inner.addWidget(self._label(f"setup_wizard.how_{number}", 16, bold=True))
            inner.addWidget(self._label(f"setup_wizard.how_{number}_text", 13, color_key="text_secondary",
                                         **menu_names))
            inner.addStretch()
            row.addWidget(card, 1)
        col.addLayout(row)
        col.addStretch()

        note = QHBoxLayout()
        note.setSpacing(8)
        note.addWidget(self._label("setup_wizard.help_note", 12, color_key="text_secondary"), 1)
        report = _LinkButton()
        self._text(report.setText, "setup_wizard.report")
        report.clicked.connect(self._open_reports)
        note.addWidget(report, 0, Qt.AlignVCenter)
        col.addLayout(note)
        return page

    def _open_reports(self) -> None:
        from core.updater import get_github_repo
        QDesktopServices.openUrl(QUrl(get_github_repo() + "/issues"))

    def _build_footer(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("setupFooter")
        bar.setStyleSheet(f"QFrame#setupFooter {{ background:transparent; border:none;"
                          f"border-top:1px solid {COLORS['border']}; }}")
        row = QHBoxLayout(bar)
        row.setContentsMargins(32, 14, 32, 16)
        row.setSpacing(10)
        self._back = outline_button("", height=40, font_size=12)
        self._text(self._back.setText, "common.back")
        self._back.clicked.connect(lambda: self._go_to(self._pages.currentIndex() - 1))
        row.addWidget(self._back)
        row.addStretch()
        self._guide = outline_button("", height=40, font_size=12)
        self._text(self._guide.setText, "setup_wizard.guide")
        self._guide.clicked.connect(lambda: self._finish(show_guide=True))
        row.addWidget(self._guide)
        self._next = accent_button("", height=40, font_size=12)
        self._next.setMinimumWidth(170)
        self._next.clicked.connect(self._on_next)
        row.addWidget(self._next)
        for button in (self._back, self._guide):
            button.setAutoDefault(False)
        self._next.setDefault(True)
        return bar

    def _show_footer(self) -> None:
        page = self._pages.currentIndex()
        self._back.setVisible(page > 0)
        self._guide.setVisible(page == 2)
        if page == 2:
            key = "start"
        elif page == 1 and not self._searching and not (self.install and self.mods):
            key = "continue_without"
        else:
            key = "continue"
        self._next.setText(t(f"setup_wizard.{key}"))
        self._next.setEnabled(not (page == 1 and self._searching))

    def _go_to(self, page: int) -> None:
        self._pages.setCurrentIndex(page)
        self._show_step()
        self._show_footer()
        if self._next.isEnabled():
            self._next.setFocus()

    def _on_next(self) -> None:
        if self._pages.currentIndex() == 2:
            self._finish()
        else:
            self._go_to(self._pages.currentIndex() + 1)

    def _finish(self, show_guide: bool = False) -> None:
        if self._finished:
            return
        self._finished = True
        language = get_current_language()
        moved = True
        if os.path.normcase(os.path.abspath(self.data_dir)) != os.path.normcase(os.path.abspath(get_data_dir())):
            earlier = os.path.isfile(os.path.join(self.data_dir, "app_settings.json"))
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                moved = set_data_dir(self.data_dir, migrate=not earlier)
            except Exception as e:
                print(f"[WARNING] setup_wizard: data folder not changed: {type(e).__name__}: {e}")
                moved = False
            finally:
                QApplication.restoreOverrideCursor()
        self.accept()
        self.on_complete({"beamng_install": self.install, "mods_folder": self.mods, "language": language,
                          "data_moved": moved, "show_guide": show_guide})

    def closeEvent(self, event):
        event.accept()
        if self._finished:
            return
        if self._pages.currentIndex() == 2:
            self._finish()
            return
        print("[DEBUG] setup_wizard: closed before the end, closing the app")
        app = QApplication.instance()
        if app is not None:
            app.quit()


def show_setup_wizard(parent: Optional[QWidget], on_complete: Callable[[dict], None]) -> None:
    SetupWizard(parent, on_complete).exec()
