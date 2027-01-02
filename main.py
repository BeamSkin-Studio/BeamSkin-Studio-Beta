
import os
import sys

if len(sys.argv) > 1 and sys.argv[1].startswith("--start-"):
    from utils import start_watch
    sys.exit(start_watch.run(sys.argv[1:]))

from importlib.util import find_spec

if getattr(sys, "frozen", False):
    script_dir = os.path.dirname(sys.executable)
else:
    script_dir = os.path.dirname(os.path.abspath(__file__))

from utils import session_log
session_log.start()

from utils import start_watch
start_watch.begin()

from utils import packed
if packed.appimage():
    script_dir = os.path.expanduser("~")
try:
    os.chdir(script_dir)
except OSError as _e:
    print(f"[WARNING] Could not go to {script_dir}: {_e}")

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

try:
    from core.settings import prepare_data_folder
    prepare_data_folder()
except Exception as _e:
    print(f"[WARNING] Could not prepare the data folder: {_e}")

print(f"[DEBUG] Working directory: {os.getcwd()}")
print(f"[DEBUG] Platform: {sys.platform}")
print(f"[DEBUG] Frozen: {getattr(sys, 'frozen', False)}")
print(f"[DEBUG] One file: {packed.one_file() or 'no'}")


def show_error_and_exit(title: str, message: str, detail: str = None):
    session_log.no_window_expected()
    print(f"\n[FATAL] {title}")
    print(f"        {message}")
    if sys.exc_info()[1] is not None:
        session_log.note_error(sys.exc_info()[1])

    if detail:
        start_watch.give_up(title)
        sys.exit(1)

    start_watch.tell(start_watch.OVER)
    start_watch.tell_splash_screen()
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
        _app = QApplication.instance() or QApplication(sys.argv)
        box = QMessageBox()
        box.setWindowTitle(f"BeamSkin Studio — {title}")
        box.setText(message)
        box.setIcon(QMessageBox.Critical)
        box.exec()
    except Exception as e:
        print(f"[WARNING] show_error_and_exit: {type(e).__name__}: {e}")
        start_watch.message(f"BeamSkin Studio — {title}", message)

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


def run():
    global app, window

    try:
        from core.updater import finish_pending_update
        finish_pending_update(sys.argv)
        start_watch.tell(start_watch.STEP)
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

    start_watch.tell_splash_screen()
    start_watch.tell(start_watch.SHOWN)
    QTimer.singleShot(start_watch.UP_AFTER_S * 1000, lambda: start_watch.tell(start_watch.UP))
    QTimer.singleShot(2500, window.look_at_last_session)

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
            def _after_legacy_check():
                if not is_setup_complete():
                    print("[DEBUG] First-time setup not complete, showing setup wizard...")
                    QTimer.singleShot(200, window.show_setup_wizard)
                    return

                run_startup_sequence(window)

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
        start_watch.tell(start_watch.OVER)
        try:
            release_global_lock()
        except Exception:
            pass
        session_log.ended()

    sys.exit(exit_code)


if __name__ == "__main__":
    try:
        run()
    except Exception:
        import traceback
        show_error_and_exit("Startup Error", "BeamSkin Studio encountered an error while starting up.", traceback.format_exc())

