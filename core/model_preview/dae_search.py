from __future__ import annotations

import json
import os
import re
import tempfile
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from .cdae_geometry import COMPILED_SHAPE_EXTS, is_compiled_shape, object_names, shape_stem
from .dae_geometry import keep_text, open_text
from .mesh_matching import MeshNames
from .vehicle_fs import VehicleFS

CACHE_DIR = os.path.join(tempfile.gettempdir(), "BeamSkinStudio_preview")

_KEY = "mesh-names-2"
_NODE_TAG = re.compile(rb"<(?:[\w.-]+:)?node\b([^>]*)>")
_ATTR = re.compile(rb'\b(?:name|id)\s*=\s*"([^"]*)"')
_NAME_MEM: dict[str, frozenset] = {}
_NAME_DISK = os.path.join(CACHE_DIR, "dae_names.json")
_disk: Optional[dict] = None
_unsaved = [False]
_WORKERS = max(1, min(6, (os.cpu_count() or 2) - 1))


def _disk_cache() -> dict:
    global _disk
    if _disk is None:
        try:
            with open(_NAME_DISK, "r", encoding="utf-8") as f:
                _disk = {k: v for k, v in json.load(f).items() if k.startswith(_KEY)}
        except (OSError, ValueError, AttributeError):
            _disk = {}
    return _disk


def _save_disk_cache():
    from . import disk_cache
    if not _unsaved[0] or not disk_cache.enabled():
        return
    _unsaved[0] = False
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        tmp = _NAME_DISK + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dict(_disk or {}), f)
        os.replace(tmp, _NAME_DISK)
    except OSError:
        pass


def _node_tags(data: bytes):
    if b"<COLLADA" not in data[:4096] or len(data) < 65536:
        yield from _NODE_TAG.finditer(data)
        return
    import numpy as np
    step = 1 << 22
    chars = np.frombuffer(data, dtype=np.uint8)
    for start in range(0, len(data), step):
        for i in np.flatnonzero(chars[start:start + step] == 60).tolist():
            i += start
            if data[i + 1:i + 2] == b"n":
                tag = _NODE_TAG.match(data, i)
                if tag is not None:
                    yield tag


def _outside_geometry(size: int, read) -> Optional[bytes]:
    step = 1 << 16
    head = read(0, step)
    while (first := head.find(b"<library_geometries")) < 0:
        if len(head) >= min(size, 1 << 22):
            return None
        step *= 8
        head = read(0, step)
    step = 1 << 18
    while True:
        start = max(first, size - step)
        tail = read(start, size - start)
        last = tail.rfind(b"</library_geometries>")
        if last >= 0:
            break
        if start == first:
            return None
        step *= 8
    text = head[:first] + tail[last:]
    if b"<library_visual_scenes" not in text or b"<instance_node" in text:
        return None
    return text


def _names_in(vfs: VehicleFS, vpath: str) -> frozenset[str]:
    shape = vfs.shape_file(vpath)
    if is_compiled_shape(vpath):
        return frozenset(object_names(shape))
    form = shape.compiled() if hasattr(shape, "compiled") else None
    names = object_names(form) if form is not None else None
    if names:
        return frozenset(names)
    size = vfs.size_in_parts(vpath)
    if size is not None:
        text = _outside_geometry(size, lambda start, length: vfs.read_part(vpath, start, length))
        return _scene_node_names(vfs.read(vpath) if text is None else text)
    data = open_text(shape)
    if data is None:
        data = vfs.read_many([vpath])[0]
        if data is None:
            data = vfs.read(vpath)
        keep_text(shape, data)
    text = _outside_geometry(len(data), lambda start, length: data[start:start + length])
    return _scene_node_names(data if text is None else text)


def _scene_node_names(data: bytes) -> frozenset[str]:
    return frozenset(
        attribute.decode("utf-8", "replace")
        for tag in _node_tags(data)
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


def _name_key(stamp: tuple) -> str:
    return "|".join((_KEY, *map(str, stamp)))


def _keep_names(key: str, names: frozenset) -> None:
    disk = _disk_cache()
    if key not in disk:
        disk[key] = sorted(names)
        _unsaved[0] = True
    _NAME_MEM[key] = names


def dae_names(vfs: VehicleFS, vpath: str) -> frozenset:
    key = _name_key(vfs.stamp(vpath))
    names = _NAME_MEM.get(key)
    if names is None:
        known = _disk_cache().get(key)
        names = _names_in(vfs, vpath) if known is None else frozenset(known)
        _keep_names(key, names)
    return names


def _read_names(vfs: VehicleFS, vpaths: list) -> None:
    def read(vpath):
        try:
            dae_names(vfs, vpath)
        except Exception:
            pass

    if len(vpaths) > 1:
        _disk_cache()
        with ThreadPoolExecutor(max_workers=min(_WORKERS, len(vpaths)),
                                thread_name_prefix="dae-names") as pool:
            list(pool.map(read, vpaths))


def read_common_names(vfs: VehicleFS) -> None:
    vpaths = shape_files(vfs, "vehicles/common/")
    for vpath, stamp in zip(vpaths, vfs.stamps(vpaths)):
        key = _name_key(stamp)
        if key in _NAME_MEM:
            continue
        try:
            shape = vfs.shape_file(vpath)
            if not is_compiled_shape(vpath):
                shape = shape.compiled() if hasattr(shape, "compiled") else None
            names = object_names(shape) if shape is not None else None
        except (OSError, ValueError):
            continue
        if names:
            _keep_names(key, frozenset(names))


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
) -> list[tuple[str, frozenset]]:
    if not wanted:
        return []
    looked_for = MeshNames(wanted)

    def hits_of(vpath: str) -> frozenset:
        try:
            return frozenset(looked_for.find(dae_names(vfs, vpath)))
        except (OSError, KeyError):
            return frozenset()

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
    todo = []
    for prefix, recursive in searches:
        for vpath in shape_files(vfs, prefix, recursive=recursive):
            if vpath.lower() in scanned:
                continue
            scanned.add(vpath.lower())
            todo.append(vpath)
    _read_names(vfs, todo)
    for vpath in todo:
        hits = hits_of(vpath)
        if hits:
            found[vpath] = hits

    uncovered = set(wanted).difference(*found.values())
    if uncovered:
        key = _squash(variant)
        tokens = _common_asset_tokens(uncovered)
        likely, others = [], []
        for vpath in shape_files(vfs, "vehicles/common/"):
            if vpath.lower() in scanned:
                continue
            path = _squash(vpath)
            named = (key and key in path) or any(token in path for token in tokens)
            (likely if named else others).append(vpath)
        for todo in (likely, others):
            if not uncovered:
                break
            _read_names(vfs, todo)
            read: set = set()
            for vpath in todo:
                hits = hits_of(vpath) & uncovered
                if hits:
                    found[vpath] = hits
                    read |= hits
            uncovered -= read
    _save_disk_cache()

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
