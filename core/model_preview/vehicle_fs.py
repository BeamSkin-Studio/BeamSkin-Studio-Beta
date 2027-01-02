from __future__ import annotations

import bisect
import functools
import hashlib
import os
import re
import struct
import sys
import tempfile
import threading
import time
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from typing import Iterable, Optional

_MTIME_TTL = 2.0


def for_a_moment(ask):
    answers: dict = {}

    @functools.wraps(ask)
    def asked(*args):
        now = time.monotonic()
        hit = answers.get(args)
        if hit is None or now - hit[0] >= _MTIME_TTL:
            if len(answers) >= 200:
                answers.clear()
            hit = answers[args] = (now, ask(*args))
        return hit[1]
    return asked


@for_a_moment
def _kind(root: str) -> str:
    if os.path.isdir(root):
        return "folder"
    if not os.path.exists(root):
        return None
    return "zip" if zipfile.is_zipfile(root) else ""


def _cache_used(dest: str) -> None:
    try:
        from core.model_preview import disk_cache
        disk_cache.note_used(dest)
    except Exception:
        pass


def _cache_written(size: int) -> None:
    try:
        from core.model_preview import disk_cache
        disk_cache.note_written(size)
    except Exception:
        pass


class _Member:
    __slots__ = ("filename", "flag_bits", "compress_type", "CRC", "compress_size", "file_size", "header_offset",
                 "_stamp")

    def __init__(self, filename, flag_bits, compress_type, crc, compress_size, file_size, header_offset, stamp):
        self.filename = filename
        self.flag_bits = flag_bits
        self.compress_type = compress_type
        self.CRC = crc
        self.compress_size = compress_size
        self.file_size = file_size
        self.header_offset = header_offset
        self._stamp = stamp

    @property
    def date_time(self) -> tuple:
        date, clock = self._stamp >> 16, self._stamp & 0xFFFF
        return ((date >> 9) + 1980, date >> 5 & 15, date & 31, clock >> 11, clock >> 5 & 63, (clock & 31) * 2)


_END = struct.Struct("<4s4H2LH")
_END64_AT = struct.Struct("<4sLQL")
_END64 = struct.Struct("<4sQ2H2L4Q")
_ENTRY = struct.Struct("<4s4B4H3L5H2L")
_BIG = 0xFFFFFFFF


def _directory(path: str) -> Optional[list]:
    with open(path, "rb") as f:
        end_at = f.seek(0, 2) - _END.size
        if end_at < 0:
            return None
        f.seek(end_at)
        magic, _disk, _start, _here, count, size, offset, comment = _END.unpack(f.read(_END.size))
        if magic != b"PK\5\6" or comment:
            return None
        if count == 0xFFFF or size == _BIG or offset == _BIG:
            end_at -= _END64_AT.size + _END64.size
            if end_at < 0:
                return None
            f.seek(end_at)
            end = f.read(_END64.size + _END64_AT.size)
            if end[:4] != b"PK\6\6" or end[_END64.size:_END64.size + 4] != b"PK\6\7":
                return None
            count, size, offset = _END64.unpack_from(end)[7:]
        if offset + size != end_at:
            return None
        f.seek(offset)
        data = f.read(size)
    out = []
    at = 0
    unpack = _ENTRY.unpack_from
    for _ in range(count):
        if at + _ENTRY.size > size:
            return None
        (magic, _made, _os, _needs, _reserved, flags, method, clock, date, crc, packed, full,
         name_len, extra_len, comment_len, _disk, _attr, _ext_attr, where) = unpack(data, at)
        if magic != b"PK\1\2":
            return None
        at += _ENTRY.size
        name = data[at:at + name_len].decode("utf-8" if flags & 0x800 else "cp437")
        at += name_len
        if extra_len:
            extra = data[at:at + extra_len]
            at += extra_len
            while len(extra) >= 4:
                kind, length = extra[0] | extra[1] << 8, extra[2] | extra[3] << 8
                if kind == 1:
                    big = extra[4:4 + length]
                    if full == _BIG:
                        full, big = int.from_bytes(big[:8], "little"), big[8:]
                    if packed == _BIG:
                        packed, big = int.from_bytes(big[:8], "little"), big[8:]
                    if where == _BIG:
                        where = int.from_bytes(big[:8], "little")
                elif kind == 0x7075 or length + 4 > len(extra):
                    return None
                extra = extra[4 + length:]
        if _BIG in (packed, full, where) or "\0" in name or "\\" in name:
            return None
        at += comment_len
        out.append(_Member(name, flags, method, crc, packed, full, where, date << 16 | clock))
    return out if at == size else None


_LISTINGS: dict[tuple, list] = {}
_LISTINGS_LOCK = threading.Lock()
_LISTINGS_MAX = 150_000


def zip_listing(root: str) -> list:
    st = os.stat(root)
    key = (os.path.normcase(os.path.abspath(root)), st.st_mtime_ns, st.st_size)
    with _LISTINGS_LOCK:
        hit = _LISTINGS.get(key)
    if hit is not None:
        return hit
    try:
        members = _directory(root)
    except (OSError, ValueError, struct.error):
        members = None
    if members is None:
        with zipfile.ZipFile(root) as z:
            members = z.infolist()
    out = []
    for info in members:
        name = info.filename
        if not name.endswith("/"):
            vpath = name.replace("\\", "/").lstrip("/")
            out.append((vpath.lower(), name, vpath, info))
    with _LISTINGS_LOCK:
        for old in [k for k in _LISTINGS if k[0] == key[0]]:
            del _LISTINGS[old]
        while _LISTINGS and sum(map(len, _LISTINGS.values())) + len(out) > _LISTINGS_MAX:
            del _LISTINGS[next(iter(_LISTINGS))]
        _LISTINGS[key] = out
    return out


_BY_NAME: dict[str, tuple] = {}


def _by_name(root: str) -> dict:
    listing = zip_listing(root)
    hit = _BY_NAME.get(root)
    if hit is None or hit[0] is not listing:
        hit = listing, {low: info for low, _name, _vpath, info in listing}
        with _LISTINGS_LOCK:
            while len(_BY_NAME) >= 8:
                del _BY_NAME[next(iter(_BY_NAME))]
            _BY_NAME[root] = hit
    return hit[1]


_MOUNTED: dict[tuple, tuple] = {}


def _mounted(root: str, ri: int, prefixes: tuple) -> tuple:
    listing = zip_listing(root)
    hit = _MOUNTED.get((root, ri, prefixes))
    if hit is None or hit[0] is not listing:
        entries, members = {}, {}
        for low, name, vpath, info in listing:
            if low.startswith(prefixes):
                entries[low] = (ri, name, vpath)
                members[(ri, name)] = info
        hit = listing, entries, members
        with _LISTINGS_LOCK:
            while len(_MOUNTED) >= 48:
                del _MOUNTED[next(iter(_MOUNTED))]
            _MOUNTED[root, ri, prefixes] = hit
    return hit[1:]


def read_members(root: str, members: list) -> dict:
    with open(root, "rb", buffering=0) as f:
        out = _read_members(f, members)
    missing = [info.filename for info in members if info.filename not in out]
    if missing:
        with zipfile.ZipFile(root) as z:
            for name in missing:
                try:
                    out[name] = z.read(name)
                except Exception as e:
                    print(f"[WARNING] model_preview.vehicle_fs: cannot read {name} in {root}: {type(e).__name__}: {e}")
    return out


_LOCAL_HEADER = struct.Struct("<4s22xHH")


def _seek_data(f, info, start: int = 0) -> bool:
    f.seek(info.header_offset)
    head = f.read(_LOCAL_HEADER.size)
    if len(head) != _LOCAL_HEADER.size:
        return False
    magic, name_len, extra_len = _LOCAL_HEADER.unpack(head)
    if magic != b"PK\x03\x04":
        return False
    f.seek(name_len + extra_len + start, 1)
    return True


def _read_member(f, info) -> Optional[bytes]:
    if info.flag_bits & 0x1 or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        return None
    if not _seek_data(f, info):
        return None
    data = f.read(info.compress_size)
    if len(data) != info.compress_size:
        return None
    if info.compress_type == zipfile.ZIP_DEFLATED:
        try:
            data = zlib.decompress(data, -15, max(1, info.file_size))
        except zlib.error:
            return None
    return data if _matches(info, data) else None


UNPACK_LOCK = threading.RLock()


def _write_whole(data, dest: str) -> None:
    tmp = f"{dest}.{os.getpid()}-{threading.get_ident()}.part"
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        try:
            os.replace(tmp, dest)
        except PermissionError:
            try:
                with open(dest, "rb") as f:
                    there = f.read()
            except OSError:
                there = None
            if there != data:
                raise
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def extract_member(zip_path: str, member: str, dest: str) -> None:
    data = None
    for _low, name, _vpath, info in zip_listing(zip_path):
        if name == member:
            with open(zip_path, "rb") as f:
                data = _read_member(f, info)
            break
    if data is None:
        with zipfile.ZipFile(zip_path) as z:
            data = z.read(member)
    _write_whole(data, dest)


class PackedFile:
    __slots__ = ("root", "name", "_info")

    def __init__(self, root: str, info):
        self.root, self.name, self._info = root, info.filename, info

    def __str__(self):
        return f"{self.root}/{self.name}"

    @property
    def size(self) -> int:
        return self._info.file_size

    @property
    def key(self) -> tuple:
        return f"{os.path.normcase(os.path.abspath(self.root))}|{self.name}", self._info.CRC, self.size

    def read(self) -> bytes:
        with open(self.root, "rb") as f:
            data = _read_member(f, self._info)
        if data is None:
            with zipfile.ZipFile(self.root) as z:
                data = z.read(self.name)
        return data

    def intact(self, data) -> bool:
        return _matches(self._info, data)

    def start(self, length: int) -> bytes:
        info = self._info
        if info.flag_bits & 0x1 or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            return b""
        with open(self.root, "rb") as f:
            data = f.read(min(length + 1024, info.compress_size)) if _seek_data(f, info) else b""
        if info.compress_type == zipfile.ZIP_DEFLATED:
            try:
                data = zlib.decompressobj(-15).decompress(data, length)
            except zlib.error:
                return b""
        return data[:length]

    def compiled(self) -> Optional["PackedFile"]:
        name = self.name.replace("\\", "/").lstrip("/").lower()
        if not name.endswith(".dae"):
            return None
        found = _by_name(self.root).get(name[:-4] + ".cdae")
        if found is None or found.date_time < self._info.date_time:
            return None
        return PackedFile(self.root, found)


def packed_file(zip_path: str, member: str) -> Optional[PackedFile]:
    try:
        found = [info for _low, name, _vpath, info in zip_listing(zip_path) if name == member]
    except (OSError, zipfile.BadZipFile):
        return None
    return PackedFile(zip_path, found[-1]) if found else None


def _matches(info, data) -> bool:
    if len(data) != info.file_size:
        return False
    if len(data) >= _LARGE:
        return _crc_in_parts(data) == info.CRC
    crc = 0
    step = 4096 if len(data) < 1 << 18 else _LARGE
    for i in range(0, len(data), step):
        crc = zlib.crc32(data[i:i + step], crc)
    return crc == info.CRC


_LARGE = 1 << 24
_CRC_THREADS = max(1, min(8, os.cpu_count() or 1))
_CRC_POOL: list = []


def _crc_times(a: int, b: int) -> int:
    out = 0
    while a:
        if a & 0x80000000:
            out ^= b
        a = a << 1 & 0xFFFFFFFF
        b = b >> 1 ^ (0xEDB88320 if b & 1 else 0)
    return out


@functools.lru_cache(maxsize=64)
def _crc_shift(size: int) -> int:
    out, power = 0x80000000, 0x00800000
    while size:
        if size & 1:
            out = _crc_times(out, power)
        power = _crc_times(power, power)
        size >>= 1
    return out


def _crc_in_parts(data) -> int:
    if not _CRC_POOL:
        _CRC_POOL.append(ThreadPoolExecutor(_CRC_THREADS, thread_name_prefix="preview-crc"))
    view = memoryview(data)
    step = -(-len(view) // _CRC_THREADS)
    parts = [view[i:i + step] for i in range(0, len(view), step)]
    crc = 0
    for part, own in zip(parts, _CRC_POOL[0].map(zlib.crc32, parts)):
        crc = _crc_times(crc, _crc_shift(len(part))) ^ own
    return crc


def _read_members(f, infos: list, check: bool = True) -> dict:
    out: dict = {}
    spans: list = []
    for info in sorted(infos, key=lambda i: i.header_offset):
        start, end = info.header_offset, info.header_offset + info.compress_size + 512
        if spans and start - spans[-1][1] < 65536 and end - spans[-1][0] < (16 << 20):
            spans[-1][1] = max(spans[-1][1], end)
            spans[-1][2].append(info)
        else:
            spans.append([start, end, [info]])
    for start, end, members in spans:
        f.seek(start)
        blob = f.read(end - start)
        for info in members:
            at = info.header_offset - start
            if (info.flag_bits & 0x1 or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                    or len(blob) < at + _LOCAL_HEADER.size):
                continue
            magic, name_len, extra_len = _LOCAL_HEADER.unpack_from(blob, at)
            at += _LOCAL_HEADER.size + name_len + extra_len
            data = blob[at:at + info.compress_size]
            if magic != b"PK\x03\x04" or len(data) != info.compress_size:
                continue
            if info.compress_type == zipfile.ZIP_DEFLATED:
                try:
                    data = zlib.decompress(data, -15, max(1, info.file_size))
                except zlib.error:
                    continue
            if not check or _matches(info, data):
                out[info.filename] = data
    return out


_EXTRACT_LOCKS = [threading.Lock() for _ in range(32)]


class VehicleFS:
    def __init__(self, roots: Iterable[str], prefixes: Iterable[str] = ("vehicles/",)):
        self._roots = [r for r in roots if r and _kind(r) is not None]
        self._prefixes = tuple(p.lower() for p in prefixes)
        self._entries: Optional[dict[str, tuple]] = None
        self._sorted: tuple = (None, [])
        self._found: tuple = (None, {})
        self._members: dict[tuple, _Member] = {}
        self._ahead: dict[tuple, bytes] = {}
        self._files: dict[int, list] = {}
        self._zips: dict[int, zipfile.ZipFile] = {}
        self._lock = threading.RLock()
        self._isdir: dict[int, bool] = {}
        self._mtimes: dict[int, tuple] = {}
        self._lenders: dict[str, int] = {}
        self._borrowed: dict[str, tuple] = {}
        self._nowhere: set[str] = set()

    def _wanted(self, vpath: str) -> bool:
        return vpath.lower().startswith(self._prefixes)

    def _build(self) -> dict:
        entries: dict[str, tuple] = {}
        members: dict[tuple, _Member] = {}
        for ri, root in enumerate(self._roots):
            if ri in self._lenders.values():
                continue
            try:
                kind = _kind(root)
                if kind == "folder":
                    for base, dirs, names in os.walk(root):
                        if os.path.normcase(base) == os.path.normcase(root):
                            dirs[:] = [name for name in dirs if name.casefold() == "vehicles"]
                        for name in names:
                            full = os.path.join(base, name)
                            vpath = os.path.relpath(full, root).replace("\\", "/")
                            if self._wanted(vpath):
                                entries[vpath.lower()] = (ri, full, vpath)
                elif kind == "zip":
                    its_entries, its_members = _mounted(root, ri, self._prefixes)
                    entries.update(its_entries)
                    members.update(its_members)
            except (OSError, zipfile.BadZipFile) as e:
                print(f"[WARNING] model_preview.vehicle_fs: cannot read {root}: {type(e).__name__}: {e}")
        self._members.update(members)
        self._sorted = (entries, sorted(entries))
        for low, entry in self._borrowed.items():
            entries.setdefault(low, entry)
        return entries

    def _all(self) -> dict:
        if self._entries is None:
            with self._lock:
                if self._entries is None:
                    self._entries = self._build()
        return self._entries

    def add_root(self, root: str) -> bool:
        if not root or not os.path.exists(root) or root in self.roots:
            return False
        with self._lock:
            self._roots.append(root)
            self._entries = None
            self._nowhere.clear()
        return True

    @property
    def roots(self) -> list[str]:
        lenders = set(self._lenders.values())
        return [root for ri, root in enumerate(self._roots) if ri not in lenders]

    def files(self, prefix: str, ext: str = "", recursive: bool = True) -> list[str]:
        pl, el = prefix.lower(), ext.lower()
        entries = self._all()
        owner, found = self._found
        if owner is not entries:
            self._found = entries, (found := {})
        hit = found.get((pl, el, recursive))
        if hit is not None:
            return list(hit)
        owner, keys = self._sorted
        if owner is not entries:
            keys = sorted(entries)
        start = bisect.bisect_left(keys, pl)
        end = bisect.bisect_left(keys, pl[:-1] + chr(ord(pl[-1]) + 1), start) if pl else len(keys)
        lows = [low for low in keys[start:end] if low.endswith(el)]
        if not recursive:
            lows = [low for low in lows if low.find("/", len(pl)) < 0]
        out = [entries[low][2] for low in lows]
        found[(pl, el, recursive)] = tuple(out)
        return out

    def exists(self, vpath: str) -> bool:
        return vpath.lower() in self._all()

    def borrow(self, vpath: str) -> bool:
        low = vpath.lower()
        if low in self._all():
            return True
        folders = low.split("/", 2)
        if len(folders) < 3 or folders[0] != "vehicles" or low in self._nowhere:
            return False
        game = next((os.path.dirname(root) for root in self._roots
                     if os.path.basename(root).lower() == "common.zip"), "")
        root = os.path.join(game, folders[1] + ".zip")
        info = None
        if game and folders[1] != "common" and os.path.isfile(root):
            try:
                info = _by_name(root).get(low)
            except (OSError, zipfile.BadZipFile) as e:
                print(f"[WARNING] model_preview.vehicle_fs: cannot read {root}: {type(e).__name__}: {e}")
        if info is None:
            self._nowhere.add(low)
            return False
        with self._lock:
            ri = self._lenders.get(root)
            if ri is None:
                self._lenders[root] = ri = len(self._roots)
                self._roots.append(root)
            entry = ri, info.filename, info.filename.replace("\\", "/").lstrip("/")
            self._members[ri, info.filename] = info
            self._borrowed[low] = entry
            self._all().setdefault(low, entry)
        return True

    def _is_folder(self, ri: int) -> bool:
        is_dir = self._isdir.get(ri)
        if is_dir is None:
            is_dir = self._isdir[ri] = _kind(self._roots[ri]) == "folder"
        return is_dir

    def _zip_mtime(self, ri: int) -> int:
        now = time.monotonic()
        hit = self._mtimes.get(ri)
        if hit is not None and now - hit[0] < _MTIME_TTL:
            return hit[1]
        try:
            mtime = os.stat(self._roots[ri]).st_mtime_ns
        except OSError:
            mtime = 0
        self._mtimes[ri] = (now, mtime)
        return mtime

    def stamp(self, vpath: str) -> tuple:
        ri, real, vp = self._all()[vpath.lower()]
        root = self._roots[ri]
        if self._is_folder(ri):
            try:
                mtime = os.stat(real).st_mtime_ns
            except OSError:
                mtime = 0
        else:
            mtime = self._zip_mtime(ri)
        return (root, mtime, vp.lower())

    def stamps(self, vpaths) -> list:
        entries = self._all()
        zips: dict = {}
        out = []
        for vpath in vpaths:
            low = vpath.lower()
            ri = entries[low][0]
            if ri not in zips:
                zips[ri] = None if self._is_folder(ri) else (self._roots[ri], self._zip_mtime(ri))
            root = zips[ri]
            out.append(self.stamp(vpath) if root is None else (*root, low))
        return out

    def version(self, vpath: str) -> list:
        ri, real, _vp = self._all()[vpath.lower()]
        try:
            if self._is_folder(ri):
                st = os.stat(real)
                return [st.st_size, st.st_mtime_ns]
            info = self._members[(ri, real)]
            return [info.file_size, info.CRC]
        except (OSError, KeyError):
            return []

    def _zip(self, ri: int) -> zipfile.ZipFile:
        with self._lock:
            z = self._zips.get(ri)
            if z is None:
                z = zipfile.ZipFile(self._roots[ri])
                self._zips[ri] = z
            return z

    def read(self, vpath: str) -> bytes:
        ri, real, _vp = self._all()[vpath.lower()]
        if self._is_folder(ri):
            with open(real, "rb") as f:
                return f.read()
        if self._ahead:
            data = self._ahead.pop((ri, real), None)
            if data is not None:
                return data
        info = self._members.get((ri, real))
        if info is not None:
            data = self._through(ri, lambda f: _read_member(f, info))
            if data is not None:
                return data
        with self._lock:
            return self._zip(ri).read(real)

    def read_ahead(self, vpaths) -> None:
        by_root: dict[int, list] = {}
        entries = self._all()
        for vpath in vpaths:
            entry = entries.get(vpath.lower())
            info = self._members.get(entry[:2]) if entry is not None else None
            if info is not None:
                by_root.setdefault(entry[0], []).append(info)
        for ri, infos in by_root.items():
            if len(infos) < 4:
                continue
            try:
                with open(self._roots[ri], "rb", buffering=0) as f:
                    for name, data in _read_members(f, infos).items():
                        self._ahead[(ri, name)] = data
            except (OSError, ValueError):
                continue

    def read_many(self, vpaths) -> list:
        out: list = [None] * len(vpaths)
        entries = self._all()
        by_root: dict[int, list] = {}
        for i, vpath in enumerate(vpaths):
            entry = entries[vpath.lower()]
            info = self._members.get(entry[:2])
            if info is not None:
                by_root.setdefault(entry[0], []).append((i, info))
        for ri, wanted in by_root.items():
            try:
                with open(self._roots[ri], "rb", buffering=0) as f:
                    found = _read_members(f, [info for _i, info in wanted], check=False)
            except (OSError, ValueError):
                continue
            for i, info in wanted:
                out[i] = found.get(info.filename)
        for i, vpath in enumerate(vpaths):
            if out[i] is None:
                try:
                    out[i] = self.read(vpath)
                except Exception:
                    pass
        return out

    def intact(self, vpath: str, data) -> bool:
        info = self._members.get(self._all()[vpath.lower()][:2])
        return info is None or _matches(info, data)

    def forget_ahead(self, vpaths) -> None:
        entries = self._all()
        for vpath in vpaths:
            entry = entries.get(vpath.lower())
            if entry is not None:
                self._ahead.pop(entry[:2], None)

    def size_in_parts(self, vpath: str) -> Optional[int]:
        ri, real, _vp = self._all()[vpath.lower()]
        if self._is_folder(ri):
            return os.path.getsize(real)
        info = self._members.get((ri, real))
        if info is None or info.compress_type != zipfile.ZIP_STORED or info.flag_bits & 0x1:
            return None
        return info.file_size

    def read_part(self, vpath: str, start: int, length: int) -> bytes:
        ri, real, _vp = self._all()[vpath.lower()]
        if self._is_folder(ri):
            with open(real, "rb") as f:
                f.seek(start)
                return f.read(length)
        info = self._members[(ri, real)]
        length = max(0, min(length, info.file_size - start))
        data = self._through(ri, lambda f: f.read(length) if _seek_data(f, info, start) else None)
        if data is None:
            raise OSError(f"cannot read {vpath}")
        return data

    def _through(self, ri: int, read) -> Optional[bytes]:
        with self._lock:
            idle = self._files.setdefault(ri, [])
            f = idle.pop() if idle else None
        try:
            if f is None:
                f = open(self._roots[ri], "rb")
            data = read(f)
        except (OSError, ValueError):
            if f is not None:
                f.close()
            return None
        with self._lock:
            if len(idle) < 8:
                idle.append(f)
                f = None
        if f is not None:
            f.close()
        return data

    def origin(self, vpath: str) -> tuple:
        ri, real, _vp = self._all()[vpath.lower()]
        if self._is_folder(ri):
            return "", ""
        return os.path.normcase(os.path.abspath(self._roots[ri])), real

    def place(self, vpath: str, cache_dir: str = "") -> str:
        ri, real, vp = self._all()[vpath.lower()]
        if self._is_folder(ri):
            return real
        cache_dir = cache_dir or os.path.join(tempfile.gettempdir(), "BeamSkinStudio_preview")
        tag = hashlib.sha1(f"{self._roots[ri]}|{vp}".encode("utf-8", "replace")).hexdigest()[:16]
        return os.path.join(cache_dir, tag, os.path.basename(vp))

    def extract(self, vpath: str, cache_dir: str = "") -> str:
        ri = self._all()[vpath.lower()][0]
        dest = self.place(vpath, cache_dir)
        if self._is_folder(ri):
            return dest
        folder = os.path.dirname(dest)
        tag = os.path.basename(folder)
        with _EXTRACT_LOCKS[int(tag[:4], 16) % len(_EXTRACT_LOCKS)]:
            try:
                zip_mtime = self._zip_mtime(ri)
                fresh = zip_mtime > 0 and os.stat(dest).st_mtime_ns >= zip_mtime
            except OSError:
                fresh = False
            if not fresh:
                data = self.read(vpath)
                try:
                    os.makedirs(folder, exist_ok=True)
                    _write_whole(data, dest)
                except OSError as e:
                    print(f"[WARNING] model_preview.vehicle_fs: cannot unpack {vpath}: {type(e).__name__}: {e}")
                    raise
        if fresh:
            _cache_used(dest)
        else:
            _cache_written(len(data))
        return dest

    def shape_file(self, vpath: str):
        ri, real, _vp = self._all()[vpath.lower()]
        info = self._members.get((ri, real))
        return self.extract(vpath) if info is None else PackedFile(self._roots[ri], info)

    def close(self):
        with self._lock:
            for z in self._zips.values():
                try:
                    z.close()
                except Exception:
                    pass
            self._zips.clear()
            for idle in self._files.values():
                for f in idle:
                    f.close()
            self._files.clear()


def chosen_install() -> str:
    try:
        from core.settings import app_settings
        return app_settings.get("beamng_install") or ""
    except ImportError:
        return ""


def find_beamng_content() -> str:
    return _find_content(chosen_install(), os.environ.get("BEAMNG_CONTENT", "").strip())


@for_a_moment
def _find_content(chosen: str, env: str) -> str:
    guess = _guess_content(env)
    content = os.path.normpath(os.path.join(chosen, "content")) if chosen else ""
    if not content or not holds_vehicles(content):
        return guess
    try:
        if guess and os.path.samefile(content, guess):
            return guess
    except OSError:
        pass
    return content


def holds_vehicles(content: str) -> bool:
    try:
        with os.scandir(os.path.join(content, "vehicles")) as files:
            return any(file.name.lower().endswith(".zip") for file in files)
    except OSError:
        return False


def _guess_content(env: str) -> str:
    if env and os.path.isdir(env):
        return env
    steam_roots = [
        r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam",
        os.path.expanduser("~/.steam/steam"), os.path.expanduser("~/.local/share/Steam"),
    ]
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            steam_roots.insert(0, winreg.QueryValueEx(k, "SteamPath")[0])
    except Exception:
        pass
    libraries = []
    if sys.platform.startswith("linux"):
        try:
            from utils.config_helper import linux_steam_libraries
            libraries += linux_steam_libraries()
        except ImportError:
            pass
    for steam in steam_roots:
        vdf = os.path.join(steam, "steamapps", "libraryfolders.vdf")
        try:
            with open(vdf, "r", encoding="utf-8", errors="replace") as f:
                libraries += [m.replace("\\\\", "\\") for m in re.findall(r'"path"\s+"([^"]+)"', f.read())]
        except OSError:
            pass
        libraries.append(steam)
    for lib in libraries:
        content = os.path.join(lib, "steamapps", "common", "BeamNG.drive", "content")
        if os.path.isdir(content):
            return content
    return ""
