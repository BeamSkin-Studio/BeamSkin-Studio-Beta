from __future__ import annotations

import re
from collections.abc import Iterable


_BLENDER_SUFFIX = re.compile(r"(?:[._]\d{3,})+$")
_SEPARATORS = re.compile(r"[^a-z0-9]+")
_PREFIXES = ("object_", "mesh_", "node_", "obj_")
_SUFFIXES = ("_geometry", "_mesh")
_DISTINCT_SUFFIXES = frozenset({
    "broken", "collision", "glass", "helper", "interior", "int", "lod",
    "rim", "seat", "shadow", "tire", "tyre", "wheel",
})


def _tokens(name: str) -> tuple[str, ...]:
    value = name.strip().casefold()
    value = _BLENDER_SUFFIX.sub("", value)
    for prefix in _PREFIXES:
        if value.startswith(prefix):
            value = value[len(prefix):]
            break
    for suffix in _SUFFIXES:
        if value.endswith(suffix):
            value = value[:-len(suffix)]
            break
    return tuple(token for token in _SEPARATORS.split(value) if token)


def _is_unambiguous_name_match(wanted: str, candidate: str) -> bool:
    wanted_tokens = _tokens(wanted)
    candidate_tokens = _tokens(candidate)
    if not wanted_tokens or not candidate_tokens:
        return False
    if wanted_tokens == candidate_tokens:
        return True

    shorter, longer = (
        (wanted_tokens, candidate_tokens)
        if len(wanted_tokens) < len(candidate_tokens)
        else (candidate_tokens, wanted_tokens)
    )
    if len("".join(shorter)) < 12:
        return False
    if longer[:len(shorter)] != shorter and longer[-len(shorter):] != shorter:
        return False
    return not (set(longer) - set(shorter)) & _DISTINCT_SUFFIXES


def match_mesh_names(
    wanted: Iterable[str],
    available: Iterable[str],
    exact_only: Iterable[str] = (),
) -> dict[str, str]:
    nodes = tuple(dict.fromkeys(name for name in available if isinstance(name, str) and name))
    exact_only = {n.casefold() for n in exact_only}
    result: dict[str, str] = {}
    for name in dict.fromkeys(name for name in wanted if isinstance(name, str) and name):
        exact = [node for node in nodes if node.casefold() == name.casefold()]
        if exact:
            result[name] = exact[0]
            continue
        if name.casefold() in exact_only:
            continue

        candidates = [
            node for node in nodes
            if _is_unambiguous_name_match(name, node)
        ]
        if len(candidates) == 1:
            result[name] = candidates[0]
    return result


def exact_names(wanted: Iterable[str], available: Iterable[str]) -> set[str]:
    have = {n.casefold() for n in available if isinstance(n, str)}
    return {n.casefold() for n in wanted if isinstance(n, str) and n.casefold() in have}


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
