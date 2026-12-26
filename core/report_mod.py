from __future__ import annotations

import copy
import os
import struct
import tempfile
import zipfile

import numpy as np

from core import color_dds

MOST = 4096
_HEAD = 148
_SRGB = (72, 75, 78, 99)
_PICTURES = (".png", ".jpg", ".jpeg", ".tga", ".bmp", ".webp")


def _dds_bytes(head: bytes, width: int, height: int) -> int:
    if not struct.unpack_from("<I", head, 80)[0] & 0x4:
        return 0
    code, dxgi = head[84:88], color_dds._dxgi(head)
    if code in (b"DXT1", b"ATI1", b"BC4U", b"BC4S") or dxgi in (70, 71, 72, 79, 80, 81):
        block = 8
    elif code in (b"DXT2", b"DXT3", b"DXT4", b"DXT5", b"ATI2", b"BC5U", b"BC5S") or (
            dxgi is not None and (73 <= dxgi <= 78 or 82 <= dxgi <= 84 or 94 <= dxgi <= 99)):
        block = 16
    else:
        return 0
    return max(1, (width + 3) // 4) * max(1, (height + 3) // 4) * block


def _drop_levels(src: str, dst: str, head: bytes, width: int, height: int, most: int) -> bool:
    levels, start = max(1, struct.unpack_from("<I", head, 28)[0]), _HEAD if head[84:88] == b"DX10" else 128
    if not _dds_bytes(head, width, height):
        return False
    skipped = 0
    while max(width, height) > most:
        start += _dds_bytes(head, width, height)
        width, height, skipped = max(1, width // 2), max(1, height // 2), skipped + 1
    left = levels - skipped
    size = sum(_dds_bytes(head, max(1, width >> n), max(1, height >> n)) for n in range(max(0, left)))
    if left < 1 or os.path.getsize(src) < start + size:
        return False
    new = bytearray(head[:_HEAD if head[84:88] == b"DX10" else 128])
    struct.pack_into("<3I", new, 12, height, width, _dds_bytes(head, width, height))
    struct.pack_into("<I", new, 28, left)
    with open(src, "rb") as f, open(dst, "wb") as out:
        out.write(new)
        f.seek(start)
        while size:
            part = f.read(min(size, 1 << 24))
            out.write(part)
            size -= len(part)
    return True


def _shrink_blocks(src: str, dst: str, head: bytes, width: int, height: int, most: int) -> bool:
    from core.model_preview import dds_compat
    from core.skin_maker import dds
    row = _dds_bytes(head, width, 4)
    if not row or not (dds.is_power_of_two(width) and dds.is_power_of_two(height)):
        return False
    times = 1
    while max(width, height) // times > most:
        times *= 2
    if height < times * 4:
        return False
    start = _HEAD if head[84:88] == b"DX10" else 128

    with open(src, "rb") as f:
        def rows(top, count):
            small = bytearray(head[:start])
            struct.pack_into("<I", small, 12, count * times)
            f.seek(start + top * times // 4 * row)
            data = f.read((count * times + 3) // 4 * row)
            texels = dds_compat.load_rgba(bytes(small) + data.ljust(20, b"\0"), 1 << 20)
            if texels is None:
                raise ValueError("this kind of .dds cannot be read in parts")
            for _ in range(times.bit_length() - 1):
                texels = dds._half(texels)
            return texels
        try:
            dds.write(dst, width // times, height // times, rows, color=color_dds._dxgi(head) in _SRGB, premultiplied=False)
        except ValueError as e:
            print(f"[DEBUG] report_mod: {os.path.basename(src)}: {e}")
            return False
    return True


def _open_dds(path: str):
    from PIL import Image
    from core.model_preview.dds_compat import open_image
    plain = color_dds.plain_texels(path)
    if plain is not None:
        texels, order = plain
        full = np.full(texels.shape[:2], 255, np.uint8)
        return Image.merge("RGBA", [Image.fromarray(np.ascontiguousarray(texels[..., at]) if at >= 0 else full) for at in order])
    with open(path, "rb") as f:
        if not struct.unpack_from("<I", f.read(_HEAD), 80)[0] & 0x4:
            raise ValueError("an uncompressed DDS of a rare kind")
    return open_image(path)


def _shrink_picture(src: str, dst: str, most: int) -> None:
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    is_dds = src.lower().endswith(".dds")
    with _open_dds(src) if is_dds else Image.open(src) as image:
        kind = image.format
        longest = max(image.size)
        size = tuple(max(1, round(side * most / longest)) for side in image.size)
        if is_dds:
            image = image.convert("RGBA")
            size = tuple(min(most, 1 << round(np.log2(side))) for side in size)
        elif image.mode in ("P", "1"):
            image = image.convert("RGBA" if "transparency" in image.info else "RGB" if image.mode == "P" else "L")
        if longest // most > 1:
            try:
                image = image.reduce(longest // most)
            except ValueError:
                pass
        if image.size != size:
            image = image.resize(size, Image.Resampling.BOX)
        if not is_dds:
            image.save(dst, kind, **({"quality": 95} if kind == "JPEG" else {}))
            return
        texels = np.asarray(image)
    from core.skin_maker import dds
    with open(src, "rb") as f:
        color = color_dds._dxgi(f.read(_HEAD)) in _SRGB
    dds.write(dst, *size, lambda top, count: texels[top:top + count], color=color, premultiplied=False)


def _size(path: str) -> tuple:
    if path.lower().endswith(".dds"):
        with open(path, "rb") as f:
            head = f.read(_HEAD)
        if len(head) < 128 or head[:4] != b"DDS ":
            raise ValueError("not a DDS file")
        height, width = struct.unpack_from("<2I", head, 12)
        return width, height
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    with Image.open(path) as image:
        return image.size


def shrink(path: str, most: int = MOST) -> str:
    width, height = _size(path)
    if max(width, height) <= most:
        return ""
    part = f"{path}.part"
    how = "smaller mip levels"
    if path.lower().endswith(".dds"):
        with open(path, "rb") as f:
            head = f.read(_HEAD).ljust(_HEAD, b"\0")
        plain = not struct.unpack_from("<I", head, 112)[0] & 0x200200
        if not (plain and _drop_levels(path, part, head, width, height, most)):
            how = "scaled down, saved as BC7"
            if not (plain and _shrink_blocks(path, part, head, width, height, most)):
                _shrink_picture(path, part, most)
    else:
        how = "scaled down"
        _shrink_picture(path, part, most)
    os.replace(part, path)
    return "{}x{} -> {}x{}, {}".format(width, height, *_size(path), how)


def make(project: dict, z: zipfile.ZipFile, folder: str) -> str:
    from core.file_ops import generate_multi_skin_mod
    project = copy.deepcopy(project)
    project["mod_name"] = (project.get("mod_name") or "").strip() or "report_mod"
    project["author"] = (project.get("author") or "").strip() or "Unknown"
    made = generate_multi_skin_mod(project, output_path=os.path.join(folder, "mod"), unpacked=True)
    lines = []
    packed = os.path.join(folder, "mod.zip")
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as mod:
        for root, _folders, names in os.walk(made):
            for name in sorted(names):
                path = os.path.join(root, name)
                inside = os.path.relpath(path, made).replace(os.sep, "/")
                done = ""
                if name.lower().endswith((".dds", *_PICTURES)):
                    try:
                        done = shrink(path)
                    except Exception as e:
                        print(f"[WARNING] report_mod: {name}: {type(e).__name__}: {e}")
                        size = os.path.getsize(path)
                        done = f"not readable ({type(e).__name__}: {e})"
                        if size > 1 << 24:
                            lines.append(f"LEFT OUT  {inside}  ({size / 2**20:.2f} MB, {done})")
                            continue
                lines.append(f"ok        {inside}  ({os.path.getsize(path) / 2**20:.2f} MB{', ' + done if done else ''})")
                mod.write(path, inside)
                os.remove(path)
    z.write(packed, f"mod/{os.path.basename(made)}.zip", compress_type=zipfile.ZIP_STORED)
    return "\n".join(lines) + "\n"


def working_folder() -> tempfile.TemporaryDirectory:
    return tempfile.TemporaryDirectory(prefix="BeamSkinStudio_report_", ignore_cleanup_errors=True)
