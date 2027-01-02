# -*- mode: python ; coding: utf-8 -*-

import os

block_cipher = None
PROJECT_ROOT = os.path.abspath(".")

ONLINE_EXCLUDES = ["core.online", "gui.online"]

datas = [
    (os.path.join("gui", "Icons"),                         os.path.join("gui", "Icons")),
    (os.path.join("gui", "images"),                        os.path.join("gui", "images")),
    (os.path.join("core", "localization", "languages"),    os.path.join("core", "localization", "languages")),
    (os.path.join("gui", "skin_maker", "web"),              os.path.join("gui", "skin_maker", "web")),
    (os.path.join("gui", "skin_maker", "shaders"),          os.path.join("gui", "skin_maker", "shaders")),
    (os.path.join("core", "skin_maker", "addons"),          os.path.join("core", "skin_maker", "addons")),
    (os.path.join("core", "skin_maker", "fast", "fast64.dll" if os.name == "nt" else "fast64.so"), os.path.join("core", "skin_maker", "fast")),
    (os.path.join("core", "testing", "bssTest.lua"),        os.path.join("core", "testing")),
    (os.path.join("vehicles"),                              "vehicles"),
    ("beamskin_studio_exporter_mod",                        "beamskin_studio_exporter_mod"),
    ("version.txt",                                         "."),
    ("LICENSE",                                              "."),
]

datas = [d for d in datas if os.path.exists(d[0])]

# the JavaScript that runs scripts made for Photoshop, without the Python beside it
SCRIPTS = os.path.join("core", "skin_maker", "scripts")
datas += [(os.path.join(SCRIPTS, n), SCRIPTS) for n in os.listdir(SCRIPTS) if n.endswith((".js", ".css", ".txt"))]

# main_window.py loads the pages by name, prewarm.py the 3D preview, and utils/later.py requests:
# PyInstaller cannot see these by itself
LOADED_BY_NAME = [
    "gui.tabs.generator", "gui.tabs.howto", "gui.tabs.car_list", "gui.tabs.uv_exporter",
    "gui.tabs.add_vehicles_tab", "gui.tabs.settings_tab", "gui.tabs.about",
    "gui.tabs.testing_tab",
    "gui.components.model_preview_panel", "requests", "numpy", "deep_translator",
    "msgpack", "zstandard",
]

binaries = []
extra_hidden = ["PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets",
                "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets"]     # the Skin Maker's 3D view
try:
    import wgpu
    from PyInstaller.utils.hooks import collect_all
    _w_datas, _w_bins, _w_hiddens = collect_all("wgpu")
    datas += _w_datas
    binaries += _w_bins
    extra_hidden += _w_hiddens + ["cffi"]
except ImportError:
    pass

# the Skin Maker is big and new: list all of it, so a lazily imported part is never left out
from PyInstaller.utils.hooks import collect_submodules
extra_hidden += collect_submodules("core.skin_maker") + collect_submodules("gui.skin_maker")

# Of QtQml only its JavaScript is used: the building blocks for windows in QML (30 MB) stay out
from PyInstaller.utils.hooks.qt import pyside6_library_info
pyside6_library_info.collect_qtqml_files = lambda: ([], [])

a = Analysis(
    ["main.py"],
    pathex=[PROJECT_ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=[
        "PySide6.QtSvg",
        "PySide6.QtNetwork",
        "PIL.GifImagePlugin",      # 3D preview Showcase: 360° GIF
        "PIL.WebPImagePlugin",     # 3D preview Showcase: 360° WebP
    ] + LOADED_BY_NAME + extra_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=["pyi_rth_beamskin.py"],
    excludes=ONLINE_EXCLUDES,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="BeamSkin_Studio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=['addon_host32.exe', 'addon_host64.exe', 'PluginHost.dll', 'fast64.dll'],    # (they must stay as they are)
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join("gui", "Icons", "BeamSkin_Studio.ico"),
    version="version_info.txt" if os.path.exists("version_info.txt") else None,
)
