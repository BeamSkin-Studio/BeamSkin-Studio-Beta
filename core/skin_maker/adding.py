from __future__ import annotations

import os
import re
import shutil
import zipfile
from dataclasses import dataclass, field
from typing import Callable

from core.skin_maker import codelab, hosts, presets
from core.skin_maker.scripts import finding, gimp_program, panels

_ONLY_PHOTOSHOP = {".8bi", ".8be", ".8ba", ".8li", ".8bs", ".8by", ".8bp", ".8bc", ".8b8", ".8bm", ".8bx"}
_CODED = {".jsxbin"}
_PACKED = {".rar", ".7z", ".tar", ".gz", ".xz", ".bz2"}
_SINGLE = {".gbr", ".gih", ".vbr", ".ggr", ".acv", ".alv", ".cube", ".xaml"}
USED = {".json", ".py", ".cs", ".dll", ".8bf", ".zip", *panels.ENDINGS, *finding.ENDINGS, *presets.ENDINGS}
ENDINGS = {*USED, ".exe", ".msi", ".mxi", *_ONLY_PHOTOSHOP, *_CODED, *_PACKED}
_MOST_FILES, _MOST_BYTES = 20000, 2 << 30
_BESIDE = 400, 128 << 20
_PROGRAM = 3000, 1 << 30


@dataclass
class Sorted:
    copies: list = field(default_factory=list)
    hosted: list = field(default_factory=list)
    own: list = field(default_factory=list)
    presets: list = field(default_factory=list)
    cannot: list = field(default_factory=list)
    empty: list = field(default_factory=list)
    room: str = ""


def wanted(path: str) -> bool:
    return os.path.isdir(path) or os.path.splitext(path)[1].lower() in ENDINGS


def sort_out(paths: list, room: str, cancelled: Callable = lambda: False) -> Sorted:
    out = Sorted(room=room)
    for i, path in enumerate(paths):
        path, name = os.path.abspath(path), os.path.basename(os.path.normpath(path))
        if cancelled():
            break
        if os.path.isdir(path):
            _folder(path, name, out)
        elif path.lower().endswith((".zip", *panels.ENDINGS)):
            place = os.path.join(room, str(i))
            try:
                _unzip(path, place)
            except (zipfile.BadZipFile, OSError, ValueError, RuntimeError, NotImplementedError):
                out.cannot.append((name, "damaged"))
                continue
            inside = [n for n in os.listdir(place) if n != "__MACOSX"]
            stem = os.path.splitext(name)[0]
            deeper = len(inside) == 1 and os.path.isdir(os.path.join(place, inside[0])) and not panels.kind_of(place)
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
    return ("system" if gimp_program.other_system(path) else "kind" if ext in _ONLY_PHOTOSHOP else "scripts" if ext in _CODED else "packed" if ext in _PACKED else
            "installer" if ext in (".exe", ".msi") else "")


def _file(path: str, name: str, out: Sorted) -> None:
    stem, ext = os.path.splitext(name)
    ext = ext.lower()
    if ext in presets.ENDINGS:
        out.presets.append((path, "" if ext in _SINGLE else stem))
        return
    why, kind, script = _said_no(path), hosts.kind_of(path), finding.kind_of(path)
    if script == finding.GIMP_PROGRAM and _libraries(path):
        out.copies.append((os.path.dirname(path), os.path.join(finding.FOLDERS[script], stem)))
        out.hosted.append((script, os.path.join(finding.FOLDERS[script], stem, name)))
    elif script:
        _add(out, script, path, name if script != finding.GIMP_PROGRAM else os.path.join(stem, name))
    elif why:
        out.cannot.append((name, why))
    elif ext == ".cs" and kind and _converts(path, stem):
        out.own.append(path)
    elif kind:
        _add(out, kind, path, name)
        if ext == ".cs":
            picture = os.path.splitext(path)[0] + ".png"
            out.copies += [(picture, os.path.join(hosts.NAMES[kind], stem + ".png"))] if os.path.isfile(picture) else []
        elif kind == hosts.PAINTNET:
            for there in _needed(path):
                if hosts.kind_of(there):
                    _add(out, kind, there, os.path.basename(there))
                else:
                    out.copies.append((there, os.path.join(hosts.NAMES[kind], os.path.basename(there))))
    elif ext == ".dll":
        out.cannot.append((name, "dll"))
    elif stem.lower() == "plugin" and ext in (".json", ".py"):
        out.own.append(os.path.dirname(path))
    elif ext in (".json", ".py", ".cs"):
        out.own.append(path)
    else:
        out.cannot.append((name, "unknown"))


def _libraries(path: str) -> bool:
    folder = os.path.dirname(path)
    beside = [f.lower() for f in os.listdir(folder)]
    return (os.path.basename(folder).casefold() == os.path.splitext(os.path.basename(path))[0].casefold() or any(f.endswith(".dll") or ".so" in f for f in beside)) and _few(folder, _PROGRAM)


def _converts(path: str, stem: str) -> bool:
    try:
        with open(path, "rb") as f:
            codelab.convert(f.read().decode("utf-8-sig", "replace"), stem)
        return True
    except codelab.NotPossible:
        return False
    except Exception as e:
        print(f"[WARNING] skin_maker: converting {stem!a}: {type(e).__name__}: {e}")
        return False


def _add(out: Sorted, kind: str, path: str, place: str) -> None:
    place = os.path.join(hosts.NAMES.get(kind) or finding.FOLDERS[kind], place)
    out.copies.append((path, place))
    out.hosted.append((kind, place))


def _needed(path: str) -> list:
    folder, out, open_ = os.path.dirname(path), {}, [path]
    try:
        there = {os.path.splitext(f)[0].lower(): f for f in os.listdir(folder) if f.lower().endswith(".dll") and not hosts.OF_THE_PROGRAM.match(f)}
        beside = [f for f in os.listdir(folder) if os.path.splitext(f)[1].lower() not in (".dll", ".pdb", ".xml", ".txt", ".zip", ".cs", ".exe", ".bat", ".pdf")]
        while open_:
            now = open_.pop()
            stem = os.path.splitext(os.path.basename(now))[0].lower()
            for f in beside:
                if os.path.splitext(f)[0].lower() == stem:
                    out[os.path.join(folder, f)] = True
            with open(now, "rb") as f:
                words = {word.decode("utf-8", "replace").lower() for word in re.findall(rb"[^\0]{2,120}(?=\0)", f.read())}
            for name, f in there.items():
                library = os.path.join(folder, f)
                if (name in words or name + ".dll" in words) and library != path and library not in out:
                    out[library] = True
                    open_.append(library)
    except OSError:
        pass
    return [p for p in out if os.path.isfile(p)]


def _folder(root: str, name: str, out: Sorted) -> None:
    before = len(out.copies) + len(out.own) + len(out.presets)
    seen, no = 0, []
    for place, folders, files in os.walk(root):
        if panels.kind_of(place):
            _panel(place, name if place == root else os.path.basename(place), out)
            folders[:] = []
            continue
        folders[:] = sorted(d for d in folders if d[0] not in "._" and d != "node_modules")
        rest, here = os.path.relpath(place, root), os.path.basename(place) if place != root else name
        rest = "" if rest == "." else rest
        seen += len(files)
        if seen > _MOST_FILES:
            break
        if {f.lower() for f in files} & {"plugin.json", "plugin.py"} and not any(finding.kind_of(os.path.join(place, f)) == finding.GIMP_PYTHON for f in files if f.lower() == "plugin.py"):
            out.own.append(place)
            folders[:] = []
            continue
        if any(f.lower().endswith(".8bf") for f in files):
            target = os.path.join(hosts.NAMES[hosts.PHOTOSHOP], re.sub(r'[<>:"|?*]+', " ", name if place == root else here))
            out.copies.append((place, target))
            for deep, _more, all_ in os.walk(place):
                out.hosted += [(hosts.PHOTOSHOP, os.path.join(target, os.path.relpath(os.path.join(deep, f), place))) for f in all_ if f.lower().endswith(".8bf")]
            folders[:] = []
            continue
        scripts = [(f, finding.kind_of(os.path.join(place, f))) for f in sorted(files, key=str.casefold)]
        scripts = [(f, kind) for f, kind in scripts if kind and not (f.lower().endswith(".js") and not finding.for_photoshop(os.path.join(place, f)))]
        for program in dict.fromkeys(finding.FOLDERS[kind] for _f, kind in scripts):
            target = os.path.join(program, re.sub(r'[<>:"|?*]+', " ", name if place == root else here))
            together = _few(place, _PROGRAM if any(kind == finding.GIMP_PROGRAM for _f, kind in scripts) else _BESIDE)
            for f, kind in scripts:
                if finding.FOLDERS[kind] == program:
                    out.hosted.append((kind, os.path.join(target, f)))
                    if not together:
                        out.copies.append((os.path.join(place, f), os.path.join(target, f)))
            if together:
                out.copies.append((place, target))
                for deep, _more, all_ in os.walk(place):
                    some = [(f, finding.kind_of(os.path.join(deep, f))) for f in all_] if deep != place else []
                    out.hosted += [(kind, os.path.join(target, os.path.relpath(os.path.join(deep, f), place))) for f, kind in some if kind and finding.FOLDERS[kind] == program]
                folders[:] = []
        effects = [f for f in sorted(files, key=str.casefold) if f.lower().endswith(".dll") and hosts.kind_of(os.path.join(place, f))]
        for f in effects:
            _add(out, hosts.PAINTNET, os.path.join(place, f), os.path.join(rest, f))
        if effects:
            stems = {os.path.splitext(f)[0].lower() for f in effects}
            out.copies += [(os.path.join(place, f), os.path.join(hosts.NAMES[hosts.PAINTNET], rest, f)) for f in files if f not in effects and (
                f.lower().endswith(".dll") and not hosts.OF_THE_PROGRAM.match(f) or os.path.splitext(f)[1].lower() in (".dlc", ".ini", ".json", ".config", ".dat")
                and os.path.splitext(f)[0].lower().removesuffix(".deps").removesuffix(".runtimeconfig") in stems)]
        for f in sorted(files, key=str.casefold):
            path, ext = os.path.join(place, f), os.path.splitext(f)[1].lower()
            if ext == ".dll" or effects and ext in (".exe", ".msi", ".bat", ".json"):
                continue
            if ext == ".txt":
                continue
            if ext in panels.ENDINGS:
                inner = os.path.join(out.room, f"{len(os.listdir(out.room))}_")
                try:
                    _unzip(path, inner)
                    _folder(inner, os.path.splitext(f)[0], out)
                except (zipfile.BadZipFile, OSError, ValueError, RuntimeError, NotImplementedError):
                    no.append((f, "damaged"))
                continue
            if ext in presets.ENDINGS:
                out.presets.append((path, here if ext in _SINGLE or ext == ".pat" and _of_gimp(path) else os.path.splitext(f)[0]))
            elif ext == ".cs":
                if hosts.kind_of(path) and not (effects and os.path.splitext(f)[0].lower() in stems):
                    _file(path, f, out)
            elif _said_no(path):
                no.append((f, _said_no(path)))
    if len(out.copies) + len(out.own) + len(out.presets) == before:
        if no:
            out.cannot += no[:3]
        else:
            out.empty.append(name)


def _panel(place: str, name: str, out: Sorted) -> None:
    try:
        name = panels.about(place).name or name
    except panels.ScriptError as e:
        out.cannot.append((name, str(e)))
        return
    target = os.path.join(finding.FOLDERS[finding.PANEL], re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", name).strip(" .")[:60] or "Panel")
    out.copies.append((place, target))
    out.hosted.append((finding.PANEL, target))


def _few(place: str, most: tuple = _BESIDE) -> bool:
    count = size = 0
    for root, _dirs, files in os.walk(place):
        count += len(files)
        size += sum(os.path.getsize(os.path.join(root, f)) for f in files)
        if count > most[0] or size > most[1]:
            return False
    return True


def _of_gimp(path: str) -> bool:
    with open(path, "rb") as f:
        return f.read(24)[20:] == b"GPAT"


def put(found: Sorted, folder: str, progress: Callable = lambda done: None) -> None:
    for i, (path, place) in enumerate(found.copies):
        target = os.path.join(folder, place)
        if os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(target)):
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if os.path.isdir(path):
            shutil.copytree(path, target, dirs_exist_ok=True)
        else:
            shutil.copyfile(path, target)
        progress((i + 1) / len(found.copies))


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
