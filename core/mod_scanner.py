from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from core import mod_kinds, skin_finder

try:
    from core.localization import t as _t
except Exception as _loc_e:
    print(f"[WARNING] mod_scanner: core.localization unavailable "
          f"({type(_loc_e).__name__}: {_loc_e}), using key fallback")
    def _t(key: str, **kw) -> str: return key


@dataclass
class DiscoveredVehicle:
    carid:         str
    display_name:  str
    json_path:     Optional[str]
    jbeam_path:    Optional[str]
    image_path:    Optional[str]
    uv_map_paths:  List[str] = field(default_factory=list)
    from_zip:      bool = False
    temp_dir:      Optional[str] = None
    warnings:      List[str] = field(default_factory=list)
    info_json_path: Optional[str] = None
    plan:          Optional[skin_finder.SkinPlan] = None

    @property
    def ready(self) -> bool:
        return self.plan is not None and not self.plan.problem

    @property
    def status_text(self) -> str:
        parts = []
        parts.append("✓ JSON"  if self.json_path  else "✗ JSON")
        parts.append("✓ JBEAM" if self.jbeam_path else "✗ JBEAM")
        parts.append("✓ IMG"   if self.image_path else "— IMG")
        return "  ".join(parts)


@dataclass
class DiscoveredVariant:
    carid:        str
    suffix:       str
    display_name: str
    json_path:    Optional[str]
    jbeam_path:   Optional[str]
    image_path:   Optional[str]
    uv_map_paths: List[str] = field(default_factory=list)
    from_zip:     bool = False
    temp_dir:     Optional[str] = None
    warnings:     List[str] = field(default_factory=list)
    info_json_path: Optional[str] = None
    kind:         str = "variant"
    single_layer: bool = False
    new_materials: List[str] = field(default_factory=list)
    plan:         Optional[skin_finder.SkinPlan] = None
    car_name:     str = ""
    configs:      List[str] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return self.plan is not None and not self.plan.problem

    @property
    def folder_preview(self) -> str:
        return f"vehicles/{self.carid}/SKINNAME{self.suffix.upper()}/"


@dataclass
class Found:
    vehicles: List[DiscoveredVehicle] = field(default_factory=list)
    variants: List[DiscoveredVariant] = field(default_factory=list)
    addons:   List[mod_kinds.DiscoveredAddon] = field(default_factory=list)
    known:    List[str] = field(default_factory=list)
    temp_dir: Optional[str] = None
    reason:   Optional[str] = None


class ScanStopped(Exception):
    pass


def _nothing(*_args) -> bool:
    return False


def _has_vehicles(folder: str) -> bool:
    try:
        with os.scandir(folder) as found:
            return any(e.name.lower() == "vehicles" and e.is_dir() for e in found)
    except OSError:
        return False


def mods_in(path: str) -> List[str]:
    path = os.path.normpath(path)
    if not os.path.isdir(path) or _has_vehicles(path):
        return [path]
    for around, name in ((os.path.dirname(path), os.path.basename(path)),
                         (os.path.dirname(os.path.dirname(path)), os.path.basename(os.path.dirname(path)))):
        if name.lower() == "vehicles" and _has_vehicles(around):
            return [around]
    mods: List[str] = []
    folders = [path] + [os.path.join(path, n) for n in ("repo", "unpacked") if os.path.isdir(os.path.join(path, n))]
    for folder in folders:
        try:
            names = sorted(os.listdir(folder), key=str.lower)
        except OSError:
            continue
        mods += [os.path.join(folder, n) for n in names
                 if n.lower().endswith(".zip") or _has_vehicles(os.path.join(folder, n))]
    return mods or [path]


def scan_mod(path: str, known_carids: Optional[set] = None,
             progress=_nothing, stopped=_nothing, beside=()) -> Found:
    print(f"[mod_scanner] scan_mod: path={path!r} known_carids={len(known_carids) if known_carids else 0}")

    if not os.path.exists(path):
        return Found(reason=_t("mod_scanner.path_not_exist"))
    garage = mod_kinds.Garage(beside)
    if os.path.isfile(path):
        if zipfile.is_zipfile(path):
            return _scan_zip(path, known_carids, progress, stopped, garage)
        print(f"[mod_scanner] scan_mod: file is not a zip: {path!r}")
        return Found(reason=_t("mod_scanner.zip_cut_off") if _is_cut_off(path) else _t("mod_scanner.not_a_zip"))
    if os.path.isdir(path):
        found = _scan_folder(path, known_carids, progress, stopped, _folder_files, garage, path)
        print(f"[mod_scanner] scan_mod: folder {path!r} -> {_summary(found)}")
        return found
    print(f"[mod_scanner] scan_mod: unrecognised path type for {path!r}")
    return Found(reason=_t("mod_scanner.unknown_path_type"))


def _is_cut_off(path: str) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(4) == b"PK\x03\x04"
    except OSError:
        return False


def _summary(found: Found) -> str:
    return (f"{len(found.vehicles)} vehicle(s), {len(found.variants)} variant(s), known={found.known}, "
            f"addons={[(a.kind, [c.carid for c in a.cars], a.fits) for a in found.addons]}, reason={found.reason!r}")


_READ_EXTS = (".json", ".jbeam", ".pc", ".jpg", ".jpeg", "materials.cs")
_MODEL_EXTS = (".dae", ".cdae", ".cached.dts")


def _unpack_needed(z: zipfile.ZipFile, target: str, progress, stopped) -> None:
    wanted = []
    for info in z.infolist():
        name = info.filename.lower()
        if "/mod_info/" in "/" + name and name.endswith("/info.json"):
            wanted.append((info, True))
            continue
        if info.is_dir() or "/vehicles/" not in "/" + name:
            continue
        base = name.rsplit("/", 1)[-1]
        if name.endswith(_READ_EXTS) or base == "default.png" or is_uv_map_name(base):
            wanted.append((info, True))
        elif name.endswith(_MODEL_EXTS):
            wanted.append((info, False))
    total = sum(i.compress_size for i, read in wanted if read) or 1
    done, failed, error = 0, 0, None
    for info, read in wanted:
        if stopped():
            raise ScanStopped()
        try:
            if read:
                z.extract(info, target)
            else:
                empty = zipfile.ZipInfo(info.filename)
                parts = [p for p in empty.filename.split("/") if p not in ("", ".", "..") and ":" not in p]
                path = os.path.join(target, *parts)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                open(path, "wb").close()
        except Exception as e:
            failed, error = failed + 1, e
            print(f"[WARNING] mod_scanner: {info.filename!r} not unpacked: {type(e).__name__}: {e}")
        if read:
            done += info.compress_size
            progress(0.8 * (done / total))
    if error is not None and failed == len(wanted):
        raise error


def _scan_zip(zip_path: str, known_carids: Optional[set], progress, stopped, garage: mod_kinds.Garage) -> Found:
    tmp = tempfile.mkdtemp(prefix="bss_scan_")
    print(f"[mod_scanner] _scan_zip: reading {zip_path!r} -> {tmp!r}")
    try:
        with zipfile.ZipFile(zip_path, "r") as z:
            _unpack_needed(z, tmp, progress, stopped)
            names = [name.lower() for name in z.namelist()]
        found = _scan_folder(
            tmp, known_carids, lambda part: progress(0.8 + 0.2 * part), stopped,
            lambda vehicles_dir: _zip_files(zip_path, tmp, vehicles_dir), garage, zip_path)
        if any(name.endswith(".zip") for name in names) and not any("vehicles/" in name for name in names):
            found.reason = _t("mod_scanner.zip_in_zip")
    except ScanStopped:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    except Exception as e:
        print(f"[ERROR] mod_scanner: failed to read ZIP {zip_path!r}: {type(e).__name__}: {e}")
        shutil.rmtree(tmp, ignore_errors=True)
        return Found(reason=_t("mod_scanner.extract_failed", error=str(e)))

    found.temp_dir = tmp
    for item in (*found.vehicles, *found.variants):
        item.from_zip = True
        item.temp_dir = tmp
    print(f"[mod_scanner] _scan_zip: {zip_path!r} -> {_summary(found)}")
    return found


def _folder_files(vehicles_dir: str):
    from core.model_preview.vehicle_fs import VehicleFS
    return VehicleFS([os.path.dirname(vehicles_dir)])


def _zip_files(zip_path: str, unpacked: str, vehicles_dir: str):
    from core.model_preview.vehicle_fs import VehicleFS
    inside = os.path.relpath(os.path.dirname(vehicles_dir), unpacked).replace("\\", "/")
    if inside == ".":
        return VehicleFS([zip_path])
    with zipfile.ZipFile(zip_path, "r") as z:
        for info in z.infolist():
            name = info.filename.replace("\\", "/").lower()
            if name.startswith(inside.lower() + "/vehicles/") and name.endswith(_MODEL_EXTS):
                z.extract(info, unpacked)
    return VehicleFS([os.path.dirname(vehicles_dir)])


def _scan_folder(root: str, known_carids: Optional[set], progress, stopped, open_files,
                 garage: mod_kinds.Garage, mod_path: str) -> Found:
    vehicles_dir = _find_vehicles_dir(root)
    if not vehicles_dir:
        print(f"[mod_scanner] _scan_folder: no vehicles/ directory found under {root!r}")
        return Found(reason=_t("mod_scanner.no_vehicles_dir"))
    try:
        entries = sorted(e.name for e in os.scandir(vehicles_dir) if e.is_dir())
    except OSError as e:
        print(f"[ERROR] mod_scanner: cannot list {vehicles_dir!r}: {type(e).__name__}: {e}")
        return Found(reason=_t("mod_scanner.cannot_read_dir"))
    print(f"[mod_scanner] _scan_folder: {vehicles_dir!r} has {entries}")

    found = Found()
    known = {k.lower(): k for k in known_carids or ()}
    texts = _folder_files(vehicles_dir)
    opened: list = []
    read: dict = {}

    def models():
        if not opened:
            opened.append(open_files(vehicles_dir))
        return opened[0]

    about = _mod_info(os.path.dirname(vehicles_dir))
    cars = [e for e in entries if e.lower() not in mod_kinds.SHARED_FOLDERS]
    try:
        for number, carid in enumerate(cars):
            if stopped():
                raise ScanStopped()
            progress(number / len(cars))
            car_dir = os.path.join(vehicles_dir, carid)
            files = skin_finder.CarFiles(texts, carid)
            meshes = _once(lambda: skin_finder.Meshes(models(), carid, read))
            listed = known.get(carid.lower())
            if listed:
                files.carid = carid = listed
            car = garage.find(carid, mod_path)
            if mod_kinds.holds_vehicle(files) and car.origin != mod_kinds.GAME:
                _scan_own_vehicle(found, carid, car_dir, files, meshes, bool(listed))
            else:
                _scan_addon(found, car, bool(listed), car_dir, files, meshes, models, about, mod_path)
        if not (found.vehicles or found.variants or found.addons or found.known):
            _scan_shared(found, vehicles_dir, entries, texts, about, mod_path)
    finally:
        for vfs in (texts, *opened):
            vfs.close()
    found.addons = _together(found.addons)
    return found


def _scan_own_vehicle(found: Found, carid: str, car_dir: str, files, meshes, listed: bool) -> None:
    if listed:
        found.known.append(carid)
        found.variants += _scan_for_slot_variants(carid, car_dir, files, meshes, not_these=skin_finder.main_slot(files))
        return
    vehicle = _scan_vehicle_dir(carid, car_dir, files, meshes)
    found.vehicles.append(vehicle)
    found.variants += _scan_for_slot_variants(carid, car_dir, files, meshes,
                                              not_these=(vehicle.plan.slot, *vehicle.plan.slot_types))


def _scan_addon(found: Found, car: mod_kinds.Car, listed: bool, car_dir: str, files, meshes, models, about: dict,
                mod_path: str) -> None:
    carid = car.carid
    bodies = _scan_for_variants(carid, car_dir)
    have = {v.suffix.lower() for v in bodies}
    bodies += [v for v in _scan_for_addon_variants(carid, car_dir) if v.suffix.lower() not in have]
    bodies += _scan_for_slot_variants(carid, car_dir, files, meshes, taken={v.suffix for v in bodies})
    addon = mod_kinds.Addon(files, car, models, meshes)
    try:
        kind = mod_kinds.BODY if bodies else addon.kind
        if kind == mod_kinds.BODY and car.origin == mod_kinds.GAME and not listed:
            kind = mod_kinds.PARTS
        if not kind:
            print(f"[mod_scanner] _scan_addon: {carid!r}: nothing that matters here")
            return
        covered = set()
        if kind == mod_kinds.BODY and not bodies:
            covered = _template_skin_bases(carid) or addon.skinned_by_car()
            body = addon.own_body(covered)
            if body is not None:
                bodies = [_own_body(addon, car, car_dir, about, *body)]
        print(f"[mod_scanner] _scan_addon: {carid!r} of {car.origin or 'nowhere'} {car.mod!r}: {kind}, "
              f"{len(addon.parts)} part(s), {addon.skins} skin(s), {len(addon.configs)} configuration(s), "
              f"bodywork={addon.work if kind != mod_kinds.SKINS else {}}, bodies={[v.suffix for v in bodies]}")
        for body in bodies:
            body.car_name = car.name
        found.variants += bodies
        if not bodies:
            word = addon.word() if kind == mod_kinds.BODY else ""
            found.addons.append(mod_kinds.DiscoveredAddon(
                kind, [car], _addon_name(about, car_dir, car, mod_path), _picture_with(car_dir, word),
                len(addon.configs), addon.skins, about.get("tag_line", ""), bool(covered)))
    finally:
        addon.close()


def _own_body(addon: mod_kinds.Addon, car: mod_kinds.Car, car_dir: str, about: dict, plan, stems: list) -> DiscoveredVariant:
    word = addon.word() or "addon"
    stems = sorted(stems) or addon.configs
    info = next((p for p in (os.path.join(car_dir, f"info_{stem}.json") for stem in stems) if os.path.isfile(p)), None)
    return DiscoveredVariant(
        carid=car.carid, suffix=word, display_name=_addon_name(about, car_dir, car, "") or word.title(),
        json_path=None, jbeam_path=None, image_path=_picture_with(car_dir, word, stems), info_json_path=info,
        kind="addon", single_layer=True, plan=plan, configs=stems,
        new_materials=[name.rsplit(".", 2)[0] for name in plan.materials])


def _scan_shared(found: Found, vehicles_dir: str, entries: list, texts, about: dict, mod_path: str) -> None:
    for folder in entries:
        if folder.lower() in mod_kinds.SHARED_FOLDERS and texts.files(f"vehicles/{folder}/"):
            car_dir = os.path.join(vehicles_dir, folder)
            car = mod_kinds.Car(folder, "", mod_kinds.GAME)
            found.addons.append(mod_kinds.DiscoveredAddon(
                mod_kinds.SHARED, [car], _addon_name(about, car_dir, car, mod_path), _picture_with(car_dir),
                len(_config_stems(car_dir)), 0, about.get("tag_line", "")))
            return


def _together(addons: list) -> list:
    rows: dict = {}
    for addon in addons:
        key = addon.kind if addon.kind != mod_kinds.BODY and addon.cars[0].origin else (addon.kind, addon.cars[0].carid)
        if key not in rows:
            rows[key] = addon
            continue
        rows[key].cars += addon.cars
        rows[key].configs += addon.configs
        rows[key].skins += addon.skins
        rows[key].image_path = rows[key].image_path or addon.image_path
    return list(rows.values())


def _mod_info(root: str) -> dict:
    folder = os.path.join(root, "mod_info")
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return {}
    for name in names:
        data = _read_json_lenient(os.path.join(folder, name, "info.json"))
        if isinstance(data, dict):
            return {k: " ".join(data[k].split()) for k in ("title", "tag_line") if isinstance(data.get(k), str)}
    return {}


def _addon_name(about: dict, car_dir: str, car: mod_kinds.Car, mod_path: str) -> str:
    if about.get("title"):
        return about["title"]
    shown = re.sub(r"[\[\](){}]", "", _config_selector_name(car_dir, ""))
    words = list(dict.fromkeys(shown.split()))
    if len(words) > 1 and " ".join(words).casefold() != car.name.casefold():
        return " ".join(words)
    name = os.path.basename(mod_path.rstrip("/\\"))
    return name[:-4] if name.lower().endswith(".zip") else name


def _picture_with(car_dir: str, word: str = "", stems=()) -> Optional[str]:
    try:
        pictures = [f for f in sorted(os.listdir(car_dir)) if f.lower().endswith((".jpg", ".jpeg"))]
    except OSError:
        return None
    best = ([f for f in pictures if os.path.splitext(f)[0] in stems]
            or [f for f in pictures if word and word in f.lower()] or pictures)
    return os.path.join(car_dir, best[0]) if best else None


def _once(make):
    made: list = []

    def get():
        if not made:
            made.append(make())
        return made[0]
    return get


def _find_vehicles_dir(root: str) -> Optional[str]:
    level = [root]
    while level:
        below: List[str] = []
        for folder in level:
            if os.path.basename(folder).lower() == "vehicles":
                print(f"[DEBUG] _find_vehicles_dir: found {folder!r}")
                return folder
            try:
                with os.scandir(folder) as found:
                    below += sorted(e.path for e in found if e.is_dir())
            except OSError:
                continue
        level = below
    print(f"[DEBUG] _find_vehicles_dir: no vehicles dir under {root!r}")
    return None


def _scan_vehicle_dir(carid: str, car_dir: str, files, meshes) -> DiscoveredVehicle:
    plan = skin_finder.find(files, meshes)
    root = os.path.dirname(os.path.dirname(car_dir))
    found = DiscoveredVehicle(
        carid=carid, display_name=_read_display_name(car_dir, carid),
        json_path=os.path.join(root, plan.source_json) if plan.source_json else None,
        jbeam_path=os.path.join(root, plan.source_jbeam) if plan.source_jbeam else None,
        image_path=_find_preview_image(car_dir), uv_map_paths=_find_uv_maps(car_dir),
        warnings=[plan.problem] if plan.problem else [], info_json_path=_find_info_json(car_dir), plan=plan,
    )
    print(f"[mod_scanner] _scan_vehicle_dir: {carid!r} {found.display_name!r} problem={plan.problem!r} "
          f"materials={list(plan.materials)} slot={plan.slot_types} image={found.image_path!r} "
          f"uv_maps={len(found.uv_map_paths)} info={found.info_json_path!r}")
    return found


def _scan_for_variants(carid: str, car_dir: str) -> List[DiscoveredVariant]:
    print(f"[DEBUG] _scan_for_variants: carid={carid!r} car_dir={car_dir!r}")
    results: List[DiscoveredVariant] = []

    try:
        files = os.listdir(car_dir)
    except OSError as e:
        print(f"[DEBUG] _scan_for_variants: cannot list {car_dir!r}: {e}")
        return results

    print(f"[DEBUG] _scan_for_variants: {len(files)} file(s) in {car_dir!r}")

    jbeam_by_suffix: dict[str, str] = {}
    json_by_suffix:  dict[str, str] = {}

    for f in files:
        lower = f.lower()

        if lower.endswith(".jbeam") and lower.startswith(f"{carid.lower()}_"):
            suffix = f[len(carid) + 1 : -6]
            fpath = os.path.join(car_dir, f)
            if _jbeam_is_skin(fpath):
                jbeam_by_suffix[suffix] = fpath
                print(f"[DEBUG] _scan_for_variants: jbeam suffix={suffix!r} -> {fpath!r}")

        if lower.endswith(".materials.json"):
            stem = f[: -len(".materials.json")]
            if "_" in stem:
                suffix = stem.rsplit("_", 1)[-1]
                json_by_suffix[suffix] = os.path.join(car_dir, f)
                print(f"[DEBUG] _scan_for_variants: json suffix={suffix!r} -> {json_by_suffix[suffix]!r}")

    all_suffixes = set(jbeam_by_suffix) | set(json_by_suffix)
    skip = {"main", "body", "base", "skin", "skins", "a", "b", "c"}
    uv_maps = _find_uv_maps(car_dir)
    info_json_path = _find_info_json(car_dir)
    print(f"[DEBUG] _scan_for_variants: all_suffixes={sorted(all_suffixes)} "
          f"uv_map_count={len(uv_maps)} info_json_path={info_json_path!r}")

    for suffix in sorted(all_suffixes):
        if suffix in skip or len(suffix) < 2:
            print(f"[DEBUG] _scan_for_variants: skipping suffix {suffix!r} "
                  f"(in skip list or too short)")
            continue
        json_path, jbeam_path = json_by_suffix.get(suffix), jbeam_by_suffix.get(suffix)
        if not json_path or not jbeam_path:
            print(f"[DEBUG] _scan_for_variants: skipping suffix {suffix!r} (json={json_path!r} jbeam={jbeam_path!r})")
            continue
        if _skins_only_own_materials(carid, json_path):
            print(f"[DEBUG] _scan_for_variants: skipping suffix {suffix!r} (skin materials of the car's own body)")
            continue
        results.append(DiscoveredVariant(
            carid=carid, suffix=suffix,
            display_name=suffix.replace("_", " ").title(),
            json_path=json_path,
            jbeam_path=jbeam_path,
            plan=skin_finder.find_in_files(carid, json_path, jbeam_path),
            image_path=_find_preview_image(car_dir),
            uv_map_paths=uv_maps,
            info_json_path=info_json_path,
        ))
        print(f"[DEBUG] _scan_for_variants: added variant suffix={suffix!r}")

    print(f"[DEBUG] _scan_for_variants: {carid!r} -> {len(results)} variant(s)")
    return results


_PAINT_SKIN_RE = re.compile(r"^(.+?)\.skin\.(.+)$", re.IGNORECASE)
_SKIN_MAP_KEYS = ("colorPaletteMap", "baseColorMap", "diffuseMap", "colorMap")


def _read_json_lenient(path: str):
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
    except OSError as e:
        print(f"[DEBUG] _read_json_lenient: {path!r}: {e}")
        return None
    for candidate in (text, re.sub(r",(\s*[}\]])", r"\1", re.sub(r"(?<![:\"])//[^\n]*", "", text)),
                      _strip_json_comments(text)):
        try:
            return json.loads(candidate, strict=False)
        except ValueError:
            continue
    return None


def _paint_skin_entries(path: str) -> dict:
    data = _read_json_lenient(path)
    if isinstance(data, dict):
        return {str(k): v for k, v in data.items()
                if _PAINT_SKIN_RE.match(str(k)) and isinstance(v, dict)}
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return {}
    return {k: {} for k in re.findall(r'^\s*"([^"]+\.skin\.[^"]+)"\s*:', text, re.M)}


def _template_skin_bases(carid: str) -> set:
    from core.settings import find_template_dir
    bases: set = set()
    for dirpath, _dirs, files in os.walk(find_template_dir(carid)):
        for fn in files:
            if fn.lower().endswith("materials.json"):
                for name in _paint_skin_entries(os.path.join(dirpath, fn)):
                    bases.add(_PAINT_SKIN_RE.match(name).group(1).casefold())
    return bases


def _skins_only_own_materials(carid: str, json_path: str) -> bool:
    entries = _paint_skin_entries(json_path)
    if not entries:
        return True
    own = _template_skin_bases(carid)
    if not own:
        return False
    return {_PAINT_SKIN_RE.match(n).group(1).casefold() for n in entries} <= own


def _skin_textures(entries: dict) -> dict:
    out: dict = {}
    for name, definition in entries.items():
        match = _PAINT_SKIN_RE.match(name)
        base, skin = match.group(1).casefold(), match.group(2).casefold()
        textures = out.setdefault(skin, {}).setdefault(base, set())
        stages = definition.get("Stages") if isinstance(definition, dict) else None
        for stage in stages if isinstance(stages, list) else []:
            if not isinstance(stage, dict):
                continue
            for key in _SKIN_MAP_KEYS:
                value = stage.get(key)
                if isinstance(value, str) and "skin" in os.path.basename(value).lower():
                    textures.add(value.strip().lstrip("/").casefold())
    return out


def _is_single_layer(entries: dict, own_bases: set) -> bool:
    verdicts = []
    for per_base in _skin_textures(entries).values():
        own = set().union(*[t for b, t in per_base.items() if b in own_bases] or [set()])
        new = set().union(*[t for b, t in per_base.items() if b not in own_bases] or [set()])
        if own and new:
            verdicts.append(bool(own & new))
    return bool(verdicts) and all(verdicts)


def _config_stems(car_dir: str) -> List[str]:
    try:
        return sorted(f[:-3] for f in os.listdir(car_dir) if f.lower().endswith(".pc"))
    except OSError:
        return []


def _scan_for_addon_variants(carid: str, car_dir: str) -> List[DiscoveredVariant]:
    try:
        subdirs = sorted(e for e in os.listdir(car_dir) if os.path.isdir(os.path.join(car_dir, e)))
    except OSError as e:
        print(f"[DEBUG] _scan_for_addon_variants: cannot list {car_dir!r}: {e}")
        return []
    if not subdirs:
        return []
    own_bases = _template_skin_bases(carid)
    stems = _config_stems(car_dir)
    results: List[DiscoveredVariant] = []
    for sub in subdirs:
        group_dir = os.path.join(car_dir, sub)
        daes, skin_jsons, skin_jbeams = [], [], []
        for dirpath, _dirs, files in os.walk(group_dir):
            for fn in sorted(files):
                low = fn.lower()
                path = os.path.join(dirpath, fn)
                if low.endswith(_MODEL_EXTS):
                    daes.append(path)
                elif low.endswith("materials.json"):
                    entries = _paint_skin_entries(path)
                    if entries:
                        skin_jsons.append((path, entries))
                elif low.endswith(".jbeam") and _jbeam_is_skin(path):
                    skin_jbeams.append(path)
        if not daes or not skin_jsons:
            print(f"[DEBUG] _scan_for_addon_variants: {sub!r}: daes={len(daes)} "
                  f"skin_jsons={len(skin_jsons)} -> not an add-on body")
            continue

        def new_bases(entries):
            return sorted({_PAINT_SKIN_RE.match(n).group(1).casefold() for n in entries} - own_bases)

        json_path, entries = max(skin_jsons, key=lambda item: (len(new_bases(item[1])), len(item[1])))
        added = new_bases(entries)
        if not added:
            print(f"[DEBUG] _scan_for_addon_variants: {sub!r}: skins only the car's own "
                  f"materials {sorted(own_bases)} -> a skin pack, not an add-on body")
            continue
        single_layer = _is_single_layer(entries, own_bases)

        suffix = re.sub(r"[^a-z0-9_]", "", sub.lower()) or "addon"
        jbeam_path = next((p for p in skin_jbeams if "skin" in os.path.basename(p).lower()),
                          skin_jbeams[0] if skin_jbeams else None)
        warnings: List[str] = []
        if not jbeam_path:
            warnings.append("No skin JBEAM (paint_design part) found in the add-on folder")

        key = suffix.replace("_", "")
        matching = [s for s in stems if key in s.lower().replace("_", "")]
        image_path = info_json_path = None
        for stem in matching + stems:
            for ext in (".jpg", ".jpeg"):
                candidate = os.path.join(car_dir, stem + ext)
                if image_path is None and os.path.isfile(candidate):
                    image_path = candidate
            info = os.path.join(car_dir, f"info_{stem}.json")
            if info_json_path is None and os.path.isfile(info):
                info_json_path = info
            if image_path and info_json_path:
                break

        label = sub.replace("_", " ").strip().title() or suffix.title()
        print(f"[DEBUG] _scan_for_addon_variants: {carid!r}+{suffix!r} json={json_path!r} "
              f"jbeam={jbeam_path!r} new_materials={added} single_layer={single_layer} "
              f"skins={len(_skin_textures(entries))}")
        results.append(DiscoveredVariant(
            carid=carid, suffix=suffix, display_name=label,
            json_path=json_path, jbeam_path=jbeam_path,
            image_path=image_path, uv_map_paths=_find_uv_maps(group_dir),
            warnings=warnings, info_json_path=info_json_path,
            kind="addon", single_layer=single_layer, new_materials=added,
            plan=skin_finder.find_in_files(carid, json_path, jbeam_path) if jbeam_path else None,
        ))
    return results


def _list_vehicle_files(car_dir: str, suffix: str) -> List[str]:
    results: List[str] = []
    suffix_lower = suffix.lower()
    for dirpath, _dirs, filenames in os.walk(car_dir):
        for fn in sorted(filenames):
            if fn.lower().endswith(suffix_lower):
                results.append(os.path.join(dirpath, fn))
    print(f"[DEBUG] _list_vehicle_files: car_dir={car_dir!r} suffix={suffix!r} -> "
          f"{len(results)} file(s)")
    return results


def _jbeam_is_skin(path: str) -> bool:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return "paint_design" in f.read()
    except OSError as e:
        print(f"[DEBUG] _jbeam_is_skin: OSError reading {path!r}: {e}")
        return False


_MAIN_SKIN_SLOT = "paint_design"


def _skin_parts(path: str) -> List[Tuple[str, str, str]]:
    try:
        from core.window_parts import parse_sjson
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            data = parse_sjson(f.read())
    except Exception as e:
        print(f"[DEBUG] _skin_parts: cannot parse {path!r}: {type(e).__name__}: {e}")
        return []
    out: List[Tuple[str, str, str]] = []
    if not isinstance(data, dict):
        return out
    for part in data.values():
        if not isinstance(part, dict):
            continue
        name = part.get("globalSkin") or part.get("skinName")
        slot = part.get("slotType")
        if isinstance(name, str) and name and isinstance(slot, str) and slot:
            skin_type = part.get("skinType") if isinstance(part.get("skinType"), str) else ""
            out.append((slot, skin_type, name))
    return out


def _is_paint_slot(slot: str, skin_type: str) -> bool:
    low = slot.lower()
    return (low == _MAIN_SKIN_SLOT or low.startswith(("paint_design_", "skin_design_"))
            or skin_type.lower() == _MAIN_SKIN_SLOT)


def _skin_slot_sets(car_dir: str) -> dict:
    by_slot: dict = {}
    for path in _list_vehicle_files(car_dir, ".jbeam"):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                head = f.read()
        except OSError:
            continue
        if "globalSkin" not in head and "skinName" not in head:
            continue
        per_file: dict = {}
        for slot, skin_type, name in _skin_parts(path):
            if _is_paint_slot(slot, skin_type):
                entry = per_file.setdefault(slot, {"names": set(), "skin_type": skin_type})
                entry["names"].add(name.casefold())
        for slot, entry in per_file.items():
            best = by_slot.get(slot)
            if best is None or len(entry["names"]) > len(best["names"]):
                by_slot[slot] = {"jbeam": path, "names": entry["names"],
                                 "skin_type": entry["skin_type"]}
    return by_slot


def _skin_json_for_names(car_dir: str, names: set) -> Optional[str]:
    best, best_hits = None, 0
    for path in _list_vehicle_files(car_dir, "materials.json"):
        hits = sum(1 for key in _paint_skin_entries(path)
                   if _PAINT_SKIN_RE.match(key).group(2).casefold() in names)
        if hits > best_hits:
            best, best_hits = path, hits
    return best


def _slot_suffix(carid: str, slot: str) -> str:
    low = slot.lower()
    for prefix in ("skin_design_", "paint_design_", f"{carid.lower()}_", "skin_"):
        if low.startswith(prefix):
            low = low[len(prefix):]
    return re.sub(r"[^a-z0-9_]", "", low).strip("_")


def _slot_owner_label(car_dir: str, slot: str, suffix: str, car_name: str = "") -> str:
    names: List[str] = []
    pattern = re.compile(r'\[\s*"' + re.escape(slot) + r'"\s*,')
    for path in _list_vehicle_files(car_dir, ".jbeam"):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        if not pattern.search(text):
            continue
        try:
            from core.window_parts import parse_sjson
            data = parse_sjson(text)
        except Exception:
            continue
        for part in (data.values() if isinstance(data, dict) else ()):
            if not isinstance(part, dict):
                continue
            rows = part.get("slots2") or part.get("slots") or []
            if any(isinstance(r, list) and r and r[0] == slot for r in rows):
                info = part.get("information") if isinstance(part.get("information"), dict) else {}
                if isinstance(info.get("name"), str) and info["name"].strip():
                    names.append(re.sub(r"\s*\([^)]*\)\s*$", "", info["name"]).strip())
    bases = sorted(set(n for n in names if n))
    title = suffix.replace("_", " ").title()
    if len(bases) == 1 and bases[0].casefold() not in car_name.casefold():
        return f"{bases[0]} ({title})"
    return title


def _config_with_slot(car_dir: str, slot: str) -> Optional[str]:
    for stem in _config_stems(car_dir):
        data = _read_json_lenient(os.path.join(car_dir, stem + ".pc"))
        parts = data.get("parts") if isinstance(data, dict) else None
        if isinstance(parts, dict) and parts.get(slot):
            return stem
    return None


def _scan_for_slot_variants(carid: str, car_dir: str, files, meshes, taken=(), not_these=()) -> List[DiscoveredVariant]:
    slot_sets = _skin_slot_sets(car_dir)
    taken = {s.lower() for s in taken}
    results: List[DiscoveredVariant] = []
    for slot, entry in sorted(slot_sets.items()):
        if slot.lower() == _MAIN_SKIN_SLOT or slot in not_these:
            continue
        suffix = _slot_suffix(carid, slot)
        if len(suffix) < 2 or suffix in taken:
            continue
        if not files.offers(slot):
            continue
        json_path = _skin_json_for_names(car_dir, entry["names"])
        if not json_path:
            print(f"[DEBUG] _scan_for_slot_variants: {carid!r} slot {slot!r}: no skin materials")
            continue
        plan = skin_finder.find(files, meshes, slot=slot)
        if plan.problem:
            continue
        taken.add(suffix)
        stem = _config_with_slot(car_dir, slot)
        image_path = info_json_path = None
        if stem:
            for ext in (".jpg", ".jpeg", ".png"):
                candidate = os.path.join(car_dir, stem + ext)
                if os.path.isfile(candidate):
                    image_path = candidate
                    break
            candidate = os.path.join(car_dir, f"info_{stem}.json")
            if os.path.isfile(candidate):
                info_json_path = candidate
        label = _slot_owner_label(car_dir, slot, suffix, _read_display_name(car_dir, carid))
        print(f"[DEBUG] _scan_for_slot_variants: {carid!r}+{suffix!r} slot={slot!r} "
              f"json={json_path!r} jbeam={entry['jbeam']!r} skins={len(entry['names'])}")
        results.append(DiscoveredVariant(
            carid=carid, suffix=suffix, display_name=label,
            json_path=json_path, jbeam_path=entry["jbeam"],
            image_path=image_path,
            uv_map_paths=[p for p in _find_uv_maps(car_dir) if suffix in os.path.basename(p).lower()],
            info_json_path=info_json_path,
            kind="addon", single_layer=True, plan=plan,
        ))
    return results


_UV_KEYWORDS = ("uv", "uvmap", "uv_map", "uv_layout", "uv1_layout")
_UV_EXTS     = (".dds", ".png", ".jpg", ".jpeg", ".pdn")

_UV_TYPE_QUALIFIERS = (
    ".color", ".colour", ".data", ".normal", ".nrm",
    ".metallic", ".roughness", ".alpha", ".ao",
    "_d", "_n", "_s", "_f",
    "_rhd", "_lhd",
)

_UV_FUNC_KEYWORDS = (
    "headlight", "foglight", "taillight", "brakelight", "turnlight",
    "reverselight", "interiorlight",
    "climatescreens", "entertainmentscreen", "screen", "display",
    "texgrid", "checkerboard",
    "temporarymesh",
)

_UV_MAX_UNDERSCORES = 3


def is_uv_map_name(fn: str) -> bool:
    lower = fn.lower()
    if not any(lower.endswith(ext) for ext in _UV_EXTS):
        return False
    stem = os.path.splitext(lower)[0]
    if not any(kw in stem for kw in _UV_KEYWORDS):
        return False
    if any(stem.endswith(q) or (q + ".") in stem for q in _UV_TYPE_QUALIFIERS):
        return False
    if any(kw in stem for kw in _UV_FUNC_KEYWORDS):
        return False
    return stem.count("_") <= _UV_MAX_UNDERSCORES


def _find_uv_maps(car_dir: str) -> List[str]:
    print(f"[DEBUG] _find_uv_maps: walking {car_dir!r}")
    results: List[str] = []
    seen: set = set()

    for dirpath, _dirs, filenames in os.walk(car_dir):
        for fn in sorted(filenames):
            if not is_uv_map_name(fn):
                continue

            full_path = os.path.join(dirpath, fn)
            if full_path not in seen:
                seen.add(full_path)
                results.append(full_path)
                print(f"[DEBUG] _find_uv_maps: matched {full_path!r}")

    result = sorted(results)
    print(f"[DEBUG] _find_uv_maps: {car_dir!r} -> {len(result)} match(es)")
    return result


def _find_preview_image(car_dir: str) -> Optional[str]:
    for name in ("default.jpg", "default.jpeg", "default.png"):
        p = os.path.join(car_dir, name)
        if os.path.isfile(p):
            print(f"[DEBUG] _find_preview_image: matched default name -> {p!r}")
            return p
    try:
        for f in sorted(os.listdir(car_dir)):
            if f.lower().endswith((".jpg", ".jpeg")):
                p = os.path.join(car_dir, f)
                print(f"[DEBUG] _find_preview_image: falling back to first jpg -> {p!r}")
                return p
    except OSError as e:
        print(f"[DEBUG] _find_preview_image: OSError listing {car_dir!r}: {e}")
    print(f"[DEBUG] _find_preview_image: no preview image found in {car_dir!r}")
    return None


_INFO_JSON_RE = re.compile(r'^info_.+\.json$', re.IGNORECASE)


def _find_info_json(car_dir: str) -> Optional[str]:
    print(f"[DEBUG] _find_info_json: walking {car_dir!r}")
    candidates: List[str] = []
    for dirpath, _dirs, filenames in os.walk(car_dir):
        for fn in sorted(filenames):
            if _INFO_JSON_RE.match(fn):
                candidates.append(os.path.join(dirpath, fn))

    print(f"[DEBUG] _find_info_json: {len(candidates)} candidate(s): {candidates}")

    if not candidates:
        return None
    if len(candidates) == 1:
        print(f"[DEBUG] _find_info_json: only one candidate -> {candidates[0]!r}")
        return candidates[0]

    def load(path: str) -> Optional[dict]:
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                return json.loads(_strip_json_comments(f.read()))
        except Exception as e:
            print(f"[DEBUG] _find_info_json.load: could not parse {path!r}: {e}")
            return None

    parsed = {p: load(p) for p in candidates}

    standard = [
        p for p, data in parsed.items()
        if data is not None and not data.get("isAuxiliary") and "Power" in data
    ]
    pool = standard or candidates
    print(f"[DEBUG] _find_info_json: standard={standard} pool_size={len(pool)}")

    def score(path: str) -> Tuple[int, int]:
        data = parsed.get(path)
        if not data:
            return (0, 0)
        is_factory = str(data.get("Config Type", "")).lower() == "factory"
        try:
            population = int(data.get("Population", 0) or 0)
        except (TypeError, ValueError) as _exc:
            print(f"[WARNING] score: {type(_exc).__name__}: {_exc}")
            population = 0
        return (1 if is_factory else 0, population)

    chosen = max(pool, key=score)
    print(f"[DEBUG] _find_info_json: chosen -> {chosen!r} (score={score(chosen)})")
    return chosen


def _strip_json_comments(text: str) -> str:
    text = re.sub(r'(?<!:)//[^\n]*', '', text)
    text = re.sub(r',(\s*[}\]])', r'\1', text)
    text = re.sub(r'(["\d\w\]}])\s*\n(\s*")', r'\1,\n\2', text)
    return text


_BRAND_RE = re.compile(r'"[Bb]rand"\s*:\s*"([^"]*)"')
_NAME_RE  = re.compile(r'"[Nn]ame"\s*:\s*"([^"]*)"')


def _extract_brand_name_fallback(raw: str) -> Tuple[str, str]:
    brand_match = _BRAND_RE.search(raw)
    name_match  = _NAME_RE.search(raw)
    brand = brand_match.group(1).strip() if brand_match else ""
    name  = name_match.group(1).strip() if name_match else ""
    return brand, name


def _config_selector_name(car_dir: str, model_name: str) -> str:
    from core.model_preview.configs import translate
    counts: dict = {}
    try:
        names = os.listdir(car_dir)
    except OSError:
        return ""
    for fname in names:
        low = fname.lower()
        if not (low.startswith("info_") and low.endswith(".json")):
            continue
        data = _read_json_lenient(os.path.join(car_dir, fname))
        if not isinstance(data, dict):
            continue
        brand = data.get("Brand") or data.get("brand")
        brand = translate(brand).strip()
        if not brand:
            continue
        sub = data.get("vehicleSelectorSubCluster")
        sub = " ".join(translate(sub).split())
        if sub:
            label = sub if sub.casefold().startswith(brand.casefold()) else f"{brand} {sub}"
        elif model_name:
            label = f"{brand} {model_name}"
        else:
            label = brand
        counts[label] = counts.get(label, 0) + 1
    if not counts:
        return ""
    return max(sorted(counts), key=lambda k: counts[k])


def _read_display_name(car_dir: str, carid: str) -> str:
    print(f"[DEBUG] _read_display_name: car_dir={car_dir!r} carid={carid!r}")
    candidates: List[str] = []
    try:
        for entry in os.scandir(car_dir):
            if entry.name.lower() == "info.json" and entry.is_file():
                candidates.append(entry.path)
    except OSError as e:
        print(f"[DEBUG] _read_display_name: OSError scanning {car_dir!r}: {e}")

    p = candidates[0] if candidates else ""
    print(f"[DEBUG] _read_display_name: candidates={candidates} using={p!r}")

    if p:
        raw = ""
        try:
            with open(p, "r", encoding="utf-8-sig") as f:
                raw = f.read()
            data  = json.loads(_strip_json_comments(raw))
            from core.model_preview.configs import translate
            brand = translate(data.get("Brand") or data.get("brand")).strip()
            name  = translate(data.get("Name")  or data.get("name")).strip()
            print(f"[DEBUG] _read_display_name: brand={brand!r} name={name!r}")
            if brand and name:
                result = f"{brand} {name}"
                print(f"[DEBUG] _read_display_name: -> {result!r}")
                return result
            selector = _config_selector_name(car_dir, name)
            if selector:
                print(f"[DEBUG] _read_display_name: -> {selector!r} (from config info files)")
                return selector
            if name:
                print(f"[DEBUG] _read_display_name: -> {name!r}")
                return name
            if brand:
                print(f"[DEBUG] _read_display_name: -> {brand!r}")
                return brand
        except Exception as e:
            print(f"[mod_scanner] Failed to parse info.json at {p}: {type(e).__name__}: {e}")
            if raw:
                brand, name = _extract_brand_name_fallback(raw)
                print(f"[DEBUG] _read_display_name: regex fallback brand={brand!r} name={name!r}")
                if brand and name:
                    result = f"{brand} {name}"
                    print(f"[DEBUG] _read_display_name: -> {result!r} (regex fallback)")
                    return result
                if name:
                    return name
                if brand:
                    return brand
    else:
        print(f"[mod_scanner] No info.json found in {car_dir!r}")

    fallback = carid.replace("_", " ").title()
    print(f"[DEBUG] _read_display_name: falling back to carid-derived name -> {fallback!r}")
    return fallback
