from __future__ import annotations
import re
from typing import Optional

from PySide6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve, QRect, QEvent, Signal, Property, QPoint, QObject
from PySide6.QtGui import QColor, QPainter, QBrush, QEnterEvent, QFontMetrics
from PySide6.QtWidgets import QWidget, QFrame, QLabel, QPushButton, QLineEdit, QVBoxLayout, QHBoxLayout, QGraphicsOpacityEffect, QStackedWidget, QSizePolicy

from gui.theme import COLORS, font, drop_shadow, fade_in


class ToggleSwitch(QWidget):
    stateChanged = Signal(int)

    _W, _H = 44, 24

    def __init__(self, parent=None):
        super().__init__(parent)
        self._checked = False
        self._pos     = 0.0
        self.setFixedSize(self._W, self._H)
        self.setCursor(Qt.PointingHandCursor)
        self._anim = QPropertyAnimation(self, b"_switch_pos", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutCubic)

    def _get_pos(self) -> float:
        return self._pos

    def _set_pos(self, v: float):
        self._pos = v
        self.update()

    _switch_pos = Property(float, _get_pos, _set_pos)

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool):
        if self._checked == checked:
            return
        self._checked = checked
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()
        self.stateChanged.emit(2 if checked else 0)

    def setEnabled(self, enabled: bool):
        super().setEnabled(enabled)
        self.setCursor(Qt.PointingHandCursor if enabled else Qt.ArrowCursor)
        self.update()

    def toggle(self):
        self.setChecked(not self._checked)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.toggle()
        super().mousePressEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self._W, self._H
        r    = h / 2

        off_c = QColor(COLORS.get("border",  "#555555"))
        on_c  = QColor(COLORS.get("accent",  "#f97316"))
        t     = self._pos
        track = QColor(
            int(off_c.red()   + (on_c.red()   - off_c.red())   * t),
            int(off_c.green() + (on_c.green() - off_c.green()) * t),
            int(off_c.blue()  + (on_c.blue()  - off_c.blue())  * t),
        )
        thumb_color = QColor("white")
        if not self.isEnabled():
            gray = (track.red() + track.green() + track.blue()) // 3
            light = QColor(COLORS.get("frame_bg", "#000000")).lightness() > 127
            track = QColor(gray, gray, gray).darker(108) if light else QColor(gray, gray, gray).lighter(115)
            thumb_color = QColor(240, 240, 240) if light else QColor(210, 210, 210)

        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(track))
        p.drawRoundedRect(0, 0, w, h, r, r)

        margin  = 3
        thumb_d = h - margin * 2
        travel  = w - thumb_d - margin * 2
        x       = int(margin + self._pos * travel)
        p.setBrush(QBrush(thumb_color))
        p.drawEllipse(QRect(x, margin, thumb_d, thumb_d))

        p.end()

class Card(QFrame):
    def __init__(
        self,
        parent: Optional[QWidget] = None,
        bg: str = None,
        radius: int = 12,
        shadow: bool = True,
        border: bool = True,
    ):
        super().__init__(parent)
        self._bg     = bg or COLORS["card_bg"]
        self._radius = radius
        self._border = border
        self._apply_style()
        if shadow:
            drop_shadow(self, blur=16, offset=(0, 4))

    def _apply_style(self):
        b = f"1px solid {COLORS['border']}" if self._border else "none"
        self.setStyleSheet(f"""
            QFrame {{
                background-color: {self._bg};
                border-radius: {self._radius}px;
                border: {b};
            }}
        """)

    def set_bg(self, color: str):
        self._bg = color
        self._apply_style()

class AnimButton(QPushButton):
    def __init__(
        self,
        text: str = "",
        parent: Optional[QWidget] = None,
        fg: str = None,
        fg_hover: str = None,
        text_color: str = None,
        radius: int = 8,
        font_size: int = 13,
        bold: bool = True,
        icon_text: str = "",
        padding: str = "8px 18px",
    ):
        super().__init__(text, parent)
        self._fg       = fg       or COLORS["accent"]
        self._fg_hover = fg_hover or COLORS["accent_hover"]
        self._tc       = text_color or COLORS["accent_text"]
        self._radius   = radius
        self._fs       = font_size
        self._bold     = bold
        self._padding  = padding
        self._hovered  = False

        self.setFont(font(font_size, "bold" if bold else "normal"))

        if icon_text:
            self.setText(f"{icon_text}  {text}")

        self._apply(hover=False)
        self.setCursor(Qt.PointingHandCursor)

    def _apply(self, hover: bool):
        bg = self._fg_hover if hover else self._fg
        w  = "bold" if self._bold else "normal"
        self.setStyleSheet(f"""
            QPushButton {{
                background-color: {bg};
                color: {self._tc};
                border-radius: {self._radius}px;
                border: none;
                padding: {self._padding};
                font-size: {self._fs}px;
                font-weight: {w};
            }}
            QPushButton:pressed {{
                background-color: {COLORS['accent_dim']};
            }}
            QPushButton:disabled {{
                background-color: {COLORS['border']};
                color: {COLORS['text_muted']};
            }}
        """)

    def enterEvent(self, event: QEnterEvent):
        self._hovered = True
        self._apply(hover=True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._apply(hover=False)
        super().leaveEvent(event)

class GhostButton(QPushButton):
    def __init__(
        self,
        text: str = "",
        parent: Optional[QWidget] = None,
        font_size: int = 13,
        radius: int = 8,
        bold: bool = False,
    ):
        super().__init__(text, parent)
        self._fs     = font_size
        self._radius = radius
        self._bold   = bold
        self.setFont(font(font_size, "bold" if bold else "normal"))
        self.setCursor(Qt.PointingHandCursor)
        self._apply_normal()

    def _apply_normal(self):
        w = "bold" if self._bold else "normal"
        self.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                color: {COLORS['text_secondary']};
                border-radius: {self._radius}px;
                border: 1px solid {COLORS['border']};
                padding: 8px 16px;
                font-size: {self._fs}px;
                font-weight: {w};
            }}
            QPushButton:hover {{
                background-color: {COLORS['card_hover']};
                color: {COLORS['text']};
                border-color: {COLORS['accent']};
            }}
            QPushButton:pressed {{
                background-color: {COLORS['card_bg']};
            }}
        """)

class LabelledEntry(QWidget):
    textChanged = Signal(str)

    def __init__(
        self,
        label: str = "",
        placeholder: str = "",
        parent: Optional[QWidget] = None,
        read_only: bool = False,
    ):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        if label:
            lbl = QLabel(label, self)
            lbl.setFont(font(11, "bold"))
            lbl.setStyleSheet(
                f"color:{COLORS['text']};background:transparent;border:none;"
            )
            layout.addWidget(lbl)

        self.entry = QLineEdit(self)
        self.entry.setPlaceholderText(placeholder)
        self.entry.setReadOnly(read_only)
        self.entry.setFont(font(13))
        self.entry.setMinimumHeight(36)
        self.entry.setStyleSheet(f"""
            QLineEdit {{
                background-color: {COLORS['frame_bg']};
                color: {COLORS['text']};
                border: 1px solid {COLORS['border']};
                border-radius: 8px;
                padding: 6px 10px;
                font-size: 13px;
                selection-background-color: {COLORS['accent']};
            }}
            QLineEdit:focus {{
                border-color: {COLORS['border_focus']};
            }}
            QLineEdit:read-only {{
                color: {COLORS['text_secondary']};
            }}
        """)
        self.entry.textChanged.connect(self.textChanged)
        layout.addWidget(self.entry)
        self._problem = None

    def text(self) -> str:
        return self.entry.text()

    def show_problem(self, text: str):
        if self._problem is None:
            if not text:
                return
            self._problem = QLabel(self)
            self._problem.setFont(font(10))
            self._problem.setWordWrap(True)
            self._problem.setStyleSheet(f"color:{COLORS['error']};background:transparent;border:none;")
            self.layout().addWidget(self._problem)
        self._problem.setText(text)
        self._problem.setVisible(bool(text))

    def set_text(self, t: str):
        self.entry.setText(t)

    def clear(self):
        self.entry.clear()

class HSeparator(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.HLine)
        self.setFixedHeight(1)
        self.setStyleSheet(f"background:{COLORS['separator']};border:none;")

_KINDS = {
    "success": ("\u2713", "success", "#39E09B", "Success"),
    "info":    ("i",      "info",    "#4a9eff", "Information"),
    "warning": ("!",      "warning", "#ffa726", "Warning"),
    "error":   ("\u2715", "error",   "#ff4444", "Error"),
}
_KIND_ALIASES = {"ok": "success", "done": "success", "warn": "warning", "danger": "error",
                 "critical": "error", "fail": "error", "failed": "error"}
_MIN_MS = {"success": 2800, "info": 3500, "warning": 5000, "error": 8000}
_MAX_MS = 20000
_MAX_VISIBLE = 4
_LEADING_SYMBOLS = re.compile(
    "^(?:[\u2190-\u21FF\u2300-\u23FF\u25A0-\u25FF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D"
    "\U0001F000-\U0001FAFF]+\\s*)+")


def _kind(kind: str) -> str:
    k = str(kind or "info").strip().lower()
    k = _KIND_ALIASES.get(k, k)
    return k if k in _KINDS else "info"


def _clean_message(message) -> str:
    text = str(message if message is not None else "").strip()
    stripped = _LEADING_SYMBOLS.sub("", text).strip()
    return stripped or text


def _reading_ms(text: str) -> int:
    words = len(re.findall(r"\S+", text))
    return 1500 + 260 * words


class _ToastStack(QObject):

    _GAP = 10

    def __init__(self, host: QWidget):
        super().__init__(host)
        self.host = host
        self.toasts: list = []
        host.installEventFilter(self)

    @staticmethod
    def of(host: QWidget) -> "_ToastStack":
        stack = getattr(host, "_toast_stack", None)
        if stack is None:
            stack = _ToastStack(host)
            host._toast_stack = stack
        return stack

    def find(self, kind: str, text: str):
        for toast in self.toasts:
            if toast.kind == kind and toast.text == text and not toast.closing:
                return toast
        return None

    def add(self, toast: "Toast"):
        self.toasts.append(toast)
        live = [x for x in self.toasts if not x.closing]
        for old in live[:-_MAX_VISIBLE]:
            old.dismiss(force=True)
        self.reflow(animate=False, only=toast)
        self.reflow(animate=True)

    def remove(self, toast: "Toast"):
        if toast in self.toasts:
            self.toasts.remove(toast)
            self.reflow(animate=True)

    def reflow(self, animate: bool = True, only=None):
        area = getattr(self.host, "toast_area", self.host.rect)()
        y = area.bottom() - Toast._MARGIN
        for toast in reversed(self.toasts):
            if toast.closing and toast is not only:
                continue
            y -= toast.height()
            target = QPoint(area.right() - toast.width() - Toast._MARGIN, y)
            if only is None or toast is only:
                toast.slide_to(target, animate and toast.isVisible())
            y -= self._GAP
        for toast in self.toasts:
            toast.raise_()

    def eventFilter(self, obj, event):
        if obj is self.host and event.type() == QEvent.Resize:
            self.reflow(animate=False)
        return False


class Toast(QFrame):
    _WIDTH      = 400
    _MAX_HEIGHT = 260
    _MARGIN     = 20

    def __init__(
        self,
        parent: QWidget,
        message: str,
        kind: str = "info",
        duration: int = 3000,
        report: bool = False,
    ):
        super().__init__(parent)
        self.kind = _kind(kind)
        self.text = _clean_message(message)
        self.closing = False
        self.count = 1
        self._hover = False
        self._anim = None
        icon, colour_key, fallback, spoken = _KINDS[self.kind]
        accent = COLORS.get(colour_key, fallback)
        self._duration = self._duration_for(duration)

        self.setObjectName("toastFrame")
        self.setAccessibleName(f"{spoken}: {self.text}")
        self.setStyleSheet(f"""
            #toastFrame {{
                background-color: {COLORS['card_bg']};
                border-radius: 10px;
                border: 1px solid {COLORS.get('border', '#2a2a2a')};
                border-left: 4px solid {accent};
            }}
            QLabel#toastBadge {{
                background: {accent}; color: {COLORS.get('card_bg', '#1e1e1e')};
                border-radius: 11px; border: none;
            }}
            QLabel#toastCount {{
                color: {accent}; background: transparent; border: none;
            }}
            QPushButton#toastClose {{
                color: {COLORS.get('text_secondary', '#999999')}; background: transparent;
                border: none; border-radius: 6px; padding: 0px;
            }}
            QPushButton#toastReport {{
                color: {COLORS['accent']}; background: transparent; border: none; padding: 0px;
                font-size: 12px; text-align: left; text-decoration: underline;
            }}
            QPushButton#toastClose:hover {{
                color: {COLORS['text']}; background: {COLORS.get('border', '#2a2a2a')};
            }}
        """)

        row = QHBoxLayout(self)
        row.setContentsMargins(14, 12, 8, 12)
        row.setSpacing(12)

        badge = QLabel(icon)
        badge.setObjectName("toastBadge")
        badge.setFixedSize(22, 22)
        badge.setAlignment(Qt.AlignCenter)
        badge.setFont(font(11, "bold"))
        row.addWidget(badge, 0, Qt.AlignTop)

        msg_lbl = QLabel(self.text)
        msg_lbl.setFont(font(13))
        msg_lbl.setStyleSheet(f"color:{COLORS['text']};background:transparent;border:none;")
        msg_lbl.setWordWrap(True)
        msg_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        msg_lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        msg_lbl.setTextFormat(Qt.PlainText)
        self._msg_lbl = msg_lbl

        side = QHBoxLayout()
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(4)
        self._count_lbl = QLabel("")
        self._count_lbl.setObjectName("toastCount")
        self._count_lbl.setFont(font(10, "bold"))
        self._count_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._count_lbl.setFixedHeight(22)
        self._count_lbl.hide()
        side.addWidget(self._count_lbl, 0, Qt.AlignTop)
        close = QPushButton("\u2715")
        close.setObjectName("toastClose")
        close.setFixedSize(22, 22)
        close.setFont(font(10))
        close.setCursor(Qt.PointingHandCursor)
        close.setToolTip("Dismiss")
        close.setAccessibleName("Dismiss notification")
        close.clicked.connect(lambda: self.dismiss(force=True))
        side.addWidget(close, 0, Qt.AlignTop)

        self.setFixedWidth(self._WIDTH)
        m = row.contentsMargins()
        text_w = (self._WIDTH - m.left() - m.right() - badge.width() - 22 - 28 - 2 * row.spacing() - 2)
        msg_lbl.ensurePolished()
        msg_lbl.setText(self._make_wrappable(self.text, QFontMetrics(msg_lbl.font()), text_w))
        msg_lbl.setFixedWidth(text_w)
        text_h = max(msg_lbl.heightForWidth(text_w), 22)
        msg_lbl.setMinimumHeight(text_h)
        body: QWidget = msg_lbl
        max_body_h = self._MAX_HEIGHT - m.top() - m.bottom()
        if text_h > max_body_h:
            from PySide6.QtWidgets import QScrollArea
            scroll = QScrollArea()
            scroll.setWidget(msg_lbl)
            scroll.setWidgetResizable(False)
            scroll.setFrameShape(QFrame.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            scroll.setFixedHeight(max_body_h)
            scroll.setFixedWidth(text_w + 14)
            scroll.setAlignment(Qt.AlignTop | Qt.AlignLeft)
            scroll.setStyleSheet(
                "QScrollArea{background:transparent;border:none;}"
                "QScrollArea > QWidget > QWidget{background:transparent;}"
            )
            body = scroll
        link_h = 0
        if report:
            link_h = 28
            link = QPushButton(_report_text())
            link.setObjectName("toastReport")
            link.setFixedHeight(22)
            link.setCursor(Qt.PointingHandCursor)
            link.clicked.connect(self._report)
            words = QVBoxLayout()
            words.setSpacing(link_h - 22)
            words.addWidget(body, 0, Qt.AlignLeft | Qt.AlignTop)
            words.addWidget(link, 0, Qt.AlignLeft)
            row.addLayout(words, 1)
        else:
            row.addWidget(body, 1, Qt.AlignLeft | Qt.AlignTop)
        row.addLayout(side)
        self.setFixedHeight(min(self._MAX_HEIGHT, text_h + m.top() + m.bottom()) + link_h)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)
        _ToastStack.of(parent).add(self)
        self.show()
        self.raise_()
        fade_in(self, 200)
        self._timer.start(self._duration)

    def _report(self):
        from gui.components.report_dialog import open_report
        window = self.window()
        self.hide()
        self.dismiss(force=True)
        open_report(window)

    def _duration_for(self, requested: int) -> int:
        return int(min(_MAX_MS, max(_MIN_MS[self.kind], int(requested or 0), _reading_ms(self.text))))

    @staticmethod
    def _make_wrappable(text: str, metrics=None, width: int = 0) -> str:
        def _soften(m):
            word = m.group(0)
            if metrics is not None and width and metrics.horizontalAdvance(word) <= width:
                return word
            return re.sub(r"([\\/_.:,-])", "\\1\u200b", word)
        return re.sub(r"\S{24,}", _soften, text)

    def bump(self, duration: int = 0):
        self.count += 1
        self._count_lbl.setText(f"\u00d7{self.count}")
        self._count_lbl.show()
        self._duration = max(self._duration, self._duration_for(duration))
        if not self._hover:
            self._timer.start(self._duration)
        self.raise_()

    def slide_to(self, target: QPoint, animate: bool):
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        if not animate or self.pos() == target:
            self.move(target)
            return
        anim = QPropertyAnimation(self, b"pos", self)
        anim.setDuration(180)
        anim.setStartValue(self.pos())
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.start()
        self._anim = anim

    def enterEvent(self, event):
        self._hover = True
        self._timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        if not self.closing:
            self._timer.start(2500)
        super().leaveEvent(event)

    def _reposition(self):
        stack = getattr(self.parent(), "_toast_stack", None)
        if stack is not None:
            stack.reflow(animate=False)

    def _dismiss(self):
        self.dismiss()

    def dismiss(self, force: bool = False):
        if self.closing or (self._hover and not force):
            return
        self.closing = True
        self._timer.stop()
        stack = getattr(self.parent(), "_toast_stack", None)
        fx = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(fx)
        anim = QPropertyAnimation(fx, b"opacity", self)
        anim.setDuration(220)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)

        def gone():
            if stack is not None:
                stack.remove(self)
            self.deleteLater()

        anim.finished.connect(gone)
        anim.start(QPropertyAnimation.DeleteWhenStopped)


def _report_text() -> str:
    from core.localization import t
    return t("problem_report.title", default="Report a problem")


def notify(parent: QWidget, message: str, kind: str = "info", duration: int = 0, report: bool = False) -> "Toast":
    host = parent
    central = getattr(parent, "centralWidget", None)
    if callable(central):
        host = central() or parent
    stack = _ToastStack.of(host)
    k, text = _kind(kind), _clean_message(message)
    print(f"[NOTICE] {k}: {text}")
    if k == "error" and not report:
        from core.user_errors import is_unexplained
        report = is_unexplained(text)
    existing = stack.find(k, text)
    if existing is not None:
        existing.bump(duration)
        return existing
    return Toast(host, text, kind=k, duration=duration, report=report)


class SectionHeader(QWidget):
    def __init__(
        self,
        title: str,
        subtitle: str = "",
        parent: Optional[QWidget] = None,
        icon: str = "",
    ):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)

        t_text = f"{icon}  {title}" if icon else title
        title_lbl = QLabel(t_text)
        title_lbl.setFont(font(20, "bold"))
        title_lbl.setStyleSheet(f"color:{COLORS['text']};background:transparent;")
        layout.addWidget(title_lbl)

        if subtitle:
            sub_lbl = QLabel(subtitle)
            sub_lbl.setFont(font(12))
            sub_lbl.setStyleSheet(
                f"color:{COLORS['text_secondary']};background:transparent;"
            )
            layout.addWidget(sub_lbl)

class FadeStack(QStackedWidget):
    def setCurrentIndex(self, index: int):
        prev = self.currentIndex()
        super().setCurrentIndex(index)
        w = self.currentWidget()
        if w and index != prev:
            fade_in(w, duration=200)

class ElidedLabel(QLabel):

    def __init__(self, text: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._full = ""
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self.setText(text)

    def setText(self, text: str) -> None:
        self._full = text or ""
        self._elide()

    def full_text(self) -> str:
        return self._full

    def _elide(self) -> None:
        width = max(0, self.width())
        shown = QFontMetrics(self.font()).elidedText(self._full, Qt.ElideRight, width) \
            if width > 0 else self._full
        super().setText(shown)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def sizeHint(self):
        hint = super().sizeHint()
        hint.setWidth(QFontMetrics(self.font()).horizontalAdvance(self._full)
                      + self.contentsMargins().left() + self.contentsMargins().right())
        return hint

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._elide()

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        hint.setWidth(0)
        return hint


class VehicleCard(QFrame):
    add_requested = Signal(str, str)

    def __init__(
        self,
        carid: str,
        display_name: str,
        parent: Optional[QWidget] = None,
        is_custom: bool = False,
        **_kwargs,
    ):
        super().__init__(parent)
        self.carid        = carid
        self.display_name = display_name

        self.setStyleSheet(f"""
            QFrame {{
                background-color: {COLORS['frame_bg']};
                border-radius: 8px;
                border: 1px solid {COLORS['border']};
            }}
            QFrame:hover {{
                border-color: {COLORS['accent']};
                background-color: {COLORS['card_hover']};
            }}
        """)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(38)

        row = QHBoxLayout(self)
        row.setContentsMargins(10, 0, 10, 0)
        row.setSpacing(8)

        name_lbl = ElidedLabel(display_name)
        name_lbl.setFont(font(13, "bold"))
        name_lbl.setStyleSheet(
            f"color:{COLORS['text']};background:transparent;border:none;"
        )
        row.addWidget(name_lbl, 1)

        if is_custom:
            mod_badge = QLabel("mod")
            mod_badge.setFont(font(8))
            mod_badge.setStyleSheet(f"""
                QLabel {{
                    color: {COLORS['text_secondary']};
                    background: transparent;
                    border: none;
                    padding: 0px 2px;
                }}
            """)
            row.addWidget(mod_badge)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.add_requested.emit(self.carid, self.display_name)
        super().mousePressEvent(event)

class Badge(QLabel):
    def __init__(
        self,
        text: str,
        color: str = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(text, parent)
        c = color or COLORS["accent"]
        self.setFont(font(10, "bold"))
        self.setStyleSheet(f"""
            QLabel {{
                background-color: {c};
                color: white;
                border-radius: 8px;
                padding: 2px 8px;
            }}
        """)
        self.setAlignment(Qt.AlignCenter)

class Spinner(QLabel):
    _FRAMES = ["◐", "◓", "◑", "◒"]

    def __init__(self, parent=None, size: int = 18):
        super().__init__(self._FRAMES[0], parent)
        self.setFont(font(size))
        self.setStyleSheet(
            f"color:{COLORS['accent']};background:transparent;border:none;"
        )
        self.setAlignment(Qt.AlignCenter)
        self._idx = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(120)

    def _tick(self):
        self._idx = (self._idx + 1) % len(self._FRAMES)
        self.setText(self._FRAMES[self._idx])

    def stop(self):
        self._timer.stop()
