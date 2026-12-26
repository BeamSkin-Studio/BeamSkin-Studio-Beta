import os
import sys

from PySide6.QtCore import QEvent
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication


def prepare_linux() -> None:
    if not sys.platform.startswith("linux"):
        return
    if os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb;wayland")
    QFont.insertSubstitutions("Segoe UI", [
        "Selawik", "Ubuntu Sans", "Ubuntu", "Cantarell", "Noto Sans", "Adwaita Sans", "Inter",
        "Liberation Sans", "DejaVu Sans"])
    QFont.insertSubstitutions("Consolas", [
        "Inconsolata", "Ubuntu Sans Mono", "Ubuntu Mono", "Noto Sans Mono", "Liberation Mono",
        "DejaVu Sans Mono"])


class BeamSkinApplication(QApplication):

    def __init__(self, argv):
        super().__init__(argv)
        if sys.platform.startswith("linux"):
            from gui.theme import font
            self.setFont(font(10))

    def event(self, event):
        if event.type() == QEvent.Quit:
            for w in QApplication.topLevelWidgets():
                prepare = getattr(w, "prepare_quit", None)
                if callable(prepare):
                    try:
                        prepare()
                    except Exception as e:
                        print(f"[WARNING] prepare_quit: {type(e).__name__}: {e}")
        return super().event(event)
