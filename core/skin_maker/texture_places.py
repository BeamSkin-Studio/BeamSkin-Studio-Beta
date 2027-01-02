from __future__ import annotations

import os
import re

FOLDER = "skin_maker_textures"


def root() -> str:
    from core.settings import get_data_dir
    return os.path.join(get_data_dir(), FOLDER)


def place_of(path) -> str:
    parts = re.split(r"[\\/]", path) if isinstance(path, str) else []
    return "/".join(parts[-2:]) if len(parts) > 3 and parts[-3] == FOLDER else ""


def found(path):
    place = place_of(path)
    if place and not os.path.exists(path):
        here = os.path.join(root(), *place.split("/"))
        if os.path.exists(here):
            return here
    return path


def mend(project) -> None:
    for key, value in list(project.items() if isinstance(project, dict) else enumerate(project)):
        if isinstance(value, (dict, list)):
            mend(value)
        elif found(value) != value:
            project[key] = found(value)
