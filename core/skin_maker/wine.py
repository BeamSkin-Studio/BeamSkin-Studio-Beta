from __future__ import annotations

import glob
import os
import re
import shutil
import signal
import subprocess
import threading
from typing import Optional

_FONTS = {"Arial": ("Liberation Sans", "Arimo", "Nimbus Sans", "DejaVu Sans", "Noto Sans"), "Segoe UI": ("Selawik", "Open Sans", "Noto Sans", "Liberation Sans", "DejaVu Sans"),
          "Times New Roman": ("Liberation Serif", "Tinos", "Nimbus Roman", "DejaVu Serif", "Noto Serif"), "Verdana": ("DejaVu Sans", "Liberation Sans", "Noto Sans"),
          "Courier New": ("Liberation Mono", "Cousine", "Nimbus Mono PS", "DejaVu Sans Mono", "Noto Sans Mono"), "Calibri": ("Carlito", "Liberation Sans", "DejaVu Sans"),
          "Microsoft Sans Serif": ("Liberation Sans", "DejaVu Sans", "Noto Sans"), "Consolas": ("Inconsolata", "Liberation Mono", "DejaVu Sans Mono", "Noto Sans Mono")}
_lock = threading.Lock()
_found: Optional[str] = None


def find() -> str:
    global _found
    if _found is None or _found and not os.path.exists(_found):
        places = [os.environ.get("BEAMSKIN_WINE", ""), shutil.which("wine") or "", shutil.which("wine64") or "", "/opt/wine-stable/bin/wine", "/usr/lib/wine/wine64", *_protons()]
        _found = next((place for place in places if place and os.access(place, os.X_OK)), None)
    return _found or ""


def _protons() -> list:
    from utils.config_helper import linux_steam_libraries
    folders = []
    for library in linux_steam_libraries():
        for place in ("steamapps/common/Proton*", "compatibilitytools.d/*"):
            folders += glob.glob(os.path.join(glob.escape(library), place))

    def age(folder):
        return [int(n) for n in re.findall(r"\d+", os.path.basename(folder))]
    return [os.path.join(folder, "files", "bin", name) for folder in sorted(folders, key=age, reverse=True) for name in ("wine64", "wine")]


def home() -> str:
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "beamskin-studio-wine")


def _stamp() -> str:
    try:
        there = os.stat(os.path.realpath(find()))
        return f"{find()} {there.st_size} {int(there.st_mtime)}" + (" 32" if os.path.isdir("/usr/lib/i386-linux-gnu/wine") else "") + " 2"
    except OSError:
        return ""


def ready() -> bool:
    try:
        with open(os.path.join(home(), "made_with.txt"), encoding="utf-8") as f:
            return f.read() == _stamp()
    except OSError:
        return False


def runs_32() -> bool:
    try:
        return bool(os.listdir(os.path.join(home(), "drive_c", "windows", "syswow64")))
    except OSError:
        return False


def environment(setting_up: bool = False) -> dict:
    out = {**os.environ, "WINEPREFIX": home(), "WINEDEBUG": "-all", "DOTNET_SYSTEM_GLOBALIZATION_USENLS": "1", "DOTNET_gcConcurrent": "0",
           "WINEDLLOVERRIDES": "mshtml=;winemenubuilder.exe=d" + (";mscoree=" if setting_up else "")}
    files = os.path.dirname(os.path.dirname(find()))
    if os.path.basename(files) == "files":
        own = [path for name in ("lib64", "lib", "lib/x86_64-linux-gnu", "lib/i386-linux-gnu") if os.path.isdir(path := os.path.join(files, name))]
        out["LD_LIBRARY_PATH"] = ":".join([*own, *filter(None, [os.environ.get("LD_LIBRARY_PATH")])])
        out["WINEDLLPATH"] = ":".join(os.path.join(path, "wine") for path in own)
    return out


def _run(args: list, seconds: float) -> None:
    subprocess.run(args, env=environment(True), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=seconds)


def _libraries() -> None:
    files = os.path.dirname(os.path.dirname(find()))
    for path in glob.glob(os.path.join(glob.escape(files), "lib*", "vkd3d", "**", "libvkd3d*.dll"), recursive=True):
        wide = "x86_64-windows" in path or os.sep + "lib64" + os.sep in path
        place = os.path.join(home(), "drive_c", "windows", "system32" if wide else "syswow64")
        if os.path.isdir(place):
            shutil.copyfile(path, os.path.join(place, os.path.basename(path)))


def _fonts() -> None:
    try:
        told = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return
    there = {name.strip() for line in told.splitlines() for name in line.split(",")}
    pairs = [(name, next((one for one in others if one in there), "")) for name, others in _FONTS.items() if name not in there]
    lines = "".join(f'"{name}"="{other}"\r\n' for name, other in pairs if other)
    if lines:
        path = os.path.join(home(), "fonts.reg")
        with open(path, "w", encoding="utf-16", newline="") as f:
            f.write(f"Windows Registry Editor Version 5.00\r\n\r\n[HKEY_CURRENT_USER\\Software\\Wine\\Fonts\\Replacements]\r\n{lines}")
        _run([find(), "regedit", "/S", theirs(path)], 60)


def prepare() -> bool:
    if not find():
        return False
    with _lock:
        if not ready():
            os.makedirs(home(), exist_ok=True)
            try:
                _run([find(), "wineboot", "-u" if os.path.isfile(os.path.join(home(), "system.reg")) else "-i"], 240)
                _libraries()
                _fonts()
                beside = os.path.join(os.path.dirname(os.path.realpath(find())), "wineserver")
                server = beside if os.access(beside, os.X_OK) else shutil.which("wineserver")
                if server:
                    _run([server, "-w"], 60)
                if not os.path.isfile(os.path.join(home(), "drive_c", "windows", "system32", "kernel32.dll")):
                    raise OSError("its folder was not made")
                with open(os.path.join(home(), "made_with.txt"), "w", encoding="utf-8") as f:
                    f.write(_stamp())
            except (OSError, subprocess.TimeoutExpired) as e:
                print(f"[WARNING] skin_maker: wine: {type(e).__name__}: {e}")
    return True


def theirs(path: str) -> str:
    return "Z:" + os.path.abspath(path).replace("/", "\\")


def stop(process: subprocess.Popen) -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (OSError, AttributeError):
        process.kill()


__all__ = ["environment", "find", "home", "prepare", "ready", "runs_32", "stop", "theirs"]
