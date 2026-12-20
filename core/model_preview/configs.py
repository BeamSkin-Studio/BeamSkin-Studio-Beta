from __future__ import annotations

import json
import os
import posixpath
import threading
import zipfile
from dataclasses import dataclass, field
from typing import Optional

from .jbeam_reader import decode_bytes, parse_loose_json
from .vehicle_fs import find_beamng_content

VANILLA, MOD, CUSTOM = "vanilla", "mod", "custom"
ORIGIN_ORDER = {VANILLA: 0, MOD: 1, CUSTOM: 2}
_THUMB_EXTS = (".jpg", ".jpeg", ".png")


@dataclass
class ConfigEntry:
    carid: str
    stem: str
    name: str
    origin: str
    source_label: str
    root: str
    vpath: str
    config_type: str = ""
    is_default: bool = False
    extra_roots: tuple = ()
    info: dict = field(default_factory=dict)
    design_slots: Optional[frozenset] = None

    @property
    def key(self) -> str:
        return f"{self.origin}|{os.path.normcase(self.root)}|{self.vpath.casefold()}"


def _read(root: str, vpath: str) -> Optional[bytes]:
    try:
        if os.path.isdir(root):
            with open(os.path.join(root, *vpath.split("/")), "rb") as f:
                return f.read()
        with zipfile.ZipFile(root) as z:
            name = _zip_name(z, vpath)
            return z.read(name) if name else None
    except (OSError, KeyError, zipfile.BadZipFile):
        return None


def _zip_name(z: zipfile.ZipFile, vpath: str) -> Optional[str]:
    want = vpath.casefold()
    for name in z.namelist():
        if name.replace("\\", "/").lstrip("/").casefold() == want:
            return name
    return None


def _json(data: Optional[bytes]):
    if not data:
        return None
    try:
        return parse_loose_json(decode_bytes(data))
    except (ValueError, KeyError):
        return None


_LIST_CACHE: dict = {}
_LIST_LOCK = threading.Lock()


def _listing(root: str) -> list[str]:
    try:
        stamp = os.stat(root).st_mtime_ns
    except OSError:
        return []
    with _LIST_LOCK:
        hit = _LIST_CACHE.get(root)
        if hit is not None and hit[0] == stamp:
            return hit[1]
    out: list[str] = []
    try:
        if os.path.isdir(root):
            base = os.path.join(root, "vehicles")
            for folder, _dirs, names in os.walk(base):
                for n in names:
                    out.append(os.path.relpath(os.path.join(folder, n), root).replace("\\", "/"))
        elif zipfile.is_zipfile(root):
            with zipfile.ZipFile(root) as z:
                out = [n.replace("\\", "/").lstrip("/") for n in z.namelist()
                       if not n.endswith("/") and n.replace("\\", "/").lstrip("/").lower().startswith("vehicles/")]
    except (OSError, zipfile.BadZipFile) as e:
        print(f"[WARNING] model_preview.configs: cannot list {root}: {type(e).__name__}: {e}")
    with _LIST_LOCK:
        _LIST_CACHE[root] = (stamp, out)
    return out


def vehicle_dirs(root: str) -> set[str]:
    out = set()
    for vpath in _listing(root):
        parts = vpath.split("/")
        if len(parts) >= 3:
            out.add(parts[1].lower())
    return out


def user_folder() -> str:
    try:
        from core.settings import get_mods_folder_path
        mods = get_mods_folder_path() or ""
    except Exception:
        mods = ""
    if mods and os.path.isdir(mods):
        return os.path.dirname(os.path.normpath(mods))
    local = os.environ.get("LOCALAPPDATA", "")
    guess = os.path.join(local, "BeamNG", "BeamNG.drive", "current") if local else ""
    return guess if guess and os.path.isdir(guess) else ""


@dataclass
class ModInfo:
    name: str
    path: str
    active: bool = True


def game_mods(include_inactive: bool = False) -> list[ModInfo]:
    base = user_folder()
    if not base:
        return []
    mods_dir = os.path.join(base, "mods")
    out: list[ModInfo] = []
    seen: set[str] = set()

    def add(name, path, active):
        norm = os.path.normcase(os.path.abspath(path))
        if norm in seen or not os.path.exists(path):
            return
        seen.add(norm)
        if active or include_inactive:
            out.append(ModInfo(name, path, active))

    db = None
    try:
        with open(os.path.join(mods_dir, "db.json"), "r", encoding="utf-8") as f:
            db = json.load(f)
    except (OSError, ValueError):
        db = None
    if isinstance(db, dict) and isinstance(db.get("mods"), dict):
        for name, entry in db["mods"].items():
            if not isinstance(entry, dict):
                continue
            rel = entry.get("unpackedPath") or entry.get("fullpath") or ""
            if not isinstance(rel, str) or not rel:
                continue
            path = os.path.join(base, *rel.strip("/").split("/"))
            add(str(entry.get("modname") or name), path, bool(entry.get("active", True)))
        unpacked = os.path.join(mods_dir, "unpacked")
        if os.path.isdir(unpacked):
            for n in sorted(os.listdir(unpacked)):
                full = os.path.join(unpacked, n)
                if os.path.isdir(full):
                    add(n, full, True)
        return out
    for folder in (mods_dir, os.path.join(mods_dir, "repo")):
        if os.path.isdir(folder):
            for n in sorted(os.listdir(folder)):
                if n.lower().endswith(".zip"):
                    add(os.path.splitext(n)[0], os.path.join(folder, n), True)
    unpacked = os.path.join(mods_dir, "unpacked")
    if os.path.isdir(unpacked):
        for n in sorted(os.listdir(unpacked)):
            if os.path.isdir(os.path.join(unpacked, n)):
                add(n, os.path.join(unpacked, n), True)
    return out


def _registered_roots(carid: str) -> list[str]:
    try:
        from core.model_preview.variants import added_mod_roots
        return list(added_mod_roots(carid))
    except Exception as e:
        print(f"[WARNING] model_preview.configs: added mods unavailable: {type(e).__name__}: {e}")
        return []


def config_roots(carid: str) -> tuple[str, ...]:
    out = []
    for mod in game_mods():
        try:
            dirs = vehicle_dirs(mod.path)
        except Exception:
            continue
        if carid.lower() in dirs or "common" in dirs:
            out.append(mod.path)
    return tuple(out)


_TRANSLATIONS: Optional[dict] = None


def translate(text) -> str:
    global _TRANSLATIONS
    if not isinstance(text, str):
        return ""
    if "." not in text or " " in text:
        return text
    if _TRANSLATIONS is None:
        table: dict = {}
        content = find_beamng_content()
        folder = (os.path.join(os.path.dirname(content), "locales", "translations", "en-US")
                  if content else "")
        for name in ("main.translation.json", "vehiclesGenerated.translation.json"):
            try:
                with open(os.path.join(folder, name), "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    table.update({k: v for k, v in data.items() if isinstance(v, str)})
            except (OSError, ValueError):
                pass
        _TRANSLATIONS = table
    return _TRANSLATIONS.get(text, text)


def _entries_in(root: str, carid: str, origin: str, label: str, extra_roots=()) -> list[ConfigEntry]:
    prefix = f"vehicles/{carid}/".lower()
    files = {v.lower(): v for v in _listing(root) if v.lower().startswith(prefix)
             and "/" not in v[len(prefix):]}
    out = []
    for low, vpath in sorted(files.items()):
        if not low.endswith(".pc"):
            continue
        stem = posixpath.splitext(posixpath.basename(vpath))[0]
        info_v = files.get(f"{prefix}info_{stem.lower()}.json")
        info = _json(_read(root, info_v)) if info_v else None
        info = info if isinstance(info, dict) else {}
        name = translate(info.get("Configuration") or info.get("Name") or "") or stem
        if name.startswith("vehiclesData."):
            name = stem
        out.append(ConfigEntry(
            carid=carid, stem=stem, name=str(name), origin=origin, source_label=label,
            root=root, vpath=vpath, config_type=translate(str(info.get("Config Type") or "")),
            extra_roots=tuple(extra_roots), info=info))
    return out


def _default_stem(carid: str, content: str) -> str:
    info = _json(_read(os.path.join(content, "vehicles", f"{carid}.zip"), f"vehicles/{carid}/info.json"))
    if not isinstance(info, dict):
        return ""
    value = info.get("default_pc")
    if not isinstance(value, str) or not value.strip():
        return ""
    return posixpath.splitext(posixpath.basename(value.strip().replace("\\", "/")))[0]


def list_configs(carid: str) -> list[ConfigEntry]:
    if not carid:
        return []
    out: list[ConfigEntry] = []
    content = find_beamng_content()
    if content:
        game_zip = os.path.join(content, "vehicles", f"{carid}.zip")
        if os.path.isfile(game_zip):
            out += _entries_in(game_zip, carid, VANILLA, "BeamNG")
    seen_roots = set()
    for root in _registered_roots(carid):
        seen_roots.add(os.path.normcase(os.path.abspath(root)))
        label = os.path.splitext(os.path.basename(os.path.normpath(root)))[0]
        out += _entries_in(root, carid, MOD, label, (root,))
    for mod in game_mods():
        if os.path.normcase(os.path.abspath(mod.path)) in seen_roots:
            continue
        if carid.lower() not in vehicle_dirs(mod.path):
            continue
        out += _entries_in(mod.path, carid, MOD, mod.name, (mod.path,))
    base = user_folder()
    if base and os.path.isdir(os.path.join(base, "vehicles", carid)):
        out += _entries_in(base, carid, CUSTOM, "Your configs")
    default = _default_stem(carid, content) if content else ""
    for entry in out:
        entry.is_default = entry.origin == VANILLA and entry.stem.casefold() == default.casefold()
    out.sort(key=lambda e: (ORIGIN_ORDER.get(e.origin, 9), not e.is_default, e.name.casefold()))
    return out


def thumbnail_bytes(entry: ConfigEntry) -> Optional[bytes]:
    folder = posixpath.dirname(entry.vpath)
    for ext in _THUMB_EXTS:
        data = _read(entry.root, f"{folder}/{entry.stem}{ext}")
        if data:
            return data
    return None


def read_config(entry: ConfigEntry) -> Optional[dict]:
    from core.model_preview.variants import chosen_from_pc

    pc = _json(_read(entry.root, entry.vpath))
    if not isinstance(pc, dict):
        return None
    chosen = chosen_from_pc(pc)
    if chosen is None:
        return None
    license_name = pc.get("licenseName")
    chosen["__config"] = {
        "name": entry.name,
        "stem": entry.stem,
        "origin": entry.origin,
        "vanilla": entry.origin == VANILLA,
        "paints": pc.get("paints") if isinstance(pc.get("paints"), list) else None,
        "license": license_name if isinstance(license_name, str) else "",
        "model": pc.get("model") if isinstance(pc.get("model"), str) else "",
    }
    return chosen


def roots_for(entry: ConfigEntry) -> tuple[str, ...]:
    out = list(entry.extra_roots)
    for root in config_roots(entry.carid):
        if root not in out:
            out.append(root)
    return tuple(out)


def thumbnails(entries) -> dict[str, bytes]:
    by_root: dict[str, list] = {}
    for e in entries:
        by_root.setdefault(e.root, []).append(e)
    out: dict[str, bytes] = {}
    for root, group in by_root.items():
        try:
            if os.path.isdir(root):
                for e in group:
                    data = thumbnail_bytes(e)
                    if data:
                        out[e.key] = data
                continue
            with zipfile.ZipFile(root) as z:
                names = {n.replace("\\", "/").lstrip("/").casefold(): n for n in z.namelist()}
                for e in group:
                    folder = posixpath.dirname(e.vpath)
                    for ext in _THUMB_EXTS:
                        real = names.get(f"{folder}/{e.stem}{ext}".casefold())
                        if real:
                            out[e.key] = z.read(real)
                            break
        except (OSError, zipfile.BadZipFile) as err:
            print(f"[WARNING] model_preview.configs: thumbnails of {root}: {type(err).__name__}: {err}")
    return out


def _is_design_slot(slot: str) -> bool:
    return slot.startswith(("paint_design", "skin_design"))


def _slots_of_pc(data: Optional[bytes]) -> frozenset:
    pc = _json(data)
    parts = pc.get("parts") if isinstance(pc, dict) else None
    if not isinstance(parts, dict):
        parts = pc if isinstance(pc, dict) else {}
    return frozenset(k.strip().casefold() for k in parts if isinstance(k, str) and k.strip())


def read_design_slots(entries) -> None:
    by_root: dict[str, list] = {}
    for e in entries:
        if e.design_slots is None:
            by_root.setdefault(e.root, []).append(e)
    for root, group in by_root.items():
        try:
            if os.path.isdir(root):
                for e in group:
                    e.design_slots = _slots_of_pc(_read(root, e.vpath))
                continue
            with zipfile.ZipFile(root) as z:
                names = {n.replace("\\", "/").lstrip("/").casefold(): n for n in z.namelist()}
                for e in group:
                    real = names.get(e.vpath.casefold())
                    e.design_slots = _slots_of_pc(z.read(real) if real else None)
        except (OSError, zipfile.BadZipFile) as err:
            print(f"[WARNING] model_preview.configs: design slots of {root}: {type(err).__name__}: {err}")
            for e in group:
                e.design_slots = frozenset()


def _variant_slots(suffix: str) -> set:
    s = suffix.strip().casefold()
    return {f"skin_design_{s}", f"paint_design_{s}"}


def _rebadge_suffixes(carid: str) -> set:
    try:
        from core.config import get_rebadges_for
        return {s.strip().casefold() for s in get_rebadges_for(carid) if s and s.strip()}
    except Exception:
        return set()


def _has_variant(slots: frozenset, suffix: str, rebadges: set) -> bool:
    if slots & _variant_slots(suffix):
        return True
    return suffix in rebadges and any(
        x.startswith(suffix + "_") or x.endswith("_" + suffix) for x in slots)


def for_variant(entries, carid: str, variant: str = "", variant_suffixes=None) -> list:
    entries = list(entries)
    if variant_suffixes is None:
        try:
            from core.config import user_variant_suffixes
            variant_suffixes = user_variant_suffixes(carid)
        except Exception as e:
            print(f"[WARNING] model_preview.configs: variants of {carid}: {type(e).__name__}: {e}")
            variant_suffixes = []
    rebadges = _rebadge_suffixes(carid)
    suffixes = {s.strip().casefold() for s in variant_suffixes if s and s.strip()} | rebadges
    if variant:
        suffixes.add(variant.strip().casefold())
    if not suffixes or not entries:
        return entries
    read_design_slots(entries)
    if variant:
        mine = variant.strip().casefold()
        kept = [e for e in entries if _has_variant(e.design_slots, mine, rebadges)]
    else:
        kept = [e for e in entries
                if not any(_has_variant(e.design_slots, x, rebadges) for x in suffixes)]
    if not kept or len(kept) == len(entries):
        return entries
    print(f"[DEBUG] model_preview.configs: {carid} variant {variant or '(base)'!r}: "
          f"{len(kept)} of {len(entries)} configs")
    return kept
