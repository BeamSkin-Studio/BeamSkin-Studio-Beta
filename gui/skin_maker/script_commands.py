from __future__ import annotations

import threading
from typing import Callable, Optional

from PySide6.QtCore import QObject, Qt, Signal

from core.skin_maker import formats
from core.skin_maker.document import Locked
from core.skin_maker.filters import FILTERS
from core.skin_maker.scripts import finding, gimp_program, raster, runner
from core.skin_maker.scripts.common import Run
from gui.skin_maker.host_dialog import reason
from gui.skin_maker.kit import Cancelled, L
from gui.skin_maker.script_dialog import ScriptDialog, answer
from gui.widgets import notify


class _Questions(QObject):
    asked = Signal(object)

    def __init__(self, window, label: str):
        super().__init__(window)
        self.window_, self.label, self.cancelled = window, label, lambda: False
        self.asked.connect(self._show, Qt.ConnectionType.QueuedConnection)

    def __call__(self, kind: str, **what):
        box = {"kind": kind, "what": what, "done": threading.Event(), "answer": None}
        self.asked.emit(box)
        while not box["done"].wait(0.03):
            if self.cancelled():
                raise raster.Stopped()
        if "error" in box:
            raise box["error"]
        return box["answer"]

    def _show(self, box: dict) -> None:
        try:
            box["answer"] = answer(self.window_, self.label, box["kind"], box["what"])
        except Exception as e:
            box["error"] = e
        finally:
            box["done"].set()


class ScriptCommands:
    _by_gimp: frozenset = frozenset()

    def _scripted(self, name: str, values: Optional[dict], ask: bool) -> None:
        f = FILTERS[name]
        script, label = finding.script_of(f), self.actions[name].text().removesuffix("...")
        document = self.session.document
        if script.needs_image and (document is None or document.active is None):
            raise Locked("Select a layer first.")
        if document is not None and document.quick is not None:
            document.set_quick(False)
        if values is None:
            values = self.session.store.get("filters", {}).get(name) or {}
        values = {one.key: values.get(one.key, one.default) for one in script.settings}
        outside = bool(f.host.get("outside")) or (f.owner.path, script.name) in self._by_gimp
        if script.settings and ask and not outside:
            sheet = ScriptDialog(self, label, script, values, document)
            done, values = sheet.exec(), dict(sheet.values)
            sheet.deleteLater()
            if not done:
                return
        self._last_filter = (name, values)
        keep = {one.key: values[one.key] for one in script.settings if one.kind not in ("layer", "channel", "path")}
        if keep:
            self.session.store.set("filters", {**self.session.store.get("filters", {}), name: keep})
        self.run_script(f.owner.path, finding.GIMP_PROGRAM if outside else f.owner.kind, script, values, label, not ask)

    def run_script(self, path: str, kind: str, script, values: dict, label: str, again: bool = False) -> bool:
        document, questions = self.session.document, _Questions(self, label)
        world = raster.World(lambda: questions.cancelled())
        open_ = [document, *(d for d in self.documents if d is not document)] if document is not None else []
        loans = [runner.Loan(world, d) for d in open_]
        own = loans[0] if loans else None
        for d, loan in zip(open_, loans):
            loan.image.name = getattr(d, "name", "") or loan.image.name
        run = Run(world, own.image if own else None, own.drawable if own else None, self._for_script(script, values, own),
                  tuple((c.redF(), c.greenF(), c.blueF(), c.alphaF()) for c in (self.session.first, self.session.second)),
                  self.session.options.get("brush", {}).get("size", 20), ask=questions, others=[one.image for one in loans[1:]], again=again)
        run.files.update(str(values[one.key]) for one in script.settings if one.kind in ("file", "folder") and values.get(one.key))

        def work(progress: Callable, cancelled: Callable):
            questions.cancelled = cancelled
            run.progress = lambda share, _text="": progress(min(0.99, max(0.0, float(share))))
            try:
                finding.start(path, kind, script.name, run)
                puts = [(d, loan.result(label)) for d, loan in zip(open_, loans) if loan.image.id in world.images]
                own_ = {id(loan.image) for loan in loans}
                return puts, [(image.name, runner.opened(image)) for image in run.shown if id(image) not in own_ and image.id in world.images]
            except raster.Stopped:
                return None
        error, more = None, ""
        try:
            found = self.run_blocking(work, label)
        except (Cancelled, Locked):
            raise
        except MemoryError:
            error = L("There was not enough memory for it.")
        except gimp_program.NoGimp as e:
            error = reason(f"gimp{e.version}")
        except Exception as e:
            if isinstance(e, raster.NeedsGimp) and kind == finding.GIMP_PYTHON:
                if gimp_program.there(path):
                    self._by_gimp |= {(path, script.name)}
                    return self.run_script(path, finding.GIMP_PROGRAM, script, values, label, again)
                more = " " + reason(f"gimp{gimp_program.version_of(path)}")
            error = finding.text_of(e)
            print(f"[WARNING] skin_maker: {script.name!a}: {type(e).__name__}: {e}")
            if error is None:
                error = f"{type(e).__name__}: {e}"
            error += more
        finally:
            questions.deleteLater()
        if error is None:
            if found is None:
                raise Cancelled()
            puts, new = found
            for d, put in puts:
                if put is not None:
                    put()
            for title, one in new:
                self.add_document(formats.foreign_document(one, parent=self), title or L("Untitled"))
        self._tell_said(label, run.said, error)
        return error is None

    @staticmethod
    def _for_script(script, values: dict, loan) -> dict:
        out = dict(values)
        for one in script.settings:
            if one.kind in ("layer", "channel", "path"):
                there = [] if loan is None else {"layer": [loan.items.get(layer) for layer in reversed(loan.document.layers())], "channel": loan.image.channels, "path": loan.image.paths}[one.kind]
                at = values.get(one.key)
                out[one.key] = there[at] if isinstance(at, int) and 0 <= at < len(there) else loan.drawable if loan is not None and one.kind == "layer" else None
        return out

    def _tell_said(self, label: str, said: list, error: Optional[str]) -> None:
        some = [text.strip() for text in map(str, said) if text.strip()]
        if some:
            text = "\n".join(some)
            if len(some) > 3 or len(text) > 300:
                answer(self, label, "message", {"text": text[:20000]})
            else:
                notify(self, f"{label}: {text}", kind="info")
        if error is not None:
            notify(self, L("“{name}” stopped. Your skin is as it was.", name=label) + " " + error, kind="error")


