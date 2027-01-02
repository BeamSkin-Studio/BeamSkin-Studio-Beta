from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
import zipfile
from dataclasses import dataclass
from typing import Optional

try:
    from core.settings import get_settings_path
except Exception:
    def get_settings_path():
        return os.path.join(os.path.expanduser("~"), "BeamSkinStudio", "data", "app_settings.json")

_LOCK = threading.Lock()


def _store_path() -> str:
    return os.path.join(os.path.dirname(get_settings_path()), "mod_locations.json")


def _norm(p: str) -> str:
    return os.path.normcase(os.path.abspath(p))


def _load() -> dict:
    try:
        with open(_store_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    path = _store_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def register(carid: str, mod_path: str, addon: bool = False) -> None:
    if not carid or not mod_path:
        return
    mod_path = os.path.abspath(mod_path)
    with _LOCK:
        data = _load()
        existing = [p for p in data.get(carid, []) if _norm(p) != _norm(mod_path)]
        data[carid] = existing + [mod_path] if addon else [mod_path] + existing
        try:
            _save(data)
        except OSError as e:
            print(f"[WARNING] mod_locations.register: {e}")


def forget(carid: str, mod_path: Optional[str] = None) -> None:
    with _LOCK:
        data = _load()
        if carid not in data:
            return
        if mod_path is None:
            del data[carid]
        else:
            data[carid] = [p for p in data[carid] if _norm(p) != _norm(mod_path)]
            if not data[carid]:
                del data[carid]
        try:
            _save(data)
        except OSError as e:
            print(f"[WARNING] mod_locations.forget: {e}")


def locations(carid: str) -> list[str]:
    return list(_load().get(carid, []))


def missing_locations(carid: str) -> list[str]:
    return [p for p in locations(carid) if not os.path.exists(p)]


@dataclass
class ModDaeSource:
    carid: str
    mod_path: str
    member: Optional[str]
    size: int
    label: str

    def key(self) -> str:
        return f"{_norm(self.mod_path)}|{self.member or ''}"


def _is_car_segment(parts: list[str], carid: str) -> bool:
    cid = carid.lower()
    for i, seg in enumerate(parts[:-1]):
        if seg == "vehicles" and i + 1 < len(parts) - 1 and parts[i + 1] == cid:
            return True
    return False


_COMPILED_EXTS = (".cdae", ".cached.dts")


def _model_stem(name: str) -> str:
    low = name.replace("\\", "/").lower()
    for ext in (".cached.dts", ".cdae", ".dae"):
        if low.endswith(ext):
            return low[: -len(ext)]
    return low


def _keep_models(names: list[str], compiled: bool = True) -> set[str]:
    daes = [n for n in names if n.lower().endswith(".dae")]
    stems = {_model_stem(n) for n in daes}
    keep = set(daes)
    if not compiled:
        return keep
    for n in names:
        if n.lower().endswith(_COMPILED_EXTS) and _model_stem(n) not in stems:
            stems.add(_model_stem(n))
            keep.add(n)
    return keep


def _scan_location(carid: str, path: str, compiled: bool = False) -> list[ModDaeSource]:
    out: list[ModDaeSource] = []
    name = os.path.basename(path.rstrip("\\/"))
    if os.path.isfile(path):
        if path.lower().endswith((".dae",) + (_COMPILED_EXTS if compiled else ())):
            out.append(ModDaeSource(carid, path, None, os.path.getsize(path), f"{name} (mod)"))
        elif zipfile.is_zipfile(path):
            try:
                with zipfile.ZipFile(path) as z:
                    infos = [i for i in z.infolist() if not i.is_dir()]
                    keep = _keep_models([i.filename for i in infos], compiled)
                    for info in infos:
                        if info.filename not in keep:
                            continue
                        out.append(ModDaeSource(
                            carid, path, info.filename, info.file_size,
                            f"{name} › {info.filename}"))
            except (OSError, zipfile.BadZipFile) as e:
                print(f"[WARNING] mod_locations: cannot read {path!r}: {e}")
    elif os.path.isdir(path):
        for dirpath, _dirs, files in os.walk(path):
            keep = _keep_models(files, compiled)
            for fn in files:
                if fn not in keep:
                    continue
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, path)
                try:
                    size = os.path.getsize(full)
                except OSError:
                    continue
                out.append(ModDaeSource(carid, full, None, size, f"{name} › {rel}"))
    return out


def _squash(text: str) -> str:
    return "".join(c for c in text.lower() if c.isalnum())


def _rank(carid: str, src: ModDaeSource):
    name = src.member if src.member is not None else src.mod_path
    norm = name.replace("\\", "/")
    stem = _squash(os.path.splitext(os.path.basename(norm))[0])
    cid = _squash(carid)
    if stem == cid:
        name_rank = 0
    elif cid and cid in stem:
        name_rank = 1
    else:
        name_rank = 2
    in_car_dir = 0 if _is_car_segment(norm.lower().split("/"), carid) else 1
    return (name_rank, in_car_dir, -src.size)


def _sorted(carid: str, sources: list[ModDaeSource]) -> list[ModDaeSource]:
    return sorted(sources, key=lambda s: _rank(carid, s))


def find_dae_sources(carid: str, compiled: bool = False) -> list[ModDaeSource]:
    results: list[ModDaeSource] = []
    seen: set[str] = set()
    for loc in locations(carid):
        if not os.path.exists(loc):
            continue
        for s in _scan_location(carid, loc, compiled):
            if s.key() not in seen:
                seen.add(s.key())
                results.append(s)
    return _sorted(carid, results)


def probe(carid: str, path: str) -> list[ModDaeSource]:
    return _sorted(carid, _scan_location(carid, path))


def _cache_note(path: str, written: bool) -> None:
    try:
        from core.model_preview import disk_cache
        if written:
            disk_cache.note_written(os.path.getsize(path))
        else:
            disk_cache.note_used(path)
    except Exception:
        pass


def _cache_path(src: ModDaeSource) -> str:
    if src.member is None:
        return src.mod_path
    try:
        mtime = int(os.path.getmtime(src.mod_path))
    except OSError:
        mtime = 0
    h = hashlib.sha1(f"{src.key()}|{mtime}".encode("utf-8")).hexdigest()[:16]
    return os.path.join(tempfile.gettempdir(), "bss_uv_cache", h, os.path.basename(src.member))


def materialize(src: ModDaeSource) -> str:
    from core.model_preview.vehicle_fs import UNPACK_LOCK
    with UNPACK_LOCK:
        return _materialize(src)


def _materialize(src: ModDaeSource) -> str:
    dest = _cache_path(src)
    if src.member is None:
        if not os.path.isfile(dest):
            raise ValueError(f"Model file no longer exists: {dest}")
        return dest
    if os.path.isfile(dest) and os.path.getsize(dest) == src.size:
        _cache_note(dest, written=False)
        return dest
    if not os.path.isfile(src.mod_path):
        raise ValueError(f"Mod archive no longer exists: {src.mod_path}")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    from core.model_preview.vehicle_fs import extract_member
    extract_member(src.mod_path, src.member, dest)
    _cache_note(dest, written=True)
    return dest
