from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from core.model_preview import material as material_mod


class _Job(QRunnable):
    def __init__(self, owner: "PreviewJobs", kind: str, token: int, fn: Callable):
        super().__init__()
        self.setAutoDelete(True)
        self._owner, self._kind, self._token, self._fn = owner, kind, token, fn

    def run(self):
        if not self._owner.is_current(self._kind, self._token):
            return
        try:
            result, error = self._fn(), ""
        except Exception as e:
            import traceback
            traceback.print_exc()
            try:
                from core.user_errors import describe
                result, error = None, describe(e)
            except Exception:
                result, error = None, f"{type(e).__name__}: {e}"
        self._owner.finished.emit(self._kind, self._token, result, error)


class PreviewJobs(QObject):
    finished = Signal(str, int, object, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._side = QThreadPool(self)
        self._side.setMaxThreadCount(1)
        self._tokens: dict[str, int] = {}

    def submit(self, kind: str, fn: Callable, priority: int = 0, side: bool = False) -> int:
        token = self._tokens.get(kind, 0) + 1
        self._tokens[kind] = token
        (self._side if side else self._pool).start(_Job(self, kind, token, fn), priority)
        return token

    def is_current(self, kind: str, token: int) -> bool:
        return self._tokens.get(kind) == token

    def cancel(self, kind: str) -> None:
        self._tokens[kind] = self._tokens.get(kind, 0) + 1


def texture_job(stage, resolve, path, full, load_image, cached, variant_texture=False):
    if stage:
        files = material_mod.stage_files(stage, resolve)
        stamp = material_mod.stage_stamp(files)
        if cached is not None and cached[0] == stamp and cached[1] == full:
            cached_materials = cached[2]
            if isinstance(cached_materials, material_mod.PreviewMaterialSet):
                material = material_mod.apply_factors(
                    cached_materials.base,
                    {key: value for key, value in stage.items() if key != "_variant"},
                )
                variant_stage = stage.get("_variant")
                variant = cached_materials.variant
                if variant is not None and isinstance(variant_stage, dict):
                    variant = material_mod.apply_factors(variant, variant_stage)
                return "material", material_mod.PreviewMaterialSet(material, variant), stamp, full
            return "material", material_mod.apply_factors(cached_materials, stage), stamp, full
        variant_stage = stage.get("_variant")
        base_stage = {key: value for key, value in stage.items() if key != "_variant"}
        mat = material_mod.build_material(
            base_stage, resolve, lambda p: load_image(p, full), full)
        if mat is not None:
            variant = None
            if isinstance(variant_stage, dict):
                variant = material_mod.build_material(
                    variant_stage, resolve, lambda p: load_image(p, full), full)
            if variant is not None:
                mat = material_mod.PreviewMaterialSet(mat, variant)
            return "material", mat, stamp, full
    from core.model_preview import mip_cache
    if variant_texture:
        image = load_image(path, full) if path else None
        if image is None or image.isNull():
            raise ValueError(f"Could not decode variant texture {path!r}")
        mip_cache.put(image)
        return "variant-image", image, None, full
    img = load_image(path, full) if path else None
    if img is not None and not img.isNull():
        mip_cache.put(img)
    return "image", img, None, full


def sources_job(carid, extra_roots=(), variant=""):
    from core.model_preview.sources import collect_sources
    return collect_sources(carid, tuple(extra_roots), variant)


LAYERED_TEXTURE_CAP = 1024

DECODE_WORKERS = max(2, min(8, (os.cpu_count() or 4) - 2))


def parallel_map(fn: Callable, items, workers: int = DECODE_WORKERS) -> list:
    items = list(items)
    if len(items) <= 1 or workers <= 1:
        return [fn(item) for item in items]
    with ThreadPoolExecutor(max_workers=min(workers, len(items)), thread_name_prefix="preview-decode") as pool:
        return list(pool.map(fn, items))


_FAILED = object()


def _try(fn, arg):
    try:
        return fn(arg)
    except Exception:
        return _FAILED


def _texture_files(defs, vfs, extra_vpaths=()) -> list:
    from core.model_preview import bng_material
    vpaths: list = []
    bng_material.load_materials(defs, vfs, lambda vpath: vpaths.append(vpath))
    files: list = []
    for vpath in list(dict.fromkeys(list(vpaths) + list(extra_vpaths))):
        try:
            path = vfs.extract(vpath)
        except (OSError, KeyError):
            continue
        if path:
            files.append(path)
    return list(dict.fromkeys(files))


class LegacyMaterials(dict):
    partial = False


_FITTED: dict = {}
_FITTED_LOCK = __import__("threading").Lock()


def _stamp(path: str):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (path, st.st_mtime_ns, st.st_size)


def surface_job(model, defs, vfs, load_image, paint=None, layered=False, full=False, skin_template=None):
    from core.model_preview import bng_material
    from PySide6.QtCore import Qt as _Qt

    from core.model_preview import mip_cache

    decoded: dict = {}

    def load_path(path):
        if path not in decoded:
            decoded[path] = load_image(path, False)
        return decoded[path]

    if not layered:
        legacy = LegacyMaterials(material_mod.build_surface_materials(defs, vfs, load_path, paint))
        return model, legacy, {}, {}

    cap = 2048 if full else LAYERED_TEXTURE_CAP
    scaled: dict = {}

    def fit(image):
        if image is None or image.isNull():
            return None
        if max(image.width(), image.height()) > cap:
            image = image.scaled(cap, cap, _Qt.KeepAspectRatio, _Qt.SmoothTransformation)
        return image

    files = _texture_files(defs, vfs)
    stamps = {path: _stamp(path) for path in files}
    with _FITTED_LOCK:
        previous = dict(_FITTED)
    for path in files:
        key = stamps[path]
        if key is not None and (key, cap) in previous:
            scaled[path] = previous[(key, cap)]
    todo = [path for path in files if path not in scaled]
    for path, image in zip(todo, parallel_map(lambda f: _try(lambda p: load_image(p, False), f), todo)):
        if image is not _FAILED:
            decoded[path] = image
    ready = [path for path in todo if path in decoded]
    for path, image in zip(ready, parallel_map(lambda p: fit(decoded[p]), ready)):
        scaled[path] = image
    parallel_map(lambda img: mip_cache.put(img), [scaled[p] for p in ready if scaled.get(p) is not None])

    def load_vpath(vpath):
        try:
            path = vfs.extract(vpath)
        except (OSError, KeyError):
            return None
        if path in scaled:
            return scaled[path]
        image = fit(load_path(path) if path else None)
        scaled[path] = image
        return image

    loaded = bng_material.load_materials(defs, vfs, load_vpath)
    try:
        from core.model_preview.license_plate import apply_plates
        apply_plates(loaded, defs, vfs, model)
    except Exception as e:
        print(f"[WARNING] model_preview: licence plates: {type(e).__name__}: {e}")

    missing = {key: d for key, d in defs.items() if key not in loaded}
    legacy = LegacyMaterials(material_mod.build_surface_materials(missing, vfs, load_path, paint))

    def would_build(stage) -> bool:
        try:
            for map_key in ("baseColorMap", "normalMap", "roughnessMap", "metallicMap"):
                vpath = stage.get(map_key)
                if not vpath:
                    continue
                try:
                    path = vfs.extract(vpath)
                except (OSError, KeyError):
                    continue
                if not path:
                    continue
                image = decoded[path] if path in decoded else (scaled[path] if path in scaled else load_path(path))
                if image is not None and not image.isNull():
                    return True
            return material_mod._has_color_factor(stage)
        except Exception:
            return False

    for key, definition in defs.items():
        stage = definition.get("stage")
        if key in loaded and stage and would_build(stage):
            legacy.setdefault(key, None)
    legacy.partial = True

    templates = {}
    if skin_template:
        from core.model_preview import skin_template as tpl_mod
        carid, variant, variant_keys = skin_template
        dirs = tpl_mod.template_dirs(carid, variant)
        variant_dir = dirs[1] if variant and len(dirs) > 1 else None
        try:
            templates = tpl_mod.template_materials(dirs, carid, vfs, load_vpath, variant_keys, variant_dir)
        except Exception as e:
            print(f"[WARNING] model_preview: skin template: {type(e).__name__}: {e}")
        print(f"[DEBUG] model_preview: skin template {dirs} -> {sorted(templates)}")

    fitted = {}
    for path, image in scaled.items():
        key = stamps.get(path) or _stamp(path)
        if key is not None and image is not None:
            fitted[(key, cap)] = image
    with _FITTED_LOCK:
        _FITTED.clear()
        _FITTED.update(fitted)
    return model, legacy, loaded, templates


def configs_job(carid: str, thumb_size=(160, 90), variant: str = ""):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    from core.model_preview import configs

    entries = configs.for_variant(configs.list_configs(carid), carid, variant)
    images = {}
    tw, th = thumb_size
    for key, data in configs.thumbnails(entries).items():
        image = QImage()
        if not image.loadFromData(data):
            continue
        image = image.scaled(tw, th, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        x, y = max(0, (image.width() - tw) // 2), max(0, (image.height() - th) // 2)
        images[key] = image.copy(x, y, tw, th)
    return carid, entries, images
