from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Callable


@dataclass
class Setting:
    key: str
    label: str
    kind: str
    default: object = None
    low: float = 0
    high: float = 100
    choices: tuple = ()
    help: str = ""


@dataclass
class Script:
    name: str
    title: str
    menu: str = ""
    about: str = ""
    author: str = ""
    settings: list = field(default_factory=list)
    needs_image: bool = True
    run: Callable = None


def own_folder() -> str:
    import os
    from core.settings import get_data_dir
    return os.path.join(get_data_dir(), "skin_maker_scripts")


def label_of(text: str) -> str:
    text = re.sub(r"_(?=\S)", "", str(text)).strip()
    return re.sub(r"\s*(\.\.\.|…|:)\s*$", "", text) or str(text).strip()


def menu_of(path: str) -> str:
    parts = [label_of(p) for p in re.sub(r"<[^>]*>", "", str(path)).split("/") if p.strip()]
    while parts and parts[0].casefold() in ("filters", "script-fu", "python-fu", "image", "xtns", "scripts", "automate", "file"):
        parts.pop(0)
    return " / ".join(parts[:2])


def key_of(label: str, taken: set) -> str:
    made = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_") or "setting"
    key, i = made, 2
    while key in taken:
        key, i = f"{made}_{i}", i + 1
    taken.add(key)
    return key


@dataclass
class Run:
    world: object
    image: object = None
    drawable: object = None
    values: dict = field(default_factory=dict)
    colors: tuple = ((0, 0, 0, 1), (1, 1, 1, 1))
    brush: float = 20.0
    progress: Callable = lambda share, text="": None
    ask: Callable = lambda kind, **what: None
    files: set = field(default_factory=set)
    said: list = field(default_factory=list)
    shown: list = field(default_factory=list)
    others: list = field(default_factory=list)
    again: bool = False


def kept(script: Script) -> dict:
    out = {name: getattr(script, name) for name in ("name", "title", "menu", "about", "author", "needs_image")}
    out["settings"] = [{**asdict(one), "choices": [list(c) for c in one.choices]} for one in script.settings]
    return out


def settings_from(known: dict) -> list:
    return [Setting(**{**one, "choices": tuple(tuple(c) for c in one["choices"])}) for one in known.get("settings", ())]
