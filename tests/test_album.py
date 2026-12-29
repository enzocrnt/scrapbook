"""Names, trips and fixed dates: the preview is what happens, nothing gets lost, and Undo brings it back."""

import datetime
import os
import unittest

from scrapbook import album as albums
from scrapbook import app as apps
from scrapbook import plan as planning

from .helpers import APRIL, TempCase

D = datetime.date


class AppCase(TempCase):
    """A real App on a temporary album."""

    def setUp(self):
        super().setUp()
        os.mkdir(self.album)
        self.bins = {}
        self.patch(unittest.mock.patch("scrapbook.bin._recycled", lambda path: list(self.bins.items())))
        self.app = apps.App()
        self.addCleanup(self.app.close)

    def fake_bin(self, path):
        spot = os.path.join(self.trash, f"{len(os.listdir(self.trash))} {os.path.basename(path)}")
        os.rename(path, spot)
        self.bins[spot] = path

    def put(self, rel, taken=APRIL, color=0):
        return self.photo(rel, taken, color, root=self.album)

    def open(self):
        self.finish(self.app.run("open", lambda job: self.app.open_album(job, self.album)))
        return self.app.album

    def finish(self, job):
        """Wait for a job, and return its result."""
        running = self.app.job
        if job.get("id") == running.id:
            running.finished.wait(30)
            job = running.snapshot()
        self.assertEqual(job["state"], "done", job["error"])
        return job["result"]

    def fails(self, job, words):
        self.app.job.finished.wait(30)
        job = self.app.job.snapshot()
        self.assertEqual(job["state"], "failed")
        self.assertIn(words, job["error"])

    def change(self, **body):
        seen = self.app.preview(body)
        return seen, self.finish(self.app.change({**body, "seal": seen["seal"]}))

    def names(self):
        return sorted(self.tree(self.album))

    def ids(self, *names):
        return [p.id for p in self.app.album.photos if os.path.basename(p.main.rel) in names]


class ReadingFolders(unittest.TestCase):
    def test_every_style_is_understood(self):
        for path, month, day, name in [
            ("2026/2026-04 April", 4, None, ""), ("2026/04-00-2026 (Apr. 2026)", 4, None, ""), ("2026-04", 4, None, ""),
            ("2026/2026-04 April/2026-04-04 Beach day", 4, D(2026, 4, 4), "Beach day"), ("2026/2026-04 April/2026-04-04", 4, D(2026, 4, 4), ""),
            ("Trips/old stuff", 0, None, ""),
        ]:  # fmt: skip
            with self.subTest(path):
                w = albums.read_folders([*path.split("/"), "Photos"])
                self.assertEqual((w.month, w.day, w.day_name), (month, day, name))

    def test_trip_folders(self):
        w = albums.read_folders(["2026", "2026-04 April", "2026-04-03 to 04-06 Beach week", "2026-04-04 Swim", "Photos"])
        self.assertEqual((w.trip.a, w.trip.b, w.trip.name), (D(2026, 4, 3), D(2026, 4, 6), "Beach week"))
        self.assertEqual((w.day, w.day_name, w.tail), (D(2026, 4, 4), "Swim", ("Photos",)))
        w = albums.read_folders(["2026", "2026-12 December", "2026-12-30 to 2027-01-02 New year"])
        self.assertEqual((w.trip.a, w.trip.b), (D(2026, 12, 30), D(2027, 1, 2)))


class Naming(AppCase):
    M = "2026/2026-04 April"

    def setUp(self):
        super().setUp()
        self.put(f"{self.M}/Photos/a.jpg", color=1)
        self.put(f"{self.M}/Photos/b.jpg", color=2)
        self.put(f"{self.M}/Photos/c.jpg", datetime.datetime(2026, 4, 5, 9), color=3)
        self.before = self.tree(self.album)
        self.open()

    def test_a_name_makes_a_folder_and_undo_brings_it_back(self):
        seen, done = self.change(what="day", day="2026-04-04", name="Beach day")
        self.assertEqual(seen["folders"], [("2026" + os.sep + "2026-04 April", os.path.join("2026", "2026-04 April", "2026-04-04 Beach day"), 2)])
        self.assertEqual(self.names(), [f"{self.M}/2026-04-04 Beach day/Photos/{n}.jpg" for n in "ab"] + [f"{self.M}/Photos/c.jpg"])
        self.assertEqual(self.app.album.names, {D(2026, 4, 4): "Beach day"})
        self.finish(self.app.undo(done["run"]))
        self.assertEqual(self.tree(self.album), self.before)
        self.assertEqual(self.app.album.names, {})
        self.assertFalse(os.path.exists(os.path.join(self.album, "2026", "2026-04 April", "2026-04-04 Beach day")))

    def test_only_capitals_change(self):
        self.change(what="day", day="2026-04-04", name="beach")
        self.change(what="day", day="2026-04-04", name="Beach")
        self.assertIn("2026-04-04 Beach", os.listdir(os.path.join(self.album, "2026", "2026-04 April")))
        self.assertEqual(self.app.album.names, {D(2026, 4, 4): "Beach"})

    def test_undoing_a_capitals_change_keeps_every_file(self):
        self.change(what="day", day="2026-04-04", name="beach")
        before = self.names()
        _, done = self.change(what="day", day="2026-04-04", name="Beach")
        self.assertEqual(len(self.names()), len(before))
        self.finish(self.app.undo(done["run"]))
        self.assertEqual(self.names(), before)

    def test_other_files_in_a_named_folder_come_along(self):
        self.change(what="day", day="2026-04-04", name="Beach")
        self.write(f"{self.M}/2026-04-04 Beach/edit.prproj", b"project", root=self.album)
        self.open()
        _, done = self.change(what="day", day="2026-04-04", name="Sea")
        self.assertIn(f"{self.M}/2026-04-04 Sea/edit.prproj", self.names())
        self.assertFalse(any("Beach" in n for n in self.names()))
        self.finish(self.app.undo(done["run"]))
        self.assertIn(f"{self.M}/2026-04-04 Beach/edit.prproj", self.names())

    def test_removing_a_name(self):
        self.change(what="day", day="2026-04-04", name="Beach")
        self.change(what="day", day="2026-04-04", name="")
        self.assertEqual(self.tree(self.album), self.before)

    def test_bad_names(self):
        for name in ("a/b", "what?", "end.", "x" * 300):
            with self.subTest(name), self.assertRaises(planning.Refused):
                self.app.preview({"what": "day", "day": "2026-04-04", "name": name})

    def test_nothing_happens_when_the_files_changed_since_the_preview(self):
        body = {"what": "day", "day": "2026-04-04", "name": "Beach"}
        seal = self.app.preview(body)["seal"]
        self.put(f"{self.M}/Photos/new.jpg", color=9)
        self.open()
        before = self.tree(self.album)
        self.fails(self.app.change({**body, "seal": seal}), "changed since the preview")
        self.assertEqual(self.tree(self.album), before)

    def test_a_trip_holds_its_named_days(self):
        self.change(what="day", day="2026-04-04", name="Swim")
        _, done = self.change(what="trip", old=None, new={"a": "2026-04-04", "b": "2026-04-05", "name": "Beach week"})
        T = f"{self.M}/2026-04-04 to 04-05 Beach week"
        self.assertEqual(self.names(), [f"{T}/2026-04-04 Swim/Photos/a.jpg", f"{T}/2026-04-04 Swim/Photos/b.jpg", f"{T}/Photos/c.jpg"])
        self.finish(self.app.undo(done["run"]))
        self.assertIn(f"{self.M}/2026-04-04 Swim/Photos/a.jpg", self.names())

    def test_a_trip_across_months_stays_in_the_month_it_starts_in(self):
        self.put("2026/2026-05 May/Photos/m.jpg", datetime.datetime(2026, 5, 1, 9), color=5)
        self.put(f"{self.M}/Photos/z.jpg", datetime.datetime(2026, 4, 30, 9), color=6)
        before = self.tree(self.album)
        self.open()
        _, done = self.change(what="trip", old=None, new={"a": "2026-04-30", "b": "2026-05-02", "name": "Long weekend"})
        self.assertIn(f"{self.M}/2026-04-30 to 05-02 Long weekend/Photos/m.jpg", self.names())
        self.assertEqual(next(p.day for p in self.app.album.photos if p.main.rel.endswith("m.jpg")), D(2026, 5, 1))
        old = ["2026-04-30", "2026-05-02", "Long weekend"]
        self.change(what="trip", old=old, new=None)
        self.assertEqual(self.tree(self.album), before)
        self.assertTrue(done["run"])

    def test_trips_cannot_overlap(self):
        self.change(what="trip", old=None, new={"a": "2026-04-04", "b": "2026-04-05", "name": "One"})
        with self.assertRaises(planning.Refused):
            self.app.preview({"what": "trip", "old": None, "new": {"a": "2026-04-05", "b": "2026-04-06", "name": "Two"}})

    def test_fixing_a_date_never_replaces_a_file_and_leaves_the_photo_alone(self):
        self.put("2025/2025-10 October/Photos/a.jpg", datetime.datetime(2025, 10, 14, 9), color=7)
        before = self.tree(self.album)
        self.open()
        wrong = [p.id for p in self.app.album.photos if p.day == D(2026, 4, 4) and p.main.rel.endswith("a.jpg")]
        _, done = self.change(what="date", ids=wrong, day="2025-10-20")
        after = self.tree(self.album)
        self.assertEqual(sorted(after.values()), sorted(before.values()))
        self.assertEqual(after["2025/2025-10 October/Photos/a.jpg"], before["2025/2025-10 October/Photos/a.jpg"])
        self.assertEqual(after["2025/2025-10 October/Photos/a_2.jpg"], before[f"{self.M}/Photos/a.jpg"])
        self.assertIn(D(2025, 10, 20), {p.day for p in self.app.album.photos})
        self.open()  # still remembered when the album is read again
        self.assertIn(D(2025, 10, 20), {p.day for p in self.app.album.photos})
        self.finish(self.app.undo(done["run"]))
        self.assertEqual(self.tree(self.album), before)
        self.assertNotIn(D(2025, 10, 20), {p.day for p in self.app.album.photos})

    def test_fixing_a_date_inside_the_same_month(self):
        _, done = self.change(what="date", ids=self.ids("a.jpg"), day="2026-04-09")
        self.assertEqual(self.tree(self.album), self.before)  # same folder, only the remembered day is new
        self.assertIn(D(2026, 4, 9), {p.day for p in self.app.album.photos})
        self.finish(self.app.undo(done["run"]))
        self.assertNotIn(D(2026, 4, 9), {p.day for p in self.app.album.photos})

    def test_hearts_covers_follow_a_rename(self):
        [item] = self.ids("a.jpg")
        self.app.favorite(item, True)
        self.app.cover("m:2026-04", item)
        _, done = self.change(what="day", day="2026-04-04", name="Beach")
        self.assertEqual([os.path.basename(p.main.rel) for p in self.app.album.photos if p.fav], ["a.jpg"])
        self.assertIn(self.ids("a.jpg")[0], self.app.album_data().decode().split('"covers"')[1])
        self.finish(self.app.undo(done["run"]))
        self.assertEqual([p.id for p in self.app.album.photos if p.fav], [item])


if __name__ == "__main__":
    unittest.main()
