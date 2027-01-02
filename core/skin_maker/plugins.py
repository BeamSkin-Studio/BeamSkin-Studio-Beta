from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import sys
import traceback
import types
from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np

from core.skin_maker import depth, file_plugins
from core.skin_maker import hosts as hosting
from core.skin_maker import plugin_api as api
from core.skin_maker.blend import MODES
from core.skin_maker.expressions import BadFormula, check, evaluate
from core.skin_maker.filters import FILTERS, Filter, Given, Once, Param, Place, table_of, through
from core.skin_maker.scripts import finding
from core.skin_maker.work import limited

PREFIX = "plugin."
JSON, PYTHON = "json", "python"
READY, ASKING, BROKEN, EMPTY = "ready", "asking", "broken", "empty"
_ENDINGS = {hosting.PAINTNET: (".dll", ".cs"), hosting.PHOTOSHOP: (".8bf",)}
_WHOLE_SIDE = 8192
_PATIENCE = 10
_KINDS = {"int": "int", "integer": "int", "float": "float", "number": "float", "bool": "bool", "switch": "bool",
          "choice": "choice", "color": "color", "colour": "color", "angle": "angle", "point": "point", "seed": "seed",
          "text": "text"}
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*$")
_TAKEN = {"r", "g", "b", "a", "c", "x", "y", "u", "v", "width", "height", "first", "second", "left", "top", "right", "bottom",
          "cx", "cy", "pi", "e", "filter", "pixel", "kernel", "move", "opacity", "blend", "divide", "add", "smooth", "edge"}


class PluginProblem(Exception):
    pass


@dataclass
class Plugin:
    id: str
    path: str
    kind: str = JSON
    name: str = ""
    author: str = ""
    version: str = ""
    about: str = ""
    menu: str = ""
    adjustment: bool = False
    digest: str = ""
    state: str = READY
    problem: str = ""
    code: str = ""
    filters: list = field(default_factory=list)
    formats: list = field(default_factory=list)
    files: list = field(default_factory=list)


def find(folder: str) -> list:
    out, seen = [], {}
    try:
        names = sorted(os.listdir(folder), key=str.casefold)
    except OSError:
        return []
    for name in names:
        path = os.path.join(folder, name)
        stem, ext = os.path.splitext(name)
        if name[0] in "._":
            continue
        if os.path.isdir(path):
            if name in hosting.NAMES.values() or name in finding.FOLDERS.values():
                continue
            stem = name
            files = [os.path.join(path, n) for n in ("plugin.json", "plugin.py") if os.path.isfile(os.path.join(path, n))]
            if not files:
                continue
            code = sorted(os.path.join(root, n) for root, _dirs, there in os.walk(path) for n in there if n.lower().endswith(".py"))
            files = files[:1] + [f for f in code if f != files[0]]
        elif ext.lower() in (".json", ".py"):
            files = [path]
        else:
            continue
        kind = PYTHON if any(f.lower().endswith(".py") for f in files) else JSON
        plugin = Plugin(PREFIX + re.sub(r"[^a-z0-9]+", "_", stem.lower()).strip("_"), path, kind, stem, files=files)
        if plugin.id in seen:
            plugin.state, plugin.problem = BROKEN, f"“{os.path.basename(seen[plugin.id])}” has the same name."
        seen.setdefault(plugin.id, path)
        out.append(plugin)
    return out


def find_hosted(folder: str) -> list:
    out, seen = [], set()
    for kind, name in hosting.NAMES.items():
        for root, dirs, names in os.walk(os.path.join(folder, name)):
            dirs[:] = sorted((d for d in dirs if d[0] not in "._"), key=str.casefold)
            for file in sorted(names, key=str.casefold):
                path, (stem, ext) = os.path.join(root, file), os.path.splitext(file)
                if ext.lower() not in _ENDINGS[kind] or not hosting.kind_of(path):
                    continue
                id_ = f"{PREFIX}{kind}.{_plain(stem)}"
                while id_ in seen:
                    id_ += "_"
                seen.add(id_)
                out.append(Plugin(id_, path, kind, stem, files=[path]))
    return out


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or hashlib.sha1(text.encode()).hexdigest()[:8]


def _read(path: str) -> str:
    with open(path, "rb") as f:
        return f.read().decode("utf-8-sig")


def digest(files: list) -> str:
    out = hashlib.sha256()
    for path in files:
        with open(path, "rb") as f:
            data = f.read()
        out.update(f"{os.path.basename(path)}:{len(data)}:".encode() + data)
    return out.hexdigest()


def load(folder: str, allowed: Optional[dict] = None, language: str = "en") -> list:
    out = find(folder)
    for plugin in out:
        if plugin.state == BROKEN:
            continue
        try:
            plugin.digest = digest(plugin.files)
            trusted = (allowed or {}).get(plugin.id) or {}
            if plugin.kind == PYTHON and trusted.get("digest") != plugin.digest and not trusted.get("always"):
                plugin.state = ASKING
                _describe(plugin, _header(plugin), language)
                continue
            if plugin.kind == JSON:
                _load_json(plugin, language)
            else:
                limited(lambda p=plugin: _load_python(p, language), _PATIENCE)
        except (PluginProblem, BadFormula) as e:
            plugin.state, plugin.problem = BROKEN, str(e)
        except TimeoutError:
            plugin.state, plugin.problem = BROKEN, f"It was not ready after {_PATIENCE} seconds."
        except Exception as e:
            plugin.state, plugin.problem = BROKEN, explain(e, plugin)
    return out


def load_hosted(folder: str, allowed: dict, hosts: hosting.Hosts, known: dict) -> list:
    out, new = find_hosted(folder), {}
    for plugin in out:
        try:
            plugin.digest = digest(plugin.files)
            trusted = allowed.get(plugin.id) or {}
            if trusted.get("digest") != plugin.digest and not trusted.get("always"):
                plugin.state = ASKING
                continue
        except OSError as e:
            plugin.state, plugin.problem = BROKEN, explain(e)
            continue
        stamp = [plugin.digest, hosting.stamp(plugin.kind)]
        if known.get(plugin.path, {}).get("stamp") != stamp:
            known.pop(plugin.path, None)
            new.setdefault(plugin.kind, []).append((plugin, stamp))
    for kind, some in new.items():
        try:
            found = hosts.look_into(kind, [plugin.path for plugin, _stamp in some])
        except hosting.HostProblem as e:
            for plugin, _stamp in some:
                plugin.state, plugin.code = BROKEN, e.code
            continue
        for plugin, stamp in some:
            said = found.get(plugin.path, {"error": "crashed"})
            if said.get("error") in hosting.NOT_ALWAYS:
                plugin.state, plugin.code = BROKEN, said["error"]
            else:
                known[plugin.path] = {**said, "stamp": stamp}
    for plugin in out:
        if plugin.state == READY:
            _take_in(plugin, known[plugin.path])
    out += finding.load(folder, allowed, known)
    for path in known.keys() - {plugin.path for plugin in out}:
        del known[path]
    return out


_COPYRIGHT = re.compile(r"(?i)^\s*(copyright)?\s*(\(c\)|©)?\s*(\d{4}(\s*-\s*\d{4})?)?\s*(by\b)?")


def _take_in(plugin: Plugin, found: dict) -> None:
    effects, plugin.formats = [e for e in found.get("effects", ()) if not e.get("why")], file_plugins.made(plugin, found)
    for one in found.get("formats", ()):
        _by(plugin, one)
    if not effects and not plugin.formats:
        why = found.get("error") or next((e["why"] for e in found.get("effects", ()) if e.get("why")), "none")
        plugin.state, plugin.code = (EMPTY, "") if why == "none" else (BROKEN, why)
        plugin.problem = found.get("said") or found.get("name") or ""
        return
    names = set()
    for effect in effects:
        name = _plain(effect["type"].rpartition(".")[2])
        while name in names:
            name += "_"
        names.add(name)
        effect = {**effect, "file": plugin.path, "bits": found.get("bits", 64)}
        label = effect["name"].removesuffix("...").removesuffix("…").strip()
        plugin.filters.append(Filter(f"{plugin.id}.{name}", Given(label), None, (), "adjust" if effect.get("adjustment") else "effect",
                                     premultiplied=True, placed=True, menu=effect.get("menu", ""), owner=plugin, host=effect))
        _by(plugin, effect)
    if len(effects) == 1:
        plugin.name, plugin.about = plugin.filters[0].label, effects[0].get("about", "")
    else:
        plugin.about = ", ".join(f.label for f in plugin.filters)


def _by(plugin: Plugin, told: dict) -> None:
    plugin.author = plugin.author or _COPYRIGHT.sub("", told.get("author", "")).strip()
    plugin.version = plugin.version or re.sub(r"^[0.]+$", "", told.get("version", ""))


def register(plugins: list) -> None:
    file_plugins.register(plugins)
    for name in [name for name in FILTERS if name.startswith(PREFIX)]:
        del FILTERS[name]
    for plugin in plugins:
        FILTERS.update({f.id: f for f in plugin.filters})


def explain(error: BaseException, plugin: Optional[Plugin] = None) -> str:
    if isinstance(error, (api.PluginError, PluginProblem, BadFormula)):
        return str(error)
    if isinstance(error, SyntaxError):
        return f"{error.msg} (line {error.lineno})"
    text = f"{type(error).__name__}: {error}" if str(error) else type(error).__name__
    files = [os.path.normcase(f) for f in plugin.files] if plugin is not None else []
    for frame in reversed(traceback.extract_tb(error.__traceback__)):
        if os.path.normcase(frame.filename) in files:
            return f"{text} (line {frame.lineno})"
    return text


def _said(value, language: str, what: str = "") -> str:
    if isinstance(value, dict):
        value = value.get(language) or value.get(language[:2]) or value.get("en") or next(iter(value.values()), "")
    if not isinstance(value, (str, int, float)):
        raise PluginProblem(f"{what or 'This'} must be a text, not {value!r}.")
    return str(value)


def _header(plugin: Plugin) -> dict:
    if plugin.files[0].lower().endswith(".json"):
        return _json(plugin.files[0])
    for node in ast.parse(_read(plugin.files[0])).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "PLUGIN" for t in node.targets):
            if isinstance(node.value, ast.Dict):
                out = {}
                for key, value in zip(node.value.keys, node.value.values):
                    try:
                        out[ast.literal_eval(key)] = ast.literal_eval(value)
                    except (ValueError, TypeError):
                        pass
                return out
    return {}


def _json(path: str) -> dict:
    try:
        found = json.loads(_read(path))
    except ValueError as e:
        raise PluginProblem(f"{os.path.basename(path)} is not valid JSON: {e}") from None
    if not isinstance(found, dict):
        raise PluginProblem(f"{os.path.basename(path)} must hold an object: {{ ... }}")
    return found


def _describe(plugin: Plugin, about: dict, language: str) -> None:
    if about.get("api", 1) != api.API:
        raise PluginProblem(f"It was made for another version of the plugin system ({about['api']}, not {api.API}).")
    plugin.name = _said(about.get("name") or plugin.name, language, "name")
    plugin.author, plugin.version, plugin.about, plugin.menu = (
        _said(about.get(key, ""), language, key) for key in ("author", "version", "about", "menu"))
    plugin.adjustment = bool(about.get("adjustment"))


def _number(entry: dict, key: str, default, where: str) -> float:
    value = entry.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PluginProblem(f"{where}: “{key}” must be a number.")
    return value


def _params(settings, language: str) -> tuple:
    if not isinstance(settings, (list, tuple)):
        raise PluginProblem("“settings” must be a list.")
    out, seen = [], set()
    for i, entry in enumerate(settings):
        where = f"Setting {i + 1}"
        if not isinstance(entry, dict):
            raise PluginProblem(f"{where} must be an object.")
        key = entry.get("id", "")
        if not isinstance(key, str) or not _NAME.match(key) or key in _TAKEN or key in seen:
            raise PluginProblem(f"{where}: “id” must be a name of its own made of letters, digits and _, not {key!r}.")
        seen.add(key)
        where = f"Setting “{key}”"
        kind = _KINDS.get(entry.get("type", "float"))
        if kind is None:
            raise PluginProblem(f"{where}: there is no type {entry['type']!r}. There are: {', '.join(dict.fromkeys(_KINDS.values()))}.")
        how = {"unit": _said(entry.get("unit", ""), language), "curved": bool(entry.get("fine")), "help": _said(entry.get("help", ""), language)}
        low, high, choices = 0, 100, ()
        if kind in ("int", "float"):
            low, high = _number(entry, "min", 0, where), _number(entry, "max", 100, where)
            if not low < high:
                raise PluginProblem(f"{where}: “min” must be less than “max”.")
            default = min(high, max(low, _number(entry, "default", low, where)))
            low, high, default = (int(v) if kind == "int" else float(v) for v in (low, high, default))
        elif kind == "angle":
            low, high, default = -180.0, 180.0, float(_number(entry, "default", 0, where))
            how["unit"] = "°"
        elif kind == "seed":
            default = int(_number(entry, "default", 1, where))
        elif kind == "bool":
            default = bool(entry.get("default", False))
        elif kind == "text":
            default = str(entry.get("default", ""))
        elif kind == "point":
            default = entry.get("default", [0, 0])
            if not (isinstance(default, (list, tuple)) and len(default) == 2 and all(isinstance(v, (int, float)) for v in default)):
                raise PluginProblem(f"{where}: “default” must be two numbers from -1 to 1.")
            default = tuple(min(1.0, max(-1.0, float(v))) for v in default)
        elif kind == "color":
            default = entry.get("default", "first")
            if default not in ("first", "second") and _color(default) is None:
                raise PluginProblem(f"{where}: “default” must be a color like \"#ff6600\", \"first\" or \"second\".")
        else:
            listed = entry.get("choices")
            if not isinstance(listed, (list, tuple)) or not listed:
                raise PluginProblem(f"{where}: “choices” must be a list.")
            if all(isinstance(c, (list, tuple)) and len(c) == 2 for c in listed):
                choices = tuple((c[0], Given(_said(c[1], language))) for c in listed)
            else:
                choices = tuple((i, Given(_said(c, language))) for i, c in enumerate(listed))
            default = entry.get("default", choices[0][0])
            if default not in [c[0] for c in choices]:
                raise PluginProblem(f"{where}: “default” is none of the choices.")
        when = entry.get("when")
        if when is not None:
            if not isinstance(when, dict) or len(when) != 1 or next(iter(when)) not in seen:
                raise PluginProblem(f"{where}: “when” must name one setting before this one and its values.")
            other, wanted = next(iter(when.items()))
            how["when"] = (other, tuple(wanted) if isinstance(wanted, (list, tuple)) else (wanted,))
        out.append(Param(key, Given(_said(entry.get("name", key), language)), default, low, high, kind, choices, **how))
    return tuple(out)


def _color(text) -> Optional[tuple]:
    if not isinstance(text, str) or not re.fullmatch(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})", text):
        return None
    text = text[1:]
    if len(text) == 3:
        text = "".join(c * 2 for c in text)
    return tuple(int(text[i:i + 2], 16) for i in range(0, len(text), 2)) + ((255,) if len(text) == 6 else ())


def settings_of(params: tuple, values: dict, place: Place) -> api.Settings:
    out = api.Settings()
    for p in params:
        value = values[p.key]
        if p.kind == "color":
            found = place.first if value == "first" else place.second if value == "second" else _color(value) or (0, 0, 0, 255)
            value = tuple(v / 255 for v in found)
        elif p.kind == "point":
            value = tuple(value)
        out[p.key] = value
    return out


def _load_json(plugin: Plugin, language: str) -> None:
    found = _json(plugin.files[0])
    _describe(plugin, found, language)
    params = _params(found.get("settings", []), language)
    steps = found.get("steps")
    if not isinstance(steps, list) or not steps:
        raise PluginProblem("“steps” must be a list with at least one step.")
    names = _names(params)
    made = [_step(step, i + 1, names) for i, step in enumerate(steps)]

    def apply(place: Place, values: dict) -> np.ndarray:
        settings = settings_of(params, values, place)
        numbers = _numbers(settings, place)
        read = _Reader(place)
        for step in made:
            read = step(read, numbers, place)
        return api.texels(read(place.left, place.top, place.side, place.side))
    plugin.filters = [_as_filter(plugin, apply, params)]


def _as_filter(plugin: Plugin, apply: Callable, params: tuple) -> Filter:
    return Filter(plugin.id, Given(plugin.name), apply, params, "adjust" if plugin.adjustment else "effect", premultiplied=True, placed=True,
                  menu=plugin.menu, owner=plugin)


_SCALARS = ("width", "height", "left", "top", "right", "bottom", "cx", "cy", "first.r", "first.g", "first.b", "first.a", "second.r",
            "second.g", "second.b", "second.a")
_PIXEL = ("r", "g", "b", "a", "x", "y", "u", "v")


def _names(params: tuple) -> set:
    out = set(_SCALARS)
    for p in params:
        out |= {f"{p.key}.{c}" for c in "rgba"} if p.kind == "color" else {f"{p.key}.x", f"{p.key}.y"} if p.kind == "point" else (
            set() if p.kind == "text" or p.kind == "choice" and not all(isinstance(c[0], (int, float)) for c in p.choices) else {p.key})
    return out


def _numbers(settings: dict, place: Place) -> dict:
    left, top, right, bottom = place.selection
    out = {"width": float(place.size[0]), "height": float(place.size[1]), "left": float(left), "top": float(top), "right": float(right),
           "bottom": float(bottom), "cx": place.middle[0], "cy": place.middle[1]}
    colors = {"first": tuple(v / 255 for v in place.first), "second": tuple(v / 255 for v in place.second)}
    for key, value in (*colors.items(), *settings.items()):
        if isinstance(value, tuple):
            out.update({f"{key}.{name}": float(v) for name, v in zip("xy" if len(value) == 2 else "rgba", value)})
        elif isinstance(value, (int, float)):
            out[key] = float(value)
    return out


class _Reader:

    def __init__(self, place: Place):
        self.place, self.kept = place, None

    def __call__(self, left, top, width, height):
        area = (left, top, width, height)
        if self.kept is None or self.kept[0] != area:
            self.kept = (area, api.floats(self.place._read(left, top, width, height, self.place.level)))
        return self.kept[1]


def _step(step, number: int, names: set) -> Callable:
    where = f"Step {number}"
    if not isinstance(step, dict):
        raise PluginProblem(f"{where} must be an object.")
    kinds = [k for k in ("filter", "pixel", "kernel", "move") if k in step]
    if len(kinds) != 1:
        raise PluginProblem(f"{where} must have exactly one of “filter”, “pixel”, “kernel” or “move”.")
    kind = kinds[0]
    opacity, mode = step.get("opacity", 1), step.get("blend", "normal")
    opacity = _formula(opacity, names, f"{where}, opacity")
    if mode not in MODES:
        raise PluginProblem(f"{where}: there is no blend mode {mode!r}. There are: {', '.join(MODES)}.")
    known = {"opacity", "blend", kind}
    if kind == "filter":
        fn = _filter_step(step, where, names, known)
    elif kind == "pixel":
        fn = _pixel_step(step["pixel"], where, names)
    elif kind == "kernel":
        fn = _kernel_step(step, where, names, known)
    else:
        fn = _move_step(step["move"], where, names)
    strange = set(step) - known
    if strange:
        raise PluginProblem(f"{where} has an entry that is not known: “{sorted(strange)[0]}”.")
    plain = opacity == 1 and mode == "normal"

    def make(read, numbers, place):
        after = fn(read, numbers, place)
        if plain:
            return after

        def mixed(*area):
            amount = float(np.clip(evaluate(opacity, numbers), 0, 1))
            old, new = read(*area), after(*area)
            if mode != "normal":
                return api.blend(old, new, mode, amount)
            a, b = old[..., 3:], new[..., 3:]
            alpha = a + (b - a) * amount
            color = (old[..., :3] * a * (1 - amount) + new[..., :3] * b * amount) / np.maximum(alpha, 1e-6)
            return np.concatenate([color, alpha], -1)
        return mixed
    return make


def _formula(value, names: set, where: str):
    if isinstance(value, str):
        value = value.lstrip().removeprefix("=")
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise PluginProblem(f"{where} must be a number or a formula, not {value!r}.")
    try:
        check(value, names)
    except BadFormula as e:
        raise PluginProblem(f"{where}: {e}") from None
    return value


def _filter_step(step: dict, where: str, names: set, known: set) -> Callable:
    name = step["filter"]
    filter_ = FILTERS.get(name) if isinstance(name, str) and not name.startswith(PREFIX) else None
    if filter_ is None:
        there = ", ".join(n for n in FILTERS if not n.startswith(PREFIX))
        raise PluginProblem(f"{where}: there is no filter {name!r}. There are: {there}.")
    given = {}
    for p in filter_.params:
        if p.key not in step:
            continue
        known.add(p.key)
        value, spot = step[p.key], f"{where}, {p.key}"
        if p.kind in ("int", "float", "angle", "seed"):
            given[p.key] = _formula(value, names, spot)
        elif p.kind == "bool":
            given[p.key] = value if isinstance(value, bool) else _formula(value, names, spot)
        elif p.kind == "choice":
            if value not in [c[0] for c in p.choices]:
                raise PluginProblem(f"{spot} must be one of: {', '.join(str(c[0]) for c in p.choices)}.")
            given[p.key] = value
        else:
            given[p.key] = value

    def values_of(numbers):
        out = filter_.defaults()
        for p in filter_.params:
            if p.key in given:
                value = given[p.key]
                if p.kind in ("int", "float", "angle", "seed") or p.kind == "bool" and not isinstance(value, bool):
                    value = float(np.max(evaluate(value, numbers)))
                    if p.kind in ("int", "float"):
                        value = min(p.high, max(p.low, value))
                    value = value if p.kind == "float" or p.kind == "angle" else bool(value) if p.kind == "bool" else round(value)
                out[p.key] = value
        return out

    def make(read, numbers, place):
        values = filter_.scaled(values_of(numbers), place.level)
        table = table_of(filter_, values, 16 if place.fine else 8) if filter_.table else None
        reach = filter_.reach(values)

        def after(left, top, width, height):
            if filter_.placed:
                made = filter_.apply(_here(read, place, make, left, top, width, height), values)[:height, :width]
                made = depth.worked(made)
                return api.floats(made) if filter_.premultiplied else np.asarray(made, np.float32) / 255
            picture = read(left - reach, top - reach, width + 2 * reach, height + 2 * reach)
            if filter_.premultiplied:
                made = api.floats(depth.worked(filter_.apply(api.texels(picture), values)))
            else:
                texels = np.clip(np.nan_to_num(picture), 0, 1) * np.float32(255)
                texels = texels.astype(np.float32) if place.fine else (texels + 0.5).astype(np.uint8)
                texels = through(table, texels) if table is not None else filter_.apply(texels, values)
                made = depth.worked(texels).astype(np.float32) / 255
            return made[reach:reach + height, reach:reach + width]
        return after
    return make


def _here(read, place: Place, step, left, top, width, height) -> Place:
    def read_on(x, y, w, h, level):
        if isinstance(read, _Reader):
            return place._read(x, y, w, h, level)
        factor = 1 << (level - place.level)
        made = api.texels(read(x * factor, y * factor, w * factor, h * factor))
        return made if factor == 1 else made.reshape(h, factor, w, factor, 4).mean((1, 3)).astype(made.dtype)
    return Place(read_on, left, top, max(width, height), place.level, place.size, place.selection, (place.first, place.second),
                 place.once(("step", step), Once), bits=16 if place.fine else 8)


def _around(left, top, width, height, place: Place) -> dict:
    size = 1 << place.level
    x = ((np.arange(left, left + width, dtype=np.float32) + 0.5) * size - 0.5)[None]
    y = ((np.arange(top, top + height, dtype=np.float32) + 0.5) * size - 0.5)[:, None]
    return {"x": x, "y": y, "u": (x + 0.5) / place.size[0], "v": (y + 0.5) / place.size[1]}


def _pixel_step(formulas, where: str, names: set) -> Callable:
    if not isinstance(formulas, dict) or not formulas:
        raise PluginProblem(f"{where}: “pixel” must be an object with formulas for r, g, b or a.")
    names, helpers = names | set(_PIXEL), []
    for key, value in (formulas.get("let") or {}).items():
        if not _NAME.match(key) or key in names:
            raise PluginProblem(f"{where}, let: “{key}” cannot be used as a name.")
        helpers.append((key, _formula(value, names, f"{where}, {key}")))
        names = names | {key}
    outs = {}
    for key, value in formulas.items():
        if key == "let":
            continue
        if key not in ("r", "g", "b", "a", "rgb"):
            raise PluginProblem(f"{where}: “{key}” is none of let, r, g, b, a and rgb.")
        outs[key] = _formula(value, names | ({"c"} if key == "rgb" else set()), f"{where}, {key}")

    def make(read, numbers, place):
        def after(left, top, width, height):
            picture = read(left, top, width, height)
            here = {**numbers, **_around(left, top, width, height, place), **{n: picture[..., i] for i, n in enumerate("rgba")}}
            for key, formula in helpers:
                here[key] = evaluate(formula, here)
            out = np.array(picture, np.float32)
            for i, name in enumerate("rgba"):
                if name in outs:
                    out[..., i] = evaluate(outs[name], here)
                elif "rgb" in outs and name != "a":
                    out[..., i] = evaluate(outs["rgb"], {**here, "c": picture[..., i]})
            return np.clip(np.nan_to_num(out, posinf=1.0), 0, 1)
        return after
    return make


def _kernel_step(step: dict, where: str, names: set, known: set) -> Callable:
    rows = step["kernel"]
    if not (isinstance(rows, list) and rows and all(isinstance(r, list) and len(r) == len(rows[0]) and r for r in rows)
            and len(rows) % 2 and len(rows[0]) % 2 and len(rows) <= 31 and len(rows[0]) <= 31):
        raise PluginProblem(f"{where}: “kernel” must be a table with an odd number of rows and columns (31 at most).")
    cells = [[_formula(v, names, f"{where}, kernel") for v in row] for row in rows]
    divide, add = (_formula(step.get(key, default), names, f"{where}, {key}") for key, default in (("divide", 0), ("add", 0)))
    known |= {"divide", "add"}

    def make(read, numbers, _place):
        weights = np.array([[float(evaluate(v, numbers)) for v in row] for row in cells], np.float32)
        by = float(evaluate(divide, numbers)) or float(weights.sum()) or 1.0
        down, right = len(rows) // 2, len(rows[0]) // 2
        plus = float(evaluate(add, numbers))

        def after(left, top, width, height):
            picture = read(left - right, top - down, width + 2 * right, height + 2 * down)
            made = api.kernel(picture, weights / by)[down:down + height, right:right + width]
            made[..., :3] = np.clip(made[..., :3] + plus, 0, 1)
            return made
        return after
    return make


def _move_step(formulas, where: str, names: set) -> Callable:
    if not isinstance(formulas, dict) or not set(formulas) & {"x", "y"} or set(formulas) - {"x", "y", "let", "edge", "smooth"}:
        raise PluginProblem(f"{where}: “move” needs formulas for x and y: where each pixel takes its color from.")
    names, helpers = names | {"x", "y", "u", "v"}, []
    for key, value in (formulas.get("let") or {}).items():
        if not _NAME.match(key) or key in names:
            raise PluginProblem(f"{where}, let: “{key}” cannot be used as a name.")
        helpers.append((key, _formula(value, names, f"{where}, {key}")))
        names = names | {key}
    to_x, to_y = (_formula(formulas.get(key, key), names, f"{where}, {key}") for key in "xy")
    edge, smooth = formulas.get("edge", "clamp"), bool(formulas.get("smooth", True))
    if edge not in ("clamp", "wrap", "mirror", "none"):
        raise PluginProblem(f"{where}: “edge” must be \"clamp\", \"wrap\", \"mirror\" or \"none\".")

    def make(read, numbers, place):
        def after(left, top, width, height):
            here = {**numbers, **_around(left, top, width, height, place)}
            for key, formula in helpers:
                here[key] = evaluate(formula, here)
            x, y = (np.broadcast_to(np.asarray(evaluate(f, here), np.float32), (height, width)) for f in (to_x, to_y))
            return api.floats(_here(read, place, make, left, top, width, height).sample(x, y, edge, smooth))
        return after
    return make


def _load_python(plugin: Plugin, language: str) -> None:
    sys.modules.setdefault("skinmaker", api)
    path = next(f for f in plugin.files if f.lower().endswith(".py") and os.path.basename(f).lower() in (
        "plugin.py", os.path.basename(plugin.path).lower()))
    name = "skinmaker_plugins_" + plugin.id[len(PREFIX):]
    module = types.ModuleType(name)
    module.__file__ = path
    if os.path.isdir(plugin.path):
        module.__path__, module.__package__ = [plugin.path], name
        for old in [n for n in sys.modules if n.startswith(name + ".")]:
            del sys.modules[old]
    sys.modules[name] = module
    exec(compile(_read(path), path, "exec"), module.__dict__)
    about = _json(plugin.files[0]) if plugin.files[0].lower().endswith(".json") else getattr(module, "PLUGIN", None)
    if not isinstance(about, dict):
        raise PluginProblem("There is no PLUGIN = {...} in it that says what it is called and which settings it has.")
    _describe(plugin, about, language)
    render, prepare = getattr(module, "render", None), getattr(module, "prepare", None)
    if not callable(render):
        raise PluginProblem("There is no function render(src, ctx) in it.")
    params = _params(about.get("settings", []), language)
    reach = _formula(about.get("reach", 0), _names(params), "reach")
    bytes_, whole = about.get("format", "float") == "uint8", bool(about.get("whole"))

    def context(place, values, margin):
        return api.Context(place, settings_of(params, values, place), margin, prepare if callable(prepare) else None)

    def picture_of(texels):
        picture = api.floats(texels)
        return (picture * 255 + 0.5).astype(np.uint8) if bytes_ else picture

    def rendered(place, texels, about_it):
        source = picture_of(texels)
        if not bytes_:
            return api.finished(render(source, about_it), source, bytes_)
        seen, floats = source.copy() if place.fine else None, api.floats(texels)
        made = api.finished(render(source, about_it), floats, bytes_)
        return api.kept(made, seen, floats) if place.fine else made

    def apply(place: Place, values: dict) -> np.ndarray:
        if whole:
            return _part_of(place, place.once(("made", place.level), lambda: _all_at_once(place, values)))
        far = float(np.max(evaluate(reach, _numbers(settings_of(params, values, place), place))))
        margin = min(2048, int(np.ceil(max(0.0, far) * place.scale)))
        made = rendered(place, place.texels(margin), context(place, values, margin))
        inside = slice(margin, margin + place.side)
        return api.texels(made[inside, inside])

    def _all_at_once(place, values):
        if max(place.size) * place.scale > _WHOLE_SIDE:
            raise api.PluginError(f"This plugin works on the whole picture at once and can only do that up to {_WHOLE_SIDE} × {_WHOLE_SIDE} pixels.")
        texels = place.whole(place.level)
        everything = _Everything(place, texels.shape)
        return api.texels(rendered(place, texels, context(everything, values, 0)))
    plugin.filters = [_as_filter(plugin, apply, params)]


class _Everything(Place):

    def __init__(self, place: Place, shape: tuple):
        super().__init__(place._read, 0, 0, max(shape[:2]), place.level, place.size, place.selection, (place.first, place.second), place.once,
                         bits=16 if place.fine else 8)
        self._shape = shape

    def grid(self, reach: int = 0) -> tuple:
        x, y = super().grid(0)
        return x[:self._shape[0], :self._shape[1]], y[:self._shape[0], :self._shape[1]]


def _part_of(place: Place, whole: np.ndarray) -> np.ndarray:
    out = np.zeros((place.side, place.side, 4), whole.dtype)
    part = whole[place.top:place.top + place.side, place.left:place.left + place.side]
    out[:part.shape[0], :part.shape[1]] = part
    return out
