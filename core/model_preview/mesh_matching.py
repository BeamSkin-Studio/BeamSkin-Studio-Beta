from __future__ import annotations

import functools
from collections.abc import Iterable


class MeshNames:

    def __init__(self, wanted: Iterable[str]):
        names = dict.fromkeys(name for name in wanted if isinstance(name, str) and name)
        self._names = [(name, name.casefold()) for name in names]

    def find(self, available: Iterable[str]) -> dict[str, str]:
        first_of: dict[str, str] = {}
        for node in available:
            if isinstance(node, str) and node:
                first_of.setdefault(node.casefold(), node)
        return {name: first_of[folded] for name, folded in self._names if folded in first_of}


@functools.lru_cache(maxsize=16)
def _mesh_names(wanted: tuple) -> MeshNames:
    return MeshNames(wanted)


def match_mesh_names(wanted: Iterable[str], available: Iterable[str]) -> dict[str, str]:
    return _mesh_names(tuple(name for name in wanted if isinstance(name, str) and name)).find(available)


def format_assembly_summary(
    resolved_slots: int,
    active_slots: int,
    mesh_names: Iterable[str],
    available_nodes: Iterable[str],
) -> str:
    refs = tuple(dict.fromkeys(name for name in mesh_names if isinstance(name, str) and name))
    mapped = match_mesh_names(refs, available_nodes)
    skipped = [name for name in refs if name not in mapped]
    summary = (
        f"Active JBeam slots {resolved_slots}/{active_slots} resolved; "
        f"mesh refs {len(mapped)}/{len(refs)} mapped"
    )
    if skipped:
        sample = ", ".join(skipped[:4])
        if len(skipped) > 4:
            sample += f", +{len(skipped) - 4}"
        summary += f"; skipped: {sample}"
    return summary
