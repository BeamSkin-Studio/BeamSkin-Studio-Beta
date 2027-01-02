from __future__ import annotations

from core.skin_maker.scripts.codes import word_of
from core.skin_maker.scripts.gimp import Missing
from core.skin_maker.scripts.ps_commands import Enum, FilePath, Kind, Ref, Step, Unit, color_of, mode_word, seen_box
from core.skin_maker.scripts.raster import Channel, Group, Layer, ScriptError

LAYER_KINDS = {"levels": "levels", "curves": "curves", "color_balance": "colorBalance", "brightness_contrast": "brightnessContrast", "hue_saturation": "hueSaturation", "selective_color": "selectiveColor", "channel_mixer": "channelMixer",
               "gradient_map": "gradientMap", "photo_filter": "photoFilter", "invert": "invert", "threshold": "thresholdClassEvent", "posterize": "posterization", "exposure": "exposure", "vibrance": "vibrance", "black_white": "blackAndWhite"}


def _px(v) -> Unit:
    return Unit(v, "pixelsUnit")


def _box(b: tuple) -> dict:
    return {"_": "rectangle", "top": _px(b[1]), "left": _px(b[0]), "bottom": _px(b[3]), "right": _px(b[2]), "width": _px(b[2] - b[0]), "height": _px(b[3] - b[1])}


def kind_of(one) -> int:
    if isinstance(one, Group):
        return 7
    if one.image.notes.get("background") is one:
        return 12
    if one.text:
        return 3
    if one.adjust is not None:
        return 2
    if one.vector is not None and one.vector.content == "smart":
        return 5 if one.still_vector() else 1
    word = word_of((one.notes.get("type") or {}).get("_", "")) if isinstance(one.notes.get("type"), dict) else ""
    return {"solidColorLayer": 11, "gradientLayer": 9, "patternLayer": 10}.get(word, 4 if one.vector is not None else 1)


def text_of(one: Layer) -> dict:
    t, res = one.text, one.image.resolution[0]
    size, base = Unit(t.get("size", 12) * 72 / res, "pointsUnit"), t.get("base") or [1, 0, 0, 0, 1, 0, one.x, one.y, 1]
    style = {"_": "textStyle", "fontPostScriptName": t.get("font", ""), "fontName": t.get("font", ""), "fontStyleName": "Regular", "size": size, "impliedFontSize": size, "color": color_of(t.get("color", (0, 0, 0))), "syntheticBold": bool(t.get("bold")),
             "syntheticItalic": bool(t.get("italic")), "autoLeading": not t.get("own leading"), "leading": Unit(t.get("leading", 0) * 72 / res, "pointsUnit"), "tracking": round(t.get("spacing", 0) / max(0.1, t.get("size", 12)) * 1000),
             "horizontalScale": 100.0, "verticalScale": 100.0, "underline": Enum("underline", "underlineOnLeftInVertical" if t.get("underline") else "underlineOff")}
    text = t.get("text", "").replace("\n", "\r")
    spot = {"_": "paint", "horizontal": Unit(base[6] / one.image.width * 100, "percentUnit"), "vertical": Unit(base[7] / one.image.height * 100, "percentUnit")}
    return {"_": "textLayer", "textKey": text, "textClickPoint": spot, "orientation": Enum("orientation", "horizontal"), "antiAlias": Enum("antiAliasType", "antiAliasStrong"),
            "textShape": [{"_": "textShape", "char": Enum("char", "box" if t.get("box") else "paint"), **({"bounds": {"_": "rectangle", "top": 0.0, "left": 0.0, "bottom": float(t["box"][1]), "right": float(t["box"][0])}} if t.get("box") else {})}],
            "textStyleRange": [{"_": "textStyleRange", "from": 0, "to": len(text) + 1, "textStyle": style}],
            "paragraphStyleRange": [{"_": "paragraphStyleRange", "from": 0, "to": len(text) + 1, "paragraphStyle": {"_": "paragraphStyle", "align": Enum("alignmentType", t.get("align", "left"))}}],
            "boundingBox": _box((0, 0, one.width, one.height)), "bounds": _box((0, 0, one.width, one.height))}


def layer(s, one) -> dict:
    image, flat = one.image, s.numbered(one.image)
    locks = {"_": "layerLocking", "protectTransparency": bool(getattr(one, "lock_alpha", False)), "protectComposite": bool(one.notes.get("locked")), "protectPosition": bool(getattr(one, "lock_position", False)),
             "protectAll": bool(getattr(one, "lock_alpha", False) and getattr(one, "lock_position", False) and one.notes.get("locked"))}
    out = {"_": "layer", "name": one.name, "layerID": one.id, "itemIndex": flat.index(one) + 1, "count": len(flat), "visible": bool(one.visible), "opacity": round(one.opacity * 255), "fillOpacity": round(getattr(one, "fill", 1.0) * 255),
           "mode": Enum("blendMode", mode_word(one.mode)), "layerKind": kind_of(one), "group": bool(getattr(one, "clip", False)), "background": image.notes.get("background") is one, "layerLocking": locks, "preserveTransparency": locks["protectTransparency"],
           "layerSection": Enum("layerSectionType", "layerSectionStart" if isinstance(one, Group) else "layerSectionContent"), "parentLayerID": one.parent.id if one.parent is not None else -1, "color": Enum("color", "none"), "layerLocked": locks["protectAll"],
           "targetChannels": [], "hasUserMask": one.mask is not None, "hasVectorMask": False, "hasFilterMask": False, "userMaskEnabled": bool(one.mask is not None and getattr(one, "mask_on", True)), "userMaskLinked": True, "proportionalScaling": False,
           "layerFXVisible": bool(getattr(one, "styles", None)), "globalAngle": int(s.light), "animationProtection": False}
    box = _box(seen_box(one))
    out.update(bounds=box, boundsNoEffects=box, boundsNoMask=box)
    if one.notes.get("effects"):
        out["layerEffects"] = one.notes["effects"]
    if isinstance(one, Layer):
        if one.text:
            out["textKey"] = text_of(one)
        if one.adjust is not None:
            kind = one.notes.get("type") if isinstance(one.notes.get("type"), dict) else {"_": LAYER_KINDS.get(one.adjust.filter_id, one.adjust.filter_id)}
            out.update(type=Kind(word_of(kind.get("_", ""))), adjustment=[kind])
        elif isinstance(one.notes.get("type"), dict):
            out["adjustment"] = [one.notes["type"]]
        if one.vector is not None and one.vector.content == "smart":
            from core.skin_maker.scripts.ps_smart import looks
            out.update(looks(one))
    if one.mask is not None:
        out.update(userMaskDensity=Unit(100, "percentUnit"), userMaskFeather=Unit(0, "pixelsUnit"))
    return out


def document(s, image) -> dict:
    res, flat = image.resolution[0], s.numbered(image)
    chosen, file, off = s.chosen(image), image.notes.get("file"), s.first(image)
    out = {"_": "document", "title": s.title(image), "documentID": image.id, "itemIndex": s.docs.index(image) + 1 if image in s.docs else 1, "count": len(s.docs), "width": Unit(image.width * 72 / res, "distanceUnit"),
           "height": Unit(image.height * 72 / res, "distanceUnit"), "resolution": Unit(res, "densityUnit"), "depth": image.bits, "mode": Enum("colorSpace", "grayscaleMode" if image.mode == "gray" else "RGBColor"), "numberOfLayers": len(flat) - (1 - off),
           "hasBackgroundLayer": not off, "numberOfChannels": 3 + len(image.channels), "numberOfPaths": len(image.paths), "isDirty": True, "profile": "sRGB IEC61966-2.1", "quickMask": False, "pixelScaleFactor": 1.0,
           "targetLayers": Refs([Step("layer", "index", flat.index(one) + off)] for one in chosen), "targetLayersIDs": Refs([Step("layer", "id", one.id)] for one in chosen), "zoom": Unit(100, "percentUnit"), "selectionVisible": image.selection is not None,
           "visible": True, "format": "Photoshop", "numberOfGuides": len(image.guides)}
    if file:
        out["fileReference"] = FilePath(file)
    if image.selection is not None:
        _there, *box = image.bounds()
        out["selection"] = _box(tuple(box))
    return out


class Refs(list):

    def __init__(self, items=()):
        super().__init__(Ref(one) for one in items)


def application(app) -> dict:
    s = app._studio
    return {"_": "application", "numberOfDocuments": len(s.docs), "foregroundColor": color_of(s.g.ctx["foreground"]), "backgroundColor": color_of(s.g.ctx["background"]), "hostName": "Adobe Photoshop", "tool": Enum(s.tool, "targetEnum"),
            "hostVersion": {"_": "version", "versionMajor": 26, "versionMinor": 0, "versionFix": 0}, "rulerUnits": Enum("rulerUnits", "rulerPixels"), "panelList": [], "hasCustomShape": False, "locale": "en_US", "currentToolOptions":
            {"_": "currentToolOptions", "brush": {"_": "computedBrush", "diameter": _px(s.g.ctx["brush-size"]), "hardness": Unit(s.g.ctx["brush-hardness"] * 100, "percentUnit")}, "opacity": int(s.g.ctx["opacity"] if s.g.ctx["opacity"] > 1 else s.g.ctx["opacity"] * 100)}}


def _channel(s, image, step: Step) -> dict:
    found = s.find_channel(step, image)
    if isinstance(found, Channel):
        return {"_": "channel", "channelName": found.name, "ID": found.id, "itemIndex": 4 + image.channels.index(found), "count": 3 + len(image.channels), "visible": bool(found.visible), "color": color_of(found.color)}
    if found in ("mask", "userMask") and (image.active is None or image.active.mask is None):
        raise ScriptError("This layer has no mask.")
    return {"_": "channel", "channelName": str(found), "itemIndex": ("red", "green", "blue").index(found) + 1 if found in ("red", "green", "blue") else 1, "count": 3 + len(image.channels), "visible": True}


def looks_of(app, ref: Ref) -> dict:
    s, steps = app._studio, [one for one in ref if one.form != "property" or one.value == "selection"]
    wanted = next((str(one.value) for one in ref if one.form == "property" and one.value != "selection"), "")
    thing = steps[0].thing if steps else ref[0].thing if ref else ""
    if thing == "application" or not thing or thing == "property":
        out = application(app)
    elif thing == "document":
        out = document(s, s.find_image(steps[0]))
    elif thing in ("layer", "backgroundLayer", "textLayer", "adjustmentLayer", "layerSection", "contentLayer"):
        image = next((s.find_image(one) for one in steps if one.thing == "document"), None) or s.image()
        flat, at = s.numbered(image), steps[0].value
        if steps[0].form == "index":
            place = at - s.first(image)
            if not 0 <= place < len(flat):
                raise ScriptError(f"There is no layer number {at} in this picture.")
            if flat[place] is None:
                group = next(one for one in flat[place:] if isinstance(one, Group) and _end(flat, one) == place)
                return _some({"_": "layer", "name": "</Layer group>", "itemIndex": place + 1, "layerID": -group.id, "count": len(flat), "visible": bool(group.visible), "layerSection": Enum("layerSectionType", "layerSectionEnd"), "layerKind": 13,
                              "opacity": 255, "mode": Enum("blendMode", "normal"), "background": False, "group": False, "bounds": _box((0, 0, 0, 0)), "parentLayerID": group.parent.id if group.parent is not None else -1}, wanted)
            one = flat[place]
        else:
            found = s.find_layers([x for x in steps if x.thing not in ("document", "application")], image)
            if not found:
                raise ScriptError("No layer is chosen.")
            one = found[-1]
        out = layer(s, one)
    elif thing == "channel":
        if steps[0].value == "selection":
            out = {"_": "channel"}
            if s.image().selection is not None:
                out["selection"] = _box(tuple(s.image().bounds()[1:]))
        else:
            image = next((s.find_image(one) for one in steps if one.thing == "document"), None) or s.image()
            out = _channel(s, image, steps[0])
    elif thing in ("path", "workPath"):
        image = s.image()
        found = next((one for one in image.paths if steps[0].form != "name" or one.name == steps[0].value), None)
        if found is None:
            raise ScriptError("There is no such path.")
        out = {"_": "path", "pathName": found.name, "ID": found.id, "itemIndex": image.paths.index(found) + 1, "count": len(image.paths), "pathContents": path_content(found)}
    elif thing in ("historyState", "snapshot"):
        history = s.history()
        every = history.snapshots if thing == "snapshot" else history.states
        at = steps[0].value - 1 if steps and steps[0].form == "index" else next((i for i, one in enumerate(every) if one.name == steps[0].value), -1) if steps and steps[0].form == "name" else history.at
        if not 0 <= at < len(every):
            raise ScriptError("There is no such state in the history.")
        out = {"_": thing, "name": every[at].name, "itemIndex": at + 1, "count": len(every), "currentHistoryState": thing == "historyState" and at == history.at}
    elif thing in ("action", "actionSet"):
        names = list(dict.fromkeys(g for g, _n, _s in s.sets()))
        of = str(next((x.value for x in steps if x.thing == "actionSet"), ""))
        there = names if thing == "actionSet" else [n for g, n, _s in s.sets() if g == of or not isinstance(next((x.value for x in steps if x.thing == "actionSet"), 0), str)]
        at = steps[0].value - 1 if steps[0].form == "index" else there.index(steps[0].value) if steps[0].value in there else 0
        if not 0 <= at < len(there):
            raise ScriptError("There is no such action.")
        out = {"_": thing, "name": there[at], "itemIndex": at + 1, "count": len(there), "numberOfChildren": len([1 for g, _n, _s in s.sets() if g == there[at]])}
    else:
        raise Missing(f"The script asks Photoshop about “{thing}”, which isn’t available here.")
    return _some(out, wanted)


def _end(flat: list, group) -> int:
    at, open_ = flat.index(group) - 1, 1
    while at >= 0:
        open_ += 1 if isinstance(flat[at], Group) else -1 if flat[at] is None else 0
        if not open_:
            return at
        at -= 1
    return -1


def _some(out: dict, wanted: str) -> dict:
    if not wanted:
        return out
    return {k: v for k, v in out.items() if k == "_" or word_of(k) == word_of(wanted)}


def path_content(path) -> dict:
    subs = [{"_": "subpathListKey", "closedSubpath": bool(closed), "points": [{"_": "pathPoint", "anchor": _spot(p[2:4]), "forward": _spot(p[4:6]), "backward": _spot(p[0:2]), "smooth": False} for p in points]} for points, closed in path.strokes.values()]
    return {"_": "pathClass", "pathComponents": [{"_": "pathComponent", "shapeOperation": Enum("shapeOperation", "xor"), "subpathListKey": subs}]}


def _spot(p) -> dict:
    return {"_": "paint", "horizontal": _px(p[0]), "vertical": _px(p[1])}


_FORMS = {"_id": "id", "_index": "index", "_name": "name", "_property": "property", "_offset": "offset"}


def _step(d: dict) -> Step:
    thing = word_of(str(d["_ref"]))
    for key, form in _FORMS.items():
        if key in d:
            return Step(thing, form, word_of(str(d[key])) if form == "property" else int(d[key]) if form in ("id", "index", "offset") else str(d[key]))
    if "_value" in d:
        kind = word_of(str(d.get("_enum", "ordinal")))
        return Step(thing, "channel" if kind == "channel" else "ordinal", Enum(kind, word_of(str(d["_value"]))))
    return Step(thing, "class")


def value_of(v):
    if isinstance(v, list):
        if v and all(isinstance(one, dict) and "_ref" in one for one in v):
            return Ref(_step(one) for one in v)
        return [value_of(one) for one in v]
    if not isinstance(v, dict):
        return v
    if "_ref" in v:
        return Ref([_step(v)])
    if "_unit" in v:
        return Unit(float(v.get("_value") or 0), word_of(str(v["_unit"])))
    if "_enum" in v:
        return Enum(word_of(str(v["_enum"])), word_of(str(v.get("_value"))))
    if "_path" in v:
        return FilePath(str(v["_path"]))
    if "_class" in v:
        return Kind(word_of(str(v["_class"])))
    out = {}
    for key, one in v.items():
        if key == "_obj":
            out["_"] = word_of(str(one))
        elif key == "_target":
            out["target"] = value_of(one if isinstance(one, list) else [one])
        elif key not in ("_options", "_isCommand"):
            out[word_of(key) if key not in ("to", "from", "with", "using", "at", "in", "as", "by", "name") else key] = value_of(one)
    return out


def plain_of(v):
    if isinstance(v, Ref):
        return [{"_ref": one.thing, **({f"_{one.form}": one.value} if one.form in ("id", "index", "name", "property", "offset") else {"_enum": one.value.kind, "_value": one.value.value} if isinstance(one.value, Enum) else {})} for one in v]
    if isinstance(v, Refs):
        return [one for ref in v for one in plain_of(ref)]
    if isinstance(v, list):
        return [plain_of(one) for one in v]
    if isinstance(v, Enum):
        return {"_enum": v.kind, "_value": v.value}
    if isinstance(v, Unit):
        return {"_unit": v.unit, "_value": float(v)}
    if isinstance(v, FilePath):
        return {"_path": str(v), "_kind": "local"}
    if isinstance(v, Kind):
        return {"_class": str(v)}
    if isinstance(v, dict):
        out = {"_obj": v["_"]} if v.get("_") else {}
        out.update({"_target" if k == "target" else k: plain_of(one) for k, one in v.items() if k != "_"})
        return out
    return v
