from __future__ import annotations

import json
import os
import re
import xml.etree.ElementTree as ET

_SURFACES = ("triangles", "polylist", "polygons", "tristrips", "trifans")

_WINDOW_WORDS = re.compile(
    r"glass(?!es)|window|windshield|windscreen|(?:back|sky)_?light(?!s)"
    r"|(?:sun|moon)_?roof|canopy|glas(?![a-z])|scheibe|steklo|vidro|vitre"
)
_NOT_GLASS = re.compile(r"fib(?:er|re)_?glass|glass_?fib(?:er|re)")
_LAMP_WORDS = re.compile(
    r"light(?!weight)|lamp|(?:high|low|sealed|full)_?beam|halogen|beacon|flasher|strobe|chmsl"
    r"|signal|blinker|indicator|marker|reflector|repeater|stop_?glass|(?<![a-z])(?:led|fog)(?![a-z])"
    r"|bumper_?fog|gauge|mirror"
)
_NO_WINDOW_MATERIAL = re.compile(
    r"\.skin|damage|dmg|broken|crack|interior|_int(?![a-z])|invis|mirror|signal|marker|beacon"
    r"|gauge|gps|halogen|head_?light|tail_?light|fog_?light|light_?glass|lights_?glass|light_?pod"
    r"|off_?road_?lights|(?:high|low|sealed)_?beam|(?<![a-z])turn|_on(?![a-z])"
)
_INNER = re.compile(r"_(?:int|in|inner|inside|interior)(?=_|$)")


def _plain(name: str, carid: str) -> str:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name).casefold()
    joined, carid = name.casefold(), carid.casefold()
    text = f"{joined} {spaced}" if spaced != joined else joined
    return _NOT_GLASS.sub("", text.replace(carid, "") if carid else text)


def _names_window(name: str, carid: str = "") -> bool:
    return bool(_WINDOW_WORDS.search(_plain(name, carid)))


def names_lamp(name: str, carid: str = "") -> bool:
    text = re.sub(r"(?:back|sky)_?light(?!s)", "", _plain(name, carid))
    return bool(_LAMP_WORDS.search(text))


def is_translucent(definition: dict) -> bool:
    return str(definition.get("translucent") or "").casefold() not in ("", "0", "false")


def is_window_material(name: str, definition: dict, meshes=(), carid: str = "",
                       breaks: bool = False) -> bool:
    stages = definition.get("Stages")
    if not isinstance(stages, list) or not stages or not is_translucent(definition):
        return False
    tags = [str(definition.get(key, "")) for key in ("materialTag0", "materialTag1")]
    if _NO_WINDOW_MATERIAL.search(" ".join(_plain(text, carid) for text in (name, *tags))):
        return False
    meshes = list(meshes)
    lamps = sum(names_lamp(mesh, carid) for mesh, _parents in meshes)
    windows = sum(
        not names_lamp(mesh, carid)
        and any(_names_window(text, carid) for text in (mesh, *parents))
        for mesh, parents in meshes
    )
    if any(_names_window(text, carid) for text in (name, *tags)):
        return bool(windows) or 2 * lamps < max(1, len(meshes))
    see_through = any(
        isinstance(stage, dict) and ("opacityMap" in stage or "opacityFactor" in stage)
        for stage in stages
    )
    return see_through and (2 * windows > len(meshes) or breaks and 2 * lamps < len(meshes))


_BREAK_ROW = re.compile(
    r'"deformGroup"\s*:\s*"([^"]+)"[^{}]*?"deformMaterialBase"\s*:\s*"([^"]+)"')


def breaking_window_materials(jbeam_texts, carid: str) -> set[str]:
    return {
        material.casefold()
        for text in jbeam_texts
        for group, material in _BREAK_ROW.findall(text)
        if _names_window(group, carid) and not names_lamp(group, carid)
    }


_shape_cache: dict[tuple, list[dict]] = {}


def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _surface_symbols(geometry) -> set:
    found = set()
    for element in geometry.iter():
        if _local(element.tag) not in _SURFACES:
            continue
        count = element.get("count")
        if count is None or count.strip() != "0":
            found.add(element.get("material"))
    return found


def _dae_meshes(data: bytes) -> list[dict]:
    root = ET.fromstring(data)
    nodes, materials, surfaces, parents, placed = [], {}, {}, {}, {}
    for element in root.iter():
        kind = _local(element.tag)
        if kind == "node":
            nodes.append(element)
            for child in element:
                child_kind = _local(child.tag)
                if child_kind == "node":
                    parents[child] = element
                elif child_kind == "instance_node":
                    placed.setdefault((child.get("url") or "").lstrip("#"), element)
        elif kind == "material" and element.get("id"):
            materials[element.get("id")] = element.get("name") or element.get("id")
        elif kind == "geometry":
            surfaces[element.get("id")] = _surface_symbols(element)

    def names_above(node) -> tuple:
        names, seen = [], {node}
        while True:
            node = parents.get(node)
            if node is None or node in seen or len(names) > 64:
                return tuple(names)
            seen.add(node)
            names.append(node.get("name") or node.get("id") or "")

    for node in nodes:
        if node not in parents and node.get("id") in placed:
            parents[node] = placed[node.get("id")]

    meshes = []
    for index, node in enumerate(nodes):
        seen = set()
        for instance in node:
            if _local(instance.tag) != "instance_geometry":
                continue
            drawn = surfaces.get((instance.get("url") or "").lstrip("#"), ())
            for binding in instance.iter():
                if _local(binding.tag) != "instance_material" or binding.get("symbol") not in drawn:
                    continue
                material_id = (binding.get("target") or "").lstrip("#")
                if material_id in seen:
                    continue
                seen.add(material_id)
                node_id = node.get("id") or ""
                meshes.append({
                    "node_index": index,
                    "node_id": node_id,
                    "node_name": node.get("name") or node_id or f"node {index + 1}",
                    "parents": names_above(node),
                    "material_id": material_id,
                    "material": materials.get(material_id, material_id),
                })
    return meshes


def _compiled_meshes(data: bytes) -> list[dict]:
    from core.model_preview.cdae_geometry import CompiledShape, Unusual, parse_cdae

    try:
        nodes = CompiledShape(data).nodes()
    except Unusual:
        nodes = {}
        for group in parse_cdae(data).groups:
            nodes.setdefault(group.node, set()).add(group.material)
    return [
        {"node_index": index, "node_id": name, "node_name": name, "parents": (),
         "material_id": material, "material": material}
        for index, (name, materials) in enumerate(sorted(nodes.items()))
        for material in sorted(materials)
    ]


def vehicle_shapes(vfs, carid: str) -> list[str]:
    from core.model_preview.dae_search import shape_files

    paths = []
    for prefix in (f"vehicles/{carid}/", f"vehicles/common/{carid}/"):
        paths.extend(shape_files(vfs, prefix))
    return list(dict.fromkeys(paths))


_borrowed_cache: dict[tuple, dict] = {}


def _common_window_parts(vfs) -> tuple[dict, set]:
    from core.model_preview.jbeam_reader import _common_files
    from core.window_parts import parse_sjson

    files = _common_files(vfs)
    key = ("common", *(stamp for _path, stamp in files))
    if key not in _borrowed_cache:
        texts = {path: raw.decode("utf-8-sig", errors="replace") if raw else ""
                 for (path, _stamp), raw in zip(files, vfs.read_many([path for path, _stamp in files]))}

        def parts(path):
            try:
                found = parse_sjson(texts[path])
            except (IndexError, TypeError):
                return {}
            return {name: part for name, part in found.items() if isinstance(part, dict)}

        def slot_types(part) -> set:
            kinds = part.get("slotType")
            return {kind for kind in (kinds if isinstance(kinds, list) else [kinds]) if isinstance(kind, str)}

        found, types = {}, set()
        for path, text in texts.items():
            if breaking_window_materials([text], ""):
                for name, part in parts(path).items():
                    if breaking_window_materials([json.dumps(part.get("flexbodies"))], ""):
                        found[name] = path
                        types |= slot_types(part)
        new = types
        while new:
            above = set()
            for path, text in texts.items():
                if any(f'"{kind}"' in text for kind in new):
                    for part in parts(path).values():
                        slots = json.dumps([part.get("slots"), part.get("slots2")])
                        if any(f'"{kind}"' in slots for kind in new):
                            above |= slot_types(part)
            new = above - types
            types |= new
        _borrowed_cache.clear()
        _borrowed_cache[key] = found, types
    return _borrowed_cache[key]


def borrowed_windows(vfs, carid: str) -> dict[str, set]:
    from core.model_preview.dae_search import shape_files
    from core.window_parts import find_glass_parts
    from core.window_places import part_places

    parts, types = _common_window_parts(vfs)
    own_folder = f"vehicles/common/{carid}/".casefold()
    parts = {name: path for name, path in parts.items() if not path.casefold().startswith(own_folder)}
    if not parts:
        return {}
    named = [f'"{kind}"'.encode("utf-8") for kind in types]
    own = vfs.files(f"vehicles/{carid}/", ".jbeam")
    if not any(name in raw for raw in vfs.read_many(own) if raw for name in named):
        return {}
    usable = {name for name, places in part_places(vfs, carid, parts).items() if places}
    known = set(vehicle_shapes(vfs, carid))
    found: dict[str, set] = {}
    for folder in sorted({parts[name].rsplit("/", 1)[0] + "/" for name in usable}):
        for path in shape_files(vfs, folder):
            if path in known or path in found:
                continue
            meshes = {mesh["node_name"].casefold() for mesh in shape_meshes(vfs, path)
                      if not names_lamp(mesh["node_name"]) and _names_window(mesh["node_name"])}
            shown = find_glass_parts(vfs, carid, meshes, (folder,)) if meshes else {}
            present = set().union(*(names for part, (_, names) in shown.items() if part in usable))
            if present:
                found[path] = present
    return found


def glass_meshes(vfs, carid: str):
    for path in vehicle_shapes(vfs, carid):
        for mesh in shape_meshes(vfs, path):
            yield path, mesh
    for path, names in borrowed_windows(vfs, carid).items():
        for mesh in shape_meshes(vfs, path):
            if mesh["node_name"].casefold() in names:
                yield path, mesh


def shape_meshes(vfs, path: str) -> list[dict]:
    from core.model_preview.cdae_geometry import is_compiled_shape

    key = vfs.stamp(path)
    if key not in _shape_cache:
        try:
            data = vfs.read(path)
            meshes = _compiled_meshes(data) if is_compiled_shape(path) else _dae_meshes(data)
        except Exception as exc:
            print(f"[WARNING] shape_meshes: could not read {path!r}: {type(exc).__name__}: {exc}")
            return []
        if len(_shape_cache) >= 64:
            _shape_cache.clear()
        _shape_cache[key] = meshes
    return _shape_cache[key]


def _source_material_names(materials: dict[str, dict]) -> dict[str, str]:
    names: dict[str, str] = {}
    for source_name, definition in materials.items():
        aliases = {
            source_name,
            definition.get("name", ""),
            definition.get("mapTo", ""),
        }
        for alias in aliases:
            if isinstance(alias, str) and alias:
                names[alias.casefold()] = source_name
    return names


def _make_key(dae_path: str, node_index: int, node_id: str, material_id: str) -> str:
    return json.dumps(
        [dae_path, node_index, node_id, material_id],
        ensure_ascii=True,
        separators=(",", ":"),
    )


def _shown_meshes(vfs, carid: str, meshes: set[str]) -> dict[str, dict]:
    from core.model_preview.jbeam_reader import _row_options, _section_rows
    from core.window_parts import _row_mesh, find_glass_parts

    shown: dict[str, dict] = {}
    for prefix in (f"vehicles/{carid}/", "vehicles/common/"):
        missing = meshes - shown.keys()
        if not missing:
            break
        for part, present in find_glass_parts(vfs, carid, missing, (prefix,)).values():
            for row in _section_rows(part["flexbodies"])[1:]:
                if _row_mesh(row) not in present:
                    continue
                about = shown.setdefault(_row_mesh(row), {"lamp": True, "swapped": {}})
                options = _row_options(row)
                about["lamp"] &= names_lamp(str(options.get("deformGroup") or ""), carid)
                pairs = options.get("materialOverride")
                for pair in pairs if isinstance(pairs, list) else ():
                    if isinstance(pair, list) and len(pair) == 2:
                        about["swapped"].setdefault(str(pair[0]).casefold(), set()).add(str(pair[1]))
    return shown


def discover_window_mesh_targets(base_carid: str) -> list[dict]:
    from core.file_ops import _create_vehicle_vfs, _load_glass_materials

    windows, others = _load_glass_materials(base_carid)
    if not windows:
        raise FileNotFoundError(
            f"No compatible glass materials were found for '{base_carid}'."
        )

    names = _source_material_names({**others, **windows})
    targets = []
    vfs = _create_vehicle_vfs(base_carid)
    try:
        for path, mesh in glass_meshes(vfs, base_carid):
            source_name = names.get(mesh["material"].casefold())
            if source_name is None:
                continue
            targets.append({
                "key": _make_key(path, mesh["node_index"], mesh["node_id"], mesh["material_id"]),
                "dae_path": path,
                "node_index": mesh["node_index"],
                "node_id": mesh["node_id"],
                "node_name": mesh["node_name"],
                "material_id": mesh["material_id"],
                "source_material": source_name,
                "label": f"{mesh['node_name']} ({source_name}) — {os.path.basename(path)}",
                "listed": source_name in windows,
            })
        listed = [target for target in targets if target["listed"]]
        shown = _shown_meshes(
            vfs, base_carid, {target["node_name"].casefold() for target in listed})
    finally:
        vfs.close()

    pickable = {t["node_name"].casefold() for t in listed} & shown.keys()
    outer = {t["node_name"].casefold() for t in listed
             if not _INNER.search(t["source_material"].casefold())}
    for target in listed:
        name = target["node_name"].casefold()
        inner_copy = (
            (_INNER.search(name) and _INNER.sub("", name) in pickable)
            or (_INNER.search(target["source_material"].casefold()) and name in outer)
        )
        target["listed"] = name in shown and not inner_copy

    for target in targets:
        about = shown.get(target["node_name"].casefold(), {})
        target["lamp"] = names_lamp(target["node_name"], base_carid) or about.get("lamp", False)
        swapped = about.get("swapped", {}).get(target["source_material"].casefold(), ())
        target["swapped"] = sorted(name for name in swapped if name not in windows)
    targets.sort(key=lambda target: (target["lamp"], target["label"].casefold(), target["key"]))
    if not any(target["listed"] for target in targets):
        raise FileNotFoundError(
            f"No selectable glass mesh groups were found for '{base_carid}'."
        )
    return targets


def _glass_has_other_uses(base_carid: str, glass: set[str]) -> bool:
    from core.file_ops import _create_vehicle_vfs

    names = b"|".join(re.escape(name.encode("utf-8")) for name in sorted(glass))
    off = re.compile(rb'"off"\s*:\s*"(?:' + names + rb')"', re.I)
    looks = re.compile(rb'"(?:' + names + rb')\.skin_\w+\.[^"]+"', re.I)
    own, common = f"vehicles/{base_carid}/", "vehicles/common/"
    vfs = _create_vehicle_vfs(base_carid)
    try:
        return (any(off.search(raw) for raw in vfs.read_many(vfs.files(own, ".jbeam")) if raw)
                or any(looks.search(raw) for raw in vfs.read_many(
                    [path for prefix in (own, common) for path in vfs.files(prefix, "materials.json")]) if raw))
    finally:
        vfs.close()


def windows_needing_panes(base_carid: str, always: bool = False) -> dict[str, dict]:
    targets = discover_window_mesh_targets(base_carid)
    windows = {target["key"]: target for target in targets if target["listed"] and not target["lamp"]}
    glass = {target["source_material"] for target in windows.values()}
    if (always or any(target["source_material"] in glass and target["lamp"] for target in targets)
            or any(target["swapped"] for target in windows.values())
            or glass and _glass_has_other_uses(base_carid, glass)):
        return windows
    return {}


def find_window_targets(base_carid: str, target_keys: set[str]) -> dict[str, dict]:
    targets = {target["key"]: target for target in discover_window_mesh_targets(base_carid)}
    missing = target_keys - targets.keys()
    if missing:
        raise ValueError(
            f"{len(missing)} selected glass mesh target(s) are no longer available "
            f"for '{base_carid}'. Re-select the mesh in the Generator."
        )
    return {key: targets[key] for key in target_keys}
