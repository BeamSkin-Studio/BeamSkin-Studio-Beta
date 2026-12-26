from __future__ import annotations

import functools
import os
import struct
import threading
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
    pending: int = 0

    def but(self, **changes) -> "PreviewGroup":
        copy = object.__new__(PreviewGroup)
        copy.__dict__.update(self.__dict__, **changes)
        return copy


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
    uv_sets_plain: bool = False
    rest: object = None

    @property
    def triangle_count(self) -> int:
        return int(self.vertices.shape[0] // 3)


from .jbeam_reader import GAME_FORMULA as _GAME_FORMULA


class DaeParseError(Exception):
    pass


def bounds(vertices: np.ndarray) -> tuple:
    columns = [vertices[:, k] for k in range(3)]
    return np.array([c.min() for c in columns]), np.array([c.max() for c in columns])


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


def _for_normals(linear: np.ndarray) -> tuple:
    try:
        normal_matrix = np.linalg.inv(linear).T
    except np.linalg.LinAlgError:
        normal_matrix = np.linalg.pinv(linear).T
    return normal_matrix, bool(np.linalg.det(linear) < 0)


@functools.lru_cache(maxsize=2048)
def _turned(numbers: bytes) -> tuple:
    *angles, sx, sy, sz = struct.unpack("6d", numbers)
    axis = _JBEAM_AXES
    rx, ry, rz = np.radians(angles)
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
    return linear, *_for_normals(linear)


_JBEAM_AXES = np.array([
    [1.0, 0.0, 0.0],
    [0.0, 0.0, 1.0],
    [0.0, -1.0, 0.0],
])


def _placed_like_the_game(group: PreviewGroup, original: np.ndarray, placements) -> list[np.ndarray]:
    offset = np.asarray(group.node_offset, dtype=np.float64)
    own = offset - np.asarray(group.parent_offset, dtype=np.float64)
    turned = np.asarray(group.node_rotation or np.eye(3), dtype=np.float64).reshape(3, 3)
    blocks = []
    for placement in placements:
        linear, normal_matrix, mirrored = _turned(
            struct.pack("6d", *placement.rotation, *placement.scale))
        translation = _JBEAM_AXES @ np.asarray(placement.position, dtype=np.float64)
        origin = offset
        if placement.is_prop:
            if placement.from_node_origin:
                translation = translation + own
            back = turned.T
        elif placement.transformed:
            origin = offset + turned @ own
            back = turned.T @ turned.T
        else:
            back = None
        if back is not None and group.node_rotation:
            linear, normal_matrix = linear @ back, normal_matrix @ back
        block = original.copy()
        block[:, :3] = (block[:, :3] - origin) @ linear.T + translation
        normals = block[:, 3:6] @ normal_matrix.T
        lengths = np.linalg.norm(normals, axis=1, keepdims=True)
        lengths[lengths == 0] = 1.0
        block[:, 3:6] = normals / lengths
        if mirrored and block.shape[0] % 3 == 0:
            triangles = block.reshape((-1, 3, block.shape[1]))
            triangles[:, [1, 2], :] = triangles[:, [2, 1], :]
            block = triangles.reshape((-1, block.shape[1]))
        blocks.append(block)
    return blocks


def apply_flexbody_placements(
    model: PreviewModel,
    placements: dict[str, tuple[FlexbodyPlacement, ...]],
    wheel_group_positions: dict[str, tuple[float, float, float]] | None = None,
    flex_meshes=frozenset(),
) -> None:
    if not placements and not (_GAME_FORMULA and flex_meshes):
        return

    axis = _JBEAM_AXES
    wheel_centers = [
        axis @ np.asarray(position, dtype=np.float64)
        for position in (wheel_group_positions or {}).values()
    ]
    new_groups: list[PreviewGroup] = []
    blocks: list[np.ndarray] = []
    matched: set[str] = set()
    cursor = 0
    local_prop_keys = set() if _GAME_FORMULA else {
        _placement_key(p)
        for group in model.groups if not group.pending
        for p in placements.get(group.node, ())
        if p.is_prop and _placement_is_local_asset(
            model.vertices[group.first:group.first + group.count]
        )
    }

    flex_cf = {str(m).casefold() for m in flex_meshes}
    for group in model.groups:
        group_placements = None if group.pending else placements.get(group.node)
        if not group_placements:
            block = model.vertices[group.first:group.first + group.count]
            if _GAME_FORMULA and any(group.node_offset) and group.node.casefold() in flex_cf:
                block = block.copy()
                block[:, :3] -= np.asarray(group.node_offset, dtype=block.dtype)
            new_groups.append(group.but(first=cursor))
            blocks.append(block)
            cursor += block.shape[0]
            continue

        matched.add(group.node)
        original = model.vertices[group.first:group.first + group.count]
        if _GAME_FORMULA:
            for index, block in enumerate(
                    _placed_like_the_game(group, original, group_placements), start=1):
                name = f"{group.name}@jbeam{index}" if len(group_placements) > 1 else group.name
                new_groups.append(group.but(name=name, first=cursor))
                blocks.append(block)
                cursor += block.shape[0]
            continue

        local_asset = _placement_is_local_asset(original)
        source_center = (original[:, :3].min(axis=0) + original[:, :3].max(axis=0)) * 0.5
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
                new_groups.append(group.but(first=cursor))
                blocks.append(block)
                cursor += block.shape[0]
                continue

        wheel_attachment = _is_wheel_anchored_attachment(group, group_placements)
        transforms = []
        normals_of = []
        for placement in group_placements:
            linear, *for_normals = _turned(struct.pack("6d", *placement.rotation, *placement.scale))
            translation = axis @ np.asarray(placement.position, dtype=np.float64)
            transforms.append((placement, linear, translation))
            normals_of.append(for_normals)

        has_authored_transform = any(
            not placement.position_from_anchor and not placement.node_transform_only
            for placement, _, _ in transforms
        )
        absolute_wheel_targets = (
            bool(wheel_centers)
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
            normal_matrix, mirrored = normals_of[placement_index - 1]
            if world_space_rows:
                applied_linear = linear @ inverse_reference
                relative_translation = translation - reference_translation
                block[:, :3] = (
                    (block[:, :3] - source_center) @ applied_linear.T
                    + source_center + relative_translation
                )
                normal_matrix, mirrored = _for_normals(applied_linear)
            else:
                block[:, :3] = block[:, :3] @ linear.T + translation
            normals = block[:, 3:6] @ normal_matrix.T
            lengths = np.linalg.norm(normals, axis=1, keepdims=True)
            lengths[lengths == 0] = 1.0
            block[:, 3:6] = normals / lengths
            if mirrored and block.shape[0] % 3 == 0:
                triangles = block.reshape((-1, 3, block.shape[1]))
                triangles[:, [1, 2], :] = triangles[:, [2, 1], :]
                block = triangles.reshape((-1, block.shape[1]))

            name = group.name
            if len(group_placements) > 1:
                name = f"{name}@jbeam{placement_index}"
            new_groups.append(group.but(name=name, first=cursor))
            blocks.append(block)
            cursor += block.shape[0]

    matched |= {group.node for group in model.groups if group.pending}
    missing = sorted(set(placements) - matched)
    if missing:
        names = ", ".join(missing[:5]) + (" ..." if len(missing) > 5 else "")
        model.warnings.append(f"JBeam placement mesh(es) not found in the DAE: {names}")
    if blocks:
        model.groups = new_groups
        model.vertices = np.ascontiguousarray(np.concatenate(blocks, axis=0))
        model.bounds_min, model.bounds_max = bounds(model.vertices)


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


def _source_array(src):
    for c in src:
        if _local(c.tag) in ("float_array", "double_array"):
            return c
    return None


def _read_source(src, numbers=None) -> tuple[np.ndarray, int]:
    arr_el = _source_array(src)
    if numbers is not None:
        data = numbers.get(arr_el, np.float64)
    else:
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


def _corners(vcount: np.ndarray, rows: int):
    if vcount.size and vcount.min() == 3 == vcount.max():
        count = min(3 * vcount.size, rows)
        return count - count % 3
    triangles = _triangulate(vcount)
    if triangles.size and int(triangles.max()) >= rows:
        triangles = triangles[(triangles < rows).all(axis=1)]
    return triangles.reshape(-1)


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
    __slots__ = ("symbol", "count", "pos", "nrm", "uv", "uv_sets", "uv_fallback", "uv0", "uv1", "col", "plain")

    def __init__(self, symbol, count, pos, nrm, uv, uv_sets, uv_fallback, uv0, uv1, col, plain):
        self.symbol, self.count, self.pos, self.nrm, self.col = symbol, count, pos, nrm, col
        self.uv, self.uv_sets, self.uv_fallback = uv, uv_sets, uv_fallback
        self.uv0, self.uv1, self.plain = uv0, uv1, plain


def _flat_normals(pos: np.ndarray) -> np.ndarray:
    tri = pos.reshape(-1, 3, 3)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    length = np.linalg.norm(n, axis=1, keepdims=True)
    length[length == 0] = 1.0
    n = n / length
    return np.repeat(n, 3, axis=0)


class _Sources(dict):

    def __init__(self, elements: dict, numbers):
        super().__init__(elements)
        self._numbers = numbers
        self._read: dict = {}

    def __getitem__(self, key):
        hit = self._read.get(key)
        if hit is None:
            hit = self._read[key] = _read_source(super().__getitem__(key), self._numbers)
        return hit


def _load_numbers(geometries: list, uv_set: int, read_colors: bool, numbers,
                  wanted_still=lambda: True) -> None:
    floats, ints = [], []
    for geom in geometries:
        mesh = _child(geom, "mesh")
        if mesh is None:
            continue
        sources = {s.get("id"): s for s in _children(mesh, "source")}
        wanted: dict = {}
        for el in mesh:
            kind = _local(el.tag)
            if kind == "vertices":
                for i in _children(el, "input"):
                    if i.get("semantic") in ("POSITION", "NORMAL"):
                        wanted[_ref(i.get("source"))] = True
            elif kind in ("triangles", "polylist", "polygons"):
                uvs = []
                for i in _children(el, "input"):
                    semantic, source = i.get("semantic"), _ref(i.get("source"))
                    if semantic == "NORMAL" or (semantic == "COLOR" and read_colors
                                                and i.get("set", "0") == "0"):
                        wanted[source] = True
                    elif semantic == "TEXCOORD":
                        uvs.append((int(i.get("set", "0")), source))
                uvs.sort(key=lambda c: c[0])
                for k, (set_no, source) in enumerate(uvs):
                    if k < 2 or set_no == uv_set or k == uv_set:
                        wanted[source] = True
                ints += [c for c in el if _local(c.tag) in ("p", "vcount")]
        floats += [_source_array(sources[key]) for key in wanted if key in sources]
    numbers.load(floats, np.float64, wanted_still)
    numbers.load(ints, np.int64, wanted_still)


def _parse_geometry(geom, uv_set: int, warnings: list[str], read_colors: bool = False,
                    numbers=None) -> list[_Prim]:
    def _index_list(element) -> np.ndarray:
        if numbers is not None:
            return numbers.get(element, np.int64)
        return _ints(element.text if element is not None else "")

    mesh = _child(geom, "mesh")
    if mesh is None:
        return []
    sources = _Sources({s.get("id"): s for s in _children(mesh, "source")}, numbers)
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
            flat = _index_list(p_el)
            usable = (flat.size // stride) * stride
            idx = flat[:usable].reshape(-1, stride)
            corners = idx.shape[0] - idx.shape[0] % 3
        elif kind == "polylist":
            vc = _child(el, "vcount")
            p_el = _child(el, "p")
            vcount = _index_list(vc)
            flat = _index_list(p_el)
            usable = (flat.size // stride) * stride
            idx = flat[:usable].reshape(-1, stride)
            corners = _corners(vcount, idx.shape[0])
        else:
            chunks = []
            counts = []
            for p_el in _children(el, "p"):
                flat = _index_list(p_el)
                usable = (flat.size // stride) * stride
                chunk = flat[:usable].reshape(-1, stride)
                chunks.append(chunk)
                counts.append(chunk.shape[0])
            if not chunks:
                continue
            idx = np.concatenate(chunks, axis=0)
            corners = _corners(np.array(counts, dtype=np.int64), idx.shape[0])

        in_a_row = isinstance(corners, int)
        count = corners if in_a_row else corners.size
        if count == 0 or idx.size == 0:
            continue
        columns: dict = {}

        def values_of(source: str, offset: int, width: int):
            values = sources[source][0][:, :width]
            if offset not in columns:
                column = idx[:, offset]
                column = np.ascontiguousarray(column[:count]) if in_a_row else np.take(column, corners)
                columns[offset] = column, int(column.view(np.uint64).max())
            column, highest = columns[offset]
            return (values, column) if highest < values.shape[0] else None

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

        pos = values_of(pos_src, pos_off, 3)
        if pos is None:
            warnings.append(f"Geometry '{geom.get('name') or geom.get('id')}' has invalid indices.")
            continue
        nrm = values_of(nrm_src, nrm_off, 3) if nrm_src in sources else None
        if nrm is None:
            nrm = _flat_normals(pos[0][pos[1]]), None

        uv = None
        uv0 = None
        uv1 = None
        if uv_candidates:
            uv_candidates.sort(key=lambda c: c[0])
            chosen = next((c for c in uv_candidates if c[0] == uv_set), uv_candidates[min(uv_set, len(uv_candidates) - 1)])
            uv0, uv1, uv = (
                values_of(c[1], c[2], 2) if c is not None and c[1] in sources else None
                for c in (uv_candidates[0], uv_candidates[1] if len(uv_candidates) > 1 else None, chosen))

        plain = not uv_candidates or (uv0 is not None and (len(uv_candidates) == 1 or (
            uv1 is not None and all(c[0] != 1 or c is uv_candidates[1] for c in uv_candidates[:2]))))

        col = None
        if col_input is not None and col_input[0] in sources:
            found = values_of(*col_input, 4)
            if found is not None and found[0].shape[1] >= 3:
                col = np.ones((count, 4))
                col[:, :found[0].shape[1]] = found[0][found[1]]

        prims.append(_Prim(
            el.get("material") or "", count, pos, nrm, uv, len(uv_candidates),
            bool(uv_candidates) and uv_set >= len(uv_candidates), uv0, uv1, col, plain))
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


_TEXTS: dict = {}
_TEXT_BYTES = 256 * 1024 * 1024
_TEXTS_LOCK = threading.Lock()


def keep_text(shape, data: bytes) -> None:
    with _TEXTS_LOCK:
        if hasattr(shape, "intact") and sum(map(len, _TEXTS.values())) + len(data) <= _TEXT_BYTES:
            _TEXTS[shape.key] = data


def forget_texts() -> None:
    with _TEXTS_LOCK:
        _TEXTS.clear()


def _bytes_of(path) -> bytes:
    if hasattr(path, "read"):
        if _TEXTS and hasattr(path, "intact"):
            with _TEXTS_LOCK:
                data = _TEXTS.pop(path.key, None)
            if data is not None and path.intact(data):
                return data
        return path.read()
    with open(path, "rb") as f:
        return f.read()


def parse_dae(path: str, uv_set: int = 0, read_colors: bool = False) -> PreviewModel:
    try:
        data = _bytes_of(path)
    except OSError as e:
        raise DaeParseError(f"Cannot read .dae: {e}") from e
    try:
        from .dae_text import read_tree
        root, numbers = read_tree(data)
        return _model_of(root, numbers, uv_set, read_colors)
    except DaeParseError:
        raise
    except Exception as e:
        print(f"[DEBUG] model preview: plain .dae parser used: {type(e).__name__}: {e}")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise DaeParseError(f"Cannot read .dae: {e}") from e
    return _model_of(root, None, uv_set, read_colors)


class Cancelled(Exception):
    pass


def _always() -> bool:
    return True


class _Part:
    __slots__ = ("symbol", "block", "colors", "has_uv", "uv_sets", "uv_fallback", "uv_range")


def _uv_range(uv: np.ndarray) -> tuple:
    u, v = uv[:, 0], uv[:, 1]
    return float(u.min()), float(v.min()), float(u.max()), float(v.max())


def _same_pair(a, b) -> bool:
    return (a is not None and b is not None and a[1] is b[1] and a[0].shape == b[0].shape
            and a[0].strides == b[0].strides and a[0].ctypes.data == b[0].ctypes.data)


class _Shape:

    def __init__(self, root, numbers, uv_set: int, read_colors: bool = False):
        self._numbers, self._uv_set, self._read_colors = numbers, uv_set, read_colors
        self._lock = threading.RLock()
        self._parts: dict[int, list] = {}
        self._read: dict[int, tuple] = {}
        self._outlines: dict = {}
        self._notes: list[str] = []

        up_axis = "Y_UP"
        self._unit = 1.0
        asset = _child(root, "asset")
        if asset is not None:
            unit = _child(asset, "unit")
            if unit is not None:
                try:
                    self._unit = float(unit.get("meter", "1.0"))
                except ValueError:
                    self._notes.append("Invalid COLLADA asset unit; using meters.")
                    self._unit = 1.0
                if not np.isfinite(self._unit) or self._unit <= 0.0:
                    self._notes.append("Invalid COLLADA asset unit; using meters.")
                    self._unit = 1.0
            ua = _child(asset, "up_axis")
            if ua is not None and ua.text:
                up_axis = ua.text.strip().upper()
        if up_axis == "Z_UP":
            self._axis_fix = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], dtype=np.float64)
        elif up_axis == "X_UP":
            self._axis_fix = np.array([[0, 1, 0], [-1, 0, 0], [0, 0, 1]], dtype=np.float64)
        else:
            self._axis_fix = np.diag([-1.0, 1.0, -1.0])

        lib_geo = _child(root, "library_geometries")
        self._geometries = _children(lib_geo, "geometry") if lib_geo is not None else []
        self._by_id = {g.get("id"): k for k, g in enumerate(self._geometries)}

        self._materials: dict[str, str] = {}
        lib_mat = _child(root, "library_materials")
        if lib_mat is not None:
            for m in _children(lib_mat, "material"):
                self._materials[m.get("id")] = m.get("name") or m.get("id")

        self._instances: list[tuple[str, str, np.ndarray, dict[str, str], np.ndarray]] = []
        lib_nodes: dict[str, ET.Element] = {}
        ln = _child(root, "library_nodes")
        if ln is not None:
            for n in _children(ln, "node"):
                lib_nodes[n.get("id")] = n
        lib_scenes = _child(root, "library_visual_scenes")
        if lib_scenes is not None:
            for scene in _children(lib_scenes, "visual_scene"):
                for n in _children(scene, "node"):
                    self._walk(n, np.eye(4), 0, lib_nodes)
        if not self._instances:
            for gid, k in self._by_id.items():
                name = self._geometries[k].get("name") or gid
                self._instances.append((name, gid, np.eye(4), {}, np.eye(4)))

    def _walk(self, node, parent: np.ndarray, depth: int, lib_nodes: dict) -> None:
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
                            binds[im.get("symbol")] = self._materials.get(target, target)
                self._instances.append((node_name, _ref(c.get("url")), world, binds, parent))
            elif kind == "instance_node":
                target = lib_nodes.get(_ref(c.get("url")))
                if target is not None:
                    self._walk(target, world, depth + 1, lib_nodes)
            elif kind == "node":
                self._walk(c, world, depth + 1, lib_nodes)

    def _material(self, symbol: str, binds: dict) -> str:
        return binds.get(symbol) or self._materials.get(symbol) or symbol or "material"

    def _outline(self, gid) -> list:
        hit = self._outlines.get(gid)
        if hit is not None:
            return hit
        out = self._outlines[gid] = []
        k = self._by_id.get(gid)
        mesh = _child(self._geometries[k], "mesh") if k is not None else None
        if mesh is None:
            return out
        placed = {v.get("id") for v in _children(mesh, "vertices")
                  if any(i.get("semantic") == "POSITION" for i in _children(v, "input"))}
        for el in mesh:
            if _local(el.tag) not in ("triangles", "polylist", "polygons"):
                continue
            inputs = _children(el, "input")
            if not any(i.get("semantic") == "VERTEX" and _ref(i.get("source")) in placed for i in inputs):
                continue
            if not any(p.text and p.text.strip() for p in _children(el, "p")):
                continue
            uv_sets = sum(1 for i in inputs if i.get("semantic") == "TEXCOORD")
            try:
                count = max(1, int(el.get("count", "1")))
            except ValueError:
                count = 1
            out.append((el.get("material") or "", uv_sets,
                        bool(uv_sets) and self._uv_set >= uv_sets, 3 * count))
        return out

    def nodes(self) -> dict:
        out: dict = {}
        with self._lock:
            for i, (name, gid, _world, binds, _parent) in enumerate(self._instances):
                parts = self._parts.get(i)
                symbols = [p.symbol for p in parts] if parts is not None else [o[0] for o in self._outline(gid)]
                if symbols:
                    out.setdefault(name, set()).update(self._material(s, binds) for s in symbols)
        return out

    def nbytes(self) -> int:
        with self._lock:
            return (self._numbers.nbytes() if self._numbers is not None else 0) + sum(
                p.block.nbytes for parts in self._parts.values() for p in parts)

    def for_uv(self, uv_set: int) -> "_Shape":
        import copy
        with self._lock:
            out = copy.copy(self)
            out._uv_set, out._parts, out._read, out._outlines = uv_set, {}, {}, {}
            plain = {k for k, (_notes, parts) in self._read.items() if all(p[1] for p in parts)}
            out._read = {k: self._read[k] for k in plain}
            for i, parts in self._parts.items():
                if self._by_id.get(self._instances[i][1]) not in plain:
                    continue
                out._parts[i] = []
                for old in parts:
                    part = _Part()
                    part.symbol, part.has_uv, part.uv_sets = old.symbol, old.has_uv, old.uv_sets
                    part.colors, part.uv_range = old.colors, ()
                    part.uv_fallback = uv_set == 1 and old.has_uv and old.uv_sets == 1
                    part.block = old.block.copy()
                    part.block[:, 6:8] = part.block[:, 8 + 2 * uv_set:10 + 2 * uv_set]
                    if part.has_uv and part.block.shape[0]:
                        part.uv_range = _uv_range(part.block[:, 6:8])
                    out._parts[i].append(part)
            return out

    def _convert(self, use, whole: bool, wanted) -> None:
        todo = [i for i in use if i not in self._parts]
        ids = {self._instances[i][1] for i in todo}
        read = [k for k, g in enumerate(self._geometries)
                if g.get("id") in ids or (whole and k not in self._read)]
        if self._numbers is not None:
            _load_numbers([self._geometries[k] for k in read], self._uv_set, self._read_colors,
                          self._numbers, wanted)
        prims: dict = {}
        for k in read:
            if not wanted():
                raise Cancelled
            geom, notes = self._geometries[k], []
            found = _parse_geometry(geom, self._uv_set, notes, self._read_colors, self._numbers)
            self._read[k] = (notes, [(p.uv_sets, p.plain) for p in found])
            prims[geom.get("id")] = found
        for i in todo:
            self._parts[i] = self._parts_of(i, prims.get(self._instances[i][1]) or [])
        if self._numbers is not None:
            self._numbers.forget()

    def _parts_of(self, i: int, prims: list) -> list:
        if not prims:
            return []
        world = self._instances[i][2]
        lin = world[:3, :3]
        trans = world[:3, 3]
        try:
            nrm_mat = np.linalg.inv(lin).T
        except np.linalg.LinAlgError:
            nrm_mat = np.eye(3)
        mirrored = np.linalg.det(lin) < 0
        axis_fix = self._axis_fix

        def placed(values):
            return ((values @ lin.T + trans) * self._unit) @ axis_fix.T

        def turned(values):
            values = (values @ nrm_mat.T) @ axis_fix.T
            length = np.linalg.norm(values, axis=1, keepdims=True)
            length[length == 0] = 1.0
            return values / length

        made: dict = {}

        def corners(pair, change=lambda values: values):
            values, rows = pair
            key = (values.__array_interface__["data"][0], values.shape, change)
            if key not in made:
                made[key] = change(values).astype(np.float32)
            return made[key] if rows is None else np.take(made[key], rows, axis=0)

        out = []
        for prim in prims:
            part = _Part()
            part.symbol, part.uv_sets, part.uv_fallback = prim.symbol, prim.uv_sets, prim.uv_fallback
            part.has_uv = prim.uv is not None
            uv = corners(prim.uv) if part.has_uv else np.zeros((prim.count, 2), np.float32)
            block = np.empty((prim.count, 12), dtype=np.float32)
            block[:, 0:3], block[:, 3:6], block[:, 6:8] = corners(prim.pos, placed), corners(prim.nrm, turned), uv
            uv0 = uv if prim.uv0 is None or _same_pair(prim.uv0, prim.uv) else corners(prim.uv0)
            block[:, 8:10] = uv0
            block[:, 10:12] = uv0 if prim.uv1 is None else uv if _same_pair(prim.uv1, prim.uv) else corners(prim.uv1)
            col = None if prim.col is None else prim.col.astype(np.float32)
            if mirrored and block.shape[0] % 3 == 0:
                tris = block.reshape((-1, 3, block.shape[1]))
                tris[:, [1, 2], :] = tris[:, [2, 1], :]
                block = tris.reshape((-1, block.shape[1]))
                if col is not None:
                    ctris = col.reshape((-1, 3, 4))
                    ctris[:, [1, 2], :] = ctris[:, [2, 1], :]
                    col = ctris.reshape((-1, 4))
            part.block, part.colors = block, col
            part.uv_range = _uv_range(uv) if part.has_uv else ()
            out.append(part)
        return out

    def model(self, nodes=None, wanted=_always) -> PreviewModel | None:
        with self._lock:
            use = [i for i, inst in enumerate(self._instances) if nodes is None or inst[0] in nodes]
            whole = len(use) == len(self._instances)
            self._convert(use, whole, wanted)
            return self._assemble(set(use), whole)

    def _assemble(self, use: set, whole: bool) -> PreviewModel | None:
        groups: list[PreviewGroup] = []
        parts_used: list[_Part] = []
        used_names: dict[str, int] = {}
        cursor = 0

        def name_of(node_name: str, material: str) -> str:
            base = f"{node_name}:{material}"
            n = used_names[base] = used_names.get(base, 0) + 1
            return base if n == 1 else f"{base}#{n}"

        for i, (node_name, gid, world, binds, parent_world) in enumerate(self._instances):
            if i not in use:
                known = self._parts.get(i)
                rows = self._outline(gid) if known is None else [
                    (p.symbol, p.uv_sets, p.uv_fallback, p.block.shape[0]) for p in known]
                for k, (symbol, uv_sets, uv_fallback, count) in enumerate(rows):
                    material = self._material(symbol, binds)
                    groups.append(PreviewGroup(
                        name_of(node_name, material), node_name, material, cursor, 0,
                        bool(uv_sets) if known is None else known[k].has_uv, uv_sets, uv_fallback,
                        pending=max(1, count)))
                continue
            parts = self._parts[i]
            if not parts:
                continue
            node_offset = tuple(float(v) for v in (world[:3, 3] * self._unit) @ self._axis_fix.T)
            parent_offset = tuple(
                float(v) for v in (parent_world[:3, 3] * self._unit) @ self._axis_fix.T)
            node_rotation = _node_rotation(world[:3, :3], self._axis_fix)
            for part in parts:
                material = self._material(part.symbol, binds)
                count = part.block.shape[0]
                groups.append(PreviewGroup(
                    name_of(node_name, material), node_name, material, cursor, count, part.has_uv,
                    part.uv_sets, part.uv_fallback, part.uv_range,
                    node_offset=node_offset, parent_offset=parent_offset,
                    node_rotation=node_rotation))
                parts_used.append(part)
                cursor += count

        if not parts_used:
            if whole:
                raise DaeParseError("No triangle geometry found in this .dae file.")
            return None

        vertices = np.ascontiguousarray(np.concatenate([p.block for p in parts_used], axis=0))
        colors = None
        if any(p.colors is not None for p in parts_used):
            colors = np.ascontiguousarray(np.concatenate(
                [p.colors if p.colors is not None else np.ones((p.block.shape[0], 4), dtype=np.float32)
                 for p in parts_used], axis=0))
        read = [self._read[k][1] for k in self._by_id.values() if k in self._read]
        uv_set_counts = [uv_sets for parts in read for uv_sets, _plain in parts]
        if not whole:
            uv_set_counts += [o[1] for gid, k in self._by_id.items() if k not in self._read
                              for o in self._outline(gid)]
        bounds_min, bounds_max = bounds(vertices)
        return PreviewModel(
            groups=groups,
            vertices=vertices,
            bounds_min=bounds_min,
            bounds_max=bounds_max,
            warnings=self._notes + [note for k in sorted(self._read) for note in self._read[k][0]],
            uv_set_count=max(uv_set_counts, default=1),
            colors=colors,
            uv_sets_plain=whole and all(plain for parts in read for _uv_sets, plain in parts),
        )


def _model_of(root, numbers, uv_set: int, read_colors: bool) -> PreviewModel:
    return _Shape(root, numbers, uv_set, read_colors).model()


def _parse_cache_bytes() -> int:
    from core.model_preview import limits
    return limits.parse_bytes()


_PARSE_LOCK = threading.Lock()
_PARSE_CACHE: dict = {}
_PARSE_SIZES: dict = {}
_PARSE_TOTAL = [0]
_PARSE_INFLIGHT: dict = {}


def _shape_key(path, uv_set: int):
    if hasattr(path, "key"):
        return (*path.key, int(uv_set))
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (os.path.normcase(os.path.abspath(str(path))), st.st_mtime_ns, st.st_size, int(uv_set))


def copy_model(model: PreviewModel) -> PreviewModel:
    return replace(
        model,
        groups=[g.but() for g in model.groups],
        vertices=model.vertices.copy(),
        bounds_min=np.array(model.bounds_min, copy=True),
        bounds_max=np.array(model.bounds_max, copy=True),
        warnings=list(model.warnings),
        colors=None if model.colors is None else model.colors.copy(),
        material_defs=dict(model.material_defs),
    )


def _nodes_of(model: PreviewModel) -> dict:
    out: dict = {}
    for g in model.groups:
        out.setdefault(g.node, set()).add(g.material)
    return out


def _only_nodes(model: PreviewModel, nodes) -> PreviewModel | None:
    if all(g.node in nodes for g in model.groups):
        return copy_model(model)
    groups, blocks, cursor = [], [], 0
    for g in model.groups:
        if g.node in nodes:
            groups.append(g.but(first=cursor))
            blocks.append(model.vertices[g.first:g.first + g.count])
            cursor += g.count
        else:
            groups.append(g.but(first=cursor, count=0, pending=max(1, g.count)))
    if not cursor:
        return None
    vertices = np.ascontiguousarray(np.concatenate(blocks, axis=0))
    bounds_min, bounds_max = bounds(vertices)
    return replace(
        model, groups=groups, vertices=vertices, bounds_min=bounds_min, bounds_max=bounds_max,
        warnings=list(model.warnings), colors=None, uv_sets_plain=False,
        material_defs=dict(model.material_defs),
    )


def with_uv_set(model: PreviewModel, uv_set: int) -> PreviewModel | None:
    if uv_set not in (0, 1) or not model.uv_sets_plain:
        return None
    out = copy_model(model)
    v = out.vertices
    v[:, 6:8] = v[:, 8 + 2 * uv_set:10 + 2 * uv_set]
    for g in out.groups:
        g.uv_fallback = uv_set == 1 and g.has_uv and g.uv_sets == 1
        if g.has_uv and g.count:
            g.uv_range = _uv_range(v[g.first:g.first + g.count, 6:8])
    return out


def _model_bytes(model) -> int:
    if not isinstance(model, PreviewModel):
        return model.nbytes()
    n = int(model.vertices.nbytes)
    if model.colors is not None:
        n += int(model.colors.nbytes)
    return n + 256 * len(model.groups)


def _parse_shape_uncached(path: str, uv_set: int, shape: _Shape | None = None,
                          wanted=_always) -> PreviewModel:
    from .cdae_geometry import is_compiled_shape, parse_cdae

    if shape is not None:
        try:
            return shape.model(wanted=wanted)
        except Cancelled:
            raise
        except Exception as e:
            print(f"[DEBUG] model preview: reading the whole .dae again: {type(e).__name__}: {e}")
    if is_compiled_shape(str(path)):
        return parse_cdae(path, uv_set=uv_set)
    return parse_dae(path, uv_set=uv_set)


_SHAPE_FIELDS = ("name", "node", "material", "first", "count", "has_uv", "uv_sets", "uv_fallback",
                 "uv_range", "source", "part", "active", "node_offset", "parent_offset",
                 "node_rotation")
_TUPLE_FIELDS = ("uv_range", "node_offset", "parent_offset", "node_rotation")


def _shape_disk_path(key) -> str:
    from . import disk_cache, cdae_geometry, dae_text
    import sys as _sys
    sig = disk_cache.code_signature(_sys.modules[__name__], cdae_geometry, dae_text)
    return disk_cache.path_for("shapes", disk_cache.key_for("shape", 1, key, sig), ".npz")


def _storable(model: PreviewModel) -> bool:
    return (model.skin_materials is None and model.variant_skin_materials == frozenset()
            and model.template_skin_bases is None and not model.material_defs
            and model.material_vfs is None and model.assembly_summary == ""
            and model.paints == () and model.plate_text == ""
            and all(type(w) is str for w in model.warnings))


def _shape_to_disk(path: str, model: PreviewModel) -> None:
    import json
    from . import disk_cache

    groups = []
    for g in model.groups:
        row = []
        for name in _SHAPE_FIELDS:
            value = getattr(g, name)
            row.append(list(value) if name in _TUPLE_FIELDS else value)
        groups.append(row)
    meta = json.dumps({"groups": groups, "warnings": list(model.warnings),
                       "uv_set_count": model.uv_set_count,
                       "uv_sets_plain": model.uv_sets_plain}, ensure_ascii=False, allow_nan=True)
    arrays = {"vertices": model.vertices, "bounds_min": model.bounds_min,
              "bounds_max": model.bounds_max,
              "meta": np.frombuffer(meta.encode("utf-8"), dtype=np.uint8)}
    if model.colors is not None:
        arrays["colors"] = model.colors
    disk_cache.write_atomic(path, lambda f: np.savez(f, **arrays))


def _shape_from_disk(path: str) -> PreviewModel | None:
    import json
    from . import disk_cache

    if not os.path.isfile(path):
        return None
    try:
        with np.load(path, allow_pickle=False) as data:
            meta = json.loads(bytes(data["meta"]).decode("utf-8"))
            vertices = data["vertices"]
            bounds_min, bounds_max = data["bounds_min"], data["bounds_max"]
            colors = data["colors"] if "colors" in data.files else None
        groups = []
        for row in meta["groups"]:
            values = dict(zip(_SHAPE_FIELDS, row))
            for name in _TUPLE_FIELDS:
                values[name] = tuple(values[name])
            groups.append(PreviewGroup(**values))
        model = PreviewModel(groups=groups, vertices=vertices, bounds_min=bounds_min,
                             bounds_max=bounds_max, warnings=list(meta["warnings"]),
                             uv_set_count=meta["uv_set_count"], colors=colors,
                             uv_sets_plain=meta["uv_sets_plain"])
    except Exception as e:
        print(f"[DEBUG] model preview: cached shape unreadable, parsing again: {type(e).__name__}: {e}")
        disk_cache.remove(path)
        return None
    disk_cache.touch(path)
    return model


def _stored_at(key) -> str | None:
    from . import disk_cache
    try:
        return _shape_disk_path(key) if disk_cache.enabled() else None
    except Exception:
        return None


def _parse_shape_stored(path: str, uv_set: int, key, shape: _Shape | None = None,
                        wanted=_always) -> tuple:
    disk_path = _stored_at(key)
    if disk_path:
        model = _shape_from_disk(disk_path)
        if model is not None:
            return model, None
    model = _parse_shape_uncached(path, uv_set, shape, wanted)
    return model, disk_path if disk_path and _storable(model) else None


def _keep(key, value, *instead_of) -> bool:
    size, limit = _model_bytes(value), _parse_cache_bytes()
    with _PARSE_LOCK:
        for old in (key, *instead_of):
            if _PARSE_CACHE.pop(old, None) is not None:
                _PARSE_TOTAL[0] -= _PARSE_SIZES.pop(old, 0)
        if size > limit:
            return False
        _PARSE_CACHE[key] = value
        _PARSE_SIZES[key] = size
        _PARSE_TOTAL[0] += size
        while _PARSE_TOTAL[0] > limit and len(_PARSE_CACHE) > 1:
            old = next(iter(_PARSE_CACHE))
            del _PARSE_CACHE[old]
            _PARSE_TOTAL[0] -= _PARSE_SIZES.pop(old, 0)
    return True


def _known(key, whole: bool):
    other_key = (*key[:-1], 1 - key[-1])
    hit, other = _PARSE_CACHE.get(key), _PARSE_CACHE.get(other_key)
    if whole and isinstance(hit, _Shape):
        hit = None
    for k, value in ((key, hit), (other_key, other)):
        if value is not None:
            _PARSE_CACHE[k] = _PARSE_CACHE.pop(k)
            break
    return hit, other


_NOT_COMPILED: set = set()


def _compiled_form(path) -> tuple:
    from .cdae_geometry import is_compiled_shape

    form = path if is_compiled_shape(str(path)) else path.compiled() if hasattr(path, "compiled") else None
    key = _shape_key(form, 0) if form is not None else None
    return (form, key) if key is not None and key not in _NOT_COMPILED else (None, None)


def _open_compiled(form, key):
    from .cdae_geometry import CompiledShape

    while key not in _NOT_COMPILED:
        with _PARSE_LOCK:
            shape = _PARSE_CACHE.pop(key, None)
            if shape is not None:
                _PARSE_CACHE[key] = shape
                return shape
            event = _PARSE_INFLIGHT.get(key)
            mine = event is None
            if mine:
                event = _PARSE_INFLIGHT[key] = threading.Event()
        if not mine:
            event.wait()
            continue
        try:
            shape = CompiledShape(_bytes_of(form))
            _keep(key, shape)
            return shape
        except Exception as e:
            _unreadable(form, key, e)
        finally:
            with _PARSE_LOCK:
                _PARSE_INFLIGHT.pop(key, None)
            event.set()
    return None


def _from_compiled(path, uv_set: int, only, wanted) -> PreviewModel | None:
    form, key = _compiled_form(path)
    shape = _open_compiled(form, key) if key is not None else None
    if shape is None:
        return None
    nodes = only(shape.nodes()) if only is not None else None
    try:
        model = shape.model(uv_set, nodes, wanted) if nodes else None
        return shape.model(uv_set, None, wanted) if model is None else model
    except Cancelled:
        raise
    except Exception as e:
        _unreadable(form, key, e)
        return None


def _unreadable(form, key, error: Exception) -> None:
    print(f"[DEBUG] model preview: {os.path.basename(str(form))} not read like the game's compiled shapes: "
          f"{type(error).__name__}: {error}")
    _NOT_COMPILED.add(key)
    with _PARSE_LOCK:
        if _PARSE_CACHE.pop(key, None) is not None:
            _PARSE_TOTAL[0] -= _PARSE_SIZES.pop(key, 0)


def _open_shape(path: str, uv_set: int):
    from .cdae_geometry import is_compiled_shape

    key = _shape_key(path, uv_set)
    if key is None:
        return None
    while True:
        with _PARSE_LOCK:
            hit, other = _known(key, whole=False)
            if hit is not None:
                return hit
            event = _PARSE_INFLIGHT.get(key)
            mine = event is None
            if mine:
                event = _PARSE_INFLIGHT[key] = threading.Event()
        if not mine:
            event.wait()
            with _PARSE_LOCK:
                if key not in _PARSE_CACHE:
                    return None
            continue
        try:
            if other is not None:
                shape = other.for_uv(uv_set) if isinstance(other, _Shape) else with_uv_set(other, uv_set)
                if shape is not None:
                    _keep(key, shape, (*key[:-1], 1 - key[-1]))
                return shape
            stored = _stored_at(key)
            if is_compiled_shape(str(path)) or (stored and os.path.isfile(stored)):
                return None
            from .dae_text import expect, read_tree
            expect(path.size if hasattr(path, "size") else os.path.getsize(path))
            shape = _Shape(*read_tree(_bytes_of(path)), uv_set)
            _keep(key, shape)
            return shape
        except Exception:
            return None
        finally:
            with _PARSE_LOCK:
                _PARSE_INFLIGHT.pop(key, None)
            event.set()


def _parse_nodes(path: str, uv_set: int, only) -> PreviewModel | None:
    shape = _open_shape(path, uv_set)
    if shape is None:
        return None
    opened = isinstance(shape, _Shape)
    nodes = only(shape.nodes() if opened else _nodes_of(shape))
    if not nodes:
        return None
    if not opened:
        return _only_nodes(shape, nodes)
    try:
        model = shape.model(nodes)
    except Exception as e:
        print(f"[DEBUG] model preview: .dae not read in parts: {type(e).__name__}: {e}")
        return None
    key = _shape_key(path, uv_set)
    with _PARSE_LOCK:
        grown = key is not None and _PARSE_CACHE.get(key) is shape
    if grown:
        _keep(key, shape)
    return model


def parse_shape(path: str, uv_set: int = 0, only=None, wanted=_always) -> PreviewModel:
    model = _from_compiled(path, uv_set, only, wanted)
    if model is not None:
        return model
    if only is not None:
        model = _parse_nodes(path, uv_set, only)
        if model is not None:
            return model
    key = _shape_key(path, uv_set)
    if key is None:
        return _parse_shape_uncached(path, uv_set)
    other_key = (*key[:-1], 1 - key[-1])
    while True:
        with _PARSE_LOCK:
            hit, other = _known(key, whole=True)
            if hit is not None:
                return copy_model(hit)
            started = _PARSE_CACHE.get(key)
            event = _PARSE_INFLIGHT.get(key)
            if event is None:
                event = _PARSE_INFLIGHT[key] = threading.Event()
                mine = True
            else:
                mine = False
        if not mine:
            event.wait()
            with _PARSE_LOCK:
                if key not in _PARSE_CACHE and other_key not in _PARSE_CACHE:
                    break
            continue
        try:
            if isinstance(other, PreviewModel):
                model = with_uv_set(other, uv_set)
                if model is not None:
                    _keep(key, model, other_key)
                    return copy_model(model)
            elif other is not None and started is None:
                started = other.for_uv(uv_set)
            model, store_at = _parse_shape_stored(path, uv_set, key, started, wanted)
            kept = _keep(key, model, *((other_key,) if isinstance(other, _Shape) else ()))
            if store_at:
                from . import disk_cache
                disk_cache.later(store_at, lambda: _shape_to_disk(store_at, model))
            return copy_model(model) if kept or store_at else model
        finally:
            with _PARSE_LOCK:
                _PARSE_INFLIGHT.pop(key, None)
            event.set()
    return _parse_shape_uncached(path, uv_set)


def open_text(path):
    key = _shape_key(path, 0)
    if key is not None:
        with _PARSE_LOCK:
            for uv_set in (0, 1):
                shape = _PARSE_CACHE.get((*key[:-1], uv_set))
                if isinstance(shape, _Shape) and shape._numbers is not None:
                    return shape._numbers.text()
    return None


def open_ahead(path: str, uv_set: int = 0) -> None:
    try:
        form, key = _compiled_form(path)
        if key is None or _open_compiled(form, key) is None:
            _open_shape(path, uv_set)
    except Exception:
        pass


class _Reading:

    def __init__(self, resolve, uv_set: int, only, wanted, slots):
        self._nodes = self._model = self._error = None
        self._named = threading.Event()

        def ask(nodes: dict):
            self._nodes = nodes
            self._named.set()
            return only(nodes)

        def run():
            if slots is not None:
                slots.acquire()
            try:
                self._model = parse_shape(resolve(), uv_set, None if only is None else ask, wanted)
            except BaseException as e:
                self._error = e
            finally:
                if slots is not None:
                    slots.release()
                self._named.set()

        self._thread = threading.Thread(target=run, name="preview-shape", daemon=True)
        self._thread.start()

    def nodes(self) -> dict:
        self._named.wait()
        if self._nodes is not None:
            return self._nodes
        self._thread.join()
        if self._error is not None:
            raise self._error
        return _nodes_of(self._model)

    def __call__(self) -> PreviewModel:
        self._thread.join()
        if self._error is not None:
            raise self._error
        model, self._model = self._model, None
        return model


def start_parsing(resolve, uv_set: int = 0, only=None, wanted=_always, slots=None) -> _Reading:
    return _Reading(resolve, uv_set, only, wanted, slots)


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
            groups.append(g.but(
                name=name, first=g.first + cursor, source=label,
                part=part_of.get(g.node, ""),
                active=True if act is None else g.node in act,
            ))
        blocks.append(m.vertices)
        warnings += [f"[{label}] {w}" for w in m.warnings]
        cursor += m.vertices.shape[0]
    v = np.ascontiguousarray(np.concatenate(blocks, axis=0))
    lowest, highest = bounds(v)
    return PreviewModel(
        groups=groups, vertices=v,
        bounds_min=lowest, bounds_max=highest,
        warnings=warnings,
        uv_set_count=max(m.uv_set_count for m in models),
    )
