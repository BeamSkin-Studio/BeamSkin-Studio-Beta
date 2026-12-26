from __future__ import annotations

import os
import time

RECENT = 60.0


def cache_folders() -> list[str]:
    from core.model_preview.disk_cache import cache_roots
    return cache_roots()


def _files(folder: str):
    for base, _dirs, names in os.walk(folder):
        for name in names:
            yield os.path.join(base, name)


def cache_size() -> tuple[int, int]:
    total = count = 0
    for folder in cache_folders():
        for path in _files(folder):
            try:
                total += os.stat(path).st_size
                count += 1
            except OSError:
                continue
    return total, count


def clear_cache(keep_seconds: float | None = RECENT) -> tuple[int, int]:
    freed = kept = 0
    recent = float("inf") if keep_seconds is None else time.time() - keep_seconds
    for folder in cache_folders():
        if not os.path.isdir(folder):
            continue
        for path in list(_files(folder)):
            try:
                st = os.stat(path)
            except OSError:
                continue
            if max(st.st_mtime, st.st_atime) >= recent:
                kept += st.st_size
                continue
            try:
                os.remove(path)
                freed += st.st_size
            except OSError:
                kept += st.st_size
        for base, _dirs, _names in sorted(os.walk(folder), key=lambda e: len(e[0]), reverse=True):
            if os.path.normcase(base) == os.path.normcase(folder):
                continue
            try:
                os.rmdir(base)
            except OSError:
                pass
    _forget_in_memory()
    return freed, kept


def clear_if_off(closing: bool = False) -> None:
    try:
        from core.model_preview import disk_cache
        if disk_cache.enabled():
            return
        freed, kept = clear_cache(None if closing else 0.0)
        print(f"[DEBUG] cache off: removed {format_size(freed)}, {format_size(kept)} in use")
    except Exception as e:
        print(f"[WARNING] cache off clean-up: {type(e).__name__}: {e}")


def _forget_in_memory() -> None:
    try:
        from core.model_preview import dae_search
        dae_search._disk = None
    except Exception:
        pass
    try:
        from core.model_preview import disk_cache
        disk_cache._USED.clear()
    except Exception:
        pass
    try:
        from core.model_preview import jbeam_reader
        with jbeam_reader._BUNDLE_LOCK:
            jbeam_reader._DIRTY.update(jbeam_reader._BUNDLES)
    except Exception:
        pass


def format_size(size: int) -> str:
    if size >= 1024 ** 3:
        return f"{size / 1024 ** 3:.1f} GB"
    return f"{max(0, round(size / 1024 ** 2))} MB"
