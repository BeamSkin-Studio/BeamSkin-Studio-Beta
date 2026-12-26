from __future__ import annotations
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from gui.theme import COLORS, font
from gui.components.dialog_kit import (
    DialogShell, accent_button, body_label, outline_button,
    danger_button, kind_badge, kind_color, lbl_qss,
)

try:
    from core.localization import t
except ImportError as _exc:
    print(f"[DEBUG] confirmation_dialog.py: import failed ({_exc}), using fallback")
    def t(key, **kw):
        return kw.get("default", key)


class _MessageDialog(DialogShell):

    def __init__(self, parent: QWidget, title: str, message: str, icon: str,
                 accent: str | None = None, subtitle: str = "",
                 width: int = 460, kind: str = "question"):
        super().__init__(parent, title, width, icon="", accent=accent or kind_color(kind),
                         header=False, body_margins=(24, 22, 24, 20))
        self.result = False
        self._kind = kind

        row = QHBoxLayout()
        row.setSpacing(16)
        row.addWidget(kind_badge(kind), 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(6)
        self._alert_title = QLabel(title)
        self._alert_title.setFont(font(15, "bold"))
        self._alert_title.setWordWrap(True)
        self._alert_title.setStyleSheet(lbl_qss("text"))
        col.addWidget(self._alert_title)
        if message:
            col.addWidget(body_label(message, secondary=True, size=12))
        note = (subtitle or "").strip()
        if note and note.rstrip(".").casefold() not in (message or "").casefold():
            note_lbl = QLabel(note)
            note_lbl.setFont(font(11, "bold"))
            note_lbl.setWordWrap(True)
            note_lbl.setStyleSheet(f"color:{kind_color(kind)};background:transparent;border:none;")
            col.addSpacing(2)
            col.addWidget(note_lbl)
        row.addLayout(col, 1)
        self.body.addLayout(row)

    def set_title(self, text: str, icon: str = ""):
        self._alert_title.setText(text)

    def _on_confirm(self):
        self.result = True
        self.accept()

    def _on_cancel(self):
        self.result = False
        self.reject()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self._on_cancel()
            return
        super().keyPressEvent(event)

    def show_and_get(self) -> bool:
        self.exec()
        return self.result


class DangerConfirmationDialog(_MessageDialog):
    def __init__(
        self,
        parent:       QWidget,
        title:        str,
        message:      str,
        colors:       dict,
        confirm_text: Optional[str] = None,
        cancel_text:  Optional[str] = None,
        icon:         str  = "🗑️",
        irreversible: bool = True,
    ):
        confirm_text = confirm_text or t("dialog.yes", default="Yes")
        cancel_text  = cancel_text  or t("dialog.no",  default="No")
        super().__init__(
            parent, title, message, icon, accent=COLORS["error"],
            subtitle=t("dialog.irreversible", default="This action cannot be undone")
            if irreversible else "",
            kind="danger",
        )
        cancel_btn  = outline_button(cancel_text)
        confirm_btn = danger_button(confirm_text)
        cancel_btn.clicked.connect(self._on_cancel)
        confirm_btn.clicked.connect(self._on_confirm)
        self.footer.addWidget(cancel_btn, 1)
        self.footer.addWidget(confirm_btn, 1)
        self.add_footer()
        cancel_btn.setFocus()


class ConfirmationDialog(_MessageDialog):
    def __init__(
        self,
        parent: QWidget,
        title: str,
        message: str,
        colors: dict,
        confirm_text: Optional[str] = None,
        cancel_text:  Optional[str] = None,
        icon: str = "❓",
        danger: bool = False,
    ):
        confirm_text = confirm_text or t("dialog.yes", default="Yes")
        cancel_text  = cancel_text  or t("dialog.no",  default="No")
        self._danger = danger
        accent = COLORS["error"] if danger else None
        super().__init__(parent, title, message, icon, accent=accent,
                         kind="danger" if danger else "question")

        cancel_btn  = outline_button(cancel_text)
        confirm_btn = danger_button(confirm_text) if danger else accent_button(confirm_text)
        cancel_btn.clicked.connect(self._on_cancel)
        confirm_btn.clicked.connect(self._on_confirm)
        self.footer.addWidget(cancel_btn, 1)
        self.footer.addWidget(confirm_btn, 1)
        self.add_footer()
        (cancel_btn if danger else confirm_btn).setFocus()


class InfoDialog(_MessageDialog):
    def __init__(
        self,
        parent: QWidget,
        title: str,
        message: str,
        colors: dict,
        button_text: Optional[str] = None,
        icon: str = "ℹ️",
        type: str = "info",
    ):
        accent = {
            "error":   COLORS["error"],
            "warning": COLORS["warning"],
            "success": COLORS["success"],
        }.get(type)
        super().__init__(parent, title, message, icon, accent=accent,
                         kind=type if type in ("error", "warning", "success", "info") else "info")
        self._type = type

        ok_btn = accent_button(button_text or t("dialog.ok", default="OK"))
        ok_btn.clicked.connect(self.accept)
        print(f"[NOTICE] {type}: {title}: {message}")
        from core.user_errors import is_unexplained
        if type == "error" and is_unexplained(message or ""):
            report_btn = outline_button(t("problem_report.title", default="Report a problem"))
            report_btn.clicked.connect(self._report)
            self.footer.addWidget(report_btn, 1)
            self.footer.addWidget(ok_btn, 1)
        else:
            self.footer.addStretch(1)
            self.footer.addWidget(ok_btn, 2)
            self.footer.addStretch(1)
        self.add_footer()
        ok_btn.setFocus()

    def _report(self):
        from gui.components.report_dialog import open_report
        open_report(self)
        self.accept()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
            self.accept()
            return
        super().keyPressEvent(event)


class ChoiceDialog(_MessageDialog):

    def __init__(self, parent: QWidget, title: str, message: str,
                 choices: list[tuple[str, str]], kind: str = "question",
                 cancel_text: Optional[str] = None):
        super().__init__(parent, title, message, "", kind=kind, width=480)
        self.choice: Optional[str] = None
        cancel_btn = outline_button(cancel_text or t("dialog.cancel", default="Cancel"),
                                    height=38, font_size=12, bold=False)
        cancel_btn.clicked.connect(self._on_cancel)
        self.footer.addWidget(cancel_btn)
        self.footer.addStretch(1)
        for key, label in choices:
            btn = outline_button(label, height=38, font_size=12)
            btn.clicked.connect(lambda _checked=False, k=key: self._pick(k))
            self.footer.addWidget(btn)
        self.add_footer()

    def _pick(self, key: str):
        self.choice = key
        self.result = True
        self.accept()


def ask_choice(parent, title: str, message: str, choices: list[tuple[str, str]],
               kind: str = "question", cancel_text: Optional[str] = None) -> Optional[str]:
    dlg = ChoiceDialog(parent, title, message, choices, kind=kind, cancel_text=cancel_text)
    dlg.exec()
    return dlg.choice


def askyesno(parent, title: str, message: str, colors: dict,
             icon: str = "❓", danger: bool = False) -> bool:
    yes = t("dialog.yes", default="Yes")
    no  = t("dialog.no",  default="No")
    if danger:
        d = DangerConfirmationDialog(parent, title, message, colors,
                                     confirm_text=yes, cancel_text=no, icon=icon)
    else:
        d = ConfirmationDialog(parent, title, message, colors,
                               confirm_text=yes, cancel_text=no, icon=icon)
    return d.show_and_get()


def askokcancel(parent, title: str, message: str, colors: dict,
                icon: str = "❓", danger: bool = False) -> bool:
    ok     = t("dialog.ok",     default="OK")
    cancel = t("dialog.cancel", default="Cancel")
    if danger:
        d = DangerConfirmationDialog(parent, title, message, colors,
                                     confirm_text=ok, cancel_text=cancel, icon=icon)
    else:
        d = ConfirmationDialog(parent, title, message, colors,
                               confirm_text=ok, cancel_text=cancel, icon=icon)
    return d.show_and_get()


def showinfo(parent, title: str, message: str, colors: dict, icon: str = "ℹ️"):
    InfoDialog(parent, title, message, colors, icon=icon, type="info").exec()


def showwarning(parent, title: str, message: str, colors: dict, icon: str = "⚠️"):
    InfoDialog(parent, title, message, colors, icon=icon, type="warning").exec()


def showerror(parent, title: str, message: str, colors: dict, icon: str = "❌"):
    InfoDialog(parent, title, message, colors, icon=icon, type="error").exec()


def showsuccess(parent, title: str, message: str, colors: dict, icon: str = "✅"):
    InfoDialog(parent, title, message, colors, icon=icon, type="success").exec()
