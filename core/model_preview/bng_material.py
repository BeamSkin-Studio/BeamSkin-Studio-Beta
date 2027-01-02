from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from typing import Callable, Optional

from .jbeam_reader import decode_bytes, parse_loose_json

MAX_LAYERS = 4

OPACITY, NORMAL, BASECOLOR, METALLIC, ROUGHNESS, AO, EMISSIVE, BASECOLOR_DETAIL, NORMAL_DETAIL, \
    PALETTE, CLEARCOAT, CLEARCOAT_ROUGHNESS, METALLIC_DETAIL, ROUGHNESS_DETAIL, AO_DETAIL, OPACITY_DETAIL = range(16)
MAP_COUNT = 16

_MAP_KEYS = {
    OPACITY: (("opacityMap",), "opacityMapUseUV"),
    NORMAL: (("normalMap", "bumpMap"), "normalMapUseUV"),
    BASECOLOR: (("baseColorMap", "colorMap", "diffuseMap"), "diffuseMapUseUV"),
    METALLIC: (("metallicMap",), "metallicMapUseUV"),
    ROUGHNESS: (("roughnessMap",), "roughnessMapUseUV"),
    AO: (("ambientOcclusionMap", "aoMap"), "ambientOcclusionMapUseUV"),
    EMISSIVE: (("emissiveMap",), "emissiveMapUseUV"),
    BASECOLOR_DETAIL: (("detailMap", "baseColorDetailMap"), "detailMapUseUV"),
    NORMAL_DETAIL: (("detailNormalMap", "normalDetailMap"), "normalDetailMapUseUV"),
    PALETTE: (("colorPaletteMap",), "colorPaletteMapUseUV"),
    CLEARCOAT: (("clearCoatMap",), "clearCoatMapUseUV"),
    CLEARCOAT_ROUGHNESS: (("clearCoatRoughnessMap",), "clearCoatMapUseUV"),
    METALLIC_DETAIL: (("metallicDetailMap",), "detailMapUseUV"),
    ROUGHNESS_DETAIL: (("roughnessDetailMap",), "detailMapUseUV"),
    AO_DETAIL: (("ambientOcclusionDetailMap", "aoDetailMap"), "detailMapUseUV"),
    OPACITY_DETAIL: (("opacityDetailMap",), "opacityDetailMapUseUV"),
}
_UV_ALIASES = {"diffuseMapUseUV": ("baseColorMapUseUV", "colorMapUseUV")}

COLOR_MAPS = frozenset({BASECOLOR, EMISSIVE, BASECOLOR_DETAIL, PALETTE})

VALUE_MAPS = frozenset({OPACITY, METALLIC, ROUGHNESS, AO, CLEARCOAT, CLEARCOAT_ROUGHNESS, METALLIC_DETAIL,
                        ROUGHNESS_DETAIL, AO_DETAIL, OPACITY_DETAIL})

NITS_TO_SCENE = 3.14159265 / 5000.0

FLAG_INSTANCE_BASECOLOR = 1 << 0
FLAG_PALETTE_BASECOLOR = 1 << 1
FLAG_PALETTE_ROUGHNESS = 1 << 2
FLAG_PALETTE_METALLIC = 1 << 3
FLAG_PALETTE_CLEARCOAT = 1 << 4
FLAG_PALETTE_CLEARCOAT_ROUGHNESS = 1 << 5
FLAG_INSTANCE_EMISSIVE = 1 << 6
FLAG_VERTEX_COLOR = 1 << 7


def _f(value, default: float) -> float:
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.split()[0])
        except (ValueError, IndexError):
            return default
    return default


def _vec(value, n: int, default: tuple) -> tuple:
    if isinstance(value, str):
        value = value.split()
    if isinstance(value, (list, tuple)) and len(value) >= min(n, 3):
        out = []
        for i in range(n):
            out.append(_f(value[i], default[i]) if i < len(value) else default[i])
        return tuple(out)
    return default


def _flag(stage: dict, key: str, default: bool) -> bool:
    value = stage.get(key)
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes")
    return bool(value)


@dataclass
class Layer:
    base_color: tuple = (1.0, 1.0, 1.0)
    opacity: float = 1.0
    roughness: float = 1.0
    metallic: float = 0.0
    ao: float = 1.0
    clear_coat: float = 0.0
    clear_coat_roughness: float = 1.0
    normal_strength: float = 1.0
    normal_detail_strength: float = 1.0
    emissive: tuple = (0.0, 0.0, 0.0)
    emissive_steady: bool = False
    detail_scale: tuple = (1.0, 1.0)
    base_detail_factor: float = 1.0
    metallic_detail_factor: float = 1.0
    roughness_detail_factor: float = 1.0
    ao_detail_factor: float = 1.0
    opacity_detail_factor: float = 1.0
    retro: float = 0.0
    retro_color: tuple = (0.0, 0.0, 0.0)
    flags: int = 0
    maps: dict = field(default_factory=dict)
    uv1: int = 0


@dataclass
class BngMaterial:
    name: str
    layers: list = field(default_factory=list)
    translucent: bool = False
    alpha_test: bool = False
    alpha_ref: float = 0.0
    double_sided: bool = False
    additive: bool = False
    premul: bool = False
    version: float = 1.5

    @property
    def clear_coat(self) -> bool:
        return any(layer.clear_coat > 0.0 for layer in self.layers)

    def textures(self) -> list[str]:
        out: list[str] = []
        for layer in self.layers:
            for vpath in layer.maps.values():
                if vpath not in out:
                    out.append(vpath)
        return out


def resolve_texture(vfs, base_dir: str, value) -> Optional[str]:
    if not isinstance(value, str) or not value.strip() or value.startswith("@") or value.startswith("#"):
        return None
    raw = value.strip().replace("\\", "/")
    candidates = []
    if raw.startswith("/"):
        candidates.append(raw.lstrip("/"))
    else:
        if raw.lower().startswith(("vehicles/", "levels/", "art/")):
            candidates.append(raw)
        candidates.append(posixpath.normpath(posixpath.join(base_dir, raw)))
    out = []
    for c in candidates:
        stem, ext = posixpath.splitext(c)
        out.append(c)
        for alt in (".dds", ".png", ".jpg", ".DDS"):
            if alt.lower() != ext.lower():
                out.append(stem + alt)
        if not ext:
            out.extend(c + e for e in (".dds", ".png", ".jpg"))
    for there in (vfs.exists, getattr(vfs, "borrow", None)):
        for c in out if there else ():
            try:
                if there(c):
                    return c
            except Exception:
                continue
    return None


def _srgb_decode(rgb) -> tuple:
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (max(0.0, v) for v in rgb))


def _layer_from_v15(stage: dict, resolve: Callable[[str], Optional[str]]) -> Layer:
    layer = Layer()
    color = _vec(stage.get("baseColorFactor"), 4, (1.0, 1.0, 1.0, 1.0))
    layer.base_color = _srgb_decode(color[:3])
    layer.opacity = _f(stage.get("opacityFactor"), 1.0)
    layer.roughness = _f(stage.get("roughnessFactor"), 1.0)
    layer.metallic = _f(stage.get("metallicFactor"), 0.0)
    layer.ao = _f(stage.get("ambientOcclusionFactor", stage.get("aoFactor")), 1.0)
    layer.clear_coat = _f(stage.get("clearCoatFactor"), 0.0)
    layer.clear_coat_roughness = _f(stage.get("clearCoatRoughnessFactor"), 1.0)
    layer.normal_strength = _f(stage.get("normalMapStrength"), 1.0)
    layer.normal_detail_strength = _f(stage.get("detailNormalMapStrength", stage.get("normalDetailMapStrength")), 1.0)
    layer.detail_scale = _vec(stage.get("detailScale"), 2, (1.0, 1.0))
    layer.base_detail_factor = _f(stage.get("detailBaseColorMapStrength"), 1.0)
    layer.metallic_detail_factor = _f(stage.get("detailMetallicMapStrength"), 1.0)
    layer.roughness_detail_factor = _f(stage.get("detailRoughnessMapStrength"), 1.0)
    layer.ao_detail_factor = _f(stage.get("detailAoMapStrength"), 1.0)
    layer.opacity_detail_factor = _f(stage.get("detailOpacityMapStrength", stage.get("opacityDetailMapStrength")), 1.0)
    layer.retro = min(1.0, max(0.0, _f(stage.get("retroreflectivity"), 0.0)))
    layer.retro_color = _vec(stage.get("retroreflectiveColor"), 3, (0.0, 0.0, 0.0))
    emissive = _vec(stage.get("emissiveFactor"), 3, (0.0, 0.0, 0.0))
    if _flag(stage, "emissive", False) or _flag(stage, "glow", False) or stage.get("emissiveMap"):
        if emissive == (0.0, 0.0, 0.0) and (_flag(stage, "emissive", False) or _flag(stage, "glow", False)):
            emissive = (1.0, 1.0, 1.0)
    nits = stage.get("emissiveIntensityNits")
    layer.emissive_steady = _flag(stage, "emissiveIgnoreExposure", False)
    if isinstance(nits, (int, float)) and not isinstance(nits, bool) and nits > 0:
        emissive = tuple(c * float(nits) * (1.0 if layer.emissive_steady else NITS_TO_SCENE)
                         for c in emissive)
    layer.emissive = emissive
    flags = 0
    if _flag(stage, "instanceDiffuse", False):
        flags |= FLAG_INSTANCE_BASECOLOR
    if _flag(stage, "instanceEmissive", False):
        flags |= FLAG_INSTANCE_EMISSIVE
    if _flag(stage, "paletteBaseColor", True):
        flags |= FLAG_PALETTE_BASECOLOR
    if _flag(stage, "paletteRoughness", True):
        flags |= FLAG_PALETTE_ROUGHNESS
    if _flag(stage, "paletteMetallic", True):
        flags |= FLAG_PALETTE_METALLIC
    if _flag(stage, "paletteClearCoat", True):
        flags |= FLAG_PALETTE_CLEARCOAT
    if _flag(stage, "paletteClearCoatRoughness", True):
        flags |= FLAG_PALETTE_CLEARCOAT_ROUGHNESS
    if _flag(stage, "vertColor", False):
        flags |= FLAG_VERTEX_COLOR
    layer.flags = flags
    for map_type, (keys, uv_key) in _MAP_KEYS.items():
        value = next((stage.get(k) for k in keys if stage.get(k)), None)
        vpath = resolve(value) if value else None
        if not vpath:
            continue
        layer.maps[map_type] = vpath
        uv_value = stage.get(uv_key)
        for alias in _UV_ALIASES.get(uv_key, ()):
            if uv_value is None:
                uv_value = stage.get(alias)
        if _f(uv_value, 0.0) >= 0.5:
            layer.uv1 |= 1 << map_type
    return layer


def _layer_from_v10(stage: dict, resolve: Callable[[str], Optional[str]]) -> Layer:
    layer = Layer()
    color = _vec(stage.get("diffuseColor"), 4, (1.0, 1.0, 1.0, 1.0))
    layer.base_color = _srgb_decode(color[:3])
    layer.opacity = color[3]
    power = _f(stage.get("specularPower"), 16.0)
    layer.roughness = max(0.05, min(1.0, (2.0 / (max(power, 1.0) + 2.0)) ** 0.25))
    if stage.get("roughnessFactor") is not None:
        layer.roughness = _f(stage.get("roughnessFactor"), layer.roughness)
    layer.metallic = 0.0
    if _flag(stage, "instanceDiffuse", False):
        layer.flags |= FLAG_INSTANCE_BASECOLOR
    for map_type, keys in ((BASECOLOR, ("baseColorMap", "colorMap", "diffuseMap")),
                           (NORMAL, ("normalMap", "bumpMap")),
                           (OPACITY, ("opacityMap",)),
                           (BASECOLOR_DETAIL, ("detailMap",)),
                           (NORMAL_DETAIL, ("detailNormalMap",)),
                           (PALETTE, ("colorPaletteMap",))):
        value = next((stage.get(k) for k in keys if stage.get(k)), None)
        vpath = resolve(value) if value else None
        if vpath:
            layer.maps[map_type] = vpath
    layer.detail_scale = _vec(stage.get("detailScale"), 2, (1.0, 1.0))
    layer.normal_detail_strength = _f(stage.get("detailNormalMapStrength"), 1.0)
    if _f(stage.get("diffuseMapUseUV"), 0.0) >= 0.5 and BASECOLOR in layer.maps:
        layer.uv1 |= 1 << BASECOLOR
    return layer


def _stage_used(stage) -> bool:
    if not isinstance(stage, dict):
        return False
    return any(v not in (None, "", False, [], {}) for v in stage.values())


def layer_count(definition: dict) -> int:
    stages = definition.get("Stages")
    stages = stages if isinstance(stages, list) else []
    active = definition.get("activeLayers")
    if active is not None:
        return max(1, min(MAX_LAYERS, int(_f(active, 1))))
    if _f(definition.get("version"), 1.0) >= 1.5:
        return 1
    used = [i for i, stage in enumerate(stages[:MAX_LAYERS]) if _stage_used(stage)]
    return (used[-1] + 1) if used else 1


def parse_material(definition: dict, base_dir: str, vfs, name: str = "") -> Optional[BngMaterial]:
    stages = definition.get("Stages")
    if not isinstance(stages, list) or not stages:
        return None
    version = _f(definition.get("version"), 1.0)
    resolve = lambda value: resolve_texture(vfs, base_dir, value)
    count = layer_count(definition)
    build = _layer_from_v15 if version >= 1.5 else _layer_from_v10
    layers = []
    for i in range(count):
        stage = stages[i] if i < len(stages) and isinstance(stages[i], dict) else {}
        if version < 1.5 and i > 0 and not _stage_used(stage):
            continue
        layers.append(build(stage, resolve))
    if version < 1.5:
        for layer in layers[1:]:
            if BASECOLOR in layer.maps and OPACITY not in layer.maps:
                layer.maps[OPACITY] = layer.maps[BASECOLOR]
                layer.flags |= 1 << 16
    if not layers:
        return None
    alpha_ref = _f(definition.get("alphaRef"), 0.0)
    if alpha_ref > 1.0:
        alpha_ref /= 255.0
    blend = str(definition.get("translucentBlendOp") or "").lower()
    return BngMaterial(
        name=name or str(definition.get("name") or ""),
        layers=layers,
        translucent=_flag(definition, "translucent", False) and blend != "none",
        alpha_test=_flag(definition, "alphaTest", False),
        alpha_ref=alpha_ref,
        double_sided=_flag(definition, "doubleSided", False),
        additive=blend in ("addalpha", "add"),
        premul=blend in ("premulalpha", "premul"),
        version=version,
    )


def is_srgb_texture(vpath: str, map_type: int) -> bool:
    name = posixpath.basename(vpath).lower()
    if ".color." in name:
        return True
    if ".data." in name or ".normal." in name:
        return False
    return map_type in COLOR_MAPS


@dataclass(frozen=True)
class Paint:
    base_color: tuple = (1.0, 1.0, 1.0)
    metallic: float = 0.0
    roughness: float = 0.5
    clearcoat: float = 1.0
    clearcoat_roughness: float = 0.0
    name: str = ""


DEFAULT_PAINT = Paint((0.75, 0.75, 0.75), 0.6, 0.4, 1.0, 0.05, "default")


def paint_from_dict(data: dict, name: str = "") -> Optional[Paint]:
    if not isinstance(data, dict):
        return None
    color = data.get("baseColor")
    if not isinstance(color, (list, tuple)) or len(color) < 3:
        return None
    try:
        rgb = tuple(min(1.0, max(0.0, float(c))) for c in color[:3])
    except (TypeError, ValueError):
        return None
    return Paint(
        rgb,
        min(1.0, max(0.0, _f(data.get("metallic"), 0.0))),
        min(1.0, max(0.0, _f(data.get("roughness"), 0.5))),
        min(1.0, max(0.0, _f(data.get("clearcoat"), 1.0))),
        min(1.0, max(0.0, _f(data.get("clearcoatRoughness"), 0.0))),
        str(data.get("name") or name),
    )


def _read_json(vfs, vpath: str):
    try:
        return parse_loose_json(decode_bytes(vfs.read(vpath)))
    except Exception:
        return None


_LIBRARY_CACHE: dict = {}


def _library_paints(vfs, carid: str) -> dict[str, Paint]:
    key = (id(vfs), carid)
    if key in _LIBRARY_CACHE:
        return _LIBRARY_CACHE[key]
    out: dict[str, Paint] = {}
    paths = []
    for prefix in ("vehicles/common/paintLibraries/", f"vehicles/{carid}/"):
        try:
            paths.extend(p for p in vfs.files(prefix, ".json") if p.lower().endswith(".paintlibrary.json"))
        except Exception:
            continue
    for vpath in paths:
        data = _read_json(vfs, vpath)
        if not isinstance(data, dict):
            continue
        for pid, entry in (data.get("paints") or {}).items():
            paint = paint_from_dict(entry, pid)
            if paint is None:
                continue
            out.setdefault(str(pid).casefold(), paint)
            if paint.name:
                out.setdefault(paint.name.casefold(), paint)
    _LIBRARY_CACHE[key] = out
    return out


def default_paints(vfs, carid: str, config: str = "") -> tuple:
    if not carid:
        return ()
    info = _read_json(vfs, f"vehicles/{carid}/info.json")
    info = info if isinstance(info, dict) else {}
    config = config or str(info.get("default_pc") or "")
    cfg_info = _read_json(vfs, f"vehicles/{carid}/info_{config}.json") if config else None
    cfg_info = cfg_info if isinstance(cfg_info, dict) else {}
    pc = _read_json(vfs, f"vehicles/{carid}/{config}.pc") if config else None
    pc = pc if isinstance(pc, dict) else {}

    pc_paints = pc.get("paints")
    if isinstance(pc_paints, list):
        paints = tuple(p for p in (paint_from_dict(d) for d in pc_paints) if p is not None)
        if paints:
            return paints

    model_paints: dict[str, Paint] = {}
    raw_model = info.get("paints")
    if isinstance(raw_model, dict):
        for name, entry in raw_model.items():
            paint = paint_from_dict(entry, name)
            if paint is not None:
                model_paints[str(name).casefold()] = paint
    library = None

    def lookup(name) -> Optional[Paint]:
        nonlocal library
        if isinstance(name, dict):
            return paint_from_dict(name)
        if not isinstance(name, str) or not name:
            return None
        key = name.casefold()
        if key in model_paints:
            return model_paints[key]
        if library is None:
            library = _library_paints(vfs, carid)
        return library.get(key)

    def names_of(entry: dict) -> list:
        setup = entry.get("defaultMultiPaintSetup")
        if isinstance(setup, dict):
            return [setup.get(f"paint{i}") for i in (1, 2, 3)]
        return [entry.get(f"defaultPaintName{i}") or None for i in (1, 2, 3)]

    model_names = names_of(info)
    model_names = [model_names[0], model_names[1] or model_names[0], model_names[2] or model_names[0]]
    names = names_of(cfg_info) if (cfg_info.get("defaultMultiPaintSetup")
                                   or cfg_info.get("defaultPaintName1")) else [None, None, None]
    if isinstance(cfg_info.get("defaultMultiPaintSetup"), dict):
        names = [n or model_names[0] for n in names]
    else:
        first = names[0] or model_names[0]
        names = [first, names[1] or first, names[2] or first]
    out = [lookup(n) for n in names]
    if out[0] is None:
        fallback = lookup(model_names[0]) or (next(iter(model_paints.values())) if model_paints else None)
        if fallback is None:
            return ()
        out[0] = fallback
    out = [p if p is not None else out[0] for p in out]
    return tuple(out)


def paints_by_name(vfs, carid: str, names) -> list:
    info = _read_json(vfs, f"vehicles/{carid}/info.json") if carid else None
    raw = info.get("paints") if isinstance(info, dict) else None
    model_paints = {}
    if isinstance(raw, dict):
        for name, entry in raw.items():
            paint = paint_from_dict(entry, name)
            if paint is not None:
                model_paints[str(name).casefold()] = paint
    library = None
    out = []
    for name in names:
        paint = None
        if isinstance(name, str) and name:
            paint = model_paints.get(name.casefold())
            if paint is None:
                if library is None:
                    library = _library_paints(vfs, carid)
                paint = library.get(name.casefold())
        out.append(paint)
    return out


@dataclass
class LoadedMaterial:
    material: BngMaterial
    images: dict = field(default_factory=dict)
    srgb: dict = field(default_factory=dict)


def load_materials(defs: dict, vfs, load: Callable, cancelled: Callable[[], bool] = lambda: False) -> dict:
    cache: dict = {}
    out: dict = {}
    for key, definition in defs.items():
        if cancelled():
            break
        raw = definition.get("definition")
        if not isinstance(raw, dict):
            continue
        try:
            material = parse_material(raw, posixpath.dirname(definition.get("file") or ""), vfs,
                                      definition.get("name") or key)
        except Exception as e:
            print(f"[WARNING] model_preview.bng_material: {key}: {type(e).__name__}: {e}")
            continue
        if material is None:
            continue
        loaded = LoadedMaterial(material)
        for layer in material.layers:
            for map_type, vpath in list(layer.maps.items()):
                if vpath not in cache:
                    try:
                        cache[vpath] = load(vpath)
                    except Exception as e:
                        print(f"[WARNING] model_preview.bng_material: {vpath}: {type(e).__name__}: {e}")
                        cache[vpath] = None
                image = cache[vpath]
                if image is None:
                    del layer.maps[map_type]
                    continue
                loaded.images[vpath] = image
                loaded.srgb[vpath] = loaded.srgb.get(vpath, False) or is_srgb_texture(vpath, map_type)
        out[key] = loaded
    return out


_TO_BRACE = re.compile(
    r'[^{}"/]*+(?:(?:"[^"\\]*+(?:\\.[^"\\]*+)*+"|//[^\n]*+|/\*.*?\*/|/(?![/*]))[^{}"/]*+)*+', re.S)


def _balanced(text: str, start: int) -> str:
    depth, at = 0, start
    while True:
        at = _TO_BRACE.match(text, at).end()
        brace = text[at:at + 1]
        if brace == "{":
            depth += 1
        elif brace == "}":
            depth -= 1
            if depth == 0:
                return text[start:at + 1]
        else:
            return ""
        at += 1


_GLOW_CACHE: dict = {}


def glow_off_materials(vfs, carid: str) -> dict[str, str]:
    key = (id(vfs), carid)
    if key in _GLOW_CACHE:
        return _GLOW_CACHE[key]
    out: dict[str, str] = {}
    paths = []
    for prefix in (f"vehicles/{carid}/", f"vehicles/common/{carid}/"):
        try:
            paths.extend(vfs.files(prefix, ".jbeam"))
        except Exception:
            continue
    for vpath, raw in zip(paths, vfs.read_many(paths)):
        if raw is None or b'"glowMap"' not in raw:
            continue
        if not vfs.intact(vpath, raw):
            try:
                raw = vfs.read(vpath)
            except Exception:
                continue
        text = decode_bytes(raw)
        pos = 0
        while True:
            pos = text.find('"glowMap"', pos)
            if pos < 0:
                break
            brace = text.find("{", pos)
            block = _balanced(text, brace) if brace >= 0 else ""
            pos = pos + 9
            if not block:
                continue
            try:
                data = parse_loose_json(block)
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            for name, entry in data.items():
                if isinstance(entry, dict) and isinstance(entry.get("off"), str):
                    out.setdefault(str(name).casefold(), entry["off"])
    _GLOW_CACHE[key] = out
    return out
