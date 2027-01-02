from __future__ import annotations

import os
import re
import struct
from typing import Optional

from core.skin_maker.scripts.codes import word_of
from core.skin_maker.scripts.common import Run, Script
from core.skin_maker.scripts.ps_commands import COMMANDS, Enum, FilePath, Kind, Ref, Step, Studio, Unit, does, run_steps
from core.skin_maker.scripts.raster import ScriptError

_BROKEN = "This file holds no actions of Photoshop, or is damaged."
_read: dict = {}


class _Reader:
    def __init__(self, data: bytes):
        self.data, self.at = data, 0

    def take(self, n: int) -> bytes:
        if n < 0 or self.at + n > len(self.data):
            raise ScriptError(_BROKEN)
        self.at += n
        return self.data[self.at - n:self.at]

    def number(self, form: str):
        return struct.unpack(">" + form, self.take(struct.calcsize(form)))[0]

    def text(self) -> str:
        return self.take(self.number("I") * 2).decode("utf-16-be", "replace").rstrip("\0")

    def plain(self) -> str:
        return self.take(self.number("I")).decode("latin-1").rstrip("\0")

    def key(self) -> str:
        n = self.number("I")
        return word_of(self.take(n or 4).decode("latin-1"))

    def descriptor(self, deep: int = 0) -> dict:
        if deep > 60:
            raise ScriptError(_BROKEN)
        self.text()
        out = {"_": self.key()}
        for _i in range(self.number("I")):
            key = self.key()
            out[key] = self.value(self.take(4), deep + 1)
        return out

    def value(self, kind: bytes, deep: int):
        if kind in (b"Objc", b"GlbO"):
            return self.descriptor(deep)
        if kind == b"VlLs":
            return [self.value(self.take(4), deep) for _i in range(self.number("I"))]
        if kind == b"doub":
            return self.number("d")
        if kind == b"UntF":
            unit = word_of(self.take(4).decode("latin-1"))
            return Unit(self.number("d"), unit)
        if kind == b"TEXT":
            return self.text()
        if kind == b"enum":
            return Enum(self.key(), self.key())
        if kind == b"long":
            return self.number("i")
        if kind == b"comp":
            return self.number("q")
        if kind == b"bool":
            return bool(self.number("B"))
        if kind in (b"type", b"GlbC"):
            self.text()
            return Kind(self.key())
        if kind == b"obj ":
            return self.reference()
        if kind in (b"alis", b"Pth "):
            return FilePath(_path_in(self.take(self.number("I"))))
        if kind == b"tdta":
            return self.take(self.number("I")).decode("latin-1")
        if kind == b"UnFl":
            unit = word_of(self.take(4).decode("latin-1"))
            return [Unit(self.number("d"), unit) for _i in range(self.number("I"))]
        if kind == b"ObAr":
            count = self.number("I")
            self.text()
            out = {"_": self.key(), "count": count}
            for _i in range(self.number("I")):
                key = self.key()
                out[key] = self.value(self.take(4), deep)
            return out
        raise ScriptError(_BROKEN)

    def reference(self) -> Ref:
        out = Ref()
        for _i in range(self.number("I")):
            form = self.take(4)
            self.text()
            thing = self.key()
            if form == b"prop":
                out.append(Step(thing, "property", self.key()))
            elif form == b"Clss":
                out.append(Step(thing, "class"))
            elif form == b"Enmr":
                kind, value = self.key(), self.key()
                out.append(Step(thing, "channel" if kind == "channel" else "ordinal", Enum(kind, value)))
            elif form in (b"rele", b"Idnt", b"indx"):
                out.append(Step(thing, {b"rele": "offset", b"Idnt": "id", b"indx": "index"}[form], self.number("i")))
            elif form == b"name":
                out.append(Step(thing, "name", self.text()))
            else:
                raise ScriptError(_BROKEN)
        return out


def _path_in(data: bytes) -> str:
    at = data.find(b"utxt") if b"utxt" in data[:16] else data.find(b"txtu")
    if at < 0:
        return data.decode("latin-1", "replace").rstrip("\0")
    rest = data[at + 8:]
    for form, size in (("utf-16-le", data[at + 8:at + 12]), ("utf-16-be", data[at + 8:at + 12])):
        count = int.from_bytes(size, "little" if form.endswith("le") else "big")
        if 0 < count * 2 <= len(rest) - 4:
            return rest[4:4 + count * 2].decode(form, "replace").rstrip("\0")
    return rest.decode("latin-1", "replace").rstrip("\0")


def read(data: bytes) -> tuple:
    r = _Reader(data)
    version = r.number("I")
    if version != 16:
        raise ScriptError("These actions are from a very old Photoshop (before 6.0), which can’t be read here." if 0 < version < 16 else _BROKEN)
    name, out = r.text(), []
    r.number("B")
    for _i in range(r.number("I")):
        r.take(6)
        title, steps = r.text(), []
        r.number("B")
        for _j in range(r.number("I")):
            _open, on, asks, _how = r.take(4)
            form = r.take(4)
            event = word_of(r.plain()) if form == b"TEXT" else word_of(r.take(4).decode("latin-1")) if form == b"long" else ""
            shown = r.plain()
            d = r.descriptor() if r.number("i") else {}
            d.pop("_", None)
            event = event.replace(" ", "_")
            if not event:
                raise ScriptError(_BROKEN)
            steps.append((event, d, bool(asks), bool(on), shown))
        out.append((title, steps))
    return name, out


def _sets(path: str) -> tuple:
    when = os.path.getmtime(path)
    kept = _read.get(path)
    if kept is None or kept[0] != when:
        with open(path, "rb") as f:
            kept = _read[path] = when, read(f.read(256 << 20))
    return kept[1]


def every(path: str = "") -> list:
    from core.settings import get_data_dir
    folders, out, seen = [os.path.dirname(os.path.abspath(path))] if path else [], [], set()
    folders.append(os.path.join(get_data_dir(), "skin_maker_plugins", "Photoshop"))
    for folder in folders:
        for root, _dirs, names in os.walk(folder):
            for name in sorted(names, key=str.casefold):
                file = os.path.normcase(os.path.join(root, name))
                if not name.lower().endswith(".atn") or file in seen:
                    continue
                seen.add(file)
                try:
                    group, actions = _sets(os.path.join(root, name))
                except (OSError, ScriptError):
                    continue
                out += [(group, title, _played(steps)) for title, steps in actions]
    return out


def _played(steps: list) -> list:
    return [(event, d, asks) for event, d, asks, on, _shown in steps if on]


def _back(name: str, d: dict) -> bool:
    return word_of(name) in ("undo", "redo", "stepBackward", "stepForward", "revert") or bool(re.search(r"'(historyState|snapshot|history)'", repr(d)))


def missing(steps: list) -> list:
    return list(dict.fromkeys(shown or event for event, _d, _asks, on, shown in steps if on and event not in COMMANDS and word_of(event) not in COMMANDS))


@does("AdobeScriptAutomation_Scripts")
def _script(s: Studio, d: dict):
    from core.settings import get_data_dir
    from core.skin_maker.scripts import photoshop
    name = str(d.get("jsNm") or os.path.splitext(os.path.basename(str(d.get("jsCt") or "")))[0])
    for folder in (s.g.folder, os.path.join(get_data_dir(), "skin_maker_plugins", "Photoshop")):
        for root, _dirs, names in os.walk(folder) if folder else ():
            found = next((one for one in names if os.path.splitext(one)[0].casefold() == name.casefold() and one.lower().endswith((".jsx", ".js", ".psjs"))), None)
            if found:
                photoshop.play(s, os.path.join(root, found), name)
                return
    raise ScriptError(f"The action runs the script “{name}”, which isn’t there. Add its file too.")


def scripts_of(path: str) -> list:
    from core.skin_maker.scripts import ps_extra, ps_filters, ps_smart
    group, actions = _sets(path)
    out, taken = [], set()
    for title, steps in actions:
        name = title
        while name in taken:
            name += " "
        taken.add(name)
        if steps:
            out.append(Script(name, title.strip() or group, group, needs_image=not _opens(steps)))
    return out


def _opens(steps: list) -> bool:
    first = next((one for one in _played(steps) if one[0] not in ("stop", "set", "reset")), None)
    made = first[1].get("new") if first and first[0] == "make" else None
    return bool(first) and (first[0] == "open" or isinstance(made, dict) and made.get("_") == "document")


def start(path: str, name: str, run: Run) -> None:
    from core.skin_maker.scripts.photoshop import _show, studio_for
    _group, actions = _sets(path)
    taken: set = set()
    found: Optional[list] = None
    for title, steps in actions:
        while title in taken:
            title += " "
        taken.add(title)
        if title == name:
            found = steps
    if found is None:
        raise ScriptError(f"The action “{name}” isn’t in its file any more.")
    lost = missing(found)
    if lost:
        raise ScriptError(f"The action uses {' and '.join(', '.join(f'“{one}”' for one in lost[:6]).rsplit(', ', 1))}, which {'isn’t' if len(lost) == 1 else 'aren’t'} available here.")
    studio = studio_for(path, run)
    steps = _played(found)
    studio.remembers = any(_back(name, d) for name, d, _asks in (steps if not any(word_of(one[0]) == "play" for one in steps) else [one for _g, _n, all_ in studio.sets() for one in all_]))
    shown = [one[4] or one[0] for one in found if one[3]]
    try:
        run_steps(studio, _played(found))
    except ScriptError as e:
        at = getattr(e, "at", 0)
        raise type(e)(f"Step {at} ({shown[at - 1]}): {e}") if at and at <= len(shown) else e
    _show(studio, run)
