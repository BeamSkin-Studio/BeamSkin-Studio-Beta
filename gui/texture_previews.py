from __future__ import annotations

import os
import struct
import threading
from collections import OrderedDict, deque
from typing import Optional

from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtGui import QImage, QImageReader, QPixmap
from PySide6.QtWidgets import QLabel

from core.localization import t
from gui.theme import COLORS

_KEEP = 60

_FOURCC = {b"DXT1": 8, b"DXT2": 16, b"DXT3": 16, b"DXT4": 16, b"DXT5": 16,
           b"ATI1": 8, b"BC4U": 8, b"ATI2": 16, b"BC5U": 16}
_DXGI = {**dict.fromkeys((70, 71, 72, 79, 80, 81), 8),
         **dict.fromkeys((73, 74, 75, 76, 77, 78, 82, 83, 84, 94, 95, 96, 97, 98, 99), 16)}


def _fitted(width: int, height: int, box: tuple) -> int:
    scale = min(box[0] / width, box[1] / height, 1.0)
    return max(1, round(max(width, height) * scale))


def _small_dds(file, box: tuple) -> Optional[bytes]:
    head = file.read(148)
    if len(head) < 148 or head[:4] != b"DDS " or struct.unpack_from("<I", head, 112)[0] & 0x200:
        return None
    height, width = struct.unpack_from("<2I", head, 12)
    levels = struct.unpack_from("<I", head, 28)[0]
    fourcc = head[84:88]
    start = 148 if fourcc == b"DX10" else 128
    block = (_DXGI.get(struct.unpack_from("<I", head, 128)[0]) if fourcc == b"DX10"
             else _FOURCC.get(fourcc))
    if block is None or not (width and height):
        return None
    want, level = 2 * _fitted(width, height, box), 0
    while level + 1 < levels and max(width, height) // 2 >= want:
        start += ((width + 3) // 4) * ((height + 3) // 4) * block
        width, height, level = max(1, width // 2), max(1, height // 2), level + 1
    if level == 0:
        return None
    size = ((width + 3) // 4) * ((height + 3) // 4) * block
    file.seek(start)
    data = file.read(size)
    if len(data) != size:
        return None
    new = bytearray(head[:148 if fourcc == b"DX10" else 128])
    struct.pack_into("<3I", new, 12, height, width, size)
    struct.pack_into("<I", new, 28, 1)
    return bytes(new) + data


def _picture(pixels) -> QImage:
    height, width = pixels.shape[:2]
    return QImage(pixels, width, height, width * 4, QImage.Format_RGBA8888)


def _by_app(path: str, box: tuple) -> Optional[QImage]:
    from core.model_preview import dds_compat, png_pixels
    with open(path, "rb") as file:
        small = _small_dds(file, box)
        if small is None:
            file.seek(0)
            data = file.read()
        else:
            data = small
    if data[:4] == b"\x89PNG":
        size = struct.unpack_from(">2I", data, 16)
        pixels = png_pixels.load_rgba(data, _fitted(*size, box))
    elif data[:4] == b"DDS ":
        height, width = struct.unpack_from("<2I", data, 12)
        pixels = dds_compat.load_rgba(data, _fitted(width, height, box))
    else:
        return None
    return None if pixels is None else _picture(pixels)


def _by_qt(path: str, box: tuple) -> Optional[QImage]:
    if path.lower().endswith(".dds"):
        return None
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid():
        reader.setScaledSize(size.scaled(QSize(*box), Qt.KeepAspectRatio))
    return reader.read()


def _by_pillow(path: str, box: tuple) -> Optional[QImage]:
    from PIL import Image
    from core.model_preview import dds_compat
    Image.MAX_IMAGE_PIXELS = None
    if path.lower().endswith(".dds"):
        with dds_compat.open_image(path) as opened:
            image = dds_compat.decoded(opened)
            image.thumbnail(box, Image.Resampling.LANCZOS)
            image = image.convert("RGBA")
    else:
        with Image.open(path) as opened:
            opened.thumbnail(box, Image.Resampling.LANCZOS)
            image = opened.convert("RGBA")
    return QImage(image.tobytes(), image.width, image.height, image.width * 4,
                  QImage.Format_RGBA8888).copy()


def _by_imageio(path: str, box: tuple) -> Optional[QImage]:
    import imageio.v2 as imageio
    import numpy as np
    from PIL import Image
    pixels = np.asarray(imageio.imread(path)).astype(np.uint8)
    image = Image.fromarray(pixels).convert("RGBA")
    image.thumbnail(box, Image.Resampling.LANCZOS)
    return QImage(image.tobytes(), image.width, image.height, image.width * 4,
                  QImage.Format_RGBA8888).copy()


def read_small(path: str, box: tuple) -> Optional[QImage]:
    for way in (_by_app, _by_qt, _by_pillow, _by_imageio):
        try:
            image = way(path, box)
        except Exception as e:
            print(f"[DEBUG] texture preview: {way.__name__}: {os.path.basename(path)}: "
                  f"{type(e).__name__}: {e}")
            continue
        if image is not None and not image.isNull():
            if image.width() != box[0] and image.height() != box[1]:
                image = image.scaled(QSize(*box), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            return image
    return None


class TexturePreviews(QObject):

    _ready = Signal(object, object)

    def __init__(self, parent: Optional[QObject] = None):
        super().__init__(parent)
        self._pictures: "OrderedDict[tuple, Optional[QPixmap]]" = OrderedDict()
        self._labels: dict = {}
        self._work: deque = deque()
        self._wake = threading.Condition()
        self._thread: Optional[threading.Thread] = None
        self._ready.connect(self._on_ready)

    def show(self, label: QLabel, path: str, box: tuple) -> None:
        try:
            found = os.stat(path)
        except OSError:
            found = None
        if not path or found is None:
            self.clear(label)
            if path:
                self._say(label, "⚠  " + t("project.notification.file_missing",
                                             default="“{name}” can’t be found.", name=os.path.basename(path)),
                          COLORS.get("error", "#e74c3c"))
            return
        key = (path, found.st_mtime_ns, found.st_size, box)
        if key in self._pictures:
            self._pictures.move_to_end(key)
            self._labels.pop(label, None)
            self._put(label, key)
            return
        self._labels[label] = key
        self._say(label, f"⏳  {os.path.basename(path)}", COLORS["text_secondary"])
        with self._wake:
            if key not in self._work:
                self._work.append(key)
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="texture-previews", daemon=True)
                self._thread.start()
            self._wake.notify()

    def clear(self, label: QLabel) -> None:
        self._labels.pop(label, None)
        label.setVisible(False)
        label.clear()

    @staticmethod
    def _say(label: QLabel, text: str, colour: str) -> None:
        label.setText(text)
        label.setStyleSheet(f"color:{colour};background:transparent;border:none;")
        label.setAlignment(Qt.AlignCenter)
        label.setVisible(True)

    def _put(self, label: QLabel, key: tuple) -> None:
        picture = self._pictures[key]
        if picture is None:
            self._say(label, "🖼  " + t("skin_maker.name_could_not_be_opened",
                                         default="“{name}” could not be opened.", name=os.path.basename(key[0])),
                      COLORS["text_secondary"])
            return
        label.setPixmap(picture)
        label.setStyleSheet("background:transparent;border:none;")
        label.setToolTip(key[0])
        label.setVisible(True)

    def _run(self) -> None:
        while True:
            with self._wake:
                while not self._work:
                    self._wake.wait()
                key = self._work.popleft()
            if key not in list(self._labels.values()):
                continue
            image = read_small(key[0], key[3])
            try:
                self._ready.emit(key, image)
            except RuntimeError:
                return

    def _on_ready(self, key: tuple, image: Optional[QImage]) -> None:
        self._pictures[key] = None if image is None else QPixmap.fromImage(image)
        while len(self._pictures) > _KEEP:
            self._pictures.popitem(last=False)
        for label in [label for label, wanted in self._labels.items() if wanted == key]:
            del self._labels[label]
            self._put(label, key)
