from __future__ import annotations

import colorsys
import os
import re

SIZE = 96
WHITE = "ffffffff"
_HEAD = """; Paint.NET palette file
; Lines that begin with a semicolon are comments.
; Every colour is written as eight hexadecimal digits: aarrggbb. FF00FF00 is green, for example.
; A palette has 96 colours. Missing ones are white, more than that are left out.
"""


def usual() -> list:
    hues = [i / 14 for i in range(14)]

    def row(greys: tuple, saturation: float, value: float, alpha: str) -> list:
        colors = [(g, g, g) for g in greys] + [tuple(int(part * 255) for part in colorsys.hsv_to_rgb(h, saturation, value)) for h in hues]
        return [alpha + "%02x%02x%02x" % c for c in colors]
    rows = [((0, 64), 1, 1), ((255, 128), 1, 0.5), ((160, 48), 0.5, 1)]
    out = [color for greys, s, v in rows for color in row(greys, s, v, "ff")]
    out += [color for greys, s, v in rows for color in row(greys, s, v, "80")]
    return out


def valid(colors) -> list:
    if not isinstance(colors, list):
        return usual()
    good = [c.lower() for c in colors if isinstance(c, str) and re.fullmatch("[0-9a-fA-F]{8}", c)][:SIZE]
    return good + [WHITE] * (SIZE - len(good)) if good else usual()


def read(path: str) -> list:
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        words = [line.split(";")[0].strip().lstrip("#") for line in f]
    good = [("ff" + word if len(word) == 6 else word).lower() for word in words if re.fullmatch("[0-9a-fA-F]{6}|[0-9a-fA-F]{8}", word)]
    if not good:
        raise ValueError("There are no colours in this file.")
    return (good + [WHITE] * SIZE)[:SIZE]


def write(path: str, colors: list) -> None:
    part = f"{path}.part"
    with open(part, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(_HEAD + "\n".join(color.upper() for color in colors[:SIZE]) + "\n")
    os.replace(part, path)


def own_folder() -> str:
    from core.settings import get_data_dir
    return os.path.join(get_data_dir(), "skin_maker_palettes")


def folders() -> tuple:
    from PySide6.QtCore import QStandardPaths
    documents = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    theirs = [os.path.normpath(os.path.join(documents, f"paint.net {kind} Files", "Palettes")) for kind in ("User", "App")]
    found = [folder for folder in (theirs[0], own_folder(), theirs[1]) if os.path.isdir(folder)]
    first = theirs[0] if theirs[0] in found else own_folder()
    return first, [folder for folder in found if folder != first]


def listed() -> list:
    first, others = folders()
    out = []
    for folder in (first, *others):
        names = sorted(os.listdir(folder), key=str.casefold) if os.path.isdir(folder) else []
        found = [(os.path.splitext(name)[0], os.path.join(folder, name)) for name in names if name.lower().endswith(".txt")]
        if found:
            out.append(found)
    return out
