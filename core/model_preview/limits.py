from __future__ import annotations

import sys
from typing import Optional

MB = 1024 * 1024
GB = 1024 * MB

AUTO_PARSE_BYTES = 768 * MB
_physical = [None]


def physical_memory() -> int:
    if _physical[0] is not None:
        return _physical[0]
    total = 0
    try:
        if sys.platform == "win32":
            import ctypes

            class _Status(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

            status = _Status()
            status.dwLength = ctypes.sizeof(_Status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                total = int(status.ullTotalPhys)
        else:
            import os
            total = int(os.sysconf("SC_PHYS_PAGES")) * int(os.sysconf("SC_PAGE_SIZE"))
    except Exception:
        total = 0
    _physical[0] = total
    return total


def auto_chain_bytes() -> int:
    return min(2048, max(512, physical_memory() // 8 // MB)) * MB


def _setting(name: str, default: int) -> int:
    try:
        from core import settings
        return int(getattr(settings, name)())
    except Exception:
        return default


def ram_limit_mb() -> int:
    return _setting("get_preview_ram_limit_mb", 0)


def chain_bytes() -> int:
    mb = ram_limit_mb()
    return auto_chain_bytes() if mb <= 0 else mb * MB * 5 // 8


def parse_bytes() -> int:
    mb = ram_limit_mb()
    return AUTO_PARSE_BYTES if mb <= 0 else mb * MB * 3 // 8


def auto_ram_bytes() -> int:
    return auto_chain_bytes() + AUTO_PARSE_BYTES


def vram_bytes() -> Optional[int]:
    mb = _setting("get_preview_vram_limit_mb", 0)
    return None if mb <= 0 else mb * MB


def disk_bytes() -> Optional[int]:
    gb = _setting("get_cache_disk_limit_gb", 10)
    if gb < 0:
        return 0
    return None if gb == 0 else gb * GB


def cache_enabled() -> bool:
    return _setting("get_cache_disk_limit_gb", 10) >= 0
