"""Decide what goes where, without touching a single file. This is the preview."""

import datetime
import ntpath
import os
import shutil
from collections import Counter
from dataclasses import dataclass, field

from . import dates, layout, media, paths, scan

_TOGETHER = datetime.timedelta(seconds=5)  # a Live Photo and its clip, or a RAW and its JPEG


class Refused(ValueError):
    """These folders can't be used, and why, in words the person can act on."""


@dataclass
class Item:
    file: scan.File
    to: str = ""  # the full path it gets, or "" when it stays
    same_as: str = ""  # an identical file, when this one is a duplicate
    guess: bool = False  # only its modified date is known


@dataclass
class Plan:
    source: str
    album: str
    mode: str  # copy or move
    items: list[Item] = field(default_factory=list)
    left: list[tuple[str, str]] = field(default_factory=list)  # (file, why it's left alone)
    needs: int = 0  # bytes this will add to the album's drive
    free: int = 0

    @property
    def going(self):
        return [item for item in self.items if item.to]

    @property
    def duplicates(self):
        return [item for item in self.items if item.same_as]

    @property
    def guesses(self):
        return [item for item in self.going if item.guess]

    def folders(self):
        """{album folder: number of files going there}"""
        return dict(sorted(Counter(os.path.relpath(os.path.dirname(i.to), self.album) for i in self.going).items()))


def _system_folders():
    names = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "APPDATA", "LOCALAPPDATA")
    found = [os.environ[name] for name in names if os.environ.get(name)]
    if os.name != "nt":
        found += ["/bin", "/boot", "/dev", "/etc", "/lib", "/proc", "/sbin", "/sys", "/usr", "/var", "/System", "/Library"]
    return found


def _allowed(folder, label):
    if not folder or not folder.strip():
        raise Refused(f"Choose the {label} folder first.")
    if not os.path.isabs(folder):
        raise Refused(f"The {label} folder needs its full location, such as C:\\Photos.")
    app = [paths.APP_DIR, paths.data_dir()]
    if any(paths.is_inside(folder, place) for place in app):
        raise Refused(f"The {label} folder belongs to Scrapbook itself. Choose another one.")
    temp = os.environ.get("TEMP") or os.environ.get("TMPDIR")
    in_temp = bool(temp) and paths.is_inside(folder, temp)  # inside AppData, but not a system folder
    home = paths.key(os.path.expanduser("~"))
    system_drive = ntpath.splitdrive(os.environ.get("SystemRoot", "C:\\"))[0] + "\\" if os.name == "nt" else "/"
    if (not in_temp and any(paths.is_inside(folder, place) for place in _system_folders())) or paths.key(folder) in (
        home,
        paths.key(os.path.dirname(home)),
        paths.key(system_drive),
    ):
        raise Refused(f"The {label} folder has system files in it. Choose a folder inside it instead.")


def check_folders(source, album):
    """Refuse folders that could cause harm, before anything is read."""
    _allowed(source, "From")
    _allowed(album, "To")
    if not os.path.isdir(source):
        raise Refused("The From folder can't be found. If it's on another drive, check that it's plugged in.")
    if os.path.exists(album) and not os.path.isdir(album):
        raise Refused("The To location is a file, not a folder.")
    if not os.path.isdir(nearest(album)):
        raise Refused("The To folder's drive can't be found. Check that it's plugged in.")
    if paths.key(source) == paths.key(album):
        raise Refused("From and To are the same folder. Choose a different one for the album.")


def nearest(folder):
    """The folder itself, or the closest one above it that already exists."""
    while not os.path.isdir(folder) and os.path.dirname(folder) != folder:
        folder = os.path.dirname(folder)
    return folder


def same_drive(source, album):
    return os.stat(source).st_dev == os.stat(nearest(album)).st_dev


def group_files(files):
    """Put files that belong together in one group: RAW and JPEG, Live Photos, edits and camera notes."""
    by_name, groups, alone = {}, [], []
    for file in files:
        by_name.setdefault(media.pair_key(file.rel), []).append(file)
    for named in by_name.values():
        main = [f for f in named if f.kind != "companion"]
        main.sort(key=lambda f: (f.kind == "video", media.extension(f.rel) not in media.RAW, f.rel))
        mine = []
        for file in main:
            for group in mine:
                first = group[0]
                raw = media.extension(first.rel) in media.RAW and "modified" in (file.source, first.source)
                if abs(file.taken - first.taken) <= _TOGETHER or raw:
                    group.append(file)
                    break
            else:
                mine.append([file])
        for note in (f for f in named if f.kind == "companion"):
            if not mine:
                alone.append(note)
                continue
            wants_video = media.extension(note.rel) in ("thm", "lrv", "xml")
            owner = next((g for g in mine if any((f.kind == "video") == wants_video for f in g)), mine[0])
            owner.append(note)
        groups += mine
    return groups, alone


@dataclass
class Look:
    """What was found in both folders, before deciding where anything goes."""

    source: str
    album: str
    files: list
    left: list
    there: dict  # {size: files already in the album}


def look(source, album, index, skip=(), on_progress=None, stop=None):
    """Read both folders. `skip` holds folders in From that were unticked."""
    check_folders(source, album)
    source, album = os.path.abspath(source), os.path.abspath(album)
    app = [paths.APP_DIR, paths.data_dir()]

    unticked = [os.path.join(source, folder) for folder in skip]
    files, left = index.scan(source, [*app, *unticked, album], on_progress, stop)
    there = index.sizes(album, [*app, source], stop) if os.path.isdir(album) else {}
    return Look(source, album, files, left, there)


def make(source, album, choices=None, mode="copy", index=None, skip=(), on_progress=None, stop=None):
    """Read both folders and return the Plan."""
    index = index or scan.Index()
    return arrange(look(source, album, index, skip, on_progress, stop), choices, mode, index, stop)


def arrange(seen, choices=None, mode="copy", index=None, stop=None, on_progress=None):
    """Decide where each file goes."""
    if mode not in ("copy", "move"):
        raise Refused("Choose Copy or Move.")
    source, album, files, there = seen.source, seen.album, seen.files, seen.there
    choices, index = choices or layout.Layout(), index or scan.Index()
    plan = Plan(source, album, mode, left=list(seen.left))

    groups, alone = group_files(files)
    plan.left += [(note.rel, "the photo or video it belongs to isn't here") for note in alone]
    trust = {name: n for n, name in enumerate(dates.SOURCES)}
    # When two files are identical, the one with companions and the better date is kept.
    groups.sort(key=lambda g: (-len(g), min(trust[f.source] for f in g if f.source), len(g[0].rel), g[0].rel))

    sizes = Counter(f.size for f in files)
    kept = {}  # contents -> the file from this folder that goes to the album

    def contents(file):
        return index.hash(file.path, file.size, file.mtime_ns, stop)

    def twin(file):
        """An identical file that's already in the album or already on its way there."""
        if file.size not in there and sizes[file.size] < 2:
            return ""  # nothing else has this size, so there is no need to read it
        digest = contents(file)
        if digest in kept:
            return kept[digest]
        for path, size, mtime_ns in there.get(file.size, ()):
            try:
                if index.hash(path, size, mtime_ns, stop) == digest:
                    return path
            except OSError:
                continue
        return ""

    taken_names = set()
    shelves = layout.Shelf(album)
    for n, group in enumerate(groups):
        if on_progress and n % 50 == 0:
            on_progress(n, len(groups))
        try:
            twins = [twin(file) for file in group]
        except OSError:
            plan.left += [(file.rel, "it can't be opened") for file in group]
            continue
        if all(twins):
            plan.items += [Item(file, same_as=same) for file, same in zip(group, twins)]
            continue
        best = min((f for f in group if f.source), key=lambda f: trust[f.source])
        camera = next((f.camera for f in group if f.camera), "")
        folder = shelves.find(choices.folders(best.taken, camera, group[0].shelf))

        def spots(n):
            return [os.path.join(folder, media.numbered(os.path.basename(f.rel), n)) for f in group]

        def is_free(file, spot, same):
            if os.path.normcase(spot).lower() in taken_names:
                return False
            return not os.path.lexists(spot) or (bool(same) and paths.key(same) == paths.key(spot))

        if all(os.path.lexists(s) and paths.key(s) == paths.key(f.path) for f, s in zip(group, spots(1))):
            plan.left += [(f.rel, "it's already in the right place") for f in group]
            continue
        n = 1
        while not all(is_free(*each) for each in zip(group, spots(n), twins)):
            n += 1
        for file, spot, same in zip(group, spots(n), twins):
            taken_names.add(os.path.normcase(spot).lower())
            if same and paths.key(same) == paths.key(spot):  # half of the pair is there already
                plan.items.append(Item(file, same_as=same))
                continue
            plan.items.append(Item(file, to=spot, guess=best.source == "modified"))
            if sizes[file.size] > 1 or file.size in there:
                kept.setdefault(contents(file), spot)
    index.save()
    plan.items.sort(key=lambda item: os.path.dirname(item.to))  # folder by folder, so progress is easy to follow

    moves_inside = mode == "move" and same_drive(source, album)
    plan.needs = 0 if moves_inside else sum(item.file.size for item in plan.going)
    plan.free = shutil.disk_usage(nearest(album)).free
    return plan
