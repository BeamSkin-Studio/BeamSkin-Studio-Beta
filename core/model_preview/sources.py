from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable

import numpy as np

from core.uv_exporter import mod_locations
from core.uv_exporter.mod_locations import ModDaeSource

from core.model_preview.dae_geometry import (
    DaeParseError,
    PreviewModel,
    apply_flexbody_placements,
    merge_models,
    parse_dae,
    parse_shape,
)
from core.model_preview.mesh_matching import exact_names, format_assembly_summary, match_mesh_names

try:
    from core.uv_exporter.car_models import find_car_dae_sources, materialize as _materialize_game
except Exception as _e:
    print(f"[WARNING] model_preview: car_models unavailable ({type(_e).__name__}: {_e})")
    find_car_dae_sources = None
    _materialize_game = None

if TYPE_CHECKING:
    from core.model_preview.vehicle_fs import VehicleFS


@dataclass
class PreviewSource:
    label: str
    resolve: Callable[[], str]
    key: str = ""
    carid: str = ""
    extra_roots: tuple = ()

    def __post_init__(self):
        if not self.key:
            self.key = self.label
        raw = self.resolve
        if not getattr(raw, "_serialized", False):
            def resolve(raw=raw):
                with _RESOLVE_LOCK:
                    return raw()
            resolve._serialized = True
            self.resolve = resolve


_RESOLVE_LOCK = __import__("threading").RLock()


def _squash(text: str) -> str:
    return "".join(c for c in text.lower() if c.isalnum())


def _rank(carid: str, label: str, variant: str = "") -> int:
    source_path = label.partition("  (")[0].replace("\\", "/")
    stem = _squash(os.path.splitext(os.path.basename(source_path))[0])
    cid = _squash(carid)
    variant_key = _squash(variant)
    if variant_key:
        path_key = _squash(source_path)
        if stem == variant_key or variant_key in path_key:
            return 0
    if stem == cid:
        return 1 if variant_key else 0
    if cid and cid in stem:
        return 2 if variant_key else 1
    return 3 if variant_key else 2


def collect_sources(
    carid: str,
    extra_roots: tuple[str, ...] = (),
    variant: str = "",
) -> list[PreviewSource]:
    out: list[PreviewSource] = []
    if find_car_dae_sources is not None:
        try:
            for s in find_car_dae_sources(carid):
                out.append(PreviewSource(s.label, lambda s=s: _materialize_game(s),
                                         carid=carid, extra_roots=tuple(extra_roots)))
        except Exception as e:
            print(f"[WARNING] model_preview: find_car_dae_sources failed: {type(e).__name__}: {e}")
    for s in mod_locations.find_dae_sources(carid, compiled=True):
        out.append(PreviewSource(s.label, lambda s=s: mod_locations.materialize(s),
                                 carid=carid, extra_roots=tuple(extra_roots)))
    out.sort(key=lambda p: _rank(carid, p.label, variant))
    return out


_VFS_CACHE: dict[tuple, VehicleFS] = {}


def _material_vfs(
    carid: str,
    extra_roots: tuple,
    include_registered_mods: bool = True,
) -> VehicleFS:
    from core.model_preview import variants
    from core.model_preview.vehicle_fs import VehicleFS

    mods = ()
    if include_registered_mods:
        try:
            mods = tuple(variants.added_mod_roots(carid))
        except Exception as e:
            print(f"[WARNING] model_preview: mod roots unavailable: {type(e).__name__}: {e}")
    roots = tuple(variants.default_roots(carid, "", mods + tuple(extra_roots)))
    if roots not in _VFS_CACHE:
        if len(_VFS_CACHE) > 8:
            _VFS_CACHE.clear()
        _VFS_CACHE[roots] = VehicleFS(roots)
    return _VFS_CACHE[roots]


def _active_skins(vfs, carid: str, chosen_parts) -> dict[str, str]:
    if not carid or not chosen_parts:
        return {}
    from core.model_preview.jbeam_reader import build_part_index

    names = {p for p in chosen_parts.values() if isinstance(p, str) and p}
    candidates = {p for p in names if "skin" in p.casefold() or "design" in p.casefold()}
    if not candidates:
        return {}
    index = build_part_index(vfs, carid, only_names=candidates)
    skins: dict[str, str] = {}
    for name in candidates:
        part = index.parts.get(name)
        if part is not None and part.skin_name and (part.skin_slot or part.slot_type):
            skins[part.skin_slot or part.slot_type] = part.skin_name
    return skins


def _skin_default_colors(vfs, carid: str, chosen_parts) -> tuple:
    if not carid or not chosen_parts:
        return ()
    from core.model_preview.jbeam_reader import build_part_index

    names = {p for p in chosen_parts.values() if isinstance(p, str) and p}
    candidates = {p for p in names if "skin" in p.casefold() or "design" in p.casefold()}
    if not candidates:
        return ()
    index = build_part_index(vfs, carid, only_names=candidates)
    for name in sorted(candidates):
        part = index.parts.get(name)
        if part is not None and part.skin_slot and part.default_colors:
            return part.default_colors
    return ()


def _attach_material_defs(
    model: PreviewModel,
    source: PreviewSource,
    include_registered_mods: bool = True,
    chosen_parts: dict | None = None,
    glow_off: dict | None = None,
) -> None:
    from core.model_preview import material as material_mod

    if not source.carid:
        return
    vfs = _material_vfs(
        source.carid, tuple(source.extra_roots), include_registered_mods)
    needed = {g.material for g in model.groups if g.material}
    model.material_defs = material_mod.build_material_defs(vfs, source.carid, [], needed)
    model.material_vfs = vfs
    try:
        from core.model_preview.bng_material import glow_off_materials
        missing = {n.casefold() for n in needed} - set(model.material_defs)
        glow = glow_off_materials(vfs, source.carid) if missing else {}
        offs = {name: glow[name] for name in missing if name in glow}
        for name in {n.casefold() for n in needed}:
            if name in (glow_off or {}):
                offs[name] = glow_off[name]
        if offs:
            off_defs = material_mod.build_material_defs(vfs, source.carid, [], set(offs.values()))
            for name, off in offs.items():
                if off.casefold() in off_defs:
                    model.material_defs[name] = off_defs[off.casefold()]
    except Exception as e:
        print(f"[WARNING] model_preview: glowMap materials unavailable: {type(e).__name__}: {e}")
    try:
        skins = _active_skins(vfs, source.carid, chosen_parts)
        if skins:
            wanted = {f"{name}.{slot}.{skin}": name for name in needed
                      for slot, skin in skins.items()}
            skin_defs = material_mod.build_material_defs(vfs, source.carid, [], set(wanted))
            swapped = []
            for full, base in wanted.items():
                definition = skin_defs.get(full.casefold())
                if definition is not None:
                    model.material_defs[base.casefold()] = definition
                    swapped.append(full)
            if swapped:
                print(f"[DEBUG] model_preview: skin materials {sorted(swapped)}")
    except Exception as e:
        print(f"[WARNING] model_preview: skin materials unavailable: {type(e).__name__}: {e}")
    try:
        from core.model_preview.bng_material import default_paints
        config = (chosen_parts or {}).get("__config")
        config = config if isinstance(config, dict) else {}
        model.paints = default_paints(vfs, source.carid, str(config.get("stem") or ""))
        if isinstance(config.get("paints"), list):
            from core.model_preview.bng_material import paint_from_dict
            own = [p for p in (paint_from_dict(d) for d in config["paints"]) if p is not None]
            if own:
                own += [own[-1]] * (3 - len(own))
                model.paints = tuple(own[:3])
        if config.get("license"):
            model.plate_text = str(config["license"])
        colors = _skin_default_colors(vfs, source.carid, chosen_parts)
        if colors:
            from core.model_preview.bng_material import paints_by_name
            named = paints_by_name(vfs, source.carid, colors)
            base = list(model.paints) or [None, None, None]
            base += [base[-1]] * (3 - len(base))
            merged = [n if n is not None else b for n, b in zip(named + [None] * 3, base)]
            if merged[0] is not None:
                model.paints = tuple(p if p is not None else merged[0] for p in merged)
    except Exception as e:
        print(f"[WARNING] model_preview: default paints unavailable: {type(e).__name__}: {e}")


def _plan_parts(
    source: PreviewSource,
    chosen_parts: dict,
    mesh_names,
    inherit_slot_transforms: bool = True,
    include_registered_mods: bool = True,
):
    from core.model_preview.placement import compute_part_plan

    vfs = _material_vfs(
        source.carid, tuple(source.extra_roots), include_registered_mods)
    return compute_part_plan(
        vfs.roots,
        source.carid,
        chosen_parts,
        mesh_names=mesh_names,
        inherit_slot_transforms=inherit_slot_transforms,
    )


def _default_parts(
    source: PreviewSource,
    variant: str = "",
    include_registered_mods: bool = True,
):
    from core.model_preview import variants

    try:
        vfs = _material_vfs(
            source.carid, tuple(source.extra_roots), include_registered_mods)
        return variants.default_chosen_parts(vfs, source.carid, variant)
    except Exception as e:
        print(f"[WARNING] model_preview: default parts lookup failed: {type(e).__name__}: {e}")
        return None


def _apply_part_placements(
    model: PreviewModel,
    notes,
    placements: dict,
    models: list,
    wheel_group_positions: dict | None = None,
    flex_meshes=frozenset(),
) -> None:
    model.warnings.extend(notes)
    for m in models:
        present = {group.node for group in m.groups}
        apply_flexbody_placements(
            m,
            {k: v for k, v in placements.items() if k in present},
            wheel_group_positions,
            flex_meshes=flex_meshes,
        )


_DEBUG_DUMP = os.environ.get("BEAMSKIN_PLACEMENT_DEBUG", "0").strip() not in ("", "0")


def _placement_debug(message: str) -> None:
    if _DEBUG_DUMP:
        print(f"[DEBUG] {message}")


def _bounds_by_node(models: list) -> dict:
    out: dict = {}
    for m in models:
        for g in m.groups:
            v = m.vertices[g.first:g.first + g.count, :3]
            v = v[np.isfinite(v).all(axis=1)]
            if not v.size:
                continue
            lo, hi = v.min(axis=0), v.max(axis=0)
            old = out.get(g.node)
            out[g.node] = (lo, hi) if old is None else (np.minimum(old[0], lo), np.maximum(old[1], hi))
    return out


def _write_bounds_dump(before: dict, after: dict, placements: dict) -> None:
    if not _DEBUG_DUMP:
        return

    def fmt(b):
        center = (b[0] + b[1]) * 0.5
        return (
            "center=({:.4f},{:.4f},{:.4f}) "
            "x[{:.4f},{:.4f}] y[{:.4f},{:.4f}] z[{:.4f},{:.4f}]"
        ).format(
            center[0], center[1], center[2],
            b[0][0], b[1][0], b[0][1], b[1][1], b[0][2], b[1][2],
        )
    lines = []
    for name in sorted(after, key=str.lower):
        mesh_placements = placements.get(name, ())
        count = len(mesh_placements)
        if name in before:
            lines.append(f"{name:55s} copies={count}\n    dae  {fmt(before[name])}\n    live {fmt(after[name])}")
            if mesh_placements:
                details = [
                    {
                        "position": tuple(round(float(c), 4) for c in p.position),
                        "rotation_euler": tuple(round(float(c), 3) for c in p.rotation),
                        "scale": tuple(round(float(c), 4) for c in p.scale),
                    }
                    for p in mesh_placements
                ]
                lines.append(f"    transforms {details}")
    for line in lines:
        _placement_debug(f"bounds: {line}")


def _log_renderer_groups(model: PreviewModel) -> None:
    if not _DEBUG_DUMP:
        return
    counts: dict[str, int] = {}
    for group in model.groups:
        counts[group.node] = counts.get(group.node, 0) + 1
    _placement_debug(
        f"renderer draw groups: {sum(group.active for group in model.groups)} active/"
        f"{len(model.groups)} total")
    seen: dict[str, int] = {}
    for group in model.groups:
        seen[group.node] = seen.get(group.node, 0) + 1
        vertices = model.vertices[group.first:group.first + group.count, :3]
        vertices = vertices[np.isfinite(vertices).all(axis=1)]
        if vertices.size:
            low, high = vertices.min(axis=0), vertices.max(axis=0)
            center = (low + high) * 0.5
            center_text = tuple(round(float(value), 4) for value in center)
        else:
            center_text = None
        _placement_debug(
            f"renderer group name={group.name!r} node={group.node!r} "
            f"instance={seen[group.node]}/{counts[group.node]} active={group.active} "
            f"part={group.part!r} source={group.source!r} triangles={group.count // 3} "
            f"bounds_center={center_text}")


def _guard_origin_wheel_groups(
    model: PreviewModel,
    wheel_meshes: set[str],
) -> tuple[list[str], list[str]]:
    mapped = match_mesh_names(wheel_meshes, {group.node for group in model.groups})
    wheel_nodes = set(mapped.values())
    hidden = []
    for group in model.groups:
        if not group.active or group.node not in wheel_nodes:
            continue
        vertices = model.vertices[group.first:group.first + group.count, :3]
        vertices = vertices[np.isfinite(vertices).all(axis=1)]
        if not vertices.size:
            continue
        center = (vertices.min(axis=0) + vertices.max(axis=0)) * 0.5
        if float(np.linalg.norm(center)) < 0.1:
            group.active = False
            hidden.append(group.node)
    return sorted(set(hidden)), sorted(set(wheel_meshes) - set(mapped))


CARGOBOX_CAB_GAP = 0.14


def _z_range(models: list, names_cf: set):
    lo, hi = np.inf, -np.inf
    for m in models:
        for g in m.groups:
            if g.node.casefold() not in names_cf:
                continue
            v = m.vertices[g.first:g.first + g.count, 2]
            v = v[np.isfinite(v)]
            if v.size:
                lo, hi = min(lo, float(v.min())), max(hi, float(v.max()))
    return lo, hi


def _align_cargobox(models: list, cargo: dict) -> str:
    cab = {n.casefold() for n in cargo.get("cab", ())}
    box = {n.casefold() for n in cargo.get("box", ())}
    sub = {n.casefold() for n in cargo.get("subtree", ())}
    if not cab or not box or not sub:
        return ""
    cab_rear, _ = _z_range(models, cab)
    _, box_front = _z_range(models, box)
    if not np.isfinite(cab_rear) or not np.isfinite(box_front):
        return "Cargo box not aligned: the cab or the box shell meshes were not found in the .dae files."
    dz = (cab_rear - CARGOBOX_CAB_GAP) - box_front
    if abs(dz) < 1e-4:
        return ""
    for m in models:
        for g in m.groups:
            if g.node.casefold() in sub:
                m.vertices[g.first:g.first + g.count, 2] += dz
    _placement_debug(
        f"model_preview: cargo box moved {dz:+.3f} m along the car to sit behind the cab")
    return ""


def _extra_models(
    source: PreviewSource, primary: PreviewModel, variant: str, mesh_names, uv_set: int,
    plan=None, include_registered_mods: bool = True,
) -> dict:
    from core.model_preview import material as material_mod
    from core.model_preview.dae_search import dae_names, find_extra_daes, find_variant_daes

    out = {"models": [], "labels": [], "warnings": [], "names": set(),
           "variant_materials": frozenset(), "targets": set()}
    vfs = _material_vfs(
        source.carid, tuple(source.extra_roots), include_registered_mods)
    if plan is not None:
        for root in plan.extra_roots:
            vfs.add_root(root)
    if mesh_names:
        have = {group.node for group in primary.groups}
        mapped = match_mesh_names(mesh_names, have)
        missing = {n for n in mesh_names
                   if mapped.get(n, "").casefold() != n.casefold()}
        vpaths = [v for v, _hits in find_extra_daes(
            vfs, source.carid, variant, missing,
            extra_dirs=plan.dae_dirs if plan is not None else (),
            shallow_dirs=plan.shallow_dirs if plan is not None else (),
            mesh_dirs=plan.mesh_dirs if plan is not None else None,
            exact_only={n.casefold() for n in mapped},
        )]
    else:
        vpaths = find_variant_daes(vfs, source.carid, variant)
    key = _squash(variant)
    primary_materials = {group.material.casefold() for group in primary.groups}
    for vpath in vpaths:
        label = os.path.basename(vpath)
        try:
            model = parse_shape(vfs.extract(vpath), uv_set=uv_set)
        except Exception as e:
            out["warnings"].append(f"{label}: could not load ({type(e).__name__}: {e})")
            continue
        out["models"].append(model)
        out["labels"].append(label)
        try:
            out["names"] |= set(dae_names(vfs, vpath))
        except (OSError, KeyError):
            pass
        targets = material_mod.skin_target_materials_for_dae(vfs, vpath)
        if targets is not None:
            out["targets"] |= set(targets)
            if key and key in _squash(vpath):
                out["variant_materials"] = out["variant_materials"] | targets
            else:
                own = {group.material.casefold() for group in model.groups}
                out["variant_materials"] = out["variant_materials"] | {
                    t for t in targets if t in own and t not in primary_materials}
    return out


def _single_layer_variant(carid: str, variant: str) -> bool:
    if not carid or not variant:
        return False
    try:
        from core.config import is_single_layer_variant
        return is_single_layer_variant(carid, variant)
    except Exception as e:
        print(f"[WARNING] model_preview: single-layer check: {type(e).__name__}: {e}")
        return False


def load_source(
    source: PreviewSource,
    uv_set: int = 0,
    chosen_parts: dict | None = None,
    mesh_names=None,
    variant: str = "",
    game_placements=None,
    inherit_slot_transforms: bool = True,
    include_registered_mods: bool = True,
) -> PreviewModel:
    primary = parse_shape(source.resolve(), uv_set=uv_set)
    models, labels = [primary], [source.label]
    plan = None
    plan_tried = False
    extra_warnings: list[str] = []

    default_name = ""
    if source.carid and not chosen_parts and not mesh_names:
        default = _default_parts(source, variant, include_registered_mods)
        if default is not None:
            default_name, chosen_parts = default
            _placement_debug(
                f"model_preview: using {len(chosen_parts)} parts from "
                f"vehicles/{source.carid}/{default_name}.pc "
                f"for variant {variant or '(normal)'}")
        else:
            primary.warnings.append(
                f"No usable BeamNG default PC was found for {source.carid}; "
                "showing the unconfigured DAE meshes.")

    def make_plan(names):
        nonlocal plan_tried
        plan_tried = True
        try:
            return _plan_parts(
                source,
                chosen_parts or {},
                names,
                inherit_slot_transforms=inherit_slot_transforms,
                include_registered_mods=include_registered_mods,
            )
        except Exception as e:
            print(f"[WARNING] model_preview: part placement failed: {type(e).__name__}: {e}")
            primary.warnings.append(f"Part placement failed: {type(e).__name__}: {e}")
            return None

    if source.carid and (chosen_parts or mesh_names):
        plan = make_plan(mesh_names)
    search_names = mesh_names or (set(plan.meshes) if plan is not None and plan.meshes else None)
    extra = None
    if source.carid and (search_names or variant):
        try:
            extra = _extra_models(
                source, primary, variant, search_names, uv_set, plan,
                include_registered_mods=include_registered_mods,
            )
            models += extra["models"]
            labels += extra["labels"]
            extra_warnings = extra["warnings"]
        except Exception as e:
            print(f"[WARNING] model_preview: variant body lookup failed: {type(e).__name__}: {e}")
            extra_warnings.append(f"Variant body lookup failed: {type(e).__name__}: {e}")
    if plan is None and not plan_tried and source.carid and extra and extra["models"]:
        plan = make_plan(extra["names"])
    all_nodes = {group.node for model in models for group in model.groups}
    requested_meshes = (
        mesh_names if mesh_names is not None
        else plan.meshes if plan is not None else ()
    )
    mesh_node_map = match_mesh_names(requested_meshes, all_nodes)
    placements = {}
    part_of: dict[str, str] = {}
    if plan is not None:
        for mesh, mesh_placements in plan.placements.items():
            node = mesh_node_map.get(mesh)
            if node is not None:
                placements[node] = placements.get(node, ()) + mesh_placements
        for mesh, part in plan.mesh_part.items():
            node = mesh_node_map.get(mesh)
            if node is not None:
                part_of.setdefault(node, part)
        if plan.placements:
            names_source = "default part plan" if mesh_names is None else f"{len(mesh_names)} live mesh names"
            _placement_debug(
                f"model_preview: mapped placements to DAE nodes: "
                f"{len(placements)}/{len(plan.placements)} ({names_source})")
    game_moved: set = set()
    game = game_placements
    skipped_prop_names = game.prop_skipped_names if game is not None else set()
    if game is not None:
        from core.model_preview import game_placements
        from core.model_preview.beamng_parts import base_mesh_name
        placements, game_moved = game_placements.merge(
            placements, game,
            {group.node for m in models for group in m.groups},
            plan.anchored if plan is not None else (),
            base_mesh_name,
        )
        _placement_debug(
            f"model_preview: {len(game_moved)} meshes placed from explicitly imported "
            "flexbody/prop data")
    if plan is not None or game_moved:
        before = _bounds_by_node(models) if _DEBUG_DUMP else None
        _apply_part_placements(
            primary,
            plan.notes if plan is not None else [],
            placements,
            models,
            plan.wheel_group_positions if plan is not None else None,
            flex_meshes=plan.flex_meshes if plan is not None else frozenset(),
        )
        if before is not None:
            _write_bounds_dump(before, _bounds_by_node(models), placements)
        box_cf = {name.casefold() for name in (plan.cargo.get("box", ()) if plan is not None else ())}
        if plan is not None and plan.cargo and not (box_cf & {n.casefold() for n in game_moved}):
            note = _align_cargobox(models, plan.cargo)
            if note:
                extra_warnings.append(note)

    active: list = [None] * len(models)
    visible_meshes = list(plan.meshes) if plan is not None else []
    if game is not None:
        visible_meshes.extend(game.flex)
        visible_meshes.extend(game.props)
    if visible_meshes:
        everywhere = exact_names(visible_meshes, all_nodes)
        sets = [
            frozenset(match_mesh_names(
                visible_meshes, {g.node for g in m.groups}, everywhere).values())
            for m in models
        ]
        if any(sets):
            active = sets
    merged = merge_models(models, labels, active, part_of)
    if plan is not None and plan.wheel_section_count:
        wheel_meshes = set(plan.wheel_meshes)
        wheel_meshes.update(
            name for name in plan.meshes
            if re.search(r"(?:^|[^a-z0-9])(?:wheels?|tires?|tyres?|rims?|hubcaps?)(?:$|[^a-z0-9])",
                         name.casefold())
        )
        hidden_origin_wheels, missing_wheel_meshes = _guard_origin_wheel_groups(
            merged, wheel_meshes)
        if hidden_origin_wheels:
            sample = ", ".join(hidden_origin_wheels[:8])
            warning = (
                f"Hidden {len(hidden_origin_wheels)} active wheel mesh group(s) at the DAE origin; "
                f"no valid placement was resolved: {sample}"
            )
            extra_warnings.append(warning)
            print(f"[WARNING] model_preview: {warning}")
        if missing_wheel_meshes:
            sample = ", ".join(missing_wheel_meshes[:8])
            warning = (
                f"{len(missing_wheel_meshes)} active wheel-associated mesh name(s) did not match "
                f"a DAE group: {sample}"
            )
            extra_warnings.append(warning)
            print(f"[WARNING] model_preview: {warning}")
    if skipped_prop_names:
        from core.model_preview.beamng_parts import base_mesh_name
        valid_plan_names = {
            base_mesh_name(name).casefold() for name in (plan.meshes if plan is not None else ())
        }
        hidden_names = {
            base_mesh_name(name).casefold()
            for name in skipped_prop_names
            if base_mesh_name(name).casefold() not in valid_plan_names
        }
        if hidden_names:
            for group in merged.groups:
                if base_mesh_name(group.node).casefold() in hidden_names:
                    group.active = False
            sample = ", ".join(sorted(hidden_names)[:5])
            extra_warnings.append(
                f"Hidden {len(hidden_names)} unplaced prop mesh(es) with invalid node frames: {sample}"
            )
        elif skipped_prop_names:
            extra_warnings.append(
                "The game export had prop rows without valid node frames; using JBeam placements where available."
            )
    if plan is not None:
        merged.assembly_summary = format_assembly_summary(
            plan.resolved_slots,
            plan.active_slots,
            plan.meshes,
            (group.node for group in merged.groups),
        )
    merged.warnings.extend(extra_warnings)
    if default_name:
        merged.warnings.append(
            f"No BeamNG parts loaded: showing the default parts of {default_name}.pc.")
    if mesh_names:
        have = {group.node.casefold() for group in merged.groups}
        from core.model_preview.beamng_parts import base_mesh_name
        gone = sorted(n for n in mesh_names
                      if n.casefold() not in have and base_mesh_name(n).casefold() not in have)
        if gone:
            sample = ", ".join(gone[:5]) + (" ..." if len(gone) > 5 else "")
            merged.warnings.append(
                f"{len(gone)} of {len(mesh_names)} live mesh names were not found in any .dae: {sample}")
    if len(models) > 1:
        from core.model_preview import material as material_mod
        vfs = _material_vfs(
            source.carid, tuple(source.extra_roots), include_registered_mods)
        car_targets = material_mod.skin_target_materials(vfs, source.carid)
        dae_materials = {group.material.casefold() for group in merged.groups}
        if car_targets is not None or extra["targets"]:
            merged.skin_materials = (
                frozenset(set(car_targets or ()) | set(extra["targets"])) & dae_materials
            )
        if extra["variant_materials"] and not _single_layer_variant(source.carid, variant):
            merged.variant_skin_materials = frozenset(extra["variant_materials"]) & dae_materials
    try:
        _attach_material_defs(merged, source, include_registered_mods, chosen_parts,
                              glow_off=plan.glow_off if plan is not None else None)
    except Exception as e:
        print(f"[WARNING] model_preview: material lookup failed: {type(e).__name__}: {e}")
    _log_renderer_groups(merged)
    return merged
