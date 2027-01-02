from __future__ import annotations

import copy
import json
import os
import posixpath
from dataclasses import dataclass
from typing import Callable, Optional

from core.model_preview import bng_material as bm


@dataclass
class WindowPane:
    node: str
    material: str
    outside: Optional[object]
    inside: Optional[object]


def _target(layer: dict) -> Optional[tuple[str, str]]:
    raw = layer.get("glass_target")
    if not isinstance(raw, str) or not raw:
        return None
    try:
        parts = json.loads(raw)
        return str(parts[2]), str(parts[3])
    except (ValueError, IndexError, TypeError):
        return None


def _inside_layer(layer: dict) -> dict:
    inside = dict(layer)
    inside.update(dds_path=layer.get("inside_dds_path", ""),
                  opacity_map_path=layer.get("inside_opacity_map_path", ""),
                  glowing=False)
    if layer.get("inside_material_mode") == "independent":
        inside.update(layer.get("inside_factors") or {})
        for outside_key, inside_key in (("roughness_map_path", "inside_roughness_map_path"),
                                        ("metallic_map_path", "inside_metallic_map_path"),
                                        ("normal_map_path", "inside_normal_map_path")):
            inside[outside_key] = layer.get(inside_key, "")
    return inside


def artwork_stage(layer: dict) -> Optional[dict]:
    from core.file_ops import _build_layer_stage

    def path(key):
        value = layer.get(key)
        return "/" + str(value).replace("\\", "/").lstrip("/") if value else None

    if not path("dds_path") or not path("opacity_map_path"):
        return None
    window_layer = dict(layer)
    window_layer["diffuse_map_use_uv"] = False
    stage = _build_layer_stage(
        window_layer, path("dds_path"), path("opacity_map_path"),
        path("emissive_dds_path") if layer.get("glowing") else None,
        path("roughness_map_path"), path("metallic_map_path"), path("normal_map_path"),
        path("opacity_detail_map_path"), path("roughness_detail_map_path"),
        path("metallic_detail_map_path"),
    )
    return {k: v for k, v in stage.items() if not k.endswith("UseUV")}


class _DiskVFS:

    def __init__(self, vfs):
        self._vfs = vfs

    def exists(self, vpath: str) -> bool:
        if os.path.isabs(vpath):
            return os.path.isfile(vpath)
        return self._vfs is not None and self._vfs.exists(vpath)

    def borrow(self, vpath: str) -> bool:
        return self._vfs is not None and not os.path.isabs(vpath) and self._vfs.borrow(vpath)


def _pane(source: dict, stages: list, double_sided: bool, name: str) -> dict:
    definition = copy.deepcopy(source)
    definition["name"] = definition["mapTo"] = name
    base = copy.deepcopy((definition.get("Stages") or [{}])[0])
    if not isinstance(base, dict):
        base = {}
    base.pop("opacityMap", None)
    base["opacityFactor"] = 0.0
    stages = [base] + list(stages)[:bm.MAX_LAYERS - 1]
    definition["activeLayers"] = len(stages)
    definition["Stages"] = stages + [{}] * (bm.MAX_LAYERS - len(stages))
    definition["translucent"] = True
    if double_sided:
        definition["doubleSided"] = True
    else:
        definition.pop("doubleSided", None)
    return definition


def build_window_materials(model, layers: list, load_image: Callable, cap: int = 2048,
                           image_cache: Optional[dict] = None) -> list[WindowPane]:
    defs = getattr(model, "material_defs", None) or {}
    vfs = getattr(model, "material_vfs", None)
    dvfs = _DiskVFS(vfs)
    groups = list(getattr(model, "groups", ()) or ())
    cache: dict = {}
    shared = image_cache if image_cache is not None else {}
    used_keys: set = set()

    def shared_key(vpath, red):
        if os.path.isabs(vpath):
            try:
                st = os.stat(vpath)
                return (vpath, cap, red, st.st_mtime_ns, st.st_size)
            except OSError:
                return None
        return (vpath, cap, red)

    def load(vpath, red):
        if (vpath, red) in cache:
            return cache[vpath, red]
        key = shared_key(vpath, red)
        if key is not None and key in shared:
            used_keys.add(key)
            cache[vpath, red] = shared[key]
            return cache[vpath, red]
        image = None
        try:
            if os.path.isabs(vpath):
                image = load_image(vpath, red)
            elif vfs is not None:
                disk = vfs.extract(vpath)
                image = load_image(disk, red) if disk else None
        except Exception as e:
            print(f"[WARNING] model_preview.window_layers: {vpath}: {type(e).__name__}: {e}")
        if image is not None and image.isNull():
            image = None
        if image is not None and max(image.width(), image.height()) > cap and hasattr(image, "scaled"):
            from PySide6.QtCore import Qt
            image = image.scaled(cap, cap, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        cache[vpath, red] = image
        if key is not None:
            shared[key] = image
            used_keys.add(key)
        return image

    def loaded(definition: dict, base_dir: str, name: str):
        material = bm.parse_material(definition, base_dir, dvfs, name)
        if material is None:
            return None
        out = bm.LoadedMaterial(material)
        colours = {vpath for layer in material.layers for map_type, vpath in layer.maps.items()
                   if map_type not in bm.VALUE_MAPS or bm.is_srgb_texture(vpath, map_type)}
        for layer in material.layers:
            for map_type, vpath in list(layer.maps.items()):
                image = load(vpath, vpath not in colours)
                if image is None:
                    del layer.maps[map_type]
                    continue
                out.images[vpath] = image
                out.srgb[vpath] = out.srgb.get(vpath, False) or bm.is_srgb_texture(vpath, map_type)
        return out

    found: dict[str, dict] = {}
    for layer in layers or []:
        if not layer.get("apply_to_glass"):
            continue
        target = _target(layer)
        if target is None:
            continue
        node, dae_material = target
        group = next((g for g in groups if g.node.casefold() == node.casefold()), None)
        key = (group.material if group is not None else dae_material.removesuffix("-material")).casefold()
        entry = defs.get(key)
        source = entry.get("definition") if isinstance(entry, dict) else None
        if not isinstance(source, dict):
            print(f"[WARNING] model_preview.window_layers: no glass material {key!r} for {node!r}")
            continue
        item = found.setdefault(node.casefold(), {
            "node": node, "key": key, "source": source,
            "base_dir": posixpath.dirname(entry.get("file") or ""),
            "double": False, "outside": [], "inside": []})
        mode = layer.get("glass_inside_mode", "double_sided")
        item["double"] = item["double"] or mode == "double_sided"
        stage = artwork_stage(layer)
        if stage is not None:
            item["outside"].append(stage)
        if mode == "custom":
            inside_stage = artwork_stage(_inside_layer(layer))
            if inside_stage is not None:
                item["inside"].append(inside_stage)

    panes = []
    for item in found.values():
        key, name = item["key"], f"{item['key']}.window"
        outside = loaded(_pane(item["source"], item["outside"], item["double"], name),
                         item["base_dir"], name) if item["outside"] else None
        inside = loaded(_pane(item["source"], item["inside"], False, name + "_in"),
                        item["base_dir"], name + "_in") if item["inside"] else None
        if outside is not None or inside is not None:
            panes.append(WindowPane(item["node"], key, outside, inside))
    for stale in [k for k in list(shared) if k not in used_keys]:
        shared.pop(stale, None)
    return panes
