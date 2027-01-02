# The source code of the programs that come with BeamSkin Studio

BeamSkin Studio itself is written in Python. A few files that come with it are not, and this folder has the source code of all of them.
It is here to be read, checked and built. The app does not need it, so it is not in the release ZIPs.

| File in the app | What it does | Source code |
| --- | --- | --- |
| `core/skin_maker/addons/addon_host64.exe`, `addon_host32.exe` | The Skin Maker runs plugins of other programs in this process, never in the app itself. If a plugin crashes, only this process ends. It runs Photoshop filters (`.8bf`) by itself. For Paint.NET plugins it starts .NET and loads `PluginHost.dll`. | `addon_host/` (C++) |
| `core/skin_maker/addons/PluginHost.dll` | The classes that Paint.NET plugins are written for: effects, effects for the graphics card, file types, and C# scripts like those of CodeLab. It also draws the effects for the graphics card itself where Windows' Direct2D is missing, which is the case on Linux. | `plugin_host/` (C#) |
| `core/skin_maker/addons/runtime.tar.xz` | Microsoft's .NET runtime and a few open-source libraries, unchanged. It is unpacked when the first Paint.NET plugin is added. | the list of packages in `build.py` |
| `core/skin_maker/fast/fast64.dll` (Windows), `fast64.so` (Linux) | The work that touches every pixel, on all processor cores: layers, brushes, effects, the compression of DDS files, and the unpacking of GIMP files. Without it Python does the same work, only slower. | `fast/` (C) |

The folder `appimage/` is not about a file of the app: it makes the AppImage, the one file that Linux users download. See below.

## Building

On Windows, with Python and Visual Studio 2022 ("Desktop development with C++"):

```
python native/build.py
```

This makes every file in the table and puts it where the app looks for it. `python native/build.py --help` shows how to make only some of them.
The packages it needs are downloaded from nuget.org and pypi.org (about 250 MB, only the first time). Their versions and SHA-256 checksums are
written in `build.py`, and a package with another checksum is refused. One of them is the Zig compiler: it builds the Linux library on Windows.

## Are the files in the app really made from this?

```
python native/build.py --check
```

This builds everything in a temporary folder and compares the result with the files of the app.

- `PluginHost.dll`, `runtime.tar.xz` and `fast64.so` come out exactly the same on every computer, because their compilers are fixed packages.
  (`runtime.tar.xz` also depends on the xz library of Python. Python 3.11 was used.)
- The `.exe` files and `fast64.dll` depend on the version of Microsoft's C++ compiler. They were built with version 19.44.35230 (Visual Studio 2022 17.14).

## The AppImage for Linux

```
python native/appimage/build.py
```

This puts `BeamSkin-Studio-Linux.AppImage` together from the app in this folder. It runs on Windows with Python 3.11 and the package
`zstandard`, and takes about half a minute. The first time it loads about 340 MB: Python, Qt and the other packages, and a few small
libraries of Debian. `packages.json` has the exact version, address and SHA-256 of each, and a file with another checksum is refused.

- `build.py` chooses what comes along: only the parts of Qt that the app uses.
- `squashfs.py` writes the file system that is inside an AppImage.
- `AppRun` and `start.py` start the app. The small libraries are only used on systems that don't have them.
- `LICENSES.md` says where the license of each part is. It is in the AppImage as well.
- `python native/appimage/build.py --renew` changes `packages.json` to the versions that are installed on this computer.

## Notes

- **No file of Paint.NET or Photoshop is included or needed.** `plugin_host/pdn/` is the source code of Paint.NET 3.36, which its authors
  published under the MIT license (see `plugin_host/pdn/LICENSE.txt`). `plugin_host/own/` is written for BeamSkin Studio. It uses the same
  names as Paint.NET's plugin interface, so that plugins find what they ask for.
- Some files in `plugin_host/own/` are long lists of names and numbers, such as `GpuTypes.cs`, `GpuSlots.cs`, `ExifKeys.cs` and `Values.cs`.
  Small scripts wrote those from public descriptions, and their first line says so.
- Effects for the graphics card draw with Direct2D on Windows. Wine has only a small part of it, so `GpuOwn*.cs` and `GpuMore.cs` have an engine of
  our own for Linux: it runs the pixel shaders of a plugin with Direct3D 11, which Wine does have, and draws shapes and text itself. `Corners.hlsl`
  is a small shader it uses. The results are the same except for single pixels along edges, and a few effects that are close but not identical
  (brightness, HDR tone map, highlights and shadows).
- How a Photoshop filter talks to the program that runs it was learnt from [PSFilterPdn](https://github.com/0xC0000054/PSFilterPdn) (MIT license).
- `examples/` has our own small plugins that were used for testing: an effect with every kind of setting, file types, and a Photoshop filter.
  `python native/build.py examples --out C:\somewhere` builds them.
- On Linux, `addon_host64.exe`, `addon_host32.exe` and `PluginHost.dll` run with Wine or Steam's Proton, because the plugins themselves are
  made for Windows. Everything else of the Skin Maker, scripts for GIMP and Photoshop included, runs on Linux itself.
- All licenses are in `core/skin_maker/addons/NOTICES.txt`. Everything else here has the license of BeamSkin Studio (see `LICENSE`).
