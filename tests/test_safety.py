"""One class for each safety rule in PLAN.md. Rule 11 comes with the local server."""

import errno
import os
import subprocess
import sys
import unittest
from datetime import datetime
from unittest import mock

from scrapbook import history, layout, paths, plan, scan, transfer

from .helpers import APRIL, TempCase, jpeg

PHOTOS = "2026/2026-04 April/Photos/"


def other_drive():
    """Make the album behave as if it's on another drive: renaming between the two fails."""
    real = transfer.place

    def place(old, new):
        if old.endswith(scan.PART):
            return real(old, new)
        raise OSError(errno.EXDEV, "another drive")

    return mock.patch("scrapbook.transfer.place", place)


class Rule01Folders(TempCase):
    def refused(self, source, album):
        with self.assertRaises(plan.Refused):
            plan.check_folders(source, album)

    def test_missing_same_and_own_folders(self):
        self.refused("", self.album)
        self.refused(self.pile, " ")
        self.refused(self.pile, self.pile)
        self.refused(self.pile, os.path.join(self.pile, "..", "pile"))
        self.refused(os.path.join(self.root, "nowhere"), self.album)
        self.refused(self.pile, paths.APP_DIR)
        self.refused(os.path.join(paths.APP_DIR, "assets"), self.album)
        self.refused(self.pile, os.path.join(paths.data_dir(), "album"))
        self.refused(self.pile, self.write("a file.txt"))

    def test_system_folders(self):
        self.refused(os.path.expanduser("~"), self.album)
        self.refused(os.path.dirname(os.path.expanduser("~")), self.album)
        if os.name == "nt":
            for folder in ("C:\\", os.environ["SystemRoot"], os.environ["ProgramFiles"] + "\\Any"):
                self.refused(folder, self.album)
                self.refused(self.pile, folder)
        else:
            self.refused("/", self.album)
            self.refused(self.pile, "/usr/photos")

    def test_app_folder_is_skipped_when_it_is_inside_from(self):
        self.photo("app/a.jpg", color=1)
        self.photo("b.jpg", color=2)
        with mock.patch.object(paths, "APP_DIR", os.path.join(self.pile, "app")):
            self.assertEqual([i.file.rel for i in self.plan().items], ["b.jpg"])


class Rule02OnlyMedia(TempCase):
    def test_everything_else_is_listed_and_untouched(self):
        self.photo("a.jpg")
        for name in ("notes.txt", "project.psd", "app/run.exe", "._a.jpg", ".hidden/b.jpg", "song.mp3"):
            self.write(name)
        self.write("empty.jpg", b"")
        before = self.tree(self.pile)
        made = self.plan(mode="move")
        self.assertEqual({name.replace(os.sep, "/") for name, _ in made.left},
                         {"notes.txt", "project.psd", "app/run.exe", "._a.jpg", ".hidden", "song.mp3", "empty.jpg"})  # fmt: skip
        transfer.sort(made, self.history)
        del before["a.jpg"]
        self.assertEqual(self.tree(self.pile), before)

    def test_links_are_not_followed(self):
        self.photo("real/a.jpg", root=self.root)
        link = os.path.join(self.pile, "link")
        try:
            os.symlink(os.path.join(self.root, "real"), link, target_is_directory=True)
        except OSError:
            if os.name != "nt":
                raise
            import _winapi

            _winapi.CreateJunction(os.path.join(self.root, "real"), link)
        self.assertEqual((self.plan().items, self.plan().left[0][1]), ([], "a link to somewhere else"))


class Rule03PreviewIsTheResult(TempCase):
    def test_the_result_matches(self):
        for n in range(12):
            self.photo(f"{n % 3}/IMG_{n % 5}.jpg", datetime(2024 + n % 3, n % 12 + 1, 3), color=n)
        for mode in ("copy", "move"):
            for name, choices in layout.PRESETS.items():
                with self.subTest(mode=mode, layout=name):
                    self.album = os.path.join(self.root, f"{mode} {name}")
                    made = self.plan(choices, mode)
                    expected = {os.path.relpath(i.to, self.album).replace(os.sep, "/") for i in made.going}
                    run = transfer.sort(made, self.history)
                    self.assertEqual(set(self.tree(self.album)), expected)
                    if mode == "move":
                        transfer.undo(run, self.history)

    def test_a_file_that_changed_is_skipped(self):
        path = self.photo("a.jpg", color=1)
        self.photo("b.jpg", color=2)
        made = self.plan(mode="move")
        self.write("a.jpg", b"edited just now")
        run = transfer.sort(made, self.history)
        self.assertEqual(self.notes(run)["a.jpg"], ("skipped", "it changed after the preview"))
        self.assertTrue(os.path.exists(path))
        self.assertEqual(list(self.tree(self.album)), [PHOTOS + "b.jpg"])


class Rule04CheckedCopies(TempCase):
    def test_a_bad_copy_is_thrown_away(self):
        self.photo("a.jpg")
        real = transfer.file_hash
        for mode in ("copy", "move"):
            with other_drive(), mock.patch(
                "scrapbook.transfer.file_hash", lambda p, **k: "wrong" if p.endswith(scan.PART) else real(p, **k)
            ):
                run = self.sort(mode)
            self.assertEqual(self.notes(run)["a.jpg"][0], "failed")
            self.assertEqual((self.tree(self.album), list(self.tree(self.pile))), ({}, ["a.jpg"]))

    def test_moving_to_another_drive(self):
        path = self.photo("a.jpg", modified=APRIL)
        before = self.tree(self.pile)["a.jpg"]
        with other_drive():
            run = self.sort("move")
            self.assertFalse(os.path.exists(path))
            self.assertEqual(self.tree(self.album), {PHOTOS + "a.jpg": before})
            self.assertEqual(transfer.undo(run, self.history), [])
        self.assertEqual((self.tree(self.pile), self.tree(self.album)), ({"a.jpg": before}, {}))
        self.assertEqual(os.path.getmtime(path), APRIL.timestamp())

    def test_the_first_file_stays_when_it_cannot_be_removed(self):
        path = self.photo("a.jpg")
        real = os.unlink

        def unlink(target, *more, **other):
            if target == path:
                raise PermissionError(errno.EACCES, "in use")
            return real(target, *more, **other)

        with other_drive(), mock.patch("os.unlink", unlink):
            run = self.sort("move")
        self.assertEqual(self.history.files(run)[0]["how"], "copy")
        transfer.undo(run, self.history)
        self.assertEqual((list(self.tree(self.pile)), self.tree(self.album)), (["a.jpg"], {}))


class Rule05NeverOverwrite(TempCase):
    def test_a_name_taken_after_the_preview(self):
        self.photo("a.jpg", color=1)
        for mode in ("copy", "move"):
            made = self.plan(mode=mode)
            mine = self.write(PHOTOS + "a.jpg", b"mine", root=self.album)
            run = transfer.sort(made, self.history)
            self.assertEqual(self.notes(run)["a.jpg"], ("skipped", "a file with that name is already there"))
            self.assertEqual(self.tree(self.album)[PHOTOS + "a.jpg"], b"mine")
            self.assertIn("a.jpg", self.tree(self.pile))
            os.unlink(mine)

    def test_a_name_taken_at_the_last_moment(self):
        old, new = self.write("old.jpg", b"old"), self.write("new.jpg", b"new")
        with self.assertRaises(FileExistsError):
            transfer.place(old, new)
        self.assertEqual(self.tree(self.pile), {"old.jpg": b"old", "new.jpg": b"new"})

    def test_undo_with_a_name_clash(self):
        self.photo("a.jpg")
        run = self.sort("move")
        self.write("a.jpg", b"a new file with the old name")
        left = transfer.undo(run, self.history)
        self.assertIn("another file has its old name", left[0][1])
        self.assertEqual(self.tree(self.pile), {"a.jpg": b"a new file with the old name"})
        self.assertIn(PHOTOS + "a.jpg", self.tree(self.album))
        self.assertEqual(self.history.run(run)["state"], "partly undone")
        os.unlink(os.path.join(self.pile, "a.jpg"))
        self.assertEqual(transfer.undo(run, self.history), [])  # and it can be tried again
        self.assertEqual(self.history.run(run)["state"], "undone")


# Closes the app without any warning, at a chosen moment, in a separate process.
CRASH = """
import errno, os, sys
from scrapbook import history, layout, plan, transfer
pile, album, mode, moment = sys.argv[1:]
real, count = transfer.place, [0]
def place(old, new):
    if moment == "other drive" and not old.endswith(".scrapbook-part"):
        raise OSError(errno.EXDEV, "another drive")
    count[0] += 1
    if count[0] == 4 and moment == "before": os._exit(9)
    real(old, new)
    if count[0] == 4 and moment != "before": os._exit(9)
transfer.place = place
transfer.sort(plan.make(pile, album, mode=mode), history.History())
"""


class Rule06CrashesAndStop(TempCase):
    def fill(self, count=8):
        for n in range(count):
            self.photo(f"{n}.jpg", color=n)
        return self.tree(self.pile)

    def test_closed_halfway_then_undone(self):
        before = self.fill()
        for mode, moment in (("move", "before"), ("move", "after"), ("move", "other drive"), ("copy", "before"), ("copy", "after")):
            with self.subTest(mode=mode, moment=moment):
                self.close()
                result = subprocess.run([sys.executable, "-c", CRASH, self.pile, self.album, mode, moment], cwd=paths.APP_DIR)
                self.assertEqual(result.returncode, 9)
                run = self.history.runs()[0]
                self.assertEqual(run["state"], "stopped")
                done = 4 if moment != "before" else 3
                self.assertEqual(self.history.counts(run["id"]), {"done": done, "not reached": 8 - done})
                self.assertEqual(transfer.undo(run["id"], self.history), [])
                self.assertEqual(self.tree(self.pile), before)
                self.assertEqual(self.tree(self.album), {})

    def test_undo_closed_halfway(self):
        before = self.fill()
        run = self.sort("move")
        with mock.patch.object(self.history, "mark", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            transfer.undo(run, self.history)  # one file is back, but that was never written down
        self.close()
        self.assertEqual(self.history.run(run)["state"], "partly undone")
        self.assertEqual(transfer.undo(run, self.history), [])
        self.assertEqual(self.tree(self.pile), before)

    def test_stop_button(self):
        before = self.fill()
        for mode in ("copy", "move"):
            made, seen = self.plan(mode=mode), []
            run = transfer.sort(made, self.history, lambda done, total: seen.append(done), lambda: len(seen) >= 3)
            self.assertEqual(self.history.run(run)["state"], "stopped")
            self.assertEqual(len(self.tree(self.album)), 3)
            transfer.undo(run, self.history)
            self.assertEqual((self.tree(self.pile), os.path.exists(self.album)), (before, False))

    def test_stop_in_the_middle_of_a_file(self):
        old = self.write("a.mp4", b"x" * 100)
        answers = iter([False, True])
        with mock.patch.object(scan, "CHUNK", 10), self.assertRaises(scan.Stopped):
            transfer.copy_checked(old, os.path.join(self.root, "b.mp4"), lambda: next(answers))
        self.assertEqual(sorted(os.listdir(self.root)), ["pile", "trash"])

    def test_one_window_at_a_time(self):
        self.assertTrue(self.history)
        with self.assertRaises(history.Busy):
            history.History()


class Rule07KeepGoing(TempCase):
    def test_one_bad_file(self):
        for n in range(3):
            self.photo(f"{n}.jpg", color=n)
        made, real = self.plan(), open

        def locked(path, *more, **other):
            if str(path).endswith("1.jpg"):
                raise PermissionError(errno.EACCES, "locked")
            return real(path, *more, **other)

        with mock.patch("builtins.open", locked):
            run = transfer.sort(made, self.history)
        self.assertEqual(self.history.counts(run), {"done": 2, "failed": 1})
        self.assertIn("open in another program", self.notes(run)["1.jpg"][1])

    @unittest.skipUnless(os.name == "nt", "only Windows locks open files")
    def test_a_file_really_open_in_another_program(self):
        import ctypes

        path = self.photo("a.jpg", color=1)
        self.photo("b.jpg", color=2)
        made = self.plan(mode="move")
        ctypes.windll.kernel32.CreateFileW.restype = ctypes.c_void_p
        handle = ctypes.windll.kernel32.CreateFileW(path, 0x80000000, 1, None, 3, 0, None)  # others may only read
        try:
            run = transfer.sort(made, self.history)
        finally:
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(handle))
        self.assertEqual(self.history.counts(run), {"done": 1, "failed": 1})
        self.assertTrue(os.path.exists(path))

    def test_a_full_drive_stops_cleanly(self):
        for n in range(4):
            self.photo(f"{n}.jpg", color=n)
        made, real, calls = self.plan(), os.fsync, []

        def fsync(handle):
            calls.append(handle)
            if len(calls) == 3:
                raise OSError(errno.ENOSPC, "No space left on device")
            return real(handle)

        with mock.patch("os.fsync", fsync):
            run = transfer.sort(made, self.history)
        self.assertEqual(self.history.run(run)["state"], "stopped")
        self.assertIn("full", self.history.run(run)["note"])
        self.assertEqual(self.history.counts(run), {"done": 2, "not reached": 2})
        self.assertEqual(len(self.tree(self.album)), 2)
        self.assertEqual(len(self.plan().going), 2)  # sorting again carries on with the rest

    def test_an_unplugged_drive_stops_cleanly(self):
        for n in range(4):
            self.photo(f"{n}.jpg", color=n)
        made = self.plan()

        def unplug(done, total):
            if done == 2:
                os.rename(self.pile, self.pile + " gone")

        run = transfer.sort(made, self.history, unplug)
        self.assertEqual(self.history.counts(run), {"done": 2, "not reached": 2})
        self.assertIn("can't be reached", self.history.run(run)["note"])

    def test_not_enough_space_is_refused_first(self):
        self.photo("a.jpg")
        made = self.plan()
        made.needs = 10**18
        with self.assertRaises(plan.Refused):
            transfer.sort(made, self.history)
        self.assertEqual(self.history.runs(), [])


class Rule08Undo(TempCase):
    def test_undo_puts_everything_back(self):
        self.photo("a/1.jpg", color=1)
        self.photo("b/1.jpg", color=2)
        self.photo("mine.jpg", color=3, root=self.album)
        pile, album = self.tree(self.pile), self.tree(self.album)
        for mode in ("copy", "move"):
            run = self.sort(mode)
            self.assertEqual(transfer.undo(run, self.history), [])
            self.assertEqual((self.tree(self.pile), self.tree(self.album)), (pile, album))
            self.assertEqual(os.listdir(self.album), ["mine.jpg"])  # the folders it made are gone too
            with self.assertRaises(plan.Refused):
                transfer.undo(run, self.history)
        self.assertEqual(len(os.listdir(self.trash)), 2)  # copies went to the bin, not away for good

    def test_edited_files_are_left(self):
        for mode in ("copy", "move"):
            self.photo("a.jpg")
            run = self.sort(mode)
            self.write(PHOTOS + "a.jpg", b"edited", root=self.album)
            self.assertIn("changed since", transfer.undo(run, self.history)[0][1])
            self.assertEqual(self.tree(self.album), {PHOTOS + "a.jpg": b"edited"})
            os.unlink(os.path.join(self.album, *PHOTOS.split("/"), "a.jpg"))

    def test_a_copy_stays_when_the_first_file_is_gone_or_different(self):
        path = self.photo("a.jpg")
        run = self.sort()
        self.write("a.jpg", b"different")
        self.assertEqual(len(transfer.undo(run, self.history)), 1)
        os.unlink(path)
        self.assertEqual(len(transfer.undo(run, self.history)), 1)
        self.assertIn(PHOTOS + "a.jpg", self.tree(self.album))


class Rule09Duplicates(TempCase):
    def test_matched_by_contents_not_name(self):
        self.photo("a.jpg", color=1)
        self.photo("copy of a (1).jpg", color=1)
        self.photo("b/a.jpg", color=2)  # the same name, another photo
        made = self.plan()
        self.assertEqual((len(made.going), [i.file.rel for i in made.duplicates]), (2, ["copy of a (1).jpg"]))

    def test_already_in_the_album_under_another_name(self):
        self.photo("a.jpg")
        self.photo("somewhere/else.jpg", root=self.album)
        made = self.plan()
        self.assertEqual((made.going, len(made.duplicates)), ([], 1))

    def test_sorting_twice_adds_nothing(self):
        self.photo("a.jpg", color=1)
        self.write("b.mp4", b"video", APRIL)
        self.sort()
        self.assertEqual(self.plan().going, [])

    def test_the_one_with_edits_is_kept(self):
        self.photo("1.jpg")
        self.photo("z/IMG_9.jpg")
        self.write("z/IMG_9.xmp", b"edits")
        self.assertEqual({os.path.basename(i.to) for i in self.plan().going}, {"IMG_9.jpg", "IMG_9.xmp"})

    def test_a_duplicate_is_never_removed(self):
        self.photo("a.jpg")
        self.photo("b.jpg")
        self.sort("move")
        self.assertEqual((len(self.tree(self.pile)), len(self.tree(self.album))), (1, 1))


class Rule10NothingWrittenInside(TempCase):
    def test_contents_and_dates_stay_the_same(self):
        self.write("a.jpg", jpeg(APRIL), datetime(2026, 5, 1))
        before = self.tree(self.pile)["a.jpg"]
        for mode in ("copy", "move"):
            run = self.sort(mode)
            self.assertEqual(self.tree(self.album), {PHOTOS + "a.jpg": before})
            new = os.path.join(self.album, *PHOTOS.split("/"), "a.jpg")
            self.assertEqual(os.path.getmtime(new), datetime(2026, 5, 1).timestamp())
            transfer.undo(run, self.history)


class RemoveFromOldFolder(TempCase):
    def test_only_files_with_an_identical_copy_are_removed(self):
        for n in range(4):
            self.photo(f"{n}.jpg", color=n)
        self.write("notes.txt")
        run = self.sort()
        self.write(PHOTOS + "1.jpg", b"edited copy", root=self.album)
        os.unlink(os.path.join(self.album, *PHOTOS.split("/"), "2.jpg"))
        before = self.tree(self.pile)
        removal = transfer.remove_old(run, self.history)
        self.assertEqual(sorted(self.tree(self.pile)), ["1.jpg", "2.jpg", "notes.txt"])
        self.assertEqual(self.history.counts(removal), {"done": 2, "skipped": 2})
        self.assertEqual(len(os.listdir(self.trash)), 2)

        # The copies are the only ones now, so undoing the copy must keep them.
        self.assertEqual(len(transfer.undo(run, self.history)), 3)  # 2.jpg's copy was already gone
        self.assertEqual(transfer.undo(removal, self.history), [])
        self.assertEqual(self.tree(self.pile), before)

    def test_no_recycle_bin_means_nothing_is_deleted(self):
        self.photo("a.jpg")
        run = self.sort()
        from scrapbook import bin as recycle_bin

        with mock.patch("scrapbook.bin.recycle", side_effect=recycle_bin.CannotRecycle("E: has no Recycle Bin")):
            removal = transfer.remove_old(run, self.history)
            self.assertEqual(self.notes(removal)["a.jpg"], ("skipped", "E: has no Recycle Bin"))
            self.assertEqual(len(transfer.undo(run, self.history)), 1)
        self.assertEqual((len(self.tree(self.pile)), len(self.tree(self.album))), (1, 1))
