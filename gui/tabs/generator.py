from __future__ import annotations
import os, json, re, threading, tempfile, zipfile
from typing import Dict, List, Optional, Any, Callable

from PySide6.QtCore    import Qt, QThread, QTimer, Signal
from PySide6.QtCore    import QPointF, QSize, QObject, QEvent
from PySide6.QtGui     import QPixmap, QKeySequence, QShortcut, QFontMetrics, QIcon, QPainter, QPen, QColor, QImage, QImageReader
from PySide6.QtWidgets import QWidget, QFrame, QLabel, QPushButton, QLineEdit, QComboBox, QProgressBar, QScrollArea, QStackedWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFileDialog, QDialog, QCheckBox, QGraphicsOpacityEffect, QSizePolicy

from gui.theme   import COLORS, font
from gui.widgets import ToggleSwitch
from gui.state   import state


class NoWheelComboBox(QComboBox):
    def wheelEvent(self, event):
        event.ignore()


def _muted() -> str:
    return COLORS.get("text_muted", COLORS["text_secondary"])


def _label_qss(color_key: str = "text") -> str:
    return (
        f"QLabel {{ color:{COLORS[color_key]}; background:transparent; border:none; }}"
        f"QLabel:disabled {{ color:{_muted()}; }}"
    )


class _WindowLayerLimitWorker(QThread):
    capacity_ready = Signal(str, str, int)
    failed = Signal(str, str, str)

    def __init__(
        self,
        base_carid: str,
        material_name: str,
        parent=None,
    ):
        super().__init__(parent)
        self._base_carid = base_carid
        self._material_name = material_name

    def run(self):
        try:
            from core.file_ops import get_max_window_custom_layers
            capacity = get_max_window_custom_layers(
                self._base_carid,
                self._material_name or None,
            )
        except Exception as exc:
            print(f"[WARNING] _WindowLayerLimitWorker: "
                  f"{type(exc).__name__}: {exc}")
            self.failed.emit(
                self._base_carid,
                self._material_name,
                f"{type(exc).__name__}: {exc}",
            )
        else:
            self.capacity_ready.emit(
                self._base_carid,
                self._material_name,
                capacity,
            )


class _WindowMeshTargetsWorker(QThread):
    targets_ready = Signal(str, object)
    failed = Signal(str, str)

    def __init__(self, base_carid: str, parent=None):
        super().__init__(parent)
        self._base_carid = base_carid

    def run(self):
        try:
            from core.window_targets import discover_window_mesh_targets
            targets = discover_window_mesh_targets(self._base_carid)
        except Exception as exc:
            print(f"[WARNING] _WindowMeshTargetsWorker: "
                  f"{type(exc).__name__}: {exc}")
            self.failed.emit(
                self._base_carid, f"{type(exc).__name__}: {exc}"
            )
        else:
            self.targets_ready.emit(self._base_carid, targets)


try:
    from core.localization import t
except ImportError:
    print("[DEBUG] generator: core.localization not available — using passthrough t()")
    def t(key, **kw): return key

from core.user_errors import describe as describe_error, describe_text as describe_error_text


def _tw(key: str, default: str, **kw) -> str:
    try:
        text = t(key, default=default, **kw)
    except TypeError:
        text = key
    if not text or text == key:
        try:
            return default.format(**kw)
        except Exception:
            return default
    return text


_PREVIEW_H = 150


class _FileFieldFilter(QObject):

    def __init__(self, on_file, on_click, normal_qss: str, hover_qss: str, parent=None):
        super().__init__(parent)
        self._on_file = on_file
        self._on_click = on_click
        self._normal_qss = normal_qss
        self._hover_qss = hover_qss

    @staticmethod
    def _local_paths(event):
        md = event.mimeData()
        if md is None or not md.hasUrls():
            return []
        return [u.toLocalFile() for u in md.urls() if u.isLocalFile()]

    def eventFilter(self, obj, event):
        et = event.type()
        if et in (QEvent.DragEnter, QEvent.DragMove):
            if self._local_paths(event):
                event.acceptProposedAction()
                if et == QEvent.DragEnter:
                    obj.setStyleSheet(self._hover_qss)
                return True
            return False
        if et == QEvent.DragLeave:
            obj.setStyleSheet(self._normal_qss)
            return False
        if et == QEvent.Drop:
            obj.setStyleSheet(self._normal_qss)
            paths = self._local_paths(event)
            if paths:
                event.acceptProposedAction()
                self._on_file(paths[0])
                return True
            return False
        if (et == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton
                and obj.isEnabled() and obj.rect().contains(event.position().toPoint())):
            self._on_click()
            return True
        return False


def _wrapped_tooltip(text: str, max_width_px: int = 260) -> str:
    escaped = (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    )
    return f'<div style="max-width:{max_width_px}px;">{escaped}</div>'


class ElidedLabel(QLabel):

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full_text = text
        self.setToolTip(text)
        super().setText(text)

    def setText(self, text: str):
        self._full_text = text
        self.setToolTip(text)
        self._apply_elision()

    def setFont(self, f):
        super().setFont(f)
        self._apply_elision()

    def resizeEvent(self, event):
        self._apply_elision()
        super().resizeEvent(event)

    def _apply_elision(self):
        metrics = QFontMetrics(self.font())
        elided = metrics.elidedText(self._full_text, Qt.ElideRight, max(self.width(), 1))
        super().setText(elided)

try:
    from utils.file_ops import load_added_vehicles_json
except ImportError:
    print("[DEBUG] generator: utils.file_ops.load_added_vehicles_json not available — using empty stub")
    def load_added_vehicles_json(): return {}

try:
    from core.file_ops import generate_multi_skin_mod
except ImportError:
    print("[DEBUG] generator: core.file_ops.generate_multi_skin_mod not available — generation disabled")
    generate_multi_skin_mod = None

_CONFIG_TYPES = ["Factory", "Custom", "Police"]

try:
    from core.settings import get_mods_folder_path as _get_mods_folder_path
except ImportError:
    print("[DEBUG] generator: core.settings.get_mods_folder_path not available — using empty stub")
    def _get_mods_folder_path(): return ""

try:
    from core.settings import get_data_dir as _get_data_dir
except ImportError:
    print("[DEBUG] generator: core.settings.get_data_dir not available — using fallback ~/BeamSkinStudio")
    def _get_data_dir(): return os.path.join(os.path.expanduser("~"), "BeamSkinStudio")

try:
    from PIL import Image as _PILImage
    _PIL_OK = True
except Exception as e:
    print(f"[DEBUG] PIL not available: {e}")
    _PIL_OK = False

try:
    from core.project_registry import add_or_update_entry as _reg_add
    print("[DEBUG] generator: project_registry imported OK")
except ImportError as _reg_imp_exc:
    print(f"[DEBUG] generator: project_registry not available: {_reg_imp_exc} — registry disabled")
    def _reg_add(path, data): pass

try:
    from gui.components.project_browser import ProjectBrowserDialog
    print("[DEBUG] generator: ProjectBrowserDialog imported OK")
except ImportError as _pb_imp_exc:
    print(f"[DEBUG] generator: ProjectBrowserDialog not available: {_pb_imp_exc} — will fall back to file dialog")
    ProjectBrowserDialog = None

try:
    from gui.components.model_preview_panel import ModelPreviewWindow as _ModelPreviewWindow
except Exception as _mp_exc:
    print(f"[DEBUG] generator: 3D preview unavailable: {type(_mp_exc).__name__}: {_mp_exc}")
    _ModelPreviewWindow = None


_PRESET_KIND_LAYER_FACTORS      = "layer_factors"
_PRESET_KIND_MATERIAL_PROPERTIES = "material_properties"

_PRESET_SOURCE_BUILTIN = "builtin"
_PRESET_SOURCE_USER    = "user"

_PRESET_LIST_MIN_HEIGHT = 6 * 48 + 5 * 8

_BUILTIN_PRESETS = {
    _PRESET_KIND_LAYER_FACTORS: {
        "Car Paint": {
            "metallic_factor": 1.0,
            "roughness_factor": 0.5,
            "clear_coat_factor": 1.0,
            "clear_coat_roughness_factor": 0.04,
            "retroreflectivity": 0.0,
        },
        "Glossy Decals": {
            "metallic_factor": 0.0,
            "roughness_factor": 0.15,
            "clear_coat_factor": 1.0,
            "clear_coat_roughness_factor": 0.05,
            "retroreflectivity": 0.0,
        },
        "Neon Satin": {
            "metallic_factor": 0.80,
            "roughness_factor": 0.65,
            "clear_coat_factor": 1.00,
            "clear_coat_roughness_factor": 0.05,
            "retroreflectivity": 0.0,
        },
        "Matte": {
            "metallic_factor": 0.0,
            "roughness_factor": 0.9,
            "clear_coat_factor": 0.0,
            "clear_coat_roughness_factor": 0.0,
            "retroreflectivity": 0.0,
        },
    },
    _PRESET_KIND_MATERIAL_PROPERTIES: {
        "Car Paint": {
            "__all__": {
                "metallicFactor": 1.0,
                "roughnessFactor": 0.5,
                "clearCoatFactor": 1.0,
                "clearCoatRoughnessFactor": 0.04,
            }
        },
        "Glossy Decals": {
            "__all__": {
                "clearCoatFactor": 1.0,
                "clearCoatRoughnessFactor": 0.05,
                "roughnessFactor": 0.15,
                "metallicFactor": 0,
            }
        },
        "Neon Satin": {
            "__all__": {
                "metallicFactor": 0.80,
                "roughnessFactor": 0.65,
                "clearCoatFactor": 1.00,
                "clearCoatRoughnessFactor": 0.05,
            }
        },
        "Matte": {
            "__all__": {
                "metallicFactor": 0.0,
                "roughnessFactor": 0.9,
                "clearCoatFactor": 0.0,
                "clearCoatRoughnessFactor": 0.0,
            }
        },
    }
}


def _presets_dir(kind: str) -> str:
    path = os.path.join(_get_data_dir(), "presets", kind)
    return path


def _sanitize_preset_filename(name: str) -> str:
    keep = "-_ ()"
    cleaned = "".join(c for c in name if c.isalnum() or c in keep).strip()
    if not cleaned:
        print(f"[DEBUG] _sanitize_preset_filename: {name!r} sanitized to empty — falling back to 'preset'")
        return "preset"
    return cleaned


def _list_user_presets(kind: str) -> List[str]:
    d = _presets_dir(kind)
    entries = []
    skipped = 0
    if os.path.isdir(d):
        for fn in os.listdir(d):
            if not fn.lower().endswith(".json"):
                continue
            fp = os.path.join(d, fn)
            try:
                with open(fp, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                name = data.get("name") or os.path.splitext(fn)[0]
                mtime = os.path.getmtime(fp)
            except Exception as exc:
                print(f"[DEBUG] _list_presets: failed to read {fp!r}: {exc}")
                skipped += 1
                continue
            entries.append((name, mtime))
    else:
        print(f"[DEBUG] _list_presets: no user preset dir for kind={kind!r} ({d!r})")

    entries.sort(key=lambda e: e[1], reverse=True)
    result = [name for name, _mtime in entries]
    print(f"[DEBUG] _list_user_presets: kind={kind!r} found={len(result)} skipped={skipped}")
    return result


def _list_builtin_presets(kind: str) -> List[str]:
    return list(_BUILTIN_PRESETS.get(kind, {}).keys())


def _list_presets(kind: str, source: str) -> List[str]:
    if source == _PRESET_SOURCE_BUILTIN:
        return _list_builtin_presets(kind)
    return _list_user_presets(kind)


def _user_preset_exists(kind: str, name: str) -> bool:
    return os.path.isfile(_preset_filepath(kind, name))


def _resolve_preset_source(kind: str, name: str, source: str = "") -> str:
    if source in (_PRESET_SOURCE_BUILTIN, _PRESET_SOURCE_USER):
        return source
    if _user_preset_exists(kind, name):
        return _PRESET_SOURCE_USER
    if name in _BUILTIN_PRESETS.get(kind, {}):
        return _PRESET_SOURCE_BUILTIN
    return _PRESET_SOURCE_USER


def _preset_filepath(kind: str, name: str) -> str:
    return os.path.join(_presets_dir(kind), _sanitize_preset_filename(name) + ".json")


def _save_preset(kind: str, name: str, values: Dict[str, Any]) -> bool:
    name = name.strip()
    if not name:
        print("[DEBUG] _save_preset: aborted — empty name")
        return False
    if name in _BUILTIN_PRESETS.get(kind, {}):
        print(f"[DEBUG] _save_preset: {name!r} matches a built-in preset — "
              f"saving as a separate user preset (built-in is untouched)")
    d = _presets_dir(kind)
    try:
        os.makedirs(d, exist_ok=True)
        with open(_preset_filepath(kind, name), "w", encoding="utf-8") as fh:
            json.dump({"name": name, "values": values}, fh, indent=2, ensure_ascii=False)
        print(f"[DEBUG] _save_preset: saved {kind}/{name!r}")
        return True
    except Exception as exc:
        print(f"[DEBUG] _save_preset: failed to save {kind}/{name}: {exc}")
        return False


def _load_preset(kind: str, name: str,
                 source: str = _PRESET_SOURCE_USER) -> Optional[Dict[str, Any]]:
    if source == _PRESET_SOURCE_BUILTIN:
        builtin = _BUILTIN_PRESETS.get(kind, {}).get(name)
        if builtin is None:
            print(f"[DEBUG] _load_preset: no built-in {kind}/{name!r}")
        return builtin
    fp = _preset_filepath(kind, name)
    if not os.path.isfile(fp):
        print(f"[DEBUG] _load_preset: {kind}/{name!r} not found at {fp!r}")
        return None
    try:
        with open(fp, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data.get("values")
    except Exception as exc:
        print(f"[DEBUG] _load_preset: failed to load {kind}/{name}: {exc}")
        return None


def _delete_preset(kind: str, name: str,
                   source: str = _PRESET_SOURCE_USER) -> bool:
    if source == _PRESET_SOURCE_BUILTIN:
        print(f"[DEBUG] _delete_preset: refusing to delete built-in {kind}/{name!r}")
        return False
    fp = _preset_filepath(kind, name)
    try:
        if os.path.isfile(fp):
            os.remove(fp)
            print(f"[DEBUG] _delete_preset: deleted {kind}/{name!r}")
            return True
        print(f"[DEBUG] _delete_preset: {kind}/{name!r} not found — nothing to delete")
    except Exception as exc:
        print(f"[DEBUG] _delete_preset: failed to delete {kind}/{name}: {exc}")
    return False


print("[DEBUG] Loading class: GeneratorTab")


def _load_pixmap_robust(path: str, max_w: int = 400, max_h: int = 200,
                        uncapped: bool = False) -> Optional[QPixmap]:
    print(f"[DEBUG] _load_pixmap_robust: loading {path!r} (max={max_w}x{max_h})")

    _PREVIEW_CAP_W = 16384 if uncapped else 2560
    _PREVIEW_CAP_H = 16384 if uncapped else 1440

    ext = os.path.splitext(path)[1].lower()

    def _scale(px: QPixmap) -> QPixmap:
        if px.isNull():
            return px
        return px.scaled(max_w, max_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)

    def _qt_load() -> Optional[QPixmap]:
        if _PIL_OK:
            try:
                _PILImage.MAX_IMAGE_PIXELS = None
                with _PILImage.open(path) as _probe:
                    native_w, native_h = _probe.size
                if native_w > _PREVIEW_CAP_W or native_h > _PREVIEW_CAP_H:
                    print(
                        f"[DEBUG] _qt_load: native {native_w}x{native_h} exceeds 1440p cap "
                        f"— deferring to PIL for {os.path.basename(path)}"
                    )
                    return None
            except Exception:
                pass
        px = QPixmap(path)
        return _scale(px) if not px.isNull() else None

    def _pil_load() -> Optional[QPixmap]:
        if not _PIL_OK:
            return None
        try:
            from PySide6.QtGui import QImage
            _PILImage.MAX_IMAGE_PIXELS = None
            img = _PILImage.open(path)
            img.thumbnail((_PREVIEW_CAP_W, _PREVIEW_CAP_H), _PILImage.Resampling.LANCZOS)
            img.thumbnail((max_w, max_h), _PILImage.Resampling.LANCZOS)
            img = img.convert("RGBA")
            data = img.tobytes("raw", "RGBA")
            qi = QImage(data, img.width, img.height, QImage.Format.Format_RGBA8888)
            px = QPixmap.fromImage(qi)
            return _scale(px) if not px.isNull() else None
        except Exception as e:
            print(f"[DEBUG] PIL load failed for {os.path.basename(path)}: {e}")
            return None

    if ext in (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tga"):
        result = _qt_load()
        if result:
            print(f"[DEBUG] _load_pixmap_robust: loaded via Qt ({ext}): {os.path.basename(path)}")
            return result
        result = _pil_load()
        if result:
            print(f"[DEBUG] _load_pixmap_robust: loaded via PIL fallback ({ext}): {os.path.basename(path)}")
        else:
            print(f"[DEBUG] _load_pixmap_robust: ALL strategies failed for {ext} file: {os.path.basename(path)}")
        return result

    elif ext == ".dds":
        _SRGB_REMAP = {29: 28, 72: 71, 75: 74, 78: 77, 99: 98}

        def _patch_dxgi(data: bytes) -> bytes:
            import struct as _st
            if len(data) < 148 or data[:4] != b"DDS " or data[84:88] != b"DX10":
                return data
            fmt = _st.unpack_from("<I", data, 128)[0]
            remapped = _SRGB_REMAP.get(fmt)
            if remapped is None:
                return data
            print(f"[DEBUG] DDS sRGB remap {fmt}→{remapped}: {os.path.basename(path)}")
            p = bytearray(data)
            _st.pack_into("<I", p, 128, remapped)
            return bytes(p)

        def _imageio_load() -> Optional[QPixmap]:
            try:
                import io as _io
                import imageio.v2 as _iio
                import numpy as _np
                from PIL import Image as _PilImg
                from PySide6.QtGui import QImage
                _PilImg.MAX_IMAGE_PIXELS = None
                with open(path, "rb") as _fh:
                    raw = _fh.read()
                arr = _iio.imread(_io.BytesIO(_patch_dxgi(raw)))
                if arr is None or arr.size == 0:
                    return None
                if arr.ndim == 2:
                    arr = _np.stack([arr, arr, arr,
                                     _np.full(arr.shape, 255, dtype=_np.uint8)], axis=-1)
                elif arr.shape[2] == 3:
                    arr = _np.dstack([arr, _np.full(arr.shape[:2], 255, dtype=_np.uint8)])
                arr = arr[:, :, :4].astype(_np.uint8)
                h, w = arr.shape[:2]
                if w > _PREVIEW_CAP_W or h > _PREVIEW_CAP_H:
                    print(
                        f"[DEBUG] _imageio_load: native {w}x{h} exceeds 1440p cap "
                        f"— pre-scaling for {os.path.basename(path)}"
                    )
                    pil_img = _PilImg.fromarray(arr, "RGBA")
                    pil_img.thumbnail((_PREVIEW_CAP_W, _PREVIEW_CAP_H), _PilImg.Resampling.LANCZOS)
                    arr = _np.array(pil_img, dtype=_np.uint8)
                    h, w = arr.shape[:2]
                raw_bytes = bytes(arr.tobytes())
                qi = QImage(raw_bytes, w, h, w * 4, QImage.Format.Format_RGBA8888)
                qi = qi.copy()
                if qi.isNull():
                    return None
                px = QPixmap.fromImage(qi)
                return _scale(px) if not px.isNull() else None
            except Exception as e:
                print(f"[DEBUG] imageio load failed for {os.path.basename(path)}: {e}")
                return None

        def _wand_load() -> Optional[QPixmap]:
            try:
                from wand.image import Image as WandImage
                from PySide6.QtGui import QImage
                from PySide6.QtCore import QByteArray
                with open(path, "rb") as _fh:
                    raw = _fh.read()
                with WandImage(blob=_patch_dxgi(raw), format="dds") as img:
                    if img.width > _PREVIEW_CAP_W or img.height > _PREVIEW_CAP_H:
                        print(
                            f"[DEBUG] _wand_load: native {img.width}x{img.height} exceeds "
                            f"1440p cap — resizing in Wand for {os.path.basename(path)}"
                        )
                        img.transform(resize=f"{_PREVIEW_CAP_W}x{_PREVIEW_CAP_H}>")
                    blob = img.make_blob("png")
                qi = QImage()
                qi.loadFromData(QByteArray(blob))
                if qi.isNull():
                    return None
                px = QPixmap.fromImage(qi)
                return _scale(px) if not px.isNull() else None
            except Exception as e:
                print(f"[DEBUG] Wand load failed for {os.path.basename(path)}: {e}")
                return None

        result = _imageio_load()
        if result:
            print(f"[DEBUG] _load_pixmap_robust: loaded DDS via imageio: {os.path.basename(path)}")
            return result
        result = _wand_load()
        if result:
            print(f"[DEBUG] _load_pixmap_robust: loaded DDS via Wand fallback: {os.path.basename(path)}")
            return result
        result = _pil_load()
        if result:
            print(f"[DEBUG] _load_pixmap_robust: loaded DDS via PIL fallback: {os.path.basename(path)}")
            return result
        result = _qt_load()
        if result:
            print(f"[DEBUG] _load_pixmap_robust: loaded DDS via Qt fallback: {os.path.basename(path)}")
            return result
        print(f"[DEBUG] _load_pixmap_robust: ALL DDS strategies failed, showing placeholder: {os.path.basename(path)}")
        from PySide6.QtGui import QImage, QPainter, QColor, QFont as _QFont
        placeholder = QImage(max_w, 80, QImage.Format.Format_RGBA8888)
        placeholder.fill(QColor("#2a2a3a"))
        painter = QPainter(placeholder)
        painter.setPen(QColor("#a0a0c0"))
        f = _QFont(); f.setPointSize(10); f.setBold(True)
        painter.setFont(f)
        painter.drawText(
            placeholder.rect(), Qt.AlignCenter,
            f"🖼  DDS — {os.path.basename(path)}\n(preview not available)"
        )
        painter.end()
        return QPixmap.fromImage(placeholder)

    else:
        result = _pil_load()
        if result:
            print(f"[DEBUG] _load_pixmap_robust: loaded via PIL ({ext}): {os.path.basename(path)}")
            return result
        result = _qt_load()
        if result:
            print(f"[DEBUG] _load_pixmap_robust: loaded via Qt fallback ({ext}): {os.path.basename(path)}")
        else:
            print(f"[DEBUG] _load_pixmap_robust: ALL strategies failed for {ext} file: {os.path.basename(path)}")
        return result


def _set_entry(entry, text: str, placeholder: bool = False):
    if hasattr(entry, "set_text"):
        entry.set_text(text)
    else:
        entry.setText(text)


def _get_entry_text(entry) -> str:
    return entry.text() if hasattr(entry, "text") else ""


def _variant_label(carid: str, suffix: str) -> str:
    try:
        from core.config import get_variant_label
    except ImportError:
        return suffix.capitalize() if suffix else ""
    return get_variant_label(carid, suffix, suffix.capitalize() if suffix else "")


def _make_project_key(carid: str, variant_suffix: str) -> str:
    return f"{carid}__{variant_suffix}" if variant_suffix else carid


def _make_cube_icon(color: str, size: int = 48) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color))
    pen.setWidthF(size / 16)
    pen.setJoinStyle(Qt.RoundJoin)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    k = size / 48.0
    pts = [(24, 5), (40, 14.5), (40, 33.5), (24, 43), (8, 33.5), (8, 14.5)]
    pts = [QPointF(x * k, y * k) for x, y in pts]
    for i in range(6):
        p.drawLine(pts[i], pts[(i + 1) % 6])
    c = QPointF(24 * k, 24 * k)
    for i in (1, 3, 5):
        p.drawLine(c, pts[i])
    p.end()
    return QIcon(pix)


def _preview_texture_image(path: str, full_res: bool = False):
    cap = 16384 if full_res else 2048
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    native = reader.size()
    if native.isValid():
        target = native.scaled(cap, cap, Qt.KeepAspectRatio)
        if target != native:
            reader.setScaledSize(target)
    image = reader.read()
    if not image.isNull():
        if max(image.width(), image.height()) > cap:
            image = image.scaled(cap, cap, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        return image.convertToFormat(QImage.Format_RGBA8888)

    if _PIL_OK:
        try:
            _PILImage.MAX_IMAGE_PIXELS = None
            from core.model_preview.dds_compat import open_image as _open_dds
            with _open_dds(path) as source:
                source.thumbnail((cap, cap), _PILImage.Resampling.LANCZOS)
                rgba = source.convert("RGBA")
                data = rgba.tobytes("raw", "RGBA")
                return QImage(data, rgba.width, rgba.height, rgba.width * 4,
                              QImage.Format_RGBA8888).copy()
        except Exception as e:
            print(f"[WARNING] 3D preview: could not decode texture {path!r}: {type(e).__name__}: {e}")
    else:
        print(f"[WARNING] 3D preview: Qt could not decode texture {path!r}: {reader.errorString()}")
    return None


def _split_project_key(key: str):
    if "__" in key:
        base, suffix = key.split("__", 1)
        return base, suffix
    return key, ""


_ILLEGAL_NAME_CHARS = set('\\/:*?"<>|')

def _find_illegal_chars(name: str):
    return sorted({c for c in name if c in _ILLEGAL_NAME_CHARS})


class GeneratorTab(QWidget):
    _status_signal   = Signal(str)
    _progress_signal = Signal(int)
    _done_signal     = Signal(bool)
    _notify_signal   = Signal(str, str, int)

    def __init__(self, parent: QWidget,
                 notification_callback: Callable[[str, str, int], None] = None,
                 preview_manager=None,
                 **_kwargs):
        super().__init__(parent)
        print("[DEBUG] GeneratorTab.__init__: constructing tab")
        self.setStyleSheet(f"background:{COLORS['app_bg']};")

        self.show_notification = notification_callback or self._fallback_notification

        self.mod_name_entry_sidebar: Optional[QLineEdit] = None
        self.author_entry_sidebar:   Optional[QLineEdit] = None

        self.project_data: Dict = {"mod_name": "", "author": "", "cars": {}}
        self.selected_car_for_skin: Optional[str] = None
        self.selected_skin_index:   Optional[int]  = None
        self.editing_mode:          bool            = False
        self.expanded_car_id:       Optional[str]   = None

        self.config_types = _CONFIG_TYPES

        self._dds_path       = ""
        self._data_map_path  = ""
        self._color_map_path = ""
        self._dds_path_2       = ""
        self._data_map_path_2  = ""
        self._color_map_path_2 = ""
        self._emissive_dds_path = ""

        self._custom_layers: List[Dict[str, Any]] = []
        self._custom_layer_cards: List[Dict[str, Any]] = []
        self._layer_add_in_progress = False
        self._active_layer_target = False
        self._window_layer_capacity_cache: Dict[tuple[str, str], int] = {}
        self._window_layer_capacity_workers: Dict[
            tuple[str, str], _WindowLayerLimitWorker
        ] = {}
        self._window_layer_capacity_errors: Dict[tuple[str, str], str] = {}
        self._window_mesh_target_cache: Dict[str, List[Dict[str, Any]]] = {}
        self._window_mesh_target_workers: Dict[str, _WindowMeshTargetsWorker] = {}
        self._window_mesh_target_errors: Dict[str, str] = {}
        self._active_window_mesh_target: Optional[str] = None
        self._added_window_targets: List[str] = []
        self._window_groups: Dict[str, Dict[str, Any]] = {}
        self._pending_first_layers: set = set()

        self._pc_file_path   = ""
        self._jpg_file_path  = ""
        self._config_name    = ""
        self._data_map_photo_stash: Optional[QPixmap] = None
        self._current_project_path: Optional[str] = None
        self._project_dirty: bool = False
        self._project_emptied_since_load: bool = False

        self.material_properties_entries: Dict[str, Dict[str, QLineEdit]] = {}
        self._material_preset_row: Optional[QWidget] = None
        self._pending_material_preset: str = ""
        self._pending_material_preset_source: str = ""
        self.info_data_entries: Dict[str, QLineEdit] = {}
        self._info_field_originals: Dict[str, Any] = {}
        self.car_id_list: List = self._build_car_id_list()

        self._setup_ui()
        self._apply_gen_sidebar_width()
        self._setup_project_shortcuts()

        self._status_signal.connect(self._set_export_status)
        self._progress_signal.connect(self._progress_bar.setValue)
        self._done_signal.connect(self._on_generate_done)
        self._notify_signal.connect(lambda m, k, d: self.show_notification(m, k, d))
        self._pending_generate_button = None
        print("[DEBUG] GeneratorTab.__init__: done, UI ready")


    def _selected_variant_label(self) -> str:
        info = self.project_data["cars"].get(self.selected_car_for_skin, {})
        base = info.get("base_carid", self.selected_car_for_skin)
        return _variant_label(base, info.get("variant_suffix", ""))

    def _selected_variant_suffix(self) -> str:
        if not self.selected_car_for_skin:
            return ""
        info = self.project_data["cars"].get(self.selected_car_for_skin, {})
        return info.get("variant_suffix", "")

    def _is_variant(self) -> bool:
        return self._selected_variant_suffix() != ""

    def _needs_double_layer(self) -> bool:
        if not self._is_variant():
            return False
        base = self.project_data["cars"].get(self.selected_car_for_skin, {}) \
                   .get("base_carid", "")
        suffix = self._selected_variant_suffix()
        try:
            from core.config import is_single_layer_variant
        except ImportError:
            print("[DEBUG] _needs_double_layer: core.config.is_single_layer_variant not available — assuming double layer")
            def is_single_layer_variant(_c, _s): return False
        single_layer = is_single_layer_variant(base, suffix)
        result = not single_layer
        print(f"[DEBUG] _needs_double_layer: base={base!r} suffix={suffix!r} single_layer={single_layer} -> needs_double={result}")
        return result


    def _set_project_locked(self, locked: bool) -> None:
        self.setEnabled(not locked)
        self._set_toggles_dimmed(locked)
        self._set_glyph_buttons_dimmed(locked)
        try:
            mw = self.window()
            if mw and hasattr(mw, "sidebar"):
                mw.sidebar.set_locked(locked)
        except RuntimeError as exc:
            print(f"[DEBUG] _set_project_locked: sidebar gone (mid-rebuild): {exc}")

    def _set_toggles_dimmed(self, dimmed: bool) -> None:
        if not hasattr(self, "_dimmed_toggles"):
            self._dimmed_toggles = []

        if dimmed:
            _targets = list(self.findChildren(ToggleSwitch))
            _targets += self.findChildren(QComboBox, "windowMeshCombo")
            _targets += self.findChildren(QLineEdit, "projectSearchEdit")
            for tog in _targets:
                try:
                    if tog.graphicsEffect() is not None:
                        continue
                    effect = QGraphicsOpacityEffect(tog)
                    effect.setOpacity(0.35)
                    tog.setGraphicsEffect(effect)
                    self._dimmed_toggles.append(tog)
                except RuntimeError as exc:
                    print(f"[DEBUG] _set_toggles_dimmed: toggle gone: {exc}")
        else:
            for tog in self._dimmed_toggles:
                try:
                    tog.setGraphicsEffect(None)
                except RuntimeError as exc:
                    print(f"[DEBUG] _set_toggles_dimmed: toggle gone: {exc}")
            self._dimmed_toggles = []

    def _set_glyph_buttons_dimmed(self, dimmed: bool) -> None:
        if not hasattr(self, "_dimmed_glyph_buttons"):
            self._dimmed_glyph_buttons = []

        if dimmed:
            for btn in self.findChildren(QPushButton):
                try:
                    if any(ord(ch) > 0x2100 for ch in btn.text()):
                        if btn.graphicsEffect() is not None:
                            continue
                        effect = QGraphicsOpacityEffect(btn)
                        effect.setOpacity(0.45)
                        btn.setGraphicsEffect(effect)
                        self._dimmed_glyph_buttons.append(btn)
                except RuntimeError as exc:
                    print(f"[DEBUG] _set_glyph_buttons_dimmed: button gone: {exc}")
        else:
            for btn in self._dimmed_glyph_buttons:
                try:
                    btn.setGraphicsEffect(None)
                except RuntimeError as exc:
                    print(f"[DEBUG] _set_glyph_buttons_dimmed: button gone: {exc}")
            self._dimmed_glyph_buttons = []

    def _on_generate_done(self, success: bool):
        print(f"[DEBUG] _on_generate_done: success={success}")
        if success:
            self._guide_generated = True
            self._refresh_empty_state()

        self._set_project_locked(False)

        enabled = False
        try:
            mw = self.window()
            if mw and hasattr(mw, "topbar") and hasattr(mw.topbar, "generate_button"):
                mw.topbar.generate_button.setEnabled(True)
                enabled = True
        except RuntimeError as exc:
            print(f"[DEBUG] _on_generate_done: topbar generate_button gone (mid-rebuild): {exc}")

        if not enabled:
            btn = getattr(self, "_pending_generate_button", None)
            if btn is not None:
                try:
                    btn.setEnabled(True)
                    print("[DEBUG] _on_generate_done: re-enabled fallback pending_generate_button")
                except RuntimeError as exc:
                    print(f"[DEBUG] _on_generate_done: pending_generate_button deleted during refresh_ui(): {exc}")
            else:
                print("[DEBUG] _on_generate_done: no topbar button and no pending_generate_button to re-enable")
        self._pending_generate_button = None

        hide_delay = 2000 if success else 12000
        QTimer.singleShot(hide_delay, lambda: self._export_overlay.setVisible(False))

    def _fallback_notification(self, msg: str, kind: str = "info", duration: int = 3000):
        print(f"[{kind.upper()}] {msg}")


    def _build_car_id_list(self) -> List:
        vehicles = load_added_vehicles_json()
        state.added_vehicles.clear()
        state.added_vehicles.update(vehicles)
        car_list = []
        for cid, cname in state.vehicle_ids.items():
            if cid not in state.added_vehicles:
                car_list.append((cid, cname))
        for cid, cname in state.added_vehicles.items():
            car_list.append((cid, cname))
        result = sorted(car_list, key=lambda x: x[1].lower())
        print(f"[DEBUG] _build_car_id_list: {len(result)} vehicles ({len(vehicles)} added, {len(state.vehicle_ids)} known)")
        return result

    def refresh_vehicle_list(self):
        print("[DEBUG] refresh_vehicle_list: rebuilding vehicle list from state")
        self.car_id_list = self._build_car_id_list()
        self.refresh_project_display()


    def set_sidebar_references(self, mod_name_entry, author_entry):
        print("[DEBUG] set_sidebar_references: binding sidebar mod_name/author entries")
        self.mod_name_entry_sidebar = mod_name_entry
        self.author_entry_sidebar   = author_entry
        for entry in (mod_name_entry, author_entry):
            try:
                entry.textChanged.connect(self._refresh_empty_state)
            except Exception as exc:
                print(f"[DEBUG] set_sidebar_references: cannot watch {entry!r}: {exc}")
        if self.project_data.get("mod_name"):
            _set_entry(mod_name_entry, self.project_data["mod_name"])
        if self.project_data.get("author"):
            _set_entry(author_entry, self.project_data["author"])


    def _setup_project_shortcuts(self):
        print("[DEBUG] _setup_project_shortcuts: wiring Ctrl+S / Ctrl+Shift+S")

        save_sc = QShortcut(QKeySequence.Save, self)
        save_sc.activated.connect(self.save_project)
        self._save_shortcut = save_sc

        save_as_sc = QShortcut(QKeySequence("Ctrl+Shift+S"), self)
        save_as_sc.activated.connect(self.save_project_as)
        self._save_as_shortcut = save_as_sc

    def _sb_section_header(self, text: str) -> QFrame:
        frame, _lbl = self._sb_section_header_with_label(text)
        return frame

    def _sb_section_header_with_label(self, text: str):
        header = QFrame()
        header.setFixedHeight(30)
        header.setStyleSheet("background:transparent;border:none;")
        row = QHBoxLayout(header)
        row.setContentsMargins(6, 0, 10, 0)
        row.setSpacing(6)

        marker = QFrame()
        marker.setFixedSize(3, 14)
        marker.setStyleSheet(
            f"background:{COLORS['accent']};border:none;border-radius:1px;"
        )
        row.addWidget(marker)

        label = QLabel(text.upper())
        label.setFont(font(10, "bold"))
        label.setStyleSheet(
            f"QLabel{{color:{COLORS['text']};background:transparent;border:none;}}"
            f"QLabel:disabled{{color:{_muted()};}}"
        )
        row.addWidget(label)
        row.addStretch()
        return header, label

    def _sb_section_divider(self) -> QFrame:
        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet(f"background:{COLORS['border']};border:none;")
        return divider

    def _apply_gen_sidebar_width(self) -> None:
        metrics = QFontMetrics(font(13, "bold"))

        save_label = t("project.save_project", default="Save project")
        load_label = t("project.load_project", default="Load project")
        paired_row_width = (
            metrics.horizontalAdvance(save_label)
            + metrics.horizontalAdvance(load_label)
            + 24
            + 8
        )

        labels = [
            t("project.project_overview", default="Project Info"),
            t("project.save_project_as", default="Save project as..."),
            t("project.clear_project", default="Clear project"),
            t("project.vehicles_in_project", default="Vehicles in project"),
            t("common.search_vehicle", default="Search vehicles…"),
        ]
        try:
            labels.extend(state.added_vehicles.values())
        except Exception:
            pass
        longest = max(
            (metrics.horizontalAdvance(label) for label in labels),
            default=0,
        )
        longest = max(longest, paired_row_width)
        desired = max(300, min(420, longest + 80))
        self._gen_sidebar.setFixedWidth(desired)

    def _setup_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("GenSidebarFrame")
        sidebar.setFixedWidth(320)
        sidebar.setStyleSheet(f"""
            QFrame#GenSidebarFrame {{
                background-color: {COLORS.get('sidebar_bg', COLORS['frame_bg'])};
                border-right: 1px solid {COLORS['border']};
            }}
        """)
        self._gen_sidebar = sidebar

        sb_root = QVBoxLayout(sidebar)
        sb_root.setContentsMargins(0, 0, 0, 0)
        sb_root.setSpacing(0)

        sb_scroll = QScrollArea()
        sb_scroll.setWidgetResizable(True)
        sb_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sb_scroll.setStyleSheet(f"""
            QScrollArea {{ background:transparent; border:none; }}
            QScrollArea > QWidget > QWidget {{ background:transparent; }}
        """)

        sb_inner = QWidget()
        sb_inner.setStyleSheet("background:transparent;")
        sb = QVBoxLayout(sb_inner)
        sb.setContentsMargins(14, 14, 14, 14)
        sb.setSpacing(8)

        info_panel = QFrame()
        info_panel.setObjectName("genInfoPanel")
        info_panel.setStyleSheet(f"""
            QFrame#genInfoPanel {{
                background: {COLORS['card_bg']};
                border: 1px solid {COLORS['border']};
                border-radius: 10px;
            }}
        """)
        info_layout = QVBoxLayout(info_panel)
        info_layout.setContentsMargins(8, 8, 8, 8)
        info_layout.setSpacing(6)
        _info_hdr, self._proj_hdr_lbl = self._sb_section_header_with_label(
            t("project.project_overview", default="Project Info")
        )
        info_layout.addWidget(_info_hdr)

        btn_row1 = QHBoxLayout()
        self._save_btn = self._mk_btn(
            t("project.save_project"), self.save_project, "primary", height=30
        )
        self._load_btn = self._mk_btn(
            t("project.load_project"), self.load_project, "primary", height=30
        )
        btn_row1.addWidget(self._save_btn)
        btn_row1.addWidget(self._load_btn)
        info_layout.addLayout(btn_row1)

        btn_row2 = QHBoxLayout()
        self._save_as_btn = self._mk_btn(
            t("project.save_project_as", default="Save as..."),
            self.save_project_as, "primary", height=26, font_size=11,
        )
        self._clear_btn = self._mk_btn(
            t("project.clear_project"), self.clear_project, "danger", height=26, font_size=11,
        )
        btn_row2.addWidget(self._save_as_btn)
        btn_row2.addWidget(self._clear_btn)
        info_layout.addLayout(btn_row2)

        sb.addWidget(info_panel)
        sb.addWidget(self._sb_section_divider())

        veh_panel = QFrame()
        veh_panel.setObjectName("genVehPanel")
        veh_panel.setStyleSheet(f"""
            QFrame#genVehPanel {{
                background: {COLORS['card_bg']};
                border: 1px solid {COLORS['border']};
                border-radius: 10px;
            }}
        """)
        veh_layout = QVBoxLayout(veh_panel)
        veh_layout.setContentsMargins(8, 8, 8, 8)
        veh_layout.setSpacing(6)

        _veh_hdr, self._veh_lbl = self._sb_section_header_with_label(
            t("project.vehicles_in_project", default="Vehicles in project")
        )
        veh_layout.addWidget(_veh_hdr)

        self._project_search = QLineEdit()
        self._project_search.setPlaceholderText(t("common.search_vehicle"))
        self._project_search.setClearButtonEnabled(True)
        self._project_search.setMinimumHeight(34)
        self._project_search.setFont(font(12))
        self._project_search.setStyleSheet(f"""
            QLineEdit {{
                background:{COLORS['frame_bg']};
                color:{COLORS['text']};
                border:1px solid {COLORS['border']};
                border-radius:8px;
                padding:5px 10px;
                font-size:12px;
            }}
            QLineEdit:focus {{ border-color:{COLORS.get('border_focus', COLORS['accent'])}; }}
            QLineEdit:disabled {{ color:{_muted()};border-color:{COLORS['border']}; }}
        """)
        self._project_search.setObjectName("projectSearchEdit")
        self._project_search.textChanged.connect(self.refresh_project_display)
        veh_layout.addWidget(self._project_search)

        proj_scroll = QScrollArea()
        proj_scroll.setWidgetResizable(True)
        proj_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        proj_scroll.setStyleSheet("""
            QScrollArea{background:transparent;border:none;}
            QScrollArea>QWidget>QWidget{background:transparent;}
        """)
        self._project_overview_frame = QWidget()
        self._project_overview_frame.setStyleSheet("background:transparent;")
        self._proj_layout = QVBoxLayout(self._project_overview_frame)
        self._proj_layout.setContentsMargins(0, 0, 4, 0)
        self._proj_layout.setSpacing(4)
        proj_scroll.setWidget(self._project_overview_frame)
        veh_layout.addWidget(proj_scroll, 1)

        sb.addWidget(veh_panel, 1)
        sb.addStretch()

        sb_scroll.setWidget(sb_inner)
        sb_root.addWidget(sb_scroll)

        root.addWidget(sidebar)

        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        right_scroll.setStyleSheet("""
            QScrollArea{background:transparent;border:none;}
            QScrollArea>QWidget>QWidget{background:transparent;}
        """)
        right_inner = QWidget()
        right_inner.setStyleSheet(f"background:{COLORS['app_bg']};")
        self._right_col = QVBoxLayout(right_inner)
        self._right_col.setContentsMargins(20, 20, 20, 20)
        self._right_col.setSpacing(12)

        self._guide_strip = self._build_guide_strip()
        self._right_col.addWidget(self._guide_strip)

        self._add_skin_label = QLabel(t("project.add_skins_header"))
        self._add_skin_label.setFont(font(18, "bold"))
        self._add_skin_label.setStyleSheet(
            _label_qss()
        )
        self._add_skin_label.setVisible(False)
        self._form_subtitle = QLabel("")
        self._form_subtitle.setFont(font(11))
        self._form_subtitle.setWordWrap(True)
        self._form_subtitle.setStyleSheet(_label_qss("text_secondary"))
        self._form_subtitle.setVisible(False)
        _head_text = QVBoxLayout()
        _head_text.setSpacing(2)
        _head_text.addWidget(self._add_skin_label)
        _head_text.addWidget(self._form_subtitle)
        _skin_head = QHBoxLayout()
        _skin_head.setContentsMargins(0, 0, 0, 0)
        _skin_head.addLayout(_head_text, 1)
        self._right_col.addLayout(_skin_head)

        self._preview3d_btn = None
        self._preview3d_win = None
        self._preview3d_sig = None
        if _ModelPreviewWindow is not None:
            self._build_preview3d_button(_skin_head)

        self._variant_banner = QLabel("")
        self._variant_banner.setFont(font(12))
        self._variant_banner.setWordWrap(True)
        self._variant_banner.setStyleSheet(f"""
            QLabel {{
                background:{COLORS['frame_bg']};
                color:{COLORS['text']};
                border:1px solid {COLORS['accent']};
                border-radius:8px;
                padding:8px 12px;
            }}
        """)
        self._variant_banner.setVisible(False)
        self._right_col.addWidget(self._variant_banner)

        self._skin_card = self._mk_card()
        self._skin_card.setVisible(False)
        self._right_col.addWidget(self._skin_card)
        self._build_skin_form(self._skin_card)

        self._empty_state = self._build_empty_state()
        self._right_col.addWidget(self._empty_state)

        self._right_col.addStretch()
        right_scroll.setWidget(right_inner)

        right_wrapper = QWidget()
        right_wrapper.setStyleSheet("background:transparent;")
        right_wrap_layout = QVBoxLayout(right_wrapper)
        right_wrap_layout.setContentsMargins(0, 0, 0, 0)
        right_wrap_layout.setSpacing(0)
        right_wrap_layout.addWidget(right_scroll, 1)

        self._btn_row_widget = QWidget()
        self._btn_row_widget.setStyleSheet(f"""
            background:{COLORS['app_bg']};
            border-top:1px solid {COLORS['border']};
        """)
        self._btn_row_widget.setVisible(False)
        btn_row = QHBoxLayout(self._btn_row_widget)
        btn_row.setContentsMargins(20, 10, 20, 10)
        btn_row.setSpacing(8)

        self.add_skin_btn = self._mk_btn(
            t("project.add_skin"), self.add_skin_to_selected_car,
            "primary", height=40, font_size=13
        )
        self.add_skin_btn.setFixedWidth(200)
        btn_row.addWidget(self.add_skin_btn)

        self.cancel_edit_btn = self._mk_btn(
            t("project.cancel_edit"), self.cancel_skin_editing,
            "danger", width=100, height=40, font_size=13
        )
        self.cancel_edit_btn.setVisible(False)
        btn_row.addWidget(self.cancel_edit_btn)

        self._ready_lbl = QLabel("")
        self._ready_lbl.setFont(font(11))
        self._ready_lbl.setWordWrap(True)
        self._ready_lbl.setStyleSheet(_label_qss("text_secondary"))
        btn_row.addSpacing(8)
        btn_row.addWidget(self._ready_lbl, 1)

        right_wrap_layout.addWidget(self._btn_row_widget)
        root.addWidget(right_wrapper, 1)

        self._build_export_overlay()
        self._refresh_empty_state()

    def _build_export_overlay(self):
        self._export_overlay = QFrame(self)
        self._export_overlay.setStyleSheet(f"""
            QFrame {{
                background:{COLORS['frame_bg']};
                border:1px solid {COLORS['accent']};
                border-radius:10px;
            }}
        """)
        self._export_overlay.setFixedWidth(320)
        self._export_overlay.setVisible(False)

        ov_col = QVBoxLayout(self._export_overlay)
        ov_col.setContentsMargins(14, 12, 14, 12)
        ov_col.setSpacing(8)

        self._export_status = QLabel("")
        self._export_status.setFont(font(12, "bold"))
        self._export_status.setWordWrap(True)
        self._export_status.setStyleSheet(
            f"color:{COLORS['text']};background:transparent;border:none;"
        )
        ov_col.addWidget(self._export_status)

        self._progress_bar = QProgressBar()
        self._progress_bar.setFixedHeight(8)
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setStyleSheet(f"""
            QProgressBar {{
                background:{COLORS['app_bg']};
                border-radius:4px;
                border:none;
            }}
            QProgressBar::chunk {{
                background:{COLORS['accent']};
                border-radius:4px;
            }}
        """)
        ov_col.addWidget(self._progress_bar)

        self._reposition_export_overlay()

    def _set_export_status(self, text: str):
        self._export_status.setText(text)
        if self._export_overlay.isVisible():
            self._reposition_export_overlay()

    def _reposition_export_overlay(self):
        if not hasattr(self, "_export_overlay"):
            return
        margin = 20
        self._export_overlay.adjustSize()
        x = self.width()  - self._export_overlay.width()  - margin
        y = self.height() - self._export_overlay.height() - margin
        self._export_overlay.move(max(margin, x), max(margin, y))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reposition_export_overlay()


    def _remember_text(self, widget, key: str, default: str, method: str = "setText", **kw):
        getattr(widget, method)(_tw(key, default, **kw))
        if not hasattr(self, "_i18n_widgets"):
            self._i18n_widgets = []
        self._i18n_widgets.append((widget, key, default, method, kw))
        return widget

    def _segmented_qss(self) -> str:
        return f"""
            QPushButton {{
                background:{COLORS['sidebar_bg']};
                color:{COLORS['text_secondary']};
                border:1px solid {COLORS['border']};
                border-radius:6px;
                padding:4px 12px;
            }}
            QPushButton:hover {{
                background:{COLORS['card_hover']};
            }}
            QPushButton:checked {{
                background:{COLORS['accent']};
                color:{COLORS['accent_text']};
                border-color:{COLORS['accent']};
                font-weight:600;
            }}
            QPushButton:disabled {{
                background:{COLORS['sidebar_bg']};
                color:{_muted()};
                border-color:{COLORS['border']};
            }}
            QPushButton:checked:disabled {{
                background:{COLORS['border']};
                color:{_muted()};
                border-color:{COLORS['border']};
            }}
        """

    def _mk_section(self, parent: QVBoxLayout, number: int, title_key: str,
                    title_default: str, sub_key: str, sub_default: str) -> QVBoxLayout:
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(10)
        badge = QLabel(str(number))
        badge.setFixedSize(26, 26)
        badge.setAlignment(Qt.AlignCenter)
        badge.setFont(font(12, "bold"))
        badge.setStyleSheet(
            f"background:{COLORS['accent']};color:{COLORS['accent_text']};"
            "border:none;border-radius:13px;"
        )
        head.addWidget(badge, 0, Qt.AlignTop)
        text_col = QVBoxLayout()
        text_col.setSpacing(0)
        title = QLabel()
        title.setFont(font(14, "bold"))
        title.setStyleSheet(_label_qss())
        self._remember_text(title, title_key, title_default)
        text_col.addWidget(title)
        sub = QLabel()
        sub.setFont(font(10))
        sub.setWordWrap(True)
        sub.setStyleSheet(_label_qss("text_secondary"))
        self._remember_text(sub, sub_key, sub_default)
        text_col.addWidget(sub)
        head.addLayout(text_col, 1)
        parent.addLayout(head)

        body = QVBoxLayout()
        body.setContentsMargins(36, 2, 0, 0)
        body.setSpacing(8)
        parent.addLayout(body)
        return body

    def _mk_separator(self) -> QFrame:
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background:{COLORS['border']};border:none;")
        return line

    def _mk_option_row(self, title_lbl: QLabel, desc_key: str, desc_default: str,
                       right: QWidget, remember: bool = True):
        row = QFrame()
        row.setObjectName("genOptionRow")
        row.setStyleSheet(f"""
            QFrame#genOptionRow {{
                background:{COLORS['frame_bg']};
                border:1px solid {COLORS['border']};
                border-radius:8px;
            }}
        """)
        h = QHBoxLayout(row)
        h.setContentsMargins(12, 8, 12, 8)
        h.setSpacing(12)
        txt = QVBoxLayout()
        txt.setSpacing(1)
        title_lbl.setFont(font(12, "bold"))
        title_lbl.setStyleSheet(_label_qss())
        txt.addWidget(title_lbl)
        desc = QLabel()
        desc.setFont(font(10))
        desc.setWordWrap(True)
        desc.setStyleSheet(_label_qss("text_secondary"))
        if remember:
            self._remember_text(desc, desc_key, desc_default)
        else:
            desc.setText(_tw(desc_key, desc_default))
        txt.addWidget(desc)
        h.addLayout(txt, 1)
        h.addWidget(right, 0, Qt.AlignVCenter)
        return row, desc

    def _mk_file_field(self, parent: QVBoxLayout, label: QLabel, entry_attr: str,
                       browse_attr: str, browse_cmd, kind: str) -> None:
        parent.addWidget(label)
        row = QHBoxLayout()
        entry = QLineEdit()
        entry.setReadOnly(True)
        entry.setFixedHeight(36)
        entry.setFont(font(12))
        entry.setStyleSheet(self._entry_style())
        row.addWidget(entry)
        btn = self._mk_btn(t("common.browse"), browse_cmd,
                           "primary", width=100, height=36, font_size=11)
        row.addWidget(btn)
        parent.addLayout(row)
        setattr(self, entry_attr, entry)
        setattr(self, browse_attr, btn)
        self._wire_file_field(entry, kind, browse_cmd)

    def _wire_file_field(self, entry: QLineEdit, kind: str, browse_cmd) -> None:
        entry.setCursor(Qt.PointingHandCursor)
        entry.setPlaceholderText(
            _tw("project.drop_or_browse", "Drop a file here or click to browse")
        )
        flt = _FileFieldFilter(
            lambda path, k=kind: self._apply_file(k, path, check_ext=True),
            browse_cmd, self._entry_style(), self._drop_hover_style(), entry,
        )
        entry.installEventFilter(flt)
        self._file_entries.append(entry)

        def _changed(text, e=entry):
            if not text:
                e.setToolTip("")
            self._update_ready_state()
        entry.textChanged.connect(_changed)

    def _drop_hover_style(self) -> str:
        return self._entry_style() + f"""
            QLineEdit {{
                border:2px dashed {COLORS['accent']};
                background:{COLORS['card_hover']};
            }}
        """

    def _mk_preview_label(self) -> QLabel:
        lbl = QLabel()
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setStyleSheet("background:transparent;border:none;")
        lbl.setFixedHeight(_PREVIEW_H + 6)
        lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        lbl.setWordWrap(True)
        lbl.setVisible(False)
        return lbl

    def _build_skin_form(self, card: QFrame):
        self._i18n_widgets = getattr(self, "_i18n_widgets", [])
        self._file_entries: List[QLineEdit] = []
        col = QVBoxLayout(card)
        col.setContentsMargins(18, 18, 18, 18)
        col.setSpacing(12)

        name_body = self._mk_section(
            col, 1, "project.section_name", "Name",
            "project.section_name_sub", "What the skin is called in the game's paint menu.",
        )
        self._skin_name_lbl = QLabel(t("project.skin_name"))
        self._skin_name_lbl.setFont(font(12, "bold"))
        self._skin_name_lbl.setStyleSheet(_label_qss())
        self._skin_name_lbl.setVisible(False)
        name_body.addWidget(self._skin_name_lbl)
        self.skin_name_entry = QLineEdit()
        self.skin_name_entry.setPlaceholderText(t("project.skin_name_placeholder"))
        self.skin_name_entry.setFixedHeight(36)
        self.skin_name_entry.setFont(font(13))
        self.skin_name_entry.setStyleSheet(self._entry_style())
        name_body.addWidget(self.skin_name_entry)
        self._skin_name_hint = QLabel("")
        self._skin_name_hint.setFont(font(10))
        self._skin_name_hint.setWordWrap(True)
        self._skin_name_hint.setStyleSheet(
            f"color:{COLORS.get('error', '#e74c3c')};background:transparent;border:none;"
        )
        self._skin_name_hint.setVisible(False)
        name_body.addWidget(self._skin_name_hint)
        self.skin_name_entry.textChanged.connect(self._on_skin_name_changed)

        col.addWidget(self._mk_separator())

        tex_body = self._mk_section(
            col, 2, "project.section_texture", "Texture",
            "project.section_texture_sub", "Choose how the skin is painted, then add the file(s).",
        )

        self._clr_lbl = QLabel(t("project.colorable"))
        self._colorable_toggle = ToggleSwitch()
        self._colorable_toggle.stateChanged.connect(self._toggle_colorable)
        _hidden_clr = QWidget()
        _hidden_clr_l = QHBoxLayout(_hidden_clr)
        _hidden_clr_l.setContentsMargins(0, 0, 0, 0)
        _hidden_clr_l.addWidget(self._clr_lbl)
        _hidden_clr_l.addWidget(self._colorable_toggle)
        _hidden_clr.setVisible(False)
        tex_body.addWidget(_hidden_clr)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(4)
        self._tex_mode_dds_btn = QPushButton()
        self._tex_mode_clr_btn = QPushButton()
        self._remember_text(self._tex_mode_dds_btn, "project.tex_mode_dds", "Single texture (.dds)")
        self._remember_text(self._tex_mode_clr_btn, "project.tex_mode_colorable", "Colorable (2 .png maps)")
        for b in (self._tex_mode_dds_btn, self._tex_mode_clr_btn):
            b.setCheckable(True)
            b.setFixedHeight(34)
            b.setFont(font(11))
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(self._segmented_qss())
            mode_row.addWidget(b, 1)
        self._tex_mode_dds_btn.setChecked(True)
        self._tex_mode_dds_btn.clicked.connect(lambda: self._set_texture_mode(False))
        self._tex_mode_clr_btn.clicked.connect(lambda: self._set_texture_mode(True))
        tex_body.addLayout(mode_row)

        self._tex_mode_desc = QLabel("")
        self._tex_mode_desc.setFont(font(10))
        self._tex_mode_desc.setWordWrap(True)
        self._tex_mode_desc.setStyleSheet(_label_qss("text_secondary"))
        tex_body.addWidget(self._tex_mode_desc)

        panel_qss = """
            QWidget#{name} {{
                background:{bg};
                border:1px solid {border};
                border-radius:10px;
            }}
        """

        self._dds_widget = QWidget()
        self._dds_widget.setObjectName("ddsPanel")
        self._dds_widget.setStyleSheet(panel_qss.format(
            name="ddsPanel", bg=COLORS['frame_bg'], border=COLORS['border']))
        dds_col = QVBoxLayout(self._dds_widget)
        dds_col.setContentsMargins(10, 10, 10, 10)
        dds_col.setSpacing(4)
        self._dds_label_1 = self._mk_label(t("project.dds_texture"), bold=True)
        self._mk_file_field(dds_col, self._dds_label_1, "dds_entry", "_dds_browse",
                            self.browse_dds, "dds")

        self._dds_section_2 = QWidget()
        self._dds_section_2.setStyleSheet("background:transparent;")
        self._dds_section_2.setVisible(False)
        dds_sec2_col = QVBoxLayout(self._dds_section_2)
        dds_sec2_col.setContentsMargins(0, 6, 0, 0)
        dds_sec2_col.setSpacing(4)
        self._dds_label_2 = self._mk_label(t("project.dds_texture_variant_body"), bold=True)
        self._mk_file_field(dds_sec2_col, self._dds_label_2, "dds_entry_2", "_dds_browse_2",
                            self.browse_dds_2, "dds2")
        dds_col.addWidget(self._dds_section_2)
        tex_body.addWidget(self._dds_widget)

        self._colorable_widget = QWidget()
        self._colorable_widget.setObjectName("colorablePanel")
        self._colorable_widget.setStyleSheet(panel_qss.format(
            name="colorablePanel", bg=COLORS['frame_bg'], border=COLORS['border']))
        self._colorable_widget.setVisible(False)
        clr_col = QVBoxLayout(self._colorable_widget)
        clr_col.setContentsMargins(10, 10, 10, 10)
        clr_col.setSpacing(4)

        self._clr_body1_lbl = QLabel(t("project.normal_body"))
        self._clr_body1_lbl.setFont(font(11, "bold"))
        self._clr_body1_lbl.setStyleSheet(
            f"color:{COLORS['accent']};background:transparent;border:none;"
        )
        self._clr_body1_lbl.setVisible(False)
        clr_col.addWidget(self._clr_body1_lbl)
        self._base_color_map_lbl_1 = self._mk_label(t("project.base_Color_Map"), bold=True)
        self._mk_file_field(clr_col, self._base_color_map_lbl_1, "data_map_entry", "_dm_browse",
                            self._browse_data_map, "data")
        self._color_palette_map_lbl_1 = self._mk_label(t("project.color_Palette_Map"), bold=True)
        self._mk_file_field(clr_col, self._color_palette_map_lbl_1, "color_map_entry", "_cm_browse",
                            self._browse_color_map, "color")

        self._clr_body2_section = QWidget()
        self._clr_body2_section.setStyleSheet("background:transparent;")
        self._clr_body2_section.setVisible(False)
        body2_col = QVBoxLayout(self._clr_body2_section)
        body2_col.setContentsMargins(0, 6, 0, 0)
        body2_col.setSpacing(4)
        self._clr_body2_lbl = QLabel(t("project.variant_body"))
        self._clr_body2_lbl.setFont(font(11, "bold"))
        self._clr_body2_lbl.setStyleSheet(
            f"color:{COLORS['accent']};background:transparent;border:none;"
        )
        body2_col.addWidget(self._clr_body2_lbl)
        self._base_color_map_lbl_2 = self._mk_label(t("project.base_Color_Map"), bold=True)
        self._mk_file_field(body2_col, self._base_color_map_lbl_2, "data_map_entry_2", "_dm2_browse",
                            self._browse_data_map_2, "data2")
        self._color_palette_map_lbl_2 = self._mk_label(t("project.color_Palette_Map"), bold=True)
        self._mk_file_field(body2_col, self._color_palette_map_lbl_2, "color_map_entry_2", "_cm2_browse",
                            self._browse_color_map_2, "color2")
        clr_col.addWidget(self._clr_body2_section)
        tex_body.addWidget(self._colorable_widget)

        prev_grid = QGridLayout()
        prev_grid.setContentsMargins(0, 0, 0, 0)
        prev_grid.setHorizontalSpacing(8)
        prev_grid.setVerticalSpacing(6)
        self._dds_preview = self._mk_preview_label()
        self._color_map_preview = self._mk_preview_label()
        self._dds_preview_2 = self._mk_preview_label()
        self._color_map_preview_2 = self._mk_preview_label()
        prev_grid.addWidget(self._dds_preview, 0, 0)
        prev_grid.addWidget(self._color_map_preview, 0, 1)
        prev_grid.addWidget(self._dds_preview_2, 1, 0)
        prev_grid.addWidget(self._color_map_preview_2, 1, 1)
        tex_body.addLayout(prev_grid)

        glow_row = QHBoxLayout()
        self._glow_lbl = QLabel(t("project.glowing_skin"))
        self._glow_lbl.setFont(font(11, "bold"))
        self._glow_lbl.setStyleSheet(_label_qss())
        glow_row.addWidget(self._glow_lbl)
        self._glow_toggle = ToggleSwitch()
        self._glow_toggle.stateChanged.connect(self._toggle_glow)
        glow_row.addWidget(self._glow_toggle)
        glow_row.addStretch()
        self._glow_row_widget = QWidget()
        self._glow_row_widget.setStyleSheet("background:transparent;")
        self._glow_row_widget.setLayout(glow_row)
        self._glow_row_widget.setVisible(False)
        tex_body.addWidget(self._glow_row_widget)

        self._glow_widget = QWidget()
        self._glow_widget.setStyleSheet("background:transparent;")
        self._glow_widget.setVisible(False)
        glow_col = QVBoxLayout(self._glow_widget)
        glow_col.setContentsMargins(0, 0, 0, 4)
        glow_col.setSpacing(4)
        self._emissive_lbl = self._mk_label(t("project.emissive_map"), bold=True)
        self._mk_file_field(glow_col, self._emissive_lbl, "emissive_entry", "_emissive_browse",
                            self._browse_emissive_dds, "emissive")
        tex_body.addWidget(self._glow_widget)

        col.addWidget(self._mk_separator())

        extra_body = self._mk_section(
            col, 3, "project.section_extras", "Optional extras",
            "project.section_extras_sub", "Leave these off unless you need them.",
        )

        self._cfg_lbl = QLabel(t("project.add_config_data"))
        self._config_toggle = ToggleSwitch()
        self._config_toggle.stateChanged.connect(self._toggle_config_data)
        extra_body.addWidget(self._mk_option_row(
            self._cfg_lbl, "project.opt_config_desc",
            "Adds a ready-made configuration with this skin to the game's vehicle "
            "list. Needs a .pc file and a .jpg thumbnail.",
            self._config_toggle,
        )[0])

        self._config_files_widget = QWidget()
        self._config_files_widget.setObjectName("cfgPanel")
        self._config_files_widget.setStyleSheet(panel_qss.format(
            name="cfgPanel", bg=COLORS['frame_bg'], border=COLORS['border']))
        self._config_files_widget.setVisible(False)
        cfg_files_col = QVBoxLayout(self._config_files_widget)
        cfg_files_col.setContentsMargins(10, 10, 10, 10)
        cfg_files_col.setSpacing(6)

        name_type_row = QHBoxLayout()
        name_type_row.setSpacing(10)
        cfg_name_col = QVBoxLayout()
        cfg_name_col.setSpacing(4)
        self._config_name_lbl = self._mk_label(t("project.config_name"), bold=True)
        cfg_name_col.addWidget(self._config_name_lbl)
        self._config_name_entry = QLineEdit()
        self._config_name_entry.setPlaceholderText(t("project.config_name_placeholder"))
        self._config_name_entry.setFixedHeight(36)
        self._config_name_entry.setFont(font(13))
        self._config_name_entry.setStyleSheet(self._entry_style())
        self._config_name_entry.textChanged.connect(self._update_ready_state)
        cfg_name_col.addWidget(self._config_name_entry)
        name_type_row.addLayout(cfg_name_col, 1)

        cfg_type_col = QVBoxLayout()
        cfg_type_col.setSpacing(4)
        self._config_type_lbl = self._mk_label(t("project.type"), bold=True)
        cfg_type_col.addWidget(self._config_type_lbl)
        self._config_type_combo = NoWheelComboBox()
        self._config_type_combo.addItems(self.config_types)
        self._config_type_combo.setFixedHeight(36)
        self._config_type_combo.setFont(font(12))
        self._config_type_combo.setStyleSheet(f"""
            QComboBox {{
                background:{COLORS['frame_bg']};
                color:{COLORS['text']};
                border:1px solid {COLORS['border']};
                border-radius:8px;
                padding:4px 10px;
            }}
            QComboBox::drop-down {{ border:none; }}
            QComboBox:disabled {{ color:{_muted()};border-color:{COLORS['border']}; }}
        """)
        cfg_type_col.addWidget(self._config_type_combo)
        name_type_row.addLayout(cfg_type_col)
        cfg_files_col.addLayout(name_type_row)

        cfg_row = QHBoxLayout()
        cfg_row.setSpacing(10)
        pc_col = QVBoxLayout()
        self._pc_file_lbl = self._mk_label(t("project.pc_file"), bold=True)
        self._mk_file_field(pc_col, self._pc_file_lbl, "pc_file_entry", "_pc_browse",
                            self._browse_pc_file, "pc")
        cfg_row.addLayout(pc_col)
        jpg_col = QVBoxLayout()
        self._jpg_file_lbl = self._mk_label(t("project.jpg_file"), bold=True)
        self._mk_file_field(jpg_col, self._jpg_file_lbl, "jpg_file_entry", "_jpg_browse",
                            self._browse_jpg_file, "jpg")
        cfg_row.addLayout(jpg_col)
        cfg_files_col.addLayout(cfg_row)

        info_row = QHBoxLayout()
        self._info_lbl = QLabel(t("project.edit_info_data", default="Edit Vehicle Info"))
        self._info_lbl.setFont(font(11, "bold"))
        self._info_lbl.setStyleSheet(_label_qss())
        info_row.addWidget(self._info_lbl)
        self._info_toggle = ToggleSwitch()
        self._info_toggle.stateChanged.connect(self._toggle_info_data)
        info_row.addWidget(self._info_toggle)
        info_row.addStretch()
        cfg_files_col.addLayout(info_row)

        self._info_data_widget = QWidget()
        self._info_data_widget.setStyleSheet(
            f"background:{COLORS.get('sidebar_bg', COLORS['frame_bg'])};"
            f"border:1px solid {COLORS['border']};border-radius:10px;"
        )
        self._info_data_widget.setVisible(False)
        self._info_data_layout = QVBoxLayout(self._info_data_widget)
        self._info_data_layout.setContentsMargins(10, 10, 10, 10)
        self._info_data_layout.setSpacing(6)
        cfg_files_col.addWidget(self._info_data_widget)
        extra_body.addWidget(self._config_files_widget)

        self._mat_lbl = QLabel(t("project.edit_materials"))
        self._material_toggle = ToggleSwitch()
        self._material_toggle.stateChanged.connect(self._toggle_material_properties)
        extra_body.addWidget(self._mk_option_row(
            self._mat_lbl, "project.opt_materials_desc",
            "Fine-tune how glossy, metallic or rough the paint looks.",
            self._material_toggle,
        )[0])

        self._material_props_widget = QWidget()
        self._material_props_widget.setObjectName("matPropsPanel")
        self._material_props_widget.setStyleSheet(panel_qss.format(
            name="matPropsPanel", bg=COLORS['frame_bg'], border=COLORS['border']))
        self._material_props_widget.setVisible(False)
        self._mat_props_layout = QVBoxLayout(self._material_props_widget)
        self._mat_props_layout.setContentsMargins(10, 10, 10, 10)
        self._mat_props_layout.setSpacing(6)
        extra_body.addWidget(self._material_props_widget)

        self._layers_lbl = QLabel(t("project.custom_layers"))
        self._add_layer_btn = self._mk_btn(
            t("project.add_new_layer"),
            self._queue_add_custom_layer,
            "primary", width=140, height=32, font_size=11
        )
        self._add_layer_btn.pressed.connect(self._begin_add_custom_layer)
        layers_row, self._layers_hint = self._mk_option_row(
            self._layers_lbl, "project.custom_layers_hint",
            "Add extra material layers on top of the base texture — each becomes "
            "its own paint stage.",
            self._add_layer_btn, remember=False,
        )
        extra_body.addWidget(layers_row)

        layer_target_row = QHBoxLayout()
        layer_target_row.setSpacing(2)
        self._layer_target_body_btn = QPushButton(t("project.layer_target_body"))
        self._layer_target_windows_btn = QPushButton(t("project.layer_target_windows"))
        for target_button in (
            self._layer_target_body_btn,
            self._layer_target_windows_btn,
        ):
            target_button.setCheckable(True)
            target_button.setFixedHeight(30)
            target_button.setStyleSheet(self._segmented_qss())
            layer_target_row.addWidget(target_button, 1)
        self._layer_target_body_btn.setChecked(True)
        self._layer_target_body_btn.clicked.connect(
            lambda: self._set_layer_target(False)
        )
        self._layer_target_windows_btn.clicked.connect(
            lambda: self._set_layer_target(True)
        )
        extra_body.addLayout(layer_target_row)

        self._layers_limit_lbl = QLabel("")
        self._layers_limit_lbl.setFont(font(10))
        self._layers_limit_lbl.setWordWrap(True)
        self._layers_limit_lbl.setStyleSheet(_label_qss("text_secondary"))
        extra_body.addWidget(self._layers_limit_lbl)

        self._layers_container = QStackedWidget()
        self._layers_container.setStyleSheet("background:transparent;")
        self._layer_pages = {
            False: QWidget(),
            True: QWidget(),
        }
        self._layer_layouts = {}
        for target, page in self._layer_pages.items():
            page.setStyleSheet("background:transparent;")
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(0, 4, 0, 4)
            page_layout.setSpacing(8)
            if target:
                window_target_row = QHBoxLayout()
                self._window_mesh_target_label = QLabel(
                    t("project.window_target_label")
                )
                self._window_mesh_target_label.setFont(font(10, "bold"))
                self._window_mesh_target_label.setStyleSheet(_label_qss())
                window_target_row.addWidget(self._window_mesh_target_label)
                self._window_mesh_target_combo = NoWheelComboBox()
                self._window_mesh_target_combo.setFixedHeight(32)
                self._window_mesh_target_combo.setFont(font(10))
                self._window_mesh_target_combo.setStyleSheet(f"""
                    QComboBox {{
                        background:{COLORS['frame_bg']};
                        color:{COLORS['text']};
                        border:1px solid {COLORS['border']};
                        border-radius:5px;
                        padding:3px 8px;
                    }}
                    QComboBox::drop-down {{ border:none; }}
                    QComboBox:disabled {{ color:{_muted()};border-color:{COLORS['border']}; }}
                """)
                self._window_mesh_target_combo.setObjectName("windowMeshCombo")
                self._window_mesh_target_combo.addItem(
                    t("project.window_target_select"),
                    None,
                )
                self._window_mesh_target_combo.setToolTip(
                    t("project.window_target_hint")
                )
                self._window_mesh_target_combo.currentIndexChanged.connect(
                    self._on_window_mesh_target_changed
                )
                window_target_row.addWidget(self._window_mesh_target_combo, 1)
                self._window_add_btn = self._mk_btn(
                    _tw("project.window_target_add_btn", "Add"),
                    self._on_add_window_target,
                    "primary", width=70, height=32, font_size=10,
                )
                window_target_row.addWidget(self._window_add_btn)
                page_layout.addLayout(window_target_row)
            page_layout.addStretch(1)
            self._layer_layouts[target] = page_layout
            self._layers_container.addWidget(page)
        self._layers_container.setCurrentWidget(self._layer_pages[False])
        extra_body.addWidget(self._layers_container)

        self._colorable_toggle.stateChanged.connect(lambda *_: self._update_ready_state())
        self._sync_texture_mode_buttons()


    _FILE_KINDS = {
        "dds":      ("_dds_path",          "dds_entry",         "_dds_preview",         (".dds",)),
        "dds2":     ("_dds_path_2",        "dds_entry_2",       "_dds_preview_2",       (".dds",)),
        "data":     ("_data_map_path",     "data_map_entry",    "_dds_preview",         (".png",)),
        "color":    ("_color_map_path",    "color_map_entry",   "_color_map_preview",   (".png",)),
        "data2":    ("_data_map_path_2",   "data_map_entry_2",  "_dds_preview_2",       (".png",)),
        "color2":   ("_color_map_path_2",  "color_map_entry_2", "_color_map_preview_2", (".png",)),
        "pc":       ("_pc_file_path",      "pc_file_entry",     None,                   (".pc",)),
        "jpg":      ("_jpg_file_path",     "jpg_file_entry",    None,                   (".jpg", ".jpeg")),
        "emissive": ("_emissive_dds_path", "emissive_entry",    None,                   (".dds",)),
    }

    def _apply_file(self, kind: str, path: str, check_ext: bool = False) -> bool:
        attr, entry_attr, preview_attr, exts = self._FILE_KINDS[kind]
        if not path:
            return False
        if check_ext:
            if not os.path.isfile(path):
                self.show_notification(
                    _tw("project.notification.file_missing", "File not found: {name}",
                        name=os.path.basename(path)), "warning")
                return False
            if os.path.splitext(path)[1].lower() not in exts:
                self.show_notification(
                    _tw("project.notification.wrong_file_type",
                        "Wrong file type: this field takes {ext} files.",
                        ext=" / ".join(exts)), "warning")
                return False
        print(f"[DEBUG] _apply_file: {kind} <- {path!r}")
        setattr(self, attr, path)
        entry = getattr(self, entry_attr)
        entry.setText(os.path.basename(path))
        entry.setToolTip(path)
        if preview_attr:
            self._load_preview(path, getattr(self, preview_attr))
        return True

    def _set_texture_mode(self, colorable: bool) -> None:
        if self._colorable_toggle.isChecked() != colorable:
            self._colorable_toggle.setChecked(colorable)
        self._sync_texture_mode_buttons()

    def _sync_texture_mode_buttons(self) -> None:
        if not hasattr(self, "_tex_mode_dds_btn"):
            return
        on = self._colorable_toggle.isChecked()
        self._tex_mode_dds_btn.setChecked(not on)
        self._tex_mode_clr_btn.setChecked(on)
        if on:
            text = _tw("project.tex_mode_colorable_desc",
                       "A base colour map and a palette map (.png). Players can still "
                       "change the paint colours in game.")
        else:
            text = _tw("project.tex_mode_dds_desc",
                       "One finished .dds texture. The skin looks exactly like the file; "
                       "the in-game paint colour does not change it.")
        self._tex_mode_desc.setText(text)

    def _refresh_texture_previews(self) -> None:
        if self._colorable_toggle.isChecked():
            pairs = [(self._data_map_path, self._dds_preview),
                     (self._color_map_path, self._color_map_preview),
                     (self._data_map_path_2, self._dds_preview_2),
                     (self._color_map_path_2, self._color_map_preview_2)]
        else:
            pairs = [(self._dds_path, self._dds_preview),
                     ("", self._color_map_preview),
                     (self._dds_path_2, self._dds_preview_2),
                     ("", self._color_map_preview_2)]
        is_var = self._needs_double_layer() if self.selected_car_for_skin else False
        for i, (path, label) in enumerate(pairs):
            if i >= 2 and not is_var:
                path = ""
            self._load_preview(path or "", label)

    def _on_skin_name_changed(self, text: str) -> None:
        bad = _find_illegal_chars(text.strip()) if text.strip() else []
        if bad:
            self._skin_name_hint.setText(
                _tw("project.skin_name_invalid", "Not allowed in a skin name: {chars}",
                    chars=" ".join(bad)))
        self._skin_name_hint.setVisible(bool(bad))
        self._update_ready_state()

    def _missing_for_skin(self) -> List[str]:
        missing: List[str] = []
        name = self.skin_name_entry.text().strip()
        if not name:
            missing.append(_tw("project.need_skin_name", "skin name"))
        elif _find_illegal_chars(name):
            missing.append(_tw("project.need_valid_name", "a skin name without invalid characters"))
        is_var = self._needs_double_layer() if self.selected_car_for_skin else False
        variant = self._selected_variant_label() if is_var else ""
        if self._colorable_toggle.isChecked():
            if not self._data_map_path:
                missing.append(_tw("project.need_data_map", "base colour map"))
            if not self._color_map_path:
                missing.append(_tw("project.need_color_map", "palette map"))
            if is_var and not self._data_map_path_2:
                missing.append(_tw("project.need_data_map_variant", "{variant} base colour map",
                                   variant=variant))
            if is_var and not self._color_map_path_2:
                missing.append(_tw("project.need_color_map_variant", "{variant} palette map",
                                   variant=variant))
        else:
            if not self._dds_path:
                missing.append(_tw("project.need_dds", ".dds texture"))
            if is_var and not self._dds_path_2:
                missing.append(_tw("project.need_dds_variant", "{variant} .dds texture",
                                   variant=variant))
        if self._config_toggle.isChecked():
            if not self._config_name_entry.text().strip():
                missing.append(_tw("project.need_config_name", "config name"))
            if not self._pc_file_path:
                missing.append(_tw("project.need_pc", ".pc file"))
            if not self._jpg_file_path:
                missing.append(_tw("project.need_jpg", ".jpg thumbnail"))
        if self._glow_toggle.isChecked() and not self._emissive_dds_path:
            missing.append(_tw("project.need_emissive", "emissive map"))
        return missing

    def _update_ready_state(self, *_args) -> None:
        lbl = getattr(self, "_ready_lbl", None)
        if lbl is None or not self.selected_car_for_skin:
            return
        missing = self._missing_for_skin()
        if missing:
            lbl.setText(_tw("project.ready_missing", "Still needed: {items}",
                            items=", ".join(missing)))
            lbl.setStyleSheet(_label_qss("text_secondary"))
        else:
            key, default = (("project.ready_ok_update", "✓ Ready to update")
                            if self.editing_mode else ("project.ready_ok", "✓ Ready to add"))
            lbl.setText(_tw(key, default))
            lbl.setStyleSheet(
                f"color:{COLORS.get('success', COLORS['accent'])};"
                "background:transparent;border:none;font-weight:600;"
            )

    def _update_form_header(self) -> None:
        car_id = self.selected_car_for_skin
        info = self.project_data["cars"].get(car_id, {}) if car_id else {}
        if not info:
            self._add_skin_label.setText(t("project.add_skins_header"))
            return
        base = info.get("base_carid", car_id)
        car = info.get("display_name") or self._car_display_name(base, car_id)
        if info.get("variant_suffix"):
            variant = self._selected_variant_label()
            if variant and variant.lower() not in car.lower():
                car = f"{car} ({variant})"
        if self.editing_mode and self.selected_skin_index is not None:
            skins = info.get("skins", [])
            skin = skins[self.selected_skin_index]["name"] \
                if 0 <= self.selected_skin_index < len(skins) else ""
            self._add_skin_label.setText(
                _tw("project.form_editing_skin", "Editing “{skin}” · {car}", skin=skin, car=car))
            self._form_subtitle.setText(
                _tw("project.form_subtitle_edit",
                    "Change what you need, then press Update skin. Cancel keeps the skin as it was."))
        else:
            self._add_skin_label.setText(
                _tw("project.form_new_skin", "New skin · {car}", car=car))
            self._form_subtitle.setText(
                _tw("project.form_subtitle_new",
                    "Fill in the steps below, then press Add skin. Added skins are listed "
                    "under the car on the left."))

    def _show_skin_form(self, visible: bool) -> None:
        self._skin_card.setVisible(visible)
        self._add_skin_label.setVisible(visible)
        self._form_subtitle.setVisible(visible)
        self._btn_row_widget.setVisible(visible)
        if not visible:
            self._variant_banner.setVisible(False)
        else:
            self._update_form_header()
            self._update_ready_state()
        self._refresh_empty_state()


    _GS_STEPS = (
        ("project.gs_step1", "Name your mod",
         "project.gs_step1_hint", "Enter a mod name and author under Project details in the left panel."),
        ("project.gs_step2", "Add a vehicle",
         "project.gs_step2_hint", "Pick a vehicle under Add vehicle to project in the left panel."),
        ("project.gs_step3", "Add skins",
         "project.gs_step3_hint", "Click a vehicle under Vehicles in project; the skin form opens here."),
        ("project.gs_step4", "Generate the mod",
         "project.gs_step4_hint", "Press Generate Mod at the top right."),
    )
    _GUIDE_SETTING = "project_guide_hidden"

    def _guide_hidden(self) -> bool:
        try:
            from core.settings import app_settings
            return bool(app_settings.get(self._GUIDE_SETTING, False))
        except Exception:
            return False

    def _hide_guide(self) -> None:
        try:
            from core.settings import app_settings, save_settings
            app_settings[self._GUIDE_SETTING] = True
            save_settings()
        except Exception as e:
            print(f"[WARNING] project guide: could not save that it is hidden: {e}")
        strip = getattr(self, "_guide_strip", None)
        if strip is not None:
            strip.setVisible(False)

    def _build_guide_strip(self) -> QFrame:
        card = self._mk_card()
        col = QVBoxLayout(card)
        col.setContentsMargins(16, 12, 10, 12)
        col.setSpacing(8)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self._gs_rows = []
        for i, (tk, td, hk, hd) in enumerate(self._GS_STEPS, 1):
            badge = QLabel(str(i))
            badge.setFixedSize(24, 24)
            badge.setAlignment(Qt.AlignCenter)
            badge.setFont(font(11, "bold"))
            row.addWidget(badge, 0, Qt.AlignVCenter)
            title = QLabel()
            title.setFont(font(12, "bold"))
            self._remember_text(title, tk, td)
            row.addWidget(title, 0, Qt.AlignVCenter)
            if i < len(self._GS_STEPS):
                line = QFrame()
                line.setFixedHeight(1)
                line.setMinimumWidth(12)
                line.setStyleSheet(f"background:{COLORS['border']};border:none;")
                row.addWidget(line, 1, Qt.AlignVCenter)
            self._gs_rows.append((badge, title, i))
        row.addSpacing(6)
        close = QPushButton("\u2715")
        close.setFixedSize(24, 24)
        close.setCursor(Qt.PointingHandCursor)
        close.setFont(font(10))
        self._remember_text(close, "project.gs_hide", "Hide these steps", method="setToolTip")
        close.setStyleSheet(f"""
            QPushButton {{ color:{COLORS['text_secondary']}; background:transparent; border:none;
                           border-radius:6px; }}
            QPushButton:hover {{ color:{COLORS['text']}; background:{COLORS['border']}; }}
        """)
        close.clicked.connect(self._hide_guide)
        row.addWidget(close, 0, Qt.AlignVCenter)
        col.addLayout(row)
        self._gs_hint = QLabel()
        self._gs_hint.setFont(font(11))
        self._gs_hint.setWordWrap(True)
        self._gs_hint.setStyleSheet(_label_qss("text_secondary"))
        col.addWidget(self._gs_hint)
        return card

    def _build_empty_state(self) -> QFrame:
        box = QFrame()
        box.setStyleSheet("QFrame { background:transparent; border:none; }")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(8, 36, 8, 8)
        self._empty_lbl = QLabel()
        self._empty_lbl.setFont(font(13))
        self._empty_lbl.setWordWrap(True)
        self._empty_lbl.setAlignment(Qt.AlignCenter)
        self._empty_lbl.setStyleSheet(_label_qss("text_secondary"))
        lay.addWidget(self._empty_lbl)
        return box

    def _refresh_empty_state(self, *_args) -> None:
        cars = self.project_data.get("cars", {})
        panel = getattr(self, "_empty_state", None)
        if panel is not None and not getattr(self, "_reselecting", False):
            show = self.selected_car_for_skin not in cars
            panel.setVisible(show)
            if show:
                self._empty_lbl.setText(
                    _tw("project.empty_pick_vehicle",
                        "Pick a vehicle under \u201cVehicles in project\u201d to add or edit its skins.")
                    if cars else
                    _tw("project.empty_no_vehicles",
                        "Add a vehicle under \u201cAdd vehicle to project\u201d on the left to start."))

        strip = getattr(self, "_guide_strip", None)
        if strip is None:
            return
        if self._guide_hidden():
            strip.setVisible(False)
            return

        def _text(entry):
            try:
                return entry.text().strip() if entry is not None else ""
            except RuntimeError:
                return ""
        named = bool(_text(getattr(self, "mod_name_entry_sidebar", None))) and bool(
            _text(getattr(self, "author_entry_sidebar", None)))
        done = [named, bool(cars), any(c.get("skins") for c in cars.values()),
                bool(getattr(self, "_guide_generated", False))]
        current = next((i for i, d in enumerate(done) if not d), None)
        strip.setVisible(True)
        for (badge, title, number), (idx, is_done) in zip(self._gs_rows, enumerate(done)):
            if is_done:
                badge.setText("\u2713")
                badge.setStyleSheet(
                    f"background:{COLORS.get('success', COLORS['accent'])};"
                    f"color:{COLORS['accent_text']};border:none;border-radius:12px;")
                title.setStyleSheet(_label_qss("text_secondary"))
            elif idx == current:
                badge.setText(str(number))
                badge.setStyleSheet(
                    f"background:{COLORS['accent']};color:{COLORS['accent_text']};"
                    "border:none;border-radius:12px;")
                title.setStyleSheet(_label_qss())
            else:
                badge.setText(str(number))
                badge.setStyleSheet(
                    f"background:transparent;color:{COLORS['text_secondary']};"
                    f"border:1px solid {COLORS['border']};border-radius:12px;")
                title.setStyleSheet(_label_qss("text_secondary"))
        if current is None:
            self._gs_hint.setText(_tw("project.gs_all_done", "All done. Your first mod is generated."))
            if not getattr(self, "_guide_closing", False):
                self._guide_closing = True
                QTimer.singleShot(6000, self._hide_guide)
        else:
            _tk, _td, hk, hd = self._GS_STEPS[current]
            if current == 2 and self.selected_car_for_skin in cars:
                hk, hd = "project.gs_step3_hint_form", "Fill in the skin form below, then press Add skin."
            self._gs_hint.setText(_tw("project.gs_next", "Next: {hint}", hint=_tw(hk, hd)))


    def refresh_project_display(self):
        self._refresh_empty_state()
        while self._proj_layout.count():
            item = self._proj_layout.takeAt(0)
            w = item.widget()
            if w:
                w.hide(); w.setParent(None); w.deleteLater()

        try:
            search_query = self._project_search.text().lower().strip()
        except Exception as exc:
            print(f"[DEBUG] refresh_project_display: failed to read search box, defaulting to empty: {exc}")
            search_query = ""

        if not self.project_data["cars"]:
            print("[DEBUG] refresh_project_display: no cars in project — showing empty-state label")
            lbl = QLabel(t("project.add_from_sidebar"))
            lbl.setFont(font(13))
            lbl.setStyleSheet(
                _label_qss("text_secondary")
            )
            lbl.setAlignment(Qt.AlignCenter)
            self._proj_layout.addWidget(lbl)
            self._proj_layout.addStretch()
            self._project_overview_frame.adjustSize()
            return

        filtered = {}
        for car_id, car_info in self.project_data["cars"].items():
            base = car_info.get("base_carid", car_id)
            name = self._car_display_name(base, car_id)
            if not search_query or (search_query in name.lower() or
                                     search_query in base.lower()):
                filtered[car_id] = car_info

        print(f"[DEBUG] refresh_project_display: query={search_query!r} "
              f"matched={len(filtered)}/{len(self.project_data['cars'])} cars")

        if not filtered:
            lbl = QLabel(t("project.no_cars_match", query=search_query))
            lbl.setFont(font(13))
            lbl.setStyleSheet(
                _label_qss("text_secondary")
            )
            lbl.setAlignment(Qt.AlignCenter)
            self._proj_layout.addWidget(lbl)
            self._proj_layout.addStretch()
            self._project_overview_frame.adjustSize()
            return

        for car_id, car_info in filtered.items():
            self._proj_layout.addWidget(self._build_car_row(car_id, car_info))

        self._proj_layout.addStretch()
        self._project_overview_frame.adjustSize()

    def _build_car_row(self, car_id: str, car_info: dict) -> QWidget:
        base    = car_info.get("base_carid", car_id)
        name    = self._car_display_name(base, car_id)
        is_selected = (car_id == self.selected_car_for_skin)
        is_expanded = (car_id == self.expanded_car_id)

        container = QFrame()
        container.setStyleSheet("background:transparent;")
        col = QVBoxLayout(container)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)

        skin_count     = len(car_info["skins"])
        variant_suffix = car_info.get("variant_suffix", "")

        try:
            from core.config import is_rebadge_suffix
        except ImportError as _exc:
            print(f"[WARNING] _build_car_row: {type(_exc).__name__}: {_exc}")
            def is_rebadge_suffix(_c, _s):
                return False
        is_rebadge = bool(variant_suffix) and is_rebadge_suffix(base, variant_suffix)
        variant_label = _variant_label(base, variant_suffix)
        show_variant_row = bool(variant_label) and not is_rebadge

        if is_rebadge:
            base_name = car_info.get("display_name") or name
        else:
            base_name = name
            if variant_suffix:
                for _lbl in (variant_label, variant_suffix.capitalize()):
                    suffix_marker = f" ({_lbl})"
                    if base_name.endswith(suffix_marker):
                        base_name = base_name[: -len(suffix_marker)]
                        break

        display_text  = base_name
        skin_word     = t("project.skin") if skin_count == 1 else t("project.skins")
        display_text += f"  •  {skin_count} {skin_word}"


        joined = bool(is_expanded and car_info["skins"])
        edge   = COLORS["accent"] if is_selected else COLORS["border"]
        corners = ("border-top-left-radius:8px;border-top-right-radius:8px;"
                   "border-bottom-left-radius:0px;border-bottom-right-radius:0px;"
                   if joined else "border-radius:8px;")

        acc   = COLORS["accent"]      if is_selected else COLORS["frame_bg"]
        acc_h = COLORS["accent_hover"] if is_selected else COLORS["card_hover"]
        txt   = COLORS["accent_text"]  if is_selected else COLORS["text"]

        car_btn = QPushButton()
        car_btn.setCursor(Qt.PointingHandCursor)
        car_btn.setStyleSheet(f"""
            QPushButton {{
                background:{acc};color:{txt};
                {corners}border:1px solid {edge};
                text-align:left;
            }}
            QPushButton:hover {{ background:{acc_h}; }}
            QPushButton:disabled {{
                background:{COLORS['border']};color:{COLORS['text_muted']};
                border-color:{COLORS['border']};
            }}
        """)
        car_btn.clicked.connect(lambda checked=False, c=car_id:
                                 self._toggle_car_expansion(c))

        btn_lbl_col = QVBoxLayout(car_btn)
        btn_lbl_col.setContentsMargins(10, 4, 10, 4)
        btn_lbl_col.setSpacing(0)

        main_lbl = QLabel(display_text)
        main_lbl.setFont(font(13, "bold"))
        main_lbl.setStyleSheet(f"""
            QLabel {{ color:{txt};background:transparent;border:none; }}
            QLabel:disabled {{ color:{COLORS['text_muted']}; }}
        """)
        main_lbl.setAttribute(Qt.WA_TransparentForMouseEvents)
        btn_lbl_col.addWidget(main_lbl)

        if show_variant_row:
            suffix_display = variant_label
            sub_lbl = QLabel(t("project.variant_type",
                               default=f"Type: {suffix_display}",
                               suffix=suffix_display))
            sub_lbl.setFont(font(10, "bold"))
            sub_txt = COLORS["accent_text"] if is_selected else COLORS["text_secondary"]
            sub_lbl.setStyleSheet(f"""
                QLabel {{ color:{sub_txt};background:transparent;border:none; }}
                QLabel:disabled {{ color:{COLORS['text_muted']}; }}
            """)
            sub_lbl.setAttribute(Qt.WA_TransparentForMouseEvents)
            btn_lbl_col.addWidget(sub_lbl)
            car_btn.setFixedHeight(50)
        else:
            car_btn.setFixedHeight(38)

        rem_btn = QPushButton("✕")
        rem_btn.setFixedSize(30, 30)
        rem_btn.setCursor(Qt.PointingHandCursor)
        rem_btn.setStyleSheet(f"""
            QPushButton {{
                background:{COLORS['error']};color:white;
                border-radius:6px;border:none;font-weight:bold;
            }}
            QPushButton:hover {{ background:{COLORS.get('error_hover','#c0392b')}; }}
            QPushButton:disabled {{
                background:{COLORS['border']};color:{COLORS['text_muted']};
            }}
        """)
        rem_btn.clicked.connect(lambda checked=False, c=car_id:
                                 self.remove_car_from_project(c))

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(4)
        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(0)
        left.addWidget(car_btn)
        rem_holder = QWidget()
        rem_holder.setStyleSheet("background:transparent;")
        rem_holder.setFixedHeight(car_btn.minimumHeight())
        rh = QVBoxLayout(rem_holder)
        rh.setContentsMargins(0, 0, 0, 0)
        rh.addWidget(rem_btn, 0, Qt.AlignCenter)
        body.addLayout(left, 1)
        body.addWidget(rem_holder, 0, Qt.AlignTop)
        col.addLayout(body)

        if joined:
            skins_frame = QFrame()
            skins_frame.setObjectName("projSkinsBody")
            skins_frame.setStyleSheet(f"""
                QFrame {{
                    background:{COLORS['app_bg']};
                    border-radius:6px;
                    border:1px solid {COLORS['border']};
                }}
                QFrame#projSkinsBody {{
                    border:1px solid {edge};
                    border-top:none;
                    border-top-left-radius:0px;
                    border-top-right-radius:0px;
                    border-bottom-left-radius:8px;
                    border-bottom-right-radius:8px;
                }}
            """)
            sf_col = QVBoxLayout(skins_frame)
            sf_col.setContentsMargins(6, 4, 6, 6)
            sf_col.setSpacing(4)

            hdr = QLabel(t("project.skins_header"))
            hdr.setFont(font(10, "bold"))
            hdr.setStyleSheet(
                _label_qss("text_secondary")
            )
            sf_col.addWidget(hdr)

            for i, skin in enumerate(car_info["skins"]):
                sf_col.addWidget(self._build_skin_row(car_id, i, skin))

            left.addWidget(skins_frame)

        return container

    def _build_skin_row(self, car_id: str, idx: int, skin: dict) -> QFrame:
        is_editing = (self.editing_mode and
                      self.selected_skin_index == idx and
                      self.selected_car_for_skin == car_id)
        has_config = "config_data" in skin
        row_bg = COLORS["accent"] if is_editing else COLORS["frame_bg"]
        row_h  = 75 if has_config else 38

        f = QFrame()
        f.setFixedHeight(row_h)
        f.setCursor(Qt.PointingHandCursor)
        f.setStyleSheet(
            f"QFrame {{ background:{row_bg};border-radius:6px; }}"
            f"QFrame:disabled {{ background:{COLORS['frame_bg']}; }}"
        )
        f.mousePressEvent = lambda e, c=car_id, i=idx: \
            QTimer.singleShot(0, lambda: self.select_skin_for_editing(c, i))

        row = QHBoxLayout(f)
        row.setContentsMargins(8, 4, 6, 4)
        row.setSpacing(6)

        info_col = QVBoxLayout()
        info_col.setSpacing(1)
        txt_c = COLORS["accent_text"] if is_editing else COLORS["text"]
        full_name = f"{idx + 1}. {skin['name']}"
        n_lbl = ElidedLabel(full_name)
        n_lbl.setFont(font(12, "bold"))
        n_lbl.setStyleSheet(
            f"QLabel {{ color:{txt_c};background:transparent;border:none; }}"
            f"QLabel:disabled {{ color:{_muted()}; }}"
        )
        n_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        info_col.addWidget(n_lbl)

        if has_config:
            cd = skin["config_data"]
            for text in [f"{t('project.config_type_label')}: {cd.get('config_type','')}",
                         f"{t('project.config_name_label')}: {cd.get('config_name','')}"]:
                l = ElidedLabel(text)
                l.setFont(font(10))
                sub_c = COLORS["accent_text"] if is_editing else COLORS["text_secondary"]
                l.setStyleSheet(
                    f"QLabel {{ color:{sub_c};background:transparent;border:none; }}"
                    f"QLabel:disabled {{ color:{_muted()}; }}"
                )
                l.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
                info_col.addWidget(l)

        row.addLayout(info_col, 1)

        del_btn = QPushButton("✕")
        del_btn.setFixedSize(28, 28)
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.setStyleSheet(f"""
            QPushButton {{
                background:{COLORS['error']};color:white;
                border-radius:6px;border:none;font-weight:bold;
            }}
            QPushButton:disabled {{
                background:{COLORS['border']};color:{COLORS['text_muted']};
            }}
        """)
        del_btn.clicked.connect(lambda checked=False, c=car_id, i=idx:
                                  self.remove_skin_from_car(c, i))
        row.addWidget(del_btn)
        return f

    def _car_display_name(self, base_carid: str, car_id: str = "") -> str:
        for cid, cname in self.car_id_list:
            if cid == base_carid:
                _, v = _split_project_key(car_id)
                if v:
                    return f"{cname} ({v.capitalize()})"
                return cname
        name = state.vehicle_ids.get(base_carid, base_carid)
        _, v = _split_project_key(car_id)
        if v:
            return f"{name} ({v.capitalize()})"
        return name


    def add_car_to_project(self, carid: str, display_name: str, variant_suffix: str = ""):
        print(f"[DEBUG] add_car_to_project: {carid!r} variant={variant_suffix!r}")
        project_key = _make_project_key(carid, variant_suffix)

        if project_key in self.project_data["cars"]:
            self.show_notification(
                t("project.notification.already_in_project", display_name=display_name),
                "warning"
            )
            self.select_car_for_skin(project_key)
            return

        self.project_data["cars"][project_key] = {
            "base_carid":     carid,
            "variant_suffix": variant_suffix,
            "display_name":   display_name,
            "skins":          [],
        }
        self._mark_dirty()
        self.show_notification(
            t("project.notification.added_car", display_name=display_name), "success"
        )
        self.select_car_for_skin(project_key)
        self.refresh_project_display()

    def remove_car_from_project(self, car_id: str):
        print(f"[DEBUG] remove_car_from_project: {car_id!r}")
        if car_id not in self.project_data["cars"]:
            return
        base    = self.project_data["cars"][car_id].get("base_carid", car_id)
        variant = self.project_data["cars"][car_id].get("variant_suffix", "")
        dname   = self.project_data["cars"][car_id].get("display_name") \
                  or self._car_display_name(base, car_id)
        del self.project_data["cars"][car_id]
        self._mark_dirty()

        if not self.project_data["cars"] and self._current_project_path:
            print("[DEBUG] remove_car_from_project: all vehicles removed from a loaded project — flagging for save confirmation")
            self._project_emptied_since_load = True

        if self.selected_car_for_skin == car_id:
            self.selected_car_for_skin = None
            self._show_skin_form(False)
        self.show_notification(
            t("project.notification.removed_car").format(display_name=dname), "info"
        )
        self.refresh_project_display()

        try:
            mw = self.window()
            if mw and hasattr(mw, "sidebar"):
                mw.sidebar.restore_vehicle(base, variant)
        except Exception as e:
            print(f"[WARNING] sidebar.restore_vehicle failed: {e}")

    def _toggle_car_expansion(self, car_id: str):
        was_expanded = self.expanded_car_id == car_id
        self.expanded_car_id = None if was_expanded else car_id
        print(f"[DEBUG] _toggle_car_expansion: {car_id!r} {'collapsed' if was_expanded else 'expanded'}")
        if self.expanded_car_id:
            self.select_car_for_skin(car_id)
        self.refresh_project_display()

    def select_car_for_skin(self, car_id: str):
        print(f"[DEBUG] select_car_for_skin: {car_id!r}")
        if car_id not in self.project_data["cars"]:
            return
        if self.editing_mode and self.selected_car_for_skin != car_id:
            self.editing_mode        = False
            self.selected_skin_index = None
            self._update_button_ui()

        self.selected_car_for_skin = car_id
        self._show_skin_form(True)

        info    = self.project_data["cars"][car_id]
        variant = info.get("variant_suffix", "")
        base    = info.get("base_carid", car_id)
        dname   = info.get("display_name", self._car_display_name(base, car_id))
        try:
            from core.config import is_single_layer_variant
        except ImportError:
            print("[DEBUG] select_car_for_skin: core.config.is_single_layer_variant not available — assuming double layer")
            def is_single_layer_variant(_c, _s): return False
        needs_double = bool(variant) and not is_single_layer_variant(base, variant)
        if needs_double:
            is_colorable = self._colorable_toggle.isChecked()
            requirements = t("project.variant_4_pngs") if is_colorable else t("project.variant_2_dds")
            self._variant_banner.setText(
                t("project.variant_banner", name=dname, requirements=requirements, variant=variant)
            )
            self._variant_banner.setVisible(True)
        else:
            self._variant_banner.setVisible(False)

        if not self.editing_mode:
            self._reset_skin_form_fields()

        self._update_variant_ui()
        self.refresh_project_display()
        if self._active_layer_target:
            self._ensure_window_mesh_targets(base)
            self._refresh_window_target_selector(base)

    def _update_variant_ui(self):
        is_var  = self._needs_double_layer()
        is_clr  = self._colorable_toggle.isChecked()
        print(f"[DEBUG] _update_variant_ui: is_var={is_var} is_colorable={is_clr}")

        v_suffix = self._selected_variant_suffix()
        self._dds_label_1.setText(
            t("project.dds_texture_normal_body") if is_var else t("project.dds_texture")
        )
        self._dds_section_2.setVisible(is_var and not is_clr)

        self._clr_body1_lbl.setVisible(is_var and is_clr)
        self._clr_body2_section.setVisible(is_var and is_clr)

        if is_var:
            self._clr_body2_lbl.setText(t("project.variant_body_named", variant=self._selected_variant_label()))

        if not is_var:
            self._dds_preview_2.setVisible(False)
            self._dds_preview_2.clear()
            self._color_map_preview_2.setVisible(False)
            self._color_map_preview_2.clear()

        if is_var and self._variant_banner.isVisible():
            requirements = t("project.variant_4_pngs") if is_clr else t("project.variant_2_dds")
            info  = self.project_data["cars"].get(self.selected_car_for_skin, {})
            dname = info.get("display_name", "")
            self._variant_banner.setText(
                t("project.variant_banner", name=dname, requirements=requirements, variant=v_suffix)
            )

        if self._custom_layer_cards and any(c["is_var"] != is_var for c in self._custom_layer_cards):
            print(f"[DEBUG] _update_variant_ui: is_var changed under existing layer cards — rebuilding "
                  f"{len(self._custom_layer_cards)} custom layer card(s)")
            existing = self._collect_custom_layers()
            self._clear_custom_layers_ui()
            for layer in existing:
                self._add_custom_layer(layer)
        self._refresh_layers_limit_label()
        self._update_ready_state()


    def add_skin_to_selected_car(self):
        print(f"[DEBUG] add_skin_to_selected_car: editing_mode={self.editing_mode} "
              f"selected_car={self.selected_car_for_skin!r}")
        if self.editing_mode and self.selected_skin_index is not None:
            print("[DEBUG] add_skin_to_selected_car: delegating to update_skin() (editing existing skin)")
            self.update_skin()
            return

        if not self.selected_car_for_skin:
            print("[DEBUG] add_skin_to_selected_car: aborted — no car selected")
            self.show_notification(t("project.notification.select_car"), "warning")
            return

        skin_name = self.skin_name_entry.text().strip()
        if not skin_name:
            print("[DEBUG] add_skin_to_selected_car: aborted — skin name is empty")
            self.show_notification(
                t("project.notification.please_skin_name"), "warning"
            )
            return

        _bad = _find_illegal_chars(skin_name)
        if _bad:
            print(f"[DEBUG] add_skin_to_selected_car: aborted — illegal chars in skin name {skin_name!r}: {_bad}")
            self.show_notification(
                t("project.notification.invalid_skin_name", chars=" ".join(_bad)),
                "error", 6000,
            )
            return

        is_colorable = self._colorable_toggle.isChecked()
        is_var       = self._needs_double_layer()
        print(f"[DEBUG] add_skin_to_selected_car: skin_name={skin_name!r} is_colorable={is_colorable} is_var={is_var}")

        if is_colorable:
            if not self._data_map_path:
                print("[DEBUG] add_skin_to_selected_car: aborted — missing data map (colorable)")
                self.show_notification(
                    t("project.notification.please_select_datamap"), "warning"
                )
                return
            if not self._color_map_path:
                print("[DEBUG] add_skin_to_selected_car: aborted — missing color map (colorable)")
                self.show_notification(
                    t("project.notification.please_select_colormap"), "warning"
                )
                return
            if is_var:
                if not self._data_map_path_2:
                    print("[DEBUG] add_skin_to_selected_car: aborted — missing variant data map")
                    self.show_notification(
                        t("project.notification.please_select_datamap_variant"), "warning"
                    )
                    return
                if not self._color_map_path_2:
                    print("[DEBUG] add_skin_to_selected_car: aborted — missing variant color map")
                    self.show_notification(
                        t("project.notification.please_select_colormap_variant"), "warning"
                    )
                    return
            skin_data = {
                "name":            skin_name,
                "is_colorable":    True,
                "data_map_path":   self._data_map_path,
                "color_map_path":  self._color_map_path,
            }
            if is_var:
                skin_data["data_map_path_2"]  = self._data_map_path_2
                skin_data["color_map_path_2"] = self._color_map_path_2
        else:
            if not self._dds_path:
                print("[DEBUG] add_skin_to_selected_car: aborted — missing DDS texture")
                self.show_notification(
                    t("project.notification.please_select_dds"), "warning"
                )
                return
            if is_var and not self._dds_path_2:
                print("[DEBUG] add_skin_to_selected_car: aborted — missing variant DDS texture")
                self.show_notification(
                    t("project.notification.please_select_dds_variant"), "warning"
                )
                return
            skin_data = {
                "name":         skin_name,
                "is_colorable": False,
                "dds_path":     self._dds_path,
            }
            if is_var:
                skin_data["dds_path_2"] = self._dds_path_2

        if self._config_toggle.isChecked():
            config_name = self._config_name_entry.text().strip()
            if not config_name:
                print("[DEBUG] add_skin_to_selected_car: aborted — config enabled but name is empty")
                self.show_notification(
                    t("project.notification.please_config_name"), "warning"
                )
                return
            if not self._pc_file_path:
                print("[DEBUG] add_skin_to_selected_car: aborted — config enabled but missing .pc file")
                self.show_notification(
                    t("project.notification.please_select_pc"), "warning"
                )
                return
            if not self._jpg_file_path:
                print("[DEBUG] add_skin_to_selected_car: aborted — config enabled but missing .jpg file")
                self.show_notification(
                    t("project.notification.please_select_jpg"), "warning"
                )
                return
            skin_data["config_data"] = {
                "config_type":   self._config_type_combo.currentText(),
                "config_name":   config_name,
                "pc_file_path":  self._pc_file_path,
                "jpg_file_path": self._jpg_file_path,
            }
            if self._info_toggle.isChecked():
                info_data = self._collect_info_data()
                if info_data:
                    skin_data["config_data"]["info_data"] = info_data

        if self._material_toggle.isChecked():
            mat = self._collect_material_properties()
            if mat:
                skin_data["material_properties"] = mat
                mat_preset = self._collect_material_preset_name()
                if mat_preset:
                    skin_data["material_properties_preset"]        = mat_preset
                    skin_data["material_properties_preset_source"] = self._collect_material_preset_source()

        if self._custom_layer_cards:
            if not self._validate_custom_layers():
                print("[DEBUG] add_skin_to_selected_car: aborted — custom layer validation failed")
                return
            skin_data["custom_layers"] = self._collect_custom_layers()
            print(f"[DEBUG] add_skin_to_selected_car: attached {len(skin_data['custom_layers'])} custom layer(s)")

        if self._glow_toggle.isChecked():
            if not self._emissive_dds_path:
                print("[DEBUG] add_skin_to_selected_car: aborted — glow enabled but missing emissive map")
                self.show_notification(
                    t("project.notification.need_emissive_map"),
                    "warning",
                )
                return
            skin_data["emissive_dds_path"] = self._emissive_dds_path

        self.project_data["cars"][self.selected_car_for_skin]["skins"].append(skin_data)
        self._mark_dirty()
        print(f"[DEBUG] add_skin_to_selected_car: skin {skin_name!r} added to {self.selected_car_for_skin!r}")
        if state.testing_mode and len(self.project_data["cars"]) > 1:
            print(f"[DEBUG] add_skin_to_selected_car: testing_mode broadcast starting "
                  f"({len(self.project_data['cars']) - 1} other car(s) in project)")
            broadcast_count = 0
            for car_key, car_info in self.project_data["cars"].items():
                if car_key == self.selected_car_for_skin:
                    continue
                target_suffix = car_info.get("variant_suffix", "")
                target_base   = car_info.get("base_carid", car_key)
                try:
                    from core.config import is_single_layer_variant
                except ImportError:
                    print("[DEBUG] add_skin_to_selected_car: core.config.is_single_layer_variant not available — assuming double layer")
                    def is_single_layer_variant(_c, _s): return False
                target_is_variant = bool(target_suffix) and not is_single_layer_variant(target_base, target_suffix)
                broadcast_skin = dict(skin_data)
                if broadcast_skin.get("custom_layers"):
                    broadcast_skin["custom_layers"] = [
                        dict(layer) for layer in broadcast_skin["custom_layers"]
                        if not layer.get("apply_to_glass")
                    ]
                if target_is_variant:
                    if broadcast_skin.get("is_colorable"):
                        if not broadcast_skin.get("data_map_path_2"):
                            broadcast_skin["data_map_path_2"] = broadcast_skin.get("data_map_path", "")
                        if not broadcast_skin.get("color_map_path_2"):
                            broadcast_skin["color_map_path_2"] = broadcast_skin.get("color_map_path", "")
                    else:
                        if not broadcast_skin.get("dds_path_2"):
                            broadcast_skin["dds_path_2"] = broadcast_skin.get("dds_path", "")
                    if broadcast_skin.get("custom_layers"):
                        mirrored_layers = []
                        for layer in broadcast_skin["custom_layers"]:
                            layer = dict(layer)
                            if layer.get("is_colorable"):
                                if not layer.get("data_map_path_2"):
                                    layer["data_map_path_2"] = layer.get("data_map_path", "")
                                if not layer.get("color_map_path_2"):
                                    layer["color_map_path_2"] = layer.get("color_map_path", "")
                            else:
                                if not layer.get("dds_path_2"):
                                    layer["dds_path_2"] = layer.get("dds_path", "")
                            if layer.get("opacity_map_path") and not layer.get("opacity_map_path_2"):
                                layer["opacity_map_path_2"] = layer["opacity_map_path"]
                            if layer.get("normal_map_path") and not layer.get("normal_map_path_2"):
                                layer["normal_map_path_2"] = layer["normal_map_path"]
                            for _dk in ("opacity_detail_map_path", "roughness_detail_map_path",
                                        "metallic_detail_map_path"):
                                if layer.get(_dk) and not layer.get(f"{_dk}_2"):
                                    layer[f"{_dk}_2"] = layer[_dk]
                            if layer.get("glowing") and layer.get("emissive_dds_path") and not layer.get("emissive_dds_path_2"):
                                layer["emissive_dds_path_2"] = layer["emissive_dds_path"]
                            mirrored_layers.append(layer)
                        broadcast_skin["custom_layers"] = mirrored_layers
                else:
                    broadcast_skin.pop("dds_path_2",       None)
                    broadcast_skin.pop("data_map_path_2",  None)
                    broadcast_skin.pop("color_map_path_2", None)
                    if broadcast_skin.get("custom_layers"):
                        stripped_layers = []
                        for layer in broadcast_skin["custom_layers"]:
                            layer = dict(layer)
                            for k in ("data_map_path_2", "color_map_path_2", "dds_path_2",
                                      "opacity_map_path_2", "normal_map_path_2", "emissive_dds_path_2",
                                      "opacity_detail_map_path_2", "roughness_detail_map_path_2",
                                      "metallic_detail_map_path_2"):
                                layer.pop(k, None)
                            stripped_layers.append(layer)
                        broadcast_skin["custom_layers"] = stripped_layers
                existing_names = {s.get("name") for s in car_info["skins"]}
                if broadcast_skin["name"] not in existing_names:
                    car_info["skins"].append(broadcast_skin)
                    broadcast_count += 1
                else:
                    print(f"[DEBUG] add_skin_to_selected_car: skipped broadcast to {car_key!r} — "
                          f"skin name {skin_name!r} already exists there")
            print(f"[DEBUG] add_skin_to_selected_car: testing_mode broadcast finished — "
                  f"applied to {broadcast_count} other vehicle(s)")
            if broadcast_count:
                self.show_notification(
                    f"[Testing] Skin '{skin_name}' also applied to "
                    f"{broadcast_count} other vehicle(s) in project.",
                    "info", 3500,
                )

        self.show_notification(
            t("project.notification.added_skin", name=skin_name), "success"
        )
        self._reset_skin_form_fields()
        current = self.selected_car_for_skin
        self._reselecting = bool(current)
        self.selected_car_for_skin = None
        self.refresh_project_display()
        QTimer.singleShot(50, lambda: self._reselect_car(current))

    def _reselect_car(self, car_id: Optional[str]):
        self._reselecting = False
        if car_id:
            print(f"[DEBUG] _reselect_car: re-selecting {car_id!r} after add/edit")
            self.selected_car_for_skin = car_id
            self.refresh_project_display()

    def remove_skin_from_car(self, car_id: str, skin_idx: int):
        if car_id in self.project_data["cars"]:
            skins = self.project_data["cars"][car_id]["skins"]
            if 0 <= skin_idx < len(skins):
                name = skins[skin_idx]["name"]
                print(f"[DEBUG] remove_skin_from_car: removing skin {name!r} (idx {skin_idx}) from {car_id!r}")
                del skins[skin_idx]
                self._mark_dirty()
                self.show_notification(
                    t("project.notification.removed_skin", name=name), "info"
                )
                self.refresh_project_display()
            else:
                print(f"[DEBUG] remove_skin_from_car: skin_idx {skin_idx} out of range for {car_id!r} "
                      f"({len(skins)} skins)")
        else:
            print(f"[DEBUG] remove_skin_from_car: {car_id!r} not found in project")

    def select_skin_for_editing(self, car_id: str, skin_idx: int):
        if car_id not in self.project_data["cars"]:
            print(f"[DEBUG] select_skin_for_editing: {car_id!r} not found in project")
            return
        skins = self.project_data["cars"][car_id]["skins"]
        if not (0 <= skin_idx < len(skins)):
            print(f"[DEBUG] select_skin_for_editing: skin_idx {skin_idx} out of range for {car_id!r} "
                  f"({len(skins)} skins)")
            return

        print(f"[DEBUG] select_skin_for_editing: editing skin idx {skin_idx} of {car_id!r}")
        self.selected_car_for_skin = car_id
        self.selected_skin_index   = skin_idx
        self.editing_mode          = True
        self._update_button_ui()

        skin = skins[skin_idx]
        self.skin_name_entry.setText(skin["name"])

        is_colorable = skin.get("is_colorable", False)
        self._colorable_toggle.setChecked(is_colorable)
        self._toggle_colorable()

        if is_colorable:
            self._data_map_path  = skin.get("data_map_path",  "")
            self._color_map_path = skin.get("color_map_path", "")
            self.data_map_entry.setText(os.path.basename(self._data_map_path))
            self.color_map_entry.setText(os.path.basename(self._color_map_path))
            self._load_preview(self._data_map_path,  self._dds_preview)
            self._load_preview(self._color_map_path, self._color_map_preview)
            self._data_map_path_2  = skin.get("data_map_path_2",  "")
            self._color_map_path_2 = skin.get("color_map_path_2", "")
            self.data_map_entry_2.setText(os.path.basename(self._data_map_path_2))
            self.color_map_entry_2.setText(os.path.basename(self._color_map_path_2))
            if self._data_map_path_2:
                self._load_preview(self._data_map_path_2, self._dds_preview_2)
            if self._color_map_path_2:
                self._load_preview(self._color_map_path_2, self._color_map_preview_2)
        else:
            self._dds_path = skin.get("dds_path", "")
            self.dds_entry.setText(os.path.basename(self._dds_path))
            self._load_preview(self._dds_path, self._dds_preview)
            self._dds_path_2 = skin.get("dds_path_2", "")
            self.dds_entry_2.setText(os.path.basename(self._dds_path_2))
            if self._dds_path_2:
                self._load_preview(self._dds_path_2, self._dds_preview_2)

        if "config_data" in skin:
            cd = skin["config_data"]
            self._config_toggle.setChecked(True)
            self._toggle_config_data()
            idx = self._config_type_combo.findText(cd.get("config_type", ""))
            if idx >= 0:
                self._config_type_combo.setCurrentIndex(idx)
            self._config_name_entry.setText(cd.get("config_name", ""))
            self._pc_file_path  = cd.get("pc_file_path",  "")
            self._jpg_file_path = cd.get("jpg_file_path", "")
            self.pc_file_entry.setText(os.path.basename(self._pc_file_path))
            self.jpg_file_entry.setText(os.path.basename(self._jpg_file_path))
            if "info_data" in cd:
                self._info_toggle.setChecked(True)
                self._toggle_info_data()
                self._load_info_data_into_ui(cd["info_data"])
            else:
                self._info_toggle.setChecked(False)
                self._toggle_info_data()
        else:
            self._config_toggle.setChecked(False)
            self._toggle_config_data()
            self._info_toggle.setChecked(False)
            self._toggle_info_data()

        if "material_properties" in skin:
            stored_mat_preset = skin.get("material_properties_preset", "")
            stored_mat_source = skin.get("material_properties_preset_source", "")
            self._pending_material_preset = (
                stored_mat_preset if isinstance(stored_mat_preset, str) else ""
            )
            self._pending_material_preset_source = (
                stored_mat_source if isinstance(stored_mat_source, str) else ""
            )
            self._material_toggle.setChecked(True)
            self._toggle_material_properties()
            self._load_material_properties_into_ui(skin["material_properties"])
            self._pending_material_preset = ""
            self._pending_material_preset_source = ""
        else:
            self._pending_material_preset = ""
            self._pending_material_preset_source = ""
            self._material_toggle.setChecked(False)
            self._toggle_material_properties()

        self._clear_custom_layers_ui()
        layers = list(skin.get("custom_layers", []))

        if "retro_rough_met_path" in skin or "retro_mask_path" in skin:
            print("[DEBUG] Converting legacy retro_rough_met/mask fields into a custom layer")
            legacy_layer = self._new_custom_layer_defaults()
            legacy_layer["is_colorable"]    = False
            legacy_layer["dds_path"]        = skin.get("retro_rough_met_path", "")
            legacy_layer["dds_path_2"]      = skin.get("retro_rough_met_path_2", "")
            legacy_layer["opacity_map_path"]   = skin.get("retro_mask_path", "")
            legacy_layer["opacity_map_path_2"] = skin.get("retro_mask_path_2", "")
            legacy_layer["retroreflectivity"] = 1.0
            legacy_layer["metallic_factor"] = 0.899999976
            legacy_layer["roughness_factor"] = 0.5
            layers.append(legacy_layer)
        elif "rough_met_path" in skin:
            print("[DEBUG] Converting legacy rough_met field into a custom layer")
            legacy_layer = self._new_custom_layer_defaults()
            legacy_layer["is_colorable"] = False
            legacy_layer["dds_path"]     = skin.get("rough_met_path", "")
            legacy_layer["dds_path_2"]   = skin.get("rough_met_path_2", "")
            legacy_layer["metallic_factor"]  = 0.95
            legacy_layer["roughness_factor"] = 0.7
            legacy_layer["clear_coat_roughness_factor"] = 0.03
            layers.append(legacy_layer)

        for layer in layers:
            self._add_custom_layer(layer)

        if "emissive_dds_path" in skin:
            self._glow_toggle.setChecked(True)
            self._toggle_glow()
            self._emissive_dds_path = skin["emissive_dds_path"]
            self.emissive_entry.setText(os.path.basename(self._emissive_dds_path))
        else:
            self._glow_toggle.setChecked(False)
            self._toggle_glow()

        self._show_skin_form(True)
        self._update_variant_ui()
        self.refresh_project_display()
        self.show_notification(t("project.notification.editing_skin", name=skin["name"]), "info")

    def update_skin(self):
        if not self.editing_mode or self.selected_skin_index is None:
            print("[DEBUG] update_skin: aborted — not in editing mode or no skin index selected")
            return
        if self.selected_car_for_skin not in self.project_data["cars"]:
            print(f"[DEBUG] update_skin: aborted — {self.selected_car_for_skin!r} no longer in project, cancelling edit")
            self.cancel_skin_editing()
            return

        skin_name    = self.skin_name_entry.text().strip()
        is_colorable = self._colorable_toggle.isChecked()
        is_var       = self._needs_double_layer()
        print(f"[DEBUG] update_skin: car={self.selected_car_for_skin!r} idx={self.selected_skin_index} "
              f"skin_name={skin_name!r} is_colorable={is_colorable} is_var={is_var}")

        if not skin_name:
            print("[DEBUG] update_skin: aborted — skin name is empty")
            self.show_notification(t("project.notification.skin_name_required"), "error")
            return

        _bad = _find_illegal_chars(skin_name)
        if _bad:
            print(f"[DEBUG] update_skin: aborted — illegal chars in skin name {skin_name!r}: {_bad}")
            self.show_notification(
                t("project.notification.invalid_skin_name", chars=" ".join(_bad)),
                "error", 6000,
            )
            return

        skins = self.project_data["cars"][self.selected_car_for_skin]["skins"]
        skin  = skins[self.selected_skin_index]
        skin["name"]         = skin_name
        skin["is_colorable"] = is_colorable

        if is_colorable:
            skin["data_map_path"]  = self._data_map_path
            skin["color_map_path"] = self._color_map_path
            skin.pop("dds_path",   None)
            skin.pop("dds_path_2", None)
            if is_var:
                skin["data_map_path_2"]  = self._data_map_path_2
                skin["color_map_path_2"] = self._color_map_path_2
            else:
                skin.pop("data_map_path_2",  None)
                skin.pop("color_map_path_2", None)
        else:
            skin["dds_path"] = self._dds_path
            skin.pop("data_map_path",   None)
            skin.pop("color_map_path",  None)
            skin.pop("data_map_path_2", None)
            skin.pop("color_map_path_2",None)
            if is_var:
                skin["dds_path_2"] = self._dds_path_2
            else:
                skin.pop("dds_path_2", None)

        if self._config_toggle.isChecked():
            skin["config_data"] = {
                "config_type":   self._config_type_combo.currentText(),
                "config_name":   self._config_name_entry.text().strip(),
                "pc_file_path":  self._pc_file_path,
                "jpg_file_path": self._jpg_file_path,
            }
            if self._info_toggle.isChecked():
                info_data = self._collect_info_data()
                if info_data:
                    skin["config_data"]["info_data"] = info_data
        else:
            skin.pop("config_data", None)

        if self._material_toggle.isChecked():
            mat = self._collect_material_properties()
            if mat:
                skin["material_properties"] = mat
                mat_preset = self._collect_material_preset_name()
                if mat_preset:
                    skin["material_properties_preset"]        = mat_preset
                    skin["material_properties_preset_source"] = self._collect_material_preset_source()
                else:
                    skin.pop("material_properties_preset", None)
                    skin.pop("material_properties_preset_source", None)
            else:
                skin.pop("material_properties_preset", None)
                skin.pop("material_properties_preset_source", None)
        else:
            skin.pop("material_properties", None)
            skin.pop("material_properties_preset", None)
            skin.pop("material_properties_preset_source", None)

        if self._custom_layer_cards:
            if not self._validate_custom_layers():
                print("[DEBUG] update_skin: aborted — custom layer validation failed")
                return
            skin["custom_layers"] = self._collect_custom_layers()
            print(f"[DEBUG] update_skin: attached {len(skin['custom_layers'])} custom layer(s)")
        else:
            skin.pop("custom_layers", None)
        skin.pop("rough_met_path", None)
        skin.pop("rough_met_path_2", None)
        skin.pop("retro_rough_met_path", None)
        skin.pop("retro_rough_met_path_2", None)
        skin.pop("retro_mask_path", None)
        skin.pop("retro_mask_path_2", None)

        if self._glow_toggle.isChecked():
            if not self._emissive_dds_path:
                print("[DEBUG] update_skin: aborted — glow enabled but missing emissive map")
                self.show_notification(
                    t("project.notification.need_emissive_map"),
                    "warning",
                )
                return
            skin["emissive_dds_path"] = self._emissive_dds_path
        else:
            skin.pop("emissive_dds_path", None)

        self._mark_dirty()
        print(f"[DEBUG] update_skin: saved changes to skin {skin_name!r}")
        self.show_notification(t("project.notification.updated_skin", name=skin_name), "success")
        self.cancel_skin_editing()

    def cancel_skin_editing(self):
        print("[DEBUG] cancel_skin_editing: exiting edit mode")
        self.editing_mode        = False
        self.selected_skin_index = None
        self._update_button_ui()
        self._reset_skin_form_fields()
        self.refresh_project_display()

    def _update_button_ui(self):
        if self.editing_mode:
            self.add_skin_btn.setText(t("project.update_skin"))
            self.cancel_edit_btn.setVisible(True)
        else:
            self.add_skin_btn.setText(t("project.add_skin"))
            self.cancel_edit_btn.setVisible(False)
        self._update_form_header()
        self._update_ready_state()

    def _reset_skin_form_fields(self):
        print("[DEBUG] _reset_skin_form_fields: clearing skin form")
        for widget, attr in [
            (self.skin_name_entry,    None),
            (self.dds_entry,          None),
            (self.dds_entry_2,        None),
            (self.pc_file_entry,      None),
            (self.jpg_file_entry,     None),
            (self.data_map_entry,     None),
            (self.color_map_entry,    None),
            (self.data_map_entry_2,   None),
            (self.color_map_entry_2,  None),
            (self._config_name_entry, None),
            (self.emissive_entry,     None),
        ]:
            try:
                widget.clear()
            except Exception as exc:
                print(f"[DEBUG] _reset_skin_form_fields: failed to clear widget {widget!r}: {exc}")

        self._dds_path        = ""
        self._dds_path_2      = ""
        self._data_map_path   = ""
        self._color_map_path  = ""
        self._data_map_path_2 = ""
        self._color_map_path_2= ""
        self._pc_file_path    = ""
        self._jpg_file_path   = ""
        self._emissive_dds_path = ""

        try:
            self._dds_preview.setVisible(False)
            self._dds_preview.clear()
        except Exception as exc:
            print(f"[DEBUG] _reset_skin_form_fields: failed to clear dds_preview: {exc}")
        try:
            self._color_map_preview.setVisible(False)
            self._color_map_preview.clear()
        except Exception as exc:
            print(f"[DEBUG] _reset_skin_form_fields: failed to clear color_map_preview: {exc}")
        try:
            self._dds_preview_2.setVisible(False)
            self._dds_preview_2.clear()
        except Exception as exc:
            print(f"[DEBUG] _reset_skin_form_fields: failed to clear dds_preview_2: {exc}")
        try:
            self._color_map_preview_2.setVisible(False)
            self._color_map_preview_2.clear()
        except Exception as exc:
            print(f"[DEBUG] _reset_skin_form_fields: failed to clear color_map_preview_2: {exc}")

        for toggle in (self._colorable_toggle, self._config_toggle, self._material_toggle, self._glow_toggle, self._info_toggle):
            try:
                toggle.blockSignals(True)
                toggle.setChecked(False)
                toggle.blockSignals(False)
            except Exception as exc:
                print(f"[DEBUG] _reset_skin_form_fields: failed to reset toggle {toggle!r}: {exc}")

        self._toggle_colorable()
        self._toggle_config_data()
        self._toggle_material_properties()
        self._clear_custom_layers_ui()
        self._toggle_glow()
        self._toggle_info_data()
        self._update_variant_ui()

        self._clear_layout(self._mat_props_layout)
        self.material_properties_entries.clear()
        self._material_preset_row = None
        self._pending_material_preset = ""
        self._pending_material_preset_source = ""

        self._clear_layout(self._info_data_layout)
        self.info_data_entries.clear()
        self._info_field_originals.clear()


    def browse_dds(self):
        path, _ = QFileDialog.getOpenFileName(
            self, t("project.dialog_select_dds"), "", "DDS files (*.dds);;All files (*.*)"
        )
        if path:
            print(f"[DEBUG] browse_dds: selected {path!r}")
            self._apply_file("dds", path)
        else:
            print("[DEBUG] browse_dds: dialog cancelled")

    def browse_dds_2(self):
        v_suffix = self._selected_variant_suffix()
        title = t("project.dialog_select_dds_variant", variant=self._selected_variant_label())
        path, _ = QFileDialog.getOpenFileName(
            self, title, "", "DDS files (*.dds);;All files (*.*)"
        )
        if path:
            print(f"[DEBUG] browse_dds_2: selected {path!r}")
            self._apply_file("dds2", path)
        else:
            print("[DEBUG] browse_dds_2: dialog cancelled")

    def _get_vehicle_browse_dir(self) -> str:
        mods_path = _get_mods_folder_path()
        print(f"[DEBUG] _get_vehicle_browse_dir: mods_path={mods_path!r}")
        if not mods_path or not os.path.isdir(mods_path):
            return ""

        parent       = os.path.dirname(mods_path)
        vehicles_dir = os.path.join(parent, "vehicles")
        print(f"[DEBUG] _get_vehicle_browse_dir: vehicles_dir={vehicles_dir!r}  exists={os.path.isdir(vehicles_dir)}")

        base_carid = ""
        if self.selected_car_for_skin:
            car_info   = self.project_data["cars"].get(self.selected_car_for_skin, {})
            base_carid = car_info.get("base_carid", "") or _split_project_key(self.selected_car_for_skin)[0]
        print(f"[DEBUG] _get_vehicle_browse_dir: selected={self.selected_car_for_skin!r}  base_carid={base_carid!r}")

        if base_carid:
            vehicle_dir = os.path.join(vehicles_dir, base_carid)
            print(f"[DEBUG] _get_vehicle_browse_dir: vehicle_dir={vehicle_dir!r}  exists={os.path.isdir(vehicle_dir)}")
            if os.path.isdir(vehicle_dir):
                return vehicle_dir

        if os.path.isdir(vehicles_dir):
            return vehicles_dir

        return mods_path

    def _browse_pc_file(self):
        init_dir = self._get_vehicle_browse_dir()
        path, _ = QFileDialog.getOpenFileName(
            self, t("project.dialog_select_pc"), init_dir, "PC files (*.pc);;All files (*.*)"
        )
        if path:
            print(f"[DEBUG] _browse_pc_file: selected {path!r}")
            self._apply_file("pc", path)
        else:
            print("[DEBUG] _browse_pc_file: dialog cancelled")

    def _browse_jpg_file(self):
        init_dir = self._get_vehicle_browse_dir()
        path, _ = QFileDialog.getOpenFileName(
            self, t("project.dialog_select_jpg"), init_dir,
            "JPG files (*.jpg);;JPEG files (*.jpeg);;All files (*.*)"
        )
        if path:
            print(f"[DEBUG] _browse_jpg_file: selected {path!r}")
            self._apply_file("jpg", path)
        else:
            print("[DEBUG] _browse_jpg_file: dialog cancelled")

    def _browse_data_map(self):
        path, _ = QFileDialog.getOpenFileName(
            self, t("project.dialog_select_base_color_map"), "", "PNG files (*.png);;All files (*.*)"
        )
        if path:
            print(f"[DEBUG] _browse_data_map: selected {path!r}")
            self._apply_file("data", path)
        else:
            print("[DEBUG] _browse_data_map: dialog cancelled")

    def _browse_color_map(self):
        path, _ = QFileDialog.getOpenFileName(
            self, t("project.dialog_select_color_palette"), "", "PNG files (*.png);;All files (*.*)"
        )
        if path:
            print(f"[DEBUG] _browse_color_map: selected {path!r}")
            self._apply_file("color", path)
        else:
            print("[DEBUG] _browse_color_map: dialog cancelled")

    def _browse_data_map_2(self):
        v_suffix = self._selected_variant_suffix()
        title = t("project.dialog_select_base_color_map_v", variant=self._selected_variant_label())
        path, _ = QFileDialog.getOpenFileName(
            self, title, "", "PNG files (*.png);;All files (*.*)"
        )
        if path:
            print(f"[DEBUG] _browse_data_map_2: selected {path!r}")
            self._apply_file("data2", path)
        else:
            print("[DEBUG] _browse_data_map_2: dialog cancelled")

    def _browse_color_map_2(self):
        v_suffix = self._selected_variant_suffix()
        title = t("project.dialog_select_color_palette_v", variant=self._selected_variant_label())
        path, _ = QFileDialog.getOpenFileName(
            self, title, "", "PNG files (*.png);;All files (*.*)"
        )
        if path:
            print(f"[DEBUG] _browse_color_map_2: selected {path!r}")
            self._apply_file("color2", path)
        else:
            print("[DEBUG] _browse_color_map_2: dialog cancelled")

    def _load_preview(self, path: str, label: QLabel):
        print(f"[DEBUG] _load_preview: loading {path!r}")
        label.setVisible(False)
        label.clear()
        if not path:
            return
        if not os.path.exists(path):
            label.setText(f"⚠  File not found:\n{os.path.basename(path)}")
            label.setStyleSheet(
                f"color:{COLORS.get('error','#e74c3c')};"
                "background:transparent;border:none;"
            )
            label.setAlignment(Qt.AlignCenter)
            label.setVisible(True)
            return
        if not getattr(state, 'texture_previews_enabled', True):
            print(f"[DEBUG] _load_preview: previews disabled — skipping display for {path!r}")
            return
        px = _load_pixmap_robust(path, 360, _PREVIEW_H)
        if px and not px.isNull():
            label.setPixmap(px)
            label.setStyleSheet("background:transparent;border:none;")
            label.setToolTip(path)
        else:
            label.setText(f"📄  {os.path.basename(path)}")
            label.setStyleSheet(
                f"color:{COLORS['text_secondary']};"
                "background:transparent;border:none;"
            )
            label.setAlignment(Qt.AlignCenter)
        label.setVisible(True)


    def _toggle_config_data(self):
        on = self._config_toggle.isChecked()
        print(f"[DEBUG] _toggle_config_data: {on}")
        self._config_name_lbl.setVisible(on)
        self._config_name_entry.setVisible(on)
        self._config_type_lbl.setVisible(on)
        self._config_type_combo.setVisible(on)
        self._config_files_widget.setVisible(on)
        self._update_ready_state()

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
                continue
            child_layout = item.layout()
            if child_layout is not None:
                self._clear_layout(child_layout)

    def _toggle_info_data(self):
        on = self._info_toggle.isChecked()
        print(f"[DEBUG] _toggle_info_data: {on}")
        if on:
            if not self.selected_car_for_skin:
                print("[DEBUG] _toggle_info_data: aborted — no car selected")
                self.show_notification(t("project.notification.select_car_first"), "warning")
                self._info_toggle.setChecked(False)
                return
            car_info = self.project_data["cars"][self.selected_car_for_skin]
            base = car_info.get("base_carid", self.selected_car_for_skin)
            variant_suffix = car_info.get("variant_suffix", "")
            fields = self._load_info_template_fields(base, variant_suffix)
            fields = {k: v for k, v in fields.items()
                      if k not in ("Config Type", "Configuration")}
            if not fields:
                print(f"[DEBUG] _toggle_info_data: aborted — no editable info fields for base={base!r} variant={variant_suffix!r}")
                self.show_notification(
                    t("project.notification.no_info_fields",
                      default="No editable info fields found for this vehicle."),
                    "warning"
                )
                self._info_toggle.setChecked(False)
                return
            print(f"[DEBUG] _toggle_info_data: populating {len(fields)} field(s) for base={base!r}")
            self._populate_info_data_ui(fields)
        self._info_data_widget.setVisible(on)

    def _populate_info_data_ui(self, fields: Dict[str, Any]):
        self._clear_layout(self._info_data_layout)
        self.info_data_entries.clear()
        self._info_field_originals = dict(fields)

        hdr = self._mk_label(t("project.info_data", default="Vehicle Info"), bold=True)
        self._info_data_layout.addWidget(hdr)

        hint = QLabel(t("project.info_data_hint",
                         default="Leave a field blank to keep the template's default value."))
        hint.setFont(font(10))
        hint.setWordWrap(True)
        hint.setStyleSheet(_label_qss("text_secondary"))
        self._info_data_layout.addWidget(hint)

        fields_grid = QHBoxLayout()
        fields_grid.setSpacing(8)
        col_count = 0
        desc_fields: Dict[str, Any] = {}
        for key, value in fields.items():
            if key.strip().lower() == "description":
                desc_fields[key] = value
                continue

            fcol = QVBoxLayout()
            lbl = QLabel(key)
            lbl.setFont(font(9))
            lbl.setStyleSheet(_label_qss("text_secondary"))
            fcol.addWidget(lbl)

            entry = QLineEdit()
            entry.setPlaceholderText("" if value is None else str(value))
            entry.setFixedHeight(30)
            entry.setFont(font(11))
            entry.setStyleSheet(self._entry_style())
            fcol.addWidget(entry)

            fields_grid.addLayout(fcol)
            col_count += 1
            self.info_data_entries[key] = entry

            if col_count == 4:
                self._info_data_layout.addLayout(fields_grid)
                fields_grid = QHBoxLayout()
                fields_grid.setSpacing(8)
                col_count = 0

        if col_count:
            fields_grid.addStretch()
            self._info_data_layout.addLayout(fields_grid)

        for key, value in desc_fields.items():
            dcol = QVBoxLayout()
            dcol.setContentsMargins(0, 6, 0, 0)
            dlbl = QLabel(key)
            dlbl.setFont(font(9))
            dlbl.setStyleSheet(_label_qss("text_secondary"))
            dcol.addWidget(dlbl)

            dentry = QLineEdit()
            dentry.setPlaceholderText("" if value is None else str(value))
            dentry.setFixedHeight(36)
            dentry.setFont(font(11))
            dentry.setStyleSheet(self._entry_style())
            dcol.addWidget(dentry)

            self._info_data_layout.addLayout(dcol)
            self.info_data_entries[key] = dentry

    def _collect_info_data(self) -> Dict[str, Any]:
        result: Dict[str, Any] = {}
        for key, widget in self.info_data_entries.items():
            val = widget.text().strip()
            if not val:
                continue
            orig = self._info_field_originals.get(key)
            if isinstance(orig, (int, float)) and not isinstance(orig, bool):
                try:
                    num = float(val)
                    if isinstance(orig, int) and "." not in val:
                        result[key] = int(num)
                    else:
                        result[key] = num
                except ValueError:
                    print(f"[DEBUG] _collect_info_data: invalid numeric value for {key!r}: {val!r} — ignoring")
                    self.show_notification(
                        t("project.notification.invalid_info_value",
                          default=f"'{key}' must be a number — ignoring '{val}'.",
                          field=key, value=val),
                        "warning"
                    )
                    continue
            else:
                result[key] = val
        print(f"[DEBUG] _collect_info_data: collected {len(result)} field(s)")
        return result

    def _load_info_data_into_ui(self, info_data: Dict[str, Any]):
        applied = 0
        for key, val in info_data.items():
            if key in self.info_data_entries:
                self.info_data_entries[key].setText(str(val))
                applied += 1
        print(f"[DEBUG] _load_info_data_into_ui: applied {applied}/{len(info_data)} field(s)")

    def _toggle_colorable(self):
        on      = self._colorable_toggle.isChecked()
        print(f"[DEBUG] _toggle_colorable: {on}")
        self._dds_widget.setVisible(not on)
        self._colorable_widget.setVisible(on)
        self._sync_texture_mode_buttons()
        self._refresh_texture_previews()
        self._update_variant_ui()

    def _toggle_glow(self):
        on = self._glow_toggle.isChecked()
        print(f"[DEBUG] _toggle_glow: {on}")
        self._glow_widget.setVisible(on)
        if not on:
            self._emissive_dds_path = ""
            self.emissive_entry.clear()
        self._update_ready_state()

    def _browse_emissive_dds(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            t("project.dialog_select_emissive"),
            "",
            "DDS files (*.dds);;All files (*.*)",
        )
        if path:
            print(f"[DEBUG] _browse_emissive_dds: selected {path!r}")
            self._apply_file("emissive", path)
        else:
            print("[DEBUG] _browse_emissive_dds: dialog cancelled")


    def _max_new_layers(self) -> int:
        used = sum(self._layer_belongs_to_active_group(card)
                   for card in self._custom_layer_cards)
        try:
            from core.file_ops import get_max_custom_layers
        except ImportError:
            print("[DEBUG] _max_new_layers: core.file_ops layer limit helpers not available")
            get_max_custom_layers = None

        if self._active_layer_target:
            target_key = self._active_window_mesh_target
            if target_key is None:
                return 0
            if not self.selected_car_for_skin:
                fallback = max(0, 3 - used)
                print(f"[DEBUG] _max_new_layers: using window fallback={fallback} "
                      f"(selected_car={self.selected_car_for_skin!r})")
                return fallback

            car_info = self.project_data["cars"].get(self.selected_car_for_skin, {})
            base = car_info.get("base_carid", self.selected_car_for_skin)
            material_name = self._window_target_material_name(base, target_key)
            if material_name is None:
                return 0
            capacity_key = (base, material_name)
            if capacity_key in self._window_layer_capacity_errors:
                return 0
            capacity = self._window_layer_capacity_cache.get(capacity_key)
            if capacity is None:
                self._request_window_layer_capacity(base, material_name)
                return 0
            result = max(0, capacity - used)
            print(f"[DEBUG] _max_new_layers: window material {material_name!r} "
                  f"for {base!r} "
                  f"capacity={capacity} used={used} -> remaining={result}")
            return result

        if not self.selected_car_for_skin or not get_max_custom_layers:
            fallback = max(0, 4 - 2 - used)
            print(f"[DEBUG] _max_new_layers: using permissive fallback={fallback} "
                  f"(selected_car={self.selected_car_for_skin!r}, get_max_custom_layers={'available' if get_max_custom_layers else 'missing'})")
            return fallback

        car_info = self.project_data["cars"].get(self.selected_car_for_skin, {})
        base = car_info.get("base_carid", self.selected_car_for_skin)
        variant_suffix = car_info.get("variant_suffix", "")
        try:
            from core.settings import get_vehicles_dir, get_bundle_path
            roots = [get_vehicles_dir(), os.path.join(get_bundle_path(), "vehicles")]
        except ImportError:
            print("[DEBUG] _max_new_layers: core.settings vehicle dirs not available — using cwd/vehicles")
            roots = [os.path.join(os.getcwd(), "vehicles")]

        template_dir = None
        target = f"skinname{variant_suffix.lower()}" if variant_suffix else "skinname"
        for root in roots:
            vp = os.path.join(root, base)
            if os.path.isdir(vp):
                for entry in os.listdir(vp):
                    if entry.lower() == target and os.path.isdir(os.path.join(vp, entry)):
                        template_dir = os.path.join(vp, entry)
                        break
            if template_dir:
                break

        if not template_dir:
            fallback = max(0, 4 - 2 - used)
            print(f"[DEBUG] _max_new_layers: template dir not found for base={base!r} "
                  f"variant={variant_suffix!r} — using permissive fallback={fallback}")
            return fallback

        existing_cap = get_max_custom_layers(template_dir)
        result = max(0, existing_cap - used)
        print(f"[DEBUG] _max_new_layers: template={template_dir!r} cap={existing_cap} "
              f"used={used} -> remaining={result}")
        return result

    def _layer_belongs_to_active_group(self, card: Dict[str, Any]) -> bool:
        is_window = bool(card.get("apply_to_glass"))
        if is_window != self._active_layer_target:
            return False
        if not is_window:
            return True
        target_key = self._active_window_mesh_target
        if target_key is None:
            return False
        card_target = card.get("glass_target", "") or ""
        return card_target == "" or card_target == target_key

    def _window_target_material_name(
        self,
        base_carid: str,
        target_key: str,
    ) -> Optional[str]:
        if not target_key:
            return ""
        targets = self._window_mesh_target_cache.get(base_carid)
        if targets is None:
            self._ensure_window_mesh_targets(base_carid)
            return None
        target = next(
            (item for item in targets if item.get("key") == target_key),
            None,
        )
        if not target:
            return None
        material_name = target.get("source_material")
        return material_name if isinstance(material_name, str) else None

    def _refresh_layers_limit_label(self):
        self._refresh_layers_limit_label_impl()
        if hasattr(self, "_window_groups"):
            self._refresh_window_groups()

    def _refresh_layers_limit_label_impl(self):
        if self._active_layer_target and self.selected_car_for_skin:
            car_info = self.project_data["cars"].get(self.selected_car_for_skin, {})
            base = car_info.get("base_carid", self.selected_car_for_skin)
            target_key = self._active_window_mesh_target
            if target_key is None:
                self._layers_limit_lbl.setText(
                    t("project.window_target_select_hint")
                )
                self._add_layer_btn.setEnabled(False)
                return
            if target_key:
                if base in self._window_mesh_target_errors:
                    self._layers_limit_lbl.setText(
                        t("project.window_layers_check_failed",
                          error=self._window_mesh_target_errors[base])
                    )
                    self._add_layer_btn.setEnabled(False)
                    return
                if base not in self._window_mesh_target_cache:
                    self._ensure_window_mesh_targets(base)
                    self._layers_limit_lbl.setText(
                        t("project.window_layers_checking")
                    )
                    self._add_layer_btn.setEnabled(False)
                    return
                if self._window_target_material_name(base, target_key) is None:
                    self._layers_limit_lbl.setText(
                        t("project.window_target_missing_hint")
                    )
                    self._add_layer_btn.setEnabled(False)
                    return
            material_name = self._window_target_material_name(base, target_key)
            if material_name is None:
                self._layers_limit_lbl.setText(
                    t("project.window_layers_checking")
                )
                self._add_layer_btn.setEnabled(False)
                return
            capacity_key = (base, material_name)
            error = self._window_layer_capacity_errors.get(capacity_key)
            if error:
                self._layers_limit_lbl.setText(
                    t("project.window_layers_check_failed", error=error)
                )
                self._add_layer_btn.setEnabled(False)
                return
            if capacity_key not in self._window_layer_capacity_cache:
                self._request_window_layer_capacity(base, material_name)
                self._layers_limit_lbl.setText(
                    t("project.window_layers_checking")
                )
                self._add_layer_btn.setEnabled(False)
                return

        remaining = self._max_new_layers()
        used = sum(self._layer_belongs_to_active_group(card)
                   for card in self._custom_layer_cards)
        self._layers_limit_lbl.setText(
            t("project.custom_layers_remaining", used=used, remaining=remaining)
        )
        self._add_layer_btn.setEnabled(remaining > 0)

    def _request_window_layer_capacity(
        self,
        base_carid: str,
        material_name: str,
    ):
        key = (base_carid, material_name)
        if (
            key in self._window_layer_capacity_cache
            or key in self._window_layer_capacity_errors
            or key in self._window_layer_capacity_workers
        ):
            return
        worker = _WindowLayerLimitWorker(base_carid, material_name, self)
        worker.capacity_ready.connect(self._on_window_layer_capacity_ready)
        worker.failed.connect(self._on_window_layer_capacity_failed)
        worker.finished.connect(
            lambda capacity_key=key:
                self._window_layer_capacity_workers.pop(capacity_key, None)
        )
        worker.finished.connect(worker.deleteLater)
        self._window_layer_capacity_workers[key] = worker
        worker.start()

    def _on_window_layer_capacity_ready(
        self,
        base_carid: str,
        material_name: str,
        capacity: int,
    ):
        key = (base_carid, material_name)
        self._window_layer_capacity_cache[key] = capacity
        self._window_layer_capacity_errors.pop(key, None)
        self._flush_pending_first_layers()
        self._refresh_window_groups()
        if (
            self._active_layer_target
            and self.selected_car_for_skin
            and self.project_data["cars"].get(
                self.selected_car_for_skin, {}
            ).get("base_carid", self.selected_car_for_skin) == base_carid
            and self._active_window_mesh_target is not None
            and self._window_target_material_name(
                base_carid, self._active_window_mesh_target
            ) == material_name
        ):
            self._refresh_layers_limit_label()

    def _on_window_layer_capacity_failed(
        self,
        base_carid: str,
        material_name: str,
        error: str,
    ):
        key = (base_carid, material_name)
        self._window_layer_capacity_errors[key] = error
        if (
            self._active_layer_target
            and self.selected_car_for_skin
            and self.project_data["cars"].get(
                self.selected_car_for_skin, {}
            ).get("base_carid", self.selected_car_for_skin) == base_carid
            and self._active_window_mesh_target is not None
            and self._window_target_material_name(
                base_carid, self._active_window_mesh_target
            ) == material_name
        ):
            message = t("project.window_layers_check_failed", error=describe_error_text(error))
            self._refresh_layers_limit_label()
            self.show_notification(message, "error")

    def _ensure_window_mesh_targets(self, base_carid: str):
        if (
            base_carid in self._window_mesh_target_cache
            or base_carid in self._window_mesh_target_workers
            or base_carid in self._window_mesh_target_errors
        ):
            return
        worker = _WindowMeshTargetsWorker(base_carid, self)
        worker.targets_ready.connect(self._on_window_mesh_targets_ready)
        worker.failed.connect(self._on_window_mesh_targets_failed)
        worker.finished.connect(
            lambda carid=base_carid:
                self._window_mesh_target_workers.pop(carid, None)
        )
        worker.finished.connect(worker.deleteLater)
        self._window_mesh_target_workers[base_carid] = worker
        worker.start()

    def _on_window_mesh_targets_ready(self, base_carid: str, targets):
        self._window_mesh_target_cache[base_carid] = targets
        self._window_mesh_target_errors.pop(base_carid, None)
        self._refresh_window_target_selector(base_carid)
        self._flush_pending_first_layers()

    def _on_window_mesh_targets_failed(self, base_carid: str, error: str):
        self._window_mesh_target_errors[base_carid] = error
        print(f"[WARNING] Could not load glass mesh targets for {base_carid}: {error}")
        self._refresh_window_target_selector(base_carid)

    def _refresh_window_target_selector(self, base_carid: str):
        current = self.project_data["cars"].get(self.selected_car_for_skin, {})
        current_base = current.get("base_carid", self.selected_car_for_skin)
        if current_base != base_carid:
            return
        targets = self._window_mesh_target_cache.get(base_carid)
        combo = self._window_mesh_target_combo
        added = set(self._added_window_targets)
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(t("project.window_target_select"), None)
        if "" not in added:
            combo.addItem(t("project.window_target_all"), "")
        for target in targets or []:
            if target["key"] not in added:
                combo.addItem(target["label"], target["key"])
        if base_carid in self._window_mesh_target_errors:
            combo.setToolTip(
                t(
                    "project.window_targets_error",
                    error=self._window_mesh_target_errors[base_carid],
                )
            )
        else:
            combo.setToolTip(t("project.window_target_hint"))
        combo.setCurrentIndex(0)
        if targets is None and base_carid in self._window_mesh_target_workers:
            combo.addItem(t("project.window_targets_loading"), None)
            loading_index = combo.count() - 1
            combo.model().item(loading_index).setEnabled(False)
            combo.setToolTip(t("project.window_targets_loading"))
        combo.blockSignals(False)
        self._refresh_window_layer_cards()
        self._refresh_layers_limit_label()

    def _select_window_mesh_target(self, target_key: str):
        combo = self._window_mesh_target_combo
        index = combo.findData(target_key)
        if index < 0:
            combo.addItem(t("project.window_target_missing"), target_key)
            index = combo.count() - 1
        combo.setCurrentIndex(index)

    def _on_window_mesh_target_changed(self, _index: int):
        pass

    def _window_target_label(self, base_carid: str, key: str) -> str:
        if not key:
            return t("project.window_target_all")
        if base_carid not in self._window_mesh_target_cache:
            return t("project.window_targets_loading")
        for target in self._window_mesh_target_cache.get(base_carid) or []:
            if target.get("key") == key:
                return target.get("label", key)
        return t("project.window_target_missing")

    def _on_add_window_target(self):
        key = self._window_mesh_target_combo.currentData()
        if key is None:
            self.show_notification(t("project.window_target_select_hint"), "info")
            return
        self._add_window_target(key)

    def _add_window_target(self, key: str):
        if key not in self._added_window_targets:
            self._added_window_targets.append(key)
        self._ensure_window_group(key)
        self._active_window_mesh_target = key
        if not self._window_layer_count(key, exact=True):
            self._pending_first_layers.add(key)
        self._after_window_targets_changed()
        self._flush_pending_first_layers()

    def _remove_window_target(self, key: str):
        for card in list(self._custom_layer_cards):
            if card.get("apply_to_glass") and (card.get("glass_target", "") or "") == key:
                self._remove_custom_layer(card)
        if key in self._added_window_targets:
            self._added_window_targets.remove(key)
        self._pending_first_layers.discard(key)
        group = self._window_groups.pop(key, None)
        if group is not None:
            group["frame"].hide()
            group["frame"].deleteLater()
        if self._active_window_mesh_target == key:
            self._active_window_mesh_target = (
                self._added_window_targets[0] if self._added_window_targets else None
            )
        self._after_window_targets_changed()

    def _add_layer_to_window(self, key: str):
        self._active_window_mesh_target = key
        group = self._window_groups.get(key)
        if group is not None and not group["body"].isVisible():
            group["body"].setVisible(True)
            group["toggle"].setText("▾")
        self._refresh_window_groups()
        QTimer.singleShot(0, self._add_custom_layer)

    def _after_window_targets_changed(self):
        if self.selected_car_for_skin:
            self._refresh_window_target_selector(self._current_base_carid())
        else:
            self._refresh_window_layer_cards()
            self._refresh_layers_limit_label()

    def _current_base_carid(self) -> str:
        car_info = self.project_data["cars"].get(self.selected_car_for_skin, {})
        return car_info.get("base_carid", self.selected_car_for_skin)

    def _window_layer_count(self, key: str, exact: bool = False) -> int:
        total = 0
        for card in self._custom_layer_cards:
            if not card.get("apply_to_glass"):
                continue
            card_key = card.get("glass_target", "") or ""
            if card_key == key or (not exact and card_key == ""):
                total += 1
        return total

    def _flush_pending_first_layers(self):
        for key in list(self._pending_first_layers):
            if key not in self._added_window_targets or self._window_layer_count(key, exact=True):
                self._pending_first_layers.discard(key)
                continue
            if self.selected_car_for_skin:
                base = self._current_base_carid()
                material = self._window_target_material_name(base, key)
                if material is None:
                    continue
                cap_key = (base, material)
                if cap_key in self._window_layer_capacity_errors:
                    self._pending_first_layers.discard(key)
                    continue
                capacity = self._window_layer_capacity_cache.get(cap_key)
                if capacity is None:
                    self._request_window_layer_capacity(base, material)
                    continue
                if capacity <= 0:
                    self._pending_first_layers.discard(key)
                    continue
            self._pending_first_layers.discard(key)
            layer_data = self._new_custom_layer_defaults()
            layer_data["apply_to_glass"] = True
            layer_data["glass_target"] = key
            self._add_custom_layer(layer_data)

    def _ensure_window_group(self, key: str) -> Dict[str, Any]:
        group = self._window_groups.get(key)
        if group is not None:
            return group
        page_layout = self._layer_layouts[True]
        frame = QFrame()
        v = QVBoxLayout(frame)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(6)
        toggle = QPushButton("▾")
        toggle.setFixedSize(28, 28)
        toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        toggle.setToolTip(_tw("project.window_group_toggle", "Collapse / expand this window"))
        toggle.setStyleSheet(
            f"QPushButton{{background:transparent;color:{COLORS['text_secondary']};"
            f"border:1px solid {COLORS['border']};border-radius:6px;}}"
            f"QPushButton:hover{{background:{COLORS['card_hover']};}}"
        )
        head.addWidget(toggle)
        name = ElidedLabel("")
        name.setFont(font(10, "bold"))
        name.setStyleSheet(
            f"QLabel{{color:{COLORS['text']};background:transparent;border:none;}}"
            f"QLabel:disabled{{color:{_muted()};}}"
        )
        head.addWidget(name, 1)
        status = QLabel("")
        status.setFont(font(9))
        status.setStyleSheet(_label_qss("text_secondary"))
        head.addWidget(status)
        add_btn = self._mk_btn(
            _tw("project.window_add_layer", "+ Layer"),
            lambda _c=False, k=key: self._add_layer_to_window(k),
            "primary", width=84, height=28, font_size=10,
        )
        head.addWidget(add_btn)
        rm = QPushButton("✕")
        rm.setFixedSize(28, 28)
        rm.setCursor(Qt.CursorShape.PointingHandCursor)
        rm.setToolTip(_tw("project.window_target_remove",
                          "Remove this window and its layers"))
        rm.setStyleSheet(
            f"QPushButton{{background:transparent;color:{COLORS['text_secondary']};"
            f"border:1px solid {COLORS['border']};border-radius:6px;}}"
            f"QPushButton:hover{{background:{COLORS['card_hover']};}}"
            f"QPushButton:disabled{{color:{_muted()};}}"
        )
        rm.clicked.connect(lambda _c=False, k=key: self._remove_window_target(k))
        head.addWidget(rm)
        v.addLayout(head)

        body = QWidget()
        body.setStyleSheet("background:transparent;")
        layers_layout = QVBoxLayout(body)
        layers_layout.setContentsMargins(0, 0, 0, 0)
        layers_layout.setSpacing(8)
        v.addWidget(body)

        def _toggle_body(_c=False, b=body, btn=toggle):
            show = not b.isVisible()
            b.setVisible(show)
            btn.setText("▾" if show else "▸")
        toggle.clicked.connect(_toggle_body)

        page_layout.insertWidget(page_layout.count() - 1, frame)
        group = {
            "frame": frame, "layout": layers_layout, "name": name,
            "status": status, "add_btn": add_btn,
            "body": body, "toggle": toggle,
        }
        self._window_groups[key] = group
        self._refresh_window_groups()
        return group

    def _window_group_state(self, key: str):
        used = self._window_layer_count(key)
        if not self.selected_car_for_skin:
            return (t("project.custom_layers_remaining", used=used, remaining=max(0, 3 - used)),
                    max(0, 3 - used))
        base = self._current_base_carid()
        if base in self._window_mesh_target_errors:
            return t("project.window_layers_check_failed",
                     error=self._window_mesh_target_errors[base]), 0
        if key and base not in self._window_mesh_target_cache:
            self._ensure_window_mesh_targets(base)
            return t("project.window_layers_checking"), 0
        material = self._window_target_material_name(base, key)
        if material is None:
            return t("project.window_target_missing_hint"), 0
        cap_key = (base, material)
        error = self._window_layer_capacity_errors.get(cap_key)
        if error:
            return t("project.window_layers_check_failed", error=error), 0
        capacity = self._window_layer_capacity_cache.get(cap_key)
        if capacity is None:
            self._request_window_layer_capacity(base, material)
            return t("project.window_layers_checking"), 0
        remaining = max(0, capacity - used)
        return t("project.custom_layers_remaining", used=used, remaining=remaining), remaining

    def _refresh_window_groups(self):
        base = self._current_base_carid() if self.selected_car_for_skin else ""
        for key, group in self._window_groups.items():
            group["name"].setText(self._window_target_label(base, key))
            text, remaining = self._window_group_state(key)
            group["status"].setText(text)
            group["add_btn"].setEnabled(remaining > 0)
            active = key == self._active_window_mesh_target
            border = COLORS["accent"] if active else COLORS["border"]
            group["frame"].setObjectName("winGroup")
            group["frame"].setStyleSheet(
                f"QFrame#winGroup{{background:transparent;"
                f"border:1px solid {border};border-radius:10px;}}"
                f"QFrame#winGroup:disabled{{border:1px solid {COLORS['border']};}}"
            )

    def _refresh_window_layer_cards(self):
        for card in self._custom_layer_cards:
            if card.get("apply_to_glass"):
                card["frame"].setVisible(True)
        self._refresh_window_groups()

    def _set_layer_target(self, apply_to_glass: bool):
        self._active_layer_target = bool(apply_to_glass)
        self._layer_target_body_btn.setChecked(not self._active_layer_target)
        self._layer_target_windows_btn.setChecked(self._active_layer_target)
        self._layers_container.setCurrentWidget(
            self._layer_pages[self._active_layer_target]
        )
        hint_key = (
            "project.window_layers_hint"
            if self._active_layer_target else "project.custom_layers_hint"
        )
        self._layers_hint.setText(t(hint_key))
        self._add_layer_btn.setVisible(not self._active_layer_target)
        self._layers_limit_lbl.setVisible(not self._active_layer_target)
        self._refresh_layers_limit_label()
        if self._active_layer_target and self.selected_car_for_skin:
            car_info = self.project_data["cars"].get(self.selected_car_for_skin, {})
            base_carid = car_info.get("base_carid", self.selected_car_for_skin)
            self._window_mesh_target_errors.pop(base_carid, None)
            self._ensure_window_mesh_targets(base_carid)
            self._refresh_window_target_selector(base_carid)

    def _queue_add_custom_layer(self, _checked: bool = False):
        QTimer.singleShot(0, self._add_custom_layer)
        QTimer.singleShot(500, self._finish_add_custom_layer)

    def _begin_add_custom_layer(self):
        self._layer_add_in_progress = True

    def _finish_add_custom_layer(self):
        self._layer_add_in_progress = False

    def _add_custom_layer(self, layer_data: Optional[Dict[str, Any]] = None):
        if layer_data is None and self._max_new_layers() <= 0:
            print("[DEBUG] _add_custom_layer: aborted — layer limit reached")
            self.show_notification(t("project.notification.layer_limit_reached"), "warning")
            return

        if layer_data is None:
            layer_data = self._new_custom_layer_defaults()
            layer_data["apply_to_glass"] = self._active_layer_target
            if self._active_layer_target:
                layer_data["glass_target"] = self._active_window_mesh_target
        else:
            layer_data = dict(layer_data)
            layer_data.setdefault("apply_to_glass", False)
            if layer_data["apply_to_glass"]:
                layer_data["glass_target"] = layer_data.get("glass_target", "") or ""
        card = self._build_layer_card(layer_data)
        self._custom_layer_cards.append(card)
        target = bool(card.get("apply_to_glass"))
        if target:
            card_key = card.get("glass_target", "") or ""
            if card_key not in self._added_window_targets:
                self._added_window_targets.append(card_key)
            if self._active_window_mesh_target is None:
                self._active_window_mesh_target = card_key
            self._ensure_window_group(card_key)["layout"].addWidget(card["frame"])
        else:
            layout = self._layer_layouts[target]
            layout.insertWidget(layout.count() - 1, card["frame"])
        self._refresh_window_layer_cards()
        self._renumber_layer_cards()
        self._refresh_layers_limit_label()
        print(f"[DEBUG] _add_custom_layer: added layer card #{len(self._custom_layer_cards)}")
        if card.get("apply_to_glass") and self.selected_car_for_skin:
            car_info = self.project_data["cars"].get(self.selected_car_for_skin, {})
            base_carid = car_info.get("base_carid", self.selected_car_for_skin)
            self._ensure_window_mesh_targets(base_carid)
            self._refresh_window_target_selector(base_carid)

    def _new_custom_layer_defaults(self) -> Dict[str, Any]:
        return {
            "is_colorable": False,
            "apply_to_glass": False,
            "diffuse_map_use_uv": True,
            "data_map_path": "", "color_map_path": "",
            "data_map_path_2": "", "color_map_path_2": "",
            "dds_path": "", "dds_path_2": "",
            "roughness_map_path": "", "roughness_map_path_2": "",
            "metallic_map_path": "", "metallic_map_path_2": "",
            "opacity_map_path": "", "opacity_map_path_2": "",
            "glass_inside_mode": "double_sided",
            "inside_dds_path": "", "inside_opacity_map_path": "",
            "inside_material_mode": "same",
            "inside_roughness_map_path": "", "inside_metallic_map_path": "",
            "inside_normal_map_path": "",
            "inside_factors_preset": "", "inside_factors_preset_source": "",
            "normal_map_path": "", "normal_map_path_2": "",
            "opacity_detail_map_path": "", "opacity_detail_map_path_2": "",
            "roughness_detail_map_path": "", "roughness_detail_map_path_2": "",
            "metallic_detail_map_path": "", "metallic_detail_map_path_2": "",
            "detail_scale": "",
            "detail_scale_2": "",
            "factors_preset": "",
            "factors_preset_source": "",
            "retroreflectivity": 0.0,
            "glowing": False,
            "emissive_dds_path": "", "emissive_dds_path_2": "",
            "metallic_factor": 0.0,
            "roughness_factor": 0.45,
            "clear_coat_factor": 0.4,
            "clear_coat_roughness_factor": 0.1,
        }

    def _remove_custom_layer(self, card: Dict[str, Any]):
        if card in self._custom_layer_cards:
            self._custom_layer_cards.remove(card)
        card["frame"].deleteLater()
        self._renumber_layer_cards()
        self._refresh_layers_limit_label()
        print(f"[DEBUG] _remove_custom_layer: removed layer card, {len(self._custom_layer_cards)} remaining")

    def _renumber_layer_cards(self):
        counts = {}
        for card in self._custom_layer_cards:
            target = bool(card.get("apply_to_glass"))
            group = (
                target,
                (card.get("glass_target", "") or "") if target else "",
            )
            counts[group] = counts.get(group, 0) + 1
            card["title_lbl"].setText(
                t("project.layer_n", n=counts[group])
            )

    def _clear_custom_layers_ui(self):
        print(f"[DEBUG] _clear_custom_layers_ui: clearing {len(self._custom_layer_cards)} layer card(s)")
        for card in self._custom_layer_cards:
            target = bool(card.get("apply_to_glass"))
            self._layer_layouts[target].removeWidget(card["frame"])
            card["frame"].deleteLater()
        self._custom_layer_cards.clear()
        self._active_window_mesh_target = None
        self._added_window_targets = []
        self._pending_first_layers.clear()
        for group in self._window_groups.values():
            group["frame"].hide()
            group["frame"].deleteLater()
        self._window_groups.clear()
        self._window_mesh_target_combo.blockSignals(True)
        self._window_mesh_target_combo.setCurrentIndex(0)
        self._window_mesh_target_combo.blockSignals(False)
        self._refresh_window_layer_cards()
        self._refresh_layers_limit_label()

    def _build_layer_card(self, layer_data: Dict[str, Any]) -> Dict[str, Any]:
        is_var = self._needs_double_layer()
        v_suffix = self._selected_variant_suffix()

        apply_to_glass = bool(layer_data.get("apply_to_glass", False))
        page = self._layer_pages[apply_to_glass]
        frame = QFrame(page)
        frame.setStyleSheet(
            f"QFrame{{background:{COLORS.get('sidebar_bg', COLORS['frame_bg'])};"
            f"border:1px solid {COLORS['border']};border-radius:10px;}}"
        )
        fc = QVBoxLayout(frame)
        fc.setContentsMargins(10, 10, 10, 10)
        fc.setSpacing(6)

        card: Dict[str, Any] = {
            "frame": frame,
            "is_var": is_var,
            "apply_to_glass": apply_to_glass,
        }
        if apply_to_glass:
            card["glass_target"] = layer_data.get("glass_target", "") or ""

        hdr_row = QHBoxLayout()
        title_lbl = QLabel(t("project.layer_n", n=len(self._custom_layer_cards) + 1))
        title_lbl.setFont(font(12, "bold"))
        title_lbl.setStyleSheet(
            f"QLabel{{color:{COLORS['accent']};background:transparent;border:none;}}"
            f"QLabel:disabled{{color:{_muted()};}}"
        )
        hdr_row.addWidget(title_lbl)
        hdr_row.addStretch()
        remove_btn = self._mk_btn(t("common.remove"), lambda: self._remove_custom_layer(card),
                                   "danger", width=80, height=28, font_size=10)
        hdr_row.addWidget(remove_btn)
        fc.addLayout(hdr_row)
        card["title_lbl"] = title_lbl

        clr_row = QHBoxLayout()
        clr_lbl = QLabel(t("project.colorable"))
        clr_lbl.setFont(font(10, "bold"))
        clr_lbl.setStyleSheet(_label_qss())
        clr_row.addWidget(clr_lbl)
        clr_toggle = ToggleSwitch()
        clr_toggle.setChecked(
            bool(layer_data.get("is_colorable", False)) and not apply_to_glass
        )
        clr_toggle.setEnabled(not apply_to_glass)
        clr_row.addWidget(clr_toggle)
        clr_row.addStretch()
        fc.addLayout(clr_row)
        card["colorable_toggle"] = clr_toggle

        uv_row = QHBoxLayout()
        uv_row.setSpacing(4)
        uv_lbl = QLabel(t("project.use_secondary_uv"))
        uv_lbl.setFont(font(10, "bold"))
        uv_lbl.setStyleSheet(_label_qss())
        uv_row.addWidget(uv_lbl)
        uv_info = QLabel("🛈")
        uv_info.setFont(font(13))
        uv_info.setStyleSheet(_label_qss("text_secondary"))
        uv_info.setToolTip(_wrapped_tooltip(t("project.use_secondary_uv_hint")))
        uv_info.setCursor(Qt.CursorShape.WhatsThisCursor)
        uv_row.addWidget(uv_info)
        uv_toggle = ToggleSwitch()
        uv_toggle.setChecked(bool(layer_data.get("diffuse_map_use_uv", True)))
        uv_toggle.setToolTip(_wrapped_tooltip(t("project.use_secondary_uv_hint")))
        uv_row.addWidget(uv_toggle)
        uv_row.addStretch()
        fc.addLayout(uv_row)
        card["diffuse_uv_toggle"] = uv_toggle

        opt_row = QHBoxLayout()

        glow_widget = QWidget(frame)
        glow_widget.setVisible(False)
        glow_widget.setStyleSheet("background:transparent;")
        glow_col = QVBoxLayout(glow_widget)
        glow_col.setContentsMargins(0, 0, 0, 0)
        glow_lbl = QLabel(t("project.glowing_skin"))
        glow_lbl.setFont(font(9))
        glow_lbl.setStyleSheet(_label_qss("text_secondary"))
        glow_col.addWidget(glow_lbl)
        glow_toggle = ToggleSwitch()
        glow_toggle.setChecked(bool(layer_data.get("glowing", False)))
        glow_col.addWidget(glow_toggle)
        opt_row.addWidget(glow_widget)

        opt_row.addStretch()
        fc.addLayout(opt_row)
        card.update(glow_toggle=glow_toggle)

        dds_widget = QWidget(frame); dds_widget.setStyleSheet("background:transparent;")
        dds_col = QVBoxLayout(dds_widget); dds_col.setContentsMargins(0, 0, 0, 0); dds_col.setSpacing(4)
        dds_lbl = self._mk_label(t("project.base_color_map_dds"), bold=True)
        dds_col.addWidget(dds_lbl)
        dds_entry = QLineEdit(); dds_entry.setPlaceholderText(t("common.nofile_selected"))
        dds_entry.setReadOnly(True); dds_entry.setFixedHeight(32); dds_entry.setFont(font(11))
        dds_entry.setStyleSheet(self._entry_style())
        dds_row = QHBoxLayout(); dds_row.addWidget(dds_entry)
        dds_browse = self._mk_btn(t("common.browse"),
                                   lambda: self._browse_layer_file(card, "dds_path", dds_entry, "dds"),
                                   "primary", width=90, height=32, font_size=10)
        dds_row.addWidget(dds_browse)
        dds_row.addWidget(self._mk_clear_btn(card, "dds_path", dds_entry))
        dds_col.addLayout(dds_row)

        dds_widget_2 = QWidget(frame); dds_widget_2.setStyleSheet("background:transparent;")
        dds_widget_2.setVisible(is_var)
        dds2_col = QVBoxLayout(dds_widget_2); dds2_col.setContentsMargins(0, 4, 0, 0); dds2_col.setSpacing(4)
        dds2_lbl = QLabel(t("project.variant_body_named", variant=self._selected_variant_label()) if is_var else "")
        dds2_lbl.setFont(font(10, "bold"))
        dds2_lbl.setStyleSheet(f"color:{COLORS['accent']};background:transparent;border:none;")
        dds2_col.addWidget(dds2_lbl)
        dds_entry_2 = QLineEdit(); dds_entry_2.setPlaceholderText(t("common.nofile_selected"))
        dds_entry_2.setReadOnly(True); dds_entry_2.setFixedHeight(32); dds_entry_2.setFont(font(11))
        dds_entry_2.setStyleSheet(self._entry_style())
        dds_row_2 = QHBoxLayout(); dds_row_2.addWidget(dds_entry_2)
        dds_browse_2 = self._mk_btn(t("common.browse"),
                                     lambda: self._browse_layer_file(card, "dds_path_2", dds_entry_2, "dds"),
                                     "primary", width=90, height=32, font_size=10)
        dds_row_2.addWidget(dds_browse_2)
        dds_row_2.addWidget(self._mk_clear_btn(card, "dds_path_2", dds_entry_2))
        dds2_col.addLayout(dds_row_2)
        dds_col.addWidget(dds_widget_2)

        rm_lbl = self._mk_label(t("project.roughness_map"), bold=True)
        dds_col.addWidget(rm_lbl)
        rm_entry = QLineEdit(); rm_entry.setPlaceholderText(t("common.nofile_selected"))
        rm_entry.setReadOnly(True); rm_entry.setFixedHeight(32); rm_entry.setFont(font(11))
        rm_entry.setStyleSheet(self._entry_style())
        rm_row = QHBoxLayout(); rm_row.addWidget(rm_entry)
        rm_browse = self._mk_btn(t("common.browse"),
                                  lambda: self._browse_layer_file(card, "roughness_map_path", rm_entry, "png"),
                                  "primary", width=90, height=32, font_size=10)
        rm_row.addWidget(rm_browse)
        rm_row.addWidget(self._mk_clear_btn(card, "roughness_map_path", rm_entry))
        dds_col.addLayout(rm_row)

        rm_widget_2 = QWidget(frame); rm_widget_2.setStyleSheet("background:transparent;")
        rm_widget_2.setVisible(is_var)
        rm2_col = QVBoxLayout(rm_widget_2); rm2_col.setContentsMargins(0, 4, 0, 0); rm2_col.setSpacing(4)
        rm2_entry = QLineEdit(); rm2_entry.setPlaceholderText(
            t("project.variant_body_named", variant=self._selected_variant_label()) if is_var else t("common.nofile_selected")
        )
        rm2_entry.setReadOnly(True); rm2_entry.setFixedHeight(32); rm2_entry.setFont(font(11))
        rm2_entry.setStyleSheet(self._entry_style())
        rm2_row = QHBoxLayout(); rm2_row.addWidget(rm2_entry)
        rm2_browse = self._mk_btn(t("common.browse"),
                                   lambda: self._browse_layer_file(card, "roughness_map_path_2", rm2_entry, "png"),
                                   "primary", width=90, height=32, font_size=10)
        rm2_row.addWidget(rm2_browse)
        rm2_row.addWidget(self._mk_clear_btn(card, "roughness_map_path_2", rm2_entry))
        rm2_col.addLayout(rm2_row)
        dds_col.addWidget(rm_widget_2)

        mm_lbl = self._mk_label(t("project.metallic_map"), bold=True)
        dds_col.addWidget(mm_lbl)
        mm_entry = QLineEdit(); mm_entry.setPlaceholderText(t("common.nofile_selected"))
        mm_entry.setReadOnly(True); mm_entry.setFixedHeight(32); mm_entry.setFont(font(11))
        mm_entry.setStyleSheet(self._entry_style())
        mm_row = QHBoxLayout(); mm_row.addWidget(mm_entry)
        mm_browse = self._mk_btn(t("common.browse"),
                                  lambda: self._browse_layer_file(card, "metallic_map_path", mm_entry, "png"),
                                  "primary", width=90, height=32, font_size=10)
        mm_row.addWidget(mm_browse)
        mm_row.addWidget(self._mk_clear_btn(card, "metallic_map_path", mm_entry))
        dds_col.addLayout(mm_row)

        mm_widget_2 = QWidget(frame); mm_widget_2.setStyleSheet("background:transparent;")
        mm_widget_2.setVisible(is_var)
        mm2_col = QVBoxLayout(mm_widget_2); mm2_col.setContentsMargins(0, 4, 0, 0); mm2_col.setSpacing(4)
        mm2_entry = QLineEdit(); mm2_entry.setPlaceholderText(
            t("project.variant_body_named", variant=self._selected_variant_label()) if is_var else t("common.nofile_selected")
        )
        mm2_entry.setReadOnly(True); mm2_entry.setFixedHeight(32); mm2_entry.setFont(font(11))
        mm2_entry.setStyleSheet(self._entry_style())
        mm2_row = QHBoxLayout(); mm2_row.addWidget(mm2_entry)
        mm2_browse = self._mk_btn(t("common.browse"),
                                   lambda: self._browse_layer_file(card, "metallic_map_path_2", mm2_entry, "png"),
                                   "primary", width=90, height=32, font_size=10)
        mm2_row.addWidget(mm2_browse)
        mm2_row.addWidget(self._mk_clear_btn(card, "metallic_map_path_2", mm2_entry))
        mm2_col.addLayout(mm2_row)
        dds_col.addWidget(mm_widget_2)

        fc.addWidget(dds_widget)
        card.update(dds_entry=dds_entry, dds_entry_2=dds_entry_2, dds_widget=dds_widget, dds_widget_2=dds_widget_2)
        card["dds_lbl"] = dds_lbl
        card.update(
            rm_entry=rm_entry, rm_entry_2=rm2_entry, rm_widget_2=rm_widget_2,
            mm_entry=mm_entry, mm_entry_2=mm2_entry, mm_widget_2=mm_widget_2,
        )

        clr_widget = QWidget(frame); clr_widget.setStyleSheet("background:transparent;")
        clrw_col = QVBoxLayout(clr_widget); clrw_col.setContentsMargins(0, 0, 0, 0); clrw_col.setSpacing(4)

        dm_lbl = self._mk_label(t("project.base_Color_Map"), bold=True)
        clrw_col.addWidget(dm_lbl)
        dm_entry = QLineEdit(); dm_entry.setPlaceholderText(t("common.nofile_selected"))
        dm_entry.setReadOnly(True); dm_entry.setFixedHeight(32); dm_entry.setFont(font(11))
        dm_entry.setStyleSheet(self._entry_style())
        dm_row = QHBoxLayout(); dm_row.addWidget(dm_entry)
        dm_browse = self._mk_btn(t("common.browse"),
                                  lambda: self._browse_layer_file(card, "data_map_path", dm_entry, "png"),
                                  "primary", width=90, height=32, font_size=10)
        dm_row.addWidget(dm_browse)
        dm_row.addWidget(self._mk_clear_btn(card, "data_map_path", dm_entry))
        clrw_col.addLayout(dm_row)

        pm_lbl = self._mk_label(t("project.color_Palette_Map"), bold=True)
        clrw_col.addWidget(pm_lbl)
        pm_entry = QLineEdit(); pm_entry.setPlaceholderText(t("common.nofile_selected"))
        pm_entry.setReadOnly(True); pm_entry.setFixedHeight(32); pm_entry.setFont(font(11))
        pm_entry.setStyleSheet(self._entry_style())
        pm_row = QHBoxLayout(); pm_row.addWidget(pm_entry)
        pm_browse = self._mk_btn(t("common.browse"),
                                  lambda: self._browse_layer_file(card, "color_map_path", pm_entry, "png"),
                                  "primary", width=90, height=32, font_size=10)
        pm_row.addWidget(pm_browse)
        pm_row.addWidget(self._mk_clear_btn(card, "color_map_path", pm_entry))
        clrw_col.addLayout(pm_row)

        rm_clr_lbl = self._mk_label(t("project.roughness_map"), bold=True)
        clrw_col.addWidget(rm_clr_lbl)
        rm_clr_entry = QLineEdit(); rm_clr_entry.setPlaceholderText(t("common.nofile_selected"))
        rm_clr_entry.setReadOnly(True); rm_clr_entry.setFixedHeight(32); rm_clr_entry.setFont(font(11))
        rm_clr_entry.setStyleSheet(self._entry_style())
        rm_clr_row = QHBoxLayout(); rm_clr_row.addWidget(rm_clr_entry)
        rm_clr_browse = self._mk_btn(t("common.browse"),
                                      lambda: self._browse_layer_file(card, "roughness_map_path_clr", rm_clr_entry, "png"),
                                      "primary", width=90, height=32, font_size=10)
        rm_clr_row.addWidget(rm_clr_browse)
        rm_clr_row.addWidget(self._mk_clear_btn(card, "roughness_map_path_clr", rm_clr_entry))
        clrw_col.addLayout(rm_clr_row)

        mm_clr_lbl = self._mk_label(t("project.metallic_map"), bold=True)
        clrw_col.addWidget(mm_clr_lbl)
        mm_clr_entry = QLineEdit(); mm_clr_entry.setPlaceholderText(t("common.nofile_selected"))
        mm_clr_entry.setReadOnly(True); mm_clr_entry.setFixedHeight(32); mm_clr_entry.setFont(font(11))
        mm_clr_entry.setStyleSheet(self._entry_style())
        mm_clr_row = QHBoxLayout(); mm_clr_row.addWidget(mm_clr_entry)
        mm_clr_browse = self._mk_btn(t("common.browse"),
                                      lambda: self._browse_layer_file(card, "metallic_map_path_clr", mm_clr_entry, "png"),
                                      "primary", width=90, height=32, font_size=10)
        mm_clr_row.addWidget(mm_clr_browse)
        mm_clr_row.addWidget(self._mk_clear_btn(card, "metallic_map_path_clr", mm_clr_entry))
        clrw_col.addLayout(mm_clr_row)

        clr_widget_2 = QWidget(frame); clr_widget_2.setStyleSheet("background:transparent;")
        clr_widget_2.setVisible(is_var)
        clr2_col = QVBoxLayout(clr_widget_2); clr2_col.setContentsMargins(0, 6, 0, 0); clr2_col.setSpacing(4)
        clr2_lbl = QLabel(t("project.variant_body_named", variant=self._selected_variant_label()) if is_var else "")
        clr2_lbl.setFont(font(10, "bold"))
        clr2_lbl.setStyleSheet(f"color:{COLORS['accent']};background:transparent;border:none;")
        clr2_col.addWidget(clr2_lbl)

        dm2_entry = QLineEdit(); dm2_entry.setPlaceholderText(t("common.nofile_selected"))
        dm2_entry.setReadOnly(True); dm2_entry.setFixedHeight(32); dm2_entry.setFont(font(11))
        dm2_entry.setStyleSheet(self._entry_style())
        dm2_row = QHBoxLayout(); dm2_row.addWidget(dm2_entry)
        dm2_browse = self._mk_btn(t("common.browse"),
                                   lambda: self._browse_layer_file(card, "data_map_path_2", dm2_entry, "png"),
                                   "primary", width=90, height=32, font_size=10)
        dm2_row.addWidget(dm2_browse)
        dm2_row.addWidget(self._mk_clear_btn(card, "data_map_path_2", dm2_entry))
        clr2_col.addLayout(dm2_row)

        pm2_entry = QLineEdit(); pm2_entry.setPlaceholderText(t("common.nofile_selected"))
        pm2_entry.setReadOnly(True); pm2_entry.setFixedHeight(32); pm2_entry.setFont(font(11))
        pm2_entry.setStyleSheet(self._entry_style())
        pm2_row = QHBoxLayout(); pm2_row.addWidget(pm2_entry)
        pm2_browse = self._mk_btn(t("common.browse"),
                                   lambda: self._browse_layer_file(card, "color_map_path_2", pm2_entry, "png"),
                                   "primary", width=90, height=32, font_size=10)
        pm2_row.addWidget(pm2_browse)
        pm2_row.addWidget(self._mk_clear_btn(card, "color_map_path_2", pm2_entry))
        clr2_col.addLayout(pm2_row)

        rm2_clr_entry = QLineEdit(); rm2_clr_entry.setPlaceholderText(t("common.nofile_selected"))
        rm2_clr_entry.setReadOnly(True); rm2_clr_entry.setFixedHeight(32); rm2_clr_entry.setFont(font(11))
        rm2_clr_entry.setStyleSheet(self._entry_style())
        rm2_clr_row = QHBoxLayout(); rm2_clr_row.addWidget(rm2_clr_entry)
        rm2_clr_browse = self._mk_btn(t("common.browse"),
                                       lambda: self._browse_layer_file(card, "roughness_map_path_clr_2", rm2_clr_entry, "png"),
                                       "primary", width=90, height=32, font_size=10)
        rm2_clr_row.addWidget(rm2_clr_browse)
        rm2_clr_row.addWidget(self._mk_clear_btn(card, "roughness_map_path_clr_2", rm2_clr_entry))
        clr2_col.addLayout(rm2_clr_row)

        mm2_clr_entry = QLineEdit(); mm2_clr_entry.setPlaceholderText(t("common.nofile_selected"))
        mm2_clr_entry.setReadOnly(True); mm2_clr_entry.setFixedHeight(32); mm2_clr_entry.setFont(font(11))
        mm2_clr_entry.setStyleSheet(self._entry_style())
        mm2_clr_row = QHBoxLayout(); mm2_clr_row.addWidget(mm2_clr_entry)
        mm2_clr_browse = self._mk_btn(t("common.browse"),
                                       lambda: self._browse_layer_file(card, "metallic_map_path_clr_2", mm2_clr_entry, "png"),
                                       "primary", width=90, height=32, font_size=10)
        mm2_clr_row.addWidget(mm2_clr_browse)
        mm2_clr_row.addWidget(self._mk_clear_btn(card, "metallic_map_path_clr_2", mm2_clr_entry))
        clr2_col.addLayout(mm2_clr_row)

        clrw_col.addWidget(clr_widget_2)
        fc.addWidget(clr_widget)
        card.update(
            dm_entry=dm_entry, pm_entry=pm_entry, dm_entry_2=dm2_entry, pm_entry_2=pm2_entry,
            rm_clr_entry=rm_clr_entry, mm_clr_entry=mm_clr_entry,
            rm_clr_entry_2=rm2_clr_entry, mm_clr_entry_2=mm2_clr_entry,
            clr_widget=clr_widget, clr_widget_2=clr_widget_2,
        )

        clr_toggle.stateChanged.connect(lambda: self._toggle_layer_colorable(card))

        op_lbl = self._mk_label(t("project.opacity_map"), bold=True)
        fc.addWidget(op_lbl)
        op_entry = QLineEdit(); op_entry.setPlaceholderText(t("common.nofile_selected"))
        op_entry.setReadOnly(True); op_entry.setFixedHeight(32); op_entry.setFont(font(11))
        op_entry.setStyleSheet(self._entry_style())
        op_row = QHBoxLayout(); op_row.addWidget(op_entry)
        op_browse = self._mk_btn(t("common.browse"),
                                  lambda: self._browse_layer_file(card, "opacity_map_path", op_entry, "png"),
                                  "primary", width=90, height=32, font_size=10)
        op_row.addWidget(op_browse)
        op_row.addWidget(self._mk_clear_btn(card, "opacity_map_path", op_entry))
        fc.addLayout(op_row)
        card["op_entry"] = op_entry

        op_widget_2 = QWidget(frame); op_widget_2.setStyleSheet("background:transparent;")
        op_widget_2.setVisible(is_var)
        op2_col = QVBoxLayout(op_widget_2); op2_col.setContentsMargins(0, 4, 0, 0); op2_col.setSpacing(4)
        op2_entry = QLineEdit(); op2_entry.setPlaceholderText(
            t("project.variant_body_named", variant=self._selected_variant_label()) if is_var else t("common.nofile_selected")
        )
        op2_entry.setReadOnly(True); op2_entry.setFixedHeight(32); op2_entry.setFont(font(11))
        op2_entry.setStyleSheet(self._entry_style())
        op2_row = QHBoxLayout(); op2_row.addWidget(op2_entry)
        op2_browse = self._mk_btn(t("common.browse"),
                                   lambda: self._browse_layer_file(card, "opacity_map_path_2", op2_entry, "png"),
                                   "primary", width=90, height=32, font_size=10)
        op2_row.addWidget(op2_browse)
        op2_row.addWidget(self._mk_clear_btn(card, "opacity_map_path_2", op2_entry))
        op2_col.addLayout(op2_row)
        fc.addWidget(op_widget_2)
        card.update(op_entry_2=op2_entry, op_widget_2=op_widget_2)

        inside_box = QWidget(frame); inside_box.setStyleSheet("background:transparent;")
        inside_box.setVisible(apply_to_glass)
        ib_col = QVBoxLayout(inside_box); ib_col.setContentsMargins(0, 4, 0, 0); ib_col.setSpacing(4)
        ib_col.addWidget(self._mk_label("Inside of the window", bold=True))
        inside_combo = NoWheelComboBox()
        inside_combo.setFixedHeight(32)
        inside_combo.setFont(font(10))
        inside_combo.setStyleSheet(f"""
            QComboBox {{
                background:{COLORS['frame_bg']};
                color:{COLORS['text']};
                border:1px solid {COLORS['border']};
                border-radius:5px;
                padding:3px 8px;
            }}
            QComboBox:disabled {{ color:{_muted()}; }}
            QComboBox::drop-down {{ border:none; }}
        """)
        inside_combo.addItem("Double-sided (same artwork, mirrored from inside)", "double_sided")
        inside_combo.addItem("Custom inside artwork (provide files)", "custom")
        inside_mode = layer_data.get("glass_inside_mode") or "double_sided"
        inside_combo.setCurrentIndex(max(inside_combo.findData(inside_mode), 0))
        card["glass_inside_mode"] = inside_combo.currentData()
        ib_col.addWidget(inside_combo)

        inside_files = QWidget(inside_box)
        inside_files.setObjectName("insideTree")
        inside_files.setAttribute(Qt.WA_StyledBackground, True)
        inside_files.setStyleSheet(
            f"#insideTree{{background:transparent;border:none;"
            f"border-left:2px solid {COLORS['border']};}}"
        )
        if_col = QVBoxLayout(inside_files); if_col.setContentsMargins(14, 2, 0, 0); if_col.setSpacing(4)
        if_col.addWidget(self._mk_label("Inside color map (DDS)", bold=True))
        in_dds_entry = QLineEdit(); in_dds_entry.setPlaceholderText(t("common.nofile_selected"))
        in_dds_entry.setReadOnly(True); in_dds_entry.setFixedHeight(32); in_dds_entry.setFont(font(11))
        in_dds_entry.setStyleSheet(self._entry_style())
        in_dds_row = QHBoxLayout(); in_dds_row.addWidget(in_dds_entry)
        in_dds_row.addWidget(self._mk_btn(
            t("common.browse"),
            lambda: self._browse_layer_file(card, "inside_dds_path", in_dds_entry, "dds"),
            "primary", width=90, height=32, font_size=10))
        in_dds_row.addWidget(self._mk_clear_btn(card, "inside_dds_path", in_dds_entry))
        if_col.addLayout(in_dds_row)
        if_col.addWidget(self._mk_label("Inside opacity map", bold=True))
        in_op_entry = QLineEdit(); in_op_entry.setPlaceholderText(t("common.nofile_selected"))
        in_op_entry.setReadOnly(True); in_op_entry.setFixedHeight(32); in_op_entry.setFont(font(11))
        in_op_entry.setStyleSheet(self._entry_style())
        in_op_row = QHBoxLayout(); in_op_row.addWidget(in_op_entry)
        in_op_row.addWidget(self._mk_btn(
            t("common.browse"),
            lambda: self._browse_layer_file(card, "inside_opacity_map_path", in_op_entry, "png"),
            "primary", width=90, height=32, font_size=10))
        in_op_row.addWidget(self._mk_clear_btn(card, "inside_opacity_map_path", in_op_entry))
        if_col.addLayout(in_op_row)

        if_col.addWidget(self._mk_label("Inside material values", bold=True))
        in_mat_combo = NoWheelComboBox()
        in_mat_combo.setFixedHeight(32)
        in_mat_combo.setFont(font(10))
        in_mat_combo.setStyleSheet(inside_combo.styleSheet())
        in_mat_combo.addItem("Same as outside", "same")
        in_mat_combo.addItem("Independent of outside", "independent")
        in_mat_combo.setCurrentIndex(
            max(in_mat_combo.findData(layer_data.get("inside_material_mode") or "same"), 0)
        )
        card["inside_material_mode"] = in_mat_combo.currentData()
        if_col.addWidget(in_mat_combo)

        in_indep = QWidget(inside_files)
        in_indep.setObjectName("insideIndepTree")
        in_indep.setAttribute(Qt.WA_StyledBackground, True)
        in_indep.setStyleSheet(
            f"#insideIndepTree{{background:transparent;border:none;"
            f"border-left:2px solid {COLORS['border']};}}"
        )
        ii_col = QVBoxLayout(in_indep); ii_col.setContentsMargins(14, 2, 0, 0); ii_col.setSpacing(4)
        for _label, _key, _attr in (
            ("Inside roughness map", "inside_roughness_map_path", "inside_rm_entry"),
            ("Inside metallic map",  "inside_metallic_map_path",  "inside_mm_entry"),
            ("Inside normal map",    "inside_normal_map_path",    "inside_nm_entry"),
        ):
            ii_col.addWidget(self._mk_label(_label, bold=True))
            _entry = QLineEdit(); _entry.setPlaceholderText(t("common.nofile_selected"))
            _entry.setReadOnly(True); _entry.setFixedHeight(32); _entry.setFont(font(11))
            _entry.setStyleSheet(self._entry_style())
            _row = QHBoxLayout(); _row.addWidget(_entry)
            _row.addWidget(self._mk_btn(
                t("common.browse"),
                lambda _k=_key, _e=_entry: self._browse_layer_file(card, _k, _e, "png"),
                "primary", width=90, height=32, font_size=10))
            _row.addWidget(self._mk_clear_btn(card, _key, _entry))
            ii_col.addLayout(_row)
            card[_attr] = _entry
        ii_col.addWidget(self._mk_label("Inside layer factors", bold=True))
        in_factors_row = QHBoxLayout()
        inside_factor_entries: Dict[str, QLineEdit] = {}
        _stored_inside = layer_data.get("inside_factors") or {}
        for _key, _label_key, _default in [
            ("metallic_factor",             "project.metallic_factor",              0.0),
            ("roughness_factor",            "project.roughness_factor",             0.45),
            ("clear_coat_factor",           "project.clear_coat_factor",            0.4),
            ("clear_coat_roughness_factor", "project.clear_coat_roughness_factor",  0.1),
            ("retroreflectivity",           "project.retroreflectivity",            0.0),
        ]:
            _col = QVBoxLayout()
            _lbl = QLabel(t(_label_key)); _lbl.setFont(font(9))
            _lbl.setStyleSheet(_label_qss("text_secondary"))
            _col.addWidget(_lbl)
            _fe = QLineEdit(str(_stored_inside.get(_key, layer_data.get(_key, _default))))
            _fe.setFixedHeight(30); _fe.setFont(font(11)); _fe.setStyleSheet(self._entry_style())
            _col.addWidget(_fe)
            in_factors_row.addLayout(_col)
            inside_factor_entries[_key] = _fe

        def _get_inside_factor_values(entries=inside_factor_entries) -> Dict[str, Any]:
            out = {}
            for k, e in entries.items():
                txt = e.text().strip()
                try:
                    out[k] = float(txt) if "." in txt else int(txt)
                except ValueError as _exc:
                    print(f"[WARNING] _get_inside_factor_values: {type(_exc).__name__}: {_exc}")
                    out[k] = txt
            return out

        def _apply_inside_factor_values(values: Dict[str, Any], entries=inside_factor_entries):
            for k, v in values.items():
                if k in entries:
                    entries[k].setText(str(v))

        inside_preset_row = self._build_preset_row(
            _PRESET_KIND_LAYER_FACTORS, _get_inside_factor_values, _apply_inside_factor_values
        )
        card["inside_factors_preset_row"] = inside_preset_row
        for _fe in inside_factor_entries.values():
            _fe.textEdited.connect(lambda _t, r=inside_preset_row: r.forget_preset_name())
        _stored_inside_preset = layer_data.get("inside_factors_preset", "")
        if isinstance(_stored_inside_preset, str) and _stored_inside_preset.strip():
            _stored_inside_source = layer_data.get("inside_factors_preset_source", "")
            inside_preset_row.set_preset_name(
                _stored_inside_preset,
                _stored_inside_source if isinstance(_stored_inside_source, str) else "",
            )
        ii_col.addWidget(inside_preset_row)
        ii_col.addLayout(in_factors_row)
        card["inside_factor_entries"] = inside_factor_entries
        in_indep.setVisible(card["inside_material_mode"] == "independent")
        if_col.addWidget(in_indep)

        def _on_inside_material(_i=0, c=card, combo=in_mat_combo, box=in_indep):
            c["inside_material_mode"] = combo.currentData()
            box.setVisible(c["inside_material_mode"] == "independent")
        in_mat_combo.currentIndexChanged.connect(_on_inside_material)
        card["inside_material_combo"] = in_mat_combo

        inside_files.setVisible(card["glass_inside_mode"] == "custom")
        ib_col.addWidget(inside_files)

        def _on_inside_mode(_i=0, c=card, combo=inside_combo, files=inside_files):
            c["glass_inside_mode"] = combo.currentData()
            files.setVisible(c["glass_inside_mode"] == "custom")
        inside_combo.currentIndexChanged.connect(_on_inside_mode)
        fc.addWidget(inside_box)
        card.update(inside_box=inside_box, inside_combo=inside_combo,
                    inside_dds_entry=in_dds_entry, inside_op_entry=in_op_entry)

        nm_lbl = self._mk_label(t("project.normal_map"), bold=True)
        fc.addWidget(nm_lbl)
        nm_entry = QLineEdit(); nm_entry.setPlaceholderText(t("common.nofile_selected"))
        nm_entry.setReadOnly(True); nm_entry.setFixedHeight(32); nm_entry.setFont(font(11))
        nm_entry.setStyleSheet(self._entry_style())
        nm_row = QHBoxLayout(); nm_row.addWidget(nm_entry)
        nm_browse = self._mk_btn(t("common.browse"),
                                  lambda: self._browse_layer_file(card, "normal_map_path", nm_entry, "png"),
                                  "primary", width=90, height=32, font_size=10)
        nm_row.addWidget(nm_browse)
        nm_row.addWidget(self._mk_clear_btn(card, "normal_map_path", nm_entry))
        fc.addLayout(nm_row)
        card["nm_entry"] = nm_entry

        nm_widget_2 = QWidget(frame); nm_widget_2.setStyleSheet("background:transparent;")
        nm_widget_2.setVisible(is_var)
        nm2_col = QVBoxLayout(nm_widget_2); nm2_col.setContentsMargins(0, 4, 0, 0); nm2_col.setSpacing(4)
        nm2_entry = QLineEdit(); nm2_entry.setPlaceholderText(
            t("project.variant_body_named", variant=self._selected_variant_label()) if is_var else t("common.nofile_selected")
        )
        nm2_entry.setReadOnly(True); nm2_entry.setFixedHeight(32); nm2_entry.setFont(font(11))
        nm2_entry.setStyleSheet(self._entry_style())
        nm2_row = QHBoxLayout(); nm2_row.addWidget(nm2_entry)
        nm2_browse = self._mk_btn(t("common.browse"),
                                   lambda: self._browse_layer_file(card, "normal_map_path_2", nm2_entry, "png"),
                                   "primary", width=90, height=32, font_size=10)
        nm2_row.addWidget(nm2_browse)
        nm2_row.addWidget(self._mk_clear_btn(card, "normal_map_path_2", nm2_entry))
        nm2_col.addLayout(nm2_row)
        fc.addWidget(nm_widget_2)
        card.update(nm_entry_2=nm2_entry, nm_widget_2=nm_widget_2)

        def _add_detail_row(label_key, data_key, entry_attr, widget_attr_2,
                            entry_attr_2, data_key_2):
            lbl = self._mk_label(t(label_key), bold=True)
            fc.addWidget(lbl)
            entry = QLineEdit(); entry.setPlaceholderText(t("common.nofile_selected"))
            entry.setReadOnly(True); entry.setFixedHeight(32); entry.setFont(font(11))
            entry.setStyleSheet(self._entry_style())
            row = QHBoxLayout(); row.addWidget(entry)
            browse = self._mk_btn(t("common.browse"),
                                   lambda: self._browse_layer_file(card, data_key, entry, "dds_png"),
                                   "primary", width=90, height=32, font_size=10)
            row.addWidget(browse)
            row.addWidget(self._mk_clear_btn(card, data_key, entry))
            fc.addLayout(row)

            widget_2 = QWidget(frame); widget_2.setStyleSheet("background:transparent;")
            widget_2.setVisible(is_var)
            col_2 = QVBoxLayout(widget_2); col_2.setContentsMargins(0, 4, 0, 0); col_2.setSpacing(4)
            entry_2 = QLineEdit(); entry_2.setPlaceholderText(
                t("project.variant_body_named", variant=self._selected_variant_label()) if is_var else t("common.nofile_selected")
            )
            entry_2.setReadOnly(True); entry_2.setFixedHeight(32); entry_2.setFont(font(11))
            entry_2.setStyleSheet(self._entry_style())
            row_2 = QHBoxLayout(); row_2.addWidget(entry_2)
            browse_2 = self._mk_btn(t("common.browse"),
                                     lambda: self._browse_layer_file(card, data_key_2, entry_2, "dds_png"),
                                     "primary", width=90, height=32, font_size=10)
            row_2.addWidget(browse_2)
            row_2.addWidget(self._mk_clear_btn(card, data_key_2, entry_2))
            col_2.addLayout(row_2)
            fc.addWidget(widget_2)
            card[entry_attr] = entry
            card[entry_attr_2] = entry_2
            card[widget_attr_2] = widget_2

        _add_detail_row("project.opacity_detail_map", "opacity_detail_map_path",
                        "odm_entry", "odm_widget_2", "odm_entry_2", "opacity_detail_map_path_2")
        _add_detail_row("project.roughness_detail_map", "roughness_detail_map_path",
                        "rdm_entry", "rdm_widget_2", "rdm_entry_2", "roughness_detail_map_path_2")
        _add_detail_row("project.metallic_detail_map", "metallic_detail_map_path",
                        "mdm_entry", "mdm_widget_2", "mdm_entry_2", "metallic_detail_map_path_2")

        ds_col = QVBoxLayout()
        ds_lbl = QLabel(t("project.detail_scale"))
        ds_lbl.setFont(font(9))
        ds_lbl.setStyleSheet(_label_qss("text_secondary"))
        ds_col.addWidget(ds_lbl)
        ds_entry = QLineEdit(str(layer_data.get("detail_scale", "") or ""))
        ds_entry.setPlaceholderText(t("project.detail_scale_placeholder"))
        ds_entry.setToolTip(t("project.detail_scale_hint"))
        ds_entry.setFixedHeight(30)
        ds_entry.setFont(font(11))
        ds_entry.setStyleSheet(self._entry_style())
        ds_col.addWidget(ds_entry)
        fc.addLayout(ds_col)
        card["ds_entry"] = ds_entry

        ds_widget_2 = QWidget(frame); ds_widget_2.setStyleSheet("background:transparent;")
        ds_widget_2.setVisible(is_var)
        ds_col_2 = QVBoxLayout(ds_widget_2); ds_col_2.setContentsMargins(0, 4, 0, 0); ds_col_2.setSpacing(4)
        try:
            ds_lbl_2_text = t("project.detail_scale_variant_named", variant=self._selected_variant_label())
            if ds_lbl_2_text == "project.detail_scale_variant_named":
                raise KeyError
        except Exception:
            ds_lbl_2_text = f'{t("project.detail_scale")} ({self._selected_variant_label()})' if is_var else t("project.detail_scale")
        ds_lbl_2 = QLabel(ds_lbl_2_text)
        ds_lbl_2.setFont(font(9))
        ds_lbl_2.setStyleSheet(_label_qss("text_secondary"))
        ds_col_2.addWidget(ds_lbl_2)
        ds_entry_2 = QLineEdit(str(layer_data.get("detail_scale_2", "") or ""))
        ds_entry_2.setPlaceholderText(t("project.detail_scale_placeholder"))
        ds_entry_2.setToolTip(t("project.detail_scale_hint"))
        ds_entry_2.setFixedHeight(30)
        ds_entry_2.setFont(font(11))
        ds_entry_2.setStyleSheet(self._entry_style())
        ds_col_2.addWidget(ds_entry_2)
        fc.addWidget(ds_widget_2)
        card["ds_entry_2"] = ds_entry_2
        card["ds_widget_2"] = ds_widget_2

        fc.addSpacing(10)
        factors_lbl = self._mk_label(t("project.layer_factors"), bold=True)

        factors_grid = QHBoxLayout()
        factor_entries: Dict[str, QLineEdit] = {}
        for key, label_key, default in [
            ("metallic_factor",             "project.metallic_factor",              0.0),
            ("roughness_factor",            "project.roughness_factor",             0.45),
            ("clear_coat_factor",           "project.clear_coat_factor",            0.4),
            ("clear_coat_roughness_factor", "project.clear_coat_roughness_factor",  0.1),
            ("retroreflectivity",           "project.retroreflectivity",            0.0),
        ]:
            fcol = QVBoxLayout()
            flbl = QLabel(t(label_key))
            flbl.setFont(font(9))
            flbl.setStyleSheet(_label_qss("text_secondary"))
            fcol.addWidget(flbl)
            fentry = QLineEdit(str(layer_data.get(key, default)))
            fentry.setFixedHeight(30)
            fentry.setFont(font(11))
            fentry.setStyleSheet(self._entry_style())
            fcol.addWidget(fentry)
            factors_grid.addLayout(fcol)
            factor_entries[key] = fentry
        card["factor_entries"] = factor_entries

        def _get_factor_values(entries=factor_entries) -> Dict[str, Any]:
            out = {}
            for k, e in entries.items():
                txt = e.text().strip()
                try:
                    out[k] = float(txt) if "." in txt else int(txt)
                except ValueError as _exc:
                    print(f"[WARNING] _get_factor_values: {type(_exc).__name__}: {_exc}")
                    out[k] = txt
            return out

        def _apply_factor_values(values: Dict[str, Any], entries=factor_entries):
            for k, v in values.items():
                if k in entries:
                    entries[k].setText(str(v))

        factors_preset_row = self._build_preset_row(
            _PRESET_KIND_LAYER_FACTORS, _get_factor_values, _apply_factor_values
        )
        card["factors_preset_row"] = factors_preset_row
        for _fe in factor_entries.values():
            _fe.textEdited.connect(lambda _t, r=factors_preset_row: r.forget_preset_name())
        fc.addWidget(factors_lbl)
        fc.addWidget(factors_preset_row)
        fc.addLayout(factors_grid)

        em_widget = QWidget(frame); em_widget.setStyleSheet("background:transparent;")
        em_widget.setVisible(bool(layer_data.get("glowing", False)))
        em_col = QVBoxLayout(em_widget); em_col.setContentsMargins(0, 4, 0, 0); em_col.setSpacing(4)
        em_lbl = self._mk_label(t("project.emissive_map"), bold=True)
        em_col.addWidget(em_lbl)
        em_entry = QLineEdit(); em_entry.setPlaceholderText(t("common.nofile_selected"))
        em_entry.setReadOnly(True); em_entry.setFixedHeight(32); em_entry.setFont(font(11))
        em_entry.setStyleSheet(self._entry_style())
        em_row = QHBoxLayout(); em_row.addWidget(em_entry)
        em_browse = self._mk_btn(t("common.browse"),
                                  lambda: self._browse_layer_file(card, "emissive_dds_path", em_entry, "dds"),
                                  "primary", width=90, height=32, font_size=10)
        em_row.addWidget(em_browse)
        em_row.addWidget(self._mk_clear_btn(card, "emissive_dds_path", em_entry))
        em_col.addLayout(em_row)

        em_widget_2 = QWidget(frame); em_widget_2.setStyleSheet("background:transparent;")
        em_widget_2.setVisible(is_var)
        em2_col = QVBoxLayout(em_widget_2); em2_col.setContentsMargins(0, 4, 0, 0); em2_col.setSpacing(4)
        em2_entry = QLineEdit(); em2_entry.setPlaceholderText(
            t("project.variant_body_named", variant=self._selected_variant_label()) if is_var else t("common.nofile_selected")
        )
        em2_entry.setReadOnly(True); em2_entry.setFixedHeight(32); em2_entry.setFont(font(11))
        em2_entry.setStyleSheet(self._entry_style())
        em2_row = QHBoxLayout(); em2_row.addWidget(em2_entry)
        em2_browse = self._mk_btn(t("common.browse"),
                                   lambda: self._browse_layer_file(card, "emissive_dds_path_2", em2_entry, "dds"),
                                   "primary", width=90, height=32, font_size=10)
        em2_row.addWidget(em2_browse)
        em2_row.addWidget(self._mk_clear_btn(card, "emissive_dds_path_2", em2_entry))
        em2_col.addLayout(em2_row)
        em_col.addWidget(em_widget_2)
        fc.addWidget(em_widget)
        card.update(em_entry=em_entry, em_entry_2=em2_entry, em_widget=em_widget, em_widget_2=em_widget_2)

        glow_toggle.stateChanged.connect(lambda: em_widget.setVisible(glow_toggle.isChecked()))

        self._load_layer_card_values(card, layer_data)
        self._toggle_layer_colorable(card)
        self._toggle_layer_target(card)

        return card

    def _toggle_layer_colorable(self, card: Dict[str, Any]):
        on = card["colorable_toggle"].isChecked()
        print(f"[DEBUG] _toggle_layer_colorable: layer card colorable={on}")
        card["colorable_toggle"].setEnabled(not card["apply_to_glass"])
        card["dds_widget"].setVisible(not on)
        card["clr_widget"].setVisible(on)

    def _toggle_layer_target(self, card: Dict[str, Any]):
        is_window = bool(card.get("apply_to_glass"))
        card["diffuse_uv_toggle"].setEnabled(not is_window)
        if is_window:
            card["diffuse_uv_toggle"].setChecked(False)
        card["dds_lbl"].setText(
            t("project.window_artwork_texture") if is_window
            else t("project.base_color_map_dds")
        )

    def _clear_layer_file(self, card: Dict[str, Any], data_key: str, entry: QLineEdit):
        if self._layer_add_in_progress:
            return
        print(f"[DEBUG] _clear_layer_file: cleared {data_key}")
        card[data_key] = ""
        entry.clear()

    def _mk_clear_btn(self, card: Dict[str, Any], data_key: str, entry: QLineEdit) -> QPushButton:
        return self._mk_btn("\u2715", lambda: self._clear_layer_file(card, data_key, entry),
                             "danger", width=32, height=32, font_size=10)

    def _browse_layer_file(self, card: Dict[str, Any], data_key: str,
                            entry: QLineEdit, kind: str):
        if self._layer_add_in_progress:
            print(f"[DEBUG] _browse_layer_file: ignored click during layer insertion ({data_key})")
            return
        if kind == "dds":
            filt = "DDS files (*.dds);;All files (*.*)"
        elif kind == "dds_png":
            filt = "Texture files (*.dds *.png);;DDS files (*.dds);;PNG files (*.png);;All files (*.*)"
        else:
            filt = "PNG files (*.png);;All files (*.*)"
        path, _ = QFileDialog.getOpenFileName(self, t("project.dialog_select_layer_file"), "", filt)
        if path:
            print(f"[DEBUG] _browse_layer_file: {data_key}={path!r}")
            card[data_key] = path
            entry.setText(os.path.basename(path))
        else:
            print(f"[DEBUG] _browse_layer_file: dialog cancelled for {data_key}")

    def _load_layer_card_values(self, card: Dict[str, Any], layer_data: Dict[str, Any]):
        applied = 0
        for key, entry_attr in [
            ("dds_path",             "dds_entry"),
            ("dds_path_2",           "dds_entry_2"),
            ("roughness_map_path",   "rm_entry"),
            ("roughness_map_path_2", "rm_entry_2"),
            ("metallic_map_path",    "mm_entry"),
            ("metallic_map_path_2",  "mm_entry_2"),
            ("data_map_path",        "dm_entry"),
            ("color_map_path",       "pm_entry"),
            ("data_map_path_2",      "dm_entry_2"),
            ("color_map_path_2",     "pm_entry_2"),
            ("roughness_map_path_clr",   "rm_clr_entry"),
            ("roughness_map_path_clr_2", "rm_clr_entry_2"),
            ("metallic_map_path_clr",    "mm_clr_entry"),
            ("metallic_map_path_clr_2",  "mm_clr_entry_2"),
            ("opacity_map_path",     "op_entry"),
            ("opacity_map_path_2",   "op_entry_2"),
            ("inside_dds_path",      "inside_dds_entry"),
            ("inside_opacity_map_path", "inside_op_entry"),
            ("inside_roughness_map_path", "inside_rm_entry"),
            ("inside_metallic_map_path",  "inside_mm_entry"),
            ("inside_normal_map_path",    "inside_nm_entry"),
            ("normal_map_path",      "nm_entry"),
            ("normal_map_path_2",    "nm_entry_2"),
            ("opacity_detail_map_path",     "odm_entry"),
            ("opacity_detail_map_path_2",   "odm_entry_2"),
            ("roughness_detail_map_path",   "rdm_entry"),
            ("roughness_detail_map_path_2", "rdm_entry_2"),
            ("metallic_detail_map_path",    "mdm_entry"),
            ("metallic_detail_map_path_2",  "mdm_entry_2"),
            ("emissive_dds_path",    "em_entry"),
            ("emissive_dds_path_2",  "em_entry_2"),
        ]:
            path = layer_data.get(key, "")
            card[key] = path
            if path:
                card[entry_attr].setText(os.path.basename(path))
                applied += 1

        for key, fentry in card["factor_entries"].items():
            if key in layer_data:
                fentry.setText(str(layer_data[key]))

        stored_preset = layer_data.get("factors_preset", "")
        if isinstance(stored_preset, str) and stored_preset.strip():
            stored_source = layer_data.get("factors_preset_source", "")
            card["factors_preset_row"].set_preset_name(
                stored_preset, stored_source if isinstance(stored_source, str) else ""
            )
            print(f"[DEBUG] _load_layer_card_values: restored factors preset "
                  f"{stored_source or '(legacy)'}/{stored_preset!r}")

        scale = layer_data.get("detail_scale", "")
        if isinstance(scale, (list, tuple)):
            scale = ", ".join(str(v) for v in scale)
        card["ds_entry"].setText(str(scale) if scale else "")

        scale_2 = layer_data.get("detail_scale_2", "")
        if isinstance(scale_2, (list, tuple)):
            scale_2 = ", ".join(str(v) for v in scale_2)
        if "ds_entry_2" in card:
            card["ds_entry_2"].setText(str(scale_2) if scale_2 else "")
        print(f"[DEBUG] _load_layer_card_values: applied {applied} file path(s) from stored layer data")

    def _collect_custom_layers(self) -> List[Dict[str, Any]]:
        layers = []
        for card in self._custom_layer_cards:
            is_colorable = card["colorable_toggle"].isChecked()
            layer: Dict[str, Any] = {
                "is_colorable": is_colorable,
                "glowing": card["glow_toggle"].isChecked(),
                "diffuse_map_use_uv": card["diffuse_uv_toggle"].isChecked(),
                "apply_to_glass": bool(card.get("apply_to_glass")),
            }
            if card.get("apply_to_glass"):
                target_key = card.get("glass_target", "")
                if target_key:
                    layer["glass_target"] = target_key
                layer["glass_inside_mode"] = card.get("glass_inside_mode", "double_sided")
                if layer["glass_inside_mode"] == "custom":
                    layer["inside_dds_path"] = card.get("inside_dds_path", "")
                    layer["inside_opacity_map_path"] = card.get("inside_opacity_map_path", "")
                    layer["inside_material_mode"] = card.get("inside_material_mode", "same")
                    if layer["inside_material_mode"] == "independent":
                        for _k in ("inside_roughness_map_path", "inside_metallic_map_path",
                                   "inside_normal_map_path"):
                            layer[_k] = card.get(_k, "")
                        _inside_factors = {}
                        for _k, _fe in card["inside_factor_entries"].items():
                            _txt = _fe.text().strip()
                            try:
                                _val = float(_txt) if _txt else 0.0
                            except ValueError:
                                self.show_notification(
                                    t("project.notification.invalid_layer_value", field=_k, value=_txt),
                                    "warning"
                                )
                                _val = 0.0
                            _inside_factors[_k] = int(_val) if _val == int(_val) else _val
                        layer["inside_factors"] = _inside_factors
                        _inside_preset = card["inside_factors_preset_row"].preset_name()
                        if _inside_preset:
                            layer["inside_factors_preset"] = _inside_preset
                            layer["inside_factors_preset_source"] = (
                                card["inside_factors_preset_row"].preset_source()
                            )
            if is_colorable:
                layer["data_map_path"]  = card.get("data_map_path", "")
                layer["color_map_path"] = card.get("color_map_path", "")
                if card["is_var"]:
                    layer["data_map_path_2"]  = card.get("data_map_path_2", "")
                    layer["color_map_path_2"] = card.get("color_map_path_2", "")
                if card.get("roughness_map_path_clr"):
                    layer["roughness_map_path"] = card["roughness_map_path_clr"]
                if card["is_var"] and card.get("roughness_map_path_clr_2"):
                    layer["roughness_map_path_2"] = card["roughness_map_path_clr_2"]
                if card.get("metallic_map_path_clr"):
                    layer["metallic_map_path"] = card["metallic_map_path_clr"]
                if card["is_var"] and card.get("metallic_map_path_clr_2"):
                    layer["metallic_map_path_2"] = card["metallic_map_path_clr_2"]
            else:
                layer["dds_path"] = card.get("dds_path", "")
                if card["is_var"]:
                    layer["dds_path_2"] = card.get("dds_path_2", "")
                if card.get("roughness_map_path"):
                    layer["roughness_map_path"] = card["roughness_map_path"]
                if card["is_var"] and card.get("roughness_map_path_2"):
                    layer["roughness_map_path_2"] = card["roughness_map_path_2"]
                if card.get("metallic_map_path"):
                    layer["metallic_map_path"] = card["metallic_map_path"]
                if card["is_var"] and card.get("metallic_map_path_2"):
                    layer["metallic_map_path_2"] = card["metallic_map_path_2"]

            if card.get("opacity_map_path"):
                layer["opacity_map_path"] = card["opacity_map_path"]
            if card["is_var"] and card.get("opacity_map_path_2"):
                layer["opacity_map_path_2"] = card["opacity_map_path_2"]

            if card.get("normal_map_path"):
                layer["normal_map_path"] = card["normal_map_path"]
            if card["is_var"] and card.get("normal_map_path_2"):
                layer["normal_map_path_2"] = card["normal_map_path_2"]

            has_detail = False
            for key in ("opacity_detail_map_path", "roughness_detail_map_path",
                        "metallic_detail_map_path"):
                if card.get(key):
                    layer[key] = card[key]
                    has_detail = True
                if card["is_var"] and card.get(f"{key}_2"):
                    layer[f"{key}_2"] = card[f"{key}_2"]

            def _collect_scale(entry_key, layer_key, notice_label):
                scale_txt = card[entry_key].text().strip()
                if scale_txt:
                    layer[layer_key] = scale_txt
                    try:
                        from core.file_ops import _parse_detail_scale
                        if _parse_detail_scale(scale_txt) is None:
                            self.show_notification(
                                t("project.notification.invalid_detail_scale", value=scale_txt),
                                "warning"
                            )
                    except ImportError:
                        print("[DEBUG] _collect_custom_layers: core.file_ops not importable — "
                              "skipping detail scale pre-check")
                elif has_detail:
                    print(f"[DEBUG] _collect_custom_layers: {notice_label} detail map set with no "
                          "scale — file_ops will apply its default tiling (1,1)")

            _collect_scale("ds_entry", "detail_scale", "car body")
            if card["is_var"] and "ds_entry_2" in card:
                _collect_scale("ds_entry_2", "detail_scale_2", "variant body")

            if layer["glowing"]:
                layer["emissive_dds_path"] = card.get("emissive_dds_path", "")
                if card["is_var"]:
                    layer["emissive_dds_path_2"] = card.get("emissive_dds_path_2", "")

            for key, fentry in card["factor_entries"].items():
                val = fentry.text().strip()
                try:
                    parsed = float(val) if val else 0.0
                except ValueError:
                    print(f"[DEBUG] _collect_custom_layers: invalid value for {key!r}: {val!r} — defaulting to 0.0")
                    self.show_notification(
                        t("project.notification.invalid_layer_value", field=key, value=val),
                        "warning"
                    )
                    parsed = 0.0
                layer[key] = int(parsed) if parsed == int(parsed) else parsed

            preset_name = card["factors_preset_row"].preset_name()
            if preset_name:
                layer["factors_preset"]        = preset_name
                layer["factors_preset_source"] = card["factors_preset_row"].preset_source()

            layers.append(layer)
        print(f"[DEBUG] _collect_custom_layers: collected {len(layers)} layer(s)")
        return layers

    def _validate_custom_layers(self) -> bool:
        counts = {False: 0, True: 0}
        for card in self._custom_layer_cards:
            is_colorable = card["colorable_toggle"].isChecked()
            apply_to_glass = bool(card.get("apply_to_glass"))
            counts[apply_to_glass] += 1
            i = counts[apply_to_glass]
            if apply_to_glass and is_colorable:
                print(f"[DEBUG] _validate_custom_layers: window layer {i} is colorable")
                self.show_notification(
                    t("project.notification.window_layer_not_colorable", n=i),
                    "warning"
                )
                return False
            if apply_to_glass and not card.get("opacity_map_path"):
                print(f"[DEBUG] _validate_custom_layers: window layer {i} missing opacity map")
                self.show_notification(
                    t("project.notification.window_layer_missing_opacity", n=i),
                    "warning"
                )
                return False
            if apply_to_glass and card.get("glass_inside_mode") == "custom":
                if not card.get("inside_dds_path") or not card.get("inside_opacity_map_path"):
                    self.show_notification(
                        t("project.notification.window_inside_needs_maps", n=i),
                        "warning"
                    )
                    return False
                if not card.get("glass_target"):
                    self.show_notification(
                        t("project.notification.window_inside_needs_target", n=i),
                        "warning"
                    )
                    return False
            if apply_to_glass:
                target_key = card.get("glass_target", "")
                if target_key:
                    car_info = self.project_data["cars"].get(
                        self.selected_car_for_skin, {}
                    )
                    base_carid = car_info.get(
                        "base_carid", self.selected_car_for_skin
                    )
                    if base_carid not in self._window_mesh_target_cache:
                        self._ensure_window_mesh_targets(base_carid)
                        self.show_notification(
                            t("project.window_targets_loading"), "info"
                        )
                        return False
                    available = {
                        target["key"]
                        for target in self._window_mesh_target_cache[base_carid]
                    }
                    if target_key not in available:
                        self.show_notification(
                            t("project.window_target_missing_hint"), "warning"
                        )
                        return False
            if is_colorable:
                if not card.get("data_map_path") or not card.get("color_map_path"):
                    print(f"[DEBUG] _validate_custom_layers: layer {i} missing colorable data/color map")
                    self.show_notification(
                        t("project.notification.layer_missing_colorable", n=i), "warning"
                    )
                    return False
                if card["is_var"] and (not card.get("data_map_path_2") or not card.get("color_map_path_2")):
                    print(f"[DEBUG] _validate_custom_layers: layer {i} missing variant colorable data/color map")
                    self.show_notification(
                        t("project.notification.layer_missing_colorable_variant", n=i), "warning"
                    )
                    return False
            else:
                if not card.get("dds_path"):
                    print(f"[DEBUG] _validate_custom_layers: layer {i} missing DDS path")
                    self.show_notification(
                        t("project.notification.layer_missing_dds", n=i), "warning"
                    )
                    return False
                if card["is_var"] and not card.get("dds_path_2"):
                    print(f"[DEBUG] _validate_custom_layers: layer {i} missing variant DDS path")
                    self.show_notification(
                        t("project.notification.layer_missing_dds_variant", n=i), "warning"
                    )
                    return False
            if card["glow_toggle"].isChecked() and not card.get("emissive_dds_path"):
                print(f"[DEBUG] _validate_custom_layers: layer {i} glow enabled but missing emissive map")
                self.show_notification(
                    t("project.notification.layer_missing_emissive", n=i), "warning"
                )
                return False
        print(f"[DEBUG] _validate_custom_layers: all {len(self._custom_layer_cards)} layer(s) valid")
        return True

    def _toggle_material_properties(self):
        on = self._material_toggle.isChecked()
        print(f"[DEBUG] _toggle_material_properties: {on}")
        if on:
            if not self.selected_car_for_skin:
                print("[DEBUG] _toggle_material_properties: aborted — no car selected")
                self._pending_material_preset = ""
                self._pending_material_preset_source = ""
                self.show_notification(t("project.notification.select_car_first"), "warning")
                self._material_toggle.setChecked(False)
                return
            car_info = self.project_data["cars"][self.selected_car_for_skin]
            base = car_info.get("base_carid", self.selected_car_for_skin)
            variant_suffix = car_info.get("variant_suffix", "")
            materials = self._load_material_structure(base, variant_suffix)
            if not materials:
                print(f"[DEBUG] _toggle_material_properties: aborted — no material structure for "
                      f"base={base!r} variant={variant_suffix!r}")
                self._pending_material_preset = ""
                self._pending_material_preset_source = ""
                self.show_notification(
                    t("project.notification.no_material_properties"), "warning"
                )
                self._material_toggle.setChecked(False)
                return
            print(f"[DEBUG] _toggle_material_properties: populating {len(materials)} material(s)")
            self._populate_material_properties_ui(materials)
        self._material_props_widget.setVisible(on)


    def _populate_material_properties_ui(self, materials: Dict):
        while self._mat_props_layout.count():
            item = self._mat_props_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.material_properties_entries.clear()
        self._material_preset_row = None

        hdr = self._mk_label(t("project.material_properties"), bold=True)
        self._mat_props_layout.addWidget(hdr)

        info = QLabel(t("project.material_values_hint"))
        info.setFont(font(10))
        info.setStyleSheet(
            _label_qss("text_secondary")
        )
        self._mat_props_layout.addWidget(info)

        mat_preset_row = self._build_preset_row(
            _PRESET_KIND_MATERIAL_PROPERTIES,
            self._collect_material_properties,
            self._load_material_properties_into_ui,
        )
        self._mat_props_layout.addWidget(mat_preset_row)
        self._material_preset_row = mat_preset_row
        if self._pending_material_preset:
            mat_preset_row.set_preset_name(
                self._pending_material_preset, self._pending_material_preset_source
            )
            print(f"[DEBUG] _populate_material_properties_ui: restored material preset "
                  f"{self._pending_material_preset_source or '(legacy)'}/"
                  f"{self._pending_material_preset!r}")

        for mat_name, mat_info in materials.items():
            part  = mat_info["part_name"]
            props = mat_info["properties"]

            sect = QFrame()
            sect.setStyleSheet(
                f"QFrame{{background:{COLORS.get('sidebar_bg', COLORS['frame_bg'])};"
                f"border:1px solid {COLORS['border']};border-radius:10px;}}"
            )
            sc = QVBoxLayout(sect)
            sc.setContentsMargins(10, 10, 10, 10)
            sc.setSpacing(6)

            hdr_row = QHBoxLayout()
            hl = QLabel(part)
            hl.setFont(font(12, "bold"))
            hl.setStyleSheet(f"color:{COLORS['accent']};background:transparent;border:none;")
            hdr_row.addWidget(hl)
            hdr_row.addStretch()
            tl = QLabel(f"({mat_name})")
            tl.setFont(font(10))
            tl.setStyleSheet(
                _label_qss("text_secondary")
            )
            hdr_row.addWidget(tl)
            sc.addLayout(hdr_row)

            self.material_properties_entries[mat_name] = {}

            for stage_key, stage_props in props.items():
                if len(props) > 1:
                    sl = QLabel(t("project.material_stage_n", n=stage_key.split('_')[1]))
                    sl.setFont(font(10, "bold"))
                    sl.setStyleSheet(
                        _label_qss("text_secondary")
                    )
                    sc.addWidget(sl)

                props_grid = QHBoxLayout()
                props_grid.setSpacing(8)
                col_count = 0
                for prop_name, prop_value in stage_props.items():
                    label_text = (prop_name.replace("Factor", "")
                                  .replace("clearCoat", "Clear Coat ")
                                  .replace("metallic", "Metallic")
                                  .replace("roughness", "Roughness"))

                    pcol = QVBoxLayout()
                    pl = QLabel(label_text)
                    pl.setFont(font(9))
                    pl.setStyleSheet(_label_qss("text_secondary"))
                    pcol.addWidget(pl)

                    pe = QLineEdit()
                    pe.setPlaceholderText(t("project.material_value_placeholder"))
                    pe.setFixedHeight(30)
                    pe.setFont(font(11))
                    pe.setStyleSheet(self._entry_style())
                    pe.setText("null" if prop_value is None else str(prop_value))
                    pcol.addWidget(pe)

                    props_grid.addLayout(pcol)
                    col_count += 1

                    entry_key = f"{stage_key}_{prop_name}"
                    self.material_properties_entries[mat_name][entry_key] = pe
                    pe.textEdited.connect(
                        lambda _t, r=mat_preset_row: r.forget_preset_name()
                    )

                    if col_count == 4:
                        sc.addLayout(props_grid)
                        props_grid = QHBoxLayout()
                        props_grid.setSpacing(8)
                        col_count = 0

                if col_count:
                    props_grid.addStretch()
                    sc.addLayout(props_grid)

            self._mat_props_layout.addWidget(sect)

    def _collect_material_preset_name(self) -> str:
        row = self._material_preset_row
        return row.preset_name() if row is not None else ""

    def _collect_material_preset_source(self) -> str:
        row = self._material_preset_row
        return row.preset_source() if row is not None else ""

    def _collect_material_properties(self) -> Dict:
        result = {}
        invalid_count = 0
        for mat_name, entries in self.material_properties_entries.items():
            stages: Dict[str, Dict] = {}
            for entry_key, widget in entries.items():
                parts = entry_key.split("_", 2)
                if len(parts) < 3:
                    continue
                stage_num, prop_name = parts[1], parts[2]
                val = widget.text().strip()
                if not val or val.lower() == "null":
                    stages.setdefault(stage_num, {})[prop_name] = None
                else:
                    try:
                        nv = float(val) if "." in val else int(val)
                        nv = max(0.0, min(1.0, nv))
                        nv = int(nv) if nv == int(nv) else nv
                        stages.setdefault(stage_num, {})[prop_name] = nv
                    except ValueError:
                        invalid_count += 1
                        print(f"[DEBUG] _collect_material_properties: invalid value for "
                              f"{mat_name}/stage_{stage_num}/{prop_name}: {val!r} — skipping")
                        self.show_notification(
                            t("project.notification.invalid_material_value",
                              prop_name=prop_name, value=val), "warning"
                        )
            if stages:
                result[mat_name] = stages
        print(f"[DEBUG] _collect_material_properties: collected {len(result)} material(s), "
              f"{invalid_count} invalid value(s) skipped")
        return result

    def _load_material_properties_into_ui(self, mat_props: Dict):
        applied = 0
        skipped_materials = 0
        apply_to_all = mat_props.get("__all__")
        if isinstance(apply_to_all, dict):
            for entries in self.material_properties_entries.values():
                for entry_key, widget in entries.items():
                    prop_name = entry_key.split("_", 2)[-1]
                    if prop_name not in apply_to_all:
                        continue
                    val = apply_to_all[prop_name]
                    widget.setText("null" if val is None else str(val))
                    applied += 1
            print(f"[DEBUG] _load_material_properties_into_ui: applied built-in values to {applied} field(s)")
            return

        for mat_name, stages in mat_props.items():
            if mat_name not in self.material_properties_entries:
                skipped_materials += 1
                continue
            entries = self.material_properties_entries[mat_name]
            for stage_num, properties in stages.items():
                for prop_name, val in properties.items():
                    key = f"stage_{stage_num}_{prop_name}"
                    if key in entries:
                        entries[key].setText("null" if val is None else str(val))
                        applied += 1
        print(f"[DEBUG] _load_material_properties_into_ui: applied {applied} value(s), "
              f"{skipped_materials} material(s) not found in current UI (skipped)")


    def _load_material_structure(self, car_id: str, variant_suffix: str = "") -> Dict:
        import re
        print(f"[DEBUG] _load_material_structure: car_id={car_id!r} variant_suffix={variant_suffix!r}")

        def _folder_matches_variant(folder_name: str, suffix: str) -> bool:
            name_lower = folder_name.lower()
            if "skinname" not in name_lower:
                return False
            remainder = name_lower.replace("skinname", "", 1)
            return remainder == suffix.lower()

        search_paths = []
        try:
            from core.settings import get_vehicles_dir, get_bundle_path
            vehicle_roots = [get_vehicles_dir(), os.path.join(get_bundle_path(), "vehicles")]
        except ImportError:
            print("[DEBUG] _load_material_structure: core.settings vehicle dirs not available — using cwd/module-relative fallback")
            vehicle_roots = [os.path.join(os.getcwd(), "vehicles"),
                              os.path.join(os.path.dirname(os.path.abspath(__file__)), "vehicles")]

        for base in vehicle_roots:
            vp = os.path.join(base, car_id)
            if os.path.exists(vp):
                for item in os.listdir(vp):
                    ip = os.path.join(vp, item)
                    if os.path.isdir(ip) and _folder_matches_variant(item, variant_suffix):
                        search_paths.append(ip)
                if search_paths:
                    break
        try:
            from core.settings import get_beamng_install_path
            bp = get_beamng_install_path()
            if bp:
                search_paths += [
                    os.path.join(bp, "vehicles", car_id, "skins"),
                    os.path.join(bp, "vehicles", car_id),
                ]
        except Exception as exc:
            print(f"[DEBUG] _load_material_structure: get_beamng_install_path lookup failed: {exc}")

        print(f"[DEBUG] _load_material_structure: {len(search_paths)} search path(s): {search_paths}")

        material_data = {}
        for sp in search_paths:
            if not os.path.isdir(sp):
                continue
            for fn in os.listdir(sp):
                if fn not in ("skin.materials.json", "materials.json"):
                    continue
                fp = os.path.join(sp, fn)
                try:
                    with open(fp, encoding="utf-8") as f:
                        content = re.sub(r",(\s*[}\]])", r"\1", f.read())
                    data = json.loads(content)
                except Exception as exc:
                    print(f"[DEBUG] _load_material_structure: failed to parse {fp!r}: {exc}")
                    continue

                for mat_name, mat_info in data.items():
                    stages = mat_info.get("Stages", [])
                    if not stages:
                        continue
                    props = {}
                    try:
                        from core.file_ops import stage0_is_vehicle_surface
                        skip_base = stage0_is_vehicle_surface(stages)
                    except ImportError:
                        skip_base = False
                    for si, stage in enumerate(stages):
                        if si == 0 and skip_base:
                            continue
                        stage_props_dict = {
                            p: stage[p]
                            for p in ["clearCoatFactor", "clearCoatRoughnessFactor",
                                      "metallicFactor", "roughnessFactor"]
                            if p in stage
                        }
                        if stage_props_dict:
                            props[f"stage_{si}"] = stage_props_dict
                    if props:
                        part = mat_name.split(".")[0] if "." in mat_name else mat_name
                        material_data[mat_name] = {"part_name": part, "properties": props}
                if material_data:
                    print(f"[DEBUG] _load_material_structure: loaded {len(material_data)} material(s) from {fp!r}")
                    return material_data
        print(f"[DEBUG] _load_material_structure: no materials found ({len(material_data)} result)")
        return material_data


    def _load_info_template_fields(self, car_id: str, variant_suffix: str = "") -> Dict[str, Any]:
        import re
        print(f"[DEBUG] _load_info_template_fields: car_id={car_id!r} variant_suffix={variant_suffix!r}")

        def _folder_matches_variant(folder_name: str, suffix: str) -> bool:
            name_lower = folder_name.lower()
            if "skinname" not in name_lower:
                return False
            remainder = name_lower.replace("skinname", "", 1)
            return remainder == suffix.lower()

        search_paths = []
        try:
            from core.settings import get_vehicles_dir, get_bundle_path
            vehicle_roots = [get_vehicles_dir(), os.path.join(get_bundle_path(), "vehicles")]
        except ImportError:
            print("[DEBUG] _load_info_template_fields: core.settings vehicle dirs not available — using cwd/module-relative fallback")
            vehicle_roots = [os.path.join(os.getcwd(), "vehicles"),
                              os.path.join(os.path.dirname(os.path.abspath(__file__)), "vehicles")]

        first_car_dir = None
        for base in vehicle_roots:
            vp = os.path.join(base, car_id)
            if os.path.exists(vp):
                first_car_dir = first_car_dir or vp
                for item in os.listdir(vp):
                    ip = os.path.join(vp, item)
                    if os.path.isdir(ip) and _folder_matches_variant(item, variant_suffix):
                        search_paths.append(ip)
                if search_paths:
                    search_paths.append(vp)
                    break
        if not search_paths and first_car_dir:
            search_paths.append(first_car_dir)

        for sp in search_paths:
            if not os.path.isdir(sp):
                continue

            source_info = None
            for fn in ["info.json", "info_template.json"]:
                p = os.path.join(sp, fn)
                if os.path.exists(p):
                    source_info = p
                    break
            if not source_info:
                for fn in os.listdir(sp):
                    if fn.startswith("info") and fn.endswith(".json"):
                        source_info = os.path.join(sp, fn)
                        break
            if not source_info:
                continue

            try:
                with open(source_info, encoding="utf-8") as f:
                    content = re.sub(r",(\s*[}\]])", r"\1", f.read())
                data = json.loads(content)
                if isinstance(data, dict):
                    print(f"[DEBUG] _load_info_template_fields: loaded {len(data)} field(s) from {source_info!r}")
                    return data
            except Exception as e:
                print(f"[DEBUG] failed to parse info template {source_info}: {e}")
                continue

        print("[DEBUG] _load_info_template_fields: no info template found")
        return {}


    def _mark_dirty(self):
        if not self._project_dirty:
            print("[DEBUG] _mark_dirty: project_data changed, now dirty")
        self._project_dirty = True

    def _project_is_empty(self) -> bool:
        if self.project_data.get("cars"):
            return False

        mod_name = str(self.project_data.get("mod_name", "") or "").strip()
        author = str(self.project_data.get("author", "") or "").strip()
        if self.mod_name_entry_sidebar is not None:
            mod_name = mod_name or self.mod_name_entry_sidebar.text().strip()
        if self.author_entry_sidebar is not None:
            author = author or self.author_entry_sidebar.text().strip()
        return not mod_name and not author

    def _make_discard_confirmation(self, message_key: str, title_key: str):
        try:
            from gui.confirmation_dialog import DangerConfirmationDialog
        except ImportError:
            print("[DEBUG] _confirm_discard_if_dirty: gui.confirmation_dialog not found — using gui.components.confirmation_dialog")
            from gui.components.confirmation_dialog import DangerConfirmationDialog

        return DangerConfirmationDialog(
            self.window(),
            t(title_key, default="Unsaved Changes"),
            t(message_key, default=(
                "You have unsaved changes to the current project.\n"
                "Continuing will discard them. Are you sure?"
            )),
            state.colors,
            confirm_text=t("project.unsaved.discard", default="Discard Changes"),
            cancel_text=t("project.unsaved.cancel", default="Cancel"),
            icon="⚠️",
        )

    def _confirm_discard_if_dirty(self, message_key: str, title_key: str) -> bool:
        if not self._project_dirty or self._project_is_empty():
            return True
        dlg = self._make_discard_confirmation(message_key, title_key)
        result = bool(dlg.show_and_get())
        print(f"[DEBUG] _confirm_discard_if_dirty: user {'confirmed discard' if result else 'cancelled'}")
        return result

    def _write_project_to_path(self, path: str, mod_name: str, author: str) -> bool:
        self.project_data["mod_name"] = mod_name
        self.project_data["author"]   = author or "Unknown"
        try:
            print(f"[DEBUG] _write_project_to_path: writing JSON to {path!r}")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.project_data, f, indent=2)
            print("[DEBUG] _write_project_to_path: write successful")
            self._current_project_path = path
            self._project_dirty = False

            try:
                print(f"[DEBUG] _write_project_to_path: calling _reg_add with path={path!r}")
                _reg_add(path, self.project_data)
                print("[DEBUG] _write_project_to_path: registry update OK")
            except Exception as _reg_exc:
                print(f"[WARN] _write_project_to_path: registry update failed: {_reg_exc}")

            self.show_notification(
                t("project.notification.project_saved_to", filename=os.path.basename(path)), "success"
            )
            print("[DEBUG] _write_project_to_path: done")
            return True

        except Exception as e:
            print(f"[DEBUG] _write_project_to_path: ERROR writing file: {e}")
            self.show_notification(t("project.notification.save_error", error=describe_error(e)), "error")
            return False

    def _prompt_save_path(self, mod_name: str) -> Optional[str]:
        import re
        from core.settings import get_projects_dir
        safe_name = re.sub(r'[\\/*?:"<>|]', "_", mod_name) if mod_name else ""
        default_filename = f"{safe_name}.json" if safe_name else ""
        default_dir = get_projects_dir()
        default_path = os.path.join(default_dir, default_filename) if default_filename else default_dir
        print(f"[DEBUG] _prompt_save_path: opening save file dialog (default={default_path!r})")
        path, _ = QFileDialog.getSaveFileName(
            self, t("project.dialog_save_project"),
            default_path,
            "JSON files (*.json);;All files (*.*)"
        )
        print(f"[DEBUG] _prompt_save_path: user chose path={path!r}")
        return path or None

    def save_project(self):
        print(f"[DEBUG] save_project: cars in project={list(self.project_data.get('cars', {}).keys())}")

        if not self.project_data["cars"]:
            print("[DEBUG] save_project: no cars in project — aborting")
            self.show_notification(t("project.notification.no_cars_save"), "warning")
            return

        mod_name = (self.mod_name_entry_sidebar.text().strip()
                    if self.mod_name_entry_sidebar else "")
        author   = (self.author_entry_sidebar.text().strip()
                    if self.author_entry_sidebar else "")
        print(f"[DEBUG] save_project: mod_name={mod_name!r} author={author!r}")

        if self._current_project_path:
            path = self._current_project_path

            if state.confirm_on_save:
                print(f"[DEBUG] save_project: confirm_on_save enabled — confirming overwrite of {path!r}")
                if not self._confirm_save(path, emptied=self._project_emptied_since_load):
                    print("[DEBUG] save_project: user cancelled save")
                    return
            else:
                print(f"[DEBUG] save_project: confirm_on_save disabled — overwriting {path!r} directly")
        else:
            path = self._prompt_save_path(mod_name)
            if not path:
                print("[DEBUG] save_project: cancelled — no path chosen")
                return

        if self._write_project_to_path(path, mod_name, author):
            self._project_emptied_since_load = False

    def save_project_as(self):
        if not self.project_data["cars"]:
            self.show_notification(t("project.notification.no_cars_save"), "warning")
            return

        mod_name = (self.mod_name_entry_sidebar.text().strip()
                    if self.mod_name_entry_sidebar else "")
        author   = (self.author_entry_sidebar.text().strip()
                    if self.author_entry_sidebar else "")

        path = self._prompt_save_path(mod_name)
        if not path:
            print("[DEBUG] save_project_as: cancelled — no path chosen")
            return

        if self._write_project_to_path(path, mod_name, author):
            self._project_emptied_since_load = False

    def _confirm_save(self, path: str, emptied: bool = False) -> bool:
        print(f"[DEBUG] _confirm_save: showing for path={path!r} emptied={emptied}")

        if emptied:
            title_text = t("project.overwrite.title_emptied", default="Overwrite Project File?")
            body_text = t("project.overwrite.message_emptied", default=(
                f"This will overwrite:\n{os.path.basename(path)}\n\n"
                "All the original vehicles were removed from this loaded project — "
                "if this has turned into something different, use \"Save As\" instead "
                "to keep the original file intact."
            ))
            icon_char = "⚠️"
        else:
            title_text = t("project.save_confirm.title", default="Save Project?")
            body_text = t("project.save_confirm.message", default=(
                f"This will save changes to:\n{os.path.basename(path)}"
            ))
            icon_char = "💾"

        dlg = QDialog(self.window())
        dlg.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        dlg.setModal(True)
        dlg.setFixedWidth(420)
        dlg.setStyleSheet(f"""
            QDialog {{
                background: {COLORS['frame_bg']};
                border: 1px solid {COLORS['border']};
                border-radius: 14px;
            }}
        """)

        root = QVBoxLayout(dlg)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        icon_lbl = QLabel(icon_char)
        icon_lbl.setFont(font(32))
        icon_lbl.setAlignment(Qt.AlignCenter)
        icon_lbl.setStyleSheet("background: transparent; border: none;")
        root.addWidget(icon_lbl)

        title_lbl = QLabel(title_text)
        title_lbl.setFont(font(15, "bold"))
        title_lbl.setAlignment(Qt.AlignCenter)
        title_lbl.setWordWrap(True)
        title_lbl.setStyleSheet(f"color: {COLORS['text']}; background: transparent; border: none;")
        root.addWidget(title_lbl)

        body_lbl = QLabel(body_text)
        body_lbl.setFont(font(12))
        body_lbl.setWordWrap(True)
        body_lbl.setAlignment(Qt.AlignCenter)
        body_lbl.setStyleSheet(f"color: {COLORS['text_secondary']}; background: transparent; border: none;")
        root.addWidget(body_lbl)

        chk = QCheckBox(t("project.save_confirm.dont_ask", default="Don't ask me again"))
        chk.setFont(font(11))
        chk.setStyleSheet(f"""
            QCheckBox {{
                color: {COLORS['text_secondary']};
                background: transparent;
                spacing: 8px;
            }}
            QCheckBox::indicator {{
                width: 15px; height: 15px;
                border: 1px solid {COLORS['border']};
                border-radius: 3px;
                background: {COLORS['frame_bg']};
            }}
            QCheckBox::indicator:checked {{
                background: {COLORS['accent']};
                border-color: {COLORS['accent']};
            }}
        """)
        root.addWidget(chk, alignment=Qt.AlignCenter)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        result = {"proceed": False}

        def _on_cancel():
            print("[DEBUG] _confirm_save: user cancelled")
            result["proceed"] = False
            dlg.reject()

        def _on_confirm():
            print(f"[DEBUG] _confirm_save: user confirmed, dont_ask_again={chk.isChecked()}")
            result["proceed"] = True
            if chk.isChecked():
                state.set_confirm_on_save(False)
                print("[DEBUG] _confirm_save: confirm_on_save preference disabled and persisted")
            dlg.accept()

        cancel_btn = self._mk_btn(
            t("dialog.cancel", default="Cancel"), _on_cancel,
            "secondary", height=34,
        )
        confirm_btn = self._mk_btn(
            t("project.save_confirm.confirm", default="Save"), _on_confirm,
            "primary", height=34,
        )

        btn_row.addWidget(cancel_btn, 1)
        btn_row.addWidget(confirm_btn, 1)
        root.addLayout(btn_row)

        dlg.adjustSize()
        pg = self.window().geometry()
        dlg.move(
            pg.x() + (pg.width()  - dlg.width())  // 2,
            pg.y() + (pg.height() - dlg.height()) // 2,
        )

        dlg.exec()
        print(f"[DEBUG] _confirm_save: dialog closed, proceed={result['proceed']}")
        return result["proceed"]

    def load_project(self):
        if self._project_dirty and not self._project_is_empty():
            dlg = self._make_discard_confirmation(
                "project.unsaved.load_message",
                "project.unsaved.load_title",
            )
            self._load_discard_dialog = dlg

            def _on_discard_confirmation_finished(result: int):
                self._load_discard_dialog = None
                if result == QDialog.Accepted:
                    self._open_project_browser()
                else:
                    print("[DEBUG] load_project: cancelled by user due to unsaved changes")

            dlg.finished.connect(_on_discard_confirmation_finished)
            dlg.open()
            return

        self._open_project_browser()

    def _open_project_browser(self):
        path: Optional[str] = None

        if ProjectBrowserDialog is not None:
            print("[DEBUG] load_project: opening ProjectBrowserDialog")
            dlg = ProjectBrowserDialog(self.window())
            self._project_browser_dialog = dlg

            def _on_project_browser_finished(result: int):
                self._project_browser_dialog = None
                print(
                    f"[DEBUG] load_project: dialog result={result} "
                    f"selected_path={dlg.selected_path!r}"
                )
                if result:
                    self._load_project_from_path(dlg.selected_path)
                else:
                    print("[DEBUG] load_project: dialog cancelled — returning early")

            dlg.finished.connect(_on_project_browser_finished)
            dlg.open()
            return
        else:
            print("[DEBUG] load_project: ProjectBrowserDialog unavailable — using raw QFileDialog")
            from core.settings import get_projects_dir
            path, _ = QFileDialog.getOpenFileName(
                self, t("project.dialog_load_project"), get_projects_dir(), "JSON files (*.json);;All files (*.*)"
            )
            print(f"[DEBUG] load_project: raw dialog chose path={path!r}")

        if not path:
            print("[DEBUG] load_project: no path selected — returning early")
            return

        self._load_project_from_path(path)

    def _load_project_from_path(self, path: Optional[str]):
        if not path:
            print("[DEBUG] _load_project_from_path: no path selected — returning early")
            return

        self._current_project_path = path
        print(f"[DEBUG] load_project: reading project file from {path!r}")
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            print(f"[DEBUG] load_project: JSON read OK — top-level keys={list(data.keys())}")

            if "cars" not in data:
                print("[DEBUG] load_project: 'cars' key missing — invalid project file")
                self.show_notification(t("project.notification.invalid_project"), "error")
                return

            print(f"[DEBUG] load_project: cars={list(data['cars'].keys())}")

            self.project_data          = data
            self.selected_car_for_skin = None
            self.editing_mode          = False
            self.selected_skin_index   = None
            self._project_dirty        = False
            self._project_emptied_since_load = False
            print("[DEBUG] load_project: project_data assigned, selection state reset")

            try:
                self._update_button_ui()
                print("[DEBUG] load_project: _update_button_ui OK")
            except Exception as e:
                print(f"[DEBUG] load_project: _update_button_ui failed: {e}")
            try:
                self._reset_skin_form_fields()
                print("[DEBUG] load_project: _reset_skin_form_fields OK")
            except Exception as e:
                print(f"[DEBUG] load_project: _reset_skin_form_fields failed: {e}")
            try:
                self._show_skin_form(False)
                print("[DEBUG] load_project: UI visibility reset OK")
            except Exception as e:
                print(f"[DEBUG] load_project: visibility reset failed: {e}")

            mod_name = data.get("mod_name", "")
            author   = data.get("author",   "")
            self.project_data["mod_name"] = mod_name
            self.project_data["author"]   = author
            print(f"[DEBUG] load_project: mod_name={mod_name!r} author={author!r}")

            try:
                if self.mod_name_entry_sidebar is not None:
                    _set_entry(self.mod_name_entry_sidebar, mod_name)
                    print("[DEBUG] load_project: mod_name sidebar entry set")
            except Exception as e:
                print(f"[DEBUG] load_project: failed to set mod_name sidebar entry: {e}")
            try:
                if self.author_entry_sidebar is not None:
                    _set_entry(self.author_entry_sidebar, author)
                    print("[DEBUG] load_project: author sidebar entry set")
            except Exception as e:
                print(f"[DEBUG] load_project: failed to set author sidebar entry: {e}")

            try:
                print("[DEBUG] load_project: calling _reg_add to register loaded path")
                _reg_add(path, self.project_data)
                print("[DEBUG] load_project: registry update OK")
            except Exception as _reg_exc:
                print(f"[WARN] load_project: registry update failed: {_reg_exc}")

            count = len(data["cars"])
            self.show_notification(
                t("project.notification.project_loaded_one") if count == 1 else
                t("project.notification.project_loaded_count", count=count), "success"
            )

            try:
                self.car_id_list = self._build_car_id_list()
                print(f"[DEBUG] load_project: car_id_list rebuilt ({len(self.car_id_list)} entries)")
            except Exception as e:
                print(f"[DEBUG] load_project: failed to rebuild car_id_list: {e}")

            def _deferred_refresh():
                print("[DEBUG] load_project._deferred_refresh: calling refresh_project_display")
                try:
                    self.refresh_project_display()
                    print("[DEBUG] load_project._deferred_refresh: OK")
                except Exception as e:
                    print(f"[DEBUG] load_project._deferred_refresh: failed: {e}")

            QTimer.singleShot(100, _deferred_refresh)

            def _deferred_sidebar():
                print("[DEBUG] load_project._deferred_sidebar: repopulating sidebar")
                try:
                    mw = self.window()
                    print(f"[DEBUG] load_project._deferred_sidebar: mw={mw} has_sidebar={hasattr(mw, 'sidebar')}")
                    if mw is not None and hasattr(mw, "sidebar"):
                        mw.sidebar.populate_vehicles(mw._add_vehicle_from_sidebar)
                        print("[DEBUG] load_project._deferred_sidebar: sidebar repopulated OK")
                except Exception as e:
                    print(f"[DEBUG] load_project._deferred_sidebar: failed: {e}")

            QTimer.singleShot(150, _deferred_sidebar)
            print("[DEBUG] load_project: deferred callbacks scheduled — done")

        except Exception as e:
            print(f"[ERROR] load_project: unhandled exception: {e}")
            import traceback
            traceback.print_exc()
            self.show_notification(t("project.notification.load_error", error=describe_error(e)), "error")

    def clear_project(self):
        print("[DEBUG] clear_project: requesting project clear confirmation")
        if not self.project_data["cars"]:
            self.show_notification(t("project.notification.already_empty"), "info")
            return
        try:
            from gui.confirmation_dialog import DangerConfirmationDialog
        except ImportError as _exc:
            print(f"[WARNING] clear_project: {type(_exc).__name__}: {_exc}")
            from gui.components.confirmation_dialog import DangerConfirmationDialog

        if self._project_dirty:
            clear_message = t(
                "project.clear_project_window.clear_project_confirm_message_dirty",
                default=(
                    "This project has unsaved changes. Clearing it now will "
                    "permanently discard everything since the last save. "
                    "Are you sure you want to continue?"
                ),
            )
        else:
            clear_message = t("project.clear_project_window.clear_project_confirm_message")

        dlg = DangerConfirmationDialog(
            self.window(),
            t("project.clear_project_window.clear_project_confirm_title"),
            clear_message,
            state.colors,
            confirm_text=t("project.clear_project_window.clear_project_confirm_yes"),
            cancel_text=t("project.clear_project_window.clear_project_confirm_no"),
            icon="🗑️",
        )
        if not dlg.show_and_get():
            return

        self.project_data["cars"]  = {}
        self.selected_car_for_skin = None
        self.editing_mode          = False
        self.selected_skin_index   = None
        self._current_project_path = None
        self._project_dirty        = False
        self._project_emptied_since_load = False
        self._update_button_ui()
        self._reset_skin_form_fields()
        self._show_skin_form(False)

        if self.mod_name_entry_sidebar:
            _set_entry(self.mod_name_entry_sidebar, "")
        if self.author_entry_sidebar:
            _set_entry(self.author_entry_sidebar, "")

        self.show_notification(t("project.notification.project_cleared"), "info")
        self.refresh_project_display()

        try:
            mw = self.window()
            if mw and hasattr(mw, "sidebar") and hasattr(mw, "_add_vehicle_from_sidebar"):
                mw.sidebar.populate_vehicles(mw._add_vehicle_from_sidebar)
        except Exception as e:
            print(f"[WARNING] sidebar repopulate after clear failed: {e}")


    def generate_mod(self, generate_button, output_mode_combo=None, custom_output_var=None, unpacked: bool = False):
        print(f"[DEBUG] generate_mod: output_mode={output_mode_combo!r} unpacked={unpacked}")
        if not self.mod_name_entry_sidebar or not self.author_entry_sidebar:
            print("[DEBUG] generate_mod: aborted — sidebar entries not wired up")
            self.show_notification(t("project.notification.sidebar_error"), "error")
            return

        mod_name = self.mod_name_entry_sidebar.text().strip()
        author   = self.author_entry_sidebar.text().strip()

        if not mod_name:
            print("[DEBUG] generate_mod: aborted — mod name is empty")
            self.show_notification(t("project.notification.no_zip_name"), "error")
            return
        if not author:
            print("[DEBUG] generate_mod: aborted — author name is empty")
            self.show_notification(t("project.notification.no_author_name"), "error")
            return
        if not self.project_data["cars"]:
            print("[DEBUG] generate_mod: aborted — no vehicles in project")
            self.show_notification(t("project.notification.please_add_vehicle"), "error")
            return

        missing = []
        total_skins = 0
        for carid, car_info in self.project_data["cars"].items():
            if not car_info["skins"]:
                print(f"[DEBUG] generate_mod: aborted — {carid!r} has no skins")
                self.show_notification(
                    t("project.notification.please_add_skin",
                      vehicle=car_info.get("display_name") or car_info.get("name") or carid),
                    "error", 4000
                )
                return
            total_skins += len(car_info["skins"])
            for skin in car_info["skins"]:
                sn = skin.get("name", "?")
                if skin.get("is_colorable"):
                    for fk in ("data_map_path", "color_map_path",
                               "data_map_path_2", "color_map_path_2"):
                        p = skin.get(fk)
                        if p and not os.path.exists(p):
                            missing.append(f"'{sn}' – {fk}: {os.path.basename(p)}")
                else:
                    for fk in ("dds_path", "dds_path_2"):
                        p = skin.get(fk)
                        if p and not os.path.exists(p):
                            missing.append(f"'{sn}' – {fk}: {os.path.basename(p)}")
                if "config_data" in skin:
                    cd = skin["config_data"]
                    for fk in ("pc_file_path", "jpg_file_path"):
                        p = cd.get(fk)
                        if p and not os.path.exists(p):
                            missing.append(f"'{sn}' – {fk}: {os.path.basename(p)}")

        print(f"[DEBUG] generate_mod: {len(self.project_data['cars'])} vehicle(s), "
              f"{total_skins} skin(s) total, {len(missing)} missing file(s)")

        if missing:
            print(f"[DEBUG] generate_mod: aborted — missing files: {missing[:5]}")
            self.show_notification(
                t("project.notification.missing_files", files="\n".join(missing[:5])),
                "error", 6000
            )
            return

        try:
            from core.file_ops import missing_templates, missing_templates_message
            gone = missing_templates(self.project_data)
        except Exception as e:
            print(f"[WARNING] generate_mod: template check skipped: {type(e).__name__}: {e}")
            gone = []
        if gone:
            print(f"[DEBUG] generate_mod: aborted — no template for {gone}")
            self.show_notification(missing_templates_message(gone), "error", 12000)
            return

        output_mode = output_mode_combo or "default"
        if output_mode == "custom":
            output_path = (custom_output_var or "").strip()
            if not output_path:
                print("[DEBUG] generate_mod: aborted — custom output mode but no path given")
                self.show_notification(
                    t("project.notification.please_select_custom_output"), "error"
                )
                return
        elif output_mode == "steam":
            try:
                from core.settings import get_mods_folder_path
                mods_folder = get_mods_folder_path()
                if not mods_folder or not os.path.exists(mods_folder):
                    print(f"[DEBUG] generate_mod: aborted — steam mods folder missing/invalid: {mods_folder!r}")
                    self.show_notification(
                        t("project.notification.mod_folder_not_exist", path=mods_folder or "?"),
                        "error", 4000
                    )
                    return
                if unpacked:
                    output_path = os.path.join(mods_folder, "unpacked")
                    os.makedirs(output_path, exist_ok=True)
                else:
                    output_path = mods_folder
            except Exception as exc:
                print(f"[DEBUG] generate_mod: aborted — failed to resolve steam mods folder: {exc}")
                self.show_notification(
                    t("project.notification.load_settings_failed"), "error"
                )
                return
        else:
            output_path = None

        print(f"[DEBUG] generate_mod: output_path={output_path!r}")

        try:
            from core.file_ops import (
                get_beamng_mods_path   as _get_mods_path,
                sanitize_mod_name      as _sanitize_mod_name,
            )
        except ImportError:
            print("[DEBUG] generate_mod: core.file_ops mods-path/sanitize helpers not available — using fallback")
            def _sanitize_mod_name(n): return n.strip().replace(" ", "_")
            def _get_mods_path(): return None

        _san_mod_name  = _sanitize_mod_name(mod_name)
        _resolved_mods = output_path or _get_mods_path()

        if _resolved_mods:
            if unpacked:
                _conflict_path  = os.path.join(_resolved_mods, _san_mod_name)
                _conflict_label = f"folder named '{_san_mod_name}'"
            else:
                _conflict_path  = os.path.join(_resolved_mods, f"{_san_mod_name}.zip")
                _conflict_label = f"'{_san_mod_name}.zip'"

            if os.path.exists(_conflict_path):
                print(f"[DEBUG] generate_mod: output conflict detected at {_conflict_path!r}")
                _title   = t("project.overwrite_dialog.title", default="Overwrite existing mod?")
                _message = t("project.overwrite_dialog.message",
                             label=_conflict_label,
                             default=(
                                 f"A mod {_conflict_label} already exists in the output folder.\n\n"
                                 f"Do you want to overwrite it?"
                             ))
                try:
                    from gui.confirmation_dialog import askokcancel
                    _confirmed = askokcancel(
                        self.window(), _title, _message, COLORS, icon="📁", danger=True,
                    )
                except Exception as _dlg_err:
                    print(f"[WARNING] generate_mod: styled overwrite dialog failed ({_dlg_err}), using fallback")
                    from PySide6.QtWidgets import QMessageBox
                    _confirmed = QMessageBox.question(
                        self.window(), _title, _message,
                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
                    ) == QMessageBox.Yes
                if not _confirmed:
                    print("[DEBUG] generate_mod: user declined overwrite — aborting")
                    return
                try:
                    if os.path.isdir(_conflict_path):
                        import shutil as _shutil
                        _shutil.rmtree(_conflict_path)
                    else:
                        os.remove(_conflict_path)
                    print(f"[DEBUG] generate_mod: removed existing output: {_conflict_path}")
                except Exception as _rm_err:
                    print(f"[DEBUG] generate_mod: failed to remove existing output {_conflict_path!r}: {_rm_err}")
                    self.show_notification(
                        t("project.notification.overwrite_failed",
                          error=describe_error(_rm_err),
                          default=f"Could not remove existing mod: {_rm_err}"),
                        "error", 5000,
                    )
                    return

        self.project_data["mod_name"] = mod_name
        self.project_data["author"]   = author

        self._export_status.setText(t("project.export_preparing"))
        self._progress_bar.setValue(0)
        self._reposition_export_overlay()
        self._export_overlay.setVisible(True)
        self._export_overlay.raise_()
        generate_button.setEnabled(False)
        self._pending_generate_button = generate_button

        self._set_project_locked(True)

        def _update_status(msg: str):
            self._status_signal.emit(msg)

        def _update_progress(value: float):
            self._progress_signal.emit(int(value * 100))

        def _notify_safe(msg: str, kind: str = "info", dur: int = 3000):
            self._notify_signal.emit(msg, kind, dur)

        def _thread_fn():
            print(f"[DEBUG] generate_mod._thread_fn: starting generation ({total_skins} skin(s))")
            _success = False
            try:
                def prog(v):
                    _update_progress(v)
                    if   v < 0.3: _update_status(t("project.export_copying"))
                    elif v < 0.7: _update_status(t("project.export_processing", count=total_skins))
                    else:
                        if unpacked:
                            _update_status(t("project.export_unpacking"))
                        else:
                            _update_status(t("project.export_zipping"))

                if generate_multi_skin_mod:
                    generate_multi_skin_mod(
                        self.project_data,
                        output_path=output_path,
                        progress_callback=prog,
                        unpacked=unpacked,
                    )
                    _success = True
                    print("[DEBUG] generate_mod._thread_fn: generate_multi_skin_mod completed successfully")
                    _update_status(t("project.export_complete"))
                    _notify_safe(
                        t("project.notification.multi_skin_mod").format(
                            mod_name=mod_name, total_skins=total_skins
                        ),
                        "success", 5000
                    )
                else:
                    print("[DEBUG] generate_mod._thread_fn: generate_multi_skin_mod is None — mod generation unavailable")
                    _update_status(t("project.export_error"))
                    _notify_safe(
                        t("project.notification.mod_generation_unavailable"),
                        "error", 7000
                    )
            except FileExistsError as exc:
                print(f"[DEBUG] generate_mod._thread_fn: FileExistsError: {exc}")
                import traceback; traceback.print_exc()
                first_line = str(exc).split("\n")[0]
                _update_status(f"Error: {first_line}")
                _notify_safe(str(exc), "error", 9000)
            except FileNotFoundError as exc:
                print(f"[DEBUG] generate_mod._thread_fn: FileNotFoundError: {exc}")
                import traceback; traceback.print_exc()
                if getattr(exc, "user_message", None):
                    why = exc.user_message
                    _update_status(why)
                else:
                    why = t("project.notification.file_not_found_hint", error=describe_error(exc))
                    _update_status(t("project.notification.export_error_debug", error=why,
                                     default="The mod couldn\u2019t be generated. {error}"))
                _notify_safe(why, "error", 12000)
            except Exception as exc:
                print(f"[DEBUG] generate_mod._thread_fn: unexpected {type(exc).__name__}: {exc}")
                import traceback; traceback.print_exc()
                msg = t("project.notification.export_error_debug",
                        type=type(exc).__name__, error=describe_error(exc))
                _update_status(msg)
                _notify_safe(msg, "error", 9000)
            finally:
                print(f"[DEBUG] generate_mod._thread_fn: finished, success={_success}")
                self._done_signal.emit(_success)

        threading.Thread(target=_thread_fn, daemon=True).start()


    def refresh_ui(self):
        print("[DEBUG] refresh_ui: re-applying locale strings after language/theme change")
        self._proj_hdr_lbl.setText(t("project.project_overview").upper())
        self._save_btn.setText(t("project.save_project"))
        self._load_btn.setText(t("project.load_project"))
        self._save_as_btn.setText(t("project.save_project_as", default="Save project as..."))
        self._clear_btn.setText(t("project.clear_project"))
        self._veh_lbl.setText(t("project.vehicles_in_project").upper())
        self._project_search.setPlaceholderText(t("common.search_vehicle"))
        self._apply_gen_sidebar_width()
        for widget, key, default, method, kw in list(getattr(self, "_i18n_widgets", [])):
            try:
                getattr(widget, method)(_tw(key, default, **kw))
            except RuntimeError:
                pass
        self._update_form_header()

        self._skin_name_lbl.setText(t("project.skin_name"))
        self.skin_name_entry.setPlaceholderText(t("project.skin_name_placeholder"))

        self._cfg_lbl.setText(t("project.add_config_data"))
        self._mat_lbl.setText(t("project.edit_materials"))
        self._clr_lbl.setText(t("project.colorable"))
        self._info_lbl.setText(t("project.edit_info_data", default="Edit Vehicle Info"))

        self._config_name_lbl.setText(t("project.config_name"))
        self._config_name_entry.setPlaceholderText(t("project.config_name_placeholder"))
        self._config_type_lbl.setText(t("project.type"))

        self._pc_file_lbl.setText(t("project.pc_file"))
        self.pc_file_entry.setPlaceholderText(t("common.nofile_selected"))
        self._pc_browse.setText(t("common.browse"))
        self._jpg_file_lbl.setText(t("project.jpg_file"))
        self.jpg_file_entry.setPlaceholderText(t("common.nofile_selected"))
        self._jpg_browse.setText(t("common.browse"))

        self._dds_label_1.setText(t("project.dds_texture"))
        self.dds_entry.setPlaceholderText(t("common.nofile_selected"))
        self._dds_browse.setText(t("common.browse"))
        self._dds_label_2.setText(t("project.dds_texture_variant_body"))
        self.dds_entry_2.setPlaceholderText(t("common.nofile_selected"))
        self._dds_browse_2.setText(t("common.browse"))

        self._clr_body1_lbl.setText(t("project.normal_body"))
        self._base_color_map_lbl_1.setText(t("project.base_Color_Map"))
        self.data_map_entry.setPlaceholderText(t("common.nofile_selected"))
        self._dm_browse.setText(t("common.browse"))
        self._color_palette_map_lbl_1.setText(t("project.color_Palette_Map"))
        self.color_map_entry.setPlaceholderText(t("common.nofile_selected"))
        self._cm_browse.setText(t("common.browse"))

        self._clr_body2_lbl.setText(t("project.variant_body"))
        self._base_color_map_lbl_2.setText(t("project.base_Color_Map"))
        self.data_map_entry_2.setPlaceholderText(t("common.nofile_selected"))
        self._dm2_browse.setText(t("common.browse"))
        self._color_palette_map_lbl_2.setText(t("project.color_Palette_Map"))
        self.color_map_entry_2.setPlaceholderText(t("common.nofile_selected"))
        self._cm2_browse.setText(t("common.browse"))

        self._update_button_ui()
        self.cancel_edit_btn.setText(t("project.cancel_edit"))

        self._layers_lbl.setText(t("project.custom_layers"))
        self._add_layer_btn.setText(t("project.add_new_layer"))
        self._layer_target_body_btn.setText(t("project.layer_target_body"))
        self._layer_target_windows_btn.setText(t("project.layer_target_windows"))
        self._window_mesh_target_label.setText(t("project.window_target_label"))
        if self._window_mesh_target_combo.count() >= 2:
            self._window_mesh_target_combo.setItemText(
                0, t("project.window_target_select")
            )
            self._window_mesh_target_combo.setItemText(
                1, t("project.window_target_all")
            )
        self._window_mesh_target_combo.setToolTip(t("project.window_target_hint"))
        self._set_layer_target(self._active_layer_target)

        self._glow_lbl.setText(t("project.glowing_skin"))
        self._emissive_lbl.setText(t("project.emissive_map"))
        self.emissive_entry.setPlaceholderText(t("common.nofile_selected"))
        self._emissive_browse.setText(t("common.browse"))

        if self.selected_car_for_skin:
            info     = self.project_data["cars"].get(self.selected_car_for_skin, {})
            dname    = info.get("display_name", "")
            v_suffix = info.get("variant_suffix", "")
            if v_suffix:
                is_clr       = self._colorable_toggle.isChecked()
                requirements = (
                    t("project.variant_4_pngs") if is_clr
                    else t("project.variant_2_dds")
                )
                self._variant_banner.setText(
                    t("project.variant_banner",
                      name=dname, requirements=requirements, variant=v_suffix)
                )

        drop_hint = _tw("project.drop_or_browse", "Drop a file here or click to browse")
        for entry in getattr(self, "_file_entries", []):
            entry.setPlaceholderText(drop_hint)
        self._sync_texture_mode_buttons()
        self._on_skin_name_changed(self.skin_name_entry.text())

        self.car_id_list = self._build_car_id_list()
        self.refresh_project_display()
        if self.selected_car_for_skin:
            self._update_variant_ui()
            car_info = self.project_data["cars"].get(self.selected_car_for_skin, {})
            base_carid = car_info.get("base_carid", self.selected_car_for_skin)
            self._refresh_window_target_selector(base_carid)


    def _build_preview3d_button(self, head: QHBoxLayout):
        btn = QPushButton("  3D Preview")
        icon = _make_cube_icon(COLORS["accent_text"])
        muted_pm = _make_cube_icon(COLORS["text_muted"]).pixmap(QSize(20, 20))
        icon.addPixmap(muted_pm, QIcon.Disabled)
        btn.setIcon(icon)
        btn.setIconSize(QSize(20, 20))
        btn.setFont(font(12, "bold"))
        btn.setFixedHeight(34)
        btn.setMinimumWidth(130)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setToolTip("Open the 3D preview of this car with your skin")
        btn.setStyleSheet(f"""
            QPushButton {{
                background:{COLORS['accent']};
                color:{COLORS['accent_text']};
                border:none;
                border-radius:8px;
                padding:0 14px;
            }}
            QPushButton:hover {{ background:{COLORS['accent_hover']}; }}
            QPushButton:disabled {{
                background:{COLORS['border']};
                color:{COLORS['text_muted']};
            }}
        """)
        btn.setVisible(False)
        btn.clicked.connect(self._open_preview3d)
        head.addWidget(btn)
        self._preview3d_btn = btn

        self._preview3d_timer = QTimer(self)
        self._preview3d_timer.setInterval(300)
        self._preview3d_timer.timeout.connect(self._preview3d_tick)
        self._preview3d_timer.start()

    def _open_preview3d(self):
        if self._preview3d_win is None:
            self._preview3d_win = _ModelPreviewWindow(_preview_texture_image)
        self._preview3d_sig = None
        win = self._preview3d_win
        win.show()
        win.setWindowState(win.windowState() & ~Qt.WindowMinimized)
        win.raise_()
        win.activateWindow()
        self._preview3d_tick()

    def _preview3d_car_id(self) -> str:
        key = self.selected_car_for_skin
        if not key:
            return ""
        info = self.project_data.get("cars", {}).get(key, {})
        return info.get("base_carid", "") or _split_project_key(key)[0]

    def _preview3d_roots(self) -> List[str]:
        roots: List[str] = []
        try:
            from core.settings import get_vehicles_dir, get_bundle_path
            vd = get_vehicles_dir()
            if vd:
                roots.append(os.path.dirname(os.path.normpath(vd)))
            bp = get_bundle_path()
            if bp:
                roots.append(bp)
        except Exception:
            pass
        try:
            from core.settings import get_beamng_install_path
            ip = get_beamng_install_path()
            if ip:
                roots += [ip, os.path.join(ip, "content")]
        except Exception:
            pass
        out: List[str] = []
        for r in roots:
            if r and r not in out and os.path.isdir(r):
                out.append(r)
        return out

    def _preview3d_resolve(self, value: str) -> Optional[str]:
        if not value or not isinstance(value, str):
            return None
        if os.path.isfile(value):
            return value
        cache = self.__dict__.setdefault("_preview3d_resolve_cache", {})
        if value in cache and (cache[value] is None or os.path.isfile(cache[value])):
            return cache[value]
        rel = value.replace("\\", "/").lstrip("/")
        found: Optional[str] = None
        roots = self._preview3d_roots()
        for r in roots:
            p = os.path.join(r, *rel.split("/"))
            if os.path.isfile(p):
                found = p
                break
        if found is None:
            parts = rel.split("/")
            if len(parts) >= 3 and parts[0].lower() == "vehicles":
                car = parts[1]
                for r in roots:
                    for zp in (os.path.join(r, "vehicles", car + ".zip"),
                               os.path.join(r, "content", "vehicles", car + ".zip")):
                        if not os.path.isfile(zp):
                            continue
                        try:
                            with zipfile.ZipFile(zp) as zf:
                                want = rel.lower()
                                member = next((n for n in zf.namelist()
                                               if n.replace("\\", "/").lstrip("/").lower() == want), None)
                                if member is None:
                                    continue
                                out_dir = os.path.join(tempfile.gettempdir(), "beamskin_preview_game", car)
                                os.makedirs(out_dir, exist_ok=True)
                                dest = os.path.join(out_dir, os.path.basename(rel))
                                with zf.open(member) as src, open(dest, "wb") as dst:
                                    dst.write(src.read())
                                found = dest
                                break
                        except (OSError, zipfile.BadZipFile) as exc:
                            print(f"[DEBUG] _preview3d_resolve: {zp!r}: {exc}")
                    if found:
                        break
        cache[value] = found
        return found

    def _preview3d_colorable_opacity(self) -> str:
        car = self._preview3d_car_id()
        if not car:
            return ""
        cache = self.__dict__.setdefault("_preview3d_opacity_cache", {})
        if car in cache and cache[car]:
            return cache[car]
        candidates: List[str] = []
        try:
            from core.settings import get_vehicles_dir, get_bundle_path
            vroots = [get_vehicles_dir(), os.path.join(get_bundle_path(), "vehicles")]
        except Exception:
            vroots = []
        dirs: List[str] = []
        for vr in vroots:
            cd = os.path.join(vr or "", car)
            if os.path.isdir(cd):
                dirs.append(cd)
                try:
                    dirs += [os.path.join(cd, d) for d in os.listdir(cd)
                             if os.path.isdir(os.path.join(cd, d))]
                except OSError:
                    pass
        for d in dirs:
            for fn in ("skin.materials.json", "materials.json"):
                fp = os.path.join(d, fn)
                if not os.path.isfile(fp):
                    continue
                try:
                    with open(fp, encoding="utf-8") as f:
                        data = json.loads(re.sub(r",(\s*[}\]])", r"\1", f.read()))
                except Exception:
                    continue
                for mat in data.values():
                    if not isinstance(mat, dict):
                        continue
                    for st in mat.get("Stages", []) or []:
                        if isinstance(st, dict) and isinstance(st.get("opacityMap"), str) \
                                and st.get("colorPaletteMap"):
                            candidates.append(st["opacityMap"])
        candidates.append(f"/vehicles/{car}/{car}_main_alt_c.data.png")
        for value in candidates:
            if self._preview3d_resolve(value):
                cache[car] = value
                return value
        return ""

    def _preview3d_stage(self) -> Optional[Dict[str, Any]]:
        import re

        def card_stage(card, variant: bool = False) -> Optional[Dict[str, Any]]:
            if card.get("apply_to_glass"):
                return None
            colorable = card["colorable_toggle"].isChecked()
            suffix = "_2" if variant else ""
            base = card.get(("data_map_path" if colorable else "dds_path") + suffix, "")
            if not base:
                return None
            stage: Dict[str, Any] = {"baseColorMap": base}
            if colorable:
                palette = card.get("color_map_path" + suffix, "")
                if not palette:
                    return None
                stage["colorPaletteMap"] = palette
            for key, src in (("opacityMap", "opacity_map_path"),
                             ("opacityDetailMap", "opacity_detail_map_path"),
                             ("roughnessDetailMap", "roughness_detail_map_path"),
                             ("metallicDetailMap", "metallic_detail_map_path")):
                value = card.get(src + suffix, "") or (card.get(src, "") if variant else "")
                if value:
                    stage[key] = value
            if colorable and "opacityMap" not in stage:
                opacity = self._preview3d_colorable_opacity()
                if opacity:
                    stage["opacityMap"] = opacity
            stage["diffuseMapUseUV"] = 1 if card["diffuse_uv_toggle"].isChecked() else 0
            scale_txt = card.get("ds_entry_2", card["ds_entry"]).text().strip() if variant \
                else card["ds_entry"].text().strip()
            if not scale_txt and variant:
                scale_txt = card["ds_entry"].text().strip()
            if scale_txt:
                nums = [float(v) for v in re.split(r"[,;\sx]+", scale_txt) if v]
                if len(nums) >= 2:
                    stage["detailScale"] = [nums[0], nums[1]]
                elif len(nums) == 1:
                    stage["detailScale"] = [nums[0], nums[0]]
            for src, key in (("metallic_factor", "metallicFactor"),
                             ("roughness_factor", "roughnessFactor"),
                             ("clear_coat_factor", "clearCoatFactor"),
                             ("clear_coat_roughness_factor", "clearCoatRoughnessFactor"),
                             ("retroreflectivity", "retroreflectivity")):
                entry = card["factor_entries"].get(src)
                if entry is not None and entry.text().strip():
                    stage[key] = float(entry.text().strip())
            return stage

        cards = list(getattr(self, "_custom_layer_cards", None) or [])
        for top_i in range(len(cards) - 1, -1, -1):
            try:
                top = card_stage(cards[top_i])
                variant_top = card_stage(cards[top_i], variant=True)
            except (ValueError, KeyError, RuntimeError, AttributeError):
                continue
            if top is None:
                continue
            under: List[Dict[str, Any]] = []
            variant_under: List[Dict[str, Any]] = []
            try:
                base_dds = getattr(self, "_dds_path", "")
                if base_dds and not self._colorable_toggle.isChecked():
                    under.append({"baseColorMap": base_dds, "_alphaOpacity": True})
                variant_dds = getattr(self, "_dds_path_2", "")
                if variant_dds and not self._colorable_toggle.isChecked():
                    variant_under.append({"baseColorMap": variant_dds, "_alphaOpacity": True})
            except RuntimeError:
                pass
            for card in cards[:top_i]:
                try:
                    low = card_stage(card)
                    variant_low = card_stage(card, variant=True)
                except (ValueError, KeyError, RuntimeError, AttributeError):
                    continue
                if low and "colorPaletteMap" not in low \
                        and low.get("diffuseMapUseUV") == top.get("diffuseMapUseUV"):
                    under.append(low)
                if variant_low and "colorPaletteMap" not in variant_low \
                        and variant_low.get("diffuseMapUseUV") == top.get("diffuseMapUseUV"):
                    variant_under.append(variant_low)
            if under and "colorPaletteMap" not in top:
                top["_under"] = under
            if variant_top is not None:
                if variant_under and "colorPaletteMap" not in variant_top:
                    variant_top["_under"] = variant_under
                top["_variant"] = variant_top
            return top
        try:
            if (self._colorable_toggle.isChecked() and self._data_map_path
                    and self._color_map_path):
                stage = {"baseColorMap": self._data_map_path,
                         "colorPaletteMap": self._color_map_path}
                opacity = self._preview3d_colorable_opacity()
                if opacity:
                    stage["opacityMap"] = opacity
                variant_stage = {}
                if self._data_map_path_2 and self._color_map_path_2:
                    variant_stage = {
                        "baseColorMap": self._data_map_path_2,
                        "colorPaletteMap": self._color_map_path_2,
                    }
                    if opacity:
                        variant_stage["opacityMap"] = opacity
                    stage["_variant"] = variant_stage
                return stage
        except RuntimeError:
            pass
        return None

    def _preview3d_layers(self) -> List[Dict[str, Any]]:
        try:
            if self._colorable_toggle.isChecked() or not getattr(self, "_dds_path", ""):
                return []
        except RuntimeError:
            return []
        out: List[Dict[str, Any]] = []
        for card in list(getattr(self, "_custom_layer_cards", None) or []):
            try:
                if card.get("apply_to_glass"):
                    continue
                colorable = card["colorable_toggle"].isChecked()
                layer: Dict[str, Any] = {
                    "is_colorable": colorable,
                    "glowing": card["glow_toggle"].isChecked(),
                    "diffuse_map_use_uv": card["diffuse_uv_toggle"].isChecked(),
                    "apply_to_glass": False,
                }
                is_var = bool(card.get("is_var"))
                if colorable:
                    keys = ["data_map_path", "color_map_path"]
                    layer["roughness_map_path"] = card.get("roughness_map_path_clr", "")
                    layer["metallic_map_path"] = card.get("metallic_map_path_clr", "")
                    if is_var:
                        layer["roughness_map_path_2"] = card.get("roughness_map_path_clr_2", "")
                        layer["metallic_map_path_2"] = card.get("metallic_map_path_clr_2", "")
                else:
                    keys = ["dds_path", "roughness_map_path", "metallic_map_path"]
                keys += ["opacity_map_path", "normal_map_path", "opacity_detail_map_path",
                         "roughness_detail_map_path", "metallic_detail_map_path"]
                if layer["glowing"]:
                    keys.append("emissive_dds_path")
                for key in keys:
                    if card.get(key):
                        layer[key] = card[key]
                    if is_var and card.get(f"{key}_2"):
                        layer[f"{key}_2"] = card[f"{key}_2"]
                scale = card["ds_entry"].text().strip()
                if scale:
                    layer["detail_scale"] = scale
                if is_var and "ds_entry_2" in card and card["ds_entry_2"].text().strip():
                    layer["detail_scale_2"] = card["ds_entry_2"].text().strip()
                for key, entry in card["factor_entries"].items():
                    txt = entry.text().strip()
                    try:
                        value = float(txt) if txt else 0.0
                    except ValueError:
                        value = 0.0
                    layer[key] = int(value) if value == int(value) else value
            except (KeyError, RuntimeError, AttributeError):
                continue
            out.append(layer)
        return out

    def _preview3d_material_props(self) -> Dict[str, Any]:
        try:
            toggle = getattr(self, "_material_toggle", None)
            if toggle is None or not toggle.isChecked():
                return {}
            result: Dict[str, Any] = {}
            for mat_name, entries in (getattr(self, "material_properties_entries", None) or {}).items():
                stages: Dict[str, Dict] = {}
                for entry_key, widget in entries.items():
                    parts = entry_key.split("_", 2)
                    if len(parts) < 3:
                        continue
                    text = widget.text().strip()
                    if not text or text.lower() == "null":
                        value = None
                    else:
                        try:
                            value = max(0.0, min(1.0, float(text)))
                        except ValueError:
                            continue
                    stages.setdefault(f"stage_{parts[1]}", {})[parts[2]] = value
                if stages:
                    result[mat_name] = stages
            return result
        except RuntimeError:
            return {}

    def _preview3d_windows(self) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for card in list(getattr(self, "_custom_layer_cards", None) or []):
            try:
                if not card.get("apply_to_glass") or not card.get("glass_target"):
                    continue
                layer: Dict[str, Any] = {
                    "apply_to_glass": True,
                    "glass_target": card.get("glass_target", ""),
                    "glass_inside_mode": card.get("glass_inside_mode", "double_sided"),
                    "dds_path": card.get("dds_path", ""),
                }
                for key in ("opacity_map_path", "roughness_map_path", "metallic_map_path",
                            "normal_map_path", "opacity_detail_map_path",
                            "roughness_detail_map_path", "metallic_detail_map_path"):
                    if card.get(key):
                        layer[key] = card[key]
                scale = card["ds_entry"].text().strip()
                if scale:
                    layer["detail_scale"] = scale
                for src, entry in card["factor_entries"].items():
                    text = entry.text().strip()
                    if text:
                        layer[src] = float(text)
                if layer["glass_inside_mode"] == "custom":
                    layer["inside_dds_path"] = card.get("inside_dds_path", "")
                    layer["inside_opacity_map_path"] = card.get("inside_opacity_map_path", "")
                    layer["inside_material_mode"] = card.get("inside_material_mode", "same")
                    if layer["inside_material_mode"] == "independent":
                        for key in ("inside_roughness_map_path", "inside_metallic_map_path",
                                    "inside_normal_map_path"):
                            layer[key] = card.get(key, "")
                        factors = {}
                        for key, entry in card["inside_factor_entries"].items():
                            text = entry.text().strip()
                            factors[key] = float(text) if text else 0.0
                        layer["inside_factors"] = factors
                out.append(layer)
            except (ValueError, KeyError, RuntimeError, AttributeError):
                continue
        return out

    def _preview3d_tick(self):
        btn = self._preview3d_btn
        if btn is None:
            return
        want = not self._skin_card.isHidden()
        if btn.isHidden() == want:
            btn.setVisible(want)
        win = self._preview3d_win
        if win is None or not win.isVisible():
            return

        key = self.selected_car_for_skin
        carid = ""
        variant = ""
        if key:
            info = self.project_data.get("cars", {}).get(key, {})
            carid = info.get("base_carid", "") or _split_project_key(key)[0]
            variant = info.get("variant_suffix", "") or ""
        textures = [
            ("DDS", getattr(self, "_dds_path", "")),
            ("DDS (variant)", getattr(self, "_dds_path_2", "")),
            ("Color map", getattr(self, "_color_map_path", "")),
            ("Color map (variant)", getattr(self, "_color_map_path_2", "")),
            ("Data map", getattr(self, "_data_map_path", "")),
            ("Data map (variant)", getattr(self, "_data_map_path_2", "")),
        ]
        stage = self._preview3d_stage()
        windows = self._preview3d_windows()
        mat_props = self._preview3d_material_props()
        layers = self._preview3d_layers()
        sig = (carid, variant, tuple(path for _, path in textures),
               repr(sorted(stage.items())) if stage else "", repr(windows), repr(mat_props),
               repr(layers))
        if sig == self._preview3d_sig:
            return
        previous = self._preview3d_sig
        self._preview3d_sig = sig
        panel = win.panel
        if previous is None:
            panel.set_car(carid or None, force=True, variant=variant)
        elif previous[0] != carid or previous[1] != variant:
            panel.set_car(carid or None, force=True, variant=variant)
        panel.set_material_stage(stage, self._preview3d_resolve)
        panel.set_textures(textures)
        if hasattr(panel, "set_window_layers"):
            panel.set_window_layers(windows)
        if hasattr(panel, "set_material_overrides"):
            panel.set_material_overrides(mat_props)
        if hasattr(panel, "set_custom_layers"):
            panel.set_custom_layers(layers)
        win.setWindowTitle(f"3D Preview - {carid}" if carid else "3D Preview")

    def _mk_card(self) -> QFrame:
        f = QFrame()
        f.setObjectName("genFormCard")
        f.setStyleSheet(f"""
            QFrame#genFormCard {{
                background:{COLORS['card_bg']};
                border-radius:10px;
                border:1px solid {COLORS['border']};
            }}
        """)
        return f

    def _mk_btn(self, text: str, cmd, style: str = "primary",
                width: int = 120, height: int = 36,
                font_size: int = 12) -> QPushButton:
        btn = QPushButton(text)
        btn.setFont(font(font_size, "bold"))
        btn.setFixedHeight(height)
        btn.setCursor(Qt.PointingHandCursor)
        if style == "primary":
            fg, fgh = COLORS["accent"], COLORS["accent_hover"]
            tc = COLORS["accent_text"]
        elif style == "danger":
            fg  = COLORS.get("error",  "#e74c3c")
            fgh = COLORS.get("error_hover", "#c0392b")
            tc  = "white"
        else:
            fg, fgh = COLORS["card_bg"], COLORS["card_hover"]
            tc = COLORS["text"]
        btn.setStyleSheet(f"""
            QPushButton {{
                background:{fg};color:{tc};
                border-radius:8px;border:none;
                padding:4px 12px;
            }}
            QPushButton:hover {{ background:{fgh}; }}
            QPushButton:disabled {{ background:{COLORS['border']};color:{_muted()}; }}
        """)
        btn.clicked.connect(cmd)
        return btn

    def _mk_label(self, text: str, bold: bool = False) -> QLabel:
        lbl = QLabel(text)
        lbl.setFont(font(12, "bold" if bold else "normal"))
        lbl.setStyleSheet(_label_qss())
        return lbl

    def _entry_style(self) -> str:
        return f"""
            QLineEdit {{
                background:{COLORS['frame_bg']};
                color:{COLORS['text']};
                border:1px solid {COLORS['border']};
                border-radius:8px;
                padding:4px 10px;
            }}
            QLineEdit:focus {{ border-color:{COLORS.get('border_focus', COLORS['accent'])}; }}
            QLineEdit:read-only {{ background:{COLORS['card_bg']}; }}
            QLineEdit:disabled {{
                background:{COLORS['card_bg']};
                color:{_muted()};
                border-color:{COLORS['border']};
            }}
        """


    def _build_preset_row(self, kind: str, get_values: Callable[[], Dict[str, Any]],
                           apply_values: Callable[[Dict[str, Any]], None]) -> QWidget:
        row_widget = QWidget()
        row_widget.setStyleSheet("background:transparent;")
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        lbl = QLabel(t("project.preset"))
        lbl.setFont(font(9))
        lbl.setStyleSheet(_label_qss("text_secondary"))
        row.addWidget(lbl)

        name_entry = QLineEdit()
        name_entry.setFixedHeight(30)
        name_entry.setFont(font(10))
        name_entry.setStyleSheet(self._entry_style())
        name_entry.setPlaceholderText(t("project.preset_name_placeholder"))
        row.addWidget(name_entry, 1)

        _state = {"name": "", "source": ""}

        def _apply_loaded(name: str, source: str = _PRESET_SOURCE_USER):
            print(f"[DEBUG] _build_preset_row[{kind}]: loading {source} preset {name!r}")
            values = _load_preset(kind, name, source)
            if values is None:
                print(f"[DEBUG] _build_preset_row[{kind}]: load failed for {source}/{name!r}")
                self.show_notification(t("project.notification.preset_load_failed", name=name), "error")
                return
            apply_values(values)
            _state["name"] = name
            _state["source"] = source
            name_entry.setText(name)
            print(f"[DEBUG] _build_preset_row[{kind}]: loaded {source} preset {name!r} with {len(values)} value(s)")
            self.show_notification(t("project.notification.preset_loaded", name=name), "success")

        def _do_save():
            name = name_entry.text().strip()
            if not name:
                print(f"[DEBUG] _build_preset_row[{kind}]: save aborted — no preset name entered")
                self.show_notification(t("project.notification.preset_name_required"), "warning")
                return
            values = get_values()
            collides = name in _BUILTIN_PRESETS.get(kind, {})
            if _save_preset(kind, name, values):
                _state["name"] = name
                _state["source"] = _PRESET_SOURCE_USER
                print(f"[DEBUG] _build_preset_row[{kind}]: saved user preset {name!r} with {len(values)} value(s)")
                if collides:
                    self.show_notification(
                        t("project.notification.preset_saved_alongside_builtin", name=name), "success"
                    )
                else:
                    self.show_notification(t("project.notification.preset_saved", name=name), "success")
            else:
                print(f"[DEBUG] _build_preset_row[{kind}]: save FAILED for {name!r}")
                self.show_notification(t("project.notification.preset_save_failed", name=name), "error")

        def _do_open_picker():
            self._open_preset_picker(kind, on_load=_apply_loaded)

        def _get_name() -> str:
            return _state["name"]

        def _get_source() -> str:
            return _state["source"]

        def _set_name(name: str, source: str = ""):
            name = (name or "").strip()
            _state["name"] = name
            _state["source"] = _resolve_preset_source(kind, name, source) if name else ""
            name_entry.setText(name)

        def _forget_name():
            if _state["name"]:
                print(f"[DEBUG] _build_preset_row[{kind}]: value hand-edited — "
                      f"forgetting preset {_state['source']}/{_state['name']!r}")
            _state["name"] = ""
            _state["source"] = ""
            name_entry.clear()


        load_btn = self._mk_btn(t("common.load"), _do_open_picker, "primary",
                                 width=64, height=30, font_size=10)
        load_btn.setStyleSheet(f"""
            QPushButton {{
                background:transparent;color:{COLORS['text']};
                border-radius:8px;border:1px solid {COLORS['border']};
                padding:4px 12px;
            }}
            QPushButton:hover {{ background:{COLORS['card_hover']};border-color:{COLORS['accent']}; }}
        """)
        save_btn = self._mk_btn(t("common.save"), _do_save, "primary",
                                 width=64, height=30, font_size=10)

        row.addWidget(save_btn)
        row.addWidget(load_btn)

        row_widget.preset_name        = _get_name
        row_widget.preset_source      = _get_source
        row_widget.set_preset_name    = _set_name
        row_widget.forget_preset_name = _forget_name
        return row_widget

    def _open_preset_picker(self, kind: str, on_load: Callable[[str, str], None]):
        n_builtin = len(_list_presets(kind, _PRESET_SOURCE_BUILTIN))
        n_user    = len(_list_presets(kind, _PRESET_SOURCE_USER))
        print(f"[DEBUG] _open_preset_picker: kind={kind!r} builtin={n_builtin} user={n_user}")

        _tab = {"source": _PRESET_SOURCE_USER if n_user else _PRESET_SOURCE_BUILTIN}

        dlg = QDialog(self.window())
        dlg.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        dlg.setModal(True)
        dlg.setFixedWidth(420)
        dlg.setStyleSheet(f"""
            QDialog {{
                background: {COLORS['frame_bg']};
                border: 1px solid {COLORS['border']};
                border-radius: 14px;
            }}
        """)

        root = QVBoxLayout(dlg)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(16)

        title_lbl = QLabel(t("project.preset_picker_title"))
        title_lbl.setFont(font(14, "bold"))
        title_lbl.setStyleSheet(_label_qss())
        root.addWidget(title_lbl)
        root.addWidget(self._sb_section_divider())

        panel = QFrame()
        panel.setObjectName("presetPanel")
        panel.setStyleSheet(f"""
            QFrame#presetPanel {{
                background:{COLORS['card_bg']};
                border:1px solid {COLORS['border']};
                border-radius:10px;
            }}
        """)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(10, 10, 10, 10)
        panel_layout.setSpacing(8)

        tab_row = QHBoxLayout()
        tab_row.setContentsMargins(0, 0, 0, 0)
        tab_row.setSpacing(6)

        def _tab_qss(active: bool) -> str:
            if active:
                return f"""
                    QPushButton {{
                        background:{COLORS['accent']};color:{COLORS.get('accent_text', '#000')};
                        border:1px solid {COLORS['accent']};border-radius:8px;
                        padding:4px 12px;font-weight:bold;
                    }}
                """
            return f"""
                QPushButton {{
                    background:transparent;color:{COLORS['text']};
                    border:1px solid {COLORS['border']};border-radius:8px;
                    padding:4px 12px;
                }}
                QPushButton:hover {{ background:{COLORS['card_hover']};border-color:{COLORS['accent']}; }}
            """

        tab_btns: Dict[str, QPushButton] = {}
        for _src, _label_key in (
            (_PRESET_SOURCE_BUILTIN, "project.preset_tab_builtin"),
            (_PRESET_SOURCE_USER,    "project.preset_tab_yours"),
        ):
            _b = QPushButton()
            _b.setCheckable(True)
            _b.setFixedHeight(30)
            _b.setFont(font(10))
            _b.setCursor(Qt.PointingHandCursor)
            tab_btns[_src] = _b
            tab_row.addWidget(_b, 1)
        panel_layout.addLayout(tab_row)

        def _refresh_tab_buttons():
            counts = {
                _PRESET_SOURCE_BUILTIN: len(_list_presets(kind, _PRESET_SOURCE_BUILTIN)),
                _PRESET_SOURCE_USER:    len(_list_presets(kind, _PRESET_SOURCE_USER)),
            }
            titles = {
                _PRESET_SOURCE_BUILTIN: t("project.preset_tab_builtin"),
                _PRESET_SOURCE_USER:    t("project.preset_tab_yours"),
            }
            for s, b in tab_btns.items():
                b.setText(f"{titles[s]} ({counts[s]})")
                is_active = (s == _tab["source"])
                b.setChecked(is_active)
                b.setStyleSheet(_tab_qss(is_active))

        search_entry = QLineEdit()
        search_entry.setPlaceholderText(t("common.search_preset"))
        search_entry.setClearButtonEnabled(True)
        search_entry.setFixedHeight(30)
        search_entry.setFont(font(11))
        search_entry.setStyleSheet(f"""
            QLineEdit {{
                background:{COLORS['frame_bg']};
                color:{COLORS['text']};
                border:1px solid {COLORS['border']};
                border-radius:8px;
                padding:4px 10px;
            }}
            QLineEdit:focus {{ border-color:{COLORS.get('border_focus', COLORS['accent'])}; }}
        """)
        panel_layout.addWidget(search_entry)

        list_area = QScrollArea()
        list_area.setObjectName("presetListFrame")
        list_area.setWidgetResizable(True)
        list_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        list_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        list_area.setMinimumHeight(_PRESET_LIST_MIN_HEIGHT)
        list_area.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        list_area.setStyleSheet("""
            QScrollArea#presetListFrame{background:transparent;border:none;}
            QScrollArea#presetListFrame>QWidget>QWidget{background:transparent;}
        """)
        list_inner = QWidget()
        list_inner.setStyleSheet("background:transparent;")
        list_layout = QVBoxLayout(list_inner)
        list_layout.setContentsMargins(0, 0, 0, 0)
        list_layout.setSpacing(8)
        list_layout.setAlignment(Qt.AlignTop)

        def _rebuild_rows():
            while list_layout.count():
                item = list_layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            active_source = _tab["source"]
            _refresh_tab_buttons()

            current_names = _list_presets(kind, active_source)
            query = search_entry.text().strip().lower()
            if query:
                current_names = [n for n in current_names if query in n.lower()]

            if not current_names:
                if query:
                    msg = t("project.no_presets_match")
                elif active_source == _PRESET_SOURCE_USER:
                    msg = t("project.no_presets_saved")
                else:
                    msg = t("project.no_builtin_presets")
                empty = QLabel(msg)
                empty.setFont(font(11))
                empty.setStyleSheet(_label_qss("text_secondary"))
                empty.setWordWrap(True)
                list_layout.addWidget(empty)
                return

            for preset_name in current_names:
                entry_row = QFrame()
                entry_row.setFixedHeight(48)
                entry_row.setStyleSheet(
                    f"QFrame{{background:{COLORS.get('sidebar_bg', COLORS['card_bg'])};"
                    f"border:1px solid {COLORS['border']};border-radius:10px;}}"
                )
                er = QHBoxLayout(entry_row)
                er.setContentsMargins(10, 6, 10, 6)
                er.setSpacing(8)

                name_lbl = QLabel(preset_name)
                name_lbl.setFont(font(11))
                name_lbl.setStyleSheet(_label_qss())
                er.addWidget(name_lbl, 1)

                def _make_load(n=preset_name, s=active_source):
                    def _run():
                        on_load(n, s)
                        dlg.accept()
                    return _run

                def _make_delete(n=preset_name, s=active_source):
                    def _run():
                        print(f"[DEBUG] _open_preset_picker[{kind}]: deleting {s}/{n!r}")
                        if _delete_preset(kind, n, s):
                            self.show_notification(
                                t("project.notification.preset_deleted", name=n), "success"
                            )
                            _rebuild_rows()
                        else:
                            self.show_notification(
                                t("project.notification.preset_delete_failed", name=n), "error"
                            )
                    return _run

                row_load_btn = self._mk_btn(t("common.load"), _make_load(), "primary",
                                             width=64, height=28, font_size=10)
                row_load_btn.setStyleSheet(f"""
                    QPushButton {{
                        background:transparent;color:{COLORS['text']};
                        border-radius:8px;border:1px solid {COLORS['border']};
                        padding:4px 12px;
                    }}
                    QPushButton:hover {{ background:{COLORS['card_hover']};border-color:{COLORS['accent']}; }}
                """)
                row_del_btn  = self._mk_btn(t("common.delete"), _make_delete(), "danger",
                                             width=70, height=28, font_size=10)
                er.addWidget(row_load_btn)
                if active_source == _PRESET_SOURCE_USER:
                    er.addWidget(row_del_btn)

                list_layout.addWidget(entry_row)

        search_entry.textChanged.connect(lambda _txt: _rebuild_rows())

        def _switch_tab(source: str):
            if _tab["source"] == source:
                tab_btns[source].setChecked(True)
                return
            _tab["source"] = source
            _rebuild_rows()

        for _s, _b in tab_btns.items():
            _b.clicked.connect(lambda _checked=False, s=_s: _switch_tab(s))

        _rebuild_rows()

        list_area.setWidget(list_inner)
        panel_layout.addWidget(list_area, 1)
        root.addWidget(panel, 1)

        close_btn = self._mk_btn(t("common.close"), lambda: dlg.reject(), "secondary", height=34)
        close_btn.setStyleSheet(f"""
            QPushButton {{
                background:transparent;color:{COLORS['text']};
                border-radius:8px;border:1px solid {COLORS['border']};
                padding:4px 12px;
            }}
            QPushButton:hover {{ background:{COLORS['card_hover']};border-color:{COLORS['accent']}; }}
        """)
        root.addWidget(close_btn)

        dlg.adjustSize()
        pg = self.window().geometry()
        dlg.move(
            pg.x() + (pg.width()  - dlg.width())  // 2,
            pg.y() + (pg.height() - dlg.height()) // 2,
        )
        dlg.exec()
