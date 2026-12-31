from __future__ import annotations

import json
import os
import re
import shutil
import struct
import sys
import tempfile
import time
import zipfile
from dataclasses import dataclass

from core.localization import t

PROBLEM, HINT, INFO = "problem", "hint", "info"
_LARGEST = 16384
_BLOCKS = {b"DXT1", b"DXT2", b"DXT3", b"DXT4", b"DXT5", b"ATI1", b"ATI2", b"BC4U", b"BC4S", b"BC5U", b"BC5S"}


@dataclass
class Finding:
    key: str
    level: str
    text: str
    detail: str


def _same(a: str, b: str) -> bool:
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def _names(names: list, most: int = 3) -> str:
    return ", ".join(names[:most]) + (f" (+{len(names) - most})" if len(names) > most else "")


def _can_write(folder: str) -> str:
    try:
        with tempfile.TemporaryFile(dir=folder, prefix="beamskin_", suffix=".tmp"):
            return ""
    except OSError as e:
        return f"{type(e).__name__}: {e}"


def _folders(project) -> list:
    from core.settings import get_beamng_install_path, get_mods_folder_path
    from utils import config_helper
    found = []
    install, mods = get_beamng_install_path() or "", get_mods_folder_path() or ""
    if not install or not os.path.isdir(os.path.join(install, "content", "vehicles")):
        found.append(Finding("game_folder", PROBLEM, t("self_check.game_folder", default=(
            "BeamNG.drive isn\u2019t in the folder chosen in Settings. Choose the game\u2019s folder there.")),
            f"no content/vehicles in {install!r}, found by itself: {config_helper.find_beamng_install()!r}"))
    if not mods or not os.path.isdir(mods):
        found.append(Finding("mods_folder", PROBLEM, t("self_check.mods_folder", default=(
            "The mods folder chosen in Settings doesn\u2019t exist. Choose the game\u2019s mods folder there.")),
            f"{mods!r}, found by itself: {config_helper.find_beamng_mods()!r}"))
        return found
    why = _can_write(mods)
    if why:
        found.append(Finding("mods_not_writable", PROBLEM, t("self_check.mods_not_writable", default=(
            "BeamSkin Studio isn\u2019t allowed to save in the mods folder. Your antivirus program may be blocking it.")),
            f"{mods}: {why}"))

    def last_used(folder: str) -> float:
        try:
            return os.path.getmtime(os.path.join(os.path.dirname(os.path.normpath(folder)), "beamng.log"))
        except OSError:
            return 0.0
    in_use = max(config_helper.get_beamng_mods_default_paths(), key=last_used, default="")
    if in_use and not _same(in_use, mods) and last_used(in_use) > last_used(mods):
        found.append(Finding("other_mods_folder", PROBLEM, t("self_check.other_mods_folder", folder=os.path.normpath(in_use), default=(
            "BeamNG.drive uses a different mods folder than the one chosen in Settings: {folder}")),
            f"set: {mods}, its beamng.log is of {_when(last_used(mods))}; {in_use}: {_when(last_used(in_use))}"))
    return found


def _when(stamp: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(stamp)) if stamp else "never"


def _space(project) -> list:
    from core.settings import get_data_dir, get_mods_folder_path
    found, seen = [], set()
    for folder in (get_mods_folder_path() or "", get_data_dir(), tempfile.gettempdir()):
        if not os.path.isdir(folder):
            continue
        drive, free = os.path.splitdrive(os.path.abspath(folder))[0] or "/", shutil.disk_usage(folder).free / 2**30
        if free < 2 and drive not in seen:
            seen.add(drive)
            found.append(Finding("disk_full", PROBLEM if free < 0.5 else HINT, t("self_check.disk_full", drive=drive, free=f"{free:.1f}", default=(
                "Drive {drive} has only {free} GB of free space.")), f"{folder}: {free:.2f} GB free"))
    return found


def _memory(project) -> list:
    from core.problem_report import free_memory
    total, free = free_memory()
    if free >= 1.5 * 2**30:
        return []
    return [Finding("memory", HINT, t("self_check.memory", default=(
        "Your computer is low on memory. Close other programs and try again.")), f"{free / 2**30:.1f} of {total / 2**30:.1f} GB free")]


def _update(project) -> list:
    updater = sys.modules.get("core.updater")
    newest = getattr(updater, "newest_release", "")
    if not newest:
        return []
    return [Finding("update", HINT, t("self_check.update", version=newest, default=(
        "BeamSkin Studio {version} is available. It may already fix this.")), f"{newest}, running: {updater.CURRENT_VERSION}")]


def _preview(project) -> list:
    renderers = sys.modules.get("core.model_preview.renderers")
    last = renderers.get_last() if renderers else {}
    if not last.get("problem") or last.get("name"):
        return []
    return [Finding("preview", HINT, t("self_check.preview", default=(
        "The 3D preview couldn\u2019t start. A newer graphics driver often helps.")), last["problem"])]


def texture_problem(path: str) -> str:
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        head = f.read(148)
    if not size or not head.strip(b"\0"):
        return "the file is empty"
    kind = os.path.splitext(path)[1].lower()
    if kind == ".png":
        if head[:8] != b"\x89PNG\r\n\x1a\n":
            return f"not a PNG file, it starts with {head[:8]!r}"
        width, height = struct.unpack_from(">2I", head, 16)
    elif kind == ".dds":
        if head[:4] != b"DDS " or len(head) < 128:
            return f"not a DDS file, it starts with {head[:8]!r}"
        height, width = struct.unpack_from("<2I", head, 12)
        from core import color_dds
        from core.report_mod import _dds_bytes
        flags, code = struct.unpack_from("<I4s", head, 80)
        dxgi = color_dds._dxgi(head)
        start = 148 if code == b"DX10" and flags & 0x4 else 128
        blocks = _dds_bytes(head, width, height)
        if blocks:
            if width % 4 or height % 4:
                return f"{width}x{height}: the sides of a compressed texture have to be divisible by 4"
            if size < start + blocks:
                return f"cut off: {size} bytes, {width}x{height} need {start + blocks}"
        elif dxgi in (28, 29, 91) and (width & (width - 1) or height & (height - 1)):
            return f"uncompressed (DXGI {dxgi}) and {width}x{height}: the game does not load it, and it cannot be made BC7"
    else:
        return ""
    if not width or not height:
        return "it has no size"
    if max(width, height) > _LARGEST:
        return f"{width}x{height}: more than {_LARGEST} a side"
    return ""


def paths_in(project) -> list:
    found = {}

    def look(value):
        if isinstance(value, dict):
            for one in value.values():
                look(one)
        elif isinstance(value, (list, tuple)):
            for one in value:
                look(one)
        elif isinstance(value, str) and os.path.isabs(value):
            found.setdefault(value)
    look(project)
    return list(found)


def _files(project) -> list:
    found, gone = [], []
    for path in paths_in(project):
        if not os.path.exists(path):
            gone.append(path)
        elif path.lower().endswith((".dds", ".png")):
            try:
                why = texture_problem(path)
            except OSError as e:
                why = f"{type(e).__name__}: {e}"
            if why:
                name = os.path.basename(path)
                found.append(Finding("texture", PROBLEM, t("self_check.texture", name=name, default=(
                    "BeamNG.drive can\u2019t use the texture \u201c{name}\u201d. Save it again from your image editor, "
                    "with sides of up to 16384 pixels that are powers of two.")), f"{path}: {why}"))
    if gone:
        found.insert(0, Finding("files_missing", PROBLEM, t("self_check.files_missing", names=_names([os.path.basename(p) for p in gone]), default=(
            "The project uses files that no longer exist: {names}")), "; ".join(gone[:20])))
    return found


def _templates(project) -> list:
    from core.file_ops import missing_templates, missing_templates_message
    gone = missing_templates(project)
    return [Finding("template", PROBLEM, missing_templates_message(gone), f"no template: {gone}")] if gone else []


def _vehicles(project) -> list:
    from core.model_preview import configs
    from core.settings import get_beamng_install_path
    content = os.path.join(get_beamng_install_path() or "", "content", "vehicles")
    if not os.path.isdir(content):
        return []
    found = []
    cars = {info.get("base_carid", key): info.get("display_name") or key for key, info in project["cars"].items()}
    for car, title in cars.items():
        if os.path.isfile(os.path.join(content, f"{car}.zip")) or os.path.isdir(os.path.join(content, car)):
            continue
        begin = f"vehicles/{car.lower()}/"
        with_model = [mod for mod in configs.game_mods(include_inactive=True) if car.lower() in configs.vehicle_dirs(mod.path) and any(
            name.lower().startswith(begin) and name.lower().endswith((".dae", ".cdae")) for name in configs._listing(mod.path))]
        if any(mod.active for mod in with_model):
            continue
        if with_model:
            found.append(Finding("vehicle_off", PROBLEM, t("self_check.vehicle_off", vehicle=title, mod=os.path.basename(with_model[0].path), default=(
                "The mod with the vehicle \u201c{vehicle}\u201d is turned off in BeamNG.drive ({mod}). Turn it on in the game\u2019s Mod Manager.")),
                f"{car}: {[mod.path for mod in with_model]}"))
        else:
            found.append(Finding("vehicle_missing", PROBLEM, t("self_check.vehicle_missing", vehicle=title, default=(
                "The vehicle \u201c{vehicle}\u201d is neither in the game nor in your mods folder. Its skins only show up when its mod is installed.")),
                f"{car}: no model in {content} or in a mod of the game"))
    return found


def skin_folders(project) -> dict:
    from core.colorable_ops import sanitize_folder_name
    from core.config import is_rebadge_suffix
    found = {}
    for key, info in project["cars"].items():
        car, suffix = info.get("base_carid", key), info.get("variant_suffix") or ""
        for skin in info.get("skins", []):
            name = sanitize_folder_name(skin.get("name", ""))
            folder = f"{suffix.lower()}/{name}" if suffix and is_rebadge_suffix(car, suffix) else f"{name}{suffix}"
            found[f"vehicles/{car}/{folder}/".lower()] = skin.get("name", "")
    return found


def mod_paths(project) -> list:
    from core.file_ops import sanitize_mod_name
    from core.settings import get_mods_folder_path
    name, mods = sanitize_mod_name(project.get("mod_name") or ""), get_mods_folder_path() or ""
    if not name or not os.path.isdir(mods):
        return []
    both = (os.path.join(mods, f"{name}.zip"), True), (os.path.join(mods, "unpacked", name), False)
    return [(path, packed) for path, packed in both if os.path.exists(path)]


def _mod(project) -> list:
    from core.model_preview import configs
    made = mod_paths(project)
    if not made:
        name = project.get("mod_name")
        return [Finding("not_generated", INFO, "", "the mod is not in the mods folder")] if name else []
    found = []
    known = {os.path.normcase(os.path.abspath(mod.path)): mod.active for mod in configs.game_mods(include_inactive=True)}
    on = [path for path, _packed in made if known.get(os.path.normcase(os.path.abspath(path)), True)]
    if not on:
        found.append(Finding("mod_off", PROBLEM, t("self_check.mod_off", name=os.path.basename(made[0][0]), default=(
            "The mod \u201c{name}\u201d is turned off in BeamNG.drive. Turn it on in the game\u2019s Mod Manager.")),
            "; ".join(path for path, _packed in made)))
    if len(on) > 1:
        found.append(Finding("mod_twice", HINT, t("self_check.mod_twice", name=os.path.splitext(os.path.basename(on[0]))[0], default=(
            "The mod \u201c{name}\u201d is installed twice: as a .zip file and as an unpacked folder. Delete the one you don\u2019t need.")),
            "; ".join(on)))
    folders = skin_folders(project)
    newest = max((os.path.getmtime(p) for p in paths_in(project) if os.path.isfile(p)), default=0)
    for path, packed in made:
        name = os.path.basename(path)
        try:
            files, broken = _inside(path, packed)
        except (OSError, zipfile.BadZipFile) as e:
            found.append(Finding("mod_damaged", PROBLEM, t("self_check.mod_damaged", name=name, default=(
                "The mod \u201c{name}\u201d is damaged. Generate it again.")), f"{path}: {type(e).__name__}: {e}"))
            continue
        lacking = [skin for folder, skin in folders.items() if not any(f.startswith(folder) for f in files)]
        made_at = os.path.getmtime(path)
        if lacking or newest > made_at + 60:
            found.append(Finding("mod_old", HINT, t("self_check.mod_old", name=name, default=(
                "The project has changed since the mod \u201c{name}\u201d was generated. Generate it again to see the changes in the game.")),
                f"{path} of {_when(made_at)}; newest file of the project: {_when(newest)}; skins not in it: {lacking}"))
        gone = [f"{file}: {ref}" for file, ref in broken if ref.rpartition("/")[0] + "/" in folders]
        if gone:
            found.append(Finding("mod_incomplete", PROBLEM, t("self_check.mod_incomplete", name=name, default=(
                "Textures are missing in the mod \u201c{name}\u201d. Generate it again.")), f"{path}: " + "; ".join(gone[:20])))
    return found


_TEXTURE_PATH = re.compile(rb'"\s*/?(vehicles/[^"\r\n]+?)\.(?:dds|png|jpg|jpeg|tga)\s*"', re.I)


def _inside(path: str, packed: bool) -> tuple:
    if packed:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            texts = {n: z.read(n) for n in names if n.lower().endswith("materials.json")}
    else:
        names = [os.path.relpath(os.path.join(root, n), path).replace(os.sep, "/") for root, _dirs, files in os.walk(path) for n in files]
        texts = {}
        for n in names:
            if n.lower().endswith("materials.json"):
                with open(os.path.join(path, n), "rb") as f:
                    texts[n] = f.read()
    names = {n.lower() for n in names}
    there = {n.rpartition(".")[0] for n in names}
    texts = {n: re.sub(rb"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)).encode("utf-8", "surrogatepass"), text)
             for n, text in texts.items()}
    broken = {(file, match.group(1).decode("utf-8", "replace").lower())
              for file, text in texts.items() for match in _TEXTURE_PATH.finditer(text)}
    return names, sorted(one for one in broken if one[1] not in there)


def _same_skin_elsewhere(project) -> list:
    from core.model_preview import configs
    folders, own, found = skin_folders(project), [path for path, _packed in mod_paths(project)], []
    for mod in configs.game_mods():
        if any(_same(mod.path, path) for path in own):
            continue
        dirs = {name.lower().rpartition("/")[0] + "/" for name in configs._listing(mod.path)}
        for folder in folders.keys() & dirs:
            found.append(Finding("same_skin", PROBLEM, t("self_check.same_skin", skin=folders[folder], mod=os.path.basename(mod.path), default=(
                "Another mod, \u201c{mod}\u201d, also has a skin called \u201c{skin}\u201d for this vehicle. Only one of them can show up. "
                "Turn that mod off or rename your skin.")), f"{folder} in {mod.path}"))
    return found


def after_export(project) -> list:
    try:
        return [finding.text for finding in _same_skin_elsewhere(project)]
    except Exception as e:
        print(f"[WARNING] self_check: after_export: {type(e).__name__}: {e}")
        return []


def _game_log(project) -> list:
    from core import game_log
    logs = game_log.paths()
    if not logs:
        return []
    from core.file_ops import sanitize_mod_name
    words = [folder.rstrip("/") + "/" for folder in skin_folders(project)]
    name = sanitize_mod_name(project.get("mod_name") or "").lower()
    if name:
        words += [f"/{name}.zip", f"/unpacked/{name}/"]
    lines = game_log.complaints(game_log.read(logs[0]), words)
    if not lines:
        return []
    return [Finding("game_log", HINT, t("self_check.game_log", default=(
        "BeamNG.drive itself reported problems with this mod. They will be in the report.")), " || ".join(lines[:12]))]


_FOR_ALL = (_folders, _space, _memory, _update, _preview)
_FOR_PROJECT = (_templates, _files, _vehicles, _mod, _same_skin_elsewhere, _game_log)


def check(project=None) -> list:
    found, started = [], time.perf_counter()
    for one in _FOR_ALL + (_FOR_PROJECT if project and project.get("cars") else ()):
        try:
            found += one(project)
        except Exception as e:
            print(f"[WARNING] self_check: {one.__name__}: {type(e).__name__}: {e}")
            found.append(Finding("not_checked", INFO, "", f"{one.__name__}: {type(e).__name__}: {e}"))
    print(f"[DEBUG] self_check: {[f.key for f in found]} in {time.perf_counter() - started:.2f} s")
    return sorted(found, key=lambda f: (PROBLEM, HINT, INFO).index(f.level))
