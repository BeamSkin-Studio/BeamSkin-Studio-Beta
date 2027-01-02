"""Makes every program and library of BeamSkin Studio that is not Python, from the sources in this folder. Windows only.

    python native/build.py                     all of them, put where the app looks for them
    python native/build.py fast host           only these (see PARTS below)
    python native/build.py --check             makes them in a temporary folder and says whether the files of the app are the same
    python native/build.py --out C:\\somewhere  puts them there instead

Needed: Python 3.9 or newer, Visual Studio 2022 (or its Build Tools) with "Desktop development with C++", and the internet the first
time. What is not written by us comes from Microsoft's package server nuget.org: always these versions, and only when the file has
exactly the checksum written here. The C# compiler is one of them, so PluginHost.dll and the runtime come out the same everywhere. The
.exe files and fast64.dll come out the same with the same version of Visual Studio (see README.md)."""
import argparse
import ctypes
import glob
import hashlib
import io
import lzma
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
STORE = os.path.join(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir(), "BeamSkinStudio", "build_packages")

PACKAGES = {                                            # name: (version, SHA-256 of the .nupkg file)
    "microsoft.net.compilers.toolset": ("5.0.0", "e3f0207e7a8caf2cf79ad8f276eb20b2b880b3a7bb0e8ad27b4d3183d0a81627"),
    "microsoft.netcore.app.ref": ("10.0.3", "7f9b0b6dab84d5e9c93c5484c71c58031eecb8c6ce1d4edb892e90563bb11988"),
    "microsoft.windowsdesktop.app.ref": ("10.0.3", "53d7524a320434e143bf6c43b5587658309a31f8fd2e710d62d48ad518e5f1c9"),
    "microsoft.netcore.app.runtime.win-x64": ("10.0.16", "e5ecd16b22cc7e7268a7974845e343f893749e17d60a0c5af3913401c534bcfc"),
    "microsoft.windowsdesktop.app.runtime.win-x64": ("10.0.16", "78f2004aa778cd044cdcb0250b4d389ff12c5263eb3be856dd2db9991bd4ecb2"),
    "system.runtime.serialization.formatters": ("10.0.16", "5b08e31566274a940805203cba3aedc52cb7668ab4eb66815a654a475452bc30"),
    "system.io.hashing": ("10.0.1", "93c1077319cb8ad5e8d02c680d903116652524974a655b19276fbdcc331807de"),
    "communitytoolkit.highperformance": ("8.4.0", "abd45966f2e5be4d6c5ee22be70741c724dff68d06da6936df1b4d1837fabc6b"),
    "computesharp.core": ("3.1.0", "dadc04fadde4d829183dbaaf5285e122a27bde34f80ec2eac89a9ef84e83634c"),
    "computesharp.d2d1": ("3.1.0", "c97baa164459023a8b202028ca6139f258454b776fe7c2fda4040dc1a74dd055"),
    "microsoft.codeanalysis.common": ("5.0.0", "83800bbc148dc8712649bd65e5316d596ef31248919a1a8bc785d666ef6caf65"),
    "microsoft.codeanalysis.csharp": ("5.0.0", "72d042910185a47ff14f9ad1137c626eef58c4f0f5d3c46e0b86b8676e64a06f"),
}

# Zig, whose C compiler makes the library for Linux: (version, address, SHA-256). It comes as a package for Python.
ZIG = ("0.17.1", "https://files.pythonhosted.org/packages/c8/6c/2013114fa780f0cf490cdc98bdd5bf7dce706a5dbd86e50ec4132cf7d4b1/ziglang-0.17.1-py3-none-win_amd64.whl",
       "69c3dfc3aff6a297ec4017aa904782c0e450eb988982d7f675d83edce27526fb")


def say(text):
    print(text, flush=True)


def run(command, folder, environment=None):
    done = subprocess.run(command, cwd=folder, env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    if done.returncode:
        sys.exit(f"{done.stdout}\n{command[0]} did not work ({done.returncode}).")
    return done.stdout


def package(name) -> str:
    """The folder of one of Microsoft's packages."""
    version, right = PACKAGES[name]
    return _fetched(name, version, f"https://api.nuget.org/v3-flatcontainer/{name}/{version}/{name}.{version}.nupkg", right)


def _fetched(name, version, address, right) -> str:
    """It is downloaded once, and never used when it is not the file it should be."""
    folder = os.path.join(STORE, f"{name}.{version}")
    if os.path.isdir(folder):
        return folder
    say(f"  {name} {version} ...")
    with urllib.request.urlopen(address, timeout=300) as f:
        data = f.read()
    is_ = hashlib.sha256(data).hexdigest()
    if is_ != right:
        sys.exit(f"{name} {version} is not the file it should be.\n  expected {right}\n  got      {is_}")
    half = tempfile.mkdtemp(dir=STORE)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(half)
    os.rename(half, folder)
    return folder


def visual_studio(bits) -> dict:
    """The environment that Microsoft's C++ compiler needs, for 32 or 64 bits."""
    finder = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Microsoft Visual Studio", "Installer", "vswhere.exe")
    where = os.environ.get("VCDIR", "")
    if not where and os.path.isfile(finder):
        where = subprocess.run([finder, "-latest", "-products", "*", "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                                "-property", "installationPath"], capture_output=True, text=True).stdout.strip()
    script = os.path.join(where, "VC", "Auxiliary", "Build", "vcvarsall.bat")
    if not where or not os.path.isfile(script):
        sys.exit('Visual Studio with "Desktop development with C++" was not found. (VCDIR can name its folder.)')
    told = subprocess.run(f'"{script}" {"x86" if bits == 32 else "x64"} >nul && set', shell=True, capture_output=True, text=True, errors="replace")
    return dict(line.split("=", 1) for line in told.stdout.splitlines() if "=" in line)


def compiler(environment) -> str:
    return shutil.which("cl", path=environment.get("PATH") or environment.get("Path"))


# ---- the parts ----------------------------------------------------------------------------------------------------------------
# Each gets an empty folder to work in and the folder for the result, and gives back the names of what it made.

def fast(work, out):
    """fast64.dll: what the Skin Maker does with every pixel, on all processor cores (fast/)."""
    source, env = os.path.join(HERE, "fast"), visual_studio(64)
    for name, more in (("cpu", ()), ("fast", ("/arch:AVX2", "/fp:precise")), ("effects", ("/arch:AVX2", "/fp:precise")),
                       ("blocks", ("/arch:AVX2", "/fp:fast")), ("wide", ("/arch:AVX2", "/fp:fast")), ("memory", ())):
        run([compiler(env), "/nologo", "/c", "/O2", "/W3", "/MT", "/Brepro", *more, f"/Fo{name}.obj", os.path.join(source, name + ".c")], work, env)
    run([shutil.which("link", path=env.get("PATH") or env.get("Path")), "/nologo", "/DLL", "/Brepro", "/OUT:" + os.path.join(out, "fast64.dll"), "/IMPLIB:fast.lib",
         "cpu.obj", "fast.obj", "effects.obj", "blocks.obj", "wide.obj", "memory.obj"], work, env)
    return ["fast64.dll"]


def fast_linux(work, out):
    """fast64.so: the same for Linux (for every system since 2014, glibc 2.17)."""
    zig = os.path.join(_fetched("ziglang", *ZIG), "ziglang", "zig.exe")
    shutil.copytree(os.path.join(HERE, "fast"), os.path.join(work, "fast"))         # (so that no name of a folder here gets into it)
    env = {**os.environ, "ZIG_GLOBAL_CACHE_DIR": os.path.join(STORE, "zig_cache"), "ZIG_LOCAL_CACHE_DIR": os.path.join(work, "cache")}
    cc = [zig, "cc", "-target", "x86_64-linux-gnu.2.17"]
    names = ("cpu", "fast", "effects", "blocks", "wide", "memory")
    for name in names:
        more = () if name in ("cpu", "memory") else ("-mavx2",)
        run([*cc, "-c", "-O3", "-fPIC", "-std=gnu11", "-D_GNU_SOURCE", "-DNDEBUG", "-fvisibility=hidden", "-fno-sanitize=all", "-fno-math-errno", "-ffp-contract=off",
             "-fno-strict-aliasing", *more, "-o", name + ".o", "fast/" + name + ".c"], work, env)
    run([*cc, "-shared", "-s", "-o", "fast64.so", *(name + ".o" for name in names), "-lm", "-lpthread"], work, env)
    shutil.copyfile(os.path.join(work, "fast64.so"), os.path.join(out, "fast64.so"))
    return ["fast64.so"]


def programs(work, out):
    """addon_host64.exe and addon_host32.exe: the process that plugins run in (addon_host/)."""
    for bits in (64, 32):
        env, place = visual_studio(bits), os.path.join(work, str(bits))
        shutil.copytree(os.path.join(HERE, "addon_host"), place)            # (the names of things in the .exe depend on how the files are called here)
        run([compiler(env), "/nologo", "/O2", "/MT", "/EHa", "/W3", "/Brepro", "/experimental:deterministic", f"/pathmap:{place}=.", "/D_CRT_SECURE_NO_WARNINGS", "/std:c++17", "/Fe" + os.path.join(out, f"addon_host{bits}.exe"),
             "addon_host.cpp", "photoshop.cpp", "user32.lib", "gdi32.lib", "comdlg32.lib", "shell32.lib", "advapi32.lib", "ole32.lib",
             "/link", "/Brepro", "/SUBSYSTEM:CONSOLE", "/MANIFEST:EMBED", "/MANIFESTINPUT:app.manifest", "/MANIFESTUAC:NO"], place, env)
    return ["addon_host64.exe", "addon_host32.exe"]


def _sharp(work, result, sources, more=(), with_=()):
    """A .NET library out of C# files."""
    analyzers = [*glob.glob(os.path.join(package("computesharp.core"), "analyzers", "dotnet", "cs", "ComputeSharp.Core.SourceGenerators.dll")),
                 *glob.glob(os.path.join(package("computesharp.d2d1"), "analyzers", "dotnet", "cs", "ComputeSharp.D2D1.SourceGenerators.dll"))]
    known = glob.glob(os.path.join(package("microsoft.netcore.app.ref"), "ref", "net10.0", "*.dll"))
    known += [f for f in glob.glob(os.path.join(package("microsoft.windowsdesktop.app.ref"), "ref", "net10.0", "*.dll"))
              if not re.match(r"System\.Xaml|.*Presentation|WindowsBase", os.path.basename(f))]
    known += [os.path.join(package("computesharp.core"), "lib", "net8.0", "ComputeSharp.Core.dll"), os.path.join(package("computesharp.d2d1"), "lib", "net8.0", "ComputeSharp.D2D1.dll"),
              os.path.join(package("microsoft.codeanalysis.common"), "lib", "net9.0", "Microsoft.CodeAnalysis.dll"),
              os.path.join(package("microsoft.codeanalysis.csharp"), "lib", "net9.0", "Microsoft.CodeAnalysis.CSharp.dll"), *more]
    told = os.path.join(work, "what.rsp")
    with open(told, "w", encoding="utf-8") as f:
        f.write("-nologo -nostdlib -unsafe -optimize+ -deterministic -debug- -langversion:latest -t:library\n"
                "-nowarn:CS0618,CS8632,CA1416,CS0612,CS0672,CS0108,CS0114,CS0419,CS1573,CS1591,CS0649,CS0169,CS0414,SYSLIB0003,SYSLIB0050,SYSLIB0051,WFO1000,CS8981\n")
        f.writelines(f'-pathmap:"{root}"={name}\n' for root, name in ((HERE, "native"), (STORE, "packages"), (os.path.dirname(result), "made"), (work, "work")))
        f.writelines(f'-r:"{p}"\n' for p in sorted(known, key=str.lower))
        f.writelines(f'-analyzer:"{p}"\n' for p in analyzers)
        f.writelines(f'-res:"{p}",{name}\n' for name, p in with_)
        f.write(f'-out:"{result}"\n')
        f.writelines(f'"{p}"\n' for p in sorted(sources, key=str.lower))
    run([os.path.join(package("microsoft.net.compilers.toolset"), "tasks", "net472", "csc.exe"), "-noconfig", "@" + told], work)


def _compiled(source, kind, result):
    """A program for the graphics card, by the compiler that Windows has for them (the same one that ComputeSharp uses)."""
    with open(source, "rb") as f:
        text = f.read().replace(b"\r\n", b"\n")
    code, said = ctypes.c_void_p(), ctypes.c_void_p()
    done = ctypes.WinDLL("d3dcompiler_47.dll").D3DCompile(text, ctypes.c_size_t(len(text)), None, None, None, b"main", kind.encode(), 1 << 15, 0, ctypes.byref(code), ctypes.byref(said))

    def taken(blob):
        table = ctypes.cast(blob, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        where, size = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)(table[3])(blob), ctypes.WINFUNCTYPE(ctypes.c_size_t, ctypes.c_void_p)(table[4])(blob)
        return ctypes.string_at(where, size)
    if done < 0:
        raise SystemExit(f"{source}: {taken(said).decode(errors='replace') if said else hex(done & 0xffffffff)}")
    with open(result, "wb") as f:
        f.write(taken(code))


def host(work, out):
    """PluginHost.dll: what Paint.NET's plugins ask for (plugin_host/)."""
    corners = os.path.join(work, "Corners.cso")
    _compiled(os.path.join(HERE, "plugin_host", "own", "Corners.hlsl"), "vs_5_0", corners)
    _sharp(work, os.path.join(out, "PluginHost.dll"), glob.glob(os.path.join(HERE, "plugin_host", "*", "*.cs")), with_=[("Corners", corners)])
    return ["PluginHost.dll"]


LEAVE = re.compile(r"""^(mscordaccore.*|mscordbi|Microsoft\.DiaSymReader.*|msquic|clrgc|clrgcexp|clretwrc|createdump|hostfxr|hostpolicy|System\.Net\.Quic|System\.Net\.HttpListener
|System\.Net\.Mail|System\.Net\.WebSockets.*|System\.Linq\.AsyncEnumerable|System\.Transactions.*|System\.Threading\.Tasks\.Dataflow|System\.Formats\.Tar|System\.Formats\.Cbor
|System\.Runtime\.Serialization\.Formatters|System\.Windows\.Forms\.Design.*|System\.Drawing\.Design|System\.DirectoryServices|System\.Diagnostics\.EventLog\.Messages|System\.Diagnostics\.PerformanceCounter
|System\.Security\.Cryptography\.(Pkcs|Xml)|System\.Windows\.Controls\.Ribbon|ReachFramework|System\.Printing|PresentationUI|UIAutomationClient.*
|PresentationFramework\.(Aero|AeroLite|Fluent|Luna|Royale)|PenImc_cor3|System\.Windows\.Input\.Manipulations|Microsoft\.Win32\.Registry\.AccessControl|System\.Threading\.AccessControl)$""", re.X | re.I)
"""Files of .NET that an effect never needs. (System.Runtime.Serialization.Formatters comes from its own package, where it still does something.)"""


def runtime(work, out):
    """runtime.tar.xz: Microsoft's .NET runtime as its packages have it, without what effects never need, and the libraries PluginHost.dll uses."""
    files = {}

    def take(name, folder, which=r".*\.dll", license=""):
        base = os.path.join(package(name), *folder.split("/"))
        for file in os.listdir(base):
            if re.fullmatch(which, file, re.I) and (not license or not LEAVE.match(os.path.splitext(file)[0])):
                files[file] = os.path.join(base, file)
        for file in os.listdir(package(name)) if license else ():
            if re.fullmatch(r"LICENSE(\.TXT)?|THIRD-PARTY-NOTICES\.TXT", file, re.I):
                files[f"{license}-{file}"] = os.path.join(package(name), file)

    for name, license in (("microsoft.netcore.app.runtime.win-x64", "netcore"), ("microsoft.windowsdesktop.app.runtime.win-x64", "windowsdesktop")):
        for folder in ("runtimes/win-x64/lib/net10.0", "runtimes/win-x64/native"):
            take(name, folder, license=license)
    take("system.runtime.serialization.formatters", "lib/net8.0")
    take("system.io.hashing", "lib/net10.0")
    take("communitytoolkit.highperformance", "lib/net8.0")
    for name in ("core", "d2d1"):
        take("computesharp." + name, "lib/net8.0")
        take("computesharp." + name, "analyzers/dotnet/cs", r"ComputeSharp\.(Core|D2D1)\.SourceGenerators\.dll")
    take("microsoft.codeanalysis.common", "lib/net9.0")
    take("microsoft.codeanalysis.csharp", "lib/net9.0")
    with lzma.open(os.path.join(out, "runtime.tar.xz"), "wb", format=lzma.FORMAT_XZ,
                   filters=[{"id": lzma.FILTER_X86}, {"id": lzma.FILTER_LZMA2, "preset": 9, "dict_size": 1 << 27}]) as f, tarfile.open(fileobj=f, mode="w") as z:
        for name in sorted(files, key=lambda n: (n.split(".")[-1].lower(), n)):      # (files of a kind side by side take less room)
            entry = tarfile.TarInfo(name)
            entry.size = os.path.getsize(files[name])
            with open(files[name], "rb") as g:
                z.addfile(entry, g)
    return ["runtime.tar.xz"]


def examples(work, out):
    """Our own small plugins for Paint.NET and Photoshop (examples/), to try the rest with. The app does not come with them."""
    made = []
    for name in ("EverySetting", "FileFormats"):
        library = os.path.join(work, "PluginHost.dll")
        if not os.path.isfile(library):
            host(work, work)
        _sharp(work, os.path.join(out, name + ".dll"), [os.path.join(HERE, "examples", name + ".cs")], [library])
        made.append(name + ".dll")
    for bits in (64, 32):
        env, place = visual_studio(bits), os.path.join(work, "e" + str(bits))
        os.makedirs(place)
        with open(os.path.join(place, "filter.rc"), "w") as f:
            f.write('16000 PiPL "filter.bin"\n')
        with open(os.path.join(place, "filter.bin"), "wb") as f:
            f.write(_about("Swap red and blue", "BeamSkin test", bits))
        run([shutil.which("rc", path=env.get("PATH") or env.get("Path")), "/nologo", "/fo", "filter.res", "filter.rc"], place, env)
        run([compiler(env), "/nologo", "/O2", "/LD", "/MT", "/std:c++17", "/Fe" + os.path.join(out, f"swap{bits}.8bf"), os.path.join(HERE, "examples", "swap.cpp"), "filter.res",
             "user32.lib", "/link", "/IMPLIB:swap.lib"], place, env)
        made.append(f"swap{bits}.8bf")
    return made


def _about(name, menu, bits) -> bytes:
    """What a Photoshop plugin says about itself (its "PiPL" resource): properties with a name of four letters, a size and a value."""
    def text(words):
        data = bytes([len(words)]) + words.encode("ascii")
        return data + bytes(-len(data) % 4)
    entry = b"PluginMain\0\0"
    parts = [(b"dnik", b"MFB8"), (b"eman", text(name)), (b"gtac", text(menu)), (b"srev", b"\0\0\4\0"), (b"4668" if bits == 64 else b"68xw", entry),
             (b"edom", b"\x10\0\0\0"), (b"icif", bytes([1, 1, 0, 0]) * 7)]
    return b"\1\0" + b"\0\0\0\0" + len(parts).to_bytes(4, "little") + b"".join(b"MIB8" + k + b"\0\0\0\0" + len(v).to_bytes(4, "little") + v for k, v in parts)


PARTS = {"fast": (fast, "core/skin_maker/fast"), "fast_linux": (fast_linux, "core/skin_maker/fast"), "programs": (programs, "core/skin_maker/addons"), "host": (host, "core/skin_maker/addons"),
         "runtime": (runtime, "core/skin_maker/addons"), "examples": (examples, None)}


def _sum(path) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    asked = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("parts", nargs="*", metavar="part", help=", ".join(PARTS))
    asked.add_argument("--out", help="the folder for the results, instead of the app's own")
    asked.add_argument("--check", action="store_true", help="only compare with the files the app has")
    asked = asked.parse_args()
    if sys.platform != "win32":
        sys.exit("These are Windows programs, and they can only be made on Windows. (On Linux the app runs them with Wine.)")
    for part in asked.parts:
        if part not in PARTS:
            sys.exit(f"There is no part called {part}. There are: {', '.join(PARTS)}")
    os.makedirs(STORE, exist_ok=True)
    different = 0
    for part in asked.parts or [p for p in PARTS if PARTS[p][1] or asked.out]:
        make, home = PARTS[part]
        say(f"{part}: {make.__doc__}")
        if home is None and not asked.out:
            sys.exit("  Say with --out where these should go.")
        with tempfile.TemporaryDirectory(prefix="bss_build_") as work, tempfile.TemporaryDirectory(prefix="bss_built_") as made:
            for name in make(work, made):
                new, there = os.path.join(made, name), os.path.join(asked.out or os.path.join(APP, *home.split("/")), name)
                same = os.path.isfile(there) and _sum(new) == _sum(there)
                if asked.check:
                    different += not same
                    say(f"  {name}: {'the same as' if same else 'NOT the same as'} the one in the app  {_sum(new)}")
                    continue
                os.makedirs(os.path.dirname(there), exist_ok=True)
                shutil.copyfile(new, there)
                say(f"  {name}: {os.path.getsize(there):,} bytes, {'no change' if same else 'new'}  {_sum(there)}")
    sys.exit(1 if different else 0)


if __name__ == "__main__":
    main()
