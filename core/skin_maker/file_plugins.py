from __future__ import annotations

import os
import re
import shutil
import tempfile
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np

from core.skin_maker import depth, formats
from core.skin_maker import hosts as hosting
from core.skin_maker.foreign import Opened
from core.skin_maker.layers import COLOR, PixelLayer
from core.skin_maker.pdn import BLENDS, plain_layers
from core.skin_maker.tiles import MAX_SIDE, straight
from core.skin_maker.work import run_all

_BAND = 512
_OURS = dict(BLENDS)
_THEIRS = {ours: theirs for theirs, ours in BLENDS}


@dataclass
class Format:
    name: str
    load: tuple
    save: tuple
    layers: bool
    asks: bool
    file: str
    type: str
    index: int
    owner: object

    @property
    def key(self) -> str:
        return f"{self.owner.id}.{self.type}.{self.index}"


FORMATS: list = []
"""Those of all plugins that are ready."""


def made(plugin, found: dict) -> list:
    out = []
    for one in found.get("formats", ()):
        load, save = (tuple(e for e in one.get(key, ()) if len(e) > 1) for key in ("load", "save"))
        save = tuple(e for e in save if e != ".svg")
        if load or save:
            out.append(Format(one["name"], load, save, bool(one.get("layers")), bool(one.get("asks")), plugin.path, one["type"], one["index"], plugin))
    return out


def register(plugins: list) -> None:
    FORMATS[:] = [form for plugin in plugins for form in plugin.formats]


def endings(some: list) -> list:
    return list(dict.fromkeys(e for form in some for e in (*form.load, *form.save)))


def reader(path: str) -> Optional[Format]:
    name = path.lower()
    return next((form for form in FORMATS if name.endswith(form.load)), None) if os.path.splitext(name)[1] else None


def writers() -> list:
    return [form for form in FORMATS if form.save]


def _away(folder: str) -> None:
    shutil.rmtree(folder, ignore_errors=True)
    if os.path.isdir(folder):
        threading.Timer(2.0, lambda: shutil.rmtree(folder, ignore_errors=True)).start()


def read(hosts: hosting.Hosts, form: Format, path: str, progress: Callable = lambda done: None, cancelled: Callable = lambda: False,
         window: tuple = (0, 0, 0, 0)) -> Optional[Opened]:
    folder = tempfile.mkdtemp(prefix="beamskin_plugin_")
    try:
        job, picture, last = hosts.file("open", form, window, path=os.path.abspath(path), folder=folder), None, {}
        while not job.ended:
            for last in job.look():
                picture = last.get("picture", picture)
                if "part" in last:
                    progress(min(0.5, last["part"] / 200))
            if not job.ended:
                if cancelled():
                    job.stop()
                    return None
                time.sleep(0.004)
        if "error" in last:
            raise hosting.HostProblem(last["error"], last.get("said") or last.get("name") or "")
        if not last.get("done") or picture is None:
            return None
        width, height = picture["width"], picture["height"]
        if max(width, height) > MAX_SIDE:
            raise formats.TooLarge(f"{width} x {height}")
        out = Opened(width, height, [])
        for i, one in enumerate(picture["layers"]):
            raw = np.memmap(os.path.join(folder, re.split(r"[\\/]", one["file"])[-1]), np.uint8, "r", shape=(height, width, 4))
            layer = PixelLayer(one["name"] or "Background", formats.tiled(width, height, lambda top, count, raw=raw: raw[top:top + count][..., [2, 1, 0, 3]]))
            layer.visible, layer.opacity, layer.mode = bool(one["visible"]), one["opacity"] / 255, _OURS.get(one["mode"], "normal")
            out.layers.append(layer)
            del raw
            progress(0.5 + 0.5 * (i + 1) / len(picture["layers"]))
        return out
    finally:
        _away(folder)


class Handed:

    def __init__(self, form: Format, picture):
        self.form, self.picture, self.folder = form, picture, tempfile.mkdtemp(prefix="beamskin_plugin_")
        self.told: list = []

    def write(self, progress: Callable = lambda done: None, cancelled: Callable = lambda: False) -> bool:
        picture, width, height = self.picture, self.picture.width, self.picture.height
        if self.form.layers:
            layers = [(layer.name, layer.surface.read, {"opacity": round(layer.opacity * 255), "visible": bool(layer.visible), "mode": _THEIRS.get(layer.mode, "Normal")})
                      for layer in plain_layers(picture)[0]]
        else:
            layers = [("Background", None, {"opacity": 255, "visible": True, "mode": "Normal"})]
        if shutil.disk_usage(self.folder).free < len(layers) * 4 * width * height + (256 << 20):
            raise hosting.HostProblem("room")
        for i, (name, texels, look) in enumerate(layers):
            path = os.path.join(self.folder, f"{i}.raw")
            handle = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0) | getattr(os, "O_SHORT_LIVED", 0))
            with os.fdopen(handle, "r+b") as f:
                f.truncate(4 * width * height)
                raw = np.memmap(f, np.uint8, "r+", shape=(height, width, 4))

            def band(top, raw=raw, texels=texels):
                count = min(_BAND, height - top)
                rows = picture.rows(top, count, COLOR) if texels is None else texels(formats.QRect(0, top, width, count))
                raw[top:top + count] = depth.as_bytes(straight(rows))[..., [2, 1, 0, 3]]
            finished = run_all(band, range(0, height, _BAND), lambda done, i=i: progress((i + done) / len(layers)), cancelled, texels is None)
            del raw, band
            if finished is None:
                return False
            self.told.append({"file": path, "name": name, "background": not i, **look})
        return True

    def send(self, hosts: hosting.Hosts, path: str, values: Optional[dict], window: tuple) -> hosting.Job:
        return hosts.file("save", self.form, window, path=os.path.abspath(path), width=self.picture.width, height=self.picture.height, dpi=72.0, layers=self.told,
                          ask=self.form.asks, values=values or None)

    def close(self) -> None:
        _away(self.folder)


__all__ = ["FORMATS", "Format", "Handed", "endings", "made", "read", "reader", "register", "writers"]
