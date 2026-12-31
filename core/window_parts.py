
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import re
import xml.etree.ElementTree as ET
from collections import Counter

_NS = "http://www.collada.org/2005/11/COLLADASchema"
_PRIMITIVES = ("triangles", "polylist", "polygons")
PANE_LIFT = 0.001
_TOKEN = re.compile(
    r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|[{}\[\]:=]|[^\s,{}\[\]:="/]+', re.S
)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _direct(element, name: str) -> list:
    return [child for child in element if _local(child.tag) == name]


def _deep(element, name: str) -> list:
    return [child for child in element.iter() if _local(child.tag) == name]


def _digest(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:12]


def parse_sjson(text: str):
    tokens = [t for t in _TOKEN.findall(text) if not t.startswith(("//", "/*"))]
    position = 0

    def value():
        nonlocal position
        token = tokens[position]
        position += 1
        if token == "{":
            result = {}
            while tokens[position] != "}":
                key = value()
                if tokens[position] in (":", "="):
                    position += 1
                result[key] = value()
            position += 1
            return result
        if token == "[":
            result = []
            while tokens[position] != "]":
                result.append(value())
            position += 1
            return result
        try:
            return json.loads(token)
        except ValueError:
            return token.strip('"')

    return value()


def _row_mesh(row) -> str:
    return row[0].casefold() if isinstance(row, list) and row and isinstance(row[0], str) else ""


def find_glass_parts(vfs, carid: str, meshes: set[str], prefixes=None) -> dict[str, tuple[dict, set]]:
    meshes = {mesh.casefold() for mesh in meshes}
    found: dict[str, tuple[dict, set]] = {}
    for prefix in prefixes or (f"vehicles/{carid}/", "vehicles/common/"):
        for path in vfs.files(prefix, ".jbeam"):
            text = vfs.read(path).decode("utf-8-sig", errors="replace")
            lowered = text.casefold()
            if not any(f'"{mesh}"' in lowered for mesh in meshes):
                continue
            try:
                parts = parse_sjson(text)
            except (IndexError, TypeError) as exc:
                print(f"[WARNING] find_glass_parts: could not parse {path!r}: {exc}")
                continue
            for part_name, part in parts.items() if isinstance(parts, dict) else ():
                rows = part.get("flexbodies") if isinstance(part, dict) else None
                if not isinstance(rows, list):
                    continue
                present = {_row_mesh(row) for row in rows} & meshes
                if present:
                    found.setdefault(part_name, (part, present))
    return found


_CONTROLLER_NAME = "bssWindowPanes"
_WINDOW_CONTROLLER = """-- Written by BeamSkin Studio: hides window artwork whose window is not on this vehicle, and the
-- windows that have artwork in their place.
local M = {}
M.type = "auxiliary"

local command
local timer = 0

local function hide()
  if command then obj:queueGameEngineLua(command) end
end

local function place(window, f)
  local p, r = type(f.pos) == "table" and f.pos or {}, type(f.rot) == "table" and f.rot or {}
  local function n(value) return math.floor((tonumber(value) or 0) * 1000 + 0.5) end
  return string.format("%s|%d|%d|%d|%d|%d|%d", window:lower(), n(p.x), n(p.y), n(p.z), n(r.x), n(r.y), n(r.z))
end

local function init()
  local windows, panes, calls = {}, {}, {}
  for _, f in pairs(v.data.flexbodies or {}) do
    if type(f.mesh) == "string" then
      local name = f.originalMesh or f.mesh
      if type(f.bssCovers) == "string" and f.bssCovers ~= "" then
        local at = place(f.bssCovers, f)
        local same = panes[name .. "|" .. at] or {at = at}
        panes[name .. "|" .. at] = same
        table.insert(same, f)
      else
        local at = place(name, f)
        windows[at] = windows[at] or {parts = {}, meshes = {}}
        windows[at].parts[f.partOrigin or ""] = true
        table.insert(windows[at].meshes, f.mesh)
      end
    end
  end
  local function off(mesh) table.insert(calls, string.format("o:setMeshAlpha(0,%q,false)", mesh)) end
  for _, same in pairs(panes) do
    local window = windows[same.at]
    local shown = window and same[1]
    for _, f in ipairs(same) do
      if window and window.parts[f.bssPart] then shown = f break end
    end
    for _, f in ipairs(same) do
      if f ~= shown then off(f.mesh) end
    end
    if shown and shown.bssWhole then
      for _, mesh in ipairs(window.meshes) do off(mesh) end
    end
  end
  command = #calls > 0 and string.format("local o=getObjectByID(%d) if o then %s end", obj:getId(), table.concat(calls, " ")) or nil
  timer = 0
  hide()
end

local function updateGFX(dt)
  if not command then return end
  timer = timer + dt
  if timer > 0.5 then
    timer = 0
    hide()
  end
end

M.init = init
M.reset = hide
M.updateGFX = updateGFX

return M
"""


def _pane_rows(part_name: str, part: dict, places: list[dict], panes: dict[str, tuple],
               whole: set[str]) -> list:
    from core.model_preview.jbeam_reader import _row_options, _section_rows
    from core.window_places import careful

    result = []
    for from_slots in places or [{}]:
        for row in _section_rows(part["flexbodies"])[1:]:
            options = {
                key: careful(value) for key, value in {**from_slots, **_row_options(row)}.items()
                if value != "" and key != "materialOverride"
            }
            for pane in panes.get(_row_mesh(row), ()):
                own = {**options, "bssCovers": row[0], "bssPart": part_name}
                if pane in whole:
                    own["bssWhole"] = True
                if "deformMaterialBase" in own:
                    own["deformMaterialBase"] = pane
                new = [pane, row[1] if len(row) > 1 else [], [], own]
                if new not in result:
                    result.append(new)
    return result


class _Dae:
    def __init__(self, data: bytes):
        self.root = ET.fromstring(data)
        self.parents = {c: p for p in self.root.iter() for c in p}
        self.nodes = _deep(self.root, "node")
        self.geometries = {g.get("id"): g for g in _deep(self.root, "geometry")}
        self.materials = {m.get("id"): m.get("name") or m.get("id")
                          for m in _deep(self.root, "material")}


def _compiled_dae(data: bytes, mesh: str) -> bytes:
    import numpy as np

    from core.model_preview.cdae_geometry import _AXIS_FIX, CompiledShape, Unusual, parse_cdae

    try:
        model = CompiledShape(data).model(nodes={mesh})
    except Unusual:
        model = parse_cdae(data)
    groups = [g for g in model.groups if g.node == mesh and g.count] if model else []
    if not groups:
        raise ValueError(f"Window '{mesh}' has no surface in its compiled model.")

    def text(values, digits) -> str:
        return " ".join(f"{v:.{digits}g}" for v in np.asarray(values, dtype=np.float64).reshape(-1))

    def add(parent, tag, content=None, **attrs):
        element = ET.SubElement(parent, tag, {k: str(v) for k, v in attrs.items()})
        element.text = content
        return element

    root = ET.Element("COLLADA", xmlns=_NS, version="1.4.1")
    asset = add(root, "asset")
    add(asset, "unit", name="meter", meter=1)
    add(asset, "up_axis", "Z_UP")
    materials, geometries = add(root, "library_materials"), add(root, "library_geometries")
    scene = add(add(root, "library_visual_scenes"), "visual_scene", id="Scene")

    first = groups[0]
    turn = np.array(first.node_rotation or np.eye(3), dtype=np.float64).reshape(3, 3)
    turn = _AXIS_FIX.T @ turn @ _AXIS_FIX
    place = np.array(first.node_offset) @ _AXIS_FIX
    above = np.array(first.parent_offset) @ _AXIS_FIX
    if above.any():
        scene = add(scene, "node", id="parent", name="parent", type="NODE")
        add(scene, "translate", text(above, 9))
    matrix = np.eye(4)
    matrix[:3, :3], matrix[:3, 3] = turn, place - above
    node = add(scene, "node", id=mesh, name=mesh, type="NODE")
    add(node, "matrix", text(matrix, 9))

    for number, material in enumerate(dict.fromkeys(g.material for g in groups)):
        rows = np.concatenate([model.vertices[g.first:g.first + g.count] for g in groups
                               if g.material == material]).astype(np.float64)
        corners = len(rows)
        points, at = np.unique(((rows[:, :3] @ _AXIS_FIX - place) @ turn).astype(np.float32),
                               axis=0, return_inverse=True)
        geometry = add(geometries, "geometry", id=f"mesh{number}")
        shape = add(geometry, "mesh")
        sources = [("position", points, "XYZ"),
                   ("normal", rows[:, 3:6] @ _AXIS_FIX @ turn, "XYZ"),
                   ("uv0", rows[:, 8:10], "ST")]
        if max(g.uv_sets for g in groups) > 1:
            sources.append(("uv1", rows[:, 10:12], "ST"))
        for name, values, names in sources:
            source = add(shape, "source", id=f"mesh{number}-{name}")
            add(source, "float_array", text(values, 8), id=f"mesh{number}-{name}-array",
                count=values.size)
            accessor = add(add(source, "technique_common"), "accessor", count=len(values),
                           source=f"#mesh{number}-{name}-array", stride=len(names))
            for letter in names:
                add(accessor, "param", name=letter, type="float")
        vertices = add(shape, "vertices", id=f"mesh{number}-vertices")
        add(vertices, "input", semantic="POSITION", source=f"#mesh{number}-position")
        surface = add(shape, "triangles", material=material, count=corners // 3)
        add(surface, "input", semantic="VERTEX", source=f"#mesh{number}-vertices", offset=0)
        add(surface, "input", semantic="NORMAL", source=f"#mesh{number}-normal", offset=1)
        for uv_set in range(len(sources) - 2):
            add(surface, "input", semantic="TEXCOORD", source=f"#mesh{number}-uv{uv_set}",
                offset=1, set=uv_set)
        index = np.stack([at.reshape(-1), np.arange(corners)], axis=1).reshape(-1)
        add(surface, "p", " ".join(map(str, index.tolist())))
        add(materials, "material", id=material, name=material)
        common = add(add(add(node, "instance_geometry", url=f"#mesh{number}"), "bind_material"),
                     "technique_common")
        add(common, "instance_material", symbol=material, target=f"#{material}")
    return ET.tostring(root)


def _open_shape(vfs, target: dict, opened: dict) -> tuple[_Dae, dict]:
    from core.model_preview.cdae_geometry import is_compiled_shape

    path = target["dae_path"]
    if not is_compiled_shape(path):
        if path not in opened:
            opened[path] = _Dae(vfs.read(path))
        return opened[path], target
    if path not in opened:
        opened[path] = vfs.read(path)
    dae = _Dae(_compiled_dae(opened[path], target["node_name"]))
    index = next(i for i, node in enumerate(dae.nodes) if node.get("id") == target["node_name"])
    return dae, {**target, "node_index": index}


def _inward_copy(geometry, distance: float, symbols: set) -> bool:
    mesh = _direct(geometry, "mesh")[0]
    sources = {s.get("id"): s for s in _direct(mesh, "source")}

    def array(source_input):
        return _deep(sources[source_input.get("source").lstrip("#")], "float_array")[0]

    kept = []
    for primitive in list(mesh):
        kind = _local(primitive.tag)
        if kind not in _PRIMITIVES:
            continue
        if primitive.get("material") in symbols:
            kept.append(primitive)
        else:
            mesh.remove(primitive)
    if not kept:
        return False

    normal_arrays = {}
    vertices = _direct(mesh, "vertices")
    for owner in [*vertices, *kept]:
        for item in _direct(owner, "input"):
            if item.get("semantic") == "NORMAL":
                normal_arrays[item.get("source")] = array(item)
    if not normal_arrays:
        raise ValueError("The glass mesh has no normals, so it cannot be copied.")
    for normals in normal_arrays.values():
        normals.text = " ".join(format(-float(v), ".8g") for v in normals.text.split())

    for primitive in kept:
        inputs = _direct(primitive, "input")
        step = max(int(i.get("offset", "0")) for i in inputs) + 1
        kind = _local(primitive.tag)
        counts = None
        if kind == "polylist":
            counts = [int(v) for v in (_direct(primitive, "vcount")[0].text or "").split()]
        pieces = _direct(primitive, "p")
        for element in pieces:
            values = [int(v) for v in (element.text or "").split()]
            tuples = [values[i:i + step] for i in range(0, len(values), step)]
            if kind == "triangles":
                sizes = [3] * (len(tuples) // 3)
            elif kind == "polylist":
                sizes = counts
            else:
                sizes = [len(tuples)]
            out, at = [], 0
            for size in sizes:
                out.extend(reversed(tuples[at:at + size]))
                at += size
            element.text = " ".join(str(v) for t in out for v in t)

    position_input = next(
        i for i in _direct(vertices[0], "input") if i.get("semantic") == "POSITION"
    )
    positions_array = array(position_input)
    positions = [float(v) for v in positions_array.text.split()]
    sums: dict[int, list] = {}
    for primitive in kept:
        inputs = _direct(primitive, "input")
        by_name = {i.get("semantic"): i for i in inputs}
        if "NORMAL" not in by_name:
            continue
        normals = [float(v) for v in array(by_name["NORMAL"]).text.split()]
        step = max(int(i.get("offset", "0")) for i in inputs) + 1
        vertex_at = int(by_name["VERTEX"].get("offset", "0"))
        normal_at = int(by_name["NORMAL"].get("offset", "0"))
        for element in _direct(primitive, "p"):
            indices = [int(v) for v in (element.text or "").split()]
            for start in range(0, len(indices), step):
                total = sums.setdefault(indices[start + vertex_at], [0.0, 0.0, 0.0])
                normal = indices[start + normal_at]
                for axis in range(3):
                    total[axis] += normals[normal * 3 + axis]
    for vertex, total in sums.items():
        length = math.sqrt(sum(c * c for c in total)) or 1.0
        for axis in range(3):
            positions[vertex * 3 + axis] += total[axis] / length * distance
    positions_array.text = " ".join(f"{v:.6f}" for v in positions)
    return True


def _outward_copy(geometry, distance: float, symbols: set, whole: bool = False) -> bool:
    mesh = _direct(geometry, "mesh")[0]
    sources = {s.get("id"): s for s in _direct(mesh, "source")}

    def array(source_input):
        return _deep(sources[source_input.get("source").lstrip("#")], "float_array")[0]

    kept = []
    for primitive in list(mesh):
        if _local(primitive.tag) not in _PRIMITIVES:
            continue
        if primitive.get("material") in symbols:
            kept.append(primitive)
        elif not whole:
            mesh.remove(primitive)
    if not kept:
        return False

    vertices = _direct(mesh, "vertices")
    position_input = next(
        i for i in _direct(vertices[0], "input") if i.get("semantic") == "POSITION"
    )
    positions_array = array(position_input)
    positions = [float(v) for v in positions_array.text.split()]
    sums: dict[int, list] = {}
    for primitive in kept:
        inputs = _direct(primitive, "input")
        by_name = {i.get("semantic"): i for i in inputs}
        if "NORMAL" not in by_name:
            continue
        normals = [float(v) for v in array(by_name["NORMAL"]).text.split()]
        step = max(int(i.get("offset", "0")) for i in inputs) + 1
        vertex_at = int(by_name["VERTEX"].get("offset", "0"))
        normal_at = int(by_name["NORMAL"].get("offset", "0"))
        for element in _direct(primitive, "p"):
            indices = [int(v) for v in (element.text or "").split()]
            for start in range(0, len(indices), step):
                total = sums.setdefault(indices[start + vertex_at], [0.0, 0.0, 0.0])
                normal = indices[start + normal_at]
                for axis in range(3):
                    total[axis] += normals[normal * 3 + axis]
    for vertex, total in sums.items():
        length = math.sqrt(sum(c * c for c in total)) or 1.0
        for axis in range(3):
            positions[vertex * 3 + axis] += total[axis] / length * distance
    positions_array.text = " ".join(f"{v:.6f}" for v in positions)
    return True


def _chain_scale(chain) -> float:
    volume = 1.0
    for node in chain:
        for child in node:
            kind = _local(child.tag)
            if kind not in ("matrix", "scale"):
                continue
            v = [float(x) for x in (child.text or "").split()]
            if kind == "scale":
                volume *= v[0] * v[1] * v[2]
            else:
                volume *= (v[0] * (v[5] * v[10] - v[6] * v[9])
                           - v[1] * (v[4] * v[10] - v[6] * v[8])
                           + v[2] * (v[4] * v[9] - v[5] * v[8]))
    return abs(volume) ** (1 / 3) or 1.0


def write_pane_dae(
    dae: _Dae, target: dict, name: str, path: str, inside_name: str | None = None,
    whole: bool = False,
) -> bool:
    ns = dae.root.tag[: -len("COLLADA")]
    node = dae.nodes[target["node_index"]]
    chain = [node]
    while _local(dae.parents[chain[0]].tag) == "node":
        chain.insert(0, dae.parents[chain[0]])

    def add(parent, tag, **attrs):
        return ET.SubElement(parent, ns + tag, attrs)

    root = ET.Element(ns + "COLLADA", version=dae.root.get("version", "1.4.1"))
    root.extend(copy.deepcopy(_direct(dae.root, "asset")))
    effects = add(root, "library_effects")
    materials = add(root, "library_materials")
    library = add(root, "library_geometries")
    parent = add(add(root, "library_visual_scenes"), "visual_scene", id="Scene")
    scene = parent
    made: set[str] = set()

    def material(material_id: str, material_name: str) -> None:
        if material_id in made:
            return
        made.add(material_id)
        effect = add(effects, "effect", id=f"{material_id}-effect")
        add(add(add(effect, "profile_COMMON"), "technique", sid="common"), "lambert")
        element = add(materials, "material", id=material_id, name=material_name)
        add(element, "instance_effect", url=f"#{material_id}-effect")

    for depth, original in enumerate(chain):
        node_name = name if original is node else f"{name}_p{depth}"
        parent = add(parent, "node", id=node_name, name=node_name, type="NODE")
        for child in original:
            if _local(child.tag) in ("matrix", "translate", "rotate", "scale"):
                parent.append(copy.deepcopy(child))

    units = _deep(_direct(dae.root, "asset")[0], "unit") if _direct(dae.root, "asset") else []
    meter = float(units[0].get("meter", "1")) if units else 1.0
    lift = PANE_LIFT / meter / _chain_scale(chain)
    outside_made = False
    for count, instance in enumerate(_direct(node, "instance_geometry")):
        symbols = {
            b.get("symbol") for b in _deep(instance, "instance_material")
            if (b.get("target") or "").lstrip("#") == target["material_id"]
        }
        if not symbols and not whole:
            continue
        geometry = copy.deepcopy(dae.geometries[instance.get("url").lstrip("#")])
        geometry.set("id", f"{name}-mesh{count}")
        is_glass = bool(symbols) and _outward_copy(geometry, lift, symbols, whole)
        if not is_glass and not whole:
            continue
        library.append(geometry)
        new_instance = add(parent, "instance_geometry", url=f"#{name}-mesh{count}")
        common = add(add(new_instance, "bind_material"), "technique_common")
        if is_glass:
            material(f"{name}-material", name)
            for symbol in sorted(symbols):
                add(common, "instance_material", symbol=symbol, target=f"#{name}-material")
        used = {p.get("material") for p in _direct(geometry, "mesh")[0] if _local(p.tag) in _PRIMITIVES}
        for other in _deep(instance, "instance_material") if whole else ():
            if other.get("symbol") in used - symbols:
                original_id = (other.get("target") or "").lstrip("#")
                material(original_id, dae.materials.get(original_id) or original_id)
                add(common, "instance_material", symbol=other.get("symbol"), target=f"#{original_id}")
        outside_made |= is_glass
    if not outside_made:
        raise ValueError(f"Window '{target['node_name']}' has no glass surface to copy.")

    inside_made = False
    if inside_name:
        inner = scene
        for depth, original in enumerate(chain):
            node_name = inside_name if original is node else f"{inside_name}_p{depth}"
            inner = add(inner, "node", id=node_name, name=node_name, type="NODE")
            for child in original:
                if _local(child.tag) in ("matrix", "translate", "rotate", "scale"):
                    inner.append(copy.deepcopy(child))
        for count, instance in enumerate(_direct(node, "instance_geometry")):
            symbols = {
                b.get("symbol") for b in _deep(instance, "instance_material")
                if (b.get("target") or "").lstrip("#") == target["material_id"]
            }
            if not symbols:
                continue
            geometry = copy.deepcopy(dae.geometries[instance.get("url").lstrip("#")])
            geometry.set("id", f"{inside_name}-mesh{count}")
            if not _inward_copy(geometry, lift, symbols):
                continue
            library.append(geometry)
            new_instance = add(inner, "instance_geometry", url=f"#{inside_name}-mesh{count}")
            common = add(add(new_instance, "bind_material"), "technique_common")
            for symbol in sorted(symbols):
                add(common, "instance_material", symbol=symbol,
                    target=f"#{inside_name}-material")
            inside_made = True
        if inside_made:
            material(f"{inside_name}-material", inside_name)

    add(add(root, "scene"), "instance_visual_scene", url="#Scene")
    if ns:
        ET.register_namespace("", _NS)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
    return inside_made


class WindowArtwork:

    def __init__(self, carid: str, mod_name: str, folder: str):
        self.carid, self.mod_name, self.folder = carid, mod_name, folder
        self.panes: dict[str, dict] = {}
        self.rows: list = []

    def materials_for(self, skin: str) -> dict[str, dict]:
        result = {}
        for pane in self.panes.values():
            own = self._own(pane["material"], skin)
            result[pane["material"]] = {own: pane["definition"], **{
                f"{own}.{look}": definition for look, definition in pane["looks"].items()}}
            if pane.get("inside_material"):
                result[pane["inside_material"]] = {
                    self._own(pane["inside_material"], skin): pane["inside_definition"]}
        return result

    @staticmethod
    def _own(material: str, skin: str) -> str:
        return f"{material}_{_digest(skin)}"

    def part_for(self, keys, skin: str) -> str:
        keys = sorted(keys)
        name = f"bss_window_{_digest(self.mod_name, self.carid, skin, *keys)}"
        wanted = {self.panes[key].get(kind) for key in keys for kind in ("material", "inside_material")}
        rows = []
        for mesh, groups, stiff, options in (row for row in self.rows if row[0] in wanted):
            own = self._own(mesh, skin)
            options = {**options, "materialOverride": [[mesh, own]]}
            if "deformMaterialBase" in options:
                options["deformMaterialBase"] = own
            rows.append([mesh, groups, stiff, options])
        part = {
            "information": {"name": ARTWORK_LABEL, "authors": "BeamSkin Studio", "value": 0},
            "slotType": name,
            "flexbodies": [["mesh", "[group]:", "nonFlexMaterials"], *rows],
        }
        with open(os.path.join(self.folder, f"{name}.jbeam"), "w", encoding="utf-8") as handle:
            json.dump({name: part}, handle, indent=2, ensure_ascii=False)
        return name


ARTWORK_LABEL = "Window Artwork (BeamSkin)"


def _looks(vfs, carid: str, materials: set[str]) -> dict[str, dict]:
    from core.model_preview.skin_template import parse_json_lenient

    names = {name.casefold(): name for name in materials}
    entry = re.compile(r"(.+?)\.(skin_\w+\..+)", re.S)
    found: dict[str, dict] = {name: {} for name in materials}
    for prefix in (f"vehicles/{carid}/", "vehicles/common/"):
        for path in vfs.files(prefix, "materials.json"):
            text = vfs.read(path).decode("utf-8-sig", errors="replace")
            if ".skin_" not in text or not any(name in text.casefold() for name in names):
                continue
            try:
                data = parse_json_lenient(text)
            except ValueError as exc:
                print(f"[WARNING] _looks: {path!r}: {exc}")
                continue
            for name, definition in data.items() if isinstance(data, dict) else ():
                match = entry.fullmatch(str(name))
                if match and match[1].casefold() in names and isinstance(definition, dict) \
                        and definition.get("Stages"):
                    found[names[match[1].casefold()]].setdefault(match[2], definition)
    return found


def create_window_parts(
    carid: str, targets: dict[str, dict], mod_name: str, output_root: str,
    inside_keys: set[str] | None = None,
) -> WindowArtwork:
    inside_keys = inside_keys or set()
    from core.file_ops import _create_vehicle_vfs, _load_glass_materials
    from core.window_places import part_places

    windows, others = _load_glass_materials(carid)
    sources = {**others, **windows}
    folder = os.path.join(output_root, "vehicles", carid)
    os.makedirs(folder, exist_ok=True)
    artwork = WindowArtwork(carid, mod_name, folder)
    vfs = _create_vehicle_vfs(carid)
    try:
        meshes = {target["node_name"] for target in targets.values()}
        glass_parts = find_glass_parts(vfs, carid, meshes)
        in_parts = set().union(*(present for _, present in glass_parts.values()))
        places = part_places(vfs, carid, glass_parts)
        looks = _looks(vfs, carid, {target["source_material"] for target in targets.values()})
        in_mesh = Counter((target["dae_path"], target["node_index"]) for target in targets.values())
        opened: dict = {}
        by_mesh: dict[str, list[str]] = {}
        whole_panes: set[str] = set()
        for key, target in sorted(targets.items()):
            mesh = target["node_name"]
            if mesh.casefold() not in in_parts:
                raise ValueError(
                    f"Window '{mesh}' is not part of a selectable glass part of "
                    f"'{carid}', so artwork cannot be limited to it."
                )
            swapped = target["swapped"][0] if len(target["swapped"]) == 1 else ""
            source = sources.get(swapped) or sources.get(target["source_material"])
            if not isinstance(source, dict):
                raise FileNotFoundError(
                    f"Source glass material '{target['source_material']}' is no longer available."
                )
            name = f"bss_window_{_digest(mod_name, key)}"
            dae, found = _open_shape(vfs, target, opened)
            inside_name = f"{name}_in" if key in inside_keys else None
            whole = in_mesh[target["dae_path"], target["node_index"]] == 1
            inside_made = write_pane_dae(
                dae, found, name,
                os.path.join(folder, f"{name}.dae"), inside_name, whole,
            )
            if inside_name and not inside_made:
                raise ValueError(
                    f"Could not build an inside pane for window '{mesh}' of '{carid}'."
                )
            definition = copy.deepcopy(source)
            definition.pop("persistentId", None)
            definition["name"] = definition["mapTo"] = name

            def clear_glass(pane_name: str) -> dict:
                from PIL import Image

                clear = f"{pane_name}_clear.data.png"
                Image.new("L", (16, 16), 0).save(os.path.join(folder, clear))
                stage = copy.deepcopy((definition.get("Stages") or [{}])[0])
                stage["opacityMap"] = f"vehicles/{carid}/{clear}"
                result = {**copy.deepcopy(definition), "name": pane_name, "mapTo": pane_name,
                          "Stages": [stage, {}, {}, {}], "activeLayers": 1,
                          "translucent": True, "castShadows": False}
                result.pop("doubleSided", None)
                return result

            if whole:
                whole_panes.add(name)
            materials_out = {name: definition if whole else clear_glass(name)}
            pane = {"material": name, "definition": materials_out[name],
                    "looks": looks[target["source_material"]] if whole and not swapped else {}}
            if inside_name:
                materials_out[inside_name] = clear_glass(inside_name)
                pane["inside_material"] = inside_name
                pane["inside_definition"] = materials_out[inside_name]
            with open(
                os.path.join(folder, f"{name}.materials.json"), "w", encoding="utf-8"
            ) as handle:
                json.dump(materials_out, handle, indent=2, ensure_ascii=False)
            artwork.panes[key] = pane
            by_mesh.setdefault(mesh.casefold(), []).extend(filter(None, (name, inside_name)))
    finally:
        vfs.close()

    controllers = os.path.join(folder, "lua", "controller")
    os.makedirs(controllers, exist_ok=True)
    with open(os.path.join(controllers, f"{_CONTROLLER_NAME}.lua"), "w", encoding="utf-8") as handle:
        handle.write(_WINDOW_CONTROLLER)

    usable = set().union(*(glass_parts[name][1] for name in glass_parts if places[name]))
    for part_name, (part, present) in sorted(glass_parts.items()):
        if places[part_name] or present - usable:
            artwork.rows += _pane_rows(part_name, part, places[part_name], by_mesh, whole_panes)
    print(f"[INFO] Window artwork for {carid!r}: {len(artwork.panes)} windows, "
          f"{len(glass_parts)} parts, {len(artwork.rows)} panes")
    return artwork


def add_window_slot(skin_folder: str, part: str) -> int:
    rows = [["name", "allowTypes", "denyTypes", "default", "description"],
            [part, [part], [], part, ARTWORK_LABEL]]
    controller = [["fileName", "name"],
                  [_CONTROLLER_NAME, f"{_CONTROLLER_NAME}_{_digest(part)}"]]
    changed = 0
    for root_dir, _, files in os.walk(skin_folder):
        for file in files:
            if not file.endswith(".jbeam"):
                continue
            path = os.path.join(root_dir, file)
            with open(path, "r", encoding="utf-8") as handle:
                content = handle.read()
            match = re.search(r'"slotType"\s*:\s*"paint_design"', content)
            if not match and re.search(r'"(?:globalSkin|skinName)"\s*:', content):
                match = re.search(r'"slotType"\s*:\s*(?:"[^"]+"|\[[^\]]*\])', content)
            if not match:
                continue
            if '"slots2"' not in content:
                text = '"slots2": ' + json.dumps(rows) + ",\n    "
                if '"controller"' not in content:
                    text += '"controller": ' + json.dumps(controller) + ",\n    "
                content = content[: match.start()] + text + content[match.start():]
            else:
                data = parse_sjson(content)
                for body in data.values():
                    if isinstance(body, dict) and (body.get("slotType") == "paint_design"
                                                   or body.get("globalSkin") or body.get("skinName")):
                        body.setdefault("controller", controller)
                        existing = body.get("slots2")
                        if not isinstance(existing, list) or not existing:
                            body["slots2"] = rows
                        else:
                            known = {r[0] for r in existing[1:] if isinstance(r, list) and r}
                            existing.extend(r for r in rows[1:] if r[0] not in known)
                content = json.dumps(data, indent=2, ensure_ascii=False)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(content)
            changed += 1
    return changed
