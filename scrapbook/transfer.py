"""Copy, move, undo, and clear out the old folder. The only part that changes files.

Three habits keep photos safe here:
- A copy is written under a temporary name, read back and compared, and only then gets its real name.
- A file is never written over. If a name is taken, the file is skipped and reported.
- Every change is in the history before it happens.
"""

import errno
import hashlib
import os
import shutil

from . import bin as recycle_bin
from . import paths, scan
from . import plan as planning
from .scan import PART, Stopped, file_hash

_FULL = {errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC)}
_FULL_WINDOWS = {39, 112}
_OTHER_DRIVE_WINDOWS = 17


class Skip(Exception):
    """This one file is left as it is, and why."""


class CannotGoOn(Exception):
    """Nothing more can be done in this run: a drive is full or gone."""


# ----- single files --------------------------------------------------------------------------
def place(old, new):
    """Rename without ever replacing a file. Plain renaming would replace one on macOS and Linux."""
    if os.name == "nt" or paths.only_capitals(old, new):
        os.rename(old, new)
        return
    try:
        os.link(old, new)  # fails if the name is taken
    except OSError as error:
        if error.errno not in (errno.EPERM, errno.ENOTSUP, errno.EMLINK, errno.ENOSYS):
            raise
        os.close(os.open(new, os.O_CREAT | os.O_EXCL))  # this drive has no links: claim the name first
        os.replace(old, new)
        return
    os.unlink(old)


def _discard(path):
    try:
        os.unlink(path)
    except OSError:
        pass


def copy_checked(old, new, stop=None, on_bytes=None):
    """Copy a file, prove the copy is identical, then give it its real name. Returns its fingerprint."""
    if os.path.lexists(new):
        raise Skip("a file with that name is already there")
    part, digest, before = new + PART, None, os.stat(old)
    try:
        reading = hashlib.blake2b(digest_size=16)
        with open(old, "rb") as source, open(part, "wb") as target:
            while block := source.read(scan.CHUNK):
                if stop and stop():
                    raise Stopped()
                reading.update(block)
                target.write(block)
                if on_bytes:
                    on_bytes(len(block))
            target.flush()
            os.fsync(target.fileno())
        digest = reading.hexdigest()
        if file_hash(part, stop=stop) != digest:
            raise OSError("The copy didn't match, so it was thrown away.")
        after = os.stat(old)
        if (after.st_size, after.st_mtime_ns) != (before.st_size, before.st_mtime_ns):
            raise Skip("it changed while it was being copied")
        os.utime(part, ns=(before.st_atime_ns, before.st_mtime_ns))
        place(part, new)
    except BaseException:
        _discard(part)
        raise
    return digest


def _why(error):
    if isinstance(error, PermissionError):
        return "it's open in another program, or you don't have permission"
    if isinstance(error, FileNotFoundError):
        return "it's no longer there"
    if isinstance(error, FileExistsError):
        return "a file with that name is already there"
    return error.strerror or str(error)


def _check_drives(error, *folders):
    """Stop the whole run when the problem isn't about one file."""
    if error.errno in _FULL or getattr(error, "winerror", None) in _FULL_WINDOWS:
        raise CannotGoOn("The drive is full. Free up some space, then sort again to carry on.") from None
    for folder in folders:
        if not os.path.isdir(folder):
            raise CannotGoOn(f"{folder} can't be reached. Check that its drive is plugged in.") from None


# ----- sorting -------------------------------------------------------------------------------
def sort(plan, history, on_progress=None, stop=None):
    """Do exactly what the plan says. Returns the run's number in the history."""
    planning.check_folders(plan.source, plan.album)
    if not plan.going:
        raise planning.Refused("There is nothing new to sort.")
    if plan.needs > shutil.disk_usage(planning.nearest(plan.album)).free:
        raise planning.Refused("There isn't enough free space on the album's drive.")
    run = history.start(
        plan.mode, plan.source, plan.album,
        [(plan.mode, i.file.path, i.to, i.file.size, i.file.mtime_ns, None) for i in plan.going],
    )  # fmt: skip

    def one(file):
        now = os.stat(file["old"])
        if (now.st_size, now.st_mtime_ns) != (file["size"], file["mtime_ns"]):
            raise Skip("it changed after the preview")
        if os.path.lexists(file["new"]):
            raise Skip("a file with that name is already there")
        _make_folder(os.path.dirname(file["new"]), history, run)
        return _move(file, stop) if file["how"] == "move" else {"hash": copy_checked(file["old"], file["new"], stop)}

    return _each(history, run, history.files(run), one, (plan.source, plan.album), on_progress, stop)


def _move(file, stop):
    old, new = file["old"], file["new"]
    try:
        place(old, new)
        return {}
    except OSError as error:
        if error.errno != errno.EXDEV and getattr(error, "winerror", None) != _OTHER_DRIVE_WINDOWS:
            raise
    digest = copy_checked(old, new, stop)  # another drive: copy, check, and only then remove the first one
    try:
        os.unlink(old)
    except OSError:
        return {"how": "copy", "hash": digest, "note": "copied, but the first file couldn't be removed"}
    return {"hash": digest}


def _each(history, run, files, one, folders, on_progress, stop):
    """Handle files one by one. One bad file is written down and the rest carry on."""
    state, note = "done", ""
    try:
        for n, file in enumerate(files, 1):
            if stop and stop():
                raise Stopped()
            try:
                changes = {"state": "done", **one(file)}
                if file["how"] in ("copy", "move"):
                    changes["new_mtime_ns"] = _modified(file)
            except Skip as reason:
                changes = {"state": "skipped", "note": str(reason)}
            except recycle_bin.CannotRecycle as reason:
                changes = {"state": "skipped", "note": str(reason)}
            except OSError as error:
                _check_drives(error, *folders)
                changes = {"state": "failed", "note": _why(error)}
            history.mark(file["id"], **changes)
            if on_progress:
                on_progress(n, len(files))
    except Stopped:
        state, note = "stopped", "You stopped it."
    except CannotGoOn as reason:
        state, note = "stopped", str(reason)
    history.finish(run, state, note)
    return run


def _modified(file):
    try:
        return os.stat(file["new"]).st_mtime_ns  # some drives round the time, so note what they kept
    except OSError:
        return file["mtime_ns"]


def _make_folder(folder, history, run):
    """Create a folder, and remember it so Undo can take it away again."""
    missing = []
    while not os.path.isdir(folder):
        missing.append(folder)
        if os.path.dirname(folder) == folder:
            break
        folder = os.path.dirname(folder)
    for path in reversed(missing):
        history.made_folder(run, path)
        os.mkdir(path)


# ----- after a copy: clear out the old folder ------------------------------------------------
def remove_old(run, history, on_progress=None, stop=None):
    """Send the first files of a copy to the Recycle Bin, each one only if its copy is still identical."""
    copied = history.run(run)
    files = [f for f in history.files(run, "done") if f["how"] == "copy" and os.path.lexists(f["old"])]
    if not files:
        raise planning.Refused("There is nothing left to remove from the old folder.")
    removal = history.start(
        "remove", copied["source"], copied["album"],
        [("remove", f["old"], f["new"], f["size"], f["mtime_ns"], f["hash"]) for f in files],
    )  # fmt: skip

    def one(file):
        if not os.path.isfile(file["new"]):
            raise Skip("its copy is gone, so this one was kept")
        if os.path.samefile(file["old"], file["new"]):
            raise Skip("it's the only one, so it was kept")
        if not file_hash(file["old"], stop=stop) == file_hash(file["new"], stop=stop) == file["hash"]:
            raise Skip("it isn't the same as its copy anymore, so both were kept")
        recycle_bin.recycle(file["old"])
        return {}

    folders = (copied["source"], copied["album"])
    return _each(history, removal, history.files(removal), one, folders, on_progress, stop)


# ----- changes inside the album ---------------------------------------------------------------
def rearrange(kind, title, album, moves, history, on_progress=None, stop=None):
    """Rename and move files inside the album, for a day's name, a trip or a corrected date.

    `moves` holds (old, new, size, mtime_ns). When both places are the same, only the date changed.
    """
    run = history.start(
        kind, album, album,
        [("note" if old == new else "move", old, new, size, mtime_ns, None) for old, new, size, mtime_ns in moves], title,
    )  # fmt: skip

    def one(file):
        now = os.stat(file["old"])
        if (now.st_size, now.st_mtime_ns) != (file["size"], file["mtime_ns"]):
            raise Skip("it changed after the preview")
        if file["how"] == "note":
            return {}
        if os.path.lexists(file["new"]) and not _same_file(file["old"], file["new"]):
            raise Skip("a file with that name is already there")
        _match_case(os.path.dirname(file["old"]), os.path.dirname(file["new"]))
        _make_folder(os.path.dirname(file["new"]), history, run)
        place(file["old"], file["new"])
        return {}

    files = history.files(run)
    _each(history, run, files, one, (album,), on_progress, stop)
    sweep({os.path.dirname(f["old"]) for f in files}, album)
    return run


def _match_case(old, new):
    """Renaming "beach" to "Beach": Windows and macOS see one folder, so the folder itself is renamed."""
    old, new = old.split(os.sep), new.split(os.sep)
    for n, (was, now) in enumerate(zip(old, new), 1):
        if was != now:
            here, there = os.sep.join([*new[: n - 1], was]), os.sep.join(new[:n])
            if not paths.only_capitals(here, there):
                return
            os.rename(here, there)
            old[n - 1] = now


def _same_file(one, other):
    try:
        return os.path.samefile(one, other)
    except OSError:
        return False


def sweep(folders, album):
    """Take away folders that are now empty. A folder with anything in it always stays."""
    for folder in folders:
        while paths.is_inside(folder, album) and paths.key(folder) != paths.key(album):
            try:
                os.rmdir(folder)
            except FileNotFoundError:
                pass
            except OSError:
                break
            folder = os.path.dirname(folder)


def copy_out(album, folder, files, title, history, on_progress=None, stop=None):
    """Copy chosen files into a normal folder. `files` holds (old, new, size, mtime_ns)."""
    run = history.start("copyto", album, folder, [("copy", *file, None) for file in files], title)

    def one(file):
        _make_folder(os.path.dirname(file["new"]), history, run)
        return {"hash": copy_checked(file["old"], file["new"], stop)}

    return _each(history, run, history.files(run), one, (album, planning.nearest(folder)), on_progress, stop)


def discard(kind, title, album, files, history, forever=False, on_progress=None, stop=None):
    """Send files to the Recycle Bin. `files` holds (path, identical file that stays or "", size, mtime_ns).

    `forever` is for drives with no Recycle Bin, and only after the person was told so.
    """
    how = "gone" if forever else "recycle"
    run = history.start(kind, album, album, [(how, old, stays, size, at, None) for old, stays, size, at in files], title)

    def one(file):
        now = os.stat(file["old"])
        if (now.st_size, now.st_mtime_ns) != (file["size"], file["mtime_ns"]):
            raise Skip("it changed since you chose it")
        if stays := file["new"]:
            if not os.path.isfile(stays) or os.path.samefile(file["old"], stays):
                raise Skip("it's the only copy now, so it was kept")
            if file_hash(file["old"], stop=stop) != file_hash(stays, stop=stop):
                raise Skip("it isn't the same as the other one anymore, so both were kept")
        if forever:
            os.unlink(file["old"])
        else:
            recycle_bin.recycle(file["old"])
        return {}

    files = history.files(run)
    _each(history, run, files, one, (album,), on_progress, stop)
    sweep({os.path.dirname(f["old"]) for f in files}, album)
    return run


# ----- undo ----------------------------------------------------------------------------------
def undo(run, history, on_progress=None, stop=None):
    """Put things back. Returns [(file, why it was left)] for anything that couldn't be."""
    details = history.run(run)
    if details["state"] == "undone":
        raise planning.Refused("This was already undone.")
    files = history.files(run, "done")
    if not files:
        raise planning.Refused("There is nothing to undo here.")
    history.set_state(run, "undoing")
    back = {
        "copy": _undo_copy, "move": _undo_move, "remove": _undo_remove,
        "recycle": _undo_recycle, "gone": _undo_gone, "note": lambda file, stop: None,
    }  # fmt: skip
    left, note = [], ""
    try:
        for n, file in enumerate(reversed(files), 1):
            if stop and stop():
                raise Stopped()
            try:
                back[file["how"]](file, stop)
                history.mark(file["id"], state="undone", note="")
            except (Skip, recycle_bin.CannotRecycle) as reason:
                left.append((file["new"] or file["old"], str(reason)))
            except OSError as error:
                _check_drives(error, details["album"])
                left.append((file["new"] or file["old"], _why(error)))
            if on_progress:
                on_progress(n, len(files))
    except Stopped:
        note = "You stopped it."
    except CannotGoOn as reason:
        note = str(reason)
    for folder in sorted(history.folders(run), key=len, reverse=True):
        try:
            os.rmdir(folder)  # only works on an empty folder
        except OSError:
            pass
    if details["kind"] in ("name", "date"):
        sweep({os.path.dirname(f["new"]) for f in files}, details["album"])
    history.set_state(run, "partly undone" if history.files(run, "done") else "undone", note)
    return left


def _undo_copy(file, stop):
    if not os.path.lexists(file["new"]):
        if os.path.lexists(file["old"]):
            return  # the copy is already gone
        raise Skip("both files are gone")
    if not os.path.isfile(file["old"]):
        raise Skip("the first file is gone, so the copy was kept")
    if file_hash(file["new"], stop=stop) != file["hash"]:
        raise Skip("it was changed since, so it was kept")
    if file_hash(file["old"], stop=stop) != file["hash"]:
        raise Skip("the first file is different now, so the copy was kept")
    if os.path.samefile(file["old"], file["new"]):
        raise Skip("it's the only one, so it was kept")
    recycle_bin.recycle(file["new"])


def _undo_move(file, stop):
    old, new = file["old"], file["new"]
    if not os.path.lexists(new):
        if os.path.isfile(old) and os.path.getsize(old) == file["size"]:
            return  # it's already back
        raise Skip("it isn't there anymore")
    now = os.stat(new)
    if (now.st_size, now.st_mtime_ns) != (file["size"], file["new_mtime_ns"]):
        raise Skip("it was changed since, so it stayed")
    if paths.only_capitals(old, new):  # only the capitals changed, so there is one file, never a second copy to remove
        _match_case(os.path.dirname(new), os.path.dirname(old))
        if os.path.basename(old) != os.path.basename(new):
            place(os.path.join(os.path.dirname(old), os.path.basename(new)), old)
        return
    if os.path.lexists(old):
        # An earlier Undo to another drive may have been cut off after the copy, before this one was removed.
        if os.path.isfile(old) and file_hash(old) == file_hash(new):
            os.unlink(new)
            return
        raise Skip("another file has its old name now, so it stayed")
    os.makedirs(os.path.dirname(old), exist_ok=True)
    try:
        place(new, old)
    except OSError as error:
        if error.errno != errno.EXDEV and getattr(error, "winerror", None) != _OTHER_DRIVE_WINDOWS:
            raise
        copy_checked(new, old, stop)
        os.unlink(new)


def _undo_remove(file, stop):
    old, new = file["old"], file["new"]
    if os.path.lexists(old):
        if os.path.isfile(old) and file_hash(old, stop=stop) == file["hash"]:
            return  # restored from the Recycle Bin by hand
        raise Skip("another file has its old name now")
    if not os.path.isfile(new) or file_hash(new, stop=stop) != file["hash"]:
        raise Skip("its copy is gone or was changed. Look in the Recycle Bin")
    os.makedirs(os.path.dirname(old), exist_ok=True)
    copy_checked(new, old, stop)


def _undo_recycle(file, stop):
    old = file["old"]
    if os.path.lexists(old):
        if os.path.isfile(old) and os.path.getsize(old) == file["size"]:
            return  # restored from the Recycle Bin by hand
        raise Skip("another file has its old name now")
    recycled = recycle_bin.find(old, file["size"], file["mtime_ns"])
    if not recycled:
        if file["new"] and os.path.isfile(file["new"]) and os.path.getsize(file["new"]) == file["size"]:
            os.makedirs(os.path.dirname(old), exist_ok=True)
            copy_checked(file["new"], old, stop)  # an extra copy: its twin has the same contents
            return
        raise Skip("it isn't in the Recycle Bin anymore")
    os.makedirs(os.path.dirname(old), exist_ok=True)
    try:
        place(recycled, old)
    except OSError as error:
        if error.errno != errno.EXDEV and getattr(error, "winerror", None) != _OTHER_DRIVE_WINDOWS:
            raise
        copy_checked(recycled, old, stop)
        os.unlink(recycled)
    recycle_bin.forget(recycled)


def _undo_gone(file, stop):
    if not os.path.lexists(file["old"]):
        raise Skip("this drive has no Recycle Bin, so it was deleted for good")
