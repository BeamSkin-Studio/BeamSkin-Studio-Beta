from __future__ import annotations

from collections import deque
from time import monotonic
from typing import Callable, Optional

from PySide6.QtCore import QRect, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QButtonGroup, QDoubleSpinBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QProgressBar, QPushButton,
                               QRadioButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget)

from core.skin_maker import hosts as hosting
from core.skin_maker.filters import Given, Param
from core.skin_maker.ops import Progressive
from core.skin_maker.tiles import tile_rect
from gui.skin_maker.fields import NumberField, dim_label, field_for
from gui.skin_maker.filter_dialog import SettingsDialog
from gui.skin_maker.kit import COLORS, L, sound
from gui.skin_maker.live_dialog import LiveDialog


def reason(code: str, kind: str = "", said: str = "") -> str:
    if code == "library":
        return L("It needs “{name}”, which is not there. If it came with other files, add its whole folder.", name=said)
    words = {
        "start": L("The part of the Skin Maker that runs plugins did not start. An antivirus program may have stopped it."),
        "part": L("The part of the Skin Maker that runs plugins is missing or damaged. Download the app again."),
        "crashed": L("The plugin crashed. Your skin is as it was."),
        "late": L("The plugin did not answer in time."), "wine": L("It needs Wine, which is not installed. Get it with your package manager, or Proton with Steam, and then reload the plugins."),
        "wine32": L("It is a 32-bit plugin, and the 32-bit part of Wine is missing. Get it with your package manager. On Ubuntu and Debian it is called wine32."),
        "gimp2": L("It needs GIMP 2.10, which is not installed here. You can get it at gimp.org."), "gimp3": L("It needs GIMP 3, which is not installed here. You can get it at gimp.org."),
        "gpu": L("It works with the graphics card, and Wine can’t use yours. Look whether the driver of your graphics card is installed, with OpenGL."),
        "api": L("It uses something of Paint.NET that the Skin Maker does not have yet."),
        "kind": L("It is not a filter. Plugins of this kind only work in Photoshop itself."),
        "mode": L("It does not work with color pictures."), "bits": L("It was made for another kind of computer."),
        "missing": L("Its file is gone."), "damaged": L("Its file is damaged."), "none": L("There is no filter in this file."),
        "load": L("It could not be loaded. If it came with other files, add its whole folder."),
        "memory": L("There was not enough memory for it."), "needs": L("It needs something that only Photoshop has."),
        "failed": L("The plugin stopped without saying why."), "empty": L("There is nothing on this layer."),
        "room": L("There is no space left on the disk."), "picture": L("The layer could not be handed to the plugin."),
    }
    return words[code] if code in words else said or code


@sound
class HostDialog(LiveDialog):

    def __init__(self, window, title: str, label: str, kind: str, layer, op, job, waiting: list):
        super().__init__(window, title)
        self.label, self.layer, self.op, self.job, self.kind = label, layer, op, job, kind
        self.ended: Optional[dict] = None
        self.live = self.shown = None
        self._fresh, self._since, self._new, self._touched = deque(), 0.0, False, False
        self._waiting = waiting
        self._timer = QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._look)

    def _progress_bar(self) -> QProgressBar:
        bar = QProgressBar()
        bar.setTextVisible(False)
        bar.setFixedHeight(4)
        policy = bar.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        bar.setSizePolicy(policy)
        bar.hide()
        return bar

    def _hear(self, one: dict) -> None:
        pass

    def _look(self) -> None:
        found, self._waiting = [*self._waiting, *self.job.look()], []
        for one in found:
            if "made" in one:
                self._new = True
            if "done" in one or "error" in one:
                self.ended = one
                self.accept() if one.get("done") else self.reject()
                return
            self._hear(one)
        if self._new and monotonic() - self._since > 0.08:
            self._new = False
            self._again()
        for _ in range(len(self._fresh)):
            self.session.document.touch(tile_rect(*self._fresh.popleft()), self.layer.channel, self.layer)

    def _again(self, _on: bool = True) -> None:
        if self.op is None:
            return
        self._since, old = monotonic(), self.live
        if self.preview.isChecked() and self.kind == hosting.PAINTNET:
            self.live = Progressive(self.op, lambda key, level, fresh=self._fresh: fresh.append((key, level)), old)
        else:
            if old is not None:
                old.stop()
            self.live = None
        self.layer.live, self._touched = self.live, True
        self.session.document.touch(QRect(self.op.region), self.layer.channel, self.layer)

    def done(self, result: int) -> None:
        self._timer.stop()
        if self.ended is None:
            self.job.leave()
        if self.live is not None:
            self.live.stop()
        self.shown = self.live if result else None
        if self.layer is not None:
            self.layer.live = None
        if self._touched and not result:
            self.session.document.touch(QRect(self.op.region), self.layer.channel, self.layer)
        super().done(result)


@sound
class WorkingDialog(HostDialog):

    def __init__(self, window, label: str, kind: str, layer, op, job, waiting: list):
        super().__init__(window, label, label, kind, layer, op, job, waiting)
        column = QVBoxLayout(self)
        column.setContentsMargins(16, 14, 16, 14)
        column.setSpacing(12)
        text = QLabel(L("“{name}” has opened a window of its own.", name=label) + " " + (
            L("The file is saved when you confirm it there.") if op is None else
            L("What you change there is shown here.") if kind == hosting.PAINTNET else L("The result is shown here when you confirm it there.")))
        text.setWordWrap(True)
        text.setMinimumWidth(320)
        column.addWidget(text)
        self.bar = self._progress_bar()
        column.addWidget(self.bar)
        column.addLayout(self.buttons())
        self.ok.hide()
        self.preview.setVisible(kind == hosting.PAINTNET and op is not None)
        self.preview.toggled.connect(self._again)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._timer.start()

    def activateWindow(self) -> None:
        pass

    def _hear(self, one: dict) -> None:
        part = one.get("progress", one.get("part"))
        if part is not None:
            self.bar.setRange(0, 100)
            self.bar.setValue(round(part))
            self.bar.setVisible(0 < part < 100)


def _whole(rgb: str, alpha: Optional[int]) -> int:
    value = int(rgb.lstrip("#")[:6], 16)
    if alpha is None:
        return value
    value |= alpha << 24
    return value - (1 << 32) if value >= 1 << 31 else value


@sound
class PluginSettings(HostDialog):

    def __init__(self, window, label: str, layer, op, job, waiting: list, owner=None):
        told = next(one["controls"] for one in waiting if "controls" in one)
        super().__init__(window, told["title"] or label, label, hosting.PAINTNET, layer, op, job, waiting)
        self.values, self._usual, self._fields, self._changed = {}, {}, {}, {}
        self._closing, self._asked_at = False, monotonic() if op is not None else 0.0
        plugin = owner or getattr(op, "owner", None)
        column = QVBoxLayout(self)
        column.setContentsMargins(16, 14, 16, 14)
        column.setSpacing(12)
        if plugin is not None and plugin.author:
            text = dim_label(L("Plugin by {name}", name=plugin.author))
            text.setTextFormat(Qt.TextFormat.PlainText)
            text.setWordWrap(True)
            column.addWidget(text)
        inner = self._page(told["items"])
        self._area = area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setStyleSheet("QScrollArea,QScrollArea>QWidget>QWidget#page{background:transparent;}")
        area.setWidget(inner)
        column.addWidget(area)
        self.problem = QLabel()
        self.problem.setWordWrap(True)
        self.problem.setTextFormat(Qt.TextFormat.PlainText)
        self.problem.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.problem.setStyleSheet(f"color:{COLORS['warning']};")
        self.problem.hide()
        column.addWidget(self.problem)
        self.bar = self._progress_bar()
        self.bar.setRange(0, 0)
        column.addWidget(self.bar)
        more = [QPushButton(L("Reset"))]
        more[0].clicked.connect(self._reset)
        if told.get("help") or told.get("asks_help"):
            help_ = QPushButton(L("Help"))
            help_.clicked.connect(lambda: self._help(told.get("help", "")))
            more.append(help_)
        column.addLayout(self.buttons(*more, ok=L("Export") if op is None else ""))
        self.preview.setVisible(op is not None)
        self.preview.toggled.connect(self._again)
        self.ok.clicked.disconnect()
        self.ok.clicked.connect(self._confirm)
        self.setMinimumWidth(420)
        for widget in (self, *self.findChildren(QWidget)):
            widget.ensurePolished()
        for box in inner.findChildren(QVBoxLayout):
            box.invalidate()
        inner.layout().invalidate()
        area.setFixedHeight(min(inner.layout().totalHeightForWidth(404) if inner.layout().hasHeightForWidth() else inner.sizeHint().height(),
                                round(window.screen().availableSize().height() * 0.62)) + 4)
        self._send = QTimer(self)
        self._send.setSingleShot(True)
        self._send.setInterval(25)
        self._send.timeout.connect(self._tell)
        self._timer.start()

    def _page(self, items: list) -> QWidget:
        page = QWidget()
        page.setObjectName("page")
        rows = QVBoxLayout(page)
        rows.setContentsMargins(0, 0, 6, 0)
        rows.setSpacing(10)
        for item in items:
            if item["kind"] == "tabs":
                tabs = QTabWidget()
                for one in item["pages"]:
                    inner = self._page(one["items"])
                    inner.layout().setContentsMargins(10, 10, 10, 10)
                    tabs.addTab(inner, one["label"].replace("&", "&&"))
                rows.addWidget(tabs)
                continue
            field = self._field(item)
            if field is None:
                continue
            rows.addWidget(field)
            if item.get("note") or item.get("text") and item["kind"] not in ("bool", "label", "link"):
                note = dim_label("\n".join(t for t in (item.get("text") if item["kind"] not in ("bool", "label", "link") else "", item.get("note")) if t))
                note.setTextFormat(Qt.TextFormat.PlainText)
                note.setWordWrap(True)
                rows.addWidget(note)
        rows.addStretch(1)
        return page

    def _field(self, item: dict) -> Optional[QWidget]:
        name, kind, value = item["name"], item["kind"], item["value"]
        label = item.get("label") or ""
        if kind == "label":
            text = QLabel(str(value))
            text.setTextFormat(Qt.TextFormat.PlainText)
            text.setWordWrap(True)
            if label:
                text.setText(f"{label}\n{value}")
            return text
        if kind == "link":
            address = str(value)
            button = QPushButton(item.get("text") or label or address)
            button.setAutoDefault(False)
            button.setToolTip(address)
            button.setEnabled(address.lower().startswith(("https://", "http://")))
            button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(address)))
            return button
        self.values[name], self._usual[name] = value, item["usual"]
        make = {"color": self._color, "two": self._numbers, "three": self._numbers, "ball": self._numbers, "point": self._point, "button": self._button,
                "radio": self._radio, "text": self._text, "file": self._file, "folder": self._file}.get(kind, self._simple)
        field = make(item, label, lambda v: self._set(name, v))
        field.setEnabled(not item["readonly"])
        self._fields[name] = field
        return field

    def _simple(self, item: dict, label: str, changed: Callable) -> QWidget:
        kind, low, high, value = item["kind"], item.get("low", 0), item.get("high", 100), item["value"]
        if kind == "bool":
            return field_for(Param(item["name"], Given(item.get("text") or label), value, kind="bool"), value, changed, True)
        if kind == "choice":
            return field_for(Param(item["name"], Given(label), value, kind="choice", choices=tuple((i, Given(t)) for i, t in enumerate(item["choices"]))),
                             value, changed, True)
        if high <= low:
            high = low + 1
        if kind == "angle":
            field = field_for(Param(item["name"], Given(label), value, low, high, "angle"), value, changed, True)
            self._places(field.box.box, item)
            field.put(value)
            return field
        field = field_for(Param(item["name"], Given(label), value, low, high, kind, curved=bool(item.get("curved")) and low >= 0), value, changed, True)
        self._places(field.box, item)
        field.put(value)
        return field

    @staticmethod
    def _places(box, item: dict) -> None:
        if isinstance(box, QDoubleSpinBox):
            box.setDecimals(min(6, max(0, item.get("places", 2))))
            box.setSingleStep(item.get("step") or 0.01)
            box.setFixedWidth(max(box.width(), 76))

    def _color(self, item: dict, label: str, changed: Callable) -> QWidget:
        def split(v: int) -> tuple:
            return f"#{v & 0xffffff:06x}", (v >> 24) & 255 if item["alpha"] else None
        now = list(split(item["value"]))

        def rgb(v):
            colors = {"first": self.session.first.name(), "second": self.session.second.name()}
            now[0] = colors.get(v, v)
            field.put(now[0])
            changed(_whole(*now))
        field = field_for(Param(item["name"], Given(label), now[0], kind="color"), now[0], rgb, True, lambda: (self.session.first, self.session.second))
        if not item["alpha"]:
            put = field.put
            host = field
            host.put = lambda v: put(v if isinstance(v, str) else split(v)[0])
            return host
        host = QWidget()
        host.setObjectName("bare")
        rows = QVBoxLayout(host)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(6)

        def alpha(v):
            now[1] = int(v)
            changed(_whole(*now))
        strength = NumberField(L("Opacity"), now[1], 0, 255, upright=True)
        strength.changed.connect(alpha)
        rows.addWidget(field)
        rows.addWidget(strength)

        def put_both(v: int):
            now[:] = split(v)
            field.put(now[0])
            strength.set(now[1])
        host.put = put_both
        return host

    def _numbers(self, item: dict, label: str, changed: Callable) -> QWidget:
        now, boxes = list(item["value"]), []
        host = QWidget()
        host.setObjectName("bare")
        rows = QVBoxLayout(host)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(6)
        if label:
            rows.addWidget(dim_label(label))
        for i, name in enumerate("XYZ"[:len(now)]):
            low, high = item["low"][i], item["high"][i]
            box = NumberField(name, now[i], low, high if high > low else low + 1, whole=False, upright=True)
            self._places(box.box, item)
            box.set(now[i])

            def take(v, at=i):
                now[at] = float(v)
                changed(list(now))
            box.changed.connect(take)
            boxes.append(box)
            rows.addWidget(box)

        def put(v):
            now[:] = v
            for box, one in zip(boxes, v):
                box.set(one)
        host.put = put
        return host

    def _point(self, item: dict, label: str, changed: Callable) -> QWidget:
        if any(abs(v + 1) > 1e-6 for v in item["low"]) or any(abs(v - 1) > 1e-6 for v in item["high"]):
            return self._numbers(item, label, changed)
        value = tuple(item["value"])
        return field_for(Param(item["name"], Given(label), value, kind="point"), value, lambda v: changed(list(v)), True,
                         picture=SettingsDialog._small_picture(self))

    def _button(self, item: dict, label: str, changed: Callable) -> QWidget:
        now = [item["value"]]
        button = QPushButton(item.get("button") or label or L("New pattern"))
        button.setAutoDefault(False)

        def press():
            now[0] = now[0] + 1 if now[0] < item["high"] else item["low"]
            changed(now[0])
        button.clicked.connect(press)
        button.put = lambda v: now.__setitem__(0, v)
        return button

    def _radio(self, item: dict, label: str, changed: Callable) -> QWidget:
        if len(item["choices"]) > 8:
            return self._simple({**item, "kind": "choice"}, label, changed)
        host = QWidget()
        host.setObjectName("bare")
        rows = QVBoxLayout(host)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(4)
        if label:
            rows.addWidget(dim_label(label))
        group = QButtonGroup(host)
        for i, text in enumerate(item["choices"]):
            button = QRadioButton(text.replace("&", "&&"))
            button.setChecked(i == item["value"])
            group.addButton(button, i)
            rows.addWidget(button)
        group.idClicked.connect(changed)
        host.put = lambda v: group.button(v).setChecked(True) if group.button(v) is not None else None
        return host

    def _text(self, item: dict, label: str, changed: Callable) -> QWidget:
        if not item["multi"]:
            field = field_for(Param(item["name"], Given(label), item["value"], kind="text"), item["value"], changed, True)
            line = field.findChild(QLineEdit)
            line.setMaxLength(max(1, min(item["most"], 1 << 20)))
            return field
        host = QWidget()
        host.setObjectName("bare")
        rows = QVBoxLayout(host)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(4)
        if label:
            rows.addWidget(dim_label(label))
        box = QPlainTextEdit(item["value"].replace("\r\n", "\n"))
        box.setAccessibleName(label)
        box.setFixedHeight(96)
        box.setTabChangesFocus(True)
        box.textChanged.connect(lambda: changed(box.toPlainText().replace("\n", "\r\n")))
        rows.addWidget(box)

        def put(v):
            text = v.replace("\r\n", "\n")
            if text != box.toPlainText():
                box.blockSignals(True)
                box.setPlainText(text)
                box.blockSignals(False)
        host.put = put
        return host

    def _file(self, item: dict, label: str, changed: Callable) -> QWidget:
        host = QWidget()
        host.setObjectName("bare")
        row = QHBoxLayout(host)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        name = dim_label(label)
        name.setMinimumWidth(74)
        line, button = QLineEdit(item["value"]), QPushButton("...")
        line.setAccessibleName(label)
        line.textChanged.connect(changed)
        button.setAutoDefault(False)
        button.setFixedWidth(40)

        def choose():
            if item["kind"] == "folder":
                path = QFileDialog.getExistingDirectory(self, label, line.text())
            else:
                kinds = " ".join(f"*.{t.lstrip('*.')}" for t in item["types"])
                every = L("All files") + " (*)"
                path, _kind = QFileDialog.getOpenFileName(self, label, line.text(), (f"{label} ({kinds})" + (f";;{every}" if item["all"] else "")) if kinds else every)
            if path:
                line.setText(path.replace("/", "\\"))
        button.clicked.connect(choose)
        for widget, wide in ((name, 0), (line, 1), (button, 0)):
            row.addWidget(widget, wide)
        host.put = lambda v: (line.blockSignals(True), line.setText(v), line.blockSignals(False))
        return host

    def _set(self, name: str, value) -> None:
        if self.values.get(name) != value:
            self.values[name] = self._changed[name] = value
            if not self._send.isActive():
                self._send.start()

    def _tell(self) -> None:
        if not self._changed or self._closing:
            return
        some, self._changed = self._changed, {}
        self._asked_at = monotonic() if self.op is not None else 0.0
        self.job.tell(do="set", values=some)

    def _reset(self) -> None:
        for name, value in self._usual.items():
            if self.values[name] != value and self._fields[name].isEnabled():
                self._fields[name].put(value)
                self._set(name, value)

    def _help(self, text: str) -> None:
        if not text:
            self.job.tell(do="help")
            return
        from gui.confirmation_dialog import ask_choice
        ask_choice(self, self.label, text, [], cancel_text=L("Close"))

    def _confirm(self) -> None:
        if self._closing:
            return
        self._send.stop()
        self._tell()
        self._closing = True
        self.ok.setEnabled(False)
        self._area.setEnabled(False)
        self.job.tell(do="finish", ok=True)

    def _hear(self, one: dict) -> None:
        if "state" in one:
            for name, now in one["state"].items():
                field = self._fields.get(name)
                if field is not None and name not in self._changed:
                    self.values[name] = now["value"]
                    field.put(now["value"])
                    field.setEnabled(not now["readonly"])
        elif "made" in one:
            if one["whole"]:
                self._asked_at = 0.0
            self._say("")
        elif "part" in one:
            self.bar.setRange(0, 100)
            self.bar.setValue(round(one["part"]))
        elif "trouble" in one:
            self._asked_at = 0.0
            told = one["trouble"]
            self._say(reason(told["error"], self.kind, told.get("said") or told.get("name") or ""))

    def _say(self, text: str) -> None:
        if not self._closing:
            self.ok.setEnabled(not text)
        if text != self.problem.text() or self.problem.isHidden() == bool(text):
            self.problem.setText(text)
            self.problem.setVisible(bool(text))
            self.adjustSize()

    def _look(self) -> None:
        super()._look()
        if self.ended is None:
            working = self._closing or self._asked_at > 0 and monotonic() - self._asked_at > 0.3
            if working != self.bar.isVisible():
                self.bar.setVisible(working)

    def done(self, result: int) -> None:
        self._send.stop()
        super().done(result)


__all__ = ["PluginSettings", "WorkingDialog", "reason"]
