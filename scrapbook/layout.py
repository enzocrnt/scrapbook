"""How folders are named: the default, the ready-made choices, and custom ones."""

import os
import re
from dataclasses import dataclass, field

MONTHS = "January February March April May June July August September October November December".split()
SHORT = "Jan. Feb. Mar. Apr. May June July Aug. Sept. Oct. Nov. Dec.".split()

LEVELS = ("year", "month", "date", "camera")
MONTH_NAMES = {
    "full": lambda t: f"{t:%Y-%m} {MONTHS[t.month - 1]}",  # 2026-04 April
    "num": lambda t: f"{t:%m} {MONTHS[t.month - 1]}",  # 04 April
    "name": lambda t: MONTHS[t.month - 1],  # April
    "mine": lambda t: f"{t:%m}-00-{t:%Y} ({SHORT[t.month - 1]} {t:%Y})",  # 04-00-2026 (Apr. 2026)
}
DATE_NAMES = {
    "iso": lambda t: f"{t:%Y-%m-%d}",
    "us": lambda t: f"{t:%m-%d-%Y}",
    "eu": lambda t: f"{t:%d-%m-%Y}",
    "word": lambda t: f"{MONTHS[t.month - 1]} {t.day}",
    "day": lambda t: f"{t:%d}",
}
SHELVES = ("photos", "videos", "shots", "saved")
NO_CAMERA = "Unknown camera"

_NOT_ALLOWED = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)
# "2026-04-03 to 04-06 Beach week" isn't the folder for April 3
_TRIP = re.compile(rf" to (\d|({'|'.join(MONTHS)}) \d)")


class BadLayout(ValueError):
    """What's wrong, in words the person can act on."""


def name_problem(name):
    """Why Windows wouldn't accept this folder name, or None."""
    if not name.strip():
        return "Type a folder name."
    if bad := _NOT_ALLOWED.search(name):
        return f"Folder names can't have {bad[0]!r} in them." if bad[0].isprintable() else "That name has a hidden character."
    if _RESERVED.fullmatch(name.strip()):
        return f"Windows keeps the name {name.strip()} for itself."
    if name != name.strip() or name.endswith("."):
        return "Folder names can't start or end with a space, or end with a period."
    if len(name) > 80:
        return "That name is too long. Use up to 80 letters."  # Windows has a limit for the whole path
    return None


def _safe(name):
    return _NOT_ALLOWED.sub("-", name).strip(" .") or NO_CAMERA


@dataclass(frozen=True)
class Layout:
    levels: tuple = ("year", "month")
    month: str = "full"
    date: str = "iso"
    apart: frozenset = frozenset({"videos", "shots", "saved"})  # kinds that get their own folder
    names: dict = field(
        default_factory=lambda: {"photos": "Photos", "videos": "Videos", "shots": "Screenshots", "saved": "Saved"}
    )

    def __post_init__(self):
        object.__setattr__(self, "levels", tuple(self.levels))
        object.__setattr__(self, "apart", frozenset(self.apart))
        if not self.levels or set(self.levels) - set(LEVELS) or len(set(self.levels)) != len(self.levels):
            raise BadLayout("Choose at least one folder level, and each one only once.")
        if self.month not in MONTH_NAMES or self.date not in DATE_NAMES:
            raise BadLayout("That date format isn't one of the choices.")
        if self.apart - set(SHELVES[1:]):
            raise BadLayout("Only videos, screenshots and chat photos can be kept apart.")
        if set(self.names) != set(SHELVES):
            raise BadLayout("Every kind of file needs a folder name.")
        if self.apart:
            used = [self.names[shelf] for shelf in SHELVES if shelf == "photos" or shelf in self.apart]
            for name in used:
                if problem := name_problem(name):
                    raise BadLayout(problem)
            if len({name.lower() for name in used}) < len(used):
                raise BadLayout("Two kinds of files have the same folder name.")

    def folders(self, taken, camera, shelf):
        """The folder names for one file, from the top down."""
        made = {
            "year": lambda: f"{taken:%Y}",
            "month": lambda: MONTH_NAMES[self.month](taken),
            "date": lambda: DATE_NAMES[self.date](taken),
            "camera": lambda: _safe(camera or NO_CAMERA),
        }
        parts = [made[level]() for level in self.levels]
        if self.apart:
            parts.append(self.names[shelf if shelf in self.apart else "photos"])
        return parts


PRESETS = {
    "month": Layout(),
    "date": Layout(levels=("year", "month", "date")),
    "enzo": Layout(
        month="mine",
        apart={"videos"},
        names={"photos": "Pics", "videos": "Vids", "shots": "Screenshots", "saved": "Saved"},
    ),
}


class Shelf:
    """Finds a file's folder in the album, reusing folders that people added words to."""

    def __init__(self, root):
        self.root = root
        self._seen = {}

    def _inside(self, folder):
        if folder not in self._seen:
            try:
                with os.scandir(folder) as entries:
                    self._seen[folder] = sorted(e.name for e in entries if e.is_dir(follow_symlinks=False))
            except OSError:  # it doesn't exist yet
                self._seen[folder] = []
        return self._seen[folder]

    def find(self, parts):
        folder = self.root
        for part in parts:
            folder = os.path.join(folder, self._match(folder, part))
        return folder

    def _match(self, folder, wanted):
        names, low = self._inside(folder), wanted.lower()
        for name in names:
            if name.lower() == low:
                return name
        for name in names:
            if name.lower().startswith(low + " ") and not _TRIP.match(name[len(wanted):]):
                return name
        return wanted
