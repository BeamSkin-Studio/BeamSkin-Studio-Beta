from __future__ import annotations

import os
import threading
import weakref
from concurrent.futures import Future, ThreadPoolExecutor
from functools import partial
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
        self._queues: dict[str, QThreadPool] = {}
        self._tokens: dict[str, int] = {}

    def submit(self, kind: str, fn: Callable, priority: int = 0, queue: str = "car") -> int:
        token = self._tokens.get(kind, 0) + 1
        self._tokens[kind] = token
        pool = self._queues.get(queue)
        if pool is None:
            pool = self._queues[queue] = QThreadPool(self)
            pool.setMaxThreadCount(1)
        pool.start(_Job(self, kind, token, fn), priority)
        return token

    def is_current(self, kind: str, token: int) -> bool:
        return self._tokens.get(kind) == token

    def cancel(self, kind: str) -> None:
        self._tokens[kind] = self._tokens.get(kind, 0) + 1

    def finish(self, ms: int) -> None:
        for kind in self._tokens:
            self.cancel(kind)
        for pool in self._queues.values():
            pool.clear()
            pool.waitForDone(ms)


def _prepare_material_chains(material, cap) -> None:
    from PySide6.QtGui import QImage
    from core.model_preview import mip_cache
    parts = (material.base, material.variant) if isinstance(material, material_mod.PreviewMaterialSet) \
        else (material,)
    for part in parts:
        if part is None:
            continue
        for name, image_cap in (("albedo", cap), ("detail", min(1024, cap)), ("palette", cap),
                                ("surface", cap), ("under", cap), ("mask", cap)):
            image = getattr(part, name, None)
            if (isinstance(image, QImage) and not image.isNull()
                    and image.format() == QImage.Format_RGBA8888
                    and max(image.width(), image.height()) <= image_cap
                    and not mip_cache.has(image)):
                mip_cache.put(image)


def drawn_image(path, full, load_image, cap, red=False, opaque=False):
    from core.model_preview.block_texture import LoneBlocks, open_blocks, open_values

    takes_data = getattr(load_image, "takes_data", False)
    if opaque and takes_data:
        load_image = partial(load_image, opaque=True)

    def read():
        with open(path, "rb") as f:
            return f.read()

    dds = path.lower().endswith(".dds")
    if (not cap or not dds and not (red and path.lower().endswith(".png"))
            or not takes_data):
        return load_image(path, full)
    try:
        data = read()
    except OSError:
        return load_image(path, full)

    def decode():
        return _fit(load_image(path, full), cap)
    image = open_blocks(data, cap, read, decode, cap) if dds else open_values(data, cap, read, decode)
    if opaque and isinstance(image, LoneBlocks):
        image.opaque = True
    if image is None:
        image = load_image(path, full, data)
    return image if image is not None else load_image(path, full)


def _on_white(image):
    from PySide6.QtGui import QImage
    from core.base_map import on_white
    from core.model_preview.mip_cache import as_rgba
    import numpy as np
    if not isinstance(image, QImage):
        return image
    rgba = image if image.format() == QImage.Format_RGBA8888 else as_rgba(image)
    width, height = rgba.width(), rgba.height()
    white = on_white(np.frombuffer(rgba.constBits(), np.uint8).reshape(height, rgba.bytesPerLine())[:, :width * 4]
                     .reshape(height, width, 4))
    return image if white is None else QImage(white, width, height, width * 4, QImage.Format_RGBA8888)


class UserPictures:

    def __init__(self, load_image: Callable):
        self._load_image, self._lock = load_image, threading.Lock()
        self._open = weakref.WeakValueDictionary()
        self._coming: dict = {}

    def get(self, path, full, cap, red=False, base=False):
        stamp, png = _stamp(path), path.lower().endswith(".png")
        key = (stamp or path, full, cap, red and png, base and png)
        with self._lock:
            image, coming = self._open.get(key), self._coming.get(key)
            first = image is None and coming is None
            if first:
                coming = self._coming[key] = Future()
        if image is not None:
            return image
        if not first:
            return coming.result()
        try:
            image = drawn_image(path, full, self._load_image, cap, red, opaque=path.lower().endswith(".dds"))
            if image is None or image.isNull():
                image = None
            else:
                if base and png:
                    image = _on_white(image)
                from core.model_preview import mip_cache
                mip_cache.put(image)
            coming.set_result(image)
            return image
        except BaseException as e:
            coming.set_exception(e)
            raise
        finally:
            with self._lock:
                if image is not None and stamp is not None:
                    self._open[key] = image
                del self._coming[key]


def _skin_image(path, full, pictures, cap):
    image = pictures.get(path, full, cap, base=True)
    if getattr(image, "channels", 4) < 4:
        from core.model_preview import mip_cache
        image = image.picture()
        if image is not None:
            mip_cache.put(image)
    return image


def texture_job(stage, resolve, skins, full, load_image, cached, pictures, known=(None, None), upload_cap=None):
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
            if upload_cap:
                _prepare_material_chains(mat, upload_cap)
            return "material", mat, stamp, full
    images = list(known)
    missing = [i for i, path in enumerate(skins) if path and images[i] is None]
    for i, image in zip(missing, parallel_map(
            lambda i: _skin_image(skins[i], full, pictures, upload_cap), missing)):
        images[i] = image
    return "skins", tuple(images), None, full


def sources_job(carid, extra_roots=(), variant=""):
    from core.model_preview.sources import collect_sources
    return collect_sources(carid, tuple(extra_roots), variant)


def rest_job(model, rest, wanted):
    from core.model_preview.dae_geometry import Cancelled
    from core.model_preview.gc_pause import gc_paused, resume
    from gui.components.viewport_common import group_bounds
    resume()
    try:
        with gc_paused():
            full = rest(wanted)
            return model, full, group_bounds(full)
    except Cancelled:
        return None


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


def texture_vpaths(defs, vfs) -> list:
    from core.model_preview import bng_material
    vpaths: list = []
    bng_material.load_materials(defs, vfs, lambda vpath: vpaths.append(vpath))
    return list(dict.fromkeys(vpaths))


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


_COMING: dict = {}
_COMING_LOCK = __import__("threading").Lock()
_TEXTURE_POOL = [None]
_AHEAD_POOL = [None]


def _again(vfs, vpath) -> Callable:
    source = vfs.shape_file(vpath)
    if hasattr(source, "read"):
        return source.read

    def read():
        with open(source, "rb") as f:
            return f.read()
    return read


def _fitted_texture(vfs, vpath, cap, load_image) -> tuple:
    from core.model_preview import mip_cache
    from core.model_preview.block_texture import open_blocks

    def used_before(stamp):
        with _FITTED_LOCK:
            return _FITTED.get((stamp, cap)) if stamp is not None else None

    try:
        if vpath.lower().endswith((".dds", ".png")) and getattr(load_image, "takes_data", False):
            path, stamp = vfs.place(vpath), (vfs.stamp(vpath), tuple(vfs.version(vpath)))
            image = used_before(stamp)
            if image is not None:
                return path, stamp, image, True
            data = vfs.read(vpath)
            again = _again(vfs, vpath)
            image = open_blocks(data, cap, again,
                                lambda: _fit(load_image(path, False, again()), cap))
            if image is not None:
                data = None
                mip_cache.put(image)
                return path, stamp, image, False
            image = _try(lambda p: load_image(p, False, data), path)
            data = None
            if image is not None and image is not _FAILED:
                image = _fit(image, cap)
                if image is not None:
                    mip_cache.put(image)
                return path, stamp, image, False
        path = vfs.extract(vpath)
    except (OSError, KeyError):
        return None, None, None, False
    if not path:
        return None, None, None, False
    stamp = _stamp(path)
    image = used_before(stamp)
    if image is not None:
        return path, stamp, image, True
    image = _try(lambda p: load_image(p, False), path)
    if image is _FAILED:
        return path, stamp, _FAILED, False
    image = _fit(image, cap)
    if image is not None:
        mip_cache.put(image)
    return path, stamp, image, False


def _fit(image, cap):
    from PySide6.QtCore import Qt
    if image is None or image.isNull():
        return None
    if max(image.width(), image.height()) > cap:
        image = image.scaled(cap, cap, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return image


def _coming(vfs, vpath, cap, load_image):
    try:
        key = (vfs.stamp(vpath), cap, load_image)
    except KeyError:
        return None
    with _COMING_LOCK:
        future = _COMING.get(key)
        if future is None or future.cancelled():
            if _TEXTURE_POOL[0] is None:
                _TEXTURE_POOL[0] = ThreadPoolExecutor(DECODE_WORKERS, thread_name_prefix="preview-decode")
            future = _COMING[key] = _TEXTURE_POOL[0].submit(_fitted_texture, vfs, vpath, cap, load_image)
        return future


def forget_textures() -> None:
    with _COMING_LOCK:
        for future in _COMING.values():
            future.cancel()
        _COMING.clear()


def texture_cap(full: bool) -> int:
    return 2048 if full else LAYERED_TEXTURE_CAP


def template_vpaths(carid: str, variant: str, vfs) -> list:
    from core.model_preview import skin_template as tpl_mod
    vpaths: list = []
    try:
        dirs = tpl_mod.template_dirs(carid, variant)
        tpl_mod.template_materials(dirs, carid, vfs, vpaths.append, (),
                                   dirs[1] if variant and len(dirs) > 1 else None, quiet=True)
    except Exception:
        return []
    return vpaths


def start_textures(vfs, find_vpaths, load_image, full=False, wanted=lambda: True) -> None:
    def run():
        try:
            for vpath in find_vpaths() if wanted() else ():
                if not wanted():
                    return
                _coming(vfs, vpath, texture_cap(full), load_image)
        except Exception as e:
            print(f"[DEBUG] model_preview: no head start for the textures: {type(e).__name__}: {e}")

    with _COMING_LOCK:
        if _AHEAD_POOL[0] is None:
            _AHEAD_POOL[0] = ThreadPoolExecutor(1, thread_name_prefix="preview-ahead")
    _AHEAD_POOL[0].submit(run)


def surface_job(model, defs, vfs, load_image, paint=None, layered=False, full=False, skin_template=None):
    from core.model_preview import bng_material

    from core.model_preview import mip_cache
    from core.model_preview.block_texture import as_drawn

    decoded: dict = {}

    def load_path(path):
        if path not in decoded:
            decoded[path] = load_image(path, False)
        return decoded[path]

    if not layered:
        legacy = LegacyMaterials(material_mod.build_surface_materials(defs, vfs, load_path, paint))
        return model, legacy, {}, {}

    cap = texture_cap(full)
    scaled: dict = {}

    template_args = None
    template_maps: list = []
    if skin_template:
        from core.model_preview import skin_template as tpl_mod
        carid, variant, variant_keys = skin_template
        dirs = tpl_mod.template_dirs(carid, variant)
        variant_dir = dirs[1] if variant and len(dirs) > 1 else None
        template_args = (dirs, carid, variant_keys, variant_dir)
        template_maps = template_vpaths(carid, variant, vfs)
    vpaths = list(dict.fromkeys(texture_vpaths(defs, vfs) + template_maps))
    stamps: dict = {}
    sent: set = set()
    for future in [_coming(vfs, vpath, cap, load_image) for vpath in vpaths]:
        if future is None:
            continue
        try:
            path, stamp, image, _reused = future.result()
        except Exception:
            continue
        if path is None or image is _FAILED:
            continue
        stamps[path], scaled[path] = stamp, image
        sent.add(id(image))
    with _COMING_LOCK:
        for vpath in vpaths:
            try:
                _COMING.pop((vfs.stamp(vpath), cap, load_image), None)
            except KeyError:
                pass

    def file_of(vpath):
        path = vfs.place(vpath)
        return path if path in scaled else vfs.extract(vpath)

    def load_vpath(vpath):
        try:
            path = file_of(vpath)
        except (OSError, KeyError):
            return None
        if path in scaled:
            return scaled[path]
        image = _fit(load_path(path) if path else None, cap)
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
                    path = file_of(vpath)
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
    if template_args is not None:
        dirs, carid, variant_keys, variant_dir = template_args
        try:
            templates = tpl_mod.template_materials(dirs, carid, vfs, load_vpath, variant_keys, variant_dir)
        except Exception as e:
            print(f"[WARNING] model_preview: skin template: {type(e).__name__}: {e}")
        print(f"[DEBUG] model_preview: skin template {dirs} -> {sorted(templates)}")

    later = {}
    for table in (loaded, templates):
        for material in table.values():
            for vpath, image in (getattr(material, "images", None) or {}).items():
                drawn = as_drawn(material, vpath)
                if drawn is not image and drawn is not None:
                    image = material.images[vpath] = drawn
                if image is not None and id(image) not in sent and not image.isNull():
                    later.setdefault(id(image), image)
    parallel_map(lambda img: mip_cache.put(img), list(later.values()))

    fitted = {}
    for path, image in scaled.items():
        key = stamps.get(path) or _stamp(path)
        if key is not None and image is not None:
            fitted[(key, cap)] = image
    with _FITTED_LOCK:
        _FITTED.clear()
        _FITTED.update(fitted)
    return model, legacy, loaded, templates


def config_list_job(carid: str, variant: str = ""):
    from core.model_preview import configs
    return carid, configs.for_variant(configs.list_configs(carid), carid, variant)


def configs_job(carid: str, thumb_size=(160, 90), variant: str = ""):
    carid, entries = config_list_job(carid, variant)
    return carid, entries, config_pictures_job(carid, entries, thumb_size)[1]


def config_pictures_job(carid: str, entries, thumb_size=(160, 90)):
    from PySide6.QtCore import Qt
    from core.model_preview import configs
    from core.model_preview.mip_cache import picture

    images = {}
    tw, th = thumb_size
    for key, data in configs.thumbnails(entries).items():
        image = picture(data)
        if image.isNull():
            continue
        image = image.scaled(tw, th, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        x, y = max(0, (image.width() - tw) // 2), max(0, (image.height() - th) // 2)
        images[key] = image.copy(x, y, tw, th)
    return carid, images
