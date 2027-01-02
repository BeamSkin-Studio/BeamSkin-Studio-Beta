from __future__ import annotations

import os
import re
from typing import Optional

from core.skin_maker.filters import Filter, Given
from core.skin_maker.scripts import gimp_program, panels
from core.skin_maker.scripts.common import Run, Script, kept, settings_from
from core.skin_maker.scripts.raster import NeedsGimp, ScriptError
from core.skin_maker.work import limited

SCHEME, GIMP_PYTHON, GIMP_PROGRAM, SCRIPT, ACTIONS, PANEL = "scheme", "gimp_python", "gimp_program", "script", "actions", "panel"
FOLDERS = {SCHEME: "GIMP", GIMP_PYTHON: "GIMP", GIMP_PROGRAM: "GIMP", SCRIPT: "Photoshop", ACTIONS: "Photoshop", PANEL: "Photoshop"}
ASKING_KINDS = (GIMP_PYTHON, GIMP_PROGRAM, PANEL)
ENDINGS = {".scm": SCHEME, ".jsx": SCRIPT, ".js": SCRIPT, ".psjs": SCRIPT, ".atn": ACTIONS}
VERSION = 3
_PATIENCE = 20
_IGNORED = {"node_modules", "__pycache__"}


def is_gimp(path: str) -> bool:
    try:
        with open(path, "rb") as f:
            text = f.read(4 << 20).decode("utf-8", "replace")
    except OSError:
        return False
    return bool(re.search(r"""require_version\s*\(\s*['"]Gimp['"]|\bfrom\s+gimpfu\b|\bimport\s+(?:gimp|gimpfu|gimpplugin)\b""", text))


def for_photoshop(path: str) -> bool:
    try:
        with open(path, "rb") as f:
            text = f.read(1 << 20).decode("utf-8", "replace")
    except OSError:
        return False
    return bool(re.search(r"""#\s*target\s+["']?photoshop|@target\s+photoshop|\bapp\s*\.\s*(activeDocument|documents|bringToFront)|require\s*\(\s*["']photoshop["']|\bexecuteAction\s*\(""", text))


def kind_of(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    return ENDINGS.get(ext) or (GIMP_PYTHON if ext == ".py" and is_gimp(path) else GIMP_PROGRAM if gimp_program.is_program(path) else "")


def _language(kind: str):
    if kind == SCHEME:
        from core.skin_maker.scripts import script_fu as found
    elif kind == GIMP_PYTHON:
        from core.skin_maker.scripts import gimp_python as found
    elif kind == GIMP_PROGRAM:
        found = gimp_program
    elif kind == ACTIONS:
        from core.skin_maker.scripts import actions as found
    else:
        from core.skin_maker.scripts import photoshop as found
    return found


def scripts_of(path: str, kind: str = "") -> list:
    return _language(kind or kind_of(path)).scripts_of(path)


def start(path: str, kind: str, name: str, run: Run) -> None:
    _language(kind).start(path, name, run)


def files(folder: str) -> list:
    out = []
    for name in dict.fromkeys(FOLDERS.values()):
        for root, dirs, names in os.walk(os.path.join(folder, name)):
            if FOLDERS[PANEL] == name and panels.kind_of(root):
                out.append((root, PANEL))
                dirs[:] = []
                continue
            dirs[:] = sorted((d for d in dirs if d[0] not in "._" and d not in _IGNORED), key=str.casefold)
            for file in sorted(names, key=str.casefold):
                path = os.path.join(root, file)
                kind = kind_of(path) if file[0] not in "._" else ""
                if kind and FOLDERS[kind] == name:
                    out.append((path, kind))
    return out


def find(folder: str) -> list:
    from core.skin_maker.plugins import PREFIX, Plugin, _plain
    out, seen = [], set()
    for path, kind in files(folder):
        stem = os.path.basename(path) if kind == PANEL else os.path.splitext(os.path.basename(path))[0]
        id_ = f"{PREFIX}{kind}.{_plain(stem)}"
        while id_ in seen:
            id_ += "_"
        seen.add(id_)
        out.append(Plugin(id_, path, kind, stem, files=panels.files(path) if kind == PANEL else [path]))
    return out


def load(folder: str, allowed: dict, known: dict) -> list:
    from core.skin_maker.plugins import ASKING, BROKEN, READY, digest, explain
    out = find(folder)
    for plugin in out:
        try:
            plugin.digest = digest(plugin.files)
        except OSError as e:
            plugin.state, plugin.problem = BROKEN, explain(e)
            continue
        trusted = allowed.get(plugin.id) or {}
        if plugin.kind in ASKING_KINDS and trusted.get("digest") != plugin.digest and not trusted.get("always"):
            plugin.state = ASKING
            continue
        stamp = [plugin.digest, VERSION]
        said = known.get(plugin.path)
        if not said or said.get("stamp") != stamp:
            said = known[plugin.path] = {"stamp": stamp, **_look_into(plugin.path, plugin.kind)}
            if said.get("needs"):
                del known[plugin.path]
        if plugin.state == READY:
            _take_in(plugin, said)
    gimp_program.keep_only([plugin.path for plugin in out if plugin.kind in (GIMP_PROGRAM, GIMP_PYTHON) and plugin.state != ASKING])
    return out


def _look_into(path: str, kind: str) -> dict:
    try:
        if kind == PANEL:
            return {"panel": panels.kept(panels.about(path))}
        if kind == GIMP_PROGRAM:
            return {"scripts": [kept(one) for one in gimp_program.scripts_of(path)], "outside": True}
        return {"scripts": [kept(one) for one in limited(lambda: scripts_of(path, kind), _PATIENCE)]}
    except gimp_program.NoGimp as e:
        return {"needs": e.version}
    except ScriptError as e:
        if kind == GIMP_PYTHON and isinstance(e, NeedsGimp):
            return _look_into(path, GIMP_PROGRAM)
        return {"error": str(e) + (f" (line {e.at})" if getattr(e, "at", 0) else "")}
    except TimeoutError:
        return {"error": "It was not ready in time."}
    except RecursionError:
        return {"error": "It calls itself without an end."}
    except Exception as e:
        print(f"[WARNING] skin_maker: script {os.path.basename(path)!a}: {type(e).__name__}: {e}")
        return {"error": f"{type(e).__name__}: {e}"}


def _take_in(plugin, said: dict) -> None:
    from core.skin_maker.plugins import BROKEN, EMPTY, _plain
    if said.get("needs"):
        plugin.state, plugin.code = BROKEN, f"gimp{said['needs']}"
        return
    if said.get("error"):
        plugin.state, plugin.problem = BROKEN, said["error"]
        return
    if "panel" in said:
        _take_panel(plugin, panels.read(plugin.path, said["panel"]))
        return
    if not said.get("scripts"):
        plugin.state = EMPTY
        return
    names = set()
    for one in said["scripts"]:
        name = _plain(one["name"])
        while name in names:
            name += "_"
        names.add(name)
        plugin.filters.append(Filter(f"{plugin.id}.{name}", Given(one["title"] or one["name"]), None, (), "effect", premultiplied=True, placed=True,
                                     menu=one.get("menu", ""), owner=plugin, host={"script": one["name"], "known": one, "asks": bool(one.get("settings")) or bool(said.get("outside")), "outside": bool(said.get("outside"))}))
        plugin.author = plugin.author or one.get("author", "")
    if len(plugin.filters) == 1:
        plugin.name, plugin.about, plugin.menu = plugin.filters[0].label, said["scripts"][0].get("about", ""), plugin.filters[0].menu
    else:
        plugin.about = ", ".join(f.label for f in plugin.filters)


def _take_panel(plugin, about: panels.About) -> None:
    from core.skin_maker.plugins import EMPTY, _plain
    plugin.name, plugin.author, plugin.version = about.name or plugin.name, about.author, about.version
    shown = [entry for entry in about.entries if entry.kind != "hidden"]
    if not shown:
        plugin.state = EMPTY
    for i, entry in enumerate(shown):
        plugin.filters.append(Filter(f"{plugin.id}.{i}_{_plain(entry.id or entry.title)}", Given(entry.title or about.name), None, (), "effect", menu=about.name if len(shown) > 1 else "", owner=plugin,
                                     host={"panel": about, "entry": entry, "asks": entry.kind != "command"}))
    plugin.about = ", ".join(f.label for f in plugin.filters) if len(shown) > 1 else ""


def is_panel(filter_) -> bool:
    return isinstance(filter_.host, dict) and "panel" in filter_.host


def is_script(filter_) -> bool:
    return isinstance(filter_.host, dict) and "script" in filter_.host


def script_of(filter_) -> Script:
    known = filter_.host["known"]
    return Script(**{name: known[name] for name in ("name", "title", "menu", "about", "author", "needs_image")}, settings=settings_from(known))


def text_of(error: BaseException) -> Optional[str]:
    at = getattr(error, "at", 0)
    if isinstance(error, ScriptError):
        return str(error) + (f" (line {at})" if at and "(line " not in str(error) else "")
    if isinstance(error, RecursionError):
        return "It calls itself without an end."
    return None
