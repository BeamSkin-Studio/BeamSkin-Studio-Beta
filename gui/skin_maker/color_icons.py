from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap

from core.skin_maker.tiles import image_of, pixels_of
from gui.skin_maker.kit import COLORS, icon

_PALE, _BLUE, _DEEP, _GREY, _SOFT = "#c8e6ff", "#4a86c5", "#2b5f97", "#7d7d7d", "#d2d2d2"
_RED, _ORANGE, _SAND, _GREEN, _VIOLET = "#e0532f", "#f2954a", "#efc88a", "#5fae8c", "#9a62bd"

_ARROW = "M4 2.500v14.500l4-3.600 2 .600h5.500z"


def _line(d: str, color: str, width: float = 1.6, more: str = "") -> str:
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round" {more}/>'


def _shape(d: str, color: str, edge: str = "", width: float = 1.2) -> str:
    return f'<path d="{d}" fill="{color}"' + (f' stroke="{edge}" stroke-width="{width}" stroke-linejoin="round"' if edge else "") + "/>"


def _sheet(sign: str = "") -> str:
    return _shape("M3 3h13v13H3z", "#36587c", _BLUE, 1.6) + sign


def _outlined(d: str, color: str) -> str:
    return _line(d, "#f4f4f4", 5) + _line(d, color, 2.4)


_CROSS = "M17.500 12v10M12.500 17h10M16 13.500l1.500-1.500 1.500 1.500M16 20.500l1.500 1.500 1.500-1.500M14 15.500L12.500 17l1.500 1.500M21 15.500l1.500 1.500-1.500 1.500"
_FOUR = _line(_CROSS, "#1d1d1d", 3) + _line(_CROSS, "#e6e6e6", 1.4)
_PLUS = _outlined("M18 13.500v8M14 17.500h8", _GREEN)

COLORED = {
    "select_rect": _shape("M4 4h16v16H4z", _PALE) + _line("M4 4h16v16H4z", "#8d8d8d", 1.6, 'stroke-dasharray="1.6 2.6"'),
    "select_ellipse": '<circle cx="12" cy="12" r="8" fill="%s" stroke="#a6a6a6" stroke-width="1.4"/>' % _PALE,
    "lasso": _shape("M13 3.500c5 0 8 2.200 8 5.500s-3.500 6.500-8.500 6.500S5 13.500 5 10.500 8 3.500 13 3.500z", _PALE, "#a6a6a6", 1.4)
             + _line("M7.500 14.500c-2.500-1.500-4.500.5-3 2s3.500.2 3.300-1.300M4.700 16.700c.6 1.500-.2 3-1.700 4.300", _BLUE, 1.8),
    "polygon": _shape("M5 14L8 4l12 3-3 11-6-4z", _PALE, "#a6a6a6", 1.4) + _line("M5 14c-1.500 2-1.500 4 .500 6.500", _BLUE, 1.8),
    "move": _shape(_ARROW, _BLUE) + _FOUR,
    "move_selection": _shape(_ARROW, "#ffffff", _BLUE, 1.3) + _FOUR,
    "zoom": '<circle cx="10" cy="10" r="6.500" fill="#d9ecfb" fill-opacity=".35" stroke="%s" stroke-width="2.6"/>' % _BLUE
            + _line("M15.200 15.200L20.500 20.500", _BLUE, 3.6) + _line("M10 7.200v5.600M7.200 10h5.600", "#e6e6e6", 1.8),
    "wand": _line("M8 10.500L20 21", _GREY, 4.2) + _line("M5 8l3 2.600", "#f2f2f2", 4.2)
            + _shape("M13 1.500l1.200 2.700 2.900.3-2.200 1.900.7 2.900-2.600-1.500-2.500 1.500.6-2.900-2.200-1.900 2.900-.3zM19.500 6.500l.8 1.600 1.700.2-1.300 1.100.4 1.700-1.600-.9-1.500.9.4-1.700-1.300-1.100 1.700-.2z", "#f5c561"),
    "pan": _shape("M8 21c-1-2.500-4-4.500-4.700-6.800-.4-1.600 1.500-2.300 2.500-1L8 15.500V5.300c0-1.600 2.200-1.600 2.300 0v5.200l.3-7c.1-1.500 2.200-1.500 2.200 0l.2 7 .9-6.100c.2-1.500 2.200-1.200 2.100.3l-.4 6.600 1.300-4.100c.5-1.400 2.300-.8 2 .6-.8 4-.7 8-2.600 11.200l-.3 2z", "#dda95a"),
    "bucket": _shape("M12.500 5.500l8 7.500-8 8-8-7.500z", "#bdbdbd", "#8d8d8d") + _line("M14.500 11.500c-2-1.500-2-5 .300-9.500", "#e9e9e9", 1.8)
              + _shape("M9 8.500c-4-1.300-6.700.5-6.700 4v7c0 2 3 2 3 0v-6.500z", _BLUE),
    "brush": _line("M12.500 11.500L20.500 3", "#8d8d8d", 3.4) + _line("M11 13l1.800-1.800", "#efefef", 4.4)
             + _shape("M10.800 11.800l2 2c.2 3.500-3.500 7.200-10.300 6.700 2.300-1 2.200-2.500 2.700-4.500.7-2.700 3-4.300 5.600-4.200z", _BLUE),
    "eraser": _shape("M14.500 3l6.500 6.500-7 7L7.500 10z", "#f5f5f5") + _shape("M7.500 10l6.500 6.500-4 4H8L2.800 15z", "#d08fd6", _VIOLET),
    "pencil": _shape("M16.500 4.500l3 3L9 18l-3-3z", _SAND) + _shape("M16.500 4.500l1.300-1.300c1.700-1.500 4.500 1.200 3 3l-1.300 1.300z", _RED)
              + _shape("M6 15l3 3-6 3z", "#d9d2c7") + _shape("M4.200 18.300l1.500 1.500L3 21z", "#5d5d5d"),
    "picker": _line("M12 12L4.500 19.500 3 21", "#8d8d8d", 3.2) + _shape("M11 7.500l5.500 5.500 1.400-1.400-1-1c4.700-.6 6-5 3.700-7.200s-6.600-1-7.200 3.700l-1-1z", _BLUE),
    "clone": '<circle cx="12" cy="5" r="3.300" fill="#8d8d8d"/>' + _shape("M10.700 8h2.600l.7 4.500h-4z", "#c4c4c4")
             + _shape("M4 12h16c1 0 1.500.7 1.500 1.600V17h-19v-3.400C2.500 12.700 3 12 4 12z", _ORANGE) + _line("M3.500 14.800h17", "#fbd3ac", 1)
             + _shape("M3 18.700h18v2H3z", "#8d8d8d"),
    "recolor": '<circle cx="15.500" cy="8" r="5.700" fill="%s"/><circle cx="8" cy="16" r="5.700" fill="%s"/>' % (_RED, _BLUE)
               + _outlined("M16.500 8L9.500 15M9.500 10v5h5", _GREEN),
    "text": _shape("M4 3h16v5h-1.500c-.3-2-1.200-2.800-3-2.800h-1.800v13c0 1 .5 1.500 2.300 1.500V21H8v-1.300c1.800 0 2.300-.5 2.300-1.500v-13H8.500c-1.800 0-2.700.8-3 2.800H4z", "#8a8a8a"),
    "pen": _line("M4 4.500L8 20M13.500 6.500c4-6.500 9.500-1.500 5 4s-5 9.500 1.500 8.500", _BLUE, 1.5)
           + "".join(f'<circle cx="{x}" cy="{y}" r="1.900" fill="#ffffff"/>' for x, y in ((4, 4.5), (8, 20), (13.5, 6.5), (20, 19))),
    "shape": _shape("M2.500 4h11v11h-11z", _BLUE, "#f2f2f2", 1.3) + _shape("M17.500 5l5 10h-10z", _GREEN, "#f2f2f2", 1.3)
             + '<circle cx="12" cy="16.500" r="5" fill="%s" stroke="#f2f2f2" stroke-width="1.300"/>' % _VIOLET,
    "crop": _line("M7 2v15h15", "#a9a9a9", 2.4) + _line("M2 7h15v15", _BLUE, 2.4),
    "smudge": _shape("M9 21c-2-2-4-4-4.500-6-.3-1.500 1.300-2 2.200-1l1.800 1.700V4.500c0-1.700 2.500-1.700 2.500 0V11c2.500-.3 6.500.2 7 1.500.7 2-.3 5-1.500 8.500z", "#dda95a")
              + _line("M15 4.500c3-2 5 1 7-.5", _BLUE, 1.8),
    "blur_brush": _shape("M12 3c4 5 6 7.500 6 11a6 6 0 0 1-12 0c0-3.500 2-6 6-11z", _BLUE, "#8fb9e2", 1.2) + _line("M9 14.500c0 1.800 1 3 2.600 3.300", "#dcedfb", 1.5),
    "sharpen_brush": _shape("M12 3l7 17H5z", _SOFT, "#8d8d8d") + _shape("M12 3l7 17h-7z", "#9a9a9a"),
    "dodge": _line("M10.500 13.500L4 20", "#8d8d8d", 3.4) + '<circle cx="14.500" cy="9" r="5.800" fill="#f3f3f3" stroke="#9a9a9a" stroke-width="1.400"/>',
    "burn": _shape("M12 3c1 4 5 5 5 10a5 5 0 0 1-10 0c0-2 1-3 2-4 0 2 1 2.500 1.500 2.500C12 9 11 6 12 3z", _ORANGE, _RED),
    "sponge": _shape("M5 9c0-2 2-3 4-2.500C10 5 13 5 14 6.500c3-.5 5 1 5 3.500 1.500 2 .5 5-2 5.500-1 2-4 2.500-5.500 1-2.500 1-5-.5-5-3C4.500 12 4 10.500 5 9z", "#e8c45c", "#b58f2f")
              + _line("M9.500 10h.01M13.500 10.500h.01M11 13.500h.01M15.500 13h.01", "#94731f", 1.8),
    "heal": _shape("M5.500 13.500l8-8a3.500 3.500 0 0 1 5 5l-8 8a3.500 3.500 0 0 1-5-5z", _SAND, "#c3914b") + _shape("M9.500 9.500l5 5-0.500.500-5-5zM9.700 13l3.300-3.300 2 2-3.300 3.300z", "#f8e4c1"),
    "new": _shape("M4 2.500h9l5 5V21H4z", "#f2f2f2", "#9b9b9b") + _shape("M13 2.500l5 5h-5z", "#c5c5c5") + _PLUS,
    "open": _shape("M2 6h7l2 2.500h9V20H2z", "#c98f45") + _shape("M2 10.500h20L20.500 20H3z", _SAND) + _line("M14 4c3-1.500 5-.5 6 1.800M20.500 2.500V6H17", _GREEN, 1.6),
    "save": _shape("M3 3h15l3 3v15H3z", "#9a5fb8", "#c79bdb") + _shape("M7 3h9v6H7z", "#f2f2f2") + _shape("M6 12.500h12V21H6z", "#f2f2f2") + _line("M8.500 15.500h7M8.500 18.300h7", "#a9a9a9", 1.2),
    "cut": _line("M7 3l8.500 13M17 3L8.500 16", "#c9c9c9", 2) + '<circle cx="6.500" cy="18" r="2.800" fill="none" stroke="%s" stroke-width="2"/><circle cx="17.500" cy="18" r="2.800" fill="none" stroke="%s" stroke-width="2"/>' % (_BLUE, _BLUE),
    "copy": _shape("M3 3h10v13H3z", "#a9a9a9", "#7b7b7b") + _shape("M9 8h12v13H9z", "#f2f2f2", "#9b9b9b"),
    "paste": _shape("M3 4h14v17H3z", "#c98f45") + _shape("M7 2.500h6V6H7z", "#c9c9c9") + _shape("M10 9.500h11.500V22H10z", "#f2f2f2", "#9b9b9b") + _line("M12.500 13h6.500M12.500 16h6.500M12.500 19h4", _BLUE, 1.1),
    "deselect": _line("M3 3h13v13H3z", "#a9a9a9", 1.8, 'stroke-dasharray="2.200 2.800"') + _outlined("M15 15l6 6M21 15l-6 6", _RED),
    "undo": _line("M5 13c1-7 13-9 15 1 .4 2-.2 3.600-1 5M4 6.500V14h7.500", _BLUE, 2.6),
    "redo": _line("M19 13c-1-7-13-9-15 1-.4 2 .2 3.600 1 5M20 6.500V14h-7.500", _BLUE, 2.6),
    "grid": _line("M8 3v18M16 3v18M3 8h18M3 16h18", "#a9a9a9", 1.8),
    "rulers": _shape("M2 2h20v7H9v13H2z", _SAND, "#a9793a") + _line("M8 2.500v3M12 2.500v3.500M16 2.500v3M20 2.500v3.500M2.500 12h3.500M2.500 16h3M2.500 20h3.500", "#7d5727", 1.1),
    "toggle_template": _shape("M3 4h18v16H3z", "#36587c", _BLUE, 1.6) + _line("M3 10h7l3 10M10 10l5-6M13 14h8", "#e2f0fc", 1.2),
    "locate": '<circle cx="12" cy="12" r="6.500" fill="none" stroke="%s" stroke-width="2"/><circle cx="12" cy="12" r="2.200" fill="%s"/>' % (_BLUE, _RED) + _line("M12 2v3.500M12 18.500V22M2 12h3.500M18.500 12H22", "#d9d9d9", 1.6),
    "layer_new": _sheet(_PLUS), "layer_delete": _sheet(_outlined("M15 15l5.500 5.500M20.500 15L15 20.500", _RED)),
    "layer_duplicate": _shape("M2.500 2.500h13v13h-13z", "#36587c", _BLUE, 1.6) + _shape("M8 8h13v13H8z", "#4a749f", "#7fb0df", 1.6),
    "layer_merge": _shape("M4 2.500h16v7H4zM4 15h16v6.500H4z", "#36587c", _BLUE, 1.4) + _outlined("M12 6v11M8 13.500l4 4 4-4", _GREEN),
    "layer_up": _sheet(_outlined("M18 22v-8M14.500 17l3.500-3.500 3.500 3.500", _BLUE)), "layer_down": _sheet(_outlined("M18 13v8M14.500 18l3.500 3.500 3.500-3.500", _BLUE)),
    "layer_properties": _shape("M20.700 6.500a5.500 5.500 0 0 1-7.200 6L6.300 20.200a2.300 2.300 0 0 1-3.400-3.300l7.900-7.200a5.500 5.500 0 0 1 6.400-7L14 6l.5 3.300 3.300.6z", _BLUE, "#8fb9e2", 1),
    "tools": _line("M11 11L4.500 19.500", "#b98a4e", 4) + _shape("M7.500 6.500L13 2l8.500 6.500-3 3.500-3.500-1.500-2.500 2.700-3.500-3 1.500-2z", "#d2d2d2", "#8d8d8d"),
    "history": '<circle cx="12.500" cy="12.500" r="8.500" fill="#2c4a68" stroke="#e8e8e8" stroke-width="2"/>' + _line("M12.500 7.500v5.500h4.500", "#ffffff", 1.8) + _shape("M2 3.500l6 .500-4.500 5z", _BLUE),
    "layers": _shape("M8 2.500h13.500V16H8z", "#36587c", "#8fb9e2") + _shape("M5 5.500h13.500V19H5z", "#4a749f", "#a6cbee") + _shape("M2 8.500h13.500V22H2z", "#5d92c6", "#cfe5f8"),
    "view3d": _shape("M2.500 14.500l1.500-3.500 3-.7L9.500 6.500h6l3 3.800 3 .9v5H2.500z", _BLUE, "#cfe5f8") + _shape("M10.300 8h2.200v2.300H8.700zM13.500 8h1.500l1.700 2.300h-3.200z", "#dff0ff")
              + "".join(f'<circle cx="{x}" cy="16.500" r="2.300" fill="#3a3a3a" stroke="#d2d2d2" stroke-width="1.300"/>' for x in (7, 17)),
}
COLORED.update({
    "minus": '<rect x="2" y="2" width="20" height="20" fill="#ffffff" stroke="%s" stroke-width="2.4"/>' % _BLUE + _shape("M6 10.300h12v3.400H6z", "#1b1b1b"),
    "plus": '<rect x="2" y="2" width="20" height="20" fill="#ffffff" stroke="%s" stroke-width="2.4"/>' % _BLUE + _shape("M6 10.300h12v3.400H6zM10.300 6h3.400v12h-3.400z", "#1b1b1b"),
    "flood_near": _shape("M12 2a7 7 0 0 1 4.200 12.600c-.8.7-1.200 1.400-1.200 2.400H9c0-1-.4-1.700-1.200-2.400A7 7 0 0 1 12 2z", "#f4f4f4", "#c4c4c4", 1)
                  + _shape("M9 18h6v1.500H9zM9.500 20.200h5L13.500 22h-3z", "#9a9a9a"),
    "flood_all": '<circle cx="12" cy="12" r="9" fill="#36587c" stroke="#8fb9e2" stroke-width="1.500"/>'
                 + _line("M3 12h18M12 3c-6 5-6 13 0 18M12 3c6 5 6 13 0 18M4.500 7.500h15M4.500 16.500h15", "#cfe5f8", 1.1),
    "alpha_mixed": _shape("M2 3h7.500L10 21H8z", _RED) + _shape("M9.500 3h5l-.700 18H10.200z", _GREEN) + _shape("M14.500 3H22l-6 18h-2.200z", _BLUE),
    "alpha_apart": _shape("M3 3h6v18H3z", _RED) + _shape("M9 3h6v18H9z", _GREEN) + _shape("M15 3h6v18h-6z", _BLUE),
    "sample_layer": _shape("M3 3h18v18H3z", "#36587c", _BLUE, 1.8),
    "sample_image": _shape("M8 3h13v13H8z", "#36587c", _BLUE, 1.5) + _shape("M5 5.500h13v13H5z", "#36587c", _BLUE, 1.5) + _shape("M2.500 8.500h13v13h-13z", "#36587c", _BLUE, 1.5),
    "flask": _shape("M9 3h6v6l6 11c.4.800 0 1.500-1 1.500H4c-1 0-1.400-.7-1-1.500L9 9z", "#4b7fb0", "#a9c8e6", 1.2) + _shape("M9.600 9.500h4.800l1.800 3.300H7.800z", "#e6f1fb")
             + _line("M8 3h8", "#dcdcdc", 2) + '<circle cx="10" cy="17.500" r="1.500" fill="#7fc8a5"/><circle cx="14.500" cy="16" r="1.100" fill="#7fc8a5"/>',
    "edge_smooth": '<circle cx="12" cy="12" r="8.500" fill="%s" stroke="#eef7ff" stroke-width="1.600"/>' % _PALE,
    "edge_hard": _shape("M8 3h8v2h3v3h2v8h-2v3h-3v2H8v-2H5v-3H3V8h2V5h3z", _PALE, "#eef7ff", 1.2),
    "print": _shape("M6 2.500h12V9H6z", "#f2f2f2", "#9b9b9b") + _shape("M2.500 8.500h19v9h-19z", "#9aa4ad", "#6f7880") + _shape("M6 14h12v7.500H6z", "#f2f2f2", "#9b9b9b")
             + _line("M8 16.500h8M8 19h8", _BLUE, 1.2) + '<circle cx="18.500" cy="11" r="1.100" fill="%s"/>' % _GREEN,
    "settings": _line("M12 2.500v4M12 17.500v4M2.500 12h4M17.500 12h4M5.300 5.300l2.800 2.800M15.900 15.900l2.800 2.800M5.300 18.700l2.800-2.800M15.900 8.100l2.800-2.800", "#b9c3cc", 3.4)
                + '<circle cx="12" cy="12" r="5.200" fill="none" stroke="#b9c3cc" stroke-width="4"/><circle cx="12" cy="12" r="2.600" fill="none" stroke="%s" stroke-width="1.200"/>' % _BLUE,
    "help": '<circle cx="12" cy="12" r="9.500" fill="%s" stroke="#cfe5f8" stroke-width="1.500"/>' % _BLUE
            + _line("M8.800 9.200c0-4 6.600-4 6.500-.2 0 2.400-3.200 2.400-3.200 4.800", "#ffffff", 2.4) + _line("M12.100 17.600h.01", "#ffffff", 3),
    "documents": _shape("M4 5h16v9c0 3-5 5-8 7-3-2-8-4-8-7z", "#f5f5f5", "#9fb4c8", 1.2) + _shape("M7 9h10l-5 5.500z", "#36587c"),
    "unsaved": "".join('<circle cx="%.2f" cy="%.2f" r="4.300" fill="#f6d3a2"/>' % (12 + 6.8 * math.cos(math.radians(a)), 12 + 6.8 * math.sin(math.radians(a))) for a in range(0, 360, 45))
               + '<circle cx="12" cy="12" r="6.500" fill="#f2a24a"/>',
    "close_document": _shape("M1 1h22v22H1z", "#c75050") + _line("M7.500 7.500l9 9M16.500 7.500l-9 9", "#ffffff", 2.4),
})
COLORED["gradient"] = ('<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2f8ae0"/><stop offset="1" stop-color="#a84fd0"/>'
                       '</linearGradient></defs><rect x="3.500" y="3.500" width="17" height="17" fill="url(#g)" stroke="#f5f5f5" stroke-width="2"/>')
_wedge = []
for _i, _c in enumerate(("#e8453c", "#f0a030", "#e6dd3c", "#59b04d", "#3f8fe0", "#9a55c8")):
    _a, _b = math.radians(_i * 60 - 90), math.radians(_i * 60 - 30)
    _wedge.append(f'<path d="M12 12L{12 + 9 * math.cos(_a):.3f} {12 + 9 * math.sin(_a):.3f}A9 9 0 0 1 {12 + 9 * math.cos(_b):.3f} {12 + 9 * math.sin(_b):.3f}z" fill="{_c}"/>')
COLORED["color"] = "".join(_wedge) + '<circle cx="12" cy="12" r="9.500" fill="none" stroke="#f2f2f2" stroke-width="1.500"/>'
COLORED["palettes"] = _shape("M2 2h20v20H2z", "#f5f5f5") + "".join(
    f'<rect x="{4 + 5.4 * (i % 3):.1f}" y="{4 + 5.4 * (i // 3):.1f}" width="5" height="5" fill="{c}"/>' for i, c in enumerate(
        ("#d9443a", "#9a55c8", "#5b51b8", "#ef8a34", "#ffffff", "#3f8fe0", "#efc341", "#6fb04c", "#2f7f5e")))
_made: dict = {}


def color_pixmap(name: str, size: int = 24, ratio: float = 2.0) -> QPixmap:
    key = (name, size, ratio)
    if key not in _made:
        from PySide6.QtSvg import QSvgRenderer
        side = round(size * ratio)
        made = QPixmap(side, side)
        made.fill(Qt.GlobalColor.transparent)
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{COLORED[name]}</svg>'
        with QPainter(made) as painter:
            QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(0, 0, side, side))
        made.setDevicePixelRatio(ratio)
        _made[key] = made
    return _made[key]


def color_icon(name: str) -> QIcon:
    picture = color_pixmap(name)
    made = QIcon(picture)
    texels = pixels_of(picture.toImage())
    texels = np.repeat(texels[..., :3].mean(-1, keepdims=True), 4, 2) * 0.55
    texels[..., 3] = pixels_of(picture.toImage())[..., 3] * 0.55
    grey = QPixmap.fromImage(image_of(texels.astype(np.uint8)).copy())
    grey.setDevicePixelRatio(picture.devicePixelRatio())
    made.addPixmap(grey, QIcon.Mode.Disabled)
    return made


def look(profile, *names, on: bool = False) -> QIcon:
    if profile.windows:
        for name in names:
            if name in COLORED:
                return color_icon(name)
    return icon(names[-1], on=COLORS["icon_on"] if on else "")
