from __future__ import annotations

import threading
import time
from collections import OrderedDict

import numpy as np

from gui.components import wgpu_raw

_SPACES = 3
_WORDS = 2048 * 2048 // 3 * 4 + 4096
_IDLE = 5.0


class Space:

    def __init__(self, gpu, words: int):
        usage = gpu.wgpu.BufferUsage
        self.words = words
        self.buffer = gpu.device.create_buffer(
            size=words * 4, usage=usage.STORAGE | usage.COPY_DST | usage.COPY_SRC)
        self.group = None
        self.plans: dict = {}
        self.sources: OrderedDict = OrderedDict()


class WorkBuffers:

    def __init__(self, gpu, words: int = _WORDS):
        self._gpu, self._words = gpu, words
        self._free: list = []
        self._made = 0
        self._turn = threading.Condition()
        self._last = 0.0
        self._sweeping = False

    def take(self, words: int) -> Space:
        with self._turn:
            while self._made >= _SPACES and not self._free:
                self._turn.wait()
            space = self._free.pop() if self._free else None
            if space is None:
                self._made += 1
        if space is not None and space.words >= words:
            return space
        try:
            return Space(self._gpu, max(words, self._words))
        except Exception:
            with self._turn:
                self._made -= 1
                self._turn.notify()
            raise

    def give(self, space: Space) -> None:
        with self._turn:
            self._last = time.monotonic()
            if space.words > self._words:
                self._made -= 1
            else:
                self._free.append(space)
            self._turn.notify()
            if self._sweeping:
                return
            self._sweeping = True
        timer = threading.Timer(_IDLE, self._sweep)
        timer.daemon = True
        timer.start()

    def _sweep(self) -> None:
        with self._turn:
            left = self._last + _IDLE - time.monotonic()
            if left <= 0:
                self._made -= len(self._free)
                self._free.clear()
                self._sweeping = False
                return
        timer = threading.Timer(left + 0.1, self._sweep)
        timer.daemon = True
        timer.start()


class BlockUploads:

    most = _WORDS * 4

    def __init__(self, gpu):
        self._gpu = gpu
        self._calls = wgpu_raw.Calls()

    @staticmethod
    def _layout(levels: list, block: int) -> tuple:
        start, taken, moved, copies, at = levels[0][2], 0, [], [], 0
        for w, h, where, size in levels:
            across, rows = (w + 3) // 4, (h + 3) // 4
            row, offset = across * block, where - start
            if not moved and row % 256 == 0 and offset % 512 == 0:
                taken = at = offset + size
                pitch = row
            else:
                offset, pitch = (at + 511) // 512 * 512, (row + 255) // 256 * 256
                moved.append((where, row, rows, offset, pitch))
                at = offset + pitch * rows
            copies.append((offset, pitch, rows, across * 4, rows * 4))
        return taken, moved, copies, (at + 3) // 4 * 4

    def texture(self, image, skip: int = 0):
        gpu = self._gpu
        data, levels = image.blocks(skip)
        taken, moved, copies, size = self._layout(levels, image.block_bytes)
        file = np.frombuffer(data, np.uint8)
        begin = levels[0][2]
        rest = None
        if moved:
            first = moved[0][3]
            rest = np.zeros(size - first, np.uint8)
            for where, row, rows, offset, pitch in moved:
                rest[offset - first:offset - first + pitch * rows].reshape(rows, pitch)[:, :row] = (
                    file[where:where + row * rows].reshape(rows, row))
        usage = gpu.wgpu.TextureUsage
        w, h = levels[0][:2]
        target = wgpu_raw.texture(gpu.device, w, h, len(levels),
                                  usage.TEXTURE_BINDING | usage.COPY_DST | usage.COPY_SRC, image.kind)
        space = gpu.work.take(size // 4)
        try:
            if taken:
                wgpu_raw.write_buffer(gpu.device, space.buffer, file[begin:begin + taken])
            if rest is not None:
                wgpu_raw.write_buffer(gpu.device, space.buffer, rest, moved[0][3])
            key = (image.block_bytes, w, h, len(levels))
            plan = space.plans.get(key)
            if plan is None:
                plan = space.plans[key] = wgpu_raw.Plan(space.buffer, copies)
            self._calls.run(gpu.device, plan, target)
        finally:
            gpu.work.give(space)
        return target
