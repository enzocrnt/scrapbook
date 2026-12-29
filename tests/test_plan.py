import os
import unittest
from datetime import datetime, timedelta

from scrapbook import layout, plan

from .helpers import APRIL, TempCase, jpeg


class Layouts(unittest.TestCase):
    def test_ready_made_choices(self):
        at = datetime(2026, 9, 4)
        self.assertEqual(layout.PRESETS["month"].folders(at, "", "photos"), ["2026", "2026-09 September", "Photos"])
        self.assertEqual(layout.PRESETS["date"].folders(at, "", "shots"), ["2026", "2026-09 September", "2026-09-04", "Screenshots"])
        self.assertEqual(layout.PRESETS["enzo"].folders(at, "", "videos"), ["2026", "09-00-2026 (Sept. 2026)", "Vids"])
        self.assertEqual(layout.PRESETS["enzo"].folders(at, "", "shots")[-1], "Pics")

    def test_custom(self):
        mine = layout.Layout(levels=("camera", "date"), date="eu", apart=())
        self.assertEqual(mine.folders(APRIL, "A/B: C", "photos"), ["A-B- C", "04-04-2026"])
        self.assertEqual(mine.folders(APRIL, "", "photos"), ["Unknown camera", "04-04-2026"])

    def test_bad_names_are_refused(self):
        for name in ("", "a/b", "CON", "nul.txt", "ends.", " space", "what?", "Videos"):
            with self.assertRaises(layout.BadLayout, msg=name):
                layout.Layout(names={"photos": name, "videos": "Videos", "shots": "S", "saved": "C"})
        with self.assertRaises(layout.BadLayout):
            layout.Layout(levels=())


class Plans(TempCase):
    def places(self, made):
        return {i.file.rel.replace(os.sep, "/"): os.path.relpath(i.to, self.album).replace(os.sep, "/") for i in made.going}

    def test_everything_gets_its_folder(self):
        self.photo("DSC1.JPG")
        self.photo("a/Screenshot_20260404-101010.png", None, 1)
        self.photo("a/IMG-20260504-WA0001.jpg", None, 2)
        self.write("a/VID_20260404_101010.mp4", b"video")
        self.assertEqual(self.places(self.plan()), {
            "DSC1.JPG": "2026/2026-04 April/Photos/DSC1.JPG",
            "a/Screenshot_20260404-101010.png": "2026/2026-04 April/Screenshots/Screenshot_20260404-101010.png",
            "a/IMG-20260504-WA0001.jpg": "2026/2026-05 May/Saved/IMG-20260504-WA0001.jpg",
            "a/VID_20260404_101010.mp4": "2026/2026-04 April/Videos/VID_20260404_101010.mp4",
        })  # fmt: skip

    def test_a_folder_with_added_words_is_reused(self):
        os.makedirs(os.path.join(self.album, "2026", "2026-04 April Siargao"))
        self.photo("DSC1.JPG")
        self.assertEqual(self.places(self.plan())["DSC1.JPG"], "2026/2026-04 April Siargao/Photos/DSC1.JPG")
        month = os.path.join(self.album, "2026", "2026-04 April")
        os.makedirs(os.path.join(month, "2026-04-04 to 04-06 Beach week"))
        self.assertEqual(self.places(self.plan(layout.PRESETS["date"]))["DSC1.JPG"],
                         "2026/2026-04 April/2026-04-04/Photos/DSC1.JPG")  # fmt: skip
        os.makedirs(os.path.join(month, "2026-04-04 Island hopping"))
        self.assertEqual(self.places(self.plan(layout.PRESETS["date"]))["DSC1.JPG"],
                         "2026/2026-04 April/2026-04-04 Island hopping/Photos/DSC1.JPG")  # fmt: skip

    def test_files_that_belong_together_stay_together(self):
        self.photo("IMG_1.JPG")
        self.write("IMG_1.ARW", b"raw", datetime(2020, 1, 1))
        self.write("IMG_1.ARW.xmp", b"edits")
        self.photo("IMG_2.JPG", color=2)
        self.write("IMG_2.MOV", b"clip of 2 2026-04-04", APRIL)
        self.write("lonely.xmp", b"nothing to belong to")
        made = self.plan()
        folder = "2026/2026-04 April/Photos/"
        self.assertEqual({v for k, v in self.places(made).items() if k.startswith("IMG_1")},
                         {folder + n for n in ("IMG_1.JPG", "IMG_1.ARW", "IMG_1.ARW.xmp")})  # fmt: skip
        self.assertEqual(self.places(made)["IMG_2.MOV"], folder + "IMG_2.MOV")
        self.assertEqual([name for name, _ in made.left], ["lonely.xmp"])

    def test_same_name_different_time_is_not_a_pair(self):
        self.photo("IMG_1.JPG")
        self.write("IMG_1.MOV", b"another day", APRIL + timedelta(days=60))
        self.assertIn("2026-06 June/Videos", self.places(self.plan())["IMG_1.MOV"])

    def test_same_name_gets_a_number_and_companions_follow(self):
        self.photo("a/IMG_1.JPG", color=1)
        self.write("a/IMG_1.xmp", b"edits")
        self.photo("b/IMG_1.jpg", color=2)
        self.photo("IMG_1.JPG", color=3, root=os.path.join(self.album, "2026", "2026-04 April", "Photos"))
        names = sorted(os.path.basename(p) for p in self.places(self.plan()).values())
        self.assertEqual(names, ["IMG_1_2.JPG", "IMG_1_2.xmp", "IMG_1_3.jpg"])

    def test_only_a_modified_date_is_listed(self):
        self.write("DSC1.JPG", jpeg(), APRIL)
        self.assertEqual([i.file.rel for i in self.plan().guesses], ["DSC1.JPG"])

    def test_unticked_folders_and_an_album_inside_from(self):
        self.photo("keep/a.jpg", color=1)
        self.photo("no/b.jpg", color=2)
        self.album = os.path.join(self.pile, "Sorted")
        self.photo("2026/2026-04 April/Photos/c.jpg", color=3, root=self.album)
        self.assertEqual(list(self.places(self.plan(skip=["no"]))), ["keep/a.jpg"])

    def test_a_file_already_in_place_is_left(self):
        self.album = self.root + os.sep + "album"
        self.pile = os.path.join(self.album, "2026")
        self.photo("2026-04 April/Photos/a.jpg")
        made = self.plan(mode="move")
        self.assertEqual((made.going, made.left[0][1]), ([], "it's already in the right place"))

    def test_the_second_look_reads_nothing_again(self):
        self.photo("a.jpg")
        self.plan()
        from unittest import mock
        with mock.patch("scrapbook.dates.when_taken", side_effect=AssertionError("read again")):
            self.assertEqual(len(self.plan().going), 1)
        self.photo("a.jpg", datetime(2025, 1, 1), color=5)
        self.assertIn("2025", self.places(self.plan())["a.jpg"])

    def test_refused_when_nothing_chosen(self):
        for source, album in (("", self.album), (self.pile, ""), ("pile", self.album)):
            with self.assertRaises(plan.Refused):
                plan.make(source, album, index=self.index)
