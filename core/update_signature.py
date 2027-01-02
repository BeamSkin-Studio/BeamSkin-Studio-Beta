from __future__ import annotations

import base64
import binascii
import hashlib
import re
from dataclasses import dataclass

FIRST_LINE = "BeamSkin Studio release 1"
MOST = 64 << 10
_SIGNED = "signature: "

_P = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, -1, _P) % _P
_ROOT = pow(2, (_P - 1) // 4, _P)


def _added(a: tuple, b: tuple) -> tuple:
    one, two = (a[1] - a[0]) * (b[1] - b[0]) % _P, (a[1] + a[0]) * (b[1] + b[0]) % _P
    three, four = 2 * a[3] * b[3] * _D % _P, 2 * a[2] * b[2] % _P
    e, f, g, h = two - one, four - three, four + three, two + one
    return e * f % _P, g * h % _P, f * g % _P, e * h % _P


def times(number: int, point: tuple) -> tuple:
    made = (0, 1, 1, 0)
    while number:
        if number & 1:
            made = _added(made, point)
        point = _added(point, point)
        number >>= 1
    return made


def packed(point: tuple) -> bytes:
    z = pow(point[2], -1, _P)
    return (point[1] * z % _P | (point[0] * z % _P & 1) << 255).to_bytes(32, "little")


def _unpacked(data: bytes) -> tuple | None:
    y = int.from_bytes(data, "little")
    odd, y = y >> 255, y & (1 << 255) - 1
    if y >= _P:
        return None
    square = (y * y - 1) * pow(_D * y * y + 1, -1, _P) % _P
    x = pow(square, (_P + 3) // 8, _P)
    if (x * x - square) % _P:
        x = x * _ROOT % _P
    if (x * x - square) % _P or not x and odd:
        return None
    if x & 1 != odd:
        x = _P - x
    return x, y, 1, x * y % _P


BASE = _unpacked((4 * pow(5, -1, _P) % _P).to_bytes(32, "little"))


def number(*parts: bytes) -> int:
    return int.from_bytes(hashlib.sha512(b"".join(parts)).digest(), "little") % _L


def is_signed(data: bytes, signature: bytes, key: bytes) -> bool:
    if len(signature) != 64 or len(key) != 32:
        return False
    point, s = _unpacked(key), int.from_bytes(signature[32:], "little")
    if point is None or s >= _L or packed(times(8, point)) == packed((0, 1, 1, 0)):
        return False
    against = (_P - point[0], point[1], 1, _P - point[3])
    return packed(_added(times(s, BASE), times(number(signature[:32], key, data), against))) == signature[:32]


@dataclass(frozen=True)
class Signed:
    repository: str
    version: str
    files: dict


def written(repository: str, version: str, files: dict) -> str:
    lines = [FIRST_LINE, f"repository: {repository}", f"version: {version}"]
    lines += [f"file: {sha256} {size} {name}" for name, (size, sha256) in sorted(files.items())]
    return "\n".join(lines) + "\n"


def read(data: bytes, keys) -> Signed | None:
    try:
        text = data.decode("ascii") if len(data) <= MOST else ""
        at = text.index("\n" + _SIGNED) + 1
        signatures = [base64.b64decode(line.removeprefix(_SIGNED), validate=True) for line in text[at:].split("\n") if line]
        public = [base64.b64decode(key, validate=True) for key in keys]
    except (UnicodeDecodeError, ValueError, binascii.Error):
        return None
    signed = text[:at]
    if len(signatures) > 4 or not any(is_signed(signed.encode("ascii"), one, key) for one in signatures for key in public):
        return None
    lines = signed.split("\n")[:-1]
    if len(lines) < 4 or lines[0] != FIRST_LINE or not lines[1].startswith("repository: ") or not lines[2].startswith("version: "):
        return None
    files = {}
    for line in lines[3:]:
        found = re.fullmatch(r"file: ([0-9a-f]{64}) ([1-9]\d{0,11}) ([\w.()\- ]+)", line, re.ASCII)
        if not found or found[3] in files:
            return None
        files[found[3]] = int(found[2]), found[1]
    return Signed(lines[1].split(": ", 1)[1], lines[2].split(": ", 1)[1], files)
