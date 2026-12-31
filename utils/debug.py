from __future__ import annotations

import re

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout,
)

from utils import session_log

_NORMAL, _BAD, _USER = QColor("#FF8C00"), QColor("#FF4444"), QColor("#6CB6FF")
_PROBLEM = re.compile(r"\[(?:WARN|WARNING|ERROR|FATAL|CRITICAL|UNCAUGHT)\]|\[NOTICE\] error|Traceback|^\S+ (?:\([^)]*\) )? {2,}|\w+(?:Error|Exception): ")
_AT_ONCE = 400_000

_window: "_DebugWindow | None" = None


class _DebugWindow(QDialog):
    def __init__(self, parent, colors: dict, on_close):
        super().__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("Debug Console")
        self.resize(1000, 640)
        self.setWindowFlags(self.windowFlags() | Qt.WindowMaximizeButtonHint | Qt.WindowMinimizeButtonHint)
        self.setStyleSheet(f"""
            QDialog {{ background:{colors.get('app_bg', '#0a0a0a')}; }}
            QLabel, QCheckBox {{ color:{colors.get('text', '#ffffff')}; background:transparent; }}
            QPushButton {{
                background:{colors.get('card_bg', '#1e1e1e')}; color:{colors.get('text', '#ffffff')};
                border:none; border-radius:6px; padding:6px 14px;
            }}
            QPushButton:hover {{ background:{colors.get('card_hover', '#2a2a2a')}; }}
            QLineEdit {{
                background:{colors.get('card_bg', '#1e1e1e')}; color:{colors.get('text', '#ffffff')};
                border:1px solid {colors.get('border', '#3a3a3a')}; border-radius:6px; padding:5px 8px;
            }}
            QPlainTextEdit {{
                background:#111111; color:#FF8C00; border:none; border-radius:8px; padding:8px;
                font-family:Consolas; font-size:13px;
            }}
        """)
        col = QVBoxLayout(self)
        col.setContentsMargins(10, 10, 10, 10)
        row = QHBoxLayout()
        title = QLabel("Debug Console")
        title.setStyleSheet("font-size:18px; font-weight:bold;")
        row.addWidget(title)
        row.addStretch()
        self._find = QLineEdit()
        self._find.setPlaceholderText("Only lines with\u2026")
        self._find.setClearButtonEnabled(True)
        self._find.setFixedWidth(200)
        self._wait = QTimer(self)
        self._wait.setSingleShot(True)
        self._wait.setInterval(250)
        self._wait.timeout.connect(self._from_the_start)
        self._find.textChanged.connect(lambda _text: self._wait.start())
        row.addWidget(self._find)
        self._only_problems = QCheckBox("Only problems")
        self._only_problems.toggled.connect(self._from_the_start)
        row.addWidget(self._only_problems)
        for text, run in (("Copy All", self._copy), ("Clear", self._clear), ("Report a Problem", self._report)):
            button = QPushButton(text)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _checked=False, r=run: r())
            row.addWidget(button)
        col.addLayout(row)
        self._text = QPlainTextEdit()
        self._text.setReadOnly(True)
        self._text.setMaximumBlockCount(20_000)
        self._text.setLineWrapMode(QPlainTextEdit.NoWrap)
        col.addWidget(self._text)

        self._position = 0
        self._first = 0
        self._from_the_start()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._more)
        self._timer.start(250)
        if on_close is not None:
            self.finished.connect(lambda _result: on_close())

    def _from_the_start(self, *_):
        self._text.clear()
        self._position = self._first
        self._more()

    def _more(self):
        self._position, new = session_log.text_since(self._position)
        if not new:
            return
        if len(new) > _AT_ONCE:
            new = new[-_AT_ONCE:].partition("\n")[2]
        bar = self._text.verticalScrollBar()
        at_end = bar.value() >= bar.maximum() - 2
        cursor = QTextCursor(self._text.document())
        cursor.movePosition(QTextCursor.End)
        cursor.beginEditBlock()
        style = QTextCharFormat()
        wanted = self._find.text().strip().lower()
        for line in new.splitlines():
            bad = bool(_PROBLEM.search(line))
            if (self._only_problems.isChecked() and not bad) or (wanted and wanted not in line.lower()):
                continue
            style.setForeground(_BAD if bad else _USER if "[USER]" in line else _NORMAL)
            cursor.insertText(line + "\n", style)
        cursor.endEditBlock()
        if at_end:
            bar.setValue(bar.maximum())

    def _copy(self):
        from core.problem_report import clean
        QApplication.clipboard().setText(clean(self._text.toPlainText()))

    def _report(self):
        from gui.components.report_dialog import open_report
        open_report(self)

    def _clear(self):
        self._first = self._position
        self._text.clear()


def toggle_debug_mode(app, colors: dict, on_close=None) -> None:
    global _window
    if _window is not None:
        _window.close()
        return

    def closed():
        global _window
        _window = None
        if on_close is not None:
            on_close()

    _window = _DebugWindow(app, colors, closed)
    _window.show()
