from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from typing import Callable, Optional

from core.skin_maker import dds
from core.skin_maker.layers import COLOR, PALETTE
from core.skin_maker.vehicle import MAIN, SECOND, two_skins

_LAYER = re.compile(r"_layer\d+", re.IGNORECASE)
_STAGE_MAPS = {COLOR: ("baseColorMap", "colorMap"), PALETTE: ("colorPaletteMap",)}


class ExportError(Exception):

    def __init__(self, reason: str, text: str = ""):
        super().__init__(text or reason)
        self.reason = reason


@dataclass
class Target:
    mod: str
    folder: str
    name: str
    files: dict = field(default_factory=dict)

    @property
    def colorable(self) -> bool:
        return any(channel == PALETTE for _slot, channel in self.files)


def _read_json(path: str) -> dict:
    from core.model_preview.jbeam_reader import parse_loose_json
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        data = parse_loose_json(f.read())
    return data if isinstance(data, dict) else {}


def _on_disk(folder: str, reference: str) -> str:
    path = os.path.join(folder, os.path.basename(reference.replace("\\", "/")))
    stem, ext = os.path.splitext(path)
    if ext.lower() == ".png" and not os.path.exists(path) and os.path.exists(stem + ".dds"):
        return stem + ".dds"
    return path


def _textures(folder: str, carid: str, variant: str) -> dict:
    here = os.path.basename(folder).casefold()
    seen: dict = {}
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith("materials.json"):
            continue
        try:
            materials = _read_json(os.path.join(folder, name))
        except (OSError, ValueError) as e:
            print(f"[WARNING] mod_export: {os.path.join(folder, name)}: {type(e).__name__}: {e}")
            continue
        for material in materials.values():
            if not isinstance(material, dict) or ".skin" not in str(material.get("name") or material.get("mapTo")
                                                                    or "").lower():
                continue
            for stage in material.get("Stages") or ():
                if not isinstance(stage, dict):
                    continue
                for channel, keys in _STAGE_MAPS.items():
                    reference = next((stage[k] for k in keys if isinstance(stage.get(k), str)), "")
                    parts = reference.replace("\\", "/").split("/")
                    if len(parts) < 2 or parts[-2].casefold() != here or _LAYER.search(parts[-1]):
                        continue
                    key = (channel, _on_disk(folder, reference))
                    seen[key] = seen.get(key, 0) + 1
    second = two_skins(carid, variant)
    found: dict = {}
    for (channel, path), _count in sorted(seen.items(), key=lambda item: -item[1]):
        stem = os.path.basename(path).casefold()
        low = variant.casefold()
        slot = SECOND if second and (stem.startswith(f"{low}_") or f"_{low}_" in stem) else MAIN
        found.setdefault((slot, channel), path)
    return found


def unpacked_folder(mods_folder: str = "") -> str:
    from core.file_ops import get_beamng_mods_path
    return os.path.join(mods_folder or get_beamng_mods_path(), "unpacked")


def target_at(folder: str, carid: str, variant: str = "") -> Optional[Target]:
    try:
        files = _textures(folder, carid, variant)
    except OSError:
        return None
    if not any(channel == COLOR for _slot, channel in files):
        return None
    parts = os.path.normpath(folder).split(os.sep)
    low = [p.lower() for p in parts]
    at = len(low) - 1 - low[::-1].index("vehicles") if "vehicles" in low else 1
    return Target(parts[at - 1], folder, "/".join(parts[at + 2:]) or parts[-1], files)


def targets(carid: str, variant: str = "", mods_folder: str = "") -> list:
    root = unpacked_folder(mods_folder)
    found = []
    if not os.path.isdir(root):
        return found
    for mod in sorted(os.listdir(root), key=str.casefold):
        car = os.path.join(root, mod, "vehicles", carid)
        if not os.path.isdir(car):
            continue
        for folder, subfolders, _names in os.walk(car):
            subfolders.sort(key=str.casefold)
            if folder[len(car):].count(os.sep) >= 2:
                subfolders.clear()
            if folder != car:
                target = target_at(folder, carid, variant)
                if target is not None:
                    found.append(target)
    return found


def _power(side: int) -> int:
    low = 1 << (max(4, side).bit_length() - 1)
    return min(16384, low if side - low < low * 2 - side else low * 2)


def export_size(width: int, height: int) -> tuple:
    return _power(width), _power(height)


def update(target: Target, snapshots: dict, progress: Callable = lambda done: None, speed: str = dds.MEDIUM) -> list:
    from core.skin_maker.formats import write_picture
    if not os.path.isdir(target.folder):
        raise ExportError("gone", target.folder)
    jobs = []
    for slot, snapshot in snapshots.items():
        if (slot, COLOR) not in target.files:
            continue
        if snapshot.colorable and (slot, PALETTE) not in target.files:
            raise ExportError("no_palette", target.name)
        for channel in (COLOR, PALETTE):
            if (slot, channel) in target.files:
                jobs.append((target.files[(slot, channel)], snapshot, channel))
    if not jobs:
        raise ExportError("gone", target.folder)
    for i, (path, snapshot, channel) in enumerate(jobs):
        size = export_size(snapshot.width, snapshot.height)
        write_picture(path, snapshot, channel, size, dds.Options(speed=speed) if path.lower().endswith(".dds") else None,
                      matte=(255, 255, 255) if snapshot.colorable and channel == COLOR else None,
                      progress=lambda done, i=i: progress((i + done) / len(jobs)))
    return [job[0] for job in jobs]


def _placeholder(folder: str, name: str, white: bool) -> str:
    from PIL import Image
    path = os.path.join(folder, name)
    image = Image.new("RGBA", (4, 4), (255, 255, 255, 255) if white else (0, 0, 0, 0))
    image.save(path)
    return path


def _point_at_second(folder: str, carid: str, variant: str) -> None:
    from core.model_preview.skin_template import variant_materials
    second = variant_materials(carid, variant)
    if second is None:
        return
    names = os.listdir(folder)
    pairs = {}
    for name in names:
        low = variant.casefold()
        if name.casefold().startswith(f"{low}_skin_"):
            pairs[carid + name[len(low):]] = name
        elif f"_{low}_" in name.casefold():
            at = name.casefold().index(f"_{low}_")
            pairs[name[:at] + name[at + len(low) + 1:]] = name
    pairs = {main: other for main, other in pairs.items() if main in names}
    back = {other: main for main, other in pairs.items()}
    for name in names:
        if not name.lower().endswith("materials.json"):
            continue
        path, changed = os.path.join(folder, name), False
        materials = _read_json(path)
        for material in materials.values():
            if not isinstance(material, dict):
                continue
            base = str(material.get("mapTo") or material.get("name") or "").casefold().split(".skin")[0]
            wanted = pairs if base in second else back
            for stage in material.get("Stages") or ():
                for key, value in (stage.items() if isinstance(stage, dict) else ()):
                    if isinstance(value, str) and os.path.basename(value) in wanted:
                        stage[key] = value[:-len(os.path.basename(value))] + wanted[os.path.basename(value)]
                        changed = True
        if changed:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(materials, f, indent=2)


def create(mod_name: str, skin_name: str, author: str, carid: str, variant: str, snapshots: dict,
           mods_folder: str = "", progress: Callable = lambda done: None, display_name: str = "", speed: str = dds.MEDIUM) -> Target:
    from core import file_ops
    colorable = any(s.colorable for s in snapshots.values())
    mod = file_ops.sanitize_mod_name(mod_name)
    with tempfile.TemporaryDirectory(prefix="bss_live_") as work:
        skin = {"name": skin_name, "is_colorable": colorable}
        for key, white in (("dds_path", True), ("dds_path_2", True)) if not colorable else (
                ("data_map_path", True), ("color_map_path", False), ("data_map_path_2", True),
                ("color_map_path_2", False)):
            ext = ".png" if colorable else ".dds"
            skin[key] = _placeholder(work, key + ext, white)
        project = {"mod_name": mod, "author": author or "Unknown", "cars": {f"{carid}{variant}": {
            "base_carid": carid, "variant_suffix": variant, "display_name": display_name or carid,
            "skins": [skin]}}}
        try:
            made = file_ops.generate_multi_skin_mod(project, os.path.join(work, "out"), None, True,
                                                    goes_into=os.path.join(unpacked_folder(mods_folder), mod))
        except file_ops.MissingTemplateError as e:
            raise ExportError("no_template", str(e)) from e
        car = os.path.join(made, "vehicles", carid)
        found = []
        for folder, _subfolders, _names in os.walk(car):
            if folder != car:
                if two_skins(carid, variant):
                    _point_at_second(folder, carid, variant)
                target = target_at(folder, carid, variant)
                if target is not None:
                    found.append(target)
        if not found:
            raise RuntimeError(f"The skin made for '{carid}' names no texture.")
        staged = found[0]
        final = os.path.join(unpacked_folder(mods_folder), mod, os.path.relpath(staged.folder, made))
        if os.path.exists(final):
            raise ExportError("exists", final)
        file_ops.name_rules.check_paths(final, os.listdir(staged.folder), False)
        update(staged, snapshots, lambda done: progress(done * 0.95), speed)
        os.makedirs(os.path.dirname(final), exist_ok=True)
        partial = os.path.join(unpacked_folder(mods_folder), f".{mod}.partial")
        shutil.rmtree(partial, ignore_errors=True)
        try:
            shutil.copytree(staged.folder, partial)
            os.rename(partial, final)
        finally:
            shutil.rmtree(partial, ignore_errors=True)
    progress(1.0)
    return target_at(final, carid, variant) or Target(mod, final, skin_name)
