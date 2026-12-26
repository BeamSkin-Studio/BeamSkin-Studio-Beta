from __future__ import annotations

import copy
import os
import threading
import time
import webbrowser
from urllib.parse import quote

from PySide6.QtCore import QBuffer, QIODevice, QMimeData, Qt, QUrl, Signal
from PySide6.QtWidgets import (
    QApplication, QGridLayout, QLabel, QPlainTextEdit, QVBoxLayout, QWidget,
)

from core import problem_report
from core.localization import t
from core.user_errors import describe
from gui.components.dialog_kit import DialogShell, accent_button, make_checkbox, outline_button
from gui.theme import COLORS

DISCORD = "https://discord.gg/mbr3YxZzrr"
LIMIT_MB = 10


def _pictures() -> list:
    active = QApplication.activeWindow()
    windows = [w for w in QApplication.topLevelWidgets()
               if w.isVisible() and not w.isMinimized() and w.width() >= 300 and w.height() >= 200
               and w.windowType() in (Qt.Window, Qt.Dialog, Qt.Tool)]
    found = []
    for window in sorted(windows, key=lambda w: w is not active)[:4]:
        try:
            data = QBuffer()
            data.open(QIODevice.WriteOnly)
            if window.grab().save(data, "PNG"):
                found.append(data.data().data())
        except Exception as e:
            print(f"[WARNING] report_dialog: no picture of {type(window).__name__}: {type(e).__name__}: {e}")
    return found


def _project():
    for window in QApplication.topLevelWidgets():
        tabs = getattr(window, "tabs", None)
        if isinstance(tabs, dict):
            tab = dict.get(tabs, "generator")
            project = getattr(tab, "project_data", None)
            if project and project.get("cars"):
                project = copy.deepcopy(project)
                for key, entry in (("mod_name", "mod_name_entry_sidebar"), ("author", "author_entry_sidebar")):
                    entry = getattr(tab, entry, None)
                    if entry is not None:
                        project[key] = entry.text().strip()
                return project
    return None


class ReportDialog(DialogShell):
    _made = Signal(str, str, str)

    def __init__(self, parent, pictures: list):
        super().__init__(parent, t("problem_report.title", default="Report a problem"), 560)
        self._taken = pictures
        self._busy = False
        self._path = ""
        self._made.connect(self._on_made)
        self._pages = (self._build_question(), self._build_ready())
        for page in self._pages:
            self.body.addWidget(page)
        self.add_footer()
        self._show_page(0)

    @staticmethod
    def _label(text: str = "", size: int = 13, quiet: bool = False, bold: bool = False) -> QLabel:
        label = QLabel(text)
        label.setWordWrap(True)
        label.setStyleSheet(f"color:{COLORS['text_secondary' if quiet else 'text']}; background:transparent; border:none;"
                            f"font-size:{size}px; font-weight:{'bold' if bold else 'normal'};")
        return label

    def _warning(self) -> QLabel:
        label = self._label("", 13)
        label.setStyleSheet(f"color:{COLORS['text']}; background:{COLORS['card_bg']}; font-size:13px; padding:8px 10px;"
                            f"border:1px solid {COLORS['warning']}; border-radius:8px;")
        label.hide()
        return label

    def _build_question(self) -> QWidget:
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        col.addWidget(self._label(t("problem_report.question", default="What did you do, and what went wrong?"), 15, bold=True))
        self._note = QPlainTextEdit()
        self._note.setPlaceholderText(t("problem_report.example", default=(
            "For example: I added a skin to the Covet and pressed Generate Mod. An error came up and no mod was made.")))
        self._note.setAccessibleName(t("problem_report.question", default="What did you do, and what went wrong?"))
        self._note.setTabChangesFocus(True)
        self._note.setFixedHeight(110)
        self._note.setStyleSheet(f"""
            QPlainTextEdit {{
                background:{COLORS['card_bg']}; color:{COLORS['text']}; font-size:13px;
                border:1px solid {COLORS['border']}; border-radius:8px; padding:6px;
                selection-background-color:{COLORS['accent']};
            }}
            QPlainTextEdit:focus {{ border-color:{COLORS['accent']}; }}
        """)
        col.addWidget(self._note)
        self._with_pictures = make_checkbox(t("problem_report.with_picture", default="Add a picture of the BeamSkin Studio window"))
        self._with_pictures.setChecked(bool(self._taken))
        self._with_pictures.setVisible(bool(self._taken))
        col.addWidget(self._with_pictures)
        self._project_data = _project()
        self._with_project = make_checkbox(t("problem_report.with_project", default="Add the open project (its settings, not its images)"))
        self._with_project.setChecked(self._project_data is not None)
        self._with_project.setVisible(self._project_data is not None)
        col.addWidget(self._with_project)
        self._with_mod = make_checkbox(t("problem_report.with_mod", default="Add the finished mod of this project"))
        self._with_mod.setVisible(self._project_data is not None)
        col.addWidget(self._with_mod)
        about_mod = self._label(t("problem_report.with_mod_hint", default=(
            "Made the way Generate Mod makes it, with skins scaled down to 4K. Your own files stay as they are. This can "
            "take a minute and make the report larger than {limit} MB."), limit=LIMIT_MB), 12, quiet=True)
        about_mod.setContentsMargins(26, 0, 0, 0)
        about_mod.setVisible(self._project_data is not None)
        col.addWidget(about_mod)
        col.addWidget(self._label(t("problem_report.contents", default=(
            "The report is a .zip file with the log, your settings, and details about your computer and folders. Your "
            "Windows user name is removed from folder names. Nothing is sent until you share the file.")), 12, quiet=True))
        self._error = self._label("", 12)
        self._error.hide()
        col.addWidget(self._error)
        return page

    def _build_ready(self) -> QWidget:
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        col.addWidget(self._label(t("problem_report.ready", default="Your report is ready"), 15, bold=True))
        col.addWidget(self._label(t("problem_report.how_to_send", default=(
            "The file is copied. Open Discord or GitHub, click into the message and press Ctrl+V. "
            "You can also drag the file in from its folder."))))
        self._name = self._label("", 12, quiet=True)
        self._name.setTextInteractionFlags(Qt.TextSelectableByMouse)
        col.addWidget(self._name)
        self._too_large = self._warning()
        col.addWidget(self._too_large)
        self._no_mod = self._warning()
        col.addWidget(self._no_mod)
        grid = QGridLayout()
        grid.setSpacing(10)
        for number, (text, run, make) in enumerate((
                (t("problem_report.open_discord", default="Open Discord"), self._open_discord, accent_button),
                (t("problem_report.open_github", default="Open GitHub"), self._open_github, outline_button),
                (t("problem_report.show_file", default="Show the file"), self._show_file, outline_button))):
            button = make(text, height=42, font_size=11)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _checked=False, r=run: r())
            grid.addWidget(button, 0, number)
            grid.setColumnStretch(number, 1)
        col.addLayout(grid)
        return page

    def _show_page(self, number: int) -> None:
        while self.footer.count():
            widget = self.footer.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        for i, page in enumerate(self._pages):
            page.setVisible(i == number)
        if number:
            back = outline_button(t("common.back"), height=38, font_size=11)
            back.setAutoDefault(False)
            back.clicked.connect(lambda _checked=False: self._show_page(0))
            self.footer.addWidget(back)
        self.footer.addStretch(1)
        self._close = outline_button(t("common.close") if number else t("common.cancel"), height=38, font_size=11)
        self._close.setAutoDefault(False)
        self._close.clicked.connect(self.reject)
        self.footer.addWidget(self._close)
        if number == 0:
            self._create = accent_button(t("problem_report.create", default="Create report"), height=38, font_size=11)
            self._create.clicked.connect(self._on_create)
            self.footer.addWidget(self._create)
            self._note.setFocus()

    def _on_create(self) -> None:
        if self._busy:
            return
        self._busy = True
        self._error.hide()
        self._create.setEnabled(False)
        self._close.setEnabled(False)
        self._create.setText(t("problem_report.creating", default="Creating…"))
        note = self._note.toPlainText()
        pictures = self._taken if self._with_pictures.isChecked() else []
        project = self._project_data if self._with_project.isChecked() else None
        mod_of = self._project_data if self._with_mod.isChecked() else None

        def run():
            no_mod = []
            try:
                path, problem = problem_report.write(note, project, pictures, mod_of=mod_of, no_mod=no_mod.append), ""
            except Exception as e:
                print(f"[ERROR] report_dialog: {type(e).__name__}: {e}")
                path, problem = "", describe(e)
            self._made.emit(path, problem, describe(no_mod[0]) if no_mod else "")

        threading.Thread(target=run, name="problem-report", daemon=True).start()

    def _on_made(self, path: str, problem: str, no_mod: str) -> None:
        self._busy = False
        if not path:
            self._error.setText(t("problem_report.failed", default="The report couldn’t be created.") + " " + problem)
            self._error.setStyleSheet(self._error.styleSheet() + f"color:{COLORS['error']};")
            self._error.show()
            self._create.setEnabled(True)
            self._close.setEnabled(True)
            self._create.setText(t("problem_report.create", default="Create report"))
            return
        self._path = path
        self._name.setText(os.path.join(os.path.basename(os.path.dirname(path)), os.path.basename(path)))
        size = os.path.getsize(path) / 2**20
        self._too_large.setVisible(size > LIMIT_MB)
        if size > LIMIT_MB:
            text = t("problem_report.too_large", default=(
                "This report is {size} MB. You can’t share it on the BeamSkin Studio Discord server unless you have Discord "
                "Nitro, because the limit there is {limit} MB."), size=f"{size:.1f}", limit=LIMIT_MB)
            if self._with_mod.isChecked() and not no_mod:
                text += " " + t("problem_report.without_mod", default="To make it smaller, go back and leave out the mod.")
            self._too_large.setText(text)
        self._no_mod.setVisible(bool(no_mod))
        self._no_mod.setText(t("problem_report.no_mod", default=(
            "The mod couldn’t be made, so the report says why instead.")) + " " + no_mod)
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(path)])
        QApplication.clipboard().setMimeData(data)
        self._show_page(1)

    def reject(self) -> None:
        if not self._busy:
            super().reject()

    def _open_discord(self) -> None:
        webbrowser.open(DISCORD)

    def _open_github(self) -> None:
        from core.updater import get_github_repo
        note = problem_report.clean(self._note.toPlainText().strip())
        title = (note.splitlines() or ["Problem report"])[0][:80]
        body = (f"{note[:2500]}\n\n---\n{problem_report.computer()}\n\n"
                f"**Paste or drag the report here:** {os.path.basename(self._path)}\n")
        webbrowser.open(f"{get_github_repo()}/issues/new?title={quote(title)}&body={quote(body)}")

    def _show_file(self) -> None:
        try:
            problem_report.show_in_folder(self._path)
        except OSError as e:
            print(f"[WARNING] report_dialog: {type(e).__name__}: {e}")


_open = False


def open_report(parent) -> None:
    global _open
    if _open:
        return
    _open = True
    try:
        started = time.perf_counter()
        pictures = _pictures()
        print(f"[DEBUG] open_report: {len(pictures)} picture(s) in {time.perf_counter() - started:.2f} s")
        ReportDialog(parent.window() if parent is not None else None, pictures).exec()
    finally:
        _open = False
