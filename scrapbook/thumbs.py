"""Small previews of photos and videos, kept so each is only made once. Adapted from offload.

Videos use ffmpeg when it's installed. Without it, Windows' own previews are used.
"""

import hashlib
import io
import os
import shutil
import struct
import subprocess
import sys
import threading

from PIL import Image, ImageOps

from . import media, paths

Image.MAX_IMAGE_PIXELS = 400_000_000  # big camera sensors are fine

SMALL, BIG = 380, 2200  # longest side in pixels
KEEP = 60_000  # previews to keep on disk
SHOWN_AS_IS = frozenset("jpg jpeg png webp gif avif bmp".split())  # the page can open these itself
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_FFMPEG = shutil.which("ffmpeg")
_makers = threading.Semaphore(max(2, min(8, (os.cpu_count() or 4) - 1)))  # leave room for the window itself
_failed = set()


def folder():
    return os.path.join(paths.data_dir(), "previews")


def _spot(path, size, mtime_ns, side):
    """Named after the file's own details, not its folder, so a preview survives renaming a day."""
    name = hashlib.blake2b(f"{os.path.basename(path)}|{size}|{mtime_ns}|{side}".encode("utf-8", "surrogatepass"), digest_size=12).hexdigest()
    return os.path.join(folder(), name[:2], name + ".jpg")


def get(path, size, mtime_ns, side=SMALL):
    """The preview's location, making it first when needed. None when there's nothing to show."""
    out = _spot(path, size, mtime_ns, side)
    if os.path.exists(out):
        return out
    if out in _failed:
        return None
    with _makers:
        if os.path.exists(out):
            return out
        os.makedirs(os.path.dirname(out), exist_ok=True)
        try:
            image = (_video if media.kind_of(path) == "video" else _photo)(path, side)
            if image is None:
                raise ValueError("nothing to show")
            image = ImageOps.exif_transpose(image).convert("RGB")
            image.thumbnail((side, side))
            part = f"{out}.{threading.get_ident()}.part"
            image.save(part, "JPEG", quality=82 if side == SMALL else 88)
            os.replace(part, out)
        except Exception:  # damaged files raise many different errors; the page shows a blank print instead
            if os.path.exists(path):
                _failed.add(out)
            return None
    return out


def _photo(path, side):
    if media.extension(path) in media.RAW:
        with open(path, "rb") as file:
            data = file.read(64 * 1024 * 1024)
        wanted = [s for s in _pictures_inside(data) if max(s[:2]) >= side][-1:]  # the smallest that's big enough
        for _, _, at in [*wanted, *_pictures_inside(data)[:3]]:
            try:
                image = Image.open(io.BytesIO(data[at:]))
                image.draft("RGB", (side, side))
                image.load()
                return image
            except (OSError, ValueError, SyntaxError):
                continue
        return None
    image = Image.open(path)
    image.draft("RGB", (side, side))  # JPEGs open much faster at a half, a quarter or an eighth of their size
    image.load()
    return image


def _pictures_inside(data):
    """(width, height, offset) of the JPEGs a camera hides in its RAW files, biggest first."""
    found, start = [], 0
    while len(found) < 48 and (at := data.find(b"\xff\xd8\xff", start)) >= 0:
        start = at + 3
        if (size := _jpeg_size(data, at)) and size[0] >= 120 and size[1] >= 80:
            found.append((*size, at))
    return sorted(found, key=lambda s: -s[0] * s[1])


def _jpeg_size(data, start):
    at = start + 2
    while at + 9 <= len(data) and data[at] == 0xFF:
        marker = data[at + 1]
        if marker == 0xFF:
            at += 1
        elif marker == 0x01 or 0xD0 <= marker <= 0xD7:
            at += 2
        elif marker == 0xDA:
            return None
        elif 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[at + 5 : at + 9])
            return width, height
        else:
            at += 2 + int.from_bytes(data[at + 2 : at + 4], "big")
    return None


def _video(path, side):
    if _FFMPEG:
        for at in ("1", "0"):  # one second in avoids a black first frame; very short clips need the start
            command = [_FFMPEG, "-v", "error", "-ss", at, "-i", path, "-frames:v", "1", "-an",
                       "-vf", f"scale=w={side}:h={side}:force_original_aspect_ratio=decrease",
                       "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "3", "-"]  # fmt: skip
            done = subprocess.run(command, capture_output=True, timeout=30, creationflags=_NO_WINDOW)
            if done.returncode == 0 and done.stdout:
                return Image.open(io.BytesIO(done.stdout))
    return _windows_preview(path, side) if sys.platform == "win32" else None


def _windows_preview(path, side):
    """Ask Windows for the picture File Explorer shows for this video."""
    import ctypes
    import uuid
    from ctypes import wintypes

    class Size(ctypes.Structure):
        _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]

    class Header(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("width", ctypes.c_long), ("height", ctypes.c_long),
                    ("planes", wintypes.WORD), ("bits", wintypes.WORD), ("rest", wintypes.DWORD * 6)]  # fmt: skip

    shell, gdi, user = ctypes.OleDLL("shell32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("user32")
    started = ctypes.windll.ole32.CoInitialize(None) >= 0
    factory, picture = ctypes.c_void_p(), wintypes.HBITMAP()
    try:
        wanted = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID("bcc18b79-ba16-442f-80c4-8a59c30c463b").bytes_le)
        shell.SHCreateItemFromParsingName(ctypes.c_wchar_p(os.path.abspath(path)), None, wanted, ctypes.byref(factory))
        table = ctypes.cast(factory, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        get_image = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, Size, ctypes.c_int, ctypes.POINTER(wintypes.HBITMAP))
        get_image(table[3])(factory, Size(side, side), 0x8, ctypes.byref(picture))  # a real frame, never just an icon
        header = Header(size=40)  # empty, so Windows fills in the size first
        gdi.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
        user.GetDC.restype, user.GetDC.argtypes = wintypes.HDC, [wintypes.HWND]
        user.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        screen = user.GetDC(None)
        try:
            gdi.GetDIBits(screen, picture, 0, 0, None, ctypes.byref(header), 0)
            width, height = header.width, abs(header.height)
            header.height, header.planes, header.bits, header.rest[0] = -height, 1, 32, 0
            pixels = ctypes.create_string_buffer(width * height * 4)
            gdi.GetDIBits(screen, picture, 0, height, pixels, ctypes.byref(header), 0)
        finally:
            user.ReleaseDC(None, screen)
        return Image.frombuffer("RGB", (width, height), pixels.raw, "raw", "BGRX", 0, 1)
    finally:
        if picture:
            gdi.DeleteObject.argtypes = [wintypes.HGDIOBJ]
            gdi.DeleteObject(picture)
        if factory:
            table = ctypes.cast(factory, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])(factory)
        if started:
            ctypes.windll.ole32.CoUninitialize()


def prune():
    """Keep the previews folder from growing forever: the oldest ones go first."""
    found = []
    for where, _, names in os.walk(folder()):
        for name in names:
            try:
                found.append((os.stat(os.path.join(where, name)).st_mtime, os.path.join(where, name)))
            except OSError:
                continue
    for _, path in sorted(found)[: max(0, len(found) - KEEP)]:
        try:
            os.unlink(path)
        except OSError:
            pass
