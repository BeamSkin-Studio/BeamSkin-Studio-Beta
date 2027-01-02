from __future__ import annotations

import json
import math
import os
import re
import shutil
import sys
import threading
import time
from typing import Callable, Optional

from PySide6.QtCore import QByteArray, QObject, Signal, Slot
from PySide6.QtQml import QJSEngine, QJSValue

from core.skin_maker.scripts import ps_dom as dom
from core.skin_maker.scripts import ps_extra, ps_filters, ps_smart, ps_uxp
from core.skin_maker.scripts.common import Run, Script, own_folder
from core.skin_maker.scripts.gimp import Gimp, Missing
from core.skin_maker.scripts.ps_commands import Studio
from core.skin_maker.scripts.ps_looks import plain_of, value_of
from core.skin_maker.scripts.raster import ScriptError, Stopped

_HERE = os.path.dirname(os.path.abspath(__file__))
_MODERN = re.compile(r"""require\s*\(\s*["'](?:photoshop|uxp)["']\s*\)|\bfrom\s+["']photoshop["']""")


def read_text(path: str) -> str:
    with open(path, "rb") as f:
        data = f.read(64 << 20)
    for form in ("utf-16",) if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(form).replace("\r\n", "\n").replace("\r", "\n").replace("\ufeff", "")
        except UnicodeDecodeError:
            continue
    return ""


class Text:

    def __init__(self, path: str, text: Optional[str] = None):
        self.folder, self.places = os.path.dirname(os.path.abspath(path)), []
        self.stays = False
        self.text = "\n".join(self._lines(path, text=text))
        if "@JSXBIN@" in self.text:
            raise ScriptError("This script is only there in Photoshop’s compiled form (JSXBIN), which can’t be read here.")
        self.text = re.sub(r"\bfor\s+each\s*\(\s*((?:var|let|const)\s+)?([A-Za-z_$][\w$]*)\s+in\s+", lambda m: f"for ({m[1] or ''}{m[2]} of __values_(", self.text)
        if "__values_(" in self.text:
            self.text = _closed(self.text)

    def _lines(self, path: str, deep: int = 0, text: Optional[str] = None) -> list:
        out, folders = [], [os.path.dirname(os.path.abspath(path))]
        for number, line in enumerate((read_text(path) if text is None else text).split("\n"), 1):
            match = re.match(r"""\s*(?:#|//\s*@)\s*(include|includepath|target|targetengine|engine|script|strict|show|hide)\b\s*(.*)$""", line)
            if match and match[1] in ("targetengine", "engine") and "main" not in match[2]:
                self.stays = True
            if match and match[1] == "includepath":
                folders += [dom._native(one) if os.path.isabs(dom._native(one)) else os.path.join(folders[0], one) for one in re.split(r"[;]", match[2].strip().strip("\"';"))]
            if match and match[1] == "include" and deep < 20:
                name = dom._native(match[2].strip().rstrip(";").strip().strip("\"'"))
                found = next((one for one in (name if os.path.isabs(name) else os.path.join(folder, name) for folder in [*folders, self.folder]) if os.path.isfile(one)), None)
                if found is None:
                    raise ScriptError(f"The script needs the file “{os.path.basename(name)}”, which isn’t beside it.")
                if not any(os.path.normcase(os.path.abspath(found)).startswith(os.path.normcase(os.path.abspath(one)) + os.sep) for one in (self.folder, own_folder())):
                    raise ScriptError(f"The script needs “{os.path.basename(name)}”, which is outside of its own folder. Put both files into one folder and add that.")
                out += self._lines(found, deep + 1)
                continue
            out.append("" if match or not number - 1 and line.startswith("#!") else line)
            if deep or True:
                self.places.append((os.path.basename(path), number))
        return out

    def place(self, line: int) -> str:
        name, number = self.places[line - 1] if 0 < line <= len(self.places) else ("", line)
        return f"Line {number}" + (f" of “{name}”" if name and len({one for one, _n in self.places}) > 1 else "")


def _closed(text: str) -> str:
    out, at = [], 0
    while (found := text.find("__values_(", at)) >= 0:
        out.append(text[at:found] + "__values(")
        i, depth, quote = found + 10, 1, ""
        while i < len(text) and depth:
            c = text[i]
            if quote:
                i += c == "\\"
                quote = "" if c == quote else quote
            elif c in "\"'":
                quote = c
            else:
                depth += (c in "([{") - (c in ")]}")
            i += 1
        out.append(text[found + 10:i - 1] + "))")
        at = i
    return "".join(out) + text[at:]


def _label(text: str) -> str:
    text = re.sub(r"<[^>]+>|\s+", " ", text).strip()
    return text.split("=", 1)[1].strip() if text.startswith("$$$/") and "=" in text else text


def scripts_of(path: str) -> list:
    text = read_text(path)
    stem = os.path.splitext(os.path.basename(path))[0]
    if "@JSXBIN@" in text[:4000]:
        raise ScriptError("This script is only there in Photoshop’s compiled form (JSXBIN), which can’t be read here.")
    head = text[:20000]
    name, about = re.search(r"<name>(.*?)</name>", head, re.S), re.search(r"<about>(.*?)</about>", head, re.S)
    title = _label(name[1]) if name and len(name[1]) < 200 else ""
    about = _label(about[1].replace("^r", " ")) if about else ""
    return [Script(stem, title or stem.replace("_", " "), "", about=about[:1000], needs_image=False)]


def _json(v) -> str:
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


class Starter(QObject):
    go = Signal()

    def __init__(self, engine: QJSEngine):
        super().__init__()
        QJSEngine.setObjectOwnership(self, QJSEngine.ObjectOwnership.CppOwnership)
        self.way = engine.evaluate("""(function (from) {
            var job, answer;
            from.go.connect(function () { try { answer = {v: job()}; } catch (e) { answer = {x: e}; } });
            return {job: function (work, a, b) { answer = undefined; job = function () { return work(a, b); }; }, answer: function () { return answer; }};
        })""").call([engine.newQObject(self)])

    def __call__(self, work: QJSValue, *given) -> QJSValue:
        self.way.property("job").call([work, *given])
        self.go.emit()
        return self.way.property("answer").call()


class Bridge(QObject):

    def __init__(self, app: dom.App, text: Optional[Text], path: str, run: Run):
        super().__init__()
        self.app, self.text, self.path, self.run = app, text, path, run
        self.things, self.numbers = [app], {id(app): 0}
        self.engine: Optional[QJSEngine] = None
        self.stopped: Optional[BaseException] = None
        self.windows_: dict = {}
        self.bytes = b""
        self.printed: list = []
        self.heard: Optional[Callable] = None
        self.rewriter = None

    def out(self, v):
        if v is None or isinstance(v, (bool, int)) and not isinstance(v, dom.Length):
            return v
        if isinstance(v, dom.Length):
            return {"$u": [float(v), v.unit]}
        if isinstance(v, float):
            return float(v) if math.isfinite(v) else None
        if isinstance(v, dom.Const):
            return {"$e": [v.kind, str(v)]}
        if isinstance(v, str):
            return str(v)
        if isinstance(v, dom.Thing):
            number = self.numbers.get(id(v))
            if number is None or self.things[number] is not v:
                number = self.numbers[id(v)] = len(self.things)
                self.things.append(v)
            return {"$h": number, "$t": v.typename}
        if isinstance(v, dict):
            return v if "$date" in v else {"$d": {k: self.out(one) for k, one in v.items()}}
        if isinstance(v, (list, tuple)):
            return [self.out(one) for one in v]
        return v.item() if hasattr(v, "item") else str(v)

    def back(self, v):
        if isinstance(v, list):
            return [self.back(one) for one in v]
        if not isinstance(v, dict):
            return v
        if "$h" in v:
            return self.things[v["$h"]]
        if "$u" in v:
            return dom.Length(float(v["$u"][0] or 0), str(v["$u"][1]))
        if "$e" in v:
            return dom.Const(*v["$e"])
        if "$date" in v:
            return v["$date"]
        return {k: self.back(one) for k, one in v.get("$d", v).items()}

    def _safely(self, work: Callable) -> str:
        try:
            return _json(self.out(work()))
        except Stopped as e:
            self._stop(e)
            return '{"$x":"Cancelled.","number":8007}'
        except Missing as e:
            self.app._missing.append(str(e))
            return _json({"$x": str(e), "number": 8800})
        except ScriptError as e:
            return _json({"$x": str(e), "number": getattr(e, "number", 8800)})
        except MemoryError as e:
            self._stop(e)
            return '{"$x":"Not enough memory.","number":8800}'
        except Exception as e:
            return _json({"$x": f"{type(e).__name__}: {e}", "number": 8800})

    def _stop(self, error: BaseException) -> None:
        self.stopped = error
        self.engine.setInterrupted(True)

    @Slot(int, result=str)
    def methods(self, h: int) -> str:
        kind = type(self.things[h])
        return _json([name for name in dir(kind) if name[0] != "_" and callable(getattr(kind, name)) and not isinstance(getattr(kind, name), type)])

    @staticmethod
    def _known(one, key: str) -> bool:
        return key[:1] != "_" and (isinstance(getattr(type(one), key, None), property) or key in vars(one))

    @Slot(int, str, result=bool)
    def has(self, h: int, key: str) -> bool:
        one = self.things[h]
        if key.isdigit() and isinstance(one, dom.Collection):
            return int(key) < one.length
        return self._known(one, key) or key[:1] != "_" and callable(getattr(type(one), key, None))

    @Slot(int, str, result=str)
    def get(self, h: int, key: str) -> str:
        one = self.things[h]

        def work():
            if self._known(one, key):
                return getattr(one, key)
            if isinstance(one, dom.Collection):
                if key.isdigit():
                    items = one._items()
                    return items[int(key)] if int(key) < len(items) else None
                found = one._named(key)
                if found is not None:
                    return found
            return one._more.get(key)
        return self._safely(work)

    @Slot(int, str, str, result=str)
    def set(self, h: int, key: str, text: str) -> str:
        one = self.things[h]

        def work():
            value = self.back(json.loads(text))
            found = getattr(type(one), key, None) if key[:1] != "_" else None
            if isinstance(found, property):
                if found.fset is None:
                    raise dom.PsError(f"“{key}” can only be read.", 1240)
                setattr(one, key, value)
            elif key[:1] != "_" and key in vars(one):
                setattr(one, key, value)
            else:
                one._more[key] = value
        return self._safely(work)

    @Slot(int, str, str, result=str)
    def call(self, h: int, key: str, text: str) -> str:
        one = self.things[h]

        def work():
            fn = getattr(one, key) if key[:1] != "_" else None
            args = [self.back(v) for v in json.loads(text)]
            code = getattr(fn, "__code__", None)
            if code is not None and not code.co_flags & 4:
                args = args[:code.co_argcount - 1]
                needed = code.co_argcount - 1 - len(fn.__defaults__ or ())
                while len(args) > needed and args[-1] is None:
                    args.pop()
                if len(args) < needed:
                    raise dom.PsError(f"“{key}” needs {needed} values, and the script gives {len(args)}.", 1220)
                args = [fn.__defaults__[i - needed] if v is None and i >= needed else v for i, v in enumerate(args)]
            return fn(*args)
        return self._safely(work)

    @Slot(str, str, result=str)
    def make(self, name: str, text: str) -> str:
        def work():
            args = [self.back(v) for v in json.loads(text)]
            if name in ("File", "Folder"):
                return getattr(self.app, name)(*args[:1])
            if name in ("RGBColor", "HSBColor", "CMYKColor", "LabColor", "GrayColor"):
                return dom.SolidColor(self.app)._part(getattr(dom, name))
            return getattr(dom, name)(self.app)
        return self._safely(work)

    @Slot(str, str, result=str)
    def ask(self, name: str, text: str) -> str:
        return self._safely(lambda: getattr(self, f"_ask_{name}")(*(self.back(v) for v in json.loads(text))))

    def _ask_together(self, name):
        studio = self.app._studio
        if studio.remembers and studio.outer and studio.doc is not None:
            studio.history().before(str(name or "Script"))
            studio.outer = False
            return True
        return False

    def _ask_apart(self):
        self.app._studio.outer = True

    def _ask_message(self, text, title="", sign=False):
        self.run.ask("message", text=text, **({"title": title} if title else {}), **({"sign": "warning"} if sign else {}))

    def _ask_confirm(self, text, title=""):
        return bool(self.run.ask("confirm", text=text, **({"title": title} if title else {})))

    def _ask_prompt(self, text, value="", title=""):
        return self.run.ask("prompt", text=text, value=value, **({"title": title} if title else {}))

    def _ask_getenv(self, name):
        return {"TEMP": self.app._temp_folder, "TMP": self.app._temp_folder, "OS": lambda: "Windows_NT" if sys.platform == "win32" else None}.get(str(name).upper(), lambda: None)()

    def _ask_script(self):
        return self.app.File(self.path).fullName

    def _ask_os(self):
        return "Windows/64 10.0" if sys.platform == "win32" else "Linux/64"

    def _ask_special(self, name):
        return self.app._special(name)

    def _ask_read(self, file):
        return read_text(self.app._may(self.app._path(file)))

    def _ask_module(self, name):
        path = os.path.normpath(os.path.join(os.path.dirname(self.path), name))
        path = next((one for one in (path, path + ".js", path + ".json", os.path.join(path, "index.js")) if os.path.isfile(one)), path)
        if not os.path.isfile(path):
            raise ScriptError(f"The script needs the file “{os.path.basename(path)}”, which isn’t beside it.")
        text = read_text(self.app._studio.g.may(path))
        return f"module.exports = {text};" if path.endswith(".json") else text

    def _ask_color(self, color):
        number = int(color or 0)
        found = self.run.ask("color", value="#%06x" % (number & 0xFFFFFF))
        return int(found[1:], 16) if found else -1

    def _ask_folder(self, text, start=""):
        return self.app._pick_folder(text, start)

    def _ask_file(self, text, kinds="", many=False):
        return self.app._pick(text, kinds, many)

    def _ask_save(self, text, kinds=""):
        return self.app._pick_new(text, kinds)

    def _ask_bytes(self, text):
        import zlib
        data = str(text).encode("latin-1", "ignore")
        if data[:8] != b"\x89PNG\r\n\x1a\n" and data[:2] not in (b"\xff\xd8", b"BM"):
            return None
        path = os.path.join(self.app._temp_folder(), f"picture_{zlib.crc32(data):08x}.png")
        with open(path, "wb") as f:
            f.write(data)
        return path

    def _ask_play(self, text):
        out = []
        for one in json.loads(text):
            name = str(one.get("_obj", ""))
            d = value_of(one)
            d.pop("_", None)
            try:
                out.append(plain_of(self._command(name, d, one)))
            except ScriptError as e:
                if isinstance(e, Missing):
                    self.app._missing.append(str(e))
                out.append({"_obj": "error", "message": str(e), "result": -25922})
        return out

    def _command(self, name: str, d: dict, one: dict) -> dict:
        from core.skin_maker.scripts.codes import word_of
        from core.skin_maker.scripts.ps_commands import Ref
        from core.skin_maker.scripts.ps_looks import looks_of
        if word_of(name) == "get":
            return looks_of(self.app, d.get("target") or Ref())
        if name == "multiGet":
            return self._many(one)
        found = self.app._studio.play(name, d)
        return {"_": name, **found} if isinstance(found, dict) else {"_": name}

    def _many(self, one: dict) -> dict:
        from core.skin_maker.scripts.ps_looks import looks_of
        names = [str(x) for x in (one.get("extendedReference") or [[]])[0]]
        target = one.get("_target") or []
        target = target if isinstance(target, list) else [target]
        found = {}
        image = self.app._studio.image()
        if target and target[0].get("_ref") == "layer":
            found = looks_of(self.app, value_of(target))
            return {"_": "get", **{k: v for k, v in found.items() if k in names}}
        rows = [looks_of(self.app, value_of([{"_ref": "layer", "_id": x.id}])) for x in reversed(image.layers())]
        return {"_": "get", "list": [{"_": "layer", **{k: v for k, v in row.items() if k in names}} for row in rows]}

    def _ask_layertree(self, _options=None):
        def rows(items):
            return [{"name": one.name, "layerID": one.id, "visible": bool(one.visible), **({"layers": rows(one.children)} if hasattr(one, "children") else {})} for one in items]
        return rows(self.app._studio.image().root)

    def _ask_saveas(self, doc, kind, path, options=None, copy=False):
        names = {"psd": "PhotoshopSaveOptions", "psb": "PhotoshopSaveOptions", "png": "PNGSaveOptions", "jpg": "JPEGSaveOptions", "gif": "GIFSaveOptions", "bmp": "BMPSaveOptions", "tif": "TiffSaveOptions", "tga": "TargaSaveOptions"}
        doc.saveAs(path, {"typename": names.get(kind, ""), **(options if isinstance(options, dict) else {})}, copy)

    def _ask_csxs(self, kind, data=""):
        if self.heard is not None:
            self.heard(str(kind), data)

    def _entry(self, path: str) -> dict:
        path = os.path.normpath(path)
        return {"name": os.path.basename(path) or path, "nativePath": path, "isFile": not os.path.isdir(path), "isFolder": os.path.isdir(path)}

    def _ask_exists(self, path):
        return os.path.exists(path)

    def _ask_readText(self, path):
        return read_text(self.app._may(path))

    def _ask_writeText(self, path, text, more=False):
        with open(self.app._may(path), "a" if more else "w", encoding="utf-8", newline="") as f:
            f.write(text)

    def _ask_entries(self, path):
        return [self._entry(os.path.join(path, name)) for name in sorted(os.listdir(path), key=str.casefold)]

    def _ask_entry(self, folder, name, make):
        path = os.path.join(folder, name) if name else folder
        if make == "folder":
            os.makedirs(self.app._may(path), exist_ok=True)
        elif make:
            path = self.app._may(path)
            if os.path.exists(path) and make == "file":
                raise ScriptError(f"There is already a file “{os.path.basename(path)}”.")
            open(path, "wb").close()
        elif not os.path.exists(path):
            raise ScriptError(f"There is no file “{os.path.basename(path)}”.")
        return self._entry(path)

    def _ask_drop(self, path):
        path = self.app._may(path)
        os.rmdir(path) if os.path.isdir(path) else os.remove(path)

    def _ask_moved(self, path, folder, name):
        shutil.move(self.app._may(path), self.app._may(os.path.join(folder, name)))

    def _ask_copied(self, path, folder, name, over=False):
        to = self.app._may(os.path.join(folder, name))
        if os.path.exists(to) and not over:
            raise ScriptError(f"There is already a file “{name}”.")
        shutil.copyfile(self.app._may(path), to)
        return self._entry(to)

    def _ask_metadata(self, path):
        found = os.stat(path)
        return {"name": os.path.basename(path), "size": found.st_size, "dateModified": {"$date": found.st_mtime * 1000}, "dateCreated": {"$date": found.st_ctime * 1000}, "isFile": os.path.isfile(path), "isFolder": os.path.isdir(path)}

    def _ask_pick(self, kinds, many=False):
        found = self.app._pick("", ":" + ";".join(f"*.{one}" for one in kinds if one != "*") if kinds else None, many)
        return [self._entry(one._where) for one in (found if isinstance(found, list) else [found])] if found else []

    def _ask_pickNew(self, name, kinds):
        found = self.app._pick_new("", ":" + ";".join(f"*.{one}" for one in kinds if one != "*") if kinds else None, name)
        return self._entry(found._where) if found else None

    def _ask_pickFolder(self):
        found = self.app._pick_folder()
        return self._entry(found._where) if found else None

    def _ask_own(self, what):
        return self._entry(self.app._temp_folder() if what == "temp" else os.path.dirname(self.path) if what == "plugin" else self.app._own_folder())

    def _store(self) -> tuple:
        path = os.path.join(self.app._own_folder(), "storage.json")
        try:
            with open(path, encoding="utf-8") as f:
                return path, dict(json.load(f))
        except (OSError, ValueError, TypeError):
            return path, {}

    def _ask_kept(self, key):
        return self._store()[1].get(key)

    def _ask_keep(self, key, value):
        path, found = self._store()
        if not key:
            found = {}
        elif value is None:
            found.pop(key, None)
        else:
            found[key] = value
        with open(path, "w", encoding="utf-8") as f:
            json.dump(found, f)

    @Slot(str, result=QByteArray)
    def readBytes(self, path: str) -> QByteArray:
        try:
            with open(self.app._may(path), "rb") as f:
                return QByteArray(f.read())
        except Stopped as e:
            self._stop(e)
        except (OSError, ScriptError) as e:
            self.engine.throwError(str(e))
        return QByteArray()

    @Slot(str, QByteArray, result=str)
    def writeBytes(self, path: str, data: QByteArray) -> str:
        def work():
            with open(self.app._may(path), "wb") as f:
                f.write(data.data())
        return self._safely(work)

    @Slot(str, str, result=str)
    def pixels(self, kind: str, text: str) -> str:
        def work():
            said, self.bytes = ps_uxp.pixels(self.app, kind, self.back(json.loads(text)))
            return said
        found = json.loads(self._safely(work))
        return _json(found.get("$d", found))

    @Slot(result=QByteArray)
    def taken(self) -> QByteArray:
        found, self.bytes = QByteArray(self.bytes), b""
        return found

    @Slot(str, str, QByteArray, result=str)
    def put(self, kind: str, text: str, data: QByteArray) -> str:
        return self._safely(lambda: ps_uxp.put(self.app, kind, self.back(json.loads(text)), data.data()))

    @Slot(str, result=int)
    def window(self, text: str) -> int:
        number = len(self.windows_) + 1
        try:
            self.windows_[number] = self.run.ask("window", tree=json.loads(text))
        except Stopped as e:
            self._stop(e)
            self.windows_[number] = None
        return number

    @Slot(int, str)
    def change(self, number: int, text: str) -> None:
        if self.windows_.get(number) is not None:
            self.windows_[number].send(json.loads(text))

    @Slot(int, result=str)
    def event(self, number: int) -> str:
        window = self.windows_.get(number)
        if window is None:
            return '{"kind":"close","id":0}'
        try:
            while True:
                self.app._studio.world.look()
                found = window.wait(0.05)
                if found is not None:
                    return _json(found)
        except Stopped as e:
            self._stop(e)
            window.send({"name": "close"})
            return '{"kind":"close","id":0}'

    @Slot(result=bool)
    def stays(self) -> bool:
        return self.text is not None and self.text.stays

    @Slot(int)
    def close(self, number: int) -> None:
        if self.windows_.get(number) is not None:
            self.windows_[number].send({"name": "close"})
            self.windows_[number] = None

    @Slot(result=bool)
    def windows(self) -> bool:
        return sys.platform == "win32"

    @Slot(str)
    def log(self, text: str) -> None:
        self.printed.append(text)

    @Slot(float)
    def sleep(self, ms: float) -> None:
        end = time.monotonic() + min(3600.0, ms / 1000)
        try:
            while (left := end - time.monotonic()) > 0:
                self.app._studio.world.look()
                time.sleep(min(0.05, left))
        except Stopped as e:
            self._stop(e)

    @Slot(str, result=str)
    def prepared(self, text: str) -> str:
        return self.rewritten(text, True)

    def rewritten(self, text: str, modern: bool) -> str:
        if self.rewriter is None:
            own = QJSEngine()
            own.evaluate("var exports = {}, module = {exports: exports};")
            own.evaluate(_file("acorn.js").replace("'use strict'", "", 1), "acorn.js")
            work = own.evaluate(_file("rewrite.js"), "rewrite.js").call([own.evaluate("module.exports"), own.globalObject()])
            if work.isError():
                raise RuntimeError(work.toString())
            self.rewriter = own, work, Starter(own)
        found = self.rewriter[2](self.rewriter[1], QJSValue(text), QJSValue(modern))
        if found.hasProperty("x"):
            raise SyntaxFault(found.property("x").toString())
        return found.property("v").toString()


class SyntaxFault(ScriptError):
    pass


def _file(name: str) -> str:
    with open(os.path.join(_HERE, name), encoding="utf-8") as f:
        return f.read()


def studio_for(path: str, run: Run) -> Studio:
    from core.skin_maker.scripts import actions
    from core.skin_maker.scripts.gimp import Color
    g = Gimp(run.world, os.path.dirname(os.path.abspath(path)))
    g.chosen_files |= set(run.files)
    g.progress = run.progress
    g.ctx["foreground"], g.ctx["background"] = (Color(tuple(one)) for one in run.colors)
    g.ctx["brush-size"] = run.brush
    studio = Studio(g, run)
    studio.sets = lambda: actions.every(path)
    return studio


def start(path: str, name: str, run: Run) -> None:
    studio = studio_for(path, run)
    play(studio, path, name)
    _show(studio, run)


def play(studio: Studio, path: str, name: str) -> None:
    text = Text(path)
    modern = path.lower().endswith(".psjs") or bool(_MODERN.search(text.text))
    studio.remembers = studio.remembers or bool(re.search(r"undo|histor|HstS|stepBack|revert|snapshot|SnpS", text.text, re.I))
    machine = Machine(studio, path, name, modern)
    try:
        machine.run(text, modern)
    finally:
        machine.app._end()
    machine.tell()


class Machine:

    def __init__(self, studio: Studio, path: str, name: str, modern: bool = False):
        ps_uxp.install()
        self.studio, self.app = studio, dom.App(studio, os.path.dirname(os.path.abspath(path)), name)
        self.app._modern = modern
        self.bridge = bridge = Bridge(self.app, None, path, studio.run)
        self.engine = engine = bridge.engine = QJSEngine()
        QJSEngine.setObjectOwnership(bridge, QJSEngine.ObjectOwnership.CppOwnership)
        world = engine.evaluate(_file("photoshop.js"), "photoshop.js")
        if world.isError():
            raise RuntimeError(f"photoshop.js:{world.property('lineNumber').toInt()}: {world.toString()}")
        self.inside = inside = world.call([engine.newQObject(bridge), engine.globalObject()])
        if inside.isError():
            raise RuntimeError(f"photoshop.js:{inside.property('lineNumber').toInt()}: {inside.toString()}")
        if modern:
            inside.property("modern").call()
        self.starter = Starter(engine)

    def run(self, text: Text, modern: bool = False) -> QJSValue:
        done, bridge, engine, inside, world = threading.Event(), self.bridge, self.engine, self.inside, self.studio.world
        bridge.text, bridge.stopped = text, None
        engine.setInterrupted(False)

        def watch():
            while not done.wait(0.1):
                if world.cancelled():
                    engine.setInterrupted(True)
                    return
        threading.Thread(target=watch, daemon=True).start()
        try:
            source = _checked(bridge, text, modern)
            if modern:
                source = "(() => {" + source + "\n})()"
            found = _looked(bridge, text, self.starter(inside.property("attempt"), QJSValue(source)))
            if modern:
                _looked(bridge, text, self.starter(inside.property("settled"), found))
            _looked(bridge, text, self.starter(inside.property("end")))
            return found
        finally:
            done.set()
            for window in bridge.windows_.values():
                if window is not None:
                    window.send({"name": "close"})
            bridge.windows_.clear()

    def tell(self) -> None:
        printed = "".join(self.bridge.printed).strip()
        if printed:
            self.studio.run.said.append(printed[:20000])
        self.studio.run.said += dict.fromkeys(self.app._missing)
        self.bridge.printed.clear()
        self.app._missing.clear()


def _show(studio: Studio, run: Run) -> None:
    for studio.doc in [one for one in studio.docs if studio.quick is not None and studio.quick.image is one]:
        ps_extra.quick_mask(studio, False)
    run.shown += [one for one in studio.docs if one not in run.shown and one is not run.image and one not in run.others]


def _checked(bridge: Bridge, text: Text, modern: bool) -> str:
    try:
        return bridge.rewritten(text.text, modern)
    except SyntaxFault as e:
        match = re.search(r"\((\d+):\d+\)", str(e))
        said = re.sub(r"^SyntaxError:\s*|\s*\(\d+:\d+\)", "", str(e))
        raise ScriptError(f"{text.place(int(match[1]))}: {said}." if match else said) from e


def _looked(bridge: Bridge, text: Text, found: QJSValue) -> QJSValue:
    bridge.app._studio.world.look()
    if bridge.stopped is not None:
        raise bridge.stopped
    if not found.hasProperty("x"):
        return found.property("v")
    found = found.property("x")
    said = found.property("message").toString() if found.isError() else found.toString()
    line = 0
    if found.isError():
        line = next((int(n) for n in re.findall(r"@eval code:(\d+)", found.property("stack").toString())), 0)
        if not line and "eval" in found.property("fileName").toString():
            line = found.property("lineNumber").toInt()
    raise ScriptError(f"{text.place(line)}: {said}" if line else said)
