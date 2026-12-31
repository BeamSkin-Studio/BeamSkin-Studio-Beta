from __future__ import annotations

import ctypes

import numpy as np

from core.skin_maker import fast

if fast.ON:
    fast._LIBRARY.fast_bc7.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int64, ctypes.c_int]
    fast._LIBRARY.fast_bc1.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int64, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    fast._LIBRARY.fast_bc7.restype = fast._LIBRARY.fast_bc1.restype = None


def bc7(blocks: np.ndarray, slow: bool) -> np.ndarray:
    blocks = np.ascontiguousarray(blocks)
    out = np.empty((len(blocks), 2), np.uint64)
    fast._LIBRARY.fast_bc7(fast.where(blocks), fast.where(out), len(blocks), slow)
    return out


def bc1(blocks: np.ndarray, slow: bool, holes: bool = False, three: bool = False) -> np.ndarray:
    blocks = np.ascontiguousarray(blocks)
    out = np.empty(len(blocks), np.uint64)
    fast._LIBRARY.fast_bc1(fast.where(blocks), fast.where(out), len(blocks), holes, three, slow)
    return out
