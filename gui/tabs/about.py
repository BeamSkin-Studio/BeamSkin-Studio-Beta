from __future__ import annotations
import json
import os
import threading
import webbrowser
from typing import Optional

from PySide6.QtCore    import Qt, QSize
from PySide6.QtGui     import QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QGridLayout, QScrollArea, QSizePolicy,
)

from gui.theme   import COLORS, font
from gui.state   import state
from gui.widgets import notify
from core import github
from core.user_errors import describe

try:
    from core.localization import t
except ImportError as _exc:
    print(f"[DEBUG] about: import failed ({_exc}), using fallback")
    def t(key, **kw):
        return key

try:
    from core.settings import get_bundle_path
except ImportError as _exc:
    print(f"[DEBUG] about: import failed ({_exc}), using fallback")
    def get_bundle_path():
        return os.getcwd()


_LOCALES_DIR = os.path.join(get_bundle_path(), "core", "localization", "languages")


_DISCORD = "https://discord.gg/mbr3YxZzrr"

_BUILT_WITH = (
    ("Qt for Python (PySide6)", "LGPL-3.0", "https://doc.qt.io/qtforpython-6/"),
    ("NumPy", "BSD-3-Clause", "https://numpy.org"),
    ("Pillow", "MIT-CMU", "https://python-pillow.github.io"),
    ("imageio", "BSD-2-Clause", "https://github.com/imageio/imageio"),
    ("wgpu-py", "BSD-2-Clause", "https://github.com/pygfx/wgpu-py"),
    ("msgpack", "Apache-2.0", "https://github.com/msgpack/msgpack-python"),
    ("python-zstandard", "BSD-3-Clause", "https://github.com/indygreg/python-zstandard"),
    ("Requests", "Apache-2.0", "https://requests.readthedocs.io"),
    ("deep-translator", "MIT", "https://github.com/nidhaloff/deep-translator"),
    ("pywin32", "PSF", "https://github.com/mhammond/pywin32"),
)


def _translators() -> list:
    found = {}
    try:
        files = sorted(fn for fn in os.listdir(_LOCALES_DIR) if fn.lower().endswith(".json"))
    except OSError as _exc:
        print(f"[WARNING] _translators: {type(_exc).__name__}: {_exc}")
        files = []
    for fn in files:
        try:
            with open(os.path.join(_LOCALES_DIR, fn), "r", encoding="utf-8") as f:
                meta = json.load(f).get("_meta", {})
        except Exception as _exc:
            print(f"[WARNING] _translators: {fn}: {type(_exc).__name__}: {_exc}")
            continue
        language = meta.get("native_name") or meta.get("name") or fn[:-5]
        for who in meta.get("contributors", []):
            found.setdefault(str(who).strip(), []).append(language)
    rows = [(who, languages, who.lower().startswith("ai-")) for who, languages in found.items()]
    return sorted(rows, key=lambda row: (row[2], row[0].lower()))


def _text(widget: QLabel, color: str, size: int, bold: bool = False) -> QLabel:
    widget.setStyleSheet(f"color:{COLORS[color]};background:transparent;border:none;"
                         f"font-size:{size}px;font-weight:{'bold' if bold else 'normal'};")
    return widget


_CONTENT_MAX_WIDTH = 760


def _scrollbar_qss() -> str:
    return f"""
        QScrollBar:vertical {{
            background:transparent; width:10px; margin:2px;
        }}
        QScrollBar::handle:vertical {{
            background:{COLORS['card_hover']}; border-radius:4px; min-height:30px;
        }}
        QScrollBar::handle:vertical:hover {{ background:{COLORS['accent']}; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background:transparent; }}
    """


class AboutTab(QWidget):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setStyleSheet(f"background:{COLORS['app_bg']};")

        self._payment_overlay: Optional[QWidget] = None
        self._setup_ui()

    def _card(self, name: str) -> QFrame:
        card = QFrame()
        card.setObjectName(name)
        card.setStyleSheet(f"""
            QFrame#{name} {{
                background:{COLORS['card_bg']};
                border:1px solid {COLORS['border']};
                border-radius:10px;
            }}
        """)
        return card

    def _section_header(self, text: str):
        header = QFrame()
        header.setFixedHeight(30)
        header.setStyleSheet("background:transparent;border:none;")
        row = QHBoxLayout(header)
        row.setContentsMargins(6, 0, 10, 0)
        row.setSpacing(6)

        marker = QFrame()
        marker.setFixedSize(3, 16)
        marker.setStyleSheet(
            f"background:{COLORS['accent']};border:none;border-radius:1px;"
        )
        row.addWidget(marker)

        label = _text(QLabel(text.rstrip(":： ")), "text", 15, True)
        row.addWidget(label)
        row.addStretch()
        return header, label

    def _row_frame(self, height: int = 48) -> QFrame:
        row = QFrame()
        row.setMinimumHeight(height)
        row.setStyleSheet(f"""
            QFrame {{
                background:{COLORS['frame_bg']};
                border:1px solid {COLORS['border']};
                border-radius:8px;
            }}
        """)
        return row

    def _chip(self, text: str) -> QLabel:
        chip = QLabel(text)
        chip.setStyleSheet(f"""
            QLabel {{
                background:{COLORS['card_hover']};
                color:{COLORS['text_secondary']};
                border:none;
                border-radius:9px;
                padding:3px 10px;
                font-size:12px;
            }}
        """)
        return chip

    def _link(self, text: str, run, tip: str = "") -> QPushButton:
        button = QPushButton(text)
        button.setMinimumHeight(34)
        button.setCursor(Qt.PointingHandCursor)
        button.setToolTip(tip)
        button.setStyleSheet(f"""
            QPushButton {{
                background:transparent; color:{COLORS['text']};
                border:1px solid {COLORS['border']}; border-radius:8px; padding:4px 14px; font-weight:bold;
            }}
            QPushButton:hover {{ background:{COLORS['card_hover']}; border-color:{COLORS['accent']}; }}
        """)
        button.clicked.connect(lambda _c=False: run())
        return button

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet(
            f"QScrollArea {{ background:{COLORS['app_bg']};border:none; }}"
            + _scrollbar_qss()
        )
        outer.addWidget(scroll)

        self._scroll = scroll
        self._fill()

    def _fill(self) -> None:
        page = QWidget()
        page.setStyleSheet(f"background:{COLORS['app_bg']};")
        self._scroll.setWidget(page)

        page_row = QHBoxLayout(page)
        page_row.setContentsMargins(14, 14, 14, 14)
        page_row.setSpacing(0)
        page_row.addStretch(1)

        column = QWidget()
        column.setMaximumWidth(_CONTENT_MAX_WIDTH)
        column.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        column.setStyleSheet("background:transparent;")
        page_row.addWidget(column, 100)
        page_row.addStretch(1)

        col = QVBoxLayout(column)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(12)
        for build in (self._build_hero, self._build_support, self._build_credits, self._build_built_with):
            col.addWidget(build())
        col.addWidget(self._small_print())
        col.addStretch(1)

    def _build_hero(self) -> QFrame:
        card = self._card("aboutHero")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 20, 20, 16)
        lay.setSpacing(10)

        logo_px = self._load_logo_pixmap()
        logo = QLabel()
        if logo_px:
            logo.setPixmap(logo_px)
            logo.setStyleSheet("background:transparent;border:none;")
        else:
            _text(logo, "text", 34, True).setText("BeamSkin Studio")
        lay.addWidget(logo, alignment=Qt.AlignHCenter)

        version = getattr(state, "current_version", "")
        chip = self._chip(t("about.version", version=version, default=f"Version {version}"))
        chip.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(chip, alignment=Qt.AlignHCenter)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        for button in (
                self._link(t("about.whats_new", default="What’s new"), self._open_changelog),
                self._link(t("about.website", default="Website"), self._open_website),
                self._link("GitHub", self._open_github),
                self._link(t("problem_report.title", default="Report a problem"), self._report)):
            row.addWidget(button)
        row.addStretch(1)
        lay.addSpacing(4)
        lay.addLayout(row)
        return card

    def _open_changelog(self) -> None:
        try:
            from gui.components.changelog_dialog import show_changelog_browser
            show_changelog_browser(self.window())
        except Exception as e:
            print(f"[WARNING] _open_changelog: {type(e).__name__}: {e}")
            notify(self, t("settings.changelog_failed", default="The changelog couldn’t be opened.") + " " + describe(e), kind="error")

    def _open_website(self) -> None:
        def look():
            import requests
            webbrowser.open(github.find_site(requests.head))
        threading.Thread(target=look, daemon=True).start()

    def _open_github(self) -> None:
        from core.updater import get_github_repo
        webbrowser.open(get_github_repo())

    def _report(self) -> None:
        from gui.components.report_dialog import open_report
        open_report(self)

    def _build_credits(self) -> QFrame:
        card = self._card("aboutCredits")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)
        lay.addWidget(self._section_header(t("about.credits", default="Created by"))[0])

        row = self._row_frame(48)
        inner = QHBoxLayout(row)
        inner.setContentsMargins(14, 6, 8, 6)
        inner.setSpacing(10)
        inner.addWidget(_text(QLabel("Burzt_YT"), "text", 14, True))
        inner.addWidget(_text(QLabel(t("about.developer", default="Developer").rstrip(":： ")), "text_secondary", 12))
        inner.addStretch(1)
        page = "https://linktr.ee/burzt_yt"
        inner.addWidget(self._link(t("about.links", default="Links"), lambda: webbrowser.open(page), page))
        lay.addWidget(row)

        lay.addWidget(self._section_header(t("about.translators", default="Translators"))[0])
        for who, languages, machine in _translators():
            row = self._row_frame(42)
            inner = QHBoxLayout(row)
            inner.setContentsMargins(14, 6, 10, 6)
            inner.setSpacing(6)
            words = QVBoxLayout()
            words.setSpacing(2)
            words.addWidget(_text(QLabel(t("about.machine", default="Translated by AI") if machine else who), "text", 14, True))
            if machine:
                hint = _text(QLabel(t("about.machine_hint", default="Does something sound wrong? Tell us on Discord.")),
                             "text_secondary", 12)
                hint.setWordWrap(True)
                words.addWidget(hint)
            inner.addLayout(words, 1)
            for language in languages:
                inner.addWidget(self._chip(language), 0, Qt.AlignVCenter)
            lay.addWidget(row)
        return card

    def _build_built_with(self) -> QFrame:
        card = self._card("aboutBuiltWith")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)
        lay.addWidget(self._section_header(t("about.built_with", default="Built with open-source software"))[0])
        grid = QGridLayout()
        grid.setSpacing(6)
        for i, (name, licence, page) in enumerate(_BUILT_WITH):
            button = QPushButton()
            button.setMinimumHeight(40)
            button.setCursor(Qt.PointingHandCursor)
            button.setToolTip(page)
            button.setAccessibleName(f"{name}, {licence}")
            button.setStyleSheet(f"""
                QPushButton {{ background:{COLORS['frame_bg']}; border:1px solid {COLORS['border']}; border-radius:8px; }}
                QPushButton:hover {{ border-color:{COLORS['accent']}; }}
            """)
            row = QHBoxLayout(button)
            row.setContentsMargins(12, 4, 12, 4)
            for label in (_text(QLabel(name), "text", 13, True), _text(QLabel(licence), "text_secondary", 12)):
                label.setAttribute(Qt.WA_TransparentForMouseEvents)
                row.addWidget(label)
            row.insertStretch(1, 1)
            button.clicked.connect(lambda _c=False, url=page: webbrowser.open(url))
            grid.addWidget(button, i // 2, i % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        return card

    def _small_print(self) -> QLabel:
        text = _text(QLabel(
            t("about.licence", default="BeamSkin Studio is free software under the GNU AGPL-3.0 license.") + "\n" +
            t("about.trademarks", default="It is not affiliated with BeamNG, Adobe, GIMP or Paint.NET. "
                                         "The names belong to their owners.")), "text_secondary", 12)
        text.setWordWrap(True)
        text.setAlignment(Qt.AlignCenter)
        text.setContentsMargins(20, 4, 20, 12)
        return text

    def _build_support(self) -> QFrame:
        card = self._card("aboutSupport")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(8, 8, 8, 10)
        lay.setSpacing(8)

        lay.addWidget(self._section_header(t("about.support", default="Support and community"))[0])

        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(4, 0, 4, 0)
        btn_row.setSpacing(10)

        donate = QPushButton(t("about.donate", default="Donate"))
        donate.setMinimumHeight(46)
        donate.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        donate.setCursor(Qt.PointingHandCursor)
        donate.setFocusPolicy(Qt.NoFocus)
        donate.setStyleSheet("""
            QPushButton {
                background:#0070BA;
                color:white;
                border-radius:8px;
                border:none;
                padding:6px 16px;
                font-size:14px;
                font-weight:bold;
            }
            QPushButton:hover { background:#005EA6; }
        """)
        donate.clicked.connect(self._show_payment_options)
        btn_row.addWidget(donate)

        discord = QPushButton(
            "  " + t("about.discord", default="Join our Discord")
        )
        discord.setMinimumHeight(46)
        discord.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        discord.setCursor(Qt.PointingHandCursor)
        discord.setFocusPolicy(Qt.NoFocus)
        icon_px = self._load_discord_icon()
        if not icon_px.isNull():
            discord.setIcon(QIcon(icon_px))
            discord.setIconSize(QSize(22, 22))
        discord.setStyleSheet("""
            QPushButton {
                background:#5865F2;
                color:white;
                border-radius:8px;
                border:none;
                padding:6px 16px;
                font-size:14px;
                font-weight:bold;
            }
            QPushButton:hover { background:#4752C4; }
        """)
        discord.clicked.connect(self._open_discord)
        btn_row.addWidget(discord)

        lay.addLayout(btn_row)
        return card


    def _load_logo_pixmap(self) -> Optional[QPixmap]:
        from gui.icon_helper import logo_path
        path = logo_path(white=state.theme_mode == "dark")
        if os.path.exists(path):
            return QPixmap(path).scaled(360, 180, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        return None


    def _show_payment_options(self):
        print("[DEBUG] _show_payment_options: showing donation overlay")
        if self._payment_overlay is not None:
            return

        overlay = QWidget(self)
        overlay.setStyleSheet("background:rgba(13,15,20,0.85);")
        overlay.setAttribute(Qt.WA_StyledBackground, True)
        overlay.setGeometry(self.rect())
        overlay.raise_()
        overlay.show()
        self._payment_overlay = overlay

        dialog = QFrame(overlay)
        dialog.setObjectName("paymentDialog")
        dialog.setFixedWidth(320)
        dialog.setStyleSheet(f"""
            QFrame#paymentDialog {{
                background:{COLORS['card_bg']};
                border:1px solid {COLORS['border']};
                border-radius:10px;
            }}
        """)
        d_col = QVBoxLayout(dialog)
        d_col.setContentsMargins(16, 14, 16, 16)
        d_col.setSpacing(8)

        hdr, _ = self._section_header(
            t("about.select_payment_method", default="Choose a payment method")
        )
        d_col.addWidget(hdr)

        def _pay_btn(text, bg, hover_bg, callback, fg="white"):
            b = QPushButton(text)
            b.setFont(font(13, "bold"))
            b.setMinimumHeight(44)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            b.setStyleSheet(f"""
                QPushButton {{ background:{bg};color:{fg};border-radius:8px;border:none; }}
                QPushButton:hover {{ background:{hover_bg}; }}
            """)
            b.clicked.connect(callback)
            d_col.addWidget(b)

        _pay_btn("💳  PayPal", "#0070BA", "#005EA6", self._open_paypal)
        _pay_btn("💚  Swish",  "#7BDC3D", "#6BC935", self._open_swish, fg="#10230a")

        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background:{COLORS['border']};border:none;")
        d_col.addSpacing(4)
        d_col.addWidget(sep)
        d_col.addSpacing(2)

        monthly_lbl = QLabel(t("about.monthly", default="Monthly support").rstrip(":"))
        monthly_lbl.setFont(font(11))
        monthly_lbl.setStyleSheet(
            f"color:{COLORS['text_secondary']};background:transparent;border:none;padding-left:4px;"
        )
        d_col.addWidget(monthly_lbl)

        _pay_btn("🎨  Patreon", "#F96854", "#E05A48", self._open_patreon)

        cancel_btn = QPushButton(t("about.cancel", default="Cancel"))
        cancel_btn.setFont(font(13))
        cancel_btn.setMinimumHeight(40)
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.setFocusPolicy(Qt.NoFocus)
        cancel_btn.setStyleSheet(f"""
            QPushButton {{
                background:{COLORS['card_hover']};color:{COLORS['text']};
                border-radius:8px;border:none;
            }}
            QPushButton:hover {{ background:{COLORS['frame_bg']}; }}
        """)
        cancel_btn.clicked.connect(self._close_payment_options)
        d_col.addSpacing(4)
        d_col.addWidget(cancel_btn)

        dialog.show()
        dialog.adjustSize()
        dialog.move(
            (overlay.width()  - dialog.width())  // 2,
            (overlay.height() - dialog.height()) // 2,
        )

        def _maybe_close(event):
            if not dialog.geometry().contains(event.pos()):
                self._close_payment_options()
        overlay.mousePressEvent = _maybe_close
        QShortcut(QKeySequence(Qt.Key_Escape), overlay, activated=self._close_payment_options)

    def _close_payment_options(self):
        print("[DEBUG] _close_payment_options: closing donation overlay")
        if self._payment_overlay:
            self._payment_overlay.deleteLater()
            self._payment_overlay = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._payment_overlay:
            self._payment_overlay.setGeometry(self.rect())
            dlg = self._payment_overlay.findChild(QFrame, "paymentDialog")
            if dlg is not None:
                dlg.move(
                    (self._payment_overlay.width()  - dlg.width())  // 2,
                    (self._payment_overlay.height() - dlg.height()) // 2,
                )

    def _load_discord_icon(self) -> QPixmap:
        path = os.path.join(get_bundle_path(), "gui", "Icons", "discord_logo_white.png")
        if os.path.exists(path):
            return QPixmap(path).scaled(24, 24, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        return QPixmap()

    def _open_discord(self):
        webbrowser.open(_DISCORD)

    def _open_paypal(self):
        webbrowser.open("https://www.paypal.com/paypalme/thedriveryt")
        self._close_payment_options()

    def _open_swish(self):
        webbrowser.open("https://imgur.com/a/lI2y6tj")
        self._close_payment_options()

    def _open_patreon(self):
        webbrowser.open("https://www.patreon.com/BURZT_YT")
        self._close_payment_options()


    def refresh_ui(self):
        self._close_payment_options()
        at = self._scroll.verticalScrollBar().value()
        self._fill()
        self._scroll.verticalScrollBar().setValue(at)
