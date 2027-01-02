
from __future__ import annotations

import json
import os
import zipfile
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from gui.theme import COLORS
from gui.state import state
from gui.confirmation_dialog import ask_choice, askyesno, showerror, showinfo, showwarning
from gui.components.exporter_mod_dialog import exporter_gate, run_exporter_dialog
from gui.components.panel_kit import ConfigRow, StatusLabel, WrapLabel, card, panel_stylesheet, segmented
from gui.components.uv_exporter_widgets import (
    ColorPickerButton,
    GroupListWidget,
    make_labeled_row,
)
from core.model_preview import store as preview_store
from core.model_preview.preview_jobs import PreviewJobs
from core.uv_exporter.auto_select import auto_select_groups
from core.skin_shape import has_own_texture, shape_of_layout, shape_of_skins, template_uv_set, texture_bases
from core.uv_exporter.config_mesh import (
    load_config_model,
    preview_to_uvmesh,
    selection_key,
    skin_group_names,
)
from core.uv_exporter.car_models import (
    CarModelSource,
    find_car_dae_sources,
    materialize,
    resolve_path,
)
from core.uv_exporter import mod_locations
from core.uv_exporter.mod_locations import ModDaeSource
from core.uv_exporter.dae_parser import parse_dae
from core.uv_exporter.mesh_data import MeshParseError, UVMesh
from core.uv_exporter.rasterizer import RenderOptions, render_uv_template, save_render
from core.uv_exporter.selection_store import (
    clear_selection,
    load_selection,
    save_selection,
)

try:
    from core.localization import t
except ImportError as _exc:
    print(f"[DEBUG] uv_exporter: localization import failed ({_exc}), using fallback")

    def t(key, default=None, **kw):
        text = default if default is not None else key
        try:
            return text.format(**kw)
        except Exception:
            return text

RESOLUTION_PRESETS = [512, 1024, 2048, 4096, 8192, 16384]
_PREVIEW_PADDING = 24


def _t(key: str, default: str, **kw) -> str:
    try:
        text = t(key, default=default, **kw)
    except Exception:
        text = ""
    if not text or text == key:
        text = default
    if kw:
        try:
            return text.format(**kw)
        except Exception:
            pass
    return text


@dataclass
class VariantDaeSource:
    label: str
    carid: str
    vpath: str
    vfs: object

    def materialize(self) -> str:
        return self.vfs.extract(self.vpath)


def _variant_sources(carid: str, variant: str) -> list[VariantDaeSource]:
    if not carid or not variant:
        return []
    try:
        from core.model_preview.dae_search import find_variant_daes
        from core.model_preview.sources import _material_vfs

        vfs = _material_vfs(carid, ())
        title = variant.replace("_", " ").title()
        return [
            VariantDaeSource(f"{os.path.basename(vpath)}  ({title} variant body)", carid, vpath, vfs)
            for vpath in find_variant_daes(vfs, carid, variant)
        ]
    except Exception as e:
        print(f"[WARNING] uv_exporter: variant body lookup failed: {type(e).__name__}: {e}")
        return []


class LoadWorker(QThread):
    finished_ok = Signal(int, object)
    failed = Signal(int, str)

    def __init__(self, token: int, source: CarModelSource | str, uv_channel: str | None):
        super().__init__()
        self.token = token
        self.source = source
        self.uv_channel = uv_channel

    def run(self):
        try:
            if isinstance(self.source, CarModelSource):
                path = materialize(self.source)
            else:
                path = self.source
            mesh = parse_dae(path, uv_set=self.uv_channel)
            self.finished_ok.emit(self.token, mesh)
        except MeshParseError as e:
            self.failed.emit(self.token, str(e))
        except (OSError, zipfile.BadZipFile, KeyError) as e:
            self.failed.emit(self.token, _t("uv_exporter.read_error", "Could not read the model file: {error}", error=e))
        except Exception as e:
            self.failed.emit(self.token, _t("uv_exporter.unexpected_error", "Unexpected error: {error}", error=e))


class RenderWorker(QThread):
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, mesh: UVMesh, opts: RenderOptions, out_path: str):
        super().__init__()
        self.mesh = mesh
        self.opts = opts
        self.out_path = out_path

    def run(self):
        try:
            img = render_uv_template(self.mesh, self.opts)
            if not save_render(img, self.out_path):
                self.failed.emit(_t("uv_exporter.save_png_failed", "Failed to save PNG to {path}", path=self.out_path))
                return
            self.finished_ok.emit(self.out_path)
        except Exception as e:
            self.failed.emit(_t("uv_exporter.render_failed", "Render failed: {error}", error=e))


class DropZone(QFrame):
    fileDropped = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("uvx_drop")
        self.setAcceptDrops(True)
        self.setMinimumHeight(90)
        self._hover = False
        lay = QVBoxLayout(self)
        self.label = QLabel("")
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setWordWrap(True)
        lay.addWidget(self.label)
        self.apply_theme()

    def apply_theme(self):
        border = COLORS["accent"] if self._hover else COLORS["border"]
        self.setStyleSheet(
            f"#uvx_drop {{ border:2px dashed {border}; border-radius:10px; "
            f"background:{COLORS['frame_bg']}; }}"
        )
        self.label.setStyleSheet(
            f"color:{COLORS['text_secondary']};font-size:12px;background:transparent;border:none;"
        )
        self.label.setText(
            _t("uv_exporter.drop_hint", "Drop a .dae file here\nor click to browse")
        )

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            path = event.mimeData().urls()[0].toLocalFile()
            if path.lower().endswith(".dae"):
                self._hover = True
                self.apply_theme()
                event.acceptProposedAction()
                return
        event.ignore()

    def dragLeaveEvent(self, _event):
        self._hover = False
        self.apply_theme()

    def dropEvent(self, event: QDropEvent):
        self._hover = False
        self.apply_theme()
        self.fileDropped.emit(event.mimeData().urls()[0].toLocalFile())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            path, _ = QFileDialog.getOpenFileName(
                self, _t("uv_exporter.open_collada", "Open COLLADA model"), "", "COLLADA (*.dae);;All files (*)"
            )
            if path:
                self.fileDropped.emit(path)


class UVExporterTab(QWidget):
    def __init__(self, parent: QWidget | None = None, **_):
        super().__init__(parent)
        self.setObjectName("uvx_root")
        self._row_labels: list[tuple] = []

        self.current_mesh: UVMesh | None = None
        self.current_path: str | None = None
        self._current_source: CarModelSource | ModDaeSource | str | None = None
        self._carid: str | None = None
        self._variant = ""
        self._sources: list[CarModelSource | ModDaeSource] = []
        self._load_token = 0
        self._reloading_for_channel_switch = False
        self._workers: set[QThread] = set()
        self._render_worker: RenderWorker | None = None
        self._saving_model = False

        self._mode = preview_store.get_option("uv_exporter_mode", "configs")
        if self._mode not in ("configs", "legacy"):
            self._mode = "configs"
        self._configs: list = []
        self._config_images: dict = {}
        self._configs_car: tuple | None = None
        self._config_entry = None
        self._config_rows: dict = {}
        self._config_model = None
        self._config_skin: set[str] = set()
        self._config_summary = ""
        self._shape: float | None = None
        self._shape_set_for: tuple | None = None
        self._jobs = PreviewJobs(self)
        self._jobs.finished.connect(self._on_job_done)

        self._build_ui()
        self._apply_theme()
        self._update_resolution_hint()

    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(0)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(12)
        root.addWidget(splitter)

        view_card = QFrame()
        view_card.setObjectName("mpv_view_card")
        vl = QVBoxLayout(view_card)
        vl.setContentsMargins(1, 1, 1, 0)
        vl.setSpacing(0)

        self.preview_scroll = QScrollArea()
        self.preview_scroll.setObjectName("uvx_preview")
        self.preview_scroll.setWidgetResizable(True)
        self.preview_scroll.setFrameShape(QFrame.NoFrame)
        self.preview_label = QLabel("")
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.preview_label.setWordWrap(True)
        self.preview_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.preview_label.setMinimumSize(1, 1)
        self.preview_scroll.setWidget(self.preview_label)
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(120)
        self._preview_timer.timeout.connect(self._refresh_preview)
        self.preview_scroll.viewport().installEventFilter(self)
        vl.addWidget(self.preview_scroll, 1)

        self.applying_overlay = QLabel("", self.preview_scroll.viewport())
        self.applying_overlay.setAlignment(Qt.AlignCenter)
        self.applying_overlay.setWordWrap(True)
        self.applying_overlay.setFixedWidth(240)
        self.applying_overlay.hide()

        self.warnings_box = QTextEdit()
        self.warnings_box.setObjectName("uvx_warnings")
        self.warnings_box.setReadOnly(True)
        self.warnings_box.setMaximumHeight(80)
        self.warnings_box.hide()
        vl.addWidget(self.warnings_box)

        self.load_progress = QProgressBar()
        self.load_progress.setRange(0, 0)
        self.load_progress.setTextVisible(False)
        self.load_progress.setFixedHeight(3)
        self.load_progress.hide()
        vl.addWidget(self.load_progress)

        status_bar = QFrame()
        status_bar.setObjectName("mpv_status_bar")
        status_bar.setFixedHeight(30)
        sb = QHBoxLayout(status_bar)
        sb.setContentsMargins(12, 0, 12, 0)
        sb.setSpacing(12)
        self.status_label = StatusLabel("")
        self.status_label.setProperty("muted", True)
        sb.addWidget(self.status_label, 1)
        self.preview_note = QLabel("")
        self.preview_note.setProperty("muted", True)
        sb.addWidget(self.preview_note)
        vl.addWidget(status_bar)
        splitter.addWidget(view_card)

        side_panel = QWidget()
        side_panel.setObjectName("uvx_side")
        side_panel.setMinimumWidth(360)
        side_panel.setMaximumWidth(460)
        sp = QVBoxLayout(side_panel)
        sp.setContentsMargins(0, 0, 0, 0)
        sp.setSpacing(10)

        self.car_label = WrapLabel("")
        self.car_label.setProperty("carlabel", True)
        self.car_label.hide()
        sp.addWidget(self.car_label)

        mode_track, self._mode_group, (self.mode_configs_btn, self.mode_legacy_btn) = segmented(
            ["", ""], height=34)
        (self.mode_configs_btn if self._mode == "configs" else self.mode_legacy_btn).setChecked(True)
        self._mode_group.idClicked.connect(self._on_mode_clicked)
        sp.addWidget(mode_track)

        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.NoFrame)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        left_panel = QWidget()
        left_panel.setObjectName("uvx_side")
        left = QVBoxLayout(left_panel)
        left.setContentsMargins(0, 0, 8, 0)
        left.setSpacing(10)
        left_scroll.setWidget(left_panel)
        sp.addWidget(left_scroll, 1)

        self.config_card, cfg, self.h_configs = card("")
        self.config_reload_btn = QPushButton("⟳")
        self.config_reload_btn.setObjectName("mpv_icon_btn")
        self.config_reload_btn.setCursor(Qt.PointingHandCursor)
        self.config_reload_btn.setFixedSize(26, 22)
        self.config_reload_btn.clicked.connect(lambda: self._submit_configs_job(force=True))
        self.config_card.header_row.addWidget(self.config_reload_btn)
        self.config_search = QLineEdit()
        self.config_search.setClearButtonEnabled(True)
        self.config_search.textChanged.connect(lambda _x: self._filter_configs())
        cfg.addWidget(self.config_search)
        filt_track, self._origin_group, self._origin_btns = segmented(["", "", "", ""], height=28, small=True)
        self._origin_btns[0].setChecked(True)
        self._origin_group.idClicked.connect(lambda _i: self._filter_configs())
        cfg.addWidget(filt_track)
        self.config_list = QListWidget()
        self.config_list.setObjectName("mpv_config_list")
        self.config_list.setMinimumHeight(240)
        self.config_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.config_list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.config_list.setSpacing(2)
        self.config_list.setSelectionMode(QListWidget.SingleSelection)
        self.config_list.itemClicked.connect(self._on_config_clicked)
        self.config_list.itemActivated.connect(self._on_config_clicked)
        cfg.addWidget(self.config_list, 1)
        self.config_info = WrapLabel("")
        self.config_info.setProperty("muted", True)
        cfg.addWidget(self.config_info)
        left.addWidget(self.config_card)

        self.model_card, mdl, self.h_model = card("")
        self.model_combo = QComboBox()
        self.model_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.model_combo.setMinimumContentsLength(8)
        self.model_combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.model_combo.setMinimumWidth(0)
        self.model_combo.currentIndexChanged.connect(self._on_model_combo_changed)
        self.model_combo.hide()
        mdl.addWidget(self.model_combo)
        self.drop_zone = DropZone()
        self.drop_zone.fileDropped.connect(self._on_file_chosen)
        mdl.addWidget(self.drop_zone)
        self.locate_mod_btn = QPushButton("")
        self.locate_mod_btn.setCursor(Qt.PointingHandCursor)
        self.locate_mod_btn.clicked.connect(self._on_locate_mod_clicked)
        self.locate_mod_btn.hide()
        mdl.addWidget(self.locate_mod_btn)
        self.file_label = WrapLabel("")
        self.file_label.setProperty("muted", True)
        mdl.addWidget(self.file_label)
        left.addWidget(self.model_card)

        self.groups_card, grp, self.h_groups = card("")
        self.uv_channel_row = QWidget()
        self.uv_channel_row.setObjectName("uvx_channel_row")
        self.uv_channel_row.setStyleSheet("QWidget#uvx_channel_row { background:transparent; }")
        ucr = QHBoxLayout(self.uv_channel_row)
        ucr.setContentsMargins(0, 0, 0, 0)
        self.uv_channel_combo = QComboBox()
        self.uv_channel_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        channel_row = self._labeled("uv_exporter.uv_channel", "UV channel", self.uv_channel_combo)
        tail = channel_row.itemAt(channel_row.count() - 1)
        if tail is not None and tail.spacerItem() is not None:
            channel_row.takeAt(channel_row.count() - 1)
        channel_row.setStretch(1, 1)
        ucr.addLayout(channel_row)
        self.uv_channel_row.setVisible(False)
        grp.addWidget(self.uv_channel_row)

        self.group_list = GroupListWidget()
        self.group_list.title_label.hide()
        for b in (self.group_list.select_all_btn, self.group_list.select_none_btn,
                  self.group_list.select_only_shown_btn, self.group_list.auto_select_btn):
            b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            b.setMinimumWidth(0)
            b.setCursor(Qt.PointingHandCursor)
        self.group_list.setMinimumHeight(180)
        self.group_list.selectionChanged.connect(self._update_export_enabled)
        self.group_list.auto_select_btn.clicked.connect(self._on_auto_select_clicked)
        grp.addWidget(self.group_list)

        self.parts_tools = QWidget()
        pt = QVBoxLayout(self.parts_tools)
        pt.setContentsMargins(0, 0, 0, 0)
        pt.setSpacing(6)
        self.load_beamng_parts_btn = QPushButton("")
        self.load_beamng_parts_btn.setEnabled(False)
        self.load_beamng_parts_btn.clicked.connect(self._on_load_beamng_parts_clicked)
        self.exporter_setup_btn = QPushButton("")
        self.exporter_setup_btn.clicked.connect(self._on_exporter_setup_clicked)
        for b in (self.load_beamng_parts_btn, self.exporter_setup_btn):
            b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            b.setMinimumWidth(0)
            b.setCursor(Qt.PointingHandCursor)
            pt.addWidget(b)
        grp.addWidget(self.parts_tools)

        sel_row = QHBoxLayout()
        sel_row.setSpacing(6)
        self.save_selection_btn = QPushButton("")
        self.save_selection_btn.setEnabled(False)
        self.save_selection_btn.setCursor(Qt.PointingHandCursor)
        self.save_selection_btn.clicked.connect(self._on_save_selection_clicked)
        sel_row.addWidget(self.save_selection_btn, 1)
        self.clear_selection_btn = QPushButton("")
        self.clear_selection_btn.setObjectName("mpv_danger_ghost")
        self.clear_selection_btn.setFixedWidth(72)
        self.clear_selection_btn.setEnabled(False)
        self.clear_selection_btn.setCursor(Qt.PointingHandCursor)
        self.clear_selection_btn.clicked.connect(self._on_clear_selection_clicked)
        sel_row.addWidget(self.clear_selection_btn)
        grp.addLayout(sel_row)

        self.selection_status_label = QLabel("")
        self.selection_status_label.setWordWrap(True)
        self.selection_status_label.setProperty("ok", True)
        self.selection_status_label.hide()
        grp.addWidget(self.selection_status_label)
        left.addWidget(self.groups_card)

        self.options_card, ol, self.h_options = card("")
        self.width_combo = QComboBox()
        self.height_combo = QComboBox()
        for combo in (self.width_combo, self.height_combo):
            for r in RESOLUTION_PRESETS:
                combo.addItem(str(r), r)
            combo.setCurrentIndex(RESOLUTION_PRESETS.index(4096))
            combo.currentIndexChanged.connect(self._update_resolution_hint)
        res_row = QHBoxLayout()
        res_row.setSpacing(6)
        self.resolution_label = QLabel("")
        self.resolution_label.setMinimumWidth(110)
        res_row.addWidget(self.resolution_label)
        res_row.addWidget(self.width_combo, 1)
        times = QLabel("×")
        times.setProperty("muted", True)
        res_row.addWidget(times)
        res_row.addWidget(self.height_combo, 1)
        ol.addLayout(res_row)

        self.resolution_hint = QLabel("")
        self.resolution_hint.setProperty("muted", True)
        self.resolution_hint.setWordWrap(True)
        ol.addWidget(self.resolution_hint)

        self.line_width_spin = QDoubleSpinBox()
        self.line_width_spin.setRange(0.1, 64.0)
        self.line_width_spin.setSingleStep(0.5)
        self.line_width_spin.setValue(1.0)
        ol.addLayout(self._labeled("uv_exporter.line_width", "Line width (px)", self.line_width_spin))
        self.color_button = ColorPickerButton(QColor(0, 0, 0, 255))
        ol.addLayout(self._labeled("uv_exporter.line_color", "Line color", self.color_button))

        self.color_by_group_check = QCheckBox("")
        self.checker_bg_check = QCheckBox("")
        self.island_silhouette_check = QCheckBox("")
        self.hide_quad_diagonals_check = QCheckBox("")
        self.island_fill_check = QCheckBox("")
        for box in (self.color_by_group_check, self.checker_bg_check, self.island_silhouette_check,
                    self.hide_quad_diagonals_check, self.island_fill_check):
            ol.addWidget(box)

        self.island_fill_options = QWidget()
        fo = QVBoxLayout(self.island_fill_options)
        fo.setContentsMargins(22, 0, 0, 0)
        self.fill_color_button = ColorPickerButton(QColor(255, 255, 255, 255))
        fo.addLayout(self._labeled("uv_exporter.fill_color", "Fill color", self.fill_color_button))
        op_row = QHBoxLayout()
        self.fill_opacity_label = QLabel("")
        self.fill_opacity_label.setMinimumWidth(110)
        op_row.addWidget(self.fill_opacity_label)
        self.fill_opacity_slider = QSlider(Qt.Horizontal)
        self.fill_opacity_slider.setRange(0, 100)
        self.fill_opacity_slider.setValue(20)
        op_row.addWidget(self.fill_opacity_slider)
        self.fill_opacity_value_label = QLabel("20%")
        self.fill_opacity_value_label.setFixedWidth(36)
        op_row.addWidget(self.fill_opacity_value_label)
        fo.addLayout(op_row)
        self.island_fill_options.setVisible(False)
        ol.addWidget(self.island_fill_options)

        self.auto_apply_selection_check = QCheckBox("")
        self.auto_apply_selection_check.setChecked(True)
        ol.addWidget(self.auto_apply_selection_check)
        left.addWidget(self.options_card)
        left.addStretch(1)

        self.export_button = QPushButton("")
        self.export_button.setObjectName("mpv_save")
        self.export_button.setCursor(Qt.PointingHandCursor)
        self.export_button.setEnabled(False)
        self.export_button.setMinimumHeight(40)
        self.export_button.clicked.connect(self._on_export_clicked)
        sp.addWidget(self.export_button)
        self.export_model_button = QPushButton("")
        self.export_model_button.setCursor(Qt.PointingHandCursor)
        self.export_model_button.setEnabled(False)
        self.export_model_button.setMinimumHeight(34)
        self.export_model_button.clicked.connect(self._on_export_model_clicked)
        sp.addWidget(self.export_model_button)
        self.render_progress = QProgressBar()
        self.render_progress.setRange(0, 0)
        self.render_progress.setTextVisible(False)
        self.render_progress.setFixedHeight(4)
        self.render_progress.hide()
        sp.addWidget(self.render_progress)

        splitter.addWidget(side_panel)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([10000, 400])

        self.width_combo.currentIndexChanged.connect(self._refresh_preview)
        self.height_combo.currentIndexChanged.connect(self._refresh_preview)
        self.line_width_spin.valueChanged.connect(self._refresh_preview)
        self.color_by_group_check.stateChanged.connect(self._refresh_preview)
        self.checker_bg_check.stateChanged.connect(self._refresh_preview)
        self.island_silhouette_check.stateChanged.connect(self._refresh_preview)
        self.hide_quad_diagonals_check.stateChanged.connect(self._refresh_preview)
        self.island_fill_check.stateChanged.connect(self._on_island_fill_toggled)
        self.fill_color_button.colorChanged.connect(self._refresh_preview_with_overlay)
        self.fill_opacity_slider.valueChanged.connect(self._on_fill_opacity_changed)
        self.fill_opacity_slider.sliderReleased.connect(self._refresh_preview_with_overlay)
        self.color_button.colorChanged.connect(self._refresh_preview)
        self.group_list.selectionChanged.connect(self._refresh_preview)
        self.uv_channel_combo.currentIndexChanged.connect(self._on_uv_channel_changed)

        self._retranslate()
        self._apply_mode_ui()

    def eventFilter(self, obj, event):
        if obj is self.preview_scroll.viewport() and event.type() == QEvent.Resize:
            if self.current_mesh is not None:
                self._preview_timer.start()
        return super().eventFilter(obj, event)

    def _retranslate(self):
        self.h_configs.setText(_t("uv_exporter.card_config", "Configuration").upper())
        self.h_model.setText(_t("uv_exporter.card_model", "Model").upper())
        self.h_groups.setText(_t("uv_exporter.card_groups", "Groups to include").upper())
        self.h_options.setText(_t("uv_exporter.card_options", "Template options").upper())
        self.mode_configs_btn.setText(_t("uv_exporter.mode_configs", "Configurations"))
        self.mode_legacy_btn.setText(_t("uv_exporter.mode_legacy", "Single model (legacy)"))
        self.mode_configs_btn.setToolTip(_t(
            "uv_exporter.mode_configs_tip",
            "Pick one of the car's configurations (vanilla, from your mods or saved in the game).\n"
            "Its UV layout is built from every model file its parts use, and the meshes that\n"
            "take the skin in the game are checked for you."))
        self.mode_legacy_btn.setToolTip(_t(
            "uv_exporter.mode_legacy_tip",
            "The older mode: one .dae file at a time, picked from the car's models or dropped in."))
        self.config_search.setPlaceholderText(_t("uv_exporter.search_configs", "🔍  Search configurations…"))
        self.config_reload_btn.setToolTip(_t(
            "uv_exporter.reload_configs", "Read the configuration list again (after saving one in the game)"))
        self._update_origin_labels()
        self.preview_note.setText(_t("uv_exporter.preview_note", "Low-res preview · export renders at full size"))
        self.resolution_label.setText(_t("uv_exporter.resolution", "Resolution (px)"))
        self.save_selection_btn.setText(_t("uv_exporter.save_selection_short", "Save selection"))
        self.save_selection_btn.setToolTip(_t(
            "uv_exporter.save_selection_tip",
            "Remembers the checked groups, UV channel, and template options "
            "for this exact file so they're applied automatically next time.",
        ))
        self.clear_selection_btn.setText(_t("uv_exporter.clear", "Clear"))
        self.export_button.setText(_t("uv_exporter.export", "Export UV Template PNG…"))
        self.export_model_button.setText(_t("uv_exporter.export_model", "Export 3D Model (.dae)…"))
        self.export_model_button.setToolTip(_t(
            "uv_exporter.export_model_tip",
            "The checked parts as a 3D model, to paint on in Substance Painter and similar programs.\n"
            "Its only UV map is the one of the skin, so what you paint fits the vehicle."))
        if self.current_mesh is None and not self.file_label.text():
            self.file_label.setText(_t("uv_exporter.no_file", "No model loaded"))
        if self.current_mesh is None:
            self.preview_label.setText(self._empty_preview_text())
        self.drop_zone.apply_theme()

        for row, key, default in self._row_labels:
            row.itemAt(0).widget().setText(_t(key, default))
        self.fill_opacity_label.setText(_t("uv_exporter.fill_opacity", "Fill opacity"))
        self.model_combo.setToolTip(_t(
            "uv_exporter.model_combo_tip",
            "Every .dae found for this vehicle. The one named after the car ID "
            "is loaded first; pick another if it's the wrong model.",
        ))
        self.locate_mod_btn.setText(_t("uv_exporter.locate_mod", "Locate mod (folder / ZIP / .dae)…"))
        self.locate_mod_btn.setToolTip(_t(
            "uv_exporter.locate_mod_tip",
            "Point to where this vehicle's mod lives. The location is remembered.",
        ))
        self.load_beamng_parts_btn.setText(_t("uv_exporter.load_parts", "Load BeamNG parts…"))
        self.load_beamng_parts_btn.setToolTip(_t(
            "uv_exporter.load_parts_tip",
            "Check only the exterior body parts (bumpers, fenders, doors, hoods, mirrors, ...) "
            "whose mesh names are in a live-parts export from the BeamSkin Studio BeamNG UI app",
        ))
        self.exporter_setup_btn.setText(_t("uv_exporter.exporter_setup", "Exporter mod setup…"))
        self.exporter_setup_btn.setToolTip(_t(
            "uv_exporter.exporter_setup_tip",
            "Loading BeamNG parts needs the BeamSkin Studio exporter mod inside BeamNG. "
            "Install or update it and see how to use it",
        ))
        self.color_by_group_check.setText(_t("uv_exporter.color_by_group", "Color-code by material/group"))
        self.checker_bg_check.setText(_t("uv_exporter.checker_bg", "Checker background (scale reference)"))
        self.island_silhouette_check.setText(
            _t("uv_exporter.island_outlines", "Island outlines only (no triangulation)")
        )
        self.island_silhouette_check.setToolTip(_t(
            "uv_exporter.island_outlines_tip",
            "Draws only each UV island's outer edge instead of the full wireframe.",
        ))
        self.hide_quad_diagonals_check.setText(_t("uv_exporter.hide_quad_diagonals", "Hide quad diagonals"))
        self.hide_quad_diagonals_check.setToolTip(_t(
            "uv_exporter.hide_quad_diagonals_tip",
            "Hides the diagonal splitting two triangles that form a quad, "
            "so the result reads as a clean quad grid.",
        ))
        self.island_fill_check.setText(_t("uv_exporter.island_fill", "Fill islands with color"))
        self.island_fill_check.setToolTip(_t(
            "uv_exporter.island_fill_tip",
            "Fills each UV island with a translucent color, like the game's "
            "own shipped UV maps.",
        ))
        self.auto_apply_selection_check.setText(
            _t("uv_exporter.auto_apply_selection", "Auto-apply saved selection on load")
        )
        self.applying_overlay.setText(_t(
            "uv_exporter.applying",
            "Applying…\nThis may freeze the app for a minute or two.",
        ))
        self.group_list.retranslate()
        self._update_auto_button()
        self._update_resolution_hint()
        if self._configs_mode() and not self._configs:
            self.config_info.setText(self._no_config_text())

    def _labeled(self, key: str, default: str, widget: QWidget):
        row = make_labeled_row("", widget)
        self._row_labels.append((row, key, default))
        return row

    def _apply_theme(self):
        c = COLORS
        self.setStyleSheet(panel_stylesheet(c) + f"""
            QLabel[ok="true"] {{ color:{c['success']}; font-size:11px; }}
            QLabel[carlabel="true"] {{ color:{c['accent']}; font-weight:bold; font-size:15px; }}
            QDoubleSpinBox {{
                background:{c['frame_bg']}; color:{c['text']};
                border:1px solid {c['border']}; border-radius:8px; padding:5px 8px; font-size:12px;
            }}
            QScrollArea#uvx_preview {{ background:{c['app_bg']}; border:none;
                border-top-left-radius:12px; border-top-right-radius:12px; }}
            QTextEdit#uvx_warnings {{
                background:{c['card_bg']}; color:{c['warning']}; border:none;
                border-top:1px solid {c['border']}; padding:4px 8px;
            }}
            QProgressBar {{ background:{c['card_bg']}; border:none; border-radius:2px; }}
            QProgressBar::chunk {{ background:{c['accent']}; border-radius:2px; }}
            QSlider::groove:horizontal {{
                height:4px; background:{c['border']}; border-radius:2px;
            }}
            QSlider::sub-page:horizontal {{ background:{c['accent']}; border-radius:2px; }}
            QSlider::handle:horizontal {{
                width:14px; margin:-5px 0; border-radius:7px; background:{c['accent']};
            }}
        """)
        self.preview_scroll.viewport().setStyleSheet(f"background:{c['app_bg']};")
        self.preview_label.setStyleSheet(
            f"color:{c['text_muted']};background:transparent;font-size:13px;"
            f"padding:{_PREVIEW_PADDING}px;"
        )
        self.applying_overlay.setStyleSheet(
            f"background:{c['card_bg']};color:{c['text']};"
            f"border:1px solid {c['border']};border-radius:8px;"
            f"padding:8px 16px;font-weight:600;"
        )
        self.group_list.apply_theme()
        self.color_button.apply_theme()
        self.fill_color_button.apply_theme()
        self.drop_zone.apply_theme()

    def refresh_ui(self):
        self._apply_theme()
        self._retranslate()
        self._refresh_preview()

    def _configs_mode(self) -> bool:
        return self._mode == "configs"

    def _remembers_selection(self) -> bool:
        return not self._configs_mode() and self.current_path is not None

    def _apply_mode_ui(self):
        configs = self._configs_mode()
        self.config_card.setVisible(configs)
        self.model_card.setVisible(not configs)
        self.parts_tools.setVisible(not configs)
        for w in (self.save_selection_btn, self.clear_selection_btn, self.auto_apply_selection_check):
            w.setVisible(not configs)
        if configs:
            self.selection_status_label.hide()
        self._update_auto_button()
        if self.current_mesh is None:
            self.preview_label.setText(self._empty_preview_text())
        if configs and not self._configs:
            self.config_info.setText(self._no_config_text())

    def _on_mode_clicked(self, index: int):
        mode = "configs" if index == 0 else "legacy"
        if mode == self._mode:
            return
        self._mode = mode
        preview_store.set_option("uv_exporter_mode", mode)
        self._clear_loaded_state()
        self._apply_mode_ui()
        if not self._carid:
            return
        if self._configs_mode():
            if self._configs_car != self._configs_key():
                self._submit_configs_job()
            else:
                entry = self._config_entry or self._initial_config()
                if entry is not None:
                    self._start_config_load(entry)
        elif self._sources:
            source = self.model_combo.currentData()
            self._start_load(source if source is not None else self._sources[0])

    def _set_mode(self, mode: str):
        if mode == self._mode:
            return
        self._mode = mode
        preview_store.set_option("uv_exporter_mode", mode)
        (self.mode_configs_btn if mode == "configs" else self.mode_legacy_btn).setChecked(True)
        self._apply_mode_ui()

    def _empty_preview_text(self) -> str:
        if self._configs_mode() and not self._carid:
            return _t("uv_exporter.open_car_hint",
                      "Open a car from the Car List (UV Template button) to list its configurations,\n"
                      "or switch to Single model and drop a .dae file.")
        if self._configs_mode():
            return _t("uv_exporter.pick_config", "Pick a configuration to see its UV layout")
        return _t("uv_exporter.preview_empty", "Load a model to preview its UV layout")

    def _no_config_text(self) -> str:
        if not self._carid:
            return _t("uv_exporter.no_car", "No car open yet.")
        if self._configs_car != self._configs_key():
            return _t("uv_exporter.finding_configs", "Looking for configurations…")
        return _t("uv_exporter.no_configs",
                  "No configurations found for this car. Use Single model to load its .dae.")

    def _update_auto_button(self):
        btn = self.group_list.auto_select_btn
        if self._configs_mode():
            btn.setText(_t("uv_exporter.sel_skin", "Skin parts"))
            btn.setToolTip(_t(
                "uv_exporter.sel_skin_tip",
                "Check the meshes of this configuration that take the skin in the game:\n"
                "the materials of the car's skin template, on the UV set the skin uses."))
        else:
            btn.setText(_t("uv_exporter.sel_auto", "Auto"))
            btn.setToolTip(_t(
                "uv_exporter.sel_auto_tip",
                "Automatically check exterior-part names with usable UVs, and "
                "uncheck mechanical parts, overlay materials, and "
                "degenerate/out-of-bounds UVs.",
            ))

    def _update_origin_labels(self):
        counts: dict[str, int] = {}
        for e in self._configs:
            counts[e.origin] = counts.get(e.origin, 0) + 1
        labels = (("vanilla", _t("uv_exporter.origin_vanilla", "Vanilla")),
                  ("mod", _t("uv_exporter.origin_mods", "Mods")),
                  ("custom", _t("uv_exporter.origin_custom", "Custom")))
        all_label = _t("uv_exporter.origin_all", "All")
        self._origin_btns[0].setText(f"{all_label} {len(self._configs)}" if self._configs else all_label)
        for btn, (origin, label) in zip(self._origin_btns[1:], labels):
            n = counts.get(origin, 0)
            btn.setText(f"{label} {n}" if n else label)
            btn.setEnabled(bool(n) or not self._configs)

    def _configs_key(self):
        return (self._carid or "", self._variant or "")

    def _submit_configs_job(self, force: bool = False):
        if not self._carid:
            return
        if force:
            self._configs_car = None
        from core.model_preview.preview_jobs import configs_job
        carid, variant = self._carid, self._variant or ""
        ratio = max(1.0, self.devicePixelRatioF() or 1.0)
        size = (int(ConfigRow.THUMB.width() * ratio), int(ConfigRow.THUMB.height() * ratio))
        self.config_info.setText(_t("uv_exporter.finding_configs", "Looking for configurations…"))
        self._jobs.submit("configs", lambda: configs_job(carid, size, variant))

    def _on_job_done(self, kind: str, token: int, result, error: str):
        if not self._jobs.is_current(kind, token):
            return
        if kind == "configs":
            self._on_configs(result, error)
        elif kind == "config_load":
            self._on_config_loaded(result, error)
        elif kind == "model_export":
            self._on_model_exported(result, error)

    def _on_configs(self, result, error: str):
        if error or result is None:
            self._configs_car = self._configs_key()
            self._configs = []
            self._fill_configs()
            self.config_info.setText(
                _t("uv_exporter.configs_failed", "Could not list the configurations: {error}",
                   error=error or "no result"))
            return
        carid, entries, images = result
        if carid != self._carid:
            return
        self._configs_car = self._configs_key()
        self._configs = list(entries)
        self._config_images = dict(images)
        keep = self._config_entry.key if self._config_entry is not None else None
        self._config_entry = next((e for e in self._configs if e.key == keep), None)
        self._fill_configs()
        if self._configs_mode():
            entry = self._config_entry or self._initial_config()
            if entry is not None:
                self._start_config_load(entry)

    def _choice_key(self) -> str:
        return f"uvx_choice:{self._carid}:{self._variant}" if self._variant else f"uvx_config:{self._carid}:"

    def _initial_config(self):
        if not self._configs:
            return None
        saved = preview_store.get_option(self._choice_key(), "")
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
            for e in self._configs:
                stem = e.stem.casefold()
                if stem == key or stem.startswith(key + "_") or key in stem.split("_"):
                    return e
        return next((e for e in vanilla if e.is_default), None) or (vanilla or self._configs)[0]

    def _fill_configs(self):
        self.config_list.clear()
        self._config_rows = {}
        for entry in self._configs:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, entry.key)
            row = ConfigRow(entry, self._config_images.get(entry.key))
            item.setSizeHint(QSize(10, row.sizeHint().height()))
            self.config_list.addItem(item)
            self.config_list.setItemWidget(item, row)
            self._config_rows[entry.key] = item
        self._update_origin_labels()
        self._filter_configs()
        self._mark_active_config()
        if not self._configs:
            self.config_info.setText(self._no_config_text())

    def _filter_configs(self):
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
            hide = (origin is not None and e.origin != origin) or not all(t_ in hay for t_ in terms)
            item.setHidden(hide)
            shown += 0 if hide else 1
        if self._configs and shown == 0:
            self.config_info.setText(_t("uv_exporter.no_config_match", "No configuration matches."))
        elif self._configs:
            self._update_config_info()

    def _mark_active_config(self):
        active = self._config_entry.key if self._config_entry is not None else None
        for key, item in self._config_rows.items():
            row = self.config_list.itemWidget(item)
            if isinstance(row, ConfigRow):
                row.set_active(key == active)
        if active in self._config_rows:
            self.config_list.setCurrentItem(self._config_rows[active])
            self.config_list.scrollToItem(self._config_rows[active])
        self._update_config_info()

    def _update_config_info(self):
        e = self._config_entry
        if e is None:
            self.config_info.setText("")
            return
        where = {"vanilla": "BeamNG",
                 "custom": _t("uv_exporter.your_config", "your saved config")}.get(e.origin, e.source_label)
        text = f"{e.name}  ·  {e.stem}.pc ({where})"
        if self._config_summary:
            text += "\n" + self._config_summary
        self.config_info.setText(text)

    def _on_config_clicked(self, item):
        key = item.data(Qt.UserRole) if item is not None else None
        entry = next((e for e in self._configs if e.key == key), None)
        if entry is None:
            return
        if (self._config_entry is not None and entry.key == self._config_entry.key
                and self.current_mesh is not None and self._current_source is entry):
            return
        preview_store.set_option(self._choice_key(), entry.key)
        self._start_config_load(entry)

    def _start_config_load(self, entry):
        self._config_entry = entry
        self._config_summary = ""
        self._mark_active_config()
        self._current_source = entry
        self.current_path = selection_key(entry)
        self.current_mesh = None
        self._config_model = None
        self._load_token += 1
        token = self._load_token
        self.group_list.populate([])
        self.uv_channel_row.setVisible(False)
        self.warnings_box.hide()
        self.save_selection_btn.setEnabled(False)
        self.clear_selection_btn.setEnabled(False)
        self.selection_status_label.hide()
        self.load_progress.show()
        self._update_export_enabled()
        self.preview_label.clear()
        self.preview_label.setText(_t("uv_exporter.building_config",
                                      "Building {name}…\nReading every model file its parts use.",
                                      name=entry.name))
        self.status_label.setText(_t("uv_exporter.loading", "Loading {name}…", name=f"{entry.stem}.pc"))
        carid, variant = self._carid, self._variant

        def job():
            uv_set = template_uv_set(carid, variant)
            model = load_config_model(carid, entry)
            mesh = preview_to_uvmesh(model, uv_set, f"{entry.stem}.pc")
            bases = texture_bases(carid, variant)
            skin = skin_group_names(model, mesh, bases)
            shape = shape_of_skins(carid, bases) or shape_of_layout(model, skin, uv_set)
            return token, entry, model, mesh, skin, shape

        self._jobs.submit("config_load", job)

    def _on_config_loaded(self, result, error: str):
        if error or result is None:
            self._on_load_failed(self._load_token, error or "no result")
            return
        token, entry, model, mesh, skin, shape = result
        if token != self._load_token:
            return
        self._config_model = model
        self._take_shape(shape)
        self._config_skin = skin
        files = {g.source for g in model.groups if g.active and g.source} or {""}
        self._config_summary = _t(
            "uv_exporter.config_summary",
            "{groups} meshes from {files} model file(s) · {skin} take the skin",
            groups=len(mesh.groups), files=len(files), skin=len(skin))
        if has_own_texture(self._carid or "", self._variant):
            self._config_summary += "\n" + _t(
                "uv_exporter.own_texture_hint",
                "This body has a texture of its own, so only its meshes are checked. For the rest of "
                "the vehicle, export the template of the normal version.")
        self._update_config_info()
        self._on_load_success(token, mesh)

    def _take_shape(self, shape: float | None):
        self._shape = shape
        if shape and self._shape_set_for != (self._carid, self._variant):
            self._shape_set_for = (self._carid, self._variant)
            self._set_size(max(self.width_combo.currentData(), self.height_combo.currentData()), shape)
        self._update_resolution_hint()

    def _set_size(self, longest: int, shape: float):
        width, height = (longest, round(longest / shape)) if shape >= 1 else (round(longest * shape), longest)
        for combo, value in ((self.width_combo, width), (self.height_combo, height)):
            place = combo.findData(value)
            if place >= 0:
                combo.setCurrentIndex(place)

    def _select_skin_groups(self, announce: bool = True):
        if self.current_mesh is None or self._config_model is None:
            return
        skin = skin_group_names(self._config_model, self.current_mesh,
                                texture_bases(self._carid or "", self._variant))
        self._config_skin = skin
        not_skin = _t("uv_exporter.not_skin_reason",
                      "Does not take the skin in the game (not a skin-template material, "
                      "or no UV set for the skin)")
        reasons = {g.name: not_skin for g in self.current_mesh.groups if g.name not in skin}
        self.group_list.set_checked_with_reasons(skin, reasons)
        if announce:
            self.status_label.setText(_t(
                "uv_exporter.skin_checked", "Checked {count} mesh(es) that take the skin.",
                count=len(skin)))

    def load_for_car(self, carid: str, display_name: str | None = None, variant: str = ""):
        if (variant or "") != self._variant:
            self._config_entry = None
        self._variant = variant or ""
        self._take_shape(None)
        name = display_name or state.get_vehicle_name(carid)
        if carid != self._carid:
            self._configs, self._configs_car, self._config_entry = [], None, None
            self._config_images = {}
            self._fill_configs()
        self._carid = carid
        self.car_label.setText(f"{name}  ({carid})")
        self.car_label.show()

        try:
            sources = list(find_car_dae_sources(carid))
        except Exception as e:
            print(f"[WARNING] uv_exporter: find_car_dae_sources failed: {type(e).__name__}: {e}")
            sources = []
        sources += mod_locations.find_dae_sources(carid)
        variant_sources = _variant_sources(carid, self._variant)
        sources += variant_sources
        self._sources = sources
        self.locate_mod_btn.show()

        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        for s in sources:
            self.model_combo.addItem(s.label, s)
            self.model_combo.setItemData(self.model_combo.count() - 1, s.label, Qt.ToolTipRole)
        self.model_combo.blockSignals(False)
        self.model_combo.setVisible(len(sources) > 1)

        if self._configs_mode():
            self._clear_loaded_state()
            self._apply_mode_ui()
            if self._configs_car != self._configs_key():
                self._submit_configs_job()
            else:
                entry = self._config_entry or self._initial_config()
                if entry is not None:
                    self._start_config_load(entry)
            return

        if not sources:
            self._clear_loaded_state()
            msg = _t(
                "uv_exporter.no_dae_for_car",
                "No .dae model was found for this vehicle. Check the BeamNG "
                "install path in Settings, locate the mod, or drop a .dae file below.",
            )
            missing = mod_locations.missing_locations(carid)
            if missing:
                msg += "\n\n" + _t("uv_exporter.saved_location_missing", "Saved mod location not found:") + "\n" + "\n".join(missing)
            self.file_label.setText(msg)
            self._notify(
                _t("uv_exporter.no_dae_notify", "No .dae found for {carid}", carid=carid),
                "error",
                4000,
            )
            return

        self.model_combo.setCurrentIndex(0)
        self._take_shape(shape_of_skins(carid, texture_bases(carid, self._variant)))
        self._start_load(sources[0])

    def _notify(self, msg: str, kind: str = "info", duration: int = 3000):
        try:
            mw = self.window()
            if hasattr(mw, "show_notification"):
                mw.show_notification(msg, type=kind, duration=duration)
                return
        except Exception as _exc:
            print(f"[WARNING] uv_exporter _notify: {type(_exc).__name__}: {_exc}")
        print(f"[{kind.upper()}] {msg}")

    def _clear_loaded_state(self):
        self._load_token += 1
        self.current_mesh = None
        self.current_path = None
        self._current_source = None
        self._config_model = None
        self._config_summary = ""
        self.load_progress.hide()
        self.group_list.populate([])
        self.uv_channel_row.setVisible(False)
        self.warnings_box.hide()
        self.preview_label.clear()
        self.preview_label.setText(self._empty_preview_text())
        self.save_selection_btn.setEnabled(False)
        self.clear_selection_btn.setEnabled(False)
        self.load_beamng_parts_btn.setEnabled(False)
        self.selection_status_label.hide()
        self._update_export_enabled()

    def _on_model_combo_changed(self, index: int):
        source = self.model_combo.itemData(index)
        if isinstance(source, (CarModelSource, ModDaeSource, VariantDaeSource)):
            self._start_load(source)

    def _on_file_chosen(self, path: str):
        if not path.lower().endswith(".dae"):
            showwarning(
                self,
                _t("uv_exporter.unsupported", "Unsupported file"),
                _t("uv_exporter.only_dae", "Only .dae (COLLADA) files are supported."),
                COLORS,
            )
            return
        self._set_mode("legacy")
        self._carid = None
        self._variant = ""
        self._sources = []
        self.car_label.hide()
        self.model_combo.hide()
        self.locate_mod_btn.hide()
        self._take_shape(None)
        self._start_load(path)

    def _on_locate_mod_clicked(self):
        if not self._carid:
            return
        clicked = ask_choice(
            self,
            _t("uv_exporter.locate_title", "Locate mod"),
            _t("uv_exporter.locate_question", "What is the mod?"),
            [("folder", _t("uv_exporter.locate_folder", "Folder")),
             ("zip", _t("uv_exporter.locate_zip", "ZIP")),
             ("dae", _t("uv_exporter.locate_dae", ".dae file"))],
        )
        if clicked == "folder":
            path = QFileDialog.getExistingDirectory(self, _t("uv_exporter.select_mod_folder", "Select mod folder"))
        elif clicked == "zip":
            path, _ = QFileDialog.getOpenFileName(self, _t("uv_exporter.select_mod_zip", "Select mod ZIP"), "", "ZIP (*.zip);;All files (*)")
        elif clicked == "dae":
            path, _ = QFileDialog.getOpenFileName(self, _t("uv_exporter.select_dae", "Select .dae"), "", "COLLADA (*.dae)")
        else:
            return
        if not path:
            return
        if not mod_locations.probe(self._carid, path):
            showwarning(
                self,
                _t("uv_exporter.locate_title", "Locate mod"),
                _t("uv_exporter.no_dae_at_location", "No .dae file found at that location."),
                COLORS,
            )
            return
        mod_locations.register(self._carid, path)
        self.load_for_car(self._carid, variant=self._variant)

    def _start_load(self, source: CarModelSource | str, uv_channel: str | None = None,
                    channel_switch: bool = False):
        try:
            if isinstance(source, CarModelSource):
                path = resolve_path(source)
            elif isinstance(source, ModDaeSource):
                path = mod_locations.materialize(source)
            elif isinstance(source, VariantDaeSource):
                path = source.materialize()
            else:
                path = source
        except (ValueError, OSError, zipfile.BadZipFile, KeyError) as e:
            from core.user_errors import describe as _describe
            showerror(self, _t("uv_exporter.load_failed_title", "Couldn't load model"), _describe(e), COLORS)
            return

        self._current_source = source
        self.current_path = path
        self._config_model = None
        self._reloading_for_channel_switch = channel_switch
        self.file_label.setText(
            f"{source.carid}: {source.member or source.path}"
            if isinstance(source, CarModelSource)
            else f"{source.carid}: {source.label}" if isinstance(source, (ModDaeSource, VariantDaeSource))
            else path
        )
        self.load_progress.show()
        self.export_button.setEnabled(False)
        self.export_model_button.setEnabled(False)
        self.warnings_box.hide()
        if not channel_switch:
            self.uv_channel_row.setVisible(False)
            self.save_selection_btn.setEnabled(False)
            self.clear_selection_btn.setEnabled(False)
            self.selection_status_label.hide()
            saved = load_selection(path) if self.auto_apply_selection_check.isChecked() else None
            uv_channel = saved.get("uv_channel") if saved else None
        self.status_label.setText(
            _t("uv_exporter.loading", "Loading {name}…", name=os.path.basename(path))
        )

        self._load_token += 1
        worker = LoadWorker(
            self._load_token, path if isinstance(source, (ModDaeSource, VariantDaeSource)) else source, uv_channel
        )
        worker.finished_ok.connect(self._on_load_success)
        worker.failed.connect(self._on_load_failed)
        self._track(worker)
        worker.start()

    def _track(self, worker: QThread):
        self._workers.add(worker)
        worker.finished.connect(lambda w=worker: self._workers.discard(w))

    def _on_load_success(self, token: int, mesh: UVMesh):
        if token != self._load_token:
            return
        self.load_progress.hide()
        self.current_mesh = mesh
        self.load_beamng_parts_btn.setEnabled(True)
        self.status_label.setText(
            _t("uv_exporter.loaded", "Loaded {groups} group(s), {triangles} triangles.",
               groups=len(mesh.groups), triangles=mesh.total_triangles)
        )

        group_infos = [(g.name, g.display_name, g.triangle_count) for g in mesh.groups]
        was_switch = self._reloading_for_channel_switch
        if was_switch:
            self.group_list.populate_preserving_checks(group_infos)
        else:
            self.group_list.populate(group_infos)
        self._reloading_for_channel_switch = False

        self._update_uv_channel_combo(mesh)

        applied_saved = False
        if (not was_switch and self._remembers_selection()
                and self.auto_apply_selection_check.isChecked()):
            saved = load_selection(self.current_path)
            if saved:
                self._apply_saved_selection(saved, group_infos)
                applied_saved = True

        if not was_switch and not applied_saved and self._config_model is not None:
            self._select_skin_groups(announce=False)

        if self._remembers_selection():
            has_saved = load_selection(self.current_path) is not None
            self.save_selection_btn.setEnabled(True)
            self.clear_selection_btn.setEnabled(has_saved)
            if applied_saved:
                self.selection_status_label.setText(
                    _t("uv_exporter.applied_saved", "✓ Applied saved selection for this file."))
                self.selection_status_label.show()
            else:
                self.selection_status_label.hide()

        if mesh.warnings:
            self.warnings_box.setPlainText("\n".join(f"⚠ {w}" for w in mesh.warnings))
            self.warnings_box.show()
        else:
            self.warnings_box.hide()

        self._update_export_enabled()
        self._refresh_preview()
        self._preview_timer.start()

    def _on_load_failed(self, token: int, message: str):
        if token != self._load_token:
            return
        self.load_progress.hide()
        was_switch = self._reloading_for_channel_switch
        self._reloading_for_channel_switch = False

        if not was_switch:
            self.current_mesh = None
        elif self.current_mesh is not None:
            idx = self.uv_channel_combo.findData(self.current_mesh.active_uv_set)
            if idx >= 0:
                self.uv_channel_combo.blockSignals(True)
                self.uv_channel_combo.setCurrentIndex(idx)
                self.uv_channel_combo.blockSignals(False)

        self._update_export_enabled()
        self.status_label.setText(
            _t("uv_exporter.switch_failed_status", "Failed to switch UV channel.") if was_switch
            else _t("uv_exporter.load_failed_status", "Failed to load model.")
        )
        showerror(
            self,
            _t("uv_exporter.switch_failed_title", "Couldn't switch UV channel") if was_switch
            else _t("uv_exporter.load_failed_title", "Couldn't load model"),
            message,
            COLORS,
        )

    def _update_uv_channel_combo(self, mesh: UVMesh):
        self.uv_channel_combo.blockSignals(True)
        self.uv_channel_combo.clear()
        for channel_id in mesh.available_uv_sets:
            self.uv_channel_combo.addItem(_t("uv_exporter.uv_set", "UV set {id}", id=channel_id), channel_id)
        idx = self.uv_channel_combo.findData(mesh.active_uv_set)
        self.uv_channel_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.uv_channel_combo.blockSignals(False)
        self.uv_channel_row.setVisible(len(mesh.available_uv_sets) > 1)

    def _on_uv_channel_changed(self, _index: int):
        if self._current_source is None or self.current_mesh is None:
            return
        selected = self.uv_channel_combo.currentData()
        if selected == self.current_mesh.active_uv_set:
            return
        if self._config_model is not None:
            try:
                mesh = preview_to_uvmesh(self._config_model, int(selected),
                                         self.current_mesh.source_path)
            except MeshParseError as e:
                self._on_load_failed(self._load_token, str(e))
                return
            self._reloading_for_channel_switch = True
            self._on_load_success(self._load_token, mesh)
            return
        self._start_load(self._current_source, uv_channel=selected, channel_switch=True)

    def _apply_saved_selection(self, saved: dict, group_infos: list[tuple]):
        available = {info[0] for info in group_infos}
        checked = set(saved.get("checked_groups", [])) & available
        if checked:
            self.group_list.set_checked(checked)

        o = saved.get("render_options", {})
        if self._shape and "shape" not in o and o.get("width") == o.get("height"):
            if o.get("width") in RESOLUTION_PRESETS:
                self._set_size(o["width"], self._shape)
            o = {k: v for k, v in o.items() if k not in ("width", "height")}
        if "width" in o:
            i = self.width_combo.findData(o["width"])
            if i >= 0:
                self.width_combo.setCurrentIndex(i)
        if "height" in o:
            i = self.height_combo.findData(o["height"])
            if i >= 0:
                self.height_combo.setCurrentIndex(i)
        if "line_width" in o:
            self.line_width_spin.setValue(o["line_width"])
        if "line_color_rgba" in o:
            self.color_button.set_color(QColor(*o["line_color_rgba"]))
        if "color_by_group" in o:
            self.color_by_group_check.setChecked(o["color_by_group"])
        if "checker_background" in o:
            self.checker_bg_check.setChecked(o["checker_background"])
        if "island_silhouette_only" in o:
            self.island_silhouette_check.setChecked(o["island_silhouette_only"])
        if "hide_quad_diagonals" in o:
            self.hide_quad_diagonals_check.setChecked(o["hide_quad_diagonals"])
        if "fill_color_rgba" in o:
            self.fill_color_button.set_color(QColor(*o["fill_color_rgba"]))
        if "fill_opacity_pct" in o:
            self.fill_opacity_slider.setValue(o["fill_opacity_pct"])

    def _capture_current_selection(self) -> dict:
        color = self.color_button.color()
        fill = self.fill_color_button.color()
        return {
            "uv_channel": (
                self.uv_channel_combo.currentData() if self.uv_channel_row.isVisible() else None
            ),
            "checked_groups": sorted(self.group_list.checked_names()),
            "render_options": {
                "width": self.width_combo.currentData(),
                "height": self.height_combo.currentData(),
                "shape": self._shape,
                "line_width": self.line_width_spin.value(),
                "line_color_rgba": [color.red(), color.green(), color.blue(), color.alpha()],
                "color_by_group": self.color_by_group_check.isChecked(),
                "checker_background": self.checker_bg_check.isChecked(),
                "island_silhouette_only": self.island_silhouette_check.isChecked(),
                "hide_quad_diagonals": self.hide_quad_diagonals_check.isChecked(),
                "fill_color_rgba": [fill.red(), fill.green(), fill.blue(), fill.alpha()],
                "fill_opacity_pct": self.fill_opacity_slider.value(),
            },
        }

    def _on_save_selection_clicked(self):
        if not self._remembers_selection():
            return
        save_selection(self.current_path, self._capture_current_selection())
        self.clear_selection_btn.setEnabled(True)
        name = (self._config_entry.name if self._config_model is not None and self._config_entry
                else os.path.basename(self.current_path))
        self.selection_status_label.setText(
            _t("uv_exporter.saved_selection_for", "✓ Saved selection for {name}.", name=name))
        self.selection_status_label.show()

    def _on_clear_selection_clicked(self):
        if self.current_path is None:
            return
        clear_selection(self.current_path)
        self.clear_selection_btn.setEnabled(False)
        self.selection_status_label.setText(_t("uv_exporter.selection_cleared", "Saved selection cleared."))
        self.selection_status_label.show()

    @staticmethod
    def _mesh_name_variants(name: str) -> set[str]:
        out = set()
        if name:
            out.add(name.casefold())
            if ":" in name:
                out.add(name.rsplit(":", 1)[0].casefold())
        return out

    def _on_exporter_setup_clicked(self):
        run_exporter_dialog(self, getattr(self, "_carid", "") or "", first_use=False)

    def _on_load_beamng_parts_clicked(self):
        if self.current_mesh is None:
            return
        if not exporter_gate(self, self._carid or ""):
            return
        try:
            from core.model_preview.beamng_parts import read_part_export
            from core.settings import get_mods_folder_path

            mods_folder = get_mods_folder_path()
            current_folder = os.path.dirname(os.path.normpath(mods_folder)) if mods_folder else ""
            export_folder = (
                os.path.join(current_folder, "settings", "beamskin_studio", self._carid)
                if current_folder and self._carid else ""
            )
            if export_folder:
                os.makedirs(export_folder, exist_ok=True)
            selected_path, _ = QFileDialog.getOpenFileName(
                self, _t("uv_exporter.parts_dialog_title", "Load BeamNG live-parts export"), export_folder or current_folder,
                "BeamSkin Studio live-parts export (*.json)",
            )
            if not selected_path:
                return
            model_id, mesh_names, part_count = read_part_export(selected_path)[:3]
        except (OSError, ValueError, json.JSONDecodeError) as e:
            from core.user_errors import describe as _describe
            showwarning(
                self, _t("uv_exporter.parts_load_failed", "Could not load BeamNG parts"), _describe(e), COLORS
            )
            return

        if self._carid and model_id and model_id.casefold() != self._carid.casefold():
            if not askyesno(
                self, _t("uv_exporter.model_mismatch_title", "Vehicle model does not match"),
                _t("uv_exporter.model_mismatch",
                   "The export is for '{model}', but this is '{carid}'. "
                   "Try matching the mesh names anyway?",
                   model=model_id, carid=self._carid),
                COLORS,
            ):
                return

        wanted = {n.casefold() for n in mesh_names}
        matched: set[str] = set()
        matched_nodes: set[str] = set()
        for g in self.current_mesh.groups:
            hits = (self._mesh_name_variants(g.node_name) | self._mesh_name_variants(g.name)) & wanted
            if hits:
                matched.add(g.name)
                matched_nodes |= hits
        if not matched:
            showinfo(
                self, _t("uv_exporter.no_match_title", "No matching groups"),
                _t("uv_exporter.no_match",
                   "No mesh name from {file} matches a group of this model. "
                   "Check the selected model.",
                   file=os.path.basename(selected_path)),
                COLORS,
            )
            return
        verdicts, _conflicts = auto_select_groups(self.current_mesh, skip_area_outlier=True)
        exterior = {v.name for v in verdicts if v.include}
        reasons = {v.name: v.reason for v in verdicts if not v.include and v.name in matched}
        chosen = matched & exterior
        if not chosen:
            showinfo(
                self, _t("uv_exporter.no_exterior_title", "No exterior parts"),
                _t("uv_exporter.no_exterior",
                   "{count} group(s) matched {file}, but none of them "
                   "is an exterior body part with usable UVs.",
                   count=len(matched), file=os.path.basename(selected_path)),
                COLORS,
            )
            return
        self.group_list.set_checked_with_reasons(chosen, reasons)
        label = _t(
            "uv_exporter.parts_status",
            "BeamNG parts: {parts} selected; {nodes} mesh names matched, "
            "{chosen} exterior group(s) checked, {skipped} non-exterior skipped",
            parts=part_count, nodes=len(matched_nodes),
            chosen=len(chosen), skipped=len(matched) - len(chosen),
        )
        if model_id:
            label += f" ({model_id})"
        self.status_label.setText(label + ".")

    def _on_auto_select_clicked(self):
        if self.current_mesh is None:
            return
        if self._config_model is not None:
            self._select_skin_groups()
            return
        verdicts, conflicts = auto_select_groups(self.current_mesh)
        included = {v.name for v in verdicts if v.include}
        reasons = {v.name: v.reason for v in verdicts if not v.include}

        node_to_identity = {
            g.node_name: g.name for g in self.current_mesh.groups if g.node_name
        }
        conflict_notes: dict[str, str] = {}
        for conflict in conflicts:
            identities = [node_to_identity[n] for n in conflict.group_names if n in node_to_identity]
            if len(identities) < 2:
                continue
            for identity in identities:
                others = [n for n in conflict.group_names if node_to_identity.get(n) != identity]
                conflict_notes[identity] = _t(
                    "uv_exporter.conflict_note",
                    "Couldn't automatically tell this apart from a likely variant "
                    "of the same part ({others}). Both are checked -- "
                    "uncheck whichever doesn't match your build.",
                    others=", ".join(others),
                )

        self.group_list.set_checked_with_reasons(included, reasons, conflict_notes)

        parts = [_t("uv_exporter.auto_checked", "Auto-select: checked {count} group(s)", count=len(included))]
        if reasons:
            parts.append(_t("uv_exporter.auto_excluded", "excluded {count} (hover excluded items for why)", count=len(reasons)))
        n_conf = sum(1 for c in conflicts if len(c.group_names) > 1)
        if n_conf:
            parts.append(_t("uv_exporter.auto_variants", "{count} part(s) have variants that need a manual pick", count=n_conf))
        self.status_label.setText(", ".join(parts) + ".")

    def _on_island_fill_toggled(self, _state):
        self.island_fill_options.setVisible(self.island_fill_check.isChecked())
        self._refresh_preview_with_overlay()

    def _on_fill_opacity_changed(self, value: int):
        self.fill_opacity_value_label.setText(f"{value}%")
        if not self.fill_opacity_slider.isSliderDown():
            self._refresh_preview_with_overlay()

    def _update_resolution_hint(self, *_):
        width, height = self.width_combo.currentData(), self.height_combo.currentData()
        largest, hints = max(width, height), []
        if self._shape:
            shape = f"{self._shape:g}:1" if self._shape >= 1 else f"1:{1 / self._shape:g}"
            if width / height == self._shape:
                hints.append(_t("uv_exporter.shape_ok", "{shape}, the shape of this vehicle's skins.", shape=shape))
            else:
                hints.append(_t("uv_exporter.shape_other",
                                "This vehicle's skins are {shape}. At this size the picture looks stretched on it.",
                                shape=shape))
        if largest >= 16384:
            hints.append(_t("uv_exporter.hint_16k", "16K exports are large (~1GB working buffer) and can take 10-30s+."))
        elif largest >= 8192:
            hints.append(_t("uv_exporter.hint_8k", "8K exports may take several seconds."))
        self.resolution_hint.setText(" ".join(hints))

    def _update_export_enabled(self):
        busy = self._saving_model or self._render_worker is not None and self._render_worker.isRunning()
        ready = self.current_mesh is not None and len(self.group_list.checked_names()) > 0 and not busy
        self.export_button.setEnabled(ready)
        self.export_model_button.setEnabled(ready)

    def _current_options(self, width: int | None = None, height: int | None = None) -> RenderOptions:
        color = self.color_button.color()
        fill = self.fill_color_button.color()
        rgba = (color.red(), color.green(), color.blue(), color.alpha())
        return RenderOptions(
            width=width or self.width_combo.currentData(),
            height=height or self.height_combo.currentData(),
            line_width=self.line_width_spin.value(),
            line_color=rgba,
            color_by_group=self.color_by_group_check.isChecked(),
            included_group_names=self.group_list.checked_names(),
            draw_checker_background=self.checker_bg_check.isChecked(),
            island_silhouette_only=self.island_silhouette_check.isChecked(),
            hide_quad_diagonals=self.hide_quad_diagonals_check.isChecked(),
            island_fill=self.island_fill_check.isChecked(),
            fill_color=(fill.red(), fill.green(), fill.blue(), fill.alpha()),
            fill_opacity=self.fill_opacity_slider.value() / 100.0,
            boundary_line_width=self.line_width_spin.value(),
            boundary_line_color=rgba,
        )

    def _position_applying_overlay(self):
        self.applying_overlay.adjustSize()
        vp = self.applying_overlay.parentWidget()
        self.applying_overlay.move(
            max(0, (vp.width() - self.applying_overlay.width()) // 2),
            max(0, (vp.height() - self.applying_overlay.height()) // 2),
        )

    def _refresh_preview_with_overlay(self, *_):
        if self.island_fill_check.isChecked() and self.current_mesh is not None:
            self._position_applying_overlay()
            self.applying_overlay.show()
            self.applying_overlay.raise_()
            QApplication.processEvents()
        try:
            self._refresh_preview()
        finally:
            self.applying_overlay.hide()

    def _refresh_preview(self, *_):
        if self.current_mesh is None:
            return
        fw = self.width_combo.currentData()
        fh = self.height_combo.currentData()
        vp = self.preview_scroll.viewport().size()
        avail_w = max(64, vp.width() - 2 * _PREVIEW_PADDING)
        avail_h = max(64, vp.height() - 2 * _PREVIEW_PADDING)
        scale = min(avail_w / fw, avail_h / fh, 2048 / max(fw, fh))
        pw, ph = max(1, round(fw * scale)), max(1, round(fh * scale))

        img = render_uv_template(self.current_mesh, self._current_options(pw, ph))

        lc = self.color_button.color()
        luminance = (0.299 * lc.red() + 0.587 * lc.green() + 0.114 * lc.blue()) / 255
        backdrop = QColor("#262626") if luminance > 0.5 and not self.color_by_group_check.isChecked() \
            else QColor("#e6e6e6")
        pix = QPixmap(img.size())
        pix.fill(backdrop)
        p = QPainter(pix)
        p.drawImage(0, 0, img)
        p.end()

        self.preview_label.setPixmap(pix)
        self._update_export_enabled()

    def _file_stem(self) -> str:
        if self._config_model is not None and self._config_entry is not None:
            return f"{self._config_entry.carid}_{self._config_entry.stem}"
        return self._carid or os.path.splitext(os.path.basename(self.current_path or "template"))[0]

    def _on_export_model_clicked(self):
        if self.current_mesh is None:
            return
        out_path, _ = QFileDialog.getSaveFileName(
            self, _t("uv_exporter.export_model_title", "Export 3D Model"), f"{self._file_stem()}.dae", "COLLADA (*.dae)"
        )
        if not out_path:
            return
        if not out_path.lower().endswith(".dae"):
            out_path += ".dae"
        mesh, model, path, skin = self.current_mesh, self._config_model, self.current_path, set(self._config_skin)
        carid, variant, title = self._carid or "", self._variant, self._file_stem()
        names, uv_set = set(self.group_list.checked_names()), int(mesh.active_uv_set or 0)
        skin_material = "_".join(filter(None, (carid, variant, "skin")))

        def job():
            from core.uv_exporter import model_file
            try:
                if model is not None:
                    parts = model_file.parts_of(model, names, uv_set, skin, skin_material)
                else:
                    parts = model_file.parts_of_file(path, mesh, names, uv_set, texture_bases(carid, variant) if carid else (), skin_material)
                model_file.write_dae(out_path, parts, title)
            except MeshParseError as e:
                return "", str(e)
            return out_path, ""

        self._saving_model = True
        self._update_export_enabled()
        self.render_progress.show()
        self.status_label.setText(_t("uv_exporter.saving_model", "Saving the 3D model…"))
        self._jobs.submit("model_export", job, queue="export")

    def _on_model_exported(self, result, error: str):
        self._saving_model = False
        out_path, problem = result or ("", error or "no result")
        if not out_path:
            self._on_render_failed(problem)
            return
        self.render_progress.hide()
        self._update_export_enabled()
        text = _t("uv_exporter.saved_to", "Saved to {path}", path=out_path)
        if self._shape:
            width, height = (4096, round(4096 / self._shape)) if self._shape >= 1 else (round(4096 * self._shape), 4096)
            text += "\n" + _t("uv_exporter.model_size_hint",
                              "In the other program, set the texture size to {width} x {height}. That is the shape of this vehicle's skins.",
                              width=width, height=height)
        self.status_label.setText(text)
        self._notify(_t("uv_exporter.model_exported", "3D model saved"), "success", 3000)

    def _on_export_clicked(self):
        if self.current_mesh is None:
            return
        w = self.width_combo.currentData()
        h = self.height_combo.currentData()
        default_name = f"{self._file_stem()}_uv_{w}x{h}.png"
        out_path, _ = QFileDialog.getSaveFileName(
            self, _t("uv_exporter.export_dialog_title", "Export UV Template"), default_name, "PNG image (*.png)"
        )
        if not out_path:
            return

        self.export_button.setEnabled(False)
        self.export_model_button.setEnabled(False)
        self.render_progress.show()
        self.status_label.setText(_t("uv_exporter.rendering", "Rendering {w}x{h} template…", w=w, h=h))

        worker = RenderWorker(self.current_mesh, self._current_options(), out_path)
        worker.finished_ok.connect(self._on_render_success)
        worker.failed.connect(self._on_render_failed)
        self._render_worker = worker
        self._track(worker)
        worker.start()

    def _on_render_success(self, out_path: str):
        self.render_progress.hide()
        self._render_worker = None
        self._update_export_enabled()
        self.status_label.setText(_t("uv_exporter.saved_to", "Saved to {path}", path=out_path))
        if self._remembers_selection():
            save_selection(self.current_path, self._capture_current_selection())
            self.clear_selection_btn.setEnabled(True)
        self._notify(_t("uv_exporter.exported", "UV template saved"), "success", 3000)

    def _on_render_failed(self, message: str):
        self.render_progress.hide()
        self._render_worker = None
        self._update_export_enabled()
        self.status_label.setText(_t("uv_exporter.export_failed_status", "Export failed."))
        showerror(self, _t("uv_exporter.export_failed_title", "Export failed"), message, COLORS)
