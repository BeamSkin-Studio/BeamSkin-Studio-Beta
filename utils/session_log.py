from __future__ import annotations

import faulthandler
import io
import mmap
import os
import sys
import threading
import time
import traceback

_SIZE = 6 * 1024 * 1024
_HEAD = 512 * 1024
_LONGEST_LINE = 20_000
_KEPT = 5
_ENDED = "===== Session ended"
_GONE = "===== The session ended without being closed"
_FROZEN_S = 20
_PROBLEMS = ("[WARN", "[ERROR", "[FATAL", "[CRITICAL")
_APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ONLY_HELP = "[DEBUG] not the app itself: this process only helps with a start that went wrong"
_SECRET = ("token", "password", "secret", "mail", "session_key", "authorization")


def folder() -> str:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Logs")
    else:
        base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(base, "BeamSkinStudio", "logs")


class _Log:

    def __init__(self, path: str):
        self.path = path
        self._file = None
        if path:
            self._file = open(path, "x+b")
            self._file.truncate(_SIZE)
        self._map = mmap.mmap(self._file.fileno() if self._file else -1, _SIZE)
        self._end = 0
        self._cut = 0
        self._lock = threading.RLock()

    def add(self, text: str) -> None:
        data = text.encode("utf-8", "replace")
        with self._lock:
            if self._map is None:
                return
            if self._end + len(data) > _SIZE:
                self._make_room()
            start = self._end
            self._end = start + len(data)
            self._map[start:self._end] = data

    def _make_room(self) -> None:
        keep = _SIZE // 2
        first = self._map.find(b"\n", self._end - keep) + 1 or self._end - keep
        head = self._map.rfind(b"\n", 0, _HEAD) + 1 or _HEAD
        note = b"\n[...] (the middle of a long session is left out)\n\n"
        length = self._end - first
        self._map.move(head + len(note), first, length)
        self._map[head:head + len(note)] = note
        end = head + len(note) + length
        self._map[end:self._end] = bytes(self._end - end)
        self._cut += self._end - end
        self._end = end

    def since(self, position: int):
        with self._lock:
            if self._map is None:
                return position, ""
            start = max(0, position - self._cut)
            return self._end + self._cut, self._map[start:self._end].decode("utf-8", "replace")

    def close(self) -> None:
        with self._lock:
            if self._map is None:
                return
            self._map.close()
            self._map = None
            if self._file is not None:
                self._file.truncate(self._end)
                self._file.close()


class _Output(io.TextIOBase):

    encoding = "utf-8"

    def __init__(self, before):
        super().__init__()
        self._before = before
        self._unfinished: dict = {}

    def write(self, text: str) -> int:
        if self._before is not None:
            try:
                self._before.write(text)
            except UnicodeEncodeError:
                encoding = getattr(self._before, "encoding", None) or "ascii"
                self._before.write(text.encode(encoding, "replace").decode(encoding))
            except (OSError, ValueError):
                self._before = None
        thread = threading.get_ident()
        *lines, rest = (self._unfinished.pop(thread, "") + text).split("\n")
        if rest:
            self._unfinished[thread] = rest
        if lines:
            _write_lines(lines)
        return len(text)

    def flush(self) -> None:
        if self._before is not None:
            try:
                self._before.flush()
            except (OSError, ValueError):
                self._before = None

    def writable(self) -> bool:
        return True

    def isatty(self) -> bool:
        return self._before is not None and self._before.isatty()

    def fileno(self) -> int:
        if self._before is None:
            raise io.UnsupportedOperation("fileno")
        return self._before.fileno()


_log: _Log | None = None
_native_path = ""
_native_fd = -1
_seen: dict = {}
_listeners: list = []
_ending = False
_beat = 0.0


def _write_lines(lines: list) -> None:
    if _log is None:
        return
    now = time.time()
    thread = threading.current_thread()
    who = "" if thread is threading.main_thread() else f" ({thread.name})"
    begin = f"{time.strftime('%H:%M:%S', time.localtime(now))}.{int(now * 1000) % 1000:03d}{who} "
    out = []
    for line in lines:
        out.append(f"{begin}{line[:_LONGEST_LINE]}\n")
        if line.startswith(_PROBLEMS):
            exc = sys.exc_info()[1]
            if exc is not None and not _noted(exc):
                out.append(f"{begin}    from {_way(exc)}\n")
    _log.add("".join(out))


def _noted(exc: BaseException, whole: bool = False) -> bool:
    much = 2 if whole else 1
    try:
        if getattr(exc, "_in_session_log", 0) >= much:
            return True
        exc._in_session_log = much
    except Exception:
        pass
    return False


def _way(exc: BaseException) -> str:
    places = [(frame.f_code, line) for frame, line in traceback.walk_tb(exc.__traceback__)][::-1]
    frame = exc.__traceback__.tb_frame.f_back if exc.__traceback__ else None
    while frame is not None and len(places) < 12:
        places.append((frame.f_code, frame.f_lineno))
        frame = frame.f_back
    return f"{type(exc).__name__} in " + " < ".join(
        f"{code.co_name} ({own_file(code.co_filename) or os.path.basename(code.co_filename)}:{line})" for code, line in places[:12])


def note_error(exc: BaseException) -> None:
    if _log is None or _noted(exc, whole=True):
        return
    print("[ERROR] shown to the user:\n" + "".join(
        traceback.format_exception(type(exc), exc, exc.__traceback__)).rstrip() + _values(exc.__traceback__))


def own_file(path: str) -> str:
    path = os.path.normpath(path)
    if os.path.isabs(path):
        if not os.path.normcase(path).startswith(os.path.normcase(_APP) + os.sep):
            return ""
        path = path[len(_APP) + 1:]
    path = path.replace(os.sep, "/")
    return path if path.startswith(("core/", "gui/", "utils/", "launchers-scripts/")) or path == "main.py" else ""


def _value(value, name: str = "", inner: bool = False) -> str:
    if any(word in name.lower() for word in _SECRET):
        return "<hidden>"
    kind = type(value)
    if value is None or kind in (bool, int, float):
        return repr(value)[:40]
    if kind is str:
        return repr(value if len(value) <= 160 else f"{value[:110]}[...]{value[-40:]}")
    if kind in (bytes, bytearray):
        return f"{kind.__name__} of {len(value)}"
    if kind in (list, tuple, set, frozenset, dict):
        if inner or not value:
            return f"{kind.__name__} of {len(value)}"
        some = list(value.items() if kind is dict else value)[:6]
        inside = ", ".join(f"{_value(one[0], inner=True)}: {_value(one[1], str(one[0]) if type(one[0]) is str else '', True)}"
                           if kind is dict else _value(one, inner=True) for one in some)
        return f"{kind.__name__} of {len(value)} ({inside}{', ...' if len(value) > 6 else ''})"[:400]
    if kind.__module__ == "numpy" and kind.__name__ in ("ndarray", "memmap"):
        return f"array {value.shape} {value.dtype}"
    if kind.__module__ == "pathlib":
        return repr(str(value))
    return f"<{kind.__name__}>"


def _values(tb) -> str:
    lines = []
    try:
        frames = [frame for frame, _line in traceback.walk_tb(tb) if own_file(frame.f_code.co_filename)]
        for frame in frames[::-1][:3]:
            found = [f"{name} = {_value(value, name)}" for name, value in list(frame.f_locals.items())[:40]
                     if not name.startswith("__") and type(value).__name__ not in ("module", "function", "type")]
            if found:
                lines.append(f"\n    values in {frame.f_code.co_name}: {'; '.join(found)}"[:3000])
    except Exception as e:
        lines.append(f"\n    values not readable ({type(e).__name__})")
    return "".join(lines)


def on_uncaught(listener) -> None:
    _listeners.append(listener)


def _uncaught(kind, exc, tb, where: str) -> None:
    last = tb
    while last is not None and last.tb_next is not None:
        last = last.tb_next
    place = (kind.__name__, last.tb_frame.f_code.co_filename, last.tb_lineno) if last else (kind.__name__, "", 0)
    times = _seen[place] = _seen.get(place, 0) + 1
    if times <= 3:
        print(f"[UNCAUGHT] {where}\n" + "".join(traceback.format_exception(kind, exc, tb)).rstrip()
              + (_values(tb) if times == 1 else ""), file=sys.stderr)
    elif str(times).strip("0") == "1":
        print(f"[UNCAUGHT] {times} times by now: {kind.__name__} ({os.path.basename(place[1])}:{place[2]})", file=sys.stderr)
    if times == 1 and not _ending:
        for listener in _listeners:
            try:
                listener()
            except Exception as e:
                print(f"[WARNING] session_log: {type(e).__name__}: {e}")


def _set_hooks() -> None:
    before = sys.excepthook

    def in_main(kind, exc, tb):
        if issubclass(kind, KeyboardInterrupt):
            before(kind, exc, tb)
        else:
            _uncaught(kind, exc, tb, "in the app")

    def in_thread(args):
        if args.exc_type is not SystemExit:
            name = args.thread.name if args.thread is not None else "?"
            _uncaught(args.exc_type, args.exc_value, args.exc_traceback, f"in the thread {name}")

    def in_cleanup(args):
        text = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)).rstrip()
        print(f"[WARNING] {args.err_msg or 'ignored in'}: {args.object!r}\n{text}", file=sys.stderr)

    sys.excepthook = in_main
    threading.excepthook = in_thread
    sys.unraisablehook = in_cleanup


def _catch_native(path: str) -> None:
    global _native_path, _native_fd
    if sys.platform == "win32" and sys.__stderr__ is None:
        import ctypes
        kernel = ctypes.windll.kernel32
        kernel.GetModuleHandleW.restype = ctypes.c_void_p
        crt = ctypes.CDLL("ucrtbase", handle=kernel.GetModuleHandleW(ctypes.c_wchar_p("ucrtbase.dll")))
        crt.__acrt_iob_func.restype = ctypes.c_void_p
        crt._wfreopen.restype = ctypes.c_void_p
        crt._get_osfhandle.restype = ctypes.c_void_p
        stderr = ctypes.c_void_p(crt.__acrt_iob_func(2))
        if not crt._wfreopen(ctypes.c_wchar_p(path), ctypes.c_wchar_p("ab"), stderr):
            raise OSError(f"cannot write {path}")
        crt.setvbuf(stderr, None, 4, ctypes.c_size_t(0))
        _native_fd = crt._fileno(stderr)
        kernel.SetStdHandle(ctypes.c_ulong(-12 & 0xFFFFFFFF), ctypes.c_void_p(crt._get_osfhandle(_native_fd)))
        os.environ.setdefault("QT_FORCE_STDERR_LOGGING", "1")
    else:
        _native_fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    _native_path = path
    faulthandler.enable(file=_native_fd, all_threads=True)
    faulthandler.dump_traceback_later(_FROZEN_S, repeat=True, file=_native_fd)


def no_window_expected() -> None:
    faulthandler.cancel_dump_traceback_later()


def heartbeat() -> None:
    global _beat
    if _native_fd < 0 or _ending:
        return
    now = time.monotonic()
    if _beat and now - _beat > _FROZEN_S / 2:
        print(f"[WARNING] the window did not respond for {now - _beat:.0f} seconds (or the computer was asleep)")
    _beat = now
    faulthandler.dump_traceback_later(_FROZEN_S, file=_native_fd)


def _version() -> str:
    try:
        with open(os.path.join(getattr(sys, "_MEIPASS", "") or _APP, "version.txt"), encoding="utf-8") as f:
            return f", version {f.read(60).strip().splitlines()[0]}"
    except (OSError, IndexError, UnicodeError):
        return ""


def start() -> None:
    global _log
    if _log is not None:
        return
    problem = ""
    path = os.path.join(folder(), f"{time.strftime('%Y-%m-%d_%H-%M-%S')}_{os.getpid()}.log")
    try:
        os.makedirs(folder(), exist_ok=True)
        _log = _Log(path)
    except Exception as e:
        problem = f"[WARNING] session_log: the log is only in memory ({type(e).__name__}: {e})"
        path = ""
        try:
            _log = _Log("")
        except Exception:
            return
    _log.add(f"===== Session started {time.strftime('%Y-%m-%d %H:%M:%S')}{_version()} =====\n")
    sys.stdout = _Output(sys.stdout)
    sys.stderr = _Output(sys.stderr)
    _set_hooks()
    if problem:
        print(problem)
    if path:
        try:
            _catch_native(path[:-4] + ".native.txt")
        except Exception as e:
            print(f"[WARNING] session_log: crashes are not noted ({type(e).__name__}: {e})")
    import atexit
    atexit.register(_close)


def ended(why: str = "normally") -> None:
    global _ending
    if _log is None or _ending:
        return
    _ending = True
    faulthandler.cancel_dump_traceback_later()
    _log.add(f"{_ENDED} {why}, {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")


def _close() -> None:
    ended("before the window was closed")
    _log.close()


def text() -> str:
    return _log.since(0)[1] if _log is not None else ""


def text_since(position: int):
    return _log.since(position) if _log is not None else (position, "")


def path() -> str:
    return _log.path if _log is not None else ""


def native_text(log_path: str = "") -> str:
    try:
        with open(log_path[:-4] + ".native.txt" if log_path else _native_path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 400_000))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def read(log_path: str) -> str:
    with open(log_path, "rb") as f:
        return f.read().rstrip(b"\0").decode("utf-8", "replace")


def earlier() -> list:
    try:
        names = [n for n in os.listdir(folder()) if n.endswith(".log")]
    except OSError:
        return []
    own = os.path.basename(path())
    return [os.path.join(folder(), n) for n in sorted(names, reverse=True) if n != own]


def _runs(log_path: str) -> bool:
    if sys.platform == "win32":
        try:
            with open(log_path, "r+b") as f:
                f.seek(0, os.SEEK_END)
                f.truncate(max(0, f.tell() - 1))
            return False
        except OSError:
            return True
    try:
        os.kill(int(log_path[:-4].rpartition("_")[2]), 0)
        return True
    except (OSError, ValueError):
        return False


def tidy_up() -> bool:
    crashed, first = False, True
    for number, log_path in enumerate(earlier()):
        try:
            with open(log_path, "rb") as f:
                f.seek(max(0, os.path.getsize(log_path) - 4000))
                end = f.read()
            if _ENDED.encode() not in end and _GONE.encode() not in end:
                if _runs(log_path):
                    continue
                content = read(log_path)
                over = _ENDED in content[-4000:]
                with open(log_path, "wb") as f:
                    f.write(content.encode("utf-8", "replace"))
                    if not over:
                        f.write(f"{_GONE} =====\n".encode())
                crashed = crashed or (first and not over)
            first = False
            native = log_path[:-4] + ".native.txt"
            if number >= _KEPT:
                os.remove(log_path)
            if os.path.exists(native) and (number >= _KEPT or not os.path.getsize(native)):
                os.remove(native)
        except OSError as e:
            print(f"[DEBUG] session_log: {os.path.basename(log_path)} stays as it is ({e})")
    return crashed
