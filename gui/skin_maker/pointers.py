from __future__ import annotations

from functools import lru_cache
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen, QPixmap

_SIDE, _AT = 33, 16
_BLACK, _WHITE = QColor(0, 0, 0), QColor(255, 255, 255)
HAND, GRAB = "hand", "grab"

_SELECT = {"select_rect": "rect", "select_ellipse": "ellipse", "lasso": "", "polygon": ""}
_BRUSHES = {"brush": "", "eraser": "eraser", "recolor": "recolor", "clone": "stamp", "heal": "stamp", "smudge": "", "blur_brush": "",
            "sharpen_brush": "", "dodge": "", "burn": "", "sponge": ""}


def wanted(tool, keys: str = "", button: str = "") -> Optional[str]:
    name, held, mouse = tool.name, keys.split("+"), tool.mouse
    sign = "+plus" if mouse.add in held else "+minus" if mouse.subtract in held else ""
    if name == "pan":
        return GRAB if button else HAND
    if name in _SELECT:
        return "small" if tool.is_busy() else "cross" + (f"+{_SELECT[name]}" if _SELECT[name] else "") + sign
    if name in ("wand", "bucket"):
        over = tool.over_handle()
        return GRAB if over and tool.is_busy() else HAND if over else "bucket" if name == "bucket" else "wand" + (sign and sign + "_up")
    if name in ("gradient", "pen"):
        over = tool.over_handle()
        return GRAB if over and tool.held() else "small" if tool.held() else HAND if over else "cross"
    if name == "shape":
        return "small" if tool.is_busy() else "cross"
    if name in ("clone", "heal") and mouse.source in held and not tool.is_busy():
        return ("small" if button else "cross") + "+source"
    if name in _BRUSHES:
        return "cross" + (f"+{_BRUSHES[name]}" if _BRUSHES[name] else "")
    if name == "picker":
        return "picker" if tool.value("layer") else "picker+all"
    if name == "zoom":
        out = button == "right" or not button and "alt" in held
        return "zoom+out" if out else "zoom+in" if button else "zoom"
    return {"pencil": "pencil", "text": "text"}.get(name)


def pointer(name: str, ratio: float = 1.0) -> QCursor:
    if name in (HAND, GRAB):
        return QCursor(Qt.CursorShape.OpenHandCursor if name == HAND else Qt.CursorShape.ClosedHandCursor)
    return QCursor(picture(name, ratio), _AT, _AT)


@lru_cache(maxsize=128)
def picture(name: str, ratio: float = 1.0) -> QPixmap:
    made = QPixmap(round(_SIDE * ratio), round(_SIDE * ratio))
    made.setDevicePixelRatio(ratio)
    made.fill(Qt.GlobalColor.transparent)
    first, *signs = name.split("+")
    with QPainter(made) as p:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for part in (*signs, first):
            _PARTS[part](p)
    return made


def _lines(p: QPainter, path: QPainterPath, width: float = 1.0, fill: Optional[QColor] = None, cap=Qt.PenCapStyle.SquareCap) -> None:
    for color, wide in ((_WHITE, width + 2), (_BLACK, width)):
        p.setPen(QPen(color, wide, Qt.PenStyle.SolidLine, cap, Qt.PenJoinStyle.MiterJoin))
        p.setBrush(fill if fill is not None and color is _BLACK else Qt.BrushStyle.NoBrush)
        p.drawPath(path)


def _path(*lines) -> QPainterPath:
    path = QPainterPath()
    for line in lines:
        path.moveTo(line[0][0] + 0.5, line[0][1] + 0.5)
        for x, y in line[1:]:
            path.lineTo(x + 0.5, y + 0.5)
    return path


def _cross(p: QPainter, arm: int, near: int = 2) -> None:
    c = _AT
    path = _path(((c - arm, c), (c - near, c)), ((c + near, c), (c + arm, c)), ((c, c - arm), (c, c - near)), ((c, c + near), (c, c + arm)))
    _lines(p, path)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
    p.fillRect(QRectF(c, c, 1, 1), QColor(128, 128, 128, 1))
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)


def _dashes(p: QPainter, spots) -> None:
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    for i, (x, y) in enumerate(spots):
        p.fillRect(x, y, 1, 1, _WHITE if i % 4 > 1 else _BLACK)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)


def _rect(p: QPainter) -> None:
    x, y, w, h = 21, 5, 9, 7
    _dashes(p, [*((x + i, y) for i in range(w)), *((x + w, y + i) for i in range(h)), *((x + w - i, y + h) for i in range(w)),
                *((x, y + h - i) for i in range(h))])


def _ellipse(p: QPainter) -> None:
    ring = [(2, 0), (3, 0), (4, 0), (5, 0), (6, 1), (7, 2), (7, 3), (7, 4), (7, 5), (6, 6), (5, 7), (4, 7), (3, 7), (2, 7), (1, 6), (0, 5),
            (0, 4), (0, 3), (0, 2), (1, 1)]
    _dashes(p, [(22 + x, 5 + y) for x, y in ring])


def _plus(p: QPainter, y: int = 23) -> None:
    _lines(p, _path(((20, y), (26, y)), ((23, y - 3), (23, y + 3))))


def _minus(p: QPainter, y: int = 23) -> None:
    _lines(p, _path(((20, y), (26, y))))


def _eraser(p: QPainter) -> None:
    body = _path(((21, 10), (26, 4), (31, 4), (26, 10), (21, 10)))
    _lines(p, body, fill=_WHITE)
    p.fillPath(_path(((21, 10), (23, 8), (28, 8), (26, 10), (21, 10))), _BLACK)


def _stamp(p: QPainter) -> None:
    shape = QPainterPath()
    shape.addEllipse(QRectF(23.5, 3.5, 5, 4))
    shape.addRect(QRectF(25.5, 6.5, 1, 3))
    shape.addRect(QRectF(21.5, 9.5, 9, 2))
    _lines(p, shape.simplified(), fill=_BLACK)


def _source(p: QPainter) -> None:
    ring = QPainterPath()
    ring.addEllipse(QPointF(26.5, 7.5), 4, 4)
    _lines(p, ring, 1.2, _WHITE)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(_BLACK)
    p.drawEllipse(QPointF(26.5, 7.5), 1.6, 1.6)


def _recolor(p: QPainter) -> None:
    for box, fill in ((QRectF(25.5, 4.5, 6, 6), _BLACK), (QRectF(21.5, 7.5, 6, 6), _WHITE)):
        spot = QPainterPath()
        spot.addEllipse(box)
        _lines(p, spot, fill=fill)


def _wand(p: QPainter) -> None:
    stick = QPainterPath(QPointF(19.5, 19.5))
    stick.lineTo(27.5, 27.5)
    _lines(p, stick, 1.6, cap=Qt.PenCapStyle.RoundCap)
    _cross(p, 6)


def _bucket(p: QPainter) -> None:
    pail = _path(((6, 3), (13, 10), (7, 15), (1, 9), (6, 3)))
    handle = QPainterPath(QPointF(6.5, 9))
    handle.cubicTo(4, 1, 9, -1, 10, 7)
    _lines(p, handle)
    _lines(p, pail, fill=_WHITE)
    drop = QPainterPath(QPointF(13.5, 10.5))
    drop.cubicTo(17, 9, 17, 11, 16.5, 13)
    _lines(p, drop, 1.4)
    _cross(p, 5)


def _pencil(p: QPainter) -> None:
    body = _path(((16, 16), (17, 12), (26, 3), (29, 6), (20, 15), (16, 16)))
    _lines(p, body, fill=QColor("#f2c14e"))
    p.fillPath(_path(((16, 16), (17, 13), (19, 15), (16, 16))), _BLACK)
    p.setPen(QPen(_BLACK, 1))
    p.drawLine(QPointF(24.5, 5.5), QPointF(27.5, 8.5))
    p.fillPath(_path(((25, 5), (26, 4), (28, 6), (27, 7), (25, 5))), QColor("#7aa7d9"))


def _picker(p: QPainter) -> None:
    glass = _path(((16, 16), (17, 13), (23, 7), (25, 9), (19, 15), (16, 16)))
    _lines(p, glass, fill=_WHITE)
    bulb = QPainterPath()
    bulb.addEllipse(QPointF(27, 6), 2.6, 2.6)
    _lines(p, bulb, fill=_BLACK)
    _lines(p, _path(((22, 5), (27, 10))), 1.6)


def _all(p: QPainter) -> None:
    for y in (27, 24, 21):
        _lines(p, _path(((25, y - 2), (30, y), (25, y + 2), (20, y), (25, y - 2))), fill=_WHITE)


def _zoom(p: QPainter) -> None:
    handle = QPainterPath(QPointF(21.5, 21.5))
    handle.lineTo(28, 28)
    _lines(p, handle, 2.6, cap=Qt.PenCapStyle.RoundCap)
    glass = QPainterPath()
    glass.addEllipse(QPointF(16.5, 16.5), 6.5, 6.5)
    _lines(p, glass, 1.2)


def _in(p: QPainter) -> None:
    _lines(p, _path(((13, 16), (19, 16)), ((16, 13), (16, 19))))


def _out(p: QPainter) -> None:
    _lines(p, _path(((13, 16), (19, 16))))


def _text(p: QPainter) -> None:
    c = _AT
    _lines(p, _path(((c, c - 7), (c, c + 7)), ((c - 3, c - 8), (c - 1, c - 8), (c, c - 7), (c + 1, c - 8), (c + 3, c - 8)),
                    ((c - 3, c + 8), (c - 1, c + 8), (c, c + 7), (c + 1, c + 8), (c + 3, c + 8))))


_PARTS = {
    "cross": lambda p: _cross(p, 7), "small": lambda p: _cross(p, 4), "rect": _rect, "ellipse": _ellipse, "plus": _plus,
    "minus": _minus, "plus_up": lambda p: _plus(p, 9), "minus_up": lambda p: _minus(p, 9), "eraser": _eraser, "stamp": _stamp, "source": _source, "recolor": _recolor, "wand": _wand, "bucket": _bucket,
    "pencil": _pencil, "picker": _picker, "all": _all, "zoom": _zoom, "in": _in, "out": _out, "text": _text}
