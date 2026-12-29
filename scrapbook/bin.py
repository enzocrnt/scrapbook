"""Send files to the Recycle Bin, and refuse when Windows would delete them for good. Adapted from Reroll."""

import os
import sys

from send2trash import send2trash

_LONGEST_PATH = 259  # Windows can't recycle anything longer
_FIXED_DRIVE = 3


class CannotRecycle(Exception):
    """The reason, written to fit after "because"."""


def recycle(path):
    path = os.path.abspath(path)
    if sys.platform == "win32":
        _check_windows(path)
    send2trash(path)
    if os.path.lexists(path):
        raise CannotRecycle("the Recycle Bin didn't take it")


def problem(path):
    """Why this file can't go to the Recycle Bin, or None. Nothing is changed."""
    if sys.platform == "win32":
        try:
            _check_windows(os.path.abspath(path))
        except CannotRecycle as reason:
            return str(reason)
    return None


def find(path, size, mtime_ns):
    """Where a recycled file is waiting, or None. Several can share a name, so its details must match too."""
    best = None
    for spot, came_from in _recycled(os.path.abspath(path)):
        try:
            info = os.stat(spot)
        except OSError:
            continue
        same = came_from is None or os.path.normcase(came_from) == os.path.normcase(os.path.abspath(path))
        if same and info.st_size == size and abs(info.st_mtime_ns - mtime_ns) < 2_000_000_000:
            best = spot
    return best


def forget(spot):
    """After a file is taken back, remove the Recycle Bin's note about it."""
    folder, name = os.path.split(spot)
    if sys.platform == "win32" and name.startswith("$R"):
        note = os.path.join(folder, "$I" + name[2:])
    elif os.path.basename(folder) == "files":
        note = os.path.join(os.path.dirname(folder), "info", name + ".trashinfo")
    else:
        return
    try:
        os.unlink(note)
    except OSError:
        pass


def _recycled(path):
    """Yield (recycled file, where it came from or None). Only the person's own bin can be opened."""
    if sys.platform == "win32":
        # Windows keeps each file as $R......, beside a $I...... note holding its old location.
        for folder in _entries(os.path.splitdrive(path)[0] + "\\$Recycle.Bin"):
            for note in _entries(folder):
                if not os.path.basename(note).startswith("$I"):
                    continue
                try:
                    with open(note, "rb") as file:
                        data = file.read(70_000)
                except OSError:
                    continue
                start = 28 if data[:1] == b"\2" else 24  # version 2 also stores the name's length
                came_from = data[start:].decode("utf-16-le", "replace").split("\0")[0]
                yield os.path.join(folder, "$R" + os.path.basename(note)[2:]), came_from
        return
    trash = "~/.Trash" if sys.platform == "darwin" else "~/.local/share/Trash/files"
    stem, ext = os.path.splitext(os.path.basename(path))
    for spot in _entries(os.path.expanduser(trash)):
        if os.path.basename(spot).startswith(stem) and spot.endswith(ext):
            yield spot, None


def _entries(folder):
    try:
        with os.scandir(folder) as entries:
            return [entry.path for entry in entries]
    except OSError:
        return []


def _check_windows(path):
    if len(path) > _LONGEST_PATH:
        raise CannotRecycle("its location is too long for the Recycle Bin")
    drive = os.path.splitdrive(path)[0]
    limit, turned_off = _bin_settings(drive + "\\")
    if turned_off:
        raise CannotRecycle(f"{drive} has no Recycle Bin, or it's turned off")
    if limit is not None and os.path.getsize(path) > limit:
        raise CannotRecycle(f"it's larger than the Recycle Bin on {drive}")


def _bin_settings(drive):
    """Return (size limit in bytes or None, whether deleting skips the bin) for a drive."""
    import ctypes
    import winreg

    kernel = ctypes.windll.kernel32
    if kernel.GetDriveTypeW(drive) != _FIXED_DRIVE:
        return None, True  # USB sticks and network folders have no Recycle Bin
    volume = ctypes.create_unicode_buffer(60)
    kernel.GetVolumeNameForVolumeMountPointW(drive, volume, 60)
    name = volume.value.removeprefix("\\\\?\\Volume").rstrip("\\")
    path = rf"Software\Microsoft\Windows\CurrentVersion\Explorer\BitBucket\Volume\{name}"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            limit = winreg.QueryValueEx(key, "MaxCapacity")[0] * 1024 * 1024
            return limit, bool(winreg.QueryValueEx(key, "NukeOnDelete")[0])
    except OSError:
        return None, False  # Windows writes these settings the first time the drive's bin is used
