from __future__ import annotations

import functools
import hashlib
import json
import os
import re
import threading
from typing import Callable, Optional

from PySide6.QtCore import QByteArray, QObject, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QSlider, QStyle

from core.skin_maker.filters import Given
from gui import theme

COLORS: dict = {}


def use_colors(own: dict = {}, look: str = "") -> None:
    dark = QColor(theme.COLORS["app_bg"]).lightness() < 128
    COLORS.clear()
    COLORS.update(theme.COLORS)
    COLORS.update({key: value for key, value in own.items() if dark or key.startswith("accent")})
    for key, usual in (("bar_empty", "card_bg"), ("bar_text", "text"), ("title_bg", "topbar_bg"), ("chosen", "card_hover"), ("field_edge", "border"),
                       ("bar_line", "border"), ("icon_on", "accent"), ("menu_over", "card_hover")):
        COLORS.setdefault(key, COLORS[usual])
    COLORS["look"] = look


def look_of() -> str:
    return COLORS.get("look", "")


use_colors()


def text_key(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    if len(slug) > 48:
        slug = f"{slug[:41].rstrip('_')}_{hashlib.md5(text.encode()).hexdigest()[:6]}"
    return slug


def L(text: str, **values) -> str:
    if isinstance(text, Given):
        return str(text)
    if text.endswith("..."):
        return L(text[:-3], **values) + "..."
    try:
        from core.localization import t
        key = f"skin_maker.{text_key(text)}"
        found = t(key, **values)
        if found not in (key, f"[{key}]"):
            return found
    except Exception as e:
        print(f"[WARNING] skin_maker: {type(e).__name__}: {e}")
    return text.format(**values) if values else text


_SMALL = {"a", "and", "by", "for", "from", "in", "into", "is", "of", "on", "or", "the", "to", "via", "with"}


def titled(text: str) -> str:
    if not look_of() or isinstance(text, Given):
        return text
    from core.localization import get_current_language
    if not get_current_language().startswith("en"):
        return text
    words = text.split(" ")
    for i, word in enumerate(words):
        if word[:1].islower() and (word not in _SMALL or i in (0, len(words) - 1)):
            words[i] = word[0].upper() + word[1:]
        elif word[:1] == "(" and word[1:2].islower():
            words[i] = "(" + word[1].upper() + word[2:]
    return " ".join(words)


class Cancelled(Exception):
    pass


def _caught(fn: Callable) -> Callable:
    @functools.wraps(fn)
    def run(*args, **named):
        try:
            return fn(*args, **named)
        except BaseException:
            raise
    return run


def sound(cls):
    qt = [base for base in cls.__mro__ if base.__module__.startswith("PySide6")]
    for name, fn in list(vars(cls).items()):
        if callable(fn) and name != "__init__" and hasattr(fn, "__code__") and any(name in vars(base) for base in qt):
            setattr(cls, name, _caught(fn))
    return cls


_ICONS = {
    "move": "M12 3v18M3 12h18M12 3l-3 3M12 3l3 3M12 21l-3-3M12 21l3-3M3 12l3-3M3 12l3 3M21 12l-3-3M21 12l-3 3",
    "select_rect": "M4 8V5h3M10 5h4M17 5h3v3M20 11v2M20 16v3h-3M14 19h-4M7 19H4v-3M4 13v-2",
    "select_ellipse": "M12 4a8 8 0 0 1 4 1M19 8a8 8 0 0 1 1 4M19 16a8 8 0 0 1-3 3M12 20a8 8 0 0 1-4-1M5 16a8 8 0 0 1-1-4"
                      "M5 8a8 8 0 0 1 3-3",
    "lasso": "M8 16c-3-1-5-3-5-6 0-4 4-6 9-6s9 2 9 6-4 6-9 6c-2 0-4-1-5-2-1 0-2 1-1 2s2 3 0 5",
    "polygon": "M4 9l7-5 9 6-3 9-8-3zM4 9l5 7",
    "wand": "M4 20L14 10M17 3v4M15 5h4M20 11v3M18.500 12.500h3M9 4v3M7.500 5.500h3",
    "picker": "M5 19l1-4 8-8 3 3-8 8zM13 6l1.500-1.500a2.400 2.400 0 0 1 4.500 1 2.400 2.400 0 0 1-1 2.500L16.500 10M4 21l1-2",
    "brush": "M20 4c-5 2-8 5-10 9l2 2c4-2 7-5 8-11zM9 14c-3 0-3 3-5 5 3 1 7 0 7-3",
    "pencil": "M4 20l1-5L16 4l4 4L9 19zM13 7l4 4",
    "clone": "M9 12V9.500a4 4 0 1 1 6 0V12M5 12h14v4H5zM4 20h16",
    "eraser": "M8 20l-5-5L13 5l7 7-8 8zM8 10l7 7M8 20h12",
    "gradient": "M3 6h18v12H3zF:M3 6h7v12H3z",
    "bucket": "M10 4l9 9-7 7-8-8 8-8M4 12h14M20 16c1 2 1.500 3 0 4-1.500-1-1-2 0-4",
    "smudge": "M8 13V5.500a1.500 1.500 0 0 1 3 0V11l5 1c2 .5 2 2 2 3l-1 6H9l-4-6c-1-1.500 1-3 2-2z",
    "text": "M5 7V5h14v2M12 5v14M9 19h6",
    "shape": "M3 3h11v11H3zM21 15.500a5.500 5.500 0 1 1-11 0 5.500 5.500 0 0 1 11 0z",
    "pan": "M7 13V7.500a1.300 1.300 0 0 1 2.600 0V11 5.300a1.300 1.300 0 0 1 2.600 0V11 5.800a1.300 1.300 0 0 1 2.600 0V11 7.800"
           "a1.300 1.300 0 0 1 2.600 0V15c0 4-2 6-5 6-4 0-5-2-7.500-6.500-.7-1.500 1-2.500 2.100-1.500z",
    "zoom": "M10.500 4a6.500 6.500 0 1 0 0 13 6.500 6.500 0 0 0 0-13zM15.500 15.500L21 21M7.500 10.500h6M10.500 7.500v6",
    "eye": "M2 12c3-5 6-7 10-7s7 2 10 7c-3 5-6 7-10 7s-7-2-10-7zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
    "eye_off": "M4 14c2 3 5 5 8 5s6-2 8-5",
    "lock_alpha": "M4 4h16v16H4zF:M4 4h5.300v5.300H4zM14.700 4H20v5.300h-5.300zM9.300 9.300h5.400v5.400H9.300zM4 14.700h5.300V20H4zM14.700 14.700H20V20h-5.300z",
    "lock": "M6 11h12v9H6zM8.500 11V8a3.500 3.500 0 0 1 7 0v3",
    "print": "M7 8V3h10v5M6 17H3V8h18v9h-3M7 13h10v8H7z",
    "add": "M12 5v14M5 12h14", "plus": "M4 4h16v16H4zM12 8v8M8 12h8", "minus": "M4 4h16v16H4zM8 12h8", "check": "M4 12.500l5.500 5.500L20 6.500",
    "arrow_down": "M5 8.500l7 7 7-7", "up_small": "M5 15.500l7-7 7 7", "chevrons": "M6 5l6 6 6-6M6 13l6 6 6-6",
    "folder": "M3 6h6l2 2h10v11H3z",
    "duplicate": "M8 8h12v12H8zM16 8V4H4v12h4",
    "merge": "M12 3v10M8 9l4 4 4-4M4 17h16M4 21h16",
    "delete": "M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13",
    "undo": "M9 5L4 10l5 5M4 10h10a6 6 0 0 1 0 12h-2",
    "redo": "M15 5l5 5-5 5M20 10H10a6 6 0 0 0 0 12h2",
    "flip_h": "M12 3v18M9 7L3 18h6zM15 7l6 11h-6z",
    "flip_v": "M3 12h18M7 9l11-6v6zM7 15l11 6v-6z",
    "turn": "M19 12a7 7 0 1 1-2-5M17 3v4h-4",
    "swap": "M7 8h10a3 3 0 0 1 3 3v6M7 8l3-3M7 8l3 3M20 17l-3-3M20 17l3-3",
    "export": "M12 15V4M8 8l4-4 4 4M4 14v6h16v-6",
    "save": "M4 4h13l3 3v13H4zM8 4v5h7V4M7 20v-7h10v7",
    "open": "M3 19V6h6l2 2h8v3M3 19l3-8h16l-3 8z",
    "new": "M6 3h8l4 4v14H6zM14 3v4h4M12 11v6M9 14h6",
    "mirror": "M12 3v18M9 8H4v8h5M15 8h5v8h-5",
    "template": "M3 5h18v14H3zM3 12h6l3-7M9 12l3 7M15 5v14M15 12h6",
    "locate": "M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10zM12 2v5M12 17v5M2 12h5M17 12h5",
    "car": "M3 16v-4l3-1 3-4h7l3 4 2 1v4zM7 14a2 2 0 1 0 0 4 2 2 0 0 0 0-4zM17 14a2 2 0 1 0 0 4 2 2 0 0 0 0-4z",
    "live": "M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM6.500 17.500a8 8 0 0 1 0-11M17.500 6.500a8 8 0 0 1 0 11",
    "more": "M5 12h.01M12 12h.01M19 12h.01",
    "close": "M6 6l12 12M18 6L6 18",
    "float": "M8 8h11v11H8zM5 15V5h10",
    "cut": "M7 15a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM17 15a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM8.500 15.500L17 3M15.500 15.500L7 3",
    "paste": "M9 5H5v16h14V5h-4M9 3h6v4H9zM9 12h6M9 16h6",
    "deselect": "M4 8V5h3M17 5h3v3M20 16v3h-3M7 19H4v-3M9 9l6 6M15 9l-6 6",
    "up": "M12 20V5M6 11l6-6 6 6",
    "down": "M12 4v15M6 13l6 6 6-6",
    "rename": "M14.500 6.500a4 4 0 0 1 5-3l-2.500 2.500 1 2 2 1 2-2.500a4 4 0 0 1-5.500 4.500L8 20a2.500 2.500 0 0 1-4-4l9-8.500z",
    "tools": "M13 6l5 5M11 8l5-5 5 5-5 5zM12 9L3 18l3 3 9-9",
    "layers": "M12 3l9 5-9 5-9-5zM3 12l9 5 9-5M3 16l9 5 9-5",
    "history": "M4 12a8 8 0 1 0 3-6.200M4 4v5h5M12 8v5l3 2",
    "zoom_out": "M10.500 4a6.500 6.500 0 1 0 0 13 6.500 6.500 0 0 0 0-13zM15.500 15.500L21 21M7.500 10.500h6",
    "fit": "M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5M9 9h6v6H9z",
    "vector": "M5 19C5 9 9 5 19 5M3 17h4v4H3zM17 3h4v4h-4z",
    "palette": "M12 3a9 9 0 1 0 0 18c2 0 2-1.500 1.500-2.500S13.500 16 15 16h2.500c2 0 3.500-2 3.500-4a9 9 0 0 0-9-9zM8 10h.01M12 7h.01M16 10h.01",
    "plugin": "M9 4a2 2 0 0 1 4 0v2h5v5h-2a2 2 0 0 0 0 4h2v5h-5v-2a2 2 0 0 0-4 0v2H4v-5h2a2 2 0 0 0 0-4H4V6h5z",
    "dice": "M5 5h14v14H5zM9 9h.01M15 9h.01M12 12h.01M9 15h.01M15 15h.01",
    "group_open": "M5 9l7 7 7-7", "group_closed": "M9 5l7 7-7 7",
    "crop": "M7 2v15h15M2 7h15v15",
    "quick_mask": "M3 5h18v14H3zM12 8.500a3.500 3.500 0 1 0 0 7 3.500 3.500 0 0 0 0-7z",
    "mask": "M3 5h18v14H3zF:M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z",
    "style": "M11 5c-2.500-1-4 0-4 2.500V20M4 11h6M13 11l7 8M20 11l-7 8",
    "properties": "M4 7h9M17 7h3M4 12h3M11 12h9M4 17h7M15 17h5M15 5v4M9 10v4M13 15v4",
    "adjust": "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zF:M12 4a8 8 0 0 1 0 16z",
    "clip": "M16 5h-5v13M7.500 14.500L11 18l3.500-3.500",
    "recolor": "M14 3c-4 2-6 4-7.500 7l2 2c3-1.500 5-4 5.500-9zM6 12c-2.500 0-2 2.500-4 4 2.500.8 5.500 0 5.500-2.500M13 14h8v7h-8zF:M13 14h4v7h-4z",
    "blur_brush": "M12 3c4 5 6 7.500 6 11a6 6 0 0 1-12 0c0-3.500 2-6 6-11z",
    "sharpen_brush": "M12 3l7 17H5z",
    "dodge": "M14.500 4a5.500 5.500 0 1 0 0 11 5.500 5.500 0 0 0 0-11zM10.500 13.500L4 20",
    "burn": "M12 3c1 4 5 5 5 10a5 5 0 0 1-10 0c0-2 1-3 2-4 0 2 1 2.500 1.500 2.500C12 9 11 6 12 3z",
    "sponge": "M5 9c0-2 2-3 4-2.500C10 5 13 5 14 6.500c3-.5 5 1 5 3.500 1.500 2 .5 5-2 5.500-1 2-4 2.500-5.500 1-2.500 1-5-.5-5-3C4.500 12 4 10.500 5 9z"
              "M9.500 10h.01M13.500 10.500h.01M11 13.500h.01M15.500 13h.01",
    "heal": "M5.500 13.500l8-8a3.500 3.500 0 0 1 5 5l-8 8a3.500 3.500 0 0 1-5-5zM9.500 9.500l5 5M11 13h.01M13 11h.01",
    "pen": "M12 3l5 9-3 7h-4l-3-7zM12 3v9M12 12a1.500 1.500 0 1 0 0 3 1.500 1.500 0 0 0 0-3zM9 21.500h6",
    "move_selection": "M4 8V5h3M10 5h4M17 5h3v3M11 19h-1M7 19H4v-3M4 13v-2M13 12l8 3.500-3.500 1.500L16 20.500z",
    "select_color": "M4 8V5h3M10 5h4M17 5h3v3M4 11v2M4 16v3h3F:M12 12h9v8h-9z",
    "flyout": "M5 7.500h14M5 12h14M5 16.500h14",
    "tab_menu": "M4 4h16v16H4zF:M14.500 8v8l-6-4z",
    "close_box": "M4 4h16v16H4zM8.500 8.500l7 7M15.500 8.500l-7 7",
    "columns": "M5 6l6 6-6 6M12 6l6 6-6 6", "column": "M12 6l-6 6 6 6M19 6l-6 6 6 6",
    "reset": "M7 9a7 7 0 1 1-1 6M7 4v5h5",
    "sel_new": "M5 5h14v14H5zF:M5 5h14v14H5z",
    "sel_add": "M4 4h10v6h6v10H10v-6H4zF:M4 4h10v6h6v10H10v-6H4z",
    "sel_subtract": "M10 14H4V4h10v6M10 10h10v10H10zF:M4 4h10v6h-4v4H4z",
    "sel_intersect": "M4 4h10v10H4zM10 10h10v10H10zF:M10 10h4v4h-4z",
    "grid": "M4 4h16v16H4zM4 9.300h16M4 14.600h16M9.300 4v16M14.600 4v16",
    "rulers": "M3 3h18v6H9v12H3zM11 3v3M15 3v3M19 3v3M3 11h3M3 15h3M3 19h3",
    "spot_heal": "M9 13.500l6-6a3 3 0 0 1 4.500 4.500l-6 6A3 3 0 0 1 9 13.500zM12 11l4 4M3 8a6 6 0 0 1 6-5M3 12.500v.01M4 16.500v.01M12.500 3v.01",
    "airbrush": "M9 10h7v11H9zM10.500 10V7h4v3M7 5h.01M4 3.500h.01M4 6.500h.01M10.500 5h4M9 14h7",
    "pattern_stamp": "M9 9V7.500a3.500 3.500 0 1 1 6 0V9M5 9h14v4H5zM5 17h3v3H5zM12 17h3v3h-3zF:M8.500 17h3v3h-3zM15.500 17h3v3h-3z",
    "history_brush": "M20 4c-5 2-8 5-10 9l2 2c4-2 7-5 8-11zM9 14c-3 0-3 3-5 5 3 1 7 0 7-3M4 9a5 5 0 0 1 7-5M4 5v4h4",
    "magic_eraser": "M9 20l-4-4L13 8l6 6-6 6zM9 12l6 6M9 20h10M18 3v4M16 5h4M7 4v3M5.500 5.500h3",
    "quick_select": "M20 4c-4 1.500-6.500 4-8 7.500l2 2c3.500-1.500 5.500-4.500 6-9.500zM11 12.500c-2.500 0-2.500 2.500-4 4 2.500.8 5.500 0 5.500-2.500M3 9a5 5 0 0 1 5-5M3 13v1M12 20h2",
    "magnetic_lasso": "M6 12V8a6 6 0 0 1 12 0v4M6 12h4V8a2 2 0 0 1 4 0v4h4M6 9.500h4M14 9.500h4M4 20c4-3 10-3 16 0",
    "scissors": "M6 14a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM18 14a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM7.500 14.500L16 3M16.500 14.500L8 3",
    "measure": "M3 15L15 3l6 6L9 21zM7 11l2.500 2.500M10 8l2.500 2.500M13 5l2.500 2.500",
    "ink": "M12 3l5 8-2 8H9l-2-8zM12 3v9M9 21.500h6",
    "path_select": "M8 3l9 9-4.500.5L15 18l-2.500 1-2.300-5.500L7 17zF:M8 3l9 9-4.500.5L15 18l-2.500 1-2.300-5.500L7 17z",
    "direct_select": "M8 3l9 9-4.500.5L15 18l-2.500 1-2.300-5.500L7 17z",
    "shape_rect": "M4 6h16v12H4z", "shape_ellipse": "M12 5c5 0 8.500 3 8.500 7s-3.500 7-8.500 7-8.500-3-8.500-7 3.500-7 8.500-7z",
    "shape_triangle": "M12 4l9 16H3z", "shape_polygon": "M8 4h8l5 8-5 8H8l-5-8z", "shape_line": "M4 20L20 4",
    "shape_custom": "M12 20c-9-6-9-10-9-12 0-5 7-6 9-1 2-5 9-4 9 1 0 2 0 6-9 12z",
    "align_left": "M4 3v18M8 6h12v4H8zM8 14h7v4H8z", "align_center": "M12 3v3M12 10v4M12 18v3M5 6h14v4H5zM8 14h8v4H8z",
    "align_right": "M20 3v18M4 6h12v4H4zM9 14h7v4H9z", "align_top": "M3 4h18M6 8h4v12H6zM14 8h4v7h-4z",
    "align_middle": "M3 12h3M10 12h4M18 12h3M6 5h4v14H6zM14 8h4v8h-4z", "align_bottom": "M3 20h18M6 4h4v12H6zM14 9h4v7h-4z",
    "spread_across": "M4 4v16M20 4v16M10 7h4v10h-4z", "spread_down": "M4 4h16M4 20h16M7 10h10v4H7z",
    "adj_brightness_contrast": "M12 7.500a4.500 4.500 0 1 0 0 9 4.500 4.500 0 0 0 0-9zM12 2v2.500M12 19.500V22M2 12h2.500M19.500 12H22M5 5l1.700 1.700M17.300 17.300L19 19M5 19l1.700-1.700M17.300 6.700L19 5F:M12 7.500a4.500 4.500 0 0 1 0 9z",
    "adj_levels": "M3 20h18M5 17v-3M8 17V9M11 17V5M14 17V8M17 17v-6M20 17v-2", "adj_curves": "M4 4h16v16H4zM4 20c7 0 9-16 16-16",
    "adj_exposure": "M4 4h16v16H4zM4 20L20 4M7 8.500h5M9.500 6v5M13 16h4.500", "adj_vibrance": "M4 5h16l-8 15z",
    "adj_hue_saturation": "M4 5h16v5H4zM4 14h16v5H4zF:M4 5h6v5H4zM10 14h6v5h-6z",
    "adj_color_balance": "M12 4v16M7 20h10M4 7h16M5 7l-3 7h6zM19 7l-3 7h6z", "adj_black_white": "M4 4h16v16H4zF:M20 4v16H4z",
    "adj_photo_filter": "M3 8h4l2-3h6l2 3h4v11H3zM12 10a3.500 3.500 0 1 0 0 7 3.500 3.500 0 0 0 0-7zF:M12 10a3.500 3.500 0 0 1 0 7z",
    "adj_channel_mixer": "M12 4a5 5 0 1 0 0 10 5 5 0 0 0 0-10zM8.500 10a5 5 0 1 0 0 10 5 5 0 0 0 0-10zM15.500 10a5 5 0 1 0 0 10 5 5 0 0 0 0-10z",
    "adj_color_lookup": "M4 4h16v16H4zM4 9.300h16M4 14.600h16M9.300 4v16M14.600 4v16F:M4 4h5.300v5.300H4zM9.300 9.300h5.300v5.300H9.300zM14.600 14.600H20V20h-5.400z",
    "adj_invert": "M4 4h16v16H4zM12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zF:M12 4h8v16h-8v-4a4 4 0 0 0 0-8z", "adj_posterize": "M4 20v-4h4v-4h4V8h4V4h4v16z",
    "adj_threshold": "M4 4h16v16H4zF:M4 20V12h5V8h6v4h5v8z", "adj_gradient_map": "M3 7h18v10H3zF:M3 7h6v10H3zM11 7h3v10h-3zM16.500 7h1.500v10h-1.500z",
    "adj_selective_color": "M4 4h16v16H4zM4 4l16 16M20 4L4 20F:M4 4l8 8-8 8z",
    "brushes": "M20 3c-4 1.500-6 4-7.500 7l1.500 1.500c3-1.500 5-4 6-8.500zM12 11c-2.500 0-2 2.500-4 4 2.500.8 5.500 0 5.500-2.500M3 20h18", "brush_settings": "M20 3c-4 1.500-6 4-7.500 7l1.500 1.500c3-1.500 5-4 6-8.500zM11.500 11c-2.500 0-2 2.500-4 4 2.500.8 5.500 0 5.500-2.500M13 18h8M13 21h8M16 16.500v3M19 19.500v3",
    "patterns": "M4 4h16v16H4zF:M4 4h4v4H4zM12 4h4v4h-4zM8 8h4v4H8zM16 8h4v4h-4zM4 12h4v4H4zM12 12h4v4h-4zM8 16h4v4H8zM16 16h4v4h-4z",
    "gradients": "M3 6h18v12H3zF:M3 6h7v12H3z", "styles": "M4 4h16v16H4zM9 15l6-6M8 8h8v8H8z", "fonts": "M4 19L9.500 5h1L16 19M6 14h8M20 11v8M20 15a2.500 2.500 0 1 0 0 .1",
    "channels": "M9 4a5 5 0 1 0 0 10A5 5 0 0 0 9 4zM15 4a5 5 0 1 0 0 10 5 5 0 0 0 0-10zM12 10a5 5 0 1 0 0 10 5 5 0 0 0 0-10z",
    "paths": "M5 19C5 9 9 5 19 5M3 17h4v4H3zM17 3h4v4h-4zM4 6h9M20 10v9", "adjustments": "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zF:M12 4a8 8 0 0 1 0 16z",
}
_made: dict = {}


def pixmap(name: str, color: str = "", size: int = 20, ratio: float = 2.0) -> QPixmap:
    color = QColor(color or COLORS["text"]).name()
    key = (name, color, size, ratio)
    if key not in _made:
        from PySide6.QtSvg import QSvgRenderer
        lines, _, filled = _ICONS[name].partition("F:")
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{lines}" fill="none" '
               f'stroke="{color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>'
               + (f'<path d="{filled}" fill="{color}"/>' if filled else "") + "</svg>")
        side = round(size * ratio)
        made = QPixmap(side, side)
        made.fill(Qt.GlobalColor.transparent)
        painter = QPainter(made)
        QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(0, 0, side, side))
        painter.end()
        made.setDevicePixelRatio(ratio)
        _made[key] = made
    return _made[key]


def chosen_frame(painter: QPainter, place: QRect, only_over: bool = False) -> None:
    accent, fill = QColor(COLORS["accent"]), QColor(COLORS["accent"])
    fill.setAlpha(64 if only_over else 128)
    painter.fillRect(place, fill)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QColor(8, 8, 8))
    painter.drawRect(place.adjusted(1, 1, -2, -2))
    painter.setPen(accent)
    painter.drawRect(place.adjusted(0, 0, -1, -1))


def icon(name: str, color: str = "", on: str = "") -> QIcon:
    made = QIcon(pixmap(name, color, 20))
    made.addPixmap(pixmap(name, COLORS["text_muted"], 20), QIcon.Mode.Disabled)
    if on:
        made.addPixmap(pixmap(name, on, 20), QIcon.Mode.Normal, QIcon.State.On)
    return made


def web_folder() -> str:
    from core.settings import get_bundle_path
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
    return here if os.path.isdir(here) else os.path.join(get_bundle_path(), "gui", "skin_maker", "web")


def shader_folder() -> str:
    from core.settings import get_bundle_path
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shaders")
    return here if os.path.isdir(here) else os.path.join(get_bundle_path(), "gui", "skin_maker", "shaders")


def _photoshop_style(c: dict, web: str) -> str:
    return f"""
    QMainWindow::separator {{ background:{c['app_bg']}; width:3px; height:3px; }}
    QMainWindow > QTabBar::tab, QMainWindow > QTabBar::tab:selected {{ width:0; height:0; min-height:0; padding:0; margin:0; border:none; }}
    QMenuBar {{ background:transparent; border:none; padding:0; }}
    QMenuBar::item {{ padding:5px 8px; border-radius:0; }}
    QMenuBar::item:selected {{ background:{c['menu_over']}; color:#ffffff; }}
    QMenu {{ background:{c['frame_bg']}; border:1px solid {c['border']}; padding:5px 0; }}
    QMenu::item {{ padding:5px 26px 5px 26px; border-radius:0; }}
    QMenu::item:selected {{ background:{c['menu_over']}; color:#ffffff; }}
    QMenu::item:disabled {{ background:transparent; color:{c['text_muted']}; }}
    QMenu::separator {{ margin:5px 6px; }}
    QMenu::indicator {{ left:7px; }}
    QToolButton {{ border-radius:3px; }}
    QToolButton:checked {{ background:#6e6e6e; border-color:{c['accent']}; }}
    QToolBar#options_bar {{ border-top:1px solid {c['border']}; border-bottom:1px solid {c['border']}; padding:1px 6px; }}
    QToolBar#toolbox {{ padding:2px; border-right:1px solid {c['border']}; }}
    QFrame#strip {{ background:{c['app_bg']}; }}
    QTabBar::tab {{ background:{c['app_bg']}; color:#b4b4b4; padding:5px 10px; border:none; border-right:1px solid {c['border']}; }}
    QTabBar::tab:selected {{ background:{c['frame_bg']}; color:{c['text']}; border-top:none; }}
    QTabBar QToolButton {{ padding:1px; border-radius:2px; }}
    QPushButton {{ background:transparent; border:1px solid #9a9a9a; border-radius:12px; padding:3px 14px; }}
    QPushButton#accent {{ font-weight:600; padding:4px 16px; border-radius:12px; }}
    QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{ border:1px solid {c['field_edge']}; border-radius:3px; padding:1px 6px; }}
    QFrame#value_box {{ background:{c['card_bg']}; border:1px solid {c['field_edge']}; border-radius:3px; }}
    QFrame#value_box:hover {{ border-color:#8a8a8a; }}
    QFrame#value_box QSpinBox, QFrame#value_box QDoubleSpinBox {{ background:transparent; border:none; padding:0 2px; }}
    QFrame#value_box QToolButton {{ border:none; border-radius:0; padding:0; }}
    QCheckBox::indicator, QListWidget::indicator {{ width:13px; height:13px; border:1px solid #a0a0a0; border-radius:2px; background:transparent; }}
    QSlider::groove:horizontal {{ height:3px; background:#3a3a3a; border-radius:1px; }}
    QSlider::sub-page:horizontal {{ background:#e6e6e6; border-radius:1px; }}
    QSlider::handle:horizontal {{ width:10px; height:10px; margin:-4px 0; border-radius:5px; background:#ffffff; }}
    QListWidget::item {{ border-radius:0; }}
    QScrollBar:vertical {{ background:{c['app_bg']}; width:12px; }} QScrollBar:horizontal {{ background:{c['app_bg']}; height:12px; }}
    QScrollBar::handle {{ background:#6a6a6a; border-radius:0; margin:1px; }}
    QWidget#foot {{ background:{c['frame_bg']}; border-top:1px solid {c['border']}; }}
    QWidget#foot QComboBox {{ background:{c['card_bg']}; border:none; border-radius:0; padding:0 6px; }}
    QWidget#foot QComboBox::drop-down {{ width:0; }}
    QWidget#foot QComboBox::down-arrow {{ image:none; width:0; margin:0; }}
    QWidget#foot QComboBox QLineEdit {{ border:none; background:transparent; padding:0; min-height:18px; }}
    """


def _gimp_style(c: dict, web: str) -> str:
    return f"""
    QMainWindow::separator {{ background:{c['app_bg']}; width:6px; height:6px; }}
    QMainWindow > QTabBar::tab, QMainWindow > QTabBar::tab:selected {{ width:0; height:0; min-height:0; padding:0; margin:0; border:none; }}
    QMenuBar {{ background:transparent; border:none; padding:0; }}
    QMenuBar::item {{ padding:4px 9px; border-radius:0; }}
    QMenuBar::item:selected {{ background:{c['menu_over']}; }}
    QMenu {{ background:{c['frame_bg']}; border:1px solid {c['border']}; padding:2px; }}
    QMenu::item {{ padding:5px 24px 5px 26px; border-radius:0; }}
    QMenu::item:selected {{ background:{c['menu_over']}; }}
    QMenu::item:disabled {{ background:transparent; color:{c['text_muted']}; }}
    QMenu::separator {{ margin:3px 2px; background:#4b4b4b; }}
    QToolButton {{ border-radius:4px; }}
    QToolButton:hover {{ background:#1e1e1e; border-color:#282828; }}
    QToolButton:checked {{ background:#1e1e1e; border-color:#1a1a1a; }}
    QFrame#strip {{ background:{c['app_bg']}; }}
    QTabBar::tab {{ background:{c['app_bg']}; padding:3px 6px; border:1px solid {c['bar_line']}; margin-right:2px; min-height:28px; }}
    QTabBar::tab:selected {{ background:#1e1e1e; border:1px solid {c['bar_line']}; }}
    QTabBar QToolButton {{ padding:1px; }}
    QPushButton {{ background:{c['card_bg']}; border:1px solid {c['border']}; border-radius:5px; }}
    QPushButton#accent {{ background:{c['card_bg']}; color:{c['text']}; border:1px solid {c['border']}; font-weight:600; }}
    QPushButton#accent:hover {{ background:#646464; }}
    QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox {{ background:{c['bar_empty']}; border:1px solid {c['border']}; border-radius:5px; }}
    QComboBox {{ background:{c['card_bg']}; border:1px solid {c['border']}; border-radius:6px; }}
    QFrame#value_box {{ background:{c['card_bg']}; border:1px solid {c['border']}; border-radius:6px; }}
    QFrame#value_box QComboBox {{ background:transparent; border:none; padding:0 4px; }}
    QWidget#scale QSpinBox, QWidget#scale QDoubleSpinBox {{ background:transparent; border:none; padding:0; }}
    QCheckBox::indicator, QListWidget::indicator {{ width:14px; height:14px; border:1px solid {c['border']}; border-radius:3px; background:{c['bar_empty']}; }}
    QCheckBox::indicator:checked, QListWidget::indicator:checked {{ background:{c['bar_empty']}; border-color:{c['border']}; }}
    QSlider::groove:horizontal {{ background:#343434; }}
    QSlider::sub-page:horizontal {{ background:#8c8c8c; }}
    QListWidget, QTreeWidget {{ background:{c['bar_empty']}; border:1px solid {c['border']}; }}
    QListWidget::item {{ border-radius:0; }}
    QScrollBar:vertical {{ width:10px; }} QScrollBar:horizontal {{ height:10px; }}
    QScrollBar::handle {{ background:#8c8c8c; border-radius:4px; margin:1px; }}
    QWidget#foot {{ background:{c['frame_bg']}; }}
    QWidget#foot QComboBox {{ min-height:22px; }}
    QWidget#foot QComboBox QLineEdit {{ border:none; background:transparent; padding:0; min-height:18px; }}
    """


def window_style(windows: bool = False) -> str:
    c, web = COLORS, web_folder().replace("\\", "/")
    low = f"""
    QToolBar#options_bar {{ padding:0; border-bottom:1px solid {c['bar_line']}; }}
    QMenuBar {{ border:none; background:transparent; padding:0; }}
    QMenuBar::item {{ padding:4px 7px; border-radius:0; }}
    QToolButton#tool:checked {{ background:transparent; border-color:transparent; }}
    QToolButton#flat {{ padding:1px 3px; }}
    OptionsBar QComboBox {{ background:{c['card_bg']}; border:1px solid {c['field_edge']}; border-radius:0; padding:0 4px; }}
    OptionsBar QComboBox::drop-down {{ background:{c['field_edge']}; width:18px; }}
    OptionsBar QComboBox::down-arrow {{ image:url("{web}/arrow_dark.svg"); margin-right:0; }}
    OptionsBar QComboBox QLineEdit {{ border:none; border-radius:0; padding:0; min-height:18px; background:transparent; }}
    QWidget#beside QPushButton {{ padding:2px 10px; border-radius:0; }}
    QWidget#beside QComboBox {{ border-radius:0; min-height:18px; }}
    QWidget#beside QToolButton {{ padding:2px 4px; border-radius:0; }}
    """ if windows else {"photoshop": _photoshop_style, "gimp": _gimp_style}.get(look_of(), lambda _c, _w: "")(c, web)
    return f"""
    QMainWindow, QWidget#central {{ background:{c['app_bg']}; }}
    QWidget {{ color:{c['text']}; font-size:12px; }}
    QLabel, QSlider, QCheckBox, QWidget#bare, QWidget#beside, NumberField, OptionsBar {{ background:transparent; }}
    QMainWindow::separator {{ background:{c['app_bg']}; width:5px; height:5px; }}
    QMainWindow::separator:hover {{ background:{c['accent_dim']}; }}
    QDockWidget {{ color:{c['text_secondary']}; font-weight:600; titlebar-close-icon:none; }}
    QDockWidget::title {{ background:{c['topbar_bg']}; padding:6px 10px; border:1px solid {c['border']}; }}
    QFrame#panel_title {{ background:{c['title_bg']}; border:1px solid {c['border']}; min-height:22px; }}
    QFrame#panel_title QLabel {{ color:{c['text_secondary']}; font-weight:600; }}
    QFrame#window_title {{ background:{c['title_bg']}; border:none; }}
    QFrame#window_title QLabel {{ color:{c['text']}; }}
    QFrame#window_title QToolButton {{ background:#c75050; border:none; border-radius:0; padding:0; }}
    QFrame#window_title QToolButton:hover {{ background:#e04343; }}
    QDockWidget > QWidget {{ background:{c['frame_bg']}; }}
    QTabBar {{ background:transparent; }}
    QTabBar::tab {{ background:{c['frame_bg']}; color:{c['text_secondary']}; padding:6px 14px; border:1px solid {c['border']}; }}
    QTabBar::tab:selected {{ background:{c['card_bg']}; color:{c['text']}; border-top:2px solid {c['accent']}; }}
    QTabBar::tab:hover {{ color:{c['text']}; }}
    QMenuBar {{ background:{c['topbar_bg']}; border-bottom:1px solid {c['border']}; padding:2px 6px; }}
    QMenuBar::item {{ padding:5px 10px; border-radius:5px; background:transparent; }}
    QMenuBar::item:selected {{ background:{c['card_hover']}; }}
    QMenu {{ background:{c['card_bg']}; border:1px solid {c['border']}; padding:5px; }}
    QMenu::item {{ padding:6px 26px 6px 22px; border-radius:5px; }}
    QMenu::item:selected {{ background:{c['card_hover']}; }}
    QMenu::item:disabled {{ color:{c['text_muted']}; }}
    QMenu::separator {{ height:1px; background:{c['border']}; margin:5px 8px; }}
    QMenu::indicator {{ width:14px; height:14px; left:5px; }}
    QToolBar {{ background:{c['topbar_bg']}; border:none; border-bottom:1px solid {c['border']}; spacing:4px; padding:4px 8px; }}
    QToolButton {{ background:transparent; border:1px solid transparent; border-radius:6px; padding:4px; color:{c['text']}; }}
    QToolButton:hover {{ background:{c['card_hover']}; }}
    QToolButton:checked {{ background:{c['card_hover']}; border-color:{c['accent']}; }}
    QToolButton:disabled {{ color:{c['text_muted']}; }}
    QToolButton::menu-indicator {{ image:none; }}
    QToolButton#flat {{ padding:2px 5px; border-radius:2px; }}
    QToolButton#flat:hover {{ background:{c['card_hover']}; }}
    QToolButton#step {{ padding:1px; border-radius:2px; }}
    QToolButton#tool {{ border-radius:0; padding:0; }}
    QToolButton#tool:hover {{ background:{c['card_hover']}; }}
    QToolButton#tool:checked {{ background:{c['chosen']}; border:1px solid {c['accent']}; }}
    QFrame#strip {{ background:{c['frame_bg']}; border:none; }}
    QToolBar#options_bar {{ background:{c['topbar_bg']}; border:none; padding:3px 6px; }}
    QWidget#bar_mark {{ background:{c['border']}; }}
    QToolBar#toolbox {{ border:none; border-right:1px solid {c['border']}; padding:4px 3px; }}
    QFrame#line {{ background:{c['border']}; }}
    QPushButton {{ background:{c['card_bg']}; border:1px solid {c['border']}; border-radius:7px; padding:5px 12px; }}
    QPushButton:hover {{ background:{c['card_hover']}; }}
    QPushButton:disabled {{ color:{c['text_muted']}; }}
    QPushButton#accent {{ background:{c['accent']}; color:{c['accent_text']}; font-weight:700; border:none; padding:6px 16px; }}
    QPushButton#accent:hover {{ background:{c['accent_hover']}; }}
    QPushButton#accent:disabled {{ background:{c['card_hover']}; color:{c['text_muted']}; }}
    QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{ background:{c['card_bg']}; border:1px solid {c['border']};
        border-radius:6px; padding:2px 7px; min-height:20px; selection-background-color:{c['accent']}; }}
    QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color:{c['accent']}; }}
    QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width:0; border:none; }}
    QComboBox::drop-down {{ border:none; width:18px; }}
    QComboBox::down-arrow {{ image:url("{web}/arrow.svg"); width:10px; height:6px; margin-right:6px; }}
    QComboBox QAbstractItemView {{ background:{c['card_bg']}; border:1px solid {c['border']}; outline:none;
        selection-background-color:{c['card_hover']}; selection-color:{c['text']}; }}
    QCheckBox {{ spacing:6px; }}
    QCheckBox::indicator, QListWidget::indicator {{ width:14px; height:14px; border:1px solid {c['text_muted']}; border-radius:4px; background:{c['card_bg']}; }}
    QCheckBox::indicator:checked, QListWidget::indicator:checked {{ background:{c['accent']}; border-color:{c['accent']}; image:url("{web}/tick.svg"); }}
    QRadioButton {{ background:transparent; spacing:6px; }}
    QRadioButton::indicator {{ width:14px; height:14px; border:1px solid {c['text_muted']}; border-radius:8px; background:{c['card_bg']}; }}
    QRadioButton::indicator:checked {{ width:8px; height:8px; border:4px solid {c['accent']}; background:{c['accent_text']}; }}
    QSlider::groove:horizontal {{ height:4px; background:{c['border']}; border-radius:2px; }}
    QSlider::sub-page:horizontal {{ background:{c['accent']}; border-radius:2px; }}
    QSlider::handle:horizontal {{ width:12px; height:12px; margin:-4px 0; border-radius:6px; background:{c['text']}; }}
    QSlider::sub-page:horizontal:disabled, QSlider::handle:horizontal:disabled {{ background:{c['text_muted']}; }}
    QListWidget, QTreeWidget {{ background:{c['frame_bg']}; border:none; outline:none; }}
    QListWidget::item {{ padding:4px 8px; border-radius:5px; }}
    QListWidget::item:selected {{ background:{c['chosen']}; color:{c['text']}; }}
    QScrollArea {{ border:none; background:transparent; }}
    QScrollBar:vertical {{ background:transparent; width:9px; }} QScrollBar:horizontal {{ background:transparent; height:9px; }}
    QScrollBar::handle {{ background:{c['border']}; border-radius:4px; min-height:24px; min-width:24px; }}
    QScrollBar::handle:hover {{ background:{c['text_muted']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width:0; height:0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background:transparent; }}
    QStatusBar {{ background:{c['topbar_bg']}; border-top:1px solid {c['border']}; color:{c['text_secondary']}; }}
    QStatusBar::item {{ border:none; }}
    QProgressBar {{ background:{c['card_bg']}; border:none; border-radius:4px; height:8px; }}
    QProgressBar::chunk {{ background:{c['accent']}; border-radius:4px; }}
    QToolTip {{ background:{c['card_bg']}; color:{c['text']}; border:1px solid {c['border']}; padding:4px; }}
    QLabel#dim {{ color:{c['text_secondary']}; }}
    """ + low


@sound
class Slider(QSlider):

    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setValue(QStyle.sliderValueFromPosition(self.minimum(), self.maximum(),
                                                         int(event.position().x()) - 6, max(1, self.width() - 12)))
        super().mousePressEvent(event)

    def wheelEvent(self, event):
        event.ignore()


class Task(QObject):
    done = Signal(object)
    failed = Signal(object)
    progress = Signal(float)

    def __init__(self, fn: Callable, parent=None):
        super().__init__(parent)
        self._fn, self._stop = fn, False
        self._thread = threading.Thread(target=self._run, name="skin-maker-task", daemon=True)

    def start(self) -> "Task":
        self._thread.start()
        return self

    def cancel(self) -> None:
        self._stop = True

    def is_cancelled(self) -> bool:
        return self._stop

    def join(self, seconds: float) -> None:
        self._thread.join(seconds)

    def _run(self) -> None:
        last = [0.0]

        def progress(done):
            if self._stop:
                raise Cancelled()
            if done - last[0] >= 0.01 or done >= 1:
                last[0] = done
                self._emit(self.progress, float(done))
        try:
            result = self._fn(progress, self.is_cancelled)
        except Cancelled as e:
            self._emit(self.failed, e)
        except BaseException as e:
            import traceback
            traceback.print_exc()
            self._emit(self.failed, e)
        else:
            self._emit(self.done, result)

    @staticmethod
    def _emit(signal, value) -> None:
        try:
            signal.emit(value)
        except RuntimeError:
            pass


class Store:

    def __init__(self, path: Optional[str] = None):
        if path is None:
            from core.settings import get_data_dir
            path = os.path.join(get_data_dir(), "skin_maker.json")
        self.path = path
        self.values: dict = {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                found = json.load(f)
            if isinstance(found, dict):
                self.values = found
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as e:
            print(f"[WARNING] skin_maker: {path}: {type(e).__name__}: {e}")

    def get(self, key: str, default=None):
        value = self.values.get(key, default)
        return value if default is None or isinstance(value, type(default)) else default

    def set(self, key: str, value) -> None:
        self.values[key] = value

    def save(self) -> None:
        try:
            partial = self.path + ".tmp"
            with open(partial, "w", encoding="utf-8") as f:
                json.dump(self.values, f, indent=1)
            os.replace(partial, self.path)
        except (OSError, TypeError) as e:
            print(f"[WARNING] skin_maker: settings not saved: {type(e).__name__}: {e}")
