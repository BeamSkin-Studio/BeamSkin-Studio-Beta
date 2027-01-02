"""Starts BeamSkin Studio inside the AppImage. Everything is in it except what every desktop has: the C library, the graphics
driver's libraries, X11, fonts. Between the two are small libraries that some systems have and others don't (libxcb-cursor is the
best known one). They come along, but one is only used when the system has none of its own: that one fits the rest of the system
better. They are loaded here, before Qt asks for them by name. LD_LIBRARY_PATH would do the same, but every program that the app
starts would inherit it: the file manager, GIMP, Wine.
"""
import _ctypes
import ctypes
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ISSUES = "https://github.com/BeamSkin-Studio/BeamSkin-Studio-Linux-Beta/issues"


def stop(text: str) -> None:
    """Say why it can't start. Most people start it from the file manager, where nobody sees a terminal."""
    print(f"\nBeamSkin Studio can't start.\n\n{text}\n", file=sys.stderr, flush=True)
    for command in (["zenity", "--error", "--no-wrap", "--no-markup", "--title", "BeamSkin Studio", "--text", text],
                    ["kdialog", "--title", "BeamSkin Studio", "--error", text], ["xmessage", "-center", text],
                    ["notify-send", "--urgency=critical", "BeamSkin Studio", text]):
        if shutil.which(command[0]) and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            if subprocess.call(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) in (0, 1):
                break
    sys.exit(1)


def rows(name: str) -> list:
    with open(os.path.join(HERE, "libraries", name), encoding="ascii") as f:
        return [line.split() for line in f if line.strip()]


def there(name: str, keep: bool = True) -> bool:
    """Can it be loaded? ``keep``: and may it stay, which makes it the one that everybody else gets, too?"""
    try:
        library = ctypes.CDLL(name)
    except OSError:
        return False
    if not keep:
        _ctypes.dlclose(library._handle)
    return True


def check_system() -> None:
    needed = int(rows("glibc.txt")[0][0])
    try:
        found = [int(part) for part in os.confstr("CS_GNU_LIBC_VERSION").split()[1].split(".")[:2]]
    except (ValueError, IndexError, AttributeError, TypeError, OSError):
        return
    if found < [2, needed]:
        stop(f"This Linux is too old: its C library (glibc) is version {found[0]}.{found[1]}, and 2.{needed} or newer is needed.\n"
             "Ubuntu 22.04, Debian 12, Fedora 35 and everything newer have it.")


def load_libraries() -> None:
    """Those that this system lacks, each after the ones it needs itself."""
    try_ours = os.environ.get("BEAMSKIN_OWN_LIBRARIES") == "1"      # (to test them on a system that has all of them)
    own = []
    for folder, *names in rows("order.txt"):
        if not try_ours and all(there(name, False) for name in names):
            continue
        place = os.path.join(HERE, "libraries", folder)
        for name in names:
            if not there(os.path.join(place, name)):
                print(f"[WARNING] {name}: neither the system's nor the one in the AppImage can be loaded", file=sys.stderr)
        own.append(place)
    if own:
        os.environ["BEAMSKIN_LIBRARIES"] = ":".join(own)            # (for the process of Qt's web view, see webengine-process)
    missing = [name for (name,) in rows("system.txt") if not there(name)]
    if missing:
        stop("Your system lacks libraries that every desktop normally has:\n\n" + "\n".join(missing)
             + "\n\nInstall them with your package manager and start BeamSkin Studio again. If that doesn't help, tell us:\n" + ISSUES)


if __name__ == "__main__":
    # The app asks for its own file this way (utils/packed.py). What the program in front has set goes, so that programs which the app
    # starts are not taken for a part of this AppImage.
    told = {name: os.environ.pop(name, "") for name in ("APPIMAGE", "APPDIR", "ARGV0", "OWD")}
    sys.appimage = told["APPIMAGE"] if os.path.isfile(told["APPIMAGE"]) else ""
    check_system()
    load_libraries()
    main = os.path.join(HERE, "app", "main.py")
    sys.path.insert(0, os.path.dirname(main))
    sys.argv[0] = main
    import runpy
    runpy.run_path(main, run_name="__main__")
