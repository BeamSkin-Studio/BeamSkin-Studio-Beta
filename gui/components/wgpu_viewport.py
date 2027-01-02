from __future__ import annotations

import functools
import math
import platform
import struct
import sys
import threading
import time
import traceback
import weakref
from collections import OrderedDict
from dataclasses import replace

import numpy as np
from PySide6.QtCore import QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from core.model_preview import bng_material as bngm
from core.model_preview import dae_text
from core.model_preview import environment as envmod
from core.model_preview import limits
from core.model_preview import mip_cache
from core.model_preview.block_texture import BlockTexture, LoneBlocks, ValueMap, as_drawn
from core.model_preview.configs import exposure_compensation
from core.model_preview.dae_geometry import PreviewModel
from core.model_preview.skin_template import SKIN_VPATH, VARIANT_VPATH, placeholder_of
from gui.components import wgpu_compiler, wgpu_decode, wgpu_mips, wgpu_numbers, wgpu_raw, wgpu_uploads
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
_FRAME_EXPOSURE = 280
_FRAME_STRIDE = 512
_MAX_LIGHTS = 64
_LIGHT_HEAD = 5
_LIGHT_STRIDE = 10
_LIGHT_BUF_SIZE = (_LIGHT_HEAD + _MAX_LIGHTS * _LIGHT_STRIDE) * 16
_SHADOW_FORMAT = "depth32float"
_SHADOW_SIZE = 1024
_MAX_SHADOWS = 24
_MASK_FORMAT = "rgba8unorm-srgb"
_ROOM_LIGHT_BAKED = 0.070
_ROOM_LIGHT_FLAT = 0.42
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
_MAX_SLOTS = 24
_FOV = 44.0
_STILL_MAX_PIXELS = 3840 * 2160

_EXPOSURE_TARGET = 0.70
_EXPOSURE_RANGE = (2.0 ** -14, 2.0 ** 10)
_FIXED_EXPOSURE = {envmod.SHOWROOM: 2.0 ** -8.3 / bngm.NITS_TO_SCENE}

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


def _own_system() -> str:
    ranks = _BACKEND_RANK.get(platform.system(), {})
    return min(ranks, key=ranks.get, default="")


def _pick_adapter(wgpu, backend: str | None, compiler: str = ""):
    system_rank = _BACKEND_RANK.get(platform.system(), {})

    def rank(a):
        i = _info(a)
        return (_TYPE_RANK.get(str(i.get("adapter_type", "Unknown")), 3),
                system_rank.get(str(i.get("backend_type", "")), 2))

    if compiler:
        best = min(wgpu_raw.adapters("D3D12", compiler), key=rank, default=None)
        if best is None or _info(best).get("adapter_type") == "CPU":
            raise WgpuUnavailable("no graphics card with the newer shader compiler")
        return best
    system = backend or _own_system()
    if system_rank.get(system, 3) < 3:
        try:
            best = min(wgpu_raw.adapters(system), key=rank, default=None)
            if best is not None and (backend or _info(best).get("adapter_type") != "CPU"):
                return best
        except Exception as e:
            print(f"[DEBUG] wgpu: starting all graphics systems ({type(e).__name__}: {e})")
        try:
            wgpu_raw.all_systems()
        except Exception:
            pass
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

    pool = adapters
    if backend:
        pool = [a for a in adapters if str(_info(a).get("backend_type", "")).lower() == backend.lower()]
        if not pool:
            found = sorted({str(_info(a).get("backend_type", "?")) for a in adapters})
            raise WgpuUnavailable(
                f"No {_BACKEND_LABEL.get(backend, backend)} graphics adapter found "
                f"(available: {', '.join(found) or 'none'})."
            )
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


class _Once:

    def __init__(self, make):
        self._make, self._value, self._lock = make, None, threading.Lock()

    def get(self):
        if self._value is None:
            with self._lock:
                if self._value is None:
                    self._value = self._make()
        return self._value


class _Later:

    def __init__(self, make, name: str):
        self._make, self._value, self._error = make, None, None
        self._thread = threading.Thread(target=self._run, name=name, daemon=True)
        self._thread.start()

    def _run(self):
        try:
            self._value = self._make()
        except Exception as e:
            self._error = e

    def get(self):
        self._thread.join()
        if self._error is not None:
            raise self._error
        return self._value


class _Pipes:
    @property
    def catcher(self):
        return self.mesh.catcher.get()

    def __getattr__(self, name: str):
        if name.startswith("plain_"):
            return self.plain.get()[name]
        raise AttributeError(name)


class _MeshBase:

    def __init__(self, gpu: "_Gpu", arrays: bool):
        wgpu, dev = gpu.wgpu, gpu.device
        V = wgpu.ShaderStage.VERTEX
        F = wgpu.ShaderStage.FRAGMENT
        self.dev, self.arrays = dev, arrays
        self.slots = _MAX_SLOTS if arrays else gpu.separate_slots
        self.bgl_frame = dev.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": V | F, "buffer": {"type": "uniform"}},
            {"binding": 1, "visibility": F, "texture": {"sample_type": "float", "view_dimension": "cube"}},
            {"binding": 2, "visibility": F, "sampler": {"type": "filtering"}},
            {"binding": 3, "visibility": F, "buffer": {"type": "read-only-storage"}},
            {"binding": 4, "visibility": F, "buffer": {"type": "read-only-storage"}},
            {"binding": 5, "visibility": F, "texture": {"sample_type": "depth", "view_dimension": "2d-array"}},
            {"binding": 6, "visibility": F, "sampler": {"type": "comparison"}},
            {"binding": 7, "visibility": F, "texture": {"sample_type": "float", "view_dimension": "2d-array"}},
        ])
        entries = [
            {"binding": 0, "visibility": V | F, "buffer": {"type": "uniform"}},
            {"binding": 1, "visibility": F, "sampler": {"type": "filtering"}},
            {"binding": 2, "visibility": F, "buffer": {"type": "read-only-storage"}},
        ]
        if not arrays:
            entries += [{"binding": S.FIRST_MAP + i, "visibility": F,
                         "texture": {"sample_type": "float", "view_dimension": "2d"}} for i in range(self.slots)]
        self.bgl_mat = dev.create_bind_group_layout(entries=entries)
        self.bgl_maps = wgpu_raw.array_layout(dev, self.slots, F) if arrays else None
        self.module = gpu.module(S.mesh_wgsl(self.slots, arrays))
        self.layout = dev.create_pipeline_layout(
            bind_group_layouts=[self.bgl_frame, self.bgl_mat] + ([self.bgl_maps] if arrays else []))
        self.vertex = {
            "module": self.module, "entry_point": "vs_main",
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
        self.catcher = _Once(lambda: self.pipeline(entry="fs_catcher"))

    def pipeline(self, blended: bool = False, decal: bool = False, samples: int = _SAMPLES, front: str = "ccw",
                 op: str = "", entry: str = "fs_layers"):
        target = {"format": _HDR_FORMAT}
        if blended:
            target["blend"] = _BLENDS[op]
        depth = {"format": _DEPTH_FORMAT, "depth_write_enabled": not blended, "depth_compare": "less-equal"}
        if decal:
            depth.update({"depth_bias": -2, "depth_bias_slope_scale": -1.0, "depth_bias_clamp": 0.0})
        return self.dev.create_render_pipeline(
            layout=self.layout, vertex=self.vertex,
            primitive={"topology": "triangle-list", "cull_mode": "none", "front_face": front},
            depth_stencil=depth, multisample={"count": samples},
            fragment={"module": self.module, "entry_point": entry, "targets": [target]},
        )


_ALPHA_BLEND = {"src_factor": "one", "dst_factor": "one-minus-src-alpha", "operation": "add"}
_BLENDS = {
    "": {"color": {"src_factor": "src-alpha", "dst_factor": "one-minus-src-alpha", "operation": "add"},
         "alpha": _ALPHA_BLEND},
    "_premul": {"color": {"src_factor": "one", "dst_factor": "one-minus-src-alpha", "operation": "add"},
                "alpha": _ALPHA_BLEND},
    "_add": {"color": {"src_factor": "src-alpha", "dst_factor": "one", "operation": "add"},
             "alpha": {"src_factor": "zero", "dst_factor": "one", "operation": "add"}},
}


def _face_view(texture, face: int, mip: int):
    return texture.create_view(dimension="2d", base_mip_level=mip, mip_level_count=1,
                               base_array_layer=face, array_layer_count=1)


class _Stage:

    def __init__(self, gpu: "_Gpu"):
        wgpu, dev = gpu.wgpu, gpu.device
        use, tex = wgpu.BufferUsage, wgpu.TextureUsage
        self.gpu = gpu
        self.sampler = dev.create_sampler(
            address_mode_u="repeat", address_mode_v="repeat",
            mag_filter="linear", min_filter="linear", mipmap_filter="linear",
            max_anisotropy=8,
        )
        self.shadow_sampler = dev.create_sampler(
            address_mode_u="clamp-to-edge", address_mode_v="clamp-to-edge",
            mag_filter="linear", min_filter="linear", compare="less-equal",
        )
        self.env_sampler = dev.create_sampler(
            address_mode_u="clamp-to-edge", address_mode_v="clamp-to-edge", address_mode_w="clamp-to-edge",
            mag_filter="linear", min_filter="linear", mipmap_filter="linear",
        )
        self.frame_ubo = dev.create_buffer(size=_FRAME_SIZE, usage=use.UNIFORM | use.COPY_DST)
        self.room_ubo = dev.create_buffer(size=_FRAME_SIZE, usage=use.UNIFORM | use.COPY_DST)
        self.ex_buf = dev.create_buffer(size=16, usage=use.STORAGE | use.COPY_DST | use.COPY_SRC)
        self.still_ex_buf = dev.create_buffer(size=16, usage=use.STORAGE | use.COPY_DST | use.COPY_SRC)
        self.ex_ubo = dev.create_buffer(size=48, usage=use.UNIFORM | use.COPY_DST)
        self.light_buf = dev.create_buffer(size=_LIGHT_BUF_SIZE, usage=use.STORAGE | use.COPY_DST)
        self.sh_buf = dev.create_buffer(size=9 * 16, usage=use.STORAGE | use.COPY_DST)
        shadows = dev.create_texture(
            size=(_SHADOW_SIZE, _SHADOW_SIZE, _MAX_SHADOWS), format=_SHADOW_FORMAT, dimension="2d",
            usage=tex.RENDER_ATTACHMENT | tex.TEXTURE_BINDING)
        self.shadow_view = shadows.create_view(dimension="2d-array")
        self.shadow_views = [shadows.create_view(dimension="2d", base_array_layer=i, array_layer_count=1)
                             for i in range(_MAX_SHADOWS)]
        self.masks = dev.create_texture(
            size=(envmod.MASK_SIZE, envmod.MASK_SIZE, envmod.MAX_MASKS), format=_MASK_FORMAT, dimension="2d",
            usage=tex.TEXTURE_BINDING | tex.COPY_DST)
        self.masks_view = self.masks.create_view(dimension="2d-array")
        self.shadow_ubo = dev.create_buffer(size=256 * _MAX_SHADOWS, usage=use.UNIFORM | use.COPY_DST)
        self.shadow_bgs = [dev.create_bind_group(layout=gpu.layouts.get()["bgl_shadow"], entries=[
            {"binding": 0, "resource": {"buffer": self.shadow_ubo, "offset": 256 * i, "size": 64}}])
            for i in range(_MAX_SHADOWS)]
        self.capture = _Once(self._make_capture)

    def _make_capture(self) -> dict:
        wgpu, dev = self.gpu.wgpu, self.gpu.device
        use, tex = wgpu.BufferUsage, wgpu.TextureUsage
        layouts = self.gpu.layouts.get()
        c = {}
        c["depth"] = dev.create_texture(size=(_CAPTURE_SIZE, _CAPTURE_SIZE, 1), format=_DEPTH_FORMAT,
                                        usage=tex.RENDER_ATTACHMENT)
        c["depth_view"] = c["depth"].create_view()
        black = dev.create_texture(size=(1, 1, 6), format=_HDR_FORMAT, dimension="2d",
                                   usage=tex.TEXTURE_BINDING | tex.COPY_DST)
        for face in range(6):
            dev.queue.write_texture({"texture": black, "mip_level": 0, "origin": (0, 0, face)},
                                    bytes(8), {"offset": 0, "bytes_per_row": 8, "rows_per_image": 1}, (1, 1, 1))
        c["black"] = black.create_view(dimension="cube")
        c["sh"] = dev.create_buffer_with_data(data=bytes(9 * 16), usage=use.STORAGE)
        c["ubo"] = dev.create_buffer(size=_FRAME_STRIDE * 6, usage=use.UNIFORM | use.COPY_DST)
        c["ds_sampler"] = dev.create_sampler(mag_filter="linear", min_filter="linear")
        c["rad"], c["env"] = (dev.create_texture(
            size=(_CAPTURE_SIZE, _CAPTURE_SIZE, 6), format=_HDR_FORMAT, mip_level_count=_CAPTURE_MIPS,
            dimension="2d", usage=tex.TEXTURE_BINDING | tex.RENDER_ATTACHMENT) for _ in range(2))
        c["rad_view"], c["env_view"] = (c[k].create_view(dimension="cube") for k in ("rad", "env"))
        c["rad_faces"], c["env_faces"] = (
            [_face_view(c[k], face, mip) for mip in range(_CAPTURE_MIPS) for face in range(6)]
            for k in ("rad", "env"))
        c["pf_ubo"] = dev.create_buffer(size=256 * 6 * _CAPTURE_MIPS, usage=use.UNIFORM | use.COPY_DST)
        params = bytearray(256 * 6 * _CAPTURE_MIPS)
        for mip in range(_CAPTURE_MIPS):
            for face in range(6):
                struct.pack_into("<4f", params, 256 * (mip * 6 + face), float(face),
                                 mip / (_CAPTURE_MIPS - 1), float(_CAPTURE_SIZE),
                                 float(max(1, _CAPTURE_SIZE >> mip)))
        dev.queue.write_buffer(c["pf_ubo"], 0, bytes(params))
        c["pf_bgs"] = [dev.create_bind_group(layout=layouts["bgl_pf"], entries=[
            {"binding": 0, "resource": c["rad_view"]},
            {"binding": 1, "resource": self.env_sampler},
            {"binding": 2, "resource": {"buffer": c["pf_ubo"], "offset": 256 * i, "size": 16}},
        ]) for i in range(6 * _CAPTURE_MIPS)]
        c["ds_bgs"] = [dev.create_bind_group(layout=layouts["bgl_ds"], entries=[
            {"binding": 0, "resource": view}, {"binding": 1, "resource": c["ds_sampler"]}])
            for view in c["rad_faces"][:-6]]
        c["bgs"] = self.capture_groups(c, c["black"], c["sh"])
        return c

    def frame_group(self, ubo, offset: int, env_view, sh_buf):
        return self.gpu.device.create_bind_group(layout=self.gpu.mesh().bgl_frame, entries=[
            {"binding": 0, "resource": {"buffer": ubo, "offset": offset, "size": _FRAME_SIZE}},
            {"binding": 1, "resource": env_view},
            {"binding": 2, "resource": self.env_sampler},
            {"binding": 3, "resource": {"buffer": sh_buf, "offset": 0, "size": 9 * 16}},
            {"binding": 4, "resource": {"buffer": self.light_buf, "offset": 0, "size": _LIGHT_BUF_SIZE}},
            {"binding": 5, "resource": self.shadow_view},
            {"binding": 6, "resource": self.shadow_sampler},
            {"binding": 7, "resource": self.masks_view},
        ])

    def capture_groups(self, c: dict, env_view, sh_buf) -> list:
        return [self.frame_group(c["ubo"], _FRAME_STRIDE * f, env_view, sh_buf) for f in range(6)]


def _top_down(texture) -> bool:
    return texture.format.startswith(("bc", "r8"))


class _ReadyTextures:

    def __init__(self, gpu: "_Gpu"):
        self._gpu, self._lock = gpu, threading.Lock()
        self._textures: OrderedDict = OrderedDict()
        self._coming: dict = {}
        self._bytes = 0
        self._works = True

    def _drop(self, key) -> None:
        entry = self._textures.pop(key, None)
        if entry is not None:
            self._bytes -= entry[1]

    def _expire(self, now: float) -> None:
        for key in [k for k, entry in self._textures.items() if now - entry[2] > mip_cache.MAX_AGE]:
            self._drop(key)

    def add(self, key, image) -> bool:
        size = self._gpu.bytes_of(image)
        budget = limits.vram_bytes()
        now = time.monotonic()
        with self._lock:
            if not self._works:
                return False
            if key in self._textures or key in self._coming:
                return True
            self._expire(now)
            if budget is not None and self._bytes + size > budget:
                return False
            self._bytes += size
            self._coming[key] = done = threading.Event()
        texture = None
        works = True
        try:
            texture = self._gpu.upload_image(image)
        except OSError:
            pass
        except Exception as e:
            print(f"[DEBUG] wgpu: textures are uploaded by the frame ({type(e).__name__}: {e})")
            works = False
        with self._lock:
            if texture is not None:
                self._textures[key] = (texture, size, now)
            else:
                self._bytes -= size
                self._works = self._works and works
            del self._coming[key]
        done.set()
        return texture is not None

    def makes_levels(self, image) -> bool:
        return self._gpu.takes_blocks(image) or self._gpu.makes_levels(image.width(), image.height())

    def expect_values(self) -> None:
        def prepare():
            maker = self._gpu.mips.get()
            if maker:
                maker.ready_for_values()
        threading.Thread(target=prepare, name="preview-values", daemon=True).start()

    def has(self, key) -> bool:
        with self._lock:
            return key in self._textures or key in self._coming

    def get(self, key):
        coming = self._coming.get(key)
        if coming is not None:
            coming.wait()
        with self._lock:
            entry = self._textures.get(key)
            self._drop(key)
            return entry[0] if entry is not None else None

    def clear(self) -> None:
        with self._lock:
            for key in list(self._textures):
                self._drop(key)

    def tidy(self) -> None:
        if self._textures:
            with self._lock:
                self._expire(time.monotonic())


class _Gpu:
    def __init__(self, backend: str | None, compiler: str = ""):
        import wgpu
        self.wgpu = wgpu
        self.adapter = _pick_adapter(wgpu, backend, compiler)
        if str(_info(self.adapter).get("backend_type", "")) == "OpenGL":
            raise WgpuUnavailable("wgpu's OpenGL draws no shadow maps, the basic OpenGL preview is used")
        try:
            features = set(self.adapter.features)
        except Exception:
            features = set()
        self.has_bc = "texture-compression-bc" in features
        self.arrays = wgpu_raw.arrays_supported(self.adapter, _MAX_SLOTS)
        self.device = self._request_device()
        info = _info(self.adapter)
        self.backend_type = str(info.get("backend_type", backend or "?"))
        self.device_name = str(info.get("device") or info.get("description") or "unknown GPU")
        self.is_software = str(info.get("adapter_type", "")) == "CPU"
        limits = self.device.limits
        self.max_texture = int(_limit(limits, "max_texture_dimension_2d", 8192))
        self.max_buffer = int(_limit(limits, "max_buffer_size", 256 * 1024 * 1024))
        self.max_storage = int(_limit(limits, "max_storage_buffer_binding_size", 128 * 1024 * 1024))
        sampled = int(_limit(limits, "max_sampled_textures_per_shader_stage", 16))
        self.separate_slots = max(6, min(_MAX_SLOTS, sampled - 3))
        print(f"[DEBUG] wgpu: max texture {self.max_texture}px, max buffer {self.max_buffer // (1024 * 1024)} MB, "
              + ("texture arrays, " if self.arrays else f"{self.separate_slots} material texture slots, ")
              + f"BC textures {'yes' if self.has_bc else 'no'}")
        self.description = f"{_BACKEND_LABEL.get(self.backend_type, self.backend_type)} (wgpu) - {self.device_name}"
        self._mesh = _Once(self._mesh_base)
        self.layouts = _Once(self._make_layouts)
        self._pipes = _Once(self._build_pipes)
        self._stage, self._stage_taken, self._stage_lock = None, False, threading.Lock()
        self.work = wgpu_uploads.WorkBuffers(self)
        self._blocks = _Once(self._block_uploads)
        self.mips = _Once(self._mip_maker)
        self._decoder = _Once(self._block_decoder)
        self.ready = _ReadyTextures(self)

    def _block_uploads(self):
        try:
            return wgpu_uploads.BlockUploads(self)
        except Exception as e:
            print(f"[DEBUG] wgpu: textures are uploaded level by level ({type(e).__name__}: {e})")
            return False

    def _mip_maker(self):
        if self.is_software or self.backend_type == "OpenGL":
            return False
        try:
            return wgpu_mips.MipMaker(self)
        except Exception as e:
            print(f"[DEBUG] wgpu: mip levels are not made on the card ({type(e).__name__}: {e})")
            return False

    def _block_decoder(self):
        maker = self.mips.get() if self.has_bc else None
        if not maker:
            return False
        try:
            return wgpu_decode.BlockDecoder(self, maker)
        except Exception as e:
            print(f"[DEBUG] wgpu: textures are decoded by the processor ({type(e).__name__}: {e})")
            return False

    def makes_levels(self, w: int, h: int) -> bool:
        maker = self.mips.get()
        return bool(maker) and maker.fits(w, h)

    def takes_blocks(self, image) -> bool:
        if isinstance(image, ValueMap):
            maker = self.mips.get()
            return bool(maker) and maker.takes_values(image)
        if not self.has_bc or not isinstance(image, BlockTexture):
            return False
        if isinstance(image, LoneBlocks):
            decoder = self._decoder.get()
            return bool(decoder) and decoder.opens(image)
        return True

    def bytes_of(self, image, skip: int = 0) -> int:
        w, h = image.width(), image.height()
        if isinstance(image, BlockTexture) and not isinstance(image, LoneBlocks):
            if self.takes_blocks(image):
                return image.card_bytes(skip)
            w, h = fit_texture_size(w, h, image.decoded)
        return WgpuViewport._chain_bytes(w, h, skip)

    def _upload_blocks(self, image, skip: int):
        skip = max(skip, image.skip_to(self.max_texture))
        uploads = self._blocks.get()
        if uploads and image.card_bytes(skip) <= uploads.most:
            try:
                return uploads.texture(image, skip)
            except OSError:
                raise
            except Exception as e:
                print(f"[DEBUG] wgpu: {image.kind} texture level by level ({type(e).__name__}: {e})")
        data, levels = image.blocks(skip)
        view, TU = memoryview(data), self.wgpu.TextureUsage
        texture = wgpu_raw.texture(self.device, levels[0][0], levels[0][1], len(levels),
                                   TU.TEXTURE_BINDING | TU.COPY_DST | TU.COPY_SRC, image.kind)
        wgpu_raw.write_levels(self.device, texture, [(w, h, view[at:at + size]) for w, h, at, size in levels],
                              image.block_bytes)
        self.device.queue.submit([])
        return texture

    def upload_image(self, image, skip: int = 0):
        if self.takes_blocks(image):
            try:
                texture = (self._decoder.get().texture(image, skip) if isinstance(image, LoneBlocks)
                           else self.mips.get().values(image, skip) if isinstance(image, ValueMap)
                           else self._upload_blocks(image, skip))
                image.release()
                return texture
            except Exception as e:
                if not isinstance(image, (LoneBlocks, ValueMap)) or isinstance(e, OSError):
                    raise
                print(f"[DEBUG] wgpu: {image.kind} texture decoded by the processor ({type(e).__name__}: {e})")
        if isinstance(image, BlockTexture):
            image = image.picture()
            if image is None:
                raise OSError("the texture cannot be decoded")
        w, h = image.width(), image.height()
        if self.makes_levels(w, h):
            maker = self.mips.get()
            try:
                return maker.texture(image, skip)
            except Exception as e:
                print(f"[DEBUG] wgpu: {w} x {h}: mip levels not made on the card ({type(e).__name__}: {e})")
                maker.failed(w, h)
        chain = mip_cache.build_chain(image)
        return self.upload(chain[min(skip, len(chain) - 1):])

    def upload(self, chain: list):
        TU = self.wgpu.TextureUsage
        texture = wgpu_raw.texture(self.device, chain[0][0], chain[0][1], len(chain),
                                   TU.TEXTURE_BINDING | TU.COPY_DST | TU.COPY_SRC)
        wgpu_raw.write_levels(self.device, texture, chain)
        self.device.queue.submit([])
        return texture

    def without_levels(self, texture, skip: int):
        TU = self.wgpu.TextureUsage
        levels = texture.mip_level_count
        skip = min(skip, levels - 1)
        unit = 4 if texture.format.startswith("bc") else 1
        while skip and ((texture.width >> skip) % unit or (texture.height >> skip) % unit):
            skip -= 1
        if not skip:
            return texture
        w, h = max(1, texture.width >> skip), max(1, texture.height >> skip)
        smaller = wgpu_raw.texture(self.device, w, h, levels - skip, TU.TEXTURE_BINDING | TU.COPY_DST,
                                   texture.format)
        encoder = self.device.create_command_encoder()
        for level in range(levels - skip):
            lw, lh = max(1, w >> level), max(1, h >> level)
            encoder.copy_texture_to_texture({"texture": texture, "mip_level": level + skip, "origin": (0, 0, 0)},
                                            {"texture": smaller, "mip_level": level, "origin": (0, 0, 0)},
                                            ((lw + unit - 1) // unit * unit, (lh + unit - 1) // unit * unit, 1))
        self.device.queue.submit([encoder.finish()])
        return smaller

    def _request_device(self):
        try:
            adapter_limits = self.adapter.limits
        except Exception:
            adapter_limits = {}
        wanted = {}
        for name in ("max_texture_dimension_2d", "max_buffer_size", "max_storage_buffer_binding_size"):
            value = _limit(adapter_limits, name, 0)
            if value:
                wanted[name] = int(value)
        sampled = int(_limit(adapter_limits, "max_sampled_textures_per_shader_stage", 16) or 16)
        wanted["max_sampled_textures_per_shader_stage"] = max(16, min(32, sampled))
        features = ["texture-compression-bc"] if self.has_bc else []
        if self.arrays:
            try:
                return wgpu_raw.request_device(self.adapter, _MAX_SLOTS, features, wanted)
            except Exception as e:
                print(f"[DEBUG] wgpu: no texture arrays ({type(e).__name__}: {e})")
                self.arrays = False
        for style in (lambda k: k, lambda k: k.replace("_", "-")):
            try:
                return self.adapter.request_device_sync(
                    required_features=features,
                    required_limits={style(k): v for k, v in wanted.items()})
            except Exception as e:
                print(f"[DEBUG] wgpu: request_device with raised limits failed ({type(e).__name__}: {e})")
        self.has_bc = False
        return self.adapter.request_device_sync()

    def module(self, code: str):
        try:
            return wgpu_raw.shader_module(self.device, code)
        except Exception as e:
            print(f"[DEBUG] wgpu: shader module with loop guards ({type(e).__name__}: {e})")
            return self.device.create_shader_module(code=code)

    def _mesh_base(self) -> _MeshBase:
        if self.arrays:
            try:
                return _MeshBase(self, True)
            except Exception as e:
                print(f"[DEBUG] wgpu: no texture arrays ({type(e).__name__}: {e})")
                self.arrays = False
        return _MeshBase(self, False)

    def mesh(self) -> _MeshBase:
        return self._mesh.get()

    def pipes(self) -> _Pipes:
        return self._pipes.get()

    def _build_pipes(self) -> _Pipes:
        if self.mesh().arrays:
            try:
                return self._make_pipes(self.mesh())
            except Exception as e:
                print(f"[DEBUG] wgpu: no texture arrays ({type(e).__name__}: {e})")
                self.arrays = False
                self._mesh = _Once(self._mesh_base)
        return self._make_pipes(self.mesh())

    def _make_layouts(self) -> dict:
        stages, make = self.wgpu.ShaderStage, self.device.create_bind_group_layout
        V, F, C = stages.VERTEX, stages.FRAGMENT, stages.COMPUTE
        return {
            "bgl_pf": make(entries=[
                {"binding": 0, "visibility": F, "texture": {"sample_type": "float", "view_dimension": "cube"}},
                {"binding": 1, "visibility": F, "sampler": {"type": "filtering"}},
                {"binding": 2, "visibility": F, "buffer": {"type": "uniform"}},
            ]),
            "bgl_ds": make(entries=[
                {"binding": 0, "visibility": F, "texture": {"sample_type": "float", "view_dimension": "2d"}},
                {"binding": 1, "visibility": F, "sampler": {"type": "filtering"}},
            ]),
            "bgl_shadow": make(entries=[
                {"binding": 0, "visibility": V, "buffer": {"type": "uniform"}},
            ]),
            "bgl_sh": make(entries=[
                {"binding": 0, "visibility": C, "texture": {"sample_type": "float", "view_dimension": "cube"}},
                {"binding": 1, "visibility": C, "sampler": {"type": "filtering"}},
                {"binding": 2, "visibility": C, "buffer": {"type": "storage"}},
                {"binding": 3, "visibility": C, "buffer": {"type": "uniform"}},
            ]),
            "bgl_exposure": make(entries=[
                {"binding": 0, "visibility": C, "texture": {"sample_type": "unfilterable-float",
                                                            "view_dimension": "2d"}},
                {"binding": 1, "visibility": C, "buffer": {"type": "storage"}},
                {"binding": 2, "visibility": C, "buffer": {"type": "uniform"}},
            ]),
            "bgl_local": make(entries=[
                {"binding": 0, "visibility": C, "texture": {"sample_type": "unfilterable-float",
                                                            "view_dimension": "2d"}},
                {"binding": 1, "visibility": C, "buffer": {"type": "read-only-storage"}},
                {"binding": 2, "visibility": C, "buffer": {"type": "uniform"}},
                {"binding": 3, "visibility": C, "buffer": {"type": "storage"}},
                {"binding": 4, "visibility": C, "buffer": {"type": "storage"}},
                {"binding": 5, "visibility": C, "buffer": {"type": "storage"}},
            ]),
            "bgl_bloom_first": make(entries=[
                {"binding": 0, "visibility": C, "texture": {"sample_type": "float", "view_dimension": "2d"}},
                {"binding": 1, "visibility": C, "buffer": {"type": "read-only-storage"}},
                {"binding": 2, "visibility": C, "buffer": {"type": "uniform"}},
                {"binding": 3, "visibility": C, "sampler": {"type": "filtering"}},
                {"binding": 4, "visibility": C, "buffer": {"type": "read-only-storage"}},
                {"binding": 5, "visibility": C, "buffer": {"type": "read-only-storage"}},
                {"binding": 6, "visibility": C, "storage_texture": {
                    "access": "write-only", "format": _HDR_FORMAT, "view_dimension": "2d"}},
            ]),
            "bgl_bloom": make(entries=[
                {"binding": 0, "visibility": C, "texture": {"sample_type": "float", "view_dimension": "2d"}},
                {"binding": 1, "visibility": C, "texture": {"sample_type": "float", "view_dimension": "2d"}},
                {"binding": 2, "visibility": C, "sampler": {"type": "filtering"}},
                {"binding": 3, "visibility": C, "storage_texture": {
                    "access": "write-only", "format": _HDR_FORMAT, "view_dimension": "2d"}},
            ]),
            "bgl_tonemap": make(entries=[
                {"binding": 0, "visibility": F, "texture": {"sample_type": "unfilterable-float",
                                                            "view_dimension": "2d"}},
                {"binding": 1, "visibility": F, "buffer": {"type": "read-only-storage"}},
                {"binding": 2, "visibility": F, "buffer": {"type": "uniform"}},
                {"binding": 3, "visibility": F, "texture": {"sample_type": "float", "view_dimension": "2d"}},
                {"binding": 4, "visibility": F, "sampler": {"type": "filtering"}},
                {"binding": 5, "visibility": F, "buffer": {"type": "read-only-storage"}},
                {"binding": 6, "visibility": F, "buffer": {"type": "read-only-storage"}},
            ]),
        }

    def stage_ahead(self, capture: bool = False) -> None:
        with self._stage_lock:
            if self._stage is None and not self._stage_taken:
                self._stage = _Stage(self)
            stage = self._stage
        if capture and stage is not None:
            stage.capture.get()

    def take_stage(self) -> "_Stage":
        with self._stage_lock:
            stage, self._stage, self._stage_taken = self._stage, None, True
        return stage or _Stage(self)

    def _make_pipes(self, mesh: _MeshBase) -> _Pipes:
        p = _Pipes()
        p.mesh = mesh
        p.slots, p.bgl_frame, p.bgl_mat, p.bgl_maps = mesh.slots, mesh.bgl_frame, mesh.bgl_mat, mesh.bgl_maps
        vars(p).update(self.layouts.get())
        make = mesh.pipeline
        others = _Later(lambda: self._make_other_pipes(p, mesh.module), "preview-pipelines")
        p.plain = _Later(lambda: {
            f"plain_{'decal_' if decal else ''}{'blend' if blended else 'opaque'}":
                make(blended, decal, entry="fs_plain")
            for blended in (False, True) for decal in (False, True)}, "preview-plain-pipelines")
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
        others.get()
        return p

    def _make_other_pipes(self, p: _Pipes, mesh_module) -> None:
        dev = self.device
        pf_module = self.module(S.PREFILTER_WGSL)
        p.prefilter = dev.create_render_pipeline(
            layout=dev.create_pipeline_layout(bind_group_layouts=[p.bgl_pf]),
            vertex={"module": pf_module, "entry_point": "vs_pf", "buffers": []},
            primitive={"topology": "triangle-list", "cull_mode": "none"},
            fragment={"module": pf_module, "entry_point": "fs_pf", "targets": [{"format": _HDR_FORMAT}]},
        )
        ds_module = self.module(S.DOWNSAMPLE_WGSL)
        p.downsample = dev.create_render_pipeline(
            layout=dev.create_pipeline_layout(bind_group_layouts=[p.bgl_ds]),
            vertex={"module": ds_module, "entry_point": "vs_ds", "buffers": []},
            primitive={"topology": "triangle-list", "cull_mode": "none"},
            fragment={"module": ds_module, "entry_point": "fs_ds", "targets": [{"format": _HDR_FORMAT}]},
        )
        sky_layout = dev.create_pipeline_layout(bind_group_layouts=[p.bgl_frame])
        p.sky = dev.create_render_pipeline(
            layout=sky_layout,
            vertex={"module": mesh_module, "entry_point": "vs_sky", "buffers": []},
            primitive={"topology": "triangle-list", "cull_mode": "none"},
            depth_stencil={"format": _DEPTH_FORMAT, "depth_write_enabled": False, "depth_compare": "always"},
            multisample={"count": _SAMPLES},
            fragment={"module": mesh_module, "entry_point": "fs_sky", "targets": [{"format": _HDR_FORMAT}]},
        )

        shadow_module = self.module(S.SHADOW_WGSL)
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

        sh_module = self.module(S.SH_WGSL)
        p.sh = dev.create_compute_pipeline(
            layout=dev.create_pipeline_layout(bind_group_layouts=[p.bgl_sh]),
            compute={"module": sh_module, "entry_point": "cs_sh"})

        ex_module = self.module(S.EXPOSURE_WGSL)
        p.exposure = dev.create_compute_pipeline(
            layout=dev.create_pipeline_layout(bind_group_layouts=[p.bgl_exposure]),
            compute={"module": ex_module, "entry_point": "cs_exposure"})

        for source, layout, entries in ((S.LOCAL_WGSL, p.bgl_local, ("cs_light", "cs_blur_x", "cs_blur_y", "cs_grid")),
                                        (S.BLOOM_FIRST_WGSL, p.bgl_bloom_first, ("cs_first",)),
                                        (S.BLOOM_WGSL, p.bgl_bloom, ("cs_down", "cs_up"))):
            module = self.module(source)
            for entry in entries:
                setattr(p, entry, dev.create_compute_pipeline(
                    layout=dev.create_pipeline_layout(bind_group_layouts=[layout]),
                    compute={"module": module, "entry_point": entry}))

        tm_module = self.module(S.TONEMAP_WGSL)
        p.tonemap = dev.create_render_pipeline(
            layout=dev.create_pipeline_layout(bind_group_layouts=[p.bgl_tonemap]),
            vertex={"module": tm_module, "entry_point": "vs_tonemap", "buffers": []},
            primitive={"topology": "triangle-list", "cull_mode": "none"},
            fragment={"module": tm_module, "entry_point": "fs_tonemap", "targets": [{"format": _LDR_FORMAT}]},
        )

    def pipelines(self):
        return self.pipes()


_GPU_LOCK = threading.RLock()


def _make_gpu(backend: str | None) -> _Gpu:
    compiler = wgpu_compiler.find() if (backend or _own_system()) == "D3D12" else None
    if compiler is not None:
        try:
            if not compiler.works:
                compiler.remember(False)
            gpu = _Gpu(backend, compiler.path)
            if not compiler.works_with(gpu.device_name):
                compiler.remember(False, gpu.device_name)
                gpu.pipes().plain.get()
                compiler.remember(True, gpu.device_name)
            return gpu
        except Exception as e:
            print(f"[DEBUG] wgpu: with the older shader compiler ({type(e).__name__}: {e})")
    return _Gpu(backend)


def get_gpu(backend: str | None) -> _Gpu:
    key = backend or "auto"
    with _GPU_LOCK:
        if key not in _GPU_CACHE:
            _C_TYPES.get()
            gpu = _GPU_CACHE[key] = _make_gpu(backend)
            if not gpu.is_software and gpu.backend_type != "OpenGL":
                dae_text.use_card(wgpu_numbers.NumberReader(gpu))
        return _GPU_CACHE[key]


_CFFI_TYPES = (
    'WGPUAdapterInfo *', 'WGPUAdapter[]', 'WGPUBindGroupDescriptor *', 'WGPUBindGroupEntry *',
    'WGPUBindGroupEntry[]', 'WGPUBindGroupLayoutDescriptor *', 'WGPUBindGroupLayoutEntry *',
    'WGPUBindGroupLayoutEntry[]', 'WGPUBindGroupLayout[]', 'WGPUBlendComponent *',
    'WGPUBlendState *', 'WGPUBufferBindingLayout *', 'WGPUBufferDescriptor *',
    'WGPUBufferMapCallbackInfo *', 'WGPUChainedStruct *', 'WGPUChainedStruct * ', 'WGPUColor *',
    'WGPUColorTargetState *', 'WGPUColorTargetState[]', 'WGPUCommandBufferDescriptor *',
    'WGPUCommandBuffer[]', 'WGPUCommandEncoderDescriptor *', 'WGPUComputePassDescriptor *',
    'WGPUComputePipelineDescriptor *', 'WGPUComputeState *', 'WGPUDepthStencilState *',
    'WGPUDeviceDescriptor *', 'WGPUDeviceExtras *', 'WGPUDeviceLostCallbackInfo *',
    'WGPUExtent3D *', 'WGPUFeatureName[]', 'WGPUFragmentState *', 'WGPUInstanceDescriptor *',
    'WGPULimits *', 'WGPUMultisampleState *', 'WGPUNativeLimits *', 'WGPUOrigin3D *',
    'WGPUPipelineLayoutDescriptor *', 'WGPUPrimitiveState *', 'WGPUPrimitiveStateExtras *',
    'WGPUQueueDescriptor *', 'WGPURenderBundleDescriptor *', 'WGPURenderBundleEncoderDescriptor *',
    'WGPURenderBundle[]', 'WGPURenderPassColorAttachment *', 'WGPURenderPassColorAttachment[]',
    'WGPURenderPassDepthStencilAttachment *', 'WGPURenderPassDescriptor *',
    'WGPURenderPipelineDescriptor *', 'WGPURequestDeviceCallbackInfo *',
    'WGPUSamplerBindingLayout *', 'WGPUSamplerDescriptor *', 'WGPUShaderModuleDescriptor *',
    'WGPUShaderSourceWGSL *', 'WGPUStencilFaceState *', 'WGPUStringView *',
    'WGPUTexelCopyBufferInfo *', 'WGPUTexelCopyBufferLayout *', 'WGPUTexelCopyTextureInfo *',
    'WGPUTextureBindingLayout *', 'WGPUTextureDescriptor *', 'WGPUTextureFormat[]',
    'WGPUTextureViewDescriptor *', 'WGPUUncapturedErrorCallbackInfo *', 'WGPUVertexAttribute *',
    'WGPUVertexAttribute[]', 'WGPUVertexBufferLayout *', 'WGPUVertexBufferLayout[]',
    'WGPUVertexState *', 'char []', 'intptr_t', 'uint32_t []', 'uint8_t *', 'uint8_t []',
    'uintptr_t', 'void(WGPUDevice const *, WGPUDeviceLostReason, WGPUStringView, void *, void *)',
    'void(WGPUDevice const *, WGPUErrorType, WGPUStringView, void *, void *)',
    'void(WGPULogLevel, WGPUStringView, void *)',
    'void(WGPUMapAsyncStatus, WGPUStringView, void *, void *)',
    'void(WGPURequestDeviceStatus, WGPUDevice, WGPUStringView, void *, void *)',
) + wgpu_raw.CFFI_TYPES


def _parse_cffi_types() -> bool:
    try:
        from wgpu.backends.wgpu_native._ffi import ffi
    except Exception:
        return False
    try:
        parser = ffi._parser
        tree = parser._parse("void __dummy(\n%s\n);" % ",\n".join(_CFFI_TYPES))[0]
        params = tree.ext[-1].type.args.params
        if len(params) == len(_CFFI_TYPES):
            with ffi._lock:
                for name, param in zip(_CFFI_TYPES, params):
                    if name in ffi._parsed_types:
                        continue
                    kind = parser._get_type_and_quals(param.type)[0]
                    function = kind.is_raw_function
                    if function:
                        kind = kind.as_function_pointer()
                    ffi._parsed_types[name] = ffi._get_cached_btype(kind), function
    except Exception as e:
        print(f"[DEBUG] wgpu: C types are parsed one by one: {type(e).__name__}: {e}")
    for name in _CFFI_TYPES:
        try:
            ffi.typeof(name)
        except Exception:
            pass
    return True


_C_TYPES = _Once(_parse_cffi_types)


def load_library() -> None:
    _C_TYPES.get()
    if _own_system() == "D3D12":
        wgpu_compiler.load_ahead()


_VIEWPORTS = weakref.WeakSet()


def texture_usage() -> list:
    out = []
    for vp in list(_VIEWPORTS):
        try:
            if vp.isVisible() and vp._model is not None:
                need = sum(size(0) for size in vp._texture_images())
                out.append((need, vp._tex_skip))
        except Exception:
            continue
    return out


def limits_changed() -> None:
    for vp in list(_VIEWPORTS):
        try:
            vp._tex_budget_dirty = True
            vp._invalidate()
        except Exception:
            pass


_WARMING: dict = {}
_WARM_LOCK = threading.Lock()


class _Bell(QObject):
    rang = Signal()


_BELL: list = []


def _warm_gpu(backend: str | None) -> None:
    gpu = get_gpu(backend)

    def take_textures():
        mip_cache.set_uploader(gpu.ready)
        mip_cache.hand_over()
        gpu.mips.get()

    textures = _Later(take_textures, "preview-textures")
    stage = _Later(gpu.stage_ahead, "preview-stage")
    gpu.pipes()
    textures.get()
    stage.get()


def _warm_environment(backend: str | None, env_id: str) -> None:
    scenery = cubemap = None
    if env_id != envmod.NEUTRAL:
        cubemap = envmod.load_environment(env_id)
        for step in (envmod.load_lights, envmod.level_frame):
            step(env_id)
        scenery = envmod.load_scenery(env_id)
    gpu = get_gpu(backend)
    if not scenery:
        gpu.mesh().catcher.get()
    elif cubemap is None:
        gpu.stage_ahead(capture=True)


def warm_up(backend: str | None, env_id: str = "", gpu: bool = True) -> None:
    def run(job, args, event):
        try:
            job(*args)
        except Exception:
            pass
        finally:
            event.set()
            for bell in _BELL:
                bell.rang.emit()

    with _WARM_LOCK:
        for key, wanted, job, args in (
                (("gpu", backend or "auto"), gpu, _warm_gpu, (backend,)),
                (("env", env_id, envmod.chosen_install()), bool(env_id), _warm_environment, (backend, env_id))):
            if not wanted or key in _WARMING:
                continue
            _WARMING[key] = event = threading.Event()
            threading.Thread(target=run, args=(job, args, event), name=f"preview-warm-up-{key[0]}",
                             daemon=True).start()


def _warming(backend: str | None, env_id: str) -> bool:
    with _WARM_LOCK:
        for key in (("gpu", backend or "auto"), ("env", env_id, envmod.chosen_install())):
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
    for key in ("msaa", "hdr", "depth", "ldr", "readback", "sharp", "soft", "grid", "halo_down", "halo_up"):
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
            + struct.pack("<4f", *layer.emissive, 1.0 if layer.emissive_steady else 0.0)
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


def _set_material(render_pass, groups: tuple) -> None:
    for index, group in enumerate(groups, 1):
        render_pass.set_bind_group(index, group)


class WgpuViewport(QWidget):
    glError = Signal(str)
    rendererInfo = Signal(str, bool)
    frameDrawn = Signal()

    def __init__(self, backend: str | None = None, parent=None):
        super().__init__(parent)
        self._backend = backend
        self.setMinimumSize(240, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)

        self._gpu: _Gpu | None = None
        self._failed = False
        self._gpu_reported = False
        _VIEWPORTS.add(self)
        if not _BELL:
            _BELL.append(_Bell())
        _BELL[0].rang.connect(self.update)
        self._tex_skip = 0
        self._tex_budget_dirty = True
        self.materials_pending = None
        self.covered = None

        self._model: PreviewModel | None = None
        self._model_dirty = False
        self._uploaded: dict | None = None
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
        self._skin_tpl_dirty = False
        self._windows: dict = {}
        self._layered_dirty = False
        self._smat_materials: dict = {}
        self._smat_assign: dict[str, str] = {}
        self._smat_dirty = False

        self._stage: _Stage | None = None
        self._dummy_view = None
        self._tex_cache: dict = {}
        self._tex_src: dict = {}
        self._tex_spare: dict = {}
        self._spare_layered_due = False
        self._tex_of = weakref.WeakValueDictionary()
        self._mat_groups: dict = {}
        self._frame_bg = None
        self._env_id = envmod.get_preference()
        self._env_install = envmod.chosen_install()
        self._env_dirty = True
        self._env_tex = None
        self._env_view = None
        self._env_info = (0, 0, 0)
        self._room_bg = None
        self._room_view = None
        self._room_info = (0, 0, 0)
        self._env_live = False
        self._capture_bgs: list = []
        self._env_label = ""
        self._ev = 0.0
        self._player_ev = 0.0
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

        self._draws_opaque: list = []
        self._draws_blend: list = []

        self._bg = QColor(24, 24, 28)
        self._base = (0.62, 0.64, 0.68)
        self._glass_base = (0.50, 0.64, 0.74)
        self._plain_base = (0.30, 0.31, 0.34)
        self._paints: tuple = ()
        self._paint_colors = None
        self._steady_known = False
        self._settling = False
        self._settle_timer = QTimer(self)
        self._settle_timer.setSingleShot(True)
        self._settle_timer.setInterval(150)
        self._settle_timer.timeout.connect(self._settle)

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
        install = envmod.chosen_install()
        if (env_id, install) != (self._env_id, self._env_install):
            self._env_id, self._env_install = env_id, install
            self._env_dirty = True
            self._scene_env = self._shadow_key = None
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

    def set_paint_colors(self, colors):
        colors = [tuple(float(v) for v in c[:3]) for c in colors] if colors else None
        if colors != self._paint_colors:
            self._paint_colors = colors
            self._invalidate()

    def set_model(self, model: PreviewModel | None):
        self._model = model
        self._model_dirty = True
        self._fitted = False
        self._steady_known = False
        self._uploaded = None
        self._group_bounds = group_bounds(model) if model is not None else []
        self._index_groups()
        self._visible = set()
        self._bounds_cache = None
        if model is not None and getattr(model, "paints", None):
            self._paints = tuple(model.paints)
        self._rebuild_ranges()
        self._invalidate()

    def refresh_model(self, bounds: list):
        self._group_bounds = bounds
        self._index_groups()
        self._bounds_cache = None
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
        if isinstance(image, BlockTexture):
            if not isinstance(image, LoneBlocks) or max(image.width(), image.height()) <= cap:
                return image
            image = image.picture()
            if image is None:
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
        self._skin_tpl_dirty = True
        self._tex_budget_dirty = True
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
            return "plain_blend"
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
            decal = "decal_" if getattr(material, "decal", False) else ""
            return f"plain_{decal}{'blend' if mode == 'blend' else 'opaque'}"
        return "plain_opaque"

    def _firsts(self) -> dict:
        shown = [g for g in self._model.groups if g.count > 0 and g.name in self._visible]
        if not self._model_dirty and self._uploaded is not None:
            if all(g.name in self._uploaded for g in shown):
                return self._uploaded
            self._model_dirty = True
        return {g.name: g.first for g in shown}

    def _rebuild_ranges(self):
        self._draws_opaque = []
        self._draws_blend = []
        model = self._model
        if model is None:
            return
        opaque: dict = {}
        firsts = self._firsts()
        for g in model.groups:
            if g.name not in self._visible or g.count <= 0:
                continue
            first = firsts[g.name]
            draw_key = self._classify(g)
            pipe = self._pipeline_of(draw_key)
            pane = self._windows.get(g.node.casefold()) if self._windows else None
            if "blend" in pipe:
                self._draws_blend.append((draw_key, pipe, g.name, first, g.count))
            else:
                ranges = opaque.setdefault((draw_key, pipe), [])
                if ranges and ranges[-1][0] + ranges[-1][1] == first:
                    ranges[-1] = (ranges[-1][0], ranges[-1][1] + g.count)
                else:
                    ranges.append((first, g.count))
            if pane is not None:
                for prefix, material in ((_WIN, pane.outside), (_WIN_IN, pane.inside)):
                    if material is not None:
                        key = ("layered", prefix + g.node.casefold())
                        self._draws_blend.append((key, self._pipeline_of(key), g.name, first, g.count))
        self._draws_opaque = [(k, p, r) for (k, p), r in opaque.items()]
        self._shadow_key = None

    def _settle(self):
        self._settling = True
        self._invalidate()

    def _invalidate(self):
        self._dirty = True
        self.update()

    def _fail(self, message: str):
        if self._failed:
            return
        self._failed = True
        mip_cache.set_uploader(None)
        print(f"[ERROR] model preview (wgpu): {message}")
        QTimer.singleShot(0, lambda: self.glError.emit(message))

    def _ensure_gpu(self) -> bool:
        if self._gpu is not None:
            return True
        if self._failed:
            return False
        try:
            self._gpu = get_gpu(self._backend)
            mip_cache.set_uploader(self._gpu.ready)
            self._gpu.pipes()
            self._stage = self._gpu.take_stage()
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
        if self._tex_spare:
            try:
                spare = self._tex_spare.pop((cache_key, int(image.cacheKey())), None)
            except Exception:
                spare = None
            if spare is not None:
                mip_cache.take(image)
                self._gpu.ready.get(int(image.cacheKey()))
                self._tex_cache[cache_key] = spare
                self._tex_src[cache_key] = int(image.cacheKey())
                return spare[1]
        tex, view = self._upload_texture(image, srgb)
        self._tex_cache[cache_key] = (tex, view)
        try:
            self._tex_src[cache_key] = int(image.cacheKey())
        except Exception:
            self._tex_src.pop(cache_key, None)
        return view

    def _upload_texture(self, image, srgb: bool) -> tuple:
        gpu = self._gpu
        key = int(image.cacheKey())

        def with_view(texture):
            return texture, texture.create_view(format=texture.format + ("-srgb" if srgb else ""))
        tex = self._tex_of.get(key)
        if tex is not None:
            return with_view(tex)
        tex = gpu.ready.get(key)
        if tex is not None:
            if self._tex_skip:
                tex = gpu.without_levels(tex, self._tex_skip)
            self._tex_of[key] = tex
            return with_view(tex)
        chain, skip = mip_cache.take(image), self._tex_skip
        try:
            tex = self._tex_of[key] = (gpu.upload(chain[min(skip, len(chain) - 1):]) if chain
                                       else gpu.upload_image(image, skip))
            return with_view(tex)
        except OSError:
            raise
        except Exception as e:
            print(f"[DEBUG] wgpu: plain texture upload ({type(e).__name__}: {e})")
        chain = chain or mip_cache.build_chain(image)
        chain = chain[min(skip, len(chain) - 1):]
        wgpu, dev = gpu.wgpu, gpu.device
        tex = dev.create_texture(
            size=(chain[0][0], chain[0][1], 1), format="rgba8unorm-srgb" if srgb else "rgba8unorm",
            mip_level_count=len(chain),
            usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.COPY_DST,
        )
        for level, (lw, lh, data) in enumerate(chain):
            dev.queue.write_texture(
                {"texture": tex, "mip_level": level, "origin": (0, 0, 0)},
                data,
                {"offset": 0, "bytes_per_row": lw * 4, "rows_per_image": lh},
                (lw, lh, 1),
            )
        return tex, tex.create_view()

    def _retire_texture(self, k):
        entry = self._tex_cache.pop(k, None)
        src = self._tex_src.pop(k, None)
        if entry is not None and src is not None:
            self._tex_spare[(k, src)] = entry

    def _texture_images(self) -> list:
        seen: dict = {}

        def add(image, cap=None):
            if image is None:
                return
            try:
                if isinstance(image, BlockTexture):
                    seen.setdefault(int(image.cacheKey()), functools.partial(self._gpu.bytes_of, image))
                    return
                if isinstance(image, QImage):
                    if image.isNull():
                        return
                    key, w, h = int(image.cacheKey()), image.width(), image.height()
                else:
                    key, (h, w) = id(image), tuple(image.shape[:2])
            except Exception:
                return
            if cap:
                w, h = fit_texture_size(w, h, cap)
            seen.setdefault(key, functools.partial(self._chain_bytes, int(w), int(h)))

        for table in (self._layered, self._skin_tpl, getattr(self, "_scene_mats", None) or {}):
            for loaded in table.values():
                for image in (getattr(loaded, "images", None) or {}).values():
                    add(image)
        for images in (self._skin_images, self._variant_images):
            for image in (images or {}).values():
                add(image)
        for material in (self._smat_materials or {}).values():
            for name in ("albedo", "surface"):
                add(getattr(material, name, None), 1024)
        return list(seen.values())

    @staticmethod
    def _chain_bytes(w: int, h: int, skip: int) -> int:
        total, level = 0, 0
        while True:
            if level >= skip:
                total += w * h * 4
            if w == 1 and h == 1:
                return total
            w, h, level = max(1, w // 2), max(1, h // 2), level + 1

    def _texture_skip_for(self, budget) -> int:
        if budget is None:
            return 0
        sizes = self._texture_images()
        for skip in range(0, 8):
            if sum(size(skip) for size in sizes) <= budget:
                return skip
        return 8

    @staticmethod
    def _says(owner) -> bool:
        try:
            return bool(owner and owner())
        except Exception:
            return False

    def _apply_texture_budget(self):
        try:
            skip = self._texture_skip_for(limits.vram_bytes())
        except Exception as e:
            print(f"[WARNING] model preview (wgpu): VRAM limit: {type(e).__name__}: {e}")
            skip = 0
        if skip == self._tex_skip:
            return
        if skip < self._tex_skip and self._says(self.materials_pending):
            self._tex_budget_dirty = True
            return
        print(f"[DEBUG] model preview (wgpu): VRAM limit -> textures at 1/{2 ** skip} resolution")
        self._tex_skip = skip
        for k in [k for k in self._tex_cache if k[0] != ("dummy",)]:
            self._tex_cache.pop(k, None)
            self._tex_src.pop(k, None)
        self._tex_spare.clear()
        self._tex_of.clear()
        self._mat_groups = {}

    def _prune_spare(self):
        if not self._tex_spare:
            self._spare_layered_due = False
            return
        keep_layered = not self._spare_layered_due
        self._tex_spare = {k: v for k, v in self._tex_spare.items()
                           if keep_layered and k[0][0][:1] == ("layered",)}
        self._spare_layered_due = False

    def _drop_textures(self, prefix: str):
        for k in [k for k in self._tex_cache if isinstance(k[0], tuple) and k[0][:1] == (prefix,)]:
            self._retire_texture(k)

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
                self._retire_texture(k)

    def _upload_environment(self):
        gpu = self._gpu
        wgpu, dev = gpu.wgpu, gpu.device
        cube = None
        self._env_dynamic = self._env_live = False
        self._room_view = None
        self._steady_known = False
        self._capture_key = None
        self._player_ev = 0.0 if self._env_id == envmod.NEUTRAL else exposure_compensation()
        if self._env_id != envmod.NEUTRAL:
            cube = envmod.load_environment(self._env_id)
            if cube is not None and cube.compressed and not gpu.has_bc:
                print("[WARNING] model preview: this GPU cannot sample BC6H cubemaps, using the neutral studio light")
                cube = None
            if cube is None and envmod.load_scenery(self._env_id):
                self._env_dynamic = self._env_live = True
                capture = self._stage.capture.get()
                self._capture_bgs = capture["bgs"]
                self._env_tex, self._env_view = capture["env"], capture["env_view"]
                self._env_info = (_CAPTURE_MIPS - 1, 0, _CAPTURE_MIPS - 1)
                self._env_label = envmod.ENVIRONMENTS[self._env_id][0]
                dev.queue.write_buffer(self._stage.sh_buf, 0, bytes(9 * 16))
                self._frame_bg = None
                print(f"[DEBUG] model preview (wgpu): environment {self._env_label}: live capture "
                      f"{_CAPTURE_SIZE}px (no baked cubemap)")
                return
        baked = cube is not None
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
        if baked:
            self._room_view, self._room_info = self._env_view, self._env_info
            if envmod.is_whole_level(self._env_id):
                self._env_live = True
                capture = self._stage.capture.get()
                self._capture_bgs = self._stage.capture_groups(capture, self._room_view, self._stage.sh_buf)
                self._env_view = capture["env_view"]
                self._env_info = (_CAPTURE_MIPS - 1, 0, _CAPTURE_MIPS - 1)
        print(f"[DEBUG] model preview (wgpu): environment {cube.label} {cube.size}px {cube.format} "
              f"{cube.mips}/{cube.full_mips} mips")

    def _compute_sh(self, size: int, mips: int):
        gpu = self._gpu
        wgpu, dev = gpu.wgpu, gpu.device
        pipes = gpu.pipes()
        mip = float(max(0, min(mips - 1, int(math.log2(max(1, size))) - 5)))
        params = dev.create_buffer_with_data(data=struct.pack("<4f", mip, 0, 0, 0), usage=wgpu.BufferUsage.UNIFORM)
        bg = dev.create_bind_group(layout=pipes.bgl_sh, entries=[
            {"binding": 0, "resource": self._env_view},
            {"binding": 1, "resource": self._stage.env_sampler},
            {"binding": 2, "resource": {"buffer": self._stage.sh_buf, "offset": 0, "size": 9 * 16}},
            {"binding": 3, "resource": {"buffer": params, "offset": 0, "size": 16}},
        ])
        enc = dev.create_command_encoder()
        cp = enc.begin_compute_pass()
        cp.set_pipeline(pipes.sh)
        cp.set_bind_group(0, bg)
        cp.dispatch_workgroups(1, 1, 1)
        cp.end()
        dev.queue.submit([enc.finish()])

    def _frame_bytes(self, view_proj: np.ndarray, cam: np.ndarray, room: bool = False) -> bytes:
        baked = room and self._room_view is not None
        full, dropped, uploaded = self._room_info if baked else self._env_info
        paints = list(self._paints[:3]) or [bngm.DEFAULT_PAINT]
        while len(paints) < 3:
            paints.append(paints[-1])
        if self._paint_colors:
            paints = [replace(p, base_color=c) for p, c in zip(paints, self._paint_colors)] \
                + paints[len(self._paint_colors):]
        colors = b"".join(struct.pack("<4f", *_srgb_to_linear(p.base_color), 1.0) for p in paints)
        data = b"".join(struct.pack("<4f", p.roughness, p.metallic, p.clearcoat, p.clearcoat_roughness)
                        for p in paints)
        try:
            inv = np.linalg.inv(view_proj)
        except np.linalg.LinAlgError:
            inv = np.eye(4)
        return (_gpu_bytes(view_proj) + _gpu_bytes(inv)
                + struct.pack("<4f", *cam[:3], float(full))
                + struct.pack("<4f", -1.0 if baked else 1.0, float(dropped), 0.0, float(uploaded))
                + colors + data + struct.pack("<4f", *self._ambient())
                + struct.pack("<4f", math.cos(self._world_yaw), math.sin(self._world_yaw),
                              _FIXED_EXPOSURE.get(self._env_id, 0.0), self._room_light()))

    def _room_light(self) -> float:
        if self._env_id in (envmod.NEUTRAL, envmod.SHOWROOM_LEGACY):
            return 0.0
        return _ROOM_LIGHT_FLAT if self._env_dynamic else _ROOM_LIGHT_BAKED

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
        groups = tuple(self._bind_groups_for(k) for k, _p, _r in self._draws_opaque)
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
            for (draw_key, pipe, ranges), material in zip(self._draws_opaque, groups):
                be.set_pipeline(getattr(pipes, pipe))
                _set_material(be, material)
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
                axes = [frame.dir_to_preview(axis) for axis in light.mask_axes]
            else:
                sx, sy, sz = rig.spawn
                px, py, pz = (light.position[0] - sx, light.position[1] - sy, light.position[2] - sz)
                dx, dy, dz = light.direction
                pos, travel = np.array([px, pz + gy, -py]), np.array([dx, dz, -dy])
                axes = [np.array([x, z, -y]) for x, y, z in light.mask_axes]
            out.append((light.kind, pos, travel, light.color,
                        light.brightness, light.radius, light.cos_outer, light.inv_falloff, light.shadows,
                        light.mask, axes))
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

    def _upload_masks(self):
        rig = None if self._env_id == envmod.NEUTRAL else envmod.load_lights(self._env_id)
        size = envmod.MASK_SIZE
        for layer, picture in enumerate(rig.masks if rig is not None else ()):
            self._gpu.device.queue.write_texture(
                {"texture": self._stage.masks, "mip_level": 0, "origin": (0, 0, layer)}, picture,
                {"offset": 0, "bytes_per_row": size * 4, "rows_per_image": size}, (size, size, 1))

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
        self._upload_masks()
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
        for i, (kind, pos, direction, color, bright, rad, cos_o, inv_f, casts, mask, axes) in enumerate(lights):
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
                                    cos_o, inv_f, layer, float(mask)) + _gpu_bytes(vp)
                        + struct.pack("<8f", *axes[0], 0.0, *axes[1], 0.0))
        head = struct.pack("<4f", float(len(recs)), sky_layer, 1.0 / _SHADOW_SIZE, 0.0) + _gpu_bytes(sky_vp)
        self._light_data = head + b"".join(recs)
        self._shadow_plan = plan
        return gy, True

    def _draw_shadows(self, enc):
        gpu, stage = self._gpu, self._stage
        dev = gpu.device
        pipes = gpu.pipes()
        for layer, (_light, vp) in enumerate(self._shadow_plan):
            dev.queue.write_buffer(stage.shadow_ubo, 256 * layer, _gpu_bytes(vp))
        for layer in range(len(self._shadow_plan)):
            rp = enc.begin_render_pass(color_attachments=[], depth_stencil_attachment={
                "view": stage.shadow_views[layer], "depth_clear_value": 1.0,
                "depth_load_op": "clear", "depth_store_op": "store",
            })
            if self._vbuf is not None:
                rp.set_pipeline(pipes.shadow)
                rp.set_bind_group(0, stage.shadow_bgs[layer])
                rp.set_vertex_buffer(0, self._vbuf)
                for _key, _pipe, ranges in self._draws_opaque:
                    for first, count in ranges:
                        rp.draw(count, 1, first, 0)
            rp.end()

    def _prepare_scene(self, gy: float):
        if self._scene_env != self._env_id:
            self._scene_env = self._env_id
            self._tex_budget_dirty = True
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
            draws.append((("catcher",), "catcher", 0, 6, ""))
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
            _set_material(rp, self._bind_groups_for(draw_key))
            rp.draw(count, 1, first, 0)

    def _capture_environment(self, center: np.ndarray):
        gpu = self._gpu
        dev = gpu.device
        pipes = gpu.pipes()
        c = self._stage.capture.get()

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
            dev.queue.write_buffer(c["ubo"], _FRAME_STRIDE * face, self._frame_bytes(proj @ view, center, True))
            rp = enc.begin_render_pass(
                color_attachments=[{"view": c["rad_faces"][face], "clear_value": (0.0, 0.0, 0.0, 1.0),
                                    "load_op": "clear", "store_op": "store"}],
                depth_stencil_attachment={"view": c["depth_view"], "depth_clear_value": 1.0,
                                          "depth_load_op": "clear", "depth_store_op": "discard"})
            rp.set_viewport(0, 0, _CAPTURE_SIZE, _CAPTURE_SIZE, 0.0, 1.0)
            rp.set_bind_group(0, self._capture_bgs[face])
            self._draw_scene(rp, pipes, blended=False, capture=True)
            self._draw_scene(rp, pipes, blended=True, capture=True)
            rp.end()
        for dst, bg in zip(c["rad_faces"][6:], c["ds_bgs"]):
            rp = enc.begin_render_pass(color_attachments=[{
                "view": dst, "clear_value": (0.0, 0.0, 0.0, 1.0), "load_op": "clear", "store_op": "store"}])
            rp.set_pipeline(pipes.downsample)
            rp.set_bind_group(0, bg)
            rp.draw(3, 1, 0, 0)
            rp.end()
        for mip in range(_CAPTURE_MIPS):
            size = max(1, _CAPTURE_SIZE >> mip)
            for face in range(6):
                rp = enc.begin_render_pass(color_attachments=[{
                    "view": c["env_faces"][mip * 6 + face], "clear_value": (0.0, 0.0, 0.0, 1.0),
                    "load_op": "clear", "store_op": "store"}])
                rp.set_viewport(0, 0, size, size, 0.0, 1.0)
                rp.set_pipeline(pipes.prefilter)
                rp.set_bind_group(0, c["pf_bgs"][mip * 6 + face])
                rp.draw(3, 1, 0, 0)
                rp.end()
        dev.queue.submit([enc.finish()])
        if self._env_dynamic:
            self._compute_sh(_CAPTURE_SIZE, _CAPTURE_MIPS)

    def _skin_group(self, images: dict, material, prefix: str):
        srgb = {"albedo": True, "detail": False, "palette": True, "surface": False, "under": True, "mask": False}
        views, drawn = [], set()
        for n in ("albedo", "detail", "palette", "surface", "under", "mask"):
            view = self._dummy_view
            if n in images:
                try:
                    view = self._texture_view(images[n], srgb[n], (prefix, n, id(images[n])))
                    drawn.add(n)
                except OSError as e:
                    print(f"[WARNING] model preview (wgpu): the skin's {n} texture is not drawn: {e}")
            views.append(view)
        has = drawn.__contains__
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
        top_down = has("albedo") and _top_down(views[0].texture)
        skin = (
            (1.0 if has("albedo") else 0.0, 1.0 if has("detail") else 0.0,
             1.0 if has("surface") else 0.0, 1.0 if has("palette") else 0.0),
            (1.0 if has("under") else 0.0, 1.0 if has("mask") else 0.0, uv_flags, 1.0 if top_down else 0.0),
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
            slots = self._gpu.pipes().slots
            for vpath in material.textures():
                if len(views) >= slots:
                    print(f"[WARNING] model preview (wgpu): {material.name}: more maps than texture slots, "
                          f"{vpath} not drawn")
                    continue
                if vpath in (SKIN_VPATH, VARIANT_VPATH):
                    images = self._skin_images if vpath == SKIN_VPATH else self._variant_images
                    image, cache = images.get("albedo"), ("skin" if vpath == SKIN_VPATH else "variant", "tpl")
                else:
                    image = as_drawn(loaded, vpath)
                    cache = ("window" if str(draw_key[1]).startswith(_WIN) else "layered", vpath)
                if image is None:
                    continue
                cache += getattr(image, "channels", 4), image.width(), getattr(image, "lone", False)
                try:
                    view = self._texture_view(image, bool(loaded.srgb.get(vpath)), cache)
                except OSError as e:
                    print(f"[WARNING] model preview (wgpu): {material.name}: {vpath} not drawn: {e}")
                    continue
                slot_of[vpath] = len(views) | (S.TOP_DOWN if _top_down(view.texture) else 0)
                views.append(view)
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

    def _bind_groups_for(self, draw_key: tuple) -> tuple:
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
        ubuf = dev.create_buffer_with_data(
            data=data, usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.STORAGE)
        pipes = gpu.pipes()
        views = (list(views) + [self._dummy_view] * (pipes.slots - len(views)))[:pipes.slots]
        record = {"buffer": ubuf, "offset": 0, "size": _MAT_SIZE}
        entries = [
            {"binding": 0, "resource": record},
            {"binding": 1, "resource": self._stage.sampler},
            {"binding": 2, "resource": record},
        ]
        if pipes.bgl_maps is None:
            entries += [{"binding": S.FIRST_MAP + i, "resource": v} for i, v in enumerate(views)]
        groups = (dev.create_bind_group(layout=pipes.bgl_mat, entries=entries),)
        if pipes.bgl_maps is not None:
            groups += (wgpu_raw.array_group(dev, pipes.bgl_maps, views),)
        self._mat_groups[draw_key] = (ubuf, groups)
        return groups

    def _upload(self):
        gpu = self._gpu
        wgpu, dev = gpu.wgpu, gpu.device
        self._prune_spare()
        budget_check = (self._tex_budget_dirty or self._skin_dirty or self._variant_dirty
                        or self._layered_dirty or self._smat_dirty)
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
                self._uploaded = {g.name: g.first for g in self._model.groups if g.count > 0}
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
        if self._layered_dirty or self._skin_tpl_dirty:
            self._skin_tpl_dirty = False
            self._drop_changed_layered()
        if self._layered_dirty:
            self._layered_dirty = False
            self._mat_groups = {k: v for k, v in self._mat_groups.items() if k[0] != "layered"}
        if self._layered:
            self._spare_layered_due = True
        if budget_check:
            self._tex_budget_dirty = False
            self._apply_texture_budget()
        if self._smat_dirty:
            self._smat_dirty = False
            self._drop_textures("legacy")
            self._mat_groups = {k: v for k, v in self._mat_groups.items() if k[0] != "legacy"}
        if self._frame_bg is None:
            stage = self._stage
            self._frame_bg = stage.frame_group(stage.frame_ubo, 0, self._env_view, stage.sh_buf)
            self._room_bg = stage.frame_group(stage.room_ubo, 0, self._room_view or self._env_view, stage.sh_buf)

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
        ex_buf = self._stage.ex_buf if slot == "_targets" else self._stage.still_ex_buf
        t = {
            "w": w, "h": h, "pw": pw, "msaa": msaa, "msaa_view": msaa.create_view(),
            "hdr": hdr, "hdr_view": hdr_view, "depth": depth, "depth_view": depth.create_view(),
            "ldr": ldr, "ldr_view": ldr.create_view(), "readback": readback,
        }
        t["ex_bg"] = dev.create_bind_group(layout=pipes.bgl_exposure, entries=[
            {"binding": 0, "resource": hdr_view},
            {"binding": 1, "resource": {"buffer": ex_buf, "offset": 0, "size": 16}},
            {"binding": 2, "resource": {"buffer": self._stage.ex_ubo, "offset": 0, "size": 48}},
        ])
        self._finish_targets(t, ex_buf)
        setattr(self, slot, t)
        return t

    def _finish_targets(self, t: dict, ex_buf) -> None:
        gpu = self._gpu
        wgpu, dev = gpu.wgpu, gpu.device
        pipes, w, h = gpu.pipes(), t["w"], t["h"]
        size = wgpu.BufferUsage.STORAGE
        qw, qh = max(1, w // 4), max(1, h // 4)
        tiles = (qw + 63) // 64, (qh + 63) // 64
        lengths = {"sharp": qw * qh * 4, "soft": qw * qh * 8, "grid": tiles[0] * tiles[1] * 32 * 8}
        buffers = {}
        for key, length in lengths.items():
            t[key] = dev.create_buffer(size=length, usage=size)
            buffers[key] = {"buffer": t[key], "offset": 0, "size": length}
        exposure = {"buffer": ex_buf, "offset": 0, "size": 16}
        numbers = {"buffer": self._stage.ex_ubo, "offset": 0, "size": 48}
        sampler = self._stage.env_sampler

        levels = max(1, int(math.log2(max(w, h, 1))) - 2)
        hw, hh = max(1, w // 2), max(1, h // 2)
        levels = min(levels, int(math.log2(max(hw, hh))) + 1)
        usage = wgpu.TextureUsage.STORAGE_BINDING | wgpu.TextureUsage.TEXTURE_BINDING

        def chain(count):
            texture = dev.create_texture(size=(hw, hh, 1), format=_HDR_FORMAT, usage=usage, mip_level_count=count)
            return texture, [texture.create_view(base_mip_level=i, mip_level_count=1) for i in range(count)]

        def groups(level, group):
            return (max(1, hw >> level) + 7) // 8, (max(1, hh >> level) + 7) // 8, group

        def bind(layout, resources):
            return dev.create_bind_group(layout=layout, entries=[
                {"binding": i, "resource": r} for i, r in enumerate(resources)])

        t["halo_down"], down = chain(levels)
        steps = [(pipes.cs_first, *groups(0, bind(pipes.bgl_bloom_first, (
            t["hdr_view"], exposure, numbers, sampler, buffers["soft"], buffers["grid"], down[0]))))]
        for i in range(1, levels):
            steps.append((pipes.cs_down, *groups(i, bind(pipes.bgl_bloom, (
                down[i - 1], down[i - 1], sampler, down[i])))))
        halo = down[-1]
        if levels > 1:
            t["halo_up"], up = chain(levels - 1)
            for i in range(levels - 2, -1, -1):
                steps.append((pipes.cs_up, *groups(i, bind(pipes.bgl_bloom, (halo, down[i], sampler, up[i])))))
                halo = up[i]
        local = bind(pipes.bgl_local, (t["hdr_view"], exposure, numbers,
                                       buffers["sharp"], buffers["soft"], buffers["grid"]))
        area = (qw + 7) // 8, (qh + 7) // 8
        t["finish"] = [(pipes.cs_light, *area, local), (pipes.cs_blur_x, *area, local),
                       (pipes.cs_blur_y, *area, local), (pipes.cs_grid, *tiles, local)] + steps
        t["tm_bg"] = bind(pipes.bgl_tonemap, (t["hdr_view"], exposure, numbers, halo, sampler,
                                              buffers["soft"], buffers["grid"]))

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

    def _has_steady_glow(self) -> bool:
        keys = {d[0] for draws in (self._draws_opaque, self._draws_blend, self._scene_draws) for d in draws}
        return any(layer.emissive_steady and any(layer.emissive)
                   for key in keys if key[0] == "layered"
                   for layer in self._layered_of(key[1]).material.layers)

    def _render(self, size: tuple[int, int] | None = None, meter: bool = True) -> QImage | None:
        if not self._ensure_gpu():
            return None
        gpu, stage = self._gpu, self._stage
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
        dev.queue.write_buffer(stage.frame_ubo, 0, self._frame_bytes(view_proj, cam))
        dev.queue.write_buffer(stage.room_ubo, 0, self._frame_bytes(view_proj, cam, True))
        dev.queue.write_buffer(stage.light_buf, 0, self._light_data)
        fixed = _FIXED_EXPOSURE.get(self._env_id, 0.0) if self._auto_exposure else 0.0
        scale = 2.0 ** (self._ev + (0.0 if self._env_id in _FIXED_EXPOSURE else self._player_ev))
        if fixed:
            now = min(max(fixed * scale, _EXPOSURE_RANGE[0]), _EXPOSURE_RANGE[1])
            for buffer in (stage.ex_buf, stage.still_ex_buf):
                dev.queue.write_buffer(buffer, 0, struct.pack("<4f", now, 0.0, fixed, 0.0))
        dev.queue.write_buffer(stage.ex_ubo, 0, struct.pack(
            "<12f", _EXPOSURE_TARGET, scale, 0.0, 0.0,
            float(w), float(h), *_EXPOSURE_RANGE,
            0.0 if (self._auto_exposure and meter and not fixed) else 1.0, 0.0, 0.0, 0.0))

        enc = dev.create_command_encoder()
        if size is not None and meter:
            enc.copy_buffer_to_buffer(stage.ex_buf, 0, stage.still_ex_buf, 0, 16)
        if shadows_changed:
            self._draw_shadows(enc)
        if self._env_live:
            bounds = self._shown_bounds()
            center = (bounds[0] + bounds[1]) * 0.5 if bounds is not None else np.array([0.0, gy + 0.8, 0.0])
            key = (self._env_id, tuple(np.round(center, 2)), round(gy, 4))
            if key != self._capture_key or shadows_changed:
                dev.queue.submit([enc.finish()])
                self._capture_environment(center)
                self._capture_key = key
                enc = dev.create_command_encoder()

        steady, times = self._has_steady_glow() or self._room_light() > 0.0, 1
        if steady and not fixed and (meter or not self._auto_exposure):
            times = 2 if gpu.is_software else 3
            if size is None and self._steady_known:
                times = 2 if self._settling else 1
                if not self._settling:
                    self._settle_timer.start()
        for _ in range(times):
            if steady:
                for ubo in (stage.frame_ubo, stage.room_ubo):
                    enc.copy_buffer_to_buffer(stage.ex_buf if size is None else stage.still_ex_buf, 0,
                                              ubo, _FRAME_EXPOSURE, 4)
            self._draw_picture(enc, pipes, t, w, h)
        if size is None:
            self._steady_known, self._settling = steady, False

        cp = enc.begin_compute_pass()
        for pipeline, across, along, group in t["finish"]:
            cp.set_pipeline(pipeline)
            cp.set_bind_group(0, group)
            cp.dispatch_workgroups(across, along, 1)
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
        gpu.ready.tidy()
        return img

    def _draw_picture(self, enc, pipes, t: dict, w: int, h: int) -> None:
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
        rp.set_bind_group(0, self._room_bg if self._env_live else self._frame_bg)
        rp.set_pipeline(pipes.sky)
        rp.draw(3, 1, 0, 0)
        rp.set_bind_group(0, self._room_bg)
        self._draw_scene(rp, pipes, blended=False)
        rp.set_bind_group(0, self._frame_bg)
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
                    _set_material(rp, self._bind_groups_for(draw_key))
                    for first, count in ranges:
                        rp.draw(count, 1, first, 0)
        rp.set_bind_group(0, self._room_bg)
        self._draw_scene(rp, pipes, blended=True)
        rp.set_bind_group(0, self._frame_bg)
        if self._vbuf is not None and self._draws_blend:
            rp.set_vertex_buffer(0, self._vbuf)
            rp.set_vertex_buffer(1, self._cbuf)
            rotation = (_rot_axis(self._pitch, 0) @ _rot_axis(self._yaw, 1))[:3, :3]
            for draw_key, pipe, name, first, count in self._blend_order(rotation):
                rp.set_pipeline(getattr(pipes, pipe))
                _set_material(rp, self._bind_groups_for(draw_key))
                rp.draw(count, 1, first, 0)
        rp.end()

        cp = enc.begin_compute_pass()
        cp.set_pipeline(pipes.exposure)
        cp.set_bind_group(0, t["ex_bg"])
        cp.dispatch_workgroups(1, 1, 1)
        cp.end()

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            due = self._dirty or self._frame is None or self._frame_size_changed()
            if due and _warming(self._backend, self._env_id):
                due = False
            elif due and self._says(self.covered):
                self._ensure_gpu()
                due = False
            if due:
                try:
                    frame = self._render()
                except Exception as e:
                    traceback.print_exc()
                    self._fail(f"{type(e).__name__}: {e}")
                    frame = None
                if frame is not None:
                    self._frame = frame
                    self._dirty = False
                    self.frameDrawn.emit()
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
