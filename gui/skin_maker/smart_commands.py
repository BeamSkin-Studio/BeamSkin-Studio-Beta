from __future__ import annotations

import os
import weakref

from PySide6.QtWidgets import QFileDialog

from core.skin_maker import formats, inside
from core.skin_maker import vehicle as cars
from core.skin_maker.layers import AdjustLayer, GroupLayer, VectorLayer
from core.user_errors import describe
from gui.skin_maker.kit import L
from gui.skin_maker.session import Cancelled
from gui.widgets import notify

_NO_CAR = "inside a smart object"


def is_smart(layer) -> bool:
    return isinstance(layer, VectorLayer) and layer.content == inside.SMART


class SmartCommands:
    def _smart_actions(self) -> None:
        a = self._action
        a("smart_new", L("Convert to a smart object"), self.smart_new)
        a("smart_copy", L("New smart object via copy"), self.smart_copy)
        a("smart_edit", L("Edit contents"), self.smart_edit)
        a("smart_export", L("Export contents..."), self.smart_export)
        a("smart_replace", L("Replace contents..."), self.smart_replace)
        a("smart_layers", L("Convert to layers"), self.smart_layers)

    def _smart_failed(self, error: Exception, name: str) -> None:
        print(f"[WARNING] skin_maker: smart object {name!a}: {type(error).__name__}: {error}")
        text = L("The contents “{name}” cannot be opened here. You can export them instead.", name=name) if isinstance(error, ValueError) else describe(error)
        notify(self, text, kind="error")

    def smart_new(self) -> None:
        self.session.settle()
        document = self.session.document
        layers = document.chosen()
        flat = [one for layer in layers for one in ([layer, *layer.walk()] if isinstance(layer, GroupLayer) else [layer])]
        channels = {one.channel for one in flat if not isinstance(one, GroupLayer)}
        if not layers or all(isinstance(one, (AdjustLayer, GroupLayer)) for one in flat):
            self.session.message.emit(L("Select a layer with a picture first."), "info")
            return
        if len(channels) != 1:
            self.session.message.emit(L("Artwork and paint mask layers cannot be merged with each other."), "info")
            return
        top, alone = layers[-1], layers[0] if len(layers) == 1 else None
        inner = [layer.duplicate() for layer in layers]
        if alone is not None:
            inner[0].opacity, inner[0].mode, inner[0].clip, inner[0].visible = 1.0, "pass" if isinstance(alone, GroupLayer) else "normal", False, True
        size = document.width, document.height, document.bits
        try:
            settings, matrix = self.run_blocking(lambda _p, _c: inside.made_of(inner, *size, top.name), L("Convert to a smart object"))
        except Cancelled:
            return
        made = VectorLayer(top.name, inside.SMART, settings, matrix, document.width, document.height)
        made.channel = channels.pop()
        if alone is not None:
            made.opacity, made.clip, made.visible = alone.opacity, alone.clip, alone.visible
            made.mode = "normal" if alone.mode == "pass" else alone.mode
        label = L("Convert to a smart object")
        with document.one_step(label):
            document.insert(made, label, (top.parent, top.parent.children.index(top) + 1))
            for layer in layers:
                document.remove(layer, label)
            document.active = made
        document.layers_changed.emit()

    def smart_copy(self) -> None:
        self.session.settle()
        document, layer = self.session.document, self.session.document.active
        if not is_smart(layer):
            return
        with document.one_step(L("New smart object via copy")):
            new = document.duplicate(layer, L("{name} copy", name=layer.name))
            new.change(inside.alone(new.settings))

    def smart_layers(self) -> None:
        self.session.settle()
        document, layer = self.session.document, self.session.document.active
        if not is_smart(layer):
            return
        if layer.settings.get("bent"):
            self.session.message.emit(L("It is bent or has filters of Photoshop, so its layers would look different. Rasterize it instead."), "info")
            return
        label, name = L("Convert to layers"), layer.settings["name"]
        size = document.width, document.height, document.bits
        try:
            made = self.run_blocking(lambda _p, _c: inside.layers_of(layer.settings, layer.matrix, *size), label)
        except Cancelled:
            return
        except (OSError, ValueError) as e:
            self._smart_failed(e, name)
            return
        group = GroupLayer(layer.name)._take_props(layer)
        for one in made:
            for part in (one, *(one.walk() if isinstance(one, GroupLayer) else ())):
                part.channel = layer.channel
            group.add(document.fitted(one))
        with document.one_step(label):
            document.insert(group, label, (layer.parent, layer.parent.children.index(layer) + 1))
            document.remove(layer, label)
            document.active = group
        document.layers_changed.emit()

    def smart_edit(self) -> None:
        self.session.settle()
        owner, layer = self.session.document, self.session.document.active
        if not is_smart(layer):
            return
        uid, name = layer.settings["uid"], layer.settings["name"]
        for i, document in enumerate(self.documents):
            if self._inside_of(document) == (owner, uid):
                self.tabs.setCurrentIndex(i)
                return
        try:
            found = self.run_blocking(lambda _p, _c: inside.opened(layer.settings["data"], name), L("Opening {name}", name=name))
        except Cancelled:
            return
        except (OSError, ValueError) as e:
            self._smart_failed(e, name)
            return
        document = formats.foreign_document(found)
        document.inside_of = weakref.ref(owner), uid
        document.info = {"car": _NO_CAR, "variant": "", "slot": cars.MAIN}
        self.add_document(document, os.path.splitext(name)[0])
        self.session.message.emit(L("Save it (Ctrl+S) to see the changes in “{name}”.", name=owner.name), "info")

    def _inside_of(self, document) -> tuple:
        found = getattr(document, "inside_of", None)
        owner = found[0]() if found is not None else None
        return (owner, found[1]) if owner in self.documents and inside.same_file(owner.layers(), found[1]) else (None, "")

    def _save_inside(self, document, owner, uid: str) -> bool:
        name, snapshot = inside.same_file(owner.layers(), uid)[0].settings["name"], document.snapshot()
        try:
            data, name = self.run_blocking(lambda _p, _c: inside.packed(snapshot, name), L("Saving"))
            if not self._put_inside(owner, uid, data, name, L("Edit contents")):
                return False
        except Cancelled:
            return False
        except (OSError, ValueError) as e:
            self._smart_failed(e, name)
            return False
        document.mark_saved()
        self.recovery.forget(document)
        self._history_changed(document)
        notify(self, L("“{name}” is changed in “{owner}” now.", name=document.name, owner=owner.name), kind="success")
        return True

    def _put_inside(self, owner, uid: str, data: bytes, name: str, label: str) -> bool:
        layers, size = inside.same_file(owner.layers(), uid), (owner.width, owner.height, owner.bits)
        simpler = any(inside.loses(layer.settings) for layer in layers)
        found = self.run_blocking(lambda _p, _c: [inside.replaced(layer.settings, layer.matrix, data, name, *size) for layer in layers], label)
        with owner.one_step(label):
            for layer, (settings, matrix) in zip(layers, found):
                owner.change_vector(layer, label, settings, matrix)
        if simpler:
            notify(self, L("Photoshop had bent it or put filters on it in a way that only Photoshop can do. It is shown without that now."), kind="warning")
        return True

    def smart_replace(self) -> None:
        self.session.settle()
        owner, layer = self.session.document, self.session.document.active
        if not is_smart(layer):
            return
        kinds = " ".join(f"*{ext}" for ext in (*formats.PICTURES, formats.PROJECT))
        path, _kind = QFileDialog.getOpenFileName(self, L("Replace contents"), self._folder(), L("Pictures") + f" ({kinds})")
        if not path:
            return
        try:
            with open(path, "rb") as f:
                data = f.read()
            self._put_inside(owner, layer.settings["uid"], data, os.path.basename(path), L("Replace contents"))
        except Cancelled:
            pass
        except (OSError, ValueError) as e:
            self._could_not_open(path, formats.Unreadable(path) if isinstance(e, ValueError) else e)

    def smart_export(self) -> None:
        layer = self.session.document.active
        if not is_smart(layer):
            return
        data, name = layer.settings["data"], layer.settings["name"]
        ext = inside.ending(data, name)
        name = name if name.lower().endswith(ext) else name + ext
        path, _kind = QFileDialog.getSaveFileName(self, L("Export contents"), os.path.join(self._folder(), name), f"{ext[1:].upper()} (*{ext})")
        if not path:
            return
        part = formats.part_of(path)
        try:
            with open(part, "wb") as f:
                f.write(data)
            os.replace(part, path)
        except OSError as e:
            notify(self, L("The picture could not be exported.") + " " + describe(e), kind="error")
            return
        finally:
            if os.path.exists(part):
                os.remove(part)
        notify(self, L("Saved “{name}”.", name=os.path.basename(path)), kind="success")


__all__ = ["SmartCommands", "is_smart"]
