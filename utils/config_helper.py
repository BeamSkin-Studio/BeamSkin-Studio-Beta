import glob
import json
import os
import re
import sys
import getpass
import platform

_BEAMNG_APP_ID = "284160"


def app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_config_types(config_file=None):
    config_types = ["Factory", "Custom", "Police"]

    if config_file is None:
        config_file = os.path.join(app_dir(), "vehicles", "carconfigs.txt")

    try:
        if os.path.exists(config_file):
            with open(config_file, 'r', encoding='utf-8') as f:
                loaded_types = [line.strip() for line in f if line.strip()]
                if loaded_types:
                    config_types = loaded_types
                    print(f"[DEBUG] Loaded {len(config_types)} config types from {config_file}")
                else:
                    print("[DEBUG] Config file empty, using defaults")
        else:
            print(f"[DEBUG] Config file not found at {config_file}, using default config types")
            os.makedirs(os.path.dirname(config_file), exist_ok=True)
            with open(config_file, 'w', encoding='utf-8') as f:
                f.write("Factory\nCustom\nPolice\n")
            print(f"[DEBUG] Created default {config_file}")
    except Exception as e:
        print(f"[DEBUG] Error loading config types: {e}, using defaults")

    return config_types

def _windows_appdata_local() -> str:
    return os.environ.get("LOCALAPPDATA") or os.path.join(
        "C:\\Users", getpass.getuser(), "AppData", "Local"
    )


def _linux_data_homes() -> list:
    home = os.path.expanduser("~")
    return [os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share"),
            os.path.join(home, ".local", "share"),
            os.path.join(home, ".var", "app", "com.valvesoftware.Steam", "data"),
            os.path.join(home, ".var", "app", "com.valvesoftware.Steam", ".local", "share"),
            os.path.join(home, "snap", "steam", "common", ".local", "share")]


def linux_steam_libraries() -> list:
    home = os.path.expanduser("~")
    roots = [os.path.join(home, ".steam", "steam"), os.path.join(home, ".steam", "root")]
    roots += [os.path.join(data, "Steam") for data in _linux_data_homes()]
    return _steam_libraries(roots)


def _steam_libraries(roots: list) -> list:
    libraries = []
    for root in roots:
        libraries.append(root)
        try:
            with open(os.path.join(root, "steamapps", "libraryfolders.vdf"), "r",
                      encoding="utf-8", errors="replace") as f:
                libraries += [path.replace("\\\\", "\\") for path in re.findall(r'"path"\s+"([^"]+)"', f.read())]
        except OSError:
            pass
    return _different(libraries)


def _beamng_ini(local: str) -> dict:
    try:
        with open(os.path.join(local, "BeamNG", "BeamNG.drive.ini"), "r", encoding="utf-8-sig",
                  errors="replace") as f:
            pairs = (line.split("=", 1) for line in f if "=" in line)
            return {key.strip().lower(): value.strip().strip('"') for key, value in pairs}
    except OSError:
        return {}


def _user_folders_in(folder: str) -> list:
    versions = sorted(glob.glob(os.path.join(glob.escape(folder), "[0-9]*")), key=_version, reverse=True)
    return [os.path.join(folder, "current"), *versions, folder]


def _moved_user_folders(local: str) -> list:
    moved = _beamng_ini(local).get("userfolder", "")
    if not moved:
        return []
    return [folder for holder in (moved, os.path.join(moved, "BeamNG.drive"),
                                  os.path.join(moved, "BeamNG", "BeamNG.drive"))
            for folder in _user_folders_in(holder)]


def linux_beamng_user_folders() -> list:
    folders = []
    locals_ = _linux_data_homes()
    for library in linux_steam_libraries():
        locals_ += glob.glob(os.path.join(glob.escape(library), "steamapps", "compatdata", _BEAMNG_APP_ID,
                                          "pfx", "drive_c", "users", "*", "AppData", "Local"))
    for local in locals_:
        folders += [folder for folder in _moved_user_folders(local) if os.path.isdir(os.path.join(folder, "mods"))]
        folders.append(os.path.join(local, "BeamNG", "BeamNG.drive", "current"))
        folders += sorted(glob.glob(os.path.join(glob.escape(local), "BeamNG.drive", "[0-9]*")), key=_version,
                          reverse=True)
    def last_used(folder: str) -> float:
        for name in ("beamng.log", "mods"):
            try:
                return os.path.getmtime(os.path.join(folder, name))
            except OSError:
                pass
        return 0.0
    return sorted(_different(folders), key=last_used, reverse=True)


def _version(folder: str) -> tuple:
    return tuple(int(n) for n in re.findall(r"\d+", os.path.basename(folder)))


def _different(folders: list) -> list:
    found = {}
    for folder in folders:
        if os.path.isdir(folder):
            found.setdefault(os.path.realpath(folder), folder)
    return list(found.values())


def is_beamng_install(path: str) -> bool:
    if not os.path.isdir(os.path.join(path, "content")):
        return False
    system = platform.system()
    windows = ["Bin64/BeamNG.drive.x64.exe", "Bin64/BeamNG.drive.exe"]
    if system == "Windows":
        return any(os.path.exists(os.path.join(path, p)) for p in windows)
    if system == "Darwin":
        return path.endswith(".app") or os.path.exists(os.path.join(path, "BeamNG.drive"))
    return any(os.path.exists(os.path.join(path, p)) for p in [
        "BinLinux/BeamNG.drive.x64", "BinLinux", *windows, "BeamNG.drive.x64", "Bin64/BeamNG.drive.x64", "BeamNG"])


def _beamng_current_path(subfolder: str) -> str:
    system = platform.system()

    if system == "Windows":
        return os.path.join(
            _windows_appdata_local(),
            "BeamNG",
            "BeamNG.drive",
            "current",
            subfolder
        )

    elif system == "Linux":
        used = linux_beamng_user_folders()
        folder = used[0] if used else os.path.join(_linux_data_homes()[0], "BeamNG", "BeamNG.drive", "current")
        return os.path.join(folder, subfolder)

    elif system == "Darwin":
        home = os.path.expanduser("~")
        return os.path.join(
            home,
            "Library",
            "Application Support",
            "BeamNG.drive",
            "current",
            subfolder
        )

    else:
        print(f"[WARNING] Unknown platform: {system}")
        home = os.path.expanduser("~")
        return os.path.join(home, ".beamng", "current", subfolder)

def get_beamng_vehicles_path():
    return _beamng_current_path("vehicles")

def get_beamng_mods_path():
    return _beamng_current_path("mods")

def _registry_value(root: str, key: str, name: str) -> str:
    try:
        import winreg
        with winreg.OpenKey(getattr(winreg, root), key) as handle:
            return str(winreg.QueryValueEx(handle, name)[0] or "")
    except (ImportError, OSError):
        return ""


def windows_steam_libraries() -> list:
    roots = [_registry_value("HKEY_LOCAL_MACHINE", r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
             _registry_value("HKEY_CURRENT_USER", r"Software\Valve\Steam", "SteamPath"),
             r"C:\Program Files (x86)\Steam"]
    return _steam_libraries([os.path.normpath(root) for root in roots if root])


def _epic_installs() -> list:
    folders = []
    manifests = os.path.join(os.environ.get("ProgramData") or "C:\\ProgramData",
                             "Epic", "EpicGamesLauncher", "Data", "Manifests")
    for path in glob.glob(os.path.join(glob.escape(manifests), "*.item")):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                item = json.load(f)
            if "beamng" in str(item.get("DisplayName", "")).lower():
                folders.append(str(item.get("InstallLocation", "")))
        except (OSError, ValueError, AttributeError):
            pass
    return folders


def get_beamng_default_install_paths():
    system = platform.system()
    paths = []

    if system == "Windows":
        paths += [_beamng_ini(_windows_appdata_local()).get("installpath", ""),
                  _registry_value("HKEY_CURRENT_USER", r"Software\BeamNG\BeamNG.drive", "rootpath")]
        paths += [os.path.join(library, "steamapps", "common", "BeamNG.drive")
                  for library in windows_steam_libraries()]
        paths += _epic_installs()
        drives = ['C:\\', 'D:\\', 'E:\\']
        for drive in drives:
            paths.append(os.path.join(drive, "Program Files (x86)", "Steam", "steamapps", "common", "BeamNG.drive"))
            paths.append(os.path.join(drive, "Program Files", "Steam", "steamapps", "common", "BeamNG.drive"))

            paths.append(os.path.join(drive, "SteamLibrary", "steamapps", "common", "BeamNG.drive"))

            paths.append(os.path.join(drive, "Program Files", "Epic Games", "BeamNG.drive"))

            paths.append(os.path.join(drive, "BeamNG.drive"))

    elif system == "Linux":
        home = os.path.expanduser("~")

        paths.extend([_beamng_ini(data).get("installpath", "") for data in _linux_data_homes()])
        paths.extend([os.path.join(library, "steamapps", "common", "BeamNG.drive")
                      for library in linux_steam_libraries()])
        paths.extend([
            "/opt/BeamNG.drive",
            os.path.join(home, "BeamNG.drive"),
            os.path.join(home, "Games", "BeamNG.drive")
        ])

    elif system == "Darwin":
        home = os.path.expanduser("~")

        paths.extend([
            os.path.join(home, "Library", "Application Support", "Steam", "steamapps", "common", "BeamNG.drive"),
            "/Applications/BeamNG.drive.app",
            os.path.join(home, "Applications", "BeamNG.drive.app")
        ])

    existing_paths = [p for p in paths if p and os.path.exists(p)]

    return existing_paths

def get_beamng_mods_default_paths():
    system = platform.system()
    home = os.path.expanduser("~")
    paths = []

    if system == "Windows":
        appdata_local = _windows_appdata_local()
        folders = _moved_user_folders(appdata_local)
        folders += [os.path.join(appdata_local, "BeamNG", "BeamNG.drive", "current")]
        folders += _user_folders_in(os.path.join(appdata_local, "BeamNG.drive"))
        folders += _user_folders_in(os.path.join(home, "Documents", "BeamNG.drive"))
        paths.extend([os.path.join(folder, "mods") for folder in folders])

    elif system == "Linux":
        paths.extend([os.path.join(folder, "mods") for folder in linux_beamng_user_folders()])

    elif system == "Darwin":
        paths.extend([
            os.path.join(home, "Library", "Application Support", "BeamNG.drive", "0.33", "mods"),
            os.path.join(home, "Library", "Application Support", "BeamNG.drive", "mods"),
            os.path.join(home, "Library", "Application Support", "BeamNG", "BeamNG.drive", "current", "mods"),
            os.path.join(home, "Library", "Application Support", "BeamNG.drive", "current", "mods"),
            os.path.join(home, "Documents", "BeamNG.drive", "mods")
        ])

    existing_paths = [p for p in paths if p and os.path.exists(p)]

    return existing_paths


def find_beamng_install() -> str:
    return next((_tidy(path) for path in get_beamng_default_install_paths() if is_beamng_install(path)), "")


def find_beamng_mods() -> str:
    return next((_tidy(path) for path in get_beamng_mods_default_paths() if os.path.isdir(path)), "")


def beamng_install_from(chosen: str) -> str:
    inside = [chosen]
    for _ in range(3):
        inside.append(os.path.dirname(inside[-1]))
    around = [os.path.join(chosen, *parts, "BeamNG.drive")
              for parts in ((), ("common",), ("steamapps", "common"))]
    return next((_tidy(path) for path in inside + around if is_beamng_install(path)), "")


def beamng_mods_from(chosen: str) -> str:
    inside = [chosen]
    for _ in range(2):
        inside.append(os.path.dirname(inside[-1]))
    for path in inside:
        if os.path.basename(os.path.normpath(path)).lower() == "mods" and os.path.isdir(path):
            return _tidy(path)
    for holder in (chosen, os.path.join(chosen, "BeamNG.drive"), os.path.join(chosen, "BeamNG", "BeamNG.drive")):
        for folder in _user_folders_in(holder):
            if os.path.isdir(os.path.join(folder, "mods")):
                return _tidy(os.path.join(folder, "mods"))
    return ""


def beamng_install_example() -> str:
    libraries = windows_steam_libraries() if platform.system() == "Windows" else \
        linux_steam_libraries() if platform.system() == "Linux" else []
    root = libraries[0] if libraries else (
        r"C:\Program Files (x86)\Steam" if platform.system() == "Windows"
        else os.path.join(os.path.expanduser("~"), ".local", "share", "Steam"))
    return os.path.join(_tidy(root), "steamapps", "common", "BeamNG.drive")


def _tidy(path: str) -> str:
    return os.path.normpath(path) if path else ""
