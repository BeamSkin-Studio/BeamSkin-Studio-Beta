from __future__ import annotations

import json
import os
import shutil
import threading
from datetime import datetime

from core import testing
from core.testing import pictures

NEW, CHANGED, LOOK, PROBLEM, WRONG, RIGHT, NONE = "new", "changed", "look", "problem", "wrong", "right", "none"
TITLES = {
    NEW: "Not tested yet",
    CHANGED: "Changed since it was right",
    LOOK: "To look at",
    PROBLEM: "Problem",
    WRONG: "Wrong",
    RIGHT: "Right",
    NONE: "Not for this vehicle",
}


class Store:

    def __init__(self):
        self._path = os.path.join(testing.folder(), "results.json")
        self._lock = threading.RLock()
        try:
            with open(self._path, encoding="utf-8") as f:
                self.items = json.load(f)["items"]
        except (OSError, ValueError, KeyError, TypeError):
            self.items = {}

    def save(self) -> None:
        with self._lock:
            try:
                with open(self._path + ".part", "w", encoding="utf-8") as f:
                    json.dump({"items": self.items}, f, indent=1, ensure_ascii=False)
                os.replace(self._path + ".part", self._path)
            except OSError as e:
                print(f"[WARNING] testing: the results could not be saved: {type(e).__name__}: {e}")

    @staticmethod
    def _valid(entry: dict, other) -> bool:
        return bool(other) and bool(entry.get("mark")) and other.get("mark") == entry["mark"] and other.get("game") == entry.get("game")

    def state(self, key: str) -> str:
        with self._lock:
            entry = self.items.get(key)
            if not entry:
                return NEW
            if entry.get("none"):
                return NONE
            seen, right = entry.get("seen"), entry.get("right")
            seen = seen if self._valid(entry, seen) else None
            if seen and seen.get("wrong"):
                return WRONG
            if set(self.problems(key)) - set((right or {}).get("problems", ())):
                return PROBLEM
            if self._valid(entry, right) and not (seen and seen.get("different")):
                return RIGHT
            if seen:
                return LOOK
            return CHANGED if right else NEW

    def needs_game(self, key: str) -> bool:
        with self._lock:
            entry, state = self.items.get(key) or {}, self.state(key)
            return state in (NEW, CHANGED, WRONG, PROBLEM) or state == LOOK and not self._valid(entry, entry.get("seen"))

    def problems(self, key: str) -> list:
        with self._lock:
            entry = self.items.get(key) or {}
            seen = entry.get("seen") if self._valid(entry, entry.get("seen")) else None
            return list(dict.fromkeys([*entry.get("problems", ()), *(seen or {}).get("problems", ())]))

    def pictures(self, key: str, right: bool = False) -> dict:
        with self._lock:
            entry = self.items.get(key) or {}
            names = (entry.get("right" if right else "seen") or {}).get("pictures", {})
        found = {shot: os.path.join(testing.folder(), *name.split("/")) for shot, name in names.items()}
        return {shot: path for shot, path in found.items() if os.path.exists(path)}

    def outdated(self, key: str) -> bool:
        with self._lock:
            entry = self.items.get(key) or {}
            return bool(entry.get("seen")) and not self._valid(entry, entry["seen"])

    def files_checked(self, item, game: str) -> None:
        with self._lock:
            entry = self.items.setdefault(item.key, {})
            entry.update(name=item.body.name, title=item.title, mark=item.mark, game=game, problems=list(item.problems), none=item.not_for_it)

    def seen_in_game(self, item, problems: list, shots: dict) -> None:
        name = item.key.replace(":", "_").replace("|", "_")
        name = "".join(c if c.isalnum() or c in "-_" else "_" for c in name)
        kept = {}
        for shot, source in shots.items():
            kept[shot] = f"last/{name}_{shot}.jpg"
            try:
                pictures.keep(source, os.path.join(testing.folder("last"), f"{name}_{shot}.jpg"))
                os.remove(source)
            except OSError as e:
                print(f"[WARNING] testing: a picture of {item.key}: {type(e).__name__}: {e}")
        with self._lock:
            entry = self.items[item.key]
            entry["seen"] = {"mark": entry["mark"], "game": entry["game"], "problems": problems, "pictures": kept,
                             "when": datetime.now().isoformat(" ", "seconds")}
            right, before, now = entry.get("right"), self.pictures(item.key, True), self.pictures(item.key)
            if not right or not before:
                return
            try:
                same = before.keys() == now.keys() and all(pictures.same(before[shot], now[shot], item.kind) for shot in now)
            except OSError as e:
                print(f"[WARNING] testing: comparing {item.key}: {type(e).__name__}: {e}")
                return
            if not same:
                entry["seen"]["different"] = True
            elif set(self.problems(item.key)) <= set(right.get("problems", ())):
                right.update(mark=entry["mark"], game=entry["game"])

    def say(self, keys, right: bool, in_game: bool = False) -> None:
        with self._lock:
            for key in keys:
                entry = self.items.get(key)
                seen = (entry or {}).get("seen")
                if entry and in_game and not self._valid(entry, seen):
                    seen = entry["seen"] = {"mark": entry["mark"], "game": entry["game"], "problems": [], "pictures": {},
                                            "when": datetime.now().isoformat(" ", "seconds")}
                if not entry or entry.get("none") or not self._valid(entry, seen):
                    continue
                seen["wrong"] = not right
                if not right:
                    continue
                seen["different"] = False
                kept = {}
                for shot, path in self.pictures(key).items():
                    kept[shot] = "right/" + os.path.basename(path)
                    shutil.copyfile(path, os.path.join(testing.folder("right"), os.path.basename(path)))
                entry["right"] = {"mark": entry["mark"], "game": entry["game"], "pictures": kept, "problems": self.problems(key),
                                  "when": datetime.now().isoformat(" ", "seconds")}
            self.save()

    def summary(self, keys) -> str:
        from core.updater import CURRENT_VERSION as app_version
        keys = list(keys)
        with self._lock:
            count = {state: sum(self.state(key) == state for key in keys) for state in TITLES}
            games = sorted({self.items[key].get("game") or "?" for key in keys if key in self.items})
            lines = [f"BeamSkin Studio {app_version}, BeamNG.drive build {', '.join(games) or '?'}: test of {len(keys)} skins",
                     ", ".join(f"{TITLES[state].lower()}: {n}" for state, n in count.items() if n)]
            for state in (WRONG, PROBLEM, LOOK, CHANGED):
                some = [key for key in keys if self.state(key) == state]
                if some:
                    lines += ["", f"{TITLES[state]}:"]
                for key in some:
                    entry = self.items[key]
                    lines.append(f"- {entry['name']}, {entry['title']} ({key})")
                    lines += [f"    {problem}" for problem in self.problems(key)]
        return "\n".join(lines) + "\n"
