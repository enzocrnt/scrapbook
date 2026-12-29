"""Read an album from its folders: years, months, days and trips, with the names people gave them.

The folders are the album. A day's name is the end of its folder's name, so renaming the folder in
File Explorer renames it here too. Changing a name here works out which files move, and nothing else.
"""

import datetime
import hashlib
import os
import re
from collections import Counter
from dataclasses import dataclass, field

from . import layout, media
from . import plan as planning

_MONTH = "|".join(layout.MONTHS)
_MONTH_FOLDERS = [
    ("full", re.compile(rf"^(?P<y>\d{{4}})-(?P<m>\d\d) ({_MONTH})\b", re.IGNORECASE)),
    ("full", re.compile(r"^(?P<y>\d{4})-(?P<m>\d\d)(?![-\d])")),
    ("mine", re.compile(r"^(?P<m>\d\d)-00-(?P<y>\d{4})\b")),
    ("num", re.compile(rf"^(?P<m>\d\d) ({_MONTH})\b(?! \d)", re.IGNORECASE)),
    ("name", re.compile(rf"^(?P<n>{_MONTH})\b(?! \d)", re.IGNORECASE)),
]
_ISO = re.compile(r"^(\d{4})-(\d\d)-(\d\d)(?!\d)")
_NUMBERS = re.compile(r"^(\d\d)-(\d\d)-(\d{4})(?!\d)")
_WORD = re.compile(rf"^({_MONTH}) (\d{{1,2}})(?!\d)", re.IGNORECASE)
_DAY = re.compile(r"^(\d\d)(?= |$)")
_SHORT = re.compile(r"^(\d\d)-(\d\d)(?![-\d])")


class Changed(planning.Refused):
    """The files aren't how they were when the preview was made."""


@dataclass(frozen=True)
class Trip:
    a: datetime.date
    b: datetime.date
    name: str
    folder: str = ""  # its folder as it's written now, so an unchanged trip keeps it exactly

    def covers(self, day):
        return self.a <= day <= self.b


@dataclass
class Where:
    """What a file's folders say about it."""

    base: tuple = ()  # down to the month
    levels: tuple = ()  # what each base folder is: "year", "month" or ""
    year: int = 0
    month: int = 0
    month_style: str = ""
    trip: Trip | None = None
    day: datetime.date | None = None
    day_name: str = ""
    day_folder: str = ""
    date_style: str = ""
    tail: tuple = ()  # below the day: the camera, or Photos and Videos


def _make_date(y, m, d):
    try:
        return datetime.date(int(y), int(m), int(d))
    except ValueError:
        return None


def _read_date(text, prefer, year, month):
    """Return (date, style, the rest of the text), or None."""
    if match := _ISO.match(text):
        if day := _make_date(*match.groups()):
            return day, "iso", text[match.end():]
    if match := _NUMBERS.match(text):
        one, two, y = match.groups()
        us, eu = _make_date(y, one, two), _make_date(y, two, one)
        if us and eu and month and us.month != eu.month and month in (us.month, eu.month):
            day = us if us.month == month else eu
        else:
            day = (eu or us) if prefer == "eu" else (us or eu)
        if day:
            return day, "eu" if day == eu and (day != us or prefer == "eu") else "us", text[match.end():]
    if year and (match := _WORD.match(text)):
        number = [m.lower() for m in layout.MONTHS].index(match[1].lower()) + 1
        if day := _make_date(year, number, match[2]):
            return day, "word", text[match.end():]
    if prefer == "day" and year and month and (match := _DAY.match(text)):
        if day := _make_date(year, month, match[1]):
            return day, "day", text[match.end():]
    return None


def _read_trip(text, folder, prefer, year, month):
    first = _read_date(text, prefer, year, month)
    if not first or not first[2].startswith(" to "):
        return None
    a, style, rest = first
    rest = rest[4:]
    if style == "iso" and (match := _SHORT.match(rest)):
        b, name = _make_date(a.year, *match.groups()), rest[match.end():]
    else:
        last = _read_date(rest, style, a.year, a.month)
        if not last:
            return None
        b, _, name = last
        if b < a and style == "day":  # 30 to 02 runs into the next month
            b = _make_date(a.year + a.month // 12, a.month % 12 + 1, b.day)
        elif b < a and style == "word":
            b = _make_date(a.year + 1, b.month, b.day)
    if not b or b < a or not name.strip():
        return None
    return Trip(a, b, name.strip(), folder), style


def read_folders(parts, prefer="iso"):
    """Work out what each folder in a file's path is for."""
    out, base, levels = Where(), [], []
    parts = list(parts)
    while parts:
        part = parts[0]
        if not out.month and not out.day and not out.trip:
            if not out.year and re.fullmatch(r"(19|20)\d\d", part):
                out.year = int(part)
                base.append(parts.pop(0))
                levels.append("year")
                continue
            for style, pattern in _MONTH_FOLDERS:
                if match := pattern.match(part):
                    found = match.groupdict()
                    number = int(found["m"]) if found.get("m") else [m.lower() for m in layout.MONTHS].index(found["n"].lower()) + 1
                    if 1 <= number <= 12:
                        out.month, out.month_style = number, style
                        out.year = int(found.get("y") or out.year)
                    break
            if out.month:
                base.append(parts.pop(0))
                levels.append("month")
                continue
        if not out.trip and not out.day and (trip := _read_trip(part, part, prefer, out.year, out.month)):
            out.trip, out.date_style = trip
            parts.pop(0)
            continue
        month = out.month if not out.trip else 0
        if not out.day and (read := _read_date(part, prefer, out.year, month or out.month)):
            day, style, rest = read
            if not rest or rest.startswith(" "):
                out.day, out.date_style, out.day_name, out.day_folder = day, style, rest.strip(), part
                parts.pop(0)
                out.tail = tuple(parts)
                break
        if out.month or out.trip:
            out.tail = tuple(parts)
            break
        base.append(parts.pop(0))  # a folder that isn't about dates, above any that is
        levels.append("")
    out.base, out.levels = tuple(base), tuple(levels)
    return out


@dataclass
class Photo:
    """One thing in the album. A RAW with its JPEG, or a Live Photo with its clip, is one photo."""

    id: str
    files: list
    main: object
    day: datetime.date
    minute: int
    kind: str  # photo, video, shot or saved
    camera: str
    seconds: int
    where: Where
    fav: bool = False

    @property
    def folder(self):
        return os.path.dirname(self.main.rel)

    @property
    def size(self):
        return sum(f.size for f in self.files)


@dataclass
class Move:
    old: str
    new: str
    size: int
    mtime_ns: int


@dataclass
class Change:
    """What a new name or date would do. The preview and the real thing both use this."""

    moves: list = field(default_factory=list)
    folders: list = field(default_factory=list)  # (from, to, how many files)

    @property
    def seal(self):
        text = "\n".join(f"{m.old}|{m.new}|{m.size}|{m.mtime_ns}" for m in self.moves)
        return hashlib.blake2b(text.encode("utf-8", "surrogatepass"), digest_size=12).hexdigest()


def photo_id(path):
    return hashlib.blake2b(os.path.normcase(path).encode("utf-8", "surrogatepass"), digest_size=8).hexdigest()


class Album:
    def __init__(self, root, photos, choices, left=()):
        self.root, self.photos, self.choices, self.left = root, photos, choices, list(left)
        self.by_id = {p.id: p for p in photos}
        self.names, self.trips = {}, []
        for p in photos:
            if p.where.day and p.where.day_name:
                self.names.setdefault(p.where.day, p.where.day_name)
            if p.where.trip and p.where.trip not in self.trips:
                self.trips.append(p.where.trip)
        self.trips.sort(key=lambda t: (t.a, t.b, t.name))

    # ----- names and dates: which files would move -----------------------------------------
    def date_name(self, day):
        return layout.DATE_NAMES[self.choices.date](day)

    def trip_folder(self, trip):
        if trip.folder:
            return trip.folder
        end = self.date_name(trip.b)
        if self.choices.date == "iso" and trip.a.year == trip.b.year:
            end = f"{trip.b:%m-%d}"
        return f"{self.date_name(trip.a)} to {end} {trip.name}"

    def _target(self, photo, day, names, trips, shelf):
        """The folder a photo belongs in, once it has this day and these names."""
        w = photo.where
        trip = next((t for t in trips if t.covers(day)), None)
        anchor = trip.a if trip else day
        base = w.base
        if (w.year and w.year != anchor.year) or (w.month and w.month != anchor.month):
            swap = {"year": f"{anchor.year}", "month": layout.MONTH_NAMES[w.month_style or self.choices.month](anchor)}
            wanted = [swap.get(level, part) for level, part in zip(w.levels, w.base)]
            base = tuple(os.path.relpath(shelf.find(wanted), self.root).split(os.sep))
        parts, trip_dir, day_dir = [*base], None, None
        if trip:
            parts.append(self.trip_folder(trip))
            trip_dir = tuple(parts)
        name = names.get(day, "")
        if name or "date" in self.choices.levels:
            same = w.day == day and w.day_name == name
            parts.append(w.day_folder if same else f"{self.date_name(day)} {name}".strip())
            day_dir = tuple(parts)
        return parts, w.tail, trip_dir, day_dir

    def _change(self, photos, day_of, names, trips):
        shelf, change, used = layout.Shelf(self.root), Change(), set()
        counts, whole = Counter(), {}
        moving = set()
        for photo in photos:
            parts, tail, trip_dir, day_dir = self._target(photo, day_of(photo), names, trips, shelf)
            folder = os.path.join(self.root, *parts, *tail)
            old_folder = os.path.dirname(photo.main.path)
            stays = _same_text(folder, old_folder)

            def spots(n):
                return [os.path.join(folder, media.numbered(os.path.basename(f.rel), n)) for f in photo.files]

            n = 1
            while not stays and any(
                s.lower() in used or (os.path.lexists(s) and not _same_text(s, f.path, True))
                for s, f in zip(spots(n), photo.files)
            ):
                n += 1
            targets = [f.path for f in photo.files] if stays else spots(n)
            used.update(t.lower() for t in targets)
            for file, new in zip(photo.files, targets):
                change.moves.append(Move(file.path, new, file.size, file.mtime_ns))
                moving.add(os.path.normcase(file.path))
            here, w = self._named_part(photo), photo.where
            old_trip = here[: len(w.base) + 1] if w.trip else None
            for was, now in ((old_trip, trip_dir), (here if w.day_folder else None, day_dir)):
                if was and now:  # a named folder that turns into another one takes everything in it along
                    whole.setdefault(os.path.join(self.root, *was), set()).add(os.path.join(self.root, *now))
            if not stays:
                counts[os.path.join(*here) if here else ".", os.path.join(*parts) if parts else "."] += 1
        change.folders = sorted((a, b, n) for (a, b), n in counts.items())
        for old, new in sorted(whole.items(), key=lambda item: -len(item[0])):
            staying = any(p.main.path.startswith(old + os.sep) and os.path.normcase(p.main.path) not in moving for p in self.photos)
            if len(new) == 1 and old not in new and not staying:
                self._bring_the_rest(old, new.pop(), change, moving, used)
        return change

    def _named_part(self, photo):
        folder = photo.folder.split(os.sep) if photo.folder else []
        return folder[: len(folder) - len(photo.where.tail)] if photo.where.tail else folder

    def _bring_the_rest(self, old, new, change, moving, used):
        """Project files or notes someone keeps in a day's folder move with it when it's renamed."""
        for where, folders, names in os.walk(old):
            folders[:] = [f for f in folders if not os.path.islink(os.path.join(where, f)) and not os.path.isjunction(os.path.join(where, f))]
            for name in names:
                path = os.path.join(where, name)
                if os.path.normcase(path) in moving or os.path.islink(path):
                    continue
                spot = os.path.join(new, os.path.relpath(path, old))
                if os.path.lexists(spot) and not _same_text(spot, path, True) or spot.lower() in used:
                    continue
                info = os.stat(path)
                moving.add(os.path.normcase(path))
                used.add(spot.lower())
                change.moves.append(Move(path, spot, info.st_size, info.st_mtime_ns))

    def name_day(self, day, name):
        name = name.strip()
        if name:
            _check_name(name)
        names = {**self.names, day: name}
        on = [p for p in self.photos if p.day == day]
        if not on:
            raise planning.Refused("There are no photos on that day.")
        return _only_moves(self._change(on, lambda p: p.day, names, self.trips))

    def set_trip(self, old, new):
        """Add, change or remove (new=None) a trip. `old` is the Trip it replaces."""
        trips = [t for t in self.trips if t != old]
        if new:
            _check_name(new.name)
            if new.b < new.a:
                raise planning.Refused("The last day is before the first day.")
            for t in trips:
                if t.a <= new.b and new.a <= t.b:
                    raise planning.Refused(f"{t.name} already covers some of those days. Choose other days, or edit that one.")
            if old and (old.a, old.b, old.name) == (new.a, new.b, new.name):
                return Change()
        ranges = [t for t in (old, new) if t]
        on = [p for p in self.photos if any(t.covers(p.day) for t in ranges) or (old and p.where.trip == old)]
        if new and not any(new.covers(p.day) for p in on):
            raise planning.Refused("There are no photos on those days.")
        return _only_moves(self._change(on, lambda p: p.day, self.names, trips + ([new] if new else [])))

    def fix_date(self, ids, day):
        if day > datetime.date.today():
            raise planning.Refused("That date is in the future.")
        chosen = [self.by_id[i] for i in ids if i in self.by_id and self.by_id[i].day != day]
        if not chosen:
            raise planning.Refused("These files already have that date.")
        return self._change(chosen, lambda p: day, self.names, self.trips)


def _only_moves(change):
    change.moves = [m for m in change.moves if m.old != m.new]
    return change


def _same_text(one, other, exact=False):
    """Whether two paths are the same place. A folder renamed only from "beach" to "Beach" still counts as a change."""
    return os.path.normcase(one) == os.path.normcase(other) if exact else one == other


def _check_name(name):
    if problem := layout.name_problem(name):
        raise planning.Refused(problem)


# ----- reading an album from disk ------------------------------------------------------------
def guess_layout(rels):
    """How an album's folders are named, for one that Scrapbook didn't make."""
    months, dates_, year, by_date, last = Counter(), Counter(), 0, 0, Counter()
    for rel in rels:
        w = read_folders(rel.split(os.sep)[:-1])
        months[w.month_style] += 1
        dates_[w.date_style] += 1
        year += "year" in w.levels
        by_date += bool(w.day and not w.day_name)
        if w.tail:
            last[w.tail[-1]] += 1
    levels = [level for level, on in (("year", year), ("month", len(months) - ("" in months)), ("date", by_date)) if on]
    month = next((m for m, _ in months.most_common() if m), "full")
    date = next((d for d, _ in dates_.most_common() if d), "iso")
    names = {"photos": "Photos", "videos": "Videos", "shots": "Screenshots", "saved": "Saved"}
    if "Pics" in last or "Vids" in last:
        names.update(photos="Pics", videos="Vids")
    return layout.Layout(levels or ("year", "month"), month, date, names=names)


def read(root, index, marks, choices=None, on_progress=None, stop=None):
    """Look through the album's folders and return an Album."""
    root = os.path.abspath(root)
    files, left = index.scan(root, on_progress=on_progress, stop=stop, quick=True)
    groups, alone = planning.group_files(files)
    choices = choices or guess_layout([f.rel for f in files])
    known = marks.all([f for g in groups for f in g])
    saved = choices.names["saved"].lower()
    folders, photos = {}, []
    for group in groups:
        main = min(
            (f for f in group if f.kind != "companion"),
            key=lambda f: (f.kind == "video", media.extension(f.rel) in media.RAW, f.rel),
        )
        folder = os.path.dirname(main.rel)
        if folder not in folders:
            folders[folder] = read_folders(folder.split(os.sep) if folder else [], choices.date)
        where = folders[folder]
        fav, fixed = known.get(os.path.normcase(main.path), (0, ""))
        day = main.taken.date()
        if where.day:
            day = where.day
        elif where.trip and not where.trip.covers(day):
            day = where.trip.a
        if fixed and not (where.day and where.day != datetime.date.fromisoformat(fixed)):
            day = datetime.date.fromisoformat(fixed)
        kind = "video" if main.kind == "video" else "photo"
        if main.shelf == "shots":
            kind = "shot"
        elif main.shelf == "saved" or (where.tail and where.tail[-1].lower() == saved and "saved" in choices.apart):
            kind = "saved"
        seconds = index.seconds(main.path, main.size, main.mtime_ns) if main.kind == "video" else 0
        camera = next((f.camera for f in group if f.camera), "")
        photos.append(
            Photo(photo_id(main.path), group, main, day, main.taken.hour * 60 + main.taken.minute, kind, camera, seconds, where, bool(fav))
        )
    index.save()
    photos.sort(key=lambda p: (p.day, p.minute, p.main.rel))
    return Album(root, photos, choices, left + [(f.rel, "the photo or video it belongs to isn't here") for f in alone])


def twins(album, index, on_progress=None, stop=None):
    """[(extra copy, the one that stays)] for photos whose files are exactly the same."""
    by_size = {}
    for p in album.photos:
        by_size.setdefault(tuple(sorted(f.size for f in p.files)), []).append(p)
    maybe = [group for group in by_size.values() if len(group) > 1]
    total, done, out = sum(map(len, maybe)), 0, []
    for group in maybe:
        same = {}
        for p in group:
            try:
                digest = tuple(sorted(index.hash(f.path, f.size, f.mtime_ns, stop) for f in p.files))
            except OSError:
                continue
            same.setdefault(digest, []).append(p)
            done += 1
            if on_progress:
                on_progress(done, total)
        for copies in same.values():
            # The one that stays: a favorite first, then one in a named folder, then the oldest place.
            copies.sort(key=lambda p: (not p.fav, not (p.where.day_name or p.where.trip), len(p.main.rel), p.main.rel))
            out += [(extra, copies[0]) for extra in copies[1:]]
    index.save()
    return out
