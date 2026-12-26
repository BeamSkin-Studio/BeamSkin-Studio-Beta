from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QPainterPathStroker, QTransform


def _corners(*points):
    def make(area: QRectF, _p: dict) -> QPainterPath:
        path = QPainterPath()
        for i, (x, y) in enumerate(points):
            spot = QPointF(area.left() + x * area.width(), area.top() + y * area.height())
            path.lineTo(spot) if i else path.moveTo(spot)
        path.closeSubpath()
        return path
    return make


_LARGE = QTransform.fromScale(1000, 1000)


def _in_unit(draw):
    def make(area: QRectF, p: dict) -> QPainterPath:
        path = QTransform.fromScale(0.001, 0.001).map(draw(p))
        return (QTransform.fromScale(area.width(), area.height()) * QTransform.fromTranslate(area.left(), area.top())).map(path)
    return make


def _regular(area: QRectF, count: int, inner: float = 0.0) -> QPainterPath:
    path, middle = QPainterPath(), area.center()
    for i in range(count * (2 if inner else 1)):
        turn = -math.pi / 2 + i * (math.pi if inner else 2 * math.pi) / count
        reach = inner if inner and i % 2 else 1
        point = QPointF(middle.x() + area.width() / 2 * reach * math.cos(turn), middle.y() + area.height() / 2 * reach * math.sin(turn))
        path.lineTo(point) if i else path.moveTo(point)
    path.closeSubpath()
    return path


def _ellipse(area, _p):
    path = QPainterPath()
    path.addEllipse(area)
    return path


def _rounded(area, p):
    path = QPainterPath()
    path.addRoundedRect(area, p["radius"], p["radius"])
    return path


def _heart(_p):
    path = QPainterPath(QPointF(0.5, 1.0))
    path.cubicTo(0.42, 0.88, 0.0, 0.62, 0.0, 0.3)
    path.cubicTo(0.0, 0.1, 0.13, 0.0, 0.27, 0.0)
    path.cubicTo(0.38, 0.0, 0.46, 0.07, 0.5, 0.17)
    path.cubicTo(0.54, 0.07, 0.62, 0.0, 0.73, 0.0)
    path.cubicTo(0.87, 0.0, 1.0, 0.1, 1.0, 0.3)
    path.cubicTo(1.0, 0.62, 0.58, 0.88, 0.5, 1.0)
    return _LARGE.map(path)


def _gear(_p, teeth: int = 8):
    path, step = QPainterPath(), 2 * math.pi / teeth
    for i in range(teeth):
        for j, (part, reach) in enumerate(((-0.30, 0.38), (-0.17, 0.5), (0.17, 0.5), (0.30, 0.38))):
            turn = -math.pi / 2 + (i + part) * step
            spot = QPointF(0.5 + reach * math.cos(turn), 0.5 + reach * math.sin(turn))
            path.lineTo(spot) if i or j else path.moveTo(spot)
    path.closeSubpath()
    hole = QPainterPath()
    hole.addEllipse(QPointF(0.5, 0.5), 0.17, 0.17)
    return _LARGE.map(path).subtracted(_LARGE.map(hole))


def _ring(_p):
    path, hole = QPainterPath(), QPainterPath()
    path.addEllipse(QRectF(0, 0, 1, 1))
    hole.addEllipse(QRectF(0.2, 0.2, 0.6, 0.6))
    return _LARGE.map(path).subtracted(_LARGE.map(hole))


def _with_tail(body: QRectF, kind: str):
    def draw(_p):
        path, tail = QPainterPath(), QPainterPath()
        if kind == "rect":
            path.addRect(body)
        elif kind == "rounded":
            path.addRoundedRect(body, 0.12, 0.12 * 1 / 0.75)
        elif kind == "ellipse":
            path.addEllipse(body)
        else:
            for x, y, r in ((0.22, 0.42, 0.2), (0.38, 0.24, 0.22), (0.62, 0.22, 0.21), (0.8, 0.42, 0.195), (0.68, 0.56, 0.2),
                            (0.45, 0.58, 0.2), (0.28, 0.54, 0.18), (0.5, 0.42, 0.2)):
                puff = QPainterPath()
                puff.addEllipse(QPointF(x, y), r, r)
                path = path.united(_LARGE.map(puff))
            for x, y, r in ((0.27, 0.85, 0.05), (0.18, 0.96, 0.034)):
                path.addEllipse(QPointF(1000 * x, 1000 * y), 1000 * r, 1000 * r)
            return path
        tail.moveTo(0.22, 0.6)
        tail.lineTo(0.12, 1.0)
        tail.lineTo(0.45, 0.6)
        tail.closeSubpath()
        return _LARGE.map(path).united(_LARGE.map(tail))
    return draw


_BODY = QRectF(0, 0, 1, 0.75)

_AREAS = {
    "rect": ("Rectangle", _corners((0, 0), (1, 0), (1, 1), (0, 1))), "rounded": ("Rounded rectangle", _rounded), "ellipse": ("Ellipse", _ellipse),
    "polygon": ("Polygon", lambda area, p: _regular(area, max(3, int(p["sides"])))),
    "star": ("Star", lambda area, p: _regular(area, max(3, int(p["sides"])), p["inner"])),
    "triangle": ("Triangle", _corners((0.5, 0), (1, 1), (0, 1))), "right_triangle": ("Right triangle", _corners((0, 0), (1, 1), (0, 1))),
    "diamond": ("Diamond", _corners((0.5, 0), (1, 0.5), (0.5, 1), (0, 0.5))),
    "trapezoid": ("Trapezoid", _corners((0.22, 0), (0.78, 0), (1, 1), (0, 1))),
    "parallelogram": ("Parallelogram", _corners((0.25, 0), (1, 0), (0.75, 1), (0, 1))),
    "block_arrow": ("Block arrow", _corners((0, 0.25), (0.6, 0.25), (0.6, 0), (1, 0.5), (0.6, 1), (0.6, 0.75), (0, 0.75))),
    "notched_arrow": ("Notched arrow", _corners((0, 0.25), (0.6, 0.25), (0.6, 0), (1, 0.5), (0.6, 1), (0.6, 0.75), (0, 0.75), (0.15, 0.5))),
    "pentagon_arrow": ("Pentagon arrow", _corners((0, 0), (0.7, 0), (1, 0.5), (0.7, 1), (0, 1))),
    "chevron": ("Chevron", _corners((0, 0), (0.7, 0), (1, 0.5), (0.7, 1), (0, 1), (0.3, 0.5))),
    "callout": ("Speech bubble", _in_unit(_with_tail(_BODY, "rect"))), "round_callout": ("Rounded speech bubble", _in_unit(_with_tail(_BODY, "rounded"))),
    "oval_callout": ("Oval speech bubble", _in_unit(_with_tail(_BODY, "ellipse"))), "cloud": ("Thought bubble", _in_unit(_with_tail(_BODY, "cloud"))),
    "lightning": ("Lightning", _corners((0.36, 0), (0.86, 0), (0.6, 0.36), (0.88, 0.36), (0.2, 1), (0.42, 0.52), (0.12, 0.52))),
    "check": ("Check mark", _corners((0, 0.56), (0.15, 0.4), (0.38, 0.64), (0.85, 0.08), (1, 0.22), (0.39, 0.94))),
    "cross": ("Cross", _corners((0.18, 0), (0.5, 0.32), (0.82, 0), (1, 0.18), (0.68, 0.5), (1, 0.82), (0.82, 1), (0.5, 0.68), (0.18, 1), (0, 0.82),
                                (0.32, 0.5), (0, 0.18))),
    "plus": ("Plus", _corners((0.33, 0), (0.67, 0), (0.67, 0.33), (1, 0.33), (1, 0.67), (0.67, 0.67), (0.67, 1), (0.33, 1), (0.33, 0.67), (0, 0.67),
                              (0, 0.33), (0.33, 0.33))),
    "gear": ("Gear", _in_unit(_gear)), "heart": ("Heart", _in_unit(_heart)), "ring": ("Ring", _in_unit(_ring)),
}
CUSTOM = "custom"
LINES = {"line": "Line", "arrow": "Arrow"}
SHAPES = {**{name: label for name, (label, _draw) in _AREAS.items()}, **LINES}
DASHES = {"solid": "Solid", "dash": "Dashes", "dot": "Dots", "dash_dot": "Dash, dot", "dash_dot_dot": "Dash, dot, dot"}
_PATTERNS = {"dash": (4, 2), "dot": (1, 1), "dash_dot": (4, 2, 1, 2), "dash_dot_dot": (4, 2, 1, 1, 1, 2)}
ENDS = {"flat": "Flat", "round": "Rounded", "arrow": "Arrow", "filled": "Filled arrow"}


def is_line(p: dict) -> bool:
    return p.get("shape") in LINES or p.get("shape") == "path" and not p.get("closed")


def shape_path(p: dict) -> QPainterPath:
    width, height, kind = p["width"], p["height"], p["shape"]
    if kind == "path":
        return drawn_path(p["points"], bool(p.get("closed")))
    if kind in _AREAS:
        return _AREAS[kind][1](QRectF(0, 0, width, height).normalized(), p)
    if kind == CUSTOM and p.get("outline"):
        return QTransform.fromScale(width, height).map(_outline(p["outline"]))
    path = QPainterPath()
    path.moveTo(0, 0)
    if kind == "arrow":
        length = math.hypot(width, height) or 1
        head = min(length, max(4 * p["line_width"], length * 0.12))
        ux, uy = width / length, height / length
        path.lineTo(width - ux * head * 0.8, height - uy * head * 0.8)
        tail = QPointF(width - ux * head, height - uy * head)
        side = QPointF(-uy * head * 0.45, ux * head * 0.45)
        path.moveTo(width, height)
        path.lineTo(tail + side)
        path.lineTo(tail - side)
        path.closeSubpath()
    elif kind == "line":
        path.lineTo(width, height)
    else:
        path.addRect(QRectF(0, 0, width, height).normalized())
    return path


def _outline(points) -> QPainterPath:
    path, i = QPainterPath(), 0
    path.setFillRule(Qt.FillRule.OddEvenFill)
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


def elements(path: QPainterPath) -> tuple:
    return tuple((path.elementAt(i).type.value, round(path.elementAt(i).x, 5), round(path.elementAt(i).y, 5)) for i in range(path.elementCount()))


def outline_of(path: QPainterPath) -> tuple:
    box = path.boundingRect()
    wide, high = max(box.width(), 1e-3), max(box.height(), 1e-3)
    unit = (QTransform.fromTranslate(-box.x(), -box.y()) * QTransform.fromScale(1 / wide, 1 / high)).map(path)
    return {"shape": CUSTOM, "outline": elements(unit)}, box


def nodes_of(path: QPainterPath) -> list:
    out, now = [], []

    def end():
        if len(now) > 1:
            closed = abs(now[0][0] - now[-1][0]) + abs(now[0][1] - now[-1][1]) < 1e-3
            if closed:
                last = now.pop()
                now[0] = [*now[0][:2], *last[2:4], *now[0][4:]]
            out.append(([tuple(n) for n in now], closed))
        now.clear()
    i = 0
    while i < path.elementCount():
        e = path.elementAt(i)
        if e.type.value == 0:
            end()
            now.append([e.x, e.y] * 3)
        elif e.type.value == 1:
            now.append([e.x, e.y] * 3)
        elif i + 2 < path.elementCount():
            b, c = path.elementAt(i + 1), path.elementAt(i + 2)
            now[-1][4:] = e.x, e.y
            now.append([c.x, c.y, b.x, b.y, c.x, c.y])
            i += 2
        i += 1
    end()
    return out


def drawn_path(nodes, closed: bool) -> QPainterPath:
    path = QPainterPath()
    if not nodes:
        return path
    path.moveTo(nodes[0][0], nodes[0][1])
    for a, b in [*zip(nodes, nodes[1:]), *([(nodes[-1], nodes[0])] if closed and len(nodes) > 1 else [])]:
        if tuple(a[4:6]) == tuple(a[:2]) and tuple(b[2:4]) == tuple(b[:2]):
            path.lineTo(b[0], b[1])
        else:
            path.cubicTo(a[4], a[5], b[2], b[3], b[0], b[1])
    if closed:
        path.closeSubpath()
    return path


def special_line(p: dict) -> bool:
    return p.get("dash", "solid") != "solid" or is_line(p) and (p.get("start", "flat") != "flat" or p.get("end", "flat") != "flat")


def stroked(path: QPainterPath, p: dict) -> QPainterPath:
    width, open_ = p["line_width"], is_line(p) and p.get("shape") != "arrow"
    ends = (p.get("start", "flat"), p.get("end", "flat")) if open_ else ("flat", "flat")
    length = path.length() if open_ else 0
    heads, line = [], path
    if p.get("shape") == "arrow":
        line = QPainterPath(QPointF(path.elementAt(0).x, path.elementAt(0).y))
        line.lineTo(path.elementAt(1).x, path.elementAt(1).y)
    if length > 0:
        head = min(width * 3.2, length * 0.45)
        cut = [0.0, 1.0]
        for i, end in enumerate(ends):
            if end not in ("arrow", "filled"):
                continue
            tip, back = path.pointAtPercent(i), path.pointAtPercent(path.percentAtLength(head if i == 0 else length - head))
            way = tip - back
            far = math.hypot(way.x(), way.y()) or 1
            u = QPointF(way.x() / far, way.y() / far)
            side = QPointF(-u.y(), u.x()) * head * (0.5 if end == "filled" else 0.62)
            base = tip - u * head
            shape = QPainterPath()
            if end == "filled":
                shape.moveTo(tip)
                shape.lineTo(base + side)
                shape.lineTo(base - side)
                shape.closeSubpath()
                cut[i] = path.percentAtLength(head * 0.8 if i == 0 else length - head * 0.8)
            else:
                shape.moveTo(base + side)
                shape.lineTo(tip)
                shape.lineTo(base - side)
                pen = _stroker(width, Qt.PenCapStyle.RoundCap)
                shape = pen.createStroke(shape)
                cut[i] = path.percentAtLength(width * 0.3 if i == 0 else length - width * 0.3)
            heads.append(shape)
        if cut != [0.0, 1.0]:
            line = QPainterPath(path.pointAtPercent(cut[0]))
            steps = max(2, min(400, int(length / 4) + 2))
            for i in range(1, steps + 1):
                line.lineTo(path.pointAtPercent(cut[0] + (cut[1] - cut[0]) * i / steps))
    cap = Qt.PenCapStyle.RoundCap if "round" in ends else Qt.PenCapStyle.FlatCap
    pen = _stroker(width, cap)
    if p.get("dash", "solid") in _PATTERNS:
        pen.setDashPattern([float(v) for v in _PATTERNS[p["dash"]]])
    out = pen.createStroke(line)
    out.setFillRule(Qt.FillRule.WindingFill)
    for shape in heads:
        out.addPath(shape)
    return out


def _stroker(width: float, cap) -> QPainterPathStroker:
    pen = QPainterPathStroker()
    pen.setWidth(width)
    pen.setCapStyle(cap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin if cap == Qt.PenCapStyle.RoundCap else Qt.PenJoinStyle.MiterJoin)
    return pen


__all__ = ["DASHES", "ENDS", "LINES", "SHAPES", "drawn_path", "is_line", "shape_path", "special_line", "stroked"]
