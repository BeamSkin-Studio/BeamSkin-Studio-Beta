from __future__ import annotations

import json
import os
import xml.etree.ElementTree as ET


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _find_all(element, name: str):
    return [child for child in element.iter() if _local(child.tag) == name]


def _find_direct(element, name: str):
    return [child for child in element if _local(child.tag) == name]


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


def _targets_from_dae(
    dae_bytes: bytes,
    dae_path: str,
    window_materials: dict[str, dict],
) -> list[dict]:
    try:
        root = ET.fromstring(dae_bytes)
    except ET.ParseError as exc:
        raise ValueError(f"Could not parse vehicle model '{dae_path}': {exc}") from exc

    source_names = _source_material_names(window_materials)
    material_names = {
        element.get("id"): element.get("name") or element.get("id")
        for element in _find_all(root, "material")
        if element.get("id")
    }

    targets = []
    for node_index, node in enumerate(_find_all(root, "node")):
        node_id = node.get("id") or ""
        node_name = node.get("name") or node_id or f"node {node_index + 1}"
        for instance in _find_direct(node, "instance_geometry"):
            for binding in _find_all(instance, "instance_material"):
                material_id = (binding.get("target") or "").lstrip("#")
                material_name = material_names.get(material_id, "")
                source_name = source_names.get(material_name.casefold())
                if source_name is None:
                    continue
                targets.append({
                    "key": _make_key(dae_path, node_index, node_id, material_id),
                    "dae_path": dae_path,
                    "node_index": node_index,
                    "node_id": node_id,
                    "node_name": node_name,
                    "material_id": material_id,
                    "source_material": source_name,
                    "label": f"{node_name} ({source_name}) — {os.path.basename(dae_path)}",
                })
    return targets


def discover_window_mesh_targets(base_carid: str) -> list[dict]:
    from core.file_ops import _create_vehicle_vfs, _load_window_materials

    materials = _load_window_materials(base_carid)
    if not materials:
        raise FileNotFoundError(
            f"No compatible glass materials were found for '{base_carid}'."
        )

    vfs = _create_vehicle_vfs(base_carid)
    try:
        dae_paths = []
        for prefix in (
            f"vehicles/{base_carid}/",
            f"vehicles/common/{base_carid}/",
        ):
            dae_paths.extend(vfs.files(prefix, ".dae"))

        targets = []
        for dae_path in dict.fromkeys(dae_paths):
            targets.extend(_targets_from_dae(vfs.read(dae_path), dae_path, materials))
    finally:
        vfs.close()

    targets.sort(key=lambda target: (target["label"].casefold(), target["key"]))
    if not targets:
        raise FileNotFoundError(
            f"No selectable glass mesh groups were found for '{base_carid}'."
        )
    return targets


def find_window_targets(base_carid: str, target_keys: set[str]) -> dict[str, dict]:
    targets = {target["key"]: target for target in discover_window_mesh_targets(base_carid)}
    missing = target_keys - targets.keys()
    if missing:
        raise ValueError(
            f"{len(missing)} selected glass mesh target(s) are no longer available "
            f"for '{base_carid}'. Re-select the mesh in the Generator."
        )
    return {key: targets[key] for key in target_keys}
