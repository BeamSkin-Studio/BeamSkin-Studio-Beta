from __future__ import annotations
import importlib
import os
import threading
import traceback
from typing import Dict, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QPixmap
from PySide6.QtWidgets import QMainWindow, QWidget, QLabel, QVBoxLayout, QHBoxLayout, QApplication

from gui.theme import COLORS, APP_QSS, font
from gui.state   import state
from gui.icon_helper import logo_path, set_window_icon
from gui.widgets import Toast, FadeStack, notify
from core import github
from utils import session_log, start_watch

from gui.components.navigation import Topbar, Sidebar, online_page_there
from gui.components.preview    import HoverPreviewManager, create_preview_overlay

try:
    from core.localization import t, get_localization
except ImportError as _exc:
    print(f"[DEBUG] _pipe_tmp.py: import failed ({_exc}), using fallback")
    def t(key, **kw):
        return key
    def get_localization():
        return None


def _short_reason(exc: BaseException) -> str:
    tb = traceback.extract_tb(exc.__traceback__)
    where = f" ({os.path.basename(tb[-1].filename)}, line {tb[-1].lineno})" if tb else ""
    return f"{type(exc).__name__}: {exc}{where}"


class PageFailedTab(QWidget):

    def __init__(self, parent=None, error: str = "", **_):
        super().__init__(parent)
        self.setStyleSheet(f"background:{COLORS['app_bg']};")
        col = QVBoxLayout(self)
        col.setAlignment(Qt.AlignCenter)
        col.setSpacing(12)

        icon = QLabel("🚧")
        icon.setFont(font(52))
        icon.setAlignment(Qt.AlignCenter)
        icon.setStyleSheet("background:transparent;border:none;")
        col.addWidget(icon)

        title = QLabel(t("errors.page_failed", default="This page could not be opened"))
        title.setFont(font(20, "bold"))
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(f"color:{COLORS['text']};background:transparent;")
        col.addWidget(title)

        sub = QLabel(t("errors.page_failed_text", default="The rest of BeamSkin Studio still works. Restart it to try again."))
        sub.setFont(font(13))
        sub.setAlignment(Qt.AlignCenter)
        sub.setWordWrap(True)
        sub.setStyleSheet(f"color:{COLORS['text_secondary']};background:transparent;")
        col.addWidget(sub)

        if error:
            col.addSpacing(10)
            reason = QLabel(error)
            reason.setFont(font(11))
            reason.setAlignment(Qt.AlignCenter)
            reason.setWordWrap(True)
            reason.setTextInteractionFlags(Qt.TextSelectableByMouse)
            reason.setMaximumWidth(760)
            reason.setStyleSheet(
                f"color:{COLORS.get('error', '#ff4444')};background:transparent;"
            )
            col.addWidget(reason, alignment=Qt.AlignCenter)

    def refresh_ui(self):
        pass


class _Tabs(dict):

    def __init__(self, make, plans: dict):
        super().__init__()
        self._make  = make
        self._plans = dict(plans)
        self._old: set = set()

    def __contains__(self, name) -> bool:
        return super().__contains__(name) or name in self._plans

    def __missing__(self, name):
        tab = self._make(name, *self._plans.pop(name))
        if tab is None:
            raise KeyError(name)
        self[name] = tab
        return tab

    def __getitem__(self, name):
        tab = super().__getitem__(name)
        if name in self._old:
            self._old.discard(name)
            self._refresh(name, tab)
        return tab

    def get(self, name, default=None):
        try:
            return self[name]
        except KeyError:
            return default

    @staticmethod
    def _refresh(name, tab) -> None:
        try:
            tab.refresh_ui()
        except Exception as e:
            print(f"[ERROR] refresh_ui for {name}: {e}")

    def offer(self, name: str, plan: tuple) -> None:
        if name not in self:
            self._plans[name] = plan

    def mark_old(self, but=(), only: str = "") -> None:
        for name, tab in list(self.items()):
            if not hasattr(tab, "refresh_ui") or (only and name != only):
                continue
            if name in but:
                self._old.discard(name)
                self._refresh(name, tab)
            else:
                self._old.add(name)

    def prepare_one(self) -> bool:
        name = next(iter(self._old), None) or next(iter(self._plans), None)
        if name is None:
            return False
        self.get(name)
        return True


class BeamSkinStudioApp(QMainWindow):
    _error_nobody_caught = Signal()

    def __init__(self):
        super().__init__()
        QApplication.instance().setStyleSheet(APP_QSS)
        self._apply_language_early()

        self.setWindowTitle("BeamSkin Studio")
        set_window_icon(self)
        self.resize(1460, 1000)
        self.setMinimumSize(1300, 700)

        central = QWidget()
        self.setCentralWidget(central)
        self._root_layout = QVBoxLayout(central)
        self._root_layout.setContentsMargins(0, 0, 0, 0)
        self._root_layout.setSpacing(0)

        self.tabs: Dict[str, QWidget] = {}
        self.current_tab = "generator"

        self._setup_ui()
        self._post_init()


    def _setup_ui(self):
        logo_px = self._load_logo_pixmap()
        self.topbar = Topbar(self, logo_pixmap=logo_px)
        self.topbar.view_changed.connect(self.switch_view)
        self.topbar.generate_clicked.connect(self._generate_mod)
        self._root_layout.addWidget(self.topbar)

        content_row = QHBoxLayout()
        content_row.setContentsMargins(0, 0, 0, 0)
        content_row.setSpacing(0)

        self.sidebar = Sidebar(self)
        self.sidebar.add_vehicle_requested.connect(
            self._add_vehicle_from_sidebar
        )
        content_row.addWidget(self.sidebar)

        self._stack = FadeStack()
        self._stack.setStyleSheet(f"background:{COLORS['app_bg']};")
        content_row.addWidget(self._stack, 1)

        wrapper = QWidget()
        wrapper.setLayout(content_row)
        self._root_layout.addWidget(wrapper, 1)

        _central = self.centralWidget()
        self._preview_overlay = create_preview_overlay(_central)
        self.preview_manager  = HoverPreviewManager(_central, self._preview_overlay)

        self._build_tabs()

    def _build_tabs(self):
        quiet = {"notification_callback": self.show_notification}
        self.tabs = _Tabs(self._make_tab, {
            "generator":    ("gui.tabs.generator", "GeneratorTab",
                             {"preview_manager": self.preview_manager, **quiet}),
            "howto":        ("gui.tabs.howto", "HowToTab", {}),
            "carlist":      ("gui.tabs.car_list", "CarListTab", {}),
            "uv_exporter":  ("gui.tabs.uv_exporter", "UVExporterTab", {}),
            "add_vehicles": ("gui.tabs.add_vehicles_tab", "AddVehiclesTab",
                             {"refresh_vehicle_list_callback": self._refresh_vehicle_list, **quiet}),
            "settings":     ("gui.tabs.settings_tab", "SettingsTab", dict(quiet)),
            "about":        ("gui.tabs.about", "AboutTab", {}),
        })
        if online_page_there():
            self.tabs.offer("online_tab", ("gui.online.page", "OnlinePage", {}))
        if state.testing_mode:
            self.show_testing_page(True)

        gen = self.tabs.get("generator")
        if gen and hasattr(gen, "add_car_to_project"):
            self.sidebar.populate_vehicles(self._add_vehicle_from_sidebar)
        self.switch_view("generator")

        if gen and hasattr(gen, "set_sidebar_references"):
            gen.set_sidebar_references(
                self.sidebar._mod_entry,
                self.sidebar._author_entry,
            )

        self._quiet_timer = QTimer(self)
        self._quiet_timer.setInterval(150)
        self._quiet_timer.timeout.connect(self._prepare_a_tab)
        self._last_pointer = None

    def show_testing_page(self, on: bool) -> None:
        if on:
            self.tabs.offer("testing", ("gui.tabs.testing_tab", "TestingTab", {"notification_callback": self.show_notification}))
        if on != ("testing" in self.topbar.menu_buttons):
            self.topbar.refresh_ui()

    def _make_tab(self, name: str, module: str, cls_name: str, kwargs: dict) -> Optional[QWidget]:
        try:
            cls = getattr(importlib.import_module(module), cls_name)
            try:
                tab = cls(self._stack, **kwargs)
            except TypeError as first_exc:
                try:
                    tab = cls(self._stack)
                except Exception:
                    raise first_exc
        except Exception as e:
            print(f"[ERROR] Could not create tab '{name}': {e!r}")
            traceback.print_exc()
            if name == "online_tab":
                self.topbar.set_online_available(False)
                return None
            tab = PageFailedTab(self._stack, error=_short_reason(e))
        self._stack.addWidget(tab)
        return tab

    def _prepare_a_tab(self):
        from core.model_preview import prewarm
        pointer = QCursor.pos()
        busy = (prewarm.loading() or pointer != self._last_pointer or QApplication.mouseButtons() != Qt.NoButton
                or QApplication.activeModalWidget() is not None or self.isMinimized())
        self._last_pointer = pointer
        if not busy and not self.tabs.prepare_one():
            self._quiet_timer.stop()

    def switch_view(self, view_name: str):
        if view_name == "skin_maker":
            self.open_skin_maker()
            return
        print(f"[DEBUG] switch_view: switching to {view_name!r}")
        if view_name not in self.tabs:
            print(f"[DEBUG] Tab '{view_name}' not found")
            return

        self.topbar.set_active(view_name)
        self.sidebar.setVisible(view_name == "generator")

        tab = self.tabs.get(view_name)
        if tab is None:
            self.topbar.set_active(self.current_tab)
            self.sidebar.setVisible(self.current_tab == "generator")
            return
        self._stack.setCurrentIndex(self._stack.indexOf(tab))
        self.current_tab = view_name
        self._push_discord_activity()


    _skin_maker = None

    def open_skin_maker(self):
        if self._skin_maker is not None:
            window = self._skin_maker
            window.setWindowState(window.windowState() & ~Qt.WindowMinimized)
            window.show()
            window.raise_()
            window.activateWindow()
            return
        carid = variant = ""
        try:
            gen = self.tabs.get("generator")
            info = gen.project_data["cars"].get(gen.selected_car_for_skin) or {}
            carid, variant = info.get("base_carid", "") or "", info.get("variant_suffix", "") or ""
        except Exception as e:
            print(f"[WARNING] open_skin_maker: no project vehicle: {type(e).__name__}: {e}")
        try:
            from gui.skin_maker.window import SkinMakerWindow
            window = SkinMakerWindow(lambda: self.tabs.get("generator"), carid, variant)
        except Exception as e:
            traceback.print_exc()
            from core.user_errors import describe
            notify(self, t("menu.skin_maker_failed", default="The Skin Maker could not be opened.") + " " + describe(e),
                   kind="error")
            return
        self._skin_maker = window
        window.destroyed.connect(lambda: setattr(self, "_skin_maker", None))
        window.show()

    def _generate_mod(self):
        print("[DEBUG] _generate_mod: triggering mod generation")
        gen = self.tabs.get("generator")
        if gen and hasattr(gen, "generate_mod"):
            gen.generate_mod(
                self.topbar.generate_button,
                self.sidebar.get_output_mode(),
                self.sidebar.get_custom_output(),
                self.sidebar.get_unpacked(),
            )


    def _add_vehicle_from_sidebar(self, carid: str, display_name: str, variant: str = ""):
        gen = self.tabs.get("generator")
        if gen and hasattr(gen, "add_car_to_project"):
            gen.add_car_to_project(carid, display_name, variant)
            if hasattr(self, "preview_manager"):
                self.preview_manager.hide_hover_preview(force=True)


    def _refresh_vehicle_list(self):
        try:
            from utils.file_ops import load_added_vehicles_json
            vehicles = load_added_vehicles_json()
            state.added_vehicles.clear()
            state.added_vehicles.update(vehicles)
        except Exception as e:
            print(f"[WARNING] _refresh_vehicle_list: could not reload vehicles: {e}")

        if hasattr(self, "sidebar"):
            self.sidebar.populate_vehicles(self._add_vehicle_from_sidebar)

        gen = self.tabs.get("generator")
        if gen and hasattr(gen, "refresh_vehicle_list"):
            try:
                gen.refresh_vehicle_list()
            except Exception as e:
                print(f"[WARNING] _refresh_vehicle_list: gen.refresh_vehicle_list failed: {e}")

        self.tabs.mark_old(only="carlist", but=(self.current_tab,))
        self._quiet_timer.start()

    def show_notification(
        self, message: str, type: str = "info", duration: int = 3000
    ):
        notify(self, message, kind=type, duration=duration)


    def _load_logo_pixmap(self) -> Optional[QPixmap]:
        path = logo_path()
        if os.path.exists(path):
            return QPixmap(path)
        return None


    def _post_init(self):
        self._start_discord_presence()
        self._watch_for_errors()

    def _watch_for_errors(self):
        self._error_nobody_caught.connect(self._on_error_nobody_caught, Qt.QueuedConnection)
        session_log.on_uncaught(self._error_nobody_caught.emit)
        self._heartbeat = QTimer(self)
        self._heartbeat.timeout.connect(session_log.heartbeat)
        self._heartbeat.start(4000)
        QApplication.instance().commitDataRequest.connect(
            lambda _manager: (session_log.ended("because the computer is shutting down"), start_watch.tell(start_watch.OVER)))
        try:
            from gui.components import action_log
            action_log.start()
        except Exception as e:
            print(f"[WARNING] what the user does is not in the log: {type(e).__name__}: {e}")

    def _on_error_nobody_caught(self):
        window = QApplication.activeWindow()
        notify(window if isinstance(window, QMainWindow) else self, t(
            "problem_report.uncaught", default="Something went wrong inside BeamSkin Studio. Save your work, and report it if "
                                       "something stopped working."), "error", report=True)

    def look_at_last_session(self):
        def tell():
            if QApplication.activeModalWidget() is not None:
                QTimer.singleShot(1500, tell)
                return
            notify(self, t("problem_report.crashed", default="BeamSkin Studio closed unexpectedly last time. A report helps to fix it."),
                   "warning", 20000, report=True)
        if session_log.tidy_up():
            print("[DEBUG] the last session ended without being closed")
            tell()

    _DISCORD_TAB_TEXT = {
        "carlist":      ("discord.car_list",     "Browsing the car list"),
        "uv_exporter":  ("discord.uv_exporter",  "Exporting UV maps"),
        "add_vehicles": ("discord.add_vehicles", "Adding vehicles"),
        "online_tab":   ("discord.online",       "Browsing online skins"),
        "howto":        ("discord.howto",        "Reading the guide"),
        "settings":     ("discord.settings",     "Changing settings"),
        "about":        ("discord.about",        "Looking around"),
    }

    def _start_discord_presence(self):
        try:
            from core.discord_presence import presence
            from core.settings import is_discord_presence_enabled
            self._discord = presence()
            self._discord.start(is_discord_presence_enabled())
        except Exception as e:
            print(f"[WARNING] Discord presence unavailable: {type(e).__name__}: {e}")
            self._discord = None
            return
        self._discord_timer = QTimer(self)
        self._discord_timer.setInterval(3000)
        self._discord_timer.timeout.connect(self._push_discord_activity)
        self._discord_timer.start()
        QApplication.instance().aboutToQuit.connect(self._discord.stop)
        self._push_discord_activity()
        if is_discord_presence_enabled():
            QTimer.singleShot(8000, lambda: threading.Thread(target=self._find_site, daemon=True).start())

    @staticmethod
    def _find_site():
        import requests
        github.find_site(requests.head)

    def _project_car_text(self) -> str:
        gen = self.tabs.get("generator")
        cars = getattr(gen, "project_data", {}).get("cars", {}) if gen else {}
        if not cars:
            return ""
        key = getattr(gen, "selected_car_for_skin", None)
        car = cars.get(key) or next(iter(cars.values()))
        name = car.get("display_name") or car.get("base_carid") or ""
        if len(cars) > 1:
            return t("discord.more_cars", name=name, count=len(cars) - 1)
        return name

    def discord_activity(self) -> dict:
        tab = getattr(self, "current_tab", "generator")
        if tab == "generator":
            car = self._project_car_text()
            details = (t("discord.making_skin", default="Making a skin") if car
                       else t("discord.starting_project", default="Starting a skin project"))
        else:
            key, default = self._DISCORD_TAB_TEXT.get(tab, ("discord.about", "Looking around"))
            details, car = t(key, default=default), ""
        activity = {
            "details": details[:128],
            "timestamps": {"start": self._discord.started_at},
            "buttons": [
                {"label": t("discord.button_get", default="Get BeamSkin Studio")[:32],
                 "url": github.site()},
                {"label": t("discord.button_discord", default="Join the Discord")[:32],
                 "url": "https://discord.gg/mbr3YxZzrr"},
            ],
        }
        if len(car) >= 2:
            activity["state"] = car[:128]
        return activity

    def _push_discord_activity(self):
        if getattr(self, "_discord", None) is None:
            return
        try:
            self._discord.update(self.discord_activity())
        except Exception as e:
            print(f"[WARNING] _push_discord_activity: {type(e).__name__}: {e}")

    def _apply_language_early(self):
        try:
            from core.localization import set_language, system_language
            from core.settings import app_settings
            set_language(app_settings.get("language") or system_language())
        except Exception as e:
            print(f"[ERROR] _apply_language_early: {e}")

    def _refresh_all_tabs(self):
        print("[DEBUG] _refresh_all_tabs: refreshing all tab UIs")
        self.tabs.mark_old(but=("generator", self.current_tab))
        self._quiet_timer.start()
        if hasattr(self, "topbar"):
            try:
                self.topbar.refresh_ui()
            except Exception as e:
                print(f"[ERROR] topbar.refresh_ui: {e}")
        if hasattr(self, "sidebar"):
            try:
                self.sidebar.refresh_ui(
                    getattr(self, "_add_vehicle_from_sidebar", None)
                )
                gen = self.tabs.get("generator")
                if gen and hasattr(gen, "set_sidebar_references"):
                    gen.set_sidebar_references(
                        self.sidebar._mod_entry,
                        self.sidebar._author_entry,
                    )
            except Exception as e:
                print(f"[ERROR] sidebar.refresh_ui: {e}")


    def show_legacy_migration_prompt(self, then: callable):
        try:
            from gui.components.legacy_migration_dialog import (
                show_legacy_migration_dialog_if_needed,
            )
        except Exception as e:
            print(f"[WARNING] show_legacy_migration_prompt: could not import dialog: {e}")
            then()
            return

        def _done():
            self._apply_language_early()
            self._refresh_all_tabs()
            then()

        if not show_legacy_migration_dialog_if_needed(self, _done):
            then()

    def show_setup_wizard(self):
        from gui.components.setup_wizard import show_setup_wizard

        def _done(chosen: dict):
            from core.localization import set_language
            from core.settings import mark_setup_complete, set_beamng_paths
            from core.updater import CURRENT_VERSION
            from gui.components.changelog_dialog import mark_changelog_seen
            set_beamng_paths(beamng_install=chosen["beamng_install"], mods_folder=chosen["mods_folder"])
            set_language(chosen["language"])
            mark_setup_complete()
            mark_changelog_seen(CURRENT_VERSION)
            self._refresh_all_tabs()
            if not chosen["data_moved"]:
                self.show_notification(t("project.notification.data_folder_incomplete"), type="warning")
            if chosen["show_guide"]:
                self.switch_view("howto")
            else:
                self.sidebar.focus_mod_name()

        show_setup_wizard(self, _done)

    _cache_upkeep_started = False

    def start_cache_upkeep(self):
        if self._cache_upkeep_started:
            return
        self._cache_upkeep_started = True
        self._quiet_timer.start()

        def _trim_cache():
            try:
                from core.model_preview.disk_cache import trim_in_background
                trim_in_background()
            except Exception as exc:
                print(f"[WARNING] cache trim: {type(exc).__name__}: {exc}")
        QTimer.singleShot(15000, _trim_cache)

        try:
            import threading
            from core import cache_files
            threading.Thread(target=cache_files.clear_if_off, name="cache-off-cleanup",
                             daemon=True).start()
            QApplication.instance().aboutToQuit.connect(
                lambda: cache_files.clear_if_off(closing=True))
        except Exception as exc:
            print(f"[WARNING] cache off clean-up: {type(exc).__name__}: {exc}")

    _close_confirmed = False

    def confirm_close(self) -> bool:
        gen = self.tabs.get("generator")
        if gen is not None and getattr(gen, "_project_dirty", False):
            print("[DEBUG] confirm_close: unsaved project changes detected, confirming with user")
            if not gen._confirm_discard_if_dirty(
                "project.unsaved.close_message",
                "project.unsaved.close_title",
            ):
                return False
        return self._skin_maker is None or self._skin_maker.close()

    def closeEvent(self, event):
        print("[DEBUG] closeEvent: application closing")

        if not self._close_confirmed and not self.confirm_close():
            print("[DEBUG] closeEvent: user cancelled close due to unsaved changes")
            event.ignore()
            return

        print("[DEBUG] Shutting down BeamSkin Studio...")
        event.accept()


def main():
    import sys
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore    import Qt
    from gui.application   import BeamSkinApplication

    app = QApplication.instance() or BeamSkinApplication(sys.argv)
    app.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    window = BeamSkinStudioApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
