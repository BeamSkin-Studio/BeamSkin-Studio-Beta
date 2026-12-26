from __future__ import annotations

import re
import struct
import threading

import numpy as np

from gui.components import wgpu_raw, wgpu_shaders, wgpu_uploads

ROOM = 4 * 1024 * 1024
_BLOCKS = ROOM // 256
_COUNTS = _BLOCKS * 64
_FOUND = _COUNTS + _BLOCKS + _BLOCKS // 256
_MOST = ROOM // 2
_WORDS = _FOUND + 2 + 2 * _MOST

_VALUE = np.int64((1 << 53) - 1)
_ABOVE = 53
_MINUS, _OTHER, _MARK = 1 << 58, 1 << 59, 1 << 60
_SCALE = np.array([10.0 ** k for k in range(23)] + [1.0] * 9, np.float64)
_SCALE = np.concatenate([_SCALE, -_SCALE])
_WORD = re.compile(rb"[^\x00-\x20]+")


class NumberReader:
    room = ROOM - 512
    extra = 3

    def __init__(self, gpu):
        self._gpu = gpu
        self._work = wgpu_uploads.WorkBuffers(gpu, _WORDS)
        self._steps, self._layout, self._calls = None, None, None
        self._lock = threading.Lock()
        self._thread = None
        self._good = gpu.max_storage >= _WORDS * 4 and gpu.max_buffer >= _WORDS * 4

    def prepare(self) -> None:
        with self._lock:
            if self._good and self._thread is None:
                self._thread = threading.Thread(target=self._make, name="preview-numbers", daemon=True)
                self._thread.start()

    def ready(self, wait: bool = True) -> bool:
        if wait:
            self.prepare()
            if self._thread is not None:
                self._thread.join()
        return self._good and self._thread is not None and not self._thread.is_alive()

    def _make(self) -> None:
        gpu = self._gpu
        try:
            stage = gpu.wgpu.ShaderStage.COMPUTE
            self._layout = gpu.device.create_bind_group_layout(
                entries=[{"binding": 0, "visibility": stage, "buffer": {"type": "storage"}}])
            layout = gpu.device.create_pipeline_layout(bind_group_layouts=[self._layout])
            module = gpu.module(wgpu_shaders.numbers_wgsl(_BLOCKS))
            self._steps = [
                (gpu.device.create_compute_pipeline(layout=layout, compute={"module": module, "entry_point": name}),
                 None, groups, 1)
                for name, groups in (("cs_count", _BLOCKS // 64), ("cs_row", _BLOCKS // 256), ("cs_all", 1),
                                     ("cs_read", _BLOCKS // 64))]
            self._calls = wgpu_raw.Calls()
            self._check()
        except Exception as e:
            self._good = False
            print(f"[DEBUG] wgpu: the processor reads the numbers of models ({type(e).__name__}: {e})")

    def _check(self) -> None:
        from core.model_preview import dae_text
        digits = (np.arange(6000, dtype=np.uint32) * np.uint32(2654435761)).tolist()
        real = ["0", "-0", "0.0", "-0.000", "1", "-1.", ".5", "-.25", "007.50", "1e-05", "-2.5e-7", "3e-10", "12e-22",
                "1e-23", "1e5", "1E-3", "+4", "2.5e+03", "9007199254740991", "9007199254740992", "0.1234567890123456789",
                "123456789.123456789", "99999999999999999999", "0.00000000000000000001", "nan", "-inf"]
        real += [f"{'-' if d & 64 else ''}{d % 10 ** (d % 11) / 10 ** (d >> 28 & 7):.{d >> 24 & 15}g}" for d in digits]
        whole = ["0", "-0", "-17", "007", "9007199254740991", "9007199254740993"] + [str(d >> (d & 31)) for d in digits]
        for numbers, dtype in ((real, np.float64), (whole, np.int64)):
            blanks = (" ", "\n", "  ", "\t ")
            texts = ["".join(n + blanks[k % 4] for k, n in enumerate(numbers[a:b])).encode()
                     for a, b in ((0, 5), (5, 40), (40, 41), (41, 4000), (4000, None))]
            wanted = [dae_text._convert_plain([text], dtype)[0] for text in texts]
            for made, right in zip(self.convert(texts, dtype), wanted):
                if made.dtype != right.dtype or made.tobytes() != right.tobytes():
                    raise RuntimeError("the graphics driver computes other numbers")

    def convert(self, texts: list, dtype) -> list:
        whole = dtype == np.int64
        size = 5 + sum(len(text) + 3 for text in texts)
        blocks = (size + 255) // 256
        pieces = [struct.pack("<I", blocks | whole << 31)]
        for text in texts:
            pieces += (b" ~ ", text)
        pieces.append(b" " * (blocks * 256 + 1 - size))
        data = b"".join(pieces)
        space = self._work.take(_WORDS)
        try:
            return self._read(space, data, len(texts), whole)
        finally:
            self._work.give(space)

    def _read(self, space, data: bytes, lists: int, whole: bool) -> list:
        device, usage = self._gpu.device, self._gpu.wgpu.BufferUsage
        if space.group is None:
            space.group = device.create_bind_group(layout=self._layout, entries=[
                {"binding": 0, "resource": {"buffer": space.buffer}}])
            space.plans = [wgpu_raw.Plan(space.buffer, [], space.group, self._steps), wgpu_raw.Plan(space.buffer, [])]
            space.back = device.create_buffer(size=8 + _MOST * 8, usage=usage.MAP_READ | usage.COPY_DST)
            space.scratch = np.empty((2, _MOST), np.int64)
        wgpu_raw.write_buffer(device, space.buffer, data)
        enough, back = min(_MOST, len(data) // (4 if whole else 7) + 64), space.back
        for plan in space.plans:
            self._calls.run(device, plan, part=(_FOUND * 4, 8 + enough * 8, back, 0))
            back.map_async("READ_NOSYNC", 0, 8 + enough * 8).sync_wait()
            try:
                got = np.frombuffer(back.read_mapped(0, 8 + enough * 8, copy=False), np.int64)
                count = int(got[0])
                if count <= enough:
                    return self._numbers(got[1:1 + count], space.scratch[:, :count], data, lists, whole)
                enough = count
            finally:
                got = None
                back.unmap()
        raise RuntimeError("more numbers than there can be")

    @staticmethod
    def _numbers(got, scratch, data: bytes, lists: int, whole: bool) -> list:
        a, b = scratch
        if whole:
            out = np.bitwise_and(got, _VALUE)
            odd = np.flatnonzero(got > _VALUE)
        else:
            out = np.bitwise_and(got, _VALUE, out=a).astype(np.float64)
            np.right_shift(got, _ABOVE, out=a)
            out /= np.take(_SCALE, np.bitwise_and(a, 63, out=a), out=b.view(np.float64), mode="clip")
            odd = np.flatnonzero(got >= _OTHER)
        kinds = got[odd]
        marks = odd[kinds >= _MARK]
        if marks.size != lists:
            raise ValueError("a list of numbers with something else in it")
        if whole:
            minus = odd[(kinds & (_MARK | _OTHER | _MINUS)) == _MINUS]
            out[minus] = -out[minus]
        other = (kinds & (_MARK | _OTHER)) == _OTHER
        if other.any():
            starts = (kinds[other] & 0xFFFFFFFF).tolist()
            out[odd[other]] = np.array([_WORD.match(data, at).group().decode("utf-8") for at in starts], out.dtype)
        ends = marks[1:].tolist() + [out.size]
        return [out[start + 1:end] for start, end in zip(marks.tolist(), ends)]
