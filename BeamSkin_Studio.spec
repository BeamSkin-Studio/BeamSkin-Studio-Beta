# -*- mode: python ; coding: utf-8 -*-
# BeamSkin Studio - PyInstaller Spec File  (PySide6 edition)
# ─────────────────────────────────────────────────────────────────────────────
# HOW TO BUILD:
#   pip install pyinstaller
#   python -m PyInstaller BeamSkin_Studio.spec
#
# Make sure all runtime assets listed in datas[] exist before building.
# ─────────────────────────────────────────────────────────────────────────────

import sys
import os
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, collect_all

# Root directory of the project (where this spec file lives)
spec_root = os.path.abspath(SPECPATH)


# ═══════════════════════════════════════════════════════════════════════════════
# DATA FILES
# Every folder / file your app reads at runtime must be listed here.
# Format: (source_path, dest_folder_inside_the_bundle)
# ═══════════════════════════════════════════════════════════════════════════════

datas = []
_pyside6_bins = []
_pyside6_hiddens = []

# ── Project assets ─────────────────────────────────────────────────────────── #
datas += [
    ('version.txt',                         '.'),
    ('gui/Icons',                           'gui/Icons'),
    ('gui/images',                          'gui/images'),
    ('vehicles',                            'vehicles'),
    ('LICENSE',                             '.'),
    ('beamskin_studio_exporter_mod',        'beamskin_studio_exporter_mod'),
    # Language files — critical for the localisation system
    ('core/localization/languages',         'core/localization/languages'),
    # The Skin Maker's 3D view (a page) and its icons
    ('gui/skin_maker/web',                  'gui/skin_maker/web'),
    ('gui/skin_maker/shaders',              'gui/skin_maker/shaders'),
    # What runs plugins made for Paint.NET and Photoshop (on Linux with Wine)
    ('core/skin_maker/addons',              'core/skin_maker/addons'),
    # The Skin Maker's fast drawing (without it Python does the work)
    ('core/skin_maker/fast/' + ('fast64.dll' if os.name == 'nt' else 'fast64.so'), 'core/skin_maker/fast'),
    # The JavaScript that runs scripts made for Photoshop
    *[(f'core/skin_maker/scripts/{_name}',  'core/skin_maker/scripts') for _name in ('acorn.js', 'photoshop.js', 'rewrite.js', 'panel.js', 'panel.css', 'NOTICES.txt')],
    # The part of the Testing page that runs inside BeamNG.drive
    ('core/testing/bssTest.lua',            'core/testing'),
]
datas = [d for d in datas if os.path.exists(d[0])]

# ── PySide6 Qt plugins (required for fonts, image formats, platform) ─────── #
try:
    from PyInstaller.utils.hooks import collect_all as _ca
    _pyside6_datas, _pyside6_bins, _pyside6_hiddens = _ca('PySide6')
    datas    += _pyside6_datas
    print(f"[SPEC] PySide6 collected: {len(_pyside6_datas)} data entries")
except Exception as _e:
    print(f"[SPEC] WARNING: Could not auto-collect PySide6: {_e}")

# ── wgpu (optional 3D preview backend, needs its native library) ─────────── #
try:
    import wgpu
    _w_datas, _w_bins, _w_hiddens = collect_all('wgpu')
    datas += _w_datas
    _pyside6_bins = list(_pyside6_bins) + _w_bins
    _pyside6_hiddens = list(_pyside6_hiddens) + _w_hiddens + ['cffi']
except ImportError:
    pass

# ── certifi (SSL certificates used by requests) ────────────────────────────── #
try:
    import certifi
    datas += collect_data_files('certifi')
    print("[SPEC] certifi collected")
except ImportError:
    print("[SPEC] WARNING: certifi not found")


# ═══════════════════════════════════════════════════════════════════════════════
# HIDDEN IMPORTS
# Modules that PyInstaller cannot detect automatically must be declared here.
# ═══════════════════════════════════════════════════════════════════════════════

hiddenimports = [
    # ── Your own packages ──────────────────────────────────────────────────── #
    'core',
    'core.config',
    'core.settings',
    'core.updater',
    'core.file_ops',
    'core.localization',
    'core.localization.languages',
    'core.changelog',
    'core.changelog_source',
    'core.discord_presence',
    'core.colorable_ops',
    'core.add_vehicles',

    'gui',
    'gui.application',
    'gui.main_window',
    'gui.state',
    'gui.theme',
    'gui.widgets',
    'gui.icon_helper',
    'gui.confirmation_dialog',

    'gui.components',
    'gui.components.dialogs',
    'gui.components.navigation',
    'gui.components.preview',
    'gui.components.setup_wizard',
    'gui.components.path_configuration',
    'gui.components.changelog_dialog',
    'gui.components.language_dialog',

    'gui.tabs',
    'gui.tabs.car_list',
    'gui.tabs.generator',
    'gui.tabs.settings_tab',
    'gui.tabs.howto',
    'gui.tabs.uv_exporter',
    'gui.tabs.about',
    'gui.tabs.add_vehicles_tab',
    'gui.tabs.testing_tab',

    'core.online.api', 'core.online.installs', 'core.online.pictures', 'core.online.session', 'core.online.skin_pack',
    'gui.online.page',

    'utils',
    'utils.debug',
    'utils.file_ops',
    'utils.single_instance',
    'utils.config_helper',

    # ── PySide6 core modules ───────────────────────────────────────────────── #
    'PySide6',
    'PySide6.QtCore',
    'PySide6.QtGui',
    'PySide6.QtWidgets',
    'PySide6.QtNetwork',
    'PySide6.QtSvg',
    'PySide6.QtSvgWidgets',

    # ── Pillow ────────────────────────────────────────────────────────────────  #
    'PIL',
    'PIL.Image',
    'PIL.ImageFilter',
    'PIL.ImageDraw',
    'PIL.ImageFont',
    'PIL.GifImagePlugin',      # 3D preview Showcase: 360° GIF
    'PIL.WebPImagePlugin',     # 3D preview Showcase: 360° WebP

    # ── requests stack ────────────────────────────────────────────────────────  #
    'requests',
    'requests.adapters',
    'requests.auth',
    'requests.cookies',
    'requests.exceptions',
    'urllib3',
    'urllib3.util',
    'urllib3.util.retry',
    'certifi',
    'charset_normalizer',
    'idna',

    # ── Windows-specific ──────────────────────────────────────────────────────  #
    'win32gui',
    'win32con',
    'pywintypes',
    'ctypes',
    'ctypes.wintypes',

    # ── stdlib (sometimes missed by the analyser) ─────────────────────────────  #
    'json',
    're',
    'os',
    'sys',
    'threading',
    'webbrowser',
    'shutil',
    'zipfile',
    'tempfile',
    'datetime',
    'multiprocessing',
    'subprocess',
    'platform',
    'io',
    'time',
    'atexit',
    'typing',
]

# Merge any hidden imports auto-collected from PySide6 above
try:
    hiddenimports += _pyside6_hiddens
except NameError:
    pass

# Auto-collect submodules from your own packages
for _pkg in ['gui', 'gui.components', 'gui.tabs', 'core', 'utils']:
    try:
        _collected = collect_submodules(_pkg)
        hiddenimports.extend(_collected)
        print(f"[SPEC] Collected {len(_collected)} submodules from {_pkg}")
    except Exception as _e:
        print(f"[SPEC] Could not collect submodules from {_pkg}: {_e}")

# compiled game meshes (.cdae / .cached.dts) are read with lazily imported packages;
# requests is imported by name (utils/later.py)
hiddenimports += ['msgpack', 'zstandard', 'numpy', 'deep_translator']

# Deduplicate
hiddenimports = list(set(hiddenimports))


# ═══════════════════════════════════════════════════════════════════════════════
# ANALYSIS
# ═══════════════════════════════════════════════════════════════════════════════

a = Analysis(
    ['main.py'],
    pathex=[spec_root],
    binaries=[] + (_pyside6_bins if '_pyside6_bins' in dir() else []),
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    # pyi_rth_beamskin.py runs before main.py inside the frozen EXE.
    runtime_hooks=['pyi_rth_beamskin.py'],
    excludes=[
        # Old GUI framework — no longer used
        'customtkinter',
        'tkinter',
        # Heavy scientific libs not needed
        'matplotlib',
        'pandas',
        'scipy',
        # Dev / test tools
        'pytest',
        'unittest',
        'notebook',
        'IPython',
        'sphinx',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=None,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=None)


# ═══════════════════════════════════════════════════════════════════════════════
# EXE  — single-file bundle
# ═══════════════════════════════════════════════════════════════════════════════

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='BeamSkin Studio',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=['addon_host32.exe', 'addon_host64.exe', 'PluginHost.dll', 'fast64.dll'],    # (they must stay as they are)
    runtime_tmpdir=None,
    console=False,          # No console window for the GUI app
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='gui/Icons/BeamSkin_Studio.ico',
    # Embeds Windows file-property metadata (version, product name, etc.)
    # directly into the exe — visible via right-click -> Properties -> Details.
    # Keep version_info.txt's filevers/prodvers/FileVersion/ProductVersion
    # in sync with version.txt whenever you bump the version.
    version='version_info.txt',
)
