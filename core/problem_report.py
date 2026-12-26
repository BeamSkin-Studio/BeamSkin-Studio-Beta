from __future__ import annotations

import json
import os
import platform
import re
import shutil
import sys
import time
import traceback
import zipfile

from utils import session_log

_EARLIER = 2
_PACKAGES = ("PySide6", "numpy", "Pillow", "wgpu", "msgpack", "zstandard", "imageio", "requests", "pywin32")
_SECRET = re.compile(r"token|password|secret|e-?mail|session_key", re.I)


_CLEAN = (
    (re.compile(r"((?:[\\/]+Users|[\\/]home)[\\/]+)(?!Public\b|Default\b|<)([^\\/\r\n\"'<>|:*?]+)", re.I), r"\1<user>"),
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "<e-mail>"),
    (re.compile(r"(bearer\s+)[\w.~+/=-]+", re.I), r"\1<hidden>"),
    (re.compile(r"([\"']?\w*(?:token|password|secret|session_key)\w*[\"']?\s*[:=]\s*[\"']?)[^\s\"',}&]{6,}", re.I), r"\1<hidden>"),
)


def clean(text: str) -> str:
    for pattern, instead in _CLEAN:
        text = pattern.sub(instead, text)
    return text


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


def _memory() -> str:
    if sys.platform == "win32":
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong) for name in ("total", "free", "total_page", "free_page", "total_virtual", "free_virtual", "more")]
        status = Status(size=ctypes.sizeof(Status))
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        total, free = status.total, status.free
    else:
        with open("/proc/meminfo", encoding="utf-8") as f:
            values = {line.split(":")[0]: int(line.split()[1]) * 1024 for line in f}
        total, free = values["MemTotal"], values["MemAvailable"]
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
        f"BeamSkin Studio {_asked(_version)}, {'.exe' if getattr(sys, 'frozen', False) else 'Python files'}",
        _asked(_system), f"Graphics: {_asked(_graphics_cards)}", f"3D preview: {_asked(_preview)}"]))


_TIME = re.compile(r"^\d\d:\d\d:\d\d\.\d{3} (?:\([^)]*\) )?")
_BAD = re.compile(r"^(?:\[(?:UNCAUGHT|ERROR|FATAL|CRITICAL)\]|\[NOTICE\] error|Traceback|\[WARNING\] the window did not)")


def problems(log: str, most: int = 25) -> list:
    found, taking = [], False
    for line in log.splitlines():
        text = _TIME.sub("", line, count=1)
        if _BAD.match(text):
            if not (taking and text.startswith("Traceback") and len(found[-1]) == 1):
                found.append([])
            found[-1].append(line)
            taking = True
        elif taking and (text.startswith(" ") or (len(found[-1]) > 1 and re.match(r"[\w.]+(?:Error|Exception|Exit|Interrupt|Warning)\b", text))):
            found[-1].append(line)
        else:
            taking = False
    return ["\n".join(lines if len(lines) <= 40 else [*lines[:8], "    [...]", *lines[-28:]]) for lines in found[-most:]]


def _crash(native: str) -> str:
    starts = [m.start() for m in re.finditer(r"^(?:Windows fatal exception|Fatal Python error|Timeout \(|thread '.*' .*panicked)", native, re.M)]
    return native[starts[-1]:][:4000].rstrip() if starts else ""


def summary(note: str = "", logs=None, projects=()) -> str:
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

    parts = [
        ("What happened, in the user's words", note.strip() or "(nothing written)"),
        ("Computer", "\n".join([
            f"{computer()}", f"Processor: {_asked(_processor)}", f"Memory: {_asked(_memory)}",
            f"Screens: {_asked(_screens)}", f"Packages: {_asked(_packages)}",
            f"Report made: {time.strftime('%Y-%m-%d %H:%M:%S')}"])),
        ("Folders", _asked(folders)),
        ("Added vehicles", _asked(_vehicles)),
        ("Where the vehicles come from", _asked(lambda: _origins(projects))),
        ("Settings", settings)]
    for name, log, native in logs:
        first, *others = log.splitlines() or ["(empty)"]
        how = next((line.strip("= ") for line in reversed(others[-10:]) if line.startswith("=====")), "still open")
        first = first.strip("= ")
        found = problems(log)
        crash = _crash(native)
        parts.append((f"Errors in {name}", "\n\n".join([
            f"{first}. {how}.", *(found or ["(none)"]), *([f"Crash or hang (from {name[:-4]}_native.txt):\n{crash}"] if crash else [])])))
    return clean("\n\n\n".join(f"{title}\n{'-' * len(title)}\n{text}" for title, text in parts)) + "\n"


def _logs() -> list:
    found = []
    if session_log.path() or session_log.text():
        found.append(("log.txt", session_log.text(), session_log.native_text()))
    for number, path in enumerate(session_log.earlier()[:_EARLIER], 1):
        try:
            found.append((f"log_{number}.txt", session_log.read(path), session_log.native_text(path)))
        except OSError as e:
            print(f"[WARNING] problem_report: {e}")
    return found


def _files_of(project) -> str:
    paths = []

    def look(value):
        if isinstance(value, dict):
            for one in value.values():
                look(one)
        elif isinstance(value, (list, tuple)):
            for one in value:
                look(one)
        elif isinstance(value, str) and os.path.isabs(value) and value not in paths:
            paths.append(value)
    look(project)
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
        lines.append(f"ok        {path}  ({kind})")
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


def _add_mod(z: zipfile.ZipFile, project: dict) -> Exception | None:
    from core import report_mod
    try:
        with report_mod.working_folder() as folder:
            z.writestr("mod_files.txt", clean(report_mod.make(project, z, folder)))
    except Exception as e:
        print(f"[WARNING] problem_report: the mod is left out: {type(e).__name__}: {e}")
        z.writestr("mod_error.txt", clean(traceback.format_exc()))
        return e
    return None


def write(note: str = "", project=None, pictures=(), folder: str = "", mod_of=None, no_mod=lambda problem: None) -> str:
    name = f"BeamSkinStudio_report_{time.strftime('%Y-%m-%d_%H-%M-%S')}.zip"
    path = os.path.join(folder or _place(), name)
    try:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            if mod_of:
                problem = _add_mod(z, mod_of)
                if problem is not None:
                    no_mod(problem)
            logs = _logs()
            z.writestr("report.txt", "\ufeff" + summary(note, logs, (project, mod_of)))
            for log_name, log, native in logs:
                z.writestr(log_name, clean(log))
                if native.strip():
                    z.writestr(log_name[:-4] + "_native.txt", clean(native))
            if project:
                try:
                    z.writestr("project.json", clean(json.dumps(project, indent=2, ensure_ascii=False, default=str)))
                    z.writestr("project_files.txt", clean(_files_of(project)))
                except Exception as e:
                    print(f"[WARNING] problem_report: the project is left out: {type(e).__name__}: {e}")
            for number, picture in enumerate(pictures, 1):
                z.writestr(f"window_{number}.png", picture, compress_type=zipfile.ZIP_STORED)
    except BaseException:
        if os.path.exists(path):
            os.remove(path)
        raise
    print(f"[DEBUG] problem_report: {path} ({os.path.getsize(path)} bytes)")
    return path


def show_in_folder(path: str) -> None:
    import subprocess
    path = os.path.normpath(path)
    if sys.platform == "win32":
        subprocess.Popen(f'explorer /select,"{path}"')
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", path])
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(path)])
