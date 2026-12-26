from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QListWidget, QListWidgetItem, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from core.skin_maker import styles
from core.skin_maker.layers import GroupLayer
from core.skin_maker.styles import STYLES
from gui.skin_maker.fields import NumberField, dim_label, field_for, fill_modes
from gui.skin_maker.kit import L, sound
from gui.skin_maker.live_dialog import LiveDialog

_KEY = Qt.ItemDataRole.UserRole


@sound
class StyleDialog(LiveDialog):

    def __init__(self, window, layer, name: str = ""):
        super().__init__(window, L("Layer style"))
        self.layer = layer
        self._before = {key: getattr(layer, key) for key in ("styles", "mode", "opacity", "fill")}
        kept = window.session.store.get("styles", {})
        self.values = {}
        for key, style in STYLES.items():
            old = kept.get(key, {}) if isinstance(kept, dict) else {}
            usual = {k: v for k, v in old.items() if k in style.defaults() and type(v) is type(style.defaults()[k])}
            self.values[key] = {**style.defaults(), **usual, "on": False, **layer.styles.get(key, {})}
        self.mixed = {"mode": layer.mode, "opacity": layer.opacity, "fill": layer.fill}
        self._pages: dict = {}
        column = QVBoxLayout(self)
        column.setContentsMargins(16, 14, 16, 14)
        column.setSpacing(12)
        middle = QHBoxLayout()
        middle.setSpacing(14)
        self.list = QListWidget()
        self.list.setFixedWidth(190)
        self.list.setAccessibleName(L("Styles"))
        first = QListWidgetItem(L("Blending"))
        first.setData(_KEY, "")
        first.setSizeHint(QSize(100, 28))
        self.list.addItem(first)
        for key, style in STYLES.items():
            item = QListWidgetItem(L(style.label))
            item.setData(_KEY, key)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if self.values[key]["on"] else Qt.CheckState.Unchecked)
            item.setSizeHint(QSize(100, 28))
            self.list.addItem(item)
        middle.addWidget(self.list)
        self.stack = QStackedWidget()
        self.stack.setObjectName("bare")
        self.stack.setFixedWidth(360)
        self.stack.setMinimumHeight(360)
        middle.addWidget(self.stack, 1)
        column.addLayout(middle)
        self.reset = QPushButton(L("Reset"))
        self.reset.clicked.connect(self._reset)
        column.addLayout(self.buttons(self.reset))
        self.preview.toggled.connect(lambda _on: self._show())
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._show)
        self.list.currentItemChanged.connect(lambda item, _old: self._open(item.data(_KEY)))
        self.list.itemChanged.connect(self._ticked)
        there = styles.active(layer)
        begin = name or (there[0] if there else "")
        for i in range(self.list.count()):
            if self.list.item(i).data(_KEY) == begin:
                self.list.setCurrentRow(i)
                if begin and not self.values[begin]["on"]:
                    self.list.item(i).setCheckState(Qt.CheckState.Checked)

    def _open(self, key: str) -> None:
        if key not in self._pages:
            self._pages[key] = self._page(key) if key else self._blending()
            self.stack.addWidget(self._pages[key])
        self.stack.setCurrentWidget(self._pages[key])
        self.reset.setEnabled(bool(key))

    def _page(self, key: str) -> QWidget:
        inner = QWidget()
        inner.setObjectName("bare")
        column = QVBoxLayout(inner)
        column.setContentsMargins(0, 0, 10, 0)
        column.setSpacing(9)
        inner.fields = {}
        for param in STYLES[key].params:
            field = field_for(param, self.values[key][param.key], lambda v, p=param.key: self._set(key, p, v), True,
                              lambda: (self.session.first, self.session.second))
            inner.fields[param.key] = field
            column.addWidget(field)
            field.setVisible(param.useful(self.values[key]))
        column.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(inner)
        scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")
        scroll.viewport().setObjectName("bare")
        return scroll

    def _blending(self) -> QWidget:
        page = QWidget()
        page.setObjectName("bare")
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 10, 0)
        column.setSpacing(9)
        column.addWidget(dim_label(L("Blend mode")))
        mode = QComboBox()
        fill_modes(mode, isinstance(self.layer, GroupLayer))
        mode.setCurrentIndex(max(0, mode.findData(self.mixed["mode"])))
        mode.currentIndexChanged.connect(lambda _i: self._mix("mode", mode.currentData()))
        column.addWidget(mode)
        for key, label, tip in (("opacity", L("Opacity"), ""), ("fill", L("Fill"), L("Opacity of the layer without its styles"))):
            field = NumberField(label, round(self.mixed[key] * 100), 0, 100, "%", upright=True)
            field.setToolTip(tip)
            field.changed.connect(lambda v, k=key: self._mix(k, v / 100))
            column.addWidget(field)
        column.addStretch(1)
        return page

    def _mix(self, key: str, value) -> None:
        if value is not None:
            self.mixed[key] = value
            self._later()

    def _set(self, key: str, param: str, value) -> None:
        if param in ("angle", "altitude") and any(p.key == param and p.label.endswith("light") for p in STYLES[key].params):
            for other, style in STYLES.items():
                if any(p.key == param and p.label.endswith("light") for p in style.params):
                    self.values[other][param] = value
                    if other != key and other in self._pages:
                        self._pages[other].widget().fields[param].put(value)
        self.values[key][param] = value
        self._look_at_fields(key)
        if not self.values[key]["on"]:
            for i in range(self.list.count()):
                if self.list.item(i).data(_KEY) == key:
                    self.list.item(i).setCheckState(Qt.CheckState.Checked)
        self._later()

    def _ticked(self, item) -> None:
        key = item.data(_KEY)
        if key:
            self.values[key]["on"] = item.checkState() == Qt.CheckState.Checked
            self.list.setCurrentItem(item)
            self._later()

    def _reset(self) -> None:
        key = self.list.currentItem().data(_KEY)
        if key:
            self.values[key].update({k: v for k, v in STYLES[key].defaults().items() if k != "on"})
            for param, field in self._pages[key].widget().fields.items():
                field.put(self.values[key][param])
            self._look_at_fields(key)
            self._later()

    def _look_at_fields(self, key: str) -> None:
        if key in self._pages:
            for param in STYLES[key].params:
                if param.when:
                    self._pages[key].widget().fields[param.key].setVisible(param.useful(self.values[key]))

    def result_props(self) -> dict:
        chosen = {}
        for key in STYLES:
            if self.values[key]["on"] or key in self._before["styles"]:
                values = dict(self.values[key])
                for p in STYLES[key].params:
                    if p.kind == "color" and values[p.key] in ("first", "second"):
                        values[p.key] = getattr(self.session, values[p.key]).name()
                chosen[key] = values
        return {"styles": chosen, **self.mixed}

    def _later(self) -> None:
        if not self._timer.isActive():
            self._timer.start()

    def _put(self, props: dict) -> None:
        document, layer = self.session.document, self.layer
        area = document.area_of(layer)
        for key, value in props.items():
            setattr(layer, key, value)
        layer.drawn.clear()
        document._forget_styled()
        document.touch(area.united(document.area_of(layer)), None, layer)

    def _show(self) -> None:
        self._put(self.result_props() if self.preview.isChecked() else self._before)

    def done(self, result: int) -> None:
        self._timer.stop()
        self._put(self._before)
        if result:
            self.session.store.set("styles", {key: {k: v for k, v in values.items() if k != "on"} for key, values in self.values.items()})
        super().done(result)
