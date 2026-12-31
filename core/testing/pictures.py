from __future__ import annotations

import os

_SMALL = 240, 135
_LIMITS = {"windows": ((100, 0.01), (20, 0.25)), "picture": ((60, 0.012), (20, 0.08))}
_LIMIT = (60, 0.007), (20, 0.08)
_YELLOW = 0.65


def keep(source: str, target: str) -> None:
    from PIL import Image
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with Image.open(source) as picture:
        picture.convert("RGB").save(target + ".part", "JPEG", quality=90, subsampling=0)
    os.replace(target + ".part", target)


def _small(path: str):
    import numpy as np
    from PIL import Image
    with Image.open(path) as picture:
        return np.asarray(picture.convert("RGB").resize(_SMALL, Image.Resampling.BOX), np.int16)


def _vehicle(pixels):
    import numpy as np
    return np.abs(pixels - pixels[0, 0]).max(axis=2) > 10


def _apart(a, b):
    import numpy as np
    wide = np.pad(b, ((1, 1), (1, 1), (0, 0)), "edge")
    around = np.stack([wide[y:y + b.shape[0], x:x + b.shape[1]] for y in range(3) for x in range(3)])
    return np.maximum(a - around.max(axis=0), around.min(axis=0) - a).max(axis=2)


def _yellow(path: str) -> float:
    import numpy as np
    from PIL import Image
    with Image.open(path) as picture:
        pixels = np.asarray(picture.convert("RGB").resize((480, 270), Image.Resampling.BOX), np.int16)
    r, g, b = pixels[..., 0], pixels[..., 1], pixels[..., 2]
    yellow = (r > 50) & (b < 0.65 * r) & (g - b > 0.58 * (r - b)) & (g - b < 1.03 * (r - b))
    return float(yellow.sum() / max(1, _vehicle(pixels).sum()))


def same(one: str, other: str, kind: str = "") -> bool:
    import numpy as np
    a, b = _small(one), _small(other)
    seen = max(1, (_vehicle(a) | _vehicle(b)).sum())
    apart = np.maximum(_apart(a, b), _apart(b, a))
    if kind == "windows":
        less, more = sorted((_yellow(one), _yellow(other)))
        if less < _YELLOW * more:
            return False
    return all((apart > much).sum() / seen <= share for much, share in _LIMITS.get(kind, _LIMIT))


_COLOURS = {
    "colors": {"orange": (8, 38, 0.6), "green": (95, 155, 0.5), "violet": (240, 290, 0.4)},
    "windows": {"yellow": (38, 62, 0.55)},
    "glow": {"orange": (5, 35, 0.6)},
}
_MANY = {"picture": 5, "layer": 3}
_HUE_ENOUGH = 0.004
_ENOUGH = {"windows": 0.001}
_GREY = {"windows", "layer"}
_GREY_ENOUGH = 0.1


def missing_colours(kind: str, files: list) -> list:
    import numpy as np
    if not files or kind not in _COLOURS and kind not in _MANY:
        return []
    parts = []
    for path in files:
        pixels = _small(path)
        parts.append(pixels[_vehicle(pixels)])
    rgb = np.concatenate(parts).astype(np.float32) / 255
    if not len(rgb):
        return ["the vehicle"]
    high, low = rgb.max(axis=1), rgb.min(axis=1)
    span = np.maximum(high - low, 1e-6)
    r, g, b = rgb.T
    hue = np.where(high == r, ((g - b) / span) % 6, np.where(high == g, (b - r) / span + 2, (r - g) / span + 4)) * 60
    strong = np.where(high > 0.2, span / np.maximum(high, 1e-6), 0)
    lost = []
    if kind in _GREY and ((span < 0.16 * high) & (high > 0.3)).mean() < _GREY_ENOUGH:
        lost.append("the grey of the body")
    if kind in _MANY:
        found = np.bincount((hue[strong > 0.2] // 30).astype(int) % 12, minlength=12) / len(rgb)
        if (found > _HUE_ENOUGH).sum() < _MANY[kind]:
            lost.append("its many colours")
    return lost + [name for name, (start, stop, least) in _COLOURS.get(kind, {}).items()
                   if ((hue >= start) & (hue <= stop) & (strong >= least)).mean() < _ENOUGH.get(kind, 0.008)]
