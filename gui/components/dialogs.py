from __future__ import annotations
from typing import Callable, Optional

from PySide6.QtCore    import QTimer
from PySide6.QtWidgets import QWidget

from gui.widgets import notify


def run_startup_sequence(
    parent: QWidget,
    show_offline_dialog_fn: Optional[Callable] = None,
) -> None:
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
        QTimer.singleShot(100, _step3_offline)

    def _step3_offline():
        try:
            from utils import connection as _conn
            if not _conn.is_online:
                print("[DEBUG] run_startup_sequence: offline detected")
                if show_offline_dialog_fn:
                    show_offline_dialog_fn()
        except Exception as e:
            print(f"[DEBUG] run_startup_sequence: offline check skipped: {e}")

    QTimer.singleShot(300, _step1_update_check)


def show_notification(
    parent: QWidget,
    message: str,
    type: str = "info",
    duration: int = 3000,
) -> None:
    notify(parent, message, kind=type, duration=duration)


