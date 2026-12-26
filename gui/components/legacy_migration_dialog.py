from __future__ import annotations
import os
from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QLineEdit, QWidget

from core.legacy_migration import (
    LegacyDataInfo, detect_legacy_data, migrate_all_legacy_data, skip_legacy_data,
)
from core.localization import t
from core.settings import (
    data_dir_from, get_beamng_install_path, get_data_dir, get_mods_folder_path, mark_setup_complete,
    set_data_dir, set_legacy_mode,
)
from gui.components.dialog_kit import (
    DialogShell, StatusLabel, accent_button, body_label, input_qss, lbl_qss, make_panel, outline_button,
    section_header,
)
from gui.theme import font


def _size_text(kilobytes: float) -> str:
    return f"{kilobytes / 1024:.1f} MB" if kilobytes >= 1024 else f"{max(1, round(kilobytes))} KB"


class LegacyMigrationDialog(DialogShell):
    def __init__(self, parent: Optional[QWidget], info: LegacyDataInfo, on_done: Callable[[], None]):
        super().__init__(parent, t("legacy_migration.title"), 580, escape_closes=False)
        self._info = info
        self._on_done = on_done
        self._chosen_dir = get_data_dir()

        self.body.addWidget(body_label(t("legacy_migration.desc"), size=12))

        found, col = make_panel("foundPanel")
        col.addWidget(section_header(t("legacy_migration.found")))
        path = body_label(info.legacy_dir, size=11, secondary=False)
        path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        col.addWidget(path)
        col.addWidget(body_label(t("legacy_migration.stats", vehicles=info.vehicle_count,
                                   projects=info.project_count, size=_size_text(info.approx_size_kb)), size=11))
        self.body.addWidget(found)

        dest, col = make_panel("destPanel")
        col.addWidget(section_header(t("legacy_migration.dest_label")))
        row = QHBoxLayout()
        row.setSpacing(8)
        self._dest_entry = QLineEdit(self._chosen_dir)
        self._dest_entry.setReadOnly(True)
        self._dest_entry.setMinimumHeight(36)
        self._dest_entry.setFont(font(12))
        self._dest_entry.setStyleSheet(input_qss())
        row.addWidget(self._dest_entry, 1)
        browse = outline_button(t("setup_wizard.change"), height=36, font_size=11)
        browse.setAutoDefault(False)
        browse.clicked.connect(self._browse_dest)
        row.addWidget(browse)
        col.addLayout(row)
        self._status = StatusLabel()
        self._status.setStyleSheet(lbl_qss("error"))
        col.addWidget(self._status)
        self.body.addWidget(dest)

        skip = outline_button(t("legacy_migration.skip"), height=42)
        skip.setAutoDefault(False)
        skip.clicked.connect(self._on_skip)
        self.footer.addWidget(skip, 1)
        copy = accent_button(t("legacy_migration.migrate"), height=42)
        copy.setDefault(True)
        copy.clicked.connect(self._on_migrate)
        self.footer.addWidget(copy, 1)
        self.add_footer()
        copy.setFocus()

    def _browse_dest(self):
        chosen = QFileDialog.getExistingDirectory(self, t("legacy_migration.browse_title"), self._chosen_dir)
        if not chosen:
            return
        chosen = os.path.normpath(chosen)
        fitting = data_dir_from(chosen)
        self._status.setText("" if fitting else t("setup_wizard.data_wrong", folder=chosen))
        if fitting:
            self._chosen_dir = fitting
            self._dest_entry.setText(fitting)

    def _on_migrate(self):
        print(f"[DEBUG] LegacyMigrationDialog: {self._info.legacy_dir!r} -> {self._chosen_dir!r}")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            copied = migrate_all_legacy_data(self._info.legacy_dir, self._chosen_dir)
            if copied:
                set_data_dir(self._chosen_dir, migrate=False)
        except Exception as e:
            print(f"[WARNING] LegacyMigrationDialog: migration failed: {type(e).__name__}: {e}")
            copied = False
        finally:
            QApplication.restoreOverrideCursor()
        if copied:
            self._finish()
        else:
            self._status.setText(t("legacy_migration.failed", folder=self._chosen_dir))

    def _on_skip(self):
        skip_legacy_data(self._info.legacy_dir)
        set_legacy_mode(True)
        self._finish()

    def _finish(self):
        if get_beamng_install_path() and get_mods_folder_path():
            mark_setup_complete()
        self.accept()
        self._on_done()


def show_legacy_migration_dialog_if_needed(parent: Optional[QWidget], on_done: Callable[[], None]) -> bool:
    info = detect_legacy_data()
    if not info.has_meaningful_data:
        return False
    dialog = LegacyMigrationDialog(parent, info, on_done)
    if parent is not None:
        parent._legacy_migration_dialog = dialog
    dialog.exec()
    return True
