from __future__ import annotations

import io
import struct
from itertools import islice

import numpy as np

from .dae_geometry import (
    Cancelled, DaeParseError, PreviewGroup, PreviewModel, _always, _node_rotation, bounds)

COMPILED_SHAPE_EXTS = (".cdae", ".cached.dts")

_SHAPE_VERSION = 31
_OLD_VERSION = 26
_PACK_VECTORS = (
    "nodes", "objects", "subShapeFirstNode", "subShapeFirstObject", "subShapeNumNodes",
    "subShapeNumObjects", "defaultRotations", "defaultTranslations", "nodeRotations",
    "nodeTranslations", "nodeUniformScales", "nodeAlignedScales", "nodeArbitraryScaleFactors",
    "nodeArbitraryScaleRots", "groundTranslations", "groundRotations", "objectStates",
    "triggers", "details",
)
_MESH_VECTORS = ("verts", "tverts", "tverts2", "colors", "norms", "encodedNorms",
                 "primitives", "indices", "tangents")
_SEQUENCE_VALUES = 21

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


def _header(data: bytes) -> tuple:
    import msgpack

    if len(data) < 8:
        raise DaeParseError("Compiled shape file is too short.")
    version, header_size = struct.unpack_from("<iI", data, 0)
    if version & 0xFF != _SHAPE_VERSION:
        raise DaeParseError(f"Unsupported compiled shape version {version & 0xFF} (expected 31 or 26).")
    header = msgpack.unpackb(data[8:8 + header_size], raw=False, strict_map_key=False)
    body = memoryview(data)[8 + header_size:]
    if isinstance(header, dict) and header.get("compression"):
        try:
            import zstandard
        except ImportError as e:
            raise DaeParseError("This compiled shape is zstd-compressed and the 'zstandard' "
                                "package is not installed.") from e
        body = zstandard.ZstdDecompressor().decompress(
            body, max_output_size=max(int(header.get("bodysize") or 0), 1 << 20) * 4)
    return header if isinstance(header, dict) else {}, body


def _is_old(data) -> bool:
    return len(data) >= 4 and struct.unpack_from("<i", data, 0)[0] & 0xFF == _OLD_VERSION


def object_names(source) -> list[str]:
    if hasattr(source, "start"):
        start = source.start
    else:
        data = _open_bytes(source)
        start = lambda length: data[:length]
    head = start(1 << 16)
    if len(head) < 8:
        return []
    if _is_old(head):
        try:
            v = _old_values(_open_bytes(source))
        except (DaeParseError, struct.error):
            return []
        at = 6 + 3 * _PACK_VECTORS.index("objects")
        names = v[6 + 3 * len(_PACK_VECTORS) + 1:]
        return [names[i] for i in np.frombuffer(v[at + 2], "<i4").reshape(-1, 6)[:, 0].tolist()]
    version, header_size = struct.unpack_from("<iI", head, 0)
    if version & 0xFF != _SHAPE_VERSION:
        return []
    if 8 + header_size > len(head):
        head = start(8 + header_size)
    try:
        import msgpack
        header = msgpack.unpackb(head[8:8 + header_size], raw=False, strict_map_key=False)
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
        old = _old_values(data) if _is_old(data) else None
        body = b"" if old is not None else _header(data)[1]
    except DaeParseError:
        raise
    except Exception as e:
        raise DaeParseError(f"Cannot read compiled shape: {type(e).__name__}: {e}") from e

    up = msgpack.Unpacker(raw=False, strict_map_key=False, max_buffer_size=max(len(body), 1 << 20))
    up.feed(body)
    nxt = up.__next__ if old is None else iter(old).__next__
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
            for _ in range(int(nxt()) * _SEQUENCE_VALUES):
                nxt()
            for _ in range(int(nxt())):
                materials.append(str(nxt()))
                for _ in range(6):
                    nxt()
        except (StopIteration, TypeError, ValueError):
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
        uv_sets_plain=True,
    )


class _Buffers:

    def __init__(self, data: bytes, size: int, start16: int, start8: int):
        if not 0 <= start16 <= start8 <= size or 16 + 4 * size > len(data):
            raise DaeParseError("The compiled shape's sizes do not fit the file.")
        self._data = memoryview(data)
        self._at = [16, 16 + 4 * start16, 16 + 4 * start8]
        self._ends = [16 + 4 * start16, 16 + 4 * start8, 16 + 4 * size]
        self._guards = 0

    def take(self, buffer: int, length: int) -> bytes:
        at = self._at[buffer]
        if length < 0 or at + length > self._ends[buffer]:
            raise DaeParseError("The compiled shape ended early (unsupported variant of the format).")
        self._at[buffer] = at + length
        return bytes(self._data[at:at + length])

    def words(self, count: int) -> bytes:
        return self.take(0, 4 * count)

    def ints(self, count: int) -> tuple:
        return struct.unpack(f"<{count}i", self.words(count))

    def int(self) -> int:
        return self.ints(1)[0]

    def guard(self) -> None:
        n = self._guards
        found = (self.int(), *struct.unpack("<h", self.take(1, 2)), *struct.unpack("<b", self.take(2, 1)))
        if (found[0], found[1] & 0xFFFF, found[2] & 0xFF) != (n, n & 0xFFFF, n & 0xFF):
            raise DaeParseError(f"The compiled shape is not laid out as expected (section {n}).")
        self._guards += 1

    def text(self) -> str:
        at = self._at[2]
        end = self._data[at:self._ends[2]].tobytes().find(b"\0") if at < self._ends[2] else -1
        if end < 0:
            raise DaeParseError("The compiled shape ended early (unsupported variant of the format).")
        return self.take(2, end + 1)[:-1].decode("utf-8", "replace")


def _old_values(data: bytes) -> list:
    if len(data) < 16:
        raise DaeParseError("Compiled shape file is too short.")
    _version, size, start16, start8 = struct.unpack_from("<4i", data, 0)
    b = _Buffers(data, size, start16, start8)
    (nodes, objects, decals, sub_shapes, ifl, rotations, translations, uniform, aligned, arbitrary,
     ground, states, decal_states, triggers, details, meshes, names) = b.ints(17)
    out: list = [*b.ints(2)]
    b.guard()
    out += [b.words(1), b.words(1), b.words(3), b.words(6)]
    b.guard()
    vec = {name: (0, 0, b"") for name in _PACK_VECTORS}

    def vector(name: str, count: int, words: int) -> None:
        vec[name] = (count, 4 * words, b.words(count * words))

    def quaternions(name: str, count: int) -> None:
        vec[name] = (count, 8, b.take(1, 8 * count))

    vector("nodes", nodes, 5)
    b.guard()
    vector("objects", objects, 6)
    b.guard()
    b.words(5 * decals)
    b.guard()
    b.words(5 * ifl)
    b.guard()
    vector("subShapeFirstNode", sub_shapes, 1)
    vector("subShapeFirstObject", sub_shapes, 1)
    b.words(sub_shapes)
    b.guard()
    vector("subShapeNumNodes", sub_shapes, 1)
    vector("subShapeNumObjects", sub_shapes, 1)
    b.words(sub_shapes)
    b.guard()
    quaternions("defaultRotations", nodes)
    vector("defaultTranslations", nodes, 3)
    vector("nodeTranslations", translations, 3)
    quaternions("nodeRotations", rotations)
    b.guard()
    vector("nodeUniformScales", uniform, 1)
    vector("nodeAlignedScales", aligned, 3)
    vector("nodeArbitraryScaleFactors", arbitrary, 3)
    quaternions("nodeArbitraryScaleRots", arbitrary)
    b.guard()
    vector("groundTranslations", ground, 3)
    quaternions("groundRotations", ground)
    b.guard()
    vector("objectStates", states, 3)
    b.guard()
    b.words(decal_states)
    b.guard()
    vector("triggers", triggers, 2)
    b.guard()
    vector("details", details, 13)
    b.guard()

    found = [meshes]
    for _ in range(meshes):
        found += _old_mesh(b)
    b.guard()
    out += [value for name in _PACK_VECTORS for value in vec[name]]
    out += [names, *(b.text() for _ in range(names))]
    b.guard()
    out += found

    sequences, materials = _old_materials(data, 16 + 4 * size)
    out += [sequences, *[0] * (_SEQUENCE_VALUES * sequences), len(materials)]
    for name in materials:
        out += [name, 0, 0, 0, 0, 0, 0]
    return out


def _old_mesh(b: _Buffers) -> list:
    kind = b.int()
    if kind == _NULL:
        return [kind]
    if kind not in (_STANDARD, _SKIN):
        raise DaeParseError(f"The compiled shape has a mesh of an unknown kind ({kind}).")
    b.guard()
    frames, material_frames, parent = b.ints(3)
    out = [kind, frames, material_frames, parent, b.words(6), b.words(3), b.words(1)]
    own = parent < 0

    def vector(count: int, words: int, there: bool = True) -> tuple:
        return (count, 4 * words, b.words(count * words)) if there else (0, 0, b"")

    vertices = b.int()
    verts = vector(vertices, 3, own)
    uv0 = vector(b.int(), 2, own)
    uv1 = vector(b.int(), 2, own)
    colors = vector(b.int(), 1, own)
    norms = vector(vertices, 3, own)
    encoded = (vertices, 1, b.take(2, vertices)) if own else (0, 0, b"")
    primitives = vector(b.int(), 3)
    indices = vector(b.int(), 1)
    b.take(1, 2 * b.int())
    per_frame, flags = b.ints(2)
    b.guard()
    for one in (verts, uv0, uv1, colors, norms, encoded, primitives, indices, (0, 0, b"")):
        out += one
    out += [per_frame, flags]
    if kind == _SKIN:
        count = b.int()
        initial = [*vector(count, 3, own), *vector(count, 3, own)]
        if own:
            b.take(2, count)
            out += initial
        out += vector(b.int(), 16)
        weights = b.int()
        links = [vector(weights, 1, own) for _ in range(3)]
        bones = vector(b.int(), 1, own)
        if own:
            for one in (*links, bones):
                out += one
        b.guard()
    return out


def _old_materials(data: bytes, at: int) -> tuple:
    def ints(count: int) -> tuple:
        nonlocal at
        values = struct.unpack_from(f"<{count}i", data, at)
        at += 4 * count
        return values

    try:
        sequences, = ints(1)
        for _ in range(sequences):
            ints(15)
            for _ in range(8):
                _unused, words = ints(2)
                ints(words)
        at += 1
        names = []
        for _ in range(ints(1)[0]):
            length = data[at]
            names.append(data[at + 1:at + 1 + length].decode("utf-8", "replace"))
            at += 1 + length
        return sequences, names
    except (struct.error, IndexError) as e:
        raise DaeParseError("The compiled shape's list of materials cannot be read.") from e


class Unusual(DaeParseError):
    pass


def _values(body) -> list:
    import msgpack

    up = msgpack.Unpacker(io.BytesIO(body), read_size=1 << 16, raw=False, strict_map_key=False,
                          max_buffer_size=max(len(body), 1 << 20))
    out: list = []
    while more := list(islice(up, 4096)):
        out += more
    return out


def _owners(counts: np.ndarray) -> np.ndarray:
    ends = np.cumsum(counts)
    out = np.zeros(int(ends[-1]) + 1, dtype=np.intp)
    np.add.at(out, ends[:-1], 1)
    return np.cumsum(out[:-1], out=out[:-1])


def _rotations(quats: np.ndarray) -> np.ndarray:
    q = quats.astype(np.float64) / 32767.0
    length = np.sqrt((q * q).sum(axis=1, keepdims=True))
    length[length == 0] = 1.0
    x, y, z, w = (q / length).T
    out = np.empty((len(q), 3, 3))
    out[:, 0, 0], out[:, 1, 0], out[:, 2, 0] = 1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)
    out[:, 0, 1], out[:, 1, 1], out[:, 2, 1] = 2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)
    out[:, 0, 2], out[:, 1, 2], out[:, 2, 2] = 2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)
    return out


class CompiledShape:

    def __init__(self, data: bytes):
        v = _old_values(data) if _is_old(data) else _values(_header(data)[1])
        at = 6
        vec = {}
        for name in _PACK_VECTORS:
            vec[name] = v[at:at + 3]
            at += 3
        count = v[at]
        names = v[at + 1:at + 1 + count]
        at += 1 + count
        count = v[at]
        at += 1
        meshes = []
        for _ in range(count):
            if v[at] != _STANDARD or v[at + 3] >= 0:
                raise Unusual("a mesh of another kind, or one that shares its parent's vertices")
            meshes.append(at + 7)
            at += 9 + 3 * len(_MESH_VECTORS)
        at += 1 + _SEQUENCE_VALUES * v[at]
        count = v[at]
        materials = v[at + 1:at + 1 + 7 * count:7]
        if len(v) != at + 1 + 7 * count or not all(type(m) is str for m in materials):
            raise Unusual("something else after the meshes")

        objects = np.frombuffer(vec["objects"][2] or b"", "<i4").reshape(-1, 6)[::-1]
        details = vec["details"]
        if (not len(objects) or (objects[:, 1] != 1).any() or details[0] != 1
                or struct.unpack_from("<i", details[2], 8)[0] != 0):
            raise Unusual("levels of detail")
        self._names = [names[i] for i in objects[:, 0].tolist()]
        starts = [meshes[i] for i in objects[:, 2].tolist()]

        def vector(name: str) -> list:
            k = 3 * _MESH_VECTORS.index(name) + 2
            return [v[a + k] or b"" for a in starts]

        self._verts, self._norms = vector("verts"), vector("norms")
        self._uv0, self._uv1 = vector("tverts"), vector("tverts2")
        self._indices = vector("indices")
        self._vertex_counts = np.array([len(b) // 12 for b in self._verts])
        self._index_counts = np.array([len(b) // 4 for b in self._indices])
        size = 3 * _MESH_VECTORS.index("indices") + 1
        for a, n, normals, uv0, uv1 in zip(starts, self._vertex_counts.tolist(), self._norms, self._uv0, self._uv1):
            if v[a + size] != 4 or len(normals) != 12 * n or len(uv0) != 8 * n or len(uv1) not in (0, 8 * n):
                raise Unusual("the vectors of a mesh")

        primitives = vector("primitives")
        counts = np.array([len(b) // 12 for b in primitives])
        rows = np.frombuffer(b"".join(primitives), "<u4").reshape(-1, 3).astype(np.int64)
        owner = np.repeat(np.arange(len(starts)), counts)
        ends = np.cumsum(rows[:, 1])
        first = np.cumsum(self._index_counts) - self._index_counts
        if (not counts.all() or (rows[:, 2] & _TYPE_MASK).any() or (rows[:, 1] % 3).any()
                or ends[-1] != self._index_counts.sum()
                or not np.array_equal(rows[:, 0] + first[owner], ends - rows[:, 1])):
            raise Unusual("not plain lists of triangles")
        self._parts: list = [[] for _ in starts]
        for i, n, material in zip(owner.tolist(), rows[:, 1].tolist(), rows[:, 2].tolist()):
            if n:
                self._parts[i].append((
                    "material" if material & _NO_MATERIAL else materials[material & _MATERIAL_MASK], n))
        if not any(self._parts):
            raise Unusual("no triangles")
        self._uv_sets = [2 if uv1 else 1 for uv1 in self._uv1]

        nodes = np.frombuffer(vec["nodes"][2] or b"", "<i4").reshape(-1, 5)
        turn = _rotations(np.frombuffer(vec["defaultRotations"][2] or b"", "<i2").reshape(-1, 4))
        move = np.frombuffer(vec["defaultTranslations"][2] or b"", "<f4").reshape(-1, 3).astype(np.float64)
        of = objects[:, 3]
        if not len(nodes) == len(turn) == len(move) or (of < 0).any():
            raise Unusual("nodes without a place")
        for i, parent in enumerate(nodes[:, 1].tolist()):
            if parent >= i:
                raise Unusual("the order of the nodes")
            if parent >= 0:
                move[i] = turn[parent] @ move[i] + move[parent]
                turn[i] = turn[parent] @ turn[i]
        above = nodes[of, 1]
        self._turn, self._move = turn[of], move[of]
        self._move_above = np.where(above[:, None] >= 0, move[above], 0.0)

    def nodes(self) -> dict:
        out: dict = {}
        for name, parts in zip(self._names, self._parts):
            if parts:
                out.setdefault(name, set()).update(material for material, _count in parts)
        return out

    def nbytes(self) -> int:
        return sum(len(b) for blobs in (self._verts, self._norms, self._uv0, self._uv1, self._indices)
                   for b in blobs)

    def _vertices(self, use: list, uv_set: int) -> np.ndarray:
        vertex_counts, index_counts = self._vertex_counts[use], self._index_counts[use]
        ends = np.cumsum(vertex_counts)
        starts = ends - vertex_counts

        def join(blobs: list, dtype: str, per: int) -> np.ndarray:
            return np.frombuffer(b"".join([blobs[i] for i in use]), dtype).reshape(-1, per)

        index = join(self._indices, "<u4", 1)[:, 0]
        if (np.maximum.reduceat(index, np.cumsum(index_counts) - index_counts) >= vertex_counts).any():
            raise Unusual("a triangle without its vertices")
        position, normal = join(self._verts, "<f4", 3), join(self._norms, "<f4", 3)
        turn = self._turn[use]
        turned = np.flatnonzero((turn != np.eye(3)).any(axis=(1, 2))).tolist()
        if turned:
            position, normal = position.copy(), normal.copy()
            for k in turned:
                rows = slice(int(starts[k]), int(ends[k]))
                position[rows], normal[rows] = position[rows] @ turn[k].T, normal[rows] @ turn[k].T
        move, owner = self._move[use].astype(np.float32), _owners(vertex_counts)
        length = np.sqrt(np.einsum("ij,ij->i", normal, normal))
        length[length == 0] = 1.0
        data = np.empty((len(position), 12), dtype=np.float32)
        for column, axis in ((0, 0), (1, 2), (2, 1)):
            np.add(position[:, axis], np.take(move[:, axis], owner), out=data[:, column])
            np.divide(normal[:, axis], length, out=data[:, 3 + column])
        np.negative(data[:, 2], out=data[:, 2])
        np.negative(data[:, 5], out=data[:, 5])

        uv = join(self._uv0, "<f4", 2)
        data[:, 8] = uv[:, 0]
        np.subtract(1.0, uv[:, 1], out=data[:, 9])
        data[:, 10:12] = data[:, 8:10]
        two = np.array([self._uv_sets[i] == 2 for i in use])
        if two.any():
            rows = np.take(two, owner)
            uv = join(self._uv1, "<f4", 2)
            data[rows, 10] = uv[:, 0]
            data[rows, 11] = 1.0 - uv[:, 1]
        data[:, 6:8] = data[:, 10:12] if uv_set == 1 else data[:, 8:10]

        index = index.reshape(-1, 3)
        base = np.take(starts, _owners(index_counts // 3))
        corners = np.empty(index.shape, dtype=np.intp)
        for column, corner in ((0, 0), (1, 2), (2, 1)):
            np.add(index[:, corner], base, out=corners[:, column], casting="unsafe")
        return np.take(data, corners.reshape(-1), axis=0)

    def model(self, uv_set: int = 0, nodes=None, wanted=_always) -> PreviewModel | None:
        use = [i for i, name in enumerate(self._names) if self._parts[i] and (nodes is None or name in nodes)]
        if not use:
            return None
        vertices = self._vertices(use, uv_set)
        if not wanted():
            raise Cancelled
        first, cursor = [], 0
        for i in use:
            for _material, count in self._parts[i]:
                first.append(cursor)
                cursor += count
        low = np.minimum.reduceat(vertices[:, 6:8], first, axis=0).tolist()
        high = np.maximum.reduceat(vertices[:, 6:8], first, axis=0).tolist()
        offsets, above = (self._move @ _AXIS_FIX.T).tolist(), (self._move_above @ _AXIS_FIX.T).tolist()
        turns = _AXIS_FIX @ self._turn @ _AXIS_FIX.T
        level = (np.abs(turns - np.eye(3)).max(axis=(1, 2)) < 1e-6).tolist()

        groups: list[PreviewGroup] = []
        used: dict[str, int] = {}
        chosen = set(use)
        cursor = k = 0
        for i, (node, parts) in enumerate(zip(self._names, self._parts)):
            uv_sets = self._uv_sets[i]
            for material, count in parts:
                name = f"{node}:{material}"
                n = used[name] = used.get(name, 0) + 1
                group = PreviewGroup(name if n == 1 else f"{name}#{n}", node, material, cursor, count,
                                     True, uv_sets, uv_set == 1 and uv_sets == 1)
                if i in chosen:
                    group.uv_range = (*low[k], *high[k])
                    group.node_offset, group.parent_offset = tuple(offsets[i]), tuple(above[i])
                    group.node_rotation = () if level[i] else tuple(turns[i].reshape(-1).tolist())
                    cursor += count
                    k += 1
                else:
                    group.count, group.pending = 0, count
                groups.append(group)
        lower, upper = bounds(vertices)
        return PreviewModel(groups=groups, vertices=vertices, bounds_min=lower, bounds_max=upper,
                            uv_set_count=2 if 2 in self._uv_sets else 1)
