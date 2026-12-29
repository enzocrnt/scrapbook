"""Work out when a photo or video was taken, and with which camera. Adapted from Reroll.

The order: the date in a phone-style name, the date recorded inside the file, any other date
in the name, then the modified time. That last one is a guess, because copying often resets it.
"""

import datetime
import os
import re
from typing import NamedTuple

from PIL import Image

from . import exif, media

# From most to least trustworthy.
SOURCES = ("phone", "recorded", "name", "modified")

# IMG_20240101_120000, PXL_20240101120000, Screenshot_2024-01-01-12-00-00, IMG-20240101-WA0001
_NAME_DATE = re.compile(
    r"(?<!\d)((?:19|20)\d{2})([-_.]?)(0[1-9]|1[0-2])\2(0[1-9]|[12]\d|3[01])(?=\D|$|\d{6}(?!\d)|\d{9}(?!\d))"
)
_NAME_TIME = re.compile(r"(?:[-_. ]| at )?([01]\d|2[0-3])([-_.]?)([0-5]\d)\2([0-5]\d)")
_PHONE_NAME = re.compile(r"^(IMG|VID|PXL|MVIMG|Screenshot|Screen_Recording|WhatsApp)[-_ ]", re.IGNORECASE)
_FACEBOOK = re.compile(r"^FB_IMG_(\d{13})(?!\d)", re.IGNORECASE)  # saved at this many milliseconds since 1970

_EXIF_IFD, _DATE_TIME_ORIGINAL, _MODEL = 0x8769, 0x9003, 0x0110
_EARLIEST_YEAR = 1990  # a camera with an unset clock says 1970 or 1980

_SONY_TAIL = 8192  # Sony cameras end each video with a short block of XML
_SONY_MODEL = re.compile(rb'<Device[^>]*\bmodelName="([^"]+)"')
_SONY_DATE = re.compile(rb'<CreationDate[^>]*\bvalue="(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)')
_APPLE_DATE = re.compile(rb"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)[+-]\d\d:?\d\d")
_APPLE_MODEL = re.compile(rb"(iPhone[ \w(),.-]{1,30}|iPad[ \w(),.-]{1,30})")
_BIGGEST_INDEX = 32 * 1024 * 1024
_SINCE_1904 = 2082844800  # videos count seconds from 1904, computers from 1970


class Taken(NamedTuple):
    at: datetime.datetime
    source: str
    camera: str


def _valid(moment):
    tomorrow = datetime.date.today() + datetime.timedelta(days=1)
    return moment if moment and moment.year >= _EARLIEST_YEAR and moment.date() <= tomorrow else None


def _parse(text):
    try:
        return _valid(datetime.datetime.fromisoformat(text.decode()))
    except ValueError:
        return None


def from_name(name):
    """Return (date and time, whether the name included a time)."""
    if match := _FACEBOOK.match(name):
        moment = _valid(datetime.datetime.fromtimestamp(int(match[1]) // 1000))
        return moment, bool(moment)
    for match in _NAME_DATE.finditer(name):
        try:
            date = _valid(datetime.datetime(int(match[1]), int(match[3]), int(match[4]), 12))
        except ValueError:  # February 30
            continue
        if date:
            if time := _NAME_TIME.match(name, match.end()):
                return date.replace(hour=int(time[1]), minute=int(time[3]), second=int(time[4])), True
            return date, False
    return None, False


def _photo(path):
    if media.extension(path) not in media.RAW:
        try:
            with Image.open(path) as image:
                tags = image.getexif()
                camera = str(tags.get(_MODEL) or "").strip("\0 ")
                value = tags.get_ifd(_EXIF_IFD).get(_DATE_TIME_ORIGINAL)
            return _valid(exif.parse_datetime(str(value))), camera
        except Exception:  # damaged pictures raise many different errors; the other dates still work
            return None, ""
    try:
        details = exif.read(path)
    except Exception:
        return None, ""
    return _valid(details["taken"]), details["model"] or ""


def _video(path):
    try:
        with open(path, "rb") as file:
            size = os.fstat(file.fileno()).st_size
            file.seek(max(0, size - _SONY_TAIL))
            tail = file.read()
            index = b"" if _SONY_DATE.search(tail) else _movie_index(file, size)
    except OSError:
        return None, ""
    model = _SONY_MODEL.search(tail) or _APPLE_MODEL.search(index)
    camera = model[1].decode("utf-8", "replace").strip() if model else ""
    if date := _SONY_DATE.search(tail):
        return _parse(date[1]), camera
    if date := _APPLE_DATE.search(index):  # the local time where it was filmed
        return _parse(date[1]), camera
    return _movie_date(index), camera


def _movie_index(file, size):
    """The "moov" part of an MP4 or MOV, which describes the video. Often it's at the end."""
    at = 0
    while at + 8 <= size:
        file.seek(at)
        head = file.read(16)
        length, name, skip = int.from_bytes(head[:4], "big"), head[4:8], 8
        if length == 1:
            length, skip = int.from_bytes(head[8:16], "big"), 16
        elif length == 0:
            length = size - at
        if length < skip:
            break
        if name == b"moov":
            file.seek(at + skip)
            return file.read(min(length - skip, _BIGGEST_INDEX))
        at += length
    return b""


def _movie_date(index):
    at = index.find(b"mvhd")
    if at < 0 or len(index) < at + 16:
        return None
    wide = index[at + 4] == 1
    seconds = int.from_bytes(index[at + 8 : at + (16 if wide else 12)], "big") - _SINCE_1904
    try:
        return _valid(datetime.datetime.fromtimestamp(seconds)) if seconds > 0 else None
    except (OSError, OverflowError, ValueError):
        return None


def video_seconds(path):
    """How long an MP4 or MOV plays, or 0 when the file doesn't say."""
    try:
        with open(path, "rb") as file:
            index = _movie_index(file, os.fstat(file.fileno()).st_size)
    except OSError:
        return 0
    at = index.find(b"mvhd")
    if at < 0:
        return 0
    wide = index[at + 4 : at + 5] == b"\1"
    start = at + (24 if wide else 16)
    scale = int.from_bytes(index[start : start + 4], "big")
    length = int.from_bytes(index[start + 4 : start + (12 if wide else 8)], "big")
    return round(length / scale) if scale and length < scale * 360_000 else 0


def when_taken(path, mtime):
    name = os.path.basename(path)
    named, has_time = from_name(name)
    recorded, camera = (_photo if media.kind_of(name) == "photo" else _video)(path)
    if named and not has_time and recorded and recorded.date() == named.date():
        named = recorded  # the same day, but with the exact time
    if named and (_PHONE_NAME.match(name) or _FACEBOOK.match(name)):
        return Taken(named, "phone", camera)
    if recorded:
        return Taken(recorded, "recorded", camera)
    if named:
        return Taken(named, "name", camera)
    try:
        moment = datetime.datetime.fromtimestamp(mtime).replace(microsecond=0)
    except (OSError, OverflowError, ValueError):
        moment = datetime.datetime(1970, 1, 1)
    return Taken(moment, "modified", camera)
