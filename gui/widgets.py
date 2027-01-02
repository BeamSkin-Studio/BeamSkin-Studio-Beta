from __future__ import annotations
import re
from typing import Callable, Optional

from PySide6.QtCore import Qt, QTimer, QPropertyAnimation, QVariantAnimation, QEasingCurve, QRect, QRectF, QPointF, QEvent, Signal, Property, QObject
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QBrush, QEnterEvent, QFontMetrics
from PySide6.QtWidgets import QWidget, QFrame, QLabel, QAbstractButton, QPushButton, QLineEdit, QScrollArea, QVBoxLayout, QHBoxLayout, QGraphicsOpacityEffect, QStackedWidget, QSizePolicy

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
    "success": ("ok",      "success", "Success"),
    "info":    ("info",    "accent",  "Information"),
    "warning": ("warning", "warning", "Warning"),
    "error":   ("error",   "error",   "Error"),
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


def _first_sentence(text: str) -> tuple:
    depth = 0
    for at, char in enumerate(text):
        if char in "“„«":
            depth += 1
        elif char in "”»":
            depth = max(0, depth - 1)
        elif char == "\n" or (not depth and char in "。！？"):
            return text[:at + 1].strip(), text[at + 1:].strip()
        elif not depth and char in ".!?" and text[at + 1:at + 2].isspace():
            rest = text[at + 1:].strip()
            if not rest[:1].islower():
                return text[:at + 1].strip(), rest
    return text, ""


class Sign(QWidget):

    _COLORS = {"ok": "success", "warning": "warning", "error": "error", "busy": "accent", "info": "accent"}

    def __init__(self, kind: str = "waiting", size: int = 20, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("sign")
        self.setStyleSheet("QWidget#sign { background:transparent; }")
        self.setFixedSize(size, size)
        self._kind, self._turn = kind, 0
        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._step)

    def set_kind(self, kind: str) -> None:
        self._kind = kind
        self._timer.start() if kind == "busy" else self._timer.stop()
        self.update()

    def _step(self) -> None:
        self._turn = (self._turn + 9) % 360
        self.update()

    def paintEvent(self, _event):
        kind = self._kind
        color = QColor(COLORS[self._COLORS.get(kind, "text_secondary")])
        s = self.width()
        area = QRectF(1.5, 1.5, s - 3, s - 3)
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor(COLORS["border"]) if kind == "busy" else color, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            p.setPen(pen)
            p.drawEllipse(area)
            pen.setColor(color)
            p.setPen(pen)
            def at(x, y): return QPointF(s * x, s * y)
            if kind == "busy":
                p.drawArc(area, -self._turn * 16, 100 * 16)
            elif kind == "waiting":
                p.drawPolyline([at(.5, .3), at(.5, .52), at(.64, .6)])
            elif kind == "ok":
                p.drawPolyline([at(.31, .52), at(.45, .66), at(.7, .37)])
            elif kind == "nothing":
                p.drawLine(at(.34, .5), at(.66, .5))
            elif kind == "info":
                p.drawPoint(at(.5, .3))
                p.drawLine(at(.5, .47), at(.5, .71))
            elif kind == "warning":
                p.drawLine(at(.5, .29), at(.5, .54))
                p.drawPoint(at(.5, .7))
            elif kind == "error":
                p.drawLine(at(.36, .36), at(.64, .64))
                p.drawLine(at(.64, .36), at(.36, .64))


class _ToastBar(QWidget):

    HEIGHT = 8

    def __init__(self, card: "Toast"):
        super().__init__(card)
        self.setObjectName("toastBar")
        self.setStyleSheet("QWidget#toastBar { background:transparent; }")
        self._card  = card
        self.share  = 0.0
        self._drawn = 0.0
        self._then: Optional[Callable] = None
        self._glide = QVariantAnimation(self)
        self._glide.valueChanged.connect(self._at)
        self._glide.finished.connect(self._arrived)

    def go(self, share: float, ms: int, then: Optional[Callable] = None, curve=QEasingCurve.OutCubic) -> None:
        self._glide.stop()
        self._then = then
        self._glide.setStartValue(float(self.share))
        self._glide.setEndValue(float(min(1.0, max(0.0, share))))
        self._glide.setEasingCurve(curve)
        self._glide.setDuration(int(ms))
        self._glide.start()

    def stop(self) -> None:
        self._glide.stop()

    def _at(self, share) -> None:
        self.share = float(share)
        if abs(self.share - self._drawn) * self.width() >= 0.4:
            self.update()

    def _arrived(self) -> None:
        self.update()
        then, self._then = self._then, None
        if then is not None:
            then()

    def paintEvent(self, _event):
        self._drawn = self.share
        area = QRectF(self.rect())
        round_ = area.height() / 2
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(COLORS["scroll_track"]))
            p.drawRoundedRect(area, round_, round_)
            if self.share > 0:
                shape = QPainterPath()
                shape.addRoundedRect(area, round_, round_)
                p.setClipPath(shape)
                p.setBrush(self._card.color())
                p.drawRoundedRect(QRectF(0, 0, area.width() * self.share, area.height()), round_, round_)


class _ToastClose(QAbstractButton):
    def __init__(self, card: "Toast"):
        super().__init__(card)
        self.setObjectName("toastClose")
        self.setStyleSheet("QWidget#toastClose { background:transparent; }")
        self.setFixedSize(22, 22)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)

    def paintEvent(self, _event):
        over = self.underMouse()
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            if over:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(COLORS["border"]))
                p.drawRoundedRect(QRectF(self.rect()), 6, 6)
            p.setPen(QPen(QColor(COLORS["text" if over else "text_secondary"]), 1.5, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(7.5, 7.5), QPointF(14.5, 14.5))
            p.drawLine(QPointF(14.5, 7.5), QPointF(7.5, 14.5))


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
            if toast.kind == kind and toast.text == text and not (toast.closing or toast.working):
                return toast
        return None

    def of_work(self):
        return next((x for x in self.toasts if x.of_work and not (x.working or x.closing)), None)

    def add(self, toast: "Toast"):
        at = next((i for i, x in enumerate(self.toasts) if x.working and not x.closing), len(self.toasts))
        self.toasts.insert(at, toast)
        live = [x for x in self.toasts if not (x.closing or x.working)]
        for old in live[:-_MAX_VISIBLE]:
            old.dismiss(force=True)
        self.reflow(animate=True)

    def remove(self, toast: "Toast"):
        if toast in self.toasts:
            self.toasts.remove(toast)
            self.reflow(animate=True)

    def reflow(self, animate: bool = True):
        area = getattr(self.host, "toast_area", self.host.rect)()
        x = area.x() + area.width() - Toast.WIDTH - Toast.MARGIN
        y = area.y() + area.height() - Toast.MARGIN
        for toast in reversed(self.toasts):
            if toast.closing:
                continue
            y -= toast.full_height
            toast.slide_to(QRect(x, y, Toast.WIDTH, toast.full_height), animate)
            y -= self._GAP
        for toast in self.toasts:
            toast.raise_()

    def eventFilter(self, obj, event):
        if obj is self.host and event.type() == QEvent.Resize:
            self.reflow(animate=False)
        return False


class Toast(QFrame):
    WIDTH     = 360
    MARGIN    = 20
    _SIDE     = 14
    _TOP      = 12
    _SIGN     = 20
    _MAX_TEXT = 200

    def __init__(self, parent: QWidget, message: str, kind: str = "info", duration: int = 3000,
                 report: bool = False, working: bool = False):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setStyleSheet("QFrame#toast { background:transparent; border:none; }")
        self.kind        = "info"
        self.text        = ""
        self.count       = 1
        self.closing     = False
        self.working     = False
        self.of_work     = False
        self.full_height = 0
        self._duration   = 0
        self._hover      = False
        self._from = self._to = "accent"
        self._mix        = 1.0
        self._slide: Optional[QPropertyAnimation] = None
        self._fading: Optional[QPropertyAnimation] = None

        self._sign = Sign("info", self._SIGN, self)
        self._body = QWidget(self)
        self._body.setObjectName("toastBody")
        self._body.setStyleSheet("QWidget#toastBody { background:transparent; }")
        self._title  = self._words("text", True)
        self._detail = self._words("text_secondary", False)
        self._scroll: Optional[QScrollArea] = None
        self._link   = QPushButton(_report_text(), self)
        self._link.setStyleSheet(
            f"QPushButton {{ color:{COLORS['accent']}; background:transparent; border:none; padding:0px;"
            f" font-size:12px; font-weight:bold; text-align:left; }}"
            f"QPushButton:hover {{ text-decoration:underline; }}")
        self._link.setCursor(Qt.PointingHandCursor)
        self._link.clicked.connect(self._report)
        self._count_lbl = QLabel("", self)
        self._count_lbl.setStyleSheet(
            f"color:{COLORS['text_secondary']}; background:transparent; border:none; font-size:12px; font-weight:bold;")
        self._count_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._count_lbl.hide()
        self._close = _ToastClose(self)
        self._close.setToolTip(_t("common.close", "Close"))
        self._close.setAccessibleName("Dismiss notification")
        self._close.clicked.connect(lambda: self.dismiss(force=True))
        self._bar = _ToastBar(self)
        self._tint = QVariantAnimation(self)
        self._tint.setDuration(260)
        self._tint.valueChanged.connect(self._mixed)

        if working:
            self._work(message)
        else:
            self._say(message, _kind(kind), report)
            self._duration = self._duration_for(duration)
            self._bar.share = 1.0
        stack = _ToastStack.of(parent)
        stack.add(self)
        if self._slide is not None:
            self._slide.stop()
        place = self.geometry()
        self.move(place.x(), place.y() + 14)
        self.show()
        stack.reflow(animate=True)
        self._fade(1.0, 200)
        if not working:
            self._run_down()

    def _words(self, color: str, bold: bool) -> QLabel:
        lbl = QLabel(self._body)
        lbl.setStyleSheet(f"color:{COLORS[color]}; background:transparent; border:none; font-size:13px;"
                          f" font-weight:{'bold' if bold else 'normal'};")
        lbl.setFont(font(13, "bold" if bold else "normal"))
        lbl.setWordWrap(True)
        lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        lbl.setTextFormat(Qt.PlainText)
        return lbl

    def _say(self, text: str, kind: str, report: bool = False) -> None:
        sign, color, spoken = _KINDS[kind]
        self.kind, self.text, self.working = kind, _clean_message(text), False
        self.setAccessibleName(f"{spoken}: {self.text}")
        self._sign.set_kind(sign)
        self._link.setVisible(report)
        self._close.show()
        self._color_to(color)
        self._fit()

    def _work(self, text: str) -> None:
        self.kind, self.text, self.working, self.of_work = "info", _clean_message(text), True, True
        self.count = 1
        self.setAccessibleName(self.text)
        self._sign.set_kind("busy")
        self._link.hide()
        self._count_lbl.hide()
        self._close.hide()
        self._color_to("accent")
        self._fit()

    def set_text(self, text: str) -> None:
        text = _clean_message(text)
        if self.working and text != self.text:
            self.text = text
            self.setAccessibleName(text)
            self._fit()
            self._reflow()

    def set_progress(self, share: float) -> None:
        if self.working:
            self._bar.go(share, 180)

    def finish(self, message: str, kind: str = "success", duration: int = 0, report: bool = False) -> None:
        k, text = _kind(kind), _clean_message(message)
        self._say(text, k, _may_report(k, text, report))
        self._duration = self._duration_for(duration)
        self._reflow()
        self._bar.go(1.0, 260, self._run_down)

    def again(self, text: str) -> None:
        self._work(text)
        self._reflow()
        self._bar.go(0.0, 180)

    def color(self) -> QColor:
        a, b, m = QColor(COLORS[self._from]), QColor(COLORS[self._to]), self._mix
        return QColor.fromRgbF(*(x + (y - x) * m for x, y in zip(a.getRgbF()[:3], b.getRgbF()[:3])))

    def _color_to(self, key: str) -> None:
        self._tint.stop()
        self._from, self._to = self._to, key
        if self.isVisible() and self._from != key:
            self._mix = 0.0
            self._tint.setStartValue(0.0)
            self._tint.setEndValue(1.0)
            self._tint.start()
        else:
            self._mix = 1.0
            self.update()

    def _mixed(self, value) -> None:
        self._mix = float(value)
        self.update()
        self._bar.update()

    def paintEvent(self, _event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(self.color(), 1))
            p.setBrush(QColor(COLORS["frame_bg"]))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 10, 10)

    def _fit(self) -> None:
        right = self.WIDTH - 8 - self._close.width()
        self._close.move(right, self._TOP - 1)
        self._sign.move(self._SIDE, self._TOP)
        left = self._SIDE + self._SIGN + 12
        if self.count > 1:
            self._count_lbl.setText(f"\u00d7{self.count}")
            self._count_lbl.ensurePolished()
            wide = self._count_lbl.sizeHint().width()
            right -= wide + 4
            self._count_lbl.setGeometry(right, self._TOP, wide, self._SIGN)
        width = right - 6 - left
        y = self._put_words(width)
        if y > self._MAX_TEXT:
            y = self._put_words(width - 14)
        shown: QWidget = self._body
        if y > self._MAX_TEXT or self._scroll is not None:
            if self._scroll is None:
                self._scroll = QScrollArea(self)
                self._scroll.setWidget(self._body)
                self._scroll.setFrameShape(QFrame.NoFrame)
                self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
                self._scroll.setStyleSheet("QScrollArea { background:transparent; border:none; }"
                                           "QScrollArea > QWidget > QWidget { background:transparent; }")
            self._scroll.show()
            self._scroll.resize(width, min(y, self._MAX_TEXT))
            shown = self._scroll
        one_line = QFontMetrics(self._title.font()).height()
        above = max(0, (self._SIGN - one_line) // 2)
        shown.move(left, self._TOP + above)
        y = self._TOP + max(self._SIGN, above + shown.height())
        if not self._link.isHidden():
            self._link.ensurePolished()
            self._link.setGeometry(left, y + 5, self._link.sizeHint().width(), 20)
            y += 25
        self.full_height = y + 9 + _ToastBar.HEIGHT + self._TOP

    def _put_words(self, width: int) -> int:
        title, detail = _first_sentence(self.text)
        y = 0
        for lbl, text in ((self._title, title), (self._detail, detail)):
            lbl.ensurePolished()
            lbl.setText(self._make_wrappable(text, QFontMetrics(lbl.font()), width))
            lbl.setVisible(bool(text))
            if text:
                y += 3 if y else 0
                lbl.setGeometry(0, y, width, lbl.heightForWidth(width))
                y += lbl.height()
        self._body.resize(width, y)
        return y

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._bar.setGeometry(self._SIDE, self.height() - self._TOP - _ToastBar.HEIGHT, self.width() - 2 * self._SIDE, _ToastBar.HEIGHT)

    @staticmethod
    def _make_wrappable(text: str, metrics=None, width: int = 0) -> str:
        def _soften(m):
            word = m.group(0)
            if metrics is not None and width and metrics.horizontalAdvance(word) <= width:
                return word
            parts = re.sub(r"([\\/_.:,-])", "\\1\u200b", word).split("\u200b")
            if metrics is not None and width:
                parts = ["\u200b".join(x) if metrics.horizontalAdvance(x) > width else x for x in parts]
            return "\u200b".join(parts)
        return re.sub(r"\S{24,}", _soften, text)

    def _duration_for(self, requested: int) -> int:
        return int(min(_MAX_MS, max(_MIN_MS[self.kind], int(requested or 0), _reading_ms(self.text))))

    def _run_down(self, at_least: int = 0) -> None:
        if not (self._hover or self.working or self.closing):
            self._bar.go(0.0, max(at_least, round(self._duration * self._bar.share)), self.dismiss, QEasingCurve.Linear)

    def bump(self, duration: int = 0):
        self.count += 1
        self._count_lbl.show()
        self._fit()
        self._reflow()
        self._duration = max(self._duration, self._duration_for(duration))
        self._bar.go(1.0, 200, self._run_down)
        self.raise_()

    def enterEvent(self, event):
        self._hover = True
        if not (self.working or self.closing):
            self._bar.stop()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self._run_down(2500)
        super().leaveEvent(event)

    def _reflow(self) -> None:
        stack = getattr(self.parent(), "_toast_stack", None)
        if stack is not None:
            stack.reflow(animate=True)

    def slide_to(self, place: QRect, animate: bool):
        if self._slide is not None:
            self._slide.stop()
            self._slide = None
        if not (animate and self.isVisible()) or self.geometry() == place:
            self.setGeometry(place)
            return
        self._slide = QPropertyAnimation(self, b"geometry", self)
        self._slide.setDuration(180)
        self._slide.setStartValue(self.geometry())
        self._slide.setEndValue(place)
        self._slide.setEasingCurve(QEasingCurve.OutCubic)
        self._slide.start()

    def _fade(self, to: float, ms: int, then: Optional[Callable] = None) -> None:
        if self._fading is not None:
            self._fading.stop()
        effect = self.graphicsEffect()
        if effect is None:
            effect = QGraphicsOpacityEffect(self)
            effect.setOpacity(1.0 - to)
            self.setGraphicsEffect(effect)
        self._fading = QPropertyAnimation(effect, b"opacity", self)
        self._fading.setDuration(ms)
        self._fading.setStartValue(effect.opacity())
        self._fading.setEndValue(to)
        self._fading.setEasingCurve(QEasingCurve.OutCubic)
        self._fading.finished.connect(then or (lambda: self.setGraphicsEffect(None)))
        self._fading.start()

    def _report(self):
        from gui.components.report_dialog import open_report
        window = self.window()
        self.hide()
        self.dismiss(force=True)
        open_report(window)

    def dismiss(self, force: bool = False):
        if self.closing or (self._hover and not force):
            return
        self.closing = True
        self.working = False
        self._bar.stop()
        focus = self.window().focusWidget()
        if focus is not None and self.isAncestorOf(focus):
            focus.clearFocus()
        self._fade(0.0, 220, self._gone)

    def _gone(self) -> None:
        stack = getattr(self.parent(), "_toast_stack", None)
        if stack is not None:
            stack.remove(self)
        self.deleteLater()


def _t(key: str, default: str) -> str:
    from core.localization import t
    return t(key, default=default)


def _report_text() -> str:
    return _t("problem_report.title", "Report a problem")


def _may_report(kind: str, text: str, report: bool) -> bool:
    if kind == "error" and not report:
        from core.user_errors import is_unexplained
        report = is_unexplained(text)
    print(f"[NOTICE] {kind}: {text}")
    return report


def _host(parent: QWidget) -> QWidget:
    central = getattr(parent, "centralWidget", None)
    return (central() or parent) if callable(central) else parent


def notify(parent: QWidget, message: str, kind: str = "info", duration: int = 0, report: bool = False) -> "Toast":
    host = _host(parent)
    k, text = _kind(kind), _clean_message(message)
    report = _may_report(k, text, report)
    existing = _ToastStack.of(host).find(k, text)
    if existing is not None:
        existing.bump(duration)
        return existing
    return Toast(host, text, kind=k, duration=duration, report=report)


def notify_progress(parent: QWidget, message: str) -> "Toast":
    host = _host(parent)
    card = _ToastStack.of(host).of_work()
    if card is not None:
        card.again(message)
        return card
    return Toast(host, message, working=True)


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
