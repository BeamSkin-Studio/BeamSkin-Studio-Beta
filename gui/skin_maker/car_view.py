from __future__ import annotations

import math
import os
from time import perf_counter
from typing import Optional

import numpy as np
from PySide6.QtCore import QFile, QIODevice, QPoint, QPointF, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QRhi, QRhiBuffer, QRhiColorAttachment, QRhiCommandBuffer, QRhiDepthStencilClearValue, QRhiGraphicsPipeline,
                           QRhiReadbackDescription, QRhiReadbackResult, QRhiRenderBuffer, QRhiSampler, QRhiShaderResourceBinding,
                           QRhiShaderStage, QRhiTexture, QRhiTextureRenderTargetDescription, QRhiTextureSubresourceUploadDescription,
                           QRhiTextureUploadDescription, QRhiTextureUploadEntry, QRhiVertexInputAttribute, QRhiVertexInputBinding,
                           QRhiVertexInputLayout, QRhiViewport, QShader)
from PySide6.QtWidgets import QLabel, QRhiWidget

from core.skin_maker import fast
from core.skin_maker.layers import COLOR, PALETTE
from core.skin_maker.tiles import TILE, _halve, empty, image_of
from core.skin_maker.vehicle import MAIN, SECOND, Scene
from gui.skin_maker.kit import COLORS, L, shader_folder, sound
from gui.theme import font

_SLOTS = (MAIN, SECOND)
_BUSY_S = 0.045
_IDLE_S = (0.005, 0.014)
_LONG_MS = 500
_QUIET_MS = 60
_FEW = 24
_AT_ONCE, _UNSEEN = 48, 16
_PIECE = 48 << 20
_COARSE = 4
_NONE = 255
_BACK = QColor(38, 40, 44)
_VIEWS = {"front": (0, 0.05), "back": (math.pi, 0.05), "left": (math.pi / 2, 0.05), "right": (-math.pi / 2, 0.05),
          "top": (math.pi / 2, 1.54), "corner": (0.65, 0.24)}
_VERTEX, _PIXEL = QRhiShaderResourceBinding.StageFlag.VertexStage, QRhiShaderResourceBinding.StageFlag.FragmentStage


def usable() -> bool:
    try:
        return os.path.isfile(os.path.join(shader_folder(), "car.frag.qsb"))
    except Exception:
        return False


def _shader(name: str) -> QShader:
    file = QFile(os.path.join(shader_folder(), name + ".qsb"))
    if not file.open(QIODevice.OpenModeFlag.ReadOnly):
        raise FileNotFoundError(name)
    shader = QShader.fromSerialized(file.readAll())
    if not shader.isValid():
        raise ValueError(f"{name} is damaged")
    return shader


def _unit(a: np.ndarray) -> np.ndarray:
    return a / (np.linalg.norm(a) or 1)


def _perspective(fov: float, aspect: float, near: float, far: float) -> np.ndarray:
    f, d = 1 / math.tan(fov / 2), 1 / (near - far)
    return np.array([[f / aspect, 0, 0, 0], [0, f, 0, 0], [0, 0, (far + near) * d, 2 * far * near * d], [0, 0, -1, 0]])


class _Camera:
    def __init__(self):
        self.yaw, self.pitch, self.distance = *_VIEWS["corner"], 6.0
        self.target, self.fov = np.array([0, 0.7, 0]), math.radians(32)
        self.half = self.middle = None
        self.size, self.bottom, self.fitted = 5.0, 0.0, True

    def take(self, low, high) -> None:
        low, high = np.asarray(low, float), np.asarray(high, float)
        self.half, self.middle = (high - low) / 2, (high + low) / 2
        self.size, self.bottom = float(np.linalg.norm(self.half)) * 2, float(low[1])

    def eye(self) -> np.ndarray:
        flat = self.distance * math.cos(self.pitch)
        return self.target + np.array([flat * math.sin(self.yaw), self.distance * math.sin(self.pitch), flat * math.cos(self.yaw)])

    def axes(self) -> tuple:
        z = _unit(self.eye() - self.target)
        x = _unit(np.cross([0, 1, 0], z))
        return x, np.cross(z, x), z

    def matrix(self, w: int, h: int, spot: Optional[tuple] = None) -> np.ndarray:
        projection = _perspective(self.fov, w / h, max(0.02, self.distance * 0.02), self.distance + self.size * 12)
        if spot is not None:
            x, y = 2 * (spot[0] + 0.5) / w - 1, 1 - 2 * (spot[1] + 0.5) / h
            projection = np.array([[w, 0, 0, -x * w], [0, h, 0, -y * h], [0, 0, 1, 0], [0, 0, 0, 1.0]]) @ projection
        x, y, z = self.axes()
        eye, view = self.eye(), np.eye(4)
        view[:3, :3] = x, y, z
        view[:3, 3] = -x @ eye, -y @ eye, -z @ eye
        return projection @ view

    def look(self, name: str) -> None:
        self.yaw, self.pitch = _VIEWS.get(name, _VIEWS["corner"])
        self.fitted = True

    def fit(self, w: int, h: int) -> None:
        if self.middle is None:
            return
        self.target = self.middle.copy()
        x, y, z = self.axes()
        tall = math.tan(self.fov / 2)
        wide = tall * max(0.3, w / max(1, h))
        self.distance = 0.5
        for i in range(8):
            corner = np.array([half if i >> axis & 1 else -half for axis, half in enumerate(self.half)])
            self.distance = max(self.distance, corner @ z + 1.04 * abs(corner @ x) / wide, corner @ z + 1.04 * abs(corner @ y) / tall)


class _Skin:

    def __init__(self, width: int, height: int, level: int, tiled: int):
        self.width, self.height, self.level, self.tiled = width, height, level, tiled
        self.stale = [np.ones((-(-(height >> i or 1) // TILE), -(-(width >> i or 1) // TILE)), bool) for i in range(tiled)]
        self.texture: Optional[QRhiTexture] = None

    def forget(self) -> None:
        for stale in self.stale:
            stale[:] = True

    def mark(self, area: QRect) -> None:
        for i, stale in enumerate(self.stale):
            by = self.level + i
            left, top = max(0, (area.left() >> by) - 2) // TILE, max(0, (area.top() >> by) - 2) // TILE
            stale[top:((area.bottom() >> by) + 2) // TILE + 1, left:((area.right() >> by) + 2) // TILE + 1] = True

    def waiting(self) -> int:
        return sum(int(np.count_nonzero(stale)) for stale in self.stale)

    def fresh(self) -> np.ndarray:
        rows, columns = self.stale[0].shape
        out, right = np.full((rows, columns), _NONE, np.uint8), np.ones((rows, columns), bool)
        for i in range(self.tiled - 1, -1, -1):
            stale = self.stale[i]
            if stale.any():
                right &= ~(stale if not i else np.repeat(np.repeat(stale, 1 << i, 0), 1 << i, 1)[:rows, :columns])
            out[right] = i
        return out

    def wanted(self, need: Optional[np.ndarray]) -> list:
        out = []
        for i in range(self.tiled):
            stale = self.stale[i]
            if need is not None:
                if i:
                    rows, columns = need.shape
                    need = np.pad(need, ((0, rows & 1), (0, columns & 1)), constant_values=_NONE)
                    need = np.minimum(np.minimum(need[::2, ::2], need[1::2, ::2]), np.minimum(need[::2, 1::2], need[1::2, 1::2]))
                stale = stale & (need[:stale.shape[0], :stale.shape[1]] <= i)
            rows, columns = np.nonzero(stale)
            out.append([(i, int(y), int(x)) for y, x in zip(rows, columns)])
        return [tile for size in reversed(out) for tile in size]


class _Feed:

    def __init__(self, document, slot: str):
        self.document, self.slot, self.skins = document, slot, {}
        self.table: Optional[QRhiTexture] = None
        self.table_old = True

    def start(self, side: int) -> list:
        document, level = self.document, 0
        while max(document.width, document.height) >> level > side:
            level += 1
        old = [skin.texture for skin in self.skins.values() if skin.texture is not None] + ([self.table] if self.table is not None else [])
        size = max(1, -(-document.width >> level)), max(1, -(-document.height >> level))
        self.skins = {channel: _Skin(*size, level, max(1, document.levels - level + 1)) for channel in (
            (COLOR, PALETTE) if document.colorable else (COLOR,))}
        self.table, self.table_old = None, True
        return old

    def mark(self, area: QRect) -> None:
        area = area.intersected(self.document.rect)
        if not area.isEmpty():
            for skin in self.skins.values():
                skin.mark(area)
            self.table_old = True


class _Car:

    def __init__(self, scene: Scene, keep_camera: bool):
        self.scene, self.keep_camera = scene, keep_camera
        self.vertices = self.numbers = self.materials = None
        self.textures: list = []
        self.runs = []
        for part in scene.parts:
            last = self.runs[-1] if self.runs else None
            if last and last[2] == part["material"] and last[0] + last[1] == part["first"]:
                last[1] += part["count"]
            else:
                self.runs.append([part["first"], part["count"], part["material"]])
        blended = [bool(m["blend"]) for m in scene.materials]
        self.runs = [r for r in self.runs if not blended[r[2]]] + [r for r in self.runs if blended[r[2]]]

    def resources(self) -> list:
        return [r for r in (self.vertices, self.numbers, self.materials, *self.textures) if r is not None]


def _bounds(scene: Scene) -> tuple:
    skin = [p for p in scene.parts if p["skin"]] or scene.parts
    shown = np.concatenate([scene.vertices[p["first"]:p["first"] + p["count"], :3] for p in skin])
    low, high = shown.min(0), shown.max(0)
    low[1] = min(low[1], float(np.quantile(scene.vertices[:, 1], 0.0005)))
    return low, high


@sound
class CarView(QRhiWidget):
    in_browser = False
    ready = Signal()
    failed = Signal(str)
    loaded = Signal()
    picked = Signal(dict)
    hovered = Signal(dict)
    located = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scene: Optional[Scene] = None
        self.detail = 4096
        self._camera = _Camera()
        self._feeds: dict = {}
        self._links: dict = {}
        self._options = {"showPaint": True, "plain": False, "picking": False}
        self._paints: Optional[list] = None
        self._cursor: Optional[tuple] = None
        self._rhi = self._car = self._coming = None
        self._shared: dict = {}
        self._bindings: dict = {}
        self._materials_old, self._gone = True, []
        self._need: dict = {}
        self._need_for = None
        self._asked: list = []
        self._held: list = []
        self._drag: Optional[dict] = None
        self._limit, self._works = 16384, False
        self.spent: dict = {}
        self.setSampleCount(4)
        self.setMinimumSize(240, 180)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._note = QLabel(L("Loading the 3D view..."), self)
        self._note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._note.setWordWrap(True)
        self._note.setFont(font(11))
        self._note.setStyleSheet(f"color:{COLORS['text_secondary']};background:{_BACK.name()};padding:16px;")
        self._later = QTimer(self)
        self._later.setSingleShot(True)
        self._later.timeout.connect(self.update)
        self._hover = QTimer(self)
        self._hover.setSingleShot(True)
        self._hover.setInterval(30)
        self._hover.timeout.connect(self._look_up_hover)
        self._changed_at = 0.0
        self.renderFailed.connect(lambda: self._fail(""))

    def start(self) -> None:
        self.update()

    def stop(self) -> None:
        self._later.stop()
        self._hover.stop()
        for slot in list(self._feeds):
            self.set_document(None, slot)
        self.scene = self._coming = None

    def _fail(self, why: str) -> None:
        print(f"[WARNING] skin_maker: no 3D view: {why}")
        self._works = False
        self._note.setText(L("The 3D view could not be started. You can still edit and export the skin.") + (f"\n\n{why}" if why else ""))
        self._note.show()
        self.failed.emit(why)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._note.setGeometry(self.rect())
        if self._camera.fitted:
            self._camera.fit(self.width(), self.height())

    def set_scene(self, scene: Scene, keep_camera: bool = False) -> None:
        self.scene, self._coming = scene, _Car(scene, keep_camera)
        self.update()

    def set_paints(self, paints: Optional[list]) -> None:
        self._paints = paints
        self.update()

    def set_option(self, name: str, value) -> None:
        self._options[name] = value
        if name == "picking" and not self._drag:
            self.setCursor(Qt.CursorShape.CrossCursor if value else Qt.CursorShape.OpenHandCursor)
        self.update()

    def set_view(self, name: str) -> None:
        self._camera.look(name)
        self._camera.fit(self.width(), self.height())
        self.update()

    def set_cursor(self, slot: str = "", u: float = 0, v: float = 0, radius: float = 0) -> None:
        cursor = (u, v, radius, _SLOTS.index(slot) + 1) if slot in _SLOTS else None
        if cursor != self._cursor:
            self._cursor = cursor
            self.update()

    def face(self, at: list, normal: list) -> None:
        camera = self._camera
        camera.fitted, camera.target = False, np.array(at, float)
        camera.yaw = math.atan2(normal[0], normal[2])
        camera.pitch = max(-0.2, min(1.45, math.asin(max(-1, min(1, normal[1])))))
        camera.distance = min(camera.distance, camera.size * 0.9)
        self.update()

    def set_document(self, document, slot: str = MAIN) -> None:
        feed = self._feeds.get(slot)
        if feed is not None and feed.document is document:
            return
        if feed is not None:
            changed, resized = self._links.pop(slot)
            feed.document.changed.disconnect(changed)
            feed.document.resized.disconnect(resized)
            self._gone += [skin.texture for skin in feed.skins.values() if skin.texture is not None] + ([feed.table] if feed.table is not None else [])
            del self._feeds[slot]
            self._skin_new()
        if document is None:
            return
        feed = self._feeds[slot] = _Feed(document, slot)

        def changed(area):
            feed.mark(area)
            self._changed_at = perf_counter()
            self.update()

        def resized():
            self._restart(slot)
        self._links[slot] = changed, resized
        document.changed.connect(changed)
        document.resized.connect(resized)
        self._restart(slot)

    def refresh(self) -> None:
        for slot in list(self._feeds):
            self._restart(slot)

    def _restart(self, slot: str) -> None:
        self._gone += self._feeds[slot].start(min(self.detail, self._limit))
        self._skin_new()

    def _skin_new(self) -> None:
        self._bindings, self._materials_old, self._need_for = {}, True, None
        self.update()

    def shows(self, document) -> list:
        return [slot for slot, feed in self._feeds.items() if feed.document is document]

    def is_up_to_date(self) -> bool:
        return self._works and self._coming is None and not any(s.waiting() for f in self._feeds.values() for s in f.skins.values())

    def initialize(self, cb):
        try:
            if self.rhi() is not self._rhi and self._rhi is not None and self._shared:
                self.releaseResources()
            self._rhi = self.rhi()
            self._limit = self._rhi.resourceLimit(QRhi.ResourceLimit.TextureSizeMax)
            if not self._shared:
                self._make_shared()
            if not self._works:
                self._works = True
                QTimer.singleShot(0, self, self.ready.emit)
        except Exception as e:
            self._shared = {}
            why = f"{type(e).__name__}: {e}"
            QTimer.singleShot(0, self, lambda: self._fail(why))

    def releaseResources(self):
        for car in (self._car, self._coming):
            if car is not None:
                _destroy(car.resources())
        for feed in self._feeds.values():
            _destroy([skin.texture for skin in feed.skins.values()] + [feed.table])
            for skin in feed.skins.values():
                skin.texture = None
                skin.forget()
            feed.table, feed.table_old = None, True
        _destroy(list(self._bindings.values()) + list(self._shared.values()) + self._gone)
        if self.scene is not None and (self._coming is not None or self._car is not None):
            self._coming = _Car(self.scene, self._coming.keep_camera if self._coming is not None else True)
        self._shared, self._bindings, self._gone, self._car, self._rhi = {}, {}, [], None, None
        self._need_for = None

    def _buffer(self, kind, use, size: int):
        buffer = self._rhi.newBuffer(kind, use, size)
        if not buffer.create():
            raise RuntimeError(f"no buffer of {size} bytes")
        return buffer

    def _texture(self, format_, w: int, h: int, flags=QRhiTexture.Flag(0)):
        texture = self._rhi.newTexture(format_, QSize(w, h), 1, flags)
        return texture if texture.create() else None

    def _make_shared(self) -> None:
        rhi, made = self._rhi, {}
        self._shared = made
        dynamic, uniform = QRhiBuffer.Type.Dynamic, QRhiBuffer.UsageFlag.UniformBuffer
        made["frame"], made["floor"], made["spot"] = (self._buffer(dynamic, uniform, size) for size in (224, 80, 64))
        made["ground"] = self._buffer(QRhiBuffer.Type.Immutable, QRhiBuffer.UsageFlag.VertexBuffer, 32)
        filters, address = QRhiSampler.Filter, QRhiSampler.AddressMode
        made["smooth"] = rhi.newSampler(filters.Linear, filters.Linear, filters.Linear, address.Repeat, address.Repeat)
        made["exact"] = rhi.newSampler(filters.Nearest, filters.Nearest, getattr(filters, "None_", filters(0)), address.ClampToEdge, address.ClampToEdge)
        for name in ("smooth", "exact"):
            made[name].create()
        rgba = QRhiTexture.Format.RGBA8
        for name in ("white", "clear", "nothing"):
            made[name] = self._texture(rgba, 1, 1)
        made["picks"] = self._target("pick", [QRhiTexture.Format.RGBA32F] * 2, 1, 1)
        frame, stages = made["frame"], _VERTEX | _PIXEL
        made["floor_uses"] = self._uses([QRhiShaderResourceBinding.uniformBuffer(0, stages, made["floor"])])
        made["pick_uses"] = self._uses([QRhiShaderResourceBinding.uniformBuffer(0, _VERTEX, made["spot"])])
        corner = QRhiVertexInputAttribute.Format
        flat, model = QRhiVertexInputLayout(), QRhiVertexInputLayout()
        flat.setBindings([QRhiVertexInputBinding(8)])
        flat.setAttributes([QRhiVertexInputAttribute(0, 0, corner.Float2, 0)])
        model.setBindings([QRhiVertexInputBinding(40)])
        model.setAttributes([QRhiVertexInputAttribute(0, 0, corner.Float3, 0), QRhiVertexInputAttribute(0, 1, corner.Float3, 12),
                             QRhiVertexInputAttribute(0, 2, corner.Float4, 24)])
        numbered = QRhiVertexInputLayout()
        numbered.setBindings([QRhiVertexInputBinding(40), QRhiVertexInputBinding(4)])
        numbered.setAttributes([QRhiVertexInputAttribute(0, 0, corner.Float3, 0), QRhiVertexInputAttribute(0, 2, corner.Float4, 24),
                                QRhiVertexInputAttribute(1, 3, corner.Float, 0)])
        self._layouts = {"floor": flat, "car": model, "need": model, "pick": numbered}
        self._frame_binding = QRhiShaderResourceBinding.uniformBuffer(0, stages, frame)
        batch = rhi.nextResourceUpdateBatch()
        batch.uploadStaticBuffer(made["ground"], np.float32([-1, -1, 1, -1, -1, 1, 1, 1]).tobytes())
        for name, value in (("white", 255), ("clear", 0), ("nothing", _NONE)):
            batch.uploadTexture(made[name], _put(0, bytes([value]) * 4))
        self._first_batch = batch

    def _target(self, name: str, formats: list, w: int, h: int):
        made, flags = self._shared, QRhiTexture.Flag.RenderTarget | QRhiTexture.Flag.UsedAsTransferSource
        old = [made.pop(key) for key in list(made) if key.startswith(name + ".")]
        self._gone += old + ([made.pop(name + "s")] if name + "s" in made else [])
        what, attachments = QRhiTextureRenderTargetDescription(), []
        for i, format_ in enumerate(formats):
            made[f"{name}.{i}"] = texture = self._texture(format_, w, h, flags)
            attachments.append(QRhiColorAttachment(texture))
        what.setColorAttachments(attachments)
        made[name + ".depth"] = depth = self._rhi.newRenderBuffer(QRhiRenderBuffer.Type.DepthStencil, QSize(w, h), 1)
        depth.create()
        what.setDepthStencilBuffer(depth)
        target = self._rhi.newTextureRenderTarget(what)
        made[name + ".pass"] = passes = target.newCompatibleRenderPassDescriptor()
        target.setRenderPassDescriptor(passes)
        target.create()
        return target

    def _uses(self, bindings: list):
        uses = self._rhi.newShaderResourceBindings()
        uses.setBindings(bindings)
        uses.create()
        return uses

    def _pipeline(self, kind: str, uses, passes, samples: int, both_sides: bool = True, blended: bool = False):
        name = f"pipeline {kind} {both_sides} {blended} {samples}"
        found = self._shared.get(name)
        if found is not None:
            return found
        line = self._rhi.newGraphicsPipeline()
        vertex, pixel = {"floor": ("floor.vert", "floor.frag"), "car": ("car.vert", "car.frag"), "need": ("car.vert", "need.frag"),
                         "pick": ("pick.vert", "pick.frag")}[kind]
        line.setShaderStages([QRhiShaderStage(QRhiShaderStage.Type.Vertex, _shader(vertex)),
                              QRhiShaderStage(QRhiShaderStage.Type.Fragment, _shader(pixel))])
        blends = []
        for _ in range(2 if kind == "pick" else 1):
            blend = QRhiGraphicsPipeline.TargetBlend()
            if blended:
                factor = QRhiGraphicsPipeline.BlendFactor
                blend.enable = True
                blend.srcColor, blend.dstColor = factor.SrcAlpha, factor.OneMinusSrcAlpha
                blend.srcAlpha, blend.dstAlpha = factor.Zero, factor.One
            blends.append(blend)
        line.setTargetBlends(blends)
        line.setTopology(QRhiGraphicsPipeline.Topology.TriangleStrip if kind == "floor" else QRhiGraphicsPipeline.Topology.Triangles)
        line.setCullMode(QRhiGraphicsPipeline.CullMode(0) if both_sides else QRhiGraphicsPipeline.CullMode.Back)
        line.setDepthTest(True)
        line.setDepthWrite(not blended)
        line.setDepthOp(QRhiGraphicsPipeline.CompareOp.LessOrEqual)
        line.setSampleCount(samples)
        line.setVertexInputLayout(self._layouts[kind])
        line.setShaderResourceBindings(uses)
        line.setRenderPassDescriptor(passes)
        if not line.create():
            raise RuntimeError(f"no pipeline for {kind}")
        self._shared[name] = line
        return line

    def render(self, cb):
        if not self._shared:
            return
        started = perf_counter()
        self._held.clear()
        _destroy(self._gone)
        self._gone = []
        rhi, target = self._rhi, self.renderTarget()
        size = target.pixelSize()
        w, h = size.width(), size.height()
        batch = getattr(self, "_first_batch", None) or rhi.nextResourceUpdateBatch()
        self._first_batch = None
        if self._coming is not None:
            self._bring_car(batch)
        car, again = self._car, False
        clear, deep = _BACK, QRhiDepthStencilClearValue(1.0, 0)
        if car is None:
            cb.beginPass(target, clear, deep, batch)
            cb.endPass()
            if self._coming is not None:
                QTimer.singleShot(0, self, self.update)
            return
        skins = [(feed, channel, skin) for feed in self._feeds.values() for channel, skin in feed.skins.items()]
        self._make_textures(skins)
        batch = self._take_frame(batch, car, w, h)
        waiting = sum(skin.waiting() for _f, _c, skin in skins)
        self.spent = {"begin": perf_counter() - started, "tiles": 0}
        if waiting:
            key = (self._camera.matrix(w, h).tobytes(), w, h)
            if waiting > _FEW and self._need_for != key:
                batch = self._find_need(cb, batch, car, w, h)
                self._need_for = key
            self.spent["need"] = perf_counter() - started - self.spent["begin"]
            again = self._bring_tiles(batch, skins, waiting)
            self.spent["make"] = perf_counter() - started - self.spent["begin"] - self.spent["need"]
        for feed in self._feeds.values():
            if feed.table_old:
                self._bring_table(batch, feed)
        cb.beginPass(target, clear, deep, batch)
        cb.setViewport(QRhiViewport(0, 0, w, h))
        self._draw(cb, car, target)
        cb.endPass()
        if self._asked:
            self._look_up(cb, car, w, h)
        self.spent["all"] = perf_counter() - started
        if again or self._coming is not None:
            QTimer.singleShot(0, self, self.update)
        elif waiting and any(skin.waiting() for _f, _c, skin in skins):
            self._later.start(0 if perf_counter() - self._changed_at > _QUIET_MS / 1000 else _QUIET_MS)

    def _bring_car(self, batch) -> None:
        car, scene, left = self._coming, self._coming.scene, _PIECE
        static, use = QRhiBuffer.Type.Immutable, QRhiBuffer.UsageFlag
        if car.vertices is None:
            car.vertices = self._buffer(static, use.VertexBuffer, scene.vertices.nbytes)
            batch.uploadStaticBuffer(car.vertices, memoryview(np.ascontiguousarray(scene.vertices)).cast("B"))
            numbers = np.repeat(np.arange(len(scene.parts), dtype=np.float32), [p["count"] for p in scene.parts])
            car.numbers = self._buffer(static, use.VertexBuffer, numbers.nbytes)
            batch.uploadStaticBuffer(car.numbers, numbers.tobytes())
            car.step = self._rhi.ubufAligned(112)
            car.materials = self._buffer(QRhiBuffer.Type.Dynamic, use.UniformBuffer, car.step * max(1, len(scene.materials)))
            left -= scene.vertices.nbytes
        while len(car.textures) < len(scene.textures) and left > 0:
            texels = scene.textures[len(car.textures)]
            if texels is None:
                car.textures.append(None)
                continue
            w, h, data, _color = texels
            texture = self._texture(QRhiTexture.Format.RGBA8, w, h, QRhiTexture.Flag.MipMapped | QRhiTexture.Flag.UsedWithGenerateMips)
            car.textures.append(texture)
            if texture is not None:
                batch.uploadTexture(texture, _put(0, data))
                batch.generateMips(texture)
            left -= len(data)
        if len(car.textures) < len(scene.textures):
            return
        if self._car is not None:
            self._gone += self._car.resources()
        self._gone += list(self._bindings.values())
        self._car, self._coming, self._bindings, self._materials_old, self._need_for = car, None, {}, True, None
        self._camera.take(*_bounds(scene))
        if not car.keep_camera:
            self._camera.look("corner")
        if self._camera.fitted:
            self._camera.fit(self.width(), self.height())
        self._note.hide()
        QTimer.singleShot(0, self, self.loaded.emit)

    def _make_textures(self, skins: list) -> None:
        for feed, _channel, skin in skins:
            if skin.texture is None:
                skin.texture = self._texture(QRhiTexture.Format.BGRA8, skin.width, skin.height, QRhiTexture.Flag.MipMapped)
                if skin.texture is None:
                    side = max(skin.width, skin.height) // 2
                    if side >= 512:
                        print(f"[WARNING] skin_maker 3D: no room for a skin of {skin.width} x {skin.height}")
                        self._limit = side
                        QTimer.singleShot(0, self, self.refresh)
                    continue
                self._bindings = {}
            if feed.table is None:
                rows, columns = next(iter(feed.skins.values())).stale[0].shape
                feed.table, feed.table_old = self._texture(QRhiTexture.Format.RGBA8, columns, rows), True

    def _take_frame(self, batch, car: _Car, w: int, h: int):
        rhi, camera, options = self._rhi, self._camera, self._options
        clip = np.array(rhi.clipSpaceCorrMatrix().data()).reshape(4, 4).T
        matrix, eye = clip @ camera.matrix(w, h), camera.eye()
        paints = self._paints or car.scene.paints
        sizes = [1.0] * 4
        for slot, feed in self._feeds.items():
            skin, i = next(iter(feed.skins.values())), _SLOTS.index(slot)
            sizes[2 * i:2 * i + 2] = skin.width, skin.height
        self._small = max(1, -(-w // _COARSE)), max(1, -(-h // _COARSE))
        frame = np.concatenate([
            matrix.T.ravel(), eye, [1.0 if rhi.isYUpInFramebuffer() else -1.0],
            *([*p["color"][:3], 1.0] for p in paints[:3]), *([p["roughness"], p["metallic"], p["coat"], p["coat_roughness"]] for p in paints[:3]),
            self._cursor or (0, 0, 0, 0), [float(options["plain"]), float(options["showPaint"]), w / self._small[0], 0], sizes])
        batch.updateDynamicBuffer(self._shared["frame"], 0, frame.astype(np.float32).tobytes())
        batch.updateDynamicBuffer(self._shared["floor"], 0, np.concatenate([
            matrix.T.ravel(), [camera.bottom - 0.004, camera.size * 2.2, camera.half[0], camera.half[2]]]).astype(np.float32).tobytes())
        if self._materials_old:
            self._materials_old = False
            batch.updateDynamicBuffer(car.materials, 0, b"".join(
                self._numbers_of(car, m).ljust(car.step, b"\0") for m in car.scene.materials) or b"\0" * car.step)
        return batch

    def _numbers_of(self, car: _Car, m: dict) -> bytes:
        feed = self._feeds.get(m["slot"]) if m["slot"] else None
        bits, colors, surfaces = [0, 0], [(0, 0, 0, 1)] * 2, [(0.5, 0, 0, 0.05)] * 2
        textures, given = car.textures, car.scene.textures

        def there(map_):
            return map_ is not None and textures[map_["id"]] is not None
        for i, layer in enumerate(m["layers"][:2]):
            b = 1
            if layer["skin"]:
                b |= 2048
                if feed is not None:
                    b |= 2 | 4 | 8 | 16
                    if PALETTE in feed.skins:
                        b |= 128 | 256 | 512
            else:
                if there(layer["base"]):
                    b |= 2 | (4 if layer["base"]["uv"] else 0) | (8 if given[layer["base"]["id"]][3] else 0)
                if there(layer["palette"]):
                    b |= 128 | (256 if layer["palette"]["uv"] else 0)
                elif layer["painted"]:
                    b |= 1024
            if there(layer["mask"]):
                b |= 32 | (64 if layer["mask"]["uv"] else 0)
            bits[i] = b
            colors[i] = (*layer["color"][:3], layer["opacity"])
            surfaces[i] = (layer["roughness"], layer["metallic"], layer["coat"], layer["coat_roughness"])
        if not m["layers"]:
            bits[0], colors[0], surfaces[0] = 1, (0.05, 0.05, 0.055, 1), (0.55, 0, 0, 0.05)
        maps = [(2 if m[k]["uv"] else 1) if there(m[k]) else 0 for k in ("normal", "ao", "roughness", "metallic")]
        cut = (m["cutout"] or 0, float(bool(m["blend"])), float(bool(m["glass"])), float(_SLOTS.index(m["slot"]) if m["slot"] else 0))
        return np.float32([*colors[0], *colors[1], *surfaces[0], *surfaces[1], *cut]).tobytes() + np.int32([*maps, *bits, 0, 0]).tobytes()

    def _binding(self, car: _Car, number: int):
        found = self._bindings.get(number)
        if found is not None:
            return found
        m, made, bind = car.scene.materials[number], self._shared, QRhiShaderResourceBinding
        feed = self._feeds.get(m["slot"]) if m["slot"] else None

        def of(map_, other="white"):
            return (car.textures[map_["id"]] if map_ is not None else None) or made[other]

        def live(channel, other):
            skin = feed.skins.get(channel) if feed is not None else None
            return skin.texture if skin is not None and skin.texture is not None else made[other]
        rows = [self._frame_binding, bind.uniformBuffer(1, _PIXEL, car.materials, car.step * number, 112)]
        textures = []
        for i in range(2):
            layer = m["layers"][i] if i < len(m["layers"]) else None
            if layer is None:
                textures += [made["white"], made["white"], made["clear"]]
            elif layer["skin"]:
                textures += [live(COLOR, "white"), of(layer["mask"]), live(PALETTE, "clear")]
            else:
                textures += [of(layer["base"]), of(layer["mask"]), of(layer["palette"], "clear")]
        textures += [of(m[k]) for k in ("normal", "ao", "roughness", "metallic")]
        rows += [bind.sampledTexture(2 + i, _PIXEL, texture, made["smooth"]) for i, texture in enumerate(textures)]
        rows.append(bind.sampledTexture(12, _PIXEL, feed.table if feed is not None and feed.table is not None else made["nothing"], made["exact"]))
        found = self._bindings[number] = self._uses(rows)
        return found

    def _draw(self, cb, car: _Car, target) -> None:
        made, passes, samples = self._shared, target.renderPassDescriptor(), target.sampleCount()
        if self._camera.eye()[1] > self._camera.bottom:
            cb.setGraphicsPipeline(self._pipeline("floor", made["floor_uses"], passes, samples, True, True))
            cb.setShaderResources(made["floor_uses"])
            cb.setVertexInput(0, [(made["ground"], 0)])
            cb.draw(4)
        self._runs(cb, car, "car", passes, samples)

    def _runs(self, cb, car: _Car, kind: str, passes, samples: int, solid: bool = False) -> None:
        last = None
        for first, count, number in car.runs:
            m = car.scene.materials[number]
            if solid and m["blend"]:
                continue
            uses = self._binding(car, number)
            line = self._pipeline(kind, uses, passes, samples, bool(m["both_sides"]), bool(m["blend"]))
            if line is not last:
                cb.setGraphicsPipeline(line)
                cb.setVertexInput(0, [(car.vertices, 0)])
                last = line
            cb.setShaderResources(uses)
            cb.draw(count, 1, first)

    def _find_need(self, cb, batch, car: _Car, w: int, h: int):
        made, size = self._shared, self._small
        if made.get("need size") is None or made["need size"].size != size:
            made["needs"] = self._target("need", [QRhiTexture.Format.RGBA8], *size)
            made["need size"] = _Size(size)
        target = made["needs"]
        cb.beginPass(target, QColor(0, 0, 0, 0), QRhiDepthStencilClearValue(1.0, 0), batch)
        cb.setViewport(QRhiViewport(0, 0, *size))
        self._runs(cb, car, "need", target.renderPassDescriptor(), 1, True)
        result, back = QRhiReadbackResult(), self._rhi.nextResourceUpdateBatch()
        back.readBackTexture(QRhiReadbackDescription(made["need.0"]), result)
        cb.endPass(back)
        self._rhi.finish()
        data = result.data
        data = data() if callable(data) else data
        seen = np.frombuffer(bytes(data), np.uint32)
        seen = np.unique(seen[seen > 0xFFFFFF])
        x, y, level, which = seen & 255, seen >> 8 & 255, seen >> 16 & 255, seen >> 24
        self._need = {}
        for slot, feed in self._feeds.items():
            rows, columns = next(iter(feed.skins.values())).stale[0].shape
            need, mine = np.full((rows, columns), _NONE, np.uint8), which == _SLOTS.index(slot) + 1
            np.minimum.at(need, (np.minimum(y[mine], rows - 1), np.minimum(x[mine], columns - 1)), level[mine].astype(np.uint8))
            self._need[slot] = need
        return self._rhi.nextResourceUpdateBatch()

    def _bring_tiles(self, batch, skins: list, waiting: int) -> bool:
        started, few = perf_counter(), waiting <= _FEW
        jobs = []
        for feed, channel, skin in skins:
            if skin.texture is not None and skin.waiting():
                need = None if few else self._need.get(feed.slot)
                jobs += [(feed, channel, skin, tile) for tile in skin.wanted(need)]
        jobs.sort(key=lambda job: -job[3][0])
        uploads: dict = {}
        late = self._make(jobs, uploads, started + _BUSY_S)
        if not late and not few and started - self._changed_at > _QUIET_MS / 1000:
            rest = [(feed, channel, skin, tile) for feed, channel, skin in skins if skin.texture is not None for tile in skin.wanted(None)]
            rest.sort(key=lambda job: -job[3][0])
            self._make(rest, uploads, perf_counter() + _IDLE_S[started - self._changed_at > _LONG_MS / 1000], True)
        for texture, entries in uploads.values():
            description = QRhiTextureUploadDescription()
            description.setEntries(entries)
            batch.uploadTexture(texture, description)
        return late

    def _make(self, jobs: list, uploads: dict, until: float, unseen: bool = False) -> bool:
        for i, (feed, channel, skin, (size, y, x), texels) in enumerate(self._composed(jobs, unseen)):
            if i and perf_counter() > until:
                return True
            texels = _NOTHING if texels is None else texels
            entries = uploads.setdefault(id(skin), (skin.texture, []))[1]
            entries.append(self._piece(skin, size, x, y, texels))
            if size == skin.tiled - 1:
                while max(skin.width, skin.height) >> size > 1:
                    size += 1
                    small = _halve(texels)
                    texels = np.zeros_like(_NOTHING)
                    texels[:TILE // 2, :TILE // 2] = small
                    entries.append(self._piece(skin, size, 0, 0, texels))
                size = skin.tiled - 1
            skin.stale[size][y, x] = False
            feed.table_old = True
            self.spent["tiles"] = self.spent.get("tiles", 0) + 1
        return False

    @staticmethod
    def _composed(jobs: list, unseen: bool):
        at_once = (_UNSEEN if unseen else _AT_ONCE) if fast.ON else 1
        start = 0
        while start < len(jobs):
            feed, channel, skin, (size, _y, _x) = jobs[start]
            end = start + 1
            while end < min(len(jobs), start + at_once) and jobs[end][2] is skin and jobs[end][3][0] == size:
                end += 1
            some = jobs[start:end]
            made = feed.document.tiles([(x, y) for _f, _c, _s, (_size, y, x) in some], skin.level + size, channel, not unseen)
            for job, texels in zip(some, made):
                yield (*job, texels)
            start = end

    def _piece(self, skin: _Skin, size: int, x: int, y: int, texels: np.ndarray) -> QRhiTextureUploadEntry:
        self._held.append(texels)
        what = QRhiTextureSubresourceUploadDescription(image_of(texels))
        w, h = min(TILE, max(1, skin.width >> size) - x * TILE), min(TILE, max(1, skin.height >> size) - y * TILE)
        if (w, h) != (TILE, TILE):
            what.setSourceSize(QSize(max(1, w), max(1, h)))
        what.setDestinationTopLeft(QPoint(x * TILE, y * TILE))
        return QRhiTextureUploadEntry(0, size, what)

    def _bring_table(self, batch, feed: _Feed) -> None:
        if feed.table is None:
            return
        rows, columns = next(iter(feed.skins.values())).stale[0].shape
        table = np.zeros((rows, columns, 4), np.uint8)
        for i, channel in enumerate((COLOR, PALETTE)):
            if channel in feed.skins:
                table[..., i] = feed.skins[channel].fresh()
        batch.uploadTexture(feed.table, _put(0, table.tobytes()))
        feed.table_old = False

    def _look_up(self, cb, car: _Car, w: int, h: int) -> None:
        asked, self._asked = self._asked, []
        made, rhi, ratio = self._shared, self._rhi, w / max(1, self.width())
        clip = np.array(rhi.clipSpaceCorrMatrix().data()).reshape(4, 4).T
        target = made["picks"]
        for why, at in asked:
            batch = rhi.nextResourceUpdateBatch()
            matrix = clip @ self._camera.matrix(w, h, (math.floor(at.x() * ratio), math.floor(at.y() * ratio)))
            batch.updateDynamicBuffer(made["spot"], 0, matrix.T.astype(np.float32).tobytes())
            cb.beginPass(target, QColor(0, 0, 0, 0), QRhiDepthStencilClearValue(1.0, 0), batch)
            cb.setViewport(QRhiViewport(0, 0, 1, 1))
            last, uses = None, made["pick_uses"]
            for first, count, number in car.runs:
                m = car.scene.materials[number]
                if m["blend"]:
                    continue
                line = self._pipeline("pick", uses, target.renderPassDescriptor(), 1, bool(m["both_sides"]))
                if line is not last:
                    cb.setGraphicsPipeline(line)
                    cb.setShaderResources(uses)
                    cb.setVertexInput(0, [(car.vertices, 0), (car.numbers, 0)])
                    last = line
                cb.draw(count, 1, first)
            back, results = rhi.nextResourceUpdateBatch(), [QRhiReadbackResult(), QRhiReadbackResult()]
            for i, result in enumerate(results):
                back.readBackTexture(QRhiReadbackDescription(made[f"pick.{i}"]), result)
            cb.endPass(back)
            rhi.finish()
            uv, place = (np.frombuffer(bytes(r.data() if callable(r.data) else r.data), np.float32)[:4] for r in results)
            hit = {}
            if len(uv) == 4 and uv[3] > 0:
                part = car.scene.parts[int(round(float(uv[2])))]
                hit = {"u": float(uv[0]) % 1.0, "v": float(uv[1]) % 1.0, "part": part["node"],
                       "slot": car.scene.materials[part["material"]]["slot"], "at": [float(v) for v in place[:3]]}
            QTimer.singleShot(0, self, lambda why=why, hit=hit: self._found(why, hit))

    def _found(self, why: str, hit: dict) -> None:
        if why == "locate":
            if hit:
                self._camera.target, self._camera.fitted = np.array(hit["at"]), False
                self.update()
                self.located.emit(hit)
        elif why == "hover":
            if not self._drag:
                self.hovered.emit(hit)
        elif hit or why == "pick":
            self.picked.emit(hit)

    def _ask(self, why: str, at: QPointF) -> None:
        self._asked = [entry for entry in self._asked if entry[0] != why] + [(why, QPointF(at))]
        self.update()

    def _look_up_hover(self) -> None:
        at = self._pointer
        if at is not None and not self._drag:
            self._ask("hover", at)

    _pointer: Optional[QPointF] = None

    def mousePressEvent(self, event):
        at = event.position()
        if event.button() == Qt.MouseButton.LeftButton and (self._options["picking"] or event.modifiers() & Qt.KeyboardModifier.AltModifier):
            self._drag = {"pick": True}
            self._ask("pick", at)
            return
        self._drag = {"at": at, "pan": event.button() != Qt.MouseButton.LeftButton or bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)}
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        at, drag, camera = event.position(), self._drag, self._camera
        self._pointer = at
        if not drag:
            if not self._hover.isActive():
                self._hover.start()
            return
        if drag.get("pick"):
            self._ask("pick on", at)
            return
        step = at - drag["at"]
        drag["at"] = at
        if step.isNull():
            return
        camera.fitted = False
        if drag["pan"]:
            x, y, _z = camera.axes()
            scale = 2 * camera.distance * math.tan(camera.fov / 2) / max(1, self.height())
            camera.target = camera.target + (-step.x() * x + step.y() * y) * scale
        else:
            camera.yaw -= step.x() * 0.0075
            camera.pitch = max(-0.35, min(1.54, camera.pitch + step.y() * 0.0075))
        self.update()

    def mouseReleaseEvent(self, _event):
        self._drag = None
        self.setCursor(Qt.CursorShape.CrossCursor if self._options["picking"] else Qt.CursorShape.OpenHandCursor)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._ask("locate", event.position())

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._pointer = None
        if not self._drag:
            self.hovered.emit({})

    def wheelEvent(self, event):
        steps = -event.angleDelta().y() / 120
        self._camera.fitted = False
        self._camera.distance = max(0.15, min(self._camera.size * 6, self._camera.distance * 1.13 ** steps))
        self.update()
        event.accept()


_NOTHING = empty()
_NOTHING.flags.writeable = False


class _Size:

    def __init__(self, size: tuple):
        self.size = size

    def destroy(self) -> None:
        pass


def _put(level: int, data: bytes) -> QRhiTextureUploadDescription:
    return QRhiTextureUploadDescription(QRhiTextureUploadEntry(0, level, QRhiTextureSubresourceUploadDescription(data)))


def _destroy(resources: list) -> None:
    for resource in resources:
        if resource is not None:
            resource.destroy()


__all__ = ["CarView", "usable"]
