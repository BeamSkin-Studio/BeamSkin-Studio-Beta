from __future__ import annotations

import os


def folder(*names: str) -> str:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
    else:
        base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    path = os.path.join(base, "BeamSkinStudio", "testing", *names)
    os.makedirs(path, exist_ok=True)
    return path
