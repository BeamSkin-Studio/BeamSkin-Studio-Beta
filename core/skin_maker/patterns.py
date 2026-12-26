from __future__ import annotations

from functools import lru_cache
from typing import Optional

import numpy as np
from PySide6.QtGui import QColor

from core.skin_maker.filters import Given
from core.skin_maker.tiles import TILE

SOLID = "solid"
PATTERNS = {
    "horizontal": ("Horizontal", "ff00000000000000"),
    "vertical": ("Vertical", "8080808080808080"),
    "diagonal_down": ("Forward diagonal", "8040201008040201"),
    "diagonal_up": ("Backward diagonal", "0102040810204080"),
    "cross": ("Cross", "ff80808080808080"),
    "diagonal_cross": ("Diagonal cross", "8142241818244281"),
    "percent_05": (Given("5%"), "8000000008000000"),
    "percent_10": (Given("10%"), "8000080080000800"),
    "percent_20": (Given("20%"), "8800220088002200"),
    "percent_25": (Given("25%"), "8822882288228822"),
    "percent_30": (Given("30%"), "aa44aa11aa44aa11"),
    "percent_40": (Given("40%"), "aa55aa51aa55aa15"),
    "percent_50": (Given("50%"), "aa55aa55aa55aa55"),
    "percent_60": (Given("60%"), "ee55bb55ee55bb55"),
    "percent_70": (Given("70%"), "77dd77dd77dd77dd"),
    "percent_75": (Given("75%"), "77ffddff77ffddff"),
    "percent_80": (Given("80%"), "effffeffeffffeff"),
    "percent_90": (Given("90%"), "fffffff7ffffff7f"),
    "light_down": ("Light downward diagonal", "8844221188442211"),
    "light_up": ("Light upward diagonal", "1122448811224488"),
    "dark_down": ("Dark downward diagonal", "cc663399cc663399"),
    "dark_up": ("Dark upward diagonal", "3366cc993366cc99"),
    "wide_down": ("Wide downward diagonal", "c1e070381c0e0783"),
    "wide_up": ("Wide upward diagonal", "83070e1c3870e0c1"),
    "light_vertical": ("Light vertical", "8888888888888888"),
    "light_horizontal": ("Light horizontal", "ff000000ff000000"),
    "narrow_vertical": ("Narrow vertical", "5555555555555555"),
    "narrow_horizontal": ("Narrow horizontal", "ff00ff00ff00ff00"),
    "dark_vertical": ("Dark vertical", "cccccccccccccccc"),
    "dark_horizontal": ("Dark horizontal", "ffff0000ffff0000"),
    "dashed_down": ("Dashed downward diagonal", "0000884422110000"),
    "dashed_up": ("Dashed upward diagonal", "0000112244880000"),
    "dashed_horizontal": ("Dashed horizontal", "f00000000f000000"),
    "dashed_vertical": ("Dashed vertical", "8080808008080808"),
    "small_confetti": ("Small confetti", "8008400210012004"),
    "large_confetti": ("Large confetti", "b130031bd8c00c8d"),
    "zigzag": ("Zigzag", "8142241881422418"),
    "wave": ("Wave", "001825c0001825c0"),
    "diagonal_brick": ("Diagonal brick", "0102040818244281"),
    "brick": ("Horizontal brick", "ff808080ff080808"),
    "weave": ("Weave", "8854224588142251"),
    "plaid": ("Plaid", "aa55aa55f0f0f0f0"),
    "divot": ("Divot", "0010081000800180"),
    "dotted_grid": ("Dotted grid", "aa00800080008000"),
    "dotted_diamond": ("Dotted diamond", "8000220008002200"),
    "shingle": ("Shingle", "038448300c020101"),
    "trellis": ("Trellis", "ff66ff99ff66ff99"),
    "sphere": ("Sphere", "77898f8f7798f8f8"),
    "small_grid": ("Small grid", "ff888888ff888888"),
    "small_checks": ("Small checkerboard", "9966669999666699"),
    "large_checks": ("Large checkerboard", "f0f0f0f00f0f0f0f"),
    "outlined_diamond": ("Outlined diamond", "8244281028448201"),
    "solid_diamond": ("Solid diamond", "10387cfe7c381000"),
}
NAMES = ((SOLID, "Solid color"), *((name, label) for name, (label, _rows) in PATTERNS.items()))


def cell(name: str) -> np.ndarray:
    return np.unpackbits(np.frombuffer(bytes.fromhex(PATTERNS[name][1]), np.uint8)).reshape(8, 8).astype(bool)


def _texel(color: tuple) -> np.ndarray:
    red, green, blue, alpha = color
    return np.array([blue * alpha / 255, green * alpha / 255, red * alpha / 255, alpha], np.float32)


@lru_cache(8)
def _tile(name: str, first: tuple, second: tuple, level: int) -> np.ndarray:
    made = np.where(cell(name)[..., None], _texel(first), _texel(second))
    for _ in range(min(level, 3)):
        made = (made[::2, ::2] + made[1::2, ::2] + made[::2, 1::2] + made[1::2, 1::2]) / 4
    side = len(made)
    out = np.tile((made + 0.5).astype(np.uint8), (TILE // side, TILE // side, 1))
    out.flags.writeable = False
    return out


OWN = "own:"
_own: dict = {}


def picture(name: str) -> Optional[np.ndarray]:
    if name not in _own:
        made = {}
        try:
            from PIL import Image
            with Image.open(name[len(OWN):]) as image:
                texels = np.asarray(image.convert("RGBA"))[..., [2, 1, 0, 3]].astype(np.uint16)
            texels[..., :3] = (texels[..., :3] * texels[..., 3:] + 127) // 255
            made[0] = texels.astype(np.uint8)
        except (OSError, ValueError) as e:
            print(f"[WARNING] skin_maker: pattern {name!a}: {type(e).__name__}: {e}")
        while len(_own) > 40:
            _own.pop(next(iter(_own)))
        _own[name] = made
    return _own[name].get(0)


def known(name) -> bool:
    return isinstance(name, str) and (name == SOLID or name in PATTERNS or name.startswith(OWN) and picture(name) is not None)


def drawn(name: str, first: QColor, second: QColor, key: tuple, level: int = 0) -> Optional[np.ndarray]:
    if not name.startswith(OWN):
        return tile(name, first, second, level)
    whole = picture(name)
    if whole is None:
        return None
    height, width = whole.shape[:2]
    if level and level not in _own[name]:
        from PIL import Image
        small = Image.fromarray(whole, "RGBA").resize((max(1, width >> level), max(1, height >> level)), Image.Resampling.BOX)
        _own[name][level] = np.asarray(small)
    part = _own[name][level]
    rows, columns = (((start * TILE + np.arange(TILE) + 0.5) * (1 << level) % size * have / size).astype(np.intp)
                     for start, size, have in ((key[1], height, part.shape[0]), (key[0], width, part.shape[1])))
    return part[rows[:, None], columns[None]].copy()


def tile(name: str, first: QColor, second: QColor, level: int = 0) -> Optional[np.ndarray]:
    if name not in PATTERNS:
        return None
    return _tile(name, first.getRgb(), second.getRgb(), level)
