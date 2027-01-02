from __future__ import annotations

import os
import re
from itertools import count
from typing import Callable

from core.skin_maker import dds
from core.skin_maker.layers import COLOR, PALETTE
from core.skin_maker.texture_places import place_of, root
from core.skin_maker.vehicle import MAIN, SECOND, two_skins


def fields(colorable: bool, slot: str = MAIN) -> dict:
    end = "_2" if slot == SECOND else ""
    return {COLOR: f"data_map_path{end}", PALETTE: f"color_map_path{end}"} if colorable else {COLOR: f"dds_path{end}"}


FIELDS = tuple(field for colorable in (False, True) for slot in (MAIN, SECOND) for field in fields(colorable, slot).values())


def _power(side: int) -> int:
    low = 1 << (max(4, side).bit_length() - 1)
    return min(16384, low if side - low < low * 2 - side else low * 2)


def export_size(width: int, height: int) -> tuple:
    return _power(width), _power(height)


def empty_slots(skin: dict, colorable: bool, carid: str, variant: str, slots) -> list:
    needed = (MAIN, SECOND) if two_skins(carid, variant) else (MAIN,)
    return [slot for slot in needed if slot not in slots and not all(skin.get(field) for field in fields(colorable, slot).values())]


def _files(skin: dict, name: str, colorable: bool, slot: str, carid: str, variant: str) -> dict:
    endings = {COLOR: " base.png", PALETTE: " palette.png"} if colorable else {COLOR: ".dds"}
    old = {channel: skin.get(field) for channel, field in fields(colorable, slot).items()}
    folder = os.path.join(root(), carid)
    if all(place_of(path) and os.path.normcase(os.path.dirname(path)) == os.path.normcase(folder) for path in old.values()):
        return old
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "skin"
    if slot == SECOND:
        stem += f" {variant}"
    for number in count(1):
        files = {channel: os.path.join(folder, f"{stem}{f' ({number})' if number > 1 else ''}{end}") for channel, end in endings.items()}
        if not any(os.path.exists(file) for file in files.values()):
            return files


def write(skin: dict, name: str, colorable: bool, carid: str, variant: str, snapshots: dict, progress: Callable = lambda done: None,
          speed: str = dds.MEDIUM) -> dict:
    from PySide6.QtGui import QColor
    from core.skin_maker.document import Document
    from core.skin_maker.formats import write_picture
    pictures = dict(snapshots)
    for slot in empty_slots(skin, colorable, carid, variant, snapshots):
        pictures[slot] = Document(256, 256, QColor("#ffffff")).snapshot()
    jobs = [(slot, channel, path) for slot in pictures for channel, path in _files(skin, name, colorable, slot, carid, variant).items()]
    os.makedirs(os.path.join(root(), carid), exist_ok=True)
    ready = []
    try:
        for i, (slot, channel, path) in enumerate(jobs):
            picture, (stem, ext) = pictures[slot], os.path.splitext(path)
            new = f"{stem}.new{ext}"
            ready.append((new, path))
            write_picture(new, picture, channel, export_size(picture.width, picture.height),
                          None if colorable else dds.Options(speed=speed), matte=(255, 255, 255) if colorable and channel == COLOR else None,
                          progress=lambda done, i=i: progress((i + done) / len(jobs)))
        for new, path in ready:
            os.replace(new, path)
    finally:
        for new, _path in ready:
            if os.path.exists(new):
                os.remove(new)
    return {fields(colorable, slot)[channel]: path for slot, channel, path in jobs}
