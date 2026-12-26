from __future__ import annotations


def is_skin_texture(value, skin_folder: str = "") -> bool:
    if not isinstance(value, str):
        return False
    path = "/" + value.replace("\\", "/").lower()
    return "/skinname" in path or bool(skin_folder) and f"/{skin_folder.lower()}/" in path


def skin_stage_index(stages, skin_folder: str = "") -> int:
    if not isinstance(stages, list):
        return 0
    for i, stage in enumerate(stages):
        if isinstance(stage, dict) and is_skin_texture(stage.get("baseColorMap"), skin_folder):
            return i
    return 1 if len(stages) > 1 and isinstance(stages[1], dict) else 0


def uses_second_uv(stage) -> bool:
    for key in ("diffuseMapUseUV", "baseColorMapUseUV"):
        try:
            if int(stage.get(key) or 0) == 1:
                return True
        except (AttributeError, TypeError, ValueError):
            continue
    return False
