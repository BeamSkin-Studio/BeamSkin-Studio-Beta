from __future__ import annotations

import numpy as np

from core.skin_maker.scripts.gimp import Missing
from core.skin_maker.scripts.ps_commands import NOT_NOW, Enum, Ref, Studio, Unit, _heal, does, said
from core.skin_maker.scripts.ps_looks import kind_of
from core.skin_maker.scripts.raster import Channel, Group, Layer, ScriptError, floats, run_all, whole


def _is(s: Studio, what: str) -> bool:
    word, image = what.casefold(), s.doc
    if "open" in word:
        return image is not None
    if image is None:
        return False
    one = image.active
    layers = [x for x in image.layers() if not isinstance(x, Group)]
    known = {
        "landscape": image.width > image.height, "portrait": image.height > image.width, "square": image.width == image.height, "layers": len(layers) > 1 or image.notes.get("background") is None,
        "selection": image.selection is not None, "alpha": bool(image.channels), "unsaved": True, "dirty": True, "changes": True, "rgb": image.mode != "gray", "gray": image.mode == "gray", "cmyk": False, "lab": False, "bitmap": False, "indexed": False,
        "duotone": False, "multichannel": False, "32": False, "thirty": False, "16": image.bits > 8, "sixteen": image.bits > 8, "eight": image.bits == 8, "8": image.bits == 8, "pixels": layers != [], "background": one is not None and one is image.notes.get("background"),
        "locked": bool(getattr(one, "lock_alpha", False) or getattr(one, "lock_position", False)), "mask": getattr(one, "mask", None) is not None, "effect": bool(getattr(one, "styles", None)), "style": bool(getattr(one, "styles", None)),
        "clipping": bool(getattr(one, "clip", False)), "clipped": bool(getattr(one, "clip", False)), "text": bool(getattr(one, "text", None)), "type": bool(getattr(one, "text", None)), "group": isinstance(one, Group), "section": isinstance(one, Group),
        "adjustment": getattr(one, "adjust", None) is not None, "smart": kind_of(one) == 5 if isinstance(one, Layer) else False, "shape": getattr(one, "vector", None) is not None and not getattr(one, "text", None) and kind_of(one) != 5, "vector": getattr(one, "vector", None) is not None, "artboard": False, "3d": False, "video": False,
        "visible": bool(one is not None and one.visible), "pixel": isinstance(one, Layer) and one.adjust is None and not one.text, "empty": isinstance(one, Layer) and not one.px[..., 3].any(),
    }
    found = next((v for k, v in known.items() if k in word), None)
    if found is None:
        raise Missing(f"The action asks for the condition “{what}”, which isn’t known here.")
    return found


@does("conditional")
def _conditional(s: Studio, d: dict):
    what, way = said(d.get("target")), None
    way = d.get("then") if _is(s, str(what)) else d.get("else")
    if isinstance(way, Ref) or isinstance(way, list):
        s.play("play", {"target": way})


def quick_mask(s: Studio, on: bool) -> None:
    image = s.image()
    if on == (s.quick is not None):
        return
    if on:
        full = np.iinfo(image.kind).max
        px = np.full((image.height, image.width), full, image.kind) if image.selection is None else whole(image.selection, image.kind)
        s.quick = s.on = Channel(image, "Quick Mask", px)
        image.select(None)
        return
    made, s.quick, s.on = s.quick, None, "layer"
    plane = floats(made.px)
    image.select(None if plane.min() >= 1 else plane)
    made.gone()


@does("clear clearEvent")
def _clear(s: Studio, d: dict):
    first = s.target(d)[0]
    if first.value == "quickMask":
        return quick_mask(s, False)
    if first.thing in ("guide", "guides"):
        s.image().guides.clear()
        return None
    return s.play("delete", d)


@does("applyComp")
def _apply_comp(s: Studio, d: dict):
    first, comps = s.target(d)[0], s.image().notes.get("comps", [])
    found = next((one for one in comps if one.name == first.value), None) if first.form == "name" else comps[int(first.value) - 1] if first.form == "index" and 0 < int(first.value) <= len(comps) else None
    if found is None:
        raise ScriptError(f"There is no layer comp “{first.value}” in this picture.")
    found.apply()


@does("cafWorkspace")
def _content_aware(s: Studio, d: dict):
    drawable = s.drawable()
    if said(d.get("cafOutput")) in ("cafOutputToNewLayer", "cafOutputToDuplicateLayer"):
        s.play("copyToLayer", {"target": d.get("target")} if d.get("target") else {})
        drawable = s.drawable()
    s.keep(drawable)
    _heal(s, drawable)


@does("3caa3434-cb67-11d1-bc43-0060b0a13dc4 fitImage")
def _fit_image(s: Studio, d: dict):
    image = s.image()
    far = min(s.px(d.get("width"), image.width) / image.width, s.px(d.get("height"), image.height) / image.height)
    if d.get("limit") and far >= 1 or far <= 0:
        return
    s.play("imageSize", {"width": Unit(max(1, round(image.width * far)), "pixelsUnit"), "height": Unit(max(1, round(image.height * far)), "pixelsUnit"), "scaleStyles": True, "interpolation": Enum("interpolationType", "bicubic")})


@does("reverse")
def _reverse(s: Studio, d: dict):
    image, items = s.image(), s.layers_of(d)
    there = image.siblings(items[0])
    if len(items) < 2 or any(one not in there for one in items):
        raise ScriptError(NOT_NOW.format(s.label))
    places = sorted(there.index(one) for one in items)
    for at, one in zip(places, reversed([there[i] for i in places])):
        there[at] = one


_STACK = {
    "mean": lambda v: v.mean(0), "avr": lambda v: v.mean(0), "med": lambda v: np.median(v, 0), "max": lambda v: v.max(0), "min": lambda v: v.min(0), "ran": lambda v: v.max(0) - v.min(0), "sum": lambda v: np.minimum(v.sum(0), 1),
    "std": lambda v: v.std(0), "sta": lambda v: v.std(0), "var": lambda v: v.var(0), "ent": lambda v: np.clip(-np.where(v > 0, v * np.log2(np.maximum(v, 1e-9)), 0).sum(0) / len(v), 0, 1),
    "ske": lambda v: np.clip(((v - v.mean(0)) ** 3).mean(0) / np.maximum(v.std(0), 1e-4) ** 3, 0, 1), "kur": lambda v: np.clip(((v - v.mean(0)) ** 4).mean(0) / np.maximum(v.var(0), 1e-6) ** 2 / 10, 0, 1),
}


@does("applyImageStackPluginRenderer")
def _stack_mode(s: Studio, d: dict):
    layer, image = s.layer(), s.image()
    parts = layer.notes.get("stack")
    if not parts:
        raise ScriptError("The stack mode needs a smart object that was made of several layers.")
    words = [str(d.get("imageStackPlugin", "")).casefold()[:3], *(x for x in (str(d.get("name", "")).casefold()[:4], str(d.get("name", "")).casefold()[:3]))]
    how = next((_STACK[x] for x in words if x in _STACK), None)
    if how is None:
        raise Missing(f"The stack mode “{d.get('name') or d.get('imageStackPlugin')}” isn’t available here.")
    made = np.zeros((image.height, image.width, 4), image.kind)

    def some(top: int):
        rows = slice(top, min(image.height, top + 64))
        planes = np.zeros((len(parts), rows.stop - rows.start, image.width, 4), np.float32)
        for plane, (px, x, y) in zip(planes, parts):
            y0, y1, x0, x1 = max(rows.start, y), min(rows.stop, y + px.shape[0]), max(0, x), min(image.width, x + px.shape[1])
            if y1 > y0 and x1 > x0:
                plane[y0 - rows.start:y1 - rows.start, x0:x1] = floats(px[y0 - y:y1 - y, x0 - x:x1 - x])
        out = how(planes)
        out[..., 3] = planes[..., 3].max(0)
        made[rows] = whole(np.clip(out, 0, 1), made.dtype)
    run_all(some, range(0, image.height, 64), cancelled=s.world.cancelled)
    s.world.look()
    s.keep(layer)
    layer.px, layer.x, layer.y = made, 0, 0
    layer.touched()
