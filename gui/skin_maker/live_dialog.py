from __future__ import annotations

from PySide6.QtCore import QEventLoop
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QPushButton

from core.skin_maker.work import sharing
from gui.skin_maker.kit import COLORS, L, window_style


class LiveDialog(QDialog):
    def __init__(self, window, title: str):
        super().__init__(window)
        self.window_, self.session = window, window.session
        self.setWindowTitle(title)
        self.setStyleSheet(window_style() + f"QDialog{{background:{COLORS['frame_bg']};}}")

    def buttons(self, *more, ok: str = "") -> QHBoxLayout:
        row = QHBoxLayout()
        self.preview = QCheckBox(L("Preview"))
        self.preview.setChecked(True)
        row.addWidget(self.preview)
        row.addStretch(1)
        cancel, self.ok = QPushButton(L("Cancel")), QPushButton(ok or L("Apply"))
        self.ok.setObjectName("accent")
        cancel.clicked.connect(self.reject)
        self.ok.clicked.connect(self.accept)
        for button in (*more, cancel, self.ok):
            button.setAutoDefault(False)
            row.addWidget(button)
        self.ok.setDefault(True)
        return row

    def ask(self) -> bool:
        loop = QEventLoop(self)
        self.finished.connect(loop.quit)
        self.window_.wait_for(self, True)
        try:
            self.show()
            self.activateWindow()
            with sharing():
                loop.exec()
        finally:
            self.window_.wait_for(self, False)
        return self.result() == QDialog.DialogCode.Accepted
