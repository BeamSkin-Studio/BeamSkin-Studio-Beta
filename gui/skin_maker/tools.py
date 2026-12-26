from __future__ import annotations

from core.skin_maker import brush_tips, gradients, patterns, presets, shapes
from gui.skin_maker.draw_tools import (Pen, Shape, ShapeCustom, ShapeEllipse, ShapeLine, ShapePolygon, ShapeRect, ShapeTriangle, Text)
from gui.skin_maker.move_tool import Move, MoveSelection
from gui.skin_maker.paint_tools import (Airbrush, Blur, Brush, Bucket, Burn, Clone, Dodge, Eraser, Gradient, Heal, HistoryBrush, MagicEraser,
                                        PatternStamp, Pencil, Picker, Recolor, Sharpen, Smudge, Sponge, SpotHeal)
from gui.skin_maker.select_tools import Lasso, PolygonLasso, SelectColor, SelectEllipse, SelectRect, Wand
from gui.skin_maker.more_tools import DirectSelect, MagneticLasso, Measure, PathSelect, QuickSelect
from gui.skin_maker.session import Session
from gui.skin_maker.tool_base import Setting, Tool, cells_of
from gui.skin_maker.view_tools import Crop, Pan, Zoom

TOOLS = (Move, MoveSelection, SelectRect, SelectEllipse, Lasso, PolygonLasso, Wand, SelectColor, Crop, Picker, SpotHeal, Heal, Brush, Pencil, Airbrush, Recolor,
         Clone, PatternStamp, HistoryBrush, Eraser, MagicEraser, Gradient, Bucket, Smudge, Blur, Sharpen, Dodge, Burn, Sponge, Pen, PathSelect, DirectSelect, Text, Shape, ShapeRect, ShapeEllipse, ShapeTriangle, ShapePolygon, ShapeLine, ShapeCustom,
         QuickSelect, MagneticLasso, Measure, Pan, Zoom)


def fitting(setting: Setting, value):
    default = setting.default
    if setting.kind == "gradient":
        return gradients.valid(value) or default
    if setting.kind == "outline":
        return value if isinstance(value, str) and (value in shapes.SHAPES or presets.shape_of(value)) else default
    if setting.kind == "pattern":
        return value if patterns.known(value) and value != patterns.SOLID else default
    if type(value) is not type(default):
        return default
    if setting.kind == "choice":
        return value if value in [c[0] for c in setting.choices] else default
    if setting.kind == "tip":
        return value if value in brush_tips.MADE or value.startswith(brush_tips.OWN) and brush_tips.picture(value) is not None else default
    if setting.kind in ("int", "float"):
        return type(default)(min(max(value, setting.low), setting.high))
    return value


def make_tools(session: Session) -> None:
    kept = session.store.get("tools", {})
    for kind in TOOLS:
        session.tools[kind.name] = kind(session)
        mine = kept.get(kind.name, {}) if isinstance(kept.get(kind.name), dict) else {}
        session.options[kind.name] = options = {}
        for s in kind.every_setting():
            if s.key not in options or options[s.key] == s.default:
                options[s.key] = fitting(s, mine.get(s.key, s.default))

    def changed(name=None):
        tool = session.tool
        if tool is not None and name in (None, tool.name) and session.document is not None:
            session.guarded(tool.changed)
    session.colors_changed.connect(changed)
    session.options_changed.connect(changed)


def fit_options(session: Session) -> None:
    for name, tool in session.tools.items():
        options = session.options[name]
        for s in tool.shown:
            options[s.key] = fitting(s, options[s.key])
        options.update(session.profile.presets.get(name, {}))


__all__ = ["fit_options", "TOOLS", "Tool", "cells_of", "fitting", "make_tools"]
