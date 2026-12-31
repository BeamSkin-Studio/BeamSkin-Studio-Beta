# -*- mode: python ; coding: utf-8 -*-

import os

block_cipher = None
PROJECT_ROOT = os.path.abspath(".")

ONLINE_EXCLUDES = [
    "gui.tabs.online_tab",
    "gui.components.account_settings_overlay",
    "gui.components.auth_overlay",
    "gui.components.connection_dialog",
    "utils.account_api",
    "utils.connection",
]

datas = [
    (os.path.join("gui", "Icons"),                         os.path.join("gui", "Icons")),
    (os.path.join("gui", "images"),                        os.path.join("gui", "images")),
    (os.path.join("core", "localization", "languages"),    os.path.join("core", "localization", "languages")),
    (os.path.join("gui", "skin_maker", "web"),              os.path.join("gui", "skin_maker", "web")),
    (os.path.join("gui", "skin_maker", "shaders"),          os.path.join("gui", "skin_maker", "shaders")),
    (os.path.join("core", "skin_maker", "addons"),          os.path.join("core", "skin_maker", "addons")),
    (os.path.join("core", "skin_maker", "fast", "fast64.dll"), os.path.join("core", "skin_maker", "fast")),
    (os.path.join("core", "testing", "bssTest.lua"),        os.path.join("core", "testing")),
    (os.path.join("vehicles"),                              "vehicles"),
    ("beamskin_studio_exporter_mod",                        "beamskin_studio_exporter_mod"),
    ("version.txt",                                         "."),
    ("LICENSE",                                              "."),
]

datas = [d for d in datas if os.path.exists(d[0])]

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
    upx_exclude=['addon_host32.exe', 'addon_host64.exe', 'paintnet_host.dll', 'fast64.dll'],    # (they must stay as they are)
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
