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
