from __future__ import annotations

import ctypes
import hashlib
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from collections import deque
from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QRect

from core.skin_maker import depth, wine
from core.skin_maker.ops import Op
from core.skin_maker.tiles import TILE, Surface, _halve, keys_in, mix, premultiplied, straight, tile_rect
from core.skin_maker.work import run_all

PAINTNET, PHOTOSHOP = "paintnet", "photoshop"
NAMES = {PAINTNET: "Paint.NET", PHOTOSHOP: "Photoshop"}
_WINDOWS = os.name == "nt"
_HIDDEN = 0x08000000 if _WINDOWS else 0
NOT_ALWAYS = ("crashed", "late", "start", "part", "room", "wine")


class HostProblem(Exception):

    def __init__(self, code: str, said: str = ""):
        super().__init__(said or code)
        self.code, self.said = code, said


def _part(name: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "addons", name)


def _home() -> str:
    if _WINDOWS:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
        return os.path.abspath(os.path.join(base, "BeamSkinStudio", "plugin_runtime"))
    return os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "BeamSkinStudio", "plugin_runtime")


def stamp(kind: str) -> list:
    try:
        there = os.stat(_part("PluginHost.dll" if kind == PAINTNET else "addon_host64.exe"))
        return [there.st_mtime_ns, there.st_size]
    except OSError:
        return []


_unpacking = threading.Lock()


def _place(packed: str) -> str:
    return os.path.join(_home(), f"{os.path.getsize(packed):x}")


def ready() -> bool:
    try:
        if not _WINDOWS and not wine.ready():
            return False
        return os.path.isfile(os.path.join(_place(_part("runtime.tar.xz")), "coreclr.dll"))
    except OSError:
        return False


def runtime() -> str:
    packed, home = _part("runtime.tar.xz"), _home()
    try:
        folder = _place(packed)
    except OSError:
        raise HostProblem("part") from None
    with _unpacking:
        if os.path.isfile(os.path.join(folder, "coreclr.dll")):
            return folder
        room = ""
        try:
            os.makedirs(home, exist_ok=True)
            room = tempfile.mkdtemp(prefix="new_", dir=home)
            with tarfile.open(packed) as pack:
                for one in pack:
                    with open(os.path.join(room, os.path.basename(one.name)), "wb") as f:
                        shutil.copyfileobj(pack.extractfile(one), f, 1 << 20)
            os.replace(room, folder)
        except (OSError, EOFError, tarfile.TarError, lzma.LZMAError) as e:
            if room:
                shutil.rmtree(room, ignore_errors=True)
            if os.path.isfile(os.path.join(folder, "coreclr.dll")):
                return folder
            raise HostProblem("room" if getattr(e, "errno", 0) == 28 or getattr(e, "winerror", 0) == 112 else "part", str(e)) from None
        for name in os.listdir(home):
            if os.path.join(home, name) != folder:
                shutil.rmtree(os.path.join(home, name), ignore_errors=True)
        return folder


class _Line:

    def __init__(self, process: subprocess.Popen, reads, writes):
        self.process, self._writes, self.said, self._news = process, writes, deque(), threading.Condition()
        self.over = False
        threading.Thread(target=self._read, args=(reads,), name="skin-maker-addon", daemon=True).start()

    def _read(self, reads) -> None:
        try:
            for line in reads:
                try:
                    found = json.loads(line)
                except ValueError:
                    continue
                with self._news:
                    self.said.append(found)
                    self._news.notify()
        except (OSError, ValueError):
            pass
        with self._news:
            self.over = True
            self._news.notify()

    def send(self, what: dict) -> None:
        try:
            self._writes.write(json.dumps(what) + "\n")
            self._writes.flush()
        except (OSError, ValueError):
            raise HostProblem("crashed") from None

    def take(self) -> Optional[dict]:
        with self._news:
            return self.said.popleft() if self.said else None

    def wait(self, seconds: float) -> dict:
        until = time.monotonic() + seconds
        with self._news:
            while not self.said:
                left = until - time.monotonic()
                if self.over or left <= 0:
                    raise HostProblem("crashed" if self.over else "late")
                self._news.wait(left)
            return self.said.popleft()

    def alive(self) -> bool:
        return not self.over and self.process.poll() is None

    def stop(self) -> None:
        try:
            self.process.kill() if _WINDOWS else wine.stop(self.process)
        except OSError:
            pass


def _started(args: list, **more) -> subprocess.Popen:
    if not _WINDOWS:
        if not wine.prepare():
            raise HostProblem("wine")
        args, more = [wine.find(), *args], {**more, "env": wine.environment(), "start_new_session": True}
    try:
        return subprocess.Popen(args, creationflags=_HIDDEN, stderr=subprocess.DEVNULL, **more)
    except OSError as e:
        raise HostProblem("start", str(e)) from None


def _theirs(path: str) -> str:
    return path if _WINDOWS else wine.theirs(path)


_SELF = os.getpid() if _WINDOWS else 0


class Hosts:

    def __init__(self, folder: str):
        self.folder = folder
        self._lines: dict = {}
        self._lock = threading.Lock()

    def line(self, kind: str) -> _Line:
        with self._lock:
            line = self._lines.get(kind)
            if line is None or not line.alive():
                line = self._lines[kind] = self._open_paintnet()
            return line

    def _open_paintnet(self) -> _Line:
        kept = os.path.abspath(os.path.join(self.folder, "paintnet"))
        os.makedirs(kept, exist_ok=True)
        process = _started([_part("addon_host64.exe"), "effects", _theirs(runtime()), _theirs(_part("PluginHost.dll")), _theirs(kept),
                            "System.Runtime.Serialization.EnableUnsafeBinaryFormatterSerialization=true"],
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        line = _Line(process, process.stdout, process.stdin)
        try:
            line.wait(30 if _WINDOWS else 90)
        except HostProblem:
            line.stop()
            raise HostProblem("start") from None
        return line

    def forget(self, kind: str) -> None:
        with self._lock:
            line = self._lines.pop(kind, None)
        if line is not None:
            line.stop()

    def close(self) -> None:
        for kind in list(self._lines):
            self.forget(kind)

    def look_into(self, kind: str, files: list) -> dict:
        if not files:
            return {}
        ours = {_theirs(path): path for path in files}
        if kind == PHOTOSHOP:
            process = _started([_part("addon_host64.exe"), "photoshop", "list"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
            try:
                told = process.communicate("\n".join(ours) + "\n", timeout=60)[0]
            except subprocess.TimeoutExpired:
                process.kill()
                raise HostProblem("late") from None
            said = [json.loads(line) for line in told.splitlines() if line.startswith("{")]
            return {ours.get(one["file"], one["file"]): one for one in said if "file" in one}
        out: dict = {}
        left = list(files)
        while left:
            line = self.line(kind)
            line.said.clear()
            try:
                line.send({"do": "list", "files": [_theirs(path) for path in left]})
                while True:
                    found = line.wait(60)
                    if "listed" in found:
                        return out
                    if "file" in found:
                        path = ours.get(found["file"], found["file"])
                        out[path] = {**found, "error": "gpu"} if _for_gpu(found) else found
                        left = [f for f in left if f != path]
            except HostProblem as e:
                self.forget(kind)
                out[left[0]] = {"error": e.code}
                left = left[1:]
        return out

    def memory(self, effect: dict) -> str:
        folder = os.path.join(self.folder, "photoshop")
        os.makedirs(folder, exist_ok=True)
        return os.path.join(folder, hashlib.sha1(f"{effect['file']}|{effect['type']}".lower().encode()).hexdigest() + ".bin")

    def run(self, kind: str, effect: dict, exchange: "Exchange", first: tuple, second: tuple, ask: bool, window: tuple = (0, 0, 0, 0),
            values: Optional[dict] = None, brush: float = 20) -> "Job":
        width, height = exchange.width, exchange.height
        at = window[0] + window[2] // 2, window[1] + window[3] // 2
        file, source, result = (_theirs(path) for path in (effect["file"], exchange.source, exchange.result))
        if kind == PHOTOSHOP:
            if effect.get("bits") == 32 and not _WINDOWS and wine.ready() and not wine.runs_32():
                raise HostProblem("wine32")
            told = {"file": file, "entry": effect["type"], "name": effect["name"], "source": source, "result": result, "width": width,
                    "height": height, "first": ",".join(map(str, first)), "second": ",".join(map(str, second)), "ask": int(ask),
                    "at": f"{at[0]},{at[1]}", "process": _SELF, "memory": _theirs(self.memory(effect))}
            if exchange.box is not None:
                told["selection"], told["rect"] = _theirs(exchange.selection), ",".join(map(str, exchange.box))
            process = _started([_part(f"addon_host{effect.get('bits', 64)}.exe"), "photoshop", "run", *(f"{k}={v}" for k, v in told.items())],
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True, encoding="utf-8")
            line = _Line(process, process.stdout, None)
        else:
            line = self.line(kind)
            line.said.clear()
            process = line.process
        _to_front(process)
        if kind == PAINTNET:
            line.send({"do": "run", "file": file, "type": effect["type"], "source": source, "result": result, "width": width,
                       "height": height, "ask": bool(ask), "values": values or None, "first": list(first), "second": list(second), "brush": brush,
                       "process": _SELF, "at": list(at), "window": list(window), "selection": exchange.boxes or [[0, 0, width, height]]})
        return Job(self, kind, line)

    def file(self, do: str, form, window: tuple = (0, 0, 0, 0), **more) -> "Job":
        line = self.line(PAINTNET)
        line.said.clear()
        _to_front(line.process)
        more = {key: _theirs(value) if key in ("path", "folder") else value for key, value in more.items()}
        if "layers" in more:
            more["layers"] = [{**one, "file": _theirs(one["file"])} for one in more["layers"]]
        line.send({"do": do, "file": _theirs(form.file), "type": form.type, "index": form.index, "process": _SELF,
                   "at": [window[0] + window[2] // 2, window[1] + window[3] // 2], **more})
        return Job(self, PAINTNET, line)


def _to_front(process: subprocess.Popen) -> None:
    if _WINDOWS:
        ctypes.windll.user32.AllowSetForegroundWindow(process.pid)


def _for_gpu(found: dict) -> bool:
    return not _WINDOWS and "d3d11.dll" in (found.get("said") or "")


class Job:

    def __init__(self, hosts: Hosts, kind: str, line: _Line):
        self.hosts, self.kind, self._line = hosts, kind, line
        self.ended = False

    def look(self) -> list:
        out = []
        while not self.ended:
            found = self._line.take()
            if found is None:
                if self._line.over and not self._line.said:
                    self.ended = True
                    out.append({"error": "crashed"})
                break
            if _for_gpu(found) or _for_gpu(found.get("trouble") or {}):
                found = {"error": "gpu"}
            out.append(found)
            self.ended = "done" in found or "error" in found
        return out

    def tell(self, **what) -> None:
        if not self.ended:
            self._line.send(what)

    def leave(self) -> None:
        if self.kind == PAINTNET and not self.ended:
            until = time.monotonic() + 0.4
            try:
                self.tell(do="finish", ok=False)
                while not self.ended and time.monotonic() < until:
                    if not self.look():
                        time.sleep(0.003)
            except HostProblem:
                pass
        self.stop()

    def stop(self) -> None:
        if not self.ended:
            self.ended = True
            if self.kind == PHOTOSHOP:
                self._line.stop()
            else:
                self.hosts.forget(self.kind)


class Exchange:

    def __init__(self, width: int, height: int, blue_first: bool):
        self.width, self.height, self._blue_first = width, height, blue_first
        self.folder = tempfile.mkdtemp(prefix="beamskin_plugin_")
        self.source, self.result, self.selection = (os.path.join(self.folder, name) for name in ("source.raw", "result.raw", "selection.raw"))
        self.box: Optional[tuple] = None
        self.boxes: list = []
        self._maps: dict = {}

    def _file(self, path: str, channels: int) -> np.memmap:
        shape = (self.height, self.width, channels) if channels > 1 else (self.height, self.width)
        handle = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0) | getattr(os, "O_SHORT_LIVED", 0))
        with os.fdopen(handle, "r+b") as f:
            f.truncate(self.width * self.height * channels)
            self._maps[path] = made = np.memmap(f, np.uint8, "r+", shape=shape)
        return made

    def write(self, surface: Surface, selection: Optional[Surface], progress: Callable = lambda done: None, cancelled: Callable = lambda: False) -> bool:
        try:
            source, result = self._file(self.source, 4), self._file(self.result, 4)
            mask = self._file(self.selection, 1) if selection is not None else None
        except OSError as e:
            raise HostProblem("room" if e.errno == 28 or getattr(e, "winerror", 0) == 112 else "picture", str(e)) from None

        def one(key):
            place = tile_rect(key).intersected(surface.rect)
            rows, columns = slice(place.top(), place.bottom() + 1), slice(place.left(), place.right() + 1)
            texels = surface.tile(key)
            if texels is not None:
                texels = depth.as_bytes(straight(texels))[:place.height(), :place.width()]
                if self._blue_first:
                    texels = texels[..., [2, 1, 0, 3]]
                source[rows, columns] = texels
                result[rows, columns] = texels
            if mask is not None:
                chosen = selection.tile(key)
                if chosen is not None:
                    mask[rows, columns] = depth.as_bytes(chosen)[:place.height(), :place.width()]
        if run_all(one, keys_in(surface.rect), progress, cancelled) is None:
            return False
        if selection is not None:
            box = selection.bounds()
            self.box = (box.left(), box.top(), box.width(), box.height())
            self.boxes = _rectangles(mask, self.box)
        return True

    def part(self, key: tuple, level: int, old: Optional[np.ndarray] = None, bits: int = 8) -> Optional[np.ndarray]:
        result = self._maps[self.result]
        rough = max(0, level - 2)
        step, side = 1 << rough, TILE << level
        found = np.asarray(result[key[1] * side:(key[1] + 1) * side:step, key[0] * side:(key[0] + 1) * side:step])
        if not found.size:
            return None
        same = None
        if bits > 8 and not level and old is not None:
            before = np.asarray(self._maps[self.source][key[1] * side:(key[1] + 1) * side, key[0] * side:(key[0] + 1) * side])
            same = (before == found).all(-1)
        if self._blue_first:
            found = found[..., [2, 1, 0, 3]]
        texels = premultiplied(np.ascontiguousarray(found) if bits == 8 else depth.as_words(np.ascontiguousarray(found)))
        if same is not None:
            texels[same] = old[:same.shape[0], :same.shape[1]][same]
        full = TILE << (level - rough)
        if texels.shape[:2] != (full, full):
            whole = np.zeros((full, full, 4), texels.dtype)
            whole[:texels.shape[0], :texels.shape[1]] = texels
            texels = whole
        for _ in range(level - rough):
            texels = _halve(texels)
        return np.array(texels, depth.kind(bits), order="C")

    def close(self) -> None:
        self._maps.clear()
        shutil.rmtree(self.folder, ignore_errors=True)
        if os.path.isdir(self.folder):
            threading.Timer(2.0, lambda: shutil.rmtree(self.folder, ignore_errors=True)).start()


def _rectangles(mask: np.ndarray, box: tuple, most: int = 4000) -> list:
    left, top, width, height = box
    out, open_ = [], {}
    for y in range(top, top + height):
        row = np.flatnonzero(np.diff(np.concatenate([[0], (mask[y, left:left + width] > 0).view(np.int8), [0]])))
        runs = {(left + int(a), left + int(b)) for a, b in zip(row[::2], row[1::2])}
        for run in [r for r in open_ if r not in runs]:
            out.append([run[0], open_.pop(run), run[1] - run[0], 0])
            out[-1][3] = y - out[-1][1]
        for run in runs:
            open_.setdefault(run, y)
        if len(out) + len(open_) > most:
            return [list(box)]
    return out + [[a, y, b - a, top + height - y] for (a, b), y in open_.items()]


class MadeOp(Op):
    slow = True

    def __init__(self, exchange: Exchange, source: Surface, selection: Optional[Surface]):
        self.exchange, self.selection = exchange, selection
        self.region = QRect(source.rect if selection is None else selection.bounds())

    def render(self, source, key, level):
        old = source.tile(key, level)
        mask = None
        if self.selection is not None:
            mask = self.selection.tile(key, level)
            if mask is None:
                return old
        new = self.exchange.part(key, level, old, source.bits)
        made = new if mask is None or new is None else mix(old, new, mask)
        return old if old is not None and made is not None and np.array_equal(old, made) else made


def kind_of(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".8bf":
        return PHOTOSHOP
    try:
        if ext == ".cs":
            with open(path, "rb") as f:
                return PAINTNET if _SOURCE.search(f.read(8 << 20)) else ""
        if ext != ".dll" or os.path.getsize(path) > 256 << 20 or OF_THE_PROGRAM.match(os.path.basename(path)):
            return ""
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return ""
    return PAINTNET if data[:2] == b"MZ" and b"BSJB" in data and (b"PaintDotNet." in data or b"\0PaintDotNet\0" in data) else ""


_SOURCE = re.compile(rb"#region\s+UICode|\b(?:void|IDeviceImage)\s+(?:Render|OnRender|OnDraw|OnCreateOutput)\s*\(|\bclass\s+\w+\s*:[^{]*Effect\b")
OF_THE_PROGRAM = re.compile(r"(?i)(paintdotnet|system|microsoft|windowsbase|presentation\w*|computesharp|communitytoolkit|terrafx)\.|(paintdotnet|netstandard|mscorlib)\b")
"""Not plugins: parts of Paint.NET and of .NET, which PluginHost.dll and the runtime have already."""


if sys.platform == "win32":
    ctypes.windll.user32.AllowSetForegroundWindow.argtypes = [ctypes.c_uint32]
