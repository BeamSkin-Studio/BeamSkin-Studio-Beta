from __future__ import annotations

import math

import numpy as np

TEX_CAP_NORMAL = 2048
TEX_CAP_FULL = 16384

DEFAULT_YAW = 215.0
DEFAULT_PITCH = 14.0

_SOFTWARE_MARKERS = (
    "llvmpipe", "softpipe", "swrast", "software", "gdi generic",
    "basic render", "swiftshader", "warp", "lavapipe", "microsoft basic",
)


def pot(value: int, cap: int = TEX_CAP_NORMAL) -> int:
    return min(cap, 1 << max(0, (max(1, value) - 1).bit_length()))


def fit_texture_size(width: int, height: int, cap: int) -> tuple[int, int]:
    width, height, cap = max(1, int(width)), max(1, int(height)), max(1, int(cap))
    scale = min(1.0, cap / max(width, height))
    return max(1, round(width * scale)), max(1, round(height * scale))


def looks_like_software(renderer_name: str) -> bool:
    low = (renderer_name or "").lower()
    return any(m in low for m in _SOFTWARE_MARKERS)


def group_bounds(model) -> list[tuple[np.ndarray, np.ndarray]]:
    nan = np.full(3, np.nan)
    out = [(nan, nan)] * len(model.groups)
    drawn = [(i, g.first, g.first + g.count) for i, g in enumerate(model.groups) if g.count > 0]
    known = lows = highs = np.empty(0)
    if drawn and all(a[2] == b[1] for a, b in zip(drawn, drawn[1:])):
        start = drawn[0][1]
        columns = model.vertices[start:drawn[-1][2], :3].T
        at = np.array([first for _i, first, _end in drawn]) - start
        lows = np.stack([np.minimum.reduceat(column, at) for column in columns], axis=1)
        highs = np.stack([np.maximum.reduceat(column, at) for column in columns], axis=1)
        known = np.isfinite(lows).all(axis=1) & np.isfinite(highs).all(axis=1)
    for k, (i, first, end) in enumerate(drawn):
        if len(known) and known[k]:
            out[i] = lows[k], highs[k]
            continue
        pos = model.vertices[first:end, :3]
        pos = pos[np.isfinite(pos).all(axis=1)]
        if pos.shape[0]:
            out[i] = pos.min(axis=0), pos.max(axis=0)
    return out


def log_render_groups(model, visible: set[str], ranges, bounds, renderer: str) -> None:
    if model is None:
        return
    selected = [
        (group, bound)
        for group, bound in zip(model.groups, bounds)
        if group.name in visible
    ]
    draw_vertices = sum(item[1] for item in ranges)
    print(
        f"[DEBUG] model preview renderer input ({renderer}): "
        f"groups={len(selected)} ranges={len(ranges)} vertices={draw_vertices}"
    )

    wheel_tokens = ("wheel", "rim", "tire", "tyre", "hubcap", "lugnuts")
    grouped = {}
    for group, (lo, hi) in selected:
        label = f"{group.name} {group.node} {group.material}".casefold()
        if "fifthwheel" in label:
            continue
        if not any(token in label for token in wheel_tokens):
            continue
        key = (group.source, group.node, group.material)
        center = (lo + hi) / 2.0
        grouped.setdefault(key, []).append(
            (group.name, tuple(float(value) for value in center))
        )

    if not grouped:
        print(f"[DEBUG] model preview renderer input ({renderer}): no wheel-like groups selected")
        return
    for (source, node, material), instances in sorted(grouped.items()):
        centers = ", ".join(
            f"{name!r}=({center[0]:.4f},{center[1]:.4f},{center[2]:.4f})"
            for name, center in instances
        )
        print(
            f"[DEBUG] model preview renderer group ({renderer}): "
            f"source={source!r} node={node!r} material={material!r} "
            f"instances={len(instances)} groups/centers=[{centers}]"
        )


MODE_GLASS = 0
MODE_SKIN = 1
MODE_PLAIN = 2
MODE_SURFACE = 3


def build_ranges(model, visible: set[str], unskinned: set[str],
                 plain: set[str] | frozenset = frozenset(),
                 skin_groups: set[str] | frozenset | None = None,
                 surface: set[str] | frozenset = frozenset()) -> list[tuple[int, int, int]]:
    ranges: list[tuple[int, int, int]] = []
    if model is None:
        return ranges
    cur = None
    for g in model.groups:
        if g.name not in visible:
            if cur is not None:
                ranges.append((cur[0], cur[1] - cur[0], cur[2]))
                cur = None
            continue
        if g.name in unskinned:
            mode = MODE_GLASS
        elif g.name in surface:
            mode = MODE_SURFACE
        elif g.name in plain:
            mode = MODE_PLAIN
        elif skin_groups is not None and g.name not in skin_groups:
            mode = MODE_PLAIN
        else:
            mode = MODE_SKIN
        if cur is not None and g.first == cur[1] and cur[2] == mode:
            cur[1] = g.first + g.count
        else:
            if cur is not None:
                ranges.append((cur[0], cur[1] - cur[0], cur[2]))
            cur = [g.first, g.first + g.count, mode]
    if cur is not None:
        ranges.append((cur[0], cur[1] - cur[0], cur[2]))
    return ranges


def build_surface_ranges(model, visible: set[str], unskinned: set[str],
                         assignments: dict[str, str]) -> dict[str, list[tuple[int, int]]]:
    out: dict[str, list[tuple[int, int]]] = {}
    if model is None or not assignments:
        return out
    cur = None

    def flush():
        if cur is not None:
            out.setdefault(cur[0], []).append((cur[1], cur[2] - cur[1]))

    for g in model.groups:
        key = assignments.get(g.name) if g.name in visible and g.name not in unskinned else None
        if key is None:
            flush()
            cur = None
        elif cur is not None and cur[0] == key and g.first == cur[2]:
            cur[2] = g.first + g.count
        else:
            flush()
            cur = [key, g.first, g.first + g.count]
    flush()
    return out


def build_surface_groups(model, visible: set[str], unskinned: set[str],
                         assignments: dict[str, str]) -> dict[str, list[tuple[str, int, int]]]:
    out: dict[str, list[tuple[str, int, int]]] = {}
    if model is None or not assignments:
        return out
    for group in model.groups:
        key = assignments.get(group.name) if group.name in visible and group.name not in unskinned else None
        if key is not None:
            out.setdefault(key, []).append((group.name, group.first, group.count))
    return out


def surface_material_mode(material) -> str:
    if bool(getattr(material, "translucent", False)):
        return "blend"
    if bool(getattr(material, "alpha_test", False)):
        return "alpha_test"
    return "opaque"


def _median(rows: np.ndarray) -> np.ndarray:
    ordered, half = np.sort(rows, axis=0), len(rows) // 2
    return ordered[half] if len(rows) % 2 else (ordered[half - 1] + ordered[half]) / 2.0


def _fit_box(model, bounds, visible: set[str]):
    if model is None:
        return None
    lows, highs = [], []
    for g, (lo, hi) in zip(model.groups, bounds):
        if g.name in visible and np.isfinite(lo).all() and np.isfinite(hi).all():
            lows.append(lo)
            highs.append(hi)
    if not lows:
        return None
    lows, highs = np.array(lows), np.array(highs)
    centers = (lows + highs) / 2.0
    dist = np.linalg.norm(centers - _median(centers), axis=1)
    keep = dist <= max(float(np.percentile(dist, 90)) * 3.0, 1e-6)
    return lows[keep].min(axis=0), highs[keep].max(axis=0), int(keep.sum()), len(keep)


def fit_box(model, bounds, visible: set[str]):
    box = _fit_box(model, bounds, visible)
    return None if box is None else (box[0], box[1])


def orbit_rotation(yaw: float, pitch: float) -> np.ndarray:
    a, b = math.radians(pitch), math.radians(yaw)
    ca, sa, cb, sb = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
    rx = np.array([[1.0, 0.0, 0.0], [0.0, ca, -sa], [0.0, sa, ca]])
    ry = np.array([[cb, 0.0, sb], [0.0, 1.0, 0.0], [-sb, 0.0, cb]])
    return rx @ ry


def frame_box(low, high, yaw: float, pitch: float, aspect: float,
              fov_deg: float = 44.0, fill: float = 0.86):
    low, high = np.asarray(low, dtype=np.float64), np.asarray(high, dtype=np.float64)
    corners = np.array([[x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1])
                        for z in (low[2], high[2])])
    rot = orbit_rotation(yaw, pitch)
    ty = math.tan(math.radians(fov_deg) / 2.0) * fill
    tx = ty * max(aspect, 1e-3)
    target = (low + high) / 2.0
    distance = 1.0
    for _ in range(6):
        q = (corners - target) @ rot.T
        distance = float(np.max(np.maximum(q[:, 2] + np.abs(q[:, 0]) / tx,
                                           q[:, 2] + np.abs(q[:, 1]) / ty)))
        depth = np.maximum(distance - q[:, 2], 1e-6)
        sx, sy = q[:, 0] / depth, q[:, 1] / depth
        cx, cy = (sx.max() + sx.min()) / 2.0, (sy.max() + sy.min()) / 2.0
        if abs(cx) < 1e-4 * tx and abs(cy) < 1e-4 * ty:
            break
        target = target + rot[0] * (cx * distance) + rot[1] * (cy * distance)
    return target, distance


def compute_fit(model, bounds, visible: set[str]):
    box = _fit_box(model, bounds, visible)
    if box is None:
        return None
    lo, hi, kept, total = box
    center = (lo + hi) / 2.0
    radius = max(0.05, float(np.linalg.norm(hi - lo)) / 2.0)
    distance = radius / math.sin(math.radians(22.0)) * 1.05
    return center, radius, distance, hi - lo, kept, total
