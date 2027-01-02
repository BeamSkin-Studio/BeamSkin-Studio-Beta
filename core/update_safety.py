from __future__ import annotations

import hashlib
import hmac
import io
import logging
import os
import re
import shutil
import stat
import sys
import zipfile
from dataclasses import dataclass
from typing import Callable
from urllib.parse import urlsplit

from core import github
from core import update_signature as signature
from core.update_key import KEYS

log = logging.getLogger(__name__)

ENDINGS = (".zip", ".exe", ".AppImage")
ASIDE = ".update_old"
_DONE = "update_finished"
_BLOCK = 1 << 20
_MOST_FILES, _MOST_BYTES = 50_000, 4 << 30
_MUST_HAVE = ("main.py", "version.txt", "core/updater.py")


class UpdateProblem(Exception):

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


@dataclass(frozen=True)
class Published:
    name: str
    url: str
    size: int
    sha256: str


def published(release: dict, ending: str) -> Published | None:
    for asset in release.get("assets") or ():
        name = str(asset.get("name") or "")
        if not re.fullmatch(r"(?i)beamskin[-_. ]?studio.*" + re.escape(ending), name) or asset.get("state", "uploaded") != "uploaded":
            continue
        found = re.fullmatch(r"sha256:([0-9a-fA-F]{64})", str(asset.get("digest") or ""))
        return Published(name, str(asset.get("browser_download_url") or ""), int(asset.get("size") or 0), found[1].lower() if found else "")
    return None


def signed_files(release: dict, repository: str, is_version: Callable, get: Callable) -> dict:
    listed = published(release, ".sig")
    if listed is None:
        raise UpdateProblem("unsigned", f"{release.get('tag_name')} has no signature")
    _check_address(listed.url)
    data = b""
    with get(listed.url, stream=True, timeout=15) as answer:
        answer.raise_for_status()
        _check_way(answer)
        for block in answer.iter_content(chunk_size=1 << 14):
            data += block
            if len(data) > signature.MOST:
                raise UpdateProblem("unsigned", "the signature is too long")
    signed = signature.read(data, KEYS)
    if signed is None:
        raise UpdateProblem("unsigned", f"{listed.name} is not signed with the maker's key")
    if not github.same(signed.repository, repository) or not is_version(signed.version):
        raise UpdateProblem("unsigned", f"signed for {signed.repository} {signed.version}, not for {repository} {release.get('tag_name')}")
    files = {}
    for ending in ENDINGS:
        there = published(release, ending)
        if there is None:
            continue
        size, sha256 = signed.files.get(there.name, (0, ""))
        if size != there.size or there.sha256 not in ("", sha256):
            raise UpdateProblem("unsigned", f"{there.name} on GitHub is not the signed file")
        files[ending] = Published(there.name, there.url, size, sha256)
    return files


def _from_github(url: str, first: bool = False) -> bool:
    try:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.username or parts.port not in (None, 443):
            return False
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    if first:
        return host == "github.com" and parts.path.lower().startswith(f"/{github.OWNER.lower()}/") and "/releases/download/" in parts.path
    return host == "github.com" or host.endswith(".githubusercontent.com")


def _check_address(url: str) -> None:
    if not _from_github(url, True):
        raise UpdateProblem("address", url)


def _check_way(answer) -> None:
    for url in [*(one.url for one in answer.history), answer.url]:
        if not _from_github(url):
            raise UpdateProblem("address", url)


def _check(file: Published) -> None:
    if not file.sha256 or file.size <= 0:
        raise UpdateProblem("unsigned", file.name)
    _check_address(file.url)


def _same(file: Published, size: int, sha256: str) -> None:
    if size != file.size or not hmac.compare_digest(sha256, file.sha256):
        raise UpdateProblem("changed", f"{file.name}: {size} bytes, SHA-256 {sha256}; signed: {file.size} bytes, {file.sha256}")


def fetch(file: Published, target: str, get: Callable, progress: Callable = lambda done, total: None, cancelled: Callable = lambda: False) -> bool:
    _check(file)
    part = target + ".part"
    try:
        with get(file.url, stream=True, timeout=30) as answer:
            answer.raise_for_status()
            _check_way(answer)
            made, done = hashlib.sha256(), 0
            with open(part, "wb") as f:
                for block in answer.iter_content(chunk_size=1 << 16):
                    if cancelled():
                        return False
                    done += len(block)
                    if done > file.size:
                        raise UpdateProblem("changed", f"{file.name} is larger than the {file.size} bytes that were signed")
                    made.update(block)
                    f.write(block)
                    progress(done, file.size)
        if done < file.size:
            raise UpdateProblem("short", f"{file.name}: {done} of {file.size} bytes")
        _same(file, done, made.hexdigest())
        os.replace(part, target)
        log.info("update: %s is the signed file (SHA-256 %s)", file.name, file.sha256)
        return True
    finally:
        _remove(part)


def _remove(path: str) -> None:
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError as e:
        log.debug("update: could not remove %s: %s", path, e)


def is_published(path: str, file: Published) -> bool:
    made, size = hashlib.sha256(), 0
    try:
        with open(path, "rb") as f:
            while block := f.read(_BLOCK):
                made.update(block)
                size += len(block)
        _check(file)
        _same(file, size, made.hexdigest())
    except (OSError, UpdateProblem) as e:
        log.warning("update: %s cannot be used: %s", path, e)
        return False
    return True


def copy_checked(path: str, target: str, file: Published) -> None:
    _check(file)
    made, size, good = hashlib.sha256(), 0, False
    try:
        with open(path, "rb") as source, open(target, "wb") as f:
            while block := source.read(_BLOCK):
                made.update(block)
                size += len(block)
                f.write(block)
        _same(file, size, made.hexdigest())
        good = True
    finally:
        if not good:
            _remove(target)


def read_checked(path: str, file: Published) -> bytes:
    _check(file)
    with open(path, "rb") as f:
        data = f.read(file.size + 1)
    _same(file, len(data), hashlib.sha256(data).hexdigest())
    return data


class Archive:

    def __init__(self, data: bytes):
        try:
            self._zip = zipfile.ZipFile(io.BytesIO(data))
            entries = self._zip.infolist()
        except (zipfile.BadZipFile, ValueError, NotImplementedError) as e:
            raise UpdateProblem("damaged", str(e)) from None
        if len(entries) > _MOST_FILES or sum(e.file_size for e in entries) > _MOST_BYTES:
            raise UpdateProblem("damaged", "too much in it")
        named = {}
        for entry in entries:
            if entry.is_dir():
                continue
            name = self._safe(entry)
            if name.lower() in named:
                raise UpdateProblem("damaged", f"{name!r} is in it twice")
            named[name.lower()] = name, entry
        roots = {name.split("/")[0] for name, _entry in named.values()}
        root = roots.pop() + "/" if len(roots) == 1 and all("/" in name for name, _entry in named.values()) else ""
        self.files = {name[len(root):]: entry for name, entry in named.values()}
        missing = [name for name in _MUST_HAVE if name not in self.files]
        if missing:
            raise UpdateProblem("damaged", f"{missing[0]} is not in it")

    @staticmethod
    def _safe(entry: zipfile.ZipInfo) -> str:
        name = entry.filename.replace("\\", "/")
        kind = entry.external_attr >> 16
        if (any(part in ("", ".", "..") or part != part.rstrip(" .") for part in name.split("/")) or re.search(r'[\0-\x1f:*?"<>|]', name)
                or kind and stat.S_IFMT(kind) not in (0, stat.S_IFREG)):
            raise UpdateProblem("damaged", f"a name that is not allowed: {entry.filename!r}")
        return name

    def read(self, name: str) -> bytes:
        try:
            return self._zip.read(self.files[name])
        except (zipfile.BadZipFile, EOFError, NotImplementedError, RuntimeError) as e:
            raise UpdateProblem("damaged", f"{name}: {e}") from None

    def version(self) -> str:
        return self.read("version.txt")[:100].decode("utf-8-sig", "replace").strip()


def install(archive: Archive, folder: str, keep: Callable, leave: Callable, stage: Callable = lambda name: None) -> int:
    aside = os.path.join(folder, ASIDE)
    if os.path.isdir(aside):
        shutil.rmtree(aside, ignore_errors=True)
    moved, written, made = [], [], 0

    def put_aside(name: str) -> None:
        place = os.path.join(aside, f"{len(moved)}_{os.path.basename(name)}")
        os.makedirs(aside, exist_ok=True)
        os.replace(os.path.join(folder, name), place)
        moved.append((name, place))

    try:
        stage("copy")
        for name in archive.files:
            local = name.replace("/", os.sep)
            if keep(local) or local.split(os.sep)[0] == ASIDE:
                continue
            path, data = os.path.join(folder, local), archive.read(name)
            if not _holds(path, data):
                if os.path.lexists(path):
                    put_aside(local)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                written.append(path)
                with open(path, "xb") as f:
                    f.write(data)
                made += 1
            if sys.platform != "win32" and name.endswith(".sh"):
                os.chmod(path, 0o755)
        stage("clean")
        there = {name.replace("/", os.sep) for name in archive.files}
        for place, folders, files in os.walk(folder):
            if place == folder and ASIDE in folders:
                folders.remove(ASIDE)
            for file in files:
                local = os.path.relpath(os.path.join(place, file), folder)
                if local not in there and not leave(local):
                    put_aside(local)
    except BaseException as e:
        log.error("update: undone: %s", e)
        _undo(folder, written, moved)
        if isinstance(e, OSError):
            raise UpdateProblem("locked" if isinstance(e, PermissionError) else "disk", str(e)) from e
        raise
    _empty_folders(folder, leave)
    if moved:
        _write_mark(aside)
        clean_up(folder)
    return made


def _holds(path: str, data: bytes) -> bool:
    try:
        if os.path.islink(path) or os.path.getsize(path) != len(data):
            return False
        with open(path, "rb") as f:
            return f.read() == data
    except OSError:
        return False


def _undo(folder: str, written: list, moved: list) -> None:
    for path in written:
        _remove(path)
    failed = 0
    for name, place in reversed(moved):
        try:
            os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
            os.replace(place, os.path.join(folder, name))
        except OSError as e:
            failed += 1
            log.error("update: %s did not come back: %s", name, e)
    if not failed:
        shutil.rmtree(os.path.join(folder, ASIDE), ignore_errors=True)


def _empty_folders(folder: str, leave: Callable) -> None:
    for place, _folders, _files in os.walk(folder, topdown=False):
        local = os.path.relpath(place, folder)
        if local == "." or local.split(os.sep)[0] == ASIDE or leave(os.path.join(local, ".keep")):
            continue
        try:
            os.rmdir(place)
        except OSError:
            pass


def _write_mark(aside: str) -> None:
    try:
        with open(os.path.join(aside, _DONE), "w", encoding="ascii"):
            pass
    except OSError as e:
        log.debug("update: no mark in %s: %s", aside, e)


def clean_up(folder: str) -> None:
    aside = os.path.join(folder, ASIDE)
    if not os.path.isfile(os.path.join(aside, _DONE)):
        return
    for name in os.listdir(aside):
        if name != _DONE:
            _remove(os.path.join(aside, name))
    if os.listdir(aside) == [_DONE]:
        shutil.rmtree(aside, ignore_errors=True)
