from __future__ import annotations

from collections import deque
from time import monotonic
from typing import Optional

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSpinBox,
                               QVBoxLayout, QWidget)

from core.skin_maker import depth, plugins, presets
from core.skin_maker.filters import FILTERS, STRAIGHT_LINE, curve_row
from core.skin_maker.ops import FilterOp, Progressive
from core.skin_maker.tiles import image_of, tile_rect
from gui.skin_maker.fields import dim_label, field_for, tool_button
from gui.skin_maker.kit import COLORS, L, sound
from gui.skin_maker.live_dialog import LiveDialog

_CHANNEL_COLORS = {"rgb": "#dddddd", "r": "#ff5050", "g": "#4cd964", "b": "#4a90ff"}
_PATIENCE = 0.7


_CURVES = tuple((name, {"curve": {"rgb": points}}) for name, points in (
    ("More contrast", [[0, 0], [64, 52], [192, 206], [255, 255]]), ("Strong contrast", [[0, 0], [64, 38], [192, 220], [255, 255]]),
    ("Brighter", [[0, 0], [128, 158], [255, 255]]), ("Darker", [[0, 0], [128, 98], [255, 255]]), ("Negative", [[0, 255], [255, 0]]),
    ("Solarized", [[0, 0], [128, 255], [255, 0]])))
_LEVELS = (("Brighter", {"gamma": 1.4}), ("Darker", {"gamma": 0.7}), ("More contrast", {"black": 20, "white": 235}),
           ("Softer", {"out_black": 25, "out_white": 230}))


class Counts:

    def __init__(self, texels: np.ndarray):
        flat = texels.reshape(-1, 4)
        flat = flat[flat[:, 3] > 0]
        parts = {"b": flat[:, 0], "g": flat[:, 1], "r": flat[:, 2],
                 "rgb": (flat[:, :3] @ np.array([0.11, 0.59, 0.3])).astype(int).clip(0, 255)}
        self.counts = {name: np.bincount(v, minlength=256).astype(float) for name, v in parts.items()}

    def bars(self, channel: str) -> np.ndarray:
        found = self.counts[channel]
        return np.sqrt(found / max(1.0, float(np.sort(found)[-4])))

    def ends(self, channel: str, cut: float = 0.001) -> tuple:
        found = np.cumsum(self.counts[channel])
        if not found[-1]:
            return 0, 255
        low = int(np.searchsorted(found, found[-1] * cut, "right"))
        high = int(np.searchsorted(found, found[-1] * (1 - cut)))
        return (min(low, 254), max(high, low + 1)) if high > low else (0, 255)


def _paint_bars(p: QPainter, area: QRectF, bars: np.ndarray, color: QColor) -> None:
    path = QPainterPath(area.bottomLeft())
    step = area.width() / 256
    for i, v in enumerate(bars):
        y = area.bottom() - area.height() * min(1.0, v)
        path.lineTo(area.left() + i * step, y)
        path.lineTo(area.left() + (i + 1) * step, y)
    path.lineTo(area.bottomRight())
    p.fillPath(path, color)


@sound
class CurveEditor(QWidget):
    changed = Signal(object)

    def __init__(self, value: dict, counts: Counts, parent=None):
        super().__init__(parent)
        self.value = {k: [tuple(p) for p in v] for k, v in value.items()}
        self.counts = counts
        self.channel, self._held, self.spot = "rgb", None, None
        self.told = lambda: None
        self.setMouseTracking(True)
        self.setFixedSize(276, 276)

    def points(self) -> list:
        return self.value.setdefault(self.channel, [(0, 0), (255, 255)])

    def _spot(self, p) -> QPointF:
        return QPointF(10 + p[0] * 256 / 255, 266 - p[1] * 256 / 255)

    def paintEvent(self, _event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.fillRect(QRectF(10, 10, 256, 256), QColor("#161616"))
            _paint_bars(p, QRectF(10, 10, 256, 256), self.counts.bars(self.channel), QColor("#2e2e2e"))
            p.setPen(QPen(QColor("#3a3a3a"), 1))
            for i in range(5):
                p.drawLine(QPointF(10 + i * 64, 10), QPointF(10 + i * 64, 266))
                p.drawLine(QPointF(10, 10 + i * 64), QPointF(266, 10 + i * 64))
            p.setPen(QPen(QColor("#4a4a4a"), 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(10, 266), QPointF(266, 10))
            for name in [n for n in self.value if n != self.channel] + [self.channel]:
                row = curve_row(self.value.get(name) or [(0, 0), (255, 255)])
                path = QPainterPath()
                for x in range(0, 256, 3):
                    spot = self._spot((x, float(row[x])))
                    path.lineTo(spot) if x else path.moveTo(spot)
                color = QColor(_CHANNEL_COLORS[name])
                color.setAlpha(255 if name == self.channel else 90)
                p.setPen(QPen(color, 1.8))
                p.drawPath(path)
            p.setPen(QPen(QColor("#000000"), 1))
            for i, point in enumerate(self.points()):
                p.setBrush(QColor(COLORS["accent"] if i == self._held else "#ffffff"))
                p.drawEllipse(self._spot(point), 4.5, 4.5)

    def _at(self, event) -> tuple:
        q = event.position()
        return (min(255, max(0, round((q.x() - 10) * 255 / 256))), min(255, max(0, round((266 - q.y()) * 255 / 256))))

    def mousePressEvent(self, event):
        points, at = self.points(), event.position()
        near = [i for i, p in enumerate(points) if (self._spot(p) - at).manhattanLength() < 14]
        if event.button() == Qt.MouseButton.RightButton or event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if near and len(points) > 2:
                del points[near[0]]
                self._tell()
            return
        if near:
            self._held = near[0]
            self.update()
            return
        point = self._at(event)
        if all(abs(p[0] - point[0]) > 3 for p in points):
            points.append(point)
            points.sort()
            self._held = points.index(point)
            self._tell()

    def mouseMoveEvent(self, event):
        points, (x, y), i = self.points(), self._at(event), self._held
        if i is None:
            self.spot = (x, int(round(float(curve_row(points)[x]))))
            self.told()
            return
        outside = not self.rect().adjusted(-24, -24, 24, 24).contains(event.position().toPoint())
        if outside and 0 < i < len(points) - 1:
            del points[i]
            self._held = None
            self._tell()
            return
        low = points[i - 1][0] + 1 if i else 0
        high = points[i + 1][0] - 1 if i < len(points) - 1 else 255
        points[i] = (min(high, max(low, x)), y)
        self.spot = points[i]
        self._tell()

    def mouseReleaseEvent(self, _event):
        self._held = None
        self.update()

    def leaveEvent(self, _event):
        self.spot = None
        self.told()

    def _tell(self) -> None:
        self.update()
        self.told()
        self.changed.emit({k: list(v) for k, v in self.value.items()})


class LevelsEditor(QWidget):
    changed = Signal(str, object)
    KEYS = ("black", "gamma", "white", "out_black", "out_white")

    def __init__(self, values: dict, counts: Counts, parent=None):
        super().__init__(parent)
        self.values, self.counts, self._held = values, counts, ""
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        self.field = _LevelsField(self)
        column.addWidget(self.field)
        self.boxes = {}
        for keys in (self.KEYS[:3], self.KEYS[3:]):
            row = QHBoxLayout()
            for i, key in enumerate(keys):
                box = QDoubleSpinBox() if key == "gamma" else QSpinBox()
                box.setRange(*{"gamma": (0.1, 9.99), "black": (0, 254), "white": (1, 255)}.get(key, (0, 255)))
                box.setKeyboardTracking(False)
                box.setAccessibleName({"black": L("Input black"), "gamma": L("Midtones"), "white": L("Input white"),
                                       "out_black": L("Output black"), "out_white": L("Output white")}[key])
                box.setToolTip(box.accessibleName())
                box.setFixedWidth(62)
                if key == "gamma":
                    box.setSingleStep(0.05)
                box.setValue(values[self.own(key)])
                box.valueChanged.connect(lambda v, k=key: self.take(k, v))
                self.boxes[key] = box
                if i:
                    row.addStretch(1)
                row.addWidget(box)
            column.insertLayout(column.count(), row)
        self.setMinimumWidth(300)

    def own(self, key: str) -> str:
        channel = self.values["channel"]
        return key if channel == "rgb" else f"{channel}_{key}"

    def take(self, key: str, value) -> None:
        v = self.values
        if key == "black":
            value = min(int(value), int(v[self.own("white")]) - 1)
        elif key == "white":
            value = max(int(value), int(v[self.own("black")]) + 1)
        elif key == "gamma":
            value = round(min(9.99, max(0.1, float(value))), 2)
        else:
            value = int(value)
        if v[self.own(key)] != value:
            v[self.own(key)] = value
            self.changed.emit(self.own(key), value)
        self.show_values()

    def show_values(self) -> None:
        for key, box in self.boxes.items():
            box.blockSignals(True)
            box.setValue(self.values[self.own(key)])
            box.blockSignals(False)
        self.field.update()


@sound
class _LevelsField(QWidget):
    def __init__(self, editor: LevelsEditor):
        super().__init__()
        self.editor, self._held = editor, ""
        self.setFixedHeight(150)

    def _areas(self) -> tuple:
        w = self.width() - 16
        return QRectF(8, 4, w, 90), QRectF(8, 116, w, 14)

    def _handles(self) -> dict:
        v, (top, low) = {key: self.editor.values[self.editor.own(key)] for key in self.editor.KEYS}, self._areas()
        black, white = v["black"], v["white"]
        middle = black + (white - black) * 0.5 ** v["gamma"]
        out = {key: QPointF(top.left() + value / 255 * top.width(), top.bottom()) for key, value in
               (("black", black), ("gamma", middle), ("white", white))}
        out.update({key: QPointF(low.left() + v[key] / 255 * low.width(), low.bottom()) for key in ("out_black", "out_white")})
        return out

    def paintEvent(self, _event):
        top, low = self._areas()
        channel = self.editor.values["channel"]
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.fillRect(top, QColor("#161616"))
            _paint_bars(p, top, self.editor.counts.bars(channel), QColor(_CHANNEL_COLORS[channel]).darker(125))
            strip = QLinearGradient(low.topLeft(), low.topRight())
            strip.setColorAt(0, QColor(0, 0, 0))
            strip.setColorAt(1, QColor(_CHANNEL_COLORS[channel] if channel != "rgb" else "#ffffff"))
            p.fillRect(low, strip)
            for key, at in self._handles().items():
                shape = QPolygonF([at, at + QPointF(-6, 11), at + QPointF(6, 11)])
                p.setPen(QPen(QColor(COLORS["accent"] if key == self._held else "#cccccc"), 1.2))
                p.setBrush({"black": QColor(0, 0, 0), "out_black": QColor(0, 0, 0), "gamma": QColor(128, 128, 128)}.get(key, QColor(255, 255, 255)))
                p.drawPolygon(shape)

    def mousePressEvent(self, event):
        at, low = event.position(), self._areas()[1]
        inputs = at.y() < low.top() - 2
        near = {key: abs(spot.x() - at.x()) for key, spot in self._handles().items() if key.startswith("out") != inputs}
        self._held = min(near, key=near.get)
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        if not self._held:
            return
        top, _low = self._areas()
        value = min(255.0, max(0.0, (event.position().x() - top.left()) / top.width() * 255))
        if self._held == "gamma":
            black, white = (self.editor.values[self.editor.own(key)] for key in ("black", "white"))
            t = min(0.999, max(0.001, (value - black) / max(1, white - black)))
            value = float(np.log(t) / np.log(0.5))
        self.editor.take(self._held, value if self._held == "gamma" else round(value))

    def mouseReleaseEvent(self, _event):
        self._held = ""
        self.update()


@sound
class SettingsDialog(LiveDialog):

    def __init__(self, window, filter_id: str, layer, values: dict):
        super().__init__(window, window.actions[filter_id].text().removesuffix("..."))
        self.layer, self.filter, self.values = layer, FILTERS[filter_id], values
        self._make()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(25)
        self._timer.timeout.connect(self._show)
        self._look_at_fields()

    def _show(self) -> None:
        raise NotImplementedError

    def _texels(self, area: QRect, level: int) -> np.ndarray:
        return depth.as_bytes(self.layer.surface.read(area, level))

    def _make(self) -> None:
        column = QVBoxLayout(self)
        column.setContentsMargins(16, 14, 16, 14)
        column.setSpacing(12)
        plugin = self.filter.owner
        if plugin is not None and (plugin.about or plugin.author):
            text = plugin.about + (("\n" if plugin.about else "") + L("Plugin by {name}", name=plugin.author) if plugin.author else "")
            about = dim_label(text)
            about.setWordWrap(True)
            column.addWidget(about)
        self.fields, self.curve, self.levels = {}, None, None
        self.reset_button = QPushButton(L("Reset"))
        if self.filter.id == "levels":
            self._make_levels(column)
        for param in self.filter.params if self.filter.id != "levels" else ():
            if param.kind == "curve":
                self._make_curve(column, param)
                continue
            field = field_for(param, self.values[param.key], lambda v, k=param.key: self._set(k, v), True,
                              lambda: (self.session.first, self.session.second),
                              self._small_picture() if param.kind == "point" else None)
            if param.help:
                field.setToolTip(L(param.help))
            self.fields[param.key] = field
            column.addWidget(field)
        self.problem = QLabel()
        self.problem.setWordWrap(True)
        self.problem.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.problem.setStyleSheet(f"color:{COLORS['warning']};")
        self.problem.hide()
        column.addWidget(self.problem)
        self.work = QProgressBar()
        self.work.setRange(0, 0)
        self.work.setTextVisible(False)
        self.work.setFixedHeight(4)
        policy = self.work.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.work.setSizePolicy(policy)
        self.work.hide()
        column.addWidget(self.work)
        self.reset_button.clicked.connect(self._reset)
        column.addLayout(self.buttons(self.reset_button))
        self.preview.toggled.connect(lambda _on: self._show())
        self.setMinimumWidth(380)

    def _counts(self) -> Counts:
        document = self.session.document
        level = min(document.levels, 3)
        area = QRect(0, 0, max(1, document.width >> level), max(1, document.height >> level))
        return Counts(self._texels(area, level))

    def _small_picture(self) -> QPixmap:
        document = self.session.document
        level = document.levels
        texels = document.tile((0, 0), level, self.layer.channel)
        width, height = max(1, document.width >> level), max(1, document.height >> level)
        if texels is None:
            return QPixmap()
        return QPixmap.fromImage(image_of(np.ascontiguousarray(texels[:height, :width])).copy())

    def _channel_box(self, chosen) -> QComboBox:
        box = QComboBox()
        for key, name in (("rgb", L("All channels")), ("r", L("Red")), ("g", L("Green")), ("b", L("Blue"))):
            box.addItem(name, key)
        box.currentIndexChanged.connect(lambda _i: chosen(box.currentData()))
        return box

    def _preset_row(self, kind: str, built_in: tuple, use, now) -> QHBoxLayout:
        row, box, session = QHBoxLayout(), QComboBox(), self.session
        box.setAccessibleName(L("Preset"))

        def fill():
            box.clear()
            box.addItem(L("Preset"))
            for name, values in built_in:
                box.addItem(L(name), values)
            for one in presets.listed(kind):
                for item in one.items:
                    if isinstance(item.get("values"), dict):
                        box.addItem(str(item.get("name") or one.name), item["values"])

        def keep():
            session.command("keep_preset", kind, {"values": now()}, L(self.filter.label))
            fill()
        box.activated.connect(lambda i: use(box.itemData(i)) if i else None)
        row.addWidget(box, 1)
        row.addWidget(tool_button("add", L("Keep these settings"), lambda _c=False: keep(), size=16))
        row.addWidget(tool_button("open", L("Add files..."), lambda _c=False: (session.command("add_preset_files", kind), fill()), size=16))
        fill()
        return row

    def _make_curve(self, column, param) -> None:
        self.curve = CurveEditor(self.values[param.key], self._counts())
        self.curve.changed.connect(lambda v, k=param.key: self._set(k, v))

        def switch(channel):
            self.curve.channel = channel
            self.curve.update()
        def preset(values):
            self.curve.value = {k: [tuple(p) for p in v] for k, v in values["curve"].items()}
            self.curve.update()
            self._set(param.key, {k: list(v) for k, v in self.curve.value.items()})
        column.addLayout(self._preset_row(presets.CURVES, _CURVES, preset, lambda: {"curve": self.values[param.key]}))
        column.addWidget(self._channel_box(switch))
        column.addWidget(self.curve, 0, Qt.AlignmentFlag.AlignHCenter)
        numbers = dim_label("")

        def tell():
            spot = self.curve.spot
            numbers.setText(L("Input: {input}   Output: {output}", input=spot[0], output=spot[1]) if spot else
                            L("Click to add a point, right-click to remove it."))
        self.curve.told = tell
        tell()
        column.addWidget(numbers)

    def _make_levels(self, column) -> None:
        counts = self._counts()
        self.levels = LevelsEditor(self.values, counts)

        def preset(values):
            self.values.update({**self.filter.defaults(), "channel": self.values["channel"], **{k: v for k, v in values.items() if k != "channel"}})
            self.levels.show_values()
            self._set("channel", self.values["channel"])
        column.addLayout(self._preset_row(presets.LEVELS, _LEVELS, preset, lambda: dict(self.values)))

        def switch(channel):
            self._set("channel", channel)
            self.levels.show_values()
        row = QHBoxLayout()
        box = self._channel_box(switch)
        row.addWidget(box, 1)
        auto = QPushButton(L("Auto"))
        auto.setAutoDefault(False)
        auto.setToolTip(L("From the darkest to the brightest color of the layer"))

        def find():
            low, high = counts.ends(self.values["channel"])
            own = self.levels.own
            self.values.update({own("black"): low, own("white"): high, own("gamma"): 1.0})
            self.levels.show_values()
            self._set(own("black"), low)
        auto.clicked.connect(find)
        row.addWidget(auto)
        column.addLayout(row)
        column.addWidget(self.levels)
        self.levels.changed.connect(self._set)
        self._channel = box

    def _set(self, key: str, value) -> None:
        self.values[key] = value
        self._look_at_fields()
        if not self._timer.isActive():
            self._timer.start()

    def _look_at_fields(self) -> None:
        changed = False
        for p in self.filter.params:
            if p.when and p.key in self.fields:
                useful = p.useful(self.values)
                changed |= self.fields[p.key].isVisibleTo(self) != useful
                self.fields[p.key].setVisible(useful)
        if changed and self.isVisible():
            QTimer.singleShot(0, self, self.adjustSize)

    def _reset(self) -> None:
        self.values.clear()
        self.values.update(self.filter.defaults())
        for key, field in self.fields.items():
            field.put(self.values[key])
        if self.curve is not None:
            self.curve.value = {"rgb": [tuple(p) for p in STRAIGHT_LINE]}
            self.curve.update()
        if self.levels is not None:
            self._channel.setCurrentIndex(0)
            self.levels.show_values()
        self._look_at_fields()
        self._show()


@sound
class FilterDialog(SettingsDialog):

    def __init__(self, window, filter_id: str, layer, values: Optional[dict] = None):
        self.filter, self.session = FILTERS[filter_id], window.session
        start = self.filter.defaults()
        if values is not None:
            start.update(values)
        elif self.filter.group != "adjust" or self.filter.owner is not None:
            kept = window.session.store.get("filters", {}).get(filter_id, {})
            for p in self.filter.params:
                if p.key in kept and _fits(p, kept[p.key]):
                    start[p.key] = tuple(kept[p.key]) if p.kind == "point" else kept[p.key]
        self.live = None
        self._op, self._shown_for, self._since = None, None, 0.0
        self._region: Optional[QRect] = None
        self._fresh: deque = deque()
        super().__init__(window, filter_id, layer, start)
        self._watch = QTimer(self)
        self._watch.setInterval(20)
        self._watch.timeout.connect(self._look_at_work)
        self._show()

    def op(self) -> FilterOp:
        if self._op is None or self._shown_for != self.values:
            colors = tuple(color.getRgb() for color in (self.session.first, self.session.second))
            self._op = FilterOp(self.filter.id, self.values, self.layer.surface, self.session.document.selection, colors)
            self._shown_for = dict(self.values)
        return self._op

    def _show(self) -> None:
        busy = isinstance(self.live, Progressive) and self.live.waiting and monotonic() - self._since < _PATIENCE
        if busy and self.preview.isChecked():
            self._timer.start()
            return
        old = self.live
        if not self.preview.isChecked():
            if isinstance(old, Progressive):
                old.stop()
            self.live = None
        else:
            op = self.op()
            if isinstance(old, Progressive) and old.op is op:
                return
            self.live = Progressive(op, lambda key, level, fresh=self._fresh: fresh.append((key, level)),
                                    old if isinstance(old, Progressive) else None) if op.slow else op
        self.layer.live = self.live
        self._since = monotonic()
        self._tell_problem(None)
        region = self._region if self.live is None else (
            self.live.region if self._region is None else self.live.region.united(self._region))
        self._region = None if self.live is None else self.live.region
        if region is not None:
            self.session.document.touch(region, self.layer.channel, self.layer)
        self._watch.start() if isinstance(self.live, Progressive) else self._watch.stop()

    def _look_at_work(self) -> None:
        for _ in range(len(self._fresh)):
            self.session.document.touch(tile_rect(*self._fresh.popleft()), self.layer.channel, self.layer)
        waiting = self.live.waiting > 0 and monotonic() - self._since > 0.3
        if waiting != self.work.isVisible():
            self.work.setVisible(waiting)
        if self.live.error is not None and self.ok.isEnabled():
            self._tell_problem(self.live.error)

    def _tell_problem(self, error: Optional[Exception]) -> None:
        self.ok.setEnabled(error is None)
        if error is not None:
            self.problem.setText(plugins.explain(error, self.filter.owner))
        if self.problem.isHidden() != (error is None):
            self.problem.setVisible(error is not None)
            self.adjustSize()

    def done(self, result: int) -> None:
        if self._timer.isActive() and result:
            self._timer.stop()
        for timer in (self._timer, self._watch):
            timer.stop()
        op = self.op() if result else None
        if isinstance(self.live, Progressive):
            self.live.stop()
            if op is not None and self.live.op is op:
                op.known = self.live.made()
        self.shown = self.live if result else None
        self.layer.live = None
        if self._region is not None and not result:
            self.session.document.touch(self._region, self.layer.channel, self.layer)
        if result:
            kept = dict(self.session.store.get("filters", {}))
            kept[self.filter.id] = {k: v for k, v in self.values.items() if not isinstance(v, dict)}
            self.session.store.set("filters", kept)
        super().done(result)


@sound
class AdjustDialog(SettingsDialog):

    def __init__(self, window, layer, own_color):
        self._before, self._own = dict(layer.values), own_color
        super().__init__(window, layer.filter_id, layer, {**FILTERS[layer.filter_id].defaults(), **layer.values})
        self._show()

    def _texels(self, area: QRect, level: int) -> np.ndarray:
        document, layer = self.session.document, self.layer
        seen, layer.visible = layer.visible, False
        kept, document._composed = document._composed, type(document._composed)()
        try:
            return document.read(area, level, layer.channel)
        finally:
            layer.visible, document._composed = seen, kept

    def _put(self, values: dict) -> None:
        self.layer.change(self.layer.filter_id, values)
        self.session.document.touch(None, self.layer.channel, self.layer)

    def result_values(self) -> dict:
        return {key: self._own(value) for key, value in self.values.items()}

    def _show(self) -> None:
        self._put(self.result_values() if self.preview.isChecked() else self._before)

    def done(self, result: int) -> None:
        self._timer.stop()
        self._put(self.result_values() if result else self._before)
        super().done(result)


def _fits(param, value) -> bool:
    if param.kind == "choice":
        return value in [c[0] for c in param.choices]
    if param.kind in ("int", "float", "angle", "seed"):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and (
            param.kind == "seed" or param.low <= value <= param.high)
    if param.kind == "point":
        return isinstance(value, (list, tuple)) and len(value) == 2 and all(isinstance(v, (int, float)) for v in value)
    if param.kind == "color":
        return isinstance(value, str) and (value in ("first", "second") or QColor(value[:7]).isValid())
    return param.kind != "curve" and type(value) is type(param.default)
