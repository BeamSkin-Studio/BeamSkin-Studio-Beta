from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, replace

import numpy as np

from .jbeam_reader import FlexbodyPlacement

_DEBUG_DUMP = os.environ.get("BEAMSKIN_PLACEMENT_DEBUG", "0").strip() not in ("", "0")


@dataclass
class PreviewGroup:
    name: str
    node: str
    material: str
    first: int
    count: int
    has_uv: bool
    uv_sets: int = 0
    uv_fallback: bool = False
    uv_range: tuple = ()
    source: str = ""
    part: str = ""
    active: bool = True
    node_offset: tuple = (0.0, 0.0, 0.0)
    parent_offset: tuple = (0.0, 0.0, 0.0)
    node_rotation: tuple = ()


def _node_rotation(lin: np.ndarray, axis_fix: np.ndarray) -> tuple:
    try:
        u, _, vt = np.linalg.svd(np.asarray(lin, dtype=np.float64))
    except np.linalg.LinAlgError:
        return ()
    rotation = u @ vt
    if np.linalg.det(rotation) < 0:
        return ()
    rotation = axis_fix @ rotation @ axis_fix.T
    if np.abs(rotation - np.eye(3)).max() < 1e-6:
        return ()
    return tuple(float(v) for v in rotation.reshape(-1))


@dataclass
class PreviewModel:
    groups: list[PreviewGroup]
    vertices: np.ndarray
    bounds_min: np.ndarray
    bounds_max: np.ndarray
    warnings: list[str] = field(default_factory=list)
    uv_set_count: int = 1
    skin_materials: frozenset[str] | None = None
    variant_skin_materials: frozenset[str] = frozenset()
    template_skin_bases: frozenset[str] | None = None
    material_defs: dict = field(default_factory=dict)
    material_vfs: object = None
    assembly_summary: str = ""
    paints: tuple = ()
    plate_text: str = ""
    colors: np.ndarray | None = None

    @property
    def triangle_count(self) -> int:
        return int(self.vertices.shape[0] // 3)


from .jbeam_reader import GAME_FORMULA as _GAME_FORMULA


class DaeParseError(Exception):
    pass


def _placement_is_local_asset(vertices: np.ndarray) -> bool:
    positions = vertices[:, :3]
    lower = positions.min(axis=0)
    upper = positions.max(axis=0)
    center = (lower + upper) * 0.5
    center_distance = float(np.linalg.norm(center))
    origin_inside = bool(np.all(lower <= 0.0) and np.all(upper >= 0.0))
    extent = float(np.linalg.norm(upper - lower))
    return center_distance <= 0.25 or (
        origin_inside and center_distance <= 0.75 and extent <= 1.5
    )


def _placement_key(placement) -> tuple:
    return (
        tuple(round(float(v), 4) for v in placement.position),
        tuple(round(float(v), 3) for v in placement.rotation),
    )


def _prop_is_local_asset(source_center, placements, axis, local_keys=frozenset()) -> bool:
    if not any(_placement_key(p) in local_keys for p in placements):
        return False
    origin_distance = float(np.linalg.norm(source_center))
    if origin_distance > 0.75:
        return False
    targets = [axis @ np.asarray(p.position, dtype=np.float64) for p in placements]
    return all(
        float(np.linalg.norm(source_center - target)) > 2.0 * origin_distance
        for target in targets
    )


def _lateral_hub_anchor(group: PreviewGroup, placements: tuple[FlexbodyPlacement, ...]):
    folded = group.node.casefold()
    if len(placements) != 1 or not (
        folded.startswith("wheelhub_") or "_hub_" in folded
    ):
        return None
    placement = placements[0]
    if len(set(placement.anchor_groups)) > 1:
        return None
    if abs(placement.position[0]) < 1e-6:
        return None
    return placement.position[0]


def _is_wheel_anchored_attachment(
    group: PreviewGroup,
    placements: tuple[FlexbodyPlacement, ...],
) -> bool:
    if any(
        placement.position_from_anchor or placement.wheel_anchored
        for placement in placements
    ):
        return True
    label = " ".join((group.name, group.node, group.part)).casefold()
    if any(token in label for token in ("tire", "tyre", "rim", "hubcap")):
        return True
    return bool(placements) and all(
        placement.node_transform_only for placement in placements
    ) and any(
        token in label for token in ("caliper", "disc", "rotor")
    )


def apply_flexbody_placements(
    model: PreviewModel,
    placements: dict[str, tuple[FlexbodyPlacement, ...]],
    wheel_group_positions: dict[str, tuple[float, float, float]] | None = None,
    flex_meshes=frozenset(),
) -> None:
    if not placements and not (_GAME_FORMULA and flex_meshes):
        return

    axis = np.array([
        [1.0, 0.0, 0.0],
        [0.0, 0.0, 1.0],
        [0.0, -1.0, 0.0],
    ])
    wheel_centers = [
        axis @ np.asarray(position, dtype=np.float64)
        for position in (wheel_group_positions or {}).values()
    ]
    new_groups: list[PreviewGroup] = []
    blocks: list[np.ndarray] = []
    matched: set[str] = set()
    cursor = 0
    local_prop_keys = {
        _placement_key(p)
        for group in model.groups
        for p in placements.get(group.node, ())
        if p.is_prop and _placement_is_local_asset(
            model.vertices[group.first:group.first + group.count]
        )
    }

    flex_cf = {str(m).casefold() for m in flex_meshes}
    for group in model.groups:
        group_placements = placements.get(group.node)
        if not group_placements:
            block = model.vertices[group.first:group.first + group.count]
            if _GAME_FORMULA and any(group.node_offset) and group.node.casefold() in flex_cf:
                block = block.copy()
                block[:, :3] -= np.asarray(group.node_offset, dtype=block.dtype)
            new_groups.append(replace(group, first=cursor))
            blocks.append(block)
            cursor += block.shape[0]
            continue

        matched.add(group.node)
        original = model.vertices[group.first:group.first + group.count]
        game_flexbody = _GAME_FORMULA and not any(p.is_prop for p in group_placements)
        node_local = bool(group_placements) and all(p.node_local for p in group_placements)
        drop_rotation = node_local and all(p.node_local_rotation for p in group_placements)
        if node_local and (any(group.node_offset) or (drop_rotation and group.node_rotation)):
            original = original.copy()
            original[:, :3] -= np.asarray(group.node_offset, dtype=original.dtype)
            if drop_rotation and group.node_rotation:
                rotation = np.asarray(group.node_rotation, dtype=np.float64).reshape(3, 3)
                original[:, :3] = original[:, :3] @ rotation
                original[:, 3:6] = original[:, 3:6] @ rotation
        elif _GAME_FORMULA and not game_flexbody and any(group.parent_offset):
            original = original.copy()
            original[:, :3] -= np.asarray(group.parent_offset, dtype=original.dtype)
        if game_flexbody and any(group.node_offset):
            original = original.copy()
            original[:, :3] -= np.asarray(group.node_offset, dtype=original.dtype)
        game_exact = all(p.game_exact for p in group_placements)
        local_asset = (game_flexbody or game_exact or node_local
                       or _placement_is_local_asset(original))
        source_center = (
            (original[:, :3].min(axis=0) + original[:, :3].max(axis=0)) * 0.5
        )
        if not local_asset and any(p.is_prop for p in group_placements):
            local_asset = _prop_is_local_asset(
                source_center, group_placements, axis, local_prop_keys
            )
        if not local_asset:
            target_x = _lateral_hub_anchor(group, group_placements)
            if target_x is not None:
                block = original.copy()
                delta_x = target_x - float(source_center[0])
                block[:, 0] += delta_x
                if _DEBUG_DUMP:
                    print(
                        f"[DEBUG] model preview hub anchor: node='{group.node}' "
                        f"source_x={source_center[0]:.4f} target_x={target_x:.4f} "
                        f"delta_x={delta_x:.4f}"
                    )
                new_groups.append(replace(group, first=cursor))
                blocks.append(block)
                cursor += block.shape[0]
                continue

        wheel_attachment = _is_wheel_anchored_attachment(group, group_placements)
        transforms = []
        for placement in group_placements:
            rx, ry, rz = np.radians(placement.rotation)
            sx, sy, sz = placement.scale
            cx, cy, cz = np.cos([rx, ry, rz])
            sin_x, sin_y, sin_z = np.sin([rx, ry, rz])
            rotate_x = np.array([
                [1.0, 0.0, 0.0],
                [0.0, cx, -sin_x],
                [0.0, sin_x, cx],
            ])
            rotate_y = np.array([
                [cy, 0.0, sin_y],
                [0.0, 1.0, 0.0],
                [-sin_y, 0.0, cy],
            ])
            rotate_z = np.array([
                [cz, -sin_z, 0.0],
                [sin_z, cz, 0.0],
                [0.0, 0.0, 1.0],
            ])
            linear = axis @ rotate_y @ rotate_x @ rotate_z @ np.diag([sx, sy, sz]) @ axis.T
            translation = axis @ np.asarray(placement.position, dtype=np.float64)
            transforms.append((placement, linear, translation))

        has_authored_transform = any(
            not placement.position_from_anchor and not placement.node_transform_only
            for placement, _, _ in transforms
        )
        absolute_wheel_targets = (
            not game_flexbody
            and bool(wheel_centers)
            and has_authored_transform
            and not any(placement.is_prop for placement, _, _ in transforms)
            and all(
                min(
                    float(np.linalg.norm(
                        linear @ source_center + translation - wheel_center
                    ))
                    for wheel_center in wheel_centers
                ) <= 1.0
                for _, linear, translation in transforms
            )
        )
        world_space_rows = not local_asset and not absolute_wheel_targets and (
            not wheel_attachment
            or all(placement.position_from_anchor for placement, _, _ in transforms)
        )
        reference_linear = np.eye(3)
        reference_translation = np.zeros(3)
        inverse_reference = np.eye(3)
        if world_space_rows:
            reference_index = min(
                range(len(transforms)),
                key=lambda index: np.linalg.norm(
                    transforms[index][2] - source_center
                ),
            )
            _, reference_linear, reference_translation = transforms[reference_index]
            try:
                inverse_reference = np.linalg.inv(reference_linear)
            except np.linalg.LinAlgError:
                inverse_reference = np.linalg.pinv(reference_linear)

        for placement_index, (placement, linear, translation) in enumerate(
            transforms, start=1
        ):
            block = original.copy()
            if world_space_rows:
                applied_linear = linear @ inverse_reference
                relative_translation = translation - reference_translation
                block[:, :3] = (
                    (block[:, :3] - source_center) @ applied_linear.T
                    + source_center + relative_translation
                )
            elif local_asset:
                applied_linear = linear
                block[:, :3] = block[:, :3] @ applied_linear.T + translation
            else:
                applied_linear = linear
                block[:, :3] = block[:, :3] @ applied_linear.T + translation
            try:
                normal_matrix = np.linalg.inv(applied_linear).T
            except np.linalg.LinAlgError:
                normal_matrix = np.linalg.pinv(applied_linear).T
            normals = block[:, 3:6] @ normal_matrix.T
            lengths = np.linalg.norm(normals, axis=1, keepdims=True)
            lengths[lengths == 0] = 1.0
            block[:, 3:6] = normals / lengths
            if np.linalg.det(applied_linear) < 0 and block.shape[0] % 3 == 0:
                triangles = block.reshape((-1, 3, block.shape[1]))
                triangles[:, [1, 2], :] = triangles[:, [2, 1], :]
                block = triangles.reshape((-1, block.shape[1]))

            name = group.name
            if len(group_placements) > 1:
                name = f"{name}@jbeam{placement_index}"
            new_groups.append(replace(group, name=name, first=cursor))
            blocks.append(block)
            cursor += block.shape[0]

    missing = sorted(set(placements) - matched)
    if missing:
        names = ", ".join(missing[:5]) + (" ..." if len(missing) > 5 else "")
        model.warnings.append(f"JBeam placement mesh(es) not found in the DAE: {names}")
    if blocks:
        model.groups = new_groups
        model.vertices = np.ascontiguousarray(np.concatenate(blocks, axis=0))
        model.bounds_min = model.vertices[:, :3].min(axis=0)
        model.bounds_max = model.vertices[:, :3].max(axis=0)


def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _floats(text: str | None) -> np.ndarray:
    if not text or not text.strip():
        return np.zeros(0, dtype=np.float64)
    return np.array(text.split(), dtype=np.float64)


def _ints(text: str | None) -> np.ndarray:
    if not text or not text.strip():
        return np.zeros(0, dtype=np.int64)
    return np.array(text.split(), dtype=np.int64)


def _children(el, name: str):
    return [c for c in el if _local(c.tag) == name]


def _child(el, name: str):
    for c in el:
        if _local(c.tag) == name:
            return c
    return None


def _ref(value: str | None) -> str:
    return (value or "").lstrip("#")


def _read_source(src) -> tuple[np.ndarray, int]:
    arr_el = None
    for c in src:
        if _local(c.tag) in ("float_array", "double_array"):
            arr_el = c
            break
    data = _floats(arr_el.text if arr_el is not None else "")
    stride = 0
    tc = _child(src, "technique_common")
    if tc is not None:
        acc = _child(tc, "accessor")
        if acc is not None:
            stride = int(acc.get("stride", "1"))
    if stride <= 0:
        stride = 3
    usable = (data.size // stride) * stride
    return data[:usable].reshape(-1, stride), stride


def _triangulate(vcount: np.ndarray) -> np.ndarray:
    starts = np.concatenate(([0], np.cumsum(vcount)[:-1])).astype(np.int64)
    parts = []
    for n in np.unique(vcount):
        if n < 3:
            continue
        s = starts[vcount == n]
        for i in range(1, int(n) - 1):
            parts.append(np.stack([s, s + i, s + i + 1], axis=1))
    if not parts:
        return np.zeros((0, 3), dtype=np.int64)
    return np.concatenate(parts, axis=0)


class _Prim:
    __slots__ = ("symbol", "pos", "nrm", "uv", "uv_sets", "uv_fallback", "uv0", "uv1", "col")

    def __init__(self, symbol, pos, nrm, uv, uv_sets=1, uv_fallback=False, uv0=None, uv1=None, col=None):
        self.col = col
        self.uv0 = uv0
        self.uv1 = uv1
        self.symbol = symbol
        self.pos = pos
        self.nrm = nrm
        self.uv = uv
        self.uv_sets = uv_sets
        self.uv_fallback = uv_fallback


def _flat_normals(pos: np.ndarray) -> np.ndarray:
    tri = pos.reshape(-1, 3, 3)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    length = np.linalg.norm(n, axis=1, keepdims=True)
    length[length == 0] = 1.0
    n = n / length
    return np.repeat(n, 3, axis=0)


def _parse_geometry(geom, uv_set: int, warnings: list[str], read_colors: bool = False) -> list[_Prim]:
    mesh = _child(geom, "mesh")
    if mesh is None:
        return []
    sources = {s.get("id"): _read_source(s) for s in _children(mesh, "source")}
    vertices_map: dict[str, dict[str, str]] = {}
    for v in _children(mesh, "vertices"):
        vertices_map[v.get("id")] = {
            i.get("semantic"): _ref(i.get("source")) for i in _children(v, "input")
        }

    prims: list[_Prim] = []
    for el in mesh:
        kind = _local(el.tag)
        if kind not in ("triangles", "polylist", "polygons"):
            continue
        inputs = []
        for i in _children(el, "input"):
            inputs.append(
                (i.get("semantic"), _ref(i.get("source")), int(i.get("offset", "0")), int(i.get("set", "0")))
            )
        if not inputs:
            continue
        stride = max(i[2] for i in inputs) + 1

        if kind == "triangles":
            p_el = _child(el, "p")
            flat = _ints(p_el.text if p_el is not None else "")
            usable = (flat.size // stride) * stride
            idx = flat[:usable].reshape(-1, stride)
            tri_idx = np.arange(idx.shape[0] - idx.shape[0] % 3, dtype=np.int64).reshape(-1, 3)
        elif kind == "polylist":
            vc = _child(el, "vcount")
            p_el = _child(el, "p")
            vcount = _ints(vc.text if vc is not None else "")
            flat = _ints(p_el.text if p_el is not None else "")
            usable = (flat.size // stride) * stride
            idx = flat[:usable].reshape(-1, stride)
            tri_idx = _triangulate(vcount)
        else:
            chunks = []
            counts = []
            for p_el in _children(el, "p"):
                flat = _ints(p_el.text)
                usable = (flat.size // stride) * stride
                chunk = flat[:usable].reshape(-1, stride)
                chunks.append(chunk)
                counts.append(chunk.shape[0])
            if not chunks:
                continue
            idx = np.concatenate(chunks, axis=0)
            tri_idx = _triangulate(np.array(counts, dtype=np.int64))

        if tri_idx.size == 0 or idx.size == 0:
            continue
        tri_idx = tri_idx[(tri_idx < idx.shape[0]).all(axis=1)]
        sel = idx[tri_idx.reshape(-1)]

        pos_src = nrm_src = None
        pos_off = nrm_off = None
        uv_candidates = []
        col_input = None
        for semantic, source, offset, set_no in inputs:
            if semantic == "VERTEX":
                vm = vertices_map.get(source, {})
                if "POSITION" in vm:
                    pos_src, pos_off = vm["POSITION"], offset
                if "NORMAL" in vm and nrm_src is None:
                    nrm_src, nrm_off = vm["NORMAL"], offset
            elif semantic == "NORMAL":
                nrm_src, nrm_off = source, offset
            elif semantic == "TEXCOORD":
                uv_candidates.append((set_no, source, offset))
            elif semantic == "COLOR" and set_no == 0 and read_colors:
                col_input = (source, offset)
        if pos_src is None or pos_src not in sources:
            continue

        pos_data = sources[pos_src][0][:, :3]
        pi = sel[:, pos_off]
        if pi.size and (pi.max() >= pos_data.shape[0] or pi.min() < 0):
            warnings.append(f"Geometry '{geom.get('name') or geom.get('id')}' has invalid indices.")
            continue
        pos = pos_data[pi]

        nrm = None
        if nrm_src in sources:
            nd = sources[nrm_src][0][:, :3]
            ni = sel[:, nrm_off]
            if ni.size and ni.max() < nd.shape[0] and ni.min() >= 0:
                nrm = nd[ni]
        if nrm is None:
            nrm = _flat_normals(pos)

        uv = None
        uv0 = None
        uv1 = None
        if uv_candidates:
            uv_candidates.sort(key=lambda c: c[0])
            _, usrc0, uoff0 = uv_candidates[0]
            if usrc0 in sources:
                ud0 = sources[usrc0][0][:, :2]
                ui0 = sel[:, uoff0]
                if ui0.size and ui0.max() < ud0.shape[0] and ui0.min() >= 0:
                    uv0 = ud0[ui0]
            if len(uv_candidates) > 1:
                _, usrc1, uoff1 = uv_candidates[1]
                if usrc1 in sources:
                    ud1 = sources[usrc1][0][:, :2]
                    ui1 = sel[:, uoff1]
                    if ui1.size and ui1.max() < ud1.shape[0] and ui1.min() >= 0:
                        uv1 = ud1[ui1]
            chosen = next((c for c in uv_candidates if c[0] == uv_set), uv_candidates[min(uv_set, len(uv_candidates) - 1)])
            _, usrc, uoff = chosen
            if usrc in sources:
                ud = sources[usrc][0][:, :2]
                ui = sel[:, uoff]
                if ui.size and ui.max() < ud.shape[0] and ui.min() >= 0:
                    uv = ud[ui]

        col = None
        if col_input is not None and col_input[0] in sources:
            cd = sources[col_input[0]][0]
            ci = sel[:, col_input[1]]
            if cd.shape[1] >= 3 and ci.size and ci.max() < cd.shape[0] and ci.min() >= 0:
                col = np.ones((ci.shape[0], 4))
                col[:, :min(4, cd.shape[1])] = cd[ci, :4]

        prims.append(
            _Prim(
                el.get("material") or "", pos, nrm, uv,
                len(uv_candidates),
                bool(uv_candidates) and uv_set >= len(uv_candidates),
                uv0,
                uv1,
                col,
            )
        )
    return prims


def _node_matrix(node) -> np.ndarray:
    m = np.eye(4)
    for c in node:
        kind = _local(c.tag)
        if kind == "matrix":
            vals = _floats(c.text)
            if vals.size == 16:
                m = m @ vals.reshape(4, 4)
        elif kind == "translate":
            vals = _floats(c.text)
            if vals.size == 3:
                t = np.eye(4)
                t[:3, 3] = vals
                m = m @ t
        elif kind == "scale":
            vals = _floats(c.text)
            if vals.size == 3:
                m = m @ np.diag([vals[0], vals[1], vals[2], 1.0])
        elif kind == "rotate":
            vals = _floats(c.text)
            if vals.size == 4:
                axis = vals[:3]
                norm = np.linalg.norm(axis)
                if norm > 0:
                    x, y, z = axis / norm
                    a = np.radians(vals[3])
                    cs, sn = np.cos(a), np.sin(a)
                    r = np.eye(4)
                    r[:3, :3] = [
                        [cs + x * x * (1 - cs), x * y * (1 - cs) - z * sn, x * z * (1 - cs) + y * sn],
                        [y * x * (1 - cs) + z * sn, cs + y * y * (1 - cs), y * z * (1 - cs) - x * sn],
                        [z * x * (1 - cs) - y * sn, z * y * (1 - cs) + x * sn, cs + z * z * (1 - cs)],
                    ]
                    m = m @ r
    return m


def parse_dae(path: str, uv_set: int = 0, read_colors: bool = False) -> PreviewModel:
    try:
        tree = ET.parse(path)
    except (ET.ParseError, OSError) as e:
        raise DaeParseError(f"Cannot read .dae: {e}") from e
    root = tree.getroot()
    warnings: list[str] = []

    up_axis = "Y_UP"
    unit_meter = 1.0
    asset = _child(root, "asset")
    if asset is not None:
        unit = _child(asset, "unit")
        if unit is not None:
            try:
                unit_meter = float(unit.get("meter", "1.0"))
            except ValueError:
                warnings.append("Invalid COLLADA asset unit; using meters.")
                unit_meter = 1.0
            if not np.isfinite(unit_meter) or unit_meter <= 0.0:
                warnings.append("Invalid COLLADA asset unit; using meters.")
                unit_meter = 1.0
        ua = _child(asset, "up_axis")
        if ua is not None and ua.text:
            up_axis = ua.text.strip().upper()

    geometries: dict[str, list[_Prim]] = {}
    lib_geo = _child(root, "library_geometries")
    geo_names: dict[str, str] = {}
    if lib_geo is not None:
        for g in _children(lib_geo, "geometry"):
            gid = g.get("id")
            geo_names[gid] = g.get("name") or gid
            geometries[gid] = _parse_geometry(g, uv_set, warnings, read_colors)

    materials: dict[str, str] = {}
    lib_mat = _child(root, "library_materials")
    if lib_mat is not None:
        for m in _children(lib_mat, "material"):
            materials[m.get("id")] = m.get("name") or m.get("id")

    lib_nodes: dict[str, ET.Element] = {}
    ln = _child(root, "library_nodes")
    if ln is not None:
        for n in _children(ln, "node"):
            lib_nodes[n.get("id")] = n

    instances: list[tuple[str, str, np.ndarray, dict[str, str]]] = []

    def walk(node, parent: np.ndarray, depth: int):
        if depth > 64:
            return
        world = parent @ _node_matrix(node)
        node_name = node.get("name") or node.get("id") or "node"
        for c in node:
            kind = _local(c.tag)
            if kind == "instance_geometry":
                binds: dict[str, str] = {}
                bm = _child(c, "bind_material")
                if bm is not None:
                    tc = _child(bm, "technique_common")
                    if tc is not None:
                        for im in _children(tc, "instance_material"):
                            target = _ref(im.get("target"))
                            binds[im.get("symbol")] = materials.get(target, target)
                instances.append((node_name, _ref(c.get("url")), world, binds, parent))
            elif kind == "instance_node":
                target = lib_nodes.get(_ref(c.get("url")))
                if target is not None:
                    walk(target, world, depth + 1)
            elif kind == "node":
                walk(c, world, depth + 1)

    lib_scenes = _child(root, "library_visual_scenes")
    if lib_scenes is not None:
        for scene in _children(lib_scenes, "visual_scene"):
            for n in _children(scene, "node"):
                walk(n, np.eye(4), 0)

    if not instances:
        for gid in geometries:
            instances.append((geo_names.get(gid, gid), gid, np.eye(4), {}, np.eye(4)))

    if up_axis == "Z_UP":
        axis_fix = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], dtype=np.float64)
    elif up_axis == "X_UP":
        axis_fix = np.array([[0, 1, 0], [-1, 0, 0], [0, 0, 1]], dtype=np.float64)
    else:
        axis_fix = np.eye(3)

    groups: list[PreviewGroup] = []
    blocks: list[np.ndarray] = []
    color_blocks: list[np.ndarray] = []
    any_color = False
    used_names: dict[str, int] = {}
    cursor = 0
    for node_name, gid, world, binds, parent_world in instances:
        prims = geometries.get(gid)
        if not prims:
            continue
        lin = world[:3, :3]
        trans = world[:3, 3]
        try:
            nrm_mat = np.linalg.inv(lin).T
        except np.linalg.LinAlgError:
            nrm_mat = np.eye(3)
        node_offset = tuple(float(v) for v in (trans * unit_meter) @ axis_fix.T)
        parent_offset = tuple(float(v) for v in (parent_world[:3, 3] * unit_meter) @ axis_fix.T)
        node_rotation = _node_rotation(lin, axis_fix)
        for prim in prims:
            material = binds.get(prim.symbol) or materials.get(prim.symbol) or prim.symbol or "material"
            pos = ((prim.pos @ lin.T + trans) * unit_meter) @ axis_fix.T
            nrm = (prim.nrm @ nrm_mat.T) @ axis_fix.T
            ln_ = np.linalg.norm(nrm, axis=1, keepdims=True)
            ln_[ln_ == 0] = 1.0
            nrm = nrm / ln_
            has_uv = prim.uv is not None
            uv = prim.uv if has_uv else np.zeros((pos.shape[0], 2))
            uv0 = prim.uv0 if prim.uv0 is not None else uv
            uv1 = prim.uv1 if prim.uv1 is not None else uv0
            block = np.concatenate([pos, nrm, uv, uv0, uv1], axis=1).astype(np.float32)
            col = prim.col if prim.col is not None else np.ones((pos.shape[0], 4))
            any_color = any_color or prim.col is not None
            col = col.astype(np.float32)
            if np.linalg.det(lin) < 0 and block.shape[0] % 3 == 0:
                tris = block.reshape((-1, 3, block.shape[1]))
                tris[:, [1, 2], :] = tris[:, [2, 1], :]
                block = tris.reshape((-1, block.shape[1]))
                ctris = col.reshape((-1, 3, 4))
                ctris[:, [1, 2], :] = ctris[:, [2, 1], :]
                col = ctris.reshape((-1, 4))
            color_blocks.append(col)
            base = f"{node_name}:{material}"
            used_names[base] = used_names.get(base, 0) + 1
            name = base if used_names[base] == 1 else f"{base}#{used_names[base]}"
            uv_range = ()
            if has_uv and uv.shape[0]:
                lo, hi = uv.min(axis=0), uv.max(axis=0)
                uv_range = (float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1]))
            groups.append(
                PreviewGroup(
                    name, node_name, material, cursor, block.shape[0], has_uv,
                    prim.uv_sets, prim.uv_fallback, uv_range,
                    node_offset=node_offset, parent_offset=parent_offset,
                    node_rotation=node_rotation,
                )
            )
            blocks.append(block)
            cursor += block.shape[0]

    if not blocks:
        raise DaeParseError("No triangle geometry found in this .dae file.")

    vertices = np.ascontiguousarray(np.concatenate(blocks, axis=0))
    uv_set_count = max(
        (p.uv_sets for prims in geometries.values() for p in prims),
        default=1,
    )
    return PreviewModel(
        groups=groups,
        vertices=vertices,
        bounds_min=vertices[:, :3].min(axis=0),
        bounds_max=vertices[:, :3].max(axis=0),
        warnings=warnings,
        uv_set_count=uv_set_count,
        colors=np.ascontiguousarray(np.concatenate(color_blocks, axis=0)) if any_color else None,
    )


PARSE_CACHE_BYTES = 768 * 1024 * 1024
_PARSE_LOCK = __import__("threading").Lock()
_PARSE_CACHE: dict = {}
_PARSE_SIZES: dict = {}
_PARSE_TOTAL = [0]
_PARSE_INFLIGHT: dict = {}


def _shape_key(path: str, uv_set: int):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (os.path.normcase(os.path.abspath(str(path))), st.st_mtime_ns, st.st_size, int(uv_set))


def copy_model(model: PreviewModel) -> PreviewModel:
    return replace(
        model,
        groups=[replace(g) for g in model.groups],
        vertices=model.vertices.copy(),
        bounds_min=np.array(model.bounds_min, copy=True),
        bounds_max=np.array(model.bounds_max, copy=True),
        warnings=list(model.warnings),
        colors=None if model.colors is None else model.colors.copy(),
        material_defs=dict(model.material_defs),
    )


def _model_bytes(model: PreviewModel) -> int:
    n = int(model.vertices.nbytes)
    if model.colors is not None:
        n += int(model.colors.nbytes)
    return n + 256 * len(model.groups)


def _parse_shape_uncached(path: str, uv_set: int) -> PreviewModel:
    from .cdae_geometry import is_compiled_shape, parse_cdae

    if is_compiled_shape(str(path)):
        return parse_cdae(path, uv_set=uv_set)
    return parse_dae(path, uv_set=uv_set)


def parse_shape(path: str, uv_set: int = 0) -> PreviewModel:
    import threading

    key = _shape_key(path, uv_set)
    if key is None:
        return _parse_shape_uncached(path, uv_set)
    while True:
        with _PARSE_LOCK:
            hit = _PARSE_CACHE.get(key)
            if hit is not None:
                _PARSE_CACHE[key] = _PARSE_CACHE.pop(key)
                return copy_model(hit)
            event = _PARSE_INFLIGHT.get(key)
            if event is None:
                event = _PARSE_INFLIGHT[key] = threading.Event()
                mine = True
            else:
                mine = False
        if not mine:
            event.wait()
            with _PARSE_LOCK:
                if key not in _PARSE_CACHE:
                    break
            continue
        try:
            model = _parse_shape_uncached(path, uv_set)
            size = _model_bytes(model)
            with _PARSE_LOCK:
                if size <= PARSE_CACHE_BYTES:
                    _PARSE_CACHE[key] = model
                    _PARSE_SIZES[key] = size
                    _PARSE_TOTAL[0] += size
                    while _PARSE_TOTAL[0] > PARSE_CACHE_BYTES and len(_PARSE_CACHE) > 1:
                        old = next(iter(_PARSE_CACHE))
                        del _PARSE_CACHE[old]
                        _PARSE_TOTAL[0] -= _PARSE_SIZES.pop(old, 0)
            return copy_model(model) if size <= PARSE_CACHE_BYTES else model
        finally:
            with _PARSE_LOCK:
                _PARSE_INFLIGHT.pop(key, None)
            event.set()
    return _parse_shape_uncached(path, uv_set)


def prefetch_shape(path: str, uv_set: int = 0) -> None:
    try:
        parse_shape(path, uv_set)
    except Exception:
        pass


def clear_parse_cache() -> None:
    with _PARSE_LOCK:
        _PARSE_CACHE.clear()
        _PARSE_SIZES.clear()
        _PARSE_TOTAL[0] = 0


def merge_models(models: list[PreviewModel], labels: list[str],
                 active: list | None = None, part_of: dict | None = None) -> PreviewModel:
    part_of = part_of or {}
    if len(models) == 1 and not part_of and not (active and active[0] is not None):
        only = models[0]
        for g in only.groups:
            g.source = g.source or (labels[0] if labels else "")
        return only
    groups: list[PreviewGroup] = []
    blocks: list[np.ndarray] = []
    warnings: list[str] = []
    seen: set[str] = set()
    cursor = 0
    for k, (m, label) in enumerate(zip(models, labels)):
        act = active[k] if active and k < len(active) else None
        for g in m.groups:
            name = g.name if g.name not in seen else f"{g.name}@{label}"
            n = 2
            while name in seen:
                name = f"{g.name}@{label}#{n}"
                n += 1
            seen.add(name)
            groups.append(replace(
                g, name=name, first=g.first + cursor, source=label,
                part=part_of.get(g.node, ""),
                active=True if act is None else g.node in act,
            ))
        blocks.append(m.vertices)
        warnings += [f"[{label}] {w}" for w in m.warnings]
        cursor += m.vertices.shape[0]
    v = np.ascontiguousarray(np.concatenate(blocks, axis=0))
    return PreviewModel(
        groups=groups, vertices=v,
        bounds_min=v[:, :3].min(axis=0), bounds_max=v[:, :3].max(axis=0),
        warnings=warnings,
        uv_set_count=max(m.uv_set_count for m in models),
    )
