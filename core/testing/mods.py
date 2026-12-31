from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass, field

from core.testing import skins

_AUTHOR = "BeamSkin Studio"
_TEXTS = (".jbeam", ".json", ".pc")
_COMMENT = re.compile(rb"^\s*//[^\n]*\n?", re.M)
_LEFT_OVER = re.compile(r"skinname|\bcarid\b|your[ _]?skin|\{'\w+': ", re.I)
_REAL_KEYS = {"skinName"}


@dataclass
class Item:
    body: skins.Body
    kind: str
    skin: dict = field(default_factory=dict)
    problems: list = field(default_factory=list)
    not_for_it: str = ""
    folder: str = ""
    config: str = ""
    parts: dict = field(default_factory=dict)
    materials: list = field(default_factory=list)
    only_here: list = field(default_factory=list)
    mark: str = ""

    @property
    def key(self) -> str:
        return f"{self.body.key}|{self.kind}"

    @property
    def title(self) -> str:
        kind = skins.BY_KEY.get(self.kind)
        return kind.title if kind else self.kind.partition(":")[2]


def mod_name(carid: str) -> str:
    return f"beamskin_test_{carid}"


class _Ear:

    def __init__(self, real):
        self.real, self.listeners = real, {}

    def write(self, text):
        found = self.listeners.get(threading.get_ident())
        if found is not None:
            found += [line.strip() for line in text.splitlines() if line.lstrip().startswith(("[ERROR]", "[WARNING]"))]
        return self.real.write(text)

    def __getattr__(self, name):
        return getattr(self.real, name)


_ear_lock = threading.Lock()


@contextmanager
def _complaints():
    found, me = [], threading.get_ident()
    with _ear_lock:
        if not isinstance(sys.stdout, _Ear):
            sys.stdout = _Ear(sys.stdout)
        ear = sys.stdout
        ear.listeners[me] = found
    try:
        yield found
    finally:
        with _ear_lock:
            ear.listeners.pop(me, None)
            if sys.stdout is ear and not ear.listeners:
                sys.stdout = ear.real


def _project(carid: str, items: list) -> dict:
    cars = {}
    for item in items:
        body = item.body
        car = cars.setdefault(f"{carid}_{body.suffix}" if body.suffix else carid, {
            "base_carid": carid, "variant_suffix": body.suffix, "display_name": body.name, "skins": []})
        car["skins"].append(item.skin)
    return {"mod_name": mod_name(carid), "author": _AUTHOR, "cars": cars}


def _export(carid: str, items: list, into: str, unpacked: bool = True) -> tuple:
    from core.file_ops import generate_multi_skin_mod, without_mods_folder
    with _complaints() as said, without_mods_folder():
        made = generate_multi_skin_mod(_project(carid, items), output_path=into, unpacked=unpacked, overwrite=True)
    return made, list(dict.fromkeys(said))


def _reason(e: BaseException) -> str:
    return f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else 'no reason given'}"


def configuration_files(body: skins.Body, into: str, kind: str = "") -> tuple:
    from PIL import Image
    name = body.key.replace(":", "_") + ("_windows" if kind == "windows" else "")
    pc, picture = os.path.join(into, f"{name}.pc"), os.path.join(into, f"{name}.jpg")
    if not os.path.exists(pc):
        with open(pc, "w", encoding="utf-8") as f:
            json.dump(skins.configuration(body, kind), f, indent=1)
    if not os.path.exists(picture):
        Image.new("RGB", (500, 281), (90, 90, 95)).save(picture)
    return pc, picture


def make(carid: str, items: list, mods_folder: str, work: str, and_zip: bool = False) -> None:
    ready = []
    for item in items:
        item.problems, item.materials, item.parts, item.mark, item.not_for_it = [], [], {}, "", ""
        if item.kind == "windows" and not has_windows(carid):
            item.not_for_it = "It has no windows."
            continue
        try:
            pc, picture = configuration_files(item.body, work, item.kind)
            if item.kind in skins.BY_KEY:
                item.skin = skins.make(item.body, item.kind, pc, picture)
            else:
                item.skin.setdefault("config_data", {"config_type": "Custom", "config_name": item.skin["name"],
                                                     "pc_file_path": pc, "jpg_file_path": picture})
            ready.append(item)
        except Exception as e:
            print(f"[WARNING] testing: {item.key}: {_reason(e)}")
            item.problems.append(f"The skin could not be put together. {_reason(e)}")
    made = os.path.join(mods_folder, mod_name(carid))
    if not ready:
        shutil.rmtree(made, ignore_errors=True)
        return
    try:
        made, said = _export(carid, ready, mods_folder)
    except Exception as e:
        print(f"[WARNING] testing: {carid}: {_reason(e)}")
        good = []
        for item in ready:
            with tempfile.TemporaryDirectory(prefix="bss_test_") as alone:
                try:
                    _export(carid, [item], alone)
                    good.append(item)
                except Exception as own:
                    item.problems.append(f"The export failed. {_reason(own)}")
        if len(good) == len(ready):
            for item in ready:
                item.problems.append(f"The export failed with all skins together, not one by one. {_reason(e)}")
        shutil.rmtree(made, ignore_errors=True)
        if not good or len(good) == len(ready):
            return
        ready = good
        made, said = _export(carid, ready, mods_folder)
    _check(carid, ready, made, said)
    if and_zip:
        _check_zip(carid, ready, made, work)


def has_windows(carid: str) -> bool:
    from core.file_ops import _load_window_materials, without_mods_folder
    with without_mods_folder():
        return bool(_load_window_materials(carid))


def _files(folder: str) -> dict:
    return {os.path.relpath(os.path.join(root, name), folder).replace(os.sep, "/"): os.path.join(root, name)
            for root, _folders, names in os.walk(folder) for name in names}


def _read(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def _parsed(path: str):
    from core.model_preview.jbeam_reader import decode_bytes, parse_loose_json
    data = parse_loose_json(decode_bytes(_read(path)))
    if not isinstance(data, dict):
        raise ValueError("not a table")
    return data


def _parsed_or_empty(path: str) -> dict:
    try:
        return _parsed(path)
    except Exception:
        return {}


def _left_overs(data, found: set) -> set:
    if isinstance(data, dict):
        for key, value in data.items():
            _left_overs("" if key in _REAL_KEYS else key, found)
            _left_overs(value, found)
    elif isinstance(data, list):
        for value in data:
            _left_overs(value, found)
    elif isinstance(data, str) and _LEFT_OVER.search(data):
        found.add(data)
    return found


def _vehicle(carid: str):
    from core.model_preview.sources import _material_vfs
    from core.model_preview.variants import added_mod_roots
    return _material_vfs(carid, tuple(added_mod_roots(carid)))


_all_names: dict = {}


def _in_the_game(ref: str) -> bool:
    from core.model_preview.vehicle_fs import find_beamng_content
    content = find_beamng_content()
    if content not in _all_names:
        names = set()
        for name in os.listdir(os.path.join(content, "vehicles")) if content else ():
            if name.lower().endswith(".zip"):
                with zipfile.ZipFile(os.path.join(content, "vehicles", name)) as z:
                    names |= {n.lower().rpartition(".")[0] for n in z.namelist() if n.lower().endswith((".dds", ".png", ".jpg"))}
        _all_names[content] = names
    return ref.lower() in _all_names[content]


def _slots_text(vfs, carid: str) -> bytes:
    names = vfs.files(f"vehicles/{carid}/", ".jbeam") + vfs.files("vehicles/common/", ".jbeam")
    return b"\n".join(data for data in vfs.read_many(names) if isinstance(data, bytes))


def _check(carid: str, items: list, made: str, said: list) -> None:
    from core import self_check
    from core.file_ops import _generated_skin_parts, _names_of_the_game, config_file_name
    from core.testing.skins import KINDS
    files = _files(made)
    folders = {}
    for folder, name in self_check.skin_folders(_project(carid, items)).items():
        folders.setdefault(name, []).append(folder)
    _names, broken = self_check._inside(made, False)
    vfs = _vehicle(carid)
    game_configs = _names_of_the_game(carid)[1]
    slots = None
    own = {}
    for item in items:
        one = next(iter(self_check.skin_folders(_project(carid, [item]))))
        real = next((n[:len(one)] for n in files if n.lower().startswith(one)), "")
        item.folder = real.rstrip("/")
        if not real:
            item.problems.append(f"The skin is not in the mod ({one}).")
            continue
        mine = own[item.key] = {n for n in files if n.startswith(real)}
        name = config_file_name(item.folder[len(f"vehicles/{carid}/"):], game_configs)
        config = f"vehicles/{carid}/{name}.pc"
        extra = {n for n in files if n.lower() in (config.lower(), f"vehicles/{carid}/{name}.jpg".lower(),
                                                   f"vehicles/{carid}/info_{name}.json".lower())}
        mine |= extra
        item.config = next((n for n in extra if n.lower().endswith(".pc")), "")
        info = next((n for n in extra if n.lower().endswith(".json")), "")
        if len(extra) < 3:
            item.problems.append("The configuration is not complete: " + ", ".join(
                what for what, ending in ((".pc file", ".pc"), ("picture", ".jpg"), ("info file", ".json"))
                if not any(n.lower().endswith(ending) for n in extra)) + " missing.")
        elif item.config:
            told, wanted = _parsed_or_empty(files[info]), item.skin["config_data"]
            wrong = [what for what, key in (("Configuration", "config_name"), ("Config Type", "config_type")) if told.get(what) != wanted[key]]
            if wrong:
                item.problems.append(f"The configuration\u2019s info file does not say its {' and '.join(wrong)}: the game cannot show the name.")

        for n in sorted(mine):
            if not n.lower().endswith(_TEXTS):
                continue
            try:
                data = _parsed(files[n])
            except Exception as e:
                item.problems.append(f"{os.path.basename(n)} cannot be read. {_reason(e)}")
                continue
            left = _left_overs(data, set())
            if left:
                item.problems.append(f"Texts that are not finished in {os.path.basename(n)}: {', '.join(sorted(left)[:3])}")
            if n.lower().endswith("materials.json"):
                item.materials += [str(entry.get("name") or key) for key, entry in data.items() if isinstance(entry, dict)]
                try:
                    json.loads(_COMMENT.sub(b"", _read(files[n])).decode("utf-8"))
                except ValueError as e:
                    item.problems.append(f"{os.path.basename(n)} is not clean JSON. {_reason(e)}")
        if not item.materials:
            item.problems.append("The skin has no materials.")
        own_parts = skins.only_here(item.body)[1]
        item.only_here = [name for name in item.materials if name.lower().partition(".skin")[0] in own_parts]
        gone = sorted({ref for n, ref in broken if n in mine and not _in_the_game(ref)
                       and not any(vfs.exists(f"{ref}.{x}") for x in ("dds", "png", "jpg"))})
        if gone:
            item.problems.append(f"Textures that are nowhere: {', '.join(gone[:3])}" + (f" and {len(gone) - 3} more" if len(gone) > 3 else ""))

        item.parts = _generated_skin_parts(os.path.join(made, item.folder))
        if not item.parts:
            item.problems.append("The skin has no part that can be chosen.")
        for slot, part in item.parts.items():
            slots = _slots_text(vfs, carid) if slots is None else slots
            if f'"{slot}"'.encode() not in slots:
                item.problems.append(f"The vehicle has no slot \u201c{slot}\u201d.")
        if item.config and item.parts:
            chosen = _parsed_or_empty(files[item.config]).get("parts") or {}
            wrong = [slot for slot, part in item.parts.items() if chosen.get(slot) != part]
            if wrong:
                item.problems.append(f"The configuration does not choose the skin in {', '.join(wrong)}.")
        word = re.compile(rf"(?<!\w){re.escape(item.folder.rpartition('/')[2])}(?!\w)")
        item.problems += [f"The exporter said: {line}" for line in said if word.search(line)]

    shared = set(files) - set().union(*own.values()) if own else set()
    for item in items:
        mine = own.get(item.key, set()) | (shared if item.kind not in {k.key for k in KINDS} - {"windows"} else set())
        whole = hashlib.sha1()
        for n in sorted(mine):
            data = _read(files[n])
            whole.update(n.encode() + b"\0" + hashlib.sha1(_COMMENT.sub(b"", data) if n.lower().endswith(_TEXTS) else data).digest())
        item.mark = whole.hexdigest()


def _check_zip(carid: str, items: list, made: str, work: str) -> None:
    into = os.path.join(work, "zip")
    try:
        packed, _said = _export(carid, items, into, unpacked=False)
        with zipfile.ZipFile(packed) as z:
            damaged = z.testzip()
            inside = {i.filename: z.read(i) if i.filename.lower().endswith(_TEXTS) else i.CRC for i in z.infolist()}
        files = _files(made)
        import zlib
        wrong = sorted(set(files) ^ set(inside)) or [
            n for n, path in files.items() if (
                _COMMENT.sub(b"", _read(path)) != _COMMENT.sub(b"", inside[n]) if n.lower().endswith(_TEXTS) else zlib.crc32(_read(path)) != inside[n])]
        if damaged or wrong:
            items[0].problems.append(f"The .zip file is not the same as the folder: {damaged or ', '.join(wrong[:3])}")
        os.remove(packed)
    except Exception as e:
        items[0].problems.append(f"The export as .zip failed. {_reason(e)}")
