
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import re
import xml.etree.ElementTree as ET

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


_CONTROLLER_NAME = "bssWindows"
_WINDOW_CONTROLLER = """-- Written by BeamSkin Studio: hides window artwork whose window is not on this car.
local M = {}
M.type = "auxiliary"

local command
local timer = 0

local function hide()
  if command then obj:queueGameEngineLua(command) end
end

local function init()
  local present, panes, calls = {}, {}, {}
  for _, f in pairs(v.data.flexbodies or {}) do
    if type(f.mesh) == "string" then
      if type(f.bssCovers) == "string" and f.bssCovers ~= "" then
        panes[f.mesh] = f.bssCovers:lower()
      else
        present[(f.originalMesh or f.mesh):lower()] = true
      end
    end
  end
  for mesh, window in pairs(panes) do
    if not present[window] then
      table.insert(calls, string.format("o:setMeshAlpha(0,%q,false)", mesh))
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


def _additive_flexbodies(rows: list, panes: dict[str, tuple]) -> list:
    result = []
    pending = []
    sticky_base = None
    for row in rows:
        if isinstance(row, dict):
            sticky_base = row.get("deformMaterialBase", sticky_base)
            pending.append(row)
        elif isinstance(row, list) and row and row[0] == "mesh":
            result.append(row)
        elif _row_mesh(row) in panes:
            result.extend(pending)
            pending = []
            for pane in (name for name in panes[_row_mesh(row)] if name):
                new_row = copy.deepcopy(row)
                new_row[0] = pane
                for extra in new_row[2:]:
                    if isinstance(extra, dict) and "deformMaterialBase" in extra:
                        extra["deformMaterialBase"] = pane
                if sticky_base is not None:
                    result.append({"deformMaterialBase": pane})
                result.append({"bssCovers": row[0]})
                result.append(new_row)
    result.append({"bssCovers": ""})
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


def _outward_copy(geometry, distance: float, symbols: set) -> bool:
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
        else:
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
    dae: _Dae, target: dict, name: str, path: str, inside_name: str | None = None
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
        if not symbols:
            continue
        geometry = copy.deepcopy(dae.geometries[instance.get("url").lstrip("#")])
        geometry.set("id", f"{name}-mesh{count}")
        if not _outward_copy(geometry, lift, symbols):
            continue
        library.append(geometry)
        new_instance = add(parent, "instance_geometry", url=f"#{name}-mesh{count}")
        common = add(add(new_instance, "bind_material"), "technique_common")
        material(f"{name}-material", name)
        for symbol in sorted(symbols):
            add(common, "instance_material", symbol=symbol, target=f"#{name}-material")
        outside_made = True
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


def create_window_parts(
    carid: str, targets: dict[str, dict], mod_name: str, output_root: str,
    inside_keys: set[str] | None = None,
) -> dict[str, dict]:
    inside_keys = inside_keys or set()
    from core.file_ops import _create_vehicle_vfs, _load_glass_materials

    windows, others = _load_glass_materials(carid)
    sources = {**others, **windows}
    folder = os.path.join(output_root, "vehicles", carid)
    os.makedirs(folder, exist_ok=True)
    panes: dict[str, dict] = {}
    vfs = _create_vehicle_vfs(carid)
    try:
        meshes = {target["node_name"] for target in targets.values()}
        glass_parts = find_glass_parts(vfs, carid, meshes)
        in_parts = set().union(*(present for _, present in glass_parts.values()))
        opened: dict = {}
        for key, target in sorted(targets.items()):
            mesh = target["node_name"]
            if mesh.casefold() not in in_parts:
                raise ValueError(
                    f"Window '{mesh}' is not part of a selectable glass part of "
                    f"'{carid}', so artwork cannot be limited to it."
                )
            source = sources.get(target["source_material"])
            if not isinstance(source, dict):
                raise FileNotFoundError(
                    f"Source glass material '{target['source_material']}' is no longer available."
                )
            name = f"bss_window_{_digest(mod_name, key)}"
            dae, found = _open_shape(vfs, target, opened)
            inside_name = f"{name}_in" if key in inside_keys else None
            inside_made = write_pane_dae(
                dae, found, name,
                os.path.join(folder, f"{name}.dae"), inside_name,
            )
            if inside_name and not inside_made:
                raise ValueError(
                    f"Could not build an inside pane for window '{mesh}' of '{carid}'."
                )
            definition = copy.deepcopy(source)
            definition.pop("persistentId", None)
            definition["name"] = definition["mapTo"] = name
            from PIL import Image

            outside_clear = f"{name}_clear.data.png"
            Image.new("L", (16, 16), 0).save(os.path.join(folder, outside_clear))
            outside_stage = copy.deepcopy((definition.get("Stages") or [{}])[0])
            outside_stage["opacityMap"] = f"vehicles/{carid}/{outside_clear}"
            definition["Stages"] = [outside_stage, {}, {}, {}]
            definition["activeLayers"] = 1
            definition["translucent"] = True
            definition["castShadows"] = False
            materials_out = {name: definition}
            pane = {"material": name, "definition": definition, "mesh": mesh}
            if inside_name:
                clear = f"{inside_name}_clear.data.png"
                Image.new("L", (16, 16), 0).save(os.path.join(folder, clear))
                inside_definition = copy.deepcopy(definition)
                inside_definition.pop("doubleSided", None)
                inside_definition["name"] = inside_definition["mapTo"] = inside_name
                base_stage = copy.deepcopy((definition.get("Stages") or [{}])[0])
                base_stage["opacityMap"] = f"vehicles/{carid}/{clear}"
                inside_definition["Stages"] = [base_stage, {}, {}, {}]
                inside_definition["activeLayers"] = 1
                inside_definition["translucent"] = True
                inside_definition["castShadows"] = False
                materials_out[inside_name] = inside_definition
                pane["inside_material"] = inside_name
                pane["inside_definition"] = inside_definition
            with open(
                os.path.join(folder, f"{name}.materials.json"), "w", encoding="utf-8"
            ) as handle:
                json.dump(materials_out, handle, indent=2)
            panes[key] = pane
    finally:
        vfs.close()

    controllers = os.path.join(folder, "lua", "controller")
    os.makedirs(controllers, exist_ok=True)
    with open(os.path.join(controllers, f"{_CONTROLLER_NAME}.lua"), "w", encoding="utf-8") as handle:
        handle.write(_WINDOW_CONTROLLER)

    by_mesh = {
        pane["mesh"].casefold(): (pane["material"], pane.get("inside_material"))
        for pane in panes.values()
    }
    part_by_mesh: dict[str, tuple[str, str]] = {}
    for part_name, (part, present) in glass_parts.items():
        replaced = {mesh: by_mesh[mesh] for mesh in present if mesh in by_mesh}
        if not replaced:
            continue
        information = part.get("information") if isinstance(part.get("information"), dict) else {}
        label = f"{information.get('name') or part_name} (BeamSkin)"
        new_part = f"bss_window_{_digest(mod_name, carid, part_name)}"
        clone = {
            "information": {
                "name": label,
                "authors": information.get("authors") or "BeamSkin Studio",
                "value": 0,
            },
            "slotType": new_part,
            "flexbodies": _additive_flexbodies(part["flexbodies"], replaced),
        }
        with open(os.path.join(folder, f"{new_part}.jbeam"), "w", encoding="utf-8") as handle:
            json.dump({new_part: clone}, handle, indent=2)
        for mesh in replaced:
            part_by_mesh.setdefault(mesh, (new_part, label))
        print(f"[INFO] Glass part '{part_name}' -> artwork part '{new_part}' ({label})")
    for pane in panes.values():
        mesh = pane["mesh"].casefold()
        if mesh in part_by_mesh:
            pane["part"], pane["part_label"] = part_by_mesh[mesh]
    return panes


def add_window_slots(skin_folder: str, parts: dict[str, str]) -> int:
    if not parts:
        return 0
    rows = [["name", "allowTypes", "denyTypes", "default", "description"]]
    rows += [[name, [name], [], name, label] for name, label in sorted(parts.items())]
    controller = [["fileName", "name"],
                  [_CONTROLLER_NAME, f"{_CONTROLLER_NAME}_{_digest(*sorted(parts))}"]]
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
                for part in data.values():
                    if isinstance(part, dict) and (part.get("slotType") == "paint_design"
                                                   or part.get("globalSkin") or part.get("skinName")):
                        part.setdefault("controller", controller)
                        existing = part.get("slots2")
                        if not isinstance(existing, list) or not existing:
                            part["slots2"] = rows
                        else:
                            known = {r[0] for r in existing[1:] if isinstance(r, list) and r}
                            existing.extend(r for r in rows[1:] if r[0] not in known)
                content = json.dumps(data, indent=2)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(content)
            changed += 1
    return changed
