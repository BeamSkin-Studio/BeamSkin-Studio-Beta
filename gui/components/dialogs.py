from __future__ import annotations

from PySide6.QtCore    import QTimer
from PySide6.QtWidgets import QWidget

from gui.widgets import notify


def run_startup_sequence(parent: QWidget) -> None:
    def _step1_update_check():
        try:
            from core.updater import check_for_updates
            check_for_updates(on_done=_step2_changelog)
        except Exception as e:
            print(f"[ERROR] check_for_updates raised: {e}")
            QTimer.singleShot(100, _step2_changelog)

    def _step2_changelog():
        try:
            from gui.components.changelog_dialog import show_changelog_if_needed
            from core.updater import CURRENT_VERSION
            show_changelog_if_needed(parent, CURRENT_VERSION)
        except Exception as e:
            print(f"[ERROR] show_changelog_if_needed raised: {e}")

    QTimer.singleShot(300, _step1_update_check)


def show_notification(
    parent: QWidget,
    message: str,
    type: str = "info",
    duration: int = 3000,
) -> None:
    notify(parent, message, kind=type, duration=duration)


