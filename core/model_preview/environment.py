from __future__ import annotations

import math
import os
import posixpath
import struct
import threading
import zipfile
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .jbeam_reader import decode_bytes, parse_loose_json
from .vehicle_fs import chosen_install

SETTING_KEY = "preview_environment"

SHOWROOM = "showroom"
GARAGE = "garage"
SHOWROOM_LEGACY = "showroom_legacy"
NEUTRAL = "neutral"

ENVIRONMENTS = {
    SHOWROOM: ("Showroom", "showroom_v2_lighting_simple"),
    GARAGE: ("Garage", "garage_v2"),
    SHOWROOM_LEGACY: ("Showroom (legacy)", "showroom_v2"),
    NEUTRAL: ("Neutral studio", ""),
}
DEFAULT = SHOWROOM

_DXGI = {
    2: ("rgba32float", 16, 1),
    10: ("rgba16float", 8, 1),
    28: ("rgba8unorm", 4, 1),
    29: ("rgba8unorm-srgb", 4, 1),
    71: ("bc1-rgba-unorm", 8, 4),
    72: ("bc1-rgba-unorm-srgb", 8, 4),
    74: ("bc2-rgba-unorm", 16, 4),
    75: ("bc2-rgba-unorm-srgb", 16, 4),
    77: ("bc3-rgba-unorm", 16, 4),
    78: ("bc3-rgba-unorm-srgb", 16, 4),
    95: ("bc6h-rgb-ufloat", 16, 4),
    96: ("bc6h-rgb-float", 16, 4),
    98: ("bc7-rgba-unorm", 16, 4),
    99: ("bc7-rgba-unorm-srgb", 16, 4),
}
_FOURCC = {
    b"DXT1": 71, b"DXT3": 74, b"DXT5": 77,
    struct.pack("<I", 113): 10,
    struct.pack("<I", 116): 2,
}

MAX_FACE = 1024


@dataclass
class CubemapData:
    size: int
    format: str
    block_bytes: int
    block: int
    faces: list = field(default_factory=list)
    full_mips: int = 1
    dropped: int = 0
    label: str = ""

    @property
    def mips(self) -> int:
        return len(self.faces[0]) if self.faces else 0

    @property
    def compressed(self) -> bool:
        return self.block > 1


class DdsError(ValueError):
    pass


def _mip_bytes(w: int, h: int, block_bytes: int, block: int) -> int:
    if block > 1:
        return max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * block_bytes
    return w * h * block_bytes


def parse_dds(data: bytes) -> tuple[str, int, int, int, int, list[bytes]]:
    if len(data) < 128 or data[:4] != b"DDS ":
        raise DdsError("not a DDS file")
    height, width = struct.unpack_from("<II", data, 12)
    mip_count = max(1, struct.unpack_from("<I", data, 28)[0])
    fourcc = data[84:88]
    offset = 128
    if fourcc == b"DX10":
        dxgi = struct.unpack_from("<I", data, 128)[0]
        offset = 148
    else:
        dxgi = _FOURCC.get(fourcc)
        if dxgi is None:
            flags, bits = struct.unpack_from("<II", data, 80)[0], struct.unpack_from("<I", data, 88)[0]
            if bits == 32 and (flags & 0x40):
                dxgi = 28
            else:
                raise DdsError(f"unsupported DDS pixel format {fourcc!r}")
    if dxgi not in _DXGI:
        raise DdsError(f"unsupported DXGI format {dxgi}")
    fmt, block_bytes, block = _DXGI[dxgi]
    mips = []
    w, h = width, height
    for _ in range(mip_count):
        n = _mip_bytes(w, h, block_bytes, block)
        if offset + n > len(data):
            break
        mips.append(data[offset:offset + n])
        offset += n
        w, h = max(1, w // 2), max(1, h // 2)
    if not mips:
        raise DdsError("DDS holds no image data")
    if fmt == "rgba32float":
        mips = [np.frombuffer(m, dtype=np.float32).astype(np.float16).tobytes() for m in mips]
        fmt, block_bytes = "rgba16float", 8
    return fmt, width, height, block_bytes, block, mips


def _content_dir() -> str:
    from .vehicle_fs import find_beamng_content
    try:
        return find_beamng_content() or ""
    except Exception:
        return ""


def _level_zip(level: str, content_dir: str = "") -> Optional[str]:
    content = content_dir or _content_dir()
    if not content:
        return None
    path = os.path.join(content, "levels", f"{level}.zip")
    return path if os.path.isfile(path) else None


def _cubemap_faces(z: zipfile.ZipFile, level: str) -> list[str]:
    names = z.namelist()
    lower = {n.lower(): n for n in names}
    env_name = ""
    for n in names:
        if n.startswith(f"levels/{level}/main") and n.endswith(".json"):
            try:
                text = decode_bytes(z.read(n))
            except Exception:
                continue
            if "globalEnviromentMap" not in text:
                continue
            for line in text.splitlines():
                if "globalEnviromentMap" in line:
                    try:
                        obj = parse_loose_json(line if line.lstrip().startswith("{") else "{" + line.strip().rstrip(",") + "}")
                    except Exception:
                        obj = None
                    if isinstance(obj, dict) and isinstance(obj.get("globalEnviromentMap"), str):
                        env_name = obj["globalEnviromentMap"]
                        break
            if env_name:
                break
    for n in names:
        if not n.endswith("materials.json") or "/cubemaps/" not in n.lower():
            continue
        try:
            data = parse_loose_json(decode_bytes(z.read(n)))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        for key, entry in data.items():
            if not isinstance(entry, dict) or entry.get("class") != "CubemapData":
                continue
            if env_name and env_name not in (key, entry.get("name")):
                continue
            faces = entry.get("cubeFace")
            if isinstance(faces, list) and len(faces) == 6:
                out = [lower.get(str(f).lstrip("/").lower()) for f in faces]
                if all(out):
                    return out
    for prefix in sorted({posixpath.dirname(n) for n in names if posixpath.basename(n).lower().startswith("skybox0")}):
        out = [lower.get(f"{prefix}/skybox{i}.hdr.dds".lower()) or lower.get(f"{prefix}/skybox{i}.dds".lower())
               for i in range(6)]
        if all(out):
            return out
    return []


_CACHE: dict = {}
_LOCK = threading.Lock()
_FLIGHT_LOCK = threading.Lock()


def _single_flight(fn):
    inflight: dict = {}

    def wrapper(*args, **kwargs):
        key = (args, tuple(sorted(kwargs.items())))
        with _FLIGHT_LOCK:
            event = inflight.get(key)
            mine = event is None
            if mine:
                event = inflight[key] = threading.Event()
        if not mine:
            event.wait()
            return fn(*args, **kwargs)
        try:
            return fn(*args, **kwargs)
        finally:
            with _FLIGHT_LOCK:
                inflight.pop(key, None)
            event.set()

    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    wrapper.__wrapped__ = fn
    return wrapper


@_single_flight
def load_environment(env_id: str, content_dir: str = "") -> Optional[CubemapData]:
    label, level = ENVIRONMENTS.get(env_id, ENVIRONMENTS[DEFAULT])
    if not level:
        return None
    key = (env_id, content_dir or chosen_install())
    with _LOCK:
        if key in _CACHE:
            return _CACHE[key]
    cube = None
    path = _level_zip(level, content_dir)
    if path:
        try:
            with zipfile.ZipFile(path) as z:
                faces = _cubemap_faces(z, level)
                parsed = [parse_dds(z.read(f)) for f in faces] if faces else []
            if len(parsed) == 6:
                fmt, w, h, bb, blk, _ = parsed[0]
                if any(p[0] != fmt or p[1] != w or p[2] != h for p in parsed) or w != h:
                    raise DdsError("cubemap faces differ in size or format")
                mips = min(len(p[5]) for p in parsed)
                drop = 0
                while (w >> drop) > MAX_FACE and drop + 1 < mips:
                    drop += 1
                cube = CubemapData(
                    size=max(1, w >> drop), format=fmt, block_bytes=bb, block=blk,
                    faces=[p[5][drop:mips] for p in parsed], full_mips=mips, dropped=drop,
                    label=label,
                )
                print(f"[DEBUG] model preview environment: {label} from {os.path.basename(path)} "
                      f"{w}px {fmt} {mips} mips (using {cube.size}px)")
        except Exception as e:
            print(f"[WARNING] model preview environment: {label}: {type(e).__name__}: {e}")
            cube = None
    else:
        print(f"[DEBUG] model preview environment: {level}.zip not found in the game install")
    with _LOCK:
        _CACHE[key] = cube
    return cube


POINT, SPOT, DIRECTIONAL = 0, 1, 2


@dataclass
class LevelLight:
    kind: int
    position: tuple
    direction: tuple
    color: tuple
    brightness: float
    radius: float
    cos_outer: float = -1.0
    inv_falloff: float = 0.0
    name: str = ""
    shadows: bool = False
    cookie: str = ""
    mask: int = -1
    mask_axes: tuple = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))


@dataclass
class LevelLights:
    lights: list
    spawn: tuple
    ambient: tuple = (0.0, 0.0, 0.0)
    masks: list = field(default_factory=list)


_LIGHT_DEFAULTS = {"brightness": 1.0, "color": [1, 1, 1, 1], "radius": 5.0, "range": 10.0,
                   "innerAngle": 90.0, "outerAngle": 90.0}


def _rows(obj) -> list:
    m = obj.get("rotationMatrix")
    if isinstance(m, list) and len(m) == 9:
        return [list(map(float, m[0:3])), list(map(float, m[3:6])), list(map(float, m[6:9]))]
    return [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]


def _level_objects(z: zipfile.ZipFile, level: str) -> list[dict]:
    objs = []
    for n in z.namelist():
        if not (n.startswith(f"levels/{level}/main") and n.endswith("items.level.json")):
            continue
        try:
            text = decode_bytes(z.read(n))
        except Exception:
            continue
        for line in text.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                obj = parse_loose_json(line)
            except Exception:
                continue
            if isinstance(obj, dict):
                objs.append(obj)
    return objs


def _truthy(value) -> bool:
    return value in (True, 1, "1", "true", "True")


def _is_off(obj: dict) -> bool:
    if obj.get("hidden") in (True, 1, "1", "true"):
        return True
    return obj.get("isEnabled") in (False, 0, "0", "false") or obj.get("enabled") in (False, 0, "0", "false")


def parse_level_lights(objs: list[dict]) -> LevelLights:
    by_name = {o.get("name"): o for o in objs if o.get("name")}

    def visible(o) -> bool:
        seen = set()
        while o is not None:
            if _is_off(o):
                return False
            parent = o.get("__parent")
            if not parent or parent in seen:
                return True
            seen.add(parent)
            o = by_name.get(parent)
        return True

    spawn = (0.0, 0.0, 0.0)
    for o in objs:
        if o.get("class") == "SpawnSphere":
            pos = o.get("position")
            spawn = tuple(float(v) for v in pos[:3]) if isinstance(pos, list) and len(pos) >= 3 else (0.0, 0.0, 0.0)
            if o.get("name") == "spawn_default":
                break

    lights = []
    ambient = (0.0, 0.0, 0.0)
    for o in objs:
        cls = o.get("class")
        if cls not in ("SpotLight", "PointLight", "Sun") or not visible(o):
            continue
        if cls == "Sun" and isinstance(o.get("ambient"), list) and len(o["ambient"]) >= 3:
            ambient = tuple(float(c) for c in o["ambient"][:3])
        get = lambda k: o.get(k, _LIGHT_DEFAULTS.get(k))
        col = get("color") or [1, 1, 1, 1]
        color = tuple(float(c) for c in col[:3])
        if cls == "Sun":
            az = math.radians(float(o.get("azimuth", 0.0)))
            el = math.radians(float(o.get("elevation", 35.0)))
            to_sun = (math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el))
            bright = float(o.get("brightness", 1.0))
            if max(color) * bright <= 1e-4:
                continue
            lights.append(LevelLight(DIRECTIONAL, (0.0, 0.0, 0.0), tuple(-c for c in to_sun),
                                     color, bright, 1e9, name=str(o.get("name", "")),
                                     shadows=_truthy(o.get("castShadows", True))))
            continue
        pos = o.get("position")
        if not (isinstance(pos, list) and len(pos) >= 3):
            continue
        bright = float(get("brightness"))
        if bright <= 0 or max(color) <= 0:
            continue
        position = tuple(float(v) for v in pos[:3])
        if cls == "PointLight":
            lights.append(LevelLight(POINT, position, (0.0, 0.0, -1.0), color, bright,
                                     float(get("radius")), name=str(o.get("name", "")),
                                     shadows=_truthy(o.get("castShadows", False)),
                                     cookie=str(o.get("cookie") or ""), mask_axes=tuple(map(tuple, _rows(o)[:2]))))
        else:
            right, fwd, up = _rows(o)
            outer = math.radians(float(get("outerAngle"))) * 0.5
            inner = math.radians(min(float(get("innerAngle")), float(get("outerAngle")))) * 0.5
            cos_outer, cos_inner = math.cos(outer), math.cos(inner)
            lights.append(LevelLight(SPOT, position, tuple(fwd), color, bright, float(get("range")),
                                     cos_outer, 1.0 / max(cos_inner - cos_outer, 1e-4),
                                     name=str(o.get("name", "")),
                                     shadows=_truthy(o.get("castShadows", False)),
                                     cookie=str(o.get("cookie") or ""),
                                     mask_axes=tuple(tuple(v / max(math.tan(outer), 1e-4) for v in axis)
                                                     for axis in (right, up))))
    return LevelLights(lights=lights, spawn=spawn, ambient=ambient)


MASK_SIZE = 512
MAX_MASKS = 8


def _load_masks(rig: LevelLights, level_zip: zipfile.ZipFile, content_dir: str) -> None:
    places: dict = {}
    engine = os.path.join(os.path.dirname(content_dir.rstrip("/\\")), "gameengine.zip")
    for light in rig.lights:
        if not light.cookie:
            continue
        if light.cookie not in places:
            places[light.cookie] = -1
            name = light.cookie.replace("\\", "/").lstrip("/")
            data = None
            for path in (None, engine):
                try:
                    if path is None:
                        data = _ZipFS(level_zip).read(name)
                    else:
                        with zipfile.ZipFile(path) as z:
                            data = _ZipFS(z).read(name)
                    break
                except (KeyError, OSError, zipfile.BadZipFile):
                    continue
            picture = _decode_rgba(data, MASK_SIZE) if data else None
            if picture is None or len(rig.masks) >= MAX_MASKS:
                print(f"[WARNING] model preview environment: light mask not used: {light.cookie}")
                continue
            if picture.shape[:2] != (MASK_SIZE, MASK_SIZE):
                from PIL import Image
                picture = np.asarray(Image.fromarray(picture).resize((MASK_SIZE, MASK_SIZE), Image.BILINEAR))
            places[light.cookie] = len(rig.masks)
            rig.masks.append(np.ascontiguousarray(picture))
        light.mask = places[light.cookie]


_LIGHT_CACHE: dict = {}


@_single_flight
def load_lights(env_id: str, content_dir: str = "") -> Optional[LevelLights]:
    label, level = ENVIRONMENTS.get(env_id, ENVIRONMENTS[DEFAULT])
    if not level:
        return None
    key = (env_id, content_dir or chosen_install())
    with _LOCK:
        if key in _LIGHT_CACHE:
            return _LIGHT_CACHE[key]
    result = None
    path = _level_zip(level, content_dir)
    if path:
        try:
            with zipfile.ZipFile(path) as z:
                result = parse_level_lights(_level_objects(z, level))
            sx, sy, sz = result.spawn
            from . import level_scene
            near = []
            full_level = level_scene.setup_for(level) is not None
            for light in result.lights:
                if full_level:
                    near.append(light)
                    continue
                if light.kind == DIRECTIONAL:
                    near.append(light)
                    continue
                d = math.dist(light.position, (sx, sy, sz))
                if d < light.radius + 6.0:
                    near.append(light)
            result.lights = near
            with zipfile.ZipFile(path) as z:
                _load_masks(result, z, content_dir or _content_dir())
            print(f"[DEBUG] model preview environment: {label} lights: "
                  + ", ".join(f"{l.name}({('point', 'spot', 'sun')[l.kind]} {l.brightness:g})" for l in near))
        except Exception as e:
            print(f"[WARNING] model preview environment: {label} lights: {type(e).__name__}: {e}")
            result = None
    with _LOCK:
        _LIGHT_CACHE[key] = result
    return result


@dataclass
class SceneMesh:
    name: str
    vertices: np.ndarray
    material: str
    definition: dict
    bng: object = None
    images: dict = field(default_factory=dict)
    srgb: dict = field(default_factory=dict)
    colors: Optional[np.ndarray] = None
    hide_group: str = ""


class _ZipFS:

    def __init__(self, z: zipfile.ZipFile):
        self._z = z
        self._lower = {n.lower(): n for n in z.namelist()}

    def exists(self, vpath: str) -> bool:
        return vpath.lower() in self._lower

    def read(self, vpath: str) -> bytes:
        return self._z.read(self._lower[vpath.lower()])


SCENE_TEXTURE_CAP = 1024


def _decode_rgba(data: bytes, cap: int = SCENE_TEXTURE_CAP) -> Optional[np.ndarray]:
    import io
    import warnings
    try:
        from PIL import Image
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            from core.model_preview.dds_compat import decoded, open_image
            with open_image(data) as src:
                img = decoded(src).convert("RGBA")
                img.thumbnail((cap, cap))
                return np.ascontiguousarray(np.asarray(img, dtype=np.uint8))
    except Exception as e:
        print(f"[WARNING] model preview environment: cannot decode a level texture: {type(e).__name__}: {e}")
        return None


def _instance_colours(obj: dict) -> tuple:
    out = []
    for key in ("instanceColor", "instanceColor1", "instanceColor2"):
        v = obj.get(key)
        out.append(tuple(float(c) for c in v[:4]) if isinstance(v, list) and len(v) >= 3 else (1.0, 1.0, 1.0, 1.0))
    return tuple(out)


def _level_materials(z: zipfile.ZipFile, level: str) -> dict:
    out = {}
    for n in z.namelist():
        if not (n.startswith(f"levels/{level}/") and n.endswith("materials.json")):
            continue
        try:
            data = parse_loose_json(decode_bytes(z.read(n)))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        for key, entry in data.items():
            if not isinstance(entry, dict) or entry.get("class") not in (None, "Material"):
                continue
            for name in {key, entry.get("name"), entry.get("mapTo")}:
                if isinstance(name, str) and name:
                    out.setdefault(name.casefold(), (entry, posixpath.dirname(n)))
    return out


def _bake_instance_colour(material, colour: tuple) -> None:
    from . import bng_material as bngm
    for layer in material.layers:
        if layer.flags & bngm.FLAG_INSTANCE_BASECOLOR:
            layer.base_color = tuple(c * k for c, k in zip(layer.base_color, colour[:3]))
            layer.flags &= ~bngm.FLAG_INSTANCE_BASECOLOR
        if layer.flags & bngm.FLAG_INSTANCE_EMISSIVE:
            layer.emissive = tuple(c * k for c, k in zip(layer.emissive, colour[:3]))
            layer.flags &= ~bngm.FLAG_INSTANCE_EMISSIVE


def is_whole_level(env_id: str, content_dir: str = "") -> bool:
    return _full_scenery(env_id, content_dir) is not None


def has_baked_cubemap(env_id: str, content_dir: str = "") -> bool:
    return load_environment(env_id, content_dir) is not None


def _texture_free(definition: dict) -> bool:
    for stage in definition.get("Stages") or []:
        if isinstance(stage, dict) and any(k.endswith("Map") and v for k, v in stage.items()
                                           if isinstance(k, str)):
            return False
    return True


_SCENE_CACHE: dict = {}
SCENE_RADIUS = 60.0


_FULL_CACHE: dict = {}


@_single_flight
def _full_scenery(env_id: str, content_dir: str = ""):
    from . import level_scene
    label, level = ENVIRONMENTS.get(env_id, ENVIRONMENTS[DEFAULT])
    if not level or level_scene.setup_for(level) is None:
        return None
    key = (env_id, content_dir or chosen_install())
    with _LOCK:
        if key in _FULL_CACHE:
            return _FULL_CACHE[key]
    result = None
    path = _level_zip(level, content_dir)
    if path:
        try:
            with zipfile.ZipFile(path) as z:
                objs = _level_objects(z, level)
            rig = parse_level_lights(objs)
            result = level_scene.load_full_scenery(path, content_dir or _content_dir(), level, objs,
                                                   rig.spawn, _decode_rgba, SceneMesh)
            st = result.stats
            print(f"[DEBUG] model preview environment: {label} scenery: {st['objects']} objects, "
                  f"{st['shapes']} shapes, {st['materials']} materials, {st['triangles']} triangles in "
                  f"{st['meshes']} draws; floor z {st['ground']:.3f}"
                  + (f"; materials not found: {', '.join(st['missing_materials'])}" if st['missing_materials'] else ""))
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"[WARNING] model preview environment: {label} scenery: {type(e).__name__}: {e}")
            result = None
    with _LOCK:
        _FULL_CACHE[key] = result
    return result


def level_frame(env_id: str, content_dir: str = ""):
    from . import level_scene
    full = _full_scenery(env_id, content_dir)
    if full is not None:
        return full.frame
    rig = load_lights(env_id, content_dir)
    if rig is None:
        return None
    sx, sy, sz = rig.spawn
    return level_scene.LevelFrame(sx, sy, sz, 0.0)


def hidden_groups(env_id: str, cam_preview, floor_y: float = 0.0) -> set:
    from . import level_scene
    full = _full_scenery(env_id)
    if full is None or full.setup is None:
        return set()
    return level_scene.hidden_groups(full.setup, full.frame.preview_to_world(cam_preview, floor_y))


@_single_flight
def load_scenery(env_id: str, content_dir: str = "") -> list:
    label, level = ENVIRONMENTS.get(env_id, ENVIRONMENTS[DEFAULT])
    if not level:
        return []
    full = _full_scenery(env_id, content_dir)
    if full is not None:
        return full.meshes
    key = (env_id, content_dir or chosen_install())
    with _LOCK:
        if key in _SCENE_CACHE:
            return _SCENE_CACHE[key]
    meshes: list = []
    path = _level_zip(level, content_dir)
    if path:
        try:
            import io
            from .dae_geometry import parse_dae
            from . import bng_material as bngm
            with zipfile.ZipFile(path) as z:
                objs = _level_objects(z, level)
                rig = parse_level_lights(objs)
                has_cubemap = bool(_cubemap_faces(z, level))
                zfs = _ZipFS(z)
                decoded: dict = {}
                by_name = {o.get("name"): o for o in objs if o.get("name")}
                lower = {n.lower(): n for n in z.namelist()}
                mats = None
                for o in objs:
                    if o.get("class") != "TSStatic" or not isinstance(o.get("shapeName"), str):
                        continue
                    hidden, cur, seen = False, o, set()
                    while cur is not None and not hidden:
                        hidden = _is_off(cur)
                        parent = cur.get("__parent")
                        if not parent or parent in seen:
                            break
                        seen.add(parent)
                        cur = by_name.get(parent)
                    pos = o.get("position") if isinstance(o.get("position"), list) else [0, 0, 0]
                    pos = [float(v) for v in (list(pos) + [0, 0, 0])[:3]]
                    if hidden or math.dist(pos, rig.spawn) > SCENE_RADIUS:
                        continue
                    shape = lower.get(o["shapeName"].lstrip("/").lower())
                    if not shape or not shape.lower().endswith(".dae"):
                        continue
                    if mats is None:
                        mats = _level_materials(z, level)
                    model = parse_dae(io.BytesIO(z.read(shape)))
                    scale = o.get("scale") if isinstance(o.get("scale"), list) else [1, 1, 1]
                    scale = np.array([float(v) for v in (list(scale) + [1, 1, 1])[:3]])
                    rows = np.array(_rows(o))
                    origin = np.array(pos) - np.array(rig.spawn)
                    to_bng = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], dtype=np.float64)
                    local = model.vertices.astype(np.float64)
                    colours = _instance_colours(o)
                    for group in model.groups:
                        found = mats.get(group.material.casefold()) or mats.get(
                            group.material.casefold().removesuffix("-material"))
                        if found is None:
                            continue
                        definition, base_dir = found
                        if has_cubemap and not _texture_free(definition):
                            continue
                        material = bngm.parse_material(definition, base_dir, zfs, group.material)
                        if material is None:
                            continue
                        _bake_instance_colour(material, colours[0])
                        images, srgb = {}, {}
                        for layer in material.layers:
                            for map_type, vpath in list(layer.maps.items()):
                                if vpath not in decoded:
                                    decoded[vpath] = _decode_rgba(zfs.read(vpath))
                                if decoded[vpath] is None:
                                    del layer.maps[map_type]
                                    continue
                                images[vpath] = decoded[vpath]
                                srgb[vpath] = bngm.is_srgb_texture(vpath, map_type)
                        block = local[group.first:group.first + group.count].copy()
                        p = (block[:, 0:3] @ to_bng.T) * scale
                        p = p @ rows + origin
                        nrm = (block[:, 3:6] @ to_bng.T) / scale
                        nrm = nrm @ rows
                        nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
                        block[:, 0:3] = p @ to_bng
                        block[:, 3:6] = nrm @ to_bng
                        material_key = f"{group.material.casefold()}|{colours[0]}"
                        meshes.append(SceneMesh(f"{o.get('name', 'static')}:{group.material}",
                                                block.astype(np.float32), material_key, definition,
                                                material, images, srgb))
            print(f"[DEBUG] model preview environment: {label} scenery: "
                  + (", ".join(f"{m.name} ({m.vertices.shape[0] // 3} tris)" for m in meshes) or "none (cubemap backdrop)"))
        except Exception as e:
            print(f"[WARNING] model preview environment: {label} scenery: {type(e).__name__}: {e}")
            meshes = []
    with _LOCK:
        _SCENE_CACHE[key] = meshes
    return meshes


def neutral_environment(size: int = 64) -> CubemapData:
    faces = []
    basis = [
        ((1, 0, 0), (0, 1, 0), (0, 0, -1)),
        ((-1, 0, 0), (0, 1, 0), (0, 0, 1)),
        ((0, 1, 0), (0, 0, -1), (1, 0, 0)),
        ((0, -1, 0), (0, 0, 1), (1, 0, 0)),
        ((0, 0, 1), (0, 1, 0), (1, 0, 0)),
        ((0, 0, -1), (0, 1, 0), (-1, 0, 0)),
    ]
    levels = int(np.log2(size)) + 1
    for fwd, up, right in basis:
        s = (np.arange(size) + 0.5) / size * 2 - 1
        u, v = np.meshgrid(s, -s)
        d = (np.array(fwd)[None, None, :] + u[..., None] * np.array(right) + v[..., None] * np.array(up))
        d /= np.linalg.norm(d, axis=-1, keepdims=True)
        y = d[..., 1]
        col = np.where(y[..., None] > 0,
                       0.35 + 2.6 * np.clip(y, 0, 1)[..., None] ** 6,
                       0.16 + 0.10 * (1 + y[..., None]))
        col = col * np.array([1.0, 1.0, 1.04])
        img = np.concatenate([np.broadcast_to(col, d.shape), np.ones(d.shape[:2] + (1,))], axis=-1)
        chain = []
        level_img = img
        for _ in range(levels):
            chain.append(level_img.astype(np.float16).tobytes())
            if level_img.shape[0] > 1:
                level_img = level_img.reshape(level_img.shape[0] // 2, 2, level_img.shape[1] // 2, 2, 4).mean(axis=(1, 3))
        faces.append(chain)
    return CubemapData(size=size, format="rgba16float", block_bytes=8, block=1, faces=faces,
                       full_mips=levels, dropped=0, label=ENVIRONMENTS[NEUTRAL][0])


def get_preference() -> str:
    try:
        from core import settings as _s
        value = str(_s.app_settings.get(SETTING_KEY, DEFAULT) or DEFAULT)
    except Exception:
        value = DEFAULT
    return value if value in ENVIRONMENTS else DEFAULT


def set_preference(env_id: str) -> None:
    try:
        from core import settings as _s
        _s.app_settings[SETTING_KEY] = env_id
        _s.save_settings()
    except Exception as e:
        print(f"[WARNING] model preview environment: cannot save preference: {e}")
