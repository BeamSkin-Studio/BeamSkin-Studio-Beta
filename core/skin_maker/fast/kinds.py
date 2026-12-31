import numpy as np

VERSION = 5
TILE = 256
UNKNOWN = object()

PUSH, POP, LAYER, WEIGH, MARK, BETWEEN, TABLE, COLORS = range(1, 9)
KEEP, BYTES = 1, 2
ERASE = (13, None)
DEPTH = 10

OP = np.dtype([("code", "<i4"), ("mode", "<i4"), ("opacity", "<i4"), ("flags", "<i4"), ("src", "<u8"), ("mask", "<u8"), ("table", "<u8"),
               ("value", "<i4"), ("amount", "<f4"), ("color", "<u4"), ("unused", "<i4")])
JOB = np.dtype([("out", "<u8"), ("under", "<u8"), ("ops", "<u8"), ("count", "<i4"), ("state", "<i4"), ("color", "<u4"), ("at", "<i4")])
HALF = np.dtype([("out", "<u8"), ("part", "<u8", 4), ("kind", "<i4", 4), ("color", "<u4", 4), ("bytes", "<i4"), ("state", "<i4"), ("all", "<u4"),
                 ("unused", "<i4")])
SHRINK = np.dtype([("out", "<u8"), ("in", "<u8"), ("stride", "<i8"), ("w", "<i4"), ("h", "<i4")])
HUES = np.dtype([("colors", "<u8"), ("table", "<u8"), ("count", "<i8"), ("colorize", "<i4"), ("spare", "<i4"), ("keep", "<f4"),
                 ("more", "<f4"), ("hue", "<f4"), ("saturation", "<f4"), ("strong", "<f4"), ("rest", "<f4")])
AROUND = np.dtype([("out", "<u8"), ("texels", "<u8"), ("half", "<u8"), ("weight", "<u8"), ("w", "<i4"), ("h", "<i4"), ("channels", "<i4"),
                   ("reach", "<i4"), ("tall", "<i4"), ("marks", "<i4"), ("share", "<f4"), ("spare", "<f4")])
BOX = np.dtype([("texels", "<u8"), ("bytes", "<i4"), ("left", "<i4"), ("top", "<i4"), ("right", "<i4"), ("bottom", "<i4"), ("unused", "<i4")])
DAB = np.dtype([("dab", "<u8"), ("stride", "<i8"), ("x", "<i4"), ("y", "<i4"), ("w", "<i4"), ("h", "<i4"), ("opacity", "<i4"), ("unused", "<i4")])
DABS = np.dtype([("tile", "<u8"), ("dabs", "<u8"), ("count", "<i4"), ("unused", "<i4")])
WARP = np.dtype([("out", "<u8"), ("tiles", "<u8"), ("m", "<f8", 9), ("across", "<i4"), ("down", "<i4"), ("left", "<i4"), ("top", "<i4"),
                 ("bytes", "<i4"), ("smooth", "<i4"), ("state", "<i4"), ("unused", "<i4")])
SHOW = np.dtype([("view", "<u8"), ("screen", "<u8"), ("view_stride", "<i8"), ("screen_stride", "<i8"), ("view_w", "<i4"), ("view_h", "<i4"),
                 ("left", "<i4"), ("top", "<i4"), ("right", "<i4"), ("bottom", "<i4"), ("x", "<f8"), ("y", "<f8"), ("step", "<f8"), ("step_down", "<f8"),
                 ("box_left", "<f8"), ("box_top", "<f8"), ("box_right", "<f8"), ("box_bottom", "<f8"), ("check", "<f8"),
                 ("light", "<u4"), ("dark", "<u4"), ("backdrop", "<u4"), ("smooth", "<i4"), ("ground", "<i4"), ("picture", "<i4"),
                 ("difference", "<i4"), ("part", "<i4"), ("unused", "<i4")])

WIDE_JOB = np.dtype([("out", "<u8"), ("under", "<u8"), ("ops", "<u8"), ("count", "<i4"), ("state", "<i4"), ("color", "<u8")])
WIDE_HALF = np.dtype([("out", "<u8"), ("part", "<u8", 4), ("color", "<u8", 4), ("all", "<u8"), ("kind", "<i4", 4), ("channels", "<i4"), ("state", "<i4")])
WIDE_DAB = np.dtype([("dab", "<u8"), ("stride", "<i8"), ("x", "<i4"), ("y", "<i4"), ("w", "<i4"), ("h", "<i4"), ("opacity", "<f4"), ("unused", "<i4")])
