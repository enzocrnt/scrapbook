"""What people add to a photo: hearts, corrected dates and covers. Kept here, never inside the photo.

Each one is stored with the file's location. When Scrapbook moves a file, its marks move too. When
it was moved in File Explorer, it's recognized by its name, size and modified time.
"""

import os
import sqlite3
import threading

from . import paths

_SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    path TEXT PRIMARY KEY, name TEXT NOT NULL, size INTEGER NOT NULL, mtime_ns INTEGER NOT NULL,
    fav INTEGER NOT NULL DEFAULT 0, day TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS covers (what TEXT PRIMARY KEY, path TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS days_before (run INTEGER NOT NULL, path TEXT NOT NULL, day TEXT NOT NULL);
"""


def _key(path):
    return os.path.normcase(path)


class Marks:
    def __init__(self, folder=None):
        self._lock = threading.RLock()
        self._db = sqlite3.connect(
            os.path.join(folder or paths.data_dir(), "marks.sqlite3"), check_same_thread=False
        )
        self._db.executescript(_SCHEMA)

    def close(self):
        self._db.close()

    def all(self, files):
        """{path key: (fav, day)} for `files`, finding the ones that were moved outside Scrapbook."""
        with self._lock:
            rows = self._db.execute("SELECT path, name, size, mtime_ns, fav, day FROM files").fetchall()
            if not rows:
                return {}
            here = {_key(f.path): f for f in files}
            out = {row[0]: (row[4], row[5]) for row in rows if row[0] in here}
            lost = {(row[1], row[2], row[3]): row for row in rows if row[0] not in here}
            if lost:
                for key, file in here.items():
                    row = lost.get((os.path.basename(key), file.size, file.mtime_ns))
                    if row and key not in out and not os.path.lexists(row[0]):
                        self._follow(row[0], key)
                        out[key] = (row[4], row[5])
                self._db.commit()
            return out

    def covers(self):
        with self._lock:
            return dict(self._db.execute("SELECT what, path FROM covers"))

    def set_cover(self, what, path):
        with self._lock, self._db:
            self._db.execute("INSERT OR REPLACE INTO covers VALUES (?, ?)", (what, _key(path)))

    def rename_cover(self, old, new):
        with self._lock, self._db:
            if self._db.execute("SELECT 1 FROM covers WHERE what = ?", (old,)).fetchone():
                self._db.execute("DELETE FROM covers WHERE what = ?", (new,))
                self._db.execute("UPDATE covers SET what = ? WHERE what = ?", (new, old))

    def _set(self, file, **change):
        ((name, value),) = change.items()
        self._db.execute(
            f"INSERT INTO files (path, name, size, mtime_ns, {name}) VALUES (?, ?, ?, ?, ?)"
            f" ON CONFLICT (path) DO UPDATE SET size = excluded.size, mtime_ns = excluded.mtime_ns, {name} = excluded.{name}",
            (_key(file.path), os.path.basename(_key(file.path)), file.size, file.mtime_ns, value),
        )
        self._db.execute("DELETE FROM files WHERE fav = 0 AND day = ''")

    def favorite(self, file, on):
        with self._lock, self._db:
            self._set(file, fav=int(on))

    def set_days(self, run, files, day):
        """Remember corrected dates, and what they were so Undo can bring that back."""
        with self._lock, self._db:
            for file in files:
                row = self._db.execute("SELECT day FROM files WHERE path = ?", (_key(file.path),)).fetchone()
                self._db.execute("INSERT INTO days_before VALUES (?, ?, ?)", (run, _key(file.path), row[0] if row else ""))
                self._set(file, day=day)

    def restore_days(self, run, files):
        with self._lock, self._db:
            before = dict(self._db.execute("SELECT path, day FROM days_before WHERE run = ?", (run,)))
            for file in files:
                if _key(file.path) in before:
                    self._set(file, day=before[_key(file.path)])

    def moved(self, pairs):
        with self._lock, self._db:
            for old, new in pairs:
                self._follow(_key(old), _key(new))

    def _follow(self, old, new):
        if old == new:
            return
        if self._db.execute("SELECT 1 FROM files WHERE path = ?", (old,)).fetchone():
            self._db.execute("DELETE FROM files WHERE path = ?", (new,))
            self._db.execute("UPDATE files SET path = ?, name = ? WHERE path = ?", (new, os.path.basename(new), old))
        self._db.execute("UPDATE covers SET path = ? WHERE path = ?", (new, old))
