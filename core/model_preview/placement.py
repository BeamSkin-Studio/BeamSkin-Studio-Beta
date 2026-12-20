from __future__ import annotations

import os
import re
from dataclasses import dataclass, field, replace
from typing import Optional

from .jbeam_reader import (
    FlexbodyPlacement,
    VehicleIndex,
    GAME_FORMULA,
    active_flexbody_rows,
    active_prop_rows,
    add_common_parts,
    build_part_index,
    flexbody_group_names,
    flexbody_placements,
    jbeam_node_positions,
    resolve_prop_rows,
    slot_accepts,
    wheel_anchor_group,
    wheel_group_positions as compute_wheel_group_positions,
)
from .beamng_parts import ACTIVE_PREFIX, base_mesh_name
from .game_placements import prop_placement, rotation_matrix
from .vehicle_fs import VehicleFS, find_beamng_content

Placements = dict

_DEBUG_DUMP = os.environ.get("BEAMSKIN_PLACEMENT_DEBUG", "0").strip() not in ("", "0")


@dataclass
class PartPlan:
    placements: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    dae_dirs: tuple = ()
    shallow_dirs: tuple = ()
    extra_roots: tuple = ()
    active: tuple = ()
    meshes: tuple = ()
    mesh_part: dict = field(default_factory=dict)
    cargo: dict = field(default_factory=dict)
    anchored: frozenset = frozenset()
    mesh_dirs: dict = field(default_factory=dict)
    active_slots: int = 0
    resolved_slots: int = 0
    wheel_group_positions: dict = field(default_factory=dict)
    wheel_meshes: frozenset[str] = frozenset()
    wheel_section_count: int = 0
    wheel_row_count: int = 0
    wheel_placements: dict = field(default_factory=dict)
    node_positions: dict = field(default_factory=dict)
    glow_off: dict = field(default_factory=dict)
    flex_meshes: frozenset = frozenset()


def car_stems(content_dir: str) -> list[str]:
    try:
        names = os.listdir(os.path.join(content_dir, "vehicles"))
    except OSError:
        return []
    stems = {n[:-4] for n in names if n.lower().endswith(".zip") and n.lower() != "common.zip"}
    return sorted(stems, key=lambda x: (-len(x), x))


def _owner_stem(name: str, stems: list[str]) -> str:
    for stem in stems:
        if name == stem or name.startswith(stem + "_"):
            return stem
    return ""


_PREFIX_FIELDS = ("flexbody_rows", "prop_rows", "node_rows", "pressure_wheel_rows",
                  "wheel_rows", "wheel_sections", "meshes")
_HAS_PREFIX: dict = {}


def _uses_prefix(part) -> bool:
    key = (part.file, part.name)
    hit = _HAS_PREFIX.get(key)
    if hit is None:
        hit = _HAS_PREFIX[key] = any(
            '"$.' in repr(getattr(part, f)) or "'$." in repr(getattr(part, f))
            for f in _PREFIX_FIELDS)
    return hit


def _apply_prefix(value, prefix: str, suffix: str):
    if isinstance(value, str):
        return f"{prefix}{value[2:]}{suffix}" if value.startswith("$.") else value
    if isinstance(value, list):
        return [_apply_prefix(v, prefix, suffix) for v in value]
    if isinstance(value, tuple):
        return tuple(_apply_prefix(v, prefix, suffix) for v in value)
    if isinstance(value, dict):
        return {_apply_prefix(k, prefix, suffix): _apply_prefix(v, prefix, suffix)
                for k, v in value.items()}
    return value


def _lua_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _prefixed_part(part, variables: dict):
    if not _uses_prefix(part):
        return part
    prefix, suffix = _lua_text(variables.get("$prefix")), _lua_text(variables.get("$suffix"))
    return replace(part, **{f: _apply_prefix(getattr(part, f), prefix, suffix)
                            for f in _PREFIX_FIELDS})


def resolve_parts(
    index: VehicleIndex,
    chosen: dict,
    main_name: str = "",
    slot_stats: dict[str, int] | None = None,
    inherit_slot_transforms: bool = True,
    variable_overrides: dict | None = None,
) -> tuple[list[str], list[str]]:
    variable_overrides = variable_overrides or {}
    values = [v for v in chosen.values() if isinstance(v, str) and v]
    main = main_name if main_name in index.parts else next(
        (v for v in values if v in index.parts and index.parts[v].slot_type == "main"), ""
    ) or index.main_part()
    chosen_by_path = {
        key.strip("/"): value
        for key, value in chosen.items()
        if isinstance(key, str) and "/" in key
    }
    chosen_by_slot = {
        key: value
        for key, value in chosen.items()
        if isinstance(key, str) and "/" not in key
    }
    active: list[str] = []
    unresolved: list[str] = []
    active_seen: set[str] = set()
    visited_paths: set[tuple[str, str]] = set()
    index.part_variables = {}
    index.part_transform_options = {}
    index.part_slot_chains = {}
    originals = index.instance_originals
    for key, original in list(originals.items()):
        if original is None:
            index.parts.pop(key, None)
        else:
            index.parts[key] = original
    originals.clear()
    instance_count: dict[str, int] = {}

    def visit(
        name: str,
        path: str,
        inherited_options: dict | None = None,
        inherited_variables: dict | None = None,
        slot_chain: tuple[str, ...] = (),
        ancestors: frozenset[str] = frozenset(),
    ):
        if not name or name in ancestors or (name, path) in visited_paths:
            return
        part = originals.get(name) or index.parts.get(name)
        if part is None:
            if name not in unresolved:
                unresolved.append(name)
            return
        visited_paths.add((name, path))
        count = instance_count.get(name, 0) + 1
        instance_count[name] = count
        key = name if count == 1 else f"{name}#{count}"
        part_variables = dict(inherited_variables or {})
        instance = _prefixed_part(part, part_variables)
        if instance is not part or key != name:
            originals.setdefault(key, index.parts.get(key))
            index.parts[key] = instance
        if key not in active_seen:
            active_seen.add(key)
            active.append(key)
        index.part_transform_options[key] = dict(inherited_options or {})
        index.part_slot_chains[key] = (*slot_chain, name)
        index.part_variables[key] = part_variables
        for slot in part.slots:
            spath = f"{path}/{slot.name}"
            pick = chosen_by_path.get(spath.strip("/"), chosen_by_slot.get(slot.name))
            if not isinstance(pick, str):
                pick = slot.default
            if pick:
                if slot_stats is not None:
                    slot_stats["active"] = slot_stats.get("active", 0) + 1
                    if pick in index.parts:
                        slot_stats["resolved"] = slot_stats.get("resolved", 0) + 1
            child_options = dict(inherited_options or {}) if inherit_slot_transforms else {}
            child_options.update(slot.transform_options)
            child_variables = dict(part_variables)
            child_variables.update(slot.variables)
            visit(
                pick,
                spath,
                child_options,
                child_variables,
                (*slot_chain, name, f"slot:{slot.name}"),
                ancestors | {name},
            )

    visit(main, "")
    for value in values:
        if value not in active_seen and value not in instance_count:
            visit(value, "")
    return active, unresolved


def _part_variable_scopes(
    active: list[str],
    index: VehicleIndex,
    variable_overrides: dict,
) -> tuple[dict, dict[str, dict]]:
    global_variables: dict = {}
    for name in active:
        for variable, value in index.parts[name].variables.items():
            global_variables.setdefault(variable, value)
    global_variables.update(variable_overrides)
    scopes = {
        name: {**global_variables, **index.part_variables.get(name, {})}
        for name in active
    }
    return global_variables, scopes


def _cargobox_preview_alignment(
    active: list[str],
    index: VehicleIndex,
    variables: dict | None = None,
    meshes_by_part: dict[str, tuple[str, ...]] | None = None,
) -> Optional[tuple[float, set[str], set[str], set[str], set[str]]]:
    if GAME_FORMULA:
        return None
    def meshes(part_name: str) -> tuple[str, ...]:
        if meshes_by_part is not None and part_name in meshes_by_part:
            return meshes_by_part[part_name]
        return index.parts[part_name].meshes

    cargo_parts = [
        part
        for name in active
        if (part := index.parts.get(name)) is not None
        and "cargobox" in part.name.casefold()
        and "upfit" in part.slot_type.casefold()
    ]
    cab_parts = [
        part
        for name in active
        if (part := index.parts.get(name)) is not None
        and part.slot_type.casefold().endswith("_cab")
        and any(
            any(token in mesh.casefold() for token in ("daycab", "sleepercab", "cabover"))
            for mesh in meshes(part.name)
        )
    ]
    if not cab_parts:
        cab_parts = [
            part
            for name in active
            if (part := index.parts.get(name)) is not None
            and part.slot_type.casefold().endswith("_cab")
            and meshes(part.name)
            and jbeam_node_positions(part.node_rows, variables=variables)
        ]
    if len(cargo_parts) != 1 or not cab_parts:
        return None

    shift_y = 0.0

    alignment_roots = {cargo_parts[0].name}
    cargo_slot_type = cargo_parts[0].slot_type
    alignment_roots.update(
        part.name
        for name in active
        if (part := index.parts.get(name)) is not None
        and any(slot_accepts(slot, cargo_parts[0]) for slot in part.slots)
    )
    subtree = set(alignment_roots)
    pending = list(alignment_roots)
    while pending:
        parent = index.parts[pending.pop()]
        for slot in parent.slots:
            for child_name in active:
                child = index.parts.get(child_name)
                if child is not None and child_name not in subtree and slot_accepts(slot, child):
                    subtree.add(child_name)
                    pending.append(child_name)

    subtree_meshes = {mesh for name in subtree for mesh in meshes(name)}
    cab_meshes = {mesh for part in cab_parts for mesh in meshes(part.name)}
    box_meshes = set(meshes(cargo_parts[0].name))
    return shift_y, subtree, subtree_meshes, cab_meshes, box_meshes


def _derive_chosen(index: VehicleIndex, live_cf: set[str], main: str, exact=frozenset()) -> dict:
    by_slot: dict[str, list[str]] = {}
    for part in index.parts.values():
        for slot_type in (part.slot_types or ((part.slot_type,) if part.slot_type else ())):
            by_slot.setdefault(slot_type, []).append(part.name)

    def candidates(slot) -> list[str]:
        names: list[str] = []
        for slot_type in (slot.name, *getattr(slot, "allow_types", ())):
            for cand in by_slot.get(slot_type, ()):
                if cand not in names:
                    names.append(cand)
        if slot.default and slot.default in index.parts and slot.default not in names:
            names.append(slot.default)
        return names

    memo: dict[str, float] = {}
    visiting: set[str] = set()

    def score(name: str, depth: int = 0) -> float:
        if name in memo:
            return memo[name]
        part = index.parts.get(name)
        if part is None or name in visiting or depth > 30:
            return 0.0
        visiting.add(name)
        hits = sum(1 for mesh in part.meshes if mesh.casefold() in live_cf)
        total = hits - 0.5 * (len(part.meshes) - hits)
        if name in exact:
            total += 1000.0
        for slot in part.slots:
            total += max([0.0] + [score(c, depth + 1) for c in candidates(slot)])
        visiting.discard(name)
        memo[name] = total
        return total

    chosen: dict[str, str] = {}
    seen: set[str] = set()

    def walk(name: str, path: str, depth: int):
        part = index.parts.get(name)
        if part is None or depth > 40 or name in seen:
            return
        seen.add(name)
        for slot in part.slots:
            spath = f"{path}/{slot.name}"
            best_name, best_score = "", 0.0
            for cand in sorted(candidates(slot)):
                s = score(cand)
                if s > best_score or (s == best_score and s > 0 and cand == slot.default):
                    best_name, best_score = cand, s
            pick = best_name if best_score > 0 else slot.default
            if pick:
                chosen[spath.strip("/")] = pick
                walk(pick, spath, depth + 1)

    walk(main, "", 0)
    return chosen


def _backfill_parts(index: VehicleIndex, live_cf: set[str], active: list[str]) -> list[str]:
    covered = {m.casefold() for name in active for m in index.parts[name].meshes}
    uncovered = live_cf - covered
    taken: list[str] = []
    skip = set(active)
    while uncovered and len(taken) < 200:
        best, best_key = "", None
        for part in index.parts.values():
            if part.name in skip or not part.meshes:
                continue
            hits = sum(1 for m in part.meshes if m.casefold() in uncovered)
            if not hits:
                continue
            key = (hits, -(len(part.meshes) - hits), part.name)
            if best_key is None or key > best_key:
                best, best_key = part.name, key
        if not best:
            break
        taken.append(best)
        skip.add(best)
        uncovered -= {m.casefold() for m in index.parts[best].meshes}
    return taken


def _main_part(index: VehicleIndex, carid: str) -> str:
    part = index.parts.get(carid)
    if part is not None and part.slot_type == "main":
        return carid
    return index.main_part()


def _dae_dirs(index: VehicleIndex, active: list[str], carid: str) -> tuple[tuple, tuple]:
    dirs: set[str] = {f"vehicles/{carid}/", f"vehicles/common/{carid}/"}
    shallow: set[str] = set()
    for name in active:
        file = index.parts[name].file
        pieces = file.lower().split("/")
        if len(pieces) > 2 and pieces[1] != "common" and pieces[1] != carid.lower():
            dirs.add(f"vehicles/common/{pieces[1]}/")
        folder = file.rsplit("/", 1)[0] + "/" if "/" in file else ""
        if not folder:
            continue
        if folder.lower() in ("vehicles/", "vehicles/common/"):
            shallow.add(folder)
        else:
            dirs.add(folder)
    return tuple(sorted(dirs)), tuple(sorted(shallow))


_CACHE: dict[tuple, PartPlan] = {}


def _mtime(path: str) -> float:
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


def compute_placements(
    roots,
    carid,
    chosen,
    content_dir="",
    mesh_names=None,
    inherit_slot_transforms: bool = True,
):
    plan = compute_part_plan(
        roots, carid, chosen, content_dir, mesh_names, inherit_slot_transforms)
    return plan.placements, plan.notes


def compute_part_plan(
    roots: list[str],
    carid: str,
    chosen: dict,
    content_dir: str = "",
    mesh_names=None,
    inherit_slot_transforms: bool = True,
) -> PartPlan:
    raw_chosen = chosen or {}
    variable_overrides = raw_chosen.get("__variables")
    variable_overrides = {
        key: value for key, value in variable_overrides.items() if isinstance(key, str)
    } if isinstance(variable_overrides, dict) else {}
    chosen = {k: v for k, v in raw_chosen.items()
              if isinstance(k, str) and k != "__variables" and isinstance(v, str)}
    exact = frozenset(v for k, v in chosen.items() if k.startswith(ACTIVE_PREFIX) and v)
    chosen = {k: v for k, v in chosen.items() if not k.startswith(ACTIVE_PREFIX)}
    mesh_names = frozenset(n for n in (mesh_names or ()) if isinstance(n, str) and n)
    if not any(chosen.values()) and not mesh_names and not exact:
        return PartPlan()
    cache_key = (
        carid, tuple(sorted(exact)), tuple((r, _mtime(r)) for r in roots), tuple(sorted(chosen.items())),
        tuple(sorted((key, repr(value)) for key, value in variable_overrides.items())),
        () if chosen else tuple(sorted(mesh_names)),
        inherit_slot_transforms,
    )
    hit = _CACHE.get(cache_key)
    if hit is not None:
        return hit

    notes: list[str] = []
    vfs = VehicleFS(roots)
    content_dir = content_dir or find_beamng_content()
    index = build_part_index(vfs, carid)
    derived = not chosen
    live_cf = {n.casefold() for n in mesh_names}
    live_cf |= {base_mesh_name(n).casefold() for n in mesh_names}
    main_name = ""

    slot_stats: dict[str, int] = {}

    def resolve():
        nonlocal chosen
        slot_stats.clear()
        if derived:
            chosen = _derive_chosen(index, live_cf, main_name, exact)
        if exact:
            known = [n for n in sorted(exact) if n in index.parts]
            chosen = dict(chosen)
            for i, n in enumerate(known):
                chosen[f"__exact{i}"] = n
        result_ = resolve_parts(
            index, chosen, main_name, slot_stats, inherit_slot_transforms,
            variable_overrides)
        if live_cf:
            extras = _backfill_parts(index, live_cf, result_[0])
            if extras:
                chosen = dict(chosen)
                for i, extra in enumerate(extras):
                    chosen[f"__live{i}"] = extra
                slot_stats.clear()
                result_ = resolve_parts(
                    index, chosen, main_name, slot_stats, inherit_slot_transforms,
                    variable_overrides)
        return result_

    if derived:
        covered = {m.casefold() for part in index.parts.values() for m in part.meshes}
        uncovered = {n for n in mesh_names if n.casefold() not in covered}
        if uncovered:
            add_common_parts(vfs, index, only_names=uncovered)
        main_name = _main_part(index, carid)
        if not any(m.casefold() in live_cf for part in index.parts.values() for m in part.meshes):
            return PartPlan(notes=["No part of the jbeams draws any of the live mesh names, so no "
                                   "part offsets were applied."])
    elif live_cf:
        covered = {m.casefold() for part in index.parts.values() for m in part.meshes}
        uncovered = {n for n in mesh_names if n.casefold() not in covered}
        if uncovered:
            add_common_parts(vfs, index, only_names=uncovered)
    active, unresolved = resolve()

    stems = car_stems(content_dir) if content_dir else []
    extra_cars: list[str] = []
    added_roots: list[str] = []
    for _round in range(2):
        owners = []
        for name in unresolved:
            owner = _owner_stem(name, stems)
            if owner and owner != carid and owner not in extra_cars and owner not in owners:
                owners.append(owner)
        if not owners:
            break
        for owner in owners[:4]:
            wanted_names = {n for n in unresolved if _owner_stem(n, stems) == owner}
            zip_path = os.path.join(content_dir, "vehicles", owner + ".zip")
            vfs.add_root(zip_path)
            if zip_path in vfs.roots:
                added_roots.append(zip_path)
                other = build_part_index(vfs, owner, only_names=wanted_names)
                for part in other.parts.values():
                    index.parts.setdefault(part.name, part)
                index.errors += other.errors
            extra_cars.append(owner)
        active, unresolved = resolve()
    for _round in range(12):
        if not unresolved:
            break
        known_parts = len(index.parts)
        add_common_parts(vfs, index, only_names=unresolved)
        active, unresolved = resolve()
        if len(index.parts) == known_parts:
            break

    unresolved = [n for n in unresolved
                  if n.startswith(carid) or _owner_stem(n, stems) == carid]
    if exact and derived:
        fitted = [n for n in active
                  if index.parts[n].name in exact or index.parts[n].slot_type == "main"]
        if len(fitted) >= max(1, len(exact & set(index.parts)) // 2):
            active = fitted
    for err in index.errors[:5]:
        notes.append(f"jbeam not readable: {err}")
    if not active:
        notes.append("None of the live parts could be found in the jbeams, so no part offsets were applied.")
        return PartPlan(notes=notes)
    if unresolved:
        shown = ", ".join(unresolved[:6]) + (" ..." if len(unresolved) > 6 else "")
        notes.append(f"{len(unresolved)} part(s) of the car were not found in the jbeams: {shown}")

    component_values: dict = {}
    variable_values: dict = {}
    for name in active:
        part = index.parts[name]
        for component, values in part.components.items():
            if isinstance(values, dict):
                existing = component_values.get(component)
                if not isinstance(existing, dict):
                    existing = {}
                existing.update(values)
                component_values[component] = existing
            else:
                component_values[component] = values
        for variable, value in part.variables.items():
            variable_values.setdefault(variable, value)
    variable_values, part_variable_values = _part_variable_scopes(
        active, index, variable_overrides)
    flexbody_rows_by_part: dict[str, tuple] = {}
    prop_rows_by_part: dict[str, tuple[dict, ...]] = {}
    flex_meshes_by_part: dict[str, tuple[str, ...]] = {}
    meshes_by_part: dict[str, tuple[str, ...]] = {}
    for name in active:
        part = index.parts[name]
        flex_rows, flex_errors = active_flexbody_rows(
            part.flexbody_rows, component_values, part_variable_values[name]
        )
        prop_rows, prop_errors = active_prop_rows(
            part.prop_rows, component_values, part_variable_values[name])
        flexbody_rows_by_part[name] = flex_rows
        flex_meshes = tuple(
            row[0] for row in flex_rows
            if isinstance(row, list) and row and isinstance(row[0], str) and row[0] != "mesh"
        )
        flex_meshes_by_part[name] = flex_meshes
        prop_rows_by_part[name] = prop_rows
        prop_meshes = tuple(dict.fromkeys(prop["mesh"] for prop in prop_rows))
        meshes_by_part[name] = tuple(dict.fromkeys((*flex_meshes, *prop_meshes)))
        notes.extend(f"{name}: {error}" for error in (*flex_errors, *prop_errors))

    node_positions: dict = {}
    raw_node_positions: dict = {}

    def merge_node_positions(target: dict, rows: dict) -> None:
        for node, position in rows.items():
            previous = target.get(node)
            if previous is None or sum(value != 0.0 for value in position) > sum(
                value != 0.0 for value in previous
            ):
                target[node] = position

    for name in active:
        part = index.parts[name]
        variables = part_variable_values[name]
        raw_nodes = jbeam_node_positions(
            part.node_rows, component_values, variables)
        transformed_nodes = jbeam_node_positions(
            part.node_rows, component_values, variables,
            index.part_transform_options.get(name),
        )
        merge_node_positions(raw_node_positions, raw_nodes)
        merge_node_positions(node_positions, transformed_nodes)
    wheel_group_positions: dict = {}
    raw_wheel_group_positions: dict = {}
    for name in active:
        part = index.parts[name]
        wheel_sections = part.wheel_sections or (
            ("pressureWheels", part.pressure_wheel_rows),
            ("wheels", part.wheel_rows),
        )
        for section, rows in wheel_sections:
            wheel_group_positions.update(
                compute_wheel_group_positions(
                    rows,
                    node_positions,
                    component_values,
                    part_variable_values[name],
                    swap_nodes=section != "pressureWheels",
                    pressure_wheel=section == "pressureWheels",
                )
            )
            raw_wheel_group_positions.update(
                compute_wheel_group_positions(
                    rows,
                    raw_node_positions,
                    component_values,
                    part_variable_values[name],
                    swap_nodes=section != "pressureWheels",
                    pressure_wheel=section == "pressureWheels",
                )
            )

    prop_placements_by_part: dict[str, dict[str, tuple[FlexbodyPlacement, ...]]] = {}
    for name in active:
        resolved_props, errors = resolve_prop_rows(
            prop_rows_by_part[name], node_positions, component_values, part_variable_values[name],
            index.part_transform_options.get(name),
        )
        placed: dict[str, list[FlexbodyPlacement]] = {}
        for row in resolved_props:
            placement = prop_placement(row)
            if placement is None:
                errors += (f"{row['mesh']}: skipped prop with an unusable node frame",)
                continue
            placement = replace(placement, is_prop=True)
            placed.setdefault(row["mesh"], []).append(placement)
        prop_placements_by_part[name] = {
            mesh: tuple(items) for mesh, items in placed.items()
        }
        valid_prop_meshes = set(placed)
        meshes_by_part[name] = tuple(dict.fromkeys(
            (*flex_meshes_by_part[name], *(
                mesh for mesh in (prop["mesh"] for prop in prop_rows_by_part[name])
                if mesh in valid_prop_meshes
            ))
        ))
        notes.extend(f"{name}: {error}" for error in errors)
    cargo_alignment = _cargobox_preview_alignment(
        active, index, variable_values, meshes_by_part
    )
    cargo_shift_y, cargo_parts, cargo_meshes, cab_meshes, box_meshes = (
        cargo_alignment if cargo_alignment is not None
        else (0.0, set(), set(), set(), set())
    )
    wheel_section_count = 0
    wheel_row_count = 0
    for part_name in active:
        for _, rows in index.parts[part_name].wheel_sections:
            if not isinstance(rows, (list, tuple)) or not rows:
                continue
            wheel_section_count += 1
            wheel_row_count += sum(1 for row in rows[1:] if isinstance(row, list))

    result: Placements = {}
    anchored_all: set = set()
    wheel_meshes_all: set = set()
    wheel_placements_all: dict[str, tuple[FlexbodyPlacement, ...]] = {}
    dump: list[str] = []
    if _DEBUG_DUMP:
        dump.append(f"wheel groups: {wheel_group_positions}")
    for name in active:
        part = index.parts[name]
        inherited_options = index.part_transform_options.get(name, {})
        flexbody_options = inherited_options
        if name in cargo_parts:
            flexbody_options = {
                key: value for key, value in inherited_options.items()
                if not (
                    isinstance(key, str)
                    and re.fullmatch(r"node(?:Offset|Move)\d{0,2}", key)
                )
            }
        placements_by_mesh, errors = flexbody_placements(
            flexbody_rows_by_part[name], component_values, raw_wheel_group_positions,
            part_variable_values[name], flexbody_options,
        )
        if _DEBUG_DUMP:
            chain = " > ".join(index.part_slot_chains.get(name, (name,)))
            options_text = repr(inherited_options)
            transform_variables = {
                key: value for key, value in part_variable_values[name].items()
                if key in options_text or (key.startswith("$") and key[1:] in options_text)
            }
            dump.append(f"== {name}  file={part.file}  slot_chain={chain}"
                        f"  inherited_transforms={inherited_options}"
                        f"  transform_variables={transform_variables}"
                        f"  cargo={name in cargo_parts}")
            for section, rows in part.wheel_sections:
                if not isinstance(rows, (list, tuple)) or not rows:
                    continue
                header = rows[0]
                for row in rows[1:]:
                    if not isinstance(row, list):
                        continue
                    fields = {
                        str(header[index]).casefold().rstrip(":"): row[index]
                        for index in range(min(len(header), len(row)))
                        if isinstance(header[index], str)
                    }
                    for value in row:
                        if isinstance(value, dict):
                            fields.update({
                                str(key).casefold().rstrip(":"): item
                                for key, item in value.items()
                            })
                    node1, node2 = fields.get("node1"), fields.get("node2")
                    groups = tuple(
                        fields[key] for key in ("hubgroup", "group")
                        if isinstance(fields.get(key), str)
                    )
                    centers = {
                        group: wheel_group_positions.get(group) for group in groups
                    }
                    dump.append(
                        f"   {section} fields={fields}"
                        f" axis_nodes=({node1}:{node_positions.get(node1)},"
                        f" {node2}:{node_positions.get(node2)})"
                        f" group_centers={centers}"
                    )
            for row in flexbody_rows_by_part[name]:
                if not (isinstance(row, list) and row and isinstance(row[0], str)):
                    continue
                groups = row[1] if len(row) > 1 else ()
                groups = [groups] if isinstance(groups, str) else list(groups) \
                    if isinstance(groups, (list, tuple)) else []
                options = {}
                for value in row[1:]:
                    if isinstance(value, dict):
                        options.update(value)
                shown = {
                    k: v for k, v in options.items()
                    if str(k).casefold() in {
                        "pos", "position", "rot", "rotation", "scale", "ignorenodeoffset"
                    } or (
                        isinstance(k, str)
                        and re.fullmatch(r"node(?:Rotate|Offset|Move)\d{0,2}", k)
                    )
                }
                hit = next(
                    (g for g in flexbody_group_names(groups, part_variable_values[name])
                     if g in wheel_group_positions),
                    None,
                )
                dump.append(f"   row {row[0]}  groups={groups}  {shown}"
                            f"  anchor={hit}:{wheel_group_positions.get(hit)}")
        anchored = set()
        wheel_bound_rows = []
        for row in flexbody_rows_by_part[name]:
            if isinstance(row, list) and len(row) > 1 and isinstance(row[0], str):
                groups = flexbody_group_names(row[1], part_variable_values[name])
                if (
                    any(group in wheel_group_positions for group in groups)
                    or wheel_anchor_group(groups, wheel_group_positions) is not None
                ):
                    anchored.add(row[0])
                    wheel_bound_rows.append(row)
        anchored_all.update(anchored)
        wheel_placements_by_mesh, _wheel_errors = flexbody_placements(
            wheel_bound_rows,
            component_values,
            raw_wheel_group_positions,
            part_variable_values[name],
            flexbody_options,
        )
        for mesh, mesh_placements in wheel_placements_by_mesh.items():
            wheel_placements_all[mesh] = tuple(dict.fromkeys(
                (*wheel_placements_all.get(mesh, ()), *mesh_placements)
            ))
        wheel_meshes_all.update(wheel_placements_by_mesh)
        if name in cargo_parts:
            for mesh in flex_meshes_by_part[name]:
                if mesh not in cargo_meshes:
                    continue
                existing = placements_by_mesh.get(mesh, (FlexbodyPlacement(),))
                placements_by_mesh[mesh] = tuple(
                    FlexbodyPlacement(
                        (p.position[0], p.position[1] + cargo_shift_y, p.position[2]),
                        p.rotation, p.scale,
                        position_from_anchor=p.position_from_anchor,
                        node_transform_only=p.node_transform_only,
                        wheel_anchored=p.wheel_anchored,
                        anchor_groups=p.anchor_groups,
                        is_prop=p.is_prop)
                    for p in existing
                )
        if _DEBUG_DUMP:
            for mesh, placements in placements_by_mesh.items():
                finals = []
                for placement in placements:
                    matrix = rotation_matrix(placement.rotation)
                    finals.append({
                        "pos": tuple(round(c, 4) for c in placement.position),
                        "rot_euler": tuple(round(c, 3) for c in placement.rotation),
                        "rot_matrix": tuple(
                            tuple(round(float(c), 4) for c in row) for row in matrix
                        ),
                        "scale": tuple(round(c, 4) for c in placement.scale),
                    })
                dump.append(f"   final {mesh}: {finals}")
            for mesh, placements in prop_placements_by_part[name].items():
                finals = [tuple(round(c, 3) for c in p.position) for p in placements]
                dump.append(f"   prop {mesh}: {finals}")
        for mesh, placements in placements_by_mesh.items():
            if derived and not exact and mesh in result:
                continue
            result[mesh] = tuple(dict.fromkeys(
                (*result.get(mesh, ()), *placements)
            ))
        for mesh, placements in prop_placements_by_part[name].items():
            if derived and not exact and mesh in result:
                continue
            result[mesh] = result.get(mesh, ()) + placements
        notes.extend(f"{name}: {error}" for error in errors)

    if live_cf:
        drawn = {m.casefold() for name in active for m in meshes_by_part[name]}
        orphan = sorted(n for n in mesh_names
                        if n.casefold() not in drawn and base_mesh_name(n).casefold() not in drawn)
        if orphan:
            sample = ", ".join(orphan[:5]) + (" ..." if len(orphan) > 5 else "")
            notes.append(f"{len(orphan)} live mesh name(s) are drawn by no part found in the jbeams: {sample}")
    if (not GAME_FORMULA and cargo_alignment is None
            and any("cargobox" in index.parts[n].name.casefold() for n in active)):
        notes.append("A cargo box is fitted but could not be aligned behind the cab "
                     "(cab or box part not found), so it sits where its jbeam puts it.")

    dae_dirs, shallow_dirs = _dae_dirs(index, active, carid)
    if _DEBUG_DUMP:
        print(f"[DEBUG] model_preview.placement: {carid}: {len(active)} parts"
              f"{' (derived from meshes)' if derived else ''}, "
              f"{len(result)} placed meshes, {len(wheel_group_positions)} wheel groups, "
              f"{len(dae_dirs)} dae folders")
        for line in dump:
            print(f"[DEBUG] placement: {line}")
    mesh_part: dict = {}
    for name in active:
        for mesh in meshes_by_part[name]:
            mesh_part.setdefault(mesh, name)
    mesh_dirs: dict = {}
    for mesh, owner in mesh_part.items():
        owner_file = index.parts[owner].file
        if "/" in owner_file:
            mesh_dirs.setdefault(mesh.casefold(), owner_file.rsplit("/", 1)[0] + "/")
    cargo = ({"cab": frozenset(cab_meshes), "box": frozenset(box_meshes),
              "subtree": frozenset(cargo_meshes)} if cargo_alignment is not None else {})
    plan = PartPlan(result, notes, dae_dirs, shallow_dirs, tuple(added_roots), tuple(active),
                    tuple(mesh_part), mesh_part, cargo, frozenset(anchored_all), mesh_dirs,
                    active_slots=slot_stats.get("active", 0),
                    resolved_slots=slot_stats.get("resolved", 0),
                    wheel_group_positions=dict(wheel_group_positions),
                    wheel_meshes=frozenset(wheel_meshes_all),
                    wheel_section_count=wheel_section_count,
                    wheel_row_count=wheel_row_count,
                    wheel_placements=wheel_placements_all,
                    node_positions=dict(node_positions))
    for name in active:
        plan.glow_off.update(getattr(index.parts[name], "glow_off", {}) or {})
    plan.flex_meshes = frozenset(
        mesh for name in active for mesh in flex_meshes_by_part.get(name, ()))
    if len(_CACHE) > 16:
        _CACHE.clear()
    _CACHE[cache_key] = plan
    return plan
