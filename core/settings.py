import os
import sys
import json
import shutil
from typing import Optional


APP_DIRNAME = "BeamSkinStudio"

_BOOTSTRAP_FILENAME = "data_location.json"

_LEGACY_MODE_FILENAME = "legacy_mode.json"

_cached_data_dir: Optional[str] = None
_cached_legacy_mode: Optional[bool] = None
_cached_bundle_path: Optional[str] = None
_cached_install_dir: Optional[str] = None
_cached_vehicles_dir: Optional[str] = None
_cached_vehicle_previews_dir: Optional[str] = None


def get_bundle_path() -> str:
    global _cached_bundle_path
    if _cached_bundle_path is not None:
        return _cached_bundle_path
    frozen = getattr(sys, "frozen", False)
    if frozen:
        result = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
        print(f"[DEBUG] get_bundle_path: frozen=True -> {result!r}")
    else:
        result = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        print(f"[DEBUG] get_bundle_path: frozen=False -> {result!r}")
    _cached_bundle_path = result
    return result


def get_install_dir() -> str:
    global _cached_install_dir
    if _cached_install_dir is not None:
        return _cached_install_dir
    frozen = getattr(sys, "frozen", False)
    if frozen:
        result = os.path.dirname(sys.executable)
        print(f"[DEBUG] get_install_dir: frozen=True -> {result!r}")
    elif getattr(sys, "appimage", ""):
        result = os.path.dirname(sys.appimage)
        print(f"[DEBUG] get_install_dir: AppImage -> {result!r}")
    else:
        result = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        print(f"[DEBUG] get_install_dir: frozen=False -> {result!r}")
    _cached_install_dir = result
    return result


def _default_data_dir() -> str:
    system = sys.platform
    print(f"[DEBUG] _default_data_dir: platform={system!r}")
    if system == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming")
    elif system == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    result = os.path.join(base, APP_DIRNAME)
    print(f"[DEBUG] _default_data_dir: base={base!r} -> {result!r}")
    return result


def _bootstrap_path() -> str:
    path = os.path.join(_default_data_dir(), _BOOTSTRAP_FILENAME)
    print(f"[DEBUG] _bootstrap_path: {path!r}")
    return path


def _read_bootstrap() -> Optional[str]:
    path = _bootstrap_path()
    print(f"[DEBUG] _read_bootstrap: reading {path!r}")
    if not os.path.exists(path):
        print("[DEBUG] _read_bootstrap: file does not exist -> None")
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        custom = data.get("data_dir")
        print(f"[DEBUG] _read_bootstrap: data_dir={custom!r}")
        result = custom if custom and os.path.isdir(custom) else None
        print(f"[DEBUG] _read_bootstrap: returning {result!r}")
        return result
    except Exception as e:
        print(f"[WARNING] settings: could not read data-location bootstrap file: {e}")
        return None


def _write_bootstrap(custom_dir: Optional[str]) -> None:
    print(f"[DEBUG] _write_bootstrap: custom_dir={custom_dir!r}")
    default_dir = _default_data_dir()
    os.makedirs(default_dir, exist_ok=True)
    try:
        with open(_bootstrap_path(), "w", encoding="utf-8") as f:
            json.dump({"data_dir": custom_dir}, f, indent=2)
        print(f"[DEBUG] _write_bootstrap: write successful to {_bootstrap_path()!r}")
    except Exception as e:
        print(f"[WARNING] settings: could not write data-location bootstrap file: {e}")


def _legacy_mode_path() -> str:
    path = os.path.join(_default_data_dir(), _LEGACY_MODE_FILENAME)
    print(f"[DEBUG] _legacy_mode_path: {path!r}")
    return path


def _read_legacy_mode() -> bool:
    path = _legacy_mode_path()
    print(f"[DEBUG] _read_legacy_mode: reading {path!r}")
    if not os.path.exists(path):
        print("[DEBUG] _read_legacy_mode: file does not exist -> False")
        return False
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        result = bool(data.get("enabled", False))
        print(f"[DEBUG] _read_legacy_mode: enabled={result}")
        return result
    except Exception as e:
        print(f"[WARNING] settings: could not read legacy-mode marker: {e}")
        return False


def _write_legacy_mode(enabled: bool) -> None:
    print(f"[DEBUG] _write_legacy_mode: enabled={enabled}")
    default_dir = _default_data_dir()
    os.makedirs(default_dir, exist_ok=True)
    try:
        with open(_legacy_mode_path(), "w", encoding="utf-8") as f:
            json.dump({"enabled": enabled}, f, indent=2)
        print(f"[DEBUG] _write_legacy_mode: write successful to {_legacy_mode_path()!r}")
    except Exception as e:
        print(f"[WARNING] settings: could not write legacy-mode marker: {e}")


def is_legacy_mode() -> bool:
    global _cached_legacy_mode
    if _cached_legacy_mode is None:
        print("[DEBUG] is_legacy_mode: cache empty, reading from disk")
        _cached_legacy_mode = _read_legacy_mode()
    return _cached_legacy_mode


def set_legacy_mode(enabled: bool) -> None:
    print(f"[DEBUG] set_legacy_mode: called with enabled={enabled}")
    global _cached_legacy_mode, _cached_data_dir, _cached_vehicles_dir, _cached_vehicle_previews_dir
    _write_legacy_mode(enabled)
    _cached_legacy_mode = enabled
    print(f"[DEBUG] set_legacy_mode: cache updated to {enabled}, clearing _cached_data_dir "
          f"(was {_cached_data_dir!r})")
    _cached_data_dir = None
    _cached_vehicles_dir = None
    _cached_vehicle_previews_dir = None
    _reload_app_settings()
    _reload_added_vehicles()
    print("[DEBUG] set_legacy_mode: app_settings and added_vehicles reloaded")


def _legacy_root_data_dir() -> str:
    path = os.path.join(get_install_dir(), "data")
    print(f"[DEBUG] _legacy_root_data_dir: {path!r}")
    return path


def _legacy_root_vehicles_dir() -> str:
    path = os.path.join(get_install_dir(), "vehicles")
    print(f"[DEBUG] _legacy_root_vehicles_dir: {path!r}")
    return path


def _legacy_root_vehicle_previews_dir() -> str:
    path = os.path.join(get_install_dir(), "gui", "images", "vehicles")
    print(f"[DEBUG] _legacy_root_vehicle_previews_dir: {path!r}")
    return path


def get_data_dir() -> str:
    global _cached_data_dir
    if _cached_data_dir and os.path.isdir(_cached_data_dir):
        return _cached_data_dir

    print("[DEBUG] get_data_dir: cache empty or stale, resolving")

    if is_legacy_mode():
        chosen = _legacy_root_data_dir()
        print(f"[DEBUG] get_data_dir: legacy mode active -> {chosen!r}")
        os.makedirs(chosen, exist_ok=True)
        _cached_data_dir = chosen
        return chosen

    custom = _read_bootstrap()
    chosen = custom or _default_data_dir()
    print(f"[DEBUG] get_data_dir: custom={custom!r} -> chosen={chosen!r}")
    os.makedirs(chosen, exist_ok=True)
    _cached_data_dir = chosen
    return chosen


def data_dir_from(chosen: str) -> str:
    current = os.path.normcase(os.path.abspath(get_data_dir()))
    wanted = os.path.normcase(os.path.abspath(chosen))
    if wanted == current:
        return get_data_dir()
    if wanted.startswith(current + os.sep):
        return ""
    try:
        trial = os.path.join(chosen, f"beamskin_write_test_{os.getpid()}.tmp")
        with open(trial, "x"):
            pass
        os.remove(trial)
        names = os.listdir(chosen)
    except OSError as e:
        print(f"[DEBUG] data_dir_from: {chosen!r} cannot hold the data: {e}")
        return ""
    if (not names or "app_settings.json" in names
            or os.path.basename(os.path.abspath(chosen)).lower() == APP_DIRNAME.lower()):
        return chosen
    inside = os.path.join(chosen, APP_DIRNAME)
    return get_data_dir() if os.path.normcase(os.path.abspath(inside)) == current else inside


def set_data_dir(new_dir: str, migrate: bool = True) -> bool:
    print(f"[DEBUG] set_data_dir: called with new_dir={new_dir!r} migrate={migrate}")
    global _cached_data_dir
    new_dir = os.path.abspath(new_dir)
    print(f"[DEBUG] set_data_dir: resolved abs new_dir={new_dir!r}")
    os.makedirs(new_dir, exist_ok=True)

    was_legacy = is_legacy_mode()
    print(f"[DEBUG] set_data_dir: was_legacy={was_legacy}")
    if was_legacy:
        _write_legacy_mode(False)
        global _cached_legacy_mode
        _cached_legacy_mode = False
        print("[DEBUG] set_data_dir: legacy mode turned off")

    ok = True
    if migrate:
        old_dir = os.path.abspath(_legacy_root_data_dir() if was_legacy else get_data_dir())
        print(f"[DEBUG] set_data_dir: old_dir={old_dir!r}")
        if os.path.isdir(old_dir) and old_dir != new_dir:
            print(f"[DEBUG] set_data_dir: migrating contents of {old_dir!r} -> {new_dir!r}")
            copied = 0
            try:
                for name in os.listdir(old_dir):
                    if name == _BOOTSTRAP_FILENAME:
                        print(f"[DEBUG] set_data_dir: skipping bootstrap file {name!r}")
                        continue
                    src = os.path.join(old_dir, name)
                    dst = os.path.join(new_dir, name)
                    if os.path.isdir(src):
                        shutil.copytree(src, dst, dirs_exist_ok=True)
                    else:
                        shutil.copy2(src, dst)
                    copied += 1
                print(f"[DEBUG] set_data_dir: migration copy loop complete, {copied} entries copied")
            except Exception as e:
                print(f"[WARNING] settings: migration to {new_dir} incomplete: {e}")
                ok = False

            if ok and not was_legacy and not new_dir.startswith(old_dir + os.sep):
                print(f"[DEBUG] set_data_dir: removing old data dir {old_dir!r}")
                try:
                    shutil.rmtree(old_dir)
                    print("[DEBUG] set_data_dir: old data dir removed")
                except Exception as e:
                    print(f"[WARNING] settings: could not remove old data dir {old_dir}: {e}")
            else:
                print(f"[DEBUG] set_data_dir: not removing old_dir "
                      f"(ok={ok} was_legacy={was_legacy})")
        else:
            print(f"[DEBUG] set_data_dir: nothing to migrate "
                  f"(isdir={os.path.isdir(old_dir)}, same_dir={old_dir == new_dir})")

    _write_bootstrap(new_dir)
    _cached_data_dir = new_dir
    global _cached_vehicles_dir, _cached_vehicle_previews_dir
    _cached_vehicles_dir = None
    _cached_vehicle_previews_dir = None
    print(f"[DEBUG] set_data_dir: _cached_data_dir set to {new_dir!r}")
    _reload_app_settings()
    _reload_added_vehicles()
    print(f"[DEBUG] set_data_dir: returning ok={ok}")
    return ok


def skin_template_dir(carid: str, suffix: str = "", vehicles_dir: str = "") -> str:
    car_dir = os.path.join(vehicles_dir or get_vehicles_dir(), carid)
    name = f"SKINNAME{suffix.upper()}"
    path = os.path.join(car_dir, name)
    if not os.path.isdir(path):
        try:
            for entry in os.listdir(car_dir):
                if entry.lower() == name.lower() and os.path.isdir(os.path.join(car_dir, entry)):
                    return os.path.join(car_dir, entry)
        except OSError:
            pass
    return path


def shipped_vehicles_dir() -> str:
    return os.path.join(get_bundle_path(), "vehicles")


def _added_by_user(carid: str, suffix: str = "") -> bool:
    if carid.lower() in (added.lower() for added in added_vehicles):
        return True
    if not suffix:
        return False
    from core.config import user_variant_info
    return bool(user_variant_info(carid, suffix))


def vehicle_roots(carid: str, suffix: str = "") -> list:
    shipped, own = shipped_vehicles_dir(), get_vehicles_dir()
    if os.path.normcase(shipped) == os.path.normcase(own):
        return [own]
    return [own, shipped] if _added_by_user(carid, suffix) else [shipped, own]


def find_template_dir(carid: str, suffix: str = "") -> str:
    for root in vehicle_roots(carid, suffix):
        folder = skin_template_dir(carid, suffix, root)
        if os.path.isdir(folder):
            return folder
    return skin_template_dir(carid, suffix)


def get_vehicles_dir() -> str:
    global _cached_vehicles_dir
    if _cached_vehicles_dir is not None:
        return _cached_vehicles_dir
    if is_legacy_mode():
        path = _legacy_root_vehicles_dir()
    else:
        path = os.path.join(get_data_dir(), "vehicles")
    print(f"[DEBUG] get_vehicles_dir: {path!r}")
    os.makedirs(path, exist_ok=True)
    _cached_vehicles_dir = path
    return path


def get_vehicle_previews_dir() -> str:
    global _cached_vehicle_previews_dir
    if _cached_vehicle_previews_dir is not None:
        return _cached_vehicle_previews_dir
    if is_legacy_mode():
        path = _legacy_root_vehicle_previews_dir()
    else:
        path = os.path.join(get_data_dir(), "vehicle_previews")
    print(f"[DEBUG] get_vehicle_previews_dir: {path!r}")
    os.makedirs(path, exist_ok=True)
    _cached_vehicle_previews_dir = path
    return path


def get_project_registry_path() -> str:
    path = os.path.join(get_data_dir(), "project_registry.json")
    print(f"[DEBUG] get_project_registry_path: {path!r}")
    return path


def get_projects_dir() -> str:
    path = os.path.join(get_data_dir(), "projects")
    print(f"[DEBUG] get_projects_dir: {path!r}")
    os.makedirs(path, exist_ok=True)
    return path


def get_settings_path() -> str:
    path = os.path.join(get_data_dir(), "app_settings.json")
    print(f"[DEBUG] get_settings_path: {path!r}")
    return path


def get_added_vehicles_path() -> str:
    path = os.path.join(get_vehicles_dir(), "added_vehicles.json")
    print(f"[DEBUG] get_added_vehicles_path: {path!r}")
    return path


_COPIED_BODIES = {
    "eu_trailers": ("s",), "md_series": ("ambulance", "armor", "box", "bus"), "midtruck": ("ambulance",),
    "percheron": ("box",), "pickup": ("ambulance", "box"), "us_semi": ("cargobox", "nobox"),
    "van": ("amb", "ambulance", "box"), "vivace": ("ardente",),
}


def _same_place(one: str, other: str) -> bool:
    try:
        return os.path.samefile(one, other)
    except OSError:
        return False


def _users_own(vehicles: str) -> Optional[tuple]:
    path = os.path.join(vehicles, "added_vehicles.json")
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            listed = json.load(f)
        variants = listed.get("__variants__") or {}
        bodies = {tuple(key.lower().rsplit("__", 1)) for key in variants}
        bodies |= {(str(v.get("carid", "")).lower(), str(v.get("suffix", "")).lower()) for v in variants.values()}
        return {carid.lower() for carid in listed}, bodies
    except FileNotFoundError:
        return set(), set()
    except (OSError, ValueError, AttributeError) as e:
        print(f"[WARNING] settings: {path!r} can't be read, copies of the app's files stay: {type(e).__name__}: {e}")
        return None


def _remove(path: str) -> bool:
    try:
        if os.path.isdir(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
        return True
    except OSError as e:
        print(f"[WARNING] settings: could not remove {path!r}: {e}")
        return False


def _copied_cars(folder: str, shipped: str) -> list:
    from core.config import VEHICLE_IDS
    if not os.path.isdir(folder) or not os.path.isdir(shipped) or _same_place(folder, shipped):
        return []
    found = []
    for name in os.listdir(folder):
        carid, there, ours = name.lower(), os.path.join(folder, name), os.path.join(shipped, name.lower())
        if carid in VEHICLE_IDS and os.path.isdir(there) and os.path.isdir(ours) and not _same_place(there, ours):
            found.append((carid, there, ours))
    return found


def _remove_template_copies(vehicles: str) -> int:
    shipped = shipped_vehicles_dir()
    found = _copied_cars(vehicles, shipped)
    own = _users_own(vehicles) if found else None
    if own is None:
        return 0
    cars, bodies = own
    removed = 0
    for carid, folder, _ours in found:
        if carid in cars:
            continue
        copies = {"info_skinname.json", "skinname.jpg"} | {
            f"skinname{body}" for body in ("", *_COPIED_BODIES.get(carid, ())) if (carid, body) not in bodies}
        for entry in os.listdir(folder):
            if entry.lower() in copies:
                removed += _remove(os.path.join(folder, entry))
        if not os.listdir(folder):
            _remove(folder)
    for name in ("carconfigs.txt", ".builtin_vehicle_templates_version"):
        if os.path.isfile(os.path.join(vehicles, name)):
            removed += _remove(os.path.join(vehicles, name))
    return removed


def _remove_picture_copies(previews: str) -> int:
    import filecmp
    removed = 0
    for carid, folder, ours in _copied_cars(previews, os.path.join(get_bundle_path(), "gui", "images", "vehicles")):
        names = {"default", *(name for body in _COPIED_BODIES.get(carid, ()) for name in (body, f"default{body}"))}
        for name in os.listdir(folder):
            copy, original = os.path.join(folder, name), os.path.join(ours, name)
            if (os.path.splitext(name)[0].lower() in names and os.path.isfile(copy) and os.path.isfile(original)
                    and filecmp.cmp(copy, original, shallow=False)):
                removed += _remove(copy)
        if not os.listdir(folder):
            _remove(folder)
    return removed


def remove_shipped_copies(data_dir: str = "") -> int:
    if not data_dir and is_legacy_mode():
        return 0
    vehicles = os.path.join(data_dir, "vehicles") if data_dir else get_vehicles_dir()
    previews = os.path.join(data_dir, "vehicle_previews") if data_dir else get_vehicle_previews_dir()
    removed = 0
    for step, folder in ((_remove_template_copies, vehicles), (_remove_picture_copies, previews)):
        try:
            removed += step(folder)
        except OSError as e:
            print(f"[WARNING] settings: {step.__name__}: {type(e).__name__}: {e}")
    if removed:
        print(f"[DEBUG] settings: {removed} copies of the app's own files removed from the data folder")
    return removed


def prepare_data_folder() -> None:
    shipped = shipped_vehicles_dir()
    if not os.path.isdir(shipped):
        print(f"[ERROR] prepare_data_folder: the app's vehicles folder was not found at "
              f"{shipped!r} — this build is missing its packaged vehicle "
              f"templates (packaging bug: check the 'datas' entry in the .spec file "
              f"matches the folder name 'vehicles').")
    remove_shipped_copies()
    get_projects_dir()


_DEFAULT_SETTINGS = {
    "setup_complete": False,
    "beamng_install": "",
    "mods_folder": "",
    "theme_mode": "dark",
    "texture_previews_enabled": True,
    "preview_renderer": "auto",
}

app_settings: dict = dict(_DEFAULT_SETTINGS)


def _reload_app_settings() -> None:
    path = get_settings_path()
    print(f"[DEBUG] _reload_app_settings: reading {path!r}")
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            app_settings.clear()
            app_settings.update({**_DEFAULT_SETTINGS, **loaded})
            print(f"[DEBUG] _reload_app_settings: loaded keys={list(loaded.keys())}, "
                  f"merged app_settings={app_settings}")
            return
        except Exception as e:
            print(f"[WARNING] settings: could not read {path}: {e}")
    print("[DEBUG] _reload_app_settings: file missing or unreadable, using defaults")
    app_settings.clear()
    app_settings.update(_DEFAULT_SETTINGS)


def save_settings():
    path = get_settings_path()
    print(f"[DEBUG] save_settings: writing to {path!r} app_settings={app_settings}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(app_settings, f, indent=4)
    print("[DEBUG] save_settings: write successful")


_reload_app_settings()


added_vehicles: dict = {}


def _reload_added_vehicles() -> None:
    global added_vehicles
    path = get_added_vehicles_path()
    print(f"[DEBUG] _reload_added_vehicles: reading {path!r}")
    if not os.path.exists(path):
        print("[DEBUG] _reload_added_vehicles: file does not exist, creating empty one")
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump({}, f)
        except Exception as e:
            print(f"[WARNING] settings: could not create {path}: {e}")
            added_vehicles = {}
            return
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        added_vehicles = {k: v for k, v in (raw or {}).items()
                          if not str(k).startswith("__") and isinstance(v, str)}
        print(f"[DEBUG] _reload_added_vehicles: loaded {len(added_vehicles)} vehicle(s)")
    except Exception as e:
        print(f"[DEBUG] _reload_added_vehicles: ERROR reading {path!r}: {e} — using empty dict")
        added_vehicles = {}


_reload_added_vehicles()


def set_beamng_paths(beamng_install: str = None, mods_folder: str = None):
    print(f"[DEBUG] set_beamng_paths: called with beamng_install={beamng_install!r} "
          f"mods_folder={mods_folder!r}")
    if beamng_install is not None:
        app_settings["beamng_install"] = beamng_install
        print(f"[DEBUG] BeamNG install path set to: {beamng_install}")

    if mods_folder is not None:
        app_settings["mods_folder"] = mods_folder
        print(f"[DEBUG] Mods folder path set to: {mods_folder}")

    save_settings()
    return True

def get_beamng_install_path() -> str:
    value = app_settings.get("beamng_install", "")
    print(f"[DEBUG] get_beamng_install_path: {value!r}")
    return value

def get_mods_folder_path() -> str:
    value = app_settings.get("mods_folder", "")
    print(f"[DEBUG] get_mods_folder_path: {value!r}")
    return value

def is_setup_complete() -> bool:
    value = app_settings.get("setup_complete", False)
    print(f"[DEBUG] is_setup_complete: {value}")
    return value

def mark_setup_complete():
    app_settings["setup_complete"] = True
    save_settings()
    print("[DEBUG] First-time setup marked as complete")


def get_preview_renderer() -> str:
    value = str(app_settings.get("preview_renderer", "auto") or "auto")
    print(f"[DEBUG] get_preview_renderer: {value!r}")
    return value


def set_preview_renderer(value: str):
    print(f"[DEBUG] set_preview_renderer: {value!r}")
    app_settings["preview_renderer"] = str(value or "auto")
    save_settings()


def is_discord_presence_enabled() -> bool:
    return bool(app_settings.get("discord_presence", True))


def set_discord_presence_enabled(enabled: bool):
    print(f"[DEBUG] set_discord_presence_enabled: {bool(enabled)}")
    app_settings["discord_presence"] = bool(enabled)
    save_settings()


def _int_setting(key: str, default: int) -> int:
    try:
        return max(0, int(app_settings.get(key, default)))
    except (TypeError, ValueError):
        return default


def get_preview_ram_limit_mb() -> int:
    return _int_setting("preview_ram_limit_mb", 0)


def set_preview_ram_limit_mb(mb: int):
    print(f"[DEBUG] set_preview_ram_limit_mb: {mb}")
    app_settings["preview_ram_limit_mb"] = max(0, int(mb))
    save_settings()


def get_preview_vram_limit_mb() -> int:
    return _int_setting("preview_vram_limit_mb", 0)


def set_preview_vram_limit_mb(mb: int):
    print(f"[DEBUG] set_preview_vram_limit_mb: {mb}")
    app_settings["preview_vram_limit_mb"] = max(0, int(mb))
    save_settings()


CACHE_OFF = -1


def get_cache_disk_limit_gb() -> int:
    try:
        return max(CACHE_OFF, int(app_settings.get("cache_disk_limit_gb", 10)))
    except (TypeError, ValueError):
        return 10


def set_cache_disk_limit_gb(gb: int):
    print(f"[DEBUG] set_cache_disk_limit_gb: {gb}")
    app_settings["cache_disk_limit_gb"] = max(CACHE_OFF, int(gb))
    save_settings()
