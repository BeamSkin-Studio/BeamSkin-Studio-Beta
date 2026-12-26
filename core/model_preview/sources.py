from __future__ import annotations

import os
import re
import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable

import numpy as np

from core.uv_exporter import mod_locations
from core.uv_exporter.mod_locations import ModDaeSource

from core.model_preview.dae_geometry import (
    Cancelled,
    DaeParseError,
    PreviewModel,
    _always,
    apply_flexbody_placements,
    forget_texts,
    merge_models,
    open_ahead,
    parse_dae,
    parse_shape,
    start_parsing,
)
from core.model_preview.mesh_matching import format_assembly_summary, match_mesh_names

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
    resolve: Callable[[], object]
    key: str = ""
    carid: str = ""
    extra_roots: tuple = ()
    origin: tuple = ("", "")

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


_RESOLVE_LOCK = threading.RLock()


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


def _in_zip(zip_path: str, member: str, unpack):
    from core.model_preview.vehicle_fs import packed_file
    return lambda: packed_file(zip_path, member) or unpack()


def collect_sources(
    carid: str,
    extra_roots: tuple[str, ...] = (),
    variant: str = "",
) -> list[PreviewSource]:
    out: list[PreviewSource] = []
    if find_car_dae_sources is not None:
        try:
            for s in find_car_dae_sources(carid):
                resolve = lambda s=s: _materialize_game(s)
                if s.kind == "zip":
                    resolve = _in_zip(s.path, s.member, resolve)
                out.append(PreviewSource(s.label, resolve, carid=carid, extra_roots=tuple(extra_roots),
                                         origin=(s.path, s.member) if s.kind == "zip" else ("", "")))
        except Exception as e:
            print(f"[WARNING] model_preview: find_car_dae_sources failed: {type(e).__name__}: {e}")
    for s in mod_locations.find_dae_sources(carid, compiled=True):
        resolve = lambda s=s: mod_locations.materialize(s)
        if s.member:
            resolve = _in_zip(s.mod_path, s.member, resolve)
        out.append(PreviewSource(s.label, resolve, carid=carid, extra_roots=tuple(extra_roots),
                                 origin=(s.mod_path, s.member) if s.member else ("", "")))
    out.sort(key=lambda p: _rank(carid, p.label, variant))
    return out


_PREFETCHING = threading.Lock()


def prefetch(source: PreviewSource, uv_set: int) -> None:
    if not _PREFETCHING.acquire(blocking=False):
        return

    def shared_parts():
        try:
            from core.model_preview import configs, jbeam_reader
            if not jbeam_reader.common_is_indexed():
                roots = tuple(source.extra_roots) + configs.config_roots(source.carid)
                jbeam_reader.read_common_ahead(_material_vfs(source.carid, tuple(dict.fromkeys(roots))))
        except Exception:
            pass

    def run():
        try:
            if source.carid:
                threading.Thread(target=shared_parts, name="preview-shared-parts", daemon=True).start()
            open_ahead(source.resolve(), uv_set)
        except Exception:
            pass
        finally:
            _PREFETCHING.release()

    threading.Thread(target=run, name="preview-prefetch", daemon=True).start()


_VFS_CACHE: dict[tuple, VehicleFS] = {}
_VFS_LOCK = threading.Lock()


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
    with _VFS_LOCK:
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


class _ShownMaterials:

    def __init__(self, vfs, carid: str, chosen_parts, glow_off: dict | None):
        self.vfs, self._carid = vfs, carid
        self._chosen_parts, self._glow_off = chosen_parts, glow_off or {}
        self._lock = threading.Lock()
        self._skins = None
        self._known: dict = {}
        self._swapped: set = set()

    def of(self, names) -> dict:
        wanted = {name.casefold(): name for name in names if name}
        with self._lock:
            new = {name for key, name in wanted.items() if key not in self._known}
            if new:
                found = self._look_up(new)
                self._known.update({name.casefold(): found.get(name.casefold()) for name in new})
            return {key: self._known[key] for key in wanted if self._known[key] is not None}

    def report(self) -> None:
        if self._swapped:
            print(f"[DEBUG] model_preview: skin materials {sorted(self._swapped)}")

    def _look_up(self, needed: set) -> dict:
        from core.model_preview import material as material_mod

        vfs, carid = self.vfs, self._carid
        defs = material_mod.build_material_defs(vfs, carid, [], needed)
        try:
            from core.model_preview.bng_material import glow_off_materials
            missing = {n.casefold() for n in needed} - set(defs)
            glow = glow_off_materials(vfs, carid) if missing else {}
            offs = {name: glow[name] for name in missing if name in glow}
            for name in {n.casefold() for n in needed}:
                if name in self._glow_off:
                    offs[name] = self._glow_off[name]
            if offs:
                off_defs = material_mod.build_material_defs(vfs, carid, [], set(offs.values()))
                for name, off in offs.items():
                    if off.casefold() in off_defs:
                        defs[name] = off_defs[off.casefold()]
        except Exception as e:
            print(f"[WARNING] model_preview: glowMap materials unavailable: {type(e).__name__}: {e}")
        try:
            if self._skins is None:
                self._skins = _active_skins(vfs, carid, self._chosen_parts)
            if self._skins:
                wanted = {f"{name}.{slot}.{skin}": name for name in needed
                          for slot, skin in self._skins.items()}
                skin_defs = material_mod.build_material_defs(vfs, carid, [], set(wanted))
                for full, base in wanted.items():
                    definition = skin_defs.get(full.casefold())
                    if definition is not None:
                        defs[base.casefold()] = definition
                        self._swapped.add(full)
        except Exception as e:
            print(f"[WARNING] model_preview: skin materials unavailable: {type(e).__name__}: {e}")
        return defs


def _attach_material_defs(
    model: PreviewModel,
    source: PreviewSource,
    materials: _ShownMaterials,
    chosen_parts: dict | None = None,
) -> None:
    vfs = model.material_vfs = materials.vfs
    model.material_defs = materials.of({g.material for g in model.groups if g.material})
    materials.report()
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


_SHAPES_AT_ONCE = 3


class _PartsInUse:

    def __init__(self, on_used=lambda materials: None):
        self._plan = None
        self._known = threading.Event()
        self._on_used = on_used

    def decide(self, plan) -> None:
        self._plan = plan
        self._known.set()

    def __call__(self, nodes: dict):
        self._known.wait()
        plan = self._plan
        if plan is None or not plan.meshes:
            return None
        used = set(match_mesh_names(plan.meshes, nodes).values())
        cargo = {name.casefold() for names in plan.cargo.values() for name in names}
        if cargo:
            used |= {node for node in nodes if node.casefold() in cargo}
        self._on_used({material for node in used for material in nodes[node] if material})
        return used


def _extra_paths(source: PreviewSource, vfs, have, variant: str, mesh_names, plan) -> list:
    from core.model_preview.dae_search import find_extra_daes

    mapped = match_mesh_names(mesh_names, have)
    missing = {n for n in mesh_names if n not in mapped}
    return [v for v, _hits in find_extra_daes(
        vfs, source.carid, variant, missing,
        extra_dirs=plan.dae_dirs if plan is not None else (),
        shallow_dirs=plan.shallow_dirs if plan is not None else (),
        mesh_dirs=plan.mesh_dirs if plan is not None else None,
    )]


def _start_extra_models(source: PreviewSource, variant: str, mesh_names, uv_set: int, plan,
                        include_registered_mods: bool) -> None:
    from core.model_preview.dae_search import dae_names, shape_files

    vfs = _material_vfs(
        source.carid, tuple(source.extra_roots), include_registered_mods)
    path = source.resolve()
    name = os.path.basename(str(path)).lower()
    size = path.size if hasattr(path, "size") else os.path.getsize(path)
    main = next((v for v in shape_files(vfs, f"vehicles/{source.carid}/")
                 if v.rsplit("/", 1)[-1].lower() == name and (vfs.version(v) or [None])[0] == size), None)
    if main is None:
        return
    for root in plan.extra_roots:
        vfs.add_root(root)
    paths = _extra_paths(source, vfs, set(dae_names(vfs, main)), variant, mesh_names, plan)

    def read():
        waiting = list(paths)
        running: list = []
        while waiting or running:
            while waiting and len(running) < _SHAPES_AT_ONCE:
                running.append(start_parsing(lambda v=waiting.pop(0): vfs.shape_file(v), uv_set))
            try:
                running.pop(0)()
            except Exception:
                pass

    threading.Thread(target=read, name="preview-extra-shapes", daemon=True).start()


def _start_extra_shapes(
    source: PreviewSource, have, variant: str, mesh_names, uv_set: int, plan=None,
    include_registered_mods: bool = True, only=None, wanted=_always,
) -> list:
    from core.model_preview.dae_search import find_variant_daes

    vfs = _material_vfs(
        source.carid, tuple(source.extra_roots), include_registered_mods)
    if plan is not None:
        for root in plan.extra_roots:
            vfs.add_root(root)
    if mesh_names:
        vpaths = _extra_paths(source, vfs, have, variant, mesh_names, plan)
    else:
        vpaths = find_variant_daes(vfs, source.carid, variant)
    slots = threading.BoundedSemaphore(_SHAPES_AT_ONCE)
    return [(vpath, start_parsing(lambda v=vpath: vfs.shape_file(v), uv_set, only, wanted, slots))
            for vpath in vpaths]


def _extra_models(
    source: PreviewSource, primary: PreviewModel, variant: str, shapes: list,
    include_registered_mods: bool = True, on_model=lambda model: None,
) -> dict:
    from core.model_preview import material as material_mod
    from core.model_preview.dae_search import dae_names

    out = {"models": [], "labels": [], "warnings": [], "names": set(),
           "variant_materials": frozenset(), "targets": set()}
    vfs = _material_vfs(
        source.carid, tuple(source.extra_roots), include_registered_mods)
    key = _squash(variant)
    primary_materials = {group.material.casefold() for group in primary.groups}
    for vpath, reading in shapes:
        label = os.path.basename(vpath)
        try:
            model = reading()
        except Cancelled:
            raise
        except Exception as e:
            out["warnings"].append(f"{label}: could not load ({type(e).__name__}: {e})")
            continue
        out["models"].append(model)
        on_model(model)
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
    on_materials=None,
    used_first: bool = False,
) -> PreviewModel:
    announced: set = set()
    announcing = threading.Lock()

    def announce(names: set):
        if on_materials is None or not source.carid:
            return
        with announcing:
            names = names - announced
            announced.update(names)
        if names:
            tell(lambda: shown_materials().of(names))

    def tell(find):
        try:
            on_materials(_material_vfs(
                source.carid, tuple(source.extra_roots), include_registered_mods), find)
        except Exception as e:
            print(f"[DEBUG] model_preview: materials not announced: {type(e).__name__}: {e}")

    shown: list = [None, None]

    def shown_materials() -> _ShownMaterials:
        with announcing:
            if shown[1] is None or shown[0] is not plan:
                shown[:] = plan, _ShownMaterials(
                    _material_vfs(source.carid, tuple(source.extra_roots), include_registered_mods),
                    source.carid, chosen_parts, plan.glow_off if plan is not None else None)
            return shown[1]

    in_use = None
    if used_first and source.carid and chosen_parts and not mesh_names and game_placements is None:
        in_use = _PartsInUse(announce)
    reading = start_parsing(source.resolve, uv_set, in_use)
    if on_materials is not None and source.carid:
        tell(None)
    notes: list[str] = []
    plan = None
    plan_tried = False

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
            notes.append(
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
            notes.append(f"Part placement failed: {type(e).__name__}: {e}")
            return None

    if source.carid and (chosen_parts or mesh_names):
        try:
            plan = make_plan(mesh_names)
            if plan is not None and plan.extra_roots:
                vfs = _material_vfs(source.carid, tuple(source.extra_roots), include_registered_mods)
                for root in plan.extra_roots:
                    vfs.add_root(root)
        finally:
            if in_use is not None:
                in_use.decide(plan)
        if in_use is None and plan is not None and (mesh_names or plan.meshes):
            try:
                _start_extra_models(source, variant, mesh_names or set(plan.meshes), uv_set, plan,
                                    include_registered_mods)
            except Exception as e:
                print(f"[DEBUG] model_preview: no head start for the other models: {type(e).__name__}: {e}")
    search_names = mesh_names or (set(plan.meshes) if plan is not None and plan.meshes else None)

    first_notes = list(notes)

    def assemble(reading, only=None, wanted=_always, again: bool = False) -> PreviewModel:
        nonlocal plan, notes
        extra_warnings: list[str] = []

        def start_extra(have):
            return _start_extra_shapes(
                source, have, variant, search_names, uv_set, plan,
                include_registered_mods=include_registered_mods, only=only, wanted=wanted)

        shapes = None
        if only is not None:
            try:
                shapes = start_extra(reading.nodes())
            except Exception:
                shapes = None
        primary = reading()
        primary.warnings.extend(first_notes)
        notes = primary.warnings
        models, labels = [primary], [source.label]

        def tell_materials(model):
            if again:
                return
            nodes = {group.node for group in model.groups}
            used = set(match_mesh_names(search_names, nodes).values()) if search_names else nodes
            announce({group.material for group in model.groups if group.material and group.node in used})

        tell_materials(primary)
        extra = None
        if source.carid and (search_names or variant):
            try:
                if shapes is None:
                    shapes = start_extra({group.node for group in primary.groups})
                extra = _extra_models(
                    source, primary, variant, shapes,
                    include_registered_mods=include_registered_mods, on_model=tell_materials,
                )
                models += extra["models"]
                labels += extra["labels"]
                extra_warnings = extra["warnings"]
            except Cancelled:
                raise
            except Exception as e:
                print(f"[WARNING] model_preview: variant body lookup failed: {type(e).__name__}: {e}")
                extra_warnings.append(f"Variant body lookup failed: {type(e).__name__}: {e}")
            finally:
                forget_texts()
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
            from core.model_preview import game_placements as placing
            from core.model_preview.beamng_parts import base_mesh_name
            placements, game_moved = placing.merge(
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
            sets = [
                frozenset(match_mesh_names(visible_meshes, {g.node for g in m.groups}).values())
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
                if not again:
                    print(f"[WARNING] model_preview: {warning}")
            if missing_wheel_meshes:
                sample = ", ".join(missing_wheel_meshes[:8])
                warning = (
                    f"{len(missing_wheel_meshes)} active wheel-associated mesh name(s) did not match "
                    f"a DAE group: {sample}"
                )
                extra_warnings.append(warning)
                if not again:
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
        dae_materials = {group.material.casefold() for group in merged.groups}
        if len(models) > 1:
            from core.model_preview import material as material_mod
            vfs = _material_vfs(
                source.carid, tuple(source.extra_roots), include_registered_mods)
            car_targets = material_mod.skin_target_materials(vfs, source.carid)
            if car_targets is not None or extra["targets"]:
                merged.skin_materials = (
                    frozenset(set(car_targets or ()) | set(extra["targets"])) & dae_materials
                )
        if source.carid and variant and not _single_layer_variant(source.carid, variant):
            from core.model_preview.skin_template import variant_materials
            second = variant_materials(source.carid, variant)
            if second is None:
                second = extra["variant_materials"] if extra else ()
            merged.variant_skin_materials = frozenset(second) & dae_materials
        try:
            if source.carid:
                _attach_material_defs(merged, source, shown_materials(), chosen_parts)
        except Exception as e:
            print(f"[WARNING] model_preview: material lookup failed: {type(e).__name__}: {e}")
        _log_renderer_groups(merged)
        return merged

    if in_use is None or plan is None or not plan.meshes:
        return assemble(reading)
    model = assemble(reading, in_use)
    if any(group.pending for group in model.groups):
        model.rest = lambda wanted=_always: assemble(
            start_parsing(source.resolve, uv_set, None, wanted), wanted=wanted, again=True)
    return model
