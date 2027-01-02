from __future__ import annotations

import copy
import dataclasses
import functools
import inspect
import json
import numpy as np
import os
import time
from typing import Callable

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtCore import QEvent
from PySide6.QtGui import (QColor, QFontMetrics, QImage, QKeySequence, QPainter, QPainterPath,
                           QPixmap, QShortcut)
from PySide6.QtWidgets import QColorDialog
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSplitter,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from core.model_preview import store
from core.model_preview.dae_geometry import DaeParseError, PreviewModel
from core.model_preview.group_visibility import auto_visible_group_names
from core.model_preview.mesh_matching import match_mesh_names
from core.model_preview.sources import PreviewSource, load_source, prefetch as prefetch_source
from core.model_preview.preview_jobs import (PreviewJobs, UserPictures, drawn_image, forget_textures, rest_job,
                                             sources_job, start_textures, surface_job, template_vpaths,
                                             texture_job, texture_vpaths)
from core.model_preview import renderers
from core.model_preview import gc_pause
from core.model_preview import environment as env_mod
from core.model_preview import exporter_mod
from core.model_preview import material as material_mod
from core.model_preview import mip_cache
from gui.theme import COLORS, font
from gui.components.exporter_mod_dialog import exporter_gate, run_exporter_dialog
from gui.components.dialog_kit import DialogShell, kind_badge
from gui.components import showcase as showcase_mod
from gui.widgets import ElidedLabel, notify
from gui.confirmation_dialog import askyesno, showinfo, showwarning
from gui.components.panel_kit import (
    CardFrame as _CardFrame,
    ConfigRow as _ConfigRow,
    StatusLabel as _StatusLabel,
    ViewNote as _ViewNote,
    WrapLabel as _WrapLabel,
    car_display_name as _car_display_name,
    card as _card,
    panel_stylesheet,
    rounded as _rounded,
    segmented as _segmented,
)

try:
    from core.localization import t
except ImportError:
    def t(key, default=None, **kw):
        text = default if default is not None else key
        try:
            return text.format(**kw)
        except Exception:
            return text


def _t(key: str, default: str, **kw) -> str:
    return t(key, default=default, **kw)

_AUTO_RULES = 9

_DEFAULT_UV_SET = 1

_HAYSTACK_ROLE = Qt.UserRole + 1

_GLASS_TOKENS = ("glass", "window", "windshield", "windscreen", "backlight")


@functools.lru_cache(maxsize=16384)
def _is_glass(name: str) -> bool:
    low = name.lower()
    return any(tok in low for tok in _GLASS_TOKENS)


_PLAIN_TOKENS = ("interior",)


def _is_interior(name: str) -> bool:
    low = name.lower()
    return any(tok in low for tok in _PLAIN_TOKENS)


@functools.lru_cache(maxsize=16384)
def _is_plain(name: str) -> bool:
    return _is_interior(name) and not _is_glass(name)


def _skin_paint(image):
    if image is None or image.isNull():
        return None
    small = image.scaled(64, 64, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(
        QImage.Format_RGBA8888)
    ptr = small.constBits()
    arr = np.frombuffer(ptr, dtype=np.uint8, count=small.sizeInBytes()).reshape(
        small.height(), small.bytesPerLine() // 4, 4)[:, :small.width(), :3].reshape(-1, 3)
    luma = arr.astype(np.float32) @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    arr = arr[luma > 28]
    if arr.shape[0] == 0:
        return None
    q = (arr >> 4).astype(np.int32)
    keys = q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2]
    top = np.bincount(keys).argmax()
    mean = arr[keys == top].mean(axis=0) / 255.0
    return tuple(round(float(v), 3) for v in mean)


def _lacks_skin_uv(group) -> bool:
    return (not group.has_uv) or bool(group.uv_fallback)


_FAMILY_SKIP = ("transparent", "black_hole", "glass", "screen", "light")


_OVERRIDE_FIELDS = {
    "metallicFactor": "metallic",
    "roughnessFactor": "roughness",
    "clearCoatFactor": "clear_coat",
    "clearCoatRoughnessFactor": "clear_coat_roughness",
}


def _describe_error(exc) -> str:
    from core.user_errors import describe
    return describe(exc)


def _describe_error_text(text) -> str:
    from core.user_errors import describe_text
    return describe_text(text)


def _model_error(exc) -> str:
    from core.user_errors import describe
    if type(exc).__name__ == "DaeParseError":
        return describe(exc)
    if isinstance(exc, ValueError) and str(exc).strip():
        return str(exc).strip().rstrip(".") + "."
    return _t("model_preview.load_failed", "The model couldn\u2019t be loaded. ") + describe(exc)


def _stack_files(layers, skin) -> list:
    from core.model_preview.layer_stack import stack_files
    try:
        return stack_files(layers, skin)
    except Exception:
        return []


def _templates_with_overrides(templates: dict, props: dict) -> dict:
    if not templates or not props:
        return templates
    from dataclasses import fields, replace as dc_replace
    from core.model_preview import bng_material as bm
    defaults = {f.name: f.default for f in fields(bm.Layer)}
    by_key: dict = {}
    for name, stages in props.items():
        if not isinstance(stages, dict):
            continue
        parts = str(name).split(".")
        key = (".".join(parts[:-2]) if len(parts) >= 3 else str(name)).casefold()
        by_key[key] = stages
    out = dict(templates)
    for key, loaded in templates.items():
        stages = by_key.get(key)
        material = getattr(loaded, "material", None)
        if not stages or material is None:
            continue
        layers = list(material.layers)
        changed = False
        for stage, values in stages.items():
            try:
                index = int(str(stage).rsplit("_", 1)[-1])
            except ValueError:
                continue
            if not (0 <= index < len(layers)) or not isinstance(values, dict):
                continue
            updates = {}
            for prop, value in values.items():
                attr = _OVERRIDE_FIELDS.get(prop)
                if attr is None:
                    continue
                updates[attr] = defaults[attr] if value is None else float(value)
            if updates:
                layers[index] = dc_replace(layers[index], **updates)
                changed = True
        if changed:
            out[key] = dc_replace(loaded, material=dc_replace(material, layers=layers))
    return out


def _takes_skin(model, group) -> bool:
    if model is None or model.skin_materials is None or _lacks_skin_uv(group):
        return False
    key = group.material.casefold()
    template = getattr(model, "template_skin_bases", None)
    if template:
        return key in template
    if key in model.skin_materials:
        return True
    if _is_glass(group.name) or _is_plain(group.name) or any(t in key for t in _FAMILY_SKIP):
        return False
    return any(key.startswith(t + "_") for t in model.skin_materials)


def _auto_names(model) -> set[str]:
    return auto_visible_group_names(model.groups)


class _NullViewport:

    def __getattr__(self, name):
        return lambda *a, **k: None


class _LoadingOverlay(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("mpv_loading")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        lay.setSpacing(12)
        self.title = QLabel(_t("model_preview.loading_preview", "Loading 3D preview…"))
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setFont(font(14, "bold"))
        self.detail = QLabel("")
        self.detail.setAlignment(Qt.AlignCenter)
        self.detail.setProperty("muted", True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        self.bar.setFixedSize(260, 8)
        lay.addWidget(self.title)
        lay.addWidget(self.bar, 0, Qt.AlignCenter)
        lay.addWidget(self.detail)
        self.restyle()

    def restyle(self):
        c = COLORS
        self.setStyleSheet(f"""
            QWidget#mpv_loading {{ background:{c.get('app_bg', '#18181c')}; }}
            QLabel {{ color:{c.get('text', '#ffffff')}; background:transparent; }}
            QLabel[muted="true"] {{ color:{c.get('text_secondary', '#a0a0a8')}; font-size:11px; }}
            QProgressBar {{
                background:{c.get('card_bg', '#26262c')}; border:none; border-radius:4px;
            }}
            QProgressBar::chunk {{ background:{c.get('accent', '#4a9eff')}; border-radius:4px; }}
        """)

    def set_detail(self, text: str):
        self.detail.setText(text)


def _parts_summary(model: PreviewModel) -> str:
    active = sum(1 for g in model.groups if g.active)
    parts = len({g.part for g in model.groups if g.active and g.part})
    return (f"{parts} parts, {active} meshes"
            + (f"  ·  {len(model.warnings)} note(s)" if model.warnings else ""))


def _structure(model: PreviewModel) -> tuple:
    return (model.uv_set_count, model.skin_materials, model.variant_skin_materials,
            [(g.name, g.node, g.material, g.has_uv, g.uv_sets, g.uv_fallback, g.source, g.part, g.active)
             for g in model.groups])


def _settle_uv_sets(model: PreviewModel) -> None:
    if model.uv_set_count < 2:
        for group in model.groups:
            group.uv_fallback = False


class _LoadWorker(QThread):
    done = Signal(int, object, str)

    def __init__(self, token: int, source: PreviewSource, uv_set: int = 0,
                 chosen_parts: dict | None = None, mesh_names=None, variant: str = "",
                 parent=None, game_placements=None, config_entry=None, on_materials=None):
        super().__init__(parent)
        self._on_materials = on_materials
        self._config_entry = config_entry
        self._token = token
        self._source = source
        self._uv_set = uv_set
        self._chosen_parts = dict(chosen_parts or {})
        self._mesh_names = None if mesh_names is None else frozenset(mesh_names)
        self._variant = variant
        self._game_placements = game_placements

    def run(self):
        try:
            source = self._source
            if self._config_entry is not None:
                from core.model_preview import configs as configs_mod
                chosen = configs_mod.read_config(self._config_entry)
                if chosen is None:
                    raise ValueError(f"Could not read {self._config_entry.stem}.pc")
                self._chosen_parts = chosen
                self._mesh_names = None
                self._game_placements = None
                roots = tuple(dict.fromkeys(
                    tuple(source.extra_roots) + configs_mod.roots_for(self._config_entry)))
                source = dataclasses.replace(source, extra_roots=roots)
            with gc_pause.gc_paused(linger=True):
                model = load_source(
                    source,
                    self._uv_set,
                    self._chosen_parts,
                    self._mesh_names,
                    self._variant,
                    game_placements=self._game_placements,
                    on_materials=self._on_materials,
                    used_first=self._config_entry is not None,
                )
            _settle_uv_sets(model)
            self.done.emit(self._token, model, "")
        except (DaeParseError, ValueError, OSError) as e:
            print(f"[WARNING] model preview: model load failed: {type(e).__name__}: {e}")
            self.done.emit(self._token, None, _model_error(e))
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.done.emit(self._token, None, _model_error(e))


class _ThemedDialog(DialogShell):

    def __init__(self, parent, title: str, heading: str, accept_text: str, danger: bool = False):
        super().__init__(parent, title, 420, header=False, body_margins=(24, 22, 24, 20),
                         accent=COLORS.get("error") if danger else None)
        self.setObjectName("mpv_dialog")
        self.setWindowTitle(title)
        if parent is not None:
            self.setWindowIcon(parent.windowIcon())

        shell = self.body
        top = QHBoxLayout()
        top.setSpacing(16)
        top.addWidget(kind_badge("danger" if danger else "question"), 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(8)
        self.heading = QLabel(heading)
        self.heading.setObjectName("mpv_dlg_heading")
        self.heading.setWordWrap(True)
        col.addWidget(self.heading)

        self.body = QVBoxLayout()
        self.body.setSpacing(8)
        col.addLayout(self.body)

        self.hint = QLabel("")
        self.hint.setObjectName("mpv_dlg_hint")
        self.hint.setWordWrap(True)
        self.hint.hide()
        col.addWidget(self.hint)
        top.addLayout(col, 1)
        shell.addLayout(top)

        self.cancel_btn = QPushButton(_t("model_preview.cancel", "Cancel"))
        self.cancel_btn.setObjectName("mpv_dlg_cancel")
        self.cancel_btn.setCursor(Qt.PointingHandCursor)
        self.cancel_btn.setAutoDefault(False)
        self.cancel_btn.clicked.connect(self.reject)
        self.ok_btn = QPushButton(accept_text)
        self.ok_btn.setObjectName("mpv_dlg_danger" if danger else "mpv_dlg_ok")
        self.ok_btn.setCursor(Qt.PointingHandCursor)
        self.ok_btn.setDefault(True)
        self.ok_btn.clicked.connect(self.accept)
        self.footer.addStretch(1)
        for b in (self.cancel_btn, self.ok_btn):
            b.setMinimumSize(110, 38)
            self.footer.addWidget(b)
        shell.addSpacing(6)
        shell.addLayout(self.footer)
        self._restyle()
        if danger:
            self.cancel_btn.setFocus()

    def set_hint(self, text: str, warn: bool = False):
        self.hint.setProperty("warn", "true" if warn else "false")
        self.hint.style().unpolish(self.hint)
        self.hint.style().polish(self.hint)
        self.hint.setText(text)
        self.hint.setVisible(bool(text))

    def _restyle(self):
        c = COLORS
        accent = c.get("accent", "#ff6a00")
        border = c.get("border", "#3a3a42")
        self._footer_host.setStyleSheet(f"""
            QWidget {{ background:transparent; }}
            QLabel {{ color:{c.get('text', '#ffffff')}; background:transparent; }}
            QLabel#mpv_dlg_heading {{ font-size:15px; font-weight:bold; }}
            QLabel#mpv_dlg_hint {{ color:{c.get('text_secondary', '#a0a0a8')}; font-size:12px; }}
            QLabel#mpv_dlg_hint[warn="true"] {{ color:{accent}; }}
            QLabel[muted="true"] {{ color:{c.get('text_secondary', '#a0a0a8')}; font-size:11px; }}
            QLineEdit {{
                background:{c.get('app_bg', '#18181c')}; color:{c.get('text', '#ffffff')};
                border:1px solid {c.get('text_muted', '#6a6a74')}; border-radius:6px; padding:8px 10px;
                selection-background-color:{accent}; selection-color:{c.get('accent_text', '#000000')};
            }}
            QLineEdit:hover {{ border-color:{c.get('text_secondary', '#a0a0a8')}; }}
            QLineEdit:focus {{ border:2px solid {accent}; padding:7px 9px; }}
            QPushButton {{ border-radius:6px; padding:6px 16px; font-weight:bold; }}
            QPushButton#mpv_dlg_cancel {{
                background:transparent; color:{c.get('text', '#ffffff')};
                border:1px solid {c.get('text_muted', '#6a6a74')};
            }}
            QPushButton#mpv_dlg_cancel:hover {{
                background:{c.get('card_hover', '#32323a')}; border-color:{c.get('text', '#ffffff')};
            }}
            QPushButton#mpv_dlg_ok {{
                background:{accent}; color:{c.get('accent_text', '#000000')}; border:1px solid {accent};
            }}
            QPushButton#mpv_dlg_ok:hover {{
                background:{c.get('accent_hover', accent)}; border-color:{c.get('accent_hover', accent)};
            }}
            QPushButton#mpv_dlg_ok:disabled {{
                background:{c.get('app_bg', '#18181c')}; color:{c.get('text_muted', '#6a6a74')};
                border:1px solid {border};
            }}
            QPushButton#mpv_dlg_danger {{
                background:{c.get('error', '#e74c3c')}; color:#ffffff; border:1px solid {c.get('error', '#e74c3c')};
            }}
            QPushButton#mpv_dlg_danger:hover {{ background:#ff5a47; border-color:#ff5a47; }}
        """)


class _PresetNameDialog(_ThemedDialog):

    def __init__(self, parent, existing: list[str], initial: str = ""):
        super().__init__(parent, _t("model_preview.preset_save_title", "Save preset"), _t("model_preview.preset_save_title", "Save preset"), "Save")
        self._existing = {n.lower(): n for n in existing}
        label = QLabel(_t("model_preview.preset_name", "Name"))
        label.setProperty("muted", "true")
        self.body.addWidget(label)
        self.edit = QLineEdit(initial)
        self.edit.setPlaceholderText(_t("model_preview.preset_example", "e.g. Kombi, Roof lights, Without spoiler"))
        self.edit.setMaxLength(80)
        self.edit.setClearButtonEnabled(True)
        self.edit.setMinimumHeight(38)
        self.edit.textChanged.connect(self._changed)
        self.edit.returnPressed.connect(self._try_accept)
        self.body.addWidget(self.edit)
        self._changed(initial)
        self.edit.setFocus()
        self.edit.selectAll()

    def _changed(self, text: str):
        name = text.strip()
        self.ok_btn.setEnabled(bool(name))
        if name and name.lower() in self._existing:
            self.set_hint(_t("model_preview.preset_exists", "A preset named \"{name}\" already exists. "
                             "Saving will ask before replacing it.", name=self._existing[name.lower()]), warn=True)
        else:
            self.set_hint(_t("model_preview.preset_hint", "Saves which parts are shown for this model."))

    def _try_accept(self):
        if self.ok_btn.isEnabled():
            self.accept()

    def name(self) -> str:
        return self.edit.text().strip()


def _confirm(parent, title: str, heading: str, detail: str, accept_text: str, danger: bool = False) -> bool:
    dlg = _ThemedDialog(parent, title, heading, accept_text, danger=danger)
    if detail:
        dlg.set_hint(detail)
    return dlg.exec() == QDialog.Accepted


class ModelPreviewPanel(QWidget):
    ready = Signal()

    SIDEBAR_WIDTH = 150
    SIDEBAR_MAX_WIDTH = 420

    def __init__(self, texture_loader: Callable[[str], QImage | None], parent=None):
        super().__init__(parent)
        self._texture_loader = texture_loader
        self._carid: str | None = None
        self._variant = ""
        self._extra_roots: tuple[str, ...] = ()
        self._store_id = ""
        self._sources: list[PreviewSource] = []
        self._active_source: PreviewSource | None = None
        self._beamng_mesh_names: frozenset[str] | None = None
        self._beamng_chosen_parts: dict[str, str] | None = None
        self._beamng_game_placements = None
        self._beamng_game_placements = None
        self._beamng_export_path = ""
        self._beamng_export_model = ""
        self._beamng_part_count = 0
        self._model: PreviewModel | None = None
        self._model_key: str | None = None
        self._token = 0
        self._worker: _LoadWorker | None = None
        self._gl_error: str = ""
        self._chain: list = []
        self._chain_pos = -1
        self._failed_specs: set = set()
        self._renderer_problems: list = []
        self._demoted_software = False
        self._renderer_note = ""
        self._cur_image: QImage | None = None
        self._cur_full = False
        self._cur_material = None
        self._cur_variant_material = None
        self._exact: bool | None = None
        self._surface_materials: dict = {}
        self._layered_materials: dict = {}
        self._layered_loaded = False
        self._env_id = env_mod.get_preference()
        self._stage: dict | None = None
        self._custom_layers: list = []
        self._skin_extras: dict = {}
        self._layer_images: dict = {}
        self._layer_files: tuple = (None, {})
        self._layers_busy = False
        self._layers_sig = None
        self._stack_mode = False
        self._tex_mode = None
        self._skin_templates: dict = {}
        self._templates_for = None
        self._stage_resolve = None
        self._window_layers: list = []
        self._win_busy = False
        self._win_sig = None
        self._win_model = None
        self._window_image_cache: dict = {}
        self._stage_uv_flag = None
        self._material_cache: tuple | None = None
        self.viewport3d = _NullViewport()
        self._forced = False
        self._skin_files: tuple = ([], [])
        self._texture_cache: dict[tuple, QImage | None] = {}
        self._pictures = UserPictures(self._load_image)
        try:
            self._loader_takes_full = len(inspect.signature(texture_loader).parameters) >= 2
        except (TypeError, ValueError):
            self._loader_takes_full = False

        self._jobs = PreviewJobs(self)
        if QApplication.instance() is not None:
            QApplication.instance().aboutToQuit.connect(self._wait_for_threads)
        self._jobs.finished.connect(self._on_job_done)
        self._jobs.finished.connect(self._draw_if_complete)
        self._rest_timer = QTimer(self)
        self._rest_timer.setSingleShot(True)
        self._rest_timer.setInterval(120)
        self._rest_timer.timeout.connect(self._read_rest)
        self._rows_timer = QTimer(self)
        self._rows_timer.setSingleShot(True)
        self._rows_timer.setInterval(15)
        self._rows_timer.timeout.connect(self._make_other_rows)
        self._list_timer = QTimer(self)
        self._list_timer.setSingleShot(True)
        self._list_timer.setInterval(600)
        self._list_timer.timeout.connect(self._show_configs)
        self._rest_waiting = None
        self._tex_debounce = QTimer(self)
        self._tex_debounce.setSingleShot(True)
        self._tex_debounce.timeout.connect(self._submit_texture_job)
        self._submitted_stamp: tuple | None = None
        self._skin_keys: tuple = (None, None)
        self._surface_busy = False
        self._tex_busy = False
        self._tex_reason = "load"
        self._note_reason = "load"

        self._dirty = False
        self._applied_stamp: tuple | None = None
        self._pending_stamp: tuple | None = None
        self._watch_timer = QTimer(self)
        self._watch_timer.setInterval(1000)
        self._watch_timer.timeout.connect(self._poll_files)
        self._watch_timer.start()

        self.setObjectName("mpv_root")
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._splitter = QSplitter(Qt.Horizontal)
        self._splitter.setChildrenCollapsible(False)
        self._splitter.setHandleWidth(12)
        root.addWidget(self._splitter)

        view_card = QFrame()
        view_card.setObjectName("mpv_view_card")
        view_lay = QVBoxLayout(view_card)
        view_lay.setContentsMargins(1, 1, 1, 0)
        view_lay.setSpacing(0)

        self._viewport_host = QWidget()
        self._viewport_host.setObjectName("mpv_view_host")
        self._viewport_host.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._viewport_stack = QStackedLayout(self._viewport_host)
        self._viewport_stack.setStackingMode(QStackedLayout.StackAll)
        self._viewport_stack.setContentsMargins(0, 0, 0, 0)
        self._loading = _LoadingOverlay()
        self._viewport_stack.addWidget(self._loading)
        self._note = _ViewNote(self._viewport_host, self._loading)
        self._loading_hide_timer = QTimer(self)
        self._loading_hide_timer.setSingleShot(True)
        self._loading_hide_timer.timeout.connect(self._finish_loading)
        self._cover_waits = False
        view_lay.addWidget(self._viewport_host, 1)

        status_bar = QFrame()
        status_bar.setObjectName("mpv_status_bar")
        status_bar.setFixedHeight(30)
        sb = QHBoxLayout(status_bar)
        sb.setContentsMargins(12, 0, 12, 0)
        sb.setSpacing(12)
        self.status = _StatusLabel("")
        self.status.setProperty("muted", True)
        self.status.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        sb.addWidget(self.status, 1)
        self.renderer_label = QLabel("")
        self.renderer_label.setProperty("muted", True)
        self.renderer_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.renderer_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        sb.addWidget(self.renderer_label)
        self.sidebar_btn = QPushButton("")
        self.sidebar_btn.setObjectName("mpv_link_btn")
        self.sidebar_btn.setCursor(Qt.PointingHandCursor)
        self.sidebar_btn.setFixedHeight(24)
        self.sidebar_btn.clicked.connect(lambda: self.set_sidebar_open(not self._sidebar_open))
        sb.addWidget(self.sidebar_btn)
        view_lay.addWidget(status_bar)

        self._viewport_host.installEventFilter(self)
        self._splitter.addWidget(view_card)

        side_scroll = QScrollArea()
        side_scroll.setObjectName("mpv_side_scroll")
        side_scroll.setWidgetResizable(True)
        side_scroll.setFrameShape(QFrame.NoFrame)
        side_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        side_scroll.setMinimumWidth(340)
        side_scroll.setMaximumWidth(self.SIDEBAR_MAX_WIDTH)
        side_host = QWidget()
        side_host.setObjectName("mpv_side")
        side = QVBoxLayout(side_host)
        side.setContentsMargins(0, 0, 8, 0)
        side.setSpacing(10)
        side_scroll.setWidget(side_host)
        self._splitter.addWidget(side_scroll)
        self._splitter.setStretchFactor(0, 1)
        self._splitter.setStretchFactor(1, 0)
        self._splitter.setSizes([10000, self.SIDEBAR_WIDTH])
        self._side_scroll = side_scroll
        self._side_width = 0
        self._side_anim = QPropertyAnimation(side_scroll, b"maximumWidth", self)
        self._side_anim.setDuration(220)
        self._side_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._side_anim.finished.connect(self._sidebar_anim_done)
        self._sidebar_open = True
        if store.get_option("preview_sidebar_hidden", False):
            self.set_sidebar_open(False, animate=False)
        else:
            self._update_sidebar_btn()

        self._mode = store.get_option("preview_mode", "configs")
        if self._mode not in ("configs", "legacy"):
            self._mode = "configs"
        mode_track, self._mode_group, (self.mode_configs_btn, self.mode_legacy_btn) = _segmented(
            [_t("model_preview.mode_configs", "Configurations"),
             _t("model_preview.mode_legacy", "Legacy (mesh list)")], height=34)
        self.mode_configs_btn.setToolTip(_t(
            "model_preview.mode_configs_tip",
            "Load the car the way the game builds it from a configuration: vanilla configs,\n"
            "configs from your mods and the ones you saved in the game."))
        self.mode_legacy_btn.setToolTip(_t(
            "model_preview.mode_legacy_tip",
            "The older mode: the default config's parts, with every mesh of the model listed\n"
            "so you can show or hide them, save presets and load BeamNG live-parts exports."))
        (self.mode_configs_btn if self._mode == "configs" else self.mode_legacy_btn).setChecked(True)
        self._mode_group.idClicked.connect(self._on_mode_clicked)
        side.addWidget(mode_track)

        self.config_card, cfg, self.h_configs = _card(_t("model_preview.configurations", "Configuration"))
        self.config_reload_btn = QPushButton("⟳")
        self.config_reload_btn.setObjectName("mpv_icon_btn")
        self.config_reload_btn.setCursor(Qt.PointingHandCursor)
        self.config_reload_btn.setFixedSize(26, 22)
        self.config_reload_btn.setToolTip(_t("model_preview.reload_configs",
                                             "Read the configuration list again (after saving one in the game)"))
        self.config_reload_btn.clicked.connect(lambda: self._submit_configs_job(force=True))
        self.config_card.header_row.addWidget(self.config_reload_btn)

        self.config_search = QLineEdit()
        self.config_search.setPlaceholderText(_t("model_preview.search_configs", "🔍  Search configurations…"))
        self.config_search.setClearButtonEnabled(True)
        self.config_search.textChanged.connect(lambda _t_: self._filter_configs())
        cfg.addWidget(self.config_search)

        filt_track, self._origin_group, origin_btns = _segmented(
            [_t("model_preview.origin_all", "All"), _t("model_preview.origin_vanilla", "Vanilla"),
             _t("model_preview.origin_mods", "Mods"), _t("model_preview.origin_custom", "Custom")],
            height=28, small=True)
        self._origin_btns = origin_btns
        origin_btns[0].setChecked(True)
        self._origin_group.idClicked.connect(lambda _i: self._filter_configs())
        cfg.addWidget(filt_track)

        self.config_list = QListWidget()
        self.config_list.setObjectName("mpv_config_list")
        self.config_list.setMinimumHeight(220)
        self.config_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.config_list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.config_list.setSpacing(2)
        self.config_list.setSelectionMode(QListWidget.SingleSelection)
        self.config_list.itemClicked.connect(self._on_config_clicked)
        self.config_list.itemActivated.connect(self._on_config_clicked)
        self.config_list.verticalScrollBar().valueChanged.connect(self._make_rows_in_sight)
        self.config_list.verticalScrollBar().rangeChanged.connect(self._make_rows_in_sight)
        cfg.addWidget(self.config_list, 1)

        self.config_info = _WrapLabel("")
        self.config_info.setProperty("muted", True)
        cfg.addWidget(self.config_info)
        side.addWidget(self.config_card, 3)

        self.model_card, mdl, self.h_model = _card(_t("model_preview.model", "Model"))
        self.model_combo = QComboBox()
        self.model_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.model_combo.setMinimumContentsLength(8)
        self.model_combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.model_combo.setMinimumWidth(0)
        self.model_combo.currentIndexChanged.connect(self._on_model_changed)
        mdl.addWidget(self.model_combo)
        self.model_label = _WrapLabel("")
        self.model_label.setProperty("muted", True)
        mdl.addWidget(self.model_label)
        side.addWidget(self.model_card)

        self.texture_card, tex, self.h_texture = _card(_t("model_preview.skin_texture", "Skin texture"))
        self.texture_empty = _WrapLabel(_t("model_preview.no_texture",
                                           "No skin texture selected yet. The car shows its stock look."))
        self.texture_empty.setProperty("muted", True)
        tex.addWidget(self.texture_empty)

        self._paint_colors = [QColor.fromRgbF(*c) for c in material_mod.DEFAULT_PAINTS]
        self.paint_row = QWidget()
        paint_lay = QHBoxLayout(self.paint_row)
        paint_lay.setContentsMargins(0, 0, 0, 0)
        paint_lay.setSpacing(6)
        self.paint_btns = []
        for i in range(3):
            b = QPushButton(_t("model_preview.paint", "Paint {number}", number=i + 1))
            b.setToolTip(_t("model_preview.paint_tip", "Pick the colour BeamNG would use for this paint slot on the colorable skin"))
            b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            b.setMinimumWidth(0)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=i: self._pick_paint(i))
            paint_lay.addWidget(b)
            self.paint_btns.append(b)
        self.paint_row.setVisible(False)
        tex.addWidget(self.paint_row)
        self._style_paint_buttons()

        self.full_res_check = QCheckBox(_t("model_preview.full_res", "Full resolution textures"))
        self.full_res_check.setToolTip(
            _t("model_preview.full_res_tip", "Use the texture at its native size (up to 8192 px) instead of 2048 px.\n"
            "Sharper, but slower to load and uses more video memory.")
        )
        self.full_res_check.setChecked(bool(store.get_option("full_res_textures", False)))
        self.full_res_check.toggled.connect(self._on_full_res_toggled)
        tex.addWidget(self.full_res_check)

        self.auto_refresh_check = QCheckBox(_t("model_preview.auto_refresh", "Auto-refresh when files change"))
        self.auto_refresh_check.setToolTip(
            _t("model_preview.auto_refresh_tip", "Checks the texture files about once a second and redraws the model\n"
            "as soon as one of them has been saved or replaced."))
        self.auto_refresh_check.setChecked(bool(store.get_option("auto_refresh_textures", True)))
        self.auto_refresh_check.toggled.connect(
            lambda on: store.set_option("auto_refresh_textures", bool(on)))
        refresh_row = QHBoxLayout()
        refresh_row.setSpacing(8)
        refresh_row.addWidget(self.auto_refresh_check, 1)
        self.refresh_btn = QPushButton(_t("model_preview.refresh", "Refresh"))
        self.refresh_btn.setToolTip(_t("model_preview.refresh_tip", "Reload the skin textures from disk and redraw the model"))
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.clicked.connect(lambda: self._reload_textures())
        refresh_row.addWidget(self.refresh_btn)
        tex.addLayout(refresh_row)
        side.addWidget(self.texture_card)

        self.view_card, vw, self.h_view = _card(_t("model_preview.view", "View"))
        view_row = QHBoxLayout()
        view_row.setSpacing(6)
        self.env_combo = QComboBox()
        self.env_combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.env_combo.setMinimumWidth(0)
        self.env_combo.setToolTip(
            _t("model_preview.lighting_tip", "Lighting: the environment the car is lit by, read from the game's own level cubemaps.\n"
            "Showroom is the vehicle-select look; Garage is the garage level."))
        for env_id, (label, _level) in env_mod.ENVIRONMENTS.items():
            self.env_combo.addItem(label, env_id)
        idx = self.env_combo.findData(self._env_id)
        self.env_combo.setCurrentIndex(max(0, idx))
        self.env_combo.currentIndexChanged.connect(self._on_env_changed)
        self.env_combo.setVisible(False)
        self.env_row = self.env_combo
        view_row.addWidget(self.env_combo, 3)
        self.uv_combo = QComboBox()
        self.uv_combo.addItems(["UV set 1", "UV set 2"])
        self.uv_combo.setVisible(False)
        self.uv_combo.setToolTip(_t("model_preview.uv_set_tip", "UV set the skin is laid out on (BeamNG skins use UV set 2)"))
        self.uv_combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.uv_combo.setMinimumWidth(0)
        self.uv_combo.currentIndexChanged.connect(self._on_uv_changed)
        view_row.addWidget(self.uv_combo, 2)
        self.view_btn = QPushButton(_t("model_preview.reset_view", "Reset view"))
        self.view_btn.setCursor(Qt.PointingHandCursor)
        self.view_btn.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.view_btn.setMinimumWidth(0)
        self.view_btn.clicked.connect(lambda: self.viewport3d and self.viewport3d.reset_view())
        view_row.addWidget(self.view_btn, 2)
        vw.addLayout(view_row)

        self.exposure_row = QFrame()
        self.exposure_row.setObjectName("mpv_field")
        self.exposure_row.setAttribute(Qt.WA_StyledBackground, True)
        exl = QHBoxLayout(self.exposure_row)
        exl.setContentsMargins(10, 3, 4, 3)
        exl.setSpacing(8)
        ex_lbl = QLabel(_t("model_preview.exposure", "Exposure"))
        exl.addWidget(ex_lbl)
        self.auto_exposure_check = QPushButton(_t("model_preview.auto_exposure_short", "Auto"))
        self.auto_exposure_check.setCheckable(True)
        self.auto_exposure_check.setProperty("seg", True)
        self.auto_exposure_check.setProperty("segsmall", True)
        self.auto_exposure_check.setCursor(Qt.PointingHandCursor)
        self.auto_exposure_check.setFixedHeight(24)
        self.auto_exposure_check.setToolTip(
            _t("model_preview.auto_exposure_tip", "On: the brightness adapts to the car and the lighting, like the game's eye adaptation.\n"
            "Off: the brightness is locked; set it with the slider."))
        self.auto_exposure_check.setChecked(bool(store.get_option("preview_auto_exposure", True)))
        exl.addWidget(self.auto_exposure_check)
        self.exposure_slider = QSlider(Qt.Horizontal)
        self.exposure_slider.setRange(-40, 40)
        self.exposure_slider.setPageStep(5)
        try:
            ev = float(store.get_option("preview_exposure_ev", 0.0))
        except (TypeError, ValueError):
            ev = 0.0
        self.exposure_slider.setValue(int(round(max(-4.0, min(4.0, ev)) * 10)))
        self.exposure_slider.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.exposure_slider.setMinimumWidth(0)
        self.exposure_slider.setCursor(Qt.PointingHandCursor)
        exl.addWidget(self.exposure_slider, 1)
        self.exposure_value = QLabel("")
        self.exposure_value.setObjectName("mpv_field_value")
        self.exposure_value.setMinimumWidth(QFontMetrics(font(9)).horizontalAdvance("+0.0 EV") + 6)
        self.exposure_value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        exl.addWidget(self.exposure_value)
        self.exposure_reset_btn = QPushButton("↺")
        self.exposure_reset_btn.setObjectName("mpv_icon_btn")
        self.exposure_reset_btn.setToolTip(_t("model_preview.exposure_reset_tip", "Reset the exposure to 0 EV"))
        self.exposure_reset_btn.setCursor(Qt.PointingHandCursor)
        self.exposure_reset_btn.setFixedSize(24, 24)
        self.exposure_reset_btn.clicked.connect(lambda: self.exposure_slider.setValue(0))
        exl.addWidget(self.exposure_reset_btn)
        self.auto_exposure_check.toggled.connect(self._on_exposure_changed)
        self.exposure_slider.valueChanged.connect(self._on_exposure_changed)
        self.exposure_row.setVisible(False)
        vw.addWidget(self.exposure_row)
        self._update_exposure_label()
        side.addWidget(self.view_card)

        self._build_showcase_card(side)

        self.parts_card, prt, self.parts_label = _card(_t("model_preview.parts", "Visible parts"))
        self.parts_toggle_btn = QPushButton("")
        self.parts_toggle_btn.setObjectName("mpv_link_btn")
        self.parts_toggle_btn.setCursor(Qt.PointingHandCursor)
        self.parts_toggle_btn.clicked.connect(self._toggle_parts)
        self.parts_card.header_row.addWidget(self.parts_toggle_btn)
        self._parts_open = bool(store.get_option("config_parts_open", False))

        self.parts_body = QWidget()
        pb = QVBoxLayout(self.parts_body)
        pb.setContentsMargins(0, 0, 0, 0)
        pb.setSpacing(8)
        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        self.all_btn = QPushButton(_t("model_preview.parts_all", "All"))
        self.all_btn.setToolTip(_t("model_preview.parts_all_tip", "Show every part (only the ones matching the search, if one is active)"))
        self.none_btn = QPushButton(_t("model_preview.parts_none", "None"))
        self.none_btn.setToolTip(_t("model_preview.parts_none_tip", "Hide every part (only the ones matching the search, if one is active)"))
        self.auto_btn = QPushButton(_t("model_preview.auto_exposure_short", "Auto"))
        self.auto_btn.setToolTip(
            _t("model_preview.parts_auto_tip", "Show active configuration meshes, including frame and interior; hide helper and LOD meshes.")
        )
        for i, b in enumerate((self.all_btn, self.none_btn, self.auto_btn)):
            b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            b.setMinimumWidth(0)
            b.setCursor(Qt.PointingHandCursor)
            grid.addWidget(b, 0, i)
        self.load_beamng_parts_btn = QPushButton(_t("uv_exporter.load_parts", "Load BeamNG parts…"))
        self.load_beamng_parts_btn.setToolTip(
            _t("model_preview.load_parts_tip", "Use the live mesh names exported by the BeamSkin Studio BeamNG UI app")
        )
        self.load_beamng_parts_btn.clicked.connect(self._load_beamng_parts)
        self.exporter_setup_btn = QPushButton(_t("model_preview.btn_exporter_setup", "Exporter mod setup…"))
        self.exporter_setup_btn.setToolTip(_t(
            "model_preview.btn_exporter_setup_tip",
            "Install or update the BeamNG exporter mod and see how to use it",
        ))
        self.exporter_setup_btn.clicked.connect(self._exporter_setup)
        for col, b in enumerate((self.load_beamng_parts_btn, self.exporter_setup_btn)):
            b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            b.setMinimumWidth(0)
            b.setCursor(Qt.PointingHandCursor)
        grid.addWidget(self.load_beamng_parts_btn, 1, 0, 1, 3)
        grid.addWidget(self.exporter_setup_btn, 2, 0, 1, 3)
        for col in range(3):
            grid.setColumnStretch(col, 1)
        pb.addLayout(grid)
        self.beamng_parts_status = _WrapLabel("")
        self.beamng_parts_status.setProperty("muted", True)
        self.beamng_parts_status.setVisible(False)
        pb.addWidget(self.beamng_parts_status)
        self.all_btn.clicked.connect(lambda: self._set_all(True))
        self.none_btn.clicked.connect(lambda: self._set_all(False))
        self.auto_btn.clicked.connect(self._reset_to_auto)

        self.presets_box = QWidget()
        prl = QVBoxLayout(self.presets_box)
        prl.setContentsMargins(0, 4, 0, 0)
        prl.setSpacing(6)
        self.h_presets = QLabel(_t("model_preview.presets", "Presets"))
        self.h_presets.setProperty("muted", True)
        prl.addWidget(self.h_presets)
        self.preset_combo = QComboBox()
        self.preset_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.preset_combo.setMinimumContentsLength(8)
        self.preset_combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.preset_combo.setMinimumWidth(0)
        self.preset_combo.setToolTip(_t("model_preview.preset_combo_tip", "Saved part selections for this model"))
        self.preset_combo.currentIndexChanged.connect(self._update_preset_buttons)
        self.preset_combo.activated.connect(lambda _i: self._load_preset())
        prl.addWidget(self.preset_combo)
        preset_row = QHBoxLayout()
        preset_row.setSpacing(6)
        self.preset_load_btn = QPushButton(_t("model_preview.preset_load", "Load"))
        self.preset_load_btn.setToolTip(_t("model_preview.preset_load_tip", "Apply the selected preset to the part list"))
        self.preset_save_btn = QPushButton(_t("model_preview.preset_save_as", "Save as…"))
        self.preset_save_btn.setToolTip(_t("model_preview.preset_save_tip", "Save the parts that are checked now as a named preset.\n"
                                        "Use an existing name to overwrite that preset."))
        self.preset_del_btn = QPushButton(_t("model_preview.preset_delete", "Delete"))
        self.preset_del_btn.setObjectName("mpv_danger_ghost")
        self.preset_del_btn.setToolTip(_t("model_preview.preset_delete_tip", "Delete the selected preset"))
        for b in (self.preset_load_btn, self.preset_save_btn, self.preset_del_btn):
            b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            b.setMinimumWidth(0)
            b.setCursor(Qt.PointingHandCursor)
            preset_row.addWidget(b, 1)
        prl.addLayout(preset_row)
        self.preset_load_btn.clicked.connect(self._load_preset)
        self.preset_save_btn.clicked.connect(self._save_preset)
        self.preset_del_btn.clicked.connect(self._delete_preset)
        self.save_btn = QPushButton(_t("model_preview.save_selection", "Save selection"))
        self.save_btn.setObjectName("mpv_save")
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.setToolTip(
            _t("model_preview.save_selection_tip", "Remember which parts are shown for this model.\n"
            "Nothing is saved until you press this button."))
        self.save_btn.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.save_btn.setMinimumWidth(0)
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(self._save_selection)
        prl.addWidget(self.save_btn)
        pb.addWidget(self.presets_box)
        self._refresh_presets()

        self._keywords: list[str] = []
        self.search = QLineEdit()
        self.search.setPlaceholderText(_t("model_preview.keyword_hint", "🔍  Type a keyword, press Enter to add it"))
        self.search.setToolTip(
            _t("model_preview.keyword_tip", "Type a word and press Enter to add it as a keyword.\n"
            "Only parts whose name contains ALL keywords are listed.\n"
            "Click a keyword below to remove it. Backspace on an empty box removes the last one."))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _t_: self._apply_filter())
        self.search.returnPressed.connect(self._commit_keyword)
        self.search.installEventFilter(self)
        pb.addWidget(self.search)

        self.keyword_label = _WrapLabel("")
        self.keyword_label.setTextFormat(Qt.RichText)
        self.keyword_label.setOpenExternalLinks(False)
        self.keyword_label.linkActivated.connect(self._on_keyword_link)
        self.keyword_label.setVisible(False)
        pb.addWidget(self.keyword_label)

        self.match_label = _WrapLabel("")
        self.match_label.setProperty("muted", True)
        pb.addWidget(self.match_label)

        self.list_widget = QListWidget()
        self.list_widget.setObjectName("mpv_parts_list")
        self.list_widget.setMinimumHeight(200)
        self.list_widget.setTextElideMode(Qt.ElideMiddle)
        self.list_widget.setWordWrap(False)
        self.list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list_widget.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.list_widget.setUniformItemSizes(True)
        self.list_widget.itemChanged.connect(self._on_item_changed)
        pb.addWidget(self.list_widget, 1)
        self.parts_card.body.addWidget(self.parts_body, 1)
        side.addWidget(self.parts_card, 2)
        side.addStretch(0)

        self._configs: list = []
        self._config_images: dict = {}
        self._configs_car: tuple | None = None
        self._config_entry = None
        self._pending_source = None
        self._config_rows: dict = {}
        self._rows_to_make: dict = {}
        self._rows_wait = False
        self._list_waits = False
        self._parts_wait: tuple | None = None
        self._pictures_due: set = set()
        self._pictures_asked: set = set()

        self._update_texture_visibility()
        self.apply_theme()
        self._apply_mode_ui()

        self._pref_cb = self._on_renderer_pref_changed
        renderers.add_listener(self._pref_cb)
        self.destroyed.connect(lambda *_: renderers.remove_listener(self._pref_cb))
        self._rebuild_viewport()

    def _heading(self, text: str) -> QLabel:
        lbl = QLabel(text.upper())
        lbl.setProperty("heading", True)
        lbl.setFont(font(10, "bold"))
        return lbl

    def apply_theme(self):
        c = COLORS
        if hasattr(self, "_loading"):
            self._loading.restyle()
        if self.viewport3d is not None:
            self.viewport3d.set_background(QColor(c.get("app_bg", "#18181c")))
        self.setStyleSheet(panel_stylesheet(c))

        self._style_paint_buttons()

    def _configs_mode(self) -> bool:
        return self._mode == "configs"

    def _apply_mode_ui(self):
        configs = self._configs_mode()
        self.config_card.setVisible(configs)
        self.model_card.setVisible(not configs and bool(self._sources))
        legacy_only = (self.load_beamng_parts_btn, self.exporter_setup_btn, self.presets_box)
        for w in legacy_only:
            w.setVisible(not configs)
        if not configs:
            self.beamng_parts_status.setVisible(bool(self.beamng_parts_status.text()))
        else:
            self.beamng_parts_status.setVisible(False)
        open_ = (not configs) or self._parts_open
        self.parts_body.setVisible(open_)
        if open_:
            self._show_parts()
        self.parts_toggle_btn.setVisible(configs)
        self.parts_toggle_btn.setText((_t("model_preview.parts_hide", "Hide ▴") if self._parts_open else _t("model_preview.parts_show", "Show ▾")) if configs else "")
        self.parts_label.setText((_t("model_preview.parts_config", "Parts of this config") if configs
                                  else _t("model_preview.parts", "Visible parts")).upper())
        side = self.parts_card.parentWidget().layout() if self.parts_card.parentWidget() else None
        if side is not None:
            side.setStretchFactor(self.parts_card, 2 if open_ else 0)
            side.setStretchFactor(self.config_card, 3 if configs else 0)

    def _toggle_parts(self):
        self._parts_open = not self._parts_open
        store.set_option("config_parts_open", self._parts_open)
        self._apply_mode_ui()

    def _on_mode_clicked(self, index: int):
        mode = "configs" if index == 0 else "legacy"
        if mode == self._mode:
            return
        self._mode = mode
        store.set_option("preview_mode", mode)
        self._apply_mode_ui()
        if not self._carid:
            return
        if self._configs_mode():
            if self._configs_car != self._configs_key():
                self._pending_source = self._current_source()
                self._submit_configs_job()
                return
            if self._config_entry is None:
                self._config_entry = self._initial_config()
                self._mark_active_config()
        source = self._current_source()
        if source is not None:
            self._start_load(source)

    def _current_source(self) -> PreviewSource | None:
        i = self.model_combo.currentIndex()
        if 0 <= i < len(self._sources):
            return self._sources[i]
        return self._sources[0] if self._sources else None

    def _configs_key(self):
        return (self._carid or "", self._variant or "", env_mod.chosen_install())

    def _submit_configs_job(self, force: bool = False):
        if not self._carid:
            return
        if force:
            self._configs_car = None
        from core.model_preview.preview_jobs import config_list_job
        carid, variant = self._carid, self._variant or ""
        self.config_info.setText(_t("model_preview.finding_configs", "Looking for configurations…"))
        self._jobs.cancel("config_pictures")
        self._jobs.submit("configs", lambda: config_list_job(carid, variant), queue="side")

    def _submit_config_pictures_job(self, keys=None):
        from core.model_preview.preview_jobs import config_pictures_job
        asked = self._pictures_due & (self._pictures_asked | set(keys)) if keys is not None \
            else set(self._pictures_due)
        carid, entries = self._carid, [e for e in self._configs if e.key in asked]
        if not carid or not entries:
            return
        self._pictures_asked = asked
        thumb = _ConfigRow.THUMB
        ratio = max(1.0, self.devicePixelRatioF() or 1.0)
        size = (int(thumb.width() * ratio), int(thumb.height() * ratio))
        self._jobs.submit("config_pictures", lambda: config_pictures_job(carid, entries, size),
                          queue="side")

    def _on_config_pictures(self, token: int, result, error: str):
        if not self._jobs.is_current("config_pictures", token) or error or result is None:
            return
        carid, images = result
        if carid != self._carid:
            return
        self._pictures_due -= self._pictures_asked
        self._pictures_asked = set()
        self._config_images.update(images)
        for key, image in images.items():
            item = self._config_rows.get(key)
            row = self.config_list.itemWidget(item) if item is not None else None
            if isinstance(row, _ConfigRow):
                row.set_image(image)

    def _on_configs(self, token: int, result, error: str):
        if not self._jobs.is_current("configs", token):
            return
        if error or result is None:
            self.config_info.setText(
                _t("model_preview.configs_failed", "The configurations couldn\u2019t be listed. ") + (error or _t("model_preview.nothing_found", "Nothing was found.")))
            self._configs_car = self._configs_key()
            self._configs = []
        else:
            carid, entries = result
            if carid != self._carid:
                return
            self._configs_car = self._configs_key()
            self._configs = list(entries)
            keep = self._config_entry.key if self._config_entry is not None else None
            self._config_entry = next((e for e in self._configs if e.key == keep), None)
        pending, self._pending_source = self._pending_source, None
        self._pictures_due, self._pictures_asked = {e.key for e in self._configs}, set()
        self._list_waits = True
        if pending is None or not self._configs_mode():
            self._show_configs()
            return
        if self._config_entry is None:
            self._config_entry = self._initial_config()
        self._start_load(pending)
        self._list_timer.start()
        keys = [e.key for e in self._configs]
        at = keys.index(self._config_entry.key) if self._config_entry is not None else 0
        self._submit_config_pictures_job(keys[max(0, at - 7):max(8, at + 1)])

    def _show_configs(self):
        self._list_timer.stop()
        if not self._list_waits:
            return
        self._list_waits = False
        self._fill_configs()
        if self._model is not None:
            self._update_config_info(_parts_summary(self._model))
        self._rest_timer.start()

    def _initial_config(self):
        if not self._configs:
            return None
        saved = store.get_option(f"config:{self._store_id}", "")
        hit = next((e for e in self._configs if e.key == saved), None)
        if hit is not None:
            return hit
        vanilla = [e for e in self._configs if e.origin == "vanilla"]
        if self._variant:
            from core.model_preview import configs as configs_mod
            hit = configs_mod.with_body_of(vanilla, self._carid, self._variant)
            if hit is not None:
                return hit
            key = self._variant.strip().casefold()
            shipped = vanilla + sorted((e for e in self._configs if e.origin == "mod"),
                                       key=lambda e: e.stem.casefold())
            for e in shipped:
                if e.stem.casefold() == key:
                    return e
            for e in sorted(shipped, key=lambda e: (e.origin != "vanilla", e.stem.casefold())):
                if e.stem.casefold().startswith(key + "_"):
                    return e
            for e in shipped:
                if key in e.stem.casefold().split("_"):
                    return e
        return next((e for e in vanilla if e.is_default), None) or (vanilla or self._configs)[0]

    def _fill_configs(self):
        self._rows_wait = True
        self.config_list.clear()
        self._config_rows = {}
        self._rows_to_make = {entry.key: entry for entry in self._configs}
        size = QSize(10, 0)
        for entry in self._configs:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, entry.key)
            item.setSizeHint(size)
            self.config_list.addItem(item)
            self._config_rows[entry.key] = item
            if size.height() == 0:
                size = self._make_config_row(entry.key)
        counts = {}
        for e in self._configs:
            counts[e.origin] = counts.get(e.origin, 0) + 1
        for btn, origin, label in zip(self._origin_btns[1:], ("vanilla", "mod", "custom"),
                                      (_t("model_preview.origin_vanilla", "Vanilla"), _t("model_preview.origin_mods", "Mods"), _t("model_preview.origin_custom", "Custom"))):
            n = counts.get(origin, 0)
            btn.setText(f"{label} {n}" if n else label)
            btn.setEnabled(bool(n))
        every = _t("model_preview.origin_all", "All")
        self._origin_btns[0].setText(f"{every} {len(self._configs)}" if self._configs else every)
        self._filter_configs()
        self._mark_active_config()
        self._rows_wait = False
        self._make_rows_in_sight()
        if not self._configs:
            self.config_info.setText(_t(
                "model_preview.no_configs",
                "No configurations found for this car. The model is shown with its default parts."))

    def _make_config_row(self, key) -> QSize:
        entry, item = self._rows_to_make.pop(key), self._config_rows[key]
        row = _ConfigRow(entry, self._config_images.get(key))
        size = QSize(10, row.sizeHint().height())
        if item.sizeHint() != size:
            item.setSizeHint(size)
        self.config_list.setItemWidget(item, row)
        if self._config_entry is not None and key == self._config_entry.key:
            row.set_active(True)
        return size

    def _make_rows_in_sight(self, *_):
        if self._rows_wait or not self._rows_to_make:
            return
        view = self.config_list.viewport().rect()
        keys = []
        for key in list(self._rows_to_make):
            item = self._config_rows.get(key)
            if item is not None and not item.isHidden() and self.config_list.visualItemRect(item).intersects(view):
                keys.append(key)
        for key in keys:
            if key in self._rows_to_make:
                self._make_config_row(key)
        if self._pictures_due:
            shown = [key for key in self._pictures_due if key not in self._rows_to_make]
            if not self._pictures_asked.issuperset(shown):
                self._submit_config_pictures_job(shown)

    def _make_other_rows(self):
        until = time.perf_counter() + 0.008
        for key in list(self._rows_to_make):
            self._make_config_row(key)
            if time.perf_counter() > until:
                break
        if self._rows_to_make:
            self._rows_timer.start()
        elif self._pictures_due and self._pictures_asked != self._pictures_due:
            self._submit_config_pictures_job()

    def _filter_configs(self):
        if self._list_waits:
            return
        terms = self.config_search.text().casefold().split()
        origin = {1: "vanilla", 2: "mod", 3: "custom"}.get(self._origin_group.checkedId())
        by_key = {e.key: e for e in self._configs}
        shown = 0
        for i in range(self.config_list.count()):
            item = self.config_list.item(i)
            e = by_key.get(item.data(Qt.UserRole))
            if e is None:
                continue
            hay = " ".join((e.name, e.stem, e.config_type, e.source_label)).casefold()
            hide = (origin is not None and e.origin != origin) or not all(t in hay for t in terms)
            item.setHidden(hide)
            shown += 0 if hide else 1
        self._make_rows_in_sight()
        if self._configs and shown == 0:
            self.config_info.setText(_t("model_preview.no_config_match", "No configuration matches."))
        elif self._configs:
            self._update_config_info()

    def _mark_active_config(self):
        active = self._config_entry.key if self._config_entry is not None else None
        for key, item in self._config_rows.items():
            row = self.config_list.itemWidget(item)
            if isinstance(row, _ConfigRow):
                row.set_active(key == active)
        if active in self._config_rows:
            self.config_list.setCurrentItem(self._config_rows[active])
            self.config_list.scrollToItem(self._config_rows[active])
        self._update_config_info()

    def _update_config_info(self, extra: str = ""):
        e = self._config_entry
        if e is None:
            self.config_info.setText(extra)
            return
        where = {"vanilla": "BeamNG", "custom": _t("model_preview.your_config", "your saved config")}.get(
            e.origin, f"mod {e.source_label}")
        text = f"{e.name}  ·  {e.stem}.pc ({where})"
        if extra:
            text += f"\n{extra}"
        self.config_info.setText(text)

    def _on_config_clicked(self, item):
        key = item.data(Qt.UserRole) if item is not None else None
        entry = next((e for e in self._configs if e.key == key), None)
        if entry is None or not self._carid:
            return
        if self._config_entry is not None and entry.key == self._config_entry.key and self._model is not None:
            return
        self._config_entry = entry
        store.set_option(f"config:{self._store_id}", entry.key)
        self._mark_active_config()
        source = self._current_source()
        if source is not None:
            self._start_load(source)

    def _on_env_changed(self, _index: int):
        env_id = self.env_combo.currentData()
        if not env_id or env_id == self._env_id:
            return
        self._env_id = env_id
        env_mod.set_preference(env_id)
        if hasattr(self.viewport3d, "set_environment"):
            self.viewport3d.set_environment(env_id)

    def _update_exposure_label(self):
        ev = self.exposure_slider.value() / 10.0
        self.exposure_value.setText(f"{ev:+.1f} EV")
        self.exposure_reset_btn.setEnabled(self.exposure_slider.value() != 0)
        auto = self.auto_exposure_check.isChecked()
        self.exposure_slider.setToolTip(
            _t("model_preview.exposure_auto_tip", "Brightness on top of the automatic exposure (EV stops)") if auto else
            _t("model_preview.exposure_locked_tip", "Locked brightness, in EV stops from the last automatic exposure"))

    def _apply_exposure(self, vp=None):
        vp = vp or self.viewport3d
        if hasattr(vp, "set_auto_exposure"):
            vp.set_auto_exposure(self.auto_exposure_check.isChecked())
        if hasattr(vp, "set_exposure_compensation"):
            vp.set_exposure_compensation(self.exposure_slider.value() / 10.0)

    def _on_exposure_changed(self, *_):
        store.set_option("preview_auto_exposure", bool(self.auto_exposure_check.isChecked()))
        store.set_option("preview_exposure_ev", self.exposure_slider.value() / 10.0)
        self._update_exposure_label()
        self._apply_exposure()

    def _update_sidebar_btn(self):
        self.sidebar_btn.setText(_t("model_preview.menu_hide", "Hide menu  ›") if self._sidebar_open else _t("model_preview.menu_show", "‹  Show menu"))
        self.sidebar_btn.setToolTip(_t("model_preview.menu_hide_tip", "Slide the menu away to give the 3D view the whole width")
                                    if self._sidebar_open else _t("model_preview.menu_show_tip", "Bring the menu back"))

    def set_sidebar_open(self, open_: bool, animate: bool = True):
        open_ = bool(open_)
        side = self._side_scroll
        self._side_anim.stop()
        if open_ == self._sidebar_open and (side.isVisible() == open_ or not self.isVisible()):
            self._update_sidebar_btn()
            return
        self._sidebar_open = open_
        store.set_option("preview_sidebar_hidden", not open_)
        self._update_sidebar_btn()
        if open_:
            target = max(340, min(self.SIDEBAR_MAX_WIDTH, self._side_width or 340))
            side.setMinimumWidth(0)
            if not animate or not self.isVisible():
                side.setMaximumWidth(self.SIDEBAR_MAX_WIDTH)
                side.setMinimumWidth(340)
                side.show()
                return
            side.setMaximumWidth(0)
            side.show()
            self._side_anim.setStartValue(0)
            self._side_anim.setEndValue(target)
        else:
            if side.isVisible() and side.width() > 0:
                self._side_width = side.width()
            side.setMinimumWidth(0)
            if not animate or not self.isVisible():
                side.hide()
                return
            self._side_anim.setStartValue(side.width())
            self._side_anim.setEndValue(0)
        self._side_anim.start()

    def _sidebar_anim_done(self):
        side = self._side_scroll
        if self._sidebar_open:
            side.setMaximumWidth(self.SIDEBAR_MAX_WIDTH)
            side.setMinimumWidth(340)
        else:
            side.hide()
            side.setMaximumWidth(self.SIDEBAR_MAX_WIDTH)

    def _on_renderer_pref_changed(self):
        self._rebuild_viewport()

    def _rebuild_viewport(self):
        pref = renderers.get_preference()
        self._chain = renderers.build_chain(pref)
        self._forced = pref != renderers.AUTO
        self._failed_specs = set()
        self._renderer_problems = []
        self._demoted_software = False
        self._gl_error = ""
        self._renderer_note = ""
        print(f"[DEBUG] model preview: renderer preference={pref!r} chain={self._chain}")
        self._activate(0)

    def _create_viewport(self, spec):
        kind, backend = spec
        if kind == "gl":
            from gui.components.model_viewport import ModelViewport
            return ModelViewport()
        from gui.components.wgpu_viewport import WgpuViewport, warm_up
        viewport = WgpuViewport(backend=backend)
        warm_up(backend, self._env_id)
        return viewport

    def _activate(self, pos: int, note: str = ""):
        last_error = ""
        for i in range(pos, len(self._chain)):
            spec = self._chain[i]
            if spec in self._failed_specs:
                continue
            try:
                vp = self._create_viewport(spec)
            except Exception as e:
                last_error = f"{renderers.spec_name(spec)}: {type(e).__name__}: {e}"
                print(f"[WARNING] model preview: could not create {renderers.spec_name(spec)} viewport: {last_error}")
                self._failed_specs.add(spec)
                self._renderer_problems.append(last_error)
                continue
            self._chain_pos = i
            self._install_viewport(vp, spec)
            self._renderer_note = note
            self.renderer_label.setText(
                f"Renderer: {renderers.spec_name(spec)}" + (f"  ·  {note}" if note else ""))
            renderers.set_active(renderers.spec_name(spec))
            return
        self._chain_pos = -1
        self.viewport3d = _NullViewport()
        msg = last_error or "no usable renderer"
        self._on_gl_error(msg, None)

    def _install_viewport(self, vp, spec):
        vp.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        vp.glError.connect(lambda message, vp=vp: self._on_gl_error(message, vp))
        vp.rendererInfo.connect(lambda desc, software, vp=vp: self._on_renderer_info(desc, software, vp))
        if hasattr(vp, "frameDrawn"):
            vp.frameDrawn.connect(self._on_frame_drawn)
        old = self.viewport3d
        if isinstance(old, QWidget) and old is not vp:
            self._viewport_stack.removeWidget(old)
            old.hide()
            old.deleteLater()
        self._viewport_stack.insertWidget(0, vp)
        self._loading.raise_()
        self.viewport3d = vp
        vp.set_background(QColor(COLORS.get("app_bg", "#18181c")))
        exact = hasattr(vp, "set_layered_materials")
        mip_cache.set_wanted(exact)
        other_kind, self._exact = self._exact not in (None, exact), exact
        if other_kind:
            self._forget_textures()
        if hasattr(vp, "materials_pending"):
            vp.materials_pending = lambda: self._surface_busy or not self._loading.isHidden()
            vp.covered = lambda: not self._loading.isHidden() and not self._shows_next()
        self.env_row.setVisible(exact)
        if exact:
            vp.set_environment(self._env_id)
        self.exposure_row.setVisible(hasattr(vp, "set_auto_exposure"))
        self._apply_exposure(vp)
        if self._model is not None:
            vp.set_model(self._model)
            self._push_groups(self._model)
            if exact or not getattr(self._surface_materials, "partial", False):
                vp.set_surface_materials(self._surface_materials)
            else:
                vp.set_surface_materials({k: v for k, v in self._surface_materials.items() if v is not None})
            if exact:
                vp.set_layered_materials(self._layered_materials)
                self._push_skin_templates()
            vp.set_surface_assignments(self._surface_assignments(self._model))
            vp.set_visible_groups(self._checked(), refit=True)
        if self._cur_material is not None:
            vp.set_material(self._cur_material, full_res=self._cur_full)
        elif self._cur_image is not None:
            vp.set_texture_image(self._cur_image, full_res=self._cur_full)
        self._send_paints()
        self._gl_error = ""
        self._win_sig = None
        if other_kind:
            self._open_textures_again()
        elif (exact and self._model is not None and self._surface_materials
                and not self._layered_loaded and not self._surface_busy):
            self._submit_surface_job(self._model)
        elif (not exact and self._model is not None and getattr(self._surface_materials, "partial", False)
                and not self._surface_busy):
            self._submit_surface_job(self._model)
        if self._model is not None:
            self._submit_window_job(force=False)

    def _forget_textures(self):
        self._cur_image = self._cur_material = self._cur_variant_material = None
        self._pictures = UserPictures(self._load_image)
        self._texture_cache = {}
        self._material_cache = None
        self._window_image_cache = {}
        self._layer_images, self._layer_files = {}, (None, {})
        self._skin_templates, self._templates_for = {}, None

    def _open_textures_again(self):
        if self._model is not None:
            self._submit_surface_job(self._model)
        if self._custom_layers or self._skin_extras:
            self._submit_layers_job()
        if self._stage or any(self._skin_files):
            self._tex_debounce.stop()
            self._submit_texture_job()

    def _on_renderer_info(self, description: str, software: bool, vp):
        if vp is not self.viewport3d:
            return
        self.renderer_label.setText(
            f"Renderer: {description}" + (f"  ·  {self._renderer_note}" if self._renderer_note else ""))
        renderers.set_active(description)
        print(f"[DEBUG] model preview: active renderer = {description!r} software={software}")
        spec = self._chain[self._chain_pos] if 0 <= self._chain_pos < len(self._chain) else None
        if (software and not self._forced and not self._demoted_software
                and spec is not None and spec[0] == "gl"):
            later = [i for i in range(self._chain_pos + 1, len(self._chain))
                     if self._chain[i] not in self._failed_specs]
            if later:
                self._demoted_software = True
                note = "OpenGL was software-only, switched automatically"
                self._renderer_problems.append(f"{description}: no graphics card used")
                QTimer.singleShot(0, lambda i=later[0], n=note: self._activate(i, n))
                return
        renderers.remember(description, "; ".join(self._renderer_problems))

    def _on_gl_error(self, message: str, vp=None):
        if vp is not None and vp is not self.viewport3d:
            return
        self._gl_error = message
        spec = self._chain[self._chain_pos] if 0 <= self._chain_pos < len(self._chain) else None
        if spec is not None:
            self._failed_specs.add(spec)
            self._renderer_problems.append(f"{renderers.spec_name(spec)}: {message}")
        if not self._forced:
            later = [i for i in range(len(self._chain))
                     if self._chain[i] not in self._failed_specs]
            if later and spec is not None:
                note = f"{renderers.spec_name(spec)} failed, switched automatically"
                print(f"[WARNING] model preview: {renderers.spec_name(spec)} failed ({message}); trying next renderer")
                QTimer.singleShot(0, lambda i=later[0], n=note: self._activate(i, n))
                return
        hint = (_t("model_preview.pick_renderer", "Pick another renderer in Settings \u203a Advanced \u203a 3D preview renderer.")
                if self._forced else
                _t("model_preview.try_renderer", "Try another renderer in Settings \u203a Advanced \u203a 3D preview renderer, or reinstall "
                "BeamSkin Studio."))
        if spec is not None:
            self.renderer_label.setText(f"Renderer: {renderers.spec_name(spec)} \u2014 couldn\u2019t start")
        renderers.set_active("")
        renderers.remember("", "; ".join(self._renderer_problems) or message)
        self.status.setText(_t("model_preview.start_failed", "The 3D preview couldn\u2019t start. ")
                            + f"{_describe_error_text(message)} {hint}")

    def _style_paint_buttons(self):
        for col, btn in zip(self._paint_colors, self.paint_btns):
            lum = 0.299 * col.redF() + 0.587 * col.greenF() + 0.114 * col.blueF()
            fg = "#000000" if lum > 0.55 else "#ffffff"
            btn.setStyleSheet(f"QPushButton {{ background:{col.name()}; color:{fg}; }}")

    def _pick_paint(self, i: int):
        col = QColorDialog.getColor(self._paint_colors[i], self, _t("model_preview.paint", "Paint {number}", number=i + 1))
        if col.isValid():
            self._paint_colors[i] = col
            self._style_paint_buttons()
            self._send_paints()

    def _send_paints(self):
        if self.viewport3d is not None:
            colors = [(c.redF(), c.greenF(), c.blueF()) for c in self._paint_colors]
            self.viewport3d.set_palette_colors(colors)
            if hasattr(self.viewport3d, "set_paint_colors"):
                self.viewport3d.set_paint_colors(colors if self._stack_paints() else None)

    def _stack_paints(self) -> bool:
        skin = self._skin_extras
        return self._stack_active() and bool(
            skin.get("color_map_path") or (skin.get("emissive_dds_path") and skin.get("glow_paint_color")))

    def _show_paints(self):
        if self._cur_material is None:
            self.paint_row.setVisible(self._stack_paints())
        self._send_paints()

    def _push_skins(self, image, variant_image, full: bool):
        self._cur_image, self._cur_full = image, full
        self._cur_material = None
        self._show_paints()
        self._cur_variant_material = (
            material_mod.PreviewMaterial(albedo=variant_image) if variant_image is not None else None
        )
        self._update_surface_paint(None)
        if self.viewport3d is not None:
            self.viewport3d.set_material(None)
            self.viewport3d.set_texture_image(image, full_res=full)
            self.viewport3d.set_variant_material(
                self._cur_variant_material,
                self._variant_skin_group_names(self._model),
                full_res=full,
            )
            self._push_surface_assignments()

    def _push_material(self, material, full: bool):
        if isinstance(material, material_mod.PreviewMaterialSet):
            base, variant = material.base, material.variant
        else:
            base, variant = material, None
        self._cur_material, self._cur_variant_material, self._cur_full = base, variant, full
        self._cur_image = base.albedo
        self._update_surface_paint(_skin_paint(base.albedo))
        self.paint_row.setVisible(base.palette is not None)
        if self.viewport3d is not None:
            self.viewport3d.set_material(base, full_res=full)
            self.viewport3d.set_variant_material(
                variant, self._variant_skin_group_names(self._model), full_res=full)
            self._push_surface_assignments()
            self._send_paints()

    def _update_surface_paint(self, paint):
        if paint == getattr(self, "_surface_paint", None):
            return
        self._surface_paint = paint
        if self._model is not None and getattr(self, "_surface_materials", None):
            self._submit_surface_job(self._model)

    def _push_surface_assignments(self):
        self.viewport3d.set_surface_assignments(self._surface_assignments(self._model))

    def _surface_assignments(self, model: PreviewModel | None) -> dict[str, str]:
        if model is None or not self._surface_materials:
            return {}
        variant = self._variant_skin_group_names(model)
        has_variant_skin = self._cur_variant_material is not None
        out: dict[str, str] = {}
        for g in model.groups:
            key = g.material.casefold()
            if key not in self._surface_materials or _is_glass(g.name):
                continue
            if not _is_plain(g.name):
                if g.name in variant:
                    if has_variant_skin:
                        continue
                elif model.skin_materials is None:
                    continue
                elif _takes_skin(model, g):
                    continue
            out[g.name] = key
        stamp = (id(model), bool(self._stage), len(out), len(model.groups))
        if stamp != getattr(self, "_surface_log_stamp", None):
            self._surface_log_stamp = stamp
            print(f"[DEBUG] model preview surfaces: {len(out)} of {len(model.groups)} groups drawn with stock "
                  f"material, stage={'yes' if self._stage else 'no'}, "
                  f"skin_materials={sorted(model.skin_materials) if model.skin_materials is not None else None}, "
                  f"dae materials={sorted({g.material.casefold() for g in model.groups})}")
        return out

    def _stop_surface_busy(self):
        self._surface_busy = False
        self._rest_timer.start()
        if not self._tex_busy and not self._win_busy:
            self._note.clear()

    def _stock_full_res(self) -> bool:
        return bool(self.full_res_check.isChecked())

    def _submit_surface_job(self, model: PreviewModel):
        self._jobs.cancel("surfaces")
        self._surface_materials = {}
        self._layered_materials = {}
        self._layered_loaded = False
        if hasattr(self.viewport3d, "set_skin_template_materials"):
            self.viewport3d.set_skin_template_materials({})
        if hasattr(self.viewport3d, "set_window_materials") and self._win_model is not model:
            self._jobs.cancel("windows")
            self._win_busy, self._win_sig, self._win_model = False, None, None
            self.viewport3d.set_window_materials(())
        defs, vfs = getattr(model, "material_defs", None), getattr(model, "material_vfs", None)
        used = {g.material.casefold() for g in model.groups if g.active}
        defs = {key: value for key, value in (defs or {}).items() if key in used}
        if not defs or vfs is None:
            self._stop_surface_busy()
            self._take_templates({})
            return
        loader = self._load_image
        self._surface_busy = True
        self._note_loading()
        self.status.setText(_t("model_preview.loading_textures", "Loading textures…"))
        layered = hasattr(self.viewport3d, "set_layered_materials")
        paint, full = getattr(self, "_surface_paint", None), self._stock_full_res()
        template = (self._carid or "", self._variant or "",
                    tuple(getattr(model, "variant_skin_materials", ()) or ())) if self._carid else None
        self._submit_window_job(force=False)
        self._jobs.submit("surfaces", lambda: surface_job(
            model, defs, vfs, loader, paint, layered=layered, full=full, skin_template=template))

    def _clear_car_texture_state(self):
        self._tex_debounce.stop()
        self._jobs.cancel("texture")
        self._jobs.cancel("surfaces")
        self._jobs.cancel("windows")
        self._surface_busy = False
        self._win_busy, self._win_sig, self._win_model = False, None, None
        self._surface_materials = {}
        self._layered_materials = {}
        self._layered_loaded = False
        self._tex_busy = False
        self._skin_keys = (None, None)
        self._submitted_stamp = None
        self._applied_stamp = None
        self._pending_stamp = None
        self._material_cache = None
        self._texture_cache.clear()
        self._stage = None
        self._stage_resolve = None
        self._stage_uv_flag = None
        self._skin_files = ([], [])
        self._update_texture_visibility()
        self._note.clear()
        self._push_skins(None, None, self._cur_full)

    def set_car(
        self,
        carid: str | None,
        force: bool = False,
        variant: str = "",
        extra_roots: tuple[str, ...] = (),
    ):
        variant = variant or ""
        extra_roots = tuple(extra_roots)
        car_changed = carid != self._carid
        variant_changed = variant != self._variant
        if car_changed:
            self._clear_beamng_part_selection()
            self._extra_roots = ()
            self._active_source = None
        elif variant_changed:
            self._extra_roots = ()
        if car_changed:
            self._clear_car_texture_state()
            self._jobs.cancel("configs")
            self._jobs.cancel("config_pictures")
            self._configs, self._config_images, self._config_rows = [], {}, {}
            self._rows_to_make, self._pictures_due, self._pictures_asked = {}, set(), set()
            self._list_waits = False
            self._configs_car = None
            self._config_entry = None
            self._pending_source = None
            self.config_list.clear()
            self.config_info.setText("")
        elif variant_changed:
            self._config_entry = None
        if not carid:
            self._clear_beamng_part_selection()
            self._carid = None
            self._variant = self._store_id = ""
            self._extra_roots = ()
            self._sources = []
            self._active_source = None
            self._invalidate_load()
            self._jobs.cancel("sources")
            self.model_combo.blockSignals(True)
            self.model_combo.clear()
            self.model_combo.blockSignals(False)
            self._update_model_label()
            self._show_model(None)
            mip_cache.clear()
            self._end_loading()
            self.status.setText(_t("model_preview.select_car", "Select a car to preview."))
            return
        if (
            carid == self._carid
            and variant == self._variant
            and extra_roots == self._extra_roots
            and not force
        ):
            return
        self._carid = carid
        self._variant = variant
        self._extra_roots = extra_roots
        self._store_id = carid + (f"__{variant}" if variant else "")
        if hasattr(self.viewport3d, "set_environment"):
            self.viewport3d.set_environment(self._env_id)

        self._invalidate_load()
        self._sources = []
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        self.model_combo.blockSignals(False)
        self._update_model_label()
        self._show_model(None)
        self._begin_loading(_t("model_preview.finding_models", "Looking for models…"))
        self.status.setText(_t("model_preview.finding_models", "Looking for models…"))
        if self._configs_mode() and self._configs_car != self._configs_key():
            self._submit_configs_job()
        self._jobs.submit(
            "sources",
            lambda: sources_job(carid, extra_roots, variant),
        )

    def _mods_folder(self, ask: bool = False) -> str:
        try:
            from core.settings import get_mods_folder_path
            folder = get_mods_folder_path() or ""
        except Exception:
            folder = ""
        if folder and os.path.isdir(folder):
            return folder
        if not ask:
            return ""
        return QFileDialog.getExistingDirectory(
            self, _t("model_preview.select_mods_folder", "Select your BeamNG mods folder"), os.path.expanduser("~")
        )

    def _exporter_gate(self) -> bool:
        return exporter_gate(self, self._carid)

    def _exporter_setup(self):
        run_exporter_dialog(self, self._carid, first_use=False)

    def _load_beamng_parts(self):
        if not self._carid:
            showinfo(
                self,
                _t("model_preview.no_vehicle_title", "No vehicle selected"),
                _t("model_preview.no_vehicle", "Load a vehicle model first."),
                COLORS,
            )
            return
        try:
            from core.model_preview.beamng_parts import placements_for, read_part_export
            from core.settings import get_mods_folder_path

            mods_folder = get_mods_folder_path()
            current_folder = (
                os.path.dirname(os.path.normpath(mods_folder)) if mods_folder else ""
            )
            export_folder = os.path.join(
                current_folder, "settings", "beamskin_studio", self._carid
            ) if current_folder else ""
            if not self._exporter_gate():
                return
            if export_folder:
                os.makedirs(export_folder, exist_ok=True)
            start_path = export_folder or current_folder
            selected_path, _ = QFileDialog.getOpenFileName(
                self,
                "Load BeamNG live-parts export",
                start_path,
                "BeamSkin Studio live-parts export (*.json)",
            )
            if not selected_path:
                return
            model_id, mesh_names, part_count, chosen = read_part_export(selected_path)
            game_placements = placements_for(mesh_names)
        except (OSError, ValueError, json.JSONDecodeError) as e:
            showwarning(
                self,
                _t("uv_exporter.parts_load_failed", "Could not load BeamNG parts"),
                _describe_error(e),
                COLORS,
            )
            return

        if model_id and model_id.casefold() != self._carid.casefold():
            if not askyesno(
                self,
                _t("uv_exporter.model_mismatch_title", "Vehicle model does not match"),
                _t("uv_exporter.model_mismatch",
                   "The export is for '{model}', but this is '{carid}'. "
                   "Try matching the mesh names anyway?",
                   model=model_id, carid=self._carid),
                COLORS,
            ):
                return

        self._beamng_mesh_names = mesh_names
        self._beamng_chosen_parts = chosen
        self._beamng_game_placements = game_placements
        self._beamng_export_path = selected_path
        self._beamng_export_model = model_id
        self._beamng_part_count = part_count
        if self._active_source is not None:
            self._start_load(self._active_source, keep_uv=True)
        else:
            self.beamng_parts_status.setText(
                f"Loaded {len(mesh_names)} mesh names; they will be matched when the model loads."
            )
            self.beamng_parts_status.setVisible(True)

    def _beamng_visible_groups(self, model: PreviewModel) -> set[str]:
        if self._beamng_mesh_names is None:
            return set()
        matched_nodes = set(match_mesh_names(
            self._beamng_mesh_names, (group.node for group in model.groups)
        ).values())
        return {
            group.name for group in model.groups
            if group.node in matched_nodes
        }

    def _apply_beamng_part_selection(self, model: PreviewModel) -> bool:
        visible = self._beamng_visible_groups(model)
        if not visible:
            self.beamng_parts_status.setText(
                f"No DAE mesh names from {os.path.basename(self._beamng_export_path)} "
                "match this model. Check the selected model."
            )
            self.beamng_parts_status.setVisible(True)
            return False
        matched_nodes = {
            group.node.casefold() for group in model.groups if group.name in visible
        }
        self._fill_list(model, visible)
        self.viewport3d.set_visible_groups(visible, refit=True)
        label = (
            f"BeamNG parts: {self._beamng_part_count} selected; "
            f"{len(matched_nodes)} mesh names matched"
        )
        if self._beamng_export_model:
            label += f" ({self._beamng_export_model})"
        self.beamng_parts_status.setText(label)
        self.beamng_parts_status.setVisible(True)
        return True

    def _clear_beamng_part_selection(self):
        self._beamng_mesh_names = None
        self._beamng_chosen_parts = None
        self._beamng_game_placements = None
        self._beamng_game_placements = None
        self._beamng_export_path = ""
        self._beamng_export_model = ""
        self._beamng_part_count = 0
        if hasattr(self, "beamng_parts_status"):
            self.beamng_parts_status.clear()
            self.beamng_parts_status.hide()

    def _clear_beamng_parts(self):
        self._clear_beamng_part_selection()
        if self._model is not None:
            visible = self._default_visible_groups(self._model)
            self._fill_list(self._model, visible)
            self.viewport3d.set_visible_groups(visible, refit=True)

    def _on_sources(self, token: int, sources, error: str):
        if not self._jobs.is_current("sources", token):
            return
        if error or sources is None:
            self._end_loading()
            self.status.setText(_t("model_preview.sources_failed", "The vehicle\u2019s model files couldn\u2019t be found. ")
                                + error)
            return
        self._sources = list(sources)
        selected_model_key = (
            self.model_combo.currentData().key
            if isinstance(self.model_combo.currentData(), PreviewSource)
            else store.get_model(self._store_id)
        )

        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        for s in self._sources:
            self.model_combo.addItem(s.label, s)
            self.model_combo.setItemData(self.model_combo.count() - 1, s.label, Qt.ToolTipRole)
        index = 0
        if selected_model_key:
            for i, s in enumerate(self._sources):
                if s.key == selected_model_key:
                    index = i
                    break
        if self._sources:
            self.model_combo.setCurrentIndex(index)
        self.model_combo.blockSignals(False)
        self.model_combo.setVisible(len(self._sources) > 1)
        self._update_model_label()
        self._apply_mode_ui()

        if not self._sources:
            self._show_model(None)
            self._end_loading()
            self.status.setText(
                _t("model_preview.no_model", "No .dae model found for this vehicle. Use Locate mod in the UV Exporter tab "
                "to point to the mod.")
            )
            return
        if self._configs_mode():
            if self._configs_car != self._configs_key():
                self._pending_source = self._sources[index]
                want = self._wanted_uv()
                prefetch_source(self._sources[index], _DEFAULT_UV_SET if want is None else want)
                return
            if self._config_entry is None:
                self._config_entry = self._initial_config()
                self._mark_active_config()
        self._start_load(self._sources[index])

    def _update_model_label(self):
        i = self.model_combo.currentIndex()
        if 0 <= i < len(self._sources):
            self.model_label.setText(self._sources[i].label)
            self.model_label.setToolTip(self._sources[i].label)
        else:
            self.model_label.setText("")
        self.model_label.setVisible(bool(self.model_label.text()) and len(self._sources) <= 1)

    def _update_texture_visibility(self):
        self.texture_empty.setVisible(not any(self._skin_files))

    def set_textures(self, skins: list[str], variant_skins: list[str] = ()):
        self._skin_files = tuple([path for path in paths if path] for paths in (skins, variant_skins))
        self._update_texture_visibility()
        self._apply_texture()

    def _on_full_res_toggled(self, checked: bool):
        store.set_option("full_res_textures", bool(checked))
        self._apply_texture()
        if self._custom_layers or self._skin_extras:
            self._submit_layers_job()
        self._submit_window_job(force=False)

    _WINDOW_FILE_KEYS = ("dds_path", "opacity_map_path", "emissive_dds_path", "roughness_map_path", "metallic_map_path",
                         "normal_map_path", "opacity_detail_map_path", "roughness_detail_map_path",
                         "metallic_detail_map_path", "inside_dds_path", "inside_opacity_map_path",
                         "inside_roughness_map_path", "inside_metallic_map_path",
                         "inside_normal_map_path")

    def set_window_layers(self, layers: list | None):
        layers = [dict(layer) for layer in (layers or []) if layer.get("apply_to_glass")]
        if layers == self._window_layers:
            return
        self._window_layers = layers
        self._submit_window_job()

    def _window_files(self) -> list[str]:
        return [layer[k] for layer in self._window_layers for k in self._WINDOW_FILE_KEYS
                if isinstance(layer.get(k), str) and layer.get(k)]

    def _submit_window_job(self, force: bool = True):
        vp = self.viewport3d
        if vp is None or not hasattr(vp, "set_window_materials"):
            return
        model = self._model
        if model is None or not self._window_layers:
            self._jobs.cancel("windows")
            self._win_busy, self._win_sig, self._win_model = False, None, None
            vp.set_window_materials(())
            self._finish_note()
            return
        full = bool(self.full_res_check.isChecked())
        sig = (id(model), repr(self._window_layers), full)
        if not force and sig == self._win_sig:
            return
        self._win_sig = sig
        self._win_busy = True
        if not self._tex_busy and not self._surface_busy:
            self._note_loading(text=_t("model_preview.note_windows", "Loading window artwork"))
        from core.model_preview.window_layers import build_window_materials
        layers, loader, cache = copy.deepcopy(self._window_layers), self._load_image, self._window_image_cache
        cap = 4096 if full else 2048
        self._jobs.submit("windows", lambda: (model, build_window_materials(
            model, layers, lambda path, red: drawn_image(path, full, loader, cap, red), cap,
            image_cache=cache)), queue="art")

    def _note_loading(self, reason: str = "load", text: str = ""):
        self._note_reason = reason
        self._note.busy(text or {"load": _t("model_preview.note_load", "Loading textures"),
                                 "update": _t("model_preview.note_update", "Updating textures"),
                                 "reload": _t("model_preview.note_reload", "Reloading textures")}[reason])

    def _finish_note(self):
        if self._tex_busy or self._surface_busy or self._win_busy or not self._note.loading:
            return
        if self._unread_skins():
            self._note.clear()
            return
        updated = self._note_reason != "load"
        self._note.done(_t("model_preview.note_updated", "Textures updated") if updated else _t("model_preview.note_loaded", "Textures loaded"), always=updated)

    def set_material_stage(self, stage: dict | None, resolve: Callable[[str], str | None] | None = None):
        self._stage = stage or None
        self._stage_resolve = resolve
        if self.viewport3d is not None:
            self.viewport3d.set_skin_groups(self._viewport_skin_group_names(self._model))
            self._push_surface_assignments()
        self._follow_stage_uv()
        self._apply_texture()

    def _skin_group_names(self, model: PreviewModel | None) -> set[str] | None:
        if not self._active_stage() or model is None or model.skin_materials is None:
            return None
        return {group.name for group in model.groups if _takes_skin(model, group)}

    def _viewport_skin_group_names(self, model: PreviewModel | None) -> set[str] | None:
        groups, variant = self._skin_group_names(model), self._variant_skin_group_names(model)
        if groups is None:
            if not variant:
                return None
            groups = {group.name for group in model.groups}
        return groups - variant

    def _variant_skin_group_names(self, model: PreviewModel | None) -> set[str]:
        if model is None or not model.variant_skin_materials:
            return set()
        return {
            group.name for group in model.groups
            if group.material.casefold() in model.variant_skin_materials and not _lacks_skin_uv(group)
        }

    def _stack_active(self) -> bool:
        if not (self._custom_layers or self._skin_extras) or not hasattr(self.viewport3d, "set_skin_template_materials"):
            return False
        from core.model_preview.skin_template import placeholder_of, template_dirs
        if self._templates_for != (self._carid, self._variant):
            return bool(template_dirs(self._carid or "", self._variant or ""))
        return any(placeholder_of(t) is not None for t in self._skin_templates.values()
                   if getattr(t, "material", None) is not None)

    def _active_stage(self) -> dict | None:
        return None if self._stack_active() else self._stage

    def set_custom_layers(self, layers: list | None, skin: dict | None = None):
        layers, skin = [dict(l) for l in (layers or []) if isinstance(l, dict)], dict(skin or {})
        sig = repr((layers, skin))
        if sig == self._layers_sig:
            return
        self._layers_sig = sig
        old_files = set(_stack_files(self._custom_layers, self._skin_extras))
        self._custom_layers, self._skin_extras = layers, skin
        files = set(_stack_files(layers, skin))
        if files - set(self._layer_images) or old_files != files:
            self._submit_layers_job()
        else:
            self._refresh_stack()
        self._show_paints()

    def _submit_layers_job(self):
        layers, skin = copy.deepcopy((self._custom_layers, self._skin_extras))
        if not (layers or skin) or not hasattr(self.viewport3d, "set_skin_template_materials"):
            self._jobs.cancel("layers")
            self._layers_busy = False
            self._layer_images, self._layer_files = {}, (None, {})
            self._refresh_stack()
            return
        from core.model_preview.layer_stack import load_stack_images
        pictures, full = self._pictures, bool(self.full_res_check.isChecked())
        cap = self._skin_cap(full)
        if self._layer_files[0] != (full, cap):
            self._layer_files = (full, cap), {}
        known = self._layer_files[1]
        self._jobs.submit("layers", lambda: ((layers, skin), load_stack_images(
            layers, lambda path, red, base: pictures.get(path, full, cap, red, base), known, skin)),
            priority=1, queue="art")
        self._layers_busy = True

    def _refresh_stack(self):
        self._push_skin_templates()
        mode = self._stack_active()
        if mode != self._stack_mode or self._tex_mode not in (None, mode):
            self._stack_mode = mode
            if self.viewport3d is not None:
                self.viewport3d.set_skin_groups(self._viewport_skin_group_names(self._model))
                self._push_surface_assignments()
            self._follow_stage_uv()
            self._material_cache = None
            self._show_paints()
            if self._tex_mode != mode:
                self._apply_texture()

    def _take_templates(self, templates: dict):
        self._skin_templates, self._templates_for = templates, (self._carid, self._variant)
        self._refresh_stack()

    def set_material_overrides(self, props: dict | None):
        props = dict(props or {})
        if props == getattr(self, "_mat_overrides", {}):
            return
        self._mat_overrides = props
        self._push_skin_templates()

    def _push_skin_templates(self):
        if hasattr(self.viewport3d, "set_skin_template_materials"):
            templates = _templates_with_overrides(self._skin_templates, getattr(self, "_mat_overrides", None) or {})
            if self._stack_active():
                from core.model_preview.layer_stack import apply_layers, apply_skin
                try:
                    templates = apply_skin(templates, self._skin_extras, self._layer_images)
                    templates = apply_layers(templates, self._custom_layers, self._layer_images)
                except Exception as e:
                    print(f"[WARNING] model preview: custom layers as stages failed: {type(e).__name__}: {e}")
            self.viewport3d.set_skin_template_materials(templates)

    def _template_uv(self):
        templates = self._skin_templates
        try:
            from core.model_preview import bng_material as bm
            from core.model_preview.skin_template import SKIN_VPATH, VARIANT_VPATH
        except ImportError:
            return None
        votes = []
        for loaded in templates.values():
            for layer in getattr(getattr(loaded, "material", None), "layers", ()):
                if layer.maps.get(bm.BASECOLOR) in (SKIN_VPATH, VARIANT_VPATH):
                    votes.append(1 if layer.uv1 & (1 << bm.BASECOLOR) else 0)
        if not votes:
            return None
        return 1 if votes.count(1) >= votes.count(0) else 0

    def _wanted_uv(self):
        stage = self._active_stage()
        if not stage:
            return self._template_uv()
        if "diffuseMapUseUV" not in stage:
            return None
        try:
            return 1 if int(stage["diffuseMapUseUV"]) else 0
        except (TypeError, ValueError):
            return None

    def _follow_stage_uv(self):
        want = self._wanted_uv()
        if want == self._stage_uv_flag:
            return
        self._stage_uv_flag = want
        if want is None or self._model is None or self._model.uv_set_count < 2:
            return
        if self.uv_combo.currentIndex() != want:
            self.uv_combo.setCurrentIndex(want)

    def _load_image(self, path: str, full: bool, data=None, opaque: bool = False):
        if getattr(self._texture_loader, "takes_data", False):
            return self._texture_loader(path, full, data, opaque)
        if data is not None:
            return None
        if self._loader_takes_full:
            return self._texture_loader(path, full)
        return self._texture_loader(path)

    _load_image.takes_data = True

    def _apply_texture(self, *_):
        self._tex_debounce.start(150 if self._loading.isHidden() else 0)

    @staticmethod
    def _skin_cache_key(path: str, full: bool):
        try:
            return (path, os.path.getmtime(path), os.path.getsize(path), full) if path else None
        except OSError:
            return path, 0, 0, full

    def _skin_cap(self, full: bool) -> int | None:
        if hasattr(self.viewport3d, "set_layered_materials") and hasattr(self.viewport3d, "_cap"):
            try:
                return int(self.viewport3d._cap(full))
            except Exception:
                pass
        return None

    def _submit_texture_job(self, reason: str = "load"):
        if (self._cur_material is None and self._cur_image is None and self._cur_variant_material is None
                and reason == "update"):
            reason = "load"
        self._tex_reason = reason
        full = self.full_res_check.isChecked()
        skins = tuple(next((path for path in paths if os.path.isfile(path)), paths[0] if paths else "")
                      for paths in self._skin_files)
        self._tex_mode = self._stack_active()
        stage = copy.deepcopy(self._stage) if self._stage and not self._tex_mode else None
        self._submitted_stamp = self._files_stamp()
        unread, self._skin_keys = self._unread_skins(), (None, None)
        known = [None, None]

        if not stage:
            self._skin_keys = tuple(self._skin_cache_key(path, full) for path in skins)
            known = [self._texture_cache.get(key) for key in self._skin_keys]
            if not any(skins) or (reason == "load" and all(
                    key in self._texture_cache for path, key in zip(skins, self._skin_keys) if path)):
                self._jobs.cancel("texture")
                self._tex_busy = False
                self._push_skins(*known, full)
                self._finish_note()
                self._applied_stamp, self._pending_stamp = self._submitted_stamp, None
                if self._unread_skins() != unread:
                    self._update_status()
                return

        resolve = self._stage_resolve or (lambda value: value)
        loader = self._load_image
        cached, pictures = self._material_cache, self._pictures
        upload_cap = self._skin_cap(full)
        self._tex_busy = True
        self._note_loading(reason)
        self.status.setText({"load": _t("model_preview.loading_textures", "Loading textures…"), "update": "Texture files changed, updating…",
                             "reload": "Reloading textures…"}.get(reason, _t("model_preview.loading_textures", "Loading textures…")))
        self._jobs.submit(
            "texture",
            lambda: texture_job(stage, resolve, skins, full, loader, cached, pictures, known, upload_cap))

    def _on_job_done(self, kind: str, token: int, result, error: str):
        if kind == "sources":
            self._on_sources(token, result, error)
            return
        if kind == "configs":
            self._on_configs(token, result, error)
            return
        if kind == "config_pictures":
            self._on_config_pictures(token, result, error)
            return
        if kind == "surfaces":
            if not self._jobs.is_current(kind, token):
                return
            if error or result is None:
                print(f"[WARNING] model preview: stock materials failed: {error or 'no result'}")
                self._stop_surface_busy()
                self._take_templates({})
                return
            model, materials, layered, templates = result
            if model is not self._model:
                self._stop_surface_busy()
                return
            self._surface_materials = materials
            self._layered_materials = layered or {}
            self._layered_loaded = bool(layered)
            if getattr(materials, "partial", False) and not hasattr(self.viewport3d, "set_layered_materials"):
                self.viewport3d.set_surface_materials({k: v for k, v in materials.items() if v is not None})
                QTimer.singleShot(0, lambda m=model: self._submit_surface_job(m) if m is self._model else None)
            else:
                self.viewport3d.set_surface_materials(materials)
            if hasattr(self.viewport3d, "set_layered_materials"):
                self.viewport3d.set_layered_materials(self._layered_materials)
            self._take_templates(templates or {})
            self._push_surface_assignments()
            self._follow_stage_uv()
            self._submit_window_job(force=False)
            self._surface_busy = False
            self._rest_timer.start()
            if not self._tex_busy and self.status.text() == _t("model_preview.loading_textures", "Loading textures…"):
                self._update_status()
            self._finish_note()
            return
        if kind == "rest":
            if self._jobs.is_current(kind, token) and result is not None:
                self._take_rest(*result)
            return
        if kind == "layers":
            if not self._jobs.is_current(kind, token):
                return
            self._layers_busy = False
            if error or result is None:
                print(f"[WARNING] model preview: custom layer maps failed: {error or 'no result'}")
                return
            drawn, images = result
            if repr(drawn) == self._layers_sig:
                self._layer_images = images
                self._refresh_stack()
            return
        if kind == "windows":
            if not self._jobs.is_current(kind, token):
                return
            self._win_busy = False
            if error or result is None:
                print(f"[WARNING] model preview: window artwork failed: {error or 'no result'}")
                self._win_sig = None
            else:
                model, panes = result
                if model is self._model and hasattr(self.viewport3d, "set_window_materials"):
                    self.viewport3d.set_window_materials(panes)
                    self._win_model = model
            self._finish_note()
            return
        if kind != "texture" or not self._jobs.is_current(kind, token):
            return
        self._tex_busy = False
        if error or result is None:
            if not (self._surface_busy or self._win_busy):
                self._note.clear()
            self.status.setText(_t("model_preview.textures_failed", "The textures couldn\u2019t be updated. ")
                                + (error or _t("model_preview.textures_unread", "None of the texture files could be read.")))
            return
        what, payload, stamp, full = result
        if what == "material":
            self._material_cache = (stamp, full, payload)
            self._texture_cache = {}
            self._push_material(payload, full)
        else:
            self._texture_cache = {key: image for key, image in zip(self._skin_keys, payload) if key is not None}
            self._push_skins(*payload, full)
        self._applied_stamp, self._pending_stamp = self._submitted_stamp, None
        verb = "updated" if self._tex_reason in ("update", "reload") else "loaded"
        unread = self._unread_skins()
        self._finish_note()
        if self._model is None:
            self.status.setText(unread or f"Textures {verb}")
            return
        self._update_status()
        if not unread:
            self.status.setText(self.status.text() + f"  ·  textures {verb}")

    def _unread_skins(self) -> str:
        return "  ·  ".join(
            f"{os.path.basename(key[0])} couldn\u2019t be {'read' if key[1] else 'found'}"
            for key in self._skin_keys if key is not None and self._texture_cache.get(key, key) is None)

    def _watched_files(self) -> list[str]:
        paths = [path for paths in self._skin_files for path in paths] + self._window_files()
        if self._stack_active():
            paths += _stack_files(self._custom_layers, self._skin_extras)
        elif self._stage:
            try:
                resolve = self._stage_resolve or (lambda value: value)
                paths += list(material_mod.stage_files(self._stage, resolve).values())
            except Exception:
                pass
        return paths

    def _files_stamp(self) -> tuple:
        out = []
        for path in sorted(set(self._watched_files())):
            try:
                st = os.stat(path)
                out.append((path, st.st_mtime_ns, st.st_size))
            except OSError:
                out.append((path, 0, 0))
        return tuple(out)

    def _poll_files(self):
        if not self.isVisible() or not self.auto_refresh_check.isChecked():
            return
        if self._tex_busy:
            return
        stamp = self._files_stamp()
        if stamp == self._applied_stamp:
            self._pending_stamp = None
            return
        if stamp != self._pending_stamp:
            self._pending_stamp = stamp
            return
        self._reload_textures(auto=True)

    def _reload_textures(self, auto: bool = False):
        self._material_cache = None
        if not auto:
            self._pictures = UserPictures(self._load_image)
            self._texture_cache = {}
            self._window_image_cache = {}
            self._layer_files = (None, {})
        if self._custom_layers or self._skin_extras:
            self._submit_layers_job()
        self._tex_debounce.stop()
        self._submit_texture_job("update" if auto else "reload")
        self._submit_window_job()

    def showEvent(self, event):
        super().showEvent(event)
        if self._cover_waits:
            self._end_loading()
        QTimer.singleShot(0, self._catch_up)

    def _catch_up(self):
        if (self.isVisible() and self.auto_refresh_check.isChecked() and not self._tex_busy
                and self._applied_stamp is not None and self._files_stamp() != self._applied_stamp):
            self._reload_textures(auto=True)

    def _invalidate_load(self):
        self._token += 1
        self._jobs.cancel("rest")
        self._rest_waiting = None

    def _wait_for_threads(self):
        self._invalidate_load()
        for worker in self.findChildren(_LoadWorker):
            worker.wait(10000)
        self._jobs.finish(10000)

    def _build_showcase_card(self, side):
        self._showcase_run = None
        self._showcase_last = None
        self.showcase_card, sc, self.h_showcase = _card(_t("model_preview.showcase", "Showcase"))

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self.snapshot_btn = QPushButton(_t("model_preview.snapshot", "📷 Snapshot"))
        self.snapshot_btn.setToolTip(_t(
            "model_preview.snapshot_tip",
            "Save a picture of the view as it is now, at the photo size below."))
        self.photo_set_btn = QPushButton(_t("model_preview.photo_set", "🖼 Photo set"))
        self.photo_set_btn.setToolTip(_t(
            "model_preview.photo_set_tip",
            "Save 9 photos around the vehicle (front, sides, rear, corners and top),\n"
            "each framed to fill the picture, in a folder of their own."))
        self.turntable_btn = QPushButton(_t("model_preview.turntable", "🔄 360°"))
        self.turntable_btn.setToolTip(_t(
            "model_preview.turntable_tip",
            "Save one full turn around the vehicle as an animation, starting from the view\n"
            "as it is now (same height and zoom)."))
        for b, slot in ((self.snapshot_btn, "snapshot"), (self.photo_set_btn, "photos"),
                        (self.turntable_btn, "turntable")):
            b.setCursor(Qt.PointingHandCursor)
            b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            b.setMinimumWidth(0)
            b.clicked.connect(lambda _=False, slot=slot: self._start_showcase(slot))
            btn_row.addWidget(b, 1)
        sc.addLayout(btn_row)

        opt_grid = QGridLayout()
        opt_grid.setHorizontalSpacing(6)
        opt_grid.setVerticalSpacing(6)
        photo_lbl = QLabel(_t("model_preview.showcase_photos", "Photos"))
        photo_lbl.setProperty("muted", True)
        self.photo_size_combo = QComboBox()
        for label, w, h in showcase_mod.PHOTO_SIZES:
            self.photo_size_combo.addItem(f"{label}  {w}×{h}", (w, h))
        self.photo_size_combo.setToolTip(_t("model_preview.photo_size_tip",
                                            "Size of the snapshot and of the photo set"))
        anim_lbl = QLabel(_t("model_preview.showcase_360", "360°"))
        anim_lbl.setProperty("muted", True)
        self.anim_size_combo = QComboBox()
        for label, w, h in showcase_mod.ANIM_SIZES:
            self.anim_size_combo.addItem(f"{w}×{h}", (w, h))
        self.anim_size_combo.setToolTip(_t("model_preview.anim_size_tip", "Size of the 360° animation"))
        self.anim_format_combo = QComboBox()
        self.anim_format_combo.addItem("GIF", "gif")
        self.anim_format_combo.addItem("WebP", "webp")
        self.anim_format_combo.setToolTip(_t(
            "model_preview.anim_format_tip",
            "GIF: plays everywhere (256 colors, larger file).\n"
            "WebP: full color and a much smaller file; Discord and browsers play it."))
        for combo in (self.photo_size_combo, self.anim_size_combo, self.anim_format_combo):
            combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            combo.setMinimumWidth(0)
        opt_grid.addWidget(photo_lbl, 0, 0)
        opt_grid.addWidget(self.photo_size_combo, 0, 1, 1, 2)
        opt_grid.addWidget(anim_lbl, 1, 0)
        opt_grid.addWidget(self.anim_size_combo, 1, 1)
        opt_grid.addWidget(self.anim_format_combo, 1, 2)
        opt_grid.setColumnStretch(1, 3)
        opt_grid.setColumnStretch(2, 2)
        sc.addLayout(opt_grid)
        for combo, option, default in ((self.photo_size_combo, "showcase_photo_size", 1),
                                       (self.anim_size_combo, "showcase_anim_size", 1),
                                       (self.anim_format_combo, "showcase_anim_format", 0)):
            try:
                idx = int(store.get_option(option, default))
            except (TypeError, ValueError):
                idx = default
            combo.setCurrentIndex(idx if 0 <= idx < combo.count() else default)
            combo.currentIndexChanged.connect(lambda i, option=option: store.set_option(option, int(i)))

        self.showcase_progress_row = QFrame()
        self.showcase_progress_row.setObjectName("mpv_field")
        self.showcase_progress_row.setAttribute(Qt.WA_StyledBackground, True)
        pcol = QVBoxLayout(self.showcase_progress_row)
        pcol.setContentsMargins(10, 6, 6, 8)
        pcol.setSpacing(6)
        ptop = QHBoxLayout()
        ptop.setContentsMargins(0, 0, 0, 0)
        ptop.setSpacing(6)
        self.showcase_status = QLabel("")
        ptop.addWidget(self.showcase_status, 1)
        self.showcase_count = QLabel("")
        self.showcase_count.setObjectName("mpv_field_value")
        ptop.addWidget(self.showcase_count)
        self.showcase_cancel_btn = QPushButton(_t("model_preview.cancel", "Cancel"))
        self.showcase_cancel_btn.setObjectName("mpv_link_btn")
        self.showcase_cancel_btn.setCursor(Qt.PointingHandCursor)
        self.showcase_cancel_btn.clicked.connect(self._cancel_showcase)
        ptop.addWidget(self.showcase_cancel_btn)
        pcol.addLayout(ptop)
        self.showcase_progress = QProgressBar()
        self.showcase_progress.setTextVisible(False)
        self.showcase_progress.setFixedHeight(6)
        pcol.addWidget(self.showcase_progress)
        self.showcase_progress_row.setVisible(False)
        sc.addWidget(self.showcase_progress_row)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.showcase_info = ElidedLabel(_t("model_preview.showcase_where",
                                            "Saved in Pictures › BeamSkin Studio › Showcase"))
        self.showcase_info.setProperty("muted", True)
        foot.addWidget(self.showcase_info, 1)
        self.showcase_open_btn = QPushButton(_t("model_preview.open_folder", "📂 Open folder"))
        self.showcase_open_btn.setToolTip(_t("model_preview.open_folder_tip",
                                             "Open the Showcase folder (with the last saved file selected)"))
        self.showcase_open_btn.setCursor(Qt.PointingHandCursor)
        self.showcase_open_btn.clicked.connect(self._open_showcase_folder)
        foot.addWidget(self.showcase_open_btn, 0, Qt.AlignVCenter)
        sc.addLayout(foot)
        side.addWidget(self.showcase_card)

    def _showcase_name(self) -> str:
        car = self._carid or "vehicle"
        try:
            from gui.state import state
            names = {**(getattr(state, "vehicle_ids", None) or {}),
                     **(getattr(state, "added_vehicles", None) or {})}
            name = names.get(car)
            car = name if isinstance(name, str) and name else car
        except Exception:
            pass
        entry = self._config_entry if self._mode == "configs" else None
        config = getattr(entry, "name", "") or ""
        return showcase_mod.safe_name(f"{car} - {config}" if config else car)

    def _start_showcase(self, kind: str):
        if self._showcase_run is not None:
            return
        vp = self.viewport3d
        if self._model is None or not hasattr(vp, "render_still"):
            notify(self.window(), _t("model_preview.showcase_no_vehicle",
                                     "Load a vehicle first, then take the pictures."), "warning")
            return
        if self._loading.isVisible() or self._surface_busy or self._tex_busy or self._win_busy:
            notify(self.window(), _t("model_preview.showcase_wait",
                                     "The vehicle is still loading. Try again when it's shown."), "info")
            return
        name = self._showcase_name()
        root = showcase_mod.output_root()
        stamp = time.strftime("%Y-%m-%d %H.%M.%S")
        photo_size = self.photo_size_combo.currentData() or (1920, 1080)
        animation = None
        own_folder = False
        if kind == "snapshot":
            folder, size = root, photo_size
            shots = showcase_mod.plan_snapshot(vp, size, folder, name)
        elif kind == "photos":
            folder, size = os.path.join(root, f"{name} {stamp}"), photo_size
            while os.path.exists(folder):
                folder += "+"
            own_folder = True
            shots = showcase_mod.plan_photo_set(vp, size, folder)
        else:
            folder, size = root, self.anim_size_combo.currentData() or (640, 360)
            fmt = self.anim_format_combo.currentData() or "gif"
            animation = os.path.join(root, f"{name} 360 {stamp}.{fmt}")
            n = 2
            while os.path.exists(animation):
                animation = os.path.join(root, f"{name} 360 {stamp} ({n}).{fmt}")
                n += 1
            shots = showcase_mod.plan_turntable(vp, size)
        if not shots:
            notify(self.window(), _t("model_preview.showcase_no_parts",
                                     "Nothing is shown to take pictures of. Show some parts first."), "warning")
            return
        model = self._model
        run = showcase_mod.ShowcaseRun(
            vp, shots, size, folder, animation=animation, own_folder=own_folder,
            still_valid=lambda: self.viewport3d is vp and self._model is model, parent=self)
        run.progress.connect(self._on_showcase_progress)
        run.finished.connect(lambda paths, folder, kind=kind: self._on_showcase_done(kind, paths, folder))
        run.failed.connect(self._on_showcase_failed)
        run.cancelled.connect(lambda: self._end_showcase())
        self._showcase_run = run
        for b in (self.snapshot_btn, self.photo_set_btn, self.turntable_btn):
            b.setEnabled(False)
        self._showcase_kind = (kind, len(shots))
        self._on_showcase_progress(0, run.total)
        self.showcase_progress_row.setVisible(True)
        print(f"[DEBUG] showcase: {kind} {size[0]}x{size[1]}, {len(shots)} renders -> {animation or folder}")
        try:
            run.start()
        except OSError as e:
            self._on_showcase_failed(f"{type(e).__name__}: {e}")

    def _on_showcase_progress(self, done: int, total: int):
        self.showcase_progress.setRange(0, max(1, total))
        self.showcase_progress.setValue(done)
        kind, renders = getattr(self, "_showcase_kind", ("", 0))
        shown = max(0, renders - (1 if kind == "photos" else 0))
        if done < renders:
            frame = max(0, done - (renders - shown))
            if kind == "turntable":
                status = _t("model_preview.showcase_rendering_frames", "Rendering frames")
            elif kind == "photos":
                status = _t("model_preview.showcase_rendering_photos", "Taking photos")
            else:
                status = _t("model_preview.showcase_rendering_snapshot", "Taking the snapshot")
            self.showcase_status.setText(status)
            self.showcase_count.setText(f"{frame} / {shown}" if shown > 1 else "")
        else:
            if kind == "turntable":
                fmt = (self.anim_format_combo.currentText() or "GIF")
                status = _t("model_preview.showcase_encoding", "Making the {format}…", format=fmt)
            else:
                status = _t("model_preview.showcase_saving", "Saving…")
            self.showcase_status.setText(status)
            self.showcase_count.setText("")

    def _end_showcase(self):
        run, self._showcase_run = self._showcase_run, None
        if run is not None:
            run.deleteLater()
        waiting, self._rest_waiting = self._rest_waiting, None
        if waiting is not None:
            self._take_rest(*waiting)
        self.showcase_progress_row.setVisible(False)
        for b in (self.snapshot_btn, self.photo_set_btn, self.turntable_btn):
            b.setEnabled(True)

    def _on_showcase_done(self, kind: str, paths: list, folder: str):
        self._end_showcase()
        name = self._showcase_name()
        if kind == "photos":
            self._showcase_last = (folder, None)
            text = _t("model_preview.showcase_photos_saved", "Saved {count} photos of \u201c{name}\u201d.",
                      count=len(paths), name=name)
        elif kind == "snapshot":
            self._showcase_last = (folder, paths[0] if paths else None)
            text = _t("model_preview.showcase_snapshot_saved", "Saved a snapshot of \u201c{name}\u201d.",
                      name=name)
        else:
            self._showcase_last = (folder, paths[0] if paths else None)
            size_mb = os.path.getsize(paths[0]) / (1024 * 1024) if paths and os.path.isfile(paths[0]) else 0.0
            text = _t("model_preview.showcase_anim_saved", "Saved the 360° animation of \u201c{name}\u201d ({size} MB).",
                      name=name, size=f"{size_mb:.1f}")
        print(f"[DEBUG] showcase: saved {len(paths)} file(s) in {folder}")
        self.showcase_info.setText(_t("model_preview.showcase_last", "Last saved: {file}",
                                      file=os.path.basename(self._showcase_last[1] or folder)))
        self.showcase_info.setToolTip(self._showcase_last[1] or folder)
        notify(self.window(), text, "success")

    def _on_showcase_failed(self, reason: str):
        self._end_showcase()
        if reason == "changed":
            text = _t("model_preview.showcase_changed",
                      "The pictures were stopped because the vehicle changed. Take them again.")
            kind = "warning"
        else:
            print(f"[ERROR] showcase: {reason}")
            from core.user_errors import unexplained
            text = unexplained(_t("model_preview.showcase_failed", "The pictures couldn't be saved."))
            kind = "error"
        notify(self.window(), text, kind)

    def _cancel_showcase(self):
        if self._showcase_run is not None:
            self._showcase_run.cancel()

    def _open_showcase_folder(self):
        folder, file = self._showcase_last or (showcase_mod.output_root(), None)
        try:
            os.makedirs(folder, exist_ok=True)
            if file and os.path.isfile(file) and os.name == "nt":
                import subprocess
                subprocess.Popen(["explorer", "/select,", os.path.normpath(file)])
            elif os.name == "nt":
                os.startfile(folder)
            else:
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices
                QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
        except OSError as e:
            print(f"[WARNING] showcase: cannot open {folder}: {type(e).__name__}: {e}")

    def _begin_loading(self, detail: str = ""):
        self._loading_hide_timer.stop()
        self._cover_waits = False
        self._loading.set_detail(detail)
        self._loading.show()
        self._loading.raise_()

    def _finish_loading(self):
        self._loading.hide()
        self.viewport3d.repaint()
        self.ready.emit()
        self._rest_timer.start()

    def _end_loading(self):
        self._cover_waits = not self.isVisible()
        if not self._cover_waits:
            self._loading_hide_timer.start(150)
            self._draw_if_complete()

    def _shows_next(self) -> bool:
        return self._loading_hide_timer.isActive() and not (
            self._surface_busy or self._tex_busy or self._win_busy or self._layers_busy
            or self._tex_debounce.isActive())

    def _draw_if_complete(self, *_):
        if self._shows_next():
            self.viewport3d.update()

    def _on_frame_drawn(self):
        if self._shows_next():
            self._loading_hide_timer.start(0)

    def _on_model_changed(self, index: int):
        if index < 0 or index >= len(self._sources) or not self._carid:
            return
        store.set_model(self._store_id, self._sources[index].key)
        self._update_model_label()
        self._start_load(self._sources[index])

    def _on_uv_changed(self, _index: int):
        if self._carid and self._active_source is not None:
            self._start_load(self._active_source, keep_uv=True)

    def _start_load(self, source: PreviewSource, keep_uv: bool = False):
        self._invalidate_load()
        self._active_source = source
        if not keep_uv:
            self.uv_combo.blockSignals(True)
            want = self._wanted_uv()
            self.uv_combo.setCurrentIndex(_DEFAULT_UV_SET if want is None else want)
            self.uv_combo.blockSignals(False)
        self._model_key = source.key
        self._show_model(None)
        config = self._config_entry if self._configs_mode() else None
        self._begin_loading(config.name if config is not None else source.label)
        self.status.setText(_t("model_preview.loading_named", "Loading {name}…", name=config.name) if config is not None else _t("model_preview.loading_model", "Loading model…"))
        chosen_parts = self._beamng_chosen_parts
        game_placements = self._beamng_game_placements
        if (
            self._beamng_export_model
            and source.carid
            and self._beamng_export_model.casefold() != source.carid.casefold()
        ):
            chosen_parts = None
            game_placements = None
        mesh_names = self._beamng_mesh_names
        if config is not None:
            chosen_parts, mesh_names, game_placements = None, None, None
        worker = _LoadWorker(
            self._token, source, self.uv_combo.currentIndex(),
            chosen_parts, mesh_names, self._variant, self,
            game_placements=game_placements, config_entry=config,
            on_materials=self._texture_head_start(source.carid))
        worker.done.connect(self._on_loaded)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    def _texture_head_start(self, carid: str):
        forget_textures()
        if not carid or not hasattr(self.viewport3d, "set_layered_materials"):
            return None
        loader, full, token = self._load_image, self._stock_full_res(), self._token
        skin_of = (self._carid or "", self._variant or "")

        def start(vfs, find):
            start_textures(
                vfs, lambda: (template_vpaths(*skin_of, vfs) if find is None else
                              texture_vpaths(find(), vfs)),
                loader, full, wanted=lambda: self._token == token)
        return start

    def _on_loaded(self, token: int, model, error: str):
        if token != self._token:
            return
        try:
            self._handle_loaded(model, error)
        except Exception as e:
            self._end_loading()
            self.status.setText(_t("model_preview.show_failed", "The preview couldn\u2019t show this model. ")
                                + _describe_error(e))
            print(f"[ERROR] model preview: {type(e).__name__}: {e}")
        self._show_configs()

    def _handle_loaded(self, model, error: str):
        if model is None:
            self._show_model(None)
            self._end_loading()
            self.status.setText(error or "The model couldn\u2019t be loaded.")
            return
        if model.uv_set_count < 2 and self.uv_combo.currentIndex() != 0:
            self.uv_combo.blockSignals(True)
            self.uv_combo.setCurrentIndex(0)
            self.uv_combo.blockSignals(False)
        self._show_model(model)
        self.uv_combo.setVisible(model.uv_set_count > 1)
        visible = self._default_visible_groups(model)
        if self._configs_mode():
            self._fill_list(model, visible)
            self.viewport3d.set_visible_groups(visible, refit=True)
            self._update_config_info(_parts_summary(model))
        elif self._beamng_mesh_names is not None:
            if not self._apply_beamng_part_selection(model):
                self._fill_list(model, visible)
                self.viewport3d.set_visible_groups(visible, refit=True)
        else:
            self._fill_list(model, visible)
            self.viewport3d.set_visible_groups(visible, refit=True)
        self._refresh_presets()
        self._log_glass(model)
        self._update_status()
        warn = f"  ·  {len(model.warnings)} warning(s)" if model.warnings else ""
        self.status.setText(self.status.text() + warn)
        self._end_loading()

    def _read_rest(self):
        if self._surface_busy or not self._loading.isHidden():
            return
        self._make_other_rows()
        model = self._model
        if model is None or model.rest is None:
            gc_pause.resume()
            return
        rest, model.rest, token = model.rest, None, self._token
        self._jobs.submit("rest", lambda: rest_job(model, rest, lambda: self._token == token),
                          queue="late")

    def _take_rest(self, model: PreviewModel, full: PreviewModel, bounds: list):
        if model is not self._model:
            return
        if self._showcase_run is not None:
            self._rest_waiting = (model, full, bounds)
            return
        _settle_uv_sets(full)
        shown, before = self._checked(), self._default_visible_groups(model)
        same = _structure(model) == _structure(full)
        full.template_skin_bases = model.template_skin_bases
        for f in dataclasses.fields(PreviewModel):
            setattr(model, f.name, getattr(full, f.name))
        self.viewport3d.refresh_model(bounds)
        if same:
            self._refresh_list(model)
        else:
            visible = (self._default_visible_groups(model) - (before - shown)) | (shown - before)
            self._push_groups(model)
            self._push_surface_assignments()
            self._fill_list(model, visible)
            self.viewport3d.set_visible_groups(visible)
            self._update_status()
        if self._configs_mode():
            self._update_config_info(_parts_summary(model))

    def _push_groups(self, model: PreviewModel | None):
        vp = self.viewport3d
        vp.set_unskinned_groups(
            {g.name for g in model.groups if _is_glass(g.name)} if model is not None else set()
        )
        vp.set_plain_groups(
            {g.name for g in model.groups if _is_plain(g.name)} if model is not None else set()
        )
        vp.set_skin_groups(self._viewport_skin_group_names(model))
        vp.set_variant_material(
            self._cur_variant_material, self._variant_skin_group_names(model),
            full_res=self._cur_full)

    def _default_visible_groups(self, model: PreviewModel) -> set[str]:
        if self._configs_mode():
            return _auto_names(model)
        selection = (
            store.get_selection(self._store_id, self._model_key, _AUTO_RULES)
            if self._store_id else None
        )
        auto = _auto_names(model)
        if selection is None:
            return auto
        saved_visible, saved_hidden = selection
        return {
            group.name for group in model.groups
            if group.name in saved_visible
            or (group.name not in saved_hidden and group.name in auto)
        }

    def _glass_summary(self, model: PreviewModel) -> str:
        glass = [g for g in model.groups if _is_glass(g.name)]
        if not glass:
            return ""
        no_uv = sum(1 for g in glass if not g.has_uv)
        fallback = sum(1 for g in glass if g.has_uv and g.uv_fallback)
        text = f"glass: {len(glass)} parts (drawn without skin)"
        if no_uv:
            text += f", {no_uv} without UVs"
        if fallback:
            text += f", {fallback} lack the selected UV set"
        return text

    def _log_glass(self, model: PreviewModel):
        shown = 0
        for g in model.groups:
            if _is_glass(g.name):
                shown += 1
                if shown > 25:
                    print("[DEBUG] model preview glass: ... (more glass parts not listed)")
                    break
                print(
                    f"[DEBUG] model preview glass: {g.name} tris={g.count // 3} "
                    f"has_uv={g.has_uv} uv_sets={g.uv_sets} fallback={g.uv_fallback} "
                    f"uv_range={tuple(round(v, 3) for v in g.uv_range)}"
                )

    def _show_model(self, model: PreviewModel | None):
        self._model = model
        if model is not None and self._carid and model.template_skin_bases is None:
            try:
                from core.uv_exporter.config_mesh import template_skin_bases
                bases = template_skin_bases(self._carid, self._variant or "")
                model.template_skin_bases = frozenset(bases) if bases else None
            except Exception as e:
                print(f"[WARNING] model preview: skin template materials: {type(e).__name__}: {e}")
        self.viewport3d.set_model(model)
        self._push_groups(model)
        self._surface_materials = {}
        self._layered_materials = {}
        self._layered_loaded = False
        self._jobs.cancel("surfaces")
        if self._surface_busy:
            self._stop_surface_busy()
        self.viewport3d.set_surface_materials({})
        if hasattr(self.viewport3d, "set_layered_materials"):
            self.viewport3d.set_layered_materials({})
        self.viewport3d.set_surface_assignments({})
        if model is not None:
            self._submit_surface_job(model)
        self._set_dirty(False)
        self.save_btn.setEnabled(model is not None)
        self._refresh_presets()
        if model is None:
            self._parts_wait = None
            self._clear_parts()

    def _part_row(self, model: PreviewModel, g, skin_groups) -> tuple:
        tris = (g.count or g.pending) // 3
        note = ""
        if not g.has_uv:
            note = "  [no UVs]"
        elif g.uv_fallback:
            note = f"  [only {g.uv_sets} UV set(s)]"
        tip = f"{g.name}\n{tris} tris"
        if g.source:
            tip += f"\nModel file: {g.source}"
        if _is_glass(g.name):
            tip += "\nGlass: drawn as plain translucent glass, the skin is not applied"
        if _is_plain(g.name):
            tip += "\nInterior: drawn plain, the skin is not applied"
        if (
            self._active_stage()
            and model.skin_materials is not None
            and skin_groups is not None
            and g.name not in skin_groups
            and not _is_glass(g.name)
            and not _is_plain(g.name)
        ):
            tip += "\nThe selected vehicle material does not accept the active skin layer"
        if not g.has_uv:
            tip += "\nNo UV data: the skin cannot be shown on this part"
        elif g.uv_fallback:
            tip += (
                f"\nThis part only has {g.uv_sets} UV set(s), so the selected UV set "
                "does not exist on it. The skin is not drawn on it (the game shows the "
                "base material there, e.g. an interior floor); it uses its stock material."
            )
        elif g.uv_range:
            u0, v0, u1, v1 = g.uv_range
            tip += f"\nUV range: U {u0:.2f}..{u1:.2f}, V {v0:.2f}..{v1:.2f}"
        return f"{g.name}  ({tris} tris){note}", tip

    def _clear_parts(self):
        self.list_widget.blockSignals(True)
        self.list_widget.clear()
        self.list_widget.blockSignals(False)

    def _fill_list(self, model: PreviewModel, visible: set[str]):
        self._parts_wait = model, {g.name for g in model.groups if g.name in visible}
        if self.parts_body.isHidden():
            self._clear_parts()
        else:
            self._show_parts()

    def _show_parts(self):
        if self._parts_wait is None:
            return
        (model, visible), self._parts_wait = self._parts_wait, None
        self.list_widget.blockSignals(True)
        self.list_widget.clear()
        skin_groups = self._skin_group_names(model)
        for g in model.groups:
            text, tip = self._part_row(model, g, skin_groups)
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, g.name)
            item.setData(_HAYSTACK_ROLE, g.name.lower())
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if g.name in visible else Qt.Unchecked)
            item.setToolTip(tip)
            self.list_widget.addItem(item)
        self.list_widget.blockSignals(False)
        self._apply_filter()

    def _refresh_list(self, model: PreviewModel):
        if self._parts_wait is not None:
            return
        self.list_widget.blockSignals(True)
        skin_groups = self._skin_group_names(model)
        for i, g in enumerate(model.groups):
            item = self.list_widget.item(i)
            if item is None:
                break
            text, tip = self._part_row(model, g, skin_groups)
            if item.text() != text:
                item.setText(text)
            if item.toolTip() != tip:
                item.setToolTip(tip)
        self.list_widget.blockSignals(False)

    def _checked(self) -> set[str]:
        if self._parts_wait is not None:
            return set(self._parts_wait[1])
        return {
            self.list_widget.item(i).data(Qt.UserRole)
            for i in range(self.list_widget.count())
            if self.list_widget.item(i).checkState() == Qt.Checked
        }

    def _on_item_changed(self, _item):
        self._push_visibility()

    def _push_visibility(self):
        self.viewport3d.set_visible_groups(self._checked())
        self._update_status()
        self._set_dirty(True)

    def _set_all(self, checked: bool):
        self.list_widget.blockSignals(True)
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            if not item.isHidden():
                item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.list_widget.blockSignals(False)
        self._push_visibility()

    def _reset_to_auto(self):
        if self._model is None or not self._carid or not self._model_key:
            return
        self._clear_beamng_part_selection()
        visible = _auto_names(self._model)
        self._fill_list(self._model, visible)
        self.viewport3d.set_visible_groups(visible, refit=True)
        self._update_status()
        self._set_dirty(True)

    def eventFilter(self, obj, event):
        if obj is getattr(self, "_viewport_host", None) and event.type() == QEvent.Resize:
            self._note.place()
        if (obj is getattr(self, "search", None) and event.type() == QEvent.KeyPress
                and event.key() == Qt.Key_Backspace
                and not self.search.text() and self._keywords):
            self._keywords.pop()
            self._refresh_keywords()
            self._apply_filter()
            return True
        return super().eventFilter(obj, event)

    def _commit_keyword(self):
        added = False
        for word in self.search.text().lower().split():
            if word not in self._keywords:
                self._keywords.append(word)
                added = True
        self.search.clear()
        if added:
            self._refresh_keywords()
            self._apply_filter()

    def _on_keyword_link(self, link: str):
        if link == "clear":
            self._keywords.clear()
        elif link.startswith("rm:"):
            word = link[3:]
            if word in self._keywords:
                self._keywords.remove(word)
        self._refresh_keywords()
        self._apply_filter()

    def _refresh_keywords(self):
        if not self._keywords:
            self.keyword_label.setVisible(False)
            self.keyword_label.setHtml("")
            return
        from html import escape
        accent = COLORS.get("accent", "#4a9eff")
        chips = "  ".join(
            f'<a href="rm:{escape(w, quote=True)}" style="color:{accent}; text-decoration:none;">'
            f'[{escape(w)} ✕]</a>' for w in self._keywords)
        clear = (f'  <a href="clear" style="color:{COLORS.get("text_secondary", "#a0a0a8")};">clear all</a>'
                 if len(self._keywords) > 1 else "")
        self.keyword_label.setHtml(chips + clear)
        self.keyword_label.setVisible(True)

    def _apply_filter(self, *_):
        terms = list(self._keywords) + self.search.text().lower().split()
        total = self.list_widget.count()
        shown = 0
        for i in range(total):
            item = self.list_widget.item(i)
            hay = item.data(_HAYSTACK_ROLE) or (item.data(Qt.UserRole) or "").lower()
            hide = bool(terms) and not all(t in hay for t in terms)
            item.setHidden(hide)
            shown += 0 if hide else 1
        if terms:
            self.match_label.setText(
                f"{shown} of {total} parts match. All / None only affect these."
                if shown else "No parts match."
            )
        else:
            self.match_label.setText("")
        self.match_label.setVisible(bool(terms))

    def _update_status(self):
        if self._model is None:
            return
        checked = self._checked()
        tris = sum(g.count for g in self._model.groups if g.name in checked) // 3
        text = f"{len(checked)} of {len(self._model.groups)} parts shown, {tris} tris"
        glass = self._glass_summary(self._model)
        if glass:
            text += f"  ·  {glass}"
        n_plain = sum(1 for g in self._model.groups if g.name in checked and _is_plain(g.name))
        if n_plain:
            text += f"  ·  interior: {n_plain} parts (drawn without skin)"
        unread = self._unread_skins()
        if unread:
            text = f"{unread}  ·  {text}"
        if self._gl_error:
            text = f"[3D error: {self._gl_error}]  " + text
        summary = self._model.assembly_summary
        self.status.setToolTip(summary)
        if summary:
            text += "\n" + summary
        self.status.setText(text)

    def _set_dirty(self, dirty: bool):
        self._dirty = bool(dirty)
        self.save_btn.setText("Save selection  ●" if self._dirty else _t("model_preview.save_selection", "Save selection"))

    def _save_selection(self):
        if self._model is None or not self._carid or not self._model_key:
            return
        visible = self._checked()
        hidden = [g.name for g in self._model.groups if g.name not in visible]
        store.set_selection(self._store_id, self._model_key, sorted(visible), hidden, _AUTO_RULES)
        self._set_dirty(False)
        self._update_status()
        self.status.setText(self.status.text() + "  ·  selection saved")


    def _preset_ready(self) -> bool:
        return self._model is not None and bool(self._store_id) and bool(self._model_key)

    def _refresh_presets(self, select: str | None = None):
        keep = select if select is not None else self.preset_combo.currentText()
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        if self._preset_ready():
            for name in store.list_presets(self._store_id, self._model_key):
                self.preset_combo.addItem(name)
            i = self.preset_combo.findText(keep) if keep else -1
            if i >= 0:
                self.preset_combo.setCurrentIndex(i)
        self.preset_combo.blockSignals(False)
        self._update_preset_buttons()

    def _update_preset_buttons(self, *_):
        ready = self._preset_ready()
        has = self.preset_combo.count() > 0
        self.preset_combo.setEnabled(ready and has)
        self.preset_load_btn.setEnabled(ready and has)
        self.preset_del_btn.setEnabled(ready and has)
        self.preset_save_btn.setEnabled(ready)
        self.preset_combo.setPlaceholderText(_t("model_preview.no_presets", "No presets yet") if ready else "")

    def _save_preset(self):
        if not self._preset_ready():
            return
        existing = store.list_presets(self._store_id, self._model_key)
        dlg = _PresetNameDialog(self.window(), existing, self.preset_combo.currentText())
        if dlg.exec() != QDialog.Accepted:
            return
        name = dlg.name()
        if not name:
            return
        match = next((n for n in existing if n.lower() == name.lower()), None)
        if match is not None:
            if not _confirm(self.window(), "Replace preset", f"Replace \"{match}\"?",
                            "A preset with this name already exists for this model. "
                            "Its saved part selection will be overwritten.", "Replace"):
                return
            name = match
        visible = self._checked()
        hidden = [g.name for g in self._model.groups if g.name not in visible]
        if store.set_preset(self._store_id, self._model_key, name, sorted(visible), hidden):
            self._refresh_presets(select=name)
            self.status.setText(self.status.text() + f"  ·  preset \"{name}\" saved")
        else:
            self.status.setText("Could not save the preset (see the console for details).")

    def _load_preset(self):
        if not self._preset_ready():
            return
        name = self.preset_combo.currentText()
        preset = store.get_preset(self._store_id, self._model_key, name) if name else None
        if preset is None:
            return
        saved_visible, saved_hidden = preset
        auto = _auto_names(self._model)
        visible = set()
        for g in self._model.groups:
            if g.name in saved_visible:
                visible.add(g.name)
            elif g.name not in saved_hidden and g.name in auto:
                visible.add(g.name)
        self._fill_list(self._model, visible)
        self.viewport3d.set_visible_groups(visible, refit=True)
        self._update_status()
        self._set_dirty(True)
        self.status.setText(self.status.text() + f"  ·  preset \"{name}\" loaded")

    def _delete_preset(self):
        if not self._preset_ready():
            return
        name = self.preset_combo.currentText()
        if not name:
            return
        if not _confirm(self.window(), "Delete preset", f"Delete \"{name}\"?",
                        "This removes the saved part selection. It cannot be undone.",
                        _t("model_preview.preset_delete", "Delete"), danger=True):
            return
        store.delete_preset(self._store_id, self._model_key, name)
        self._refresh_presets()


def _find_host() -> QWidget | None:
    wins = [w for w in QApplication.topLevelWidgets() if isinstance(w, QMainWindow) and w.isVisible()]
    if not wins:
        return None
    active = QApplication.activeWindow()
    return active if active in wins else wins[0]


class _OpeningPopup(QWidget):

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent, Qt.Tool | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("mpv_opening")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 22, 28, 22)
        lay.setSpacing(12)
        self.title = QLabel(_t("model_preview.loading_preview", "Loading 3D preview…"))
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setFont(font(13, "bold"))
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        lay.addWidget(self.title)
        lay.addWidget(self.bar)
        self.setFixedSize(300, 100)
        c = COLORS
        self.setStyleSheet(f"""
            QWidget#mpv_opening {{
                background:{c.get('card_bg', '#26262c')};
                border:1px solid {c.get('border', '#3a3a42')}; border-radius:10px;
            }}
            QLabel {{ color:{c.get('text', '#ffffff')}; background:transparent; }}
            QProgressBar {{ background:{c.get('app_bg', '#18181c')}; border:none; border-radius:4px; }}
            QProgressBar::chunk {{ background:{c.get('accent', '#4a9eff')}; border-radius:4px; }}
        """)

    def popup_over(self, host: QWidget | None):
        if host is not None:
            center = host.frameGeometry().center()
        else:
            screen = QApplication.primaryScreen()
            center = screen.availableGeometry().center() if screen is not None else self.rect().center()
        self.move(center.x() - self.width() // 2, center.y() - self.height() // 2)
        self.show()


class ModelPreviewWindow(QWidget):
    closed = Signal()

    DEFAULT_SIZE = (1100, 760)
    _GEOMETRY_OPTION = "window_geometry_v2"

    def __init__(self, texture_loader: Callable[[str], QImage | None], parent: QWidget | None = None):
        host = parent or _find_host()
        host = host.window() if host is not None else None
        super().__init__(None, Qt.Window | Qt.WindowTitleHint | Qt.CustomizeWindowHint
                         | Qt.WindowMinimizeButtonHint)
        self._host = host
        self._minimised_with_host = False
        if host is not None and not host.windowIcon().isNull():
            self.setWindowIcon(host.windowIcon())
        self._geometry_restored = False
        self.setObjectName("modelPreviewWindow")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.resize(*self.DEFAULT_SIZE)
        if host is not None:
            host.installEventFilter(self)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        bar = QFrame()
        bar.setObjectName("mpv_topbar")
        bar.setAttribute(Qt.WA_StyledBackground, True)
        bar.setFixedHeight(54)
        header = QHBoxLayout(bar)
        header.setContentsMargins(16, 0, 12, 0)
        header.setSpacing(10)
        marker = QFrame()
        marker.setObjectName("mpv_top_marker")
        marker.setFixedSize(4, 20)
        header.addWidget(marker)
        self._title = QLabel("3D PREVIEW")
        self._title.setObjectName("mpv_top_title")
        self._title.setFont(font(13, "bold"))
        header.addWidget(self._title)
        self._subtitle = QLabel("")
        self._subtitle.setObjectName("mpv_top_sub")
        header.addWidget(self._subtitle)
        header.addStretch(1)
        self.close_btn = QPushButton("✕  " + _t("model_preview.btn_close", "Close"))
        self.close_btn.setObjectName("mpv_close")
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.setFixedHeight(34)
        self.close_btn.setMinimumWidth(100)
        self.close_btn.setToolTip("Close the 3D preview  (Esc)")
        self.close_btn.clicked.connect(self.close_preview)
        header.addWidget(self.close_btn)
        lay.addWidget(bar)

        body = QVBoxLayout()
        body.setContentsMargins(12, 12, 12, 12)
        body.setSpacing(0)
        lay.addLayout(body, 1)

        self.panel = ModelPreviewPanel(texture_loader)
        body.addWidget(self.panel, 1)

        self._awaiting = False
        self._popup: _OpeningPopup | None = None
        self._reveal_timer = QTimer(self)
        self._reveal_timer.setSingleShot(True)
        self._reveal_timer.timeout.connect(self._reveal)
        self.panel.ready.connect(self._reveal)

        esc = QShortcut(QKeySequence(Qt.Key_Escape), self)
        esc.setContext(Qt.WidgetWithChildrenShortcut)
        esc.activated.connect(self.close_preview)

        c = COLORS
        self.setStyleSheet(f"""
            QWidget#modelPreviewWindow {{ background:{c.get('app_bg', '#18181c')}; }}
            QFrame#mpv_topbar {{
                background:{c.get('topbar_bg', '#181818')}; border:none;
                border-bottom:1px solid {c.get('border', '#3a3a42')};
            }}
            QFrame#mpv_top_marker {{ background:{c.get('accent', '#ff6600')}; border:none; border-radius:2px; }}
            QLabel {{ color:{c.get('text', '#ffffff')}; background:transparent; }}
            QLabel#mpv_top_sub {{ color:{c.get('text_secondary', '#999999')}; font-size:13px; }}
            QPushButton#mpv_close {{
                background:transparent; color:{c.get('text_secondary', '#999999')};
                border:1px solid {c.get('border', '#3a3a42')}; border-radius:8px; padding:0 14px;
                font-weight:bold;
            }}
            QPushButton#mpv_close:hover {{
                background:{c.get('error', '#e74c3c')}; color:#ffffff; border-color:{c.get('error', '#e74c3c')};
            }}
        """)
        self.setWindowTitle(_t("model_preview.window_title", "3D Preview"))

    def show(self):
        if not self.isVisible():
            self._begin_open()
        super().show()

    def _begin_open(self):
        self._awaiting = True
        self.setWindowOpacity(0.0)
        self._set_click_through(True)
        if self._popup is None:
            self._popup = _OpeningPopup(self._host)
        self._popup.popup_over(self._host)
        self._reveal_timer.start(20000)

    def _set_click_through(self, on: bool):
        try:
            self.winId()
            handle = self.windowHandle()
            if handle is not None:
                handle.setFlag(Qt.WindowTransparentForInput, on)
        except Exception as e:
            print(f"[WARNING] model preview: click-through flag failed: {type(e).__name__}: {e}")

    def _reveal(self):
        if not self._awaiting:
            return
        self._awaiting = False
        self._reveal_timer.stop()
        if self._popup is not None:
            self._popup.hide()
        self._set_click_through(False)
        self.setWindowOpacity(1.0)
        self.raise_()
        self.activateWindow()

    def _cancel_open(self):
        if self._awaiting:
            self._awaiting = False
            self._reveal_timer.stop()
            self._set_click_through(False)
            self.setWindowOpacity(1.0)
        if self._popup is not None:
            self._popup.hide()

    def setWindowTitle(self, title: str):
        super().setWindowTitle(title)
        head, sep, rest = title.partition(" - ")
        self._title.setText(head.upper())
        self._subtitle.setText(_car_display_name(rest) if sep else "")

    def _restore_geometry(self):
        self._geometry_restored = True
        restored = False
        try:
            from PySide6.QtCore import QByteArray
            hexdata = store.get_option(self._GEOMETRY_OPTION, "")
            if isinstance(hexdata, str) and hexdata:
                restored = bool(self.restoreGeometry(QByteArray.fromHex(hexdata.encode("ascii"))))
        except Exception as e:
            print(f"[WARNING] model preview: could not restore window geometry: {type(e).__name__}: {e}")
        if not restored and self._host is not None:
            screen = self._host.screen() or QApplication.primaryScreen()
            size = QSize(*self.DEFAULT_SIZE)
            host_geo = self._host.frameGeometry()
            if screen is not None:
                avail = screen.availableGeometry()
                size = QSize(max(760, min(int(avail.width() * 0.52), 1200)),
                             max(560, min(int(avail.height() * 0.72), 860)))
                size = size.boundedTo(avail.size() - QSize(40, 80))
            self.resize(size)
            x = host_geo.right() - size.width() - 24
            y = host_geo.top() + 90
            if screen is not None:
                avail = screen.availableGeometry()
                x = max(avail.left(), min(x, avail.right() - size.width() - 20))
                y = max(avail.top(), min(y, avail.bottom() - size.height() - 40))
            self.move(x, y)

    def _store_geometry(self):
        try:
            store.set_option(self._GEOMETRY_OPTION, bytes(self.saveGeometry().toHex()).decode("ascii"))
        except Exception as e:
            print(f"[WARNING] model preview: could not save window geometry: {type(e).__name__}: {e}")

    def close_preview(self):
        self._cancel_open()
        self._store_geometry()
        self.hide()
        self.closed.emit()

    def closeEvent(self, event):
        event.ignore()
        self.close_preview()

    def prepare_quit(self):
        if self.isVisible():
            self.close_preview()

    def eventFilter(self, obj, event):
        if obj is self._host:
            if event.type() == QEvent.Close and self.isVisible():
                self.close_preview()
            elif event.type() == QEvent.WindowStateChange:
                if self._host.isMinimized():
                    if self.isVisible() and not self.isMinimized():
                        self._minimised_with_host = True
                        self.showMinimized()
                elif self._minimised_with_host:
                    self._minimised_with_host = False
                    if self.isVisible() and self.isMinimized():
                        self.showNormal()
        return super().eventFilter(obj, event)

    def showEvent(self, event):
        if not self._geometry_restored:
            self._restore_geometry()
        self.raise_()
        self.setFocus()
        super().showEvent(event)
