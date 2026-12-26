from __future__ import annotations

import math
import os
import re
from typing import Optional

import numpy as np

SIDE = 256
MOST = 1024


def _axes() -> tuple:
    y, x = np.mgrid[0:SIDE, 0:SIDE].astype(np.float32)
    return (x + 0.5) / SIDE * 2 - 1, (y + 0.5) / SIDE * 2 - 1


def _clouds(seed: int, cells: int, octaves: int = 3) -> np.ndarray:
    from PIL import Image
    rng = np.random.default_rng(seed)
    out, weight = np.zeros((SIDE, SIDE), np.float32), 0.0
    for i in range(octaves):
        small = rng.random((cells << i, cells << i), np.float32)
        out += np.asarray(Image.fromarray(small, "F").resize((SIDE, SIDE), Image.Resampling.BICUBIC)) / (1 << i)
        weight += 1 / (1 << i)
    return out / weight


def _square() -> np.ndarray:
    x, y = _axes()
    return np.clip((0.98 - np.maximum(np.abs(x), np.abs(y))) * SIDE / 2, 0, 1)


def _spray() -> np.ndarray:
    x, y = _axes()
    chance = np.random.default_rng(3).random((SIDE, SIDE), np.float32)
    return (chance < 0.42 * np.clip(1 - np.hypot(x, y), 0, 1) ** 1.1).astype(np.float32)


def _chalk() -> np.ndarray:
    x, y = _axes()
    round_ = np.clip((0.97 - np.hypot(x, y)) * 14, 0, 1)
    return round_ * np.clip((_clouds(11, 40, 2) * 0.75 + _clouds(12, 7) * 0.45 - 0.5) * 5, 0, 1)


def _bristles() -> np.ndarray:
    x, y = _axes()
    rng = np.random.default_rng(5)
    out = np.zeros((SIDE, SIDE), np.float32)
    for _ in range(150):
        turn, far, size = rng.random() * 2 * math.pi, math.sqrt(rng.random()) * 0.92, 0.012 + rng.random() * 0.03
        spot = np.hypot(x - math.cos(turn) * far, y - math.sin(turn) * far)
        out = np.maximum(out, np.clip((size - spot) * SIDE / 2 + 0.5, 0, 1) * (0.45 + 0.55 * rng.random()))
    return out


def _splatter() -> np.ndarray:
    x, y = _axes()
    rng = np.random.default_rng(8)
    turn = np.arctan2(y, x)
    edge = 0.42 + sum(math.sqrt(0.02 / k) * 0.55 * np.sin(k * turn + rng.random() * 6.3) for k in (3, 5, 8, 13))
    out = np.clip((edge - np.hypot(x, y)) * SIDE / 3, 0, 1)
    for _ in range(46):
        way, far = rng.random() * 2 * math.pi, 0.5 + rng.random() * 0.46
        size = 0.09 * (1.02 - far) + 0.007
        spot = np.hypot(x - math.cos(way) * far, y - math.sin(way) * far)
        out = np.maximum(out, np.clip((size - spot) * SIDE / 2 + 0.5, 0, 1))
    return out


def _dry() -> np.ndarray:
    x, y = _axes()
    streaks = np.repeat(np.random.default_rng(21).random((SIDE // 3 + 1, 1), np.float32), 3, 0)[:SIDE]
    inside = np.clip((0.95 - np.abs(y)) * 20, 0, 1) * np.clip((0.35 - np.abs(x)) * 12, 0, 1)
    return inside * np.clip(streaks * 1.5 - 0.35 + (_clouds(22, 24, 2) - 0.5), 0, 1)


ROUND = "round"
MADE = {ROUND: ("Round", None), "square": ("Square", _square), "spray": ("Spray", _spray), "chalk": ("Chalk", _chalk),
        "bristles": ("Bristles", _bristles), "splatter": ("Splatter", _splatter), "dry": ("Dry brush", _dry)}
_pictures: dict = {}
folder = ""
OWN = "own:"


def names(folder: str = "") -> list:
    out = [(name, label, False) for name, (label, _make) in MADE.items()]
    if folder and os.path.isdir(folder):
        for entry in sorted(os.listdir(folder), key=str.lower):
            if entry.lower().endswith(".png"):
                out.append((OWN + os.path.join(folder, entry), entry[:-4], True))
    return out


def _all(name: str) -> list:
    if name not in _pictures:
        made = []
        if name.startswith(OWN):
            try:
                from PIL import Image
                with Image.open(name[len(OWN):]) as image:
                    many = max(1, int(image.info.get("frames", 1)))
                    sheet = np.asarray(image if image.mode in ("L", "RGBA") else image.convert("L"))
                made = [np.ascontiguousarray(part) for part in np.split(sheet[:len(sheet) // many * many], many)]
            except (OSError, ValueError) as e:
                print(f"[WARNING] skin_maker: brush {name}: {type(e).__name__}: {e}")
        elif name in MADE and MADE[name][1] is not None:
            made = [(np.clip(MADE[name][1](), 0, 1) * 255 + 0.5).astype(np.uint8)]
        _pictures[name] = made
        while sum(p.nbytes for all_ in _pictures.values() for p in all_) > 256 << 20 and len(_pictures) > 1:
            _pictures.pop(next(iter(_pictures)))
    return _pictures[name]


def count(name: str) -> int:
    return max(1, len(_all(name)))


def colored(name: str) -> bool:
    made = _all(name)
    return bool(made) and made[0].ndim == 3


def picture(name: str, number: int = 0) -> Optional[np.ndarray]:
    made = _all(name)
    if not made:
        return None
    one = made[number % len(made)]
    return one if one.ndim == 2 else one[..., 3]


def placed(name: str, size: float, angle: float, roundness: float, number: int = 0, colors: bool = False) -> np.ndarray:
    from PIL import Image
    if colors:
        made = _all(name)[number % count(name)]
        source = Image.fromarray((made[..., [2, 1, 0, 3]] * np.where([True, True, True, False], made[..., 3:] / 255.0, 1.0) + 0.5).astype(np.uint8), "RGBA")
    else:
        source = Image.fromarray(picture(name, number), "L")
    longest = max(source.size)
    turn = math.radians(angle)
    half = max(1, math.ceil(size / 2 * (abs(math.cos(turn)) + abs(math.sin(turn)))) + 1)
    side = 2 * half + 1
    scale = size / longest
    while scale < 0.5 and min(source.size) > 8:
        source = source.resize((max(1, source.width // 2), max(1, source.height // 2)), Image.Resampling.BOX)
        scale *= 2
    c, s, squeeze = math.cos(turn) / scale, math.sin(turn) / scale, max(0.02, roundness)
    mx, my = source.width / 2, source.height / 2
    a, b, d, e = c, s, -s / squeeze, c / squeeze
    middle = half + 0.5
    made = source.transform((side, side), Image.Transform.AFFINE, (a, b, mx - a * middle - b * middle, d, e, my - d * middle - e * middle),
                            Image.Resampling.BILINEAR)
    return np.asarray(made) if colors else np.asarray(made, np.float32) / 255


def keep(folder: str, name: str, coverage: np.ndarray) -> str:
    from PIL import Image
    os.makedirs(folder, exist_ok=True)
    rows, columns = np.flatnonzero(coverage.any(1)), np.flatnonzero(coverage.any(0))
    if not len(rows):
        raise ValueError("nothing in it")
    made = Image.fromarray(np.ascontiguousarray(coverage[rows[0]:rows[-1] + 1, columns[0]:columns[-1] + 1]), "L")
    if max(made.size) > MOST:
        made.thumbnail((MOST, MOST), Image.Resampling.LANCZOS)
    side = max(made.size)
    whole = Image.new("L", (side, side))
    whole.paste(made, ((side - made.width) // 2, (side - made.height) // 2))
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", name).strip(" .")[:60] or "Brush"
    path, number = os.path.join(folder, stem + ".png"), 2
    while os.path.exists(path):
        path, number = os.path.join(folder, f"{stem} {number}.png"), number + 1
    whole.save(path, "PNG")
    return OWN + path


def forget(name: str) -> None:
    _pictures.pop(name, None)
    if name.startswith(OWN) and os.path.isfile(name[len(OWN):]):
        os.remove(name[len(OWN):])


__all__ = ["MADE", "OWN", "ROUND", "colored", "count", "forget", "keep", "names", "picture", "placed"]
