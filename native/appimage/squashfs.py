"""Writes and reads SquashFS 4.0 images: the packed file system inside an AppImage. Works on every system, needs only the package
"zstandard". The format: https://dr-emann.github.io/squashfs/

An image is made from a dictionary {path: File, Link}: folders come by themselves, everything belongs to root, and the same
input gives the same bytes.
"""
from __future__ import annotations

import hashlib
import struct
import threading
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable

import zstandard

MAGIC = 0x73717368
BLOCK = 1 << 17                                         # (the usual size: every block that is read is unpacked as a whole)
_META, _ZSTD, _NONE = 8192, 6, 0xFFFFFFFFFFFFFFFF
_PLAIN = 1 << 24                                        # in the size of a block: it is not compressed
_SUPER = struct.Struct("<IIIIIHHHHHHQQQQQQQQ")
_DIR, _FILE, _LINK, _LONG_DIR, _LONG_FILE = 1, 2, 3, 8, 9


@dataclass(frozen=True)
class File:
    read: Callable[[], bytes]
    program: bool = False                               # may it be started?


@dataclass(frozen=True)
class Link:
    to: str


class SquashError(Exception):
    pass


# ------------------------------------------------------------------------------------- writing
class _Meta:
    """The tables: packed in blocks of 8 KB, each with its size in front."""

    def __init__(self, pack: Callable):
        self._pack, self._left, self.done = pack, bytearray(), bytearray()

    def here(self) -> tuple:
        return len(self.done), len(self._left)

    def add(self, data: bytes) -> None:
        self._left += data
        while len(self._left) >= _META:
            self._flush()

    def _flush(self) -> None:
        plain = bytes(self._left[:_META])
        del self._left[:_META]
        packed = self._pack(plain)
        self.done += struct.pack("<H", len(packed)) + packed if len(packed) < len(plain) else struct.pack("<H", len(plain) | 0x8000) + plain

    def finish(self) -> bytes:
        if self._left:
            self._flush()
        return bytes(self.done)


def write(out, entries: dict, time: int, level: int = 19, threads: int = 0) -> int:
    """Write the image to the open file ``out`` (from where it stands); how many bytes. ``time``: the date of everything in it."""
    own = threading.local()
    start = out.tell()

    def pack(data: bytes) -> bytes:
        if not hasattr(own, "maker"):
            own.maker = zstandard.ZstdCompressor(level=level)       # (one for each thread)
        return own.maker.compress(data)

    # the folders
    tree: dict = {}
    for path in sorted(entries):
        *folders, name = path.split("/")
        if not name or any(part in ("", ".", "..") for part in folders):
            raise SquashError(f"not a path: {path!r}")
        place = tree
        for part in folders:
            place = place.setdefault(part, {})
            if not isinstance(place, dict):
                raise SquashError(f"{path!r} is in something that is not a folder")
        if name in place:
            raise SquashError(f"{path!r} is there twice")
        place[name] = entries[path]

    numbers: dict = {}

    def count(folder: dict, path: str) -> None:
        for name, one in _sorted(folder):
            if isinstance(one, dict):
                count(one, f"{path}{name}/")
            numbers[path + name] = len(numbers) + 1
    count(tree, "")
    root = len(numbers) + 1

    # the contents: whole blocks in order, packed on all processor cores; what is left of a file shares a block with others
    out.write(b"\0" * _SUPER.size)
    at, shared, where, known = _SUPER.size, bytearray(), {}, {}

    def put(data: bytes, packed: bytes) -> tuple:
        nonlocal at
        smaller = len(packed) < len(data)
        out.write(packed if smaller else data)
        begin, size = at, len(packed) if smaller else len(data)
        at += size
        return begin, size if smaller else size | _PLAIN

    with ThreadPoolExecutor(threads or None) as pool:
        waiting, rests = deque(), []                    # [(sizes of the file, None or the file's place, data, its packed form to come)]

        def write_first() -> None:
            sizes, place, data, packed = waiting.popleft()
            begin, size = put(data, packed.result())
            sizes.append(size)
            if place is not None:
                place.append(begin)

        def close_shared() -> None:
            data = bytes(shared)
            shared.clear()
            rests.append((data, pool.submit(pack, data)))

        for path in sorted(entries):
            if not isinstance(entries[path], File):
                continue
            data = entries[path].read()
            mark = hashlib.sha256(data).digest()
            if mark not in known:
                place, sizes, piece = [], [], (0xFFFFFFFF, 0)
                whole = len(data) // BLOCK * BLOCK
                for i in range(0, whole, BLOCK):
                    block = data[i:i + BLOCK]
                    waiting.append((sizes, place if not i else None, block, pool.submit(pack, block)))
                    while len(waiting) > 200:           # (not the whole of it in memory)
                        write_first()
                if whole < len(data):
                    if len(shared) + len(data) - whole > BLOCK:
                        close_shared()
                    piece = len(rests), len(shared)
                    shared += data[whole:]
                known[mark] = place, piece, sizes, len(data)
            where[path] = known[mark]
        while waiting:
            write_first()
        if shared:
            close_shared()
        fragments = [put(data, packed.result()) for data, packed in rests]

    # the tables
    inodes, listings = _Meta(pack), _Meta(pack)

    def inode(data: bytes) -> tuple:
        place = inodes.here()
        inodes.add(data)
        return place

    def head(kind: int, mode: int, number: int) -> bytes:
        return struct.pack("<HHHHII", kind, mode, 0, 0, time, number)

    def folder_inode(folder: dict, path: str, number: int, parent: int) -> tuple:
        rows, inside = [], 0
        for name, one in _sorted(folder):
            full = path + name
            mine = numbers[full]
            if isinstance(one, dict):
                place, kind, inside = folder_inode(one, full + "/", mine, number), _DIR, inside + 1
            elif isinstance(one, Link):
                to = one.to.encode()
                place, kind = inode(head(_LINK, 0o777, mine) + struct.pack("<II", 1, len(to)) + to), _LINK
            else:
                begin, piece, sizes, size = where[full]
                begin = begin[0] if begin else 0
                if begin >= 1 << 32 or size >= 1 << 32:
                    raise SquashError("too much for one image")
                place = inode(head(_FILE, 0o755 if one.program else 0o644, mine) + struct.pack("<IIII", begin, *piece, size)
                              + struct.pack(f"<{len(sizes)}I", *sizes))
                kind = _FILE
            rows.append((name.encode(), place, mine, kind))
        begin, offset = listings.here()
        length, i = 0, 0
        while i < len(rows):                            # (a run has one head: same block of inodes, at most 256)
            block, first = rows[i][1][0], rows[i][2]
            run = []
            while i < len(rows) and len(run) < 256 and rows[i][1][0] == block and abs(rows[i][2] - first) < 32768:
                run.append(rows[i])
                i += 1
            data = struct.pack("<III", len(run) - 1, block, first)
            for name, place, mine, kind in run:
                data += struct.pack("<HhHH", place[1], mine - first, kind, len(name) - 1) + name
            listings.add(data)
            length += len(data)
        if length + 3 < 65536:
            return inode(head(_DIR, 0o755, number) + struct.pack("<IIHHI", begin, 2 + inside, length + 3, offset, parent))
        return inode(head(_LONG_DIR, 0o755, number) + struct.pack("<IIIIHHI", 2 + inside, length + 3, begin, parent, 0, offset, 0xFFFFFFFF))

    top = folder_inode(tree, "", root, root + 1)

    def table(data: bytes) -> int:
        """A table with a list of where its blocks are behind it; where that list is."""
        nonlocal at
        places = []
        for i in range(0, len(data), _META):
            places.append(at)
            part = _Meta(pack)
            part.add(data[i:i + _META])
            at += out.write(part.finish())
        begin = at
        at += out.write(struct.pack(f"<{len(places)}Q", *places))
        return begin

    inode_table = at
    at += out.write(inodes.finish())
    listing_table = at
    at += out.write(listings.finish())
    fragment_table = table(b"".join(struct.pack("<QII", begin, size, 0) for begin, size in fragments))
    id_table = table(struct.pack("<I", 0))
    used = at
    out.write(b"\0" * (-used % 4096))
    end = out.tell()
    out.seek(start)
    out.write(_SUPER.pack(MAGIC, root, time, BLOCK, len(fragments), _ZSTD, BLOCK.bit_length() - 1, 0x0200, 1, 4, 0, top[0] << 16 | top[1], used,
                          id_table, _NONE, inode_table, listing_table, fragment_table, _NONE))
    out.seek(end)
    return end - start


def _sorted(folder: dict) -> list:
    return sorted(folder.items(), key=lambda item: item[0].encode())


# ------------------------------------------------------------------------------------- reading
class Image:
    """What is in an image that ``write`` has made: .entries, like those it was made from. ``start``: where it begins in the file."""

    def __init__(self, path: str, start: int = 0):
        self._path, self._start = path, start
        with open(path, "rb") as f:
            self._f = f
            (magic, _count, self.time, self._block, pieces, kind, _log, _flags, _ids, major, _minor, top, self.size, _id, _x, self._inodes,
             self._listings, table, _e) = _SUPER.unpack(self._at(0, _SUPER.size))
            if magic != MAGIC or major != 4 or kind != _ZSTD:
                raise SquashError(f"{path}: not an image with Zstandard")
            self._blocks, self._pieces = {}, []
            for i in range(0, pieces, _META // 16):
                place, = struct.unpack("<Q", self._at(table + i // (_META // 16) * 8, 8))
                data, _next = self._meta(place)
                self._pieces += [data[n:n + 12] for n in range(0, len(data), 16)]
            self.entries: dict = {}
            self._folder(top >> 16, top & 0xFFFF, "")
            self._blocks.clear()
        del self._f

    def _at(self, place: int, size: int) -> bytes:
        self._f.seek(self._start + place)
        data = self._f.read(size)
        if len(data) != size:
            raise SquashError(f"{self._path}: it is cut off")
        return data

    def _meta(self, place: int) -> tuple:
        if place not in self._blocks:
            size, = struct.unpack("<H", self._at(place, 2))
            data = self._at(place + 2, size & 0x7FFF)
            self._blocks[place] = data if size & 0x8000 else zstandard.decompress(data, _META), place + 2 + (size & 0x7FFF)
        return self._blocks[place]

    def _run(self, place: int, offset: int) -> Callable:
        """Reads on from there, over the ends of the blocks."""
        data, follows = self._meta(place)
        state = [data[offset:], follows]

        def take(size: int) -> bytes:
            while len(state[0]) < size:
                more, state[1] = self._meta(state[1])
                state[0] += more
            part, state[0] = state[0][:size], state[0][size:]
            return part
        return take

    def _folder(self, block: int, offset: int, path: str) -> None:
        take = self._run(self._inodes + block, offset)
        kind, *_ = struct.unpack("<HHHHII", take(16))
        if kind == _DIR:
            begin, _links, size, offset, _parent = struct.unpack("<IIHHI", take(16))
        else:
            _links, size, begin, _parent, _index, offset, _x = struct.unpack("<IIIIHHI", take(24))
        take, left = self._run(self._listings + begin, offset), size - 3
        while left > 0:
            count, block, _first = struct.unpack("<III", take(12))
            left -= 12
            for _ in range(count + 1):
                place, _number, kind, length = struct.unpack("<HhHH", take(8))
                name = path + take(length + 1).decode()
                left -= 9 + length
                if kind == _DIR:
                    self._folder(block, place, name + "/")
                else:
                    self._entry(block, place, name)

    def _entry(self, block: int, offset: int, name: str) -> None:
        take = self._run(self._inodes + block, offset)
        kind, mode, *_ = struct.unpack("<HHHHII", take(16))
        if kind == _LINK:
            _links, size = struct.unpack("<II", take(8))
            self.entries[name] = Link(take(size).decode())
            return
        begin, piece, inside, size = struct.unpack("<IIII", take(16))
        blocks = size // self._block if piece != 0xFFFFFFFF else -(-size // self._block)
        sizes = struct.unpack(f"<{blocks}I", take(4 * blocks))
        self.entries[name] = File(lambda: self._contents(begin, piece, inside, size, sizes), bool(mode & 0o100))

    def _contents(self, begin: int, piece: int, inside: int, size: int, sizes: tuple) -> bytes:
        def unpacked(place: int, length: int) -> bytes:
            f.seek(self._start + place)
            data = f.read(length & ~_PLAIN)
            return data if length & _PLAIN else zstandard.decompress(data, self._block)
        with open(self._path, "rb") as f:
            parts = []
            for length in sizes:
                parts.append(unpacked(begin, length))
                begin += length & ~_PLAIN
            if piece != 0xFFFFFFFF:
                place, length = struct.unpack("<QI", self._pieces[piece])
                parts.append(unpacked(place, length)[inside:inside + size % self._block])
        data = b"".join(parts)
        if len(data) != size:
            raise SquashError(f"{self._path}: a file in it is damaged")
        return data
