from __future__ import annotations

import re
import sys
from typing import Callable

OWNER = "BeamSkin-Studio"
WINDOWS, LINUX = f"{OWNER}/BeamSkin-Studio", f"{OWNER}/BeamSkin-Studio-Linux"
MINE = WINDOWS if sys.platform == "win32" else LINUX
_OLD = "-Beta"
_SITE = "https://beamskin-studio.github.io/{}/"

_known: dict = {}


def same(one: str, other: str) -> bool:
    return re.sub(r"-beta$", "", one.lower()) == re.sub(r"-beta$", "", other.lower())


def ask(address: str, get: Callable, **options):
    for name in (MINE, MINE + _OLD):
        answer = get(address.format(name), **options)
        if answer.status_code != 404:
            break
    if answer.status_code == 200:
        _known["repository"] = name
    return answer


def page() -> str:
    return "https://github.com/" + _known.get("repository", MINE + _OLD)


def site() -> str:
    return _known.get("site", _SITE.format("BeamSkin-Studio" + _OLD))


def find_site(head: Callable) -> str:
    if "site" not in _known:
        new = _SITE.format("BeamSkin-Studio")
        try:
            if head(new, timeout=4).status_code == 200:
                _known["site"] = new
        except Exception as e:
            print(f"[DEBUG] github: the website was not asked: {type(e).__name__}")
    return site()
