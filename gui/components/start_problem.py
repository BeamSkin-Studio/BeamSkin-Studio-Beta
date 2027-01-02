from __future__ import annotations

import os
import sys

from utils import packed, session_log, start_watch


def run(how: str, code: str = "", title: str = "") -> None:
    answer = _ask_to_wait() if how == "slow" else _report(how, code, title)
    session_log.ended()
    os._exit(answer)


def _start_qt() -> None:
    global _app
    from PySide6.QtWidgets import QApplication
    from gui.application import BeamSkinApplication, prepare_linux
    from gui.icon_helper import set_window_icon
    from gui.theme import font
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BeamSkinStudio.BeamSkinStudio.Application.1.0")
    prepare_linux()
    _app = QApplication.instance() or BeamSkinApplication(sys.argv[:1])
    _app.setFont(font(10))
    _app.setApplicationName("BeamSkin Studio")
    _app.setApplicationDisplayName("BeamSkin Studio")
    set_window_icon(_app)


def _in_front(dialog) -> None:
    start_watch.tell_splash_screen()
    os.write(1, f"{start_watch.VISIBLE}\n".encode())
    dialog.raise_()
    dialog.activateWindow()
    if sys.platform == "win32":
        import ctypes
        place = ctypes.windll.user32.SetWindowPos
        for where in (-1, -2):
            place(ctypes.c_void_p(int(dialog.winId())), ctypes.c_void_p(where), 0, 0, 0, 0, 0x1 | 0x2 | 0x10)


def _show(dialog) -> None:
    from PySide6.QtCore import QTimer
    QTimer.singleShot(0, lambda: _in_front(dialog))
    dialog.exec()


def _ask_to_wait() -> int:
    _start_qt()
    from core.localization import t
    from gui.confirmation_dialog import ChoiceDialog
    text = start_watch.texts()
    dialog = ChoiceDialog(
        None, text("slow_title"), text("slow"), [("report", t("start_problem.close_and_report", default="Close and report"))],
        kind="warning", cancel_text=t("start_problem.keep_waiting", default="Keep waiting"))
    _show(dialog)
    return start_watch.REPORT_IT if dialog.choice == "report" else start_watch.DONE


def _report(how: str, code: str, title: str) -> int:
    session_log.start()
    print(session_log.ONLY_HELP)
    session_log.tidy_up()
    _start_qt()
    from gui.components.report_dialog import ReportDialog
    dialog = ReportDialog(None, [], start=(how, code, title))
    _show(dialog)
    if dialog.try_again:
        packed.launch_detached(packed.command())
    return start_watch.DONE
