from __future__ import annotations

import math
import struct
import threading
from collections import OrderedDict

import numpy as np

from gui.components import wgpu_mips, wgpu_raw, wgpu_shaders

_KEPT = 48 * 1024 * 1024
_OFF = 9


def _weights(factor: int) -> np.ndarray:
    def lanczos(x: float) -> float:
        if not -3.0 <= x < 3.0:
            return 0.0
        if x == 0.0:
            return 1.0
        a, b = x * math.pi, x / 3 * math.pi
        return math.sin(a) / a * (math.sin(b) / b)

    many = 16
    lines = np.zeros((7, 6 * factor), np.int32)
    for line, at in enumerate((0, 1, 2, 8, many - 3, many - 2, many - 1)):
        centre = (at + 0.5) * factor
        low = max(0, int(centre - 3 * factor + 0.5))
        high = min(many * factor, int(centre + 3 * factor + 0.5))
        shares = [lanczos((x - centre + 0.5) * (1.0 / factor)) for x in range(low, high)]
        whole = 0.0
        for share in shares:
            whole += share
        start = factor * at - 5 * factor // 2
        for x, share in zip(range(low, high), shares):
            share = share / whole * (1 << 22)
            lines[line, x - start] = int(share + 0.5) if share >= 0 else int(share - 0.5)
    return lines


class BlockDecoder:

    def __init__(self, gpu, maker):
        self._gpu, self._maker = gpu, maker
        stage, dev = gpu.wgpu.ShaderStage.COMPUTE, gpu.device
        self._layout = dev.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": stage, "texture": {"sample_type": "unfilterable-float"}},
            {"binding": 1, "visibility": stage, "buffer": {"type": "uniform"}},
        ])
        self._pipeline_layout = dev.create_pipeline_layout(bind_group_layouts=[maker.layout, self._layout])
        self._ways: dict = {}
        self._lock = threading.Lock()

    @staticmethod
    def _way_of(image) -> tuple:
        halve = image.shrink == 4 and image.kind[:3] in ("bc4", "bc5")
        return (2 if halve else image.shrink), halve

    def opens(self, image) -> bool:
        w, h = image.width() << image.halvings, image.height() << image.halvings
        return (self._maker.fits(w, h) and (image.shrink == 1 or w * h <= wgpu_mips._BAND)
                and max(image.size) <= self._gpu.max_texture and self._way(*self._way_of(image)) is not None)

    def texture(self, image, skip: int = 0):
        way = self._way(*self._way_of(image))
        if way is None:
            raise RuntimeError("the graphics card does not decode this")
        return self._open(way, image.kind, image.block_bytes, *image.size, image.blocks()[0],
                          image.start, image.shrink, skip + image.halvings, opaque=image.opaque)

    def _open(self, way: tuple, kind: str, block: int, width: int, height: int, data, start: int,
              shrink: int, skip: int, read: bool = False, opaque: bool = False):
        gpu, maker, grey = self._gpu, self._maker, 1 if kind.startswith("bc4") else 2 if opaque else 0
        data = memoryview(data)

        def put(space, first: int, rows: int, bands: int):
            offset = maker.numbers_of(width // shrink, rows, grey=grey, bands=bands)[2]
            rows *= shrink
            blocks, plan = self._source(space, way, kind, block, width, rows, width // shrink, rows // shrink,
                                        offset, bands, grey)
            at = start + first * shrink * width // 16 * block
            wgpu_raw.write_levels(gpu.device, blocks,
                                  [(width, rows, data[at:at + width * rows // 16 * block])], block)
            return plan

        w, h = width // shrink, height // shrink
        texture = maker.make(w, h, skip, put, grey)
        if read:
            return np.frombuffer(gpu.device.queue.read_texture(
                {"texture": texture, "mip_level": 0, "origin": (0, 0, 0)},
                {"offset": 0, "bytes_per_row": w * 4, "rows_per_image": h}, (w, h, 1)), np.uint8)
        return texture

    def _source(self, space, way: tuple, kind: str, block: int, width: int, height: int, w: int, h: int,
                offset: int, bands: int, grey: int) -> tuple:
        key = (kind, width, height, w, bands, grey, width * height // 16 * block)
        kept: OrderedDict = space.sources
        if key in kept:
            kept.move_to_end(key)
            return kept[key]
        gpu, maker, usage = self._gpu, self._maker, self._gpu.wgpu.TextureUsage
        while kept and sum(k[-1] for k in kept) + key[-1] > _KEPT:
            kept.popitem(last=False)
        pipeline, weights = way
        blocks = wgpu_raw.texture(gpu.device, width, height, 1, usage.TEXTURE_BINDING | usage.COPY_DST, kind)
        group = gpu.device.create_bind_group(layout=self._layout, entries=[
            {"binding": 0, "resource": blocks.create_view()},
            {"binding": 1, "resource": {"buffer": weights, "offset": 0, "size": weights.size}}])
        plan = maker.plan(space, w, h, (pipeline, offset, (w + 7) // 8, (h + 7) // 8), group, bands=bands)
        kept[key] = blocks, plan
        return kept[key]

    def _way(self, factor: int, halve: bool):
        with self._lock:
            if (factor, halve) not in self._ways:
                try:
                    self._ways[factor, halve] = self._make_way(factor, halve)
                except Exception as e:
                    print(f"[DEBUG] wgpu: textures without smaller versions are decoded by the processor "
                          f"({type(e).__name__}: {e})")
                    self._ways[factor, halve] = None
            return self._ways[factor, halve]

    def _make_way(self, factor: int, halve: bool) -> tuple:
        gpu = self._gpu
        lines = _weights(max(2, factor))
        module = gpu.module(wgpu_shaders.blocks_wgsl(max(2, factor), halve, lines.size // 4))
        way = (gpu.device.create_compute_pipeline(layout=self._pipeline_layout, compute={
                   "module": module, "entry_point": "cs_open" if factor == 1 else "cs_shrink"}),
               gpu.device.create_buffer_with_data(data=lines, usage=gpu.wgpu.BufferUsage.UNIFORM))
        self._check(way, factor, halve)
        return way

    def _check(self, way: tuple, factor: int, halve: bool) -> None:
        from core.model_preview import dds_compat
        shrink = factor * 2 if halve else factor
        width, height = 128 * shrink, 64 * shrink
        kinds = [("bc4-r-unorm", b"BC4U", 8), ("bc5-rg-unorm", b"BC5U", 16)] if halve or factor < 4 else []
        if not halve:
            kinds.append(("bc7-rgba-unorm", b"DX10", 16))
        if factor == 1:
            kinds.append(("bc1-rgba-unorm", b"DXT1", 8))
        for kind, code, block in kinds:
            many = width * height // 16
            noise = (np.arange(many * block // 4, dtype=np.uint32) * np.uint32(2654435761)).view(np.uint8).copy()
            noise = noise.reshape(many, block)
            head = bytearray(148 if code == b"DX10" else 128)
            struct.pack_into("<4s7I", head, 0, b"DDS ", 124, 0x81007, height, width, noise.size, 0, 1)
            struct.pack_into("<2I4s", head, 76, 32, 4, code)
            struct.pack_into("<I", head, 108, 0x1000)
            if code == b"DX10":
                noise[:, 0] = (noise[:, 0] | 1) << (np.arange(many) % 8).astype(np.uint8)
                struct.pack_into("<5I", head, 128, 98, 3, 0, 1, 0)
            file = bytes(head) + noise.tobytes()
            wanted = dds_compat.load_rgba(file, width // shrink)
            if wanted is None:
                raise RuntimeError("no picture to compare with")
            made = self._open(way, kind, block, width, height, file, len(head), shrink, 0, read=True)
            made = made.reshape(height // shrink, width // shrink, 4)[::-1]
            off = int(np.abs(made.astype(np.int16) - wanted).max())
            if off > (0 if kind.startswith("bc7") else _OFF):
                raise RuntimeError(f"the graphics card decodes {kind} differently (off by {off})")
