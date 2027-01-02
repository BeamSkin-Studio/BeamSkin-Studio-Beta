from __future__ import annotations

import ctypes
import os
import time
from typing import Optional

from core.skin_maker import file_plugins, formats
from core.skin_maker import hosts as hosting
from core.skin_maker.filters import FILTERS
from core.skin_maker.layers import MaskLayer
from gui.skin_maker.host_dialog import PluginSettings, WorkingDialog, reason
from gui.skin_maker.kit import L
from gui.widgets import notify


class HostCommands:
    def _hosted(self, name: str, values: Optional[dict], ask: bool) -> None:
        document, f = self.session.document, FILTERS[name]
        layer, kind, label = document.paintable(), f.owner.kind, self.actions[name].text().removesuffix("...")
        if isinstance(layer, MaskLayer):
            layer.solidify()
        if values is None:
            values = self.session.store.get("filters", {}).get(name)
        exchange = hosting.Exchange(document.width, document.height, True)
        try:
            used = self._run_hosted(f, label, layer, exchange, values, ask and f.host.get("asks", True))
        except hosting.HostProblem as e:
            print(f"[WARNING] skin_maker: {name}: {e.code} {e.said}")
            notify(self, L("“{name}” could not be applied.", name=label) + " " + reason(e.code, kind, e.said), kind="error")
        else:
            if used is not None:
                self._last_filter = (name, used)
                if used:
                    self.session.store.set("filters", {**self.session.store.get("filters", {}), name: used})
        finally:
            exchange.close()

    def _run_hosted(self, f, label: str, layer, exchange, values: Optional[dict], ask: bool) -> Optional[dict]:
        document, kind, hosts = self.session.document, f.owner.kind, self.plugins.hosts
        selection = document.selection
        colors = [color.getRgb() for color in (self.session.first, self.session.second)]
        place, brush = self._place(), self.session.options.get("brush", {}).get("size", 20)

        def begin(progress, cancelled):
            if not exchange.write(layer.surface, selection, progress, cancelled):
                return None
            job, said = hosts.run(kind, f.host, exchange, *colors, ask, place, values, brush), []
            while not cancelled():
                found = job.look()
                said += found
                if job.ended or any("open" in one or "controls" in one for one in found):
                    return said, job
                for one in found:
                    if "progress" in one:
                        progress(min(0.99, one["progress"] / 100))
                time.sleep(0.004)
            job.stop()
            return None
        said, job = self.run_blocking(begin, label)
        op, used = hosting.MadeOp(exchange, layer.surface, selection), dict(values or {})
        op.owner = f.owner
        shown, last = None, said[-1]
        if not job.ended:
            settings = any("controls" in one for one in said)
            sheet = PluginSettings(self, label, layer, op, job, said) if settings else WorkingDialog(self, label, kind, layer, op, job, said)
            self._beside(sheet)
            sheet.ask()
            shown, last = sheet.shown, sheet.ended
            if settings:
                used = dict(sheet.values)
            sheet.deleteLater()
            if last is None:
                return None
        if "error" in last:
            raise hosting.HostProblem(last["error"], last.get("said") or last.get("name") or "")
        if not last.get("done"):
            return None
        self.session.apply(op, label, layer, shown)
        return used

    def _read_by_plugin(self, form, path: str):
        place = self._place()
        return lambda progress, cancelled: file_plugins.read(self.plugins.hosts, form, path, progress, cancelled, place)

    def _export_by_plugin(self, form, path: str) -> bool:
        kept, place = self.store.get("export", {}), self._place()
        handed, values = file_plugins.Handed(form, self.session.document.snapshot()), kept.get(form.key)

        def begin(progress, cancelled):
            if not handed.write(lambda done: progress(done / 2), cancelled):
                return None
            job, said = handed.send(self.plugins.hosts, formats.part_of(path), values, place), []
            while not cancelled():
                found = job.look()
                said += found
                if job.ended or any("open" in one or "controls" in one for one in found):
                    return said, job
                for one in found:
                    if "part" in one:
                        progress(min(0.99, 0.5 + one["part"] / 200))
                time.sleep(0.004)
            job.stop()
            return None
        try:
            said, job = self.run_blocking(begin, L("Exporting"))
            last = said[-1]
            if not job.ended:
                settings = any("controls" in one for one in said)
                sheet = (PluginSettings(self, form.name, None, None, job, said, form.owner) if settings else
                         WorkingDialog(self, form.name, hosting.PAINTNET, None, None, job, said))
                self._beside(sheet)
                sheet.ask()
                last = sheet.ended
                if settings and last is not None and last.get("done"):
                    self.store.set("export", {**kept, form.key: dict(sheet.values)})
                sheet.deleteLater()
            if last is None:
                return False
            if "error" in last:
                raise hosting.HostProblem(last["error"], last.get("said") or last.get("name") or "")
            if last.get("done"):
                formats.take_over(path)
            return bool(last.get("done"))
        finally:
            formats.take_over(path, False)
            handed.close()

    def _place(self) -> tuple:
        if os.name != "nt":
            here, dots = self.frameGeometry(), self.devicePixelRatioF()
            return tuple(round(v * dots) for v in (here.left(), here.top(), here.width(), here.height()))
        from ctypes import wintypes
        place = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(wintypes.HWND(int(self.winId())), ctypes.byref(place))
        return place.left, place.top, place.right - place.left, place.bottom - place.top
