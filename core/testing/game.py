from __future__ import annotations

import filecmp
import json
import os
import re
import shutil
import subprocess

from core import testing
from core.testing import mods

SHOTS = (
    {"name": "front", "side": -0.62, "along": -0.7, "up": 0.42},
    {"name": "back", "side": 0.62, "along": 0.7, "up": 0.42},
)
SIZE = 960, 540
_SETTLE = 0.12


class NoGame(Exception):
    pass


def made_folder() -> str:
    return testing.folder("mods")


def executable() -> str:
    from core.settings import get_beamng_install_path
    install = get_beamng_install_path() or ""
    names = (("Bin64", "BeamNG.drive.x64.exe"),) if os.name == "nt" else (("BinLinux", "BeamNG.drive.x64"),)
    for name in names:
        path = os.path.join(install, *name)
        if install and os.path.isfile(path):
            return path
    raise NoGame("BeamNG.drive wasn\u2019t found. Set its folder in Settings.")


def version() -> str:
    from core.settings import get_beamng_install_path
    try:
        with open(os.path.join(get_beamng_install_path() or "", "integrity.json"), encoding="utf-8") as f:
            found = re.search(r'"buildinfo"\s*:\s*"[^"]*?(\d+)', f.read(600))
        return found.group(1) if found else ""
    except OSError:
        return ""


def _link(source: str, target: str) -> None:
    try:
        os.link(source, target)
    except OSError:
        shutil.copy2(source, target)


def _mirror(source: str, target: str, put=_link) -> set:
    wanted = {os.path.relpath(os.path.join(root, name), source) for root, _folders, names in os.walk(source) for name in names}
    there = {os.path.relpath(os.path.join(root, name), target) for root, _folders, names in os.walk(target) for name in names}
    different = there - wanted
    for name in there - wanted:
        os.remove(os.path.join(target, name))
    for name in sorted(wanted):
        old, new = os.path.join(source, name), os.path.join(target, name)
        if name in there:
            if os.path.samefile(old, new) or filecmp.cmp(old, new, shallow=False):
                continue
            os.remove(new)
        os.makedirs(os.path.dirname(new), exist_ok=True)
        put(old, new)
        different.add(name)
    return different


class Game:
    def __init__(self, name: str = "game"):
        self.name = name
        self.process = None
        self.jobs = 0
        self._log_at = 0
        self._log_text = ""

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    @property
    def closed_by_hand(self) -> bool:
        return self.process is not None and self.process.poll() == 0

    def folder(self, *names: str) -> str:
        return testing.folder(self.name, "current", *names)

    def _box(self, name: str = "") -> str:
        return os.path.join(self.folder("bssTest"), name) if name else self.folder("bssTest")

    def add_vehicle_mods(self, carids) -> bool:
        from core.model_preview.variants import added_mod_roots
        new = set()
        for root in dict.fromkeys(root for carid in carids for root in added_mod_roots(carid)):
            name = os.path.basename(os.path.normpath(root))
            if os.path.isdir(root):
                new |= _mirror(root, self.folder("mods", "unpacked", name), shutil.copy2)
                continue
            target = os.path.join(self.folder("mods"), name)
            if os.path.exists(target):
                if os.path.samefile(root, target) or abs(os.path.getmtime(target) - os.path.getmtime(root)) < 2:
                    continue
                self.stop()
                os.remove(target)
            _link(root, target)
            new.add(name)
        return bool(new)

    def take(self, carids) -> bool:
        new = False
        into = self.folder("mods", "unpacked")
        wanted = [mods.mod_name(carid) for carid in carids]
        if not self.running:
            for name in os.listdir(into):
                if name not in wanted:
                    shutil.rmtree(os.path.join(into, name), ignore_errors=True)
        for name in wanted:
            for changed in _mirror(os.path.join(made_folder(), name), os.path.join(into, name)):
                new = True
                if changed.lower().endswith(".png"):
                    old = os.path.join(self.folder("temp"), changed[:-4] + ".dds")
                    if os.path.exists(old):
                        os.remove(old)
        return new

    def start(self) -> None:
        exe = executable()
        self.stop()
        shutil.rmtree(self._box(), ignore_errors=True)
        self.folder("bssTest", "pictures")
        shutil.copy2(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bssTest.lua"), self.folder("lua", "ge", "extensions"))
        self._choose("settings", {"AudioMasterVol": 0, "fpsLimitBackgroundEnabled": False, "GraphicAntialiasType": "fxaa"})
        self._choose("settings", {"lastVersion": None})
        self._choose("settings/cloud", {"onlineFeatures": None, "telemetry": None})
        self.jobs, self._log_at, self._log_text = 0, 0, ""
        more = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.BELOW_NORMAL_PRIORITY_CLASS} if os.name == "nt" else {"start_new_session": True}
        self.process = subprocess.Popen(
            [exe, "-nosteam", "-noeos", "-userpath", testing.folder(self.name), "-lua", "extensions.load('bssTest')"],
            cwd=os.path.dirname(exe), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **more)
        print(f"[DEBUG] testing: started BeamNG.drive, process {self.process.pid}")

    def _choose(self, folder: str, values: dict) -> None:
        path = os.path.join(self.folder(*folder.split("/")), "settings.json")
        try:
            with open(path, encoding="utf-8") as f:
                chosen = json.load(f)
        except (OSError, ValueError):
            chosen = {}
        with open(path, "w", encoding="utf-8") as f:
            json.dump({key: value for key, value in {**chosen, **values}.items() if value is not None}, f, indent=1)

    def stop(self) -> None:
        if self.running:
            print(f"[DEBUG] testing: closing BeamNG.drive, process {self.process.pid}")
            self.process.kill()
            try:
                self.process.wait(10)
            except subprocess.TimeoutExpired:
                pass
        self.process = None

    @property
    def ready(self) -> bool:
        return self.running and os.path.exists(self._box("ready.json"))

    def _told(self, item: mods.Item) -> dict:
        from core.testing.skins import BY_KEY
        kind = BY_KEY.get(item.kind)
        folder = os.path.join(made_folder(), mods.mod_name(item.body.carid), item.folder)
        pngs = [n for n in sorted(os.listdir(folder)) if n.lower().endswith((".color.png", ".data.png", ".normal.png"))]
        return {"id": item.key, "file": re.sub(r"[^\w\-]+", "_", item.key), "model": item.body.carid, "config": item.config,
                "textures": [f"/temp/{item.folder}/{n[:-4]}.dds" for n in pngs],
                "title": f"{item.body.name} \u2013 {item.title}".replace("\u2013", "-"), "right": kind.right if kind else ""}

    def send(self, items: list, look: bool = False, start: int = 1) -> int:
        self.jobs += 1
        job = {"items": [self._told(item) for item in items], "look": look, "start": start,
               "shots": [{**shot, "width": SIZE[0], "height": SIZE[1], "delay": _SETTLE} for shot in SHOTS]}
        path = self._box(f"job_{self.jobs}.json")
        with open(path + ".part", "w", encoding="utf-8") as f:
            json.dump(job, f, ensure_ascii=False)
        os.replace(path + ".part", path)
        return self.jobs

    def _json(self, name: str):
        try:
            with open(self._box(name), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def result(self, job: int, index: int):
        return self._json(f"result_{job}_{index}.json")

    def done(self, job: int) -> bool:
        return os.path.exists(self._box(f"done_{job}.json"))

    def now(self) -> str:
        return (self._json("now.json") or {}).get("id", "")

    def marks(self) -> dict:
        return self._json(f"marks_{self.jobs}.json") or {}

    def picture(self, name: str) -> str:
        return os.path.join(self.folder(), *name.strip("/").split("/"))

    def said_about(self, item_id: str) -> list:
        path = os.path.join(self.folder(), "beamng.log")
        try:
            with open(path, "rb") as f:
                f.seek(self._log_at)
                new = f.read()
        except OSError:
            return []
        self._log_at += len(new)
        self._log_text = (self._log_text + new.decode("utf-8", "replace"))[-3_000_000:]
        begin, end = f"begin {item_id}\n", f"end {item_id}\n"
        text = self._log_text.replace("\r\n", "\n")
        start = text.rfind(begin)
        if start < 0:
            return []
        stop = text.find(end, start)
        return text[start + len(begin):stop if stop >= 0 else None].splitlines()


_BAD = re.compile(r"\|[EF]\||\|W\|[^|]*(?:material|texture|jbeam|bitmap|dds)", re.I)


def judge(item: mods.Item, result: dict, log: list) -> list:
    if result.get("error"):
        return [f"The game\u2019s script failed: {str(result['error']).splitlines()[0]}"]
    if not result.get("spawned"):
        return ["The vehicle did not appear in the game."]
    problems = []
    on_it = {str(name).lower() for name in result.get("materials") or ()}
    ours = {name.lower() for name in item.materials}
    parts = result.get("parts") or {}
    chosen = {str(part).lower() for part in (parts.values() if isinstance(parts, dict) else parts)}
    not_chosen = [part for part in item.parts.values() if part.lower() not in chosen]
    if not_chosen and (item.body.suffix or len(not_chosen) == len(item.parts)):
        problems.append(f"The game did not take the part {', '.join(not_chosen)}: the vehicle has no place for it.")
    here = {name.lower() for name in item.only_here}
    if ours and on_it and not ours & on_it:
        problems.append("None of the skin\u2019s materials is on the vehicle: the skin is not visible.")
    elif here and not here & on_it:
        first = {name.partition(".skin")[0] for name in here}
        instead = sorted(name for name in on_it if name.partition(".skin")[0] in first)
        problems.append(f"The skin is not on the part that only this body has ({', '.join(sorted(first))})."
                        + (f" There is {', '.join(instead[:3])} instead." if instead else ""))
    elif item.kind != "windows":
        bare = sorted(name for name in on_it if any(one.startswith(f"{name}.skin") for one in ours - on_it))
        if bare:
            problems.append(f"These parts do not show the skin: {', '.join(bare[:4])}.")
    unused = [os.path.basename(name) for name in result.get("unused") or ()]
    if unused:
        problems.append(f"The game does not use {', '.join(unused[:3])}.")
    if len(result.get("pictures") or ()) < len(SHOTS):
        problems.append("The game could not take all pictures.")
    words = {mods.mod_name(item.body.carid), item.folder.lower() + "/"} | {part.lower() for part in item.parts.values()}
    about = [line for line in log if _BAD.search(line) and any(word in line.lower() for word in words)]
    problems += [f"The game said: {line.split('|', 3)[-1].strip()[:200]}" for line in dict.fromkeys(about)][:4]
    return problems


def room_for_two() -> bool:
    from core.problem_report import free_memory
    return (os.cpu_count() or 1) >= 8 and free_memory()[1] >= 7 * 2**30


def other_game_running() -> bool:
    if os.name != "nt":
        return False
    try:
        said = subprocess.run(["tasklist", "/FI", "IMAGENAME eq BeamNG.drive.x64.exe", "/FO", "CSV", "/NH"], capture_output=True,
                              text=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW).stdout
        return "beamng.drive.x64.exe" in said.lower()
    except (OSError, subprocess.SubprocessError):
        return False
