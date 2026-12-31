from __future__ import annotations

import glob
import os
import shutil

PAINTNET, PHOTOSHOP, GIMP = "paintnet", "photoshop", "gimp"
NAMES = {PAINTNET: "Paint.NET", PHOTOSHOP: "Photoshop", GIMP: "GIMP"}
_WINDOWS = os.name == "nt"


def _registry(root: str, path: str, name: str) -> str:
    try:
        import winreg
    except ImportError:
        return ""
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(getattr(winreg, root), path, 0, winreg.KEY_READ | view) as key:
                return str(winreg.QueryValueEx(key, name)[0])
        except OSError:
            continue
    return ""


def _keys(root: str, path: str) -> list:
    try:
        import winreg
        out = []
        with winreg.OpenKey(getattr(winreg, root), path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            for i in range(winreg.QueryInfoKey(key)[0]):
                out.append(winreg.EnumKey(key, i))
        return out
    except (ImportError, OSError):
        return []


def paintnet_folder() -> str:
    if not _WINDOWS:
        return ""
    places = [_registry("HKEY_LOCAL_MACHINE", r"SOFTWARE\paint.net", "TARGETDIR"),
              os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "paint.net")]
    packages = r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages"
    places += [_registry("HKEY_CURRENT_USER", packages + "\\" + name, "PackageRootFolder")
               for name in _keys("HKEY_CURRENT_USER", packages) if name.lower().startswith("dotpdnllc.paint.net_")]
    for place in places:
        if place and os.path.isfile(os.path.join(place, "paintdotnet.exe")):
            return os.path.normpath(place)
    return ""


def paintnet_effects() -> list:
    folder = paintnet_folder()
    documents = _registry("HKEY_CURRENT_USER", r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders", "Personal")
    documents = os.path.expandvars(documents) if documents else os.path.join(os.path.expanduser("~"), "Documents")
    places = [os.path.join(folder, "Effects")] if folder else []
    places.append(os.path.join(documents, "paint.net App Files", "Effects"))
    return [p for p in places if _WINDOWS and os.path.isdir(p)]


def gimp_console() -> str:
    if not _WINDOWS:
        for name in ("gimp-console-3.2", "gimp-console-3.0", "gimp-console-3", "gimp-console"):
            path = shutil.which(name)
            if path:
                return path
        return ""
    places = []
    for root in ("HKEY_CURRENT_USER", "HKEY_LOCAL_MACHINE"):
        places.append(_registry(root, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\GIMP-3_is1", "InstallLocation"))
    for name in ("LOCALAPPDATA", "ProgramFiles"):
        if os.environ.get(name):
            places += [os.path.join(os.environ[name], "Programs", "GIMP 3"), os.path.join(os.environ[name], "GIMP 3")]
    for place in places:
        if place:
            for path in (place, *glob.glob(os.path.join(glob.escape(place), "bin", "gimp-console-3*.exe"))):
                if path.lower().endswith(".exe") and os.path.isfile(path):
                    return os.path.normpath(path)
    return ""


def gimp_folders() -> list:
    base = os.path.join(os.environ.get("APPDATA", ""), "GIMP") if _WINDOWS else os.path.expanduser("~/.config/GIMP")
    return [p for p in sorted(glob.glob(os.path.join(glob.escape(base), "3.*")), reverse=True) if os.path.isdir(p)][:1]


def gimp_data() -> list:
    console = gimp_console()
    if not console:
        return []
    base = os.path.join(os.path.dirname(os.path.dirname(console)), "share", "gimp")
    own = [p for p in sorted(glob.glob(os.path.join(glob.escape(base), "3.*")), reverse=True) if os.path.isdir(os.path.join(p, "brushes"))][:1]
    return own + gimp_folders()


def photoshop_program() -> str:
    found = _registry("HKEY_LOCAL_MACHINE", r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Photoshop.exe", "")
    return found if found and os.path.isfile(found) else ""


def program(kind: str) -> str:
    if kind == PAINTNET:
        folder = paintnet_folder()
        return os.path.join(folder, "paintdotnet.exe") if folder else ""
    if kind == PHOTOSHOP:
        return photoshop_program()
    console = gimp_console()
    if not console:
        return ""
    for name in (os.path.basename(console).replace("-console", ""), "gimp-3.exe" if _WINDOWS else "gimp", "gimp.exe"):
        path = os.path.join(os.path.dirname(console), name)
        if os.path.isfile(path):
            return path
    return ""
