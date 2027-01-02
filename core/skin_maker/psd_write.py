from __future__ import annotations

import struct
import uuid
import zlib
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Iterable, Optional
from xml.sax.saxutils import escape

import numpy as np
from PySide6.QtCore import QRect
from PySide6.QtGui import QPainterPath

from core.skin_maker import depth, inside, styles
from core.skin_maker.filters import FILTERS
from core.skin_maker.foreign import INFO, Plainer, TooMuch, info_text, packed_rows, with_paint_areas
from core.skin_maker.layers import AdjustLayer, GroupLayer, Layer, MaskLayer, VectorLayer
from core.skin_maker.png import _both
from core.skin_maker.psd import _FORMS, _LONG_MODES, _MODES, _WIDE
from core.skin_maker.shapes import is_line
from core.skin_maker.tiles import straight
from core.skin_maker.work import WORKERS

_KEYS = {name: key for key, name in _MODES.items()}
_WORDS = {name: word for word, name in _LONG_MODES.items()}
_KINDS = {name: word for word, name in _FORMS.items()}
_MOST = (1 << 31) - 1
_BAND = 1024


class Unit(float):
    kind = b"#Prc"

    def __new__(cls, value, kind: bytes):
        out = super().__new__(cls, value)
        out.kind = kind
        return out


class Enum(tuple):
    pass


class Object(tuple):
    pass


class Many(tuple):
    pass


def _word(text: str) -> bytes:
    data = text.encode("latin-1")
    return struct.pack(">I", 0 if len(data) == 4 else len(data)) + data


def unicode_text(text: str, end: bool = True) -> bytes:
    data = (text + ("\0" if end else "")).encode("utf-16-be", "replace")
    return struct.pack(">I", len(data) // 2) + data


def _value(value) -> bytes:
    if isinstance(value, bool):
        return b"bool" + bytes((value,))
    if isinstance(value, Unit):
        return b"UntF" + value.kind + struct.pack(">d", value)
    if isinstance(value, float):
        return b"doub" + struct.pack(">d", value)
    if isinstance(value, int):
        return b"long" + struct.pack(">i", value)
    if isinstance(value, str):
        return b"TEXT" + unicode_text(value)
    if isinstance(value, Enum):
        return b"enum" + _word(value[0]) + _word(value[1])
    if isinstance(value, Object):
        return b"Objc" + descriptor(*value)
    if isinstance(value, Many):
        kind, parts = value
        count = len(next(iter(parts.values())))
        return b"ObAr" + struct.pack(">I", count) + unicode_text("") + _word(kind) + struct.pack(">I", len(parts)) + b"".join(
            _word(key) + b"UnFl#Pxl" + struct.pack(f">I{count}d", count, *numbers) for key, numbers in parts.items())
    if isinstance(value, list):
        return b"VlLs" + struct.pack(">I", len(value)) + b"".join(_value(v) for v in value)
    raise TypeError(type(value))


def descriptor(kind: str, values: dict) -> bytes:
    return unicode_text("") + _word(kind) + struct.pack(">I", len(values)) + b"".join(_word(key) + _value(v) for key, v in values.items())


def _numbered(kind: str, values: dict) -> bytes:
    return struct.pack(">I", 16) + descriptor(kind, values)


def _rgb(color) -> tuple:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5)) if isinstance(color, str) else tuple(color[:3])


def _color(color) -> Object:
    return Object(("RGBC", {key: float(v) for key, v in zip(("Rd  ", "Grn ", "Bl  "), _rgb(color))}))


def _mode(name: str) -> Enum:
    return Enum(("BlnM", _WORDS.get(name, "Nrml")))


def _percent(v) -> Unit:
    return Unit(v, b"#Prc")


def _texels(v) -> Unit:
    return Unit(v, b"#Pxl")


def _angle(v) -> Unit:
    return Unit(v, b"#Ang")


def _straight_contour() -> Object:
    return Object(("ShpC", {"Nm  ": "Linear", "Crv ": [Object(("CrPt", {"Hrzn": v, "Vrtc": v})) for v in (0.0, 255.0)]}))


def _gradient(stops: Iterable, clear: Iterable = ((0.0, 1.0), (1.0, 1.0))) -> Object:
    return Object(("Grdn", {
        "Nm  ": "Custom", "GrdF": Enum(("GrdF", "CstS")), "Intr": 4096.0,
        "Clrs": [Object(("Clrt", {"Clr ": _color(color), "Type": Enum(("Clry", "UsrS")), "Lctn": round(at * 4096), "Mdpn": 50})) for at, color in stops],
        "Trns": [Object(("TrnS", {"Opct": _percent(100 * v), "Lctn": round(at * 4096), "Mdpn": 50})) for at, v in clear]}))


def _styles(layer: Layer) -> Optional[bytes]:
    if not layer.styles:
        return None
    out = {"Scl ": _percent(100.0), "masterFXSwitch": True}

    def common(s: dict, more: dict) -> dict:
        return {"enab": bool(s.get("on", True)), "present": True, "showInDialog": True, "Md  ": _mode(s["blend"]), "Opct": _percent(float(s["opacity"])),
                **more}

    def shadow(s, inner: bool) -> dict:
        more = {} if inner else {"layerConceals": True}
        return common(s, {"Clr ": _color(s["color"]), "uglg": False, "lagl": _angle(s["angle"]), "Dstn": _texels(s["distance"]),
                          "Ckmt": _texels(s["spread"]), "blur": _texels(s["size"]), "Nose": _percent(0.0), "AntA": False,
                          "TrnS": _straight_contour(), **more})

    def glow(s, inner: bool) -> dict:
        more = {"glwS": Enum(("IGSr", "SrcC" if s["source"] == "center" else "SrcE"))} if inner else {}
        return common(s, {"Clr ": _color(s["color"]), "GlwT": Enum(("BETE", "SfBL")), "Ckmt": _texels(s["spread"]), "blur": _texels(s["size"]),
                          "Nose": _percent(0.0), "ShdN": _percent(0.0), "AntA": False, "TrnS": _straight_contour(),
                          "Inpr": _percent(float(s["range"])), **more})

    def gradient(s) -> dict:
        stops = s.get("stops") or ((0.0, s["from"]), (1.0, s["to"]))
        stops = [(at, color) for at, color in stops]
        if stops:
            stops[0], stops[-1] = (stops[0][0], s["from"]), (stops[-1][0], s["to"])
        return {"Grad": _gradient(stops), "Angl": _angle(s["angle"]), "Type": Enum(("GrdT", _KINDS[s["form"]])),
                "Rvrs": bool(s["reverse"]), "Algn": True, "Scl ": _percent(float(s["scale"])),
                "Ofst": Object(("Pnt ", {"Hrzn": _percent(0.0), "Vrtc": _percent(0.0)})), "Dthr": False}
    for name in layer.styles:
        if name not in styles.STYLES:
            continue
        s = styles.settings(layer, name)
        if name in ("shadow", "inner_shadow"):
            inner = name == "inner_shadow"
            out["IrSh" if inner else "DrSh"] = Object(("IrSh" if inner else "DrSh", shadow(s, inner)))
        elif name in ("outer_glow", "inner_glow"):
            inner = name == "inner_glow"
            out["IrGl" if inner else "OrGl"] = Object(("IrGl" if inner else "OrGl", glow(s, inner)))
        elif name == "stroke":
            where = {"inside": "InsF", "center": "CtrF"}.get(s["position"], "OutF")
            more = {"Styl": Enum(("FStl", where)), "Sz  ": _texels(s["size"]), "overprint": False}
            if s["paint"] == "gradient":
                more = {**more, "PntT": Enum(("FrFl", "GrFl")), **gradient(s)}
            else:
                more = {**more, "PntT": Enum(("FrFl", "SClr")), "Clr ": _color(s["color"])}
            out["FrFX"] = Object(("FrFX", common(s, more)))
        elif name == "color_overlay":
            out["SoFi"] = Object(("SoFi", common(s, {"Clr ": _color(s["color"])})))
        elif name == "gradient_overlay":
            out["GrFl"] = Object(("GrFl", common(s, gradient(s))))
        elif name == "satin":
            out["ChFX"] = Object(("ChFX", common(s, {
                "Clr ": _color(s["color"]), "AntA": True, "Invr": bool(s["invert"]), "lagl": _angle(s["angle"]), "Dstn": _texels(s["distance"]),
                "blur": _texels(s["size"]), "MpgS": _straight_contour()})))
        elif name == "bevel":
            out["ebbl"] = Object(("ebbl", {
                "enab": bool(s.get("on", True)), "present": True, "showInDialog": True, "hglM": _mode("screen"), "hglC": _color(s["light"]),
                "hglO": _percent(float(s["light_opacity"])), "sdwM": _mode("multiply"), "sdwC": _color(s["dark"]),
                "sdwO": _percent(float(s["dark_opacity"])), "bvlT": Enum(("bvlT", "SfBL")), "bvlS": Enum(("BESl", "InrB")), "uglg": False,
                "lagl": _angle(s["angle"]), "Lald": _angle(s["altitude"]), "srgR": _percent(float(s["depth"])), "blur": _texels(s["size"]),
                "bvlD": Enum(("BESs", "In  ")), "TrnS": _straight_contour(), "antialiasGloss": False, "Sftn": _texels(s["soften"]),
                "useShape": False, "useTexture": False}))
    order = ("Scl ", "masterFXSwitch", "DrSh", "IrSh", "OrGl", "IrGl", "ebbl", "ChFX", "SoFi", "GrFl", "FrFX")
    return struct.pack(">I", 0) + _numbered("null", {key: out[key] for key in order if key in out})


def _sixteen(color) -> tuple:
    return (0, *(v * 257 for v in _rgb(color)), 0)


def _curve_points(points) -> list:
    points = sorted({min(255, max(0, round(x))): min(255, max(0, round(y))) for x, y in points}.items())
    while len(points) > 19:
        del points[len(points) // 2]
    return points if len(points) > 1 else [(0, 0), (255, 255)]


def _adjustment(layer: AdjustLayer) -> Optional[list]:
    filter_ = FILTERS.get(layer.filter_id)
    if filter_ is None:
        return None
    v, name, pack = {**filter_.defaults(), **layer.values}, layer.filter_id, struct.pack
    if name == "invert":
        return [(b"nvrt", b"")]
    if name == "posterize":
        return [(b"post", pack(">HH", int(v["steps"]), 0))]
    if name == "threshold":
        return [(b"thrs", pack(">HH", int(v["level"]), 0))]
    if name == "brightness_contrast":
        bright, contrast, legacy = int(v["brightness"]), int(v["contrast"]), bool(v["legacy"])
        return [(b"brit", pack(">hhhB", bright if legacy else 0, contrast if legacy else 0, 127, 0) + b"\0"),
                (b"CgEd", _numbered("null", {"Vrsn": 1, "Brgh": bright, "Cntr": contrast, "means": 127, "Lab ": False, "useLegacy": legacy, "Auto": False}))]
    if name == "hue_saturation":
        colorize = bool(v["colorize"])
        tinted = (int(v["hue"]) % 360, int(v["tint"]), int(v["lightness"])) if colorize else (0, 25, 0)
        master = (0, 0, 0) if colorize else (int(v["hue"]), int(v["saturation"]), int(v["lightness"]))
        out = pack(">HBB3h3h", 2, colorize, 0, *tinted, *master)
        for i, color in enumerate(("reds", "yellows", "greens", "cyans", "blues", "magentas")):
            at = v.get(f"{color}_at") or tuple((i * 60 + d) % 360 for d in (-45, -15, 15, 45))
            out += pack(">4H3h", *at, *(int(v[f"{color}_{key}"]) for key in "hsl"))
        return [(b"hue2", out)]
    if name == "levels":
        out = pack(">H", 2)
        for i in range(29):
            before = ("", "r_", "g_", "b_")[i] if i < 4 else None
            row = (0, 255, 0, 255, 100) if before is None else (v[before + "black"], v[before + "white"], v[before + "out_black"], v[before + "out_white"],
                                                                 round(v[before + "gamma"] * 100))
            out += pack(">5H", *(int(n) for n in row))
        return [(b"levl", out)]
    if name == "curves":
        channels = [_curve_points(v["curve"].get(c) or ((0, 0), (255, 255))) for c in ("rgb", "r", "g", "b")]
        return [(b"curv", _curves_data(channels))]
    if name == "exposure":
        return [(b"expA", pack(">H3f", 1, v["exposure"], v["offset"], v["gamma"]))]
    if name == "vibrance":
        return [(b"vibA", _numbered("null", {"vibrance": int(v["vibrance"]), "Strt": int(v["saturation"])}))]
    if name == "black_white":
        names = {"reds": "Rd  ", "yellows": "Yllw", "greens": "Grn ", "cyans": "Cyn ", "blues": "Bl  ", "magentas": "Mgnt"}
        return [(b"blwh", _numbered("null", {**{key: int(v[color]) for color, key in names.items()}, "useTint": bool(v["tint"]),
                                             "tintColor": _color(v["tint_color"]), "bwPresetKind": 1, "blackAndWhitePresetFileName": ""}))]
    if name in ("channel_mixer", "greyscale"):
        if name == "greyscale":
            v = {"mono": True, "m_r": 30, "m_g": 59, "m_b": 11, "m_c": 0}
        out = pack(">HH", 1, bool(v["mono"]))
        for before in ("m",) if v["mono"] else "rgb":
            out += pack(">5h", int(v[before + "_r"]), int(v[before + "_g"]), int(v[before + "_b"]), 0, int(v[before + "_c"]))
        return [(b"mixr", out.ljust(4 + 4 * 10, b"\0"))]
    if name == "color_balance":
        return [(b"blnc", pack(">9hBB", *(int(v[f"{tone}_{c}"]) for tone in ("shadows", "midtones", "highlights") for c in "rgb"), bool(v["keep"]), 0))]
    if name == "photo_filter":
        return [(b"phfl", pack(">H5HIB", 2, *_sixteen(v["color"]), int(v["density"]), bool(v["keep"])) + b"\0")]
    if name == "gradient_map":
        stops = [(0, v["dark"]), *(((2048, v["middle"]),) if v["three"] else ()), (4096, v["light"])]
        out = pack(">HBB", 1, bool(v["reverse"]), 0) + unicode_text("Custom") + pack(">H", len(stops))
        for at, color in stops:
            out += pack(">II5HH", at, 50, *_sixteen(color), 0)
        out += pack(">H", 2) + b"".join(pack(">IIH", at, 50, 255) for at in (0, 4096))
        out += pack(">HHHHIHHH4H4H", 2, 4096, 32, 0, 0, 0, 1, 2048, 0, 0, 0, 0, 32768, 32768, 32768, 32768) + b"\0\0"
        return [(b"grdm", out)]
    if name == "selective_color":
        out = pack(">HH4h", 1, v["method"] == "absolute", 0, 0, 0, 0)
        for color in ("reds", "yellows", "greens", "cyans", "blues", "magentas", "whites", "neutrals", "blacks"):
            out += pack(">4h", *(int(v[f"{color}_{ink}"]) for ink in "cmyk"))
        return [(b"selc", out)]
    if filter_.table and not filter_.placed:
        table = filter_.apply(layer._numbers(filter_))
        rows = [np.arange(256), *table]
        return [(b"curv", _curves_data([[(int(x), int(row[x])) for x in np.linspace(0, 255, 19).round().astype(int)] for row in rows]))]
    return None


def _curves_data(channels: list) -> bytes:
    pack = struct.pack

    def points(rows: list) -> bytes:
        return pack(">H", len(rows)) + b"".join(pack(">HH", y, x) for x, y in rows)
    out = pack(">BHI", 0, 1, (1 << len(channels)) - 1) + b"".join(points(rows) for rows in channels)
    out += b"Crv " + pack(">HI", 4, len(channels)) + b"".join(pack(">H", i) + points(rows) for i, rows in enumerate(channels))
    return out


def adjusts(layer: AdjustLayer) -> bool:
    return layer.filter_id != "solarize" and _adjustment(layer) is not None


def path_records(path: QPainterPath, width: int, height: int) -> bytes:
    kinds = QPainterPath.ElementType
    parts, knots = [], []

    def spot(x, y) -> tuple:
        return tuple(min((1 << 31) - 1, max(-(1 << 31), round(v * (1 << 24)))) for v in (y / height, x / width))

    def end():
        nonlocal knots
        if len(knots) > 1:
            closed = len(knots) > 2 and max(abs(knots[0][1][i] - knots[-1][1][i]) for i in (0, 1)) < 1e-3
            if closed:
                knots[0][0] = knots.pop()[0]
            parts.append((closed, knots))
        knots = []
    i = 0
    while i < path.elementCount():
        e = path.elementAt(i)
        at = (e.x, e.y)
        if e.type == kinds.MoveToElement:
            end()
            knots = [[at, at, at]]
        elif e.type == kinds.LineToElement:
            knots.append([at, at, at])
        elif e.type == kinds.CurveToElement:
            second, last = path.elementAt(i + 1), path.elementAt(i + 2)
            knots[-1][2] = at
            knots.append([(second.x, second.y), (last.x, last.y), (last.x, last.y)])
            i += 2
        i += 1
    end()
    out = []
    for number, (closed, knots) in enumerate(parts):
        out.append(struct.pack(">HHhHI", 0 if closed else 3, len(knots), 0, 1, number).ljust(26, b"\0") if number else
                   struct.pack(">HHhHI", 0 if closed else 3, len(knots), 1, 1, 0).ljust(26, b"\0"))
        for before, at, after in knots:
            corner = before == at or after == at
            out.append(struct.pack(">H6i", (2 if corner else 1) + (0 if closed else 3), *spot(*before), *spot(*at), *spot(*after)))
    return b"".join(out)


def _full_path(path: QPainterPath, width: int, height: int) -> bytes:
    return struct.pack(">H24x", 6) + struct.pack(">HH22x", 8, 0) + path_records(path, width, height)


def _shape(layer: VectorLayer, width: int, height: int) -> Optional[list]:
    s = layer.settings
    if (layer.content != "shape" or is_line(s) or not s["fill"] or s["fill"][3] != 255 or s["line"] and s["line_width"] > 0 or not layer.matrix.isAffine()
            or layer.mask is not None):
        return None
    path = layer.matrix.map(layer.path())
    return [(b"SoCo", _numbered("null", {"Clr ": _color(s["fill"])})), (b"vmsk", struct.pack(">II", 3, 0) + _full_path(path, width, height))]


def _pascal(text: str) -> bytes:
    data = text.encode("latin-1", "replace")[:255]
    return bytes((len(data),)) + data


def _smart(layer: VectorLayer) -> Optional[list]:
    s = layer.settings
    kept = inside.blocks(s, layer.matrix)
    if kept is not None:
        return [(key, kept[key]) for key in (b"PlLd", b"SoLd") if key in kept]
    if inside.loses(s) or not s.get("data"):
        return None
    corners = inside.corners(s, layer.matrix)
    across, down = _texels(s["width"]), _texels(s["height"])
    warp = {"warpStyle": Enum(("warpStyle", "warpNone")), "warpValue": 0.0, "warpPerspective": 0.0, "warpPerspectiveOther": 0.0, "warpRotate": Enum(("Ornt", "Hrzn")),
            "bounds": Object(("Rctn", {"Top ": _texels(0), "Left": _texels(0), "Btom": down, "Rght": across})), "uOrder": 4, "vOrder": 4}
    never = Object(("null", {"numerator": 0, "denominator": 600}))
    if s.get("mesh"):
        lines_x, lines_y, points = s["mesh"]
        if (len(lines_x), len(lines_y)) != (2, 2):
            return None
        warp["warpStyle"] = Enum(("warpStyle", "warpCustom"))
        warp["customEnvelopeWarp"] = Object(("customEnvelopeWarp", {"meshPoints": Many(("rationalPoint", {
            key: [point[i] for point in points] for i, key in enumerate(("Hrzn", "Vrtc"))}))}))
    said = {"Idnt": s["uid"], "placed": str(uuid.uuid4()), "PgNm": 1, "totalPages": 1, "Crop": 1, "frameStep": never, "duration": never, "frameCount": 1, "Annt": 16,
            "Type": 2, "Trnf": corners, "nonAffineTransform": corners, "warp": Object(("warp", warp)),
            "Sz  ": Object(("Pnt ", {"Wdth": float(s["width"]), "Hght": float(s["height"])})), "Rslt": Unit(72, b"#Rsl")}
    old = b"plcL" + struct.pack(">I", 3) + _pascal(s["uid"]) + struct.pack(">4I", 1, 1, 16, 2) + struct.pack(">8d", *corners) + struct.pack(">I", 0) + _numbered("warp", warp)
    return [(b"PlLd", old), (b"SoLd", b"soLD" + struct.pack(">I", 4) + _numbered("null", said))]


def _linked(layers: Iterable, big: bool, notes: set) -> bytes:
    files, more = {}, {}
    for layer in layers:
        if isinstance(layer, VectorLayer) and layer.content == inside.SMART and _smart(layer) is not None:
            s = layer.settings
            if s["uid"] not in files:
                data, name, lost = inside.for_photoshop(s)
                files[s["uid"]] = name, data
                notes |= lost
            more.update({key: data for key, data in (inside.blocks(s, layer.matrix) or {}).items() if key in (b"FEid", b"FXid")})
    out = []
    for uid, (name, data) in files.items():
        ext = inside.ending(data, name)
        kind = {".psb": b"8BPB", ".psd": b"8BPS", ".png": b"png ", ".jpg": b"JPEG", ".jpeg": b"JPEG", ".tif": b"TIFF", ".gif": b"GIFf", ".bmp": b"BMP "}.get(ext, b"    ")
        one = b"liFD" + struct.pack(">I", 2) + _pascal(uid) + unicode_text(name) + kind + (b"8BIM" if kind[:3] == b"8BP" else b"    ")
        one += struct.pack(">QB", len(data), 0) + data
        out.append(struct.pack(">Q", len(one)) + one + b"\0" * (-len(one) % 4))
    return (_block(b"lnk2", b"".join(out), big) if out else b"") + b"".join(_block(key, data, big) for key, data in more.items())


def _squeezed(plane: np.ndarray) -> tuple:
    steps = plane.copy()
    steps[:, 1:] -= plane[:, :-1]
    data = steps.astype(">u2").tobytes()
    packer = zlib.compressobj(3, zlib.DEFLATED, -15)
    return packer.compress(data) + packer.flush(zlib.Z_SYNC_FLUSH), zlib.adler32(data), len(data)


def _zipped(parts: list) -> bytes:
    check = 1
    for _data, one, size in parts:
        check = _both(check, one, size)
    return b"\0\3\x78\x5e" + b"".join(part[0] for part in parts) + b"\3\0" + struct.pack(">I", check)


def _block(key: bytes, data: bytes, big: bool) -> bytes:
    data += b"\0" * (-len(data) % 4)
    return (b"8BIM" + key + struct.pack(">Q" if big and key in _WIDE else ">I", len(data))) + data


def _resource(number: int, data: bytes, name: str = "") -> bytes:
    text = name.encode("mac-roman", "replace")[:255]
    text = bytes((len(text),)) + text
    return b"8BIM" + struct.pack(">H", number) + text + b"\0" * (len(text) % 2) + struct.pack(">I", len(data)) + data + b"\0" * (len(data) % 2)


class _Writer:
    def __init__(self, picture, big: bool, progress: Callable):
        self.picture, self.big, self.progress = picture, big, progress
        self.width, self.height, self.bits = picture.width, picture.height, picture.bits
        self.pool = ThreadPoolExecutor(WORKERS, thread_name_prefix="psd")
        self.number, self.notes = 0, set()

    def _counts(self, sizes) -> bytes:
        if not self.big and max(sizes, default=0) > 65535:
            raise TooMuch("rows")
        return np.asarray(sizes, ">u4" if self.big else ">u2").tobytes()

    def _packed(self, plane: np.ndarray) -> tuple:
        plane = depth.with_bits(plane, self.bits)
        return packed_rows(plane if self.bits == 8 else plane.astype(">u2").view(np.uint8))

    def _plane(self, plane: np.ndarray) -> bytes:
        if self.bits > 8:
            words = depth.as_words(plane)
            return _zipped(list(self.pool.map(_squeezed, (words[top:top + _BAND] for top in range(0, len(words), _BAND)))))
        sizes, rows = packed_rows(plane)
        return b"\0\1" + self._counts(sizes) + rows

    def _planes(self, surface, box: QRect) -> list:
        def band(top):
            texels = straight(surface.read(QRect(box.left(), box.top() + top, box.width(), min(_BAND, box.height() - top))))
            if self.bits > 8:
                texels = depth.as_words(texels)
                return [_squeezed(texels[..., i]) for i in (3, 0, 1, 2)]
            return [packed_rows(texels[..., i]) for i in (3, 0, 1, 2)]
        return self._joined(self.pool.map(band, range(0, box.height(), _BAND)))

    def _joined(self, bands) -> list:
        bands = list(bands)
        if self.bits > 8:
            return [_zipped([band[i] for band in bands]) for i in range(len(bands[0]))]
        return [b"\0\1" + self._counts(np.concatenate([band[i][0] for band in bands])) + b"".join(band[i][1] for band in bands)
                for i in range(len(bands[0]))]

    def record(self, name: str, box: QRect, channels: list, mode: str, layer: Optional[Layer], extras: list, flags: int = 0) -> tuple:
        mask = b""
        if layer is not None and layer.mask is not None:
            mask, plane = self._mask(layer.mask, layer.mask_on)
            channels = [*channels, (-2, plane)]
        self.number += 1
        long = "Q" if self.big else "I"
        out = struct.pack(">4iH", box.top(), box.left(), box.top() + box.height(), box.left() + box.width(), len(channels))
        out += b"".join(struct.pack(">h" + long, number, len(data)) for number, data in channels)
        opacity, clip, visible = (255, False, True) if layer is None else (round(layer.opacity * 255), layer.clip, layer.visible)
        out += b"8BIM" + _KEYS.get(mode, b"norm") + bytes((opacity, clip, flags | (0 if visible else 2) | 8, 0))
        short = name.encode("latin-1", "replace")[:255]
        short = bytes((len(short),)) + short
        short += b"\0" * (-len(short) % 4)
        more = struct.pack(">I", len(mask)) + mask
        ranges = struct.pack(">HHHH", 0, 0xFFFF, 0, 0xFFFF) * (1 + max(3, len([1 for number, _d in channels if number >= 0])))
        more += struct.pack(">I", len(ranges)) + ranges + short
        extras = [(b"luni", unicode_text(name, False)), (b"lyid", struct.pack(">I", self.number)), *extras]
        more += b"".join(_block(key, data, self.big) for key, data in extras)
        return out + struct.pack(">I", len(more)) + more, b"".join(data for _number, data in channels)

    def _mask(self, mask: MaskLayer, on: bool) -> tuple:
        outside = mask.outside
        whole = QRect(0, 0, self.width, self.height)
        box = mask.surface.bounds() if outside in (0, 255) else whole
        if box.isEmpty():
            plane, box = b"\0\0", QRect(0, 0, 0, 0)
        else:
            values = np.full((box.height(), box.width()), outside, np.uint8 if self.bits == 8 else np.float32)
            from core.skin_maker.tiles import TILE, keys_in
            for key in keys_in(box):
                value = mask.value(key, 0)
                spot = QRect(key[0] * TILE, key[1] * TILE, TILE, TILE).intersected(box)
                part = np.s_[spot.top() - box.top():spot.bottom() - box.top() + 1, spot.left() - box.left():spot.right() - box.left() + 1]
                y, x = spot.top() - key[1] * TILE, spot.left() - key[0] * TILE
                values[part] = value if np.ndim(value) == 0 else value[y:y + spot.height(), x:x + spot.width()]
            plane = self._plane(values)
        return (struct.pack(">4iBB", box.top(), box.left(), box.top() + box.height(), box.left() + box.width(), 255 if outside == 255 else 0, 0 if on else 2)
                + b"\0\0", plane)

    def _common(self, layer: Layer) -> list:
        locks = layer.lock_alpha | layer.lock_pixels << 1 | layer.lock_position << 2
        out = [(b"clbl", b"\1\0\0\0"), (b"infx", b"\0\0\0\0"), (b"knko", b"\0\0\0\0"), (b"lspf", struct.pack(">I", locks)), (b"lclr", bytes(8))]
        if layer.fill < 1:
            out.append((b"iOpa", bytes((round(layer.fill * 255), 0, 0, 0))))
        effects = _styles(layer)
        if effects is not None:
            out.insert(0, (b"lfx2", effects))
        return out

    def layers(self, several: list) -> list:
        out = []
        nothing = [(number, b"\0\0") for number in (-1, 0, 1, 2)]
        for layer in several:
            if isinstance(layer, GroupLayer):
                out.append(self.record("</Layer group>", QRect(), nothing, "normal", None, [(b"lsct", struct.pack(">I", 3))], 16))
                out += self.layers(layer.children)
                section = struct.pack(">I", 1 if layer.open else 2) + b"8BIM" + _KEYS.get(layer.mode, b"norm")
                out.append(self.record(layer.name, QRect(), nothing, "normal" if layer.mode == "pass" else layer.mode, layer,
                                       [(b"lsct", section), *self._common(layer)], 16))
            elif isinstance(layer, AdjustLayer):
                out.append(self.record(layer.name, QRect(), nothing, layer.mode, layer, [*(_adjustment(layer) or ()), *self._common(layer)], 16))
            else:
                extras = []
                if isinstance(layer, VectorLayer):
                    extras = (_smart(layer) if layer.content == inside.SMART else _shape(layer, self.width, self.height)) or []
                    surface = layer.to_surface()
                else:
                    surface = layer.surface
                box = surface.bounds()
                channels = nothing if box.isEmpty() else list(zip((-1, 0, 1, 2), self._planes(surface, box)))
                out.append(self.record(layer.name, box if not box.isEmpty() else QRect(), channels, layer.mode, layer, [*extras, *self._common(layer)],
                                       16 if extras and layer.content != inside.SMART else 0))
            self.done += 1
            self.progress(0.75 * min(1.0, self.done / max(1, self.count)))
        return out

    def _resources(self) -> bytes:
        pack, picture = struct.pack, self.picture
        out = [_resource(1005, pack(">IHHIHH", 72 << 16, 1, 1, 72 << 16, 1, 1)), _resource(1037, pack(">I", 120)), _resource(1049, pack(">I", 30))]
        guides = b"".join(pack(">iB", round(at * 32), axis == "y") for axis, at in picture.guides)
        out.append(_resource(1032, pack(">4I", 1, 576, 576, len(picture.guides)) + guides))
        out.append(_resource(1057, pack(">IB", 1, 1) + unicode_text("BeamSkin Studio", False) + unicode_text("BeamSkin Studio", False) + pack(">I", 1)))
        try:
            from PIL import ImageCms
            out.append(_resource(1039, ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()))
        except Exception as e:
            print(f"[WARNING] skin_maker: no color profile: {e}")
        about = escape(info_text(picture), {'"': "&quot;"})
        out.append(_resource(1060, (
            '<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?><x:xmpmeta xmlns:x="adobe:ns:meta/">'
            '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description rdf:about="" '
            'xmlns:xmp="http://ns.adobe.com/xap/1.0/" xmp:CreatorTool="BeamSkin Studio" '
            f'xmlns:{INFO}="urn:{INFO}:1" {INFO}:about="{about}"/></rdf:RDF></x:xmpmeta><?xpacket end="w"?>').encode()))
        channels = getattr(picture, "channels", ())
        if channels:
            names = [c.name for c in channels]
            out.append(_resource(1006, b"".join(bytes((len(n),)) + n for n in (name.encode("mac-roman", "replace")[:255] for name in names))))
            out.append(_resource(1045, b"".join(unicode_text(name) for name in names)))
            out.append(_resource(1077, pack(">I", 1) + b"".join(
                pack(">H4HHB", *_sixteen(c.color), round(c.opacity * 100), 0) for c in channels)))
        number = 2000
        for path in getattr(picture, "paths", ()):
            if path.path.isEmpty():
                continue
            out.append(_resource(1025 if path.working else number, _full_path(path.path, self.width, self.height), "" if path.working else path.name))
            number += not path.working
        return b"".join(out)

    def merged(self, f) -> None:
        channels = getattr(self.picture, "channels", ())
        sizes, rows = [[] for _ in range(4)], [[] for _ in range(4)]

        def made(top):
            band = self.picture.rows(top, min(_BAND, self.height - top), fine=True)
            texels = band[..., 2::-1] + ((255 if self.bits == 8 else 65535) - band[..., 3:])
            return [self._packed(plane) for plane in (texels[..., 0], texels[..., 1], texels[..., 2], band[..., 3])]
        for n, planes in enumerate(self.pool.map(made, range(0, self.height, _BAND))):
            for i, (size, data) in enumerate(planes):
                sizes[i].append(size)
                rows[i].append(data)
            self.progress(0.75 + 0.2 * min(1.0, (n + 1) * _BAND / self.height))
        for channel in channels:
            size, data = self._packed(channel.surface.read(QRect(0, 0, self.width, self.height)))
            sizes.append([size])
            rows.append([data])
        f.write(b"\0\1" + b"".join(self._counts(np.concatenate(part)) for part in sizes))
        for part in rows:
            for data in part:
                f.write(data)

    def write(self, f, layers: list) -> None:
        self.done, self.count = 0, sum(1 + (len(list(layer.walk())) if isinstance(layer, GroupLayer) else 0) for layer in layers)
        channels = getattr(self.picture, "channels", ())
        f.write(b"8BPS" + struct.pack(">H6xHIIHH", 2 if self.big else 1, 4 + len(channels), self.height, self.width, self.bits, 3) + struct.pack(">I", 0))
        resources = self._resources()
        f.write(struct.pack(">I", len(resources)) + resources)
        long = "Q" if self.big else "I"
        records = self.layers(layers)
        linked = _linked((one for layer in layers for one in (layer, *(layer.walk() if isinstance(layer, GroupLayer) else ()))), self.big, self.notes)
        inner = struct.pack(">h", -len(records)) + b"".join(head for head, _texels in records)
        length = len(inner) + sum(len(texels) for _head, texels in records)
        fill = -length % 4
        if self.bits > 8:
            inner = b"8BIMMt16" + struct.pack(">" + long, 0) + b"8BIMLr16" + struct.pack(">" + long, length + fill) + inner
            whole = struct.calcsize(">" + long) + 4 + len(inner) + sum(len(texels) for _head, texels in records) + fill + len(linked)
            if not self.big and whole > _MOST - (1 << 26):
                raise TooMuch("file")
            f.write(struct.pack(">" + long, whole) + struct.pack(">" + long, 0) + struct.pack(">I", 0) + inner)
            for _head, texels in records:
                f.write(texels)
            f.write(b"\0" * fill + linked)
            self.merged(f)
            if not self.big and f.tell() > _MOST:
                raise TooMuch("file")
            return
        whole = struct.calcsize(">" + long) + length + fill + 4 + len(linked)
        if not self.big and whole > _MOST - (1 << 26):
            raise TooMuch("file")
        f.write(struct.pack(">" + long, whole) + struct.pack(">" + long, length + fill) + inner)
        for _head, texels in records:
            f.write(texels)
        f.write(b"\0" * fill + struct.pack(">I", 0) + linked)
        self.merged(f)
        if not self.big and f.tell() > _MOST:
            raise TooMuch("file")


def write_psd(path: str, picture, big: bool = False, progress: Callable = lambda done: None) -> set:
    plainer = Plainer(picture.width, picture.height, ("groups", "pass", "masks", "clip", "styles", "fill", "vector"), _KEYS, adjusts)
    layers = with_paint_areas(plainer, picture.root.children)
    for layer in picture.layers():
        if isinstance(layer, VectorLayer) and (_smart(layer) if layer.content == inside.SMART else _shape(layer, picture.width, picture.height)) is None:
            plainer.notes.add({"text": "text", inside.SMART: "smart"}.get(layer.content, "shapes"))
    writer = _Writer(picture, big, progress)
    try:
        with open(path, "wb") as f:
            writer.write(f, layers)
    finally:
        writer.pool.shutdown(cancel_futures=True)
    progress(1.0)
    return plainer.notes | writer.notes


__all__ = ["adjusts", "descriptor", "path_records", "unicode_text", "write_psd"]
