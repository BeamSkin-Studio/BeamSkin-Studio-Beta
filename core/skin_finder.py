from __future__ import annotations

import copy
import json
import os
import posixpath
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Iterable, Optional

from core.exterior_parts import has_exterior_part_name
from core.model_preview.jbeam_reader import (
    _is_skin_part, _meshes, _skin_name, _skin_slot, _slots, decode_bytes, parse_loose_json,
)
from core.skin_stages import is_skin_texture, uses_second_uv

PAINT_SLOT = "paint_design"
NO_SLOT, NO_MATERIAL, NOT_READABLE = "no_slot", "no_material", "not_readable"

_SKIN_ENTRY = re.compile(r"^(?P<base>.+?)\.(?P<token>\w*skin\w*)\.(?P<skin>.+)$", re.IGNORECASE)
_COLOUR_KEYS = ("baseColorMap", "colorPaletteMap", "colorMap", "diffuseMap")
_LIVE_DECALS = "dynamictextures"
_MOST_CONFIGS = 80

_OTHER_LONG = ("interior", "leather", "alcantara", "upholster", "carpet", "couch", "gauge", "glass", "window",
               "windshield", "light", "signal", "indicator", "display", "screen", "mirror", "chrome", "emblem",
               "badge", "wheel", "stitch", "headliner", "engine", "chassis", "taxi")
_OTHER_SHORT = frozenset(("sign", "seat", "seats", "dash", "tire", "tires", "tyre", "rim", "rims", "lamp", "lamps",
                          "trim", "wood", "dial", "dials", "belt", "int", "dmg", "frame", "log", "caliper"))
_WORDS = re.compile(r"[A-Za-z][a-z]*|\d+")


def _is_other(name: str) -> bool:
    low = name.lower()
    return any(word in low for word in _OTHER_LONG) or any(w.lower() in _OTHER_SHORT for w in _WORDS.findall(name))


def _entries_one_by_one(text: str) -> dict:
    found = {}
    for match in re.finditer(r'"([^"\n]+)"\s*:\s*(?=\{)', text):
        depth, in_text, i = 0, False, match.end()
        while i < len(text):
            c = text[i]
            if c == '"' and text[i - 1] != "\\":
                in_text = not in_text
            elif not in_text:
                depth += (c == "{") - (c == "}")
                if depth == 0:
                    break
            i += 1
        body = text[match.end():i + 1]
        if '"Stages"' not in body or body.count('"Stages"') > 1:
            continue
        try:
            entry = parse_loose_json(body)
        except (ValueError, RecursionError):
            continue
        if isinstance(entry, dict):
            found[match.group(1)] = entry
    return found


_CS_MATERIAL = re.compile(r'\bMaterial\s*\(\s*"?([^")\s]+)"?\s*(?::[^)]*)?\)\s*\{(.*?)\}\s*;', re.S)
_CS_FIELD = re.compile(r'(\w+)\s*(?:\[\s*(\d+)\s*\])?\s*=\s*("(?:\\.|[^"\\])*"|[^;"\n]+)\s*;')
_CS_WHOLE = frozenset(("mapto", "translucent", "translucentblendop", "translucentzwrite", "alphatest", "alpharef",
                       "doublesided", "castshadows", "dynamiccubemap", "cubemap", "materialtag0", "materialtag1",
                       "materialtag2", "materialtag3", "groundtype", "activelayers", "internalname"))


def materials_from_script(text: str) -> dict:
    out = {}
    text = re.sub(r"(?m)^\s*//[^\n]*$", "", text)
    for name, body in _CS_MATERIAL.findall(text):
        whole, stages = {"name": name, "class": "Material"}, [{}, {}, {}, {}]
        for key, number, value in _CS_FIELD.findall(body):
            value = value.strip().strip('"')
            low = value.lower()
            if low in ("true", "false"):
                value = low == "true"
            elif re.fullmatch(r"-?\d*\.?\d+(?:\s+-?\d*\.?\d+)+", value):
                value = [float(v) for v in value.split()]
            elif re.fullmatch(r"-?\d*\.?\d+", value):
                value = float(value) if "." in value else int(value)
            if not number and key.lower() in _CS_WHOLE:
                whole[key] = value
            elif int(number or 0) < 4:
                stages[int(number or 0)][key] = value
        whole["Stages"] = stages
        out[str(whole.get("mapTo") or name)] = whole
    return out


def read_materials(data: bytes, path: str) -> dict:
    text = _text(data)
    if path.lower().endswith(".cs"):
        found = materials_from_script(text)
    else:
        try:
            found = parse_loose_json(text)
        except (ValueError, RecursionError) as e:
            found = _entries_one_by_one(text)
            print(f"[WARNING] skin_finder: {path!r} is broken ({e}), {len(found)} material(s) could be read")
    return {str(k): v for k, v in found.items() if isinstance(v, dict)} if isinstance(found, dict) else {}


def _text(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    return decode_bytes(data)


def _is_new(definition: dict) -> bool:
    try:
        return float(definition.get("version") or 1) >= 1.5
    except (TypeError, ValueError):
        return False


def _is_on(value) -> bool:
    return value not in (None, False, 0, "", "0", "false")


def stages_of(definition: dict) -> list:
    stages = definition.get("Stages")
    if not isinstance(stages, list):
        return []
    used = [s for s in stages if isinstance(s, dict) and any(v is not None for v in s.values())]
    return used if _is_new(definition) else [_modern(s) for s in used]


def _modern(stage: dict) -> dict:
    out = {k: v for k, v in stage.items() if k in (
        "normalMap", "opacityMap", "colorPaletteMap", "colorPaletteMapUseUV", "diffuseMapUseUV", "normalMapUseUV",
        "opacityMapUseUV", "instanceDiffuse", "useAnisotropic", "detailScale", "detailNormalMap",
        "detailNormalMapStrength", "vertColor") and v is not None}
    colour = next((stage[k] for k in ("baseColorMap", "colorMap", "diffuseMap") if stage.get(k)), None)
    if colour:
        out["baseColorMap"] = colour
    if stage.get("bumpMap") and "normalMap" not in out:
        out["normalMap"] = stage["bumpMap"]
    factor = stage.get("diffuseColor")
    if isinstance(factor, list) and len(factor) >= 3 and not colour:
        out["baseColorFactor"] = factor
    out["metallicFactor"] = 0
    try:
        out["roughnessFactor"] = round(max(0.05, min(1.0, (2 / (max(float(stage["specularPower"]), 1) + 2)) ** 0.25)), 3)
    except (KeyError, TypeError, ValueError):
        out["roughnessFactor"] = stage.get("roughnessFactor") or 0.5
    return out


def takes_paint(definition: Optional[dict]) -> bool:
    return any(_is_on(s.get("instanceDiffuse")) or s.get("colorPaletteMap") for s in stages_of(definition or {}))


def _file_key(value) -> str:
    if not isinstance(value, str):
        return ""
    return posixpath.splitext(value.replace("\\", "/").strip("/").casefold())[0]


def _maps(stage: dict, keys: Optional[Iterable[str]] = None) -> dict:
    return {k: v for k, v in stage.items() if isinstance(v, str) and ("map" in k.lower()) and v.strip()
            and (keys is None or k in keys)}


def _letters(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _is_plain(value: str) -> bool:
    name = posixpath.basename(_file_key(value))
    return name.startswith("null") or name in ("white", "black", "empty")


@dataclass
class _Skin:
    base: str
    token: str
    skin: str
    name: str
    definition: dict
    path: str


class CarFiles:

    def __init__(self, vfs, carid: str):
        self.vfs, self.carid = vfs, carid
        self.parts: dict[str, dict] = {}
        self.part_files: dict[str, str] = {}
        self.materials: dict[str, dict] = {}
        self.material_names: dict[str, str] = {}
        self.skins: list[_Skin] = []
        self.unread: list[str] = []
        by_name = {}
        for folder in (f"vehicles/{carid}/", "vehicles/common/"):
            for path in vfs.files(folder, ".jbeam"):
                self._read_parts(path)
            for path in vfs.files(folder, "materials.cs") + vfs.files(folder, "materials.json"):
                self._read_materials(path, by_name)
        for name, definition in by_name.items():
            if name.casefold() not in self.materials:
                self.materials[name.casefold()], self.material_names[name.casefold()] = definition, name

    def _read_parts(self, path: str) -> None:
        try:
            data = parse_loose_json(_text(self.vfs.read(path)))
        except (OSError, ValueError, KeyError, RecursionError) as e:
            self.unread.append(path)
            print(f"[WARNING] skin_finder: {path!r} can't be read: {type(e).__name__}: {e}")
            return
        for name, body in data.items() if isinstance(data, dict) else ():
            if isinstance(body, dict) and body.get("slotType"):
                self.parts[name], self.part_files[name] = body, path

    def _read_materials(self, path: str, by_name: dict) -> None:
        try:
            found = read_materials(self.vfs.read(path), path)
        except (OSError, KeyError, ValueError) as e:
            self.unread.append(path)
            print(f"[WARNING] skin_finder: {path!r} can't be read: {type(e).__name__}: {e}")
            return
        for key, definition in found.items():
            _absolute(definition, posixpath.dirname(path), self.vfs)
            name = next((n for n in (definition.get("mapTo"), definition.get("name"), key)
                         if isinstance(n, str) and n and n != "unmapped_mat"), key)
            match = _SKIN_ENTRY.match(key) or _SKIN_ENTRY.match(name)
            if match:
                self.skins.append(_Skin(match["base"].casefold(), match["token"].casefold(),
                                        match["skin"].casefold(), key if _SKIN_ENTRY.match(key) else name,
                                        definition, path))
                self.material_names.setdefault(match["base"].casefold(), match["base"])
            else:
                self.materials[name.casefold()] = definition
                self.material_names[name.casefold()] = name
                by_name[key] = definition

    def offers(self, slot: str) -> bool:
        return any(slot == s.name or slot in s.allow_types for body in self.parts.values() for s in _slots(body))

    @property
    def is_vehicle(self) -> bool:
        return bool(self.main_parts())

    def main_parts(self) -> list:
        return [name for name, body in self.parts.items()
                if body["slotType"] == "main" or isinstance(body["slotType"], list) and "main" in body["slotType"]]


def _absolute(definition: dict, folder: str, vfs) -> None:
    for stage in definition.get("Stages") if isinstance(definition.get("Stages"), list) else ():
        if not isinstance(stage, dict):
            continue
        for key, value in _maps(stage).items():
            raw = value.replace("\\", "/").strip()
            if raw.startswith(("/", "@", "#")) or raw.lower().startswith(("vehicles/", "levels/", "art/", "core/")):
                continue
            path = posixpath.normpath(posixpath.join(folder, raw))
            exists = getattr(vfs, "exists", None)
            stem = posixpath.splitext(path)[0]
            if "/" not in raw or exists and any(exists(p) for p in (path, stem + ".dds", stem + ".png")):
                stage[key] = "/" + path


class Meshes:

    def __init__(self, vfs, carid: str, read: Optional[dict] = None):
        self.vfs, self.carid = vfs, carid
        read = {} if read is None else read
        self.materials: dict[str, set] = {}
        self.names: dict[str, str] = {}
        self.files: list[str] = []
        self.where: dict[str, set] = {}
        from core.model_preview.dae_search import shape_files
        for folder in (f"vehicles/{carid}/", "vehicles/common/"):
            for path in shape_files(vfs, folder):
                if path not in read:
                    try:
                        read[path] = list(self._pairs(path))
                    except Exception as e:
                        print(f"[WARNING] skin_finder: model {path!r} can't be read: {type(e).__name__}: {e}")
                        read[path] = None
                if read[path] is None:
                    continue
                self.files.append(path)
                for mesh, material in read[path]:
                    self.materials.setdefault(mesh.casefold(), set()).add(material.casefold())
                    self.where.setdefault(mesh.casefold(), set()).add(path)
                    self.names.setdefault(material.casefold(), material)

    def _pairs(self, path: str):
        from core.model_preview.cdae_geometry import is_compiled_shape
        from core.model_preview.dae_search import _outside_geometry
        size = None if is_compiled_shape(path) else self.vfs.size_in_parts(path)
        text = data = None
        if size is not None:
            text = _outside_geometry(size, lambda start, length: self.vfs.read_part(path, start, length))
        if text is None:
            data = self.vfs.read(path)
        if is_compiled_shape(path):
            from core.window_targets import _compiled_meshes
            for mesh in _compiled_meshes(data):
                yield mesh["node_name"], mesh["material"]
            return
        if text is None:
            text = _outside_geometry(len(data), lambda start, length: data[start:start + length])
        if text is None:
            from core.window_targets import _dae_meshes
            for mesh in _dae_meshes(data):
                yield mesh["node_name"], mesh["material"]
            return
        names = {}
        for tag in _DAE_MATERIAL.findall(text):
            attributes = dict(_DAE_ATTRIBUTE.findall(tag))
            names[attributes.get(b"id", b"")] = attributes.get(b"name") or attributes.get(b"id", b"")
        node = b""
        for kind, tag in _DAE_SCENE.findall(text):
            attributes = dict(_DAE_ATTRIBUTE.findall(tag))
            if kind == b"node":
                node = attributes.get(b"name") or attributes.get(b"id", b"")
            else:
                target = attributes.get(b"target", b"").lstrip(b"#")
                yield node.decode("utf-8", "replace"), names.get(target, target).decode("utf-8", "replace")


_DAE_MATERIAL = re.compile(rb"<(?:[\w.-]+:)?material\b([^>]*)>")
_DAE_SCENE = re.compile(rb"<(?:[\w.-]+:)?(node|instance_material)\b([^>]*)>")
_DAE_ATTRIBUTE = re.compile(rb'\b(id|name|target)\s*=\s*"([^"]*)"')


@dataclass
class SkinPlan:
    carid: str
    slot: str = PAINT_SLOT
    slot_types: tuple = (PAINT_SLOT,)
    token: str = "skin"
    materials: dict = field(default_factory=dict)
    from_paint: bool = False
    problem: str = ""
    left_out: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    source_json: str = ""
    source_jbeam: str = ""

    def note(self, text: str) -> None:
        self.notes.append(text)
        print(f"[skin_finder] {self.carid}: {text}")


@dataclass
class _Slot:
    name: str
    types: frozenset
    deny: frozenset
    part: str


class _Finder:
    def __init__(self, files: CarFiles, open_meshes=None):
        self.files, self.carid = files, files.carid
        self._open, self._meshes = open_meshes, None
        self._worn: Optional[dict] = None
        self._sets: Optional[list] = None
        self.kinds: Counter = Counter()
        self._area_of: dict[str, dict] = {}
        self.by_base: dict[str, list[_Skin]] = defaultdict(list)
        for skin in files.skins:
            self.by_base[skin.base].append(skin)
        self.slots = [
            _Slot(s.name, frozenset(s.allow_types) or frozenset((s.name,)), frozenset(s.deny_types), part)
            for part, body in files.parts.items() for s in _slots(body)
            if any(t == PAINT_SLOT or "skin_" in t for t in (s.name, *s.allow_types))]
        self.skin_parts = [
            (name, frozenset(t for t in (body["slotType"] if isinstance(body["slotType"], list) else [body["slotType"]])
                             if isinstance(t, str)), _skin_slot(body).casefold(), _skin_name(body).casefold())
            for name, body in files.parts.items() if _is_skin_part(body)]

    @property
    def meshes(self) -> dict:
        if self._meshes is None:
            try:
                self._meshes = self._open() if self._open else None
            except Exception as e:
                print(f"[WARNING] skin_finder: {self.carid}: no model: {type(e).__name__}: {e}")
            if self._meshes is None:
                self._meshes = _NO_MESHES
        return self._meshes.materials

    @property
    def worn(self) -> dict:
        if self._worn is None:
            shown = {mesh.casefold() for body in self.files.parts.values() for mesh in _meshes(body)}
            here = [mesh for mesh in shown if mesh in self.meshes]
            self._worn = defaultdict(set)
            for mesh in here:
                for material in self.meshes[mesh]:
                    self._worn[material].add(mesh)
            self.whole_model = bool(shown) and len(here) >= 0.8 * len(shown)
        return self._worn

    def outside(self, base: str) -> int:
        return sum(has_exterior_part_name(mesh) and not _is_other(mesh) for mesh in self.worn.get(base, ()))

    def _named_slot(self, name: str) -> tuple[str, frozenset]:
        rows = [s for s in self.slots if s.name == name] or [s for s in self.slots if name in s.types]
        return (rows[0].name if rows else name), frozenset().union(*(s.types for s in rows)) if rows else frozenset((name,))

    def slot(self) -> tuple[str, frozenset]:
        rows = defaultdict(list)
        for slot in self.slots:
            rows[slot.name].append(slot)

        def score(name: str) -> tuple:
            types = frozenset().union(*(s.types for s in rows[name]))
            skins = [p for p in self.skin_parts if p[1] & types]
            bases = {s.base for s in self.files.skins for p in skins if (s.token, s.skin) == p[2:]}
            paint = sum(takes_paint(self.files.materials.get(b)) for b in bases)
            return (name == PAINT_SLOT or PAINT_SLOT in types,
                    name.lower().startswith(("paint_design", "skin_design", "skin_paint")),
                    not _is_other(name), paint > 0, len(skins), len(rows[name]))
        if not rows:
            return "", frozenset()
        best = max(sorted(rows), key=score)
        if _is_other(best) and best != PAINT_SLOT and PAINT_SLOT not in rows[best][0].types:
            return "", frozenset()
        return best, frozenset().union(*(s.types for s in rows[best]))

    def _types(self, name: str, allowed: frozenset) -> tuple:
        rows = [s for s in self.slots if s.name == name]
        used = Counter(t for _n, types, _tok, _s in self.skin_parts for t in types & allowed)
        for one in sorted(allowed, key=lambda t: (t != PAINT_SLOT, -used[t], t)):
            if all(one in s.types and one not in s.deny for s in rows):
                return (one,)
        fits = [t for t in sorted(allowed) if not any(t in s.deny for s in rows)]
        return tuple(fits) or (PAINT_SLOT,)

    def _stock(self, base: str) -> set:
        definition = self.files.materials.get(base)
        stock = {_file_key(v) for s in stages_of(definition or {}) for v in _maps(s).values()}
        skins, pictures, others = self.by_base[base], Counter(), Counter()
        for skin in skins:
            maps = [(k, _file_key(v)) for stage in stages_of(skin.definition) for k, v in _maps(stage).items()]
            pictures.update({file for key, file in maps if key in _COLOUR_KEYS})
            others.update({file for key, file in maps if key not in _COLOUR_KEYS and (
                len(skins) > 1 or _letters(skin.skin) not in _letters(posixpath.basename(file)))})
        if len(skins) >= 3:
            stock |= {file for file, n in pictures.items() if n > len(skins) / 2}
        return stock | {file for file, n in others.items() if n > len(skins) / 2}

    def _skin_layer(self, skin: _Skin, stock: set) -> tuple[int, set]:
        name = _letters(skin.skin)
        best, fields, top = -1, set(), 0.0
        for i, stage in enumerate(stages_of(skin.definition)):
            maps = _maps(stage)
            own = {k for k, v in maps.items() if not _is_plain(v) and _file_key(v) not in stock}
            points = 0.0
            for key in own & set(_COLOUR_KEYS):
                file = _letters(posixpath.basename(_file_key(maps[key])))
                points = max(points, 3 + 2 * (len(name) > 2 and name in file) + ("skin" in file)
                             + 3 * maps[key].lower().startswith("@dynamictexture"))
            if not points and (_is_on(stage.get("instanceDiffuse")) or stage.get("colorPaletteMap")):
                points = 1.0
            if points and points >= top:
                best, fields, top = i, own, points
        return best, fields

    def _sheet(self, skin: _Skin, stock: set) -> set:
        index, fields = self._skin_layer(skin, stock)
        if index < 0:
            return set()
        stage = stages_of(skin.definition)[index]
        return {_file_key(stage[k]) for k in fields & set(_COLOUR_KEYS)} - {""}

    def _same_sheet(self, base: str, main: str) -> Optional[bool]:
        stocks = self._stock(base), self._stock(main)
        sheets = [{}, {}]
        for sheet, stock, which in zip(sheets, stocks, (base, main)):
            for skin in self.by_base[which]:
                if skin.skin != _LIVE_DECALS:
                    sheet[skin.token, skin.skin] = {f for f in self._sheet(skin, stock) if not f.startswith("@")}
        same = other = 0
        for key in sheets[0].keys() & sheets[1].keys():
            if sheets[0][key] and sheets[1][key]:
                if sheets[0][key] & sheets[1][key]:
                    same += 1
                else:
                    other += 1
        return None if not same and not other else same >= other

    def _kinds(self, allowed: frozenset) -> Counter:
        kinds = Counter()
        entries = {(s.token, s.skin) for s in self.files.skins}
        for _name, types, token, skin in self.skin_parts:
            if (types & allowed or not allowed) and (token, skin) in entries and not _is_other(token):
                kinds[token] += 0.1 if skin == _LIVE_DECALS else 1
        if not kinds and any(s.token == "skin" for s in self.files.skins):
            kinds["skin"] = 1
        return kinds

    def _skinned(self) -> Counter:
        names = {p[2:] for p in self.skin_parts}
        counts = Counter()
        for skin in self.files.skins:
            if skin.token in self.kinds:
                counts[skin.base] += 1 if (skin.token, skin.skin) in names or not names else 0.1
        return counts

    def _main(self, counts: dict) -> str:
        most = max(counts.values(), default=0) or 1
        outside = max((self.outside(b) for b in counts), default=0) or 1

        def score(base: str) -> float:
            points = 3 * counts[base] / most + 3 * self.outside(base) / outside
            points += 3 * takes_paint(self.files.materials.get(base))
            points += self.carid.casefold() in base or base in self.carid.casefold()
            points -= 4 * _is_other(base)
            return points - 3 * self._see_through(base)
        real = [b for b in counts if not self._unworn(b)]
        return max(sorted(real), key=score) if real else ""

    def _see_through(self, base: str) -> bool:
        definition = self.files.materials.get(base) or {}
        return _is_on(definition.get("translucent")) and (_is_other(base) or not takes_paint(definition))

    def _unworn(self, base: str) -> bool:
        worn = self.worn
        return self.whole_model and base not in worn

    def _instead(self, base: str, main: str) -> bool:
        sizes = [(self._size(base, meshes), self._size(main, meshes)) for meshes in self._configurations()]
        most = max((size for size, _main in sizes), default=0.0)
        beside = [size for own, size in sizes if own > 0.25 * most]
        alone = [size for own, size in sizes if own <= 0.25 * most]
        if not beside or not alone:
            return False
        return sum(beside) / len(beside) < 0.4 * sum(alone) / len(alone)

    def _size(self, base: str, meshes: set) -> float:
        areas = self._areas(base)
        return sum(areas.get(mesh, 0.0) for mesh in meshes)

    def _seen(self, base: str) -> float:
        sizes = [self._size(base, meshes) for meshes in self._configurations()]
        there = [size for size in sizes if size > 0]
        return sum(there) / len(there) * (len(there) / len(sizes)) ** 2 if there else 0.0

    def _configurations(self) -> list:
        if self._sets is None:
            self._sets = [meshes for _path, meshes in self._read_configurations(
                self.files.vfs.files(f"vehicles/{self.carid}/", ".pc", recursive=False))]
        return self._sets

    def _read_configurations(self, paths: list):
        from core.model_preview.variants import chosen_from_pc
        tables = [("", {})]
        for path in paths[:_MOST_CONFIGS]:
            try:
                chosen = chosen_from_pc(parse_loose_json(_text(self.files.vfs.read(path))))
            except Exception as e:
                print(f"[DEBUG] skin_finder: {path!r}: {type(e).__name__}: {e}")
                continue
            if chosen:
                tables.append((path, chosen))
        slots_of = {name: _slots(body) for name, body in self.files.parts.items()}
        meshes_of = {name: [m.casefold() for m in _meshes(body)] for name, body in self.files.parts.items()}
        for path, chosen in tables:
            main = chosen.get("__main")
            todo = [main] if main in slots_of else self.files.main_parts()[:1]
            seen, meshes = set(), set()
            while todo:
                part = todo.pop()
                if part in seen or part not in slots_of:
                    continue
                seen.add(part)
                meshes.update(meshes_of[part])
                todo += [chosen.get(s.name, s.default) or "" for s in slots_of[part]]
            if meshes:
                yield path, meshes

    def _joins(self, base: str, main: str) -> str:
        same = self._same_sheet(base, main) if self.by_base[base] and self.by_base[main] else None
        if same:
            return ""
        if self._unworn(base):
            return "no mesh of the vehicle has it"
        paint = takes_paint(self.files.materials.get(base))
        if self._see_through(base) or not paint and (_is_other(base) or base in self.files.materials):
            return "it is not painted bodywork"
        if not self.meshes:
            return ""
        if self._one_sheet(base, main) or self._instead(base, main):
            return ""
        return "it has a sheet of its own"

    def _groups(self, base: str, uv_set: int, only: Optional[set] = None):
        from core.model_preview.dae_geometry import parse_shape
        meshes = self.worn.get(base) or set()
        if only is not None:
            meshes = meshes & only
        if not meshes:
            return
        files = set().union(*(self._meshes.where.get(mesh, ()) for mesh in meshes))
        for path in (p for p in self._meshes.files if p in files):
            model = parse_shape(self._meshes.vfs.shape_file(path), uv_set, only=lambda nodes: [
                n for n in nodes if n.casefold() in meshes])
            for g in model.groups:
                if g.material.casefold() == base and g.node.casefold() in meshes and g.count >= 3:
                    yield g.node.casefold(), model.vertices[g.first:g.first + g.count // 3 * 3], g

    def _uvs(self, base: str, uv_set: int):
        import numpy as np
        uvs, sets = [], Counter()
        for _mesh, corners, g in self._groups(base, uv_set):
            if g.has_uv:
                uvs.append(np.asarray(corners[:, 6:8], dtype=np.float64).reshape(-1, 3, 2))
                sets[g.uv_sets] += g.count
        return (np.concatenate(uvs), sets.most_common(1)[0][0]) if uvs else None

    def _areas(self, base: str) -> dict:
        import numpy as np
        if base in self._area_of:
            return self._area_of[base]
        out = self._area_of[base] = defaultdict(float)
        try:
            for mesh, corners, _g in self._groups(base, 1):
                p = np.asarray(corners[:, 0:3], dtype=np.float64).reshape(-1, 3, 3)
                out[mesh] += float(np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1).sum() / 2)
        except Exception as e:
            print(f"[WARNING] skin_finder: {self.carid}: size of {base!r}: {type(e).__name__}: {e}")
        return out

    @staticmethod
    def _covered(uvs, size: int = 512) -> tuple:
        import numpy as np
        from PIL import Image, ImageDraw
        uvs = uvs[(np.ptp(uvs, axis=1) <= 1.0).all(axis=1)]
        if not len(uvs):
            return 0.0, 0.0, np.zeros((size, size), bool)
        uvs = uvs - np.floor(uvs.mean(axis=1, keepdims=True))
        a, b = uvs[:, 1] - uvs[:, 0], uvs[:, 2] - uvs[:, 0]
        area = float(np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum() / 2)
        image = Image.new("1", (size, size))
        draw = ImageDraw.Draw(image)
        for corner in (uvs * size).reshape(-1, 6).tolist():
            draw.polygon(corner, fill=1)
        used = np.asarray(image)
        share = float(used.mean())
        return share, area / share if share else 0.0, used

    def _places(self, base: str, uv_set: int, cells: int = 48, only: Optional[set] = None):
        import numpy as np
        where, weight, ends = np.zeros((cells * cells, 3)), np.zeros(cells * cells), []
        for _mesh, corners, g in self._groups(base, uv_set, only):
            if not g.has_uv:
                continue
            points = np.asarray(corners[:, 0:3], dtype=np.float64).reshape(-1, 3, 3)
            uvs = np.asarray(corners[:, 6:8], dtype=np.float64).reshape(-1, 3, 2)
            ends += [points.min(axis=(0, 1)), points.max(axis=(0, 1))]
            area = np.linalg.norm(np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0]), axis=1)
            for share in ((1 / 3, 1 / 3, 1 / 3), (0.7, 0.15, 0.15), (0.15, 0.7, 0.15), (0.15, 0.15, 0.7)):
                uv = np.floor((np.tensordot(uvs, share, axes=([1], [0])) % 1.0) * cells).astype(int) % cells
                cell = uv[:, 1] * cells + uv[:, 0]
                np.add.at(where, cell, np.tensordot(points, share, axes=([1], [0])) * area[:, None])
                np.add.at(weight, cell, area)
        size = float(np.ptp(np.array(ends), axis=0).max()) if ends else 0.0
        return where / np.maximum(weight, 1e-9)[:, None], weight > 0, size

    def _one_sheet(self, base: str, main: str) -> bool:
        import numpy as np
        try:
            uv_set = self.uv_set(main)
            (first, has_first, _size), (second, has_second, size) = (self._places(b, uv_set) for b in (base, main))
            both = has_first & has_second
            if not has_first.any() or not size:
                return False
            if both.sum() <= 0.1 * min(has_first.sum(), has_second.sum()):
                return True
            apart = np.linalg.norm(first[both] - second[both], axis=1) / size
            return float((apart < 0.12).mean()) > 0.5
        except Exception as e:
            print(f"[WARNING] skin_finder: {self.carid}: layouts of {base!r}, {main!r}: {type(e).__name__}: {e}")
            return False

    def uv_set(self, base: str) -> int:
        try:
            found = self._uvs(base, 1)
            if found is None:
                return 1
            if found[1] < 2:
                return 0
            used, times, _picture = self._covered(found[0])
            if used > 0.05 and times < 4:
                return 1
            first, first_times, _picture = self._covered(self._uvs(base, 0)[0])
            return 0 if first > 0.05 and first_times < times else 1
        except Exception as e:
            print(f"[WARNING] skin_finder: {self.carid}: layout of {base!r}: {type(e).__name__}: {e}")
            return 1

    def _entry(self, skin: _Skin, stock: set) -> Optional[tuple[dict, int]]:
        stages = [copy.deepcopy(s) for s in stages_of(skin.definition)]
        index, fields = self._skin_layer(skin, stock)
        if index < 0:
            return None
        layer = _finished(stages[index], fields, self.carid)
        body = [copy.deepcopy(s) for s in stages_of(self.files.materials.get(skin.base) or {})]
        if index or len(stages) == 1:
            below = stages[0]
            if (not index or self._own(below, stock)) and body:
                below = body[0]
            for key in self._own(below, stock):
                del below[key]
            over = [] if stages[index].get("opacityMap") else [
                s for s in stages[index + 1:] if s.get("opacityMap") and not self._own(s, stock)]
            stages, at = [below, layer, *over[:2]], 1
        else:
            stages, at = [layer, *(s for s in stages[1:4] if not self._own(s, stock))], 0
            if len(stages) == 1:
                stages, at = [body[0] if body else {k: v for k, v in layer.items() if k != "baseColorMap"}, layer], 1
        return _with_stages(skin.definition, stages), at

    @staticmethod
    def _own(stage: dict, stock: set) -> list:
        return [k for k, v in _maps(stage, _COLOUR_KEYS).items() if not _is_plain(v) and _file_key(v) not in stock]

    def _typical(self, base: str) -> Optional[_Skin]:
        stock = self._stock(base)
        trim = {_file_key(s.get("opacityMap")) for s in stages_of(self.files.materials.get(base) or {})} - {""}
        entries = []
        for skin in self.by_base[base]:
            made = self._entry(skin, stock)
            if made:
                layer, over = made[0]["Stages"][made[1]], made[0]["Stages"][made[1] + 1:]
                entries.append((skin, made, any(not f.startswith("@") for f in self._sheet(skin, stock)),
                                uses_second_uv(layer),
                                bool(layer.get("opacityMap")) or any(_file_key(s.get("opacityMap")) in trim for s in over)))
        if not entries:
            return None

        def values(entry, at):
            for i, stage in enumerate(entry["Stages"]):
                for key, value in stage.items():
                    yield (i - at, key, _file_key(value) if key in _maps(stage) else json.dumps(value))
        seen = Counter(v for item in entries for v in set(values(*item[1])))

        def score(item) -> tuple:
            skin, made, picture, second_uv, mask = item
            mine = set(values(*made))
            return (picture, second_uv, mask, sum(seen[v] for v in mine) / max(1, len(mine)),
                    skin.skin != _LIVE_DECALS, len(mine))
        return max(sorted(entries, key=lambda item: item[0].name.lower()), key=score)[0]

    def _learned(self, base: str) -> Optional[dict]:
        skin = self._typical(base)
        if skin is None:
            return None
        stock = self._stock(base)
        entry, at = self._entry(skin, stock)
        layer = entry["Stages"][at]
        others = [made[0]["Stages"][made[1]] for made in (self._entry(s, stock) for s in self.by_base[base]) if made]
        for key in ("roughnessFactor", "clearCoatFactor", "clearCoatRoughnessFactor"):
            votes = Counter(o.get(key) for o in others if bool(o.get("roughnessMap")) == bool(layer.get("roughnessMap")))
            value = max(votes, key=lambda v: (votes[v], v == layer.get(key)))
            layer.pop(key, None)
            if value is not None:
                layer[key] = value
        self.example = skin
        return entry

    def _painted(self, base: str, uv_set: int) -> Optional[dict]:
        definition = self.files.materials.get(base)
        stages = [copy.deepcopy(s) for s in stages_of(definition or {})]
        if not stages:
            return None
        at = next((i for i, s in enumerate(stages) if _is_on(s.get("instanceDiffuse")) or s.get("colorPaletteMap")),
                  None)
        if at is None:
            stages, at = [stages[0], {k: v for k, v in stages[0].items()
                                      if k in ("normalMap", "ambientOcclusionMap", "useAnisotropic")}], 1
        layer = _finished({**stages[at], "instanceDiffuse": True}, set(_COLOUR_KEYS), self.carid)
        layer["diffuseMapUseUV"] = uv_set
        if at:
            stages = [stages[0], layer]
        elif len(stages) > 1:
            stages = [layer, *stages[1:4]]
        else:
            stages = [stages[0], layer]
        return _with_stages(definition, stages)

    def plan(self, slot: str = "", whole: bool = True) -> SkinPlan:
        files, plan = self.files, SkinPlan(self.carid)
        if not files.parts and not files.materials and not files.skins:
            plan.problem = NOT_READABLE if files.unread else NO_MATERIAL
            return plan
        name, allowed = self.slot() if not slot else self._named_slot(slot)
        if name:
            offered = sorted({s.part for s in self.slots if s.name == name})
            plan.note(f"slot {name!r} of {', '.join(offered[:3])}{' ...' if len(offered) > 3 else ''}")
        elif whole and files.is_vehicle:
            plan.problem = NO_SLOT
            plan.note("no part of the vehicle has a slot for skins")
            return plan
        self.kinds = self._kinds(allowed)
        fits = {p[2:] for p in self.skin_parts if p[1] & allowed or not allowed}
        for base, skins in self.by_base.items():
            skins = [s for s in skins if s.token in self.kinds]
            self.by_base[base] = [s for s in skins if (s.token, s.skin) in fits] or skins
        if name:
            plan.slot, plan.slot_types = name, self._types(name, allowed)
        else:
            types = Counter(t for _n, ts, token, _s in self.skin_parts if token in self.kinds for t in ts)
            if types:
                plan.slot_types = (max(sorted(types), key=lambda t: (t == PAINT_SLOT, types[t])),)
                plan.slot = plan.slot_types[0]
        if PAINT_SLOT not in plan.slot_types and plan.slot != PAINT_SLOT and self.kinds:
            plan.token = max(sorted(self.kinds), key=self.kinds.get)
        counts = self._skinned()
        main = self._main(counts) if counts else ""
        if main:
            self._learn(plan, main, counts)
        else:
            plan.left_out.update((base, "no mesh of the vehicle has it") for base in counts)
        if not plan.materials:
            self._make(plan)
        for base, why in sorted(plan.left_out.items()):
            plan.note(f"{base!r} is left out: {why}")
        if not plan.materials and not plan.problem:
            plan.problem = NO_MATERIAL
        return plan

    def _learn(self, plan: SkinPlan, main: str, counts: dict) -> None:
        entry = self._learned(main)
        if entry is None:
            plan.left_out[main] = "none of its skins can be read"
            return
        self._add(plan, main, entry)
        example = self.example
        plan.source_json = example.path
        plan.note(f"body {main!r} like its skin {example.skin!r} ({len(self.by_base[main])} skins)")
        for base in sorted(set(counts) - {main}):
            why = self._joins(base, main)
            entry = None if why else self._learned(base)
            if entry is None:
                plan.left_out[base] = why or "none of its skins can be read"
                continue
            self._add(plan, base, entry)
            plan.note(f"{base!r} gets the skin too")
        parts = [n for n, _t, token, skin in self.skin_parts if (token, skin) == (example.token, example.skin)]
        any_part = [n for n, _t, token, _s in self.skin_parts if token in self.kinds]
        for part in (parts or any_part)[:1]:
            plan.source_jbeam = self.files.part_files[part]

    def _make(self, plan: SkinPlan) -> None:
        painted = [b for b, d in self.files.materials.items() if takes_paint(d) and not self._see_through(b)
                   and "@" not in b]
        if self.worn:
            painted = [b for b in painted if b in self.worn]
        body = [b for b in painted if not _is_other(b)] or painted
        if not body:
            body = [b for b in self.files.materials if self.outside(b) >= 5 and not _is_other(b)
                    and not self._see_through(b)]
            body = sorted(body, key=self.outside)[-1:]
        if not body:
            return
        sizes = {b: self._seen(b) * (1 + min(self.outside(b), 20) / 5) for b in body}
        words = ("paint", "body", "main", self.carid.casefold())

        def score(base: str) -> tuple:
            return sizes[base], sum(w in base for w in words), -len(base)
        main = max(sorted(body), key=score)
        uv_set = self.uv_set(main) if self.worn else 1
        entry = self._painted(main, uv_set)
        if entry is None:
            return
        self._add(plan, main, entry)
        plan.from_paint = True
        plan.source_json = plan.source_json or next(
            iter(self.files.vfs.files(f"vehicles/{self.carid}/", "materials.json")), "")
        plan.note(f"no skins to learn from: made from the paint of {main!r}, UV set {uv_set}")
        for base in sorted(set(body) - {main}):
            entry = self._painted(base, uv_set) if self._one_sheet(base, main) or self._instead(base, main) else None
            if entry is None:
                plan.left_out[base] = "it has a sheet of its own"
                continue
            self._add(plan, base, entry)
            plan.note(f"{base!r} gets the skin too")

    def _add(self, plan: SkinPlan, base: str, entry: dict) -> None:
        name = f"{self.files.material_names.get(base, base)}.{plan.token}.skinname"
        entry["name"] = entry["mapTo"] = name
        plan.materials[name] = entry


class _NoMeshes:
    materials: dict = {}
    files: list = []
    where: dict = {}


_NO_MESHES = _NoMeshes()

_NOT_ABOVE = ("colorPaletteMap", "colorPaletteMapUseUV", "clearCoatFactor", "clearCoatRoughnessFactor",
              "instanceDiffuse", "metallicFactor", "persistentId", "internalName")
_NOT_IN_SKIN = ("instanceDiffuse", "baseColorFactor", "colorPaletteMap", "colorPaletteMapUseUV", "metallicMap",
                "metallicMapUseUV", "emissiveMap", "emissiveFactor", "emissiveIntensityNits", "emissive", "glow",
                "emissiveMapUseUV", "instanceEmissive", "retroreflectivity", "retroreflectiveColor")
_ROUGHNESS, _CLEAR_COAT_ROUGHNESS = 0.15, 0.05


def _with_stages(definition: dict, stages: list) -> dict:
    entry = {k: copy.deepcopy(v) for k, v in definition.items() if k != "Stages" and k not in _NOT_ABOVE}
    if not _is_new(definition):
        entry = {k: v for k, v in entry.items() if k in ("name", "mapTo", "class", "doubleSided", "materialTag0",
                                                         "materialTag1", "groundType")}
        entry["dynamicCubemap"] = True
        entry["version"] = 1.5
    entry["class"] = entry.get("class") or "Material"
    entry["Stages"] = stages
    entry["activeLayers"] = len(stages)
    return entry


def _finished(stage: dict, own: set, carid: str) -> dict:
    layer = {k: v for k, v in stage.items() if v is not None}
    if "colorPaletteMap" in own and _is_on(layer.get("colorPaletteMapUseUV")):
        layer["diffuseMapUseUV"] = 1
    painted = _is_on(layer.get("instanceDiffuse"))
    for key in (*_NOT_IN_SKIN, *own):
        layer.pop(key, None)
    if not layer.get("roughnessMap") and (painted or "roughnessMap" in own or layer.get("roughnessFactor") is None):
        layer["roughnessFactor"] = _ROUGHNESS
    elif painted:
        layer.pop("roughnessFactor", None)
    layer["metallicFactor"] = 0
    if layer.get("clearCoatFactor") and layer.get("clearCoatRoughnessFactor") is None:
        layer["clearCoatRoughnessFactor"] = _CLEAR_COAT_ROUGHNESS
    layer["baseColorMap"] = f"vehicles/{carid}/SKINNAME/{carid}_skin_SKINNAME.dds"
    return layer


_OWN_BODY, _OWN_SHARE = 1.5, 0.1
_OWN_LAYOUT = 5.0
_SAME_WAY, _OTHER_WAY = 0.6, 0.35


def joined(car: CarFiles, addon: CarFiles, vfs) -> CarFiles:
    both = object.__new__(CarFiles)
    both.vfs, both.carid = vfs, addon.carid
    for name in ("parts", "part_files", "materials", "material_names"):
        setattr(both, name, {**getattr(car, name), **getattr(addon, name)})
    skins = {s.name.casefold(): s for s in (*car.skins, *addon.skins)}
    both.skins, both.unread = list(skins.values()), car.unread + addon.unread
    return both


class _AddonFinder(_Finder):

    def __init__(self, both: CarFiles, open_meshes, car: CarFiles, addon: CarFiles):
        super().__init__(both, open_meshes)
        self.car, self.addon = car, addon
        folder = f"vehicles/{addon.carid}/".lower()
        self.brought = {mesh.casefold() for name, body in addon.parts.items()
                        if addon.part_files[name].lower().startswith(folder) for mesh in _meshes(body)}
        self.brought -= {mesh.casefold() for body in car.parts.values() for mesh in _meshes(body)}

    def bodywork(self) -> dict:
        out = {}
        for base, meshes in self.worn.items():
            definition = self.files.materials.get(base)
            painted = takes_paint(definition) if definition else self.outside(base) > 0
            if meshes & self.brought and painted and not _is_other(base) and not self._see_through(base):
                areas = self._areas(base)
                size = sum(areas.get(mesh, 0.0) for mesh in meshes & self.brought)
                if size > 0.05:
                    out[base] = size
        return out

    def _ways(self, base: str, uv_set: int, only: Optional[set], cells: int = 48):
        import numpy as np
        way, size = np.zeros((cells * cells, 3)), np.zeros(cells * cells)
        for _mesh, corners, g in self._groups(base, uv_set, only):
            if not g.has_uv:
                continue
            points = np.asarray(corners[:, 0:3], dtype=np.float64).reshape(-1, 3, 3)
            uvs = np.asarray(corners[:, 6:8], dtype=np.float64).reshape(-1, 3, 2)
            whole = np.ptp(uvs, axis=1).max(axis=1) < 0.5
            points, uvs = points[whole], uvs[whole]
            normal = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
            for share in ((1 / 3, 1 / 3, 1 / 3), (0.7, 0.15, 0.15), (0.15, 0.7, 0.15), (0.15, 0.15, 0.7)):
                uv = np.floor((np.tensordot(uvs, share, axes=([1], [0])) % 1.0) * cells).astype(int) % cells
                np.add.at(way, uv[:, 1] * cells + uv[:, 0], normal)
                np.add.at(size, uv[:, 1] * cells + uv[:, 0], np.linalg.norm(normal, axis=1))
        length = np.linalg.norm(way, axis=1)
        return way / np.maximum(length, 1e-9)[:, None], (size > 0) & (length > 0.3 * size)

    def _alike(self, base: str, main: str) -> Optional[float]:
        import numpy as np
        uv_set = 1
        for skin in self.by_base.get(main, ())[:1]:
            index, _fields = self._skin_layer(skin, self._stock(main))
            uv_set = int(index >= 0 and uses_second_uv(stages_of(skin.definition)[index]))
        (new, has_new), (old, has_old) = (self._ways(base, uv_set, self.brought & self.worn.get(base, set())),
                                          self._ways(main, uv_set, self.worn.get(main, set()) - self.brought))
        both = has_new & has_old
        if both.sum() < 100:
            return None
        return float((np.einsum("ij,ij->i", new[both], old[both]) > 0.7).mean())

    def _is_jumbled(self, base: str) -> bool:
        alike = self._alike(base, base) if self.worn.get(base, set()) - self.brought else None
        return alike is not None and alike < _OTHER_WAY

    def own_body(self, work: dict, covered: set) -> Optional[tuple]:
        new = {b: size for b, size in work.items() if b not in covered and b not in self.car.materials
               and not self.worn.get(b, set()) - self.brought}
        whole = self.plan()
        entries = {name.rsplit(".", 2)[0].casefold(): (name, entry) for name, entry in whole.materials.items()}
        moved = {b: size for b, size in work.items() if b in covered and size >= _OWN_LAYOUT and b in entries
                 and self._is_jumbled(b)}
        if sum(new.values()) < max(_OWN_BODY, _OWN_SHARE * sum(work.values())) and not moved or not entries:
            return None
        first = max(sorted(moved or new), key=(moved or new).get)
        plan = SkinPlan(self.carid, whole.slot, whole.slot_types, whole.token, source_json=whole.source_json,
                        source_jbeam=whole.source_jbeam)
        main = next(iter(entries))
        beside = not moved and (first in entries or not self._joins(first, main)
                                or (self._alike(first, main) or 0.0) > _SAME_WAY)
        if beside:
            plan.materials.update(whole.materials)
        uv_set = self.uv_set(first)
        for base in sorted({**moved, **new}, key=lambda b: b != first):
            if f"{self.files.material_names.get(base, base)}.{plan.token}.skinname" in plan.materials:
                continue
            why = "" if base == first else self._joins(base, main if beside else first)
            entry = None if why else self._learned(base) or self._painted(base, uv_set)
            if entry is None:
                plan.left_out[base] = why or "it can't be read"
                continue
            plan.from_paint |= not self.by_base[base]
            self._add(plan, base, entry)
        plan.note(f"an add-on's own body: {', '.join(plan.materials)}"
                  f"{' (on the sheet of the vehicle)' if beside else ''}")
        mine = {**moved, **new}.keys() - plan.left_out.keys()
        sizes = {path: sum(self._size(base, meshes & self.brought) for base in mine)
                 for path, meshes in self._read_configurations(
                     self.addon.vfs.files(f"vehicles/{self.carid}/", ".pc", recursive=False)) if path}
        most = max(sizes.values(), default=0.0)
        return plan, [posixpath.splitext(posixpath.basename(path))[0] for path, size in sizes.items()
                      if most and size > 0.5 * most]


def bodywork(car: CarFiles, addon: CarFiles, both: CarFiles, open_meshes) -> dict:
    return _AddonFinder(both, open_meshes, car, addon).bodywork()


def find_body(car: CarFiles, addon: CarFiles, both: CarFiles, open_meshes, work: dict, covered: set):
    return _AddonFinder(both, open_meshes, car, addon).own_body(work, covered)


def find(files: CarFiles, open_meshes=None, slot: str = "") -> SkinPlan:
    return _Finder(files, open_meshes).plan(slot)


def main_slot(files: CarFiles) -> tuple:
    name, types = _Finder(files).slot()
    return (name, *types)


class LooseFiles:

    def __init__(self, carid: str, paths: Iterable[str]):
        self._paths = {f"vehicles/{carid}/{os.path.basename(p)}": p for p in paths if p and os.path.isfile(p)}

    def files(self, prefix: str, ext: str = "", recursive: bool = True) -> list:
        kinds = {"materials.json": (".json",), "materials.cs": (".cs",)}.get(ext, (ext,))
        return [v for v in self._paths if v.lower().startswith(prefix.lower()) and v.lower().endswith(kinds)]

    def exists(self, vpath: str) -> bool:
        return any(v.lower() == vpath.lower() for v in self._paths)

    def read(self, vpath: str) -> bytes:
        with open(self._paths[vpath], "rb") as f:
            return f.read()


def find_in_files(carid: str, json_path: str, jbeam_path: str) -> SkinPlan:
    return _Finder(CarFiles(LooseFiles(carid, (json_path, jbeam_path)), carid)).plan(whole=False)


def write_template(plan: SkinPlan, folder: str, jbeam_name: str = "skin.jbeam", part: str = "") -> None:
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "skin.materials.json"), "w", encoding="utf-8") as f:
        json.dump(plan.materials, f, indent=2)
    body = {"information": {"authors": "author", "name": "SKIN NAME", "value": 200},
            "slotType": plan.slot_types[0] if len(plan.slot_types) == 1 else list(plan.slot_types)}
    kind = PAINT_SLOT if plan.token == "skin" else plan.token
    if body["slotType"] != kind:
        body["skinType"] = kind
    if plan.slot != PAINT_SLOT:
        body["information"]["slot"] = plan.slot
    body["globalSkin"] = "SKINNAME"
    with open(os.path.join(folder, jbeam_name), "w", encoding="utf-8") as f:
        json.dump({part or f"{plan.carid}_skin_SKINNAME": body}, f, indent=4)


def check_template(folder: str, plan: SkinPlan) -> str:
    parts, materials = {}, {}
    for name in os.listdir(folder):
        with open(os.path.join(folder, name), "rb") as f:
            data = parse_loose_json(_text(f.read()))
        (parts if name.lower().endswith(".jbeam") else materials).update(data)
    chosen = [body for body in parts.values() if isinstance(body, dict) and _is_skin_part(body) and _skin_name(body)]
    if not chosen:
        return "no part chooses the skin"
    body = chosen[0]
    types = body["slotType"] if isinstance(body["slotType"], list) else [body["slotType"]]
    if not set(types) & set(plan.slot_types):
        return "the part does not fit into the slot"
    ending = f".{_skin_slot(body)}.{_skin_name(body)}".casefold()
    shown = [d for name, d in materials.items() if name.casefold().endswith(ending)]
    if not shown:
        return "no material belongs to the skin"
    for definition in shown:
        if not _is_new(definition):
            return "a material is of the old kind"
        if sum(is_skin_texture(s.get("baseColorMap")) for s in definition["Stages"]) != 1:
            return "a material does not show the skin"
    return ""
