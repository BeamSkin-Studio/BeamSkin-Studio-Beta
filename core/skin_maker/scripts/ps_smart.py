from __future__ import annotations

import os
from typing import Optional

from PySide6.QtCore import QRect
from PySide6.QtGui import QTransform

from core.skin_maker import inside
from core.skin_maker.layers import GroupLayer, VectorLayer
from core.skin_maker.scripts.ps_commands import Enum, Studio, Unit, _transform, does
from core.skin_maker.scripts.raster import Group, Layer, ScriptError, Stopped

_SMALL = 2 << 30


def smart_of(one) -> Optional[VectorLayer]:
    vector = one.vector if isinstance(one, Layer) else None
    return vector if vector is not None and vector.content == inside.SMART and one.still_vector() else None


def _show(one: Layer, vector: VectorLayer) -> None:
    from core.skin_maker.scripts.runner import drawn
    image = one.image
    one.vector, one.text, one.x, one.y = vector, None, 0, 0
    one.give_later(image.width, image.height, lambda: drawn(vector, QRect(0, 0, image.width, image.height), image.bits))
    one.touched()


def _new(image, name: str, settings: dict, matrix: QTransform) -> Layer:
    vector = VectorLayer(name, inside.SMART, settings, matrix, image.width, image.height)
    vector.bits = image.bits
    made = Layer(image, name, None)
    _show(made, vector)
    return made


def _chosen(s: Studio) -> tuple:
    for one in reversed(s.chosen()):
        found = smart_of(one)
        if found is not None:
            return one, found
    raise ScriptError("The chosen layer is no smart object.")


def _read(s: Studio, d: dict) -> tuple:
    path = next((d[key] for key in ("target", "null", "in") if isinstance(d.get(key), str)), None)
    if path is None:
        path = s.run.ask("file", title="Open") if s.run is not None else None
        if not path:
            raise Stopped()
        s.g.chosen_files.add(path)
    try:
        with open(s.g.may(path), "rb") as f:
            return f.read(), os.path.basename(path)
    except FileNotFoundError:
        raise ScriptError(f"The file “{os.path.basename(path)}” isn’t there.") from None


def seen_name(name: str) -> str:
    return name if not name.endswith(".bslive") else name[:-7] + ".psb"


@does("newPlacedLayer newSmartObject")
def _convert(s: Studio, _d: dict):
    from core.skin_maker.scripts import runner
    image, items = s.image(), s.chosen()
    if not items:
        raise ScriptError("No layer is chosen.")
    size, top = (image.width, image.height), items[0]
    alone = top if len(items) == 1 else None
    parts = [x for one in items for x in (one.walk() if isinstance(one, Group) else [one]) if isinstance(x, Layer) and x.adjust is None]
    stack = [(x.px, x.x, x.y) for x in parts] if len(parts) > 1 and sum(x.px.nbytes for x in parts) < _SMALL else None
    layers = [found for one in reversed(items) for found in [runner.new_layer(one, *size)] if found is not None]
    if alone is not None and layers:
        layers[0].opacity, layers[0].mode, layers[0].clip, layers[0].visible = 1.0, "pass" if isinstance(layers[0], GroupLayer) else "normal", False, True
    made = _new(image, top.name, *inside.made_of(layers, *size, image.bits, top.name, quick=True))
    if alone is not None:
        made.opacity, made.clip, made.visible = alone.opacity, alone.clip, alone.visible
        made.mode = "normal" if alone.mode == "pass" else alone.mode
    image.insert(made, image.siblings(top).index(top), top.parent)
    if image.notes.get("background") in items:
        del image.notes["background"]
    for one in items:
        image.remove(one)
    made.notes["stack"] = stack
    s.choose([made], image)


@does("place placeEvent")
def _place(s: Studio, d: dict):
    image, (data, name) = s.image(), _read(s, d)
    try:
        settings = inside.settings_of(data, name)
    except ValueError:
        raise ScriptError(f"The file “{name}” can’t be read.") from None
    far = min(1.0, image.width / settings["width"], image.height / settings["height"])
    left, top = (image.width - round(settings["width"] * far)) // 2, (image.height - round(settings["height"] * far)) // 2
    made = _new(image, os.path.splitext(name)[0], settings, QTransform.fromScale(far, far) * QTransform.fromTranslate(left, top))
    over = s.chosen()
    image.insert(made, image.siblings(over[0]).index(over[0]) if over else 0, over[0].parent if over else None)
    s.choose([made], image)
    if {"width", "height", "offset", "angle"} & set(d):
        _transform(s, {**d, "target": None})
    return {"ID": made.id}


@does("placedLayerMakeCopy")
def _copy(s: Studio, _d: dict):
    image, (one, vector) = s.image(), _chosen(s)
    made = one.copy()
    made.name = f"{one.name} copy"
    image.insert(made, image.siblings(one).index(one), one.parent)
    other = vector.duplicate()
    other.change(inside.alone(other.settings), other.matrix * QTransform.fromTranslate(one.x, one.y))
    _show(made, other)
    s.choose([made], image)


@does("placedLayerConvertToLayers")
def _to_layers(s: Studio, _d: dict):
    from core.skin_maker.scripts import runner
    image, (one, vector) = s.image(), _chosen(s)
    if vector.settings.get("bent"):
        raise ScriptError("This smart object is bent or has filters, so it can’t become layers here.")
    matrix = vector.matrix * QTransform.fromTranslate(one.x, one.y)
    try:
        layers = inside.layers_of(vector.settings, matrix, image.width, image.height, image.bits)
    except ValueError:
        raise ScriptError(f"What is in “{one.name}” can’t be read.") from None
    items = [runner._item(image, layer, None) for layer in reversed(layers)]
    at, parent = image.siblings(one).index(one), one.parent
    if len(items) == 1:
        made = items[0]
        made.visible, made.opacity, made.mode, made.clip = one.visible, one.opacity, one.mode, one.clip
        image.insert(made, at, parent)
    else:
        made = Group(image, one.name)
        made.visible, made.opacity, made.mode, made.clip = one.visible, one.opacity, one.mode, one.clip
        image.insert(made, at, parent)
        for item in items:
            item.parent = made
            made.children.append(item)
    image.remove(one)
    s.choose([made], image)


@does("linkSelectedLayers unlinkSelectedLayers setd_none updatePlacedLayer placedLayerUpdateAllModified placedLayerEmbedLinked placedLayerConvertToEmbedded placedLayerConvertToLinked")
def _nothing(_s: Studio, _d: dict):
    pass


@does("placedLayerEditContents")
def _edit(s: Studio, _d: dict):
    from core.skin_maker.scripts import runner
    owner, (one, vector) = s.image(), _chosen(s)
    data, name, uid = (vector.settings[key] for key in ("data", "name", "uid"))
    there = next((x for x in s.docs if x.notes.get("inside") == (owner, uid)), None)
    if there is not None:
        s.doc = there
        return
    try:
        found = inside.opened(data, name)
    except ValueError:
        raise ScriptError(f"What is in “{one.name}” can’t be read.") from None
    image = runner.picture_of(s.world, found, seen_name(name))
    image.notes["inside"] = owner, uid
    s.open(image)


def put_back(s: Studio, image) -> None:
    from core.skin_maker.scripts import runner
    owner, uid = image.notes["inside"]
    name = next((vector.settings["name"] for vector in map(smart_of, owner.everything()) if vector is not None and vector.settings["uid"] == uid), image.name)
    _put(owner, uid, *inside.packed(runner._plainly(runner.opened(image)), name, quick=True))


def _put(image, uid: str, data: bytes, name: str) -> None:
    for one in image.everything():
        vector = smart_of(one)
        if vector is not None and vector.settings["uid"] == uid:
            matrix = vector.matrix * QTransform.fromTranslate(one.x, one.y)
            try:
                settings, matrix = inside.replaced(vector.settings, matrix, data, name, image.width, image.height, image.bits)
            except ValueError:
                raise ScriptError(f"The file “{name}” can’t be read.") from None
            new = VectorLayer(vector.name, inside.SMART, settings, matrix, image.width, image.height)
            new.bits = image.bits
            _show(one, new)


@does("placedLayerReplaceContents placedLayerRelinkToFile")
def _replace(s: Studio, d: dict):
    _one, vector = _chosen(s)
    _put(s.image(), vector.settings["uid"], *_read(s, d))


@does("placedLayerExportContents")
def _export(s: Studio, d: dict):
    _one, vector = _chosen(s)
    data, name, _lost = inside.for_photoshop(vector.settings)
    path = next((d[key] for key in ("target", "null", "in") if isinstance(d.get(key), str)), None)
    if path is None:
        path = s.run.ask("save", title="Save", value=name) if s.run is not None else None
        if not path:
            raise Stopped()
        s.g.chosen_files.add(path)
    with open(s.g.may(path), "wb") as f:
        f.write(data)


def looks(one: Layer) -> dict:
    vector = smart_of(one)
    if vector is None:
        return {}
    st, matrix = vector.settings, vector.matrix * QTransform.fromTranslate(one.x, one.y)
    corners = [float(v) for v in inside.corners(st, matrix)]
    w, h = float(st["width"]), float(st["height"])
    return {"smartObject": {"_": "smartObject", "placed": Enum("placed", "rasterizeContent"), "documentID": st["uid"], "linked": False, "fileReference": seen_name(st["name"])},
            "smartObjectMore": {"_": "smartObjectMore", "ID": st["uid"], "placed": st["uid"], "pageNumber": 1, "totalPages": 1, "size": {"_": "paint", "width": w, "height": h}, "transform": corners,
                                "nonAffineTransform": corners, "resolution": Unit(72, "densityUnit"), "comp": -1,
                                "warp": {"_": "warp", "warpStyle": Enum("warpStyle", "warpCustom" if st.get("mesh") else "warpNone"), "warpValue": 0.0, "warpPerspective": 0.0, "warpPerspectiveOther": 0.0,
                                         "warpRotate": Enum("orientation", "horizontal"), "bounds": {"_": "rectangle", "top": Unit(0, "pixelsUnit"), "left": Unit(0, "pixelsUnit"), "bottom": Unit(h, "pixelsUnit"),
                                                                                                   "right": Unit(w, "pixelsUnit")}, "uOrder": 4, "vOrder": 4}}}


__all__ = ["looks", "put_back", "smart_of"]
