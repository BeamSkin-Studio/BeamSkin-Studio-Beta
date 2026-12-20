from __future__ import annotations

import os
from dataclasses import replace as dc_replace
from typing import Callable, Optional

from . import bng_material as bm
from .skin_template import SKIN_VPATH, VARIANT_VPATH, placeholder_of

MAX_TOTAL_LAYERS = 4

_MAP_SOURCES = {
    "opacity": ("opacity_map_path", "opacity_map_path_2"),
    "roughness": ("roughness_map_path", "roughness_map_path_2"),
    "metallic": ("metallic_map_path", "metallic_map_path_2"),
    "normal": ("normal_map_path", "normal_map_path_2"),
    "opacity_detail": ("opacity_detail_map_path", "opacity_detail_map_path_2"),
    "roughness_detail": ("roughness_detail_map_path", "roughness_detail_map_path_2"),
    "metallic_detail": ("metallic_detail_map_path", "metallic_detail_map_path_2"),
    "emissive": ("emissive_dds_path", "emissive_dds_path_2"),
}


def _file(path) -> Optional[str]:
    return path if isinstance(path, str) and path and os.path.isfile(path) else None


def layer_refs(layer: dict, variant: bool) -> Optional[dict]:
    def pick(body_key: str, var_key: str) -> Optional[str]:
        if variant:
            return _file(layer.get(var_key)) or _file(layer.get(body_key))
        return _file(layer.get(body_key))

    if layer.get("is_colorable"):
        data = pick("data_map_path", "data_map_path_2")
        palette = pick("color_map_path", "color_map_path_2")
        if variant and not (_file(layer.get("data_map_path_2")) and _file(layer.get("color_map_path_2"))):
            data, palette = _file(layer.get("data_map_path")), _file(layer.get("color_map_path"))
        if not data or not palette:
            return None
        base = (data, palette)
    else:
        base = pick("dds_path", "dds_path_2")
        if not base:
            return None
    refs = {"base": base}
    for name, (body_key, var_key) in _MAP_SOURCES.items():
        refs[name] = pick(body_key, var_key)
    return refs


def stack_files(layers: list) -> list:
    out = []
    for layer in layers or ():
        for variant in (False, True):
            refs = layer_refs(layer, variant)
            if not refs:
                continue
            base = refs["base"]
            out += list(base) if isinstance(base, tuple) else [base]
            out += [p for k, p in refs.items() if k != "base" and p]
    return list(dict.fromkeys(out))


def load_stack_images(layers: list, load: Callable) -> dict:
    from .preview_jobs import parallel_map
    from . import mip_cache

    def one(path):
        try:
            image = load(path)
        except Exception as e:
            print(f"[WARNING] model preview layers: {path}: {type(e).__name__}: {e}")
            return None
        if image is None or (hasattr(image, "isNull") and image.isNull()):
            return None
        mip_cache.put(image)
        return image

    files = stack_files(layers)
    return {path: image for path, image in zip(files, parallel_map(one, files)) if image is not None}


def _skin_stage(material) -> Optional[int]:
    for i, layer in enumerate(material.layers):
        if layer.maps.get(bm.BASECOLOR) in (SKIN_VPATH, VARIANT_VPATH):
            return i
    return None


def _stage_for(layer: dict, refs: dict, skin_uv_set, variant: bool) -> dict:
    from core.file_ops import _build_layer_stage
    return _build_layer_stage(
        layer, refs["base"], refs["opacity"], refs["emissive"],
        refs["roughness"], refs["metallic"], refs["normal"],
        refs["opacity_detail"], refs["roughness_detail"], refs["metallic_detail"],
        detail_scale_key="detail_scale_2" if variant else "detail_scale",
        skin_uv_set=skin_uv_set)


def apply_layers(templates: dict, layers: list, images: dict) -> dict:
    body_layers = [l for l in (layers or ()) if isinstance(l, dict) and not l.get("apply_to_glass")]
    if not templates or not body_layers:
        return templates
    from core.file_ops import _mask_layer_to_paint
    out = dict(templates)
    for key, loaded in templates.items():
        material = getattr(loaded, "material", None)
        placeholder = placeholder_of(loaded) if material is not None else None
        if placeholder is None:
            continue
        variant = placeholder == VARIANT_VPATH
        skin_i = _skin_stage(material)
        skin = material.layers[skin_i]
        skin_uv_set = 1 if skin.uv1 & (1 << bm.BASECOLOR) else None
        mask_vpath = skin.maps.get(bm.OPACITY)
        paint_mask = None
        if mask_vpath and mask_vpath in loaded.images:
            paint_mask = {"map": mask_vpath, "use_uv": 1 if skin.uv1 & (1 << bm.OPACITY) else None}
        room = max(0, MAX_TOTAL_LAYERS - len(material.layers))
        new_layers = list(material.layers)
        new_images = dict(loaded.images)
        new_srgb = dict(loaded.srgb)
        for idx, layer in enumerate(body_layers[:room]):
            refs = layer_refs(layer, variant)
            if not refs:
                continue
            stage = _stage_for(layer, refs, skin_uv_set, variant)
            _mask_layer_to_paint(stage, paint_mask, key, idx)

            def resolve(value, _imgs=images, _own=loaded.images):
                return value if isinstance(value, str) and (value in _imgs or value in _own) else None

            built = bm._layer_from_v15(stage, resolve)
            for map_type, vpath in built.maps.items():
                if vpath in images:
                    new_images[vpath] = images[vpath]
                    new_srgb[vpath] = map_type in bm.COLOR_MAPS
            new_layers.append(built)
        if len(new_layers) != len(material.layers):
            out[key] = dc_replace(loaded, material=dc_replace(material, layers=new_layers),
                                  images=new_images, srgb=new_srgb)
    return out
