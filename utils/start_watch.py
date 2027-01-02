from __future__ import annotations

import os
import queue
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import time

from utils import packed

WATCH, HELP, WINDOW = "--start-watch", "--start-help", "--start-window"

SHOWN, UP, OVER, FAILED, STEP = "shown", "up", "over", "failed", "step"
UP_AFTER_S = 10

CRASHED, FROZEN = "crashed", "frozen"

_SLOW_S = 40
_SLOW_AGAIN_S = 120
_WINDOW_S = 30

DONE, REPORT_IT, _STOPPED = 0, 10, -1
VISIBLE = "window is visible"

DISCORD = "https://discord.gg/mbr3YxZzrr"


_watcher = _told_last = None


def begin() -> None:
    global _watcher
    try:
        _watcher = packed.start_part([WATCH, str(os.getpid())], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        print(f"[WARNING] start_watch: nobody watches this start: {type(e).__name__}: {e}")


def tell(what: str) -> None:
    global _watcher
    if _watcher is None:
        return
    try:
        _watcher.stdin.write(what.encode("utf-8", "replace").replace(b"\n", b" ") + b"\n")
        _watcher.stdin.flush()
        if what in (UP, OVER):
            _watcher.stdin.close()
    except (OSError, ValueError) as e:
        print(f"[DEBUG] start_watch: the watcher is gone: {e}")
        what = OVER
    if what in (UP, OVER):
        threading.Thread(target=_watcher.wait, name="start-watch", daemon=True).start()
        _watcher = None


def give_up(title: str) -> None:
    global _watcher, _told_last
    if _watcher is not None and _watcher.poll() is None:
        tell(f"{FAILED} {title}")
        _watcher, _told_last = None, _watcher
    else:
        _start_help(FAILED, 1, title)


def tell_splash_screen() -> None:
    try:
        path = os.path.join(tempfile.gettempdir(), "BeamSkinStudio_ready.signal")
        with open(path, "w") as f:
            f.write("ready")
        print(f"[DEBUG] Wrote ready signal to: {path}")
    except Exception as e:
        print(f"[DEBUG] Could not write ready signal: {e}")


def run(arguments: list) -> int:
    kind, *more = arguments
    if kind == WATCH:
        _watch(int(more[0]))
    elif kind == HELP:
        _help(*more)
    elif kind == WINDOW:
        from gui.components import start_problem
        start_problem.run(*more)
    return 0


def _start_help(how: str, code, title: str = "") -> None:
    packed.launch_detached([*packed.command(), HELP, how, str(code), title])


class _App:

    def __init__(self, pid: int):
        self._pid = pid
        self._handle = None
        if sys.platform == "win32":
            import ctypes
            self._kernel = ctypes.WinDLL("kernel32")
            self._kernel.OpenProcess.restype = ctypes.c_void_p
            self._handle = self._kernel.OpenProcess(0x100000 | 0x1000 | 0x1, False, pid)

    def code(self):
        if not self._handle:
            return ""
        import ctypes
        code = ctypes.c_ulong()
        handle = ctypes.c_void_p(self._handle)
        self._kernel.WaitForSingleObject(handle, 10_000)
        return code.value if self._kernel.GetExitCodeProcess(handle, ctypes.byref(code)) and code.value != 259 else ""

    def end(self) -> None:
        try:
            if self._handle:
                import ctypes
                self._kernel.TerminateProcess(ctypes.c_void_p(self._handle), 1)
            else:
                import signal
                os.kill(self._pid, signal.SIGKILL)
        except OSError:
            pass


def _watch(pid: int) -> None:
    app, told = _App(pid), queue.Queue()

    def read():
        for line in sys.stdin.buffer:
            told.put(line.decode("utf-8", "replace").strip())
        told.put(None)

    threading.Thread(target=read, daemon=True).start()
    how, title, waited, limit = CRASHED, "", 0, _SLOW_S
    while True:
        try:
            word = told.get(timeout=1)
        except queue.Empty:
            waited += 1
            if how != CRASHED and waited > 5:
                app.end()
            if waited < limit or how != CRASHED:
                continue
            if _is_slow(lambda: not told.empty()):
                how = FROZEN
                app.end()
            waited, limit = 0, _SLOW_AGAIN_S
            continue
        if word in (UP, OVER):
            return
        if word is None:
            break
        if word.startswith(FAILED):
            how, title = FAILED, word[len(FAILED):].strip()
        waited, limit = 0, _SLOW_S
    code = app.code()
    if code != 0 or how != CRASHED:
        _start_help(how, code, title)


def _window(arguments: list, needless=lambda: False):
    try:
        window = packed.start_part([WINDOW, *arguments], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None
    visible = threading.Event()

    def read():
        for line in window.stdout:
            if VISIBLE.encode() in line:
                visible.set()

    threading.Thread(target=read, daemon=True).start()
    waited = 0
    while window.poll() is None:
        time.sleep(0.1)
        waited += 0.1
        if needless() or (waited > _WINDOW_S and not visible.is_set()):
            window.kill()
            window.wait()
            return _STOPPED if needless() else None
    return window.returncode if window.returncode in (DONE, REPORT_IT) else None


def _is_slow(needless) -> bool:
    answer = _window(["slow"], needless)
    if answer is None:
        text = texts()
        answer = _ask(text("slow_title"), f"{text('slow')}\n\n{text('slow_question')}")
        return bool(answer) and not needless()
    return answer == REPORT_IT


def _help(how: str, code: str = "", title: str = "") -> None:
    tell_splash_screen()
    if _window([how, code, title]) is None:
        _help_plainly(how, code, title)


_ENGLISH = {
    "title": "BeamSkin Studio couldn\u2019t start",
    "crashed": "It closed by itself before it was ready.",
    "failed": "An error stopped it.",
    "frozen": "It stopped responding and was closed.",
    "advice": "Try it again first. If it still doesn\u2019t start, create a report and send it to us on Discord or GitHub, so that we can fix it.",
    "advice_install": "Running {file} again can also repair it.",
    "slow_title": "BeamSkin Studio is taking a long time to start",
    "slow": "It may just be busy, for example while an antivirus program checks it. Keep waiting, or close it and report the problem.",
    "slow_question": "Close it and report the problem?",
    "create": "Create a report now? It is a .zip file with the log and details about your computer. Nothing is sent until you share it.",
    "ready": "Your report is ready: {file}\n\nSend it to us on Discord or GitHub, and write what you did before. Open Discord now?",
}


def texts():
    try:
        from core.localization import t
    except Exception:
        def t(key, default="", **names):
            return default.format(**names) if names else default
    return lambda key, **names: t(f"start_problem.{key}", default=_ENGLISH[key], **names)


def guidance(how: str) -> str:
    text = texts()
    lines = [text(how if how in (CRASHED, FAILED, FROZEN) else CRASHED), text("advice")]
    if not packed.one_file():
        lines.append(text("advice_install", file="install.bat" if sys.platform == "win32" else "install_linux.sh"))
    return " ".join(lines)


_CODES = {0xC0000005: "access violation", 0xC0000409: "stopped itself because of a serious error", 0xC0000374: "damaged memory",
          0xC00000FD: "stack overflow", 0xC0000135: "a .dll is missing", 0xC0000139: "a .dll of another version", 0xC000001D: "the processor lacks an instruction",
          0xC000013A: "ended from a console", 3: "stopped itself with abort()"}


def describe(how: str, code: str = "", title: str = "") -> str:
    what = {FAILED: f"An error ended it: {title}", FROZEN: "It did not respond, and the user closed it."}.get(
        how, f"It crashed, or was ended from outside, before its window had worked for {UP_AFTER_S} seconds.")
    if code.isdigit() and how == CRASHED:
        number = int(code)
        what += f" Exit code {number if number < 1000 else hex(number).upper().replace('0X', '0x')}"
        what += f" ({_CODES[number]})." if number in _CODES else "."
    return what


def _wrapped(text: str) -> str:
    return "\n".join(textwrap.fill(line, 80) for line in text.splitlines())


def _ask(title: str, question: str) -> bool:
    if sys.platform == "win32":
        import ctypes
        return ctypes.windll.user32.MessageBoxW(None, ctypes.c_wchar_p(question), ctypes.c_wchar_p(title), 0x4 | 0x30 | 0x10000 | 0x40000) == 6
    question = _wrapped(question)
    for command in (["zenity", "--question", "--no-wrap", "--no-markup", "--title", title, "--text", question],
                    ["kdialog", "--title", title, "--yesno", question],
                    ["xmessage", "-center", "-buttons", "Yes:0,No:1", "-title", title, question]):
        if shutil.which(command[0]):
            code = subprocess.call(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if code in (0, 1):
                return code == 0
    return False


def message(title: str, text: str) -> None:
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, ctypes.c_wchar_p(text), ctypes.c_wchar_p(title), 0x30 | 0x10000 | 0x40000)
        return
    text = _wrapped(text)
    for command in (["zenity", "--error", "--no-wrap", "--no-markup", "--title", title, "--text", text], ["kdialog", "--title", title, "--error", text],
                    ["xmessage", "-center", "-title", title, text], ["notify-send", "--urgency=critical", title, text]):
        if shutil.which(command[0]) and subprocess.call(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) in (0, 1):
            return


def _help_plainly(how: str, code: str, title: str) -> None:
    text = texts()
    if not _ask(text("title"), f"{guidance(how)}\n\n{text('create')}"):
        return
    from utils import session_log
    session_log.start()
    print(session_log.ONLY_HELP)
    session_log.tidy_up()
    try:
        from core import problem_report
        path = problem_report.write(start=describe(how, code, title))
        problem_report.show_in_folder(path)
    except Exception as e:
        print(f"[ERROR] start_watch: {type(e).__name__}: {e}")
        message(text("title"), f"{type(e).__name__}: {e}\n\n{session_log.folder()}")
        return
    if _ask(text("title"), text("ready", file=os.path.basename(path))):
        import webbrowser
        webbrowser.open(DISCORD)
