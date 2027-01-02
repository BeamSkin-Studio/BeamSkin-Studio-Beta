from __future__ import annotations

import os
import re
from collections import Counter
from dataclasses import dataclass
from typing import Iterable, Optional

from core import skin_finder
from core.model_preview.jbeam_reader import _is_skin_part, _meshes, decode_bytes, parse_loose_json
from core.model_preview.vehicle_fs import VehicleFS, find_beamng_content

BODY, PARTS, SKINS, CONFIGS, SHARED = "body", "parts", "skins", "configs", "shared"
GAME, MOD, NOWHERE = "game", "mod", ""
SHARED_FOLDERS = ("common", "simple_traffic")

_BODY_SIZE = 2.0
_MAIN_PART = re.compile(rb'slotType"?\s*[:=]?\s*(?:\[[^\]]*?)?"main"')


@dataclass
class Car:
    carid: str
    name: str
    origin: str = NOWHERE
    mod: str = ""
    roots: tuple = ()


@dataclass
class DiscoveredAddon:
    kind: str
    cars: list
    display_name: str = ""
    image_path: Optional[str] = None
    configs: int = 0
    skins: int = 0
    about: str = ""
    fits: bool = False


def holds_vehicle(files: skin_finder.CarFiles) -> bool:
    folder = f"vehicles/{files.carid}/".lower()
    if any(files.part_files[name].lower().startswith(folder) for name in files.main_parts()):
        return True
    return any(path.lower().startswith(folder) and path.lower().endswith(".jbeam")
               and _MAIN_PART.search(files.vfs.read(path)) for path in files.unread)


_HELD: dict = {}


def mod_holds(path: str, carid: str) -> bool:
    try:
        key = os.path.normcase(os.path.abspath(path)), os.stat(path).st_mtime_ns, carid.lower()
        if key not in _HELD:
            vfs = VehicleFS([path])
            try:
                _HELD[key] = any(data and _MAIN_PART.search(data)
                                 for data in vfs.read_many(vfs.files(f"vehicles/{carid}/", ".jbeam")))
            finally:
                vfs.close()
        return _HELD[key]
    except Exception as e:
        print(f"[WARNING] mod_kinds: {path!r} can't be looked through: {type(e).__name__}: {e}")
        return False


class Garage:

    def __init__(self, beside: Iterable[str] = ()):
        self._beside = [p for p in beside if p]
        self._cars: dict = {}
        self._content = find_beamng_content()

    def find(self, carid: str, not_in: str = "") -> Car:
        key = carid.lower(), os.path.normcase(os.path.abspath(not_in)) if not_in else ""
        if key not in self._cars:
            self._cars[key] = self._look_for(carid, key[1])
        return self._cars[key]

    def _look_for(self, carid: str, not_in: str) -> Car:
        from core.config import VEHICLE_IDS
        names = {k.lower(): v for k, v in VEHICLE_IDS.items()}
        listed = names.get(carid.lower()) or self._added().get(carid.lower(), "")
        stock = os.path.join(self._content, "vehicles", f"{carid}.zip") if self._content else ""
        if stock and os.path.isfile(stock) or carid.lower() in names:
            roots = (stock,) if stock and os.path.isfile(stock) else ()
            return Car(carid, listed or _title(roots, carid) or carid, GAME, "", roots)
        for path in self._mods(carid):
            if os.path.normcase(os.path.abspath(path)) != not_in and mod_holds(path, carid):
                return Car(carid, listed or _title((path,), carid) or carid, MOD, path, (path,))
        return Car(carid, listed or carid)

    @staticmethod
    def _added() -> dict:
        from utils.file_ops import load_added_vehicles_json
        return {k.lower(): str(v) for k, v in load_added_vehicles_json().items()}

    def _mods(self, carid: str) -> list:
        from core.model_preview.configs import game_mods, vehicle_dirs
        from core.uv_exporter import mod_locations
        paths = [p for p in mod_locations.locations(carid) if os.path.exists(p)] + self._beside
        try:
            paths += [mod.path for mod in game_mods(include_inactive=True)]
        except Exception as e:
            print(f"[WARNING] mod_kinds: the mods folder can't be read: {type(e).__name__}: {e}")
        found, seen = [], set()
        for path in paths:
            norm = os.path.normcase(os.path.abspath(path))
            if norm not in seen and carid.lower() in vehicle_dirs(path):
                found.append(path)
            seen.add(norm)
        return found


def _title(roots: Iterable[str], carid: str) -> str:
    from core.model_preview.configs import translate
    if not roots:
        return ""
    vfs = VehicleFS(roots)
    try:
        info = parse_loose_json(decode_bytes(vfs.read(f"vehicles/{carid}/info.json")))
        words = [translate(info.get(a) or info.get(b)).strip() for a, b in (("Brand", "brand"), ("Name", "name"))]
        return " ".join(w for w in words if w)
    except Exception as e:
        print(f"[DEBUG] mod_kinds: no name of {carid!r}: {type(e).__name__}: {e}")
        return ""
    finally:
        vfs.close()


class Addon:

    def __init__(self, files: skin_finder.CarFiles, car: Car, open_files, open_meshes):
        self.files, self.car = files, car
        self._open, self._open_meshes = open_files, open_meshes
        self._work: Optional[dict] = None
        self._car_files = self._both = self._vfs = None
        folder = f"vehicles/{files.carid}/".lower()
        own = [name for name, path in files.part_files.items() if path.lower().startswith(folder)]
        self.parts = [name for name in own if not _is_skin_part(files.parts[name])]
        self.skins = len(own) - len(self.parts)
        if not own:
            self.skins = len({(s.token, s.skin) for s in files.skins if s.path.lower().startswith(folder)})
        self.configs = [os.path.splitext(os.path.basename(path))[0]
                        for path in files.vfs.files(folder, ".pc", recursive=False)]

    @property
    def kind(self) -> str:
        if self.parts:
            return BODY if sum(self.work.values()) >= _BODY_SIZE else PARTS
        return SKINS if self.skins else CONFIGS if self.configs else ""

    @property
    def work(self) -> dict:
        if self._work is None:
            self._work = {}
            meshes = {mesh.casefold() for name in self.parts for mesh in _meshes(self.files.parts[name])}
            if meshes and meshes & self._open_meshes().materials.keys():
                try:
                    self._join()
                    self._work = skin_finder.bodywork(self._car_files, self.files, self._both, self._open_meshes)
                except Exception as e:
                    print(f"[WARNING] mod_kinds: bodywork for {self.files.carid!r}: {type(e).__name__}: {e}")
        return self._work

    def _join(self) -> None:
        if self._both is None:
            carid = self.files.carid
            own = self._open()
            self._vfs = VehicleFS([*self.car.roots, *own.roots])
            alone = VehicleFS(self.car.roots)
            try:
                self._car_files = skin_finder.CarFiles(alone, carid)
            finally:
                alone.close()
            self._both = skin_finder.joined(self._car_files, self.files, self._vfs)

    def skinned_by_car(self) -> set:
        if self.car.origin != MOD:
            return set()
        self._join()
        vfs = VehicleFS(self.car.roots)
        try:
            plan = skin_finder.find(self._car_files, lambda: skin_finder.Meshes(vfs, self.files.carid))
            return {name.rsplit(".", 2)[0].casefold() for name in plan.materials}
        finally:
            vfs.close()

    def own_body(self, covered: set) -> Optional[tuple]:
        if self.kind != BODY or not self.car.roots or not covered:
            return None
        try:
            return skin_finder.find_body(
                self._car_files, self.files, self._both,
                lambda: skin_finder.Meshes(self._vfs, self.files.carid), self.work, covered)
        except Exception as e:
            print(f"[WARNING] mod_kinds: body for {self.files.carid!r}: {type(e).__name__}: {e}")
            return None

    def word(self) -> str:
        words, car = Counter(), self.files.carid.lower()
        for name in self.parts:
            if _meshes(self.files.parts[name]):
                rest = [w for w in re.split(r"[^a-z0-9]+", name.lower()) if w and w != car]
                words.update(rest[:1])
        best = max(sorted(words), key=words.get) if words else ""
        return best if len(best) > 1 else ""

    def close(self) -> None:
        if self._vfs is not None:
            self._vfs.close()
