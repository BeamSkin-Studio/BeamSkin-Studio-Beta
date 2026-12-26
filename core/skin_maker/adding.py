from __future__ import annotations

import os
import re
import zipfile
from dataclasses import dataclass, field
from typing import Callable

from core.skin_maker import presets

_FOREIGN = {".dll", ".8bf", ".scm", ".8bi", ".8be", ".8ba", ".8li", ".8bs", ".8by", ".8bp", ".8bc", ".8b8", ".8bm", ".8bx"}
_SCRIPTS = {".jsx", ".jsxbin", ".atn", ".ccx", ".zxp", ".mxi", ".jsxinc", ".psjs"}
_PACKED = {".rar", ".7z", ".tar", ".gz", ".xz", ".bz2"}
_SINGLE = {".gbr", ".gih", ".vbr", ".ggr", ".acv", ".alv", ".cube"}
ENDINGS = {".json", ".py", ".cs", ".zip", *_FOREIGN, *_SCRIPTS, *_PACKED, *presets.ENDINGS}
USED = ENDINGS - _FOREIGN - _SCRIPTS - _PACKED
_MOST_FILES, _MOST_BYTES = 20000, 2 << 30


@dataclass
class Sorted:
    own: list = field(default_factory=list)
    presets: list = field(default_factory=list)
    cannot: list = field(default_factory=list)
    empty: list = field(default_factory=list)


def wanted(path: str) -> bool:
    return os.path.isdir(path) or os.path.splitext(path)[1].lower() in ENDINGS


def sort_out(paths: list, room: str, cancelled: Callable = lambda: False) -> Sorted:
    out = Sorted()
    for i, path in enumerate(paths):
        path, name = os.path.abspath(path), os.path.basename(os.path.normpath(path))
        if cancelled():
            break
        if os.path.isdir(path):
            _folder(path, name, out)
        elif path.lower().endswith(".zip"):
            place = os.path.join(room, str(i))
            try:
                _unzip(path, place)
            except (zipfile.BadZipFile, OSError, ValueError, RuntimeError, NotImplementedError):
                out.cannot.append((name, "damaged"))
                continue
            inside = [n for n in os.listdir(place) if n != "__MACOSX"]
            stem = os.path.splitext(name)[0]
            deeper = len(inside) == 1 and os.path.isdir(os.path.join(place, inside[0]))
            _folder(os.path.join(place, inside[0]) if deeper else place, inside[0] if deeper else stem, out)
        else:
            _file(path, name, out)
    return out


def _unzip(path: str, place: str) -> None:
    with zipfile.ZipFile(path) as z:
        parts = z.infolist()
        if len(parts) > _MOST_FILES or sum(p.file_size for p in parts) > _MOST_BYTES:
            raise ValueError("too much in it")
        os.makedirs(place)
        z.extractall(place)


def _said_no(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    return "foreign" if ext in _FOREIGN or ext == ".py" and _is_gimp(path) else "scripts" if ext in _SCRIPTS else "packed" if ext in _PACKED else ""


def _is_gimp(path: str) -> bool:
    with open(path, "rb") as f:
        text = f.read(4 << 20).decode("utf-8", "replace")
    return bool(re.search(r"""require_version\s*\(\s*['"]Gimp['"]|\bfrom\s+gimpfu\b|\bimport\s+gimp\b""", text))


def _file(path: str, name: str, out: Sorted) -> None:
    stem, ext = os.path.splitext(name)
    ext = ext.lower()
    if ext in presets.ENDINGS:
        out.presets.append((path, "" if ext in _SINGLE else stem))
        return
    why = _said_no(path)
    if why:
        out.cannot.append((name, why))
    elif stem.lower() == "plugin" and ext in (".json", ".py"):
        out.own.append(os.path.dirname(path))
    elif ext in (".json", ".py", ".cs"):
        out.own.append(path)
    else:
        out.cannot.append((name, "unknown"))


def _folder(root: str, name: str, out: Sorted) -> None:
    before = len(out.own) + len(out.presets)
    seen, no = 0, []
    for place, folders, files in os.walk(root):
        folders[:] = sorted(d for d in folders if d[0] not in "._" and d != "node_modules")
        here = os.path.basename(place) if place != root else name
        seen += len(files)
        if seen > _MOST_FILES:
            break
        if {f.lower() for f in files} & {"plugin.json", "plugin.py"}:
            out.own.append(place)
            folders[:] = []
            continue
        for f in sorted(files, key=str.casefold):
            path, ext = os.path.join(place, f), os.path.splitext(f)[1].lower()
            if ext == ".txt":
                continue
            if ext in presets.ENDINGS:
                out.presets.append((path, here if ext in _SINGLE or ext == ".pat" and _of_gimp(path) else os.path.splitext(f)[0]))
            elif ext == ".cs":
                _file(path, f, out)
            elif _said_no(path):
                no.append((f, _said_no(path)))
    if len(out.own) + len(out.presets) == before:
        if no:
            out.cannot += no[:3]
        else:
            out.empty.append(name)


def _of_gimp(path: str) -> bool:
    with open(path, "rb") as f:
        return f.read(24)[20:] == b"GPAT"


def take_presets(found: Sorted, loose: str, progress: Callable = lambda done: None, cancelled: Callable = lambda: False) -> tuple:
    sets, failed, counts = {}, [], {}
    for i, (path, name) in enumerate(found.presets):
        if cancelled():
            break
        try:
            read = presets.read(path)
            sets.setdefault((read.kind, name or loose), []).append(read)
        except (ValueError, OSError, MemoryError) as e:
            print(f"[WARNING] skin_maker: preset {os.path.basename(path)!a}: {type(e).__name__}: {e}")
            failed.append((os.path.basename(path), "damaged"))
        progress(0.7 * (i + 1) / len(found.presets))
    for i, ((kind, name), all_) in enumerate(sets.items()):
        presets.keep(all_, name)
        counts[kind] = counts.get(kind, 0) + sum(len(one.items) for one in all_)
        progress(0.7 + 0.3 * (i + 1) / len(sets))
    return counts, failed
