from __future__ import annotations

import io
import math
import os
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import QRect

from core.skin_maker import depth
from core.skin_maker.islands import Panels
from core.skin_maker.tiles import MAX_SIDE, TILE, Surface, premultiplied

MAIN, SECOND = "main", "second"
_SKIN_CAP, _STOCK_CAP = 2048, 512


@dataclass
class Scene:
    model: object
    vertices: np.ndarray
    parts: list = field(default_factory=list)
    materials: list = field(default_factory=list)
    textures: list = field(default_factory=list)
    paints: list = field(default_factory=list)
    visible: set = field(default_factory=set)
    slots: tuple = (MAIN,)
    skin_uv: int = 1
    shapes: dict = field(default_factory=dict)


def configurations(carid: str, variant: str = "") -> list:
    from core.model_preview import configs
    return configs.for_variant(configs.list_configs(carid), carid, variant)


def first_configuration(entries: list, carid: str, variant: str = ""):
    from core.model_preview import configs
    if variant:
        own = configs.with_body_of(entries, carid, variant)
        if own is not None:
            return own
        key = variant.casefold()
        named = [e for e in entries if key in e.stem.casefold()]
        if named:
            return named[0]
    return next((e for e in entries if e.is_default), entries[0] if entries else None)


def two_skins(carid: str, variant: str) -> bool:
    from core.config import is_single_layer_variant
    return bool(variant) and not is_single_layer_variant(carid, variant)


def _load_texture(vfs, vpath: str, cap: int) -> Optional[np.ndarray]:
    from PIL import Image
    from core.model_preview import dds_compat, png_pixels
    try:
        data = vfs.read(vpath)
        made = (png_pixels if bytes(data[:4]) == b"\x89PNG" else dds_compat).load_rgba(data, cap)
        if made is None:
            image = dds_compat.open_image(bytes(data))
            image.thumbnail((cap, cap), Image.Resampling.LANCZOS)
            made = np.asarray(image.convert("RGBA"))
        return np.ascontiguousarray(made)
    except Exception as e:
        print(f"[WARNING] skin_maker: texture {vpath}: {type(e).__name__}: {e}")
        return None


def _material_entry(loaded, key: str, slot: Optional[str], use: Callable) -> dict:
    from core.model_preview import bng_material as bm
    from core.model_preview.skin_template import SKIN_VPATH, VARIANT_VPATH
    material = loaded.material
    layers = []
    for layer in material.layers[:2]:
        def texture(kind, layer=layer):
            vpath = layer.maps.get(kind)
            if vpath in (SKIN_VPATH, VARIANT_VPATH) or not vpath:
                return None
            return {"id": use(vpath, _SKIN_CAP if slot else _STOCK_CAP), "uv": int(bool(layer.uv1 & (1 << kind)))}
        layers.append({
            "color": list(layer.base_color), "opacity": layer.opacity, "roughness": layer.roughness,
            "metallic": layer.metallic, "coat": layer.clear_coat, "coat_roughness": layer.clear_coat_roughness,
            "skin": layer.maps.get(bm.BASECOLOR) in (SKIN_VPATH, VARIANT_VPATH),
            "painted": bool(layer.flags & bm.FLAG_INSTANCE_BASECOLOR),
            "base": texture(bm.BASECOLOR), "mask": texture(bm.OPACITY), "palette": texture(bm.PALETTE),
        })
    first = material.layers[0]

    def surface(kind):
        vpath = first.maps.get(kind)
        return {"id": use(vpath, _SKIN_CAP if slot and kind == bm.NORMAL else 1024 if slot else _STOCK_CAP),
                "uv": int(bool(first.uv1 & (1 << kind)))} if vpath else None
    return {"key": key, "slot": slot, "layers": layers, "normal": surface(bm.NORMAL), "ao": surface(bm.AO),
            "roughness": surface(bm.ROUGHNESS), "metallic": surface(bm.METALLIC),
            "blend": bool(material.translucent), "cutout": material.alpha_ref if material.alpha_test else 0.0,
            "both_sides": bool(material.double_sided)}


def _glass(name: str) -> bool:
    low = name.lower()
    return any(word in low for word in ("glass", "window", "windshield", "windscreen"))


def load_scene(carid: str, variant: str = "", entry=None, cancelled: Callable = lambda: False) -> Optional[Scene]:
    import dataclasses
    from core.model_preview import bng_material as bm
    from core.model_preview import configs, skin_template
    from core.model_preview.gc_pause import gc_paused
    from core.model_preview.group_visibility import auto_visible_group_names
    from core.model_preview.sources import collect_sources, load_source
    from core.skin_shape import shape_of_layout, shape_of_skins, template_uv_set
    from core.uv_exporter.config_mesh import template_skin_bases

    sources = collect_sources(carid, (), variant)
    if not sources:
        raise FileNotFoundError(f"No model was found for '{carid}'.")
    source, chosen = sources[0], None
    if entry is not None:
        chosen = configs.read_config(entry)
        roots = tuple(dict.fromkeys(tuple(source.extra_roots) + tuple(configs.roots_for(entry))))
        source = dataclasses.replace(source, extra_roots=roots)
    with gc_paused():
        model = load_source(source, 1, chosen, variant=variant)
    if cancelled():
        return None

    bases = template_skin_bases(carid, variant) or {m.casefold() for m in (model.skin_materials or ())}
    second = {m.casefold() for m in model.variant_skin_materials} if two_skins(carid, variant) else set()
    skin_uv = template_uv_set(carid, variant)
    visible = auto_visible_group_names(model.groups)
    drawn = [g for g in model.groups if g.name in visible and g.count >= 3 and "invisible" not in g.material.lower()]

    def slot_of(group) -> Optional[str]:
        key = group.material.casefold()
        if key not in bases and key not in second or not group.has_uv or (skin_uv and group.uv_fallback):
            return None
        return SECOND if key in second else MAIN
    drawn.sort(key=lambda g: (slot_of(g) is None, g.material.casefold()))
    vfs = model.material_vfs
    wanted: dict = {}

    def use(vpath, cap):
        number, old = wanted.get(vpath, (len(wanted), 0))
        wanted[vpath] = (number, max(cap, old))
        return number
    stock = bm.load_materials(model.material_defs, vfs, lambda vpath: vpath) if vfs is not None else {}
    stock = {str(key).casefold(): value for key, value in stock.items()}
    templates = {}
    if vfs is not None:
        dirs = skin_template.template_dirs(carid, variant)
        templates = skin_template.template_materials(
            dirs, carid, vfs, lambda vpath: vpath, second, dirs[1] if variant and len(dirs) > 1 else None)

    scene = Scene(model, np.empty((0, 10), np.float32), visible=visible, skin_uv=skin_uv)
    numbers: dict = {}
    pieces, at = [], 0
    for group in drawn:
        slot, key = slot_of(group), group.material.casefold()
        if (key, slot) not in numbers:
            numbers[(key, slot)] = len(scene.materials)
            loaded = templates.get(key) if slot else None
            if loaded is None:
                loaded = stock.get(key)
            if loaded is not None and loaded.material.layers:
                made = _material_entry(loaded, group.material, slot, use)
            else:
                made = {"key": group.material, "slot": slot, "layers": [], "blend": _glass(group.name), "cutout": 0.0,
                        "both_sides": False, "normal": None, "ao": None, "roughness": None, "metallic": None}
            if slot and not any(layer["skin"] for layer in made["layers"]):
                made["layers"] = made["layers"][:1] + [{
                    "color": [1, 1, 1], "opacity": 1, "roughness": 0.15, "metallic": 0, "coat": 1,
                    "coat_roughness": 0.05, "skin": True, "painted": False, "base": None, "mask": None,
                    "palette": None}]
            made["glass"] = made["blend"] and _glass(f"{group.name} {group.material}")
            scene.materials.append(made)
        skin_columns = [8, 9] if slot and not skin_uv else [10, 11]
        pieces.append(model.vertices[group.first:group.first + group.count][:, [0, 1, 2, 3, 4, 5, 8, 9, *skin_columns]])
        scene.parts.append({"name": group.name, "node": group.node, "first": at, "count": group.count,
                            "material": numbers[(key, slot)], "skin": slot is not None})
        at += group.count
    if not pieces:
        raise ValueError(f"'{carid}' has no parts to show.")
    scene.vertices = np.nan_to_num(np.concatenate(pieces).astype(np.float32, copy=False))
    if second:
        scene.slots = (MAIN, SECOND)
    for slot, keys in ((MAIN, bases - second), (SECOND, second)):
        names = {group.name for group in drawn if slot_of(group) == slot}
        scene.shapes[slot] = shape_of_skins(carid, keys) or shape_of_layout(model, names, skin_uv)
    if cancelled():
        return None

    colors = {vpath: False for vpath in wanted}
    for table in (stock, templates):
        for loaded in table.values():
            for vpath in set(loaded.images) & set(wanted):
                colors[vpath] = colors[vpath] or bool(loaded.srgb.get(vpath))
    with ThreadPoolExecutor(max(2, min(8, (os.cpu_count() or 4) - 2)), thread_name_prefix="live-tex") as pool:
        made = list(pool.map(lambda item: None if cancelled() else _load_texture(vfs, item[0], item[1][1]),
                             wanted.items()))
    if cancelled():
        return None
    for (vpath, _), texels in zip(wanted.items(), made):
        if texels is None:
            scene.textures.append(None)
        else:
            scene.textures.append((texels.shape[1], texels.shape[0], texels.tobytes(), colors[vpath]))
    paints = ()
    if vfs is not None:
        try:
            paints = bm.default_paints(vfs, carid, entry.stem if entry is not None else "")
        except Exception as e:
            print(f"[WARNING] skin_maker: paints of {carid}: {type(e).__name__}: {e}")
    paints = list(paints or model.paints or (bm.DEFAULT_PAINT,))
    while len(paints) < 3:
        paints.append(paints[0])
    scene.paints = [{"color": list(p.base_color), "metallic": p.metallic, "roughness": p.roughness,
                     "coat": p.clearcoat, "coat_roughness": p.clearcoat_roughness, "name": p.name} for p in paints[:3]]
    return scene


@dataclass
class Template:
    label: str
    read: Callable


_UV_NAME = re.compile(r"(?<!s)uv(?!\d$)", re.IGNORECASE)


def is_template(name: str) -> bool:
    stem, ext = os.path.splitext(os.path.basename(name))
    return (ext.lower() in (".png", ".jpg", ".jpeg") and bool(_UV_NAME.search(stem))
            and not re.search(r"\.(color|data|normal)$|palette", stem, re.IGNORECASE))


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def templates(carid: str, variant: str = "", slot: str = MAIN) -> list:
    from core.model_preview.variants import added_mod_roots, default_roots
    from core.model_preview.vehicle_fs import VehicleFS
    from core.settings import get_vehicle_previews_dir
    found = []
    folder = os.path.join(get_vehicle_previews_dir(), carid)
    if os.path.isdir(folder):
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if is_template(name) and os.path.isfile(path):
                found.append((name, name, lambda path=path: open(path, "rb").read()))
    try:
        vfs = VehicleFS(default_roots(carid, extra_roots=added_mod_roots(carid)))
        wanted = _squash(variant)
        for prefix in (f"vehicles/{carid}/", "vehicles/common/"):
            for ext in (".png", ".jpg", ".jpeg"):
                for vpath in vfs.files(prefix, ext):
                    if not is_template(vpath):
                        continue
                    if prefix.endswith("common/") and not (
                            f"/{carid}/" in vpath.lower() or wanted and wanted in _squash(vpath)):
                        continue
                    found.append((vpath, os.path.basename(vpath), lambda vpath=vpath: bytes(vfs.read(vpath))))
    except Exception as e:
        print(f"[WARNING] skin_maker: UV templates of {carid}: {type(e).__name__}: {e}")
    key = _squash(variant)
    own_body = bool(key) and (slot == SECOND or not two_skins(carid, variant))

    def rank(item):
        path, name, _read = item
        flat = _squash(path)
        fits = key in flat if key else False
        return (fits is not own_body if key else 0, _squash(carid) not in _squash(name), path.count("/"), len(name), name)
    out, seen = [], set()
    for _path, name, read in sorted(found, key=rank):
        if name.lower() not in seen:
            seen.add(name.lower())
            out.append(Template(name, read))
    return out


def best_first(found: list, scene: Scene, slot: str = MAIN) -> list:
    if len(found) < 2:
        return found
    from PIL import Image
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QPolygonF
    from core.skin_maker.tiles import painting
    side = 256
    covered = np.zeros((side, side, 4), np.uint8)
    with painting(covered) as painter:
        painter.setPen(QColor(255, 255, 255))
        painter.setBrush(QColor(255, 255, 255))
        for part in scene.parts:
            if part["skin"] and scene.materials[part["material"]]["slot"] == slot:
                uv = scene.vertices[part["first"]:part["first"] + part["count"] // 3 * 3, 8:10].reshape(-1, 3, 2) * side
                for a, b, c in uv.tolist():
                    painter.drawPolygon(QPolygonF([QPointF(a[0], side - a[1]), QPointF(b[0], side - b[1]),
                                                   QPointF(c[0], side - c[1])]))
    covered = covered[..., 3] > 127

    def fit(template) -> float:
        try:
            image, solid, light = _opened(template.read())
            image.thumbnail((2048, 2048), Image.Resampling.BOX)
            texels = _only_lines(np.asarray(image), solid, light)
            image = Image.fromarray(np.ascontiguousarray(texels[..., 3])).resize((side, side), Image.Resampling.BOX)
            drawn = np.asarray(image) > 24
            return float((drawn & covered).sum() / max(1, drawn.sum()))
        except Exception as e:
            print(f"[WARNING] skin_maker: template {template.label}: {type(e).__name__}: {e}")
            return -1.0
    with ThreadPoolExecutor(4, thread_name_prefix="live-uv") as pool:
        fits = list(pool.map(fit, found[:6]))
    best = max(range(len(fits)), key=fits.__getitem__)
    if fits[best] < fits[0] + 0.1:
        return found
    return [found[best]] + [t for t in found if t is not found[best]]


def _opened(data: bytes):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    image = Image.open(io.BytesIO(data))
    if max(image.size) > MAX_SIDE:
        raise ValueError(f"{image.size[0]} x {image.size[1]} is too large")
    image = image.convert("RGBA")
    solid = image.getextrema()[3][0] == 255
    corners = [image.getpixel((x, y))[:3] for x in (0, image.width - 1) for y in (0, image.height - 1)]
    return image, solid, bool(np.mean(corners) > 160)


def _only_lines(rgba: np.ndarray, solid: bool, light: bool) -> np.ndarray:
    if not solid:
        return premultiplied(rgba)
    out, rgb = np.empty_like(rgba), rgba[..., 2::-1]
    if light:
        low = rgb.min(-1)
        out[..., :3], out[..., 3] = rgb - low[..., None], 255 - low
    else:
        out[..., :3], out[..., 3] = rgb, rgb.max(-1)
    return out


def template_picture(data: bytes) -> Surface:
    image, solid, light = _opened(data)
    out = Surface(*image.size)
    for y in range(0, image.height, TILE):
        rows = np.asarray(image.crop((0, y, image.width, min(image.height, y + TILE))))
        out.write(_only_lines(rows, solid, light), 0, y)
    return out


def panels(scene: Scene, slot: str = MAIN) -> Panels:
    uv, mesh, names = [np.empty((0, 3, 2), np.float32)], [np.empty(0, int)], {}
    for part in scene.parts:
        if part["skin"] and part["count"] >= 3 and scene.materials[part["material"]]["slot"] == slot:
            made = scene.vertices[part["first"]:part["first"] + part["count"] // 3 * 3, 8:10].reshape(-1, 3, 2).astype(np.float64)
            uv.append(made)
            mesh.append(np.full(len(made), names.setdefault(part["node"], len(names))))
    uv, mesh = np.concatenate(uv), np.concatenate(mesh)
    uv[..., 1] = 1 - uv[..., 1]
    uv -= np.floor(uv.min(1, keepdims=True) + 1e-6)
    inside = uv.max((1, 2)) <= 1.001
    return Panels(uv[inside], mesh[inside])


def shows(picture: Surface, lines: tuple) -> bool:
    edges = np.concatenate(lines)
    if not len(edges):
        return False
    longest = np.argsort(-np.abs(edges[:, 2:] - edges[:, :2]).sum(1))[:4000]
    spots = np.concatenate([edges[longest, :2] * (1 - t) + edges[longest, 2:] * t for t in (0.3, 0.5, 0.7)])
    level = max(0, math.ceil(math.log2(max(picture.width, picture.height) / 4096)))
    width, height = picture.size_at(level)
    alpha = depth.as_bytes(picture.read(QRect(0, 0, width, height), level))[..., 3]
    x, y = (spots[:, 0] * width).astype(int).clip(1, width - 2), (spots[:, 1] * height).astype(int).clip(1, height - 2)
    near = np.max([alpha[y + dy, x + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1)], 0)
    return bool((near > 100).mean() > 0.75)


def drawn_template(scene: Scene, width: int, height: int, slot: str = MAIN) -> Surface:
    from core.skin_maker.tiles import from_pixels, pixels_of
    from core.uv_exporter.config_mesh import preview_to_uvmesh
    from core.uv_exporter.rasterizer import RenderOptions, render_uv_template
    mesh = preview_to_uvmesh(scene.model, scene.skin_uv)
    names = {p["name"] for p in scene.parts
             if p["skin"] and scene.materials[p["material"]]["slot"] == slot}
    scale = max(width, height) / 4096
    image = render_uv_template(mesh, RenderOptions(
        width=width, height=height, line_width=max(1.0, scale), boundary_line_width=max(1.5, 2 * scale),
        line_color=(255, 255, 255, 150), boundary_line_color=(255, 255, 255, 255), included_group_names=names,
        hide_quad_diagonals=True))
    return from_pixels(pixels_of(image))
