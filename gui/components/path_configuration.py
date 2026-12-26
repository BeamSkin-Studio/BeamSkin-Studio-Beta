from __future__ import annotations
import os
import threading
from typing import Callable, Optional

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QLineEdit, QVBoxLayout,
    QHBoxLayout, QFileDialog, QPushButton,
)

from gui.theme   import COLORS
from gui.widgets import AnimButton
from gui.components.dialog_kit import input_qss, outline_qss

try:
    from core.localization import t
except ImportError as _exc:
    print(f"[DEBUG] path_configuration: import failed ({_exc}), using fallback")
    def t(key, **kw):
        return key

try:
    from core.settings import (
        set_beamng_paths, get_beamng_install_path,
        get_mods_folder_path,
    )
except ImportError as _exc:
    print(f"[DEBUG] path_configuration: import failed ({_exc}), using fallback")
    def set_beamng_paths(**kw):
        pass
    def get_beamng_install_path():
        return ''
    def get_mods_folder_path():
        return ''

try:
    from core.settings import get_data_dir, set_data_dir
except ImportError as _exc:
    print(f"[DEBUG] path_configuration: import failed ({_exc}), using fallback")
    def get_data_dir():
        return os.path.join(os.path.expanduser('~'), 'BeamSkinStudio')
    def set_data_dir(new_dir, migrate=True):
        return True

try:
    from core.settings import is_legacy_mode, set_legacy_mode
except ImportError as _exc:
    print(f"[DEBUG] path_configuration: import failed ({_exc}), using fallback")
    def is_legacy_mode():
        return False
    def set_legacy_mode(enabled):
        pass

try:
    from core.legacy_migration import find_legacy_data_for_settings, migrate_all_legacy_data
except ImportError as _exc:
    print(f"[DEBUG] path_configuration: import failed ({_exc}), using fallback")
    def find_legacy_data_for_settings():
        return None
    def migrate_all_legacy_data(legacy_data_dir, dest_data_dir):
        return True

try:
    from utils.config_helper import (
        beamng_install_example, beamng_install_from, beamng_mods_from, find_beamng_install, find_beamng_mods,
    )
except ImportError as _exc:
    print(f"[WARNING] path_configuration: BeamNG.drive can't be looked for ({_exc})")
    def beamng_install_example():
        return os.path.expanduser("~")
    def beamng_install_from(path):
        return path if os.path.isdir(os.path.join(path, "content")) else ""
    def beamng_mods_from(path):
        return path if os.path.isdir(path) and os.path.basename(path).lower() == "mods" else ""
    def find_beamng_install():
        return ""
    def find_beamng_mods():
        return ""


def _text_qss(color: str, size: int, bold: bool = False) -> str:
    return (f"color:{COLORS[color]};background:transparent;border:none;"
            f"font-size:{size}px;font-weight:{'bold' if bold else 'normal'};")


class PathConfigurationSection(QFrame):
    _found = Signal(str, str)

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        notification_callback: Optional[Callable] = None,
    ):
        super().__init__(parent)
        self.notification_callback = notification_callback
        self._found.connect(self._on_found)
        self._build()
        self._load_current_paths()

    def _build(self):
        self.setObjectName("pathConfigSection")
        self.setStyleSheet("#pathConfigSection { background:transparent; border:none; }")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        root.addWidget(self._path_row(
            label=t("settings.beamng_install"),
            desc=t("settings.beamng_uvpath_desc"),
            attr_name="beamng",
            browse_cb=self._browse_beamng,
        ))
        root.addWidget(self._path_row(
            label=t("settings.beamng_modpath"),
            desc=t("settings.beamng_modpath_desc"),
            attr_name="mods",
            browse_cb=self._browse_mods,
        ))
        self._beamng_entry.editingFinished.connect(lambda: self._typed("beamng"))
        self._mods_entry.editingFinished.connect(lambda: self._typed("mods"))

        self._data_section_container = QVBoxLayout()
        self._data_section_container.setSpacing(0)
        root.addLayout(self._data_section_container)
        self._data_section: Optional[QFrame] = None
        self._data_section_is_legacy: Optional[bool] = None
        self._rebuild_data_section()

    @staticmethod
    def _txt_data_folder() -> str:
        return t("settings.data_folder", default="BeamSkin Studio Data Folder")

    @staticmethod
    def _txt_data_folder_desc() -> str:
        return t(
            "settings.data_folder_desc",
            default="Where added vehicles, projects, and settings are stored. "
                    "Changing this moves your existing data to the new location.",
        )

    @staticmethod
    def _txt_legacy_desc() -> str:
        return t(
            "settings.legacy_migrate_desc",
            default="You're currently using the old install-relative data folders "
                    "next to the app. Migrate to move your vehicles, projects, and "
                    "settings into a dedicated data folder.",
        )

    @staticmethod
    def _txt_migrate_button() -> str:
        return t("settings.migrate_data_button", default="Migrate My Data")

    @staticmethod
    def _txt_open() -> str:
        return t("settings.open_folder", default="Open")

    @staticmethod
    def _txt_find() -> str:
        return t("settings.find_folder", default="Find it")

    def _rebuild_data_section(self):
        if self._data_section is not None:
            self._data_section_container.removeWidget(self._data_section)
            self._data_section.setParent(None)
            self._data_section.deleteLater()
            self._data_section = None

        for stale_attr in (
            "_data_entry", "_data_browse_btn", "_data_migrate_btn", "_data_open_btn", "_data_find_btn",
            "_data_status", "_data_row_label", "_data_row_desc",
        ):
            if hasattr(self, stale_attr):
                delattr(self, stale_attr)

        if is_legacy_mode():
            self._data_section = self._build_legacy_migrate_row()
        else:
            self._data_section = self._path_row(
                label=self._txt_data_folder(),
                desc=self._txt_data_folder_desc(),
                attr_name="data",
                browse_cb=self._browse_data,
            )
            self._data_entry.setReadOnly(True)
        self._data_section_is_legacy = is_legacy_mode()
        self._data_section_container.addWidget(self._data_section)

    def _path_row(
        self,
        label: str,
        desc:  str,
        attr_name: str,
        browse_cb: Callable,
    ) -> QFrame:
        row_frame = QFrame()
        row_frame.setObjectName("pathRow")
        row_frame.setStyleSheet(f"""
            #pathRow {{
                background-color: {COLORS['frame_bg']};
                border-radius: 8px;
                border: 1px solid {COLORS['border']};
            }}
            #pathRow:hover {{ border-color: {COLORS['accent']}; }}
        """)
        inner = QVBoxLayout(row_frame)
        inner.setContentsMargins(14, 12, 14, 12)
        inner.setSpacing(8)

        lbl = QLabel(label)
        lbl.setStyleSheet(_text_qss("text", 14, True))
        inner.addWidget(lbl)

        d_lbl = QLabel(desc)
        d_lbl.setWordWrap(True)
        d_lbl.setStyleSheet(_text_qss("text_secondary", 12))
        inner.addWidget(d_lbl)

        entry_row = QHBoxLayout()
        entry_row.setSpacing(8)

        entry = QLineEdit()
        entry.setMinimumHeight(34)
        entry.setAccessibleName(label)
        entry.setStyleSheet(input_qss())
        entry_row.addWidget(entry, 1)

        btn, open_btn, find_btn = (QPushButton(text) for text in (t("common.browse"), self._txt_open(), self._txt_find()))
        open_btn.clicked.connect(lambda: self._open(attr_name))
        find_btn.clicked.connect(lambda: self._find(attr_name))
        find_btn.hide()
        btn.clicked.connect(browse_cb)
        for one in (find_btn, btn, open_btn):
            one.setCursor(Qt.PointingHandCursor)
            one.setStyleSheet(outline_qss() + "QPushButton { font-weight:bold; }")
            one.setFixedHeight(34)
            entry_row.addWidget(one)
        inner.addLayout(entry_row)

        status = QLabel("")
        status.setWordWrap(True)
        status.setStyleSheet("background:transparent;border:none;")
        status.hide()
        inner.addWidget(status)

        setattr(self, f"_{attr_name}_open_btn",   open_btn)
        setattr(self, f"_{attr_name}_find_btn",   find_btn)
        setattr(self, f"_{attr_name}_entry",      entry)
        setattr(self, f"_{attr_name}_status",     status)
        setattr(self, f"_{attr_name}_row_label",  lbl)
        setattr(self, f"_{attr_name}_row_desc",   d_lbl)
        setattr(self, f"_{attr_name}_browse_btn", btn)
        return row_frame


    def _build_legacy_migrate_row(self) -> QFrame:
        row_frame = QFrame()
        row_frame.setObjectName("pathRow")
        row_frame.setStyleSheet(f"""
            #pathRow {{
                background-color: {COLORS['frame_bg']};
                border-radius: 8px;
                border: 1px solid {COLORS['border']};
            }}
            #pathRow:hover {{ border-color: {COLORS['accent']}; }}
        """)
        inner = QVBoxLayout(row_frame)
        inner.setContentsMargins(14, 12, 14, 12)
        inner.setSpacing(8)

        lbl = QLabel(self._txt_data_folder())
        lbl.setStyleSheet(_text_qss("text", 14, True))
        inner.addWidget(lbl)

        d_lbl = QLabel(self._txt_legacy_desc())
        d_lbl.setWordWrap(True)
        d_lbl.setStyleSheet(_text_qss("text_secondary", 12))
        inner.addWidget(d_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch(1)

        migrate_btn = AnimButton(
            self._txt_migrate_button(),
            fg=COLORS["accent"], fg_hover=COLORS["accent_hover"],
            font_size=12, bold=True, padding="6px 16px",
        )
        migrate_btn.setFixedHeight(34)
        migrate_btn.clicked.connect(self._on_migrate_legacy_clicked)
        btn_row.addWidget(migrate_btn)
        inner.addLayout(btn_row)

        status = QLabel("")
        status.setWordWrap(True)
        status.setStyleSheet("background:transparent;border:none;")
        status.hide()
        inner.addWidget(status)

        self._data_row_label      = lbl
        self._data_row_desc       = d_lbl
        self._data_migrate_btn    = migrate_btn
        self._data_status         = status
        return row_frame

    def _on_migrate_legacy_clicked(self):
        info = find_legacy_data_for_settings()
        if not info or not info.found:
            self._status("data", t(
                "settings.legacy_migrate_not_found",
                default="Legacy data could not be found anymore — nothing to migrate.",
            ), False)
            return

        suggested = os.path.expanduser("~")

        path = QFileDialog.getExistingDirectory(
            self,
            t("settings.data_browse_title", default="Choose Data Folder"),
            suggested,
        )
        if not path:
            return

        if not os.access(path, os.W_OK):
            self._status("data", t("settings.data_not_writable", default="Folder is not writable"), False)
            return

        print(f"[DEBUG] _on_migrate_legacy_clicked: migrating {info.legacy_dir!r} -> {path!r}")
        ok = migrate_all_legacy_data(info.legacy_dir, path)
        set_legacy_mode(False)
        set_data_dir(path, migrate=False)

        self._rebuild_data_section()

        if ok:
            if self.notification_callback:
                self.notification_callback(
                    t("settings.data_path_updated", default="Data folder updated — existing data was moved."),
                    type="success",
                )
        else:
            if self.notification_callback:
                self.notification_callback(
                    t("settings.data_migration_incomplete",
                      default="Folder changed, but some files may not have moved"),
                    type="error",
                )


    def refresh_ui(self):
        self._beamng_row_label.setText(t("settings.beamng_install"))
        self._beamng_row_desc.setText(t("settings.beamng_uvpath_desc"))
        self._beamng_browse_btn.setText(t("common.browse"))

        self._mods_row_label.setText(t("settings.beamng_modpath"))
        self._mods_row_desc.setText(t("settings.beamng_modpath_desc"))
        self._mods_browse_btn.setText(t("common.browse"))
        for name in ("beamng", "mods"):
            getattr(self, f"_{name}_open_btn").setText(self._txt_open())
            getattr(self, f"_{name}_find_btn").setText(self._txt_find())

        if is_legacy_mode() != self._data_section_is_legacy:
            self._rebuild_data_section()
        else:
            self._retranslate_data_section()

        self._load_current_paths()

    def _retranslate_data_section(self):
        if hasattr(self, "_data_row_label"):
            self._data_row_label.setText(self._txt_data_folder())

        if self._data_section_is_legacy:
            if hasattr(self, "_data_row_desc"):
                self._data_row_desc.setText(self._txt_legacy_desc())
            if hasattr(self, "_data_migrate_btn"):
                self._data_migrate_btn.setText(self._txt_migrate_button())
        else:
            if hasattr(self, "_data_row_desc"):
                self._data_row_desc.setText(self._txt_data_folder_desc())
            if hasattr(self, "_data_browse_btn"):
                self._data_browse_btn.setText(t("common.browse"))
                self._data_open_btn.setText(self._txt_open())

        self._clear_status("data")


    def _load_current_paths(self):
        for name, path in (("beamng", get_beamng_install_path()), ("mods", get_mods_folder_path())):
            entry = getattr(self, f"_{name}_entry")
            if not entry.hasFocus():
                entry.setText(path or "")
                self._check(name, path or "")

        if is_legacy_mode() != self._data_section_is_legacy:
            self._rebuild_data_section()
        elif hasattr(self, "_data_entry"):
            self._data_entry.setText(get_data_dir())

    def reload_paths(self):
        self._load_current_paths()

    _RIGHT = {"beamng": beamng_install_from, "mods": beamng_mods_from}

    def _check(self, name: str, path: str) -> str:
        right = self._RIGHT[name](path) if path and os.path.isdir(path) else ""
        if right:
            self._status(name, t("settings.valid_beamng_install" if name == "beamng" else "settings.valid_mods_folder"), True)
        elif not path:
            self._status(name, t("settings.path_not_set", default="✗ Not set yet"), False)
        elif not os.path.isdir(path):
            self._status(name, t("settings.path_not_exist"), False)
        elif name == "beamng":
            self._status(name, t("settings.invalid_beamng_install"), False)
        else:
            self._status(name, t("settings.no_mods_folder_there", default="✗ There’s no mods folder in there"), False)
        getattr(self, f"_{name}_find_btn").setVisible(not right)
        getattr(self, f"_{name}_open_btn").setEnabled(bool(right))
        return right

    def _take(self, name: str, path: str) -> None:
        right = self._check(name, path)
        if not right:
            getattr(self, f"_{name}_entry").setText(path)
            return
        getattr(self, f"_{name}_entry").setText(right)
        before = get_beamng_install_path() if name == "beamng" else get_mods_folder_path()
        if os.path.normcase(os.path.normpath(right)) == os.path.normcase(os.path.normpath(before or ".")):
            return
        set_beamng_paths(**{"beamng_install" if name == "beamng" else "mods_folder": right})
        if self.notification_callback:
            self.notification_callback(
                t("settings.beamng_path_updated" if name == "beamng" else "settings.mods_path_updated"), type="success")

    def _typed(self, name: str) -> None:
        entry = getattr(self, f"_{name}_entry")
        path = entry.text().strip().strip('"')
        self._take(name, path)

    def _find(self, name: str) -> None:
        button = getattr(self, f"_{name}_find_btn")
        button.setEnabled(False)

        def look():
            try:
                folder = (find_beamng_install if name == "beamng" else find_beamng_mods)()
            except Exception as e:
                print(f"[WARNING] path_configuration: looking for {name}: {type(e).__name__}: {e}")
                folder = ""
            self._found.emit(name, folder)
        threading.Thread(target=look, name="find-folder", daemon=True).start()

    def _on_found(self, name: str, folder: str) -> None:
        getattr(self, f"_{name}_find_btn").setEnabled(True)
        if folder:
            self._take(name, folder)
        else:
            self._status(name, t("settings.folder_not_found", default="✗ It’s in none of the usual places. Choose the folder with Browse."),
                         False)

    def _open(self, name: str) -> None:
        folder = getattr(self, f"_{name}_entry").text()
        if folder and os.path.isdir(folder):
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _browse_beamng(self):
        now = get_beamng_install_path() or ""
        path = QFileDialog.getExistingDirectory(
            self, t("settings.beamng_browse_title"), now if os.path.isdir(now) else beamng_install_example())
        if path:
            self._take("beamng", path)

    def _browse_mods(self):
        now = get_mods_folder_path() or ""
        path = QFileDialog.getExistingDirectory(
            self, t("settings.mods_browse_title"), now if os.path.isdir(now) else (find_beamng_mods() or os.path.expanduser("~")))
        if path:
            self._take("mods", path)

    def _browse_data(self):
        init = get_data_dir()
        path = QFileDialog.getExistingDirectory(
            self, t("settings.data_browse_title", default="Choose Data Folder"), init
        )
        if not path:
            return

        if not os.access(path, os.W_OK):
            self._status("data", t("settings.data_not_writable", default="Folder is not writable"), False)
            return

        moved = set_data_dir(path, migrate=True)
        self._data_entry.setText(path)
        if moved:
            self._status("data", t("settings.data_path_updated", default="Data folder updated"), True)
            if self.notification_callback:
                self.notification_callback(
                    t("settings.data_path_updated", default="Data folder updated — existing data was moved."),
                    type="success",
                )
        else:
            self._status("data", t("settings.data_migration_incomplete",
                                    default="Folder changed, but some files may not have moved"), False)

    def _status(self, attr: str, text: str, ok: bool):
        lbl: Optional[QLabel] = getattr(self, f"_{attr}_status", None)
        if lbl is None:
            return
        if not text:
            self._clear_status(attr)
            return
        color = COLORS["success"] if ok else COLORS["error"]
        lbl.setText(text)
        lbl.setStyleSheet(f"color:{color};background:transparent;border:none;font-size:12px;")
        lbl.show()

    def _clear_status(self, attr: str):
        lbl: Optional[QLabel] = getattr(self, f"_{attr}_status", None)
        if lbl is None:
            return
        lbl.setText("")
        lbl.hide()

    def pack(self, **_):
        self.show()

    def pack_forget(self):
        self.hide()
