from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from typing import Optional

from PySide6.QtCore import QTimer

from core.skin_maker import formats
from core.skin_maker import programs
from core.skin_maker.document import Document
from core.skin_maker.foreign import composed
from core.skin_maker.layers import GroupLayer, MaskLayer, PixelLayer
from core.skin_maker.tiles import finer
from core.user_errors import describe
from gui.skin_maker.kit import L
from gui.skin_maker.session import Cancelled
from gui.widgets import notify

_FILES = {programs.PAINTNET: ".pdn", programs.PHOTOSHOP: ".psd", programs.GIMP: ".xcf"}


class OutsideCommands:
    _outside: list = []
    _outside_timer: Optional[QTimer] = None

    def edit_in(self, kind: str) -> None:
        self.session.settle()
        document, program = self.session.document, programs.program(kind)
        layer = document.paintable()
        if not program:
            notify(self, L("{program} was not found on this computer.", program=programs.NAMES[kind]), kind="warning")
            return
        folder = tempfile.mkdtemp(prefix="beamskin_layer_")
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", layer.name).strip(" .")[:40] or "Layer"
        path = os.path.join(folder, name + _FILES[kind])
        if isinstance(layer, MaskLayer):
            layer.solidify()
        alone = Document(document.width, document.height, bits=layer.bits)
        alone.root.children.clear()
        alone.root.add(PixelLayer(name, layer.surface.copy()))
        picture = alone.snapshot()
        try:
            self.run_blocking(lambda progress, _c: (formats.write_layers(path, picture, progress),), L("Opening {name}", name=layer.name or name))
            subprocess.Popen([program, path], cwd=os.path.dirname(program))
        except Cancelled:
            shutil.rmtree(folder, ignore_errors=True)
            return
        except Exception as e:
            print(f"[WARNING] skin_maker: edit in {kind}: {type(e).__name__}: {e}")
            shutil.rmtree(folder, ignore_errors=True)
            notify(self, L("{program} did not start.", program=programs.NAMES[kind]) + " " + describe(e), kind="error")
            return
        stamp = _stamp(path)
        self._outside = [*self._outside, {"document": document, "layer": layer, "path": path, "stamp": stamp, "seen": stamp, "kind": kind}]
        if self._outside_timer is None:
            self._outside_timer = QTimer(self)
            self._outside_timer.setInterval(600)
            self._outside_timer.timeout.connect(self._look_outside)
        self._outside_timer.start()
        notify(self, L("“{name}” opens in {program}. Every time you save it there, the layer changes here.", name=layer.name or name,
                       program=programs.NAMES[kind]), kind="info")

    def _look_outside(self) -> None:
        if self._busy is not None or self._asking is not None:
            return
        self._outside = [one for one in self._outside if one["document"] in self.documents]
        if not self._outside:
            self._outside_timer.stop()
        for one in self._outside:
            now = _stamp(one["path"])
            ready, one["seen"] = now is not None and now == one["seen"], now
            if not ready or now == one["stamp"]:
                continue
            one["stamp"] = now
            self._take_outside(one)
            return

    def _take_outside(self, one: dict) -> None:
        document, layer, program = one["document"], one["layer"], programs.NAMES[one["kind"]]
        self.session.settle()

        def read(progress, _cancelled):
            found = formats.read_layers(one["path"], progress)
            surface = composed(found.layers, found.width, found.height)
            return surface if (found.width, found.height) == (document.width, document.height) else formats.placed(surface, document)
        try:
            surface = self.run_blocking(read, L("Taking it from {program}", program=program))
        except Cancelled:
            return
        except Exception as e:
            print(f"[WARNING] skin_maker: from {one['kind']}: {type(e).__name__}: {e}")
            notify(self, L("“{name}” could not be opened.", name=os.path.basename(one["path"])) + " " + describe(e), kind="error")
            return
        there = [*self._all_layers(document), *(layer_.mask for layer_ in self._all_layers(document) if getattr(layer_, "mask", None)), document.quick]
        label = L("Edited in {program}", program=program)
        if not any(layer is known for known in there):
            title = os.path.splitext(os.path.basename(one["path"]))[0]
            one["layer"] = document.add_pixels(title, surface, label)
        else:
            self._put_pixels(document, layer, surface, label)

    def _forget_outside(self) -> None:
        for one in self._outside:
            shutil.rmtree(os.path.dirname(one["path"]), ignore_errors=True)
        self._outside = []

    @staticmethod
    def _put_pixels(document, layer, surface, label: str) -> None:
        edit, coarse = document.edit(layer, label), surface.bits < layer.bits
        for key in {*layer.surface.cells, *surface.cells}:
            old, new = layer.surface.cells.get(key), surface.cells.get(key)
            edit.put(key, finer(new.array(), old.array()) if coarse and old is not None and new is not None else new)
        edit.commit()

    @staticmethod
    def _all_layers(document) -> list:
        out = []

        def look(layers):
            for layer in layers:
                out.append(layer)
                if isinstance(layer, GroupLayer):
                    look(layer.children)
        look(document.root.children)
        return out


def _stamp(path: str) -> Optional[tuple]:
    try:
        there = os.stat(path)
    except OSError:
        return None
    return there.st_mtime_ns, there.st_size
