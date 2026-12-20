from __future__ import annotations

import posixpath

from core.model_preview import bng_material as bm

DESIGN_DIR = "vehicles/common/licenseplates/default"
DEFAULT_TEXT = "BEAMNG"
DEFAULT_FORMAT = "30-15"


def _qimage(data: bytes):
    from PySide6.QtGui import QImage
    image = QImage()
    image.loadFromData(data)
    return None if image.isNull() else image


def _read_image(vfs, vpath: str):
    for candidate in (vpath, posixpath.splitext(vpath)[0] + ".png", posixpath.splitext(vpath)[0] + ".dds"):
        try:
            if vfs.exists(candidate):
                image = _qimage(vfs.read(candidate))
                if image is not None:
                    return image
        except Exception:
            continue
    return None


def _font(vfs, name: str):
    data = bm._read_json(vfs, f"{DESIGN_DIR}/{name}font.json")
    atlas = _read_image(vfs, f"{DESIGN_DIR}/{name}font_d.png")
    if not isinstance(data, dict) or atlas is None:
        return None
    glyphs = {}
    for ch in (data.get("chars") or {}).get("char") or []:
        try:
            glyphs[chr(int(ch["id"]))] = {k: float(ch.get(k, 0)) for k in
                                          ("x", "y", "width", "height", "xoffset", "yoffset", "xadvance")}
        except (KeyError, TypeError, ValueError):
            continue
    try:
        line = float((data.get("common") or {}).get("lineHeight") or 0) or 115.0
    except (TypeError, ValueError):
        line = 115.0
    return glyphs, line, atlas


def _num(value, total: float, default: float) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and value.endswith("%"):
        try:
            return total * float(value[:-1]) / 100.0
        except ValueError:
            return default
    return default


FINISH = {"roughness": 1.0, "metallic": 0.0, "fgRoughness": 0.7, "fgMetallic": 0.0}


def plate_image(vfs, fmt: str = DEFAULT_FORMAT, text: str = DEFAULT_TEXT, coverage_out=None):
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QImage, QPainter

    template = bm._read_json(vfs, f"{DESIGN_DIR}/licensePlate-default.sktemplate.json")
    formats = (template or {}).get("format") if isinstance(template, dict) else None
    if not isinstance(formats, dict) or not formats:
        return None
    spec = formats.get(fmt) or formats.get(DEFAULT_FORMAT) or next(iter(formats.values()))
    try:
        width, height = (int(v) for v in spec.get("size", (512, 256))[:2])
    except (TypeError, ValueError):
        width, height = 512, 256
    image = QImage(width, height, QImage.Format_RGBA8888)
    coverage = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
    coverage.fill(QColor(0, 0, 0, 0))
    cover = QPainter(coverage)
    cover.setRenderHint(QPainter.SmoothPixmapTransform, True)
    background = spec.get("background") or "#ffffff"
    painter = QPainter(image)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    bg = _read_image(vfs, background.lstrip("/")) if "/" in str(background) else None
    if bg is not None:
        image.fill(QColor(0, 0, 0, 0))
        painter.drawImage(QRectF(0, 0, width, height), bg)
    else:
        image.fill(QColor(background) if QColor(background).isValid() else QColor("white"))

    root = spec.get("root") or {}
    pad = root.get("style") or {}
    for child in root.get("children") or []:
        if not isinstance(child, dict) or child.get("type") != "text":
            continue
        font = _font(vfs, str(child.get("font") or "plate"))
        if font is None:
            continue
        glyphs, line, atlas = font
        style = child.get("style") or {}
        inner_w = width - _num(pad.get("paddingLeft"), width, 0) - _num(pad.get("paddingRight"), width, 0)
        box_w = _num(style.get("width"), inner_w, inner_w)
        box_h = _num(style.get("height"), height, height)
        box_x = _num(style.get("left"), width, (width - box_w) / 2.0)
        box_y = _num(style.get("top"), height, (height - box_h) / 2.0)
        size = _num(child.get("fontSize"), height, line)
        spacing = _num(child.get("letterSpacing"), width, 0.0)
        label = str(child.get("text") or "").replace("{plate}", text)
        chars = [glyphs.get(c) or glyphs.get(c.upper()) for c in label]
        chars = [g for g in chars if g is not None]
        if not chars:
            continue
        scale = size / line
        run = sum(g["xadvance"] for g in chars) * scale + spacing * (len(chars) - 1)
        if child.get("fit") == "shrink" and run > box_w:
            shrink = box_w / run
            scale *= shrink
            spacing *= shrink
            run = box_w
        x = box_x + (box_w - run) / 2.0
        y = box_y + (box_h - line * scale) / 2.0
        colour = QColor(str(child.get("color") or "black"))
        tinted = atlas.convertToFormat(QImage.Format_ARGB32_Premultiplied)
        tint = QPainter(tinted)
        tint.setCompositionMode(QPainter.CompositionMode_SourceIn)
        tint.fillRect(tinted.rect(), colour)
        tint.end()
        for g in chars:
            if g["width"] > 0 and g["height"] > 0:
                target = QRectF(x + g["xoffset"] * scale, y + g["yoffset"] * scale,
                                g["width"] * scale, g["height"] * scale)
                source = QRectF(g["x"], g["y"], g["width"], g["height"])
                painter.drawImage(target, tinted, source)
                cover.drawImage(target, atlas, source)
            x += g["xadvance"] * scale + spacing
    painter.end()
    cover.end()
    if coverage_out is not None:
        coverage_out.append(coverage)
    return image


def _roughness_from(coverage):
    from PySide6.QtGui import QColor, QImage, QPainter
    base = round(FINISH["roughness"] * 255)
    text = round(FINISH["fgRoughness"] * 255)
    ink = QImage(coverage.width(), coverage.height(), QImage.Format_ARGB32_Premultiplied)
    ink.fill(QColor(text, text, text))
    mask = QPainter(ink)
    mask.setCompositionMode(QPainter.CompositionMode_DestinationIn)
    mask.drawImage(0, 0, coverage)
    mask.end()
    out = QImage(coverage.width(), coverage.height(), QImage.Format_ARGB32_Premultiplied)
    out.fill(QColor(base, base, base))
    paint = QPainter(out)
    paint.drawImage(0, 0, ink)
    paint.end()
    return out.convertToFormat(QImage.Format_RGBA8888)


def _flat(value: int):
    from PySide6.QtGui import QColor, QImage
    image = QImage(4, 4, QImage.Format_RGBA8888)
    image.fill(QColor(value, value, value, 255))
    return image


def _plate_tag(definition) -> str:
    raw = definition.get("definition") if isinstance(definition, dict) else None
    stages = raw.get("Stages") if isinstance(raw, dict) else None
    if not isinstance(stages, list) or not stages or not isinstance(stages[0], dict):
        return ""
    value = stages[0].get("baseColorMap") or stages[0].get("colorMap") or ""
    return value.casefold() if isinstance(value, str) and value.casefold().startswith("@licenseplate") else ""


def _is_plate(definition) -> bool:
    return bool(_plate_tag(definition))


def format_of_tag(tag: str) -> str:
    suffix = (tag or "").casefold()[len("@licenseplate"):].lstrip("-")
    return DEFAULT_FORMAT if suffix in ("", "default") else suffix


def apply_plates(loaded: dict, defs: dict, vfs, model) -> list[str]:
    keys = [k for k in loaded if _is_plate(defs.get(k))]
    if not keys:
        return []
    changed = []
    for key in keys:
        fmt = format_of_tag(_plate_tag(defs.get(key)))
        coverage = []
        try:
            image = plate_image(vfs, fmt, getattr(model, "plate_text", "") or DEFAULT_TEXT, coverage)
        except Exception as e:
            print(f"[WARNING] model_preview.license_plate: {type(e).__name__}: {e}")
            image = None
        if image is None:
            continue
        item = loaded[key]
        layer = item.material.layers[0]
        text = getattr(model, "plate_text", "") or DEFAULT_TEXT
        colour, metal = f"\0plate:{fmt}:{text}", "\0plate-metallic"
        rough = f"\0plate-roughness:{fmt}:{text}"
        layer.maps[bm.BASECOLOR] = colour
        layer.maps[bm.METALLIC] = metal
        layer.maps[bm.ROUGHNESS] = rough
        layer.metallic = 0.0
        rough_image = _roughness_from(coverage[0]) if coverage else _flat(round(FINISH["roughness"] * 255))
        item.images.update({colour: image, metal: _flat(0), rough: rough_image})
        item.srgb.update({colour: True, metal: False, rough: False})
        changed.append(key)
    return changed
