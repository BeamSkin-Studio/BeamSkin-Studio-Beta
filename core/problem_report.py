from __future__ import annotations

import ast
import functools
import io
import json
import os
import platform
import re
import shutil
import sys
import time
import traceback
import zipfile

from utils import packed, session_log

_EARLIER = 2
_PACKAGES = ("PySide6", "numpy", "Pillow", "wgpu", "msgpack", "zstandard", "imageio", "requests", "pywin32")
_SECRET = re.compile(r"token|password|secret|e-?mail|session_key", re.I)


_CLEAN = (
    (re.compile(r"((?:[\\/]+Users|[\\/]home)[\\/]+)(?!Public\b|Default\b|<)([^\\/\r\n\"'<>|:*?]+)", re.I), r"\1<user>"),
    (re.compile(r"(?<![\w.+-])(?![A-Za-z]+(?:Error|Exception|Exit|Interrupt|Warning)@main\.\w)[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "<e-mail>"),
    (re.compile(r"(bearer\s+)[\w.~+/=-]+", re.I), r"\1<hidden>"),
    (re.compile(r"(?<!\w)([\"']?\w*(?:token|password|secret|session_key)\w*[\"']?\s*[:=]\s*[\"']?)[^\s\"',}&]{6,}", re.I), r"\1<hidden>"),
    (re.compile(r"(\"licenseName\"\s*:\s*\")(?:\\.|[^\"\\])+\"", re.I), r'\1<plate>"'),
)
_ANYBODY = {"user", "users", "admin", "administrator", "owner", "home", "default", "public", "guest", "root", "test", "tester",
            "desktop", "laptop", "computer", "windows", "microsoft", "linux", "ubuntu", "steam", "beam", "beamng", "drive", "skin",
            "skins", "studio", "game", "games", "gamer", "gaming", "mods", "name", "none", "true", "false", "null", "python", "the",
            "and", "for", "not", "localhost"}


def _full_name(login: str) -> str:
    if sys.platform != "win32":
        import pwd
        return pwd.getpwnam(login).pw_gecos.split(",")[0]
    import ctypes
    found = ctypes.POINTER(ctypes.c_wchar_p)()
    call = ctypes.windll.netapi32.NetUserGetInfo
    call.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_void_p]
    if call(None, login, 10, ctypes.byref(found)):
        return ""
    try:
        return found[3] or ""
    finally:
        ctypes.windll.netapi32.NetApiBufferFree(found)


_CHOSEN = (r"(?<!\w)[\"']?(?:\w*author\w*|mod_name|(?:skin_)?(?:display_)?name)[\"']?\s*[:=]\s*(?P<mark>[\"'])"
           r"(?:\\[\"']|(?!(?P=mark))[^\r\n\\/])*(?P=mark)|\bauthor\s*:[^\r\n\"'\\/]*")


@functools.lru_cache(1)
def _own_names():
    login = os.environ.get("USERNAME") or os.environ.get("USER") or ""
    try:
        full = _full_name(login) if login else ""
    except Exception as e:
        print(f"[DEBUG] problem_report: no full name: {type(e).__name__}")
        full = ""
    names = {login, full, *full.split(), os.environ.get("COMPUTERNAME") or platform.node()}
    names = sorted((re.escape(n) for n in names if len(n) >= 3 and n.lower() not in _ANYBODY and not n.isdigit()),
                   key=len, reverse=True)
    return re.compile(rf"(?P<chosen>{_CHOSEN})|(?<![^\W\d_])(?:{'|'.join(names)})(?![^\W\d_])", re.I) if names else None


def clean(text: str, names_too: bool = True) -> str:
    for pattern, instead in _CLEAN:
        text = pattern.sub(instead, text)
    names = _own_names() if names_too else None
    return names.sub(lambda found: found["chosen"] or "<user>", text) if names else text


def _registry(path: str, *names) -> list:
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
        found = []
        for name in names:
            try:
                found.append(str(winreg.QueryValueEx(key, name)[0]).strip())
            except OSError:
                found.append("")
        return found


def _system() -> str:
    if sys.platform == "win32":
        build = platform.version()
        name = "11" if int(build.rpartition(".")[2] or 0) >= 22000 else platform.release()
        return f"Windows {name} ({build}, {platform.machine()})"
    name = f"{platform.system()} {platform.release()} ({platform.machine()})"
    if sys.platform.startswith("linux"):
        try:
            name = f"{platform.freedesktop_os_release().get('PRETTY_NAME', '')}, {name}"
        except (OSError, AttributeError):
            pass
        name += f", {os.environ.get('XDG_SESSION_TYPE', '?')} {os.environ.get('XDG_CURRENT_DESKTOP', '')}"
    return name


def _processor() -> str:
    if sys.platform == "win32":
        name = _registry(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")[0]
    else:
        with open("/proc/cpuinfo", encoding="utf-8") as f:
            name = next((line.partition(":")[2].strip() for line in f if line.startswith("model name")), "")
    return f"{name or platform.processor()}, {os.cpu_count()} threads"


def _graphics_cards() -> list:
    cards = []
    if sys.platform == "win32":
        for number in range(8):
            try:
                name, driver, date = _registry(
                    rf"SYSTEM\CurrentControlSet\Control\Class\{{4d36e968-e325-11ce-bfc1-08002be10318}}\{number:04d}",
                    "DriverDesc", "DriverVersion", "DriverDate")
            except OSError:
                continue
            if name:
                cards.append(f"{name}, driver {driver} of {date}")
    else:
        import subprocess
        found = subprocess.run(["lspci"], capture_output=True, text=True, timeout=5).stdout
        cards = [line.partition(": ")[2] for line in found.splitlines() if re.search(r"VGA|3D controller|Display", line)]
    return cards


def free_memory() -> tuple:
    if sys.platform == "win32":
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong) for name in ("total", "free", "total_page", "free_page", "total_virtual", "free_virtual", "more")]
        status = Status(size=ctypes.sizeof(Status))
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        return status.total, status.free
    else:
        with open("/proc/meminfo", encoding="utf-8") as f:
            values = {line.split(":")[0]: int(line.split()[1]) * 1024 for line in f}
        return values["MemTotal"], values["MemAvailable"]


def _memory() -> str:
    total, free = free_memory()
    return f"{total / 2**30:.1f} GB, {free / 2**30:.1f} GB free"


def _screens() -> str:
    if "PySide6.QtGui" not in sys.modules:
        return ""
    from PySide6.QtGui import QGuiApplication
    return ", ".join(f"{s.size().width()}x{s.size().height()} at {s.devicePixelRatio():g}" for s in QGuiApplication.screens())


def _packages() -> str:
    from importlib.metadata import PackageNotFoundError, version
    found = [f"Python {platform.python_version()}"]
    for name in _PACKAGES:
        try:
            found.append(f"{name} {version(name)}")
        except PackageNotFoundError:
            module = sys.modules.get(name)
            found.append(f"{name} {getattr(module, '__version__', '?')}" if module or getattr(sys, "frozen", False) else f"{name} MISSING")
    return ", ".join(found)


def _version() -> str:
    folder = getattr(sys, "_MEIPASS", "") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(folder, "version.txt"), encoding="utf-8") as f:
        return f.read().strip()


def _preview() -> str:
    from core.model_preview import renderers
    active, last = renderers.get_active(), renderers.get_last()
    text = f"{active or 'not in use now'} (set to: {renderers.get_preference()})"
    if last and not (active and last.get("name") == active):
        text += f", last used: {last.get('name') or 'none worked'} (set to: {last.get('setting')}, {last.get('since')})"
    if last.get("problem"):
        text += f", went wrong: {last['problem']}"
    return text


def _folder(path: str) -> str:
    if not path:
        return "NOT SET"
    if not os.path.isdir(path):
        return f"{path}  NOT FOUND"
    free = shutil.disk_usage(path).free / 2**30
    return f"{path}  ({'' if os.access(path, os.W_OK) else 'NOT WRITABLE, '}{free:.1f} GB free)"


def _game(path: str) -> str:
    if sys.platform != "win32" or not path:
        return "?"
    import win32api
    exe = os.path.join(path, "Bin64", "BeamNG.drive.x64.exe")
    info = win32api.GetFileVersionInfo(exe, "\\")
    return ".".join(str(n) for n in (info["FileVersionMS"] >> 16, info["FileVersionMS"] & 0xFFFF,
                                     info["FileVersionLS"] >> 16, info["FileVersionLS"] & 0xFFFF))


def _settings() -> dict:
    from core.settings import app_settings
    return {k: "<hidden>" if _SECRET.search(k) and v else v for k, v in app_settings.items()}


def _vehicles() -> str:
    from core import settings
    names = list(settings.added_vehicles)
    return f"{len(names)}" + (": " + ", ".join(names) if names else "")


def _titles() -> dict:
    from core.model_preview import configs
    try:
        with open(os.path.join(configs.user_folder(), "mods", "db.json"), encoding="utf-8") as f:
            mods = json.load(f)["mods"]
        found = {}
        for name, mod in mods.items():
            data = mod.get("modData") or {}
            if data.get("title"):
                found[str(mod.get("modname") or name).lower()] = f"{data['title']} {data.get('version_string') or ''}".strip()
        return found
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def _origins(projects) -> str:
    from core import settings
    from core.model_preview import configs, variants
    from core.model_preview.vehicle_fs import find_beamng_content
    cars = dict.fromkeys(car.get("base_carid") or name for project in projects if project
                         for name, car in (project.get("cars") or {}).items())
    cars.update(dict.fromkeys(settings.added_vehicles))
    if not cars:
        return "(no vehicles in the report)"
    titles, mods, content = _titles(), [], find_beamng_content()
    for mod in configs.game_mods(include_inactive=True):
        try:
            mods.append((mod, configs.vehicle_dirs(mod.path)))
        except Exception as e:
            mods.append((mod, None))
            print(f"[WARNING] problem_report: {mod.name}: {type(e).__name__}: {e}")
    lines = []
    for car in cars:
        def named(name: str, path: str, *more) -> str:
            file, title = os.path.basename(path.rstrip("\\/")), titles.get(name.lower())
            more = [*([file] if title else []), *more]
            return f"    {title or file}" + (f"  ({', '.join(more)})" if more else "")
        found, seen = [], set()
        for mod, folders in mods:
            if folders is not None and car.lower() in folders:
                seen.add(os.path.normcase(os.path.abspath(mod.path)))
                found.append(named(mod.name, mod.path, *([] if mod.active else ["turned off in the game"])))
        for path in variants.added_mod_roots(car):
            if os.path.normcase(os.path.abspath(path)) not in seen:
                found.append(named(os.path.splitext(os.path.basename(path))[0], path, "chosen in BeamSkin Studio"))
        if content and os.path.isfile(os.path.join(content, "vehicles", f"{car}.zip")):
            lines.append(f"{car}: vehicle of the game" + (", mods with files for it:" if found else ""))
        else:
            lines.append(f"{car}: " + ("vehicle of a mod:" if found else "NOT FOUND in the game or in a mod"))
        lines += found
    lines += [f"NOT READABLE: {mod.name} ({os.path.basename(mod.path)})" for mod, folders in mods if folders is None]
    return "\n".join(lines)


def _asked(what) -> str:
    try:
        answer = what()
        return "; ".join(answer) if isinstance(answer, list) else str(answer)
    except Exception as e:
        return f"? ({type(e).__name__}: {e})"


def computer() -> str:
    return clean("\n".join([
        f"BeamSkin Studio {_asked(_version)}, {packed.ending() if packed.one_file() else 'Python files'}",
        _asked(_system), f"Graphics: {_asked(_graphics_cards)}", f"3D preview: {_asked(_preview)}"]))


_TIME = re.compile(r"^\d\d:\d\d:\d\d\.\d{3} (?:\([^)]*\) )?")
_BAD = re.compile(r"^(?:\[(?:UNCAUGHT|ERROR|FATAL|CRITICAL)\]|\[NOTICE\] error|Traceback|\[WARNING\] the window did not)")
_WARN = re.compile(r"^\[WARN(?:ING)?\]")
_LAST = re.compile(r"^([A-Za-z_][\w.]*)(?:: |$)")
_FRAME = re.compile(r'^\s*File "([^"]+)", line (\d+), in (.+)$')
_WAY = re.compile(r"([\w<>]+) \(([^():]+):(\d+)\)")
_USER = re.compile(r"^\[(?:USER|NOTICE)\]")
_CODE_LINES = 4


class Error:

    def __init__(self, name: str, warning: bool):
        self.name, self.warning = name, warning
        self.times = []
        self.text = []
        self.before = []
        self.places = []


def _entries(log: str):
    lines = [_TIME.sub("", line, count=1) for line in log.splitlines()]
    at = 0
    while at < len(lines):
        text, first = lines[at], at
        at += 1
        warning = bool(_WARN.match(text)) and not _BAD.match(text)
        if not (warning or _BAD.match(text)):
            continue
        if at < len(lines) and lines[at].startswith("Traceback"):
            at += 1
        while at < len(lines):
            line = lines[at]
            ended = _LAST.match(line) and _LAST.match(line).group(1).endswith(("Error", "Exception", "Exit", "Interrupt", "Warning"))
            if not (line.startswith(" ") or ended or (at - first > 1 and line.startswith(("During handling", "The above exception", "Traceback")))
                    or (not line and at + 1 < len(lines) and lines[at + 1].startswith(("During handling", "The above exception", "Traceback")))):
                break
            at += 1
        yield first, lines[first:at], warning


def _known(lines: list) -> tuple:
    kind, places, all_places = "", [], []
    for line in lines:
        frame = _FRAME.match(line)
        if frame:
            all_places.append((frame.group(1), int(frame.group(2)), frame.group(3)))
        elif line.startswith("    from ") and " in " in line:
            kind = line[9:].partition(" in ")[0]
            all_places = [(place.group(2), int(place.group(3)), place.group(1)) for place in _WAY.finditer(line)][::-1]
        elif not line.startswith(" ") and all_places and _LAST.match(line):
            kind = _LAST.match(line).group(1).rpartition(".")[2]
    for file, line, function in reversed(all_places):
        own = file if file.startswith(("core/", "gui/", "utils/")) or file == "main.py" else session_log.own_file(file)
        if own:
            places.append((own, line, function))
    if kind and all_places:
        file, _line, function = places[0] if places else all_places[-1]
        return f"{kind}@{re.sub(r'[.]py$', '', file if places else os.path.basename(file))}.{function}", places
    return re.sub(r"\d+", "#", re.sub(r"'[^']*'|\"[^\"]*\"|\u201c[^\u201d]*\u201d", "...", lines[0]))[:160], places


def errors(logs: list) -> list:
    found = {}
    for name, log, _native in logs:
        all_lines = log.splitlines()
        for first, lines, warning in _entries(log):
            known, places = _known(lines)
            error = found.get((known, warning))
            if error is None:
                error = found[known, warning] = Error(known, warning)
                error.session = name
            stamp = _TIME.match(all_lines[first])
            when = f"{name} {stamp.group(0)[:8] if stamp else '?'}"
            if when not in error.times:
                error.times.append(when)
            if name == error.session and len(lines) >= len(error.text):
                error.text, error.places = lines, places
                error.before = [line for line in all_lines[max(0, first - 200):first]
                                if re.match(r"[^\s=~^]", _TIME.sub("", line, count=1)) and "Traceback" not in line][-8:]
    return sorted(found.values(), key=lambda e: e.warning)


def _shortened(lines: list) -> list:
    return lines if len(lines) <= 60 else [*lines[:10], "    [...]", *lines[-48:]]


def _code_at(file: str, line: int) -> str:
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), *file.split("/")), encoding="utf-8") as f:
        code = f.read().splitlines()
    return "\n".join(f"  {'>' if n == line else ' '} {n:5} | {code[n - 1]}"
                     for n in range(max(1, line - _CODE_LINES), min(len(code), line + _CODE_LINES) + 1))


def _about(file: str) -> str:
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), *file.split("/")), encoding="utf-8") as f:
            text = ast.get_docstring(ast.parse(f.read())) or ""
    except (OSError, SyntaxError, ValueError):
        text = getattr(sys.modules.get(file[:-3].replace("/", ".")), "__doc__", None) or ""
    return " ".join(text.strip().partition("\n\n")[0].split())[:240]


def _list_of(found: list, versions: dict) -> str:
    parts = []
    for number, error in enumerate(found, 1):
        times = ", ".join(error.times[-6:])
        text = [f"{number}. {error.name}", f"   {len(error.times)} time{'s' if len(error.times) > 1 else ''}: {'... ' if len(error.times) > 6 else ''}{times}",
                "", *_shortened(error.text)]
        for file, line, function in error.places[:2]:
            about = _asked(lambda: _about(file))
            text += ["", f"  {file}, line {line}, in {function}{f' (this file: {about})' if about else ''}"]
            if versions.get(error.session) == versions.get("log.txt"):
                try:
                    text.append(_code_at(file, line))
                except (OSError, UnicodeError):
                    pass
        if error.before:
            text += ["", "  The log right before it:", *(f"    {line[:300]}" for line in error.before)]
        parts.append("\n".join(text))
    return "\n\n\n".join(parts)


def _did(log: str, most: int = 40) -> str:
    wrong = {first: _known(lines)[0] for first, lines, warning in _entries(log) if not warning}
    lines = []
    for number, line in enumerate(log.splitlines()):
        time_ = _TIME.match(line)
        if _USER.match(_TIME.sub("", line, count=1)):
            lines.append(line[:260])
        elif number in wrong:
            lines.append(f"{time_.group(0) if time_ else ''}  >> {wrong[number]}"[:260])
    return "\n".join((["[...]"] if len(lines) > most else []) + lines[-most:])


def _crash(native: str) -> str:
    starts = [m.start() for m in re.finditer(r"^(?:Windows fatal exception|Fatal Python error|Timeout \(|thread '.*' .*panicked)", native, re.M)]
    return native[starts[-1]:][:4000].rstrip() if starts else ""


_GUIDE = """BeamSkin Studio is a program in Python with PySide6 windows. It makes skins for the vehicles of the game
BeamNG.drive, shows them in a 3D preview and exports them as mods (.zip files or folders the game loads).
The code: main.py starts it, gui/ has the windows and pages, core/ the work behind them, utils/ the basics.

How to read this report:
  * "Likely causes" was found by the program itself (core/self_check.py). Look at these first.
  * Every error is listed once. A name like KeyError@core/file_ops.process_json_files says what went wrong
    and in which function. It is the same for the same error of other users and in other versions.
  * "values in ..." are the variables at the moment of the error. ">" marks the line of code.
  * Lines of the log: [USER] what the user did, [NOTICE] what the program told the user, [WARNING] and
    [ERROR] problems, [UNCAUGHT] errors nobody caught, [DEBUG] everything else. Names in brackets after
    the time are threads. "from X in a (file:line) < b (...)" means: X happened in a, which b had called.
  * <user>, <plate>, <e-mail>, <hidden> and <player> stand for what was taken out.

More in this .zip file:
{files}"""

_FILES = (
    ("log.txt", "the whole log of the session in which the report was made"),
    ("log_1.txt, log_2.txt", "those of the sessions before, the newest one first"),
    ("*_native.txt", "what Qt, the graphics driver and Python wrote at a crash or when the window hung"),
    ("beamng_log.txt", "what the game wrote about mods, materials and errors, the last two times it ran"),
    ("project.json", "the project"),
    ("files/", "its skin files without their hidden texts, large ones as scaled down copies. Not those that are"
               "\n                          the same in the mod"),
    ("project_files.txt", "about these files: are they there, what are the user's own ones, what was scaled down"),
    ("project_file.txt", "instead of these, a saved project that the program cannot read: the file as it is"),
    ("mod/, mod_files.txt", "the finished mod with textures of at most 4K, or mod_error.txt: why it could not be made"),
    ("app_files.txt", "checksums of the program's files, to see whether they are those of the published version"),
    ("window_1.png", "what the windows looked like, with names and folders covered"),
)


def _causes(findings, with_project: bool) -> str:
    if findings is None:
        return "(not looked for)"
    return "\n".join(f"[{f.level}] {f.key}: {f.detail}" + (f"\n    The user was told: {f.text}" if f.text and f.level != "info" else "")
                     for f in findings) or "(none: the folders, disk space and memory look right" + (
        ", and so do the textures, templates, installed mod and other mods)" if with_project else "; no project is in this report)")


def _which(with_project: bool, saved: str) -> str:
    if not saved:
        return "The one that was open." if with_project else "(none)"
    about = os.stat(saved)
    text = (f"A saved one the user chose for this report, not the one that was open:\n{saved}\n"
            f"{about.st_size / 1024:.1f} KB, last saved {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(about.st_mtime))}")
    try:
        read_project(saved)
    except Exception as e:
        text += f"\nThe program cannot read it, see project_file.txt: {type(e).__name__}: {e}"
    return text


def summary(note: str = "", logs=None, projects=(), findings=None, saved: str = "", start: str = "") -> str:
    if logs is None:
        logs = _logs()
    settings = _asked(lambda: json.dumps(_settings(), indent=2, ensure_ascii=False))

    def folders() -> str:
        from core.settings import app_settings, get_data_dir
        install = app_settings.get("beamng_install", "")
        return "\n".join([
            f"BeamNG.drive:  {_asked(lambda: _folder(install))}, version {_asked(lambda: _game(install))}",
            f"Mods:          {_asked(lambda: _folder(app_settings.get('mods_folder', '')))}",
            f"Data:          {_asked(lambda: _folder(get_data_dir()))}",
            f"App:           {_asked(lambda: _folder(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))}",
            f"Temp:          {_asked(lambda: _folder(__import__('tempfile').gettempdir()))}"])

    sessions, versions, crashed = [], {}, set()
    for name, log, native in logs:
        first, *others = log.splitlines() or ["(empty)"]
        how = next((line.strip("= ") for line in reversed(others[-10:]) if line.startswith("=====")), "still open")
        first = first.strip("= ")
        versions[name] = first.partition(", version ")[2]
        crash = _crash(native)
        if crash or "without being closed" in how:
            crashed.add(name)
        sessions.append(f"{name}: {first}. {how}." + (f"\nCrash or hang (from {name[:-4]}_native.txt):\n{crash}\n" if crash else ""))

    def of_logs(warnings: bool) -> str:
        everything = errors(logs)
        serious = {e.name for e in everything if not e.warning}
        found = [e for e in everything if e.warning == warnings and not (warnings and e.name in serious)]
        if not warnings:
            return _list_of(found[:15], versions) or "(none)"
        return "\n".join(f"{len(e.times)} x  {e.text[0][:300]}" + (f"\n     {e.text[1].strip()[:300]}" if len(e.text) > 1 else "")
                         + f"\n     last: {e.times[-1]}" for e in found[:40]) or "(none)"

    of_start = next((name[:-4] for name, log, _native in logs[1:] if session_log.ONLY_HELP not in log[:2000]), "missing")
    parts = [
        ("What happened, in the user's words", note.strip() or "(nothing written)"),
        *([("THE PROGRAM DOES NOT START", f"{start}\nThe log of that start is {of_start}.txt, and {of_start}_native.txt (if there is one) says where "
            "it was at the end.\nlog.txt is only about the window that made this report.")] if start else []),
        ("Project in this report", _asked(lambda: _which(any(projects), saved))),
        ("Likely causes", _asked(lambda: _causes(findings, any(projects)))),
        ("Errors", _asked(lambda: of_logs(False))),
        *((f"What the user did{'' if name == 'log.txt' else f' before the crash ({name})'}", _asked(lambda log=log: _did(log)) or "(nothing noted)")
          for name, log, _native in logs if name == "log.txt" or name in crashed),
        ("Sessions", "\n".join(sessions) or "(no logs)"),
        ("Warnings (often harmless)", _asked(lambda: of_logs(True))),
        ("Computer", "\n".join([
            f"{computer()}", f"Processor: {_asked(_processor)}", f"Memory: {_asked(_memory)}",
            f"Screens: {_asked(_screens)}", f"Packages: {_asked(_packages)}",
            f"Report made: {time.strftime('%Y-%m-%d %H:%M:%S')}"])),
        ("Folders", _asked(folders)),
        ("Added vehicles", _asked(_vehicles)),
        ("Where the vehicles come from", _asked(lambda: _origins(projects))),
        ("Settings", settings),
        ("About this report", _GUIDE.format(files="\n".join(f"  {name:22}{what}" for name, what in _FILES)))]
    head = f"Problem report of BeamSkin Studio {_asked(_version)}. How to read it is explained at the end.\n\n\n"
    return clean(head + "\n\n\n".join(f"{title}\n{'-' * len(title)}\n{text}" for title, text in parts)) + "\n"


def names_of_errors(most: int = 5, log: str = "") -> list:
    return [clean(e.name) for e in errors([("log.txt", log or session_log.text(), "")]) if not e.warning and "@" in e.name][:most]


def _logs(earlier: int = _EARLIER) -> list:
    found = []
    if session_log.path() or session_log.text():
        found.append(("log.txt", session_log.text(), session_log.native_text()))
    for number, path in enumerate(session_log.earlier()[:earlier], 1):
        try:
            found.append((f"log_{number}.txt", session_log.read(path), session_log.native_text(path)))
        except OSError as e:
            print(f"[WARNING] problem_report: {e}")
    return found


def read_project(path: str) -> dict:
    from core.skin_maker.texture_places import mend
    with open(path, encoding="utf-8") as f:
        project = json.load(f)
    if not isinstance(project, dict) or not isinstance(project.get("cars"), dict):
        raise ValueError("not a project: it has no vehicles in it")
    mend(project["cars"])
    return project


def _as_it_is(path: str, most: int = 1 << 22) -> str:
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read(most)
    return text if text.lstrip("\ufeff \r\n\t").startswith("{") and '"cars"' in text else "This file is not a project.\n"


_TAKEN = (".dds", ".png", ".jpg", ".jpeg", ".tga", ".bmp", ".webp", ".pc")


def _take(z: zipfile.ZipFile, path: str, folder: str, most: int, in_mod: dict) -> str:
    from core import bare_picture, report_mod
    stem, kind = os.path.splitext(os.path.basename(path))
    stem = re.sub("[<>]", "", clean(stem))
    name, number, there = f"files/{stem}{kind}", 1, {n.lower() for n in z.namelist()}
    while name.lower() in there:
        number += 1
        name = f"files/{stem} ({number}){kind}"
    if kind.lower() == ".pc":
        with open(path, encoding="utf-8", errors="replace") as f:
            z.writestr(name, clean(f.read(1 << 22)))
        return f"\n          {name}"
    done, source, small, bare = "", path, os.path.join(folder, "small" + kind), os.path.join(folder, "bare" + kind)
    try:
        done = report_mod.shrink(path, most, small)
        source = small if done else path
    except Exception as e:
        done = f"cannot be scaled down ({type(e).__name__}: {e})"
    if done:
        with open(path, "rb") as f:
            start = f.read(148)
        done += f"\n            the user's file starts with {(start if start.startswith(b'DDS ') else start[:4]).hex()}"
    if source == path and done and os.path.getsize(path) > most * most:
        return f"\n          LEFT OUT, {done}"
    gone = bare_picture.write(source, bare)
    same = in_mod.get(report_mod.number_of(bare)) if in_mod else None
    if same:
        name = f"the same file as {same} in the mod"
    else:
        z.write(bare, name)
    return f"\n          {name}: {done or 'the same picture'}" + (f"\n            without {', '.join(gone)}" if gone else "")


def _files_of(project, z: zipfile.ZipFile, folder: str, most: int, in_mod: dict) -> str:
    from core.self_check import paths_in, texture_problem
    paths = paths_in(project)
    lines = []
    for path in paths[:200]:
        if not os.path.exists(path):
            lines.append(f"MISSING   {path}")
            continue
        kind = "folder"
        if os.path.isfile(path):
            kind = f"{os.path.getsize(path) / 2**20:.2f} MB"
            if path.lower().endswith((".png", ".dds", ".jpg", ".jpeg", ".tga", ".bmp", ".webp")):
                try:
                    from PIL import Image
                    with Image.open(path) as image:
                        kind += f", {image.format} {image.width}x{image.height} {image.mode} {image.info.get('compression', '')}".rstrip()
                except Exception as e:
                    kind += f", not readable ({type(e).__name__}: {e})"
                why = _asked(lambda: texture_problem(path))
                if why:
                    kind += f", NOT USABLE IN THE GAME: {why}"
        taken = ""
        if most and os.path.isfile(path) and path.lower().endswith(_TAKEN):
            try:
                taken = _take(z, path, folder, most, in_mod)
            except Exception as e:
                print(f"[WARNING] problem_report: {path} is left out: {type(e).__name__}: {e}")
                taken = f"\n          LEFT OUT, {type(e).__name__}: {e}"
        lines.append(f"ok        {path}  ({kind}){taken}")
    if not most:
        lines.insert(0, "(only described: the report would be too large with these files)")
    return "\n".join(lines) + "\n"


def _place() -> str:
    folder = ""
    if "PySide6.QtCore" in sys.modules:
        from PySide6.QtCore import QStandardPaths
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
    for folder in (folder, os.path.join(os.path.expanduser("~"), "Downloads"), os.path.expanduser("~")):
        if folder and os.path.isdir(folder) and os.access(folder, os.W_OK):
            return folder
    return session_log.folder()


def _add_mod(z: zipfile.ZipFile, project: dict, most: int) -> tuple:
    from core import report_mod
    try:
        with report_mod.working_folder() as folder:
            files, textures = report_mod.make(project, z, folder, most)
            z.writestr("mod_files.txt", clean(files))
    except Exception as e:
        print(f"[WARNING] problem_report: the mod is left out: {type(e).__name__}: {e}")
        z.writestr("mod_error.txt", clean(traceback.format_exc()))
        return {}, e
    return textures, None


def _app_files() -> str:
    import hashlib
    if packed.one_file():
        return f"This is the {packed.ending()}: its files cannot be changed by themselves.\n"
    base, lines = os.path.dirname(os.path.dirname(os.path.abspath(__file__))), []
    for top in ("", "core", "gui", "utils", "launchers-scripts"):
        for root, folders, names in os.walk(os.path.join(base, top)):
            folders[:] = [] if not top else sorted(d for d in folders if d != "__pycache__")
            for name in sorted(names):
                if name.endswith((".py", ".txt" if not top else ".json")):
                    path = os.path.join(root, name)
                    with open(path, "rb") as f:
                        data = f.read()
                    number = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
                    lines.append(f"{number}  {time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(path)))}  "
                                 f"{os.path.relpath(path, base).replace(os.sep, '/')}")
    return ("Compare with the same version:  git ls-tree -r <tag>   or, for one file:  git hash-object <file>\n"
            f"{len(lines)} files\n\n" + "\n".join(lines) + "\n")


def _game_log(projects) -> str:
    from core import game_log
    names = []
    for project in projects:
        for key, info in ((project or {}).get("cars") or {}).items():
            names += [info.get("base_carid", key), *(skin.get("name", "").replace(" ", "_") for skin in info.get("skins", []))]
        if project:
            names.append((project.get("mod_name") or "").strip().replace(" ", "_"))
    parts = []
    for path in game_log.paths():
        lines = game_log.pick(game_log.read(path), game_log.words_of(names))
        parts.append(f"{os.path.basename(path)}, last written {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(os.path.getmtime(path)))}\n"
                     + "\n".join(lines))
    return "\n\n\n".join(parts)


def _add(z: zipfile.ZipFile, name: str, what) -> None:
    try:
        text = what()
        if text.strip():
            z.writestr(name, clean(text))
    except Exception as e:
        print(f"[WARNING] problem_report: {name} is left out: {type(e).__name__}: {e}")


def write(note: str = "", project=None, pictures=(), folder: str = "", no_mod=lambda problem: None, findings=None,
          saved: str = "", start: str = "", most: int = 4096) -> str:
    name = f"BeamSkinStudio_report_{time.strftime('%Y-%m-%d_%H-%M-%S')}"
    path, number = os.path.join(folder or _place(), name + ".zip"), 1
    while os.path.exists(path):
        number += 1
        path = os.path.join(os.path.dirname(path), f"{name}_{number}.zip")
    try:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            in_mod = {}
            if project:
                in_mod, problem = _add_mod(z, project, most)
                if problem is not None:
                    no_mod(problem)
            if findings is None:
                try:
                    from core import self_check
                    findings = self_check.check(project)
                except Exception as e:
                    print(f"[WARNING] problem_report: not checked: {type(e).__name__}: {e}")
            logs = _logs(_EARLIER + bool(start))
            z.writestr("report.txt", "\ufeff" + summary(note, logs, (project,), findings, saved, start))
            for log_name, log, native in logs:
                z.writestr(log_name, clean(log))
                if native.strip():
                    z.writestr(log_name[:-4] + "_native.txt", clean(native))
            _add(z, "beamng_log.txt", lambda: _game_log((project,)))
            _add(z, "app_files.txt", _app_files)
            if project:
                _add(z, "project.json", lambda: json.dumps(project, indent=2, ensure_ascii=False, default=str))
                from core import report_mod
                with report_mod.working_folder() as folder:
                    _add(z, "project_files.txt", lambda: _files_of(project, z, folder, most, in_mod))
            elif saved:
                _add(z, "project_file.txt", lambda: _as_it_is(saved))
            for number, picture in enumerate(pictures, 1):
                kind = "png"
                if most < 4096:
                    from PIL import Image
                    smaller = io.BytesIO()
                    Image.open(io.BytesIO(picture)).convert("RGB").save(smaller, "JPEG", quality=85)
                    kind, picture = "jpg", smaller.getvalue()
                z.writestr(f"window_{number}.{kind}", picture, compress_type=zipfile.ZIP_STORED)
    except BaseException:
        if os.path.exists(path):
            os.remove(path)
        raise
    print(f"[DEBUG] problem_report: {path} ({os.path.getsize(path)} bytes)")
    return path


def write_smaller(path: str, limit: int, **asked) -> tuple:
    with zipfile.ZipFile(path) as z:
        skins = sum(i.compress_size for i in z.infolist() if i.filename.startswith(("files/", "mod/")))
    rest, steps = os.path.getsize(path) - skins, [2048, 1024, 512, 0]
    while steps[0] and rest + skins * (steps[0] / 4096) ** 2 > limit:
        steps.pop(0)
    for most in steps:
        new = write(**asked, most=most)
        if os.path.getsize(new) <= limit or not most:
            break
        os.remove(new)
    try:
        os.remove(path)
    except OSError as e:
        print(f"[DEBUG] problem_report: the larger one stays: {e}")
    return new, most


def show_in_folder(path: str) -> None:
    import subprocess
    path = os.path.normpath(path)
    if sys.platform == "win32":
        subprocess.Popen(f'explorer /select,"{path}"')
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", path])
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(path)])
