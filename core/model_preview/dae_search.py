from __future__ import annotations

import json
import os
import re
import tempfile
from typing import Optional

from .cdae_geometry import COMPILED_SHAPE_EXTS, is_compiled_shape, object_names, shape_stem
from .mesh_matching import exact_names, match_mesh_names
from .vehicle_fs import VehicleFS

CACHE_DIR = os.path.join(tempfile.gettempdir(), "BeamSkinStudio_preview")

_NODE_TAG = re.compile(rb"<(?:[\w.-]+:)?node\b([^>]*)>")
_ATTR = re.compile(rb'\b(?:name|id)\s*=\s*"([^"]*)"')
_NAME_MEM: dict[str, frozenset] = {}
_NAME_DISK = os.path.join(CACHE_DIR, "dae_names.json")
_disk: Optional[dict] = None


def _disk_cache() -> dict:
    global _disk
    if _disk is None:
        try:
            with open(_NAME_DISK, "r", encoding="utf-8") as f:
                _disk = json.load(f)
            if not isinstance(_disk, dict):
                _disk = {}
        except (OSError, ValueError):
            _disk = {}
    return _disk


def _save_disk_cache():
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        tmp = _NAME_DISK + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_disk or {}, f)
        os.replace(tmp, _NAME_DISK)
    except OSError:
        pass


def _scene_node_names(data: bytes) -> frozenset[str]:
    return frozenset(
        attribute.decode("utf-8", "replace")
        for tag in _NODE_TAG.finditer(data)
        for attribute in _ATTR.findall(tag.group(1))
    )


def shape_files(vfs: VehicleFS, prefix: str, recursive: bool = True) -> list[str]:
    daes = vfs.files(prefix, ".dae", recursive=recursive)
    stems = {shape_stem(v) for v in daes}
    out = list(daes)
    for ext in COMPILED_SHAPE_EXTS:
        for vpath in vfs.files(prefix, ext, recursive=recursive):
            stem = shape_stem(vpath)
            if stem not in stems:
                stems.add(stem)
                out.append(vpath)
    return sorted(out, key=str.lower)


def dae_names(vfs: VehicleFS, vpath: str) -> frozenset:
    key = "scene-nodes|" + "|".join(str(p) for p in vfs.stamp(vpath))
    hit = _NAME_MEM.get(key)
    if hit is not None:
        return hit
    disk = _disk_cache()
    if key in disk:
        names = frozenset(disk[key])
    else:
        data = vfs.read(vpath)
        names = (frozenset(object_names(data)) if is_compiled_shape(vpath)
                 else _scene_node_names(data))
        disk[key] = sorted(names)
        _save_disk_cache()
    _NAME_MEM[key] = names
    return names


def _squash(text: str) -> str:
    return "".join(c for c in (text or "").lower() if c.isalnum())


def _common_asset_tokens(names) -> set[str]:
    tokens = {
        _squash(token)
        for name in names
        for token in re.findall(r"[a-z]+", name.lower())
        if len(token) >= 4
    }
    for name in names:
        normalized = _squash(name)
        if "wheel" in normalized or "rim" in normalized:
            tokens.add("wheel")
        if "tire" in normalized or "tyre" in normalized:
            tokens.add("tire")
        if "hubcap" in normalized or "lugnuts" in normalized:
            tokens.add("hubcap")
    return tokens


def find_extra_daes(
    vfs: VehicleFS,
    carid: str,
    variant: str,
    wanted: set[str],
    extra_dirs=(),
    shallow_dirs=(),
    mesh_dirs=None,
    exact_only=(),
) -> list[tuple[str, frozenset]]:
    if not wanted:
        return []
    exact_only = {n.casefold() for n in exact_only}
    names_of: dict[str, tuple] = {}

    def hits_of(vpath: str) -> frozenset:
        try:
            names = dae_names(vfs, vpath)
        except (OSError, KeyError):
            return frozenset()
        names_of[vpath] = tuple(names)
        return frozenset(match_mesh_names(wanted, names, exact_only))

    found: dict[str, frozenset] = {}
    scanned: set[str] = set()
    searches = [(f"vehicles/{carid}/", True), (f"vehicles/common/{carid}/", True)]
    searches += [(d, True) for d in extra_dirs] + [(d, False) for d in shallow_dirs]
    for d in list(extra_dirs) + list(shallow_dirs):
        low = d.lower()
        cut = low.find("/jbeam/")
        if cut > 0 and low.startswith("vehicles/common/"):
            pack = d[:cut + 1]
            if pack.count("/") >= 3 and (pack, True) not in searches:
                searches.append((pack, True))
    for prefix, recursive in searches:
        for vpath in shape_files(vfs, prefix, recursive=recursive):
            if vpath.lower() in scanned:
                continue
            scanned.add(vpath.lower())
            hits = hits_of(vpath)
            if hits:
                found[vpath] = hits

    covered = set()
    for vpath in found:
        covered |= {n for n in wanted if n.casefold() in exact_names(wanted, names_of.get(vpath, ()))}
    uncovered = set(wanted) - covered
    if uncovered:
        key = _squash(variant)
        tokens = _common_asset_tokens(uncovered)
        for vpath in shape_files(vfs, "vehicles/common/"):
            if vpath.lower() in scanned:
                continue
            path = _squash(vpath)
            if not ((key and key in path) or any(token in path for token in tokens)):
                continue
            hits = hits_of(vpath) & uncovered
            if hits:
                found[vpath] = frozenset(hits)

    exact_anywhere = set(exact_only)
    for vpath in found:
        exact_anywhere |= exact_names(wanted, names_of.get(vpath, ()))
    for vpath in list(found):
        hits = found[vpath] & frozenset(
            match_mesh_names(wanted, names_of.get(vpath, ()), exact_anywhere))
        if hits:
            found[vpath] = hits
        else:
            del found[vpath]

    if mesh_dirs:
        def rank(vpath: str, folder: str) -> int:
            if not folder:
                return 2
            where = vpath.rsplit("/", 1)[0].lower() + "/"
            if where == folder:
                return 0
            return 1 if where.startswith(folder) else 2

        picked: dict[str, set] = {}
        for name in sorted(wanted):
            options = [v for v, hits in found.items() if name in hits]
            if not options:
                continue
            folder = (mesh_dirs.get(name.casefold()) or "").lower()
            best = min(options, key=lambda v: (rank(v, folder), -len(found[v]), v))
            picked.setdefault(best, set()).add(name)
        return sorted(((v, frozenset(names)) for v, names in picked.items()),
                      key=lambda item: (-len(item[1]), item[0]))

    chosen: list[tuple[str, frozenset]] = []
    remaining = set(wanted)
    while remaining and found:
        vpath = max(found, key=lambda v: (len(found[v] & remaining), v))
        gain = found.pop(vpath) & remaining
        if not gain:
            break
        chosen.append((vpath, frozenset(gain)))
        remaining -= gain
    return chosen


def find_variant_daes(vfs: VehicleFS, carid: str, variant: str) -> list[str]:
    key = _squash(variant)
    if not key:
        return []
    car = _squash(carid)
    found: list[str] = []
    for prefix in (f"vehicles/{carid}/", f"vehicles/common/{carid}/", "vehicles/common/"):
        for vpath in shape_files(vfs, prefix):
            if key in _squash(vpath) and vpath not in found:
                found.append(vpath)
    own = [v for v in found if car and car in _squash(v)]
    return own or found
