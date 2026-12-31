from __future__ import annotations

import os
import shutil
import stat
import threading
import time
import uuid
import zipfile
import zlib
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager

_BLOCK = 1 << 20
_BEFORE = 32768
_LEVEL = 6
_NO_GAIN = 0.985
_MARK = b"BeamSkin Studio stand-in "


class _Source:

    def __init__(self, path: str, head: bytes = b"", skip: int = 0):
        self.path, self.head, self.skip = path, head, skip
        info = os.stat(path)
        self.size = len(head) + max(0, info.st_size - skip)
        self.time = time.time() if head else info.st_mtime
        self.key = os.path.normcase(os.path.abspath(path)), head, skip


class Links:

    def __init__(self):
        self.sources: dict = {}
        self.made: dict = {}
        self.replaces = ""
        self._folder = ""

    def folder(self) -> str:
        if not self._folder:
            import tempfile
            self._folder = tempfile.mkdtemp(prefix="BeamSkinStudio_")
        return self._folder

    def find(self, path: str) -> _Source | None:
        if os.path.getsize(path) != len(_MARK) + 32:
            return None
        with open(path, "rb") as f:
            return self.sources.get(f.read())

    def close(self) -> None:
        if self._folder:
            shutil.rmtree(self._folder, ignore_errors=True)


_open = threading.local()


@contextmanager
def links():
    if current() is not None:
        raise RuntimeError("links() is open already")
    found = _open.links = Links()
    try:
        yield found
    finally:
        _open.links = None
        found.close()


def current() -> Links | None:
    return getattr(_open, "links", None)


def place(src: str, dst: str, head: bytes = b"", skip: int = 0) -> None:
    source, into = _Source(src, head, skip), current()
    if into is None:
        _copy(source, dst)
        return
    with open(src, "rb"):
        pass
    mark = _MARK + uuid.uuid4().hex.encode()
    into.sources[mark] = source
    with open(dst, "wb") as f:
        f.write(mark)


def _copy(source: _Source, dst: str, written=lambda count: None) -> None:
    if not source.head and not source.skip:
        shutil.copy2(source.path, dst)
        written(source.size)
        return
    with open(source.path, "rb", buffering=0) as f, open(dst, "wb", buffering=0) as out:
        out.write(source.head)
        written(len(source.head))
        f.seek(source.skip)
        part = memoryview(bytearray(4 << 20))
        while count := f.readinto(part):
            done = 0
            while done < count:
                done += out.write(part[done:count])
            written(count)


def _times(matrix: list, vector: int) -> int:
    found = 0
    for row in matrix:
        if not vector:
            break
        if vector & 1:
            found ^= row
        vector >>= 1
    return found


def _powers() -> list:
    matrix = [0xEDB88320, *(1 << n for n in range(31))]
    for _ in range(3):
        matrix = [_times(matrix, row) for row in matrix]
    found = [matrix]
    for _ in range(31):
        found.append([_times(found[-1], row) for row in found[-1]])
    return found


_POWERS: list = []


def joined_crc(first: int, second: int, length: int) -> int:
    if not _POWERS:
        _POWERS.extend(_powers())
    number = 0
    while length:
        if length & 1:
            first = _times(_POWERS[number], first)
        length >>= 1
        number += 1
    return first ^ second


def _squeeze(data: bytes, before: bytes, last: bool) -> tuple:
    pack = (zlib.compressobj(_LEVEL, zlib.DEFLATED, -15, zlib.DEF_MEM_LEVEL, zlib.Z_DEFAULT_STRATEGY, before) if before
            else zlib.compressobj(_LEVEL, zlib.DEFLATED, -15))
    return pack.compress(data) + pack.flush(zlib.Z_FINISH if last else zlib.Z_SYNC_FLUSH), zlib.crc32(data), len(data)


def _checked(data: bytes) -> tuple:
    return data, zlib.crc32(data), len(data)


def _gains(source: _Source) -> bool:
    if source.size <= _BLOCK:
        return True
    before = after = 0
    with open(source.path, "rb", buffering=0) as f:
        for number in range(5):
            f.seek(source.skip + (source.size - 65536) * number // 5)
            piece = f.read(65536)
            before += len(piece)
            after += len(zlib.compress(piece, 1))
    return after < before * _NO_GAIN


class _Entry:
    def __init__(self, name: str, path: str, source: _Source | None):
        self.info = zipfile.ZipInfo.from_file(path, name, strict_timestamps=False)
        self.source = source or _Source(path)
        if source is not None:
            self.info.date_time = max((1980, 1, 1, 0, 0, 0), time.localtime(source.time)[:6])
        self.linked = source is not None
        self.crc = self.length = self.packed = 0
        self.whole = True
        self.twin: _Entry | None = None


class _Writer:

    def __init__(self, archive: zipfile.ZipFile, progress):
        self.archive, self.file, self.progress = archive, archive.fp, progress

    def begin(self, entry: _Entry) -> None:
        info = entry.info
        info.file_size, info.compress_size, info.CRC = entry.source.size, 0, 0
        info.header_offset = self.file.tell()
        entry.large = entry.source.size * 1.05 > zipfile.ZIP64_LIMIT
        self.file.write(info.FileHeader(entry.large))
        entry.start = self.file.tell()

    def add(self, entry: _Entry, part: tuple, plain: bytes | None) -> None:
        data, crc, length = part
        if entry.whole and entry.info.compress_type == zipfile.ZIP_DEFLATED and plain is not None and len(data) >= length * _NO_GAIN:
            data, entry.info.compress_type = plain, zipfile.ZIP_STORED
        self.file.write(data)
        entry.crc = joined_crc(entry.crc, crc, length) if entry.length else crc
        entry.length += length
        entry.packed += len(data)
        self.progress(length)

    def copy(self, entry: _Entry) -> None:
        twin = entry.twin
        entry.info.compress_type, entry.crc, entry.length = twin.info.compress_type, twin.crc, twin.length
        at, left, end = twin.start, twin.packed, self.file.tell()
        while left:
            self.file.seek(at)
            data = self.file.read(min(left, 8 << 20))
            if not data:
                raise OSError("the .zip file ends too early")
            self.file.seek(end)
            self.file.write(data)
            at, left, end = at + len(data), left - len(data), end + len(data)
        entry.packed = twin.packed
        self.progress(entry.length)

    def finish(self, entry: _Entry) -> None:
        info, end = entry.info, self.file.tell()
        info.CRC, info.file_size, info.compress_size = entry.crc, entry.length, entry.packed
        if not entry.large and max(entry.length, entry.packed) > zipfile.ZIP64_LIMIT:
            raise RuntimeError(f"{info.filename} grew while it was read")
        self.file.seek(info.header_offset)
        self.file.write(info.FileHeader(entry.large))
        self.file.seek(end)
        self.archive.start_dir = end
        self.archive.filelist.append(info)
        self.archive.NameToInfo[info.filename] = info
        self.archive._didModify = True


def _blocks(source: _Source):
    with open(source.path, "rb", buffering=0) as f:
        f.seek(source.skip)
        block, before = source.head + f.read(_BLOCK - len(source.head)), b""
        while True:
            while len(block) < _BLOCK and (more := f.read(_BLOCK - len(block))):
                block += more
            after = f.read(_BLOCK) if len(block) == _BLOCK else b""
            yield block, before, not after
            if not after:
                return
            before, block = block[-_BEFORE:], after


def _pack_fast(entries: list, path: str, progress) -> None:
    threads = max(1, min(16, (os.cpu_count() or 2) - 1))
    first: dict = {}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive, ThreadPoolExecutor(threads, "pack") as pool:
        writer, waiting = _Writer(archive, progress), deque()

        def write_one():
            what, entry, plain = waiting.popleft()
            if isinstance(what, Future):
                writer.add(entry, what.result(), plain)
            else:
                what(entry)
        try:
            for entry in entries:
                waiting.append((writer.begin, entry, None))
                entry.twin = first.setdefault(entry.source.key, entry) if entry.linked else entry
                if entry.twin is not entry:
                    waiting.append((writer.copy, entry, None))
                else:
                    gains = _gains(entry.source)
                    entry.info.compress_type = zipfile.ZIP_DEFLATED if gains else zipfile.ZIP_STORED
                    for block, before, last in _blocks(entry.source):
                        entry.whole = last and not before
                        waiting.append((pool.submit(_squeeze, block, before, last) if gains else pool.submit(_checked, block),
                                        entry, block if entry.whole else None))
                        while len(waiting) > threads * 3:
                            write_one()
                waiting.append((writer.finish, entry, None))
            while waiting:
                write_one()
        except BaseException:
            for what, _entry, _plain in waiting:
                if isinstance(what, Future):
                    what.cancel()
            raise


def _pack_plain(entries: list, path: str, progress) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for entry in entries:
            entry.info.compress_type, entry.info.file_size = zipfile.ZIP_DEFLATED, entry.source.size
            with archive.open(entry.info, "w", force_zip64=entry.source.size * 1.05 > zipfile.ZIP64_LIMIT) as out:
                for block, _before, _last in _blocks(entry.source):
                    out.write(block)
                    progress(len(block))


def _check(entries: list, path: str) -> None:
    with zipfile.ZipFile(path) as archive:
        found = {info.filename: info.file_size for info in archive.infolist()}
    wanted = {entry.info.filename: entry.source.size for entry in entries}
    if found != wanted:
        raise RuntimeError(f"the .zip file is not complete: {sorted(set(wanted.items()) ^ set(found.items()))[:6]}")


def _files(folder: str, from_links: Links | None) -> list:
    found = []
    for root, _folders, names in os.walk(folder):
        for name in names:
            path = os.path.join(root, name)
            found.append((os.path.relpath(path, folder), path, from_links.find(path) if from_links else None))
    return found


class _Progress:

    def __init__(self, total: int, tell):
        self.total, self.tell, self.done, self.told, self.lock = max(1, total), tell, 0, 0.0, threading.Lock()

    def __call__(self, count: int) -> None:
        with self.lock:
            self.done += count
            part = min(1.0, self.done / self.total)
            if self.tell is None or part - self.told < 0.01:
                return
            self.told = part
        self.tell(part)


def _patiently(what, *args) -> None:
    for wait in (0.05, 0.1, 0.2, 0.4, 0.8, 1.6, 0):
        try:
            return what(*args)
        except PermissionError:
            if not wait:
                raise
            time.sleep(wait)


class NotReplaced(Exception):

    def __init__(self, path: str, reason: OSError):
        super().__init__(f"{path}: {reason}")
        self.reason = reason


def check_replaceable(path: str) -> None:
    def try_it():
        try:
            os.rename(path, path)
        except PermissionError:
            if not os.path.isdir(path):
                raise
            for root, _folders, names in os.walk(path):
                for name in names:
                    os.rename(os.path.join(root, name), os.path.join(root, name))
    try:
        _patiently(try_it)
    except OSError as e:
        raise NotReplaced(path, e) from e


def _delete(path: str) -> None:
    def again(delete, file, _error):
        try:
            os.chmod(file, os.stat(file).st_mode | stat.S_IWRITE)
            delete(file)
        except (OSError, TypeError) as e:
            print(f"[WARNING] mod_output: left behind: {type(e).__name__}: {e}")
    if os.path.isdir(path):
        try:
            os.unlink(path)
        except OSError:
            shutil.rmtree(path, onerror=again)
    elif os.path.lexists(path):
        try:
            os.unlink(path)
        except OSError:
            again(os.unlink, path, None)


def _move_files(source: str, dest: str, or_copy: bool = False) -> None:
    for root, _folders, names in os.walk(source):
        into = os.path.normpath(os.path.join(dest, os.path.relpath(root, source)))
        os.makedirs(into, exist_ok=True)
        for name in names:
            old, new = os.path.join(root, name), os.path.join(into, name)
            try:
                os.replace(old, new)
            except PermissionError:
                if not or_copy:
                    raise
                shutil.copy2(old, new)


def _put_new(new: str, dest: str) -> None:
    try:
        _patiently(os.rename, new, dest)
    except PermissionError as e:
        if not os.path.isdir(new):
            raise
        print(f"[WARNING] mod_output: file by file, the folder cannot be renamed: {type(e).__name__}: {e}")
        try:
            _move_files(new, dest, or_copy=True)
        except BaseException:
            _delete(dest)
            raise


def _replace(new: str, dest: str, aside: str) -> None:
    if os.path.isfile(new) and os.path.isfile(dest):
        try:
            _patiently(os.replace, new, dest)
            return
        except PermissionError as e:
            print(f"[WARNING] mod_output: not in one step: {type(e).__name__}: {e}")
    _delete(aside)

    def move_away() -> bool:
        try:
            os.rename(dest, aside)
            return True
        except PermissionError:
            if not os.path.isdir(dest) or not os.path.isdir(new):
                raise
        try:
            _move_files(dest, aside)
        except BaseException:
            _move_files(aside, dest)
            _delete(aside)
            raise
        return False

    whole = _patiently(move_away)
    try:
        if whole:
            _put_new(new, dest)
        else:
            print("[DEBUG] mod_output: replaced file by file, a program looks at the folder")
            _move_files(new, dest, or_copy=True)
    except BaseException:
        if whole:
            os.rename(aside, dest)
        else:
            for root, _folders, names in os.walk(dest):
                for name in names:
                    _delete(os.path.join(root, name))
            _move_files(aside, dest)
            _delete(aside)
        raise
    if not whole:
        for root, _folders, _names in os.walk(dest, topdown=False):
            if not os.path.isdir(os.path.join(new, os.path.relpath(root, dest))):
                try:
                    os.rmdir(root)
                except OSError:
                    pass


def _put(new: str, dest: str) -> None:
    parent, name = os.path.split(os.path.abspath(dest))
    aside = os.path.join(parent, f".{name}.old")
    if os.path.lexists(dest):
        try:
            _replace(new, dest, aside)
        except OSError as e:
            if e.filename == new:
                e.filename, e.filename2 = dest, None
            raise NotReplaced(dest, e) from e
        print(f"[DEBUG] mod_output: replaced {dest!r}")
    else:
        _put_new(new, dest)
    _delete(aside)


def pack(folder: str, zip_path: str, from_links: Links | None = None, progress=None) -> None:
    started = time.perf_counter()
    partial = f"{zip_path}.partial"
    files = _files(folder, from_links)

    def entries() -> list:
        return [_Entry(name, path, source) for name, path, source in files]
    total = sum(entry.source.size for entry in entries())
    try:
        try:
            some = entries()
            _pack_fast(some, partial, _Progress(total, progress))
            _check(some, partial)
        except OSError:
            raise
        except Exception as e:
            print(f"[WARNING] mod_output: packed the slow way: {type(e).__name__}: {e}")
            some = entries()
            _pack_plain(some, partial, _Progress(total, progress))
            _check(some, partial)
        _put(partial, zip_path)
    finally:
        if os.path.exists(partial):
            os.remove(partial)
    took = time.perf_counter() - started
    print(f"[DEBUG] mod_output: {len(files)} files, {total / 2**20:.0f} MB -> {os.path.getsize(zip_path) / 2**20:.0f} MB "
          f"in {took:.2f} s: {zip_path!r}")


def write_folder(folder: str, dest: str, from_links: Links | None = None, progress=None) -> None:
    started = time.perf_counter()
    files = _files(folder, from_links)
    total = sum(source.size if source else os.path.getsize(path) for _name, path, source in files)
    parent, name = os.path.split(os.path.abspath(dest))
    partial = os.path.join(parent, f".{name}.partial")
    _delete(partial)
    count = _Progress(total, progress)
    try:
        os.makedirs(partial)
        for root, folders, _names in os.walk(folder):
            for sub in folders:
                os.makedirs(os.path.join(partial, os.path.relpath(os.path.join(root, sub), folder)), exist_ok=True)
        for inside, path, source in files:
            _copy(source or _Source(path), os.path.join(partial, inside), count)
        _put(partial, dest)
    finally:
        _delete(partial)
    print(f"[DEBUG] mod_output: {len(files)} files, {total / 2**20:.0f} MB in {time.perf_counter() - started:.2f} s: {dest!r}")
