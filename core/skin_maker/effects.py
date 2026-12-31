from __future__ import annotations

import math

import numpy as np

from core.skin_maker import depth, fast
from core.skin_maker.blend import blend
from core.skin_maker.fast import loops
from core.skin_maker.filters import FILTERS, Filter, Param, Place, _blurred
from core.skin_maker.plugin_api import _hash, noise

_LUMA = np.array([0.114, 0.587, 0.299], np.float32)


def _bytes(texels: np.ndarray) -> np.ndarray:
    if depth.is_fine():
        out = np.clip(texels, 0, 255).astype(np.float32)
        out[..., :3] = np.minimum(out[..., :3], out[..., 3:])
        return out
    out = np.clip(texels + 0.5, 0, 255).astype(np.uint8)
    out[..., :3] = np.minimum(out[..., :3], out[..., 3:])
    return out


def _straight(texels: np.ndarray) -> tuple:
    wide = texels.astype(np.float32)
    return wide[..., :3] / np.maximum(wide[..., 3:], 1 if texels.dtype == np.uint8 else 1e-3), wide[..., 3:] / 255


def _joined(color: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    alpha = np.clip(alpha, 0, 1)
    return _bytes(np.concatenate([np.clip(color, 0, 1) * alpha, np.broadcast_to(alpha, (*color.shape[:2], 1))], -1) * 255)


def _bgr(color) -> np.ndarray:
    return np.array(color[2::-1], np.float32) / 255


def _flat(color, alpha=1.0) -> np.ndarray:
    return np.append(_bgr(color), 1.0).astype(np.float32) * alpha * 255


def _over(above: np.ndarray, below: np.ndarray) -> np.ndarray:
    return above + below * (1 - above[..., 3:] / 255)


def _seen(level_edges, place: Place) -> np.ndarray:
    return np.clip(level_edges * place.scale + 0.5, 0, 1)


def _round_kernel(radius: float) -> np.ndarray:
    side = math.ceil(radius + 0.5)
    at = np.arange(-side, side + 1, dtype=np.float32)
    kernel = np.clip(radius + 0.5 - np.hypot(at[:, None], at[None]), 0, 1)
    return kernel / kernel.sum()


def _good_size(n: int) -> int:
    while True:
        rest = n
        for prime in (2, 3, 5):
            while rest % prime == 0:
                rest //= prime
        if rest == 1:
            return n
        n += 1


def _convolved(planes: np.ndarray, kernel: np.ndarray) -> np.ndarray:
    height, width = planes.shape[-2:]
    size = _good_size(max(height, kernel.shape[0])), _good_size(max(width, kernel.shape[1]))
    placed = np.zeros(size, np.float32)
    placed[:kernel.shape[0], :kernel.shape[1]] = kernel
    placed = np.roll(placed, (-(kernel.shape[0] // 2), -(kernel.shape[1] // 2)), (0, 1))
    return np.fft.irfft2(np.fft.rfft2(planes.astype(np.float32), size) * np.fft.rfft2(placed), size)[..., :height, :width].astype(np.float32)


def _with_kernel(texels: np.ndarray, kernel: np.ndarray) -> np.ndarray:
    return np.moveaxis(_convolved(np.moveaxis(texels, -1, 0), kernel), 0, -1)


def _resized(plane: np.ndarray, width: int, height: int) -> np.ndarray:
    from PIL import Image
    return np.asarray(Image.fromarray(np.ascontiguousarray(plane, np.float32), "F").resize((width, height), Image.Resampling.BILINEAR))


def _shrunk(planes: np.ndarray, times: int) -> np.ndarray:
    if times == 1:
        return planes
    height, width = planes.shape[-2:]
    return planes.reshape(*planes.shape[:-2], height // times, times, width // times, times).mean((-3, -1), dtype=np.float32)


def _times(radius: float) -> int:
    times = 1
    while radius / times > 9 and times < 32:
        times *= 2
    return times


def _far(radius: float) -> int:
    times = _times(radius)
    return times * (math.ceil(radius / times) + 3) if radius > 0 else 0


def _circles(planes: np.ndarray, radius: float, reach: int) -> np.ndarray:
    count, height, width = planes.shape
    out = np.empty((count, height - 2 * reach, width - 2 * reach), np.float32)
    rows = [(dy, int(math.sqrt((radius + 0.5) ** 2 - dy * dy))) for dy in range(-int(radius + 0.5), int(radius + 0.5) + 1)]
    for first in range(0, count, 8):
        part = planes[first:first + 8]
        sums = np.zeros((len(part), height, width + 1), np.float32)
        np.cumsum(part, axis=2, dtype=np.float32, out=sums[..., 1:])
        total = np.zeros((len(part), *out.shape[1:]), np.float32)
        for dy, half in rows:
            row = sums[:, reach + dy:height - reach + dy]
            total += row[..., reach + half + 1:width - reach + half + 1]
            total -= row[..., reach - half:width - reach - half]
        out[first:first + 8] = total
    return out / sum(2 * half + 1 for _dy, half in rows)


def _window(planes: np.ndarray, radius: float, reach: int) -> np.ndarray:
    times = _times(radius)
    if times == 1:
        return _circles(planes, radius, reach)
    made = _convolved(_shrunk(planes, times), _round_kernel(radius / times))
    height, width = planes.shape[-2] - 2 * reach, planes.shape[-1] - 2 * reach
    pad = 1
    at = reach // times
    cut = made[..., at - pad:at + height // times + pad, at - pad:at + width // times + pad]
    return np.stack([_resized(p, cut.shape[-1] * times, cut.shape[-2] * times)[
        pad * times:pad * times + height, pad * times:pad * times + width] for p in cut])


def _inner(texels: np.ndarray, reach: int) -> np.ndarray:
    return texels[reach:texels.shape[0] - reach, reach:texels.shape[1] - reach]


_LEVELS = 24


def _ranked(texels: np.ndarray, radius: float, share: float, reach: int) -> np.ndarray:
    if radius <= 3:
        from PIL import Image, ImageFilter
        side = 2 * max(1, round(radius)) + 1
        place = min(side * side - 1, int(share * side * side))
        if fast.ON:
            return loops.rank(texels, side, place, reach)
        rank = ImageFilter.RankFilter(side, place)
        cut = texels[reach - 3:texels.shape[0] - reach + 3, reach - 3:texels.shape[1] - reach + 3]
        return np.stack([np.asarray(Image.fromarray(np.ascontiguousarray(cut[..., i])).filter(rank)) for i in range(texels.shape[2])],
                        -1)[3:-3, 3:-3].astype(np.float32)
    out = []
    share = min(max(share, 1e-3), 1 - 1e-3)
    if fast.ON and radius <= loops.LARGEST:
        return loops.ranked(texels, radius, share, reach)
    for i in range(texels.shape[2]):
        plane = texels[..., i]
        first, last = plane.min().item(), plane.max().item()
        if first == last:
            out.append(np.full((plane.shape[0] - 2 * reach, plane.shape[1] - 2 * reach), float(first), np.float32))
            continue
        width = 255 / _LEVELS
        bins = np.minimum(plane / width, _LEVELS - 1).astype(np.uint8)
        steps = np.arange(bins.min(), bins.max() + 1)
        masks = (bins[None] == steps[:, None, None]).astype(np.float32)
        found = _window(np.concatenate([masks, masks * plane]), radius, reach)
        count, sums = np.maximum(found[:len(steps)], 0), found[len(steps):]
        total = np.cumsum(count, 0)
        goal = share * total[-1]
        at = np.minimum((total < goal).sum(0), len(steps) - 1)[None]
        here, below = np.take_along_axis(count, at, 0)[0], np.take_along_axis(total, at, 0)[0]
        mean = np.take_along_axis(sums, at, 0)[0] / np.maximum(here, 1e-6)
        way = np.clip((goal - below + here) / np.maximum(here, 1e-6), 0, 1)
        low = (at[0] + steps[0]) * width
        room = np.maximum(np.minimum(mean - low, low + width - mean), 0)
        out.append(np.clip(mean + (2 * way - 1) * room, first, last).astype(np.float32))
    return np.stack(out, -1)


def _smoothed(texels: np.ndarray, radius: float, threshold: float, reach: int) -> np.ndarray:
    out = []
    count = int(min(52, max(5, math.ceil(255 / (1.25 * max(threshold, 1))) + 1)))
    marks = np.linspace(0, 255, count, dtype=np.float32)
    if fast.ON and radius <= loops.LARGEST:
        return loops.similar(texels, radius, threshold, marks, reach)
    inner = _inner(texels, reach).astype(np.float32)
    for i in range(texels.shape[2]):
        plane = texels[..., i].astype(np.float32)
        if plane.min() == plane.max():
            out.append(inner[..., i])
            continue
        weights = np.clip(1 - np.abs(plane[None] - marks[:, None, None]) / (2.5 * threshold), 0, 1)
        total, sums = _window(weights, radius, reach), _window(weights * plane, radius, reach)
        means = np.where(total > 1e-4, sums / np.maximum(total, 1e-4), marks[:, None, None])
        at = inner[..., i] / 255 * (count - 1)
        low = np.clip(at.astype(np.intp), 0, count - 2)[None]
        a, b = np.take_along_axis(means, low, 0)[0], np.take_along_axis(means, low + 1, 0)[0]
        out.append(a + (b - a) * (at - low[0]))
    return np.stack(out, -1)


def _gauss_reach(radius: float) -> int:
    return int(radius * 3) + 2 if radius > 0.05 else 0


def _gauss(texels: np.ndarray, radius: float) -> np.ndarray:
    return _blurred(np.ascontiguousarray(texels), radius) if radius > 0.05 else texels


def _box_blur(texels, v):
    from PIL import Image, ImageFilter
    if v["radius"] < 0.05:
        return texels
    if texels.dtype != np.uint8:
        return depth.blurred(texels, v["radius"], 1)
    return np.asarray(Image.fromarray(texels, "RGBA").filter(ImageFilter.BoxBlur(v["radius"])))


def _unfocus(place, v):
    if v["radius"] < 0.3:
        return place.texels()
    reach = _far(v["radius"])
    return _bytes(np.moveaxis(_window(np.moveaxis(place.texels(reach), -1, 0), v["radius"], reach), 0, -1))


def _iris(radius: float, blades: int) -> np.ndarray:
    if not blades:
        return _round_kernel(radius)
    side = math.ceil(radius + 0.5)
    at = np.arange(-side, side + 1, dtype=np.float32)
    x, y = np.meshgrid(at, at)
    kernel = np.ones(x.shape, np.float32)
    inner = radius * math.cos(math.pi / blades)
    for i in range(blades):
        turn = 2 * math.pi * (i + 0.5) / blades
        kernel = np.minimum(kernel, np.clip(inner + 0.5 - (x * math.sin(turn) - y * math.cos(turn)), 0, 1))
    return kernel / kernel.sum()


def _bokeh(place, v):
    if v["radius"] < 0.3:
        return place.texels()
    times = 1
    while v["radius"] / times > 24 and times < 16:
        times *= 2
    reach = 16 * math.ceil((v["radius"] + 2) / 16) + times
    reach += -reach % times
    texels = place.texels(reach).astype(np.float32) / 255
    power = 1 + v["light"] / 100 * 5
    alpha = texels[..., 3:]
    light = np.concatenate([(texels[..., :3] / np.maximum(alpha, 1 / 255)) ** power * alpha, alpha], -1)
    planes = _shrunk(np.moveaxis(light, -1, 0), times)
    made = np.maximum(_convolved(planes, _iris(v["radius"] / times, int(v["shape"]))), 0)
    size = texels.shape[0]
    made = np.stack([_resized(p, size, size) if times > 1 else p for p in made], -1)
    made = _inner(made, reach)
    alpha = np.clip(made[..., 3:], 0, 1)
    color = (made[..., :3] / np.maximum(alpha, 1e-4)) ** (1 / power)
    return _joined(color, alpha)


def _line_kernel(angle: float, length: float, middle: bool) -> np.ndarray:
    side = math.ceil(length) + 1
    kernel = np.zeros((2 * side + 1, 2 * side + 1), np.float32)
    count = max(2, math.ceil(length * 3) + 1)
    along = np.linspace(-length / 2, length / 2, count) if middle else np.linspace(0, length, count)
    x, y = side + along * math.cos(math.radians(angle)), side - along * math.sin(math.radians(angle))
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - x0, y - y0
    for dx, dy, part in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
        np.add.at(kernel, (y0 + dy, x0 + dx), part)
    return kernel / kernel.sum()


def _motion_blur(texels, v):
    return texels if v["distance"] < 0.3 else _bytes(_with_kernel(texels, _line_kernel(v["angle"], v["distance"], v["centered"])))


def _mean_of(place: Place, way, count: int, gap: float) -> np.ndarray:
    return _bytes(place.mean([way((i + 0.5) / count - 0.5) for i in range(count)], gap))


def _steps(place: Place, way: float) -> tuple:
    shown = way * place.scale
    count = int(min(64, max(1, math.ceil(shown if shown < 32 else 32 + (shown - 32) / 2))))
    return count, way / count


def _radial_blur(place, v):
    (mx, my), (x, y) = place.spot(v["center"]), place.grid()
    dx, dy = x - mx, y - my
    count, gap = _steps(place, float(np.hypot(dx, dy).max()) * math.radians(v["angle"]))
    if count < 2:
        return place.texels()

    def way(t):
        turn = math.radians(v["angle"]) * t
        c, s = math.cos(turn), math.sin(turn)
        return c, -s, mx - mx * c + my * s, s, c, my - mx * s - my * c
    return _mean_of(place, way, count, gap)


def _zoom_blur(place, v):
    (mx, my), (x, y) = place.spot(v["center"]), place.grid()
    dx, dy = x - mx, y - my
    strength = v["amount"] / 100 * 0.6
    count, gap = _steps(place, float(np.hypot(dx, dy).max()) * strength)
    if count < 2:
        return place.texels()

    def way(t):
        size = 1 - strength * (t + 0.5)
        return size, 0, mx - mx * size, 0, size, my - my * size
    return _mean_of(place, way, count, gap)


def _surface_blur(place, v):
    reach = _far(v["radius"])
    return _bytes(_smoothed(place.texels(reach), max(0.5, v["radius"]), v["threshold"], reach))


def _fragment(place, v):
    x, y = place.grid()
    total = np.zeros((place.side, place.side, 4), np.float32)
    count = int(v["count"])
    for i in range(count):
        turn = math.radians(v["rotation"]) + 2 * math.pi * i / count
        total += place.sample(x - math.cos(turn) * v["distance"], y + math.sin(turn) * v["distance"], "clamp")
    return _bytes(total / count)


def _average(place, _v):
    def make():
        found = place.chosen().astype(np.float32)
        if not len(found):
            return np.zeros(4, np.float32)
        weight = found[:, 3:]
        color = (found[:, :3] * weight).sum(0) / weight.sum()
        return np.concatenate([color[::-1], [255.0]])
    mean, texels = place.once("average", make), place.texels()
    return _bytes(mean * (texels[..., 3:].astype(np.float32) / 255))


_EDGES = (("clamp", "Repeat the edge"), ("wrap", "Wrap around"), ("mirror", "Mirror"), ("none", "Transparent"))


def _polar(place, v):
    left, top, right, bottom = place.selection
    width, height = right - left, bottom - top
    x, y = place.grid()
    u, w = (x + 0.5 - left) / width, (y + 0.5 - top) / height
    if v["way"] == "polar":
        dx, dy = 2 * u - 1, 2 * w - 1
        return place.sample(left + (np.arctan2(dx, -dy) / (2 * math.pi) + 0.5) * width - 0.5,
                            top + np.minimum(np.hypot(dx, dy), 1) * height - 0.5)
    turn = (u - 0.5) * 2 * math.pi
    return place.sample(left + (np.sin(turn) * w + 1) / 2 * width - 0.5, top + (1 - np.cos(turn) * w) / 2 * height - 0.5)


def _wave_form(t, form: str):
    if form == "triangle":
        return 2 / math.pi * np.arcsin(np.clip(np.sin(t), -1, 1))
    return np.sign(np.sin(t)) if form == "square" else np.sin(t)


def _ripple(place, v):
    x, y = place.grid()
    size = max(1.0, v["size"]) / (2 * math.pi)
    return place.sample(x + np.sin(y / size) * v["amount"], y + np.sin(x / size) * v["amount"], "mirror")


def _wave(place, v):
    x, y = place.grid()
    size, phase = max(1.0, v["length"]) / (2 * math.pi), math.radians(v["phase"])
    if v["rings"]:
        mx, my = place.spot(v["center"])
        dx, dy = x - mx, y - my
        far = np.maximum(np.hypot(dx, dy), 1e-3)
        push = _wave_form(far / size + phase, v["form"]) * v["amount"]
        return place.sample(x + dx / far * push, y + dy / far * push, v["edge"])
    c, s = math.cos(math.radians(v["angle"])), -math.sin(math.radians(v["angle"]))
    push = _wave_form((x * c + y * s) / size + phase, v["form"]) * v["amount"]
    return place.sample(x - s * push, y + c * push, v["edge"])


def _half(place: Place) -> tuple:
    left, top, right, bottom = place.selection
    return (right - left) / 2, (bottom - top) / 2


def _bulge(place, v):
    (mx, my), (x, y) = place.spot(v["center"]), place.grid()
    dx, dy = x - mx, y - my
    near = np.maximum(1 - np.hypot(dx, dy) / max(1.0, min(_half(place)) * v["size"]), 0)
    factor = 1 - v["amount"] / 100 * near * near
    return place.sample(mx + dx * factor, my + dy * factor)


def _twist(place, v):
    (mx, my), (x, y) = place.spot(v["center"]), place.grid()
    dx, dy = x - mx, y - my
    near = np.maximum(1 - np.hypot(dx, dy) / max(1.0, min(_half(place)) * v["size"]), 0)
    turn = near ** 3 * (v["amount"] * abs(v["amount"]) / 100)
    c, s = np.cos(turn), np.sin(turn)
    return place.sample(mx + dx * c - dy * s, my + dx * s + dy * c)


def _polar_inversion(place, v):
    (mx, my), (x, y) = place.spot(v["center"]), place.grid()
    dx, dy = x - mx, y - my
    far = np.maximum(dx * dx + dy * dy, 1e-3)
    factor = 1 + (min(_half(place)) ** 2 / far - 1) * v["amount"]
    return place.sample(mx + dx * factor, my + dy * factor, v["edge"])


def _tile_reflection(place, v):
    (mx, my), (x, y) = place.middle, place.grid()
    dx, dy = x - mx, y - my
    c, s = math.cos(math.radians(v["angle"])), math.sin(math.radians(v["angle"]))
    size, bend = math.pi / max(1.0, v["size"]), v["curvature"] * abs(v["curvature"]) / 10
    a, b = c * dx + s * dy, -s * dx + c * dy
    a, b = a + bend * np.tan(a * size), b + bend * np.tan(b * size)
    return place.sample(mx + c * a - s * b, my + s * a + c * b, "wrap")


def _dents(place, v):
    x, y = place.grid()
    octaves = 1 + int(v["roughness"] / 14)
    turn = noise(x, y, max(2.0, v["scale"] * 4), v["seed"], octaves, 0.2 + v["roughness"] / 100 * 0.6) * 2 * math.pi * (1 + v["tension"] / 25)
    push = v["refraction"] / 100 * v["scale"]
    return place.sample(x - np.sin(turn) * push, y + np.cos(turn) * push, "mirror")


def _frosted_glass(place, v):
    x, y = place.grid()
    turn, far = _hash(np.floor(x), np.floor(y), v["seed"]) * 2 * math.pi, _hash(np.floor(x), np.floor(y), v["seed"] + 77)
    low, high = min(v["least"], v["radius"]), max(v["least"], v["radius"])
    far = np.sqrt(low * low + far * (high * high - low * low)) if high > 0 else far * 0
    if place.level and high * place.scale < 1:
        return _gauss(place.texels(8), high * place.scale / 2)[8:-8, 8:-8]
    return place.sample(np.round(x + np.cos(turn) * far), np.round(y + np.sin(turn) * far), "mirror", bool(place.level))


def _cells(x: np.ndarray, y: np.ndarray, size: float, seed: int, loose: float = 1.0) -> tuple:
    column, row = np.floor(x / size), np.floor(y / size)
    best = np.full(x.shape, np.inf, np.float32)
    bx, by = np.zeros(x.shape, np.float32), np.zeros(x.shape, np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            px = (column + dx + 0.5 + (_hash(column + dx, row + dy, seed) - 0.5) * loose) * size
            py = (row + dy + 0.5 + (_hash(column + dx, row + dy, seed + 31) - 0.5) * loose) * size
            far = (px - x) ** 2 + (py - y) ** 2
            nearer = far < best
            best, bx, by = np.where(nearer, far, best), np.where(nearer, px, bx), np.where(nearer, py, by)
    return bx, by, np.sqrt(best)


def _crystalize(place, v):
    x, y = place.grid()
    size = max(v["size"], 1.0)
    px, py, _far_ = _cells(x, y, size, v["seed"])
    return place.sample(np.round(px), np.round(py), area=size / 3)


def _pointillize(place, v):
    x, y = place.grid()
    size = max(v["size"], 1.0)
    px, py, far = _cells(x, y, size, v["seed"], 0.7)
    dots = place.sample(np.round(px), np.round(py), area=size / 3).astype(np.float32)
    inside = _seen(size * 0.58 - far, place)[..., None]
    paper = _flat(v["paper"]) * (place.texels()[..., 3:].astype(np.float32) / 255)
    return _bytes(dots * inside + paper * (1 - inside))


def _pixelate(place, v):
    size, step = max(1.0, float(v["size"])), 1 << place.level
    if size <= step:
        return place.texels()
    spans = []
    for at in (place.left, place.top):
        first, last = math.floor(at * step / size), math.floor(((at + place.side) * step - 1) / size)
        low = math.floor(first * size / step)
        high = math.ceil((last + 1) * size / step)
        cell = np.floor(((np.arange(low, high) + 0.5) * step) / size).astype(np.intp)
        starts = np.flatnonzero(np.diff(cell, prepend=cell[0] - 1))
        spans.append((low, high, starts, np.diff(np.append(starts, high - low)), at - low))
    (left, right, columns, wide, dx), (top, bottom, rows, tall, dy) = spans
    texels = place._read(left, top, right - left, bottom - top, place.level).astype(np.float32)
    sums = np.add.reduceat(np.add.reduceat(texels, rows, 0), columns, 1) / (tall[:, None, None] * wide[None, :, None])
    whole = np.repeat(np.repeat(sums, tall, 0), wide, 1)
    return _bytes(whole[dy:dy + place.side, dx:dx + place.side])


def _offset(place, v):
    x, y = place.grid()
    return place.sample(x - v["x"], y - v["y"], v["edge"], bool(place.level))


def _spread(texels: np.ndarray, radius: float, round_: bool, larger) -> np.ndarray:
    reach = int(math.ceil(radius))
    height, width = texels.shape[:2]
    wide = np.pad(texels, ((reach, reach), (reach, reach)) + ((0, 0),) * (texels.ndim - 2), "edge")
    line, have, out = wide[:, reach:reach + width].copy(), 0, None
    for dy in range(reach, -1, -1):
        if round_ and radius >= 1:
            if dy > radius + 0.5:
                continue
            half = min(reach, int(math.sqrt((radius + 0.5) ** 2 - dy * dy)))
        else:
            half = reach
        while have < half:
            have += 1
            for left in (reach - have, reach + have):
                larger(line, wide[:, left:left + width], out=line)
        for top in {reach + dy, reach - dy}:
            part = line[top:top + height]
            out = part.copy() if out is None else larger(out, part, out=out)
    return out


def widened(alpha: np.ndarray, by: float) -> np.ndarray:
    if by < 0:
        return 255 - widened(255 - alpha, -by)
    if not by:
        return alpha
    reach = int(by) + 1
    height, width = alpha.shape
    wide = np.pad(alpha, reach, "edge")
    line, out = wide[:, reach:reach + width].copy(), alpha.copy()
    rows = np.arange(reach + 1)
    for dx in range(reach + 1):
        if dx:
            for left in (reach - dx, reach + dx):
                np.maximum(line, wide[:, left:left + width], out=line)
        less = (np.hypot(rows, dx) - by) * 255
        less = np.clip(np.ceil(less), 0, 255).astype(np.uint8) if alpha.dtype == np.uint8 else np.clip(less, 0, 255).astype(np.float32)
        further = np.hypot(rows, dx + 1) > by
        for dy in np.flatnonzero((less < 255) & ((less > 0) | further)):
            for top in {reach + dy, reach - dy}:
                part = line[top:top + height]
                if less[dy]:
                    part = np.maximum(part, less[dy]) - less[dy]
                np.maximum(out, part, out=out)
    return out


def _moved(array: np.ndarray, by: int, axis: int) -> np.ndarray:
    size = array.shape[axis]
    by = max(1 - size, min(size - 1, int(by)))
    if not by:
        return array
    out, before = np.empty_like(array), (slice(None),) * axis
    if by > 0:
        out[(*before, slice(0, size - by))] = array[(*before, slice(by, size))]
        out[(*before, slice(size - by, size))] = array[(*before, slice(size - 1, size))]
    else:
        out[(*before, slice(-by, size))] = array[(*before, slice(0, size + by))]
        out[(*before, slice(0, -by))] = array[(*before, slice(0, 1))]
    return out


def _morphology(texels, v):
    radius, round_ = v["radius"], v["shape"] == "round"
    if radius < 0.5:
        return texels
    steps = {"dilate": (np.maximum,), "erode": (np.minimum,), "open": (np.minimum, np.maximum), "close": (np.maximum, np.minimum)}
    for larger in steps[v["mode"]]:
        texels = _spread(texels, radius, round_, larger)
    return texels


def _add_noise(place, v):
    texels = place.texels()
    color, alpha = _straight(texels)
    x, y = (np.floor(a) for a in place.grid())
    seed = int(v["seed"])

    def grain(i):
        first = np.maximum(_hash(x, y, seed + 11 * i), 1e-6)
        if v["even"]:
            return first * 2 - 1
        return np.sqrt(-2 * np.log(first)) * np.cos(2 * math.pi * _hash(x, y, seed + 11 * i + 5)) * 0.5
    grey = grain(0)
    if v["color"]:
        own = np.stack([grain(i) for i in (1, 2, 3)], -1)
        mean = own.mean(-1, keepdims=True)
        change = mean * math.sqrt(3) + (own - mean) * (v["color"] / 100)
    else:
        change = grey[..., None]
    change = change * (v["amount"] / 100) * place.scale
    if v["coverage"] < 100:
        change = np.where((_hash(x, y, seed + 99) * 100 < v["coverage"])[..., None], change, 0)
    return _joined(color + change, alpha)


def _median(place, v):
    if v["radius"] < 0.5:
        return place.texels()
    reach = _far(v["radius"] + 2)
    return _bytes(_ranked(place.texels(reach), v["radius"], v["share"] / 100, reach))


def _reduce_noise(place, v):
    if v["radius"] < 0.5 or not v["strength"]:
        return place.texels()
    reach = _far(v["radius"])
    texels = place.texels(reach)
    inner = _inner(texels, reach).astype(np.float32)
    return _bytes(inner + (_smoothed(texels, v["radius"], 6 + v["strength"] / 100 * 30, reach) - inner) * min(1, v["strength"] / 60))


def _toned(color, brightness: float, contrast: float):
    slope = (1 + contrast / 100) if contrast <= 0 else 1 / max(0.01, 1 - contrast / 100)
    return (color + brightness / 200 - 0.5) * slope + 0.5


def _screen(a, b):
    return 1 - (1 - a) * (1 - b)


def _overlay(below, above):
    return np.where(below < 0.5, 2 * below * above, 1 - 2 * (1 - below) * (1 - above))


def _glow(texels, v):
    color, alpha = _straight(texels)
    soft, _alpha = _straight(_gauss(texels, v["radius"]))
    return _joined(_screen(color, np.clip(_toned(soft, v["brightness"], v["contrast"]), 0, 1)), alpha)


def _high_pass(texels, v):
    color, alpha = _straight(texels)
    soft, _alpha = _straight(_gauss(texels, v["radius"]))
    return _joined(color - soft + 0.5, alpha)


def _sharpen_simple(place, v):
    radius = max(1.0, v["amount"] * place.scale)
    reach = _far(radius + 2)
    texels = place.texels(reach)
    inner = _inner(texels, reach).astype(np.float32)
    made = _bytes(inner + (inner - _ranked(texels, radius, 0.5, reach)) * 0.5)
    made[..., 3] = _inner(texels, reach)[..., 3]
    made[..., :3] = np.minimum(made[..., :3], made[..., 3:])
    return made


def _soften_portrait(texels, v):
    color, alpha = _straight(texels)
    soft, _alpha = _straight(_gauss(texels, v["softness"]))
    soft = np.clip(_toned(soft, v["lighting"] * 2, -v["lighting"] / 2), 0, 1)
    grey = (color @ _LUMA)[..., None] * np.array([1 - v["warmth"] / 100, 1, 1 + v["warmth"] / 100], np.float32)
    return _joined(_overlay(np.clip(grey, 0, 1), soft), alpha)


def _vignette(place, v):
    (mx, my), (x, y) = place.spot(v["center"]), place.grid()
    wide, high = _half(place)
    radius = max(wide, high) * v["size"]
    far = np.hypot(x - mx, y - my) / max(radius, 1)
    factor = np.cos(np.minimum(far * far, math.pi / 2)) ** 4
    factor = 1 - v["amount"] / 100 * (1 - factor)
    color, alpha = _straight(place.texels())
    return _joined(color * (factor ** (1 / 2.2))[..., None], alpha)


def _shadow_reach(v) -> int:
    return _gauss_reach(v["blur"]) + math.ceil(max(abs(v["x"]), abs(v["y"]))) + 2


def _drop_shadow(texels, v):
    alpha = texels[..., 3:]
    x, y = v["x"], v["y"]
    whole_x, whole_y = math.floor(x), math.floor(y)
    fx, fy = x - whole_x, y - whole_y
    shade = np.zeros(alpha.shape, np.float32)
    for dx, dy, part in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
        if part > 0:
            shade += _moved(_moved(alpha, -(whole_y + dy), 0), -(whole_x + dx), 1) * np.float32(part)
    soft = _gauss(np.repeat(shade.astype(texels.dtype), 4, -1), v["blur"])[..., 3:].astype(np.float32) / 255
    shadow = soft * (v["opacity"] / 100) * _flat(v["color"])
    return _bytes(shadow) if v["only"] else _bytes(_over(texels.astype(np.float32), shadow))


def _outline_reach(v) -> int:
    return math.ceil(v["width"]) + _gauss_reach(v["soft"]) + 2


def _object_outline(texels, v):
    wider = widened(texels[..., 3], v["width"])[..., None]
    edge = _gauss(np.repeat(wider, 4, -1), v["soft"])[..., 3:].astype(np.float32) / 255
    return _bytes(_over(texels.astype(np.float32), edge * _flat(v["color"])))


_BLENDS = tuple((key, name) for key, name in (
    ("normal", "Normal"), ("multiply", "Multiply"), ("screen", "Screen"), ("overlay", "Overlay"), ("soft_light", "Soft light"),
    ("hard_light", "Hard light"), ("darken", "Darken"), ("lighten", "Lighten"), ("color_burn", "Color burn"), ("color_dodge", "Color dodge"),
    ("add", "Add"), ("difference", "Difference"), ("color", "Color"), ("luminosity", "Luminosity")))
_BLEND = Param("blend", "Blend mode", "normal", kind="choice", choices=_BLENDS)
_SEED = Param("seed", "Pattern", 1, kind="seed")


def _drawn(place: Place, made: np.ndarray, v: dict) -> np.ndarray:
    made = _bytes(made)
    if v.get("blend", "normal") == "normal" and made[..., 3].min() == 255:
        return made
    out = depth.as_words(place.texels()) if place.fine else np.array(place.texels())
    blend(out, made, v.get("blend", "normal"))
    return depth.worked(out)


def _between(place: Place, t: np.ndarray, v: dict) -> np.ndarray:
    t = np.clip(t, 0, 1)[..., None]
    return _drawn(place, _flat(v["from"]) * (1 - t) + _flat(v["to"]) * t, v)


def _clouds(place, v):
    x, y = place.grid()
    t = noise(x, y, max(2.0, v["scale"]), v["seed"], 8, max(0.01, v["roughness"]))
    return _between(place, (t - 0.5) * (1.35 + 0.5 * v["roughness"]) + 0.5, v)


def _turbulence(place, v):
    x, y = place.grid()

    def one(seed):
        total, weight, amount, size = 0.0, 0.0, 1.0, max(2.0, v["scale"])
        for i in range(int(v["octaves"])):
            part = noise(x, y, size, seed + 37 * i, 1)
            total, weight = total + (np.abs(part * 2 - 1) if v["form"] == "folded" else part) * amount, weight + amount
            amount, size = amount / 2, size / 2
        return total / weight
    seed = int(v["seed"])
    t = [one(seed + 1000 * i) for i in range(3 if v["colored"] else 1)]
    made = np.stack(t if len(t) == 3 else t * 3, -1)
    made = made * 1.5 if v["form"] == "folded" else (made - 0.5) * 1.7 + 0.5
    if v["colored"]:
        return _drawn(place, np.concatenate([np.clip(made, 0, 1), np.ones((*made.shape[:2], 1))], -1) * 255, v)
    return _between(place, made[..., 0], v)


def _bars(t: np.ndarray, size: float, whole: float, place: Place) -> np.ndarray:
    if whole * place.scale < 2:
        return np.full(t.shape, size / whole, np.float32)
    at = np.abs(np.mod(t - size / 2, whole) - whole / 2)
    return _seen(at - (whole - size) / 2, place)


def _checkerboard(place, v):
    x, y = place.grid()
    a, b = _bars(x + 0.5, v["size"], 2 * v["size"], place), _bars(y + 0.5, v["size"], 2 * v["size"], place)
    return _between(place, a * (1 - b) + b * (1 - a), v)


def _along(place: Place, angle: float) -> np.ndarray:
    (mx, my), (x, y) = place.middle, place.grid()
    return (x - mx) * math.cos(math.radians(angle)) - (y - my) * math.sin(math.radians(angle))


def _stripes(place, v):
    inside = _bars(_along(place, v["angle"]) + v["width"] / 2, v["width"], v["width"] + v["gap"], place)[..., None]
    made = inside * _flat(v["from"])
    return _drawn(place, _over(made, np.broadcast_to(_flat(v["to"]), made.shape)) if v["fill"] else made, v)


def _grid_lines(place, v):
    whole = max(v["spacing"], v["width"])
    a, b = (_bars(_along(place, v["angle"] + turn) + v["width"] / 2, v["width"], whole, place) for turn in (0, 90))
    return _drawn(place, np.maximum(a, b)[..., None] * _flat(v["from"]), v)


def _escape(x, y, cx, cy, most: int, bound: float, never=None) -> np.ndarray:
    out = np.full(x.shape, float(most), np.float32).ravel()
    x, y = x.ravel().astype(np.float64), y.ravel().astype(np.float64)
    cx, cy = (np.broadcast_to(np.asarray(c, np.float64), out.shape if np.ndim(c) == 0 else np.shape(c)).ravel() for c in (cx, cy))
    left = np.arange(len(out))
    if never is not None:
        left = left[~never.ravel()]
        x, y, cx, cy = x[left], y[left], cx[left], cy[left]
    if fast.ON:
        step, far = loops.escape(x, y, cx, cy, most, bound)
        gone = step < most
        out[left[gone]] = np.maximum(step[gone] + 1 - np.log2(np.log(far[gone]) / math.log(bound)), 0)
        return out
    for step in range(most):
        square_x, square_y = x * x, y * y
        gone = square_x + square_y >= bound
        if gone.any():
            size = np.log(square_x[gone] + square_y[gone])
            out[left[gone]] = np.maximum(step + 1 - np.log2(size / math.log(bound)), 0)
            stay = ~gone
            left, x, y, cx, cy, square_x, square_y = left[stay], x[stay], y[stay], cx[stay], cy[stay], square_x[stay], square_y[stay]
            if not len(left):
                break
        x, y = square_x - square_y + cx, 2 * x * y + cy
    return out


def _fractal_grid(place: Place, angle: float) -> tuple:
    (mx, my), (x, y) = place.middle, place.grid()
    half = max(1.0, _half(place)[1])
    dx, dy = (x - mx) / half, (y - my) / half
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return dx * c + dy * s, dy * c - dx * s


def _in_colors(place: Place, count: np.ndarray, order: tuple, v: dict) -> np.ndarray:
    shape = (place.side, place.side)
    made = np.stack([np.clip(count - 256 * i, 0, 255).reshape(shape) for i in order], -1).astype(np.float32)
    if v.get("invert"):
        made[..., :3] = 255 - made[..., :3]
        made[..., 3] = 255
    made[..., :3] = np.minimum(made[..., :3], made[..., 3:])
    return _drawn(place, made, v)


def _julia(place, v):
    x, y = _fractal_grid(place, v["angle"])
    zoom = max(0.05, v["zoom"])
    return _in_colors(place, _escape(x * 1.3 / zoom, y * 1.3 / zoom, 0.3125, 0.03, 256, 1e4) * v["factor"], (3, 2, 1, 0), v)


def _mandelbrot(place, v):
    x, y = _fractal_grid(place, v["angle"])
    zoom = 1 + 20 * v["zoom"]
    most = min(1024, math.ceil(1024 / max(1, v["factor"])))
    cx, cy = x / zoom - 0.7, y / zoom - 0.29
    far = (cx - 0.25) ** 2 + cy * cy
    inside = (far * (far + cx - 0.25) <= cy * cy / 4) | ((cx + 1) ** 2 + cy * cy <= 1 / 16)
    count = _escape(np.zeros(x.shape), np.zeros(x.shape), cx, cy, most, 1e5, inside)
    return _in_colors(place, 64 + v["factor"] * count, (1, 2, 3, 0), v)


def _slope(color: np.ndarray, angle: float) -> np.ndarray:
    turn, part = math.radians(angle), math.pi / 4
    weights = ((-1, -1, 1), (-1, 0, 2), (-1, 1, 3), (0, -1, 0), (0, 1, 4), (1, -1, -1), (1, 0, -2), (1, 1, -3))
    out = np.zeros(color.shape, np.float32)
    for dy, dx, step in weights:
        out += _moved(_moved(color, dy, 0), dx, 1) * np.float32(math.cos(turn + step * part))
    return out


def _edge_detect(texels, v):
    color, alpha = _straight(texels)
    if v["way"] == "angle":
        made = np.abs(_slope(color, v["angle"])) if v["both"] else _slope(color, v["angle"])
    else:
        made = np.hypot(_slope(color, 0), _slope(color, 90)) / 1.4
    made = np.clip(made * v["amount"] / 100, 0, 1)
    return _joined(1 - made if v["invert"] else made, alpha)


def _emboss(texels, v):
    color, alpha = _straight(texels)
    grey = color if v["colored"] else (color @ _LUMA)[..., None]
    far = max(1, round(v["height"]))
    dx, dy = math.cos(math.radians(v["angle"])) * far, -math.sin(math.radians(v["angle"])) * far
    lit = _moved(_moved(grey, round(dy), 0), round(dx), 1) - _moved(_moved(grey, -round(dy), 0), -round(dx), 1)
    return _joined(np.broadcast_to(0.5 - lit * (v["amount"] / 100), color.shape), alpha)


def _relief(texels, v):
    color, alpha = _straight(texels)
    return _joined(color + _slope(color, v["angle"]), alpha)


def _outline(place, v):
    reach = _far(v["thickness"] + 2)
    texels = place.texels(reach)
    share = 0.5 + v["intensity"] / 100 * 0.49
    high, low = _ranked(texels, max(1, v["thickness"]), share, reach), _ranked(texels, max(1, v["thickness"]), 1 - share, reach)
    alpha = _inner(texels, reach)[..., 3:].astype(np.float32) / 255
    return _joined(1 - (high - low)[..., :3] / 255, alpha)


def _oil_painting(texels, v):
    size, steps = max(1, round(v["size"])), int(v["coarseness"])
    kind = np.int32 if texels.dtype == np.uint8 else np.float64
    planes = np.moveaxis(texels, -1, 0).astype(kind)
    grey = np.minimum(np.tensordot(_LUMA, planes[:3], 1) * steps / 256, steps - 1).astype(np.uint8)
    window, height, width = 2 * size + 1, *grey.shape
    if fast.ON and steps <= 256:
        return _bytes(loops.oil(texels, grey, size, steps))

    def sums(plane):
        total = np.zeros((height + 1, width + 1), np.int32)
        np.cumsum(np.cumsum(plane, 0, np.int32), 1, out=total[1:, 1:])
        return total[window:, window:] - total[:-window, window:] - total[window:, :-window] + total[:-window, :-window]
    best, most = np.zeros((height - 2 * size, width - 2 * size), np.uint8), np.zeros((height - 2 * size, width - 2 * size), np.int32)
    present = np.unique(grey)
    for step in present:
        count = sums(grey == step)
        more = count > most
        np.copyto(most, count, where=more)
        best[more] = step
    out = np.zeros((height, width, 4), np.float32)
    inner = out[size:height - size, size:width - size]
    for step in np.unique(best):
        there, mask = np.nonzero(best == step), grey == step
        ends = there[0] + window, there[1] + window
        for i in range(4):
            total = np.zeros((height + 1, width + 1), kind)
            np.cumsum(np.cumsum(np.where(mask, planes[i], 0), 0, kind), 1, out=total[1:, 1:])
            inner[there[0], there[1], i] = total[ends] - total[there[0], ends[1]] - total[ends[0], there[1]] + total[there]
    inner /= np.maximum(most, 1)[..., None]
    return _bytes(out)


def _ink_sketch(texels, v):
    color, alpha = _straight(texels)
    way = -(v["coloring"] - 50) * 2
    soft, _alpha = _straight(_gauss(texels, 6 * v["scale"]))
    base = _screen(color, np.clip(_toned(soft, way, way), 0, 1))
    around = np.zeros(color.shape, np.float32)
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            if dy or dx:
                around += _moved(_moved(color, dy, 0), dx, 1) * (5 if (dy, dx) == (2, 0) else 1)
    ink = np.clip(color * 30 - around, 0, 1) @ _LUMA
    drawn = np.where((ink > v["outline"] / 100)[..., None], base, 0)
    return _joined(drawn, alpha)


def _pencil_sketch(texels, v):
    color, alpha = _straight(texels)
    soft, _alpha = _straight(_gauss(texels, v["size"]))
    soft = 1 - np.clip(_toned(soft, v["range"], v["range"]), 0, 1)
    grey, above = (np.clip(color, 0, 1) @ _LUMA)[..., None], (soft @ _LUMA)[..., None]
    made = np.where(above >= 1, 1, np.minimum(1, grey / np.maximum(1 - above, 1e-4)))
    return _joined(np.broadcast_to(made, color.shape), alpha)


_SCREEN: list = []


def _screen_order(u: np.ndarray, w: np.ndarray) -> np.ndarray:
    if not _SCREEN:
        at = np.arange(256) / 256
        form = (np.cos(2 * np.pi * at)[:, None] + np.cos(2 * np.pi * at)[None]) / 4 + 0.5
        _SCREEN.append(np.sort(form.ravel())[::64])
    form = (np.cos(2 * np.pi * u) + np.cos(2 * np.pi * w)) / 4 + 0.5
    return 1 - np.interp(form, _SCREEN[0], np.linspace(0, 1, len(_SCREEN[0]))).astype(np.float32)


def _halftone(place, v):
    x, y = place.grid()
    size, alpha = max(2.0, v["size"]), place.texels()[..., 3:].astype(np.float32) / 255
    planes = []
    for i, turn in enumerate((60, 30, 0) if v["mode"] == "color" else (0,)):
        c, s = math.cos(math.radians(v["angle"] + turn)), math.sin(math.radians(v["angle"] + turn))
        a, b = (x * c + y * s) / size, (y * c - x * s) / size
        ma, mb = np.round(a) * size, np.round(b) * size
        found = place.sample(np.round(ma * c - mb * s), np.round(ma * s + mb * c), area=size / 2).astype(np.float32)
        color = found[..., :3] / np.maximum(found[..., 3:], 1)
        value = color[..., i] if v["mode"] == "color" else color @ _LUMA
        soft = max(0.02, 1.6 / (size * place.scale))
        planes.append(np.clip((_screen_order(a, b) - (1 - value)) / soft + 0.5, 0, 1) if size * place.scale > 3 else value)
    if v["mode"] == "color":
        return _joined(np.stack(planes, -1), alpha)
    t = planes[0][..., None]
    return _joined(_bgr(v["ink"]) * (1 - t) + _bgr(v["paper"]) * t, alpha)


def _wind_reach(v) -> int:
    return math.ceil(v["strength"]) + 1


def _wind(place, v):
    reach = math.ceil(v["strength"] * place.scale) + 1
    texels = place.texels(reach)[reach:-reach].astype(np.float32)
    x, y = place.grid(reach)
    x, y = np.floor(x[reach:-reach] * place.scale), np.floor(y[reach:-reach] * place.scale)
    if v["to_left"]:
        texels, x = texels[:, ::-1], x[:, ::-1]
    length = _hash(x // 3, y, v["seed"]) ** 2 * v["strength"] * place.scale
    out = texels.copy()
    for step in range(1, reach):
        part = np.clip(1 - step / np.maximum(length[:, :-step], 1e-3), 0, 1)[..., None]
        np.maximum(out[:, step:], texels[:, :-step] * part, out[:, step:])
    if v["to_left"]:
        out = out[:, ::-1]
    return _bytes(out[:, reach:-reach])


_CENTER = Param("center", "Center", (0.0, 0.0), kind="point")
_FROM, _TO = Param("from", "First color", "first", kind="color"), Param("to", "Second color", "second", kind="color")


def _radius(default, high, label="Radius", low=0, key="radius") -> Param:
    return Param(key, label, float(default), low, high, "float", texels=True, unit="px", curved=high > 50)


def _amount(default, low=0, high=100, label="Amount", key="amount", unit="%") -> Param:
    return Param(key, label, default, low, high, unit=unit)


def _angle(default, label="Angle", key="angle") -> Param:
    return Param(key, label, float(default), -180, 180, "angle", unit="°")


def _length(default, high, label="Size", low=2, key="size") -> Param:
    return Param(key, label, float(default), low, high, "float", unit="px", curved=high > 100)


def _effect(id_: str, label: str, apply, menu: str, *params, **how) -> Filter:
    return Filter(id_, label, apply, params, "effect", premultiplied=True, menu=menu, **how)


def _at(id_: str, label: str, apply, menu: str, *params, **how) -> Filter:
    return _effect(id_, label, apply, menu, *params, placed=True, **{"draws": False, **how})


FILTERS.update({f.id: f for f in (
    _at("average", "Average", _average, "Blurs"),
    _effect("box_blur", "Box blur", _box_blur, "Blurs", _radius(8, 250), reach=lambda v: int(v["radius"]) + 2),
    _at("unfocus", "Unfocus", _unfocus, "Blurs", _radius(6, 200), reach=lambda v: _far(v["radius"])),
    _at("bokeh", "Bokeh", _bokeh, "Blurs", _radius(12, 100), _amount(30, label="Bright spots", key="light"),
        Param("shape", "Shape", "0", kind="choice", choices=(
            ("0", "Round"), ("5", "Pentagon"), ("6", "Hexagon"), ("8", "Octagon"))), reach=lambda v: _far(v["radius"] + 2)),
    _effect("motion_blur", "Motion blur", _motion_blur, "Blurs", _angle(25), _radius(20, 200, "Distance", key="distance"),
            Param("centered", "Centered", True, kind="bool"), reach=lambda v: math.ceil(v["distance"]) + 2),
    _at("radial_blur", "Radial blur", _radial_blur, "Blurs", Param("angle", "Angle", 6.0, 0, 180, "float", unit="°", curved=True), _CENTER,
        draws=True),
    _at("zoom_blur", "Zoom blur", _zoom_blur, "Blurs", _amount(20), _CENTER, draws=True),
    _at("surface_blur", "Surface blur", _surface_blur, "Blurs", _radius(6, 100), Param("threshold", "Threshold", 15, 1, 100),
        reach=lambda v: _far(v["radius"])),
    _at("fragment", "Fragment", _fragment, "Blurs", Param("count", "Fragments", 4, 2, 50), _length(8, 300, "Distance", 0, "distance"),
        _angle(0, "Rotation", "rotation"), draws=True),
    _at("median", "Median", _median, "Noise", _radius(5, 100), _amount(50, label="Percentile", key="share"),
        reach=lambda v: _far(v["radius"] + 2)),
    _at("polar", "Polar coordinates", _polar, "Distort", Param("way", "Direction", "polar", kind="choice", choices=(
        ("polar", "Rectangular to polar"), ("flat", "Polar to rectangular"))), draws=True),
    _at("ripple", "Ripple", _ripple, "Distort", _length(8, 200, "Amount", -200, "amount"), _length(80, 1000, "Wavelength"), draws=True),
    _at("wave", "Waves", _wave, "Distort", _length(10, 500, "Amplitude", 0, "amount"), _length(100, 2000, "Wavelength", key="length"),
        _angle(0, "Phase", "phase"),
        Param("form", "Shape", "sine", kind="choice", choices=(("sine", "Sine"), ("triangle", "Triangle"), ("square", "Square"))),
        Param("rings", "Rings around a point", False, kind="bool"), Param("angle", "Angle", 0.0, -180, 180, "angle", unit="°", when=("rings", (False,))),
        Param("center", "Center", (0.0, 0.0), kind="point", when=("rings", (True,))),
        Param("edge", "Edges", "clamp", kind="choice", choices=_EDGES), draws=True),
    _at("bulge", "Bulge", _bulge, "Distort", _amount(45, -200, 100), Param("size", "Size", 1.0, 0.05, 2, "float"), _CENTER, draws=True),
    _at("twist", "Twist", _twist, "Distort", _amount(30, -60, 60, unit=""), Param("size", "Size", 1.0, 0.05, 2, "float"), _CENTER, draws=True),
    _at("polar_inversion", "Polar inversion", _polar_inversion, "Distort", Param("amount", "Amount", 1.0, -4, 4, "float"), _CENTER,
        Param("edge", "Edges", "mirror", kind="choice", choices=_EDGES), draws=True),
    _at("tile_reflection", "Tile reflection", _tile_reflection, "Distort", _angle(30), _length(80, 2000, "Tile size"),
        _amount(8, -100, 100, "Curvature", "curvature", ""), draws=True),
    _at("dents", "Dents", _dents, "Distort", _length(50, 1000, "Scale", key="scale"), _amount(50, 0, 200, "Refraction", "refraction"),
        _amount(10, label="Roughness", key="roughness"), _amount(10, label="Tension", key="tension"), _SEED, draws=True),
    _at("frosted_glass", "Frosted glass", _frosted_glass, "Distort", _length(6, 200, "Scatter radius", 0, "radius"),
        _length(0, 200, "Smallest scatter radius", 0, "least"), _SEED, draws=True),
    _at("crystalize", "Crystallize", _crystalize, "Distort", _length(24, 1000, "Cell size"), _SEED, draws=True),
    _at("pixelate", "Pixelate", _pixelate, "Distort", Param("size", "Cell size", 16, 1, 1000, unit="px", curved=True), draws=True),
    _at("offset", "Offset", _offset, "Distort", Param("x", "Horizontal", 0, -8192, 8192, unit="px"), Param("y", "Vertical", 0, -8192, 8192, unit="px"),
        Param("edge", "Edges", "wrap", kind="choice", choices=_EDGES), draws=True),
    _effect("morphology", "Dilate / erode", _morphology, "Distort", Param("mode", "Mode", "dilate", kind="choice", choices=(
        ("dilate", "Dilate (brighter)"), ("erode", "Erode (darker)"), ("open", "Open"), ("close", "Close"))), _radius(3, 100),
        Param("shape", "Shape", "round", kind="choice", choices=(("round", "Round"), ("square", "Square"))),
        reach=lambda v: 2 * math.ceil(v["radius"]) + 2),
    _at("add_noise", "Add noise", _add_noise, "Noise", _amount(20), _amount(100, 0, 400, "Color saturation", "color"),
        _amount(100, label="Coverage", key="coverage"), Param("even", "Even distribution", False, kind="bool"), _SEED, fine=True),
    _at("reduce_noise", "Reduce noise", _reduce_noise, "Noise", _radius(6, 100), _amount(40, label="Strength", key="strength"),
        reach=lambda v: _far(v["radius"])),
    _effect("glow", "Glow", _glow, "Photo", _radius(6, 200), _amount(10, -100, 100, "Brightness", "brightness", ""),
            _amount(10, -100, 100, "Contrast", "contrast", ""), reach=lambda v: _gauss_reach(v["radius"])),
    _effect("high_pass", "High pass", _high_pass, "Photo", _radius(10, 250, low=0.1), reach=lambda v: _gauss_reach(v["radius"])),
    _at("sharpen_simple", "Sharpen (simple)", _sharpen_simple, "Photo", _amount(2, 1, 20, unit=""),
        reach=lambda v: _far(v["amount"] + 2)),
    _effect("soften_portrait", "Soften portrait", _soften_portrait, "Photo", _radius(10, 100, "Softness", key="softness"),
            _amount(0, -20, 20, "Lighting", "lighting", ""), _amount(10, 0, 20, "Warmth", "warmth", ""), reach=lambda v: _gauss_reach(v["softness"])),
    _at("vignette", "Vignette", _vignette, "Photo", _amount(100, label="Strength"), Param("size", "Radius", 1.0, 0.1, 4, "float"), _CENTER),
    _effect("drop_shadow", "Drop shadow", _drop_shadow, "Object",
            Param("x", "Horizontal", 16.0, -500, 500, "float", texels=True, unit="px"),
            Param("y", "Vertical", 16.0, -500, 500, "float", texels=True, unit="px"), _radius(12, 200, "Blur", key="blur"),
            Param("color", "Color", "#000000", kind="color"), _amount(60, label="Opacity", key="opacity"),
            Param("only", "Only the shadow", False, kind="bool"), reach=_shadow_reach),
    _effect("object_outline", "Outline around objects", _object_outline, "Object", _radius(10, 200, "Width", key="width"),
            _radius(0, 100, "Softness", key="soft"), Param("color", "Color", "first", kind="color"), reach=_outline_reach),
    _at("clouds", "Clouds", _clouds, "Render", _length(250, 4000, "Scale", key="scale"), Param("roughness", "Roughness", 0.5, 0, 1, "float"),
        _FROM, _TO, _BLEND, _SEED, draws=True),
    _at("turbulence", "Turbulence", _turbulence, "Render", _length(250, 4000, "Scale", key="scale"), Param("octaves", "Detail", 5, 1, 10),
        Param("form", "Shape", "folded", kind="choice", choices=(("folded", "Turbulence"), ("soft", "Soft"))),
        Param("colored", "Many colors", True, kind="bool"),
        *(Param(p.key, p.label, p.default, kind="color", when=("colored", (False,))) for p in (_FROM, _TO)), _BLEND, _SEED, draws=True),
    _at("checkerboard", "Checkerboard", _checkerboard, "Render", _length(64, 2000, "Cell size", 1), _FROM, _TO, _BLEND, draws=True),
    _at("stripes", "Stripes", _stripes, "Render", _length(64, 4000, "Width", 1, "width"), _length(64, 4000, "Gap", 0, "gap"), _angle(45),
        _FROM, Param("fill", "Second color between them", True, kind="bool"),
        Param("to", "Second color", "second", kind="color", when=("fill", (True,))), _BLEND, draws=True),
    _at("grid_lines", "Grid of lines", _grid_lines, "Render", _length(128, 4000, "Spacing", 2, "spacing"), _length(4, 500, "Line width", 1, "width"),
        _angle(0), _FROM, _BLEND, draws=True),
    _at("julia", "Julia fractal", _julia, "Render", Param("factor", "Factor", 4.0, 1, 10, "float"), Param("zoom", "Zoom", 1.0, 0.1, 50, "float", curved=True),
        _angle(0), _BLEND, draws=True),
    _at("mandelbrot", "Mandelbrot fractal", _mandelbrot, "Render", Param("factor", "Factor", 1, 1, 10), Param("zoom", "Zoom", 10.0, 0, 100, "float"),
        _angle(0), Param("invert", "Invert colors", False, kind="bool"), _BLEND, draws=True),
    _effect("edge_detect", "Edge detect", _edge_detect, "Stylize",
            Param("way", "Edges", "angle", kind="choice", choices=(("angle", "Towards an angle"), ("all", "All"))),
            Param("angle", "Angle", 45.0, -180, 180, "angle", unit="°", when=("way", ("angle",))),
            Param("both", "Both sides", False, kind="bool", when=("way", ("angle",))), _amount(100, 0, 500),
            Param("invert", "On white", False, kind="bool"), reach=lambda v: 2, fine=True),
    _effect("emboss", "Emboss", _emboss, "Stylize", _angle(45), Param("height", "Height", 2, 1, 100, "float", texels=True, unit="px", curved=True),
            _amount(100, 0, 500), Param("colored", "Keep the colors", False, kind="bool"), reach=lambda v: math.ceil(v["height"]) + 2),
    _effect("relief", "Relief", _relief, "Stylize", _angle(45), reach=lambda v: 2, fine=True),
    _at("outline", "Outline drawing", _outline, "Stylize", _radius(3, 100, "Thickness", 1, "thickness"), _amount(50, label="Intensity", key="intensity"),
        reach=lambda v: _far(v["thickness"] + 2)),
    _effect("oil_painting", "Oil painting", _oil_painting, "Artistic", Param("size", "Brush size", 3, 1, 12, "float", texels=True, unit="px"),
            Param("coarseness", "Coarseness", 50, 3, 100), reach=lambda v: math.ceil(v["size"]) + 2),
    _effect("ink_sketch", "Ink sketch", _ink_sketch, "Artistic", _amount(50, 0, 99, "Ink outline", "outline"), _amount(50, label="Coloring", key="coloring"),
            Param("scale", "Glow size", 1.0, 0.2, 10, "float", texels=True), reach=lambda v: _gauss_reach(6 * v["scale"]) + 3, fine=True),
    _effect("pencil_sketch", "Pencil sketch", _pencil_sketch, "Artistic", _radius(4, 100, "Pencil tip size", 0.5, "size"),
            _amount(0, -20, 20, "Color range", "range", ""), reach=lambda v: _gauss_reach(v["size"])),
    _at("halftone", "Halftone", _halftone, "Stylize", _length(16, 1000, "Cell size", 4), _angle(15),
        Param("mode", "Colors", "color", kind="choice", choices=(("color", "Every color channel"), ("two", "Two colors"))),
        Param("ink", "Dots", "first", kind="color", when=("mode", ("two",))),
        Param("paper", "Background", "second", kind="color", when=("mode", ("two",)))),
    _at("pointillize", "Pointillize", _pointillize, "Stylize", _length(16, 1000, "Cell size", 3), Param("paper", "Background", "second", kind="color"), _SEED),
    _at("wind", "Wind", _wind, "Stylize", _length(40, 300, "Strength", 1, "strength"), Param("to_left", "From the right", False, kind="bool"), _SEED,
        reach=_wind_reach),
)})
