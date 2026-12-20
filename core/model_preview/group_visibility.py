from __future__ import annotations

_EXCLUDE_TOKENS = (
    "shadow", "collision", "colmesh", "hitbox", "_lod", "lod_", "lowpoly",
    "bounds", "helper", "debris", "dummy",
)


def auto_visible_group_names(groups) -> set[str]:
    return {
        group.name for group in groups
        if group.active
        and not any(
            token in f"{group.name} {group.node}".lower()
            for token in _EXCLUDE_TOKENS
        )
    }
