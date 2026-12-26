from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from core.file_ops import DEFAULT_GLOW_STRENGTH
from core.localization import t
from gui.theme import COLORS, font
from gui.widgets import ToggleSwitch

MAX_STRENGTH = 100.0

_SWITCHES = (("glow_steady", True, True),
             ("glow_paint_color", False, True),
             ("glow_see_through", False, False))

DEFAULTS = {"glow_strength": DEFAULT_GLOW_STRENGTH, **{key: new for key, new, _old in _SWITCHES}}


def _qss(color: str) -> str:
    return (f"QLabel {{ color:{COLORS[color]}; background:transparent; border:none; }}"
            f"QLabel:disabled {{ color:{COLORS.get('text_muted', COLORS['text_secondary'])}; }}")


class GlowOptions(QWidget):
    changed = Signal()

    def __init__(self, entry_qss: str, see_through: bool = False, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        self._texts = []
        self._switches = {}
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 4, 0, 0)
        col.setSpacing(6)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self._label("project.glow_strength", 11, "text", bold=True))
        self._strength = QLineEdit()
        self._strength.setFixedSize(70, 30)
        self._strength.setFont(font(11))
        self._strength.setStyleSheet(entry_qss)
        self._strength.editingFinished.connect(self._tidy_strength)
        self._strength.textChanged.connect(lambda _text: self.changed.emit())
        row.addWidget(self._strength)
        row.addWidget(self._label("project.glow_strength_hint", 10, "text_secondary"), 1)
        col.addLayout(row)

        for key, _new, _old in _SWITCHES:
            if key == "glow_see_through" and not see_through:
                continue
            row = QHBoxLayout()
            row.setSpacing(10)
            switch = ToggleSwitch()
            switch.stateChanged.connect(lambda _state: self.changed.emit())
            row.addWidget(switch, 0, Qt.AlignVCenter)
            text = QVBoxLayout()
            text.setSpacing(0)
            text.addWidget(self._label(f"project.{key}", 11, "text", bold=True))
            text.addWidget(self._label(f"project.{key}_hint", 10, "text_secondary"))
            row.addLayout(text, 1)
            col.addLayout(row)
            self._switches[key] = switch
        self.set_values({})

    def _label(self, key: str, size: int, color: str, bold: bool = False) -> QLabel:
        label = QLabel(t(key))
        label.setFont(font(size, "bold") if bold else font(size))
        label.setStyleSheet(_qss(color))
        label.setWordWrap(not bold)
        self._texts.append((label, key))
        return label

    def retranslate(self) -> None:
        for label, key in self._texts:
            label.setText(t(key))

    def _read_strength(self) -> float | None:
        try:
            value = float(self._strength.text().strip().replace(",", "."))
        except ValueError:
            return None
        return min(max(value, 0.0), MAX_STRENGTH) if value == value else None

    def _tidy_strength(self) -> None:
        value = self._read_strength()
        self._strength.setText(f"{DEFAULT_GLOW_STRENGTH if value is None else value:g}")

    def values(self) -> dict:
        value = self._read_strength()
        value = float(DEFAULT_GLOW_STRENGTH) if value is None else value
        return {"glow_strength": int(value) if value == int(value) else value,
                **{key: switch.isChecked() for key, switch in self._switches.items()}}

    def set_values(self, data: dict, from_project: bool = False) -> None:
        try:
            strength = float(data.get("glow_strength", DEFAULT_GLOW_STRENGTH))
        except (TypeError, ValueError):
            strength = DEFAULT_GLOW_STRENGTH
        self._strength.setText(f"{strength:g}")
        for key, new, old in _SWITCHES:
            if key in self._switches:
                self._switches[key].setChecked(bool(data.get(key, old if from_project else new)))
