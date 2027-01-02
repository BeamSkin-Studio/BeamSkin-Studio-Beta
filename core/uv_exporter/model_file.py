from __future__ import annotations

import os
import re
from collections import Counter
from dataclasses import dataclass
from xml.sax.saxutils import quoteattr

import numpy as np

from .mesh_data import MeshParseError


@dataclass
class Part:
    name: str
    material: str
    positions: np.ndarray
    normals: np.ndarray
    uvs: np.ndarray


def _clean(material: str) -> str:
    return re.sub(r"[-_](material|fx|effect)$", "", material.casefold())


def _wanted(model, names: set):
    first: dict = {}
    for group in model.groups:
        if group.active and group.has_uv and group.count >= 3:
            source = os.path.basename(group.source or "")
            name = group.name if first.setdefault(group.name, source) == source else f"{group.name} [{source}]"
            if name in names:
                yield name, group


def _part(vertices: np.ndarray, column: int, name: str, material: str):
    rows = np.nan_to_num(vertices[:len(vertices) // 3 * 3].astype(np.float64)).reshape(-1, 3, vertices.shape[1])
    p = rows[..., 0:3]
    across = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    rows = rows[(across ** 2).sum(1) > 1e-20]
    if not len(rows):
        return None
    across = np.cross(rows[:, 1, 0:3] - rows[:, 0, 0:3], rows[:, 2, 0:3] - rows[:, 0, 0:3])
    turned = (across * rows[..., 3:6].sum(1)).sum(1) < 0
    rows[turned] = rows[turned][:, [0, 2, 1]]
    uv = rows[..., column:column + 2]
    uv = uv - np.floor(uv.min(1, keepdims=True) + 1e-6)
    return Part(name, material, rows[..., 0:3].reshape(-1, 3), rows[..., 3:6].reshape(-1, 3), uv.reshape(-1, 2))


def parts_of(model, names, uv_set: int, skin_names=(), skin_material: str = "skin") -> list:
    used, out = Counter(), []
    column = {0: 8, 1: 10}.get(uv_set, 6)
    for name, group in _wanted(model, set(names)):
        part = _part(model.vertices[group.first:group.first + group.count], column, group.node or group.name,
                     skin_material if name in skin_names else group.material or "other")
        if part is not None:
            used[part.name] += 1
            if used[part.name] > 1:
                part.name += f"_{used[part.name]}"
            out.append(part)
    if not out:
        raise MeshParseError("None of the checked groups has a 3D shape.")
    return out


def parts_of_file(path: str, mesh, names, uv_set: int, skin_bases=(), skin_material: str = "skin") -> list:
    from core.model_preview.dae_geometry import parse_shape
    model = parse_shape(path, uv_set)
    chosen = {(node, _clean(material)) for g in mesh.groups if g.name in names
              for node, _, material in [(g.node_name or g.name).rpartition(":")]}
    nodes = Counter(node for node, _material in {(g.node, _clean(g.material)) for g in model.groups})
    picked = {g.name for g in model.groups if (g.node, _clean(g.material)) in chosen
              or nodes[g.node] == 1 and any(node == g.node for node, _material in chosen)}
    bases = {base.casefold() for base in skin_bases}
    return parts_of(model, picked, uv_set, {g.name for g in model.groups if _clean(g.material) in bases}, skin_material)


def _indexed(rows: np.ndarray, digits: int) -> tuple:
    once, number = np.unique(np.round(rows, digits) + 0.0, axis=0, return_inverse=True)
    return once, number.reshape(-1)


def _id(name: str, used: set) -> str:
    base = made = re.sub(r"[^A-Za-z0-9_.-]", "_", name) or "part"
    if not (base[0].isalpha() or base[0] == "_"):
        base = made = "_" + base
    count = 1
    while made.casefold() in used:
        count += 1
        made = f"{base}_{count}"
    used.add(made.casefold())
    return made


def _source(key: str, kind: str, rows: np.ndarray, axes: str) -> str:
    numbers = " ".join(["%.6g" % v for v in rows.reshape(-1).tolist()])
    params = "".join(f'<param name="{a}" type="float"/>' for a in axes)
    return (f'<source id="{key}-{kind}"><float_array id="{key}-{kind}-array" count="{rows.size}">{numbers}</float_array>'
            f'<technique_common><accessor source="#{key}-{kind}-array" count="{len(rows)}" stride="{rows.shape[1]}">{params}'
            f'</accessor></technique_common></source>\n')


def write_dae(path: str, parts: list, title: str = "vehicle") -> None:
    used, materials = set(), {}
    for part in parts:
        if part.material not in materials:
            materials[part.material] = _id(part.material, used)
    half = path + ".part"
    try:
        with open(half, "w", encoding="utf-8", newline="\n") as f:
            f.write('<?xml version="1.0" encoding="utf-8"?>\n<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">\n'
                    '<asset><contributor><authoring_tool>BeamSkin Studio</authoring_tool></contributor>'
                    '<created>2000-01-01T00:00:00</created><modified>2000-01-01T00:00:00</modified>'
                    '<unit name="meter" meter="1"/><up_axis>Y_UP</up_axis></asset>\n<library_effects>\n')
            for number, key in enumerate(materials.values()):
                grey = 0.8 if number == 0 else 0.4
                f.write(f'<effect id="{key}-effect"><profile_COMMON><technique sid="common"><lambert><diffuse><color sid="diffuse">{grey} {grey} {grey} 1'
                        '</color></diffuse></lambert></technique></profile_COMMON></effect>\n')
            f.write("</library_effects>\n<library_materials>\n")
            for name, key in materials.items():
                f.write(f'<material id="{key}" name={quoteattr(name)}><instance_effect url="#{key}-effect"/></material>\n')
            f.write("</library_materials>\n<library_geometries>\n")
            nodes = []
            for part in parts:
                key = _id(part.name, used)
                (points, p), (normals, n), (uvs, t) = _indexed(part.positions, 6), _indexed(part.normals, 4), _indexed(part.uvs, 6)
                corners = " ".join(map(str, np.stack([p, n, t], 1).reshape(-1).tolist()))
                f.write(f'<geometry id="{key}-mesh" name={quoteattr(part.name)}><mesh>\n{_source(key, "positions", points, "XYZ")}'
                        f'{_source(key, "normals", normals, "XYZ")}{_source(key, "uv", uvs, "ST")}'
                        f'<vertices id="{key}-vertices"><input semantic="POSITION" source="#{key}-positions"/></vertices>\n'
                        f'<triangles material="{materials[part.material]}" count="{len(p) // 3}"><input semantic="VERTEX" source="#{key}-vertices" offset="0"/>'
                        f'<input semantic="NORMAL" source="#{key}-normals" offset="1"/><input semantic="TEXCOORD" source="#{key}-uv" offset="2" set="0"/>'
                        f"<p>{corners}</p></triangles>\n</mesh></geometry>\n")
                nodes.append(f'<node id="{key}" name={quoteattr(part.name)} type="NODE"><instance_geometry url="#{key}-mesh"><bind_material><technique_common>'
                             f'<instance_material symbol="{materials[part.material]}" target="#{materials[part.material]}">'
                             '<bind_vertex_input semantic="TEXCOORD" input_semantic="TEXCOORD" input_set="0"/></instance_material>'
                             "</technique_common></bind_material></instance_geometry></node>\n")
            f.write(f'</library_geometries>\n<library_visual_scenes>\n<visual_scene id="Scene" name={quoteattr(title)}>\n{"".join(nodes)}</visual_scene>\n'
                    '</library_visual_scenes>\n<scene><instance_visual_scene url="#Scene"/></scene>\n</COLLADA>\n')
        os.replace(half, path)
    except OSError as e:
        if e.filename == half:
            e.filename = path
        raise
    finally:
        if os.path.exists(half):
            os.remove(half)


__all__ = ["Part", "parts_of", "parts_of_file", "write_dae"]
