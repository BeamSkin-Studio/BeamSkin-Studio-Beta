
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import webbrowser
from importlib.util import find_spec

def _ensure_pyside6() -> None:
    if find_spec("PySide6") is None:
        print("[LAUNCHER] PySide6 not found — attempting pip install …")
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "PySide6", "--quiet"]
        )
        print("[LAUNCHER] PySide6 installed — restarting launcher …")
        sys.exit(subprocess.call([sys.executable, *sys.argv]))


_ensure_pyside6()

script_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(script_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

_REQUIRED = [
    ("PySide6",   "PySide6"),
    ("Pillow",    "PIL"),
    ("requests",  "requests"),
    ("numpy",     "numpy"),
]

_OPTIONAL = [
    ("wgpu",      "wgpu"),
    ("msgpack",   "msgpack"),
    ("zstandard", "zstandard"),
]
_PIP_SPECS = {
    "numpy":     "numpy>=1.24",
    "wgpu":      "wgpu>=0.32,<0.33",
    "msgpack":   "msgpack>=1.0",
    "zstandard": "zstandard>=0.21",
}
_ALL_PACKAGES = _REQUIRED + _OPTIONAL
_OPTIONAL_NAMES = {p for p, _ in _OPTIONAL}

READY_SIGNAL     = os.path.join(tempfile.gettempdir(), "BeamSkinStudio_ready.signal")
POLL_INTERVAL_MS = 40
SPLASH_LIMIT_S   = 30
HELP_LIMIT_S     = 8

_FAILED_NOTE     = os.path.join(tempfile.gettempdir(), "BeamSkinStudio_optional_failed.txt")
_FAILED_NOTE_AGE = 7 * 24 * 3600


def _failed_before() -> set:
    try:
        if time.time() - os.path.getmtime(_FAILED_NOTE) > _FAILED_NOTE_AGE:
            return set()
        with open(_FAILED_NOTE, encoding="utf-8") as f:
            lines = f.read().splitlines()
        return set(lines[1:]) if lines and lines[0] == sys.version else set()
    except OSError:
        return set()


def _note_failed(names: set) -> None:
    try:
        with open(_FAILED_NOTE, "w", encoding="utf-8") as f:
            f.write("\n".join([sys.version, *sorted(names)]))
    except OSError as exc:
        print(f"[LAUNCHER] Could not write {_FAILED_NOTE}: {exc}")


def _missing_packages() -> list:
    missing = [pkg for pkg, module in _ALL_PACKAGES if find_spec(module) is None]
    if any(pkg in _OPTIONAL_NAMES for pkg in missing):
        failed = _failed_before()
        missing = [pkg for pkg in missing if pkg not in failed]
    return missing


def _find_main_py() -> str:
    for folder in (parent_dir, script_dir):
        path = os.path.join(folder, "main.py")
        if os.path.exists(path):
            return path
    return ""


def _windowed_python() -> str:
    exe = sys.executable
    if sys.platform == "win32" and os.path.basename(exe).lower() == "python.exe":
        windowed = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.exists(windowed):
            return windowed
    return exe


def _start_main_app(main_py: str) -> subprocess.Popen:
    try:
        os.remove(READY_SIGNAL)
    except OSError:
        pass
    options = {}
    if sys.platform == "win32":
        options["creationflags"] = subprocess.CREATE_NO_WINDOW
    else:
        options.update(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return subprocess.Popen([_windowed_python(), main_py], cwd=os.path.dirname(main_py), **options)


_missing  = _missing_packages()
_main_py  = _find_main_py()
_main_app = None
if __name__ == "__main__" and _main_py and not _missing:
    _main_app = _start_main_app(_main_py)

try:
    from PySide6.QtCore import Qt, QThread, Signal, QObject, QTimer
    from PySide6.QtGui  import QFont, QPixmap
    from PySide6.QtWidgets import (
        QApplication, QWidget, QFrame, QLabel, QVBoxLayout, QPushButton, QProgressBar,
    )
    from gui.theme import COLORS
except ImportError as exc:
    if _main_app is None:
        raise
    print(f"[LAUNCHER] no splash screen: {exc}")
    sys.exit(0)


class _InstallSignals(QObject):
    progress = Signal(str, float)
    finished = Signal(bool, str)


class _InstallWorker(QThread):
    def __init__(self, missing: list):
        super().__init__()
        self.signals  = _InstallSignals()
        self._missing = missing

    def run(self):
        try:
            missing = self._missing
            failed  = set()
            total   = len(missing) + 1
            step    = 0

            self.signals.progress.emit("Updating pip…", step / total)
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "--upgrade",
                 "pip", "--quiet"],
                capture_output=True,
                creationflags=(subprocess.CREATE_NO_WINDOW
                               if sys.platform == "win32" else 0),
            )
            step += 1

            for pkg_name in missing:
                self.signals.progress.emit(f"Installing {pkg_name}…",
                                           step / total)
                result = subprocess.run(
                    [sys.executable, "-m", "pip", "install",
                     "--upgrade", _PIP_SPECS.get(pkg_name, pkg_name), "--quiet"],
                    capture_output=True,
                    creationflags=(subprocess.CREATE_NO_WINDOW
                                   if sys.platform == "win32" else 0),
                )
                if result.returncode != 0 and pkg_name in _OPTIONAL_NAMES:
                    print(f"[LAUNCHER] Optional package {pkg_name} failed to "
                          f"install — continuing without it")
                    failed.add(pkg_name)
                    step += 1
                    continue
                if result.returncode != 0:
                    raise RuntimeError(
                        f"pip install {pkg_name} failed:\n"
                        + result.stderr.decode(errors="replace")
                    )
                step += 1

            if failed:
                _note_failed(failed | _failed_before())
            self.signals.progress.emit("All dependencies installed!", 1.0)
            self.signals.finished.emit(True, "")

        except Exception as exc:
            self.signals.finished.emit(False, str(exc))


class SplashWindow(QWidget):

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(640, 420)
        self._center()
        self._build_ui()


    def _build_ui(self):
        card = QFrame(self)
        card.setGeometry(0, 0, 640, 420)
        card.setStyleSheet(f"""
            QFrame {{
                background-color: {COLORS['frame_bg']};
                border-radius: 16px;
                border: 1px solid {COLORS['border']};
            }}
        """)

        col = QVBoxLayout(card)
        col.setContentsMargins(48, 40, 48, 36)
        col.setSpacing(0)
        col.setAlignment(Qt.AlignCenter)

        self._logo_lbl = QLabel()
        self._logo_lbl.setAlignment(Qt.AlignCenter)
        self._logo_lbl.setStyleSheet("background:transparent;border:none;")
        self._try_load_logo()
        col.addWidget(self._logo_lbl)
        col.addSpacing(20)

        title = QLabel("BeamSkin Studio")
        title.setFont(self._font(26, bold=True))
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(
            f"color:{COLORS['accent']};background:transparent;border:none;"
        )
        col.addWidget(title)
        col.addSpacing(6)

        sub = QLabel("Professional Skin Modding Tool for BeamNG.drive")
        sub.setFont(self._font(12))
        sub.setAlignment(Qt.AlignCenter)
        sub.setStyleSheet(
            f"color:{COLORS['text_secondary']};background:transparent;border:none;"
        )
        col.addWidget(sub)
        col.addSpacing(32)

        self._status = QLabel("Initialising…")
        self._status.setFont(self._font(13))
        self._status.setAlignment(Qt.AlignCenter)
        self._status.setStyleSheet(
            f"color:{COLORS['text']};background:transparent;border:none;"
        )
        col.addWidget(self._status)
        col.addSpacing(14)

        self._bar = QProgressBar()
        self._bar.setRange(0, 1000)
        self._bar.setValue(0)
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(8)
        self._bar.setStyleSheet(f"""
            QProgressBar {{
                background-color: {COLORS['card_bg']};
                border-radius: 4px;
                border: none;
            }}
            QProgressBar::chunk {{
                background-color: {COLORS['accent']};
                border-radius: 4px;
            }}
        """)
        col.addWidget(self._bar)
        col.addSpacing(28)

        self._action_btn = QPushButton("")
        self._action_btn.setFixedHeight(42)
        self._action_btn.setVisible(False)
        self._action_btn.setFont(self._font(13, bold=True))
        self._action_btn.setCursor(Qt.PointingHandCursor)
        col.addWidget(self._action_btn)

        ver_lbl = QLabel("Loading…")
        ver_lbl.setFont(self._font(10))
        ver_lbl.setAlignment(Qt.AlignCenter)
        ver_lbl.setObjectName("ver_lbl")
        ver_lbl.setStyleSheet(
            f"color:{COLORS['text_secondary']};background:transparent;border:none;"
        )
        col.addWidget(ver_lbl)
        self._ver_lbl = ver_lbl


    @staticmethod
    def _font(size: int, bold: bool = False) -> QFont:
        f = QFont("Segoe UI", size)
        if bold:
            f.setBold(True)
        return f

    def _try_load_logo(self):
        logo_path = next((path for path in (
            os.path.join(folder, "gui", "Icons", name)
            for name in ("BeamSkin_Studio_White_small.png", "BeamSkin_Studio_White.png")
            for folder in (parent_dir, script_dir)
        ) if os.path.exists(path)), "")

        if logo_path:
            px = QPixmap(logo_path).scaled(
                160, 160, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            self._logo_lbl.setPixmap(px)
        else:
            self._logo_lbl.setText("🎨")
            self._logo_lbl.setFont(self._font(56))
            self._logo_lbl.setStyleSheet(
                f"color:{COLORS['accent']};background:transparent;border:none;"
            )

    def _center(self):
        screen = QApplication.primaryScreen().geometry()
        self.move(
            (screen.width()  - self.width())  // 2,
            (screen.height() - self.height()) // 2,
        )


    def set_status(self, message: str, progress: float = None):
        self._status.setText(message)
        if progress is not None:
            self._bar.setValue(int(progress * 1000))
        QApplication.processEvents()

    def set_version(self, text: str):
        self._ver_lbl.setText(text)

    def show_error(self, message: str, button_text: str = "Close",
                   on_click=None):
        self._status.setStyleSheet(
            f"color:{COLORS['error']};background:transparent;border:none;"
        )
        self._status.setText(message)
        self._bar.setValue(0)
        self._action_btn.setText(button_text)
        self._action_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLORS['error']};
                color: white;
                border-radius: 8px;
                border: none;
                font-size: 13px;
                font-weight: bold;
            }}
            QPushButton:hover {{ background-color: #DC2626; }}
        """)
        if on_click:
            try:
                self._action_btn.clicked.disconnect()
            except RuntimeError:
                pass
            self._action_btn.clicked.connect(on_click)
        self._action_btn.setVisible(True)
        QApplication.processEvents()

    def show_choice(self, message: str,
                    yes_text: str, no_text: str,
                    on_yes=None, on_no=None):
        self._status.setStyleSheet(
            f"color:{COLORS['text']};background:transparent;border:none;"
        )
        self._status.setText(message)
        self._bar.setValue(0)

        self._action_btn.setText(yes_text)
        self._action_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLORS['accent']};
                color: white;
                border-radius: 8px;
                border: none;
                font-size: 13px;
                font-weight: bold;
            }}
            QPushButton:hover {{ background-color: {COLORS['accent_hover']}; }}
        """)
        if on_yes:
            try:
                self._action_btn.clicked.disconnect()
            except RuntimeError:
                pass
            self._action_btn.clicked.connect(on_yes)
        self._action_btn.setVisible(True)

        if not hasattr(self, "_no_btn"):
            self._no_btn = QPushButton(no_text)
            self._no_btn.setFixedHeight(42)
            self._no_btn.setFont(self._font(13))
            self._no_btn.setCursor(Qt.PointingHandCursor)
            self._no_btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: transparent;
                    color: {COLORS['text_secondary']};
                    border-radius: 8px;
                    border: 1px solid {COLORS['border']};
                    font-size: 13px;
                }}
                QPushButton:hover {{
                    background-color: {COLORS['card_bg']};
                    color: {COLORS['text']};
                }}
            """)
            layout = self._action_btn.parent().layout()
            idx = layout.indexOf(self._action_btn)
            layout.insertWidget(idx + 1, self._no_btn)
        else:
            self._no_btn.setText(no_text)
            try:
                self._no_btn.clicked.disconnect()
            except RuntimeError:
                pass
            self._no_btn.setVisible(True)

        if on_no:
            self._no_btn.clicked.connect(on_no)

        QApplication.processEvents()

    def hide_buttons(self):
        self._action_btn.setVisible(False)
        if hasattr(self, "_no_btn"):
            self._no_btn.setVisible(False)


class _SplashCloser(QObject):

    def __init__(self, splash: SplashWindow, main_app: subprocess.Popen):
        super().__init__(splash)
        self._splash   = splash
        self._main_app = main_app
        self._give_up  = time.monotonic() + SPLASH_LIMIT_S
        self._crashed  = False
        self._timer = QTimer(self)
        self._timer.setInterval(POLL_INTERVAL_MS)
        self._timer.timeout.connect(self._look)
        self._timer.start()

    def _offer_report(self, code: int):
        def report():
            try:
                sys.path.insert(0, os.path.dirname(_main_py))
                from core import problem_report
                path = problem_report.write(f"(the app ended while it was starting, exit code {code})")
                problem_report.show_in_folder(path)
                self._splash.show_choice(f"Saved: {os.path.basename(path)}\nPlease send it to us on Discord or GitHub.",
                                         "Open Discord", "Close",
                                         lambda: webbrowser.open("https://discord.gg/mbr3YxZzrr"), QApplication.quit)
            except Exception as e:
                print(f"[LAUNCHER] no report: {type(e).__name__}: {e}")
                self._splash.show_error(f"The report couldn't be created: {e}", "Close", QApplication.quit)

        self._splash._bar.hide()
        self._splash.setFixedHeight(490)
        self._splash.findChild(QFrame).setFixedHeight(490)
        self._splash.show_choice("BeamSkin Studio could not start. Run install.bat to repair it,\n"
                                 "or create a report and send it to us." if sys.platform == "win32" else
                                 "BeamSkin Studio could not start. Run install_linux.sh to repair it,\n"
                                 "or create a report and send it to us.",
                                 "Create report", "Close", report, QApplication.quit)

    def _look(self):
        if os.path.exists(READY_SIGNAL):
            try:
                os.remove(READY_SIGNAL)
            except OSError:
                pass
            code = 0
        elif self._main_app.poll() is not None:
            code = self._main_app.returncode
            if code:
                if not self._crashed:
                    print(f"[LAUNCHER] main.py ended before its window was shown (exit code {code})")
                    self._crashed, self._give_up = True, time.monotonic() + HELP_LIMIT_S
                elif time.monotonic() > self._give_up:
                    self._timer.stop()
                    self._offer_report(code)
                return
        elif time.monotonic() > self._give_up:
            code = 0
        else:
            return
        self._timer.stop()
        QApplication.exit(code)


def _launch_main_app(splash: SplashWindow):
    global _main_app
    if not _main_py:
        splash.show_error(
            "main.py not found — check your installation.",
            "Close",
            QApplication.quit,
        )
        return
    if _main_app is None:
        _main_app = _start_main_app(_main_py)
    _SplashCloser(splash, _main_app)


def main():
    app = QApplication(sys.argv)

    splash = SplashWindow()

    for folder in (script_dir, parent_dir):
        try:
            with open(os.path.join(folder, "version.txt"), encoding="utf-8") as f:
                splash.set_version(f"v{f.read().strip()}")
            break
        except OSError:
            continue

    if _missing and _main_py:
        worker = _InstallWorker(_missing)

        def on_finished(success: bool, error_msg: str):
            if not success:
                splash.show_error(
                    f"Setup failed: {error_msg}",
                    "Close",
                    QApplication.quit,
                )
                return
            splash.set_status("Launching BeamSkin Studio…", 1.0)
            _launch_main_app(splash)

        worker.signals.progress.connect(splash.set_status)
        worker.signals.finished.connect(on_finished)
        worker.start()
        splash.show()
    else:
        splash.set_status("Launching BeamSkin Studio…", 1.0)
        splash.show()
        _launch_main_app(splash)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
