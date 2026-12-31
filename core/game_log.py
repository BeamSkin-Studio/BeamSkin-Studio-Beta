from __future__ import annotations

import os
import re

_LINE = re.compile(r"^\s*(\d+\.\d+)\|([A-Z])\|([^|]*)\| ?(.*)$")
_PRIVATE = re.compile(r"steam|online|multiplayer|\bmp|beammp|\.MP|richpresence|inputhelper|chat|personas", re.I)
_NAME = re.compile(r"player name:\s*'([^'\r\n]{3,})'", re.I)
_ALWAYS = re.compile(r"Log started|mountEntry|mod vanished|Available adapters|D3D12 device|Vulkan device|Driver version|"
                     r"out of (?:video )?memory|exception|crash dump", re.I)
_NOISE = re.compile(r"Unrecognized setting name|uses 'onUp' instead|quite slow and should be optimized|took too long|signature mismatch|"
                    r"RouteScopeValidator|does not contain any jbeam files|No entry point for level|Crash reporter|"
                    r"engine::BeamNGCollision|swap chain init|set new global variable", re.I)
_MOST_LINES = 1200


def paths() -> list:
    from core.model_preview.configs import user_folder
    folder = user_folder()
    found = [os.path.join(folder, name) for name in ("beamng.log", "beamng.1.log")] if folder else []
    return [path for path in found if os.path.isfile(path)]


def read(path: str) -> str:
    with open(path, "rb") as f:
        size = f.seek(0, os.SEEK_END)
        f.seek(0)
        data = f.read(1 << 20)
        if size > 5 << 20:
            f.seek(size - (4 << 20))
            data += b"\n"
        data += f.read(4 << 20)
    return data.decode("utf-8", "replace")


def words_of(names) -> tuple:
    return tuple({name.lower() for name in names if name and len(name) > 2})


def pick(text: str, words=()) -> list:
    lines, places, taking = [], {}, 0
    for line in text.splitlines():
        match = _LINE.match(line)
        if match is None:
            if taking:
                lines.append([f"    {line.rstrip()}", 1])
                taking -= 1
            continue
        _when, level, origin, message = match.groups()
        taking = 0
        if _PRIVATE.search(origin) or "player name" in message.lower():
            continue
        low = message.lower()
        about = any(word in low for word in words)
        if not (about or _ALWAYS.search(message) or level in "WEAF") or (_NOISE.search(message) and not about):
            continue
        same = origin, re.sub(r"\d+", "#", message)
        if same in places and level in "WEAF":
            lines[places[same]][1] += 1
            continue
        places[same] = len(lines)
        lines.append([line.rstrip()[:600], 1])
        taking = 12 if level in "EF" else 0
        if len(lines) >= _MOST_LINES:
            lines.append(["[...] (more is left out)", 1])
            break
    return _without_player([line if times == 1 else f"{line}  ({times} times)" for line, times in lines], text)


def _without_player(lines: list, text: str) -> list:
    player = _NAME.search(text)
    if player:
        lines = [line.replace(player.group(1), "<player>") for line in lines]
    return [re.sub(r"\b7656\d{13}\b", "<Steam ID>", line) for line in lines]


def complaints(text: str, words) -> list:
    found = {}
    for line in text.splitlines():
        match = _LINE.match(line)
        if match and match.group(2) in "WEAF" and not _PRIVATE.search(match.group(3)) and any(
                word in match.group(4).lower() for word in words):
            found.setdefault(re.sub(r"\d+", "#", match.group(4)), f"{match.group(3)}| {match.group(4)}"[:300])
    return _without_player(list(found.values()), text)
