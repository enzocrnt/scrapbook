import os
import unittest
from datetime import datetime

from scrapbook import dates, media

from .helpers import APRIL, TempCase, jpeg


def atom(name, data):
    return (len(data) + 8).to_bytes(4, "big") + name + data


class Names(unittest.TestCase):
    def test_dates_in_names(self):
        for name, expected in {
            "IMG_20260404_093000.jpg": APRIL,
            "PXL_20260404093000123.jpg": APRIL,
            "Screenshot_2026-04-04-09-30-00-55.png": APRIL,
            "Screenshot 2026-04-04 at 09.30.00.png": APRIL,
            "WhatsApp Image 2026-04-04 at 09.30.00.jpeg": APRIL,
            "IMG-20260404-WA0012.jpg": datetime(2026, 4, 4, 12),
        }.items():
            self.assertEqual(dates.from_name(name)[0], expected, name)

    def test_numbers_that_are_not_dates(self):
        for name in ("IMG_20260230_093000.jpg", "DSC01234.JPG", "99991231.jpg", "IMG_19700101_000000.jpg", "120260404.jpg"):
            self.assertIsNone(dates.from_name(name)[0], name)

    def test_facebook_names_hold_the_time(self):
        moment, exact = dates.from_name(f"FB_IMG_{int(APRIL.timestamp() * 1000)}.jpg")
        self.assertEqual((moment, exact), (APRIL, True))

    def test_kinds(self):
        self.assertEqual([media.kind_of(n) for n in ("a.HEIC", "a.ARW", "a.MOV", "a.xmp", "a.txt", "a")],
                         ["photo", "photo", "video", "companion", "", ""])  # fmt: skip
        self.assertEqual(
            [media.shelf_of(n, "photo") for n in ("Screenshot_1.png", "received_12.jpeg", "IMG-20260404-WA1.jpg", "a.jpg")],
            ["shots", "saved", "saved", "photos"],
        )

    def test_numbering_keeps_companions_together(self):
        self.assertEqual(
            [media.numbered(n, 2) for n in ("IMG_1.JPG", "IMG_1.CR3.xmp", "C0001M01.XML", "archive.old.jpg")],
            ["IMG_1_2.JPG", "IMG_1_2.CR3.xmp", "C0001_2M01.XML", "archive.old_2.jpg"],
        )


class Files(TempCase):
    def taken(self, name, data, modified=datetime(2020, 1, 1)):
        path = self.write(name, data, modified)
        return dates.when_taken(path, os.path.getmtime(path))

    def test_order_of_trust(self):
        other = datetime(2025, 1, 2, 3, 4, 5)
        self.assertEqual(self.taken("IMG_20260404_093000.jpg", jpeg(other)), (APRIL, "phone", "ZV-E10"))
        self.assertEqual(self.taken("trip 2026-04-04.jpg", jpeg(other)), (other, "recorded", "ZV-E10"))
        self.assertEqual(self.taken("trip 2026-04-04.jpg", jpeg()), (datetime(2026, 4, 4, 12), "name", "ZV-E10"))
        self.assertEqual(self.taken("DSC1.jpg", jpeg()), (datetime(2020, 1, 1), "modified", "ZV-E10"))

    def test_same_day_uses_the_exact_time(self):
        self.assertEqual(self.taken("IMG-20260404-WA0001.jpg", jpeg(APRIL)).at, APRIL)

    def test_broken_files_and_impossible_years(self):
        self.assertEqual(self.taken("DSC1.jpg", b"not a picture").source, "modified")
        self.assertEqual(self.taken("DSC2.jpg", jpeg(datetime(1970, 1, 1))).source, "modified")
        self.assertEqual(self.taken("DSC3.mp4", b"\0" * 20).source, "modified")
        self.assertEqual(self.taken("DSC4.mp4", atom(b"moov", b"mvhd")).source, "modified")

    def test_videos(self):
        seconds = int(APRIL.timestamp()) + 2082844800
        head = atom(b"mvhd", bytes(4) + seconds.to_bytes(4, "big") * 2 + bytes(8))
        plain = atom(b"ftyp", b"isom") + atom(b"mdat", bytes(9000)) + atom(b"moov", head)
        self.assertEqual(self.taken("a.mp4", plain)[:2], (APRIL, "recorded"))
        iphone = atom(b"moov", head + b"iPhone 15 Pro\x00" + b"2026-04-04T21:00:00+0800")
        self.assertEqual(self.taken("b.mov", iphone), (datetime(2026, 4, 4, 21), "recorded", "iPhone 15 Pro"))
        sony = bytes(9000) + b'<CreationDate value="2026-04-04T09:30:00+08:00"/><Device modelName="ZV-E10"/>'
        self.assertEqual(self.taken("c.mp4", sony), (APRIL, "recorded", "ZV-E10"))
