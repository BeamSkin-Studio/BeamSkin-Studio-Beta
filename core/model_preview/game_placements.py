from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Callable, Iterable, Optional

import numpy as np

from .jbeam_reader import FlexbodyPlacement

ORIENT_PROPS = True

_EPS = 1e-6


@dataclass
class GamePlacements:
    flex: dict = field(default_factory=dict)
    props: dict = field(default_factory=dict)
    flex_rows: int = 0
    prop_rows: int = 0
    prop_skipped: int = 0
    prop_skipped_names: set[str] = field(default_factory=set)


def _vec(value, default=None):
    if isinstance(value, (list, tuple)) and len(value) == 3:
        try:
            return tuple(float(v) for v in value)
        except (TypeError, ValueError):
            return default
    if isinstance(value, dict) and all(k in value for k in "xyz"):
        try:
            return (float(value["x"]), float(value["y"]), float(value["z"]))
        except (TypeError, ValueError):
            return default
    return default


def _axis_rotation(axis: str, angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    if axis == "x":
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=float)
    if axis == "y":
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=float)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=float)


def _ordered_rotation(euler_deg, order: str, signs=(1.0, 1.0, 1.0)) -> np.ndarray:
    angles = np.radians(euler_deg)
    by_axis = dict(zip("xyz", angles * np.asarray(signs, dtype=float)))
    result = np.eye(3)
    for axis in order.lower():
        result = result @ _axis_rotation(axis, float(by_axis[axis]))
    return result


def rotation_matrix(euler_deg) -> np.ndarray:
    return _ordered_rotation(euler_deg, "yxz")


def euler_from_matrix(matrix: np.ndarray) -> tuple[float, float, float]:
    sx = max(-1.0, min(1.0, -float(matrix[1, 2])))
    rx = math.asin(sx)
    if abs(sx) < 1.0 - 1e-9:
        ry = math.atan2(matrix[0, 2], matrix[2, 2])
        rz = math.atan2(matrix[1, 0], matrix[1, 1])
    else:
        ry = math.atan2(-matrix[2, 0], matrix[0, 0])
        rz = 0.0
    return tuple(math.degrees(v) for v in (rx, ry, rz))


def node_frame(ref, xp, yp) -> Optional[np.ndarray]:
    ref, xp, yp = (np.asarray(v, dtype=float) for v in (ref, xp, yp))
    x = xp - ref
    nx = np.linalg.norm(x)
    if nx < _EPS:
        return None
    x = x / nx
    z = np.cross(x, yp - ref)
    nz = np.linalg.norm(z)
    if nz < _EPS:
        return None
    z = z / nz
    y = np.cross(z, x)
    return np.column_stack([x, y, z])


def _degrees(value):
    if value is None:
        return None
    return tuple(math.degrees(v) for v in value)


def prop_placement(row: dict, radians: bool = False) -> Optional[FlexbodyPlacement]:
    ref = _vec(row.get("refPos"))
    if ref is None:
        return None
    prop_translation = _vec(row.get("translation"), (0.0, 0.0, 0.0))
    prop_rotation = _vec(row.get("rotation"), (0.0, 0.0, 0.0))
    translation_global = _vec(row.get("translationGlobal"))
    translation_offset = _vec(row.get("translationOffset"), (0.0, 0.0, 0.0))
    base_translation = _vec(row.get("baseTranslation"), (0.0, 0.0, 0.0))
    base_rotation = _vec(row.get("baseRotation"), (0.0, 0.0, 0.0))
    global_translation = _vec(row.get("baseTranslationGlobal"), (0.0, 0.0, 0.0))
    global_rotation = _vec(row.get("baseRotationGlobal"), (0.0, 0.0, 0.0))
    if radians:
        prop_rotation = _degrees(prop_rotation)
        base_rotation = _degrees(base_rotation)
        global_rotation = _degrees(global_rotation)
    prop_rotation_matrix = _ordered_rotation(prop_rotation, "xzy", (-1.0, -1.0, -1.0))
    base_rotation_matrix = _ordered_rotation(base_rotation, "xzy", (-1.0, -1.0, 1.0))
    if row.get("baseTranslationGlobal") is not None:
        return _global_prop_placement(row, global_rotation, translation_global)
    global_rotation_matrix = _ordered_rotation(global_rotation, "yzx")
    xp, yp = _vec(row.get("xPos")), _vec(row.get("yPos"))
    frame = node_frame(ref, xp, yp) if xp is not None and yp is not None else None
    if ORIENT_PROPS and frame is None:
        return None

    translation = np.asarray(ref, dtype=float) + np.asarray(global_translation, dtype=float)
    if frame is not None:
        local_translation = (
            np.asarray(translation_global, dtype=float)
            if translation_global is not None
            else frame @ np.asarray(prop_translation, dtype=float)
        )
        translation += local_translation
        translation += frame @ prop_rotation_matrix @ np.asarray(base_translation, dtype=float)
        translation += frame @ prop_rotation_matrix @ np.asarray(translation_offset, dtype=float)
        rotation = (
            global_rotation_matrix
            @ frame
            @ prop_rotation_matrix
            @ base_rotation_matrix
        )
    else:
        translation += np.asarray(translation_global or prop_translation, dtype=float)
        translation += np.asarray(base_translation, dtype=float)
        translation += np.asarray(translation_offset, dtype=float)
        rotation = global_rotation_matrix @ prop_rotation_matrix @ base_rotation_matrix
    return FlexbodyPlacement(
        tuple(float(v) for v in translation),
        euler_from_matrix(rotation),
        (1.0, 1.0, 1.0),
    )


def _global_prop_placement(row, global_rotation, translation_global) -> FlexbodyPlacement:
    has_rotation = row.get("baseRotationGlobal") is not None
    global_rotation_matrix = _ordered_rotation(global_rotation, "xzy", (-1.0, -1.0, -1.0))
    translation = np.asarray(_vec(row.get("baseTranslationGlobal")), dtype=float)
    if translation_global is not None:
        translation = translation + np.asarray(translation_global, dtype=float)
    return FlexbodyPlacement(
        tuple(float(v) for v in translation),
        euler_from_matrix(global_rotation_matrix) if has_rotation else (0.0, 0.0, 0.0),
        (1.0, 1.0, 1.0),
        node_local=True,
        node_local_rotation=has_rotation,
    )


def live_prop_placement(columns) -> Optional[FlexbodyPlacement]:
    try:
        cols = np.asarray(columns, dtype=float)
    except (TypeError, ValueError):
        return None
    if cols.shape != (4, 3) or not np.all(np.isfinite(cols)):
        return None
    axes = cols[:3].T
    scale = np.linalg.norm(axes, axis=0)
    if np.any(scale < _EPS):
        return None
    return FlexbodyPlacement(
        tuple(float(v) for v in cols[3]),
        euler_from_matrix(axes / scale),
        tuple(float(v) for v in scale),
        is_prop=True,
        game_exact=True,
    )


def parse_export(payload: dict) -> Optional[GamePlacements]:
    flex_rows = payload.get("flexbodies")
    prop_rows = payload.get("props")
    if not isinstance(flex_rows, list) and not isinstance(prop_rows, list):
        return None
    out = GamePlacements()
    radians = payload.get("angleUnit") != "deg"
    for row in flex_rows if isinstance(flex_rows, list) else []:
        if not isinstance(row, dict) or not isinstance(row.get("mesh"), str):
            continue
        out.flex_rows += 1
        placement = FlexbodyPlacement(
            _vec(row.get("pos"), (0.0, 0.0, 0.0)),
            _vec(row.get("rot"), (0.0, 0.0, 0.0)),
            _vec(row.get("scale"), (1.0, 1.0, 1.0)),
        )
        out.flex.setdefault(row["mesh"], []).append(placement)
    for row in prop_rows if isinstance(prop_rows, list) else []:
        if not isinstance(row, dict) or not isinstance(row.get("mesh"), str):
            continue
        out.prop_rows += 1
        placement = live_prop_placement(row.get("liveMatrix")) if row.get("liveMatrix") else None
        if placement is not None and row.get("baseTranslationGlobal") is not None:
            placement = replace(placement, node_local=True,
                                node_local_rotation=row.get("baseRotationGlobal") is not None)
        if placement is None:
            placement = prop_placement(row, radians)
        if placement is None:
            out.prop_skipped += 1
            out.prop_skipped_names.add(row["mesh"])
            continue
        out.props.setdefault(row["mesh"], []).append(placement)
    if not out.flex and not out.props and not out.prop_skipped_names:
        return None
    return out


def is_identity(placement: FlexbodyPlacement) -> bool:
    return (
        all(abs(v) < _EPS for v in placement.position)
        and all(abs(v) < _EPS for v in placement.rotation)
        and all(abs(v - 1.0) < _EPS for v in placement.scale)
    )


def merge(
    plan_placements: dict,
    game: GamePlacements,
    group_names: Iterable[str],
    anchored: Iterable[str],
    base_name: Callable[[str], str],
) -> tuple[dict, set]:
    names = {}
    for name in group_names:
        names.setdefault(name.casefold(), name)
        names.setdefault(name.strip().casefold(), name)
    anchored_cf = {name.casefold() for name in anchored}
    rows: dict[str, list] = {}
    for source in (game.flex, game.props):
        for exported, placements in source.items():
            node = names.get(exported.casefold()) or names.get(exported.strip().casefold())
            if node is None:
                node = names.get(base_name(exported).casefold())
            if node is not None:
                rows.setdefault(node, []).extend(placements)
    out = dict(plan_placements)
    moved: set = set()
    for node, placements in rows.items():
        if all(is_identity(p) for p in placements):
            if node.casefold() not in anchored_cf:
                out.pop(node, None)
            continue
        out[node] = tuple(placements)
        moved.add(node)
    return out, moved
