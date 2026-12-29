"""Where Scrapbook keeps its own records. Never inside someone's photos."""

import os
import sys

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def data_dir():
    """The person's app folder. SCRAPBOOK_HOME changes it, which the tests rely on."""
    chosen = os.environ.get("SCRAPBOOK_HOME")
    if chosen:
        folder = os.path.abspath(chosen)
    elif sys.platform == "win32":
        folder = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local"), "Scrapbook")
    elif sys.platform == "darwin":
        folder = os.path.expanduser("~/Library/Application Support/Scrapbook")
    else:
        folder = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "Scrapbook")
    os.makedirs(folder, exist_ok=True)
    return folder


def key(path):
    """One spelling per path, so the same folder is always recognized."""
    return os.path.normcase(os.path.realpath(path))


def is_inside(path, folder):
    """True when `path` is `folder` or somewhere in it."""
    path, folder = key(path), key(folder)
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)
