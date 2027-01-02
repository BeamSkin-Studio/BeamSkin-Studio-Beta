from __future__ import annotations

import copy
import os
import re
import threading
import time
import webbrowser
from urllib.parse import quote

from PySide6.QtCore import QBuffer, QIODevice, QMimeData, QPoint, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QApplication, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QTextEdit, QVBoxLayout, QWidget,
)

from core import problem_report, self_check
from core.localization import t
from core.user_errors import describe
from utils import session_log, start_watch
from gui.components.dialog_kit import DialogShell, accent_button, make_checkbox, outline_button
from gui.theme import COLORS

DISCORD = "https://discord.gg/mbr3YxZzrr"
LIMIT_MB = 10
GITHUB_MB = 25
_MOST_CAUSES = 4
_ONLY_IN_THE_APP = ("game_folder", "mods_folder", "mods_not_writable", "other_mods_folder", "preview")


def _is_personal(text: str) -> bool:
    return problem_report.clean(text) != text or ("…" in text and re.search(r"[\\/]", text) is not None)


def _personal_places(window) -> list:
    found = []
    for widget in window.findChildren(QWidget):
        if not widget.isVisibleTo(window):
            continue
        personal = False
        if type(widget).__module__.startswith("gui.online"):
            personal = True
        elif isinstance(widget, (QLabel, QLineEdit, QAbstractButton)):
            personal = _is_personal(widget.text())
        elif isinstance(widget, QComboBox):
            personal = _is_personal(widget.currentText())
        elif isinstance(widget, (QPlainTextEdit, QTextEdit)):
            personal = _is_personal(widget.toPlainText())
        elif isinstance(widget, QAbstractItemView) and widget.model() is not None:
            texts = (widget.model().index(row, column, widget.rootIndex()).data()
                     for row in range(min(500, widget.model().rowCount(widget.rootIndex())))
                     for column in range(widget.model().columnCount(widget.rootIndex())))
            personal = any(_is_personal(str(text)) for text in texts if text)
        seen = widget.visibleRegion().boundingRect() if personal else None
        if seen and not seen.isEmpty():
            found.append(seen.translated(widget.mapTo(window, QPoint(0, 0))))
    return found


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
            picture = window.grab()
            painter = QPainter(picture)
            try:
                for place in _personal_places(window):
                    painter.fillRect(place, QColor(110, 110, 110))
            finally:
                painter.end()
            if picture.save(data, "PNG"):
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
    _made_smaller = Signal(str, str, int)
    _checked = Signal(object, object)

    def __init__(self, parent, pictures: list, start: tuple = ()):
        super().__init__(parent, start_watch.texts()("title") if start else t("problem_report.title", default="Report a problem"), 560)
        self._start = start
        self.try_again = False
        self._taken = pictures
        self._busy = False
        self._path = ""
        self._findings = None
        self._subject = None
        self._saved_project, self._saved_path = None, ""
        self._made.connect(self._on_made)
        self._made_smaller.connect(self._on_made_smaller)
        self._checked.connect(self._on_checked)
        self._pages = (self._build_question(), self._build_ready())
        for page in self._pages:
            self.body.addWidget(page)
        self.add_footer()
        self._show_page(0)
        self._look_for_causes()

    def _look_for_causes(self) -> None:
        self._findings, project = None, self._subject

        def run():
            try:
                found = self_check.check(project)
            except Exception as e:
                print(f"[WARNING] report_dialog: nothing was checked: {type(e).__name__}: {e}")
                found = None
            try:
                self._checked.emit(found, project)
            except RuntimeError:
                pass

        threading.Thread(target=run, name="self-check", daemon=True).start()

    def _on_checked(self, found, project) -> None:
        if project is not self._subject:
            return
        if self._start and found is not None:
            found = [f for f in found if f.key not in _ONLY_IN_THE_APP]
        self._findings = found
        lines = self._causes.layout()
        while lines.count() > 1:
            lines.takeAt(1).widget().deleteLater()
        texts = list(dict.fromkeys(f.text for f in found or () if f.text and f.level != self_check.INFO))[:_MOST_CAUSES]
        for text in texts:
            lines.addWidget(self._label(text))
        self._causes.setVisible(bool(texts))
        QTimer.singleShot(0, self._fit)

    def _fit(self) -> None:
        middle = self.geometry().center()
        self.adjustSize()
        frame = self.frameGeometry()
        frame.moveCenter(middle)
        screen = self.screen().availableGeometry()
        self.move(max(screen.left(), frame.left()), max(screen.top(), frame.top()))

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
        self._causes = QFrame()
        self._causes.setObjectName("causes")
        self._causes.setStyleSheet(f"QFrame#causes {{ background:{COLORS['card_bg']}; border:1px solid {COLORS['warning']}; border-radius:8px; }}")
        causes = QVBoxLayout(self._causes)
        causes.setContentsMargins(12, 10, 12, 10)
        causes.setSpacing(6)
        causes.addWidget(self._label(t("self_check.title", default="This may be the cause"), 13, bold=True))
        self._causes.hide()
        if self._start:
            col.addWidget(self._label(start_watch.guidance(self._start[0])))
        col.addWidget(self._causes)
        col.addWidget(self._label(t("problem_report.question", default="What did you do, and what went wrong?"), 15, bold=True))
        self._note = QPlainTextEdit()
        self._note.setPlaceholderText(t("start_problem.example", default=(
            "For example: It worked yesterday. Since I installed a new graphics driver, it closes right away.")) if self._start else t(
            "problem_report.example", default=(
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
        self._subject = self._open_project = _project()
        is_open = self._open_project is not None
        self._with_project = make_checkbox(t("problem_report.with_project", default="Add the open project, with its skin files and mod"))
        self._with_project.setChecked(is_open)
        self._with_project.setVisible(is_open)
        self._with_project.clicked.connect(self._on_with_project)
        col.addWidget(self._with_project)
        self._with_saved = make_checkbox(t("problem_report.with_saved", default="Add a saved project, with its skin files and mod"))
        self._with_saved.clicked.connect(self._on_with_saved)
        col.addWidget(self._with_saved)
        col.addWidget(self._build_saved())
        self._about_mod = self._label(t("problem_report.with_mod_hint", default=(
            "The mod is made the way Generate Mod makes it. Skins larger than 4K are scaled down in the report. Your own files stay as they are. This can take a minute.")),
            12, quiet=True)
        self._about_mod.setVisible(is_open)
        col.addWidget(self._about_mod)
        col.addWidget(self._label(t("problem_report.contents", default=(
            "The report is a .zip file with the log, parts of BeamNG.drive’s log, your settings, and details about your "
            "computer, folders and mods. The log notes what you click, but never what you type. Your name, e-mail addresses, "
            "licence plates and hidden details in pictures are taken out. Only the author, mod and skin names you chose stay. "
            "Nothing is sent until you share the file.")), 12, quiet=True))
        self._error = self._label("", 12)
        self._error.hide()
        col.addWidget(self._error)
        return page

    def _build_saved(self) -> QWidget:
        self._saved_row = QWidget()
        row = QHBoxLayout(self._saved_row)
        row.setContentsMargins(26, 0, 0, 0)
        row.setSpacing(12)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        self._saved_name = self._label("", 13, bold=True)
        self._saved_place = self._label("", 12, quiet=True)
        for label in (self._saved_name, self._saved_place):
            label.setTextFormat(Qt.PlainText)
            label.setWordWrap(False)
            texts.addWidget(label)
        self._unreadable = self._warning()
        self._unreadable.setText(t("problem_report.unreadable", default=(
            "BeamSkin Studio can’t read this project. The file goes into the report as it is, so the cause can be found.")))
        texts.addWidget(self._unreadable)
        row.addLayout(texts, 1)
        another = self._another = outline_button(t("problem_report.choose_another", default="Choose another"), height=32, font_size=10)
        another.setAutoDefault(False)
        another.clicked.connect(lambda _checked=False: self._choose_saved() and self._on_subject())
        row.addWidget(another, 0, Qt.AlignTop)
        self._saved_row.hide()
        return self._saved_row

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
        self._smaller = outline_button(t("problem_report.make_smaller", default="Make it small enough for Discord"), height=38, font_size=11)
        self._smaller.setAutoDefault(False)
        self._smaller.clicked.connect(lambda _checked=False: self._on_smaller())
        col.addWidget(self._smaller)
        self._fits = self._label()
        self._fits.hide()
        col.addWidget(self._fits)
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
            back = self._back = outline_button(t("common.back"), height=38, font_size=11)
            back.setAutoDefault(False)
            back.clicked.connect(lambda _checked=False: self._show_page(0))
            self.footer.addWidget(back)
        self.footer.addStretch(1)
        self._close = outline_button(t("common.close") if number else t("common.cancel"), height=38, font_size=11)
        self._close.setAutoDefault(False)
        self._close.clicked.connect(self.reject)
        self.footer.addWidget(self._close)
        if self._start:
            again = self._again = outline_button(t("start_problem.try_again", default="Try again"), height=38, font_size=11)
            again.setAutoDefault(False)
            again.clicked.connect(lambda _checked=False: self._on_try_again())
            self.footer.addWidget(again)
        if number == 0:
            self._create = accent_button(t("problem_report.create", default="Create report"), height=38, font_size=11)
            self._create.clicked.connect(self._on_create)
            self.footer.addWidget(self._create)
            self._note.setFocus()

    def _on_with_project(self, on: bool) -> None:
        if on:
            self._with_saved.setChecked(False)
        self._on_subject()

    def _on_with_saved(self, on: bool) -> None:
        if on and not self._saved_path and not self._choose_saved():
            self._with_saved.setChecked(False)
            return
        self._with_project.setChecked(not on and self._open_project is not None)
        self._on_subject()

    def _choose_saved(self) -> bool:
        from gui.components.project_browser import ProjectBrowserDialog
        browser = ProjectBrowserDialog(self, choosing=True)
        chosen = browser.selected_path if browser.exec() else ""
        browser.deleteLater()
        if not chosen:
            return False
        self._saved_path, self._saved_project = chosen, None
        try:
            self._saved_project = problem_report.read_project(chosen)
        except Exception as e:
            print(f"[WARNING] report_dialog: {chosen} cannot be read: {type(e).__name__}: {e}")
        name = str((self._saved_project or {}).get("mod_name") or "").strip() or os.path.splitext(os.path.basename(chosen))[0]
        space = self._card.width() - 2 * 22 - 26 - 12 - 8 - self._another.sizeHint().width()
        for label, text, side in ((self._saved_name, name, Qt.ElideRight), (self._saved_place, chosen, Qt.ElideMiddle)):
            label.ensurePolished()
            label.setText(label.fontMetrics().elidedText(text, side, space))
            label.setToolTip(text)
        self._unreadable.setVisible(self._saved_project is None)
        return True

    def _on_subject(self) -> None:
        saved = self._with_saved.isChecked()
        before, self._subject = self._subject, self._saved_project if saved else self._open_project
        self._saved_row.setVisible(saved)
        self._about_mod.setVisible(self._subject is not None and (saved or self._with_project.isChecked()))
        if self._subject is not before:
            self._look_for_causes()
        QTimer.singleShot(0, self._fit)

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
        saved = self._saved_path if self._with_saved.isChecked() else ""
        project = self._subject if saved or self._with_project.isChecked() else None
        asked = self._asked = dict(note=note, project=project, pictures=pictures, findings=self._findings, saved=saved,
                                   start=start_watch.describe(*self._start) if self._start else "")

        def run():
            no_mod = []
            try:
                path, problem = problem_report.write(**asked, no_mod=no_mod.append), ""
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
        self._fits.hide()
        self._show_file_of(path)
        size = os.path.getsize(path) / 2**20
        self._smaller.setVisible(size > LIMIT_MB and bool(self._asked["project"]))
        self._no_mod.setVisible(bool(no_mod))
        self._no_mod.setText(t("problem_report.no_mod", default=(
            "The mod couldn’t be made, so the report says why instead.")) + " " + no_mod)
        self._show_page(1)

    def _show_file_of(self, path: str) -> None:
        self._path = path
        size = os.path.getsize(path) / 2**20
        self._name.setText(f"{os.path.join(os.path.basename(os.path.dirname(path)), os.path.basename(path))}  "
                           + (f"({size:.1f} MB)" if size >= 0.1 else f"({size * 1024:.0f} KB)"))
        self._too_large.setVisible(size > LIMIT_MB)
        self._too_large.setText(t("problem_report.too_large", default=(
            "This report is {size} MB. Discord takes up to {limit} MB without Nitro, and GitHub up to {github} MB."),
            size=f"{size:.1f}", limit=LIMIT_MB, github=GITHUB_MB))
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(path)])
        QApplication.clipboard().setMimeData(data)

    def _on_smaller(self) -> None:
        if self._busy:
            return
        self._busy = True
        self._smaller.setText(t("problem_report.making_smaller", default="Making it smaller…"))
        self._allow(False)
        path, asked = self._path, self._asked

        def run():
            try:
                new, most = problem_report.write_smaller(path, int((LIMIT_MB - 0.1) * 2**20), **asked)
                problem = ""
            except Exception as e:
                print(f"[ERROR] report_dialog: {type(e).__name__}: {e}")
                new, problem, most = "", describe(e), 0
            self._made_smaller.emit(new, problem, most)

        threading.Thread(target=run, name="problem-report", daemon=True).start()

    def _allow(self, on: bool) -> None:
        for button in (*self._pages[1].findChildren(QAbstractButton), self._back, self._close):
            button.setEnabled(on)

    def _on_made_smaller(self, path: str, problem: str, most: int) -> None:
        self._busy = False
        self._allow(True)
        self._smaller.setText(t("problem_report.make_smaller", default="Make it small enough for Discord"))
        if path:
            self._show_file_of(path)
            self._smaller.hide()
            self._fits.setText(t("problem_report.smaller_skins", default=(
                "The skins in this report are scaled down to {pixels} pixels."), pixels=most) if most else t(
                "problem_report.only_described", default=(
                    "The skin files and the mod were too large, so this report only describes them.")))
        else:
            self._fits.setText(t("problem_report.failed", default="The report couldn’t be created.") + " " + problem)
        self._fits.show()
        QTimer.singleShot(0, self._fit)

    def _on_try_again(self) -> None:
        if not self._busy:
            self.try_again = True
            self.accept()

    def reject(self) -> None:
        if not self._busy:
            super().reject()

    def _open_discord(self) -> None:
        webbrowser.open(DISCORD)

    def _open_github(self) -> None:
        from core.updater import get_github_repo
        note = problem_report.clean(self._note.toPlainText().strip())
        title = (note.splitlines() or ["Problem report"])[0][:80]
        before = next(iter(session_log.earlier()), "") if self._start else ""
        errors = "".join(f"\n- `{name[:150]}`" for name in problem_report.names_of_errors(log=session_log.read(before) if before else ""))
        causes = "".join(f"\n- {f.key}: {problem_report.clean(f.detail)[:200]}" for f in (self._findings or [])[:_MOST_CAUSES]
                         if f.level != self_check.INFO)
        body = (f"{note[:2500]}\n\n---\n{problem_report.computer()}\n"
                + (f"\n**It does not start.** {problem_report.clean(start_watch.describe(*self._start))}\n" if self._start else "")
                + (f"\nErrors in this session:{errors}\n" if errors else "") + (f"\nLikely causes:{causes}\n" if causes else "") + "\n"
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
