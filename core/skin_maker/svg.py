from __future__ import annotations

import base64
import copy
import gzip
import re
import xml.etree.ElementTree as ET
from typing import Optional
from urllib.parse import unquote_to_bytes

import numpy as np
from PySide6.QtCore import QByteArray, QRect, QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QTransform

from core.skin_maker.scripts.svg_paths import _matrix

_SVG, _LINK = "http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink"
ET.register_namespace("", _SVG)
ET.register_namespace("xlink", _LINK)

_SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text"}
_GROUPS = {"g", "a", "svg", "use", "switch", "symbol"}
_NOT_DRAWN = {"defs", "clipPath", "mask", "symbol", "pattern", "marker", "linearGradient", "radialGradient", "filter", "style", "title",
              "desc", "metadata", "script", "foreignObject", "namedview"}
_PLACES = {"d", "x", "y", "width", "height", "rx", "ry", "cx", "cy", "r", "points", "x1", "y1", "x2", "y2", "dx", "dy", "rotate", "textLength", "transform"}
_FONTS = ("font-family", "font-size", "font-style", "font-weight", "font-variant", "font-stretch", "text-anchor", "letter-spacing")
_INHERITED = ("clip-rule", "visibility", *_FONTS)
_EFFECTS = ("clip-path", "mask", "filter", "opacity", "mix-blend-mode")
_ASKED = {*_EFFECTS, *_INHERITED, "display", "mask-type"}
_EFFECT_TEXT = re.compile(r"(?<![-\w])(?:clip-path|mask|filter|opacity|mix-blend-mode)\s*:[^;}]*;?")
_LINKED = re.compile(r"url\(\s*['\"]?#([^)'\"]+)['\"]?\s*\)")
_OWN = "bss-"
_TOO_MANY = 20_000
_FINEST = 4096

_Mode = QPainter.CompositionMode
_MODES = {"multiply": _Mode.CompositionMode_Multiply, "screen": _Mode.CompositionMode_Screen, "overlay": _Mode.CompositionMode_Overlay,
          "darken": _Mode.CompositionMode_Darken, "lighten": _Mode.CompositionMode_Lighten, "color-dodge": _Mode.CompositionMode_ColorDodge,
          "color-burn": _Mode.CompositionMode_ColorBurn, "hard-light": _Mode.CompositionMode_HardLight,
          "soft-light": _Mode.CompositionMode_SoftLight, "difference": _Mode.CompositionMode_Difference,
          "exclusion": _Mode.CompositionMode_Exclusion, "plus-lighter": _Mode.CompositionMode_Plus}


def _name(element) -> str:
    return element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""


def _tag(name: str) -> str:
    return f"{{{_SVG}}}{name}"


def _number(text: Optional[str], whole: float = 1.0, other: float = 0.0) -> float:
    found = re.match(r"\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*(%?)", text or "")
    return other if not found else float(found[1]) * (whole / 100 if found[2] else 1)


def _link(element) -> str:
    return (element.get("href") or element.get(f"{{{_LINK}}}href") or "").strip()


def _target(element) -> str:
    link = _link(element)
    return link[1:] if link.startswith("#") else ""


def _renderer(data: bytes):
    from PySide6.QtSvg import QSvgRenderer
    return QSvgRenderer(QByteArray(data))


class _Rules:

    def __init__(self, text: str):
        text = re.sub(r"/\*.*?\*/|<!--|-->", "", text, flags=re.S)
        text = re.sub(r"@[^{};]*(?:;|\{(?:[^{}]|\{[^{}]*\})*\})", "", text)
        self.rules, self.left = {}, []
        for order, (names, body) in enumerate(re.findall(r"([^{}]+)\{([^{}]*)\}", text)):
            rest = _EFFECT_TEXT.sub("", body).strip()
            if rest:
                self.left.append((f"{names.strip()}{{{rest}}}", [set(re.findall(r"[.#][\w-]+", one)) for one in names.split(",")]))
            said = {name: value for name, value in _said(body).items() if name in _ASKED}
            for one in names.split(",") if said else ():
                steps = [re.fullmatch(r"(\*|[\w-]+)?((?:[.#][\w-]+)*)", part) for part in one.replace(">", " ").split()]
                if steps and all(steps):
                    ids, classes = one.count("#"), one.count(".")
                    key = (re.findall(r"[.#][\w-]+", steps[-1][2]) or [steps[-1][1] or "*"])[0]
                    self.rules.setdefault(key, []).append(((ids, classes, sum(bool(s[1]) and s[1] != "*" for s in steps), order), steps, said))

    @staticmethod
    def _fits(step, element) -> bool:
        if step[1] and step[1] != "*" and step[1] != _name(element):
            return False
        classes = (element.get("class") or "").split()
        return all(part[1:] in classes if part[0] == "." else part[1:] == element.get("id") for part in re.findall(r"[.#][\w-]+", step[2]))

    def of(self, element, around: list) -> dict:
        out = {}
        keys = ["*", _name(element), *("." + one for one in (element.get("class") or "").split()), *(["#" + element.get("id")] if element.get("id") else [])]
        for _weight, steps, said in sorted((rule for key in keys for rule in self.rules.get(key, ())), key=lambda rule: rule[0]):
            if not self._fits(steps[-1], element):
                continue
            left = list(steps[:-1])
            for outer in reversed(around):
                if left and self._fits(left[-1], outer):
                    left.pop()
            if not left:
                out.update(said)
        return out

    def text(self, elements) -> str:
        if not self.left:
            return ""
        names = {name for top in elements for e in top.iter() for name in (*("." + one for one in (e.get("class") or "").split()), "#" + (e.get("id") or ""))}
        return "".join(rule for rule, steps in self.left if any(step <= names for step in steps))


def _said(body: str) -> dict:
    return {name.strip(): value.replace("!important", "").strip() for name, _, value in (one.partition(":") for one in body.split(";")) if value}


class _Piece:

    def __init__(self, data: bytes):
        self.data, self._made, self._bounds = data, None, None

    def renderer(self):
        if self._made is None:
            self._made = _renderer(self.data)
        return self._made

    def bounds(self) -> QRectF:
        if self._bounds is None:
            self._bounds = self.renderer().boundsOnElement(_OWN + "all")
        return self._bounds

    def paint(self, painter: QPainter, rect: QRectF, area: QRect, view: QRectF) -> None:
        self.renderer().render(painter, rect)


class _Filtered(_Piece):

    def __init__(self, data: bytes, region: QRectF):
        super().__init__(data)
        self.region, self._image = region, None

    def paint(self, painter, rect, area, view):
        place = _onto(view, rect)
        shown = (place * painter.deviceTransform()).mapRect(self.region)
        long = max(shown.width(), shown.height())
        if self.region.isEmpty() or not shown.intersects(QRectF(area)):
            return
        finer = self._image is None or max(self._image.width(), self._image.height()) < min(_FINEST, long) * 0.99
        if finer:
            scale = min(_FINEST, max(long, 16)) / max(self.region.width(), self.region.height())
            image = QImage(max(1, round(self.region.width() * scale)), max(1, round(self.region.height() * scale)), QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(0)
            p = _painter(image)
            self.renderer().render(p, QRectF((view.x() - self.region.x()) * scale, (view.y() - self.region.y()) * scale, view.width() * scale, view.height() * scale))
            p.end()
            self._image = image
        painter.drawImage(place.mapRect(self.region), self._image)


class _Inner:

    def __init__(self, picture: "Picture", box: QRectF, place: QTransform):
        self.picture, self.box, self.place = picture, box, place

    def paint(self, painter: QPainter, rect: QRectF, area: QRect, view: QRectF) -> None:
        painter.save()
        painter.setTransform(self.place * _onto(view, rect), True)
        self.picture.paint(painter, self.box)
        painter.restore()


class _Layer:

    def __init__(self, parts: list, opacity: float = 1.0, mode: str = "", clips: tuple = (), masks: tuple = ()):
        self.parts, self.opacity, self.mode, self.clips, self.masks = parts, opacity, mode, clips, masks

    def paint(self, painter: QPainter, rect: QRectF, area: QRect, view: QRectF) -> None:
        to_device = _onto(view, rect) * painter.deviceTransform()
        clips = []
        for clip in self.clips:
            here = clip.where(to_device)
            if clip.plain and to_device.isAffine() and not to_device.isRotating() and here.contains(QRectF(area)):
                continue
            area = area.intersected(here.toAlignedRect().adjusted(-1, -1, 1, 1))
            clips.append(clip)
        if area.isEmpty() or not self.parts:
            return
        if not clips and not self.masks and self.opacity >= 1 and not self.mode:
            for part in self.parts:
                part.paint(painter, rect, area, view)
            return
        to_area = painter.deviceTransform() * QTransform.fromTranslate(-area.x(), -area.y())
        wide = painter.device().depth() > 32

        def drawn(parts) -> QImage:
            image = QImage(area.size(), QImage.Format.Format_RGBA64_Premultiplied if wide else QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(0)
            p = _painter(image)
            p.setTransform(to_area)
            for part in parts:
                part.paint(p, rect, image.rect(), view)
            p.end()
            return image
        whole = drawn(self.parts)
        p = _painter(whole)
        p.setCompositionMode(_Mode.CompositionMode_DestinationIn)
        for clip in clips:
            p.drawImage(0, 0, drawn(clip.parts))
        for mask in self.masks:
            p.drawImage(0, 0, drawn(mask.parts) if mask.by_alpha else _by_brightness(drawn(mask.parts)))
        p.end()
        painter.save()
        ratio = painter.device().devicePixelRatioF()
        painter.resetTransform()
        painter.setOpacity(painter.opacity() * self.opacity)
        if self.mode:
            painter.setCompositionMode(_MODES[self.mode])
        painter.drawImage(QRectF(area.x() / ratio, area.y() / ratio, area.width() / ratio, area.height() / ratio), whole)
        painter.restore()


class _Cut:

    def __init__(self, parts: list, plain: bool = False, by_alpha: bool = True):
        self.parts, self.plain, self.by_alpha = parts, plain, by_alpha

    def where(self, to_device: QTransform) -> QRectF:
        out = QRectF()
        for part in self.parts:
            if isinstance(part, _Layer):
                inner = _Cut(part.parts).where(to_device)
                for clip in part.clips:
                    inner = inner.intersected(clip.where(to_device))
                out = out.united(inner)
            else:
                out = out.united(to_device.mapRect(part.bounds()))
        return out


def _painter(image: QImage) -> QPainter:
    p = QPainter(image)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    return p


def _onto(view: QRectF, rect: QRectF) -> QTransform:
    return QTransform.fromTranslate(-view.x(), -view.y()) * QTransform.fromScale(rect.width() / view.width(), rect.height() / view.height()) \
        * QTransform.fromTranslate(rect.x(), rect.y())


def _by_brightness(image: QImage) -> QImage:
    wide = image.depth() > 32
    texels = np.frombuffer(image.bits(), np.uint16 if wide else np.uint8).reshape(image.height(), image.bytesPerLine() // (8 if wide else 4), 4)
    red, blue = (0, 2) if wide else (2, 0)
    light = texels[..., red] * 0.2125 + texels[..., 1] * 0.7154 + texels[..., blue] * 0.0721
    texels[..., 3] = light + 0.5
    texels[..., :3] = 0
    return image


class _Parts:
    def __init__(self, root, view: QRectF, depth: int = 0):
        self.root, self.view, self.count, self.depth = root, view, 0, depth
        self.ids = {e.get("id"): e for e in reversed(list(root.iter())) if e.get("id")}
        sheets = [e for e in root.iter() if _name(e) == "style"]
        css = "\n".join(e.text or "" for e in sheets)
        self.rules = _Rules(css)
        self._look(root, [], {}, self.rules, False)
        self.root_look = ET.Element(root.tag, root.attrib)
        self.cleaned = False
        for outer in list(root.iter()):
            for clip in [child for child in outer if _name(child) == "clipPath"]:
                outer.remove(clip)
                self.cleaned = self.cleaned or _name(outer) != "defs"
        self.busy: set = set()
        self._needed: dict = {}

    def made(self) -> Optional[list]:
        if not self._needs(self.root):
            return [_Piece(self._file([], [child for child in self.root if _name(child) not in _NOT_DRAWN]))] if self.cleaned else None
        inside = self._inside(self.root, [])
        return self._with_effects(self.root, [], inside) if self._own(self.root) else inside

    def _look(self, element, around: list, inherited: dict, rules: _Rules, in_clip: bool) -> None:
        name = _name(element)
        said = {**{k: v for k, v in element.attrib.items() if k in _ASKED},
                **rules.of(element, around), **_said(element.get("style") or "")}
        inherited = {**inherited, **{k: said[k] for k in _INHERITED if k in said and said[k] != "inherit"}}
        for effect in _EFFECTS:
            element.attrib.pop(effect, None)
        if "style" in element.attrib:
            element.set("style", _EFFECT_TEXT.sub("", element.get("style")))

        def linked(effect: str, kind: str) -> None:
            found = _LINKED.search(said.get(effect, ""))
            if found and found[1] in self.ids and _name(self.ids[found[1]]) == kind:
                element.set(_OWN + kind, found[1])
        linked("clip-path", "clipPath")
        linked("mask", "mask")
        linked("filter", "filter")
        if name == "image" and _link(element).startswith("data:image/svg") and self.depth < 5:
            element.set(_OWN + "svg", "1")
        opacity = min(1.0, max(0.0, _number(said.get("opacity"), 1.0, 1.0)))
        if opacity < 1:
            drawn = [child for child in element if _name(child) not in _NOT_DRAWN]
            if element.get(_OWN + "svg") or name in _GROUPS and not (name != "use" and len(drawn) == 1 and _name(drawn[0]) in _SHAPES):
                element.set(_OWN + "opacity", str(opacity))
            else:
                element.set("opacity", str(opacity))
        if said.get("mix-blend-mode") in _MODES:
            element.set(_OWN + "mode", said["mix-blend-mode"])
        if said.get("mask-type") == "alpha":
            element.set(_OWN + "alpha", "1")
        if said.get("display") == "none" or name not in _GROUPS and inherited.get("visibility") in ("hidden", "collapse"):
            element.set(_OWN + "hidden", "1")
        if inherited.get("clip-rule") == "evenodd":
            element.set(_OWN + "rule", "evenodd")
        if in_clip and name in ("text", "tspan"):
            for font in _FONTS:
                if font in inherited:
                    element.set(font, inherited[font])
        for child in element:
            self._look(child, [*around, element], inherited, rules, in_clip or name == "clipPath")

    @staticmethod
    def _own(element) -> bool:
        return any(element.get(_OWN + what) for what in ("clipPath", "mask", "filter", "opacity", "mode"))

    def _needs(self, element, above: tuple = ()) -> bool:
        known = self._needed.get(element)
        if known is None:
            shown = self.ids.get(_target(element)) if _name(element) == "use" else None
            known = self._own(element) or bool(element.get(_OWN + "svg")) or any(_name(child) not in _NOT_DRAWN and self._needs(child, above) for child in element) or (
                shown is not None and shown not in above and len(above) < 50 and self._needs(shown, (*above, shown)))
            self._needed[element] = known
        return known

    def _inside(self, group, chain: list) -> list:
        out, run = [], []
        children = [child for child in group if _name(child) and _name(child) not in _NOT_DRAWN]
        if _name(group) == "switch":
            children = [child for child in children if not child.get("requiredExtensions")][:1]
        for child in [*children, None]:
            if child is not None and not self._needs(child):
                run.append(child)
                continue
            if run:
                out.append(_Piece(self._file(chain, run)))
                run = []
            if child is not None and not child.get(_OWN + "hidden"):
                out += self._one(child, chain)
        return out

    def _one(self, element, chain: list) -> list:
        name = _name(element)
        if name == "use":
            element = self._used(element)
        elif name == "svg":
            element = self._framed(element, element)
        inside = None
        if _name(element) in _GROUPS:
            inside = lambda: self._inside(element, [*chain, self._bare(element)])
        elif element.get(_OWN + "svg"):
            inside = lambda: self._inner(element, chain)
        if not self._own(element):
            return inside()
        return self._with_effects(element, chain, None if inside is None else inside())

    def _inner(self, element, chain: list) -> list:
        kind, _, text = _link(element).partition(",")
        picture = Picture(base64.b64decode(text) if "base64" in kind else unquote_to_bytes(text), self.depth + 1)
        size = picture.view.size()
        if size.isEmpty():
            return []
        width, height = _number(element.get("width"), self.view.width(), size.width()), _number(element.get("height"), self.view.height(), size.height())
        box = QRectF(_number(element.get("x"), self.view.width()), _number(element.get("y"), self.view.height()), width, height)
        if "none" not in (element.get("preserveAspectRatio") or ""):
            scale = min(width / size.width(), height / size.height())
            w, h = size.width() * scale, size.height() * scale
            box = QRectF(box.x() + (width - w) / 2, box.y() + (height - h) / 2, w, h)
        place = QTransform()
        for outer in [*chain, element]:
            place = _matrix(outer.get("transform") or "") * place
        return [_Inner(picture, box, place)]

    def _with_effects(self, element, chain: list, inside: Optional[list]) -> list:
        around = [*chain, self._bare(element)]
        filtered = element.get(_OWN + "filter")
        if filtered and (inside is None or not any(self._needs(child) for child in element)):
            plain = copy.copy(element)
            plain.attrib = {**element.attrib, "filter": f"url(#{filtered})"}
            plain.attrib.pop("opacity", None)
            inside = [_Filtered(self._file(chain, [plain]), self._filter_region(self.ids[filtered], element, chain))]
            opacity = float(element.get("opacity") or element.get(_OWN + "opacity") or 1)
        else:
            inside = [_Piece(self._file(chain, [element]))] if inside is None else inside
            opacity = float(element.get(_OWN + "opacity") or 1)
        clips = [cut for cut in [self._clip(element.get(_OWN + "clipPath"), element, around)] if cut is not None]
        masks = [cut for cut in [self._mask(element.get(_OWN + "mask"), element, around)] if cut is not None]
        return [_Layer(inside, opacity, element.get(_OWN + "mode") or "", tuple(clips), tuple(masks))]

    def _clip(self, number: Optional[str], element, chain: list) -> Optional[_Cut]:
        if not number or number in self.busy:
            return None
        self.busy.add(number)
        try:
            source = self.ids[number]
            shapes = ET.Element(_tag("g"))
            for child in source:
                if _name(child) == "use":
                    shown = self._used(child)
                    if len(shown) and _name(shown[0]) in _SHAPES:
                        shown[0] = self._white(shown[0])
                        shapes.append(shown)
                elif _name(child) in _SHAPES:
                    shapes.append(self._white(child))
            if source.get(_OWN + "clipPath"):
                shapes.set(_OWN + "clipPath", source.get(_OWN + "clipPath"))
            places = [self._placed(outer.get("transform")) for outer in chain if outer.get("transform")]
            if source.get("transform"):
                places.append(self._placed(source.get("transform")))
            if source.get("clipPathUnits") == "objectBoundingBox":
                box = self._box(element)
                places.append(self._placed(f"matrix({box.width()} 0 0 {box.height()} {box.x()} {box.y()})"))
            turns = [*places, *shapes.iter()]
            plain = (len(shapes) == 1 and _name(shapes[0]) == "rect" and not shapes[0].get("rx") and not shapes[0].get("ry")
                     and not shapes.get(_OWN + "clipPath") and not shapes[0].get(_OWN + "clipPath") and all(_upright(e.get("transform")) for e in turns))
            frame = ET.Element(_tag("g"))
            frame.append(shapes)
            return _Cut(self._inside(frame, places), plain)
        finally:
            self.busy.discard(number)

    def _mask(self, number: Optional[str], element, chain: list) -> Optional[_Cut]:
        if not number or number in self.busy:
            return None
        self.busy.add(number)
        try:
            source = self.ids[number]
            places = [self._placed(outer.get("transform")) for outer in chain if outer.get("transform")]
            box = None
            inner = places
            if source.get("maskContentUnits") == "objectBoundingBox":
                box = self._box(element)
                inner = [*places, self._placed(f"matrix({box.width()} 0 0 {box.height()} {box.x()} {box.y()})")]
            group = ET.Element(_tag("g"), {k: v for k, v in source.attrib.items() if k in ("class", "style", "fill", "stroke", "stroke-width")})
            group.extend(source)
            frame = ET.Element(_tag("g"))
            frame.append(group)
            content = self._inside(frame, inner)
            region = ET.Element(_tag("g"))
            around = self._region(source, source.get("maskUnits") == "userSpaceOnUse", box or self._box(element) if source.get("maskUnits") != "userSpaceOnUse" else None)
            region.append(ET.Element(_tag("rect"), {"x": str(around.x()), "y": str(around.y()), "width": str(around.width()), "height": str(around.height()), "fill": "#fff"}))
            clips = [_Cut([_Piece(self._file(places, [region]))], all(_upright(e.get("transform")) for e in places))]
            own = self._clip(source.get(_OWN + "clipPath"), element, chain)
            return _Cut([_Layer(content, clips=(*clips, own) if own is not None else tuple(clips))], by_alpha=bool(source.get(_OWN + "alpha")))
        finally:
            self.busy.discard(number)

    def _region(self, source, by_picture: bool, box: Optional[QRectF]) -> QRectF:
        x, y, w, h = (source.get(k) for k in ("x", "y", "width", "height"))
        if by_picture:
            v = self.view
            return QRectF(_number(x, v.width(), v.x() - v.width() / 10), _number(y, v.height(), v.y() - v.height() / 10),
                          _number(w, v.width(), v.width() * 1.2), _number(h, v.height(), v.height() * 1.2))
        return QRectF(box.x() + box.width() * _number(x, 1, -0.1), box.y() + box.height() * _number(y, 1, -0.1),
                      box.width() * _number(w, 1, 1.2), box.height() * _number(h, 1, 1.2))

    def _filter_region(self, source, element, chain: list) -> QRectF:
        by_picture = source.get("filterUnits") == "userSpaceOnUse"
        r = self._region(source, by_picture, None if by_picture else self._box(element))
        places = [self._placed(outer.get("transform")) for outer in [*chain, element] if outer.get("transform")]
        rect = ET.Element(_tag("rect"), {"x": str(r.x()), "y": str(r.y()), "width": str(r.width()), "height": str(r.height())})
        return _Piece(self._file(places, [rect])).bounds().intersected(self.view)

    @staticmethod
    def _placed(transform: str):
        return ET.Element(_tag("g"), {"transform": transform})

    def _bare(self, element):
        return ET.Element(_tag("g"), {k: v for k, v in element.attrib.items() if not k.startswith(_OWN) and k not in ("x", "y", "width", "height", "viewBox")}
                          if _name(element) != "a" else {k: v for k, v in element.attrib.items() if k in ("transform", "class", "style", "fill", "stroke")})

    def _used(self, use):
        out = ET.Element(_tag("g"), {k: v for k, v in use.attrib.items() if k not in ("x", "y", "width", "height", "href", f"{{{_LINK}}}href")})
        if use.get("x") or use.get("y"):
            out.set("transform", f"{use.get('transform') or ''} translate({_number(use.get('x'))} {_number(use.get('y'))})".strip())
        shown = self.ids.get(_target(use))
        if shown is None or use in self.busy or shown in self.busy:
            return out
        self.count += sum(1 for _ in shown.iter())
        if self.count > _TOO_MANY:
            raise ValueError("an SVG file that uses its own parts too often")
        self.busy.add(shown)
        try:
            out.append(self._framed(shown, use) if _name(shown) in ("symbol", "svg") else copy.deepcopy(shown))
        finally:
            self.busy.discard(shown)
        return out

    def _framed(self, source, sized):
        out = ET.Element(_tag("g"), {k: v for k, v in source.attrib.items() if k not in ("x", "y", "width", "height", "viewBox", "preserveAspectRatio")})
        out.extend(copy.deepcopy(child) for child in source)
        box = [float(n) for n in re.findall(r"[-+]?[\d.]+(?:[eE][-+]?\d+)?", source.get("viewBox") or "")]
        width = _number(sized.get("width") or source.get("width"), self.view.width(), self.view.width())
        height = _number(sized.get("height") or source.get("height"), self.view.height(), self.view.height())
        place = f"translate({_number(source.get('x'))} {_number(source.get('y'))})" if _name(source) == "svg" else ""
        if len(box) == 4 and box[2] > 0 and box[3] > 0:
            how = source.get("preserveAspectRatio") or "xMidYMid meet"
            sx, sy = width / box[2], height / box[3]
            if "none" not in how:
                sx = sy = max(sx, sy) if "slice" in how else min(sx, sy)
            left = (width - box[2] * sx) * (0 if "xMin" in how else 1 if "xMax" in how else 0.5)
            top = (height - box[3] * sy) * (0 if "YMin" in how else 1 if "YMax" in how else 0.5)
            place += f" matrix({sx} 0 0 {sy} {left - box[0] * sx} {top - box[1] * sy})"
        if place:
            out.set("transform", f"{source.get('transform') or ''} {place}".strip())
        return out

    def _white(self, shape):
        keep = {k: v for k, v in shape.attrib.items() if k in _PLACES or k in _FONTS or k in (_OWN + "clipPath", _OWN + "hidden")}
        out = ET.Element(shape.tag, {**keep, "fill": "#fff", "stroke": "none"})
        if shape.get(_OWN + "rule"):
            out.set("fill-rule", "evenodd")
        if shape.get(_OWN + "hidden"):
            out.set("display", "none")
        if _name(shape) in ("text", "tspan"):
            out.text, out.tail = shape.text, shape.tail
            out.extend(self._white(child) for child in shape if _name(child) == "tspan")
        return out

    def _box(self, element) -> QRectF:
        def form(e):
            name = _name(e)
            if name == "use":
                return form(self._used(e))
            if name in _SHAPES:
                return self._white(e)
            if name == "image":
                return ET.Element(_tag("rect"), {k: v for k, v in e.attrib.items() if k in _PLACES})
            out = ET.Element(_tag("g"), {k: v for k, v in e.attrib.items() if k == "transform"})
            out.extend(form(child) for child in e if _name(child) and _name(child) not in _NOT_DRAWN)
            return out
        found = form(element)
        found.attrib.pop("transform", None)
        return _Piece(self._file([], [found])).bounds()

    def _file(self, chain: list, elements: list) -> bytes:
        v = self.view
        root = ET.Element(_tag("svg"), {k: val for k, val in self.root.attrib.items() if k not in ("x", "y", "width", "height", "viewBox", "preserveAspectRatio", "id")
                                        and not k.startswith(_OWN) and not k.startswith("{")})
        root.set("viewBox", f"{v.x()} {v.y()} {v.width()} {v.height()}")
        root.set("width", str(v.width()))
        root.set("height", str(v.height()))
        style = ET.SubElement(root, _tag("style"))
        needed: dict = {}

        def want(numbers) -> None:
            for number in numbers:
                if number in self.ids and number not in needed:
                    needed[number] = None
                    want(links(self.ids[number]))
                    needed[number] = needed.pop(number) or self.ids[number]

        def links(element) -> list:
            out = []
            for e in element.iter():
                out += [n for value in e.attrib.values() if "url(" in value for n in _LINKED.findall(value)]
                if _target(e):
                    out.append(_target(e))
            return out
        for e in (*chain, *elements):
            want(links(e))
        while True:
            style.text, many = self.rules.text([self.root_look, *chain, *elements, *needed.values()]), len(needed)
            want(_LINKED.findall(style.text))
            if len(needed) == many:
                break
        if not style.text:
            root.remove(style)
        if needed:
            ET.SubElement(root, _tag("defs")).extend(needed.values())
        at = ET.SubElement(root, _tag("g"), {"id": _OWN + "all"})
        for outer in chain:
            at = ET.SubElement(at, outer.tag, outer.attrib)
        at.extend(elements)
        return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _upright(transform: Optional[str]) -> bool:
    for name, numbers in re.findall(r"(\w+)\s*\(([^)]*)\)", transform or ""):
        if name == "matrix":
            m = [float(n) for n in re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", numbers)]
            if len(m) != 6 or m[1] or m[2]:
                return False
        elif name not in ("translate", "scale"):
            return False
    return True


class Picture:

    def __init__(self, data: bytes, depth: int = 0):
        data = bytes(data)
        self.whole = _renderer(data)
        self.view = self.whole.viewBoxF()
        self.parts: Optional[list] = None
        try:
            text = gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
            if not self.view.isEmpty() and re.search(rb"clip-path|clipPath|data:image/svg|mask|filter|opacity|mix-blend-mode", text):
                self.parts = _Parts(ET.fromstring(text), self.view, depth).made()
        except (ET.ParseError, ValueError, LookupError, OSError, RecursionError) as e:
            print(f"[WARNING] skin_maker: an SVG file is drawn without its clip paths: {e!r}")

    def paint(self, painter: QPainter, rect: QRectF) -> None:
        painter.save()
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        painter.setClipRect(rect, Qt.ClipOperation.IntersectClip)
        if self.parts is None:
            self.whole.render(painter, rect)
        else:
            device = painter.device()
            area = QRect(0, 0, round(device.width() * device.devicePixelRatioF()), round(device.height() * device.devicePixelRatioF()))
            area = area.intersected(painter.deviceTransform().mapRect(painter.clipBoundingRect()).toAlignedRect())
            for part in self.parts:
                part.paint(painter, rect, area, self.view)
        painter.restore()


__all__ = ["Picture"]
