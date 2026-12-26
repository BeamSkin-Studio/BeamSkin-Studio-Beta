from __future__ import annotations

import math
import threading

import numpy as np

from core.model_preview import mip_cache
from gui.components import wgpu_raw, wgpu_shaders

_STRIDE = 256
_LEVELS = 16
_SIZES = 256
_LARGE = 1 << 20
_BAND = 1 << 22


def _layout(w: int, h: int, count: int) -> tuple:
    levels, at = [], 0
    for level in range(count):
        lw, lh = max(1, w >> level), max(1, h >> level)
        pitch = max(64, lw)
        levels.append((at, pitch, lw, lh))
        at = (at + pitch * lh + 127) // 128 * 128
    return levels, at


def _straight_table():
    from PySide6.QtGui import QImage
    alpha = np.arange(256, dtype=np.uint8)[:, None]
    pixels = np.empty((256, 256, 4), np.uint8)
    pixels[..., :3] = np.minimum(np.arange(256, dtype=np.uint8)[None, :], alpha)[..., None]
    pixels[..., 3] = alpha
    image = QImage(pixels.data, 256, 256, 1024, QImage.Format_ARGB32_Premultiplied
                   ).convertToFormat(QImage.Format_RGBA8888)
    return np.frombuffer(image.constBits(), np.uint8).reshape(256, 256, 4)[..., 0].copy()


def _qt_levels(pixels) -> tuple:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    n = len(pixels)
    image = QImage(pixels.data, n, n, n * 4, QImage.Format_RGBA8888)
    small = [np.frombuffer(data, np.uint8).reshape(h, w, 4) for w, h, data in mip_cache.build_chain(image)]
    large = [small[0]]
    level = QImage(small[0].tobytes(), n, n, n * 4, QImage.Format_RGBA8888)
    while level.width() > 1:
        level = level.convertToFormat(QImage.Format_ARGB32_Premultiplied).scaled(
            level.width() // 2, level.height() // 2, Qt.IgnoreAspectRatio, Qt.SmoothTransformation
        ).convertToFormat(QImage.Format_RGBA8888)
        large.append(np.frombuffer(level.constBits(), np.uint8).reshape(level.height(), level.width(), 4).copy())
    return small, large


def _noise(many: int):
    return (np.arange(many, dtype=np.uint32) * np.uint32(2654435761) >> np.uint32(23)).astype(np.uint8)


class MipMaker:
    def __init__(self, gpu):
        self.wgpu, self.device, self._work, self._gpu = gpu.wgpu, gpu.device, gpu.work, gpu
        stage, usage = self.wgpu.ShaderStage.COMPUTE, self.wgpu.BufferUsage
        dev = self.device
        self.layout = dev.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": stage, "buffer": {"type": "storage"}},
            {"binding": 1, "visibility": stage, "buffer": {"type": "read-only-storage"}},
            {"binding": 2, "visibility": stage, "buffer": {"type": "uniform", "has_dynamic_offset": True,
                                                           "min_binding_size": 48}},
        ])
        layout = dev.create_pipeline_layout(bind_group_layouts=[self.layout])
        module = gpu.module(wgpu_shaders.MIPS_WGSL)
        self._flip = dev.create_compute_pipeline(
            layout=layout, compute={"module": module, "entry_point": "cs_flip"})
        self._half = dev.create_compute_pipeline(
            layout=layout, compute={"module": module, "entry_point": "cs_half"})
        self.table = dev.create_buffer_with_data(data=_straight_table(), usage=usage.STORAGE)
        self.numbers = dev.create_buffer(size=_SIZES * _LEVELS * _STRIDE, usage=usage.UNIFORM | usage.COPY_DST)
        if _BAND * 4 // 3 + 4096 > min(gpu.max_storage, gpu.max_buffer) // 4:
            raise RuntimeError("the graphics card has no room for a picture")
        self._largest = gpu.max_texture ** 2
        self.calls = wgpu_raw.Calls()
        self._sizes: dict = {}
        self._size_lock = threading.Lock()
        self._value_steps = None
        self._value_lock = threading.Lock()
        self._check()

    def fits(self, w: int, h: int) -> bool:
        return w >= 64 and w & (w - 1) == 0 and h > 0 and h & (h - 1) == 0 and w * h <= self._largest

    def failed(self, w: int, h: int) -> None:
        self._largest = min(self._largest, w * h - 1)

    def texture(self, image, skip: int = 0):
        from PySide6.QtGui import QImage
        picture = image.convertToFormat(QImage.Format_RGBA8888)
        w, h = picture.width(), picture.height()
        if picture.bytesPerLine() != w * 4:
            picture = picture.copy()
        pixels = memoryview(picture.constBits())
        return self.make(w, h, skip, lambda space, first, rows, bands: self._put(
            space, pixels[first * w * 4:(first + rows) * w * 4], w, rows, bands=bands))

    def make(self, w: int, h: int, skip: int, put, grey: bool = False):
        count = int(math.floor(math.log2(max(w, h)))) + 1
        skip = min(skip, count - 1)
        usage = self.wgpu.TextureUsage
        target = wgpu_raw.texture(self.device, max(1, w >> skip), max(1, h >> skip), count - skip,
                                  usage.TEXTURE_BINDING | usage.COPY_DST | usage.COPY_SRC)
        rows = min(h, _BAND // w)
        bands = h // rows
        levels, words, _offset = self.numbers_of(w, rows, grey=grey, bands=bands)
        at, pitch, last_w, _one = levels[-1]
        last = len(levels) - 1
        space = self._work.take(words)
        try:
            if bands == 1:
                self.calls.run(self.device, put(space, 0, rows, 1), target, skip)
                return target
            small = self.device.create_buffer(size=bands * pitch * 4, usage=(
                self.wgpu.BufferUsage.COPY_DST | self.wgpu.BufferUsage.COPY_SRC))
            for band in range(bands):
                below = bands - 1 - band
                self.calls.run(self.device, put(space, band * rows, rows, bands), target, skip,
                               (at * 4, pitch * 4, small, below * pitch * 4), below * rows)
            encoder = self.device.create_command_encoder()
            encoder.copy_buffer_to_buffer(small, 0, space.buffer, 0, small.size)
            self.device.queue.submit([encoder.finish()])
            key = (last_w, bands, "small")
            plan = space.plans.get(key)
            if plan is None:
                plan = space.plans[key] = self.plan(space, last_w, bands, None)
            self.calls.run(self.device, plan, target, skip - last)
        finally:
            self._work.give(space)
        return target

    def takes_values(self, image) -> bool:
        return max(image.size) <= self._gpu.max_texture and self.ready_for_values()

    def ready_for_values(self) -> bool:
        with self._value_lock:
            if self._value_steps is None:
                try:
                    self._value_steps = self._make_value_steps()
                except Exception as e:
                    print(f"[DEBUG] wgpu: textures of one channel get all four ({type(e).__name__}: {e})")
                    self._value_steps = False
            return bool(self._value_steps)

    def values(self, image, skip: int = 0):
        texture, space, _levels = self._values(self._value_steps, image.texels(), image.left_out + skip)
        self._work.give(space)
        return texture

    def _make_value_steps(self) -> tuple:
        dev, stage = self.device, self.wgpu.ShaderStage.COMPUTE
        reads = dev.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": stage, "texture": {"sample_type": "unfilterable-float"}}])
        layout = dev.create_pipeline_layout(bind_group_layouts=[self.layout, reads])
        module = self._gpu.module(wgpu_shaders.VALUES_WGSL)
        first, following = (dev.create_compute_pipeline(layout=layout, compute={
            "module": module, "entry_point": entry}) for entry in ("cs_first", "cs_next"))
        steps = reads, first, following
        n = 64
        texels = _noise(n * n).reshape(n, n)
        texels[: n // 2, 40:] = (texels[: n // 2, 40:] >> 3) + np.arange(n // 2, dtype=np.uint8)[:, None] * 7
        pixels = np.dstack([texels, texels, texels, np.full_like(texels, 255)])
        for expected, large in zip(_qt_levels(pixels), (_LARGE, 1)):
            _texture, space, levels = self._values(steps, texels, 0, large)
            try:
                got = np.frombuffer(dev.queue.read_buffer(space.buffer, 0, space.words * 4), np.uint8)
            finally:
                self._work.give(space)
            for (at, pitch, w, h), wanted in zip(levels, expected[1:]):
                made = got[at * 4:(at + pitch * h) * 4].reshape(h, pitch * 4)[::-1, :w]
                off = int(np.abs(made.astype(np.int16) - wanted[..., 0]).max())
                if off > 2:
                    raise RuntimeError(f"the graphics driver computes other texels (off by {off})")
        return steps

    def _values(self, steps: tuple, texels, skip: int, large: int = _LARGE) -> tuple:
        reads, first, following = steps
        h, w = texels.shape
        count = max(w, h).bit_length()
        skip = min(skip, count - 1)
        usage, dev = self.wgpu.TextureUsage, self.device
        target = wgpu_raw.texture(dev, max(1, w >> skip), max(1, h >> skip), count - skip,
                                  usage.TEXTURE_BINDING | usage.COPY_DST | usage.COPY_SRC, "r8unorm")
        whole = target if not skip else wgpu_raw.texture(
            dev, w, h, 1, usage.TEXTURE_BINDING | usage.COPY_DST, "r8unorm")
        wgpu_raw.write_levels(dev, whole, [(w, h, texels)], texel_bytes=1)
        levels, at = [], 0
        for level in range(1, count):
            lw, lh = max(1, w >> level), max(1, h >> level)
            pitch = (lw + 255) // 256 * 64
            levels.append((at, pitch, lw, lh))
            at = (at + pitch * lh + 127) // 128 * 128
        rows, source = np.zeros((len(levels), _STRIDE // 4), np.uint32), (0, 0, w, h)
        for row, target_level in zip(rows, levels):
            row[:9] = source + target_level + (int(source[2] * source[3] >= large),)
            source = target_level
        offset = self._describe((w, h, large, "values"), rows)
        space = self._work.take(at)
        try:
            group = dev.create_bind_group(layout=reads, entries=[{"binding": 0, "resource": whole.create_view()}])
            plan = wgpu_raw.Plan(
                space.buffer, [(at * 4, pitch * 4, lh, lw, lh) for at, pitch, lw, lh in levels],
                self._group_of(space),
                [(following if k else first, offset + k * _STRIDE, (lw + 31) // 32, (lh + 7) // 8)
                 for k, (_at, _pitch, lw, lh) in enumerate(levels)], group)
            self.calls.run(dev, plan, target, skip - 1)
        except BaseException:
            self._work.give(space)
            raise
        return target, space, levels

    def _describe(self, key, rows) -> int:
        with self._size_lock:
            known = self._sizes.get(key)
            if known is None:
                known = self._sizes[key] = self._write_numbers(rows)
            return known

    def _write_numbers(self, rows) -> int:
        if len(self._sizes) >= _SIZES:
            raise RuntimeError("too many texture sizes")
        offset = len(self._sizes) * _LEVELS * _STRIDE
        self.device.queue.write_buffer(self.numbers, offset, rows)
        return offset

    def _group_of(self, space):
        if space.group is None:
            space.group = self.device.create_bind_group(layout=self.layout, entries=[
                {"binding": 0, "resource": {"buffer": space.buffer}},
                {"binding": 1, "resource": {"buffer": self.table}},
                {"binding": 2, "resource": {"buffer": self.numbers, "offset": 0, "size": 48}},
            ])
        return space.group

    def numbers_of(self, w: int, h: int, large: int = _LARGE, grey: bool = False, bands: int = 1) -> tuple:
        key = (w, h, large, grey, bands)
        with self._size_lock:
            known = self._sizes.get(key)
            if known is None:
                levels, words = _layout(w, h, (max(w, h) if bands == 1 else h).bit_length())
                rows = np.zeros((len(levels), _STRIDE // 4), np.uint32)
                rows[0, :9] = (0, w, w, h, 0, w, w, h, int(grey))
                for level in range(1, len(levels)):
                    source, target = levels[level - 1], levels[level]
                    rows[level, :9] = source + target + (int(source[2] * source[3] * bands >= large),)
                known = self._sizes[key] = (levels, words, self._write_numbers(rows))
            return known

    def plan(self, space, w: int, h: int, first: tuple | None, reads=None, large: int = _LARGE,
             bands: int = 1) -> wgpu_raw.Plan:
        group = self._group_of(space)
        levels, _words, offset = self.numbers_of(w, h, large, bands=bands)
        steps = [(self._half, offset + k * _STRIDE, (lw + 7) // 8, (lh + 7) // 8)
                 for k, (_at, _pitch, lw, lh) in enumerate(levels) if k]
        if first is not None:
            steps.insert(0, first)
        copies = [(at * 4, pitch * 4, lh, lw, lh) for at, pitch, lw, lh in levels]
        return wgpu_raw.Plan(space.buffer, copies, group, steps, reads)

    def _put(self, space, pixels, w: int, h: int, large: int = _LARGE, bands: int = 1) -> wgpu_raw.Plan:
        key = (w, h, large, bands)
        plan = space.plans.get(key)
        if plan is None:
            offset = self.numbers_of(w, h, large, bands=bands)[2]
            flip = (self._flip, offset, (w + 63) // 64, h // 2) if h > 1 else None
            plan = space.plans[key] = self.plan(space, w, h, flip, large=large, bands=bands)
        wgpu_raw.write_buffer(self.device, space.buffer, pixels)
        return plan

    def _check(self) -> None:
        n = 64
        pixels = _noise(n * n * 4).reshape(n, n, 4)
        pixels[:, :24, 3] = 255
        pixels[:, 40:52, 3] = np.where(pixels[:, 40:52, 3] < 128, 0, 255)
        pixels[: n // 2, 52:] = (pixels[: n // 2, 52:] >> 3) + np.arange(n // 2, dtype=np.uint8)[:, None, None] * 7
        usage = self.wgpu.TextureUsage
        for expected, limit in zip(_qt_levels(pixels), (_LARGE, 1)):
            levels, words, _offset = self.numbers_of(n, n, limit)
            space = self._work.take(words)
            try:
                target = wgpu_raw.texture(self.device, n, n, len(levels), usage.TEXTURE_BINDING | usage.COPY_DST)
                self.calls.run(self.device, self._put(space, pixels, n, n, limit), target)
                got = np.frombuffer(self.device.queue.read_buffer(space.buffer, 0, words * 4), np.uint8)
            finally:
                self._work.give(space)
            for (at, pitch, w, h), wanted in zip(levels, expected):
                made = got[at * 4:(at + pitch * h) * 4].reshape(h, pitch, 4)[:, :w]
                off = int(np.abs(made.astype(np.int16) - wanted).max())
                if off > (2 if at else 0):
                    raise RuntimeError(f"the graphics driver computes other texels (off by {off})")
