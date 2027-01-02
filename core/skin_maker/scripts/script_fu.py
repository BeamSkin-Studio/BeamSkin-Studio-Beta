from __future__ import annotations

import os
import re
from typing import Optional

from core.skin_maker.scripts import gimp_names
from core.skin_maker.scripts.common import Run, Script, Setting, key_of, label_of, menu_of
from core.skin_maker.scripts.gimp import Array, Color, Flag, Gimp, Plain, gimp_for
from core.skin_maker.scripts.raster import Image, Item, ScriptError, World
from core.skin_maker.scripts.scheme import NIL, Char, Lambda, Mistake, Pair, Scheme, Symbol, listed, shown, written

_KINDS = ("SF-IMAGE SF-DRAWABLE SF-LAYER SF-CHANNEL SF-VECTORS SF-COLOR SF-TOGGLE SF-VALUE SF-STRING SF-FILENAME SF-DIRNAME SF-ADJUSTMENT SF-FONT SF-PATTERN SF-BRUSH SF-GRADIENT SF-OPTION "
          "SF-PALETTE SF-TEXT SF-ENUM SF-DISPLAY").split()
_NEWER = re.compile(r"script-fu-(register-filter|register-procedure|use-v[23])|gimp-image-get-selected-|gimp-image-(get|insert|remove)-paths?\b|gimp-path-(new|bezier|get|stroke)|"
                    r"gimp-drawable-(merge|append)-(new-)?filter|gimp-drawable-filter-|gimp-text-font\b|gimp-text-get-extents-font\b|gimp-group-layer-")
_GIMP = re.compile(r"^(gimp|plug-in|file|script-fu|python-fu|extension|gegl)-")


class ScriptFu(Scheme):

    def __init__(self, path: str, gimp: Optional[Gimp] = None, folder: str = ""):
        with open(path, "rb") as f:
            data = f.read()
        try:
            self.source = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            self.source = data.decode("latin-1")
        self.path, self.around = path, folder or os.path.dirname(path)
        world = World()
        self.newer = bool(_NEWER.search(self.source))
        self.gimp = gimp or Gimp(world, self.around, self.newer)
        self.gimp.newer = self.newer
        super().__init__(self.around, lambda text: None, self.gimp.world.look)
        self.v3, self.scripts, self.menus, self._others, self._loading = False, {}, {}, None, set()
        names = self.globals.vars
        names.update({Symbol(name): number for name, number in gimp_names.constants(self.newer).items()})
        names.update({Symbol(name): i for i, name in enumerate(_KINDS)})
        names.update({Symbol("SF-PATH"): 4, Symbol("SF-VECTORS"): 4, Symbol("TRUE"): 1, Symbol("FALSE"): 0, Symbol("SF-RUN-MODE"): 0, Symbol("SF-ONE-DRAWABLE"): 0, Symbol("SF-ONE-OR-MORE-DRAWABLE"): 1, Symbol("SF-TWO-OR-MORE-DRAWABLE"): 2, Symbol("SF-SLIDER"): 0, Symbol("SF-SPINNER"): 1, Symbol("gimp-directory"): self.around,
                      Symbol("gimp-data-directory"): self.around, Symbol("gimp-plug-in-directory"): self.around, Symbol("gimp-pi"): 3.141592653589793, Symbol("*pi*"): 3.141592653589793,
                      Symbol("script-fu-register"): self._register, Symbol("script-fu-register-filter"): self._register_filter, Symbol("script-fu-register-procedure"): self._register_procedure,
                      Symbol("script-fu-menu-register"): self._menu, Symbol("script-fu-use-v3"): self._use_v3, Symbol("script-fu-use-v2"): lambda: setattr(self, "v3", False),
                      Symbol("script-fu-register-i18n"): lambda *a: True, Symbol("script-fu-script-abort"): self._abort, Symbol("_"): lambda text: text, Symbol("N_"): lambda text: text,
                      Symbol("gettext"): lambda text: text, Symbol("set-gradient"): lambda name: self._ask("gimp-context-set-gradient", name)})
        self.run(self.source)

    def bound(self, name) -> bool:
        return super().bound(name) or bool(_GIMP.match(name)) and self.gimp.knows(name)

    def missing(self, name):
        if _GIMP.match(name) and (self.gimp.knows(name) or name not in self._index()):
            def call(*args, name=str(name)):
                return self._ask(name, *args)
            self.globals.vars[name] = call
            return call
        other = self._index().get(name)
        if other and other not in self._loading:
            self._loading.add(other)
            kept = self.scripts, self.menus
            self.scripts, self.menus = {}, {}
            try:
                with open(other, encoding="utf-8", errors="replace") as f:
                    self.run(f.read())
            finally:
                self.scripts, self.menus = kept
            if name in self.globals.vars:
                return self.globals.vars[name]
        return super().missing(name)

    def _index(self) -> dict:
        if self._others is None:
            self._others = {}
            for root, _dirs, files in os.walk(self.around):
                for file in files:
                    path = os.path.join(root, file)
                    if file.lower().endswith((".scm", ".init")) and os.path.normcase(path) != os.path.normcase(self.path):
                        try:
                            with open(path, encoding="utf-8", errors="replace") as f:
                                found = re.findall(r"^\s{0,3}\(define(?:-macro)?\s+\(*([^\s()]+)", f.read(), re.M)
                        except OSError:
                            continue
                        for name in found:
                            self._others.setdefault(Symbol(name), path)
        return self._others

    def _ask(self, name: str, *args):
        given, named, at = [], {}, 0
        while at < len(args):
            if isinstance(args[at], Symbol) and args[at].startswith("#:") and at + 1 < len(args):
                named[args[at][2:]] = self._in(args[at + 1])
                at += 2
                continue
            given.append(self._in(args[at]))
            at += 1
        return self._out(self.gimp.call(name, given, named))

    def _in(self, v):
        if isinstance(v, Pair) or v is NIL:
            return [self._in(one) for one in v]
        if isinstance(v, list):
            return [self._in(one) for one in v]
        return str(v) if isinstance(v, (Char, Symbol)) else v

    def _out(self, v):
        values = []
        for one in v if isinstance(v, tuple) and not isinstance(v, Color) else (v,):
            if isinstance(one, Plain):
                values.append(listed([self._one(x) for x in one]))
            elif isinstance(one, Array):
                if not self.newer:
                    values.append(len(one))
                values.append(listed(one) if one and isinstance(one[0], str) else [self._one(x) for x in one])
            else:
                values.append(self._one(one))
        if v is None:
            values = [True] if not self.v3 else [NIL]
            return listed([-1]) if not self.v3 else -1
        return values[0] if self.v3 and len(values) == 1 else listed(values)

    def _one(self, v):
        if isinstance(v, (Item, Image)):
            return v.id
        if isinstance(v, Color):
            some = [int(round(x * 255)) for x in v[:3]]
            return listed(some)
        if isinstance(v, Flag):
            return bool(v) if self.v3 else int(v)
        return -1 if v is None else v

    def _use_v3(self):
        self.v3 = True
        self.globals.vars.update({Symbol("TRUE"): True, Symbol("FALSE"): False})
        return True

    def _abort(self, *args):
        raise Mistake(" ".join(shown(a) for a in args) or "The script stopped.")

    def _register(self, name, label="", about="", author="", _copyright="", _date="", types="", *rest):
        self._take(str(name), label, about, author, rest, None, str(types))
        return True

    def _register_filter(self, name, label="", about="", author="", _copyright="", _date="", types="", _arity=0, *rest):
        self._take(str(name), label, about, author, rest, "filter", str(types))
        return True

    def _register_procedure(self, name, label="", about="", author="", _copyright="", _date="", *rest):
        self._take(str(name), label, about, author, rest, "procedure", "")
        return True

    def _menu(self, name, path):
        self.menus[str(name)] = str(path)
        if str(name) in self.scripts:
            self.scripts[str(name)].menu = menu_of(path)
        return True

    def _take(self, name, label, about, author, rest, way, types) -> None:
        label = str(label)
        path, _, title = label.rpartition("/") if label.startswith("<") else ("", "", label)
        made, asked, taken = Script(name, label_of(title or name), menu_of(path), re.sub(r"\s+", " ", str(about)).strip(), str(author).strip()), [], set()
        for at in range(0, len(rest) - 2, 3):
            kind, text, default = rest[at:at + 3]
            kind = _KINDS[kind] if isinstance(kind, int) and not isinstance(kind, bool) and 0 <= kind < len(_KINDS) else str(kind)
            setting = self._setting(kind, label_of(text), default, taken)
            asked.append((kind, setting))
        given = [kind for kind, setting in asked if setting is None]
        made.needs_image = way == "filter" or "SF-IMAGE" in given or "SF-DRAWABLE" in given or bool(types.strip())
        made.settings = [setting for _kind, setting in asked if setting is not None]

        def run(gimp, image, layer, values):
            args = []
            if way == "filter":
                args += [image.id, [layer.id]]
            for kind, setting in asked:
                if setting is None:
                    args.append({"SF-IMAGE": image.id if image else -1, "SF-DISPLAY": 1}.get(kind, layer.id if layer else -1))
                else:
                    args.append(self._value(kind, setting, values.get(setting.key, setting.default)))
            what = self.globals.vars.get(Symbol(name))
            if what is None:
                raise ScriptError(f"The file says it has “{name}”, but it doesn’t define it.")
            if isinstance(what, Lambda) and what.rest is None and len(what.names) > len(args) and image is not None and "SF-IMAGE" not in given:
                args = [image.id, layer.id if layer else -1, *args]
            return self.call(what, *args)
        made.run = run
        self.scripts[name] = made

    def _setting(self, kind: str, label: str, default, taken: set) -> Optional[Setting]:
        if kind in ("SF-IMAGE", "SF-DRAWABLE", "SF-DISPLAY") or kind in ("SF-LAYER", "SF-CHANNEL", "SF-VECTORS") and default is None:
            return None
        key = key_of(label, taken)
        plain = [*default] if isinstance(default, Pair) else None

        def number(v, other=0.0):
            try:
                return float(v)
            except (TypeError, ValueError):
                return other
        if kind == "SF-ADJUSTMENT" and plain:
            start, low, high = (number(v) for v in (plain + [0, 0, 100])[:3])
            digits = int(number(plain[5])) if len(plain) > 5 else 0 if all(number(v).is_integer() for v in plain[:5]) else 2
            whole = digits <= 0 and start.is_integer()
            return Setting(key, label, "int" if whole else "float", int(start) if whole else start, low, high)
        if kind in ("SF-VALUE", "SF-ADJUSTMENT"):
            value = default if not isinstance(default, str) else _number(default)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                return Setting(key, label, "text", written(default) if not isinstance(default, str) else default)
            far = max(1000.0, abs(value) * 10)
            return Setting(key, label, "int" if isinstance(value, int) else "float", value, -far if value < 0 else 0, far)
        if kind == "SF-TOGGLE":
            return Setting(key, label, "bool", default is True or default not in (0, False, "FALSE") and not isinstance(default, str) or default == "TRUE")
        if kind == "SF-COLOR":
            try:
                color = Gimp.color(self._in(default))
            except ScriptError:
                color = (0, 0, 0, 1)
            return Setting(key, label, "color", "#%02x%02x%02x" % tuple(round(v * 255) for v in color[:3]))
        if kind == "SF-OPTION":
            names = [shown(v) for v in (plain or [])]
            return Setting(key, label, "choice", 0, choices=tuple(enumerate(names)) or ((0, "-"),))
        if kind == "SF-ENUM" and plain and len(plain) > 1:
            group = gimp_names.ENUMS.get(str(plain[0]).removeprefix("Gimp"), ("", {}))[1]
            choices = tuple((number_, name.replace("-", " ").capitalize()) for name, number_ in group.items())
            start = group.get(str(plain[1]).upper().replace("_", "-"), choices[0][0] if choices else 0)
            return Setting(key, label, "choice", start, choices=choices or ((0, "-"),))
        if kind == "SF-BRUSH" and plain:
            default = plain[0]
        named = {"SF-STRING": "text", "SF-TEXT": "lines", "SF-FONT": "font", "SF-PATTERN": "pattern", "SF-BRUSH": "brush", "SF-GRADIENT": "gradient", "SF-PALETTE": "palette", "SF-FILENAME": "file",
                 "SF-DIRNAME": "folder", "SF-LAYER": "layer", "SF-CHANNEL": "channel", "SF-VECTORS": "path"}.get(kind, "text")
        return Setting(key, label, named, default if isinstance(default, str) else "" if not isinstance(default, (int, float)) else default)

    def _value(self, kind: str, setting: Setting, value):
        if kind == "SF-TOGGLE":
            return bool(value) if self.v3 else int(bool(value))
        if kind == "SF-COLOR":
            return self._one(Gimp.color(value)) if not isinstance(value, Color) else self._one(value)
        if kind == "SF-BRUSH" and not self.newer:
            return listed([str(value), 1.0, 20, 0])
        if kind == "SF-VALUE" and setting.kind == "text":
            return self.eval(_first(value))
        if isinstance(value, (Item, Image)):
            return value.id
        return -1 if value is None else value


def _number(text: str):
    from core.skin_maker.scripts.scheme import number
    found = number(text.strip())
    return text if found is None else found


def _first(text):
    from core.skin_maker.scripts.scheme import read
    found = read(str(text))
    return found[0][0] if found else False


def scripts_of(path: str) -> list:
    return list(ScriptFu(path).scripts.values())


def start(path: str, name: str, run: Run) -> None:
    gimp = gimp_for(run, os.path.dirname(path))
    file = ScriptFu(path, gimp)
    try:
        script = file.scripts.get(name)
        if script is None:
            raise ScriptError(f"There is no “{name}” in the file (any more).")
        script.run(gimp, run.image, run.drawable, run.values)
    except Mistake as e:
        raise ScriptError(f"{e} (line {e.at})" if getattr(e, "at", 0) else str(e)) from e
