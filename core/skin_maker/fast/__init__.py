from __future__ import annotations

import ctypes
import os
import platform
import sys

import numpy as np

from core.skin_maker.fast import kinds as _k
from core.skin_maker.fast.kinds import (BETWEEN, BYTES, COLORS, KEEP, LAYER, MARK, POP, PUSH, TABLE, TILE, WEIGH)

_THREADS = max(1, min(16, os.cpu_count() or 1))


def _load():
    name = {"win32": "fast64.dll", "linux": "fast64.so"}.get(sys.platform)
    if not name or platform.machine().lower() not in ("amd64", "x86_64") or os.environ.get("BSS_NO_FAST"):
        return None
    try:
        library = ctypes.CDLL(os.path.join(os.path.dirname(os.path.abspath(__file__)), name))
        if not library.fast_usable() or library.fast_version() != _k.VERSION:
            return None
        library.fast_start.argtypes, library.fast_start.restype = [ctypes.c_int], None
        for name in ("fast_layers", "fast_halve", "fast_boxes", "fast_dabs", "fast_warp"):
            getattr(library, name).argtypes = [ctypes.c_void_p, ctypes.c_int]
        library.fast_show.argtypes = library.fast_hues.argtypes = library.fast_shrink.argtypes = [ctypes.c_void_p]
        spot, whole, real = ctypes.c_void_p, ctypes.c_int, ctypes.c_double
        library.fast_ranked.argtypes = library.fast_similar.argtypes = library.fast_ranked_fine.argtypes = library.fast_similar_fine.argtypes = [spot]
        library.fast_rank.argtypes = library.fast_rank_fine.argtypes = [spot, whole, whole]
        library.fast_chance.argtypes = [spot, spot, spot, ctypes.c_int64, ctypes.c_uint32]
        library.fast_clouds.argtypes = [spot, spot, spot, ctypes.c_int64, ctypes.c_float, ctypes.c_float, ctypes.c_uint32]
        library.fast_places.argtypes = [spot, spot, spot, ctypes.c_int64, spot, whole, whole, whole, whole]
        library.fast_pile.argtypes = [spot, whole, spot, spot, spot, spot, whole, whole, whole]
        library.fast_oil.argtypes = library.fast_oil_wide.argtypes = [spot, spot, spot, whole, whole, whole, whole]
        library.fast_escape.argtypes = [spot, spot, spot, spot, spot, spot, ctypes.c_int64, whole, real]
        library.fast_unpack.argtypes = [spot, spot, ctypes.c_int64, spot, whole, whole, whole]
        library.fast_start(_THREADS)
        return library
    except Exception as e:
        print(f"[WARNING] skin_maker: the fast library cannot be used: {type(e).__name__}: {e}")
        return None


_LIBRARY = _load()
ON = _LIBRARY is not None


def _memory():
    try:
        try:
            from numpy._core import _multiarray_umath as inside
        except ImportError:
            from numpy.core import _multiarray_umath as inside
        python = ctypes.pythonapi
        python.PyCapsule_New.restype, python.PyCapsule_New.argtypes = ctypes.py_object, [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p]
        python.PyCapsule_GetPointer.restype, python.PyCapsule_GetPointer.argtypes = ctypes.c_void_p, [ctypes.py_object, ctypes.c_char_p]
        _LIBRARY.fast_memory.restype, _LIBRARY.fast_memory.argtypes = ctypes.c_void_p, []
        functions = ctypes.cast(python.PyCapsule_GetPointer(inside._ARRAY_API, None), ctypes.POINTER(ctypes.c_void_p))
        choose = ctypes.PYFUNCTYPE(ctypes.py_object, ctypes.py_object)(functions[304])
        ours = python.PyCapsule_New(_LIBRARY.fast_memory(), b"mem_handler", None)
        before = choose(ours)
        try:
            fits = inside.get_handler_name(np.empty(1000)) == "skin_maker_memory"
        finally:
            choose(before)
        if fits:
            return lambda: choose(ours) and None
    except Exception as e:
        print(f"[WARNING] skin_maker: numpy's own memory is used: {type(e).__name__}: {e}")
    return lambda: None


use_memory = _memory() if ON else lambda: None


def _slow_where(array: np.ndarray) -> int:
    return array.__array_interface__["data"][0]


def _quick_where(array: np.ndarray) -> int:
    return _at(id(array) + _HEAD).value or 0


_at, _HEAD = ctypes.c_void_p.from_address, object.__basicsize__
_try = [np.empty((3, 5, 4), np.uint8), np.empty(1 << 20, np.uint32)]
where = _quick_where if sys.implementation.name == "cpython" and all(_quick_where(a) == _slow_where(a) for a in (*_try, _try[1][7:])) else _slow_where


def _call(name: str, rows: np.ndarray) -> None:
    if not getattr(_LIBRARY, name)(where(rows), len(rows)):
        raise MemoryError("skin_maker: no memory for the fast library")


class Programs:
    _ALL = 255

    def __init__(self):
        self._ops, self._jobs, self._starts, self._held, self.outs = [], [], [], [], []
        self._learners: dict = {}
        self.depth = 0

    def _new(self) -> np.ndarray:
        return np.empty((TILE, TILE, 4), np.uint8)

    def begin(self, under=None) -> int:
        out = self._new()
        self._starts.append(len(self._ops))
        self._jobs.append((where(out), 0 if under is None else where(under)))
        self._held.append(under)
        self.outs.append(out)
        self.depth = 0
        return len(self.outs) - 1

    def forget(self) -> None:
        del self._ops[self._starts.pop():]
        self._jobs.pop()
        self.outs.pop()

    def only(self):
        ops = self._ops[self._starts[-1]:]
        if not ops and not self._jobs[-1][1]:
            return None
        if len(ops) == 1 and not self._jobs[-1][1]:
            code, _mode, opacity, _flags, _src, mask, _table, value, *_rest = ops[0]
            if code == LAYER and opacity >= 256 and not mask and value == self._ALL:
                return self._held[-2]
        return False

    def _mask(self, mask) -> tuple:
        if isinstance(mask, int):
            return 0, mask, 0
        if isinstance(mask, tuple):
            self._held.append(mask[0])
            return where(mask[0]), mask[1], 0
        self._held.append(mask)
        return where(mask), 255, BYTES

    def layer(self, texels: np.ndarray, mask=255, mode: tuple = (0, None), opacity: float = 1.0, keep: bool = False) -> None:
        spot, value, flags = self._mask(mask)
        self._held += (texels, mode[1])
        self._ops.append((LAYER, mode[0], int(opacity * 256), flags | (KEEP if keep else 0), where(texels), spot,
                          0 if mode[1] is None else where(mode[1]), value, opacity, 0, 0))

    def push(self) -> None:
        self.depth += 1
        self._ops.append((PUSH, 0, 0, 0, 0, 0, 0, 0, 0.0, 0, 0))

    def weigh(self, mask) -> None:
        spot, value, flags = self._mask(mask)
        self._ops.append((WEIGH, 0, 0, flags, 0, spot, 0, value, 0.0, 0, 0))

    def pop(self, mode: tuple = (0, None), opacity: float = 1.0, keep: bool = False) -> None:
        self.depth -= 1
        self._held.append(mode[1])
        self._ops.append((POP, mode[0], int(opacity * 256), KEEP if keep else 0, 0, 0, 0 if mode[1] is None else where(mode[1]), 0, opacity, 0, 0))

    def mark(self) -> None:
        self.depth += 1
        self._ops.append((MARK, 0, 0, 0, 0, 0, 0, 0, 0.0, 0, 0))

    def between(self, mask, amount: float) -> None:
        self.depth -= 1
        spot, value, flags = self._mask(mask)
        self._ops.append((BETWEEN, 0, 0, flags, 0, spot, 0, value, amount / 255, 0, 0))

    def looked_up(self, table: np.ndarray, mask=255, mode: tuple = (0, None), opacity: float = 1.0, learn=None) -> None:
        self._learners[len(self._ops)] = learn
        spot, value, flags = self._mask(mask)
        self._held += (table, mode[1])
        self._ops.append((TABLE if table.ndim == 2 else COLORS, mode[0], int(opacity * 256), flags, 0 if mode[1] is None else where(mode[1]),
                          spot, where(table), value, 0.0, 0, 0))

    def run(self) -> list:
        if not self.outs:
            return []
        ops = np.array(self._ops, _k.OP) if self._ops else np.zeros(1, _k.OP)
        jobs = np.zeros(len(self.outs), _k.JOB)
        at = np.array([*self._starts, len(self._ops)], np.int64)
        places = np.array(self._jobs, np.uint64).reshape(-1, 2)
        jobs["out"], jobs["under"] = places[:, 0], places[:, 1]
        jobs["ops"], jobs["count"] = where(ops) + at[:-1].astype(np.uint64) * _k.OP.itemsize, np.diff(at)
        _call("fast_layers", jobs)
        for _ in range(len(self._learners) + 2 if (jobs["state"] == 3).any() else 0):
            if not self._learn(jobs):
                break
        return [out if state == 0 else None if state == 1 else int(color) if state == 2 else _k.UNKNOWN
                for out, state, color in zip(self.outs, jobs["state"].tolist(), jobs["color"].tolist())]


    def _learn(self, jobs: np.ndarray) -> bool:
        waiting = np.flatnonzero(jobs["state"] == 3).tolist()
        missing: dict = {}
        for i in waiting:
            learn = self._learners.get(self._starts[i] + int(jobs["at"][i]))
            if learn is None:
                return False
            missing.setdefault(learn, []).append(self.outs[i].view(np.uint32).ravel()[:int(jobs["color"][i])])
        for learn, colors in missing.items():
            learn(np.concatenate(colors))
        if waiting:
            again = jobs[waiting]
            _call("fast_layers", again)
            jobs[waiting] = again
        return bool(waiting)


def warped(jobs: list, channels: int, smooth: bool) -> list:
    rows, outs, held = np.zeros(len(jobs), _k.WARP), [], []
    for i, (tiles, matrix) in enumerate(jobs):
        out = np.empty((TILE, TILE, 4) if channels == 4 else (TILE, TILE), np.uint8)
        outs.append(out)
        left, top = min((x for x, _y in tiles), default=0), min((y for _x, y in tiles), default=0)
        across, down = max((x for x, _y in tiles), default=-1) - left + 1, max((y for _x, y in tiles), default=-1) - top + 1
        grid = np.zeros(max(1, across * down), np.uint64)
        for (x, y), texels in tiles.items():
            grid[(y - top) * across + x - left] = where(texels)
        held.append(grid)
        rows[i] = (where(out), where(grid), matrix, across, down, left, top, channels, smooth, 0, 0)
    _call("fast_warp", rows)
    return [None if state else out for out, state in zip(outs, rows["state"].tolist())]


def halved(parts: list, channels: int = 4) -> list:
    jobs, outs = np.zeros(len(parts), _k.HALF), []
    for i, four in enumerate(parts):
        out = np.empty((TILE, TILE, 4) if channels == 4 else (TILE, TILE), np.uint8)
        outs.append(out)
        kind, spot, color = [0] * 4, [0] * 4, [0] * 4
        for j, part in enumerate(four):
            if isinstance(part, int):
                kind[j], color[j] = 1, part
            elif part is not None:
                kind[j], spot[j] = 2, where(part)
        jobs[i] = (where(out), spot, kind, color, channels, 0, 0, 0)
    _call("fast_halve", jobs)
    return [out if state == 0 else None if state == 1 else int(color)
            for out, state, color in zip(outs, jobs["state"].tolist(), jobs["all"].tolist())]


def hues(colors: np.ndarray, table: np.ndarray, hue: float, saturation: float, lightness: float, colorize: bool) -> None:
    if not len(colors):
        return
    light, much = lightness / 100, np.float32(saturation / 100)
    row = np.array([(where(colors), where(table), len(colors), colorize, 0, 1 - light if light > 0 else 1 + light, max(light, 0),
                     hue % 360 / 60 if colorize else hue / 60, much if colorize else 1 + much,
                     max(1.01 - much, 0.01) if much > 0 and not colorize else 0, 0)], _k.HUES)
    if not _LIBRARY.fast_hues(where(row)):
        raise MemoryError("skin_maker: no memory for the fast library")


def shrunk(texels: np.ndarray) -> np.ndarray:
    height, width = texels.shape[0] // 2, texels.shape[1] // 2
    out = np.empty((height, width, 4), np.uint8)
    if height and width:
        row = np.array([(where(out), where(texels), texels.strides[0], width, height)], _k.SHRINK)
        if not _LIBRARY.fast_shrink(where(row)):
            raise MemoryError("skin_maker: no memory for the fast library")
    return out


def boxes(tiles: list) -> list:
    jobs = np.zeros(len(tiles), _k.BOX)
    jobs["texels"] = np.array([where(tile) for tile in tiles], np.uint64)
    jobs["bytes"] = [4 if tile.ndim == 3 else 1 for tile in tiles]
    _call("fast_boxes", jobs)
    return [(left, top, right, bottom) if right > left else ()
            for left, top, right, bottom in zip(*(jobs[name].tolist() for name in ("left", "top", "right", "bottom")))]


def dabs(tiles: dict) -> None:
    rows, jobs = [], []
    for texels, list_ in tiles.values():
        first = len(rows)
        for dab, x, y, opacity in list_:
            height, width = dab.shape[:2]
            left, top = max(0, x), max(0, y)
            wide, high = min(TILE, x + width) - left, min(TILE, y + height) - top
            if wide > 0 and high > 0:
                rows.append((where(dab) + (top - y) * dab.strides[0] + (left - x) * 4, dab.strides[0], left, top, wide, high, int(opacity * 256), 0))
        if len(rows) > first:
            jobs.append((where(texels), first, len(rows) - first))
    if not jobs:
        return
    table, made = np.array(rows, _k.DAB), np.zeros(len(jobs), _k.DABS)
    for i, (tile, first, count) in enumerate(jobs):
        made[i] = tile, where(table) + first * _k.DAB.itemsize, count, 0
    _call("fast_dabs", made)


def show(screen: np.ndarray, area: tuple, view, at: tuple, step, box: tuple, smooth: bool, ground=None, difference: bool = False,
         opacity: float = 1.0) -> None:
    s = np.zeros(1, _k.SHOW)
    s["screen"], s["screen_stride"] = where(screen), screen.strides[0]
    s["left"], s["top"], s["right"], s["bottom"] = area
    if view is not None:
        s["view"], s["view_stride"], s["view_h"], s["view_w"], s["picture"] = where(view), view.strides[0], view.shape[0], view.shape[1], 1
    s["x"], s["y"], s["smooth"], s["difference"], s["part"] = at[0], at[1], smooth, difference, int(opacity * 256) * 255 >> 8
    s["step"], s["step_down"] = step if isinstance(step, tuple) else (step, step)
    s["box_left"], s["box_top"], s["box_right"], s["box_bottom"] = box
    if ground is not None:
        s["ground"] = 1
        s["check"], s["light"], s["dark"], s["backdrop"] = ground
    if not _LIBRARY.fast_show(where(s)):
        raise MemoryError("skin_maker: no memory for the fast library")


__all__ = ["ON", "Programs", "boxes", "dabs", "halved", "hues", "show", "shrunk", "warped"]
