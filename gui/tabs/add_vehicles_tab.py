from __future__ import annotations

import os
import shutil
import traceback
from types import SimpleNamespace
from typing import Callable, List, Optional

from PySide6.QtCore    import QPointF, QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui     import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QBoxLayout, QButtonGroup, QCheckBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from core import names
from core.user_errors import describe_text as describe_error_text, unexplained
from gui.components.dialog_kit import checkbox_qss
from gui.state import state
from gui.tabs.car_list import (
    CarListTab, THUMB_H, THUMB_W, _CardPicture, _get_default_image, _get_rebadge_images,
)
from gui.theme import COLORS
from gui.widgets import ElidedLabel, Sign as _Sign

try:
    from core.localization import t
except Exception as _e:
    print(f"[WARNING] add_vehicles tab: localization unavailable ({type(_e).__name__}: {_e})")
    traceback.print_exc()
    def t(key, **kw): return kw.get("default", key)

try:
    from core.add_vehicles import (
        _variant_already_exists, delete_custom_variant, delete_custom_vehicle,
        process_custom_variant, process_custom_vehicle,
    )
    from utils.file_ops import load_added_variants_json, load_added_vehicles_json
    _BACKEND_OK = True
except Exception as _e:
    print(f"[ERROR] add_vehicles tab: backend import failed: {type(_e).__name__}: {_e}")
    traceback.print_exc()
    _BACKEND_OK = False

try:
    from core import mod_kinds
    from core.mod_scanner import ScanStopped, mods_in, scan_mod
    _SCANNER_OK = True
except Exception as _e:
    print(f"[ERROR] add_vehicles tab: mod_scanner import failed: {type(_e).__name__}: {_e}")
    traceback.print_exc()
    _SCANNER_OK = False

try:
    from core.uv_exporter import mod_locations as _mod_locations
except Exception as _e:
    print(f"[WARNING] add_vehicles tab: mod_locations unavailable ({type(_e).__name__}: {_e})")
    _mod_locations = None

try:
    from core.settings import (
        get_mods_folder_path as _get_mods_folder_path,
        get_vehicle_previews_dir as _get_vehicle_previews_dir,
    )
except Exception as _e:
    print(f"[WARNING] add_vehicles tab: settings unavailable ({type(_e).__name__}: {_e})")
    traceback.print_exc()
    def _get_mods_folder_path(): return ""
    def _get_vehicle_previews_dir():
        return os.path.join(os.path.expanduser("~"), "BeamSkinStudio", "vehicle_previews")


def _mods_start_dir() -> str:
    p = _get_mods_folder_path()
    return p if p and os.path.isdir(p) else ""


def _added_vehicles() -> dict:
    return load_added_vehicles_json() if _BACKEND_OK else {}


def _added_variants() -> dict:
    return load_added_variants_json() if _BACKEND_OK else {}


def _carid_exists(carid: str) -> bool:
    return carid in state.vehicle_ids or carid in _added_vehicles()


def _known_cars() -> set:
    known = set(state.vehicle_ids) | set(_added_vehicles())
    try:
        from core.config import VEHICLE_IDS
        known |= set(VEHICLE_IDS)
    except Exception as e:
        print(f"[WARNING] add_vehicles tab: {type(e).__name__}: {e}")
    return known


def _car_name(carid: str) -> str:
    try:
        from core.config import VEHICLE_IDS
    except Exception:
        VEHICLE_IDS = {}
    return VEHICLE_IDS.get(carid) or _added_vehicles().get(carid) or carid


def _is_variant(item) -> bool:
    return hasattr(item, "suffix")


def _is_added(item) -> bool:
    if not _is_variant(item):
        return _carid_exists(item.carid)
    if f"{item.carid}__{item.suffix.lower()}" in _added_variants():
        return True
    return _BACKEND_OK and _variant_already_exists(item.carid, item.suffix.lower())


def _copy_uv_maps_to_images(carid: str, uv_map_paths: list) -> None:
    if not uv_map_paths:
        return
    dest_dir = os.path.join(_get_vehicle_previews_dir(), carid)
    os.makedirs(dest_dir, exist_ok=True)
    for src in uv_map_paths:
        try:
            dest = os.path.join(dest_dir, os.path.basename(src))
            if not os.path.exists(dest):
                shutil.copy2(src, dest)
                print(f"[add_vehicles] Copied UV map: {os.path.basename(src)} → {dest_dir}")
        except Exception as e:
            print(f"[WARNING] _copy_uv_maps_to_images: could not copy {src}: {e}")


def _discard_widget(w: QWidget) -> None:
    focus = w.window().focusWidget()
    if focus is not None and (focus is w or w.isAncestorOf(focus)):
        focus.clearFocus()
    w.hide()
    parent = w.parentWidget()
    lay = parent.layout() if parent is not None else None
    if lay is not None:
        lay.removeWidget(w)
    w.deleteLater()


def _holder() -> QWidget:
    w = QWidget()
    w.setObjectName("avHolder")
    w.setStyleSheet("QWidget#avHolder { background:transparent; border:none; }")
    return w


def _dress(widget: QWidget, qss: str) -> None:
    if widget.styleSheet() != qss:
        widget.setStyleSheet(qss)


def _text(label: QLabel, color: str = "text", size: int = 13, bold: bool = False) -> QLabel:
    _dress(label, f"QLabel {{ color:{COLORS[color]}; background:transparent; border:none;"
                  f" font-size:{size}px; font-weight:{'bold' if bold else 'normal'}; }}")
    return label


def _frame_qss(name: str, bg: str = "card_bg", radius: int = 10) -> str:
    return (f"QFrame#{name} {{ background:{COLORS[bg]}; border:1px solid {COLORS['border']};"
            f" border-radius:{radius}px; }}")


def _button_qss(kind: str) -> str:
    bg, over, text, edge = COLORS["card_bg"], COLORS["card_hover"], COLORS["text"], COLORS["border"]
    edge_over = COLORS["accent"]
    if kind == "primary":
        bg, over, text = COLORS["accent"], COLORS["accent_hover"], COLORS["accent_text"]
        edge = edge_over = "transparent"
    elif kind == "delete":
        text, edge_over = COLORS["text_secondary"], COLORS["error"]
    hover_text = COLORS["error"] if kind == "delete" else text
    return f"""
        QPushButton {{ background:{bg}; color:{text}; border:1px solid {edge}; border-radius:8px;
                       padding:0 14px; font-size:12px; font-weight:bold; }}
        QPushButton:hover {{ background:{over}; color:{hover_text}; border-color:{edge_over}; }}
        QPushButton:checked {{ background:{COLORS['accent']}; color:{COLORS['accent_text']}; border-color:{COLORS['accent']}; }}
        QPushButton:disabled {{ background:{COLORS['border']}; color:{COLORS['text_muted']}; border-color:transparent; }}
    """


def _link_qss() -> str:
    return (f"QPushButton {{ background:transparent; color:{COLORS['text_secondary']}; border:none;"
            f" padding:0 4px; font-size:12px; font-weight:bold; }}"
            f"QPushButton:hover {{ color:{COLORS['accent']}; }}")


def _entry_qss(size: int = 13, bold: bool = False, bg: str = "frame_bg") -> str:
    return f"""
        QLineEdit {{
            background:{COLORS[bg]}; color:{COLORS['text']};
            border:1px solid {COLORS['border']}; border-radius:7px; padding:3px 9px;
            font-size:{size}px; font-weight:{'bold' if bold else 'normal'};
            selection-background-color:{COLORS['accent']};
        }}
        QLineEdit:hover {{ border-color:{COLORS['text_muted']}; }}
        QLineEdit:focus {{ border-color:{COLORS['border_focus']}; }}
        QLineEdit:read-only {{ color:{COLORS['text_secondary']}; }}
        QLineEdit:disabled {{ background:transparent; border-color:transparent; padding-left:1px; color:{COLORS['text']}; }}
    """


def _button(run: Callable, height: int = 34) -> QPushButton:
    btn = QPushButton()
    btn.setFixedHeight(height)
    btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    btn.setCursor(Qt.PointingHandCursor)
    btn.clicked.connect(lambda _c=False: run())
    return btn


class _Picture(_CardPicture):

    def __init__(self, path: str = "", parent: Optional[QWidget] = None):
        super().__init__(CarListTab._rounded_pixmap, radius=6, inset=1, parent=parent)
        self.setFixedSize(THUMB_W, THUMB_H)
        self.dress()
        if path and os.path.isfile(path):
            self.set_picture(path)

    def dress(self) -> None:
        _dress(self, f"QLabel {{ background:{COLORS['card_hover']}; border:1px solid {COLORS['border']}; border-radius:7px; }}")

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._path:
            return
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor(COLORS["text_muted"]), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            x, y = self.width() / 2, self.height() / 2
            p.drawPolyline([QPointF(x + dx, y + dy) for dx, dy in (
                (-13, 7), (-20, 7), (-20, 0), (-12, -2), (-6, -9), (7, -9), (13, -2), (20, 0), (20, 7), (13, 7))])
            p.drawLine(QPointF(x - 5, y + 7), QPointF(x + 5, y + 7))
            for dx in (-9, 9):
                p.drawEllipse(QPointF(x + dx, y + 7), 3.6, 3.6)


class _Panel(QFrame):

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("avPanel")
        self.col = QVBoxLayout(self)
        self.col.setContentsMargins(12, 12, 12, 12)
        self.col.setSpacing(8)
        self.head = QHBoxLayout()
        self.head.setContentsMargins(4, 0, 4, 2)
        self.head.setSpacing(8)
        self._marker = QFrame()
        self._marker.setFixedSize(3, 16)
        self.title = QLabel()
        self.head.addWidget(self._marker)
        self.head.addWidget(self.title)
        self.head.addStretch(1)
        self.col.addLayout(self.head)

    def dress_panel(self, title: str) -> None:
        _dress(self, _frame_qss("avPanel"))
        _dress(self._marker, f"background:{COLORS['accent']};border:none;border-radius:1px;")
        _text(self.title, "text", 15, True).setText(title)


class _ScanWorker(QThread):
    progress = Signal(float)
    scanned  = Signal(object)
    failed   = Signal(str)

    def __init__(self, path: str, known: set, beside: list, parent=None):
        super().__init__(parent)
        self._path, self._known, self._beside = path, known, beside
        self._stop, self._told = False, -1.0

    def stop(self) -> None:
        self._stop = True

    def _tell(self, part: float) -> None:
        if part - self._told >= 0.02:
            self._told = part
            self.progress.emit(part)

    def run(self):
        try:
            self.scanned.emit(scan_mod(self._path, known_carids=self._known, progress=self._tell,
                                       stopped=lambda: self._stop, beside=self._beside))
        except ScanStopped:
            print(f"[add_vehicles] Scan stopped: {self._path!r}")
        except Exception as e:
            print(f"[WARNING] _ScanWorker: {type(e).__name__}: {e}")
            traceback.print_exc()
            self.failed.emit(str(e))


class _ImportWorker(QThread):
    item_done = Signal(int, bool)

    def __init__(self, tasks: list, parent=None):
        super().__init__(parent)
        self._tasks = tasks

    def run(self):
        for number, (item, name) in enumerate(self._tasks):
            self.item_done.emit(number, self._add(item, name))

    @staticmethod
    def _add(item, name: str) -> bool:
        try:
            if _is_added(item):
                return False
            if _is_variant(item):
                ok = process_custom_variant(
                    carid          = item.carid,
                    variant_suffix = item.suffix,
                    json_path      = item.json_path,
                    jbeam_path     = item.jbeam_path,
                    image_path     = item.image_path,
                    info_json_path = item.info_json_path,
                    single_layer   = bool(getattr(item, "single_layer", False)),
                    label          = name,
                    kind           = getattr(item, "kind", "") or "",
                    mod_path       = getattr(item, "source_path", "") or "",
                    uv_map_paths   = getattr(item, "uv_map_paths", []),
                    plan           = item.plan,
                    configs        = getattr(item, "configs", []),
                )
            else:
                ok = process_custom_vehicle(
                    carid      = item.carid,
                    carname    = name,
                    json_path  = item.json_path,
                    jbeam_path = item.jbeam_path,
                    image_path = item.image_path,
                    info_json_path = item.info_json_path,
                    plan       = item.plan,
                )
                if ok:
                    _copy_uv_maps_to_images(item.carid, getattr(item, "uv_map_paths", []))
            source = getattr(item, "source_path", None)
            if ok and source and _mod_locations is not None:
                _mod_locations.register(item.carid, source, addon=_is_variant(item))
            return bool(ok)
        except Exception as e:
            print(f"[ERROR] _ImportWorker._add failed: {type(e).__name__}: {e}")
            traceback.print_exc()
            return False


def _kind_text(kind: str) -> str:
    return {"vehicle": t("add_vehicles.kind_vehicle", default="New vehicle"),
            "addon":   t("add_vehicles.kind_addon", default="Add-on body")
            }.get(kind) or t("add_vehicles.kind_variant", default="Body variant")


def _textures_text(single: bool) -> str:
    return (t("add_vehicles.one_texture_short", default="1 texture") if single
            else t("add_vehicles.two_textures_short", default="2 textures"))


def _problem_text(problem: str) -> str:
    return {"no_slot":      t("add_vehicles.problem_no_slot", default="This vehicle has no slot for skins (paint_design), so the game can’t show any on it."),
            "not_readable": t("add_vehicles.problem_not_readable", default="This vehicle’s files are damaged and can’t be read."),
            }.get(problem) or t("add_vehicles.problem_no_material", default="No paint was found that a skin could cover. Its materials may come from another mod.")


class _ItemRow(QFrame):
    changed = Signal()

    def __init__(self, item, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.item  = item
        self.waits = False
        self.state = "added_before" if getattr(item, "added_before", False) or _is_added(item) else (
            "ready" if item.ready else "missing")
        self.setObjectName("avItem")
        self.setFixedHeight(THUMB_H + 18)

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 14, 8)
        row.setSpacing(12)
        self.check = QCheckBox()
        self.check.setChecked(self.state == "ready")
        self.check.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.check.toggled.connect(lambda _on: self.changed.emit())
        row.addWidget(self.check)
        self._picture = _Picture(item.image_path or "")
        row.addWidget(self._picture)

        col = QVBoxLayout()
        col.setSpacing(4)
        col.addStretch(1)
        self.name = QLineEdit(item.display_name)
        self.name.setFixedHeight(28)
        self.name.setMaximumWidth(380)
        self.name.setCursorPosition(0)
        self._details = ElidedLabel()
        self._details.setTextFormat(Qt.PlainText)
        self._details.setContentsMargins(2, 0, 0, 0)
        line = QHBoxLayout()
        line.addWidget(self.name, 100)
        line.addStretch(1)
        col.addLayout(line)
        col.addWidget(self._details)
        col.addStretch(1)
        row.addLayout(col, 1)

        self._sign  = _Sign(size=18)
        self._label = QLabel()
        row.addWidget(self._sign)
        row.addWidget(self._label)
        self.dress()

    def display_name(self) -> str:
        return self.name.text().strip() or self.item.display_name

    def set_state(self, state_: str) -> None:
        self.state = state_
        self.dress()

    def can_be_added(self) -> bool:
        return self.state == "ready" and not self.waits

    def is_chosen(self) -> bool:
        return self.can_be_added() and self.check.isChecked()

    def set_waits(self, waits: bool) -> None:
        if waits != self.waits:
            self.waits = waits
            self.dress()

    def _details_text(self) -> str:
        item = self.item
        if self.state == "missing":
            if item.plan is not None:
                return _problem_text(item.plan.problem)
            if not item.json_path:
                return t("add_vehicles.missing_json", default="The skin materials file (.materials.json) is missing in this mod.")
            return t("add_vehicles.missing_jbeam", default="The skin .jbeam file is missing in this mod.")
        if self.waits and self.state == "ready":
            return t("add_vehicles.car_first", default="Add {car} first", car=getattr(item, "car_name", "") or _car_name(item.carid))
        if _is_variant(item):
            parts = [t("add_vehicles.body_for", default="Body for {car}", car=getattr(item, "car_name", "") or _car_name(item.carid)),
                     _textures_text(bool(getattr(item, "single_layer", False)))]
        else:
            parts = [item.carid]
        if getattr(item, "uv_map_paths", None):
            parts.append(t("add_vehicles.with_uv_map", default="with UV map"))
        if self._from_paint():
            parts.append(t("add_vehicles.from_paint", default="made from its paint"))
        return "  ·  ".join(parts)

    def _from_paint(self) -> bool:
        plan = getattr(self.item, "plan", None)
        return plan is not None and plan.from_paint

    def _tip(self) -> str:
        item, lines = self.item, []
        if self._from_paint():
            lines.append(t("add_vehicles.from_paint_tip", default="This mod brings no skins to learn from, so its paint "
                                                                  "was used. Check your first skin in the game."))
        if getattr(item, "kind", "") == "addon":
            lines.append(t("add_vehicles.addon_tooltip", carid=getattr(item, "car_name", "") or _car_name(item.carid),
                           default="Adds a body to {carid}. Skins made for it also cover the add-on's own panels."))
            if getattr(item, "new_materials", None):
                lines.append(t("add_vehicles.addon_materials", default="New skin materials: ") + ", ".join(item.new_materials))
        return "\n".join(lines)

    def dress(self) -> None:
        ready = self.can_be_added()
        _dress(self, _frame_qss("avItem", "card_bg", 8))
        _dress(self.check, checkbox_qss())
        self.check.setEnabled(ready)
        self.check.setVisible(self.state in ("ready", "missing"))
        _dress(self.name, _entry_qss(14, True))
        self.name.setEnabled(ready)
        self.name.setToolTip(t("add_vehicles.name_tip", default="The name shown in BeamSkin Studio. Click to change it.") if ready else "")
        _text(self._details, "warning" if self.state == "missing" else "text_secondary", 12).setText(self._details_text())
        self._details.setToolTip(self._details_text() if self.state == "missing" else self._tip())
        self._picture.dress()
        kind = "vehicle" if not _is_variant(self.item) else getattr(self.item, "kind", "")
        text, sign, color = {
            "missing":      (t("add_vehicles.state_missing", default="Can’t be added"), "warning", "warning"),
            "added_before": (t("add_vehicles.state_already", default="Already added"), "ok", "text_secondary"),
            "added":        (t("add_vehicles.state_added", default="Added"), "ok", "success"),
            "failed":       (t("add_vehicles.state_not_added", default="Couldn’t be added"), "error", "error"),
        }.get(self.state, (_kind_text(kind), "", "text_secondary"))
        self._sign.setVisible(bool(sign))
        self._sign.set_kind(sign or "waiting")
        _text(self._label, color, 12, True).setText(text)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if self.state == "ready" and self.check.isEnabled() and event.button() == Qt.LeftButton:
            self.check.toggle()


class _AddonRow(QFrame):

    def __init__(self, addon, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.addon = addon
        self.setObjectName("avItem")
        self.setFixedHeight(THUMB_H + 18)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 14, 8)
        row.setSpacing(12)
        self._picture = _Picture(addon.image_path or "")
        row.addWidget(self._picture)
        col = QVBoxLayout()
        col.setSpacing(4)
        col.addStretch(1)
        self.name, self._details = ElidedLabel(addon.display_name), ElidedLabel()
        for label in (self.name, self._details):
            label.setTextFormat(Qt.PlainText)
            label.setContentsMargins(2, 0, 0, 0)
            col.addWidget(label)
        col.addStretch(1)
        row.addLayout(col, 1)
        self._label = QLabel()
        row.addWidget(self._label)
        self.dress()

    def _cars(self) -> str:
        return ", ".join(car.name for car in self.addon.cars)

    def _texts(self) -> tuple:
        addon, car, cars = self.addon, self.addon.cars[0], self._cars()
        count = t("add_vehicles.config_count", default="Configurations: {count}", count=addon.configs) if addon.configs else ""
        if addon.kind == mod_kinds.SHARED:
            return ([t("add_vehicles.for_all_vehicles", default="Wheels and other parts for all vehicles") if car.carid.lower() == "common"
                     else t("add_vehicles.for_traffic", default="Traffic cars for the game"), count], False,
                    t("add_vehicles.parts_tip", default="It brings no painted bodywork, so skins have nothing to cover. Nothing to add here."))
        if car.origin == mod_kinds.NOWHERE:
            return ([t("add_vehicles.addon_lost", default="Add-on for “{car}”, which isn’t in the game or your mods folder", car=car.name)], True,
                    t("add_vehicles.addon_lost_tip", default="This mod only works together with the mod that has the vehicle itself. Get that one, then add it here."))
        if addon.kind == mod_kinds.SKINS:
            return ([t("add_vehicles.skins_for", default="Skins for {cars}", cars=cars), count], False,
                    t("add_vehicles.skins_tip", default="Finished skins for vehicles that exist already. Nothing to add here."))
        if addon.kind == mod_kinds.CONFIGS:
            return ([t("add_vehicles.configs_for", default="Configurations for {cars}", cars=cars), count], False,
                    t("add_vehicles.config_pack_only", cars=cars,
                      default="This mod only adds configurations: {cars}. Nothing to import: the 3D preview "
                              "lists them by itself once the mod is in your mods folder."))
        line = [t("add_vehicles.addon_for", default="Add-on for {cars}", cars=cars), count]
        if addon.kind == mod_kinds.PARTS:
            return (line + [t("add_vehicles.no_bodywork", default="no bodywork for skins")], False,
                    t("add_vehicles.parts_tip", default="It brings no painted bodywork, so skins have nothing to cover. Nothing to add here."))
        if car.origin == mod_kinds.MOD and not _carid_exists(car.carid):
            return (line + [t("add_vehicles.car_first_from", default="add {car} first ({mod})", car=car.name, mod=os.path.basename(car.mod))], True,
                    t("add_vehicles.car_first_tip", default="This mod is not a vehicle of its own: the game needs {car} for it, and so does BeamSkin Studio.", car=car.name))
        return (line + [t("add_vehicles.skins_fit", default="skins for {car} fit it", car=car.name)] if addon.fits else line, False,
                t("add_vehicles.addon_tip", default="This mod is not a vehicle of its own: it changes {car}. Make your skins for {car}; "
                                                    "the 3D preview lists the configurations of this mod there too.", car=car.name))

    def dress(self) -> None:
        line, missing, meaning = self._texts()
        _dress(self, _frame_qss("avItem", "card_bg", 8))
        _text(self.name, "text", 14, True)
        _text(self._details, "warning" if missing else "text_secondary", 12).setText("  ·  ".join(p for p in line if p))
        self.setToolTip("\n".join(p for p in (self.addon.about, self._cars() if len(self.addon.cars) > 3 else "", meaning) if p))
        self._picture.dress()
        _text(self._label, "text_secondary", 12, True).setText({
            mod_kinds.BODY:    t("add_vehicles.kind_addon_mod", default="Add-on"),
            mod_kinds.SKINS:   t("add_vehicles.kind_skins", default="Skins"),
            mod_kinds.CONFIGS: t("add_vehicles.kind_configs", default="Configurations"),
        }.get(self.addon.kind) or t("add_vehicles.kind_parts", default="Parts"))


class _ModCard(QFrame):
    changed = Signal()
    removed = Signal(object)

    def __init__(self, path: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.path, self.state, self.part = path, "waiting", 0.0
        self.temp: Optional[str] = None
        self.rows: List[_ItemRow] = []
        self.addons: List[_AddonRow] = []
        self._note: Callable[[], str] = lambda: ""
        self.setObjectName("avMod")

        col = QVBoxLayout(self)
        col.setContentsMargins(10, 9, 10, 9)
        col.setSpacing(7)
        head = QHBoxLayout()
        head.setContentsMargins(2, 0, 0, 0)
        head.setSpacing(9)
        self._sign   = _Sign()
        self._name   = ElidedLabel(os.path.basename(path.rstrip("/\\")) or path)
        self._name.setTextFormat(Qt.PlainText)
        self._name.setToolTip(path)
        self._status = QLabel()
        self._close  = _button(lambda: self.removed.emit(self), 22)
        self._close.setFixedWidth(22)
        self._close.setText("×")
        head.addWidget(self._sign)
        head.addWidget(self._name, 1)
        head.addWidget(self._status)
        head.addWidget(self._close)
        col.addLayout(head)
        self._note_label = QLabel()
        self._note_label.setTextFormat(Qt.PlainText)
        self._note_label.setWordWrap(True)
        self._note_label.setContentsMargins(31, 0, 8, 2)
        col.addWidget(self._note_label)
        self._items = QVBoxLayout()
        self._items.setSpacing(6)
        col.addLayout(self._items)
        self.dress()

    def set_state(self, state_: str, note: Optional[Callable[[], str]] = None) -> None:
        self.state = state_
        if note is not None:
            self._note = note
        self.dress()

    def set_part(self, part: float) -> None:
        self.part = part
        self._status.setText(self._status_text())
        self.update()

    def add_items(self, items: list) -> None:
        for item in items:
            row = _ItemRow(item, self)
            row.changed.connect(self.changed.emit)
            self._items.addWidget(row)
            self.rows.append(row)

    def add_addons(self, addons: list) -> None:
        for addon in addons:
            row = _AddonRow(addon, self)
            self._items.addWidget(row)
            self.addons.append(row)

    def _status_text(self) -> str:
        return {
            "waiting":  lambda: t("add_vehicles.state_waiting", default="Waiting"),
            "busy":     lambda: t("add_vehicles.state_scanning", default="Scanning… {percent}%", percent=round(self.part * 100)),
            "found":    lambda: t("add_vehicles.state_found", default="{count} found", count=len(self.rows)),
            "nothing":  lambda: t("add_vehicles.state_nothing", default="Nothing to add"),
            "stopped":  lambda: t("add_vehicles.state_stopped", default="Stopped"),
        }.get(self.state, lambda: t("add_vehicles.state_failed", default="Couldn’t be read"))()

    def dress(self) -> None:
        _dress(self, _frame_qss("avMod", "frame_bg", 8))
        self._sign.set_kind({"busy": "busy", "found": "ok", "failed": "error", "waiting": "waiting"}.get(self.state, "nothing"))
        _text(self._name, "text" if self.state in ("busy", "found") else "text_secondary", 13, True)
        _text(self._status, {"busy": "accent", "failed": "error"}.get(self.state, "text_secondary"), 12).setText(self._status_text())
        _dress(self._close, _link_qss() + "QPushButton { font-size:16px; padding:0; }")
        self._close.setToolTip(t("add_vehicles.remove_result", default="Take this mod off the results"))
        self._close.setVisible(self.state != "busy")
        note = self._note()
        _text(self._note_label, "text_secondary", 12).setText(note)
        self._note_label.setVisible(bool(note))
        for row in (*self.rows, *self.addons):
            row.dress()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.state != "busy":
            return
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(COLORS["accent"]))
            p.drawRoundedRect(QRectF(8, self.height() - 3, max(4.0, (self.width() - 16) * self.part), 2), 1, 1)


class _DropZone(QFrame):

    def __init__(self, zips: Callable, folder: Callable, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._over = self._slim = False
        self.setObjectName("avZone")
        self.setStyleSheet("QFrame#avZone { background:transparent; border:none; }")
        self._box = QBoxLayout(QBoxLayout.TopToBottom, self)
        self._arrow = _holder()
        self._title, self._text = QLabel(), QLabel()
        self._text.setWordWrap(True)
        words = QVBoxLayout()
        words.setSpacing(3)
        words.addWidget(self._title)
        words.addWidget(self._text)
        self.zip_btn, self.folder_btn = _button(zips, 36), _button(folder, 36)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self._left, self._right = _holder(), _holder()
        for w in (self._left, self._right):
            w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            w.setFixedHeight(1)
        for w in (self._left, self.zip_btn, self.folder_btn, self._right):
            buttons.addWidget(w)
        self._box.addWidget(self._arrow, 0, Qt.AlignCenter)
        self._box.addLayout(words, 1)
        self._box.addLayout(buttons)
        self.set_slim(False)

    def set_slim(self, slim: bool) -> None:
        self._slim = slim
        self._box.setDirection(QBoxLayout.LeftToRight if slim else QBoxLayout.TopToBottom)
        self._box.setContentsMargins(16, 10, 12, 10) if slim else self._box.setContentsMargins(20, 22, 20, 22)
        self._box.setSpacing(14 if slim else 10)
        self._arrow.setFixedSize(*((26, 26) if slim else (44, 44)))
        for label in (self._title, self._text):
            label.setAlignment(Qt.AlignVCenter | (Qt.AlignLeft if slim else Qt.AlignHCenter))
        self._text.setVisible(not slim)
        for w in (self._left, self._right):
            w.setVisible(not slim)
        self.update()

    def set_over(self, over: bool) -> None:
        if over != self._over:
            self._over = over
            self.dress()

    def set_busy(self, busy: bool) -> None:
        for btn in (self.zip_btn, self.folder_btn):
            btn.setEnabled(not busy)

    def dress(self) -> None:
        _text(self._title, "accent" if self._over else "text", 14 if self._slim else 16, True).setText(
            t("add_vehicles.drop_now", default="Let go to scan") if self._over
            else t("add_vehicles.drop_title", default="Drop mods here"))
        _text(self._text, "text_secondary", 12).setText(t(
            "add_vehicles.drop_text",
            default="A .zip file or an unpacked mod folder, several at once if you like. BeamSkin Studio finds "
                    "new vehicles, body variants and add-on bodies by itself."))
        for btn, kind, text in (
                (self.zip_btn, "primary", t("add_vehicles.browse_zip_btn", default="Browse ZIP")),
                (self.folder_btn, "plain", t("add_vehicles.browse_folder_btn", default="Browse Folder"))):
            _dress(btn, _button_qss(kind))
            btn.setText(text)
        self.update()

    def paintEvent(self, _event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor(COLORS["accent" if self._over else "text_muted"]), 1.4, Qt.CustomDashLine)
            pen.setDashPattern([5, 4])
            p.setPen(pen)
            p.setBrush(QColor(COLORS["frame_bg"]))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 10, 10)
            a = QRectF(self._arrow.geometry())
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(COLORS["accent"]), a.width() / 18, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            def at(x, y): return QPointF(a.x() + a.width() * x, a.y() + a.height() * y)
            p.drawPolyline([at(.12, .58), at(.12, .88), at(.88, .88), at(.88, .58)])
            p.drawLine(at(.5, .1), at(.5, .64))
            p.drawPolyline([at(.3, .45), at(.5, .65), at(.7, .45)])


class _ImportPanel(_Panel):
    items_added = Signal()

    def __init__(self, notify_fn, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._notify = notify_fn
        self.cards: List[_ModCard] = []
        self._worker:  Optional[_ScanWorker] = None
        self._current: Optional[_ModCard] = None
        self._adder:   Optional[_ImportWorker] = None
        self._adding:  List[_ItemRow] = []

        self.zone = _DropZone(self._browse_zip, self._browse_folder)
        self.col.addWidget(self.zone)

        self._results = _holder()
        col = QVBoxLayout(self._results)
        col.setContentsMargins(0, 6, 0, 0)
        col.setSpacing(8)
        head = QHBoxLayout()
        head.setContentsMargins(4, 0, 0, 0)
        self._summary = QLabel()
        self._clear_btn = _button(self._stop_or_clear, 24)
        head.addWidget(self._summary, 1)
        head.addWidget(self._clear_btn)
        col.addLayout(head)
        self._list = QVBoxLayout()
        self._list.setSpacing(8)
        col.addLayout(self._list)
        self._bar = _holder()
        bar = QHBoxLayout(self._bar)
        bar.setContentsMargins(23, 2, 0, 0)
        bar.setSpacing(12)
        self._all = QCheckBox()
        self._all.clicked.connect(self._choose_all)
        self._add_btn = _button(self._add_chosen, 38)
        bar.addWidget(self._all)
        bar.addStretch(1)
        bar.addWidget(self._add_btn)
        col.addWidget(self._bar)
        self._results.hide()
        self.col.addWidget(self._results)

        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.leave)

    def _browse_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, t("add_vehicles.browse_folder_dialog", default="Select Mod Folder"), _mods_start_dir())
        if path:
            self.scan([path])

    def _browse_zip(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, t("add_vehicles.browse_zip_dialog", default="Select Mod ZIP"), _mods_start_dir(),
            "ZIP (*.zip);;* (*)")
        if paths:
            self.scan(paths)

    def takes(self, urls) -> List[str]:
        paths = [u.toLocalFile() for u in urls if u.isLocalFile()]
        return [p for p in paths if p.lower().endswith(".zip") or os.path.isdir(p)]

    def scan(self, paths: List[str]) -> None:
        if not _SCANNER_OK or not _BACKEND_OK:
            print("[ERROR] add_vehicles tab: scan asked for, but the scanner or the import is unavailable")
            self._notify(unexplained(t("add_vehicles.scanner_unavailable",
                           default="The mod scanner isn’t available.")), "error")
            return
        if self._adder is not None:
            return
        for path in (os.path.normpath(p) for chosen in paths for p in mods_in(chosen)):
            old = next((c for c in self.cards if os.path.normcase(c.path) == os.path.normcase(path)), None)
            if old is not None:
                if old.state in ("busy", "waiting"):
                    continue
                self._remove(old)
            card = _ModCard(path, self._results)
            card.changed.connect(self._sync)
            card.removed.connect(self._remove)
            self.cards.append(card)
            self._list.addWidget(card)
        self._sync()
        self._next()

    def _next(self) -> None:
        if self._worker is not None:
            return
        card = next((c for c in self.cards if c.state == "waiting"), None)
        if card is None:
            self._sync()
            return
        known = _known_cars()
        self._current = card
        card.set_state("busy")
        worker = self._worker = _ScanWorker(card.path, known, [c.path for c in self.cards if c is not card], self)
        worker.progress.connect(card.set_part)
        worker.scanned.connect(self._scanned)
        worker.failed.connect(self._failed)
        worker.finished.connect(self._finished)
        worker.start()
        self._sync()

    def _finished(self) -> None:
        worker, card = self._worker, self._current
        self._worker = self._current = None
        if worker is not None:
            worker.deleteLater()
        if card is not None and card.state == "busy":
            card.set_state("stopped")
        self._next()

    def _failed(self, error: str) -> None:
        self._current.set_state("failed", lambda: describe_error_text(error))

    def _scanned(self, result) -> None:
        card = self._current
        card.temp = result.temp_dir
        items = [*result.vehicles, *result.variants]
        names = {item.carid: item.display_name for item in result.vehicles}
        for item in items:
            item.source_path = card.path
        for item in result.variants:
            item.car_name = item.car_name or names.get(item.carid, "")
        items = [SimpleNamespace(carid=c, display_name=_car_name(c), image_path=_get_default_image(c), json_path="",
                                 jbeam_path="", ready=True, added_before=True) for c in result.known] + items
        small = [a for a in result.addons if items and a.kind != mod_kinds.BODY]
        card.add_items(items)
        card.add_addons([a for a in result.addons if a not in small])

        def also() -> str:
            cars = ", ".join(car.name for addon in small for car in addon.cars)
            return t("add_vehicles.also_for", default="It also has something for: {cars}. Nothing to add for these.", cars=cars) if cars else ""
        if items:
            card.set_state("found", also)
            return
        reason = result.reason or ("" if result.addons else t("add_vehicles.nothing_here", default="This mod brings no new vehicle or body."))
        card.set_state("failed" if result.reason and not result.temp_dir and os.path.isfile(card.path) else "nothing", lambda: reason)

    def _rows(self) -> List[_ItemRow]:
        return [row for card in self.cards for row in card.rows]

    def _choose_all(self) -> None:
        ready = [r for r in self._rows() if r.can_be_added()]
        on = not all(r.check.isChecked() for r in ready)
        for row in ready:
            row.check.setChecked(on)
        self._sync()

    def _sync(self) -> None:
        busy, adding = self._worker is not None, self._adder is not None
        self._results.setVisible(bool(self.cards))
        if self.zone._slim != bool(self.cards):
            self.zone.set_slim(bool(self.cards))
            self.zone.dress()
        self.zone.set_busy(adding)
        open_rows = [r for r in self._rows() if r.state == "ready"]
        if not adding:
            cars = {c.lower() for c in _known_cars()} | {
                r.item.carid.lower() for r in open_rows if not _is_variant(r.item) and r.check.isChecked()}
            for row in open_rows:
                row.set_waits(_is_variant(row.item) and row.item.carid.lower() not in cars)
        ready  = [r for r in open_rows if r.can_be_added()]
        chosen = [r for r in ready if r.is_chosen()]
        done   = sum(c.state not in ("waiting", "busy") for c in self.cards)
        _text(self._summary, "text_secondary", 12).setText(
            t("add_vehicles.summary_busy", default="Mod {number} of {total}", number=min(done + 1, len(self.cards)), total=len(self.cards))
            if busy else t("add_vehicles.summary", default="Mods scanned: {mods}  ·  Ready to add: {ready}", mods=done, ready=len(ready)))
        _dress(self._clear_btn, _link_qss())
        self._clear_btn.setText(t("add_vehicles.stop", default="Stop") if busy else t("add_vehicles.clear_results", default="Clear results"))
        self._clear_btn.setVisible(not adding)
        self._bar.setVisible(bool(ready) or adding)
        _dress(self._all, checkbox_qss() + f"QCheckBox {{ color:{COLORS['text_secondary']}; background:transparent; font-size:12px; spacing:10px; }}")
        self._all.setText(t("add_vehicles.chosen", default="{count} of {total} selected", count=len(chosen), total=len(ready)))
        self._all.setChecked(bool(ready) and len(chosen) == len(ready))
        self._all.setVisible(not adding)
        _dress(self._add_btn, _button_qss("primary"))
        if adding:
            total = len(self._adding)
            self._add_btn.setText(t("add_vehicles.adding", default="Adding {number} of {total}…",
                                    number=min(total, 1 + sum(r.state != "ready" for r in self._adding)), total=total))
        else:
            self._add_btn.setText(t("add_vehicles.add_chosen", default="Add selected ({count})", count=len(chosen)))
        self._add_btn.setEnabled(bool(chosen) and not adding)
        for row in self._rows():
            if row.state == "ready":
                row.setEnabled(not adding)

    def _remove(self, card: _ModCard) -> None:
        if card is self._current or self._adder is not None:
            return
        self.cards.remove(card)
        _discard_widget(card)
        self._forget(card)
        self._sync()

    def _stop_or_clear(self) -> None:
        if self._worker is not None:
            for card in [c for c in self.cards if c.state == "waiting"]:
                self._remove(card)
            self._worker.stop()
            return
        for card in list(self.cards):
            self._remove(card)

    @staticmethod
    def _forget(card: _ModCard) -> None:
        if card.temp:
            shutil.rmtree(card.temp, ignore_errors=True)
            card.temp = None

    def _add_chosen(self) -> None:
        self._adding = sorted((r for r in self._rows() if r.is_chosen()), key=lambda r: _is_variant(r.item))
        if not self._adding or self._adder is not None:
            return
        self._adder = _ImportWorker([(r.item, r.display_name()) for r in self._adding], self)
        self._adder.item_done.connect(self._one_added)
        self._adder.finished.connect(self._all_added)
        self._adder.start()
        self._sync()

    def _one_added(self, number: int, ok: bool) -> None:
        self._adding[number].set_state("added" if ok else "failed")
        self._sync()

    def _all_added(self) -> None:
        self._adder.deleteLater()
        self._adder = None
        good = [r for r in self._adding if r.state == "added"]
        bad  = len(self._adding) - len(good)
        self._adding = []
        self._sync()
        self._dress_addons()
        self._next()
        if good:
            self._notify(
                t("add_vehicles.added_one", default="Added “{name}”. It’s in the Car List and in the Project tab.", name=good[0].display_name())
                if len(good) == 1 else
                t("add_vehicles.added_many", default="Added: {count}. They’re in the Car List and in the Project tab.", count=len(good)), "success")
            self.items_added.emit()
        if bad:
            self._notify(unexplained(t("add_vehicles.not_added", count=bad,
                           default="Couldn’t be added: {count}.")), "error")

    def after_delete(self) -> None:
        again = []
        for card in self.cards:
            for row in card.rows:
                if row.state in ("added", "added_before") and not _is_added(row.item):
                    if getattr(row.item, "plan", None) is not None:
                        row.set_state("ready" if row.item.ready else "missing")
                    elif card.path not in again:
                        again.append(card.path)
        self._sync()
        self._dress_addons()
        if again:
            self.scan(again)

    def _dress_addons(self) -> None:
        for card in self.cards:
            for row in card.addons:
                row.dress()

    def leave(self) -> None:
        for worker in (self._worker, self._adder):
            if worker is not None:
                if worker is self._worker:
                    worker.stop()
                worker.wait(5000)
        for card in self.cards:
            self._forget(card)

    def dress(self) -> None:
        self.dress_panel(t("add_vehicles.smart_import_title", default="Import from Mod"))
        self.zone.dress()
        for card in self.cards:
            card.dress()
        self._sync()


class _AddedRow(QFrame):
    def __init__(self, carid: str, name: str, info: Optional[dict], delete: Callable, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("avAdded")
        self.setFixedHeight(THUMB_H + 16)
        self.setStyleSheet(_frame_qss("avAdded", "frame_bg", 8))
        suffix = (info or {}).get("suffix", "")
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 8, 12, 8)
        row.setSpacing(12)
        own = _get_rebadge_images(carid, suffix) if suffix else []
        row.addWidget(_Picture((own[0][1] if own else _get_default_image(carid)) or ""))
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addStretch(1)
        self.name = ElidedLabel(name)
        self.name.setTextFormat(Qt.PlainText)
        details = ElidedLabel(carid if info is None else "  ·  ".join((
            f"{carid} ({suffix})", _kind_text(info.get("kind", "")), _textures_text(bool(info.get("single_layer"))))))
        details.setTextFormat(Qt.PlainText)
        col.addWidget(_text(self.name, "text", 14, True))
        col.addWidget(_text(details, "text_secondary", 12))
        col.addStretch(1)
        row.addLayout(col, 1)
        if info and info.get("mod"):
            self.setToolTip(str(info["mod"]))
        self.delete_btn = _button(delete, 32)
        self.delete_btn.setStyleSheet(_button_qss("delete"))
        self.delete_btn.setText(t("add_vehicles.delete_btn", default="Delete"))
        row.addWidget(self.delete_btn)


class _AddedPanel(_Panel):
    deleted = Signal()

    def __init__(self, notify_fn, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._notify = notify_fn
        self.rows: List[_AddedRow] = []
        self._count = QLabel()
        self.head.addWidget(self._count)
        self._empty = QLabel()
        self._empty.setAlignment(Qt.AlignCenter)
        self._empty.setWordWrap(True)
        self._empty.setMinimumHeight(64)
        self.col.addWidget(self._empty)
        self._list = QVBoxLayout()
        self._list.setSpacing(6)
        self.col.addLayout(self._list)

    def reload(self) -> None:
        for row in self.rows:
            _discard_widget(row)
        vehicles, variants = _added_vehicles(), _added_variants()
        entries = [(str(name), carid, None) for carid, name in vehicles.items()]
        for key, info in variants.items():
            carid, suffix = info.get("carid", key), info.get("suffix", "")
            label = info.get("label") or suffix.replace("_", " ").title()
            entries.append((f"{_car_name(carid)}  ·  {label}", carid, {**info, "suffix": suffix}))
        entries.sort(key=lambda e: e[0].casefold())
        self.rows = []
        for name, carid, info in entries:
            row = _AddedRow(carid, name, info, lambda c=carid, n=name, i=info: self._delete(c, n, i), self)
            self._list.addWidget(row)
            self.rows.append(row)
        self._empty.setVisible(not entries)
        self._count.setVisible(bool(entries))
        self._count.setText(str(len(entries)))

    def _delete(self, carid: str, name: str, info: Optional[dict]) -> None:
        from gui.confirmation_dialog import askyesno
        if not askyesno(self.window(), t("add_vehicles.confirm_delete_title", default="Delete vehicle?"),
                        t("add_vehicles.confirm_delete_message", carname=name,
                          default="“{carname}” is taken off BeamSkin Studio’s lists. The mod it came from stays, and you can add it again."),
                        COLORS, danger=True):
            return
        if info is None:
            ok = delete_custom_vehicle(carid) if _BACKEND_OK else False
            if ok and _mod_locations is not None:
                _mod_locations.forget(carid)
        else:
            ok = delete_custom_variant(carid, info["suffix"]) if _BACKEND_OK else False
        if ok:
            self._notify(t("add_vehicles.deleted", default="Deleted “{name}”.", name=name), "info")
            self.reload()
            self.deleted.emit()
        else:
            self._notify(t("add_vehicles.delete_failed", default="“{name}” couldn’t be deleted.", name=name), "error")

    def dress(self) -> None:
        self.dress_panel(t("add_vehicles.added_header", default="Added by you"))
        _text(self._count, "text_secondary", 12)
        _text(self._empty, "text_secondary", 13).setText(
            t("add_vehicles.no_vehicles", default="Nothing added yet. Vehicles you add show up here, in the Car List and in the Project tab."))
        self.reload()


class _Field(QWidget):

    def __init__(self, filters: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        self._label = QLabel()
        self.entry  = QLineEdit()
        self.entry.setFixedHeight(34)
        col.addWidget(self._label)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(self.entry, 1)
        self._btn = None
        if filters:
            self.entry.setReadOnly(True)
            self._btn = _button(lambda: self._browse(filters))
            row.addWidget(self._btn)
        col.addLayout(row)

    def _browse(self, filters: str) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, t("add_vehicles.dialog_select_file", default="Select File"), _mods_start_dir(), filters)
        if path:
            self.entry.setText(path)

    def text(self) -> str:
        return self.entry.text().strip()

    def dress(self, label: str, hint: str = "") -> None:
        _text(self._label, "text_secondary", 12, True).setText(label)
        self.entry.setPlaceholderText(hint or t("common.nofile_selected", default="No file selected"))
        _dress(self.entry, _entry_qss())
        if self._btn is not None:
            _dress(self._btn, _button_qss("plain"))
            self._btn.setText(t("add_vehicles.browse_btn", default="Browse"))


class _ManualPanel(_Panel):
    added = Signal()

    def __init__(self, notify_fn, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._notify = notify_fn
        self._open_btn = _button(self._toggle, 28)
        self.head.addWidget(self._open_btn)
        self._hint = QLabel()
        self._hint.setWordWrap(True)
        self._hint.setContentsMargins(4, 0, 4, 0)
        self.col.addWidget(self._hint)

        self.body = _holder()
        col = QVBoxLayout(self.body)
        col.setContentsMargins(4, 4, 4, 0)
        col.setSpacing(12)
        kinds = QHBoxLayout()
        kinds.setSpacing(6)
        self._kinds = QButtonGroup(self)
        self.vehicle_btn, self.variant_btn = _button(self.dress, 32), _button(self.dress, 32)
        for btn in (self.vehicle_btn, self.variant_btn):
            btn.setCheckable(True)
            self._kinds.addButton(btn)
            kinds.addWidget(btn)
        self.vehicle_btn.setChecked(True)
        kinds.addStretch(1)
        col.addLayout(kinds)
        self._about = QLabel()
        self._about.setWordWrap(True)
        col.addWidget(self._about)

        self.carid, self.carname, self.suffix = _Field(), _Field(), _Field()
        self.json  = _Field("JSON (*.json);;* (*)")
        self.jbeam = _Field("JBEAM (*.jbeam);;* (*)")
        self.image = _Field("JPG (*.jpg *.jpeg);;* (*)")
        self.uv    = _Field("PNG, DDS, JPG (*.png *.dds *.jpg *.jpeg);;* (*)")
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        for i, pair in enumerate(((self.carid, self.carname), (self.json, self.jbeam), (self.image, self.uv))):
            for j, field in enumerate(pair):
                grid.addWidget(field, i, j)
        grid.addWidget(self.suffix, 0, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        col.addLayout(grid)
        foot = QHBoxLayout()
        foot.addStretch(1)
        self.add_btn = _button(self._submit, 38)
        foot.addWidget(self.add_btn)
        col.addLayout(foot)
        self.body.hide()
        self.col.addWidget(self.body)

    def _is_variant(self) -> bool:
        return self.variant_btn.isChecked()

    def _toggle(self) -> None:
        self.body.setVisible(self.body.isHidden())
        self.dress()

    def _submit(self) -> None:
        carid, variant = self.carid.text(), self._is_variant()
        name = self.suffix.text().lower() if variant else self.carname.text()
        for missing, key, default in (
                (not carid, "enter_vehicle_id", "Enter a vehicle ID."),
                (not name, "enter_suffix" if variant else "enter_display_name",
                 "Enter a variant suffix." if variant else "Enter a display name."),
                (not self.json.text(), "select_json", "Choose the vehicle’s materials.json file."),
                (not self.jbeam.text(), "select_jbeam", "Choose the vehicle’s .jbeam file.")):
            if missing:
                self._notify(t(f"add_vehicles.notification.{key}", default=default), "warning")
                return
        for text in (carid, name) if variant else (carid,):
            why = names.id_problem(text)
            if why:
                self._notify(f"\u201c{text}\u201d: {why}", "warning")
                return
        if _is_added(SimpleNamespace(carid=carid, suffix=name) if variant else SimpleNamespace(carid=carid)):
            self._notify(t("add_vehicles.notification.variant_already_exists", carid=carid, suffix=name,
                           default="The variant “{carid}/{suffix}” already exists.") if variant else
                         t("add_vehicles.notification.vehicle_already_exists", carid=carid,
                           default="A vehicle with the ID “{carid}” already exists."), "warning")
            return
        files = dict(json_path=self.json.text(), jbeam_path=self.jbeam.text(), image_path=self.image.text() or None)
        ok = False
        if _BACKEND_OK:
            from core.skin_finder import find_in_files
            plan = files["plan"] = find_in_files(carid, files["json_path"], files["jbeam_path"])
            if plan.problem:
                self._notify(_problem_text(plan.problem), "error")
                return
            self.add_btn.setEnabled(False)
            uv = [self.uv.text()] if self.uv.text() else []
            if variant:
                ok = process_custom_variant(carid=carid, variant_suffix=name, uv_map_paths=uv, **files)
            else:
                ok = process_custom_vehicle(carid=carid, carname=name, **files)
                if ok:
                    _copy_uv_maps_to_images(carid, uv)
            self.add_btn.setEnabled(True)
        if not ok:
            self._notify(unexplained(t("add_vehicles.not_added", count=1,
                           default="Couldn’t be added: {count}.")), "error")
            return
        self._notify(t("add_vehicles.added_one", default="Added “{name}”. It’s in the Car List and in the Project tab.",
                       name=f"{_car_name(carid)} · {name}" if variant else name), "success")
        for field in (self.carid, self.carname, self.suffix, self.json, self.jbeam, self.image, self.uv):
            field.entry.clear()
        self.added.emit()

    def dress(self) -> None:
        self.dress_panel(t("add_vehicles.manual_title", default="Add by hand"))
        is_open, variant = not self.body.isHidden(), self._is_variant()
        _dress(self._open_btn, _button_qss("plain"))
        self._open_btn.setText(t("add_vehicles.collapse", default="Collapse") if is_open else t("add_vehicles.expand", default="Expand"))
        _text(self._hint, "text_secondary", 12).setText(
            t("add_vehicles.manual_text", default="Only needed when the import finds nothing in a mod: you choose the files yourself."))
        self._hint.setVisible(not is_open)
        for btn, kind in ((self.vehicle_btn, "vehicle"), (self.variant_btn, "variant")):
            _dress(btn, _button_qss("plain"))
            btn.setText(_kind_text(kind))
        _text(self._about, "text_secondary", 12).setText(
            t("add_vehicles.about_variant", default="A body with its own skin materials for a vehicle that is in the list already, for example the box body of the Pickup. Skins for it need a second texture.")
            if variant else
            t("add_vehicles.about_vehicle", default="A vehicle from a mod. The vehicle ID is the name of its folder inside the mod’s vehicles folder."))
        self.carid.dress(t("add_vehicles.vehicle_id_label", default="Vehicle ID"), t("add_vehicles.vehicle_id_placeholder", default="e.g. pickup"))
        self.carname.dress(t("add_vehicles.display_name_label", default="Display Name"), t("add_vehicles.display_name_placeholder", default="e.g. Gavril Pickup"))
        self.suffix.dress(t("add_vehicles.variants_suffix_label", default="Variant suffix"), t("add_vehicles.variants_suffix_placeholder", default="e.g. box"))
        self.carname.setVisible(not variant)
        self.suffix.setVisible(variant)
        self.json.dress(t("add_vehicles.vehicles_json_label", default="materials.json"))
        self.jbeam.dress(t("add_vehicles.vehicles_jbeam_label", default=".jbeam file"))
        self.image.dress(t("add_vehicles.image_label", default="Preview image (.jpg), optional"))
        self.uv.dress(t("add_vehicles.uv_map_label", default="UV map (optional)"))
        _dress(self.add_btn, _button_qss("primary"))
        self.add_btn.setText(t("add_vehicles.variants_add_btn", default="Add Variant") if variant else t("add_vehicles.vehicles_add_btn", default="Add Vehicle"))


class AddVehiclesTab(QWidget):
    _PAGE_WIDTH = 940

    def __init__(self, parent: Optional[QWidget] = None, notification_callback=None,
                 refresh_vehicle_list_callback=None, **_kwargs):
        super().__init__(parent)
        self._notify     = notification_callback or self._fallback_notify
        self._refresh_cb = refresh_vehicle_list_callback
        self.setAcceptDrops(True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self._topbar = QFrame()
        self._topbar.setObjectName("avTopbar")
        self._topbar.setFixedHeight(60)
        top = QHBoxLayout(self._topbar)
        top.setContentsMargins(20, 0, 20, 0)
        self._title = QLabel()
        top.addWidget(self._title)
        outer.addWidget(self._topbar)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._page = QWidget()
        across = QHBoxLayout(self._page)
        across.setContentsMargins(0, 0, 0, 0)
        column = _holder()
        column.setMaximumWidth(self._PAGE_WIDTH)
        across.addStretch(1)
        across.addWidget(column, 100)
        across.addStretch(1)
        col = QVBoxLayout(column)
        col.setContentsMargins(20, 20, 20, 20)
        col.setSpacing(12)
        self.importer = _ImportPanel(self._say)
        self.added    = _AddedPanel(self._say)
        self.manual   = _ManualPanel(self._say)
        for panel in (self.importer, self.added, self.manual):
            col.addWidget(panel)
        col.addStretch(1)
        self._scroll.setWidget(self._page)
        outer.addWidget(self._scroll, 1)

        self.importer.items_added.connect(self._on_list_changed)
        self.manual.added.connect(self._on_list_changed)
        self.added.deleted.connect(self._on_deleted)
        self.refresh_ui()

    def _say(self, text: str, kind: str = "info") -> None:
        self._notify(text, kind)

    def _fallback_notify(self, msg: str, kind: str = "info", duration: int = 3000):
        print(f"[{kind.upper()}] {msg}")

    def _on_deleted(self) -> None:
        self.importer.after_delete()
        self._on_list_changed()

    def _on_list_changed(self) -> None:
        self.added.reload()
        if self._refresh_cb:
            try:
                self._refresh_cb()
            except Exception as e:
                print(f"[WARNING] refresh_vehicle_list_callback failed: {e}")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.importer.zone.set_over(bool(self.importer.takes(event.mimeData().urls())))

    def dragLeaveEvent(self, _event):
        self.importer.zone.set_over(False)

    def dropEvent(self, event):
        self.importer.zone.set_over(False)
        event.acceptProposedAction()
        mods = self.importer.takes(event.mimeData().urls())
        if not mods:
            self._say(t("add_vehicles.wrong_drop", default="Only .zip files and mod folders can be scanned. Unpack other archives first."), "warning")
            return
        QTimer.singleShot(0, lambda: (self._scroll.verticalScrollBar().setValue(0), self.importer.scan(mods)))

    def refresh_ui(self) -> None:
        _dress(self._topbar, f"QFrame#avTopbar {{ background-color:{COLORS['topbar_bg']}; border:none; border-bottom:1px solid {COLORS['border']}; }}")
        _text(self._title, "text", 18, True).setText(t("add_vehicles.page_title", default="Add Vehicles"))
        self._page.setObjectName("avPage")
        _dress(self._page, f"QWidget#avPage {{ background:{COLORS['app_bg']}; }}")
        _dress(self._scroll, f"QScrollArea {{ background:{COLORS['app_bg']}; border:none; }}")
        for panel in (self.importer, self.added, self.manual):
            panel.dress()
