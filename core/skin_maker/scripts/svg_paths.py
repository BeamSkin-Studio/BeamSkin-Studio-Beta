from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET

from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainterPath, QTransform

_NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_COUNT = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}


def parsed(data: str) -> QPainterPath:
    path, x, y, start, before, control = QPainterPath(), 0.0, 0.0, (0.0, 0.0), "", (0.0, 0.0)
    for letter, rest in re.findall(r"([MmLlHhVvCcSsQqTtAaZz])([^MmLlHhVvCcSsQqTtAaZz]*)", data):
        kind, small = letter.upper(), letter.islower()
        if kind == "A":
            numbers = [float(n) for group in re.findall(r"\s*,?\s*({0})\s*,?\s*({0})\s*,?\s*({0})\s*,?\s*([01])\s*,?\s*([01])\s*,?\s*({0})\s*,?\s*({0})".format(_NUMBER.pattern), rest) for n in group]
        else:
            numbers = [float(n) for n in _NUMBER.findall(rest)]
        if kind == "Z":
            path.closeSubpath()
            (x, y), before = start, "Z"
            continue
        size = _COUNT[kind]
        for at in range(0, len(numbers) - size + 1, size):
            v = numbers[at:at + size]
            if kind == "H":
                x = v[0] + (x if small else 0)
            elif kind == "V":
                y = v[0] + (y if small else 0)
            elif kind == "A":
                end = v[5] + (x if small else 0), v[6] + (y if small else 0)
                _arc(path, (x, y), v[0], v[1], v[2], bool(v[3]), bool(v[4]), end)
                x, y = end
                before = "A"
                continue
            else:
                if small:
                    v = [n + (y if i % 2 else x) for i, n in enumerate(v)]
                if kind == "S":
                    v = [*((2 * x - control[0], 2 * y - control[1]) if before in "CS" and before else (x, y)), *v]
                elif kind == "T":
                    v = [*((2 * x - control[0], 2 * y - control[1]) if before in "QT" and before else (x, y)), *v]
                if kind in "CS":
                    path.cubicTo(*v)
                    control = v[2], v[3]
                elif kind in "QT":
                    path.quadTo(*v)
                    control = v[0], v[1]
                x, y = v[-2:]
            if kind == "M" and not at:
                path.moveTo(x, y)
                start = x, y
            elif kind in "LHVM":
                path.lineTo(x, y)
            before = kind
    return path


def _arc(path: QPainterPath, start: tuple, rx: float, ry: float, angle: float, large: bool, sweep: bool, end: tuple) -> None:
    rx, ry = abs(rx), abs(ry)
    if not rx or not ry or start == end:
        path.lineTo(*end)
        return
    turn = math.radians(angle)
    c, s = math.cos(turn), math.sin(turn)
    dx, dy = (start[0] - end[0]) / 2, (start[1] - end[1]) / 2
    px, py = c * dx + s * dy, c * dy - s * dx
    grow = math.sqrt(max(1.0, (px / rx) ** 2 + (py / ry) ** 2))
    rx, ry = rx * grow, ry * grow
    under = (rx * py) ** 2 + (ry * px) ** 2
    root = math.sqrt(max(0.0, (rx * ry) ** 2 - under) / under) * (-1 if large == sweep else 1) if under else 0
    qx, qy = root * rx * py / ry, -root * ry * px / rx
    cx, cy = c * qx - s * qy + (start[0] + end[0]) / 2, s * qx + c * qy + (start[1] + end[1]) / 2
    first = math.atan2((py - qy) / ry, (px - qx) / rx)
    way = math.atan2((-py - qy) / ry, (-px - qx) / rx) - first
    way += 2 * math.pi if sweep and way < 0 else -2 * math.pi if not sweep and way > 0 else 0
    unit = QPainterPath()
    unit.arcMoveTo(QRectF(-1, -1, 2, 2), -math.degrees(first))
    unit.arcTo(QRectF(-1, -1, 2, 2), -math.degrees(first), -math.degrees(way))
    path.connectPath(QTransform(c * rx, s * rx, -s * ry, c * ry, cx, cy).map(unit))


def _matrix(text: str) -> QTransform:
    out = QTransform()
    for name, rest in re.findall(r"(\w+)\s*\(([^)]*)\)", text or ""):
        v = [float(n) for n in _NUMBER.findall(rest)]
        one = {"matrix": lambda: QTransform(*v[:6]), "translate": lambda: QTransform.fromTranslate(v[0], v[1] if len(v) > 1 else 0), "scale": lambda: QTransform.fromScale(v[0], v[-1]),
               "rotate": lambda: QTransform.fromTranslate(*v[1:3]).rotate(v[0]).translate(-v[1], -v[2]) if len(v) > 2 else QTransform().rotate(v[0]),
               "skewX": lambda: QTransform(1, 0, math.tan(math.radians(v[0])), 1, 0, 0), "skewY": lambda: QTransform(1, math.tan(math.radians(v[0])), 0, 1, 0, 0)}.get(name)
        out = (one() if one and v else QTransform()) * out
    return out


def paths_of(text: str) -> list:
    if "<!ENTITY" in text:
        return []
    out: list = []

    def walk(node, matrix):
        matrix = _matrix(node.get("transform", "")) * matrix
        name, kind = node.get("id", ""), node.tag.rpartition("}")[2]

        def number(key):
            found = _NUMBER.match(node.get(key, "").strip())
            return float(found[0]) if found else 0.0
        path = QPainterPath()
        if kind == "path":
            path = parsed(node.get("d", ""))
        elif kind == "rect":
            path.addRoundedRect(QRectF(number("x"), number("y"), number("width"), number("height")), number("rx"), number("ry") or number("rx"))
        elif kind in ("circle", "ellipse"):
            rx, ry = (number("r"),) * 2 if kind == "circle" else (number("rx"), number("ry"))
            path.addEllipse(QRectF(number("cx") - rx, number("cy") - ry, 2 * rx, 2 * ry))
        elif kind in ("polygon", "polyline", "line"):
            v = [number(k) for k in ("x1", "y1", "x2", "y2")] if kind == "line" else [float(n) for n in _NUMBER.findall(node.get("points", ""))]
            path = parsed("M" + " ".join(map(str, v)) + ("Z" if kind == "polygon" else "")) if len(v) >= 4 else path
        if not path.isEmpty():
            out.append((name, matrix.map(path)))
        for child in node:
            walk(child, matrix)
    try:
        walk(ET.fromstring(text), QTransform())
    except ET.ParseError:
        found = re.findall(r"""\bd\s*=\s*["']([^"']+)""", text)
        out += [("", parsed(d)) for d in (found or ([text] if re.match(r"\s*[Mm]", text) else []))]
    return out
