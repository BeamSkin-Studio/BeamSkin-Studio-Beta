from __future__ import annotations

import math
import re
import struct
import sys
import zlib
from typing import Callable, Optional
from xml.sax.saxutils import unescape

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QTransform

from core.skin_maker import gradients, inside, styles
from core.skin_maker import depth as deep
from core.skin_maker.blend import MODES
from core.skin_maker.foreign import INFO, info_from
from core.skin_maker.layers import AdjustLayer, GroupLayer, Layer, MaskLayer, PixelLayer, VectorLayer
from core.skin_maker.tiles import MAX_SIDE, Surface, keys_in, premultiplied

_MODES = {b"pass": "pass", b"norm": "normal", b"diss": "dissolve", b"dark": "darken", b"mul ": "multiply", b"idiv": "color_burn",
          b"lbrn": "linear_burn", b"dkCl": "darker_color", b"lite": "lighten", b"scrn": "screen", b"div ": "color_dodge", b"lddg": "add",
          b"lgCl": "lighter_color", b"over": "overlay", b"sLit": "soft_light", b"hLit": "hard_light", b"vLit": "vivid_light",
          b"lLit": "linear_light", b"pLit": "pin_light", b"hMix": "hard_mix", b"diff": "difference", b"smud": "exclusion",
          b"fsub": "subtract", b"fdiv": "divide", b"hue ": "hue", b"sat ": "saturation", b"colr": "color", b"lum ": "luminosity"}
_LONG_MODES = {"Nrml": "normal", "Dslv": "dissolve", "Drkn": "darken", "Mltp": "multiply", "CBrn": "color_burn", "linearBurn": "linear_burn",
               "darkerColor": "darker_color", "Lghn": "lighten", "Scrn": "screen", "CDdg": "color_dodge", "linearDodge": "add",
               "lighterColor": "lighter_color", "Ovrl": "overlay", "SftL": "soft_light", "HrdL": "hard_light", "vividLight": "vivid_light",
               "linearLight": "linear_light", "pinLight": "pin_light", "hardMix": "hard_mix", "Dfrn": "difference", "Xclu": "exclusion",
               "blendSubtraction": "subtract", "blendDivide": "divide", "H   ": "hue", "Strt": "saturation", "Clr ": "color", "Lmns": "luminosity"}
_WIDE = {b"LMsk", b"Lr16", b"Lr32", b"Layr", b"Mt16", b"Mt32", b"Mtrn", b"Alph", b"FMsk", b"lnk2", b"FEid", b"FXid", b"PxSD"}
_UNKNOWN = {b"clrL", b"PtFl", b"GdFl"}
_FORMS = {"Lnr ": "linear", "Rdl ": "radial", "Angl": "angle", "Rflc": "reflected", "Dmnd": "diamond"}
_GREY, _INDEXED, _RGB, _CMYK = 1, 2, 3, 4


class Damaged(ValueError):
    pass


class Unfamiliar(Damaged):
    pass


class _Reader:
    def __init__(self, data, at: int = 0, end: Optional[int] = None):
        self.data, self.at, self.end = data, at, len(data) if end is None else end

    def take(self, count: int):
        if count < 0 or self.at + count > self.end:
            raise Damaged("the file ends too early")
        self.at += count
        return self.data[self.at - count:self.at]

    def one(self, form: str):
        return struct.unpack(">" + form, self.take(struct.calcsize(">" + form)))[0]

    def several(self, form: str) -> tuple:
        return struct.unpack(">" + form, self.take(struct.calcsize(">" + form)))

    def part(self, length: int) -> "_Reader":
        self.take(length)
        return _Reader(self.data, self.at - length, self.at)

    @property
    def left(self) -> int:
        return self.end - self.at


class _Record:

    def __init__(self):
        self.box, self.channels, self.mode, self.opacity, self.clip, self.flags = (0, 0, 0, 0), [], b"norm", 255, False, 0
        self.name, self.extras, self.mask, self.texels = "", {}, None, {}
        self.density, self.feather, self.path = 1.0, 0.0, None


def _descriptor(r: _Reader) -> dict:
    def text() -> str:
        return bytes(r.take(2 * r.one("I"))).decode("utf-16-be", "replace").rstrip("\0")

    def name() -> str:
        length = r.one("I")
        return bytes(r.take(length or 4)).decode("latin-1")

    def value():
        kind = bytes(r.take(4))
        if kind in (b"Objc", b"GlbO"):
            return _descriptor(r)
        if kind == b"VlLs":
            return [value() for _ in range(r.one("I"))]
        if kind == b"doub":
            return r.one("d")
        if kind == b"UntF":
            r.take(4)
            return r.one("d")
        if kind == b"UnFl":
            r.take(4)
            return list(r.several(f"{r.one('I')}d"))
        if kind == b"TEXT":
            return text()
        if kind == b"enum":
            name()
            return name()
        if kind == b"long":
            return r.one("i")
        if kind == b"comp":
            return r.one("q")
        if kind == b"bool":
            return bool(r.one("B"))
        if kind in (b"type", b"GlbC"):
            text()
            return name()
        if kind == b"ObAr":
            r.take(4)
            return _descriptor(r)
        if kind in (b"alis", b"tdta", b"Pth "):
            return bytes(r.take(r.one("I")))
        raise Damaged(f"unknown setting {kind!r}")
    text()
    name()
    return {name(): value() for _ in range(r.one("I"))}


def _color(d: dict, default: str = "#000000") -> str:
    c = d.get("Clr ")
    if not isinstance(c, dict):
        return default
    parts = [c.get(key) for key in ("Rd  ", "Grn ", "Bl  ")]
    if None in parts:
        parts = [c["Gry "] * -2.55 + 255] * 3 if "Gry " in c else None
    return default if parts is None else "#" + "".join(f"{min(255, max(0, round(v))):02x}" for v in parts)


def _mode(name: str) -> str:
    if name in _LONG_MODES:
        return _LONG_MODES[name]
    name = "".join("_" + c.lower() if c.isupper() else c for c in name)
    return "add" if name == "lddg" else name if name in MODES else "normal"


def _styles(data, light: float) -> dict:
    r = _Reader(data)
    r.take(8)
    return styles_of(_descriptor(r), light)


def styles_of(found: dict, light: float) -> dict:
    if not found.get("masterFXSwitch", True):
        return {}
    out = {}

    def taken(key: str, several: str, name: str, more: Callable) -> None:
        d = next((d for d in (found.get(key), *found.get(several, ())) if isinstance(d, dict) and d.get("enab")), None)
        if d is None:
            return
        values = {"opacity": round(d.get("Opct", 100)), "blend": _mode(d.get("Md  ", "Nrml")), **more(d)}
        known = styles.STYLES[name].defaults()
        out[name] = {**known, **{k: v for k, v in values.items() if k in known or k == "stops"}, "on": True}

    def angle(d) -> float:
        turned = light if d.get("uglg") else d.get("lagl", 120.0)
        return float((turned + 180) % 360 - 180)

    def shadow(d) -> dict:
        return {"color": _color(d), "angle": angle(d), "distance": d.get("Dstn", 0), "spread": round(d.get("Ckmt", 0)),
                "size": d.get("blur", 0)}

    def glow(d) -> dict:
        return {"color": _color(d, "#ffffbe"), "spread": round(d.get("Ckmt", 0)), "size": d.get("blur", 0),
                "range": min(100, max(1, round(d.get("Inpr", 50)))), "source": "center" if d.get("glwS") == "SrcC" else "edge"}

    def line(d) -> dict:
        fill = {"paint": "gradient", **gradient(d)} if d.get("PntT") == "GrFl" else {"color": _color(d)}
        return {**fill, "size": d.get("Sz  ", 3),
                "position": {"InsF": "inside", "CtrF": "center"}.get(d.get("Styl"), "outside")}

    def gradient(d) -> dict:
        stops = sorted((min(1.0, s.get("Lctn", 0) / 4096), _color(s)) for s in d.get("Grad", {}).get("Clrs", []) if isinstance(s, dict))
        ends = {"from": stops[0][1], "to": stops[-1][1], "stops": stops} if len(stops) > 1 else {}
        return {**ends, "form": _FORMS.get(d.get("Type"), "linear"), "angle": float((d.get("Angl", 90.0) + 180) % 360 - 180),
                "scale": min(200, max(10, round(d.get("Scl ", 100)))), "reverse": bool(d.get("Rvrs"))}

    def bevel(d) -> dict:
        return {"depth": round(d.get("srgR", 100)), "size": d.get("blur", 5), "soften": d.get("Sftn", 0), "angle": angle(d),
                "altitude": round(d.get("Lald", 30)), "light": _color({"Clr ": d.get("hglC")}, "#ffffff"), "dark": _color({"Clr ": d.get("sdwC")}),
                "light_opacity": round(d.get("hglO", 75)), "dark_opacity": round(d.get("sdwO", 75))}
    def satin(d) -> dict:
        return {"color": _color(d), "angle": angle({"lagl": d.get("lagl", 19.0)}), "distance": d.get("Dstn", 11), "size": d.get("blur", 14),
                "invert": bool(d.get("Invr", True))}
    for key, several, name, more in (
            ("DrSh", "dropShadowMulti", "shadow", shadow), ("IrSh", "innerShadowMulti", "inner_shadow", shadow), ("OrGl", "", "outer_glow", glow),
            ("IrGl", "", "inner_glow", glow), ("FrFX", "frameFXMulti", "stroke", line), ("ChFX", "", "satin", satin), ("ebbl", "", "bevel", bevel),
            ("SoFi", "solidFillMulti", "color_overlay", lambda d: {"color": _color(d)}), ("GrFl", "gradientFillMulti", "gradient_overlay", gradient)):
        taken(key, several, name, more)
    return out


def _outline(data, width: int, height: int) -> Optional[QPainterPath]:
    r = _Reader(data)
    _version, flags = r.several("II")
    if flags & 4:
        return None
    everything = QPainterPath()
    everything.addRect(-width, -height, 3 * width, 3 * height)
    whole = _path(r, width, height, everything)
    return everything.subtracted(whole) if flags & 1 else whole


def _path(r: _Reader, width: int, height: int, everything: Optional[QPainterPath] = None) -> QPainterPath:
    whole, knots, close, how, fills = QPainterPath(), [], True, 1, False

    def finish():
        nonlocal whole
        if not knots:
            return
        part = QPainterPath(knots[0][1])
        for a, b in zip(knots, knots[1:] + knots[:1] if close else knots[1:]):
            part.cubicTo(a[2], b[0], b[1])
        if everything is None:
            if close:
                part.closeSubpath()
            whole.addPath(part)
            knots.clear()
            return
        part.closeSubpath()
        whole = {0: lambda: whole.united(part).subtracted(whole.intersected(part)), 2: lambda: whole.subtracted(part),
                 3: lambda: whole.intersected(part)}.get(how, lambda: whole.united(part))()
        knots.clear()
    while r.left >= 26:
        kind, record = r.one("H"), r.part(24)
        if kind in (0, 3):
            finish()
            close = kind == 0
            record.take(2)
            how = record.one("H")
        elif kind in (1, 2, 4, 5):
            spots = [v / (1 << 24) for v in record.several("6i")]
            knots.append([QPointF(x * width, y * height) for y, x in zip(spots[::2], spots[1::2])])
        elif kind == 8:
            fills = bool(record.one("H"))
            whole = everything if fills and everything is not None else whole
    finish()
    return whole


def _filled(path: QPainterPath, width: int, height: int) -> np.ndarray:
    image = QImage(width, height, QImage.Format.Format_Grayscale8)
    if image.isNull():
        raise Damaged("no memory")
    image.fill(0)
    with QPainter(image) as p:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillPath(path, Qt.GlobalColor.white)
    return np.frombuffer(image.constBits(), np.uint8).reshape(height, image.bytesPerLine())[:, :width].copy()


def _gradient_fill(data, width: int, height: int, box=None, bits: int = 8) -> Surface:
    r = _Reader(data)
    r.take(4)
    d = _descriptor(r)
    colors, clear = (sorted((min(1.0, stop.get("Lctn", 0) / 4096), stop) for stop in d["Grad"].get(key, [])) for key in ("Clrs", "Trns"))
    if not colors:
        raise Damaged("a gradient of noise")
    parts = [[(at, QColor(_color(stop))) for at, stop in colors], [(at, stop.get("Opct", 100) / 100) for at, stop in clear] or [(0.0, 1.0)]]
    stops = []
    for at in sorted({at for part in parts for at, _v in part} | {0.0, 1.0}):
        red, green, blue = (np.interp(at, [p for p, _c in parts[0]], [getattr(c, name)() for _p, c in parts[0]]) for name in ("redF", "greenF", "blueF"))
        stops.append((at, QColor.fromRgbF(red, green, blue, float(np.interp(at, *zip(*parts[1]))))))
    if d.get("Rvrs"):
        stops = [(1 - at, color) for at, color in reversed(stops)]
    turn, form, off = math.radians(d.get("Angl", 0.0)), _FORMS.get(d.get("Type"), "linear"), d.get("Ofst", {})
    c, s = math.cos(turn), -math.sin(turn)
    left, top, across, down = (0, 0, width, height) if box is None else box.getRect()
    half = max(1.0, (abs(across * c) + abs(down * s)) / 2 * d.get("Scl ", 100.0) / 100)
    middle = QPointF(left + across * (0.5 + off.get("Hrzn", 0) / 100), top + down * (0.5 + off.get("Vrtc", 0) / 100))
    end = middle + QPointF(c * half, s * half)
    start = middle - QPointF(c * half, s * half) if form == "linear" else middle
    surface, table = Surface(width, height, 4, bits), gradients.table(stops)
    for key in keys_in(QRect(0, 0, width, height)):
        surface.put(key, gradients.drawn(form, start, end, table, key, 0, grain=bool(d.get("Dthr")), bits=bits))
    return surface


def _plain_color(space: int, parts: tuple) -> str:
    if space == 7:
        light, a, b = parts[0] / 100, *(v / 100 for v in struct.unpack(">2h", struct.pack(">2H", *parts[1:3])))
        y = (light + 16) / 116
        x, y, z = (white * (t ** 3 if t > 6 / 29 else (t - 4 / 29) * 0.12842) for white, t in zip((0.9642, 1.0, 0.8249), (y + a / 500, y, y - b / 200)))
        linear = (3.1339 * x - 1.6169 * y - 0.4906 * z, -0.9788 * x + 1.9161 * y + 0.0335 * z, 0.0719 * x - 0.2290 * y + 1.4052 * z)
        rgb = [255 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055) for v in linear]
    elif space == 8:
        rgb = [255 - parts[0] * 0.0255] * 3
    else:
        rgb = [v / 257 for v in parts[:3]]
    return "#" + "".join(f"{min(255, max(0, round(v))):02x}" for v in rgb)


def _adjustment(extras: dict) -> Optional[tuple]:
    if b"nvrt" in extras:
        return "invert", {}
    if b"post" in extras:
        return "posterize", {"steps": min(64, max(2, _Reader(extras[b"post"]).one("H")))}
    if b"thrs" in extras:
        return "threshold", {"level": min(255, max(1, _Reader(extras[b"thrs"]).one("H")))}
    if b"CgEd" in extras:
        r = _Reader(extras[b"CgEd"])
        r.take(4)
        d = _descriptor(r)
        return "brightness_contrast", {"brightness": round(min(150, max(-150, d.get("Brgh", 0)))), "contrast": round(min(100, max(-100, d.get("Cntr", 0)))),
                                       "legacy": bool(d.get("useLegacy"))}
    if b"brit" in extras:
        brightness, contrast = _Reader(extras[b"brit"]).several("hh")
        return "brightness_contrast", {"brightness": min(100, max(-100, brightness)), "contrast": min(100, max(-100, contrast)), "legacy": True}
    if b"hue2" in extras:
        r = _Reader(extras[b"hue2"])
        r.take(2)
        colorize = bool(r.one("B"))
        r.take(1)
        tinted, master = r.several("3h"), r.several("3h")
        hue, saturation, light = tinted if colorize else master
        out = {"hue": (hue + 180) % 360 - 180, "saturation": 0 if colorize else saturation, "tint": min(100, max(0, tinted[1])), "lightness": light,
               "colorize": colorize}
        for name in ("reds", "yellows", "greens", "cyans", "blues", "magentas") if r.left >= 84 else ():
            out[f"{name}_at"] = r.several("4H")
            out.update(zip((f"{name}_h", f"{name}_s", f"{name}_l"), r.several("3h")))
        return "hue_saturation", out
    if b"levl" in extras:
        r = _Reader(extras[b"levl"])
        r.take(2)
        out = {"channel": "rgb"}
        for before in ("", "r_", "g_", "b_"):
            black, white, low, high, gamma = r.several("5H")
            out.update({before + "black": min(254, black), before + "white": min(255, max(1, white)), before + "out_black": min(255, low),
                        before + "out_white": min(255, high), before + "gamma": min(9.99, max(0.1, gamma / 100))})
        return "levels", out
    if b"curv" in extras:
        r = _Reader(extras[b"curv"])
        if r.one("B"):
            r.take(2)
            many, curve = r.one("I"), {}
            for channel in [i for i in range(32) if many >> i & 1]:
                row, name = bytes(r.take(256)), {0: "rgb", 1: "r", 2: "g", 3: "b"}.get(channel)
                if name:
                    curve[name] = tuple((x, row[x]) for x in (*range(0, 255, 15), 255))
            return "curves", {"curve": {"rgb": ((0, 0), (255, 255)), **curve}}
        version = r.one("H")
        many = r.one("I") if version == 1 else r.one("H")
        curve = {}
        for channel in [i for i in range(32) if many >> i & 1] if version == 1 else range(many):
            points = [r.several("HH") for _ in range(r.one("H"))]
            name = {0: "rgb", 1: "r", 2: "g", 3: "b"}.get(channel)
            if name:
                curve[name] = tuple((min(255, x), min(255, y)) for y, x in points)
        return "curves", {"curve": {"rgb": ((0, 0), (255, 255)), **curve}}
    if b"expA" in extras:
        r = _Reader(extras[b"expA"])
        r.take(2)
        exposure, offset, gamma = r.several("3f")
        return "exposure", {"exposure": min(10.0, max(-10.0, exposure)), "offset": min(0.5, max(-0.5, offset)), "gamma": min(9.99, max(0.1, gamma))}
    if b"vibA" in extras or b"blwh" in extras:
        r = _Reader(extras.get(b"vibA") or extras[b"blwh"])
        r.take(4)
        d = _descriptor(r)
        if b"vibA" in extras:
            return "vibrance", {"vibrance": round(d.get("vibrance", 0)), "saturation": round(d.get("Strt", 0))}
        names = {"reds": "Rd  ", "yellows": "Yllw", "greens": "Grn ", "cyans": "Cyn ", "blues": "Bl  ", "magentas": "Mgnt"}
        return "black_white", {**{name: round(d[key]) for name, key in names.items() if key in d}, "tint": bool(d.get("useTint")),
                               "tint_color": _color({"Clr ": d.get("tintColor")}, "#e1d3b3")}
    if b"mixr" in extras:
        r = _Reader(extras[b"mixr"])
        r.take(2)
        mono, out = bool(r.one("H")), {}
        for before in ("m",) if mono else "rgb":
            red, green, blue, _black, constant = r.several("5h")
            out.update({f"{before}_r": red, f"{before}_g": green, f"{before}_b": blue, f"{before}_c": constant})
        return "channel_mixer", {"mono": mono, **out}
    if b"blnc" in extras:
        r = _Reader(extras[b"blnc"])
        out = {f"{tone}_{c}": v for tone in ("shadows", "midtones", "highlights") for c, v in zip("rgb", r.several("3h"))}
        return "color_balance", {**out, "keep": bool(r.one("B")) if r.left else True}
    if b"phfl" in extras:
        r = _Reader(extras[b"phfl"])
        if r.one("H") != 2:
            return None
        space, *parts = r.several("5H")
        return "photo_filter", {"color": _plain_color(space, parts), "density": min(100, r.one("I")), "keep": bool(r.one("B"))}
    if b"grdm" in extras:
        r = _Reader(extras[b"grdm"])
        version, reverse, _dither = r.several("HBB")
        r.take(4 if version == 3 else 0)
        r.take(2 * r.one("I"))
        stops = []
        for _ in range(r.one("H")):
            at, _middle, space, *parts = r.several("IIH4H")
            r.take(2)
            stops.append((at / 4096, _plain_color(space, parts)))
        if len(stops) < 2:
            return None
        middle = min(stops[1:-1], key=lambda stop: abs(stop[0] - 0.5), default=(0, "#808080"))
        return "gradient_map", {"dark": stops[0][1], "light": stops[-1][1], "middle": middle[1], "three": len(stops) > 2, "reverse": bool(reverse)}
    if b"selc" in extras:
        r = _Reader(extras[b"selc"])
        r.take(2)
        out = {"method": "absolute" if r.one("H") else "relative"}
        r.take(8)
        for name in ("reds", "yellows", "greens", "cyans", "blues", "magentas", "whites", "neutrals", "blacks"):
            out.update(zip((f"{name}_{ink}" for ink in "cmyk"), r.several("4h")))
        return "selective_color", out
    return None


def _plane(kind: int, data, width: int, height: int, depth: int, big: bool, counts=None) -> np.ndarray:
    size = depth // 8
    row = width * size
    if kind == 1:
        if counts is None:
            skip = height * (4 if big else 2)
            data = data[skip:]
        from PIL import Image
        raw = Image.frombytes("L", (row, height), bytes(data), "packbits", "L").tobytes()
    elif kind in (2, 3):
        raw = zlib.decompress(bytes(data))
    else:
        raw = bytes(data)
    if len(raw) < row * height:
        raise Damaged("texels are missing")
    if size == 1:
        out = np.frombuffer(raw, np.uint8, row * height).reshape(height, width)
        return np.cumsum(out, 1, dtype=np.uint8) if kind == 3 else out
    if size == 2:
        out = np.frombuffer(raw, ">u2", width * height).reshape(height, width).astype(np.uint16)
        return np.cumsum(out, 1, dtype=np.uint16) if kind == 3 else out
    raise Damaged(f"{depth} bits")


def _rgba(planes: dict, mode: int, shape: tuple, palette=None, bits: int = 8) -> np.ndarray:
    out = np.empty((*shape, 4), deep.kind(bits))
    blank, full = np.zeros(shape, out.dtype), 255 if bits == 8 else 65535
    out[..., 3] = planes.get(-1, full)
    if mode == _GREY:
        out[..., :3] = planes.get(0, blank)[..., None]
    elif mode == _INDEXED:
        out[..., :3] = palette[planes.get(0, blank)]
    elif mode == _CMYK:
        black = planes.get(3, blank + out.dtype.type(full)).astype(np.uint16 if bits == 8 else np.uint32)
        for i in range(3):
            out[..., i] = (planes.get(i, blank + out.dtype.type(full)) * black + full // 2) // full
    else:
        for i in range(3):
            out[..., i] = planes.get(i, blank)
    return out


class PsdFile:

    def __init__(self, data: bytes, progress: Callable = lambda done: None):
        view = memoryview(data)
        r = _Reader(view)
        if bytes(r.take(4)) != b"8BPS":
            raise Damaged("no Photoshop file")
        version = r.one("H")
        self.big = version == 2
        r.take(6)
        self.channels, self.height, self.width, self.depth, self.mode = r.several("HIIHH")
        if version not in (1, 2) or not self.width or not self.height:
            raise Damaged("no Photoshop file")
        self.left_out, self.layers, self._clear = 0, [], False
        self.more, self.paths, self.guides, self.flattened, self.info = [], [], [], set(), {}
        self._names, self._looks, self.files, self.filtered = [], [], {}, []
        self.bits = 16 if self.depth == 16 else 8
        if max(self.width, self.height) > MAX_SIDE:
            return
        colors = r.part(r.one("I"))
        self.palette = np.frombuffer(colors.take(768), np.uint8).reshape(3, 256).T if self.mode == _INDEXED and colors.left >= 768 else None
        self._look_at_resources(r.part(r.one("I")))
        area = r.part(r.one("Q" if self.big else "I"))
        records = []
        if self.mode in (_GREY, _RGB, _CMYK) and self.depth in (8, 16):
            records = self._records(area)
        if records:
            self._build(records, progress)
        if not self.layers:
            self.layers = [self._whole(r)]
        elif self._names:
            self._whole(r, False)

    def _look_at_resources(self, r: _Reader) -> None:
        self.light = 120
        while r.left >= 11:
            if bytes(r.take(4)) not in (b"8BIM", b"MeSa"):
                return
            number, name = r.one("H"), r.one("B")
            title = bytes(r.take(name)).decode("mac-roman", "replace")
            r.take((name + 1) % 2)
            length = r.one("I")
            data = r.part(length)
            r.take(min(length % 2, r.left))
            if number == 1037 and length >= 4:
                self.light = (data.one("i") + 180) % 360 - 180
            try:
                self._resource(number, title, data)
            except (Damaged, struct.error, ValueError) as e:
                print(f"[WARNING] skin_maker: part {number} of a Photoshop file not read: {e}")

    def _resource(self, number: int, title: str, data: _Reader) -> None:
        if number == 1032 and data.left >= 16:
            data.take(12)
            for _ in range(min(data.one("I"), data.left // 5)):
                at, across = data.several("iB")
                self.guides.append(("y" if across else "x", at / 32))
        elif number == 1045:
            self._names = []
            while data.left >= 4:
                self._names.append(bytes(data.take(min(2 * data.one("I"), data.left))).decode("utf-16-be", "replace").rstrip("\0"))
        elif number == 1006 and not self._names:
            while data.left:
                self._names.append(bytes(data.take(min(data.one("B"), data.left))).decode("mac-roman", "replace"))
        elif number == 1077 and data.left >= 4:
            data.take(4)
            while data.left >= 13:
                space, *parts, opacity, _kind = data.several("H4HHB")
                self._looks.append((_plain_color(space, parts), min(100, opacity) / 100))
        elif number == 1060:
            found = re.search(INFO.encode() + b':about="([^"]*)"', bytes(data.take(data.left)))
            if found:
                self.info = info_from(unescape(found[1].decode("utf-8", "replace"), {"&quot;": '"'}))
        elif number == 1025 or 2000 <= number <= 2997:
            from core.skin_maker.foreign import SavedPath
            path = _path(data, self.width, self.height)
            if not path.isEmpty():
                self.paths.append(SavedPath(title, path, number == 1025))

    def _length(self, r: _Reader, key: bytes = b"") -> int:
        return r.one("Q" if self.big and (not key or key in _WIDE) else "I")

    def _extras(self, r: _Reader, several: bool = False) -> dict:
        out: dict = {}
        while r.left >= 12:
            if bytes(r.data[r.at:r.at + 4]) not in (b"8BIM", b"8B64"):
                r.take(1)
                continue
            r.take(4)
            key = bytes(r.take(4))
            data = r.take(min(self._length(r, key), r.left))
            if several:
                out.setdefault(key, []).append(data)
            else:
                out[key] = data
        return out

    def _files_in(self, r: _Reader) -> None:
        while r.left >= 16:
            length = r.one("Q")
            one = r.part(min(length, r.left))
            r.take(min(-(one.end - one.at) % 4, r.left))
            try:
                if bytes(one.take(4)) != b"liFD":
                    continue
                one.take(4)
                uid = bytes(one.take(one.one("B"))).decode("latin-1")
                name = bytes(one.take(2 * one.one("I"))).decode("utf-16-be", "replace").rstrip("\0")
                one.take(8)
                length, more = one.one("Q"), one.one("B")
                if more:
                    one.take(4)
                    _descriptor(one)
                self.files[uid] = name, bytes(one.take(length)), inside.Seen()
            except (Damaged, struct.error) as e:
                print(f"[WARNING] skin_maker: a file in a smart object not read: {e}")

    def _smart(self, one: _Record, surface: Surface) -> Optional[Layer]:
        data = one.extras.get(b"SoLd")
        if data is None or not self.files:
            return None
        try:
            r = _Reader(data)
            if bytes(r.take(4)) != b"soLD":
                return None
            r.take(8)
            said = _descriptor(r)
            name, file, seen = self.files[said["Idnt"]]
            settings = {"data": file, "name": name, "uid": said["Idnt"], "seen": seen}
            size = said.get("Sz  ") or {}
            width, height = float(size.get("Wdth", 0)), float(size.get("Hght", 0))
            if width <= 0 or height <= 0:
                whole = inside.picture(settings)
                if whole is None:
                    return None
                width, height = whole.width, whole.height
            matrix = inside.placed(width, height, said.get("nonAffineTransform") or said["Trnf"])
            if matrix is None:
                return None
        except (Damaged, KeyError, TypeError, ValueError, struct.error) as e:
            print(f"[WARNING] skin_maker: smart object {one.name!a} not read: {type(e).__name__}: {e}")
            return None
        warp, filters = said.get("quiltWarp") or said.get("warp") or {}, said.get("filterFX")
        room = matrix.mapRect(QRectF(0, 0, width, height)).adjusted(-2, -2, 2, 2)
        filtered = isinstance(filters, dict) and bool(filters.get("enab", True))
        bent = (warp.get("warpStyle", "warpNone") != "warpNone" or filtered
                or not room.contains(QRectF(surface.bounds())) and not surface.bounds().isEmpty())
        kept = {key: bytes(one.extras[key]) for key in (b"PlLd", b"SoLd") if key in one.extras}
        if isinstance(filters, dict):
            kept.update(self.filtered)
        settings.update(width=width, height=height, bent=bool(bent), drawn=surface, at=QTransform(matrix), blocks=kept)
        mesh = None if filtered else inside.mesh_of(warp, width, height)
        if mesh:
            settings["mesh"] = mesh
        layer = VectorLayer(one.name, inside.SMART, settings, matrix, self.width, self.height)
        layer.bits = self.bits
        return layer

    def _records(self, area: _Reader) -> list:
        if area.left < 4:
            return []
        inner = area.part(self._length(area))
        extras = {}
        if area.left > 4:
            try:
                area.part(area.one("I"))
                extras = self._extras(area, True)
            except (Damaged, struct.error) as e:
                print(f"[WARNING] skin_maker: the end of the layers of a Photoshop file not read: {e}")
        self.filtered = [(key, bytes(data)) for key in (b"FEid", b"FXid") for data in extras.get(key, ())]
        for key in (b"lnk2", b"lnkD", b"lnk3"):
            for data in extras.get(key, ()):
                self._files_in(_Reader(data))
        if inner.left < 2 and extras:
            found = next(iter(extras.get(b"Lr16", ())), None)
            if found is None:
                return []
            inner = _Reader(found)
        elif inner.left < 2:
            return []
        out = []
        count = inner.one("h")
        self._clear = count < 0
        for _ in range(abs(count)):
            one = _Record()
            one.box = inner.several("4i")
            one.channels = [(inner.one("h"), self._length(inner)) for _ in range(inner.one("H"))]
            if bytes(inner.take(4)) != b"8BIM":
                raise Damaged("damaged layers")
            one.mode = bytes(inner.take(4))
            one.opacity, clipping, one.flags, _ = inner.several("4B")
            one.clip = bool(clipping)
            more = inner.part(inner.one("I"))
            mask = more.part(more.one("I"))
            if mask.left >= 18:
                one.mask = (*mask.several("4i"), *mask.several("BB"))
                if one.mask[5] & 16 and mask.left:
                    given = mask.one("B")
                    one.density = mask.one("B") / 255 if given & 1 else 1.0
                    one.feather = min(1000.0, max(0.0, mask.one("d"))) if given & 2 else 0.0
            more.part(more.one("I"))
            length = more.one("B")
            one.name = bytes(more.take(length)).decode("mbcs" if sys.platform == "win32" else "latin-1", "replace")
            more.take(-(length + 1) % 4)
            one.extras = self._extras(more)
            if b"luni" in one.extras:
                r = _Reader(one.extras[b"luni"])
                one.name = bytes(r.take(min(2 * r.one("I"), r.left))).decode("utf-16-be", "replace").rstrip("\0")
            out.append(one)
        for one in out:
            for number, length in one.channels:
                one.texels[number] = inner.take(length)
        return out

    def _build(self, records: list, progress: Callable) -> None:
        open_: list = [[]]
        for i, one in enumerate(records):
            progress(i / len(records))
            section = one.extras.get(b"lsct", one.extras.get(b"lsdk"))
            kind = _Reader(section).one("I") if section is not None and len(section) >= 4 else 0
            if kind == 3:
                open_.append([])
                continue
            if b"TySh" in one.extras or b"tySh" in one.extras:
                self.flattened.add("text")
            layer = self._layer(one, kind, section, open_)
            if any(key in one.extras for key in (b"SoLd", b"SoLE", b"PlLd")) and not isinstance(layer, VectorLayer):
                self.flattened.add("smart")
            if layer is None:
                self.left_out += 1
            else:
                self._props(layer, one)
                open_[-1].append(layer)
        while len(open_) > 1:
            open_[-2].extend(open_.pop())
        self.layers = open_[0]

    def _layer(self, one: _Record, kind: int, section, open_: list) -> Optional[Layer]:
        outline = one.extras.get(b"vmsk", one.extras.get(b"vsms"))
        if outline is not None and len(outline) >= 8:
            one.path = _outline(outline, self.width, self.height)
        if kind in (1, 2):
            layer = GroupLayer(one.name)
            for child in open_.pop() if len(open_) > 1 else ():
                layer.add(child)
            layer.open = kind == 1
            if len(section) >= 12:
                one.mode = bytes(section[8:12])
            return layer
        adjust = _adjustment(one.extras)
        if adjust is not None:
            if self.mode == _GREY and adjust[0] in ("levels", "curves"):
                own = adjust[1].get("curve", adjust[1])
                own.update({key.replace("r", c, 1): v for key, v in list(own.items()) if key == "r" or key.startswith("r_") for c in "gb"})
            from core.skin_maker.filters import FILTERS
            return AdjustLayer(one.name, adjust[0], {**FILTERS[adjust[0]].defaults(), **adjust[1]}, self.width, self.height)
        top, left, bottom, right = one.box
        surface = Surface(self.width, self.height, 4, self.bits)
        shape = any(key in one.extras for key in (b"SoCo", b"GdFl", b"PtFl", b"vscg"))
        if shape and bottom > top and right > left:
            one.path = None
        if bottom > top and right > left:
            surface.write(premultiplied(self._texels(one, (bottom - top, right - left))), left, top)
        elif b"SoCo" in one.extras:
            r = _Reader(one.extras[b"SoCo"])
            r.take(4)
            surface.fill(0xFF000000 | int(_color(_descriptor(r))[1:], 16))
        elif b"GdFl" in one.extras:
            try:
                box = None if one.path is None else one.path.boundingRect()
                surface = _gradient_fill(one.extras[b"GdFl"], self.width, self.height, box, self.bits)
            except (Damaged, KeyError, TypeError, ValueError, AttributeError) as e:
                print(f"[WARNING] skin_maker: gradient of {one.name!a} not read: {type(e).__name__}: {e}")
                return None
        elif any(key in one.extras for key in (*_UNKNOWN, b"curv", b"phfl")):
            return None
        return (self._smart(one, surface) if b"SoLd" in one.extras else None) or PixelLayer(one.name, surface)

    def _texels(self, one: _Record, shape: tuple) -> np.ndarray:
        planes = {}
        for number, data in one.texels.items():
            if number >= -1 and len(data) > 2:
                planes[number] = _plane(_Reader(data).one("H"), data[2:], shape[1], shape[0], self.depth, self.big)
        return _rgba(planes, self.mode, shape, bits=self.bits)

    def _props(self, layer: Layer, one: _Record) -> None:
        layer.visible = not one.flags & 2
        layer.opacity, layer.clip = one.opacity / 255, one.clip
        mode = _MODES.get(one.mode, "normal")
        layer.mode = "normal" if mode == "pass" and not isinstance(layer, GroupLayer) else mode
        if b"iOpa" in one.extras and not isinstance(layer, AdjustLayer):
            layer.fill = one.extras[b"iOpa"][0] / 255
        if b"lspf" in one.extras:
            locks = _Reader(one.extras[b"lspf"]).one("I")
            layer.lock_alpha, layer.lock_pixels, layer.lock_position = bool(locks & 1), bool(locks & 2), bool(locks & 4)
        effects = next((one.extras[key] for key in (b"lmfx", b"lfx2", b"lfxs") if key in one.extras), None)
        if effects is not None and not isinstance(layer, AdjustLayer):
            try:
                layer.styles = _styles(effects, self.light)
            except (Damaged, KeyError, TypeError, ValueError, AttributeError) as e:
                print(f"[WARNING] skin_maker: styles of {layer.name!a} not read: {type(e).__name__}: {e}")
        if one.mask is not None and -2 in one.texels:
            top, left, bottom, right, outside, flags = one.mask
            surface = Surface(self.width, self.height, 4, self.bits)
            data, outside, plane = one.texels[-2], 255 if outside else 0, None
            if bottom > top and right > left and len(data) > 2:
                plane = _plane(_Reader(data).one("H"), data[2:], right - left, bottom - top, self.depth, self.big)
                if one.feather and self.bits > 8:
                    whole = np.full((self.height, self.width), outside, np.float32)
                    x0, y0, x1, y1 = max(left, 0), max(top, 0), min(right, self.width), min(bottom, self.height)
                    if x1 > x0 and y1 > y0:
                        whole[y0:y1, x0:x1] = deep.fine(plane)[y0 - top:y1 - top, x0 - left:x1 - left]
                    left, top, plane = 0, 0, deep.as_words(deep.blurred(whole, one.feather))
                elif one.feather:
                    from PIL import Image, ImageFilter
                    whole = Image.new("L", (self.width, self.height), outside)
                    whole.paste(Image.fromarray(plane), (left, top))
                    left, top, plane = 0, 0, np.asarray(whole.filter(ImageFilter.GaussianBlur(one.feather)))
            if one.density < 1:
                table = (255.5 - (255 - np.arange(256)) * one.density).astype(np.uint8)
                outside = int(table[outside])
                if plane is not None:
                    plane = table[plane] if self.bits == 8 else deep.as_words(255 - (255 - deep.fine(plane)) * np.float32(one.density))
            if plane is not None:
                surface.write(np.dstack([plane, plane, plane, np.full_like(plane, 255 if self.bits == 8 else 65535)]), left, top)
            layer.mask = MaskLayer(surface, outside, layer)
            layer.mask_on = not flags & 2
        if one.path is not None:
            cover = _filled(one.path, self.width, self.height)
            if layer.mask is not None and layer.mask_on:
                old = layer.mask.surface.read(self.rect)
                if self.bits > 8:
                    old = np.where(old[..., 3] > 0, deep.fine(old[..., 0]), np.float32(layer.mask.outside))
                    cover = deep.as_words(cover * old * np.float32(1 / 255))
                else:
                    old = np.where(old[..., 3] > 0, old[..., 0], layer.mask.outside)
                    cover = ((cover.astype(np.uint16) * old + 127) // 255).astype(np.uint8)
            surface = Surface(self.width, self.height, 4, self.bits)
            surface.write(np.dstack([cover, cover, cover, np.full_like(cover, 255 if cover.dtype == np.uint8 else 65535)]))
            layer.mask, layer.mask_on = MaskLayer(surface, 0, layer), True

    def _whole(self, r: _Reader, seen: bool = True) -> Optional[PixelLayer]:
        if not seen and r.left < 2:
            return None
        kind = r.one("H")
        planes, shape = {}, (self.height, self.width)
        wanted = {_GREY: 1, _INDEXED: 1, _RGB: 3, _CMYK: 4}.get(self.mode)
        if wanted is None or self.mode == _INDEXED and self.palette is None or self.depth not in (8, 16):
            raise Unfamiliar("a colour system that is not known")
        row = self.width * self.depth // 8
        if kind == 1:
            lengths = np.frombuffer(r.take(self.height * self.channels * (4 if self.big else 2)), ">u4" if self.big else ">u2")
            sizes = lengths.reshape(self.channels, self.height).sum(1, dtype=np.int64).tolist()
        else:
            sizes = [row * self.height] * self.channels
        for i in range(self.channels):
            data = r.take(sizes[i])
            if i < wanted + self._clear:
                if seen:
                    planes[i if i < wanted else -1] = _plane(kind, data, self.width, self.height, self.depth, self.big, True)
                continue
            from core.skin_maker.foreign import ExtraChannel
            number = i - wanted - self._clear
            surface = Surface(self.width, self.height, 1, self.bits)
            surface.write(_plane(kind, data, self.width, self.height, self.depth, self.big, True))
            names = self._names[-(self.channels - wanted - self._clear):]
            color, opacity = self._looks[number] if number < len(self._looks) else ("#ff0000", 0.5)
            self.more.append(ExtraChannel(names[number] if number < len(names) else f"Alpha {number + 1}", surface,
                                          tuple(int(color[n:n + 2], 16) for n in (1, 3, 5)), opacity))
        if not seen:
            return None
        texels = _rgba(planes, self.mode, shape, self.palette, self.bits)
        surface = Surface(self.width, self.height, 4, self.bits)
        missing = (255 if self.bits == 8 else 65535) - texels[..., 3:]
        texels = np.dstack([np.maximum(texels[..., 2::-1], missing) - missing, texels[..., 3]])
        surface.write(texels)
        return PixelLayer("Background", surface)

    @property
    def rect(self) -> QRect:
        return QRect(0, 0, self.width, self.height)
