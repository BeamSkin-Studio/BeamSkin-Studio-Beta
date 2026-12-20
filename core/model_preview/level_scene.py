from __future__ import annotations

import glob
import io
import json
import math
import os
import posixpath
import re
import threading
import zipfile
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .jbeam_reader import decode_bytes, parse_loose_json

_TO_BNG = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], dtype=np.float64)


@dataclass(frozen=True)
class HideRule:
    group: str
    axis: int
    above: bool
    limit: float


@dataclass(frozen=True)
class LevelSetup:
    vehicle_yaw: float
    hide_rules: tuple = ()


SETUPS = {
    "garage_v2": LevelSetup(
        vehicle_yaw=math.pi,
        hide_rules=(
            HideRule("hide_from_camera", 2, True, 108.1),
            HideRule("hide_from_camera_pillars_west", 0, True, 10.0),
            HideRule("hide_from_camera_pillars_east", 0, False, -10.0),
        ),
    ),
}


def setup_for(level: str) -> Optional[LevelSetup]:
    return SETUPS.get(level)


@dataclass
class LevelFrame:
    spawn_x: float
    spawn_y: float
    ground_z: float
    yaw: float = 0.0

    def world_to_preview(self, p) -> np.ndarray:
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        x, y, z = float(p[0]) - self.spawn_x, float(p[1]) - self.spawn_y, float(p[2]) - self.ground_z
        lx, ly = c * x + s * y, -s * x + c * y
        return np.array([lx, z, -ly])

    def dir_to_preview(self, d) -> np.ndarray:
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        x, y, z = (float(v) for v in d[:3])
        lx, ly = c * x + s * y, -s * x + c * y
        return np.array([lx, z, -ly])

    def preview_to_world(self, p, floor_y: float = 0.0) -> np.ndarray:
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        lx, ly, z = float(p[0]), -float(p[2]), float(p[1]) - floor_y
        return np.array([c * lx - s * ly + self.spawn_x, s * lx + c * ly + self.spawn_y, z + self.ground_z])


def hidden_groups(setup: Optional[LevelSetup], cam_world) -> set:
    if setup is None:
        return set()
    out = set()
    for rule in setup.hide_rules:
        v = float(cam_world[rule.axis])
        if (v > rule.limit) if rule.above else (v < rule.limit):
            out.add(rule.group)
    return out


_LOCK = threading.Lock()
_ASSET_INDEX: dict = {}
_ASSET_MATERIALS: dict = {}


def _asset_zips(content: str) -> list:
    out = sorted(glob.glob(os.path.join(content, "assets", "**", "*.zip"), recursive=True))
    for extra in ("art_shapes.zip",):
        p = os.path.join(content, extra)
        if os.path.isfile(p):
            out.append(p)
    return out


def _asset_index(content: str) -> dict:
    with _LOCK:
        if content in _ASSET_INDEX:
            return _ASSET_INDEX[content]
    index: dict = {}
    for path in _asset_zips(content):
        try:
            with zipfile.ZipFile(path) as z:
                for n in z.namelist():
                    index.setdefault(n.lower(), (path, n))
        except (OSError, zipfile.BadZipFile) as e:
            print(f"[WARNING] model preview level: cannot read {path}: {type(e).__name__}: {e}")
    with _LOCK:
        _ASSET_INDEX[content] = index
    return index


class GameFS:

    def __init__(self, level_zip: str, content: str):
        self._open: dict = {}
        self._index: dict = {}
        with zipfile.ZipFile(level_zip) as z:
            for n in z.namelist():
                self._index[n.lower()] = (level_zip, n)
        self._assets = _asset_index(content) if content else {}

    def close(self):
        for z in self._open.values():
            try:
                z.close()
            except Exception:
                pass
        self._open = {}

    def _zip(self, path: str) -> zipfile.ZipFile:
        z = self._open.get(path)
        if z is None:
            z = self._open[path] = zipfile.ZipFile(path)
        return z

    def _raw(self, key: str):
        return self._index.get(key) or self._assets.get(key)

    def _find(self, vpath: str, depth: int = 0):
        key = vpath.replace("\\", "/").lstrip("/").lower()
        hit = self._raw(key)
        if hit is not None:
            return hit
        link = self._raw(key + ".link")
        if link is None or depth > 4:
            return None
        try:
            target = json.loads(decode_bytes(self._zip(link[0]).read(link[1]))).get("path")
        except Exception:
            return None
        if not isinstance(target, str) or not target:
            return None
        target = target.lstrip("/")
        stem, ext = posixpath.splitext(target)
        for cand in [target] + [stem + e for e in (".dds", ".png", ".jpg") if e != ext.lower()]:
            found = self._find(cand, depth + 1)
            if found is not None:
                return found
        return None

    def exists(self, vpath: str) -> bool:
        return self._find(vpath) is not None

    def read(self, vpath: str) -> bytes:
        hit = self._find(vpath)
        if hit is None:
            raise FileNotFoundError(vpath)
        return self._zip(hit[0]).read(hit[1])

    def names(self):
        return [n for _p, n in self._index.values()]


def _materials_in(z: zipfile.ZipFile, names, out: dict) -> None:
    for n in names:
        if not n.lower().endswith("materials.json"):
            continue
        try:
            data = parse_loose_json(decode_bytes(z.read(n)))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        for key, entry in data.items():
            cls = entry.get("class") if isinstance(entry, dict) else None
            if not isinstance(entry, dict) or (cls is not None and str(cls).casefold() != "material"):
                continue
            for name in {key, entry.get("name"), entry.get("mapTo")}:
                if isinstance(name, str) and name:
                    out.setdefault(name.casefold(), (entry, posixpath.dirname(n)))


def _asset_materials(content: str) -> dict:
    with _LOCK:
        if content in _ASSET_MATERIALS:
            return _ASSET_MATERIALS[content]
    out: dict = {}
    for path in _asset_zips(content):
        try:
            with zipfile.ZipFile(path) as z:
                _materials_in(z, z.namelist(), out)
        except (OSError, zipfile.BadZipFile):
            continue
    with _LOCK:
        _ASSET_MATERIALS[content] = out
    return out


_PREFAB_TOKEN = re.compile(
    r'new\s+(\w+)\s*\(([^)]*)\)\s*\{'
    r'|(\w+)(?:\[(\d+)\])?\s*=\s*"((?:[^"\\]|\\.)*)"\s*;'
    r'|\}\s*;')


def parse_prefab(text: str) -> list:
    root = {"class": "root", "children": []}
    stack = [root]
    for m in _PREFAB_TOKEN.finditer(text):
        if m.group(1):
            obj = {"class": m.group(1), "name": m.group(2).strip().strip('"'), "children": []}
            stack[-1]["children"].append(obj)
            stack.append(obj)
        elif m.group(3):
            if len(stack) > 1:
                stack[-1][m.group(3) + (f"[{m.group(4)}]" if m.group(4) else "")] = m.group(5)
        elif len(stack) > 1:
            stack.pop()
    return root["children"]


def _floats(value, n: int, default):
    if isinstance(value, list):
        vals = value
    elif isinstance(value, str):
        vals = value.split()
    else:
        return list(default)
    try:
        out = [float(v) for v in vals[:n]]
    except (TypeError, ValueError):
        return list(default)
    return out if len(out) == n else list(default)


def _rotation(obj: dict) -> np.ndarray:
    m = obj.get("rotationMatrix")
    vals = _floats(m, 9, ()) if m is not None else []
    if len(vals) == 9:
        return np.array(vals, dtype=np.float64).reshape(3, 3).T
    r = obj.get("rotation")
    if r is not None:
        ax = _floats(r, 4, (1.0, 0.0, 0.0, 0.0))
        axis = np.array(ax[:3], dtype=np.float64)
        n = np.linalg.norm(axis)
        if n > 1e-9 and abs(ax[3]) > 1e-9:
            x, y, z = axis / n
            a = math.radians(ax[3])
            c, s, t = math.cos(a), math.sin(a), 1.0 - math.cos(a)
            return np.array([[t * x * x + c, t * x * y - s * z, t * x * z + s * y],
                             [t * x * y + s * z, t * y * y + c, t * y * z - s * x],
                             [t * x * z - s * y, t * y * z + s * x, t * z * z + c]])
    return np.eye(3)


def _affine(obj: dict) -> np.ndarray:
    a = np.eye(4)
    scale = _floats(obj.get("scale"), 3, (1.0, 1.0, 1.0))
    a[:3, :3] = _rotation(obj) @ np.diag(scale)
    a[:3, 3] = _floats(obj.get("position"), 3, (0.0, 0.0, 0.0))
    return a


def _off(obj: dict) -> bool:
    for key in ("hidden",):
        if obj.get(key) in (True, 1, "1", "true", "True"):
            return True
    return any(obj.get(k) in (False, 0, "0", "false", "False") for k in ("isEnabled", "enabled"))


@dataclass
class Placed:
    shape: str
    matrix: np.ndarray
    groups: tuple
    colours: tuple = ((1.0, 1.0, 1.0, 1.0),) * 3


def _instance_colours(obj: dict) -> tuple:
    out = []
    for key in ("instanceColor", "instanceColor1", "instanceColor2"):
        v = obj.get(key)
        if isinstance(v, list) and len(v) >= 3:
            out.append(tuple(float(c) for c in (list(v) + [1.0])[:4]))
        elif isinstance(v, str) and len(v.split()) >= 3:
            vals = _floats(v, 4, ()) or _floats(v, 3, (1.0, 1.0, 1.0)) + [1.0]
            out.append(tuple(vals[:4]) if len(vals) >= 4 else (*vals[:3], 1.0))
        else:
            out.append((1.0, 1.0, 1.0, 1.0))
    return tuple(out)


def placed_statics(objs: list, fs: GameFS) -> list:
    by_name = {o.get("name"): o for o in objs if o.get("name")}

    def chain(o) -> tuple:
        names, seen, hidden = [], set(), False
        cur = o
        while cur is not None:
            if _off(cur):
                hidden = True
            parent = cur.get("__parent")
            if not parent or parent in seen:
                break
            seen.add(parent)
            names.append(parent)
            cur = by_name.get(parent)
        return hidden, tuple(names)

    out: list = []
    prefab_cache: dict = {}

    def expand(children, matrix, groups, depth):
        for child in children:
            cls = child.get("class")
            if _off(child):
                continue
            if cls in ("SimGroup", "SimSet"):
                expand(child.get("children", []), matrix, (child.get("name") or "",) + groups, depth)
            elif cls == "TSStatic" and isinstance(child.get("shapeName"), str):
                out.append(Placed(child["shapeName"], matrix @ _affine(child), groups, _instance_colours(child)))
            elif cls == "Prefab" and depth < 4:
                load_prefab(child, matrix @ _affine(child), groups, depth + 1)

    def load_prefab(obj, matrix, groups, depth):
        fname = obj.get("filename") or obj.get("fileName")
        if not isinstance(fname, str) or not fname:
            return
        if fname not in prefab_cache:
            try:
                prefab_cache[fname] = parse_prefab(decode_bytes(fs.read(fname)))
            except Exception as e:
                print(f"[WARNING] model preview level: prefab {fname}: {type(e).__name__}: {e}")
                prefab_cache[fname] = []
        expand(prefab_cache[fname], matrix, groups, depth)

    for o in objs:
        cls = o.get("class")
        if cls not in ("TSStatic", "Prefab"):
            continue
        hidden, groups = chain(o)
        if hidden:
            continue
        if cls == "TSStatic":
            if isinstance(o.get("shapeName"), str):
                out.append(Placed(o["shapeName"], _affine(o), groups, _instance_colours(o)))
        else:
            load_prefab(o, _affine(o), groups, 1)
    return out


_LOD_SUFFIX = re.compile(r"^(.*?)_?[Ll](\d+)$")
_NOT_DRAWN = ("colmesh", "collision", "los-", "los_", "bounds", "nulldetail")


def _detail_groups(model) -> list:
    best: dict = {}
    for g in model.groups:
        node = str(getattr(g, "node", "") or g.name.split(":", 1)[0])
        low = node.casefold()
        if g.count <= 0 or low.startswith(_NOT_DRAWN):
            continue
        m = _LOD_SUFFIX.match(node)
        base, size = (m.group(1).casefold(), int(m.group(2))) if m else (low, 1 << 30)
        if size > best.get(base, -1):
            best[base] = size
    out = []
    for g in model.groups:
        node = str(getattr(g, "node", "") or g.name.split(":", 1)[0])
        low = node.casefold()
        if g.count <= 0 or low.startswith(_NOT_DRAWN):
            continue
        m = _LOD_SUFFIX.match(node)
        base, size = (m.group(1).casefold(), int(m.group(2))) if m else (low, 1 << 30)
        if best.get(base) == size:
            out.append(g)
    return out


def _ground_under(blocks: list, x: float, y: float, top: float) -> Optional[float]:
    best = None
    for pos in blocks:
        tri = pos.reshape(-1, 3, 3)
        a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
        v0, v1 = b[:, :2] - a[:, :2], c[:, :2] - a[:, :2]
        v2 = np.array([x, y]) - a[:, :2]
        den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
        ok = np.abs(den) > 1e-12
        den = np.where(ok, den, 1.0)
        u = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
        v = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
        inside = ok & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1.0 + 1e-6)
        if not inside.any():
            continue
        z = a[:, 2] + u * (b[:, 2] - a[:, 2]) + v * (c[:, 2] - a[:, 2])
        z = z[inside & (z <= top)]
        if z.size:
            m = float(z.max())
            best = m if best is None else max(best, m)
    return best


@dataclass
class FullScenery:
    meshes: list
    frame: LevelFrame
    setup: Optional[LevelSetup] = None
    stats: dict = field(default_factory=dict)


def load_full_scenery(level_zip: str, content: str, level: str, objs: list, spawn: tuple,
                      decode_rgba, scene_mesh_cls) -> FullScenery:
    from .dae_geometry import parse_dae
    from . import bng_material as bngm

    setup = setup_for(level)
    fs = GameFS(level_zip, content)
    try:
        placed = placed_statics(objs, fs)
        level_mats: dict = {}
        with zipfile.ZipFile(level_zip) as z:
            _materials_in(z, [n for n in z.namelist() if n.startswith(f"levels/{level}/")], level_mats)
        asset_mats = None
        shapes: dict = {}
        decoded: dict = {}
        materials: dict = {}
        world_blocks: dict = {}
        missing = set()
        hide_names = {r.group for r in setup.hide_rules} if setup else set()

        for item in placed:
            shape_path = item.shape.lstrip("/")
            if shape_path.lower().endswith(".cdae"):
                shape_path = shape_path[:-5] + ".dae"
            if shape_path not in shapes:
                try:
                    shapes[shape_path] = parse_dae(io.BytesIO(fs.read(shape_path)), read_colors=True)
                except Exception as e:
                    print(f"[WARNING] model preview level: shape {shape_path}: {type(e).__name__}: {e}")
                    shapes[shape_path] = None
            model = shapes[shape_path]
            if model is None:
                continue
            hide = next((g for g in item.groups if g in hide_names), "")
            m3 = item.matrix[:3, :3]
            t = item.matrix[:3, 3]
            try:
                nrm_m = np.linalg.inv(m3).T
            except np.linalg.LinAlgError:
                continue
            mirrored = np.linalg.det(m3) < 0
            colour = item.colours[0]
            local = model.vertices.astype(np.float64)
            vcol = model.colors
            for group in _detail_groups(model):
                name = group.material
                mkey = (name.casefold(), colour)
                if mkey not in materials:
                    found = level_mats.get(name.casefold()) or level_mats.get(name.casefold().removesuffix("-material"))
                    if found is None:
                        if asset_mats is None:
                            asset_mats = _asset_materials(content)
                        found = asset_mats.get(name.casefold()) or asset_mats.get(
                            name.casefold().removesuffix("-material"))
                    entry = None
                    if found is not None:
                        definition, base_dir = found
                        material = bngm.parse_material(definition, base_dir, fs, name)
                        if material is not None:
                            _level_emissive(material, definition)
                            _bake_instance_colour(material, colour)
                            images, srgb = {}, {}
                            for layer in material.layers:
                                for map_type, vpath in list(layer.maps.items()):
                                    if vpath not in decoded:
                                        try:
                                            decoded[vpath] = decode_rgba(fs.read(vpath))
                                        except Exception:
                                            decoded[vpath] = None
                                    if decoded[vpath] is None:
                                        del layer.maps[map_type]
                                        continue
                                    images[vpath] = decoded[vpath]
                                    srgb[vpath] = bngm.is_srgb_texture(vpath, map_type)
                            entry = (material, images, srgb, definition)
                    else:
                        missing.add(name)
                    materials[mkey] = entry
                if materials[mkey] is None:
                    continue
                block = local[group.first:group.first + group.count].copy()
                col = (vcol[group.first:group.first + group.count].copy() if vcol is not None
                       else np.ones((group.count, 4), dtype=np.float32))
                if mirrored and block.shape[0] % 3 == 0:
                    tri = block.reshape(-1, 3, block.shape[1])
                    block = tri[:, [0, 2, 1]].reshape(-1, block.shape[1])
                    col = col.reshape(-1, 3, 4)[:, [0, 2, 1]].reshape(-1, 4)
                pos = (block[:, 0:3] @ _TO_BNG.T) @ m3.T + t
                nrm = (block[:, 3:6] @ _TO_BNG.T) @ nrm_m.T
                world_blocks.setdefault((mkey, hide), []).append((pos, nrm, block, col))

        sx, sy, sz = (float(v) for v in spawn[:3])
        floor_blocks = [p for (_k, hide), parts in world_blocks.items() if not hide for p, _n, _b, _c in parts]
        ground = _ground_under(floor_blocks, sx, sy, sz + 0.5)
        frame = LevelFrame(sx, sy, ground if ground is not None else sz, setup.vehicle_yaw if setup else 0.0)
        c, s = math.cos(frame.yaw), math.sin(frame.yaw)
        rot = np.array([[c, s, 0.0], [-s, c, 0.0], [0.0, 0.0, 1.0]])
        origin = np.array([frame.spawn_x, frame.spawn_y, frame.ground_z])

        meshes = []
        tris = 0
        for (mkey, hide), parts in world_blocks.items():
            material, images, srgb, definition = materials[mkey]
            blocks = []
            colours = []
            for pos, nrm, block, col in parts:
                colours.append(col)
                p = (pos - origin) @ rot.T
                n = nrm @ rot.T
                n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
                out = block.copy()
                out[:, 0:3] = p @ _TO_BNG
                out[:, 3:6] = n @ _TO_BNG
                blocks.append(out)
            verts = np.ascontiguousarray(np.concatenate(blocks, axis=0), dtype=np.float32)
            tris += verts.shape[0] // 3
            key = f"{mkey[0]}|{mkey[1]}"
            mesh = scene_mesh_cls(f"{level}:{material.name}" + (f" [{hide}]" if hide else ""),
                                  verts, key, definition, material, images, srgb)
            mesh.hide_group = hide
            mesh.colors = np.ascontiguousarray(
                np.clip(np.concatenate(colours, axis=0) * 255.0 + 0.5, 0, 255).astype(np.uint8))
            meshes.append(mesh)
        stats = {"objects": len(placed), "shapes": len(shapes), "materials": len(materials),
                 "meshes": len(meshes), "triangles": tris, "missing_materials": sorted(missing),
                 "ground": frame.ground_z}
        return FullScenery(meshes, frame, setup, stats)
    finally:
        fs.close()


def _level_emissive(material, definition: dict) -> None:
    stages = definition.get("Stages") or []
    for i, layer in enumerate(material.layers):
        stage = stages[i] if i < len(stages) and isinstance(stages[i], dict) else {}
        if stage.get("emissiveFactor") is None and not stage.get("emissiveMap") \
                and str(stage.get("emissive", "")).lower() in ("true", "1"):
            layer.emissive = (0.0, 0.0, 0.0)


def _bake_instance_colour(material, colour: tuple) -> None:
    from . import bng_material as bngm
    for layer in material.layers:
        if layer.flags & bngm.FLAG_INSTANCE_BASECOLOR:
            layer.base_color = tuple(c * k for c, k in zip(layer.base_color, colour[:3]))
            layer.flags &= ~bngm.FLAG_INSTANCE_BASECOLOR
        if layer.flags & bngm.FLAG_INSTANCE_EMISSIVE:
            layer.emissive = tuple(c * k for c, k in zip(layer.emissive, colour[:3]))
            layer.flags &= ~bngm.FLAG_INSTANCE_EMISSIVE
