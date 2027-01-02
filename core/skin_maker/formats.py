from __future__ import annotations

import base64
import copy
import io
import json
import os
import struct
import zipfile
import zlib
from dataclasses import dataclass
from typing import Callable, Optional
from xml.sax.saxutils import escape, quoteattr

import numpy as np
from PySide6.QtCore import QRect, QRectF
from PySide6.QtGui import QPainterPath, QTransform

from core.skin_maker import dds, dds_read, depth, inside, ops, png, styles, tiles
from core.skin_maker.compose import compose_list
from core.skin_maker.document import Document, Snapshot
from core.skin_maker.foreign import ExtraChannel, Opened, SavedPath, composed
from core.skin_maker.layers import COLOR, PALETTE, AdjustLayer, GroupLayer, Layer, MaskLayer, PixelLayer, VectorLayer
from core.skin_maker.shapes import is_line, special_line, stroked
from core.skin_maker.tiles import MAX_SIDE, TILE, Cell, Surface, premultiplied, solid_cell, straight
from core.skin_maker.work import run_all

PROJECT = ".bslive"
_VERSION = 4
PHOTOSHOP = (".psd", ".psb")
GIMP = (".xcf", ".xcfgz")
PAINTNET = (".pdn",)
LAYERED = (*PHOTOSHOP, *GIMP, *PAINTNET)
SAVED_AS = {".psd": "Photoshop", ".psb": "Photoshop, very large pictures", ".xcf": "GIMP", ".pdn": "Paint.NET"}
PICTURES = (".png", ".jpg", ".jpeg", ".dds", ".svg", ".webp", ".bmp", ".tga", ".tif", ".tiff", ".gif", ".avif", ".ico", ".jp2", ".j2k", ".jpx", ".jfif", ".qoi",
            ".pcx", ".sgi", ".ppm", ".pgm", *LAYERED)
_BAND = 1024


class Unreadable(ValueError):
    pass


class TooNew(ValueError):
    pass


class TooLarge(ValueError):
    pass


def tiled(width: int, height: int, band: Callable, premultiplied_already: bool = False, bits: int = 8) -> Surface:
    if width > MAX_SIDE or height > MAX_SIDE:
        raise TooLarge(f"{width} x {height}")
    out = Surface(width, height, 4, bits)
    for top in range(0, height, _BAND):
        rows = band(top, min(_BAND, height - top))
        out.write(np.ascontiguousarray(rows[..., [2, 1, 0, 3]]) if premultiplied_already else premultiplied(rows), 0, top)
    return out


_UNFOLDED = ((2, 1), (0, 1), (1, 0), (1, 2), (1, 1), (3, 1))


def _read_dds(data: bytes, every: bool = False) -> Optional[list]:
    found = dds_read.look(data)
    if found is None:
        return None
    width, height = found.width, found.height
    if width > MAX_SIDE or height > MAX_SIDE:
        raise TooLarge(f"{width} x {height}")

    def one(picture: int) -> Surface:
        return tiled(width, height, dds_read.reader(found, data, picture), found.premultiplied, found.bits)
    if found.contents == dds.CUBE and max(4 * width, 3 * height) <= MAX_SIDE:
        out = Surface(4 * width, 3 * height, 4, found.bits)
        for i, (x, y) in enumerate(_UNFOLDED):
            side = one(i)
            out.write(side.read(side.rect), x * width, y * height)
        return [out]
    return [one(i) for i in range(found.pictures if every and found.contents != dds.CUBE else 1)]


def read_layers(path: str, progress: Callable = lambda done: None) -> Opened:
    from core.skin_maker import pdn, psd, xcf
    with open(path, "rb") as f:
        data = f.read()
    try:
        if data[:4] == b"8BPS":
            f = psd.PsdFile(data, progress)
            found = Opened(f.width, f.height, f.layers, f.left_out, f.more, f.paths, f.guides, f.flattened, f.info, f.bits)
        elif data[:4] == b"PDN3":
            found = pdn.read_pdn(data, progress)
        else:
            found = xcf.read_xcf(data, progress)
    except psd.Unfamiliar:
        surface = read_picture(path, plain=True)
        return Opened(surface.width, surface.height, [PixelLayer("Background", surface)], bits=surface.bits)
    except (ValueError, struct.error, zlib.error, RecursionError, IndexError, KeyError, TypeError, OSError, EOFError) as e:
        print(f"[WARNING] skin_maker: {type(e).__name__} in {os.path.splitext(path)[1]!a}: {e}")
        raise Unreadable(path) from None
    if max(found.width, found.height) > MAX_SIDE:
        raise TooLarge(f"{found.width} x {found.height}")
    return found.sort_out()


def read_any(path: str) -> Opened:
    ext = os.path.splitext(path)[1].lower()
    if ext == PROJECT:
        document = project_document(load_project(path), path)
        return Opened(document.width, document.height, list(document.root.children), channels=document.channels, paths=document.paths, guides=document.guides,
                      bits=document.bits)
    if ext in LAYERED or path.lower().endswith(".xcf.gz"):
        return read_layers(path)
    if ext in (".svg", ".svgz"):
        settings = svg_settings(path)
        width, height = max(1, round(settings["width"])), max(1, round(settings["height"]))
        return Opened(width, height, [VectorLayer(os.path.basename(path), "svg", settings, QTransform(), width, height)])
    surface = read_picture(path)
    return Opened(surface.width, surface.height, [PixelLayer("Background", surface)], bits=surface.bits)


def foreign_document(found: Opened, path: str = "", parent=None) -> Document:
    document = Document(found.width, found.height, None, parent, found.bits)
    document.root.children.clear()
    for layer in found.layers:
        document.root.add(document.fitted(layer))
    document.active = found.layers[-1] if found.layers else None
    document.colorable = found.colorable or bool(found.info.get("colorable"))
    document.info = dict(found.info.get("info") or {})
    document.guides = [guide for guide in found.guides if 0 <= guide[1] <= (found.width if guide[0] == "x" else found.height)]
    document.channels, document.paths = list(found.channels), list(found.paths)
    document.path = path
    return document


def part_of(path: str) -> str:
    return f"{path}.{os.getpid()}.part"


def write_layers(path: str, picture: Snapshot, progress: Callable = lambda done: None, wait: bool = False) -> set:
    ext, part, done = os.path.splitext(path)[1].lower(), part_of(path), False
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
    part = part_of(path)
    try:
        if really:
            os.replace(part, path)
    finally:
        if os.path.exists(part):
            os.remove(part)


def _read_fine_png(path: str) -> Optional[Surface]:
    from PySide6.QtGui import QImage, QImageReader
    QImageReader.setAllocationLimit(0)
    image = QImageReader(path).read()
    if image.isNull():
        return None
    width, height, gray = image.width(), image.height(), image.format() == QImage.Format.Format_Grayscale16
    if not gray and image.format() != QImage.Format.Format_RGBA64:
        image = image.convertToFormat(QImage.Format.Format_RGBA64)

    def band(top, count):
        words, wide = image.bytesPerLine() // 2, width if gray else 4 * width
        rows = np.frombuffer(image.constBits(), np.uint16, words * count, image.bytesPerLine() * top).reshape(count, words)[:, :wide]
        if not gray:
            return rows.reshape(count, width, 4)
        out = np.full((count, width, 4), 65535, np.uint16)
        out[..., :3] = rows[..., None]
        return out
    return tiled(width, height, band, bits=16)


def read_picture(path: str, plain: bool = False) -> Surface:
    from PIL import Image, ImageOps, UnidentifiedImageError
    Image.MAX_IMAGE_PIXELS = None
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] in (b"8BPS", b"PDN3") and not plain or data[:9] == b"gimp xcf " or data[:2] == b"\x1f\x8b" and path.lower().endswith("gz"):
        found = read_layers(path)
        return composed(found.layers, found.width, found.height)
    if data[:4] == b"DDS ":
        try:
            found = _read_dds(data)
            if found is not None:
                return found[0]
            from core.model_preview.dds_compat import open_image
            image = open_image(data)
        except (NotImplementedError, OSError, SyntaxError, struct.error) as e:
            print(f"[WARNING] skin_maker: {type(e).__name__} in a DDS file: {e}")
            raise Unreadable(path) from None
        except TooLarge:
            raise
        except ValueError as e:
            print(f"[WARNING] skin_maker: a DDS file: {e}")
            raise Unreadable(path) from None
    else:
        if data[:4] == b"\x89PNG":
            from core.model_preview import png_pixels
            size = png_pixels.size_of(data)
            if size is not None:
                if max(size) > MAX_SIDE:
                    raise TooLarge(f"{size[0]} x {size[1]}")
                texels = png_pixels.load_rgba(data, 1 << 20)
                if texels is not None:
                    return tiled(*size, lambda top, count: texels[top:top + count])
            if len(data) > 26 and data[24] == 16:
                size = struct.unpack_from(">2I", data, 16)
                if max(size) > MAX_SIDE:
                    raise TooLarge(f"{size[0]} x {size[1]}")
                found = _read_fine_png(path)
                if found is not None:
                    return found
        try:
            image = Image.open(io.BytesIO(data))
        except UnidentifiedImageError:
            raise Unreadable(path) from None
    if max(image.size) > MAX_SIDE:
        raise TooLarge(f"{image.size[0]} x {image.size[1]}")
    if image.mode.startswith("I"):
        wide = np.clip(np.asarray(ImageOps.exif_transpose(image)), 0, 65535).astype(np.uint16)

        def shades(top, count):
            out = np.full((count, wide.shape[1], 4), 65535, np.uint16)
            out[..., :3] = wide[top:top + count, :, None]
            return out
        return tiled(wide.shape[1], wide.shape[0], shades, bits=16)
    if image.mode == "F":
        part = np.nan_to_num(np.asarray(image), posinf=1.0, neginf=0.0)
        gray = (np.clip(part, 0.0, 1.0) * 65535 + 0.5).astype(np.uint16)
        return tiled(gray.shape[1], gray.shape[0], lambda top, count: np.dstack([gray[top:top + count]] * 3 + [np.full_like(gray[top:top + count], 65535)]), bits=16)
    try:
        image = ImageOps.exif_transpose(image).convert("RGBA")
    except (OSError, SyntaxError, ValueError, struct.error) as e:
        print(f"[WARNING] skin_maker: {type(e).__name__} in a picture file: {e}")
        raise Unreadable(path) from None
    return tiled(*image.size, lambda top, count: np.asarray(image.crop((0, top, image.width, top + count))))


def read_pictures(path: str) -> list:
    with open(path, "rb") as f:
        start = f.read(148)
        found = dds_read.look(start)
        if found is not None and found.contents in (dds.ARRAY, dds.VOLUME):
            try:
                return _read_dds(start + f.read(), True)
            except TooLarge:
                raise
            except ValueError as e:
                print(f"[WARNING] skin_maker: a DDS file: {e}")
                raise Unreadable(path) from None
    return [read_picture(path)]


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
    out = Surface(document.width, document.height, 4, source.bits)
    op = ops.TransformOp(source, source.rect, matrix or fitted(source.width, source.height, document))
    op.region = op.landing.intersected(out.rect)
    out.cells = {key: cell for key, cell in ops.compute(op, out).items() if cell is not None}
    return out


@dataclass
class JpgOptions:
    quality: int = 92
    detail: int = -1
    smaller: bool = False


def write_jpg(path: str, width: int, height: int, rows: Callable, options: Optional[JpgOptions] = None,
              progress: Callable = lambda done: None) -> None:
    from PIL import Image
    options = options or JpgOptions()
    whole = np.empty((height, width, 3), np.uint8)
    for top in range(0, height, TILE):
        count = min(TILE, height - top)
        band = rows(top, count)
        whole[top:top + count] = band[..., 2::-1] + (255 - band[..., 3:])
        progress(0.7 * (top + count) / height)
    Image.fromarray(whole, "RGB").save(
        path, "JPEG", quality=options.quality, subsampling=(0 if options.quality >= 90 else 2) if options.detail < 0 else options.detail,
        optimize=options.smaller)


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
        Image.fromarray(straight(depth.as_bytes(surface.read(box))), "RGBA").save(buffer, "PNG", compress_level=4)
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
        elif isinstance(layer, VectorLayer) and (layer.content == inside.SMART or not layer.matrix.isAffine()):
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

    def __init__(self, picture: Snapshot, width: int, height: int, channel: str, fine: bool = False):
        bits = picture.bits if fine else 8
        whole = Surface(picture.width, picture.height, 4, bits)
        keys = tiles.keys_in(whole.rect)
        for start in range(0, len(keys), 256):
            some = keys[start:start + 256]
            for key, texels in zip(some, picture.tiles(some, 0, channel, fine)):
                whole.put(key, tiles.make_cell(None if texels is None else texels.copy()))
        matrix = QTransform.fromScale(width / picture.width, height / picture.height)
        self.surface = Surface(width, height, 4, bits)
        op = ops.TransformOp(whole, whole.rect, matrix)
        op.region = op.landing.intersected(self.surface.rect)
        self.surface.cells = {k: c for k, c in ops.compute(op, self.surface).items() if c is not None}

    def rows(self, top, count):
        return self.surface.read(QRect(0, top, self.surface.width, count))


_CUBES = ((4, 3, _UNFOLDED, False), (3, 4, ((2, 1), (0, 1), (1, 0), (1, 2), (1, 1), (1, 3)), True),
          (6, 1, tuple((i, 0) for i in range(6)), False), (1, 6, tuple((0, i) for i in range(6)), False))


def cube_side(width: int, height: int) -> int:
    for columns, rows, _places, _turned in _CUBES:
        if width % columns == 0 and width // columns * rows == height:
            return width // columns
    return 0


def _sides(rows: Callable, width: int, height: int) -> list:
    side = cube_side(width, height)
    _columns, _rows, places, turned = next(way for way in _CUBES if (way[0] * side, way[1] * side) == (width, height))

    def read(top, count):
        start, end = top // TILE * TILE, min(height, -(-(top + count) // TILE) * TILE)
        return rows(start, end - start)[top - start:top - start + count]

    def one(x, y, around):
        def part(top, count):
            if around:
                return read((y + 1) * side - top - count, count)[::-1, x * side:(x + 1) * side][:, ::-1]
            return read(y * side + top, count)[:, x * side:(x + 1) * side]
        return part
    return [one(x, y, turned and i == 5) for i, (x, y) in enumerate(places)]


def pages(picture, channel: str = COLOR) -> list:
    runs: list = []
    for layer in picture.root.children:
        if layer.clip and runs:
            runs[-1].append(layer)
        elif isinstance(layer, GroupLayer) or layer.channel == channel:
            runs.append([layer])
    return [run for run in runs if run[0].visible and not isinstance(run[0], AdjustLayer)]


def _rows_of(picture: Snapshot, channel: str, width: int, height: int, fine: bool = False) -> Callable:
    if (width, height) == (picture.width, picture.height):
        return lambda top, count: picture.rows(top, count, channel, fine)
    held: list = []

    def rows(top, count):
        if not held:
            held.append(_Scaled(picture, width, height, channel, fine))
        out = held[0].rows(top, count)
        if top + count >= height:
            held.clear()
        return out
    return rows


def _on(rows: Callable, matte: tuple) -> Callable:
    color = np.array([*matte[::-1], 255], np.uint32)

    def solid(top, count):
        band = rows(top, count)
        if band.dtype != np.uint8:
            rest = 65535 - band[..., 3:].astype(np.float32)
            return band + (rest * (color * np.float32(1 / 255)).astype(np.float32) + np.float32(0.5)).astype(np.uint16)
        rest = 255 - band[..., 3:].astype(np.uint32)
        return band + ((rest * color + 127) // 255).astype(np.uint8)
    return solid


def _alone(picture: Snapshot, run: list) -> Snapshot:
    out = copy.copy(picture)
    out.root = GroupLayer("")
    for layer in run:
        out.root.add(layer.duplicate())
    return out


def keeps_more(ext: str, options) -> bool:
    if ext == ".png":
        return isinstance(options, png.Options) and (options.colors == png.AUTO or options.bits == 16 and options.colors != png.PALETTE)
    if ext == ".dds" and isinstance(options, dds.Options):
        kind = dds.KINDS[options.kind]
        return kind.deep or options.dither and kind.coarse
    return False


def write_picture(path: str, picture: Snapshot, channel: str = COLOR, size: Optional[tuple] = None, options=None,
                  matte: Optional[tuple] = None, progress: Callable = lambda done: None) -> None:
    ext = os.path.splitext(path)[1].lower()
    width, height = size or (picture.width, picture.height)
    fine = keeps_more(ext, options)
    rows = _rows_of(picture, channel, width, height, fine)
    if matte is not None:
        rows = _on(rows, matte)
    part = part_of(path)
    try:
        if ext == ".dds":
            options = options or dds.Options()
            if options.contents == dds.CUBE:
                rows = _sides(rows, width, height)
                width = height = cube_side(width, height)
            elif options.contents != dds.FLAT:
                rows = [_rows_of(_alone(picture, run), channel, width, height, fine) for run in pages(picture, channel)]
                rows = rows if matte is None else [_on(one, matte) for one in rows]
            dds.write(part, width, height, rows, progress=progress, options=options)
        elif ext == ".png":
            png.write(part, width, height, rows, progress, options)
        elif ext in (".jpg", ".jpeg"):
            write_jpg(part, width, height, rows, options, progress)
        elif ext == ".svg":
            write_svg(part, picture, progress)
        else:
            raise ValueError(f"Unknown picture format: {ext or path}")
        os.replace(part, path)
    finally:
        if os.path.exists(part):
            os.remove(part)


def _tiles_out(surface: Surface) -> bytes:
    cells, wide = list(surface.cells.items()), surface.bits > 8
    codec, place = b"zstd" if tiles._zstd else b"zlib", "<2HIQ" if wide else "<2H2I"
    out = [codec.upper() if wide else codec, struct.pack("<I", len(cells))]
    packed = iter(run_all(lambda cell: cell.packed(), [cell for _key, cell in cells if cell.solid is None]))
    for (x, y), cell in cells:
        if cell.solid is not None:
            out.append(struct.pack(place, x, y, 0, cell.solid))
        else:
            data = next(packed)
            out += [struct.pack(place, x, y, len(data), 0), data]
    return b"".join(out)


def _tiles_in(data: bytes, width: int, height: int, channels: int = 4) -> Surface:
    codec, count = data[:4].lower(), struct.unpack_from("<I", data, 4)[0]
    bits, place = (16, "<2HIQ") if codec != data[:4] else (8, "<2H2I")
    if codec == b"zstd" and tiles._zstd is None:
        raise ValueError("This project needs the zstandard package, which is not installed.")
    out, at = Surface(width, height, channels, bits), 8
    shape = (TILE, TILE, 4) if channels == 4 else (TILE, TILE)
    for _ in range(count):
        x, y, length, value = struct.unpack_from(place, data, at)
        at += struct.calcsize(place)
        if length:
            out.cells[(x, y)] = Cell.from_packed(data[at:at + length], codec == b"zstd", shape, bits)
            at += length
        else:
            out.cells[(x, y)] = solid_cell(value, channels, bits)
    return out


def _numbers_of(m: QTransform) -> list:
    return [m.m11(), m.m12(), m.m13(), m.m21(), m.m22(), m.m23(), m.m31(), m.m32(), m.m33()]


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
            files: dict = {}

            def smart(number: int, settings: dict) -> dict:
                settings.pop("seen", None)
                data, drawn, at, blocks = (settings.pop(name, None) for name in ("data", "drawn", "at", "blocks"))
                if data and id(data) not in files:
                    files[id(data)] = f"inside/{len(files)}{inside.ending(data, settings['name'])}"
                    z.writestr(files[id(data)], data)
                kept = {"file": files.get(id(data)) if data else None}
                if drawn is not None:
                    kept.update(drawn=f"layers/{number}.tiles", at=_numbers_of(at))
                    z.writestr(kept["drawn"], _tiles_out(drawn))
                for key, block in (blocks or {}).items():
                    kept.setdefault("blocks", {})[key.decode("latin-1")] = name = f"layers/{number}.{key.decode('latin-1')}"
                    z.writestr(name, block, zipfile.ZIP_DEFLATED)
                return kept

            def described(layer: Layer) -> dict:
                entry = {"kind": layer.kind, **layer.props()}
                number = layers.index(layer)
                if isinstance(layer, GroupLayer):
                    entry.update(open=layer.open, children=[described(c) for c in layer.children])
                elif isinstance(layer, VectorLayer):
                    settings = dict(layer.settings)
                    if layer.content == "svg":
                        z.writestr(f"layers/{number}.svg", bytes(settings.pop("data")), zipfile.ZIP_DEFLATED)
                        entry["file"] = f"layers/{number}.svg"
                    elif layer.content == inside.SMART:
                        entry["inside"] = smart(number, settings)
                    entry.update(content=layer.content, settings=settings, matrix=_numbers_of(layer.matrix))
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
            manifest = {"format": "BeamSkin Studio live skin", "version": 2, "width": picture.width,
                        "height": picture.height, "colorable": picture.colorable, "info": picture.info, "guides": picture.guides,
                        "channels": kept, "paths": [{"name": p.name, "working": p.working, "data": _points(p.path)} for p in picture.paths],
                        "active": picture.active_index, "layers": [described(c) for c in picture.root.children]}
            if picture.bits > 8:
                manifest.update(bits=picture.bits, version=3)
            if any(getattr(layer, "content", "") == inside.SMART for layer in layers):
                manifest["version"] = _VERSION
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
    keys = tiles.keys_in(QRect(0, 0, width, height))
    for (x, y), tile in zip(keys, picture.tiles(keys, level)):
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
        files: dict = {}

        def smart(kept: dict) -> dict:
            out, name = {}, kept.get("file")
            if name:
                files[name] = files.get(name) or (z.read(name), inside.Seen())
                out["data"], out["seen"] = files[name]
            if kept.get("drawn"):
                out.update(drawn=_tiles_in(z.read(kept["drawn"]), width, height), at=QTransform(*kept["at"]))
            if kept.get("blocks"):
                out["blocks"] = {key.encode("latin-1"): z.read(name) for key, name in kept["blocks"].items()}
            return out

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
                elif entry["content"] == inside.SMART:
                    settings.update(smart(entry["inside"]))
                layer = VectorLayer(entry["name"], entry["content"], settings, QTransform(*entry["matrix"]), width, height)
                if layer.content == inside.SMART and "drawn" not in settings:
                    inside.picture(layer.settings)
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
    document = Document(manifest["width"], manifest["height"], None, parent, 16 if manifest.get("bits", 8) > 8 else 8)
    document.root.children.clear()
    for layer in loaded["layers"]:
        document.root.add(document.fitted(layer))
    everything = document.layers()
    active = manifest.get("active", -1)
    document.active = everything[active] if 0 <= active < len(everything) else (everything[-1] if everything else None)
    document.colorable = bool(manifest.get("colorable"))
    document.info = dict(manifest.get("info") or {})
    document.guides = [(axis, float(at)) for axis, at in manifest.get("guides") or ()]
    document.channels, document.paths = loaded.get("channels", []), loaded.get("paths", [])
    document.path = path
    return document


__all__ = ["GIMP", "LAYERED", "PAINTNET", "PHOTOSHOP", "PICTURES", "PROJECT", "PALETTE", "QRectF", "SAVED_AS", "TooLarge", "take_over", "composed", "foreign_document", "read_any", "read_layers", "write_layers", "read_picture", "svg_settings", "fitted", "placed",
           "write_picture", "save_project", "load_project", "project_document"]
