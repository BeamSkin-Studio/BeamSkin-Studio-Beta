from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional

import numpy as np

from .jbeam_reader import FlexbodyPlacement

_EPS = 1e-6

_PROP_AXES = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]])
_PARKED = {"parkingbrake": 1.0}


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


def _rest_share(row: dict) -> float:
    low, high, offset, multiplier = (
        default if row.get(key) is None else float(row[key])
        for key, default in (("min", 0.0), ("max", 100.0), ("offset", 0.0), ("multiplier", 1.0)))
    value = _PARKED.get(str(row.get("func")).casefold(), 0.0)
    return min(max(value * multiplier, low), high) + offset


def prop_placement(row: dict, radians: bool = False) -> Optional[FlexbodyPlacement]:
    ref, xp, yp = (_vec(row.get(key)) for key in ("refPos", "xPos", "yPos"))
    if ref is None or xp is None or yp is None:
        return None
    frame = node_frame(ref, xp, yp)
    if frame is None:
        return None
    share = _rest_share(row)

    def angles(key):
        value = _vec(row.get(key), (0.0, 0.0, 0.0))
        return _degrees(value) if radians else value

    turned = np.asarray(angles("rotation"), dtype=float) * share
    turn = _ordered_rotation(turned, "yzx")
    if _vec(row.get("baseRotationGlobal")) is not None:
        rotation = _ordered_rotation(angles("baseRotationGlobal"), "xzy", (-1.0, -1.0, -1.0)) @ turn
    else:
        rotation = (frame @ _PROP_AXES
                    @ _ordered_rotation(angles("baseRotation"), "yzx", (1.0, -1.0, 1.0)) @ turn)

    ref, xp, yp = (np.asarray(v, dtype=float) for v in (ref, xp, yp))
    x, y, z = xp - ref, yp - ref, -frame[:, 2]
    along = np.column_stack([x, y, z])
    unit = np.column_stack([x / np.linalg.norm(x), y / np.linalg.norm(y), z])
    from_node = False
    base = _vec(row.get("baseTranslationGlobal"))
    if base is not None:
        position = np.asarray(base, dtype=float)
    elif _vec(row.get("baseTranslation")) is not None:
        position = ref + unit @ np.asarray(_vec(row.get("baseTranslation")), dtype=float)
    else:
        position, from_node = np.zeros(3), True
    moved = _vec(row.get("translationGlobal"))
    if moved is not None:
        position = position + share * np.asarray(moved, dtype=float)
    else:
        moved = np.asarray(_vec(row.get("translation"), (0.0, 0.0, 0.0)), dtype=float)
        position = position + share * ((unit if row.get("translationUseMeters") else along) @ moved)
    position = position + unit @ np.asarray(
        _vec(row.get("translationOffset"), (0.0, 0.0, 0.0)), dtype=float)
    return FlexbodyPlacement(
        tuple(float(v) for v in position),
        euler_from_matrix(rotation),
        (1.0, 1.0, 1.0),
        is_prop=True,
        node_local=True,
        node_local_rotation=True,
        from_node_origin=from_node,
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
        node_local=True,
        node_local_rotation=True,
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
        position = _vec(row.get("pos"), (0.0, 0.0, 0.0))
        rotation = _vec(row.get("rot"), (0.0, 0.0, 0.0))
        scale = _vec(row.get("scale"))
        placement = FlexbodyPlacement(
            position, rotation, scale or (1.0, 1.0, 1.0),
            transformed=scale is not None or any(position) or any(rotation),
        )
        out.flex.setdefault(row["mesh"], []).append(placement)
    for row in prop_rows if isinstance(prop_rows, list) else []:
        if not isinstance(row, dict) or not isinstance(row.get("mesh"), str):
            continue
        out.prop_rows += 1
        placement = live_prop_placement(row.get("liveMatrix")) if row.get("liveMatrix") else None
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
        not placement.is_prop and not placement.transformed
        and all(abs(v) < _EPS for v in placement.position)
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
        if (len(out.get(node, ())) == len(placements)
                and all(p.is_prop and not p.game_exact for p in placements)):
            continue
        out[node] = tuple(placements)
        moved.add(node)
    return out, moved
