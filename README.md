# BeamSkin Studio

## Installation

Everything is on the [website](https://beamskin-studio.github.io/BeamSkin-Studio-Beta/), with more help if something doesn't work. The same files are under Releases, [for Windows](https://github.com/BeamSkin-Studio/BeamSkin-Studio-Beta/releases/latest) and [for Linux](https://github.com/BeamSkin-Studio/BeamSkin-Studio-Linux-Beta/releases/latest).

### One file, nothing to install

| System | File | How to start it |
| --- | --- | --- |
| Windows | `BeamSkin-Studio.exe` | Double-click it |
| Linux | `BeamSkin-Studio-Linux.AppImage` | Allow it to run (right-click > Properties, or `chmod +x BeamSkin-Studio-Linux.AppImage`), then double-click it |

The AppImage needs Ubuntu 22.04, Debian 12, Fedora 35 or anything newer. If it says something about FUSE, install `fuse3`, or start it with `./BeamSkin-Studio-Linux.AppImage --appimage-extract-and-run`.

### ZIP with installer

A much smaller download that runs on Python.

1. Download `BeamSkin-Studio.zip` (Windows) or `BeamSkin-Studio-Linux.zip` (Linux) and extract it to where you want to have BeamSkin Studio
2. Run `install.bat` on Windows, or `chmod +x install_linux.sh beamskin_studio.sh` and `./install_linux.sh` on Linux. It installs everything that is needed and starts BeamSkin Studio
3. From then on, start it with `Beamskin_studio.bat` or `./beamskin_studio.sh`




## Features
- Automatic update checking (checks GitHub for new versions on startup). Updates are signed: the app only installs one that was signed by the maker of BeamSkin Studio
- Current version is pulled from `version.txt`
- The Skin Maker, a built-in image editor with a live 3D view and workspaces like Photoshop, GIMP and Paint.NET. It opens and saves .psd, .psb, .xcf and .pdn files, and takes brushes, patterns, gradients, swatches and layer styles made for these programs. It also runs effects and file types made for Paint.NET (.dll, and C# scripts of CodeLab), Photoshop filters (.8bf), Photoshop scripts, actions and panels (.jsx, .js, .psjs, .atn, .ccx, .zxp) and GIMP scripts (.scm, .py); none of these programs has to be installed. Compiled plug-ins of GIMP work, too, when GIMP 3 or 2.10 is installed. On Linux the .dll and .8bf plugins need Wine or Steam's Proton. Smart objects of Photoshop files can be edited, replaced and exported. The How to Use tab explains it
- The UV Exporter saves a UV template as a PNG, or the vehicle as a 3D model (.dae) to paint on in Substance Painter
- Custom skin layers can target vehicle windows; use a DDS matching the vehicle's glass UVs and an opacity map. The generated window material is tied to the paint skin, so selecting that skin applies both.

To add window artwork, open the **WINDOWS** tab in the Generator's custom layers section, add a layer, and provide a glass-UV DDS texture plus an opacity map. **BODY** and **WINDOWS** layers are saved with and applied alongside the same paint skin, but each uses its own material-stage limit. Window UV layouts vary by vehicle. BeamSkin Studio resolves materials and glass meshes from the vehicle's DAE bindings and searches the game install, the mod location registered for that vehicle, and matching ZIP or unpacked mods in BeamNG's mods folder. Mods need to keep BeamNG's standard `vehicles/<vehicle-id>/...` layout. Game and mod source files are read-only.

In **WINDOWS**, first select a mesh from the selector above the layer cards, then add or edit that mesh's own layer stack. Each mesh has its own available material-stage capacity; layers for another mesh do not consume it. **All window materials** remains available for older projects and layers intended to affect every window. The generated skin mod brings its own window panes with the artwork, which are shown while the skin is selected. The game's files and the files of other mods are not changed.

Vehicles without a compatible glass material/DAE binding, or whose source material has no free paint stage, cannot use this option. Export reports an error rather than silently omitting the artwork.




## Source code of the included programs

The Skin Maker comes with a few files that are not Python: `addon_host64.exe`, `addon_host32.exe`, `PluginHost.dll`, and `fast64.dll` (`fast64.so` on Linux). Their source code, and a script that builds them, is in the folder `native` on GitHub. So is the script that puts the AppImage together. The folder is not in the release ZIPs, because the app does not need it.




## Troubleshooting

**Antivirus / Windows Defender Warnings:** Virus scanners may give false positive warnings, including Windows Defender, Windows SmartScreen, and other antivirus software. This is common with Python applications. The application is safe to use. If you encounter warnings, click "More info" and "Run anyway" on SmartScreen, or add an exception in your antivirus software.

If you get a `ModuleNotFoundError`, make sure everything was installed correctly,

if u get errors, go to Settings > Report a problem, press Create report and send the file on Discord or github > issues, and tell me how I can replicate it

if it crashes or freezes while it starts, a window opens by itself where u can create the same report


## Credits

Photoshop, GIMP and Paint.NET are trademarks of their owners. BeamSkin Studio is not affiliated with them, and none of their files are included.
