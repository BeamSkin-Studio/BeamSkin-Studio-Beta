from __future__ import annotations

import os
import platform

from core.model_preview import store

_FILE = "dxcompiler.dll"
_OPTION = "shader_compiler"


class Compiler:

    def __init__(self, path: str):
        info = os.stat(path)
        self.path = path
        self._file = f"{path}|{info.st_size}|{info.st_mtime_ns}"
        note = store.get_option(_OPTION)
        note = note if isinstance(note, dict) and note.get("file") == self._file else {}
        self.works = note.get("works")
        self._card = note.get("card")

    def works_with(self, card: str) -> bool:
        return bool(self.works) and self._card == card

    def remember(self, works: bool, card: str = "") -> None:
        self.works, self._card = works, card
        store.set_option(_OPTION, {"file": self._file, "card": card, "works": works})


def _version(name: str) -> tuple:
    return tuple(int(part) if part.isdigit() else -1 for part in name.split("."))


def _places():
    programs = os.environ.get("ProgramFiles(x86)") or os.environ.get("ProgramFiles")
    for product in ("EdgeWebView", "Edge") if programs else ():
        folder = os.path.join(programs, "Microsoft", product, "Application")
        try:
            versions = [name for name in os.listdir(folder) if name[:1].isdigit()]
        except OSError:
            continue
        for name in sorted(versions, key=_version, reverse=True):
            yield os.path.join(folder, name, _FILE)
    windows = os.environ.get("SystemRoot")
    if windows:
        yield os.path.join(windows, "System32", "Microsoft-Edge-WebView", _FILE)


def find() -> Compiler | None:
    if platform.system() != "Windows":
        return None
    for path in _places():
        try:
            compiler = Compiler(path)
        except OSError:
            continue
        return None if compiler.works is False else compiler
    return None


def load_ahead() -> None:
    compiler = find()
    if compiler is not None and compiler.works:
        import ctypes
        ctypes.WinDLL(compiler.path)
