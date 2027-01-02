from __future__ import annotations

import os
import posixpath
import zipfile
from typing import Optional

from .jbeam_reader import decode_bytes, parse_loose_json
from .vehicle_fs import VehicleFS, find_beamng_content, for_a_moment, zip_listing


@for_a_moment
def _roots_of(carid: str, locations: tuple) -> list[str]:
    roots: list[str] = []
    for location in locations:
        if os.path.isfile(location) and zipfile.is_zipfile(location):
            try:
                if any(low.startswith((f"vehicles/{carid}/", "vehicles/common/"))
                       for low, _name, _vpath, _info in zip_listing(location)):
                    roots.append(location)
            except (OSError, zipfile.BadZipFile) as e:
                print(f"[WARNING] model_preview: cannot inspect added mod {location!r}: {e}")
            continue

        directory = location if os.path.isdir(location) else os.path.dirname(location)
        while directory:
            vehicles_dir = os.path.join(directory, "vehicles")
            if os.path.isdir(vehicles_dir):
                if os.path.isdir(os.path.join(vehicles_dir, carid)):
                    roots.append(directory)
                    break
            parent = os.path.dirname(directory)
            if parent == directory:
                break
            directory = parent

    unique: list[str] = []
    seen: set[str] = set()
    for root in roots:
        normalized = os.path.normcase(os.path.abspath(root))
        if normalized not in seen:
            seen.add(normalized)
            unique.append(root)
    return unique


def added_mod_roots(carid: str) -> list[str]:
    from core.uv_exporter import mod_locations
    return list(_roots_of(carid, tuple(mod_locations.locations(carid))))


def default_roots(carid: str, content_dir: str = "", extra_roots=()) -> list[str]:
    roots: list[str] = []
    content_dir = content_dir or find_beamng_content()
    if content_dir:
        vehicles = os.path.join(content_dir, "vehicles")
        roots += [
            os.path.join(vehicles, "common.zip"),
            os.path.join(vehicles, f"{carid}.zip"),
        ]
    roots += [r for r in extra_roots if r]
    return roots


def _configs_of(vfs: VehicleFS, carid: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for prefix in (f"vehicles/{carid}/", f"vehicles/common/{carid}/"):
        for vpath in vfs.files(prefix, ".pc", recursive=False):
            out[posixpath.splitext(posixpath.basename(vpath))[0]] = vpath
    return out


def _read_pc(vfs: VehicleFS, vpath: str) -> dict:
    try:
        data = parse_loose_json(decode_bytes(vfs.read(vpath)))
    except (OSError, ValueError, KeyError):
        return {}
    return data if isinstance(data, dict) else {}


def _configs_filling_variant_slot(vfs: VehicleFS, configs: dict, variant_key: str) -> list[str]:
    slots = {f"skin_design_{variant_key}", f"paint_design_{variant_key}"}
    out = []
    for name in sorted(configs, key=str.casefold):
        parts = _read_pc(vfs, configs[name]).get("parts")
        if isinstance(parts, dict) and any(
                isinstance(k, str) and k.casefold() in slots and v for k, v in parts.items()):
            out.append(configs[name])
    return out


def default_chosen_parts(
    vfs: VehicleFS,
    carid: str,
    variant: str = "",
) -> Optional[tuple[str, dict]]:
    if not carid:
        return None
    info_path = f"vehicles/{carid}/info.json"
    try:
        info = parse_loose_json(decode_bytes(vfs.read(info_path)))
    except (OSError, ValueError, KeyError) as e:
        print(f"[WARNING] model_preview: cannot read default config metadata {info_path}: {e}")
        return None
    if not isinstance(info, dict):
        return None

    configs = _configs_of(vfs, carid)
    config_path = ""
    if variant and configs:
        variant_key = variant.strip().casefold()
        matches = sorted(
            (
                path for name, path in configs.items()
                if name.casefold() == variant_key
            ),
            key=str.casefold,
        )
        if not matches:
            matches = sorted(
                (
                    path for name, path in configs.items()
                    if name.casefold().startswith(variant_key + "_")
                ),
                key=str.casefold,
            )
        if not matches:
            matches = _configs_filling_variant_slot(vfs, configs, variant_key)
        if not matches:
            from core.config import user_variant_configs
            noted = user_variant_configs(carid, variant)
            matches = sorted((path for name, path in configs.items() if name.casefold() in noted), key=str.casefold)
        if matches:
            config_path = matches[0]
        else:
            print(
                f"[WARNING] model_preview: no config matched variant {variant!r} "
                f"for {carid}; trying info.json default")

    default_pc = info.get("default_pc")
    if not config_path and isinstance(default_pc, str) and default_pc.strip():
        config_path = default_pc.strip().replace("\\", "/").lstrip("/")
        if not config_path.lower().endswith(".pc"):
            config_path += ".pc"
        if not config_path.lower().startswith("vehicles/"):
            config_path = f"vehicles/{carid}/{config_path}"

    if config_path and not vfs.exists(config_path):
        config_name = posixpath.splitext(posixpath.basename(config_path))[0]
        config_path = next(
            (path for name, path in configs.items()
             if name.casefold() == config_name.casefold()),
            "",
        )
    if not config_path:
        print(f"[WARNING] model_preview: selected PC {default_pc!r} from {info_path} was not found")
        return None

    pc = _read_pc(vfs, config_path)
    chosen = chosen_from_pc(pc)
    if chosen is None:
        print(f"[WARNING] model_preview: default PC {config_path} has no valid parts table")
        return None
    return posixpath.splitext(posixpath.basename(config_path))[0], chosen


_PC_METADATA = {
    "configuration", "couplednodes", "format", "mainpartname", "mainpartpath", "model", "vars",
    "paints", "licensename", "colors",
}


def chosen_from_pc(pc: dict) -> Optional[dict]:
    if not isinstance(pc, dict):
        return None
    parts = pc.get("parts")
    if not isinstance(parts, dict):
        parts = {
            key: value for key, value in pc.items()
            if isinstance(key, str) and key.casefold() not in _PC_METADATA and isinstance(value, str)
        }
    chosen = {
        key.strip().strip("/"): value.strip()
        for key, value in (parts or {}).items()
        if isinstance(key, str) and key.strip().strip("/") and isinstance(value, str)
    }
    if not any(chosen.values()):
        return None
    main = pc.get("mainPartName")
    if isinstance(main, str) and main.strip():
        chosen["__main"] = main.strip()
    config_variables = pc.get("vars")
    if isinstance(config_variables, dict) and config_variables:
        chosen["__variables"] = config_variables
    return chosen
