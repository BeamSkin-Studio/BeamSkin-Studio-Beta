from __future__ import annotations

import io
import struct

import numpy as np

from .dae_geometry import DaeParseError, PreviewGroup, PreviewModel, _node_rotation

COMPILED_SHAPE_EXTS = (".cdae", ".cached.dts")

_SHAPE_VERSION = 31
_PACK_VECTORS = (
    "nodes", "objects", "subShapeFirstNode", "subShapeFirstObject", "subShapeNumNodes",
    "subShapeNumObjects", "defaultRotations", "defaultTranslations", "nodeRotations",
    "nodeTranslations", "nodeUniformScales", "nodeAlignedScales", "nodeArbitraryScaleFactors",
    "nodeArbitraryScaleRots", "groundTranslations", "groundRotations", "objectStates",
    "triggers", "details",
)
_MESH_VECTORS = ("verts", "tverts", "tverts2", "colors", "norms", "encodedNorms",
                 "primitives", "indices", "tangents")

_TYPE_MASK = 3 << 30
_STRIP = 1 << 30
_FAN = 2 << 30
_NO_MATERIAL = 1 << 28
_MATERIAL_MASK = ~(_TYPE_MASK | (1 << 29) | _NO_MATERIAL) & 0xFFFFFFFF

_STANDARD, _SKIN, _DECAL, _SORTED, _NULL = 0, 1, 2, 3, 4

_AXIS_FIX = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], dtype=np.float64)


def is_compiled_shape(path: str) -> bool:
    low = str(path).lower()
    return low.endswith(COMPILED_SHAPE_EXTS)


def shape_stem(path: str) -> str:
    low = str(path).replace("\\", "/").lower()
    for ext in (".cached.dts", ".cdae", ".dae"):
        if low.endswith(ext):
            return low[: -len(ext)]
    return low


def _open_bytes(source) -> bytes:
    if isinstance(source, (bytes, bytearray)):
        return bytes(source)
    if isinstance(source, io.IOBase) or hasattr(source, "read"):
        return source.read()
    with open(source, "rb") as fh:
        return fh.read()


def _header(data: bytes) -> tuple[dict, bytes]:
    import msgpack

    if len(data) < 8:
        raise DaeParseError("Compiled shape file is too short.")
    version, header_size = struct.unpack_from("<iI", data, 0)
    if version & 0xFF != _SHAPE_VERSION:
        raise DaeParseError(f"Unsupported compiled shape version {version & 0xFF} (expected 31).")
    header = msgpack.unpackb(data[8:8 + header_size], raw=False, strict_map_key=False)
    body = data[8 + header_size:]
    if isinstance(header, dict) and header.get("compression"):
        try:
            import zstandard
        except ImportError as e:
            raise DaeParseError("This compiled shape is zstd-compressed and the 'zstandard' "
                                "package is not installed.") from e
        body = zstandard.ZstdDecompressor().decompress(
            body, max_output_size=max(int(header.get("bodysize") or 0), 1 << 20) * 4)
    return header if isinstance(header, dict) else {}, body


def object_names(source) -> list[str]:
    data = _open_bytes(source) if not isinstance(source, str) else None
    if data is None:
        with open(source, "rb") as fh:
            head = fh.read(8)
            if len(head) < 8:
                return []
            _, header_size = struct.unpack_from("<iI", head, 0)
            data = head + fh.read(header_size)
    try:
        import msgpack
        _, header_size = struct.unpack_from("<iI", data, 0)
        header = msgpack.unpackb(data[8:8 + header_size], raw=False, strict_map_key=False)
    except Exception:
        return []
    names = header.get("objectNames") if isinstance(header, dict) else None
    return [str(n) for n in names] if isinstance(names, list) else []


def _quat16_matrix(q) -> np.ndarray:
    x, y, z, w = (float(v) / 32767.0 for v in q)
    n = (x * x + y * y + z * z + w * w) ** 0.5 or 1.0
    x, y, z, w = x / n, y / n, z / n, w / n
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ]).T


def _triangles(prim_type: int, start: int, count: int, indices: np.ndarray) -> np.ndarray:
    idx = indices[start:start + count]
    if prim_type == 0:
        return idx[: (idx.size // 3) * 3].reshape(-1, 3)
    if idx.size < 3:
        return np.zeros((0, 3), dtype=np.int64)
    if prim_type == _STRIP:
        tris = []
        for i in range(idx.size - 2):
            a, b, c = idx[i], idx[i + 1], idx[i + 2]
            tris.append((a, b, c) if i % 2 == 0 else (b, a, c))
        tris = np.array(tris, dtype=np.int64)
    else:
        tris = np.stack([np.full(idx.size - 2, idx[0]), idx[1:-1], idx[2:]], axis=1)
    keep = (tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])
    return tris[keep]


def parse_cdae(source, uv_set: int = 0) -> PreviewModel:
    import msgpack

    try:
        data = _open_bytes(source)
        _header_map, body = _header(data)
    except DaeParseError:
        raise
    except Exception as e:
        raise DaeParseError(f"Cannot read compiled shape: {type(e).__name__}: {e}") from e

    up = msgpack.Unpacker(raw=False, strict_map_key=False, max_buffer_size=max(len(body), 1 << 20))
    up.feed(body)
    nxt = up.__next__
    try:
        for _ in range(6):
            nxt()
        vec: dict[str, tuple[int, int, bytes]] = {}
        for name in _PACK_VECTORS:
            count, size, blob = nxt(), nxt(), nxt()
            vec[name] = (int(count), int(size), bytes(blob or b""))
        names = [str(nxt()) for _ in range(int(nxt()))]

        meshes: list[dict | None] = []
        for _ in range(int(nxt())):
            mesh_type = int(nxt())
            if mesh_type == _NULL:
                meshes.append(None)
                continue
            nxt(); nxt(); parent = int(nxt())
            nxt(); nxt(); nxt()
            mesh = {"type": mesh_type, "parent": parent}
            for vname in _MESH_VECTORS:
                count, size, blob = nxt(), nxt(), nxt()
                mesh[vname] = (int(count), int(size), bytes(blob or b""))
            nxt(); nxt()
            if mesh_type == _SKIN:
                if parent < 0:
                    for _ in range(2):
                        nxt(); nxt(); nxt()
                nxt(); nxt(); nxt()
                if parent < 0:
                    for _ in range(4):
                        nxt(); nxt(); nxt()
            meshes.append(mesh)

        materials: list[str] = []
        try:
            for _ in range(int(nxt())):
                raise DaeParseError("animated shape")
            for _ in range(int(nxt())):
                materials.append(str(nxt()))
                for _ in range(6):
                    nxt()
        except (StopIteration, DaeParseError):
            pass
    except StopIteration as e:
        raise DaeParseError("Compiled shape ended early (unsupported variant of the format).") from e

    def ints(name, per):
        count, size, blob = vec[name]
        if not count:
            return np.zeros((0, per), dtype=np.int32)
        return np.frombuffer(blob, dtype="<i4", count=count * per).reshape(count, per)

    nodes = ints("nodes", 5)
    objects = ints("objects", 6)
    details = vec["details"]
    count, _, blob = vec["defaultRotations"]
    rotations = np.frombuffer(blob, dtype="<i2", count=count * 4).reshape(count, 4) if count else None
    count, _, blob = vec["defaultTranslations"]
    translations = np.frombuffer(blob, dtype="<f4", count=count * 3).reshape(count, 3) if count else None

    world: dict[int, np.ndarray] = {}

    def node_world(i: int, depth: int = 0) -> np.ndarray:
        if i in world:
            return world[i]
        m = np.eye(4)
        if rotations is not None and i < len(rotations):
            m[:3, :3] = _quat16_matrix(rotations[i])
        if translations is not None and i < len(translations):
            m[:3, 3] = translations[i]
        parent = int(nodes[i][1]) if i < len(nodes) else -1
        if 0 <= parent < len(nodes) and parent != i and depth < 64:
            m = node_world(parent, depth + 1) @ m
        world[i] = m
        return m

    detail_num = 0
    if details[0]:
        detail_num = int(struct.unpack_from("<i", details[2], 8)[0])

    groups: list[PreviewGroup] = []
    blocks: list[np.ndarray] = []
    used: dict[str, int] = {}
    cursor = 0
    has_uv2 = False
    for obj in objects:
        name_index, num_meshes, start, node_index = (int(v) for v in obj[:4])
        if num_meshes <= 0 or not (0 <= detail_num < num_meshes):
            continue
        mesh_index = start + detail_num
        if not (0 <= mesh_index < len(meshes)):
            continue
        mesh = meshes[mesh_index]
        if mesh is None and num_meshes > 0:
            continue
        if mesh["parent"] >= 0 and 0 <= mesh["parent"] < len(meshes) and meshes[mesh["parent"]]:
            parent = meshes[mesh["parent"]]
            for key in ("verts", "tverts", "tverts2", "norms"):
                if not mesh[key][0]:
                    mesh[key] = parent[key]
        obj_name = names[name_index] if 0 <= name_index < len(names) else f"object{name_index}"
        nv = mesh["verts"][0]
        if not nv or not mesh["primitives"][0]:
            continue
        pos = np.frombuffer(mesh["verts"][2], dtype="<f4", count=nv * 3).reshape(nv, 3).astype(np.float64)
        if mesh["norms"][0] >= nv:
            nrm = np.frombuffer(mesh["norms"][2], dtype="<f4", count=nv * 3).reshape(nv, 3).astype(np.float64)
        else:
            nrm = None
        uv0 = (np.frombuffer(mesh["tverts"][2], dtype="<f4", count=nv * 2).reshape(nv, 2)
               if mesh["tverts"][0] >= nv else None)
        uv1 = (np.frombuffer(mesh["tverts2"][2], dtype="<f4", count=nv * 2).reshape(nv, 2)
               if mesh["tverts2"][0] >= nv else None)
        if uv0 is not None:
            uv0 = uv0 * np.array([1.0, -1.0], dtype=np.float32) + np.array([0.0, 1.0], dtype=np.float32)
        if uv1 is not None:
            uv1 = uv1 * np.array([1.0, -1.0], dtype=np.float32) + np.array([0.0, 1.0], dtype=np.float32)
        has_uv2 = has_uv2 or uv1 is not None
        icount, isize, iblob = mesh["indices"]
        indices = np.frombuffer(iblob, dtype="<u4" if isize == 4 else "<u2", count=icount).astype(np.int64)
        pcount, _, pblob = mesh["primitives"]
        prims = np.frombuffer(pblob, dtype="<u4", count=pcount * 3).reshape(pcount, 3)

        m = node_world(node_index) if 0 <= node_index < len(nodes) else np.eye(4)
        lin, trans = m[:3, :3], m[:3, 3]
        try:
            nrm_mat = np.linalg.inv(lin).T
        except np.linalg.LinAlgError:
            nrm_mat = np.eye(3)
        wpos = (pos @ lin.T + trans) @ _AXIS_FIX.T
        node_offset = tuple(float(v) for v in trans @ _AXIS_FIX.T)
        parent = int(nodes[node_index][1]) if 0 <= node_index < len(nodes) else -1
        parent_t = (node_world(parent)[:3, 3] if 0 <= parent < len(nodes) and parent != node_index
                    else np.zeros(3))
        parent_offset = tuple(float(v) for v in parent_t @ _AXIS_FIX.T)
        node_rotation = _node_rotation(lin, _AXIS_FIX)

        per_material: dict[str, list[np.ndarray]] = {}
        for p_start, p_count, mat_index in prims:
            tris = _triangles(int(mat_index) & _TYPE_MASK, int(p_start), int(p_count), indices)
            tris = tris[(tris < nv).all(axis=1)] if tris.size else tris
            if not tris.size:
                continue
            if int(mat_index) & _NO_MATERIAL:
                material = "material"
            else:
                mi = int(mat_index) & _MATERIAL_MASK
                material = materials[mi] if 0 <= mi < len(materials) else f"material{mi}"
            per_material.setdefault(material, []).append(tris)

        for material, tri_list in per_material.items():
            tri = np.concatenate(tri_list, axis=0)[:, [0, 2, 1]].reshape(-1)
            p = wpos[tri]
            if nrm is not None:
                n = (nrm[tri] @ nrm_mat.T) @ _AXIS_FIX.T
            else:
                a, b, c = p[0::3], p[1::3], p[2::3]
                fn = np.cross(b - a, c - a)
                n = np.repeat(fn, 3, axis=0)
            ln = np.linalg.norm(n, axis=1, keepdims=True)
            ln[ln == 0] = 1.0
            n = n / ln
            has_uv = uv0 is not None
            t0 = uv0[tri].astype(np.float64) if has_uv else np.zeros((tri.size, 2))
            t1 = uv1[tri].astype(np.float64) if uv1 is not None else t0
            chosen = t1 if (uv_set == 1 and uv1 is not None) else t0
            block = np.concatenate([p, n, chosen, t0, t1], axis=1).astype(np.float32)
            if np.linalg.det(lin) < 0:
                tris3 = block.reshape((-1, 3, block.shape[1]))
                tris3[:, [1, 2], :] = tris3[:, [2, 1], :]
                block = tris3.reshape((-1, block.shape[1]))
            base = f"{obj_name}:{material}"
            used[base] = used.get(base, 0) + 1
            gname = base if used[base] == 1 else f"{base}#{used[base]}"
            uv_range = ()
            if has_uv and chosen.shape[0]:
                lo, hi = chosen.min(axis=0), chosen.max(axis=0)
                uv_range = (float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1]))
            uv_sets = (1 if has_uv else 0) + (1 if uv1 is not None else 0)
            groups.append(PreviewGroup(
                gname, obj_name, material, cursor, block.shape[0], has_uv,
                uv_sets, bool(uv_set == 1 and uv1 is None and has_uv), uv_range,
                node_offset=node_offset, parent_offset=parent_offset,
                node_rotation=node_rotation,
            ))
            blocks.append(block)
            cursor += block.shape[0]

    if not blocks:
        raise DaeParseError("No triangle geometry found in this compiled shape.")
    vertices = np.ascontiguousarray(np.concatenate(blocks, axis=0))
    return PreviewModel(
        groups=groups,
        vertices=vertices,
        bounds_min=vertices[:, :3].min(axis=0),
        bounds_max=vertices[:, :3].max(axis=0),
        warnings=[],
        uv_set_count=2 if has_uv2 else 1,
    )
