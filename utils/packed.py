import os
import subprocess
import sys

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def appimage() -> str:
    return getattr(sys, "appimage", "")


def one_file() -> str:
    return sys.executable if getattr(sys, "frozen", False) else appimage()


def ending() -> str:
    return ".AppImage" if appimage() else ".exe" if one_file() else ".zip"


def command() -> list:
    return [one_file()] if one_file() else [sys.executable, os.path.join(APP, "main.py")]


def independent_env() -> dict:
    env = os.environ.copy()
    for key in list(env):
        if key.startswith("_PYI_") or key in ("_MEIPASS2", "PYTHONHOME", "PYTHONPATH"):
            env.pop(key, None)
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        for key in list(env):
            value = env[key]
            if meipass.lower() in value.lower():
                kept = [p for p in value.split(os.pathsep) if meipass.lower() not in p.lower()]
                if kept:
                    env[key] = os.pathsep.join(kept)
                else:
                    env.pop(key, None)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    if "appimage_extracted" in APP:
        env["APPIMAGE_EXTRACT_AND_RUN"] = "1"
    return env


def launch_detached(args: list) -> None:
    kwargs = {"env": independent_env(), "close_fds": True, "cwd": os.path.dirname(args[0])}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
        if "appimage_extracted" in APP:
            args = ["/bin/sh", "-c", 'n=0; while [ -d "$0" ] && [ $n -lt 100 ]; do sleep 0.1; n=$((n+1)); done; exec "$@"', os.path.dirname(APP), *args]
    subprocess.Popen(args, **kwargs)


def start_part(arguments: list, **options) -> subprocess.Popen:
    env = dict(os.environ)
    if getattr(sys, "frozen", False):
        start = [sys.executable]
    elif appimage():
        start = [sys.executable, "-I", os.path.join(os.path.dirname(APP), "start.py")]
        env["APPIMAGE"] = appimage()
    else:
        start = [sys.executable, os.path.join(APP, "main.py")]
    if sys.platform == "win32":
        options["creationflags"] = subprocess.CREATE_NO_WINDOW
    else:
        options["close_fds"] = False
    return subprocess.Popen([*start, *arguments], env=env, **options)
