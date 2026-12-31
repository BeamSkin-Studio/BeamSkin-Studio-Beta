from __future__ import annotations

import colorsys
import json
import os
import re
import threading
from dataclasses import dataclass

from core import testing

_VERSION = "1"


@dataclass(frozen=True)
class Kind:
    key: str
    title: str
    right: str


KINDS = (
    Kind("picture", "Picture", "Coloured squares with letters all over the body. The box of a truck has pale ones."),
    Kind("colors", "Colorable", "Stripes in the three paint colours: orange, green and violet."),
    Kind("layer", "Extra layer", "A grey body with round, shiny, coloured spots."),
    Kind("windows", "Windows", "A grey body, and yellow and black stripes on all windows, not on lamps."),
    Kind("glow", "Glow", "A dark body with glowing stripes, orange and nearly white blue."),
)
BY_KEY = {kind.key: kind for kind in KINDS}


@dataclass(frozen=True)
class Body:
    carid: str
    suffix: str
    name: str
    from_mod: bool = False

    @property
    def key(self) -> str:
        return f"{self.carid}:{self.suffix}" if self.suffix else self.carid

    @property
    def two_textures(self) -> bool:
        from core.config import is_single_layer_variant
        return bool(self.suffix) and not is_single_layer_variant(self.carid, self.suffix)


def bodies() -> list:
    from core.config import get_rebadges_for
    from gui.components.navigation import _get_vehicle_variants
    from gui.state import state
    from utils.file_ops import load_added_variants_json
    found, variants = [], load_added_variants_json()
    for carid, name in {**state.vehicle_ids, **state.added_vehicles}.items():
        def added(suffix: str) -> bool:
            return carid in state.added_vehicles or f"{carid}__{suffix.lower()}" in variants
        found += [Body(carid, suffix, f"{name} ({label})" if suffix else name, added(suffix)) for suffix, label in _get_vehicle_variants(carid)]
        found += [Body(carid, suffix, own, added(suffix)) for suffix, own in get_rebadges_for(carid).items()]
    return sorted(found, key=lambda body: body.name.casefold())


def _font(size: int):
    from PIL import ImageFont
    for name in ("arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _squares(width: int, height: int, second: bool):
    from PIL import Image, ImageDraw
    picture = Image.new("RGB", (width, height))
    draw, side = ImageDraw.Draw(picture), 128
    font = _font(58)
    for row in range(height // side):
        for column in range(width // side):
            hue = column / (width // side)
            bright = (row + column) % 2
            rgb = colorsys.hsv_to_rgb(hue, 0.35 if second else 0.95, (0.95 if bright else 0.8) if second else (1.0 if bright else 0.7))
            x, y = column * side, row * side
            draw.rectangle((x, y, x + side - 1, y + side - 1), tuple(int(c * 255) for c in rgb))
            draw.text((x + side // 2, y + side // 2), f"{chr(65 + column)}{row + 1}", (20, 20, 20) if second or bright else (255, 255, 255),
                      font=font, anchor="mm")
    return picture


def _stripes(width: int, height: int, colors, wide: int, slanted: bool = False):
    import numpy as np
    from PIL import Image
    y, x = np.mgrid[0:height, 0:width]
    number = ((x + y if slanted else x) // wide) % len(colors)
    return Image.fromarray(np.array(colors, np.uint8)[number])


def _spots(width: int, height: int, step: int = 256):
    import numpy as np
    from PIL import Image
    y, x = np.mgrid[0:height, 0:width]
    inside = (x % step - step / 2) ** 2 + (y % step - step / 2) ** 2 < (step * 0.36) ** 2
    return Image.fromarray((inside * 255).astype(np.uint8)).convert("RGB")


def _make(name: str, width: int, height: int):
    from PIL import Image
    small = width // 2, height // 2
    if name in ("squares", "squares2"):
        return _squares(width, height, name == "squares2")
    if name == "paint_zones":
        return _stripes(*small, ((255, 0, 0), (0, 255, 0), (0, 0, 255)), 64)
    if name == "white":
        return Image.new("RGB", small, (255, 255, 255))
    if name == "grey":
        return Image.new("RGB", small, (110, 110, 115))
    if name == "dark":
        return Image.new("RGB", small, (18, 18, 22))
    if name == "spots":
        return _spots(*small, step=128)
    if name == "warning":
        return _stripes(*small, ((250, 210, 0), (15, 15, 15)), 32, slanted=True)
    if name == "glow":
        return _stripes(*small, ((0, 220, 255), (0, 0, 0), (0, 0, 0), (0, 0, 0), (255, 60, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0)), 32)
    raise KeyError(name)


_making = threading.Lock()


def texture(name: str, shape: float) -> str:
    import numpy as np
    from core.skin_maker import dds
    stem, ext = os.path.splitext(name)
    width, height = (2048, max(256, int(2048 / shape))) if shape >= 1 else (max(256, int(2048 * shape)), 2048)
    path = os.path.join(testing.folder("textures"), f"{stem}_{width}x{height}_v{_VERSION}{ext}")
    with _making:
        if not os.path.exists(path):
            picture = _make(stem, width, height)
            partial = f"{path}.partial{ext}"
            if ext == ".dds":
                texels = np.dstack([np.asarray(picture), np.full((picture.height, picture.width), 255, np.uint8)])
                dds.write(partial, picture.width, picture.height, lambda top, count: texels[top:top + count], dds.BC1, premultiplied=False)
            else:
                picture.save(partial)
            os.replace(partial, path)
    return path


def shape_of(body: Body) -> float:
    from core.skin_shape import shape_of_skins, texture_bases
    try:
        return shape_of_skins(body.carid, texture_bases(body.carid, body.suffix)) or 2.0
    except Exception as e:
        print(f"[WARNING] testing: the shape of {body.key}: {type(e).__name__}: {e}")
        return 2.0


_PAINTS = [{"baseColor": color, "metallic": 0.1, "roughness": 0.35, "clearcoat": 0.6, "clearcoatRoughness": 0.05}
           for color in ([1.0, 0.35, 0.0, 1.2], [0.0, 0.6, 0.15, 1.2], [0.45, 0.05, 0.9, 1.2])]


def _template(carid: str, suffix: str) -> tuple:
    from core.settings import find_template_dir
    folder, slots, materials = find_template_dir(carid, suffix), set(), set()
    for root, _folders, names in os.walk(folder):
        for name in names:
            if name.lower().endswith((".jbeam", ".json")):
                with open(os.path.join(root, name), encoding="utf-8", errors="replace") as f:
                    text = f.read()
                slots |= set(re.findall(r'"slotType"\s*:\s*"([^"]+)"', text))
                materials |= {one.partition(".skin")[0].lower() for one in re.findall(r'"mapTo"\s*:\s*"([^"]+)"', text)}
    return slots, materials


def only_here(body: Body) -> tuple:
    if not body.suffix:
        return set(), set()
    mine, normal = _template(body.carid, body.suffix), _template(body.carid, "")
    return mine[0] - normal[0], mine[1] - normal[1]


def _with_windows(entry, entries: list, carid: str):
    from core.model_preview import configs
    from core.model_preview.jbeam_reader import build_part_index
    from core.model_preview.placement import resolve_parts
    from core.model_preview.variants import chosen_from_pc, default_roots
    from core.model_preview.vehicle_fs import VehicleFS
    from core.window_parts import find_glass_parts
    from core.window_targets import discover_window_mesh_targets
    vfs = VehicleFS(default_roots(carid, extra_roots=configs._registered_roots(carid)))
    try:
        windows = set(find_glass_parts(vfs, carid, {t["node_name"] for t in discover_window_mesh_targets(carid) if t["listed"]}))

        def count(e) -> int:
            parts = (configs._json(configs._read(e.root, e.vpath)) or {}).get("parts") or {}
            return len(windows.intersection(part for part in parts.values() if isinstance(part, str)))
        if not windows or count(entry):
            return entry
        chosen = chosen_from_pc(configs._json(configs._read(entry.root, entry.vpath)) or {}) or {}
        on_it, _missing = resolve_parts(build_part_index(vfs, carid), chosen, chosen.get("__main", ""))
        return entry if windows.intersection(name.partition("#")[0] for name in on_it) else max(entries, key=count)
    finally:
        vfs.close()


def configuration(body: Body, kind: str = "") -> dict:
    from core.model_preview import configs
    from core.model_preview.variants import default_chosen_parts, default_roots
    from core.model_preview.vehicle_fs import VehicleFS
    registered = {os.path.normcase(os.path.abspath(root)) for root in configs._registered_roots(body.carid)}
    entries = [e for e in configs.list_configs(body.carid) if e.origin == configs.VANILLA
               or e.origin == configs.MOD and os.path.normcase(os.path.abspath(e.root)) in registered]
    entry = configs.with_body_of(entries, body.carid, body.suffix) if body.suffix else None
    if entry is None:
        kept = configs.for_variant(entries, body.carid, body.suffix)
        if len(body.suffix) > 2:
            entry = min((e for e in kept if body.suffix.casefold() in e.stem.casefold()), key=lambda e: (len(e.stem), e.stem), default=None)
        slots = only_here(body)[0] if entry is None else ()
        if slots:
            entry = min((e for e in entries if slots & {key.strip("/").rpartition("/")[2] for key in
                                                        (configs._json(configs._read(e.root, e.vpath)) or {}).get("parts") or ()}),
                        key=lambda e: (len(e.stem), e.stem), default=None)
        if entry is None and body.suffix and len(kept) == len(entries):
            vfs = VehicleFS(default_roots(body.carid, extra_roots=configs._registered_roots(body.carid)))
            try:
                found = default_chosen_parts(vfs, body.carid, body.suffix)
            finally:
                vfs.close()
            entry = next((e for e in entries if found and e.stem.casefold() == found[0].casefold()), None)
        entry = entry or next((e for e in kept if e.is_default), None) or next(iter(kept), None)
        if entry and kind == "windows" and not body.suffix:
            entry = _with_windows(entry, kept, body.carid)
    if entry is None:
        raise FileNotFoundError(f"no configuration of {body.key} in the game or its mod")
    data = configs._json(configs._read(entry.root, entry.vpath))
    if not isinstance(data, dict):
        raise ValueError(f"{entry.vpath} cannot be read")
    if not isinstance(data.get("parts"), dict):
        data = {"format": 2, "parts": {k: v for k, v in data.items() if isinstance(v, str)}, "vars": {}}
    return {**data, "paints": _PAINTS, "licenseName": "TEST"}


def _with_second(skin: dict, body: Body, *keys: str) -> dict:
    if body.two_textures:
        for key in keys:
            skin[f"{key}_2"] = skin[key]
    return skin


def make(body: Body, kind: str, config_file: str, picture_file: str) -> dict:
    shape = shape_of(body)

    def tex(name):
        return texture(name, shape)
    title = BY_KEY[kind].title
    if kind == "colors":
        skin = _with_second({"is_colorable": True, "data_map_path": tex("white.png"), "color_map_path": tex("paint_zones.png")},
                            body, "data_map_path", "color_map_path")
    else:
        base = {"picture": "squares.dds", "layer": "grey.dds", "windows": "grey.dds", "glow": "dark.dds"}[kind]
        skin = _with_second({"is_colorable": False, "dds_path": tex(base)}, body, "dds_path")
        if kind == "picture" and body.two_textures:
            skin["dds_path_2"] = tex("squares2.dds")
        elif kind == "layer":
            layer = {"name": "Spots", "dds_path": tex("squares.dds"), "opacity_map_path": tex("spots.png"),
                     "metallic_factor": 0.9, "roughness_factor": 0.15}
            skin["custom_layers"] = [_with_second(layer, body, "dds_path", "opacity_map_path")]
        elif kind == "windows":
            skin["custom_layers"] = [{"name": "Windows", "dds_path": tex("warning.dds"), "opacity_map_path": tex("white.png"),
                                      "apply_to_glass": True}]
        elif kind == "glow":
            skin.update(_with_second({"emissive_dds_path": tex("glow.dds")}, body, "emissive_dds_path"), glow_strength=10, glow_steady=True, glow_paint_color=False)
    skin["name"] = f"Test {title} {body.suffix}".strip()
    skin["config_data"] = {"config_type": "Custom", "config_name": skin["name"], "pc_file_path": config_file, "jpg_file_path": picture_file}
    return skin


def adapted(skin: dict, body: Body) -> dict:
    skin = json.loads(json.dumps(skin))
    skin.pop("config_data", None)
    skin["custom_layers"] = [layer for layer in skin.get("custom_layers", []) if not layer.get("glass_target")]
    twice = ("dds_path", "data_map_path", "color_map_path", "emissive_dds_path", "opacity_map_path", "normal_map_path",
             "roughness_map_path", "metallic_map_path", "opacity_detail_map_path", "roughness_detail_map_path", "metallic_detail_map_path")
    for part in (skin, *skin["custom_layers"]):
        for key in twice:
            if not body.two_textures or part.get("apply_to_glass"):
                part.pop(f"{key}_2", None)
            elif part.get(key) and not part.get(f"{key}_2"):
                part[f"{key}_2"] = part[key]
    if not skin["custom_layers"]:
        del skin["custom_layers"]
    return skin
