"""Generated files in temporary folders. Tests never see real photos, settings or the real Recycle Bin."""

import io
import os
import shutil
import tempfile
import unittest
from datetime import datetime
from unittest import mock

from PIL import Image

from scrapbook import layout, plan, scan, transfer
from scrapbook.history import History

APRIL = datetime(2026, 4, 4, 9, 30)


def jpeg(taken=None, camera="ZV-E10", color=0):
    picture = Image.new("RGB", (32, 24), (color % 256, color // 256 % 256, 90))
    tags = Image.Exif()
    if camera:
        tags[0x0110] = camera
    if taken:
        tags.get_ifd(0x8769)[0x9003] = f"{taken:%Y:%m:%d %H:%M:%S}"
    out = io.BytesIO()
    picture.save(out, "JPEG", exif=tags)
    return out.getvalue() + b"%d" % color  # close colors can make identical pictures


class TempCase(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="scrapbook-test-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.pile, self.album, self.trash = (os.path.join(self.root, n) for n in ("pile", "album", "trash"))
        os.mkdir(self.pile)
        os.mkdir(self.trash)
        self.patch(mock.patch.dict(os.environ, {"SCRAPBOOK_HOME": os.path.join(self.root, "home")}))
        self.patch(mock.patch("scrapbook.bin.send2trash", self.fake_bin))
        self.patch(mock.patch("scrapbook.bin._check_windows", lambda path: None))
        self._index = self._history = None
        self.addCleanup(self.close)

    def patch(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def close(self):
        for thing in (self._index, self._history):
            if thing:
                thing.close()
        self._index = self._history = None

    @property
    def index(self):
        self._index = self._index or scan.Index()
        return self._index

    @property
    def history(self):
        self._history = self._history or History()
        return self._history

    def fake_bin(self, path):
        shutil.move(path, os.path.join(self.trash, f"{len(os.listdir(self.trash))} {os.path.basename(path)}"))

    def write(self, rel, data=b"data", modified=None, root=None):
        path = os.path.join(root or self.pile, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as file:
            file.write(data)
        if modified:
            os.utime(path, (modified.timestamp(), modified.timestamp()))
        return path

    def photo(self, rel, taken=APRIL, color=0, **more):
        return self.write(rel, jpeg(taken, color=color), **more)

    def tree(self, folder):
        """{relative path: contents}"""
        out = {}  # empty when the folder doesn't exist
        for where, _, names in os.walk(folder):
            for name in names:
                path = os.path.join(where, name)
                with open(path, "rb") as file:
                    out[os.path.relpath(path, folder).replace(os.sep, "/")] = file.read()
        return out

    def plan(self, choices=None, mode="copy", **more):
        return plan.make(self.pile, self.album, choices or layout.Layout(), mode, self.index, **more)

    def sort(self, mode="copy", choices=None, **more):
        return transfer.sort(self.plan(choices, mode), self.history, **more)

    def notes(self, run):
        return {os.path.basename(f["old"]): (f["state"], f["note"]) for f in self.history.files(run)}
