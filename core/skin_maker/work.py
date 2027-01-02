from __future__ import annotations

import ctypes
import os
import sys
import threading
import time
from collections import deque
from contextlib import contextmanager
from typing import Callable, Iterable, Optional

from core.skin_maker import fast

WORKERS = max(2, min(8, (os.cpu_count() or 4) - 2))
_PATIENCE = 1.5
_FEW = 3


class Interrupted(BaseException):
    pass


def _interrupt(thread: threading.Thread) -> None:
    if thread.is_alive() and thread.ident:
        ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(thread.ident), ctypes.py_object(Interrupted))


def set_interrupt(thread: int, error: type) -> None:
    ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(thread), ctypes.py_object(error))


_shares = [0, 0.0]


@contextmanager
def sharing():
    if not _shares[0]:
        _shares[1] = sys.getswitchinterval()
        sys.setswitchinterval(0.0005)
    _shares[0] += 1
    try:
        yield
    finally:
        _shares[0] -= 1
        if not _shares[0]:
            sys.setswitchinterval(_shares[1])


def run_all(fn: Callable, items: Iterable, progress: Callable = lambda done: None,
            cancelled: Callable = lambda: False, few: bool = False) -> Optional[list]:
    items = list(items)
    results, failed = [None] * len(items), []
    lock, finished, stop, at = threading.Lock(), threading.Semaphore(0), threading.Event(), [0]

    def work():
        try:
            fast.use_memory()
            while not stop.is_set():
                with lock:
                    i, at[0] = at[0], at[0] + 1
                if i >= len(items):
                    return
                results[i] = fn(items[i])
                finished.release()
        except Interrupted:
            pass
        except BaseException as e:
            failed.append(e)
            stop.set()
            finished.release()
    threads = [threading.Thread(target=work, name="skin-maker", daemon=True) for _ in range(min(_FEW if few else WORKERS, len(items)))]
    for thread in threads:
        thread.start()
    done = 0
    try:
        while done < len(items):
            if finished.acquire(timeout=0.05):
                done += 1
                if not done % 16:
                    progress(done / len(items))
            if failed:
                raise failed[0]
            if cancelled():
                stop.set()
                until = time.monotonic() + _PATIENCE
                for thread in threads:
                    thread.join(max(0.0, until - time.monotonic()))
                    _interrupt(thread)
                return None
    finally:
        stop.set()
    return results


def limited(fn: Callable, seconds: float):
    out: dict = {}

    def work():
        try:
            out["made"] = fn()
        except BaseException as e:
            out["error"] = e
    thread = threading.Thread(target=work, name="skin-maker-limited", daemon=True)
    thread.start()
    thread.join(seconds)
    if thread.is_alive():
        _interrupt(thread)
        raise TimeoutError
    if "error" in out:
        raise out["error"]
    return out["made"]


class Crew:

    def __init__(self, count: int = WORKERS):
        self._count, self._line = count, deque()
        self._news = threading.Condition()
        self._threads: set = set()
        self._doing: dict = {}

    def submit(self, owner, job: Callable) -> None:
        with self._news:
            self._line.append((owner, job))
            self._hire()
            self._news.notify()

    def _next(self) -> Optional[tuple]:
        for i, (owner, job) in enumerate(self._line):
            if not getattr(owner, "few", False) or sum(1 for whose in self._doing.values() if whose is owner) < _FEW:
                del self._line[i]
                return owner, job
        return None

    def _hire(self) -> None:
        while len(self._threads) - len(self._doing) < len(self._line) and len(self._threads) < self._count:
            thread = threading.Thread(target=self._work, name="skin-maker-crew", daemon=True)
            self._threads.add(thread)
            thread.start()

    def _work(self) -> None:
        me = threading.current_thread()
        fast.use_memory()
        try:
            while True:
                with self._news:
                    if me not in self._threads:
                        return
                    found = self._next()
                    while found is None:
                        if not self._news.wait(20):
                            return
                        found = self._next()
                    owner, job = found
                    self._doing[me] = owner
                try:
                    job()
                except Exception as e:
                    print(f"[WARNING] skin_maker: {type(e).__name__}: {e}")
                finally:
                    with self._news:
                        self._doing.pop(me, None)
                        if self._line:
                            self._news.notify()
        except Interrupted:
            pass
        finally:
            with self._news:
                self._threads.discard(me)
                self._doing.pop(me, None)

    def drop(self, owner) -> None:
        with self._news:
            self._line = deque(entry for entry in self._line if entry[0] is not owner)
            late = [thread for thread, whose in self._doing.items() if whose is owner]
        if late:
            timer = threading.Timer(_PATIENCE, self._stop, (late, owner))
            timer.daemon = True
            timer.start()

    def _stop(self, threads: list, owner) -> None:
        with self._news:
            stuck = [t for t in threads if self._doing.get(t) is owner]
            for thread in stuck:
                self._threads.discard(thread)
                self._doing.pop(thread, None)
            self._hire()
        for thread in stuck:
            _interrupt(thread)


CREW = Crew()
