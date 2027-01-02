from __future__ import annotations

import colorsys
import json
import math
import os
import re
import shutil
import struct
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from core.skin_maker import brush_tips
from core.skin_maker.psd import Damaged, _color, _descriptor, _path, _plain_color, _Reader, styles_of

BRUSHES, PATTERNS, GRADIENTS, SWATCHES, STYLES = "brushes", "patterns", "gradients", "swatches", "styles"
CURVES, LEVELS, TABLES, SHAPES = "curves", "levels", "tables", "shapes"
KINDS = (BRUSHES, PATTERNS, GRADIENTS, SWATCHES, STYLES, CURVES, LEVELS, TABLES, SHAPES)
ENDINGS = {".abr": BRUSHES, ".gbr": BRUSHES, ".gih": BRUSHES, ".vbr": BRUSHES, ".pat": PATTERNS, ".grd": GRADIENTS, ".ggr": GRADIENTS,
           ".aco": SWATCHES, ".ase": SWATCHES, ".act": SWATCHES, ".gpl": SWATCHES, ".txt": SWATCHES, ".asl": STYLES, ".acv": CURVES,
           ".alv": LEVELS, ".cube": TABLES, ".csh": SHAPES, ".xaml": SHAPES}
_SIDE = 4096


@dataclass
class Found:
    kind: str
    name: str
    items: list = field(default_factory=list)
    left_out: int = 0


def read(path: str) -> Found:
    stem, ext = os.path.splitext(os.path.basename(path))
    ext = ext.lower()
    if ext not in ENDINGS:
        raise Damaged(f"unknown kind {ext}")
    if os.path.getsize(path) > 1 << 30:
        raise Damaged("too large")
    with open(path, "rb") as f:
        data = f.read()
    found = Found(ENDINGS[ext], stem)
    try:
        {".abr": _abr, ".gbr": _gbr, ".gih": _gih, ".vbr": _vbr, ".pat": _pat, ".grd": _grd, ".ggr": _ggr, ".aco": _aco, ".ase": _ase, ".act": _act,
         ".gpl": _gpl, ".txt": _txt, ".asl": _asl, ".acv": _acv, ".alv": _alv, ".cube": _cube, ".csh": _csh, ".xaml": _xaml}[ext](data, found)
    except (struct.error, IndexError, KeyError, TypeError, UnicodeError, OverflowError, ZeroDivisionError) as e:
        if not found.items:
            raise Damaged(f"{type(e).__name__}: {e}") from None
    if not found.items:
        raise Damaged("nothing in it")
    return found


def _wide_text(r: _Reader) -> str:
    return bytes(r.take(2 * r.one("I"))).decode("utf-16-be", "replace").rstrip("\0")


def _short_text(r: _Reader) -> str:
    return bytes(r.take(r.one("B"))).decode("latin-1")


def _samples(r: _Reader, width: int, height: int) -> np.ndarray:
    depth, packed = r.one("H"), r.one("B")
    if not 0 < width <= _SIDE or not 0 < height <= _SIDE or depth not in (1, 8, 16):
        raise Damaged("a picture of an unusual size")
    wide = width * depth // 8 if depth > 1 else (width + 7) // 8
    if packed:
        counts = r.several(f"{height}H")
        rows = b"".join(_unpacked(bytes(r.take(count)), wide) for count in counts)
    else:
        rows = bytes(r.take(wide * height))
    if depth == 1:
        return np.unpackbits(np.frombuffer(rows, np.uint8).reshape(height, wide), axis=1)[:, :width] * np.uint8(255)
    if depth == 16:
        return (np.frombuffer(rows, ">u2").reshape(height, width) >> 8).astype(np.uint8)
    return np.frombuffer(rows, np.uint8).reshape(height, width)


def _unpacked(data: bytes, wide: int) -> bytes:
    out, at = bytearray(), 0
    while at < len(data) and len(out) < wide:
        count = data[at]
        at += 1
        if count < 128:
            out += data[at:at + count + 1]
            at += count + 1
        elif count > 128:
            out += data[at:at + 1] * (257 - count)
            at += 1
    return bytes(out[:wide].ljust(wide, b"\0"))


def color_of(d) -> str:
    c = d.get("Clr ") if isinstance(d, dict) else None
    if not isinstance(c, dict):
        return "#000000"
    if "Brgh" in c and "Strt" in c:
        rgb = colorsys.hsv_to_rgb(c.get("H   ", 0) / 360 % 1, c["Strt"] / 100, c["Brgh"] / 100)
    elif "Cyn " in c:
        black = 1 - c.get("Blck", 0) / 100
        rgb = [(1 - c.get(ink, 0) / 100) * black for ink in ("Cyn ", "Mgnt", "Ylw ")]
    elif "Lmnc" in c:
        return _plain_color(7, (round(c["Lmnc"] * 100), *(round(c.get(k, 0) * 100) & 0xffff for k in ("A   ", "B   "))))
    elif "redFloat" in c:
        rgb = [c.get(k, 0) for k in ("redFloat", "greenFloat", "blueFloat")]
    else:
        return _color(d)
    return _hex(*(255 * v for v in rgb))


def _hex(red: float, green: float, blue: float) -> str:
    return "#" + "".join(f"{min(255, max(0, round(v))):02x}" for v in (red, green, blue))


def _abr(data: bytes, found: Found) -> None:
    r = _Reader(data)
    version = r.one("H")
    if version in (1, 2):
        for i in range(r.one("H")):
            kind, part = r.one("H"), r.part(r.one("I"))
            part.take(4)
            spacing = part.one("H")
            if kind == 1:
                size, roundness, angle, hardness = part.several("HHhH")
                found.items.append({"name": "", "size": size, "roundness": roundness, "angle": angle, "hardness": hardness, "spacing": spacing})
                continue
            name = _wide_text(part) if version == 2 else ""
            part.take(9)
            top, left, bottom, right = part.several("4i")
            found.items.append({"name": name, "size": max(right - left, bottom - top), "spacing": spacing,
                                "frames": [_samples(part, right - left, bottom - top)]})
        return
    if version not in (6, 7, 9, 10):
        raise Damaged(f"brushes of version {version}")
    short, pictures, order, known = r.one("H"), {}, [], None
    while r.left >= 12:
        r.take(4)
        kind, part = bytes(r.take(4)), r.part(r.one("I"))
        r.take(min(r.left, -(part.end - part.at) % 4))
        if kind == b"samp":
            while part.left > 4:
                length = part.one("I")
                one = part.part(min(length, part.left))
                part.take(min(part.left, -length % 4))
                name = _short_text(one)
                one.at = one.at + (10 if short == 1 else 264)
                top, left, bottom, right = one.several("4i")
                try:
                    pictures[name] = _samples(one, right - left, bottom - top)
                    order.append(name)
                except Damaged:
                    found.left_out += 1
        elif kind == b"desc":
            part.take(4)
            known = _descriptor(part)
    for d in (known or {}).get("Brsh", ()):
        item = _brush_of(d, pictures)
        if item is None:
            found.left_out += 1
        else:
            found.items.append(item)
    if not found.items:
        found.items = [{"name": "", "size": max(pictures[n].shape), "spacing": 25, "frames": [pictures[n]]} for n in order]


def _brush_of(d: dict, pictures: dict) -> Optional[dict]:
    tip = d.get("Brsh", {})
    item = {"name": d.get("Nm  ") or tip.get("Nm  ", ""), "size": round(tip.get("Dmtr", 30)), "angle": round(tip.get("Angl", 0)),
            "roundness": round(tip.get("Rndn", 100)), "spacing": round(tip.get("Spcn", 25)) if tip.get("Intr", True) else 5}
    if "sampledData" in tip:
        if tip["sampledData"] not in pictures:
            return None
        item["frames"] = [pictures[tip["sampledData"]]]
    elif "Hrdn" in tip:
        item["hardness"] = round(tip["Hrdn"])
    else:
        return None
    if d.get("useTipDynamics"):
        item["size_jitter"] = round(d.get("szVr", {}).get("jitter", 0))
        turn = d.get("angleDynamics", {})
        item["angle_jitter"], item["follow"] = round(turn.get("jitter", 0)), turn.get("bVTy") in (6, 7)
        item["pressure_size"] = d.get("szVr", {}).get("bVTy") == 2
    if d.get("useScatter"):
        item["scatter"] = min(1000, round(d.get("scatterDynamics", {}).get("jitter", 0)))
    return item


def _gbr_part(data: bytes, at: int) -> tuple:
    head, version, width, height, channels = struct.unpack_from(">5I", data, at)
    spacing, skip = 10, 20
    if version > 1:
        if data[at + 20:at + 24] != b"GIMP":
            raise Damaged("no brush of GIMP")
        spacing, skip = struct.unpack_from(">I", data, at + 24)[0], 28
    if not (0 < width <= _SIDE and 0 < height <= _SIDE and channels in (1, 2, 4)):
        raise Damaged("a brush of an unusual size")
    name = data[at + skip:at + head].split(b"\0")[0].decode("utf-8", "replace")
    many = channels if version != 3 else 2
    texels = np.frombuffer(data, np.uint8, width * height * many, at + head)
    if version == 3:
        texels = (texels.view(">f2").astype(np.float32).clip(0, 1) * 255).astype(np.uint8) if texels.size else texels
        many = 1
    picture = texels.reshape(height, width, many)
    return name, picture if many == 4 else picture[..., -1], spacing, at + head + texels.size * (2 if version == 3 else 1)


def _gbr(data: bytes, found: Found) -> None:
    name, picture, spacing, _end = _gbr_part(data, 0)
    found.items.append({"name": name, "size": max(picture.shape[:2]), "spacing": spacing, "frames": [picture]})


def _gih(data: bytes, found: Found) -> None:
    name, _, rest = data.partition(b"\n")
    how, _, _rest = rest.partition(b"\n")
    count, at, frames, spacing = int(how.split()[0]), len(name) + len(how) + 2, [], 20
    for _ in range(min(count, 400)):
        try:
            _name, picture, spacing, at = _gbr_part(data, at)
        except (Damaged, struct.error, ValueError):
            break
        frames.append(picture)
    if frames:
        told = re.search(rb"selection:|sel0:(\w+)", how)
        found.items.append({"name": name.decode("utf-8", "replace").strip(), "size": max(max(f.shape[:2]) for f in frames), "spacing": spacing,
                            "frames": frames, "turns": bool(told and told.group(1) in (b"angular",)),
                            "in_order": bool(told and told.group(1) == b"incremental")})


def _vbr(data: bytes, found: Found) -> None:
    lines = [line.strip() for line in data.decode("utf-8", "replace").splitlines()]
    if lines[0] != "GIMP-VBR":
        raise Damaged("no brush of GIMP")
    shape = lines[3] if lines[1].startswith("1.5") else "circle"
    numbers = [float(v) for v in lines[4 if lines[1].startswith("1.5") else 3:] if v]
    if lines[1].startswith("1.5"):
        spacing, radius, spikes, hardness, aspect, angle = numbers[:6]
    else:
        (spacing, radius, hardness, aspect, angle), spikes = numbers[:5], 2
    item = {"name": lines[2], "size": max(1, round(2 * radius)), "spacing": round(spacing), "angle": round(angle), "roundness": round(100 / max(1.0, aspect))}
    if shape.lower() == "circle" and spikes <= 2:
        item["hardness"] = round(hardness * 100)
    else:
        item["frames"] = [_spiked(shape.lower(), int(spikes), hardness, aspect)]
        item["roundness"] = 100
        item["angle"] = round(angle)
    found.items.append(item)


def _spiked(shape: str, spikes: int, hardness: float, aspect: float) -> np.ndarray:
    y, x = (np.mgrid[0:256, 0:256] - 127.5) / 126
    way, far = np.arctan2(y, x), np.hypot(x, y)
    step = math.pi / max(1, spikes)
    way = (way + step) % (2 * step) - step if spikes > 2 else way
    a, b = far * np.cos(way), far * np.sin(way) * max(1.0, aspect)
    d = {"square": np.maximum(abs(a), abs(b)), "diamond": abs(a) + abs(b)}.get(shape, np.hypot(a, b))
    hard = min(0.995, max(0.0, hardness))
    return (np.clip((1 - d) / (1 - hard), 0, 1) * 255).astype(np.uint8)


def _pat(data: bytes, found: Found) -> None:
    if data[20:24] == b"GPAT":
        head, _version, width, height, channels = struct.unpack_from(">5I", data)
        if not (0 < width <= _SIDE and 0 < height <= _SIDE and channels in (1, 2, 3, 4)):
            raise Damaged("a pattern of an unusual size")
        texels = np.frombuffer(data, np.uint8, width * height * channels, head).reshape(height, width, channels)
        found.items.append({"name": data[24:head].split(b"\0")[0].decode("utf-8", "replace"), "picture": _four(texels)})
        return
    r = _Reader(data)
    if bytes(r.take(4)) != b"8BPT":
        raise Damaged("no pattern")
    r.take(2)
    for _ in range(r.one("I")):
        found.items.append(_one_pattern(r))


def _four(texels: np.ndarray) -> np.ndarray:
    many = texels.shape[2]
    color = texels[..., :1].repeat(3, 2) if many < 3 else texels[..., :3]
    alpha = texels[..., -1:] if many in (2, 4) else np.full_like(texels[..., :1], 255)
    return np.ascontiguousarray(np.concatenate([color, alpha], 2))


def _one_pattern(r: _Reader) -> dict:
    _version, mode, height, width = r.several("IIHH")
    name, _id = _wide_text(r), _short_text(r)
    palette = np.frombuffer(bytes(r.take(768)), np.uint8).reshape(256, 3) if mode == 2 else None
    if mode == 2:
        r.take(4)
    r.take(4)
    part = r.part(r.one("I"))
    part.take(16)
    planes = {}
    for i in range(part.one("I") + 2):
        if part.left < 4 or not part.one("I"):
            continue
        one = part.part(part.one("I"))
        if one.left < 23:
            continue
        one.take(4)
        top, left, bottom, right = one.several("4I")
        planes[i] = _samples(one, right - left, bottom - top)
    color = [planes[i] for i in sorted(planes) if i < 24]
    if not color or not (0 < width <= _SIDE and 0 < height <= _SIDE):
        raise Damaged("a pattern without a picture")
    if palette is not None:
        out = palette[color[0]]
    elif mode == 4 and len(color) >= 4:
        out = (np.stack(color[:3], -1).astype(np.uint16) * color[3][..., None] // 255).astype(np.uint8)
    else:
        out = np.stack(color[:3] if mode == 3 and len(color) >= 3 else color[:1] * 3, -1)
    clear = next((planes[i] for i in sorted(planes) if i >= 24), None)
    alpha = np.full(out.shape[:2], 255, np.uint8) if clear is None or clear.shape != out.shape[:2] else clear
    return {"name": name, "picture": np.ascontiguousarray(np.dstack([out, alpha]))}


def _grd(data: bytes, found: Found) -> None:
    r = _Reader(data)
    if bytes(r.take(4)) != b"8BGR":
        raise Damaged("no gradients")
    if r.one("H") >= 5:
        r.take(4)
        for d in _descriptor(r).get("GrdL", ()):
            d = d.get("Grad", d)
            name = d.get("Nm  ", "").rpartition("=")[2]
            colors = [(s.get("Lctn", 0) / 4096, {"FrgC": "first", "BckC": "second"}.get(s.get("Type"), "") or color_of(s)) for s in d.get("Clrs", ())]
            clear = [(s.get("Lctn", 0) / 4096, s.get("Opct", 100) / 100) for s in d.get("Trns", ())]
            _add_gradient(found, name, colors, clear)
        return
    for _ in range(r.one("H")):
        name = _short_text(r)
        colors = []
        for _stop in range(r.one("H")):
            at, _middle, space, *parts = r.several("IIH4H")
            colors.append((at / 4096, {1: "first", 2: "second"}.get(r.one("H"), "") or _plain_color(space, parts)))
        clear = []
        for _stop in range(r.one("H")):
            at, _middle, alpha = r.several("IIH")
            clear.append((at / 4096, alpha / 255))
        r.take(min(6, r.left))
        _add_gradient(found, name, colors, clear)


def _add_gradient(found: Found, name: str, colors: list, clear: list) -> None:
    if not colors:
        found.left_out += 1
        return
    colors, clear = sorted(colors, key=lambda c: c[0]), sorted(clear) or [(0.0, 1.0)]
    stops = []
    for at in sorted({round(min(1.0, max(0.0, at)), 5) for at, _v in (*colors, *clear)} | {0.0, 1.0}):
        exact = next((c for a, c in colors if abs(a - at) < 1e-4), None)
        if exact is None:
            before = next((c for c in reversed(colors) if c[0] <= at), colors[0])
            after = next((c for c in colors if c[0] >= at), colors[-1])
            exact = before[1] if at - before[0] <= after[0] - at or before is after else after[1]
            if before is not after and before[1][0] == after[1][0] == "#":
                part = (at - before[0]) / max(1e-6, after[0] - before[0])
                exact = _hex(*(a + (b - a) * part for a, b in zip(_parts(before[1]), _parts(after[1]))))
        stops.append((at, exact, round(float(np.interp(at, [a for a, _v in clear], [v for _a, v in clear])), 4)))
    found.items.append({"name": name, "stops": stops})


def _parts(color: str) -> list:
    return [int(color[i:i + 2], 16) for i in (1, 3, 5)]


def _ggr(data: bytes, found: Found) -> None:
    lines = data.decode("utf-8", "replace").splitlines()
    if not lines[0].startswith("GIMP Gradient"):
        raise Damaged("no gradient of GIMP")
    name, lines = (lines[1][5:].strip(), lines[2:]) if lines[1].startswith("Name:") else (found.name, lines[1:])
    stops = []
    for line in lines[1:1 + int(lines[0])]:
        parts = line.split()
        left, middle, right, *colors = (float(v) for v in parts[:11])
        a, b, how, system = np.array(colors[:4]), np.array(colors[4:]), int(parts[11]), int(parts[12])
        ends = [{1: "first", 2: "first", 3: "second", 4: "second"}.get(int(parts[i]) if len(parts) > i else 0, "") for i in (13, 14)]
        part = (middle - left) / (right - left) if right > left else 0.5
        many = [0.0, 1.0] if how == 0 and not system and abs(part - 0.5) < 0.01 else [0.0, part, 1.0] if how == 0 and not system else [i / 8 for i in range(9)]
        if how == 5:
            many = [0.0, part - 1e-4, part, 1.0]
        for t in many:
            by = 0.5 * t / part if t < part else 1.0 if t >= 1 or part >= 1 else 0.5 + 0.5 * (t - part) / (1 - part)
            by = {1: lambda: t ** (math.log(0.5) / math.log(min(0.999, max(0.001, part)))) if t else 0.0, 2: lambda: (math.sin(math.pi * (by - 0.5)) + 1) / 2,
                  3: lambda: math.sqrt(max(0.0, 1 - (by - 1) ** 2)), 4: lambda: 1 - math.sqrt(max(0.0, 1 - by * by)), 5: lambda: float(t >= part)}.get(how, lambda: by)()
            color = a + (b - a) * by
            if system:
                (h, s, v), (h2, s2, v2) = colorsys.rgb_to_hsv(*a[:3]), colorsys.rgb_to_hsv(*b[:3])
                h2 += int(h2 < h) if system == 1 else -int(h2 > h)
                color[:3] = colorsys.hsv_to_rgb((h + (h2 - h) * by) % 1, s + (s2 - s) * by, v + (v2 - v) * by)
            own = ends[0] if t <= 0 else ends[1] if t >= 1 else ""
            stops.append((round(left + (right - left) * t, 5), own or _hex(*(255 * color[:3])), round(float(color[3]), 4)))
    tidy = [s for i, s in enumerate(stops) if i == 0 or s != stops[i - 1]]
    found.items.append({"name": name, "stops": tidy})


def _aco(data: bytes, found: Found) -> None:
    r = _Reader(data)
    while r.left >= 4:
        version, count = r.several("HH")
        items = []
        for _ in range(count):
            space, *parts = r.several("5H")
            name = _wide_text(r) if version == 2 else ""
            if space == 1:
                color = _hex(*(255 * v for v in colorsys.hsv_to_rgb(parts[0] / 65536, parts[1] / 65535, parts[2] / 65535)))
            elif space == 2:
                color = _hex(*(255 * p / 65535 * parts[3] / 65535 for p in parts[:3]))
            elif space in (0, 7, 8):
                color = _plain_color(space, parts)
            else:
                found.left_out += 1
                continue
            items.append({"name": name, "color": color})
        found.items = items


def _ase(data: bytes, found: Found) -> None:
    r = _Reader(data)
    if bytes(r.take(4)) != b"ASEF":
        raise Damaged("no colours")
    r.take(4)
    for _ in range(r.one("I")):
        kind, part = r.one("H"), r.part(r.one("I"))
        if kind != 1:
            continue
        name, model = bytes(part.take(2 * part.one("H"))).decode("utf-16-be", "replace").rstrip("\0"), bytes(part.take(4))
        if model == b"RGB ":
            color = _hex(*(255 * v for v in part.several("3f")))
        elif model == b"CMYK":
            *inks, black = part.several("4f")
            color = _hex(*(255 * (1 - ink) * (1 - black) for ink in inks))
        elif model == b"LAB ":
            light, a, b = part.several("3f")
            color = _plain_color(7, (round(light * 10000), round(a * 100) & 0xffff, round(b * 100) & 0xffff))
        elif model == b"Gray":
            color = _hex(*[255 * part.one("f")] * 3)
        else:
            found.left_out += 1
            continue
        found.items.append({"name": name, "color": color})


def _act(data: bytes, found: Found) -> None:
    count = struct.unpack_from(">H", data, 768)[0] if len(data) >= 772 else 256
    for i in range(min(256, count or 256)):
        found.items.append({"name": "", "color": _hex(*data[3 * i:3 * i + 3])})


def _gpl(data: bytes, found: Found) -> None:
    lines = data.decode("utf-8", "replace").splitlines()
    if not lines[0].startswith("GIMP Palette"):
        raise Damaged("no palette of GIMP")
    for line in lines[1:]:
        if line.startswith("Name:"):
            found.name = line[5:].strip() or found.name
            continue
        parts = re.match(r"\s*(\d+)\s+(\d+)\s+(\d+)\s*(.*)", line)
        if parts:
            found.items.append({"name": parts.group(4).strip(), "color": _hex(*(int(parts.group(i)) for i in (1, 2, 3)))})


def _txt(data: bytes, found: Found) -> None:
    words = [line.split(";")[0].strip().lstrip("#") for line in data[:1 << 20].decode("utf-8-sig", "replace").splitlines()]
    words = [w for w in words if w]
    good = [w for w in words if re.fullmatch("[0-9a-fA-F]{6}|[0-9a-fA-F]{8}", w)]
    if not good or len(good) < len(words):
        raise Damaged("no palette of Paint.NET")
    found.items = [{"name": "", "color": "#" + w[-6:].lower()} for w in good]


def _asl(data: bytes, found: Found) -> None:
    r = _Reader(data)
    r.take(2)
    if bytes(r.take(4)) != b"8BSL":
        raise Damaged("no styles")
    r.take(2)
    r.part(r.one("I"))
    for _ in range(r.one("I")):
        length = r.one("I")
        part = r.part(length)
        r.take(min(r.left, -length % 4))
        part.take(4)
        name = _descriptor(part).get("Nm  ", "")
        part.take(4)
        effects = _descriptor(part).get("Lefx", {})
        made = styles_of(effects, 120.0) if isinstance(effects, dict) else {}
        if made:
            found.items.append({"name": name.rpartition("=")[2], "styles": made})
        else:
            found.left_out += 1


def _acv(data: bytes, found: Found) -> None:
    r = _Reader(data)
    _version, count = r.several("HH")
    curve = {}
    for i in range(count):
        points = [r.several("HH") for _ in range(r.one("H"))]
        name = {0: "rgb", 1: "r", 2: "g", 3: "b"}.get(i)
        if name and points:
            curve[name] = [[min(255, x), min(255, y)] for y, x in points]
    if curve:
        found.items.append({"name": found.name, "values": {"curve": {"rgb": [[0, 0], [255, 255]], **curve}}})


def _alv(data: bytes, found: Found) -> None:
    r, out = _Reader(data), {"channel": "rgb"}
    r.take(2)
    for before in ("", "r_", "g_", "b_"):
        black, white, low, high, gamma = r.several("5H")
        out.update({before + "black": min(254, black), before + "white": min(255, max(1, white)), before + "out_black": min(255, low),
                    before + "out_white": min(255, high), before + "gamma": min(9.99, max(0.1, gamma / 100))})
    found.items.append({"name": found.name, "values": out})


def cube(data: bytes) -> tuple:
    name, side, flat, low, high, rows = "", 0, 0, (0.0,) * 3, (1.0,) * 3, []
    for line in data.decode("utf-8", "replace").splitlines():
        line = line.split("#")[0].strip()
        if not line:
            continue
        if line[0].isalpha():
            word, _, rest = line.partition(" ")
            if word == "TITLE":
                name = rest.strip().strip('"')
            elif word == "LUT_3D_SIZE":
                side = int(rest)
            elif word == "LUT_1D_SIZE":
                flat = int(rest)
            elif word == "DOMAIN_MIN":
                low = tuple(float(v) for v in rest.split()[:3])
            elif word == "DOMAIN_MAX":
                high = tuple(float(v) for v in rest.split()[:3])
            continue
        rows.append(line)
    values = np.array(" ".join(rows).split(), np.float32)
    if side and 2 <= side <= 128 and values.size == side ** 3 * 3:
        return name, values.reshape(side, side, side, 3), low, high
    if flat and 2 <= flat <= 65536 and values.size == flat * 3:
        return name, values.reshape(flat, 3), low, high
    raise Damaged("no colour table")


def _cube(data: bytes, found: Found) -> None:
    name, _values, _low, _high = cube(data)
    found.items.append({"name": name or found.name, "data": data})


def _csh(data: bytes, found: Found) -> None:
    r = _Reader(data)
    if bytes(r.take(4)) != b"cush":
        raise Damaged("no shapes")
    _version, count = r.several("II")
    for _ in range(count):
        name = _wide_text(r)
        r.take(-(r.at) % 4)
        r.take(4)
        length = r.one("I")
        part = r.part(length)
        r.take(min(r.left, -(r.at) % 4))
        _short_text(part)
        top, left, bottom, right = part.several("4i")
        path = _path(part, max(1, right - left), max(1, bottom - top), _everything(right - left, bottom - top))
        _add_shape(found, name.rpartition("=")[2], path)


def _add_shape(found: Found, name: str, path) -> None:
    from PySide6.QtGui import QTransform
    box = path.boundingRect()
    if box.isEmpty():
        found.left_out += 1
        return
    fit = QTransform.fromTranslate(-box.x(), -box.y()) * QTransform.fromScale(1 / box.width(), 1 / box.height())
    found.items.append({"name": name, "points": points_of(fit.map(path)), "wide": round(box.width() / box.height(), 4)})


def _xaml(data: bytes, found: Found) -> None:
    from core.skin_maker.xaml_shapes import shape_in
    shape = shape_in(data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"))
    if shape is not None:
        _add_shape(found, shape[0] or found.name, shape[1])


def _everything(width: int, height: int):
    from PySide6.QtGui import QPainterPath
    path = QPainterPath()
    path.addRect(-width, -height, 3 * width, 3 * height)
    return path


def points_of(path) -> list:
    return [[path.elementAt(i).type.value, round(path.elementAt(i).x, 5), round(path.elementAt(i).y, 5)] for i in range(path.elementCount())]


def path_of(points: list):
    from PySide6.QtGui import QPainterPath
    path, i = QPainterPath(), 0
    while i < len(points):
        kind, x, y = points[i]
        if kind == 0:
            path.moveTo(x, y)
        elif kind == 1:
            path.lineTo(x, y)
        elif kind == 2 and i + 2 < len(points):
            path.cubicTo(x, y, *points[i + 1][1:], *points[i + 2][1:])
            i += 2
        i += 1
    return path


folder = ""
_known: dict = {}


@dataclass
class Set:
    kind: str
    name: str
    path: str
    items: list


def _file_name(text: str, most: int = 60) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", text).strip(" .")[:most] or "Set"


def keep(found: list, name: str) -> Set:
    from PIL import Image
    from PIL.PngImagePlugin import PngInfo
    kind = found[0].kind
    place = os.path.join(folder, kind, _file_name(name))
    os.makedirs(place, exist_ok=True)
    listing = os.path.join(place, "set.json")
    try:
        with open(listing, encoding="utf-8") as f:
            items = json.load(f)["items"]
    except (OSError, ValueError, KeyError):
        items = []
    names = {item.get("name") for item in items}
    used = {n.casefold() for n in os.listdir(place)}

    def new_file(stem: str, ext: str) -> str:
        stem, number = _file_name(stem, 40), 1
        while f"{stem}{'' if number == 1 else f' {number}'}{ext}".casefold() in used:
            number += 1
        made = f"{stem}{'' if number == 1 else f' {number}'}{ext}"
        used.add(made.casefold())
        return made
    for one in found:
        for i, item in enumerate(one.items):
            item = dict(item)
            item["name"] = item.get("name") or (one.name if len(one.items) == 1 else f"{one.name} {i + 1}")
            if kind not in (SWATCHES,) and item["name"] in names:
                items = [old for old in items if old.get("name") != item["name"]]
            names.add(item["name"])
            if "frames" in item:
                frames = [_shrunk(f) for f in item.pop("frames")]
                side = max(max(f.shape[:2]) for f in frames)
                color = any(f.ndim == 3 for f in frames)
                sheet = Image.new("RGBA" if color else "L", (side, side * len(frames)))
                for n, frame in enumerate(frames):
                    if color and frame.ndim == 2:
                        frame = np.dstack([np.zeros((*frame.shape, 3), np.uint8), frame])
                    sheet.paste(Image.fromarray(np.ascontiguousarray(frame)), ((side - frame.shape[1]) // 2, side * n + (side - frame.shape[0]) // 2))
                item["file"], note = new_file(item["name"], ".png"), PngInfo()
                note.add_text("frames", str(len(frames)))
                sheet.save(os.path.join(place, item["file"]), "PNG", pnginfo=note)
            elif "picture" in item:
                item["file"] = new_file(item["name"], ".png")
                Image.fromarray(item.pop("picture"), "RGBA").save(os.path.join(place, item["file"]), "PNG")
            elif "data" in item:
                item["file"] = new_file(item["name"], ".cube")
                with open(os.path.join(place, item["file"]), "wb") as f:
                    f.write(item.pop("data"))
            items.append(item)
    with open(listing, "w", encoding="utf-8") as f:
        json.dump({"name": name, "items": items}, f, ensure_ascii=False)
    _known.pop(listing, None)
    return Set(kind, name, place, items)


def _shrunk(frame: np.ndarray) -> np.ndarray:
    if max(frame.shape[:2]) <= brush_tips.MOST:
        return frame
    from PIL import Image
    made = Image.fromarray(np.ascontiguousarray(frame))
    made.thumbnail((brush_tips.MOST, brush_tips.MOST), Image.Resampling.LANCZOS)
    return np.asarray(made)


def listed(kind: str) -> list:
    out, place = [], os.path.join(folder, kind)
    if not folder or not os.path.isdir(place):
        return out
    for name in sorted(os.listdir(place), key=str.casefold):
        path = os.path.join(place, name, "set.json")
        try:
            when = os.stat(path).st_mtime_ns
            if path not in _known or _known[path][0] != when:
                with open(path, encoding="utf-8") as f:
                    said = json.load(f)
                _known[path] = when, Set(kind, str(said["name"]), os.path.dirname(path), [i for i in said["items"] if isinstance(i, dict)])
            out.append(_known[path][1])
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return out


def remove(one: Set) -> bool:
    from PySide6.QtCore import QFile
    _known.pop(os.path.join(one.path, "set.json"), None)
    return QFile(one.path).moveToTrash() or not os.path.isdir(one.path) or bool(shutil.rmtree(one.path, ignore_errors=True)) or not os.path.isdir(one.path)


OWN = "own:"


def shape_name(one: Set, item: dict) -> str:
    return f"{OWN}{os.path.basename(one.path)}|{item.get('name', '')}"


def shape_of(name: str) -> Optional[dict]:
    place, _, wanted = name[len(OWN):].partition("|")
    if name.startswith(OWN):
        for one in listed(SHAPES):
            if os.path.basename(one.path) == place:
                return next((item for item in one.items if item.get("name") == wanted and item.get("points")), None)
    return None


def drop(one: Set, item: dict) -> None:
    left = [i for i in one.items if i is not item and i != item]
    if not left:
        remove(one)
        return
    listing, path = os.path.join(one.path, "set.json"), file_of(one, item) if item.get("file") else ""
    with open(f"{listing}.part", "w", encoding="utf-8") as f:
        json.dump({"name": one.name, "items": left}, f, ensure_ascii=False)
    os.replace(f"{listing}.part", listing)
    _known.pop(listing, None)
    if path and os.path.isfile(path) and not any(i.get("file") == item["file"] for i in left):
        os.remove(path)


def file_of(one: Set, item: dict) -> str:
    return os.path.join(one.path, os.path.basename(str(item.get("file", ""))))


def tip_of(one: Set, item: dict) -> str:
    if item.get("file"):
        return brush_tips.OWN + file_of(one, item)
    return item["shape"] if item.get("shape") in brush_tips.MADE else brush_tips.ROUND
