from __future__ import annotations

import math
import platform
import struct
import sys
import threading
import traceback

import numpy as np
from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from core.model_preview import bng_material as bngm
from core.model_preview import environment as envmod
from core.model_preview import mip_cache
from core.model_preview.dae_geometry import PreviewModel
from core.model_preview.skin_template import SKIN_VPATH, VARIANT_VPATH, placeholder_of
from gui.components import wgpu_shaders as S
from gui.components.viewport_common import (
    DEFAULT_PITCH, DEFAULT_YAW, TEX_CAP_FULL, TEX_CAP_NORMAL,
    compute_fit, fit_box, fit_texture_size, group_bounds, log_render_groups, surface_material_mode,
)

_SAMPLES = 4
_HDR_FORMAT = "rgba16float"
_LDR_FORMAT = "bgra8unorm" if sys.byteorder == "little" else "rgba8unorm"
_FRAME_QFORMAT = (QImage.Format_ARGB32_Premultiplied if sys.byteorder == "little"
                  else QImage.Format_RGBA8888_Premultiplied)
_DEPTH_FORMAT = "depth24plus"
_VERTEX_STRIDE = 48
_FRAME_SIZE = 288
_FRAME_STRIDE = 512
_MAX_LIGHTS = 64
_LIGHT_HEAD = 5
_LIGHT_STRIDE = 8
_LIGHT_BUF_SIZE = (_LIGHT_HEAD + _MAX_LIGHTS * _LIGHT_STRIDE) * 16
_SHADOW_FORMAT = "depth32float"
_SHADOW_SIZE = 1024
_MAX_SHADOWS = 24
_CAPTURE_SIZE = 256
_CAPTURE_MIPS = 9
_CUBE_FACES = (
    ((1, 0, 0), (0, 0, -1), (0, -1, 0)),
    ((-1, 0, 0), (0, 0, 1), (0, -1, 0)),
    ((0, 1, 0), (1, 0, 0), (0, 0, 1)),
    ((0, -1, 0), (1, 0, 0), (0, 0, -1)),
    ((0, 0, 1), (1, 0, 0), (0, -1, 0)),
    ((0, 0, -1), (-1, 0, 0), (0, -1, 0)),
)
_LAYER_SIZE = 176
_MAT_SIZE = 48 + 4 * _LAYER_SIZE + 7 * 16
_FOV = 44.0
_STILL_MAX_PIXELS = 3840 * 2160

_EXPOSURE_TARGET = 0.30
_EXPOSURE_LOW = 0.40
_EXPOSURE_HIGH = 0.95
_EXPOSURE_RANGE = (2.0 ** -14, 2.0 ** 10)

_BACKEND_LABEL = {"D3D12": "Direct3D 12", "Vulkan": "Vulkan", "Metal": "Metal",
                  "OpenGL": "OpenGL (wgpu)", "D3D11": "Direct3D 11"}
_TYPE_RANK = {"DiscreteGPU": 0, "IntegratedGPU": 1, "VirtualGPU": 2, "Unknown": 3, "CPU": 4}
_BACKEND_RANK = {
    "Windows": {"D3D12": 0, "Vulkan": 1, "OpenGL": 3},
    "Linux": {"Vulkan": 0, "OpenGL": 3},
    "Darwin": {"Metal": 0, "Vulkan": 2, "OpenGL": 3},
}


_TPL = "\0tpl:"
_WIN = "\0win:"
_WIN_IN = "\0win:in:"


def _is_tpl_key(key) -> bool:
    return isinstance(key, tuple) and len(key) > 1 and key[0] == "layered" \
        and isinstance(key[1], str) and key[1].startswith(_TPL)


def _blend_op(material) -> str:
    if getattr(material, "premul", False):
        return "_premul"
    if getattr(material, "additive", False):
        return "_add"
    return ""


def _srgb_to_linear(rgb) -> tuple:
    out = []
    for c in rgb[:3]:
        c = min(1.0, max(0.0, float(c)))
        out.append(c * (c * (c * 0.305306011 + 0.682171111) + 0.012522878))
    return tuple(out)


class WgpuUnavailable(RuntimeError):
    pass


def _info(adapter) -> dict:
    try:
        info = adapter.info
        return dict(info) if info is not None else {}
    except Exception:
        return {}


def _pick_adapter(wgpu, backend: str | None):
    try:
        adapters = list(wgpu.gpu.enumerate_adapters_sync())
    except Exception as e:
        print(f"[DEBUG] wgpu: enumerate_adapters unavailable ({type(e).__name__}: {e}), using default adapter")
        adapters = []
    if not adapters:
        if backend:
            import os
            os.environ.setdefault("WGPU_BACKEND_TYPE", backend)
        return wgpu.gpu.request_adapter_sync(power_preference="high-performance")

    system_rank = _BACKEND_RANK.get(platform.system(), {})
    pool = adapters
    if backend:
        pool = [a for a in adapters if str(_info(a).get("backend_type", "")).lower() == backend.lower()]
        if not pool:
            found = sorted({str(_info(a).get("backend_type", "?")) for a in adapters})
            raise WgpuUnavailable(
                f"No {_BACKEND_LABEL.get(backend, backend)} graphics adapter found "
                f"(available: {', '.join(found) or 'none'})."
            )

    def rank(a):
        i = _info(a)
        return (_TYPE_RANK.get(str(i.get("adapter_type", "Unknown")), 3),
                system_rank.get(str(i.get("backend_type", "")), 2))

    return sorted(pool, key=rank)[0]


_GPU_CACHE: dict = {}


def _limit(limits, name: str, default):
    try:
        for key in (name, name.replace("_", "-")):
            if key in limits:
                return limits[key]
    except Exception:
        pass
    return default


class _Pipes:
    pass


class _Gpu:
    def __init__(self, backend: str | None):
        import wgpu
        self.wgpu = wgpu
        self.adapter = _pick_adapter(wgpu, backend)
        try:
            features = set(self.adapter.features)
        except Exception:
            features = set()
        self.has_bc = "texture-compression-bc" in features
        self.device = self._request_device()
        info = _info(self.adapter)
        self.backend_type = str(info.get("backend_type", backend or "?"))
        self.device_name = str(info.get("device") or info.get("description") or "unknown GPU")
        self.is_software = str(info.get("adapter_type", "")) == "CPU"
        limits = self.device.limits
        self.max_texture = int(_limit(limits, "max_texture_dimension_2d", 8192))
        self.max_buffer = int(_limit(limits, "max_buffer_size", 256 * 1024 * 1024))
        sampled = int(_limit(limits, "max_sampled_textures_per_shader_stage", 16))
        self.slots = max(6, min(24, sampled - 1))
        print(f"[DEBUG] wgpu: max texture {self.max_texture}px, max buffer {self.max_buffer // (1024 * 1024)} MB, "
              f"{self.slots} material texture slots, BC textures {'yes' if self.has_bc else 'no'}")
        self.description = f"{_BACKEND_LABEL.get(self.backend_type, self.backend_type)} (wgpu) - {self.device_name}"
        self._pipes = None

    def _request_device(self):
        try:
            adapter_limits = self.adapter.limits
        except Exception:
            adapter_limits = {}
        wanted = {}
        for name in ("max_texture_dimension_2d", "max_buffer_size"):
            value = _limit(adapter_limits, name, 0)
            if value:
                wanted[name] = int(value)
        sampled = int(_limit(adapter_limits, "max_sampled_textures_per_shader_stage", 16) or 16)
        wanted["max_sampled_textures_per_shader_stage"] = max(16, min(32, sampled))
        features = ["texture-compression-bc"] if self.has_bc else []
        for style in (lambda k: k, lambda k: k.replace("_", "-")):
            try:
                return self.adapter.request_device_sync(
                    required_features=features,
                    required_limits={style(k): v for k, v in wanted.items()})
            except Exception as e:
                print(f"[DEBUG] wgpu: request_device with raised limits failed ({type(e).__name__}: {e})")
        self.has_bc = False
        return self.adapter.request_device_sync()

    def pipes(self) -> _Pipes:
        if self._pipes is not None:
            return self._pipes
        with _GPU_LOCK:
            if self._pipes is None:
                self._pipes = self._build_pipes()
        return self._pipes

    def _build_pipes(self) -> _Pipes:
        wgpu, dev = self.wgpu, self.device
        V = wgpu.ShaderStage.VERTEX
        F = wgpu.ShaderStage.FRAGMENT
        C = wgpu.ShaderStage.COMPUTE
        p = _Pipes()
        p.bgl_frame = dev.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": V | F, "buffer": {"type": "uniform"}},
            {"binding": 1, "visibility": F, "texture": {"sample_type": "float", "view_dimension": "cube"}},
            {"binding": 2, "visibility": F, "sampler": {"type": "filtering"}},
            {"binding": 3, "visibility": F, "buffer": {"type": "read-only-storage"}},
            {"binding": 4, "visibility": F, "buffer": {"type": "read-only-storage"}},
            {"binding": 5, "visibility": F, "texture": {"sample_type": "depth", "view_dimension": "2d-array"}},
            {"binding": 6, "visibility": F, "sampler": {"type": "comparison"}},
        ])
        mat_entries = [
            {"binding": 0, "visibility": V | F, "buffer": {"type": "uniform"}},
            {"binding": 1, "visibility": F, "sampler": {"type": "filtering"}},
        ]
        for i in range(self.slots):
            mat_entries.append({"binding": 2 + i, "visibility": F,
                                "texture": {"sample_type": "float", "view_dimension": "2d"}})
        p.bgl_mat = dev.create_bind_group_layout(entries=mat_entries)
        module = dev.create_shader_module(code=S.mesh_wgsl(self.slots))
        mesh_layout = dev.create_pipeline_layout(bind_group_layouts=[p.bgl_frame, p.bgl_mat])
        vertex = {
            "module": module, "entry_point": "vs_main",
            "buffers": [{
                "array_stride": _VERTEX_STRIDE, "step_mode": "vertex",
                "attributes": [
                    {"format": "float32x3", "offset": 0, "shader_location": 0},
                    {"format": "float32x3", "offset": 12, "shader_location": 1},
                    {"format": "float32x2", "offset": 24, "shader_location": 2},
                    {"format": "float32x2", "offset": 32, "shader_location": 3},
                    {"format": "float32x2", "offset": 40, "shader_location": 4},
                ],
            }, {
                "array_stride": 4, "step_mode": "vertex",
                "attributes": [{"format": "unorm8x4", "offset": 0, "shader_location": 5}],
            }],
        }
        primitive = {"topology": "triangle-list", "cull_mode": "none", "front_face": "ccw"}
        alpha_blend = {"src_factor": "one", "dst_factor": "one-minus-src-alpha", "operation": "add"}
        blends = {
            "": {"color": {"src_factor": "src-alpha", "dst_factor": "one-minus-src-alpha", "operation": "add"},
                 "alpha": alpha_blend},
            "_premul": {"color": {"src_factor": "one", "dst_factor": "one-minus-src-alpha", "operation": "add"},
                        "alpha": alpha_blend},
            "_add": {"color": {"src_factor": "src-alpha", "dst_factor": "one", "operation": "add"},
                     "alpha": {"src_factor": "zero", "dst_factor": "one", "operation": "add"}},
        }

        def make(blended: bool, decal: bool, samples: int = _SAMPLES, front: str = "ccw", op: str = ""):
            target = {"format": _HDR_FORMAT}
            if blended:
                target["blend"] = blends[op]
            depth = {"format": _DEPTH_FORMAT, "depth_write_enabled": not blended, "depth_compare": "less-equal"}
            if decal:
                depth.update({"depth_bias": -2, "depth_bias_slope_scale": -1.0, "depth_bias_clamp": 0.0})
            return dev.create_render_pipeline(
                layout=mesh_layout, vertex=vertex, primitive=dict(primitive, front_face=front),
                depth_stencil=depth, multisample={"count": samples},
                fragment={"module": module, "entry_point": "fs_main", "targets": [target]},
            )

        p.opaque = make(False, False)
        p.blend = make(True, False)
        p.decal_opaque = make(False, True)
        p.decal_blend = make(True, True)
        for op in ("_premul", "_add"):
            setattr(p, "blend" + op, make(True, False, op=op))
            setattr(p, "decal_blend" + op, make(True, True, op=op))
        p.cap_opaque = make(False, False, 1, "cw")
        p.cap_blend = make(True, False, 1, "cw")
        for op in ("_premul", "_add"):
            setattr(p, "cap_blend" + op, make(True, False, 1, "cw", op=op))
        p.cap_decal_opaque = make(False, True, 1, "cw")
        pf_module = dev.create_shader_module(code=S.PREFILTER_WGSL)
        p.bgl_pf = dev.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": F, "texture": {"sample_type": "float", "view_dimension": "cube"}},
            {"binding": 1, "visibility": F, "sampler": {"type": "filtering"}},
            {"binding": 2, "visibility": F, "buffer": {"type": "uniform"}},
        ])
        p.prefilter = dev.create_render_pipeline(
            layout=dev.create_pipeline_layout(bind_group_layouts=[p.bgl_pf]),
            vertex={"module": pf_module, "entry_point": "vs_pf", "buffers": []},
            primitive={"topology": "triangle-list", "cull_mode": "none"},
            fragment={"module": pf_module, "entry_point": "fs_pf", "targets": [{"format": _HDR_FORMAT}]},
        )
        ds_module = dev.create_shader_module(code=S.DOWNSAMPLE_WGSL)
        p.bgl_ds = dev.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": F, "texture": {"sample_type": "float", "view_dimension": "2d"}},
            {"binding": 1, "visibility": F, "sampler": {"type": "filtering"}},
        ])
        p.downsample = dev.create_render_pipeline(
            layout=dev.create_pipeline_layout(bind_group_layouts=[p.bgl_ds]),
            vertex={"module": ds_module, "entry_point": "vs_ds", "buffers": []},
            primitive={"topology": "triangle-list", "cull_mode": "none"},
            fragment={"module": ds_module, "entry_point": "fs_ds", "targets": [{"format": _HDR_FORMAT}]},
        )
        sky_layout = dev.create_pipeline_layout(bind_group_layouts=[p.bgl_frame])
        p.sky = dev.create_render_pipeline(
            layout=sky_layout,
            vertex={"module": module, "entry_point": "vs_sky", "buffers": []},
            primitive={"topology": "triangle-list", "cull_mode": "none"},
            depth_stencil={"format": _DEPTH_FORMAT, "depth_write_enabled": False, "depth_compare": "always"},
            multisample={"count": _SAMPLES},
            fragment={"module": module, "entry_point": "fs_sky", "targets": [{"format": _HDR_FORMAT}]},
        )

        shadow_module = dev.create_shader_module(code=S.SHADOW_WGSL)
        p.bgl_shadow = dev.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": V, "buffer": {"type": "uniform"}},
        ])
        p.shadow = dev.create_render_pipeline(
            layout=dev.create_pipeline_layout(bind_group_layouts=[p.bgl_shadow]),
            vertex={"module": shadow_module, "entry_point": "vs_shadow", "buffers": [{
                "array_stride": _VERTEX_STRIDE, "step_mode": "vertex",
                "attributes": [{"format": "float32x3", "offset": 0, "shader_location": 0}],
            }]},
            primitive={"topology": "triangle-list", "cull_mode": "none"},
            depth_stencil={"format": _SHADOW_FORMAT, "depth_write_enabled": True, "depth_compare": "less-equal",
                           "depth_bias": 2, "depth_bias_slope_scale": 2.0, "depth_bias_clamp": 0.0},
        )

        sh_module = dev.create_shader_module(code=S.SH_WGSL)
        p.bgl_sh = dev.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": C, "texture": {"sample_type": "float", "view_dimension": "cube"}},
            {"binding": 1, "visibility": C, "sampler": {"type": "filtering"}},
            {"binding": 2, "visibility": C, "buffer": {"type": "storage"}},
            {"binding": 3, "visibility": C, "buffer": {"type": "uniform"}},
        ])
        p.sh = dev.create_compute_pipeline(
            layout=dev.create_pipeline_layout(bind_group_layouts=[p.bgl_sh]),
            compute={"module": sh_module, "entry_point": "cs_sh"})

        ex_module = dev.create_shader_module(code=S.EXPOSURE_WGSL)
        p.bgl_exposure = dev.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": C, "texture": {"sample_type": "unfilterable-float", "view_dimension": "2d"}},
            {"binding": 1, "visibility": C, "buffer": {"type": "storage"}},
            {"binding": 2, "visibility": C, "buffer": {"type": "uniform"}},
        ])
        p.exposure = dev.create_compute_pipeline(
            layout=dev.create_pipeline_layout(bind_group_layouts=[p.bgl_exposure]),
            compute={"module": ex_module, "entry_point": "cs_exposure"})

        tm_module = dev.create_shader_module(code=S.TONEMAP_WGSL)
        p.bgl_tonemap = dev.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": F, "texture": {"sample_type": "unfilterable-float", "view_dimension": "2d"}},
            {"binding": 1, "visibility": F, "buffer": {"type": "read-only-storage"}},
        ])
        p.tonemap = dev.create_render_pipeline(
            layout=dev.create_pipeline_layout(bind_group_layouts=[p.bgl_tonemap]),
            vertex={"module": tm_module, "entry_point": "vs_tonemap", "buffers": []},
            primitive={"topology": "triangle-list", "cull_mode": "none"},
            fragment={"module": tm_module, "entry_point": "fs_tonemap", "targets": [{"format": _LDR_FORMAT}]},
        )
        self._pipes = p
        return p

    def pipelines(self):
        return self.pipes()


_GPU_LOCK = threading.RLock()


def get_gpu(backend: str | None) -> _Gpu:
    key = backend or "auto"
    with _GPU_LOCK:
        if key not in _GPU_CACHE:
            _GPU_CACHE[key] = _Gpu(backend)
        return _GPU_CACHE[key]


_WARMING: dict = {}
_WARM_LOCK = threading.Lock()


def warm_up(backend: str | None, env_id: str = "", gpu: bool = True) -> None:
    jobs = []
    with _WARM_LOCK:
        for key, wanted in ((("gpu", backend or "auto"), gpu),
                            (("env", env_id), bool(env_id) and env_id != envmod.NEUTRAL)):
            if not wanted:
                continue
            event = _WARMING.get(key)
            if event is not None:
                continue
            _WARMING[key] = event = threading.Event()
            jobs.append((key, event))
    if not jobs:
        return

    def run():
        for key, event in jobs:
            try:
                if key[0] == "gpu":
                    get_gpu(backend).pipes()
                else:
                    for step in (envmod.load_environment, envmod.load_lights, envmod.level_frame,
                                 envmod.load_scenery):
                        step(env_id)
            except Exception:
                pass
            finally:
                event.set()
    threading.Thread(target=run, name="preview-warm-up", daemon=True).start()


def _warming(backend: str | None, env_id: str) -> bool:
    with _WARM_LOCK:
        for key in (("gpu", backend or "auto"), ("env", env_id)):
            event = _WARMING.get(key)
            if event is not None and not event.is_set():
                return True
    return False


def _perspective(fov_deg: float, aspect: float, near: float, far: float) -> np.ndarray:
    f = 1.0 / math.tan(math.radians(fov_deg) / 2.0)
    m = np.zeros((4, 4), dtype=np.float64)
    m[0, 0] = f / aspect
    m[1, 1] = f
    m[2, 2] = far / (near - far)
    m[2, 3] = near * far / (near - far)
    m[3, 2] = -1.0
    return m


def _rot_axis(deg: float, axis: int) -> np.ndarray:
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    m = np.eye(4)
    if axis == 0:
        m[1, 1], m[1, 2], m[2, 1], m[2, 2] = c, -s, s, c
    else:
        m[0, 0], m[0, 2], m[2, 0], m[2, 2] = c, s, -s, c
    return m


def _translate(v) -> np.ndarray:
    m = np.eye(4)
    m[:3, 3] = v
    return m


def _destroy_targets(t: dict) -> None:
    for key in ("msaa", "hdr", "depth", "ldr", "readback"):
        try:
            t[key].destroy()
        except Exception:
            pass


def _gpu_bytes(m: np.ndarray) -> bytes:
    return np.ascontiguousarray(m.T, dtype=np.float32).tobytes()


def _layer_bytes(layer: bngm.Layer, slot_of: dict) -> bytes:
    slots = [S.NO_SLOT] * bngm.MAP_COUNT
    for map_type, vpath in layer.maps.items():
        slot = slot_of.get(vpath)
        if slot is not None:
            slots[map_type] = slot
    uv1 = layer.uv1
    if uv1 & ((1 << bngm.METALLIC_DETAIL) | (1 << bngm.ROUGHNESS_DETAIL) | (1 << bngm.AO_DETAIL)):
        uv1 |= 1 << bngm.BASECOLOR_DETAIL
    return (struct.pack("<4f", *layer.base_color, layer.opacity)
            + struct.pack("<4f", layer.roughness, layer.metallic, layer.ao, layer.clear_coat)
            + struct.pack("<4f", layer.clear_coat_roughness, layer.normal_strength,
                          layer.normal_detail_strength, layer.retro)
            + struct.pack("<4f", *layer.emissive, 0.0)
            + struct.pack("<4f", *layer.detail_scale, layer.base_detail_factor, layer.metallic_detail_factor)
            + struct.pack("<4f", layer.roughness_detail_factor, layer.ao_detail_factor,
                          layer.opacity_detail_factor, 0.0)
            + struct.pack("<16I", *slots)
            + struct.pack("<4I", uv1, layer.flags, _rgb8(layer.retro_color), 0))


def _rgb8(rgb) -> int:
    r, g, b = (max(0, min(255, int(round(float(c) * 255.0)))) for c in rgb)
    return r | (g << 8) | (b << 16)


def _mat_bytes(mode: int, flags: int = 0, alpha_ref: float = 0.0, alpha_mul: float = 1.0,
               flat=(0.5, 0.5, 0.5), flat_rough: float = 0.5, layers: bytes = b"", layer_count: int = 0,
               skin: tuple = ()) -> bytes:
    head = struct.pack("<4I", layer_count, mode, flags, 0)
    headf = struct.pack("<4f", alpha_ref, alpha_mul, 0.0, 0.0)
    flat_b = struct.pack("<4f", *flat[:3], flat_rough)
    layers = layers.ljust(4 * _LAYER_SIZE, b"\0")
    skin_b = b"".join(struct.pack("<4f", *v) for v in skin).ljust(7 * 16, b"\0")
    out = head + headf + flat_b + layers + skin_b
    assert len(out) == _MAT_SIZE
    return out


class WgpuViewport(QWidget):
    glError = Signal(str)
    rendererInfo = Signal(str, bool)

    def __init__(self, backend: str | None = None, parent=None):
        super().__init__(parent)
        self._backend = backend
        self.setMinimumSize(240, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)

        self._gpu: _Gpu | None = None
        self._failed = False
        self._gpu_reported = False

        self._model: PreviewModel | None = None
        self._model_dirty = False
        self._group_bounds: list = []
        self._visible: set[str] = set()
        self._unskinned: set[str] = set()
        self._plain: set[str] = set()
        self._skin_groups: set[str] | None = None
        self._vbuf = None

        self._image: QImage | None = None
        self._material = None
        self._skin_images: dict[str, QImage] = {}
        self._skin_dirty = False
        self._variant_material = None
        self._variant_groups: set[str] = set()
        self._variant_images: dict[str, QImage] = {}
        self._variant_dirty = False
        self._palette_colors = [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)]

        self._layered: dict = {}
        self._skin_tpl: dict = {}
        self._windows: dict = {}
        self._layered_dirty = False
        self._smat_materials: dict = {}
        self._smat_assign: dict[str, str] = {}
        self._smat_dirty = False

        self._sampler = None
        self._env_sampler = None
        self._dummy_view = None
        self._tex_cache: dict = {}
        self._tex_src: dict = {}
        self._mat_groups: dict = {}
        self._frame_ubo = None
        self._frame_bg = None
        self._env_id = envmod.get_preference()
        self._env_dirty = True
        self._env_tex = None
        self._env_view = None
        self._env_info = (0, 0, 0)
        self._env_label = ""
        self._sh_buf = None
        self._ex_buf = None
        self._still_ex_buf = None
        self._ex_ubo = None
        self._ev = 0.0
        self._auto_exposure = True
        self._world_yaw = 0.0
        self._cbuf = None
        self._scene_cbuf = None
        self._scene_hidden: set = set()
        self._targets = None
        self._still_targets = None
        self._frame: QImage | None = None
        self._dirty = True
        self._bounds_cache = None
        self._group_lows = self._group_highs = self._group_centers = None
        self._group_finite = None
        self._group_index: dict = {}
        self._blend_idx = None
        self._blend_idx_of = None
        self._bundle = None
        self._bundle_key = None
        self._bundles_ok = True

        self._light_buf = None
        self._shadow_tex = None
        self._shadow_views: list = []
        self._shadow_view = None
        self._shadow_sampler = None
        self._shadow_ubo = None
        self._shadow_bgs: list = []
        self._shadow_key = None
        self._shadow_plan: list = []
        self._light_data = b""
        self._scene_env = None
        self._scene_meshes: list = []
        self._scene_mats: dict = {}
        self._scene_vbuf = None
        self._scene_draws: list = []
        self._scene_y = None
        self._scene_extent = 100.0
        self._env_dynamic = False
        self._capture_key = None
        self._capture = None

        self._draws_opaque: list = []
        self._draws_blend: list = []

        self._bg = QColor(24, 24, 28)
        self._base = (0.62, 0.64, 0.68)
        self._glass_base = (0.50, 0.64, 0.74)
        self._plain_base = (0.30, 0.31, 0.34)
        self._paints: tuple = ()

        self._yaw = DEFAULT_YAW
        self._pitch = DEFAULT_PITCH
        self._distance = 8.0
        self._target = np.zeros(3)
        self._radius = 3.0
        self._fitted = False
        self._last_pos = QPoint()

    def set_background(self, color: QColor):
        self._bg = QColor(color)
        self._invalidate()

    def set_environment(self, env_id: str):
        if env_id not in envmod.ENVIRONMENTS:
            env_id = envmod.DEFAULT
        if env_id != self._env_id:
            self._env_id = env_id
            self._env_dirty = True
            warm_up(self._backend, env_id, gpu=False)
            self._invalidate()

    def environment_label(self) -> str:
        return self._env_label

    def set_exposure_compensation(self, ev: float):
        self._ev = float(ev)
        self._invalidate()

    def set_auto_exposure(self, on: bool):
        self._auto_exposure = bool(on)
        self._invalidate()

    def set_paints(self, paints):
        self._paints = tuple(paints or ())
        self._invalidate()

    def set_model(self, model: PreviewModel | None):
        self._model = model
        self._model_dirty = True
        self._fitted = False
        self._group_bounds = group_bounds(model) if model is not None else []
        self._index_groups()
        self._visible = set()
        self._bounds_cache = None
        if model is not None and getattr(model, "paints", None):
            self._paints = tuple(model.paints)
        self._rebuild_ranges()
        self._invalidate()

    def set_unskinned_groups(self, names: set[str]):
        self._unskinned = set(names)
        self._rebuild_ranges()
        self._invalidate()

    def set_plain_groups(self, names: set[str]):
        self._plain = set(names)
        self._rebuild_ranges()
        self._invalidate()

    def set_skin_groups(self, names: set[str] | None):
        self._skin_groups = None if names is None else set(names)
        self._rebuild_ranges()
        self._invalidate()

    def set_visible_groups(self, names: set[str], refit: bool = False):
        self._visible = set(names)
        self._bounds_cache = None
        self._rebuild_ranges()
        log_render_groups(self._model, self._visible,
                          [(f, c, 0) for _k, _p, ranges in self._draws_opaque for f, c in ranges],
                          self._group_bounds, "wgpu")
        if refit or (not self._fitted and self._visible):
            self.fit_view()
        self._invalidate()

    def _cap(self, full_res: bool) -> int:
        cap = TEX_CAP_FULL if full_res else TEX_CAP_NORMAL
        if self._gpu is not None:
            cap = min(cap, self._gpu.max_texture)
        return cap

    @staticmethod
    def _fit(image: QImage | None, cap: int) -> QImage | None:
        if image is None or image.isNull():
            return None
        w, h = fit_texture_size(image.width(), image.height(), cap)
        if (w, h) != (image.width(), image.height()):
            image = image.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        return image.convertToFormat(QImage.Format_RGBA8888)

    def set_texture_image(self, image: QImage | None, full_res: bool = False):
        self._image = self._fit(image, self._cap(full_res))
        if self._material is None:
            self._skin_images = {"albedo": self._image} if self._image is not None else {}
            self._skin_dirty = True
        self._rebuild_ranges()
        self._invalidate()

    def set_material(self, material, full_res: bool = False):
        self._material = material
        cap = self._cap(full_res)
        images = {}
        if material is not None:
            for name, image, image_cap in (
                ("albedo", material.albedo, cap),
                ("detail", material.detail, min(1024, cap)),
                ("palette", material.palette, cap),
                ("surface", material.surface, cap),
                ("under", getattr(material, "under", None), cap),
                ("mask", getattr(material, "mask", None), cap),
            ):
                fitted = self._fit(image, image_cap)
                if fitted is not None:
                    images[name] = fitted
            if "albedo" in images:
                self._image = images["albedo"]
        elif self._image is not None:
            images = {"albedo": self._image}
        self._skin_images = images
        self._skin_dirty = True
        self._rebuild_ranges()
        self._invalidate()

    def set_variant_material(self, material, groups: set[str], full_res: bool = False):
        self._variant_material = material
        self._variant_groups = set(groups)
        images = {}
        if material is not None:
            cap = self._cap(full_res)
            for name, image, image_cap in (
                ("albedo", material.albedo, cap),
                ("detail", material.detail, min(1024, cap)),
                ("palette", material.palette, cap),
                ("surface", material.surface, cap),
                ("under", material.under, cap),
                ("mask", getattr(material, "mask", None), cap),
            ):
                fitted = self._fit(image, image_cap)
                if fitted is not None:
                    images[name] = fitted
        self._variant_images = images
        self._variant_dirty = True
        self._rebuild_ranges()
        self._invalidate()

    def set_surface_materials(self, materials: dict):
        self._smat_materials = dict(materials or {})
        self._smat_dirty = True
        self._rebuild_ranges()
        self._invalidate()

    def set_layered_materials(self, materials: dict):
        self._layered = dict(materials or {})
        self._layered_dirty = True
        self._rebuild_ranges()
        self._invalidate()

    def set_skin_template_materials(self, materials: dict):
        self._skin_tpl = dict(materials or {})
        self._mat_groups = {k: v for k, v in self._mat_groups.items() if not _is_tpl_key(k)}
        self._rebuild_ranges()
        self._invalidate()

    def set_window_materials(self, panes):
        self._windows = {p.node.casefold(): p for p in (panes or ())}
        self._drop_textures("window")
        self._mat_groups = {k: v for k, v in self._mat_groups.items()
                            if not (k[0] == "layered" and str(k[1]).startswith(_WIN))}
        self._rebuild_ranges()
        self._invalidate()

    def _layered_of(self, key):
        if isinstance(key, str) and key.startswith(_TPL):
            return self._skin_tpl[key[len(_TPL):]]
        if isinstance(key, str) and key.startswith(_WIN_IN):
            return self._windows[key[len(_WIN_IN):]].inside
        if isinstance(key, str) and key.startswith(_WIN):
            return self._windows[key[len(_WIN):]].outside
        return self._layered.get(key) or self._scene_mats[key]

    def set_surface_assignments(self, assignments: dict):
        self._smat_assign = dict(assignments or {})
        self._rebuild_ranges()
        self._invalidate()

    def set_palette_colors(self, colors):
        self._palette_colors = [tuple(float(v) for v in c[:3]) for c in list(colors)[:3]]
        self._mat_groups.pop(("skin",), None)
        self._mat_groups.pop(("variant",), None)
        self._invalidate()

    def fit_view(self):
        fit = compute_fit(self._model, self._group_bounds, self._visible)
        if fit is None:
            return
        center, radius, distance, size, kept, total = fit
        self._target = np.array(center, dtype=np.float64)
        self._radius = radius
        self._distance = distance
        self._fitted = True
        print(f"[DEBUG] model preview fit (wgpu): size={size} dist={distance:.2f} kept={kept}/{total} parts")
        self._invalidate()

    def reset_view(self):
        self._yaw = DEFAULT_YAW
        self._pitch = DEFAULT_PITCH
        self.fit_view()

    def camera(self) -> dict:
        return {"yaw": float(self._yaw), "pitch": float(self._pitch),
                "distance": float(self._distance), "target": np.array(self._target, dtype=np.float64)}

    def framing_box(self):
        return fit_box(self._model, self._group_bounds, self._visible)

    def render_still(self, width: int, height: int, camera: dict | None = None,
                     meter: bool = True, supersample: float = 1.0) -> QImage | None:
        if self._failed or self._model is None or not self._ensure_gpu():
            return None
        w, h = max(1, int(width)), max(1, int(height))
        scale = max(1.0, float(supersample))
        if self._gpu.is_software:
            scale = 1.0
        scale = min(scale, self._gpu.max_texture / max(w, h),
                    math.sqrt(_STILL_MAX_PIXELS / (w * h)))
        rw, rh = (int(round(w * scale)), int(round(h * scale))) if scale >= 1.2 else (w, h)
        rw, rh = min(rw, self._gpu.max_texture), min(rh, self._gpu.max_texture)
        if max(w, h) > self._gpu.max_texture:
            raise ValueError(f"{w}x{h} is larger than this GPU can render "
                             f"({self._gpu.max_texture} px)")
        saved = (self._yaw, self._pitch, self._distance, self._target)
        try:
            if camera:
                self._yaw = float(camera.get("yaw", self._yaw))
                self._pitch = max(-89.0, min(89.0, float(camera.get("pitch", self._pitch))))
                self._distance = float(camera.get("distance", self._distance))
                if camera.get("target") is not None:
                    self._target = np.array(camera["target"], dtype=np.float64)
            try:
                img = self._render((rw, rh), meter)
            except Exception:
                if (rw, rh) == (w, h):
                    raise
                traceback.print_exc()
                self.release_stills()
                rw, rh = w, h
                img = self._render((w, h), meter)
        finally:
            self._yaw, self._pitch, self._distance, self._target = saved
        if img is not None and (rw, rh) != (w, h):
            img = img.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        return img

    def release_stills(self):
        if self._still_targets is not None:
            t, self._still_targets = self._still_targets, None
            _destroy_targets(t)
        self._invalidate()

    def _skin_on(self) -> bool:
        return "albedo" in self._skin_images

    def _variant_on(self) -> bool:
        return self._variant_material is not None and "albedo" in self._variant_images

    def _classify(self, g) -> tuple:
        name = g.name
        key = g.material.casefold()
        glass = name in self._unskinned
        takes_skin = (not glass and name not in self._plain and name not in self._smat_assign)
        if self._variant_on() and name in self._variant_groups and takes_skin:
            if self._skin_tpl and set(self._variant_images) == {"albedo"}:
                tpl = self._skin_tpl.get(key)
                if tpl is not None and placeholder_of(tpl) == VARIANT_VPATH:
                    return ("layered", _TPL + key)
            else:
                return ("variant",)
        if (self._skin_on() and takes_skin
                and (self._skin_groups is None or name in self._skin_groups)):
            if not self._skin_tpl or self._material is not None:
                return ("skin",)
            tpl = self._skin_tpl.get(key)
            if tpl is not None and placeholder_of(tpl) == SKIN_VPATH:
                return ("layered", _TPL + key)
        if key in self._layered:
            return ("layered", key)
        if key in self._smat_materials:
            return ("legacy", key)
        if glass:
            return ("glass",)
        if name in self._plain or (self._skin_groups is not None and name not in self._skin_groups):
            return ("plain",)
        return ("base",)

    def _pipeline_of(self, draw_key: tuple) -> str:
        kind = draw_key[0]
        if kind == "glass":
            return "blend"
        if kind == "layered":
            material = self._layered_of(draw_key[1]).material
            if material.translucent:
                return "decal_blend" + _blend_op(material)
            if material.alpha_test:
                return "decal_opaque"
            return "opaque"
        if kind == "legacy":
            material = self._smat_materials[draw_key[1]]
            mode = surface_material_mode(material)
            decal = bool(getattr(material, "decal", False))
            if mode == "blend":
                return "decal_blend" if decal else "blend"
            return "decal_opaque" if decal else "opaque"
        return "opaque"

    def _rebuild_ranges(self):
        self._draws_opaque = []
        self._draws_blend = []
        model = self._model
        if model is None:
            return
        opaque: dict = {}
        for g in model.groups:
            if g.name not in self._visible or g.count <= 0:
                continue
            draw_key = self._classify(g)
            pipe = self._pipeline_of(draw_key)
            pane = self._windows.get(g.node.casefold()) if self._windows else None
            if pipe.startswith(("blend", "decal_blend")):
                self._draws_blend.append((draw_key, pipe, g.name, g.first, g.count))
            else:
                ranges = opaque.setdefault((draw_key, pipe), [])
                if ranges and ranges[-1][0] + ranges[-1][1] == g.first:
                    ranges[-1] = (ranges[-1][0], ranges[-1][1] + g.count)
                else:
                    ranges.append((g.first, g.count))
            if pane is not None:
                for prefix, material in ((_WIN, pane.outside), (_WIN_IN, pane.inside)):
                    if material is not None:
                        key = ("layered", prefix + g.node.casefold())
                        self._draws_blend.append((key, self._pipeline_of(key), g.name, g.first, g.count))
        self._draws_opaque = [(k, p, r) for (k, p), r in opaque.items()]
        self._shadow_key = None

    def _invalidate(self):
        self._dirty = True
        self.update()

    def _fail(self, message: str):
        if self._failed:
            return
        self._failed = True
        print(f"[ERROR] model preview (wgpu): {message}")
        QTimer.singleShot(0, lambda: self.glError.emit(message))

    def _ensure_gpu(self) -> bool:
        if self._gpu is not None:
            return True
        if self._failed:
            return False
        try:
            self._gpu = get_gpu(self._backend)
            self._gpu.pipes()
            dev = self._gpu.device
            self._sampler = dev.create_sampler(
                address_mode_u="repeat", address_mode_v="repeat",
                mag_filter="linear", min_filter="linear", mipmap_filter="linear",
                max_anisotropy=8,
            )
            self._shadow_sampler = dev.create_sampler(
                address_mode_u="clamp-to-edge", address_mode_v="clamp-to-edge",
                mag_filter="linear", min_filter="linear", compare="less-equal",
            )
            self._env_sampler = dev.create_sampler(
                address_mode_u="clamp-to-edge", address_mode_v="clamp-to-edge", address_mode_w="clamp-to-edge",
                mag_filter="linear", min_filter="linear", mipmap_filter="linear",
            )
            dummy = QImage(1, 1, QImage.Format_RGBA8888)
            dummy.fill(QColor(255, 255, 255, 255))
            self._dummy_view = self._texture_view(dummy, False, ("dummy",))
        except ImportError:
            self._fail("The wgpu graphics component is missing. Reinstall BeamSkin Studio, or pick the "
                       "OpenGL renderer in Settings \u203a Advanced.")
            return False
        except Exception as e:
            traceback.print_exc()
            self._gpu = None
            self._fail(f"{type(e).__name__}: {e}")
            return False
        if not self._gpu_reported:
            self._gpu_reported = True
            desc, sw = self._gpu.description, self._gpu.is_software
            QTimer.singleShot(0, lambda: self.rendererInfo.emit(desc, sw))
        return True

    def _texture_view(self, image: QImage, srgb: bool, key):
        cache_key = (key, srgb)
        hit = self._tex_cache.get(cache_key)
        if hit is not None:
            return hit[1]
        gpu = self._gpu
        wgpu, dev = gpu.wgpu, gpu.device
        chain = mip_cache.take(image) or mip_cache.build_chain(image)
        w, h = chain[0][0], chain[0][1]
        tex = dev.create_texture(
            size=(w, h, 1), format="rgba8unorm-srgb" if srgb else "rgba8unorm", mip_level_count=len(chain),
            usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.COPY_DST,
        )
        for level, (lw, lh, data) in enumerate(chain):
            dev.queue.write_texture(
                {"texture": tex, "mip_level": level, "origin": (0, 0, 0)},
                data,
                {"offset": 0, "bytes_per_row": lw * 4, "rows_per_image": lh},
                (lw, lh, 1),
            )
        view = tex.create_view()
        self._tex_cache[cache_key] = (tex, view)
        try:
            self._tex_src[cache_key] = int(image.cacheKey())
        except Exception:
            self._tex_src.pop(cache_key, None)
        return view

    def _drop_textures(self, prefix: str):
        for k in [k for k in self._tex_cache if isinstance(k[0], tuple) and k[0][:1] == (prefix,)]:
            del self._tex_cache[k]
            self._tex_src.pop(k, None)

    def _drop_changed_layered(self):
        want: dict = {}
        for table in (self._layered, self._skin_tpl, getattr(self, "_scene_mats", None) or {}):
            for loaded in table.values():
                for vpath, image in (getattr(loaded, "images", None) or {}).items():
                    try:
                        want.setdefault(vpath, set()).add(int(image.cacheKey()))
                    except Exception:
                        continue
        for k in [k for k in self._tex_cache if isinstance(k[0], tuple) and k[0][:1] == ("layered",)]:
            vpath = k[0][1] if len(k[0]) > 1 else None
            if self._tex_src.get(k) not in want.get(vpath, ()):
                del self._tex_cache[k]
                self._tex_src.pop(k, None)

    def _upload_environment(self):
        gpu = self._gpu
        wgpu, dev = gpu.wgpu, gpu.device
        cube = None
        self._env_dynamic = False
        self._capture_key = None
        if self._env_id != envmod.NEUTRAL:
            cube = envmod.load_environment(self._env_id)
            if cube is not None and cube.compressed and not gpu.has_bc:
                print("[WARNING] model preview: this GPU cannot sample BC6H cubemaps, using the neutral studio light")
                cube = None
            if cube is None and envmod.load_scenery(self._env_id):
                self._env_dynamic = True
                tex = dev.create_texture(
                    size=(_CAPTURE_SIZE, _CAPTURE_SIZE, 6), format=_HDR_FORMAT, mip_level_count=_CAPTURE_MIPS,
                    dimension="2d",
                    usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.RENDER_ATTACHMENT)
                self._env_tex = tex
                self._env_view = tex.create_view(dimension="cube")
                self._env_info = (_CAPTURE_MIPS - 1, 0, _CAPTURE_MIPS - 1)
                self._env_label = envmod.ENVIRONMENTS[self._env_id][0]
                if self._sh_buf is None:
                    self._sh_buf = dev.create_buffer(size=9 * 16,
                                                     usage=wgpu.BufferUsage.STORAGE | wgpu.BufferUsage.COPY_DST)
                dev.queue.write_buffer(self._sh_buf, 0, bytes(9 * 16))
                self._frame_bg = None
                print(f"[DEBUG] model preview (wgpu): environment {self._env_label}: live capture "
                      f"{_CAPTURE_SIZE}px (no baked cubemap)")
                return
        if cube is None:
            cube = envmod.neutral_environment()
        self._env_label = cube.label
        tex = dev.create_texture(
            size=(cube.size, cube.size, 6), format=cube.format, mip_level_count=cube.mips,
            dimension="2d", usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.COPY_DST,
        )
        for face in range(6):
            for mip, data in enumerate(cube.faces[face]):
                s = max(1, cube.size >> mip)
                if cube.compressed:
                    blocks = max(1, (s + 3) // 4)
                    bpr, rows, ext = blocks * cube.block_bytes, blocks, blocks * 4
                else:
                    bpr, rows, ext = s * cube.block_bytes, s, s
                dev.queue.write_texture(
                    {"texture": tex, "mip_level": mip, "origin": (0, 0, face)},
                    data, {"offset": 0, "bytes_per_row": bpr, "rows_per_image": rows}, (ext, ext, 1))
        self._env_tex = tex
        self._env_view = tex.create_view(dimension="cube")
        self._env_info = (cube.full_mips - 1, cube.dropped, cube.mips - 1)

        self._compute_sh(cube.size, cube.mips)
        self._frame_bg = None
        print(f"[DEBUG] model preview (wgpu): environment {cube.label} {cube.size}px {cube.format} "
              f"{cube.mips}/{cube.full_mips} mips")

    def _compute_sh(self, size: int, mips: int):
        gpu = self._gpu
        wgpu, dev = gpu.wgpu, gpu.device
        pipes = gpu.pipes()
        if self._sh_buf is None:
            self._sh_buf = dev.create_buffer(size=9 * 16, usage=wgpu.BufferUsage.STORAGE | wgpu.BufferUsage.COPY_DST)
        mip = float(max(0, min(mips - 1, int(math.log2(max(1, size))) - 5)))
        params = dev.create_buffer_with_data(data=struct.pack("<4f", mip, 0, 0, 0), usage=wgpu.BufferUsage.UNIFORM)
        bg = dev.create_bind_group(layout=pipes.bgl_sh, entries=[
            {"binding": 0, "resource": self._env_view},
            {"binding": 1, "resource": self._env_sampler},
            {"binding": 2, "resource": {"buffer": self._sh_buf, "offset": 0, "size": 9 * 16}},
            {"binding": 3, "resource": {"buffer": params, "offset": 0, "size": 16}},
        ])
        enc = dev.create_command_encoder()
        cp = enc.begin_compute_pass()
        cp.set_pipeline(pipes.sh)
        cp.set_bind_group(0, bg)
        cp.dispatch_workgroups(1, 1, 1)
        cp.end()
        dev.queue.submit([enc.finish()])

    def _frame_bytes(self, view_proj: np.ndarray, cam: np.ndarray) -> bytes:
        full, dropped, uploaded = self._env_info
        paints = list(self._paints[:3]) or [bngm.DEFAULT_PAINT]
        while len(paints) < 3:
            paints.append(paints[-1])
        colors = b"".join(struct.pack("<4f", *_srgb_to_linear(p.base_color), 1.0) for p in paints)
        data = b"".join(struct.pack("<4f", p.roughness, p.metallic, p.clearcoat, p.clearcoat_roughness)
                        for p in paints)
        try:
            inv = np.linalg.inv(view_proj)
        except np.linalg.LinAlgError:
            inv = np.eye(4)
        return (_gpu_bytes(view_proj) + _gpu_bytes(inv)
                + struct.pack("<4f", *cam[:3], float(full))
                + struct.pack("<4f", 1.0, float(dropped), 0.0, float(uploaded))
                + colors + data + struct.pack("<4f", *self._ambient())
                + struct.pack("<4f", math.cos(self._world_yaw), math.sin(self._world_yaw), 0.0, 0.0))

    def _ambient(self) -> tuple:
        if not self._env_dynamic:
            return (0.0, 0.0, 0.0, 0.0)
        rig = envmod.load_lights(self._env_id)
        amb = rig.ambient if rig is not None else (0.0, 0.0, 0.0)
        return (*amb, 1.0)

    def _index_groups(self):
        model = self._model
        n = len(self._group_bounds)
        if model is None or not n:
            self._group_lows = self._group_highs = self._group_centers = None
            self._group_finite = None
            self._group_index = {}
        else:
            self._group_lows = np.array([lo for lo, _hi in self._group_bounds], dtype=np.float64).reshape(n, 3)
            self._group_highs = np.array([hi for _lo, hi in self._group_bounds], dtype=np.float64).reshape(n, 3)
            self._group_finite = (np.isfinite(self._group_lows).all(axis=1)
                                  & np.isfinite(self._group_highs).all(axis=1))
            self._group_centers = np.where(self._group_finite[:, None],
                                           (self._group_lows + self._group_highs) * 0.5, 0.0)
            self._group_index = {g.name: i for i, g in enumerate(model.groups[:n])}
        self._blend_idx = None
        self._blend_idx_of = None

    def _shown_bounds(self):
        if self._bounds_cache is not None:
            return self._bounds_cache[0]
        result = None
        if self._group_finite is not None:
            mask = self._group_finite.copy()
            if self._visible:
                groups = self._model.groups
                mask &= np.fromiter((groups[i].name in self._visible for i in range(len(mask))),
                                    dtype=bool, count=len(mask))
            if mask.any():
                result = self._group_lows[mask].min(axis=0), self._group_highs[mask].max(axis=0)
        self._bounds_cache = (result,)
        return result

    def _blend_order(self, rotation: np.ndarray) -> list:
        draws = self._draws_blend
        if self._blend_idx_of is not draws:
            self._blend_idx_of = draws
            self._blend_idx = np.array([self._group_index.get(d[2], -1) for d in draws], dtype=np.int64)
        if self._group_centers is None or not len(draws):
            return list(draws)
        idx = self._blend_idx
        depth_all = (self._group_centers - self._target) @ np.asarray(rotation[2], dtype=np.float64)
        depth_all = np.where(self._group_finite, depth_all, 0.0)
        depth = np.where(idx >= 0, depth_all[np.maximum(idx, 0)], 0.0).tolist()
        return [draws[i] for i in sorted(range(len(draws)), key=depth.__getitem__)]

    def _opaque_bundle(self, pipes):
        if not self._bundles_ok or self._vbuf is None or not self._draws_opaque:
            return None
        groups = tuple(self._bind_group_for(k) for k, _p, _r in self._draws_opaque)
        key = (self._vbuf, self._draws_opaque, self._frame_bg) + groups
        old = self._bundle_key
        if (self._bundle is not None and old is not None and len(old) == len(key)
                and all(a is b for a, b in zip(old, key))):
            return self._bundle
        try:
            be = self._gpu.device.create_render_bundle_encoder(
                color_formats=[_HDR_FORMAT], depth_stencil_format=_DEPTH_FORMAT, sample_count=_SAMPLES)
            be.set_bind_group(0, self._frame_bg)
            be.set_vertex_buffer(0, self._vbuf)
            be.set_vertex_buffer(1, self._cbuf)
            for (draw_key, pipe, ranges), group in zip(self._draws_opaque, groups):
                be.set_pipeline(getattr(pipes, pipe))
                be.set_bind_group(1, group)
                for first, count in ranges:
                    be.draw(count, 1, first, 0)
            self._bundle = be.finish()
            self._bundle_key = key
        except Exception as e:
            print(f"[WARNING] model preview (wgpu): render bundles unavailable, drawing directly: "
                  f"{type(e).__name__}: {e}")
            self._bundles_ok = False
            self._bundle = self._bundle_key = None
        return self._bundle

    def _level_lights(self, gy: float) -> list:
        rig = None if self._env_id == envmod.NEUTRAL else envmod.load_lights(self._env_id)
        if rig is None:
            return []
        frame = envmod.level_frame(self._env_id)
        self._world_yaw = frame.yaw if frame is not None else 0.0
        out = []
        for light in rig.lights[:_MAX_LIGHTS]:
            if frame is not None:
                pos = frame.world_to_preview(light.position) + np.array([0.0, gy, 0.0])
                travel = frame.dir_to_preview(light.direction)
            else:
                sx, sy, sz = rig.spawn
                px, py, pz = (light.position[0] - sx, light.position[1] - sy, light.position[2] - sz)
                dx, dy, dz = light.direction
                pos, travel = np.array([px, pz + gy, -py]), np.array([dx, dz, -dy])
            out.append((light.kind, pos, travel, light.color,
                        light.brightness, light.radius, light.cos_outer, light.inv_falloff, light.shadows))
        return out

    @staticmethod
    def _look_at(eye: np.ndarray, target: np.ndarray) -> np.ndarray:
        f = target - eye
        f = f / max(np.linalg.norm(f), 1e-9)
        up = np.array([0.0, 1.0, 0.0]) if abs(f[1]) < 0.95 else np.array([0.0, 0.0, 1.0])
        r = np.cross(f, up)
        r /= max(np.linalg.norm(r), 1e-9)
        u = np.cross(r, f)
        m = np.eye(4)
        m[0, :3], m[1, :3], m[2, :3] = r, u, -f
        m[:3, 3] = -m[:3, :3] @ eye
        return m

    def _shadow_view_proj(self, eye: np.ndarray, center: np.ndarray, radius: float) -> np.ndarray:
        d = float(np.linalg.norm(center - eye))
        d = max(d, radius * 1.05)
        half = math.degrees(math.asin(min(0.999, radius / d))) * 1.08
        near = max(0.05, d - radius * 1.2)
        far = d * 4.0 + radius * 4.0
        return _perspective(2.0 * half, 1.0, near, far) @ self._look_at(eye, center)

    def _prepare_level(self):
        bounds = self._shown_bounds()
        gy = float(bounds[0][1]) if bounds is not None else 0.0
        lights = self._level_lights(gy)
        if bounds is not None:
            center = (bounds[0] + bounds[1]) * 0.5
            radius = max(float(np.linalg.norm(bounds[1] - bounds[0])) * 0.5, 0.1)
        key = (self._env_id, round(gy, 4), None if bounds is None else
               (tuple(np.round(center, 3)), round(radius, 3)), len(lights), id(self._draws_opaque))
        if key == self._shadow_key:
            return gy, False
        self._shadow_key = key
        plan = []
        sky_layer = -1.0
        sky_vp = np.eye(4)
        if bounds is not None and self._draws_opaque:
            margin = radius + 2.5
            eye = center + np.array([0.0, 200.0, 0.0])
            sky_vp = _perspective(2.0 * math.degrees(math.atan(margin / 200.0)), 1.0, 150.0, 260.0) @ \
                self._look_at(eye, center)
            plan.append((-1, sky_vp))
            sky_layer = 0.0
        recs = []
        for i, (kind, pos, direction, color, bright, rad, cos_o, inv_f, casts) in enumerate(lights):
            layer = -1.0
            vp = np.eye(4)
            if casts and bounds is not None and self._draws_opaque and len(plan) < _MAX_SHADOWS:
                if kind == envmod.DIRECTIONAL:
                    eye = center - direction * 200.0
                else:
                    eye = pos
                reach = float(np.linalg.norm(center - eye))
                if kind == envmod.DIRECTIONAL or reach < rad + radius:
                    vp = self._shadow_view_proj(eye, center, radius)
                    layer = float(len(plan))
                    plan.append((i, vp))
            inv_r = 0.0 if kind == envmod.DIRECTIONAL else 1.0 / max(rad, 1e-6)
            recs.append(struct.pack("<16f", *pos, inv_r, *direction, float(kind), *color, bright,
                                    cos_o, inv_f, layer, 0.0) + _gpu_bytes(vp))
        head = struct.pack("<4f", float(len(recs)), sky_layer, 1.0 / _SHADOW_SIZE, 0.0) + _gpu_bytes(sky_vp)
        self._light_data = head + b"".join(recs)
        self._shadow_plan = plan
        return gy, True

    def _draw_shadows(self, enc):
        gpu = self._gpu
        dev = gpu.device
        pipes = gpu.pipes()
        for layer, (_light, vp) in enumerate(self._shadow_plan):
            dev.queue.write_buffer(self._shadow_ubo, 256 * layer, _gpu_bytes(vp))
        for layer in range(len(self._shadow_plan)):
            rp = enc.begin_render_pass(color_attachments=[], depth_stencil_attachment={
                "view": self._shadow_views[layer], "depth_clear_value": 1.0,
                "depth_load_op": "clear", "depth_store_op": "store",
            })
            if self._vbuf is not None:
                rp.set_pipeline(pipes.shadow)
                rp.set_bind_group(0, self._shadow_bgs[layer])
                rp.set_vertex_buffer(0, self._vbuf)
                for _key, _pipe, ranges in self._draws_opaque:
                    for first, count in ranges:
                        rp.draw(count, 1, first, 0)
            rp.end()

    def _prepare_scene(self, gy: float):
        if self._scene_env != self._env_id:
            self._scene_env = self._env_id
            self._scene_meshes = [] if self._env_id == envmod.NEUTRAL else envmod.load_scenery(self._env_id)
            self._scene_mats = {}
            for mesh in self._scene_meshes:
                name = f"\0scene:{mesh.material}"
                if name in self._scene_mats or mesh.bng is None:
                    continue
                images = {}
                for vpath, rgba in mesh.images.items():
                    h, w = rgba.shape[:2]
                    images[vpath] = QImage(rgba.data, w, h, w * 4, QImage.Format_RGBA8888).copy()
                self._scene_mats[name] = bngm.LoadedMaterial(mesh.bng, images, dict(mesh.srgb))
            self._mat_groups = {k: v for k, v in self._mat_groups.items()
                                if not (k[0] == "layered" and str(k[1]).startswith("\0scene:"))}
            self._scene_y = None
            self._capture_key = None
        if self._scene_y is not None and abs(self._scene_y - gy) < 1e-4:
            return
        self._scene_y = gy
        self._capture_key = None
        blocks, cblocks, draws, cursor = [], [], [], 0
        for mesh in self._scene_meshes:
            name = f"\0scene:{mesh.material}"
            loaded = self._scene_mats.get(name)
            if loaded is None or not len(mesh.vertices):
                continue
            block = mesh.vertices.copy()
            block[:, 1] += gy
            blocks.append(block)
            colors = getattr(mesh, "colors", None)
            cblocks.append(colors if colors is not None and len(colors) == block.shape[0]
                           else np.full((block.shape[0], 4), 255, dtype=np.uint8))
            material = loaded.material
            pipe = ("blend" + _blend_op(material) if material.translucent
                    else ("decal_opaque" if material.alpha_test else "opaque"))
            draws.append((("layered", name), pipe, cursor, block.shape[0], getattr(mesh, "hide_group", "")))
            cursor += block.shape[0]
        if not blocks:
            e = 60.0
            quad = np.array([[-e, gy, -e], [e, gy, -e], [e, gy, e], [-e, gy, -e], [e, gy, e], [-e, gy, e]],
                            dtype=np.float32)
            block = np.zeros((6, 12), dtype=np.float32)
            block[:, 0:3] = quad
            block[:, 4] = 1.0
            blocks.append(block)
            cblocks.append(np.full((6, 4), 255, dtype=np.uint8))
            draws.append((("catcher",), "opaque", 0, 6, ""))
        data = np.ascontiguousarray(np.concatenate(blocks, axis=0), dtype=np.float32)
        self._scene_extent = float(np.abs(data[:, 0:3]).max()) if len(data) else 100.0
        gpu = self._gpu
        self._scene_vbuf = gpu.device.create_buffer_with_data(data=data.tobytes(),
                                                              usage=gpu.wgpu.BufferUsage.VERTEX)
        cdata = np.ascontiguousarray(np.concatenate(cblocks, axis=0), dtype=np.uint8)
        self._scene_cbuf = gpu.device.create_buffer_with_data(data=cdata.tobytes(),
                                                              usage=gpu.wgpu.BufferUsage.VERTEX)
        self._scene_draws = draws

    def _draw_scene(self, rp, pipes, blended: bool, capture: bool = False):
        if self._scene_vbuf is None or not self._scene_draws:
            return
        rp.set_vertex_buffer(0, self._scene_vbuf)
        rp.set_vertex_buffer(1, self._scene_cbuf)
        hidden = self._scene_hidden if not capture else set()
        for draw_key, pipe, first, count, group in self._scene_draws:
            if pipe.startswith("blend") != blended or (group and group in hidden):
                continue
            if capture:
                if draw_key[0] == "catcher":
                    continue
                pipe = "cap_" + pipe
            rp.set_pipeline(getattr(pipes, pipe))
            rp.set_bind_group(1, self._bind_group_for(draw_key))
            rp.draw(count, 1, first, 0)

    def _capture_environment(self, center: np.ndarray):
        gpu = self._gpu
        wgpu, dev = gpu.wgpu, gpu.device
        pipes = gpu.pipes()
        c = self._capture
        if c is None:
            c = {}
            c["depth"] = dev.create_texture(size=(_CAPTURE_SIZE, _CAPTURE_SIZE, 1), format=_DEPTH_FORMAT,
                                            usage=wgpu.TextureUsage.RENDER_ATTACHMENT)
            c["depth_view"] = c["depth"].create_view()
            black = dev.create_texture(size=(1, 1, 6), format=_HDR_FORMAT, dimension="2d",
                                       usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.COPY_DST)
            for face in range(6):
                dev.queue.write_texture({"texture": black, "mip_level": 0, "origin": (0, 0, face)},
                                        bytes(8), {"offset": 0, "bytes_per_row": 8, "rows_per_image": 1}, (1, 1, 1))
            c["black"] = black.create_view(dimension="cube")
            c["sh"] = dev.create_buffer_with_data(data=bytes(9 * 16), usage=wgpu.BufferUsage.STORAGE)
            c["ubo"] = dev.create_buffer(size=_FRAME_STRIDE * 6, usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST)
            c["ds_sampler"] = dev.create_sampler(mag_filter="linear", min_filter="linear")
            c["rad"] = dev.create_texture(
                size=(_CAPTURE_SIZE, _CAPTURE_SIZE, 6), format=_HDR_FORMAT, mip_level_count=_CAPTURE_MIPS,
                dimension="2d", usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.RENDER_ATTACHMENT)
            c["rad_view"] = c["rad"].create_view(dimension="cube")
            c["pf_ubo"] = dev.create_buffer(size=256 * 6 * _CAPTURE_MIPS,
                                            usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST)
            params = bytearray(256 * 6 * _CAPTURE_MIPS)
            for mip in range(_CAPTURE_MIPS):
                for face in range(6):
                    struct.pack_into("<4f", params, 256 * (mip * 6 + face), float(face),
                                     mip / (_CAPTURE_MIPS - 1), float(_CAPTURE_SIZE),
                                     float(max(1, _CAPTURE_SIZE >> mip)))
            dev.queue.write_buffer(c["pf_ubo"], 0, bytes(params))
            c["pf_bgs"] = [dev.create_bind_group(layout=pipes.bgl_pf, entries=[
                {"binding": 0, "resource": c["rad_view"]},
                {"binding": 1, "resource": self._env_sampler},
                {"binding": 2, "resource": {"buffer": c["pf_ubo"], "offset": 256 * i, "size": 16}},
            ]) for i in range(6 * _CAPTURE_MIPS)]
            self._capture = c
        if c.get("frame_light") is not self._light_buf or c.get("frame_shadow") is not self._shadow_view:
            c["frame_light"], c["frame_shadow"] = self._light_buf, self._shadow_view
            c["bgs"] = [dev.create_bind_group(layout=pipes.bgl_frame, entries=[
                {"binding": 0, "resource": {"buffer": c["ubo"], "offset": _FRAME_STRIDE * f, "size": _FRAME_SIZE}},
                {"binding": 1, "resource": c["black"]},
                {"binding": 2, "resource": self._env_sampler},
                {"binding": 3, "resource": {"buffer": c["sh"], "offset": 0, "size": 9 * 16}},
                {"binding": 4, "resource": {"buffer": self._light_buf, "offset": 0, "size": _LIGHT_BUF_SIZE}},
                {"binding": 5, "resource": self._shadow_view},
                {"binding": 6, "resource": self._shadow_sampler},
            ]) for f in range(6)]

        cy, sy = math.cos(self._world_yaw), math.sin(self._world_yaw)

        def to_p(v):
            x, y = cy * v[0] + sy * v[1], -sy * v[0] + cy * v[1]
            return np.array([x, v[2], -y], dtype=np.float64)

        proj = _perspective(90.0, 1.0, 0.05, max(400.0, self._scene_extent * 1.8))
        enc = dev.create_command_encoder()
        for face, (fwd, right, down) in enumerate(_CUBE_FACES):
            f, r, d = to_p(fwd), to_p(right), to_p(down)
            view = np.eye(4)
            view[0, :3], view[1, :3], view[2, :3] = r, -d, -f
            view[:3, 3] = -view[:3, :3] @ center
            dev.queue.write_buffer(c["ubo"], _FRAME_STRIDE * face, self._frame_bytes(proj @ view, center))
            target = c["rad"].create_view(dimension="2d", base_mip_level=0, mip_level_count=1,
                                          base_array_layer=face, array_layer_count=1)
            rp = enc.begin_render_pass(
                color_attachments=[{"view": target, "clear_value": (0.0, 0.0, 0.0, 1.0),
                                    "load_op": "clear", "store_op": "store"}],
                depth_stencil_attachment={"view": c["depth_view"], "depth_clear_value": 1.0,
                                          "depth_load_op": "clear", "depth_store_op": "discard"})
            rp.set_viewport(0, 0, _CAPTURE_SIZE, _CAPTURE_SIZE, 0.0, 1.0)
            rp.set_bind_group(0, c["bgs"][face])
            self._draw_scene(rp, pipes, blended=False, capture=True)
            self._draw_scene(rp, pipes, blended=True, capture=True)
            rp.end()
        for mip in range(1, _CAPTURE_MIPS):
            for face in range(6):
                src = c["rad"].create_view(dimension="2d", base_mip_level=mip - 1, mip_level_count=1,
                                           base_array_layer=face, array_layer_count=1)
                dst = c["rad"].create_view(dimension="2d", base_mip_level=mip, mip_level_count=1,
                                           base_array_layer=face, array_layer_count=1)
                bg = dev.create_bind_group(layout=pipes.bgl_ds, entries=[
                    {"binding": 0, "resource": src}, {"binding": 1, "resource": c["ds_sampler"]}])
                rp = enc.begin_render_pass(color_attachments=[{
                    "view": dst, "clear_value": (0.0, 0.0, 0.0, 1.0), "load_op": "clear", "store_op": "store"}])
                rp.set_pipeline(pipes.downsample)
                rp.set_bind_group(0, bg)
                rp.draw(3, 1, 0, 0)
                rp.end()
        for mip in range(_CAPTURE_MIPS):
            size = max(1, _CAPTURE_SIZE >> mip)
            for face in range(6):
                dst = self._env_tex.create_view(dimension="2d", base_mip_level=mip, mip_level_count=1,
                                                base_array_layer=face, array_layer_count=1)
                rp = enc.begin_render_pass(color_attachments=[{
                    "view": dst, "clear_value": (0.0, 0.0, 0.0, 1.0), "load_op": "clear", "store_op": "store"}])
                rp.set_viewport(0, 0, size, size, 0.0, 1.0)
                rp.set_pipeline(pipes.prefilter)
                rp.set_bind_group(0, c["pf_bgs"][mip * 6 + face])
                rp.draw(3, 1, 0, 0)
                rp.end()
        dev.queue.submit([enc.finish()])
        self._compute_sh(_CAPTURE_SIZE, _CAPTURE_MIPS)

    def _skin_group(self, images: dict, material, prefix: str):
        gpu = self._gpu
        has = lambda n: n in images
        srgb = {"albedo": True, "detail": False, "palette": True, "surface": False, "under": True, "mask": False}
        views = []
        for n in ("albedo", "detail", "palette", "surface", "under", "mask"):
            views.append(self._texture_view(images[n], srgb[n], (prefix, n, id(images[n])))
                         if has(n) else self._dummy_view)
        uv_flags = 0.0
        if material is not None:
            if has("mask"):
                uv_flags += 1.0 + (2.0 if getattr(material, "mask_uv0", False) else 0.0)
            if getattr(material, "surface_uv0", False):
                uv_flags += 4.0
            if getattr(material, "under_uv0", False):
                uv_flags += 8.0
            if has("detail") and getattr(material, "detail_uv0", False):
                uv_flags += 16.0
            mat_vals = (material.roughness, material.metallic, material.clearcoat, material.retroreflectivity)
            det = (float(material.detail_scale[0]), float(material.detail_scale[1]),
                   material.clearcoat_roughness, 0.0)
        else:
            mat_vals = (0.6, 0.0, 0.0, 0.0)
            det = (1.0, 1.0, 0.0, 0.0)
        pal = [_srgb_to_linear(c) for c in self._palette_colors] + [(1.0, 1.0, 1.0)] * 3
        skin = (
            (1.0 if has("albedo") else 0.0, 1.0 if has("detail") else 0.0,
             1.0 if has("surface") else 0.0, 1.0 if has("palette") else 0.0),
            (1.0 if has("under") else 0.0, 1.0 if has("mask") else 0.0, uv_flags, 0.0),
            mat_vals, det, (*pal[0], 0.0), (*pal[1], 0.0), (*pal[2], 0.0),
        )
        flags = S.F_CLEARCOAT
        data = _mat_bytes(S.MODE_SKIN, flags, flat=_srgb_to_linear(self._base), skin=skin)
        return data, views

    def _material_entry(self, draw_key: tuple):
        kind = draw_key[0]
        if kind == "skin":
            return self._skin_group(self._skin_images, self._material, "skin")
        if kind == "variant":
            return self._skin_group(self._variant_images, self._variant_material, "variant")
        if kind == "catcher":
            return _mat_bytes(S.MODE_CATCHER), []
        if kind == "layered":
            loaded = self._layered_of(draw_key[1])
            material = loaded.material
            slot_of: dict = {}
            views = []
            for vpath in material.textures():
                if len(views) >= self._gpu.slots:
                    print(f"[WARNING] model preview (wgpu): {material.name}: more maps than texture slots, "
                          f"{vpath} not drawn")
                    continue
                if vpath in (SKIN_VPATH, VARIANT_VPATH):
                    images = self._skin_images if vpath == SKIN_VPATH else self._variant_images
                    image, cache = images.get("albedo"), ("skin" if vpath == SKIN_VPATH else "variant", "tpl")
                elif str(draw_key[1]).startswith(_WIN):
                    image, cache = loaded.images.get(vpath), ("window", vpath)
                else:
                    image, cache = loaded.images.get(vpath), ("layered", vpath)
                if image is None:
                    continue
                slot_of[vpath] = len(views)
                views.append(self._texture_view(image, bool(loaded.srgb.get(vpath)), cache))
            layers = b"".join(_layer_bytes(layer, slot_of) for layer in material.layers[:4])
            flags = 0
            if material.alpha_test:
                flags |= S.F_ALPHA_TEST
            if material.translucent:
                flags |= S.F_TRANSLUCENT
                if material.premul:
                    flags |= S.F_PREMUL
            if material.clear_coat:
                flags |= S.F_CLEARCOAT
            if str(draw_key[1]).startswith(_WIN_IN):
                flags |= S.F_BACK_ONLY
            elif not material.double_sided:
                flags |= S.F_SINGLE_SIDED
            if str(draw_key[1]).startswith("\0scene:"):
                if self._env_dynamic:
                    flags |= S.F_NO_IBL
                if any(layer.flags & bngm.FLAG_VERTEX_COLOR for layer in material.layers[:4]):
                    flags |= S.F_VERTEX_COLOR
            data = _mat_bytes(S.MODE_LAYERED, flags, alpha_ref=material.alpha_ref,
                              layers=layers, layer_count=min(4, len(material.layers)))
            return data, views
        if kind == "legacy":
            material = self._smat_materials[draw_key[1]]
            views = [self._dummy_view] * 4
            if material.albedo is not None and not material.albedo.isNull():
                views[0] = self._texture_view(self._fit(material.albedo, 1024), True, ("legacy", draw_key[1], "a"))
            if material.surface is not None and not material.surface.isNull():
                views[3] = self._texture_view(self._fit(material.surface, 1024), False, ("legacy", draw_key[1], "s"))
            flags = 0
            mode = surface_material_mode(material)
            if mode == "alpha_test":
                flags |= S.F_ALPHA_TEST
            if mode == "blend":
                flags |= S.F_TRANSLUCENT
            if material.clearcoat > 0:
                flags |= S.F_CLEARCOAT
            skin = ((1.0 if views[0] is not self._dummy_view else 0.0, 0.0,
                     1.0 if views[3] is not self._dummy_view else 0.0, 0.0),
                    (0.0, 0.0, 0.0, 0.0),
                    (material.roughness, material.metallic, material.clearcoat, 0.0),
                    (1.0, 1.0, material.clearcoat_roughness, 0.0))
            data = _mat_bytes(S.MODE_LEGACY, flags, alpha_ref=getattr(material, "alpha_ref", 0.5),
                              flat=_srgb_to_linear(self._plain_base), skin=skin)
            return data, views
        if kind == "glass":
            return _mat_bytes(S.MODE_FLAT, S.F_TRANSLUCENT | S.F_CLEARCOAT, alpha_mul=0.38,
                              flat=_srgb_to_linear(self._glass_base), flat_rough=0.05,
                              skin=((0, 0, 0, 0),) * 4), []
        color = self._plain_base if kind == "plain" else self._base
        return _mat_bytes(S.MODE_FLAT, 0, flat=_srgb_to_linear(color), flat_rough=0.55), []

    def _bind_group_for(self, draw_key: tuple):
        entry = self._mat_groups.get(draw_key)
        if entry is not None:
            return entry[1]
        gpu = self._gpu
        wgpu, dev = gpu.wgpu, gpu.device
        data, views = self._material_entry(draw_key)
        if draw_key[0] == "glass":
            data = bytearray(data)
            struct.pack_into("<4f", data, 48 + 4 * _LAYER_SIZE + 32, 0.05, 0.0, 1.0, 0.0)
            struct.pack_into("<4f", data, 48 + 4 * _LAYER_SIZE + 48, 1.0, 1.0, 0.02, 0.0)
            data = bytes(data)
        ubuf = dev.create_buffer_with_data(data=data, usage=wgpu.BufferUsage.UNIFORM)
        views = list(views) + [self._dummy_view] * (gpu.slots - len(views))
        entries = [
            {"binding": 0, "resource": {"buffer": ubuf, "offset": 0, "size": _MAT_SIZE}},
            {"binding": 1, "resource": self._sampler},
        ]
        entries += [{"binding": 2 + i, "resource": v} for i, v in enumerate(views[:gpu.slots])]
        group = dev.create_bind_group(layout=gpu.pipes().bgl_mat, entries=entries)
        self._mat_groups[draw_key] = (ubuf, group)
        return group

    def _upload(self):
        gpu = self._gpu
        wgpu, dev = gpu.wgpu, gpu.device
        if self._model_dirty:
            self._model_dirty = False
            self._vbuf = None
            if self._model is not None:
                data = np.ascontiguousarray(self._model.vertices, dtype=np.float32)
                if data.ndim != 2 or data.shape[1] < 12:
                    pad = np.zeros((data.shape[0], 12), dtype=np.float32)
                    pad[:, :data.shape[1]] = data
                    pad[:, 10:12] = data[:, 8:10]
                    data = pad
                if data.nbytes > gpu.max_buffer:
                    raise WgpuUnavailable(
                        f"Model is too large for this GPU ({data.nbytes // (1024 * 1024)} MB vertex data, "
                        f"limit {gpu.max_buffer // (1024 * 1024)} MB).")
                self._vbuf = dev.create_buffer_with_data(data=data.tobytes(), usage=wgpu.BufferUsage.VERTEX)
                self._cbuf = dev.create_buffer_with_data(data=b"\xff" * (4 * data.shape[0]),
                                                         usage=wgpu.BufferUsage.VERTEX)
        if self._env_dirty:
            self._env_dirty = False
            self._upload_environment()
        if self._skin_dirty:
            self._skin_dirty = False
            self._drop_textures("skin")
            self._mat_groups = {k: v for k, v in self._mat_groups.items()
                                if k != ("skin",) and not _is_tpl_key(k)}
        if self._variant_dirty:
            self._variant_dirty = False
            self._drop_textures("variant")
            self._mat_groups = {k: v for k, v in self._mat_groups.items()
                                if k != ("variant",) and not _is_tpl_key(k)}
        if self._layered_dirty:
            self._layered_dirty = False
            self._drop_changed_layered()
            self._mat_groups = {k: v for k, v in self._mat_groups.items() if k[0] != "layered"}
        if self._smat_dirty:
            self._smat_dirty = False
            self._drop_textures("legacy")
            self._mat_groups = {k: v for k, v in self._mat_groups.items() if k[0] != "legacy"}
        if self._frame_ubo is None:
            self._frame_ubo = dev.create_buffer(size=_FRAME_SIZE,
                                                usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST)
            self._ex_buf = dev.create_buffer(size=16, usage=wgpu.BufferUsage.STORAGE | wgpu.BufferUsage.COPY_DST
                                             | wgpu.BufferUsage.COPY_SRC)
            self._still_ex_buf = dev.create_buffer(size=16, usage=wgpu.BufferUsage.STORAGE
                                                   | wgpu.BufferUsage.COPY_DST)
            self._still_targets = None
            self._ex_ubo = dev.create_buffer(size=48, usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST)
            self._light_buf = dev.create_buffer(size=_LIGHT_BUF_SIZE,
                                                usage=wgpu.BufferUsage.STORAGE | wgpu.BufferUsage.COPY_DST)
            self._shadow_tex = dev.create_texture(
                size=(_SHADOW_SIZE, _SHADOW_SIZE, _MAX_SHADOWS), format=_SHADOW_FORMAT, dimension="2d",
                usage=wgpu.TextureUsage.RENDER_ATTACHMENT | wgpu.TextureUsage.TEXTURE_BINDING)
            self._shadow_view = self._shadow_tex.create_view(dimension="2d-array")
            self._shadow_views = [self._shadow_tex.create_view(dimension="2d", base_array_layer=i,
                                                               array_layer_count=1)
                                  for i in range(_MAX_SHADOWS)]
            self._shadow_ubo = dev.create_buffer(size=256 * _MAX_SHADOWS,
                                                 usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST)
            self._shadow_bgs = [dev.create_bind_group(layout=gpu.pipes().bgl_shadow, entries=[
                {"binding": 0, "resource": {"buffer": self._shadow_ubo, "offset": 256 * i, "size": 64}}])
                for i in range(_MAX_SHADOWS)]
            self._shadow_key = None
            self._frame_bg = None
        if self._frame_bg is None:
            self._frame_bg = dev.create_bind_group(layout=gpu.pipes().bgl_frame, entries=[
                {"binding": 0, "resource": {"buffer": self._frame_ubo, "offset": 0, "size": _FRAME_SIZE}},
                {"binding": 1, "resource": self._env_view},
                {"binding": 2, "resource": self._env_sampler},
                {"binding": 3, "resource": {"buffer": self._sh_buf, "offset": 0, "size": 9 * 16}},
                {"binding": 4, "resource": {"buffer": self._light_buf, "offset": 0, "size": _LIGHT_BUF_SIZE}},
                {"binding": 5, "resource": self._shadow_view},
                {"binding": 6, "resource": self._shadow_sampler},
            ])

    def _ensure_targets(self, w: int, h: int, slot: str = "_targets") -> dict:
        current = getattr(self, slot)
        if current is not None and current["w"] == w and current["h"] == h:
            return current
        if current is not None and slot != "_targets":
            setattr(self, slot, None)
            _destroy_targets(current)
        gpu = self._gpu
        wgpu, dev = gpu.wgpu, gpu.device
        pipes = gpu.pipes()
        pw = ((w + 63) // 64) * 64
        att = wgpu.TextureUsage.RENDER_ATTACHMENT
        msaa = dev.create_texture(size=(pw, h, 1), format=_HDR_FORMAT, usage=att, sample_count=_SAMPLES)
        hdr = dev.create_texture(size=(pw, h, 1), format=_HDR_FORMAT,
                                 usage=att | wgpu.TextureUsage.TEXTURE_BINDING)
        depth = dev.create_texture(size=(pw, h, 1), format=_DEPTH_FORMAT, usage=att, sample_count=_SAMPLES)
        ldr = dev.create_texture(size=(pw, h, 1), format=_LDR_FORMAT, usage=att | wgpu.TextureUsage.COPY_SRC)
        readback = dev.create_buffer(size=pw * 4 * h, usage=wgpu.BufferUsage.MAP_READ | wgpu.BufferUsage.COPY_DST)
        hdr_view = hdr.create_view()
        ex_buf = self._ex_buf if slot == "_targets" else self._still_ex_buf
        t = {
            "w": w, "h": h, "pw": pw, "msaa": msaa, "msaa_view": msaa.create_view(),
            "hdr": hdr, "hdr_view": hdr_view, "depth": depth, "depth_view": depth.create_view(),
            "ldr": ldr, "ldr_view": ldr.create_view(), "readback": readback,
        }
        t["ex_bg"] = dev.create_bind_group(layout=pipes.bgl_exposure, entries=[
            {"binding": 0, "resource": hdr_view},
            {"binding": 1, "resource": {"buffer": ex_buf, "offset": 0, "size": 16}},
            {"binding": 2, "resource": {"buffer": self._ex_ubo, "offset": 0, "size": 48}},
        ])
        t["tm_bg"] = dev.create_bind_group(layout=pipes.bgl_tonemap, entries=[
            {"binding": 0, "resource": hdr_view},
            {"binding": 1, "resource": {"buffer": ex_buf, "offset": 0, "size": 16}},
        ])
        setattr(self, slot, t)
        return t

    def _matrices(self, w: int, h: int):
        rot = _rot_axis(self._pitch, 0) @ _rot_axis(self._yaw, 1)
        view = _translate((0.0, 0.0, -self._distance)) @ rot @ _translate(-self._target)
        near = max(self._radius * 0.02, 0.005)
        far = self._distance + self._radius * 40.0
        if self._scene_draws or self._scene_vbuf is not None:
            far = max(far, self._distance + self._scene_extent * 1.8)
        proj = _perspective(_FOV, w / max(h, 1), near, far)
        cam = np.linalg.inv(view)[:3, 3]
        return proj @ view, cam

    def _render(self, size: tuple[int, int] | None = None, meter: bool = True) -> QImage | None:
        if not self._ensure_gpu():
            return None
        gpu = self._gpu
        wgpu, dev = gpu.wgpu, gpu.device
        pipes = gpu.pipes()
        if size is None:
            dpr = self.devicePixelRatioF()
            w, h = max(1, int(self.width() * dpr)), max(1, int(self.height() * dpr))
        else:
            dpr = 1.0
            w, h = max(1, int(size[0])), max(1, int(size[1]))
        self._upload()
        t = self._ensure_targets(w, h, "_targets" if size is None else "_still_targets")

        gy, shadows_changed = self._prepare_level()
        self._prepare_scene(gy)
        view_proj, cam = self._matrices(w, h)
        self._scene_hidden = (envmod.hidden_groups(self._env_id, cam, gy)
                              if self._scene_meshes else set())
        dev.queue.write_buffer(self._frame_ubo, 0, self._frame_bytes(view_proj, cam))
        dev.queue.write_buffer(self._light_buf, 0, self._light_data)
        dev.queue.write_buffer(self._ex_ubo, 0, struct.pack(
            "<12f", _EXPOSURE_TARGET, 2.0 ** self._ev, _EXPOSURE_LOW, _EXPOSURE_HIGH,
            float(w), float(h), *_EXPOSURE_RANGE,
            0.0 if (self._auto_exposure and meter) else 1.0, 0.0, 0.0, 0.0))

        enc = dev.create_command_encoder()
        if size is not None and meter:
            enc.copy_buffer_to_buffer(self._ex_buf, 0, self._still_ex_buf, 0, 16)
        if shadows_changed:
            self._draw_shadows(enc)
        if self._env_dynamic:
            bounds = self._shown_bounds()
            center = (bounds[0] + bounds[1]) * 0.5 if bounds is not None else np.array([0.0, gy + 0.8, 0.0])
            key = (self._env_id, tuple(np.round(center, 2)), round(gy, 4))
            if key != self._capture_key or shadows_changed:
                dev.queue.submit([enc.finish()])
                self._capture_environment(center)
                self._capture_key = key
                enc = dev.create_command_encoder()
        rp = enc.begin_render_pass(
            color_attachments=[{
                "view": t["msaa_view"], "resolve_target": t["hdr_view"],
                "clear_value": (0.0, 0.0, 0.0, 1.0), "load_op": "clear", "store_op": "discard",
            }],
            depth_stencil_attachment={
                "view": t["depth_view"], "depth_clear_value": 1.0,
                "depth_load_op": "clear", "depth_store_op": "discard",
            },
        )
        rp.set_viewport(0, 0, w, h, 0.0, 1.0)
        rp.set_scissor_rect(0, 0, w, h)
        rp.set_bind_group(0, self._frame_bg)
        rp.set_pipeline(pipes.sky)
        rp.draw(3, 1, 0, 0)
        self._draw_scene(rp, pipes, blended=False)
        if self._vbuf is not None and self._draws_opaque:
            bundle = self._opaque_bundle(pipes)
            if bundle is not None:
                rp.execute_bundles([bundle])
                rp.set_bind_group(0, self._frame_bg)
            else:
                rp.set_vertex_buffer(0, self._vbuf)
                rp.set_vertex_buffer(1, self._cbuf)
                for draw_key, pipe, ranges in self._draws_opaque:
                    rp.set_pipeline(getattr(pipes, pipe))
                    rp.set_bind_group(1, self._bind_group_for(draw_key))
                    for first, count in ranges:
                        rp.draw(count, 1, first, 0)
        self._draw_scene(rp, pipes, blended=True)
        if self._vbuf is not None and self._draws_blend:
            rp.set_vertex_buffer(0, self._vbuf)
            rp.set_vertex_buffer(1, self._cbuf)
            rotation = (_rot_axis(self._pitch, 0) @ _rot_axis(self._yaw, 1))[:3, :3]
            for draw_key, pipe, name, first, count in self._blend_order(rotation):
                rp.set_pipeline(getattr(pipes, pipe))
                rp.set_bind_group(1, self._bind_group_for(draw_key))
                rp.draw(count, 1, first, 0)
        rp.end()

        cp = enc.begin_compute_pass()
        cp.set_pipeline(pipes.exposure)
        cp.set_bind_group(0, t["ex_bg"])
        cp.dispatch_workgroups(1, 1, 1)
        cp.end()

        tp = enc.begin_render_pass(color_attachments=[{
            "view": t["ldr_view"], "clear_value": (0.0, 0.0, 0.0, 1.0),
            "load_op": "clear", "store_op": "store",
        }])
        tp.set_pipeline(pipes.tonemap)
        tp.set_bind_group(0, t["tm_bg"])
        tp.draw(3, 1, 0, 0)
        tp.end()

        pw = t["pw"]
        enc.copy_texture_to_buffer(
            {"texture": t["ldr"], "mip_level": 0, "origin": (0, 0, 0)},
            {"buffer": t["readback"], "offset": 0, "bytes_per_row": pw * 4, "rows_per_image": h},
            (pw, h, 1),
        )
        dev.queue.submit([enc.finish()])
        readback = t["readback"]
        readback.map_sync(wgpu.MapMode.READ)
        try:
            raw = readback.read_mapped(copy=False)
            img = QImage(raw, w, h, pw * 4, _FRAME_QFORMAT).copy()
            del raw
        finally:
            readback.unmap()
        img.setDevicePixelRatio(dpr)
        return img

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            if (self._dirty or self._frame is None or self._frame_size_changed()) \
                    and _warming(self._backend, self._env_id):
                QTimer.singleShot(30, self.update)
                if self._frame is not None:
                    painter.drawImage(0, 0, self._frame)
                else:
                    painter.fillRect(self.rect(), self._bg)
                return
            if self._dirty or self._frame is None or self._frame_size_changed():
                try:
                    frame = self._render()
                except Exception as e:
                    traceback.print_exc()
                    self._fail(f"{type(e).__name__}: {e}")
                    frame = None
                if frame is not None:
                    self._frame = frame
                    self._dirty = False
            if self._frame is not None:
                painter.drawImage(0, 0, self._frame)
            else:
                painter.fillRect(self.rect(), self._bg)
        finally:
            painter.end()

    def _frame_size_changed(self) -> bool:
        if self._frame is None:
            return True
        dpr = self.devicePixelRatioF()
        return (self._frame.width() != max(1, int(self.width() * dpr))
                or self._frame.height() != max(1, int(self.height() * dpr)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._invalidate()

    def mousePressEvent(self, event):
        self._last_pos = event.position().toPoint()

    def mouseMoveEvent(self, event):
        pos = event.position().toPoint()
        dx = pos.x() - self._last_pos.x()
        dy = pos.y() - self._last_pos.y()
        self._last_pos = pos
        if event.buttons() & Qt.LeftButton:
            self._yaw += dx * 0.45
            self._pitch = max(-89.0, min(89.0, self._pitch + dy * 0.45))
        elif event.buttons() & (Qt.RightButton | Qt.MiddleButton):
            rot = _rot_axis(self._pitch, 0) @ _rot_axis(self._yaw, 1)
            right, up = rot[0, :3], rot[1, :3]
            scale = self._distance * 0.0016
            self._target = self._target - right * (dx * scale) + up * (dy * scale)
        self._invalidate()

    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120.0
        self._distance = max(self._radius * 0.15, min(self._radius * 20.0, self._distance * (0.88 ** steps)))
        self._invalidate()

    def mouseDoubleClickEvent(self, event):
        self.reset_view()
