"""Find the photos and videos in a folder, and remember what was read about each one.

The first look at a folder reads every file's date. After that only new or changed files are read.
"""

import datetime
import hashlib
import os
import sqlite3
import stat
import threading
from dataclasses import dataclass

from . import dates, media, paths

PART = ".scrapbook-part"  # a copy that hasn't been checked yet
CHUNK = 4 * 1024 * 1024

_VERSION = 2  # raise this when dates are read differently: everything is read again
_SYSTEM_FOLDERS = {
    "$recycle.bin", "system volume information", "appdata", "node_modules", "__pycache__",
}  # fmt: skip
_ONLINE_ONLY = 0x1000 | 0x40000 | 0x400000  # opening one would make OneDrive download it
_SAVE_EVERY = 500


class Stopped(Exception):
    """The person pressed Stop."""


class FolderMissing(Exception):
    """The folder can't be reached, usually because its drive was unplugged."""


@dataclass
class File:
    path: str
    rel: str
    size: int
    mtime_ns: int
    kind: str  # photo, video or companion
    shelf: str = "photos"
    taken: datetime.datetime | None = None
    source: str = ""
    camera: str = ""
    seconds: int = 0


def file_hash(path, on_bytes=None, stop=None):
    """A fingerprint of a file's contents. Two files with the same one are identical."""
    digest = hashlib.blake2b(digest_size=16)
    with open(path, "rb") as file:
        size = min(CHUNK, os.fstat(file.fileno()).st_size + 1)  # a full-size buffer makes small files slow
        while block := file.read(size):
            if stop and stop():
                raise Stopped()
            digest.update(block)
            if on_bytes:
                on_bytes(len(block))
    return digest.hexdigest()


def walk(root, left, skip=(), quick=False):
    """Yield (path, relative path, details) for every normal file. `left` collects what is passed over.

    `quick` trusts the folder listing for sizes and times. Every file is checked again before it's changed.
    """
    skip = {paths.key(folder) for folder in skip}
    folders = [""]
    while folders:
        rel = folders.pop()
        try:
            with os.scandir(os.path.join(root, rel)) as entries:
                entries = sorted(entries, key=lambda entry: entry.name)
        except OSError:
            if not rel:
                raise FolderMissing(root) from None
            left.append((rel, "this folder can't be opened"))
            continue
        for entry in entries:
            name = os.path.join(rel, entry.name)
            try:
                if entry.is_symlink() or entry.is_junction():
                    left.append((name, "a link to somewhere else"))
                elif entry.is_dir():
                    if paths.key(entry.path) in skip:
                        continue
                    if entry.name.startswith(".") or entry.name.lower() in _SYSTEM_FOLDERS:
                        left.append((name, "a system folder"))
                    else:
                        folders.append(name)
                elif entry.is_file() and not entry.name.endswith(PART):
                    yield entry.path, name, entry.stat() if quick else os.stat(entry.path)
            except OSError:
                left.append((name, "it can't be opened"))
    if not os.path.isdir(root):  # unplugged while looking: this would seem like an empty folder
        raise FolderMissing(root)


class Index:
    """What was read about each file, kept in a small database that can always be rebuilt."""

    def __init__(self, path=None):
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path or os.path.join(paths.data_dir(), "index.sqlite3"), check_same_thread=False)
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = NORMAL")
        if self._db.execute("PRAGMA user_version").fetchone()[0] != _VERSION:
            self._db.execute("DROP TABLE IF EXISTS files")
            self._db.execute(f"PRAGMA user_version = {_VERSION}")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY, size INTEGER, mtime_ns INTEGER,"
            " taken TEXT, source TEXT, camera TEXT, hash TEXT, seconds INTEGER)"
        )
        self._db.commit()

    def close(self):
        self._db.close()

    def _known(self, path, size, mtime_ns):
        with self._lock:
            return self._db.execute(
                "SELECT taken, source, camera, hash FROM files WHERE path = ? AND size = ? AND mtime_ns = ?",
                (os.path.normcase(path), size, mtime_ns),
            ).fetchone()

    def _all_known(self, root):
        """Everything known below a folder at once, which is much faster than asking file by file."""
        start = os.path.normcase(os.path.join(root, ""))
        with self._lock:
            rows = self._db.execute(
                "SELECT path, size, mtime_ns, taken, source, camera, hash FROM files WHERE path >= ? AND path < ?", (start, start + "\U0010ffff")
            )
            return {row[:3]: row[3:] for row in rows}

    def details(self, path, size, mtime_ns, known=None):
        known = known.get((os.path.normcase(path), size, mtime_ns)) if known is not None else self._known(path, size, mtime_ns)
        if known and known[0]:
            return dates.Taken(datetime.datetime.fromisoformat(known[0]), known[1], known[2])
        taken = dates.when_taken(path, mtime_ns / 1e9)
        with self._lock:
            self._db.execute(
                "INSERT INTO files (path, size, mtime_ns, taken, source, camera, hash) VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (path) DO UPDATE SET size = excluded.size,"
                " mtime_ns = excluded.mtime_ns, taken = excluded.taken, source = excluded.source,"
                " camera = excluded.camera, hash = excluded.hash, seconds = NULL",
                (os.path.normcase(path), size, mtime_ns, taken.at.isoformat(), taken.source, taken.camera,
                 known[3] if known else None),
            )  # fmt: skip
        return taken

    def hash(self, path, size, mtime_ns, stop=None):
        known = self._known(path, size, mtime_ns)
        if known and known[3]:
            return known[3]
        digest = file_hash(path, stop=stop)
        with self._lock:
            self._db.execute(
                "INSERT INTO files (path, size, mtime_ns, hash) VALUES (?, ?, ?, ?) ON CONFLICT (path) DO UPDATE SET"
                " taken = CASE WHEN size = excluded.size AND mtime_ns = excluded.mtime_ns THEN taken END,"
                " size = excluded.size, mtime_ns = excluded.mtime_ns, hash = excluded.hash",
                (os.path.normcase(path), size, mtime_ns, digest),
            )
        return digest

    def seconds(self, path, size, mtime_ns):
        """A video's length. Call `details` first, which makes the row this is kept in."""
        name = os.path.normcase(path)
        with self._lock:
            row = self._db.execute("SELECT seconds FROM files WHERE path = ?", (name,)).fetchone()
        if row and row[0] is not None:
            return row[0]
        length = dates.video_seconds(path)
        with self._lock:
            self._db.execute("UPDATE files SET seconds = ? WHERE path = ?", (length, name))
        return length

    def moved(self, pairs):
        """Files that changed place keep what is known about them, so they aren't read again."""
        with self._lock:
            for old, new in pairs:
                self._db.execute("DELETE FROM files WHERE path = ?", (os.path.normcase(new),))
                self._db.execute("UPDATE files SET path = ? WHERE path = ?", (os.path.normcase(new), os.path.normcase(old)))
            self._db.commit()

    def save(self):
        with self._lock:
            self._db.commit()

    def scan(self, root, skip=(), on_progress=None, stop=None, quick=False):
        """Return (photos, videos and their companions; everything left alone, with the reason)."""
        found, left = [], []
        known = self._all_known(root)
        try:
            for path, rel, info in walk(root, left, skip, quick):
                if stop and stop():
                    raise Stopped()
                # Macs leave "._IMG_1.jpg" beside IMG_1.jpg. It isn't a picture.
                kind = "" if os.path.basename(rel).startswith("._") else media.kind_of(rel)
                if not kind:
                    left.append((rel, "not a photo or video"))
                    continue
                if getattr(info, "st_file_attributes", 0) & _ONLINE_ONLY:
                    left.append((rel, "it's only online, not on this computer"))
                    continue
                if not info.st_size:
                    left.append((rel, "the file is empty"))
                    continue
                file = File(path, rel, info.st_size, info.st_mtime_ns, kind)
                if kind != "companion":
                    try:
                        file.taken, file.source, file.camera = self.details(path, file.size, file.mtime_ns, known)
                    except OSError:
                        left.append((rel, "it can't be opened"))
                        continue
                    file.shelf = media.shelf_of(rel, kind)
                found.append(file)
                if len(found) % _SAVE_EVERY == 0:
                    self.save()
                if on_progress and len(found) % 100 == 0:
                    on_progress(len(found))
        finally:
            self.save()
        return found, left

    def sizes(self, root, skip=(), stop=None):
        """{size: [(path, size, modified)]} for the photos and videos already in a folder. Nothing is opened."""
        out = {}
        for path, rel, info in walk(root, [], skip):
            if stop and stop():
                raise Stopped()
            online = getattr(info, "st_file_attributes", 0) & _ONLINE_ONLY
            if media.kind_of(rel) and info.st_size and not online and stat.S_ISREG(info.st_mode):
                out.setdefault(info.st_size, []).append((path, info.st_size, info.st_mtime_ns))
        return out
