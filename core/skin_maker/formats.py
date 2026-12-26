from __future__ import annotations

import base64
import copy
import io
import json
import os
import struct
import zipfile
import zlib
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional
from xml.sax.saxutils import escape, quoteattr

import numpy as np
from PySide6.QtCore import QRect, QRectF
from PySide6.QtGui import QPainterPath, QTransform

from core.skin_maker import dds, ops, styles, tiles
from core.skin_maker.compose import compose, compose_list
from core.skin_maker.document import Document, Snapshot
from core.skin_maker.foreign import ExtraChannel, Opened, SavedPath, composed
from core.skin_maker.layers import COLOR, PALETTE, AdjustLayer, GroupLayer, Layer, MaskLayer, PixelLayer, VectorLayer
from core.skin_maker.shapes import is_line, special_line, stroked
from core.skin_maker.tiles import MAX_SIDE, TILE, Cell, Surface, premultiplied, solid_cell, straight
from core.skin_maker.work import WORKERS

PROJECT = ".bslive"
_VERSION = 2
PHOTOSHOP = (".psd", ".psb")
GIMP = (".xcf", ".xcfgz")
PAINTNET = (".pdn",)
LAYERED = (*PHOTOSHOP, *GIMP, *PAINTNET)
SAVED_AS = {".psd": "Photoshop", ".psb": "Photoshop, very large pictures", ".xcf": "GIMP", ".pdn": "Paint.NET"}
PICTURES = (".png", ".jpg", ".jpeg", ".dds", ".svg", ".webp", ".bmp", ".tga", *LAYERED)
_BAND = 1024


class Unreadable(ValueError):
    pass


class TooNew(ValueError):
    pass


class TooLarge(ValueError):
    pass


def _tiled(width: int, height: int, band: Callable) -> Surface:
    if width > MAX_SIDE or height > MAX_SIDE:
        raise TooLarge(f"{width} x {height}")
    out = Surface(width, height)
    for top in range(0, height, _BAND):
        out.write(premultiplied(band(top, min(_BAND, height - top))), 0, top)
    return out


def _read_dds(data: bytes) -> Optional[Surface]:
    from core.model_preview import dds_compat
    if len(data) < 148 or data[:4] != b"DDS " or not struct.unpack_from("<I", data, 80)[0] & 4:
        return None
    height, width = struct.unpack_from("<2I", data, 12)
    if width > MAX_SIDE or height > MAX_SIDE:
        raise TooLarge(f"{width} x {height}")
    new = data[84:88] == b"DX10"
    start = 148 if new else 128
    small = data[84:88] in (b"DXT1", b"ATI1", b"BC4U") or (new and struct.unpack_from("<I", data, 128)[0] in
                                                           (70, 71, 72, 79, 80, 81))
    row = (width + 3) // 4 * (8 if small else 16)
    view = memoryview(data)

    def band(top, count):
        head = bytearray(data[:start])
        struct.pack_into("<I", head, 12, count)
        at = start + top // 4 * row
        texels = dds_compat.load_rgba(bytes(head) + bytes(view[at:at + (count + 3) // 4 * row]).ljust(20, b"\0"), 1 << 20)
        if texels is None:
            raise ValueError("not a plain picture")
        return texels
    try:
        return _tiled(width, height, band)
    except TooLarge:
        raise
    except ValueError:
        return None


def read_layers(path: str, progress: Callable = lambda done: None) -> Opened:
    from core.skin_maker import pdn, psd, xcf
    with open(path, "rb") as f:
        data = f.read()
    try:
        if data[:4] == b"8BPS":
            f = psd.PsdFile(data, progress)
            found = Opened(f.width, f.height, f.layers, f.left_out, f.more, f.paths, f.guides, f.flattened, f.info)
        elif data[:4] == b"PDN3":
            found = pdn.read_pdn(data, progress)
        else:
            found = xcf.read_xcf(data, progress)
    except psd.Unfamiliar:
        surface = read_picture(path, plain=True)
        return Opened(surface.width, surface.height, [PixelLayer("Background", surface)])
    except (ValueError, struct.error, zlib.error, RecursionError, IndexError, KeyError, TypeError, OSError, EOFError) as e:
        print(f"[WARNING] skin_maker: {type(e).__name__} in {os.path.splitext(path)[1]!a}: {e}")
        raise Unreadable(path) from None
    if max(found.width, found.height) > MAX_SIDE:
        raise TooLarge(f"{found.width} x {found.height}")
    return found.sort_out()


def foreign_document(found: Opened, path: str = "", parent=None) -> Document:
    document = Document(found.width, found.height, None, parent)
    document.root.children.clear()
    for layer in found.layers:
        document.root.add(layer)
    document.active = found.layers[-1] if found.layers else None
    document.colorable = found.colorable or bool(found.info.get("colorable"))
    document.info = dict(found.info.get("info") or {})
    document.guides = [guide for guide in found.guides if 0 <= guide[1] <= (found.width if guide[0] == "x" else found.height)]
    document.channels, document.paths = list(found.channels), list(found.paths)
    document.path = path
    return document


def _part(path: str) -> str:
    return f"{path}.{os.getpid()}.part"


def write_layers(path: str, picture: Snapshot, progress: Callable = lambda done: None, wait: bool = False) -> set:
    ext, part, done = os.path.splitext(path)[1].lower(), _part(path), False
    try:
        if ext in PHOTOSHOP:
            from core.skin_maker.psd_write import write_psd
            notes = write_psd(part, picture, ext == ".psb", progress)
        elif ext == ".xcf":
            from core.skin_maker.xcf import write_xcf
            notes = write_xcf(part, picture, progress)
        else:
            from core.skin_maker.pdn import write_pdn
            notes = write_pdn(part, picture, progress)
        done = True
    finally:
        if not done:
            take_over(path, False)
    if not wait:
        take_over(path)
    return notes


def take_over(path: str, really: bool = True) -> None:
    part = _part(path)
    try:
        if really:
            os.replace(part, path)
    finally:
        if os.path.exists(part):
            os.remove(part)


def read_picture(path: str, plain: bool = False) -> Surface:
    from PIL import Image, ImageOps, UnidentifiedImageError
    Image.MAX_IMAGE_PIXELS = None
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] in (b"8BPS", b"PDN3") and not plain or data[:9] == b"gimp xcf " or data[:2] == b"\x1f\x8b" and path.lower().endswith("gz"):
        found = read_layers(path)
        return composed(found.layers, found.width, found.height)
    if data[:4] == b"DDS ":
        found = _read_dds(data)
        if found is not None:
            return found
        from core.model_preview.dds_compat import open_image
        image = open_image(data)
    else:
        if data[:4] == b"\x89PNG":
            from core.model_preview import png_pixels
            size = png_pixels.size_of(data)
            if size is not None:
                if max(size) > MAX_SIDE:
                    raise TooLarge(f"{size[0]} x {size[1]}")
                texels = png_pixels.load_rgba(data, 1 << 20)
                if texels is not None:
                    return _tiled(*size, lambda top, count: texels[top:top + count])
        try:
            image = Image.open(io.BytesIO(data))
        except UnidentifiedImageError:
            raise Unreadable(path) from None
    if max(image.size) > MAX_SIDE:
        raise TooLarge(f"{image.size[0]} x {image.size[1]}")
    image = ImageOps.exif_transpose(image).convert("RGBA")
    return _tiled(*image.size, lambda top, count: np.asarray(image.crop((0, top, image.width, top + count))))


def svg_settings(path: str) -> dict:
    from PySide6.QtCore import QByteArray
    from PySide6.QtSvg import QSvgRenderer
    with open(path, "rb") as f:
        data = f.read()
    renderer = QSvgRenderer(QByteArray(data))
    if not renderer.isValid():
        raise Unreadable(path)
    size = renderer.viewBoxF().size()
    if size.isEmpty():
        size = renderer.defaultSize().toSizeF()
    return {"data": data, "width": max(1.0, size.width()), "height": max(1.0, size.height())}


def fitted(width: float, height: float, document) -> QTransform:
    scale = min(1.0, document.width / width, document.height / height)
    return QTransform.fromScale(scale, scale) * QTransform.fromTranslate(
        round((document.width - width * scale) / 2), round((document.height - height * scale) / 2))


def placed(source: Surface, document, matrix: Optional[QTransform] = None) -> Surface:
    if (source.width, source.height) == (document.width, document.height) and matrix is None:
        return source
    out = Surface(document.width, document.height)
    op = ops.TransformOp(source, source.rect, matrix or fitted(source.width, source.height, document))
    op.region = op.landing.intersected(out.rect)
    out.cells = {key: cell for key, cell in ops.compute(op, out).items() if cell is not None}
    return out


def write_png(path: str, width: int, height: int, rows: Callable, progress: Callable = lambda done: None,
              level: int = 4) -> None:
    def chunk(name: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(data, zlib.crc32(name)))

    def squeeze(raw, last):
        packer = zlib.compressobj(level, zlib.DEFLATED, -15)
        return packer.compress(raw) + packer.flush(zlib.Z_FINISH if last else zlib.Z_SYNC_FLUSH)
    waiting: deque = deque()
    check, above = 1, np.zeros((1, width * 4), np.uint8)
    with open(path, "wb") as f, ThreadPoolExecutor(WORKERS, thread_name_prefix="png") as pool:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", width, height, 8, 6, 0, 0, 0))
                + chunk(b"sRGB", b"\0"))
        first = True

        def flush(most):
            nonlocal first
            while len(waiting) > most:
                data = waiting.popleft().result()
                f.write(chunk(b"IDAT", (b"\x78\x5e" if first else b"") + data))
                first = False
        for top in range(0, height, TILE):
            count = min(TILE, height - top)
            texels = straight(rows(top, count)).reshape(count, width * 4)
            lines = np.empty((count, width * 4 + 1), np.uint8)
            lines[:, 0] = 2
            lines[0, 1:] = texels[0] - above[0]
            np.subtract(texels[1:], texels[:-1], out=lines[1:, 1:])
            above = texels[-1:].copy()
            check = zlib.adler32(lines, check)
            waiting.append(pool.submit(squeeze, lines, top + count >= height))
            flush(WORKERS * 2)
            progress((top + count) / height)
        flush(0)
        f.write(chunk(b"IDAT", struct.pack(">I", check)) + chunk(b"IEND", b""))


def write_jpg(path: str, width: int, height: int, rows: Callable, quality: int = 92,
              progress: Callable = lambda done: None) -> None:
    from PIL import Image
    whole = np.empty((height, width, 3), np.uint8)
    for top in range(0, height, TILE):
        count = min(TILE, height - top)
        band = rows(top, count)
        whole[top:top + count] = band[..., 2::-1] + (255 - band[..., 3:])
        progress(0.7 * (top + count) / height)
    Image.fromarray(whole, "RGB").save(path, "JPEG", quality=quality, subsampling=0 if quality >= 90 else 2)


def _path_data(path: QPainterPath) -> str:
    out, i = [], 0
    while i < path.elementCount():
        element = path.elementAt(i)
        if element.type == QPainterPath.ElementType.CurveToElement:
            points = [path.elementAt(i + n) for n in range(3)]
            out.append("C" + " ".join(f"{p.x:.3f},{p.y:.3f}" for p in points))
            i += 3
            continue
        out.append(("M" if element.type == QPainterPath.ElementType.MoveToElement else "L") + f"{element.x:.3f},{element.y:.3f}")
        i += 1
    return " ".join(out)


_CSS_MODES = {**{m: m.replace("_", "-") for m in (
    "multiply", "screen", "overlay", "darken", "lighten", "color_dodge", "color_burn", "hard_light", "soft_light",
    "difference", "exclusion", "hue", "saturation", "color", "luminosity")}, "add": "plus-lighter"}


def write_svg(path: str, picture: Snapshot, progress: Callable = lambda done: None) -> None:
    from PIL import Image

    def rgba(value):
        return f"rgb({value[0]},{value[1]},{value[2]})", value[3] / 255

    def drawn(surface: Surface) -> str:
        box = surface.bounds()
        if box.isEmpty():
            return ""
        buffer = io.BytesIO()
        Image.fromarray(straight(surface.read(box)), "RGBA").save(buffer, "PNG", compress_level=4)
        return (f'<image x="{box.x()}" y="{box.y()}" width="{box.width()}" height="{box.height()}" '
                f'href="data:image/png;base64,{base64.b64encode(buffer.getvalue()).decode()}"/>')

    def together(layers: list) -> str:
        surface = Surface(picture.width, picture.height)
        for key in tiles.keys_in(surface.rect):
            surface.put(key, tiles.make_cell(compose_list(layers, key, 0, COLOR)))
        return drawn(surface)

    def unknown(layer: Layer) -> bool:
        if not layer.visible:
            return False
        if isinstance(layer, GroupLayer) and layer.mode == "pass":
            return any(unknown(child) for child in layer.children)
        if layer.channel != COLOR and not isinstance(layer, GroupLayer):
            return False
        return isinstance(layer, AdjustLayer) or layer.mode not in ("normal", "pass", "dissolve", *_CSS_MODES)

    def several(layers: list, told: Callable = lambda done: None) -> str:
        runs = []
        for layer in layers:
            if layer.clip and runs and not isinstance(runs[-1][0], AdjustLayer):
                runs[-1].append(layer)
            else:
                runs.append([layer])
        first = max((i + 1 for i, run in enumerate(runs) if unknown(run[0])), default=0)
        out = [f"<g>{together([layer for run in runs[:first] for layer in run])}</g>\n"] if first else []
        for i, run in enumerate(runs[first:]):
            out.append(one(run))
            told((first + i + 1) / len(runs))
        return "".join(out)

    def one(run: list) -> str:
        layer = run[0]
        if not layer.visible or (layer.channel != COLOR and not isinstance(layer, GroupLayer)):
            return ""
        style = []
        if layer.opacity < 1:
            style.append(f"opacity:{layer.opacity:.4f}")
        if layer.mode in _CSS_MODES:
            style.append("mix-blend-mode:" + _CSS_MODES[layer.mode])
        start = f'<g id={quoteattr("layer" + str(layer.id))}' + (f' style="{";".join(style)}"' if style else "") + ">"
        start += f"<title>{escape(layer.name)}</title>"
        if (len(run) > 1 or layer.mask is not None and layer.mask_on or layer.fill < 1 or layer.mode == "dissolve"
                or styles.active(layer)):
            plain = copy.copy(layer)
            plain.opacity, plain.mode = 1.0, "dissolve" if layer.mode == "dissolve" else "normal"
            body = together([plain, *run[1:]])
        elif isinstance(layer, GroupLayer):
            body = several(layer.children)
        elif isinstance(layer, VectorLayer) and not layer.matrix.isAffine():
            plain = copy.copy(layer)
            plain.opacity, plain.mode = 1.0, "normal"
            body = together([plain])
        elif isinstance(layer, VectorLayer):
            m = layer.matrix
            place = f'matrix({m.m11():.6f} {m.m12():.6f} {m.m21():.6f} {m.m22():.6f} {m.dx():.3f} {m.dy():.3f})'
            if layer.content == "svg":
                data = base64.b64encode(bytes(layer.settings["data"])).decode()
                body = (f'<image transform="{place}" width="{layer.settings["width"]}" height="{layer.settings["height"]}" '
                        f'href="data:image/svg+xml;base64,{data}"/>')
            else:
                s = layer.settings
                fill, line = s["fill"], s["line"]
                if layer.content == "shape" and is_line(s) and s["shape"] != "arrow":
                    fill, line = None, line or fill
                look = 'fill="none"' if not fill else 'fill="{}" fill-opacity="{:.4f}" fill-rule="evenodd"'.format(*rgba(fill))
                lines = ""
                if line and s["line_width"] > 0 and layer.content == "shape" and special_line(s):
                    lines = '<path transform="{}" fill="{}" fill-opacity="{:.4f}" d="{}"/>'.format(place, *rgba(line), _path_data(stroked(layer.path(), s)))
                elif line and s["line_width"] > 0:
                    look += ' stroke="{}" stroke-opacity="{:.4f}"'.format(*rgba(line)) + f' stroke-width="{s["line_width"]}"'
                    if layer.content == "text":
                        look += ' paint-order="stroke" stroke-linejoin="round"'
                body = f'<path transform="{place}" {look} d="{_path_data(layer.path())}"/>' + lines
        else:
            body = drawn(layer.surface)
        return start + body + "</g>\n"
    with open(path, "w", encoding="utf-8") as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{picture.width}" height="{picture.height}" '
                f'viewBox="0 0 {picture.width} {picture.height}">\n')
        f.write(several(picture.root.children, progress))
        f.write("</svg>\n")


class _Scaled:

    def __init__(self, picture: Snapshot, width: int, height: int, channel: str):
        whole = Surface(picture.width, picture.height)
        for key in tiles.keys_in(whole.rect):
            whole.put(key, tiles.make_cell(None if (t := picture.tile(key, 0, channel)) is None else t.copy()))
        matrix = QTransform.fromScale(width / picture.width, height / picture.height)
        self.surface = Surface(width, height)
        op = ops.TransformOp(whole, whole.rect, matrix)
        op.region = op.landing.intersected(self.surface.rect)
        self.surface.cells = {k: c for k, c in ops.compute(op, self.surface).items() if c is not None}

    def rows(self, top, count):
        return self.surface.read(QRect(0, top, self.surface.width, count))


def write_picture(path: str, picture: Snapshot, channel: str = COLOR, size: Optional[tuple] = None,
                  kind: str = dds.BC7, mipmaps: bool = True, quality: int = 92,
                  progress: Callable = lambda done: None) -> None:
    ext = os.path.splitext(path)[1].lower()
    width, height = size or (picture.width, picture.height)
    rows = (lambda top, count: picture.rows(top, count, channel))
    if (width, height) != (picture.width, picture.height) and ext != ".svg":
        rows = _Scaled(picture, width, height, channel).rows
    part = f"{path}.{os.getpid()}.part"
    try:
        if ext == ".dds":
            dds.write(part, width, height, rows, kind, mipmaps, progress)
        elif ext == ".png":
            write_png(part, width, height, rows, progress)
        elif ext in (".jpg", ".jpeg"):
            write_jpg(part, width, height, rows, quality, progress)
        elif ext == ".svg":
            write_svg(part, picture, progress)
        else:
            raise ValueError(f"Unknown picture format: {ext or path}")
        os.replace(part, path)
    finally:
        if os.path.exists(part):
            os.remove(part)


def _tiles_out(surface: Surface) -> bytes:
    out = [b"zstd" if tiles._zstd else b"zlib", struct.pack("<I", len(surface.cells))]
    for (x, y), cell in surface.cells.items():
        if cell.solid is not None:
            out.append(struct.pack("<2H2I", x, y, 0, cell.solid))
        else:
            data = tiles._pack(np.ascontiguousarray(cell.array()))
            out += [struct.pack("<2H2I", x, y, len(data), 0), data]
    return b"".join(out)


def _tiles_in(data: bytes, width: int, height: int, channels: int = 4) -> Surface:
    codec, count = data[:4], struct.unpack_from("<I", data, 4)[0]
    if codec == b"zstd" and tiles._zstd is None:
        raise ValueError("This project needs the zstandard package, which is not installed.")
    out, at = Surface(width, height, channels), 8
    shape = (TILE, TILE, 4) if channels == 4 else (TILE, TILE)
    for _ in range(count):
        x, y, length, value = struct.unpack_from("<2H2I", data, at)
        at += 12
        if length:
            part = data[at:at + length]
            raw = tiles._zstd.ZstdDecompressor().decompress(part) if codec == b"zstd" else zlib.decompress(part)
            out.cells[(x, y)] = Cell(np.frombuffer(raw, np.uint8).reshape(shape).copy())
            at += length
        else:
            out.cells[(x, y)] = solid_cell(value, channels)
    return out


def _points(path: QPainterPath) -> list:
    return [[path.elementAt(i).type.value, round(path.elementAt(i).x, 4), round(path.elementAt(i).y, 4)] for i in range(path.elementCount())]


def _path_of(points: list) -> QPainterPath:
    path, i = QPainterPath(), 0
    while i < len(points):
        kind, x, y = points[i]
        if kind == QPainterPath.ElementType.CurveToElement.value and i + 2 < len(points):
            path.cubicTo(x, y, *points[i + 1][1:], *points[i + 2][1:])
            i += 2
        elif kind == QPainterPath.ElementType.MoveToElement.value:
            path.moveTo(x, y)
        else:
            path.lineTo(x, y)
        i += 1
    return path


def save_project(path: str, picture: Snapshot, progress: Callable = lambda done: None) -> None:
    part = f"{path}.{os.getpid()}.part"
    layers = [layer for layer in picture.layers()]
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_STORED) as z:
            def described(layer: Layer) -> dict:
                entry = {"kind": layer.kind, **layer.props()}
                number = layers.index(layer)
                if isinstance(layer, GroupLayer):
                    entry.update(open=layer.open, children=[described(c) for c in layer.children])
                elif isinstance(layer, VectorLayer):
                    m, settings = layer.matrix, dict(layer.settings)
                    if layer.content == "svg":
                        z.writestr(f"layers/{number}.svg", bytes(settings.pop("data")), zipfile.ZIP_DEFLATED)
                        entry["file"] = f"layers/{number}.svg"
                    entry.update(content=layer.content, settings=settings, matrix=[
                        m.m11(), m.m12(), m.m13(), m.m21(), m.m22(), m.m23(), m.m31(), m.m32(), m.m33()])
                elif isinstance(layer, AdjustLayer):
                    entry.update(filter=layer.filter_id, values=layer.values)
                else:
                    z.writestr(f"layers/{number}.tiles", _tiles_out(layer.surface))
                    entry["file"] = f"layers/{number}.tiles"
                if layer.mask is not None:
                    z.writestr(f"layers/{number}.mask", _tiles_out(layer.mask.surface))
                    entry["mask"] = {"file": f"layers/{number}.mask", "outside": layer.mask.outside}
                progress((number + 1) / max(1, len(layers)))
                return entry
            kept = [{"name": c.name, "file": f"channels/{i}.tiles", "color": c.color, "opacity": c.opacity, "visible": c.visible}
                    for i, c in enumerate(picture.channels)]
            for entry, one in zip(kept, picture.channels):
                z.writestr(entry["file"], _tiles_out(one.surface))
            manifest = {"format": "BeamSkin Studio live skin", "version": _VERSION, "width": picture.width,
                        "height": picture.height, "colorable": picture.colorable, "info": picture.info, "guides": picture.guides,
                        "channels": kept, "paths": [{"name": p.name, "working": p.working, "data": _points(p.path)} for p in picture.paths],
                        "active": picture.active_index, "layers": [described(c) for c in picture.root.children]}
            z.writestr("manifest.json", json.dumps(manifest, indent=1), zipfile.ZIP_DEFLATED)
            z.writestr("preview.png", _preview(picture))
        os.replace(part, path)
    finally:
        if os.path.exists(part):
            os.remove(part)


def _preview(picture: Snapshot) -> bytes:
    from PIL import Image
    level = 0
    while max(picture.width, picture.height) >> level > 512:
        level += 1
    width, height = max(1, picture.width >> level), max(1, picture.height >> level)
    whole = np.zeros((height + TILE, width + TILE, 4), np.uint8)
    for x, y in tiles.keys_in(QRect(0, 0, width, height)):
        tile = compose(picture.root, (x, y), level, COLOR)
        if tile is not None:
            spot = whole[y * TILE:(y + 1) * TILE, x * TILE:(x + 1) * TILE]
            spot[...] = tile[:spot.shape[0], :spot.shape[1]]
    buffer = io.BytesIO()
    Image.fromarray(straight(whole[:height, :width]), "RGBA").save(buffer, "PNG")
    return buffer.getvalue()


def _fixed(value):
    if isinstance(value, dict):
        return {key: _fixed(v) for key, v in value.items()}
    return tuple(_fixed(v) for v in value) if isinstance(value, list) else value


def load_project(path: str) -> dict:
    with zipfile.ZipFile(path) as z:
        manifest = json.loads(z.read("manifest.json"))
        if manifest.get("version", 0) > _VERSION:
            raise TooNew(path)
        width, height = manifest["width"], manifest["height"]

        def made(entry: dict) -> Layer:
            if entry["kind"] == "group":
                layer = GroupLayer(entry["name"])
                layer.open = entry.get("open", True)
                for child in entry["children"]:
                    layer.add(made(child))
            elif entry["kind"] == "vector":
                settings = dict(entry["settings"])
                if entry["content"] == "svg":
                    settings["data"] = z.read(entry["file"])
                layer = VectorLayer(entry["name"], entry["content"], settings, QTransform(*entry["matrix"]), width, height)
            elif entry["kind"] == "adjust":
                layer = AdjustLayer(entry["name"], entry["filter"], _fixed(entry["values"]), width, height)
            else:
                layer = PixelLayer(entry["name"], _tiles_in(z.read(entry["file"]), width, height))
            for name in Layer.PROPS:
                if name in entry:
                    setattr(layer, name, _fixed(entry[name]))
            if "mask" in entry:
                layer.mask = MaskLayer(_tiles_in(z.read(entry["mask"]["file"]), width, height), entry["mask"]["outside"], layer)
            return layer
        channels = [ExtraChannel(c["name"], _tiles_in(z.read(c["file"]), width, height, 1), tuple(c["color"]), c["opacity"], c["visible"])
                    for c in manifest.get("channels") or ()]
        paths = [SavedPath(p["name"], _path_of(p["data"]), p["working"]) for p in manifest.get("paths") or ()]
        return {"manifest": manifest, "layers": [made(entry) for entry in manifest["layers"]], "channels": channels, "paths": paths}


def project_document(loaded: dict, path: str, parent=None) -> Document:
    manifest = loaded["manifest"]
    document = Document(manifest["width"], manifest["height"], None, parent)
    document.root.children.clear()
    for layer in loaded["layers"]:
        document.root.add(layer)
    everything = document.layers()
    active = manifest.get("active", -1)
    document.active = everything[active] if 0 <= active < len(everything) else (everything[-1] if everything else None)
    document.colorable = bool(manifest.get("colorable"))
    document.info = dict(manifest.get("info") or {})
    document.guides = [(axis, float(at)) for axis, at in manifest.get("guides") or ()]
    document.channels, document.paths = loaded.get("channels", []), loaded.get("paths", [])
    document.path = path
    return document


__all__ = ["GIMP", "LAYERED", "PAINTNET", "PHOTOSHOP", "PICTURES", "PROJECT", "PALETTE", "QRectF", "SAVED_AS", "TooLarge", "take_over", "composed", "foreign_document", "read_layers", "write_layers", "read_picture", "svg_settings", "fitted", "placed",
           "write_picture", "save_project", "load_project", "project_document"]
