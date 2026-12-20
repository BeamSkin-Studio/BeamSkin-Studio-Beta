from __future__ import annotations

import dataclasses
import os

import numpy as np

from .mesh_data import MeshParseError, UVGroup, UVMesh

_UV_COLUMNS = {0: 8, 1: 10}
UV_SETS = (0, 1)


def _weld(uv: np.ndarray) -> tuple[list[tuple[float, float]], list[tuple[int, int, int]]]:
    keys = np.round(uv.astype(np.float64), 6)
    unique, inverse = np.unique(keys, axis=0, return_inverse=True)
    inverse = inverse.reshape(-1)
    tris = inverse.reshape(-1, 3)
    tris = tris[(tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])]
    return [tuple(map(float, p)) for p in unique], [tuple(map(int, t)) for t in tris]


def preview_to_uvmesh(model, uv_set: int = 1, label: str = "", only_active: bool = True) -> UVMesh:
    if uv_set not in _UV_COLUMNS:
        uv_set = 1
    col = _UV_COLUMNS[uv_set]
    sets = [str(s) for s in UV_SETS if s < max(1, int(getattr(model, "uv_set_count", 1) or 1))] or ["0"]
    mesh = UVMesh(source_path=label, format_name="BeamNG configuration",
                  available_uv_sets=sets, active_uv_set=str(uv_set))
    used: dict[str, str] = {}
    seen: set[tuple[str, str]] = set()
    for g in model.groups:
        if (only_active and not g.active) or not g.has_uv or g.count < 3:
            continue
        source = os.path.basename(g.source or "")
        if (g.name, source) in seen:
            continue
        seen.add((g.name, source))
        name = g.name
        if used.get(name, source) != source:
            name = f"{g.name} [{source}]"
        used.setdefault(g.name, source)
        uvs, tris = _weld(model.vertices[g.first:g.first + g.count, col:col + 2])
        if not tris:
            continue
        mesh.groups.append(UVGroup(name=name, uvs=uvs, triangles=tris, node_name=name))
    if mesh.is_empty:
        raise MeshParseError("This configuration has no UV-mapped meshes.")
    return mesh


def load_config_model(carid: str, entry):
    from core.model_preview import configs as configs_mod
    from core.model_preview.sources import collect_sources, load_source

    sources = collect_sources(carid)
    if not sources:
        raise MeshParseError(f"No model was found for '{carid}'. Check the BeamNG path in Settings.")
    chosen = configs_mod.read_config(entry)
    if chosen is None:
        raise MeshParseError(f"Could not read {entry.stem}.pc")
    source = sources[0]
    roots = tuple(dict.fromkeys(tuple(source.extra_roots) + configs_mod.roots_for(entry)))
    source = dataclasses.replace(source, extra_roots=roots)
    return load_source(source, 1, chosen)


def selection_key(entry) -> str:
    return f"config_{entry.carid}_{entry.origin}_{entry.stem}.pc"


def template_skin_bases(carid: str, variant: str = "") -> set[str]:
    import os as _os
    from core.mod_scanner import _PAINT_SKIN_RE, _paint_skin_entries
    try:
        from core.settings import get_bundle_path, get_vehicles_dir
        roots = [get_vehicles_dir(), _os.path.join(get_bundle_path(), "vehicles")]
    except Exception as e:
        print(f"[WARNING] template_skin_bases: {type(e).__name__}: {e}")
        return set()
    wanted = {"skinname"} | ({f"skinname{variant.lower()}"} if variant else set())
    bases: set[str] = set()
    for root in roots:
        folder = _os.path.join(root, carid)
        try:
            entries = _os.listdir(folder)
        except OSError:
            continue
        for entry in entries:
            if entry.lower() not in wanted:
                continue
            for dirpath, _dirs, files in _os.walk(_os.path.join(folder, entry)):
                for fn in files:
                    if fn.lower().endswith("materials.json"):
                        for name in _paint_skin_entries(_os.path.join(dirpath, fn)):
                            bases.add(_PAINT_SKIN_RE.match(name).group(1).casefold())
        if bases:
            break
    return bases


def skin_group_names(model, mesh: UVMesh, bases: set[str]) -> set[str]:
    if not bases:
        bases = {m.casefold() for m in (getattr(model, "skin_materials", None) or ())}
    uv_set = int(mesh.active_uv_set or 1)
    ok: set[str] = set()
    for g in model.groups:
        if not g.active or not g.has_uv:
            continue
        if uv_set == 1 and (g.uv_fallback or (g.uv_sets and g.uv_sets < 2)):
            continue
        if g.material.casefold() in bases:
            ok.add(g.name)
    names = {grp.name for grp in mesh.groups}
    return {n for n in names if n in ok or n.split(" [", 1)[0] in ok}
