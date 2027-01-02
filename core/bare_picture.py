from __future__ import annotations

import os
import re
import struct

_PNG = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"cICP", b"sBIT", b"bKGD", b"hIST", b"pHYs",
        b"acTL", b"fcTL", b"fdAT"}
_WEBP = {b"VP8 ", b"VP8L", b"VP8X", b"ALPH", b"ANIM", b"ANMF"}
_NEXT = re.compile(rb"\xff[^\x00\xd0-\xd7\xff]")


class NoPicture(ValueError):
    pass


def _copy(f, out, count: int) -> int:
    while count:
        part = f.read(min(count, 1 << 22))
        if not part:
            break
        out.write(part)
        count -= len(part)
    return count


def _png(f, out, size: int) -> list:
    out.write(f.read(8))
    gone = []
    while f.tell() < size:
        at, head = f.tell(), f.read(8)
        kind = head[4:]
        if len(head) < 8 or not kind.isalpha():
            return [*gone, f"everything from byte {at} on, where it is damaged"]
        length = struct.unpack(">I", head[:4])[0] + 4
        if kind not in _PNG:
            gone.append(kind.decode("ascii"))
            f.seek(length, 1)
            continue
        out.write(head)
        if _copy(f, out, length):
            return gone
        if kind == b"IEND":
            break
    if f.tell() < size:
        gone.append(f"{size - f.tell()} bytes after its end")
    return gone


def _jpg(f, out, size: int) -> list:
    data, gone, at = f.read(), [], 2
    out.write(data[:2])
    while at < size:
        if data[at] != 0xFF or at + 1 >= size:
            return [*gone, f"everything from byte {at} on, where it is damaged"]
        kind = data[at + 1]
        if kind == 0xFF:
            at += 1
        elif kind == 0xD9:
            out.write(data[at:at + 2])
            if at + 2 < size:
                gone.append(f"{size - at - 2} bytes after its end")
            break
        elif kind == 0x01 or 0xD0 <= kind <= 0xD8:
            out.write(data[at:at + 2])
            at += 2
        else:
            if at + 4 > size:
                break
            end = at + 2 + struct.unpack_from(">H", data, at + 2)[0]
            part = data[at:end]
            if kind == 0xE0 and part[4:9] == b"JFIF\0":
                out.write(b"\xff\xe0\x00\x10" + part[4:16].ljust(12, b"\0") + b"\0\0")
            elif 0xE0 <= kind <= 0xEF and not (kind == 0xEE and part[4:9] == b"Adobe") or kind == 0xFE:
                gone.append("comment" if kind == 0xFE else f"APP{kind - 0xE0}")
            else:
                out.write(part)
            at = end
            if kind == 0xDA:
                found = _NEXT.search(data, at)
                end = found.start() if found else size
                out.write(data[at:end])
                at = end
    return gone


def _webp(f, out, size: int) -> list:
    f.seek(12)
    gone, parts = [], []
    while f.tell() + 8 <= size:
        kind, length = struct.unpack("<4sI", f.read(8))
        part = f.read(length + (length & 1))
        if kind not in _WEBP:
            gone.append(kind.decode("ascii", "replace").strip())
            continue
        if kind == b"VP8X" and part:
            part = bytes([part[0] & ~0x2C]) + part[1:]
        parts.append(struct.pack("<4sI", kind, length) + part)
    body = b"WEBP" + b"".join(parts)
    out.write(b"RIFF" + struct.pack("<I", len(body)) + body)
    return gone


def _dds(f, out, size: int) -> list:
    from core import color_dds
    from core.report_mod import _dds_bytes
    head = f.read(148).ljust(148, b"\0")
    f.seek(0)
    height, width = struct.unpack_from("<2I", head, 12)
    ten = head[84:88] == b"DX10"
    plain = not struct.unpack_from("<I", head, 112)[0] & 0x200200 and (not ten or struct.unpack_from("<I", head, 140)[0] <= 1)
    if plain and 0 < width <= 1 << 16 and 0 < height <= 1 << 16 and _dds_bytes(head, width, height):
        levels = min(17, max(1, struct.unpack_from("<I", head, 28)[0]))
        whole = (148 if ten and color_dds._dxgi(head) is not None else 128) + sum(
            _dds_bytes(head, max(1, width >> n), max(1, height >> n)) for n in range(levels))
        _copy(f, out, min(size, whole))
        return [f"{size - whole} bytes after its end"] if size > whole else []
    _copy(f, out, size)
    return []


def write(path: str, to: str) -> list:
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        start = f.read(12)
        f.seek(0)
        how = (_png if start.startswith(b"\x89PNG\r\n\x1a\n") else _jpg if start.startswith(b"\xff\xd8\xff") else
               _dds if start.startswith(b"DDS ") else _webp if start[:4] == b"RIFF" and start[8:] == b"WEBP" else None)
        if how:
            with open(to, "wb") as out:
                return list(dict.fromkeys(how(f, out, size)))
    from PIL import Image
    try:
        with Image.open(path, formats=("BMP", "TGA")) as image:
            kind, image = image.format, image.copy()
    except Exception as e:
        raise NoPicture(f"not a picture, it starts with {start[:4]!r}") from e
    image.info.clear()
    image.save(to, kind)
    return ["everything but the picture"]
