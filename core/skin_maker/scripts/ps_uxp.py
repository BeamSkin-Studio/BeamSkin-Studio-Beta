from __future__ import annotations

from typing import Optional

from core.skin_maker.scripts import ps_dom as dom
from core.skin_maker.scripts.gimp import Missing
from core.skin_maker.scripts.ps_commands import Enum, Ref, Step, color_of, seen_box
from core.skin_maker.scripts.raster import Group, floats

_TARGET = Ref([Step("layer", "ordinal", Enum("ordinal", "targetEnum"))])


def _box(v) -> list:
    return [v.get(k, 0) for k in ("left", "top", "right", "bottom")] if isinstance(v, dict) else list(v)


def _looks(layer, o: dict):
    for theirs, ours in (("name", "name"), ("opacity", "opacity"), ("blendMode", "blendMode"), ("fillOpacity", "fillOpacity"), ("visible", "visible")):
        if o.get(theirs) is not None:
            setattr(layer, ours, o[theirs])
    return layer


def _createLayer(self, kind=None, options=None):
    o = kind if isinstance(kind, dict) else options if isinstance(options, dict) else {}
    word = dom._word(kind) if not isinstance(kind, dict) else ""
    if word == "text":
        return _createTextLayer(self, o)
    if word == "group":
        return _createLayerGroup(self, o)
    self._do("make", target=Ref([Step("layer", "class")]), using={})
    return _looks(self._ps._of(self._image.active), o)


def _createTextLayer(self, options=None):
    o = options if isinstance(options, dict) else {}
    self._do("make", target=Ref([Step("textLayer", "class")]), using={"_": "textLayer", "textKey": str(o.get("contents", "Lorem Ipsum"))})
    layer = self._ps._of(self._image.active)
    text = layer.textItem
    if o.get("fontName"):
        text.font = o["fontName"]
    if o.get("fontSize"):
        text.size = o["fontSize"]
    if isinstance(o.get("textColor"), dom.SolidColor):
        text.color = o["textColor"]
    spot = o.get("position")
    text.position = [spot.get("x", 0), spot.get("y", 0)] if isinstance(spot, dict) else [self._image.width * 0.25, self._image.height * 0.5]
    return _looks(layer, o)


def _createLayerGroup(self, options=None):
    o = options if isinstance(options, dict) else {}
    source = [one._item for one in o.get("fromLayers") or ()]
    self._do("make", target=Ref([Step("layerSection", "class")]), using={}, **({"from": Ref(Step("layer", "id", one.id) for one in source)} if source else {}))
    return _looks(self._ps._of(self._image.active), o)


def _duplicateLayers(self, layers, target=None):
    return [one.duplicate(target) if target is not None else one.duplicate() for one in layers]


def _linkLayers(self, layers):
    for one in layers:
        one._here().linked = True
    return layers


def _sampleColor(self, spot):
    px = floats(self._image.composed()[int(spot.get("y", 0)), int(spot.get("x", 0))])
    return dom.SolidColor(self._ps, tuple(float(v) for v in px[:3])) if px[3] > 0 else dom.NoColor(self._ps)


def _docCrop(self, bounds, angle=0, width=None, height=None):
    return dom.Document._crop(self, _box(bounds), angle, width, height)


def _createDocument(self, options=None, *rest):
    o = options if isinstance(options, dict) else {}
    made = self.documents.add(o.get("width", 2100), o.get("height", 1500), o.get("resolution", 72), o.get("name"), o.get("mode"), dom.Const("DocumentFill", {"transparency": "TRANSPARENT", "transparent": "TRANSPARENT", "backgroundColor": "BACKGROUNDCOLOR"}.get(str(o.get("fill")), "WHITE")),
                              1, "SIXTEEN" if o.get("depth") in (16, 32) else None)
    return made


def _delete(self):
    self.remove()


def _above(self, other):
    self.move(other, "placeBefore")


def _below(self, other):
    self.move(other, "placeAfter")


def _front(self):
    item = self._here()
    item.image.move(item, 0, item.parent)


def _back(self):
    item = self._here()
    item.image.move(item, len(item.image.siblings(item)), item.parent)


def _flip(self, axis):
    self._do("flip", target=_TARGET, axis=Enum("orientation", "vertical" if dom._word(axis) == "vertical" else "horizontal"))


def _skew(self, across=0, down=0, *_rest):
    self._do("transform", skew={"horizontal": float(across), "vertical": float(down)}, **self._about(None))


def _selected(self):
    return self._here() in self._ps._studio.chosen(self._item.image)


def _set_selected(self, v):
    item, s = self._here(), self._ps._studio
    now = [one for one in s.chosen(item.image) if one is not item]
    s.choose(now + [item] if v else now, item.image)


class CharacterStyle(dom.Thing):
    _NAMES = {"font": "font", "size": "size", "color": "color", "leading": "leading", "tracking": "tracking", "fauxBold": "fauxBold", "fauxItalic": "fauxItalic", "underline": "underline", "strikeThrough": "strikeThru", "useAutoLeading": "useAutoLeading",
              "capitalization": "capitalization", "antiAliasMethod": "antiAliasMethod", "justification": "justification", "firstLineIndent": "firstLineIndent"}

    def __init__(self, ps, text):
        super().__init__(ps)
        self._text = text


for _theirs, _ours in CharacterStyle._NAMES.items():
    setattr(CharacterStyle, _theirs, property((lambda ours: lambda self: getattr(self._text, ours))(_ours), (lambda ours: lambda self, v: setattr(self._text, ours, v))(_ours)))


def _spot(self):
    x, y = self.position
    return {"x": float(x), "y": float(y)}


def _set_spot(self, v):
    self.position = [v.get("x", 0), v.get("y", 0)]


def _selectShape(kind: str):
    def select(self, bounds, mode=None, feather=0, antiAlias=True):
        l, t, r, b = (dom._px(self._ps._px(v)) for v in _box(bounds))
        self._do({"extend": "addTo", "diminish": "subtractFrom", "intersect": "intersectWith"}.get(dom._word(mode), "set"), target=self._SEL, to={"_": kind, "left": l, "top": t, "right": r, "bottom": b}, antiAlias=antiAlias is not False,
                 **({"feather": dom._px(float(feather))} if feather else {}))
    return select


def _selectPolygon(self, points, mode=None, feather=0, antiAlias=True):
    self.select([(one.get("x", 0), one.get("y", 0)) if isinstance(one, dict) else one for one in points], mode, feather, antiAlias)


def _save(self, name=None, *_rest):
    made = self._ps._of(self._image).channels.add()
    made.name = str(name or made.name)
    self.store(made)
    return made


def _selectionBounds(self):
    if self._image.selection is None:
        return None
    _there, l, t, r, b = self._image.bounds()
    return {"left": l, "top": t, "right": r, "bottom": b, "width": r - l, "height": b - t}


class Action(dom.Thing):
    def __init__(self, ps, group, name):
        super().__init__(ps)
        self._group, self._title = group, name
    name = property(lambda self: self._title)

    def play(self):
        self._ps.doAction(self._title, self._group)


class ActionSet(dom.Thing):
    def __init__(self, ps, name):
        super().__init__(ps)
        self._title = name
    name = property(lambda self: self._title)

    @property
    def actions(self):
        return [Action(self._ps, g, n) for g, n, _steps in self._ps._studio.sets() if g == self._title]


def _by_kind(classic, modern):
    old = classic
    return property(lambda self: modern(self) if self._ps._modern else old.fget(self), old.fset)


def _modern_bounds(self):
    l, t, r, b = seen_box(self._here())
    return {"left": l, "top": t, "right": r, "bottom": b, "width": r - l, "height": b - t}


_done = False


def install() -> None:
    global _done
    if _done:
        return
    _done = True
    doc, layer, text, chosen, app = dom.Document, dom._Layer, dom.TextItem, dom.Selection, dom.App
    doc._crop = doc.crop
    for name, work in (("createLayer", _createLayer), ("createPixelLayer", lambda self, o=None: _createLayer(self, o if isinstance(o, dict) else {})), ("createTextLayer", _createTextLayer), ("createLayerGroup", _createLayerGroup),
                       ("groupLayers", lambda self, layers: _createLayerGroup(self, {"fromLayers": layers})), ("duplicateLayers", _duplicateLayers), ("linkLayers", _linkLayers), ("sampleColor", _sampleColor), ("crop", _docCrop),
                       ("closeWithoutSaving", lambda self: self.close()), ("rotate", lambda self, angle: self.rotateCanvas(angle)), ("title", property(lambda self: self.name)), ("activeLayers", property(lambda self: [self._ps._of(one) for one in self._ps._studio.chosen(self._image)])),
                       ("cloudDocument", property(lambda self: False)), ("artboards", property(lambda self: [])), ("typename", dom.Thing.typename), ("hasBackgroundLayer", property(lambda self: self._image.notes.get("background") is not None))):
        setattr(doc, name, work)
    for name, work in (("delete", _delete), ("moveAbove", _above), ("moveBelow", _below), ("bringToFront", _front), ("sendToBack", _back), ("flip", _flip), ("skew", _skew), ("scale", lambda self, w=100, h=100, anchor=None, *_r: self.resize(w, h, anchor)),
                       ("selected", property(_selected, _set_selected)), ("locked", property(lambda self: self.allLocked, lambda self, v: setattr(self, "allLocked", v))), ("document", property(lambda self: self._ps._of(self._item.image))),
                       ("isClippingMask", property(lambda self: bool(getattr(self._here(), "clip", False)), lambda self, v: setattr(self._here(), "clip", bool(v))))):
        setattr(layer, name, work)
    layer.bounds = layer.boundsNoEffects = _by_kind(layer.bounds, _modern_bounds)
    dom.LayerSet.kind = property(lambda self: dom.Const("LayerKind", "GROUP"))
    old, old_copy = doc.backgroundLayer, layer.duplicate
    doc.backgroundLayer = _by_kind(old, lambda self: old.fget(self) if self._image.notes.get("background") is not None else None)

    def duplicate(self, relative=None, where=None, name=None):
        made = old_copy(self, relative, where)
        if name:
            made.name = name
        return made
    layer.duplicate = duplicate
    text.characterStyle = text.paragraphStyle = property(lambda self: CharacterStyle(self._ps, self))
    text.textClickPoint = property(_spot, _set_spot)
    text.isPointText, text.isParagraphText = property(lambda self: not self._own("box")), property(lambda self: bool(self._own("box")))
    text.convertToParagraphText, text.convertToPointText = lambda self: setattr(self, "kind", "PARAGRAPHTEXT"), lambda self: setattr(self, "kind", "POINTTEXT")
    chosen.selectRectangle, chosen.selectEllipse, chosen.selectPolygon = _selectShape("rectangle"), _selectShape("ellipse"), _selectPolygon
    chosen.inverse, chosen.save = lambda self: self.invert(), _save
    chosen.bounds = _by_kind(chosen.bounds, _selectionBounds)
    app.createDocument, app.showAlert = _createDocument, lambda self, text="": self._ask("message", text=str(text)) and None
    app.activeDocument = _by_kind(app.activeDocument, lambda self: self._of(self._studio.doc) if self._studio.doc is not None else None)
    app.actionTree = property(lambda self: [ActionSet(self, name) for name in dict.fromkeys(g for g, _n, _s in self._studio.sets())])
    add = dom.Documents.add
    dom.Documents.add = lambda self, *args: _createDocument(self._ps, *args) if args and isinstance(args[0], dict) else add(self, *args)


def pixels(app, kind: str, o: dict) -> tuple:
    import numpy as np
    from core.skin_maker.scripts import raster
    s = app._studio
    image = next((one for one in s.docs if one.id == o.get("documentID")), None) or s.image()
    box, size = o.get("sourceBounds") or {}, o.get("targetSize") or {}
    l, t = int(box.get("left", 0)), int(box.get("top", 0))
    r, b = (int(box[k]) if k in box else one for k, one in (("right", l + int(box["width"]) if "width" in box else image.width), ("bottom", t + int(box["height"]) if "height" in box else image.height)))
    if r <= l or b <= t:
        raise dom.PsError("The part of the picture is empty.")
    item = next((one for one in image.layers() if one.id == o.get("layerID")), None)
    if o.get("layerID") is not None and item is None:
        raise dom.none_such(str(o["layerID"]))
    full = image.kind
    if kind == "selection":
        plane = image.selection if image.selection is not None else np.zeros((image.height, image.width), np.float32)
        px = raster.whole(image.part_of(plane, l, t, r - l, b - t), full)
    elif kind == "mask":
        mask = (item or s.layer()).mask
        if mask is None:
            raise dom.PsError("This layer has no mask.")
        px = raster.whole(image.part_of(image.placed(floats(mask.px), mask.x, mask.y), l, t, r - l, b - t), full)
    else:
        source, x, y = (item.px, item.x, item.y) if item is not None and not isinstance(item, Group) and item.adjust is None else (image.composed([item]) if item is not None else image.composed(), 0, 0)
        px = np.zeros((b - t, r - l, 4), source.dtype)
        x0, y0, x1, y1 = max(l, x), max(t, y), min(r, x + source.shape[1]), min(b, y + source.shape[0])
        if x1 > x0 and y1 > y0:
            px[y0 - t:y1 - t, x0 - l:x1 - l] = source[y0 - y:y1 - y, x0 - x:x1 - x]
    if size.get("width") or size.get("height"):
        w = int(size.get("width") or round((r - l) * size["height"] / (b - t)))
        px = raster.resized(px, max(1, w), max(1, int(size.get("height") or round((b - t) * w / (r - l)))), "linear")
    bits = int(o.get("componentSize") or 0) if o.get("componentSize") in (8, 16, 32) else 16 if px.dtype == np.uint16 else 8
    if px.ndim == 3 and (o.get("applyAlpha") or o.get("components") == 3):
        f = floats(px)
        px = raster.whole(f[..., :3] * f[..., 3:] + (1 - f[..., 3:]), px.dtype)
    data = floats(px) if bits == 32 else raster.whole(floats(px), np.uint16 if bits == 16 else np.uint8)
    data = np.ascontiguousarray(data)
    return {"width": data.shape[1], "height": data.shape[0], "components": data.shape[2] if data.ndim == 3 else 1, "componentSize": bits, "sourceBounds": {"left": l, "top": t, "right": r, "bottom": b}}, data.tobytes()


def put(app, kind: str, o: dict, data: bytes) -> None:
    import numpy as np
    from core.skin_maker.scripts import raster
    s = app._studio
    image = next((one for one in s.docs if one.id == o.get("documentID")), None) or s.image()
    w, h, parts, bits = (int(v) for v in o["size"])
    px = np.frombuffer(data, {16: np.uint16, 32: np.float32}.get(bits, np.uint8))
    if px.size < w * h * parts:
        raise dom.PsError("The texels don’t fit the size that the script gives for them.")
    f = px[:w * h * parts].reshape(h, w, parts).astype(np.float32) if bits == 32 else floats(px[:w * h * parts].reshape(h, w, parts))
    to = o.get("targetBounds") or {}
    l, t = int(to.get("left", 0)), int(to.get("top", 0))
    if kind != "layer":
        plane = image.placed(f[..., 0], l, t)
        if kind == "selection":
            image.select(plane, {"extend": "add", "diminish": "subtract", "intersect": "intersect"}.get(dom._word(o.get("mode")), "replace"))
            return
        item = next((one for one in image.layers() if one.id == o.get("layerID")), None) or s.layer()
        if item.mask is None:
            s.choose([item], image)
            s.play("make", {"new": "channel", "at": Ref([Step("channel", "channel", Enum("channel", "mask"))]), "using": Enum("userMaskEnabled", "revealAll")})
            s.on = "layer"
        item.mask.px = raster.whole(image.part_of(plane, item.mask.x, item.mask.y, item.mask.width, item.mask.height), item.mask.px.dtype)
        item.mask.touched()
        return
    item: Optional[object] = next((one for one in image.layers() if one.id == o.get("layerID")), None) or s.layer()
    if isinstance(item, Group) or item.adjust is not None:
        raise Missing("The script puts texels on a layer that holds none.")
    from core.skin_maker.scripts.ps_commands import _widen
    _widen(item)
    full = f if parts == 4 else np.concatenate([f[..., :3] if parts == 3 else np.repeat(f[..., :1], 3, -1), f[..., 1:2] if parts == 2 else np.ones((h, w, 1), np.float32)], -1)
    new = item.px if o.get("replace") is False else np.zeros_like(item.px)
    x0, y0, x1, y1 = max(0, l - item.x), max(0, t - item.y), min(item.width, l - item.x + w), min(item.height, t - item.y + h)
    new = new.copy()
    if x1 > x0 and y1 > y0:
        new[y0:y1, x0:x1] = raster.whole(full[y0 - t + item.y:y1 - t + item.y, x0 - l + item.x:x1 - l + item.x], item.px.dtype)
    item.px = new
    item.touched()


__all__ = ["install", "pixels", "put", "color_of"]
