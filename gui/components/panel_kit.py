from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFontMetrics, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from gui.theme import COLORS, font


class WrapLabel(QLabel):

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self.setWordWrap(True)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setText(text)

    def setText(self, text: str):
        super().setText(
            text.replace("/", "/\u200b").replace("\\", "\\\u200b").replace("_", "_\u200b")
        )

    def setHtml(self, html: str):
        QLabel.setText(self, html)

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())


class StatusLabel(QLabel):

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = ""
        self._tip = ""
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setText(text)

    def setText(self, text: str):
        self._full = text or ""
        self._refresh()

    def text(self) -> str:
        return self._full

    def setToolTip(self, tip: str):
        self._tip = tip or ""
        super().setToolTip("\n".join(t for t in (self._full, self._tip) if t))

    def _refresh(self):
        first = self._full.split("\n", 1)[0]
        metrics = QFontMetrics(self.font())
        super().setText(metrics.elidedText(first, Qt.ElideRight, max(20, self.width() - 4)))
        super().setToolTip("\n".join(t for t in (self._full, self._tip) if t))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh()

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())


class ViewNote(QWidget):
    WAIT, HOLD, FADE = 300, 1000, 200
    MARGIN, HEIGHT, RING = 12, 26, 11

    def __init__(self, parent: QWidget, cover: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setFont(font(10))
        self._cover = cover
        self.loading = False
        self._busy_text = ""
        self._text, self._ring = "", False
        self._angle, self._strength = 0, 0.0
        self._wait, self._hold, self._spin = QTimer(self), QTimer(self), QTimer(self)
        self._wait.setSingleShot(True)
        self._wait.timeout.connect(self._appear)
        self._hold.setSingleShot(True)
        self._hold.timeout.connect(lambda: self._fade_to(0.0))
        self._spin.setInterval(33)
        self._spin.timeout.connect(self._turn)
        self._fade = QVariantAnimation(self)
        self._fade.valueChanged.connect(self._set_strength)
        self._fade.finished.connect(self._faded)
        self.hide()

    def busy(self, text: str):
        self.loading, self._busy_text = True, text
        self._hold.stop()
        if self._ring and not self.isHidden():
            self._draw(text, True)
        elif not self._wait.isActive():
            self._wait.start(self.WAIT)

    def done(self, text: str, always: bool = False):
        seen = self._ring and not self.isHidden()
        self._stop()
        if (seen or always) and self.parentWidget().isVisible() and self._cover.isHidden():
            self._draw(text, False)
            self._hold.start(self.HOLD)
        else:
            self._fade_to(0.0)

    def clear(self):
        self._stop()
        self._fade_to(0.0)

    def place(self):
        self.move(self.MARGIN, max(0, self.parentWidget().height() - self.HEIGHT - self.MARGIN))

    def _stop(self):
        self.loading = False
        for timer in (self._wait, self._hold, self._spin):
            timer.stop()

    def _appear(self):
        if not self.loading:
            return
        if self._cover.isHidden() and self.parentWidget().isVisible():
            self._draw(self._busy_text, True)
        else:
            self._wait.start(self.WAIT)

    def _draw(self, text: str, ring: bool):
        self._text, self._ring = text, ring
        if ring:
            self._spin.start()
        self.resize(QFontMetrics(self.font()).horizontalAdvance(text) + self.RING + 32, self.HEIGHT)
        self.place()
        self.show()
        self.raise_()
        self._cover.raise_()
        self._fade_to(1.0)
        self.update()

    def _fade_to(self, strength: float):
        self._fade.stop()
        if not self.isVisible():
            self._set_strength(strength)
            self._faded()
            return
        self._fade.setStartValue(self._strength)
        self._fade.setEndValue(strength)
        self._fade.setDuration(self.FADE)
        self._fade.start()

    def _set_strength(self, value):
        self._strength = float(value)
        self.update()

    def _faded(self):
        if self._strength <= 0.0:
            self._ring = False
            self._spin.stop()
            self.hide()

    def _turn(self):
        self._angle = (self._angle + 12) % 360
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setOpacity(self._strength)
        back = QColor(COLORS["card_bg"])
        back.setAlpha(225)
        painter.setPen(QPen(QColor(COLORS["border"]), 1))
        painter.setBrush(back)
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.HEIGHT / 2, self.HEIGHT / 2)
        painter.setBrush(Qt.NoBrush)
        ring = QRectF(10, (self.HEIGHT - self.RING) / 2, self.RING, self.RING)
        if self._ring:
            painter.setPen(QPen(QColor(COLORS["text_muted"]), 2))
            painter.drawEllipse(ring)
            painter.setPen(QPen(QColor(COLORS["accent"]), 2, Qt.SolidLine, Qt.RoundCap))
            painter.drawArc(ring, -self._angle * 16, 100 * 16)
        else:
            painter.setPen(QPen(QColor(COLORS["success"]), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPolyline([ring.topLeft() + QPointF(x, y) * self.RING / 12
                                  for x, y in ((1.5, 6.5), (4.7, 9.7), (10.5, 2.8))])
        painter.setPen(QColor(COLORS["text"]))
        painter.drawText(self.rect().adjusted(self.RING + 18, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, self._text)


def car_display_name(carid: str) -> str:
    try:
        from gui.state import state
        names = {**(getattr(state, "vehicle_ids", None) or {}), **(getattr(state, "added_vehicles", None) or {})}
        name = names.get(carid)
        return f"{name}  ·  {carid}" if isinstance(name, str) and name and name != carid else carid
    except Exception:
        return carid


class CardFrame(QFrame):
    header_row: QHBoxLayout
    body: QVBoxLayout


def card(title: str):
    card = CardFrame()
    card.setObjectName("mpv_card")
    card.setAttribute(Qt.WA_StyledBackground, True)
    lay = QVBoxLayout(card)
    lay.setContentsMargins(12, 10, 12, 12)
    lay.setSpacing(8)
    head = QHBoxLayout()
    head.setContentsMargins(0, 0, 0, 0)
    head.setSpacing(6)
    marker = QFrame()
    marker.setObjectName("mpv_marker")
    marker.setFixedSize(3, 14)
    head.addWidget(marker)
    label = QLabel(title.upper())
    label.setProperty("heading", True)
    label.setFont(font(10, "bold"))
    head.addWidget(label)
    head.addStretch(1)
    lay.addLayout(head)
    body = QVBoxLayout()
    body.setContentsMargins(0, 0, 0, 0)
    body.setSpacing(8)
    lay.addLayout(body, 1)
    card.header_row = head
    card.body = body
    return card, body, label


def segmented(labels, height: int = 32, small: bool = False):
    track = QFrame()
    track.setObjectName("mpv_seg_track")
    track.setAttribute(Qt.WA_StyledBackground, True)
    row = QHBoxLayout(track)
    row.setContentsMargins(2, 2, 2, 2)
    row.setSpacing(2)
    group = QButtonGroup(track)
    group.setExclusive(True)
    buttons = []
    for i, text in enumerate(labels):
        b = QPushButton(text)
        b.setCheckable(True)
        b.setProperty("seg", True)
        if small:
            b.setProperty("segsmall", True)
        b.setCursor(Qt.PointingHandCursor)
        b.setMinimumHeight(height - 4)
        b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        b.setMinimumWidth(0)
        group.addButton(b, i)
        row.addWidget(b, 1)
        buttons.append(b)
    return track, group, buttons


def rounded(image: QImage, size: QSize, radius: float, ratio: float) -> QPixmap:
    w, h = int(size.width() * ratio), int(size.height() * ratio)
    out = QPixmap(w, h)
    out.fill(Qt.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    path = QPainterPath()
    path.addRoundedRect(0, 0, w, h, radius * ratio, radius * ratio)
    painter.setClipPath(path)
    painter.drawImage(out.rect(), image)
    painter.end()
    out.setDevicePixelRatio(ratio)
    return out


class ConfigRow(QFrame):

    THUMB = QSize(80, 45)

    def __init__(self, entry, image: QImage | None, parent=None):
        super().__init__(parent)
        self.entry = entry
        self.setObjectName("mpv_config_row")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.setCursor(Qt.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 5, 8, 5)
        lay.setSpacing(10)
        self.thumb = QLabel()
        self.thumb.setObjectName("mpv_thumb")
        self.thumb.setFixedSize(self.THUMB)
        self.thumb.setAlignment(Qt.AlignCenter)
        self.thumb.setText("🚗")
        self.set_image(image)
        lay.addWidget(self.thumb)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.setContentsMargins(0, 0, 0, 0)
        self.name = StatusLabel(entry.name)
        self.name.setFont(font(10, "bold"))
        text.addWidget(self.name)
        sub = QHBoxLayout()
        sub.setSpacing(5)
        sub.setContentsMargins(0, 0, 0, 0)
        if entry.is_default:
            sub.addWidget(self._pill("DEFAULT", "default"))
        origin_text = {"vanilla": "VANILLA", "mod": "MOD", "custom": "CUSTOM"}.get(entry.origin, "")
        if origin_text:
            sub.addWidget(self._pill(origin_text, entry.origin))
        detail = " · ".join(t for t in (entry.config_type,
                                         entry.source_label if entry.origin == "mod" else "") if t)
        self.detail = StatusLabel(detail)
        self.detail.setProperty("muted", True)
        sub.addWidget(self.detail, 1)
        text.addLayout(sub)
        lay.addLayout(text, 1)
        tip = [entry.name, f"{entry.stem}.pc"]
        if entry.origin == "mod":
            tip.append(f"From mod: {entry.source_label}")
        elif entry.origin == "custom":
            tip.append("Saved by you in the game")
        description = entry.info.get("Description") if isinstance(entry.info, dict) else ""
        if description:
            from core.model_preview.configs import translate
            tip.append(translate(description))
        self.setToolTip("\n".join(tip))

    def set_image(self, image: QImage | None):
        if image is not None and not image.isNull():
            ratio = self.devicePixelRatioF() or 1.0
            self.thumb.setPixmap(rounded(image, self.THUMB, 5, ratio))

    @staticmethod
    def _pill(text: str, kind: str) -> QLabel:
        pill = QLabel(text)
        pill.setObjectName("mpv_pill")
        pill.setProperty("kind", kind)
        pill.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        return pill

    def set_active(self, active: bool):
        value = "true" if active else "false"
        if (self.property("active") or "false") == value:
            return
        self.setProperty("active", value)
        self.style().unpolish(self)
        self.style().polish(self)


def panel_stylesheet(c: dict) -> str:
    return f"""
            QWidget#mpv_root, QWidget#mpv_side, QWidget#uvx_root, QWidget#uvx_side {{ background:{c['app_bg']}; }}
            QScrollArea {{ background:transparent; border:none; }}
            QScrollArea > QWidget > QWidget {{ background:transparent; }}
            QSplitter::handle {{ background:transparent; }}
            QFrame#mpv_view_card {{
                background:{c['frame_bg']}; border:1px solid {c['border']}; border-radius:12px;
            }}
            QWidget#mpv_view_host {{ background:{c['app_bg']}; }}
            QFrame#mpv_status_bar {{
                background:{c['card_bg']}; border:none; border-top:1px solid {c['border']};
                border-bottom-left-radius:12px; border-bottom-right-radius:12px;
            }}
            QFrame#mpv_card {{
                background:{c['card_bg']}; border:1px solid {c['border']}; border-radius:12px;
            }}
            QFrame#mpv_marker {{ background:{c['accent']}; border:none; border-radius:1px; }}
            QLabel {{ color:{c['text']}; background:transparent; border:none; }}
            QLabel[heading="true"] {{ color:{c['text']}; }}
            QLabel[muted="true"] {{ color:{c['text_secondary']}; font-size:11px; }}
            QPushButton {{
                background:{c['frame_bg']}; color:{c['text']};
                border:1px solid {c['border']}; border-radius:8px; padding:7px 10px;
                font-size:12px; font-weight:bold;
            }}
            QPushButton:hover {{ background:{c['card_hover']}; border-color:{c['accent']}; }}
            QPushButton:pressed {{ background:{c['card_bg']}; }}
            QPushButton:disabled {{ color:{c['text_muted']}; border-color:{c['border']}; background:{c['frame_bg']}; }}
            QPushButton#mpv_save {{
                background:{c['accent']}; color:{c['accent_text']}; border:1px solid {c['accent']};
            }}
            QPushButton#mpv_save:hover {{ background:{c['accent_hover']}; border-color:{c['accent_hover']}; }}
            QPushButton#mpv_save:disabled {{
                background:{c['frame_bg']}; color:{c['text_muted']}; border:1px solid {c['border']};
            }}
            QPushButton#mpv_danger_ghost:hover {{
                background:{c['error']}; color:#ffffff; border-color:{c['error']};
            }}
            QPushButton#mpv_icon_btn, QPushButton#mpv_link_btn {{
                background:transparent; border:none; padding:0 4px; color:{c['text_secondary']};
                font-size:12px;
            }}
            QPushButton#mpv_icon_btn {{ font-size:15px; }}
            QPushButton#mpv_icon_btn:hover, QPushButton#mpv_link_btn:hover {{
                color:{c['accent']}; background:transparent;
            }}
            QFrame#mpv_seg_track {{
                background:{c['frame_bg']}; border:1px solid {c['border']}; border-radius:9px;
            }}
            QPushButton[seg="true"] {{
                background:transparent; color:{c['text_secondary']};
                border:1px solid transparent; border-radius:8px; padding:4px 10px;
                font-weight:bold;
            }}
            QPushButton[seg="true"]:hover {{ color:{c['text']}; background:{c['card_hover']}; }}
            QPushButton[seg="true"]:checked {{
                background:{c['accent']}; color:{c['accent_text']}; border-color:{c['accent_hover']};
            }}
            QPushButton[segsmall="true"] {{ font-size:11px; padding:2px 6px; }}
            QComboBox, QLineEdit {{
                background:{c['frame_bg']}; color:{c['text']};
                border:1px solid {c['border']}; border-radius:8px; padding:6px 10px;
                font-size:12px;
                selection-background-color:{c['accent']}; selection-color:{c['accent_text']};
            }}
            QComboBox:focus, QLineEdit:focus {{ border-color:{c['border_focus']}; }}
            QComboBox::drop-down {{ border:none; width:20px; }}
            QComboBox QAbstractItemView {{
                background:{c['card_bg']}; color:{c['text']}; border:1px solid {c['border']};
                selection-background-color:{c['accent']}; selection-color:{c['accent_text']};
            }}
            QListWidget {{
                background:{c['frame_bg']}; color:{c['text']};
                border:1px solid {c['border']}; border-radius:8px; padding:3px;
            }}
            QListWidget#mpv_parts_list::item {{ padding:3px 2px; border-radius:4px; }}
            QListWidget#mpv_parts_list::item:hover {{ background:{c['card_hover']}; }}
            QListWidget#mpv_config_list {{ background:transparent; border:none; padding:0; }}
            QListWidget#mpv_config_list::item {{ background:transparent; border:none; }}
            QListWidget#mpv_config_list::item:selected {{ background:transparent; }}
            QFrame#mpv_config_row {{
                background:{c['frame_bg']}; border:1px solid {c['border']}; border-radius:8px;
            }}
            QFrame#mpv_config_row:hover {{ background:{c['card_hover']}; border-color:{c['text_muted']}; }}
            QFrame#mpv_config_row[active="true"] {{
                border:1px solid {c['accent']}; background:{c['card_hover']};
            }}
            QLabel#mpv_thumb {{ background:{c['card_bg']}; border-radius:5px; }}
            QLabel#mpv_pill {{
                border-radius:6px; padding:1px 6px; font-size:9px; font-weight:bold;
                color:{c['text']}; background:{c['border']};
            }}
            QLabel#mpv_pill[kind="default"] {{ background:{c['accent']}; color:{c['accent_text']}; }}
            QLabel#mpv_pill[kind="mod"] {{ background:#2d6cdf; color:#ffffff; }}
            QLabel#mpv_pill[kind="custom"] {{ background:{c['success']}; color:#0a0a0a; }}
            QFrame#mpv_field {{
                background:{c['frame_bg']}; border:1px solid {c['border']}; border-radius:8px;
            }}
            QFrame#mpv_field QLabel {{ font-size:12px; }}
            QFrame#mpv_field QPushButton[seg="true"] {{ border:1px solid {c['border']}; }}
            QFrame#mpv_field QPushButton[seg="true"]:checked {{ border-color:{c['accent_hover']}; }}
            QFrame#mpv_field QLabel#mpv_field_value {{ color:{c['text_secondary']}; }}
            QFrame#mpv_field QSlider {{ background:transparent; min-height:18px; }}
            QFrame#mpv_field QSlider::groove:horizontal {{
                height:4px; background:{c['border']}; border-radius:2px;
            }}
            QFrame#mpv_field QSlider::handle:horizontal {{
                width:14px; height:14px; margin:-5px 0; border-radius:7px;
                background:{c['accent']}; border:none;
            }}
            QFrame#mpv_field QSlider::handle:horizontal:hover {{ background:{c['accent_hover']}; }}
            QPushButton#mpv_icon_btn:disabled {{ color:{c['text_muted']}; }}
            QFrame#mpv_field QProgressBar {{
                background:{c['border']}; border:none; border-radius:3px;
            }}
            QFrame#mpv_field QProgressBar::chunk {{ background:{c['accent']}; border-radius:3px; }}
            QCheckBox {{ color:{c['text']}; background:transparent; spacing:8px; font-size:12px; }}
            QCheckBox::indicator, QListWidget::indicator {{
                width:14px; height:14px; border:2px solid {c['border']};
                border-radius:4px; background:{c['frame_bg']};
            }}
            QCheckBox::indicator:checked, QListWidget::indicator:checked {{
                background:{c['accent']}; border-color:{c['accent']};
            }}
       """
