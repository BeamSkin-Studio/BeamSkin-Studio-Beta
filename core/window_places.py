from __future__ import annotations

import json
import re

from core.model_preview.jbeam_reader import add_common_parts, build_part_index, slot_accepts

_MOST = 32


def part_places(vfs, carid: str, names) -> dict[str, list[dict]]:
    index = build_part_index(vfs, carid)
    add_common_parts(vfs, index, set(names), defining=True)

    below: dict[str, list[tuple[str, dict]]] = {}
    seen = {name for name in names if name in index.parts}
    todo = [index.parts[name] for name in sorted(seen)]
    while todo:
        borrowed = {kind for part in todo if part.file.lower() not in index.own_files
                    for kind in part.slot_types}
        if borrowed:
            add_common_parts(vfs, index, borrowed)
        following = {}
        for parent in list(index.parts.values()):
            for slot in parent.slots:
                for part in todo:
                    if slot_accepts(slot, part) or slot.default == part.name:
                        below.setdefault(parent.name, []).append((part.name, slot.transform_options))
                        following[parent.name] = parent
        todo = [part for name, part in following.items() if name not in seen]
        seen.update(following)

    places: dict[str, dict[str, dict]] = {}
    todo = [(name, {}) for name in sorted(seen) if index.parts[name].slot_type == "main"
            and index.parts[name].file.lower() in index.own_files]
    while todo:
        name, options = todo.pop(0)
        known, key = places.setdefault(name, {}), json.dumps(options, sort_keys=True)
        if key in known or len(known) >= _MOST:
            continue
        known[key] = options
        todo += [(child, {**options, **own}) for child, own in below.get(name, ())]
    return {name: list(places.get(name, {}).values()) for name in names}


_COMPONENT = re.compile(r"\$=\s*(\$components(?:\.\w+)+)\s*")


def careful(value):
    if isinstance(value, dict):
        return {key: careful(item) for key, item in value.items()}
    match = _COMPONENT.fullmatch(value) if isinstance(value, str) else None
    if not match:
        return value
    names = match.group(1).split(".")
    return "$=" + " and ".join(".".join(names[:count]) for count in range(2, len(names) + 1))
