from __future__ import annotations

import json
import os
import re
from typing import Callable, Iterable, Optional

from core.model_preview import bng_material as bm

SKIN_VPATH = "\0skin"
VARIANT_VPATH = "\0variant"


def template_dirs(carid: str, variant: str = "", roots: Optional[Iterable[str]] = None) -> list[str]:
    if not carid:
        return []
    if roots is None:
        try:
            from core.file_ops import _get_vehicle_roots
            roots = _get_vehicle_roots()
        except Exception as e:
            print(f"[WARNING] model_preview.skin_template: {type(e).__name__}: {e}")
            return []
    wanted = ["skinname"] + ([f"skinname{variant.lower()}"] if variant else [])
    out = []
    for target in wanted:
        for root in roots:
            folder = os.path.join(root, carid)
            try:
                entries = os.listdir(folder)
            except OSError:
                continue
            hit = next((e for e in entries if e.lower() == target
                        and os.path.isdir(os.path.join(folder, e))), None)
            if hit:
                out.append(os.path.join(folder, hit))
                break
    return out


_COMMENTS = re.compile(r'("(?:[^"\\]|\\.)*")|//[^\n]*')
_LAST_COMMAS = re.compile(r'("(?:[^"\\]|\\.)*")|,(?=\s*[}\]])')


def _read_json_lenient(path: str):
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        return parse_json_lenient(f.read())


def parse_json_lenient(text: str):
    for pattern in (_COMMENTS, _LAST_COMMAS):
        text = pattern.sub(lambda found: found.group(1) or "", text)
    return json.loads(text, strict=False)


def _base_key(name: str) -> Optional[str]:
    parts = name.split(".")
    if len(parts) < 3 or not parts[-1].lower().startswith("skinname"):
        return None
    return ".".join(parts[:-2]).casefold() or None


def _entries(folder: str, quiet: bool = False):
    files = []
    for root, _dirs, names in os.walk(folder):
        files += [os.path.join(root, n) for n in names
                  if n.lower() == "materials.json" or n.lower().endswith(".materials.json")]
    for path in sorted(files):
        try:
            data = _read_json_lenient(path)
        except (OSError, ValueError) as e:
            if not quiet:
                print(f"[WARNING] model_preview.skin_template: {path}: {type(e).__name__}: {e}")
            continue
        if not isinstance(data, dict):
            continue
        for name, definition in data.items():
            key = _base_key(str(name))
            if key is not None and isinstance(definition, dict):
                yield key, str(name), definition


def variant_materials(carid: str, variant: str) -> Optional[frozenset]:
    dirs = template_dirs(carid, variant)
    if len(dirs) < 2:
        return None
    normal, own = ({key for key, _name, _definition in _entries(folder, quiet=True)} for folder in dirs)
    return frozenset(own - normal) or None if normal else None


class _TemplateVFS:

    def __init__(self, vfs):
        self._vfs = vfs

    def exists(self, vpath: str) -> bool:
        if "/skinname" in "/" + vpath.lower():
            return True
        return self._vfs.exists(vpath)


def template_materials(dirs: Iterable[str], carid: str, vfs, load: Callable,
                       variant_keys: Iterable[str] = (), variant_dir: Optional[str] = None,
                       quiet: bool = False) -> dict:
    variant_keys = {k.casefold() for k in variant_keys}
    tvfs = _TemplateVFS(vfs)
    cache: dict = {}
    out: dict = {}
    for folder in dirs:
        is_variant_dir = variant_dir is not None and os.path.normcase(folder) == os.path.normcase(variant_dir)
        base_dir = f"vehicles/{carid}/{os.path.basename(folder)}"
        for key, name, definition in _entries(folder, quiet):
            if key in out and not is_variant_dir:
                continue
            try:
                material = bm.parse_material(definition, base_dir, tvfs, name)
            except Exception as e:
                if not quiet:
                    print(f"[WARNING] model_preview.skin_template: {name}: {type(e).__name__}: {e}")
                continue
            if material is None:
                continue
            placeholder = VARIANT_VPATH if (is_variant_dir and key in variant_keys) else SKIN_VPATH
            loaded = bm.LoadedMaterial(material)
            has_skin = False
            for layer in material.layers:
                for map_type, vpath in list(layer.maps.items()):
                    if "/skinname" in "/" + vpath.lower():
                        if map_type == bm.BASECOLOR:
                            layer.maps[map_type] = placeholder
                            loaded.srgb[placeholder] = True
                            has_skin = True
                        else:
                            del layer.maps[map_type]
                        continue
                    if vpath not in cache:
                        try:
                            cache[vpath] = load(vpath)
                        except Exception as e:
                            if not quiet:
                                print(f"[WARNING] model_preview.skin_template: {vpath}: "
                                      f"{type(e).__name__}: {e}")
                            cache[vpath] = None
                    image = cache[vpath]
                    if image is None:
                        del layer.maps[map_type]
                        continue
                    loaded.images[vpath] = image
                    loaded.srgb[vpath] = loaded.srgb.get(vpath, False) or bm.is_srgb_texture(vpath, map_type)
            if has_skin:
                out[key] = loaded
    return out


def placeholder_of(loaded) -> Optional[str]:
    for layer in loaded.material.layers:
        for vpath in layer.maps.values():
            if vpath in (SKIN_VPATH, VARIANT_VPATH):
                return vpath
    return None


__all__ = ["SKIN_VPATH", "VARIANT_VPATH", "template_dirs", "template_materials", "variant_materials",
           "placeholder_of"]
