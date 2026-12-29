"""The person's choices, kept in a small file. Move is never remembered: every sort starts on Copy."""

import json
import os

from . import layout, paths

START = {
    "album": "",
    "source": "",
    "album_layout": None,  # how the open album's folders are named, when Scrapbook sorted into it
    "layout": None,  # the last sort's choices
    "view": "six",
    "ask": True,  # before deleting a photo
    "sound": True,
    "motion": None,  # None follows the computer's own reduced motion setting
}
KINDS = {"album": str, "source": str, "view": str, "ask": bool, "sound": bool, "motion": bool}


def read_layout(data):
    """Turn the page's choices into a Layout, or explain what's wrong with them."""
    try:
        return layout.Layout(
            tuple(data["levels"]), data["month"], data["date"], frozenset(data["apart"]),
            {shelf: str(data["names"][shelf]).strip() for shelf in layout.SHELVES},
        )  # fmt: skip
    except (KeyError, TypeError) as error:
        raise layout.BadLayout("Those folder choices can't be read.") from error


def write_layout(choices):
    return {
        "levels": list(choices.levels), "month": choices.month, "date": choices.date,
        "apart": sorted(choices.apart), "names": dict(choices.names),
    }  # fmt: skip


class Settings:
    def __init__(self):
        self._path = os.path.join(paths.data_dir(), "settings.json")
        self.data = dict(START)
        try:
            with open(self._path, encoding="utf-8") as file:
                saved = json.load(file)
            self.data.update({k: v for k, v in saved.items() if k in START})
        except (OSError, ValueError, AttributeError):
            pass  # the first time, or a damaged file: start with the defaults

    def __getitem__(self, name):
        return self.data[name]

    def layout(self, name):
        try:
            return read_layout(self.data[name]) if self.data[name] else None
        except layout.BadLayout:
            return None

    def set(self, **changes):
        self.data.update(changes)
        part = self._path + ".new"
        with open(part, "w", encoding="utf-8") as file:
            json.dump(self.data, file, indent=2)
        os.replace(part, self._path)  # a crash can't leave half a file
