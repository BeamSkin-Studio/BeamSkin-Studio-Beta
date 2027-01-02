"""Makes the AppImage of BeamSkin Studio: one file that holds the app, Python and all packages, and runs on nearly every Linux desktop.
It is put together from finished parts, so it works on Windows as well as on Linux, and nothing of it is started here.

    python native/appimage/build.py                                       dist/BeamSkin-Studio-Linux.AppImage from this folder
    python native/appimage/build.py --app <folder> --out <file>           from another copy of the app
    python native/appimage/build.py --renew                               write packages.json anew, with the versions of the packages
                                                                          that are installed here (those an .exe gets)

Needed: Python 3.9 or newer with the packages "zstandard" and "Pillow", and the internet the first time (about 340 MB). Everything
that is not written by us is in packages.json with its address and SHA-256, and a file with another checksum is refused. Python comes
from python-build-standalone, the packages from pypi.org, the small system libraries from Debian 11, the program in front of it
all from the AppImage project.

With Python 3.11 here the app is compiled as well, otherwise it starts a little slower.
"""
import argparse
import ast
import hashlib
import importlib._bootstrap_external as pyc
import importlib.util
import io
import json
import lzma
import os
import re
import struct
import sys
import tarfile
import time
import urllib.request
import zipfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import squashfs
from squashfs import File, Link

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache"), "BeamSkinStudio", "build_packages")
PACKAGES = os.path.join(HERE, "packages.json")
PYTHON, PYTHON_MAGIC = "3.11", 3495                     # (the second: how Python 3.11 marks compiled files)
SITE = f"python/lib/python{PYTHON}/site-packages/"
START = SITE + "PySide6/"

# The modules of Qt that the app imports. What those need themselves is found out.
QT_MODULES = ("QtCore", "QtGui", "QtWidgets", "QtNetwork", "QtSvg", "QtQml", "QtPrintSupport", "QtOpenGL", "QtOpenGLWidgets",
              "QtDBus", "QtWebEngineCore", "QtWebEngineWidgets")
QT_PLUGINS = ("platforms/libqxcb", "platforms/libqwayland", "platforms/libqoffscreen", "xcbglintegrations/", "wayland-shell-integration/",
              "wayland-decoration-client/", "wayland-graphics-integration-client/", "platforminputcontexts/libcompose",
              "platforminputcontexts/libibus", "platformthemes/", "imageformats/", "iconengines/", "tls/", "printsupport/", "networkinformation/")
LANGUAGES = ("en", "es", "pt", "sv", "zh")              # (of the app)

# Left out of Python and the packages: what only programmers use, and another library for windows
NOT_NEEDED = re.compile(
    r"python/(?!bin/python3\.11$|lib/python3\.11/|LICENSE)|python/lib/python3\.11/(test|idlelib|lib2to3|ensurepip|tkinter|turtledemo|pydoc_data|"
    r"config-[^/]*|site-packages/(pip|setuptools|pkg_resources|_distutils_hack|distutils-precedence)[^/]*)(/|$)|.*/lib-dynload/(_tkinter|_curses|readline|_crypt)|.*\.(pyi|a|exe|pyc|debug)$|"
    r".*/(tests|testing/data|__pycache__)/|.*/site-packages/(numpy/.*/tests|wgpu/__pyinstaller|bin|imageio/resources)/")

# Libraries of the system. Those of every desktop are never brought along (the graphics driver's have to be the system's own).
SYSTEM = {"ld-linux-x86-64.so.2", "libc.so.6", "libm.so.6", "libdl.so.2", "libpthread.so.0", "librt.so.1", "libutil.so.1", "libresolv.so.2",
          "libgcc_s.so.1", "libstdc++.so.6", "libz.so.1", "libexpat.so.1", "libGL.so.1", "libEGL.so.1", "libgbm.so.1",
          "libdrm.so.2", "libX11.so.6", "libX11-xcb.so.1", "libxcb.so.1", "libfontconfig.so.1", "libfreetype.so.6", "libglib-2.0.so.0",
          "libdbus-1.so.3", "libudev.so.1", "libasound.so.2", "libgssapi_krb5.so.2", "libwayland-client.so.0"}
# Only needed by parts of Qt that are for such a system: on another one, Qt leaves them alone
OPTIONAL = re.compile(r".*/plugins/(platformthemes/libqgtk3|printsupport/|networkinformation/|wayland-|platforms/libqwayland|xcbglintegrations/)")
# These only work with others of the same version: when a system lacks one of them, all are ours
TOGETHER = {"nss": ("libnspr4.so", "libplc4.so", "libplds4.so", "libnssutil3.so", "libnss3.so", "libsmime3.so", "libssl3.so"),
            "xkbcommon": ("libxkbcommon.so.0", "libxkbcommon-x11.so.0"), "brotli": ("libbrotlicommon.so.1", "libbrotlidec.so.1")}


def say(text):
    print(text, flush=True)


# ------------------------------------------------------------------------------------- the parts
def fetched(part: dict) -> str:
    """Where one of the files in packages.json is. It is loaded once, and never used when it is not the file it should be."""
    path = os.path.join(STORE, part["sha256"][:16] + "_" + re.sub(r"[^\w.+-]", "_", part["address"].rsplit("/", 1)[-1]))
    if not os.path.isfile(path) or _sha256(path) != part["sha256"]:
        say(f"  loading {part['name']} {part['version']}")
        os.makedirs(STORE, exist_ok=True)
        half = path + ".part"
        made = hashlib.sha256()
        with urllib.request.urlopen(urllib.request.Request(part["address"], headers={"User-Agent": "Mozilla/5.0"}), timeout=120) as f, open(half, "wb") as out:
            while block := f.read(1 << 20):
                made.update(block)
                out.write(block)
        if made.hexdigest() != part["sha256"]:
            os.remove(half)
            sys.exit(f"{part['name']} {part['version']} is not the file it should be.\n  expected {part['sha256']}\n  got      {made.hexdigest()}")
        os.replace(half, path)
    return path


def _sha256(path: str) -> str:
    made = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            made.update(block)
    return made.hexdigest()


def kept(data: bytes, program: bool = False) -> File:
    return File(lambda: data, program)


def python_files(path: str) -> dict:
    found = {}
    with tarfile.open(path) as tar:
        for entry in tar:
            if NOT_NEEDED.match(entry.name):
                continue
            if entry.isfile():
                found[entry.name] = kept(tar.extractfile(entry).read(), bool(entry.mode & 0o100))
            elif entry.issym():
                found[entry.name] = Link(entry.linkname)
    return found


def package_files(path: str) -> dict:
    """A package for Python (a .whl file)."""
    found = {}
    with zipfile.ZipFile(path) as z:
        for entry in z.infolist():
            name = SITE + entry.filename
            if entry.is_dir() or NOT_NEEDED.match(name) or ".data/" in entry.filename or entry.filename.endswith((".dist-info/RECORD", ".dist-info/WHEEL")):
                continue
            if entry.filename.startswith("PySide6/") and not _of_qt(entry.filename[8:]):
                continue
            found[name] = kept(z.read(entry), bool(entry.external_attr >> 16 & 0o100))
    return found


def _of_qt(name: str) -> bool:
    """A first choice. Which of the libraries stay is decided in ``only_used``."""
    if "/" not in name:
        return name.endswith((".py", ".so")) or ".so." in name
    top, rest = name.split("/", 1)
    if top == "support":
        return name.endswith(".py")
    if top != "Qt":
        return False
    if rest.startswith("translations/qtwebengine_locales/"):
        return rest.rsplit("/", 1)[-1].startswith(LANGUAGES)
    if rest.startswith("translations/"):
        return bool(re.search(r"/(qt|qtbase)_(" + "|".join(LANGUAGES) + r")[_.]", rest))
    if rest.startswith("plugins/"):
        return rest[8:].startswith(QT_PLUGINS)
    return rest.startswith("lib/") or rest == "libexec/QtWebEngineProcess" or rest.startswith("resources/") and ".debug." not in rest


def library_files(path: str) -> dict:
    """The libraries in a package of Debian (a .deb file), by their names, and its license."""
    with open(path, "rb") as f:
        data = f.read()
    at, inner = 8, {}
    while at < len(data):                               # (an "ar" archive)
        name, size = data[at:at + 16].decode().strip().rstrip("/"), int(data[at + 48:at + 58])
        inner[name] = data[at + 60:at + 60 + size]
        at += 60 + size + size % 2
    found, links = {}, {}
    with tarfile.open(fileobj=io.BytesIO(lzma.decompress(inner["data.tar.xz"]))) as tar:
        for entry in tar:
            place = entry.name.lstrip("./")
            inside = re.fullmatch(r"(?:usr/)?lib/x86_64-linux-gnu/(.+)", place)
            if inside and entry.isfile():
                found[inside[1]] = tar.extractfile(entry).read()
            elif inside and entry.issym():
                links[inside[1]] = entry.linkname
            elif place.endswith("/copyright") and entry.isfile():
                found["copyright"] = tar.extractfile(entry).read()
    for name, to in links.items():
        if to in found:
            found[name] = found[to]
    return found


# ------------------------------------------------------------------------------------- libraries of Linux
def needs(data: bytes) -> list:
    """The libraries that a program or library of Linux names, None when it is neither."""
    if data[:5] != b"\x7fELF\x02":
        return None
    table, count = struct.unpack_from("<Q", data, 32)[0], struct.unpack_from("<H", data, 56)[0]
    loaded, dynamic = [], None
    for i in range(count):
        kind, _flags, offset, address, _physical, size, _memory, _align = struct.unpack_from("<IIQQQQQQ", data, table + 56 * i)
        if kind == 1:
            loaded.append((address, offset, size))
        elif kind == 2:
            dynamic = offset, size
    if not dynamic:
        return []
    rows = [struct.unpack_from("<qQ", data, dynamic[0] + i) for i in range(0, dynamic[1], 16)]
    where = next(value for kind, value in rows if kind == 5)
    texts = next(offset + where - address for address, offset, size in loaded if address <= where < address + size)
    return [data[texts + value:data.index(b"\0", texts + value)].decode() for kind, value in rows if kind == 1]


def only_used(files: dict) -> dict:
    """Without the modules and libraries of Qt that nothing of ours uses. {name of a library: its path} comes with it."""
    libraries = {path: needs(files[path].read()) for path in files if isinstance(files[path], File) and (".so" in path or path.endswith("/QtWebEngineProcess"))}
    by_name = {path.rsplit("/", 1)[-1]: path for path in libraries}
    todo = [f"{START}{name}.abi3.so" for name in QT_MODULES]
    todo += [path for path in libraries if not path.startswith(START) or "/plugins/" in path or "/libexec/" in path]
    used = set()
    while todo:
        path = todo.pop()
        if path in used or path not in libraries:
            continue
        used.add(path)
        todo += [by_name[name] for name in libraries[path] or () if name in by_name]
        module = re.fullmatch(re.escape(START) + r"(Qt\w+)\.abi3\.so", path)
        if module:                                      # (a module of PySide imports others when it is loaded: its description names them)
            todo += [f"{START}{name}.abi3.so" for name in _imports[module[1]]]
    return {path: one for path, one in files.items() if path not in libraries or path in used}


_imports: dict = {}


def read_imports(path: str) -> None:
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            module = re.fullmatch(r"PySide6/(Qt\w+)\.pyi", name)
            if module:
                found = ast.walk(ast.parse(z.read(name)))
                _imports[module[1]] = {a.name.split(".")[1] for n in found if isinstance(n, ast.Import) for a in n.names if a.name.startswith("PySide6.")}


def system_libraries(files: dict, parts: list) -> dict:
    """The libraries that may be missing on a system, and the lists that start.py reads."""
    wanted: dict = {}                                   # {library that is not in the AppImage: who needs it}
    have = {path.rsplit("/", 1)[-1] for path in files}
    for path, one in files.items():
        if isinstance(one, File) and (".so" in path or one.program):
            for name in needs(one.read()) or ():
                if name not in have:
                    wanted.setdefault(name, []).append(path)
    found, made, licenses = {}, {}, {}
    for part in parts:
        inside = library_files(fetched(part))
        licenses[f"licenses/{part['name']}.txt"] = kept(inside.pop("copyright"))
        found.update({name: data for name, data in inside.items() if name in part.get("only", (name,))})
    groups = {folder: [name for name in names if name in found] for folder, names in TOGETHER.items()}
    grouped = {name: folder for folder, names in groups.items() for name in names}
    groups.update({name: [name] for name in found if re.fullmatch(r"lib[^/]+\.so\.\d+", name) and name not in grouped})
    inner = {folder: {need for name in names for need in needs(found[name])} for folder, names in groups.items()}
    order, todo = [], sorted(groups)
    while todo:                                         # (each after those it needs)
        ready = [folder for folder in todo if not any(other != folder and inner[folder] & set(groups[other]) for other in todo)]
        if not ready:
            sys.exit(f"These libraries need each other: {todo}")
        order += ready
        todo = [folder for folder in todo if folder not in ready]
    for folder in order:
        for name in groups[folder]:
            made[f"libraries/{folder}/{name}"] = kept(found[name])
    for name, data in found.items():                    # (NSS loads some of its parts later, from the folder "nss")
        if name.startswith("nss/"):
            made[f"libraries/nss/{name}"] = made[f"libraries/nss/{name[4:]}"] = kept(data)
    ours = {name for names in groups.values() for name in names}
    wanted.update({need: [folder] for folder in order for need in inner[folder] if need not in ours and need not in wanted})
    unknown = {name: paths[:3] for name, paths in wanted.items() if name not in ours and name not in SYSTEM and not all(map(OPTIONAL.match, paths))}
    if unknown:
        sys.exit("Libraries that are neither in the AppImage nor on every desktop (see SYSTEM and packages.json):\n"
                 + "\n".join(f"  {name}, for {', '.join(paths)}" for name, paths in sorted(unknown.items())))
    must = sorted(name for name, paths in wanted.items() if name in SYSTEM and not all(map(OPTIONAL.match, paths)))
    glibc = max(int(n) for one in [*files.values(), *made.values()] if isinstance(one, File) and (data := one.read())[:4] == b"\x7fELF"
                for n in re.findall(rb"\0GLIBC_2\.(\d+)", data))
    made["libraries/order.txt"] = kept("".join(" ".join([folder, *groups[folder]]) + "\n" for folder in order).encode())
    made["libraries/system.txt"] = kept("".join(name + "\n" for name in must).encode())
    made["libraries/glibc.txt"] = kept(f"{glibc}\n".encode())
    say(f"  needs glibc 2.{glibc}, brings {len(ours)} libraries for systems that lack them")
    return {**made, **licenses}


# ------------------------------------------------------------------------------------- the app
NOT_IN_IT = re.compile(r"(README[^/]*|requirements\.txt|version_info\.txt|pyi_rth_beamskin\.py|[^/]+\.(sh|bat|spec))$|"
                       r"(docs|native|tools|launchers-scripts|data|dist|build|\.git)/|(.*/)?(__pycache__/|\.)|.*\.(pyc|bak)$|core/skin_maker/fast/.*\.dll$|"
                       r"core/localization/ADDING_LANGUAGES\.md$")


def app_files(folder: str) -> dict:
    """What an .exe would get, too: the app without what is only for installing or building it."""
    found = {}
    for place, folders, names in os.walk(folder):
        folders.sort()
        for name in sorted(names):
            path = os.path.join(place, name)
            local = os.path.relpath(path, folder).replace(os.sep, "/")
            if not NOT_IN_IT.match(local):
                with open(path, "rb") as f:
                    found["app/" + local] = kept(f.read())
    for must in ("main.py", "version.txt", "LICENSE", "core/updater.py", "core/update_key.py", "vehicles/carconfigs.txt"):
        if "app/" + must not in found:
            sys.exit(f"{folder} is not the app: {must} is not in it.")
    return found


def icon(folder: str) -> bytes:
    from PIL import Image
    made = io.BytesIO()
    with Image.open(os.path.join(folder, "gui", "Icons", "BeamSkin_Studio.ico")) as picture:
        picture.size = max(picture.info["sizes"])
        picture.convert("RGBA").resize((256, 256), Image.LANCZOS).save(made, "PNG", optimize=True)
    return made.getvalue()


def compiled(job: tuple) -> tuple:
    path, source = job
    try:
        code = compile(source, path, "exec", dont_inherit=True, optimize=0)
    except (SyntaxError, ValueError):                   # (a few files of Python and the packages are examples of errors)
        return path, None
    return path, bytes(pyc._code_to_hash_pyc(code, importlib.util.source_hash(source), False))      # (never compared with the source: both are in here)


def compile_all(files: dict) -> dict:
    if int.from_bytes(importlib.util.MAGIC_NUMBER[:2], "little") != PYTHON_MAGIC:
        say(f"  not compiled, because this is not Python {PYTHON}: the app will start a little slower")
        return {}
    jobs = [(path, one.read()) for path, one in files.items() if path.endswith(".py") and isinstance(one, File) and path != "start.py"]
    made = {}
    with ProcessPoolExecutor(min(os.cpu_count() or 1, 8)) as pool:
        for path, data in pool.map(compiled, jobs, chunksize=40):
            if data:
                place, name = path.rsplit("/", 1) if "/" in path else ("", path)
                made[f"{place}/__pycache__/{name[:-3]}.cpython-311.pyc".lstrip("/")] = kept(data)
    return made


# ------------------------------------------------------------------------------------- putting it together
def build(app: str, out: str) -> None:
    started = time.time()
    with open(PACKAGES, encoding="utf-8") as f:
        parts = json.load(f)
    say("The parts")
    with ThreadPoolExecutor(6) as pool:
        places = dict(zip((part["name"] for part in parts), pool.map(fetched, parts)))
    of = {kind: [part for part in parts if part["kind"] == kind] for kind in ("runtime", "python", "package", "library", "font")}
    files = python_files(places[of["python"][0]["name"]])
    for part in of["package"]:
        if part["name"].lower().startswith("pyside6"):
            read_imports(places[part["name"]])
        files.update(package_files(places[part["name"]]))
    files = only_used(files)
    files.update(system_libraries(files, of["library"]))
    for part in of["font"]:
        with open(places[part["name"]], "rb") as f:
            files["fonts/" + part["address"].rsplit("/", 1)[-1]] = kept(f.read())
    say("The app")
    files.update(app_files(app))
    web = START + "Qt/libexec/QtWebEngineProcess"
    files[web + ".real"] = files.pop(web)
    for name, place, program in (("AppRun", "AppRun", True), ("webengine-process", web, True), ("start.py", "start.py", False),
                                 ("beamskin-studio.desktop", "beamskin-studio.desktop", False), ("LICENSES.md", "licenses/README.md", False)):
        with open(os.path.join(HERE, name), "rb") as f:
            files[place] = kept(f.read().replace(b"\r\n", b"\n"), program)
    files["beamskin-studio.png"] = kept(icon(app))
    files[".DirIcon"] = Link("beamskin-studio.png")
    files.update(compile_all(files))
    say(f"  {len(files)} files, {sum(len(one.read()) for one in files.values() if isinstance(one, File)) >> 20} MB")
    say("Packing")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(places[of["runtime"][0]["name"]], "rb") as f:
        front = f.read()
    version = files["app/version.txt"].read().decode().replace("Version:", "").strip()
    with open(out + ".part", "wb") as f:
        f.write(front)
        squashfs.write(f, files, 1735689600)            # (one date for everything, so that the same parts give the same file)
    try:
        check(out + ".part", files)
    except BaseException:
        os.remove(out + ".part")
        raise
    os.replace(out + ".part", out)
    if os.name != "nt":
        os.chmod(out, 0o755)
    say(f"Done: {out}, version {version}, {os.path.getsize(out) / 1048576:.0f} MB, {time.time() - started:.0f} s")


def start_of(path: str) -> int:
    """Where the packed files begin: behind the program in front."""
    with open(path, "rb") as f:
        head = f.read(64)
    if head[:4] != b"\x7fELF" or head[8:11] != b"AI\x02":
        raise squashfs.SquashError(f"{path} is not an AppImage")
    table, = struct.unpack_from("<Q", head, 40)
    size, count = struct.unpack_from("<HH", head, 58)
    return table + size * count


def contents(path: str) -> dict:
    """What is in an AppImage: {path: File or Link}. Used by the release tool, which looks for the version and the key in it."""
    return squashfs.Image(path, start_of(path)).entries


def check(path: str, files: dict) -> None:
    """Read it all back."""
    inside = contents(path)
    if sorted(inside) != sorted(files):
        raise squashfs.SquashError("The AppImage does not hold what was put in it.")

    def same(name: str) -> bool:
        one, other = files[name], inside[name]
        return one == other if isinstance(one, Link) else isinstance(other, File) and one.program == other.program and one.read() == other.read()
    with ThreadPoolExecutor() as pool:
        for name, good in zip(files, pool.map(same, files)):
            if not good:
                raise squashfs.SquashError(f"{name} came out wrong in the AppImage.")


# ------------------------------------------------------------------------------------- newer packages
def renew() -> None:
    """The packages for Python in the versions that are installed here, so that the AppImage and the .exe have the same."""
    from importlib.metadata import version
    with open(PACKAGES, encoding="utf-8") as f:
        parts = json.load(f)
    for part in parts:
        if part["kind"] != "package":
            continue
        new = version(part["name"])
        with urllib.request.urlopen(f"https://pypi.org/pypi/{part['name']}/{new}/json", timeout=60) as f:
            offered = json.load(f)["urls"]
        fitting = [one for one in offered if _fits(one["filename"]) is not None and not one["yanked"]]
        if not fitting:
            sys.exit(f"{part['name']} {new} does not exist for Linux and Python {PYTHON}.")
        best = max(fitting, key=lambda one: _fits(one["filename"]))
        if new != part["version"]:
            say(f"  {part['name']}: {part['version']} -> {new}")
        part.update(version=new, address=best["url"], sha256=best["digests"]["sha256"])
    with open(PACKAGES, "w", encoding="utf-8", newline="\n") as f:
        f.write("[\n" + ",\n".join("  " + json.dumps(part) for part in parts) + "\n]\n")
    say("packages.json is up to date. Build the AppImage and try it on Linux before you release it.")


def _fits(name: str):
    """How well a package fits Python 3.11 on a 64-bit PC, None when it does not."""
    found = re.fullmatch(r"[^-]+-[^-]+(?:-\d[^-]*)?-([^-]+)-([^-]+)-([^-]+)\.whl", name)
    if not found:
        return None
    python, abi, system = found.groups()
    tag = PYTHON.replace(".", "")
    oldest = [int(part[2:].replace("3", "", 1) or 0) for part in python.split(".") if re.fullmatch(r"cp3\d+", part)]
    if not (abi == f"cp{tag}" or abi == "abi3" and oldest and min(oldest) <= 11 or abi == "none" and "py3" in python.split(".")):
        return None
    if system == "any":
        return 0
    glibc = [int(n) for n in re.findall(r"manylinux_2_(\d+)_x86_64", system)] + ([17] if "manylinux2014_x86_64" in system else [])
    return 1 + min(glibc) if glibc and min(glibc) <= 34 else None


def older_than_here() -> list:
    """The packages of which another version is installed here."""
    from importlib.metadata import PackageNotFoundError, version
    found = []
    with open(PACKAGES, encoding="utf-8") as f:
        for part in json.load(f):
            try:
                if part["kind"] == "package" and version(part["name"]) != part["version"]:
                    found.append(f"{part['name']} {part['version']} (here: {version(part['name'])})")
            except PackageNotFoundError:
                pass
    return found


if __name__ == "__main__":
    args = argparse.ArgumentParser(description="Makes the AppImage of BeamSkin Studio.")
    args.add_argument("--app", default=os.path.dirname(os.path.dirname(HERE)), help="the folder of the app")
    args.add_argument("--out", help="the file to make")
    args.add_argument("--renew", action="store_true", help="write packages.json anew, with the versions that are installed here")
    args = args.parse_args()
    if args.renew:
        renew()
    else:
        for line in older_than_here():
            say(f"  note: the AppImage gets {line}. --renew takes the versions of this PC.")
        build(args.app, args.out or os.path.join(args.app, "dist", "BeamSkin-Studio-Linux.AppImage"))
