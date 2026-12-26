from __future__ import annotations

import importlib
import threading

_MODULES = (
    "numpy", "requests", "gui.components.model_preview_panel", "deep_translator",
    "core.model_preview.sources", "core.model_preview.vehicle_fs", "core.model_preview.dae_geometry",
    "core.model_preview.dae_text", "core.model_preview.cdae_geometry", "core.model_preview.dae_search",
    "core.model_preview.mesh_matching", "core.model_preview.jbeam_reader", "core.model_preview.placement",
    "core.model_preview.beamng_parts", "core.model_preview.game_placements", "core.model_preview.configs",
    "core.model_preview.variants", "core.model_preview.material", "core.model_preview.bng_material",
    "core.model_preview.skin_template", "core.model_preview.license_plate", "core.model_preview.disk_cache",
    "core.model_preview.environment", "core.model_preview.level_scene", "core.model_preview.preview_jobs",
    "core.uv_exporter.config_mesh", "core.mod_scanner", "PIL.DdsImagePlugin", "core.model_preview.dds_compat",
    "msgpack", "zstandard",
    "PIL.BmpImagePlugin", "PIL.GifImagePlugin", "PIL.JpegImagePlugin", "PIL.PpmImagePlugin", "PIL.PngImagePlugin",
    "numpy.ma", "encodings.utf_8_sig",
)
_started = [False]
_thread: list = []


def loading() -> bool:
    return bool(_thread) and _thread[0].is_alive()


def start() -> None:
    if _started[0]:
        return
    _started[0] = True
    _thread[:] = [threading.Thread(target=_load, name="preview-code", daemon=True)]
    _thread[0].start()


def graphics() -> None:
    try:
        from core.model_preview import environment, renderers
        kind, backend = renderers.build_chain(renderers.get_preference())[0]
        if kind == "wgpu":
            from gui.components.wgpu_viewport import warm_up
            warm_up(backend, environment.get_preference())
    except Exception as e:
        print(f"[DEBUG] preview code: graphics card: {type(e).__name__}: {e}")


def _load() -> None:
    for name in _MODULES:
        try:
            importlib.import_module(name)
        except Exception as e:
            print(f"[DEBUG] preview code: {name}: {type(e).__name__}: {e}")
    try:
        from core.model_preview import configs, dae_search, jbeam_reader, vehicle_fs
        configs.read_ahead()
        shared = vehicle_fs.VehicleFS(configs.shared_roots())
        jbeam_reader.index_common(shared)
        dae_search.read_common_names(shared)
    except Exception as e:
        print(f"[DEBUG] preview code: lists: {type(e).__name__}: {e}")
    try:
        from core.model_preview import renderers
        if renderers.build_chain(renderers.get_preference())[0][0] == "wgpu":
            from gui.components.wgpu_viewport import load_library
            load_library()
    except Exception as e:
        print(f"[DEBUG] preview code: graphics library: {type(e).__name__}: {e}")
