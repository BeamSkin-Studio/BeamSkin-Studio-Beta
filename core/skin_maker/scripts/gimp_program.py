from __future__ import annotations

import ctypes
import hashlib
import os
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
from typing import Optional

import numpy as np
from PySide6.QtCore import QRect

from core.skin_maker import depth, hosts, programs, xcf
from core.skin_maker.layers import GroupLayer, PixelLayer
from core.skin_maker.scripts import raster, runner
from core.skin_maker.scripts.common import Run, Script, label_of, menu_of
from core.skin_maker.scripts.raster import ScriptError, Stopped
from core.skin_maker.tiles import Surface

_WINDOWS = os.name == "nt"
_HIDDEN = 0x08000000 if _WINDOWS else 0
_START = 120
_locks = {2: threading.Lock(), 3: threading.Lock()}


class NoGimp(ScriptError):

    def __init__(self, version: int):
        super().__init__(f"It needs GIMP {'2.10' if version == 2 else 3}, which is not installed.")
        self.version = version


def made_for(path: str) -> int:
    try:
        if os.path.getsize(path) > 200 << 20:
            return 0
        with open(path, "rb") as f:
            start = f.read(4)
            if not (start[:2] == b"MZ" or start == b"\x7fELF"):
                return 0
            data = start + f.read()
    except OSError:
        return 0
    found = re.search(rb"libgimp-([23])\.0(?:-0\.dll|\.so)", data)
    return int(found[1]) if found else 0


def is_program(path: str) -> bool:
    ext = os.path.splitext(path)[1].lower()
    return ext == (".exe" if _WINDOWS else "") and made_for(path) > 0


def other_system(path: str) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(2) == (b"\x7fE" if _WINDOWS else b"MZ") and made_for(path) > 0
    except OSError:
        return False


def version_of(path: str) -> int:
    if not path.lower().endswith(".py"):
        return made_for(path)
    with open(path, "rb") as f:
        text = f.read(4 << 20).decode("utf-8", "replace")
    return 3 if re.search(r"""require_version\s*\(\s*['"]Gimp['"]""", text) else 2


def there(path: str) -> bool:
    return bool(programs.gimp_command(version_of(path)))


def files(path: str) -> list:
    path = os.path.normpath(path)
    folder, name = os.path.split(path)
    stem = os.path.splitext(name)[0].casefold()
    if os.path.basename(folder) == "GIMP":
        return [path] + [os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f != name and (os.path.splitext(f)[0].casefold() == stem or f.lower().endswith(".dll"))]
    out = [path]
    for root, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d[0] not in "._")
        out += [full for f in sorted(names) if (full := os.path.join(root, f)) != path]
    return out


def _home(version: int) -> str:
    return os.path.join(os.path.dirname(hosts._home()), "gimp", "3" if version == 3 else "2.10")


def _stamp(path: str, all_: list) -> str:
    return hashlib.sha1("|".join(f"{one}:{os.path.getsize(one)}:{os.path.getmtime(one)}" for one in all_).encode("utf-8", "replace")).hexdigest()[:16]


def _room(path: str, version: int) -> str:
    all_, stem = files(path), os.path.splitext(os.path.basename(path))[0]
    room = os.path.join(_home(version), "rooms", _stamp(path, all_))
    if not os.path.isdir(room):
        rooms = os.path.dirname(room)
        for name in os.listdir(rooms) if os.path.isdir(rooms) else ():
            if os.path.isdir(os.path.join(rooms, name, stem)):
                shutil.rmtree(os.path.join(rooms, name), ignore_errors=True)
        made, base = f"{room}.{os.getpid()}", os.path.dirname(path)
        for one in all_:
            target = os.path.join(made, stem, os.path.relpath(one, base))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            try:
                os.link(one, target)
            except OSError:
                shutil.copyfile(one, target)
        if not _WINDOWS:
            _startable(os.path.join(made, stem, os.path.basename(path)))
        os.replace(made, room)
    return room


def _startable(path: str) -> None:
    if path.endswith(".py"):
        with open(path, "rb") as f:
            text = f.read()
        made = text.replace(b"\r\n", b"\n")
        made = made if made.startswith(b"#!") else b"#!/usr/bin/env python3\n" + made
        if made != text:
            os.remove(path)
            with open(path, "wb") as f:
                f.write(made)
    os.chmod(path, 0o755)


def keep_only(paths: list) -> None:
    bases = [base for version in _locks if os.path.isdir(base := os.path.join(_home(version), "rooms"))]
    if not bases:
        return
    wanted = set()
    for path in paths:
        try:
            wanted.add(_stamp(path, files(path)))
        except OSError:
            continue
    for base in bases:
        for name in set(os.listdir(base)) - wanted:
            shutil.rmtree(os.path.join(base, name), ignore_errors=True)


def _text(value: str) -> str:
    return '"' + value.replace("\\", "/" if _WINDOWS else "\\\\").replace('"', '\\"') + '"'


def _work(version: int, lines: list, seconds: float = 0, cancelled=lambda: False) -> tuple:
    command, home = programs.gimp_command(version), _home(version)
    if not command:
        raise NoGimp(version)
    os.makedirs(os.path.join(home, "rooms"), exist_ok=True)
    for name in ("brushes", "dynamics", "patterns", "gradients", "palettes", "fonts", "tool-presets"):
        os.makedirs(os.path.join(home, name), exist_ok=True)
    rooms = [os.path.join(home, "rooms", name).replace("\\", "/") for name in sorted(os.listdir(os.path.join(home, "rooms"))) if "." not in name]
    places = (";" if _WINDOWS else ":").join([*rooms, "${gimp_plug_in_dir}/plug-ins"])
    settings = os.path.join(home, "settings")
    with open(settings, "w", encoding="utf-8") as f:
        f.write(f"(plug-in-path {_text(places)})\n(save-document-history no)\n(check-updates no)\n")
    script, end = os.path.join(home, "work.scm"), os.path.join(home, "done.txt")
    if os.path.exists(end):
        os.remove(end)
    with open(script, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join([*lines, f"(define end (open-output-file {_text(end)}))", '(display "done" end)', "(close-port end)"]) + "\n")
    env = {**os.environ, f"GIMP{version}_DIRECTORY": home}
    if "LD_LIBRARY_PATH_ORIG" in env:
        env["LD_LIBRARY_PATH"] = env["LD_LIBRARY_PATH_ORIG"]
    if command[0] == "flatpak":
        command = [*command[:2], f"--env=GIMP{version}_DIRECTORY={home}", f"--filesystem={home}", *command[2:]]
    args = [*command, "-i", "-s", f"--system-gimprc={settings}", "--batch-interpreter", "plug-in-script-fu-eval", "-b", f"(load {_text(script)})"]
    args += ["--quit"] if version == 3 else ["-b", "(gimp-quit 1)"]
    said = os.path.join(home, "said.txt")
    with open(said, "wb") as out:
        try:
            process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, creationflags=_HIDDEN, env=env, cwd=home, start_new_session=not _WINDOWS)
        except OSError as e:
            raise ScriptError(f"GIMP did not start ({e}).") from None
        if _WINDOWS:
            ctypes.windll.user32.AllowSetForegroundWindow(-1)
        until = time.monotonic() + seconds if seconds else None
        while process.poll() is None:
            late = until is not None and time.monotonic() > until
            if late or cancelled():
                _stop(process)
                if late:
                    raise TimeoutError()
                raise Stopped()
            time.sleep(0.03)
    with open(said, encoding="utf-8", errors="replace") as f:
        return os.path.exists(end), f.read()


def _stop(process: subprocess.Popen) -> None:
    try:
        if _WINDOWS:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=_HIDDEN, timeout=20)
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        process.kill()
        process.wait(5)
    except (OSError, subprocess.TimeoutExpired):
        pass


_OWN_WORDS = re.compile(r"(?i)gimp|glib.*|gtk.*|gdk.*|gegl.*|babl.*|gio|dconf|fontconfig|script-?fu|python")


def _messages(said: str) -> list:
    out = []
    for name, text in re.findall(r"(?ms)^([^\n:]{1,80}?)-(?:Message|Warning|Error|WARNING|ERROR): (.*?)(?:\n\n|\Z)", said):
        text = text.strip()
        if text and not _OWN_WORDS.fullmatch(name.strip()) and text not in out and not re.match(r"\d\d:\d\d:\d\d\.\d+: ", text):
            out.append(text)
    return out


def _error(said: str) -> str:
    found = re.search(r"(?ms)^Error: (.*?)(?:\n\n|\n[^\n]*-Error:|\nStopping at|\Z)", said)
    text = re.sub(r"\s*\([^()\n]*work\.scm : \d+\)\s*", "", found[1].strip()) if found else ""
    return re.sub(r"^Procedure execution of \S+ failed(?: on invalid input arguments)?:?\s*", "", text).strip()


def _read(text: str) -> list:
    top: list = []
    open_ = [top]
    for quoted, bracket, word in re.findall(r'"((?:[^"\\]|\\.)*)"|([()])|([^\s()"]+)', re.sub(r"(?m)^#.*$", "", text)):
        if bracket == "(":
            open_[-1].append([])
            open_.append(open_[-1][-1])
        elif bracket:
            if len(open_) > 1:
                open_.pop()
        elif word:
            open_[-1].append(int(word) if re.fullmatch(r"-?\d+", word) else word)
        else:
            open_[-1].append(re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), quoted))
    return top


def _procedures(home: str, room: str) -> list:
    with open(os.path.join(home, "pluginrc"), encoding="utf-8", errors="replace") as f:
        known = _read(f.read())
    out = []
    for one in known:
        if not (isinstance(one, list) and len(one) > 1 and one[0] == "plug-in-def" and f"/rooms/{os.path.basename(room)}/" in str(one[1]).replace("\\", "/")):
            continue
        for proc in one[2:]:
            if not (isinstance(proc, list) and len(proc) > 8 and proc[0] == "proc-def" and proc[2] == 1):
                continue
            words = [w for w in proc[3:9] if isinstance(w, str)]
            paths = [str(p[1]) for p in proc if isinstance(p, list) and len(p) > 1 and p[0] == "menu-path"]
            label = words[5] if len(words) > 5 else ""
            if "<" in label:
                way, _bar, label = label.rpartition("/")
                paths.append(way)
            if not label or not any(not p.startswith(("<Load>", "<Save>", "<Export>")) for p in paths):
                continue
            given = [(p[2] if isinstance(p[2], str) and len(p) > 4 else p[1], str(p[4] if isinstance(p[2], str) and len(p) > 4 else p[2])) for p in proc if isinstance(p, list) and len(p) > 2 and p[0] == "proc-arg"]
            needs = any(kind in (13, "GimpParamImage") for kind, _name in given)
            out.append((Script(str(proc[1]), label_of(label), menu_of(paths[0]), words[0], words[2], [], needs), given))
    return out


def scripts_of(path: str) -> list:
    version = version_of(path)
    if version not in _locks:
        raise ScriptError("This is no plug-in of GIMP.")
    with _locks[version]:
        if not programs.gimp_command(version):
            raise NoGimp(version)
        room = _room(path, version)
        done, said = _work(version, [], _START)
        try:
            found = [one for one, _given in _procedures(_home(version), room)]
        except OSError:
            raise ScriptError("GIMP did not start. " + said.strip()[-300:]) from None
    if not found and not done:
        raise ScriptError("GIMP did not start. " + said.strip()[-300:])
    return found


def _sent(image: raster.Image) -> tuple:
    numbers, items = {}, {}

    def layer(item):
        if isinstance(item, raster.Group):
            made = GroupLayer(item.name)
            for child in reversed(item.children):
                made.add(layer(child))
        else:
            own = item.source if isinstance(item.source, PixelLayer) and item._later is not None else None
            if own is not None and (own.surface.width, own.surface.height, own.surface.bits) == (image.width, image.height, image.bits):
                surface = own.surface.copy()
            else:
                surface = runner.surface_of(depth.with_bits(item.px, image.bits), image.width, image.height, item.x, item.y)
            made = PixelLayer(item.name, surface)
            made.lock_alpha = bool(item.lock_alpha)
        made.visible, made.opacity, made.clip, made.mask_on = bool(item.visible), float(item.opacity), bool(item.clip), bool(item.mask_on) or item.mask is None
        made.mode = item.mode if item.mode in xcf._NUMBERS or item.mode == "pass" and isinstance(item, raster.Group) else "normal"
        if item.mask is not None:
            made.mask = runner._mask_of(depth.with_bits(item.mask.px, image.bits), made, image.width, image.height, item.mask.x, item.mask.y)
        numbers[made] = len(numbers) + 1
        items[numbers[made]] = item
        return made
    root = GroupLayer("")
    for item in reversed(image.root):
        root.add(layer(item))
    found = image.selection
    return SimpleNamespace(width=image.width, height=image.height, bits=image.bits, root=root, channels=runner._channels(image, image.bits), paths=runner._paths(image), guides=runner._guides(image), info={},
                           colorable=False, numbers=numbers, selection=None if found is None else runner.surface_of(raster.whole(found, image.kind), image.width, image.height)), items


def _same(a: Optional[Surface], b: Optional[Surface]) -> bool:
    if a is None or b is None:
        return a is b
    if (a.width, a.height, a.bits) != (b.width, b.height, b.bits):
        return False
    return all(key in a.cells and key in b.cells and np.array_equal(a.cells[key].array(), b.cells[key].array()) or key not in a.cells and not b.cells[key].array().any()
               or key not in b.cells and not a.cells[key].array().any() for key in a.cells.keys() | b.cells.keys())


def _take_back(image: raster.Image, items: dict, before, after) -> None:
    old = {number: layer for layer, number in before.numbers.items()}
    whole = (image.width, image.height, image.bits) != (after.width, after.height, after.bits)
    image.width, image.height, image.bits = after.width, after.height, after.bits
    there = set(image.layers())
    seen: dict = {}

    def item_of(layer):
        number = after.numbers.get(layer, 0)
        item, was = items.get(number), old.get(number)
        if item is None or number in seen or isinstance(item, raster.Group) != isinstance(layer, GroupLayer):
            made = runner._item(image, layer, None)
            made.like = None
            return made
        seen[number] = item
        for name in ("name", "visible", "opacity", "mode", "clip", "mask_on"):
            new, had = getattr(layer, name), getattr(was, name)
            if new != had and not (name == "opacity" and abs(new - had) < 1e-5):
                setattr(item, name, getattr(layer, name))
        if isinstance(item, raster.Group):
            item.children = [item_of(child) for child in reversed(layer.children)]
            for child in item.children:
                child.parent = item
        elif whole or not _same(layer.surface, was.surface):
            item.px, item.x, item.y = runner.texels_of(layer.surface), 0, 0
            item.text = item.vector = None
            item.touched()
        if whole or not _same(layer.mask and layer.mask.surface, was.mask and was.mask.surface):
            item.mask = None
            if layer.mask is not None:
                item.mask = runner._item(image, layer, None).mask
                item.mask.layer = item
        return item
    active, number = None, after.numbers.get(after.active, 0) if after.active is not None else 0
    root = [item_of(layer) for layer in reversed(after.layers)]
    made = dict(zip((id(layer) for layer in reversed(after.layers)), root))
    image.root = root
    for item in root:
        item.parent = None
    active = made.get(id(after.active)) or seen.get(number)
    image.active = active or (root[0] if root else None)
    for item in there - set(image.layers()):
        item.gone()
    if whole or not _same(after.selection, before.selection):
        image.selection = None if after.selection is None else raster.floats(after.selection.read(after.selection.rect))
    names = [one.name for one in before.channels]
    if whole or [one.name for one in after.channels] != names or not all(_same(a.surface, b.surface) for a, b in zip(after.channels, before.channels)):
        kept, image.channels = (image.paths, image.guides), []
        runner._take_rest(image, after.channels, (), (), False)
        image.paths, image.guides = kept
    had = [one.name for one in before.paths]
    new = [one for one in after.paths if one.name not in had]
    if new:
        kept = image.guides
        runner._take_rest(image, (), new, (), False)
        image.guides = kept
    if after.guides != [(axis, float(round(at))) for axis, at in before.guides]:
        image.guides = {i + 1: ("v" if axis == "x" else "h", at) for i, (axis, at) in enumerate(after.guides)}


def _color(color: tuple) -> str:
    return "'({} {} {})".format(*(round(255 * v) for v in color[:3]))


def _call(version: int, name: str, given: list, again: bool) -> str:
    way = 2 if again and version == 3 else 0
    if version == 3:
        parts = []
        for kind, key in given:
            value = {"GimpParamImage": "image", "GimpParamCoreObjectArray": "(vector target)", "GimpParamDrawable": "target", "GimpParamItem": "target", "GimpParamLayer": "layer"}.get(kind)
            if key == "run-mode":
                value = str(way)
            if value:
                parts.append(f"#:{key} {value}")
        return f"({name} {' '.join(parts)})"
    plain = {4: '""', 5: "#()", 6: "#()", 7: "#()", 8: "#()", 9: "#()", 10: "'(0 0 0)", 11: "target", 13: "image", 14: "layer", 16: "target", 18: "#()"}
    return f"({name} {' '.join('0' if key == 'run-mode' else plain.get(kind, '0') for kind, key in given)})"


def start(path: str, name: str, run: Run) -> None:
    version, image = version_of(path), run.image
    with _locks[version]:
        home = _home(version)
        if not programs.gimp_command(version):
            raise NoGimp(version)
        room = _room(path, version)
        found = _given(home, room, name)
        if found is None:
            _work(version, [], _START, run.world.cancelled)
            found = _given(home, room, name)
            if found is None:
                raise ScriptError("GIMP could not load the plug-in.")
        place = tempfile.mkdtemp(prefix="work_", dir=home)
        try:
            _run(run, version, *found, place, image)
        finally:
            shutil.rmtree(place, ignore_errors=True)


def _given(home: str, room: str, name: str) -> Optional[tuple]:
    try:
        found, plain = [(one.name, given) for one, given in _procedures(home, room)], name.replace("_", "-")
    except OSError:
        return None
    return next((one for one in found if one[0] == name or one[0].replace("_", "-") in (plain, "python-fu-" + plain)), found[0] if len(found) == 1 else None)


def _run(run: Run, version: int, name: str, given: list, place: str, image: Optional[raster.Image]) -> None:
    three, source, result = version == 3, os.path.join(place, "picture.xcf"), os.path.join(place, "made.xcf")

    def file(path: str) -> str:
        return _text(path) if three else f"{_text(path)} {_text(path)}"
    everything = "(vector->list (car (gimp-get-images)))" if three else "(vector->list (cadr (gimp-image-list)))"

    def save(what: str, path: str) -> str:
        return f"(gimp-xcf-save 1 {what} {file(path)})" if three else f"(gimp-xcf-save 1 {what} (car (gimp-image-get-active-drawable {what})) {file(path)})"
    lines = [f"(gimp-context-set-foreground {_color(run.colors[0])})", f"(gimp-context-set-background {_color(run.colors[1])})", f"(gimp-context-set-brush-size {max(1.0, float(run.brush)):.1f})"]
    sent = items = None
    if image is not None:
        sent, items = _sent(image)
        target = run.drawable if run.drawable is not None else image.active
        of = target.layer if isinstance(target, raster.Mask) else target
        number = next((n for n, item in items.items() if item is of), 1)
        for layer in sent.numbers:
            layer.lock_pixels = False
        xcf.write_xcf(source, sent, plain=True)
        lines += [f"(define image (car (gimp-file-load 1 {file(source)})))", f"(define layer (car (gimp-image-get-layer-by-tattoo image {number})))",
                  "(gimp-image-set-selected-layers image (vector layer))" if three else "(gimp-image-set-active-layer image layer)",
                  "(define target (car (gimp-layer-get-mask layer)))" if isinstance(target, raster.Mask) else "(define target layer)"]
        if isinstance(target, raster.Mask):
            lines.append("(gimp-layer-set-edit-mask layer TRUE)")
    lines += [f"(define before {everything})", _call(version, name, given, run.again)]
    if image is not None:
        lines.append(save("image", result))
    others = _text(os.path.join(place, "other"))
    lines += ["(define number 0)", f"(for-each (lambda (one) (if (not (memv one before)) (let ((name (string-append {others} (number->string number) \".xcf\"))) (set! number (+ number 1)) "
              + ("(gimp-xcf-save 1 one name)" if three else "(gimp-xcf-save 1 one (car (gimp-image-get-active-drawable one)) name name)") + f"))) {everything})"]
    run.world.look()
    done, said = _work(version, lines, 0, run.world.cancelled)
    run.said += _messages(said)
    if not done:
        raise ScriptError(_error(said) or ("" if run.said else "The plug-in stopped without saying why."))
    if image is not None:
        with open(result, "rb") as f:
            after = xcf.read_xcf(f.read())
        _take_back(image, items, sent, after)
    for number in range(1000):
        other = os.path.join(place, f"other{number}.xcf")
        if not os.path.isfile(other):
            break
        with open(other, "rb") as f:
            made = runner.picture_of(run.world, xcf.read_xcf(f.read()), "")
        run.shown.append(made)
