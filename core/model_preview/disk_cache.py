from __future__ import annotations

import hashlib
import os
import tempfile
import threading

from utils.packed import one_file

PREVIEW_DIR = os.path.join(tempfile.gettempdir(), "BeamSkinStudio_preview")
CACHE_DIR = os.path.join(PREVIEW_DIR, "_parsed")
KEEP_RECENT = 3600.0

_LOCK = threading.Lock()
_SIGNATURES: dict = {}
_USED: dict = {}


def cache_roots() -> list[str]:
    tmp = tempfile.gettempdir()
    return [
        PREVIEW_DIR,
        os.path.join(tmp, "BeamSkinStudio", "uv_exporter_cache"),
        os.path.join(tmp, "bss_uv_cache"),
        os.path.join(tmp, "beamskin_preview_game"),
    ]
_TRIM_EVERY = 64 * 1024 ** 2
_written = [0]


def code_signature(*modules) -> str:
    names = tuple(getattr(m, "__name__", str(m)) for m in modules)
    sig = _SIGNATURES.get(names)
    if sig is not None:
        return sig
    parts: list = []
    program = one_file()
    if program:
        try:
            st = os.stat(program)
            parts.append(("exe", os.path.normcase(program), st.st_size, st.st_mtime_ns))
        except OSError:
            parts.append(("exe", program))
    for m in modules:
        path = getattr(m, "__file__", None)
        try:
            st = os.stat(path) if path else None
        except OSError:
            st = None
        parts.append((getattr(m, "__name__", ""), st.st_size if st else None,
                      st.st_mtime_ns if st else None))
    sig = hashlib.sha1(repr(parts).encode("utf-8", "replace")).hexdigest()[:16]
    _SIGNATURES[names] = sig
    return sig


def enabled() -> bool:
    try:
        from core.model_preview import limits
        return limits.cache_enabled()
    except Exception:
        return True


def key_for(*parts) -> str:
    return hashlib.sha1(repr(parts).encode("utf-8", "replace")).hexdigest()


def path_for(kind: str, key: str, ext: str) -> str:
    return os.path.join(CACHE_DIR, kind, f"{key}{ext}")


def touch(path: str) -> None:
    try:
        os.utime(path, None)
    except OSError:
        pass


def write_atomic(path: str, write) -> bool:
    if not enabled():
        return False
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "wb") as f:
            write(f)
        os.replace(tmp, path)
    except Exception as e:
        print(f"[DEBUG] disk_cache: could not write {os.path.basename(path)}: {type(e).__name__}: {e}")
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False
    try:
        size = os.path.getsize(path)
    except OSError:
        size = 0
    note_written(size)
    return True


def note_used(path: str) -> None:
    import time
    now = time.time()
    if now - _USED.get(path, 0.0) < 600.0:
        return
    _USED[path] = now
    try:
        os.utime(path, ns=(time.time_ns(), os.stat(path).st_mtime_ns))
    except OSError:
        pass


def remove(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def note_written(size: int) -> None:
    with _LOCK:
        _written[0] += max(0, int(size))
        due = _written[0] >= _TRIM_EVERY
        if due:
            _written[0] = 0
    if due:
        later("trim", trim_in_background, 8.0)


_LATER: dict = {}
_LATER_WAKE = threading.Condition()
_later_thread = [None]


def later(key, fn, delay: float = 4.0) -> None:
    import time
    with _LATER_WAKE:
        _LATER.pop(key, None)
        _LATER[key] = (time.monotonic() + delay, fn)
        if _later_thread[0] is None:
            _later_thread[0] = threading.Thread(target=_run_later, name="preview-cache-write", daemon=True)
            _later_thread[0].start()
        _LATER_WAKE.notify()


def _run_later() -> None:
    import time
    while True:
        with _LATER_WAKE:
            while True:
                now = time.monotonic()
                key = min(_LATER, key=lambda k: _LATER[k][0], default=None)
                if key is not None and _LATER[key][0] <= now:
                    fn = _LATER.pop(key)[1]
                    break
                _LATER_WAKE.wait(None if key is None else _LATER[key][0] - now)
        try:
            fn()
        except Exception as e:
            print(f"[DEBUG] disk_cache: not stored: {type(e).__name__}: {e}")
        fn = None


_TRIM_LOCK = threading.Lock()


def trim_in_background() -> None:
    threading.Thread(target=trim, name="preview-cache-trim", daemon=True).start()


def trim(limit=None) -> None:
    if limit is None:
        from core.model_preview import limits
        limit = limits.disk_bytes()
        if limit is None:
            return
    if not _TRIM_LOCK.acquire(blocking=False):
        return
    try:
        _trim(limit)
    finally:
        _TRIM_LOCK.release()


def _trim(limit: int) -> None:
    import time
    entries = []
    roots = cache_roots()
    for root in roots:
        try:
            for base, _dirs, names in os.walk(root):
                for name in names:
                    full = os.path.join(base, name)
                    try:
                        st = os.stat(full)
                    except OSError:
                        continue
                    entries.append((max(st.st_mtime, st.st_atime), st.st_size, full))
        except OSError:
            continue
    total = sum(size for _, size, _ in entries)
    if total <= limit:
        return
    recent = time.time() - KEEP_RECENT
    folders = set()
    for mtime, size, full in sorted(entries):
        if mtime >= recent:
            break
        try:
            os.remove(full)
        except OSError:
            continue
        total -= size
        folders.add(os.path.dirname(full))
        if total <= limit:
            break
    keep = {os.path.normcase(folder) for folder in roots + [CACHE_DIR]}
    for folder in sorted(folders, key=len, reverse=True):
        if os.path.normcase(folder) in keep:
            continue
        try:
            os.rmdir(folder)
        except OSError:
            pass
