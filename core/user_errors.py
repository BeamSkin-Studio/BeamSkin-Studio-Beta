from __future__ import annotations

import errno
import os
import re
from collections import deque

from utils import session_log

try:
    from core.localization import t
except Exception:
    def t(key, default=None, **kw):
        text = default if default is not None else key
        try:
            return text.format(**kw)
        except (KeyError, ValueError):
            return text

_WIN_ACCESS_DENIED = 5
_WIN_SHARING_VIOLATION = 32
_WIN_LOCK_VIOLATION = 33
_WIN_DISK_FULL = 112
_WIN_PATH_TOO_LONG = 206


def _name(path) -> str:
    if not path:
        return ""
    text = os.fspath(path) if not isinstance(path, str) else path
    base = os.path.basename(text.rstrip("\\/"))
    return base or text


def _clean(text: str) -> str:
    text = re.sub(r"\[(?:Errno|WinError) -?\d+\]\s*", "", str(text)).strip()
    text = re.sub(r"^[A-Z][A-Za-z]*(?:Error|Exception|Warning)\s*:\s*", "", text)
    text = text.strip().rstrip(".")
    if text and text[0].islower():
        text = text[0].upper() + text[1:]
    return f"{text}." if text else ""


_worth_reporting: deque = deque(maxlen=30)


def unexplained(text: str) -> str:
    _worth_reporting.append(text)
    return text


def is_unexplained(message: str) -> bool:
    return any(text in message for text in _worth_reporting)


def describe(exc: BaseException | None) -> str:
    text = _describe(exc)
    if exc is not None:
        session_log.note_error(exc)
        full = getattr(exc, "errno", None) == errno.ENOSPC or getattr(exc, "winerror", None) in (
            _WIN_DISK_FULL, _WIN_SHARING_VIOLATION, _WIN_LOCK_VIOLATION)
        if not (full or getattr(exc, "user_message", None) or isinstance(exc, (ConnectionError, TimeoutError))
                or "Timeout" in type(exc).__name__ or "Connection" in type(exc).__name__ or type(exc).__name__ == "URLError"):
            unexplained(text)
    return text


def _describe(exc: BaseException | None) -> str:
    if exc is None:
        return t("errors.unknown", default="Something went wrong.")
    own = getattr(exc, "user_message", None)
    if own:
        return str(own)
    name = type(exc).__name__
    winerror = getattr(exc, "winerror", None)
    code = getattr(exc, "errno", None)
    target = _name(getattr(exc, "filename", None) or getattr(exc, "filename2", None) or "")

    if isinstance(exc, MemoryError):
        return t("errors.memory", default="There is not enough memory to finish this.")
    if isinstance(exc, (TimeoutError,)) or "Timeout" in name:
        return t("errors.timeout",
                 default="The connection timed out. Check your internet connection and try again.")
    if isinstance(exc, ConnectionError) or name in ("URLError", "ConnectionError", "NewConnectionError",
                                                     "MaxRetryError", "ConnectTimeout"):
        return t("errors.connection",
                 default="Could not reach the server. Check your internet connection and try again.")
    if isinstance(exc, FileNotFoundError) or (isinstance(exc, OSError) and code == errno.ENOENT):
        if target:
            return t("errors.file_not_found", name=target,
                     default="\u201c{name}\u201d was not found. It may have been moved or deleted.")
        return t("errors.file_not_found_unnamed",
                 default="A file was not found. It may have been moved or deleted.")
    if isinstance(exc, PermissionError) or (isinstance(exc, OSError) and code in (errno.EACCES, errno.EPERM)) \
            or winerror in (_WIN_ACCESS_DENIED, _WIN_SHARING_VIOLATION, _WIN_LOCK_VIOLATION):
        if winerror in (_WIN_SHARING_VIOLATION, _WIN_LOCK_VIOLATION):
            return t("errors.file_in_use", name=target or "the file",
                     default="\u201c{name}\u201d is open in another program. Close BeamNG.drive or the "
                             "program using it, then try again.")
        if target:
            return t("errors.permission", name=target,
                     default="BeamSkin Studio is not allowed to change \u201c{name}\u201d. Close BeamNG.drive "
                             "and any program using it, or pick another folder.")
        return t("errors.permission_unnamed",
                 default="BeamSkin Studio is not allowed to change this file or folder. Close BeamNG.drive "
                         "and any program using it, or pick another folder.")
    if isinstance(exc, OSError) and (code == errno.ENOSPC or winerror == _WIN_DISK_FULL):
        return t("errors.disk_full", default="There is not enough free disk space. Free some space and try again.")
    if isinstance(exc, IsADirectoryError):
        return t("errors.is_folder", name=target, default="\u201c{name}\u201d is a folder, not a file.")
    if isinstance(exc, NotADirectoryError):
        return t("errors.not_folder", name=target, default="\u201c{name}\u201d is not a folder.")
    if isinstance(exc, OSError) and (winerror == _WIN_PATH_TOO_LONG or code == errno.ENAMETOOLONG):
        return t("errors.path_too_long",
                 default="The file path is too long for Windows. Move the files to a shorter folder path.")
    if name == "BadZipFile":
        return t("errors.bad_zip",
                 default="The ZIP file is damaged or not a ZIP file (it may not have finished downloading).")
    if name == "JSONDecodeError":
        line = getattr(exc, "lineno", None)
        if line:
            return t("errors.bad_json_line", line=line,
                     default="The file is not valid JSON (problem near line {line}).")
        return t("errors.bad_json", default="The file is not valid JSON.")
    if isinstance(exc, UnicodeError):
        return t("errors.encoding", default="The file uses a text encoding BeamSkin Studio cannot read.")
    if name in ("DaeParseError",):
        return t("errors.bad_model", reason=_clean(str(exc)) or "",
                 default="The 3D model could not be read. {reason}").strip()
    if isinstance(exc, ImportError):
        missing = getattr(exc, "name", "") or ""
        return t("errors.missing_component", name=missing or "?",
                 default="A required component is missing ({name}). Reinstall BeamSkin Studio.")

    text = _clean(str(exc))
    if text and len(text) <= 220 and "Traceback" not in text:
        return text
    return t("errors.unknown_detail",
             default="Something went wrong. If it happens again, choose \u201cReport a problem\u201d in Settings.")


_TEXT_TYPES = {
    "PermissionError": PermissionError, "FileNotFoundError": FileNotFoundError,
    "MemoryError": MemoryError, "TimeoutError": TimeoutError, "ConnectionError": ConnectionError,
    "IsADirectoryError": IsADirectoryError, "NotADirectoryError": NotADirectoryError,
}


def _http(code: int) -> str:
    if code in (401, 403):
        return t("errors.http_denied", default="The server refused this. Check that you\u2019re signed in, then try again.")
    if code in (404, 410):
        return t("errors.http_not_found", default="The server doesn\u2019t have this anymore. It may have been removed.")
    if code in (408, 504):
        return t("errors.timeout",
                 default="The connection timed out. Check your internet connection and try again.")
    if code == 429:
        return t("errors.http_busy", default="Too many requests right now. Wait a moment, then try again.")
    if 500 <= code < 600:
        return t("errors.http_server", default="The server ran into a problem. Try again later.")
    return t("errors.http_other", code=code, default="The server answered with an error (HTTP {code}).")


def describe_text(text: str | None) -> str:
    if not text:
        return t("errors.unknown", default="Something went wrong.")
    http = re.match(r"^\s*HTTP\s+(\d{3})\b", str(text))
    if http:
        return _http(int(http.group(1)))
    match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception|Warning|Zip(?:File)?))\s*:\s*(.*)$",
                     str(text).strip(), re.S)
    if not match:
        return _clean(text) or t("errors.unknown", default="Something went wrong.")
    kind, message = match.group(1), match.group(2)
    if kind.endswith("Warning"):
        return unexplained(t(
            "errors.internal", default="BeamSkin Studio ran into an internal problem. If it happens again, choose "
                                       "\u201cReport a problem\u201d in Settings."))
    exc_type = _TEXT_TYPES.get(kind)
    if exc_type is not None:
        exc = exc_type(message)
        quoted = re.search(r"'([^']+)'\s*$", message)
        if quoted and isinstance(exc, OSError):
            exc.filename = quoted.group(1)
        if exc_type is PermissionError and "WinError 32" in message:
            exc.winerror = _WIN_SHARING_VIOLATION
        return describe(exc)
    if kind == "BadZipFile":
        return t("errors.bad_zip",
                 default="The ZIP file is damaged or not a ZIP file (it may not have finished downloading).")
    return _clean(message) or t("errors.unknown", default="Something went wrong.")


__all__ = ["describe", "describe_text", "is_unexplained", "unexplained"]
