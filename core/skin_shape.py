from __future__ import annotations

import os
import re
import struct
from collections import Counter
from typing import Iterable, Optional

import numpy as np

_COLOUR_KEYS = ("colorPaletteMap", "baseColorMap")
_SKIN_ENTRY = re.compile(r"(.+?)\.skin(?:_[^.]*)?\.")
_SMALLEST = 256
_SHAPES = (0.25, 0.5, 1.0, 2.0, 4.0)

_known: dict = {}


def _picture_size(start: bytes) -> Optional[tuple]:
    if start[:4] == b"DDS " and len(start) >= 20:
        height, width = struct.unpack("<II", start[12:20])
        return width, height
    if start[:8] == b"\x89PNG\r\n\x1a\n" and len(start) >= 24:
        return struct.unpack(">II", start[16:24])
    return None


def _maps(definition: dict) -> set:
    return {str(stage[key]).strip("/").casefold() for stage in definition.get("Stages") or ()
            if isinstance(stage, dict) for key in _COLOUR_KEYS if isinstance(stage.get(key), str)}


def _file_of(vfs, value: str) -> Optional[str]:
    stem = os.path.splitext(value)[0]
    return next((path for path in (value, stem + ".dds", stem + ".png") if vfs.exists(path)), None)


def _first_bytes(vfs, path: str) -> bytes:
    file = vfs.shape_file(path)
    if hasattr(file, "start"):
        return file.start(32)
    with open(file, "rb") as f:
        return f.read(32)


def _votes(vfs, carid: str, bases: set) -> Counter:
    from core.model_preview.skin_template import parse_json_lenient

    word = re.compile("|".join(re.escape(base) for base in sorted(bases, key=len, reverse=True)), re.I)
    stock, skins = set(), []
    for folder in (f"vehicles/{carid}/", "vehicles/common/"):
        for path in vfs.files(folder, "materials.json"):
            try:
                text = vfs.read(path).decode("utf-8-sig", "replace")
                data = parse_json_lenient(text) if word.search(text) else {}
            except (OSError, KeyError, ValueError):
                continue
            for name, definition in data.items() if isinstance(data, dict) else ():
                if not isinstance(definition, dict):
                    continue
                name = str(name).casefold()
                skin = _SKIN_ENTRY.match(name)
                if skin and skin[1] in bases:
                    skins.append(_maps(definition))
                elif name in bases:
                    stock |= _maps(definition)
    votes = Counter()
    for value in {value for maps in skins for value in maps - stock}:
        path = _file_of(vfs, value)
        size = _picture_size(_first_bytes(vfs, path)) if path else None
        if size and max(size) >= _SMALLEST and min(size) > 0:
            votes[size[0] / size[1]] += 1
    return votes


def _nearest(ratio: float) -> Optional[float]:
    best = min(_SHAPES, key=lambda shape: abs(np.log2(ratio / shape)))
    return best if abs(np.log2(ratio / best)) < 0.4 else None


def texture_bases(carid: str, variant: str = "") -> set:
    from core.model_preview.skin_template import variant_materials
    from core.uv_exporter.config_mesh import template_skin_bases
    return set(variant_materials(carid, variant) or ()) if has_own_texture(carid, variant) \
        else template_skin_bases(carid, variant)


def has_own_texture(carid: str, variant: str) -> bool:
    from core.config import is_single_layer_variant
    from core.model_preview.skin_template import variant_materials
    return bool(variant) and not is_single_layer_variant(carid, variant) and bool(variant_materials(carid, variant))


def shape_of_skins(carid: str, bases: Iterable[str]) -> Optional[float]:
    bases = frozenset(base.casefold() for base in bases)
    if not carid or not bases:
        return None
    if (carid, bases) not in _known:
        from core.model_preview.sources import _material_vfs
        try:
            votes = _votes(_material_vfs(carid, ()), carid, bases)
        except Exception as e:
            print(f"[WARNING] skin_shape: {carid}: {type(e).__name__}: {e}")
            return None
        shape = max(votes, key=lambda ratio: (votes[ratio], -abs(np.log2(ratio / 2)))) if votes else None
        _known[carid, bases] = shape and _nearest(shape)
    return _known[carid, bases]


def shape_of_layout(model, group_names: Iterable[str], uv_set: int = 1) -> Optional[float]:
    from core.uv_exporter.config_mesh import _UV_COLUMNS
    names, column = set(group_names), _UV_COLUMNS.get(uv_set, 10)
    parts = [model.vertices[g.first:g.first + g.count] for g in model.groups
             if g.name in names and g.active and g.has_uv and g.count >= 3]
    if not parts:
        return None
    corners = np.concatenate(parts)
    corners = corners[:len(corners) // 3 * 3].reshape(-1, 3, corners.shape[1]).astype(np.float64)
    p, uv = corners[..., 0:3], corners[..., column:column + 2]
    p1, p2, uv1, uv2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0], uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    area = uv1[:, 0] * uv2[:, 1] - uv1[:, 1] * uv2[:, 0]
    used = np.abs(area) > 1e-9
    p1, p2, uv1, uv2, area = p1[used], p2[used], uv1[used], uv2[used], area[used, None]
    along_u = np.linalg.norm((p1 * uv2[:, 1:] - p2 * uv1[:, 1:]) / area, axis=1)
    along_v = np.linalg.norm((p2 * uv1[:, :1] - p1 * uv2[:, :1]) / area, axis=1)
    used = (along_u > 1e-6) & (along_v > 1e-6)
    if not used.any():
        return None
    ratio = np.log2(along_u[used] / along_v[used])
    weight = np.linalg.norm(np.cross(p1[used], p2[used]), axis=1)
    order = np.argsort(ratio)
    total = np.cumsum(weight[order])
    return _nearest(2.0 ** ratio[order][np.searchsorted(total, total[-1] / 2)])


def template_uv_set(carid: str, variant: str = "") -> int:
    from core.model_preview.skin_template import _entries, template_dirs
    from core.skin_stages import skin_stage_index, uses_second_uv
    votes = Counter()
    for folder in template_dirs(carid, variant):
        for _key, _name, definition in _entries(folder, quiet=True):
            stages = definition.get("Stages") or []
            index = skin_stage_index(stages)
            if index < len(stages) and isinstance(stages[index], dict):
                votes[1 if uses_second_uv(stages[index]) else 0] += 1
    return 0 if votes[0] > votes[1] else 1
