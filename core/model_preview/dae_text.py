from __future__ import annotations

import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

import numpy as np

_OPEN = re.compile(rb"<(?:float_array|vcount|p)(?:\s[^<>]*)?>")
_BATCH = 1 << 18
_WORKERS = max(1, min(6, (os.cpu_count() or 2) - 1))
_PAD = 24
_TIME = 0.15
_PLAIN_FOR = 1.0
_PLAIN_AT_ONCE = 16384
_PLAIN_LOCK = threading.Lock()
_LONG = 4 * _BATCH
_LONGEST = 64
_CARD = [None]
_FOR_CARD = 1 << 20
_FOR_NEW_CARD = 1 << 24
_POOL = None
_POOL_LOCK = threading.Lock()

_P10_INT = np.array([10 ** k for k in range(19)], dtype=np.uint64)
_P10 = np.array([10.0 ** k for k in range(23)], dtype=np.float64)
_KEEP = np.array([0] + [(0x0F0F0F0F0F0F0F0F >> (8 * (8 - n))) << (8 * (8 - n)) for n in range(1, 9)],
                 dtype=np.uint64)


def _pool() -> ThreadPoolExecutor:
    global _POOL
    with _POOL_LOCK:
        if _POOL is None:
            _POOL = ThreadPoolExecutor(max_workers=_WORKERS, thread_name_prefix="dae-numbers")
        return _POOL


def use_card(reader) -> None:
    _CARD[0] = reader


def expect(size: int) -> None:
    if size >= _FOR_NEW_CARD and _CARD[0] is not None:
        _CARD[0].prepare()


class _Contended(Exception):
    pass


class _Clock:
    _plain_until = 0.0

    def __init__(self, size: int):
        now = time.perf_counter()
        if now < _Clock._plain_until:
            raise _Contended
        self._end = now + _TIME * max(1.0, size / _BATCH)

    def check(self) -> None:
        now = time.perf_counter()
        if now > self._end:
            _Clock._plain_until = now + _PLAIN_FOR
            raise _Contended


def _convert_plain(texts: list, dtype) -> list:
    out = []
    for text in texts:
        words = bytes(text).decode("utf-8").split()
        parts = [np.array(words[k:k + _PLAIN_AT_ONCE], dtype=dtype)
                 for k in range(0, len(words), _PLAIN_AT_ONCE)]
        out.append(np.concatenate(parts) if len(parts) > 1 else
                   parts[0] if parts else np.zeros(0, dtype=dtype))
    return out


def _digits8(chars, end, count):
    v = chars[end - 8]
    v &= _KEEP[count]
    v *= np.uint64(2561)
    v >>= np.uint64(8)
    v &= np.uint64(0x00FF00FF00FF00FF)
    v *= np.uint64(6553601)
    v >>= np.uint64(16)
    v &= np.uint64(0x0000FFFF0000FFFF)
    v *= np.uint64(42949672960001)
    v >>= np.uint64(32)
    return v


def _digits16(chars, end, count):
    v = _digits8(chars, end, np.minimum(count, 8))
    long = np.flatnonzero(count > 8)
    if long.size:
        v[long] += _digits8(chars, end[long] - 8, count[long] - 8) * np.uint64(10 ** 8)
    return v


def _convert(texts: list, dtype, check=lambda: None) -> list:
    data = b" " * _PAD + b" ".join(texts) + b" "
    a = np.frombuffer(data, dtype=np.uint8)
    blank = a <= 32
    ends = np.flatnonzero(blank)[_PAD - 1:]
    start = ends[:-1] + 1
    ends = ends[1:]
    length = ends - start
    check()
    if length.size and length.min() == 0:
        full = length > 0
        start, ends, length = start[full], ends[full], length[full]
    offsets = np.cumsum([_PAD] + [len(t) + 1 for t in texts])
    cuts = np.searchsorted(start, offsets)
    n = start.size
    if n == 0:
        return [np.zeros(0, dtype=dtype) for _ in texts]

    check()
    dot = a == 46
    odd = (a > 57) | (a < 48)
    odd &= ~blank
    odd &= ~dot
    negative = a[start] == 45
    slow = np.zeros(n, dtype=bool)
    stop, shift = ends, None
    if np.count_nonzero(odd) != np.count_nonzero(negative):
        odd[start[negative]] = False
        at = np.flatnonzero(odd)
        owner = np.searchsorted(start, at, side="right") - 1
        slow[owner] = True
        if dtype != np.int64 and at.size > 1:
            e = np.flatnonzero((a[at[:-1]] == 101) & (at[1:] == at[:-1] + 1) & (a[at[1:]] == 45))
            e = e[np.bincount(owner, minlength=n)[owner[e]] == 2]
            who, where = owner[e], at[e]
            size = ends[who] - where - 2
            good = (size == 1) | (size == 2)
            who, where, size = who[good], where[good], size[good]
            power = a[ends[who] - 1].astype(np.int64) - 48
            power += np.where(size == 2, (a[ends[who] - 2].astype(np.int64) - 48) * 10, 0)
            slow[who] = False
            stop = ends.copy()
            stop[who] = where
            shift = np.zeros(n, dtype=np.int64)
            shift[who] = power

    check()
    chars = np.ndarray((a.size - 7,), dtype="<u8", buffer=data, strides=(1,))
    dots = np.flatnonzero(dot)
    whole = length - negative
    if dtype == np.int64:
        if dots.size:
            slow[np.searchsorted(start, dots, side="right") - 1] = True
        slow |= (whole > 16) | (whole < 1)
        whole = np.where(slow, 0, whole)
        value = _digits16(chars, ends, whole).view(np.int64)
        out = np.where(negative, -value, value)
    else:
        decimals = np.zeros(n, dtype=np.int64)
        point = stop
        if dots.size:
            if dots.size == n and (dots >= start).all() and (dots < stop).all():
                point = dots
                decimals = stop - dots - 1
            else:
                before = np.cumsum(dot, dtype=np.int32)
                points = before[ends] - before[start - 1]
                if points.max() > 1:
                    raise ValueError("two points in one number")
                owner = np.flatnonzero(points)
                point = stop.copy()
                point[owner] = dots
                decimals[owner] = stop[owner] - dots - 1
        check()
        whole = point - start - negative
        slow |= (whole > 8) | (decimals > 16) | (decimals < 0) | (whole + decimals > 18) | (whole + decimals < 1)
        if slow.any():
            whole = np.where(slow, 0, whole)
            decimals = np.where(slow, 0, decimals)
        check()
        m = _digits8(chars, point, whole)
        m *= _P10_INT[decimals]
        check()
        m += _digits16(chars, stop, decimals)
        slow |= m >= np.uint64(1 << 53)
        out = m.astype(np.float64)
        if shift is not None:
            decimals = decimals + shift
            slow |= decimals > 22
            decimals[slow] = 0
        out /= _P10[decimals]
        np.negative(out, where=negative, out=out)
    left = np.flatnonzero(slow)
    if left.size:
        out[left] = np.array([data[s:e].decode("utf-8")
                              for s, e in zip(start[left].tolist(), ends[left].tolist())], dtype=dtype)
    return [out[cuts[k]:cuts[k + 1]] for k in range(len(texts))]


class NumberTexts:

    def __init__(self, data: bytes, spans: list):
        self._view = memoryview(data)
        self._spans = spans
        self._arrays: dict = {}

    def text(self) -> bytes:
        return self._view.obj

    @staticmethod
    def _index(element):
        text = element.text if element is not None else None
        return int(text[1:]) if text and text[0] == "#" else None

    def nbytes(self) -> int:
        return self._view.nbytes + sum(a.nbytes for a in list(self._arrays.values()) if a is not None)

    def forget(self) -> None:
        self._arrays.clear()

    def load(self, elements, dtype, wanted=lambda: True) -> None:
        todo = []
        for element in elements:
            k = self._index(element)
            if k is not None and (k, dtype) not in self._arrays:
                self._arrays[(k, dtype)] = None
                todo.append(k)
        size = sum(self._spans[k][1] - self._spans[k][0] for k in todo)
        card = _CARD[0] if size >= _FOR_CARD else None
        if card is not None and not card.ready(size >= _FOR_NEW_CARD):
            card = None
        batches = self._batches(todo, card)

        def run(batch):
            texts = [self._view[start:end] for _k, start, end in batch]
            if card is not None and _CARD[0] is card:
                try:
                    return batch, card.convert(texts, dtype)
                except Exception as e:
                    print(f"[DEBUG] model preview: numbers not read by the graphics card: {type(e).__name__}: {e}")
                    if not isinstance(e, ValueError):
                        use_card(None)
            try:
                return batch, _convert(texts, dtype, _Clock(sum(map(len, texts))).check)
            except _Contended:
                with _PLAIN_LOCK:
                    return batch, _convert_plain(texts, dtype)

        results = map(run, batches) if len(batches) < 2 else _pool().map(run, batches)
        parts = []
        try:
            for batch, arrays in results:
                for (k, _start, end), array in zip(batch, arrays):
                    parts.append(array)
                    if end == self._spans[k][1]:
                        self._arrays[(k, dtype)] = parts[0] if len(parts) == 1 else np.concatenate(parts)
                        parts = []
                if not wanted():
                    if len(batches) > 1:
                        results.close()
                    break
        finally:
            for k in todo:
                if self._arrays.get((k, dtype)) is None:
                    self._arrays.pop((k, dtype), None)

    def _batches(self, keys: list, card) -> list:
        most, extra = (card.room, card.extra) if card is not None else (_LONG, 0)
        batches, batch, size = [], [], 0
        for k in keys:
            start, end = self._spans[k]
            while start < end:
                stop = end
                if end - start + extra > most:
                    stop = self._blank_before(start + most - extra)
                taken = stop - start + extra
                if batch and size + taken > (most if card is not None else _BATCH + _LONG):
                    batches.append(batch)
                    batch, size = [], 0
                batch.append((k, start, stop))
                size += taken
                if card is None and size >= _BATCH:
                    batches.append(batch)
                    batch, size = [], 0
                start = stop
        if batch:
            batches.append(batch)
        return batches

    def _blank_before(self, end: int) -> int:
        text = bytes(self._view[end - _LONGEST:end])
        for i in range(len(text) - 1, -1, -1):
            if text[i] <= 32:
                return end - len(text) + i
        raise ValueError("a number without an end")

    def get(self, element, dtype) -> np.ndarray:
        k = self._index(element)
        if k is None:
            text = element.text if element is not None else None
            if not text or not text.strip():
                return np.zeros(0, dtype=dtype)
            return np.array(text.split(), dtype=dtype)
        if self._arrays.get((k, dtype)) is None:
            self.load([element], dtype)
        return self._arrays[(k, dtype)]


def read_tree(data: bytes) -> tuple:
    pieces, spans = [], []
    cursor = pos = 0
    view = memoryview(data)
    while True:
        tag = _OPEN.search(data, pos)
        if tag is None:
            break
        start = pos = tag.end()
        if data[start - 2] == 47:
            continue
        end = data.find(b"<", start)
        if end < 0 or data[end + 1:end + 2] != b"/" or data.find(b"&", start, min(end, start + 64)) >= 0:
            raise ValueError("number list with other content")
        if end - start < 8:
            continue
        pieces += (view[cursor:start], b"#%d" % len(spans))
        spans.append((start, end))
        cursor = pos = end
    pieces.append(view[cursor:])
    return ET.fromstring(b"".join(pieces)), NumberTexts(data, spans)
