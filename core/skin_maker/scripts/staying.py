from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Callable, Optional

from core.skin_maker.scripts import photoshop, ps_uxp, raster, runner
from core.skin_maker.scripts import ps_dom as dom
from core.skin_maker.scripts.common import Run
from core.skin_maker.scripts.gimp import Color
from core.skin_maker.scripts.raster import ScriptError, World


@dataclass
class Results:
    puts: list = field(default_factory=list)
    new: list = field(default_factory=list)
    closed: list = field(default_factory=list)
    front: object = None
    colors: Optional[tuple] = None

    def __bool__(self) -> bool:
        return bool(self.puts or self.new or self.closed or self.colors)


class Stay:
    def __init__(self, folder: str, name: str, ask: Callable):
        self.cancelled: Callable = lambda: False
        self.world = World(lambda: self.cancelled())
        self.run = Run(self.world, ask=ask)
        self.folder, self.name = folder, name
        self.studio = photoshop.studio_for(os.path.join(folder, "panel"), self.run)
        self.loans: dict = {}
        self.made: dict = {}
        self.changed: set = set()

    def look(self, documents: list, front, colors: tuple, brush: float) -> None:
        s = self.studio
        for document in [d for d in self.loans if d not in documents]:
            image = self.loans.pop(document).image
            s.histories.pop(image.id, None)
            image.gone()
        for document in documents:
            loan, own = self.loans.get(document), self.made.pop(document, None)
            if loan is None:
                loan = runner.Loan.taken_in(self.world, document, own) if own is not None else runner.Loan(self.world, document)
            elif document in self.changed:
                loan = runner.Loan(self.world, document, loan)
            else:
                continue
            self.loans[document] = loan
            s.histories.pop(loan.image.id, None)
            chosen = [loan.items[layer] for layer in reversed(document.chosen()) if layer in loan.items]
            if len(chosen) > 1:
                loan.image.notes["also"] = chosen
        self.changed -= set(documents)
        for document, loan in self.loans.items():
            loan.image.name = getattr(document, "name", "") or loan.image.name
        s.docs = [self.loans[d].image for d in documents]
        s.doc = self.loans[front].image if front in self.loans else None
        loan = self.loans.get(front)
        s.on = "mask" if loan is not None and isinstance(loan.drawable, raster.Mask) and loan.drawable.there else "layer"
        s.quick = None
        self.run.colors, self.run.brush = tuple(tuple(one) for one in colors), brush
        s.g.ctx["foreground"], s.g.ctx["background"] = (Color(one) for one in self.run.colors)
        s.g.ctx["brush-size"] = brush

    def results(self, label: str) -> Results:
        s, out = self.studio, Results()
        if s.quick is not None and s.quick.image in s.docs:
            from core.skin_maker.scripts import ps_extra
            s.doc, doc = s.quick.image, s.doc
            ps_extra.quick_mask(s, False)
            s.doc = doc
        for document, loan in self.loans.items():
            if loan.image not in s.docs:
                out.closed.append(document)
                continue
            put = loan.result(label)
            if put is not None:
                out.puts.append((document, put))
        own = {id(loan.image) for loan in self.loans.values()}
        out.new = [(image, runner.opened(image)) for image in s.docs if id(image) not in own and image.root]
        out.front = s.doc
        now = tuple(tuple(float(v) for v in s.g.ctx[name])[:4] for name in ("foreground", "background"))
        if any(abs(a - b) > 1e-4 for one, other in zip(now, self.run.colors) for a, b in zip(one, other)):
            out.colors = now
        return out

    def front_of(self, results: Results):
        return next((document for document, loan in self.loans.items() if loan.image is results.front), None)

    def told(self) -> list:
        out, self.run.said = [str(one) for one in self.run.said], []
        return out


class _NoEngine:
    @staticmethod
    def setInterrupted(_on):
        pass

    @staticmethod
    def throwError(text):
        raise ScriptError(text)


class Talk(photoshop.Bridge):
    _WISHES = {"methods", "has", "get", "set", "call", "make", "ask", "readBytes", "writeBytes", "pixels", "taken", "put", "windows", "log", "sleep"}
    _BINARY = {"readBytes", "taken"}
    LOOKING = {"methods", "has", "get", "make", "readBytes", "writeBytes", "pixels", "taken", "windows", "log", "sleep"}
    _STILL = {"getByName", "toString", "index", "isEqual", "stringIDToTypeID", "charIDToTypeID", "typeIDToStringID", "typeIDToCharID"}
    _WORKING = {"play", "saveas", "apart", "together"}

    def __init__(self, stay: Stay, path: str, name: str):
        ps_uxp.install()
        app = dom.App(stay.studio, stay.folder, name)
        app._modern = True
        super().__init__(app, None, path, stay.run)
        self.stay, self.engine = stay, _NoEngine()

    def may_change(self, wish: str, given: list) -> bool:
        if wish in self.LOOKING:
            return False
        if wish == "call":
            return given[1] not in self._STILL
        if wish == "ask":
            if given[0] == "play":
                found = json.loads(json.loads(given[1])[0])
                return any(one.get("_obj") not in ("get", "multiGet") for one in found)
            return given[0] in self._WORKING
        return True

    def answer(self, wish: str, given: list, data: bytes = b"") -> bytes:
        if wish not in self._WISHES:
            raise ScriptError(f"The panel asks for “{wish}”, which isn’t there.")
        if wish in self._BINARY:
            if wish == "taken":
                found, self.bytes = self.bytes, b""
                return bytes(found)
            with open(self.app._may(given[0]), "rb") as f:
                return f.read()
        if wish == "writeBytes":
            def work():
                with open(self.app._may(given[0]), "wb") as f:
                    f.write(data)
            return self._safely(work).encode()
        if wish == "put":
            return self._safely(lambda: ps_uxp.put(self.app, given[0], self.back(json.loads(given[1])), data)).encode()
        found = getattr(self, wish)(*given)
        return (found if isinstance(found, str) else json.dumps(found)).encode()

    def over(self) -> None:
        self.app._end()


def module_file(top: str, folder: str, name: str) -> dict:
    from core.skin_maker.scripts.panels import file_of
    top = os.path.realpath(top)
    for beside in ([folder] if name[:1] == "." else [*_up(folder, "node_modules"), ""]):
        main = []
        package = file_of(top, _tidy(os.path.join(beside, name, "package.json")))
        if package:
            try:
                main = ["/" + str(json.loads(photoshop.read_text(package)).get("main") or "index.js")]
            except (ValueError, AttributeError):
                pass
        for ending in ("", ".js", ".cjs", ".json", *main, *(one + ".js" for one in main), "/index.js"):
            path = file_of(top, _tidy(os.path.join(beside, name + ending)))
            if path:
                return {"path": os.path.relpath(path, top).replace("\\", "/"), "text": photoshop.read_text(path)}
    raise ScriptError(f"The module “{name}” isn’t there.")


def _tidy(path: str) -> str:
    return os.path.normpath(path).replace("\\", "/")


def _up(folder: str, name: str) -> list:
    parts = [one for one in folder.split("/") if one]
    return ["/".join([*parts[:n], name]) for n in range(len(parts), -1, -1)]


class Room:

    def __init__(self, stay: Stay, script: str, name: str, heard: Callable):
        self.stay = stay
        self.path = os.path.join(stay.folder, *script.split("/")) if script else os.path.join(stay.folder, "panel.jsx")
        self.machine = photoshop.Machine(stay.studio, self.path, name)
        self.machine.bridge.heard = heard
        self.app = self.machine.app
        if script:
            if not os.path.isfile(self.path):
                raise ScriptError(f"Its file “{os.path.basename(script)}” isn’t there.")
            self.machine.run(photoshop.Text(self.path))

    def run(self, text: str) -> str:
        try:
            found = self.machine.run(photoshop.Text(self.path, text))
        finally:
            self.machine.tell()
        return "undefined" if found.isUndefined() else found.toString()

    def over(self) -> None:
        self.app._end()


class Files:
    ERRORS = {FileNotFoundError: ("ENOENT", 2), FileExistsError: ("EEXIST", 9), IsADirectoryError: ("EISDIR", 3), NotADirectoryError: ("ENOTDIR", 8), PermissionError: ("EACCES", 4)}

    def __init__(self, app: dom.App, folder: str):
        self.app, self.folder = app, folder
        self.app._own_folder()

    def _may(self, path: str) -> str:
        path = re.sub(r"^file:/{2,3}(?=[A-Za-z]:)|^file://", "", str(path))
        if re.match(r"/[A-Za-z]:", path):
            path = path[1:]
        return self.app._may(os.path.normpath(path))

    def do(self, what: str, given: list, data: bytes = b"") -> bytes:
        try:
            if what == "read":
                with open(self._may(given[0]), "rb") as f:
                    return f.read()
            return json.dumps(getattr(self, "_" + what)(data, *given), ensure_ascii=False).encode()
        except OSError as e:
            code, number = next((v for kind, v in self.ERRORS.items() if isinstance(e, kind)), ("EIO", 1))
            return json.dumps({"$code": code, "$number": number, "$x": f"{code}: {os.path.basename(str(given[0])) if given else ''}"}).encode()
        except ScriptError as e:
            return json.dumps({"$code": "EACCES", "$number": 4, "$x": str(e)}).encode()

    def _write(self, data, path, more=False):
        with open(self._may(path), "ab" if more else "wb") as f:
            f.write(data)

    def _list(self, _data, path):
        return sorted(os.listdir(self._may(path)))

    def _stat(self, _data, path):
        found = os.stat(self._may(path))
        return {"size": found.st_size, "mtimeMs": found.st_mtime * 1000, "ctimeMs": found.st_ctime * 1000, "folder": os.path.isdir(self._may(path))}

    def _exists(self, _data, path):
        try:
            return os.path.exists(self._may(path))
        except ScriptError:
            return False

    def _mkdir(self, _data, path, deep=False):
        os.makedirs(self._may(path), exist_ok=True) if deep else os.mkdir(self._may(path))

    def _remove(self, _data, path):
        os.remove(self._may(path))

    def _rmdir(self, _data, path):
        os.rmdir(self._may(path))

    def _rename(self, _data, path, to):
        os.replace(self._may(path), self._may(to))

    def _copy(self, _data, path, to):
        import shutil
        shutil.copyfile(self._may(path), self._may(to))

    def _place(self, _data, name):
        if name in ("extension", "application", "hostApplication"):
            return self.folder.replace("\\", "/")
        if name == "own":
            return self.app._own_folder().replace("\\", "/")
        found = self.app._special({"userData": "userData", "commonFiles": "commonFiles", "myDocuments": "myDocuments", "temp": "temp", "home": "myDocuments"}.get(name, "myDocuments"))
        return str(getattr(found, "_where", found) or "").replace("\\", "/")


__all__ = ["Files", "Results", "Room", "Stay", "Talk", "module_file"]
