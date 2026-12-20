from __future__ import annotations

import os
import re
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass

from PySide6.QtCore import QObject, QStandardPaths, QTimer, Signal
from PySide6.QtGui import QImage

from gui.components.viewport_common import frame_box

PHOTO_SIZES = (
    ("HD", 1280, 720),
    ("Full HD", 1920, 1080),
    ("QHD", 2560, 1440),
    ("4K", 3840, 2160),
)
ANIM_SIZES = (
    ("Small", 480, 270),
    ("Medium", 640, 360),
    ("Large", 800, 450),
)
ANIM_FORMATS = ("gif", "webp")
TURNTABLE_FRAMES = 90
FRAME_MS = 50
SUPERSAMPLE = 2.0

PHOTO_ANGLES = (
    ("Front left", 325.0, 10.0),
    ("Front", 0.0, 6.0),
    ("Front right", 35.0, 10.0),
    ("Right", 90.0, 4.0),
    ("Rear right", 145.0, 10.0),
    ("Rear", 180.0, 6.0),
    ("Rear left", 215.0, 10.0),
    ("Left", 270.0, 4.0),
    ("Top", 90.0, 89.0),
)


def output_root() -> str:
    pictures = QStandardPaths.writableLocation(QStandardPaths.PicturesLocation) or os.path.expanduser("~")
    return os.path.join(pictures, "BeamSkin Studio", "Showcase")


def safe_name(text: str) -> str:
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", str(text or "")).strip(" .")
    text = re.sub(r"\s+", " ", text)
    return text[:80] or "Vehicle"


def _remove(path: str) -> None:
    try:
        if os.path.isfile(path):
            os.remove(path)
    except OSError:
        pass


def _unique(path: str) -> str:
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(f"{stem} ({n}){ext}"):
        n += 1
    return f"{stem} ({n}){ext}"


def current_view_camera(camera: dict, view_aspect: float, out_aspect: float) -> dict:
    cam = dict(camera)
    if view_aspect > out_aspect > 0:
        cam["distance"] = cam["distance"] * view_aspect / out_aspect
    return cam


@dataclass
class Shot:
    camera: dict | None
    meter: bool
    path: str | None = None
    keep: bool = True


def _qimage_to_pil(img: QImage):
    from PIL import Image
    rgb = img.convertToFormat(QImage.Format_RGB888)
    return Image.frombuffer("RGB", (rgb.width(), rgb.height()), bytes(rgb.constBits()),
                            "raw", "RGB", rgb.bytesPerLine(), 1).copy()


def encode_animation(frames: list, path: str, fmt: str, frame_ms: int = FRAME_MS) -> str:
    from PIL import Image
    if not frames:
        raise ValueError("no frames to encode")
    if fmt == "webp":
        frames[0].save(path, format="WEBP", save_all=True, append_images=frames[1:], duration=frame_ms,
                       loop=0, quality=90, method=2)
        return path
    w, h = frames[0].size
    picks = [frames[i * len(frames) // 6] for i in range(min(6, len(frames)))]
    sample = Image.new("RGB", (w, h * len(picks)))
    for k, frame in enumerate(picks):
        sample.paste(frame, (0, h * k))
    palette = sample.quantize(255, method=Image.Quantize.MEDIANCUT)
    quantized = [f.quantize(palette=palette, dither=Image.Dither.FLOYDSTEINBERG) for f in frames]
    quantized[0].save(path, format="GIF", save_all=True, append_images=quantized[1:],
                      duration=frame_ms, loop=0, disposal=1)
    return path


def plan_snapshot(viewport, size: tuple[int, int], folder: str, name: str) -> list[Shot]:
    w, h = size
    cam = current_view_camera(viewport.camera(), viewport.width() / max(1, viewport.height()), w / h)
    path = _unique(os.path.join(folder, f"{name} {time.strftime('%Y-%m-%d %H.%M.%S')}.png"))
    return [Shot(cam, True, path)]


def plan_photo_set(viewport, size: tuple[int, int], folder: str) -> list[Shot]:
    w, h = size
    box = viewport.framing_box()
    if box is None:
        return []
    shots = [Shot(current_view_camera(viewport.camera(), viewport.width() / max(1, viewport.height()),
                                      w / h), True, None, keep=False)]
    for i, (label, yaw, pitch) in enumerate(PHOTO_ANGLES, 1):
        target, distance = frame_box(box[0], box[1], yaw, pitch, w / h)
        shots.append(Shot({"yaw": yaw, "pitch": pitch, "distance": distance, "target": target},
                          False, os.path.join(folder, f"{i:02d} {label}.png")))
    return shots


def plan_turntable(viewport, size: tuple[int, int], frames: int = TURNTABLE_FRAMES) -> list[Shot]:
    w, h = size
    cam = current_view_camera(viewport.camera(), viewport.width() / max(1, viewport.height()), w / h)
    yaw = cam["yaw"]
    return [Shot(dict(cam, yaw=yaw + 360.0 * i / frames), i == 0) for i in range(frames)]


class ShowcaseRun(QObject):

    progress = Signal(int, int)
    finished = Signal(list, str)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, viewport, shots: list[Shot], size: tuple[int, int], folder: str,
                 animation: str | None = None, still_valid=None, own_folder: bool = False, parent=None):
        super().__init__(parent)
        self._vp = viewport
        self._shots = shots
        self._size = size
        self._folder = folder
        self._own_folder = own_folder
        self._animation = animation
        self._still_valid = still_valid or (lambda: True)
        self._index = 0
        self._frames: list = []
        self._written: list[str] = []
        self._pending: list[Future] = []
        self._pool = ThreadPoolExecutor(max_workers=1 if animation else 4, thread_name_prefix="showcase")
        self._encoding: Future | None = None
        self._cancelled = False
        self._done = False
        self._total = len(shots) + (max(1, len(shots) // 4) if animation else 0)

    @property
    def total(self) -> int:
        return self._total

    def start(self):
        os.makedirs(self._folder, exist_ok=True)
        self.progress.emit(0, self._total)
        QTimer.singleShot(0, self._step)

    def cancel(self):
        self._finish_error(None)

    def _step(self):
        if self._done or self._cancelled:
            return
        if not self._still_valid():
            self._finish_error("changed")
            return
        if self._index >= len(self._shots):
            self._after_frames()
            return
        shot = self._shots[self._index]
        try:
            img = self._vp.render_still(self._size[0], self._size[1], shot.camera, meter=shot.meter,
                                        supersample=SUPERSAMPLE)
        except Exception as e:
            self._finish_error(f"{type(e).__name__}: {e}")
            return
        if img is None or img.isNull():
            self._finish_error("render")
            return
        if shot.keep:
            if shot.path is not None:
                self._pending.append(self._pool.submit(self._save_png, img, shot.path))
            else:
                self._frames.append(_qimage_to_pil(img))
        self._index += 1
        self.progress.emit(self._index, self._total)
        QTimer.singleShot(0, self._step)

    def _save_png(self, img: QImage, path: str) -> str | None:
        if self._cancelled:
            return None
        if not img.convertToFormat(QImage.Format_RGB888).save(path, "PNG", 50):
            raise OSError(f"cannot write {path}")
        if self._cancelled:
            _remove(path)
            if self._own_folder:
                try:
                    os.rmdir(self._folder)
                except OSError:
                    pass
            return None
        self._written.append(path)
        return path

    def _after_frames(self):
        self._vp.release_stills()
        if self._animation:
            frames, self._frames = self._frames, []
            self._encoding = self._pool.submit(self._encode, frames, self._animation)
        QTimer.singleShot(40, self._poll)

    def _encode(self, frames, path):
        fmt = "webp" if path.casefold().endswith(".webp") else "gif"
        tmp = path + ".part"
        try:
            encode_animation(frames, tmp, fmt)
            if self._cancelled:
                return None
            os.replace(tmp, path)
        finally:
            _remove(tmp)
        self._written.append(path)
        return path

    def _poll(self):
        if self._done:
            return
        jobs = self._pending + ([self._encoding] if self._encoding is not None else [])
        if not all(f.done() for f in jobs):
            QTimer.singleShot(40, self._poll)
            return
        for f in jobs:
            err = f.exception()
            if err is not None:
                self._finish_error(f"{type(err).__name__}: {err}")
                return
        self._done = True
        self.progress.emit(self._total, self._total)
        self._pool.shutdown(wait=False)
        paths = [self._animation] if self._animation else [s.path for s in self._shots if s.keep and s.path]
        self.finished.emit(paths, self._folder)

    def _finish_error(self, message: str | None):
        if self._done:
            return
        self._done = True
        try:
            self._vp.release_stills()
        except Exception:
            pass
        self._cancelled = True
        self._frames = []
        self._pool.shutdown(wait=False, cancel_futures=True)
        for path in list(self._written):
            _remove(path)
        if self._own_folder:
            try:
                os.rmdir(self._folder)
            except OSError:
                pass
        if message is None:
            self.cancelled.emit()
        else:
            self.failed.emit(message)
