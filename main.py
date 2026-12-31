
import os
import sys
import threading
from importlib.util import find_spec

if getattr(sys, "frozen", False):
    script_dir = os.path.dirname(sys.executable)
else:
    script_dir = os.path.dirname(os.path.abspath(__file__))

from utils import session_log
session_log.start()

os.chdir(script_dir)

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

try:
    from core.settings import prepare_data_folder
    prepare_data_folder()
except Exception as _e:
    print(f"[WARNING] Could not prepare the data folder: {_e}")

print(f"[DEBUG] Working directory: {os.getcwd()}")
print(f"[DEBUG] Platform: {sys.platform}")
print(f"[DEBUG] Frozen: {getattr(sys, 'frozen', False)}")


def tell_splash_screen():
    try:
        import tempfile
        path = os.path.join(tempfile.gettempdir(), "BeamSkinStudio_ready.signal")
        with open(path, "w") as f:
            f.write("ready")
        print(f"[DEBUG] Wrote ready signal to: {path}")
    except Exception as e:
        print(f"[DEBUG] Could not write ready signal: {e}")


def show_error_and_exit(title: str, message: str, detail: str = None):
    full_message = message
    if detail:
        full_message += f"\n\nDetails:\n{detail}"

    tell_splash_screen()
    print(f"\n[FATAL] {title}")
    print(f"        {message}")
    if detail:
        print(f"        {detail}")

    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
        _app = QApplication.instance() or QApplication(sys.argv)
        box = QMessageBox()
        box.setWindowTitle(f"BeamSkin Studio — {title}")
        box.setText(message)
        if detail:
            box.setDetailedText(detail)
        box.setIcon(QMessageBox.Critical)
        report = None
        if detail:
            box.setInformativeText("Create a report and send it to us on Discord or GitHub, so that we can fix it.")
            report = box.addButton("Create report", QMessageBox.AcceptRole)
            box.addButton(QMessageBox.Close)
        box.exec()
        if report is not None and box.clickedButton() is report:
            from core import problem_report
            problem_report.show_in_folder(problem_report.write(f"(from the error message at the start: {title})"))
    except Exception as e:
        print(f"[WARNING] show_error_and_exit: {type(e).__name__}: {e}")

    sys.exit(1)


REQUIRED_PACKAGES = {
    "PySide6":        "PySide6",
    "PIL":            "Pillow",
    "requests":       "requests",
    "numpy":          "numpy",
}

missing = [pip_name for module, pip_name in REQUIRED_PACKAGES.items() if find_spec(module) is None]

if missing:
    show_error_and_exit(
        "Missing Dependencies",
        "The following required packages are not installed:\n\n"
        + "\n".join(f"  • {p}" for p in missing)
        + "\n\nPlease run install.bat to fix this.",
    )


if sys.platform == "win32":
    try:
        import ctypes
        myappid = "BeamSkinStudio.BeamSkinStudio.Application.1.0"
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
        print("[DEBUG] Set AppUserModelID for taskbar icon")
    except Exception as e:
        print(f"[DEBUG] Failed to set AppUserModelID: {e}")


if __name__ == "__main__":

    try:
        from core.updater import finish_pending_update
        finish_pending_update(sys.argv)
    except Exception as e:
        print(f"[WARNING] finish_pending_update failed: {e}")

    try:
        from utils.single_instance import check_single_instance, release_global_lock
        import atexit

        if not check_single_instance("BeamSkinStudio"):
            show_error_and_exit(
                "Already Running",
                "BeamSkin Studio is already open.\n\n"
                "Please close the existing window before launching a new one.",
            )

        atexit.register(release_global_lock)
        print("[DEBUG] Single instance lock acquired")

    except ImportError as e:
        print(f"[WARNING] Could not import single_instance module: {e}")
        print("[WARNING] Multiple instances may run simultaneously")

    try:
        from core.updater import check_for_updates, CURRENT_VERSION, set_app_instance
        from gui.theme import COLORS as colors
    except ImportError as e:
        show_error_and_exit("Missing Core Files",
                            "A required core module could not be loaded.", str(e))

    from PySide6.QtCore import Qt, QTimer
    from gui.application import BeamSkinApplication, prepare_linux

    prepare_linux()
    app = BeamSkinApplication(sys.argv)
    app.setApplicationName("BeamSkin Studio")
    app.setApplicationDisplayName("BeamSkin Studio")
    app.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    try:
        from gui.main_window import BeamSkinStudioApp
    except ImportError as e:
        import traceback
        show_error_and_exit(
            "Missing GUI Files",
            "Could not load the main window. One or more GUI files are missing.\n\n"
            "Expected files:\n"
            "  gui/main_window.py\n"
            "  gui/state.py\n"
            "  gui/tabs/car_list.py\n"
            "  gui/tabs/generator.py\n"
            "  gui/tabs/settings.py\n"
            "  gui/tabs/howto.py\n"
            "  gui/components/navigation.py\n"
            "  gui/components/dialogs.py",
            traceback.format_exc(),
        )

    try:
        window = BeamSkinStudioApp()
    except Exception as e:
        import traceback
        show_error_and_exit(
            "Startup Error",
            "BeamSkin Studio encountered an error while starting up.",
            traceback.format_exc(),
        )

    print(f"\n[DEBUG] ========================================")
    print(f"[DEBUG] BeamSkin Studio Starting...")
    print(f"[DEBUG] Version: {CURRENT_VERSION}")
    _version = sys.getwindowsversion()[:3] if sys.platform == "win32" else (os.uname().release,)
    print(f"[DEBUG] Platform: {sys.platform} {'.'.join(map(str, _version))}")
    print(f"[DEBUG] ========================================\n")

    set_app_instance(window, colors)

    screen = app.primaryScreen().geometry()
    w, h = window.width(), window.height()
    window.move((screen.width() - w) // 2, (screen.height() - h) // 2)
    window.show()
    window.raise_()
    window.activateWindow()

    tell_splash_screen()
    QTimer.singleShot(2500, window.look_at_last_session)

    def _do_connection_check():
        from utils.connection import check_connection
        from gui.components.connection_dialog import show_connection_dialog

        def on_success():
            print("[DEBUG] Server connection: OK")
            report_tab = window.tabs.get("report")
            if report_tab and hasattr(report_tab, "_refresh_status_badge"):
                QTimer.singleShot(0, report_tab._refresh_status_badge)
                QTimer.singleShot(0, report_tab._update_cooldown_ui)

        def on_failure():
            print("[DEBUG] Server connection: FAILED — showing dialog")
            QTimer.singleShot(0, lambda: show_connection_dialog(
                window,
                on_retry=_do_connection_check,
                on_offline=_go_offline,
            ))

        check_connection(on_success=on_success, on_failure=on_failure)

    def _do_connection_check_bg():
        try:
            from utils.connection import check_connection
        except ImportError:
            print("[DEBUG] No Online page in this version")
            return

        def on_success():
            print("[DEBUG] Server connection (bg): OK")
            report_tab = window.tabs.get("report")
            if report_tab and hasattr(report_tab, "_refresh_status_badge"):
                QTimer.singleShot(0, report_tab._refresh_status_badge)
                QTimer.singleShot(0, report_tab._update_cooldown_ui)

        def on_failure():
            print("[DEBUG] Server connection (bg): FAILED")

        check_connection(on_success=on_success, on_failure=on_failure)

    def _go_offline():
        print("[DEBUG] User chose offline mode")
        report_tab = window.tabs.get("report")
        if report_tab and hasattr(report_tab, "_refresh_status_badge"):
            report_tab._refresh_status_badge()
            report_tab._update_cooldown_ui()

    def show_startup_sequence():
        print("[DEBUG] show_startup_sequence called")
        try:
            window.start_cache_upkeep()
        except Exception as e:
            print(f"[WARNING] cache upkeep not started: {type(e).__name__}: {e}")
        try:
            from core.settings import is_setup_complete
            from gui.components.dialogs import run_startup_sequence
        except Exception as e:
            import traceback
            print(f"[FATAL] show_startup_sequence import failed:\n{traceback.format_exc()}")
            return

        try:
            threading.Thread(target=_do_connection_check_bg, daemon=True).start()

            def _after_legacy_check():
                if not is_setup_complete():
                    print("[DEBUG] First-time setup not complete, showing setup wizard...")
                    QTimer.singleShot(200, window.show_setup_wizard)
                    return

                def _show_offline_dialog():
                    from gui.components.connection_dialog import show_connection_dialog
                    show_connection_dialog(
                        window,
                        on_retry=_do_connection_check,
                        on_offline=_go_offline,
                    )

                run_startup_sequence(window, show_offline_dialog_fn=_show_offline_dialog)

            window.show_legacy_migration_prompt(_after_legacy_check)

        except Exception:
            import traceback
            print(f"[FATAL] show_startup_sequence crashed:\n{traceback.format_exc()}")

    QTimer.singleShot(500, show_startup_sequence)

    print("[DEBUG] Starting main event loop...")
    print("[DEBUG] ========================================\n")

    try:
        exit_code = app.exec()
    except Exception as e:
        import traceback
        show_error_and_exit(
            "Runtime Error",
            "BeamSkin Studio crashed during runtime.",
            traceback.format_exc(),
        )
    finally:
        print("[DEBUG] Application closed")
        try:
            release_global_lock()
        except Exception:
            pass
        session_log.ended()

    sys.exit(exit_code)
