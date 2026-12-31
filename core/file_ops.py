
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import zipfile
import contextlib
import getpass
import re
import json
import copy
import hashlib
import threading
from typing import Optional

from core import mod_output
from core import base_map
from core import names as name_rules
from core.color_dds import copy_texture
from core.config import is_variant_material, material_match_prefix
from core.settings import find_template_dir
from core.skin_stages import skin_stage_index, uses_second_uv
from core.colorable_ops import (
    generate_colorable_skin,
    generate_colorable_skin_variant,
    sanitize_skin_id,
    sanitize_folder_name,
    skin_id_of,
    with_carid,
    with_names,
    FOLDER_SIGN,
    _apply_skin_reference_regexes,
)

_copied_file_cache: dict[str, dict[str, str]] = {}
_window_material_cache: dict[tuple, tuple[dict, dict]] = {}
_window_material_file_cache: dict[tuple, Optional[dict]] = {}


def _copy_dedup(src: str, dest_folder: str, dest_filename: str, color: bool = False, base: bool = False) -> str:
    src_key = os.path.normcase(os.path.abspath(src)), "base" if base else color or dest_filename.endswith(".color.png")
    folder_cache = _copied_file_cache.setdefault(dest_folder, {})

    existing_fn = folder_cache.get(src_key)
    if existing_fn is not None:
        existing_path = os.path.join(dest_folder, existing_fn)
        if os.path.exists(existing_path):
            print(f"[DEBUG] Reusing already-copied file for {os.path.basename(src)}: "
                  f"{existing_fn} (skipped duplicate copy as {dest_filename})")
            return existing_fn

    if base:
        base_map.place(src, os.path.join(dest_folder, dest_filename))
    else:
        copy_texture(src, os.path.join(dest_folder, dest_filename), color)
    folder_cache[src_key] = dest_filename
    return dest_filename


def _reset_copy_dedup_cache(dest_folder: Optional[str] = None) -> None:
    if dest_folder is None:
        _copied_file_cache.clear()
    else:
        _copied_file_cache.pop(dest_folder, None)


def sanitize_mod_name(name: str) -> str:
    result = name_rules.clean(name).replace(" ", "_")
    print(f"[DEBUG] sanitize_mod_name: {name!r} -> {result!r}")
    return result


def get_beamng_mods_path():
    try:
        from core.settings import get_mods_folder_path
        configured = get_mods_folder_path()
        if configured and os.path.exists(configured):
            print(f"[DEBUG] Using configured mods path: {configured}")
            return configured
    except ImportError as _exc:
        print(f"[WARNING] get_beamng_mods_path: {type(_exc).__name__}: {_exc}")

    if sys.platform != "win32":
        from utils.config_helper import get_beamng_mods_path as system_default
        default = system_default()
        print(f"[DEBUG] Using default mods path: {default}")
        return default

    username = getpass.getuser()
    default  = os.path.join(
        "C:\\Users", username, "AppData", "Local",
        "BeamNG.drive", "0.33", "mods"
    )
    print(f"[DEBUG] Using default mods path: {default}")
    return default


class MissingTemplateError(FileNotFoundError):

    def __init__(self, base_carid: str, variant_suffix: str = "", expected: str = "",
                 display_name: str = ""):
        self.base_carid, self.variant_suffix = base_carid, variant_suffix or ""
        self.expected, self.display_name = expected, display_name or base_carid
        variant = f" variant={self.variant_suffix}" if self.variant_suffix else ""
        super().__init__(f"No template found for vehicle '{base_carid}'{variant}. Expected: {expected}")

    @property
    def user_message(self) -> str:
        return missing_templates_message([(self.display_name, self.variant_suffix)])


def car_template_path(car_key: str, car_info: dict) -> str:
    return find_template_dir(car_info.get("base_carid", car_key), car_info.get("variant_suffix", "") or "")


def missing_templates(project_data: dict) -> list:
    gone = []
    for car_key, car_info in (project_data.get("cars") or {}).items():
        if not os.path.isdir(car_template_path(car_key, car_info)):
            gone.append((car_info.get("display_name") or car_info.get("base_carid", car_key),
                         car_info.get("variant_suffix", "")))
    return gone


def missing_templates_message(gone: list) -> str:
    try:
        from core.localization import t
    except ImportError:
        def t(_key, default="", **kw):
            return default.format(**kw)
    if len(gone) == 1:
        name, variant = gone[0]
        if variant:
            return t("project.notification.template_missing_variant", vehicle=name, variant=variant,
                     default="\u201c{vehicle}\u201d can\u2019t be generated: BeamSkin Studio no longer "
                             "has the template of its \u201c{variant}\u201d body. Add the variant again "
                             "in Add Vehicles, or remove the vehicle from the project.")
        return t("project.notification.template_missing", vehicle=name,
                 default="\u201c{vehicle}\u201d can\u2019t be generated: BeamSkin Studio no longer has "
                         "this vehicle\u2019s template. Add the vehicle again in Add Vehicles, or "
                         "remove it from the project.")
    names = "\n".join(f"\u2022 {n} ({v})" if v else f"\u2022 {n}" for n, v in gone)
    return t("project.notification.templates_missing", vehicles=names,
             default="These vehicles can\u2019t be generated because BeamSkin Studio no longer has "
                     "their templates:\n{vehicles}\nAdd them again in Add Vehicles, or remove them "
                     "from the project.")


import datetime as _dt

_BSS_VERSION = "BeamSkin Studio"

def _write_bss_watermark(skin_folder: str, mod_name: str, author: str) -> None:
    print(f"[DEBUG] _write_bss_watermark: skin_folder={skin_folder!r} mod_name={mod_name!r} "
          f"author={author!r}")
    timestamp = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")

    comment_block = (
        f"// Generated by {_BSS_VERSION}\n"
        f"// https://beamskin-studio.github.io/BeamSkin-Studio-Beta/\n"
        f"// Mod    : {mod_name}\n"
        f"// Author : {author}\n"
        f"// Date   : {timestamp}\n"
    )

    stamped = 0
    for fn in os.listdir(skin_folder):
        if not (fn.endswith(".json") or fn.endswith(".jbeam")):
            continue
        fp = os.path.join(skin_folder, fn)
        try:
            with open(fp, "r", encoding="utf-8") as fh:
                original = fh.read()
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(comment_block + original)
            stamped += 1
            print(f"[DEBUG] BSS watermark comment added to {fn}")
        except Exception as e:
            print(f"[WARNING] Could not prepend watermark to {fn}: {e}")
    print(f"[DEBUG] _write_bss_watermark: stamped {stamped} json/jbeam file(s)")


def validate_and_fix_dds_filenames(skin_folder_path, car_id):
    print(f"[DEBUG] validate_and_fix_dds_filenames: skin_folder_path={skin_folder_path!r} "
          f"car_id={car_id!r}")
    results = {"renamed": [], "already_correct": [], "errors": []}
    if not os.path.exists(skin_folder_path):
        print("[DEBUG] validate_and_fix_dds_filenames: folder does not exist")
        results["errors"].append((skin_folder_path, "Folder does not exist"))
        return results

    correct_pattern = re.compile(rf'^{re.escape(car_id)}_skin_.*\.dds$', re.IGNORECASE)

    for filename in os.listdir(skin_folder_path):
        if not filename.lower().endswith(".dds"):
            continue
        file_path = os.path.join(skin_folder_path, filename)
        if correct_pattern.match(filename):
            results["already_correct"].append(filename)
            continue

        if "_skin_" in filename.lower():
            parts     = filename.split("_skin_")
            skin_name = parts[-1].replace(".dds", "").replace(".DDS", "") if len(parts) >= 2 else None
        elif filename.lower().startswith("skin_"):
            skin_name = filename[5:].replace(".dds", "").replace(".DDS", "")
        elif "skin" in filename.lower():
            idx       = filename.lower().find("skin")
            skin_name = filename[idx + 4:].replace(".dds", "").replace(".DDS", "").lstrip("_")
        else:
            skin_name = filename.replace(".dds", "").replace(".DDS", "")

        print(f"[DEBUG] validate_and_fix_dds_filenames: {filename!r} -> extracted skin_name={skin_name!r}")

        if not skin_name:
            results["errors"].append((filename, "Could not extract skin name"))
            continue

        new_filename = f"{car_id}_skin_{skin_name}.dds"
        new_file_path = os.path.join(skin_folder_path, new_filename)
        if os.path.exists(new_file_path) and new_file_path != file_path:
            results["errors"].append((filename, f"Target already exists: {new_filename}"))
            continue
        try:
            os.rename(file_path, new_file_path)
            results["renamed"].append((filename, new_filename))
            print(f"[DEBUG] Renamed: {filename} -> {new_filename}")
        except Exception as e:
            print(f"[WARNING] validate_and_fix_dds_filenames: {type(e).__name__}: {e}")
            results['errors'].append((filename, f'Rename failed: {e}'))

    print(f"[DEBUG] validate_and_fix_dds_filenames: renamed={len(results['renamed'])} "
          f"already_correct={len(results['already_correct'])} errors={len(results['errors'])}")
    return results


def process_dds_files_in_mod(temp_mod_root):
    print(f"[DEBUG] process_dds_files_in_mod: temp_mod_root={temp_mod_root!r}")
    totals = {"renamed": [], "already_correct": [], "errors": [], "skins_processed": 0}
    vehicles_path = os.path.join(temp_mod_root, "vehicles")
    if not os.path.exists(vehicles_path):
        print("[DEBUG] process_dds_files_in_mod: vehicles_path does not exist")
        return totals

    for car_id in os.listdir(vehicles_path):
        car_path = os.path.join(vehicles_path, car_id)
        if not os.path.isdir(car_path):
            continue
        for item in os.listdir(car_path):
            item_path = os.path.join(car_path, item)
            if not os.path.isdir(item_path):
                continue
            res = validate_and_fix_dds_filenames(item_path, car_id)
            totals["renamed"].extend([(car_id, item, o, n) for o, n in res["renamed"]])
            totals["already_correct"].extend([(car_id, item, f) for f in res["already_correct"]])
            totals["errors"].extend([(car_id, item, f, e) for f, e in res["errors"]])
            totals["skins_processed"] += 1

    print(f"[DEBUG] process_dds_files_in_mod: skins_processed={totals['skins_processed']} "
          f"renamed={len(totals['renamed'])} errors={len(totals['errors'])}")
    return totals


def update_info_json_fields(json_path, config_type, config_name, extra_fields=None):
    from core.window_parts import parse_sjson
    print(f"[DEBUG] update_info_json_fields: json_path={json_path!r} config_type={config_type!r} "
          f"config_name={config_name!r} extra_fields={list((extra_fields or {}).keys())}")
    data = {}
    if os.path.isfile(json_path):
        try:
            with open(json_path, "r", encoding="utf-8-sig") as f:
                read = parse_sjson(f.read())
            if isinstance(read, dict):
                data = read
            else:
                print(f"[WARNING]   {os.path.basename(json_path)} holds no fields")
        except Exception as e:
            print(f"[WARNING]   can't read {os.path.basename(json_path)}, writing a new one: {e}")
    try:
        data.update(extra_fields or {})
        data["Configuration"] = config_name
        data["Config Type"] = config_type
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"[DEBUG] update_info_json_fields: wrote {len(data)} fields to {json_path!r}")
        return True
    except Exception as e:
        print(f"[ERROR] update_info_json_fields: {e}")
        return False


def _generated_skin_parts(skin_folder):
    parts = {}
    try:
        from core.window_parts import parse_sjson
    except ImportError:
        return parts
    if not os.path.isdir(skin_folder):
        return parts
    for name in sorted(os.listdir(skin_folder)):
        if not name.lower().endswith(".jbeam"):
            continue
        try:
            with open(os.path.join(skin_folder, name), "r", encoding="utf-8", errors="replace") as f:
                data = parse_sjson(f.read())
        except Exception as e:
            print(f"[DEBUG] _generated_skin_parts: {name!r}: {e}")
            continue
        for part_name, part in (data.items() if isinstance(data, dict) else ()):
            if isinstance(part, dict) and (part.get("globalSkin") or part.get("skinName")):
                slot = part.get("slotType")
                information = part.get("information")
                if isinstance(information, dict) and isinstance(information.get("slot"), str):
                    slot = information["slot"]
                elif isinstance(slot, list) or part.get("skinType") == "paint_design" and not str(
                        slot).startswith(("skin_design_", "paint_design_")):
                    slot = "paint_design"
                if isinstance(slot, str):
                    parts.setdefault(slot, part_name)
    return parts


_SKIN_PART = re.compile(rb'"(\w*_skin_[\w\-]*)"\s*:')


def _names_of_the_game(base_carid):
    try:
        from core.model_preview.variants import added_mod_roots, default_roots
        from core.model_preview.vehicle_fs import VehicleFS
        folder = f"vehicles/{base_carid}/"
        vfs = VehicleFS(default_roots(base_carid, extra_roots=added_mod_roots(base_carid)))
        try:
            parts = set()
            for raw in vfs.read_many(vfs.files(folder, ".jbeam")):
                parts.update(_SKIN_PART.findall(raw or b""))
            configs = {os.path.basename(path)[:-3].lower() for path in vfs.files(folder, ".pc")}
        finally:
            vfs.close()
        return {part.decode("ascii", "replace") for part in parts}, configs
    except Exception as e:
        print(f"[WARNING] _names_of_the_game: {base_carid}: {type(e).__name__}: {e}")
        return set(), set()


def _free_name(name, body, is_taken):
    endings = ["", body.capitalize()] if body else [""]
    number = 1
    while True:
        for ending in endings:
            if not is_taken(name + ending):
                return name + ending
        number += 1
        endings = [str(number)]


def _skin_files(skin_folder, *endings):
    for root, _folders, names in os.walk(skin_folder):
        for name in names:
            if name.lower().endswith(endings):
                yield os.path.join(root, name)


def _skin_part_names(folder):
    names = set()
    for path in _skin_files(folder, ".jbeam"):
        with open(path, "rb") as f:
            names.update(name.decode("ascii", "replace") for name in _SKIN_PART.findall(f.read()))
    return names


def _separate_skin_parts(skin_folder, body, of_game, of_mod):
    from core.window_parts import parse_sjson
    texts, names = {}, []
    for path in _skin_files(skin_folder, ".jbeam"):
        with open(path, "r", encoding="utf-8") as f:
            texts[path] = f.read()
        try:
            data = parse_sjson(texts[path])
        except Exception as e:
            print(f"[DEBUG] _separate_skin_parts: {os.path.basename(path)}: {type(e).__name__}: {e}")
            continue
        names += [name for name, part in (data.items() if isinstance(data, dict) else ())
                  if isinstance(part, dict) and ("globalSkin" in part or "skinName" in part)]
    for name in names:
        free = _free_name(name, body, lambda n: n in of_game or n.lower() in of_mod)
        of_mod.add(free.lower())
        if free == name:
            continue
        print(f"[DEBUG] _separate_skin_parts: the vehicle has a part {name!r}, this one is {free!r}")
        for path, text in texts.items():
            changed = text.replace(f'"{name}"', f'"{free}"')
            if changed != text:
                texts[path] = changed
                with open(path, "w", encoding="utf-8") as f:
                    f.write(changed)


def _own_skin_name(skin_folder, skin_id, own):
    of_part = re.compile(r'("(?:globalSkin|skinName)"\s*:\s*")([^"]*)(")')
    of_material = re.compile(r'("[^"/]*\.skin[^"./]*\.)' + re.escape(skin_id) + '(")', re.IGNORECASE)
    parts, materials = {}, {}
    for path in _skin_files(skin_folder, ".jbeam", "materials.json"):
        with open(path, "r", encoding="utf-8") as f:
            (parts if path.lower().endswith(".jbeam") else materials)[path] = f.read()
    said = {name.lower() for text in parts.values() for _before, name, _after in of_part.findall(text)}
    if said != {skin_id.lower()} or not any(of_material.search(text) for text in materials.values()):
        print(f"[WARNING] _own_skin_name: {os.path.basename(skin_folder)} keeps {skin_id!r}, its parts say {sorted(said)}")
        return False
    for path, text in {**parts, **materials}.items():
        changed = of_material.sub(lambda m: m.group(1) + own + m.group(2), text)
        if path in parts:
            changed = of_part.sub(lambda m: m.group(1) + own + m.group(3), changed)
        if changed != text:
            with open(path, "w", encoding="utf-8") as f:
                f.write(changed)
    return True


def _painted_materials(skin_folder):
    names = set()
    if os.path.isdir(skin_folder):
        for name in os.listdir(skin_folder):
            if name.lower().endswith("materials.json"):
                with open(os.path.join(skin_folder, name), "r", encoding="utf-8", errors="replace") as f:
                    names.update(re.findall(r'"name"\s*:\s*"([^".]+)\.skin(?:_\w+)?\.', f.read()))
    return {name.lower() for name in names}


def _fix_pc_paint_design(pc_path, base_carid, skin_name, skin_folder=""):
    parts = (_generated_skin_parts(skin_folder) if skin_folder else {}) or {
        "paint_design": f"{base_carid}_skin_{skin_name}"}
    try:
        with open(pc_path, "r", encoding="utf-8") as f:
            content = before = f.read()

        for slot, expected in parts.items():
            pattern = r'("' + re.escape(slot) + r'"\s*:\s*")[^"]*(")'
            if re.search(pattern, content):
                content = re.sub(pattern, rf'\g<1>{expected}\g<2>', content)
                print(f"[DEBUG]   {slot}: {expected!r}")
                continue
            start = re.search(r'"parts"\s*:\s*\{', content) or re.search(r'\{', content)
            if not start:
                print(f"[WARNING]   no parts in {os.path.basename(pc_path)}, the skin is not selected")
                return
            comma = "" if re.match(r"\s*\}", content[start.end():]) else ","
            content = f'{content[:start.end()]}\n    "{slot}": "{expected}"{comma}{content[start.end():]}'
            print(f"[DEBUG]   added {slot}: {expected!r}")

        painted = _painted_materials(skin_folder) - {base_carid.lower()} if skin_folder else set()
        for slot, livery in re.findall(r'"(skin_\w+)"\s*:\s*"([^"]+)"', content):
            if slot not in parts and any(slot.lower().endswith(f"_{base}") for base in painted):
                content = re.sub(r'("' + re.escape(slot) + r'"\s*:\s*")[^"]*(")', r'\g<1>\g<2>', content)
                print(f"[DEBUG]   {slot}: took out {livery!r}, it covers this skin")

        if content != before:
            with open(pc_path, "w", encoding="utf-8") as f:
                f.write(content)
    except Exception as e:
        print(f"[ERROR] _fix_pc_paint_design: {e}")


def config_file_name(skin_folder, of_game=(), of_mod=()):
    name = skin_folder.replace("/", "_")
    name = re.sub(r"(?<=.)pc", "pC", name)
    if name.lower() not in of_game:
        return name
    taken = {*of_game, *(folder.replace("/", "_") for folder in of_mod)}
    return _free_name(f"{name}_Skin", "", lambda n: n.lower() in taken)


def process_skin_config_data(skin_data, base_carid, skin_name, temp_mod_root, template_path, of_game=(), of_mod=()):
    if "config_data" not in skin_data:
        print(f"[DEBUG] process_skin_config_data: no config_data for {skin_name!r}, skipping")
        return True

    cd          = skin_data["config_data"]
    config_type = cd.get("config_type", "Factory")
    config_name = cd.get("config_name", skin_name)
    pc_path     = cd.get("pc_file_path")
    jpg_path    = cd.get("jpg_file_path")

    print(f"[DEBUG] ===== Config data for {skin_name} =====")
    print(f"[DEBUG] process_skin_config_data: config_type={config_type!r} "
          f"config_name={config_name!r} pc_path={pc_path!r} jpg_path={jpg_path!r}")

    has_errors = False
    if pc_path and not os.path.exists(pc_path):
        print(f"[ERROR] .pc not found: {pc_path}"); has_errors = True
    if jpg_path and not os.path.exists(jpg_path):
        print(f"[ERROR] .jpg not found: {jpg_path}"); has_errors = True
    if has_errors:
        return False

    try:
        vehicle_root = os.path.join(temp_mod_root, "vehicles", base_carid)
        os.makedirs(vehicle_root, exist_ok=True)
        file_name = config_file_name(skin_name, of_game, of_mod)

        if pc_path:
            dest_pc_path = os.path.join(vehicle_root, f"{file_name}.pc")
            shutil.copy2(pc_path, dest_pc_path)
            print("[DEBUG]   ✓ Copied .pc")
            _fix_pc_paint_design(dest_pc_path, base_carid, skin_name,
                                 skin_folder=os.path.join(vehicle_root, skin_name))
        if jpg_path:
            shutil.copy2(jpg_path, os.path.join(vehicle_root, f"{file_name}.jpg"))
            print("[DEBUG]   ✓ Copied .jpg")

        vehicle_template_root = os.path.dirname(template_path)
        source_info = None
        for fn in ["info.json", "info_template.json"]:
            p = os.path.join(vehicle_template_root, fn)
            if os.path.exists(p):
                source_info = p; break
        if not source_info:
            for fn in sorted(os.listdir(vehicle_template_root), key=str.lower):
                if fn.lower().startswith("info") and fn.lower().endswith(".json"):
                    source_info = os.path.join(vehicle_template_root, fn); break

        print(f"[DEBUG] process_skin_config_data: vehicle_template_root={vehicle_template_root!r} "
              f"source_info={source_info!r}")

        dest_info = os.path.join(vehicle_root, f"info_{file_name}.json")
        if source_info:
            shutil.copy2(source_info, dest_info)
        else:
            print(f"[DEBUG]   no info template in {vehicle_template_root!r}")
        if not update_info_json_fields(dest_info, config_type, config_name, cd.get("info_data")):
            return False
        print("[DEBUG] ===== Config data complete =====")
        return True

    except Exception as e:
        import traceback
        print(f"[ERROR] process_skin_config_data: {e}")
        traceback.print_exc()
        return False


def stage0_is_vehicle_surface(stages, skin_folder: str = "") -> bool:
    return (isinstance(stages, list) and len(stages) >= 2 and isinstance(stages[1], dict)
            and isinstance(stages[1].get("opacityMap"), str) and bool(stages[1]["opacityMap"].strip())
            and skin_stage_index(stages, skin_folder) != 0)


def process_material_properties(skin_data, base_carid, skin_id, dest_skin_folder):
    if "material_properties" not in skin_data:
        print(f"[DEBUG] process_material_properties: no material_properties for {skin_id!r}, skipping")
        return True

    material_props = skin_data["material_properties"]
    print(f"[DEBUG] ===== Processing material properties for {skin_id} =====")
    print(f"[DEBUG] process_material_properties: base_carid={base_carid!r} "
          f"dest_skin_folder={dest_skin_folder!r} props={material_props}")

    mat_files = []
    for root, _, files in os.walk(dest_skin_folder):
        for fn in files:
            if fn.endswith(".materials.json") or fn == "materials.json":
                mat_files.append(os.path.join(root, fn))

    if not mat_files:
        print(f"[WARNING] No .materials.json found in {dest_skin_folder}")
        return False

    print(f"[DEBUG] process_material_properties: found {len(mat_files)} materials.json file(s)")

    try:
        failed_files = []

        for mat_file in mat_files:
            with open(mat_file, "r", encoding="utf-8") as f:
                content = f.read()
            content = re.sub(r",(\s*[}\]])", r"\1", content)
            try:
                mat_data = json.loads(content)
            except json.JSONDecodeError as e:
                print(f"[ERROR] JSON decode error in {os.path.basename(mat_file)}: {e}")
                failed_files.append(os.path.basename(mat_file))
                continue

            modified = False
            for template_name, stages in material_props.items():
                lead    = material_match_prefix(template_name)
                actual  = next(
                    (k for k in mat_data if k.startswith(lead)), None
                )
                if not actual or "Stages" not in mat_data[actual]:
                    continue
                for stage_str, props in stages.items():
                    try:
                        idx = int(stage_str)
                    except (ValueError, TypeError) as _exc:
                        print(f"[WARNING] process_material_properties: {type(_exc).__name__}: {_exc}")
                        continue
                    if idx >= len(mat_data[actual]["Stages"]):
                        continue
                    if idx == 0 and stage0_is_vehicle_surface(
                            mat_data[actual]["Stages"], os.path.basename(dest_skin_folder)):
                        if props:
                            print(f"[DEBUG]   {actual}.Stages[0]: vehicle surface kept, "
                                  f"ignored saved {sorted(props)}")
                        continue
                    for k, v in props.items():
                        old = mat_data[actual]["Stages"][idx].get(k, "NOT_FOUND")
                        mat_data[actual]["Stages"][idx][k] = v
                        modified = True
                        print(f"[DEBUG]   ✓ {actual}.Stages[{idx}].{k}: {old} → {v}")

            if modified:
                with open(mat_file, "w", encoding="utf-8") as f:
                    json.dump(mat_data, f, indent=2, ensure_ascii=False)
                print(f"[DEBUG]   Saved {os.path.basename(mat_file)}")

        print("[DEBUG] ===== Material properties complete =====")

        if failed_files:
            print(f"[WARNING] process_material_properties: "
                  f"{len(failed_files)}/{len(mat_files)} materials.json file(s) "
                  f"could not be parsed and were left unmodified: "
                  f"{', '.join(failed_files)}")
            return False

        return True
    except Exception as e:
        import traceback
        print(f"[ERROR] process_material_properties: {e}")
        traceback.print_exc()
        return False


def process_jbeam_files(folder_path, dds_identifier, skin_display_name, author,
                        dds_prefix=None, carid=None, key_infix=""):
    if carid is None:
        carid = dds_prefix

    print(f"[DEBUG] process_jbeam_files: folder_path={folder_path!r} dds_identifier={dds_identifier!r} "
          f"skin_display_name={skin_display_name!r} author={author!r} dds_prefix={dds_prefix!r} "
          f"carid={carid!r}")

    processed = 0
    for root_dir, _, files in os.walk(folder_path):
        for file in files:
            if not file.endswith(".jbeam"):
                continue
            file_path = os.path.join(root_dir, file)
            print(f"[DEBUG] process_jbeam_files: processing {file_path!r}")
            with open(file_path, "r", encoding="utf-8") as f:
                content = with_carid(f.read(), carid) if carid else f.read()

            if dds_prefix:
                infix_opt = rf'((?:{re.escape(key_infix)}_)?)' if key_infix else '()'
                content = re.sub(
                    rf'"({re.escape(dds_prefix)}_skin_){infix_opt}\w*"(?=\s*:)',
                    lambda m: f'"{m.group(1)}{m.group(2)}{dds_identifier}"',
                    content,
                    flags=re.IGNORECASE,
                )
            else:
                content = re.sub(r'"([^"]+_skin_)SKINNAME\w*"', rf'"\g<1>{dds_identifier}"', content, flags=re.IGNORECASE)
            content = re.sub(r'_skin_SKINNAME\w*', f'_skin_{dds_identifier}', content, flags=re.IGNORECASE)
            content = re.sub(r'("globalSkin"\s*:\s*")[^"]*(")', rf'\g<1>{dds_identifier}\g<2>', content, flags=re.IGNORECASE)
            content = re.sub(r'("skinName"\s*:\s*")[^"]*(")', rf'\g<1>{dds_identifier}\g<2>', content, flags=re.IGNORECASE)

            def _extra(m):      return f'"{m.group(1)}{dds_identifier}"'
            def _extra_name(m): return f'{m.group(1)}{dds_identifier}"'
            content = re.sub(r'"([^"]*_extra\.skin\.)[^"]+"',           _extra,      content)
            content = re.sub(r'("name"\s*:\s*"[^"]*_extra\.skin\.)[^"]+"', _extra_name, content)
            content = re.sub(r'("mapTo"\s*:\s*"[^"]*_extra\.skin\.)[^"]+"',_extra_name, content)

            content = with_names(content, author, skin_display_name)

            with open(file_path, "w", encoding="utf-8") as f:
                f.write(content)
            processed += 1

    print(f"[DEBUG] process_jbeam_files: processed {processed} .jbeam file(s)")


def process_json_files(folder_path, vehicle_id, skin_folder_name, dds_filename, dds_identifier):
    print(f"[DEBUG] process_json_files: folder_path={folder_path!r} vehicle_id={vehicle_id!r} "
          f"skin_folder_name={skin_folder_name!r} dds_filename={dds_filename!r} "
          f"dds_identifier={dds_identifier!r}")
    processed = 0
    for root_dir, _, files in os.walk(folder_path):
        for file in files:
            if not file.endswith(".json") or file.startswith("info"):
                continue
            file_path = os.path.join(root_dir, file)
            print(f"[DEBUG] process_json_files: processing {file_path!r}")
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    raw = with_carid(f.read(), vehicle_id)
                data = json.loads(re.sub(r",(\s*[}\]])", r"\1", raw))

                for mat_key, mat_data in data.items():
                    if not isinstance(mat_data, dict):
                        continue
                    stages = mat_data.get("Stages", [])
                    index = skin_stage_index(stages)
                    if index < len(stages) and "baseColorMap" in stages[index]:
                        old = stages[index]["baseColorMap"]
                        new = f"vehicles/{vehicle_id}/{FOLDER_SIGN}/{dds_filename}"
                        stages[index]["baseColorMap"] = new
                        print(f"[DEBUG] Stage {index} baseColorMap [{mat_key}]: {old} → {new}")

                content = json.dumps(data, indent=2, ensure_ascii=False)
            except json.JSONDecodeError as e:
                print(f"[DEBUG] process_json_files: JSON parse failed for {file_path!r}: {e}, "
                      f"falling back to raw text substitution")
                content = raw

            content = _apply_skin_reference_regexes(content, dds_identifier)
            content = re.sub(r'/SKINNAME/', f'/{FOLDER_SIGN}/', content, flags=re.IGNORECASE)
            content = re.sub(r'_skin_SKINNAME(\.\w+)', f'_skin_{dds_identifier}\\1', content, flags=re.IGNORECASE)
            content = content.replace(FOLDER_SIGN, skin_folder_name)

            with open(file_path, "w", encoding="utf-8") as f:
                f.write(content)
            processed += 1

    print(f"[DEBUG] process_json_files: processed {processed} json file(s)")


def process_json_files_variant_dds(
    folder_path, vehicle_id, skin_folder_name,
    car_dds_filename,
    var_dds_filename,
    dds_identifier,
    car_skin_folder_name=None,
    variant_suffix="",
):
    car_folder   = car_skin_folder_name or skin_folder_name
    car_dds_path = f"vehicles/{vehicle_id}/{FOLDER_SIGN if car_folder == skin_folder_name else car_folder}/{car_dds_filename}"
    var_dds_path = f"vehicles/{vehicle_id}/{FOLDER_SIGN}/{var_dds_filename}"

    print(f"[DEBUG] process_json_files_variant_dds: folder_path={folder_path!r} "
          f"vehicle_id={vehicle_id!r} skin_folder_name={skin_folder_name!r} "
          f"car_dds_path={car_dds_path!r} var_dds_path={var_dds_path!r}")

    for root_dir, _, files in os.walk(folder_path):
        for file in files:
            if not file.endswith(".json") or file.startswith("info"):
                continue
            file_path = os.path.join(root_dir, file)
            print(f"[DEBUG] process_json_files_variant_dds: {file_path}")

            with open(file_path, "r", encoding="utf-8") as f:
                raw = with_carid(f.read(), vehicle_id)
            raw_clean = re.sub(r",(\s*[}\]])", r"\1", raw)

            try:
                data      = json.loads(raw_clean); parsed_ok = True
            except json.JSONDecodeError:
                print(f"[WARNING] JSON parse failed: {file_path}"); parsed_ok = False

            if parsed_ok:
                for mat_key, mat_data in data.items():
                    if not isinstance(mat_data, dict):
                        continue
                    stages = mat_data.get("Stages", [])
                    if len(stages) < 2 or not isinstance(stages[1], dict):
                        continue

                    is_var   = is_variant_material(vehicle_id, variant_suffix, mat_key)
                    dds_path = var_dds_path if is_var else car_dds_path
                    label    = "variant body" if is_var else "car body"

                    old = stages[1].get("baseColorMap", "")
                    stages[1]["baseColorMap"] = dds_path
                    print(f"[DEBUG]   '{mat_key}' ({label}) Stage[1].baseColorMap: {old} → {dds_path}")

                content = json.dumps(data, indent=2, ensure_ascii=False)
            else:
                content = raw

            content = _apply_skin_reference_regexes(content, dds_identifier)
            content = re.sub(r'/SKINNAME/', f'/{FOLDER_SIGN}/', content, flags=re.IGNORECASE)
            content = re.sub(r'_skin_SKINNAME(\.\w+)', f'_skin_{dds_identifier}\\1', content, flags=re.IGNORECASE)
            content = content.replace(FOLDER_SIGN, skin_folder_name)

            with open(file_path, "w", encoding="utf-8") as f:
                f.write(content)
            print(f"[DEBUG] Processed json (variant-DDS): {file_path}")


def _generate_variant_dds_skin(
    template_path,
    dest_skin_folder,
    base_carid,
    variant_suffix,
    skin,
    skin_folder,
    author,
    skin_id=None,
):
    dds_path_1 = skin["dds_path"]
    dds_path_2 = skin.get("dds_path_2", "")

    print(f"[DEBUG] _generate_variant_dds_skin: base_carid={base_carid!r} "
          f"variant_suffix={variant_suffix!r} skin_folder={skin_folder!r} "
          f"dds_path_1={dds_path_1!r} dds_path_2={dds_path_2!r}")

    if not dds_path_1:
        raise ValueError(f"Missing dds_path for variant skin '{skin['name']}'")
    if not dds_path_2:
        raise ValueError(f"Missing dds_path_2 (variant body DDS) for skin '{skin['name']}'")

    def _ignore_dds(d, f):
        return [x for x in f if x.lower().endswith(".dds")]

    if os.path.exists(dest_skin_folder):
        shutil.rmtree(dest_skin_folder)
    _reset_copy_dedup_cache(dest_skin_folder)
    shutil.copytree(template_path, dest_skin_folder, ignore=_ignore_dds)
    print(f"[DEBUG] Variant template copied: {dest_skin_folder}")

    dds_identifier = skin_id or sanitize_skin_id(skin["name"])
    car_fn = f"{base_carid}_skin_{dds_identifier}.dds"
    var_fn = f"{variant_suffix}_skin_{dds_identifier}.dds"

    car_fn = _copy_dedup(dds_path_1, dest_skin_folder, car_fn, color=True)
    var_fn = _copy_dedup(dds_path_2, dest_skin_folder, var_fn, color=True)
    print(f"[DEBUG] Copied car-body DDS  : {car_fn}")
    print(f"[DEBUG] Copied variant-body DDS: {var_fn}")

    process_jbeam_files(dest_skin_folder, dds_identifier, skin["name"], author,
                        dds_prefix=base_carid, key_infix=variant_suffix.lower())

    process_json_files_variant_dds(
        dest_skin_folder, base_carid, skin_folder,
        car_fn, var_fn, dds_identifier,
        variant_suffix=variant_suffix,
    )


MAX_TOTAL_LAYERS = 4

_DEFAULT_DETAIL_SCALE = (1500, 750)

_CUSTOM_LAYER_KEY_ORDER = [
    "diffuseMapUseUV",
    "clearCoatFactor",
    "clearCoatRoughnessFactor",
    "metallicFactor",
    "metallicMapUseUV",
    "normalMapUseUV",
    "opacityMapUseUV",
    "opacityDetailMapUseUV",
    "detailMapUseUV",
    "detailScale",
    "retroreflectivity",
    "roughnessFactor",
    "roughnessMapUseUV",
    "emissiveFactor",
    "emissiveIntensityNits",
    "emissiveIgnoreExposure",
    "emissiveMapUseUV",
    "instanceDiffuse",
    "instanceEmissive",
    "colorPaletteMapUseUV",
    "baseColorMap",
    "colorPaletteMap",
    "normalMap",
    "opacityMap",
    "opacityDetailMap",
    "roughnessMap",
    "roughnessDetailMap",
    "metallicMap",
    "metallicDetailMap",
    "emissiveMap",
]


def _existing_stage_count(mat_data: dict) -> int:
    count = 0
    for mat_val in mat_data.values():
        if isinstance(mat_val, dict):
            if isinstance(mat_val.get("Stages", []), list):
                count = max(count, _active_stage_count(mat_val))
    print(f"[DEBUG] _existing_stage_count: -> {count}")
    return count


def get_max_custom_layers(dest_skin_folder: str) -> int:
    highest = 0
    for root, _, files in os.walk(dest_skin_folder):
        for fn in files:
            if fn.endswith(".materials.json") or fn == "materials.json":
                fp = os.path.join(root, fn)
                try:
                    with open(fp, "r", encoding="utf-8") as fh:
                        raw = fh.read()
                    raw_clean = re.sub(r",(\s*[}\]])", r"\1", raw)
                    mat_data = json.loads(raw_clean)
                except (json.JSONDecodeError, OSError) as e:
                    print(f"[DEBUG] get_max_custom_layers: could not parse {fp!r}: {e}")
                    continue
                file_count = _existing_stage_count(mat_data)
                print(f"[DEBUG] get_max_custom_layers: {fp} -> {file_count} stage(s)")
                highest = max(highest, file_count)
    if highest == 0:
        highest = 2
        print(f"[DEBUG] get_max_custom_layers: no readable materials.json, defaulting highest={highest}")
    result = max(0, MAX_TOTAL_LAYERS - highest)
    print(f"[DEBUG] get_max_custom_layers: dest_skin_folder={dest_skin_folder!r} "
          f"highest={highest} -> {result}")
    return result


def get_max_window_custom_layers(
    base_carid: str,
    material_name: Optional[str] = None,
) -> int:
    materials, others = _load_glass_materials(base_carid)
    if material_name:
        materials = {**others, **materials}
    if not materials:
        return 0

    capacities = []
    for candidate_name, material in materials.items():
        if material_name and candidate_name != material_name:
            continue
        stages = material.get("Stages")
        if not isinstance(stages, list) or not stages:
            continue
        active_layers = _active_stage_count(material)
        capacities.append(max(0, MAX_TOTAL_LAYERS - active_layers))
        print(f"[DEBUG] get_max_window_custom_layers: {candidate_name!r} "
              f"active={active_layers} capacity={capacities[-1]}")

    result = min(capacities) if capacities else 0
    print(f"[DEBUG] get_max_window_custom_layers: base_carid={base_carid!r} "
          f"material_name={material_name!r} "
          f"-> {result}")
    return result


def _copy_layer_textures(layer: dict, layer_idx: int, base_carid: str,
                          skin_folder: str, dest_skin_folder: str,
                          skin_id: str, variant_suffix: str = ""):
    is_colorable = bool(layer.get("is_colorable"))
    prefix = f"{skin_id}_layer{layer_idx}"
    print(f"[DEBUG] _copy_layer_textures: layer_idx={layer_idx} base_carid={base_carid!r} "
          f"skin_id={skin_id!r} variant_suffix={variant_suffix!r} is_colorable={is_colorable}")

    def _dest_ref(fn):
        return f"vehicles/{base_carid}/{skin_folder}/{fn}"

    if is_colorable:
        dm_src = layer.get("data_map_path", "")
        pm_src = layer.get("color_map_path", "")
        if not dm_src or not pm_src:
            print(f"[WARNING] custom layer {layer_idx}: missing colorable body texture(s)")
            return None, None, is_colorable
        dm_fn = f"{prefix}_b.color.png"
        pm_fn = f"{prefix}_cp.color.png"
        dm_fn = _copy_dedup(dm_src, dest_skin_folder, dm_fn, base=True)
        pm_fn = _copy_dedup(pm_src, dest_skin_folder, pm_fn)
        ref_body = (_dest_ref(dm_fn), _dest_ref(pm_fn))
        print(f"[DEBUG] _copy_layer_textures: colorable ref_body={ref_body}")

        ref_variant = ref_body
        if variant_suffix:
            dm_src_2 = layer.get("data_map_path_2", "")
            pm_src_2 = layer.get("color_map_path_2", "")
            if dm_src_2 and pm_src_2:
                dm_fn_2 = f"{prefix}_{variant_suffix}_b.color.png"
                pm_fn_2 = f"{prefix}_{variant_suffix}_cp.color.png"
                dm_fn_2 = _copy_dedup(dm_src_2, dest_skin_folder, dm_fn_2, base=True)
                pm_fn_2 = _copy_dedup(pm_src_2, dest_skin_folder, pm_fn_2)
                ref_variant = (_dest_ref(dm_fn_2), _dest_ref(pm_fn_2))
                print(f"[DEBUG] _copy_layer_textures: colorable ref_variant={ref_variant}")
        return ref_body, ref_variant, is_colorable

    else:
        dds_src = layer.get("dds_path", "")
        if not dds_src:
            print(f"[WARNING] custom layer {layer_idx}: missing base texture")
            return None, None, is_colorable
        dds_fn = f"{prefix}.dds"
        dds_fn = _copy_dedup(dds_src, dest_skin_folder, dds_fn, color=True)
        ref_body = _dest_ref(dds_fn)
        print(f"[DEBUG] _copy_layer_textures: dds ref_body={ref_body}")

        ref_variant = ref_body
        if variant_suffix:
            dds_src_2 = layer.get("dds_path_2", "")
            if dds_src_2:
                dds_fn_2 = f"{prefix}_{variant_suffix}.dds"
                dds_fn_2 = _copy_dedup(dds_src_2, dest_skin_folder, dds_fn_2, color=True)
                ref_variant = _dest_ref(dds_fn_2)
                print(f"[DEBUG] _copy_layer_textures: dds ref_variant={ref_variant}")
        return ref_body, ref_variant, is_colorable


def _copy_layer_opacity(layer: dict, layer_idx: int, base_carid: str,
                         skin_folder: str, dest_skin_folder: str,
                         skin_id: str, variant_suffix: str = ""):
    prefix = f"{skin_id}_layer{layer_idx}"
    print(f"[DEBUG] _copy_layer_opacity: layer_idx={layer_idx} base_carid={base_carid!r} "
          f"variant_suffix={variant_suffix!r}")

    def _dest_ref(fn):
        return f"vehicles/{base_carid}/{skin_folder}/{fn}"

    mask_src = layer.get("opacity_map_path", "")
    if not mask_src:
        print("[DEBUG] _copy_layer_opacity: no opacity_map_path, returning (None, None)")
        return None, None

    mask_fn = f"{prefix}_opacity.png"
    mask_fn = _copy_dedup(mask_src, dest_skin_folder, mask_fn)
    ref_body = _dest_ref(mask_fn)
    print(f"[DEBUG] _copy_layer_opacity: ref_body={ref_body}")

    ref_variant = ref_body
    if variant_suffix:
        mask_src_2 = layer.get("opacity_map_path_2", "")
        if mask_src_2:
            mask_fn_2 = f"{prefix}_{variant_suffix}_opacity.png"
            mask_fn_2 = _copy_dedup(mask_src_2, dest_skin_folder, mask_fn_2)
            ref_variant = _dest_ref(mask_fn_2)
            print(f"[DEBUG] _copy_layer_opacity: ref_variant={ref_variant}")
    return ref_body, ref_variant


_DETAIL_MAP_EXTS = (".dds", ".png")


def _detail_ext(src: str) -> str:
    ext = os.path.splitext(src)[1].lower()
    return ext if ext in _DETAIL_MAP_EXTS else ".png"


def _copy_layer_map(layer: dict, layer_idx: int, base_carid: str,
                     skin_folder: str, dest_skin_folder: str,
                     skin_id: str, path_key: str, suffix: str,
                     variant_suffix: str = "", keep_ext: bool = False):
    prefix = f"{skin_id}_layer{layer_idx}"
    print(f"[DEBUG] _copy_layer_map: layer_idx={layer_idx} path_key={path_key!r} "
          f"suffix={suffix!r} variant_suffix={variant_suffix!r} keep_ext={keep_ext}")

    def _dest_ref(fn):
        return f"vehicles/{base_carid}/{skin_folder}/{fn}"

    src = layer.get(path_key, "")
    if not src:
        print(f"[DEBUG] _copy_layer_map: no {path_key!r}, returning (None, None)")
        return None, None

    ext = _detail_ext(src) if keep_ext else ".png"
    fn = f"{prefix}_{suffix}{ext}"
    fn = _copy_dedup(src, dest_skin_folder, fn)
    ref_body = _dest_ref(fn)
    print(f"[DEBUG] _copy_layer_map: ref_body={ref_body}")

    ref_variant = ref_body
    if variant_suffix:
        src_2 = layer.get(f"{path_key}_2", "")
        if src_2:
            ext_2 = _detail_ext(src_2) if keep_ext else ".png"
            fn_2 = f"{prefix}_{variant_suffix}_{suffix}{ext_2}"
            fn_2 = _copy_dedup(src_2, dest_skin_folder, fn_2)
            ref_variant = _dest_ref(fn_2)
            print(f"[DEBUG] _copy_layer_map: ref_variant={ref_variant}")
    return ref_body, ref_variant


def _copy_layer_normal(layer: dict, layer_idx: int, base_carid: str,
                        skin_folder: str, dest_skin_folder: str,
                        skin_id: str, variant_suffix: str = ""):
    prefix = f"{skin_id}_layer{layer_idx}"
    print(f"[DEBUG] _copy_layer_normal: layer_idx={layer_idx} variant_suffix={variant_suffix!r}")

    def _dest_ref(fn):
        return f"vehicles/{base_carid}/{skin_folder}/{fn}"

    src = layer.get("normal_map_path", "")
    if not src:
        print("[DEBUG] _copy_layer_normal: no normal_map_path, returning (None, None)")
        return None, None

    fn = f"{prefix}_normal.normal.png"
    fn = _copy_dedup(src, dest_skin_folder, fn)
    ref_body = _dest_ref(fn)
    print(f"[DEBUG] _copy_layer_normal: ref_body={ref_body}")

    ref_variant = ref_body
    if variant_suffix:
        src_2 = layer.get("normal_map_path_2", "")
        if src_2:
            fn_2 = f"{prefix}_{variant_suffix}_normal.normal.png"
            fn_2 = _copy_dedup(src_2, dest_skin_folder, fn_2)
            ref_variant = _dest_ref(fn_2)
            print(f"[DEBUG] _copy_layer_normal: ref_variant={ref_variant}")
    return ref_body, ref_variant


def _copy_layer_emissive(layer: dict, layer_idx: int, base_carid: str,
                          skin_folder: str, dest_skin_folder: str,
                          skin_id: str, variant_suffix: str = ""):
    prefix = f"{skin_id}_layer{layer_idx}"
    print(f"[DEBUG] _copy_layer_emissive: layer_idx={layer_idx} variant_suffix={variant_suffix!r}")

    def _dest_ref(fn):
        return f"vehicles/{base_carid}/{skin_folder}/{fn}"

    em_src = layer.get("emissive_dds_path", "")
    if not em_src:
        print("[DEBUG] _copy_layer_emissive: no emissive_dds_path, returning (None, None)")
        return None, None

    em_fn = _glow_file_name(f"{prefix}_emissive", em_src)
    em_fn = _copy_dedup(em_src, dest_skin_folder, em_fn, color=True)
    ref_body = _dest_ref(em_fn)
    print(f"[DEBUG] _copy_layer_emissive: ref_body={ref_body}")

    ref_variant = ref_body
    if variant_suffix:
        em_src_2 = layer.get("emissive_dds_path_2", "")
        if em_src_2:
            em_fn_2 = _glow_file_name(f"{prefix}_{variant_suffix}_emissive", em_src_2)
            em_fn_2 = _copy_dedup(em_src_2, dest_skin_folder, em_fn_2, color=True)
            ref_variant = _dest_ref(em_fn_2)
            print(f"[DEBUG] _copy_layer_emissive: ref_variant={ref_variant}")
    return ref_body, ref_variant


def _norm_factor(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        result = int(value) if value == int(value) else value
        return result
    return value


def _parse_detail_scale(value):
    if value is None:
        return None
    parts = None
    if isinstance(value, (list, tuple)):
        parts = list(value)
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        parts = [value, value]
    elif isinstance(value, str):
        txt = value.strip().strip("[]()")
        if not txt:
            return None
        parts = [p for p in re.split(r"[,\s;xX]+", txt) if p]
    if not parts:
        return None
    if len(parts) == 1:
        parts = [parts[0], parts[0]]
    if len(parts) != 2:
        print(f"[WARNING] _parse_detail_scale: expected 2 values, got {value!r}")
        return None
    try:
        nums = [float(p) for p in parts]
    except (TypeError, ValueError):
        print(f"[WARNING] _parse_detail_scale: non-numeric value {value!r}")
        return None
    if any(n <= 0 for n in nums):
        print(f"[WARNING] _parse_detail_scale: scale must be > 0, got {value!r}")
        return None
    return [int(n) if n == int(n) else n for n in nums]


def _is_generated_window_split_mod(root: str, base_carid: str) -> bool:
    try:
        def generated(name):
            name = name.casefold()
            return name.startswith("bss_window_") and name.endswith(".materials.json")

        if os.path.isdir(root):
            folder = os.path.join(root, "vehicles", base_carid)
            return os.path.isdir(folder) and any(map(generated, os.listdir(folder)))
        with zipfile.ZipFile(root) as archive:
            return any(
                generated(name.replace("\\", "/").rsplit("/", 1)[-1])
                for name in archive.namelist()
            )
    except (OSError, zipfile.BadZipFile):
        return False


_without_mods_folder = threading.local()


@contextlib.contextmanager
def without_mods_folder():
    _without_mods_folder.on = True
    try:
        yield
    finally:
        _without_mods_folder.on = False


def _installed_vehicle_mod_roots(mods_folder: str, base_carid: str) -> list[str]:
    if not mods_folder or not os.path.isdir(mods_folder) or getattr(_without_mods_folder, "on", False):
        return []

    roots: list[str] = []
    seen: set[str] = set()
    links = mod_output.current()
    replaced = links.replaces if links else ""

    def goes(root: str) -> bool:
        return (bool(replaced) and os.path.basename(root).casefold() == os.path.basename(replaced).casefold()
                and os.path.samefile(root, replaced))

    def add_root(root: str) -> None:
        if goes(root):
            return
        if _is_generated_window_split_mod(root, base_carid):
            print(f"[DEBUG] _installed_vehicle_mod_roots: skipping generated window-split mod {root!r}")
            return
        normalized = os.path.normcase(os.path.abspath(root))
        if normalized not in seen:
            seen.add(normalized)
            roots.append(root)

    def has_vehicle_folder(root: str) -> bool:
        return os.path.isdir(os.path.join(root, "vehicles", base_carid))

    if has_vehicle_folder(mods_folder):
        add_root(mods_folder)

    try:
        entries = list(os.scandir(mods_folder))
    except OSError as exc:
        print(f"[WARNING] _installed_vehicle_mod_roots: cannot scan {mods_folder!r}: {exc}")
        return roots

    for entry in entries:
        if entry.is_dir(follow_symlinks=False):
            if entry.name.casefold() != "unpacked" and has_vehicle_folder(entry.path):
                add_root(entry.path)
            continue
        if not entry.is_file(follow_symlinks=False) or not entry.name.casefold().endswith(".zip"):
            continue
        if goes(entry.path):
            continue
        try:
            if not zipfile.is_zipfile(entry.path):
                continue
            with zipfile.ZipFile(entry.path) as archive:
                has_vehicle = any(
                    name.replace("\\", "/").casefold().startswith(
                        f"vehicles/{base_carid.casefold()}/"
                    )
                    for name in archive.namelist()
                )
            if has_vehicle:
                add_root(entry.path)
        except (OSError, zipfile.BadZipFile) as exc:
            print(f"[WARNING] _installed_vehicle_mod_roots: cannot inspect {entry.path!r}: {exc}")

    unpacked = os.path.join(mods_folder, "unpacked")
    if os.path.isdir(unpacked):
        for current, directories, _files in os.walk(unpacked):
            for vehicle_dir in [
                name for name in directories if name.casefold() == "vehicles"
            ]:
                if has_vehicle_folder(current):
                    add_root(current)
                directories.remove(vehicle_dir)

    return roots


def _create_vehicle_vfs(base_carid: str):
    from core.model_preview.variants import added_mod_roots, default_roots
    from core.model_preview.vehicle_fs import VehicleFS
    from core.settings import get_beamng_install_path, get_mods_folder_path

    install_path = get_beamng_install_path()
    content_dir = os.path.join(install_path, "content") if install_path else ""
    if not os.path.isdir(content_dir):
        content_dir = ""
    extra_roots = added_mod_roots(base_carid)
    extra_roots.extend(
        _installed_vehicle_mod_roots(get_mods_folder_path(), base_carid)
    )
    unique_roots = []
    seen_roots = set()
    for root in extra_roots:
        normalized = os.path.normcase(os.path.abspath(root))
        if normalized not in seen_roots:
            seen_roots.add(normalized)
            unique_roots.append(root)
    roots = default_roots(
        base_carid,
        content_dir=content_dir,
        extra_roots=unique_roots,
    )
    if not roots:
        raise FileNotFoundError(
            f"No BeamNG vehicle files found for '{base_carid}'."
        )
    return VehicleFS(roots)


def _read_material_file(raw: bytes) -> Optional[dict]:
    text = raw.decode("utf-8-sig", errors="replace")
    try:
        data = json.loads(re.sub(r",(\s*[}\]])", r"\1", text))
    except ValueError:
        from core.model_preview.jbeam_reader import parse_loose_json
        data = parse_loose_json(text)
    return data if isinstance(data, dict) else None


def _load_window_materials(base_carid: str) -> dict[str, dict]:
    return _load_glass_materials(base_carid)[0]


def _load_glass_materials(base_carid: str) -> tuple[dict[str, dict], dict[str, dict]]:
    from core.window_targets import (
        _names_window, borrowed_windows, breaking_window_materials, is_translucent,
        is_window_material, shape_meshes, vehicle_shapes,
    )

    try:
        vfs = _create_vehicle_vfs(base_carid)
    except (ImportError, OSError, ValueError) as exc:
        print(f"[WARNING] _load_window_materials: vehicle sources unavailable: {exc}")
        return {}, {}
    try:
        dae_paths = vehicle_shapes(vfs, base_carid)
        borrowed = borrowed_windows(vfs, base_carid)
        jbeam_paths = vfs.files(f"vehicles/{base_carid}/", ".jbeam")
        material_paths = [
            path for path in vfs.files("vehicles/", "materials.json")
            if path.casefold().endswith(("/materials.json", ".materials.json"))
        ]
        cache_key = (
            base_carid.casefold(),
            tuple(
                os.path.normcase(os.path.abspath(root))
                for root in vfs.roots
            ),
            tuple(vfs.stamps([*dae_paths, *borrowed, *material_paths, *jbeam_paths])),
        )
        if cache_key in _window_material_cache:
            return _window_material_cache[cache_key]

        candidates: dict[str, set[tuple]] = {}
        parsed_daes = 0
        for vpath in dae_paths:
            meshes = shape_meshes(vfs, vpath)
            parsed_daes += bool(meshes)
            for mesh in meshes:
                candidates.setdefault(mesh["material"].casefold(), set()).add(
                    (mesh["node_name"], mesh["parents"])
                )
        for vpath, names in borrowed.items():
            for mesh in shape_meshes(vfs, vpath):
                if mesh["node_name"].casefold() in names:
                    candidates.setdefault(mesh["material"].casefold(), set()).add(
                        (mesh["node_name"], mesh["parents"])
                    )
        breaking = breaking_window_materials(
            (vfs.read(path).decode("utf-8-sig", errors="replace") for path in jbeam_paths),
            base_carid,
        )

        roots_by_priority = {
            os.path.normcase(os.path.abspath(root)): index
            for index, root in enumerate(vfs.roots)
        }
        dae_directories = {
            path.rsplit("/", 1)[0].casefold() + "/"
            for path in dae_paths
        }

        def material_file_priority(vpath: str) -> tuple[int, int, str]:
            root = vfs.stamp(vpath)[0]
            root_rank = roots_by_priority.get(os.path.normcase(os.path.abspath(root)), -1)
            low = vpath.casefold()
            directory = low.rsplit("/", 1)[0] + "/"
            if directory in dae_directories:
                scope_rank = 3
            elif low.startswith(f"vehicles/{base_carid.casefold()}/"):
                scope_rank = 2
            elif low.startswith("vehicles/common/"):
                scope_rank = 1
            else:
                scope_rank = 0
            return root_rank, scope_rank, low

        definitions: dict[str, dict] = {}
        others: dict[str, dict] = {}
        source_priority: dict[str, tuple[int, int, str]] = {}
        fallback_to_scoped_names = not dae_paths or parsed_daes == 0
        for vpath in sorted(material_paths, key=material_file_priority):
            in_fallback_scope = vpath.casefold().startswith(
                (f"vehicles/{base_carid.casefold()}/", f"vehicles/common/{base_carid.casefold()}/")
            )
            if fallback_to_scoped_names and not candidates and not in_fallback_scope:
                continue
            file_cache_key = vfs.stamp(vpath)
            if file_cache_key in _window_material_file_cache:
                data = _window_material_file_cache[file_cache_key]
            else:
                try:
                    data = _read_material_file(vfs.read(vpath))
                except (OSError, KeyError, ValueError, IndexError, TypeError) as exc:
                    print(f"[WARNING] _load_window_materials: could not read {vpath!r}: {exc}")
                    data = None
                if len(_window_material_file_cache) >= 512:
                    _window_material_file_cache.clear()
                _window_material_file_cache[file_cache_key] = data
            if not isinstance(data, dict):
                continue
            priority = material_file_priority(vpath)
            for key, definition in data.items():
                if not isinstance(definition, dict):
                    continue
                aliases = {
                    value.casefold()
                    for value in (key, definition.get("name"), definition.get("mapTo"))
                    if isinstance(value, str) and value
                }
                if any(".skin." in alias or "_skin_" in alias for alias in aliases):
                    continue

                matched_names = {
                    candidate for candidate in candidates
                    if any(
                        candidate == alias or candidate.startswith(alias + ".")
                        for alias in aliases
                    )
                }
                if matched_names:
                    meshes = set().union(*(candidates[name] for name in matched_names))
                elif fallback_to_scoped_names and in_fallback_scope:
                    meshes = set()
                else:
                    continue
                window_match = any(
                    is_window_material(alias, definition, meshes, base_carid, alias in breaking)
                    for alias in aliases
                )
                if not window_match and not (
                    isinstance(definition.get("Stages"), list) and definition["Stages"]
                    and (is_translucent(definition) or any(map(_names_window, aliases)))
                ):
                    continue

                source_name = definition.get("mapTo") or definition.get("name") or key
                if not isinstance(source_name, str) or not source_name:
                    continue
                source_key = source_name.casefold()
                if priority >= source_priority.get(source_key, (-1, -1, "")):
                    definitions.pop(source_name, None)
                    others.pop(source_name, None)
                    (definitions if window_match else others)[source_name] = definition
                    source_priority[source_key] = priority

        if len(_window_material_cache) >= 32:
            _window_material_cache.clear()
        _window_material_cache[cache_key] = definitions, others
    finally:
        vfs.close()

    print(f"[DEBUG] _load_window_materials: found {len(definitions)} window material(s) for {base_carid!r}")
    return definitions, others


def _skin_material_ending(mat_data: dict) -> str:
    for key in mat_data:
        match = re.fullmatch(r".+\.(skin\w*)\.[^.]+", key)
        if match:
            return match.group(1)
    return "skin"


def _window_skin_material(material_name: str, source_definition: dict) -> dict:
    definition = copy.deepcopy(source_definition)
    definition.pop("persistentId", None)
    definition["name"] = definition["mapTo"] = material_name
    return definition


def _active_stage_count(material: dict) -> int:
    active_layers = material.get("activeLayers")
    stages = material.get("Stages", [])
    if isinstance(active_layers, int) and not isinstance(active_layers, bool):
        return min(max(active_layers, 0), len(stages))
    return sum(
        1 for stage in stages
        if isinstance(stage, dict) and any(value is not None for value in stage.values())
    )


def _build_layer_stage(layer: dict, base_color_ref, opacity_ref, emissive_ref,
                        roughness_ref=None, metallic_ref=None, normal_ref=None,
                        opacity_detail_ref=None, roughness_detail_ref=None,
                        metallic_detail_ref=None, detail_scale_key="detail_scale",
                        skin_uv_set=None) -> dict:
    is_colorable = bool(layer.get("is_colorable"))
    print(f"[DEBUG] _build_layer_stage: is_colorable={is_colorable} "
          f"has_opacity={bool(opacity_ref)} has_normal={bool(normal_ref)} "
          f"has_roughness={bool(roughness_ref)} has_metallic={bool(metallic_ref)} "
          f"has_opacity_detail={bool(opacity_detail_ref)} "
          f"has_roughness_detail={bool(roughness_detail_ref)} "
          f"has_metallic_detail={bool(metallic_detail_ref)} "
          f"glowing={bool(layer.get('glowing'))}")

    stage = {
        "clearCoatFactor":         _norm_factor(layer.get("clear_coat_factor", 0.4)),
        "clearCoatRoughnessFactor": _norm_factor(layer.get("clear_coat_roughness_factor", 0.1)),
        "metallicFactor":          _norm_factor(layer.get("metallic_factor", 0.0)),
        "roughnessFactor":         _norm_factor(layer.get("roughness_factor", 0.45)),
        "retroreflectivity":       _norm_factor(layer.get("retroreflectivity", 0.0)),
    }

    if is_colorable:
        data_ref, palette_ref = base_color_ref
        stage["baseColorMap"]         = data_ref
        stage["colorPaletteMap"]      = palette_ref
        stage["colorPaletteMapUseUV"] = 1
    else:
        stage["baseColorMap"] = base_color_ref

    use_secondary_uv = layer.get("diffuse_map_use_uv", False)
    if skin_uv_set == 1 and not use_secondary_uv:
        print("[DEBUG] _build_layer_stage: the skin stage samples UV set 1; "
              "the layer follows it (secondary UV toggle was off)")
        use_secondary_uv = True
    if use_secondary_uv:
        stage["diffuseMapUseUV"] = 1

    if opacity_ref:
        stage["opacityMap"] = opacity_ref
        if use_secondary_uv:
            stage["opacityMapUseUV"] = 1

    if normal_ref:
        stage["normalMap"]      = normal_ref
        stage["normalMapUseUV"] = 1

    if roughness_ref:
        stage["roughnessMap"]      = roughness_ref
        stage["roughnessMapUseUV"] = 1

    if metallic_ref:
        stage["metallicMap"]      = metallic_ref
        stage["metallicMapUseUV"] = 1

    if opacity_detail_ref:
        stage["opacityDetailMap"] = opacity_detail_ref
        if use_secondary_uv:
            stage["opacityDetailMapUseUV"] = 1

    if roughness_detail_ref:
        stage["roughnessDetailMap"] = roughness_detail_ref

    if metallic_detail_ref:
        stage["metallicDetailMap"] = metallic_detail_ref

    if opacity_detail_ref or roughness_detail_ref or metallic_detail_ref:
        if use_secondary_uv:
            stage["detailMapUseUV"] = 1
        scale = _parse_detail_scale(layer.get(detail_scale_key))
        if scale is None:
            scale = list(_DEFAULT_DETAIL_SCALE)
            print(f"[DEBUG] _build_layer_stage: no valid {detail_scale_key}, using default {scale}")
        stage["detailScale"] = scale

    if layer.get("glowing") and emissive_ref:
        stage.update(glow_stage_fields(layer, emissive_ref, use_secondary_uv))

    ordered = {k: stage[k] for k in _CUSTOM_LAYER_KEY_ORDER if k in stage}
    ordered.update({k: v for k, v in stage.items() if k not in ordered})
    print(f"[DEBUG] _build_layer_stage: built stage with keys={list(ordered.keys())}")
    return ordered


def _skin_uv_set(stage) -> int | None:
    return 1 if uses_second_uv(stage) else None


def _skin_paint_mask(stage) -> dict | None:
    mask = stage.get("opacityMap") if isinstance(stage, dict) else None
    if not isinstance(mask, str) or not mask.strip():
        return None
    return {"map": mask, "use_uv": stage.get("opacityMapUseUV")}


def _mask_layer_to_paint(stage: dict, paint_mask: dict | None, mat_key: str, idx: int) -> None:
    if not paint_mask:
        return
    if stage.get("opacityDetailMap"):
        print(f"[DEBUG]   layer {idx} on '{mat_key}' has its own opacity detail map; "
              f"paint mask not added")
        return
    scale = stage.get("detailScale")
    if (stage.get("roughnessDetailMap") or stage.get("metallicDetailMap")) and scale not in (None, [1, 1], [1.0, 1.0]):
        print(f"[DEBUG]   layer {idx} on '{mat_key}' uses tiled detail maps (detailScale {scale}); "
              f"paint mask not added")
        return
    stage["opacityDetailMap"] = paint_mask["map"]
    if paint_mask.get("use_uv"):
        stage["opacityDetailMapUseUV"] = paint_mask["use_uv"]
    else:
        stage.pop("opacityDetailMapUseUV", None)
    stage["detailScale"] = [1, 1]


def _inject_custom_layers(
    skin_data,
    base_carid,
    skin_folder,
    dest_skin_folder,
    variant_suffix="",
    window_target_materials=None,
    window_inside_materials=None,
    skin_id="",
    all_window_materials=None,
    pane_materials=None,
):
    layers = skin_data.get("custom_layers") or []
    if not layers:
        print("[DEBUG] _inject_custom_layers: no custom_layers for skin, skipping")
        return True

    window_inside_materials = window_inside_materials or {}
    layers = list(layers)
    for original in list(layers):
        if original.get("apply_to_glass") and original.get("glass_inside_mode") == "custom":
            inside_layer = dict(original)
            inside_layer.update(
                dds_path=original.get("inside_dds_path", ""),
                opacity_map_path=original.get("inside_opacity_map_path", ""),
                glass_inside_mode="inside",
                _glass_inside=True,
                glowing=False,
            )
            for stale in ("dds_path_2", "opacity_map_path_2"):
                inside_layer.pop(stale, None)
            if original.get("inside_material_mode") == "independent":
                inside_layer.update(original.get("inside_factors") or {})
                for outside_key, inside_key in (
                    ("roughness_map_path", "inside_roughness_map_path"),
                    ("metallic_map_path", "inside_metallic_map_path"),
                    ("normal_map_path", "inside_normal_map_path"),
                ):
                    inside_layer[outside_key] = original.get(inside_key, "")
                for stale in ("factors_preset", "factors_preset_source"):
                    inside_layer.pop(stale, None)
            layers.append(inside_layer)

    skin_id = skin_id or sanitize_skin_id(skin_data.get("name", ""))
    is_variant = bool(variant_suffix)
    window_layer_indexes = [
        idx for idx, layer in enumerate(layers)
        if layer.get("apply_to_glass")
    ]
    window_materials = (
        dict(_load_window_materials(base_carid)) if window_layer_indexes else {}
    )
    window_target_materials = window_target_materials or {}
    pane_materials = pane_materials or {}
    if window_layer_indexes:
        window_materials.update(dict.fromkeys(pane_materials))
    if window_layer_indexes and not window_materials:
        raise FileNotFoundError(
            f"No compatible window material found for '{base_carid}'. "
            "Check that its vehicle or mod files use BeamNG's standard "
            "vehicles/<vehicle-id> layout. Vehicles without a separate "
            "window material cannot use window artwork."
        )
    for idx in window_layer_indexes:
        layer = layers[idx]
        target_key = layer.get("glass_target")
        if layer.get("_glass_inside"):
            if not target_key or target_key not in window_inside_materials:
                raise ValueError(
                    f"Window artwork layer {idx + 1} has no inside pane for its custom "
                    "inside artwork."
                )
        elif target_key and target_key not in window_target_materials:
            raise ValueError(
                f"Window artwork layer {idx + 1} has an unavailable glass mesh target."
            )
        if layer.get("is_colorable"):
            raise ValueError(f"Window artwork layer {idx + 1} must use a DDS texture, not a colorable map.")
        if not layer.get("opacity_map_path"):
            raise ValueError(f"Window artwork layer {idx + 1} needs an opacity map.")

    print(f"[DEBUG] _inject_custom_layers: base_carid={base_carid!r} skin_id={skin_id!r} "
          f"layer_count={len(layers)} is_variant={is_variant} variant_suffix={variant_suffix!r}")

    per_layer_refs = []
    for idx, layer in enumerate(layers):
        base_body, base_var, is_colorable = _copy_layer_textures(
            layer, idx, base_carid, skin_folder, dest_skin_folder, skin_id, variant_suffix
        )
        if base_body is None:
            print(f"[WARNING] _inject_custom_layers: skipping layer {idx} — no base texture")
            per_layer_refs.append(None)
            continue
        opacity_body, opacity_var = _copy_layer_opacity(
            layer, idx, base_carid, skin_folder, dest_skin_folder, skin_id, variant_suffix
        )
        roughness_body, roughness_var = _copy_layer_map(
            layer, idx, base_carid, skin_folder, dest_skin_folder, skin_id,
            "roughness_map_path", "roughness", variant_suffix
        )
        metallic_body, metallic_var = _copy_layer_map(
            layer, idx, base_carid, skin_folder, dest_skin_folder, skin_id,
            "metallic_map_path", "metallic", variant_suffix
        )
        opacity_detail_body, opacity_detail_var = _copy_layer_map(
            layer, idx, base_carid, skin_folder, dest_skin_folder, skin_id,
            "opacity_detail_map_path", "opacity_detail.data", variant_suffix,
            keep_ext=True
        )
        roughness_detail_body, roughness_detail_var = _copy_layer_map(
            layer, idx, base_carid, skin_folder, dest_skin_folder, skin_id,
            "roughness_detail_map_path", "roughness_detail.data", variant_suffix,
            keep_ext=True
        )
        metallic_detail_body, metallic_detail_var = _copy_layer_map(
            layer, idx, base_carid, skin_folder, dest_skin_folder, skin_id,
            "metallic_detail_map_path", "metallic_detail.data", variant_suffix,
            keep_ext=True
        )
        normal_body, normal_var = _copy_layer_normal(
            layer, idx, base_carid, skin_folder, dest_skin_folder, skin_id, variant_suffix
        )
        emissive_body, emissive_var = (None, None)
        if layer.get("glowing"):
            emissive_body, emissive_var = _copy_layer_emissive(
                layer, idx, base_carid, skin_folder, dest_skin_folder, skin_id, variant_suffix
            )
            if not emissive_body:
                print(f"[WARNING] _inject_custom_layers: layer {idx} has glowing enabled "
                      f"but no emissive map — glow skipped for this layer")

        per_layer_refs.append({
            "body":    (base_body, opacity_body, emissive_body, roughness_body, metallic_body, normal_body,
                        opacity_detail_body, roughness_detail_body, metallic_detail_body),
            "variant": (base_var if is_variant else base_body,
                        opacity_var if is_variant else opacity_body,
                        emissive_var if is_variant else emissive_body,
                        roughness_var if is_variant else roughness_body,
                        metallic_var if is_variant else metallic_body,
                        normal_var if is_variant else normal_body,
                        opacity_detail_var if is_variant else opacity_detail_body,
                        roughness_detail_var if is_variant else roughness_detail_body,
                        metallic_detail_var if is_variant else metallic_detail_body),
        })

    mat_files = []
    for root, _, files in os.walk(dest_skin_folder):
        for fn in files:
            if fn.endswith(".materials.json") or fn == "materials.json":
                mat_files.append(os.path.join(root, fn))

    print(f"[DEBUG] _inject_custom_layers: found {len(mat_files)} materials.json file(s), "
          f"per_layer_refs prepared for {sum(1 for r in per_layer_refs if r)} of "
          f"{len(per_layer_refs)} layer(s)")

    if not mat_files:
        print(f"[WARNING] _inject_custom_layers: no .materials.json in {dest_skin_folder}")
        if window_layer_indexes:
            raise FileNotFoundError(
                f"Window artwork cannot be added for '{base_carid}': "
                "the skin template has no materials.json file."
            )
        return False

    failed_files = []

    applied_window_layers: set[int] = set()
    window_materials_added = False
    for mat_file in mat_files:
        with open(mat_file, "r", encoding="utf-8") as fh:
            raw = fh.read()
        raw_clean = re.sub(r",(\s*[}\]])", r"\1", raw)
        try:
            mat_data = json.loads(raw_clean)
        except json.JSONDecodeError as exc:
            print(f"[WARNING] _inject_custom_layers JSON error in {os.path.basename(mat_file)}: {exc}")
            failed_files.append(os.path.basename(mat_file))
            continue

        modified = False
        for mat_key, mat_val in mat_data.items():
            if not isinstance(mat_val, dict):
                continue
            stages = mat_val.get("Stages", [])
            if not isinstance(stages, list) or not stages:
                continue

            is_var_body = is_variant_material(base_carid, variant_suffix, mat_key)
            use_variant = is_var_body and is_variant
            body_key = "variant" if use_variant else "body"
            label     = "variant body" if use_variant else "body"

            body_layer_indexes = [
                idx for idx, layer in enumerate(layers)
                if not layer.get("apply_to_glass")
            ]
            if body_layer_indexes:
                del stages[max(1, _active_stage_count(mat_val)):]
            room = max(0, MAX_TOTAL_LAYERS - len(stages))
            layers_to_apply = body_layer_indexes[:room]
            if room < len(body_layer_indexes):
                print(f"[WARNING] _inject_custom_layers: '{mat_key}' only has room for "
                      f"{room} more layer(s) (cap {MAX_TOTAL_LAYERS}) — "
                      f"{len(body_layer_indexes) - room} body layer(s) skipped")

            material_modified = False
            skin_index = skin_stage_index(stages, skin_folder)
            skin_stage = stages[skin_index]
            paint_mask = _skin_paint_mask(skin_stage)
            place = 1 if skin_index == 0 else len(stages)
            for idx in layers_to_apply:
                layer = layers[idx]
                refs = per_layer_refs[idx] if idx < len(per_layer_refs) else None
                if not refs:
                    continue
                (base_ref, opacity_ref, emissive_ref, roughness_ref, metallic_ref, normal_ref,
                 opacity_detail_ref, roughness_detail_ref, metallic_detail_ref) = refs[body_key]

                stage = _build_layer_stage(layer, base_ref, opacity_ref, emissive_ref,
                                            roughness_ref, metallic_ref, normal_ref,
                                            opacity_detail_ref, roughness_detail_ref,
                                            metallic_detail_ref,
                                            detail_scale_key="detail_scale_2" if use_variant else "detail_scale",
                                            skin_uv_set=_skin_uv_set(skin_stage))
                _mask_layer_to_paint(stage, paint_mask, mat_key, idx)
                stages.insert(place, stage)
                place += 1
                modified = True
                material_modified = True
                print(f"[DEBUG]   ✓ custom layer {idx} ({label}) appended to "
                      f"'{mat_key}' Stage[{place - 1}]")

            if material_modified:
                mat_val["Stages"]       = stages
                mat_val["activeLayers"] = len(stages)

        if window_layer_indexes and not window_materials_added:
            inside_names = set(window_inside_materials.values())
            ending = _skin_material_ending(mat_data)

            def _uses_material(layer, source_name):
                key = layer.get("glass_target")
                if layer.get("_glass_inside"):
                    return window_inside_materials.get(key) == source_name
                if source_name in inside_names:
                    return False
                if not key and all_window_materials:
                    return source_name in all_window_materials
                return not key or window_target_materials.get(key) == source_name

            versions = [
                (source_name, material_name, definition)
                for source_name, source_definition in window_materials.items()
                for material_name, definition in pane_materials.get(
                    source_name, {f"{source_name}.{ending}.{skin_id}": source_definition}).items()
            ]
            for source_name, material_name, definition in versions:
                material_layer_indexes = [
                    idx for idx in window_layer_indexes
                    if _uses_material(layers[idx], source_name)
                ]
                if not material_layer_indexes:
                    continue
                material = mat_data.get(material_name)
                if not isinstance(material, dict):
                    material = _window_skin_material(material_name, definition)
                stages = material.get("Stages")
                if not isinstance(stages, list) or not stages:
                    print(f"[WARNING] _inject_custom_layers: window material {material_name!r} has no stages")
                    continue
                if source_name not in inside_names and any(
                    layers[idx].get("glass_inside_mode", "double_sided") == "double_sided"
                    for idx in material_layer_indexes
                ):
                    material["doubleSided"] = True
                active_layers = _active_stage_count(material)
                for idx in material_layer_indexes:
                    refs = per_layer_refs[idx] if idx < len(per_layer_refs) else None
                    if not refs:
                        raise ValueError(
                            f"Window artwork layer {idx + 1} could not be copied for "
                            f"material '{material_name}'."
                        )
                    if active_layers >= MAX_TOTAL_LAYERS:
                        raise ValueError(
                            f"Window material '{material_name}' has no free paint stage "
                            f"(limit {MAX_TOTAL_LAYERS})."
                        )
                    (base_ref, opacity_ref, emissive_ref, roughness_ref, metallic_ref, normal_ref,
                     opacity_detail_ref, roughness_detail_ref, metallic_detail_ref) = refs["body"]
                    window_layer = dict(layers[idx])
                    window_layer["diffuse_map_use_uv"] = False
                    stage = _build_layer_stage(
                        window_layer, base_ref, opacity_ref, emissive_ref,
                        roughness_ref, metallic_ref, normal_ref,
                        opacity_detail_ref, roughness_detail_ref, metallic_detail_ref,
                    )
                    stage = {key: value for key, value in stage.items()
                             if not key.endswith("UseUV")}
                    if active_layers < len(stages):
                        reserved_stage = stages[active_layers]
                        if not isinstance(reserved_stage, dict):
                            reserved_stage = {}
                        reserved_stage.update(stage)
                        stages[active_layers] = reserved_stage
                    elif len(stages) < MAX_TOTAL_LAYERS:
                        stages.append(stage)
                    else:
                        raise ValueError(
                            f"Window material '{material_name}' has no available reserved stage."
                        )
                    applied_window_layers.add(idx)
                    active_layers += 1
                material["Stages"] = stages
                material["activeLayers"] = active_layers
                mat_data[material_name] = material
                modified = True
                print(f"[DEBUG]   window material variant '{material_name}' created "
                      f"with {len(stages)} stage(s)")
            window_materials_added = True

        if modified:
            with open(mat_file, "w", encoding="utf-8") as fh:
                json.dump(mat_data, fh, indent=2, ensure_ascii=False)
            print(f"[DEBUG]   Saved {os.path.basename(mat_file)}")

    if window_layer_indexes and not set(window_layer_indexes).issubset(applied_window_layers):
        raise ValueError(
            f"Window artwork could not be added for '{base_carid}': "
            "no compatible window material stage was written."
        )

    if failed_files:
        print(f"[WARNING] _inject_custom_layers: {len(failed_files)}/{len(mat_files)} "
              f"materials.json file(s) could not be parsed and were left "
              f"unmodified: {', '.join(failed_files)}")
        return False

    print(f"[DEBUG] _inject_custom_layers: complete, patched {len(mat_files) - len(failed_files)} "
          f"materials.json file(s)")
    return True


_GLOW_KEYS = ("emissive", "emissiveFactor", "emissiveMap", "emissiveMapUseUV", "emissiveIntensityNits",
              "emissiveIgnoreExposure", "instanceEmissive")

DEFAULT_GLOW_STRENGTH = 10
GLOW_NITS_PER_STRENGTH = 1000
GLOW_FILE_TYPES = (".dds", ".png")


def glow_stage_fields(settings: dict, emissive_ref, use_second_uv: bool) -> dict:
    try:
        strength = max(0.0, float(settings.get("glow_strength", DEFAULT_GLOW_STRENGTH)))
    except (TypeError, ValueError):
        strength = float(DEFAULT_GLOW_STRENGTH)
    steady = bool(settings.get("glow_steady", True))
    fields = {
        "emissiveFactor":        [1, 1, 1],
        "emissiveIntensityNits": _norm_factor(strength if steady else strength * GLOW_NITS_PER_STRENGTH),
        "emissiveMap":           emissive_ref,
    }
    if steady:
        fields["emissiveIgnoreExposure"] = True
    if use_second_uv:
        fields["emissiveMapUseUV"] = 1
    if settings.get("glow_paint_color", True):
        fields["instanceEmissive"] = True
    return fields


def _glow_file_name(stem: str, source: str) -> str:
    return stem + (".color.png" if source.lower().endswith(".png") else ".dds")


def make_see_through(material: dict) -> None:
    material["translucent"]        = True
    material["translucentBlendOp"] = "AddAlpha"
    material["doubleSided"]        = True


def apply_emissive_glow(skin_data, base_carid, skin_folder, dest_skin_folder, variant_suffix="",
                        skin_id="", second_body=False):
    skin_id = skin_id or sanitize_skin_id(skin_data.get("name", ""))
    refs = {}
    for name, key, stem in (("body", "emissive_dds_path", f"{base_carid}_skin_{skin_id}_glow"),
                            ("variant", "emissive_dds_path_2", f"{base_carid}_skin_{skin_id}_glow_2")):
        source = skin_data.get(key) or ""
        if not source or (name == "variant" and not second_body):
            continue
        if not os.path.exists(source):
            print(f"[WARNING] apply_emissive_glow: source not found: {source}")
            return False
        file_name = _copy_dedup(source, dest_skin_folder, _glow_file_name(stem, source), color=True)
        refs[name] = f"vehicles/{base_carid}/{skin_folder}/{file_name}"
    see_through = bool(skin_data.get("glow_see_through"))
    print(f"[DEBUG] apply_emissive_glow: base_carid={base_carid!r} skin_folder={skin_folder!r} "
          f"refs={refs} see_through={see_through}")
    if not refs:
        print("[DEBUG] apply_emissive_glow: no emissive map, skipping")
        return True

    mat_files = []
    for root, _, files in os.walk(dest_skin_folder):
        for fn in files:
            if fn.endswith(".materials.json") or fn == "materials.json":
                mat_files.append(os.path.join(root, fn))

    if not mat_files:
        print(f"[WARNING] apply_emissive_glow: no .materials.json in {dest_skin_folder}")
        return False

    failed_files = []

    for mat_file in mat_files:
        with open(mat_file, "r", encoding="utf-8") as fh:
            raw = fh.read()
        raw_clean = re.sub(r",(\s*[}\]])", r"\1", raw)
        try:
            mat_data = json.loads(raw_clean)
        except json.JSONDecodeError as exc:
            print(f"[WARNING] apply_emissive_glow JSON error in "
                  f"{os.path.basename(mat_file)}: {exc}")
            failed_files.append(os.path.basename(mat_file))
            continue

        modified = False
        for mat_key, mat_val in mat_data.items():
            if not isinstance(mat_val, dict):
                continue
            stages = mat_val.get("Stages", [])
            index = skin_stage_index(stages, skin_folder)
            if index >= len(stages) or not isinstance(stages[index], dict):
                continue

            stage = stages[index]
            own_body = second_body and is_variant_material(base_carid, variant_suffix, mat_key)
            ref = refs.get("variant" if own_body else "body")
            if ref:
                for key in _GLOW_KEYS:
                    stage.pop(key, None)
                stage.update(glow_stage_fields(skin_data, ref, uses_second_uv(stage)))
            if see_through:
                make_see_through(mat_val)
            modified = modified or bool(ref) or see_through
            print(f"[DEBUG]   ✓ '{mat_key}' Stage[{index}] glow → {ref}")

        if modified:
            with open(mat_file, "w", encoding="utf-8") as fh:
                json.dump(mat_data, fh, indent=2, ensure_ascii=False)
            print(f"[DEBUG]   Saved {os.path.basename(mat_file)}")

    if failed_files:
        print(f"[WARNING] apply_emissive_glow: {len(failed_files)}/{len(mat_files)} "
              f"materials.json file(s) could not be parsed and were left "
              f"unmodified: {', '.join(failed_files)}")
        return False

    print(f"[DEBUG] apply_emissive_glow: complete, patched {len(mat_files)} materials.json file(s)")
    return True


def generate_mod(*args, **kwargs):
    with mod_output.links() as textures:
        return _generate_mod(textures, *args, **kwargs)


def _generate_mod(
    textures, mod_name, vehicle_id, skin_display_name, dds_path,
    output_path=None, progress_callback=None, author=None,
):
    print(f"\n{'='*60}\nSINGLE SKIN MOD GENERATION\n{'='*60}")
    mod_name      = sanitize_mod_name(mod_name)
    template_path = find_template_dir(vehicle_id)
    print(f"[DEBUG] generate_mod: mod_name={mod_name!r} vehicle_id={vehicle_id!r} "
          f"skin_display_name={skin_display_name!r} dds_path={dds_path!r} "
          f"template_path={template_path!r}")
    if not os.path.exists(template_path):
        raise MissingTemplateError(vehicle_id, "", template_path)

    temp_dir = tempfile.mkdtemp()
    print(f"[DEBUG] generate_mod: temp_dir={temp_dir!r}")
    try:
        dest = os.path.join(temp_dir, "vehicles", vehicle_id, mod_name)
        if os.path.exists(dest):
            shutil.rmtree(dest)
        shutil.copytree(template_path, dest,
                        ignore=lambda d, f: [x for x in f if x.lower().endswith(".dds")])
        print(f"[DEBUG] generate_mod: template copied to {dest!r}")
        if progress_callback: progress_callback(0.2)

        dds_filename   = os.path.basename(dds_path)
        copy_texture(dds_path, os.path.join(dest, dds_filename), True)
        dds_identifier = os.path.splitext(dds_filename)[0].split("_")[-1]
        print(f"[DEBUG] generate_mod: dds_filename={dds_filename!r} dds_identifier={dds_identifier!r}")
        if progress_callback: progress_callback(0.4)

        process_jbeam_files(dest, dds_identifier, skin_display_name, author or "Unknown", dds_prefix=vehicle_id)
        if progress_callback: progress_callback(0.6)
        process_json_files(dest, vehicle_id, mod_name, dds_filename, dds_identifier)
        _write_bss_watermark(dest, mod_name, author or "Unknown")
        if progress_callback: progress_callback(0.8)

        mods_path = output_path or get_beamng_mods_path()
        os.makedirs(mods_path, exist_ok=True)
        zip_path = os.path.join(mods_path, f"{mod_name}.zip")
        mod_output.pack(temp_dir, zip_path, textures)
        print(f"[DEBUG] generate_mod: complete, zip_path={zip_path!r}")
        if progress_callback: progress_callback(1.0)
        return zip_path
    finally:
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)
            print(f"[DEBUG] generate_mod: removed temp_dir {temp_dir!r}")


def generate_multi_skin_mod(project_data, output_path=None, progress_callback=None, unpacked=False, overwrite=False,
                            goes_into=""):
    with mod_output.links() as textures:
        return _generate_multi_skin_mod(textures, project_data, output_path, progress_callback, unpacked, overwrite,
                                        goes_into)


_SKINS_DONE = 0.3


def _generate_multi_skin_mod(textures, project_data, output_path, progress_callback, unpacked, overwrite, goes_into):
    print(f"\n{'='*60}\nMULTI-SKIN MOD GENERATION\n{'='*60}")

    name_rules.check_project(project_data)
    mod_name    = sanitize_mod_name(project_data["mod_name"])
    author      = project_data.get("author", "Unknown")
    cars        = project_data["cars"]
    total_cars  = len(cars)
    total_skins = sum(len(ci["skins"]) for ci in cars.values())

    print(f"Mod:    {mod_name}")
    print(f"Author: {author}")
    print(f"Cars:   {total_cars}   Skins: {total_skins}")
    print(f"[DEBUG] generate_multi_skin_mod: unpacked={unpacked} overwrite={overwrite} output_path={output_path!r} "
          f"car_instance_ids={list(cars.keys())}")

    there = os.path.join(output_path or get_beamng_mods_path(), mod_name if unpacked else f"{mod_name}.zip")
    name_rules.check_paths(there, (), not unpacked)
    if overwrite:
        if os.path.lexists(there):
            mod_output.check_replaceable(there)
            textures.replaces = there

    try:
        from core.config import is_rebadge_suffix as _dup_is_rebadge_suffix
    except ImportError as _exc:
        print(f"[WARNING] generate_multi_skin_mod: {type(_exc).__name__}: {_exc}")
        def _dup_is_rebadge_suffix(_c, _s):
            return False

    seen_folders_by_carid: dict = {}
    for car_instance_id, car_info in cars.items():
        base_carid = car_info.get("base_carid", car_instance_id)
        _vsuffix   = car_info.get("variant_suffix", "")
        _is_rebadge = bool(_vsuffix) and _dup_is_rebadge_suffix(base_carid, _vsuffix)
        seen_folders = seen_folders_by_carid.setdefault(base_carid, {})
        for skin in car_info.get("skins", []):
            if _is_rebadge:
                folder = f"{_vsuffix.lower()}/{sanitize_folder_name(skin['name'])}"
            else:
                folder = sanitize_folder_name(skin["name"]) + (_vsuffix if _vsuffix else "")
            key = folder.lower()
            if key in seen_folders:
                raise ValueError(
                    f"Vehicle '{base_carid}' has two skins that produce the same "
                    f"folder name '{folder}':\n"
                    f"  • {seen_folders[key]!r}\n"
                    f"  • {skin['name']!r}\n\n"
                    f"Please give each skin a unique name."
                )
            seen_folders[key] = skin["name"]

    temp_dir = tempfile.mkdtemp()
    print(f"Temp:   {temp_dir}")
    print(f"[DEBUG] generate_multi_skin_mod: seen_folders_by_carid={seen_folders_by_carid}")

    try:
        processed_skins = 0
        window_keys_by_carid: dict[str, set[str]] = {}
        all_windows_carids: set[str] = set()
        inside_keys_by_carid: dict[str, set[str]] = {}
        names_by_carid: dict[str, tuple] = {}
        for car_instance_id, car_info in cars.items():
            base_carid = car_info.get("base_carid", car_instance_id)
            for skin in car_info.get("skins", []):
                for layer in skin.get("custom_layers", []):
                    if (layer.get("apply_to_glass")
                            and layer.get("glass_inside_mode") == "custom"):
                        inside_files = (layer.get("inside_dds_path"),
                                        layer.get("inside_opacity_map_path"))
                        if (not layer.get("glass_target")
                                or not all(inside_files)
                                or not all(os.path.isfile(f) for f in inside_files)):
                            raise ValueError(
                                f"Skin '{skin.get('name', '')}' has custom inside window "
                                "artwork that needs a specific window and existing inside "
                                "color (DDS) and opacity files."
                            )
                    target_key = layer.get("glass_target")
                    if layer.get("apply_to_glass") and not target_key:
                        all_windows_carids.add(base_carid)
                    if not layer.get("apply_to_glass") or not target_key:
                        continue
                    if not isinstance(target_key, str):
                        raise ValueError(
                            f"Invalid glass mesh target for vehicle '{base_carid}'."
                        )
                    window_keys_by_carid.setdefault(base_carid, set()).add(target_key)
                    if layer.get("glass_inside_mode") == "custom":
                        inside_keys_by_carid.setdefault(base_carid, set()).add(target_key)

        window_targets_by_carid = {}
        if window_keys_by_carid:
            from core.window_targets import find_window_targets

            for base_carid, target_keys in window_keys_by_carid.items():
                window_targets_by_carid[base_carid] = find_window_targets(
                    base_carid, target_keys
                )

        own_panes_by_carid: dict[str, set[str]] = {}
        for base_carid in all_windows_carids:
            from core.window_targets import windows_needing_panes

            windows = windows_needing_panes(base_carid, base_carid in window_targets_by_carid)
            if windows:
                own_panes_by_carid[base_carid] = set(windows)
                window_targets_by_carid.setdefault(base_carid, {}).update(windows)

        window_artwork_by_carid = {}
        for base_carid, targets in window_targets_by_carid.items():
            from core.window_parts import create_window_parts

            window_artwork_by_carid[base_carid] = create_window_parts(
                base_carid, targets, mod_name, temp_dir,
                inside_keys=inside_keys_by_carid.get(base_carid, set()),
            )

        for car_instance_id, car_info in cars.items():
            base_carid     = car_info.get("base_carid", car_instance_id)
            variant_suffix = car_info.get("variant_suffix", "")
            skins          = car_info["skins"]
            is_variant     = variant_suffix != ""
            try:
                from core.config import is_single_layer_variant
            except ImportError as _exc:
                print(f"[WARNING] generate_multi_skin_mod: {type(_exc).__name__}: {_exc}")
                def is_single_layer_variant(_c, _s):
                    return False
            needs_double_layer = is_variant and not is_single_layer_variant(base_carid, variant_suffix)

            try:
                from core.config import is_rebadge_suffix
            except ImportError as _exc:
                print(f"[WARNING] generate_multi_skin_mod: {type(_exc).__name__}: {_exc}")
                def is_rebadge_suffix(_c, _s):
                    return False
            is_rebadge = is_variant and is_rebadge_suffix(base_carid, variant_suffix)
            if is_rebadge:
                dds_prefix = variant_suffix.lower()
            else:
                dds_prefix = base_carid

            print(f"[DEBUG] generate_multi_skin_mod: car_instance_id={car_instance_id!r} "
                  f"base_carid={base_carid!r} variant_suffix={variant_suffix!r} "
                  f"is_variant={is_variant} needs_double_layer={needs_double_layer} "
                  f"is_rebadge={is_rebadge} dds_prefix={dds_prefix!r}")

            print(f"\n--- {base_carid}"
                  f"{f' [{variant_suffix}]' if is_variant else ''}"
                  f" ({len(skins)} skins) ---")

            template_path = find_template_dir(base_carid, variant_suffix if is_variant else "")

            if not os.path.exists(template_path):
                raise MissingTemplateError(base_carid, variant_suffix, template_path,
                                           car_info.get("display_name", ""))
            print(f"[DEBUG] generate_multi_skin_mod: template_path={template_path!r}")

            try:
                from core.config import user_variant_info
                addon_id_suffix = (
                    variant_suffix.lower().capitalize()
                    if is_variant and user_variant_info(base_carid, variant_suffix).get("kind") == "addon"
                    else ""
                )
            except ImportError:
                addon_id_suffix = ""

            if base_carid not in names_by_carid:
                there = _skin_part_names(os.path.join(goes_into, "vehicles", base_carid)) if goes_into else ()
                names_by_carid[base_carid] = (*_names_of_the_game(base_carid), {name.lower() for name in there})
            game_parts, game_configs, mod_parts = names_by_carid[base_carid]

            for skin_idx, skin in enumerate(skins):
                skin_name    = skin["name"]
                skin_id      = skin_id_of(skin_name) + addon_id_suffix
                if is_rebadge:
                    skin_folder = f"{variant_suffix.lower()}/{sanitize_folder_name(skin_name)}"
                else:
                    skin_folder = sanitize_folder_name(skin_name) + (variant_suffix if is_variant else "")
                is_colorable = skin.get("is_colorable", False)

                print(f"  [{skin_idx+1}/{len(skins)}] '{skin_name}' → {skin_folder}"
                      f" ({'colorable' if is_colorable else 'DDS'}"
                      f"{' + variant' if is_variant else ''}"
                      f"{' (single-layer)' if is_variant and not needs_double_layer else ''})")

                dest_skin_folder = os.path.join(
                    temp_dir, "vehicles", base_carid, skin_folder
                )
                print(f"[DEBUG] generate_multi_skin_mod: skin_id={skin_id!r} "
                      f"dest_skin_folder={dest_skin_folder!r} is_colorable={is_colorable}")

                if is_colorable:
                    if needs_double_layer:
                        generate_colorable_skin_variant(
                            template_path      = template_path,
                            dest_skin_folder   = dest_skin_folder,
                            vehicle_id         = base_carid,
                            variant_suffix     = variant_suffix,
                            skin_name          = skin_name,
                            skin_folder        = skin_folder,
                            data_map_source    = skin["data_map_path"],
                            color_map_source   = skin["color_map_path"],
                            data_map_source_2  = skin["data_map_path_2"],
                            color_map_source_2 = skin["color_map_path_2"],
                            author_name        = author,
                            material_properties= skin.get("material_properties"),
                            skin_id            = skin_id,
                        )
                    else:
                        generate_colorable_skin(
                            template_path      = template_path,
                            dest_skin_folder   = dest_skin_folder,
                            vehicle_id         = base_carid,
                            skin_name          = skin_name,
                            skin_folder        = skin_folder,
                            data_map_source    = skin["data_map_path"],
                            color_map_source   = skin["color_map_path"],
                            author_name        = author,
                            material_properties= skin.get("material_properties"),
                            skin_id            = skin_id,
                        )

                else:
                    if needs_double_layer:
                        _generate_variant_dds_skin(
                            template_path    = template_path,
                            dest_skin_folder = dest_skin_folder,
                            base_carid       = base_carid,
                            variant_suffix   = variant_suffix,
                            skin             = skin,
                            skin_folder      = skin_folder,
                            author           = author,
                            skin_id          = skin_id,
                        )
                    else:
                        dds_path = skin["dds_path"]

                        if os.path.exists(dest_skin_folder):
                            shutil.rmtree(dest_skin_folder)
                        _reset_copy_dedup_cache(dest_skin_folder)
                        shutil.copytree(
                            template_path, dest_skin_folder,
                            ignore=lambda d, f: [x for x in f if x.lower().endswith(".dds")]
                        )
                        dds_identifier = skin_id
                        dds_filename   = f"{dds_prefix}_skin_{skin_id}.dds"
                        dds_filename   = _copy_dedup(dds_path, dest_skin_folder, dds_filename, color=True)

                        process_jbeam_files(
                            dest_skin_folder, dds_identifier, skin_name, author,
                            dds_prefix=dds_prefix, carid=base_carid,
                            key_infix=(variant_suffix.lower() if is_variant and not is_rebadge else ""),
                        )
                        process_json_files(
                            dest_skin_folder, base_carid, skin_folder,
                            dds_filename, dds_identifier,
                        )

                _separate_skin_parts(dest_skin_folder, variant_suffix, game_parts, mod_parts)

                if "config_data" in skin:
                    print("  → Config data...")
                    ok = process_skin_config_data(
                        skin, base_carid, skin_folder, temp_dir, template_path,
                        game_configs, seen_folders_by_carid[base_carid],
                    )
                    if not ok:
                        print(f"  [WARNING] Config data failed for {skin_folder}")

                if "material_properties" in skin and not is_colorable:
                    print("  → Material properties...")
                    ok = process_material_properties(
                        skin, base_carid, skin_folder, dest_skin_folder
                    )
                    if not ok:
                        print(f"  [WARNING] Material properties failed for {skin_folder}")

                if skin.get("emissive_dds_path") or skin.get("emissive_dds_path_2"):
                    print("  → Emissive glow...")
                    ok = apply_emissive_glow(
                        skin, base_carid, skin_folder, dest_skin_folder,
                        variant_suffix=variant_suffix, skin_id=skin_id,
                        second_body=needs_double_layer,
                    )
                    if not ok:
                        print(f"  [WARNING] Emissive glow failed for {skin_folder}")

                if skin.get("custom_layers"):
                    print("  → Custom layers...")
                    artwork = window_artwork_by_carid.get(base_carid)
                    panes = artwork.panes if artwork else {}
                    artwork_id = f"{skin_folder}/{skin_id}"
                    ok = _inject_custom_layers(
                        skin, base_carid, skin_folder, dest_skin_folder,
                        variant_suffix=variant_suffix, skin_id=skin_id,
                        window_target_materials={
                            key: pane["material"] for key, pane in panes.items()
                        },
                        all_window_materials={
                            panes[key]["material"] for key in own_panes_by_carid.get(base_carid, ())
                        },
                        window_inside_materials={
                            key: pane["inside_material"]
                            for key, pane in panes.items() if pane.get("inside_material")
                        },
                        pane_materials=artwork.materials_for(artwork_id) if artwork else {},
                    )
                    if not ok:
                        print(f"  [WARNING] Custom layer injection failed for {skin_folder}")
                    covered = {
                        layer["glass_target"] for layer in skin["custom_layers"]
                        if layer.get("apply_to_glass") and layer.get("glass_target") in panes
                    }
                    if any(layer.get("apply_to_glass") and not layer.get("glass_target")
                           for layer in skin["custom_layers"]):
                        covered |= own_panes_by_carid.get(base_carid, set())
                    if covered:
                        from core.window_parts import add_window_slot

                        add_window_slot(dest_skin_folder, artwork.part_for(covered, artwork_id))

                which = f"{author}|{mod_name}|{base_carid}|{skin_folder}".encode("utf-8")
                _own_skin_name(dest_skin_folder, skin_id, f"{skin_id}_{hashlib.sha256(which).hexdigest()[:10]}")

                _write_bss_watermark(dest_skin_folder, mod_name, author)

                processed_skins += 1
                if progress_callback:
                    progress_callback((processed_skins / total_skins) * _SKINS_DONE)

        print(f"[DEBUG] generate_multi_skin_mod: all {processed_skins}/{total_skins} skin(s) processed")

        print(f"\n{'='*60}\nVALIDATING DDS FILENAMES\n{'='*60}")
        dds_results = process_dds_files_in_mod(temp_dir)

        if dds_results["renamed"]:
            print(f"✓ Fixed {len(dds_results['renamed'])} DDS filename(s)")
            for car_id, skin_folder, old_dds, new_dds in dds_results["renamed"]:
                skin_folder_path = os.path.join(temp_dir, "vehicles", car_id, skin_folder)
                for mat_fn in ["skin.materials.json", "materials.json"]:
                    mat_path = os.path.join(skin_folder_path, mat_fn)
                    if os.path.exists(mat_path):
                        try:
                            with open(mat_path, "r", encoding="utf-8") as f:
                                content = f.read()
                            old_path = f"vehicles/{car_id}/{skin_folder}/{old_dds}"
                            new_path = f"vehicles/{car_id}/{skin_folder}/{new_dds}"
                            if old_path in content:
                                content = content.replace(old_path, new_path)
                                with open(mat_path, "w", encoding="utf-8") as f:
                                    f.write(content)
                                print(f"  Updated {car_id}/{skin_folder}/{mat_fn}")
                        except Exception as e:
                            print(f"  [WARNING] materials.json update failed: {e}")

        print(f"\n{'Copying unpacked mod folder' if unpacked else 'Creating ZIP'}…")
        print(f"[DEBUG] generate_multi_skin_mod: dds_renamed={len(dds_results['renamed'])} "
              f"dds_already_correct={len(dds_results['already_correct'])} "
              f"dds_errors={len(dds_results['errors'])}")
        def written(part):
            if progress_callback:
                progress_callback(_SKINS_DONE + part * (1 - _SKINS_DONE))

        mods_path = output_path or get_beamng_mods_path()
        os.makedirs(mods_path, exist_ok=True)

        if unpacked:
            dest_folder = os.path.join(mods_path, mod_name)
            if os.path.exists(dest_folder) and not overwrite:
                raise FileExistsError(
                    f"A mod folder named '{mod_name}' already exists.\n"
                    f"Please choose a different name or delete the existing folder."
                )
            name_rules.check_paths(dest_folder, (os.path.relpath(os.path.join(root, name), temp_dir)
                                            for root, _folders, files in os.walk(temp_dir) for name in files), False)
            mod_output.write_folder(temp_dir, dest_folder, textures, written)
            if progress_callback:
                progress_callback(1.0)
            print("\n✓ Multi-skin mod created (unpacked)!")
            print(f"  Cars: {total_cars}  Skins: {total_skins}")
            print(f"  Location: {dest_folder}")
            print(f"{'='*60}\n")
            return dest_folder
        else:
            zip_path = os.path.join(mods_path, f"{mod_name}.zip")
            if os.path.exists(zip_path) and not overwrite:
                raise FileExistsError(
                    f"A mod named '{mod_name}.zip' already exists.\n"
                    f"Please choose a different name or delete the existing file."
                )
            print(f"[DEBUG] Files to zip from {temp_dir}:")
            for root, _, files in os.walk(temp_dir):
                for file in files:
                    print(f"[DEBUG]   {os.path.relpath(os.path.join(root, file), temp_dir)}")
            mod_output.pack(temp_dir, zip_path, textures, written)
            if progress_callback:
                progress_callback(1.0)
            print("\n✓ Multi-skin mod created!")
            print(f"  Cars: {total_cars}  Skins: {total_skins}")
            print(f"  Location: {zip_path}")
            print(f"{'='*60}\n")
            return zip_path

    finally:
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)
