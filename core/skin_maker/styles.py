from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from core.skin_maker import depth
from core.skin_maker.blend import MODES, blend
from core.skin_maker.effects import widened
from core.skin_maker.filters import Param
from core.skin_maker.gradients import position
from core.skin_maker.tiles import TILE, premul_value, solid_cell

_KEPT = 512


@dataclass(frozen=True)
class Style:
    label: str
    params: tuple

    def defaults(self) -> dict:
        return {"on": True, **{p.key: p.default for p in self.params}}


def _mode(default: str) -> Param:
    return Param("blend", "Blend mode", default, kind="choice", choices=tuple((name, label) for name, (label, _how) in MODES.items()))


def _color(default: str, label: str = "Color", key: str = "color", when: tuple = ()) -> Param:
    return Param(key, label, default, kind="color", when=when)


def _percent(default: int, label: str = "Opacity", key: str = "opacity", high: int = 100) -> Param:
    return Param(key, label, default, 0, high, unit="%")


def _size(default: float, label: str = "Size", key: str = "size", high: float = 250) -> Param:
    return Param(key, label, default, 0, high, "float", unit="px", curved=True)


_LIGHT = Param("angle", "Angle of the light", 120.0, -180, 180, "angle", unit="°")

def _gradient_params(when: tuple = ()) -> tuple:
    return (_color("#101010", "First color", "from", when), _color("#f0f0f0", "Second color", "to", when),
            Param("form", "Shape", "linear", kind="choice", when=when, choices=(
                ("linear", "Linear"), ("reflected", "Reflected"), ("radial", "Radial"), ("angle", "Angle"), ("diamond", "Diamond"))),
            Param("angle", "Angle", 90.0, -180, 180, "angle", unit="°", when=when), Param("scale", "Scale", 100, 10, 200, unit="%", when=when),
            Param("reverse", "Reverse", False, kind="bool", when=when))


STYLES = {
    "bevel": Style("Bevel and emboss", (
        _percent(100, "Depth", "depth", 1000), _size(12), _size(0, "Soften", "soften", 100), _LIGHT,
        Param("altitude", "Height of the light", 30, 0, 90, unit="°"), _color("#ffffff", "Highlights", "light"),
        _percent(75, "Opacity of the highlights", "light_opacity"), _color("#000000", "Shadows", "dark"),
        _percent(60, "Opacity of the shadows", "dark_opacity"))),
    "stroke": Style("Stroke", (
        _size(4), Param("position", "Position", "outside", kind="choice", choices=(
            ("outside", "Outside"), ("inside", "Inside"), ("center", "Center"))),
        Param("paint", "Fill", "color", kind="choice", choices=(("color", "Color"), ("gradient", "Gradient"))),
        _color("#000000", when=("paint", ("color",))), *_gradient_params(("paint", ("gradient",))), _percent(100), _mode("normal"))),
    "inner_shadow": Style("Inner shadow", (
        _color("#000000"), _percent(50), _LIGHT, _size(8, "Distance", "distance", 1000), _percent(0, "Choke", "spread"), _size(12), _mode("multiply"))),
    "inner_glow": Style("Inner glow", (
        _color("#ffffbe"), _percent(60), Param("source", "From", "edge", kind="choice", choices=(("edge", "The edge"), ("center", "The middle"))),
        _percent(0, "Choke", "spread"), _size(20), _percent(50, "Range", "range"), _mode("screen"))),
    "satin": Style("Satin", (
        _color("#000000"), _percent(50), Param("angle", "Angle", 19.0, -180, 180, "angle", unit="°"), _size(11, "Distance", "distance"), _size(14),
        Param("invert", "Invert", True, kind="bool"), _mode("multiply"))),
    "color_overlay": Style("Color overlay", (_color("#e03030"), _percent(100), _mode("normal"))),
    "gradient_overlay": Style("Gradient overlay", (
        *_gradient_params(), _percent(100), _mode("normal"))),
    "outer_glow": Style("Outer glow", (_color("#ffffbe"), _percent(60), _percent(0, "Spread", "spread"), _size(20),
                                       _percent(50, "Range", "range"), _mode("screen"))),
    "shadow": Style("Drop shadow", (
        _color("#000000"), _percent(60), _LIGHT, _size(12, "Distance", "distance", 1000), _percent(0, "Spread", "spread"), _size(12), _mode("multiply"))),
}


def settings(layer, name: str) -> dict:
    return {**STYLES[name].defaults(), **layer.styles[name]}


def active(layer) -> list:
    return [name for name in STYLES if name in layer.styles and layer.styles[name].get("on", True)] if layer.styles else []


def reach(layer) -> int:
    out = line = 0
    for name in active(layer):
        s = settings(layer, name)
        if name == "stroke" and s["position"] != "inside":
            line = math.ceil(s["size"]) + 2
        elif name == "shadow":
            out = max(out, math.ceil(s["distance"] + s["size"] * 1.5) + 4)
        elif name == "outer_glow":
            out = max(out, math.ceil(s["size"] * 1.5) + 4)
    return out + line


def around(layer) -> int:
    out = reach(layer)
    for name in active(layer):
        s = settings(layer, name)
        out = max(out, math.ceil(s.get("distance", 0) + s.get("size", 0) * 1.5 + s.get("soften", 0) * 1.5) + 4 if name != "gradient_overlay" else 0)
    return out


def forget(layer, area=None) -> bool:
    from core.skin_maker.tiles import tile_rect
    box = layer.drawn.pop("box", None)
    if area is None or box is not None and box != layer.bounds():
        layer.drawn.clear()
        return box is not None
    if box is not None:
        layer.drawn["box"] = box
    more = around(layer) + 2
    area = area.adjusted(-more, -more, more, more)
    for spot in [s for s in layer.drawn if s != "box" and tile_rect(s[1], s[0]).intersects(area)]:
        del layer.drawn[spot]
    return False


def _numbers(color: str) -> tuple:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def _tinted(color, alpha: np.ndarray) -> np.ndarray:
    r, g, b = color if isinstance(color, tuple) else _numbers(color)
    if alpha.dtype != np.uint8:
        return (alpha[..., None] * (np.float32([b, g, r, 255]) * np.float32(257 / 255)) + np.float32(0.5)).astype(np.uint16)
    weight = alpha.astype(np.uint32)
    out = np.empty((*alpha.shape, 4), np.uint8)
    for i, part in enumerate((b, g, r)):
        out[..., i] = (weight * part + 127) // 255
    out[..., 3] = alpha
    return out


def _covered(texels: np.ndarray, cover: np.ndarray) -> np.ndarray:
    if cover.dtype != np.uint8:
        return (depth.as_words(texels) * (cover[..., None] * np.float32(1 / 255)) + np.float32(0.5)).astype(np.uint16)
    return ((texels.astype(np.uint16) * cover[..., None] + 127) // 255).astype(np.uint8)


def _spread(alpha: np.ndarray, by: float) -> np.ndarray:
    if by <= 0:
        return alpha
    return widened(np.minimum(alpha.astype(np.uint16) * 128, 255).astype(np.uint8) if alpha.dtype == np.uint8 else np.minimum(alpha * 128, 255), by)


def _ranged(cover: np.ndarray, s: dict) -> np.ndarray:
    return np.minimum(cover * (100 / max(1, s["range"])), 255).astype(cover.dtype)


def _soft(alpha: np.ndarray, radius: float) -> np.ndarray:
    if radius <= 0.05:
        return alpha
    if alpha.dtype != np.uint8:
        return depth.blurred(alpha, radius)
    from PIL import Image, ImageFilter
    return np.asarray(Image.fromarray(np.ascontiguousarray(alpha), "L").filter(ImageFilter.GaussianBlur(radius)))


def _shifted(alpha: np.ndarray, dx: float, dy: float, outside: int) -> np.ndarray:
    out = np.full(alpha.shape, outside, alpha.dtype)
    dx, dy = round(dx), round(dy)
    height, width = alpha.shape
    if abs(dx) < width and abs(dy) < height:
        out[max(0, dy):height + min(0, dy), max(0, dx):width + min(0, dx)] = alpha[
            max(0, -dy):height - max(0, dy), max(0, -dx):width - max(0, dx)]
    return out


def _alpha_around(layer, key, level, channel, more: int, size: tuple) -> tuple:
    from core.skin_maker.compose import own_tile
    side, bits = TILE + 2 * more, layer.bits
    out = np.zeros((side, side), np.uint8 if bits == 8 else np.float32)
    here, tiles = None, -(-more // TILE)
    last = ((size[0] - 1) >> level) // TILE, ((size[1] - 1) >> level) // TILE
    for dy in range(-tiles, tiles + 1):
        for dx in range(-tiles, tiles + 1):
            spot = key[0] + dx, key[1] + dy
            if not (0 <= spot[0] <= last[0] and 0 <= spot[1] <= last[1]):
                continue
            tile = own_tile(layer, spot, level, channel)
            if tile is None:
                continue
            tile = depth.with_bits(tile, bits)
            if not dx and not dy:
                here = tile
            x, y = more + dx * TILE, more + dy * TILE
            x0, y0, x1, y1 = max(0, x), max(0, y), min(side, x + TILE), min(side, y + TILE)
            out[y0:y1, x0:x1] = depth.worked(tile[y0 - y:y1 - y, x0 - x:x1 - x, 3])
    return here, out


def _size_of(layer) -> tuple:
    found = getattr(layer, "surface", None) or layer
    if hasattr(found, "width"):
        return found.width, found.height
    for child in getattr(layer, "children", ()):
        size = _size_of(child)
        if size != (0, 0):
            return size
    return 0, 0


def _gradient(layer, s: dict, key: tuple, level: int, more: float = 0) -> np.ndarray:
    box = layer.drawn.get("box")
    if box is None:
        box = layer.drawn["box"] = layer.bounds()
    at = (np.arange(TILE, dtype=np.float32) + 0.5) * (1 << level)
    x, y = np.meshgrid(at + key[0] * (TILE << level) - box.x() - box.width() / 2, at + key[1] * (TILE << level) - box.y() - box.height() / 2)
    turn, scale = math.radians(s["angle"]), max(0.01, s["scale"] / 100)
    c, si = math.cos(turn), -math.sin(turn)
    half = max(1.0, (abs((box.width() + 2 * more) * c) + abs((box.height() + 2 * more) * si)) / 2 * scale)
    along, across = (x * c + y * si) / half, (y * c - x * si) / half
    t = np.clip(along / 2 + 0.5 if s["form"] == "linear" else position(s["form"], along, across), 0, 1)
    if s["reverse"]:
        t = 1 - t
    stops = ((0.0, s["from"]), (1.0, s["to"]))
    if s.get("stops") and s["stops"][0][1] == s["from"] and s["stops"][-1][1] == s["to"]:
        stops = s["stops"]
    parts = np.array([_numbers(color)[::-1] for _at, color in stops], np.float32)
    if layer.bits > 8:
        out = np.full((TILE, TILE, 4), 65535, np.uint16)
        for i in range(3):
            out[..., i] = np.interp(t, [at for at, _color in stops], parts[:, i]) * 257 + 0.5
        return out
    out = np.full((TILE, TILE, 4), 255, np.uint8)
    for i in range(3):
        out[..., i] = np.interp(t, [at for at, _color in stops], parts[:, i]) + 0.5
    return out


def _bevel(alpha: np.ndarray, s: dict, scale: float) -> np.ndarray:
    height = _soft(alpha, max(0.6, s["size"] * scale / 2)).astype(np.float32) / 255
    steep = s["depth"] / 100 * max(1.0, s["size"] * scale)
    gx, gy = np.zeros_like(height), np.zeros_like(height)
    gx[:, 1:-1], gy[1:-1] = (height[:, 2:] - height[:, :-2]) * steep / 2, (height[2:] - height[:-2]) * steep / 2
    turn, up = math.radians(s["angle"]), math.radians(s["altitude"])
    toward = -gx * math.cos(up) * math.cos(turn) + gy * math.cos(up) * math.sin(turn) + math.sin(up)
    lit = toward / np.sqrt(gx * gx + gy * gy + 1) - math.sin(up)
    lit = np.where(lit > 0, lit / max(0.05, 1 - math.sin(up)), lit / (1 + math.sin(up)))
    if s["soften"]:
        lit = _soft((lit * 127 + 128).clip(0, 255).astype(alpha.dtype), s["soften"] * scale / 2).astype(np.float32) / 127 - 128 / 127
    return lit


def drawn(layer, clipped: list, key: tuple, level: int, channel: str) -> list:
    spot = (level, key, channel)
    if spot in layer.drawn:
        layer.drawn.move_to_end(spot)
        return layer.drawn[spot]
    out = layer.drawn[spot] = _drawn(layer, clipped, key, level, channel)
    if "box" in layer.drawn:
        layer.drawn.move_to_end("box")
    while len(layer.drawn) > _KEPT:
        layer.drawn.popitem(last=False)
    return out


def _drawn(layer, clipped, key, level, channel) -> list:
    scale = 1 / (1 << level)
    names = active(layer)
    more = math.ceil(around(layer) * scale) + 1
    here, alpha = _alpha_around(layer, key, level, channel, more, _size_of(layer))
    if not alpha.any():
        return []
    middle = np.s_[more:more + TILE, more:more + TILE]
    inner = alpha[middle]
    out = []
    solid = int(inner.min()) == 255
    fine = alpha.dtype != np.uint8
    left = 255 - (np.clip((inner - 230) * 10, 0, 255) if fine else np.clip((inner.astype(np.int16) - 230) * 10, 0, 255).astype(np.uint16))

    def under(cover: np.ndarray, s: dict, texels=None):
        if cover.any():
            cover = cover * left / np.float32(255) if fine else (cover.astype(np.uint16) * left // 255).astype(np.uint8)
            out.append((_tinted(s["color"], cover) if texels is None else _covered(texels, cover), s["blend"], s["opacity"] / 100))
    stroke = settings(layer, "stroke") if "stroke" in names else None
    painted = None
    if stroke is not None and stroke["paint"] == "gradient":
        painted = _gradient(layer, stroke, key, level, {"inside": 0, "center": 0.5}.get(stroke["position"], 1) * stroke["size"])
    line = None
    if stroke is not None and stroke["position"] != "inside" and not solid:
        line = widened(alpha, stroke["size"] * scale / (2 if stroke["position"] == "center" else 1))
    cast = alpha if line is None else line
    if "shadow" in names and not solid:
        s = settings(layer, "shadow")
        turn, far, size, spread = math.radians(s["angle"]), s["distance"] * scale, s["size"] * scale, s["spread"] / 100
        wide = _spread(cast, size * spread)
        under(_soft(_shifted(wide, -math.cos(turn) * far, math.sin(turn) * far, 0), size * (1 - spread) * 0.45)[middle], s)
    if "outer_glow" in names and not solid:
        s = settings(layer, "outer_glow")
        size, spread = s["size"] * scale, s["spread"] / 100
        wide = _spread(cast, size * spread)
        under(_ranged(_soft(wide, size * (1 - spread) * 0.45)[middle], s), s)
    if line is not None:
        under(line[middle], stroke, painted)
    if here is None:
        return out
    from core.skin_maker.compose import with_clipped
    apart = layer.fill < 1 or layer.mode not in ("normal", "pass", "dissolve")
    late = not apart and any(name.endswith("_overlay") for name in names)
    tile = here if late or not clipped else with_clipped(here, clipped, key, level, channel)
    if tile is here or not tile.flags.writeable:
        tile = tile.copy()
    if apart:
        out.append((tile, None, 1.0))

    def inside(texels: np.ndarray, mode: str, opacity: float):
        if apart:
            out.append((_covered(texels, inner), mode, opacity))
        else:
            blend(tile, texels, mode, opacity, True, (key[0] * TILE, key[1] * TILE))
    if "gradient_overlay" in names:
        s = settings(layer, "gradient_overlay")
        inside(_gradient(layer, s, key, level), s["blend"], s["opacity"] / 100)
    if "color_overlay" in names:
        s = settings(layer, "color_overlay")
        bits = layer.bits
        inside(solid_cell(depth.color(premul_value((*_numbers(s["color"]), 255)), bits), 4, bits).array(),
               s["blend"], s["opacity"] / 100)
    if "satin" in names:
        s = settings(layer, "satin")
        turn, far = math.radians(s["angle"]), s["distance"] * scale
        dx, dy, soft = math.cos(turn) * far, -math.sin(turn) * far, _soft(alpha, s["size"] * scale / 2)
        cover = np.abs(_shifted(soft, dx, dy, 0).astype(np.float32 if fine else np.int16) - _shifted(soft, -dx, -dy, 0)).astype(alpha.dtype)[middle]
        inside(_tinted(s["color"], 255 - cover if s["invert"] else cover), s["blend"], s["opacity"] / 100)
    if clipped and late:
        tile = with_clipped(tile, clipped, key, level, channel)
    if "inner_glow" in names:
        s = settings(layer, "inner_glow")
        size, spread = s["size"] * scale, s["spread"] / 100
        cover = _soft(_spread(255 - alpha, size * spread), size * (1 - spread) * 0.45)[middle]
        inside(_tinted(s["color"], _ranged(255 - cover if s["source"] == "center" else cover, s)), s["blend"], s["opacity"] / 100)
    if "inner_shadow" in names:
        s = settings(layer, "inner_shadow")
        turn, far, size, spread = math.radians(s["angle"]), s["distance"] * scale, s["size"] * scale, s["spread"] / 100
        cover = _spread(255 - alpha, size * spread)
        cover = _soft(_shifted(cover, -math.cos(turn) * far, math.sin(turn) * far, 255), size * (1 - spread) * 0.45)[middle]
        inside(_tinted(s["color"], cover), s["blend"], s["opacity"] / 100)
    if "bevel" in names:
        s = settings(layer, "bevel")
        lit = _bevel(alpha, s, scale)[middle]
        for color, part, mode, opacity in ((s["light"], lit, "screen", s["light_opacity"]), (s["dark"], -lit, "multiply", s["dark_opacity"])):
            inside(_tinted(color, (np.clip(part, 0, 1) * 255).astype(alpha.dtype)), mode, opacity / 100)
    if stroke is not None and stroke["position"] != "outside":
        wide = stroke["size"] * scale / (2 if stroke["position"] == "center" else 1)
        cover = 255 - widened(alpha, -wide)[middle]
        inside(_tinted(stroke["color"], cover) if painted is None else _covered(painted, cover), stroke["blend"], stroke["opacity"] / 100)
    if not apart:
        out.append((tile, None, 1.0))
    return out


__all__ = ["STYLES", "Style", "active", "around", "drawn", "forget", "reach", "settings"]
