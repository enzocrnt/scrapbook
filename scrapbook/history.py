"""What Scrapbook did, file by file, so any of it can be undone.

Every file is written down before anything happens to it. If the app is closed halfway or a drive
is unplugged, `recover` looks at the disk to see how far each unfinished file got.
"""

import datetime
import functools
import os
import sqlite3
import threading

from . import paths, scan

# A run: running, done, stopped, undoing, undone or partly undone.
# A file: waiting, done, skipped, failed, not reached or undone.
_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, source TEXT NOT NULL, album TEXT NOT NULL,
    started TEXT NOT NULL, state TEXT NOT NULL, note TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT, run INTEGER NOT NULL REFERENCES runs (id), how TEXT NOT NULL,
    old TEXT NOT NULL, new TEXT NOT NULL, size INTEGER NOT NULL, mtime_ns INTEGER NOT NULL,
    new_mtime_ns INTEGER, hash TEXT, state TEXT NOT NULL DEFAULT 'waiting', note TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS files_by_run ON files (run, state);
CREATE INDEX IF NOT EXISTS files_by_old ON files (old);
CREATE TABLE IF NOT EXISTS folders (run INTEGER NOT NULL, path TEXT NOT NULL);
"""


def _one_at_a_time(method):
    """The window reads the history while a sort is writing to it."""

    @functools.wraps(method)
    def locked(self, *args, **more):
        with self._busy:
            return method(self, *args, **more)

    return locked


class Busy(Exception):
    """Another Scrapbook window is changing files right now."""


class History:
    """Only one of these can change files at a time, on the whole computer."""

    def __init__(self, folder=None):
        folder = folder or paths.data_dir()
        self._lock_file = open(os.path.join(folder, "scrapbook.lock"), "a+b")
        try:
            _lock(self._lock_file)
        except OSError:
            self._lock_file.close()
            raise Busy("Scrapbook is already working in another window.") from None
        self._busy = threading.RLock()
        self._db = sqlite3.connect(os.path.join(folder, "history.sqlite3"), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode = WAL")  # one write to the disk per file, not four
        self._db.execute("PRAGMA synchronous = FULL")  # on disk before anything is moved
        self._db.executescript(_SCHEMA)
        if "title" not in {row["name"] for row in self._db.execute("PRAGMA table_info(runs)")}:
            self._db.execute("ALTER TABLE runs ADD COLUMN title TEXT NOT NULL DEFAULT ''")
        self.recover()

    def close(self):
        self._db.close()
        self._lock_file.close()  # also lets go of the lock

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    # ----- writing --------------------------------------------------------------------------
    @_one_at_a_time
    def start(self, kind, source, album, files, title=""):
        """Write the whole list down first. `files` holds (how, old, new, size, mtime_ns, hash)."""
        with self._db:
            now = datetime.datetime.now().isoformat(timespec="seconds")
            run = self._db.execute(
                "INSERT INTO runs (kind, source, album, started, state, title) VALUES (?, ?, ?, ?, 'running', ?)",
                (kind, source, album, now, title),
            ).lastrowid
            self._db.executemany(
                "INSERT INTO files (run, how, old, new, size, mtime_ns, hash) VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(run, *file) for file in files],
            )
        return run

    @_one_at_a_time
    def mark(self, file_id, **changes):
        names = ", ".join(f"{name} = ?" for name in changes)
        with self._db:
            self._db.execute(f"UPDATE files SET {names} WHERE id = ?", (*changes.values(), file_id))

    @_one_at_a_time
    def set_state(self, run, state, note=""):
        with self._db:
            self._db.execute("UPDATE runs SET state = ?, note = ? WHERE id = ?", (state, note, run))

    @_one_at_a_time
    def finish(self, run, state="done", note=""):
        with self._db:
            self._db.execute("UPDATE files SET state = 'not reached' WHERE run = ? AND state = 'waiting'", (run,))
            self._db.execute("UPDATE runs SET state = ?, note = ? WHERE id = ?", (state, note, run))

    @_one_at_a_time
    def made_folder(self, run, path):
        with self._db:
            self._db.execute("INSERT INTO folders VALUES (?, ?)", (run, path))

    # ----- reading --------------------------------------------------------------------------
    @_one_at_a_time
    def runs(self):
        return [dict(row) for row in self._db.execute("SELECT * FROM runs ORDER BY id DESC")]

    @_one_at_a_time
    def run(self, run):
        row = self._db.execute("SELECT * FROM runs WHERE id = ?", (run,)).fetchone()
        if row is None:
            raise KeyError(run)
        return dict(row)

    @_one_at_a_time
    def files(self, run, *states):
        rows = self._db.execute("SELECT * FROM files WHERE run = ? ORDER BY id", (run,))
        return [dict(row) for row in rows if not states or row["state"] in states]

    @_one_at_a_time
    def folders(self, run):
        return [row["path"] for row in self._db.execute("SELECT path FROM folders WHERE run = ?", (run,))]

    @_one_at_a_time
    def counts(self, run):
        return dict(self._db.execute("SELECT state, COUNT(*) FROM files WHERE run = ? GROUP BY state", (run,)))

    @_one_at_a_time
    def newer(self, run):
        """The newest later change that touched this run's files. It has to be undone first."""
        row = self._db.execute(
            "SELECT later.run FROM files later WHERE later.run > ? AND later.state = 'done'"
            " AND later.how != 'copy' AND later.old IN"
            " (SELECT new FROM files WHERE run = ? AND state = 'done'"
            "  UNION SELECT old FROM files WHERE run = ? AND state = 'done') ORDER BY later.run DESC LIMIT 1",
            (run, run, run),
        ).fetchone()
        return row[0] if row else None

    # ----- after a crash --------------------------------------------------------------------
    def recover(self):
        for run in self.runs():
            if run["state"] == "running":
                for file in self.files(run["id"], "waiting"):
                    if file["how"] in ("remove", "recycle", "gone"):
                        reached = {} if os.path.lexists(file["old"]) else {"state": "done"}
                    elif file["how"] == "note":
                        reached = {}
                    else:
                        _discard(file["new"] + scan.PART)
                        reached = _how_far(file)
                    if reached:
                        self.mark(file["id"], **reached)
                self.finish(run["id"], "stopped", "Scrapbook closed before this was finished.")
            elif run["state"] == "undoing":
                for file in self.files(run["id"], "done"):
                    _discard(file["old"] + scan.PART)
                self.set_state(run["id"], "partly undone", "Scrapbook closed before Undo was finished.")


def _how_far(file):
    """Compare an unfinished file's two places to see what already happened to it."""
    old, new = file["old"], file["new"]
    try:
        there = os.stat(new)
        if there.st_size != file["size"]:
            return {}
        if not os.path.lexists(old):  # a copy is only given its real name after it was checked
            return {"state": "done", "new_mtime_ns": there.st_mtime_ns}
        if paths.only_capitals(old, new):  # only its capitals were changing: one file, not a copy
            return {}
        digest = scan.file_hash(new)
        if digest == scan.file_hash(old):  # both exist, so whatever the plan was, this is a copy
            return {"state": "done", "how": "copy", "hash": digest, "new_mtime_ns": there.st_mtime_ns}
    except OSError:
        pass
    return {}


def _discard(part):
    """Delete an unchecked, half-written copy. The .scrapbook-part ending is only ever ours."""
    try:
        os.unlink(part)
    except OSError:
        pass


if os.name == "nt":
    import msvcrt

    def _lock(file):
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
else:
    import fcntl

    def _lock(file):
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
