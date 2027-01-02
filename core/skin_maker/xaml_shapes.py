from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPainterPath, QTransform

from core.skin_maker.scripts.svg_paths import _arc, parsed

_NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def shape_in(text: str) -> Optional[tuple]:
    if "<!ENTITY" in text:
        return None
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return None
    if _kind(root) != "SimpleGeometryShape":
        return None
    path = _property(root, "Geometry") or _only(root)
    return None if path is None or path.isEmpty() else (root.get("DisplayName", "").strip(), path)


def _kind(node) -> str:
    return node.tag.rpartition("}")[2]


def _numbers(text: Optional[str]) -> list:
    return [float(n) for n in _NUMBER.findall(text or "")]


def _inner(node, name: str) -> list:
    out = [child for part in node if _kind(part).partition(".")[2] == name for child in part]
    return list(out[0]) if len(out) == 1 and _kind(out[0]).endswith("Collection") else out


def _children(node, name: str) -> list:
    return _inner(node, name) + [child for child in node if "." not in _kind(child)]


def _property(node, name: str) -> Optional[QPainterPath]:
    if node.get(name):
        return _written(node.get(name))
    inner = _inner(node, name)
    return _path(inner[0]) if inner else None


def _only(node) -> Optional[QPainterPath]:
    inner = [child for child in node if "." not in _kind(child)]
    return _path(inner[0]) if inner else None


def _written(text: str) -> QPainterPath:
    rule = re.match(r"\s*[Ff]\s*([01])", text)
    return _filled(parsed(text[rule.end():] if rule else text), rule is not None and rule[1] == "1")


def _filled(path: QPainterPath, winding: bool) -> QPainterPath:
    if not winding:
        return path
    box, pictures = path.boundingRect(), []
    if box.isEmpty():
        return path
    for rule in (Qt.FillRule.OddEvenFill, Qt.FillRule.WindingFill):
        path.setFillRule(rule)
        picture = QImage(200, 200, QImage.Format.Format_Grayscale8)
        picture.fill(0)
        painter = QPainter(picture)
        painter.scale(200 / box.width(), 200 / box.height())
        painter.translate(-box.topLeft())
        painter.fillPath(path, Qt.GlobalColor.white)
        painter.end()
        pictures.append(picture)
    if pictures[0] == pictures[1]:
        path.setFillRule(Qt.FillRule.OddEvenFill)
        return path
    grow = 1000 / max(box.width(), box.height())
    path = QTransform.fromScale(grow, grow).map(path)
    path.setFillRule(Qt.FillRule.WindingFill)
    return QTransform.fromScale(1 / grow, 1 / grow).map(path.simplified())


def _path(node) -> QPainterPath:
    kind, out = _kind(node), QPainterPath()
    if kind in ("PathGeometry", "StreamGeometry", "Geometry"):
        figures = node.get("Figures") or (node.text or "").strip()
        out = parsed(figures) if figures else QPainterPath()
        for figure in _children(node, "Figures"):
            _figure(figure, out)
        out = _filled(out, node.get("FillRule") == "Nonzero")
    elif kind == "GeometryGroup":
        for child in _children(node, "Children"):
            out.addPath(_path(child))
        out = _filled(out, node.get("FillRule") == "Nonzero")
    elif kind == "CombinedGeometry":
        one, two = (_property(node, name) or QPainterPath() for name in ("Geometry1", "Geometry2"))
        how = node.get("GeometryCombineMode", "Union")
        out = {"Union": one.united, "Intersect": one.intersected, "Exclude": one.subtracted}[how](two) if how in ("Union", "Intersect", "Exclude") else one.united(two).subtracted(one.intersected(two))
    elif kind == "EllipseGeometry":
        x, y = (_numbers(node.get("Center")) or [0, 0])[:2]
        out.addEllipse(QPointF(x, y), *(abs((_numbers(node.get(key)) or [0])[0]) for key in ("RadiusX", "RadiusY")))
    elif kind == "RectangleGeometry":
        rect, rounds = _numbers(node.get("Rect")), [abs((_numbers(node.get(key)) or [0])[0]) for key in ("RadiusX", "RadiusY")]
        if len(rect) == 4:
            out.addRoundedRect(QRectF(*rect), *rounds) if all(rounds) else out.addRect(QRectF(*rect))
    elif kind == "LineGeometry":
        start, end = (_numbers(node.get(key)) or [0, 0] for key in ("StartPoint", "EndPoint"))
        out.moveTo(*start[:2])
        out.lineTo(*end[:2])
    return _transform(node, "Transform").map(out)


def _figure(node, out: QPainterPath) -> None:
    start = _numbers(node.get("StartPoint")) or [0, 0]
    out.moveTo(*start[:2])
    for part in _children(node, "Segments"):
        kind = _kind(part)
        v = [n for key in ("Point", "Point1", "Point2", "Point3") for n in _numbers(part.get(key))]
        for point in _inner(part, "Points"):
            v += _numbers(point.text)
        v += _numbers(part.get("Points"))
        size = {"LineSegment": 2, "PolyLineSegment": 2, "BezierSegment": 6, "PolyBezierSegment": 6, "QuadraticBezierSegment": 4, "PolyQuadraticBezierSegment": 4, "ArcSegment": 2}.get(kind, 0)
        for at in range(0, len(v) - size + 1 if size else 0, size or 1):
            some, now = v[at:at + size], out.currentPosition()
            if kind == "ArcSegment":
                wide = (_numbers(part.get("Size")) * 2 or [0, 0])[:2]
                _arc(out, (now.x(), now.y()), *wide, (_numbers(part.get("RotationAngle")) or [0])[0], part.get("IsLargeArc", "").lower() == "true",
                     part.get("SweepDirection", "") == "Clockwise", tuple(some))
            else:
                {2: out.lineTo, 4: out.quadTo, 6: out.cubicTo}[size](*some)
    if node.get("IsClosed", "").lower() == "true":
        out.closeSubpath()


def _transform(node, name: str) -> QTransform:
    if node.get(name):
        v = _numbers(node.get(name))
        return QTransform(*v[:6]) if len(v) >= 6 else QTransform()
    out = QTransform()
    for one in _inner(node, name):
        out = out * _one_transform(one)
    return out


def _one_transform(node) -> QTransform:
    kind = _kind(node)

    def number(key, usual=0.0):
        return (_numbers(node.get(key)) or [usual])[0]
    center = QTransform.fromTranslate(number("CenterX"), number("CenterY"))
    back = QTransform.fromTranslate(-number("CenterX"), -number("CenterY"))
    if kind == "TransformGroup":
        out = QTransform()
        for child in _children(node, "Children"):
            out = out * _one_transform(child)
        return out
    if kind == "MatrixTransform":
        v = _numbers(node.get("Matrix"))
        return QTransform(*v[:6]) if len(v) >= 6 else QTransform()
    if kind == "TranslateTransform":
        return QTransform.fromTranslate(number("X"), number("Y"))
    made = {"RotateTransform": lambda: QTransform().rotate(number("Angle")), "ScaleTransform": lambda: QTransform.fromScale(number("ScaleX", 1), number("ScaleY", 1)),
            "SkewTransform": lambda: QTransform(1, math.tan(math.radians(number("AngleY"))), math.tan(math.radians(number("AngleX"))), 1, 0, 0)}.get(kind)
    return back * made() * center if made else QTransform()


__all__ = ["shape_in"]
