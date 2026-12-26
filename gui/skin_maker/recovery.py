from __future__ import annotations

import json
import os
import shutil
import time
import uuid

from PySide6.QtCore import QLockFile, QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication

from core.skin_maker import formats
from gui.skin_maker.kit import L, Task

_EVERY = 150.0
_PAUSE = 20


def _state(document) -> tuple:
    return document.position, document.steps[document.position - 1].when if document.position else 0.0


class Recovery(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window, self._task, self._files, self._copied = window, None, {}, {}
        self._rest = 0.0
        self.root = os.path.join(os.path.dirname(window.store.path), "skin_maker_recovery")
        self.folder, self._lock = "", None
        self._timer = QTimer(self)
        self._timer.setInterval(5000)
        self._timer.timeout.connect(self.look)
        self._timer.start()

    def _own_folder(self) -> str:
        if not self.folder:
            folder = os.path.join(self.root, uuid.uuid4().hex[:12])
            os.makedirs(folder, exist_ok=True)
            self._lock = QLockFile(os.path.join(folder, "lock"))
            self._lock.setStaleLockTime(0)
            self._lock.tryLock(0)
            self.folder = folder
        return self.folder

    def look(self, now: bool = False) -> None:
        window = self.window
        if self._task is not None or window._busy is not None or window._export_task is not None or (
                QApplication.mouseButtons() != Qt.MouseButton.NoButton) or not now and time.monotonic() < self._rest:
            return
        waiting = []
        for document in window.documents:
            made, position = self._copied.get(document, (0.0, None))
            if not document.modified:
                self.forget(document)
            elif position != _state(document) and (now or time.monotonic() - made > _EVERY):
                if document not in self._copied:
                    self._copied[document] = time.monotonic(), None
                    if not now:
                        continue
                waiting.append((made, document))
        if waiting:
            self._copy(min(waiting, key=lambda entry: entry[0])[1])

    def _copy(self, document) -> None:
        try:
            path = self._files.get(document) or os.path.join(self._own_folder(), uuid.uuid4().hex[:12] + formats.PROJECT)
            with open(path + ".json", "w", encoding="utf-8") as f:
                json.dump({"name": document.name, "path": document.path or ""}, f)
        except OSError as e:
            print(f"[WARNING] skin_maker: no recovery copy: {type(e).__name__}: {e}")
            self._rest = time.monotonic() + _EVERY
            return
        self._files[document] = path
        picture, position, began = document.snapshot(), _state(document), time.monotonic()

        def ended(error=None):
            took, self._task = time.monotonic() - began, None
            self._rest = time.monotonic() + took * _PAUSE
            if error is not None:
                print(f"[WARNING] skin_maker: no recovery copy: {type(error).__name__}: {error}")
            if document in self._files:
                self._copied[document] = time.monotonic(), position
            else:
                self._remove(path)
        self._task = task = Task(lambda progress, _cancelled: formats.save_project(path, picture, progress) or True, self)
        task.done.connect(lambda _value: ended())
        task.failed.connect(ended)
        task.start()

    @staticmethod
    def _remove(path: str) -> None:
        for one in (path, path + ".json"):
            try:
                os.remove(one)
            except OSError:
                pass

    def forget(self, document) -> None:
        self._copied.pop(document, None)
        path = self._files.pop(document, None)
        if path is not None:
            self._remove(path)

    def stop(self) -> None:
        self._timer.stop()
        if self._task is not None:
            self._task.join(30)
        for document in list(self._files):
            self.forget(document)
        if self._lock is not None:
            self._lock.unlock()
            shutil.rmtree(self.folder, ignore_errors=True)
        try:
            os.rmdir(self.root)
        except OSError:
            pass

    def _left(self) -> list:
        out = []
        try:
            folders = [entry.path for entry in os.scandir(self.root) if entry.is_dir() and entry.path != self.folder]
        except OSError:
            return []
        for folder in folders:
            lock = QLockFile(os.path.join(folder, "lock"))
            lock.setStaleLockTime(0)
            if not lock.tryLock(0):
                continue
            copies = [entry.path for entry in os.scandir(folder) if entry.name.endswith(formats.PROJECT)]
            if copies:
                out.append((folder, lock, copies))
            else:
                lock.unlock()
                shutil.rmtree(folder, ignore_errors=True)
        return out

    def offer(self) -> None:
        from gui.skin_maker.window import ask_choice
        left = self._left()
        if not left:
            return
        entries = []
        for _folder, _lock, copies in left:
            for path in copies:
                about = {}
                try:
                    with open(path + ".json", "r", encoding="utf-8") as f:
                        about = json.load(f)
                except (OSError, ValueError):
                    pass
                about = about if isinstance(about, dict) else {}
                entries.append((path, str(about.get("name") or L("Untitled")), str(about.get("path") or "")))
        choice = ask_choice(self.window, L("Restore unsaved skins?"), L(
            "The Skin Maker was closed before these skins were saved: {names}", names=", ".join(f"“{name}”" for _p, name, _o in entries)),
            [("open", L("Restore")), ("drop", L("Delete"))], cancel_text=L("Later"))
        kept = set()
        if choice == "open":
            for path, name, own in entries:
                document = self.window.open_copy(path, name, own)
                if document is None:
                    kept.add(os.path.dirname(path))
                    continue
                self._take_over(document, path)
        for folder, lock, _copies in left:
            lock.unlock()
            if choice is not None and folder not in kept:
                shutil.rmtree(folder, ignore_errors=True)

    def _take_over(self, document, path: str) -> None:
        try:
            own = os.path.join(self._own_folder(), os.path.basename(path))
            os.replace(path, own)
            os.replace(path + ".json", own + ".json")
        except OSError:
            pass
        else:
            self._files[document] = own
            self._copied[document] = time.monotonic(), _state(document)
