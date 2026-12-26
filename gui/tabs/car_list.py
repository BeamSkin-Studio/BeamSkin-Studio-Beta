from __future__ import annotations
import json
import os
import re
import zipfile
from typing import List, Optional, Tuple

from PySide6.QtCore    import Qt, QPointF, QTimer, QRectF, QSize
from PySide6.QtGui     import QIcon, QKeySequence, QPixmap, QColor, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QPushButton, QLineEdit,
    QVBoxLayout, QHBoxLayout, QGridLayout, QScrollArea, QFileDialog, QDialog,
    QApplication, QSizePolicy,
)

from gui.theme import COLORS, font
from gui.state import state
from gui.components.dialog_kit import (
    DialogShell, accent_button, body_label, checkbox_qss, make_checkbox, make_panel, make_scroll,
    muted, outline_button,
)
from core.user_errors import describe as describe_error, describe_text as describe_error_text

try:
    from core.localization import t
except ImportError as _exc:
    print(f"[DEBUG] car_list: import failed ({_exc}), using fallback")
    def t(key, **kw):
        return kw.get('default', key)

try:
    from utils.file_ops import load_added_vehicles_json
except ImportError as _exc:
    print(f"[DEBUG] car_list: import failed ({_exc}), using fallback")
    def load_added_vehicles_json():
        return {}


try:
    from core.settings import (
        get_bundle_path, get_vehicles_dir, get_vehicle_previews_dir,
        get_settings_path,
    )
except ImportError as _exc:
    print(f"[DEBUG] car_list: import failed ({_exc}), using fallback")
    _APP_DIR  = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    _DATA_DIR = os.path.join(os.path.expanduser('~'), 'BeamSkinStudio')
    def get_bundle_path():
        return _APP_DIR
    def get_vehicles_dir():
        return os.path.join(_DATA_DIR, 'vehicles')
    def get_vehicle_previews_dir():
        return os.path.join(_DATA_DIR, 'vehicle_previews')
    def get_settings_path():
        return os.path.join(_DATA_DIR, 'data', 'app_settings.json')

_BUNDLED_IMAGES_DIR = os.path.join(get_bundle_path(), "gui", "images", "vehicles")


def _images_dir() -> str:
    return get_vehicle_previews_dir()


def _vehicles_dir() -> str:
    return get_vehicles_dir()

CARD_IMG_H  = 160
CARD_W      = 280
CARD_SPACING = 12
GLOW_PAD    = 7
THUMB_W     = 96
THUMB_H     = 54


_UV_KEYWORDS = ("uv", "uvmap", "uv_map", "uv_layout", "uv1_layout")
_UV_EXTS     = (".dds", ".png", ".jpg", ".jpeg", ".pdn")
_UV_TYPE_QUALIFIERS = (
    ".color", ".colour", ".data", ".normal", ".nrm",
    ".metallic", ".roughness", ".alpha", ".ao",
)
_UV_MAX_UNDERSCORES = 3


def _is_uv_map_file(fn: str) -> bool:
    lower = fn.lower()
    if not any(lower.endswith(ext) for ext in _UV_EXTS):
        return False
    stem = os.path.splitext(lower)[0]
    if not any(kw in stem for kw in _UV_KEYWORDS):
        return False
    if any(stem.endswith(q) or (q + ".") in stem for q in _UV_TYPE_QUALIFIERS):
        return False
    if stem.count("_") > _UV_MAX_UNDERSCORES:
        return False
    return True


def _get_local_uv_map_paths(carid: str) -> List[str]:
    seen: set = set()
    results: List[str] = []

    def _scan_tree(root: str) -> None:
        for dirpath, _dirs, filenames in os.walk(root):
            for fn in sorted(filenames):
                if _is_uv_map_file(fn):
                    full = os.path.join(dirpath, fn)
                    if full not in seen:
                        seen.add(full)
                        results.append(full)

    images_dir = os.path.join(_images_dir(), carid)
    if os.path.isdir(images_dir):
        _scan_tree(images_dir)

    bundled_images_dir = os.path.join(_BUNDLED_IMAGES_DIR, carid)
    if os.path.isdir(bundled_images_dir):
        _scan_tree(bundled_images_dir)

    vehicles_dir = os.path.join(_vehicles_dir(), carid)
    if os.path.isdir(vehicles_dir):
        _scan_tree(vehicles_dir)

    return results


def _preview_pictures(carid: str) -> List[Tuple[str, str]]:
    found: dict = {}
    for base in (_BUNDLED_IMAGES_DIR, _images_dir()):
        vehicle_dir = os.path.join(base, carid)
        if not os.path.isdir(vehicle_dir):
            continue
        for fn in os.listdir(vehicle_dir):
            if fn.lower().endswith((".jpg", ".jpeg", ".png")) and not _is_uv_map_file(fn):
                found[os.path.splitext(fn)[0].lower()] = (fn, os.path.join(vehicle_dir, fn))
    return sorted(found.values(), key=lambda e: e[0].lower())


def _get_default_image(carid: str) -> str | None:
    pictures = _preview_pictures(carid)
    if not pictures:
        return None
    preferred = next((p for fn, p in pictures if os.path.splitext(fn)[0].lower() == "default"), None)
    return preferred or pictures[0][1]


def _get_variant_images(carid: str) -> List[Tuple[str, str]]:
    try:
        from core.config import get_rebadges_for
        rebadge_suffixes = set(get_rebadges_for(carid).keys())
    except ImportError as _exc:
        print(f"[WARNING] _get_variant_images: {type(_exc).__name__}: {_exc}")
        rebadge_suffixes = set()

    entries: List[Tuple[str, str]] = []
    for fn, path in _preview_pictures(carid):
        stem = os.path.splitext(fn)[0]
        stem_l = stem.lower()
        if any(stem_l == suf or stem_l.endswith(f"_{suf}") for suf in rebadge_suffixes):
            continue
        if stem_l == "default":
            label = "Default"
        else:
            base = stem[7:].lstrip("_") if stem_l.startswith("default") and len(stem) > 7 else stem
            label = base.replace("_", " ").title() or "Default"
        entries.append((label, path))
    entries.sort(key=lambda x: (x[0] != "Default", x[0].lower()))
    return entries


def _get_rebadge_images(carid: str, suffix: str) -> List[Tuple[str, str]]:
    suf_l = suffix.lower()
    candidates = [f"{suf_l}", f"default_{suf_l}", f"default{suf_l}"]
    for fn, path in _preview_pictures(carid):
        if os.path.splitext(fn)[0].lower() in candidates:
            return [("Default", path)]
    return []


class _UVSelectDialog(DialogShell):

    def __init__(
        self,
        parent: QWidget,
        carid: str,
        found_files: List[Tuple[str, str]],
    ):
        title = t("car_list.select_uv_title")
        super().__init__(parent, title, 540, subtitle=carid)
        self.setWindowTitle(title)

        self.selected_files: List[Tuple[str, str]] = []
        self._checkboxes: dict = {}

        self.body.addWidget(body_label(t("car_list.select_uv_prompt"), secondary=True, size=12))

        rows = QWidget()
        col = QVBoxLayout(rows)
        col.setContentsMargins(14, 10, 14, 10)
        col.setSpacing(10)
        main_source = found_files[0][1] if found_files else ""
        for file_path, source in found_files:
            row = QHBoxLayout()
            row.setSpacing(10)
            cb = make_checkbox(os.path.basename(file_path))
            cb.setFont(font(12))
            cb.setStyleSheet(checkbox_qss() + f"QCheckBox {{ color:{COLORS['text']}; }}")
            cb.setToolTip(file_path)
            cb.toggled.connect(self._sync)
            row.addWidget(cb, 1)
            if source and source not in (file_path, main_source):
                src = QLabel(os.path.basename(source))
                src.setFont(font(10))
                src.setToolTip(source)
                src.setStyleSheet(f"color:{muted()};background:transparent;border:none;")
                row.addWidget(src)
            col.addLayout(row)
            self._checkboxes[(file_path, source)] = cb
        col.addStretch()

        panel, panel_lay = make_panel("uvPickList", margins=(0, 4, 0, 4), spacing=0)
        scroll = make_scroll(rows)
        scroll.setMaximumHeight(320)
        panel_lay.addWidget(scroll)
        self.body.addWidget(panel)

        self._toggle_btn = outline_button(t("car_list.select_all"), height=38, font_size=12, bold=False)
        self._toggle_btn.clicked.connect(self._toggle_all)
        cancel_btn = outline_button(t("dialog.cancel"), height=38, font_size=12)
        cancel_btn.clicked.connect(self.reject)
        self._ok_btn = accent_button(t("dialog.ok"), height=38, font_size=12)
        self._ok_btn.setMinimumWidth(90)
        self._ok_btn.clicked.connect(self._on_ok)
        self.footer.addWidget(self._toggle_btn)
        self.footer.addStretch(1)
        self.footer.addWidget(cancel_btn)
        self.footer.addWidget(self._ok_btn)
        self.add_footer()
        self._sync()
        first = next(iter(self._checkboxes.values()), None)
        if first is not None:
            first.setFocus()

    def _all_checked(self) -> bool:
        return bool(self._checkboxes) and all(cb.isChecked() for cb in self._checkboxes.values())

    def _sync(self, *_):
        self._ok_btn.setEnabled(any(cb.isChecked() for cb in self._checkboxes.values()))
        self._toggle_btn.setText(
            t("car_list.deselect_all") if self._all_checked() else t("car_list.select_all"))

    def _toggle_all(self):
        self._set_all(not self._all_checked())

    def _set_all(self, checked: bool):
        for cb in self._checkboxes.values():
            cb.setChecked(checked)

    def _select_all(self):
        self._set_all(True)

    def _deselect_all(self):
        self._set_all(False)

    def _on_ok(self):
        self.selected_files = [
            file_info
            for file_info, cb in self._checkboxes.items()
            if cb.isChecked()
        ]
        if self.selected_files:
            self.accept()


def _hex_to_rgb(h: str):
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)

def _lerp_color(c1: str, c2: str, t: float) -> QColor:
    r1, g1, b1 = _hex_to_rgb(c1)
    r2, g2, b2 = _hex_to_rgb(c2)
    return QColor(
        int(r1 + (r2 - r1) * t),
        int(g1 + (g2 - g1) * t),
        int(b1 + (b2 - b1) * t),
    )


def _drawn_icon(kind: str, color: str) -> QIcon:
    size, big = 18, 3
    picture = QPixmap(size * big, size * big)
    picture.setDevicePixelRatio(big)
    picture.fill(Qt.transparent)
    with QPainter(picture) as p:
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(color), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if kind == "search":
            p.drawEllipse(QPointF(7.8, 7.8), 4.8, 4.8)
            p.drawLine(QPointF(11.4, 11.4), QPointF(15.2, 15.2))
        elif kind == "list":
            for y in (4.5, 9, 13.5):
                p.drawLine(QPointF(3, y), QPointF(15, y))
        else:
            for x in (3, 10):
                for y in (3, 10):
                    p.drawRoundedRect(QRectF(x, y, 5, 5), 1, 1)
    return QIcon(picture)


def _label(widget: QLabel, color: str, size: int, bold: bool = False) -> QLabel:
    widget.setStyleSheet(f"color:{COLORS[color]};background:transparent;border:none;"
                         f"font-size:{size}px;font-weight:{'bold' if bold else 'normal'};")
    return widget


def panel_frame(radius: int = 10) -> QFrame:
    panel = QFrame()
    panel.setObjectName("panel")
    panel.setStyleSheet(f"""
        QFrame#panel {{
            background:{COLORS['card_bg']};
            border:1px solid {COLORS['border']};
            border-radius:{radius}px;
        }}
    """)
    return panel


class AnimatedCard(QFrame):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_OpaquePaintEvent, False)
        self.setStyleSheet("AnimatedCard { background: transparent; border: none; }")

    def paintEvent(self, _event):
        w, h = self.width(), self.height()
        inset = GLOW_PAD
        radius = 12

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(COLORS["frame_bg"]))
        p.setPen(QPen(QColor(COLORS["border"]), 1.0))
        p.drawRoundedRect(QRectF(inset, inset, w - 2 * inset, h - 2 * inset),
                          radius, radius)
        p.end()


class _CardPicture(QLabel):

    _opened: dict = {}
    _forget: Optional[QTimer] = None

    def __init__(self, cut, radius: int, inset: int = 0, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._cut, self._radius, self._inset = cut, radius, inset
        self._path = ""
        self._pixmap: Tuple[Optional[tuple], Optional[QPixmap]] = (None, None)

    def set_picture(self, path: str) -> None:
        self._path = path
        self.update()

    @classmethod
    def _open(cls, path: str) -> QPixmap:
        if cls._forget is None:
            cls._forget = QTimer(QApplication.instance())
            cls._forget.setSingleShot(True)
            cls._forget.timeout.connect(cls._opened.clear)
        cls._forget.start(3000)
        picture = cls._opened.get(path)
        if picture is None:
            picture = cls._opened[path] = QPixmap(path)
        return picture

    def paintEvent(self, event):
        super().paintEvent(event)
        area = self.rect().adjusted(self._inset, self._inset, -self._inset, -self._inset)
        if not self._path or area.isEmpty():
            return
        ratio = self.devicePixelRatioF()
        key = (self._path, area.width(), area.height(), ratio)
        if self._pixmap[0] != key:
            picture = self._cut(self._open(self._path), round(area.width() * ratio),
                                round(area.height() * ratio), radius=round(self._radius * ratio))
            picture.setDevicePixelRatio(ratio)
            self._pixmap = (key, picture)
        painter = QPainter(self)
        painter.drawPixmap(area.topLeft(), self._pixmap[1])
        painter.end()


class CarListTab(QWidget):
    def __init__(self, parent: QWidget, **_):
        super().__init__(parent)
        self.setStyleSheet(f"background:{COLORS['app_bg']};")

        self._items: List[Tuple[QWidget, str, str]] = []
        self._modern_row = 0
        self._modern_col = 0
        self._modern_cols_current = 0
        self._view_mode: str = self._load_view_mode()
        self._only_added = False

        self._setup_ui()
        self._populate()

    def _load_view_mode(self) -> str:
        try:
            from core.settings import app_settings
            return app_settings.get("carlist_view_mode", "classic")
        except ImportError as _exc:
            print(f"[WARNING] _load_view_mode: {type(_exc).__name__}: {_exc}")
        try:
            settings_path = get_settings_path()
            if os.path.exists(settings_path):
                with open(settings_path, "r", encoding="utf-8") as f:
                    return json.load(f).get("carlist_view_mode", "classic")
        except Exception as _exc:
            print(f"[WARNING] _load_view_mode: {type(_exc).__name__}: {_exc}")
        return "classic"

    def _save_view_mode(self):
        try:
            from core.settings import app_settings, save_settings
            app_settings["carlist_view_mode"] = self._view_mode
            save_settings()
            return
        except ImportError as _exc:
            print(f"[WARNING] _save_view_mode: {type(_exc).__name__}: {_exc}")
        except Exception as e:
            print(f"[DEBUG] CarListTab: failed to save view mode via core.settings: {e}")
        try:
            settings_path = get_settings_path()
            data: dict = {}
            if os.path.exists(settings_path):
                with open(settings_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            data["carlist_view_mode"] = self._view_mode
            os.makedirs(os.path.dirname(settings_path), exist_ok=True)
            with open(settings_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"[DEBUG] CarListTab: failed to save view mode: {e}")

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(8)

        outer = panel_frame(radius=10)
        outer_col = QVBoxLayout(outer)
        outer_col.setContentsMargins(10, 10, 10, 10)
        outer_col.setSpacing(8)

        head = QHBoxLayout()
        head.setContentsMargins(2, 2, 2, 2)
        head.setSpacing(6)
        marker = self._marker = QFrame()
        marker.setFixedSize(3, 16)
        head.addWidget(marker)
        self._title = QLabel()
        head.addWidget(self._title)
        head.addStretch(1)
        self._count = QLabel()
        head.addWidget(self._count)
        outer_col.addLayout(head)

        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)

        self._search = QLineEdit()
        self._search.setClearButtonEnabled(True)
        self._search.setFixedHeight(36)
        self._search_icon = self._search.addAction(QIcon(), QLineEdit.LeadingPosition)
        self._search.textChanged.connect(self._filter)
        top_bar.addWidget(self._search, 1)

        self._btn_added = QPushButton()
        self._btn_added.setCheckable(True)
        self._btn_added.setFixedHeight(36)
        self._btn_added.setCursor(Qt.PointingHandCursor)
        self._btn_added.toggled.connect(self._show_only_added)
        top_bar.addWidget(self._btn_added)

        toggle_track = self._toggle_track = QFrame()
        toggle_track.setObjectName("viewToggleTrack")
        toggle_track.setFixedHeight(36)
        toggle_row = QHBoxLayout(toggle_track)
        toggle_row.setContentsMargins(3, 3, 3, 3)
        toggle_row.setSpacing(3)

        self._btn_classic = QPushButton()
        self._btn_modern  = QPushButton()
        for btn, mode in ((self._btn_classic, "classic"), (self._btn_modern, "modern")):
            btn.setFixedHeight(30)
            btn.setIconSize(QSize(18, 18))
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, m=mode: self._set_view(m))
            toggle_row.addWidget(btn)

        top_bar.addWidget(toggle_track)
        outer_col.addLayout(top_bar)

        self._nothing = self._build_nothing()
        self._nothing.hide()
        outer_col.addWidget(self._nothing, 1)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(
            "QScrollArea{background:transparent;border:none;}"
            "QScrollArea>QWidget>QWidget{background:transparent;}"
        )
        self._rebuild_inner()
        outer_col.addWidget(self._scroll, 1)

        root.addWidget(outer, 1)
        self._dress()

        QShortcut(QKeySequence.Find, self, activated=self._to_search, context=Qt.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence(Qt.Key_Escape), self._search, activated=self._search.clear, context=Qt.WidgetShortcut)

    def _to_search(self) -> None:
        self._search.setFocus(Qt.ShortcutFocusReason)
        self._search.selectAll()

    def _build_nothing(self) -> QWidget:
        holder = QWidget()
        holder.setStyleSheet("background:transparent;")
        col = QVBoxLayout(holder)
        col.setSpacing(6)
        col.addStretch(1)
        self._nothing_title, self._nothing_text = QLabel(), QLabel()
        for label in (self._nothing_title, self._nothing_text):
            label.setAlignment(Qt.AlignCenter)
            label.setTextFormat(Qt.PlainText)
            col.addWidget(label)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        self._nothing_row = row
        row.addStretch(1)
        col.addSpacing(6)
        col.addLayout(row)
        col.addStretch(2)
        return holder

    def _dress(self) -> None:
        self._marker.setStyleSheet(f"background:{COLORS['accent']};border:none;border-radius:1px;")
        _label(self._title, "text", 15, True).setText(t("car_list.title", default="Car List"))
        _label(self._count, "text_secondary", 12)
        self._search.setPlaceholderText(t("car_list.search_placeholder", default="Search vehicles..."))
        self._search_icon.setIcon(_drawn_icon("search", COLORS["text_secondary"]))
        self._search.setStyleSheet(f"""
            QLineEdit {{
                background:{COLORS['frame_bg']};
                color:{COLORS['text']};
                border:1px solid {COLORS['border']};
                border-radius:8px;
                padding:4px 6px;
                font-size:13px;
            }}
            QLineEdit:focus {{
                border-color:{COLORS.get('border_focus', COLORS['accent'])};
            }}
        """)
        self._toggle_track.setStyleSheet(f"""
            QFrame#viewToggleTrack {{
                background:{COLORS['frame_bg']};
                border:1px solid {COLORS['border']};
                border-radius:8px;
            }}
        """)
        self._btn_classic.setText(t("car_list.view_classic", default="List"))
        self._btn_modern.setText(t("car_list.view_modern", default="Grid"))
        self._btn_added.setText(t("car_list.added_by_you", default="Added by you"))
        self._btn_added.setStyleSheet(f"""
            QPushButton {{ background:{COLORS['frame_bg']}; color:{COLORS['text']}; border:1px solid {COLORS['border']};
                           border-radius:8px; padding:0 12px; font-weight:bold; }}
            QPushButton:hover {{ background:{COLORS['card_hover']}; }}
            QPushButton:checked {{ background:{COLORS['accent']}; color:{COLORS['accent_text']}; border-color:{COLORS['accent']}; }}
        """)
        self._update_toggle_style()
        _label(self._nothing_title, "text", 16, True).setText(t("car_list.no_results", default="No vehicles found"))
        _label(self._nothing_text, "text_secondary", 13)
        while self._nothing_row.count() > 2:
            self._nothing_row.takeAt(1).widget().deleteLater()
        for i, (text, run, style) in enumerate((
                (t("car_list.clear_search", default="Clear the search"), self._clear_search, "primary"),
                (t("car_list.add_a_vehicle", default="Add a vehicle"), lambda: self._go_to("add_vehicles"), "secondary"))):
            button = self._mk_btn(text, lambda _c=False, r=run: r(), style)
            button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            self._nothing_row.insertWidget(1 + i, button)

    def _clear_search(self) -> None:
        self._btn_added.setChecked(False)
        self._search.clear()
        self._search.setFocus()

    def _go_to(self, page: str) -> None:
        topbar = getattr(self.window(), "topbar", None)
        if topbar is not None:
            topbar.view_changed.emit(page)

    def _show_only_added(self, on: bool) -> None:
        self._only_added = on
        self._filter(self._search.text())

    def _rebuild_inner(self):
        outer = QWidget()
        outer.setStyleSheet("background:transparent;")
        outer_vbox = QVBoxLayout(outer)
        outer_vbox.setContentsMargins(0, 0, 0, 0)
        outer_vbox.setSpacing(0)

        content = QWidget()
        content.setStyleSheet("background:transparent;")

        if self._view_mode == "modern":
            layout = QGridLayout(content)
            layout.setContentsMargins(4, 4, 4, 4)
            layout.setSpacing(CARD_SPACING)
            layout.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        else:
            layout = QVBoxLayout(content)
            layout.setContentsMargins(0, 0, 4, 0)
            layout.setSpacing(6)
            layout.addStretch()

        outer_vbox.addWidget(content)
        outer_vbox.addStretch()

        self._scroll.setWidget(outer)
        self._list_widget  = content
        self._list_layout  = layout
        self._modern_row   = 0
        self._modern_col   = 0
        self._modern_cols_current = 0

    def _update_toggle_style(self):
        for button, mode, icon in ((self._btn_classic, "classic", "list"), (self._btn_modern, "modern", "grid")):
            active = self._view_mode == mode
            bg  = COLORS["accent"]       if active else "transparent"
            bgh = COLORS["accent_hover"] if active else COLORS.get("card_hover", COLORS["card_bg"])
            tc  = COLORS["accent_text"]  if active else COLORS["text"]
            button.setIcon(_drawn_icon(icon, tc))
            button.setStyleSheet(f"""
                QPushButton {{
                    background:{bg};color:{tc};
                    border:none;
                    border-radius:6px;
                    padding:0 12px 0 8px;
                    font-weight:bold;
                }}
                QPushButton:hover {{ background:{bgh}; }}
            """)

    def _set_view(self, mode: str):
        if mode == self._view_mode:
            return
        self._view_mode = mode
        self._save_view_mode()
        self._update_toggle_style()
        self.refresh_ui()

    def _populate(self):
        added = load_added_vehicles_json()
        state.added_vehicles.clear()
        state.added_vehicles.update(added)

        try:
            from core.config import get_rebadges_for
        except ImportError as _exc:
            print(f"[WARNING] _populate: {type(_exc).__name__}: {_exc}")
            def get_rebadges_for(_c):
                return {}

        merged_vehicles = {**state.vehicle_ids, **state.added_vehicles}
        base_vehicles: List[Tuple[str, str, bool]] = [
            (carid, name, carid in state.added_vehicles)
            for carid, name in merged_vehicles.items()
        ]

        all_vehicles: List[Tuple[str, str, bool, str]] = [
            (carid, name, dev_added, "") for carid, name, dev_added in base_vehicles
        ]
        for carid, _name, dev_added in base_vehicles:
            for suffix, rebadge_name in get_rebadges_for(carid).items():
                all_vehicles.append((carid, rebadge_name, dev_added, suffix))

        all_vehicles.sort(key=lambda x: x[1].lower())

        for carid, name, dev_added, suffix in all_vehicles:
            self._add_card(carid, name, developer_added=dev_added, variant_suffix=suffix)
        self._btn_added.setVisible(bool(state.added_vehicles))
        if not state.added_vehicles:
            self._only_added = False
            self._btn_added.blockSignals(True)
            self._btn_added.setChecked(False)
            self._btn_added.blockSignals(False)
        self._sync_count(len(self._items))

    def _add_card(self, carid: str, name: str, developer_added: bool, variant_suffix: str = ""):
        if self._view_mode == "modern":
            card = self._build_modern_card(carid, name, developer_added, variant_suffix)
            self._items.append((card, carid, name))
            self._describe(card, carid, name, developer_added, variant_suffix)
        else:
            insert_pos = len(self._items)
            for i, (_, _, existing_name) in enumerate(self._items):
                if existing_name.lower() > name.lower():
                    insert_pos = i
                    break

            card = self._build_card(carid, name, developer_added, variant_suffix)
            self._items.insert(insert_pos, (card, carid, name))
            self._list_layout.insertWidget(insert_pos, card)
            self._describe(card, carid, name, developer_added, variant_suffix)

            img_path = None
            if variant_suffix:
                imgs = _get_rebadge_images(carid, variant_suffix)
                img_path = imgs[0][1] if imgs else None
            self._attach_hover_preview(
                card, carid,
                get_image_path=(lambda p=img_path: p) if img_path else None,
                display_name=name if variant_suffix else None,
            )

    def _describe(self, card: QWidget, carid: str, name: str, added: bool, suffix: str) -> None:
        from gui.components.navigation import _get_vehicle_variants
        bodies = [] if suffix else [label for body, label in _get_vehicle_variants(carid) if body]
        card.added = added
        card.words = " ".join([name, carid, suffix, *bodies]).lower()

    def _attach_hover_preview(self, widget: QWidget, carid: str,
                              get_image_path=None, display_name=None) -> None:
        mw = self.window()
        if mw is not None and hasattr(mw, "preview_manager"):
            mw.preview_manager.setup_robust_hover(
                widget, carid,
                get_image_path=get_image_path,
                get_display_name=(lambda n=display_name: n) if display_name else None,
            )

    @staticmethod
    def _rounded_top_pixmap(src: QPixmap, w: int, h: int, radius: int = 12) -> QPixmap:
        from PySide6.QtGui import QPainter, QPainterPath, QColor
        scaled = src.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        ox = max(0, (scaled.width()  - w) // 2)
        oy = max(0, (scaled.height() - h) // 2)
        cropped = scaled.copy(ox, oy, w, h)

        result = QPixmap(w, h)
        result.fill(QColor(0, 0, 0, 0))
        painter = QPainter(result)
        painter.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.moveTo(radius, 0)
        path.lineTo(w - radius, 0)
        path.arcTo(w - radius * 2, 0, radius * 2, radius * 2, 90, -90)
        path.lineTo(w, h)
        path.lineTo(0, h)
        path.lineTo(0, radius)
        path.arcTo(0, 0, radius * 2, radius * 2, 180, -90)
        path.closeSubpath()
        painter.setClipPath(path)
        painter.drawPixmap(0, 0, cropped)
        painter.end()
        return result

    @staticmethod
    def _rounded_pixmap(src: QPixmap, w: int, h: int, radius: int = 8) -> QPixmap:
        from PySide6.QtGui import QPainter, QPainterPath, QColor
        scaled = src.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        ox = max(0, (scaled.width()  - w) // 2)
        oy = max(0, (scaled.height() - h) // 2)
        cropped = scaled.copy(ox, oy, w, h)

        result = QPixmap(w, h)
        result.fill(QColor(0, 0, 0, 0))
        painter = QPainter(result)
        painter.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(0, 0, w, h, radius, radius)
        painter.setClipPath(path)
        painter.drawPixmap(0, 0, cropped)
        painter.end()
        return result

    def _cols_for_width(self, viewport_width: int) -> int:
        available = max(viewport_width - 8, CARD_W)
        return max(1, available // (CARD_W + CARD_SPACING))

    def _card_width_for(self, viewport_width: int, cols: int) -> int:
        margins = 8
        spacing = CARD_SPACING * (cols - 1)
        return max(CARD_W, (viewport_width - margins - spacing) // cols) - 2

    def _reflow_modern_grid(self):
        if self._view_mode != "modern" or not self._items:
            return
        vw = self._scroll.viewport().width()
        cols = self._cols_for_width(vw)
        card_w = self._card_width_for(vw, cols)

        if cols == self._modern_cols_current and card_w == getattr(self, "_modern_card_w", 0):
            return
        moved = cols != self._modern_cols_current
        self._modern_cols_current = cols
        self._modern_card_w = card_w

        if moved:
            self._relayout_order(self._matching(self._search.text()))
        for card, _, _ in self._items:
            card.setFixedWidth(card_w)
            card.picture.setGeometry(0, 0, card_w - 2 * GLOW_PAD, CARD_IMG_H)

    def showEvent(self, event):
        super().showEvent(event)
        self._reflow_modern_grid()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow_modern_grid()

    def _build_card(self, carid: str, name: str, developer_added: bool,
                    variant_suffix: str = "") -> QFrame:
        card = QFrame()
        card.setObjectName("vehicle_card")
        card.setFixedHeight(THUMB_H + 16)
        card.setStyleSheet(f"""
            #vehicle_card {{
                background:{COLORS['frame_bg']};
                border-radius:8px;
                border:1px solid {COLORS['border']};
            }}
        """)

        row = QHBoxLayout(card)
        row.setContentsMargins(8, 8, 12, 8)
        row.setSpacing(12)

        thumb = _CardPicture(self._rounded_pixmap, radius=6, inset=1)
        thumb.setFixedSize(THUMB_W, THUMB_H)
        thumb.setAlignment(Qt.AlignCenter)
        thumb.setStyleSheet(f"""
            background:{COLORS['frame_bg']};
            border:1px solid {COLORS['border']};
            border-radius:7px;
        """)
        img_path = None
        if variant_suffix:
            imgs = _get_rebadge_images(carid, variant_suffix)
            img_path = imgs[0][1] if imgs else None
        if not img_path:
            img_path = _get_default_image(carid)
        if img_path and os.path.exists(img_path):
            thumb.set_picture(img_path)
        else:
            thumb.setText("🚗")
            thumb.setStyleSheet(thumb.styleSheet() + "font-size:22px;")
        row.addWidget(thumb)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.addStretch(1)

        name_row = QHBoxLayout()
        name_row.setSpacing(8)
        name_row.addWidget(_label(QLabel(name), "text", 14, True))
        if developer_added:
            name_row.addWidget(self._badge(card))
        name_row.addStretch(1)
        text_col.addLayout(name_row)

        id_text = f"{carid} ({variant_suffix})" if variant_suffix else carid
        text_col.addWidget(_label(QLabel(id_text), "text_secondary", 12))
        text_col.addStretch(1)

        row.addLayout(text_col, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        for button in self._vehicle_buttons(card, carid, name, developer_added, variant_suffix):
            button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            btn_row.addWidget(button)

        row.addLayout(btn_row)
        return card

    def _badge(self, parent: QWidget) -> QLabel:
        badge = QLabel(t("car_list.added_by_you", default="Added by you"), parent)
        badge.setStyleSheet(f"QLabel {{ background:{COLORS['card_hover']}; color:{COLORS['text_secondary']}; border:none;"
                            f"border-radius:8px; padding:1px 8px; font-size:11px; }}")
        return badge

    def _vehicle_buttons(self, card: QWidget, carid: str, name: str, added: bool, suffix: str) -> List[QPushButton]:
        buttons = []
        if not added or _get_local_uv_map_paths(carid):
            uv = self._mk_btn(t("car_list.get_uv_map"), lambda _c=False: (self._get_local_uv_map if added else self._get_uv_map)(carid),
                              "primary", compact=True, parent=card)
            uv.setToolTip(t("car_list.get_uv_map_tip", default="Saves the UV pictures that come with the vehicle."))
            buttons.append(uv)
        template = self._mk_btn(t("car_list.uv_template", default="UV Template"),
                                lambda _c=False: self._open_uv_exporter(carid, name, self._card_variant(card, suffix)),
                                "secondary", compact=True, parent=card)
        template.setToolTip(t("car_list.uv_template_tip", default="Draws a UV template from the 3D model, in the UV Exporter tab."))
        copy = self._mk_btn(t("car_list.copy_id"), lambda _c=False: self._copy_carid(carid), "secondary", compact=True, parent=card)
        copy.setToolTip(carid)
        return buttons + [template, copy]

    def _build_modern_card(self, carid: str, name: str, developer_added: bool,
                           variant_suffix: str = "") -> AnimatedCard:
        card = AnimatedCard(self._list_widget)
        card.setObjectName("vehicle_card")
        card.setFixedWidth(CARD_W)

        if variant_suffix:
            variants = _get_rebadge_images(carid, variant_suffix)
        else:
            variants = _get_variant_images(carid)
        card._variants    = variants
        card._variant_idx = 0

        inner_w = CARD_W - 2 * GLOW_PAD
        col = QVBoxLayout(card)
        col.setContentsMargins(GLOW_PAD, GLOW_PAD, GLOW_PAD, GLOW_PAD + 5)
        col.setSpacing(8)

        img_container = QFrame(card)
        img_container.setObjectName("vehicle_img_container")
        img_container.setFixedHeight(CARD_IMG_H)
        img_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        img_container.setStyleSheet(
            f"QFrame {{ background:{COLORS['frame_bg']};"
            f"border:none;"
            f"border-top-left-radius:9px; border-top-right-radius:9px; }}"
        )

        img_lbl = card.picture = _CardPicture(self._rounded_top_pixmap, radius=11, parent=img_container)
        img_lbl.setObjectName("vehicle_img")
        img_lbl.setAlignment(Qt.AlignCenter)
        img_lbl.setStyleSheet("background:transparent;border:none;")
        img_lbl.setGeometry(0, 0, inner_w, CARD_IMG_H)

        if variants:
            first_label, first_path = variants[0]
            card.setProperty("img_path", first_path)
            img_lbl.set_picture(first_path)
        else:
            card.setProperty("img_path", "")
            img_lbl.setText("🚗")
            img_lbl.setStyleSheet("background:transparent;border:none;font-size:48px;")

        if len(variants) > 1:
            _NAV_BTN = """
                QPushButton {{
                    background: rgba(0,0,0,110);
                    color: white;
                    border-radius: {r}px;
                    border: none;
                    font-size: 18px;
                    font-weight: bold;
                    padding: 0px;
                }}
                QPushButton:hover {{ background: rgba(0,0,0,210); }}
            """

            prev_btn = QPushButton("‹", img_container)
            prev_btn.setFixedSize(26, 38)
            prev_btn.setStyleSheet(_NAV_BTN.format(r=6))
            prev_btn.setCursor(Qt.PointingHandCursor)
            prev_btn.raise_()

            next_btn = QPushButton("›", img_container)
            next_btn.setFixedSize(26, 38)
            next_btn.setStyleSheet(_NAV_BTN.format(r=6))
            next_btn.setCursor(Qt.PointingHandCursor)
            next_btn.raise_()

            var_lbl = QLabel(variants[0][0], img_container)
            var_lbl.setObjectName("variant_label")
            var_lbl.setFont(font(9, "bold"))
            var_lbl.setStyleSheet("""
                QLabel {
                    color: white;
                    background: rgba(0,0,0,145);
                    border-radius: 4px;
                    padding: 2px 6px;
                    border: none;
                }
            """)
            var_lbl.adjustSize()
            var_lbl.raise_()

            dot_size   = 6
            dot_gap    = 4
            dot_widgets: List[QLabel] = []
            for di in range(len(variants)):
                d = QLabel(img_container)
                d.setFixedSize(dot_size, dot_size)
                d.setStyleSheet(
                    "background:white;border-radius:3px;border:none;"
                    if di == 0 else
                    "background:rgba(255,255,255,90);border-radius:3px;border:none;"
                )
                d.raise_()
                dot_widgets.append(d)

            def _reposition(w, h,
                            pb=prev_btn, nb=next_btn,
                            vl=var_lbl, dws=dot_widgets,
                            il=img_lbl, ds=dot_size, dg=dot_gap):
                il.setGeometry(0, 0, w, h)
                pb.move(4, (h - pb.height()) // 2)
                nb.move(w - nb.width() - 4, (h - nb.height()) // 2)
                vl.move(6, h - vl.height() - 6)
                dots_w = len(dws) * ds + (len(dws) - 1) * dg
                dx = (w - dots_w) // 2
                dy = h - ds - 4
                for di, dw in enumerate(dws):
                    dw.move(dx + di * (ds + dg), dy)

            _reposition(img_container.width() or inner_w, CARD_IMG_H)

            img_container.resizeEvent = lambda ev, rp=_reposition: rp(
                ev.size().width(), ev.size().height()
            )

            def _switch(delta, c=card, lbl=img_lbl, vl=var_lbl, dws=dot_widgets):
                c._variant_idx = (c._variant_idx + delta) % len(c._variants)
                v_label, v_path = c._variants[c._variant_idx]
                c.setProperty("img_path", v_path)
                vl.setText(v_label)
                vl.adjustSize()
                vl.move(6, img_container.height() - vl.height() - 6)
                lbl.set_picture(v_path)
                for di, dw in enumerate(dws):
                    dw.setStyleSheet(
                        "background:white;border-radius:3px;border:none;"
                        if di == c._variant_idx else
                        "background:rgba(255,255,255,90);border-radius:3px;border:none;"
                    )

            prev_btn.clicked.connect(lambda _=False: _switch(-1))
            next_btn.clicked.connect(lambda _=False: _switch(1))

        col.addWidget(img_container)

        info = QWidget(card)
        info.setStyleSheet("background:transparent;border:none;")
        info_col = QVBoxLayout(info)
        info_col.setContentsMargins(10, 0, 10, 0)
        info_col.setSpacing(3)

        name_lbl = _label(QLabel(name, info), "text", 14, True)
        name_lbl.setWordWrap(True)
        info_col.addWidget(name_lbl)

        id_row = QHBoxLayout()
        id_row.setSpacing(8)
        id_row.addWidget(_label(QLabel(f"{carid} ({variant_suffix})" if variant_suffix else carid, info), "text_secondary", 12))
        id_row.addStretch(1)
        if developer_added:
            id_row.addWidget(self._badge(info))
        info_col.addLayout(id_row)

        col.addWidget(info)

        btn_container = QWidget(card)
        btn_container.setStyleSheet("background:transparent;border:none;")
        btn_row = QHBoxLayout(btn_container)
        btn_row.setContentsMargins(8, 0, 8, 0)
        btn_row.setSpacing(6)
        for button in self._vehicle_buttons(card, carid, name, developer_added, variant_suffix):
            btn_row.addWidget(button)

        col.addWidget(btn_container)

        return card

    def _mk_btn(self, text: str, cmd, style: str = "primary", compact: bool = False,
                parent: Optional[QWidget] = None) -> QPushButton:
        btn = QPushButton(text, parent)
        btn.setFixedHeight(32 if compact else 36)
        if not compact:
            btn.setMinimumWidth(100)
        btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet(self._btn_qss(style, compact))
        btn.clicked.connect(cmd)
        return btn

    @staticmethod
    def _btn_qss(style: str, compact: bool) -> str:
        if style == "primary":
            bg, bgh, tc, border = COLORS["accent"], COLORS["accent_hover"], COLORS["accent_text"], COLORS["accent"]
        else:
            bg, bgh, tc = COLORS["card_bg"], COLORS.get("card_hover", COLORS["card_bg"]), COLORS["text"]
            border = COLORS["border"]
        return f"""
            QPushButton {{
                background:{bg};color:{tc};
                border-radius:7px;border:1px solid {border};
                padding:4px {"10px" if compact else "14px"};
                font-size:12px;font-weight:bold;
            }}
            QPushButton:hover {{ background:{bgh}; }}
        """

    def _notify(self, msg: str, kind: str = "info", duration: int = 3000):
        try:
            mw = self.window()
            if hasattr(mw, "show_notification"):
                mw.show_notification(msg, type=kind, duration=duration)
                return
        except Exception as _exc:
            print(f"[WARNING] _notify: {type(_exc).__name__}: {_exc}")
        print(f"[{kind.upper()}] {msg}")

    def _filter(self, text: str):
        print(f"[DEBUG] _filter: query={text!r}")
        matches = self._matching(text)
        shown = {id(card) for card, _, _ in matches}
        for card, _, _ in self._items:
            card.setVisible(id(card) in shown)
        self._relayout_order(matches)
        self._sync_count(len(matches))
        self._scroll.verticalScrollBar().setValue(0)

    def _matching(self, text: str) -> list:
        words = text.lower().split()
        return [item for item in self._items if (item[0].added or not self._only_added)
                and all(word in item[0].words for word in words)]

    def _sync_count(self, shown: int) -> None:
        total = len(self._items)
        self._count.setText(
            t("car_list.count", count=total, default=f"{total} vehicles") if shown == total else
            t("car_list.count_some", shown=shown, count=total, default=f"{shown} of {total} vehicles"))
        searched = self._search.text().strip()
        self._nothing_text.setText(t("car_list.no_results_for", text=searched, default=f"Nothing matches “{searched}”.") if searched else "")
        self._nothing.setVisible(not shown)
        self._scroll.setVisible(bool(shown))

    def _relayout_order(self, ordered: list):
        if self._view_mode == "modern":
            for card, _, _ in self._items:
                self._list_layout.removeWidget(card)
            for idx, (card, _, _) in enumerate(ordered):
                r, c = divmod(idx, self._modern_cols_current or 1)
                self._list_layout.addWidget(card, r, c)
        else:
            while self._list_layout.count() > 1:
                self._list_layout.takeAt(0)
            for i, (w, _, _) in enumerate(ordered):
                self._list_layout.insertWidget(i, w)

    def refresh_ui(self):
        self._dress()
        self._items.clear()
        if hasattr(state, "carlist_items"):
            state.carlist_items.clear()
        self._rebuild_inner()
        self._populate()
        self._reflow_modern_grid()
        if self._search.text() or self._only_added:
            self._filter(self._search.text())

    def refresh_vehicle_list(self):
        print("[DEBUG] refresh_vehicle_list: refreshing car list UI")
        self.refresh_ui()
        print(f"[DEBUG] CarListTab: Vehicle list refreshed with {len(self._items)} vehicles")

    def _copy_carid(self, carid: str):
        print(f"[DEBUG] _copy_carid: copying {carid!r} to clipboard")
        QApplication.clipboard().setText(carid)
        self._notify(t("car_list.copied_to_clipboard", carid=carid), "success", 2000)
        print(f"[DEBUG] Car ID '{carid}' copied to clipboard")

    @staticmethod
    def _card_variant(card, suffix: str = "") -> str:
        if suffix:
            return suffix
        try:
            label = card._variants[card._variant_idx][0]
        except (AttributeError, IndexError, TypeError):
            return ""
        return "" if label.lower() == "default" else label.lower().replace(" ", "_")

    def _open_uv_exporter(self, carid: str, name: str = "", variant: str = ""):
        mw = self.window()
        tab = getattr(mw, "tabs", {}).get("uv_exporter")
        if tab is None or not hasattr(tab, "load_for_car"):
            self._notify(t("car_list.uv_exporter_unavailable"), "error", 4000)
            return
        topbar = getattr(mw, "topbar", None)
        if topbar is not None:
            topbar.view_changed.emit("uv_exporter")
        try:
            tab.load_for_car(carid, name, variant=variant)
        except TypeError:
            tab.load_for_car(carid, name)

    def _get_local_uv_map(self, carid: str):
        uv_paths = _get_local_uv_map_paths(carid)
        if not uv_paths:
            self._notify(
                t("car_list.no_uv_files_found", carid=carid), "error", 4000
            )
            return

        if len(uv_paths) == 1:
            selected = [(uv_paths[0], "")]
        else:
            found_files = [(p, p) for p in uv_paths]
            dlg = _UVSelectDialog(self, carid, found_files)
            if dlg.exec() != QDialog.Accepted or not dlg.selected_files:
                return
            selected = dlg.selected_files

        self._save_uv_files_local(selected)

    def _save_uv_files_local(self, selected: List[Tuple[str, str]]):
        if len(selected) == 1:
            src_path, _ = selected[0]
            ext  = os.path.splitext(src_path)[1]
            dest, _ = QFileDialog.getSaveFileName(
                self,
                t("car_list.save_uv_dialog"),
                os.path.basename(src_path),
                f"Image Files (*{ext});;All Files (*.*)",
            )
            if not dest:
                return
            try:
                import shutil as _shutil
                _shutil.copy2(src_path, dest)
                self._notify(t("car_list.uv_extracted"), "success", 3000)
            except Exception as e:
                print(f"[WARNING] _save_uv_files_local: {type(e).__name__}: {e}")
                self._notify(t('car_list.failed_save_uv', error=describe_error(e)), 'error', 4000)
        else:
            dest_folder = QFileDialog.getExistingDirectory(
                self, t("car_list.save_uv_folder")
            )
            if not dest_folder:
                return
            import shutil as _shutil
            ok = 0
            for src_path, _ in selected:
                try:
                    _shutil.copy2(src_path, os.path.join(dest_folder, os.path.basename(src_path)))
                    ok += 1
                except Exception as e:
                    print(f"[DEBUG] Failed to copy {os.path.basename(src_path)}: {e}")
            self._notify(
                t("car_list.uv_extracted_count", ok=ok, total=len(selected)),
                "success", 3000,
            )

    def _get_uv_map(self, carid: str):
        try:
            from core.settings import get_beamng_install_path
        except ImportError as _exc:
            print(f"[WARNING] _get_uv_map: {type(_exc).__name__}: {_exc}")
            self._notify(t('car_list.import_error'), 'error')
            return

        beamng_install = get_beamng_install_path()
        if not beamng_install:
            self._notify(
                t("car_list.beamng_not_configured") + " " + t("car_list.no_beamng_path"),
                "warning", 5000,
            )
            return

        beamng_path = os.path.join(beamng_install, "content", "vehicles")
        if not os.path.exists(beamng_path):
            self._notify(
                t("car_list.vehicles_folder_not_found", path=beamng_path), "error", 5000
            )
            return

        zip_file_path = os.path.join(beamng_path, f"{carid}.zip")
        if not os.path.exists(zip_file_path):
            self._notify(t("car_list.vehicle_zip_not_found", carid=carid), "error", 4000)
            return

        try:
            found_files = self._find_uv_files(carid, zip_file_path, beamng_path)
        except zipfile.BadZipFile as _exc:
            print(f"[WARNING] _get_uv_map: {type(_exc).__name__}: {_exc}")
            self._notify(t('car_list.invalid_zip', carid=carid), 'error', 4000)
            return
        except Exception as e:
            print(f"[WARNING] _get_uv_map: {type(e).__name__}: {e}")
            self._notify(t('car_list.failed_search_zip', carid=carid, error=describe_error(e)), 'error', 4000)
            import traceback
            traceback.print_exc()
            return

        if not found_files:
            self._notify(t("car_list.no_uv_files_found", carid=carid), "error", 4000)
            print(f"[DEBUG] UV Map search failed: no UV files found in {zip_file_path}")
            return

        if len(found_files) == 1:
            selected = found_files
        else:
            dlg = _UVSelectDialog(self, carid, found_files)
            if dlg.exec() != QDialog.Accepted or not dlg.selected_files:
                print("[DEBUG] User cancelled UV map selection")
                return
            selected = dlg.selected_files

        self._save_uv_files(selected)

    def _find_uv_files(
        self,
        carid: str,
        zip_file_path: str,
        beamng_path: str,
    ) -> List[Tuple[str, str]]:
        found: List[Tuple[str, str]] = []
        search_common = False
        common_search_dirs: List[str] = []

        with zipfile.ZipFile(zip_file_path, "r") as z:
            for fp in z.namelist():
                if "ambulance" in os.path.basename(fp).lower():
                    search_common = True
                    common_search_dirs.append("vehicles/common/pickup/")
                    break

        with zipfile.ZipFile(zip_file_path, "r") as z:
            target_dir = f"vehicles/{carid}/"
            for fp in z.namelist():
                if fp.startswith(target_dir) and self._is_uv_file(fp):
                    found.append((fp, zip_file_path))

        if search_common:
            common_zip = os.path.join(beamng_path, "common.zip")
            if os.path.exists(common_zip):
                print("[DEBUG] Also searching in common.zip for ambulance UV maps…")
                with zipfile.ZipFile(common_zip, "r") as z:
                    for search_dir in common_search_dirs:
                        for fp in z.namelist():
                            if fp.startswith(search_dir) and self._is_uv_file(fp):
                                found.append((fp, common_zip))

        return found

    @staticmethod
    def _is_uv_file(file_path: str) -> bool:
        fn = os.path.basename(file_path).lower()
        if not fn.endswith((".dds", ".png", ".jpg", ".jpeg")):
            return False
        has_uv = (
            "uv" in fn
            or "uvmap" in fn
            or "uv1_layout" in fn
            or "uv_layout" in fn
        )
        if not has_uv:
            return False
        if "color" in fn:
            return False
        if re.search(r"_skin_\w+_uv\d+\.", fn):
            return False
        return True

    def _save_uv_files(self, selected: List[Tuple[str, str]]):
        print(f"[DEBUG] _save_uv_files: saving {len(selected)} UV file(s)")
        if len(selected) == 1:
            file_path, source_zip = selected[0]
            ext = os.path.splitext(file_path)[1]
            dest, _ = QFileDialog.getSaveFileName(
                self,
                t("car_list.save_uv_dialog"),
                os.path.basename(file_path),
                f"Image Files (*{ext});;All Files (*.*)",
            )
            if not dest:
                return
            try:
                with zipfile.ZipFile(source_zip, "r") as z:
                    with z.open(file_path) as src, open(dest, "wb") as dst:
                        dst.write(src.read())
                self._notify(t("car_list.uv_extracted"), "success", 3000)
                print(f"[DEBUG] UV Map extracted: {file_path} → {dest}")
            except Exception as e:
                print(f"[WARNING] _save_uv_files: {type(e).__name__}: {e}")
                self._notify(t('car_list.failed_save_uv', error=describe_error(e)), 'error', 4000)
        else:
            dest_folder = QFileDialog.getExistingDirectory(
                self, t("car_list.save_uv_folder")
            )
            if not dest_folder:
                return
            ok = 0
            for file_path, source_zip in selected:
                filename = os.path.basename(file_path)
                dest = os.path.join(dest_folder, filename)
                try:
                    with zipfile.ZipFile(source_zip, "r") as z:
                        with z.open(file_path) as src, open(dest, "wb") as dst:
                            dst.write(src.read())
                    ok += 1
                    print(f"[DEBUG] UV Map extracted: {filename} → {dest}")
                except Exception as e:
                    print(f"[DEBUG] Failed to extract {filename}: {e}")
            self._notify(
                t("car_list.uv_extracted_count", ok=ok, total=len(selected)),
                "success", 3000,
            )
