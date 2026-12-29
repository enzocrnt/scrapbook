"""Which files are photos and videos, and which small files belong to them."""

import os
import re

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()  # lets Pillow open iPhone photos
except ImportError:
    pass

RAW = frozenset(
    "cr2 cr3 crw nef nrw arw srf sr2 raf orf rw2 pef dng srw x3f 3fr fff iiq rwl gpr erf kdc mos mrw".split()
)
PHOTO = frozenset("jpg jpeg heic heif hif png tif tiff webp gif bmp avif".split()) | RAW
VIDEO = frozenset("mp4 mov mts m2ts avi mxf m4v insv 360 crm braw r3d mkv 3gp webm wmv mpg mpeg".split())
# Edits, small previews and camera notes. They only make sense beside their photo or video.
COMPANION = frozenset("xmp aae thm lrv xml".split())

_SCREENSHOT = re.compile(r"^(screenshot|screen[ _-]?shot|screen[ _-]?record)", re.IGNORECASE)
_SAVED = re.compile(
    r"^(received_\d+|FB_IMG_\d+|(IMG|VID)-\d{8}-WA\d+|WhatsApp (Image|Video)|viber_(image|video)|messenger_)",
    re.IGNORECASE,
)
_SCREENSHOT_FOLDERS = {"screenshots", "screen recordings"}
_SAVED_FOLDERS = {"messenger", "whatsapp images", "whatsapp video", "viber"}


def extension(name):
    return os.path.splitext(name)[1][1:].lower()


def kind_of(name):
    """"photo", "video", "companion", or "" for anything Scrapbook must leave alone."""
    ext = extension(name)
    if ext in PHOTO:
        return "photo"
    if ext in VIDEO:
        return "video"
    return "companion" if ext in COMPANION else ""


def shelf_of(rel, kind):
    """Which folder a file can be kept apart in: photos, videos, shots or saved."""
    folder, name = os.path.split(rel)
    folder = os.path.basename(folder).lower()
    if _SCREENSHOT.match(name) or folder in _SCREENSHOT_FOLDERS:
        return "shots"
    if _SAVED.match(name) or folder in _SAVED_FOLDERS:
        return "saved"
    return "videos" if kind == "video" else "photos"


def shared_stem(name):
    """The part of a name that files taken together have in common.

    IMG_1.JPG, IMG_1.CR3 and IMG_1.CR3.xmp share IMG_1. Sony's C0001M01.XML belongs to C0001.MP4.
    """
    stem, ext = os.path.splitext(name)
    ext = ext[1:].lower()
    if ext in COMPANION:
        inner = os.path.splitext(stem)
        if kind_of(stem) in ("photo", "video"):
            stem = inner[0]
        elif ext == "xml" and (match := re.fullmatch(r"(.+?)M\d\d", stem, re.IGNORECASE)):
            stem = match[1]
    return stem


def pair_key(rel):
    folder, name = os.path.split(rel)
    stem = shared_stem(name).upper()
    if re.fullmatch(r"G[XHL]\d{6}", stem):  # GoPro: GX010001.MP4 and GL010001.LRV
        stem = "G?" + stem[2:]
    return folder.upper(), stem


def numbered(name, n):
    """IMG_1.CR3.xmp, 2 -> IMG_1_2.CR3.xmp, so files that belong together still match."""
    if n < 2:
        return name
    stem = shared_stem(name)
    return f"{stem}_{n}{name[len(stem):]}"
