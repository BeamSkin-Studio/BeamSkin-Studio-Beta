from __future__ import annotations

import gc
import threading
from contextlib import contextmanager

_LINGER = 2.0

_LOCK = threading.Lock()
_depth = [0]
_was_on = [False]
_lingering = [None]


@contextmanager
def gc_paused(linger: bool = False):
    with _LOCK:
        if _lingering[0] is not None:
            _lingering[0].cancel()
            _lingering[0] = None
        elif _depth[0] == 0:
            _was_on[0] = gc.isenabled()
            gc.disable()
        _depth[0] += 1
    try:
        yield
    finally:
        with _LOCK:
            _depth[0] -= 1
            if _depth[0] == 0:
                if linger and _was_on[0]:
                    _lingering[0] = timer = threading.Timer(_LINGER, resume)
                    timer.daemon = True
                    timer.start()
                elif _was_on[0]:
                    gc.enable()


def resume() -> None:
    with _LOCK:
        if _lingering[0] is not None:
            _lingering[0].cancel()
            _lingering[0] = None
            gc.enable()
