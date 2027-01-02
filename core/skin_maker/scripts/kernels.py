from __future__ import annotations

import math
from typing import Callable

import numpy as np

from core.skin_maker import plugin_api as api
from core.skin_maker.adjustments import from_linear, to_linear
from core.skin_maker.effects import _convolved
from core.skin_maker.filters import _spline
from core.skin_maker.scripts.raster import (_ROWS, Drawable, ScriptError, _premul, _unpremul, blurred, floats, grey, resized, whole)
from core.skin_maker.work import run_all

_MOST = 8192 * 8192


def all_of(d: Drawable) -> np.ndarray:
    if d.width * d.height > _MOST:
        raise ScriptError("This layer is too large for that filter. Use a smaller one, or a smaller picture.")
    d.image.world.look()
    return d.read()


def rows_of(d: Drawable, make: Callable) -> np.ndarray:
    out = np.empty((d.height, d.width, 4), np.float32)

    def some(top):
        rows = slice(top, min(d.height, top + _ROWS))
        out[rows] = make(rows)
    run_all(some, range(0, d.height, _ROWS), cancelled=d.image.world.cancelled)
    d.image.world.look()
    return out


def grid(d: Drawable, rows: slice) -> tuple:
    y, x = np.mgrid[rows.start:rows.stop, 0:d.width].astype(np.float32)
    return x, y


def _inside(v: np.ndarray, size: int, edge: str) -> np.ndarray:
    if edge == "wrap":
        return v % size
    if edge == "mirror":
        v = v % (2 * size)
        return np.where(v >= size, 2 * size - 1 - v, v)
    return np.clip(v, 0, size - 1)


def sampled(f: np.ndarray, x: np.ndarray, y: np.ndarray, edge: str = "smear", smooth: bool = True) -> np.ndarray:
    h, w = f.shape[:2]
    x, y = (np.clip(np.nan_to_num(v, nan=-1e7, posinf=1e7, neginf=-1e7), -1e7, 1e7) for v in (x, y))
    if not smooth:
        x, y = np.floor(x + 0.5), np.floor(y + 0.5)
    x0, y0 = np.floor(x), np.floor(y)
    fx, fy = (x - x0)[..., None].astype(np.float32), (y - y0)[..., None].astype(np.float32)
    x0, y0 = x0.astype(np.int64), y0.astype(np.int64)

    def at(ix, iy):
        out = f[_inside(iy, h, edge), _inside(ix, w, edge)]
        return out * ((ix >= 0) & (ix < w) & (iy >= 0) & (iy < h))[..., None] if edge == "none" else out
    if not smooth:
        return at(x0, y0)
    upper = at(x0, y0) * (1 - fx) + at(x0 + 1, y0) * fx
    return upper * (1 - fy) + (at(x0, y0 + 1) * (1 - fx) + at(x0 + 1, y0 + 1) * fx) * fy


def remapped(d: Drawable, way: Callable, edge: str = "smear", smooth: bool = True) -> None:
    f = _premul(all_of(d))
    d.put(rows_of(d, lambda rows: _unpremul(sampled(f, *way(*grid(d, rows)), edge, smooth))))


def convolved(f: np.ndarray, kernel: np.ndarray, edge: str = "smear") -> np.ndarray:
    planes = f[..., None] if f.ndim == 2 else f
    ky, kx = kernel.shape[0] // 2, kernel.shape[1] // 2
    way = {"wrap": "wrap", "mirror": "symmetric", "none": "constant"}.get(edge, "edge")
    padded = np.pad(planes, ((ky, ky), (kx, kx), (0, 0)), way)
    if kernel.size <= 49:
        out = np.zeros(planes.shape, np.float32)
        h, w = planes.shape[:2]
        for j in range(kernel.shape[0]):
            for i in range(kernel.shape[1]):
                if kernel[j, i]:
                    out += padded[j:j + h, i:i + w] * np.float32(kernel[j, i])
    else:
        out = _convolved(padded, kernel[::-1, ::-1].astype(np.float32))
        if out.shape[:2] == padded.shape[:2]:
            out = out[ky:ky + planes.shape[0], kx:kx + planes.shape[1]]
    return out[..., 0] if f.ndim == 2 else out


def gauss(d: Drawable, across: float, down: float, edge: str = "smear") -> None:
    if across <= 0.01 and down <= 0.01:
        return
    f = all_of(d)
    planes = _premul(f)
    far = math.ceil(3 * max(across, down)) if edge in ("wrap", "none") else 0
    if far:
        far = min(far, d.height, d.width)
        planes = np.pad(planes, ((far, far), (far, far), (0, 0)), "wrap" if edge == "wrap" else "constant")
    made = [None] * 4

    def one(i):
        made[i] = blurred(planes[..., i], across, down)
    run_all(one, range(4), cancelled=d.image.world.cancelled)
    out = np.stack(made, -1)
    d.put(_unpremul(out[far:out.shape[0] - far, far:out.shape[1] - far] if far else out))


def deviation(radius: float) -> float:
    return math.sqrt(-(abs(radius) + 1) ** 2 / (2 * math.log(1 / 255))) if radius > 0 else 0.0


def selective_gauss(d: Drawable, radius: float, most: float) -> None:
    d.filtered("surface_blur", radius=min(100, max(1, radius)), threshold=int(min(100, max(1, round(most * 100)))))


def motion(d: Drawable, kind: str, length: float, angle: float, middle: tuple = None, inward: bool = True) -> None:
    f = _premul(all_of(d))
    cx, cy = middle or (d.width / 2, d.height / 2)
    steps = max(2, min(96, math.ceil(abs(length if kind != "radial" else math.radians(angle) * max(d.width, d.height) / 2)) + 1))
    shares = (np.arange(steps) + 0.5) / steps if kind != "linear" else np.arange(steps) / (steps - 1)

    def make(rows):
        x, y = grid(d, rows)
        total = np.zeros((*x.shape, 4), np.float32)
        for t in shares:
            if kind == "radial":
                turn = math.radians(angle) * (t - 0.5)
                px, py = x - cx, y - cy
                total += sampled(f, cx + px * math.cos(turn) - py * math.sin(turn), cy + px * math.sin(turn) + py * math.cos(turn))
            elif kind == "zoom":
                share = 1 - t * min(0.95, length / 256)
                total += sampled(f, cx + (x - cx) * share, cy + (y - cy) * share)
            else:
                turn = math.radians(angle)
                total += sampled(f, x + math.cos(turn) * length * (t - 0.5), y + math.sin(turn) * length * (t - 0.5))
        return _unpremul(total / steps)
    d.put(rows_of(d, make))


def mosaic_blocks(d: Drawable, width: int, height: int) -> None:
    width, height = max(1, int(width)), max(1, int(height))
    f = _premul(all_of(d))
    rows, columns = np.arange(0, d.height, height), np.arange(0, d.width, width)
    sums = np.add.reduceat(np.add.reduceat(f, rows, 0, dtype=np.float64), columns, 1)
    counts = np.diff(np.append(rows, d.height))[:, None] * np.diff(np.append(columns, d.width))[None]
    means = (sums / counts[..., None]).astype(np.float32)
    d.put(_unpremul(means[np.arange(d.height)[:, None] // height, np.arange(d.width)[None] // width]))


def neighbours(d: Drawable, kernel: np.ndarray, divide: float = 1, offset: float = 0, edge: str = "smear", alpha: bool = False, channels: tuple = (True, True, True)) -> None:
    f = all_of(d)
    made = convolved(f, np.asarray(kernel, np.float32), edge) / (divide or 1) + offset
    out = f.copy()
    for i in range(4 if alpha else 3):
        if i > 2 or channels[i]:
            out[..., i] = np.clip(made[..., i], 0, 1)
    d.put(out)


_SOBEL = np.array([[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]], np.float32)


def edges(d: Drawable, amount: float = 1, edge: str = "smear", way: str = "sobel", across: bool = True, down: bool = True, signed: bool = False) -> None:
    f = all_of(d)
    rgb = f[..., :3]
    if way == "laplace":
        made = np.abs(convolved(rgb, np.array([[1, 1, 1], [1, -8, 1], [1, 1, 1]]), edge)) / 2 * amount
    elif way == "gradient":
        made = np.maximum(np.abs(convolved(rgb, np.array([[0, 0, 0], [0, -1, 1], [0, 0, 0]]), edge)),
                          np.abs(convolved(rgb, np.array([[0, 0, 0], [0, -1, 0], [0, 1, 0]]), edge))) * amount * 2
    else:
        kernel = _SOBEL if way != "prewitt" else np.sign(_SOBEL)
        gx = convolved(rgb, kernel, edge) if across else 0
        gy = convolved(rgb, kernel.T, edge) if down else 0
        made = np.hypot(gx, gy) * amount if across and down else (0.5 + (gx + gy) / 8 if signed else np.abs(gx + gy) * amount)
    d.put(np.concatenate([np.clip(made, 0, 1), f[..., 3:]], -1))


def two_gauss(d: Drawable, inner: float, outer: float, normalize: bool, invert: bool) -> None:
    f = all_of(d)
    made = np.stack([blurred(f[..., i], outer, outer) - blurred(f[..., i], inner, inner) for i in range(3)], -1)
    made = np.maximum(-made, 0)
    if normalize:
        made = made / max(1e-6, float(made.max()))
    d.put(np.concatenate([1 - made if invert else made, f[..., 3:]], -1))


def neon(d: Drawable, radius: float, amount: float) -> None:
    f = all_of(d)
    s = max(0.3, radius / 3)
    parts = []
    for i in range(3):
        plane = blurred(f[..., i], s, s)
        gy, gx = np.gradient(plane)
        parts.append(np.hypot(gx, gy) * s * 4 * (1 + amount))
    d.put(np.concatenate([np.clip(np.stack(parts, -1), 0, 1), f[..., 3:]], -1))


def _normal_light(height: np.ndarray, azimuth: float, elevation: float, depth: float, edge: str = "smear") -> np.ndarray:
    az, el = math.radians(azimuth), math.radians(elevation)
    lx, ly, lz = math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)
    nx = convolved(height, np.array([[1, 0, -1]] * 3), edge)
    ny = convolved(height, np.array([[-1, -1, -1], [0, 0, 0], [1, 1, 1]]), edge)
    nz = 6.0 / max(1e-3, depth) / 255 * 2
    return np.clip((nx * lx + ny * ly + nz * lz) / np.sqrt(nx * nx + ny * ny + nz * nz), 0, 1)


def emboss(d: Drawable, azimuth: float, elevation: float, depth: float, bump: bool) -> None:
    f = all_of(d)
    light = _normal_light(grey(f) * f[..., 3], azimuth, elevation, max(1, depth) / 4)[..., None]
    d.put(np.concatenate([f[..., :3] * np.minimum(1, light / max(1e-3, math.sin(math.radians(elevation)))) if bump else np.repeat(light, 3, -1), f[..., 3:]], -1))


def bump_map(d: Drawable, bumps: Drawable, azimuth: float, elevation: float, depth: float, dx: int = 0, dy: int = 0, water: float = 0, ambient: float = 0,
             compensate: bool = True, invert: bool = False, form: str = "linear", tiled: bool = False) -> None:
    f, b = all_of(d), all_of(bumps)
    height = grey(b) * b[..., 3] + water * (1 - b[..., 3])
    if form == "spherical":
        height = np.sqrt(np.maximum(0, 1 - (height - 1) ** 2))
    elif form == "sinusoidal":
        height = (np.sin(-math.pi / 2 + math.pi * height) + 1) / 2
    if invert:
        height = 1 - height
    if tiled:
        height = height[(np.arange(d.height) + dy)[:, None] % bumps.height, (np.arange(d.width) + dx)[None] % bumps.width]
    else:
        y, x = np.arange(d.height) + d.y - bumps.y + dy, np.arange(d.width) + d.x - bumps.x + dx
        there = ((y >= 0) & (y < bumps.height))[:, None] & ((x >= 0) & (x < bumps.width))[None]
        height = np.where(there, height[np.clip(y, 0, bumps.height - 1)[:, None], np.clip(x, 0, bumps.width - 1)[None]], water)
    light = _normal_light(height, azimuth, elevation, depth)
    flat = math.sin(math.radians(elevation))
    if compensate:
        light = np.where(light <= flat, light / max(1e-3, flat), 1 + (light - flat) / max(1e-3, 1 - flat))
        light = light[..., None]
        color = np.where(light <= 1, f[..., :3] * light, f[..., :3] + (1 - f[..., :3]) * (light - 1))
        color = color * (1 - ambient) + f[..., :3] * ambient
    else:
        color = f[..., :3] * (light[..., None] * (1 - ambient) + ambient)
    d.put(np.concatenate([np.clip(color, 0, 1), f[..., 3:]], -1))


def drop_shadow(alpha: np.ndarray, blur: float) -> np.ndarray:
    return np.clip(blurred(alpha, blur, blur), 0, 1) if blur > 0.01 else alpha


def displaced(d: Drawable, map_x: Drawable, map_y: Drawable, by_x: float, by_y: float, edge: str, polar: bool = False, scaled: bool = False) -> None:
    def plane(m):
        f = all_of(m)
        v = (grey(f) * f[..., 3] + 0.5 * (1 - f[..., 3])) * 2 - 1
        if v.shape == (d.height, d.width) and (m.x, m.y) == (d.x, d.y):
            return v
        if scaled:
            return floats(resized(whole(v / 2 + 0.5, np.uint16), d.width, d.height, "linear")) * 2 - 1
        y, x = np.arange(d.height) + d.y - m.y, np.arange(d.width) + d.x - m.x
        there = ((y >= 0) & (y < m.height))[:, None] & ((x >= 0) & (x < m.width))[None]
        return np.where(there, v[np.clip(y, 0, m.height - 1)[:, None], np.clip(x, 0, m.width - 1)[None]], 0)
    vx = plane(map_x) if by_x and map_x is not None else None
    vy = (vx if map_y is map_x and vx is not None else plane(map_y)) if by_y and map_y is not None else None

    def way(x, y):
        rows = slice(int(y[0, 0]), int(y[-1, 0]) + 1)
        a, b = (v[rows] * by if v is not None else 0 for v, by in ((vx, by_x), (vy, by_y)))
        if not polar:
            return x + a, y + b
        px, py = x - d.width / 2, y - d.height / 2
        far, turn = np.hypot(px, py) + a, np.arctan2(py, px) + np.radians(b)
        return d.width / 2 + far * np.cos(turn), d.height / 2 + far * np.sin(turn)
    remapped(d, way, edge)


def waves(d: Drawable, amplitude: float, phase: float, wavelength: float, reflect: bool = False, edge: str = "smear") -> None:
    cx, cy = d.width / 2, d.height / 2

    def way(x, y):
        sx, sy = (d.height / d.width, 1) if d.width > d.height else (1, d.width / d.height) if d.height > d.width else (1, 1)
        dx, dy = (x - cx) * sx, (y - cy) * sy
        far = np.maximum(1e-6, np.hypot(dx, dy))
        by = amplitude * np.sin(2 * math.pi * far / max(0.1, wavelength) + phase) if not reflect else amplitude * np.sin(far / max(0.1, wavelength / 2 / math.pi) + phase) / far
        return ((dx + by * dx / far) / sx + cx, (dy + by * dy / far) / sy + cy) if not reflect else ((by + 1) * dx / sx + cx, (by + 1) * dy / sy + cy)
    remapped(d, way, edge)


def whirl_pinch(d: Drawable, whirl: float, pinch: float, radius: float) -> None:
    cx, cy = d.width / 2, d.height / 2
    sx, sy = (1, d.width / d.height) if d.width > d.height else (d.height / d.width, 1)
    most = (max(cx, cy) ** 2) * radius

    def way(x, y):
        dx, dy = (x - cx) * sx, (y - cy) * sy
        far = dx * dx + dy * dy
        inside = (far < most) & (far > 0)
        t = np.sqrt(np.minimum(1, far / max(1e-6, most)))
        bent = np.where(inside, np.sin(math.pi / 2 * np.maximum(t, 1e-6)) ** -pinch, 1)
        dx, dy = dx * bent, dy * bent
        turn = np.where(inside, math.radians(whirl) * (1 - t) ** 2, 0)
        return (np.cos(turn) * dx - np.sin(turn) * dy) / sx + cx, (np.sin(turn) * dx + np.cos(turn) * dy) / sy + cy
    remapped(d, way, "smear")


def ripple(d: Drawable, period: float, amplitude: float, vertical: bool, edge: str, triangle: bool, smooth: bool = True, phase: float = 0) -> None:
    def way(x, y):
        t = (y if not vertical else x) / max(1e-3, period) + phase
        by = amplitude * (4 * np.abs(t % 1 - 0.5) - 1 if triangle else np.sin(2 * math.pi * t))
        return (x + by, y) if not vertical else (x, y + by)
    remapped(d, way, edge, smooth)


def polar(d: Drawable, circle: float, offset: float, back: bool, top: bool, to_polar: bool) -> None:
    w, h = d.width, d.height
    cx, cy, angle = w / 2, h / 2, math.radians(offset)
    share = circle / 100

    def way(x, y):
        if to_polar:
            dx, dy = x - cx, y - cy
            turn = (np.arctan2(dx, -dy) - angle) % (2 * math.pi)
            far = np.hypot(dx, dy)
            with np.errstate(divide="ignore", invalid="ignore"):
                edge = np.minimum(np.where(dx != 0, cx / np.abs(dx), np.inf), np.where(dy != 0, cy / np.abs(dy), np.inf)) * far
            full = np.maximum(1e-6, edge * (1 - share) + min(cx, cy) * share)
            t = far / full
            u = turn / (2 * math.pi)
            return (1 - u if back else u) * (w - 1), np.where(t > 1, -1e6, (t if top else 1 - t) * (h - 1))
        u, t = x / max(1, w - 1), y / max(1, h - 1)
        turn = (1 - u if back else u) * 2 * math.pi + angle
        t = t if top else 1 - t
        sx, sy = np.sin(turn), -np.cos(turn)
        with np.errstate(divide="ignore"):
            edge = np.minimum(np.where(np.abs(sx) > 1e-9, cx / np.maximum(np.abs(sx), 1e-9), np.inf), np.where(np.abs(sy) > 1e-9, cy / np.maximum(np.abs(sy), 1e-9), np.inf))
        full = edge * (1 - share) + min(cx, cy) * share
        return cx + sx * full * t, cy + sy * full * t
    remapped(d, way, "none" if to_polar else "smear")


def lens(d: Drawable, main: float, edge: float, zoom: float, x_shift: float, y_shift: float, brighten: float) -> None:
    w, h = d.width, d.height
    cx, cy = w * (100 + x_shift) / 200, h * (100 + y_shift) / 200
    norm = 4 / (w * w + h * h)
    a, b, scale, light = main / 200, edge / 200, 2 ** (-zoom / 100), -brighten / 10
    f = _premul(all_of(d))

    def make(rows):
        x, y = grid(d, rows)
        dx, dy = x - cx, y - cy
        far = (dx * dx + dy * dy) * norm
        m = scale * (1 + far * a + far * far * b)
        out = _unpremul(sampled(f, cx + dx * m, cy + dy * m, "none"))
        out[..., :3] = np.clip(out[..., :3] * (1 + (m - 1)[..., None] * light), 0, 1)
        return out
    d.put(rows_of(d, make))


def shifted(d: Drawable, amount: float, vertical: bool, edge: str, seed: int) -> None:
    by = (np.random.default_rng(seed).random(d.width if vertical else d.height, np.float32) - 0.5) * amount
    remapped(d, lambda x, y: (x, y + by[x.astype(int)]) if vertical else (x + by[y.astype(int)], y), edge, False)


def spread(d: Drawable, across: float, down: float, seed: int) -> None:
    def way(x, y):
        turn, far = api.random(x, y, seed) * 2 * math.pi, api.random(x, y, seed + 1) - 0.5
        return x + np.cos(turn) * far * across * 2, y + np.sin(turn) * far * down * 2
    remapped(d, way, "mirror", False)


def bent(d: Drawable, upper: Callable, lower: Callable) -> None:
    def way(x, y):
        a, b = upper(x / max(1, d.width - 1)), lower(x / max(1, d.width - 1)) + d.height - 1
        return x, (y - a) / np.maximum(1e-3, b - a) * (d.height - 1)
    remapped(d, way, "none")


def seamless(d: Drawable) -> None:
    f = all_of(d)
    other = np.roll(f, (d.height // 2, d.width // 2), (0, 1))
    y, x = (np.abs((np.arange(n) + 0.5) / n * 2 - 1) for n in (d.height, d.width))
    far = np.maximum(y[:, None], x[None])
    near = np.minimum(1 - y[:, None], 1 - x[None])
    off = np.minimum(y[:, None], x[None])
    weight = np.where(far >= 1, 0, near / np.maximum(1e-6, near + off))[..., None].astype(np.float32)
    d.put(_unpremul(_premul(f) * weight + _premul(other) * (1 - weight)), True)


def tiles(d: Drawable, each: int) -> None:
    f = _premul(all_of(d))
    remapped(d, lambda x, y: ((x * each + (each - 1) / 2) % d.width, (y * each + (each - 1) / 2) % d.height), "wrap") if each <= 2 else \
        d.put(_tiled(f, each))


def _tiled(f: np.ndarray, each: int) -> np.ndarray:
    h, w = f.shape[:2]
    small = floats(resized(whole(_unpremul(f), np.uint16), max(1, w // each), max(1, h // each)))
    return small[(np.arange(h) % small.shape[0])[:, None], (np.arange(w) % small.shape[1])[None]]


def noise_rgb(d: Drawable, amounts: tuple, linked: bool = False, correlated: bool = False, seed: int = 0, gaussian: bool = True, alpha: bool = True) -> None:
    def make(f, rows):
        x, y = grid(d, rows)
        values = []
        for i in range(1 if linked else 4):
            a, b = api.random(x, y, seed + 7 * i), api.random(x, y, seed + 7 * i + 3)
            values.append(np.sqrt(-2 * np.log(np.maximum(a, 1e-7))) * np.cos(2 * math.pi * b) * 0.5 if gaussian else a * 2 - 1)
        for i in range(4 if alpha else 3):
            by = values[0 if linked else i] * amounts[i]
            f[..., i] = np.clip(f[..., i] + (f[..., i] * by * 2 if correlated else by), 0, 1)
        return f
    d.change(make)


def noise_hsv(d: Drawable, hold: int, hue: float, saturation: float, value: float, seed: int = 0) -> None:
    def make(f, rows):
        x, y = grid(d, rows)
        hsv = api.to_hsv(f)

        def chance(i):
            out = np.ones(x.shape, np.float32)
            for j in range(max(1, int(hold))):
                out = np.minimum(out, api.random(x, y, seed + 31 * i + j))
            return out * np.where(api.random(x, y, seed + 31 * i + 17) < 0.5, -1, 1)
        grey_ = hsv[..., 1] == 0
        hsv[..., 0] = np.where(grey_, api.random(x, y, seed + 5), hsv[..., 0] + chance(0) * hue / 360) % 1
        hsv[..., 1] = np.clip(hsv[..., 1] + chance(1) * saturation, 0, 1)
        hsv[..., 2] = np.clip(hsv[..., 2] + chance(2) * value, 0, 1)
        return np.concatenate([api.from_hsv(hsv)[..., :3], f[..., 3:]], -1)
    d.change(make)


def noise_random(d: Drawable, way: str, share: float, repeat: int, seed: int) -> None:
    for turn in range(max(1, int(repeat))):
        f = all_of(d)

        def make(rows, turn=turn):
            x, y = grid(d, rows)
            s = seed + 97 * turn
            hit = (api.random(x, y, s) * 100 < share)[..., None]
            if way == "hurl":
                new = np.stack([api.random(x, y, s + i) for i in range(1, 4)] + [f[rows][..., 3]], -1)
            else:
                by = np.floor(api.random(x, y, s + 1) * 9) if way == "pick" else np.where(api.random(x, y, s + 1) < 0.8, 1, np.where(api.random(x, y, s + 2) < 0.5, 0, 2))
                new = f[np.clip(y + by // 3 - 1, 0, d.height - 1).astype(int), np.clip(x + by % 3 - 1, 0, d.width - 1).astype(int)]
            return np.where(hit, new, f[rows])
        d.put(rows_of(d, make))


def solid_noise(d: Drawable, tileable: bool, turbulent: bool, seed: int, detail: int, across: float, down: float) -> None:
    def make(_f, rows):
        x, y = grid(d, rows)
        u, v = x / d.width * max(0.1, across), y / d.height * max(0.1, down)
        if turbulent:
            total = sum(np.abs(_tile_noise(u * 2 ** i, v * 2 ** i, seed + i, tileable and (round(across) or 1) * 2 ** i, (round(down) or 1) * 2 ** i) - 0.5) * 2 / 2 ** i for i in range(detail + 1))
            value = np.clip(total / 1.2, 0, 1)
        else:
            total = sum((_tile_noise(u * 2 ** i, v * 2 ** i, seed + i, tileable and (round(across) or 1) * 2 ** i, (round(down) or 1) * 2 ** i) - 0.5) / 2 ** i for i in range(detail + 1))
            value = np.clip(total + 0.5, 0, 1)
        return np.stack([value, value, value, np.ones_like(value)], -1)
    d.change(make)


def _tile_noise(u, v, seed, around_u, around_v):
    x0, y0 = np.floor(u), np.floor(v)
    fx, fy = u - x0, v - y0
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)

    def at(dx, dy):
        a, b = x0 + dx, y0 + dy
        return api.random(a % around_u if around_u else a, b % around_v if around_u else b, seed)
    upper = at(0, 0) * (1 - fx) + at(1, 0) * fx
    return upper * (1 - fy) + (at(0, 1) * (1 - fx) + at(1, 1) * fx) * fy


def plasma(d: Drawable, seed: int, turbulence: float) -> None:
    size = max(d.width, d.height)

    def make(f, rows):
        x, y = grid(d, rows)
        rough = min(0.95, 0.35 + 0.1 * turbulence)
        planes = [np.clip((api.noise(x, y, size * 0.7, seed + 1000 * i, 10, rough) - 0.5) * 2 + 0.5, 0, 1) for i in range(3)]
        return np.stack([*planes, f[..., 3]], -1)
    d.change(make)


def through_table(d: Drawable, table: Callable, channels: str = "rgb") -> None:
    at = np.linspace(0, 1, 4096, dtype=np.float32)
    values = np.clip(table(at), 0, 1).astype(np.float32)

    def make(f, _rows):
        for i, name in enumerate("rgba"):
            if name in channels or name != "a" and ("v" in channels or d.px.ndim == 2):
                f[..., i] = np.interp(f[..., i], at, values)
        return f
    d.change(make)


def curve(points: list) -> Callable:
    points = sorted({min(1.0, max(0.0, float(x))): float(y) for x, y in points}.items())
    if len(points) == 1:
        points = [(0.0, points[0][1]), (1.0, points[0][1])]
    x, y = zip(*points)
    if len(points) == 2:
        return lambda at: np.interp(at, x, y)
    return lambda at: np.clip(_spline(np.array(x), np.array(y), np.clip(at, x[0], x[-1])), 0, 1)


def levels(low: float, high: float, gamma: float, out_low: float, out_high: float) -> Callable:
    return lambda at: out_low + np.clip((at - low) / max(1e-6, high - low), 0, 1) ** (1 / max(0.01, gamma)) * (out_high - out_low)


def colorized(d: Drawable, hue: float, saturation: float, lightness: float) -> None:
    color = _hsl_rgb(hue % 360 / 360, saturation / 100)

    def make(f, _rows):
        light = grey(f)
        light = light * (lightness / 100 + 1) if lightness < 0 else light + (1 - light) * lightness / 100
        light = light[..., None]
        f[..., :3] = np.clip(np.where(light < 0.5, color * 2 * light, color + (1 - color) * (2 * light - 1)), 0, 1)
        return f
    d.change(make)


def _hsl_rgb(hue: float, saturation: float) -> np.ndarray:
    return api.from_hsv(np.array([hue, 2 * saturation / (1 + saturation), 0.5 * (1 + saturation)], np.float32)) if saturation > 0 else np.full(3, 0.5, np.float32)


def threshold(d: Drawable, low: float, high: float, channel: str = "v") -> None:
    def make(f, _rows):
        v = f[..., :3].max(-1) if channel == "v" else f[..., "rgba".index(channel)]
        f[..., :3] = ((v >= low - 1e-6) & (v <= high + 1e-6))[..., None]
        return f
    d.change(make)


def desaturated(d: Drawable, way: str) -> None:
    def make(f, _rows):
        rgb = f[..., :3]
        v = {"lightness": lambda: (rgb.max(-1) + rgb.min(-1)) / 2, "average": lambda: rgb.mean(-1), "value": lambda: rgb.max(-1),
             "luminance": lambda: from_linear(grey(to_linear(rgb)))}.get(way, lambda: grey(rgb))()
        f[..., :3] = v[..., None]
        return f
    d.change(make)


def _seen(d: Drawable) -> tuple:
    f = all_of(d)
    mask = f[..., 3] > 0
    chosen = d.chosen()
    if chosen is not None:
        mask &= chosen[..., 0] > 0.5
    return f, f[mask][:, :3] if mask.any() else f.reshape(-1, 4)[:1, :3]


def stretched(d: Drawable, way: str, share: float = 0.0) -> None:
    f, seen = _seen(d)
    if way == "hsv":
        hsv, some = api.to_hsv(f), api.to_hsv(seen)
        for i in (1, 2):
            low, high = float(some[:, i].min()), float(some[:, i].max())
            if high > low:
                hsv[..., i] = np.clip((hsv[..., i] - low) / (high - low), 0, 1)
        d.put(np.concatenate([api.from_hsv(hsv)[..., :3], f[..., 3:]], -1))
        return
    ends = [(np.quantile(seen[:, i], share), np.quantile(seen[:, i], 1 - share)) for i in range(3)]
    if way == "all":
        ends = [(min(e[0] for e in ends), max(e[1] for e in ends))] * 3
    for i, (low, high) in enumerate(ends):
        if high - low > 1e-4:
            f[..., i] = np.clip((f[..., i] - low) / (high - low), 0, 1)
    d.put(f)


def histogram(d: Drawable, channel: str, start: float, end: float) -> tuple:
    f, seen = _seen(d)
    f = f.reshape(-1, 4)
    weight = (f[:, 3] * (d.chosen().reshape(-1) if d.chosen() is not None else 1)) if channel != "a" else np.ones(len(f), np.float32)
    v = {"v": lambda: f[:, :3].max(-1), "l": lambda: grey(f)}.get(channel, lambda: f[:, "rgba".index(channel)])()
    bins = np.bincount(np.clip(np.round(v * 255), 0, 255).astype(int), weight, 256)
    at, total = np.arange(256), bins.sum()
    a, b = (min(255, max(0, round(s * 255))) for s in (start, end))
    part = np.where((at >= a) & (at <= b), bins, 0)
    count = part.sum()
    mean = float((part * at).sum() / count) if count else 0.0
    middle = int(np.searchsorted(np.cumsum(part), count / 2)) if count else 0
    return mean, float(np.sqrt((part * (at - mean) ** 2).sum() / count)) if count else 0.0, float(middle), float(total), float(count), float(count / total) if total else 0.0


def hue_saturation(d: Drawable, which: str, hue: float, light: float, saturation: float, overlap: float = 0) -> None:
    if which == "all":
        d.filtered("hue_saturation", hue=int(round(hue)), saturation=int(round(saturation)), lightness=int(round(light)))
    else:
        d.filtered("hue_saturation", **{f"{which}_h": int(round(hue)), f"{which}_s": int(round(saturation)), f"{which}_l": int(round(light))})


def mapped(d: Drawable, colors: Callable) -> None:
    def make(f, _rows):
        new = colors(grey(f))
        return np.concatenate([new[..., :3], f[..., 3:] * new[..., 3:]], -1)
    d.change(make)


def rotated_colors(d: Drawable, values: dict) -> None:
    def make(f, _rows):
        v = f[..., :3] if values["rgb"] else api.to_hsv(f)[..., :3]
        made = np.stack([(1 + np.sin((v[..., i] * 2 - 1) * values["frequency"][i] * math.pi + math.radians(values["angle"][i]))) / 2 if values["on"][i] else v[..., i] for i in range(3)], -1)
        f[..., :3] = np.clip(made if values["rgb"] else api.from_hsv(made), 0, 1)
        return f
    d.change(make)


def spread_light(d: Drawable, way: str, low: float = 0, high: float = 1, colors: bool = False, rate: float = 1, by_x: int = 1, by_y: int = 1) -> None:
    f = all_of(d)
    best, rank = f.copy(), grey(f)
    lead = rank.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx or dy:
                there = np.pad(f, ((1, 1), (1, 1), (0, 0)), "edge")[1 + dy:1 + dy + d.height, 1 + dx:1 + dx + d.width]
                v = grey(there)
                take = (v > lead if way == "light" else v < lead) & (np.abs(v - rank) >= low) & (np.abs(v - rank) <= high)
                best[take], lead[take] = there[take], v[take]
    d.put(f + (best - f) * rate)


def smoothed_corners(d: Drawable) -> None:
    f = all_of(d)
    p = np.pad(f, ((1, 1), (1, 1), (0, 0)), "edge")
    b, h, left, right, e = p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:], f
    a, c, g, i = p[:-2, :-2], p[:-2, 2:], p[2:, :-2], p[2:, 2:]

    def same(one, two):
        return (one == two).all(-1, keepdims=True)
    worth = ~same(b, h) & ~same(left, right)
    parts = [np.where(worth & same(left, b), left, e),
             np.where(worth & (same(left, b) & ~same(e, c) | same(b, right) & ~same(e, a)), b, e), np.where(worth & same(b, right), right, e),
             np.where(worth & (same(left, b) & ~same(e, g) | same(left, h) & ~same(e, a)), left, e), e,
             np.where(worth & (same(b, right) & ~same(e, i) | same(h, right) & ~same(e, c)), right, e), np.where(worth & same(left, h), left, e),
             np.where(worth & (same(left, h) & ~same(e, i) | same(h, right) & ~same(e, g)), h, e), np.where(worth & same(h, right), right, e)]
    d.put(_unpremul(sum(_premul(part) for part in parts) / 9))


def lines(d: Drawable, across: tuple, down: tuple, crossing: tuple = None) -> None:
    def make(f, rows):
        x, y = grid(d, rows)
        hit_y = (y - across[2]) % max(1, across[1]) < across[0]
        hit_x = (x - down[2]) % max(1, down[1]) < down[0]
        for hit, color in ((hit_y, across[3]), (hit_x, down[3]), *(((hit_x & hit_y, crossing[3]),) if crossing else ())):
            f = np.where(hit[..., None], api.over(np.broadcast_to(np.asarray(color, np.float32), f.shape), f), f)
        return f
    d.change(make)


def checkerboard(d: Drawable, size: float, one: tuple, two: tuple, psychobilly: bool = False) -> None:
    size = max(1, size)

    def make(f, rows):
        x, y = grid(d, rows)
        if psychobilly:
            odd = (np.floor(np.cumsum(np.ones_like(x), 1) / size + np.sin(x / size)) + np.floor(y / size + np.sin(y / size))) % 2
        else:
            odd = (x // size + y // size) % 2
        new = np.where(odd[..., None] > 0, np.asarray(two, np.float32), np.asarray(one, np.float32))
        return new.astype(np.float32)
    d.change(make)


def diffraction(d: Drawable, numbers: list) -> None:
    red, green, blue, rb, gb, bb, r_s, g_s, b_s, bright, scatter, polarization = [float(n) for n in numbers[:12]]

    def make(f, rows):
        x, y = grid(d, rows)
        x, y = x / d.width * 10 - 5, 5 - y / d.height * 10
        out = np.zeros((*x.shape, 3), np.float32)
        t = np.linspace(0, math.pi, 40, dtype=np.float32)
        for i, (freq, bend, sharp) in enumerate(((red, rb, r_s), (green, gb, g_s), (blue, bb, b_s))):
            total = np.zeros(x.shape, np.float32)
            for turn in t:
                angle = bend * turn
                total += np.cos(freq * (np.cos(turn) * (x + np.cos(angle)) + np.sin(turn) * (y + np.sin(angle))))
            out[..., i] = np.clip(np.abs(total) / 40 * sharp * bright * 4 - scatter / 200, 0, 1)
        f[..., :3] = out
        return f
    d.change(make)


def sinus(d: Drawable, x_scale: float, y_scale: float, complexity: float, seed: int, tiling: bool, perturb: bool, one: tuple, two: tuple, form: int = 0, power: float = 0) -> None:
    rng = np.random.default_rng(seed)
    a, b, c, e, g, h = (rng.random(6) * 2 * math.pi).astype(np.float32)

    def make(_f, rows):
        x, y = grid(d, rows)
        u, v = x / d.width * x_scale, y / d.height * y_scale
        if tiling:
            u, v = np.sin(2 * math.pi * x / d.width) * x_scale / 6, np.sin(2 * math.pi * y / d.height) * y_scale / 6
        t = np.sin(u + a + complexity * np.sin(v + b)) + np.sin(v + c + complexity * np.cos(u + e)) + (np.sin((u + v) * complexity + g + h) if perturb else 0)
        t = t * complexity
        t = t % 1 if form == 1 else np.abs(t % 2 - 1) if form == 2 else (np.sin(t * math.pi) + 1) / 2
        t = np.exp(power * np.log(np.maximum(t, 1e-6))) if power > 0 else t
        return (np.asarray(one, np.float32) * (1 - t[..., None]) + np.asarray(two, np.float32) * t[..., None]).astype(np.float32)
    d.change(make)


def maze(d: Drawable, width: int, height: int, seed: int, one: tuple, two: tuple) -> None:
    width, height = max(1, int(width)), max(1, int(height))
    columns, rows_ = max(1, (d.width // width - 1) // 2), max(1, (d.height // height - 1) // 2)
    rng = np.random.default_rng(seed)
    free = np.zeros((2 * rows_ + 1, 2 * columns + 1), bool)
    way, free[1, 1] = [(0, 0)], True
    while way:
        y, x = way[-1]
        ways = [(y + dy, x + dx) for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)) if 0 <= y + dy < rows_ and 0 <= x + dx < columns and not free[2 * (y + dy) + 1, 2 * (x + dx) + 1]]
        if not ways:
            way.pop()
            continue
        ny, nx = ways[rng.integers(len(ways))]
        free[y + ny + 1, x + nx + 1] = free[2 * ny + 1, 2 * nx + 1] = True
        way.append((ny, nx))

    def make(_f, rows):
        x, y = grid(d, rows)
        j, i = (y // height).astype(int), (x // width).astype(int)
        open_ = (j < free.shape[0]) & (i < free.shape[1])
        open_[open_] = free[j[open_], i[open_]]
        return np.where(open_[..., None], np.asarray(two, np.float32), np.asarray(one, np.float32)).astype(np.float32)
    d.change(make)


def jigsaw(d: Drawable, across: int, down: int, bevel: float, light: float) -> None:
    across, down = max(1, int(across)), max(1, int(down))

    def make(f, rows):
        x, y = grid(d, rows)
        u, v = x / d.width * across, y / d.height * down

        def far(a, b, cells, other, size):
            line = np.round(a)
            t, sign = b % 1, np.where((np.floor(b) + line) % 2 == 0, 1, -1)
            knob = 0.22 * sign * np.exp(-((t - 0.5) / 0.13) ** 2)
            gap = (a - line - knob) * size
            return np.where((line > 0) & (line < cells), gap, 1e6)
        gx, gy = far(u, v, across, down, d.width / across), far(v, u, down, across, d.height / down)
        for gap in (gx, gy):
            edge = np.clip(1 - np.abs(gap) / max(1, bevel), 0, 1) * light
            f[..., :3] = np.clip(f[..., :3] + (np.where(gap > 0, edge, -edge))[..., None], 0, 1)
            f[..., :3] *= np.where(np.abs(gap) < 0.7, 0.15, 1)[..., None]
        return f
    d.change(make)


def canvas(d: Drawable, direction: int, depth: float) -> None:
    y, x = np.mgrid[0:128, 0:128].astype(np.float32)
    weave = (np.sin(x * math.pi / 4) * (np.sin(y * math.pi / 8) > 0) + np.sin(y * math.pi / 4) * (np.sin(x * math.pi / 8) > 0)) / 2 + (api.random(x, y, 3) - 0.5) * 0.3
    weave = {1: weave[:, ::-1], 2: weave.T, 3: weave.T[::-1]}.get(direction % 4, weave)

    def make(f, rows):
        x, y = grid(d, rows)
        f[..., :3] = np.clip(f[..., :3] + weave[y.astype(int) % 128, x.astype(int) % 128][..., None] * depth / 50, 0, 1)
        return f
    d.change(make)


def cartoon(d: Drawable, radius: float, black: float, photocopy: bool = False, sharpness: float = 0.5, white: float = 0.2) -> None:
    f = all_of(d)
    light = grey(f)
    near, far = (blurred(light, s, s) for s in (max(0.4, radius / 6), max(1.0, radius)))
    share = near / np.maximum(far, 1e-4)
    if photocopy:
        v = np.where(share < 1, 1 - np.clip((1 - share) * (4 + 20 * sharpness) * (1 + black * 2), 0, 1), 1)
        v = np.clip(v + white * (light > 0.8), 0, 1)
        d.put(np.concatenate([np.repeat(v[..., None], 3, -1), f[..., 3:]], -1))
        return
    ramp = np.quantile(1 - np.minimum(share, 1), max(0.0, 1 - black)) if black > 0 else 1
    dark = np.where(share < 1, np.clip(1 - np.maximum(0, (1 - share) - 0) / max(1e-4, float(ramp) + 0.02), 0, 1), 1)
    hsv = api.to_hsv(f)
    hsv[..., 2] *= dark
    d.put(np.concatenate([api.from_hsv(hsv)[..., :3], f[..., 3:]], -1))


def softglow(d: Drawable, radius: float, brightness: float, sharpness: float) -> None:
    f = all_of(d)
    v = 1 / (1 + np.exp(-(2 + sharpness * 20) * (grey(f) - 0.5))) * brightness
    v = np.clip(blurred(v, max(0.3, radius / 2), max(0.3, radius / 2)), 0, 1)[..., None]
    d.put(np.concatenate([1 - (1 - f[..., :3]) * (1 - v), f[..., 3:]], -1))


def newsprint(d: Drawable, size: float, angles: tuple, shapes: str = "round", turned: bool = True) -> None:
    size = max(2.0, float(size))

    def make(f, rows):
        x, y = grid(d, rows)
        for i, degrees in enumerate(angles):
            turn = math.radians(degrees)
            u, v = (x * math.cos(turn) + y * math.sin(turn)) / size % 1 - 0.5, (y * math.cos(turn) - x * math.sin(turn)) / size % 1 - 0.5
            order = {"line": np.abs(v) * 2, "diamond": np.abs(u) + np.abs(v)}.get(shapes, (np.cos(2 * math.pi * u) * -0.25 + np.cos(2 * math.pi * v) * -0.25) + 0.5)
            ink = 1 - f[..., i] if len(angles) > 1 else 1 - grey(f)
            dot = 1 - np.clip((ink - order) * size / 2 + 0.5, 0, 1)
            if len(angles) > 1:
                f[..., i] = dot
            else:
                f[..., :3] = dot[..., None]
                break
        return f
    d.change(make)


def cubes(d: Drawable, size: float, saturation: float, seed: int, back: tuple = None) -> None:
    f = all_of(d)
    rng = np.random.default_rng(seed)
    size = max(2.0, float(size))
    out = np.concatenate([np.broadcast_to(np.asarray(back[:3] if back else (0, 0, 0), np.float32), f[..., :3].shape), f[..., 3:]], -1).copy()
    places = [(y, x) for y in np.arange(0, d.height + size, size * 0.8) for x in np.arange(0, d.width + size, size * 0.8)]
    if len(places) > 200000:
        raise ScriptError("The tiles of this filter are too small for such a large layer.")
    rng.shuffle(places)
    half = int(size * 0.9) + 1
    gy, gx = np.mgrid[-half:half + 1, -half:half + 1].astype(np.float32)
    for n, (cy, cx) in enumerate(places):
        if not n & 1023:
            d.image.world.look()
        cx, cy = int(cx + rng.uniform(-size / 4, size / 4)), int(cy + rng.uniform(-size / 4, size / 4))
        turn, side = rng.uniform(0, math.pi), size * rng.uniform(0.45, 0.65)
        inside = np.maximum(np.abs(gx * math.cos(turn) + gy * math.sin(turn)), np.abs(gy * math.cos(turn) - gx * math.sin(turn))) <= side
        y0, x0, y1, x1 = max(0, cy - half), max(0, cx - half), min(d.height, cy + half + 1), min(d.width, cx + half + 1)
        if y1 <= y0 or x1 <= x0:
            continue
        color = f[min(d.height - 1, max(0, cy)), min(d.width - 1, max(0, cx)), :3]
        part = inside[y0 - cy + half:y1 - cy + half, x0 - cx + half:x1 - cx + half]
        out[y0:y1, x0:x1, :3][part] = np.clip(color * rng.uniform(1 - saturation / 20, 1 + saturation / 20), 0, 1)
    d.put(out)


def erased_lines(d: Drawable, horizontal: bool, even: bool, way: str, back: tuple) -> None:
    f = all_of(d)
    at = np.arange(d.height if horizontal else d.width) % 2 == (0 if even else 1)
    part = (at, slice(None)) if horizontal else (slice(None), at)
    if way == "erase":
        f[(*part, 3)] = 0
    elif way == "fill":
        f[(*part, slice(0, 3))] = np.asarray(back[:3], np.float32)
    else:
        axis = 0 if horizontal else 1
        f = np.where(at[:, None, None] if horizontal else at[None, :, None], np.roll(f, 1, axis), f)
    d.put(f)


def deinterlaced(d: Drawable, even: bool) -> None:
    f = all_of(d)
    p = np.pad(_premul(f), ((1, 1), (0, 0), (0, 0)), "edge")
    at = np.arange(d.height) % 2 == (0 if even else 1)
    d.put(_unpremul(np.where(at[:, None, None], (p[:-2] + p[2:]) / 2, p[1:-1])))


def video(d: Drawable, pattern: int, additive: bool, turned: bool) -> None:
    def make(f, rows):
        x, y = grid(d, rows)
        x, y = (y, x) if turned else (x, y)
        which = ((x + (y // 2 if pattern % 2 else 0)) % 3).astype(int)
        lit = np.stack([which == i for i in range(3)], -1)
        if pattern >= 4:
            lit &= (y % 4 < 3)[..., None]
        f[..., :3] = np.clip(f[..., :3] + f[..., :3] * lit if additive else f[..., :3] * lit, 0, 1)
        return f
    d.change(make)


def retinex(d: Drawable, scale: int, count: int, way: int, dynamic: float) -> None:
    f = all_of(d)
    out = np.empty(f.shape, np.float32)
    sizes = [scale] if count < 2 else [2 + i * scale / count if way == 0 else 2 * (scale / 2) ** (i / (count - 1)) if way == 1 else scale - (scale - 2) ** (1 - i / (count - 1)) for i in range(count)]
    total = np.log(np.maximum(f[..., :3].sum(-1), 1e-3))
    for i in range(3):
        plane = f[..., i] * 255 + 1
        made = sum(np.log(plane) - np.log(np.maximum(blurred(plane, s, s), 1)) for s in sizes) / len(sizes)
        made = made * (np.log(128 * (f[..., i] + 1 / 255)) - total)
        mean, far = float(made.mean()), float(made.std())
        low, high = mean - dynamic * far, mean + dynamic * far
        out[..., i] = np.clip((made - low) / max(1e-6, high - low), 0, 1)
    out[..., 3] = f[..., 3]
    d.put(out)


def lighting(d: Drawable, x: float, y: float, height: float, color: tuple, ambient: float, strength: float, bump: Drawable = None, bump_depth: float = 0.1) -> None:
    f = all_of(d)
    plane = grey(all_of(bump)) if bump is not None else None
    if plane is not None and plane.shape != f.shape[:2]:
        plane = floats(resized(whole(plane, np.uint16), d.width, d.height, "linear"))
    slope = np.gradient(plane) if plane is not None else (0, 0)
    size = max(d.width, d.height)

    def make(old, rows):
        gx, gy = grid(d, rows)
        lx, ly, lz = x * d.width - gx, y * d.height - gy, height * size
        far = np.sqrt(lx * lx + ly * ly + lz * lz)
        ny, nx = (s[rows] * -bump_depth * size if plane is not None else 0 for s in slope)
        light = np.clip((lx * nx + ly * ny + lz) / far / np.sqrt(nx * nx + ny * ny + 1), 0, 1)[..., None]
        shine = light ** 27 * 0.5 * strength
        old[..., :3] = np.clip(old[..., :3] * (ambient + light * strength * np.asarray(color[:3], np.float32)) + shine * np.asarray(color[:3], np.float32), 0, 1)
        return old
    d.change(make)


def sparkle(d: Drawable, share: float, size: float, points: int, angle: float, opacity: float, seed: int, color: tuple = (1, 1, 1)) -> None:
    f = all_of(d)
    light = grey(f) * f[..., 3]
    level = np.quantile(light, 1 - min(0.5, share))
    spots = np.argwhere((light >= max(level, 0.5)))
    if not len(spots):
        return
    rng = np.random.default_rng(seed)
    spots = spots[rng.permutation(len(spots))[:2000]]
    half = max(2, int(size))
    gy, gx = np.mgrid[-half:half + 1, -half:half + 1].astype(np.float32)
    star = np.zeros(gx.shape, np.float32)
    for i in range(max(1, points)):
        turn = math.radians(angle) + math.pi * 2 * i / max(1, points)
        along, across = gx * math.cos(turn) + gy * math.sin(turn), np.abs(gy * math.cos(turn) - gx * math.sin(turn))
        star = np.maximum(star, np.clip(1 - along / half, 0, 1) ** 2 * np.clip(1.2 - across, 0, 1) * (along >= 0))
    added = np.zeros(light.shape, np.float32)
    for cy, cx in spots:
        y0, x0, y1, x1 = max(0, cy - half), max(0, cx - half), min(d.height, cy + half + 1), min(d.width, cx + half + 1)
        np.maximum(added[y0:y1, x0:x1], star[y0 - cy + half:y1 - cy + half, x0 - cx + half:x1 - cx + half], out=added[y0:y1, x0:x1])
    f[..., :3] = 1 - (1 - f[..., :3]) * (1 - (added * opacity)[..., None] * np.asarray(color[:3], np.float32))
    d.put(f)
